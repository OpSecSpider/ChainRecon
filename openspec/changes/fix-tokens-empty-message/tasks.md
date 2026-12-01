# Tasks

## 1. Code

- [ ] 1.1 `chains.token_summary` and `token_holdings` as its wrapper (decisions 1, 4). Verify: selftest — counts for no rows, only outgoing rows, mixed rows; `token_holdings` unchanged on existing seeds.
- [ ] 1.2 `cli.tokens` three empty cases (decisions 2, 3). Verify: selftest — CLI output for each case (CliRunner, stubbed reads), no network call on a UTXO chain, holdings table unchanged when holdings exist.

## 2. Checks and docs

- [ ] 2.1 Live check (owner's free key): `tokens` on Binance's Plasma wallet shows the new line. Verify: output in HANDOFF.md.
- [ ] 2.2 Docs: `README.md` if it quotes the message, `ЛОКАЛЬНІ-ЗМІНИ.md`. Verify: wording matches.
- [ ] 2.3 Full checks: selftest (offline, no keys, 0 failed), `openspec validate fix-tokens-empty-message --strict`, `openspec validate --specs --strict`; HANDOFF.md. Verify: all pass.

## Workflow follow-up

- Archive, sync specs, merge into `main` when the owner asks.
