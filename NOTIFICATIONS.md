# KursXabar notifications

## Activation release — 3 December 2026

Activation is authorized for existing explicit opt-ins. Reuse the existing Railway
KursXabar Web/API, worker, PostgreSQL, outbox and Telegram credentials. No broadcast
or announcement. Runtime evidence is recorded below after deployment.
Follow AGENTS.md: no local services, PostgreSQL or Docker. Integration/image tests
run in isolated GitHub Actions, never production. No fixtures or approval changes.

## Daily collection and timing

Collection stays at **09:00 Asia/Tashkent** (`0 4 * * *` UTC). Weekly branches remain
`0 3 * * 1`. Notifications consume published data; this is not real-time monitoring.
Successful daily quotes remain valid under the existing shared application policy
until the next 09:00 plus 30 minutes. Invalid, missing, future, failed/suspended,
stale or unapproved sources cannot notify. Revocation invalidates older snapshots.
After 09:00, notification evaluation requires the new publication and daily
observations from the new collection window, despite yesterday's quote grace.
Before refresh, eligible earlier snapshots are allowed and explicitly dated.
Messages show snapshot and quote check dates/times, with an earlier-day label when
applicable. Check time is not claimed as the bank's update time. CBU is separately
dated and labeled as a reference, never a commercial offer.

Daily summaries independently respect saved currencies, local HH:MM and IANA zone.
DST fall-back uses the first occurrence; spring gaps normalize forward by the gap.
No scheduling occurs before the selected instant. Missing publication or all
selected commercial quotes causes retry every normal 10-second tick, without
consuming the date, until **due time plus two hours**. A 09:00 summary therefore
waits for collection to finish. Partial eligible coverage is labeled; no CBU-only
replacement is sent. At the deadline record `fresh_publication_unavailable`,
`no_eligible_commercial_quotes` or `catchup_window_passed`. Never replay earlier dates.

Quote validity and event age are distinct. Created events expire within **600
seconds**, also bounded by quote expiry; digests additionally expire at the end
of catch-up. Threshold cooldown remains **900 seconds**. A rapid crossing queues
immediately but cannot send before cooldown ends; if its event expires first it
is canceled, never recreated from the same crossing. Daily collection normally
separates crossings by much longer than cooldown. No timeout was extended to a day.

## User control

