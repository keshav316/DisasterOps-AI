# Data schema

## Implemented file and API contract

The source of truth is [schema.py](../disasterops/simulator/schema.py). Generate the machine-readable contract with `python -m disasterops.simulator schema` or fetch `GET /api/v1/sim/schema`.

| Record | Fields and semantics |
| --- | --- |
| Scenario | Version exactly 1, lowercase ID, short title, integer seed, 1–1440 minute horizon and six collections. |
| Node | Unique ID and display-only x/y integers in 0–100. |
| Edge | Unique ID, distinct known from/to nodes, positive travel minutes. Edges are directional. |
| Incident | ID, known node, arrival within horizon, positive demand, urgency, required team capability and facility care level. |
| Team | ID, known node, distinct capabilities and availability. |
| Facility | ID, known node, distinct care levels and capacity in synthetic demand units. |
| Event | Unique ID, minute within the horizon and a type-specific edge/team/facility reference. Road events set closure, team events set availability, and facility events set capacity. |

IDs are unique within each collection. Unknown references and duplicate IDs have field-specific errors. CLI and HTTP reject repeated JSON properties at any nesting level with `duplicate_key` before schema validation. Maxima are 200 nodes, 1,000 edges, 200 incidents, 100 teams, 100 facilities and 500 events. Every import has a raw 256 KiB limit. The seed and contents identify fixture inputs. Validation never reserves resources or creates run records.

## Implemented Phase 1 export contract

| File | Contents |
| --- | --- |
| `scenario.json` | Normalized input under scenario schema version 1. |
| `manifest.json` | Scenario ID, SHA-256 of canonical input JSON, seed, horizon, baseline strategy/version and routing dependency version. |
| `results.json` | Summary, one served or unserved outcome per incident, and chronological timeline. |
| `results.csv` | One row per incident. Missing numeric values are blank, and route edge IDs are pipe-separated. |

An outcome identifies its incident, arrival minute, urgency and demand. Served records include team, facility, assignment/reach/completion times and routes for the successful trip. Unserved records include a reason. Baseline revision 2 adds `first_response_minute` to JSON and CSV and calculates `response_delay_minutes` from that first contact. Both values can be present on an unserved record if a team reached the incident before an interruption. Median and p90 use only served records. Timeline events retain every contact and interrupted trip.

## Phase 2 comparison and solver metadata

The optimizer exports the same four run files. Its manifest adds `optimizer_version` and `solver` (version, worker count, budget, option cap and urgency weights). The trace records `optimizer_decision` with `status`, `eligible_incidents`, `accepted_assignments`, `fallback_reason` and `validation_issues`. Optimizer revision 2 adds `dead_end_repair`, which is null or identifies the team, stranded incident and the original and replacement incident and facility. An eligible incident omitted by the last valid batch can have reason `not_selected`.

`compare` writes both run directories, `nearest-reachable/` and `ortools/`, plus `comparison.json`. The summary contains scenario ID and seed, both strategy summaries, signed OR-Tools-minus-baseline deltas, solver status counts, and counts for fallback, rejected batches and applied `dead_end_repairs`. Missing delay deltas are null. Match both manifests' scenario hashes for paired analysis.

## Phase 3 observations and agent trace

A separate UTF-8 JSON file supplies up to 256 synthetic observations within 64 KiB. Use `--observations` when running a custom scenario with assistance. The bundled Flood v1 run uses [its packaged sidecar](../disasterops/simulator/fixtures/flood-v1-observations.json). With no observations, the advisor keeps the original priorities.

```json
{
  "schema_version": 1,
  "scenario_id": "flood-v1",
  "observations": [
    {"id": "obs-01", "incident_id": "incident-03", "minute": 5, "urgency": "urgent"}
  ]
}
```

Each ID is unique within the sidecar. An observation references an existing incident and a minute from its arrival through the scenario horizon. Urgency allows `routine`, `urgent`, `critical` or `null` for an unresolved report. Unknown fields and duplicate JSON properties are rejected.

The `agent-assisted` run adds normalized `observations.json` and an `agent` manifest object with graph version, configured mode and sanitized model IDs, evidence hash, call budget and actual live attempts. Its `agent_decision` timeline entries record snapshot ID, stale or conflicting evidence, route assessments, provider outcomes, budget usage and effective priorities with cited evidence IDs. Existing incident output fields carry the original scenario urgency. `compare --include-agent` adds the third run and its deltas against `ortools`, with separate agent stage and optimizer counts. The `requested_mode` field distinguishes fixture, rules and live-provider cohorts.

