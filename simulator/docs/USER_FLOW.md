# User flow

## Phase 0: inspect and validate

1. Start `python server.py` and open `http://127.0.0.1:8000`.
2. Choose **Open Flood v1** to see the synthetic fixture. Choose **View schema** for the JSON Schema or **OpenAPI contract** for the HTTP interface.
3. Copy the fixture to a new local file, edit it and run `python -m disasterops.simulator validate path/to/scenario.json`. The result is a summary or a field path and reason. The bundled file is untouched.
4. Use the CLI when running without a browser. `list` shows fixtures and `schema` prints the versioned contract.

## Phase 1: run and inspect a baseline

1. Run `python -m disasterops.simulator run --output-dir artifacts/flood-v1`.
2. Open `results.csv` for incident outcomes or `results.json` for the event timeline, interruptions and summary. Inspect `manifest.json` for reproducibility metadata.
3. Copy and vary the scenario to test another closure or resource change. Pass the file to `run` and select a new output directory. Existing runs stay intact.

## Phase 2: compare strategies

1. Run `python -m disasterops.simulator compare --output-dir artifacts/flood-v1-phase2`.
2. Open `comparison.json` for matched summaries, deltas and solver/fallback counts. The two subfolders retain the complete run artifacts.
3. Inspect `ortools/results.json` for per-tick solver and validator decisions. Use the matching manifests to verify both strategies ran on the same inputs. For an optimizer-only run use `run --strategy ortools` and a new output directory.

## Phase 3: compare with agent assistance

1. Run `python -m disasterops.simulator compare --include-agent --output-dir artifacts/flood-v1-phase3`. The bundled synthetic observations and fixture adapter work offline.
2. Open `comparison.json` for all three summaries and deltas. In `agent-assisted/results.json`, inspect evidence flags, effective planning priorities and provider stage outcomes. The agent run also exports its observation sidecar.
3. Supply `--observations` with a custom scenario to vary the evidence. Use `run --strategy agent-assisted` to run only the assisted strategy. See [provider settings](AI_ARCHITECTURE.md#provider-modes-and-fallback) for optional model experiments.

## Phase 4 research workbench

| View | Actions | Output |
| --- | --- | --- |
| Scenarios | Open a bundled fixture or import JSON. Clone and edit incident, resource and timed event conditions. Validate and save a version. | Local saved versions, field errors and scenario JSON. |
| Run | Choose one or more strategies, seed and horizon. Run locally and replay using the playhead or keyboard. Choose an incident to see its route and assignment. | Graph, timestamped events, visible pending and failure states, optional fixture observations. |
| Results | Compare metrics, open the decision trace and inspect individual outcomes. Select a history entry to revisit successes or failures. | Coverage, delay, unserved reasons, rejection counts, solver and agent modes, JSON and CSV exports. |

The workbench uses a white canvas, near-black text, blue actions and a small teal status accent. Desktop views use a sidebar and main panel. Mobile views stack the panels and contain wide results tables within named scroll areas. See [startup instructions](../README.md) and [Phase 4 architecture](PHASE_4_ARCHITECTURE.md).

- **Clone and edit** carries forward scenario observations. **Validate and save version** includes a pending new or edited timed event. Use **Add timed event** to queue it while continuing to edit the variant.
- Under **Advanced**, use saved scenario observations or select a replacement file. If a variant changes the incident window, the evidence validator checks that the original observation times still fit. Both scenario and observation imports require valid UTF-8.
- In **Results**, choose a saved history entry and the desired strategy, then select **Replay run**. The workbench loads the stored timeline. At an interruption the incident panel shows the reason and clears the previous route highlight until a later assignment.

## Phase 6 private demo

1. Open the approved Vercel project URL and sign in to an authorized Vercel account.
2. Save a scenario version and start a comparison using the existing workbench. The hosted view stores versions and comparisons in the shared project library. The model runs in fixture mode and a busy or warming backend may require a retry.
3. Open **Results** in a fresh authorized browser session to retrieve the saved comparison, replay it and export it. Use **Retry loading** if a saved result is temporarily unavailable. Start a new run when the saved comparison reports an interrupted execution. Use local mode for larger experiments and quota outages. [Deployment](DEPLOYMENT.md).

## Phase 7 hosted workflow

1. Open the homepage and read the workflow. Choose **Create an account**, then open the verification email and sign in. If sign-in says **Verify your email**, choose **Resend verification link** and enter your account email. **Forgot password?** sends a recovery link to a registered email address.
2. Open **Quick start guide** in your workbench. Select Flood v1 in **Scenarios**. Clone it to edit roads, teams or timed events. Saved versions and run history start empty for each account.
3. In **Run**, choose strategies and select **Run simulation**. In **Results**, compare coverage and response times and explore individual outcomes and replay.
4. Choose **Download comparison PDF** for the printable comparison with charts, outcome notes and interpretation. JSON and CSV remain available. Use **Sign out** on a shared device.
