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

### Requirement: Imported label text is shown as text
Names, categories and upstream URLs from imported datasets SHALL be treated as untrusted text: escaped in HTML, unable to open raw HTML, a link or a table cell in Markdown, shown as text in the terminal, and unable to start a formula in CSV. URLs from datasets SHALL be shown as text, not as links.

#### Scenario: Label with markup and a formula
- **WHEN** an imported label is named `<script>alert(1)</script>` and another `=HYPERLINK("https://evil.example","x")`
- **AND** the user saves a case file, an evidence pack and a CSV export showing them
- **THEN** the HTML shows the name as text and holds no `<script>` element
- **AND** the CSV cell starts with an apostrophe, so a spreadsheet shows it as text
