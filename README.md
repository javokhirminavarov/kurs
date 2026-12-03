# Kurs local core data service

**Hosted deployment preparation:** see [DEPLOYMENT.md](DEPLOYMENT.md) for the public-only hosted API, API-owned migrations, worker schema gate, actual Docker verification and current Railway configuration caveat. Use `kurs.local:app` explicitly for local research; `kurs.api:app` defaults to public-only.

**Current notification milestone:** Bot onboarding, threshold evaluation, local-time daily summaries, PostgreSQL outbox and a separate worker are implemented. Delivery defaults to disabled. See [NOTIFICATIONS.md](NOTIFICATIONS.md) for exact semantics, commands, variables and Railway topology, and [DELIVERY.md](DELIVERY.md) for local verification. Railway configuration is prepared only; no deployment or real message has occurred. Earlier milestone descriptions below are historical.

Independent FastAPI/PostgreSQL backend for Kurs. The feasibility evidence in `research/` is unchanged. The approved frontend is now connected locally (see the frontend section below). Server-verified Telegram authentication and durable per-user notification settings are implemented locally. Bot delivery, deployment, paid infrastructure and Odat integration are excluded. See [authentication setup and design](AUTHENTICATION.md).

Implemented: four strict adapters; raw-response retention; immutable exact-decimal observations; durable attempts and failures; price-change history; versioned source decisions; atomic, sealed snapshots; comparison and reference APIs; branch provenance; operational reports; a bounded opt-in pilot runner. All real commercial sources remain **research-only**. Synthetic banks demonstrate ranking without approving real banks.

## Start on this Windows workspace

