# Bounded fresh-data collection

> Historical pilot record. Superseded by [DAILY_COLLECTION.md](DAILY_COLLECTION.md).

The dedicated Railway collector builds the repository Dockerfile at the same
verified release as Web and the notification worker. Only Web's pre-deploy
command runs migrations.
The collector requires `KURS_DATABASE_URL`, `KURS_ALLOW_LIVE=1` and
`KURS_DELIVERY_MODE=disabled`. It does not import or require Telegram credentials.
No public domain, volume, cron or account-plan change is needed.

Authorized pilot command (never run on the workplace PC):

```
python -m kurs.collector --pilot fresh-20261203 --sources cbu infinbank ofb --cycles 2 --max-seconds 4500
```

Use restart policy NEVER for this bounded job. PostgreSQL retains its ID, deadline,
source allowlist, interval, completed cycles, last run, publication pending flag,
service/revision and heartbeat. Reusing its ID resumes the original budget, and a
completed or expired pilot cannot collect again. Source intervals are at least
3600 seconds for CBU, 300 for Kapitalbank, and 600 for InfinBank/OFB; a stricter
active policy wins. Intervals start after completion, with no catch-up bursts.
The existing ingestion source lock, idempotency key, three-attempt retry budget,
Retry-After deferral, schema suspension and durable response recovery apply.
Two collector replicas cannot execute the same pilot concurrently. Source locks
and next-allowed timestamps also prevent overlapping pilots from polling early.

Kapitalbank was excluded from this pilot after a fresh Railway robots request
returned an anti-bot challenge. Its collection hold is separate from, and does
not change, the commercial publication policy. No alternative product or access
bypass was attempted. The implemented allowlist still supports that existing
source for a future authorized run once normal access is resolved.

Each finished ingestion publishes research and public snapshots. Publication is
retried after restart without refetching completed cycles. CBU references come
from the latest published public snapshot, retain exact Rate/Nominal conversion
and effective date, and reject invalid/future data. Expired references remain
explicitly labeled stale; commercial eligibility expires at read time. Latest
invalid observations never fall back to older values. Commercial observations
remain research-only under existing frozen and current public-policy checks.

Inspect status inside Railway with:

```
python -m kurs.collector --pilot fresh-20261203 --status
```

Counts are durable HTTP attempts, including failures, separately from logical
cycles. A failed source cannot stop the others. Suspended/deferred sources do not
consume fictitious cycles. The process exits on completion/deadline, and SIGTERM
stops new work after the bounded in-flight ingestion/publication. Heartbeats are
updated every five seconds while waiting and between sources; allow for bounded
HTTP retries during an active source request. Logs never contain account data.

Deployment order for migration 007: retain the disabled worker's schema gate,
deploy verified Web with its migration pre-deploy, check readiness, roll the
same revision to the disabled worker, then run the collector. Inspect official
pages and access rules before enabling its pilot command. Afterward remove the
live gate on the collector and leave it stopped with no cron. Keep Web and worker
at `KURS_ALLOW_LIVE=0` and all delivery at `disabled`.

CI runs scheduler concurrency, restart and publication recovery, source failure
and backoff, deadline bounds, exact non-unit arithmetic, reference separation,
expiry, latest-invalid behavior and public research boundaries on disposable
PostgreSQL 18 and 17. No production credentials or sources enter tests.
