# Kurs frontend

The approved emerald/navy React + TypeScript design now has two isolated data modes. The standalone prototype remains independently runnable. Source approvals, policy rules and research evidence are unchanged.

## Workplace development

Follow [the root workflow](../README.md#workplace-development-workflow) and
[AGENTS.md](../AGENTS.md). Local editing, unit tests, type checking and builds are
allowed. API/frontend servers, PostgreSQL, containers and workers require an
explicit request; application runtime and persistent data stay on Railway.
Database/container and browser integration use isolated GitHub Actions resources,
never production credentials or fixtures loaded into production.

The `dev*`, `test:browser` and `test:auth` npm commands are guarded. Exceptional
local execution requires explicit permission plus `KURS_ALLOW_LOCAL_SERVICES=1`.
No background processes may remain after a task. The current CI workflow runs
unit/type/build and database/container tests; it does not yet automate the legacy
Windows/Edge browser suite. Preserve its evidence without claiming a new run.

Development configuration chooses the mode at build/startup. `.env.connected` sets `VITE_DATA_MODE=connected` and `VITE_API_MODE=public`; `.env.synthetic` selects `synthetic`. `dev:research` optionally runs the restricted research view on 5176. No client-side credential is needed. Vite proxies `/api` to the fixed loopback backend. The backend does not enable broad CORS.

## Data and product behavior

### Rates-first connected screen (4 December 2026)

Kurslar shows both unit rates in UZS, with independent server-selected best-rate
ties. Bank oladi sorts eligible buying quotes highest first; Bank sotadi sorts
eligible selling quotes lowest first. Retained excluded quotes remain labelled
and follow eligible offers; missing sides sort last. Bank IDs break ties. The
separate `kurs.rates-sort.v1` browser preference remembers only this sort choice.

The existing comparison API supplies both sides: request amount 1, then pin the
opposite direction to its `snapshot_id`. Both responses must succeed before the
table appears; the earliest expiry governs refresh. The calculator also pins to
that displayed snapshot. No API, schema, source approval or monetary calculation
changes were needed. CBU references remain separate.

Hisoblash opens the existing calculator in a scrollable modal sheet. First open
uses the table currency and sort direction; subsequent opens retain session
inputs. Close, Escape and Telegram BackButton dismiss the topmost sheet and
restore focus. Safe-area CSS and visual-viewport resizing accommodate the keyboard.
Request identity also gates enable transitions, so reopening cannot revive an
old response. Physical keyboard/Telegram WebView verification remains distinct
from the simulated viewport and Telegram SDK tests.

`e2e-map/rates.spec.ts` runs in the existing isolated CI browser job, including
320/360/390px screenshots, sorting, missing sides, ties, exclusions, exact totals,
currency/input changes, partial failures, sheet retention and BackButton nesting.
No local server or production test database is used.

- **Demo:** existing seven banks, eight invented branches, schematic map, separate invented CBU values, and simulated notifications. Only `kurs.frontend-demo.v1` stores settings. Both notification switches and the full rule lifecycle still work independently. The development scenario panel remains demo-only.
- **Connected rates:** `/currencies`, `/compare`, and `/reference-rates`. The server supplies eligibility, sorting, tied winners, exact decimal totals, displayed totals, differences, coverage and snapshot metadata. Search only filters rows; it cannot change the winner or difference basis. Connected code formats strings without calculating monetary values with binary floats. Source sheets distinguish retrieval, publication and expiry; publication time remains unknown when absent.
- **Freshness and failures:** input-key gating removes previous totals during the same render that inputs change. AbortController plus disposed-request guards prevent out-of-order writes. The next server expiry schedules a conservative refresh, with request duration subtracted to account for time in flight. A maximum 60-second refresh also picks up new snapshots; focus, pageshow and visibility return revalidate. Refresh and failures clear old results. There is no persisted quote cache or fallback.
- **Real-source restrictions:** public and research remain ineligible for all current real commercial sources. Empty comparisons and excluded banks are shown without endorsed recommendations. December 1 captures remain historical. No live collection was performed in this milestone. Synthetic API mode does not fetch real branches or CBU records.
- **Connected branches:** actual `/branches?city=...&bank=...` filters, source names/addresses, review status, published hours and preserved unknowns. The unfiltered API supplies filter choices, including an all-cities option that retains unknown-city candidates. A result opens its bank's candidates, and returning preserves calculator inputs. The map is unavailable; no pins, guessed coordinates, routes, open-now, stocks or branch-specific prices are invented.
- **Connected notifications:** the approved two-panel screen remains. Daily summaries and conditional alerts are independently represented, both off and disabled pending Telegram authentication. No demo settings are read, written or migrated, and no subscription endpoints exist.

Technical fields remain in network responses and backend `/docs`, `/sources`, and `/snapshots/latest?mode=research`. Snapshot IDs and policy flags are not rendered in product screens. Research responses are for local inspection only.

## Validate

```powershell
npm.cmd --prefix frontend run typecheck
npm.cmd --prefix frontend test
npm.cmd --prefix frontend run build
npm.cmd --prefix frontend run build:connected
# Service-backed integration runs in isolated GitHub Actions.
```

Playwright uses installed Microsoft Edge (`channel: msedge`). On a different machine, use an installed browser or install Playwright Chromium and remove the channel setting. Tests fail if the expected backend/data are absent; there is no skip or fallback. Database tests reset only the explicitly suffixed `kurs_test` database, never the application database.

`e2e/connected.spec.ts` verifies actual local FastAPI/PostgreSQL fractional calculations, ties, search, direction, empty public eligibility, branch filters and unknowns. Additional browser transport faults inject delayed/out-of-order responses, short expiry and outage into otherwise real API responses. Backend PostgreSQL integration tests independently verify actual expiry, missing sides and partial ingestion failures without refreshing stale observations. Storage isolation and inactive notification controls are exercised in the browser. Original prototype interaction, contrast, focus, responsive layout and notification tests remain.

The connected build contains no prototype entry, fixtures, settings store, scenario panel or screenshot gallery. `dist-connected/` needs a same-origin `/api` reverse proxy outside Vite. No hosting is configured.

## Review artifacts and limitations

[Connected gallery](http://127.0.0.1:5174/review/connected.html), [demo gallery](http://127.0.0.1:5173/review/index.html), screenshots under `review/connected/`, and preserved approved captures under `review/approved/`. Tests cover 360×800, 390×844 and 1440×1000. Full-page mobile images hide fixed navigation only for capture; viewport images retain it. All 24 regenerated demo captures matched the approved PNGs byte-for-byte.

The interface reuses `src/ui.tsx` and approved `src/styles.css`. `src/data/types.ts` defines typed providers/contracts; `data/demo.ts` accesses fixtures, `data/backend.ts` accesses the API, `data/useRemote.ts` owns request lifecycle, and `data/decimal.ts` formats connected decimals. Separate entry modules keep prototype fixtures and simulated settings out of connected builds.

No real map provider, rule evaluation or message delivery exists yet. Telegram identity and durable preferences/rules are implemented; actual Telegram WebView verification still needs real configuration. Physical-device and Telegram WebView testing remain for that milestone. Ordinary published hours are displayed as unverified evidence, not an opening guarantee. Real bank names may be longer than demo names, so connected rows wrap them. This is the only row-layout adjustment; the original visual system remains intact.

## Account browser verification

In an explicitly authorized isolated integration environment, run `npm.cmd --prefix frontend run test:auth` for isolated signed-payload browser tests at 360px, 390px and desktop width. The harness uses real PostgreSQL (`kurs_auth_browser_test`), ephemeral signing credentials, and the normal verifier; it has no normal-backend authentication bypass. The SDK object is simulated, so this is not actual Telegram WebView verification. Authenticated screenshots are in `review/auth/`. [Full setup, storage and security design](../AUTHENTICATION.md).
