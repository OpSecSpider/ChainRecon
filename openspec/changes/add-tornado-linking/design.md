# Design

## Context

- **Labels.** `known.json` types the 0.1, 10 and 100 ETH pools and two routers (`0xd90e…f31b`, `0x7221…6967`) as `mixer`, entity `tornado`. The 1 ETH pool is missing. Since decision 12 of add-open-attribution-sources they stay `mixer` (risk 90), not `sanctioned`.
- **Trace.** `trace.py` stops at types `exchange`, `mixer`, `sanctioned` and adds findings. Heuristic findings come from `heuristics.mark()`.
- **Etherscan.** `fetchers/etherscan.py` has `_call()` with a one-hour cache, a 0.22 s throttle, rate-limit retries and key redaction. History calls page by `endblock` (EVM paging change). There is no `getLogs` call.
- **Store.** `transfers.sqlite` holds normalised transfers per address. Tables are added by `CREATE TABLE IF NOT EXISTS` on open.
- **Step trace (4.20).** The panel lists transfers; chosen transfers add edges; the saved investigation file stores nodes and edges.

## Goals / Non-Goals

**Goals:**
- Read the four ETH pools' events once, then extend them.
- Link deposits and withdrawals with named methods and a confidence, from local data only.
- Show candidates where the investigator meets a pool: trace, profile, side panel.

**Non-Goals:**
- Following a candidate automatically in `trace`.
- Labelling a recipient or depositor.
- ERC-20 pools, other chains, Nova, TORN mining, Dune.

## Decisions

### 1. Catalogue in code, labels in `known.json`

`tornado.POOLS` lists, per pool: chain `eth`, address, denomination in wei, asset `ETH`, deployment block. `tornado.ROUTERS` lists the routers. The pool's label stays in `known.json`, so `label` and `trace` keep working without the table. Deployment blocks and the 1 ETH pool are checked in task 1.1 against each contract's first event, not taken from memory.

### 2. Events and senders

`Deposit(bytes32 indexed commitment, uint32 leafIndex, uint256 timestamp)` and `Withdrawal(address to, bytes32 nullifierHash, address indexed relayer, uint256 fee)` are read with `getLogs` per pool (no topic filter: the pools emit only these two). Etherscan's log rows carry the block, time, transaction hash, log index and the effective gas price, but not the sender.

Senders are a separate stream with their own cursors (reading a router's `txlist` once per page of each pool would read the same blocks four times). Checked on samples 2026-11-27, users reached the pools through three contracts in turn, and each emits `EncryptedNote(address indexed sender, bytes)` once per deposit with the depositor in topic 1:

| Contract | First note | Deposits sampled there |
|---|---|---|
| pools called directly | — | blocks 9.2M and 10.5M |
| old proxy `0x905b…7601` | 11,475,075 | block 11.5M |
| proxy `0x7221…6967` | 12,143,762 | blocks 12.5M, 13.5M |
| router `0xd90e…f31b` | 14,248,860 | blocks 15.5M, 19M, 22M |

So depositors come from (a) each router's `EncryptedNote` logs (`getLogs` with topic0, so the proxy's governance events are not read) and (b) each pool's own `txlist` for direct calls. A sender row is stored only when its transaction is a stored deposit of a catalogue pool (events are synced first in each run), so notes of ERC-20 pools' deposits are not kept. Notes are about half as many rows as the routers' `txlist`, which also lists every withdrawal. `txlist` returns at most 1,000 rows a call whatever `offset` asks (checked 2026-11-27), so pages are 1,000 rows. A deposit with no stored sender is counted ("N deposits with unknown sender") and takes part only in `tornado-fifo`.

Withdrawal senders are not stored: the notes are emitted only for deposits, and Tutela's address match compares the depositor with the withdrawal's address (the recipient). `relayer` from the event is stored as '' when it is the zero address.

### 3. Storage and resume

```sql
CREATE TABLE tornado_events (
  chain, pool, kind,                 -- 'deposit' | 'withdrawal'
  block, time, tx, log_index,
  note,                              -- commitment or nullifier hash
  recipient, relayer, fee, gas_price,
  PRIMARY KEY (chain, pool, tx, log_index));
CREATE TABLE tornado_senders (chain, tx, sender, block, via, PRIMARY KEY (chain, tx));
CREATE TABLE tornado_sync (chain, source, stream, last_block, updated,   -- stream 'events' | 'senders'
  PRIMARY KEY (chain, source, stream));
```

A run first asks for the head block and syncs to head − 12 (a reorg cannot change what is stored). Pages are read oldest first from `last_block + 1`. Each page is written in one transaction together with the new `last_block`. A full page ends inside its last block; the rows of that block are dropped and read again from the next page, so a block is never split. A block with 1,000+ logs is read alone page by page. Ctrl-C, an error or the cap leaves the table at the last whole page; the next run continues from there. Rows are immutable, so `--fresh` never re-reads stored blocks, and event and `txlist` pages bypass the HTTP cache (a 1,000-log page is about 0.6 MB). `store clear` leaves the three tables alone: they are public, immutable and slow to download again.

