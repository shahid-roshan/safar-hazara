# Safar Hazara — Architecture

Phase 1 architecture as it exists in the code today (December 2026).
This document describes the system that is built, not the roadmap:
where something is a future phase, it says so. The Phase 4 AI design
lives in [agent-integration-plan.md](agent-integration-plan.md).

## Shape of the system

Safar Hazara is a **modular monolith**: one FastAPI backend, one
Angular frontend, one PostgreSQL database. There are no microservices.
The supervisor's roadmap recommends exactly this starting point —
extract services only when the platform outgrows one deployable unit —
and the module boundaries below are drawn so that extraction stays
possible later (the future AI service is the first candidate).

```
Browser (Angular SPA, Netlify)
        |  HTTPS, JSON, Authorization: Bearer <JWT>
        v
FastAPI backend (Vercel)  ----  OpenAPI docs at /docs
  main.py composes one router set per domain module
        |  SQLAlchemy
        v
PostgreSQL (Neon)
```

## Backend modules

Each domain is one module in `backend/`. A module owns its Pydantic
input/output schemas, its domain logic (plain functions over a
SQLAlchemy session), and its routers (public, owner/operator, admin).
Shared tables live in `models.py`; there is no separate
routers/services/models package split. That is a deliberate trade-off
at this size: everything about one domain is readable in one file,
while the contract between modules is the typed schema and the
database model, not another module's internals. Cross-module imports
are few and one-directional (for example `planner` reuses
`roads.segment_statuses` and `places.distance_km`; `community` reuses
the same segment-status function for map layers, so road status has
exactly one implementation).

| Module | Responsibility |
| --- | --- |
| `main.py` | App composition, CORS, security headers, request-size limit, uniform error shape, startup (tables, additive migrations, idempotent seeders, admin bootstrap), legacy destination reports, admin stats |
| `auth.py` | Registration/login, JWT access + rotating refresh tokens, PBKDF2 hashing, RBAC dependency (`require_roles`), rate limiter, audit-log helper |
| `places.py` | Geography hierarchy (country → province → division → district), destinations, gallery, nearby places |
| `roads.py` | Routes, road segments, verified segment status, community report submission, moderator verification queue |
| `hotels.py` | Hotels, rooms, booking requests; owner panel; admin verification |
| `transport.py` | Jeep/vehicle operators, indicative fare guide, transport requests; operator panel |
| `assistance.py` | Manually published advisories, emergency directory |
| `planner.py` | Deterministic trip planner + budget calculator, saved/shared trips |
| `community.py` | Moderated reviews, favourites, in-app notifications, map layers, audit-log reading |
| `notify.py` | In-app notification creation used by other modules |
| `ratings.py` | Rating averages computed from approved reviews only |
| `validation.py` | Shared input checks (search escaping, URL checks, date rules) |
| `models.py` | All SQLAlchemy tables and role constants |
| `database.py` | Engine/session from `DATABASE_URL` (psycopg driver, pool pre-ping for serverless + Neon) |
| `seed.py` | Idempotent starting data |

## Data model

PostgreSQL in production, SQLite in tests (the test suite never
touches the real database). Tables: geography (`countries`,
`provinces`, `divisions`, `districts`), `destinations`,
`destination_images`, `routes`, `road_segments`, `reports`, `hotels`,
`hotel_rooms`, `booking_requests`, `transport_operators`,
`transport_fares`, `transport_requests`, `advisories`,
`emergency_contacts`, `users`, `refresh_tokens`, `trips`, `reviews`,
`favourites`, `notifications`, `audit_logs`. Detail:
[03-database.md](03-database.md).

Design rules that matter:

- **Geography is data, not code.** Hazara is rows, not constants; a
  new division or district is added through the admin API. Expansion
  to the rest of KP or Pakistan needs no schema change.
- **Road status lives on segments**, not destinations, and is derived
  from reports at read time — it is never stored as a fact that can
  go stale silently.
- **Soft delete** (`deleted_at`) where history matters; public reads
  always filter it out.
- **Additive change only.** Startup runs `create_all` plus small
  additive column migrations under a PostgreSQL advisory lock (so
  concurrent serverless cold starts cannot race), then idempotent
  `ensure_*` seeders that never overwrite admin edits. There is no
  Alembic yet; that is a known limit, recorded in
  [06-security-and-defence-notes.md](06-security-and-defence-notes.md).

## Trust boundaries (the core design decision)

The platform's value is verified local data, so the API enforces who
may publish what:

