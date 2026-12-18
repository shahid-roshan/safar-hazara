"""Manual advisories aur emergency directory (Module 6).

Sir ke roadmap Phase 1 ka ye hissa tourist ko safar se pehle aur safar
ke dauran mehfooz rakhta hai:

- Advisories admin/moderator haath se publish karta hai (mosam, road,
  official elaan, safety, event). Platform par koi farzi "live weather"
  nahi hai — jo advisory hai wohi hai, us ke source aur muddat ke saath.
  Muddat khatam ho jaye to advisory khud public se hat jati hai; is ke
  liye koi cron job nahi chahiye, active hona waqt se hisaab hota hai.
- Emergency directory mein sirf pakke, mashhoor number seed hote hain
  (Rescue 1122, Police 15, NHMP 130, KP Tourist Helpline 1422). Local
  hospital/mechanic/petrol ke number admin tasdeeq karke jodega — ghalat
  emergency number, number na hone se zyada khatarnak hai.

RBAC: advisory moderator bhi publish kar sakta hai (road/mosam ki khabar
waqt par jani chahiye), lekin emergency directory sirf manager roles
(super/regional admin) badalte hain kyun ke wahan ek ghalat number
seedha tourist ko nuqsan de sakta hai. Har tabdeeli audit log mein jati
hai.
"""

import re
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy import case, or_, select
from sqlalchemy.orm import Session, selectinload

from auth import PHONE_PATTERN, get_db, require_roles, write_audit
from hotels import PlaceRef
from validation import like_pattern
from models import (
    ADMIN_ROLES,
    MANAGER_ROLES,
    Advisory,
    Destination,
    District,
    EmergencyContact,
    Favourite,
    Hotel,
    User,
)
from notify import notify

AdvisoryType = Literal["weather", "road", "official", "safety", "event"]
Severity = Literal["info", "caution", "warning", "danger"]
AdvisoryStatus = Literal["draft", "published", "archived"]
EmergencyCategory = Literal[
    "rescue", "police", "tourist_police", "helpline", "hospital",
    "mechanic", "petrol", "tourism_office", "other",
]
PublishStatus = Literal["published", "draft"]

# Emergency number chhota bhi ho sakta hai (15, 130, 1122, 1422), is liye
# aam phone wala pattern yahan nahi chalta; ye sirf shakal check karta hai.
EMERGENCY_PHONE_PATTERN = re.compile(r"^\+?[0-9][0-9\s\-]{1,18}$")

# Sirf ye chaar number seed hote hain — ye Pakistan bhar mein mashhoor,
# pakke public number hain. (category, name, phone, notes, sort_order)
SEED_CONTACTS = [
    ("rescue", "Rescue 1122", "1122",
     "For medical emergencies, fire and rescue. Free of charge across Pakistan.", 1),
    ("police", "Police Emergency", "15",
     "For immediate police assistance.", 2),
    ("helpline", "Motorway Police (NHMP)", "130",
     "Help and road information on national highways and motorways.", 3),
    ("helpline", "KP Tourist Helpline", "1422",
     "Tourist guidance and complaints in Khyber Pakhtunkhwa.", 4),
]


def ensure_assistance(db: Session) -> None:
    """Mashhoor emergency number seed karta hai. Safe aur idempotent.

    Jo number pehle se hai usay chhoota nahi; admin ne koi number delete
    kiya ho to woh dobara nahi banta. Local number yahan kabhi nahi
    bante — woh admin tasdeeq karke directory mein jodega.
    """
    existing = {
        (contact.name.lower(), contact.phone)
        for contact in db.scalars(select(EmergencyContact)).all()
    }
    changed = False
    for category, name, phone, notes, order in SEED_CONTACTS:
        if (name.lower(), phone) in existing:
            continue
        db.add(
            EmergencyContact(
                category=category,
                name=name,
                phone=phone,
                notes=notes,
                is_24h=True,
                sort_order=order,
                status="published",
            )
        )
        changed = True
    if changed:
        db.commit()


# ---------- Waqt aur scope ke usool ----------

