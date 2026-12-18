"""Transport directory, fare guide aur transport requests (Module 5).

Module 5: local jeep services, car rental, private
drivers, estimated fares, vehicle type/capacity, operator verification
aur transport booking requests. Payment Phase 3 mein aayegi; abhi
request operator ke paas jati hai aur woh confirm ya reject karta hai.
Request ka matlab pakki booking nahi hai — yehi baat API aur website
dono saaf alfaaz mein batate hain, aur kiraya safar par driver ko
diya jata hai.

Ek usool hotels se bhi sakht hai: platform par koi farzi operator
nahi banta. Asal driver register kare to directory mein aayega; tab
tak sirf fare guide nazar aata hai — mashhoor raston ke takreeban
kiraye, bina kisi naam ya number ke. Kiraya hamesha indicative hai.

Teen hisse hain, bilkul hotels (Module 4) wale pattern par:
- Public: operators ki list/detail, fare guide aur request bhejna
  (guest bhi; request kisi operator ko ya aam ho sakti hai).
- Transport operator: sirf apna profile, apni fares aur apni
  requests. Dusre operator ka profile nazar hi nahi aata (404).
- Admin: saare operators, verification, fare guide, saari requests
  (aam requests bhi admin hi dekhta hai).
"""

from datetime import date, datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from auth import (
    EMAIL_PATTERN,
    PHONE_PATTERN,
    RateLimiter,
    client_ip,
    get_current_user,
    get_db,
    get_optional_user,
    require_roles,
    write_audit,
)
from hotels import PlaceRef
from validation import check_image_url, like_pattern, pk_today
from notify import notify_requester
from models import (
    MANAGER_ROLES,
    Destination,
    District,
    Role,
    TransportFare,
    TransportOperator,
    TransportRequest,
    User,
)

ServiceType = Literal["jeep_service", "car_rental", "private_driver", "public_transport"]
VehicleType = Literal["jeep", "4x4", "car", "van", "bus", "motorcycle"]
FareType = Literal["per_vehicle", "per_person"]
VerificationStatus = Literal["unverified", "pending", "verified"]
PublishStatus = Literal["published", "draft"]
RequestStatus = Literal["pending", "confirmed", "rejected", "cancelled"]

# Transport request spam rokne ke liye hadh (booking wali soch).
transport_limiter = RateLimiter(max_attempts=20, window_seconds=60 * 60)


# Fare guide: mashhoor raston ke takreeban kiraye (per vehicle, PKR).
# Ye kisi operator ke kiraye nahi hain aur koi naam/number in ke saath
# nahi hai — sirf tourist ke andaze ke liye hain ke is raste par jeep
# wala aam tor par kitna maangta hai. Range jaan boojh kar khuli rakhi
# hai kyun ke kiraya season, gaari aur rush par bohat badalta hai;
# pakka kiraya safar se pehle driver se tay karna hai. Admin inhein
# kabhi bhi badal sakta hai; seed admin ki tabdeeli nahi chheerta.
# (from, to, from_slug, to_slug, vehicle, fare_min, fare_max, season note)
FARE_GUIDE = [
    ("Naran", "Lake Saif-ul-Malook", "naran", "saif-ul-malook", "jeep",
     6000, 10000, "June to September; the jeep track closes in snow"),
    ("Naran", "Babusar Top", "naran", "babusar-pass", "jeep",
     12000, 18000, "July to September; the Babusar road stays closed in snow"),
    ("Naran", "Lulusar Lake", "naran", None, "jeep",
     8000, 12000, "June to September"),
    ("Balakot", "Naran", None, "naran", "car",
     10000, 15000, "In summer; the road to Naran can close in winter"),
    ("Balakot", "Shogran", None, "shogran", "jeep",
     5000, 8000, "All year round; a jeep is preferable in snow"),
    ("Kiwai", "Shogran", None, "shogran", "jeep",
     3000, 5000, "All year round; a jeep is preferable in snow"),
    ("Shogran", "Siri Paye", "shogran", None, "jeep",
     4000, 7000, "May to October; the route becomes difficult in snow"),
    ("Abbottabad", "Nathia Gali", None, "nathia-gali", "car",
     4000, 7000, "All year round"),
    ("Abbottabad", "Thandiani", None, "thandiani", "jeep",
     5000, 8000, "May to October; a narrow mountain road"),
    ("Mansehra", "Manoor Valley", None, "manoor-valley", "jeep",
     6000, 10000, "May to October"),
]

GUIDE_NOTE = (
    "An approximate fare, for guidance only. The actual fare depends "
    "on the season, the vehicle and the driver — agree the exact fare "
    "with the driver before you travel."
)


def ensure_transport(db: Session) -> None:
    """Fare guide seed karta hai. Safe aur idempotent.

    Sirf woh guide fare banta hai jo pehle se maujood nahi; admin ne
    kiraya badla ho ya fare delete kiya ho to woh tabdeeli mehfooz
    rehti hai (delete shuda fare dobara nahi banta). Operator ki apni
    fares ko ye haath nahi lagata.
    """
    destinations = {d.slug: d for d in db.scalars(select(Destination)).all()}
    existing = {
        (fare.from_place.lower(), fare.to_place.lower())
        for fare in db.scalars(
            select(TransportFare).where(TransportFare.operator_id.is_(None))
        ).all()
    }
    changed = False
    for order, (frm, to, frm_slug, to_slug, vehicle, low, high, season) in enumerate(
        FARE_GUIDE
    ):
        if (frm.lower(), to.lower()) in existing:
            continue
        db.add(
            TransportFare(
                operator_id=None,
                from_place=frm,
                to_place=to,
                from_destination_id=(
                    destinations[frm_slug].id if frm_slug in destinations else None
                ),
                to_destination_id=(
                    destinations[to_slug].id if to_slug in destinations else None
                ),
                fare_min=low,
                fare_max=high,
                fare_type="per_vehicle",
                vehicle_type=vehicle,
                season_note=season,
                note=GUIDE_NOTE,
                is_indicative=True,
                status="published",
                sort_order=order,
            )
        )
        changed = True
    if changed:
        db.commit()


