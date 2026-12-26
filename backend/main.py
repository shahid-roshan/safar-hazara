import os
from contextlib import asynccontextmanager, contextmanager
from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import FastAPI, Depends, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, inspect, or_, select, text
from sqlalchemy.orm import Session

from auth import (
    admin_router as admin_users_router,
    get_db,
    get_optional_user,
    hash_password,
    require_roles,
    router as auth_router,
    verify_password,
)
from database import Base, SessionLocal, engine
from models import (
    ADMIN_ROLES,
    Advisory,
    BookingRequest,
    Destination,
    District,
    EmergencyContact,
    Favourite,
    Hotel,
    Report,
    Review,
    Role,
    TransportOperator,
    TransportRequest,
    Trip,
    User,
)
from places import admin_router as places_admin_router
from places import ensure_geography, router as places_router
from roads import admin_router as roads_admin_router
from roads import ensure_routes, report_limiter, source_for
from roads import router as roads_router
from auth import client_ip
from hotels import admin_router as hotels_admin_router
from hotels import ensure_hotels
from hotels import owner_router as hotels_owner_router
from hotels import router as hotels_router
from transport import admin_router as transport_admin_router
from transport import ensure_transport
from transport import me_router as transport_me_router
from transport import operator_router as transport_operator_router
from transport import router as transport_router
from assistance import admin_router as assistance_admin_router
from assistance import ensure_assistance, is_active
from assistance import router as assistance_router
from planner import router as planner_router
from planner import trips_router
from community import admin_router as community_admin_router
from community import router as community_router
from ai_assistant import router as ai_router
from seed import ensure_english_content

# Tests aur purana code hash_password yahin se lete hain.
__all__ = ["app", "get_db", "hash_password"]

# Kin websites ko API se baat karne ki ijazat hai. Live site ka address Vercel ke
# environment variable CORS_ORIGINS mein likhte hain (comma se alag karke).
ALLOWED_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ORIGINS", "http://localhost:4200,http://127.0.0.1:4200"
    ).split(",")
    if origin.strip()
]


def ensure_admin() -> None:
    """Server start hone par admin user bana deta hai; agar admin pehle se ho aur setting mein password badla gaya ho, to password update bhi ho jata hai.

    Email/password code mein NAHI likhe - server ki mehfooz settings
    (environment variables ADMIN_EMAIL / ADMIN_PASSWORD) se aate hain.
    """
    # Login email hamesha chhote harfon mein dhoondhta hai, is liye
    # admin ka email bhi waisay hi save hota hai — warna setting mein
    # bara harf likha ho to admin login hi nahi kar sakta tha.
    email = (os.getenv("ADMIN_EMAIL") or "").strip().lower() or None
    password = os.getenv("ADMIN_PASSWORD")
    if not email or not password:
        return
    db = SessionLocal()
    try:
        user = db.scalar(select(User).where(User.email == email))
        if user is None:
            db.add(
                User(
                    name="Admin",
                    email=email,
                    password_hash=hash_password(password),
                    role=Role.SUPER_ADMIN.value,
                    is_active=True,
                )
            )
            db.commit()
            return
        changed = False
        if not verify_password(password, user.password_hash):
            # Setting (environment variable) mein password badla gaya ho
            # to purana admin bhi naye password par aa jata hai.
            user.password_hash = hash_password(password)
            changed = True
        # Purana single-admin record Module 1 ke baad super admin hai.
        if user.role != Role.SUPER_ADMIN.value:
            user.role = Role.SUPER_ADMIN.value
            changed = True
        if not user.is_active:
            user.is_active = True
            changed = True
        if not user.name:
            user.name = "Admin"
            changed = True
        if changed:
            db.commit()
    finally:
        db.close()


# Module 1 mein users table mein jo naye columns aaye. Live database (Neon)
# par ye sirf ADD hote hain, purana data bilkul mehfooz rehta hai — is liye
# har column ka default bhi diya hai taake purani rows khaali na rahein.
USER_NEW_COLUMNS = {
    "name": "VARCHAR(100) DEFAULT ''",
    "phone": "VARCHAR(30)",
    "role": "VARCHAR(30) DEFAULT 'tourist'",
    "is_active": "BOOLEAN DEFAULT true",
    "updated_at": "TIMESTAMP",
}


