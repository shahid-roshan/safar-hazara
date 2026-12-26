# Safar Hazara

**Explore, Plan, Travel Safely.** A tourism management and travel planning platform for the
Hazara Division of Khyber Pakhtunkhwa, Pakistan — built because the hardest question before a
trip to Naran, Shogran or Babusar is simple: *is the road open right now, and what will the
trip actually cost?*

Safar Hazara answers that from verified local data instead of scattered social media posts:
route-segment road status checked by moderators, real hotels and jeep operators with
indicative prices, a manual trip planner with a budget calculator, official-style travel
advisories, and an emergency directory — all on one map.

## What is inside (Phase 1)

- **Accounts and roles** — register/login with short-lived JWT access tokens and rotating
  refresh tokens. Nine roles (tourist, local contributor, verified reporter, hotel owner,
  transport operator, tour guide, moderator, regional admin, super admin) with role-based
  access enforced on the API and in the UI.
- **Destination management** — geography hierarchy (country → province → division → district →
  destination → attraction), so nothing is hardcoded to Hazara. Gallery, categories,
  altitude, entry fees, family suitability, accessibility, mobile coverage and restrictions.
- **Road and route status** — routes split into segments (e.g. Balakot → Kaghan → Naran →
  Babusar Top) with status, condition, vehicle suitability, closure reason and alternative
  routes. Community reports go through moderator verification before they are published, and
  stale reports expire instead of misleading travellers.
- **Hotels** — directory with rooms, indicative price ranges, verified-listing badge and
  booking *requests*. The hotel confirms the final price; payment happens at the hotel.
  No online payments in Phase 1.
- **Local transport** — jeep and vehicle operators with routes, indicative fares and
  transport requests, confirmed by the operator.
- **Trip planner and budget calculator** — day-by-day plan from templates and database
  filtering, with fuel, stay, food, local transport, tickets and toll estimates
  in economy / standard / premium tiers. Plans can be saved and shared by link.
- **AI assistant (Phase 4a)** — a read-only "Ask Safar" chat on every page
  (`POST /ai/chat`): supervisor intent routing to destination/hotel/road/advisory/
  emergency/budget tools over the same verified data, BM25-style retrieval with
  source citations, English/Roman Urdu, and guardrails that refuse to invent road
  conditions, prices or emergency numbers. Optional Gemini phrasing via
  `GEMINI_API_KEY`; without a key a deterministic grounded composer answers.
  See [docs/ai-assistant.md](docs/ai-assistant.md).
- **Advisories and emergency help** — manually published weather/travel advisories (never
  fake live weather) and an emergency directory: KP tourist helpline 1422, NHMP 130,
  Rescue 1122, hospitals, police, mechanics and fuel stations.
- **Interactive map** — Leaflet/OpenStreetMap with switchable layers for destinations,
  hotels, road-segment status colours and emergency contacts.
- **Community** — moderated reviews with real rating averages (no invented stars),
  favourites that follow your account, and in-app notifications when a booking request,
  transport request, road report, review or advisory concerns you.
- **Admin dashboard** — verification queues, request handling, user/role management, real
  platform statistics and an audit log of every important action.

## Screenshots

**Home — all destinations**
![Home](screenshots/home.png)

**Destination detail — Naran**
![Destination detail](screenshots/detail.png)

**Road status reports**
![Road reports](screenshots/report.png)

## Tech stack

| Part | Technology |
| --- | --- |
| Frontend | Angular (standalone components, lazy routes), TypeScript |
| Backend | Python, FastAPI (modular monolith, one module per domain) |
| Database | PostgreSQL (Neon), SQLAlchemy |
| Auth | JWT access + rotating refresh tokens, PBKDF2 password hashing, RBAC |
| Map | Leaflet + OpenStreetMap |
| Tests | pytest (backend), Vitest (frontend) |

## Project structure

```
backend/                 FastAPI server
  main.py                app, middleware, legacy report endpoints, admin stats
  auth.py                accounts, tokens, roles, audit helper
  places.py              geography and destinations
  roads.py               routes, segments, verified road reports
  hotels.py              hotels, rooms, booking requests
  transport.py           operators, fares, transport requests
  assistance.py          advisories and emergency directory
  planner.py             trip planner and budget calculator
  ai_assistant.py        Phase 4a read-only AI assistant (supervisor + tools + RAG)
  community.py           reviews, favourites, notifications, map layers, audit log
  notify.py              in-app notification creation
  ratings.py             rating averages from approved reviews only
  models.py              database tables
  database.py            engine/session from DATABASE_URL
  validation.py          shared input checks (search escaping, URLs, PK dates)
  seed.py                starting data (idempotent)
  tests/                 pytest suite (SQLite, never touches the real database)
safar-hazara-web/        Angular app
  src/app/config.ts      backend address
  src/app/               one folder per feature (home, map, planner, hotels, ...)
docs/                    requirements, scope, database, API, changes, security notes,
                         architecture, Phase 4 agent integration plan
```

## How to run

**1. Backend** (http://127.0.0.1:8000)

```
cd backend
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env        (then write your real DATABASE_URL and a long random
                               JWT_SECRET inside .env — production refuses to start
                               without JWT_SECRET; see docs/06-security-and-defence-notes.md)
python seed.py                (creates tables and adds the starting data)
uvicorn main:app --reload
```

API docs: http://127.0.0.1:8000/docs

**2. Frontend** (http://localhost:4200)

```
cd safar-hazara-web
npm install
npm start
```

**3. Tests**

```
cd backend
pip install -r requirements-dev.txt
pytest
```

```
cd safar-hazara-web
npm test
```

## Honest scope

Phase 1 is the verified-data platform. Deliberately **not** included yet:

- **No online payments or confirmed bookings** — requests only, payment at the hotel.
  (Phase 3: payment gateways, commissions, cancellations.)
- **AI is read-only so far** — the Phase 4a assistant answers from verified data
  with citations and never invents a road condition or a hotel price, but it cannot
  book, report or change anything yet. Vector RAG (4b), live weather (4c) and
  confirmed write tools (4d) come next; the planner itself stays manual and
  rule-based.
- **No live weather feed** — advisories are published manually by admins.
- **No email/SMS/WhatsApp notifications** — notifications are in-app only.
  (Phase 2: vendor self-registration, offline guides/PWA, more notification channels.)

Roadmap: Phase 2 community and marketplace → Phase 3 commercial platform →
Phase 4 AI-powered tourism (recommendations, conversational planning, RAG over verified data).
How the Phase 4 agents will plug into these same verified APIs — supervisor plus
destination/route/weather/hotel/budget/safety specialists, tool calling, RAG,
human-in-the-loop moderation and guardrails — is designed in
[docs/agent-integration-plan.md](docs/agent-integration-plan.md). The current
system design is in [docs/architecture.md](docs/architecture.md).

## Security notes

Passwords are PBKDF2-hashed, refresh tokens rotate and are stored hashed,
roles and ownership are enforced on the API, and community reports/reviews
are moderated before they become public. Known limits (in-memory rate
limiting on serverless, browser token storage, additive migrations instead
of Alembic) and their next steps are documented honestly in
[docs/06-security-and-defence-notes.md](docs/06-security-and-defence-notes.md).
