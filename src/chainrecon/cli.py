"""ChainRecon CLI — OSINT crypto investigation from your terminal.

Give it a suspicious address; it pulls the public on-chain history, labels
known entities (exchanges, mixers, sanctioned wallets), and traces where the
funds went.
"""
import json
import sys
import sqlite3
import zipfile
from datetime import datetime
from pathlib import Path
from typing import List, Optional

import requests
import typer
from rich.console import Console
from rich.table import Table
from rich.text import Text

from chainrecon import __version__, config, untrusted
from chainrecon.fetchers import etherscan
from chainrecon.labels import labels
import time

from chainrecon import render, trace as trace_mod, report as report_mod, assets, prices, funder as funder_mod, offramp as offramp_mod, bridges as bridges_mod, watch as watch_mod, heuristics
from chainrecon import thorchain as thorchain_mod, patterns as patterns_mod, axelar as axelar_mod

ASSET_OPT = typer.Option(
    "eth", "--asset", "-a",
    help="Asset to trace: eth (default), a token symbol (usdt, usdc, dai, weth…), or a 0x contract",
)

app = typer.Typer(add_completion=False, help=__doc__)


def _max_swaps(n: int) -> int:
    if not 0 <= n <= thorchain_mod.MAX_CAP:
        raise typer.BadParameter(f"must be from 0 to {thorchain_mod.MAX_CAP} (got {n})")
    thorchain_mod.set_cap(n)
    return n


MAX_SWAPS_OPT = typer.Option(
    thorchain_mod.DEFAULT_CAP, "--max-swaps", callback=_max_swaps,
    help=f"THORChain/MAYAChain/Chainflip swaps to look up in this command (0–{thorchain_mod.MAX_CAP}); "
         "only transactions the chain shows as theirs are sent, never an address")


def _swaps_unasked_note() -> None:
    n = thorchain_mod.unasked()
    if n:
        console.print(f"[yellow]{n} THORChain/MAYAChain/Chainflip swap(s) not looked up: cap {thorchain_mod._state['cap']} "
                      "reached (--max-swaps).[/yellow]")

# Output redirected to a file or run from Task Scheduler on Windows gets the ANSI
# code page (e.g. cp1251), and the first arrow or emoji would crash the command.
for _stream in (sys.stdout, sys.stderr):
    if _stream and (getattr(_stream, "encoding", "") or "").lower().replace("-", "") != "utf8":
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass

console = Console()


def _pages_in_bounds(n: int) -> int:
    lo, hi = chains_mod.HISTORY_PAGES_MIN, chains_mod.HISTORY_PAGES_MAX
    if not lo <= n <= hi:
        raise typer.BadParameter(f"must be from {lo} to {hi} (got {n})")
    return n


@app.callback()
def _main(
    fresh: bool = typer.Option(False, "--fresh",
                               help="Ignore stored data and re-fetch from the network"),
    offline: bool = typer.Option(False, "--offline",
                                 help="Work only from locally stored data, no network"),
    history_pages: int = typer.Option(
        5, "--history-pages", callback=lambda n: _pages_in_bounds(n),
        help="Pages of each EVM native history list to read past dust (1–20, up to "
             "--limit rows each); a history that needs more is reported as cut"),
):
    """Options that apply to every command."""
    # --fresh re-fetches but still stores the result; it doesn't disable the store
    chains_mod.FORCE_FRESH = fresh
    chains_mod.OFFLINE = offline
    chains_mod.HISTORY_PAGES = history_pages
    prices.reset_status()          # why a price is unknown is said per command
    thorchain_mod.reset()          # THORChain/MAYAChain/Chainflip lookups are counted and capped per command
    axelar_mod.reset()             # Axelar transaction reads too (add-xrpl-evm-axelar decision 11)

from chainrecon import chains as chains_mod

_t = untrusted.rich      # label names, notes and memos are untrusted text (design.md decision 9)

CHAIN_OPT = typer.Option("eth", "--chain", "-c",
                         help=f"One of: {chains_mod.ALL_CHAINS}")


@app.command()
def investigate(
    address: str = typer.Argument(..., help="The address your funds were sent to"),
    chain: str = CHAIN_OPT,
    asset: str = ASSET_OPT,
    depth: int = typer.Option(3, "--depth", "-d", help="How many hops to follow"),
    out: Path = typer.Option(Path.home() / "chainrecon-reports", "--out", "-o",
                             help="Where to save the case file"),
    max_swaps: int = MAX_SWAPS_OPT,
):
    """Start here. Runs the whole investigation and tells you what to do next."""
    from chainrecon import investigate as inv
    from rich.panel import Panel

    try:
        asset_desc = assets.resolve_asset(asset, chain)
    except ValueError as e:
        console.print(f"[red]Error:[/red] {e}")
        raise typer.Exit(1)

    console.print(Panel.fit(
        f"[bold]Investigating[/bold] {address}\n[dim]chain: {chain}[/dim]",
        border_style="cyan"))

    with console.status("Reading the blockchain and following the money…"):
        r = inv.analyse(address, chain, asset_desc, depth, 3)

    if r["errors"]:
        for e in r["errors"]:
            console.print(f"[yellow]![/yellow] {e}")

    # --- what we found ---
    console.print("\n[bold]What we found[/bold]")
    bal = f"{r['balance']:.6f} {chains_mod.symbol(chain)}"
    usd = prices.usd(r["balance"], prices.native_price(chain))
    if usd is not None:
        bal += f"  ≈ {prices.fmt_usd(usd)}"
    console.print(f"  Balance still on this address: {bal}")
    note = prices.price_note(chain)
    if note and r["balance"] and note not in r["errors"]:
        console.print(f"  [dim]{note}[/dim]")
    console.print(f"  Transfers analysed: {r['transfers']}")
    if r["label"]:
        console.print(f"  This address is known: [bold red]{_t(r['label'])}[/bold red]")

    if r["tree"] is not None and (r["findings"] or r.get("links")):
        console.print("\n[bold]Where the money went[/bold]")
        console.print(r["tree"])
    elif r["tree"] is not None:
        console.print("\n[dim]No onward movement to known services found at this depth.[/dim]")

    if r["findings"]:
        console.print("\n[bold]Key destinations[/bold]")
        for f in r["findings"]:
            if f.get("type") == "pattern":
                continue                       # listed under the tree, not a destination
            colour = {"exchange": "green", "offramp": "green", "mixer": "magenta",
                      "sanctioned": "red", "bridge": "cyan"}.get(f["type"], "white")
            amount = f"{f['value_reached']} {f.get('symbol','')}"
            if f.get("usd_reached") is not None:
                amount += f" ≈ {prices.fmt_usd(f['usd_reached'])}"
            console.print(f"  [{colour}]{_t(f['label'])}[/{colour}] — {_t(amount)}")
    if r.get("links"):
        console.print("\n[bold]Cross-chain links[/bold] [dim](THORChain's own record, read from Midgard)[/dim]")
        for f in r["links"]:
            for line in report_mod._link_lines(f):
                console.print(f"  [magenta]{_t(line)}[/magenta]")
    _swaps_unasked_note()
    if r.get("patterns") and r["tree"] is None:
        _print_patterns(r["patterns"])       # otherwise the tree's own block shows them

    # --- guidance ---
    g = r["guidance"]
    console.print(Panel(_t(g["headline"]), title="[bold]In plain terms[/bold]",
                        border_style="cyan", padding=(1, 2)))

    console.print("\n[bold]What to do next[/bold]\n")
    for i, s in enumerate(g["steps"], 1):
        tag = " [bold red](do this first)[/bold red]" if s.get("urgent") else ""
        console.print(f"[bold]{i}. {_t(s['title'])}[/bold]{tag}")
        for line in s["body"].split("\n"):
            console.print(f"   {_t(line)}")
        console.print()

    console.print(Panel(g["warning"], title="[bold red]Beware of recovery scams[/bold red]",
                        border_style="red", padding=(1, 2)))
    console.print(Panel(g["expectation"], title="[bold]Realistic expectations[/bold]",
                        border_style="yellow", padding=(1, 2)))

    try:
        path = inv.save_case(r, out, asset_desc)
        console.print(f"\n[green]✓ Case file saved:[/green] {path}")
        console.print("[dim]  Send this file to the exchange and attach it to your police report.[/dim]")
    except Exception as e:
        console.print(f"[yellow]Could not save the case file:[/yellow] {e}")


@app.command()
def profile(
    address: str = typer.Argument(..., help="Address to investigate (0x…)"),
    chain: str = CHAIN_OPT,
):
    """Summary of an address: balance, activity window, label, top counterparties."""
    try:
        bal = chains_mod.balance(address, chain)
        rows = chains_mod.transfers(address, chain, limit=1000)
    except (chains_mod.ChainError, etherscan.EtherscanError) as e:
        console.print(f"[red]Error:[/red] {e}")
        raise typer.Exit(1)

    console.print(render.profile_rows_table(address, chain, bal, rows,
                                            prices.native_price(chain),
                                            chains_mod.symbol(chain)))
    if prices.price_note(chain):
        console.print(f"[dim]{prices.price_note(chain)}[/dim]")
    if chain == "xrp":
        _profile_xrp(address)
    if chain == "bch":
        from chainrecon.fetchers import bitcoin as bitcoin_mod
        note = bitcoin_mod.prefork_note(rows)
        if note:
            console.print(f"[dim]{note}[/dim]")
    _chainabuse_facts([address])
    from chainrecon import mixers as mixers_mod
    lead = mixers_mod.lead(address, chain)
    if lead:
        console.print(f"  [magenta]{_t(mixers_mod.lead_line(lead))}[/magenta] — a lead, not a label")
    if rows:
        console.print(render.counterparties_rows_table(address, chain, rows))
        deposits = chains_mod.exchange_deposits(address, chain)
        if deposits:
            console.print(render.deposits_table(deposits))
    else:
        console.print("[dim]No transactions found for this address on this chain.[/dim]")
    _print_patterns(patterns_mod.of_address(address, chain, rows))
    _profile_tornado(address, chain, rows)


@app.command()
def exposure(
    address: str = typer.Argument(..., help="Address to group by counterparty"),
    chain: str = CHAIN_OPT,
    indirect: bool = typer.Option(False, "--indirect",
                                  help="Also follow unlabelled counterparties to the next labelled one "
                                       "(one history read per intermediary, bounded)"),
    hops: int = typer.Option(2, "--hops", help="Intermediaries to follow with --indirect (1–3)"),
    as_json: bool = typer.Option(False, "--json", help="Print the answer as JSON (as /api/exposure)"),
):
    """Who an address deals with: native transfers grouped by counterparty category
    (direct exposure) and, with --indirect, where unlabelled counterparties lead."""
    from chainrecon import exposure as exposure_mod, webapp as webapp_mod
    address = webapp_mod.canon(address, chain)
    bad = webapp_mod.validate(address, chain)
    if bad:
        console.print(f"[red]Error:[/red] {bad}")
        raise typer.Exit(1)
    if indirect and not 1 <= hops <= exposure_mod.MAX_HOPS:
        console.print(f"[red]Error:[/red] --hops must be 1–{exposure_mod.MAX_HOPS}")
        raise typer.Exit(1)
    try:
        rows = chains_mod.transfers(address, chain, limit=1000)
        cut = trace_mod.history_cut(address, chain)
        res = exposure_mod.answer(address, chain, rows, prices.native_price(chain), cut,
                                  hops if indirect else None)
    except (chains_mod.ChainError, etherscan.EtherscanError, ValueError) as e:
        console.print(f"[red]Error:[/red] {e}")
        raise typer.Exit(1)
    if as_json:
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return
    for line in render.exposure_lines(res):
        console.print(line)


def _print_patterns(res: dict, short=None) -> None:
    """Flow patterns as leads (spec flow-patterns); chain text escaped."""
    if not res["patterns"] and not patterns_mod.notes(res):
        return
    console.print(Text("Flow patterns (heuristic — leads, not labels)", style="bold magenta"))
    for p in res["patterns"]:
        console.print(Text(untrusted.plain(f"  ↳ {patterns_mod.line(p, short or render.shorten)}"), style="magenta"))
    for n in patterns_mod.notes(res):
        console.print(Text(f"  {n}", style="dim"))


def _profile_xrp(address: str):
    """The tag an X-address carries, and whether the account is a shared deposit
    account (add-xrp-chain decision 5)."""
    from chainrecon import addresses as addr_mod
    _classic, tag = addr_mod.xrp_split(address)
    if tag is not None:
        console.print(f"  Destination tag in the X-address: [bold]{tag}[/bold] — the customer you asked about "
                      "at this account")
    from chainrecon.fetchers import xrpl as xrpl_mod
    try:
        info = xrpl_mod.account_info(_classic) if not chains_mod.OFFLINE else None
    except xrpl_mod.XrplError:
        info = None
    if info:
        bal = int(info["account_data"].get("Balance") or 0) / xrpl_mod.DROPS
        base, inc = xrpl_mod.reserve()
        locked = base + int(info["account_data"].get("OwnerCount") or 0) * inc
        console.print(f"  Reserved: {locked:g} XRP (locked by the ledger) · spendable: {max(0.0, bal - locked):,.6f} XRP")
    if chains_mod.shared_deposit(address, "xrp"):
        console.print("  [cyan]This account requires destination tags: likely a shared deposit account of a "
                      "service; a tag identifies one customer there.[/cyan]")


def _profile_tornado(address: str, chain: str, rows: list):
    """The address's Tornado Cash deposits and withdrawals with their best candidates,
    from the local table only (add-tornado-linking decision 7)."""
    if chain != "eth":
        return
    from chainrecon import tornado as tornado_mod
    a = address.lower()
    touches = any(tornado_mod.pool(r.get("to") or "") or tornado_mod.is_router(r.get("to") or "")
                  or tornado_mod.pool(r.get("from") or "") or tornado_mod.is_router(r.get("from") or "")
                  for r in rows or [])
    res = tornado_mod.link(a, chain, max_candidates=tornado_mod.TRACE_CANDIDATES)
    if res["deposits"] or res["withdrawals"]:
        console.print(Text("Tornado Cash (heuristic)", style="bold magenta"))
        console.print(render.tornado_link_report(res))
    elif touches and not res["synced"]:
        console.print(Text(f"Tornado Cash: {tornado_mod.NOT_SYNCED}", style="dim"))
    elif touches:
        console.print(Text(f"Tornado Cash: no synced deposit or withdrawal for this address (pool events stored to "
                           f"block {res['last_block']:,}); run chainrecon tornado sync if it is newer", style="dim"))


@app.command()
def check(
    address: str = typer.Argument(..., help="Your wallet address"),
    chain: str = CHAIN_OPT,
):
    """Was this wallet drained? Who took it, whether others were hit too, what to do now."""
    from chainrecon import drain
    try:
        with console.status("Reading the wallet's history…"):
            res = drain.check(address, chain)
    except (chains_mod.ChainError, etherscan.EtherscanError) as e:
        console.print(f"[red]Error:[/red] {e}")
        raise typer.Exit(1)
    console.print(render.drain_report(res))


@app.command()
def evidence(
    address: str = typer.Argument(..., help="The victim's own wallet address"),
    chain: str = CHAIN_OPT,
    lang: str = typer.Option("en", "--lang", "-l", help="en (for exchanges) or ru (for the police)"),
    out: Path = typer.Option(Path.home() / "chainrecon-reports", "--out", "-o", help="Folder to save into"),
):
    """An evidence pack for the exchange and the police: what was taken, the path, the memo, the requests."""
    from chainrecon import evidence as ev
    if lang not in ev.T:
        console.print(f"[red]Error:[/red] --lang must be one of {', '.join(ev.T)}")
        raise typer.Exit(1)
    try:
        with console.status("Reading the wallet's history…"):
            doc = ev.build(address, chain)
    except (chains_mod.ChainError, etherscan.EtherscanError) as e:
        console.print(f"[red]Error:[/red] {e}")
        raise typer.Exit(1)
    if doc["check"]["verdict"] == "no_drain":
        console.print("[green]No drain found[/green] for this wallet — nothing to put in an evidence pack.")
        raise typer.Exit(0)
    paths = ev.write(doc, out, lang)
    memos = ", ".join(f"{d['company']} memo {d['memo']}" for d in doc["deposits"]) or "none found yet"
    console.print(f"[bold]Evidence pack saved[/bold] — exchange deposits: {memos}")
    for p in paths:
        console.print(f"  {p}")
    if doc.get("pdf_note"):
        console.print(f"[yellow]No PDF:[/yellow] {doc['pdf_note']}. Open the .html in a browser and print it to PDF.")
    console.print("[dim]Fill in your name and contact (on paper or in the PDF), then send it with your "
                  "report.[/dim]")


