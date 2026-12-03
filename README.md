# KursXabar

**Current plan:** [Daily collection and public comparisons](DAILY_COLLECTION.md):
all 29 QulayKurs banks, one Railway job at 09:00 Asia/Tashkent, verified official
rates published with attribution and conditions. Telegram delivery stays disabled.
This supersedes the limited-bank and frequent-polling milestones below.

**Hosted deployment preparation:** see [DEPLOYMENT.md](DEPLOYMENT.md) for the public-only hosted API, API-owned migrations, worker schema gate, actual Docker verification and current Railway configuration caveat. Local research servers require explicit permission; `kurs.api:app` defaults to public-only.

**Current notification milestone:** Bot onboarding, threshold evaluation, local-time daily summaries, PostgreSQL outbox and a separate worker are implemented. Delivery defaults to disabled. See [NOTIFICATIONS.md](NOTIFICATIONS.md) for exact semantics, commands, variables and Railway topology, and [DELIVERY.md](DELIVERY.md) for local verification. Application services and persistent data are hosted on Railway; delivery remains disabled. Earlier milestone descriptions below are historical.

Independent FastAPI/PostgreSQL backend for Kurs. The feasibility evidence in `research/` is unchanged. The approved frontend connects to the API; server-verified Telegram authentication and durable per-user notification settings are implemented. Application runtime and persistent data stay on Railway. Bot delivery remains disabled. See [authentication setup and design](AUTHENTICATION.md).

Implemented: four strict adapters; raw-response retention; immutable exact-decimal observations; durable attempts and failures; price-change history; versioned source decisions; atomic, sealed snapshots; comparison and reference APIs; branch provenance; operational reports; a bounded opt-in pilot runner. All real commercial sources remain **research-only**. Synthetic banks demonstrate ranking without approving real banks.

## Workplace development workflow

This PC is for source code and development tools only. Application runtime and
persistent application data remain on Railway. Do not start local PostgreSQL,
Docker containers, API/frontend servers or workers unless explicitly requested
for the current task. Do not start Docker Desktop for routine verification.
[AGENTS.md](AGENTS.md) is the current policy and supersedes historical local-run
instructions in milestone documents.

Local editing, static analysis, builds and tests without services are allowed:

```powershell
.venv/Scripts/python.exe -m pytest tests/test_domain.py -q
npm.cmd --prefix frontend test
npm.cmd --prefix frontend run typecheck
npm.cmd --prefix frontend run build
npm.cmd --prefix frontend run build:connected
```

Install development dependencies with Python 3.12, `requirements.lock`, and
`npm.cmd --prefix frontend ci`. Keep Dockerfile, dependency lockfiles, migrations,
Railway configuration and GitHub Actions configuration: they support remote builds.
Do not leave task-started background processes running.

### Database and container verification

Run `.github/workflows/verify.yml` in isolated GitHub Actions environments, on
`verify/railway-readiness`, `main`, or by manual dispatch. It covers PostgreSQL 18 (production's
major version) and 17, the database-backed regression suite, frontend checks and
the actual Docker image smoke test. Each job uses disposable test storage; smoke
application containers use an internal network. Artifacts are named
`docker-smoke-pg18-log` and `docker-smoke-pg17-log`.

Never point automated tests, reset scripts, synthetic fixtures or demo imports at
Railway production. CI needs no Railway credentials. Review deployment triggers
before pushing; a push is not permission to deploy during a cleanup task.
Browser integration harnesses also belong in isolated CI, but the current workflow
does not run the legacy Windows/Edge browser suite automatically. Historical
screenshots and evidence are preserved; they are not proof of a new run.

### Exceptional local execution

Only after an explicit user request for local services, the PostgreSQL helper's
`setup`/`start` actions require `-AllowLocalServices`; Compose, frontend dev/browser
commands and database regressions require `KURS_ALLOW_LOCAL_SERVICES=1`; the Docker
smoke script requires `--allow-local-services`. Do not set these switches as part
of normal setup, and do not set `GITHUB_ACTIONS` locally to bypass the guards.
Direct Uvicorn or worker commands remain subject to the same explicit-request rule.
These guards do not change Railway entry points. Always stop task-started services
and remove only verified disposable test resources when finished.

The stopped `.local/pgdata` cluster is retained pending review: it contains `kurs`
and test databases and may hold unique research. Do not delete it based on its
`.local` path. Preserve research captures, fixtures, screenshots and credentials.

## API and data reference

The following endpoint descriptions concern the research API; production uses the
restricted hosted API described in [DEPLOYMENT.md](DEPLOYMENT.md). They do not
instruct starting a local server.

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

**Current connected map:** see [published branch map and refresh operations](research/BRANCH_MAP.md). Official staffed-office records are now published automatically from supported directories; the historical research importer and its original candidate records below remain available for replay. Branch publication does not change rate-source approvals. Runtime and the separate weekly refresh are on Railway.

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

Frontend source, standalone demo assets and connected builds remain available.
Use the static build/test commands above on this PC. Runtime belongs on Railway;
synthetic/database/browser integration belongs in isolated CI. Local `dev*` npm
commands require the explicit opt-in described above.

The connected frontend calls `/api/*` through Vite's fixed loopback proxy to port 8000. Database credentials and the bot token remain server-only. Authenticated account/settings endpoints use same-origin HttpOnly cookies; no permissive CORS is enabled. Configuration is in `frontend/.env.connected`, `.env.synthetic`, and `.env.research`. The optional `npm.cmd --prefix frontend run dev:research` starts port 5176 with the same restrictive research policy; it is not needed for the normal connected screen.

Public mode currently has **zero eligible commercial offers**. Real branch records remain research candidates, and historical CBU references show their effective date and retrieval time. Neither these records nor fixtures become best-bank recommendations. Synthetic mode deliberately contains no real branches or CBU records. Connected requests never fall back to local fixtures. Notifications require a verified Telegram session. Unauthenticated controls are off and disabled; authenticated users can save independent preferences and manage rules. Delivery is explicitly inactive. No connected localStorage writes occur.

```powershell
npm.cmd --prefix frontend run typecheck
npm.cmd --prefix frontend test
npm.cmd --prefix frontend run build
npm.cmd --prefix frontend run build:connected
# Database and browser integration: isolated GitHub Actions only by default.
```

See [frontend documentation](frontend/README.md) for data boundaries and [delivery](DELIVERY.md) for verification. The [connected screenshot gallery](http://127.0.0.1:5174/review/connected.html) and [approved demo gallery](http://127.0.0.1:5173/review/index.html) are development artifacts, excluded from builds. Static connected artifacts in `frontend/dist-connected/` require a same-origin `/api` reverse proxy if served outside Vite; no deployment was performed.

## Telegram accounts milestone

See [AUTHENTICATION.md](AUTHENTICATION.md) for the exact environment variables, migrations 004/005, session/replay/CSRF design, authenticated API contracts and isolated browser test commands. See [DELIVERY.md](DELIVERY.md) for results and screenshot links. In an explicitly authorized isolated integration environment, `npm.cmd --prefix frontend run test:auth` runs the signed-payload browser harness against a separate PostgreSQL test database; no bot credential is needed. No messages are sent.
