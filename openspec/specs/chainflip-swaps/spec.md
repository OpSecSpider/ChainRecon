# chainflip-swaps Specification

## Purpose
Chainflip, a cross-chain swap protocol without memos, takes deposits at its Vaults and at reused deposit-channel addresses and pays out from its vaults. ChainRecon recognises those deposits and payouts from chain data (the shipped Vault list, a hop that passes funds on to a Vault, a Bitcoin vault swap's OP_RETURN), reads the other leg of a deposit from Chainflip's status API by the deposit hash and shows it as Chainflip's own record — a link, not a heuristic and not a label — while never sending an address, pacing requests to the host's limit, and saying that a payout cannot be traced back to its swap.

## Requirements

### Requirement: Chainflip transactions recognised from chain data
ChainRecon SHALL treat as a Chainflip deposit a transfer to a Chainflip Vault in the shipped list (eth, arbitrum, bsc, tron), a transfer into an address whose history read in the same run passes that asset on to a Vault (channel deposit), and a btc transaction whose output 1 is an `OP_RETURN` with Chainflip's version byte and no THORChain-style memo. A transfer from a Vault SHALL be a Chainflip payout. No extra history SHALL be fetched to find channel deposits.

#### Scenario: Vault swap on Ethereum
- **GIVEN** an address's history has a transfer to `0xf5e10380213880111522dd0efd3dbb45b9f62bcc`
- **WHEN** the user runs `chainrecon trace 0x… --chain eth`
- **THEN** that transfer is treated as a Chainflip deposit and its hash is looked up

#### Scenario: Channel deposit seen through the next hop
- **GIVEN** a traced address sent 5,000 USDT to address X and X's history read by the trace passes 5,000 USDT to the Ethereum Vault afterwards
- **WHEN** the trace is shown
- **THEN** the transfer to X is treated as a Chainflip channel deposit and its hash is looked up

#### Scenario: Pass-on elsewhere
- **WHEN** X passes the funds to an address that is not a Chainflip Vault
- **THEN** the transfer to X is not treated as a Chainflip deposit

#### Scenario: THORChain memo is not Chainflip
- **WHEN** a btc transaction's `OP_RETURN` is a THORChain-style memo
- **THEN** Chainflip is not asked about it

### Requirement: Bitcoin vault-swap addresses count as Chainflip vaults
The shipped list's Bitcoin entries SHALL include, besides each epoch's vault, that epoch's vault-swap addresses (the addresses Bitcoin vault swaps are paid into, each naming its vault). A transfer from a vault-swap address SHALL be a Chainflip payout, the address SHALL NOT be followed, and `labels why` SHALL say it is a vault-swap address and name its vault.

#### Scenario: Payout from a vault-swap address
- **GIVEN** a traced Bitcoin address received funds in a transaction whose only input is a Chainflip vault-swap address in the shipped list
- **WHEN** the user runs `chainrecon trace bc1q… --chain btc --direction in`
- **THEN** the line says it is a Chainflip payout whose source swap cannot be looked up by payout hash, the vault-swap address is not followed, and nothing is sent to Chainflip

### Requirement: Chainflip swap legs shown as Chainflip's record
ChainRecon SHALL show a Chainflip swap's other side (chain, address, asset, amount, transaction hash, state) as Chainflip's record with the host used, as a finding of kind `link` with method `chainflip-status`, with no label and no risk score. Refunds and failed swaps SHALL say so. Legs on chains ChainRecon does not read SHALL carry that note and no trace command.

#### Scenario: USDT on Ethereum to BTC
- **GIVEN** a traced address's deposit is recorded by Chainflip as a completed swap paying BTC to `bc1q…` in an egress transaction
- **WHEN** the address is traced
- **THEN** the line names Chainflip, the amounts, the destination and the transaction, and gives `chainrecon trace bc1q… --chain btc`

#### Scenario: Leg on Polkadot
- **WHEN** the destination chain is Polkadot
- **THEN** the leg is shown with that chain's name, a note that ChainRecon does not read it, and no trace command

#### Scenario: Payout cannot be traced back
- **WHEN** a traced address received funds from a Chainflip Vault
- **THEN** the line says it is a Chainflip payout whose source swap cannot be looked up by payout hash, and no request is sent

### Requirement: Only deposit hashes sent to Chainflip
ChainRecon SHALL send Chainflip's status API only hashes of deposit transactions recognised from chain data during analysis, and the hash, swap id or channel id the user gives to `chainrecon chainflip`. It SHALL NOT send any address or key to Chainflip; `chainrecon chainflip` SHALL refuse an address.

#### Scenario: Address given to the command
- **WHEN** the user runs `chainrecon chainflip bc1q…`
- **THEN** nothing is sent and the output says which identifiers are accepted

### Requirement: Chainflip lookups are paced, capped and cached
Chainflip lookups SHALL count toward the shared `--max-swaps` cap, SHALL be spaced at least `CHAINRECON_CHAINFLIP_PACE` seconds apart (default 4), and after a 429 or a failure SHALL stop for the rest of the run with each remaining swap saying it was not looked up and why, without stopping THORChain or MAYAChain lookups. Finished swaps SHALL be stored and reused without a request; `--offline` SHALL read only stored swaps and `--fresh` SHALL ask again.

#### Scenario: Rate-limited
- **WHEN** the status API answers 429
- **THEN** later Chainflip swaps in that run say "not looked up (rate-limited)" and THORChain lookups still go

#### Scenario: Second run
- **WHEN** a trace that found a completed Chainflip swap runs again
- **THEN** the swap is shown from the store and the status API is not asked