def _as_utc(value: datetime | None) -> datetime | None:
    """SQLite waqt ko timezone ke baghair rakhta hai; usay UTC samajhte hain."""
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def is_active(advisory: Advisory, now: datetime | None = None) -> bool:
    """Advisory public hai ya nahi: published ho aur muddat ke andar ho."""
    if advisory.status != "published" or advisory.deleted_at is not None:
        return False
    moment = now or datetime.now(timezone.utc)
    starts = _as_utc(advisory.starts_at)
    ends = _as_utc(advisory.ends_at)
    if starts and starts > moment:
        return False
    if ends and ends <= moment:
        return False
    return True


def _scope_filter(query, model, district_id: int | None, destination: Destination | None):
    """Scope ka filter: khaas jagah wali cheez ke saath aam wali bhi aati hai.

    Destination se filter ho to us jagah ki, us ke district ki aur poori
    Hazara wali — teeno laagu hoti hain. District se filter ho to district
    wali aur poori Hazara wali. Bina filter ke sab aata hai.
    """
    global_scope = (model.district_id.is_(None)) & (model.destination_id.is_(None))
    if destination is not None:
        # Khaas jagah wali cheez sirf usi jagah ki hai; district wali
        # woh hai jis par destination khaali ho. (Pehle district match
        # par dusri jagah ki advisory bhi aa jati thi.)
        conditions = [model.destination_id == destination.id, global_scope]
        if destination.district_id:
            conditions.append(
                (model.district_id == destination.district_id)
                & (model.destination_id.is_(None))
            )
        return query.where(or_(*conditions))
    if district_id is not None:
        return query.where(
            or_(
                (model.district_id == district_id)
                & (model.destination_id.is_(None)),
                global_scope,
            )
        )
    return query


def _find_destination(
    db: Session, destination_id: int | None, public: bool = False
) -> Destination | None:
    if destination_id is None:
        return None
    destination = db.get(Destination, destination_id)
    if destination is None or destination.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Destination not found")
    # Public filter mein draft jagah maujood hi nahi maani jati.
    if public and destination.status != "published":
        raise HTTPException(status_code=404, detail="Destination not found")
    return destination


def _check_scope(db: Session, district_id: int | None, destination_id: int | None) -> None:
    if district_id is not None and db.get(District, district_id) is None:
        raise HTTPException(status_code=422, detail="Please select a valid district")
    _find_destination(db, destination_id)


# ---------- Schemas ----------

class AdvisoryOut(BaseModel):
    id: int
    title: str
    body: str
    advisory_type: str
    severity: str
    district: PlaceRef | None = None
    destination: PlaceRef | None = None
    scope_label: str
    source: str | None = None
    starts_at: datetime
    ends_at: datetime | None = None
    status: str
    is_active: bool
    published_at: datetime | None = None
    created_at: datetime
    updated_at: datetime | None = None


class AdvisoryIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    title: str = Field(min_length=5, max_length=180)
    body: str = Field(min_length=10, max_length=4000)
    advisory_type: AdvisoryType = "official"
    severity: Severity = "info"
    district_id: int | None = None
    destination_id: int | None = None
    source: str | None = Field(default=None, max_length=150)
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    status: AdvisoryStatus = "draft"

    @model_validator(mode="after")
    def check_window(self):
        starts = _as_utc(self.starts_at)
        ends = _as_utc(self.ends_at)
        if starts and ends and ends <= starts:
            raise ValueError("The advisory end time (ends_at) must be after the start time (starts_at)")
        return self


class EmergencyContactOut(BaseModel):
    id: int
    category: str
    name: str
    phone: str
    whatsapp: str | None = None
    district: PlaceRef | None = None
    destination: PlaceRef | None = None
    scope_label: str
    address: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    notes: str | None = None
    is_24h: bool
    sort_order: int
    status: str


class EmergencyGroupOut(BaseModel):
    category: str
    contacts: list[EmergencyContactOut]


class EmergencyContactIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    category: EmergencyCategory
    name: str = Field(min_length=2, max_length=150)
    phone: str = Field(min_length=2, max_length=30)
    whatsapp: str | None = Field(default=None, max_length=30)
    district_id: int | None = None
    destination_id: int | None = None
    address: str | None = Field(default=None, max_length=300)
    # Map pin ke liye; sirf tab bharein jab jagah pakki maloom ho.
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    notes: str | None = Field(default=None, max_length=1000)
    is_24h: bool = False
    sort_order: int = Field(default=0, ge=0, le=999)
    status: PublishStatus = "published"

    @field_validator("phone")
    @classmethod
    def phone_must_look_right(cls, value: str) -> str:
        if not EMERGENCY_PHONE_PATTERN.match(value):
            raise ValueError("Please enter a valid phone number, for example 1122 or 0341-1234567")
        return value

    @field_validator("whatsapp")
    @classmethod
    def whatsapp_must_look_right(cls, value: str | None) -> str | None:
        if value and not PHONE_PATTERN.match(value):
            raise ValueError("Please enter a valid WhatsApp number, for example 0341-1234567")
        return value


def _place_ref(place) -> PlaceRef | None:
    if place is None:
        return None
    return PlaceRef(id=place.id, name=place.name, slug=place.slug)


def _scope_label(district: District | None, destination: Destination | None) -> str:
    if destination is not None:
        return destination.name
    if district is not None:
        return f"District {district.name}"
    return "All of Hazara"


def advisory_out(advisory: Advisory) -> AdvisoryOut:
    return AdvisoryOut(
        id=advisory.id,
        title=advisory.title,
        body=advisory.body,
        advisory_type=advisory.advisory_type,
        severity=advisory.severity,
        district=_place_ref(advisory.district),
        destination=_place_ref(advisory.destination),
        scope_label=_scope_label(advisory.district, advisory.destination),
        source=advisory.source,
        starts_at=_as_utc(advisory.starts_at),
        ends_at=_as_utc(advisory.ends_at),
        status=advisory.status,
        is_active=is_active(advisory),
        published_at=_as_utc(advisory.published_at),
        created_at=_as_utc(advisory.created_at),
        updated_at=_as_utc(advisory.updated_at),
    )


def contact_out(contact: EmergencyContact) -> EmergencyContactOut:
    return EmergencyContactOut(
        id=contact.id,
        category=contact.category,
        name=contact.name,
        phone=contact.phone,
        whatsapp=contact.whatsapp,
        district=_place_ref(contact.district),
        destination=_place_ref(contact.destination),
        scope_label=_scope_label(contact.district, contact.destination),
        address=contact.address,
        latitude=contact.latitude,
        longitude=contact.longitude,
        notes=contact.notes,
        is_24h=contact.is_24h,
        sort_order=contact.sort_order,
        status=contact.status,
    )


# ---------- Public API ----------

router = APIRouter(tags=["assistance"])

_SEVERITY_ORDER = case(
    (Advisory.severity == "danger", 0),
    (Advisory.severity == "warning", 1),
    (Advisory.severity == "caution", 2),
    else_=3,
)


@router.get(
    "/advisories",
    response_model=list[AdvisoryOut],
    summary="List active travel advisories",
    description=(
        "Public read. Only published advisories inside their validity "
        "window are returned, most severe first. Advisories are published "
        "manually by staff from named sources — there is no live weather "
        "feed, and this endpoint must never be presented as one. Scope "
        "filters include district-wide and Hazara-wide advisories, never "
        "another destination's. Example values are illustrative."
    ),
    responses={200: {"description": "Active advisories", "content": {"application/json": {"example": [
        {"id": 9, "title": "Illustrative advisory", "body": "Example text only.",
         "advisory_type": "weather", "severity": "caution", "scope_label": "All of Hazara",
         "source": "Example source", "starts_at": "2026-12-18T00:00:00Z", "ends_at": None,
         "status": "published", "is_active": True, "published_at": "2026-12-18T00:00:00Z",
         "created_at": "2026-12-18T00:00:00Z", "updated_at": None}
    ]}}}},
)
def list_advisories(
    advisory_type: AdvisoryType | None = Query(default=None, alias="type"),
    severity: Severity | None = None,
    district_id: int | None = None,
    destination_id: int | None = None,
    db: Session = Depends(get_db),
):
    """Sirf active advisories: published aur muddat ke andar.

    Khatarnak (danger) sab se pehle, phir nayi advisory pehle — tourist
    ko sab se ahem baat sab se pehle nazar aani chahiye.
    """
    now = datetime.now(timezone.utc)
    destination = _find_destination(db, destination_id, public=True)
    query = (
        select(Advisory)
        .options(selectinload(Advisory.district), selectinload(Advisory.destination))
        .where(
            Advisory.status == "published",
            Advisory.deleted_at.is_(None),
            Advisory.starts_at <= now,
            or_(Advisory.ends_at.is_(None), Advisory.ends_at > now),
            # Draft/delete shuda jagah ki advisory public nahi hoti.
            or_(
                Advisory.destination_id.is_(None),
                Advisory.destination_id.in_(
                    select(Destination.id).where(
                        Destination.status == "published",
                        Destination.deleted_at.is_(None),
                    )
                ),
            ),
        )
    )
    if advisory_type:
        query = query.where(Advisory.advisory_type == advisory_type)
    if severity:
        query = query.where(Advisory.severity == severity)
    query = _scope_filter(query, Advisory, district_id, destination)
    rows = db.scalars(
        query.order_by(_SEVERITY_ORDER, Advisory.published_at.desc(), Advisory.id.desc())
        .limit(100)
    ).all()
    return [advisory_out(row) for row in rows]


