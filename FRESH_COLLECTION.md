# Fresh Railway pilot — 3 December 2026

This milestone adds a bounded collector, publishes CBU references, and keeps
commercial observations private to research. No commercial approval, notification
delivery, authentication, webhook, preference or visual-design change is authorized
by a successful collection. Operational instructions are in [COLLECTION.md](COLLECTION.md).

## Current source decisions

| Source | Verified technical facts | Remaining assumptions / exact comparison decisions | Published access and reuse evidence | Public outcome |
| --- | --- | --- | --- | --- |
| [CBU](https://cbu.uz/uz/arkhiv-kursov-valyut/veb-masteram/) | Official documentation defines JSON retrieval, currency, nominal, rate and effective date. Fresh Railway capture has 74 currencies, including non-unit nominals; exact division is retained. Reference values have no buy/sell sides. | No executable-bank-offer interpretation is valid. Retrieval freshness and the official effective date are separate; collection does not prove a bank intraday update. | The developer page expressly describes automated retrieval and use in software/websites. Fresh robots inspection allows the selected path; no numeric crawl interval was published there. | Published as separate references only, under the existing reference policy; never ranked. |
| [InfinBank](https://www.infinbank.com/uz/private/exchange-rates/) | Fresh HTML explicitly separates exchange-office, app and ATM rows; the adapter selects the six-currency office row. No quote timestamp or nominal field is supplied. RUB/JPY trigger the existing wide-spread review. | One foreign unit remains an inference. Approve the unit basis and bank-publication geography, decide how to represent unknown quote-update time, and review the RUB/JPY hold. The office product label itself is already established by the official page; no correspondence is needed to establish that label. No branch execution/stock guarantee follows. | Fresh robots allows the selected path. The footer requires attribution and prefers Uzbek text when translations conflict. The scope of permission for KursXabar's commercial redistribution remains unverified. | Research only: distribution/product/unit/geography approval flags remain unchanged. |
| [OFB](https://ofb.uz/kursy-valyut) | Fresh table gives explicit one-unit currency labels and a 3 December effective date, with six currencies. The page says rates are informational and can change during the day. RUB/JPY remain flagged. | Unit and displayed date are verified and do not need bank correspondence. Decide whether the existing office-product classification is supported sufficiently for the intended comparison, approve bank-publication scope, choose date-only freshness handling, and review the wide spreads. The separate page-update clock is not accepted as a quote time. | Fresh robots allows the path. The site identifies itself as in test mode. No explicit third-party commercial redistribution permission was found in the inspected page. | Research only; its disclaimer is retained in the decision evidence. No mobile-app quote substitution. |
| [Kapitalbank](https://kapitalbank.uz/personal/exchange-rate) | The inspected official rendered page separates branch/app/ATM products and has an attribution footer. Railway's fresh robots request returned HTTP 403 with a Cloudflare challenge; no rate request was made after that response. | Restore normal authorized automated access before a fresh Railway parser verdict. Historical adapter assumptions about one-unit nominal and offset-free `lastUpdate` remain unresolved. Current bank-page labels establish product separation, but cannot substitute for this pilot's missing capture. Review geographic scope and eligibility after fresh evidence. | The published footer requires a website link when copying material. That condition is verified; the intended commercial-reuse scope still needs a documented decision. Cached robots allowance is not used to override the fresh challenge. | Collection held and no fresh quote published. No challenge bypass, user-agent spoofing, alternate product or proxy workaround. |

Robots rules are access guidance, not distribution approval. A documented operator
decision may use sufficient official documentation; bank correspondence is only
needed where the missing fact or permission cannot otherwise be established.
Public comparison still requires explicit, versioned source-policy decisions for
distribution, product, units and geography. Do not switch broad flags to populate
the interface. For a limited launch, consider USD/EUR separately from reviewed
wide-spread currencies. No source gains a branch guarantee from this pilot.

## Verification and operational boundaries

Application release: `122ab32a3fd913a2b660db84ca5a79289d708da7`.
[CI run 47079217879](https://github.com/javokhirminavarov/kurs/actions/runs/47079217879)
passed all four jobs: PostgreSQL 18/17 regressions and Docker image smoke tests.
Each regression matrix entry passed 208 backend/research tests plus frontend
tests, typechecking and both frontend builds. The first release `64cb281` was
also verified before deployment; `122ab32` adds a process deadline for database
outages and graceful-stop coverage without changing parsers or the schema.

The subsequent main-branch handover run exposed a pre-existing Docker smoke-test
race: `pg_isready` accepted the temporary initialization server before the test
database existed. The test setup now waits for a successful TCP query to the
intended disposable database. This changes only CI setup, not application code
or the pinned production release. No local database or container was started.

Verified release deployments:

| Service | Deployment | Revision |
| --- | --- | --- |
| Web | `96ecb504-1049-43e7-a90d-91d23410aa97` | `122ab32` |
| Notification worker | `f1d0e304-24de-4e90-a710-ca12aa0d09fa` | `122ab32` |
| Collector, resumed pilot | `e98e4f4b-239a-4821-b0cf-1fb082bb8a98` | `122ab32` |
| Collector, disabled status-only exit | `c329bd87-9622-4913-a3fc-442acc8e19a4` | `122ab32` |

The pilot began on `64cb281` and resumed on `122ab32` with the same persisted ID,
original deadline and completed-cycle counters. It did not repeat first-cycle
requests. The pilot's `revision` field records its initialization revision;
deployment history records the resumed process revision.

The initial production database had one account, one saved preference record,
one alert rule and one webhook receipt, but no catalog, quotes or snapshots.
The reviewed metadata-only seed added 35 registry records and four existing
sources; it imported no historical cycle, user, branch fixture or synthetic quote.
Existing source policies are immutable; initialization never replaces one.

Application and database/container verification runs only in isolated GitHub
Actions on PostgreSQL 18 and 17. The workplace PC ran offline tests and editing
only. Public research routes, research snapshot-ID bypasses, source histories and
unapproved commercial observations remain unavailable. CBU is published through
the existing reference endpoint and connected UI component.

The bounded pilot uses two cycles for each accessible source, with CBU at least
3600 seconds apart and InfinBank/OFB at least 600 seconds apart. Kapitalbank is
excluded after the access challenge. Exact completed counts and time windows are
recorded in the final handover and PostgreSQL collector report. Raw responses,
original values, parser version, review reasons and retrieval times remain in
PostgreSQL; fresh commercial quote payloads are not added to this public repository.

Recurring collection remains a separate authorization. If authorized, retain
the four-source allowlist, current intervals (CBU 3600, Kapitalbank 300,
InfinBank/OFB 600 seconds), source suspensions, retry/backoff and schema gates.
Kapitalbank must stay off until its access issue is resolved normally. The three
accessible sources would make at most 13 scheduled rate requests/hour before
retries; all four would make 25/hour. Real costs depend on response sizes,
database retention and runtime metrics. Bound retries, monitor stale heartbeats
and storage growth, and plan a reviewed retention policy before continuous use.
The current entry point deliberately ends its cycle budget; a future recurring
mode must maintain each source's schedule independently. Re-running a completed
pilot ID performs no collection and is not a recurring configuration.
No cron, larger plan, additional bank coverage, map or notifications are enabled.

## Completed pilot results

Pilot `fresh-20261203` ran in Railway service `kursxabar-collector`
(`f5eada82-5b69-4a45-b82f-16e7cf21e67d`). Its durable state is `complete`, with
no pending publication or error. All times below are UTC on 3 December 2026;
Tashkent is UTC+5.

- Pilot start: **09:42:21.901369**; completion: **10:42:26.455803**.
- Wall-clock pilot duration, including the verified release restart:
  **1 hour 4.554434 seconds**.
- Actual quote-retrieval window: **09:42:22.385499–10:42:26.200238**,
  or **1 hour 3.814739 seconds**.
- **Six rate GETs**, all HTTP 200, with no retries: two source cycles each for
  CBU, InfinBank and OFB. **Four separate robots GETs**, including Kapitalbank's
  403, make **ten official-source HTTP requests from Railway** in this pilot.
  These counts exclude application health checks and external browser research.
- Access inspection began at **09:40:17.998555**, before any rate request.

| Source | Successful cycles / rate requests | Stored observations | First → last quote retrieval (UTC) | Result |
| --- | --- | --- | --- | --- |
| CBU | 2 / 2 | 148 (74 currencies twice) | 09:42:22.385499 → 10:42:26.200238 | Published references; identical response and normalized prices in both cycles. |
| InfinBank | 2 / 2 | 12 (6 currencies twice) | 09:42:23.671296 → 09:52:25.923470 | Private research; HTML changed, normalized prices did not. |
| OFB | 2 / 2 | 12 (6 currencies twice) | 09:42:25.594108 → 09:52:28.104937 | Private research; HTML changed, normalized prices did not. |
| Kapitalbank | 0 / 0 | 0 | No quote retrieval | Fresh robots access challenge; held without bypass. |

The six runs produced **172 observations** and **three research/public snapshot
pairs**. Each collected source has one initial price-state baseline, with no
subsequent price change. No parser correction was needed. This is evidence of
current collection feasibility for three sources, not long-term reliability or
a successful four-source pilot.

The final CBU references expire at **16:42:26.200238 UTC**. InfinBank remains
expired at **10:12:25.923470** and OFB at **10:22:28.104937**: final CBU publication
did not renew their retrieval times or expiry. The database audit found zero
future retrieval times, zero numeric/payload mismatches, and only parser
`core-1.0`. Original values, original nominal or its absence, date precision,
review reasons, response hashes and bytes remain durable in PostgreSQL.

## Public result and preservation checks

The [public app](https://kursxabar-web-production.up.railway.app) now receives
74 fresh CBU reference currencies through `/api/reference-rates`. Its existing
reference card selects USD/EUR/RUB and the selected currency, labels them as
references rather than offers, and displays the effective date and retrieval
time. At handover USD is 12045.97, EUR 13092.76 and RUB 145.29 UZS per unit,
effective **03.12.2026**, retrieved **15:42:26 Tashkent**. Non-unit checks include
IDR 6.55 / 10 = **0.655**, IRR 0.06 / 10 = **0.006**, and VND 4.59 / 10 = **0.459**.
With recurring collection off, the reference card will explicitly become stale
after its six-hour retrieval TTL; that does not change the official effective date.

Production verification returned readiness 200 on migration 007, reference 200,
comparison 200 with **zero commercial offers**, and a public snapshot with zero
bank observations. Research mode returned 422, direct research snapshot-ID
access returned 404, source-run history returned 404, and unauthenticated account
access returned 401. The connected frontend code and approved design were not
changed. Browser automation was unavailable, so this handover verifies the live
API and existing frontend contract, not a fresh visual screenshot or interactive
Telegram sign-in.

The one existing account remains; preference, alert-rule, bot-destination and
source-policy row fingerprints match the pre-collection baseline. The webhook
still points to `/api/telegram/webhook` for `KursXabar_bot`, with no pending updates
or reported error. The notification worker is fresh and disabled. Web and worker
retain `KURS_ALLOW_LIVE=0`. Production has zero delivery attempts, synthetic sources
or imported branch fixtures, and every ingestion attempt has origin `live`.
No outbound Telegram message was sent; verification used only bot identity and
webhook-info reads. No workplace application service was started.

After completion, the collector was redeployed with `KURS_ALLOW_LIVE=0`, delivery
disabled, command `python -m kurs.collector --pilot fresh-20261203 --status`,
restart policy NEVER and no cron. It printed the completed report and its VM
stopped at **10:43:33.108752 UTC**. It has no Telegram credentials, public domain
or persistent filesystem volume. Recurring collection is off.

An automatic approval check rejected the proposed temporary worker scale-to-zero.
The rollout instead retained the disabled worker's schema gate and used a rolling
update to the verified revision; the worker's current heartbeat is healthy.

## Measured resource impact

Railway's collector window **09:42:21–10:43:33 UTC** reported average CPU
**0.00424 vCPU** (peak **0.03900**) and average memory **49.04 MB** (peak
**110.65 MB**, including startup/redeployment). The retained nine unique raw
bodies total **1,563,408 uncompressed bytes** and the raw-body table including
indexes/TOAST occupies **679,936 bytes**. This is not the whole database footprint;
observations, snapshots and indexes add storage. Identical CBU bodies deduplicated.

For a separately authorized recurring service, start with one replica and the
same per-source intervals and locks. The accessible three-source schedule is
13 rate requests/hour before retries; retain Kapitalbank's hold. Expect a small
resident collector footprint based on this pilot, but budget growing PostgreSQL
storage for changed HTML, observations and snapshots and measure it over a longer
trial before setting retention or making reliability claims. No plan change is
recommended on the strength of this short pilot alone.

Detailed private evidence is retained locally in `.local/fresh-pilot-final.json`
and durably in the production collection, ingestion, raw-body and snapshot tables.
Fresh commercial payloads are deliberately absent from this public repository.