@app.command()
def trace(
    address: str = typer.Argument(..., help="Starting address (0x…)"),
    chain: str = CHAIN_OPT,
    asset: str = ASSET_OPT,
    depth: int = typer.Option(3, "--depth", "-d", help="How many hops to follow"),
    branching: int = typer.Option(3, "--branching", "-b",
                                  help="Top-N outflows to follow per address"),
    direction: str = typer.Option("out", "--direction", "-D",
                                  help="'out' = where funds went, 'in' = where they came from"),
    export: Optional[Path] = typer.Option(None, "--export", "-o",
                                          help="Also save the graph: .gexf (Gephi), .graphml (yEd, "
                                               "Cytoscape) or .csv (Maltego, Neo4j, spreadsheets)"),
    max_swaps: int = MAX_SWAPS_OPT,
):
    """Trace where funds moved, hop by hop, as a coloured tree (ETH or a token)."""
    try:
        asset_desc = assets.resolve_asset(asset, chain)
    except ValueError as e:
        console.print(f"[red]Error:[/red] {e}")
        raise typer.Exit(1)
    if direction not in ("out", "in"):
        console.print("[red]Error:[/red] --direction must be 'out' or 'in'")
        raise typer.Exit(1)
    fmt = export.suffix.lower().lstrip(".") if export else None
    if export and fmt not in ("gexf", "graphml", "csv"):
        console.print("[red]Error:[/red] --export takes a .gexf, .graphml or .csv file name")
        raise typer.Exit(1)
    from chainrecon.labels import chainabuse as _ca
    _ca.SEEN.clear()
    try:
        tree = trace_mod.build_tree(address, chain, depth, branching, asset_desc, direction)
    except (chains_mod.ChainError, etherscan.EtherscanError) as e:
        console.print(f"[red]Error:[/red] {e}")
        raise typer.Exit(1)
    console.print(tree)
    _chainabuse_facts(_ca.seen_with_answers())
    if prices.price_note(chain, asset_desc):
        console.print(f"[dim]{prices.price_note(chain, asset_desc)}[/dim]")
    console.print(
        "\n[dim]Legend: \U0001F7E2 exchange  \U0001F7E3 mixer  \U0001F534 sanctioned/scam"
        "  \U0001F309 bridge  \U0001F504 DEX  \U0001F537 service  ⚪ unknown"
        "  ↳ CoinJoin = trail obscured (heuristic)  ↳ THORChain/MAYAChain/Chainflip swap = the protocol's own record  "
        "↳ Axelar, IBC = the receiver the transfer names[/dim]"
    )
    _swaps_unasked_note()
    if export:
        from chainrecon import export as export_mod
        try:
            graph = trace_mod.build_graph(address, chain, depth, branching, asset_desc, direction)
        except (chains_mod.ChainError, etherscan.EtherscanError) as e:
            console.print(f"[red]Error:[/red] {e}")
            raise typer.Exit(1)
        export.write_text(export_mod.render(graph, chain, fmt), encoding="utf-8", newline="")
        console.print(f"\n[green]Graph saved:[/green] {export} — {len(graph['nodes'])} addresses, "
                      f"{len(graph['edges'])} transfers"
                      + {"csv": "  [dim](Maltego: Import Graph from Table, map from/to to an address entity)[/dim]",
                         "gexf": "  [dim](Gephi: File → Open, untick Auto-scale under More options; the layout "
                                 "and colours come with it)[/dim]"}
                      .get(fmt, "  [dim](yEd, Cytoscape)[/dim]"))


@app.command()
def tokens(
    address: str = typer.Argument(..., help="Address to inspect (0x…)"),
    chain: str = CHAIN_OPT,
    show_all: bool = typer.Option(False, "--all", help="Also list spam and counterfeit tokens"),
    limit: int = typer.Option(1000, "--limit", min=1, help="How many token transfers to read"),
):
    """Show an address's token holdings (approx from transfer history) with USD.

    Spam and counterfeit tokens — a fake "USDT", a name that is a phishing link —
    are hidden and never priced; --all lists them with the reason."""
    if chains_mod.is_utxo(chain):
        from chainrecon.fetchers import bitcoin as bitcoin_mod
        if chain == "bch":
            console.print("[dim]Bitcoin Cash tokens (CashTokens) are not read; `profile` and `trace` "
                          "read BCH only.[/dim]")
        else:
            console.print(f"[dim]{bitcoin_mod.NETWORKS[chain]['name']} has no tokens; `profile` and `trace` "
                          "read its coin.[/dim]")
        return
    try:
        summary = chains_mod.token_summary(address, chain, limit)
    except (chains_mod.ChainError, etherscan.EtherscanError) as e:
        console.print(f"[red]Error:[/red] {e}")
        raise typer.Exit(1)
    holdings = summary["holdings"]
    cut = chains_mod.history_cut(address, chain, "*")
    if cut:
        # numbers and dates formatted by ChainRecon only — no chain text
        console.print(f"[yellow]⚠ {chains_mod.cut_summary(cut, token=True)['note']}[/yellow] "
                      "[dim](holdings below are from the part that was read)[/dim]")
    else:
        stopped = chains_mod.history_stopped(address, chain, "*")
        if stopped:
            # numbers and dates formatted by ChainRecon only — no chain text
            console.print(f"[yellow]⚠ {chains_mod.limit_note(stopped)}[/yellow] "
                          "[dim](holdings below are from the part that was read)[/dim]")
    if not holdings:
        if not summary["transfers"]:
            console.print("[dim]No token transfers found for this address on this chain.[/dim]")
        else:
            # ChainRecon's own counts only — no token name or symbol from the chain
            n, k = summary["transfers"], summary["tokens"]
            console.print(f"[dim]Read {n:,} token transfer{'s' if n != 1 else ''} of {k:,} "
                          f"token{'s' if k != 1 else ''}; none leaves a positive balance in the part read "
                          "(what came in was sent on, or came in before it).[/dim]")
        return
    console.print(render.holdings_table(address, chain, holdings, show_all))


@app.command()
def report(
    address: str = typer.Argument(..., help="Address to investigate (0x…)"),
    chain: str = CHAIN_OPT,
    asset: str = ASSET_OPT,
    depth: int = typer.Option(3, "--depth", "-d", help="How many hops to trace"),
    branching: int = typer.Option(3, "--branching", "-b", help="Top-N outflows per address"),
    out: Path = typer.Option(
        Path.home() / "chainrecon-reports", "--out", "-o",
        help="Folder to save the report in",
    ),
    max_swaps: int = MAX_SWAPS_OPT,
):
    """Run a full investigation and save it as an HTML case file (plus Markdown and JSON)."""
    try:
        asset_desc = assets.resolve_asset(asset, chain)
    except ValueError as e:
        console.print(f"[red]Error:[/red] {e}")
        raise typer.Exit(1)
    try:
        with console.status("Gathering on-chain data and tracing funds…"):
            paths = report_mod.generate(address, chain, depth, branching, out, asset_desc)
    except (chains_mod.ChainError, etherscan.EtherscanError) as e:
        console.print(f"[red]Error:[/red] {e}")
        raise typer.Exit(1)
    _swaps_unasked_note()
    console.print(f"[green]✓ Case file saved:[/green] {paths['html']}")
    console.print("[dim]  One self-contained page: open it in a browser, print it to PDF, or "
                  "send it as it is.[/dim]")
    console.print("[dim]  Markdown and raw JSON are saved next to it.[/dim]")


@app.command()
def crosschain(
    address: str = typer.Argument(..., help="Address that may have moved funds to another chain"),
    chain: str = CHAIN_OPT,
    window: int = typer.Option(48, "--window", "-w", help="Hours after a bridge-out to search"),
    tol: float = typer.Option(0.05, "--tol", help="Amount tolerance (0.05 = 5%, for bridge fees)"),
    max_swaps: int = MAX_SWAPS_OPT,
):
    """Follow funds across chains: THORChain, MAYAChain and Chainflip swaps from the protocols'
    own records, then likely arrivals after bridges (EVM chains, heuristic)."""
    from chainrecon import chainflip as chainflip_mod
    try:
        swaps = thorchain_mod.history_txs(address, chain)
        cf_swaps = chainflip_mod.history_txs(address, chain)
    except (chains_mod.ChainError, etherscan.EtherscanError) as e:
        console.print(f"[red]Error:[/red] {e}")
        raise typer.Exit(1)
    if swaps or cf_swaps:
        console.print("[bold]Cross-chain swaps[/bold] [dim](protocol records: THORChain's and MAYAChain's "
                      "Midgard, Chainflip's status API)[/dim]")
        for h, kind, proto in swaps:
            res = thorchain_mod.lookup(h, proto)
            f = thorchain_mod.finding(address, chain, h, kind, res)
            console.print(f"  [dim]{_t(chains_mod.tx_url(h, chain))}[/dim]")
            for line in report_mod._link_lines(f):
                console.print(f"    [magenta]{_t(line)}[/magenta]")
        for h, kind in cf_swaps:
            res = chainflip_mod.lookup(h, chain) if kind == chainflip_mod.DEPOSIT else None
            f = chainflip_mod.finding(address, chain, h, kind, res)
            console.print(f"  [dim]{_t(chains_mod.tx_url(h, chain))}[/dim]")
            for line in report_mod._link_lines(f):
                console.print(f"    [magenta]{_t(line)}[/magenta]")
        _swaps_unasked_note()
        console.print()
    swaps = swaps or cf_swaps
    if not chains_mod.is_evm(chain):
        if not swaps:
            console.print("[dim]No THORChain, MAYAChain or Chainflip swap found in this address's history; bridge matching "
                          "covers EVM chains only.[/dim]")
        return
    unread = {}
    try:
        results = bridges_mod.trace_cross(address, chain, tol=tol, window_h=window, unread=unread)
    except etherscan.EtherscanError as e:
        console.print(f"[red]Error:[/red] {e}")
        raise typer.Exit(1)
    if not results:
        console.print("[dim]No transfers into known bridge contracts found for this "
                      "address on this chain.[/dim]")
        return
    console.print("[bold]Bridge-timing guesses[/bold] [dim](heuristic)[/dim]")
    console.print(render.crosschain_tree(address, chain, results))
    if unread:
        console.print(f"\n[yellow]Not searched:[/yellow] {', '.join(sorted(unread))} — "
                      "could not be read, so no arrival there is not evidence of none. "
                      f"({next(iter(unread.values()))})")
    console.print(f"\n[dim]{heuristics.describe('bridge-timing')} "
                  "Verify each candidate before relying on it.[/dim]")


def _chainabuse_facts(addrs) -> None:
    """add-chainabuse-reports decision 5: stored Chainabuse answers as fact lines (no network)."""
    from chainrecon.labels import chainabuse as ca
    for a in dict.fromkeys(addrs):
        f = ca.fact(a)
        if f:
            colour = "red" if f["trusted"] else "yellow"
            console.print(f"  [{colour}]{_t(f['line'])}[/{colour}] [dim]({_t(render.shorten(a))}, asked {f['asked']}; "
                          f"`chainrecon chainabuse` lists the reports)[/dim]")


@app.command(name="thorchain")
def thorchain_cmd(
    target: str = typer.Argument(..., help="A transaction hash, or an address on any chain THORChain knows"),
    pages: int = typer.Option(4, "--pages", help="Pages of 50 swaps to read for an address (1–20)"),
    as_json: bool = typer.Option(False, "--json", help="Print JSON"),
):
    """Ask THORChain's Midgard about one transaction or one address.

    An address is sent to Midgard (gateway.liquify.com, or CHAINRECON_MIDGARD_URL) because
    you ask about it; a transaction hash sends only the hash."""
    _swap_query(target, pages, as_json, thorchain_mod.THORCHAIN)


@app.command(name="mayachain")
def mayachain_cmd(
    target: str = typer.Argument(..., help="A transaction hash, or an address on any chain MAYAChain knows"),
    pages: int = typer.Option(4, "--pages", help="Pages of 50 swaps to read for an address (1–20)"),
    as_json: bool = typer.Option(False, "--json", help="Print JSON"),
):
    """Ask MAYAChain's Midgard about one transaction or one address.

    An address is sent to MAYAChain's Midgard (midgard.mayachain.info, or
    CHAINRECON_MAYA_MIDGARD_URL) because you ask about it; a transaction hash sends only the hash."""
    _swap_query(target, pages, as_json, thorchain_mod.MAYACHAIN)


def _swap_query(target: str, pages: int, as_json: bool, protocol: str) -> None:
    """`thorchain` / `mayachain`: the named protocol's Midgard only, no fall-through."""
    from chainrecon.fetchers import midgard
    name, source = thorchain_mod.pname(protocol), thorchain_mod.source_text(protocol)
    target = target.strip()
    if not 1 <= pages <= 20:
        console.print("[red]Error:[/red] --pages must be from 1 to 20")
        raise typer.Exit(1)
    if thorchain_mod.looks_like_hash(target):
        res = thorchain_mod.lookup(target, protocol)
        out = {"query": "txid", "protocol": protocol, "txid": res["txid"], "host": res["host"],
               "status": res["status"], "reason": res["reason"], "swaps": res["swaps"], "source": source}
        if as_json:
            print(json.dumps(out, indent=2, ensure_ascii=False))
            return
        console.print(f"[dim]Asking {name}'s Midgard ({_t(res['host'])}) about this transaction hash.[/dim]")
        if res["status"] == "found":
            for sw in res["swaps"]:
                console.print(f"  [magenta]{_t(thorchain_mod.swap_text(sw))}[/magenta]")
                for leg in sw["out"]:
                    cmd = thorchain_mod.follow_command(leg)
                    if cmd:
                        console.print(f"    [dim]continue there: {_t(cmd)}[/dim]")
        elif res["status"] == "none":
            console.print(f"  {_t(res['reason'])}")
        else:
            console.print(f"  [yellow]{_t(thorchain_mod.not_looked_up_text(res))}[/yellow]")
        return
    host = midgard.host(protocol)
    if not as_json:
        console.print(f"[yellow]Asking {name}'s Midgard ({_t(host)}) about this address: the address "
                      "is sent to that host.[/yellow]")
    if chains_mod.OFFLINE:
        msg = "not asked: working offline (address lookups are not stored)"
        if as_json:
            print(json.dumps({"query": "address", "protocol": protocol, "address": target,
                              "status": "not_looked_up", "reason": "offline"}, indent=2))
        else:
            console.print(f"  [yellow]{msg}[/yellow]")
        return
    try:
        got = midgard.actions_by_address(target, pages, protocol)
    except midgard.MidgardError as e:
        if as_json:
            print(json.dumps({"query": "address", "protocol": protocol, "address": target,
                              "status": "not_looked_up", "reason": str(e)}, indent=2))
        else:
            console.print(f"  [yellow]not looked up ({_t(str(e))})[/yellow]")
        raise typer.Exit(1)
    acts = [a for a in got["actions"] if a.get("type") in ("swap", "refund")]
    thorchain_mod.remember(acts, protocol)
    swaps = [thorchain_mod.legs(a, protocol) for a in acts]
    if as_json:
        print(json.dumps({"query": "address", "protocol": protocol, "address": target, "host": host,
                          "status": "found", "more": got["more"], "read": len(got["actions"]),
                          "swaps": swaps, "source": source}, indent=2, ensure_ascii=False))
        return
    if not swaps:
        console.print("  Midgard lists no swap for this address.")
    for sw in swaps:
        when = datetime.utcfromtimestamp(sw["date"]).strftime("%Y-%m-%d %H:%M") if sw["date"] else "?"
        console.print(f"  {when}  [magenta]{_t(thorchain_mod.swap_text(sw))}[/magenta]")
    if got["more"]:
        console.print(f"[yellow]More swaps exist ({len(got['actions'])} read; use --pages).[/yellow]")


