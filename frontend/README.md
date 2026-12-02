# Kurs frontend

The approved emerald/navy React + TypeScript design now has two isolated data modes. The standalone prototype remains independently runnable. Source approvals, policy rules and research evidence are unchanged.

## Run locally

From the repository root, use separate terminals:

```powershell
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run dev             # demo: http://127.0.0.1:5173
npm.cmd --prefix frontend run dev:connected   # API public policy: http://127.0.0.1:5174
npm.cmd --prefix frontend run dev:synthetic   # API synthetic: http://127.0.0.1:5175
```

Only demo works without PostgreSQL. Connected modes require the API on `127.0.0.1:8000`. Database, migrations, imports and backend startup are documented in [the root README](../README.md). Synthetic comparisons require `.venv/Scripts/python.exe -m kurs.cli demo`; they expire after 15 minutes. Run it again to prepare a fresh synthetic snapshot. No automatic collection or synthetic refresh runs in the frontend.

All Vite scripts bind loopback and use strict ports. Use `npm` on non-Windows systems. Stop foreground servers with Ctrl+C.

Development configuration chooses the mode at build/startup. `.env.connected` sets `VITE_DATA_MODE=connected` and `VITE_API_MODE=public`; `.env.synthetic` selects `synthetic`. `dev:research` optionally runs the restricted research view on 5176. No client-side credential is needed. Vite proxies `/api` to the fixed loopback backend. The backend does not enable broad CORS.

## Data and product behavior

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
.venv/Scripts/python.exe -m pytest tests -q
# Keep API and ports 5173, 5174, 5175 running:
.venv/Scripts/python.exe -m kurs.cli demo
npm.cmd --prefix frontend run test:browser
# Independent frontend-only regression:
npm.cmd --prefix frontend run test:browser -- prototype.spec.ts
```

Playwright uses installed Microsoft Edge (`channel: msedge`). On a different machine, use an installed browser or install Playwright Chromium and remove the channel setting. Tests fail if the expected backend/data are absent; there is no skip or fallback. Database tests reset only the explicitly suffixed `kurs_test` database, never the application database.

`e2e/connected.spec.ts` verifies actual local FastAPI/PostgreSQL fractional calculations, ties, search, direction, empty public eligibility, branch filters and unknowns. Additional browser transport faults inject delayed/out-of-order responses, short expiry and outage into otherwise real API responses. Backend PostgreSQL integration tests independently verify actual expiry, missing sides and partial ingestion failures without refreshing stale observations. Storage isolation and inactive notification controls are exercised in the browser. Original prototype interaction, contrast, focus, responsive layout and notification tests remain.

The connected build contains no prototype entry, fixtures, settings store, scenario panel or screenshot gallery. `dist-connected/` needs a same-origin `/api` reverse proxy outside Vite. No hosting is configured.

## Review artifacts and limitations

[Connected gallery](http://127.0.0.1:5174/review/connected.html), [demo gallery](http://127.0.0.1:5173/review/index.html), screenshots under `review/connected/`, and preserved approved captures under `review/approved/`. Tests cover 360×800, 390×844 and 1440×1000. Full-page mobile images hide fixed navigation only for capture; viewport images retain it. All 24 regenerated demo captures matched the approved PNGs byte-for-byte.

The interface reuses `src/ui.tsx` and approved `src/styles.css`. `src/data/types.ts` defines typed providers/contracts; `data/demo.ts` accesses fixtures, `data/backend.ts` accesses the API, `data/useRemote.ts` owns request lifecycle, and `data/decimal.ts` formats connected decimals. Separate entry modules keep prototype fixtures and simulated settings out of connected builds.

No real map provider, rule evaluation or message delivery exists yet. Telegram identity and durable preferences/rules are implemented; actual Telegram WebView verification still needs real configuration. Physical-device and Telegram WebView testing remain for that milestone. Ordinary published hours are displayed as unverified evidence, not an opening guarantee. Real bank names may be longer than demo names, so connected rows wrap them. This is the only row-layout adjustment; the original visual system remains intact.

## Account browser verification

Run `npm.cmd --prefix frontend run test:auth` for isolated signed-payload browser tests at 360px, 390px and desktop width. The harness uses real PostgreSQL (`kurs_auth_browser_test`), ephemeral signing credentials, and the normal verifier; it has no normal-backend authentication bypass. The SDK object is simulated, so this is not actual Telegram WebView verification. Authenticated screenshots are in `review/auth/`. [Full setup, storage and security design](../AUTHENTICATION.md).
