# Security documentation

> **What this document is and is not.** It describes the security controls that exist, where they live in the code, and which tests exercise them.
> It is a **self-assessment by the author** of an academic project. It is not an audit, a certification, or a claim that the application is
> secure or free of vulnerabilities. Passing tests show that listed behaviours work as written; they cannot show the absence of other flaws.
> Read it together with [`known-limitations.md`](known-limitations.md).

## 1. Assets, actors and trust boundaries

| Asset | Why it matters |
|---|---|
| Password hashes | Offline cracking if the database leaks |
| Session tokens | Account takeover if stolen |
| Reset tokens | Account takeover if stolen |
| Audit log | Evidence; its integrity matters more than its secrecy |
| Administrator privileges | Control of every account |

| Actor | Assumed capabilities |
|---|---|
| Anonymous internet user | Send arbitrary requests, guess credentials, spray passwords, probe for accounts |
| Malicious website | Make a signed-in user's browser send cross-site requests (CSRF), try to frame the app |
| Registered user | Try to read other users' data or reach admin functions (IDOR, privilege escalation, mass assignment) |
| Compromised or hostile data | Names, emails and paths containing script or SQL |
| **Not defended against** | An attacker with database-owner or server access; a malicious administrator abusing legitimate rights (they are audited, not prevented); compromise of the user's own device or browser; denial of service at network scale |

Trust boundaries: browser ↔ nginx (TLS) ↔ API (localhost) ↔ database. The API treats everything from the browser as untrusted, including headers and the `Origin`.

## 2. Controls