@app.command(name="chainflip")
def chainflip_cmd(
    target: str = typer.Argument(..., help="A deposit transaction hash, a swap id or a deposit channel id "
                                           "(e.g. 15781253-Ethereum-49488)"),
    as_json: bool = typer.Option(False, "--json", help="Print JSON"),
):
    """Ask Chainflip's status API about one swap.

    Sends only what you give: a deposit transaction hash, a swap id or a channel id, to
    chainflip-swap.chainflip.io (or CHAINRECON_CHAINFLIP_URL). It does not take an address:
    the API cannot search by address, and no address is ever sent to Chainflip. A payout
    hash is not known to the API."""
    from chainrecon import chainflip as chainflip_mod
    target = target.strip()
    kind = chainflip_mod.looks_like_id(target)
    if kind is None:
        msg = ("not sent: give a deposit transaction hash (64 hex, 0x for EVM), a swap id (a number) or a "
               "deposit channel id (<block>-<Chain>-<n>); an address is not accepted")
        if as_json:
            print(json.dumps({"query": None, "protocol": "chainflip", "status": "refused", "reason": msg}, indent=2))
        else:
            console.print(f"[red]Error:[/red] {msg}")
        raise typer.Exit(1)
    if kind == "hash":
        h = target[2:] if target[:2].lower() == "0x" else target
        ident = ("0x" + h.lower()) if target[:2].lower() == "0x" else h.lower()
    else:
        ident = target
    res = chainflip_mod.lookup("", None, ident=ident)
    out = {"query": kind, "protocol": "chainflip", "id": ident, "host": res["host"], "status": res["status"],
           "reason": res["reason"], "swaps": res["swaps"], "source": chainflip_mod.SOURCE}
    if as_json:
        print(json.dumps(out, indent=2, ensure_ascii=False))
        return
    what = {"hash": "this transaction hash", "swap": "this swap id", "channel": "this deposit channel id"}[kind]
    console.print(f"[dim]Asking Chainflip's status API ({_t(res['host'])}) about {what}.[/dim]")
    if res["status"] == "found":
        for sw in res["swaps"]:
            console.print(f"  [magenta]{_t(thorchain_mod.swap_text(sw))}[/magenta]")
            for leg in sw["out"]:
                cmd = thorchain_mod.follow_command(leg)
                if cmd:
                    console.print(f"    [dim]continue there: {_t(cmd)}[/dim]")
    elif res["status"] == "none":
        console.print(f"  {_t(res['reason'])}")
    else:
        console.print(f"  [yellow]{_t(chainflip_mod.not_looked_up_text(res))}[/yellow]")


@app.command()
def freeze(
    address: str = typer.Argument(..., help="Address holding the USDT/USDC"),
    chain: str = CHAIN_OPT,
):
    """Is USDT/USDC at this address frozen by its issuer — and who can freeze it?"""
    from chainrecon import freeze as freeze_mod
    entries = freeze_mod.check(address, chain)
    if not entries:
        console.print("[dim]USDT/USDC freezes are checked on Ethereum, Tron and Solana, where "
                      "Tether and Circle issue them directly and can freeze them.[/dim]")
        return
    for e in entries:
        head = f"[bold]{e['token']}[/bold] ({e['issuer']})"
        if e.get("error"):
            console.print(f"{head}: [yellow]could not be read[/yellow] — {e['error']}")
        elif e["frozen"]:
            console.print(f"{head}: [bold green]FROZEN[/bold green] — {freeze_mod.describe_frozen(e)}"
                          + (f"; {e['movable']:,.2f} still can move" if e["actionable"] else ""))
        elif e["actionable"]:
            console.print(f"{head}: [bold red]{e['balance']:,.2f} {e['token']} NOT frozen[/bold red]"
                          " — it can still be moved")
            console.print(f"    {e['how']}")
            console.print(f"    [dim]{e['url']}[/dim]")
        elif e["balance"]:
            console.print(f"{head}: only dust ({e['balance']:.6f}) — nothing to freeze")
        else:
            console.print(f"{head}: none at this address")
    if labels.type_of(address) == "exchange":
        console.print("\n[dim]This is an exchange's own wallet: ask the exchange, "
                      "not the issuer.[/dim]")


@app.command()
def poisoning(
    address: str = typer.Argument(..., help="Your wallet, or the address the money went to"),
    chain: str = CHAIN_OPT,
    limit: int = typer.Option(1000, "--limit", help="How much history to read"),
):
    """Address poisoning: look-alike addresses planted in a wallet's history."""
    from chainrecon import poisoning as poison_mod
    from datetime import timezone
    when = lambda ts: datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%d %H:%M UTC") \
        if ts else "?"
    try:
        pairs = poison_mod.lookalikes(address, chain, limit)
        lured = poison_mod.baited_payments(address, chain, limit)
        spam = poison_mod.campaign(address, chain, limit)
    except (chains_mod.ChainError, etherscan.EtherscanError) as e:
        console.print(f"[red]Error:[/red] {e}")
        raise typer.Exit(1)

    paid = [p for p in pairs if p["sent_to_lookalike"] > 0]
    for p in paid:
        console.print(f"[bold red]✗ Money went to a look-alike:[/bold red] "
                      f"{p['sent_to_lookalike']:.4f} {'/'.join(p['symbols'])} sent to it")
        console.print(f"    real address   {p['genuine']}")
        console.print(f"    look-alike     {p['lookalike']}")
        console.print(f"    same first {p['matching']['prefix']} and last "
                      f"{p['matching']['suffix']} characters; first seen {when(p['lookalike_first_seen'])}")
    if paid:
        console.print("  This is address poisoning. Run [bold]chainrecon investigate "
                      f"{paid[0]['lookalike']} --chain {chain}[/bold] to follow the money.\n")

    planted = [p for p in pairs if p["sent_to_lookalike"] <= 0]
    if planted:
        console.print(f"[yellow]![/yellow] {len(planted)} look-alike address(es) planted in this "
                      "history — never copy an address from here:")
        for p in planted[:10]:
            console.print(f"    {poison_mod.short(p['lookalike'], chain)} imitates "
                          f"{poison_mod.short(p['genuine'], chain)}  [dim]({p['resemblance']} "
                          f"match, {p['bait_transfers']} bait transfer(s), "
                          f"{when(p['lookalike_first_seen'])})[/dim]")
        console.print()

    for x in lured:
        tag = f"imitating [bold]{x['imitates']}[/bold]" if x["imitates"] \
            else "[dim](the imitated address was not found in the payer's recent history)[/dim]"
        console.print(f"[bold red]✗ Lured payment:[/bold red] {x['payer']} paid "
                      f"{x['paid']:.2f} {x['symbol']} on {when(x['paid_ts'])}, after this "
                      f"address lured it ({x['lure']}) — {tag}")
    if spam:
        console.print(f"[bold red]✗ Poisoning campaign:[/bold red] this address sent "
                      f"{spam['bait_transfers']} zero/dust/counterfeit transfers to "
                      f"{spam['targets']} different wallets.")

    if not (pairs or lured or spam):
        console.print("[green]No look-alike addresses or poisoning pattern found[/green] "
                      f"[dim]in the last {limit} transfers.[/dim]")


@app.command()
def offramp(
    address: str = typer.Argument(..., help="Address to check"),
    chain: str = CHAIN_OPT,
):
    """Check whether an address is an exchange deposit address (cash-out / off-ramp)."""
    try:
        hit = offramp_mod.detect(address, chain)
    except (chains_mod.ChainError, etherscan.EtherscanError) as e:
        console.print(f"[red]Error:[/red] {e}")
        raise typer.Exit(1)
    if hit:
        pct = int(hit["fraction"] * 100)
        console.print(
            f"[green]➜ Likely off-ramp:[/green] this address forwarded ~{pct}% of outgoing "
            f"funds ({hit['forwarded']:.4f} {hit['symbol']}) to [bold]{hit['exchange']}[/bold].\n"
            f"  It is probably a deposit address at {hit['company']} — a KYC identification point."
        )
        console.print(f"[dim]{heuristics.describe(hit['method'])} The address stays unlabelled.[/dim]")
    else:
        console.print("[dim]No exchange-forwarding pattern detected. "
                      "Not an obvious off-ramp (or funds moved as tokens).[/dim]")


@app.command()
def funder(
    address: str = typer.Argument(..., help="Address to trace funding for (0x…)"),
    chain: str = CHAIN_OPT,
    hops: int = typer.Option(6, "--hops", "-H", help="How far back to follow the funding chain"),
):
    """Follow who funded a wallet's first gas, backward, toward a KYC/exchange point."""
    try:
        chain_hops = funder_mod.funding_chain(address, chain, hops)
    except etherscan.EtherscanError as e:
        console.print(f"[red]Error:[/red] {e}")
        raise typer.Exit(1)
    console.print(render.funding_tree(address, chain_hops, chains_mod.symbol(chain)))
    if chain_hops and chain_hops[-1]["terminal"] and chain_hops[-1]["funder_type"] == "exchange":
        console.print("\n[green]➜ Funding chain reaches an exchange — a KYC identification "
                      "point. A legal request to that exchange can reveal the owner.[/green]")
    if chain_hops and not chain_hops[0].get("coinbase") and not chain_hops[0].get("script"):
        console.print(f"\n[dim]{heuristics.describe('first-funder')} Labels shown are the funders' own.[/dim]")


@app.command()
def label(
    address: str = typer.Argument(..., help="Address to look up"),
):
    """Look up what an address is (from the local label DB) and its risk score."""
    from chainrecon import risk as risk_mod
    hit = labels.lookup(address)
    cats = labels.risk_categories(address, hit)
    screening = risk_mod.screening_line(risk_mod.screening())
    if hit:
        console.print(f"{labels.icon(address)} [bold]{_t(hit['name'])}[/bold] "
                      f"— type: {_t(hit['type'])}, "
                      f"{_t(risk_mod.risk_text(labels.risk_score(address), cats))}")
        console.print(f"  [dim]{_t(screening)}[/dim]")
        if labels.sanctions_line(hit):
            console.print(f"  [red]{_t(labels.sanctions_line(hit))}[/red]")
        if hit.get("disputed") is not None:
            console.print(f"  [yellow]{_t(labels.describe_dispute(hit['disputed']))}[/yellow] — "
                          f"recorded as {_t(hit['claimed_type'])}; not used for risk until reviewed")
    elif cats:
        # every row hidden, but an official list still has it: sanctions fail closed
        console.print(f"🔴 [dim]No label shown[/dim] — "
                      f"{_t(risk_mod.risk_text(risk_mod.score(0, cats), cats))}; {_t(screening)}")
    else:
        console.print(f"⚪ [dim]Unknown address[/dim] — no label, risk 0/100; {_t(screening)}")
    _chainabuse_facts([address])
    from chainrecon import mixers as mixers_mod
    lead = mixers_mod.lead(address)
    if lead:
        # a lead, never the label: the address keeps its own type and risk (add-custodial-mixers 3.1)
        console.print(f"  [magenta]{_t(mixers_mod.lead_line(lead))}[/magenta] — a lead, not a label")


labels_app = typer.Typer(help="Inspect the label database and the evidence behind it.")
app.add_typer(labels_app, name="labels")


@labels_app.command("audit")
def labels_audit():
    """Check every label: address validity, checksum, and whether a source is recorded."""
    from chainrecon.labels import audit as audit_mod
    a = audit_mod.audit()

    console.print(f"  entries          : [bold]{a['total']}[/bold]")
    console.print(f"  well-formed      : {a['valid']}")
    console.print(f"  with a source    : {a['total']-len(a['unsourced'])} "
                  f"({a['sourced_share']*100:.0f}%)")

    if a["by_source"]:
        console.print("\n  [bold]evidence behind the claims[/bold]")
        titles = {"self-published": "published by the service itself",
                  "official-list": "official/regulator list",
                  "explorer-tag": "block-explorer tag",
                  "research": "named research or own tracing",
                  "community": "crowd-sourced", "none": "no source recorded"}
        for kind, n in sorted(a["by_source"].items(), key=lambda kv: -kv[1]):
            console.print(f"     {titles.get(kind, kind):<34} {n}")

    if a["problems"]:
        console.print(f"\n  [bold red]invalid addresses: {len(a['problems'])}[/bold red]")
        for p in a["problems"][:10]:
            console.print(f"     {p['address'][:24]}… — {p['issue']}")
    else:
        console.print("\n  [green]every address passes its checksum[/green]")

    if a.get("risk_flagged") or a.get("risk_unsourced"):
        console.print(f"\n  [bold]entities flagged as a risk[/bold] ({len(a.get('risk_flagged') or [])})")
        for f in a.get("risk_flagged") or []:
            console.print(f"     {_t(f['id'])} {_t(f['name'])} — {_t(f['risk'])}: {_t(f['risk_source'])}")
        for f in a.get("risk_unsourced") or []:
            console.print(f"     [yellow]{_t(f['id'])} {_t(f['name'])} — {_t(f['risk'])} without a source: "
                          "gives no category until one is added[/yellow]")

    if a.get("disputed"):
        console.print(f"\n  [yellow]{len(a['disputed'])} labels are disputed[/yellow] "
                      "— shown marked, type unknown, no risk until reviewed")
        for d in a["disputed"][:10]:
            console.print(f"     [dim]{_t(d['name'])} ({_t(d['type'])}) — "
                          f"{_t(labels.describe_dispute(d))}[/dim]")

    if a["unsourced"]:
        console.print(f"\n  [yellow]{len(a['unsourced'])} labels carry no source[/yellow] "
                      "— they are inherited, not evidenced. Treat them as weaker.")
        for u in a["unsourced"][:8]:
            console.print(f"     [dim]{_t(u['name'])} ({_t(u['type'])})[/dim]")

    from chainrecon.labels import bulk
    downloaded = bulk.sets()
    if downloaded:
        console.print("\n  [bold]downloaded exchange address sets[/bold] (self-published, "
                      "checked on import)")
        for s in downloaded.values():
            console.print(f"     {s['name']:<34} {s['count']:>8}   snapshot {s['snapshot']}")
    else:
        console.print("\n  [dim]No exchange address sets downloaded. "
                      "`chainrecon update-labels --okx` adds OKX's ~300k deposit addresses.[/dim]")