## Phase 4 browser storage

IndexedDB stores two collections by browser origin. `versions` contains the validated Scenario v1 value, local version key, timestamp, import or variant source, and an optional observation sidecar. Cloning copies evidence records and updates the sidecar's `scenario_id` to the new version. Recognizable legacy Flood variants recover the bundled evidence when their incident identities match. `history` contains local key, timestamp, scenario title and seed plus either a completed run bundle with its frozen inputs or a failed run reason. Use a completed entry to replay its stored timeline or export the files for use outside this browser origin.

Before saving a variant, the editor checks inherited observation minutes against edited incident arrivals and the horizon. If a conflict exists, the user can revise the draft or save a new variant after explicitly removing the listed records. The parent sidecar is preserved.

## Phase 5 research exports

The `benchmark` command writes version 1 `experiment.json` as a completion marker. It records the cohort, selected variants and seeds, arms, canonical input hashes by case, package and solver versions, prompt and schema provenance, effective stage model counts and a reproduction command. Individual run directories reuse the scenario, result and manifest contracts above.

`metrics.csv` has one row per `(variant, seed, arm)`. It includes scenario and observation hashes, outcome counts and shares, served-only response statistics, available and assigned team minutes, applied-assignment audit findings, solver outcomes and agent evidence and fallback counts. CSV cells containing keyed counts use JSON objects. Undefined ratios and response statistics have empty cells.

`paired-differences.csv` keys comparisons by `(variant, seed, arm, reference)`. Its deltas are arm minus reference. `failure-cases.csv` and `priority-changes.csv` retain event minutes and incident IDs where applicable. The optional `timing.csv` records elapsed seconds and the measured component. [Phase 5 architecture](PHASE_5_ARCHITECTURE.md) defines the metrics and their scope.

## Hosted Neon PostgreSQL schema

Phase 6 adds the isolated `simulator` schema through `alembic-hosted.ini`. The local workbench and CLI run without PostgreSQL. The legacy `0001_phase0` migration applies to the historical SOS prototype.

| Table | Keys and relevant columns |
| --- | --- |
| `simulator.scenarios` | PK `id UUID`, unique `slug`, `created TIMESTAMPTZ`. |
| `simulator.scenario_versions` | PK `id UUID`, FK `scenario_id`, `revision`, `schema_version`, `content_hash`, `payload JSONB`, `payload_bytes`, `source`, `listed`, `created`. Revision and content hash are each unique within a scenario. |
| `simulator.comparisons` | PK `id UUID`, FK `version_id`, unique `idempotency_key UUID`, `request_hash`, `seed`, `strategies JSONB`, `status`, `started`, `finished`, `failure_code`. |
| `simulator.strategy_runs` | Composite PK `(comparison_id, strategy)` and `result JSONB` containing the existing summary, outcomes, timeline, manifest and CSV. |
| `simulator.comparison_gate` | Singleton row locked during comparison claim and finalization transactions. |

The runtime bounds storage to 128 total versions, 64 comparisons, a 2 MiB listed-version library and 2 MiB per result bundle. Claim and finalization use short transactions with an expiry lease. Saving a new version preserves existing snapshots and comparisons. Keep large experiment artifacts in local exports. Use pooled verified TLS at runtime and a separate direct migration credential. [Deployment](DEPLOYMENT.md).

### Per-account schema

Phase 7 moves the existing `scenarios`, `scenario_versions`, `comparisons` and `strategy_runs` tables into `simulator_archive`, preserving rows and their relationships. The global gate and Alembic version table stay in `simulator`. New active scenario and comparison tables start empty. The archive is accessible to the migration owner and is denied to `PUBLIC` and `sim_runtime`. The release owner reapplies the runtime grants to the new active tables.

Active `scenarios`, `scenario_versions` and `comparisons` include the opaque Neon Auth `owner_id`. Composite foreign keys enforce matching owners when linking versions and comparisons. Scenario slugs and comparison idempotency keys are unique per account. The application looks up strategy runs only via an owned comparison. Per-account caps are 16 versions and eight comparisons within the Phase 6 global limits. The bundled catalogue remains available to verified users with empty libraries.
