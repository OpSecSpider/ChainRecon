## MODIFIED Requirements

### Requirement: Risk by label type
Each label SHALL have one type with a weight: sanctioned 100, mixer 90, scam 85, bridge 40, exchange 20, dex, service and unknown 0. The risk score SHALL be the maximum of that weight and the weights of the address's risk categories (spec risk-scoring). An unlabelled address SHALL be reported as unknown with risk 0 together with the sanctions screening state, which the tool SHALL NOT present as a clearance.

#### Scenario: Unlabelled address
- **WHEN** the user runs `chainrecon label` on an address no source knows and sanctions lists imported on 2026-11-20 are stored
- **THEN** the output says "Unknown address — no label, risk 0/100; sanctions lists from 2026-11-20"

#### Scenario: Type weight is the floor
- **WHEN** an address is labelled `bridge` and has no risk category
- **THEN** its risk score is 40, as before

### Requirement: Imported labels can be hidden locally
A user SHALL be able to hide an imported label on their machine. A hidden label SHALL NOT be shown or set risk, SHALL survive `update-labels`, and SHALL stay listed as hidden in `labels why` and case files. The one exception SHALL be a hidden row of a current official sanctions list: it still gives its sanctions, DPRK or terrorism risk category, marked hidden (spec risk-scoring).

#### Scenario: Hidden imported label
- **WHEN** the user runs `chainrecon labels hide ADDRESS --dataset graphsense-tagpacks --reason "…"`
- **THEN** that dataset's label is no longer shown for the address and the next source's label is
- **AND** `labels why` lists the hidden row as "hidden on this machine" with the reason
- **AND** the next `update-labels` does not bring it back

#### Scenario: Hidden sanctions row
- **WHEN** the user hides the `ofac-0xb10c` row of an address
- **THEN** that row's label is not shown, but the risk score stays 100 with category `sanctions` marked "(hidden on this machine)"
