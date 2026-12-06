import hashlib
import hmac
import os
import secrets
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from typing import Literal

import jwt
from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from database import Base, SessionLocal, engine
from models import Destination, Hotel, Report, User

# Kin websites ko API se baat karne ki ijazat hai. Live site ka address Render ke
# environment variable CORS_ORIGINS mein likhte hain (comma se alag karke).
ALLOWED_ORIGINS = os.getenv("CORS_ORIGINS", "http://localhost:4200,http://127.0.0.1:4200").split(",")


# ---------- Password hashing ----------
# Password seedha kabhi save nahi hota. Har password ke saath ek random "salt"
# mila kar PBKDF2 hash banta hai; database mein sirf "salt$hash" save hota hai.

def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 200_000).hex()
    return f"{salt}${digest}"


def verify_password(password: str, stored: str) -> bool:
    try:
        salt, digest = stored.split("$")
    except ValueError:
        return False
    new_digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 200_000).hex()
    return hmac.compare_digest(new_digest, digest)


def ensure_admin() -> None:
    """Server start hone par admin user bana deta hai; agar admin pehle se ho aur setting mein password badla gaya ho, to password update bhi ho jata hai.

    Email/password code mein NAHI likhe - server ki mehfooz settings
    (environment variables ADMIN_EMAIL / ADMIN_PASSWORD) se aate hain.
    """
    email = os.getenv("ADMIN_EMAIL")
    password = os.getenv("ADMIN_PASSWORD")
    if not email or not password:
        return
    db = SessionLocal()
    try:
        user = db.scalar(select(User).where(User.email == email))
        if user is None:
            db.add(User(email=email, password_hash=hash_password(password)))
            db.commit()
        elif not verify_password(password, user.password_hash):
            # Setting (environment variable) mein password badla gaya ho
            # to purana admin bhi naye password par aa jata hai.
            user.password_hash = hash_password(password)
            db.commit()
    finally:
        db.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Jo table database mein nahi, wo ban jati hai. Purani tables ko kuch nahi hota.
    Base.metadata.create_all(engine)
    ensure_admin()
    yield


app = FastAPI(title="Safar Hazara API", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in ALLOWED_ORIGINS],
    allow_methods=["GET", "POST", "PUT", "DELETE"],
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


# ---------- Admin login (JWT token) ----------
# Login par server ek signed token (JWT) deta hai. Dashboard ki har request ke
# saath yehi token wapas aata hai; token na ho ya ghalat ho to kaam ruk jata hai.
# Token ki chabi (secret) bhi server ki mehfooz setting se aati hai.

JWT_SECRET = os.getenv("JWT_SECRET") or os.getenv("DATABASE_URL", "safar-hazara-local-secret")
TOKEN_HOURS = 24

bearer_scheme = HTTPBearer()


def create_token(email: str) -> str:
    payload = {
        "sub": email,
        "exp": datetime.now(timezone.utc) + timedelta(hours=TOKEN_HOURS),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm="HS256")


def get_current_admin(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
) -> str:
    """Har admin request se pehle chalta hai. Token ghalat/expired ho to 401."""
    try:
        payload = jwt.decode(credentials.credentials, JWT_SECRET, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail="Login dobara karein")
    return payload["sub"]


class LoginIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    email: str = Field(min_length=3, max_length=100)
    password: str = Field(min_length=1, max_length=100)


@app.post("/auth/login")
def login(data: LoginIn, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == data.email))
    if user is None or not verify_password(data.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Email ya password ghalat hai")
    return {"access_token": create_token(user.email), "token_type": "bearer"}


# ---------- Admin dashboard ke kaam (sirf login ke baad) ----------

class DestinationIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=2, max_length=100)
    slug: str = Field(min_length=2, max_length=100, pattern=r"^[a-z0-9-]+$")
    description: str = Field(min_length=5)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    best_season: str | None = Field(default=None, max_length=100)
    transport: str | None = None
    packing_tips: str | None = None
    local_tips: str | None = None
    image_url: str | None = Field(default=None, max_length=500)


class HotelIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    destination_id: int
    name: str = Field(min_length=2, max_length=150)
    description: str | None = None
    price_min: int = Field(ge=0)
    price_max: int = Field(ge=0)
    services: str | None = None
    phone: str | None = Field(default=None, max_length=30)
    image_url: str | None = Field(default=None, max_length=500)


class AdminReportOut(ReportOut):
    destination_id: int
    destination_name: str


