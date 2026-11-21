# case-graphs Specification

## Purpose
How step graphs saved from the web UI are kept with a case: `chainrecon case add-graph` checks a saved investigation file as the page does and stores it in the case file (at most 20, each at most 10 MB), `case drop-graph` and `case show` manage them, and the web UI lists and opens them through read-only routes that accept a plain case name only.

## Requirements

### Requirement: Adding a step graph to a case
`chainrecon case add-graph NAME FILE [--title TEXT]` SHALL check FILE with the same shape checks and maximum caps as the web page's *Open*, and on success store it in the case under the next graph number, at most 20 graphs per case and 10 MB per file. A file that fails a check SHALL be refused with the reason and the case left unchanged.

#### Scenario: Adding a saved investigation
- **WHEN** the user runs `chainrecon case add-graph theft steps.json --title "first hop"` on a valid file
- **THEN** the case lists graph 1 with that title, its chain, seed, address and transfer counts

#### Scenario: Not an investigation file
- **WHEN** FILE is a JSON object without `chainrecon_steps`
- **THEN** the command fails with "not a ChainRecon investigation file" and the case is unchanged

#### Scenario: Twenty-first graph
- **WHEN** the case already holds 20 graphs
- **THEN** the command fails naming the limit of 20

### Requirement: Removing and listing case graphs
`chainrecon case drop-graph NAME N` SHALL remove graph N and keep the other numbers. `chainrecon case show NAME` SHALL list the graphs with number, title, chain, seed, addresses, transfers and the time added, with chain-derived text escaped for the terminal.

#### Scenario: Numbers stay stable
- **WHEN** a case holds graphs 1, 2 and 3 and the user drops graph 2
- **THEN** `case show` lists graphs 1 and 3

### Requirement: Case graphs in the web UI
`GET /api/cases` SHALL list the cases in the cases folder with their graphs' numbers, titles, chains, seeds and counts. `GET /api/case-graph?case=NAME&n=N` SHALL return the stored graph after checking it again. A `case` that is not a plain case name SHALL give 400 before any file is read; an unknown case or graph SHALL give 404. Neither route SHALL write a file, and both SHALL work under `--offline`.

#### Scenario: Opening a case graph
- **WHEN** the user chooses *Open* → *From a case…* and picks graph 1 of case `theft`
- **THEN** the page requests `/api/case-graph?case=theft&n=1` and draws it as from a file

#### Scenario: Path instead of a name
- **WHEN** a request asks for `case=../../etc/passwd` or `case=x.json`
- **THEN** the response is 400 and no file is read

#### Scenario: Edited case file
- **WHEN** a stored graph was edited by hand to hold 20000 transfers
- **THEN** `/api/case-graph` returns 400 saying the graph exceeds the caps

#### Scenario: Request from another site
- **WHEN** a request to `/api/cases` carries `Sec-Fetch-Site: cross-site`
- **THEN** the response is 403