### 4. Methods and confidence

Each candidate is `heuristics.mark()`-ed with the strongest method that matched. All matched methods are listed with their evidence. Confidence is that of the strongest method. Rules are from Tutela (arXiv 2201.06811v1, section 6) and UZH (arXiv 2510.09433v1, section IV; v3 of that paper is withdrawn for reference errors, the rules cited are from v1). Where neither paper sets a parameter, the value below is ChainRecon's own and is named as such in the code and README:

| Method | Rule | Source | Confidence |
|---|---|---|---|
| `tornado-address-match` | deposit sender == withdrawal recipient, same pool | Tutela 6.1, UZH IV-B | high |
| `tornado-linked-addresses` | at least 3 stored transfers outside Tornado between the deposit sender and the withdrawal recipient, either way | Tutela 6.3 (≥ 3); UZH IV-C counts any one | medium; 1–2 transfers: low |
| `tornado-multi-denomination` | one sender's deposits within 24 h span ≥ 2 pools and ≥ 3 deposits; one recipient's withdrawals within 24 h after them have exactly the same count per pool | Tutela 6.4 (24 h windows, ≥ 3 transactions, > 1 pool, exact match) | medium |
| `tornado-gas-price` | deposit and withdrawal both before London (block 12,965,000), withdrawal without relayer, same gas price, and no other deposit or withdrawal of the pool within `--window` has that price | Tutela 6.2 (pre-EIP-1559 only, relayers removed); "unique" is ChainRecon's own definition | medium |
| `tornado-fifo` | among the pool's withdrawals after the deposit, in block order, the first not already taken by an earlier unmatched deposit of the same pool (one-to-one, per pool, within `--window`) | UZH IV-D; one-to-one, per pool and the window are ChainRecon's own (the paper sets none) | low |

Etherscan's log rows carry the effective gas price (checked 2026-11-25 against `eth_getTransactionReceipt`: equal for type-0 and type-2 transactions), so after London the price is base fee plus tip, not a price the user chose; the method therefore stops at London. TORN-mining (Tutela 6.5) is not used: it needs anonymity-point claims, which are out of scope.

How ChainRecon applies the two rules the papers leave open (implemented in 2.1): multi-denomination takes the sender's deposits within 24 h either side of the deposit and the recipient's withdrawals within 24 h either side of the withdrawal, all later than the last of those deposits, and compares the count per pool. FIFO replays the pool's events from one window before the deposit to one window after it, with an empty queue at the start, each withdrawal taking the oldest deposit not yet taken.

`tornado-fifo` alone never makes a candidate `medium`. Neither paper reports precision for these rules; README says so.

Ranking: confidence, then number of methods, then time distance.

### 5. Candidates per deposit are capped

A deposit's candidate withdrawals are those of the same pool after it within `--window` days (default 30). At most 1,000 are scored; if there are more, the 1,000 nearest in time are scored and the output says so. The top `--max-candidates` (default 10) are returned. A candidate set with only `tornado-fifo` matches is shown as "no linking evidence; nearest withdrawals by time order".

### 6. Linked addresses read only stored histories

`tornado-linked-addresses` looks only at `transfers.sqlite`. It fetches nothing, because one deposit has up to 1,000 candidates. `link --read-histories N` (default 0, maximum 25) first scores from what is stored, then reads the native-coin history of the queried address and of the best N other-side addresses (candidate recipients, or candidate depositors) through the existing EVM history path (`chains.transfers`, its caps and store), and scores again. The output lists the histories read and any that failed. With `--offline` nothing is read and it says so.

### 7. Trace and profile

When a traced address sends to a pool (directly or through a router), trace adds a finding with `kind` heuristic, the deposit, and the top 3 candidates. The edge to the pool and the stop are unchanged. `profile` lists the address's deposits and withdrawals with their top candidates. Both read only the table. Without it they say "pool events not synced". If the address's deposit is newer than the table, they say "deposit after the last synced block N".

### 8. Web

`/api/tornado-links?address=&chain=eth` returns deposits and withdrawals of the address with candidates (JSON as `link --json`). The side panel shows them under "Tornado Cash (heuristic)". "Add to graph" adds the candidate's recipient (or depositor) as a node and a dashed edge `{kind: "heuristic", method, confidence, deposit_tx, withdrawal_tx}`. The saved investigation file stores the edge as is and reloads it dashed. The route reads only the table.

### 9. Wording

A candidate is "possible withdrawal of this deposit (heuristic: tornado-gas-price, medium)". It is never "withdrew", "owner" or "same person". README states what a candidate claims, that it can be wrong, and that it concerns a person's privacy.

## Risks / Trade-offs

- **Sender join can miss rows** (a deposit through a contract not in `ROUTERS`). Counted and shown, and such deposits link only by time.
- **First sync size.** Unknown until measured in 1.1. Mitigated by the per-run cap and resume.
- **Gas price after EIP-1559.** The log row's price is the effective price (checked in 1.1), so the method covers only blocks before London. Later deposits are linked by the other methods only.
- **False links hurt people.** Confidence, method and evidence are always shown. Nothing becomes a label or a risk category.
