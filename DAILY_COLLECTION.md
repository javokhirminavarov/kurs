# Daily collection and public comparisons

This supersedes the limited-bank and frequent-polling plans.

QulayKurs lists **29 banks**, inspected 3 December 2026. The captured roster is
`research/qulaykurs-banks.json`. `kurs/bank_catalog.json` maps every bank to an
official page/feed and known conditions. Captured responses and hashes are in
`research/evidence/daily-review/`.

The existing Railway collector runs `python -m kurs.daily` at **09:00 Asia/Tashkent**,
cron **`0 4 * * *` UTC**, restart policy **NEVER**. It collects all banks plus CBU,
publishes one public snapshot, and exits. Per-day idempotency and PostgreSQL locks
prevent duplicate requests on restart. A failed bank does not block the others.
Legacy frequent-collection CLI commands are retired.

Only the collector uses `KURS_ALLOW_LIVE=1`; web and notification worker retain
`KURS_ALLOW_LIVE=0`. Web and worker notification delivery is now **live** for
explicit opt-ins; collector delivery remains disabled. See [NOTIFICATIONS.md](NOTIFICATIONS.md).
No local
services, production test fixtures, additional services or infrastructure.

Owner authorization replaces prototype publication holds. Product, unit and scope
decisions follow official page labels and rendering code. Bank permission,
endorsement or partnership is not claimed. Attribution and conditions remain visible.
Cash prices are UZS per foreign unit: Sotaman uses bank buy, Sotib olaman uses bank
sell. BRB, Hamkor, SQB and Ipak Yuli monetary subunits are divided by 100 independently
of foreign-currency nominal. Zero, blank and n/a mean an unavailable side.

Known conditions:

- Openbank publishes app conversion; display it outside cash-rate rankings.
- Davr office rates are dated **23 November 2026** and shown as outdated.
- Universalbank explicitly marks EUR/RUB stale; preserve those flags and dates.
- KDB has no RUB sides; Ipoteka and Ziraat publish no RUB office quote here.
- Poytaxt means **Tashkent**, Universal means **head office**. Aloqa/MK/Anor general
  published tables may differ by region. Hamkor uses the base tier, not >=10,000 USD.

Retrieval, source effective time and publication time remain separate. Explicit
effective-from fields (e.g. Xalq DATE_BEGIN) may predate the check and are never
relabeled as today's bank update. Daily dated tables must match the check's local
date. Offset-free Uzbekistan bank times use Asia/Tashkent with raw text preserved.
Unknown source times stay unknown.

Successful checks stay eligible until the next 09:00 check plus 30 minutes to
finish collection. A failed/suspended source is excluded immediately, including
reads of older snapshots; retained values are labeled outdated. CBU stays separate
from commercial rankings.

Focused checks cover every captured adapter, units, direction, dates, daily expiry,
failure exclusion and restart idempotency. Database and Docker checks run in the
existing isolated GitHub Actions PG17/PG18 workflow. The approved layout and CSS
remain intact. COLLECTION.md and FRESH_COLLECTION.md are historical pilot evidence.
