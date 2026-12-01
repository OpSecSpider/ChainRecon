# HANDOFF — fix-tokens-empty-message

Branch `fix/tokens-empty-message` off main 014cf9e. One commit per task (find by message: "fix-tokens-empty-message 1.1", "1.2", …).

## Done

- 1.1 `chains.token_summary` → `{"holdings", "transfers", "tokens"}` from one read; `token_holdings` wraps it. Selftest section 253.
- 1.2 `cli.tokens`: UTXO chain → "<Bitcoin|Litecoin|Dogecoin> has no tokens; `profile` and `trace` read its coin." (no read; name from `bitcoin.NETWORKS`); no rows → old line; rows but no positive net → "Read N token transfers of K token(s); none leaves a positive balance in the part read (what came in was sent on, or came in before it)." Selftest section 254. Note for tests: since section 243 `cli.console.file` is the real `sys.stdout`, so CliRunner's `output` is empty — section 254 points the console at a buffer.

## Live (2026-11-30, owner's free key)

- Binance Plasma 0x31a1dbdef674c859eb5539df72755ba94ce002e8: "Read 1,000 token transfers of 1 token; none leaves a positive balance in the part read …" (before: "No token transfers found").
- Binance Plasma (Ceffu) 0x5d87f3b8fe3f0e4a18694d80806e09dc3a4f710a: table unchanged (121,126.54 USDT0 ≈ $121.0K, 2 unpriced tokens).
- Binance Plasma 0x8741b106e9738a6971ad07dabcfe95ff66337b51: Etherscan "Query Timeout occured" twice (Etherscan side, pre-existing error path).
- `tokens --chain btc`: "Bitcoin has no tokens; …", no request.

## Seen, not fixed

- On 0x31a1… the 1,000 rows filled the single `tokens` read (limit 1000) but no history-cut line was printed; the cut rule counts pages against `--history-pages`, so one full page under the default cap is not reported as cut. The new line's "or came in before it" covers this case in words; whether a full `tokens` read should say "cut" is a separate question.
