# API contracts

Current endpoints are mounted by [create_app](../disasterops/main.py). Request types live in [schemas.py](../disasterops/schemas.py). All paths below are relative to `/api/v1` unless specified. Authenticated calls use the `disasterops_session` cookie. Never place it in URLs or JavaScript storage.

## Common behavior

Mutations from browsers use the exact configured origin when an `Origin` header is present. The middleware rejects cross-origin or cross-site mutation requests with 403. API responses are marked `no-store`, and errors use `{"detail":"…"}` for handled cases. Missing/invalid session is 401, wrong role is 403, and protected object searches can return 404. Pydantic validation gives a redacted 422. SQLAlchemy failures are handled as 503. All paths may include a server-generated `X-Request-ID` response header.

Citizen emails are trimmed, lowercased and at most 254 characters. Staff usernames are trimmed and lowercased, 3–40 characters, with ASCII letters, numbers, underscores or hyphens. Passwords are 12–128 characters for registration and 1–128 for login. Phones use `+` and 7–15 digits without a leading zero. Coordinates are finite, latitude ±90 and longitude ±180, with optional accuracy 0–100,000 metres. UUID fields must validate as UUIDs. First-party request schemas forbid extra fields.

## Auth and public configuration

| Method and path | Actor and request | Success and side effects | Specific errors and retry behavior |
| --- | --- | --- | --- |
| POST /auth/register | Public. email, password, optional phone | 202 `{status:"check_email"}`. Stores a pending signup and emails a link. Same response for existing accounts | 429 email limit, 502 provider failure, 503 email disabled. |
| POST /auth/login | Public. Exactly one of email or username, plus password | 204, sets HttpOnly session cookie. Creates session and prunes expired rows | 401 invalid credentials. Each success issues a fresh token. |
| GET /auth/me | Any session | 200 `{username,email,role,safety_status,safety_updated_at}`; username is null for email accounts, safety fields nullable | Read only. |
| POST /auth/logout | Cookie optional, no body | 204. Deletes current token digest if present and clears cookie | Repeatable. |
| GET /config | Public | 200 `{gateway_number}`, nullable project SIM | Read only. |

Sources: [auth router](../disasterops/routers/auth.py), [auth service](../disasterops/services/auth.py).

## Citizens, incidents and assignments

`Report` contains `id, source, received_at, latitude, longitude, accuracy_meters, battery_percentage, message`. The latter five values can be null. For dispatcher or assigned responder views it additionally exposes nullable `phone`. `Assignment` contains `id, incident_id, status, confirmed_at`; status is `PENDING` or `CONFIRMED`, and timestamp is nullable. `Workflow` adds nullable `incident_id` and nullable `assignment`. List routes take `offset` ≥ 0, default 0, and return at most 50 records.

| Method and path | Actor and request | Success and side effects | Specific errors and retry behavior |
| --- | --- | --- | --- |
| PUT /citizen/safety | Citizen. status SAFE or NEEDS_HELP | 200 `{status,updated_at}`. Updates own row | Repeat refreshes timestamp. |
| POST /citizen/sos | Citizen. request_id, source BUTTON (default) or SHAKE_DEVICE, optional paired coordinates and accuracy, battery 0–100, message max 2,000 chars | 201 `{status:"acknowledged",report_id,received_at}` after commit | Repeat same UUID/payload returns same acknowledgment. 409 if payload differs. Accuracy requires a coordinate pair. |
| GET /citizen/sos | Citizen. optional offset | 200 list of own Report + Workflow | Read only. |
| GET /citizen/sos/{report_id} | Citizen owner | 200 Report + Workflow | 404 for missing or other citizen's report. |
| GET /rescue/reports | Dispatcher. optional offset | 200 list of Report with phone + Workflow + nullable location_request_id for that dispatcher | Read only. |
| POST /rescue/incidents | Dispatcher. report_id | 201 `{id,report_id}`. Opens incident | 404 report absent, 409 existing incident. |
| POST /rescue/incidents/{incident_id}/assignments | Dispatcher. responder_username | 201 Assignment, pending | 404 unknown incident or responder, 409 already assigned. |
| GET /rescue/assignments | Responder. optional offset | 200 list of own Assignment + nested Report with phone | Read only. |
| POST /rescue/assignments/{assignment_id}/confirm | Assigned responder. no body | 200 Assignment, confirmed | 404 missing or unassigned. Repeat preserves timestamp. |

Sources: [citizen](../disasterops/routers/citizen.py), [rescue](../disasterops/routers/rescue.py), [serializers and transactions](../disasterops/services/reports.py).

## AI triage

`Insight` is `{status, place, verdict, confidence, event_type, summary, suggested_priority, sources[{title,url,published,cited}], hospitals[{name,latitude,longitude,distance_km,emergency}], error, updated_at}`. Status is PENDING, DONE, FAILED or SKIPPED; verdict is LIKELY_REAL, NO_EVIDENCE, UNCERTAIN or null. `GET /rescue/reports` adds nullable `insight` to each report, and `GET /rescue/assignments` adds it inside `report`. Citizen endpoints never include it.

| Method and path | Actor and request | Success and side effects | Specific errors and retry behavior |
| --- | --- | --- | --- |
| POST /rescue/reports/{report_id}/analyse | Dispatcher | 202 `{status:"PENDING"}`. Re-runs the advisory check in the background | 404 report absent, 409 already running, 503 not configured. |

