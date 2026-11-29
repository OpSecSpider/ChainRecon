# Design — add-chainflip-swaps

## Context

THORChain and MAYAChain share `thorchain.py`: memo marks, Midgard lookups, legs, findings. Chainflip has none of that: no memos, a different indexer, a different answer shape. It reuses the outer parts (the `link` finding, `--max-swaps`, the trace hooks, `crosschain`, case files) and gets its own module. Live facts are in the proposal.

## Decisions

### 1. Own module, shared outer path

`chainflip.py` holds marks, legs, line text and findings; `fetchers/chainflip.py` holds the HTTP client. The trace and `crosschain` call a small common entry (`swaps.marks(row, chain, me, history)` or the existing hook point next to `thorchain.row_kind`) so the per-protocol modules stay apart. The `--max-swaps` counter moves to that common place and counts one lookup per transaction across all three protocols.

### 2. Vault list

`labels/chainflip_vaults.json`:

```json
{"source": "...", "fetched": "...",
 "vaults": [{"chain": "eth", "address": "0xf5e1…", "kind": "vault-contract", "first_seen": "...", "last_seen": null, "found_by": "docs"},
            {"chain": "btc", "address": "bc1pypc0…", "kind": "btc-vault", "first_seen": "...", "last_seen": null, "found_by": "egress inputs of swaps …"}]}
```

EVM: eth, arbitrum, bsc (same address on arbitrum and bsc, two entries). Tron: `TEcDij…`. These are fixed contracts.

Bitcoin's vault rotates with every Chainflip epoch. Checked live 2026-11-28 on mempool.space: `bc1pypc0kf38…syssp94` lived from 2026-11-18 21:54 to 2026-11-21 11:24 (1,845 transactions); its first transaction has one input, 127.27 BTC from the previous vault `bc1px306unwf…3nspa` (1,841 transactions). Payout transactions spend the vault (often together with swept deposit addresses) and return the change to the vault. So `tools/refresh_chainflip_vaults.py`:

1. reads one recent BTC payout hash from the status API (a few sampled swaps at the pacing of decision 4) and takes as the current vault the input address that also receives an output (the change);
2. walks back: pages the vault's history on mempool.space to its first transaction; the input address that put in at least half of its value is the previous vault (often the only input; swept deposit addresses may come along); a candidate with fewer than 20 transactions is a deposit address, not a vault, and stops the walk; repeats for `--epochs` steps (default 40); `--start ADDRESS --merge` walks on from a vault and keeps the file's entries; a mempool.space failure stops the walk and keeps what was found.
3. writes each vault with its first and last transaction time; stops early (and says so) at the first step that breaks the rule.

Live 2026-11-28 the walk reached 2026-09-25 (19 Bitcoin vaults): that vault's first transaction is a payout spending only deposit addresses, so its predecessor cannot be found this way. Older vaults are not in the file; a payout or a channel sweep through one is not recognised (README says so). A vault swap and a deposit to an EVM or Tron Vault are unaffected. Curated labels: category `bridge`, name "Chainflip: Vault", source line naming the file and how the address was found; entity "Chainflip" if GraphSense's ActorPack has it (checked in task 1.1).

### 3. Marks from chain data

| mark | rule | asked |
|---|---|---|
| vault swap (EVM, Tron) | the row goes to a Chainflip Vault | deposit hash |
| channel deposit (EVM, Tron, BTC) | the row goes to address X, and X's history in this run has a transfer of the same asset to a Chainflip Vault after the row | deposit hash |
| vault swap (BTC) | output 1 is `OP_RETURN` whose payload's first byte is `0x01`, payload 2–80 bytes, not text `thorchain.memo_kind` accepts | deposit hash |
| payout | the row comes from a Chainflip Vault | nothing |
| sweep / fetch | a channel address's transfer to the Vault | nothing (it is the protocol's own move) |

Channel deposits are only recognised when the trace read X's history anyway (X is a traced hop). The trace does not fetch extra histories to find them; at the depth limit the line for X just shows its label if any. `--direction in` on a channel address (rare) shows each incoming row as a deposit and looks up up to the cap.

A BTC `OP_RETURN` false positive costs one request and answers "Chainflip has no record"; the cap bounds it.

Hashes sent: EVM with `0x`, Tron and BTC as 64 hex without `0x` (all three checked live).

### 4. Fetcher, pacing and failures

`GET {base}/v2/swaps/{hash}`; base `https://chainflip-swap.chainflip.io`, `CHAINRECON_CHAINFLIP_URL` replaces it. One shared requests session with ChainRecon's user agent and timeouts.