@router.get(
    "/advisories/{advisory_id}",
    response_model=AdvisoryOut,
    summary="Get one active advisory",
    description=(
        "Public read. Draft, archived, expired, not-yet-started or "
        "draft-destination advisories return 404, exactly as if they did "
        "not exist. Example values are illustrative."
    ),
    responses={200: {"description": "Active advisory", "content": {"application/json": {"example":
        {"id": 9, "title": "Illustrative advisory", "body": "Example text only.",
         "advisory_type": "weather", "severity": "caution", "scope_label": "All of Hazara",
         "source": "Example source", "starts_at": "2026-12-18T00:00:00Z", "ends_at": None,
         "status": "published", "is_active": True, "published_at": "2026-12-18T00:00:00Z",
         "created_at": "2026-12-18T00:00:00Z", "updated_at": None}
    }}}, 404: {"description": "Advisory not found", "content": {"application/json": {"example": {"detail": "Advisory not found"}}}}},
)
def get_advisory(advisory_id: int, db: Session = Depends(get_db)):
    advisory = db.scalar(
        select(Advisory)
        .options(selectinload(Advisory.district), selectinload(Advisory.destination))
        .where(Advisory.id == advisory_id)
    )
    # Draft, archived ya muddat khatam — public ke liye maujood hi nahi.
    # Draft jagah ki advisory bhi public nahi.
    if advisory is None or not is_active(advisory):
        raise HTTPException(status_code=404, detail="Advisory not found")
    place = advisory.destination
    if place is not None and (
        place.status != "published" or place.deleted_at is not None
    ):
        raise HTTPException(status_code=404, detail="Advisory not found")
    return advisory_out(advisory)


