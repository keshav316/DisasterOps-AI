# Simulator roadmap

This is the active implementation sequence for the local-first research simulator. See [scope, UI and stack decisions](SIMULATOR_ROADMAP.md). Keep the root SOS [roadmap](../../docs/ROADMAP.md) separate from simulator gates.

| Phase | Status | Deliverable and exit criteria |
| --- | --- | --- |
| 0. Scope and fixtures | **Implemented** | Default loopback workbench, offline CLI, version 1 scenario schema, bundled Flood v1 and path-specific validation. Verify valid fixture and invalid edge, event, duplicate ID and horizon handling. Publish metric definitions. |
| 1. Engine and baseline | **Implemented** | Deterministic event clock, directed routes, nearest eligible reachable strategy and JSON/CSV exports. Flood v1 replay, closures, interruption, resource limits and unserved reasons are covered by tests. |
| 2. Optimization | **Implemented** | Bounded OR-Tools planning, independent batch validation and explicit solver status/fallback. Verified a known small optimum and paired replay on Flood v1. |
| 3. Multi-agent | **Implemented** | Three typed LangGraph stages, fixture mode, optional Ollama and Grok/Gemini adapters, bounded evidence-backed priorities, trace and fallback. Offline and mock transport checks passed. The pre-Phase 6 recheck includes one measured local Ollama case. |
| 4. Product UI | **Implemented** | Scenarios, Run and Results with local versioning, recorded graph and timeline replay, comparison, trace and exports. Chromium and local API regression checks cover the browser workflow. |
| 5. Research package | **Implemented** | Four frozen Flood variants and ten paired seeds. Local CLI archives inputs, trace, per-case metrics, paired comparisons, failure cases and an HTML report. The default benchmark is offline. Ollama is an explicit optional cohort. |
| 6. Optional private hosting | **Implemented. Hosting deployment verified.** | One Vercel Hobby project with Next.js and internal FastAPI. Signed-out denial, authorized browser comparison, pooled Neon storage and result exports passed on the hosting deployment. The [technical report](BUG_AND_TECHNICAL_REPORT.md) tracks operational follow-ups. |
| 7. Self-service accounts and reports | **Implemented. Verified on the reference Vercel deployment.** | Hosted landing page, verified email sign-up/sign-in, password reset, empty per-account workspaces, guided simulator and three-page PDF. The production migration, Gmail delivery, two-account isolation and the save, compare and export workflow passed [reference release checks](DEPLOYMENT.md#phase-7-account-release). [Account release](DEPLOYMENT.md#phase-7-account-release). |

[Phase 1 architecture](PHASE_1_ARCHITECTURE.md) defines the clock, routing policy, run contract and acceptance cases.

The [pre-Phase 3 recheck](BENCHMARK_REPORT.md#phase-1-and-2-recheck) covers first-response timestamps, duplicate scenario JSON properties, one-way dead-end repair and paired replay.

The [pre-Phase 5 recheck](BENCHMARK_REPORT.md#pre-phase-5-recheck) verifies all seven Phase 4 audit fixes, including matched observation evidence and replay from browser history.

The [Phase 5 architecture](PHASE_5_ARCHITECTURE.md) documents the published cohort, reproduction command, metrics and artifact contracts. The [Phase 6 deployment guide](DEPLOYMENT.md) documents the free-tier setup and release checks.

The [pre-Phase 6 recheck](BENCHMARK_REPORT.md#pre-phase-6-recheck) verifies variant evidence, timed events, the assignment audit, local Ollama and offline replay of saved decisions.