# ---------- Schemas ----------

class FareOut(BaseModel):
    id: int
    operator_id: int | None = None
    from_place: str
    to_place: str
    from_destination: PlaceRef | None = None
    to_destination: PlaceRef | None = None
    fare_min: int | None = None
    fare_max: int | None = None
    fare_type: str = "per_vehicle"
    vehicle_type: str | None = None
    season_note: str | None = None
    note: str | None = None
    is_indicative: bool = True
    status: str = "published"
    sort_order: int = 0


def _place_ref(destination: Destination | None) -> PlaceRef | None:
    if destination is None:
        return None
    return PlaceRef(id=destination.id, name=destination.name, slug=destination.slug)


def _public_place_ref(destination: Destination | None) -> PlaceRef | None:
    if destination is None or destination.status != "published" or (
        destination.deleted_at is not None
    ):
        return None
    return _place_ref(destination)


def fare_out(fare: TransportFare) -> FareOut:
    return FareOut(
        id=fare.id,
        operator_id=fare.operator_id,
        from_place=fare.from_place,
        to_place=fare.to_place,
        from_destination=_public_place_ref(fare.from_destination),
        to_destination=_public_place_ref(fare.to_destination),
        fare_min=fare.fare_min,
        fare_max=fare.fare_max,
        fare_type=fare.fare_type,
        vehicle_type=fare.vehicle_type,
        season_note=fare.season_note,
        note=fare.note,
        is_indicative=fare.is_indicative,
        status=fare.status,
        sort_order=fare.sort_order,
    )


class OperatorOut(BaseModel):
    id: int
    name: str
    driver_name: str | None = None
    service_type: str = "jeep_service"
    vehicle_type: str = "jeep"
    vehicle_model: str | None = None
    seats_capacity: int = 7
    description: str | None = None
    base_destination_id: int | None = None
    base_place: str
    service_areas: str | None = None
    phone: str | None = None
    whatsapp: str | None = None
    image_url: str | None = None
    verification_status: str = "unverified"
    is_verified: bool = False
    status: str = "published"
    base_destination: PlaceRef | None = None
    district: PlaceRef | None = None
    fare_count: int = 0


class OperatorDetailOut(OperatorOut):
    fares: list[FareOut] = []


def operator_out(operator: TransportOperator, fare_count: int | None = None) -> OperatorOut:
    base = operator.base_destination
    # Base jagah draft/delete ho to public jawab mein us ka naam/slug
    # nahi jata (base_place ka saada text phir bhi rehta hai).
    if base is not None and (
        base.status != "published" or base.deleted_at is not None
    ):
        base = None
    district = base.district if base else None
    if fare_count is None:
        fare_count = sum(
            1
            for fare in operator.fares
            if fare.deleted_at is None and fare.status == "published"
        )
    return OperatorOut(
        id=operator.id,
        name=operator.name,
        driver_name=operator.driver_name,
        service_type=operator.service_type,
        vehicle_type=operator.vehicle_type,
        vehicle_model=operator.vehicle_model,
        seats_capacity=operator.seats_capacity,
        description=operator.description,
        base_destination_id=operator.base_destination_id,
        base_place=operator.base_place,
        service_areas=operator.service_areas,
        phone=operator.phone,
        whatsapp=operator.whatsapp,
        image_url=operator.image_url,
        verification_status=operator.verification_status,
        is_verified=operator.verification_status == "verified",
        status=operator.status,
        base_destination=_place_ref(base),
        district=(
            PlaceRef(id=district.id, name=district.name, slug=district.slug)
            if district
            else None
        ),
        fare_count=fare_count,
    )


def operator_detail_out(operator: TransportOperator, include_draft_fares: bool = False) -> OperatorDetailOut:
    fares = [
        fare_out(fare)
        for fare in operator.fares
        if fare.deleted_at is None
        and (include_draft_fares or fare.status == "published")
    ]
    return OperatorDetailOut(**operator_out(operator).model_dump(), fares=fares)


class OperatorIn(BaseModel):
    """Operator banane/badlane ka data (admin aur operator dono ke liye).

    Operator ke liye verification_status, status aur owner_id
    nazar-andaz hote hain — woh khud ko verified ya published nahi
    kar sakta.
    """

    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=2, max_length=150)
    driver_name: str | None = Field(default=None, max_length=100)
    service_type: ServiceType = "jeep_service"
    vehicle_type: VehicleType = "jeep"
    vehicle_model: str | None = Field(default=None, max_length=100)
    seats_capacity: int = Field(default=7, ge=1, le=60)
    description: str | None = Field(default=None, max_length=5000)
    base_destination_id: int | None = None
    base_place: str = Field(min_length=2, max_length=120)
    service_areas: str | None = Field(default=None, max_length=2000)
    phone: str | None = Field(default=None, max_length=30)
    whatsapp: str | None = Field(default=None, max_length=30)
    image_url: str | None = Field(default=None, max_length=500)
    # Sirf admin ke liye; operator bheje to bhi asar nahi hota.
    verification_status: VerificationStatus | None = None
    status: PublishStatus | None = None
    owner_id: int | None = None

    @field_validator("phone", "whatsapp")
    @classmethod
    def phone_must_look_right(cls, value: str | None) -> str | None:
        if value and not PHONE_PATTERN.match(value):
            raise ValueError("Please enter a valid phone number, for example 03xx-xxxxxxx")
        return value

    @field_validator("image_url")
    @classmethod
    def image_must_be_safe_address(cls, value: str | None) -> str | None:
        return check_image_url(value)


class FareIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    from_place: str = Field(min_length=2, max_length=120)
    to_place: str = Field(min_length=2, max_length=120)
    from_destination_id: int | None = None
    to_destination_id: int | None = None
    # Kiraya maloom na ho to khaali chhor dein; andaza nahi lagta.
    fare_min: int | None = Field(default=None, ge=0, le=10_000_000)
    fare_max: int | None = Field(default=None, ge=0, le=10_000_000)
    fare_type: FareType = "per_vehicle"
    vehicle_type: VehicleType | None = None
    season_note: str | None = Field(default=None, max_length=200)
    note: str | None = Field(default=None, max_length=2000)
    status: PublishStatus = "published"
    sort_order: int = Field(default=0, ge=-1000, le=1000)
    # Sirf admin ke liye (fare guide ya kisi operator ki fare);
    # operator ki apni fare hamesha usi ke profile se judti hai.
    operator_id: int | None = None

    @model_validator(mode="after")
    def check_fare_range(self):
        if self.from_place.strip().lower() == self.to_place.strip().lower():
            raise ValueError("A fare cannot be from a place to itself")
        if (
            self.fare_min is not None
            and self.fare_max is not None
            and self.fare_max < self.fare_min
        ):
            raise ValueError("The maximum fare cannot be lower than the minimum fare")
        return self


class TransportRequestIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    # Khaas operator ko request ho to us ki id; warna aam request.
    operator_id: int | None = None
    guest_name: str = Field(min_length=2, max_length=100)
    guest_phone: str = Field(min_length=7, max_length=30)
    guest_email: str | None = Field(default=None, max_length=100)
    from_place: str = Field(min_length=2, max_length=120)
    to_place: str = Field(min_length=2, max_length=120)
    travel_date: date
    passengers: int = Field(default=2, ge=1, le=50)
    vehicle_preference: VehicleType | None = None
    message: str | None = Field(default=None, max_length=1000)

    @field_validator("guest_phone")
    @classmethod
    def phone_must_look_right(cls, value: str) -> str:
        if not PHONE_PATTERN.match(value):
            raise ValueError("Please enter a valid phone number, for example 03xx-xxxxxxx")
        return value

    @field_validator("guest_email")
    @classmethod
    def email_must_look_right(cls, value: str | None) -> str | None:
        if value:
            value = value.lower()
            if not EMAIL_PATTERN.match(value):
                raise ValueError("Please enter a valid email address")
        return value

    @model_validator(mode="after")
    def check_date(self):
        if self.from_place.strip().lower() == self.to_place.strip().lower():
            raise ValueError("A journey cannot be from a place to itself")
        today = pk_today()
        if self.travel_date < today:
            raise ValueError("The travel date cannot be in the past")
        if self.travel_date > today + timedelta(days=365):
            raise ValueError("The travel date cannot be more than one year ahead")
        return self


class TransportRequestOut(BaseModel):
    id: int
    operator_id: int | None = None
    operator_name: str | None = None
    guest_name: str
    guest_phone: str
    guest_email: str | None = None
    from_place: str
    to_place: str
    travel_date: date
    passengers: int
    vehicle_preference: str | None = None
    message: str | None = None
    status: str
    fare_estimate_min: int | None = None
    fare_estimate_max: int | None = None
    fare_type: str | None = None
    decision_note: str | None = None
    handled_at: datetime | None = None
    created_at: datetime
    # Musafir gaari ki gunjaish se zyada hon to ye note aata hai;
    # request rukti nahi, operator bari gaari ya dusri gaari confirm
    # karta hai.
    capacity_note: str | None = None


def request_out(req: TransportRequest) -> TransportRequestOut:
    capacity_note = None
    if req.operator is not None and req.passengers > req.operator.seats_capacity:
        capacity_note = (
            "The number of passengers is above this vehicle's capacity — "
            "the operator will confirm a larger vehicle or a second vehicle."
        )
    return TransportRequestOut(
        id=req.id,
        operator_id=req.operator_id,
        operator_name=req.operator.name if req.operator else None,
        guest_name=req.guest_name,
        guest_phone=req.guest_phone,
        guest_email=req.guest_email,
        from_place=req.from_place,
        to_place=req.to_place,
        travel_date=req.travel_date,
        passengers=req.passengers,
        vehicle_preference=req.vehicle_preference,
        message=req.message,
        status=req.status,
        fare_estimate_min=req.fare_estimate_min,
        fare_estimate_max=req.fare_estimate_max,
        fare_type=req.fare_type,
        decision_note=req.decision_note,
        handled_at=req.handled_at,
        created_at=req.created_at,
        capacity_note=capacity_note,
    )


class DecisionIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    status: Literal["confirmed", "rejected", "cancelled"]
    note: str | None = Field(default=None, max_length=300)


# Faisle ki ijazat wali tabdeeliyan (booking wali soch).
ALLOWED_TRANSITIONS = {
    "pending": {"confirmed", "rejected", "cancelled"},
    "confirmed": {"cancelled"},
    "rejected": set(),
    "cancelled": set(),
}


def apply_decision(
    db: Session, req: TransportRequest, actor: User, data: DecisionIn
) -> TransportRequest:
    if data.status not in ALLOWED_TRANSITIONS.get(req.status, set()):
        raise HTTPException(
            status_code=400,
            detail=f"A {req.status} request cannot be changed to {data.status}",
        )
    old_status = req.status
    req.status = data.status
    req.handled_by = actor.id
    req.handled_at = datetime.now(timezone.utc)
    req.decision_note = data.note
    write_audit(
        db,
        actor,
        f"transport_request.{data.status}",
        "transport_request",
        req.id,
        f"{req.from_place} -> {req.to_place}: {old_status} -> {data.status} "
        f"({req.guest_name})",
    )
    if actor.id != req.user_id:
        titles = {
            "confirmed": "Transport request confirmed",
            "rejected": "Transport request could not be confirmed",
            "cancelled": "Transport request cancelled",
        }
        body = (
            f"{req.from_place} to {req.to_place} ({req.travel_date}): your "
            f"request is {data.status}."
        )
        if data.note:
            body += f" Note: {data.note}"
        notify_requester(
            db, req.user_id, req.guest_email,
            "transport_decided", titles[data.status], body, "/account",
        )
    db.commit()
    db.refresh(req)
    return req


def check_destination(destination_id: int | None, db: Session) -> None:
    if destination_id is None:
        return
    destination = db.get(Destination, destination_id)
    if destination is None or destination.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Destination not found")


# ---------- Public: directory, fare guide aur request ----------

