# Tasks

## 1. Fetcher

- [ ] 1.1 `config.BLOCKSCOUT_API = {"optimism": "https://explorer.optimism.io/api"}`; `etherscan._call` routes to it (decisions 1, 2, 5, 6): no key → Blockscout; paid-plan answer → switch for the process, repeat, one stderr line; no `apikey`/`chainid` sent; own interval and 429 retries; cache prefix `blockscout:`; paid-plan error for bsc/base says no keyless source. Verify: selftest with a stubbed `requests.get` — each scenario of the network-access delta (no key, free key, paid plan, 502 not switching, base message, 429 ×5); no request to Blockscout carries `apikey`.
- [ ] 1.2 `status: "2"` (decision 4): rows returned, not cached, `_evm_list` marks the list cut with the indexing note; stored history not complete. Verify: selftest — the evm-history delta scenarios; page size ≤ 1,000 on Blockscout.

## 2. Live check

- [ ] 2.1 Live, no key: `trace`, `profile` and `funder` on a public Optimism address (the WETH predeploy or a known bridge), and one with a free key (owner's key via zsh -ic) to see the switch line once. Verify: results and request counts in HANDOFF.md; no Etherscan request in the keyless run.
- [ ] 2.2 Paging agrees with Etherscan's rules on a busy Optimism address: `--limit 2500` reads three pages, cut/complete as expected. Verify: HANDOFF.md.

## 3. Checks and docs

- [ ] 3.1 `chainrecon chains` output; docs: `openspec/docs/architecture.md` ("Chains and their sources", host list), `openspec/docs/security.md` if it lists hosts, `README.md` (chain table, Optimism without a paid plan), `ЛОКАЛЬНІ-ЗМІНИ.md` in Ukrainian. Verify: no doc says Optimism needs a paid plan without mentioning Blockscout.
- [ ] 3.2 Full checks: `PYTHONPATH=src .venv/bin/python3 selftest.py` (offline, no API keys, 0 failed), `openspec validate add-blockscout-fallback --strict`, `openspec validate --specs --strict`; HANDOFF.md. Verify: all pass.

## Workflow follow-up

- Archive the change and sync the specs. Merge `feat/blockscout-fallback` into `main` when the owner asks.
- Next in the owner's queue: ScamSniffer `domains.json` as a second phishing-domain source.
