"""Roads aur route segments (Module 3: Road and Route Management).

Sir ke roadmap ka core selling point yahi hai: road status destination par
nahi, raste ke har hisse (segment) par alag hota hai, aur har community
report moderator ki verification ke baad hi publish hoti hai:

    Report bheji -> Pending -> Moderator approve/reject -> Publish

Public status sirf APPROVED aur taaza report se banta hai. Taaza ka matlab
hai verification ke 48 ghante ke andar; us ke baad status "unknown" ho
jata hai aur purani report stale kehlati hai — tourist ko purani khabar
par safar nahi karwana.

Verified reporter ki report bhi pending se hi shuru hoti hai. Roadmap
usey "trusted info" kehta hai lekin auto-publish kahin nahi likha, aur
database design ka usool hai ke har public report verification se guzre.
Is liye yahan koi shortcut nahi liya gaya.

Report bhejne wala login ho to moderation ke faisle ki khabar usay app
ke andar milti hai (Module 8). Koi farzi email/SMS nahi bheja jata.
"""

from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from auth import RateLimiter, client_ip, get_db, get_optional_user, require_roles, write_audit
from notify import notify
from validation import check_http_url
from models import (
    ADMIN_ROLES,
    MANAGER_ROLES,
    Destination,
    Report,
    RoadSegment,
    Role,
    Route,
    User,
)

# Verified report kitne ghante taaza maani jati hai (purana usool, ab segment par).
FRESH_HOURS = 48

# Public report bhejne ki hadh: ek IP se 10 minute mein 30 reports.
# Spam rokne ke liye kaafi hai, asal tourist ko kabhi nahi rokti.
report_limiter = RateLimiter(max_attempts=30, window_seconds=10 * 60)

RoadStatus = Literal["open", "difficult", "restricted", "closed"]
CurrentStatus = Literal["open", "difficult", "restricted", "closed", "unknown"]
RoadCondition = Literal["good", "damaged", "under_construction"]
ClosureReason = Literal["snowfall", "landslide", "flooding", "maintenance", "other"]
Vehicle = Literal["car", "suv", "jeep", "4x4"]

# Route ka majmooi status sab se sakht hisse se banta hai.
_SEVERITY = {"open": 0, "difficult": 1, "restricted": 2, "closed": 3}


def _aware(value: datetime | None) -> datetime | None:
    """SQLite timezone nahi rakhta; naive waqt ko UTC maan kar barabar karte hain."""
    if value is None:
        return None
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)


def _is_fresh(report: Report, now: datetime) -> bool:
    expires_at = _aware(report.expires_at)
    if expires_at is not None:
        return expires_at > now
    # Purani (Module 3 se pehle ki) approved reports par expires_at nahi hai;
    # un ke liye bhejne ka waqt hi bunyaad hai.
    created_at = _aware(report.created_at)
    return created_at is not None and created_at >= now - timedelta(hours=FRESH_HOURS)


def segment_statuses(db: Session, segment_ids: list[int]) -> dict[int, dict]:
    """Har segment ka current verified status ek hi query mein.

    Jawab: current_status, stale (taaza report nahi lekin purani hai),
    last_verified_at, aur taaza report ka khulasa (note/reporter/condition).
    """
    now = datetime.now(timezone.utc)
    result = {
        segment_id: {
            "current_status": "unknown",
            "stale": False,
            "last_verified_at": None,
            "latest_report": None,
        }
        for segment_id in segment_ids
    }
    if not segment_ids:
        return result

    reports = db.scalars(
        select(Report)
        .where(
            Report.segment_id.in_(segment_ids),
            Report.verification_status == "approved",
        )
        .order_by(Report.created_at.desc(), Report.id.desc())
    ).all()

    for report in reports:
        entry = result[report.segment_id]
        if entry["last_verified_at"] is None:
            entry["last_verified_at"] = _aware(report.moderated_at) or _aware(
                report.created_at
            )
        if entry["current_status"] == "unknown" and _is_fresh(report, now):
            entry["current_status"] = report.status
            entry["latest_report"] = report
    for entry in result.values():
        # Purani verified khabar hai lekin taaza nahi — tourist ko saaf
        # batana hai ke ye khabar purani hai, chhupana nahi.
        entry["stale"] = (
            entry["current_status"] == "unknown" and entry["last_verified_at"] is not None
        )
    return result


