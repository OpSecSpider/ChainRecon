## ADDED Requirements

### Requirement: Pool event tables are compact
The local Tornado Cash tables SHALL store only what sync, status and linking read: no commitment or nullifier hash, one index serving lookups by transaction, and a recipient index over withdrawals only. Opening a store made with the earlier layout SHALL rebuild the tables from the stored rows once, without any network request, keeping every event, depositor and sync cursor.

#### Scenario: Upgrade keeps the synced data
- **WHEN** a store synced with the earlier layout (schema version 13) is opened
- **THEN** it has the same number of events per pool and kind, the same depositors and the same cursors, no `note` column, and a following `tornado sync` requests only blocks after the stored cursors

#### Scenario: Pairings unchanged
- **WHEN** `tornado link` runs on the same deposit before and after the upgrade
- **THEN** it returns the same candidates, scores and evidence

#### Scenario: Interrupted upgrade
- **WHEN** copying the rows fails during the upgrade
- **THEN** the old tables and schema version stay, and the next open tries again
