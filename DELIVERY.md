# Railway readiness corrections ? 3 December 2026

> Workplace policy (3 December 2026): local service instructions and statements
> about running servers below are historical, not current startup instructions.
> Follow [AGENTS.md](AGENTS.md) and [README.md](README.md#workplace-development-workflow).
> Local PostgreSQL, containers, API/frontend servers and workers require an explicit
> request. Integration tests belong in isolated GitHub Actions; runtime/data remain
> on Railway. Never load test fixtures into production or leave background processes.


Current work supersedes the historical hosting/migration instructions below.
The clean starting branch was `main` at `4ed1705`, verified against freshly fetched
`origin/main`. No applicable AGENTS.md was present. No frontend source/design,
standalone demo, real source approvals, Railway resources, Telegram registration,
messages, or Odat files were changed. Delivery and live collection remain disabled.

- Explicit hosted/public API configuration; server-side mode and snapshot-ID guards;
  current/frozen source approval filtering; public-safe source/snapshot projections;
  no candidate branches, internal research routes, or mounted docs/OpenAPI. Explicit
  `kurs.local:app` preserves loopback research and synthetic development.
- API alone owns migration pre-deploy. Worker checks exact schema versions/checksums,
  including a fresh database, waits with observable bounded retries and fails closed.
- Actual Docker image smoke harness and isolated PostgreSQL Actions workflow added.
  Local Docker daemon is unavailable; the actual image was built and smoke-tested
  successfully in GitHub Actions before final handover.

Local regression: full 169-test backend run plus 21 final focused hosted/schema
checks (171 distinct backend tests), 29 original research tests, 33 frontend unit
tests and 12 authentication/onboarding browser tests passed. TypeScript and
standalone/connected builds passed. No frontend source or approved design assets
changed.

Actual Docker runtime: **passed** on commit `77891a8` in
[Actions run 47062533859](https://github.com/javokhirminavarov/kurs/actions/runs/47062533859).
The built image includes package/SQL/frontend assets, runs non-root, binds port 8765,
returns readiness 503 before migration and 200 after, serves same-origin assets/API,
blocks research/synthetic requests and snapshot-ID bypasses, and fails closed for
unconfigured authentication/webhook. Worker failed clearly before migrations, then
waited and resumed after the API migration command, recording a disabled heartbeat.
The migration ledger was unchanged by the worker. Application restart preserved
PostgreSQL state. Zero delivery attempts, real Telegram requests or live bank
collection occurred; application containers had no Internet route.

The first CI attempt exposed an overly broad label-formatter assertion and Git
newline conversion of captured HTTP evidence. The assertion now checks fixture IDs;
`.gitattributes` preserves `.body` bytes. All 97 committed captures match their
original SHA-256 and byte counts; the 32 restored bodies differ from the old Git
blobs only in line endings. No evidence metadata, approvals or frontend design was
changed. The final CI regression covers 171 backend + 29 research tests, alongside
frontend unit/type/build checks. The Actions `docker-smoke-log` artifact retains
actual image/runtime evidence.

[Deployment/startup, compatibility and recovery instructions](DEPLOYMENT.md) include
confirmed repository config paths/start commands and the newly documented Railway
legacy-config limitation for new services. No deployment is authorized or performed.

---

# Bot onboarding and durable notifications — 2 December 2026

Implemented locally for the existing FastAPI/PostgreSQL application. **Delivery remains disabled.** No Telegram Bot API calls/messages, webhook registration, Railway provisioning/deployment, real-source approval or Odat changes occurred. Complete behavior, exact alert semantics, configuration and future rollout guidance: [NOTIFICATIONS.md](NOTIFICATIONS.md).

## Delivered behavior

- Separate `python -m kurs.worker` scheduler/evaluator/delivery process; durable PostgreSQL events, outbox, attempts, claims, leases, heartbeat and status command. Concurrent workers share transactional scheduling and skip-locked delivery claims. No Redis or in-memory queue.
- Secret-validated, update-ID-deduplicated Telegram webhook; private `/start`, write-access, block/unblock evidence; sender/chat ownership checks; no automatic opt-in and no welcome replies. UI separates saved preferences, bot capability and disabled/dry-run/live delivery status.
- Shared eligible quote policies and exact Decimal thresholds, both directions/operators/equality, first-match creation/resume, conservative coverage-aware recurring re-arm, durable cooldown and expiry. Rule version changes invalidate old unsent work; master re-enable takes a baseline, without replaying historical crossings. One-time completion requires confirmed delivery. Dry-run cannot complete or consume a one-time rule.
- Multi-currency, local-time/timezone digests, unique per user/local date, two-hour current-day catch-up, explicit partial/skip policy and separate dated CBU references. No fabricated yesterday changes.
- Fake and Telegram transport implementations, returned message IDs, retry-after, bounded retries and explicit uncertainty. Expired send intent is never automatically resent. A newer bot-start/unblock update wins over a late failure from an older in-flight send.
- Same-origin hosted frontend/API entry, unprivileged multi-stage Dockerfile and separate Railway API/worker config files. Existing HttpOnly/Secure/SameSite=Strict cookies, CSRF protections, demo isolation and emerald/navy styling remain.

## Commands and preparation

```sh
python -m kurs.cli migrate        # new migration: 006_delivery.sql
python -m kurs.worker --once      # default disabled; one local bookkeeping cycle
python -m kurs.worker             # separate long-running worker
python -m kurs.worker --status    # heartbeat, outbox counts, fixed failure reasons
python -m kurs.hosted             # built connected frontend at / and API at /api
```

This workspace uses `.venv/Scripts/python.exe`. `KURS_DELIVERY_MODE=disabled` remains the default in code, `.env.example` and the Docker image. `dry_run` makes no outbound calls. Required future configuration names (no values/secrets): `KURS_DATABASE_URL`, `KURS_TELEGRAM_BOT_TOKEN`, `KURS_TELEGRAM_WEBHOOK_SECRET`, `KURS_TELEGRAM_BOT_USERNAME`, `KURS_MINI_APP_URL`, `KURS_APP_ORIGINS`, `KURS_COOKIE_SECURE`, `KURS_DELIVERY_MODE`; public frontend `VITE_TELEGRAM_ENTRY_URL`; Railway `PORT`. All tuning/test variables and defaults are listed in [NOTIFICATIONS.md](NOTIFICATIONS.md).

Railway topology: one public frontend/API service → private PostgreSQL; a separate worker → the same database. `/railway.api.json` and `/railway.worker.json` prepare start/pre-deploy commands, restart policy and 30-second drain. The API healthcheck is `/api/ready`; worker health uses persisted heartbeat/status. Railway deployment healthchecks are not continuous worker monitoring. No Railway setting was changed. Docker is not running here, so the container image build and actual Railway runtime remain unverified.

## Verification and evidence

| Check | Result |
| --- | --- |
| Full real PostgreSQL suite | 149 passed, zero failures/skips |
| Final delivery/onboarding race checks | 13 passed, including one additional test (150 distinct backend cases across runs) |
| Original research suite | 29 passed |
| Frontend unit tests | 33 passed |
| TypeScript; demo and connected production builds | Passed |
| Existing demo/connected browser regression | 30 passed |
| Authentication/onboarding/status browser suite | 12 passed across 360×800, 390×844, 1440×1000 |
| Approved demo screenshot comparison | 24/24 byte-identical |
| Signed-auth synthetic end-to-end | 2 events → 2 outbox entries → 2 fake acknowledgments; zero outbound requests |
| Normal local database | Zero users/events; all three real commercial sources still research-only |
| Disabled worker CLI cycle | Passed; final heartbeat stopped, delivery disabled |

Evidence: [full backend](verification/notification-core-tests.txt), [final focused checks](verification/notification-final-focused-tests.txt), [research](verification/notification-research-tests.txt), [frontend](verification/notification-frontend-tests.txt), [legacy browser](verification/notification-regression-browser-tests.txt), [status browser](verification/notification-browser-tests.txt), [design comparison](verification/notification-design-comparison.json), [synthetic chain and exact messages](verification/notification-synthetic-e2e.json), [final local state](verification/notification-final-state.json).

Tests use real PostgreSQL with controlled time and fake transport. They cover boundary/direction/operator semantics; already-matching creation; missing/stale/future/invalid evidence; source loss/recovery; selected banks; independent consent; one-time pending/failed/uncertain outcomes; pause/edit/delete and versioned late acknowledgment; cooldown/expiry; digest currencies, DST/timezones, same-date uniqueness and catch-up; webhook secret/dedup/ownership and block/unblock; two separate processes claiming one job; enqueue rollback, lost claims, lost send acknowledgments and late acknowledgment; retry-after/permanent/ambiguous failures; disabled/dry-run isolation; policy revocation and synthetic/research refusal at real delivery boundaries. The hosted `/api` test verifies cookie and CSRF behavior through the same-origin mount. No real source approvals are needed or changed.

Browser evidence uses desktop Edge with mobile viewports, real local API/PostgreSQL and synthetic signed launches. The future live-available UI state is explicitly a response fixture; backend transport remains disabled. View [360px disabled](frontend/review/messaging/mobile-360-disabled.png), [390px disabled](frontend/review/messaging/mobile-390-disabled.png), [desktop blocked](frontend/review/messaging/desktop-1440-blocked.png). Visual inspection preserved styling and no horizontal overflow. No actual Telegram WebView/device validation is claimed.

The first backend regression exposed two old contract assertions (migration count and delivery status). An expanded run found the one-time preview re-arm condition was too broad; it now applies only to dry-run previews and requires newer evidence. Focused and full reruns pass. The initial legacy browser attempt found stopped local servers; starting them restored all 30 passes. A verification-script console encoding issue was corrected; the JSON evidence had already been written. Non-failing AnyIO deprecation and Edge color-environment warnings remain.

## Synthetic Uzbek message examples

These are fictional test rates and a test-only link; nothing was sent to Telegram. Full actual generated messages and quote provenance are in the JSON evidence.

```text
SINTETIK SINOV · Kurs · USD · Sotaman
SYNTHETIC demonstration bank a: 12000 so‘m (bank xaridi).
Shart: kamida 12000 so‘m.
Tekshirildi: 02.12 09:00 (Asia/Tashkent).
Qamrab olingan bank ma’lumoti; filialdagi kurs kafolatlanmaydi.
https://t.me/kurs_test_bot/app
```

Daily excerpt (the generated digest also includes EUR and RUB):

```text
SINTETIK SINOV · Kurs · kunlik xulosa
USD
  Bank xaridi: 12000 so‘m — SYNTHETIC demonstration bank a; tekshirildi 02.12 09:00.
  Bank sotuvi: 12100 so‘m — SYNTHETIC demonstration bank a; tekshirildi 02.12 09:00.
  CBU ma’lumotnomasi mavjud emas.
Vaqt mintaqasi: Asia/Tashkent. Qamrab olingan banklar bo‘yicha.
https://t.me/kurs_test_bot/app
```

## Remaining actual integration work

Configure credentials privately and choose real HTTPS bot/Mini App URLs; authorize Railway provisioning/deployment separately; validate the container/runtime, database backups and heartbeat monitoring; register the webhook only with separate authorization; test actual Telegram mobile WebViews, Start/write access, block/unblock, cookies, opt-in delivery, rate limits and acknowledgment behavior. Commercial source approvals and a reliable fresh publishing pipeline remain launch prerequisites. Activate live messaging only after these checks and explicit authorization. Uncertain external outcomes require deliberate review, never blind retries.

Local demo/connected/synthetic services on 5173/5174/5175 and API on 8000 passed their final health checks, then were stopped at the user's request along with both background terminal sessions. PostgreSQL remains on 56432. The normal worker was run once in disabled mode and is stopped. Test identities/messages exist only in isolated `_test` databases. The end-to-end test session was logged out. No external services were changed.

---

# Telegram authentication and saved notifications — 2 December 2026

Local implementation is complete. The approved UI, standalone demo, connected comparisons, synthetic API demonstration, branch behavior and source policies are preserved. No deployment, messages, scheduler, webhook registration, source approval changes or Odat work occurred.

## Implemented

- Telegram Mini App HMAC verification with constant-time comparison, strict parsing, a five-minute age limit and 30-second future allowance. Verified Telegram IDs identify returning users; only ID and first name are stored.
- PostgreSQL users, opaque sessions, independent daily/conditional preferences, multiple digest currencies, local time/IANA timezone, exact-decimal conditional rules and durable create-retry receipts. Ownership is enforced for every rule operation. Saving a rule never enables alerts; master disable preserves all rules.
- Seven-day non-sliding HttpOnly sessions; Secure by default; SameSite=Strict; explicit origin/custom-header and CSRF protection; logout revocation; same-launch reload reuse with a valid cookie. No authentication secrets or account settings in localStorage. Replay and renewal details are in [AUTHENTICATION.md](AUTHENTICATION.md).
- Approved notification panels/dialogs now load, save, edit, pause/resume and delete server-owned settings. Loading, dirty, saving, success, validation, failure/retry and session-expiry states are distinct. Failed saves retain drafts. Account changes/logout/expiry clear account-specific state. Unconfigured visitors see an explanation without a dead connect button.
- Desired preferences are separate from delivery capability: delivery is always `not_activated`, messaging permission remains `unverified`. The UI explicitly states no delivery is active.

## Setup and migration

[Complete setup, endpoint contract and security decisions](AUTHENTICATION.md). Run:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/postgres.ps1 -Action start
.venv/Scripts/python.exe -m kurs.cli migrate
```

New migrations: `004_accounts.sql` and `005_session_launch.sql`. Required configuration names: `KURS_DATABASE_URL`, `KURS_TELEGRAM_BOT_TOKEN`, `KURS_APP_ORIGINS`, `KURS_COOKIE_SECURE`. Optional public frontend entry: `VITE_TELEGRAM_ENTRY_URL`. Test-only: `KURS_TEST_DATABASE_URL`; the browser runner generates `KURS_BROWSER_TEST_SECRET` privately. No real credential is committed. The normal backend fails closed without its bot token.

## Verification results

| Check | Result |
| --- | --- |
| Real PostgreSQL backend suite | 91 passed |
| Original research suite | 29 passed |
| Frontend unit suite | 32 passed |
| TypeScript / demo and connected production builds | Passed |
| Existing browser regression suite | 30 passed |
| Isolated authenticated browser suite | 9 passed across 360×800, 390×844 and 1440×1000 |
| Approved standalone demo screenshots | 24/24 byte-identical |
| Actual PostgreSQL stop/start | Users, preferences, rules and create receipts unchanged |
| Build isolation | No demo storage/quotes or test secret/server in connected assets; no account endpoints/SDK in demo assets |

Evidence: [backend](verification/auth-core-tests.txt), [research](verification/auth-research-tests.txt), [frontend](verification/auth-frontend-tests.txt), [existing browser flows](verification/auth-regression-browser-tests.txt), [account browser flows](verification/auth-browser-tests.txt), [restart](verification/auth-postgres-restart.json), [design comparison](verification/auth-design-comparison.json), [build isolation](verification/auth-build-isolation.json).

Automated signed-payload tests exercise valid/tampered/expired/future/wrong-secret/ambiguous payloads, returning identity, replay, rotation/logout/expiry, live-cookie reuse after launch expiry, CSRF/origin/account guards, two-user isolation across listing/read/update/pause/delete, decimal constraints, bank validation, all four preference combinations, multiple currencies, preserved/paused rules and concurrent duplicate retries. Fresh application instances read the same durable settings. A real PostgreSQL stop/start separately preserved 12 test users/preferences, 6 rules and 9 retry receipts exactly. All test browser sessions were subsequently revoked; the normal database contains zero test users.

Browser tests use real local FastAPI/PostgreSQL with synthetic signed launch data. Injected transport failures prove failed preferences/editing retain drafts and a committed create with a lost response retries without duplication. Injected 401 plus separately signed account changes verify state/dialog clearing. Backend tests verify actual expiry and revocation. Tests also confirm demo localStorage is untouched. These are desktop Edge/mobile-viewport tests, not physical devices or Telegram WebViews.

The initial suite failures were an outdated migration-count assertion and an exact-label selector that included select-option text. Both were corrected. Windows test-server teardown now terminates only the recorded test-server processes directly because process-tree inspection is restricted here. The database restart required execution outside that process restriction and completed successfully. One non-failing AnyIO deprecation warning and Edge color-environment warnings remain.

## Screenshots and visual review

The original emerald/navy styles, navigation, two-panel layout, rule cards and dialogs remain. Additions are account status/logout, multi-currency selection, timezone/time inputs, save feedback and delivery-status wording. Visual review at all three widths found no horizontal overflow; a stale unauthenticated footer was corrected. All standalone approved captures match byte-for-byte.

- Saved settings: [360px](frontend/review/auth/mobile-360-saved-settings-full.png), [390px](frontend/review/auth/mobile-390-saved-settings-full.png), [desktop](frontend/review/auth/desktop-1440-saved-settings-full.png).
- Rule editor: [360px](frontend/review/auth/mobile-360-rule-editor.png), [390px](frontend/review/auth/mobile-390-rule-editor.png), [desktop](frontend/review/auth/desktop-1440-rule-editor.png).
- Rule management with master alerts disabled and rules preserved: [360px](frontend/review/auth/mobile-360-rule-management-full.png), [390px](frontend/review/auth/mobile-390-rule-management-full.png), [desktop](frontend/review/auth/desktop-1440-rule-management-full.png).

## Running services and remaining configuration

Normal local services remain available: demo http://127.0.0.1:5173/, connected http://127.0.0.1:5174/, synthetic http://127.0.0.1:5175/, API http://127.0.0.1:8000/docs and PostgreSQL on 56432. Synthetic quotes still expire normally; refresh with `.venv/Scripts/python.exe -m kurs.cli demo`. Isolated auth test services on 8001/5177 shut down after the suite.

**Actual Telegram verification was not performed.** A real bot token, configured HTTPS Mini App entry and real Telegram WebView session are unavailable. Official Telegram documentation was checked; the implementation and signed-payload tests are complete without weakening normal authentication. Configure secrets privately via environment variables; do not paste secrets into chat. No bot was created.

Next milestone: evidence-based bot messaging onboarding, threshold evaluation using eligible/fresh sources, daily timezone-aware scheduling, and durable deduplicated delivery with retries/revocation handling. Actual Telegram WebView/device validation precedes message activation.

---

# Previous milestone records

# Connected frontend delivery ? 2 December 2026

The approved frontend is connected to the existing local FastAPI/PostgreSQL service. The standalone demo remains independently runnable. No deployment, external collection, source approval, messages or Odat changes were performed.

## Running URLs and visible data

| URL | Mode and current behavior |
| --- | --- |
| http://127.0.0.1:5173/ | Standalone demo: invented local quotes, CBU values, branches, schematic map and simulated notification rules |
| http://127.0.0.1:5174/ | Connected with public eligibility: historical local research observations; zero eligible commercial offers, historical CBU references and unverified branch candidates |
| http://127.0.0.1:5175/ | Connected synthetic API: three fictional banks; tied buying winners; no real CBU/branch records mixed in; snapshots expire after 15 minutes |
| http://127.0.0.1:8000/docs | Local FastAPI/OpenAPI; PostgreSQL on 127.0.0.1:56432 |

The relevant services were left running. The backend server PID is in `.local/api.pid`, with logs in `.local/api.stdout.log` and `.local/api.stderr.log`. Frontend servers run as local development processes. Synthetic quotes may legitimately have expired by the time this handover is read; regenerate using the command below.

## Connected behavior

- Typed fixture/backend providers and separate build entries. The connected build excludes fixture values, demo settings storage, prototype code and the screenshot gallery. No response or persisted cache is shared between modes. Failures never fall back to fixtures.
- API-authoritative currencies, eligibility, ranking, ties, totals, differences and snapshot metadata. Exact decimal strings are formatted directly. Minimal additive backend changes supply bank names, exact/display differences, snapshot creation time, source failure status and source facts for excluded observations. No migrations or policy changes were needed.
- Input-key gating clears old totals immediately; requests are cancelled and disposed responses ignored. Expiry is scheduled from server time with a conservative request-duration allowance. Maximum 60-second refresh, focus, page-show and visibility return revalidate. Expired or failed requests do not retain prior recommendations.
- Bank search never redefines the overall winner. Best-result language explicitly qualifies coverage. Source sheets separate quote publication from retrieval and expiry. Missing publication time stays unknown. IDs and policy flags remain in API/debug responses.
- Real branch API filters, lists, source details and bank-to-branch navigation. Calculator inputs survive return navigation. All 88 candidates remain unverified, including 34 unknown-city Infin records. No guessed locations, open-now flags, holiday schedules, currency stock or branch-specific prices.
- Connected daily and conditional notification controls remain separately visible, off and disabled, with a Telegram connection explanation. No subscriptions, shared fake identity, client Telegram IDs, connected localStorage writes or delivery claims were introduced. Demo controls retain their complete independent lifecycle.

## Design preservation

Shared dialogs, bank marks, direction controls, toggles and the original CSS retain the emerald/navy palette, typography, spacing, calculator placement, navigation, responsive layout and sheets. All **24** regenerated demo PNGs are byte-for-byte identical to the approved captures; see `verification/prototype-visual-comparison.json`.

Necessary connected adjustments: longer actual bank names wrap; the unsupported schematic map is replaced with the approved branch-list styling and a concise map-unavailable message; empty/loading/error/freshness wording describes actual API state; notification controls are visibly inactive. No other visual redesign was made.

Updated images: [connected gallery](http://127.0.0.1:5174/review/connected.html), `frontend/review/connected/`. Original approved captures are retained in `frontend/review/approved/`; the [demo gallery](http://127.0.0.1:5173/review/index.html) remains available in development. Mobile viewport screenshots preserve bottom navigation; supplementary full-page images hide it only during capture.

## Verification

| Check | Result |
| --- | --- |
| Frontend typecheck | Passed |
| Frontend unit tests | 28 passed |
| PostgreSQL-backed core tests | 84 passed, zero skips/failures |
| Original research suite | 29 passed |
| Browser suite at 360?800, 390?844, 1440?1000 | 30 passed (15 original prototype + 15 connected cases) |
| Final API/screenshot pass after source-facts addition | 3 API tests and 6 actual-API browser cases passed |
| Demo and connected production builds | Passed; connected fixture/storage/gallery exclusion inspected |
| Approved demo screenshot comparison | 24/24 byte-identical |

Evidence is in `verification/connected-core-tests.txt`, `connected-browser-tests.txt`, `connected-screenshot-tests.txt`, `connected-research-tests.txt`, `connected-http-observations.json`, and `connected-build-isolation.json`. One existing non-failing Starlette/AnyIO deprecation warning remains. Edge emits a non-failing color-environment warning.

**Actual synthetic backend checks:** real loopback FastAPI and PostgreSQL, amounts including 100.25 and 0.000001, exact/display decimal strings, both directions, tied winners, overall search basis, source metadata, missing sides, limited coverage, partial failure and expiry. Controlled-clock PostgreSQL tests confirm failures do not extend observation expiry. Browser tests inject delay/outage/short-expiry transport conditions to verify response sequencing, clearing stale totals and visibility return, while ordinary successful comparisons use unmodified local API responses.

**Real-source checks:** existing December 1 observations, eight observed commercial currencies, zero public eligible offers, separate 74 CBU references, 88 branch candidates, API-filtered 28 Kapital Toshkent and 34 Infin records, provenance and unknown fields. These are retained historical captures, not newly collected live rates. No new bank network requests occurred. All real commercial sources remain research-only with unresolved product/unit/geography approvals; no reliability or public-distribution claim is made.

Initial browser failures were test issues: contrast sampling ran before dynamic entry readiness, a bank selector matched the legal name's generic word ?kapitali?, and an expiry test counted a cancelled initial StrictMode request. Readiness, precise matching and the explicit expiry transition fixed them. The final suite passed.

## Exact startup and data preparation

From the repository root, use separate terminals for long-running servers:

```powershell
# Standalone demo (does not require the database)
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run dev

# Local database and backend (reuse if already running)
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/postgres.ps1 -Action start
.venv/Scripts/python.exe -m kurs.cli migrate
.venv/Scripts/python.exe -m kurs.cli seed
.venv/Scripts/python.exe -m uvicorn kurs.local:app --host 127.0.0.1 --port 8000

# Connected frontend
npm.cmd --prefix frontend run dev:connected

# Isolated successful synthetic comparison checks
.venv/Scripts/python.exe -m kurs.cli demo
npm.cmd --prefix frontend run dev:synthetic
```

Only for a new database that has no newer live observations:

```powershell
.venv/Scripts/python.exe -m kurs.cli ingest --cycle cycle-1
.venv/Scripts/python.exe -m kurs.cli ingest --cycle cycle-2
.venv/Scripts/python.exe -m kurs.cli ingest --cycle cycle-3
.venv/Scripts/python.exe -m kurs.cli import-branches
.venv/Scripts/python.exe -m kurs.cli publish --mode research
.venv/Scripts/python.exe -m kurs.cli publish --mode public
```

These imports preserve original December 1 timestamps. Existing workspace data is prepared already. The optional research frontend is `npm.cmd --prefix frontend run dev:research` on port 5176; it retains exclusion policy and does not endorse unresolved quotes. `.env.connected`, `.env.synthetic` and `.env.research` contain only public mode configuration. Vite proxies `/api` to loopback port 8000; credentials never enter the frontend. Static connected build serving requires a same-origin API reverse proxy. Nothing was deployed.

## Next milestone

Implement Telegram Mini App authentication with server verification of signed init data, freshness/replay checks and a server-derived user identity. Then add authenticated per-user PostgreSQL settings and rules, independent opt-in for daily summaries and conditional alerts, timezone handling and durable save/read/update semantics. Demo storage must remain isolated. Rule evaluation, deduplication, delivery retries, user revocation and bot-message delivery require their own implementation and verification. Test Telegram WebView and physical devices before enabling real delivery. Source approvals and a real map provider remain separate prerequisites.

---

# Prior backend milestone record

# Local core milestone delivery — 2 December 2026

The local backend is implemented and runnable. The original 29 feasibility tests passed before promotion; all 97 captured response bodies matched their saved SHA-256 and byte counts. No applicable `AGENTS.md` was found in the workspace or its ancestor directories. Existing research, the brief and unrelated files were preserved.

## Verification results

- **83 core tests passed**, zero failures, zero skips, using real PostgreSQL 17.11. [Full output](verification/core-tests.txt).
- **29 original research tests passed**, zero failures/skips. [Full output](verification/research-tests.txt).
- One non-failing dependency deprecation warning: Starlette's test client references AnyIO's deprecated `BlockingPortal` alias.
- Initial core run: 69 passed / 6 failed, all failures caused by the overly strict Kapital HTML/JSON currency-set check. Captured CNY has both sides null and no visible row. Fixed by requiring visible rows for available quotes while preserving hidden unavailable currencies; final regression passes all three cycles.
- PostgreSQL database behavior verified: immutable records, NUMERIC precision, idempotent migrations, rollback, atomic publication and concurrent readers/publishers, source locks, repeated ingestion, interrupted runs before/after response capture, partial failures, policy freezing, expiry at equality, future-effective exclusions and no stale resurrection.
- Routine tests made no bank requests. Live HTTP behavior was tested with injected timeout/status/schema responses. Real external transport reliability remains unmeasured in this session.
- Native PostgreSQL restart preserved the same snapshot, 285 observations (282 captured + 3 synthetic), and 88 branch identities. [Restart smoke result](verification/restart-smoke.json).
- Actual loopback HTTP requests verified readiness, synthetic comparison and zero public commercial winners. [Saved synthetic API response](verification/synthetic-comparison.json).

Local setup issues were resolved: the Windows Python alias was unusable (the installed Python 3.12 executable worked); Docker was stopped (native PostgreSQL used); Windows reserved port 55432 (56432 selected); pip needed Windows certificate trust; PowerShell scripts needed a process-only execution-policy override. No remaining implementation blocker was found.

The database and API are local development instances. Setup, startup, ingestion, tests, health, shutdown and opt-in pilot commands are in [README.md](README.md). The code does not deploy anything or contact a bank by default.

## Representative response: synthetic data only

Excerpt from the actual local HTTP response; this is deliberately fictional demonstration data, not live bank rates:

```json
{
  "snapshot_id": "7cdf2bce-eb7a-48e5-aba1-9275b5544dc7",
  "calculated_at": "2026-12-02T05:00:31.096024+00:00",
  "policy_version": "core-v1",
  "data_kind": "synthetic",
  "amount": "100.25",
  "currency": "USD",
  "direction": "Sotaman",
  "winner_description": "Best among eligible covered banks",
  "best_bank_ids": ["synthetic-b", "synthetic-c"],
  "coverage": {"eligible_banks": 3, "covered_sources": 3, "excluded": []}
}
```

Both tied winners return rate `"12050"` and exact total UZS `"1208012.50"`. The full response includes individual observation IDs, source URLs, check times, expiry and freshness. `Sotib olaman` instead selects synthetic-b at selling rate `"12080"`. Old snapshots still expire when requested later. Regenerate fresh demonstration data with `kurs demo`.

## Decisions still required for public launch

1. Commercial redistribution and polling permission for Kapitalbank, InfinBank and OFB; retain attribution and determine permitted request volume. Public accessibility is not approval.
2. Confirm office product, nominal/unit (especially Kapital/Infin), geography, amount limits, fees and branch exceptions. None of the real sources has been silently approved.
3. Resolve Kapital's timestamp timezone; establish freshness expectations for timestamp-free Infin and OFB date-only observations. Validate provisional TTLs/cadences during the longer pilot.
4. Review RUB/JPY wide spreads and explicit per-source/currency review policies. The 25% heuristic is not evidence that those prices are wrong.
5. Review Kapital Tashkent coordinates, OFB category/service/encoding issues, and Infin identifiers/cities/coordinates. Obtain holiday evidence before any open-now feature. Select map provider/terms later.
6. Validate CBU attribution and broader reference-data reuse conditions separately from commercial offers. CBU never enters bank rankings.

## Recommended next milestone

Build a local Telegram Mini App comparison vertical slice against this API: currency, amount and direction controls; tied best-bank results; covered-bank counts; checked-at/expiry and empty/stale/error states; bank search; and a manual-city branch list with clear unknowns. Carry snapshot IDs through calculation requests and discard responses for older input. Start with synthetic mode for acceptance tests and labeled research mode for internal inspection.

Use Uzbek Latin first with an agreed localization scope. Keep map rendering behind branch/location and provider decisions. Telegram authentication and bot entry can follow as a distinct integration step; daily and conditional notification settings, rule evaluation and delivery remain a later milestone. Do not add transport economics, channel tabs, deposits, portfolios, native apps or execution/custody. Public launch waits for source approval and a measured pilot, but local Mini App implementation can proceed now.
