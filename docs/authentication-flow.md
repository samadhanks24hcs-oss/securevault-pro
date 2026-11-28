# Authentication and session flows

Credentials: **email + password** (Argon2id). Proof of authentication after sign-in: an opaque **session cookie**. Defence for
state-changing requests: a **CSRF token** bound to that session. Nothing sensitive is stored in the browser except the HttpOnly cookie.

## The three secrets

| Secret | Created | Where it lives | Stored by the server | Lifetime |
|---|---|---|---|---|
| Session token | at login (256 random bits, OS CSPRNG) | `sv_session` cookie: `HttpOnly`, `SameSite=Lax`, `Path=/api`, `Secure` in production | SHA-256 hash only | 60 min idle (sliding), 12 h absolute |
| CSRF token | derived: HMAC-SHA256(`SECRET_KEY`, session cookie) | JavaScript memory only (returned in the JSON of login / `GET /auth/session`) | nothing (recomputed) | same as its session |
| Password-reset token | on request (256 random bits) | the reset link | SHA-256 hash only | 15 min, single use |

## Registration

```mermaid
sequenceDiagram
    participant U as Browser
    participant A as API
    participant D as Database
    U->>A: POST /auth/register {full_name, email, password, confirm_password}
    A->>A: validate (unknown fields rejected, e.g. "role"), policy check
    A->>D: email already registered?
    alt exists
        A-->>U: 409 EMAIL_EXISTS
    else new
        A->>A: Argon2id hash (role forced to USER)
        A->>D: INSERT user + audit USER_REGISTERED (one transaction)
        A-->>U: 201 user (no password data)
    end
```

Password policy (client and server): 12–128 characters with a lowercase letter, uppercase letter, digit and symbol; not on a short built-in list of common passwords (there is no breached-password check);
must not contain the email name or parts of the person's name. A duplicate race that slips past the check is caught by the unique constraint and also returns 409.

## Login

```mermaid
sequenceDiagram
    participant U as Browser
    participant A as API
    participant D as Database
    U->>A: POST /auth/login {email, password}
    A->>D: failures for this email / this IP in the window?
    alt over threshold
        A-->>U: 429 TOO_MANY_ATTEMPTS + Retry-After (attempt NOT recorded)
    end
    A->>D: find user by email
    A->>A: verify Argon2id (dummy hash if no such user: equal work)
    alt wrong password or unknown email
        A->>D: record attempt + audit LOGIN_FAILED
        A-->>U: 401 INVALID_CREDENTIALS (identical for both cases)
    else correct but suspended
        A->>D: record failed attempt + audit LOGIN_FAILED (reason)
        A-->>U: 403 ACCOUNT_SUSPENDED
    else ok
        A->>A: upgrade the hash if its parameters are outdated
        A->>D: last_login, NEW session (hash stored), attempt, audit LOGIN_SUCCESS
        A-->>U: 200 {user, csrf_token} + Set-Cookie sv_session
    end
```

Throttling: after **5** failures for one email (or **20** for one IP) within **15 minutes**, further attempts wait 60 s, doubling each additional
failure up to **15 min**. A successful login resets the email counter. Throttled attempts are not recorded, so an attacker cannot extend a delay by hammering.
A pasted password in the email box is never stored (stored as `[invalid-identifier]`). Every login creates a fresh session id (no fixation).

## Every authenticated request

```mermaid
sequenceDiagram
    participant U as Browser
    participant A as API
    participant D as Database
    U->>A: request + cookie (+ X-CSRF-Token if POST/PATCH/DELETE)
    A->>A: Origin allowlisted? CSRF token = HMAC(cookie)?  (else 403)
    A->>D: session by SHA-256(cookie)
    alt missing / revoked / idle-expired / past 12 h
        A-->>U: 401 NOT_AUTHENTICATED (no cookie) or SESSION_EXPIRED (cookie invalid)
    end
    A->>D: slide expiry: min(now + 60 min, created_at + 12 h)
    A->>D: user active? (suspended → 403 ACCOUNT_SUSPENDED)
    A->>A: role read from the database → has the required permission?
    alt not permitted
        A->>D: audit UNAUTHORIZED_ACCESS_ATTEMPT
        A-->>U: 403 FORBIDDEN
    else
        A-->>U: result
    end
```

On page load the SPA calls `GET /auth/session` to learn who is signed in and to obtain the CSRF token (it cannot read the HttpOnly cookie).

## Logout

`POST /auth/logout` (CSRF token required when a session cookie exists) marks the session `revoked_at`, audits `LOGOUT`, and clears the cookie.
It is idempotent. A replayed copy of the old cookie gets `SESSION_EXPIRED`.

## Password recovery

```mermaid
sequenceDiagram
    participant U as Browser
    participant A as API
    participant D as Database
    U->>A: POST /auth/forgot-password {email}
    A-->>U: 202 "If an account exists..." (same answer for every email)
    opt account exists, active, < 3 links this hour
        A->>D: invalidate older unused tokens, store SHA-256(new token), audit PASSWORD_RESET_REQUESTED
        A->>A: development: print the link to the server console (labelled simulation); production: nothing is delivered
    end
    U->>A: POST /auth/reset-password {token, new_password, confirm_password}
    A->>D: token exists, unused, unexpired, user active?
    A->>D: atomically mark used (UPDATE ... WHERE used_at IS NULL): exactly one caller wins
    A->>D: set new hash + password_changed_at, REVOKE ALL SESSIONS, invalidate other tokens, audit PASSWORD_RESET_COMPLETED
    A-->>U: 200 (sign in again)
```

The SPA removes the token from the address bar as soon as the page loads. **No email provider is integrated**: in production a reset link is never delivered or logged.

## Changing a password while signed in

`POST /users/change-password`: the current password is re-verified under the **same throttle as login** (a stolen session cannot be used to guess it endlessly);
the new password must meet the policy and differ from the old one. Then all **other** sessions are revoked and the **current session is rotated**
(new identifier, old one revoked, original `created_at` kept so the 12 h cap cannot be extended). The response carries the new CSRF token; the browser receives the new cookie.

## Privilege changes made by administrators

| Action | Effect on the target's sessions |
|---|---|
| Suspend | all revoked; login refused until reactivated |
| Role change | all revoked (they must sign in again with the new privileges); an admin changing their *own* role keeps their current session |
| "Revoke sessions" | all revoked (the acting admin's own current session is kept) |

Guards: an admin cannot suspend themselves; the **last active administrator** cannot be demoted or suspended (enforced with row locking, and race-tested on PostgreSQL).
All of these write audit events naming the acting admin and the target.

## Session lifecycle

```mermaid
stateDiagram-v2
    [*] --> Active: login
    Active --> Active: request (expiry slides, capped at 12 h from creation)
    Active --> Rotated: password change
    Rotated --> [*]: old identifier revoked (new session continues)
    Active --> Revoked: logout, password reset, suspension, role change, revoke (self or admin)
    Active --> Expired: 60 min idle or 12 h absolute
    Revoked --> [*]
    Expired --> [*]
```

Revoked and expired rows are deleted by the retention job after 7 days.
