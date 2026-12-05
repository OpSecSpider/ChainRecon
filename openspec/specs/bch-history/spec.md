# bch-history Specification

## Purpose
Bitcoin Cash addresses read keylessly from Haskoin (api.haskoin.com, or the user's own haskoin-store): one prefixed CashAddr spelling for every address form, history paged within Haskoin's offset limit with a cut said, errors never shown as an empty wallet, and CashTokens not read.

## Requirements

### Requirement: Bitcoin Cash as a traced chain
ChainRecon SHALL accept `--chain bch` wherever a chain is chosen (CLI and web) and read Bitcoin Cash addresses from Haskoin (api.haskoin.com/bch, or `CHAINRECON_HASKOIN_URL` when set) without any API key, at least 0.25 s between requests. A Haskoin error SHALL be raised naming Haskoin, SHALL NOT be shown as an empty history and SHALL NOT be cached; a 429 answer SHALL be retried before it is raised.

#### Scenario: Balance of an address
- **WHEN** the user runs `chainrecon balance bitcoincash:qp3wjpa3tjlj042z2wv7hahsldgwhwy0rq9sywjpyy --chain bch`
- **THEN** the balance comes from Haskoin's address balance in BCH, and no key is sent

#### Scenario: Server down
- **WHEN** Haskoin answers 503 while a trace reads an address
- **THEN** the command says Haskoin's public server is unavailable and may be restarting, and the address is not shown as empty

### Requirement: One CashAddr form per address
Bitcoin Cash addresses SHALL be accepted as `bitcoincash:` CashAddr, as CashAddr without the prefix, and as legacy `1…`/`3…` when `--chain bch` is given, and SHALL be converted locally, with the checksum checked, to the lowercase prefixed CashAddr before any request, cache key, stored transfer or label lookup. A legacy address without `--chain` SHALL stay a Bitcoin address.

#### Scenario: Legacy input
- **WHEN** the user runs `chainrecon profile 1BoatSLRHtKNngkdXEeobR76b53LETtpyT --chain bch`
- **THEN** the output names the address `bitcoincash:qpmgpt0v364u4wkxw6lfaqu9ft0qh53vmvlkq4f9lr` and the request to Haskoin uses that form

#### Scenario: Bad checksum
- **WHEN** a CashAddr with one changed character is given
- **THEN** it is refused as not a valid Bitcoin Cash address and no request is sent

### Requirement: Bitcoin Cash history is paged and a cut is said
History SHALL be read newest first in pages with `limit` and `offset` until a short page, the command's transaction cap or Haskoin's offset limit (50,000); a history stopped by the cap or the offset limit SHALL be marked cut in the output, as on the other chains.

#### Scenario: Very busy address
- **WHEN** an address has more transactions than Haskoin lets a client page through
- **THEN** the output says the history was cut at Haskoin's limit and how many transactions were read

### Requirement: Bitcoin Cash tokens are not read
Outputs carrying CashTokens SHALL count with their BCH value only; `tokens --chain bch` SHALL say that Bitcoin Cash tokens are not read, and no token amount SHALL be shown as BCH.

#### Scenario: Tokens command
- **WHEN** the user runs `chainrecon tokens bitcoincash:q… --chain bch`
- **THEN** the command says Bitcoin Cash tokens are not read and sends no request
