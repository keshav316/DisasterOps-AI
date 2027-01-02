"use client";

import { useEffect, useRef, useState } from "react";
import {
  ApiError,
  download,
  hosted,
  loadHostedComparison,
  readLocal,
  readUtf8Json,
  request,
  saveLocal,
} from "./local";
import {
  type HistoryEntry,
  type Issue,
  type Observations,
  type RunBundle,
  type Scenario,
  type ScenarioSummary,
  type Strategy,
  type Version,
  type View,
} from "./model";
import { ResultsView } from "./results-view";
import { AccountControls } from "./account-controls";
import { RoadGraph } from "./road-graph";
import { Replay, RunView, type RunSettings } from "./run-view";
import { Issues, ScenarioEditor, describeChange } from "./scenario-editor";

const viewDetails: Record<View, { title: string; description: string }> = {
  scenarios: {
    title: "Scenarios",
    description:
      "Choose a synthetic scenario or build a variant for your experiment.",
  },
  run: {
    title: "Run",
    description: "Configure strategies and replay the simulated response.",
  },
  results: {
    title: "Results",
    description:
      "Compare outcomes, inspect decisions and export your evidence.",
  },
};
const views: View[] = ["scenarios", "run", "results"];
const floodKey = "fixture:flood-v1";

type ScenarioChoice = Pick<Version, "key" | "scenario" | "observations"> & {
  source: "Bundled fixture" | "Imported version" | "Saved variant";
};

function inheritsFloodObservations(choice: ScenarioChoice, flood?: Scenario) {
  if (choice.key === floodKey) return true;
  // Older saved variants lacked a sidecar. Match the generated ID and the
  // immutable incident identities before restoring their bundled evidence.
  return (
    choice.observations === undefined &&
    choice.source === "Saved variant" &&
    /^flood-v1(?:-[a-f0-9]{1,8})+$/.test(choice.scenario.id) &&
    !!flood &&
    choice.scenario.incidents.length === flood.incidents.length &&
    flood.incidents.every((incident) =>
      choice.scenario.incidents.some(
        (item) =>
          item.id === incident.id &&
          item.node_id === incident.node_id &&
          item.required_capability === incident.required_capability &&
          item.care_level === incident.care_level,
      ),
    )
  );
}

function errorDetail(error: unknown) {
  return error instanceof Error
    ? error.message
    : "The operation could not be completed.";
}

