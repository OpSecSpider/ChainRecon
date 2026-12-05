## ADDED Requirements

### Requirement: Resizable side panel
The side panel SHALL be resizable by dragging its left edge and by the keyboard on that edge, between 300 px and 60% of the window width, and SHALL keep the width in the browser across reloads. Double-clicking the edge SHALL reset it to 352 px. The graph SHALL redraw in the remaining space without changing its zoom.

#### Scenario: Widening the panel
- **WHEN** the user drags the panel's edge 200 px to the left and reloads the page
- **THEN** the panel is 200 px wider than before, within the limits, and the graph fills the rest

#### Scenario: Stored width out of range
- **WHEN** the stored width is not a number or is wider than 60% of the window
- **THEN** the panel opens at the clamped width and no error is shown

### Requirement: Incoming and outgoing flows in Overview
The *Profile* card SHALL show the number of incoming and outgoing transfers and the totals received and sent of the native asset, with USD when priced, and the same per token for token rows already in the store, from the rows `/api/profile` reads. When the read was cut, the card SHALL say the numbers cover the latest transfers only. Overview SHALL start no token read.

#### Scenario: XRP address from the store
- **GIVEN** the owner's store with rhnu1DRT9AmPmz9C78WoAiEyXFdaGvxgfk on xrp
- **WHEN** the page opens its Overview offline
- **THEN** Profile shows 480 incoming (203.41 XRP, 477 of them dust) and 421 outgoing (159.58 XRP)

#### Scenario: Tokens not read
- **WHEN** no token rows of the address are stored
- **THEN** Profile says tokens are not read yet and no token request is made

### Requirement: What the flow totals leave out
Fake tokens, lookalike transfers, self-transfers and CoinJoin rows SHALL be left out of the flow totals and their counts named. Dust SHALL stay in the totals and its count SHALL be named.

#### Scenario: Self-transfer
- **WHEN** the address sent 9 ETH to itself
- **THEN** neither total includes it and the card names one self-transfer

### Requirement: Counterparties ring in Overview
Overview SHALL show a *Counterparties (direct)* card with a ring whose left half is received and right half sent, split by counterparty category from `/api/exposure`, sized by USD or by native value when unpriced, with a legend of shares and amounts. Selecting a segment SHALL list its counterparties; selecting one SHALL open its Overview. All chain-derived text SHALL be escaped.

#### Scenario: Label with markup
- **WHEN** a counterparty's label is `<img src=x onerror=alert(1)>`
- **THEN** the ring's list shows it as text and no script runs
