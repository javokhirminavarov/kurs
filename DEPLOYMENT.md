# KursXabar deployment preparation

## Current production state (3 December 2026)

The historical preparation/pilot sections below are superseded by
[DAILY_COLLECTION.md](DAILY_COLLECTION.md) and [NOTIFICATIONS.md](NOTIFICATIONS.md).
Web/API and notification worker run `bb0799f` with live delivery for explicit opt-ins,
one replica each; both retain `KURS_ALLOW_LIVE=0`. The existing shared bot credential
is referenced by the worker. No secret rotation, webhook replacement or new service.
Daily rate collection stays `0 4 * * *` UTC; weekly branches stay `0 3 * * 1`.
Those services were not redeployed by the notification release. Schema readiness
is `008_branch_refresh.sql`; this release adds no migration. The API remains the
sole migration owner. CI run 47109169834 passed all five existing jobs before rollout.
The disabled-delivery requirements below describe earlier tasks, not the authorized
notification activation. Current behavior and delivery evidence: NOTIFICATIONS.md.

## Fresh collection milestone (3 December 2026)

The project now has deployed PostgreSQL, Web, notification worker and a dedicated
collector. The earlier preparation-only sections below describe the original
rollout. [COLLECTION.md](COLLECTION.md) defines the bounded collector and
[FRESH_COLLECTION.md](FRESH_COLLECTION.md) records the current source decisions.
Only the collector received task-specific live-collection authorization; Web and
notification worker keep `KURS_ALLOW_LIVE=0`, and delivery stays `disabled` on all
services. The collector has no public domain, Telegram credentials or recurring
schedule. All application services use the same verified, pinned release.
The API remains the sole migration owner, including `007_collection_pilots.sql`.
Do not roll back to a six-migration application without addressing the exact
schema-readiness contract. No applied migration was edited.

Target: `javokhirminavarov/kurs`, branch `main`; existing Railway project **KursXabar**
(formerly hospitable-nature), ID `3f511403-8092-4394-bce6-65e1e4e43c14`.
No services are provisioned by this repository's verification workflow. Delivery
must remain `disabled`; live collection must remain `0`.

## Service settings

| Service | Repository config path | Start command | Pre-deploy command |
| --- | --- | --- | --- |
| Frontend/API | `/railway.api.json` | `python -m kurs.hosted` | `python -m kurs.cli migrate` |
| Worker | `/railway.worker.json` | `python -m kurs.worker` | None |

Both build the root `Dockerfile`. API binds `0.0.0.0:$PORT` (8000 locally), serves
connected assets at `/`, and mounts the explicitly public API at `/api`. API
healthcheck: `/api/ready`. Worker has no domain/port; inspect
`python -m kurs.worker --status` and monitor heartbeat age. Defaults are non-root
user `kurs`, `KURS_DELIVERY_MODE=disabled`, `KURS_ALLOW_LIVE=0`.