# Module 2 mein destinations table mein jo naye columns aaye. Wahi usool:
# sirf ADD, purana data mehfooz, har column ka default maujood.
DESTINATION_NEW_COLUMNS = {
    "district_id": "INTEGER",
    "parent_id": "INTEGER",
    "category": "VARCHAR(30) DEFAULT 'valley'",
    "altitude_m": "INTEGER",
    "history": "TEXT",
    "entry_fee": "VARCHAR(120)",
    "accessibility": "TEXT",
    "family_suitable": "BOOLEAN",
    "facilities": "TEXT",
    "mobile_coverage": "VARCHAR(200)",
    "restrictions": "TEXT",
    "is_featured": "BOOLEAN DEFAULT false",
    "status": "VARCHAR(20) DEFAULT 'published'",
    "updated_at": "TIMESTAMP",
    "deleted_at": "TIMESTAMP",
}


# Module 3 mein reports table mein jo naye columns aaye. verification_status
# ka default 'approved' hai kyun ke purani reports pehle se publish shuda
# theen; nayi segment reports code mein hamesha 'pending' se banti hain.
REPORT_NEW_COLUMNS = {
    "segment_id": "INTEGER",
    "condition": "VARCHAR(25)",
    "closure_reason": "VARCHAR(20)",
    "submitted_by": "INTEGER",
    "source": "VARCHAR(30) DEFAULT 'tourist'",
    "evidence_url": "VARCHAR(500)",
    "verification_status": "VARCHAR(15) DEFAULT 'approved'",
    "moderator_id": "INTEGER",
    "moderated_at": "TIMESTAMP",
    "rejection_reason": "VARCHAR(300)",
    "expires_at": "TIMESTAMP",
}


# Module 4 mein hotels table mein jo naye columns aaye. verification_status
# ka default 'unverified' hai: purani curated listings ko ensure_hotels()
# verified karta hai, har purani row ko andaze se badge nahi milta.
HOTEL_NEW_COLUMNS = {
    "owner_id": "INTEGER",
    "hotel_type": "VARCHAR(20) DEFAULT 'hotel'",
    "verification_status": "VARCHAR(15) DEFAULT 'unverified'",
    "star_category": "INTEGER",
    "address": "VARCHAR(300)",
    "latitude": "FLOAT",
    "longitude": "FLOAT",
    "whatsapp": "VARCHAR(30)",
    "check_in_time": "VARCHAR(10)",
    "check_out_time": "VARCHAR(10)",
    "family_policy": "TEXT",
    "cancellation_policy": "TEXT",
    "status": "VARCHAR(20) DEFAULT 'published'",
    "updated_at": "TIMESTAMP",
    "deleted_at": "TIMESTAMP",
}


# Module 8 mein emergency_contacts mein map pin ke coordinates aaye.
EMERGENCY_NEW_COLUMNS = {
    "latitude": "FLOAT",
    "longitude": "FLOAT",
}


def migrate_columns(table: str, columns: dict, bind=None) -> None:
    """Purani table mein naye columns sirf ADD karta hai, data mehfooz.

    Table/column ke naam code ke andar ke hain (user input kabhi nahi),
    is liye ALTER mein seedha likhna mehfooz hai. PostgreSQL par
    IF NOT EXISTS bhi lagta hai taake do serverless instances ek hi
    waqt mein start hon to dusra "column pehle se hai" par na gire.
    """
    bind = bind or engine
    inspector = inspect(bind)
    if table not in inspector.get_table_names():
        return
    existing = {column["name"] for column in inspector.get_columns(table)}
    missing = {name: ddl for name, ddl in columns.items() if name not in existing}
    if not missing:
        return
    if_not_exists = "IF NOT EXISTS " if bind.dialect.name == "postgresql" else ""
    with bind.begin() as connection:
        for name, ddl in missing.items():
            connection.execute(
                text(f"ALTER TABLE {table} ADD COLUMN {if_not_exists}{name} {ddl}")
            )


def migrate_user_columns() -> None:
    """users table mein Module 1 ke columns hain ya nahi, check karke add karta hai.

    create_all sirf nayi tables banata hai, purani table mein column nahi
    jodta — ye chhota sa qadam wahi kami poori karta hai. SQLite (tests) aur
    PostgreSQL (Neon) dono par chalta hai.
    """
    migrate_columns("users", USER_NEW_COLUMNS)


