# Tasks

## 1. Redaction helper

- [x] 1.1 Add `redact(text)` to `src/chainrecon/config.py` with the three rules from design.md (known key values of 6+ characters, key-like query parameters, path and query of `CHAINRECON_SOLANA_RPC` / `CHAINRECON_ETH_RPC`), reading secrets at call time. Verify with new `selftest.py` checks: a configured key value disappears; `apikey=`, `api-key=` and `token=` values become `***`; a custom RPC path secret disappears in both full-URL and `url: /path` forms; a 3-character key value is left alone; a mempool.space URL is unchanged.

## 2. Redact where request errors are created

- [x] 2.1 `fetchers/etherscan.py` `_call`: pass the request error through `redact()` and raise `from None`. Verify in `selftest.py` by stubbing `requests.get` to raise an `HTTPError` (502, URL with `apikey=SECRETKEY123`) and a `ConnectionError` with the same URL: the `EtherscanError` text names Etherscan and 502, does not contain the key, and has no `__context__`.
- [x] 2.2 `fetchers/solana.py` `_rpc`: same treatment. Verify in `selftest.py` with `CHAINRECON_SOLANA_RPC` set to `https://rpc.example/?api-key=SECRETSOL` and `solana.RPC` patched to it, the HTTP layer raising a `ConnectionError` that names that URL: the `SolanaError` text does not contain `SECRETSOL`.
- [x] 2.3 `freeze.py` `_eth_call` and `_tron_call`: same treatment. Verify in `selftest.py` with `CHAINRECON_ETH_RPC` set to `https://mainnet.example/v3/SECRETETH` and `freeze.ETH_RPC` patched to it, `requests.post` raising a `ConnectionError` for path `/v3/SECRETETH`: the USDT entry from `freeze.check(…, "eth")` has an `error` without `SECRETETH`.
- [x] 2.4 `fetchers/bitcoin.py`, `tron.py`, `ton.py`: pass their request errors through `redact()` and raise `from None`. Verify in `selftest.py` that a stubbed mempool.space `ConnectionError` still shows the host and path in the `BitcoinError` text.

## 3. End-to-end outputs

- [x] 3.1 Verify in `selftest.py`, with Etherscan stubbed to fail with the key in the URL: `/api/profile?address=0x…&chain=eth` answers 400 with an `error` without the key, and the HTML and JSON from `report.build(…, "eth", …)` do not contain it. No live API is called.
- [x] 3.2 Run `python selftest.py` (all checks pass, offline, no API keys) and `openspec validate redact-secrets-in-errors --strict` (valid).

## 4. Documentation

- [x] 4.1 `openspec/docs/security.md`: replace the "Etherscan key in error text" known gap with the rule (request errors pass through `config.redact()` before they are raised) and advise rotating an Etherscan or RPC key that may appear in a case file made before this change. Record the fix in `ЛОКАЛЬНІ-ЗМІНИ.md`. Verify the gap note is gone: `grep -n "Etherscan key in error text" openspec/docs/security.md` prints nothing.

## Workflow follow-up

- After review, sync the delta into `openspec/specs/network-access/spec.md` and archive the change (`/opsx:archive`).