@labels_app.command("why")
def labels_why(
    address: str = typer.Argument(..., help="Address to explain"),
):
    """Why does the tool claim this address is what it says? Shows the evidence."""
    from chainrecon.labels import audit as audit_mod
    from rich.markup import escape
    e = audit_mod.evidence(address)

    def sanctions_notes():
        # imported text: printed literally, never as rich markup
        for note in e.get("sanctions") or []:
            console.print(f"  sanctions: [yellow]{escape(note)}[/yellow]")
        # stablecoin blacklists: a fact beside the label, never a label or a risk
        for f in e.get("freezes") or []:
            if f.get("hidden"):
                console.print(f"  blacklist: [dim]{_t(f['text'])}[/dim]  [yellow]hidden on this "
                              f"machine[/yellow] ({_t(audit_mod.describe_hidden(f['hidden']))})")
            else:
                console.print(f"  blacklist: {_t(f['text'])}")
        # hack incidents: context beside the label, never a label or a risk
        from chainrecon import hacks as hacks_mod
        incs = e.get("incidents") or []
        for inc in incs:
            console.print(f"  incident   : {escape(inc['line'])}")
        if any(inc["link"] == "name" for inc in incs):
            console.print(f"  [dim]{escape(hacks_mod.LINK_CAVEAT)}[/dim]")
        if incs:
            console.print(f"  [dim]{escape(hacks_mod.CONTEXT_NOTE)}; "
                          "`chainrecon hacks show ID` lists its sources[/dim]")
    def sources():
        # every source that knows the address, the shown one first; imported text
        # is printed literally, never as rich markup
        rows = sorted(e.get("sources") or [], key=lambda r: not r["shown"])
        if not rows:
            return
        cats = labels.risk_categories(address)
        console.print(f"\n  [bold]sources that know this address ({len(rows)})[/bold]")
        for r in rows:
            mark = ("[yellow]hidden on this machine[/yellow]" if r.get("hidden")
                    else "[green]shown[/green]" if r["shown"]
                    else "[magenta]heuristic — not a label[/magenta]" if r["kind"] == "heuristic"
                    else "[dim]not shown[/dim]")
            what = escape(f"{r['name'] or '—'} ({r['type'] or '?'}"
                          + (f", {r['category']}" if r["category"] else "") + ")")
            console.print(f"  • {escape(r['dataset'])} — {what}  {mark}")
            gives = [c["category"] for c in cats if c["dataset"] == r["dataset"]]
            if gives:
                console.print(f"      risk      : gives {escape(', '.join(gives))}")
            elif r["kind"] == "heuristic":
                console.print("      risk      : none (heuristic)")
            elif not r["shown"]:
                console.print("      risk      : not the shown label — no risk")
            console.print(f"      upstream  : {escape(r['upstream']) if r['upstream'] else audit_mod.NO_UPSTREAM}")
            console.print(f"      licence   : {escape(r['licence']) if r['licence'] else 'not recorded'}")
            dates = f"imported {r['imported_at'] or '—'}"
            if r.get("version"):
                dates += f", OpenSanctions version {r['version']}"
            elif r["lastmod"]:
                dates += f", upstream date {r['lastmod']}"
            console.print(f"      dates     : {escape(dates)}")
            s = r.get("sanction")
            if s:
                what = "; ".join(x for x in (s["authority"], f"programme {s['program']}" if s["program"] else "",
                                             f"since {s['startDate']}" if s["startDate"] else "") if x)
                console.print(f"      listed by : {escape(s['list'])}" + (f" — {escape(what)}" if what else ""))
                if s["sourceUrl"]:
                    console.print(f"      list entry: {escape(s['sourceUrl'])}")
            weak = "  [yellow]weak[/yellow]" if r["strength"] == 1 and r["kind"] != "heuristic" else ""
            console.print(f"      confidence: {escape(r['confidence'] or '—')} → strength "
                          f"{r['strength']}/3, {r['kind']}"
                          + (f", {escape(r['source_kind'])}" if r["source_kind"] else "") + weak)
            if r.get("entity"):
                ent = r["entity"]
                console.print(f"      entity    : {escape(ent['name'])} ({escape(ent['id'])}), "
                              f"{escape(ent['how'])}"
                              + (" — entity record not found" if ent.get("missing") else ""))
            elif r.get("entity_name"):
                console.print(f"      entity    : named {escape(r['entity_name'])} by "
                              f"{escape(r['dataset'])}; not matched to an entity record")
            elif r["actor"]:
                console.print(f"      actor     : {escape(r['actor'])}")
            if r.get("disputed") is not None:
                console.print(f"      [yellow]dispute   : {escape(labels.describe_dispute(r['disputed']))}[/yellow]")
            if r.get("hidden"):
                console.print(f"      [yellow]hidden    : {escape(audit_mod.describe_hidden(r['hidden']))}[/yellow]"
                              f" — `chainrecon labels unhide` shows it again")
    def entity_block():
        # add-entity-model decision 3: the entity of the shown label's own source;
        # imported text printed literally, a website as text
        ent = e.get("entity")
        if e.get("entity_withheld"):
            console.print("  entity  : [yellow]withheld while the label is disputed[/yellow]")
        elif ent and ent.get("missing"):
            console.print(f"  entity  : {escape(ent['id'])} ({escape(ent['how'])}) — "
                          "[yellow]entity record not found[/yellow]")
        elif ent:
            console.print(f"  entity  : [bold]{escape(ent['name'])}[/bold] ({escape(ent['id'])}), "
                          f"{escape(ent['how'])}")
            if ent.get("same_as"):
                console.print(f"            same as GraphSense {escape(', '.join(ent['same_as']))}")
            for label, key in (("categories", "categories"), ("jurisdictions", "jurisdictions")):
                if ent.get(key):
                    console.print(f"            {label}: {escape(', '.join(ent[key]))}")
            if ent.get("website"):
                console.print(f"            website: {escape(ent['website'])}")
            console.print(f"            record: {escape(ent.get('source') or 'no source recorded')}"
                          + (f", {escape(ent['lastmod'])}" if ent.get("lastmod") else ""))
            # add-icij-offshore-leaks: the count only; the matches are in `labels entity`
            from chainrecon.labels import icij as _icij
            n_icij = _icij.count_for([ent["id"]] + list(ent.get("same_as") or []))
            if n_icij:
                console.print(f"            ICIJ Offshore Leaks: {n_icij} same-name records for "
                              f"{escape(ent['name'])} — `chainrecon labels entity {escape(ent['id'])}`")
        else:
            console.print("  entity  : [dim]none named by the label's source[/dim]")
        if e.get("entities_disagree"):
            console.print("  [yellow]sources disagree on the entity:[/yellow] " + escape("; ".join(
                f"{d['name']} ({d['id']}) per {', '.join(d['datasets'])}"
                for d in e["entities_disagree"])))

    if not e["known"]:
        console.print("[dim]No label for this address — the tool makes no claim about it.[/dim]")
        console.print("[dim]Unlabelled does not mean innocent; it means unknown.[/dim]")
        sanctions_notes()
        sources()
        raise typer.Exit()
    console.print(f"  claim   : [bold]{_t(e['name'])}[/bold] ({_t(e['type'])})")
    if e.get("sanctions_line"):
        console.print(f"  [red]{_t(e['sanctions_line'])}[/red]")
    if e.get("disputed") is not None:
        console.print(f"  [yellow]dispute : {_t(labels.describe_dispute(e['disputed']))}[/yellow]")
        console.print(f"            recorded as {_t(e['claimed_type'])}; shown as disputed, "
                      "not used for risk until reviewed")
    entity_block()
    console.print(f"  source  : {_t(e['source']) if e['source'] else '[yellow]none recorded[/yellow]'}")
    console.print(f"  kind    : {_t(e['source_kind'] or '—')}  (strength {e['strength']}/3)")
    if e.get("added"):
        console.print(f"  added   : {_t(e['added'])}")
    sanctions_notes()
    sources()
    if not e["source"]:
        console.print("\n  [yellow]This claim is not evidenced in the database.[/yellow] "
                      "Verify it independently before acting on it.")


@labels_app.command("hide")
def labels_hide(
    address: str = typer.Argument(..., help="Address whose imported label is wrong"),
    dataset: str = typer.Option("*", "--dataset", "-d",
                                help="Dataset to hide it from (see `labels why`); * hides every imported label"),
    reason: str = typer.Option(..., "--reason", "-r", help="Why the label is wrong (kept in the hide list)"),
):
    """Hide a wrong imported label on this machine, until its upstream fixes it."""
    from chainrecon.labels import bulk
    if dataset == "known.json":
        console.print("[yellow]Curated labels are not hidden locally: report the wrong label "
                      "(README → \"Usage policy and wrong labels\") and it is marked disputed.[/yellow]")
        raise typer.Exit(1)
    known_ds = set(bulk.datasets()) | set(bulk.sets()) | {"chainabuse"}   # stored reports (add-chainabuse-reports)
    if dataset != bulk.ALL_DATASETS and dataset not in known_ds:
        console.print(f"[yellow]No imported dataset named {_t(dataset)}.[/yellow] "
                      f"Imported: {_t(', '.join(sorted(known_ds)) or 'none')}")
        raise typer.Exit(1)
    bulk.hide(address, dataset, reason)
    console.print(f"Hidden {_t(dataset if dataset != bulk.ALL_DATASETS else 'every imported')} label "
                  f"for {_t(address)} on this machine ({_t(str(bulk.HIDDEN_PATH))}).")
    console.print("[dim]It stays in the database and in `labels why`, marked hidden; "
                  "report it to the dataset's maintainers too.[/dim]")


def _print_offshore_leaks(ol: Optional[dict]) -> None:
    """add-icij-offshore-leaks: the same-name ICIJ nodes of an entity, as text."""
    from rich.markup import escape
    if not ol or not ol.get("count"):
        return
    console.print(f"\n  [bold]Offshore Leaks (ICIJ) — same name only, not a finding: "
                  f"{ol['count']}[/bold]")
    for m in ol["matches"]:
        where = m["jurisdiction"] or m["countries"]
        console.print("  " + escape(" · ".join(x for x in (
            m["name"], m["kind"], where, m["leak"], m["validUntil"]) if x)))
        console.print(f"    [dim]{escape(m['url'] or 'no ICIJ page')}"
                      f"{'' if m['matchedOn'] == '' else ' — matched on ' + escape(m['matchedOn'])}[/dim]")
    if ol["count"] > ol["shown"]:
        console.print(f"  [yellow]showing {ol['shown']} of {ol['count']:,} ICIJ matches"
                      f"{' (100 stored per entity)' if ol['count'] > 100 else ''}[/yellow]")
    console.print(f"  [dim]Source: {escape(ol['source'])}"
                  + (f", archive built {escape(ol['generated'])}" if ol.get("generated") else "")
                  + "[/dim]")


@labels_app.command("entity")
def labels_entity(
    query: str = typer.Argument(..., help="Entity id (binance, cr:htx), name or website host"),
    chain: Optional[str] = typer.Option(None, "--chain", "-c", help="Only addresses on this chain"),
    limit: int = typer.Option(50, "--limit", "-n", min=1, max=1000,
                              help="Addresses to list (1-1000); all are counted"),
    as_json: bool = typer.Option(False, "--json", help="Print JSON (FollowTheMoney names)"),
):
    """Who is an entity, and which addresses does this machine know for it? Local data only."""
    import json as _json
    from rich.markup import escape
    from chainrecon.labels import entities as entities_mod
    try:
        d = entities_mod.describe(query, chain, limit)
    except ValueError as e:
        console.print(f"[red]{_t(str(e))}[/red]")
        raise typer.Exit(2)
    if d is None:
        console.print(f"no entity matches {_t(query)}")
        raise typer.Exit(1)
    if as_json:
        typer.echo(_json.dumps(d, indent=2, ensure_ascii=False))
        return
    if "candidates" in d:
        console.print(f"{len(d['candidates']) + d['more']} entities match {_t(query)}:")
        for c in d["candidates"]:
            console.print(f"  {escape(c['id'])}  {escape(c['name'])}")
        if d["more"]:
            console.print(f"  and {d['more']} more")
        return
    # imported text: printed literally, the website as text
    console.print(f"[bold]{escape(d['name'])}[/bold] ({escape(d['id'])})"
                  + (f" — {escape(d['schema'])}" if d.get("schema") not in (None, "Organization") else ""))
    if d["same_as"]:
        console.print(f"  same as GraphSense: {escape(', '.join(d['same_as']))}")
    for label, key in (("categories", "categories"), ("jurisdictions", "jurisdiction"),
                       ("aliases", "alias")):
        if d[key]:
            console.print(f"  {label}: {escape(', '.join(d[key]))}")
    if d["website"]:
        console.print(f"  website: {escape(d['website'])}")
    console.print(f"  record: {escape(d['source'] or 'no source recorded')}"
                  + (f", {escape(d['lastmod'])}" if d["lastmod"] else ""))
    for s in d.get("sanctions") or []:
        # add-opensanctions: each list that names the holder, its URL as text (http/https only)
        url = s["sourceUrl"] if s["sourceUrl"].lower().startswith(("http://", "https://")) else ""
        console.print("  sanction: " + escape("; ".join(x for x in (
            s["list"], s["authority"], f"programme {s['program']}" if s["program"] else "",
            f"since {s['startDate']}" if s["startDate"] else "", url) if x)))
    _print_offshore_leaks(d.get("offshoreLeaks"))
    c = d["counts"]
    console.print(f"\n  [bold]addresses known on this machine: {c['total']}[/bold]"
                  + (f" on {escape(chain)}" if chain else ""))
    if c["by_chain"]:
        console.print("  by chain : " + escape(", ".join(f"{k} {v}" for k, v in c["by_chain"].items())))
        console.print("  by source: " + escape(", ".join(f"{k} {v}" for k, v in c["by_source"].items())))
    for a in d["addresses"]:
        console.print(f"  {escape(a['publicKey'])}{'*' if a.get('case_lost') else ''}  "
                      f"{escape(a['chain'])}  {escape(a['label'])}  [dim]{escape(a['source'])}"
                      + (f", {escape(a['how'])}" if a["how"] else "") + "[/dim]")
    if any(a.get("case_lost") for a in d["addresses"]):
        console.print("  [dim]* stored lower-case by its dataset; the chain spells it with "
                      "capitals — find the original spelling before using it[/dim]")
    if d["capped"]:
        console.print(f"  [yellow]showing {d['shown']} of {d['total']:,} addresses; "
                      f"--limit up to {entities_mod.LIMIT_MAX}[/yellow]")


@labels_app.command("unhide")
def labels_unhide(
    address: str = typer.Argument(..., help="Address to show imported labels for again"),
    dataset: Optional[str] = typer.Option(None, "--dataset", "-d",
                                          help="Only this dataset (default: every hide entry)"),
):
    """Undo `labels hide`."""
    from chainrecon.labels import bulk
    n = bulk.unhide(address, dataset)
    console.print(f"Removed {n} hide entr{'y' if n == 1 else 'ies'} for {_t(address)}."
                  if n else f"[dim]Nothing hidden for {_t(address)}.[/dim]")


@labels_app.command("hidden")
def labels_hidden():
    """List the imported labels hidden on this machine."""
    from chainrecon.labels import bulk
    found = bulk.hidden()
    if not found:
        console.print("[dim]No imported labels are hidden on this machine.[/dim]")
        return
    for addr, entries in sorted(found.items()):
        for h in entries:
            console.print(f"  {_t(addr)}  dataset {_t(h['dataset'])}, since {_t(h['added'] or '—')}: {_t(h['reason'])}",
                          highlight=False)


@labels_app.command("check")
def labels_check(
    address: str = typer.Argument(..., help="Address to validate"),
    chain: str = CHAIN_OPT,
):
    """Validate an address and its checksum, without touching the network."""
    from chainrecon import addresses as addr_mod
    if addr_mod.looks_like_txid(address):
        console.print("[yellow]That is a 64-character hex string — a transaction id, "
                      "not an address.[/yellow]")
        raise typer.Exit(1)
    ok, why = addr_mod.validate(address, chain)
    style = "green" if ok else "red"
    console.print(f"[{style}]{'valid' if ok else 'invalid'}[/{style}] — {why}")
    if not ok:
        raise typer.Exit(1)


@app.command(name="chainabuse")
def chainabuse_cmd(
    address: Optional[str] = typer.Argument(None, help="Address to look up (any chain; no chain filter is sent)"),
    domain: Optional[str] = typer.Option(None, "--domain", help="Look up a domain instead of an address"),
    refresh: bool = typer.Option(False, "--refresh", help="Ask again even if an answer is stored (one call)"),
    all_pages: bool = typer.Option(False, "--all", help="Read every page past the first 50 reports (one call each)"),
    forget: bool = typer.Option(False, "--forget", help="Delete the stored answer; no call"),
    as_json: bool = typer.Option(False, "--json", help="Print JSON"),
):
    """Victim reports from Chainabuse for one address or domain, with your CHAINABUSE_KEY.

    The free key allows 10 calls a month: an answer is kept in ~/.chainrecon/chainabuse.sqlite
    and shown again without a call; traces and the web UI never ask by themselves. Reports
    are for your personal, non-commercial use (Chainabuse's terms)."""
    from chainrecon.labels import chainabuse as ca
    if bool(address) == bool(domain):
        console.print("[yellow]Give an address or --domain, not both.[/yellow]")
        raise typer.Exit(2)
    if forget:
        gone = ca.forget(address, domain)
        console.print(f"{'Deleted' if gone else 'No'} stored Chainabuse answer for {_t(address or domain)}.")
        return
    try:
        if chains_mod.OFFLINE:
            have = ca.stored(address, domain)
            if not have:
                raise ca.ChainabuseError("--offline: no stored Chainabuse answer for this query; nothing was sent.")
            answer = dict(have, from_store=True, left=ca.left() if ca.key() else None)
        else:
            answer = ca.lookup(address, domain, refresh=refresh, all_pages=all_pages)
    except ca.ChainabuseError as e:
        if as_json:
            print(json.dumps({"error": str(e)}, ensure_ascii=False))
        else:
            console.print(f"[yellow]{_t(str(e))}[/yellow]")
        raise typer.Exit(1)
    summ = ca.summary(answer)
    if as_json:
        print(json.dumps({"answer": answer, "summary": summ, "budget": ca.budget()}, ensure_ascii=False, indent=1))
        return
    for line in chainabuse_lines(answer, summ):
        console.print(line)