export default function Workbench() {
  const [view, setView] = useState<View>("scenarios");
  const [fixtures, setFixtures] = useState<Scenario[]>([]);
  const [versions, setVersions] = useState<Version[]>([]);
  const [history, setHistory] = useState<HistoryEntry[]>([]);
  const [historyLoading, setHistoryLoading] = useState(true);
  const [key, setKey] = useState(floodKey);
  const [selectedRun, setSelectedRun] = useState("");
  const [comparisonLoadError, setComparisonLoadError] = useState<{ key: string; message: string }>();
  const [comparisonReload, reloadComparison] = useState(0);
  const [replayPick, setReplayPick] = useState<{
    key: string;
    strategy?: Strategy;
  }>();
  const [draft, setDraft] = useState<{
    scenario: Scenario;
    parent: ScenarioChoice;
  }>();
  const [loading, setLoading] = useState(true);
  const [loadCount, reload] = useState(0);
  const [catalogueError, setCatalogueError] = useState("");
  const [storageNotice, setStorageNotice] = useState("");
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [issues, setIssues] = useState<Issue[]>([]);
  const [incompatibleEvidence, setIncompatibleEvidence] = useState<
    Observations["observations"]
  >([]);
  const [busy, setBusy] = useState(false);
  const [running, setRunning] = useState(false);
  const [runError, setRunError] = useState("");
  const [runIssues, setRunIssues] = useState<Issue[]>([]);
  const heading = useRef<HTMLHeadingElement>(null);
  const importInput = useRef<HTMLInputElement>(null);
  const cloneButton = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    const update = () => {
      const candidate = window.location.hash.slice(1) as View;
      if (views.includes(candidate)) setView(candidate);
      else if (!candidate) setView("scenarios");
    };
    update();
    window.addEventListener("hashchange", update);
    return () => window.removeEventListener("hashchange", update);
  }, []);
  useEffect(() => {
    if (window.location.hash) heading.current?.focus();
  }, [view]);
  useEffect(() => {
    let active = true;
    request<ScenarioSummary[]>("/scenarios")
      .then((catalogue) =>
        Promise.all(
          catalogue.map((item) => request<Scenario>(`/scenarios/${item.id}`)),
        ),
      )
      .then((items) => {
        if (active) {
          setFixtures(items);
          setLoading(false);
        }
      })
      .catch(() => {
        if (active) {
          setCatalogueError(
            hosted
              ? "Could not load bundled scenarios from the hosted simulator."
              : "Could not load bundled scenarios from the local server.",
          );
          setLoading(false);
        }
      });
    return () => {
      active = false;
    };
  }, [loadCount]);
  useEffect(() => {
    let active = true;
    const unavailable = () => {
      if (active) setStorageNotice(hosted
        ? "Some saved scenarios or results could not load. Refresh to try again."
        : "Browser storage is unavailable. This session can still run and export simulations.");
    };
    void readLocal("versions").then((saved) => {
      if (active) setVersions((current) => [
        ...current, ...saved.filter((entry) => !current.some((item) => item.key === entry.key)),
      ]);
    }, unavailable);
    void readLocal("history").then((runs) => {
      if (active) setHistory((current) => [
        ...current, ...runs.filter((entry) => !current.some((item) => item.key === entry.key)),
      ]);
    }, unavailable)
      .finally(() => {
        if (active) setHistoryLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  const choices: ScenarioChoice[] = [
    ...fixtures.map<ScenarioChoice>((scenario) => ({
      key: `fixture:${scenario.id}`,
      scenario,
      source: "Bundled fixture",
    })),
    ...versions.map<ScenarioChoice>((item) => ({
      ...item,
      source: item.source === "import" ? "Imported version" : "Saved variant",
    })),
  ];
  const current = choices.find((item) => item.key === key) ?? choices[0];
  const scenario = current?.scenario;
  const flood = fixtures.find((item) => item.id === "flood-v1");
  const observationsFor = async (
    choice: ScenarioChoice,
    scenarioId: string,
  ) => {
    const batch =
      choice.observations ??
      (inheritsFloodObservations(choice, flood)
        ? await request<Observations>("/scenarios/flood-v1/observations")
        : null);
    return batch ? { ...batch, scenario_id: scenarioId } : null;
  };
  const selected =
    history.find((item) => item.key === selectedRun) ?? history[0];
  const pendingKey = selected?.status === "stored" || selected?.status === "running" ? selected.key : undefined;
  useEffect(() => {
    if (!hosted || view !== "results" || !pendingKey) return;
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout>;
    const load = async () => {
      try {
        const record = await loadHostedComparison(pendingKey);
        if (cancelled) return;
        setComparisonLoadError(undefined);
        if (record.status === "running") timer = setTimeout(load, 2500);
        else setHistory((entries) => entries.map((entry) => entry.key === pendingKey ? record : entry));
      } catch (problem) {
        if (!cancelled) setComparisonLoadError({ key: pendingKey, message: errorDetail(problem) });
      }
    };
    void load();
    return () => { cancelled = true; clearTimeout(timer); };
  }, [pendingKey, view, comparisonReload]);
  const replayEntry = history.find((item) => item.key === replayPick?.key);
  const replayRun =
    replayEntry?.status === "completed" ? replayEntry : undefined;
  const openResults = () => {
    if (replayRun) setSelectedRun(replayRun.key);
    window.location.hash = "results";
  };
  const choose = (next: string) => {
    setKey(next);
    setReplayPick(undefined);
    setNotice("");
    setError("");
    setIssues([]);
    setRunError("");
    setRunIssues([]);
  };

  const retainVersion = async (
    scenario: Scenario,
    source: Version["source"],
    observations: Observations | null,
  ) => {
    let version: Version = {
      key: crypto.randomUUID(),
      scenario,
      source,
      observations,
      created: new Date().toISOString(),
    };
    try {
      version = await saveLocal("versions", version);
    } catch (problem) {
      if (hosted) throw problem;
      setStorageNotice(
        "This version is available for the current session. Export its JSON to keep a copy.",
      );
    }
    setVersions((current) => [version, ...current.filter((item) => item.key !== version.key)]);
    setKey(version.key);
    setReplayPick(undefined);
  };

  const validateAndSave = async (
    raw: string,
    source: Version["source"],
    parent?: ScenarioChoice,
    dropIncompatibleEvidence = false,
  ) => {
    setBusy(true);
    setNotice("");
    setError("");
    setIssues([]);
    try {
      await request("/scenarios/validate", raw);
      const scenario = JSON.parse(raw) as Scenario;
      const evidence = parent ? await observationsFor(parent, scenario.id) : null;
      if (evidence) {
        const arrivals = new Map(scenario.incidents.map((item) => [item.id, item.arrival_minute]));
        const incompatible = evidence.observations.filter((item) => {
          const arrival = arrivals.get(item.incident_id);
          return arrival === undefined || item.minute < arrival || item.minute > scenario.horizon_minutes;
        });
        if (incompatible.length && !dropIncompatibleEvidence) {
          setIncompatibleEvidence(incompatible);
          return;
        }
        const removed = new Set(incompatible.map((item) => item.id));
        evidence.observations = evidence.observations.filter((item) => !removed.has(item.id));
      }
      await retainVersion(scenario, source, evidence);
      setDraft(undefined);
      setIncompatibleEvidence([]);
      setNotice(
        source === "import"
          ? "Scenario imported and validated."
          : "New scenario version saved.",
      );
      window.requestAnimationFrame(() => cloneButton.current?.focus());
    } catch (problem) {
      setError(errorDetail(problem));
      if (problem instanceof ApiError) setIssues(problem.issues);
    } finally {
      setBusy(false);
    }
  };

  const start = async (settings: RunSettings) => {
    if (!scenario || running) return;
    const snapshot = {
      ...scenario,
      seed: settings.seed,
      horizon_minutes: settings.horizon,
    };
    setRunning(true);
    setReplayPick(undefined);
    setRunError("");
    setRunIssues([]);
    const identity = {
      key: crypto.randomUUID(),
      title: snapshot.title,
      seed: snapshot.seed,
      created: new Date().toISOString(),
    };
    let entry: HistoryEntry;
    try {
      const useScenarioObservations =
        settings.selected.includes("agent-assisted") &&
        settings.observations === undefined &&
        settings.useScenarioObservations;
      const inherited =
        useScenarioObservations && current.key !== floodKey
          ? await observationsFor(current, snapshot.id)
          : null;
      const bundle = await request<RunBundle | { comparison_id: string }>(
        "/runs",
        JSON.stringify({
          scenario: snapshot,
          strategies: settings.selected,
          observations_json:
            settings.observations ??
            (inherited ? JSON.stringify(inherited) : undefined),
          use_fixture_observations:
            useScenarioObservations && current.key === floodKey,
        }),
        hosted ? identity.key : undefined,
      );
      entry = "runs" in bundle
        ? { ...identity, key: bundle.comparison_id ?? identity.key, status: "completed", bundle }
        : { ...identity, key: bundle.comparison_id, status: "running" };
    } catch (problem) {
      const problems = problem instanceof ApiError ? problem.issues : [];
      setRunError(errorDetail(problem));
      setRunIssues(problems);
      entry = {
        ...identity,
        status: "failed",
        error: problems.length
          ? `${problems[0].loc.join(".")}: ${problems[0].msg}`
          : errorDetail(problem),
      };
    }
    try {
      await saveLocal("history", entry);
    } catch {
      setStorageNotice(
        "This result is available for the current session. Use Results to export a copy.",
      );
    }
    if (entry.status === "completed") setReplayPick({ key: entry.key });
    setHistory((entries) => [entry, ...entries.filter((item) => item.key !== entry.key)]);
    setSelectedRun(entry.key);
    setRunning(false);
  };

  return (
    <>
      <a className="skipLink" href="#main-content">
        Skip to content
      </a>
      <header className="topbar">
        <div className="topInner">
          <a
            className="brand"
            href="#scenarios"
            aria-label="DisasterOps AI scenarios"
          >
            <span className="brandMark" aria-hidden="true">
              <i />
              <i />
              <i />
              <i />
            </span>
            <span>
              DisasterOps <span className="brandSuffix">AI</span>
            </span>
          </a>
          <nav aria-label="Workbench">
            {views.map((item) => (
              <a
                key={item}
                aria-current={view === item ? "page" : undefined}
                href={`#${item}`}
              >
                {viewDetails[item].title}
              </a>
            ))}
          </nav>
          {hosted ? <AccountControls /> : <span className="modeLabel">
            <i aria-hidden="true" />
            Local simulator
          </span>}
        </div>
      </header>
      <main className="workspace" id="main-content">
        {hosted && <details className="panel workbenchGuide">
          <summary>Quick start guide</summary>
          <ol>
            <li><a href="#scenarios">Scenarios</a> · Select Flood v1. Use Clone to create an editable variation.</li>
            <li><a href="#run">Run</a> · Keep the defaults for your first run, then select Compare strategies.</li>
            <li><a href="#results">Results</a> · Check served demand and response times. Download the comparison PDF to share.</li>
          </ol>
        </details>}
        <div className="pageHead">
          <div>
            <h1 ref={heading} tabIndex={-1}>
              {viewDetails[view].title}
            </h1>
            <p>{viewDetails[view].description}</p>
          </div>
          {view === "scenarios" && (
            <>
              <input
                type="file"
                hidden
                ref={importInput}
                accept=".json,application/json"
                onChange={async (event) => {
                  const file = event.target.files?.[0];
                  event.target.value = "";
                  if (!file) return;
                  if (file.size > 256 * 1024) {
                    setError("Scenario JSON must be 256 KiB or smaller.");
                    setNotice("");
                    setIssues([]);
                    return;
                  }
                  try {
                    await validateAndSave(await readUtf8Json(file), "import");
                  } catch (problem) {
                    setError(errorDetail(problem));
                    setNotice("");
                    setIssues([]);
                  }
                }}
              />
              <button
                className="secondary"
                disabled={busy || !!draft}
                onClick={() => importInput.current?.click()}
              >
                Import JSON
              </button>
            </>
          )}
        </div>
        {storageNotice && (
          <p className="notice" role="status">
            {storageNotice}
          </p>
        )}
        {catalogueError && (
          <div className="notice" role="alert">
            {catalogueError}{" "}
            <button
              className="quiet"
              onClick={() => {
                setLoading(true);
                setCatalogueError("");
                reload((value) => value + 1);
              }}
            >
              Retry
            </button>
          </div>
        )}
        {view === "scenarios" && (
          <>
            {notice && (
              <p className="notice good" role="status">
                {notice}
              </p>
            )}
            {error && (
              <p className="notice" role="alert">
                {error}
              </p>
            )}
            {!draft && <Issues issues={issues} />}
            <div className="split">
              <aside className="panel library" aria-labelledby="library-title">
                <div className="panelHeader">
                  <h2 id="library-title">Scenario library</h2>
                  <span className="count">{choices.length}</span>
                </div>
                {loading && (
                  <p className="muted" role="status">
                    Loading scenarios…
                  </p>
                )}
                <ul className="selectionList">
                  {choices.map((item) => (
                    <li key={item.key}>
                      <button
                        className="selection"
                        disabled={!!draft}
                        aria-pressed={current?.key === item.key}
                        onClick={() => choose(item.key)}
                      >
                        <span>
                          <strong>{item.scenario.title}</strong>
                          <small>
                            {item.source} · {item.scenario.horizon_minutes} min
                          </small>
                        </span>
                        <span aria-hidden="true">›</span>
                      </button>
                    </li>
                  ))}
                </ul>
                <a
                  className="quiet schemaLink"
                  href="/api/v1/sim/schema"
                  target="_blank"
                  rel="noreferrer"
                >
                  Scenario JSON schema <span aria-hidden="true">↗</span>
                </a>
              </aside>
              {scenario ? (
                <div className="stack">
                  <section
                    className="panel scenarioOverview"
                    aria-labelledby="scenario-title"
                  >
                    <div className="panelHeader">
                      <div>
                        <p className="scenarioSource">{current.source}</p>
                        <h2 id="scenario-title">{scenario.title}</h2>
                      </div>
                      <a
                        className="primary"
                        href="#run"
                        onClick={() => setReplayPick(undefined)}
                      >
                        Open run <span aria-hidden="true">→</span>
                      </a>
                    </div>
                    <dl className="stats">
                      <div>
                        <dt>Incidents</dt>
                        <dd>{scenario.incidents.length}</dd>
                      </div>
                      <div>
                        <dt>Teams</dt>
                        <dd>{scenario.teams.length}</dd>
                      </div>
                      <div>
                        <dt>Facilities</dt>
                        <dd>{scenario.facilities.length}</dd>
                      </div>
                      <div>
                        <dt>Horizon</dt>
                        <dd>
                          {scenario.horizon_minutes}
                          <small> min</small>
                        </dd>
                      </div>
                    </dl>
                    <div className="graphHeading">
                      <h3>Road network</h3>
                      <span>
                        {scenario.nodes.length} nodes · {scenario.edges.length}{" "}
                        directed roads
                      </span>
                    </div>
                    <RoadGraph scenario={scenario} />
                    <div className="panelActions">
                      <button
                        ref={cloneButton}
                        className="secondary"
                        disabled={!!draft || busy}
                        onClick={() => {
                          setError("");
                          setIssues([]);
                          setIncompatibleEvidence([]);
                          setNotice("");
                          setDraft({
                            parent: current,
                            scenario: {
                              ...structuredClone(scenario),
                              id: `${scenario.id.slice(0, 52)}-${crypto.randomUUID().slice(0, 8)}`,
                              title: `${scenario.title.slice(0, 91)} variant`,
                            },
                          });
                        }}
                      >
                        Clone and edit
                      </button>
                      <button
                        className="quiet"
                        onClick={() =>
                          download(`${scenario.id}.json`, scenario)
                        }
                      >
                        Export JSON
                      </button>
                    </div>
                  </section>
                  {draft ? (
                    <ScenarioEditor
                      draft={draft.scenario}
                      change={(scenario) => {
                        setDraft({ ...draft, scenario });
                        setIncompatibleEvidence([]);
                      }}
                      issues={issues}
                      incompatibleEvidence={incompatibleEvidence}
                      busy={busy}
                      save={(scenario, dropIncompatibleEvidence) =>
                        validateAndSave(
                          JSON.stringify(scenario),
                          "variant",
                          draft.parent,
                          dropIncompatibleEvidence,
                        )
                      }
                      cancel={() => {
                        setDraft(undefined);
                        setError("");
                        setIssues([]);
                        setIncompatibleEvidence([]);
                        window.requestAnimationFrame(() =>
                          cloneButton.current?.focus(),
                        );
                      }}
                    />
                  ) : (
                    <section
                      className="panel timeline"
                      aria-labelledby="events-title"
                    >
                      <div className="panelHeader">
                        <h2 id="events-title">Scenario events</h2>
                        <span className="count">{scenario.events.length}</span>
                      </div>
                      {!scenario.events.length && (
                        <p className="muted">
                          This version has no scheduled events.
                        </p>
                      )}
                      <ol>
                        {[...scenario.events]
                          .sort((a, b) => a.minute - b.minute)
                          .map((event) => (
                            <li key={event.id}>
                              <time>{event.minute} min</time>
                              <span>{describeChange(event)}</span>
                            </li>
                          ))}
                      </ol>
                    </section>
                  )}
                </div>
              ) : (
                <section className="panel emptyState">
                  <h2>
                    {loading
                      ? "Loading scenario preview"
                      : "No scenario selected"}
                  </h2>
                  <p>
                    {loading
                      ? "Fetching the local catalogue."
                      : "Import a scenario JSON file to start."}
                  </p>
                </section>
              )}
            </div>
          </>
        )}
        {view === "run" &&
          (replayRun && replayPick?.strategy ? (
            <Replay
              key={`${replayRun.key}:${replayPick.strategy}`}
              bundle={replayRun.bundle}
              initialStrategy={replayPick.strategy}
              openResults={openResults}
              newRun={() => setReplayPick(undefined)}
            />
          ) : scenario ? (
            <RunView
              key={current.key}
              scenario={scenario}
              choices={choices.map((item) => ({
                key: item.key,
                title: item.scenario.title,
              }))}
              scenarioKey={current.key}
              hasScenarioObservations={
                !!current.observations?.observations.length ||
                inheritsFloodObservations(current, flood)
              }
              choose={choose}
              start={start}
              running={running}
              error={runError}
              issues={runIssues}
              bundle={replayRun?.bundle}
              replayKey={replayRun?.key}
              openResults={openResults}
            />
          ) : (
            <section className="panel emptyState">
              <h2>Select a scenario first</h2>
              <a className="secondary" href="#scenarios">
                Go to Scenarios
              </a>
            </section>
          ))}
        {view === "results" &&
          (historyLoading ? (
            <p className="notice" role="status">
              Loading run history…
            </p>
          ) : (
            <ResultsView
              history={history}
              selected={selected}
              loadError={comparisonLoadError && comparisonLoadError.key === pendingKey ? comparisonLoadError.message : undefined}
              retryLoad={() => {
                setComparisonLoadError(undefined);
                reloadComparison((attempt) => attempt + 1);
              }}
              choose={setSelectedRun}
              replay={(key, strategy) => {
                setReplayPick({ key, strategy });
                window.location.hash = "run";
              }}
            />
          ))}
      </main>
    </>
  );
}
