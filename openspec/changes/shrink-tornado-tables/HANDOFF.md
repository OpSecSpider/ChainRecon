# HANDOFF — shrink-tornado-tables

Branch `feat/tornado-shrink` off `main` ae9378e.

## Proposal (2026-11-27)

Measured on a copy of the owner's `transfers.sqlite` (478 MB, schema 13): Tornado tables and indexes are about 455 MB of it. Variants built on copies (scratchpad, deleted): see design decision 4; chosen layout ≈ 330 MB, rebuild + VACUUM ≈ 7 s.

Stored vs 1.1 measurement (stored is at a later block): 0.1 ETH 77,996 / 71,393 (measured 77,996 / 71,363); 1 ETH 98,665 / 94,409 (98,662 / 94,397); 10 ETH 80,587 / 78,266 (equal); 100 ETH 50,643 / 47,848 (50,643 / 47,845). No shortfall visible, but the measurement predates `maybe_full`; task 2.3 re-counts.

All tasks open; waiting for the owner's approval.
