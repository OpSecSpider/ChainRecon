# Handoff — fix-native-token-double-row

Branch `fix/native-token-double-row` off main be0d071. Fixes the "seen, not fixed" item of fix-okx-linea-native-spam: Polygon 0x…1010 and Abstract 0x…800a shown in `tokens` next to the native balance.

State: proposal 34bb05c; approved 2026-12-01 ("супер тоді роби таску"). All tasks done, one commit each: 1.1 8f569b7, 2.1 d899b9d, 2.2 97cce83, 3.1 f57608c, 3.2 6b0b77a, 3.3 the last commit. Nothing pushed.

Checks: selftest 2215/0 offline without ETHERSCAN_API_KEY (main: 2197; sections 264–265 add 18), `openspec validate fix-native-token-double-row --strict`, specs 29/29. Next: archive (evm-history: 'A native coin that is also a token is read once as native' modified, 'A coin contract that only mirrors native moves is left out of tokens' added), merge into main and push on the owner's word.

Not done, seen: Mantle's 0xdead…0000 cannot be listed (Etherscan times out) and Optimism is not read; Abstract fee rows to the bootloader 0x…8001 stay in native history as before.

## 1.1 On-chain check (Etherscan V2, 2026-12-01, research script outside the repo)

For each sampled address: the newest N rows of `txlist`, `txlistinternal` and `tokentx` filtered to the coin contract, compared inside the common block window by (hash, sender, receiver, amount).

**Polygon, 0x0000000000000000000000000000000000001010 (POL, 18 decimals)**

| Address | Coin-contract token rows | Same as a native row | Through 0x…1010 (same hash, amount) | Native >0 rows without a token twin |
|---|---:|---:|---:|---:|
| 0x3bbf139420a8ecc2d06c64049fe6e7ae09593944 (receiver) | 135 in | 0 | 135 | 160 (plain sends) |
| 0x936005689728d6832131a927f9eb175636e03282 (sender) | 2 out | 0 | 2 | 0 |
| 0x5213a231d80e37f6ae1e6c77a4a548021f254027 (sender) | 4 out | 0 | 4 | 21 (plain sends) |
| 0x006a703a675f1662edb5d9fbc2307895c0566bd4 (receiver) | 6 in | 0 | 6 | 6 (plain sends) |
| 0xf977814e90da44bfa03b6295a0616a897441acec (Binance) | 0 | — | — | 29 (plain sends) |

Example tx 0xf20f2296…e3e7: transaction 0x9360…3282 → 0x…1010, value 79.09608 POL, input `transfer()` (0xa9059cbb); internal 0x…1010 → 0x3bbf…3944 79.09608; token row 0x9360…3282 → 0x3bbf…3944 79.09608. So today the sender's trail ends at 0x…1010 and the receiver's starts there.

**Abstract, 0x000000000000000000000000000000000000800a (ETH L2BaseToken)**

0xcdda1dfde63f81590e4fbaaf76a4edc68d7805f2 (newest 1,000; 438 token rows, 265 txlist, 232 internal):
- 210 out to the bootloader 0x…8001 (fee) and 9 other out, 6 other in: all the same as a native or internal row.
- 213 in from the bootloader 0x…8001: fee refunds, no native row.
- native >0 rows without a token twin: 0.

Busier addresses (0xac54d831fd7f32737191515eec0a16f35013f8e5, 0x959390bd18ced6fbddeba36248243b91db6f820d): `tokentx` and `txlistinternal` both answer "Query Timeout occured" even with offset 20; `txlist` works. Stored rows on this machine: 438 rows of 0x…800a (423 to/from 0x…8001), all from the one all-token read of 0xcdda…05f2.

**Optimism and Mantle 0xdead…0000**: Optimism `tokentx` → "Free API access is not supported for this chain" (Optimism is not read); Mantle `tokentx` by contract and `getLogs` over 50,000 blocks both time out. No stored row of either. Left out (proposal).

## 3.1 Live check (owner's machine, 2026-12-01; "before" = main be0d071 run from a scratch worktree on the same store)

- **`trace 0x9360…3282 -c polygon --depth 1 --fresh`** (sends POL with `transfer()` on 0x…1010). Before: one edge, 112.9944 MATIC (2 tx) → 0x0000…1010. After: 79.0961 → 0x3bbf…3944 and 33.8983 → 0x8db2…742e — the real receivers, same total.
- **`profile 0x006a…6bd4 -c polygon --fresh`** (receives both ways). Before: top counterparty 0x0000…1010, in 0.46 (6 tx). After: 0x…1010 gone; 0x0897…781f 0.60 (8 tx), 0x272e…9516 0.10, 0xa01e…d549 0.10 added; in total 1.05 both times.
- **`profile 0xf977…acec -c polygon --fresh`** (Binance; one more Etherscan list per native read): 1,305 transfers, 30 s wall time, no error.
- **`--offline tokens 0xcdda…05f2 -c abstract --all`**: before, "ETH 0.0000, 438 txs" listed as a token; after, only PTS, USDT, absETH — from the rows stored before the change, no `--refresh`.
- **`--offline tokens 0xf977…acec -c polygon --all`**: no 0x…1010 row; the only "POL" row is the counterfeit 0xe174…c02b, hidden as before.
