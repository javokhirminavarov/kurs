# Telegram accounts and saved notifications

> Workplace policy (3 December 2026): local service instructions and statements
> about running servers below are historical, not current startup instructions.
> Follow [AGENTS.md](AGENTS.md) and [README.md](README.md#workplace-development-workflow).
> Local PostgreSQL, containers, API/frontend servers and workers require an explicit
> request. Integration tests belong in isolated GitHub Actions; runtime/data remain
> on Railway. Never load test fixtures into production or leave background processes.


**Current milestone:** [NOTIFICATIONS.md](NOTIFICATIONS.md) extends this authentication implementation with server-observed bot capability, webhook handling, evaluation and a separate durable worker. The original milestone record below remains historical. Delivery now has explicit operational states; default transport is still disabled. Same-origin cookies, CSRF and ownership checks are preserved, including the new hosted `/api` mount.

This local milestone verifies Telegram Mini App identities and saves user settings in PostgreSQL. It does **not** deliver messages, evaluate thresholds, schedule digests, register webhooks, or make Bot API calls. Commercial source approvals and comparison eligibility are unchanged.

## Setup

From the repository root (PowerShell):

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/postgres.ps1 -Action start
.venv/Scripts/python.exe -m kurs.cli migrate
$env:KURS_APP_ORIGINS='http://127.0.0.1:5174,http://127.0.0.1:5175,http://127.0.0.1:5176'
$env:KURS_COOKIE_SECURE='0' # loopback HTTP development only
# Configure KURS_TELEGRAM_BOT_TOKEN privately in your local environment/secret manager.
# Do not paste it into chat, a URL, a frontend variable, a command saved in history, or source control.
.venv/Scripts/python.exe -m uvicorn kurs.local:app --host 127.0.0.1 --port 8000 --no-access-log
# In another terminal:
npm.cmd --prefix frontend run dev:connected
```

Environment files are examples, not automatically loaded by Python. `KURS_DATABASE_URL` selects the application PostgreSQL database. `KURS_TEST_DATABASE_URL` must end in `_test`; core tests reset that database. Optional frontend `VITE_TELEGRAM_ENTRY_URL` is a public HTTPS Mini App link (`https://t.me/<bot>?startapp` or `https://t.me/<bot>/<app>`). Set it in `frontend/.env.connected.local`, then restart Vite/rebuild. Without a valid link the screen explains the missing setup and renders no dead connect button. Never put the bot token in a `VITE_` variable.

Migrations are forward-only and checksummed: `004_accounts.sql` adds users, sessions, preferences, alert rules and idempotency receipts; `005_session_launch.sql` adds a non-credential launch digest for reload continuity. Existing applied migrations are unmodified. No demo data is imported into accounts.

For a future hosted setup, use HTTPS, `KURS_COOKIE_SECURE=1` (the default), exact HTTPS `KURS_APP_ORIGINS`, and one same-origin `/api` reverse proxy that strips `/api`. Preserve the browser Origin. Do not enable wildcard or credentialed cross-origin CORS. No deployment is part of this work.

## Verification and session decisions

Based on Telegram's [Mini Apps initialization and verification documentation](https://core.telegram.org/bots/webapps#validating-data-received-via-the-mini-app), checked 2 December 2026. The connected entry loads the official SDK asynchronously; rates and branches remain usable if the SDK cannot load. It uses only raw `Telegram.WebApp.initData`, never `initDataUnsafe` as identity evidence.

- Decode the query string once, reject malformed escapes/UTF-8, duplicate decoded keys, empty fields, line-break ambiguity and duplicate JSON keys. HMAC covers the original decoded field values, sorted by key, excluding only `hash` (including `signature` when present). Derive the secret with HMAC-SHA256 keyed by `WebAppData`, then verify the data string with constant-time comparison.
- Kurs policy: accept `auth_date` at most **300 seconds old**, allowing at most **30 seconds in the future**. These are explicit application limits, not Telegram-prescribed defaults. The signed user must have a positive integer ID below 2^52 and a first name. Only Telegram ID and first name are retained, alongside internal UUID and timestamps. Username, photo, chat details and permission hints are not stored.
- Issue a random 256-bit opaque session. Store only its SHA-256 digest, owner, creation/absolute expiry/revocation timestamps and a hash of the launch string. HttpOnly, SameSite=Strict, host-only, Path=/ cookie; Secure by default. No authentication credential or user settings are placed in localStorage/sessionStorage. CSRF tokens live only in memory.
- Sessions expire **seven days after issuance**, with no sliding renewal. Renewal requires another fresh signed exchange. `/auth/me` returns the current server-derived user, expiry, CSRF token and delivery capability. A live cookie may be reused when reloading the exact same launch after its five-minute exchange window: the non-credential launch hash is only a matching hint; `/auth/me` still requires the valid cookie. New launch data goes through verification, including when the account changes.
- Replay is deliberately bounded, not one-shot: the same valid signed launch may issue another session within five minutes, always for its verified user. Rotation revokes the cookie presented to the exchange. Other device sessions remain valid. Logout revokes the current session and deletes its cookie; it does not revoke every device or blacklist the signed launch. Thus someone possessing raw initData can re-exchange it within its remaining validity, including after logout. Treat raw launch data as short-lived credentials. The UI never automatically re-exchanges it merely because a save returns 401; reopen Telegram or explicitly retry sign-in. Normal reopening with fresh data is not blocked.
- Writes (including login/logout) require an exact configured Origin and custom request header. Authenticated writes additionally require a session-derived CSRF token and matching `X-Kurs-User` account guard. Read requests from the UI also carry that account guard. No CORS middleware grants external access. SameSite cookies, origin checks and non-simple headers protect login and settings from CSRF. Serve via a same-origin proxy; this is not a cross-site iframe-cookie design.
- Private responses are `no-store`. Validation errors omit input values/bodies. No application authentication logging is installed; keep proxy/APM body, cookie and header capture disabled. The local command disables access logs. No bot token, raw initData, session cookie or CSRF token belongs in logs or screenshots.

Session expiry, account changes and logout unmount user-specific UI state, including drafts/dialogs. Focus, visibility return, page-show and SDK readiness revalidate the session. A BroadcastChannel contains only a change signal. An in-flight response from an unmounted account cannot repopulate its state. Ordinary save failures keep drafts and permit retry; server failures never show success. Failed logout remains visible and retryable.

Where BroadcastChannel is unavailable, focus/visibility checks and the server account guard still apply. The SDK ready signal is independent of authentication so browsing remains available when sign-in is unconfigured.

## API and stored settings

| Endpoint | Behavior |
| --- | --- |
| `POST /auth/telegram` | `{init_data}` exchange; requires configured token, Origin and `X-Kurs-Request: 1` |
| `GET /auth/me` | Current session/user; 401 when absent/expired |
| `POST /auth/logout` | Revoke current session and clear cookie |
| `GET /notifications/options` | Supported currencies and non-synthetic bank coverage; not a source approval |
| `GET`, `PUT /notifications/preferences` | Read/replace explicit preference fields |
| `GET`, `POST /notifications/rules` | Owner-only list/create; creation requires UUID `Idempotency-Key` |
| `GET`, `PUT`, `DELETE /notifications/rules/{uuid}` | Owner-only read/replace/delete; update `paused` to pause/resume |

Every notification endpoint requires a live session. Ownership comes exclusively from that session and every rule query scopes by owner. Unknown/cross-user rule IDs produce the same 404. Extra request fields (including ownership, timestamps and rule IDs) are rejected. Errors use `detail`; 422 validation errors may include field/message entries without inputs. 401 means absent/expired session; 403 means origin/CSRF rejection; 409 means changed account or an idempotency conflict; 503 means unavailable configuration/database.

Preferences: `daily_enabled` and `conditional_enabled` default false and are independent in all four combinations; `digest_currencies` is a distinct, non-empty list from USD/EUR/RUB/GBP/CHF/JPY/KZT/CNY; `delivery_time` is local `HH:MM`; `timezone` is a valid IANA zone, default Asia/Tashkent. One Save button persists both independent choices and delivery fields. Empty currency selections cannot be saved. Timezone is validated on the server.

Explicit editable rule fields: `currency`, `direction` (`Sotaman`/`Sotib olaman`), `bank_id` (null means any eligible covered bank), `operator` (`gte`/`lte`), `target` (positive plain decimal string), `recurring`, `paused`. Targets use NUMERIC(38,18), with up to 20 integral and 18 fractional digits; exponent notation, binary JSON numbers, non-finite/zero/negative values and excess precision are rejected, never rounded. Stored creation/update timestamps are returned. Selected banks must be real supported observation coverage for the currency; public eligibility must still be applied during future evaluation. No percentage rules or synthetic bank subscriptions exist.

Create retries serialize per user and persist a `(user, UUID save key, request hash, rule ID)` receipt atomically with the rule. Same-key/same-body retries return the existing rule; changed bodies return 409. Receipts survive deletion so a delayed retry cannot resurrect a rule. The editor retains its key while retrying the same draft and changes it after editing. Rule saves never enable the master switch; disabling it never deletes or pauses rules.

## Delivery boundary and next milestone

The session response always says `delivery.status=not_activated` and `messaging_permission=unverified`. Preferences express desired behavior, independently of delivery capability. Authentication alone does not establish permission or bot reachability; even signed `allows_write_to_pm` is deliberately not recorded as verified delivery in this build.

Next: explicit bot-message onboarding (bot start and/or Telegram's documented `requestWriteAccess`, with appropriate server-observed evidence), permission/revocation handling, threshold evaluation using current eligible sources, one-time consumption/recurring re-arm semantics, daily scheduling in the saved timezone (including DST policy), durable jobs/outbox, delivery deduplication, retries and blocked-bot handling. Verify real Telegram WebViews/devices before activation. No send-test button, broadcast, webhook registration or scheduler is included here.

## Isolated verification

```powershell
.venv/Scripts/python.exe -m pytest tests -q
npm.cmd --prefix frontend run typecheck
npm.cmd --prefix frontend test
npm.cmd --prefix frontend run build
npm.cmd --prefix frontend run build:connected
npm.cmd --prefix frontend run test:auth
# Existing suites require normal local services 5173/5174/5175/8000:
.venv/Scripts/python.exe -m kurs.cli demo
npm.cmd --prefix frontend run test:browser
```

`test:auth` generates an ephemeral test-only signing secret, starts `tests/browser_server.py` on loopback 8001 and the ordinary connected UI on 5177. It creates/resets only the dedicated `kurs_auth_browser_test` PostgreSQL database. No test endpoints or bypass are added to the normal backend. The frontend test mode changes only API routing; it cannot authorize a request. Playwright signs synthetic initData and supplies a browser `Telegram.WebApp` object; the server verifies it through the real production verifier. The official SDK download is stubbed in this harness. Test traces are disabled to avoid recording signed bodies/session credentials. No authenticated test user is created in the regular database.

Automated signed-payload verification, desktop-browser simulation and actual Telegram WebView testing are separate evidence. This milestone has **not** been verified with real Telegram-signed launch data or a Telegram WebView: a real bot token and configured HTTPS Mini App entry are unavailable. Do not create a bot or share secrets in chat to run isolated tests.
