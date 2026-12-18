"""Community: reviews, favourites, notifications, map aur audit (Module 8).

Sir ke roadmap ka aakhri Phase 1 hissa:

- Reviews: sirf login wala user, ek jagah/hotel par
  ek review, pehle moderator ki nazar se guzarta hai. Rating ka average
  sirf approved reviews se banta hai — review na ho to average khaali,
  farzi sitaare kahin nahi.
- Favourites: dil wale button se save ki hui jagahen/hotels, account ke
  saath. Guest ke dil device par rehte hain; login par woh account mein
  mil jate hain (merge), kuch khoya nahi jata.
- Notifications: sirf app ke andar, sirf asal waqia par —
  booking/transport ka faisla, road report ki moderation, apni save ki
  jagah par advisory, review ka faisla.
- Map layers: ek hi halka jawab — destinations, hotels,
  road segments ka verified status, emergency contacts. Jahan hotel ki
  apni jagah (coordinates) maloom nahi wahan destination ki jagah aati
  hai aur saaf likha hota hai ke ye takreeban hai.
- Audit logs dashboard ke liye (sirf super admin).

RBAC: review moderation moderator bhi kar sakta hai; audit log sirf
super admin dekhta hai kyun ke wahan har admin ke kaam ka record hai.
"""

from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, selectinload

from auth import (
    RateLimiter,
    client_ip,
    get_current_user,
    get_db,
    get_optional_user,
    require_roles,
    write_audit,
)
from models import (
    ADMIN_ROLES,
    AuditLog,
    Destination,
    EmergencyContact,
    Favourite,
    Hotel,
    Notification,
    Review,
    RoadSegment,
    Role,
    Route,
    User,
)
from notify import notify
from ratings import attach_destination_ratings, attach_hotel_ratings, rating_summary
from roads import segment_statuses

# Review likhne ki hadh: ek ghante mein 20 — spam rokne ke liye kaafi hai,
# asal user ko kabhi tang nahi karegi.
review_limiter = RateLimiter(max_attempts=20, window_seconds=60 * 60)
favourite_limiter = RateLimiter(max_attempts=120, window_seconds=60 * 60)

moderator_plus = require_roles(*ADMIN_ROLES)
super_admin_only = require_roles(Role.SUPER_ADMIN)


# ---------- Schemas ----------

class ReviewIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    rating: int = Field(ge=1, le=5)
    title: str | None = Field(default=None, max_length=120)
    body: str = Field(min_length=10, max_length=2000)


class ReviewOut(BaseModel):
    id: int
    rating: int
    title: str | None = None
    body: str
    status: str
    author_name: str
    destination_id: int | None = None
    destination_name: str | None = None
    destination_slug: str | None = None
    hotel_id: int | None = None
    hotel_name: str | None = None
    is_mine: bool = False
    rejection_reason: str | None = None
    created_at: datetime
    updated_at: datetime | None = None


class ReviewListOut(BaseModel):
    rating_average: float | None = None
    rating_count: int = 0
    reviews: list[ReviewOut]
    # Login wala user apna review (pending bhi) alag se dekh sakta hai.
    my_review: ReviewOut | None = None


def review_out(review: Review, viewer: User | None = None) -> ReviewOut:
    mine = viewer is not None and review.user_id == viewer.id
    return ReviewOut(
        id=review.id,
        rating=review.rating,
        title=review.title,
        body=review.body,
        status=review.status,
        author_name=(review.user.name or "Tourist") if review.user else "Tourist",
        destination_id=review.destination_id,
        destination_name=review.destination.name if review.destination else None,
        destination_slug=review.destination.slug if review.destination else None,
        hotel_id=review.hotel_id,
        hotel_name=review.hotel.name if review.hotel else None,
        is_mine=mine,
        # Reject ki wajah sirf likhne wale ko aur staff ko nazar aati hai.
        rejection_reason=review.rejection_reason if mine else None,
        created_at=review.created_at,
        updated_at=review.updated_at,
    )


def _review_query():
    return select(Review).options(
        selectinload(Review.user),
        selectinload(Review.destination),
        selectinload(Review.hotel),
    )


