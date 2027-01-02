# Requirements and acceptance

| ID | Requirement | Phase and status | Acceptance |
| --- | --- | --- | --- |
| SIM-001 | Start the simulator offline without database or model credentials. | 0 · implemented | Default `server.py` and CLI work with the bundled fixture. Legacy SMS, consent and OTP paths are absent from the simulator. |
| SIM-002 | Publish scenario schema v1 and a reproducible flood fixture. | 0 · implemented | Catalogue and schema endpoints return the expected version, seed and counts. |
| SIM-003 | Validate JSON, sizes, references, uniqueness and event horizon with field paths. | 0 · implemented | Invalid inputs fail safely and leave the fixture unchanged. |
| SIM-004 | Run deterministic events and nearest eligible reachable assignments. | 1 · implemented | Repeated Flood v1 exports match byte-for-byte. Closures, unavailable teams, capacity drops and unserved demand are explicit. |
| SIM-005 | Solve capacity-constrained allocation and independently validate output. | 2 · implemented | A known small optimum is reached, invalid batches never change state, timeout/no-feasible status is explicit and Flood v1 exports compare reproducibly. |
| SIM-006 | Use three coordinated, typed advisory stages. | 3 · implemented | Fixture and mock-provider runs verify bounded advice, shared feasibility, invalid evidence handling and traced fallback. Live providers require explicit configuration. |
| SIM-007 | Provide a clean local Scenarios, Run and Results workflow. | 4 · implemented | Chromium verifies scenario import, variant editing, comparison, replay, history, downloads and responsive keyboard navigation. |
| SIM-008 | Produce paired, reproducible research reports. | 5 · implemented | Freeze inputs, seeds, versions and cohorts. Export incident outcomes, paired metrics, decision traces, failures, limitations and a reproducible report. |
| SIM-009 | Offer optional free-tier private hosting. | 6 · implemented | The hosting deployment passed signed-out denial, authorized browser comparison, persistence, replay and downloads. The local suite exercises run contention and expired job recovery. Measure first-request latency after idle during release verification. |
| SIM-010 | Provide self-service verified email accounts and private workspaces. | 7 · verified on the reference deployment | Gmail verification and recovery passed on the reference deployment. Signed-out and unverified clients are denied, and two users have independent saved scenarios, comparison history and exports. Pre-account records are archived with runtime access removed. |
| SIM-011 | Guide new users and export a readable comparison report. | 7 · verified on the reference deployment | The homepage and workbench explain Scenarios, Run and Results. Completed hosted comparisons export a deterministic three-page PDF with metrics, charts, outcome context and limitations without a model call. |

The project scope is simulation and comparative research. Use synthetic data, prohibit real dispatch and keep simulator feasibility independent of model advice. See [Guardrails](GUARDRAILS.md).
