# HANDOFF — add-xrpl-evm-axelar

Proposed 2026-12-03 on `feat/xrpl-evm-axelar` off main fc3b5cf. Owner picked "XRPL EVM + Axelar" from the keyless roadmap.

State: proposal, design, tasks, spec deltas (axelar-bridge new; evm-history, network-access modified). No code yet; all tasks open. Waits for the owner's "так, починай".

Live facts (2026-12-02/03) are in proposal.md: explorer.xrplevm.org keyless (300 calls/min), bridged XRP only as 0xEeee token rows from 0x0, Axelar addresses from axelar-contract-deployments mainnet.json (MIT), memo and calldata examples with tx hashes for the selftest.

Open question for 1.2: does a plain native send on XRPL EVM also emit a 0xEeee Transfer row?