def chainabuse_lines(answer: dict, summ: dict) -> list:
    """Rich-markup lines of `chainrecon chainabuse` (report texts are untrusted: escaped)."""
    from chainrecon.labels import chainabuse as ca
    asked = time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(answer.get("asked_at") or 0))
    how = f"stored answer, asked {asked}" if answer.get("from_store") else f"asked now ({asked})"
    out = [f"[bold]{_t(ca.fact_line(summ))}[/bold]", f"[dim]{_t(answer.get('query') or '')} — {how}[/dim]"]
    if summ["count"]:
        out.append(f"Trusted contributors: {summ['trusted']}   checked by Chainabuse: {summ['checked']}")
        if summ["first"]:
            out.append(f"Reported {summ['first']}" + (f" … {summ['last']}" if summ["last"] != summ["first"] else ""))
        if summ["losses"]:
            out.append("Reported losses: " + _t(", ".join(f"{amt:,.6g} {asset}" for asset, amt in summ["losses"])))
        if summ["chains"]:
            out.append("Chains named in the reports: " + _t(", ".join(summ["chains"])))
        if summ["shown"] < summ["count"]:
            out.append(f"[yellow]First {summ['shown']} of {summ['count']} reports read; --all reads the rest "
                       f"(one call per 50).[/yellow]")
        for r in answer.get("reports") or []:
            if not isinstance(r, dict):
                continue
            mark = " [green]trusted[/green]" if r.get("trusted") else ""
            desc = " ".join(str(r.get("description") or "").split())
            desc = (desc[:300] + "…") if len(desc) > 300 else desc
            out.append(f"• {_t(str(r.get('createdAt') or '')[:10])}  {_t(ca.category_name(r.get('scamCategory')))}"
                       f"{mark}  {_t(ca.REPORT_URL.format(r.get('id') or ''))}")
            if desc:
                out.append(f"  [dim]{_t(desc)}[/dim]")
    if answer.get("stopped"):
        out.append(f"[yellow]Stopped reading pages: {_t(answer['stopped'])}[/yellow]")
    if answer.get("left") is not None:
        out.append(f"[dim]Chainabuse calls left this month: {answer['left']} (resets {ca.reset_date()}). "
                   "Reports are for personal, non-commercial use.[/dim]")
    return out


@app.command(name="update-labels")
def update_labels(
    okx: bool = typer.Option(False, "--okx",
                             help="Also download OKX's signed address list (~80 MB): "
                                  "labels its ~300k deposit addresses directly"),
    okx_file: Optional[Path] = typer.Option(None, "--okx-file",
                                            help="Import an OKX proof-of-reserves zip you "
                                                 "already downloaded, instead of fetching it"),
    etherscan_derived: bool = typer.Option(
        False, "--etherscan-derived",
        help="Also import labels copied from Etherscan-family label clouds (eth-labels, "
             "GraphSense etherscan-* packs, wallet-attribution etherscan-labels rows). "
             "Etherscan's terms forbid reproducing its name tags; off by default"),
    opensanctions_: bool = typer.Option(
        False, "--opensanctions",
        help="Also import crypto wallets from OpenSanctions (US OFAC, UK, France, Japan, "
             "Israel NBCTF, FBI Lazarus) from data.opensanctions.org, with the listed holders. "
             "CC BY-NC 4.0: non-commercial use only; off by default"),
    icij_: bool = typer.Option(
        False, "--icij",
        help="Also download ICIJ's Offshore Leaks archive (~73 MB, offshoreleaks-data.icij.org) "
             "and match its names against entity names: same-name leads, never labels. "
             "ODbL / CC BY-SA, cite ICIJ; off by default"),
    bitcoinheist_: bool = typer.Option(
        False, "--bitcoinheist",
        help="Also download BitcoinHeist (~116 MB zip from archive.ics.uci.edu, CC BY 4.0) and "
             "store its ~21k ransomware addresses (2009–2018) as weak labels; the zip is not kept, "
             "and a plain update-labels keeps them; off by default"),
    drop_: bool = typer.Option(
        False, "--drop",
        help="With --icij or --bitcoinheist: delete that stored dataset, and do nothing else"),
):
    """Download the latest label lists (OFAC sanctions, etc.) into the local DB."""
    from chainrecon.labels import bulk
    from chainrecon.labels import icij as _icij
    from chainrecon.labels import bitcoinheist as _bh
    if drop_:
        if not (icij_ or bitcoinheist_):
            console.print("[red]--drop works only with --icij or --bitcoinheist[/red]")
            raise typer.Exit(2)
        if icij_:
            had, gone = _icij.drop()
            console.print(f"ICIJ Offshore Leaks: deleted {'the archive and ' if had else ''}"
                          f"{gone} stored matches")
        if bitcoinheist_:
            console.print(f"BitcoinHeist: deleted {_bh.drop()} stored ransomware addresses")
        return
    console.print("Updating label database…")
    if etherscan_derived:
        console.print(f"  [yellow]Including Etherscan-derived labels.[/yellow] "
                      f"{labels.ETHERSCAN_TERMS}. They stay on this machine; "
                      "do not redistribute them.")
    for name, cnt, err, note in labels.update(etherscan_derived=etherscan_derived):
        if cnt is None:
            console.print(f"  [dim]–[/dim] {name}")
        elif err:
            console.print(f"  [red]✗[/red] {name}: {_t(err)}")
        else:
            console.print(f"  [green]✓[/green] {name}: [bold]{cnt}[/bold] addresses")
        if note:
            console.print(f"    [dim]{_t(note)}[/dim]")
    # add-phishing-domains, add-scamsniffer-domains: lists of phishing sites
    # (domains, not addresses), each downloaded and kept on its own
    from chainrecon.labels import domains as _domains
    for name, cnt, err, note in _domains.update_all():
        if err:
            console.print(f"  [red]✗[/red] {name}: {_t(err)}")
        else:
            console.print(f"  [green]✓[/green] {name}: [bold]{cnt}[/bold] blocked domains")
        if note:
            console.print(f"    [dim]{_t(note)}[/dim]")
    if opensanctions_:
        from chainrecon.labels import opensanctions
        console.print(f"  [yellow]{_t(opensanctions.LICENCE_NOTE)}[/yellow]")
        for name, cnt, err, note in opensanctions.update():
            if err:
                console.print(f"  [red]✗[/red] {_t(name)}: {_t(err)}")
            elif cnt is None:
                console.print(f"  [dim]–[/dim] {_t(name)}")
            else:
                console.print(f"  [green]✓[/green] {_t(name)}: [bold]{cnt}[/bold] addresses")
            if note:
                console.print(f"    [dim]{_t(note)}[/dim]")
        line = opensanctions.compare_line()
        if line:
            console.print(f"  {_t(line)}")
    # add-bitcoinheist-and-mining-pools: frozen dataset, downloaded only on request;
    # a plain update keeps what is stored
    if bitcoinheist_:
        console.print(f"  [yellow]BitcoinHeist: {_bh.LICENCE}; cite {_t(_bh.CITATION)}[/yellow]")
        try:
            with console.status("Downloading BitcoinHeist (~116 MB)…"):
                n, note = _bh.import_dataset()
            console.print(f"  [green]✓[/green] {_t(_bh.TITLE)}: [bold]{n}[/bold] addresses")
            if note:
                console.print(f"    [dim]{_t(note)}[/dim]")
        except (requests.RequestException, ValueError, OSError, sqlite3.Error) as e:
            console.print(f"  [red]✗[/red] {_t(_bh.TITLE)}: {_t(str(e))}; {_t(labels._kept_dataset(_bh.DATASET))}")
    if okx or okx_file:
        try:
            n, snap = bulk.import_okx(str(okx_file) if okx_file else None,
                                      progress=lambda m: console.print(f"  [dim]OKX: {m}[/dim]"))
            console.print(f"  [green]✓[/green] OKX signed addresses (snapshot {snap}): "
                          f"[bold]{n}[/bold] addresses")
        except (requests.RequestException, ValueError, OSError, zipfile.BadZipFile) as e:
            console.print(f"  [red]✗[/red] OKX signed addresses: {e}")
    console.print(f"  {_t(labels.entities_summary())}")
    # add-icij-offshore-leaks: download with --icij; otherwise only re-match the
    # stored archive against the entities just replaced (no network)
    if icij_:
        console.print(f"  [yellow]{_t(_icij.LICENCE_NOTE)}[/yellow]")
    for status, text in _icij.refresh(fetch=icij_):
        mark = {"ok": "[green]✓[/green]", "err": "[red]✗[/red]"}.get(status, "[dim]–[/dim]")
        console.print(f"  {mark} {_t(text)}")
    console.print(f"[green]Done.[/green] {labels.count()} curated and imported labels loaded"
                  + (f", plus {sum(s['count'] for s in bulk.sets().values())} exchange addresses"
                     if bulk.sets() else "") + ".")
    console.print(f"[dim]Database: {bulk.DB_PATH}[/dim]")


@app.command()
def victims(
    address: str = typer.Argument(..., help="The address funds were consolidated into"),
    chain: str = CHAIN_OPT,
    asset: str = ASSET_OPT,
    depth: int = typer.Option(1, "--depth", "-d", help="How many hops back to collect sources"),
    out: Optional[Path] = typer.Option(None, "--out", "-o", help="CSV file to write"),
    top: int = typer.Option(25, "--top", help="How many rows to print"),
    min_value: Optional[float] = typer.Option(
        None, "--min-value", help="Ignore transfers below this amount (default: per-chain dust level)"),
    include_dust: bool = typer.Option(False, "--include-dust", help="Keep dust-sized transfers"),
):
    """List every address that fed this wallet — in a mass theft, the victim list."""
    from chainrecon import analysis
    try:
        asset_desc = assets.resolve_asset(asset, chain)
    except ValueError as e:
        console.print(f"[red]Error:[/red] {e}")
        raise typer.Exit(1)
    floor = 0.0 if include_dust else min_value
    try:
        with console.status("Walking the money backwards…"):
            rows = analysis.collect_sources(address, chain, depth, asset_desc,
                                            min_value=floor)
    except (chains_mod.ChainError, etherscan.EtherscanError) as e:
        console.print(f"[red]Error:[/red] {e}")
        raise typer.Exit(1)

    if not rows:
        console.print("[dim]No incoming transfers found — nothing fed this address.[/dim]")
        return

    sym = asset_desc["symbol"] if asset_desc else chains_mod.symbol(chain)
    console.print(render.sources_table(rows, sym, top))
    total = sum(r["value"] for r in rows)
    console.print(f"\n[bold]{len(rows)}[/bold] addresses sent a total of "
                  f"[bold]{total:.8f} {sym}[/bold] into this wallet.")

    # This list is about to become evidence — say whether it reconciles.
    from chainrecon import verify as verify_mod
    v = verify_mod.reconcile(address, chain, asset_desc)
    style = _verdict_style(v["status"])
    console.print(f"[{style}]{v['status'].upper()}[/{style}] — {verify_mod.headline(v)}")
    for n in v["notes"][:2]:
        console.print(f"  [dim]• {n}[/dim]")

    path = out or (Path.home() / "chainrecon-reports" /
                   f"sources_{chain}_{address[:12]}_{datetime.now():%Y%m%d_%H%M%S}.csv")
    try:
        analysis.export_csv(rows, path, chain, sym)
        console.print(f"[green]✓ CSV saved:[/green] {path}")
        console.print("[dim]  Attach this to an exchange request or police report.[/dim]")
    except OSError as e:
        console.print(f"[yellow]Could not write CSV:[/yellow] {e}")


@app.command()
def timeline(
    address: str = typer.Argument(..., help="Address to analyse"),
    chain: str = CHAIN_OPT,
    asset: str = ASSET_OPT,
    buckets: int = typer.Option(24, "--buckets", "-b", help="Number of time buckets"),
    min_value: Optional[float] = typer.Option(
        None, "--min-value", help="Ignore transfers below this amount (default: per-chain dust level)"),
    include_dust: bool = typer.Option(False, "--include-dust", help="Keep dust-sized transfers"),
):
    """When did the money move? Reveals automated sweeps vs ordinary use."""
    from chainrecon import analysis
    try:
        asset_desc = assets.resolve_asset(asset, chain)
    except ValueError as e:
        console.print(f"[red]Error:[/red] {e}")
        raise typer.Exit(1)
    floor = 0.0 if include_dust else min_value
    try:
        with console.status("Reading transfer history…"):
            tl = analysis.timeline(address, chain, asset_desc, buckets=buckets,
                                   min_value=floor)
    except (chains_mod.ChainError, etherscan.EtherscanError) as e:
        console.print(f"[red]Error:[/red] {e}")
        raise typer.Exit(1)

    if not tl["events"]:
        console.print("[dim]No dated transfers found for this address.[/dim]")
        return

    sym = asset_desc["symbol"] if asset_desc else chains_mod.symbol(chain)
    console.print(render.timeline_chart(tl, sym))
    console.print(f"\n  first activity : {render._ts(str(tl['first_ts']))} UTC")
    console.print(f"  last activity  : {render._ts(str(tl['last_ts']))} UTC")
    console.print(f"  transfers      : {tl['events']}")
    console.print(f"  received / sent: {tl['in_total']:.6f} / {tl['out_total']:.6f} {sym}")
    if tl.get("dust_skipped"):
        console.print(f"  [dim]dust ignored   : {tl['dust_skipped']} tiny transfers "
                      f"(spam sent to well-known addresses; use --include-dust to keep)[/dim]")

    note = analysis.describe_burst(tl["burst"], tl["events"])
    if note:
        style = "bold yellow" if "automated" in note else "dim"
        console.print(f"\n[{style}]{note}[/{style}]")


@app.command()
def assess(
    address: str = typer.Argument(..., help="Address to assess"),
    chain: str = CHAIN_OPT,
    asset: str = ASSET_OPT,
    depth: int = typer.Option(2, "--depth", "-d", help="How far to look at onward flows"),
):
    """What does the evidence support? A stated conclusion, with its reasoning."""
    from chainrecon import assess as assess_mod
    from rich.panel import Panel
    try:
        asset_desc = assets.resolve_asset(asset, chain)
    except ValueError as e:
        console.print(f"[red]Error:[/red] {e}")
        raise typer.Exit(1)

    with console.status("Gathering evidence…"):
        a = assess_mod.assess(address, chain, asset_desc, depth)

    if a.get("error"):
        console.print(f"[red]Error:[/red] {a['error']}")
        raise typer.Exit(1)

    colour = "red" if a["risk"] >= 60 else "yellow" if a["risk"] >= 25 else "green"
    console.print(Panel(_t(a["assessment"]), title="[bold]Assessment[/bold]",
                        border_style=colour, padding=(1, 2)))

    if a["signals"]:
        console.print("\n[bold]What this rests on[/bold]\n")
        for s in a["signals"]:
            c = {"high": "green", "medium": "yellow", "low": "dim"}[s["confidence"]]
            console.print(f"  [bold]{_t(s['name'])}[/bold]  [{c}]{s['confidence']} confidence[/{c}]")
            console.print(f"    observed : {_t(s['observed'])}")
            console.print(f"    means    : {_t(s['implication'])}")
            console.print()

    console.print(f"  risk       : [{colour}]{a['risk']}/100[/{colour}]")
    console.print(f"  confidence : {a['confidence']}")
    console.print(f"  arithmetic : {a['verification']['status']}")

    if a["caveats"]:
        console.print("\n[bold yellow]Read this before quoting the above[/bold yellow]")
        for c in a["caveats"]:
            console.print(f"  • {c}")


def _verdict_style(status: str) -> str:
    return {"verified": "green", "consistent": "cyan", "partial": "yellow",
            "mismatch": "bold red", "unchecked": "dim"}.get(status, "dim")


