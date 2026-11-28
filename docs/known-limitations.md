# Known limitations

This project was tested thoroughly, but **passing tests do not prove the application is secure**. Tests show that the
behaviours listed in `test-matrix.md` work as written; they cannot show the absence of other flaws. This file lists what
is *not* covered or not guaranteed, so nobody relies on more than is true. It is part of the deliverable.

## Not verified at all

| Area | Detail |
|---|---|
| **Windows** | Setup commands are written for Windows but were only run on Linux (Python 3.12, Node 22). |
| **Real browsers** | No test drives a real browser. Layout at phone/tablet widths, colour contrast, focus order, the CSP running against the built site and the charts' appearance were never checked visually. Responsive tests only check menu behaviour in jsdom. |
| **PostgreSQL (partly verified)** | The full backend suite (269 tests, including real parallel-request race tests and the audit triggers) passes on PostgreSQL, using an **embedded PostgreSQL build**, not the `postgres:16-alpine` image used by the compose file. Not tested: connection pooling under load, replicas, other PostgreSQL versions, managed-database quirks. |
| **nginx / TLS (partly verified)** | `deploy/nginx.conf` ran on nginx 1.24 with a self-signed certificate on a local stack (headers, redirect, proxying, forwarded IPs). Not tested: a public host, real certificates, HTTP/3, other nginx versions, or the production-built site in a real browser under the CSP. |
| **Docker** | `Dockerfile`s and `docker-compose.yml` were never run (no Docker available). Treat them as a starting point. |
| **Email delivery** | There is no email provider. Reset links are printed to the server console in development and are **not delivered at all** in production, so password recovery is not usable in production until a provider is integrated. |
| **Load testing** | None. Three races are tested with truly parallel requests on PostgreSQL (last administrator, reset-token reuse, duplicate registration); everything else is single-request. The API was only ever run as one process. |
| **Penetration test** | No external review. Automated checks only: pytest, the mutation check, pip-audit, npm audit, bandit. |

## Design trade-offs (deliberate)

- **Registration reveals whether an email is registered** (409). Hiding it would need email verification.
- **Account throttling can be used to delay a victim** by up to 15 minutes at a time (capped, and throttled attempts are not counted, so it cannot be extended indefinitely). The alternative, hard lockout, is a worse denial-of-service.
- **IP-level throttling affects everyone behind a shared address** (offices, universities, mobile carriers).
- **Request timing**: unknown-email logins verify a dummy hash to equalise timing, but this is not tested, and password-reset requests for existing accounts do slightly more work than for unknown ones.
- **No MFA, no email verification, no password history, no account deletion.** These are optional features in the brief and were not built.
- **CSP allows inline style attributes** (React and the charting library need them). Scripts are restricted to the site's own files.
- **Sessions are server-side and checked against the database on every request**, which is simple and revocable but adds a query per request.

## Operational limits

- **Rate limiter is in memory, per process.** With several workers each keeps its own counters; use a shared store (e.g. Redis) before scaling out.
- **Client IP** is taken from the TCP connection. Behind a reverse proxy it is wrong unless uvicorn runs with `--proxy-headers --forwarded-allow-ips <proxy ip>`.
- **Audit log tamper resistance** relies on database triggers that an owner/superuser can drop, and there is no hash chain, so direct database edits by a privileged attacker would go unnoticed by the application. Use a least-privilege database role (commands in `event-catalogue.md`). On SQLite, a migration that rebuilds `audit_logs` silently removes the triggers.
- **Retention** of audit logs is unlimited (nothing purges them).
- **Daily activity charts** bucket by UTC day and are computed in Python, which is fine at this size but not for very large tables.
- **Secrets**: `SECRET_KEY` signs CSRF tokens; rotating it invalidates all CSRF tokens (users must reload). There is no key-rotation scheme.
- **Dependencies** were audited on the date of the build. New advisories appear constantly; re-run `pip-audit` and `npm audit` before any release.

## Known gaps in the test suite

- **No timing tests.** Equalised response time for unknown emails (and the small difference in password-reset requests) is
  implemented but not measured by any test, and the mutation check cannot detect its removal.
- **Races are raced only on PostgreSQL, and only three.** On SQLite the lost-race branches are forced rather than raced; the PostgreSQL tests run truly parallel threads for the last-administrator rule, reset-token reuse and duplicate registration. Other concurrent paths (parallel logins, parallel session revocation) have no race tests.
- **Structural accessibility only.** axe-core runs in jsdom with colour contrast and layout rules disabled; keyboard focus order and screen-reader
  behaviour were not tested with real assistive technology.
- **Responsive design** is checked only as menu behaviour (see `test-matrix.md`).
- **Coverage numbers are a guide, not a goal.** Backend line coverage is 99%, but coverage said nothing about the IP-throttle
  gap; the mutation check found it. Treat the mutation results as the stronger signal.
- **Mutation checks sample 55 properties**, chosen by the author. A property nobody thought to mutate may still be untested.
