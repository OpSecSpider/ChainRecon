# local-web-server Specification

## Purpose

`chainrecon serve` runs the web UI and its JSON API on the user's own machine. Any web page open in the same browser can send requests to it, so the server must serve its own page and refuse to work for other sites, while chain data shown in the page stays inert.

## Requirements

### Requirement: Loopback by default
`chainrecon serve` SHALL bind to 127.0.0.1 on port 8000 unless `--host` or `--port` say otherwise, and SHALL print the URL it serves together with the path of the `index.html` file in use.

#### Scenario: Starting the server without options
- **WHEN** the user runs `chainrecon serve`
- **THEN** the server listens on 127.0.0.1:8000 only
- **AND** the terminal shows `http://127.0.0.1:8000` and the served `index.html` path, size and modification time

#### Scenario: Running from an installed copy
- **WHEN** the served package is not the editable source tree
- **THEN** the terminal warns that edits to `src/` will not appear and shows the reinstall command

### Requirement: Loopback host names only
When bound to a loopback address (127.0.0.1, localhost or ::1), the server SHALL answer only requests whose Host header names 127.0.0.1, localhost or ::1, with any port. Any other Host SHALL receive HTTP 403 with a JSON `error`, for every path including `/`.

#### Scenario: DNS rebinding attempt
- **WHEN** a request arrives with `Host: evil.example:8000`
- **THEN** the response is 403 with `{"error": "unknown host"}`

#### Scenario: Normal local access
- **WHEN** the user opens `http://localhost:8000/` or `http://[::1]:8000/`
- **THEN** the page is served with status 200

### Requirement: API refuses other sites
Requests to `/api/*` SHALL receive HTTP 403 with a JSON `error` when `Sec-Fetch-Site` is `cross-site` or `same-site`, or when an `Origin` header is present and names a different host and port than the request's Host. Requests without these headers (curl, scripts) and requests from the server's own page SHALL be served.

#### Scenario: Another site calls the API
- **WHEN** a page on another site fetches `/api/trace?...` and the browser sends `Sec-Fetch-Site: cross-site`
- **THEN** the response is 403 with `{"error": "requests from other sites are refused"}`
- **AND** no blockchain or price API is contacted

#### Scenario: Foreign Origin without fetch metadata
- **WHEN** a request to `/api/assets` carries `Origin: https://evil.example`
- **THEN** the response is 403

#### Scenario: The UI's own requests
- **WHEN** the page served by the server fetches `/api/assets` with `Sec-Fetch-Site: same-origin`
- **THEN** the response is 200 with the asset list

### Requirement: Links fill in, they do not start
Opening the page with query parameters (`address`, `chain`, `asset`, `direction`, `depth`, `tab`) SHALL fill in the form and show a status asking the user to press Investigate. No trace, profile or other address lookup SHALL start until the user presses Investigate or Enter. After Investigate is pressed, the tab named by `tab` SHALL open.

#### Scenario: Following a shared link
- **WHEN** the user opens `/?address=bc1q…&chain=btc&tab=victims`
- **THEN** the address field holds the address and the chain is btc
- **AND** the status reads "address filled in from the link — press Investigate to start"
- **AND** no request is made to `/api/trace`, `/api/profile` or `/api/victims`

#### Scenario: Starting the linked investigation
- **WHEN** the user then presses Investigate
- **THEN** the trace starts and the "Who sent funds here" tab opens

### Requirement: JSON errors
Every error from the server SHALL be JSON with an `error` field, never an HTML error page, so the page can show it.

#### Scenario: Unexpected failure
- **WHEN** an endpoint raises an unexpected exception
- **THEN** the response carries a JSON body with `error` and status 500

### Requirement: Addresses checked before upstream calls
Endpoints that take an address SHALL check it against the chain's format before contacting any upstream API. They SHALL answer 400 with a message naming the expected format, except `/api/funder` and `/api/offramp`, which answer 200 with an empty result (`{"hops": []}`, `{"offramp": null}`) so the side panel stays usable. A 64-character hexadecimal string SHALL be reported as a transaction ID, not an address.

#### Scenario: Wrong address for the chain
- **WHEN** `/api/assess?address=nonsense&chain=btc` is requested
- **THEN** the response is 400 with an `error` explaining the expected Bitcoin address format

#### Scenario: Transaction ID pasted as an address
- **WHEN** the address is 64 hexadecimal characters
- **THEN** the response is 400 and the `error` says it looks like a transaction ID

#### Scenario: Side-panel lookups with a bad address
- **WHEN** `/api/funder?address=nonsense&chain=eth` is requested
- **THEN** the response is 200 with `{"hops": []}` and no upstream API is contacted

#### Scenario: Upstream refusal
- **WHEN** an upstream API refuses the request (for example a missing Etherscan key)
- **THEN** the response is 400 with that reason in `error`

### Requirement: No external page resources
The page SHALL load no script, style or font from another host. The graph library SHALL be served by the server itself at `/vis-network.min.js`.

#### Scenario: Opening the page without internet access
- **WHEN** the page is opened while the machine is offline
- **THEN** the page and the graph library load completely; only API calls that need upstream data fail, with an error message

### Requirement: No caching
Every response SHALL carry `Cache-Control: no-store`, so a browser never shows an outdated page or result after an upgrade.

#### Scenario: Reloading after an upgrade
- **WHEN** `/` is requested
- **THEN** the response carries `Cache-Control` containing `no-store`

### Requirement: Chain data is inert in the page
Every value shown in the page that comes from the API SHALL be HTML-escaped before insertion, and every link built from API data SHALL be used only when it starts with `http://` or `https://`; otherwise the link SHALL point to `#`.

#### Scenario: Token symbol containing markup
- **WHEN** a traced token's symbol is `<img src=x onerror=alert(1)>`
- **THEN** the symbol is displayed as literal text and no script runs

#### Scenario: Non-HTTP link from the API
- **WHEN** an explorer URL in an API answer is `javascript:alert(1)`
- **THEN** the rendered link's `href` is `#`

### Requirement: Downloads
The case file (`/api/report`), the evidence pack (`/api/evidence-pack`, HTML or PDF, `en` or `ru`) and graph exports (`/api/trace?format=gexf|graphml|csv`) SHALL be served with `Content-Disposition: attachment` and a file name that contains the chain and the start of the address. An unknown export format SHALL be answered with 400.

#### Scenario: Exporting the graph for Gephi
- **WHEN** `/api/trace?address=0x…&chain=eth&format=gexf` is requested
- **THEN** the response is an attachment named `chainrecon_eth_<first 12 chars>_out.gexf` with media type `application/gexf+xml`

#### Scenario: Unknown export format
- **WHEN** `format=xlsx` is requested and the trace itself succeeds
- **THEN** the response is 400 with `error` "unknown format 'xlsx'"
- **AND** the format is checked only after the trace is built, so the upstream requests have already been made

### Requirement: Concurrent requests read local stores safely
The web server SHALL answer requests that run at the same time (each in its own thread) from the local stores without SQLite errors. No database connection SHALL be used by two threads; each thread SHALL read through its own connection, and the answers SHALL be the same as for the same requests made one at a time.

#### Scenario: Graph facts alongside other requests
- **WHEN** `/api/graph-facts` is requested while other requests that read the labels store run at the same time
- **THEN** every request answers as it does alone, with no HTTP 500 and no "bad parameter or other API misuse"

#### Scenario: Stores refreshed while serving
- **WHEN** a labels or phishing-domain list is written during the process, after other threads have already read it
- **THEN** each thread's next lookup reads the written data through a new connection of its own
