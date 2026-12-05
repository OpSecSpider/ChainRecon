## ADDED Requirements

### Requirement: Indirect ring in Overview
The counterparties card SHALL offer a *Look further (indirect)* action with a hop count of 1–3 that asks `/api/exposure` with `indirect=1` and draws the answer as an inner ring split by category, unresolved value in grey, marked heuristic pro-rata, with hop counts in the legend. Selecting an indirect segment SHALL list the reached counterparties with their intermediary path and share, and the unresolved reasons; each address SHALL open its Overview. All chain-derived text SHALL be escaped.

#### Scenario: Path with markup in a label
- **WHEN** an intermediary on a path is labelled `<img src=x onerror=alert(1)>`
- **THEN** the path list shows it as text and no script runs