The local `.venv` and isolated PostgreSQL cluster are already prepared. PostgreSQL listens only on `127.0.0.1:56432`; the API binds to loopback. Run from the repository root:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/postgres.ps1 -Action start
.venv/Scripts/python.exe -m kurs.cli migrate
.venv/Scripts/python.exe -m kurs.cli seed
.venv/Scripts/python.exe -m kurs.cli ingest --cycle cycle-1
.venv/Scripts/python.exe -m kurs.cli ingest --cycle cycle-2
.venv/Scripts/python.exe -m kurs.cli ingest --cycle cycle-3
.venv/Scripts/python.exe -m kurs.cli import-branches
.venv/Scripts/python.exe -m kurs.cli publish --mode research
.venv/Scripts/python.exe -m kurs.cli publish --mode public
.venv/Scripts/python.exe -m kurs.cli demo
.venv/Scripts/python.exe -m uvicorn kurs.local:app --host 127.0.0.1 --port 8000
```

If port 8000 is already serving this instance, use it instead of launching another. The `ExecutionPolicy` setting above applies only to that PowerShell process; it does not change machine policy. Port 55432 was reserved by Windows on the verification machine, so this project uses 56432.

The validation session left the API running in the background, with logs in `.local/api.stdout.log` and `.local/api.stderr.log`. Its server PID is in `.local/api.pid`; while that instance is running, stop it with `Stop-Process -Id (Get-Content .local/api.pid)`. A foreground Uvicorn started with the command above stops with Ctrl+C.

Fixture commands are repeatable by stable cycle key and preserve **original 1 December 2026 retrieval timestamps**. They cannot make old evidence fresh. Replay cycles chronologically into a new database; old captures with new keys are rejected after a newer capture. `demo` creates fresh **synthetic** checks and a separate synthetic snapshot, valid for 15 minutes. Run it again after expiry.

## Reproduce dependencies and database on another machine

Use Python 3.12 and PostgreSQL 17.11. `requirements.lock` pins all runtime/test dependencies; `pyproject.toml` defines the installable package and CLI. A checkout is required for fixture and branch imports because they use the retained research files.

```powershell
py -3.12 -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.lock
.venv/Scripts/python.exe -m pip install --no-deps --no-build-isolation -e .
```

On this machine `python` was an inaccessible Windows alias and `py` did not discover the installation. Its usable interpreter was:

```powershell
& 'C:/Users/j.minavarov/AppData/Local/Programs/Python/Python312/python.exe' -m venv .venv
```

This machine also required Windows certificate trust for pip 24, including build subprocesses: `$env:PIP_USE_FEATURE='truststore'`. No TLS certificate validation was disabled. Normal machines need no extra setting.

Choose **one** PostgreSQL setup:

**Docker Compose**, when Docker is running:

```powershell
docker compose up -d db
docker compose exec db createdb -U kurs kurs_test
docker compose exec db pg_isready -U kurs -d kurs
```

`createdb` is only needed once. The named volume persists data. Docker is optional and was unavailable during verification; tests ran against native PostgreSQL instead.

**Native Windows**, used for verification: obtain the official [EDB binary archive](https://www.enterprisedb.com/download-postgresql-binaries), as linked by [PostgreSQL's Windows downloads](https://www.postgresql.org/download/windows/), and extract it so `.local/pgsql/bin/pg_ctl.exe` exists. The exact tested archive was `https://get.enterprisedb.com/postgresql/postgresql-17.11-3-windows-x64-binaries.zip`. Runtime binaries and cluster data are ignored by Git. No Windows service is installed.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/postgres.ps1 -Action setup
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/postgres.ps1 -Action status
# When finished:
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/postgres.ps1 -Action stop
```

The helper creates only the project-local cluster and `kurs` / `kurs_test` databases, binds loopback, and uses SCRAM authentication with the example development password. It never deletes a cluster. Existing PostgreSQL users may instead create those databases and supply their own connection URLs.

Configuration is environment-based; `.env.example` documents defaults and is **not automatically loaded**:

```powershell
$env:KURS_DATABASE_URL='postgresql://kurs:kurs_local@127.0.0.1:56432/kurs'
$env:KURS_TEST_DATABASE_URL='postgresql://kurs:kurs_local@127.0.0.1:56432/kurs_test'
$env:KURS_ALLOW_LIVE='0'
```

On Linux/macOS use `python3.12 -m venv .venv`, `.venv/bin/python`, and the same CLI commands; Compose supplies PostgreSQL. Never point the test URL at an application database: tests reset `public` only in databases whose names end in `_test`.

## Validate and inspect

```powershell
.venv/Scripts/python.exe scripts/verify.py
.venv/Scripts/python.exe -m kurs.cli status
.venv/Scripts/python.exe -m kurs.cli report
.venv/Scripts/python.exe -m kurs.cli compare --mode synthetic --currency USD --amount 100.25 --direction Sotaman
Invoke-RestMethod http://127.0.0.1:8000/health
Invoke-RestMethod http://127.0.0.1:8000/ready
Invoke-RestMethod 'http://127.0.0.1:8000/compare?mode=synthetic&currency=USD&amount=100.25&direction=Sotaman'
```

`scripts/verify.py` saves original probe and core-suite results under `verification/`. No bank requests occur during tests. PostgreSQL is required; database tests fail instead of silently skipping when it is unavailable. Test network access is limited to loopback. OpenAPI is at `/docs`.

| Read endpoint | Behavior |
| --- | --- |
| `/health`, `/ready` | Process liveness; database and current migration readiness |
| `/sources` | Attempts, HTTP success, parse success, actual rate changes, source time, failures, review reasons, policies and collection expiry |
| `/sources/{id}/runs?limit=100` | Logical checks and individual HTTP attempts; includes failures and recoveries |
| `/sources/{id}/history` | Baseline and actual price changes; unchanged successful checks excluded |
| `/currencies?mode=public` | Observed commercial currencies with current eligible/excluded coverage by direction |
| `/snapshots/latest?mode=research` | Frozen observations/policies plus freshly evaluated exclusions |
| `/snapshots/{id}?mode=synthetic` | Same immutable snapshot later; current expiry still applies |
| `/compare?currency=USD&amount=100.25&direction=Sotaman&mode=synthetic` | Amount calculation and tied winners; optional `snapshot_id` |
| `/reference-rates` | Separate CBU values, official effective dates, and collection-health age |
| `/branches?city=Toshkent&bank=cbu-69` | Manual city/bank filter; no device location required |
| `/reports/pilot` | Observed collection window and outcomes, explicitly separated by fixture/live/synthetic mode |

`Sotaman` uses the highest bank buying rate; `Sotib olaman` uses the lowest selling rate. Ties remain tied, with bank ID supplying deterministic display order. The response says **best among eligible covered banks**. Amounts must be plain finite decimal strings, positive, at most 1 billion foreign units, and at most six decimal places. This is a local calculator bound, not a verified bank transaction limit. Unsupported currencies produce 422; missing snapshots 404; database failures 503.

Real research data can be inspected locally in the snapshots and source APIs. This local unauthenticated service is not a public distribution deployment. `public` is a ranking-policy mode, not permission to expose the whole service. All current real commercial offers are excluded. Synthetic sources are isolated from real/public snapshots; requesting a synthetic ID in public mode fails.

## Storage and policy details

Migrations in `kurs/migrations/` are ordered SQL files with persisted SHA-256 checksums and an advisory migration lock. Applied migration edits are rejected. Migrations are forward-only. Tables cover banks, sources, raw bodies, policies/decisions, runs, attempts, observations, price changes, snapshots/items/publication seals, branch identities/revisions and collector review decisions. PostgreSQL triggers prevent changing immutable records or adding observations to an already published snapshot.

Each successful check writes immutable observations, even if unchanged. A separate price-state fingerprint excludes timestamps, HTML changes and decimal formatting differences. The first state is a baseline, not an observed change; `last_rate_change` stays null until prices/availability actually change. Identical normalized values with different source formatting do not create a change event. Raw bytes, original values/nominal, body hash, source URL and adapter version remain available.

Rates and nominals use `NUMERIC(38,18)`: at most 20 integral and 18 fractional digits. Python uses precision 80 and traps inexact rate division. Unrepresentable/nonterminating values are retained in the originals and flagged with a null normalized side, never rounded silently. Exact amount multiplication precedes separate two-decimal `ROUND_HALF_UP` display totals. API monetary values are decimal strings.

Validity, product/unit/geography approvals, freshness, review flags and distribution eligibility are separate fields/policy axes. Invalid/missing buy does not by itself exclude a valid sell. An inverted pair is invalid for both directions. A spread over 25% of selling rate is a **review heuristic**, not a numeric error. Default policy holds reviewed quotes; a separately versioned policy can allow reviewed synthetic cases. Source policy rows are immutable and each snapshot freezes policy IDs, rules, engine version and observation IDs. No CLI command approves real public distribution.

Source times retain their precision. Kapitalbank's `scale` remains metadata and never becomes a nominal. Its offset-free timestamp has no verified timezone and is excluded until resolved. OFB's date is not midnight; current-day guards use an explicitly declared comparison calendar (`Asia/Tashkent`), not an invented source offset. Infin's `checked_at` is not bank update time. CBU effective dates and six-hour collection health remain separate from commercial expiry.

Provisional TTLs: Kapital 15 minutes, Infin 20, OFB 30; CBU collection health 6 hours. Only successful parsing can provide a newer check. Failures never refresh old observation expiry. Snapshot publication uses one SQL statement's consistent view of all policies/latest complete source runs, then commits observations membership and the latest pointer atomically. Every later comparison reapplies expiry (`now >= expires_at` excludes), future-effective/retrieval checks, scope and frozen policy.

Per-source session advisory locks serialize collectors across processes. A stable `(source_id, idempotency_key)` gives one logical result. Completed failed keys remain failures; use a new key for a new check. A process crash releases its lock; resuming a running key reuses an already committed successful HTTP body and resumes parsing without duplicate requests/observations. A new key marks an abandoned prior run interrupted. Successful batch insertion, price changes and status update share one transaction.

## Branch evidence

The importer loads 88 research candidates: 28 Kapital Tashkent, 26 OFB office-category candidates and 34 Infin offices. Kapital/OFB preserve source UUIDs. Infin has no published stable IDs: local IDs derive from exact name/address, with an explicit reconciliation flag if those fields change; row numbers are not identities. Unknown Infin cities remain unknown and are not guessed from address text.

Published coordinates are separate from location review, FX service evidence, ordinary weekly schedules and holiday exceptions. All location candidates need review. OFB category conflicts, ambiguous additional hours and replacement characters in captured text are flagged. Infin has no invented coordinates or branch phones. Unknown holidays, opening status, stock and branch-specific quotes remain null. City aliases `Tashkent`, `Toshkent`, `Ташкент` match the curated Kapital group; other source city strings remain available as exact manual filters. Reimport is idempotent and creates immutable revisions only when evidence changes.

## Opt-in longer observation pilot

No new bank HTTP checks or unattended pilot were run in this implementation session. The existing captures cover only about 12 minutes. Fixture replay measures parser/storage behavior, not uptime or freshness.

```powershell
$env:KURS_ALLOW_LIVE='1'
# One explicit bounded collection request per selected source:
.venv/Scripts/python.exe -m kurs.cli ingest --source ofb --live --key manual-check-001
.venv/Scripts/python.exe -m kurs.cli publish --mode research
# Opt-in runner: 60 one-minute scheduling ticks, obeying each source's cadence:
.venv/Scripts/python.exe -m kurs.cli observe --live --cycles 60
.venv/Scripts/python.exe -m kurs.cli report
$env:KURS_ALLOW_LIVE='0'
```

Proposed cadences are Kapital 5 minutes, Infin/OFB 10, CBU 60. They are research defaults, not measured source update frequencies or permission commitments. The runner persists next-allowed times, honors longer `Retry-After` by deferring instead of waiting indefinitely, uses at most three attempts with exponential backoff/jitter, and bounds body size (8 MB), connect/read time and total body-read time. It follows no redirects. Authentication failures and schema changes suspend collection. To resume after investigating a source, use `kurs resume-source ofb --reason 'Reviewed parser and captured evidence'`; this logs a review and **does not** approve distribution. Live access requires both the environment switch and explicit command flag.

Plan a supervised multi-day/weekend pilot and review known source changes, gaps, parse errors, expiry and restarts. No seven-day reliability claim is made here. Public-launch decisions and the next Mini App milestone are in [DELIVERY.md](DELIVERY.md).

---

## Approved frontend ? standalone demo and connected API

The design is preserved. Shared dialogs, marks, direction controls, switches and CSS serve both entries. The connected build excludes the demo entry, fixtures, settings store, scenario controls and review gallery. No source approval or freshness policy changed.

Run each service in its own terminal from the repository root:

```powershell
# Standalone demo; no PostgreSQL required
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run dev
# http://127.0.0.1:5173/

