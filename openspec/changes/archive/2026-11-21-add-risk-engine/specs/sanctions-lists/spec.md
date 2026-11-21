## MODIFIED Requirements

### Requirement: FBI attribution is not a sanction
Wallets from `us_fbi_lazarus_crypto` SHALL be typed `scam` with category `hack`, strength 3 and source kind `official-list`, and SHALL NOT be shown as sanctioned. They SHALL carry the risk categories `dprk` and `hack` (spec risk-scoring), so their risk score is 100.

#### Scenario: Lazarus wallet from the FBI list
- **WHEN** an address is only in `os-us_fbi_lazarus_crypto`
- **THEN** `chainrecon label ADDRESS` shows type `scam`, risk 100 with categories `dprk` and `hack`, the holder Lazarus Group, and no "Sanctioned" line
