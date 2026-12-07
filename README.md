# Safar Hazara

**Is the road open right now?** A small full-stack travel website for the Hazara region of
Khyber Pakhtunkhwa, Pakistan. Roads to places like Naran and Babusar often close because of snow or
landslides, and the latest news is scattered across social media. On Safar Hazara, anyone can report the
current road condition of a place, and every destination shows its latest status next to the usual
travel guide (tips, hotels, map).

## Features

- **Destinations list + search** — all places on one page, filtered by name as you type
- **Destination detail** — best season, transport, packing tips and local tips
- **Hotels** — local hotels of that destination with price range and services
- **Ground reports** — a visitor reports the road as Open, Difficult or Closed with a short note; the page shows the current status (the newest report from the last 48 hours, otherwise "unknown") and the recent reports
- **Map** — the destination's location on an OpenStreetMap map (Leaflet)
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
| Frontend | Angular, TypeScript |
| Backend | Python, FastAPI |
| Database | PostgreSQL |
| ORM | SQLAlchemy |
| Map | Leaflet + OpenStreetMap |

## Project structure

```
backend/                 FastAPI server
  main.py                API endpoints
  models.py              database tables (Destination, Hotel)
  database.py            database connection
  seed.py                puts the starting data into the database
  tests/                 pytest tests for the reports API
safar-hazara-web/        Angular app
  src/app/config.ts      backend address
  src/app/destinations/  list page, detail page, API services
docs/                    requirements, scope, database design, API list
```

## How to run

**1. Backend** (runs on http://127.0.0.1:8000)

```
cd backend
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env        (then write your real DATABASE_URL inside .env)
python seed.py                (creates tables and adds the data)
uvicorn main:app --reload
```

API docs open automatically at http://127.0.0.1:8000/docs

**2. Frontend** (runs on http://localhost:4200)

```
cd safar-hazara-web
npm install
npm start
```

**3. Tests**

Backend (pytest, uses an in-memory SQLite database, never your real one):

```
cd backend
pip install -r requirements-dev.txt
pytest
```

Frontend:

```
cd safar-hazara-web
npm test
```

## Not included (yet)

Login/admin, report moderation, trip planner, weather, AI assistant (it will answer questions such as "Can I go to Naran tomorrow?" from the reports and travel tips). These are planned for later versions.
