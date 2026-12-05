# thorchain-swaps Specification

## Purpose
A THORChain swap moves funds from one chain to another through THORChain's vaults, and THORChain records both legs. ChainRecon recognises THORChain deposits and payouts from the chain's own data, reads the other leg from THORChain's indexer Midgard, and shows it as a link kept by the protocol — not a heuristic and not a label — so a trail that crosses chains through THORChain can be continued on the other side, while only THORChain transaction hashes leave the machine during analysis.

## Requirements

### Requirement: THORChain transactions recognised from chain data
ChainRecon SHALL mark a transaction as a THORChain deposit or payout only from the chain's own data: on eth, bsc and base a transfer to or from a router in the shipped list; on btc, ltc, doge, bch, xrp, tron and sol a memo starting with a THORChain prefix (`SWAP:`, `s:`, `=:`, `=<:`, `=>:` deposits; `OUT:`, `REFUND:` payouts; case-insensitive). Marks SHALL be stored and used under `--offline`.

#### Scenario: Deposit through the Ethereum router
- **GIVEN** an address's history has an ETH transfer to the THORChain router `0xd37bbe5744d730a1d98d8dc97c42f0ca46ad7146`
- **WHEN** the user runs `chainrecon trace 0x… --chain eth`
- **THEN** that transfer is treated as a THORChain deposit

#### Scenario: Bitcoin deposit memo
- **GIVEN** a Bitcoin transaction from the traced address has an OP_RETURN output `=:ETH.ETH:0x…`
- **WHEN** the address is traced
- **THEN** that transaction is treated as a THORChain deposit

#### Scenario: Unrelated OP_RETURN
- **GIVEN** a Bitcoin transaction's OP_RETURN text does not start with a THORChain memo prefix
- **WHEN** the address is traced
- **THEN** no THORChain line is shown for it and Midgard is not asked about it

#### Scenario: Marks offline
- **GIVEN** an address was traced online after this change and its history contained a THORChain deposit
- **WHEN** the user runs `chainrecon --offline trace` on it
- **THEN** the deposit is recognised from stored data

#### Scenario: Tron USDT deposit
- **GIVEN** a Tron account sent USDT to a THORChain vault by a contract call whose `raw_data.data` is `=:tr:T…`
- **WHEN** the user runs `chainrecon trace T… --chain tron`
- **THEN** the USDT transfer is treated as a THORChain deposit, though the call moved no TRX

#### Scenario: Tron USDT payout from a vault
- **GIVEN** a Tron account received USDT from an address in the shipped THORChain vault list
- **WHEN** the account is traced with `--direction in`
- **THEN** TronGrid is asked for that transaction once and, when its memo is `OUT:<hash>`, the transfer is treated as a THORChain payout
- **AND** a USDT transfer from an address not in the list causes no extra request

#### Scenario: Solana deposit memo
- **GIVEN** a Solana transaction from the traced address pays SOL to a THORChain vault and has an `spl-memo` instruction `=:s:0x…`
- **WHEN** the address is traced with `--chain sol`
- **THEN** that transfer is treated as a THORChain deposit

#### Scenario: Transfer to a vault without a memo
- **WHEN** a traced Tron or Solana account sent funds to a shipped THORChain vault with no THORChain memo
- **THEN** the transfer is not treated as a deposit and Midgard is not asked
- **AND** the vault is shown with the label "THORChain: Vault"

### Requirement: Swap legs shown as THORChain's record
For a recognised THORChain transaction, ChainRecon SHALL show the swap's other side as read from Midgard (chain, address, amount, transaction hash, status) and name it as THORChain's record with the host used. It SHALL NOT call it a heuristic nor add a label or risk score. For a destination ChainRecon reads, it SHALL give the command to trace there.

#### Scenario: ETH to BTC swap in a trace
- **GIVEN** the traced ETH address deposited 15.92 ETH to the router and Midgard records a successful swap paying 0.43816827 BTC to `bc1q…` in transaction `D2CF…`
- **WHEN** the user runs `chainrecon trace 0x… --chain eth`
- **THEN** under that edge a line shows 15.92 ETH → 0.43816827 BTC to `bc1q…`, the transaction hash and status success
- **AND** a line gives `chainrecon trace bc1q… --chain btc`
- **AND** the trace does not continue on Bitcoin by itself

#### Scenario: Payout seen from the receiving side
- **GIVEN** a Bitcoin address received a payout whose OP_RETURN is `OUT:<inbound hash>`
- **WHEN** the user runs `chainrecon trace bc1q… --chain btc --direction in`
- **THEN** that edge shows the source chain, address, amount and transaction of the swap

#### Scenario: Pending swap
- **WHEN** Midgard records the swap as pending with no payout
- **THEN** the line says the swap is pending and no destination is shown

#### Scenario: Refunded swap
- **WHEN** Midgard records a refund for the deposit
- **THEN** the line says the funds were refunded to the sender and gives Midgard's reason as quoted text

