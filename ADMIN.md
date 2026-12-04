# KursXabar statistics and support

The Mini App header exposes **Admin** only when `/auth/me` reports an authorized
server session. The panel has exactly **Statistika** and **Xabarlar**. **Adminga
yozish** opens the user's private conversation without adding a navigation tab.

## Required configuration

Set `KURS_ADMIN_TELEGRAM_IDS` on the Railway **web/API** service to a comma-separated
list of the owner's verified numeric Telegram user IDs. No default, username,
first-user rule or browser flag grants access. Empty/malformed configuration denies
all admin access. Every admin endpoint checks the database session and current
allowlist; writes also require the existing origin, CSRF and account checks.
`KURS_ANALYTICS_TEST_TELEGRAM_IDS` optionally excludes known numeric test accounts.
Admins and these test identities are excluded from metrics, including bot arrivals.
Neither setting changes notification consent, source approvals or delivery mode.

The existing `KURS_TELEGRAM_BOT_USERNAME` supplies links. Creating code `spring`
produces `https://t.me/<bot>?start=c_spring` and
`https://t.me/<bot>?startapp=c_spring`. The latter uses the configured Telegram Main
Mini App. Only recognized, case-sensitive codes are attributed. Mini App
`start_param` is read only after the existing Telegram HMAC verification, never
from URL parameters or `initDataUnsafe`.

## Metric definitions

- Today, 7 and 30 days include the current partial day, using Asia/Tashkent
  midnight through the server's current time (exclusive end).
- New users are first successful Mini App registrations in the period. Bot-only
  users are arrivals, not registered users. Existing registration timestamps remain
  usable; historical interactions are never synthesized.
- Active means a distinct authenticated user with a new verified Telegram launch
  or an explicit interaction. Replayed launch data, cookie/session refresh, renders,
  background fetches, support read acknowledgments and polling are not activity.
  Browsing rates with a reused launch and no action is therefore not newly active.
- Returning means active in the period and registered before its start.
- Meaningful actions: bank details opened, successful calculator response with
  eligible offers, map tab opened, or a notification preference changing off→on.
- Feature totals and distinct users are separate. Calculation/notification/support
  success is recorded on the backend; map/bank/directions are client-reported taps,
  not proof that an external map finished loading. Editing calculator inputs can
  yield multiple successful calculations. Auto-refreshes don't create them.
- Opt-in cards are current saved preference totals, not period opt-ins, reachable
  bot users, deliveries or reads. Enabling both switches in one save is one action.
- Bot starts/block/unblock use Telegram update IDs and newly stored identity/kind
  columns on existing webhook receipts. Earlier receipts lack that information and
  are not backfilled. Delivery counts reuse public delivery attempts; retry and
  uncertain outcomes are separate. Dry runs and synthetic delivery are excluded.

First source is immutable, including unknown/unattributed sources. A recognized
bot start before registration preserves acquisition into the app; an existing
registered user is never relabeled as acquired by a later campaign. A subsequent
app launch without a start parameter inherits the latest observed bot campaign
start within 30 days, only as a visit. A later unknown bot start clears the carried
visit context. An explicit unknown start parameter never inherits a campaign.
Previously known bot identities without attribution remain unknown rather than
being relabeled by a new campaign. All arrival times are server receipt times.

Campaign arrivals count distinct Telegram identities separately per bot and app;
they are not additive across channels or campaigns. Links can be shared, so these
are attributed arrivals, not evidence of paid clicks. The selected-period acquired
cohort is users registered during that period whose immutable first campaign matches.
Activation is that cohort's users with a meaningful action after registration and
before report time divided by the cohort size. Empty denominators display `—`.
Spend is optional, manually entered campaign-lifetime spend with one currency.
CPA divides it by lifetime acquired users, explicitly distinct from period counts.
No cross-currency totals, impressions, automatic ad spend, or Telegram Ads integration.

## Data and operational boundaries

Migration `009_admin_support.sql` records the real tracking start timestamp when
applied by the API pre-deploy step. It adds only campaign/source/arrival tables,
payload-free allowlisted events and support tables. Event rows contain a user FK,
kind, UUID retry key and server timestamp; no support text, amounts, coordinates,
tokens or raw initData. Campaign arrivals use update IDs or one-way launch digests
for retry deduplication. Unknown campaign strings are not stored. Analytics writes
use savepoints and a short timeout; database failures do not undo normal actions.
Reports use indexed date predicates, 30-day bounds, repeatable-read snapshots, and
20-row campaign / 30-row conversation / 50-message pagination. Lifetime acquisition
and current consent counts are explicitly lifetime/current indexed data.

Support messages are plain text (1–2,000 characters), rendered as React text.
User limits: 5/minute and 20/hour; admins: 20/minute and 120/hour. Sender locks and
unique request keys make concurrent/retried writes idempotent. Read markers only
advance through a message in that conversation, preserving concurrently arriving
unread replies. One shared admin read marker is intentional for this small inbox.
New user messages reopen resolved threads. No attachments, live chat or bot replies.

## Verification and rollout

Use local pure tests/builds only. `tests/test_admin.py` database cases and
`frontend/e2e-map/admin.spec.ts` run in disposable GitHub Actions alongside existing
regressions and Docker smoke tests. Never use production credentials or fixtures.

Railway was pinned to an older commit when work began. After CI and owner-ID
configuration, deploy the exact release revision to web and matching worker/cron
services. API pre-deploy owns migration; exact schema gating requires matching
revisions before worker scheduling resumes. Preserve schedules, live collection,
delivery settings and source approvals. Do not send test notifications.