@router.get(
    "/emergency-contacts",
    response_model=list[EmergencyContactOut] | list[EmergencyGroupOut],
    summary="Emergency directory (published contacts only)",
    description=(
        "Public read. Only published contacts are returned; national "
        "numbers (for example Rescue 1122, NHMP 130, KP tourist helpline "
        "1422) are always included even when a district/destination "
        "filter is used. With grouped=true the same contacts are grouped "
        "by category. Coordinates are null unless the exact location is "
        "known — never approximate a pin silently. Numbers must be "
        "quoted exactly as returned, never generated. Example values "
        "are illustrative apart from the national helpline itself."
    ),
    responses={200: {"description": "Emergency contacts, or category groups when grouped=true", "content": {"application/json": {"example": [
        {"id": 1, "category": "rescue", "name": "Rescue 1122", "phone": "1122",
         "scope_label": "All of Hazara", "is_24h": True, "sort_order": 1, "status": "published"}
    ]}}}},
)
def list_emergency_contacts(
    category: EmergencyCategory | None = None,
    district_id: int | None = None,
    destination_id: int | None = None,
    q: str | None = Query(default=None, max_length=80),
    grouped: bool = False,
    db: Session = Depends(get_db),
):
    """Emergency directory. grouped=true par category ke hisaab se bandhi hui.

    District/destination filter par qaumi number (1122, 1422) hamesha
    saath aate hain — woh har jagah kaam karte hain.
    """
    destination = _find_destination(db, destination_id, public=True)
    query = (
        select(EmergencyContact)
        .options(
            selectinload(EmergencyContact.district),
            selectinload(EmergencyContact.destination),
        )
        .where(
            EmergencyContact.status == "published",
            EmergencyContact.deleted_at.is_(None),
            or_(
                EmergencyContact.destination_id.is_(None),
                EmergencyContact.destination_id.in_(
                    select(Destination.id).where(
                        Destination.status == "published",
                        Destination.deleted_at.is_(None),
                    )
                ),
            ),
        )
    )
    if category:
        query = query.where(EmergencyContact.category == category)
    if q:
        like = like_pattern(q)
        query = query.where(
            or_(
                EmergencyContact.name.ilike(like, escape="\\"),
                EmergencyContact.phone.ilike(like, escape="\\"),
                EmergencyContact.address.ilike(like, escape="\\"),
            )
        )
    query = _scope_filter(query, EmergencyContact, district_id, destination)
    rows = db.scalars(
        query.order_by(
            EmergencyContact.sort_order, EmergencyContact.name, EmergencyContact.id
        ).limit(300)
    ).all()
    contacts = [contact_out(row) for row in rows]
    if not grouped:
        return contacts
    groups: dict[str, list[EmergencyContactOut]] = {}
    for contact in contacts:
        groups.setdefault(contact.category, []).append(contact)
    return [
        EmergencyGroupOut(category=cat, contacts=items)
        for cat, items in groups.items()
    ]


# ---------- Admin / moderator ----------

admin_router = APIRouter(prefix="/admin", tags=["admin-assistance"])
# Advisory waqt par publish honi chahiye, is liye moderator bhi kar sakta hai.
advisory_staff = require_roles(*ADMIN_ROLES)
# Emergency number sirf manager badalta hai — ghalat number seedha nuqsan hai.
manager_only = require_roles(*MANAGER_ROLES)


def _find_advisory(db: Session, advisory_id: int) -> Advisory:
    advisory = db.get(Advisory, advisory_id)
    if advisory is None or advisory.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Advisory not found")
    return advisory


def _find_contact(db: Session, contact_id: int) -> EmergencyContact:
    contact = db.get(EmergencyContact, contact_id)
    if contact is None or contact.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Emergency contact not found")
    return contact


def _apply_advisory(advisory: Advisory, data: AdvisoryIn, actor: User) -> bool:
    """Advisory par data lagata hai; True jab woh is dafa publish hui ho."""
    now = datetime.now(timezone.utc)
    advisory.title = data.title
    advisory.body = data.body
    advisory.advisory_type = data.advisory_type
    advisory.severity = data.severity
    advisory.district_id = data.district_id
    advisory.destination_id = data.destination_id
    advisory.source = data.source
    advisory.starts_at = _as_utc(data.starts_at) or now
    advisory.ends_at = _as_utc(data.ends_at)
    became_published = data.status == "published" and advisory.status != "published"
    if became_published:
        advisory.published_by = actor.id
        advisory.published_at = now
    advisory.status = data.status
    return became_published


# Ek advisory par zyada se zyada itne users ko khabar jati hai. Hazara
# ke scale par ye hadh kabhi nahi aayegi; ye sirf is liye hai ke ghalti
# se poora database notification se na bhar jaye.
ADVISORY_NOTIFY_CAP = 500


