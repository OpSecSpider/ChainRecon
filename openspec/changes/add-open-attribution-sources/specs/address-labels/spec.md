# Spec Delta

## ADDED Requirements

### Requirement: Imported labels keep provenance
Every label imported from an open dataset SHALL record the dataset name, the upstream source or reference the dataset cites for it (when given), the dataset's licence, the import date, and a confidence. `chainrecon labels why ADDRESS` SHALL show these fields for every source that knows the address, not only the one whose label is shown.

#### Scenario: Address known to two datasets
- **WHEN** an address is listed by both GraphSense TagPacks and eth-labels
- **AND** the user runs `chainrecon labels why ADDRESS`
- **THEN** both entries are shown, each with its dataset, upstream source, licence, import date and confidence

#### Scenario: Dataset gives no upstream source
- **WHEN** an imported label has no upstream source in its dataset
- **THEN** `labels why` shows the dataset and "no upstream source cited"

#### Scenario: Case file shows a weak label
- **WHEN** a case file (HTML, Markdown or JSON) or an evidence pack shows a label whose only source has strength 1
- **THEN** the label is marked "weak source" where it is shown
- **AND** the file names the label's dataset, upstream source, licence and import date

### Requirement: Attributions and heuristics stay apart
Results of heuristics (address clusters, common-funder links, gas clustering) SHALL NOT be stored or shown as labels. Wherever both appear (terminal, `/api/*` JSON, case files), a heuristic result SHALL be marked as heuristic and name its method.

#### Scenario: Clustered address without a label
- **WHEN** a heuristic groups an unlabelled address with a labelled exchange address
- **THEN** the unlabelled address stays unlabelled
- **AND** the report shows the grouping as heuristic with its method