# ---------- Seed: Hazara ke asal raste ----------
# Faslay aur waqt TAKREEBAN hain (local maloomat aur aam safar ka tajurba),
# survey wali durusti ka dawa nahi. Jahan andaza bhi pakka nahi, wahan
# value khaali chhodi hai. Segment ka status seed se kabhi nahi banta —
# woh sirf verified reports se aata hai, warna "unknown" rehta hai.

# slug, naam, start, end, kul fasla (km takreeban), tartib, tafseel
ROUTES_SEED = [
    (
        "mansehra-babusar-top",
        "Mansehra to Babusar Top",
        "Mansehra",
        "Babusar Top",
        165,
        1,
        "Kaghan Valley ki asal shahrah: Mansehra se Balakot, Kaghan aur Naran hote hue Babusar Top tak.",
    ),
    (
        "abbottabad-galiyat",
        "Abbottabad to Galiyat",
        "Abbottabad",
        "Ayubia",
        60,
        2,
        "Galiyat ka rasta: Abbottabad se Nathia Gali aur Donga Gali hote hue Ayubia tak.",
    ),
    (
        "abbottabad-thandiani",
        "Abbottabad to Thandiani",
        "Abbottabad",
        "Thandiani",
        24,
        3,
        "Abbottabad se Thandiani tak ka chadhai wala pahari rasta.",
    ),
    (
        "balakot-shogran",
        "Balakot to Shogran",
        "Balakot",
        "Shogran",
        23,
        4,
        "Balakot se Kiwai tak aam road, phir Shogran tak sakht chadhai jahan jeep behtar rehti hai.",
    ),
    (
        "naran-saif-ul-malook",
        "Naran to Lake Saif-ul-Malook",
        "Naran",
        "Lake Saif-ul-Malook",
        9,
        5,
        "Naran se jheel tak ka jeep track; aam car is raste ke liye nahi hai.",
    ),
]

# route slug -> [(from, to, from slug, to slug, km, minute, bulandi from, bulandi to, gaari, seasonal note)]
SEGMENTS_SEED = {
    "mansehra-babusar-top": [
        ("Mansehra", "Balakot", None, None, 35, 60, 1090, 990, "car", None),
        ("Balakot", "Kaghan", None, "kaghan", 62, 120, 990, 2095, "car", None),
        ("Kaghan", "Naran", "kaghan", "naran", 25, 45, 2095, 2409, "car", None),
        (
            "Naran",
            "Babusar Top",
            "naran",
            "babusar-pass",
            45,
            90,
            2409,
            4173,
            "jeep",
            "Baraf ke mausam mein aksar band ho jata hai; garmiyon mein bhi jeep/4x4 behtar hai.",
        ),
    ],
    "abbottabad-galiyat": [
        ("Abbottabad", "Nathia Gali", None, "nathia-gali", 35, 75, 1260, 2500, "car", None),
        ("Nathia Gali", "Ayubia", "nathia-gali", "ayubia", 25, 60, 2500, 2400, "car", None),
    ],
    "abbottabad-thandiani": [
        ("Abbottabad", "Thandiani", None, "thandiani", 24, 60, 1260, 2700, "car",
         "Sakht chadhai hai; baraf mein phislan ho sakti hai."),
    ],
    "balakot-shogran": [
        ("Balakot", "Kiwai", None, None, 15, 30, 990, 1300, "car", None),
        ("Kiwai", "Shogran", None, "shogran", 8, 30, 1300, 2362, "jeep",
         "Sakht chadhai; local jeep aam tor par istemal hoti hai."),
    ],
    "naran-saif-ul-malook": [
        ("Naran", "Lake Saif-ul-Malook", "naran", "saif-ul-malook", 9, 45, 2409, 3224,
         "jeep", "Sirf jeep track hai; baraf ke mausam mein band rehta hai."),
    ],
}


