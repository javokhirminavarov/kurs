# KursXabar workplace development policy

- This workplace PC holds source code and development tools only. Application
  runtime (API/frontend and workers) and persistent application data belong on Railway.
- Do not start local PostgreSQL, Docker containers, API/frontend servers, or workers
  unless the user explicitly requests local execution for the current task. Do not
  start Docker Desktop just to inspect or clean up unavailable resources.
- Local editing, static analysis, builds, and tests that do not start services or
  require a database are allowed. Database/container integration tests run in
  isolated GitHub Actions environments using disposable databases and volumes.
- Never point automated tests, reset scripts, synthetic fixtures, or demo imports
  at Railway production. Keep production credentials out of CI test environments.
- Preserve Dockerfile, lockfiles, migrations, and Railway/GitHub Actions files:
  these are source for remote builds, not permission to run services on this PC.
- Local service helpers require explicit opt-in (see README). Do not set the
  opt-in automatically or impersonate GitHub Actions to bypass these guards.
- Leave no task-started background processes running. Stop and clean up only
  positively identified task resources; never use global Docker prune or stop
  unrelated services. Do not trust stale PID files without checking ownership.
- Retain stopped databases that may contain unique research until their contents
  are reviewed and the user authorizes deletion. Preserve credentials, research,
  fixtures, screenshots, and documentation.
- Keep KURS_DELIVERY_MODE=disabled, KURS_ALLOW_LIVE=0 and source approvals unchanged
  unless a separate explicit instruction authorizes a change.

The stopped `.local/pgdata` cluster is retained pending data review. Do not restart
or delete it as part of routine development. Historical local-run instructions
in milestone documents do not override this policy.
