# trace-dead-ends Specification

## Purpose
Which Bitcoin addresses ChainRecon recognises as the end of an on-chain trail (a Lightning channel, a BTC→Monero atomic swap), how it marks them in transfers, traces and case files, and that the result is a heuristic, never a label or a risk score.

## Requirements

### Requirement: Lightning channels are recognised on Bitcoin

ChainRecon SHALL recognise a Bitcoin P2WSH address as a Lightning channel (method `lightning-channel`) when it is spent with the BOLT 3 funding script `2 <key1> <key2> 2 OP_CHECKMULTISIG` (two 33-byte keys, ascending), or when mempool.space's Lightning index lists it as a channel. Confidence SHALL be `high` for an index listing or a commitment-transaction spend, `medium` otherwise. Only Bitcoin SHALL be checked.

#### Scenario: Force-closed channel
- **WHEN** a P2WSH address is spent with the sorted 2-of-2 multisig witness script in a transaction with locktime 0x20xxxxxx and input sequence 0x80xxxxxx
- **THEN** it is recognised as a Lightning channel with confidence `high`

#### Scenario: Cooperatively closed channel
- **WHEN** a P2WSH address is spent with the sorted 2-of-2 multisig witness script and no commitment markers, and the index does not list it
- **THEN** it is recognised as a Lightning channel with confidence `medium`

#### Scenario: Open public channel
- **WHEN** a P2WSH address is unspent and mempool.space's Lightning index lists its funding output as a channel
- **THEN** it is recognised as a Lightning channel with confidence `high`

#### Scenario: Unspent unlisted P2WSH
- **WHEN** a P2WSH address is unspent and the index does not list it
- **THEN** it is not recognised

#### Scenario: Other multisig
- **WHEN** a P2WSH address is spent with a 2-of-3 multisig script, or with a 2-of-2 script whose keys are not in ascending order
- **THEN** it is not recognised as a Lightning channel

#### Scenario: Offline
- **WHEN** `--offline` is set
- **THEN** no request is made to the Lightning index, and recognition uses what the local store holds

### Requirement: Monero atomic swaps are recognised on Bitcoin

ChainRecon SHALL recognise a Bitcoin P2WSH address as the lock of a BTC→Monero atomic swap (method `xmr-atomic-swap`, confidence `medium`) when a transaction spends it with the witness script `<keyA> OP_CHECKSIGVERIFY <keyB> OP_CHECKSIG` of two 33-byte keys, the lock script of the COMIT / eigenwallet swap protocol. Any other script SHALL NOT be recognised as a swap.

#### Scenario: Swap lock spent
- **WHEN** a P2WSH address is spent with the witness script `<keyA> OP_CHECKSIGVERIFY <keyB> OP_CHECKSIG`
- **THEN** it is recognised as a Monero atomic swap lock with confidence `medium`

#### Scenario: Ordinary single-key P2WSH
- **WHEN** a P2WSH address is spent with a witness script holding one key and `OP_CHECKSIG`
- **THEN** it is not recognised as a swap

### Requirement: Trace ends at a dead end and says so

`trace`, `/api/trace` and graph exports SHALL show a recognised address reached by the trail as a terminal step naming the dead end, its confidence and `heuristic: <method>`, in both directions, and SHALL NOT follow the trail beyond it. Findings SHALL include a `heuristic` entry with method, confidence, value, transaction ids and risk 0. Other flows, counterparty totals, balance checks and transfer exports SHALL be unchanged.

#### Scenario: Funds go into a Lightning channel
- **WHEN** `chainrecon trace` follows an address that funded a channel with 0.05 BTC and paid one ordinary address
- **THEN** the tree shows the channel address with "↳ Lightning channel (confidence high) — payments inside the channel are off-chain; trail ends here [heuristic: lightning-channel]" and no children
- **AND** the ordinary address is followed as before

#### Scenario: Funds came out of a swap
- **WHEN** `chainrecon trace --direction in` reaches an address funded by the spend of a Monero swap lock
- **THEN** the lock address is shown as a terminal step "Monero atomic swap (confidence medium) — the other side of the trade is on Monero; trail ends here [heuristic: xmr-atomic-swap]"

#### Scenario: Graph JSON
- **WHEN** `/api/trace` builds the graph through a channel address
- **THEN** the channel node is marked terminal and carries `deadend` with the method, `confidence`, `kind` `heuristic` and the transaction ids

#### Scenario: Traced address is itself a channel
- **WHEN** the address given to `trace` is a recognised channel address
- **THEN** its flows are traced as for any address

### Requirement: Dead ends are leads, not labels

Case files (`report`, `investigate`, `/api/report`) SHALL list dead-end findings among heuristics with method, its one-line description, confidence and transaction ids. No address SHALL get a label, a label type or risk points from a dead-end finding, and `labels why` SHALL show nothing for it. Words shown for a dead end SHALL come from ChainRecon's own text, never from chain data.

#### Scenario: Report with a channel
- **WHEN** `chainrecon report` runs on an address whose funds went into a Lightning channel
- **THEN** the case file lists the channel address with "Lightning channel", the confidence and `heuristic: lightning-channel`
- **AND** the risk score and labels equal those of a run where the channel is not recognised

### Requirement: Stored history carries dead-end marks

The local store SHALL keep the dead-end method and confidence of Bitcoin transfer rows so `--offline` traces show the same dead ends. A store written by an earlier version SHALL have its Bitcoin rows read again from the network on next use; rows of other chains SHALL be kept.

#### Scenario: Upgrade from an earlier store
- **WHEN** a store written before this change is opened
- **THEN** its Bitcoin rows are fetched again on next use, and its Ethereum and TON rows are kept

#### Scenario: Offline trace
- **WHEN** a trace that found a channel is run again with `--offline`
- **THEN** the same channel step is shown without any network request
