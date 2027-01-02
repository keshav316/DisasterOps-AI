# Simulator API contracts

Implemented routes are relative to `/api/v1/sim` and available through the local [simulator app](../disasterops/simulator/api.py).

| Method and path | Behavior |
| --- | --- |
| GET /scenarios | Array of summaries. A summary includes `id`, `title`, `schema_version`, `seed`, `horizon_minutes` and six collection counts. |
| GET /scenarios/{scenario_id} | Full bundled scenario. Unknown identifiers return 404. |
| GET /scenarios/flood-v1/observations | Validated bundled synthetic sidecar. The workbench uses it to save a copy of the evidence with a Flood clone. |
| GET /schema | Generated scenario v1 JSON Schema, including event variants. |
| POST /scenarios/validate | Read-only validation of an `application/json` body. Returns a summary on success. The operation does not save scenarios. |
| POST /runs | Execute selected strategies on a validated synthetic scenario. Returns the frozen scenario, results keyed by strategy, and the effective observation sidecar when agent assistance is selected. Loopback only. |

Validation returns 415 for the wrong media type, 413 beyond 256 KiB, and 422 for malformed JSON or contract violations. A 422 body has `detail` entries with `loc` (field names and zero-based indexes), `type` and `msg`. Duplicate properties anywhere in the JSON produce `duplicate_key`. Unknown key names in those locations are reported as `<unknown>`. Unexpected fields detected during schema validation are identified at the containing object.

`POST /runs` accepts `scenario`, a nonempty list of distinct `strategies` (`nearest-reachable`, `ortools` and `agent-assisted`), optional `observations_json` as raw JSON text, and optional `use_fixture_observations` for bundled Flood v1. The sidecar options require the agent-assisted strategy. A successful response includes `summary`, `incidents`, `timeline`, `manifest` and `csv` for each selected strategy. It uses fixture agent mode. All simulation time in the results is measured in minutes.

Browser runs return 403 for non-loopback clients or a foreign origin, 413 beyond 321 KiB, 415 for a non-JSON request, 422 for invalid input, 429 when another local browser run is executing, and 504 when the run's time budget is exceeded. The server returns a complete result in the response and stores no run records. Browser history is handled in IndexedDB.

The simulator root page serves the local workbench and `/openapi.json` provides the API inventory. The workbench and API serve locally without CDN assets. See [export formats](DATA_SCHEMA.md) and [Phase 4 architecture](PHASE_4_ARCHITECTURE.md). The separate SOS API is documented in the repository root [API contracts](../../docs/API_CONTRACTS.md).

## Private hosted routes

The internal FastAPI Vercel service enforces the server-only bearer credential on all routes except `GET /healthz`. Liveness is accessible through the internal service only. The Next.js server proxy forwards catalogue, validation and hosted operations on the same `/api/v1/sim` paths through `SIM_API_INTERNAL_URL`. Browser writes require the same origin. Hosted responses use `private, no-store`.

| Hosted method | Input and result |
| --- | --- |
| `POST /scenarios` | Save a typed `scenario`, a `source` of `import` or `variant`, and optional `observations_json`. Returns a UUID `key` and immutable revision. An identical snapshot reuses its version. |
| `GET /versions` and `GET /versions/{id}` | List user-saved versions or read one snapshot and its evidence. |
| `POST /comparisons` | Start on a `version_id`, optional `seed` and distinct `strategies`. Requires a UUID `Idempotency-Key` header. Returns the comparison state and its result bundle if complete. |
| `GET /comparisons` and `GET /comparisons/{id}` | List comparison metadata or retrieve state and a completed bundle. |
| `GET /comparisons/{id}/exports/{csv,json,pdf}` | Download a completed bundle, incident CSV with a strategy column, or PDF comparison with charts, annotations and limitations. |
| `POST /runs` | Browser compatibility route. Stores the supplied scenario and evidence, executes a comparison and returns the bundle with `comparison_id`. Requires the same idempotency header. |

A repeated key with the same version, seed and strategies returns its existing comparison. `202` indicates an active run, `409` a key conflict or full storage, and `429` a busy simulator. A comparison has a 20-second simulation deadline and 45-second recovery lease. Completed and failed records survive process restart. Hosted assistance always uses fixtures. [Deployment](DEPLOYMENT.md).

After the Phase 7 cutover, `/api/auth/*` proxies email sign-up, verification, sign-in, sign-out and recovery to Neon Auth. `/workbench` requires a verified session. Browser simulator calls without a verified session get `401`. Next.js derives `X-Simulator-Owner` from the verified Neon Auth user ID and sends it internally with the bearer credential. FastAPI returns `403` for invalid service credentials or owner headers. Object lookup and idempotency are owner-scoped. Cross-account lookups receive `404`. [Security](SECURITY.md).