- 200 → the swap. 404 with "resource not found" → no record. 400 "invalid swap id" → no record (bad id).
- Pacing: at least `CHAINRECON_CHAINFLIP_PACE` seconds (default 4, minimum 1) between requests, measured from the previous request's start.
- 429, 5xx, timeout, non-JSON → the host is marked failed for this run; this and every later Chainflip swap say "not looked up (<reason>)"; THORChain and MAYAChain are unaffected. No retry inside a run, no bypass of Cloudflare.
- The URL in error text is redacted like other endpoints.

### 5. Legs

From the answer:

- source: `srcChain`, `srcAsset`, `deposit.amount`, `deposit.txRef`.
- swap out: `destChain`, `destAsset`, `destAddress`, `swapEgress.amount`, `swapEgress.txRef`.
- refund: `refundEgress` (to the refund address in `fillOrKillParams.refundAddress` when present), `fallbackEgress` for a CCM fallback.
- fees: summed by kind for the line's tail only ("fees: broker 0.7 %").
- chain map: `Ethereum`→eth, `Arbitrum`→arbitrum, `Bsc`→bsc, `Bitcoin`→btc, `Tron`→tron, `Solana`→solana; anything else (`Polkadot`, `Assethub`, future chains) kept by name with "not read by ChainRecon", no command.
- decimals per (chain, asset): a small table checked live in task 2.2 against each swap's amounts (expected ETH/BNB/FLIP 18, BTC 8, SOL 9, DOT 10, TRX 6, USDC/USDT 6 on Ethereum, Arbitrum, Tron and Solana; BSC USDT checked live). An unknown pair shows the raw integer and "units unknown".
- states: `COMPLETED` with a swap egress → completed; with only a refund egress → refunded; `FAILED` → failed with `failure` reason (cut to 200 chars); `WAITING`…`SENT` → pending, not stored, asked again after the existing pending TTL.

All text from the answer is attacker-reachable (addresses, reasons): escaped in HTML, neutralised in CSV, cut, never interpreted — as for Midgard.

### 6. Storage

`chainflip_swaps(deposit_hash TEXT PRIMARY KEY, swap_id TEXT, state TEXT, answer TEXT, fetched_at INTEGER) WITHOUT ROWID`, store version 17 → 18. `answer` keeps only the fields of decision 5 (not `estimatedDurations`, not brokers' account ids beyond the first two). Final states stored; pending ones not. "No record" not stored. A stored swap answers without a request; `--offline` reads only this table; `--fresh` ignores it.

### 7. Output

- `trace` out: on a deposit row "Chainflip swap: … → … to <addr> on <chain> (tx …, completed)" and "continue there: chainrecon trace <addr> --chain <chain>"; the Vault node is not expanded.
- `trace --direction in`: a row from a Vault says "Chainflip payout — the source swap cannot be looked up by payout hash"; no request.
- `crosschain`: the swap section's heading becomes "Cross-chain swaps (protocol records)"; lines name the protocol.
- `report`/`investigate`/case files: under "Cross-chain links", method `chainflip-status`, source "Chainflip's own record of the swap, read from its status API (<host>)".
- `chainflip ID`: hash (EVM 0x+64, 64 hex), number (swap id) or `<block>-<Chain>-<n>` (channel id); anything else is refused with what is accepted. `--json` prints the trimmed answer. `--offline` reads the cache only.

### 8. Tests

Selftest stubs the status API with live shapes captured in task 2.2: ETH vault swap USDT→ETH, ETH channel deposit USDT→BTC, Tron channel deposit USDT→BTC, BTC vault swap BTC→USDC, a refund, a failed swap, a Polkadot leg, a 404, a 429. Cases: vault row asks once with the right hash form; channel deposit recognised only when X's history shows the pass-on to the Vault (and not when it goes elsewhere or before the deposit); BTC `OP_RETURN` with version byte asked, THORChain memo not asked of Chainflip; payout row sends nothing; 429 stops the host for the run and THORChain lookups still go; pacing respected (fake clock); cache answers with zero requests; `--offline`; store upgrade 17 → 18; hostile `destAddress`/failure text inert in HTML and CSV. No live request in selftest.

## Risks

- **Undocumented host.** The docs name only the SDK; the host is what the SDK calls. If it changes, `CHAINRECON_CHAINFLIP_URL` is the way out and the lines say not looked up.
- **Strict rate limit.** Pacing makes a trace with many Chainflip deposits slow (4 s each, up to the cap). The cap and the cache bound it; the lines say how many were not looked up.
- **Payouts are one-sided.** A recipient trace cannot go back through Chainflip. The line says so instead of guessing by amount and time.
- **Bitcoin vault rotation.** A new vault after the shipped file is not recognised as a payout source until the refresh tool runs; deposits are unaffected (they are looked up by hash).
- **Channel address reuse.** The same address serves many users; it is labelled as a Chainflip deposit address in the line, never merged into anyone's cluster (the existing clustering already skips labelled service addresses; a selftest case checks it).