def _notify_advisory_audience(db: Session, advisory: Advisory, actor: User) -> int:
    """Advisory publish ho to un users ko khabar jin ki save ki jagah mutasir hai.

    Scope destination ho to us jagah (aur wahan ke hotels) ko save karne
    wale; district ho to us district ki jaghon ko save karne wale; dono
    khaali hon to woh sab jinhon ne koi jagah save ki hui hai. Publish
    karne wale ko apni khabar nahi jati.
    """
    query = select(Favourite.user_id).distinct()
    if advisory.destination_id is not None:
        query = query.where(
            or_(
                Favourite.destination_id == advisory.destination_id,
                Favourite.hotel_id.in_(
                    select(Hotel.id).where(
                        Hotel.destination_id == advisory.destination_id
                    )
                ),
            )
        )
    elif advisory.district_id is not None:
        district_places = select(Destination.id).where(
            Destination.district_id == advisory.district_id
        )
        query = query.where(
            or_(
                Favourite.destination_id.in_(district_places),
                Favourite.hotel_id.in_(
                    select(Hotel.id).where(Hotel.destination_id.in_(district_places))
                ),
            )
        )
    user_ids = [
        user_id
        for user_id in db.scalars(query.limit(ADVISORY_NOTIFY_CAP + 1)).all()
        if user_id != actor.id
    ][:ADVISORY_NOTIFY_CAP]
    for user_id in user_ids:
        notify(
            db, user_id, "advisory_published",
            f"New advisory: {advisory.title}",
            advisory.body[:300],
            "/advisories",
        )
    return len(user_ids)


@admin_router.get("/advisories", response_model=list[AdvisoryOut])
def admin_list_advisories(
    status: AdvisoryStatus | None = None,
    staff: User = Depends(advisory_staff),
    db: Session = Depends(get_db),
):
    query = (
        select(Advisory)
        .options(selectinload(Advisory.district), selectinload(Advisory.destination))
        .where(Advisory.deleted_at.is_(None))
    )
    if status:
        query = query.where(Advisory.status == status)
    rows = db.scalars(
        query.order_by(Advisory.created_at.desc(), Advisory.id.desc()).limit(200)
    ).all()
    return [advisory_out(row) for row in rows]


@admin_router.post("/advisories", response_model=AdvisoryOut, status_code=201)
def admin_create_advisory(
    data: AdvisoryIn,
    staff: User = Depends(advisory_staff),
    db: Session = Depends(get_db),
):
    _check_scope(db, data.district_id, data.destination_id)
    advisory = Advisory(status="draft")
    became_published = _apply_advisory(advisory, data, staff)
    db.add(advisory)
    db.flush()
    write_audit(
        db, staff, "advisory.created", "advisory", advisory.id,
        f"{advisory.severity}/{advisory.advisory_type}: {advisory.title} ({advisory.status})",
    )
    if became_published:
        _notify_advisory_audience(db, advisory, staff)
    db.commit()
    db.refresh(advisory)
    return advisory_out(advisory)


@admin_router.put("/advisories/{advisory_id}", response_model=AdvisoryOut)
def admin_update_advisory(
    advisory_id: int,
    data: AdvisoryIn,
    staff: User = Depends(advisory_staff),
    db: Session = Depends(get_db),
):
    _check_scope(db, data.district_id, data.destination_id)
    advisory = _find_advisory(db, advisory_id)
    became_published = _apply_advisory(advisory, data, staff)
    write_audit(
        db, staff, "advisory.updated", "advisory", advisory.id,
        f"{advisory.severity}/{advisory.advisory_type}: {advisory.title} ({advisory.status})",
    )
    if became_published:
        _notify_advisory_audience(db, advisory, staff)
    db.commit()
    db.refresh(advisory)
    return advisory_out(advisory)


@admin_router.patch("/advisories/{advisory_id}/publish", response_model=AdvisoryOut)
def admin_publish_advisory(
    advisory_id: int,
    staff: User = Depends(advisory_staff),
    db: Session = Depends(get_db),
):
    advisory = _find_advisory(db, advisory_id)
    now = datetime.now(timezone.utc)
    was_published = advisory.status == "published"
    advisory.status = "published"
    advisory.published_by = staff.id
    advisory.published_at = now
    # Muddat guzar chuki ho to publish karne ka faida nahi; aaghaz ab se
    # shuru karte hain taake elaan waqai nazar aaye.
    if _as_utc(advisory.starts_at) is None or (
        advisory.ends_at is not None and _as_utc(advisory.ends_at) <= now
    ):
        advisory.starts_at = now
        advisory.ends_at = None
    write_audit(
        db, staff, "advisory.published", "advisory", advisory.id,
        f"{advisory.severity}/{advisory.advisory_type}: {advisory.title}",
    )
    if not was_published:
        _notify_advisory_audience(db, advisory, staff)
    db.commit()
    db.refresh(advisory)
    return advisory_out(advisory)


