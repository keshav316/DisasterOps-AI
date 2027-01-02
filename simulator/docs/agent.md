# Agent handover

The simulator is a **local-first multi-agent disaster simulation research project**. Start at [repository README](../../README.md#run-both-applications) and [Roadmap](ROADMAP.md). The SOS application remains at the repository root. Its device and gateway work does not gate simulation development.

## What exists

- `python server.py` runs the simulator workbench on loopback. `python -m disasterops.simulator list|validate|schema` is the offline CLI.
- `disasterops/simulator/schema.py` owns the version 1 synthetic scenario contract and cross-record validation. `fixtures/flood-v1.json` is the small benchmark fixture.
- `disasterops/simulator/api.py` serves the bundled catalogue, scenario, JSON Schema and validation endpoint under `/api/v1/sim`.
- `python -m disasterops.simulator run --output-dir artifacts/flood-v1` runs the Phase 1 baseline. `engine.py` coordinates the simulated minute clock and nearest-reachable assignment, `routing.py` handles directed open roads and `exports.py` writes four deterministic artifacts to a new directory.
- Phase 2 adds `run --strategy ortools` and `compare`. `planning.py` shares route eligibility across strategies, `optimizer.py` solves bounded CP-SAT batches and `candidate_validation.py` verifies proposals independently before use. Both runs use the same scenario hash and seed.
- Before Phase 3, the shared parser now rejects duplicate JSON properties, both strategies preserve first contact through interruptions, and `dead_end.py` can revise one assignment to avoid stranding a pending incident. See [recheck results](BENCHMARK_REPORT.md#phase-1-and-2-recheck) and the [export contract](DATA_SCHEMA.md).
- Phase 3 adds `run --strategy agent-assisted` and `compare --include-agent`. `agents.py` binds validated observations and a private call budget to each simulation. `agent_providers.py` owns opt-in live adapters and bounded response handling. Fixture is the offline default and rules mode provides a matched evidence cohort. The solver and candidate validator still control allocations. See [AI architecture](AI_ARCHITECTURE.md).
- Phase 4 adds the Next.js workbench in `frontend/`. Build it with `npm --prefix frontend run build` and serve it with `python server.py`. Browser runs use fixture-only agent assistance via `/api/v1/sim/runs`. Browser versions and history use IndexedDB. See [Phase 4 architecture](PHASE_4_ARCHITECTURE.md) and [browser tests](TESTING_STRATEGY.md#phase-4-checks).
- Phase 5 adds `benchmark --output-dir <new-directory>` for the frozen `flood-research-v1` cohort. `research.py` pairs inputs and exports, `research_audit.py` checks recorded assignments, and `research_report.py` renders the standalone report. The four default arms are offline. The optional Ollama arm is labeled by its effective provider status. See the [Phase 5 architecture](PHASE_5_ARCHITECTURE.md) and [benchmark evidence](BENCHMARK_REPORT.md#phase-5-paired-research-cohort).
- The pre-Phase 6 fixes reconcile cloned observations, save pending timed events and support timed team availability. `replay-agent` verifies stored advisory decisions against current evidence and reproduces allocations offline. Ollama uses a compact reply and its own bounded timeout. See the [technical report](BUG_AND_TECHNICAL_REPORT.md).
- Phase 6 runs on one Vercel project with services `frontend` and `app`. Project-level Vercel Authentication protects browser access. The frontend server route uses the injected `SIM_API_INTERNAL_URL` binding and FastAPI checks the internal token. Alembic revision `0001_hosted_simulator`, the restricted Neon runtime login, and the browser's save, compare, reopen and export flow were verified on the hosting deployment. [Deployment](DEPLOYMENT.md).
- Phase 7 adds managed Neon Auth email sessions, per-user hosted versions and comparisons, a landing page, a workbench guide and deterministic PDF reports. Next.js validates the verified user's ID, and FastAPI scopes storage by that ID. Revision `0002_private_workspaces` archived the Phase 6 shared content. Gmail delivery and two-account isolation passed on the reference Vercel deployment. Follow the release guide before promoting a build from this repository. [Deployment](DEPLOYMENT.md#phase-7-account-release).

## Where to find decisions

| Topic | Owner |
| --- | --- |
| Current and next phase | [Roadmap](ROADMAP.md), [Requirements](REQUIREMENTS.md) |
| Implementation and deployment boundaries | [Architecture](ARCHITECTURE.md), [Phase 1 architecture](PHASE_1_ARCHITECTURE.md), [Phase 2 architecture](PHASE_2_ARCHITECTURE.md), [System design](SYSTEM_DESIGN.md), [Deployment](DEPLOYMENT.md) |
| Interfaces and persistence | [API contracts](API_CONTRACTS.md), [Data schema](DATA_SCHEMA.md) |
| Agents and model fallback | [AI architecture](AI_ARCHITECTURE.md) |
| Screens and interaction | [User flow](USER_FLOW.md), [Product and UI specification](SIMULATOR_ROADMAP.md) |
| Safety and trust | [Guardrails](GUARDRAILS.md), [Security](SECURITY.md) |
| Evidence, findings and tradeoffs | [Benchmark report](BENCHMARK_REPORT.md), [Bug and technical report](BUG_AND_TECHNICAL_REPORT.md), [Decisions](DECISIONS.md), [Changelog](CHANGELOG.md) |

## Update checklist

- Update the roadmap, requirement status and changelog when a phase or capability changes.
- Update the schema/API and architecture owners for changes to types, migrations, environment variables, provider policy or trust boundaries. Record durable choices in [Decisions](DECISIONS.md).
- Update the user flow when screens or behaviors change. Add a reproducible test and update the bug report when fixing a defect.
- Record only executed benchmarks with the command, fixture, environment and result. Mark skipped or pending measurements explicitly.
- Keep the pre-Phase-0 [design snapshot](SIMULATOR_ROADMAP.md) and PDF as design history. The current roadmap and owning docs describe implementation status.