def migrate_reports_destination_nullable(bind=None) -> None:
    """Purani reports table mein destination_id lazmi (NOT NULL) tha.

    Segment wali report mein destination khaali ho sakta hai (Balakot ya
    Kiwai platform par destination nahi hain), is liye ye pabandi hatani
    hai. PostgreSQL par seedha ALTER chal jata hai; SQLite par table
    dobara banani parti hai — data pehle nayi table mein copy hota hai,
    kuch delete nahi hota.
    """
    bind = bind or engine
    inspector = inspect(bind)
    if "reports" not in inspector.get_table_names():
        return
    columns = {c["name"]: c for c in inspector.get_columns("reports")}
    destination_column = columns.get("destination_id")
    if destination_column is None or destination_column["nullable"]:
        return
    if bind.dialect.name == "postgresql":
        with bind.begin() as connection:
            connection.execute(
                text("ALTER TABLE reports ALTER COLUMN destination_id DROP NOT NULL")
            )
        return
    # SQLite: purani table ka data mehfooz rakh kar nayi shakal banate hain.
    from models import Report

    column_names = [c["name"] for c in inspector.get_columns("reports")]
    shared = [name for name in column_names if name in Report.__table__.columns]
    with bind.begin() as connection:
        connection.execute(text("ALTER TABLE reports RENAME TO reports_old_module3"))
        Report.__table__.create(connection)
        # cols sirf model ke apne column naam hain (upar filter hue),
        # user input kabhi nahi — is liye seedha likhna mehfooz hai.
        cols = ", ".join(shared)
        connection.execute(
            text(
                f"INSERT INTO reports ({cols}) SELECT {cols} FROM reports_old_module3"  # noqa: S608
            )
        )
        connection.execute(text("DROP TABLE reports_old_module3"))


# Startup ke kaam (tables, columns, seed) ke liye ek hi taala number.
# Ye number sirf is project ke liye hai; database mein koi table nahi banti.
_STARTUP_LOCK_KEY = 727_272


@contextmanager
def _startup_lock():
    """Startup ka kaam ek waqt mein sirf ek instance kare.

    Vercel par kai serverless instances ek saath jaag sakte hain.
    Bina taale ke do instances ek hi column add karne ya ek hi seed
    row (unique slug) daalne ki koshish karte thay; jo haarta tha woh
    startup par gir jata tha aur us ki pehli request 500 deti thi,
    agli request theek chalti thi. PostgreSQL ka advisory lock dusre
    instance ko intezaar karwata hai; pehla khatam kare to dusra
    check karke dekhta hai ke sab ho chuka hai aur aaram se aage
    barhta hai. SQLite (tests/local) par taala nahi chahiye.
    """
    if engine.dialect.name != "postgresql":
        yield
        return
    connection = engine.connect()
    try:
        connection.execute(
            text("SELECT pg_advisory_lock(:key)"), {"key": _STARTUP_LOCK_KEY}
        )
        connection.commit()
        try:
            yield
        finally:
            connection.execute(
                text("SELECT pg_advisory_unlock(:key)"),
                {"key": _STARTUP_LOCK_KEY},
            )
            connection.commit()
    finally:
        connection.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    with _startup_lock():
        # Jo table database mein nahi, wo ban jati hai. Purani tables ko kuch nahi hota.
        Base.metadata.create_all(engine)
        migrate_user_columns()
        migrate_columns("destinations", DESTINATION_NEW_COLUMNS)
        migrate_columns("reports", REPORT_NEW_COLUMNS)
        migrate_columns("hotels", HOTEL_NEW_COLUMNS)
        migrate_columns("emergency_contacts", EMERGENCY_NEW_COLUMNS)
        migrate_reports_destination_nullable()
        # Geography + routes seed (safe, idempotent; admin ki tabdeeli nahi badalta).
        with SessionLocal() as db:
            ensure_geography(db)
            ensure_routes(db)
            ensure_hotels(db)
            ensure_transport(db)
            ensure_assistance(db)
            # Purana Roman Urdu seed text English mein; sirf woh field
            # badalta hai jo purane seed text se bilkul milta ho, admin
            # ki tabdeeli mehfooz rehti hai.
            ensure_english_content(db)
        ensure_admin()
    yield


