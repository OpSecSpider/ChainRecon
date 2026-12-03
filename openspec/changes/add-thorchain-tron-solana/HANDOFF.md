# Handoff — add-thorchain-tron-solana

Branch `feat/thorchain-tron-solana` off main c1483f1. Owner said "так, починай" 2026-12-02. Tasks 1.1–2.2 done, one commit each; not pushed.

Live facts behind the proposal (2026-12-02): THORNode inbound vaults TRON `TLy6cKtpkVGFT4jKEWnsPpDg41eL48Ci1w`, SOL `CJ6oM1NwkarWav97igQF2YhpkVGFjEHGWx3jBsTQ2GtU`; Tron memo in `raw_data.data`, Solana in `spl-memo`; Midgard needs Solana hashes in original case.

## Vault list (1.1)

`tools/refresh_thorchain_vaults.py --write` on 2026-12-02: 113 Tron and 23 Solana vaults (9 from THORNode asgard, the rest as signers of payouts sampled every 50,000 THORChain blocks back to the first payouts, 2025-10-01). 11 Midgard samples timed out on old heights (Midgard is slow there); they are only gaps in the sampling.

## Live check (2.1), 2026-12-02, no keys

- `trace TY49waT8C8mmy8Ag4xVKMWqBonjUhgxqii --chain tron --asset usdt --branching 30`: edges to `TLy6cKtp…` and `TFcGRibu…`, both "THORChain: Vault", four swaps USDT → TRX back to TY49… (e.g. 6.512484 USDT → 20.806124 TRX, tx EE4EA4F0…, success, streaming).
- `trace Cz879r4GLdkgG67x6tcPKdCwoRTphKnGfaBYYGFLq9sj --chain sol`: edge to `CJ6oM1Nw…` "THORChain: Vault", swap 0.00455508 SOL → 0.00013671 BNB to 0xbbE0… on bsc, tx BD2BEF73…, with `chainrecon trace 0xbbE0… --chain bsc`.
- `trace F3W3YfREzbGDNY3bwg7v1dFVeA1UaBstxue6uYRnstPm --chain sol --direction in`: from vault `3agMW8sx…`, "came from a THORChain swap: 37.62634 TRX from THaGism… on tron, tx C62CAB3F… → 0.14606803 SOL (success)".
- `trace TRmSZRaMAqLEevAdGwo3R43bRBXamWR5bd --chain tron --asset usdt --direction in --branching 40` (USDT payouts): 23 swaps shown from four vaults; then the cap 25 was reached, 8 not looked up and said so. The same with `--offline`: 23 swaps from stored marks and swaps.
- Seen: memo reads for USDT payouts and Midgard lookups share `--max-swaps`; a busy receiver needs a higher cap.

Next: archive (sync spec thorchain-swaps), merge into main, push — on the owner's word.