@app.command()
def verify(
    address: str = typer.Argument(..., help="Address to cross-check"),
    chain: str = CHAIN_OPT,
    asset: str = ASSET_OPT,
    limit: int = typer.Option(1000, "--limit", help="How many transfers to read"),
):
    """Check the tool's own totals against the chain. Run this before trusting a report."""
    from chainrecon import verify as verify_mod
    try:
        asset_desc = assets.resolve_asset(asset, chain)
    except ValueError as e:
        console.print(f"[red]Error:[/red] {e}")
        raise typer.Exit(1)

    with console.status("Re-deriving totals and comparing with the chain…"):
        v = verify_mod.reconcile(address, chain, asset_desc, limit)

    sym = asset_desc["symbol"] if asset_desc else chains_mod.symbol(chain)
    style = _verdict_style(v["status"])
    console.print(f"\n[{style}]{v['status'].upper()}[/{style}]  {verify_mod.headline(v)}\n")

    if v.get("checks"):        # absent when the chain could not be read at all
        t = render.Table(title="Cross-check against the chain", header_style="bold")
        t.add_column("Figure"); t.add_column("Computed", justify="right")
        t.add_column("Chain", justify="right"); t.add_column("", justify="center")
        for c in v["checks"]:
            t.add_row(c["name"], f"{c['computed']:.8f} {sym}",
                      f"{c['chain']:.8f} {sym}", "✓" if c["ok"] else "✗")
        console.print(t)

    console.print(f"\n  transfers analysed : {v['analysed']}")
    if v.get("chain_tx_count") is not None:
        console.print(f"  transactions on chain: {v['chain_tx_count']}")
    for n in v["notes"]:
        console.print(f"  [dim]• {n}[/dim]")


@app.command()
def cluster(
    address: str = typer.Argument(..., help="Bitcoin (bc1…/1…/3…), Litecoin, Dogecoin, Bitcoin Cash or EVM (0x…) address"),
    chain: Optional[str] = typer.Option(None, "--chain", "-c",
                                        help="btc, ltc, doge, or an EVM chain (eth, bsc, …); guessed from the address"),
    checks: int = typer.Option(60, "--checks", help="EVM: how many of the funder's wallets to check"),
    max_addresses: Optional[int] = typer.Option(None, "--max-addresses",
                                                help="UTXO: stop the cluster at this many addresses "
                                                     "(default 500, at most 10,000)"),
    max_reads: Optional[int] = typer.Option(None, "--max-reads",
                                            help="UTXO: member histories to read this run "
                                                 "(default 25, Dogecoin 5, at most 500)"),
    show: int = typer.Option(50, "--show", help="UTXO: how many members to list"),
    as_json: bool = typer.Option(False, "--json", help="UTXO: print the cluster as JSON"),
):
    """Addresses likely owned by the same party.

    Bitcoin, Litecoin, Dogecoin, Bitcoin Cash: common-input ownership, followed transitively and
    stored, so the next run grows the cluster from where it stopped. EVM: gas funding —
    wallets whose first funding came from the same wallet, and wallets this one funded first."""
    chain = chain or ("btc" if not address.lower().startswith("0x") else "eth")
    if chain in config.CHAINS:
        from chainrecon import gascluster
        try:
            with console.status("Finding who set up this wallet and what else they set up…"):
                res = gascluster.cluster(address, chain, max_checks=checks)
        except (chains_mod.ChainError, etherscan.EtherscanError) as e:
            console.print(f"[red]Error:[/red] {e}")
            raise typer.Exit(1)
        console.print(render.gas_cluster_report(res, chains_mod.symbol(chain)))
        console.print("\n[dim]Heuristic (gas-funding): a new wallet needs gas before it can send anything, so its first "
                      "funder set it up. Wallets set up by the same person's wallet are likely one party; a "
                      "funding from an exchange, mixer, bridge or any contract links nothing. A lead, not proof.[/dim]")
        return
    if not chains_mod.is_utxo(chain):
        console.print("[red]Error:[/red] cluster works on Bitcoin, Litecoin, Dogecoin, Bitcoin Cash and EVM chains")
        raise typer.Exit(1)
    from chainrecon import cluster as cluster_mod
    try:
        cluster_mod.check_caps(chain, max_addresses, max_reads)
    except cluster_mod.ClusterError as e:
        console.print(f"[red]Error:[/red] {e}")
        raise typer.Exit(1)
    if show < 0:
        show = 0
    try:
        if as_json:
            res = cluster_mod.grow(address, chain, max_addresses, max_reads)
        else:
            with console.status("Reading member histories…") as st:
                res = cluster_mod.grow(address, chain, max_addresses, max_reads,
                                       progress=lambda r, n, size: st.update(
                                           f"Reading member histories… {r}/{n} read, {size:,} addresses"))
    except cluster_mod.ClusterError as e:
        # a mixer's seed or a member of its cluster (add-custodial-mixers decision 6)
        console.print(f"[red]Error:[/red] {untrusted.rich(str(e))}")
        raise typer.Exit(1)
    if res and res.get("error") and res["size"] == 0:
        console.print(f"[red]Error:[/red] {untrusted.rich(res['error'])}")
        raise typer.Exit(1)
    if res is None:
        msg = "offline: no stored cluster for this address"
        if as_json:
            typer.echo(json.dumps({"cluster": None, "note": msg}))
        else:
            console.print(f"[dim]{msg}[/dim]")
        return
    res["members"] = cluster_mod.with_labels(res["members"])
    if as_json:
        typer.echo(json.dumps(res, indent=2, ensure_ascii=False))
        return
    console.print(render.cluster_report(res, show))


tornado_app = typer.Typer(help="Tornado Cash: pool events stored locally and possible deposit↔withdrawal "
                                 "pairings (heuristic, Ethereum ETH pools).")
app.add_typer(tornado_app, name="tornado")


@tornado_app.command("sync")
def tornado_sync(
    max_requests: int = typer.Option(500, "--max-requests",
                                     help="Etherscan calls this run (default 500, at most 5,000); run again to continue"),
    as_json: bool = typer.Option(False, "--json", help="Print the run's report as JSON"),
):
    """Read the pools' Deposit and Withdrawal events and their senders from Etherscan into the local store.

    The first download takes several runs or minutes; it can be interrupted (Ctrl-C) and continues
    where it stopped. Later runs read only new blocks."""
    from chainrecon import tornado as tornado_mod
    try:
        if as_json:
            rep = tornado_mod.sync(max_requests=max_requests)
        else:
            with console.status("Reading Tornado Cash pool events…") as st:
                rep = tornado_mod.sync(max_requests=max_requests,
                                       progress=lambda m: st.update(untrusted.rich(m)))
    except (ValueError, RuntimeError) as e:
        console.print(f"[red]Error:[/red] {untrusted.rich(str(e))}")
        raise typer.Exit(1)
    if as_json:
        rep = dict(rep, at=list(rep["at"]) if rep.get("at") else None, text=tornado_mod.stop_text(rep))
        typer.echo(json.dumps(rep, indent=2, ensure_ascii=False))
    else:
        for name, n in rep["events"].items():
            console.print(f"  {name} pool: {n:,} new events")
        for name, n in rep["senders"].items():
            console.print(f"  {name}: {n:,} new senders")
        style = "green" if rep["stopped"] == "done" else "yellow"
        console.print(Text(tornado_mod.stop_text(rep), style=style))
    if rep["stopped"].startswith("error"):
        raise typer.Exit(1)


@tornado_app.command("status")
def tornado_status(as_json: bool = typer.Option(False, "--json", help="Print as JSON")):
    """What is stored per pool. Reads nothing from the network."""
    from chainrecon import tornado as tornado_mod, store as store_mod
    st = store_mod.tornado_status("eth")
    if as_json:
        out = {"pools": {p["name"]: dict(st["pools"].get(p["address"], {}), address=p["address"],
                                         stored_to_block=(st["cursors"].get((p["address"], "events")) or {}).get("last_block"))
                         for p in tornado_mod.POOLS},
               "senders": st["senders"]}
        typer.echo(json.dumps(out, indent=2))
        return
    console.print(render.tornado_status_table(st, tornado_mod.POOLS))
    if not st["pools"]:
        console.print(Text(tornado_mod.NOT_SYNCED, style="yellow"))


@tornado_app.command("link")
def tornado_link(
    query: str = typer.Argument(..., help="An Ethereum address or a transaction hash"),
    window: int = typer.Option(30, "--window", help="Days after a deposit (before a withdrawal) to look (1–365)"),
    max_candidates: int = typer.Option(10, "--max-candidates", help="Candidates per deposit or withdrawal (1–50)"),
    read_histories: int = typer.Option(0, "--read-histories",
                                       help="Read the histories of the address and of the best N other sides "
                                            "first (0–25; uses the network)"),
    as_json: bool = typer.Option(False, "--json", help="Print as JSON"),
):
    """Possible withdrawals of an address's Tornado Cash deposits, and possible deposits of its withdrawals.

    Heuristic leads with method and confidence, from the locally synced pool events; never a label."""
    from chainrecon import tornado as tornado_mod
    try:
        res = tornado_mod.link(query, "eth", window, max_candidates, read_histories)
    except ValueError as e:
        console.print(f"[red]Error:[/red] {untrusted.rich(str(e))}")
        raise typer.Exit(1)
    if as_json:
        typer.echo(json.dumps(res, indent=2, ensure_ascii=False))
        return
    console.print(render.tornado_link_report(res))


domain_app = typer.Typer(help="Websites: is a domain on MetaMask's or ScamSniffer's phishing list? "
                              "Offline; no domain is sent anywhere.")
app.add_typer(domain_app, name="domain")

_DOMAIN_STYLE = {"blocked": "bold red", "blocked-page": "bold red", "lookalike": "yellow",
                 "disputed": "yellow", "allowlisted": "green", "unlisted": "dim", "no-list": "yellow",
                 "not-a-domain": "dim"}


@domain_app.command("check")
def domain_check(
    inputs: List[str] = typer.Argument(..., help="Domains or URLs, e.g. claim-x.app or https://claim-x.app/airdrop"),
    as_json: bool = typer.Option(False, "--json", help="Print as JSON"),
):
    """Is this website a known phishing site? Answers from the lists `update-labels` downloaded
    (MetaMask eth-phishing-detect, ScamSniffer), naming each list that matched. A site missing
    from them may still be phishing; a match is about the website, never a label on an address."""
    from chainrecon.labels import domains as domains_mod
    if len(inputs) > domains_mod.MAX_INPUTS:
        console.print(f"[red]At most {domains_mod.MAX_INPUTS:,} domains per run[/red] "
                      f"({len(inputs):,} given); nothing was checked.")
        raise typer.Exit(2)
    results = [domains_mod.check(x) for x in inputs]
    if as_json:
        typer.echo(json.dumps({"sources": domains_mod.sources_info(), "results": results}, indent=2))
        return
    for r in results:
        shown = r["host"] + (f"/{r['path']}" if r["path"] else "") if r["host"] else r["input"]
        line = Text()
        line.append(untrusted.plain(shown), style="bold")
        line.append("  ")
        line.append(r["text"], style=_DOMAIN_STYLE.get(r["verdict"], ""))
        console.print(line)


mixers_app = typer.Typer(help="Custodial mixers: curated records, their published addresses and the clusters "
                                "grown from them (heuristic).")
app.add_typer(mixers_app, name="mixers")


def _mixer_or_exit(name: str) -> dict:
    from chainrecon import mixers as mixers_mod
    try:
        return mixers_mod.find(name)
    except LookupError as e:
        console.print(f"[red]Error:[/red] {untrusted.rich(str(e))}")
        raise typer.Exit(1)


def _mixer_cluster_line(k) -> str:
    if not k:
        return "no stored cluster"
    state = "complete" if k["complete"] else "incomplete"
    as_of = f", as of {render._day(k['updated_at'])}" if k.get("updated_at") else ""
    return f"{k['size']:,} addresses, {k['confidence']}, {state}{as_of}"


@mixers_app.command("list")
def mixers_list():
    """The custodial mixers ChainRecon knows, their seeds and their stored clusters."""
    from chainrecon import mixers as mixers_mod, store as store_mod, cluster as cluster_mod
    t = Table(title="Custodial mixers", header_style="bold")
    for col in ("Mixer", "Ended", "Seeds", "Stored cluster (heuristic)"):
        t.add_column(col)
    for rec in mixers_mod.catalogue():
        m = rec["mixer"]
        sd = mixers_mod.seeds(rec)["seeds"]
        n_list = sum(1 for x in sd if x["kind"] == "list")
        n_doc = sum(1 for x in sd if x["kind"] == "document")
        lines = []
        for ch in m.get("chains") or ["btc"]:
            cid = store_mod.cluster_seeded(ch, cluster_mod.METHOD, rec["id"])
            k = cluster_mod.result(store_mod.cluster_load(cid)) if cid is not None else None
            lines.append(f"{ch}: {_mixer_cluster_line(k)}")
        t.add_row(Text(rec["name"]), Text(f"{m.get('ended', '?')} ({m.get('ended_how', '?')})"),
                  f"{n_list} from lists, {n_doc} from documents", Text("; ".join(lines)))
    console.print(t)
    console.print("[dim]A seed is an address a cited source attributes to the mixer; the cluster grown from the "
                  "seeds is a heuristic. mixers show NAME lists them.[/dim]")


def _print_mixer(res: dict, show: int, sources: bool):
    rec = res["mixer"]
    m = rec.get("mixer") or {}
    from chainrecon.labels import labels as labels_mod
    full = labels_mod.entity(rec["id"]) or {}
    console.print(Text(f"{rec['name']} — custodial mixer ({', '.join(m.get('chains') or [])}); "
                       f"ended {m.get('ended', '?')} ({m.get('ended_how', '?')})", style="bold"))
    if sources:
        console.print(Text(f"  source: {full.get('source') or ''}"))
        console.print(Text(f"  risk mixer: {full.get('risk_source') or ''}"))
        for c in m.get("checked") or []:
            console.print(Text(f"  checked: {c}", style="dim"))
    seeds_ = res["seeds"]
    if seeds_ and not sources:
        n_doc = sum(1 for x in seeds_ if x["kind"] == "document")
        console.print(Text(f"  {len(seeds_)} published addresses ({len(seeds_) - n_doc} from sanctions lists, "
                           f"{n_doc} from documents); mixers show lists them", style="dim"))
    elif seeds_:
        t = Table(title=f"Seeds ({len(seeds_)})", header_style="bold")
        for col in ("Address", "Chain", "Kind", "Basis", "Note"):
            t.add_column(col)
        for x in seeds_[:show] if show else seeds_:
            note = "spelling lost — import again" if x["spelling_lost"] else ""
            t.add_row(Text(untrusted.plain(x["address"])), x["chain"], x["kind"],
                      Text(untrusted.plain(x["basis"])), note)
        gone = [x for k in (res.get("clusters") or {}).values() for x in (k or {}).get("seeds") or [] if x.get("gone")]
        for x in gone:
            t.add_row(Text(untrusted.plain(x["address"])), "", "", Text(untrusted.plain(x.get("basis") or "")),
                      "gone: no longer listed")
        console.print(t)
    for n in res.get("notes") or []:
        if sources and n.startswith("no published addresses found"):
            n = "no published addresses found in the documents checked above"
        console.print(Text(f"  {n}", style="yellow"))
    for ch, k in (res.get("clusters") or {}).items():
        if k is None:
            console.print(Text(f"  {ch}: no stored cluster", style="dim"))
            continue
        from chainrecon import cluster as cluster_mod
        # every member's own label, as `cluster` does: labelled members and leads are listed in full
        k["members"] = cluster_mod.with_labels(k["members"])
        console.print(render.cluster_report(k, show))


@mixers_app.command("show")
def mixers_show(
    name: str = typer.Argument(..., help="Blender.io, Sinbad, ChipMixer or Bitcoin Fog (any spelling)"),
    show: int = typer.Option(50, "--show", help="How many cluster members to list"),
    as_json: bool = typer.Option(False, "--json", help="Print as JSON"),
):
    """A mixer's sources, its seeds and its stored cluster. Reads nothing from the network."""
    from chainrecon import mixers as mixers_mod, store as store_mod, cluster as cluster_mod
    rec = _mixer_or_exit(name)
    sd = mixers_mod.seeds(rec)
    res = {"mixer": {"id": rec["id"], "name": rec["name"], "mixer": rec["mixer"]}, "seeds": sd["seeds"],
           "notes": sd["notes"], "clusters": {}}
    for ch in rec["mixer"].get("chains") or ["btc"]:
        cid = store_mod.cluster_seeded(ch, cluster_mod.METHOD, rec["id"])
        res["clusters"][ch] = cluster_mod.result(store_mod.cluster_load(cid), offline=chains_mod.OFFLINE) \
            if cid is not None else None
    if as_json:
        for k in res["clusters"].values():
            if k:
                k["members"] = cluster_mod.with_labels(k["members"])
        typer.echo(json.dumps(res, indent=2, ensure_ascii=False))
        return
    _print_mixer(res, max(show, 0), sources=True)


