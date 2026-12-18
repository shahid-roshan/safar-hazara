"""Geography aur destinations (Module 2).

Soch seedhi hai: Hazara code mein bandha hua nahi hai. Country se district
tak saari tartib database mein hai, har destination apne district se judi
hai, aur attraction (jheel, darra) apni bari jagah ke neeche rehti hai —
lekin har jagah ka apna page aur purana URL chalta rehta hai.

Public API sirf published jaghein dikhati hai. Draft aur delete ki hui
(soft delete) jaghein sirf admin ko nazar aati hain.
"""

import math
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from auth import get_db, require_roles, write_audit
from ratings import attach_destination_ratings
from validation import check_image_url, like_pattern
from models import (
    MANAGER_ROLES,
    Country,
    Destination,
    DestinationImage,
    District,
    Division,
    Province,
    User,
)

Category = Literal[
    "town", "valley", "lake", "pass", "hill_station", "waterfall", "historical"
]
Status = Literal["published", "draft"]

# ---------- Asal geography aur purani 11 jaghon ki pehchan ----------
# District ki taqseem asal hai: Kaghan valley wali jaghein Mansehra district
# mein hain, Galiyat aur Thandiani Abbottabad district mein. Bulandi sirf
# wahi likhi hai jo purane seed data mein pehle se maujood thi; baaki khaali
# hai, andaza nahi lagaya gaya.

GEOGRAPHY = {
    "country": ("Pakistan", "پاکستان", "pakistan", "PK"),
    "province": ("Khyber Pakhtunkhwa", "خیبر پختونخوا", "khyber-pakhtunkhwa"),
    "division": ("Hazara Division", "ہزارہ ڈویژن", "hazara-division"),
    "districts": [
        ("Mansehra", "مانسہرہ", "mansehra"),
        ("Abbottabad", "ایبٹ آباد", "abbottabad"),
        ("Haripur", "ہری پور", "haripur"),
        ("Battagram", "بٹگرام", "battagram"),
        ("Kohistan", "کوہستان", "kohistan"),
        ("Torghar", "تورغر", "torghar"),
    ],
}

# slug -> (district slug, category, parent slug, altitude m, family, featured)
KNOWN_PLACES = {
    "naran": ("mansehra", "town", None, None, True, True),
    "shogran": ("mansehra", "hill_station", None, None, True, True),
    "kaghan": ("mansehra", "valley", None, None, True, False),
    "manoor-valley": ("mansehra", "valley", "kaghan", 2200, True, True),
    "saif-ul-malook": ("mansehra", "lake", "naran", 3224, True, True),
    "dudipatsar-lake": ("mansehra", "lake", "naran", 3800, False, False),
    "ansoo-lake": ("mansehra", "lake", "naran", 4126, False, False),
    "babusar-pass": ("mansehra", "pass", "naran", 4173, None, True),
    "nathia-gali": ("abbottabad", "hill_station", None, None, True, True),
    "ayubia": ("abbottabad", "hill_station", None, None, True, False),
    "thandiani": ("abbottabad", "hill_station", None, None, True, False),
}