def ensure_routes(db: Session) -> None:
    """Routes/segments seed karta hai. Safe aur idempotent hai.

    Jo route pehle se hai usay chhoota nahi; segments sirf tab bante hain
    jab route ke paas ek bhi segment na ho, taake admin ki tabdeeli
    server restart par wapas na ho jaye.
    """
    destinations = {d.slug: d.id for d in db.scalars(select(Destination)).all()}
    for slug, name, start, end, distance, order, description in ROUTES_SEED:
        route = db.scalar(select(Route).where(Route.slug == slug))
        if route is None:
            route = Route(
                slug=slug,
                name=name,
                start_place=start,
                end_place=end,
                total_distance_km=distance,
                sort_order=order,
                description=description,
                is_published=True,
            )
            db.add(route)
            db.flush()
        has_segments = db.scalar(
            select(func.count()).select_from(RoadSegment).where(
                RoadSegment.route_id == route.id
            )
        )
        if has_segments:
            continue
        for index, seg in enumerate(SEGMENTS_SEED.get(slug, []), start=1):
            (from_place, to_place, from_slug, to_slug, km, minutes,
             alt_from, alt_to, vehicle, seasonal) = seg
            db.add(
                RoadSegment(
                    route_id=route.id,
                    sort_order=index,
                    from_place=from_place,
                    to_place=to_place,
                    from_destination_id=destinations.get(from_slug) if from_slug else None,
                    to_destination_id=destinations.get(to_slug) if to_slug else None,
                    distance_km=km,
                    travel_minutes=minutes,
                    altitude_from_m=alt_from,
                    altitude_to_m=alt_to,
                    vehicle_suitability=vehicle,
                    seasonal_note=seasonal,
                )
            )
    db.commit()


# ---------- Schemas ----------

class LatestReportOut(BaseModel):
    status: RoadStatus
    condition: RoadCondition | None = None
    closure_reason: ClosureReason | None = None
    note: str | None = None
    reporter_name: str
    source: str
    verified_at: datetime | None = None


class SegmentOut(BaseModel):
    id: int
    route_id: int
    sort_order: int
    from_place: str
    to_place: str
    from_destination_slug: str | None = None
    to_destination_slug: str | None = None
    distance_km: float | None = None
    travel_minutes: int | None = None
    altitude_from_m: int | None = None
    altitude_to_m: int | None = None
    vehicle_suitability: Vehicle
    seasonal_note: str | None = None
    alternative_note: str | None = None
    current_status: CurrentStatus
    stale: bool
    last_verified_at: datetime | None = None
    latest_report: LatestReportOut | None = None


class RouteOut(BaseModel):
    id: int
    name: str
    slug: str
    description: str | None = None
    start_place: str
    end_place: str
    total_distance_km: float | None = None
    is_published: bool
    sort_order: int
    overall_status: CurrentStatus
    segments: list[SegmentOut]


class VerifiedReportOut(BaseModel):
    id: int
    status: RoadStatus
    condition: RoadCondition | None = None
    closure_reason: ClosureReason | None = None
    note: str | None = None
    reporter_name: str
    source: str
    created_at: datetime
    verified_at: datetime | None = None


class SegmentDetailOut(SegmentOut):
    route_name: str
    route_slug: str
    recent_reports: list[VerifiedReportOut]


class ReportSubmitIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    status: RoadStatus
    reporter_name: str = Field(min_length=2, max_length=50)
    note: str | None = Field(default=None, max_length=300)
    condition: RoadCondition | None = None
    closure_reason: ClosureReason | None = None
    evidence_url: str | None = Field(default=None, max_length=500)

    @field_validator("evidence_url")
    @classmethod
    def evidence_must_be_http_link(cls, value: str | None) -> str | None:
        return check_http_url(value)


class ReportSubmitOut(BaseModel):
    id: int
    segment_id: int
    status: RoadStatus
    verification_status: Literal["pending", "approved", "rejected"]
    message: str


class PendingReportOut(BaseModel):
    id: int
    segment_id: int | None = None
    segment_label: str
    route_name: str | None = None
    destination_name: str | None = None
    status: RoadStatus
    condition: RoadCondition | None = None
    closure_reason: ClosureReason | None = None
    note: str | None = None
    reporter_name: str
    source: str
    evidence_url: str | None = None
    created_at: datetime


class RejectIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    reason: str = Field(min_length=3, max_length=300)


class RouteIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=2, max_length=150)
    slug: str = Field(min_length=2, max_length=100, pattern=r"^[a-z0-9-]+$")
    description: str | None = Field(default=None, max_length=2000)
    start_place: str = Field(min_length=2, max_length=100)
    end_place: str = Field(min_length=2, max_length=100)
    total_distance_km: float | None = Field(default=None, ge=0)
    is_published: bool = True
    sort_order: int = 0


class SegmentIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    sort_order: int = 0
    from_place: str = Field(min_length=2, max_length=100)
    to_place: str = Field(min_length=2, max_length=100)
    from_destination_id: int | None = None
    to_destination_id: int | None = None
    distance_km: float | None = Field(default=None, ge=0)
    travel_minutes: int | None = Field(default=None, ge=0)
    altitude_from_m: int | None = None
    altitude_to_m: int | None = None
    vehicle_suitability: Vehicle = "car"
    seasonal_note: str | None = Field(default=None, max_length=300)
    alternative_note: str | None = Field(default=None, max_length=300)

    @model_validator(mode="after")
    def ends_must_differ(self):
        if self.from_place.strip().lower() == self.to_place.strip().lower():
            raise ValueError("Segment ke dono siray ek hi jagah nahi ho sakte")
        if (
            self.from_destination_id is not None
            and self.from_destination_id == self.to_destination_id
        ):
            raise ValueError("Segment ke dono siray ek hi jagah nahi ho sakte")
        return self


# ---------- Jawab banane ke helper ----------

def _segment_out(segment: RoadSegment, status: dict) -> dict:
    latest = status["latest_report"]
    return {
        "id": segment.id,
        "route_id": segment.route_id,
        "sort_order": segment.sort_order,
        "from_place": segment.from_place,
        "to_place": segment.to_place,
        "from_destination_slug": (
            segment.from_destination.slug if segment.from_destination else None
        ),
        "to_destination_slug": (
            segment.to_destination.slug if segment.to_destination else None
        ),
        "distance_km": segment.distance_km,
        "travel_minutes": segment.travel_minutes,
        "altitude_from_m": segment.altitude_from_m,
        "altitude_to_m": segment.altitude_to_m,
        "vehicle_suitability": segment.vehicle_suitability,
        "seasonal_note": segment.seasonal_note,
        "alternative_note": segment.alternative_note,
        "current_status": status["current_status"],
        "stale": status["stale"],
        "last_verified_at": status["last_verified_at"],
        "latest_report": (
            {
                "status": latest.status,
                "condition": latest.condition,
                "closure_reason": latest.closure_reason,
                "note": latest.note,
                "reporter_name": latest.reporter_name,
                "source": latest.source,
                "verified_at": _aware(latest.moderated_at) or _aware(latest.created_at),
            }
            if latest is not None
            else None
        ),
    }


def _route_out(db: Session, route: Route) -> dict:
    statuses = segment_statuses(db, [s.id for s in route.segments])
    segments = [_segment_out(s, statuses[s.id]) for s in route.segments]
    known = [s["current_status"] for s in segments if s["current_status"] != "unknown"]
    overall = max(known, key=lambda s: _SEVERITY[s]) if known else "unknown"
    return {
        "id": route.id,
        "name": route.name,
        "slug": route.slug,
        "description": route.description,
        "start_place": route.start_place,
        "end_place": route.end_place,
        "total_distance_km": route.total_distance_km,
        "is_published": route.is_published,
        "sort_order": route.sort_order,
        "overall_status": overall,
        "segments": segments,
    }


def _published_routes(db: Session) -> list[Route]:
    return db.scalars(
        select(Route)
        .where(Route.is_published.is_(True))
        .options(
            selectinload(Route.segments).selectinload(RoadSegment.from_destination),
            selectinload(Route.segments).selectinload(RoadSegment.to_destination),
        )
        .order_by(Route.sort_order, Route.id)
    ).all()


# ---------- Public API ----------

router = APIRouter(tags=["roads"])


