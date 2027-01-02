"use client";

import { useEffect, useRef, useState } from "react";
import {
  BarController,
  BarElement,
  CategoryScale,
  Chart,
  LinearScale,
} from "chart.js";
import { download, hosted } from "./local";
import {
  minuteLabel,
  prettyId,
  strategies,
  strategyLabels,
  words,
  type HistoryEntry,
  type RunBundle,
  type Strategy,
  type StrategyRun,
  type TraceEvent,
} from "./model";

Chart.register(BarController, BarElement, CategoryScale, LinearScale);

function CoverageChart({ bundle }: { bundle: RunBundle }) {
  const canvas = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    if (!canvas.current) return;
    const keys = strategies.filter((key) => bundle.runs[key]);
    const chart = new Chart(canvas.current, {
      type: "bar",
      data: {
        labels: keys.map((key) => strategyLabels[key]),
        datasets: [
          {
            data: keys.map((key) => {
              const summary = bundle.runs[key]!.summary;
              return summary.eligible_demand
                ? (100 * summary.served_demand) / summary.eligible_demand
                : null;
            }),
            backgroundColor: keys.map((key) =>
              key === "agent-assisted"
                ? "#0f766e"
                : key === "ortools"
                  ? "#2563eb"
                  : "#526071",
            ),
            borderRadius: 3,
            barThickness: 16,
          },
        ],
      },
      options: {
        indexAxis: "y",
        responsive: true,
        maintainAspectRatio: false,
        animation: false,
        scales: {
          x: {
            min: 0,
            max: 100,
            grid: { color: "#e5e7eb" },
            ticks: { stepSize: 25, callback: (value) => `${value}%` },
          },
          y: { grid: { display: false } },
        },
      },
    });
    return () => chart.destroy();
  }, [bundle]);
  return (
    <div className="chart">
      <canvas
        ref={canvas}
        role="img"
        aria-label="Percentage of eligible demand served by strategy. Exact values are in the comparison table."
      />
    </div>
  );
}

function checks(run: StrategyRun) {
  const optimizer = run.timeline.filter(
    (event) => event.type === "optimizer_decision",
  );
  return {
    statuses: [
      ...new Set(
        optimizer.map((event) => event.details.status).filter(Boolean),
      ),
    ],
    rejected: optimizer.filter(
      (event) => event.details.validation_issues?.length,
    ).length,
    violations: optimizer.reduce(
      (count, event) => count + (event.details.validation_issues?.length ?? 0),
      0,
    ),
    fallbacks: optimizer.filter((event) => event.details.fallback_reason)
      .length,
    agentFallbacks: run.timeline
      .flatMap((event) => event.details.attempts ?? [])
      .filter((attempt) => attempt.status === "fallback").length,
  };
}

