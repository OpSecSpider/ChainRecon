## ADDED Requirements

### Requirement: Axelar legs on the page's arrows
In `/api/trace`, an arrow into or from an Axelar address SHALL carry the lines `trace` prints under that edge (grouped legs, Axelarscan's record, continue commands as links), within the same caps. The arrow's tooltip SHALL show the first line, and clicking it SHALL list all lines in the panel instead of opening the explorer.

#### Scenario: Auto trace of a sender
- **GIVEN** 0x16A4E49030E2D07D1D58590533651b761841f316 sent 0.001 XRP through Axelar ITS to rhnu1DRT9AmPmz9C78WoAiEyXFdaGvxgfk on the XRP Ledger in 0x030250e8…61b2
- **WHEN** the page runs *Auto trace* on it on xrplevm and the user clicks the arrow to Axelar ITS
- **THEN** the panel names rhnu1DRT9AmPmz9C78WoAiEyXFdaGvxgfk on the XRP Ledger and that Axelarscan shows the transfer arrived in F3D340FF…03D0
- **AND** offers a link that fills in an investigation of rhnu1DRT9AmPmz9C78WoAiEyXFdaGvxgfk on xrp

### Requirement: Axelar caps per web request
`chainrecon serve` SHALL reset the Axelar read cap, the Axelarscan lookup cap and the THORChain/Chainflip lookup cap at the start of every API request, as the CLI does per command.

#### Scenario: Many traces on one server
- **GIVEN** a `/api/trace` request used all 50 Axelar reads
- **WHEN** the next `/api/trace` request is made to the same server
- **THEN** it may make up to 50 Axelar reads again