def _published_destination(db: Session, slug: str) -> Destination:
    place = db.scalar(
        select(Destination).where(
            Destination.slug == slug,
            Destination.status == "published",
            Destination.deleted_at.is_(None),
        )
    )
    if place is None:
        raise HTTPException(status_code=404, detail="Destination not found")
    return place


def _published_hotel(db: Session, hotel_id: int) -> Hotel:
    hotel = db.scalar(
        select(Hotel)
        .join(Destination, Hotel.destination_id == Destination.id)
        .options(selectinload(Hotel.destination))
        .where(
            Hotel.id == hotel_id,
            Hotel.status == "published",
            Hotel.deleted_at.is_(None),
            Destination.status == "published",
            Destination.deleted_at.is_(None),
        )
    )
    if hotel is None:
        raise HTTPException(status_code=404, detail="Hotel not found")
    return hotel


def _list_reviews(db: Session, viewer: User | None, **target) -> ReviewListOut:
    column = (
        Review.destination_id if "destination_id" in target else Review.hotel_id
    )
    target_id = next(iter(target.values()))
    approved = db.scalars(
        _review_query()
        .where(column == target_id, Review.status == "approved")
        .order_by(Review.created_at.desc(), Review.id.desc())
        .limit(50)
    ).all()
    mine = None
    if viewer is not None:
        own = db.scalar(
            _review_query().where(column == target_id, Review.user_id == viewer.id)
        )
        if own is not None:
            mine = review_out(own, viewer)
    summary = rating_summary(db, **target)
    return ReviewListOut(
        **summary,
        reviews=[review_out(row, viewer) for row in approved],
        my_review=mine,
    )


def _write_review(
    db: Session, user: User, data: ReviewIn, **target
) -> Review:
    """Naya review, ya purana edit — dono moderation se guzarte hain."""
    column = (
        Review.destination_id if "destination_id" in target else Review.hotel_id
    )
    target_id = next(iter(target.values()))
    review = db.scalar(
        _review_query().where(column == target_id, Review.user_id == user.id)
    )
    if review is None:
        review = Review(user_id=user.id, **target)
        db.add(review)
    review.rating = data.rating
    review.title = data.title
    review.body = data.body
    # Edit ho ya naya, publish moderator ke faisle ke baad hi hoga.
    review.status = "pending"
    review.moderator_id = None
    review.moderated_at = None
    review.rejection_reason = None
    db.commit()
    db.refresh(review)
    return review


# ---------- Public: reviews parhna aur likhna ----------

router = APIRouter(tags=["community"])


