## ADDED Requirements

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
