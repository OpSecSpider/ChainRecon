# HANDOFF — add-bitcoinheist-and-mining-pools

Branch `feat/bitcoinheist-mining-pools` off main 826b3d6. One commit per task.

## State

- All tasks done: 1.1–2.4 (selftest sections 229–234), 3.1 live check (below),
  3.2 docs, 3.3 checks — selftest 1973 passed / 0 failed (offline, no keys),
  `openspec validate add-bitcoinheist-and-mining-pools --strict` valid,
  `openspec validate --specs --strict` 27/27.
- Next: archive (new spec `mining-pools`; deltas to `address-labels`,
  `network-access`) and merge into main on the owner's word.

## Live check (2026-11-29)

`chainrecon update-labels --bitcoinheist`: 1 min 39 s for every list plus the
116 MB BitcoinHeist download.

- BitcoinHeist: 20,849 addresses stored (Princeton 15,761, Montreal 3,182,
  Padua 1,906); no row skipped. 6,613 also in Ransomwhere, 6,614 in GraphSense
  (all as ransomware), **14,235 new**. Parsing the zip takes 2.7 s.
- mempool mining pools: 173 pools, 219 labels; 1 testnet address skipped
  (`mjP97q5…`, pool "mononaut"); no address under two pools today.
- `labels why 111K8kZAEnJg245r2cM6y9zgJGHZtJPy6`: "Ransomware: Cerber",
  upstream "BitcoinHeist (Princeton study)", CC BY 4.0, weak, upstream date
  2017-01-11; `label` gives risk 85/100 (ransomware).
- `labels why 1123pJv8jzeFQaCV4w644pzQJzVWay2zcA`: GraphSense "Locky" shown
  (strength 2), BitcoinHeist and Ransomwhere listed, not shown.
- `profile 1PzVut5X6Nx7Mv4JHHKPtVM9Jr9LJ4Rbry --chain btc` (BlockFills payout,
  15 transactions): "Block reward (BlockFills): 9, total 56.84045037 BTC";
  only the two real recipients as counterparties.
- `funder` on it: "newly mined coins (block reward, BlockFills): 6.3846 BTC
  (2021-10-23)", trail starts there.
- `verify` on it: VERIFIED, received 56.84045037 = chain. Before this change
  the block rewards were dropped and received was 0.
- Web (offline serve, step mode): Transfers tab lists 9 rows
  "← Block reward (BlockFills)" without tick box or link; `/api/funder` gives
  one coinbase hop.

Fixes made during the check (in the 3.1 commit):

- BitcoinHeist rows now pass the dataset's spelling, so `spelled` keeps the
  case-sensitive base58 form (keys stay lower case).
- No `version` in the BitcoinHeist dataset row: `labels why` printed it as
  "OpenSanctions version"; the last-seen date shows instead.
- `funder` prints no first-funder heuristic note when the chain is one block
  reward; the web funder card says "newly mined" instead of "funded by".

## Not taken (4.10)

RolodETH (stale, overlap, personal data), XBlock (site unreachable, terms
unknown), IBM AML-Data (no fan-in/fan-out/cycle detector yet). 4.2 closed:
no exchange beyond Binance, OKX, HTX, MEXC, Bybit publishes a current
reserve-address list (design.md, Context).