app = FastAPI(
    title="Safar Hazara API",
    version="1.0.0",
    description=(
        "Verified tourism data for Hazara Division: destinations, "
        "route-segment road status, hotels, local transport, a "
        "deterministic trip planner and budget calculator, advisories "
        "and an emergency directory.\n\n"
        "Trust rules every client (and every future AI agent) must keep: "
        "public reads return published/verified records only; road "
        "status comes solely from moderator-approved, unexpired reports "
        "and is otherwise 'unknown'; hotel and fare prices are "
        "indicative until the business confirms; advisories are "
        "published manually by staff — there is no live weather feed; "
        "emergency numbers must be quoted exactly as returned.\n\n"
        "Writes are authenticated and role-checked, except deliberate "
        "guest submissions (road reports, booking/transport requests) "
        "which enter a pending state and are never published or "
        "confirmed automatically. Errors always use the shape "
        "{\"detail\": \"...\"}."
    ),
    openapi_tags=[
        {"name": "places", "description": "Published destinations and geography."},
        {"name": "roads", "description": "Routes and verified segment road status."},
        {"name": "hotels", "description": "Published hotels, rooms and booking requests."},
        {"name": "transport", "description": "Operators, indicative fares and transport requests."},
        {"name": "planner", "description": "Deterministic trip planner and budget calculator (not AI)."},
        {"name": "assistance", "description": "Active advisories and the emergency directory."},
        {"name": "community", "description": "Moderated reviews, favourites, notifications and map layers."},
        {"name": "auth", "description": "Accounts, tokens and roles."},
        {"name": "ai-assistant", "description": "Phase 4a read-only assistant over verified data; grounded, cited, never invents road/hotel/emergency facts."},
    ],
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    # Sirf woh headers jo frontend waqai bhejta hai.
    allow_headers=["Authorization", "Content-Type"],
)


# ---------- Hifazati headers aur request ki hadh (Module 8 hardening) ----------
# Har jawab ke saath ye headers jate hain: browser content ki qisam ka
# andaza na lagaye, API kisi aur site ke frame mein na khule, aur referrer
# mein poora address bahar na jaye. HSTS yahan nahi lagaya gaya kyun ke
# woh hosting (Vercel/Netlify) ki zimmedari hai aur ghalat HSTS site ko
# band kar sakta hai.
MAX_REQUEST_BYTES = 1_000_000  # 1 MB — form data is se bara hota hi nahi

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Content-Security-Policy": "frame-ancestors 'none'",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}


@app.middleware("http")
async def security_headers(request: Request, call_next):
    content_length = request.headers.get("content-length")
    if content_length and content_length.isdigit() and int(content_length) > MAX_REQUEST_BYTES:
        return JSONResponse(
            status_code=413,
            content={"detail": "Request is too large"},
            headers=SECURITY_HEADERS,
        )
    response = await call_next(request)
    for name, value in SECURITY_HEADERS.items():
        response.headers[name] = value
    return response


# Ghalti ka jawab har jagah ek hi shakal mein: {"detail": "..."}.
# Server ki andar ki ghalti (500) par stack trace kabhi client ko nahi
# jata — woh sirf server log mein rehta hai.
@app.exception_handler(StarletteHTTPException)
async def http_error(request: Request, exc: StarletteHTTPException):
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    first = exc.errors()[0] if exc.errors() else {}
    message = first.get("msg", "The submitted data is not valid")
    return JSONResponse(status_code=422, content={"detail": message})


@app.exception_handler(Exception)
async def server_error(request: Request, exc: Exception):
    # Ye jawab middleware se bahar banta hai, is liye security headers
    # yahan haath se lagte hain — 500 par bhi headers lazmi hain.
    return JSONResponse(
        status_code=500,
        content={"detail": "Something went wrong on the server. Please try again in a little while."},
        headers=SECURITY_HEADERS,
    )


app.include_router(auth_router)
app.include_router(admin_users_router)
app.include_router(places_router)
app.include_router(places_admin_router)
app.include_router(roads_router)
app.include_router(roads_admin_router)
app.include_router(hotels_router)
app.include_router(hotels_owner_router)
app.include_router(hotels_admin_router)
app.include_router(transport_router)
app.include_router(transport_me_router)
app.include_router(transport_operator_router)
app.include_router(transport_admin_router)
app.include_router(assistance_router)
app.include_router(assistance_admin_router)
app.include_router(planner_router)
app.include_router(trips_router)
app.include_router(community_router)
app.include_router(community_admin_router)
app.include_router(ai_router)


# Report ko rasta ka taaza haal tab tak maana jata hai jab tak yeh ghante guzar na jayen
RECENT_HOURS = 48


RoadStatus = Literal["open", "difficult", "restricted", "closed"]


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
    # Nayi report pending se shuru hoti hai; moderator approve kare
    # to approved hoti hai aur tab hi public list mein aati hai.
    verification_status: str = "approved"


class ReportsOut(BaseModel):
    current_status: Literal["open", "difficult", "restricted", "closed", "unknown"]
    reports: list[ReportOut]