@router.get("/destinations/{slug}/reviews", response_model=ReviewListOut)
def destination_reviews(
    slug: str,
    viewer: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    place = _published_destination(db, slug)
    return _list_reviews(db, viewer, destination_id=place.id)


@router.post(
    "/destinations/{slug}/reviews", response_model=ReviewOut, status_code=201
)
def write_destination_review(
    slug: str,
    data: ReviewIn,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    review_limiter.check(f"review:{user.id}:{client_ip(request)}")
    place = _published_destination(db, slug)
    review = _write_review(db, user, data, destination_id=place.id)
    return review_out(review, user)


@router.get("/hotels/{hotel_id}/reviews", response_model=ReviewListOut)
def hotel_reviews(
    hotel_id: int,
    viewer: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    hotel = _published_hotel(db, hotel_id)
    return _list_reviews(db, viewer, hotel_id=hotel.id)


@router.post("/hotels/{hotel_id}/reviews", response_model=ReviewOut, status_code=201)
def write_hotel_review(
    hotel_id: int,
    data: ReviewIn,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    review_limiter.check(f"review:{user.id}:{client_ip(request)}")
    hotel = _published_hotel(db, hotel_id)
    # Apne hi hotel par review nahi — ye farzi rating ka sab se aasan rasta hai.
    if hotel.owner_id is not None and hotel.owner_id == user.id:
        raise HTTPException(
            status_code=403, detail="You cannot review your own hotel"
        )
    review = _write_review(db, user, data, hotel_id=hotel.id)
    return review_out(review, user)


@router.get("/auth/me/reviews", response_model=list[ReviewOut])
def my_reviews(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    rows = db.scalars(
        _review_query()
        .where(Review.user_id == user.id)
        .order_by(Review.created_at.desc(), Review.id.desc())
        .limit(100)
    ).all()
    return [review_out(row, user) for row in rows]


@router.delete("/reviews/{review_id}", status_code=204)
def delete_my_review(
    review_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    review = db.get(Review, review_id)
    if review is None or review.user_id != user.id:
        # Dusre ka review ho to bhi 404 — us ke honay ka pata bhi nahi chalta.
        raise HTTPException(status_code=404, detail="Review not found")
    db.delete(review)
    db.commit()
    return None


# ---------- Favourites (dil wala button, account ke saath) ----------

class FavouriteTargetIn(BaseModel):
    destination_id: int | None = None
    hotel_id: int | None = None

    @model_validator(mode="after")
    def exactly_one(self):
        if (self.destination_id is None) == (self.hotel_id is None):
            raise ValueError("Please choose either a destination or a hotel")
        return self


class FavouriteOut(BaseModel):
    id: int
    destination_id: int | None = None
    destination_name: str | None = None
    destination_slug: str | None = None
    destination_image: str | None = None
    hotel_id: int | None = None
    hotel_name: str | None = None
    hotel_image: str | None = None
    created_at: datetime


class FavouriteStateOut(BaseModel):
    saved: bool
    destination_id: int | None = None
    hotel_id: int | None = None


class FavouriteMergeIn(BaseModel):
    # Guest ke device par save ki hui jagahen login par account mein milti hain.
    destination_ids: list[int] = Field(default_factory=list, max_length=200)
    hotel_ids: list[int] = Field(default_factory=list, max_length=200)


def _favourite_out(fav: Favourite) -> FavouriteOut:
    return FavouriteOut(
        id=fav.id,
        destination_id=fav.destination_id,
        destination_name=fav.destination.name if fav.destination else None,
        destination_slug=fav.destination.slug if fav.destination else None,
        destination_image=fav.destination.image_url if fav.destination else None,
        hotel_id=fav.hotel_id,
        hotel_name=fav.hotel.name if fav.hotel else None,
        hotel_image=(
            (fav.hotel.image_url or (fav.hotel.destination.image_url if fav.hotel.destination else None))
            if fav.hotel
            else None
        ),
        created_at=fav.created_at,
    )


def _check_favourite_target(db: Session, data: FavouriteTargetIn) -> None:
    if data.destination_id is not None:
        place = db.get(Destination, data.destination_id)
        if place is None or place.deleted_at is not None or place.status != "published":
            raise HTTPException(status_code=404, detail="Destination not found")
    else:
        hotel = db.get(Hotel, data.hotel_id)
        if hotel is None or hotel.deleted_at is not None or hotel.status != "published":
            raise HTTPException(status_code=404, detail="Hotel not found")


@router.get("/auth/me/favourites", response_model=list[FavouriteOut])
def my_favourites(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    rows = db.scalars(
        select(Favourite)
        .options(
            selectinload(Favourite.destination),
            selectinload(Favourite.hotel).selectinload(Hotel.destination),
        )
        .where(Favourite.user_id == user.id)
        .order_by(Favourite.created_at.desc(), Favourite.id.desc())
        .limit(200)
    ).all()
    # Draft/delete ho chuki jagah/hotel ka dil list mein nahi aata —
    # us ka page ab khulta hi nahi. Record rehta hai; jagah wapas
    # publish ho to dil bhi wapas nazar aayega.
    visible = []
    for row in rows:
        if row.destination is not None and (
            row.destination.status != "published"
            or row.destination.deleted_at is not None
        ):
            continue
        if row.hotel is not None and (
            row.hotel.status != "published" or row.hotel.deleted_at is not None
        ):
            continue
        visible.append(row)
    return [_favourite_out(row) for row in visible]


@router.post("/auth/me/favourites/toggle", response_model=FavouriteStateOut)
def toggle_favourite(
    data: FavouriteTargetIn,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    favourite_limiter.check(f"favourite:{user.id}:{client_ip(request)}")
    _check_favourite_target(db, data)
    column = (
        Favourite.destination_id
        if data.destination_id is not None
        else Favourite.hotel_id
    )
    target_id = data.destination_id or data.hotel_id
    existing = db.scalar(
        select(Favourite).where(
            Favourite.user_id == user.id, column == target_id
        )
    )
    if existing is not None:
        db.delete(existing)
        db.commit()
        return FavouriteStateOut(
            saved=False,
            destination_id=data.destination_id,
            hotel_id=data.hotel_id,
        )
    db.add(
        Favourite(
            user_id=user.id,
            destination_id=data.destination_id,
            hotel_id=data.hotel_id,
        )
    )
    db.commit()
    return FavouriteStateOut(
        saved=True, destination_id=data.destination_id, hotel_id=data.hotel_id
    )


@router.post("/auth/me/favourites/merge", response_model=list[FavouriteOut])
def merge_favourites(
    data: FavouriteMergeIn,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Login par guest ke dil account mein mil jate hain, kuch khoya nahi."""
    favourite_limiter.check(f"favourite-merge:{user.id}:{client_ip(request)}")
    existing = db.scalars(
        select(Favourite).where(Favourite.user_id == user.id)
    ).all()
    have_destinations = {f.destination_id for f in existing if f.destination_id}
    have_hotels = {f.hotel_id for f in existing if f.hotel_id}
    if data.destination_ids:
        valid = db.scalars(
            select(Destination.id).where(
                Destination.id.in_(data.destination_ids),
                Destination.status == "published",
                Destination.deleted_at.is_(None),
            )
        ).all()
        for destination_id in valid:
            if destination_id not in have_destinations:
                db.add(Favourite(user_id=user.id, destination_id=destination_id))
    if data.hotel_ids:
        valid = db.scalars(
            select(Hotel.id).where(
                Hotel.id.in_(data.hotel_ids),
                Hotel.status == "published",
                Hotel.deleted_at.is_(None),
            )
        ).all()
        for hotel_id in valid:
            if hotel_id not in have_hotels:
                db.add(Favourite(user_id=user.id, hotel_id=hotel_id))
    db.commit()
    return my_favourites(user, db)


# ---------- Notifications (app ke andar ki khabrein) ----------

class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    type: str
    title: str
    body: str
    link: str | None = None
    is_read: bool
    created_at: datetime


class NotificationListOut(BaseModel):
    unread_count: int
    notifications: list[NotificationOut]


@router.get("/auth/me/notifications", response_model=NotificationListOut)
def my_notifications(
    unread_only: bool = False,
    limit: int = Query(default=30, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    unread = db.scalar(
        select(func.count())
        .select_from(Notification)
        .where(Notification.user_id == user.id, Notification.is_read.is_(False))
    )
    query = select(Notification).where(Notification.user_id == user.id)
    if unread_only:
        query = query.where(Notification.is_read.is_(False))
    rows = db.scalars(
        query.order_by(Notification.created_at.desc(), Notification.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return NotificationListOut(
        unread_count=int(unread or 0),
        notifications=[NotificationOut.model_validate(row) for row in rows],
    )


class UnreadCountOut(BaseModel):
    unread_count: int


class ReadAllOut(BaseModel):
    marked_read: int
    unread_count: int


@router.get("/auth/me/notifications/unread-count", response_model=UnreadCountOut)
def unread_count(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    count = db.scalar(
        select(func.count())
        .select_from(Notification)
        .where(Notification.user_id == user.id, Notification.is_read.is_(False))
    )
    return {"unread_count": int(count or 0)}


@router.patch(
    "/auth/me/notifications/{notification_id}/read",
    response_model=NotificationOut,
)
def mark_notification_read(
    notification_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    note = db.scalar(
        select(Notification).where(
            Notification.id == notification_id,
            Notification.user_id == user.id,
        )
    )
    if note is None:
        raise HTTPException(status_code=404, detail="Notification not found")
    note.is_read = True
    db.commit()
    db.refresh(note)
    return NotificationOut.model_validate(note)


@router.post("/auth/me/notifications/read-all", response_model=ReadAllOut)
def mark_all_notifications_read(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    result = db.execute(
        update(Notification)
        .where(
            Notification.user_id == user.id, Notification.is_read.is_(False)
        )
        .values(is_read=True)
    )
    db.commit()
    return {"marked_read": result.rowcount or 0, "unread_count": 0}


# ---------- Interactive map ki layers ----------

class MapDestination(BaseModel):
    id: int
    name: str
    slug: str
    category: str
    latitude: float
    longitude: float
    image_url: str | None = None
    rating_average: float | None = None
    rating_count: int = 0


class MapHotel(BaseModel):
    id: int
    name: str
    destination_id: int
    destination_name: str | None = None
    destination_slug: str | None = None
    latitude: float
    longitude: float
    # Hotel ki apni jagah maloom na ho to pin destination par lagta hai
    # aur ye saaf bataya jata hai ke jagah takreeban hai.
    approximate: bool
    price_min: int
    price_max: int
    rating_average: float | None = None
    rating_count: int = 0


class MapSegment(BaseModel):
    id: int
    route_name: str
    from_place: str
    to_place: str
    from_latitude: float | None = None
    from_longitude: float | None = None
    to_latitude: float | None = None
    to_longitude: float | None = None
    current_status: str
    stale: bool
    vehicle_suitability: str


class MapEmergency(BaseModel):
    id: int
    category: str
    name: str
    phone: str
    latitude: float | None = None
    longitude: float | None = None
    approximate: bool = False
    scope_label: str


class MapLayersOut(BaseModel):
    destinations: list[MapDestination]
    hotels: list[MapHotel]
    road_segments: list[MapSegment]
    emergency: list[MapEmergency]


@router.get(
    "/map/layers",
    response_model=MapLayersOut,
    summary="Map layers: destinations, hotels, road segments, emergency",
    description=(
        "Public read, one lightweight payload for the Leaflet map. Only "
        "published records appear. Road segment status follows the same "
        "verified-only rule as GET /routes ('unknown' without a fresh "
        "approved report). approximate=true means a hotel/emergency pin "
        "uses its destination's coordinates because its own are unknown. "
        "Example values are illustrative."
    ),
    responses={200: {"description": "Map layers", "content": {"application/json": {"example":
        {"destinations": [{"id": 3, "name": "Naran", "slug": "naran", "category": "town",
                           "latitude": 34.9042, "longitude": 73.6503,
                           "rating_average": None, "rating_count": 0}],
         "hotels": [], "road_segments": [], "emergency": []}
    }}}},
)
def map_layers(response: Response, db: Session = Depends(get_db)):
    """Map ke liye saari layers ek halke jawab mein.

    Road status sirf verified reports se aata hai (segment_statuses) —
    map par bhi wahi usool hai jo road page par hai: taaza verified
    khabar na ho to "unknown", andaza nahi.
    """
    # Map ka data har minute nahi badalta; chhota cache server ka bojh
    # kam karta hai aur road status phir bhi taaza rehta hai.
    response.headers["Cache-Control"] = "public, max-age=60"

    places = db.scalars(
        select(Destination)
        .where(
            Destination.status == "published",
            Destination.deleted_at.is_(None),
        )
        .order_by(Destination.name)
    ).all()
    attach_destination_ratings(db, list(places))

    hotels = db.scalars(
        select(Hotel)
        .join(Destination, Hotel.destination_id == Destination.id)
        .options(selectinload(Hotel.destination))
        .where(
            Hotel.status == "published",
            Hotel.deleted_at.is_(None),
            Destination.status == "published",
            Destination.deleted_at.is_(None),
        )
        .order_by(Hotel.name)
    ).all()
    attach_hotel_ratings(db, list(hotels))

    segments = db.scalars(
        select(RoadSegment)
        .join(Route, RoadSegment.route_id == Route.id)
        .options(
            selectinload(RoadSegment.route),
            selectinload(RoadSegment.from_destination),
            selectinload(RoadSegment.to_destination),
        )
        .where(Route.is_published.is_(True))
        .order_by(Route.sort_order, RoadSegment.sort_order)
    ).all()
    statuses = segment_statuses(db, [segment.id for segment in segments])

    contacts = db.scalars(
        select(EmergencyContact)
        .options(
            selectinload(EmergencyContact.destination),
            selectinload(EmergencyContact.district),
        )
        .where(
            EmergencyContact.status == "published",
            EmergencyContact.deleted_at.is_(None),
            # Draft/delete shuda jagah ka contact map par nahi aata.
            (EmergencyContact.destination_id.is_(None))
            | (
                EmergencyContact.destination_id.in_(
                    select(Destination.id).where(
                        Destination.status == "published",
                        Destination.deleted_at.is_(None),
                    )
                )
            ),
        )
        .order_by(EmergencyContact.sort_order, EmergencyContact.name)
    ).all()

    return MapLayersOut(
        destinations=[
            MapDestination(
                id=place.id,
                name=place.name,
                slug=place.slug,
                category=place.category,
                latitude=place.latitude,
                longitude=place.longitude,
                image_url=place.image_url,
                rating_average=place.rating_average,
                rating_count=place.rating_count,
            )
            for place in places
        ],
        hotels=[
            MapHotel(
                id=hotel.id,
                name=hotel.name,
                destination_id=hotel.destination_id,
                destination_name=hotel.destination.name if hotel.destination else None,
                destination_slug=hotel.destination.slug if hotel.destination else None,
                latitude=(
                    hotel.latitude
                    if hotel.latitude is not None
                    else hotel.destination.latitude
                ),
                longitude=(
                    hotel.longitude
                    if hotel.longitude is not None
                    else hotel.destination.longitude
                ),
                approximate=hotel.latitude is None or hotel.longitude is None,
                price_min=hotel.price_min,
                price_max=hotel.price_max,
                rating_average=hotel.rating_average,
                rating_count=hotel.rating_count,
            )
            for hotel in hotels
            if hotel.destination is not None
        ],
        road_segments=[
            MapSegment(
                id=segment.id,
                route_name=segment.route.name if segment.route else "",
                from_place=segment.from_place,
                to_place=segment.to_place,
                # Draft/delete shuda jagah ke coordinates map par nahi jate.
                from_latitude=(
                    segment.from_destination.latitude
                    if segment.from_destination
                    and segment.from_destination.status == "published"
                    and segment.from_destination.deleted_at is None
                    else None
                ),
                from_longitude=(
                    segment.from_destination.longitude
                    if segment.from_destination
                    and segment.from_destination.status == "published"
                    and segment.from_destination.deleted_at is None
                    else None
                ),
                to_latitude=(
                    segment.to_destination.latitude
                    if segment.to_destination
                    and segment.to_destination.status == "published"
                    and segment.to_destination.deleted_at is None
                    else None
                ),
                to_longitude=(
                    segment.to_destination.longitude
                    if segment.to_destination
                    and segment.to_destination.status == "published"
                    and segment.to_destination.deleted_at is None
                    else None
                ),
                current_status=statuses[segment.id]["current_status"],
                stale=statuses[segment.id]["stale"],
                vehicle_suitability=segment.vehicle_suitability,
            )
            for segment in segments
        ],
        emergency=[
            MapEmergency(
                id=contact.id,
                category=contact.category,
                name=contact.name,
                phone=contact.phone,
                latitude=(
                    contact.latitude
                    if contact.latitude is not None
                    else (
                        contact.destination.latitude if contact.destination else None
                    )
                ),
                longitude=(
                    contact.longitude
                    if contact.longitude is not None
                    else (
                        contact.destination.longitude if contact.destination else None
                    )
                ),
                approximate=(
                    contact.latitude is None and contact.destination is not None
                ),
                scope_label=(
                    contact.destination.name
                    if contact.destination
                    else (
                        f"District {contact.district.name}"
                        if contact.district
                        else "All of Hazara"
                    )
                ),
            )
            for contact in contacts
        ],
    )


# ---------- Admin: review moderation aur audit log ----------

admin_router = APIRouter(prefix="/admin", tags=["admin-community"])


@admin_router.get("/reviews", response_model=list[ReviewOut])
def admin_list_reviews(
    status: Literal["pending", "approved", "rejected"] | None = "pending",
    staff: User = Depends(moderator_plus),
    db: Session = Depends(get_db),
):
    query = _review_query()
    if status:
        query = query.where(Review.status == status)
    rows = db.scalars(
        query.order_by(Review.created_at.asc(), Review.id.asc()).limit(200)
    ).all()
    result = []
    for row in rows:
        out = review_out(row, staff)
        out.rejection_reason = row.rejection_reason
        result.append(out)
    return result


class ReviewDecisionIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    status: Literal["approved", "rejected"]
    reason: str | None = Field(default=None, max_length=300)


@admin_router.patch("/reviews/{review_id}", response_model=ReviewOut)
def admin_decide_review(
    review_id: int,
    data: ReviewDecisionIn,
    staff: User = Depends(moderator_plus),
    db: Session = Depends(get_db),
):
    review = db.scalar(_review_query().where(Review.id == review_id))
    if review is None:
        raise HTTPException(status_code=404, detail="Review not found")
    if data.status == "rejected" and not data.reason:
        raise HTTPException(
            status_code=422, detail="A reason is required when rejecting a review"
        )
    if review.status == data.status:
        # Wahi faisla dobara: author ko dusri khabar aur audit mein
        # dusri entry nahi jani chahiye.
        raise HTTPException(
            status_code=409, detail="This review is already in that state"
        )
    review.status = data.status
    review.moderator_id = staff.id
    review.moderated_at = datetime.now(timezone.utc)
    review.rejection_reason = data.reason if data.status == "rejected" else None
    target_name = (
        review.destination.name
        if review.destination
        else (review.hotel.name if review.hotel else "")
    )
    write_audit(
        db, staff, f"review.{data.status}", "review", review.id,
        f"{target_name} rating={review.rating} by user={review.user_id}",
    )
    if data.status == "approved":
        notify(
            db, review.user_id, "review_moderated",
            "Your review has been published",
            f"Your review of {target_name} is now visible to everyone. Thank you!",
            f"/destinations/{review.destination.slug}"
            if review.destination
            else f"/hotels/{review.hotel_id}",
        )
    else:
        notify(
            db, review.user_id, "review_moderated",
            "Your review could not be published",
            f"Review of {target_name}: {data.reason} — you can fix it and submit it again.",
            "/account",
        )
    db.commit()
    db.refresh(review)
    out = review_out(review, staff)
    out.rejection_reason = review.rejection_reason
    return out


class AuditLogOut(BaseModel):
    id: int
    actor_id: int | None = None
    actor_name: str | None = None
    actor_email: str | None = None
    action: str
    entity_type: str
    entity_id: int | None = None
    details: str | None = None
    created_at: datetime


class AuditLogListOut(BaseModel):
    total: int
    page: int
    page_size: int
    items: list[AuditLogOut]


@admin_router.get("/audit-logs", response_model=AuditLogListOut)
def admin_audit_logs(
    action: str | None = None,
    actor_id: int | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=30, ge=1, le=100),
    staff: User = Depends(super_admin_only),
    db: Session = Depends(get_db),
):
    """Har hassas admin kaam ka record — sirf super admin ke liye."""
    query = select(AuditLog, User.name, User.email).outerjoin(
        User, AuditLog.actor_id == User.id
    )
    count_query = select(func.count()).select_from(AuditLog)
    if action:
        query = query.where(AuditLog.action == action)
        count_query = count_query.where(AuditLog.action == action)
    if actor_id is not None:
        query = query.where(AuditLog.actor_id == actor_id)
        count_query = count_query.where(AuditLog.actor_id == actor_id)
    total = int(db.scalar(count_query) or 0)
    rows = db.execute(
        query.order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        .limit(page_size)
        .offset((page - 1) * page_size)
    ).all()
    return AuditLogListOut(
        total=total,
        page=page,
        page_size=page_size,
        items=[
            AuditLogOut(
                id=log.id,
                actor_id=log.actor_id,
                actor_name=name,
                actor_email=email,
                action=log.action,
                entity_type=log.entity_type,
                entity_id=log.entity_id,
                details=log.details,
                created_at=log.created_at,
            )
            for log, name, email in rows
        ],
    )