@router.get(
    "/routes",
    response_model=list[RouteOut],
    summary="List published routes with verified segment status",
    description=(
        "Public read. Each route carries its ordered segments. A segment's "
        "current_status comes only from moderator-approved reports that "
        "have not expired (48 hours after approval); with no fresh verified "
        "report it is 'unknown' and stale=true when an older approved "
        "report exists. Status is never guessed or seeded. "
        "Example values are illustrative."
    ),
    responses={200: {"description": "Published routes", "content": {"application/json": {"example": [
        {"id": 1, "name": "Balakot to Babusar Top", "slug": "balakot-babusar",
         "start_place": "Balakot", "end_place": "Babusar Top", "is_published": True,
         "sort_order": 1, "overall_status": "unknown",
         "segments": [{"id": 5, "route_id": 1, "sort_order": 3, "from_place": "Naran",
                       "to_place": "Babusar Top", "distance_km": 69.0, "travel_minutes": 150,
                       "vehicle_suitability": "car", "current_status": "unknown",
                       "stale": False, "last_verified_at": None, "latest_report": None}]}
    ]}}}},
)
def list_routes(db: Session = Depends(get_db)):
    """Saare published raste, har hisse ke verified status ke saath."""
    return [_route_out(db, route) for route in _published_routes(db)]


@router.get(
    "/routes/{slug}",
    response_model=RouteOut,
    summary="Get one published route by slug",
    description=(
        "Public read. Same verified-status rules as GET /routes: only "
        "moderator-approved, unexpired reports set a segment status, "
        "otherwise 'unknown'. Unpublished or unknown slugs return 404. "
        "Example values are illustrative."
    ),
    responses={200: {"description": "Route with segments", "content": {"application/json": {"example":
        {"id": 1, "name": "Balakot to Babusar Top", "slug": "balakot-babusar",
         "start_place": "Balakot", "end_place": "Babusar Top", "is_published": True,
         "sort_order": 1, "overall_status": "unknown", "segments": []}
    }}}, 404: {"description": "Route not found", "content": {"application/json": {"example": {"detail": "Route nahi mila"}}}}},
)
def get_route(slug: str, db: Session = Depends(get_db)):
    route = db.scalar(
        select(Route)
        .where(Route.slug == slug, Route.is_published.is_(True))
        .options(
            selectinload(Route.segments).selectinload(RoadSegment.from_destination),
            selectinload(Route.segments).selectinload(RoadSegment.to_destination),
        )
    )
    if route is None:
        raise HTTPException(status_code=404, detail="Route nahi mila")
    return _route_out(db, route)


@router.get(
    "/segments/{segment_id}",
    response_model=SegmentDetailOut,
    summary="Get one road segment and its recent verified reports",
    description=(
        "Public read. recent_reports contains only moderator-approved "
        "reports (newest first, up to 10); pending and rejected reports "
        "are never public. current_status is 'unknown' when no approved "
        "report is still fresh. Segments of unpublished routes return "
        "404. Example values are illustrative."
    ),
    responses={200: {"description": "Segment detail", "content": {"application/json": {"example":
        {"id": 5, "route_id": 1, "sort_order": 3, "from_place": "Naran", "to_place": "Babusar Top",
         "vehicle_suitability": "car", "current_status": "unknown", "stale": False,
         "last_verified_at": None, "latest_report": None,
         "route_name": "Balakot to Babusar Top", "route_slug": "balakot-babusar",
         "recent_reports": []}
    }}}, 404: {"description": "Segment not found", "content": {"application/json": {"example": {"detail": "Road segment nahi mila"}}}}},
)
def get_segment(segment_id: int, db: Session = Depends(get_db)):
    segment = db.scalar(
        select(RoadSegment)
        .where(RoadSegment.id == segment_id)
        .options(
            selectinload(RoadSegment.route),
            selectinload(RoadSegment.from_destination),
            selectinload(RoadSegment.to_destination),
        )
    )
    if segment is None or not segment.route.is_published:
        raise HTTPException(status_code=404, detail="Road segment nahi mila")
    status = segment_statuses(db, [segment.id])[segment.id]
    recent = db.scalars(
        select(Report)
        .where(
            Report.segment_id == segment.id,
            Report.verification_status == "approved",
        )
        .order_by(Report.created_at.desc(), Report.id.desc())
        .limit(10)
    ).all()
    return {
        **_segment_out(segment, status),
        "route_name": segment.route.name,
        "route_slug": segment.route.slug,
        "recent_reports": [
            {
                "id": r.id,
                "status": r.status,
                "condition": r.condition,
                "closure_reason": r.closure_reason,
                "note": r.note,
                "reporter_name": r.reporter_name,
                "source": r.source,
                "created_at": _aware(r.created_at),
                "verified_at": _aware(r.moderated_at),
            }
            for r in recent
        ],
    }


