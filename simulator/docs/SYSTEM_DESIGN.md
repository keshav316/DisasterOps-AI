# System design

## Implemented Phase 0

A researcher opens the default workbench or uses the offline CLI. The catalogue loads a packaged fixture by known ID. Scenario validation rejects duplicate JSON properties, applies strict schema rules, then checks duplicate IDs, graph references, node references, event targets and the time horizon. The response is a summary or field-level issues. Validating a custom scenario does not save it or change bundled fixtures. The server does not run the scenario.

## Implemented Phase 1

1. Validate the input scenario and record its hash, seed, horizon and strategy version in the manifest.
2. Advance the integer-minute clock. Finish trips due at the current minute, apply road, team and facility changes, then queue incident arrivals.
3. Reconsider pending incidents using urgency, arrival and stable IDs. Check team capability/availability, both route legs, care level, facility capacity and the horizon before reserving demand.
4. Requeue interruptions with an explicit reason and release their reservations. Keep the first team arrival for response metrics. Completed demand consumes capacity, and the team is next available at the destination.
5. Export incident outcomes and the timeline with scenario and manifest files. Repeating a scenario and seed leaves the original inputs intact and reproduces the outputs.

## Implemented Phase 2

At a planning tick, compute eligible directed route options for pending incidents. CP-SAT selects a batch subject to availability, care level, capacity and horizon. Independently check the batch and any one-way dead-end repair before reserving capacity. Reject invalid batches as a whole and record fallback to nearest reachable when a usable solver plan is unavailable. Use `compare` for paired exports with independent run state and the same seed. See [Phase 2 architecture](PHASE_2_ARCHITECTURE.md) and [Benchmark report](BENCHMARK_REPORT.md).

## Implemented Phase 3

At each eligible planning tick, the advisory graph can assess synthetic observations against the current snapshot, summarize eligible routes and recommend a bounded priority change. Validated priorities enter the existing optimizer objective. Invalid or unavailable advice leaves the baseline priorities in place. The engine still validates proposed assignments as a batch. Retain the observation input and provider trace so fixture and live runs can be analyzed separately. See [AI architecture](AI_ARCHITECTURE.md).

## Implemented Phase 4

Validate and save an immutable scenario version in the browser, configure a run and submit the chosen strategies to the local server. After execution, replay the returned timeline, inspect an incident and compare strategy outcomes. Store the frozen inputs and completed results or a failure reason in IndexedDB. Export results for work outside the browser. See [Phase 4 architecture](PHASE_4_ARCHITECTURE.md).

## Implemented Phase 5

Resolve the published variants and seeds and verify the pinned fixtures before creating a new experiment directory. For each case, run independent strategy instances with the same scenario seed and record its observations. Recheck applied assignments from the completed trace, then calculate per-run metrics and differences within each matched case. Write the manifest last so the output directory has a clear completion marker. See [Phase 5 architecture](PHASE_5_ARCHITECTURE.md).

## Phase 6 private hosting

The hosted Scenarios view saves validated versions in Neon. Starting a comparison sends an idempotency key through the Next.js server route to the internal FastAPI service over a Vercel runtime binding. A short PostgreSQL transaction locks the comparison gate, reuses an existing matching claim or reserves the single active slot. Simulation runs outside that transaction. Finalization writes the state and results atomically. After expiry, the next check marks the interrupted record failed. Results retrieves saved comparisons by ID and can reopen them in another authorized browser. [Deployment](DEPLOYMENT.md).

The workbench loads saved versions and run history independently. A transient hosted read failure gets up to two retries. If the saved result remains unavailable, the Results view keeps the server-reported run state and offers a read-only retry. A simulation starts when the user submits a run.

## Phase 7 hosted workspaces

After email verification, the user signs in and opens the workbench. Next.js checks the provider session when loading the protected page or forwarding any simulation request. The forwarded owner scopes the scenario save, comparison claim, history and export. The compare gate stays project-wide. ReportLab renders each requested PDF from the stored comparison at read time, so the report follows the same access and replay contract as CSV and JSON. [Data schema](DATA_SCHEMA.md#per-account-schema).
