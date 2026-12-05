import os
from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from database import SessionLocal
from models import Destination, Hotel, Report

# Kin websites ko API se baat karne ki ijazat hai. Live site ka address Render ke
# environment variable CORS_ORIGINS mein likhte hain (comma se alag karke).
ALLOWED_ORIGINS = os.getenv("CORS_ORIGINS", "http://localhost:4200,http://127.0.0.1:4200").split(",")

app = FastAPI(title="Safar Hazara API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in ALLOWED_ORIGINS],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


# Report ko rasta ka taaza haal tab tak maana jata hai jab tak yeh ghante guzar na jayen
RECENT_HOURS = 48


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


class DestinationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    slug: str
    description: str
    latitude: float
    longitude: float
    best_season: str | None = None
    transport: str | None = None
    packing_tips: str | None = None
    local_tips: str | None = None
    image_url: str | None = None


class HotelOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    destination_id: int
    name: str
    description: str | None = None
    price_min: int
    price_max: int
    services: str | None = None
    phone: str | None = None
    image_url: str | None = None


RoadStatus = Literal["open", "difficult", "closed"]


class ReportIn(BaseModel):
    """Jo cheez tourist form se bhejta hai. Ghalat data yahin reject ho jata hai."""
    model_config = ConfigDict(str_strip_whitespace=True)

    status: RoadStatus
    reporter_name: str = Field(min_length=2, max_length=50)
    note: str | None = Field(default=None, max_length=300)


class ReportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    status: RoadStatus
    reporter_name: str
    note: str | None = None
    created_at: datetime


class ReportsOut(BaseModel):
    current_status: Literal["open", "difficult", "closed", "unknown"]
    reports: list[ReportOut]


def find_destination(slug: str, db: Session) -> Destination:
    destination = db.scalar(select(Destination).where(Destination.slug == slug))
    if destination is None:
        raise HTTPException(status_code=404, detail="Destination not found")
    return destination


@app.get("/")
def home():
    return {"message": "Safar Hazara API chal rahi hai"}


@app.get("/destinations", response_model=list[DestinationOut])
def list_destinations(db: Session = Depends(get_db)):
    return db.scalars(select(Destination)).all()


@app.get("/destinations/{slug}", response_model=DestinationOut)
def get_destination(slug: str, db: Session = Depends(get_db)):
    return find_destination(slug, db)


@app.get("/destinations/{slug}/reports", response_model=ReportsOut)
def list_reports(slug: str, db: Session = Depends(get_db)):
    destination = find_destination(slug, db)

    # Aakhri 10 reports, nayi sab se pehle
    reports = db.scalars(
        select(Report)
        .where(Report.destination_id == destination.id)
        .order_by(Report.created_at.desc(), Report.id.desc())
        .limit(10)
    ).all()

    # Taaza haal = pichle 48 ghante ki sab se nayi report. Koi nahi to "unknown".
    since = datetime.now(timezone.utc) - timedelta(hours=RECENT_HOURS)
    latest_recent = db.scalar(
        select(Report)
        .where(Report.destination_id == destination.id, Report.created_at >= since)
        .order_by(Report.created_at.desc(), Report.id.desc())
        .limit(1)
    )
    current_status = latest_recent.status if latest_recent else "unknown"

    return {"current_status": current_status, "reports": reports}


@app.post("/destinations/{slug}/reports", response_model=ReportOut, status_code=201)
def create_report(slug: str, data: ReportIn, db: Session = Depends(get_db)):
    destination = find_destination(slug, db)
    report = Report(destination_id=destination.id, **data.model_dump())
    db.add(report)
    db.commit()
    db.refresh(report)
    return report


@app.get("/hotels", response_model=list[HotelOut])
def list_hotels(destination_id: int | None = None, db: Session = Depends(get_db)):
    query = select(Hotel)
    if destination_id is not None:
        query = query.where(Hotel.destination_id == destination_id)
    return db.scalars(query).all()


@app.get("/hotels/{hotel_id}", response_model=HotelOut)
def get_hotel(hotel_id: int, db: Session = Depends(get_db)):
    hotel = db.get(Hotel, hotel_id)
    if hotel is None:
        raise HTTPException(status_code=404, detail="Hotel not found")
    return hotel