function readableTime(value: string) {
  return new Date(value).toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function ResultsView({
  history,
  selected,
  loadError,
  retryLoad,
  choose,
  replay,
}: {
  history: HistoryEntry[];
  selected?: HistoryEntry;
  loadError?: string;
  retryLoad: () => void;
  choose: (key: string) => void;
  replay: (key: string, strategy: Strategy) => void;
}) {
  if (!history.length || !selected)
    return (
      <section className="panel emptyState">
        <h2>No runs yet</h2>
        <p>
          Run a scenario to compare strategies and inspect individual outcomes.
        </p>
        <a href="#run" className="primary">
          Go to Run <span aria-hidden="true">→</span>
        </a>
      </section>
    );
  return (
    <div className="split">
      <aside className="panel history" aria-labelledby="history-title">
        <div className="panelHeader">
          <h2 id="history-title">Run history</h2>
          <span className="count">{history.length}</span>
        </div>
        <ul className="selectionList">
          {history.map((entry) => (
            <li key={entry.key}>
              <button
                className="selection"
                aria-pressed={selected.key === entry.key}
                onClick={() => choose(entry.key)}
              >
                <span>
                  <strong>{entry.title}</strong>
                  <small>
                    {readableTime(entry.created)} · Seed {entry.seed}
                  </small>
                </span>
                <small
                  className={entry.status === "completed" ? "good" : "muted"}
                >
                  {entry.status === "completed" || entry.status === "stored" ? "Complete"
                    : entry.status === "running" ? "Running" : "Failed"}
                </small>
              </button>
            </li>
          ))}
        </ul>
      </aside>
      {selected.status === "failed" ? (
        <section className="panel emptyState">
          <h2>Simulation failed</h2>
          <p role="status">{selected.error}</p>
          <a href="#run" className="secondary">
            Back to Run
          </a>
        </section>
      ) : selected.status === "completed" ? (
        <Completed
          key={selected.key}
          bundle={selected.bundle}
          comparisonId={selected.key}
          replay={(strategy) => replay(selected.key, strategy)}
        />
      ) : loadError ? (
        <section className="panel emptyState">
          <h2>Could not load saved comparison</h2>
          <p role="status">{loadError}</p>
          <button className="secondary" onClick={retryLoad}>Retry loading</button>
        </section>
      ) : (
        <section className="panel emptyState" role="status">
          <h2>{selected.status === "running" ? "Comparison in progress" : "Loading saved comparison"}</h2>
          <p>The hosted backend may take a moment to respond.</p>
        </section>
      )}
    </div>
  );
}

function Completed({
  bundle,
  comparisonId,
  replay,
}: {
  bundle: RunBundle;
  comparisonId: string;
  replay: (strategy: Strategy) => void;
}) {
  const available = strategies.filter((key) => !!bundle.runs[key]);
  const [strategy, setStrategy] = useState<Strategy>(available.at(-1)!);
  const [incident, setIncident] = useState("");
  const [traceFilter, setTraceFilter] = useState("all");
  const run = bundle.runs[strategy]!;
  const metrics = checks(run);
  const attempts = run.timeline.flatMap(
    (event) => event.details.attempts ?? [],
  );
  const models = [
    ...new Set(
      attempts
        .filter((attempt) => attempt.status === "accepted")
        .map(
          (attempt) =>
            `${attempt.provider}${attempt.model ? ` / ${attempt.model}` : ""}`,
        ),
    ),
  ];
  const stem = `${bundle.scenario.id}-${strategy}`;
  const traces = run.timeline.filter((event) => {
    if (
      ![
        "optimizer_decision",
        "agent_decision",
        "assignment_interrupted",
        "incident_unserved",
      ].includes(event.type)
    )
      return false;
    if (traceFilter === "agent") return event.type === "agent_decision";
    if (traceFilter === "optimizer") return event.type === "optimizer_decision";
    if (traceFilter === "issues")
      return (
        event.type === "assignment_interrupted" ||
        event.type === "incident_unserved" ||
        !!event.details.fallback_reason ||
        !!event.details.validation_issues?.length ||
        event.details.attempts?.some((item) => item.status === "fallback")
      );
    return true;
  });
  return (
    <div className="stack">
      <section className="panel" aria-labelledby="comparison-title">
        <div className="panelHeader">
          <div>
            <h2 id="comparison-title">
              {available.length > 1
                ? "Strategy comparison"
                : "Strategy summary"}
            </h2>
            <p className="muted">
              {bundle.scenario.title} · seed {bundle.scenario.seed} ·{" "}
              {bundle.scenario.horizon_minutes} min
            </p>
          </div>
          <span className="tag good">Complete</span>
        </div>
        <CoverageChart bundle={bundle} />
        <div
          className="tableScroll"
          tabIndex={0}
          role="region"
          aria-label="Strategy comparison table"
        >
          <table>
            <thead>
              <tr>
                <th scope="col">Strategy</th>
                <th scope="col">Served demand</th>
                <th scope="col">Unserved</th>
                <th scope="col">Median response</th>
                <th scope="col">P90 response</th>
                <th scope="col">Candidate violations</th>
              </tr>
            </thead>
            <tbody>
              {available.map((key) => {
                const item = bundle.runs[key]!;
                return (
                  <tr key={key}>
                    <th scope="row">{strategyLabels[key]}</th>
                    <td>
                      {item.summary.served_demand} /{" "}
                      {item.summary.eligible_demand}
                    </td>
                    <td>{item.summary.unserved_incidents}</td>
                    <td>{minuteLabel(item.summary.median_response_minutes)}</td>
                    <td>{minuteLabel(item.summary.p90_response_minutes)}</td>
                    <td>
                      {key === "nearest-reachable"
                        ? "—"
                        : checks(item).violations}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>
      <section className="panel" aria-labelledby="details-title">
        <div className="panelHeader">
          <div>
            <h2 id="details-title">Run details</h2>
            <p className="muted">Assignments and decisions by strategy</p>
          </div>
          <label>
            Result strategy
            <select
              value={strategy}
              onChange={(event) => {
                setStrategy(event.target.value as Strategy);
                setIncident("");
                setTraceFilter("all");
              }}
            >
              {available.map((key) => (
                <option value={key} key={key}>
                  {strategyLabels[key]}
                </option>
              ))}
            </select>
          </label>
        </div>
        <p className="replayAction">
          <button className="secondary" onClick={() => replay(strategy)}>
            Replay run
          </button>
        </p>
        <dl className="metricStrip">
          <div>
            <dt>Solver status</dt>
            <dd>
              {metrics.statuses.length
                ? metrics.statuses.map((status) => words(status!)).join(", ")
                : "Baseline"}
            </dd>
          </div>
          <div>
            <dt>Rejected batches</dt>
            <dd>{strategy === "nearest-reachable" ? "—" : metrics.rejected}</dd>
          </div>
          <div>
            <dt>Solver fallback</dt>
            <dd>{metrics.fallbacks}</dd>
          </div>
          <div>
            <dt>Effective agent mode</dt>
            <dd>
              {run.manifest.agent
                ? models.join(", ") || "Deterministic rules"
                : "—"}
            </dd>
          </div>
          {run.manifest.agent && (
            <div>
              <dt>Agent fallback</dt>
              <dd>{metrics.agentFallbacks}</dd>
            </div>
          )}
        </dl>
        <label className="filter">
          Incident
          <select
            value={incident}
            onChange={(event) => setIncident(event.target.value)}
          >
            <option value="">All incidents</option>
            {run.incidents.map((item) => (
              <option key={item.incident_id} value={item.incident_id}>
                {prettyId(item.incident_id)}
              </option>
            ))}
          </select>
        </label>
        <div
          className="tableScroll"
          role="region"
          tabIndex={0}
          aria-label="Incident outcomes table"
        >
          <table>
            <thead>
              <tr>
                <th scope="col">Incident</th>
                <th scope="col">Outcome</th>
                <th scope="col">Team</th>
                <th scope="col">Facility</th>
                <th scope="col">Response delay</th>
              </tr>
            </thead>
            <tbody>
              {run.incidents
                .filter((item) => !incident || incident === item.incident_id)
                .map((item) => (
                  <tr key={item.incident_id}>
                    <th scope="row">{prettyId(item.incident_id)}</th>
                    <td>
                      {item.status === "served"
                        ? "Served"
                        : `Unserved · ${words(item.reason ?? "unknown")}`}
                    </td>
                    <td>{item.team_id ? prettyId(item.team_id) : "—"}</td>
                    <td>
                      {item.facility_id ? prettyId(item.facility_id) : "—"}
                    </td>
                    <td>{minuteLabel(item.response_delay_minutes)}</td>
                  </tr>
                ))}
            </tbody>
          </table>
        </div>
        <div className="downloads" aria-label="Run exports">
          {hosted && <a className="primary" href={`/api/v1/sim/comparisons/${encodeURIComponent(comparisonId)}/exports/pdf`}>Download comparison PDF</a>}
          <button
            className="secondary"
            onClick={() =>
              download(`${bundle.scenario.id}-scenario.json`, bundle.scenario)
            }
          >
            Scenario JSON
          </button>
          <button
            className="secondary"
            onClick={() => download(`${stem}-manifest.json`, run.manifest)}
          >
            Manifest JSON
          </button>
          <button
            className="secondary"
            onClick={() =>
              download(`${stem}-results.json`, {
                summary: run.summary,
                incidents: run.incidents,
                timeline: run.timeline,
              })
            }
          >
            Results JSON
          </button>
          <button
            className="secondary"
            onClick={() => download(`${stem}-results.csv`, run.csv, "text/csv")}
          >
            Results CSV
          </button>
          {run.manifest.agent && bundle.observations && (
            <button
              className="secondary"
              onClick={() =>
                download(
                  `${bundle.scenario.id}-observations.json`,
                  bundle.observations,
                )
              }
            >
              Observations JSON
            </button>
          )}
        </div>
      </section>
      <section className="panel" aria-labelledby="trace-title">
        <div className="panelHeader">
          <div>
            <h2 id="trace-title">Decision trace</h2>
            <p className="muted">Evidence, solver outcomes and fallback</p>
          </div>
          <label>
            Filter trace
            <select
              value={traceFilter}
              onChange={(event) => setTraceFilter(event.target.value)}
            >
              <option value="all">All decisions</option>
              <option value="agent">Agent advice</option>
              <option value="optimizer">Optimizer</option>
              <option value="issues">Failures and fallback</option>
            </select>
          </label>
        </div>
        <div
          className="traceList"
          tabIndex={0}
          role="region"
          aria-label="Decision events"
        >
          {!traces.length && (
            <p className="muted">No matching decisions for this strategy.</p>
          )}
          {traces.map((event, index) => (
            <Decision key={`${event.minute}-${index}`} event={event} />
          ))}
        </div>
      </section>
    </div>
  );
}

function Decision({ event }: { event: TraceEvent }) {
  const details = event.details;
  const title =
    event.type === "agent_decision"
      ? "Agent advice"
      : event.type === "optimizer_decision"
        ? "Optimizer"
        : prettyId(details.incident_id ?? "Incident");
  const summary =
    event.type === "agent_decision"
      ? `${details.effective_priorities?.length ?? 0} priority changes`
      : words(details.status ?? event.type);
  return (
    <details>
      <summary>
        <time>{event.minute} min</time>
        <strong>{title}</strong>
        <span>{summary}</span>
      </summary>
      <div className="traceBody">
        {details.reason && <p>Reason · {words(details.reason)}</p>}
        {details.fallback_reason && (
          <p>Optimizer fallback · {words(details.fallback_reason)}</p>
        )}
        {details.dead_end_repair && (
          <p>
            One-way repair ·{" "}
            {prettyId(details.dead_end_repair.protected_incident_id)}
          </p>
        )}
        {details.validation_issues?.map((item, index) => (
          <p key={index}>
            Rejected · {words(item.code)} · {prettyId(item.incident_id)}
          </p>
        ))}
        {details.attempts?.map((item, index) => (
          <p key={index}>
            {words(item.stage)} · {item.provider}
            {item.model ? ` / ${item.model}` : ""} · {words(item.status)}
          </p>
        ))}
        {details.effective_priorities?.map((item) => (
          <p key={item.incident_id}>
            {prettyId(item.incident_id)} → {item.urgency} · Evidence{" "}
            {item.evidence_ids.join(", ")}
          </p>
        ))}
        {Object.entries(details.evidence_flags ?? {}).map(([id, flag]) => (
          <p key={id}>
            {prettyId(id)} · {words(flag)}
          </p>
        ))}
        {!!details.stale_evidence_ids?.length && (
          <p>Stale evidence · {details.stale_evidence_ids.join(", ")}</p>
        )}
        {event.type === "optimizer_decision" &&
          !details.fallback_reason &&
          !details.validation_issues?.length &&
          !details.dead_end_repair && (
            <p>Solver status · {words(details.status ?? "recorded")}</p>
          )}
      </div>
    </details>
  );
}
