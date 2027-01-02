# Simulator benchmark report

## Phase 7 account and report verification

The complete pytest suite passed **121 tests** on Windows with disposable loopback PostgreSQL and both Chromium build modes. The hosted browser exercised sign-up, unverified-access denial, password recovery, sign-in, scenario save, strategy comparison, Results reload, PDF/CSV/JSON access, second-account isolation and sign-out against a loopback Neon Auth stub and the actual FastAPI simulator. The PostgreSQL rehearsal preserved the synthetic shared records across all four archive tables and denied archive access to the runtime role.

The Flood v1 sample report used seed 42 and all three fixture-workflow strategies. Each served 29 of 37 eligible demand units. P90 first response was 63 simulated minutes for nearest-reachable and 28 for OR-Tools and agent-assisted. The report rendered as three A4 pages without a model API request. Both Next.js builds, TypeScript, Ruff and dependency checks passed.

The follow-up `python -m pytest -q` run passed **122 tests** on Windows with disposable PostgreSQL and both Chromium build modes. The hosted auth stub reproduced `403 EMAIL_NOT_VERIFIED` and verified the inline prompt, resend request and generic invalid-password response. Both Next.js builds and TypeScript checks passed again.

On the [reference Vercel deployment](DEPLOYMENT.md#phase-7-account-release), a fresh test account got `403 EMAIL_NOT_VERIFIED` at sign-in and `401` from the versions API. The resend form returned `200`, and a new Gmail message arrived after submission. Its verification link returned to the app, verified sign-in returned `200`, and Chromium opened the workbench with an authorized `200` from the versions API. The closing `python -m pytest -q tests/test_hosted_workbench_browser.py` run passed all three hosted Chromium tests.

## Phase 5 and 6 release recheck

The pre-merge suite passed **118 tests** with disposable PostgreSQL, including both Chromium build modes, concurrent comparison claims, expired run recovery, transient read failures and saved comparison retry. Both Next.js profiles built and TypeScript, Ruff, compilation and dependency checks passed.

Two fresh offline benchmark runs each completed 40 cases, 160 strategy runs and 160 paired comparisons, with zero provider calls and zero assignment-audit findings. All **766 files** matched byte for byte. The local `qwen2.5:3b` arm on combined Flood, seed 42, accepted six stages and served 29 of 37 units. Replay reproduced 15 recorded decisions and made zero model calls with the configured model endpoint unreachable.

On the hosting deployment, signed-out requests were redirected to Vercel Authentication. An authorized Chromium session saved a Flood variant with a timed edit and six observations, ran all three strategies and reopened the comparison after a reload and in a new session. The selected strategy CSV contained 20 rows, the combined CSV contained 60, and the JSON exports matched the saved output. The hosted agent used fixtures and made zero live model calls. The comparison and restricted runtime privileges were confirmed in Neon.

## Vercel Services verification

Both Next.js profiles built successfully and TypeScript passed. The full local suite passed **117 tests** with three dependency deprecation warnings, including Chromium and the service topology regression. Ruff, Python compilation and dependency consistency checks passed.

A loopback smoke with separate Next.js and FastAPI processes supplied a synthetic `SIM_API_INTERNAL_URL` to the Next.js runtime. The workbench, scenario catalogue and schema returned `200`. Both frontend health paths tested returned `404`. Protected FastAPI access without the bearer token and a foreign-origin write returned `403`. Same-origin scenario validation returned `200`.

Vercel CLI 69.12.0 detected both services under `vercel dev --local`. Windows denied a symlink during builder installation (`EPERM`), so CLI-injected bindings and project routing could not be exercised. [Deployment verification](DEPLOYMENT.md#release-verification).

## Previous two-project Vercel hosting recheck

The local and hosted Next.js builds and TypeScript check passed. The full simulator suite passed **116 tests** against disposable PostgreSQL. At 390 px, a fresh Chromium context reopened a hosted comparison and downloaded the same CSV bytes. OR-Tools CP-SAT served 29 of 37 demand units on the tested Flood variant and recorded optimal batches. Fixture assistance was used.

Local access checks rejected direct API requests without the bearer token and foreign-origin browser writes. A simulated Vercel workload identity verified that the proxy attaches both server credentials, keeps them out of the response and fails closed for a missing identity or an invalid backend origin. Actual Vercel Authentication and Trusted Sources remain hosted acceptance checks. The resolved Linux x86-64 Python 3.14 dependency install occupied about 369 MB before Vercel packaging. [Deployment verification](DEPLOYMENT.md#release-verification).

## Phase 6 local hosting verification

The full suite passed **115 tests** including the local Chromium flow. The static frontend and hosted Next.js profile both built successfully. TypeScript, Ruff, Python compilation, `pip check` and Git whitespace checks passed. The full suite reported three dependency deprecation warnings.

Four hosted backend tests also passed against a disposable PostgreSQL instance. The Alembic upgrade ran twice successfully. The runtime SQL role had no schema-create or comparison-delete privilege. Backend tests covered token denial, immutable version reuse, conflicting idempotency keys, overlapping run denial, expired-run recovery, fixture-only execution and JSON/CSV exports.

In the hosted profile at 390 px, Chromium saved a Flood variant, ran all three browser strategies against PostgreSQL, reopened the comparison in a fresh context and downloaded matching CSV bytes. The local forwarding route rejected a foreign-origin write. Direct protected API requests without the bearer credential returned `403`.

The local run used disposable PostgreSQL and a hosted-profile Next.js server on loopback. Live deployment protection, hosted cold start, Neon runtime connectivity and provider usage remain separate acceptance checks. [Release verification](DEPLOYMENT.md#release-verification).

## Pre-Phase 6 recheck

The Next.js production build and TypeScript check passed. The full Python suite passed **111 tests** including Chromium, with three dependency deprecation warnings. Ruff, Python compilation, dependency consistency and Git whitespace checks passed. At 390 px, Chromium imported the combined benchmark scenario and evidence, reproduced all three supported strategies' manifests and results, downloaded matching CSV bytes and reopened the saved replay after reload. The standalone report also rendered at that width.

Two fresh offline benchmark runs each covered 40 cases and 160 strategies with zero provider calls and zero assignment-audit findings. All 766 artifacts matched byte-for-byte across the fresh runs. Compared with the pre-fix cohort, the only changed artifact was the experiment manifest, which records the current source fingerprint.

For a separate live test, the already installed `qwen2.5:3b` model was preloaded on a disposable loopback Ollama instance. On combined Flood, seed 42, all six stage calls were accepted with zero fallbacks. Observed provider latency ranged from 4.74 to 5.61 seconds per call. The run served 29 of 37 demand units and reported median and p90 first-response delays of 13 and 28 simulated minutes. The earlier version produced five timeouts on the same case. The new result covers this one model, machine and case.

With the Ollama process stopped, `replay-agent` re-executed all 15 recorded advisory ticks and reproduced the archived allocations, summary and simulation events with zero provider calls. The replay and original results CSV files matched byte-for-byte.

## Phase 5 paired research cohort

Two complete `flood-research-v1` offline runs produced 766 files each. Every relative path and file matched byte-for-byte. Each run covered four variants, ten fixed seeds per variant, 160 strategy runs and 160 paired comparisons. Execution used Python 3.14.4, OR-Tools 9.15.6755 and LangGraph 1.2.11 on Windows. The manifest records the exact inputs, source fingerprint and remaining dependency versions.

```powershell
python -m disasterops.simulator benchmark --output-dir artifacts/phase5-research/flood-v1
python -m disasterops.simulator benchmark --output-dir artifacts/phase5-research/replay
python -m disasterops.simulator benchmark --timing --output-dir artifacts/phase5-research/timed
```

Served demand at seed 42. Each scenario had 37 eligible demand units. The same served totals held across all ten published seeds for every strategy in this run.

| Variant | Nearest reachable | OR-Tools | Rules | Agent fixture |
| --- | ---: | ---: | ---: | ---: |
| Normal | 35 | 34 | 36 | 36 |
| Road closure | 33 | 36 | 36 | 36 |
| Capacity drop | 29 | 29 | 29 | 29 |
| Combined | 29 | 29 | 29 | 29 |

- Fixture and rules produced identical assignments and served demand in all 40 matched cases. Against plain OR-Tools, rules served two extra units per seed in the normal variant and the same demand in the other variants. At seed 42 in the combined variant, median and p90 first-response delays among served incidents were 14 and 63 minutes for nearest reachable, 14 and 28 for OR-Tools, and 13 and 28 for rules and fixture.
- The assignment audit found zero applied constraint violations. The solver recorded 1,900 optimal decisions and 2,160 ticks with no feasible assignments across optimized arms, with zero fallbacks. Unserved incidents across all arms included 410 capacity cases and 100 horizon cases. The trace flagged conflicting evidence 40 times and recorded 380 effective priority updates across the rules and fixture runs. These are event counts across repeated runs.
- In a separate timed run, median simulation runtime was 48.1 ms across 160 strategies, with a range of 1.7–133.9 ms. `timing.csv` recorded 4,060 solver calls, including no-feasible-assignment checks. The range was approximately 0.001–84.678 ms per call. This is local wall-clock evidence. Response metrics above use simulated minutes.
- The full suite passed 104 tests, including Chromium and five Phase 5 regressions. Ruff, Python compilation, `pip check` and Git whitespace checks passed. There were three dependency deprecation warnings.

There were zero model-provider requests. Ollama acceptance, timeout, provider timing capture and fallback were exercised with a mock. Live model quality and request latency remain unmeasured. The fixture and rules agreement verifies the evidence pipeline on one synthetic scenario family. It provides no estimate of live-model benefit or real disaster outcomes. See the [cohort and metric definitions](PHASE_5_ARCHITECTURE.md).

## Phase 4 workbench verification

The Next.js production build, TypeScript check and full Python suite passed. The suite ran 60 tests, including three browser-run API regressions and four Chromium checks. Flood v1 results in the workbench matched CLI fixture behavior. The browser checks covered scenario validation, timed event editing, directed closures in replay, decision evidence, CSV export, and history after reload. The populated results table scrolled within its own region at 320 px. Keyboard landmark and screen navigation were checked at 320 and 768 px.

### Pre-Phase 5 recheck

After fixing the seven workbench audit findings, all 65 tests passed. The Next.js production build, TypeScript check and Ruff checks passed. An unchanged Flood v1 clone retained all six synthetic observations, three priority changes and a 13-minute median response in fixture mode. Chrome and Edge at 390 px each matched all 12 scenario, manifest, result and CSV downloads against their browser run responses. Both reopened the recorded timeline after reload without a new run and showed the minute 37 interruption for Incident 08. The nine Phase 2 CLI files matched the historical baseline, and the 14 three-strategy CLI files replayed byte-for-byte.

The combined Phase 3 and Phase 4 suite passed 99 tests after applying the workbench to the base containing PR #2. The Next.js build and TypeScript check passed. All Phase 2, Phase 3 fixture, and Phase 3 rules CLI exports matched the published Phase 3 baseline byte-for-byte.

## Phase 3 PR hardening recheck

Compared the original PR head `f3bffe7` with revision 2 on the bundled Flood v1 scenario, seed 42, using Python 3.14.4. All cohorts served 15 of 20 incidents and 29 of 37 demand units.

| Strategy | Median / p90 before | Median / p90 after |
| --- | ---: | ---: |
| Nearest reachable | 14 / 63 min | 14 / 63 min |
| OR-Tools | 14 / 28 min | 14 / 28 min |
| Agent-assisted fixture | 13 / 28 min | 13 / 28 min |
| Matched rules-only policy | — | 13 / 28 min |

The fixture and rules cohorts used byte-identical observation inputs, logged six accepted stages each and made zero live calls. Rules and fixtures endorsed the same validated priorities in this case. This shows the effect of the evidence policy on this synthetic scenario. Live LLM contribution remains unmeasured.

Ran `python -m disasterops.simulator compare --include-agent` twice per offline mode in fresh directories. All 14 files replayed byte-for-byte within each cohort. All nine Phase 2 files matched both the pre-fix run and earlier Phase 2 artifacts. The only changed fixture files against the original PR are `comparison.json`, `agent-assisted/manifest.json` and `agent-assisted/results.json`. They carry the new budget metadata, agent version and snapshot fingerprints. Scenario, observation and incident CSV files retained their bytes.

The original 53 tests passed on the PR head. The hardened suite passed 87 tests, with Ruff, compileall and pip check passing locally. Provider tests used HTTP mocks.

## Phase 3 fixture comparison

Ran `python -m disasterops.simulator compare --include-agent --output-dir artifacts/flood-v1-phase3` on Flood v1, seed 42, using the bundled observation sidecar. All three runs served 15 of 20 incidents and 29 of 37 demand units. Median first-response delay was 14 minutes for nearest reachable, 14 for OR-Tools and 13 for agent-assisted fixture. P90 was 63, 28 and 28 minutes, respectively. Six advisory stages accepted fixture output and three ticks used raised planning priorities. The agent-assisted optimizer recorded zero rejected batches and fallbacks. The automated replay matched all 14 files byte-for-byte.

The active suite passed 53 tests. Provider timeout, quota, failover and request envelopes were covered using mocks. No live model measurements were taken. These results measure one fixture strategy under the supplied synthetic observations.

## Phase 1 and 2 recheck

Ran `python -m disasterops.simulator compare --output-dir artifacts/flood-v1-phase2-recheck` with baseline and optimizer revision 2. Flood v1 still serves 15 of 20 incidents and 29 of 37 demand units in both strategies. Served median response is 14 minutes for both, with p90 of 63 for nearest reachable and 28 for OR-Tools. The optimizer reported 15 optimal batches, 19 ticks with no feasible assignment, and zero fallbacks, rejected batches or repairs. The automated replay matched all nine files byte-for-byte.

The active suite passed 35 tests. The post-contact interruption reproducer records first contact at minute 2 and the successful retry at minute 3 in both modes. Duplicate properties fail on CLI and HTTP. The one-way reproducer now serves both incidents, up from one with the original optimizer. The tests also verify an alternate destination, capacity shared by the two trips and a horizon that prevents the repair.

A separate trace replay checked 575 assignment starts across 32 Flood variants and both policies. It verified directed routes, closures, capability, availability, facility reservations, horizon, first contact and served-only metrics. Eight variant pairs replayed identically. Variants use Python `Random` seeds 0–31, ±4 minute shifts of incident and event times, incident demands 1–4, initial facility capacities 0–10 and five removed directed edges for seeds 16–31. Served demand matched in 29 variants. OR-Tools served more in seeds 28 and 30, and nearest reachable served more in seed 7 (23 vs 22 units). This checks correctness and illustrates variation in coverage. The paired research cohort is a later phase.

## Measured in Phase 2

Executed `python -m disasterops.simulator compare --output-dir artifacts/flood-v1-phase2`. Both strategies used Flood v1, seed 42, the same input hash and a 120-minute horizon. The exported Phase 1 baseline files also matched the earlier Phase 1 run byte-for-byte.

| Metric | Nearest reachable | OR-Tools |
| --- | ---: | ---: |
| Incidents served / total | 15 / 20 | 15 / 20 |
| Demand served / eligible units | 29 / 37 | 29 / 37 |
| Unserved incidents due to capacity | 5 | 5 |
| Simulated response delay, median / p90 among served | 14 / 63 minutes | 14 / 28 minutes |
| Interrupted assignments | 2 | 2 |
| Engine-only wall time, median / p95 | 3.603 / 4.854 ms | 47.723 / 70.899 ms |

The optimizer logged 15 optimal batches, 19 ticks with no feasible assignment, zero rejected batches and zero fallbacks. On this scenario, it served the same demand and reduced p90 delay by 35 simulated minutes. This comparison is one synthetic scenario and seed. A broader cohort and live-agent results remain reserved for their respective phases.

The timing run used Python 3.14.4, NetworkX 3.6.1 and OR-Tools 9.15.6755 on Windows AMD64. It measured `run_simulation` after fixture load, with 5 warm-ups and 30 timed runs per strategy and nearest-rank p95. It excludes HTTP and file exports. The active test suite passed 24 cases, including paired byte-for-byte replay, a known small optimum, capacity limits, tampered paths and timeout fallback.

## Measured in Phase 1

Flood v1, schema 1, seed 42, 120-minute horizon; nearest-reachable baseline v1. One run produced the following synthetic outcomes:

| Metric | Result |
| --- | ---: |
| Incidents served / total | 15 / 20 |
| Demand served / eligible units | 29 / 37 |
| Unserved incidents | 5, all facility capacity |
| Simulated response delay, median / p90 among served | 14 / 63 minutes |
| Interrupted assignments | 2 |

Run `python -m disasterops.simulator run --output-dir artifacts/flood-v1` with a new destination. The artifacts are reproducible; the automated regression compares all four files byte-for-byte. The active suite passed 16 tests, including directed/parallel routes, event order, closures, team availability, capacity reduction, validation and existing-directory protection.

Engine-only local timing on Python 3.14.4, NetworkX 3.6.1 and Windows AMD64: **1.98 ms median, 2.56 ms p95**, measured over 100 runs after 20 warm-ups with the fixture already loaded. Timing excludes file loading, exports and HTTP. This is a single-scenario baseline; OR-Tools and live-agent comparisons are pending.

## Measured in Phase 0

Environment: Python 3.14.4, Windows AMD64. Fixture: bundled `flood-v1` schema v1, seed 42, 7,287 bytes in the measured checkout, 9 nodes, 19 edges, 20 incidents, 4 teams, 3 facilities and 7 disruption events.

The benchmark warms each operation 100 times and times 1,000 iterations with `perf_counter_ns`. Median and nearest-rank p95 are in microseconds. This is a single local input-validation run. It measures neither HTTP latency nor simulated response time.

| Operation | Median | p95 |
| --- | ---: | ---: |
| Parse and validate resident JSON, then summarize | 127.9 µs | 137.4 µs |
| Open and read local fixture, parse and validate, then summarize | 259.6 µs | 304.9 µs |
| Reject one invalid edge reference and construct field errors | 128.5 µs | 137.1 µs |

Executed verification also covered a real loopback startup with an invalid database URL. The home page and catalogue loaded, and the former auth route returned 404. The combined simulator and legacy SQLite API/Chromium suite passed 16 cases with one PostgreSQL-only concurrency check skipped. A separate legacy PostgreSQL attempt started its isolated database but could not import Alembic from the sandbox-restricted dependency directory. In that attempt all four simulator tests passed and the 13 legacy cases stopped during setup.

## Reproduce

Run this from the repository root in PowerShell:

```powershell
@'
import json
from math import ceil
from statistics import median
from time import perf_counter_ns

from pydantic import ValidationError
from disasterops.simulator.scenarios import BUNDLED_SCENARIOS, load_scenario, validation_issues
from disasterops.simulator.schema import Scenario, ScenarioSummary

path = BUNDLED_SCENARIOS["flood-v1"]
valid = path.read_bytes()
invalid = json.loads(valid)
invalid["events"][0]["edge_id"] = "missing-edge"
invalid = json.dumps(invalid).encode()

def reject_reference():
    try:
        Scenario.model_validate_json(invalid)
    except ValidationError as error:
        return validation_issues(error)
    raise AssertionError("Invalid fixture unexpectedly passed")

for label, check in (
    ("In-memory validation + summary", lambda: ScenarioSummary.from_scenario(Scenario.model_validate_json(valid))),
    ("File read + validation + summary", lambda: ScenarioSummary.from_scenario(load_scenario(path))),
    ("Invalid reference + error extraction", reject_reference),
):
    for _ in range(100):
        check()
    samples = []
    for _ in range(1000):
        start = perf_counter_ns()
        check()
        samples.append((perf_counter_ns() - start) / 1000)
    samples.sort()
    print(f"{label}: median {median(samples):.1f} us, p95 {samples[ceil(.95 * len(samples)) - 1]:.1f} us")
'@ | python -
```

## Research metric definitions from Phase 0

| Metric | Definition |
| --- | --- |
| Served demand | Served eligible demand units divided by total eligible demand units. Publish numerator and denominator and report zero eligible demand as unavailable. |
| Unserved incidents | Eligible incidents that did not receive a qualifying service outcome by the horizon, grouped by reason. |
| Response delay | First simulated team arrival minute minus incident arrival minute. Report median and p90 for served incidents with the unserved count separately. |
| Utilization | Assigned eligible team minutes divided by available simulated team minutes. |
| Feasibility | Count of rejected or invalid candidates and hard-constraint violations in accepted assignments, with solver outcomes and execution time. |
| Agent evidence | Supported references, rejected output, fallback frequency, and changes to planner inputs and resulting assignments. |

Benchmark the same versioned scenario and seed across nearest reachable, optimizer-only and agent-assisted modes. Track graph, constraint policy, software and solver versions alongside results. No simulated coverage, delay, optimizer or live model measurements have been produced in Phase 0.
