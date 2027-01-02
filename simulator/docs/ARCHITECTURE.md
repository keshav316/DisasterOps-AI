# Architecture

## Implemented Phase 0

```mermaid
flowchart LR
    CLI[Offline CLI] --> Schema[Scenario v1 validator]
    Web[Loopback workbench and API] --> Schema
    Fixture[Bundled synthetic JSON] --> Schema
    Schema --> Evidence[Summary or field-level issues]
```

[server.py](../server.py) boots the FastAPI simulator independently of the legacy backend. The CLI and API share Pydantic contracts and the bundled file loader. The API serves a static workbench and read-only catalogue, along with a non-persisting validation operation. Unknown IDs return 404. Imports do not trigger database connections, outbound HTTP or agent calls.

## Implemented Phase 1

The `run` CLI validates a scenario and calls the [domain engine](../disasterops/simulator/engine.py). The engine owns the minute clock, resource state and nearest-reachable policy. [Routing](../disasterops/simulator/routing.py) caches shortest paths for a snapshot of open directed edges. [Exports](../disasterops/simulator/exports.py) writes scenario, manifest, results JSON and incident CSV into a new directory.

See [Phase 1 architecture](PHASE_1_ARCHITECTURE.md) for the engine design and export interface.

## Implemented Phase 2

The simulator uses [shared planning rules](../disasterops/simulator/planning.py) and a bounded [OR-Tools solver](../disasterops/simulator/optimizer.py). The engine [independently validates](../disasterops/simulator/candidate_validation.py) the solver batch and any [one-way dead-end repair](../disasterops/simulator/dead_end.py) before applying it. The CLI runs both strategies on a shared scenario with independent state and emits a paired comparison. See [Phase 2 architecture](PHASE_2_ARCHITECTURE.md).

## Implemented Phase 3

The CLI can run an [advisory graph](AI_ARCHITECTURE.md) between route eligibility and CP-SAT. It reads a synthetic observation sidecar and a frozen view of eligible options. Its validated output can adjust the solver's priority weights. Execution and independent feasibility validation remain in the engine.

## Implemented Phase 4

FastAPI serves a static Next.js export and a loopback-only simulation endpoint. The workbench handles scenario versions, replay, side-by-side results and downloads. It stores selected scenario versions and run history in the browser. See [Phase 4 architecture](PHASE_4_ARCHITECTURE.md).

## Implemented Phase 5

The [local benchmark runner](PHASE_5_ARCHITECTURE.md) uses the simulator engine and its existing run exports. It archives a frozen Flood cohort, rebuilds assignment state from the event trace for an independent audit, calculates paired metrics and writes an HTML report. Batch artifacts stay on the workstation. Default arms use offline rules and fixtures. The same bounded loopback provider adapter handles explicit Ollama experiments.

## Phase 6 private hosting

One Vercel Hobby project builds `frontend` and `app` as separate services. All browser requests route through Next.js under project-level Vercel Authentication. The same-origin Next.js server route forwards allowed simulator operations over a runtime binding to the internal FastAPI function. FastAPI verifies the internal token before serving data or running fixture strategies. Neon stores versions and comparisons over pooled verified TLS. The migration owner uses a separate direct connection. Hosted reads retry transient failures within a fixed budget. Local builds serve the static workbench with IndexedDB. [Deployment](DEPLOYMENT.md).

The core optimizer and validation services must run without the agent graph. Keep benchmark batches local and separate from interactive work. See [Data schema](DATA_SCHEMA.md), [AI architecture](AI_ARCHITECTURE.md) and [System design](SYSTEM_DESIGN.md).

## Phase 7 hosted accounts

Next.js serves the landing page and proxies approved email-auth actions through the Neon Auth SDK. For workbench pages and simulator requests it checks the provider session with cookie-cache bypass and requires verified email. The proxy creates the internal bearer and owner headers from server credentials and the verified user ID. The FastAPI service constructs an owner-scoped store. Postgres relationships bind scenario versions and comparisons to their owners. The three-page PDF is rendered from the authorized completed bundle by ReportLab. [Account release](DEPLOYMENT.md#phase-7-account-release).