@admin_router.patch("/advisories/{advisory_id}/archive", response_model=AdvisoryOut)
def admin_archive_advisory(
    advisory_id: int,
    staff: User = Depends(advisory_staff),
    db: Session = Depends(get_db),
):
    advisory = _find_advisory(db, advisory_id)
    advisory.status = "archived"
    write_audit(
        db, staff, "advisory.archived", "advisory", advisory.id, advisory.title
    )
    db.commit()
    db.refresh(advisory)
    return advisory_out(advisory)


@admin_router.delete("/advisories/{advisory_id}", status_code=204)
def admin_delete_advisory(
    advisory_id: int,
    staff: User = Depends(advisory_staff),
    db: Session = Depends(get_db),
):
    advisory = _find_advisory(db, advisory_id)
    advisory.deleted_at = datetime.now(timezone.utc)
    write_audit(db, staff, "advisory.deleted", "advisory", advisory.id, advisory.title)
    db.commit()
    return None


@admin_router.get("/emergency-contacts", response_model=list[EmergencyContactOut])
def admin_list_contacts(
    category: EmergencyCategory | None = None,
    manager: User = Depends(manager_only),
    db: Session = Depends(get_db),
):
    query = (
        select(EmergencyContact)
        .options(
            selectinload(EmergencyContact.district),
            selectinload(EmergencyContact.destination),
        )
        .where(EmergencyContact.deleted_at.is_(None))
    )
    if category:
        query = query.where(EmergencyContact.category == category)
    rows = db.scalars(
        query.order_by(
            EmergencyContact.sort_order, EmergencyContact.name, EmergencyContact.id
        ).limit(300)
    ).all()
    return [contact_out(row) for row in rows]


def _apply_contact(contact: EmergencyContact, data: EmergencyContactIn) -> None:
    contact.category = data.category
    contact.name = data.name
    contact.phone = data.phone
    contact.whatsapp = data.whatsapp
    contact.district_id = data.district_id
    contact.destination_id = data.destination_id
    contact.address = data.address
    contact.latitude = data.latitude
    contact.longitude = data.longitude
    contact.notes = data.notes
    contact.is_24h = data.is_24h
    contact.sort_order = data.sort_order
    contact.status = data.status


@admin_router.post(
    "/emergency-contacts", response_model=EmergencyContactOut, status_code=201
)
def admin_create_contact(
    data: EmergencyContactIn,
    manager: User = Depends(manager_only),
    db: Session = Depends(get_db),
):
    _check_scope(db, data.district_id, data.destination_id)
    contact = EmergencyContact()
    _apply_contact(contact, data)
    db.add(contact)
    db.flush()
    write_audit(
        db, manager, "emergency_contact.created", "emergency_contact", contact.id,
        f"{contact.category}: {contact.name} {contact.phone}",
    )
    db.commit()
    db.refresh(contact)
    return contact_out(contact)


@admin_router.put(
    "/emergency-contacts/{contact_id}", response_model=EmergencyContactOut
)
def admin_update_contact(
    contact_id: int,
    data: EmergencyContactIn,
    manager: User = Depends(manager_only),
    db: Session = Depends(get_db),
):
    _check_scope(db, data.district_id, data.destination_id)
    contact = _find_contact(db, contact_id)
    _apply_contact(contact, data)
    write_audit(
        db, manager, "emergency_contact.updated", "emergency_contact", contact.id,
        f"{contact.category}: {contact.name} {contact.phone}",
    )
    db.commit()
    db.refresh(contact)
    return contact_out(contact)


@admin_router.delete("/emergency-contacts/{contact_id}", status_code=204)
def admin_delete_contact(
    contact_id: int,
    manager: User = Depends(manager_only),
    db: Session = Depends(get_db),
):
    contact = _find_contact(db, contact_id)
    contact.deleted_at = datetime.now(timezone.utc).replace(tzinfo=None)
    write_audit(
        db, manager, "emergency_contact.deleted", "emergency_contact",
        contact.id, f"{contact.name} {contact.phone}",
    )
    db.commit()
    return None