def find_destination(slug: str, db: Session) -> Destination:
    destination = db.scalar(
        select(Destination).where(
            Destination.slug == slug,
            Destination.status == "published",
            Destination.deleted_at.is_(None),
        )
    )
    if destination is None:
        raise HTTPException(status_code=404, detail="Destination not found")
    return destination


class HealthOut(BaseModel):
    message: str


@app.get("/", response_model=HealthOut, summary="Health check")
def home():
    return {"message": "Safar Hazara API is running"}


@app.get("/destinations/{slug}/reports", response_model=ReportsOut)
def list_reports(slug: str, db: Session = Depends(get_db)):
    destination = find_destination(slug, db)

    # Aakhri 10 reports, nayi sab se pehle
    # Public list mein sirf verified (approved) reports aati hain; pending
    # report moderator ke faisle tak kisi ko nazar nahi aati.
    reports = db.scalars(
        select(Report)
        .where(
            Report.destination_id == destination.id,
            Report.verification_status == "approved",
        )
        .order_by(Report.created_at.desc(), Report.id.desc())
        .limit(10)
    ).all()

    # Taaza haal = woh approved report jis ki muddat abhi baaki hai.
    # Segment report moderator ke approve karne ke 48 ghante tak taaza
    # hai (expires_at), chahe bheji pehle gayi ho — segment status
    # wala yehi usool yahan bhi hai, warna dono jawab alag hote.
    # Purani reports par expires_at nahi; un ke liye bhejne ka waqt.
    now = datetime.now(timezone.utc)
    since = now - timedelta(hours=RECENT_HOURS)
    latest_recent = db.scalar(
        select(Report)
        .where(
            Report.destination_id == destination.id,
            Report.verification_status == "approved",
            or_(
                Report.expires_at > now,
                (Report.expires_at.is_(None)) & (Report.created_at >= since),
            ),
        )
        .order_by(Report.created_at.desc(), Report.id.desc())
        .limit(1)
    )
    current_status = latest_recent.status if latest_recent else "unknown"

    return {"current_status": current_status, "reports": reports}


