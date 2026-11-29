## MODIFIED Requirements

### Requirement: Source priority
A lookup SHALL answer from the first source that knows the address, in this order: the curated set shipped in `labels/known.json`; the imported lists and the built-in law-enforcement citations of the hack catalogue (`hacks-le`, official tier, after the FBI Lazarus list), where a sanctions row wins over another official row; addresses known only by prefix and suffix (`labels/partial.json`); the downloaded OKX proof-of-reserves set; cached tonapi names (TON) or cached Tronscan tags (Tron).

#### Scenario: Curated label beats an imported one
- **WHEN** an address is in `known.json` and in the imported phishing list
- **THEN** `chainrecon label ADDRESS` shows the `known.json` name

#### Scenario: Sanctions row beats a catalogue citation
- **WHEN** an address is in `os-us_ofac_sdn` and in a law-enforcement block of the hack catalogue
- **THEN** the OFAC row is the shown label and the address still has the `hack` category from `hacks-le`
