# Changelog

This log uses an Unreleased section for the present working tree. It does not assign a release or deployment date to local work.

## Unreleased

- Modular FastAPI backend, PostgreSQL migrations, authenticated citizen SOS and separate safety check-ins.
- Dispatcher review, manual assignment and responder confirmation, signed SMS intake, and scoped consent links.
- Email-verified citizen signup replacing usernames, opt-in live location on citizen and dispatcher maps, migration `0002_email_live`. `POST /auth/register` now takes email and returns 202.
- Advisory AI triage of SOS reports (OpenStreetMap place and hospitals, Tavily news search, Groq verdict), shown to dispatchers with a re-run action; migration `0006_report_insights`.
- "Plan rescue trip" on the navigation map: team → SOS → best hospital by road.
- New landing page and navy, sky-blue and white theme (`tailwind.config.js`).
- Rescue navigation page `/navigate`: SOS map, live team position, OSRM routes with turn-by-turn steps, rerouting, nearest SOS and a straight-line fallback. New `ROUTING_URL` setting.
- Optional "Continue with Google" sign-up and sign-in for citizens.
- Local HTTP accepts both `localhost` and `127.0.0.1` origins on the configured port.
- Brevo email provider, preferred over Resend when `BREVO_API_KEY` and `BREVO_EMAIL_FROM` are set.
- Test fixtures repaired for the secure-cookie default and seeded accounts.
- Repository documentation, source-backed contracts, engineering and testing guidance, and canonical coding-agent instructions.

See the [original audit](AUDIT.md) for the pre-foundation snapshot and [roadmap](docs/ROADMAP.md) for planned work.