**Railway platform caveat, checked 3 December 2026:** the official
[Config as Code reference](https://docs.railway.com/config-as-code/reference) and
[IaC migration guidance](https://docs.railway.com/infrastructure-as-code) now say
new services cannot opt into legacy JSON/TOML Config as Code, with a hard cutoff
for existing services on 1 January 2027. The requested files above remain the
reviewed service command specifications; they are not proof that Railway will
consume them for this project, which has no services yet. During a separately
authorized deployment, apply these same settings through supported service
configuration or reviewed Railway IaC. Do not simply attach the repository and
assume the two files have been applied. No IaC apply, service creation or deployment
is performed here.

## First deployment and migration owner

1. Provision persistent PostgreSQL with backups. Give API and worker the same
   private `KURS_DATABASE_URL`; never point a test harness at this database.
2. Configure the API's migration pre-deploy command and start it. Require a
   successful migration and HTTP 200 at `/api/ready` before launching the worker.
3. Start the worker and confirm a fresh `running`, `disabled` heartbeat.

**Only the API pre-deploy step owns migrations.** Worker imports no migration
runner and never creates the migration table. Service startup order is not a
correctness assumption: the worker checks schema readiness before any scheduling
or claims, logs `schema_not_ready`, and retries every five seconds for up to
`KURS_SCHEMA_WAIT_SECONDS` (default 120; allowed 0–600). A missing migration table,
database outage, missing/extra migration, or checksum mismatch blocks work. Timeout
logs `schema_wait_timeout` and exits nonzero. Connection/statement timeouts bound
each check; the final check can extend the wall-clock wait by that bounded duration.
API readiness uses the same complete version/checksum comparison. No DDL or data
import occurs in either application's normal startup.

## Subsequent releases and failure recovery

Deploy matching API/worker images from the same revision. There is deliberately
no implicit cross-version schema compatibility: the migration list and checksums
must exactly match. A new migration makes old workers stop scheduling/claiming;
old API readiness also fails. For schema-changing releases, drain workers first,
run the API pre-deploy migration, verify readiness, then replace/restart workers.
Plan backward-compatible expand/contract migrations before attempting zero-downtime
mixed-version releases. Never edit an applied SQL file to hide incompatibility.

Migrations are transactional, checksummed and advisory-lock protected. If a
migration fails, keep workers stopped or let their bounded readiness gate fail.
Inspect the API pre-deploy failure, correct the migration/environment, and rerun
the **API** deployment/pre-deploy step. Verify `/api/ready` before restarting the
worker. Do not move migrations into worker startup or erase the ledger. Railway
[does not automatically retry a failed pre-deploy command](https://docs.railway.com/deployments/pre-deploy-command).
For a committed schema change, a code rollback alone may be incompatible; restore
from a reviewed backup or prepare a forward corrective migration as appropriate.

## Hosted data boundary and configuration

`kurs.hosted` always calls `create_app(exposure='public')`; `kurs.api:app` also
defaults to public. There is no request/environment switch that turns the hosted
app into a research app. Comparison, currencies/coverage and both snapshot routes
reject `research` and `synthetic`, including direct ID requests with an omitted or
public mode. Public snapshots can contain internal research observations in storage;
the hosted projection filters them using both frozen and current public approvals.
Revoked/suspended sources are hidden even when requesting an older snapshot ID.

Hosted source history, run logs, pilot reports, Swagger, ReDoc and OpenAPI are not
registered. `/sources` exposes only `id`, `bank_id`, `url`, `kind` for eligible
public sources and the CBU reference source. Snapshot policy blobs, raw payloads,
capture hashes and internal metadata are not exposed. `/branches` intentionally
returns an empty public list: there is no reviewed branch-publication workflow.
Authenticated bank options likewise omit research/synthetic source coverage.
No real source or branch approval was changed.

CBU references, readiness, Telegram authentication, protected webhook and
user-owned preferences/rules remain. Public browsing/readiness require only the
database, not a bot token. Missing bot/webhook credentials fail closed. Configure
exact HTTPS `KURS_APP_ORIGINS` and retain `KURS_COOKIE_SECURE=1`; future private
bot credentials belong only in the service secret store. Keep delivery disabled.
A freshly migrated database has no users, quotes or snapshots. Missing snapshots
return 404; empty source/branch lists and unavailable comparisons are expected.
Do not run `demo`, fixture imports or synthetic account loaders on that database.

Only after an explicit user request for local services (see AGENTS.md), bind
`python -m uvicorn kurs.local:app --host 127.0.0.1 --port 8000` or inject
`create_local_app(...)` in a local harness. The standalone frontend demo is unchanged.
Never use this local entry point as the hosted start command.

## Actual image verification

Run `python scripts/docker_smoke.py --postgres-major 18` in isolated GitHub Actions,
not on the workplace PC. PostgreSQL 17 is also covered by the matrix. Local execution
requires an explicit user request and `--allow-local-services`. The script builds the
repository Dockerfile, creates a disposable PostgreSQL database and volume, and
uses an internal Docker network with no Internet route for application containers.
It verifies installed package/SQL/assets, non-root runtime, a nondefault PORT,
503 readiness before migration and 200 afterward, asset and same-origin API
requests, hosted restrictions and ID bypasses, fail-closed authentication/webhook,
worker failure/wait/resumption, persisted heartbeat, unchanged migration ledger,
disabled delivery/live collection and state across application-container restart.
Offline synthetic rows exist only in the disposable `_test` database after the
clean startup checks. Resources are removed afterward; no production secrets are used.

`.github/workflows/verify.yml` runs backend/research/frontend regressions and this
actual Docker smoke test on `main`, `verify/railway-readiness`, or manual dispatch.
The `docker-smoke-pg18-log` and `docker-smoke-pg17-log` Actions artifacts retain runtime/build evidence. Local
Python/Node builds are not a substitute for the `docker` job succeeding. This CI
workflow has no Railway deploy step or token and cannot register a webhook.

Future launch work: separately authorized provisioning/configuration, backups and
monitoring, HTTPS and real Telegram WebView validation, and a reviewed publishing
pipeline with approved commercial sources/branches. None is silently enabled by
these fixes.