#### Scenario: Funds stay on THORChain
- **WHEN** the swap's payout is a trade or secured asset to a `thor1…` address with no outbound transaction
- **THEN** the line says the funds stay on THORChain at that address and gives no trace command

#### Scenario: Destination on a chain ChainRecon does not read
- **WHEN** the payout is on Cosmos (GAIA)
- **THEN** the leg is shown with its chain name and a note that ChainRecon does not read that chain, and no trace command is given

#### Scenario: Payout on XRP
- **WHEN** Midgard records a successful swap paying XRP to `r…`
- **THEN** a line gives `chainrecon trace r… --chain xrp`

#### Scenario: XRP payment with a THORChain memo
- **WHEN** a traced XRP account paid THORChain's XRP vault with the memo `=:BTC.BTC:bc1q…`
- **THEN** gateway.liquify.com is asked about that transaction hash only, and the swap is shown under the edge as on Bitcoin

#### Scenario: Findings in a report
- **WHEN** a report's trace passes a THORChain swap
- **THEN** the case JSON holds a finding of kind `link` with method `thorchain-midgard`, the legs and the status, and no risk score

### Requirement: Only THORChain transaction hashes sent during analysis
During `trace`, `report`, `investigate` and `crosschain`, ChainRecon SHALL send Midgard only the hashes of recognised THORChain transactions, a Solana hash in its own case and a hex hash upper-case, and SHALL NOT send any address under investigation or any API key. `chainrecon thorchain ADDRESS` SHALL send the address the user gave and SHALL say so in its help and output.

#### Scenario: Trace without THORChain activity
- **WHEN** the user traces an address whose history has no THORChain transaction
- **THEN** Midgard is not contacted

#### Scenario: Solana hash keeps its case
- **WHEN** a Solana deposit `N5Q6iYGB…` is looked up
- **THEN** Midgard is asked `actions?txid=N5Q6iYGB…` with the signature unchanged

#### Scenario: Asking about an address on purpose
- **WHEN** the user runs `chainrecon thorchain bc1q…`
- **THEN** the output first says that this address is sent to THORChain's Midgard at the configured host
- **AND** lists the swaps where the address sent or received

### Requirement: Swap lookups capped
A command SHALL make at most 25 Midgard swap lookups by default, changed with `--max-swaps` up to 200, and SHALL show a swap past the cap as not looked up with the cap and the option. `chainrecon thorchain ADDRESS` SHALL read at most 4 pages of 50 actions by default (`--pages`, up to 20) and SHALL say when more exist.

#### Scenario: Cap reached
- **GIVEN** a trace passes 30 THORChain deposits
- **WHEN** it runs with default options
- **THEN** 25 swaps are looked up and 5 lines say "not looked up (cap 25 reached; --max-swaps)"

### Requirement: Swaps stored
Finished swaps (success, refund) SHALL be stored and reused without a request; pending swaps SHALL be asked again after 10 minutes. `--fresh` SHALL ask again; `--offline` SHALL use stored swaps only and say "not looked up (offline)" for the rest.

#### Scenario: Second run
- **WHEN** the same trace runs again within a day and every swap was finished
- **THEN** no request goes to Midgard

#### Scenario: Offline without stored swap
- **WHEN** `chainrecon --offline trace` passes a THORChain deposit whose swap was never stored
- **THEN** the line says the swap was not looked up (offline) and no request is made

### Requirement: Midgard failures are said
When THORChain's Midgard cannot be reached or answers an error, each affected swap SHALL say it was not looked up with the error, with no secret from `CHAINRECON_MIDGARD_URL` in it, and no further request to that Midgard SHALL be made in that command. A failure SHALL NOT be shown as "no swap" and SHALL NOT be treated as "no record".

#### Scenario: Gateway down
- **WHEN** Midgard answers HTTP 503 three times during a trace
- **THEN** the THORChain lines say "not looked up (Midgard: 503)" and the rest of the trace is shown
- **AND** a Bitcoin memo transaction is not asked of MAYAChain's Midgard because of that failure

#### Scenario: No record in THORChain's Midgard
- **GIVEN** a Bitcoin payout carries an `OUT:` memo written by MAYAChain, which uses the same memos
- **WHEN** THORChain's Midgard answers with no action for its hash
- **THEN** MAYAChain's Midgard is asked about the same hash and nothing is stored from THORChain's empty answer

### Requirement: Untrusted Midgard text kept inert
Memos, addresses, asset names and refund reasons from Midgard SHALL be treated as untrusted: escaped in HTML, neutralised in CSV, cut to 200 characters, and a "trace on" command SHALL be printed only for an address valid on its chain.

#### Scenario: Hostile memo
- **WHEN** a swap's memo is `=<script>alert(1)</script>` and a reason starts with `=HYPERLINK(`
- **THEN** the case HTML shows the text escaped and the CSV cell does not start with `=`
