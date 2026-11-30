# HANDOFF — add-xrp-chain

Branch `feat/xrp-chain` off main f238dd7. One commit per task (2.1 and 2.2 share
one commit: the same files moved together).

## State

- All tasks done: 1.1–2.5 (selftest sections 235–242), 3.1 live check (below),
  3.2 docs, 3.3 checks — selftest 2058 passed / 0 failed (offline, no keys),
  `openspec validate add-xrp-chain --strict` valid, `openspec validate --specs
  --strict` 28/28.
- Next: archive (new spec `xrp-ledger`; deltas to `network-access`,
  `address-labels`, `thorchain-swaps`) and merge into main on the owner's word.

## Found while building

- **xrplcluster.com meters units**: `RateLimit-Policy` 2,000 per 10 s, 10,000 per
  60 s, 500,000 per hour; `account_tx` costs about 7 units per transaction (10 rows
  47 units, 200 rows 1,364), `account_info` 1. 1,000-row pages spent the minute in
  one read and the next answers were `tooBusy … retry in ~96642ms`. Now: 200 a page,
  9 s apart (5 pages ≈ 40 s), own server 1,000; `tooBusy` waited out ≤ 90 s twice;
  error answers never cached (the first version cached them for an hour).
- The server may send fewer rows than `limit` (200 for 1,000 asked once); paging
  follows the marker only.
- Offramp-forwarding called an account that paid a tagged deposit into an exchange
  "likely Bitstamp deposit"; tagged XRP payments are now skipped there, like TON
  memos.
- `refresh_por.py binance` found 196 new Binance addresses: 32 XRP (taken) and 164
  on other chains (left for a separate refresh). HTX needs `gh`, not installed here.

## Live check (2026-11-29, owner's machine)

- `profile rLpvuHZFE46NUyZH5XaMvmYRJZF7aory7t --chain xrp`: 365,012 XRP, 1,000
  transfers in 37 s (5 pages), no quota error. `update-labels` later labels it
  "KuCoin (proof-of-reserves)" (wallet-attribution, upstream defillama-cex).
- `funder rLpvu…`: six "activated by" hops back to rJb5KsHsDHF1YS5B5DU6QCkH5NsPaKQTcy
  (2020-10-22), which is one of Binance's 32 XRP reserve wallets now shipped.
- `verify rBgCaujGYguCCPGJJpLAPnogE7UQ9Kpp9a` (15 transactions): CONSISTENT,
  2702.357039 XRP computed = ledger, reserve 1 XRP said as locked. Busy accounts
  report PARTIAL with "raise --history-pages". One `tooBusy` wait of 6 s was said
  and passed.
- `profile rBgCauj…`: "Reserved: 1 XRP · spendable: 2,701.357039 XRP"; dust from
  rBadHTPHCN…/rBabHJVPPR… (look-alike prefixes of rBgCauj…: address poisoning).
- `trace rBgCauj… --direction in --depth 2 --branching 3`: 1 min 4 s; sources are
  three Binance XRP reserve wallets (via rB4REnfe4H…) and KuCoin.
- `update-labels`: 1 min 20 s; XRP labels: wallet-attribution 178, GraphSense 3,
  OFAC 1 (rnXyVQzgxZe7TR1EPzTkGj2jxH4LMJYh66), plus 32 shipped Binance wallets.
- Not checked live: a THORChain swap to or from XRP (none found in the accounts
  read); covered by selftest section 241.
