# Bot messaging and durable notifications

> Workplace policy (3 December 2026): local service instructions and statements
> about running servers below are historical, not current startup instructions.
> Follow [AGENTS.md](AGENTS.md) and [README.md](README.md#workplace-development-workflow).
> Local PostgreSQL, containers, API/frontend servers and workers require an explicit
> request. Integration tests belong in isolated GitHub Actions; runtime/data remain
> on Railway. Never load test fixtures into production or leave background processes.


Implemented locally on 2 December 2026. Default delivery is **disabled**. No Telegram messages, webhook registration, Railway resources, deployments, source approvals or Odat changes were made. The worker does not collect source data: it consumes the latest published snapshot from the existing ingestion/publishing pipeline.

## Boundaries and onboarding

Four independent facts govern delivery: verified Mini App identity; saved daily/conditional consent; server-observed bot reachability; and an enabled, healthy transport worker. Login and `/start` never enable preferences. Authenticated preferences still default off.

`POST /telegram/webhook` (hosted: `/api/telegram/webhook`) validates `X-Telegram-Bot-Api-Secret-Token` with constant-time comparison. Missing configuration fails closed. Bodies are limited to 64 KiB; update IDs are durably deduplicated in the same transaction as destination changes. Store only ID, outcome and time, not raw messages, usernames or authentication payloads. Retain update receipts; do not prune them without a replay policy.

Accepted private evidence: `/start` (including deep-link parameters), `message.write_access_allowed`, and `my_chat_member` member/kicked/left changes. Only a positive private chat ID equal to the non-bot sender ID can bind a destination. No client destination-setting endpoint exists. Groups/channels, forwarded identity hints, callbacks and unrelated messages are ignored. Destinations may precede login; the later signed Telegram ID joins to the destination. Capability updates use Telegram event time then update ID, so older updates cannot undo newer blocks; update IDs alone are not a clock. A new server-observed start/access/unblock can restore capability after a delivery failure. No welcome replies are sent.

When `KURS_TELEGRAM_BOT_USERNAME` is configured, the UI offers `https://t.me/<username>?start=notifications`. The user presses Start and returns to check status. We support the server-side write-access service message but do not trust a client callback or login permission hint as proof. No `requestWriteAccess` prompt is required for the implemented start-bot flow.

`/auth/me` and login return delivery `status`, `messaging_permission`, `mode` and an optional bot entry URL. Status is setup-required, blocked/unreachable, preferences-saved/not-activated, or available. Available requires live mode, a configured Mini App link and a recent running live-worker heartbeat. Availability does not imply user opt-in or guarantee successful delivery. Refresh/focus revalidates status. The emerald/navy panels, controls, demo entry and mode boundaries remain intact.

Official behavior checked: [Telegram webhook secrets and update types](https://core.telegram.org/bots/api#setwebhook), [private bot membership updates](https://core.telegram.org/bots/api#update), [write access](https://core.telegram.org/bots/webapps#initializing-mini-apps), and [bot deep links](https://core.telegram.org/bots/features#deep-linking). Future registration should request `message` and `my_chat_member` updates and use a separately generated secret. Nothing registers a webhook automatically.

## Exact threshold semantics

- `Sotaman` compares bank buying rates; `Sotib olaman` compares selling rates. `gte` and `lte` include equality. All comparisons use Decimal/NUMERIC, never binary floats. Any-bank means at least one eligible matching bank; a selected-bank rule filters only that bank.
- The worker calls the same `calculate` eligibility policy as the app, using one published snapshot per scheduling transaction. Stale, missing, invalid, future-retrieved/effective, research-only and unapproved data cannot match. A replaced/revoked policy also invalidates notification use of an older snapshot. Production workers consume public snapshots only.
- A new rule or explicit paused→resumed rule is armed. Its first eligible evaluation may trigger while already matching. An event records exact matched quote, source, bank, observation ID/time, snapshot ID, policy version and rule version.
- After a match, the rule latches. Repeated matching observations do not notify again. A recurring rule re-arms only after fresh nonmatching observations cover every remembered contributing source and every currently distribution-eligible source in scope. Those observations must be newer than the retained matching evidence. Missing/stale/incomplete evidence is unknown, not false. Losing a matching source alone therefore cannot re-arm it. This conservative policy may delay re-arming when a covered source lacks the currency.
- Only a confirmed transport acknowledgment completes a one-time rule. Pending or uncertain events block new events for that version; terminal failures also block one-time rules until an explicit resume or trigger edit. Recurring failed events require a later complete false→true transition. There is no automatic retry of uncertainty and no manual retry endpoint in this milestone.
- Trigger edits (currency, direction, bank, operator, numeric target, recurring behavior) increment `evaluation_version`, clear the latch and cancel obsolete unsent jobs. Pause cancels unsent jobs; resume creates a version. Equivalent decimal formatting and unchanged saves do not retrigger. Deletion retains event history while canceling unsent work. Version changes are implemented by database triggers, including for administrative writes.
- Conditional master disable preserves rules, cancels unsent threshold jobs and requires a baseline. Evaluation while disabled never enqueues a threshold. Re-enable takes the first known current state as a baseline: an already-matching rule waits for a fresh complete false→true transition. Explicit resume/edit can deliberately arm it. Daily consent is unaffected. Historical crossings are never replayed.
- Default cooldown is 900 seconds between event creations. A rapid new crossing is recorded immediately, with outbox availability delayed until cooldown ends. Evidence is rechecked before sending; if it becomes obsolete or expires first, the durable event is canceled. No old crossing is replayed after cooldown. Tune cooldown and maximum age together for the intended product policy.
- A threshold expires at the earlier of quote expiry or 600 seconds after event creation. A replaced quote cancels its pending event even if the replacement still matches; preserving a latch avoids presenting an old event as a new crossing. An expired **dry-run-only** one-time preview re-arms without completion, but needs an observation newer than its retained evidence before replacement. This prevents dry-run from consuming a one-time alert or recycling the same old quote. Global disabled mode preserves latches and never delivers a historical backlog on activation; current unexpired pending events remain eligible for rechecking.

## Daily summaries

Daily and conditional preferences remain independent in all four combinations. Digests use selected currencies (up to eight), local `HH:MM`, and an IANA timezone; default Asia/Tashkent. The scheduler converts today's local due time to UTC. DST fall-back uses the first occurrence; spring-gap times normalize forward by the gap. No job is scheduled before that instant.

The database has a unique `(user_id, local_date)` digest constraint, including skipped/canceled/failed/uncertain digests. Edits and restarts cannot create a second digest for that date. Changing time/currencies/timezone cancels an unsent digest; the same date is not rescheduled. Disabling daily summaries cancels unsent digests without affecting threshold rules. Different local dates can fall in the same UTC date after a timezone change; the key remains the user's local date.

Catch-up examines only today's due digest and permits at most two hours of lateness. Later ticks record `catchup_window_passed`; earlier dates are never iterated or replayed. A digest also expires at the earliest selected quote expiry, maximum event age or end of its due-time catch-up window. Its local date and preference fingerprint are checked again immediately before sending.

Messages include each selected currency's best eligible buying/selling bank, exact rate, bank name and checked-at time (explicitly retrieval, not a claimed bank publication time). Missing sides/currencies and partial coverage are labeled. CBU references are separate, labeled non-offers with their official effective dates and freshness. Invalid/future references are omitted. Historical references are labeled stale. The configured Mini App URL is included. No yesterday change figures are currently emitted because this milestone does not select a compatible historical baseline.

If no selected currency has an eligible commercial side, record `no_eligible_commercial_quotes` and skip the whole digest; never send a CBU-only replacement. If at least one side is eligible, send a partial digest that explicitly marks unavailable sides/currencies. The same-day skip is final. A later date can be scheduled normally.

## Durable state, delivery and failure behavior

Migration `006_delivery.sql` adds destinations, webhook receipts, notification events, outbox, attempts, worker heartbeats and rule evaluation state. Event enqueue and rule latch updates commit together. A partial unique index permits at most one pending/uncertain threshold event per rule/version. Digest uniqueness and logical-key uniqueness provide additional database safeguards.

Scheduling uses a PostgreSQL transaction advisory lock across worker replicas. Delivery uses row-level `FOR UPDATE SKIP LOCKED`, random claim tokens and 60-second leases. A worker commits `claimed`, then rechecks consent, active/version state, destination, data mode, current quote eligibility, event age, digest day and preferences. Only then does it commit `sending` plus an attempt and perform network I/O **outside** the transaction. The acknowledgment commits message ID/outcome and one-time completion together. Committed edits before final preparation suppress sending. A revocation after send intent cannot retract an in-flight Telegram request; acknowledgment still records the actual result without completing an edited rule version.

Outbox states: pending → claimed → sending → delivered/retry/failed/uncertain, or canceled before sending. Event states: pending/delivered/canceled/skipped/failed/uncertain (stored spelling `cancelled`). Attempts: sending/delivered/retry/failed/uncertain/dry_run. Status/reason counts and heartbeat age are available from `python -m kurs.worker --status`; no recipient/body data is printed.

Expired **claimed** leases return to pending. Expired **sending** leases become uncertain, whether the process died before the socket call or after Telegram accepted the message. This intentionally favors avoiding duplicates over guaranteed delivery. A late positive acknowledgment may settle uncertainty; another worker never automatically resends it. External exactly-once delivery is not claimed.

Telegram successful responses store `message_id`. HTTP/Bot API 429 honors `retry_after`; connection-not-established failures and explicit negative 5xx acknowledgments use bounded exponential delays (10, 20, 40… seconds, capped at 300) and at most five attempts, still constrained by event expiry. Permanent 400/403/401 errors stop retrying; 403 marks blocked, 400 marks unreachable conservatively. Read/write timeouts, disconnections, malformed responses and unrecognized outcomes become uncertain. Credentials failures are recorded as a fixed reason. Plain-text messages deliberately omit `parse_mode`, so bank names cannot inject HTML/Markdown. No secrets, raw Telegram payloads, response descriptions or request URLs are logged.

`disabled`: no claim or transport call; scheduling/expiry bookkeeping still works. `dry_run`: records an attempt with no outbound call, keeps the real event pending and never completes a rule. Preview checks are spaced by 60 seconds. `live`: explicit future operator activation only. Environment config is read on process startup; change/restart **all** worker replicas together and keep API mode consistent. Stop/drain old live workers before relying on an environment switch. The database handles overlapping workers, but it cannot revoke the environment of a process that is still running.

Production has no synthetic-mode environment switch. Synthetic evaluation requires explicit Python dependency injection of `FakeTransport` **and** a database name ending `_test`. Research mode is rejected. Public workers cancel synthetic outbox rows instead of delivering them. Demo localStorage/rules never enter these tables.

## Local commands and configuration

Use Python 3.12+ with the existing requirements and PostgreSQL 17. Commands are portable (activate the virtual environment first):

```sh
python -m kurs.cli migrate
python -m kurs.worker --once
python -m kurs.worker
python -m kurs.worker --status
python -m kurs.hosted
python -m pytest tests -q
python scripts/verify_delivery.py
npm --prefix frontend test
npm --prefix frontend run build
npm --prefix frontend run build:connected
npm --prefix frontend run test:auth
```

On this Windows workspace, Python is `.venv/Scripts/python.exe` and npm is `npm.cmd`. The optional existing PowerShell PostgreSQL helper is local development only. The end-to-end evidence script explicitly resets only `kurs_delivery_e2e_test` on loopback PostgreSQL; backend tests reset only a database ending `_test`. The script uses a test signing secret and FakeTransport, never real Telegram credentials.

| Name | Purpose/default |
| --- | --- |
| `KURS_DATABASE_URL` | API/worker PostgreSQL DSN; use Railway private database reference in future |
| `KURS_DELIVERY_MODE` | `disabled` (default), `dry_run`, or explicit future `live` |
| `KURS_TELEGRAM_BOT_TOKEN` | Private server-only authentication/transport credential; absent in this task |
| `KURS_TELEGRAM_WEBHOOK_SECRET` | Separate private 1–256 character `[A-Za-z0-9_-]` webhook secret |
| `KURS_TELEGRAM_BOT_USERNAME` | Public username without `@`, for the bot-start action |
| `KURS_MINI_APP_URL` | Configured HTTPS Mini App URL included in messages; live sends fail closed without it |
| `KURS_APP_ORIGINS` | Exact public HTTPS frontend origin(s), no wildcards |
| `KURS_COOKIE_SECURE` | `1`; only loopback HTTP development may use `0` |
| `VITE_TELEGRAM_ENTRY_URL` | Optional public Mini App login entry at frontend build time |
| `KURS_COOLDOWN_SECONDS` | 900 |
| `KURS_MAX_EVENT_AGE` | 600 seconds |
| `KURS_CATCHUP_SECONDS` | 7200 seconds |
| `KURS_LEASE_SECONDS` | 60; minimum 30, longer than bounded normal HTTP timeout |
| `KURS_MAX_ATTEMPTS` | 5 |
| `KURS_POLL_SECONDS` | 10 |
| `KURS_SCHEMA_WAIT_SECONDS` | 120; bounded read-only schema wait, 0?600 seconds |
| `PORT` | Railway-assigned public API/frontend listen port |
| `KURS_ALLOW_LIVE` | Existing collector switch; leave `0`; independent of notification transport |
| `KURS_TEST_DATABASE_URL` | Destructive test-only DSN ending `_test` |

## Railway preparation only

Topology: public HTTPS → **frontend + FastAPI service** (`kurs.hosted`) → private PostgreSQL; separate **worker service** → same PostgreSQL and, only after future activation, Telegram. The frontend is built into the application image and calls relative `/api/*`. FastAPI mounts an explicitly public-only API under `/api`; no proxy must rewrite cookies or weaken origin/CSRF protections. Secure, HttpOnly, host-only, SameSite=Strict cookies and account guards remain. No cross-domain credential CORS or SameSite=None workaround is introduced. Verify the actual Telegram mobile WebView on this same-origin HTTPS arrangement before activation.

`Dockerfile` builds the connected frontend and installs Python dependencies. Runtime uses an unprivileged user, reads bundled assets and stores durable state only in PostgreSQL. It defaults to disabled messaging and disabled live collection. A public source catalog can be seeded separately; sources still remain unapproved. No ingestion/import is performed at container startup.

The reviewed service specifications are `/railway.api.json` and `/railway.worker.json`. Current Railway documentation deprecates these files for new services; see [DEPLOYMENT.md](DEPLOYMENT.md) before a **future authorized deployment**. **Only the API** uses `python -m kurs.cli migrate` as the pre-deploy command (checksummed, advisory-lock protected); the worker has no migration command. API starts `python -m kurs.hosted`, worker starts `python -m kurs.worker`. The API listens on `PORT`; worker needs no public port/domain. Use private database DNS/reference variables, not a local IP. No Redis, queue framework, persistent application volume, cron-in-API or Windows script is required.

Initial order is database ? API migration/readiness ? worker. Startup order is not assumed: the worker waits with bounded, logged retries, then exits nonzero if the exact migration versions/checksums are unavailable. It rechecks before scheduling/claims. For schema-changing releases, drain old workers, migrate via API, verify readiness, then start matching workers. On migration failure, fix and rerun the API pre-deploy step; never migrate in the worker. Full compatibility and recovery instructions: [DEPLOYMENT.md](DEPLOYMENT.md).

The API healthcheck is `/api/ready` (database/migration readiness). Worker heartbeats update at ticks and between deliveries; stale after 90 seconds for UI availability. Monitor the newest running worker, pending age, failures, uncertain counts and skip reasons. Stopped workers retain their final heartbeat. `SIGTERM`/`SIGINT` stop new work and allow an in-flight delivery to settle; configuration provides a 30-second drain. A hard kill uses lease recovery. For larger user counts, measure scheduler duration and introduce bounded batches before exceeding the heartbeat window; this version serializes a complete scheduling pass and caps each delivery batch at 50.

Official Railway references checked: [config/start/pre-deploy/drain settings](https://docs.railway.com/config-as-code/reference), [healthchecks are deployment checks, not continuous monitoring](https://docs.railway.com/deployments/healthchecks), [private networking](https://docs.railway.com/networking/private-networking), and [pre-deploy containers do not persist filesystem changes](https://docs.railway.com/deployments/pre-deploy-command). The Railway docs connector returned inconsistent full-page lookup results; official web pages were used to verify those details.

No Railway project, database, variable, domain, service or webhook setting was changed. The local Docker daemon is unavailable. The actual-image verification fallback is the `docker` job in `.github/workflows/verify.yml`, with isolated PostgreSQL and no production secrets; see the current result in [DELIVERY.md](DELIVERY.md). Actual Railway deployment remains outside this task.

## Before actual Telegram testing/deployment

Provide private bot/webhook credentials and public bot/Mini App URLs, configure an HTTPS Mini App, authorize a deployment, provision PostgreSQL with backups, migrate and confirm health/heartbeats. Register the webhook only in that separately authorized phase. Test private Start, write-access evidence, block/unblock, mobile WebView cookies, consent revocation, actual Telegram acknowledgments and rate limits with opted-in test accounts. Resolve any uncertain attempts deliberately; do not bulk retry them. Source policy approvals and reliable fresh commercial ingestion remain launch prerequisites; no real source was approved to make tests pass. Start with disabled mode, then dry-run, and enable live delivery only after those checks and explicit authorization.

Verification evidence and synthetic example messages are recorded in [DELIVERY.md](DELIVERY.md) and [the end-to-end JSON](verification/notification-synthetic-e2e.json).
