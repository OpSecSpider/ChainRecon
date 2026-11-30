## MODIFIED Requirements

### Requirement: Errors are not empty results
A request that fails, is refused, or is rate-limited SHALL be reported as an error naming the service and, where known, the remedy; it SHALL NOT be shown as an address with no history, and error answers SHALL NOT be cached. Etherscan's refusal of a chain outside the free plan SHALL be reported as needing a paid plan, and its answer that a chain's shared free daily quota is spent SHALL be reported with the reset time it names, without retrying.

#### Scenario: Free Etherscan plan on Base
- **WHEN** the user traces an address with `--chain base` on a free Etherscan key
- **THEN** the error says Base needs a paid Etherscan plan and that the wallet is not shown as empty

#### Scenario: Rate limit that does not clear
- **WHEN** a host keeps answering HTTP 429 after the retries
- **THEN** the command reports that the host's rate limit was reached and suggests waiting, lowering `--depth`/`--branching`, or setting an API key

#### Scenario: Shared free quota on Linea spent
- **WHEN** the user traces an address with `--chain linea` and Etherscan answers "Community Free API Limit reached. Resets 2026-11-30 00:00:00 UTC"
- **THEN** the error says the shared free Etherscan quota for Linea is spent until 2026-11-30 00:00 UTC, the wallet is not shown as empty, the request is not retried and the answer is not cached

#### Scenario: Named reset already past
- **WHEN** Etherscan answers the same text at 08:00 UTC on 2026-11-30, after the reset it names
- **THEN** the error says the quota was spent again since its reset at 2026-11-30 00:00 UTC and refills at Etherscan's next daily reset