def ensure_geography(db: Session) -> None:
    """Geography seed karta hai aur purani jaghon ko district se jodta hai.

    Safe hai: jo cheez pehle se hai usay chhoota nahi, aur jo field admin
    ne khud bhar di hai woh bhi nahi badalta. Server start par chalta hai
    taake live database par bhi naya data khud aa jaye, haath se kuch
    chalaye baghair.
    """
    name, name_ur, slug, code = GEOGRAPHY["country"]
    country = db.scalar(select(Country).where(Country.slug == slug))
    if country is None:
        country = Country(name=name, name_ur=name_ur, slug=slug, code=code)
        db.add(country)
        db.flush()

    name, name_ur, slug = GEOGRAPHY["province"]
    province = db.scalar(select(Province).where(Province.slug == slug))
    if province is None:
        province = Province(country_id=country.id, name=name, name_ur=name_ur, slug=slug)
        db.add(province)
        db.flush()

    name, name_ur, slug = GEOGRAPHY["division"]
    division = db.scalar(select(Division).where(Division.slug == slug))
    if division is None:
        division = Division(province_id=province.id, name=name, name_ur=name_ur, slug=slug)
        db.add(division)
        db.flush()

    districts = {}
    for name, name_ur, slug in GEOGRAPHY["districts"]:
        district = db.scalar(select(District).where(District.slug == slug))
        if district is None:
            district = District(
                division_id=division.id, name=name, name_ur=name_ur, slug=slug
            )
            db.add(district)
            db.flush()
        districts[slug] = district

    places = {d.slug: d for d in db.scalars(select(Destination)).all()}
    for slug, (district_slug, category, parent_slug, altitude, family, featured) in (
        KNOWN_PLACES.items()
    ):
        place = places.get(slug)
        if place is None:
            continue
        if place.district_id is None:
            place.district_id = districts[district_slug].id
        if place.category == "valley" and category != "valley":
            place.category = category
        if place.parent_id is None and parent_slug in places:
            place.parent_id = places[parent_slug].id
        if place.altitude_m is None and altitude is not None:
            place.altitude_m = altitude
        if place.family_suitable is None and family is not None:
            place.family_suitable = family
        if featured:
            place.is_featured = True
        if slug == "manoor-valley" and not place.mobile_coverage:
            # Purane local_tips mein yehi likha tha; wahi baat sahi khane mein.
            place.mobile_coverage = "Mobile signal is weak along the way"
    db.commit()


# ---------- Schemas ----------

class PlaceRef(BaseModel):
    """Breadcrumb aur qareebi jaghon ke liye chhoti si pehchan."""

    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    slug: str


class DistrictRef(PlaceRef):
    division: str
    province: str
    country: str


class ImageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    image_url: str
    caption: str | None = None
    sort_order: int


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
    category: str = "valley"
    altitude_m: int | None = None
    history: str | None = None
    entry_fee: str | None = None
    accessibility: str | None = None
    family_suitable: bool | None = None
    facilities: str | None = None
    mobile_coverage: str | None = None
    restrictions: str | None = None
    is_featured: bool = False
    status: str = "published"
    district: DistrictRef | None = None
    parent: PlaceRef | None = None
    # Asal review rating (Module 8): approved reviews ka average.
    # Review na ho to None — farzi sitaare nahi dikhte.
    rating_average: float | None = None
    rating_count: int = 0


class NearbyOut(PlaceRef):
    category: str
    image_url: str | None = None
    distance_km: float


class DestinationDetailOut(DestinationOut):
    gallery: list[ImageOut] = []
    attractions: list[PlaceRef] = []
    nearby: list[NearbyOut] = []


def district_ref(district: District | None) -> DistrictRef | None:
    if district is None:
        return None
    division = district.division
    province = division.province if division else None
    country = province.country if province else None
    return DistrictRef(
        id=district.id,
        name=district.name,
        slug=district.slug,
        division=division.name if division else "",
        province=province.name if province else "",
        country=country.name if country else "",
    )


def destination_out(place: Destination) -> DestinationOut:
    # district/parent ORM objects hain; unhein haath se saaf shakal di jati hai.
    fields = {
        name: getattr(place, name, None)
        for name in DestinationOut.model_fields
        if name not in ("district", "parent")
    }
    fields["rating_count"] = fields["rating_count"] or 0
    # Parent draft ya delete ho to public jawab mein us ka naam/slug
    # nahi jata — woh jagah abhi public hai hi nahi.
    parent = place.parent
    if parent is not None and (
        parent.status != "published" or parent.deleted_at is not None
    ):
        parent = None
    return DestinationOut(
        **fields,
        district=district_ref(place.district),
        parent=PlaceRef.model_validate(parent) if parent else None,
    )


