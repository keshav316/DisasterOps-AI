# Simulator testing strategy

## Phase 0 checks

From `simulator/`:

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest -q tests/test_simulator.py
python -m disasterops.simulator validate
python -m disasterops.simulator schema
python -m ruff check disasterops/simulator tests/test_simulator.py server.py
```

The simulator tests exercise default startup with deliberately invalid database configuration, fixture discovery, the generated schema, strict type handling, bad references, duplicate IDs, horizon bounds, malformed and oversized inputs, redaction, CLI errors and absence of legacy routes. Duplicate JSON property regressions cover root and nested keys, escaped key spellings, redacted unknown keys and rejection before export. The Phase 0 Chromium smoke check confirmed keyboard navigation, no horizontal overflow at 320 px and local-only resources. Start `python server.py` for a loopback smoke check. Results and measured input validation costs belong in the [Benchmark report](BENCHMARK_REPORT.md).

Run `python -m pytest -q` to exercise the complete simulator suite. The separate SOS regressions live in the repository root `tests/` directory.

## Phase 1 checks

```powershell
python -m pytest -q tests/test_simulation_engine.py
python -m disasterops.simulator run --output-dir artifacts/flood-v1
```

The engine suite exercises both graph directions, parallel edges, priority, known route times, zero-minute trips, horizon completion, interruption and capacity release. It verifies that first contact survives a retry or an eventual unserved outcome and that served-only statistics still exclude unserved outcomes. It verifies that Flood v1 exports reproduce byte-for-byte and that invalid scenarios and existing output directories are handled safely.

## Phase 2 checks

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest -q tests/test_simulation_engine.py
python -m disasterops.simulator compare --output-dir artifacts/flood-v1-phase2
```

Check that a known small case reaches its optimum, reservations stay within aggregate capacity, corrupted or conflicting batches are rejected, and a forced solver timeout uses the recorded fallback. One-way regression cases exercise visit reordering, an alternate facility, shared facility capacity and insufficient time for both trips. Compare both Flood v1 runs and replay all artifacts byte-for-byte. Keep one-scenario timing evidence separate from the research cohort. [Benchmark report](BENCHMARK_REPORT.md)

## Phase 3 checks

```powershell
python -m pytest -q tests/test_agents.py
python -m disasterops.simulator run --strategy agent-assisted --output-dir artifacts/flood-v1-agent-assisted
python -m disasterops.simulator compare --include-agent --output-dir artifacts/flood-v1-phase3
```

Verify there are three results directories and that the comparison and all 13 run files replay byte-for-byte in fixture mode. The tests check that a bounded priority changes an allocation while safety constraints still apply, absent or conflicting evidence cannot raise priorities, and stale snapshots, invented IDs, malformed JSON, quota, timeout and missing configuration fall back. Wire tests use mocked HTTP responses. Keep live smoke measurements separate and use an explicitly authorized provider.

`tests/test_agent_hardening.py` covers direct evidence validation, malformed credentials, secret-bearing metadata, independent concurrent budgets, cross-stage replies and bounded gzip. Run paired `LLM_MODE=fixture` and `LLM_MODE=rules` comparisons with the same observations and fresh output directories. The read-only GitHub Actions workflow runs pytest, Ruff, compileall and pip check on Python 3.11 and 3.14 with hosted providers disabled.

## Phase 4 checks

```powershell
$env:NEXT_TELEMETRY_DISABLED = '1'
npm --prefix frontend ci
npm --prefix frontend run build
npm --prefix frontend run typecheck
python -m pip install -r requirements-dev.txt
python -m playwright install chromium
python -m pytest -q
```

`tests/test_browser_runs.py` checks the local API, duplicate properties, bounds, foreign origins, deterministic results and fixture-only behavior. `tests/test_workbench_browser.py` starts a disposable loopback server and drives the built UI with Chromium. It covers import errors, timed road and capacity variants, comparison, closure replay, evidence trace, CSV download, persistence across reload, failed runs and keyboard navigation at 320 and 768 px. Build the frontend before running the Chromium tests. The workbench has no external asset requests in the tested flow.

The pre-Phase 5 regressions check new and legacy Flood variants with inherited evidence, saving an open timed event edit, disabling assistance after an invalid upload, strict UTF-8 imports, reopening a saved replay without a run request, clearing interrupted routes and rendering parallel closed and open paths separately.

The workbench CI job builds and type-checks the static frontend and runs the local run API and browser suites with Chromium. See the [Simulator CI workflow](../.github/workflows/simulator-ci.yml).

## Phase 5 checks

`tests/test_research_benchmark.py` covers the frozen cohort and common inputs, byte-identical CLI reproduction, no provider requests in default mode, export collision handling, invalid selection handling, trace route auditing and an opt-in Ollama arm with mocked provider latency and fallback.

Pre-Phase 6 regressions cover incompatible inherited evidence with explicit removal, timed team availability through save and run, impossible completion timestamps, missing scheduled events, mismatched summary totals, compact Ollama responses, and offline replay that rejects a mismatched decision. To verify live behavior, pre-load an already installed loopback model, run one timed `--include-ollama` case, inspect actual accepted stages and fallbacks, then use `replay-agent` on the archived Ollama run with the service stopped.

Run the full offline cohort in two new directories. Compare the relative filenames and bytes of all artifacts. Check the completion manifest for 40 matched cases, 160 strategy runs, 160 paired comparisons and zero live calls. Run a separate directory with `--timing` for elapsed metrics. Reuse the same Python and package versions for reproducibility checks.

## Phase 6 checks

`tests/test_hosted.py` covers direct credential denial, version immutability, idempotency conflicts, overlapping comparisons, expired-job recovery, result exports and fixture-only execution. The default suite uses a temporary SQLite database. Set `SIM_TEST_POSTGRES_URL` to a disposable PostgreSQL server bound to `127.0.0.1` to exercise the Alembic migrations and the PostgreSQL transaction path. The tests create fresh databases on that server.

Build the hosted frontend using `npm --prefix frontend run build:hosted`. The configuration regression test checks that only Next.js is publicly routed and its binding targets the internal FastAPI service. Use `vercel dev --local` for Vercel routing and binding injection. The DB-free smoke checks the workbench, catalogue, same-origin validation and denial of cross-origin writes. `/healthz` should return a frontend `404`.

The local hosted-mode smoke test uses a disposable PostgreSQL server and the FastAPI application with a restricted SQL role. It checks the proxy, OR-Tools execution, fresh-browser reload, saved replay and CSV parity. Run the [deployed acceptance checks](DEPLOYMENT.md#release-verification) after provisioning the Vercel project.

After the hosted build, run `python -m pytest -q tests/test_hosted_workbench_browser.py`. This Chromium check serves the hosted Next.js bundle on loopback with simulated API responses. It checks partial storage availability, two attempts to retry temporary errors, and a manual Results retry that preserves the original comparison and sends only reads. The static workbench suite also checks chart containment immediately after resize while the canvas still has its former rendered width.

## Phase 7 checks

After building both frontend modes, run the suite with a disposable loopback PostgreSQL server. The archive test starts at revision `0001_hosted_simulator` with synthetic records in all four content tables, upgrades to head, and verifies archive preservation, empty active tables and runtime grants. The hosted Chromium account flow exercises the SDK against a loopback auth stub and uses the actual FastAPI simulator for save, run, reopen and exports. The two-account flow checks anonymous and unverified denial, attempts to override the owner header, object isolation and post-sign-out denial. A protected preview still needs real email-link delivery and provider-session checks. [Release instructions](DEPLOYMENT.md#phase-7-account-release).
