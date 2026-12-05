# mayachain-swaps Specification

## Purpose
MAYAChain, a THORChain fork with its own vaults, routers and indexer, writes the same swap memos. ChainRecon recognises MAYAChain deposits and payouts from chain data (its routers on Ethereum and Arbitrum, and THORChain-style memos that THORChain's Midgard has no record of), reads the other leg from MAYAChain's Midgard and shows it as MAYAChain's own record — a link, not a heuristic and not a label — so a trail that crosses chains through MAYAChain can be continued, while only marked transaction hashes leave the machine during analysis.

## Requirements

### Requirement: MAYAChain transactions recognised from chain data
ChainRecon SHALL treat a transfer to or from a MAYAChain router in the shipped router list (eth, arbitrum) as a MAYAChain deposit or payout and SHALL ask only MAYAChain's Midgard about it. A btc, ltc or doge transaction with a THORChain-style memo SHALL be asked of MAYAChain's Midgard when THORChain's Midgard answered that it has no record of it.

#### Scenario: Deposit through MAYAChain's Ethereum router
- **GIVEN** an address's history has an ETH transfer to `0xe3985e6b61b814f7cdb188766562ba71b446b46d`
- **WHEN** the user runs `chainrecon trace 0x… --chain eth`
- **THEN** that transfer is treated as a MAYAChain deposit and THORChain's Midgard is not asked about it

#### Scenario: Bitcoin payout written by MAYAChain
- **GIVEN** a Bitcoin payout carries `OUT:<hash>` and THORChain's Midgard has no action for it
- **WHEN** MAYAChain's Midgard has the swap
- **THEN** the line shows the swap as MAYAChain's record

#### Scenario: Neither protocol knows the transaction
- **WHEN** both Midgards answer with no action for a marked hash
- **THEN** the line says neither THORChain's nor MAYAChain's Midgard has a record of it, and nothing is stored

### Requirement: MAYAChain swap legs shown as MAYAChain's record
ChainRecon SHALL show a MAYAChain swap's other side (chain, address, amount, transaction hash, status) as MAYAChain's record with the host used, as a finding of kind `link` with method `mayachain-midgard`, with no label and no risk score. Funds that stay on MAYAChain SHALL be said as staying there, and legs on chains ChainRecon does not read SHALL carry that note and no trace command.

#### Scenario: BTC to ETH through MAYAChain
- **GIVEN** a traced Bitcoin address's deposit is recorded by MAYAChain as a swap paying ETH to `0x…` in an outbound transaction
- **WHEN** the address is traced
- **THEN** the line names MAYAChain, the amounts, the destination and the transaction, and gives `chainrecon trace 0x… --chain eth`

#### Scenario: Arbitrum payout
- **WHEN** the payout asset is `ARB.ETH`
- **THEN** the trace command uses `--chain arbitrum`

#### Scenario: Trade asset stays on MAYAChain
- **WHEN** the payout is a trade asset to a `maya1…` address with no outbound transaction
- **THEN** the line says the funds stay on MAYAChain at that address and gives no trace command

#### Scenario: Payout on THORChain or Zcash
- **WHEN** the payout is `THOR.RUNE` to `thor1…` or `ZEC.ZEC` to `t1…`
- **THEN** the leg is shown with its chain name and a note that ChainRecon does not read that chain

### Requirement: Only marked hashes sent to MAYAChain during analysis
During `trace`, `report`, `investigate` and `crosschain`, ChainRecon SHALL send MAYAChain's Midgard only hashes of transactions marked from chain data, and SHALL NOT send any address or key. `chainrecon mayachain ADDRESS` SHALL send that address and SHALL say so first in its output and in its help.

#### Scenario: Asking about an address on purpose
- **WHEN** the user runs `chainrecon mayachain bc1q…`
- **THEN** the output first says the address is sent to MAYAChain's Midgard at the configured host and then lists its swaps

#### Scenario: Protocol named by the user
- **WHEN** the user runs `chainrecon thorchain <hash>` for a hash only MAYAChain knows
- **THEN** only THORChain's Midgard is asked and the answer says it has no record

### Requirement: MAYAChain lookups share caps and storage
MAYAChain lookups SHALL count toward the same `--max-swaps` cap as THORChain's, one per transaction even when it was asked of both. Finished MAYAChain swaps SHALL be stored with their protocol and reused without a request; `--offline` and `--fresh` SHALL behave as for THORChain. A MAYAChain failure SHALL be said per swap without stopping THORChain lookups.

#### Scenario: Second run
- **WHEN** a trace that found a MAYAChain swap runs again
- **THEN** no request goes to either Midgard for that transaction

#### Scenario: MAYAChain down
- **WHEN** midgard.mayachain.info answers HTTP 503 during a trace that also passes THORChain deposits
- **THEN** MAYAChain lines say "not looked up (MAYAChain Midgard: 503)" and THORChain swaps are still looked up
