"""Local web UI for ChainRecon.

A small Flask app that wraps the same modules the CLI uses and serves a
single-page frontend (an interactive fund-flow graph + address profile). Runs
entirely on the user's machine — no data leaves except the Etherscan/CoinGecko
calls the CLI already makes.

Launch with:  chainrecon serve   (then open http://127.0.0.1:8000)
"""
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

from flask import Flask, Response, jsonify, request, send_from_directory

from chainrecon.fetchers import etherscan
from chainrecon.labels import labels
from chainrecon import trace as trace_mod, funder as funder_mod, offramp as offramp_mod
from chainrecon import assets, prices, config, chains
from chainrecon import risk as risk_mod, patterns as patterns_mod

_WEB_DIR = Path(__file__).parent / "web"

# Errors that mean "bad input / upstream said no", not "the app crashed".
_KNOWN_ERRORS = (chains.ChainError, etherscan.EtherscanError, ValueError)


def validate(address: str, chain: str):
    """Return a helpful message if the address obviously doesn't fit the chain."""
    a = (address or "").strip()
    if not a:
        return "Enter an address."
    if len(a) == 64 and all(c in "0123456789abcdefABCDEF" for c in a):
        return ("That looks like a transaction ID, not an address. "
                "Paste the wallet address instead.")
    if chains.is_evm(chain):
        if not (a.startswith("0x") and len(a) == 42):
            return f"'{a[:14]}…' is not an {chain} address (expected 0x…, 42 chars)."
    elif chain == "btc":
        if not (a.startswith(("1", "3", "bc1", "tb1")) and 25 <= len(a) <= 62):
            return f"'{a[:14]}…' is not a Bitcoin address (expected 1…, 3… or bc1…)."
    elif chains.is_utxo(chain):
        from chainrecon import addresses as _a
        ok, why = _a.validate(a, chain)
        if not ok:
            return f"'{a[:14]}…' is not a {chain.upper()} address: {why}."
    elif chain == "tron":
        if not (a.startswith("T") and len(a) == 34):
            return f"'{a[:14]}…' is not a Tron address (expected T…, 34 chars)."
    elif chain == "ton":
        from chainrecon import addresses as _a
        if not _a.validate(a, "ton")[0]:
            return f"'{a[:14]}…' is not a TON address (expected UQ…/EQ…, 48 chars)."
    elif chain == "xrp":
        from chainrecon import addresses as _a
        ok, why = _a.validate(a, "xrp")
        if not ok:
            return f"'{a[:14]}…' is not an XRP address: {why}."
    return None


def canon(address: str, chain: str) -> str:
    """One spelling per Bitcoin Cash address (prefixed CashAddr); others as given."""
    return chains.norm_addr(address.strip(), chain) if chain == "bch" else address


LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}


def history_pages_arg():
    """`pages` of a web request: (cap or None for the default, error text or None).
    The same bounds as --history-pages (design.md decision 4)."""
    raw = request.args.get("pages", "")
    if raw == "":
        return None, None
    lo, hi = chains.HISTORY_PAGES_MIN, chains.HISTORY_PAGES_MAX
    try:
        n = int(raw)
    except ValueError:
        n = None
    if n is None or not lo <= n <= hi:
        return None, f"pages must be a whole number from {lo} to {hi}"
    return n, None


# chains with Axelar legs on the page, and the shape of a transaction hash there
AXELAR_CHAINS = {"xrp": r"[0-9A-Fa-f]{64}", "xrplevm": r"0x[0-9A-Fa-f]{64}"}
PER_PAGE = (1, 200)       # rows or groups per page of /api/transfers
CLUSTER_PAGE = 200        # members per page of /api/cluster
WEB_CLUSTER_READS = 5     # member histories per /api/cluster?grow=1: a busy member takes about a minute


def _int_arg(name: str, default: int, lo: int, hi):
    """A whole-number query argument within [lo, hi] (hi None: no upper bound):
    (value, error text or None)."""
    raw = request.args.get(name, "")
    if raw == "":
        return default, None
    try:
        n = int(raw)
    except ValueError:
        n = None
    if n is None or n < lo or (hi is not None and n > hi):
        span = f"from {lo} to {hi}" if hi is not None else f"of at least {lo}"
        return None, f"{name} must be a whole number {span}"
    return n, None


def _hostname(netloc: str) -> str:
    """'127.0.0.1:8000' -> '127.0.0.1', '[::1]:8000' -> '::1'."""
    return (urlsplit("//" + (netloc or "")).hostname or "").lower()



from chainrecon.labels import chainabuse as _chainabuse_mod

CHAINABUSE_SHOWN = 20       # reports listed in the Overview card; the rest are counted


