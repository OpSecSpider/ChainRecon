## ADDED Requirements

### Requirement: BitcoinHeist ransomware addresses on request
`chainrecon update-labels --bitcoinheist` SHALL download the BitcoinHeist dataset from UCI and store each Bitcoin address whose label is a ransomware family as an imported label in dataset `bitcoinheist`: name "Ransomware: <Family>", category `ransomware: <Family>` with the study prefix removed, the study as upstream, licence CC BY 4.0, strength weak, and the latest date the dataset saw the address. Rows labelled `white` SHALL NOT be stored, and the downloaded file SHALL NOT be kept.

#### Scenario: First import
- **WHEN** the user runs `chainrecon update-labels --bitcoinheist`
- **THEN** the output names the licence and citation and the number of ransomware addresses stored
- **AND** `chainrecon labels why` on a stored address shows "Ransomware: CryptoWall" from dataset `bitcoinheist`, upstream "BitcoinHeist (Padua study)", marked weak

#### Scenario: Risk
- **WHEN** an address carries only a `bitcoinheist` label
- **THEN** its risk shows the `ransomware` category, as a Ransomwhere label would

#### Scenario: Oversized download
- **WHEN** the server announces or sends more than 300 MB
- **THEN** the import stops, the partial file is deleted and the previous `bitcoinheist` labels stay

### Requirement: BitcoinHeist stays until dropped
Plain `update-labels` SHALL neither download nor remove the `bitcoinheist` dataset. `update-labels --bitcoinheist --drop` SHALL remove it without downloading; `--drop` without a dataset flag SHALL be refused. A failed or malformed download SHALL keep the previous dataset and print the error.

#### Scenario: Plain update keeps it
- **WHEN** the user runs `chainrecon update-labels` without `--bitcoinheist` after an import
- **THEN** archive.ics.uci.edu is not contacted and the `bitcoinheist` labels stay

#### Scenario: Drop
- **WHEN** the user runs `chainrecon update-labels --bitcoinheist --drop`
- **THEN** the `bitcoinheist` labels and dataset row are removed and nothing is downloaded

#### Scenario: Not a zip
- **WHEN** the download is not a zip holding `BitcoinHeistData.csv` with the expected header
- **THEN** the error is printed and the previous `bitcoinheist` labels stay