router = APIRouter(prefix="/transport", tags=["transport"])


def _published_operators_query():
    return (
        select(TransportOperator)
        .where(
            TransportOperator.status == "published",
            TransportOperator.deleted_at.is_(None),
        )
        .options(
            selectinload(TransportOperator.base_destination).selectinload(
                Destination.district
            ),
            selectinload(TransportOperator.fares),
        )
    )


@router.get(
    "/operators",
    response_model=list[OperatorOut],
    summary="List published transport operators",
    description=(
        "Public read. Only real, published operator profiles are listed; "
        "the platform never invents operators, so an empty list is a "
        "valid answer. is_verified is the platform verification badge. "
        "Supports base/district/vehicle/service/verified/search filters, "
        "sorting and pagination; total count is in X-Total-Count. "
        "Example values are illustrative."
    ),
    responses={200: {"description": "Published operators", "content": {"application/json": {"example": [
        {"id": 2, "name": "Example Jeep Service", "service_type": "jeep_service",
         "vehicle_type": "jeep", "seats_capacity": 7, "base_place": "Naran",
         "verification_status": "unverified", "is_verified": False,
         "status": "published", "fare_count": 1}
    ]}}}},
)
def list_operators(
    response: Response,
    base: str | None = None,
    district: str | None = None,
    vehicle_type: VehicleType | None = None,
    service_type: ServiceType | None = None,
    verified: bool | None = None,
    search: str | None = Query(default=None, max_length=100),
    sort: Literal["recommended", "name", "seats"] = "recommended",
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    """Published operators, filter aur pagination ke saath.

    Jawab list hai; kul ginti X-Total-Count header mein milti hai.
    Directory mein sirf asal registered operators aate hain — jab tak
    koi register nahi karta, list khaali aur fare guide rehnumai hai.
    """
    conditions = []
    if base:
        conditions.append(
            TransportOperator.base_destination_id.in_(
                select(Destination.id).where(Destination.slug == base)
            )
        )
    if district:
        conditions.append(
            TransportOperator.base_destination_id.in_(
                select(Destination.id)
                .join(District, Destination.district_id == District.id)
                .where(District.slug == district)
            )
        )
    if vehicle_type:
        conditions.append(TransportOperator.vehicle_type == vehicle_type)
    if service_type:
        conditions.append(TransportOperator.service_type == service_type)
    if verified is not None:
        conditions.append(
            TransportOperator.verification_status == "verified"
            if verified
            else TransportOperator.verification_status != "verified"
        )
    if search:
        pattern = like_pattern(search)
        conditions.append(
            or_(
                func.lower(TransportOperator.name).like(pattern, escape="\\"),
                func.lower(func.coalesce(TransportOperator.driver_name, "")).like(
                    pattern, escape="\\"
                ),
                func.lower(TransportOperator.base_place).like(pattern, escape="\\"),
                func.lower(func.coalesce(TransportOperator.service_areas, "")).like(
                    pattern, escape="\\"
                ),
                func.lower(func.coalesce(TransportOperator.vehicle_model, "")).like(
                    pattern, escape="\\"
                ),
            )
        )

    query = _published_operators_query()
    count_query = (
        select(func.count())
        .select_from(TransportOperator)
        .where(
            TransportOperator.status == "published",
            TransportOperator.deleted_at.is_(None),
        )
    )
    for condition in conditions:
        query = query.where(condition)
        count_query = count_query.where(condition)

    if sort == "name":
        query = query.order_by(TransportOperator.name)
    elif sort == "seats":
        query = query.order_by(
            TransportOperator.seats_capacity.desc(), TransportOperator.name
        )
    else:
        # Recommended: verified operator pehle, phir naam ki tartib.
        query = query.order_by(
            (TransportOperator.verification_status == "verified").desc(),
            TransportOperator.name,
        )

    response.headers["X-Total-Count"] = str(db.scalar(count_query) or 0)
    operators = db.scalars(query.limit(limit).offset(offset)).unique().all()
    return [operator_out(operator) for operator in operators]


def find_published_operator(operator_id: int, db: Session) -> TransportOperator:
    operator = db.scalar(
        _published_operators_query().where(TransportOperator.id == operator_id)
    )
    if operator is None:
        raise HTTPException(status_code=404, detail="Operator not found")
    return operator


@router.get(
    "/operators/{operator_id}",
    response_model=OperatorDetailOut,
    summary="Get one published transport operator with its fares",
    description=(
        "Public read. fares are the operator's published, indicative "
        "fares; the operator confirms the final fare. Draft/deleted "
        "operators return 404. Example values are illustrative."
    ),
    responses={200: {"description": "Operator detail", "content": {"application/json": {"example":
        {"id": 2, "name": "Example Jeep Service", "vehicle_type": "jeep",
         "seats_capacity": 7, "base_place": "Naran", "status": "published",
         "fare_count": 1, "fares": []}
    }}}, 404: {"description": "Operator not found", "content": {"application/json": {"example": {"detail": "Operator not found"}}}}},
)
def get_operator(operator_id: int, db: Session = Depends(get_db)):
    """Operator ka profile: gaari, seats, base, us ki fares aur rabta."""
    return operator_detail_out(find_published_operator(operator_id, db))


@router.get(
    "/fares",
    response_model=list[FareOut],
    summary="Indicative fare guide for well-known routes",
    description=(
        "Public read. Platform fare guide only (operator_id is null); an "
        "operator's own fares live on GET /transport/operators/{id}. "
        "fare_min/fare_max are indicative ranges in PKR, never a "
        "confirmed quote. Filter by destination slug, from_place, "
        "to_place, vehicle_type or search. Example values are illustrative."
    ),
    responses={200: {"description": "Fare guide rows", "content": {"application/json": {"example": [
        {"id": 4, "operator_id": None, "from_place": "Naran", "to_place": "Saif-ul-Malook",
         "fare_min": 3000, "fare_max": 4000, "fare_type": "per_vehicle",
         "vehicle_type": "jeep", "is_indicative": True, "status": "published", "sort_order": 1}
    ]}}}},
)
def list_fare_guide(
    destination: str | None = None,
    from_place: str | None = Query(default=None, max_length=100),
    to_place: str | None = Query(default=None, max_length=100),
    vehicle_type: VehicleType | None = None,
    search: str | None = Query(default=None, max_length=100),
    db: Session = Depends(get_db),
):
    """Fare guide: mashhoor raston ke takreeban kiraye.

    Sirf platform ki guide hai (operator ki apni fares us ke profile
    par hain). destination slug dein to us jagah se ya us jagah tak
    ke saare kiraye milte hain — destination page yehi istemal karta hai.
    """
    query = (
        select(TransportFare)
        .where(
            TransportFare.operator_id.is_(None),
            TransportFare.status == "published",
            TransportFare.deleted_at.is_(None),
        )
        .options(
            selectinload(TransportFare.from_destination),
            selectinload(TransportFare.to_destination),
        )
        .order_by(TransportFare.sort_order, TransportFare.id)
    )
    if destination:
        destination_ids = select(Destination.id).where(Destination.slug == destination)
        query = query.where(
            or_(
                TransportFare.from_destination_id.in_(destination_ids),
                TransportFare.to_destination_id.in_(destination_ids),
            )
        )
    if from_place:
        query = query.where(
            func.lower(TransportFare.from_place).like(
                like_pattern(from_place), escape="\\"
            )
        )
    if to_place:
        query = query.where(
            func.lower(TransportFare.to_place).like(
                like_pattern(to_place), escape="\\"
            )
        )
    if vehicle_type:
        query = query.where(TransportFare.vehicle_type == vehicle_type)
    if search:
        pattern = like_pattern(search)
        query = query.where(
            or_(
                func.lower(TransportFare.from_place).like(pattern, escape="\\"),
                func.lower(TransportFare.to_place).like(pattern, escape="\\"),
            )
        )
    return [fare_out(fare) for fare in db.scalars(query).all()]


def _fare_estimate(
    db: Session, operator: TransportOperator | None, from_place: str, to_place: str
) -> TransportFare | None:
    """Request ke raste ka indicative kiraya, agar kahin likha ho.

    Pehle operator ki apni fare dekhi jati hai, phir fare guide.
    Rasta bilkul waisa hi likha ho tabhi milta hai — milta julta
    andaza laga kar ghalat kiraya nahi dikhate.
    """
    base = select(TransportFare).where(
        TransportFare.status == "published",
        TransportFare.deleted_at.is_(None),
        func.lower(TransportFare.from_place) == from_place.strip().lower(),
        func.lower(TransportFare.to_place) == to_place.strip().lower(),
    )
    if operator is not None:
        fare = db.scalar(base.where(TransportFare.operator_id == operator.id))
        if fare is not None:
            return fare
    return db.scalar(base.where(TransportFare.operator_id.is_(None)))


@router.post("/requests", response_model=TransportRequestOut, status_code=201)
def create_transport_request(
    data: TransportRequestIn,
    request: Request,
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    """Transport request bhejna. Guest bhi bhej sakta hai.

    Ye pakki booking nahi hai: operator (ya aam request par admin)
    gaari aur pakka kiraya confirm karega, payment safar par hogi.
    """
    transport_limiter.check(f"transport:{client_ip(request)}")
    operator = None
    if data.operator_id is not None:
        operator = find_published_operator(data.operator_id, db)

    estimate = _fare_estimate(db, operator, data.from_place, data.to_place)
    req = TransportRequest(
        operator_id=operator.id if operator else None,
        user_id=user.id if user else None,
        guest_name=data.guest_name,
        guest_phone=data.guest_phone,
        guest_email=data.guest_email or (user.email if user else None),
        from_place=data.from_place,
        to_place=data.to_place,
        travel_date=data.travel_date,
        passengers=data.passengers,
        vehicle_preference=data.vehicle_preference,
        message=data.message,
        status="pending",
        fare_estimate_min=estimate.fare_min if estimate else None,
        fare_estimate_max=estimate.fare_max if estimate else None,
        fare_type=estimate.fare_type if estimate else None,
    )
    db.add(req)
    db.commit()
    db.refresh(req)
    return request_out(req)


# Tourist ke apne account ki requests (auth ke neeche, hotels jaisa).
me_router = APIRouter(tags=["transport"])


@me_router.get("/auth/me/transport-requests", response_model=list[TransportRequestOut])
def my_transport_requests(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    """Login wala tourist apni transport requests aur un ki halat dekhta hai."""
    requests = db.scalars(
        select(TransportRequest)
        .where(TransportRequest.user_id == user.id)
        .options(selectinload(TransportRequest.operator))
        .order_by(TransportRequest.created_at.desc(), TransportRequest.id.desc())
        .limit(100)
    ).all()
    return [request_out(req) for req in requests]


@me_router.patch(
    "/auth/me/transport-requests/{request_id}", response_model=TransportRequestOut
)
def cancel_my_transport_request(
    request_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Tourist apni pending ya confirmed request cancel kar sakta hai."""
    req = db.scalar(
        select(TransportRequest)
        .where(TransportRequest.id == request_id, TransportRequest.user_id == user.id)
        .options(selectinload(TransportRequest.operator))
    )
    if req is None:
        raise HTTPException(status_code=404, detail="Transport request not found")
    return request_out(apply_decision(db, req, user, DecisionIn(status="cancelled")))


# ---------- Transport operator: sirf apna profile ----------

operator_router = APIRouter(prefix="/operator", tags=["transport-operator"])
operator_only = require_roles(Role.TRANSPORT_OPERATOR)


def find_own_operator(operator_id: int, owner: User, db: Session) -> TransportOperator:
    """Operator ka apna profile; dusre ka ho to 404 (pata hi nahi chalta)."""
    operator = db.scalar(
        select(TransportOperator)
        .where(
            TransportOperator.id == operator_id,
            TransportOperator.owner_id == owner.id,
            TransportOperator.deleted_at.is_(None),
        )
        .options(
            selectinload(TransportOperator.base_destination).selectinload(
                Destination.district
            ),
            selectinload(TransportOperator.fares).selectinload(
                TransportFare.from_destination
            ),
            selectinload(TransportOperator.fares).selectinload(
                TransportFare.to_destination
            ),
        )
    )
    if operator is None:
        raise HTTPException(status_code=404, detail="Operator not found")
    return operator


@operator_router.get("/operators", response_model=list[OperatorDetailOut])
def operator_list_own(
    owner: User = Depends(operator_only), db: Session = Depends(get_db)
):
    operators = db.scalars(
        select(TransportOperator)
        .where(
            TransportOperator.owner_id == owner.id,
            TransportOperator.deleted_at.is_(None),
        )
        .options(
            selectinload(TransportOperator.base_destination).selectinload(
                Destination.district
            ),
            selectinload(TransportOperator.fares),
        )
        .order_by(TransportOperator.name)
    ).unique().all()
    return [
        operator_detail_out(operator, include_draft_fares=True)
        for operator in operators
    ]


@operator_router.post("/operators", response_model=OperatorDetailOut, status_code=201)
def operator_create(
    data: OperatorIn, owner: User = Depends(operator_only), db: Session = Depends(get_db)
):
    """Operator apna profile jodta hai: draft + pending verification se shuru.

    Public site par tab aayega jab admin verify karke publish karega.
    """
    check_destination(data.base_destination_id, db)
    fields = data.model_dump(exclude={"verification_status", "status", "owner_id"})
    operator = TransportOperator(
        **fields,
        owner_id=owner.id,
        verification_status="pending",
        status="draft",
    )
    db.add(operator)
    db.commit()
    db.refresh(operator)
    return operator_detail_out(
        find_own_operator(operator.id, owner, db), include_draft_fares=True
    )


@operator_router.put("/operators/{operator_id}", response_model=OperatorDetailOut)
def operator_update(
    operator_id: int,
    data: OperatorIn,
    owner: User = Depends(operator_only),
    db: Session = Depends(get_db),
):
    operator = find_own_operator(operator_id, owner, db)
    check_destination(data.base_destination_id, db)
    fields = data.model_dump(exclude={"verification_status", "status", "owner_id"})
    for field, value in fields.items():
        setattr(operator, field, value)
    db.commit()
    return operator_detail_out(
        find_own_operator(operator_id, owner, db), include_draft_fares=True
    )


@operator_router.delete("/operators/{operator_id}", status_code=204)
def operator_delete(
    operator_id: int, owner: User = Depends(operator_only), db: Session = Depends(get_db)
):
    """Soft delete: public site se hat jata hai, request history mehfooz."""
    operator = find_own_operator(operator_id, owner, db)
    operator.deleted_at = datetime.now(timezone.utc)
    write_audit(
        db, owner, "transport_operator.deleted", "transport_operator",
        operator.id, operator.name,
    )
    db.commit()
    return None


def find_own_fare(operator: TransportOperator, fare_id: int, db: Session) -> TransportFare:
    fare = db.scalar(
        select(TransportFare)
        .where(
            TransportFare.id == fare_id,
            TransportFare.operator_id == operator.id,
            TransportFare.deleted_at.is_(None),
        )
        .options(
            selectinload(TransportFare.from_destination),
            selectinload(TransportFare.to_destination),
        )
    )
    if fare is None:
        raise HTTPException(status_code=404, detail="Fare not found")
    return fare


@operator_router.post(
    "/operators/{operator_id}/fares", response_model=FareOut, status_code=201
)
def operator_create_fare(
    operator_id: int,
    data: FareIn,
    owner: User = Depends(operator_only),
    db: Session = Depends(get_db),
):
    operator = find_own_operator(operator_id, owner, db)
    check_destination(data.from_destination_id, db)
    check_destination(data.to_destination_id, db)
    fields = data.model_dump(exclude={"operator_id"})
    fare = TransportFare(operator_id=operator.id, is_indicative=True, **fields)
    db.add(fare)
    db.commit()
    db.refresh(fare)
    return fare_out(find_own_fare(operator, fare.id, db))


@operator_router.put("/operators/{operator_id}/fares/{fare_id}", response_model=FareOut)
def operator_update_fare(
    operator_id: int,
    fare_id: int,
    data: FareIn,
    owner: User = Depends(operator_only),
    db: Session = Depends(get_db),
):
    operator = find_own_operator(operator_id, owner, db)
    fare = find_own_fare(operator, fare_id, db)
    check_destination(data.from_destination_id, db)
    check_destination(data.to_destination_id, db)
    for field, value in data.model_dump(exclude={"operator_id"}).items():
        setattr(fare, field, value)
    # Operator ka kiraya bhi indicative hi rehta hai; pakka kiraya
    # safar se pehle tay hota hai.
    fare.is_indicative = True
    db.commit()
    return fare_out(find_own_fare(operator, fare_id, db))


@operator_router.delete("/operators/{operator_id}/fares/{fare_id}", status_code=204)
def operator_delete_fare(
    operator_id: int,
    fare_id: int,
    owner: User = Depends(operator_only),
    db: Session = Depends(get_db),
):
    operator = find_own_operator(operator_id, owner, db)
    fare = find_own_fare(operator, fare_id, db)
    fare.deleted_at = datetime.now(timezone.utc)
    db.commit()
    return None


@operator_router.get("/transport-requests", response_model=list[TransportRequestOut])
def operator_requests(
    status: RequestStatus | None = None,
    owner: User = Depends(operator_only),
    db: Session = Depends(get_db),
):
    """Operator ko sirf apne profile par aayi requests nazar aati hain.

    Aam requests (bina operator ke) admin ke paas jati hain.
    """
    query = (
        select(TransportRequest)
        .join(
            TransportOperator,
            TransportRequest.operator_id == TransportOperator.id,
        )
        .where(TransportOperator.owner_id == owner.id)
        .options(selectinload(TransportRequest.operator))
        .order_by(TransportRequest.created_at.desc(), TransportRequest.id.desc())
        .limit(200)
    )
    if status:
        query = query.where(TransportRequest.status == status)
    return [request_out(req) for req in db.scalars(query).all()]


@operator_router.patch(
    "/transport-requests/{request_id}", response_model=TransportRequestOut
)
def operator_decide_request(
    request_id: int,
    data: DecisionIn,
    owner: User = Depends(operator_only),
    db: Session = Depends(get_db),
):
    req = db.scalar(
        select(TransportRequest)
        .join(
            TransportOperator,
            TransportRequest.operator_id == TransportOperator.id,
        )
        .where(
            TransportRequest.id == request_id,
            TransportOperator.owner_id == owner.id,
        )
        .options(selectinload(TransportRequest.operator))
    )
    if req is None:
        raise HTTPException(status_code=404, detail="Transport request not found")
    return request_out(apply_decision(db, req, owner, data))


# ---------- Admin: saare operators, fare guide, saari requests ----------

admin_router = APIRouter(prefix="/admin/transport", tags=["admin-transport"])
manager_only = require_roles(*MANAGER_ROLES)


def find_any_operator(operator_id: int, db: Session) -> TransportOperator:
    operator = db.scalar(
        select(TransportOperator)
        .where(
            TransportOperator.id == operator_id,
            TransportOperator.deleted_at.is_(None),
        )
        .options(
            selectinload(TransportOperator.base_destination).selectinload(
                Destination.district
            ),
            selectinload(TransportOperator.fares),
            selectinload(TransportOperator.owner),
        )
    )
    if operator is None:
        raise HTTPException(status_code=404, detail="Operator not found")
    return operator


class AdminOperatorOut(OperatorDetailOut):
    owner_id: int | None = None
    owner_name: str | None = None
    owner_email: str | None = None
    pending_requests: int = 0


def admin_operator_out(operator: TransportOperator, db: Session) -> AdminOperatorOut:
    detail = operator_detail_out(operator, include_draft_fares=True)
    pending = db.scalar(
        select(func.count())
        .select_from(TransportRequest)
        .where(
            TransportRequest.operator_id == operator.id,
            TransportRequest.status == "pending",
        )
    )
    return AdminOperatorOut(
        **detail.model_dump(),
        owner_id=operator.owner_id,
        owner_name=operator.owner.name if operator.owner else None,
        owner_email=operator.owner.email if operator.owner else None,
        pending_requests=pending or 0,
    )


@admin_router.get("/operators", response_model=list[AdminOperatorOut])
def admin_list_operators(
    status: PublishStatus | None = None,
    verification_status: VerificationStatus | None = None,
    search: str | None = Query(default=None, max_length=100),
    admin: User = Depends(manager_only),
    db: Session = Depends(get_db),
):
    query = (
        select(TransportOperator)
        .where(TransportOperator.deleted_at.is_(None))
        .options(
            selectinload(TransportOperator.base_destination).selectinload(
                Destination.district
            ),
            selectinload(TransportOperator.fares),
            selectinload(TransportOperator.owner),
        )
        .order_by(TransportOperator.name)
    )
    if status:
        query = query.where(TransportOperator.status == status)
    if verification_status:
        query = query.where(
            TransportOperator.verification_status == verification_status
        )
    if search:
        query = query.where(
            func.lower(TransportOperator.name).like(
                like_pattern(search), escape="\\"
            )
        )
    operators = db.scalars(query.limit(500)).unique().all()
    return [admin_operator_out(operator, db) for operator in operators]


def check_owner(owner_id: int | None, db: Session) -> None:
    if owner_id is None:
        return
    owner = db.get(User, owner_id)
    if owner is None:
        raise HTTPException(status_code=404, detail="Owner user not found")
    if owner.role != Role.TRANSPORT_OPERATOR.value:
        raise HTTPException(
            status_code=400,
            detail="An operator can only be assigned to a user with the transport_operator role",
        )


@admin_router.post("/operators", response_model=AdminOperatorOut, status_code=201)
def admin_create_operator(
    data: OperatorIn, admin: User = Depends(manager_only), db: Session = Depends(get_db)
):
    check_destination(data.base_destination_id, db)
    check_owner(data.owner_id, db)
    fields = data.model_dump()
    fields["verification_status"] = fields["verification_status"] or "unverified"
    fields["status"] = fields["status"] or "published"
    operator = TransportOperator(**fields)
    db.add(operator)
    db.flush()
    write_audit(
        db, admin, "transport_operator.created", "transport_operator",
        operator.id, f"{operator.name} ({operator.verification_status}, {operator.status})",
    )
    db.commit()
    return admin_operator_out(find_any_operator(operator.id, db), db)


@admin_router.put("/operators/{operator_id}", response_model=AdminOperatorOut)
def admin_update_operator(
    operator_id: int,
    data: OperatorIn,
    admin: User = Depends(manager_only),
    db: Session = Depends(get_db),
):
    operator = find_any_operator(operator_id, db)
    check_destination(data.base_destination_id, db)
    # Jo field bheja hi nahi gaya woh purani value par rehta hai.
    sent = data.model_dump(exclude_unset=True)
    if "owner_id" in sent:
        check_owner(sent["owner_id"], db)
    for field, value in sent.items():
        if value is None and field in ("verification_status", "status"):
            continue
        setattr(operator, field, value)
    write_audit(
        db, admin, "transport_operator.updated", "transport_operator",
        operator.id,
        f"{operator.name} ({operator.verification_status}, {operator.status})",
    )
    db.commit()
    return admin_operator_out(find_any_operator(operator_id, db), db)


@admin_router.delete("/operators/{operator_id}", status_code=204)
def admin_delete_operator(
    operator_id: int, admin: User = Depends(manager_only), db: Session = Depends(get_db)
):
    """Soft delete: public site se hat jata hai, history mehfooz rehti hai."""
    operator = find_any_operator(operator_id, db)
    operator.deleted_at = datetime.now(timezone.utc)
    write_audit(
        db, admin, "transport_operator.deleted", "transport_operator",
        operator.id, operator.name,
    )
    db.commit()
    return None


class VerificationIn(BaseModel):
    verification_status: VerificationStatus
    # Verify karne par aam tor par publish bhi karna hota hai (operator
    # ka draft profile); admin chahe to alag se rok sakta hai.
    publish: bool = True


@admin_router.patch(
    "/operators/{operator_id}/verification", response_model=AdminOperatorOut
)
def admin_set_verification(
    operator_id: int,
    data: VerificationIn,
    admin: User = Depends(manager_only),
    db: Session = Depends(get_db),
):
    operator = find_any_operator(operator_id, db)
    old_status = operator.verification_status
    operator.verification_status = data.verification_status
    if data.verification_status == "verified" and data.publish:
        operator.status = "published"
    write_audit(
        db, admin, "transport_operator.verification_changed",
        "transport_operator", operator.id,
        f"{operator.name}: {old_status} -> {data.verification_status}",
    )
    db.commit()
    return admin_operator_out(find_any_operator(operator_id, db), db)


class AdminFareOut(FareOut):
    operator_name: str | None = None


def admin_fare_out(fare: TransportFare) -> AdminFareOut:
    return AdminFareOut(
        **fare_out(fare).model_dump(),
        operator_name=fare.operator.name if fare.operator else None,
    )


def _fare_query():
    return select(TransportFare).options(
        selectinload(TransportFare.from_destination),
        selectinload(TransportFare.to_destination),
        selectinload(TransportFare.operator),
    )


@admin_router.get("/fares", response_model=list[AdminFareOut])
def admin_list_fares(
    operator_id: int | None = None,
    guide_only: bool = False,
    admin: User = Depends(manager_only),
    db: Session = Depends(get_db),
):
    """Saari fares: fare guide bhi aur operators ki bhi (draft samet)."""
    query = (
        _fare_query()
        .where(TransportFare.deleted_at.is_(None))
        .order_by(TransportFare.sort_order, TransportFare.id)
    )
    if guide_only:
        query = query.where(TransportFare.operator_id.is_(None))
    elif operator_id is not None:
        query = query.where(TransportFare.operator_id == operator_id)
    return [admin_fare_out(fare) for fare in db.scalars(query.limit(500)).all()]


def check_fare_operator(operator_id: int | None, db: Session) -> None:
    if operator_id is None:
        return
    operator = db.scalar(
        select(TransportOperator).where(
            TransportOperator.id == operator_id,
            TransportOperator.deleted_at.is_(None),
        )
    )
    if operator is None:
        raise HTTPException(status_code=404, detail="Operator not found")


@admin_router.post("/fares", response_model=AdminFareOut, status_code=201)
def admin_create_fare(
    data: FareIn, admin: User = Depends(manager_only), db: Session = Depends(get_db)
):
    check_fare_operator(data.operator_id, db)
    check_destination(data.from_destination_id, db)
    check_destination(data.to_destination_id, db)
    fare = TransportFare(is_indicative=True, **data.model_dump())
    db.add(fare)
    db.flush()
    write_audit(
        db, admin, "transport_fare.created", "transport_fare", fare.id,
        f"{fare.from_place} -> {fare.to_place}"
        + (" (fare guide)" if fare.operator_id is None else f" (operator {fare.operator_id})"),
    )
    db.commit()
    return admin_fare_out(db.scalar(_fare_query().where(TransportFare.id == fare.id)))


def find_any_fare(fare_id: int, db: Session) -> TransportFare:
    fare = db.scalar(
        _fare_query().where(
            TransportFare.id == fare_id, TransportFare.deleted_at.is_(None)
        )
    )
    if fare is None:
        raise HTTPException(status_code=404, detail="Fare not found")
    return fare


@admin_router.put("/fares/{fare_id}", response_model=AdminFareOut)
def admin_update_fare(
    fare_id: int,
    data: FareIn,
    admin: User = Depends(manager_only),
    db: Session = Depends(get_db),
):
    fare = find_any_fare(fare_id, db)
    check_fare_operator(data.operator_id, db)
    check_destination(data.from_destination_id, db)
    check_destination(data.to_destination_id, db)
    for field, value in data.model_dump().items():
        setattr(fare, field, value)
    fare.is_indicative = True
    write_audit(
        db, admin, "transport_fare.updated", "transport_fare", fare.id,
        f"{fare.from_place} -> {fare.to_place}",
    )
    db.commit()
    return admin_fare_out(find_any_fare(fare_id, db))


@admin_router.delete("/fares/{fare_id}", status_code=204)
def admin_delete_fare(
    fare_id: int, admin: User = Depends(manager_only), db: Session = Depends(get_db)
):
    fare = find_any_fare(fare_id, db)
    fare.deleted_at = datetime.now(timezone.utc)
    write_audit(
        db, admin, "transport_fare.deleted", "transport_fare", fare.id,
        f"{fare.from_place} -> {fare.to_place}",
    )
    db.commit()
    return None


@admin_router.get("/requests", response_model=list[TransportRequestOut])
def admin_list_requests(
    status: RequestStatus | None = None,
    operator_id: int | None = None,
    general_only: bool = False,
    admin: User = Depends(manager_only),
    db: Session = Depends(get_db),
):
    """Saari requests; aam requests (bina operator) bhi yahin aati hain."""
    query = (
        select(TransportRequest)
        .options(selectinload(TransportRequest.operator))
        .order_by(TransportRequest.created_at.desc(), TransportRequest.id.desc())
        .limit(200)
    )
    if status:
        query = query.where(TransportRequest.status == status)
    if general_only:
        query = query.where(TransportRequest.operator_id.is_(None))
    elif operator_id is not None:
        query = query.where(TransportRequest.operator_id == operator_id)
    return [request_out(req) for req in db.scalars(query).all()]


@admin_router.patch("/requests/{request_id}", response_model=TransportRequestOut)
def admin_decide_request(
    request_id: int,
    data: DecisionIn,
    admin: User = Depends(manager_only),
    db: Session = Depends(get_db),
):
    req = db.scalar(
        select(TransportRequest)
        .where(TransportRequest.id == request_id)
        .options(selectinload(TransportRequest.operator))
    )
    if req is None:
        raise HTTPException(status_code=404, detail="Transport request not found")
    return request_out(apply_decision(db, req, admin, data))