## Rescue navigation

The `/navigate` page reuses existing endpoints: `GET /rescue/assignments` (responder, assigned SOS), `GET /rescue/reports` (dispatcher) and `POST /rescue/assignments/{id}/confirm` for **On my way**. `GET /config` also returns `routing_url`, the OSRM base URL from `ROUTING_URL`. The browser calls that server's `/route/v1/driving` and `/table/v1/driving` directly; the page's Content Security Policy allows only that origin.

## Google sign-in

| Method and path | Actor and request | Success and side effects | Specific errors and retry behavior |
| --- | --- | --- | --- |
| GET /auth/google/start | Public browser | 303 to Google with state, nonce and PKCE S256. Sets a 10-minute HttpOnly SameSite=Lax flow cookie. Redirects first to `SERVER_PUBLIC_URL` if the host differs | 303 to `/#google=disabled` when not configured. |
| GET /auth/google/callback | Google redirect. code and state, or error | 303 to `/` with the session cookie. Creates a citizen account for a new Google-verified email, or signs into the citizen account with that email | 303 to `/#google=cancelled`, `failed` (bad state, nonce, issuer, audience, expiry, unverified email or token exchange) or `staff`. |

`GET /config` also returns `google_sign_in` (boolean).

## Email links and live location

`Live` is `{status}` for OFF or WAITING. For LIVE or STALE (older than 45 seconds) it adds `latitude, longitude, accuracy_meters, age_seconds`.

| Method and path | Actor and request | Success and side effects | Specific errors and retry behavior |
| --- | --- | --- | --- |
| POST /live/inspect | Link holder. token | 200 `{purpose}`, signup or share. Read only | 404 invalid, expired or used. |
| POST /live/accept | Link holder. token, share, and password for signup | 200 `{status}`, sharing or verified. Consumes link, creates a signup account, and sets a device cookie when sharing | 403 wrong password (link stays usable), 404 invalid link, 409 already verified or share link without sharing. |
| GET /live/device | Device cookie | 200 `{active}` | Read only. |
| POST /live/position | Device cookie. coordinates, optional accuracy_meters | 204. Overwrites the latest position | 410 ended, replaced or expired. |
| DELETE /live/device | Device cookie | 204. Deletes the share and clears cookie | Repeatable. |
| POST /citizen/live-link | Citizen | 202 `{status:"check_email"}` | 409 no verified email, 429, 502, 503. |
| GET /citizen/live | Citizen | 200 own Live | Read only. |
| DELETE /citizen/live | Citizen | 204. Deletes own share | Repeatable. |
| GET /rescue/live | Dispatcher, except seeded rescue123 | 200 list of `{id,email}` + Live | 403 other roles and demo login. |

Sources: [live router](../disasterops/routers/live.py), [link service](../disasterops/services/links.py), [live service](../disasterops/services/live.py).

## Gateway and consent

| Method and path | Actor and request | Success and side effects | Specific errors and retry behavior |
| --- | --- | --- | --- |
| POST /sms/gateway/webhook | Signed gateway. Raw event with id 1–128 chars, event sms:received, payload containing message 1–12,000 chars and optional sender/phoneNumber up to 32 chars | 200 `{status:"acknowledged"}` after commit or `{status:"duplicate_ignored"}` for previously recorded ID | 503 disabled, 413 over 32,768 bytes, 401 invalid/stale signature, 400 invalid signed payload. |
| POST /locate/request | Dispatcher. report_id | 201 `{request_id,status}`, status accepted_by_gateway or delivery_unconfirmed. Commits link issuance then calls gateway. | 404 report absent, 409 no eligible callback, 503 outbound disabled. Each retry can issue a new SMS. |
| POST /locate/submit | Single-use link holder. 43-character URL-safe token, latitude, longitude, optional accuracy_meters | 200 `{status:"received"}`. Stores consented location | 404 invalid, expired (30 minutes) or used token. Repeats consume no additional write. |
| GET /locate/status/{request_id} | Dispatcher who created request | 200 status PENDING, EXPIRED or LOCATED. Located adds latitude, longitude, accuracy_meters, submitted_at | 404 missing or wrong owner. |

See [SMS router](../disasterops/routers/sms.py) and [location router](../disasterops/routers/location.py). Static GET routes serve `/navigate`, `/navigate.js`, `/`, `/app.js`, `/styles.css`, `/sw.js`, `/live`, and `/share-location`. `/registration` and `/registration.html` redirect to the main form. FastAPI provides `/docs`, `/redoc` and `/openapi.json` with its default configuration.

## Planned boundaries

Design interfaces only after requirements and authorization are approved. Auth and citizen management need lifecycle, consent and recovery. SOS and incidents need versioned membership, review and resolution. Verification requires evidence append and reviewer decisions. Hospital and team/resource contracts require scoped inventory and reservations. Map contracts publish versioned snapshots and route feasibility. Allocation publishes candidate plans, missions enforce approval/acknowledgment, notifications expose delivery separately from receipt, and analytics use deidentified aggregates. See [Roadmap](ROADMAP.md) and [Data model](DATA_MODEL.md).