# PostgreSQL; reuse it if already running
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/postgres.ps1 -Action start
.venv/Scripts/python.exe -m kurs.cli migrate
.venv/Scripts/python.exe -m kurs.cli seed
# API (reuse an existing instance if /ready succeeds)
.venv/Scripts/python.exe -m uvicorn kurs.local:app --host 127.0.0.1 --port 8000

# Connected frontend, public eligibility policy
npm.cmd --prefix frontend run dev:connected
# http://127.0.0.1:5174/

# Optional isolated synthetic backend comparison verification
.venv/Scripts/python.exe -m kurs.cli demo
npm.cmd --prefix frontend run dev:synthetic
# http://127.0.0.1:5175/ ? synthetic data only; expires after 15 minutes
```

For a new database, prepare supported observations using the chronological `ingest --cycle cycle-1`, `cycle-2`, `cycle-3`, `import-branches`, and `publish --mode public` / `research` commands above. These replay original December 1 captures; they are not live collection and never gain a new source timestamp. Do not replay old captures after collecting newer observations. Existing workspace data is already prepared. `demo` only refreshes isolated synthetic observations.

The connected frontend calls `/api/*` through Vite's fixed loopback proxy to port 8000. Database credentials and the bot token remain server-only. Authenticated account/settings endpoints use same-origin HttpOnly cookies; no permissive CORS is enabled. Configuration is in `frontend/.env.connected`, `.env.synthetic`, and `.env.research`. The optional `npm.cmd --prefix frontend run dev:research` starts port 5176 with the same restrictive research policy; it is not needed for the normal connected screen.

Public mode currently has **zero eligible commercial offers**. Real branch records remain research candidates, and historical CBU references show their effective date and retrieval time. Neither these records nor fixtures become best-bank recommendations. Synthetic mode deliberately contains no real branches or CBU records. Connected requests never fall back to local fixtures. Notifications require a verified Telegram session. Unauthenticated controls are off and disabled; authenticated users can save independent preferences and manage rules. Delivery is explicitly inactive. No connected localStorage writes occur.

```powershell
npm.cmd --prefix frontend run typecheck
npm.cmd --prefix frontend test
npm.cmd --prefix frontend run build
npm.cmd --prefix frontend run build:connected
.venv/Scripts/python.exe -m pytest tests -q
# Start all three frontend servers and API; refresh synthetic observations first:
.venv/Scripts/python.exe -m kurs.cli demo
npm.cmd --prefix frontend run test:browser
# Demo-only browser suite needs only port 5173:
npm.cmd --prefix frontend run test:browser -- prototype.spec.ts
```

See [frontend documentation](frontend/README.md) for data boundaries and [delivery](DELIVERY.md) for verification. The [connected screenshot gallery](http://127.0.0.1:5174/review/connected.html) and [approved demo gallery](http://127.0.0.1:5173/review/index.html) are development artifacts, excluded from builds. Static connected artifacts in `frontend/dist-connected/` require a same-origin `/api` reverse proxy if served outside Vite; no deployment was performed.

## Telegram accounts milestone

See [AUTHENTICATION.md](AUTHENTICATION.md) for the exact environment variables, migrations 004/005, session/replay/CSRF design, authenticated API contracts and isolated browser test commands. See [DELIVERY.md](DELIVERY.md) for results and screenshot links. `npm.cmd --prefix frontend run test:auth` runs the signed-payload browser harness against a separate PostgreSQL test database; no bot credential is needed. No messages are sent.
