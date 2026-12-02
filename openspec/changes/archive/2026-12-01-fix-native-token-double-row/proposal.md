# Proposal

## Why

Seen during fix-okx-linea-native-spam (live check, 2026-12-01), left unfixed there: on Polygon and Abstract the coin's own token contract (Polygon's POL system contract 0x0000000000000000000000000000000000001010, Abstract's ETH L2BaseToken 0x000000000000000000000000000000000000800a) shows in `tokens` as a token next to the native balance, as Celo's CELO did before add-free-evm-chains decision 6.

A check on chain (2026-12-01, Etherscan V2, task 1.1 in HANDOFF.md) shows the two chains differ, and Polygon has a worse problem than the double row:

- **Polygon.** A POL send through the token interface (`transfer()` on 0x…1010 with the POL as transaction value) is listed three times: the sender's `txlist` has sender → 0x…1010, the receiver's `txlistinternal` has 0x…1010 → receiver, and `tokentx` has sender → receiver. ChainRecon's native history keeps only the first two, so the trail of such a send ends at the system contract on both sides; the real counterpart is seen only as a "token". Plain POL sends make no token row.
- **Abstract.** Every ETH move, including the fee, is also an L2BaseToken event. Etherscan's normal and internal lists already hold every real move (0 native rows without a token twin on the sample; the fee paid is an internal row to the bootloader 0x…8001). What the token list adds is the fee refund from the bootloader (213 of 438 rows on the sample address); the rest repeat native rows. The per-address token list of this contract also times out on Etherscan for busy addresses.

## What Changes

- **Polygon joins `NATIVE_TOKEN`** (as Celo and Stable): native history reads 0x…1010's token transfers too, and a token row replaces the two halves of the same move that pass through the contract (sender → 0x…1010 and 0x…1010 → receiver, same hash and amount), so the native history shows sender → receiver. The all-token history leaves 0x…1010 out.
- **Abstract's L2BaseToken is left out of the all-token history** and nothing is added to native history (no extra request: the native lists already hold every move).
- The halves rule applies to every `NATIVE_TOKEN` chain; on Celo and Stable no native row goes to or from the coin contract with a token row's amount (checked in tests), so nothing changes there.
- No change to the counterfeit rule, label precedence, risk, dust levels, the stored transfers schema.

Not in scope: Optimism's and Mantle's 0xdead…0000 (Optimism is not read on the free Etherscan plan; Mantle's contract cannot be listed — Etherscan times out — and no row of it is stored); fee rows to the Abstract bootloader in native history (unchanged).

**New network host:** none. **No new API key, no new dependency, no new files under `~/.chainrecon`.** Costs one more Etherscan list per Polygon native read.

## Capabilities

### New Capabilities
None.

### Modified Capabilities
- `evm-history`: a native coin that is also a token — Polygon added, the halves through the coin contract replaced by the token row, and a coin contract that only mirrors native moves (Abstract) left out of the token history.

## Impact

`chains.py`, `selftest.py`, `README.md`, `openspec/docs/architecture.md`, `ЛОКАЛЬНІ-ЗМІНИ.md`. Polygon native histories already stored keep their old rows until re-read (`--refresh`); noted in docs.
