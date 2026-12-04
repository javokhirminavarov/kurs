# Support reply notifications

An admin reply and its notification event/outbox row commit in one transaction.
The existing sender/request key prevents repeated saves, and both a logical key
and a unique `support_reply_id` prevent a second notification for the same reply.
The event has a composite foreign key to the message and its conversation owner.
No old replies are backfilled. No broadcast or manual test delivery is required.

The Telegram message contains only:

> Xabaringizga admin javob berdi.
>
> Javobni o‘qish uchun quyidagi tugmani bosing.

The `Javobni ko‘rish` button uses the established main Mini App entry with
`startapp=support`. This is navigation to the authenticated user's own conversation,
not a conversation identifier or access token. Telegram initData verification,
session ownership and CSRF checks remain mandatory. `support` and the reserved
`support_` namespace are excluded from campaign attribution; support launches do
not inherit a previous advertising visit. Telegram's parameter behavior is documented
at <https://core.telegram.org/bots/webapps#direct-link-mini-apps>.

Support notifications use the existing worker, destination evidence, delivery modes,
leases and attempt history. They do not read or change digest/alert consent, rules,
schedules, quotes, or source approvals. Global disabled/dry-run/live controls remain
in force. Missing messaging permission waits in the queue in one-minute intervals,
without spending an attempt, for up to seven days. Start or Telegram's existing
write-access update supplies permission. Blocked/unreachable destinations cancel
delivery. Expiry or transport failure never removes the saved in-app reply.

Known negative acknowledgments and connections that were never established retry
with the existing bounded backoff/attempt limit. Unknown acknowledgments or a worker
crash after durable send intent become `uncertain` and are never automatically sent
again: Telegram sendMessage has no idempotency key. A claimed job without send intent
can safely recover. Admins see queued/sending/retry/sent/failed/uncertain status per
reply; sent explicitly does not imply read. User read receipts are separate, per
message, and only submitted while messages intersect the visible app viewport.
Reading a newer reply does not acknowledge unseen older pages or skipped messages.
Existing read receipts are preserved by the migration.

The support sheet explains bot notifications and offers the existing Start link and
connection refresh when needed. Permission is never a prerequisite for submitting
a support message. Fetching the thread or sending its notification does not mark it read.

Verification uses pure local tests/builds, then the existing isolated GitHub Actions
PostgreSQL 17/18, browser, and Docker image jobs. Production checks are read-only.
Migration `011_support_reply_notifications.sql` is owned by API pre-deploy. Drain
the worker, deploy the tested API revision and confirm readiness, then deploy the
matching worker. Scheduled collectors must receive the same migration manifest,
preserving their cron schedules and configuration; do not trigger a cron run.
