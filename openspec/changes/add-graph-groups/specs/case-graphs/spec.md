## ADDED Requirements

### Requirement: Case file export
`chainrecon case export NAME [--out DIR] [--graph N]… [--group none|entity|cluster]` SHALL write `<NAME>-case.json` and `<NAME>-case.html` into DIR (default `~/chainrecon-reports`) and print their paths. Without `--graph` every step graph of the case SHALL be included. An unknown case or graph number, or a stored graph that fails the investigation checks again, SHALL stop with the reason and write nothing.

#### Scenario: Exporting a case
- **WHEN** the user runs `chainrecon case export theft` on a case with two step graphs
- **THEN** `theft-case.html` and `theft-case.json` are written and the terminal prints the paths

#### Scenario: Unknown graph
- **WHEN** the user runs `chainrecon case export theft --graph 7` and the case has no graph 7
- **THEN** the command fails naming graph 7 and nothing is written

### Requirement: Case file contents
The case file SHALL hold the case header, its addresses with label, entity and risk, and its notes. For each graph it SHALL hold title, chain, seed, saved time and counts, a drawing with summary nodes (and groups when `--group` is set), the per-address notes, the drawn addresses with label, entity, cluster and risk categories, the summaries with their members, and the transfers.

#### Scenario: Graph in the file
- **WHEN** a case graph has 25 counterparties in one step and fanout 20
- **THEN** the HTML draws 20 of them and one dashed "+5 addresses" node, and lists the 5 under that summary

### Requirement: Case file export makes no request
`case export` SHALL NOT make any network request. Labels, entities and clusters SHALL come from this machine's databases, and the files SHALL state their date.

#### Scenario: Offline
- **WHEN** the user runs `chainrecon --offline case export theft`
- **THEN** the same files are written and no request is made

#### Scenario: Date of the facts
- **WHEN** the label database was last updated on 2026-11-20
- **THEN** the HTML says "labels, entities and clusters as on this machine on 2026-11-20"

### Requirement: Case file PDF
`case export` SHALL also write `<NAME>-case.pdf` when the `pdf` extra and a font are available, as plain text and drawn shapes only; otherwise the terminal and the HTML SHALL say why there is no PDF. The PDF SHALL draw a graph of at most 150 drawn nodes and list the nodes of a larger one instead, saying so.

#### Scenario: Without the pdf extra
- **WHEN** fpdf2 is not installed
- **THEN** no PDF is written and the terminal and HTML say "no PDF: install the pdf extra"

#### Scenario: Graph too large to draw
- **WHEN** a stored graph has 400 drawn addresses
- **THEN** the PDF lists the 400 nodes with "graph too large to draw in the PDF (400 nodes); see the HTML"

### Requirement: Case file HTML is inert
The HTML case file SHALL run no script (the case JSON is embedded as inert data), SHALL carry a Content-Security-Policy, SHALL escape every label, entity name, note, memo and symbol, SHALL link only http/https URLs, and SHALL print the SHA-256 of the JSON file.

#### Scenario: Hostile note
- **WHEN** a per-address note in a stored graph is `<script>alert(1)</script>`
- **THEN** the HTML shows it as text and contains no script element besides the inert JSON block

### Requirement: Case file transfer cap
HTML and PDF SHALL list at most 1000 transfers per graph and then say how many more are in the JSON, which SHALL hold them all.

#### Scenario: Large graph
- **WHEN** a stored graph holds 2500 transfers
- **THEN** the HTML lists 1000 transfers and "1500 more transfers in theft-case.json"

### Requirement: Step graph export for link analysis
`chainrecon case export NAME --graph N --format graphml|gexf|csv` SHALL write `<NAME>-graph<N>.<ext>` with the drawn addresses, summary nodes and joined transfers of that graph, with the same attributes as `trace --export`. A link-analysis format SHALL require exactly one `--graph`.

#### Scenario: GraphML of a step graph
- **WHEN** the user runs `chainrecon case export theft --graph 1 --format graphml`
- **THEN** `theft-graph1.graphml` holds one node per drawn address and summary, with entity and risk attributes

#### Scenario: Two graphs with a link-analysis format
- **WHEN** the user runs `chainrecon case export theft --graph 1 --graph 2 --format csv`
- **THEN** the command fails with "--format csv takes exactly one --graph" and writes nothing
