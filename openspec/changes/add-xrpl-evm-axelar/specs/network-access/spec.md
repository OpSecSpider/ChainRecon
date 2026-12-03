## ADDED Requirements

### Requirement: XRPL EVM through its explorer, keyless
ChainRecon SHALL read XRPL EVM history from the Etherscan-compatible API of the chain's Blockscout explorer (explorer.xrplevm.org/api) with the same parameters as Etherscan, without `chainid` and without any API key, at most 4 requests a second. An explorer limit, an error or an answer that internal transactions are not yet indexed SHALL be reported naming explorer.xrplevm.org and SHALL NOT be shown as an empty wallet or cached.

#### Scenario: Tracing an XRPL EVM address
- **WHEN** the user runs `chainrecon trace 0x… --chain xrplevm` on an address with no Axelar transaction
- **THEN** history comes from explorer.xrplevm.org and prices from api.coingecko.com and coins.llama.fi, and api.etherscan.io is not contacted

#### Scenario: No Etherscan key
- **WHEN** `ETHERSCAN_API_KEY` is set and the user runs `chainrecon profile 0x… --chain xrplevm`
- **THEN** the requests to explorer.xrplevm.org carry no `apikey` and no `chainid`

#### Scenario: Internal transactions not yet indexed
- **WHEN** explorer.xrplevm.org answers `txlistinternal` with status 2
- **THEN** the command says the explorer has not indexed that address's internal transactions yet, the answer is not cached, and the next run asks again

#### Scenario: Avalanche unchanged
- **WHEN** an Avalanche address is read after this change
- **THEN** requests still go to api.routescan.io without a key and at most 2 a second

### Requirement: Axelar reads touch only Axelar transactions
During analysis ChainRecon SHALL read a transaction again for Axelar only when the history already shows it sent to or from an address in the shipped Axelar list, or, on XRPL EVM, as a mint of XRP from 0x0000000000000000000000000000000000000000; it SHALL ask only the chain's own history host, and at most 50 such reads per command.

#### Scenario: XRPL payment to Axelar
- **WHEN** a trace on `xrp` passes a Payment to rfmS3zqrQrka8wVyhXifEeyTwe8AMz2Yhw
- **THEN** xrplcluster.com is asked for that transaction once, and no other host is contacted for it

#### Scenario: Unrelated transactions
- **WHEN** a trace passes transactions none of which touch an Axelar address
- **THEN** no transaction is read again
