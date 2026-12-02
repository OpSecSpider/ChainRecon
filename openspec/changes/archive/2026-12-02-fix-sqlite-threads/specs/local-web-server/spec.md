## ADDED Requirements

### Requirement: Concurrent requests read local stores safely
The web server SHALL answer requests that run at the same time (each in its own thread) from the local stores without SQLite errors. No database connection SHALL be used by two threads; each thread SHALL read through its own connection, and the answers SHALL be the same as for the same requests made one at a time.

#### Scenario: Graph facts alongside other requests
- **WHEN** `/api/graph-facts` is requested while other requests that read the labels store run at the same time
- **THEN** every request answers as it does alone, with no HTTP 500 and no "bad parameter or other API misuse"

#### Scenario: Stores refreshed while serving
- **WHEN** a labels or phishing-domain list is written during the process, after other threads have already read it
- **THEN** each thread's next lookup reads the written data through a new connection of its own