Verified identity, separate saved daily/conditional opt-ins, server-observed private
bot reachability and a healthy live worker are all required. Login and /start never
enable preferences. /start returns the Uzbek welcome with one Main Mini App button;
validated campaign codes carry into that button after attribution commits. See
[welcome and attribution rules](ADMIN.md#private-chat-welcome). The existing secret-protected
webhook limits bodies to 64 KiB, deduplicates update IDs and accepts identity-matched
private start/write-access/membership evidence. Event time and update ID stop older
evidence undoing a block. New server-observed start/unblock can restore capability.

Sotaman compares bank buy, Sotib olaman compares bank sell. Decimal/NUMERIC gte/lte
include equality. Selected-bank rules match only that bank; any-bank rules match
any eligible bank, not just the highest-ranked one. New rules and explicit trigger
edits/resume arm rules. A match latches. Recurring re-arm requires complete newer
nonmatching evidence covering remembered contributors and currently eligible
sources in scope; missing data is unknown, not false. One-time completion requires
a confirmed Telegram acknowledgment. Pending/uncertain events prevent duplicates;
terminal one-time failures require explicit resume/edit.
Pause/delete cancel unsent jobs. Trigger edits/resume increment evaluation version;
unchanged saves/equivalent decimals do not re-arm. Conditional disable preserves
rules and cancels threshold jobs; re-enable establishes a current baseline without
historical replay. Daily consent is independent.

## Disabled mode, previews and skipped digests

Disabled workers now do no new scheduling/evaluation, so cannot consume daily dates
or latch new rules. Health, recovery and suppression of expired/revoked work continue.
Existing state is not reset at activation. Cancellation, including expired dry-run
previews, never silently re-arms a saved rule. Explicit resume/edit or a legitimate
recurring false-to-true transition is needed. Dry-run sends nothing and never
completes a one-time rule. Unexpired pending work undergoes every final check.

One digest row per (user_id, local_date) remains enforced. Delivered, failed,
uncertain and canceled digests cannot be rescheduled that day. A narrow exception
allows an explicitly edited time/currency/timezone to schedule a **skipped,
never-attempted** digest in its new eligible due window. Reuse the same row, require
no outbox or attempts, and retain original skip reason/time in payload.previous_skip.
No automatic replay or preference write occurs. Unchanged settings cannot revive it.

Pre-activation read-only inspection found zero outbound attempts, one digest skipped
as catchup_window_passed while disabled, and one latched recurring rule. Neither
preferences nor records were rewritten. Real verification requires explicit owner
identification and any needed schedule change/resume through the Mini App.

## Durable delivery and operations

Schedulers serialize with a transaction advisory lock. Event creation and latch
commit together. Claims use FOR UPDATE SKIP LOCKED, random tokens and 60-second
leases. Final preparation checks consent, version, pause/completion, destination,
public data eligibility, quote identity, event age, digest day and preferences.
Send intent commits before network I/O outside the transaction. Telegram message_id,
attempt outcome, event/outbox delivery and one-time completion commit together.
Expired claims can be reclaimed; expired sending leases become **uncertain and
never automatically retry**. Late positive acknowledgment may settle uncertainty.
A change after send intent cannot retract an in-flight request. External exactly-once
delivery is not claimed.
429 honors Retry-After; explicit negative 5xx and connection-not-established failures
use bounded backoff, at most five attempts within expiry. Permanent 400/403/401 stop;
403 marks blocked, 400 conservatively unreachable. Read/write timeouts, malformed
responses and unknown outcomes become uncertain. Message templates use Telegram HTML,
escaping dynamic text, with a single inline button to the existing Mini App entry.
Never log credentials, raw Telegram responses or credential-bearing URLs.

## Copy and message formatting

Daily messages use “Kunlik valyuta kurslari”, the local summary date, and separate
Sotaman/Sotib olaman lines for selected currencies only. CBU stays in the Mini App.
Freshness uses the included quotes' actual retrieval times, with a range for
different checks and an explicit older-day label. Unavailable sides remain labelled.
Threshold messages say “Siz belgilagan shart bajarildi”, retain inclusive comparisons,
and show the matched observation time without claiming an observed rise or drop.
Both use `https://t.me/KursXabar_bot?startapp` as one inline URL button; the frontend
URL is never appended to new message text. No unsupported navigation parameter is added.

The interface keeps detailed sources, coverage and failures in bank sheets. Healthy
delivery status is quiet, and successful saves show “Saqlandi” for three seconds.
The collection cadence appears once on settings. Calculations, scheduling, source
approvals, delivery controls and persisted preferences are unchanged by this release.

Web/API and every worker replica must run the reviewed revision and
KURS_DELIVERY_MODE=live, while retaining KURS_ALLOW_LIVE=0. Collector/branch jobs keep
their existing independent configuration and disabled delivery. Replace all worker
replicas on a mode change; running processes do not reload environment. Only API
pre-deploy owns migrations. This release adds no migrations or infrastructure.
The map, rate views, authentication, saved settings and source approvals are preserved.

/auth/me availability requires live API mode, Mini App URL, reachable destination
and a live running heartbeat within 90 seconds. UI copy distinguishes onboarding,
blocked bot, unavailable service and active delivery; availability is not consent.
Refresh/focus revalidates. Run python -m kurs.worker --status **inside Railway**.
Existing bot: KursXabar_bot. Existing webhook:
https://kursxabar-web-production.up.railway.app/api/telegram/webhook
Read-only getMe/getWebhookInfo checks passed: expected bot/URL, message and
my_chat_member updates, zero pending updates, no last error. No re-registration.

For real checks, let the normal worker deliver the identified owner's opted-in
summary and matching rule using current eligible rates. Inspect acknowledgments and
durable records read-only. API-confirmed delivery and owner-confirmed arrival are
separate evidence. Never retry uncertain sends for verification.

## Verification

Focused local timing/domain checks: 27 passed. Frontend: 36 passed; connected build
passed. Required PG17/PG18, image and map checks run in the existing isolated
.github/workflows/verify.yml workflow. No local services or production fixtures.
## Production activation evidence

- Deployed revision: `bb0799ffc697d635dc90493e667f83b215f08f86`.
- [CI run 47109169834](https://github.com/javokhirminavarov/kurs/actions/runs/47109169834):
  all five jobs passed (map, PG17/PG18 regression, PG17/PG18 Docker image).
- Web deployment `5a52dcd9-2abe-47a7-89ee-770bdd9c2634` and worker deployment
  `66c31256-28be-412a-bc05-3417d787062d` succeeded around 12:51 UTC on 3 December.
  One running replica each, no pending rollout or service issues. The previous
  disabled worker recorded stopped at 12:51:07 UTC; the new live heartbeat is fresh.
- Public `/api/ready` returned ready with migration `008_branch_refresh.sql`.
  Authenticated delivery status is available/live with available bot capability.
  Post-rollout getMe/getWebhookInfo again confirmed the expected bot and webhook,
  zero pending updates and no last error. Worker now references the existing shared
  bot token; no credential was exposed or replaced.
- Collector and branch deployments/schedules were unchanged. No local services,
  broadcast, fixtures, source-policy writes or automatic preference changes.
- Owner account matched the Telegram ID supplied in this conversation. At the
  12:56 UTC read-only check, both opt-ins remained enabled; USD, 09:00 Asia/Tashkent,
  any-bank USD buy >= 12000 recurring rule were unchanged. The rule remained latched.
  Current eligible USD buy evidence included 12030, checked at 11:46:58 UTC.
- **Real-message verification passed through the normal live worker.** The owner
  explicitly saved 18:15 Asia/Tashkent and USD/EUR/RUB/GBP, then paused/resumed the
  existing recurring USD buy >= 12000 rule. No operator reset or re-arm was done.
- Threshold event `aab35a99-ef10-493e-bbc8-24a730ad3515`, rule version 2: eligible
  matched rate 12030, Telegram message ID **5**, acknowledged at **18:13:04 Tashkent**
  (13:13:04.985340 UTC). Event, outbox and attempt all record delivered.
- Digest event `453580bc-3cdb-4d1d-991b-37ee51dd2636`: Telegram message ID **6**,
  acknowledged at **18:15:07 Tashkent** (13:15:07.940079 UTC). Event, outbox and attempt
  all record delivered. The original same-day skipped row was reused after the
  owner's explicit preference edit; its skip reason/time remain in previous_skip.
- Both use public snapshot `6f1a2d5b-6c6c-4038-b95a-14bace0cc116`. Read-only inspection
  after delivery confirmed exactly one event, one attempt and one acknowledgment
  per kind, with matching message IDs across attempts/outbox. No retry or duplicate.
- Telegram API delivery is confirmed; the owner also confirmed **both arrived**.
  The saved summary schedule is 18:15. Restoring 09:00 is an owner-controlled
  Mini App action; activation and verification do not overwrite saved preferences.