def distance_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Do jaghon ke darmiyan seedha fasla (haversine)."""
    radius = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    d_lat = math.radians(lat2 - lat1)
    d_lng = math.radians(lng2 - lng1)
    a = math.sin(d_lat / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(d_lng / 2) ** 2
    return round(2 * radius * math.asin(math.sqrt(a)), 1)


# ---------- Public API ----------

router = APIRouter(tags=["places"])


class DistrictNode(BaseModel):
    id: int
    name: str
    name_ur: str | None = None
    slug: str
    destinations: int


class DivisionNode(BaseModel):
    id: int
    name: str
    name_ur: str | None = None
    slug: str
    districts: list[DistrictNode]


class ProvinceNode(BaseModel):
    id: int
    name: str
    name_ur: str | None = None
    slug: str
    divisions: list[DivisionNode]


class CountryNode(BaseModel):
    id: int
    name: str
    name_ur: str | None = None
    slug: str
    code: str | None = None
    provinces: list[ProvinceNode]


@router.get("/geography", response_model=list[CountryNode])
def geography_tree(db: Session = Depends(get_db)):
    """Poori tartib ek hi jawab mein, har district ki jaghon ki ginti ke saath."""
    counts = dict(
        db.execute(
            select(Destination.district_id, func.count())
            .where(
                Destination.status == "published",
                Destination.deleted_at.is_(None),
                Destination.district_id.is_not(None),
            )
            .group_by(Destination.district_id)
        ).all()
    )
    countries = db.scalars(
        select(Country).options(
            selectinload(Country.provinces)
            .selectinload(Province.divisions)
            .selectinload(Division.districts)
        )
    ).all()
    return [
        CountryNode(
            id=c.id, name=c.name, name_ur=c.name_ur, slug=c.slug, code=c.code,
            provinces=[
                ProvinceNode(
                    id=p.id, name=p.name, name_ur=p.name_ur, slug=p.slug,
                    divisions=[
                        DivisionNode(
                            id=dv.id, name=dv.name, name_ur=dv.name_ur, slug=dv.slug,
                            districts=[
                                DistrictNode(
                                    id=d.id, name=d.name, name_ur=d.name_ur, slug=d.slug,
                                    destinations=counts.get(d.id, 0),
                                )
                                for d in dv.districts
                            ],
                        )
                        for dv in p.divisions
                    ],
                )
                for p in c.provinces
            ],
        )
        for c in countries
    ]


@router.get(
    "/destinations",
    response_model=list[DestinationOut],
    summary="List published destinations",
    description=(
        "Public read. Only published, non-deleted destinations are returned; "
        "drafts never appear. Supports district/category/featured/family "
        "filters, text search, sorting and limit/offset pagination. The "
        "total matching count is in the X-Total-Count response header. "
        "rating_average is null when there are no approved reviews yet — "
        "it is never invented. Example values are illustrative."
    ),
    responses={200: {"description": "Published destinations", "content": {"application/json": {"example": [
        {"id": 3, "name": "Naran", "slug": "naran", "description": "Illustrative example only.",
         "latitude": 34.9042, "longitude": 73.6503, "best_season": "May to September",
         "category": "town", "altitude_m": 2399, "family_suitable": True,
         "is_featured": True, "status": "published", "rating_average": None, "rating_count": 0}
    ]}}}},
)
def list_destinations(
    response: Response,
    district: str | None = None,
    category: Category | None = None,
    featured: bool | None = None,
    family_friendly: bool | None = None,
    search: str | None = Query(default=None, max_length=100),
    sort: Literal["name", "featured", "altitude"] = "featured",
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    """Published jaghein, filter aur pagination ke saath.

    Jawab hamesha list hai (purana frontend bhi yehi samajhta hai); kul
    ginti X-Total-Count header mein milti hai.
    """
    query = (
        select(Destination)
        .where(Destination.status == "published", Destination.deleted_at.is_(None))
        .options(
            selectinload(Destination.district)
            .selectinload(District.division)
            .selectinload(Division.province)
            .selectinload(Province.country),
            selectinload(Destination.parent),
        )
    )
    count_query = select(func.count()).select_from(Destination).where(
        Destination.status == "published", Destination.deleted_at.is_(None)
    )
    conditions = []
    if district:
        conditions.append(
            Destination.district_id.in_(
                select(District.id).where(District.slug == district)
            )
        )
    if category:
        conditions.append(Destination.category == category)
    if featured is not None:
        conditions.append(Destination.is_featured.is_(featured))
    if family_friendly is not None:
        conditions.append(Destination.family_suitable.is_(family_friendly))
    if search:
        pattern = like_pattern(search)
        conditions.append(
            or_(
                func.lower(Destination.name).like(pattern, escape="\\"),
                func.lower(Destination.description).like(pattern, escape="\\"),
            )
        )
    for condition in conditions:
        query = query.where(condition)
        count_query = count_query.where(condition)

    if sort == "name":
        query = query.order_by(Destination.name)
    elif sort == "altitude":
        query = query.order_by(Destination.altitude_m.desc().nullslast(), Destination.name)
    else:
        query = query.order_by(Destination.is_featured.desc(), Destination.name)

    response.headers["X-Total-Count"] = str(db.scalar(count_query) or 0)
    places = db.scalars(query.limit(limit).offset(offset)).all()
    attach_destination_ratings(db, list(places))
    return [destination_out(p) for p in places]


def find_published(slug: str, db: Session) -> Destination:
    place = db.scalar(
        select(Destination)
        .where(
            Destination.slug == slug,
            Destination.status == "published",
            Destination.deleted_at.is_(None),
        )
        .options(
            selectinload(Destination.district)
            .selectinload(District.division)
            .selectinload(Division.province)
            .selectinload(Province.country),
            selectinload(Destination.parent),
            selectinload(Destination.attractions),
            selectinload(Destination.images),
        )
    )
    if place is None:
        raise HTTPException(status_code=404, detail="Destination not found")
    return place


@router.get(
    "/destinations/{slug}",
    response_model=DestinationDetailOut,
    summary="Get one published destination by slug",
    description=(
        "Public read. Returns the destination with its district breadcrumb, "
        "gallery, published attractions and the four nearest published "
        "places with straight-line distance_km. Unknown, draft or deleted "
        "slugs return 404. Fields that are not verified (for example "
        "entry_fee) stay null instead of being guessed. Example values "
        "are illustrative."
    ),
    responses={200: {"description": "Destination detail", "content": {"application/json": {"example":
        {"id": 3, "name": "Naran", "slug": "naran", "description": "Illustrative example only.",
         "latitude": 34.9042, "longitude": 73.6503, "category": "town", "altitude_m": 2399,
         "status": "published", "rating_average": None, "rating_count": 0,
         "gallery": [], "attractions": [], "nearby": []}
    }}}, 404: {"description": "Destination not found", "content": {"application/json": {"example": {"detail": "Destination not found"}}}}},
)
def get_destination(slug: str, db: Session = Depends(get_db)):
    place = find_published(slug, db)
    attach_destination_ratings(db, [place])
    detail = DestinationDetailOut(**destination_out(place).model_dump())
    # Gallery: pehli tasveer hamesha main image, phir admin ki add ki hui.
    gallery = []
    if place.image_url:
        gallery.append(
            ImageOut(id=0, image_url=place.image_url, caption=place.name, sort_order=-1)
        )
    gallery.extend(ImageOut.model_validate(img) for img in place.images)
    detail.gallery = gallery
    detail.attractions = [
        PlaceRef.model_validate(a)
        for a in place.attractions
        if a.status == "published" and a.deleted_at is None
    ]
    # Qareebi jaghein faslay se nikalti hain — alag table ki zaroorat nahi,
    # coordinates badlein to list khud theek ho jati hai.
    others = db.scalars(
        select(Destination).where(
            Destination.id != place.id,
            Destination.status == "published",
            Destination.deleted_at.is_(None),
        )
    ).all()
    nearby = sorted(
        (
            NearbyOut(
                id=o.id, name=o.name, slug=o.slug, category=o.category,
                image_url=o.image_url,
                distance_km=distance_km(
                    place.latitude, place.longitude, o.latitude, o.longitude
                ),
            )
            for o in others
        ),
        key=lambda n: n.distance_km,
    )
    detail.nearby = nearby[:4]
    return detail


# ---------- Admin: destinations aur geography ----------
# Sirf super/regional admin. Har tabdeeli audit log mein likhi jati hai.

admin_router = APIRouter(prefix="/admin", tags=["admin-places"])
managers = require_roles(*MANAGER_ROLES)


class DestinationIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=2, max_length=100)
    slug: str = Field(min_length=2, max_length=100, pattern=r"^[a-z0-9-]+$")
    description: str = Field(min_length=5, max_length=5000)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    best_season: str | None = Field(default=None, max_length=100)
    transport: str | None = Field(default=None, max_length=2000)
    packing_tips: str | None = Field(default=None, max_length=2000)
    local_tips: str | None = Field(default=None, max_length=2000)
    image_url: str | None = Field(default=None, max_length=500)
    district_id: int | None = None
    parent_id: int | None = None
    category: Category = "valley"
    altitude_m: int | None = Field(default=None, ge=0, le=9000)
    history: str | None = Field(default=None, max_length=5000)
    entry_fee: str | None = Field(default=None, max_length=120)
    accessibility: str | None = Field(default=None, max_length=2000)
    family_suitable: bool | None = None
    facilities: str | None = Field(default=None, max_length=2000)
    mobile_coverage: str | None = Field(default=None, max_length=200)
    restrictions: str | None = Field(default=None, max_length=2000)
    is_featured: bool = False
    status: Status = "published"

    @field_validator("image_url")
    @classmethod
    def image_must_be_safe_address(cls, value: str | None) -> str | None:
        return check_image_url(value)


def check_links(data: DestinationIn, db: Session, own_id: int | None = None) -> None:
    if data.district_id is not None and db.get(District, data.district_id) is None:
        raise HTTPException(status_code=400, detail="District not found")
    if data.parent_id is not None:
        if data.parent_id == own_id:
            raise HTTPException(
                status_code=400, detail="A place cannot be its own parent"
            )
        parent = db.get(Destination, data.parent_id)
        if parent is None or parent.deleted_at is not None:
            raise HTTPException(status_code=400, detail="Parent place not found")
        # Gol chakkar (A ka parent B, B ka parent A) bhi rokna hai,
        # warna breadcrumb/attractions ki tartib kabhi khatam na ho.
        seen = {own_id}
        cursor = parent
        while cursor is not None:
            if cursor.id in seen:
                raise HTTPException(
                    status_code=400,
                    detail="That would create a parent loop; please choose a different place",
                )
            seen.add(cursor.id)
            cursor = (
                db.get(Destination, cursor.parent_id)
                if cursor.parent_id is not None
                else None
            )


@admin_router.get("/destinations", response_model=list[DestinationOut])
def admin_list_destinations(
    admin: User = Depends(managers), db: Session = Depends(get_db)
):
    """Admin ko draft bhi dikhte hain; delete ki hui nahi."""
    places = db.scalars(
        select(Destination)
        .where(Destination.deleted_at.is_(None))
        .options(
            selectinload(Destination.district)
            .selectinload(District.division)
            .selectinload(Division.province)
            .selectinload(Province.country),
            selectinload(Destination.parent),
        )
        .order_by(Destination.name)
    ).all()
    return [destination_out(p) for p in places]


@admin_router.post("/destinations", response_model=DestinationOut, status_code=201)
def admin_create_destination(
    data: DestinationIn, admin: User = Depends(managers), db: Session = Depends(get_db)
):
    if db.scalar(select(Destination).where(Destination.slug == data.slug)) is not None:
        raise HTTPException(status_code=400, detail="A place with this slug already exists")
    check_links(data, db)
    place = Destination(**data.model_dump())
    db.add(place)
    db.flush()
    write_audit(db, admin, "destination.created", "destination", place.id, place.slug)
    db.commit()
    db.refresh(place)
    return destination_out(place)


@admin_router.put("/destinations/{destination_id}", response_model=DestinationOut)
def admin_update_destination(
    destination_id: int,
    data: DestinationIn,
    admin: User = Depends(managers),
    db: Session = Depends(get_db),
):
    place = db.get(Destination, destination_id)
    if place is None or place.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Destination not found")
    clash = db.scalar(
        select(Destination).where(
            Destination.slug == data.slug, Destination.id != destination_id
        )
    )
    if clash is not None:
        raise HTTPException(status_code=400, detail="A place with this slug already exists")
    check_links(data, db, own_id=destination_id)
    for field, value in data.model_dump().items():
        setattr(place, field, value)
    write_audit(db, admin, "destination.updated", "destination", place.id, place.slug)
    db.commit()
    db.refresh(place)
    return destination_out(place)


class StatusIn(BaseModel):
    status: Status


@admin_router.patch("/destinations/{destination_id}/status", response_model=DestinationOut)
def admin_set_status(
    destination_id: int,
    data: StatusIn,
    admin: User = Depends(managers),
    db: Session = Depends(get_db),
):
    place = db.get(Destination, destination_id)
    if place is None or place.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Destination not found")
    place.status = data.status
    write_audit(
        db, admin, f"destination.{data.status}", "destination", place.id, place.slug
    )
    db.commit()
    db.refresh(place)
    return destination_out(place)


@admin_router.delete("/destinations/{destination_id}", status_code=204)
def admin_delete_destination(
    destination_id: int, admin: User = Depends(managers), db: Session = Depends(get_db)
):
    """Soft delete: record rehta hai, public site se gayab ho jata hai.

    Hotels aur reports ko haath nahi lagta — jagah wapas laani ho to data
    maujood hai. (Purana hard delete history bhi mita deta tha.)
    """
    place = db.get(Destination, destination_id)
    if place is None or place.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Destination not found")
    place.deleted_at = datetime.now(timezone.utc).replace(tzinfo=None)
    place.status = "draft"
    write_audit(db, admin, "destination.deleted", "destination", place.id, place.slug)
    db.commit()
    return None


class ImageIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    image_url: str = Field(min_length=1, max_length=500)
    caption: str | None = Field(default=None, max_length=200)
    sort_order: int = Field(default=0, ge=-1000, le=1000)

    @field_validator("image_url")
    @classmethod
    def image_must_be_safe_address(cls, value: str) -> str:
        return check_image_url(value)


@admin_router.post(
    "/destinations/{destination_id}/images", response_model=ImageOut, status_code=201
)
def admin_add_image(
    destination_id: int,
    data: ImageIn,
    admin: User = Depends(managers),
    db: Session = Depends(get_db),
):
    place = db.get(Destination, destination_id)
    if place is None or place.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Destination not found")
    image = DestinationImage(destination_id=destination_id, **data.model_dump())
    db.add(image)
    write_audit(db, admin, "destination.image_added", "destination", destination_id, data.image_url)
    db.commit()
    db.refresh(image)
    return image


@admin_router.delete("/destinations/{destination_id}/images/{image_id}", status_code=204)
def admin_delete_image(
    destination_id: int,
    image_id: int,
    admin: User = Depends(managers),
    db: Session = Depends(get_db),
):
    image = db.get(DestinationImage, image_id)
    if image is None or image.destination_id != destination_id:
        raise HTTPException(status_code=404, detail="Image not found")
    db.delete(image)
    write_audit(db, admin, "destination.image_deleted", "destination", destination_id, str(image_id))
    db.commit()
    return None


# Geography admin: nayi division/district add karna (expansion ke liye).

class DivisionIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    province_id: int
    name: str = Field(min_length=2, max_length=100)
    name_ur: str | None = Field(default=None, max_length=100)
    slug: str = Field(min_length=2, max_length=100, pattern=r"^[a-z0-9-]+$")


class DistrictIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    division_id: int
    name: str = Field(min_length=2, max_length=100)
    name_ur: str | None = Field(default=None, max_length=100)
    slug: str = Field(min_length=2, max_length=100, pattern=r"^[a-z0-9-]+$")


class GeographyNodeOut(BaseModel):
    id: int
    name: str
    slug: str


@admin_router.post("/geography/divisions", response_model=GeographyNodeOut, status_code=201)
def admin_create_division(
    data: DivisionIn, admin: User = Depends(managers), db: Session = Depends(get_db)
):
    if db.get(Province, data.province_id) is None:
        raise HTTPException(status_code=400, detail="Province not found")
    if db.scalar(select(Division).where(Division.slug == data.slug)) is not None:
        raise HTTPException(status_code=400, detail="A division with this slug already exists")
    division = Division(**data.model_dump())
    db.add(division)
    db.flush()
    write_audit(db, admin, "geography.division_created", "division", division.id, division.slug)
    db.commit()
    return {"id": division.id, "name": division.name, "slug": division.slug}


@admin_router.post("/geography/districts", response_model=GeographyNodeOut, status_code=201)
def admin_create_district(
    data: DistrictIn, admin: User = Depends(managers), db: Session = Depends(get_db)
):
    if db.get(Division, data.division_id) is None:
        raise HTTPException(status_code=400, detail="Division not found")
    if db.scalar(select(District).where(District.slug == data.slug)) is not None:
        raise HTTPException(status_code=400, detail="A district with this slug already exists")
    district = District(**data.model_dump())
    db.add(district)
    db.flush()
    write_audit(db, admin, "geography.district_created", "district", district.id, district.slug)
    db.commit()
    return {"id": district.id, "name": district.name, "slug": district.slug}