def _chainabuse_reports(answer: dict) -> list:
    out = []
    for r in (answer.get("reports") or [])[:CHAINABUSE_SHOWN]:
        if isinstance(r, dict):
            out.append({"id": str(r.get("id") or ""), "date": str(r.get("createdAt") or "")[:10],
                        "category": _chainabuse_mod.category_name(r.get("scamCategory")),
                        "trusted": bool(r.get("trusted")), "checked": bool(r.get("checked")),
                        "url": _chainabuse_mod.REPORT_URL.format(r.get("id") or ""),
                        "description": str(r.get("description") or "")[:1000]})
    return out


def _chainabuse_view(address: str):
    """The stored answer for the Overview card, or None. Never a request."""
    f = _chainabuse_mod.fact(address)
    if not f:
        return None
    return dict(f, reports=_chainabuse_reports(_chainabuse_mod.stored(address) or {}))


def create_app(allowed_hosts=None, limits=None) -> Flask:
    """`allowed_hosts`: host names the page may be reached under. `serve` passes the
    loopback names when it binds to loopback, so a site that points its own domain
    at 127.0.0.1 (DNS rebinding) is refused; None accepts any Host.
    `limits`: the step-graph caps from `steptrace.limits` (defaults when None)."""
    from chainrecon import steptrace as _st
    graph_limits = dict(limits or _st.LIMITS)
    app = Flask(__name__, static_folder=None)

    @app.before_request
    def _same_origin_only():
        prices.reset_status()      # why a price is unknown is said per request
        # lookup caps are per command in the CLI; in `serve` every API request is one
        # (add-axelar-step-trace decision 4), not the server's whole life
        from chainrecon import axelar as _axelar, thorchain as _thorchain
        _thorchain.reset()
        _axelar.reset()
        # Any web page in the browser can send requests to 127.0.0.1. Each API call
        # spends the user's API-key quota and is logged by the upstream services, so
        # only the page this server itself serves may make them.
        if allowed_hosts is not None and _hostname(request.host) not in allowed_hosts:
            return jsonify({"error": "unknown host"}), 403
        if request.path.startswith("/api/"):
            site = request.headers.get("Sec-Fetch-Site", "")
            origin = request.headers.get("Origin")
            if site in ("cross-site", "same-site") or (
                    origin and urlsplit(origin).netloc.lower() != request.host.lower()):
                return jsonify({"error": "requests from other sites are refused"}), 403
        return None

    # Always answer the API in JSON — an HTML error page would break the frontend.
    @app.errorhandler(Exception)
    def _json_errors(e):
        code = getattr(e, "code", 500)
        return jsonify({"error": getattr(e, "description", None) or str(e)}), code

    @app.after_request
    def _no_cache(resp):
        # The UI is a single file that changes with every release; a cached copy
        # means users keep seeing an old interface after upgrading.
        resp.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        resp.headers["Pragma"] = "no-cache"
        resp.headers["Expires"] = "0"
        return resp

    @app.route("/")
    def index():
        resp = send_from_directory(_WEB_DIR, "index.html")
        resp.headers["Cache-Control"] = "no-store"
        return resp

    # vis-network 9.1.9 (graph drawing), shipped locally instead of loaded from a CDN
    @app.route("/vis-network.min.js")
    def vis_network_js():
        return send_from_directory(_WEB_DIR, "vis-network.min.js", mimetype="text/javascript")

    @app.route("/api/limits")
    def api_limits():
        # the step-graph caps this server was started with (add-graph-summaries decision 4)
        return jsonify({**graph_limits, "max": {k: hi for k, (_, hi) in _st.LIMIT_RANGES.items()}})

    # Step graphs kept in case files (add-graph-summaries decision 6). Read-only: the
    # server writes nothing; `chainrecon case add-graph` puts a graph in a case.
    @app.route("/api/cases")
    def api_cases():
        from chainrecon import case as case_mod
        out = []
        for c in case_mod.all_cases():
            try:
                loaded = case_mod.load(c["path"])
            except case_mod.CaseError:
                continue
            out.append({"name": c["name"], "updated": c.get("updated"), "graphs": case_mod.graphs(loaded)})
        return jsonify(out)

    @app.route("/api/case-graph")
    def api_case_graph():
        import re
        from chainrecon import case as case_mod
        name = request.args.get("case", "")
        # a plain case name only: case.path_for also takes paths, which a web request must never name
        if not re.fullmatch(r"[\w-][\w.-]{0,63}", name, flags=re.ASCII) or ".." in name \
                or name.lower().endswith(".json"):
            return jsonify({"error": "case must be a case name: letters, digits, '.', '-' or '_' (up to 64)"}), 400
        n, bad = _int_arg("n", None, 1, None)
        if bad or n is None:
            return jsonify({"error": bad or "n is required"}), 400
        p = case_mod.CASES_DIR / f"{name}.json"
        if not p.is_file():
            return jsonify({"error": f"no case named {name}"}), 404
        try:
            g = case_mod.graph(case_mod.load(str(p)), n)
        except case_mod.CaseError as e:
            return jsonify({"error": str(e)}), 400
        if g is None:
            return jsonify({"error": f"case {name} has no graph {n}"}), 404
        try:                               # a case file can be edited by hand: check it again
            checked = _st.check_investigation(g)
        except _st.InvestigationError as e:
            return jsonify({"error": f"graph {n} of case {name} refused: {e}"}), 400
        return jsonify(checked["file"])

    @app.route("/api/assets")
    def api_assets():
        """Which assets can be traced on a given chain (drives the UI dropdown)."""
        chain = request.args.get("chain", "eth")
        native = chains.symbol(chain)
        opts = [{"value": "native", "label": f"{native} (native)"}]
        for sym, meta in assets.tokens_for(chain).items():
            opts.append({"value": sym, "label": meta["symbol"]})
        return jsonify({"chain": chain, "assets": opts,
                        "tokens_supported": not chains.is_utxo(chain)})

    def _mixer_leads(addr, chain=None):
        """Leads beside the label (add-custodial-mixers decision 7): never in label, type or risk."""
        from chainrecon import mixers
        ld = mixers.lead(addr, chain)
        return [dict(ld, text=mixers.lead_line(ld))] if ld else []

    @app.route("/api/label")
    def api_label():
        addr = request.args.get("address", "")
        hit = labels.lookup(addr)
        return jsonify({
            "address": addr,
            "label": hit["name"] if hit else None,
            "type": labels.type_of(addr),
            "risk": labels.risk_score(addr),
            "entity": hit.get("entity") if hit else None,
            "sanctioned_by": (hit or {}).get("sanctioned_by") or [],
            "sanctioned_as": (hit or {}).get("sanctioned_as") or "",
            "risk_categories": labels.risk_categories(addr),
            "screening": risk_mod.screening(),
            "heuristics": _mixer_leads(addr),
        })

    @app.route("/api/graph-facts")
    def api_graph_facts():
        """Label, entity, risk and stored cluster of drawn addresses (add-graph-groups
        decision 1): local databases only, at most 100 addresses, checked before any read."""
        from chainrecon import graphfacts
        chain = request.args.get("chain", "")
        if chain not in chains.ALL_CHAINS:
            return jsonify({"error": "unknown chain"}), 400
        addrs = [canon(a, chain) for a in graphfacts.split(request.args.get("addresses", ""))]
        if not addrs:
            return jsonify({"error": "no addresses"}), 400
        if len(addrs) > graphfacts.MAX_ADDRESSES:
            return jsonify({"error": f"at most {graphfacts.MAX_ADDRESSES} addresses a request"}), 400
        for a in addrs:
            bad = validate(a, chain)
            if bad:
                return jsonify({"error": bad, "address": a}), 400
        return jsonify({"chain": chain, "facts": graphfacts.facts(chain, addrs), "as_of": graphfacts.as_of()})

    @app.route("/api/entity")
    def api_entity():
        """An entity and the addresses known locally for it (add-entity-model
        decision 7): read-only, local data only, same JSON as `labels entity --json`."""
        from chainrecon.labels import entities as entities_mod
        try:
            limit = int(request.args.get("limit", entities_mod.LIMIT_DEFAULT))
            d = entities_mod.describe(request.args.get("q", ""), request.args.get("chain") or None,
                                      limit)
        except ValueError as e:
            return jsonify({"error": str(e)}), 400
        if d is None:
            return jsonify({"error": "no entity matches"}), 404
        return jsonify(d)

    def _flows(addr, chain, rows, price, cut):
        """In/out counts and totals for Overview (add-panel-overview-flows decisions 2, 3):
        native from the profile's rows, tokens only as far as the store holds them."""
        from chainrecon import exposure, store as store_mod
        tok = None
        if chains.USE_STORE and not chains.is_utxo(chain):
            tok = store_mod.load(chain, chains.norm_addr(addr, chain), contract="*",
                                 native_symbol=chains.symbol(chain)) or None
        tp = prices.token_prices(({"contract": r.get("contract") or "", "symbol": r.get("symbol") or ""}
                                  for r in tok or () if r.get("contract")), chain, asking=False) if tok else {}
        return exposure.flows(addr, chain, rows, tok, price, tp, cut=cut)

    @app.route("/api/profile")
    def api_profile():
        addr = request.args.get("address", "")
        chain = request.args.get("chain", "eth")
        addr = canon(addr, chain)
        bad = validate(addr, chain)
        if bad:
            return jsonify({"error": bad}), 400
        try:
            bal = chains.balance(addr, chain)
            rows = chains.transfers(addr, chain, limit=1000)
            cut = trace_mod.history_cut(addr, chain)
        except _KNOWN_ERRORS as e:
            return jsonify({"error": str(e)}), 400
        price = prices.native_price(chain)
        hit = labels.lookup(addr)
        return jsonify({
            "flows": _flows(addr, chain, rows, price, cut),
            "address": addr, "chain": chain,
            "balance": round(bal, 8),
            "balance_usd": prices.usd(bal, price),
            "price_note": prices.price_note(chain),
            "symbol": chains.symbol(chain),
            # rows of CoinJoin rounds are mixing, not transfers to counterparties
            "txs": sum(1 for r in rows if r.get("kind") != "coinjoin"),
            "coinjoin_txs": len({r.get("hash") for r in rows if r.get("kind") == "coinjoin"}),
            "first_seen": rows[-1]["timestamp"] if rows else None,
            "last_seen": rows[0]["timestamp"] if rows else None,
            "label": hit["name"] if hit else None,
            "type": labels.type_of(addr),
            "risk": labels.risk_score(addr),
            "entity": hit.get("entity") if hit else None,
            "sanctioned_by": (hit or {}).get("sanctioned_by") or [],
            "sanctioned_as": (hit or {}).get("sanctioned_as") or "",
            "risk_categories": labels.risk_categories(addr),
            "screening": risk_mod.screening(),
            "heuristics": _mixer_leads(addr, chain),
            "patterns": patterns_mod.as_json(patterns_mod.of_address(addr, chain, rows)),
            "explorer": chains.explorer_url(addr, chain),
            "deposits": chains.exchange_deposits(addr, chain)[:5],
            # add-chainabuse-reports decision 7: the stored answer (no request), calls left
            "chainabuse": _chainabuse_view(addr),
            "chainabuse_left": _chainabuse_mod.budget(),
        })

    @app.route("/api/chainabuse", methods=["POST"])
    def api_chainabuse():
        """One Chainabuse check (add-chainabuse-reports decision 7): POST only, so a page
        reload or a link never spends a call; the same budget as `chainrecon chainabuse`."""
        body = request.get_json(silent=True) or {}
        addr = str(body.get("address") or "").strip()[:200]
        dom = str(body.get("domain") or "").strip()[:253]
        if bool(addr) == bool(dom):
            return jsonify({"error": "give an address or a domain"}), 400
        try:
            if chains.OFFLINE:
                have = _chainabuse_mod.stored(addr or None, dom or None)
                if not have:
                    raise _chainabuse_mod.ChainabuseError("offline: no stored Chainabuse answer; nothing was sent")
                answer = dict(have, from_store=True)
            else:
                answer = _chainabuse_mod.lookup(addr or None, dom or None, refresh=bool(body.get("refresh")))
        except _chainabuse_mod.ChainabuseError as e:
            return jsonify({"error": str(e), "chainabuse_left": _chainabuse_mod.budget()}), 400
        return jsonify({"chainabuse": _chainabuse_view(answer["query"]) if addr else
                        dict(_chainabuse_mod.summary(answer), reports=_chainabuse_reports(answer)),
                        "from_store": bool(answer.get("from_store")),
                        "chainabuse_left": _chainabuse_mod.budget()})

    @app.route("/api/exposure")
    def api_exposure():
        """Direct exposure: the address's native transfers grouped by counterparty
        category and direction (add-panel-overview-flows decision 6). The rows are
        those /api/profile reads (from the store after it); clusters from the store only.
        With indirect=1&hops=N (1–3) also indirect exposure: one history read per
        unlabelled intermediary, bounded (add-indirect-exposure)."""
        from chainrecon import exposure
        addr = request.args.get("address", "")
        chain = request.args.get("chain", "eth")
        addr = canon(addr, chain)
        bad = validate(addr, chain)
        if bad:
            return jsonify({"error": bad}), 400
        want = request.args.get("indirect", "") in ("1", "true", "yes")
        hops = None
        if want:     # add-indirect-exposure decision 1: checked before any request
            try:
                hops = int(request.args.get("hops", exposure.DEFAULT_HOPS))
            except ValueError:
                hops = 0
            if not 1 <= hops <= exposure.MAX_HOPS:
                return jsonify({"error": f"hops must be 1–{exposure.MAX_HOPS}"}), 400
        try:
            rows = chains.transfers(addr, chain, limit=1000)
            cut = trace_mod.history_cut(addr, chain)
        except _KNOWN_ERRORS as e:
            return jsonify({"error": str(e)}), 400
        return jsonify(exposure.answer(addr, chain, rows, prices.native_price(chain), cut, hops))

    @app.route("/api/trace")
    def api_trace():
        addr = request.args.get("address", "")
        chain = request.args.get("chain", "eth")
        depth = int(request.args.get("depth", 3))
        branching = int(request.args.get("branching", 3))
        asset_arg = request.args.get("asset", "eth")
        direction = request.args.get("direction", "out")
        if direction not in ("out", "in"):
            direction = "out"
        addr = canon(addr, chain)
        bad = validate(addr, chain)
        pages, bad_pages = history_pages_arg()
        if bad or bad_pages:
            return jsonify({"error": bad or bad_pages}), 400
        try:
            asset = assets.resolve_asset(asset_arg, chain)
            with chains.pages_cap(pages):
                graph = trace_mod.build_graph(addr, chain, depth, branching, asset, direction)
        except _KNOWN_ERRORS as e:
            return jsonify({"error": str(e)}), 400
        fmt = request.args.get("format", "")
        if fmt:                     # the same graph as a file for Gephi / Maltego
            from chainrecon import export as export_mod
            if fmt not in export_mod.FORMATS:
                return jsonify({"error": f"unknown format '{fmt}'"}), 400
            name = f"chainrecon_{chain}_{addr[:12]}_{direction}.{fmt}"
            return Response(export_mod.render(graph, chain, fmt), mimetype=export_mod.FORMATS[fmt][1],
                            headers={"Content-Disposition": f'attachment; filename="{name}"'})
        return jsonify(graph)

    @app.route("/api/transfers")
    def api_transfers():
        """One page of an address's transfers for step-by-step tracing
        (add-step-trace-ui decision 2): keyed rows newest first, or groups per
        counterparty; noise hidden and counted by reason unless noise=show."""
        from chainrecon import steptrace
        args = request.args
        addr = args.get("address", "")
        chain = args.get("chain", "eth")
        addr = canon(addr, chain)
        bad = validate(addr, chain)
        pages, bad_pages = history_pages_arg()
        page, bad_page = _int_arg("page", 1, 1, None)
        per_page, bad_per = _int_arg("per_page", 50, *PER_PAGE)
        choice = {"view": ("chronology", "counterparty"), "direction": ("both", "in", "out"),
                  "noise": ("hide", "show")}
        picked = {k: args.get(k) or v[0] for k, v in choice.items()}
        bad_choice = next((f"{k} must be one of {', '.join(choice[k])}"
                           for k, v in picked.items() if v not in choice[k]), None)
        # sort orders (add-transfers-sorting decision 1): each view has its own
        sorts = steptrace.GROUP_SORTS if picked["view"] == "counterparty" else steptrace.ROW_SORTS
        sort = args.get("sort") or sorts[0]
        if not bad_choice and sort not in sorts:
            bad_choice = f"sort must be one of {', '.join(sorts)} for view {picked['view']}"
        # USD at today's price or on each transfer's date (add-historical-usd decision 5)
        usd_mode = args.get("usd") or "today"
        if not bad_choice and usd_mode not in ("today", "historical"):
            bad_choice = "usd must be one of today, historical"
        only = canon((args.get("counterparty") or "").strip(), chain) or None
        bad_cp = validate(only, chain) if only else None
        err = bad or bad_pages or bad_page or bad_per or bad_choice or bad_cp
        if err:
            return jsonify({"error": err}), 400
        try:
            asset = assets.resolve_asset(args.get("asset", "native"), chain)
            with chains.pages_cap(pages):
                rows = chains.transfers(addr, chain, limit=1000, asset=asset)
                cut = trace_mod.history_cut(addr, chain, asset)
        except _KNOWN_ERRORS as e:
            return jsonify({"error": str(e)}), 400
        # USD at today's price (decision 3): native from CoinGecko, tokens from DefiLlama,
        # both cached; offline only from the cache
        native = prices.native_price(chain) if not asset or not asset.get("contract") else None
        pricer = lambda cs: prices.token_prices(({"contract": c, "symbol": ""} for c in cs), chain) if cs else {}
        syms = {(r.get("contract") or "").lower(): r.get("symbol") or "" for r in rows if r.get("contract")}
        day_pricer = ((lambda items: prices.day_prices(chain, items, syms))
                      if usd_mode == "historical" else None)
        res = steptrace.listing(rows, addr, chain, view=picked["view"], page=page,
                                per_page=per_page, direction=picked["direction"], only=only,
                                noise=picked["noise"], asset=asset, sort=sort,
                                native_price=native, pricer=pricer, day_pricer=day_pricer)
        items = res.get("rows", res.get("groups", []))
        if items and not chains.OFFLINE:
            # explorer tags (Tron, TON) for the counterparties on this page only
            labels.enrich([i["counterparty"] for i in items], chain)
            for i in items:
                cp = i["counterparty"]
                i["cp_label"] = (labels.label_of(cp) or None) if cp else None
                i["cp_type"] = labels.type_of(cp) if cp else "unknown"
                i["cp_entity"] = labels.entity_of(cp) if cp else None
        res.update({"address": addr, "chain": chain,
                    "symbol": asset["symbol"] if asset else chains.symbol(chain),
                    "view": picked["view"], "history_cut": cut, "note": None,
                    "price_note": prices.price_note(chain, asset if asset and asset.get("contract") else None),
                    "usd": usd_mode, "hist_note": prices.hist_note() if usd_mode == "historical" else None})
        if chains.OFFLINE and not rows:
            res["note"] = "offline: nothing stored for this address"
        return jsonify(res)

    @app.route("/api/axelar")
    def api_axelar():
        """One Axelar leg of a listed row, looked up on request (add-axelar-step-trace
        decision 3): the transaction must be in the address's stored history with an
        Axelar counterparty; one chain read and at most three Axelarscan requests."""
        import re
        from chainrecon import axelar, store as store_mod
        args = request.args
        chain = args.get("chain", "")
        if chain not in AXELAR_CHAINS:
            return jsonify({"error": "Axelar legs are looked up on xrp and xrplevm only"}), 400
        addr = canon(args.get("address", ""), chain)
        bad = validate(addr, chain)
        if bad:
            return jsonify({"error": bad}), 400
        tx = (args.get("tx") or "").strip()
        if not re.fullmatch(AXELAR_CHAINS[chain], tx, flags=re.ASCII):
            return jsonify({"error": f"tx is not a {chain} transaction hash"}), 400
        me = chains.norm_addr(addr, chain)
        row = None
        for r in store_mod.load(chain, me) if chains.USE_STORE else []:
            if (r.get("hash") or "").lower() != tx.lower():
                continue
            frm, to = chains.norm_addr(r.get("from") or "", chain), chains.norm_addr(r.get("to") or "", chain)
            other = to if frm == me else frm if to == me else ""
            if other and axelar.is_axelar(other, chain):
                row = r
                break
        if row is None:
            return jsonify({"error": "that transaction is not in this address's stored history "
                                     "with an Axelar address; list its transfers first"}), 400
        return jsonify(axelar.row_info(chain, me, row["hash"], lookup=True))

    def _mixer_address(addr, chain):
        """A custodial mixer's seed or a member of its stored cluster (local lookups only)."""
        from chainrecon import mixers, store as store_mod
        return bool(store_mod.cluster_entity_of(chain, "common-input", addr) or mixers.mixer_of(addr))

    @app.route("/api/cluster")
    def api_cluster():
        """The heuristic common-input cluster of a UTXO address (spec address-clusters):
        grow=0 the stored one or {"cluster": null}; grow=1 one run with the default caps,
        which a request cannot raise. Members are paged 200 at a time by `offset`."""
        from chainrecon import cluster as cluster_mod
        args = request.args
        addr = (args.get("address") or "").strip()
        chain = args.get("chain", "btc")
        if not chains.is_utxo(chain):
            return jsonify({"error": "clusters are built on Bitcoin, Litecoin and Dogecoin only"}), 400
        addr = canon(addr, chain)
        bad = validate(addr, chain)
        offset, bad_off = _int_arg("offset", 0, 0, None)
        grow = args.get("grow", "0")
        if grow not in ("0", "1"):
            bad = bad or "grow must be 0 or 1"
        if bad or bad_off:
            return jsonify({"error": bad or bad_off}), 400
        if grow == "1" and _mixer_address(addr, chain):
            grow = "0"          # a mixer's cluster is grown from the CLI only (add-custodial-mixers decision 8)
        try:
            res = cluster_mod.grow(addr, chain, max_reads=min(WEB_CLUSTER_READS, cluster_mod.DEFAULT_MAX_READS[chain])) \
                if grow == "1" else cluster_mod.stored(addr, chain)
        except (cluster_mod.ClusterError, *_KNOWN_ERRORS) as e:
            return jsonify({"error": str(e)}), 400
        if res is None:
            return jsonify({"cluster": None,
                            "note": "offline: no stored cluster for this address" if chains.OFFLINE else None})
        if res.get("error") and res["size"] == 0:
            return jsonify({"error": res["error"]}), 400
        members = res.pop("members")
        res["offline"] = bool(res.get("offline") or chains.OFFLINE)
        # one more run with the default caps can add something only below the address cap
        res["can_grow"] = (not res["offline"] and res["unread"] > 0 and not res.get("seeded_from")
                           and res["size"] < cluster_mod.DEFAULT_MAX_ADDRESSES)
        res["offset"] = offset
        res["members"] = cluster_mod.with_labels(members[offset:offset + CLUSTER_PAGE])
        res["labelled"] = sum(1 for m in members if labels.attribution(m["address"]))
        return jsonify({"cluster": res})

    @app.route("/api/tornado-links")
    def api_tornado_links():
        """Possible Tornado Cash pairings of an Ethereum address or transaction (spec
        tornado-linking): the local table only, the default caps; nothing is synced or
        fetched from here."""
        from chainrecon import tornado as tornado_mod
        args = request.args
        q = (args.get("address") or args.get("tx") or "").strip()
        if args.get("chain", "eth") != "eth":
            return jsonify({"error": "Tornado Cash pairings are for Ethereum only"}), 400
        import re as re_
        if not re_.fullmatch(r"0x[0-9a-fA-F]{40}|0x[0-9a-fA-F]{64}", q):
            return jsonify({"error": "address must be an Ethereum address or a transaction hash"}), 400
        return jsonify(tornado_mod.link(q, "eth"))

    @app.route("/api/assess")
    def api_assess():
        """The stated conclusion and the evidence it rests on."""
        from chainrecon import assess as assess_mod
        addr = request.args.get("address", "")
        chain = request.args.get("chain", "eth")
        asset_arg = request.args.get("asset", "native")
        addr = canon(addr, chain)
        bad = validate(addr, chain)
        if bad:
            return jsonify({"error": bad}), 400
        try:
            asset = assets.resolve_asset(asset_arg, chain)
            a = assess_mod.assess(addr, chain, asset)
        except _KNOWN_ERRORS as e:
            return jsonify({"error": str(e)}), 400
        return jsonify(a)

    @app.route("/api/evidence")
    def api_evidence():
        """Why does the tool claim this address is what it says it is?"""
        from chainrecon.labels import audit as audit_mod
        addr = request.args.get("address", "")
        return jsonify(audit_mod.evidence(addr))

    @app.route("/api/verify")
    def api_verify():
        """Cross-check the tool's totals against the chain's own figures."""
        from chainrecon import verify as verify_mod
        addr = request.args.get("address", "")
        chain = request.args.get("chain", "eth")
        asset_arg = request.args.get("asset", "native")
        addr = canon(addr, chain)
        bad = validate(addr, chain)
        if bad:
            return jsonify({"error": bad}), 400
        try:
            asset = assets.resolve_asset(asset_arg, chain)
            v = verify_mod.reconcile(addr, chain, asset)
        except _KNOWN_ERRORS as e:
            return jsonify({"error": str(e)}), 400
        v["headline"] = verify_mod.headline(v)
        v["symbol"] = asset["symbol"] if asset else chains.symbol(chain)
        return jsonify(v)

    @app.route("/api/check")
    def api_check():
        from chainrecon import drain
        addr = request.args.get("address", "")
        chain = request.args.get("chain", "eth")
        addr = canon(addr, chain)
        bad = validate(addr, chain)
        if bad:
            return jsonify({"error": bad}), 400
        try:
            res = drain.check(addr, chain)
        except _KNOWN_ERRORS as e:
            return jsonify({"error": str(e)}), 400
        res["to_explorer"] = chains.explorer_url(res["to"], chain) if res.get("to") else None
        return jsonify(res)

    @app.route("/api/evidence-pack")
    def api_evidence_pack():
        from chainrecon import evidence as ev
        addr = request.args.get("address", "")
        chain = request.args.get("chain", "eth")
        lang = request.args.get("lang", "en")
        addr = canon(addr, chain)
        bad = validate(addr, chain)
        if bad or lang not in ev.T:
            return jsonify({"error": bad or "lang must be en or ru"}), 400
        try:
            doc = ev.build(addr, chain)
        except _KNOWN_ERRORS as e:
            return jsonify({"error": str(e)}), 400
        name = f"evidence_{chain}_{addr[:12]}_{lang}"
        if request.args.get("format") == "pdf":
            from chainrecon import pdf as pdf_mod
            try:
                body = ev.render_pdf(doc, lang)
            except pdf_mod.PdfError as e:
                return jsonify({"error": str(e)}), 400
            resp = app.response_class(body, mimetype="application/pdf")
            resp.headers["Content-Disposition"] = f"attachment; filename={name}.pdf"
            return resp
        resp = app.response_class(ev.render_html(doc, lang), mimetype="text/html")
        resp.headers["Content-Disposition"] = f"attachment; filename={name}.html"
        return resp

    @app.route("/api/victims")
    def api_victims():
        """Addresses that fed this wallet — in a mass theft, the victim list."""
        from chainrecon import analysis
        addr = request.args.get("address", "")
        chain = request.args.get("chain", "eth")
        depth = int(request.args.get("depth", 1))
        asset_arg = request.args.get("asset", "native")
        include_dust = request.args.get("dust") == "1"
        addr = canon(addr, chain)
        bad = validate(addr, chain)
        if bad:
            return jsonify({"error": bad}), 400
        try:
            asset = assets.resolve_asset(asset_arg, chain)
            rows = analysis.collect_sources(addr, chain, depth, asset,
                                            min_value=0.0 if include_dust else None)
        except _KNOWN_ERRORS as e:
            return jsonify({"error": str(e)}), 400
        sym = asset["symbol"] if asset else chains.symbol(chain)
        return jsonify({
            "symbol": sym,
            "total": round(sum(r["value"] for r in rows), 8),
            "count": len(rows),
            "rows": [{
                "address": r["address"], "hop": r.get("hop", 1),
                "value": round(r["value"], 8), "txs": r["txs"],
                "first_seen": r.get("first_ts"), "last_seen": r.get("last_ts"),
                "nfts": r.get("nfts", 0),
                "label": r.get("label", ""), "type": r.get("type", "unknown"),
                "into": r.get("into", ""),
                "explorer": chains.explorer_url(r["address"], chain),
            } for r in rows],
        })

    @app.route("/api/timeline")
    def api_timeline():
        """When the money moved, plus a plain-language read on the timing."""
        from chainrecon import analysis
        addr = request.args.get("address", "")
        chain = request.args.get("chain", "eth")
        asset_arg = request.args.get("asset", "native")
        buckets = int(request.args.get("buckets", 24))
        include_dust = request.args.get("dust") == "1"
        addr = canon(addr, chain)
        bad = validate(addr, chain)
        if bad:
            return jsonify({"error": bad}), 400
        try:
            asset = assets.resolve_asset(asset_arg, chain)
            tl = analysis.timeline(addr, chain, asset, buckets=buckets,
                                   min_value=0.0 if include_dust else None)
        except _KNOWN_ERRORS as e:
            return jsonify({"error": str(e)}), 400
        burst = tl.get("burst")
        return jsonify({
            "symbol": asset["symbol"] if asset else chains.symbol(chain),
            "events": tl["events"], "buckets": tl["buckets"],
            "first_ts": tl["first_ts"], "last_ts": tl["last_ts"],
            "in_total": tl["in_total"], "out_total": tl["out_total"],
            "dust_skipped": tl.get("dust_skipped", 0),
            "burst": ({"span_seconds": burst[0], "count": burst[1],
                       "start": burst[2], "end": burst[3]} if burst else None),
            "verdict": analysis.describe_burst(burst, tl["events"]),
        })

    @app.route("/api/funder")
    def api_funder():
        addr = request.args.get("address", "")
        chain = request.args.get("chain", "eth")
        addr = canon(addr, chain)
        if validate(addr, chain):
            return jsonify({"hops": []})
        try:
            hops = funder_mod.funding_chain(addr, chain, 6)
        except _KNOWN_ERRORS as e:
            return jsonify({"error": str(e)}), 400
        return jsonify({"hops": hops})

    @app.route("/api/poisoning")
    def api_poisoning():
        addr = request.args.get("address", "")
        chain = request.args.get("chain", "eth")
        addr = canon(addr, chain)
        bad = validate(addr, chain)
        if bad:
            return jsonify({"error": bad}), 400
        from chainrecon import poisoning
        try:
            return jsonify({"lookalikes": poisoning.lookalikes(addr, chain),
                            "lured": poisoning.baited_payments(addr, chain),
                            "campaign": poisoning.campaign(addr, chain)})
        except _KNOWN_ERRORS as e:
            return jsonify({"error": str(e)}), 400

    @app.route("/api/report")
    def api_report():
        """The HTML case file, built in memory and handed over as a download."""
        addr = request.args.get("address", "")
        chain = request.args.get("chain", "eth")
        addr = canon(addr, chain)
        bad = validate(addr, chain)
        pages, bad_pages = history_pages_arg()
        if bad or bad_pages:
            return jsonify({"error": bad or bad_pages}), 400
        from chainrecon import report as report_mod
        try:
            asset = assets.resolve_asset(request.args.get("asset") or None, chain)
            depth = max(1, min(5, int(request.args.get("depth", 3))))
            with chains.pages_cap(pages):
                data, raw, digest = report_mod.build(addr, chain, depth, 3, asset)
        except _KNOWN_ERRORS as e:
            return jsonify({"error": str(e)}), 400
        name = report_mod.case_name(addr, chain) + ".html"
        return Response(report_mod.render_html(data, raw, digest, None), mimetype="text/html",
                        headers={"Content-Disposition": f'attachment; filename="{name}"'})

    @app.route("/api/freeze")
    def api_freeze():
        addr = request.args.get("address", "")
        chain = request.args.get("chain", "eth")
        addr = canon(addr, chain)
        bad = validate(addr, chain)
        if bad:
            return jsonify({"error": bad}), 400
        from chainrecon import freeze as freeze_mod
        return jsonify({"freeze": freeze_mod.check(addr, chain),
                        "exchange": labels.type_of(addr) == "exchange"})

    @app.route("/api/offramp")
    def api_offramp():
        addr = request.args.get("address", "")
        chain = request.args.get("chain", "eth")
        addr = canon(addr, chain)
        if validate(addr, chain):
            return jsonify({"offramp": None})
        try:
            hit = offramp_mod.detect(addr, chain)
        except _KNOWN_ERRORS as e:
            return jsonify({"error": str(e)}), 400
        return jsonify({"offramp": hit})

    return app


def where() -> dict:
    """Which files this process is actually running — the answer to 'my edits
    aren't showing up', which usually means a stale non-editable install is
    shadowing the source tree."""
    import chainrecon
    index = _WEB_DIR / "index.html"
    return {
        "package": str(Path(chainrecon.__file__).parent),
        "index_html": str(index),
        "exists": index.exists(),
        "size": index.stat().st_size if index.exists() else 0,
        "modified": (datetime.fromtimestamp(index.stat().st_mtime).strftime("%Y-%m-%d %H:%M:%S")
                     if index.exists() else "-"),
        "editable": "site-packages" not in str(_WEB_DIR),
    }


def serve(host: str = "127.0.0.1", port: int = 8000, debug: bool = False, limits=None) -> None:
    allowed = LOOPBACK_HOSTS if host.strip("[]").lower() in LOOPBACK_HOSTS else None
    create_app(allowed, limits).run(host=host, port=port, debug=debug)