| Area | Control | Code | Tests (see `test-matrix.md`) |
|---|---|---|---|
| **Passwords** | Argon2id (m=64 MiB, t=3, p=4); 12–128 chars with all four classes; no name/email parts; automatic rehash when parameters change; constant-work check for unknown emails | `security/passwords.py` | `test_auth`, `test_security_edge_cases` |
| **Credential stuffing / brute force** | Per-account and per-IP progressive delay (5 / 20 failures per 15 min, 60 s doubling to 15 min), throttled attempts not counted (no delay-extension), generic errors | `services/throttle_service.py` | `test_auth`, `test_security_edge_cases` |
| **Sessions** | 256-bit random token, only its SHA-256 stored; HttpOnly/SameSite=Lax/Secure(prod)/Path=/api cookie; 60 min idle + 12 h absolute; new id at login; rotation on password change; revocation on logout/reset/suspension/role change | `services/session_service.py`, `api/deps.py` | `test_auth`, `test_sessions`, `test_hardening` |
| **CSRF** | HMAC token bound to the session on every unsafe request, Origin allowlist (also covers login-CSRF), SameSite=Lax | `middleware/csrf.py`, `security/csrf.py` | `test_csrf` |
| **Authorization** | Deny by default; permission map; role read from the DB per request; no `user_id` accepted from clients on `/users/me/*`; ownership in the query itself for sessions (404, not 403, for others'); mass-assignment rejected (`extra="forbid"`); last-admin and self-suspension guards | `security/permissions.py`, `api/deps.py`, `services/admin_service.py` | `test_rbac`, `test_sessions`, PostgreSQL race tests |
| **Injection** | ORM/Core with bound parameters only; LIKE wildcards escaped; sort fields from a whitelist; enum-typed filters; strict Pydantic types | `repositories/*` | `test_security_edge_cases` (12 payloads × every input) |
| **XSS** | API returns JSON only with `nosniff` and `default-src 'none'`; React escapes output; no `innerHTML`; strict CSP on the SPA (`script-src 'self'`, no inline scripts) | `middleware/security_headers.py`, `deploy/security-headers.conf` | `test_security_edge_cases`, `a11y_and_xss.test.tsx`, `hardening.test.tsx` |
| **Input limits** | Body ≤ 64 KB, JSON only, no chunked; field length limits; password ≤ 128 | `middleware/limits.py`, schemas | `test_hardening` |
| **Rate limiting** | Global and per-sensitive-endpoint per-IP windows; bounded memory | `middleware/rate_limit.py` | `test_hardening` |
| **Transport** | TLS terminated at nginx (TLS 1.2+), HSTS, http→https redirect; `Secure` cookie in production | `deploy/nginx.conf` | verified on a live nginx 1.24 (see `deployment.md`) |
| **Headers** | nosniff, frame denial, no referrer, permissions policy, COOP/CORP, CSP, no-store on API | as above | `test_hardening`; live check |
| **CORS / Host** | Exact origin allowlist (no wildcards); Host allowlist | `main.py` | `test_csrf`, `test_hardening` |
| **Error handling** | One error format; generic 500 with a reference id; validation errors never echo input; secrets never in messages | `core/errors.py` | `test_hardening`, `test_auth` |
| **Audit** | Central recorder with an allow-listed metadata schema; same transaction as the action; append-only at the database (triggers) and ORM level; admin export is itself audited | `services/audit_service.py`, `database/audit_guard.py` | `test_events`, `test_postgres` |
| **Secrets and config** | Secrets only from the environment; the process refuses to start in production with a weak key, non-https origins, wildcard hosts or rate limiting off; `.env` is git-ignored | `core/config.py` | `test_hardening` |
| **Data minimisation** | No more data than needed (no DOB, address, IP in user rows); short-lived tables purged by a retention job; passwords/tokens never logged | `scripts/cleanup.py` | `test_hardening` |
| **Supply chain** | Exact version pins and lock files; `pip-audit`, `npm audit`, `bandit` run | requirements, `package-lock.json` | see §5 |
| **Test quality** | 55 deliberate security mutations; the suite must fail on each | `tools/mutation_check.py` | 44/44 backend, 11/11 frontend |

## 3. OWASP Top 10 (2021): self-assessment

| # | Risk | Assessment |
|---|---|---|
| A01 | Broken access control | **Addressed** for the implemented surface: server-side permission checks on every route, deny by default, IDOR and mass-assignment tests, CSRF. Residual risk: any route added later must declare a permission. |
| A02 | Cryptographic failures | **Addressed** within scope: Argon2id, CSPRNG tokens stored hashed, TLS at the proxy. No field-level encryption of other data; database encryption at rest and backups are deployment concerns. |
| A03 | Injection | **Addressed**: parameterised queries only, validated inputs, tested with payload sweeps. |
| A04 | Insecure design | **Partially**: threat model above, throttling and last-admin rules designed in. No formal threat-modelling exercise beyond this document. |
| A05 | Security misconfiguration | **Addressed** by start-up checks, headers, disabled docs in production. Depends on the operator using the documented configuration. |
| A06 | Vulnerable and outdated components | **Addressed at build time** (audits clean, see §5). Needs repeating before every release. |
| A07 | Identification and authentication failures | **Mostly addressed**: strong hashing, throttling, session management, safe recovery. **Gaps:** no MFA, no breached-password check, no email verification, no password history; **password recovery cannot work in production without an email provider.** |
| A08 | Software and data integrity failures | **Partially**: pinned dependencies and lock files, append-only audit log. No signed builds or CI pipeline. |
| A09 | Security logging and monitoring failures | **Partially**: rich audit trail and an admin monitoring view. No alerting or external log shipping; nothing notifies anyone of an attack. |
| A10 | Server-side request forgery | **Not applicable**: the server makes no outbound requests on behalf of users. |

## 4. OWASP ASVS 4.0 (reference, not a conformance claim)

ASVS was used as a checklist for design. No level (L1/L2/L3) is claimed.

| Chapter | Where the project stands |
|---|---|
| V2 Authentication | Strong storage and throttling; **no MFA, no breached-password lookup, no credential-recovery out-of-band channel in production** |
| V3 Session management | Good: random opaque tokens, server-side revocation, rotation on privilege change, absolute and idle timeouts |
| V4 Access control | Good: server-enforced, deny by default, tested; no step-up authentication for sensitive admin actions |
| V5 Validation, sanitisation, encoding | Good: strict schemas, output as data, no dynamic code; no file uploads exist |
| V7 Error handling and logging | Good: generic errors, structured audit; no tamper-evident chain, no alerting |
| V8 Data protection | Minimal data held; no caching of API responses; no data-subject export/erasure features |
| V9 Communications | Depends on correct nginx/TLS deployment (verified once on a test host) |
| V11 Business logic | Last-admin, self-suspension, single-use token and rate rules tested |
| V13 API and web service | Versioned JSON API, content-type and size enforcement, schema-validated, documented |
| V14 Configuration | Production start-up checks; dependency audits; headers; docs disabled |

## 5. Verification performed (as of 2026-11-24)

| Check | Result |
|---|---|
| Backend tests | 269: all pass on PostgreSQL; on SQLite 263 pass and the 6 PostgreSQL-only tests are skipped |
| Frontend tests | 175 passing, including axe-core structural accessibility on 14 pages |
| Mutation checks | 44/44 backend, 11/11 frontend |
| `pip-audit -r requirements.txt` | no known vulnerabilities |
| `npm audit` | 0 vulnerabilities |
| `bandit -r app main.py` | no issues at any severity |
| Real deployment test | nginx 1.24 + TLS + API in production mode + PostgreSQL: headers, cookie flags, redirects, forwarded-IP handling, CSRF, export |
| Real races on PostgreSQL | last-administrator rule, reset-token reuse and duplicate registration tested with parallel requests; removing the row lock was confirmed to break the first |
| **Not done** | penetration test; real-browser testing (CSP behaviour, layout, contrast); Windows; load testing; running the Docker files; email integration |

Advisories appear continuously: the audit results above describe one date only.

## 6. Operating it securely

**Before go-live**
1. Generate `SECRET_KEY` (`python -c "import secrets; print(secrets.token_urlsafe(48))"`); keep it out of version control. Rotating it invalidates CSRF tokens (users reload).
2. Set `APP_ENV=production`, https `CORS_ORIGINS`/`FRONTEND_URL`, explicit `ALLOWED_HOSTS`; the API will refuse to start otherwise.
3. Run PostgreSQL with a **least-privilege application role**: no `UPDATE/DELETE/TRUNCATE/TRIGGER` on `audit_logs` (commands in `event-catalogue.md`). Triggers alone can be dropped by an owner.
4. Terminate TLS with real certificates; bind the API to localhost/private network only; start uvicorn with `--proxy-headers --forwarded-allow-ips <proxy ip>`.
5. Create the first administrator with `python -m app.scripts.create_admin` (there is deliberately no public way).
6. Integrate an email provider before relying on password recovery.
7. Schedule `python -m app.scripts.cleanup` daily; back up the database.

**Routine**: re-run `pip-audit` / `npm audit` before each release; review the admin "Security monitoring" view (repeated failures, unauthorised attempts, role changes, exports).

**If an account is compromised**: suspend it (revokes all its sessions at once), review its audit entries, then reactivate after the password is reset. **If `SECRET_KEY` leaks**: rotate it; sessions are unaffected (their tokens are random, not derived from the key), but CSRF tokens change.
**If the database leaks**: password hashes are Argon2id, session and reset tokens are stored only as hashes and cannot be replayed from them; force password resets and review for the usual personal data (names, emails, phone numbers).

There is no formal vulnerability-disclosure process: this is an academic project, not a supported product.