def source_for(user: User | None) -> str:
    if user is None:
        return "tourist"
    if user.role == Role.VERIFIED_REPORTER.value:
        return "verified_reporter"
    if user.role == Role.LOCAL_CONTRIBUTOR.value:
        return "local_contributor"
    if user.role in {role.value for role in ADMIN_ROLES}:
        return "official"
    return "tourist"


@router.post(
    "/segments/{segment_id}/reports", response_model=ReportSubmitOut, status_code=201
)
def submit_segment_report(
    segment_id: int,
    data: ReportSubmitIn,
    request: Request,
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    """Community report: pending rehti hai, moderator ke baad publish hoti hai."""
    report_limiter.check(f"report:{client_ip(request)}")
    segment = db.scalar(
        select(RoadSegment)
        .join(Route, RoadSegment.route_id == Route.id)
        .where(RoadSegment.id == segment_id, Route.is_published.is_(True))
    )
    if segment is None:
        raise HTTPException(status_code=404, detail="Road segment nahi mila")

    # Ek hi shakhs ki ek hi hisse par taaza pending report dobara na aaye.
    since = datetime.now(timezone.utc) - timedelta(minutes=30)
    duplicate_query = select(Report).where(
        Report.segment_id == segment.id,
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
            detail="Is hisse par aap ki report pehle se verification mein hai.",
        )

    report = Report(
        segment_id=segment.id,
        destination_id=segment.to_destination_id,
        status=data.status,
        condition=data.condition,
        closure_reason=data.closure_reason if data.status in ("closed", "restricted") else None,
        note=data.note,
        reporter_name=data.reporter_name,
        submitted_by=user.id if user else None,
        source=source_for(user),
        evidence_url=data.evidence_url,
        verification_status="pending",
    )
    db.add(report)
    db.commit()
    db.refresh(report)
    return {
        "id": report.id,
        "segment_id": segment.id,
        "status": report.status,
        "verification_status": "pending",
        "message": "Report mil gayi hai. Moderator verification ke baad publish hogi.",
    }


# ---------- Admin: verification queue ----------

admin_router = APIRouter(prefix="/admin", tags=["admin-roads"])
moderator_plus = require_roles(*ADMIN_ROLES)
manager_plus = require_roles(*MANAGER_ROLES)


def _pending_out(report: Report) -> dict:
    segment = report.segment
    return {
        "id": report.id,
        "segment_id": report.segment_id,
        "segment_label": (
            f"{segment.from_place} → {segment.to_place}" if segment else "Destination report"
        ),
        "route_name": segment.route.name if segment else None,
        "destination_name": report.destination.name if report.destination else None,
        "status": report.status,
        "condition": report.condition,
        "closure_reason": report.closure_reason,
        "note": report.note,
        "reporter_name": report.reporter_name,
        "source": report.source,
        "evidence_url": report.evidence_url,
        "created_at": _aware(report.created_at),
    }


@admin_router.get("/reports/pending", response_model=list[PendingReportOut])
def list_pending_reports(
    admin: User = Depends(moderator_plus), db: Session = Depends(get_db)
):
    """Verification ki qataar: sab se purani report pehle."""
    reports = db.scalars(
        select(Report)
        .where(Report.verification_status == "pending")
        .options(
            selectinload(Report.segment).selectinload(RoadSegment.route),
            selectinload(Report.destination),
        )
        .order_by(Report.created_at.asc(), Report.id.asc())
        .limit(100)
    ).all()
    return [_pending_out(r) for r in reports]


def _pending_report_or_409(db: Session, report_id: int) -> Report:
    # with_for_update: do moderator ek hi report par ek waqt mein
    # faisla karein to dusra pehle ke commit ka intezaar karta hai aur
    # phir 409 leta hai, pehle ka faisla chupke se nahi badalta.
    # (SQLite par ye lock nahi lagta, wahan ek hi process hota hai.)
    report = db.scalar(
        select(Report).where(Report.id == report_id).with_for_update()
    )
    if report is None:
        raise HTTPException(status_code=404, detail="Report nahi mili")
    if report.verification_status != "pending":
        raise HTTPException(
            status_code=409, detail="Yeh report pehle hi check ho chuki hai"
        )
    return report


@admin_router.post("/reports/{report_id}/approve", response_model=PendingReportOut)
def approve_report(
    report_id: int,
    admin: User = Depends(moderator_plus),
    db: Session = Depends(get_db),
):
    """Approve hote hi report publish ho jati hai aur 48 ghante taaza rehti hai."""
    report = _pending_report_or_409(db, report_id)
    now = datetime.now(timezone.utc)
    report.verification_status = "approved"
    report.moderator_id = admin.id
    report.moderated_at = now
    report.expires_at = now + timedelta(hours=FRESH_HOURS)
    write_audit(
        db, admin, "report.approved", "report", report.id,
        f"segment={report.segment_id} status={report.status} by={report.reporter_name}",
    )
    notify(
        db, report.submitted_by, "report_moderated",
        "Aap ki road report publish ho gayi",
        "Shukriya! Aap ki bheji hui road khabar check ke baad publish ho "
        "gayi hai aur ab tourists ko nazar aayegi.",
        "/road-status",
    )
    db.commit()
    db.refresh(report)
    return _pending_out(report)


@admin_router.post("/reports/{report_id}/reject", response_model=PendingReportOut)
def reject_report(
    report_id: int,
    data: RejectIn,
    admin: User = Depends(moderator_plus),
    db: Session = Depends(get_db),
):
    """Reject ki wajah lazmi hai — record mein rehti hai, public nahi hoti."""
    report = _pending_report_or_409(db, report_id)
    report.verification_status = "rejected"
    report.moderator_id = admin.id
    report.moderated_at = datetime.now(timezone.utc)
    report.rejection_reason = data.reason
    write_audit(
        db, admin, "report.rejected", "report", report.id,
        f"segment={report.segment_id} status={report.status} reason={data.reason}",
    )
    notify(
        db, report.submitted_by, "report_moderated",
        "Aap ki road report publish nahi ho saki",
        f"Wajah: {data.reason} — saaf maloomat ke saath dobara bhej sakte hain.",
        "/road-status",
    )
    db.commit()
    db.refresh(report)
    return _pending_out(report)


# ---------- Admin: routes aur segments ka management ----------

@admin_router.get("/routes", response_model=list[RouteOut])
def admin_list_routes(admin: User = Depends(manager_plus), db: Session = Depends(get_db)):
    routes = db.scalars(
        select(Route)
        .options(
            selectinload(Route.segments).selectinload(RoadSegment.from_destination),
            selectinload(Route.segments).selectinload(RoadSegment.to_destination),
        )
        .order_by(Route.sort_order, Route.id)
    ).all()
    return [_route_out(db, route) for route in routes]


@admin_router.post("/routes", response_model=RouteOut, status_code=201)
def admin_create_route(
    data: RouteIn, admin: User = Depends(manager_plus), db: Session = Depends(get_db)
):
    if db.scalar(select(Route).where(Route.slug == data.slug)) is not None:
        raise HTTPException(status_code=409, detail="Is slug ka route pehle se hai")
    route = Route(**data.model_dump())
    db.add(route)
    db.flush()
    write_audit(db, admin, "route.created", "route", route.id, route.slug)
    db.commit()
    db.refresh(route)
    return _route_out(db, route)


@admin_router.put("/routes/{route_id}", response_model=RouteOut)
def admin_update_route(
    route_id: int,
    data: RouteIn,
    admin: User = Depends(manager_plus),
    db: Session = Depends(get_db),
):
    route = db.scalar(
        select(Route).where(Route.id == route_id).options(selectinload(Route.segments))
    )
    if route is None:
        raise HTTPException(status_code=404, detail="Route nahi mila")
    clash = db.scalar(
        select(Route).where(Route.slug == data.slug, Route.id != route_id)
    )
    if clash is not None:
        raise HTTPException(status_code=409, detail="Is slug ka route pehle se hai")
    for field, value in data.model_dump().items():
        setattr(route, field, value)
    write_audit(db, admin, "route.updated", "route", route.id, route.slug)
    db.commit()
    db.refresh(route)
    return _route_out(db, route)


@admin_router.delete("/routes/{route_id}", status_code=204)
def admin_delete_route(
    route_id: int, admin: User = Depends(manager_plus), db: Session = Depends(get_db)
):
    route = db.scalar(
        select(Route).where(Route.id == route_id).options(selectinload(Route.segments))
    )
    if route is None:
        raise HTTPException(status_code=404, detail="Route nahi mila")
    segment_ids = [s.id for s in route.segments]
    if segment_ids:
        report_count = db.scalar(
            select(func.count()).select_from(Report).where(
                Report.segment_id.in_(segment_ids)
            )
        )
        if report_count:
            raise HTTPException(
                status_code=409,
                detail="Is route par reports maujood hain; pehle route unpublish karein, delete nahi ho sakta.",
            )
        for segment in route.segments:
            db.delete(segment)
    write_audit(db, admin, "route.deleted", "route", route.id, route.slug)
    db.delete(route)
    db.commit()
    return None


def _check_destination_ids(db: Session, data: SegmentIn) -> None:
    for destination_id in (data.from_destination_id, data.to_destination_id):
        if destination_id is None:
            continue
        destination = db.get(Destination, destination_id)
        if destination is None or destination.deleted_at is not None:
            raise HTTPException(status_code=404, detail="Destination nahi mili")


@admin_router.post(
    "/routes/{route_id}/segments", response_model=SegmentOut, status_code=201
)
def admin_create_segment(
    route_id: int,
    data: SegmentIn,
    admin: User = Depends(manager_plus),
    db: Session = Depends(get_db),
):
    route = db.get(Route, route_id)
    if route is None:
        raise HTTPException(status_code=404, detail="Route nahi mila")
    _check_destination_ids(db, data)
    segment = RoadSegment(route_id=route.id, **data.model_dump())
    db.add(segment)
    db.flush()
    write_audit(
        db, admin, "segment.created", "road_segment", segment.id,
        f"{route.slug}: {segment.from_place} -> {segment.to_place}",
    )
    db.commit()
    db.refresh(segment)
    return _segment_out(segment, segment_statuses(db, [segment.id])[segment.id])


@admin_router.put("/segments/{segment_id}", response_model=SegmentOut)
def admin_update_segment(
    segment_id: int,
    data: SegmentIn,
    admin: User = Depends(manager_plus),
    db: Session = Depends(get_db),
):
    segment = db.get(RoadSegment, segment_id)
    if segment is None:
        raise HTTPException(status_code=404, detail="Road segment nahi mila")
    _check_destination_ids(db, data)
    for field, value in data.model_dump().items():
        setattr(segment, field, value)
    write_audit(
        db, admin, "segment.updated", "road_segment", segment.id,
        f"{segment.from_place} -> {segment.to_place}",
    )
    db.commit()
    db.refresh(segment)
    return _segment_out(segment, segment_statuses(db, [segment.id])[segment.id])


@admin_router.delete("/segments/{segment_id}", status_code=204)
def admin_delete_segment(
    segment_id: int, admin: User = Depends(manager_plus), db: Session = Depends(get_db)
):
    segment = db.get(RoadSegment, segment_id)
    if segment is None:
        raise HTTPException(status_code=404, detail="Road segment nahi mila")
    report_count = db.scalar(
        select(func.count()).select_from(Report).where(Report.segment_id == segment.id)
    )
    if report_count:
        raise HTTPException(
            status_code=409,
            detail="Is hisse par reports maujood hain; history mehfooz rakhne ke liye delete nahi ho sakta.",
        )
    write_audit(
        db, admin, "segment.deleted", "road_segment", segment.id,
        f"{segment.from_place} -> {segment.to_place}",
    )
    db.delete(segment)
    db.commit()
    return None