@app.post("/destinations/{slug}/reports", response_model=ReportOut, status_code=201)
def create_report(
    slug: str,
    data: ReportIn,
    request: Request,
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    # Purana destination-level rasta purani app ke liye rakha hai taake woh
    # toote nahi, lekin usool ab segment wala hi hai: report pending
    # rehti hai aur moderator ke approve karne par hi publish hoti hai.
    # Pehle ye seedha publish ho jati thi — koi bhi guest bina check ke
    # "road band hai" likh sakta tha, jo platform ke verified usool ke
    # khilaf tha.
    report_limiter.check(f"report:{client_ip(request)}")
    destination = find_destination(slug, db)
    # Ek hi shakhs ki ek hi jagah par taaza pending report dobara na aaye
    # (segment wali report wala yehi check).
    since = datetime.now(timezone.utc) - timedelta(minutes=30)
    duplicate_query = select(Report).where(
        Report.destination_id == destination.id,
        Report.segment_id.is_(None),
        Report.verification_status == "pending",
        Report.created_at >= since,
    )
    if user is not None:
        duplicate_query = duplicate_query.where(Report.submitted_by == user.id)
    else:
        duplicate_query = duplicate_query.where(
            func.lower(Report.reporter_name) == data.reporter_name.lower()
        )
    if db.scalar(duplicate_query) is not None:
        raise HTTPException(
            status_code=409,
            detail="You already have a report for this place awaiting verification.",
        )
    report = Report(
        destination_id=destination.id,
        verification_status="pending",
        submitted_by=user.id if user else None,
        source=source_for(user),
        **data.model_dump(),
    )
    db.add(report)
    db.commit()
    db.refresh(report)
    return report


# ---------- Admin dashboard ke kaam (sirf login ke baad) ----------

class AdminReportOut(ReportOut):
    destination_id: int | None = None
    destination_name: str | None = None
    segment_id: int | None = None
    verification_status: str = "approved"


class DistrictCountOut(BaseModel):
    district: str
    count: int


class AdminStatsOut(BaseModel):
    destinations: int
    hotels: int
    pending_bookings: int
    reports: int
    users: int
    transport_operators: int
    pending_transport_requests: int
    active_advisories: int
    emergency_contacts: int
    pending_reports: int
    saved_trips: int
    pending_reviews: int
    reviews: int
    favourites: int
    destinations_by_district: list[DistrictCountOut]
    booking_requests_by_status: dict[str, int]
    transport_requests_by_status: dict[str, int]
    users_by_role: dict[str, int]


@app.get(
    "/admin/stats",
    response_model=AdminStatsOut,
    summary="Admin dashboard statistics (staff only)",
    description="Real counts from the database; no sample or invented chart data.",
)
def admin_stats(admin: User = Depends(require_roles(*ADMIN_ROLES)), db: Session = Depends(get_db)):
    return {
        "destinations": db.scalar(
            select(func.count()).select_from(Destination).where(Destination.deleted_at.is_(None))
        ),
        "hotels": db.scalar(
            select(func.count()).select_from(Hotel).where(Hotel.deleted_at.is_(None))
        ),
        "pending_bookings": db.scalar(
            select(func.count())
            .select_from(BookingRequest)
            .where(BookingRequest.status == "pending")
        ),
        "reports": db.scalar(select(func.count()).select_from(Report)),
        "users": db.scalar(select(func.count()).select_from(User)),
        "transport_operators": db.scalar(
            select(func.count())
            .select_from(TransportOperator)
            .where(TransportOperator.deleted_at.is_(None))
        ),
        "pending_transport_requests": db.scalar(
            select(func.count())
            .select_from(TransportRequest)
            .where(TransportRequest.status == "pending")
        ),
        "active_advisories": sum(
            1
            for advisory in db.scalars(
                select(Advisory).where(
                    Advisory.status == "published", Advisory.deleted_at.is_(None)
                )
            ).all()
            if is_active(advisory)
        ),
        "emergency_contacts": db.scalar(
            select(func.count())
            .select_from(EmergencyContact)
            .where(EmergencyContact.deleted_at.is_(None))
        ),
        "pending_reports": db.scalar(
            select(func.count())
            .select_from(Report)
            .where(Report.verification_status == "pending")
        ),
        # Module 7: kitne trip plans save hue (asal count, farzi chart nahi).
        "saved_trips": db.scalar(select(func.count()).select_from(Trip)),
        # Module 8: dashboard ke chart asal data se bante hain.
        "pending_reviews": db.scalar(
            select(func.count()).select_from(Review).where(Review.status == "pending")
        ),
        "reviews": db.scalar(
            select(func.count()).select_from(Review).where(Review.status == "approved")
        ),
        "favourites": db.scalar(select(func.count()).select_from(Favourite)),
        "destinations_by_district": [
            {"district": name or "No district", "count": count}
            for name, count in db.execute(
                select(District.name, func.count())
                .outerjoin(Destination, Destination.district_id == District.id)
                .where(
                    (Destination.deleted_at.is_(None)) | (Destination.id.is_(None))
                )
                .group_by(District.name)
                .order_by(func.count().desc())
            ).all()
        ],
        "booking_requests_by_status": {
            status: count
            for status, count in db.execute(
                select(BookingRequest.status, func.count()).group_by(
                    BookingRequest.status
                )
            ).all()
        },
        "transport_requests_by_status": {
            status: count
            for status, count in db.execute(
                select(TransportRequest.status, func.count()).group_by(
                    TransportRequest.status
                )
            ).all()
        },
        "users_by_role": {
            role: count
            for role, count in db.execute(
                select(User.role, func.count()).group_by(User.role)
            ).all()
        },
    }


@app.get("/admin/reports", response_model=list[AdminReportOut])
def admin_list_reports(
    limit: int = 100,
    offset: int = 0,
    admin: User = Depends(require_roles(*ADMIN_ROLES)),
    db: Session = Depends(get_db),
):
    # Saari reports (purani bhi), jagah ke naam ke saath, nayi sab se pehle
    limit = max(1, min(limit, 200))
    offset = max(0, offset)
    rows = db.execute(
        select(Report, Destination.name)
        .outerjoin(Destination, Report.destination_id == Destination.id)
        .order_by(Report.created_at.desc(), Report.id.desc())
        .limit(limit)
        .offset(offset)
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
            "segment_id": report.segment_id,
            "verification_status": report.verification_status,
        }
        for report, destination_name in rows
    ]


@app.delete("/admin/reports/{report_id}", status_code=204)
def admin_delete_report(
    report_id: int, admin: User = Depends(require_roles(*ADMIN_ROLES)), db: Session = Depends(get_db)
):
    report = db.get(Report, report_id)
    if report is None:
        raise HTTPException(status_code=404, detail="Report not found")
    db.delete(report)
    db.commit()
    return None