@mixers_app.command("grow")
def mixers_grow(
    name: str = typer.Argument(..., help="Blender.io, Sinbad, ChipMixer or Bitcoin Fog (any spelling)"),
    max_reads: Optional[int] = typer.Option(None, "--max-reads",
                                            help="Histories to read this run, seeds first (default 25, at most 500)"),
    max_addresses: Optional[int] = typer.Option(None, "--max-addresses",
                                                help="Stop the cluster at this many addresses "
                                                     "(default 2,000, at most 10,000)"),
    show: int = typer.Option(50, "--show", help="How many members to list"),
    as_json: bool = typer.Option(False, "--json", help="Print as JSON"),
):
    """Grow the mixer's common-input cluster from all its published addresses (heuristic).

    Seeds are read first; the next run continues from what is not read yet. Offline it
    shows the stored cluster."""
    from chainrecon import mixers as mixers_mod, cluster as cluster_mod
    rec = _mixer_or_exit(name)
    try:
        if as_json:
            res = mixers_mod.grow(rec, max_reads, max_addresses)
        else:
            with console.status("Reading the mixer's histories, seeds first…") as st:
                res = mixers_mod.grow(rec, max_reads, max_addresses,
                                      progress=lambda r, n, size: st.update(
                                          f"Reading the mixer's histories… {r}/{n} read, {size:,} addresses"))
    except cluster_mod.ClusterError as e:
        console.print(f"[red]Error:[/red] {untrusted.rich(str(e))}")
        raise typer.Exit(1)
    if chains_mod.OFFLINE:
        res["notes"].append("offline — stored cluster only")
    if as_json:
        for k in res["clusters"].values():
            if k:
                k["members"] = cluster_mod.with_labels(k["members"])
        typer.echo(json.dumps(res, indent=2, ensure_ascii=False))
        return
    _print_mixer(res, max(show, 0), sources=False)


hacks_app = typer.Typer(help="Hack incidents: a curated catalogue with primary sources and the addresses they cite. "
                              "Law-enforcement and court citations label their addresses (dataset hacks-le); "
                              "name links and other citations are context only.")
app.add_typer(hacks_app, name="hacks")



def _hack_or_exit(name: str) -> dict:
    from chainrecon import hacks as hacks_mod
    try:
        return hacks_mod.find(name)
    except LookupError as e:
        console.print(f"[red]Error:[/red] {untrusted.rich(str(e))}")
        raise typer.Exit(1)


def _hack_line(rec: dict) -> str:
    from chainrecon import hacks as hacks_mod
    return hacks_mod.summary(rec)


@hacks_app.command("list")
def hacks_list(
    chain: Optional[str] = typer.Option(None, "--chain", help="Only incidents whose sources name this chain"),
    since: Optional[str] = typer.Option(None, "--since", help="Only incidents on or after YYYY, YYYY-MM or YYYY-MM-DD"),
    as_json: bool = typer.Option(False, "--json", help="Print as JSON"),
):
    """The incidents in the catalogue, newest first, with how many addresses each cites
    and how many imported hack labels are linked to it by name. Reads nothing from the network."""
    from chainrecon import hacks as hacks_mod
    if since is not None and not hacks_mod.valid_date(since):
        raise typer.BadParameter("must be YYYY, YYYY-MM or YYYY-MM-DD", param_hint="--since")
    ch = (chain or "").strip().lower()
    recs = [r for r in hacks_mod.catalogue()
            if (not ch or ch in r["chains"]) and (since is None or hacks_mod.since_ok(r, since))]
    n = hacks_mod.counts()
    if as_json:
        typer.echo(json.dumps({"incidents": [dict(r, addresses_cited=n[r["id"]]["cited"],
                                                  addresses_linked=n[r["id"]]["linked"],
                                                  ambiguous=n[r["id"]]["ambiguous"]) for r in recs]},
                              indent=2, ensure_ascii=False))
        return
    if not recs:
        console.print("[dim]No incident matches.[/dim]")
        return
    t = Table(title="Hack incidents", header_style="bold")
    for col in ("Date", "Id", "Name", "Victim", "Chains", "Loss (as stated)", "Cited", "Linked by name"):
        t.add_column(col)
    for r in recs:
        c = n[r["id"]]
        t.add_row(r["date"], r["id"], Text(r["name"]), r["victim"]["kind"],
                  ", ".join(r["chains"]) or "not stated", Text((r.get("loss") or {}).get("stated") or ""),
                  f"{c['cited']:,}", f"{c['linked']:,}" + (f" ({c['ambiguous']:,} ambiguous)" if c["ambiguous"] else ""))
    console.print(t)
    console.print("[dim]Cited: addresses a primary source lists. Linked by name: imported hack labels whose name "
                  "matches the incident (not checked against a post-mortem). hacks show ID lists them.[/dim]")


@hacks_app.command("show")
def hacks_show(
    name: str = typer.Argument(..., help="Incident id (bybit-2025) or its name, any case"),
    as_json: bool = typer.Option(False, "--json", help="Print as JSON"),
):
    """An incident: what happened, its sources, who attributes it and its addresses by chain
    (cited, then linked by name), at most 1,000 rows. Reads nothing from the network."""
    from chainrecon import hacks as hacks_mod
    rec = _hack_or_exit(name)
    ad = hacks_mod.addresses(rec["id"])
    rows = sorted(ad["cited"], key=lambda r: (r["chain"], r["via"], r["address"])) + ad["linked"]
    shown, more = rows[:hacks_mod.MAX_ROWS], max(len(rows) - hacks_mod.MAX_ROWS, 0)
    if as_json:
        out = {k: v for k, v in rec.items() if k != "addresses"}
        out.update(addresses=[{k: v for k, v in r.items() if k != "incident"} for r in shown],
                   addresses_total=len(rows), more=more, ambiguous=ad["ambiguous"])
        typer.echo(json.dumps(out, indent=2, ensure_ascii=False))
        return
    console.print(Text(_hack_line(rec), style="bold"))
    v = rec["victim"]
    console.print(Text(f"  id: {rec['id']}; victim: {v['name']} ({v['kind']}); chains: "
                       f"{', '.join(rec['chains']) or 'not stated'}"))
    if rec.get("date_note"):
        console.print(Text(f"  date: {rec['date_note']}", style="dim"))
    console.print(Text(f"  how: {rec['how']}"))
    if rec.get("loss"):
        console.print(Text(f"  loss: {rec['loss']['stated']} — {rec['loss']['source']}"))
    att = rec.get("attribution")
    if att:
        console.print(Text(f"  attribution: {att['actor']}, per {att['by']} — {att['url']}"))
    for s_ in rec["sources"]:
        console.print(Text(f"  source ({s_['kind']}): {s_['title']} — {s_['url']}"))
    console.print(Text(f"  checked: {rec['checked']}", style="dim"))
    if not rows:
        console.print(Text("  No cited or name-linked addresses.", style="dim"))
    by_chain: dict = {}
    for r in shown:
        by_chain.setdefault(r["chain"] or "?", []).append(r)
    for ch_, lst in by_chain.items():
        t = Table(title=f"{ch_} ({len(lst):,})", header_style="bold")
        for col in ("Address", "Link", "From"):
            t.add_column(col)
        for r in lst:
            if r["link"] == "cited":
                frm = f"{r['via']}: {r['role']} — {r['source']}"
            else:
                frm = f"{r['via']} \"{r['upstream_name']}\""
            link = ("cited · labels" if r.get("labels") else "cited") if r["link"] == "cited" else "linked by name"
            t.add_row(Text(untrusted.plain(r["address"])), link,
                      Text(untrusted.plain(frm)))
        console.print(t)
    if more:
        console.print(Text(f"  and {more:,} more", style="yellow"))
    if ad["linked"]:
        console.print(Text(f"  {hacks_mod.LINK_CAVEAT}", style="dim"))
    if ad["ambiguous"]:
        console.print(Text(f"  {ad['ambiguous']:,} hack labels match this incident and another by name; "
                           "linked to neither", style="dim"))
    console.print(Text(f"  {hacks_mod.CONTEXT_NOTE}.", style="dim"))


store_app = typer.Typer(help="Inspect and manage locally stored chain data.")
app.add_typer(store_app, name="store")


@store_app.command("info")
def store_info():
    """What is held locally — re-analysis of this data needs no network."""
    from chainrecon import store as store_mod
    s = store_mod.stats()
    console.print(f"  transfers stored : [bold]{s['transfers']}[/bold]")
    console.print(f"  addresses fetched: [bold]{s['addresses']}[/bold]")
    for ch, n in sorted(s["by_chain"].items(), key=lambda kv: -kv[1]):
        console.print(f"     {ch:<10} {n}")
    console.print(f"  clusters stored  : [bold]{s['clusters']}[/bold] ({s['cluster_members']} addresses; "
                  "store clusters lists them)")
    console.print(f"  file             : {s['path']}")
    console.print(f"  size             : {s['size_bytes']/1024:.0f} KB")
    if s["addresses"]:
        console.print("\n[dim]Add --offline to any command to work from this alone.[/dim]")


@store_app.command("clear")
def store_clear(
    yes: bool = typer.Option(False, "--yes", "-y", help="Don't ask for confirmation"),
):
    """Delete everything stored locally (chain data can always be re-fetched)."""
    from chainrecon import store as store_mod
    if not yes:
        s = store_mod.stats()
        confirm = typer.confirm(f"Delete {s['transfers']} stored transfers?")
        if not confirm:
            console.print("[dim]Kept.[/dim]")
            raise typer.Exit()
    store_mod.clear()
    console.print("[green]✓ Local store cleared.[/green]")


@store_app.command("clusters")
def store_clusters():
    """Stored heuristic address clusters (cluster ADDRESS grows or shows one)."""
    from chainrecon import store as store_mod
    rows = store_mod.cluster_list()
    if not rows:
        console.print("[dim]No stored clusters.[/dim]")
        return
    t = Table(title="Stored clusters (heuristic)", header_style="bold")
    for col in ("Chain", "Seed", "Method", "Addresses", "Confidence", "State", "Updated"):
        t.add_column(col)
    for r in rows:
        state = "complete" if r["complete"] else "incomplete: " + untrusted.plain(r["stop_reason"] or "")
        seed = untrusted.plain(r["seed"])
        if r.get("seed_entity"):
            from chainrecon import mixers as mixers_mod
            seed = f"{mixers_mod.name_of(r['seed_entity'])} mixer (published addresses; mixers show)"
        t.add_row(r["chain"], Text(seed), r["method"], f"{r['size']:,}",
                  r["confidence"] or "", Text(state), render._day(r["updated_at"]))
    console.print(t)


@store_app.command("link")
def store_link(
    src: str = typer.Argument(..., help="Start address"),
    dst: str = typer.Argument(..., help="Address to look for"),
    chain: str = CHAIN_OPT,
    hops: int = typer.Option(4, "--hops", "-H", help="Maximum hops to search"),
):
    """Are two addresses connected in the data already collected?"""
    from chainrecon import store as store_mod
    path = store_mod.path_exists(chain, src, dst, hops)
    if not path:
        console.print("[dim]No path found in stored data. Trace both addresses first, "
                      "or raise --hops.[/dim]")
        raise typer.Exit(1)
    console.print(f"[green]Connected in {len(path)-1} hop(s):[/green]\n")
    for i, a in enumerate(path):
        console.print(("  " * i) + ("└─▶ " if i else "") + a)


@app.command()
def chains():
    """List supported chains."""
    console.print("[bold]EVM[/bold] (Etherscan v2, needs ETHERSCAN_API_KEY):")
    for name, cid in config.CHAINS.items():
        if name in config.KEYLESS_EVM_APIS:
            continue
        paid = ("  (paid Etherscan plan only)" if name in config.PAID_PLAN_CHAINS
                else "  (free, shared daily quota)" if name in config.SHARED_QUOTA_CHAINS else "")
        if name in config.BLOCKSCOUT_API:
            paid = ("  (paid Etherscan plan, or Blockscout: api.blockscout.com with BLOCKSCOUT_API_KEY, "
                    "else " + config.BLOCKSCOUT_API[name].split("/")[2] + ")")
        elif name in config.BLOCKSCOUT_CHAIN_ID:
            paid = "  (paid Etherscan plan, or Blockscout: api.blockscout.com with BLOCKSCOUT_API_KEY only)"
        console.print(f"  {name:<10} chainid {cid}{paid}")
    if config.KEYLESS_EVM_APIS:
        console.print("\n[bold]EVM[/bold] (no API key needed):")
        for name, api in config.KEYLESS_EVM_APIS.items():
            limit = f"; {api['daily']}" if api.get("daily") else ""
            console.print(f"  {name:<10} chainid {config.CHAINS[name]} — {api['name']}{limit}")
    console.print("\n[bold]Non-EVM[/bold] (no API key needed):")
    console.print("  btc        Bitcoin — mempool.space (UTXO)")
    console.print("  ltc        Litecoin — litecoinspace.org (UTXO)")
    console.print("  doge       Dogecoin — BlockCypher (UTXO; free tier ~100 requests an hour)")
    console.print("  bch        Bitcoin Cash — Haskoin, api.haskoin.com (UTXO; CashAddr)")
    console.print("  tron       Tron — TronGrid (TRX + USDT-TRC20)")
    console.print("  sol        Solana — public JSON-RPC")
    console.print("  ton        TON — toncenter (TON + jettons such as USDT)")
    console.print("  xrp        XRP Ledger — xrplcluster.com (XRP + issued tokens)")


@app.command()
def serve(
    host: str = typer.Option("127.0.0.1", "--host", help="Host to bind"),
    port: int = typer.Option(8000, "--port", "-p", help="Port to serve on"),
    graph_nodes: int = typer.Option(300, "--graph-nodes",
                                    help="Step graph: most addresses drawn, a summary node counts as one (50-1000)"),
    graph_transfers: int = typer.Option(3000, "--graph-transfers",
                                        help="Step graph: most transfers held, summarised ones included (100-10000)"),
    graph_fanout: int = typer.Option(20, "--graph-fanout",
                                     help="Step graph: counterparties drawn per step and direction before "
                                          "the rest collapse into a summary node (5-100)"),
):
    """Launch the local web UI (interactive graph) in your browser."""
    from chainrecon import steptrace
    try:
        limits = steptrace.limits(graph_nodes, graph_transfers, graph_fanout)
    except ValueError as e:
        console.print(f"[red]{e}[/red]")
        raise typer.Exit(2)
    try:
        from chainrecon import webapp
    except ImportError:
        console.print("[red]Flask is not installed.[/red] Run: pip install -e '.[web]' in the ChainRecon folder  "
                      "(or pip install flask)")
        raise typer.Exit(1)
    info = webapp.where()
    console.print(f"[green]ChainRecon web UI[/green] → http://{host}:{port}  (Ctrl-C to stop)")
    console.print(f"[dim]serving: {info['index_html']}[/dim]")
    console.print(f"[dim]         {info['size']} bytes, modified {info['modified']}[/dim]")
    if not info["editable"]:
        console.print("[yellow]![/yellow] Running from an installed copy, not your source tree — "
                      "edits to src/ will NOT appear.\n"
                      "  Fix with: [bold]pip uninstall -y chainrecon && pip install -e \".[web]\"[/bold]")
    webapp.serve(host=host, port=port, limits=limits)


# ---- watch: monitor addresses and alert on movement / cash-out ----
watch_app = typer.Typer(help="Monitor addresses and alert when funds move (esp. to an exchange).")
app.add_typer(watch_app, name="watch")


@watch_app.command("add")
def watch_add(
    address: str = typer.Argument(..., help="Address to watch"),
    chain: str = CHAIN_OPT,
    note: str = typer.Option("", "--note", "-n", help="A label for this case, e.g. 'my stolen USDT'"),
):
    """Add an address to the watchlist (alerts only on activity from now on)."""
    try:
        watch_mod.add(address, chain, note)
    except (watch_mod.WatchError, chains_mod.ChainError) as e:
        console.print(f"[red]Error:[/red] {e}")
        raise typer.Exit(1)
    console.print(f"[green]✓ Watching[/green] {address} ({chain})"
                  + (f" — {note}" if note else ""))


