# Acceptance review

The brief (section 18) says the project is complete **only when** every criterion holds. This review checks each one against the evidence and
says plainly where it does **not** hold. Verified on 2026-11-24 on Linux (Python 3.12, Node 22). Evidence is in `test-matrix.md`; limits are in `known-limitations.md`.

**Overall: 15 of 17 criteria met (three of those with stated caveats: #6, #8, #14), 1 working only in development (#3), 1 not verified (#16). By the brief's own rule, the project is therefore not yet "complete".**

| # | Criterion | Verdict | Evidence and caveats |
|---|---|---|---|
| 1 | Registration and login work | **Met** | `test_auth`, `app.test.tsx` (forms), and a live run through nginx + PostgreSQL: register, login, session, logout. |
| 2 | Passwords are securely hashed | **Met** | Argon2id (m=64 MiB, t=3, p=4); `test_password_stored_as_argon2id`; hash upgrade test; mutation "plaintext passwords" caught. |
| 3 | Password recovery works | **Partly: development only** | Full flow tested (expiry, single use, session revocation, race). The link is **printed to the server console**; **no email provider exists, so in production nobody receives a reset link.** Recovery is not usable in production until an email service is integrated. |
| 4 | Sessions are securely created and revoked | **Met** | 256-bit tokens stored hashed; HttpOnly/SameSite/Secure cookie (checked live); idle and absolute expiry; rotation; revocation on logout, reset, suspension, role change. 11 deliberate breakages in this area were all caught. |
| 5 | Admin and user roles are enforced | **Met** | Permission map, server-side on every route, role read per request; `test_rbac`; frontend guard is UX only and tested as such. |
| 6 | Unauthorized access is prevented | **Met for the tested surface** | Unauthenticated, wrong-role, other-user (IDOR), mass-assignment and suspended-account cases all tested and mutation-checked. This is evidence for those cases, not a proof that no other path exists. |
| 7 | SQL injection protections are tested | **Met** | 12 payloads against every public input, every admin query parameter and path parameters; ORM with bound parameters; LIKE wildcards escaped. |
| 8 | XSS protections are tested | **Met, with a gap** | Server stores hostile text inertly and serves JSON only with `nosniff`/CSP; React renders it as text in five places (tested); no `innerHTML` anywhere (scanned). **Gap:** the CSP was never exercised in a real browser. |
| 9 | CSRF protection is working | **Met** | Token bound to session, origin allowlist (also blocks login CSRF), deny-by-default middleware; `test_csrf`; verified live behind nginx (403 without token, 200 with). |
| 10 | Login rate limiting works | **Met** | Per-account and per-IP progressive throttling, plus per-IP request limits; password-spraying, distributed-account and delay-extension cases tested. |
| 11 | Account suspension works | **Met** | Suspended users cannot sign in, existing sessions die immediately, reset links are refused; reactivation restores access; self-suspension and last-admin guards. |
| 12 | Security events are recorded | **Met** | All 12 events from the brief plus `AUDIT_EXPORTED`; catalogue-validated metadata; append-only at database level. |
| 13 | Admin dashboard uses real database information | **Met** | KPIs, charts, tables and logs all come from queries (tests assert numbers against the database). The only static figures are on the public landing page's preview, which is labelled "illustrative, sample data". |
| 14 | Frontend and backend are fully integrated | **Met at API level; no browser end-to-end test** | A contract test checks every frontend call against the backend's OpenAPI schema; the full stack ran through nginx. No automated test drives the UI in a real browser, so cross-component bugs that only a browser shows could remain. |
| 15 | Automated tests pass | **Met** | Backend 269 (all pass on PostgreSQL; 263 pass + 6 PostgreSQL-only skipped on SQLite); frontend 175; `npm run build` clean. Mutation checks 44/44 and 11/11. `pip-audit`, `npm audit`, `bandit` clean. |
| 16 | **Windows setup instructions work** | **Not verified** | The instructions are written for Windows (PowerShell and cmd) but **were never run on Windows**; they were run on Linux. This criterion cannot be marked met until someone runs them on Windows. |
| 17 | Documentation is complete | **Met** | Architecture, database design, authentication flow, security documentation, API documentation, deployment, event catalogue, test matrix, known limitations, README. API, database, event and configuration docs are generated or tested against the code, so they cannot silently go stale. |

## The brief's other absolute statements

| Statement | Status |
|---|---|
| "Do not claim implementation is complete without testing" | Followed; this review lists what was not tested. |
| "Never claim the application is completely secure merely because tests pass" | Followed; `security-documentation.md` and `known-limitations.md` open with that. |
| "Do not use fake authentication or hardcoded dashboard statistics" | Followed (see #13). |
| "Do not leave TODO placeholders in core features" | Followed. |
| "Do not pretend an email was sent without an actual email provider" | Followed: the simulation is labelled, and production sends nothing and says so in the log. |
| "Do not store authentication tokens in localStorage" | Followed; a test scans for it. |

## Deviations from and additions to the brief

- **Added:** `GET /admin/activity` (chart data), `GET /admin/event-types`, `GET /admin/audit-logs/export`, `DELETE /users/me/sessions` (end all other sessions),
  `DELETE /admin/users/{id}/sessions`, `GET /users/me/activity`, an `audit:export` permission, and an `AUDIT_EXPORTED` event.
- **Registration reveals whether an email is taken (409)**: a usability choice, documented.
- **Password policy** is length 12–128 with four character classes plus context checks: the brief asked only for "a policy".
- **Admins land on `/admin`**, others on `/dashboard`.
- **Not built (optional in the brief):** email verification, TOTP, QR setup, login notifications, password history, device details, recovery codes, activity timeline.
- **Docker** files exist but were never run.

## What can honestly be said

The implemented features behave as specified and as tested, on Linux with SQLite and PostgreSQL, with every automated check green. The project has had **no penetration test, no real-browser
testing, no Windows run and no production deployment**, and password recovery needs an email provider before it can work in production. Those gaps are why this is a strong academic demonstration and a
solid starting point, and not a finished security product.

### What to do next, in order of value
1. Run the Windows instructions on a Windows machine and fix whatever breaks (closes criterion 16).
2. Integrate an email provider so password recovery works in production (closes criterion 3).
3. Open the built site in real browsers: check the CSP in the console, layout at phone/tablet widths, contrast; add a Playwright smoke test (closes the gaps in #8 and #14).
4. Run the Docker setup and fix what breaks.
5. Have someone other than the author try to break it.
