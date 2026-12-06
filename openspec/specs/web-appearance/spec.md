# web-appearance Specification

## Purpose
How the web UI looks: a light theme by default and a dark one on request, remembered by the browser; every colour taken from the theme's variables so text and category colours stay readable in both; switching recolours the open investigation in place; the header mark.

## Requirements

### Requirement: Light theme by default
The web UI SHALL open with a light background and dark text when the user has not chosen a theme, and SHALL offer a header switch to a dark theme. The chosen theme SHALL be kept in the browser's `localStorage` and applied before the page is first drawn.

#### Scenario: First visit
- **GIVEN** no theme is stored in the browser
- **WHEN** the user opens the web UI
- **THEN** the page is light

#### Scenario: Dark kept across reloads
- **GIVEN** the user switched to dark
- **WHEN** the page is reloaded
- **THEN** it opens dark without first showing the light theme

### Requirement: Switching theme keeps the investigation
Switching theme SHALL recolour the graph, the side panel, exposure rings and timeline in place, without fetching data and without moving nodes, closing the side panel or dropping steps.

#### Scenario: Switch during an investigation
- **GIVEN** a step graph with several nodes is open and a node is selected
- **WHEN** the user switches theme
- **THEN** node positions, the selection and the step history are unchanged and no request is sent to the server

### Requirement: Colours are readable in both themes
Every colour the page uses SHALL come from the theme's variables. Text SHALL have a contrast of at least 4.5:1 and category colours at least 3:1 against the theme's background; graph lines and labels SHALL NOT be the background's colour.

#### Scenario: No fixed dark-theme colour
- **WHEN** the page source is checked
- **THEN** no colour literal appears outside the two theme variable blocks

### Requirement: Header mark
The web UI header SHALL read `🕸️ ChainRecon`.

#### Scenario: Header
- **WHEN** the web UI is opened
- **THEN** the header shows the spider-web emoji before the name, and no magnifier

### Requirement: Toolbar in one row
The web UI SHALL show above the view tabs one toolbar row with the address, chain, asset and mode fields, *Investigate*, a trace-settings control holding direction, depth and grouping, and *File* and *Export* menus. *File* SHALL hold Save investigation, Open and From a case; *Export* SHALL hold Case file, Gephi, GraphML and CSV.

#### Scenario: Export from the menu
- **GIVEN** a graph is drawn
- **WHEN** the user opens *Export* and chooses *GraphML*
- **THEN** the same GraphML file is downloaded as before this change

#### Scenario: Settings not hidden silently
- **GIVEN** a link set direction `in` and depth 4
- **WHEN** the page opens
- **THEN** the trace-settings control shows that direction and depth without being opened

### Requirement: Menus usable by keyboard
Every toolbar menu SHALL open with a click, Enter or Space, move between items with the arrow keys, and close with Escape, a click outside or a chosen item. A disabled action SHALL stay disabled inside its menu.

#### Scenario: Escape closes
- **WHEN** the *File* menu is open and the user presses Escape
- **THEN** the menu closes and focus returns to its button

### Requirement: Graph controls
Undo and Fit SHALL be with the zoom controls on the graph. The category legend SHALL open from a Legend button on the graph rather than stay above it, and the flow-patterns note SHALL show as a one-line chip that expands on click.

#### Scenario: Legend on demand
- **WHEN** the user clicks *Legend*
- **THEN** the category colours are listed, in the theme's colours, and clicking again hides them

### Requirement: Victim checks in their own menu
The view tabs SHALL be Flow graph, Assessment, Timeline and Who sent funds here. Poisoning and Was I drained? SHALL open from a *Checks* menu in the tab row and show the same views as before; a link with `tab=check` or `tab=poison` SHALL still open them.

#### Scenario: Old link
- **WHEN** a link with `tab=check` is opened and *Investigate* pressed
- **THEN** the *Was I drained?* view is shown and *Checks* is marked active