@app.get("/admin/stats")
def admin_stats(admin: str = Depends(get_current_admin), db: Session = Depends(get_db)):
    return {
        "destinations": db.scalar(select(func.count()).select_from(Destination)),
        "hotels": db.scalar(select(func.count()).select_from(Hotel)),
        "reports": db.scalar(select(func.count()).select_from(Report)),
    }


@app.post("/admin/destinations", response_model=DestinationOut, status_code=201)
def admin_create_destination(
    data: DestinationIn, admin: str = Depends(get_current_admin), db: Session = Depends(get_db)
):
    if db.scalar(select(Destination).where(Destination.slug == data.slug)) is not None:
        raise HTTPException(status_code=400, detail="Is slug ki jagah pehle se maujood hai")
    destination = Destination(**data.model_dump())
    db.add(destination)
    db.commit()
    db.refresh(destination)
    return destination


@app.put("/admin/destinations/{destination_id}", response_model=DestinationOut)
def admin_update_destination(
    destination_id: int,
    data: DestinationIn,
    admin: str = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    destination = db.get(Destination, destination_id)
    if destination is None:
        raise HTTPException(status_code=404, detail="Destination not found")
    clash = db.scalar(
        select(Destination).where(
            Destination.slug == data.slug, Destination.id != destination_id
        )
    )
    if clash is not None:
        raise HTTPException(status_code=400, detail="Is slug ki jagah pehle se maujood hai")
    for field, value in data.model_dump().items():
        setattr(destination, field, value)
    db.commit()
    db.refresh(destination)
    return destination


@app.delete("/admin/destinations/{destination_id}", status_code=204)
def admin_delete_destination(
    destination_id: int, admin: str = Depends(get_current_admin), db: Session = Depends(get_db)
):
    destination = db.get(Destination, destination_id)
    if destination is None:
        raise HTTPException(status_code=404, detail="Destination not found")
    # Pehle is jagah ke hotels aur reports, phir jagah - warna database rok dega
    db.execute(delete(Report).where(Report.destination_id == destination_id))
    db.execute(delete(Hotel).where(Hotel.destination_id == destination_id))
    db.delete(destination)
    db.commit()
    return None


@app.post("/admin/hotels", response_model=HotelOut, status_code=201)
def admin_create_hotel(
    data: HotelIn, admin: str = Depends(get_current_admin), db: Session = Depends(get_db)
):
    if db.get(Destination, data.destination_id) is None:
        raise HTTPException(status_code=404, detail="Destination not found")
    hotel = Hotel(**data.model_dump())
    db.add(hotel)
    db.commit()
    db.refresh(hotel)
    return hotel


@app.put("/admin/hotels/{hotel_id}", response_model=HotelOut)
def admin_update_hotel(
    hotel_id: int,
    data: HotelIn,
    admin: str = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    hotel = db.get(Hotel, hotel_id)
    if hotel is None:
        raise HTTPException(status_code=404, detail="Hotel not found")
    if db.get(Destination, data.destination_id) is None:
        raise HTTPException(status_code=404, detail="Destination not found")
    for field, value in data.model_dump().items():
        setattr(hotel, field, value)
    db.commit()
    db.refresh(hotel)
    return hotel


@app.delete("/admin/hotels/{hotel_id}", status_code=204)
def admin_delete_hotel(
    hotel_id: int, admin: str = Depends(get_current_admin), db: Session = Depends(get_db)
):
    hotel = db.get(Hotel, hotel_id)
    if hotel is None:
        raise HTTPException(status_code=404, detail="Hotel not found")
    db.delete(hotel)
    db.commit()
    return None


@app.get("/admin/reports", response_model=list[AdminReportOut])
def admin_list_reports(admin: str = Depends(get_current_admin), db: Session = Depends(get_db)):
    # Saari reports (purani bhi), jagah ke naam ke saath, nayi sab se pehle
    rows = db.execute(
        select(Report, Destination.name)
        .join(Destination, Report.destination_id == Destination.id)
        .order_by(Report.created_at.desc(), Report.id.desc())
        .limit(100)
    ).all()
    return [
        {
            "id": report.id,
            "status": report.status,
            "reporter_name": report.reporter_name,
            "note": report.note,
            "created_at": report.created_at,
            "destination_id": report.destination_id,
            "destination_name": destination_name,
        }
        for report, destination_name in rows
    ]


@app.delete("/admin/reports/{report_id}", status_code=204)
def admin_delete_report(
    report_id: int, admin: str = Depends(get_current_admin), db: Session = Depends(get_db)
):
    report = db.get(Report, report_id)
    if report is None:
        raise HTTPException(status_code=404, detail="Report not found")
    db.delete(report)
    db.commit()
    return None