@watch_app.command("list")
def watch_list():
    """Show the watchlist."""
    d = watch_mod.all_watched()
    if not d:
        console.print("[dim]Watchlist is empty. Add one with "
                      "`chainrecon watch add ADDRESS --chain tron`[/dim]")
        return
    for addr, m in d.items():
        console.print(f"  {addr}  ({m.get('chain','eth')})"
                      + (f"  — {m['note']}" if m.get("note") else ""))


@watch_app.command("remove")
def watch_remove(address: str = typer.Argument(..., help="Address to stop watching")):
    """Remove an address from the watchlist."""
    if watch_mod.remove(address):
        console.print(f"[green]✓ Removed[/green] {address}")
    else:
        console.print("[dim]Address was not on the watchlist.[/dim]")


def _render_alert(e: dict) -> None:
    icon = {"high": "🚨", "move": "🔔", "info": "•"}.get(e["sev"], "•")
    style = {"high": "bold red", "move": "yellow", "info": "dim"}.get(e["sev"], "white")
    when = render._ts(str(e["timestamp"]))
    line = (f"{icon} [{style}]{e['sev'].upper()}[/{style}]  {e['address'][:12]}…"
            + (f" ({e['note']})" if e.get("note") else "")
            + f"  {e['value']:,.4f} {e.get('symbol', '')}  {e['reason']}  [dim]{when}[/dim]")
    if e["sev"] == "high":
        console.bell()  # audible bell for cash-out events
    console.print(line)


@watch_app.command("run")
def watch_run(
    interval: int = typer.Option(300, "--interval", "-i", help="Seconds between checks"),
    once: bool = typer.Option(False, "--once", help="Check a single time and exit (good for cron)"),
    telegram: bool = typer.Option(False, "--telegram", help="Also send alerts to Telegram "
                                  "(set CHAINRECON_TG_TOKEN and CHAINRECON_TG_CHAT)"),
):
    """Poll the watchlist and alert on new activity. Loud alert on likely cash-out."""
    if not watch_mod.all_watched():
        console.print("[dim]Watchlist is empty. Add one with "
                      "`chainrecon watch add ADDRESS --chain tron`[/dim]")
        raise typer.Exit(1)

    def _pass():
        alerts = watch_mod.poll_once()
        if not alerts:
            console.print(f"[dim]{render._ts(str(int(time.time())))} — no new activity[/dim]")
            return
        dust = {}
        for e in alerts:
            if e["sev"] == "dust":           # one line per address, not one per speck
                dust[e["address"]] = dust.get(e["address"], 0) + 1
                continue
            _render_alert(e)
            if telegram and e["sev"] in ("high", "move"):
                msg = (f"ChainRecon {e['sev'].upper()} ({e.get('chain', '')}): {e['address']} "
                       f"{e['value']:,.4f} {e.get('symbol', '')} {e['reason']}"
                       + (f"\n{e['explorer']}" if e.get("explorer") else ""))
                watch_mod.telegram_notify(msg)
        for addr, n in dust.items():
            console.print(f"[dim]  {addr[:12]}… {n} zero/dust transfer(s) — likely address "
                          "poisoning; never copy an address from this wallet's history[/dim]")

    if once:
        _pass()
        return
    console.print(f"[green]Watching {len(watch_mod.all_watched())} address(es)[/green] "
                  f"every {interval}s. Ctrl-C to stop.")
    try:
        while True:
            _pass()
            time.sleep(interval)
    except KeyboardInterrupt:
        console.print("\n[dim]Stopped.[/dim]")


# ---------------------------------------------------------------- cases
case_app = typer.Typer(help="Keep an investigation as a file: addresses, roles, notes, what changed.")
app.add_typer(case_app, name="case")
CASE_ARG = typer.Argument(..., help="Case name (kept in ~/.chainrecon/cases) or a path to a .json case file")


def _case_call(fn, *a, **kw):
    from chainrecon import case as case_mod
    try:
        return fn(*a, **kw)
    except (case_mod.CaseError, chains_mod.ChainError) as e:
        console.print(f"[red]Error:[/red] {e}")
        raise typer.Exit(1)


@case_app.command("new")
def case_new(name: str = CASE_ARG,
             note: str = typer.Option("", "--note", "-n", help="What the case is about")):
    """Start a case."""
    from chainrecon import case as case_mod
    p = _case_call(case_mod.new, name, note)
    console.print(f"[green]✓ Case created[/green] {p}\n[dim]Add addresses with "
                  f"`chainrecon case add {name} ADDRESS --chain … --role suspect`[/dim]")


@case_app.command("list")
def case_list():
    """Cases in ~/.chainrecon/cases."""
    from chainrecon import case as case_mod
    cases = case_mod.all_cases()
    if not cases:
        console.print("[dim]No cases yet. Start one with `chainrecon case new NAME`.[/dim]")
        return
    t = render.Table(header_style="bold")
    for c in ("Case", "Addresses", "Notes", "Updated (UTC)"):
        t.add_column(c)
    for c in cases:
        t.add_row(c["name"], str(c["addresses"]), str(c["notes"]), render._ts(str(c["updated"] or 0)))
    console.print(t)


@case_app.command("add")
def case_add(name: str = CASE_ARG,
             address: str = typer.Argument(..., help="Address to add"),
             chain: str = CHAIN_OPT,
             role: str = typer.Option("other", "--role", "-r",
                                      help="victim, suspect, intermediary, exchange, mixer, bridge or other"),
             note: str = typer.Option("", "--note", "-n", help="Why it is in the case")):
    """Add an address to a case (adding it again updates its role and note)."""
    from chainrecon import case as case_mod
    a = _case_call(case_mod.add, name, address, chain, role, note)
    console.print(f"[green]✓[/green] {a['address']} ({a['chain']}) as {a['role']}"
                  + (f" — {a['note']}" if a.get("note") else ""))


@case_app.command("remove")
def case_remove(name: str = CASE_ARG, address: str = typer.Argument(..., help="Address to drop"),
                chain: Optional[str] = typer.Option(None, "--chain", "-c", help="Only on this chain")):
    """Drop an address from a case."""
    from chainrecon import case as case_mod
    if _case_call(case_mod.remove, name, address, chain):
        console.print(f"[green]✓ Removed[/green] {address}")
    else:
        console.print("[dim]That address is not in the case.[/dim]")


@case_app.command("note")
def case_note(name: str = CASE_ARG, text: str = typer.Argument(..., help="The note")):
    """Add a timestamped note to the case log."""
    from chainrecon import case as case_mod
    _case_call(case_mod.note, name, text)
    console.print("[green]✓ Noted[/green]")


@case_app.command("show")
def case_show(name: str = CASE_ARG):
    """The case: its addresses with current labels, the last snapshot, the log."""
    from chainrecon import case as case_mod
    c = _case_call(case_mod.load, name)
    console.print(f"[bold]{c['name']}[/bold]  [dim]{c['_path']}[/dim]")
    if c["addresses"]:
        t = render.Table(header_style="bold")
        for col in ("Role", "Chain", "Address", "Label", "Note", "Last snapshot"):
            t.add_column(col)
        for a in c["addresses"]:
            s = a.get("snapshot") or {}
            snap = "—" if not s else (
                (f"{s['balance']:,.8f}" if s.get("balance") is not None else "?") + " "
                f"{chains_mod.symbol(a['chain'])} · seen "
                + (render._ts(str(s['last_seen'])) if s.get("last_seen") else "never")
                + f" · taken {render._ts(str(s['at']))}")
            t.add_row(_t(a["role"]), _t(a["chain"]), _t(a["address"]), _t(labels.label_of(a["address"]) or ""),
                      _t(a.get("note") or ""), snap)
        console.print(t)
    else:
        console.print("[dim]No addresses yet.[/dim]")
    for n in c.get("notes", []):
        console.print(f"  [dim]{render._ts(str(n['at']))}[/dim]  {_t(n['text'])}")
    from chainrecon.labels import domains as domains_mod
    dd = domains_mod.case_domains(c)
    if dd["domains"]:
        t = render.Table(title="Domains in notes", header_style="bold")
        for col in ("Domain", "Verdict", "Found in"):
            t.add_column(col)
        for r in dd["domains"]:
            t.add_row(Text(r["domain"]), Text(r["text"], style=_DOMAIN_STYLE.get(r["verdict"], "")),
                      Text(", ".join(domains_mod.where_text(w, lambda at: render._ts(str(at)))
                                     for w in r["found_in"])))
        console.print(t)
        if dd["more"]:
            console.print(f"[dim]{dd['more']} more domains in the notes are not listed here.[/dim]")
        if not dd["list"]:
            console.print(Text(domains_mod.NO_LIST, style="yellow"))
    from chainrecon import casefile, hacks
    inc = casefile.incidents(c)
    if inc["incidents"]:
        t = render.Table(title="Incidents touched", header_style="bold")
        for col in ("Incident", "Case address", "How it is tied"):
            t.add_column(col)
        for r in inc["incidents"]:
            for i, tie in enumerate(r["ties"]):
                t.add_row(Text(r["head"] if i == 0 else ""), Text(tie["address"]), Text(hacks.tie_text(tie)))
        console.print(t)
        if inc["more"]:
            console.print(f"[dim]{inc['more']} more incidents are touched and not listed.[/dim]")
        if any(tie["link"] == "name" for r in inc["incidents"] for tie in r["ties"]):
            console.print(Text(hacks.LINK_CAVEAT, style="dim"))
        console.print(Text(inc["note"], style="dim"))
    gs = case_mod.graphs(c)
    if gs:
        t = render.Table(title="Step graphs", header_style="bold")
        for col in ("#", "Title", "Chain", "Seed", "Addresses", "Transfers", "Added"):
            t.add_column(col)
        for g in gs:
            t.add_row(str(g["n"]), _t(g.get("title") or ""), _t(str(g.get("chain") or "")),
                      _t(str(g.get("seed") or "")), str(g.get("addresses")), str(g.get("transfers")),
                      render._ts(str(g["added"])) if g.get("added") else "")
        console.print(t)


@case_app.command("add-graph")
def case_add_graph(name: str = CASE_ARG,
                   file: str = typer.Argument(..., help="An investigation file saved from the web UI"),
                   title: str = typer.Option("", "--title", "-t", help="What this graph shows")):
    """Keep a step graph saved from the web UI with the case (checked first)."""
    from chainrecon import case as case_mod
    g = _case_call(case_mod.add_graph, name, file, title)
    console.print(f"[green]✓ Graph {g['n']} added[/green]  {_t(g['chain'])} · {_t(g['seed'])} · "
                  f"{g['addresses']} addresses · {g['transfers']} transfers")


@case_app.command("export")
def case_export(name: str = CASE_ARG,
                out: Path = typer.Option(Path.home() / "chainrecon-reports", "--out", "-o", help="Folder to save into"),
                graph: List[int] = typer.Option([], "--graph", "-g", help="Graph number (repeat; default: all)"),
                group: str = typer.Option("none", "--group", help="none, entity or cluster"),
                fmt: str = typer.Option("html", "--format", "-f",
                                        help="html (HTML + JSON + PDF) or graphml, gexf, csv for one --graph")):
    """Write the case as a file to hand over — its addresses, notes and step graphs.
    Nothing is fetched: labels, entities and clusters are this machine's."""
    from chainrecon import casefile
    if fmt not in ("html",) + tuple(casefile.LINK_FORMATS):
        console.print(f"[red]Error:[/red] --format must be html, {', '.join(casefile.LINK_FORMATS)}")
        raise typer.Exit(1)
    if fmt != "html":
        if len(graph) != 1:
            console.print(f"[red]Error:[/red] --format {fmt} takes exactly one --graph")
            raise typer.Exit(1)
        p = _case_call(casefile.write_graph, name, graph[0], fmt, out, group)
        console.print(f"[green]✓ Graph {graph[0]} written[/green]  {p}")
        return
    r = _case_call(casefile.write, name, out, graph or None, group)
    for p in r["paths"]:
        console.print(f"[green]✓ Saved[/green] {p}")
    if r["pdf_note"]:
        console.print(f"[yellow]{_t(r['pdf_note'])}[/yellow]")
    console.print(f"[dim]SHA-256 of the JSON: {r['digest']} · nothing was fetched[/dim]")


@case_app.command("patterns")
def case_patterns(name: str = CASE_ARG,
                  graph: List[int] = typer.Option([], "--graph", "-g", help="Graph number (repeat; default: all)")):
    """Flow patterns (fan-out, fan-in, gather-scatter, scatter-gather, cycle, bipartite,
    stack) in the case's step graphs — leads, not labels. Nothing is fetched."""
    from chainrecon import case as case_mod, casefile
    case = _case_call(case_mod.load, name)
    chosen = _case_call(casefile._choose, case, graph or None)
    if not chosen:
        console.print("[dim]The case has no step graphs.[/dim]")
        return
    for g in chosen:
        d = _case_call(casefile.graph_data, g)
        console.print(Text(untrusted.plain(f"Graph {d['n']}" + (f" — {d['title']}" if d["title"] else "")
                                           + f" ({d['chain']}, {d['transfers']} transfers)"), style="bold"))
        pj = d["patterns"]
        if not pj["items"]:
            console.print("  [dim]No flow pattern found.[/dim]")
        for x in pj["items"]:
            console.print(Text(untrusted.plain(f"  ↳ {x['line']}"), style="magenta"))
        for n in pj["notes"]:
            console.print(Text(f"  {n}", style="dim"))
    console.print("[dim]Leads, not labels: no address gets a label or risk points from a pattern. "
                  "Nothing was fetched.[/dim]")


@case_app.command("drop-graph")
def case_drop_graph(name: str = CASE_ARG, n: int = typer.Argument(..., help="Graph number, as `case show` lists it")):
    """Remove a step graph from the case (the other numbers stay)."""
    from chainrecon import case as case_mod
    if _case_call(case_mod.drop_graph, name, n):
        console.print(f"[green]✓ Graph {n} removed[/green]")
    else:
        console.print("[dim]The case has no graph with that number.[/dim]")


@case_app.command("refresh")
def case_refresh(name: str = CASE_ARG):
    """Read every address again and say what changed since the last refresh."""
    from chainrecon import case as case_mod
    rep = _case_call(case_mod.refresh, name)
    if not rep:
        console.print("[dim]The case has no addresses.[/dim]")
        return
    moved = [r for r in rep if r["moved"]]
    for r in rep:
        mark = "[bold yellow]●[/bold yellow]" if r["moved"] else "[dim]·[/dim]"
        console.print(f"{mark} {r['role']:<12} {r['chain']:<8} {r['address']}")
        for d in r["changes"]:
            console.print(f"      {d}")
    console.print(f"\n[bold]{len(moved)}[/bold] of {len(rep)} address(es) changed since the last refresh."
                  if any(r["previous"] for r in rep) else "\nFirst snapshot taken; the next refresh "
                  "will say what changed.")


def _bch_canonical_args(typer_app) -> None:
    """Every command taking an address and a chain sees a Bitcoin Cash address in its one
    spelling, the prefixed CashAddr, whatever the user typed (legacy 1…/3…, bare q…/p…).
    Other chains pass through unchanged. Applied once, after all commands are defined."""
    import functools
    import inspect
    for info in typer_app.registered_commands:
        fn = info.callback
        if fn is None or getattr(fn, "_bch_canon", False):
            continue
        params = inspect.signature(fn).parameters
        names = [n for n in ("address", "addresses", "counterparty") if n in params]
        if "chain" not in params or not names:
            continue

        def wrap(fn=fn, names=names):
            @functools.wraps(fn)
            def inner(*args, **kwargs):
                if kwargs.get("chain") == "bch":
                    for n in names:
                        v = kwargs.get(n)
                        if isinstance(v, str):
                            kwargs[n] = chains_mod.norm_addr(v, "bch")
                        elif isinstance(v, list):
                            kwargs[n] = [chains_mod.norm_addr(x, "bch") if isinstance(x, str) else x for x in v]
                return fn(*args, **kwargs)
            inner._bch_canon = True
            return inner
        info.callback = wrap()
    for group in typer_app.registered_groups:
        _bch_canonical_args(group.typer_instance)


_bch_canonical_args(app)


if __name__ == "__main__":
    app()
