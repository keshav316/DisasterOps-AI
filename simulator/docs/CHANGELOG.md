# Changelog

## Unreleased

- Added hosted self-service accounts, email verification and recovery, account-owned simulator data, a public workflow guide and comparison PDF exports. Added a migration that preserves the old shared library and comparison history in a private archive.
- Fixed hosted sign-in to show an inline verification prompt and resend link when Neon Auth returns `403 EMAIL_NOT_VERIFIED`.

- Made the local-first research simulator the default application. Archived the complete legacy SOS worktree in Git and removed its runtime, migrations and dependencies from the simulator baseline.
- Implemented Phase 0 scenario v1, offline CLI, prototype workbench, bounded HTTP validation and the bundled Flood v1 scenario.
- Implemented the Phase 1 minute clock, directed routing, nearest-reachable assignments and capacity reservation. Added interruption/replanning traces, reproducible JSON/CSV exports, and the measured Flood v1 baseline.
- Added Phase 2 bounded OR-Tools optimization, an independent feasibility validator, explicit solver fallback traces and paired CLI comparison exports. Measured both strategies on Flood v1.
- Preserved first contact through interrupted trips, rejected duplicate JSON properties in CLI and HTTP inputs, and added a validated one-way dead-end repair to the optimizer. Run manifests now identify baseline and optimizer revision 2.
- Added Phase 3 LangGraph incident, resource and coordination stages, a synthetic evidence sidecar, bounded priority overrides and three-strategy CLI exports. Fixture mode runs offline. Optional Ollama, Gemini and Grok adapters use traced deterministic fallback.
- Hardened Phase 3 evidence binding, provider credential and response handling, per-simulation budgets and advisory stage validation. Added the matched rules cohort, pinned direct dependencies and offline CI checks.
- Added the Phase 4 browser workbench with scenario versions, multi-strategy runs, road graph and timeline replay, decision trace, local history and JSON/CSV downloads.
- Fixed the seven Phase 4 audit findings. Variants preserve evidence and timed edits. The workbench reopens saved replays, displays interruptions and parallel roads correctly, and validates uploaded file encoding without blocking runs that exclude agent assistance.
- Added the Phase 5 offline paired benchmark for four frozen Flood variants and ten seeds. Exports include per-incident traces, paired metrics, failure cases, assignment audits and a standalone HTML report. Optional loopback Ollama experiments and wall-clock timings have separate evidence labels.
- Addressed the pre-Phase 6 audit. The editor validates inherited evidence and saves pending timed changes, including team availability. The research audit checks contact and completion timestamps. Ollama uses a compact bounded reply, and saved agent decisions can be replayed offline.
- Added the Phase 6 private Vercel hosting profile for Next.js and FastAPI, including an internal API credential and Neon migrations with bounded comparison storage and recovery.
- Configured one Vercel project with two services. Next.js serves browser requests and uses a runtime binding to reach internal FastAPI.
- Labeled the hosted workbench, kept the Results chart inside its panel during resize, and added bounded hosted read retries. Results can retry a saved comparison while retaining its recorded status.
- Consolidated project Markdown under `docs/`. The root README and agent instructions remain as entry points.
- Reorganized the active handover around simulator requirements, workflow, technical architecture, AI design, schema, security, evidence and phase gates.

## Historical SOS prototype

- Added the FastAPI/PostgreSQL SOS foundation, manual assignment and responder confirmation, signed SMS and consent links.
- Fixed uncertain SOS receipt recovery, accessible dialogs and narrow-screen navigation. Added API and browser regression tests.

The SOS application remains at the repository root. See the [active simulator roadmap](ROADMAP.md).
