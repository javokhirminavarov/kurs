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

Campaigns are managed in Telegram Ads, not in this admin panel. The campaign API
and table are read-only. A valid previously unseen code from
`https://t.me/KursXabar_bot?start=<code>` or
`https://t.me/KursXabar_bot?startapp=<code>` is recorded automatically with no
registration or allowlist. The exact case-sensitive code is the displayed label;
Telegram's campaign title is unavailable. No prefix is stripped or added.
Codes use 1–64 ASCII letters, digits, underscores or hyphens (the common
[bot-link format](https://core.telegram.org/bots/features#deep-linking)). Functional
`notifications` parameters are excluded, including case variants. Invalid codes
are not stored. Mini App `start_param` is read only after Telegram HMAC verification,
never from URL parameters or `initDataUnsafe`. Labels are rendered as React text.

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

First source is immutable, including unknown/unattributed sources. A valid tagged
bot start before registration preserves acquisition into the app; an existing
registered user is never relabeled as acquired by a later campaign. A subsequent
app launch without a start parameter inherits the latest observed bot campaign
start within 30 days, only as a visit. A later untagged, invalid or functional bot
start clears the carried visit context, but never the original acquisition.
An explicit invalid or functional app parameter never inherits a campaign.
Previously known bot identities without attribution remain unknown rather than
being relabeled by a new campaign. All arrival times are server receipt times.

The campaign table shows six metrics:

- Distinct bot starters in the selected period.
- Distinct Mini App visitors in the selected period, including the established
  30-day bot-to-app carryover for app launches with no parameter.
- Newly acquired users: Mini App registrations in the selected period whose
  immutable first acquisition code matches. Bot-only identities are arrivals.
- Returning users: identities already known to the bot or app before a later
  arrival through that code, counted once across both channels in the period.
  A user can be acquired and later return in the same period. Replayed updates
  and initData are not return visits.
- Acquired users in that registration cohort with a recorded daily-summary
  off-to-on transition after registration/acquisition and before report time.
- The same conversion measure for conditional alerts, counted independently.

Conversion records preserve the first observed enable transition per user and
setting. Retries, repeated enables and later disables do not inflate or erase it.
Current opt-in cards elsewhere retain their existing current-state meaning.
Organic / Unknown shows registrations with no known first acquisition code,
including accounts predating tracking. A later tagged visit cannot relabel them.
Arrivals are not additive across channels/campaigns and do not prove paid clicks.
There are no spend fields, management forms, impressions, link-click counts or
Telegram Ads integration. Existing stored metadata is retained but not displayed.

## Private-chat welcome

The existing `/start` handler now responds with the requested Uzbek welcome and
one **Kurslarni ko‘rish** button to the established KursXabar Main Mini App.
The button carries the exact validated, persisted campaign code, when present.
Plain, invalid and `notifications` starts use the untagged Mini App entry;
notification setup still records private-chat capability without enabling consent.

Attribution and the update-ID receipt commit before the
[Telegram webhook reply](https://core.telegram.org/bots/faq#how-can-i-make-requests-in-response-to-updates)
returns `sendMessage`. Duplicate update IDs return acknowledgement only. A genuine
later start receives a new welcome. If start attribution fails, the entire update
and receipt roll back and the webhook returns 503 so Telegram can retry without
losing the campaign. Other capability updates retain best-effort analytics.
This is an at-most-once reply attempt: Telegram
provides no send result for webhook replies, and a lost response is not resent.
No separate welcome sender, scheduled job, broadcast or notification opt-in is
introduced. Scheduled delivery modes, schedules and source approvals are unchanged.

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

Migration `010_automatic_campaigns.sql` expands code validation and adds returning
visit classification and separate enablement records. It seeds no campaigns and
does not rewrite historical acquisition. Its timestamp is shown in the panel:
older combined enable events and unclassified visits cannot establish these new
metrics, so no conversion or returning history is invented.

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
