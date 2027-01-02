# Simulator security

## Implemented controls

- `server.py` binds to loopback. The Phase 0 application lists only packaged fixtures, has no configured outbound service and performs no database writes. IDs resolve through a fixed catalogue rather than caller-supplied filesystem paths.
- HTTP validation permits JSON only and bounds raw input at 256 KiB. Typed checks reject malformed fields and missing references. Error detail retains paths and omits submitted values. The local CLI bounds files to the same size.
- Local simulation only reads validated input. Exports use fixed filenames under a new directory, including the observation sidecar for agent-assisted runs. Existing exports are preserved and generated artifacts are excluded from Git.
- The offline optimizer has model-size and solve-time bounds. The engine rejects a whole invalid batch before it reserves anything. The validator checks the current directed graph and resource state independently from CP-SAT.
- The static workbench restricts external sources in its content security policy and hashes Next.js bootstrap scripts. Scenario text renders as React text. Static assets are served locally.
- Phase 3 provider use is opt-in. Fixture and rules modes make zero network calls. Ollama uses canonical loopback addresses and hosted adapters use fixed HTTPS URLs. The HTTP client disables redirects and environment proxies. Live providers receive typed synthetic evidence and route summaries.
- Credentials must be nonempty visible ASCII values within the header length bound. Audit metadata uses configured model IDs only and suppresses IDs that contain either configured hosted credential. Expected HTTP failures are recorded as allowlisted codes. Raw provider metadata, prompts, response bodies and credentials stay out of the trace and export metadata. LangSmith tracing is disabled around graph execution.
- Live attempts use a simulation-scoped budget, deadlines and independent wire and decoded byte limits. Streaming gzip accepts a complete member with bounded output. Missing, invalid and stale advice cannot change the priority map. The solver and independent allocation validator enforce simulation constraints.
- Phase 4 accepts run requests from loopback on the same origin, checks payload size and simultaneous execution, and reports a cooperative run timeout. Browser runs force fixture mode even when the CLI environment has provider settings. Versions and results are scoped to this browser origin in IndexedDB. Use synthetic inputs in browser storage and downloads.
- The Phase 5 benchmark verifies its frozen synthetic fixtures and writes artifacts only to a new local directory. Default arms call no providers regardless of `LLM_MODE`. Explicit Ollama runs use the loopback adapter and export validated advice and allowlisted outcomes.
- Saved-agent replay reads a local archive, validates recorded decisions against the reconstructed snapshot and checks that simulation outcomes and events match before exporting. Replay calls zero providers. Ollama's compact reply can select only prevalidated IDs, and its separate request deadline has a bounded configuration range.

## Hosted trust boundary

Enable Vercel All Deployments Authentication on the project before sharing an alias. The frontend server route checks same-origin writes and forwards only allowed simulator requests through the internal service binding. Internal binding calls bypass Vercel Deployment Protection. FastAPI verifies `SIM_INTERNAL_TOKEN` in constant time on data routes. Hosted results use private no-store caching. The pooled Neon connection requires certificate and hostname verification and channel binding. Run migrations with the separate owner and grant the runtime only table and column privileges listed in the release SQL. [Deployment and verification](DEPLOYMENT.md).

### Hosted account boundary

Phase 7 uses Neon Auth for password handling, verified email, recovery and session validation. The Next.js server checks the session using the provider and accepts only a verified user ID. Client owner headers are discarded. Signed-in simulator writes require the same origin. The internal API requires both the bearer and a syntactically valid owner ID. Saved objects, exports and idempotency are scoped to that owner. Legacy shared records are in a schema denied to the runtime. Recovery requests use generic account messaging and reset pages suppress the referrer. Gmail's app password lives in Neon Auth settings. [Deployment and verification](DEPLOYMENT.md#phase-7-account-release).

For hosted checks, record route, status and a short error class. Suppress request headers, cookies and raw exception traces from automation output. If an automation credential appears in a trace, revoke that credential and verify that the deployment denies it. Verify normal browser sign-in separately. [Vercel automation access](https://vercel.com/docs/deployment-protection/automated-agent-access).

Send only synthetic, allowlisted fields to permitted providers. Keep hosted model use disabled by default. Require bounded timeouts and spend-safe settings before enabling a provider. Record effective model and fallback without secrets or raw private input.

Fixture validation is not a hosted threat assessment. [Bug and technical report](BUG_AND_TECHNICAL_REPORT.md) tracks remaining checks. The separate SOS prototype's security assessment is in the repository root [security guide](../../docs/SECURITY.md).
