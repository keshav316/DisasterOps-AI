# Simulator deployment and operations

## Current local entry points

```powershell
python -m pip install -r requirements.txt
python -m disasterops.simulator validate
python server.py
```

Use the loopback URL printed by the server. The file-based Phase 0 runtime does not require a configured database, cloud account or provider key.

## Phase 6 private demo

Use one Vercel Hobby project with Services (Beta) and one Neon Free project for private personal research. The project routes browser traffic to the Next.js workbench. Its server routes call the internal FastAPI service. Enable **All Deployments → Vercel Authentication** before sharing any project URL. This covers production, previews, aliases and generated URLs. Keep reviewer access limited to approved accounts. [Vercel Services](https://vercel.com/docs/services) · [Deployment Protection](https://vercel.com/docs/deployment-protection) · [Hobby plan](https://vercel.com/docs/plans/hobby).

### Provision and migrate Neon

1. Create a separate simulator database on Neon Free. Use a migration owner for schema changes. From an authorized admin connection, create `sim_runtime` with `LOGIN` and an initial temporary password. Rotate it immediately through Neon and use only the rotated password for the application. This SQL-created role receives the explicit privileges granted below. Grant it database `CONNECT` if your project restricts it. [Neon role management](https://neon.com/docs/manage/roles).
2. Copy a **direct** connection string for the migration owner into the release shell as `MIGRATION_DATABASE_URL`. Keep it in that shell or the release secret manager. From `simulator/`, install `requirements-hosted.txt` and apply the hosted migrations.

   ```powershell
   python -m pip install -r requirements-hosted.txt
   python -m alembic -c alembic-hosted.ini upgrade head
   ```

3. Run [grant_runtime.sql](../hosted_migrations/grant_runtime.sql) as the migration owner. Only the deployed runtime receives the **pooled** `sim_runtime` connection string. The driver uses certificate and hostname verification, required channel binding and Neon's transaction pooler. The migration connection uses the direct endpoint. [Neon plans](https://neon.com/docs/introduction/plans) · [Neon pooling](https://neon.com/docs/connect/connection-pooling).

### Configure the Vercel project

If a separate simulator project is configured later, select `simulator/` as its project root and use the Services configuration in [vercel.json](../vercel.json). The `frontend` service owns `/` and browser-facing `/api/v1/sim/*` routes within that simulator project. The internal `app` service loads `app:app` with the Python version in `.python-version`.

| Variable | Configuration |
| --- | --- |
| `DATABASE_URL` | Add the pooled Neon connection for `sim_runtime` as a server-side project variable. FastAPI reads it at startup. |
| `SIM_INTERNAL_TOKEN` | Add a generated secret as a server-side project variable. Generate it with `python -c "import secrets; print(secrets.token_urlsafe(32))"`. |
| `SSL_CERT_FILE` | The verified Vercel deployment uses `/etc/pki/tls/certs/ca-bundle.crt` so libpq can find the runtime trust bundle. Keep certificate and hostname verification enabled. |
| `SIM_API_INTERNAL_URL` | Vercel injects this from the `frontend` service's `app` binding at runtime. Leave it unset in project settings. |

Scope project secrets to the intended deployment environments and keep them out of chat, Git and `NEXT_PUBLIC_*` variables. Remove any `SIM_API_URL` setting left over from the two-project configuration. The binding resolves at function runtime. The proxy allows only simulator routes, checks browser write origins and forwards the server bearer credential to FastAPI. FastAPI checks that credential on its data routes because internal calls bypass Vercel Deployment Protection. Hosted runs use fixture agents. [Vercel service bindings](https://vercel.com/docs/services/bindings).

Use a Vercel function region near the chosen Neon branch and run larger benchmarks locally. The hosted comparison deadline is 20 seconds and each result bundle is capped at 2 MiB. Verify that the deployed Python bundle fits the standard 500 MB uncompressed limit. Keep the Vercel project on Hobby and the database on Neon Free. [Function limits](https://vercel.com/docs/functions/limitations) · [Vercel Hobby limits](https://vercel.com/docs/plans/hobby) · [Neon plans](https://neon.com/docs/introduction/plans).

### Run the services locally

From `simulator/`, set `SIM_INTERNAL_TOKEN` to a disposable random token and `DATABASE_URL` to a synthetic pooled Neon URL for the DB-free smoke test. Use the catalogue, schema and validation endpoints with that URL since they require no database connection. Run Vercel CLI in local mode to start both services and inject the binding without linking an account. [Vercel local development](https://vercel.com/docs/services#local-development).

```powershell
npm --prefix frontend ci
vercel dev --local --listen 127.0.0.1:3000
```

### Release verification

1. Check each preview, production alias and generated URL from a signed-out browser. This passive smoke command verifies anonymous denial without credentials. Run it against your own approved demo URLs after provisioning.

   ```powershell
   python scripts/check_private_hosting.py --vercel-url https://PROJECT.vercel.app
   ```

2. Repeat `--vercel-url` for generated deployment URLs and aliases. Then sign in as an approved reviewer. Check that `/healthz` returns the frontend's `404` and `/api/v1/sim/scenarios` loads. Save a synthetic variant, run all three strategies, reload in a fresh authorized browser and download a replay CSV. Check that the optimizer manifest identifies OR-Tools CP-SAT and that the agent manifest says `fixture`. Sign out and recheck the saved URL and browser-facing API.
3. After an idle interval, time the first authorized read and then a second read of the same saved comparison. A hosted read retries transient failures up to twice. If loading still fails, use **Retry loading** in Results. A comparison interrupted during execution is marked failed after its lease on the next check or start. An explicit new run uses a new idempotency key. Exercise contention and interruptions against disposable PostgreSQL.
4. Verify the provider dashboards show only the intended free projects and review their usage. The runtime caps stored versions and comparisons to keep the demo bounded. Keep JSON/CSV copies and use the local runner for experiments and outages.

The [benchmark report](BENCHMARK_REPORT.md) records local PostgreSQL and deployed browser verification. Validate normal sign-in with an approved reviewer account. For automated browser checks, capture HTTP status and paths without cookie values, authorization headers or raw client exception traces. SOS deployment guidance is in the repository root [deployment guide](../../docs/DEPLOYMENT.md).

## Phase 7 account release

Keep Vercel Deployment Protection on while testing the replacement. Use an isolated Neon branch for the preview and point its preview database and auth variables at that branch. Apply the migration below first on that branch. All local simulator workflows still run with the standard static build.

Phase 7 is live on the [reference simulator deployment](https://disaster-ops-ai.vercel.app/) from `aryxn-builds/DisasterOps-AI`. This repository uses `simulator/` as the Vercel project root. Its [vercel.json](../vercel.json) pauses automatic builds from `main`. Before releasing this repository to its own environment, complete the Neon setup and migration below. Stage the resulting production-target deployment, verify it on the protected deployment URL and then promote it to the production domain. [Vercel deployment promotion](https://vercel.com/docs/deployments/promoting-a-deployment).

The reference cutover applied `0002_private_workspaces` and verified that the runtime role cannot access the archived shared data. Production browser checks covered Gmail verification and password reset, scenario save, comparison, Results and PDF, CSV and JSON exports. Two verified accounts could open their own scenarios, comparisons and exports and received `404` for the other account's data. The production landing and account pages are public, the workbench requires a verified account, and Vercel Authentication protects preview and generated deployment URLs.

The sign-in follow-up verified the unverified-account prompt and the resend form on the reference deployment. A newly delivered Gmail link verified the test account, which then signed in and loaded the workbench. [Verification evidence](BENCHMARK_REPORT.md#phase-7-account-and-report-verification).

### Set up Neon Auth and Gmail SMTP

1. In Neon Console, enable Neon Auth on the release branch. Enable email and password sign-up, require email verification, send verification on sign-up and enable **Revoke sessions on password reset**. Add the exact application origin to Trusted Domains. Configure the exact preview origin separately and leave localhost access off for the production branch. [Neon Auth production checklist](https://neon.com/docs/auth/production-checklist) · [Neon Auth settings](https://neon.com/docs/reference/neon-ts).
2. Use a dedicated Gmail account with 2-Step Verification and create a Google app password. In Neon Auth email settings, use custom SMTP with `smtp.gmail.com`, port `465` with implicit TLS, the full Gmail address as the SMTP username and sender, and the Google app password. Google account policies can limit app-password availability. [Gmail SMTP settings](https://support.google.com/a/answer/176600) · [Google app passwords](https://support.google.com/accounts/answer/185833).
3. In Vercel, add `NEON_AUTH_BASE_URL` with the Neon Auth URL for that environment and `NEON_AUTH_COOKIE_SECRET` with a unique random value of at least 32 characters. Generate with `python -c "import secrets; print(secrets.token_urlsafe(32))"`. Add them as server-side variables and redeploy the preview. Verify email sign-up, verification, sign-in, resend, recovery and sign-out with test accounts. [Neon Auth Next.js SDK setup](https://neon.com/docs/auth/quick-start/nextjs-api-only).

### Migrate and verify

1. Schedule the cutover with hosted writes paused and take a recoverable snapshot or branch of the existing database. Run the hosted Alembic upgrade with the direct migration owner and [grant_runtime.sql](../hosted_migrations/grant_runtime.sql). Verify Alembic head `0002_private_workspaces`, legacy counts in `simulator_archive`, account tables starting empty and archive denial for `sim_runtime`. For rollback, use the corresponding pre-release application and a separate restored database branch.
2. Deploy the matching application build. Verify the landing page, sign-up, sign-in and password reset. Sign in as account A and save a synthetic Flood v1 variant, run a comparison, reopen it and download PDF, CSV and JSON. In a separate session, verify account B starts empty and gets `404` when using A's object and export links. Confirm the browser API rejects anonymous and unverified requests.
3. Once the protected preview passes, adjust protection for the production domain so users can reach the landing and account pages without a Vercel invitation. Keep preview protections where supported by the project configuration. From a signed-out browser confirm the homepage and auth pages load, `/workbench` redirects to sign-in, `/api/v1/sim/scenarios` returns `401` and the internal service has no public rewrite. [Vercel Deployment Protection](https://vercel.com/docs/deployment-protection).
