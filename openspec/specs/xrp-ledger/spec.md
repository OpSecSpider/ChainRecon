# xrp-ledger Specification

## Purpose
XRP Ledger accounts read keylessly over JSON-RPC (xrplcluster.com, or the user's own server): classic and X-addresses, amounts from `delivered_amount` only, issued tokens as issuer plus currency, DEX trades kept out of counterparties, destination tags with shared deposit accounts that stop the trace, the activating payment as funder, history paged within the public server's quota, and a balance check that reports the reserve as locked.

## Requirements

### Requirement: XRP Ledger as a traced chain
ChainRecon SHALL accept `--chain xrp` wherever a chain is chosen (CLI and web) and read XRP Ledger accounts through the XRPL JSON-RPC API (`account_info`, `account_lines`, `account_tx`) at xrplcluster.com, or at `CHAINRECON_XRPL_URL` when set. No API key SHALL be needed. Requests SHALL be paced at least 0.5 s apart per host and SHALL be validated responses only (`validated: true`); an error answer SHALL be raised as an error, never shown as an empty history, and SHALL NOT be cached.

#### Scenario: Balance of an account
- **WHEN** the user runs `chainrecon balance rEb8TK3gBgk5auZkwc6sHnwrGVJH8DuaLh --chain xrp`
- **THEN** the XRP balance of the validated ledger is shown in XRP (drops / 1,000,000)

#### Scenario: Account not found
- **WHEN** `account_info` answers `actNotFound`
- **THEN** the command says the account does not exist on the ledger (never funded, or deleted), not that it holds 0 XRP

#### Scenario: Server error
- **WHEN** the server answers HTTP 503 or an `error` field other than `actNotFound`
- **THEN** the command reports an XRP Ledger error with the error code, and no transfer list is shown as empty

### Requirement: A spent server quota is waited out
A spent server quota (`tooBusy` with "retry in ~N ms") SHALL be waited out, said on stderr, at most twice and at most 90 s each; a longer wait SHALL be an error that suggests `CHAINRECON_XRPL_URL`.

#### Scenario: Short wait
- **WHEN** xrplcluster.com answers `tooBusy` with "retry in ~4000ms"
- **THEN** the command says it waits 5 s, asks again and goes on

#### Scenario: Long wait
- **WHEN** the answer says "retry in ~96642ms"
- **THEN** the command stops with an XRP Ledger error that suggests `CHAINRECON_XRPL_URL`, and no balance or history is shown

### Requirement: XRP addresses
An XRP address SHALL be a classic address (`r…`, base58 with the XRPL alphabet, 25-byte payload with type 0x00 and a valid double-SHA-256 checksum). An X-address (`X…`/`T…`) SHALL be decoded into its classic address and destination tag; a test-net X-address SHALL be refused. Addresses SHALL be compared case-sensitively.

#### Scenario: Classic address with a bad checksum
- **WHEN** the user passes an `r…` address with one character changed
- **THEN** the command refuses it with "bad checksum" and contacts no host

#### Scenario: X-address
- **WHEN** the user runs `chainrecon profile X… --chain xrp` with a main-net X-address that carries a tag
- **THEN** the account read is the classic address it encodes, and the destination tag it carries is shown as the tag the investigator asked about

### Requirement: Delivered amounts only
XRP transfer rows SHALL be built from successful (`tesSUCCESS`) validated transactions only. The amount received SHALL be the metadata's `delivered_amount`, never `Amount` or `DeliverMax`. A payment with the partial-payment flag SHALL be marked `partial`.

#### Scenario: Partial payment
- **GIVEN** a payment with `Amount` 1,000,000 XRP, the partial-payment flag and `delivered_amount` 0.000001 XRP
- **WHEN** the receiving account's transfers are read
- **THEN** the row holds 0.000001 XRP and is marked `partial`

#### Scenario: Failed transaction
- **WHEN** a payment's result is `tecPATH_DRY`
- **THEN** no transfer row is made for it, and only its fee counts in the balance check

### Requirement: Value-moving transaction types
`Payment`, `AccountDelete` (the remaining balance to `Destination`), `CheckCash`, `EscrowFinish` and `PaymentChannelClaim` SHALL make transfer rows. The amount a sender lost SHALL come from its own balance change in the metadata minus the fee. DEX offers and AMM swaps SHALL make a `dex` row on the account that is never a counterparty.

#### Scenario: Offer crossed on the DEX
- **WHEN** an `OfferCreate` of the traced account crosses and trades 100 XRP for 50 USD
- **THEN** a `dex` row shows 100 XRP out and 50 USD in, and no counterparty is added to the trace

#### Scenario: Account deleted into an exchange
- **WHEN** an `AccountDelete` sends the remaining balance to `rExchange…` with a destination tag
- **THEN** the row goes from the deleted account to `rExchange…` with the delivered XRP and the tag

### Requirement: Tokens on the XRP Ledger
Issued tokens (IOUs) SHALL be kept apart from XRP and from each other by `issuer` + `currency`: the row's `contract` SHALL be `<issuer>.<currency>`, its symbol the currency code (a 40-hex code decoded to ASCII when it is printable, else the hex). Only tokens whose issuer is in ChainRecon's shipped token list SHALL be priced; any other token SHALL be shown unpriced with its issuer. A token whose name imitates a listed one under another issuer SHALL be flagged as an imitation like a fake ERC-20.

#### Scenario: RLUSD from its issuer
- **WHEN** an account receives RLUSD issued by Ripple's listed issuer
- **THEN** the row's symbol is RLUSD, the contract names that issuer, and the value is priced as a stablecoin

#### Scenario: Look-alike token
- **WHEN** an account receives a token with currency code `USD` from an issuer not in the list
- **THEN** the row says the token is unlisted, shows its issuer, and gives no USD value

### Requirement: Destination tags are shown
A row SHALL carry the transaction's `DestinationTag` and `SourceTag` when present. When the receiving account requires destination tags (`requireDestinationTag` in `account_info`), profiles, traces and reports SHALL say that the account is likely a shared deposit address of a service and that the tag identifies the customer at that service.

#### Scenario: Deposit to an exchange
- **GIVEN** `rEb8TK3gBgk5auZkwc6sHnwrGVJH8DuaLh` requires destination tags
- **WHEN** a traced payment goes to it with tag 568854578
- **THEN** the edge shows "tag 568854578", and the line says the tag identifies the depositor at the service; the trace does not expand that account's other customers

#### Scenario: Tag in a report
- **WHEN** a report's trace ends at a tagged deposit
- **THEN** the case JSON keeps the destination tag with the edge, so a request to the service can name it

### Requirement: Account activation as the funder
On XRP the funder of an account SHALL be the sender of the transaction whose metadata creates its `AccountRoot` (the activation payment); funder search SHALL report it as "activated by" with that transaction, and SHALL NOT walk the activator's own history to find it.

#### Scenario: Activated by an exchange withdrawal
- **WHEN** the first transaction of `r…` is a payment from a labelled exchange account that created the account
- **THEN** `chainrecon funder r… --chain xrp` names that exchange as the activator, with the transaction hash and amount

### Requirement: XRP history paging and storage
XRP history SHALL be read newest first with `account_tx` markers, at most `--history-pages` pages (1–20, default 5). Histories SHALL be kept in `transfers.sqlite` like the other chains; a later read SHALL ask only for ledgers after the newest one stored. `--offline` SHALL answer from stored rows and `--fresh` SHALL read again. A cut-off history SHALL be said with how many pages were read.

#### Scenario: Busy account on xrplcluster.com
- **WHEN** the user profiles an account with more than 1,000 transactions on xrplcluster.com without `--history-pages`
- **THEN** 5 pages of 200 are read about 9 s apart, the newest 1,000 transactions are used, and the output says the history was cut and how to read more

#### Scenario: Own server
- **WHEN** `CHAINRECON_XRPL_URL` is set and the same account is profiled
- **THEN** pages are 1,000 transactions, 0.5 s apart, and 5,000 transactions are read

#### Scenario: Second read
- **WHEN** the user profiles the same account again online
- **THEN** `account_tx` is asked with `ledger_index_min` after the newest stored ledger, and the stored rows are reused

### Requirement: XRP pages fit the public quota
On xrplcluster.com an `account_tx` page SHALL be 200 transactions and pages SHALL start at least 9 s apart, which keeps a read under its unit quota (about 7 units per transaction; 2,000 per 10 s, 10,000 per minute). On a server set with `CHAINRECON_XRPL_URL` a page SHALL be 1,000 transactions without that spacing.

#### Scenario: Pages on the public cluster
- **WHEN** a history of 600 transactions is read from xrplcluster.com
- **THEN** three requests of 200 are sent, the second and third about 9 s after the one before

#### Scenario: Pages answered from the cache
- **WHEN** the same pages were read in the last hour
- **THEN** they are answered from the cache without waiting

### Requirement: Balance check on XRP
`verify` on an XRP account SHALL reconcile the validated ledger balance against the XRP balance changes the read history's metadata records (transfers, fees, escrows, offers), list received, sent, fees and other moves, and SHALL state that the base reserve and owner reserves are locked, not missing. A match SHALL be `consistent`, never `verified`: the XRP Ledger publishes no independent gross totals. A cut history SHALL be `partial`; `--offline` SHALL say the check needs the network.

#### Scenario: Reconciled account
- **WHEN** the full history of a fixture account is read
- **THEN** `verify` reports CONSISTENT with the net equal to the balance, and lists the locked reserve separately

#### Scenario: Cut history
- **WHEN** the account has more transactions than the pages read
- **THEN** `verify` reports PARTIAL and says to raise `--history-pages`

### Requirement: Spendable and reserved balance
`profile` of an XRP account SHALL show the reserve (base reserve plus owner reserve per ledger object, read from the server, 1 XRP and 0.2 XRP when the server does not say) and the spendable balance beside the balance.

#### Scenario: Account with trust lines
- **WHEN** an account holding 100 XRP owns 3 ledger objects
- **THEN** the profile says "Reserved: 1.6 XRP (locked by the ledger) · spendable: 98.4 XRP"
