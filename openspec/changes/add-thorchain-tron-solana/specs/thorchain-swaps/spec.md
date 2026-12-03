## MODIFIED Requirements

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
