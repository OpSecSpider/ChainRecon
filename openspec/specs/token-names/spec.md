# token-names Specification

## Purpose
A token's name and its indexer's scam flag decide whether ChainRecon treats it as junk (link bait, bait words, phishing domains, flagged jettons). They are kept in the local store once per token contract, so the same history gives the same verdict whether it was read from the network, from the store, with `--offline` or as the stored part of an extended read; older stores are refreshed by reading again, never by deleting rows; names stay untrusted text.

## Requirements

### Requirement: Stored token reads keep names and scam flags
When ChainRecon stores token transfers in `transfers.sqlite`, it SHALL keep each token's name and the indexer's scam flag where the source gives them, once per token contract, and SHALL return them with every stored row of that contract. A token's junk verdict and reason SHALL be the same whether its history was read from the network, from the store within 24 hours, with `--offline`, or as the stored part of an extended read. An empty name from a later read SHALL NOT erase a stored one.

#### Scenario: Link bait read back from the store
- **WHEN** an Ethereum address received a token named "Visit usdtunlock.com to claim" with symbol "USDT" from a contract that is not Tether's, and `tokens` is run twice within 24 hours
- **THEN** both runs hide the token as junk with the same reason naming `usdtunlock.com`

#### Scenario: Offline read
- **WHEN** the same history was stored after this change and `tokens --offline` is run
- **THEN** the token is hidden as junk with the same reason and nothing is fetched

#### Scenario: Scam flag on TON
- **WHEN** a jetton flagged as scam by the indexer was stored and its history is read from the store
- **THEN** the jetton is treated as junk with the reason "flagged as scam by the indexer"

#### Scenario: One read names every stored row of the contract
- **WHEN** stored rows of a token have no name and a later read of another address stores a row of the same contract with a name
- **THEN** stored reads of both addresses return that name

### Requirement: Older stores are refreshed, not deleted
On first use after this change, ChainRecon SHALL mark every stored token history as stale and to be read from the start of its newest window, without deleting stored rows. Until such a history is read again online, stored rows SHALL be returned and judged by their symbol only, as before.

#### Scenario: Upgrade keeps offline reads
- **WHEN** a store written before this change holds token rows and `tokens --offline` is run
- **THEN** the stored tokens are listed as before and nothing is fetched

#### Scenario: Next online read fills names
- **WHEN** the same store is used online with `tokens` on an address whose token history was stored
- **THEN** that history is read again from its newest transfers, and junk tokens among them are judged by their names

### Requirement: Stored token names stay untrusted text
A stored token name SHALL be kept as given up to 1,000 characters. A stored name SHALL reach output no further than a name read from the network does: only inside a junk reason, which quotes nothing of the name but the matched link, handle or bait word, and as escaped text in terminal and HTML output.

#### Scenario: Markup in a stored name and symbol
- **WHEN** a stored token has the symbol `[b]GIFT` and the name `<img src=x onerror=alert(1)> [red]claim[/red] at evil-bait.com`, and `tokens --all` is run from the store
- **THEN** the symbol is printed as the literal text `[b]GIFT`, the reason names `evil-bait.com`, and neither the `<img` tag nor the `[red]` markup appears in the output
