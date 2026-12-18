# Safar Hazara: Security and defence notes

Honest notes on how the platform protects itself today, what the known
limits are, and what the next step would be for each. Written so every
claim can be checked against the code.

## Authentication and tokens

- Passwords are never stored directly. Each password is hashed with
  PBKDF2-HMAC-SHA256 (200,000 rounds) and a random per-user salt
  (`backend/auth.py: hash_password`).
- Login returns two tokens: a short-lived JWT access token (HS256,
  60 minutes by default) and a 30-day refresh token. Only the SHA-256
  hash of the refresh token is stored, and it rotates on every use —
  a stolen old refresh token is rejected after rotation, and logout or
  account suspension revokes refresh tokens immediately.
- On every protected request the user is re-read from the database, so
  a role change or suspension takes effect at once; the role claim
  inside an old token cannot grant anything by itself.
- Login failures always return the same message, and the password
  check runs against a dummy hash when the email does not exist, so
  responses do not reveal whether an account exists.

### JWT secret (required in production)

`JWT_SECRET` must be set in the server environment (Vercel settings)
to a long random string (at least 32 characters). If the database is
a real one (PostgreSQL/Neon) and `JWT_SECRET` is missing or blank, the
server refuses to start with a clear error. The database URL is never
used as the signing key: a database address can appear in logs and
dashboards, and anyone who saw it could forge admin tokens. Only
local/test runs (SQLite) fall back to a clearly labelled dev-only
secret, with a warning in the log. Rotating the secret invalidates
all current access tokens; users simply log in again.

## Authorisation

- Role-based access is enforced on the API, never trusted from the
  frontend. Nine roles exist; registration always starts as `tourist`
  and only a super admin can raise a role.
- Ownership is checked on every owner/operator/user endpoint (hotels,
  rooms, booking and transport requests, trips, reviews, favourites,
  notifications). Another user's record returns 404, not 403, so its
  existence is not revealed.
- Mass assignment is blocked by explicit input schemas: fields such as
  `verification_status`, `status` and `owner_id` sent by a hotel owner
  or transport operator are ignored — they cannot verify or publish
  themselves. New owner/operator listings start as draft + pending
  verification until an admin approves them.
- Community content is moderated before it is public: road reports
  (segment and legacy destination reports alike) and reviews start as
  `pending`; only approved, fresh (48-hour) reports drive road status.
- Draft or deleted destinations do not leak through hotels, reviews,
  advisories, emergency contacts, favourites or map layers.
- Sensitive admin actions (role changes, verification, moderation,
  decisions, CRUD) are written to an audit log that only the super
  admin can read.

## Rate limiting — current limit and next step

Login, register, refresh, reports, booking/transport requests,
planner, reviews and favourites are rate-limited per client IP (and
per account where the user is known). The limiter is in-memory inside
one server process. On Vercel each serverless instance has its own
memory, so the effective limit is per-instance, not global: a
determined attacker spread across instances gets a higher total than
the configured number, and limits reset when an instance is recycled.
This is accepted for Phase 1 scale — it stops casual spam and
credential stuffing from one source — and the documented next step is
moving the counters to Redis (or the platform's KV store) so the
limit is shared across instances. The client IP is read from the
proxy headers Vercel sets (`x-real-ip` / `x-forwarded-for`) after
validating their shape; a self-hosted deployment must make its proxy
overwrite those headers.

## Browser-side token storage — current choice and next step

The Angular app keeps tokens in `localStorage` and sends the access
token as an `Authorization: Bearer` header. The trade-off is known:
any JavaScript running on the page could read `localStorage`, so XSS
would mean token theft. Mitigations today: Angular escapes all
interpolated content by default and the frontend does not use
`innerHTML` for user content; the API additionally validates image and
evidence URLs (only `http(s)://` or site paths, never `javascript:`),
sends security headers (`nosniff`, `X-Frame-Options: DENY`, CSP
`frame-ancestors 'none'`, referrer and permissions policies), limits
request bodies to 1 MB, and the access token lives only 60 minutes.
The documented next step is moving the refresh token to an
`httpOnly`, `Secure`, `SameSite` cookie (with CSRF protection), which
JavaScript cannot read at all.

## Database changes without Alembic — why, and the next step

Schema changes so far are additive only: new tables via
`create_all`, new columns via a small `migrate_columns` helper that
only ever adds columns with safe defaults, plus one guarded
`DROP NOT NULL`. This was chosen deliberately for Phase 1: the live
database holds real data, the team is one person, and additive
changes deploy with the code and cannot destroy data. Old-schema
tests build a pre-upgrade database and prove the migration keeps
every row. Startup work (migrations and idempotent seeding) runs
under a PostgreSQL advisory lock so concurrent serverless instances
cannot race each other, and connections use `pool_pre_ping` so a
connection dropped while an instance slept (or Neon auto-suspended)
is replaced instead of failing the first request.

The limits are equally clear: additive-only cannot rename, retype or
drop columns, has no downgrade path, and records no migration
history. The next step, before the first non-additive change, is
Alembic with reviewed migration scripts — the additive helpers are
the bridge, not the destination.

## Other hardening in place

- CORS allows only the origins listed in `CORS_ORIGINS`, and only the
  `Authorization` and `Content-Type` headers.
- Every error has one shape (`{"detail": "..."}`); stack traces never
  reach the client. Security headers are also present on 413 and 500
  responses.
- Search input is escaped before it reaches SQL `LIKE`, so `%` and
  `_` are literal characters, not wildcards; all other queries are
  parameterised by SQLAlchemy.
- Secrets live only in environment variables (`.env` locally, Vercel
  settings in production) and `.env` is git-ignored. `.env.example`
  contains placeholders only.
- Dates that decide "today" (check-in, travel date) are computed in
  Asia/Karachi time, not the server's UTC clock.
- No fake data: ratings come only from approved reviews, road status
  only from verified reports, advisories are published manually
  (there is no live weather feed), and emergency numbers are seeded
  only where they are well-known public numbers.