- **Public reads return published/verified records only.** Draft or
  deleted destinations do not leak through hotels, advisories,
  emergency contacts, reviews or map layers; the same filter is
  applied on every public query, including joined ones.
- **Road status is verified-only.** A segment's `current_status`
  comes solely from moderator-approved reports inside their 48-hour
  freshness window. No fresh approved report means `unknown` (with
  `stale=true` when an older approved report exists). Seed data never
  creates a status.
- **Prices are indicative.** Hotel and fare responses say so
  (`is_indicative`, verification badge separate from publication);
  booking and transport are *requests* the business confirms. There
  are no payments in Phase 1.
- **Advisories are manual.** Staff publish them from named sources
  with a validity window. There is no live weather feed and nothing
  in the API pretends otherwise.
- **Ratings are real.** Averages come from approved reviews only;
  no reviews means `rating_average: null`, never invented stars.
- **Writes are authenticated and role-checked** (nine roles, RBAC on
  the API, ownership checks returning 404 for other users' records),
  with three deliberate guest exceptions that can only create
  *pending* state: road reports (moderator approval before
  publication), booking requests and transport requests (business
  confirmation before anything is agreed). Guest submissions are
  rate-limited and duplicate-checked.
- **Sensitive actions are audit-logged** (role changes, verification,
  moderation decisions, admin CRUD); only the super admin reads the
  log.

Security detail and known limits:
[06-security-and-defence-notes.md](06-security-and-defence-notes.md).

## API contract

REST/JSON, documented by OpenAPI at `/docs` (generated from the code,
so it cannot drift from it). Conventions:

- Every non-204 success response has a typed Pydantic
  `response_model`; list endpoints return a JSON list with the total
  in the `X-Total-Count` header.
- Key public endpoints (destinations, routes/segments, hotels,
  transport fares/operators, planner plan/budget, advisories,
  emergency contacts, map layers) carry an OpenAPI summary,
  description and response example stating the trust rules above.
  These are the endpoints Phase 4 agents will call as tools, and
  `backend/tests/test_agent_ready.py` fails if that documentation or
  typing regresses.
- Errors always use one shape, `{"detail": "..."}`, with no stack
  traces; validation failures are 422, unknown/draft records 404.
- The planner is deterministic: same inputs, same plan. Every budget
  line carries a `basis` (`fare_guide`, `indicative_hotel_price`,
  `destination_data`, `estimate`, `included`, `not_included`) so a
  reader — human or agent — can tell fact from estimate.

Full endpoint list: [04-api.md](04-api.md).

## Request flow example

`POST /planner/plan` (guest allowed, rate limited) loads the
published destination, finds a route through published segments,
reads each segment's verified status, pulls published fare-guide rows
and indicative hotel room prices, applies the budget formulas
(fuel = distance / average × price, per the roadmap), and returns a
typed plan with itinerary, budget lines with basis labels, warnings
(closed segments, active advisories, family-suitability) and stated
assumptions. Nothing in the response is generated text; every number
traces to a row or a labelled estimate.

## Deployment

| Part | Where | Notes |
| --- | --- | --- |
| Frontend | Netlify | `safar-hazara-web/netlify.toml` builds the Angular app and rewrites all routes to `index.html` (SPA). The API base URL is chosen by hostname in `src/app/config.ts`. |
| Backend | Vercel | FastAPI app served at the project's Vercel domain. There is no `vercel.json` in this repository; project settings live in the Vercel dashboard. |
| Database | Neon (PostgreSQL) | Connection string only via the `DATABASE_URL` environment variable. |
| Secrets | Environment variables | `DATABASE_URL`, `JWT_SECRET` (required with a real database — the server refuses to start without it), `CORS_ORIGINS`, optional `ADMIN_EMAIL`/`ADMIN_PASSWORD`, optional planner price overrides. Names only are documented in `backend/.env.example`; values are never committed. |

Local development and test commands are in the repository
[README](../README.md). Backend tests run against in-memory SQLite
with the real FastAPI app; frontend tests run under Vitest.

## Known limits and next steps

Recorded honestly, with the intended fix for each, in
[06-security-and-defence-notes.md](06-security-and-defence-notes.md):
in-memory rate limiting on serverless, browser token storage,
additive migrations instead of Alembic, no background job queue
(notifications are in-app and synchronous), no PostGIS (distances are
haversine over stored coordinates), no caching layer beyond a short
`Cache-Control` on map layers. None of these block Phase 2; each has
a named trigger for when it becomes worth doing.
