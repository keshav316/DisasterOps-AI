# Architecture decision records

This index records decisions inferred from the checked-out implementation and explicitly open research choices. Status describes the decision, not deployment readiness.

| ID and status | Decision, rationale and consequence |
| --- | --- |
| ADR-001 Adopted | Modular monolith with same-origin browser. Keeps transaction and trust boundaries local. Add workers or service separation only when evidence supports it. See [architecture](ARCHITECTURE.md). |
| ADR-002 Adopted | PostgreSQL plus Alembic replaces seeded memory; start from a fresh schema and preserve old SQL as history. SQLite is a fast test substitute only. |
| ADR-003 Adopted | Argon2id with opaque revocable sessions and locally provisioned staff. Simplifies controlled demos, while recovery, MFA and organization scoping remain open. |
| ADR-004 Adopted | Separate check-in, receipt, incident and responder confirmation. Use persisted retry keys and a manual workflow. Confirmation has no real dispatch meaning. |
| ADR-005 Adopted | Authenticate SMS delivery with HMAC/freshness and deduplicate on gateway event ID. Keep sender and inferred location unverified; separate consent links from data reads. |
| ADR-013 Adopted | First executable step of ADR-006: a deterministic pipeline (Overpass, then Tavily, then one Groq call with strict JSON schema) rather than a free-roaming agent. Output is validated, citations are limited to supplied sources, and results are stored separately from reports as advice. Runs after acknowledgment so intake never waits on external services. |
| ADR-012 Adopted | Rescue navigation in the browser with Leaflet, Leaflet Routing Machine and an OSRM-compatible server set by `ROUTING_URL`. Existing assignment endpoints are reused rather than adding `/api/sos`, so responders still see only assigned SOS. Routing requests go from the browser to the routing server, which therefore receives team and SOS coordinates. Production should use a self-hosted OSRM. |
| ADR-011 Adopted | Optional Google sign-in for citizens using the OpenID Connect code flow with PKCE, state and nonce, implemented with HTTPX rather than a new dependency. The ID token is taken directly from Google's token endpoint over TLS, so its signature is not separately verified. Accounts are matched by Google-verified email, which links an existing email account. Staff accounts are excluded. |
| ADR-010 Adopted | Email-verified citizen signup through Resend and opt-in live location from a browser page. Click-only verification was rejected because it allows pre-registration capture, so links require the signup password. Only the latest position is kept, for at most 8 hours of sharing. A web page cannot track in the background; that would need a native app. |
| ADR-006 Proposed | Advisory AI with verified read tools and deterministic validation before optimization. Select model/provider only after evaluation and privacy review. |
| ADR-007 Open | Choose incident/report cardinality migration, mission cancellation and reassignment semantics, and operator scope before expanding the workflow. |
| ADR-008 Open | Choose retention windows, audit event coverage, staged hosting/database TLS and SMS identity controls before wider access. |
| ADR-009 Open | Establish objective and fairness metric, graph provenance, and hospital resource freshness/eligibility policy before committing to solver behavior. |

New decisions record context, considered options, rationale, consequences, evidence, and status. Superseded entries point to replacements. See [Guardrails](GUARDRAILS.md) and [Roadmap](ROADMAP.md).
