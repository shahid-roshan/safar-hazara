"""Hotels, rooms aur booking requests (Module 4).

Module 4 ka pehla hissa: hotel directory, kamray,
indicative qeematein, verified badge aur "Request Booking". Payment
Phase 3 mein aayegi; abhi request hotel ke paas jati hai aur hotel
confirm ya reject karta hai. Request ka matlab pakki booking nahi hai —
yehi baat API aur website dono saaf alfaaz mein batate hain.

Teen hisse hain:
- Public: hotels ki list/detail aur booking request bhejna (guest bhi).
- Hotel owner: sirf apne hotels, un ke kamray aur un ki requests.
  Har endpoint par ownership check hota hai; dusre owner ka hotel
  owner ko nazar hi nahi aata (404), taake andaza bhi na lage.
- Admin: saare hotels, verification, owner assign karna, saari requests.
"""

import re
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
from notify import notify_requester
from ratings import attach_hotel_ratings
from validation import check_image_url, like_pattern, pk_today
from models import (
    MANAGER_ROLES,
    BookingRequest,
    Destination,
    District,
    Hotel,
    HotelRoom,
    Role,
    User,
)

HotelType = Literal["hotel", "resort", "guest_house", "hut", "motel", "rest_house", "camp"]
VerificationStatus = Literal["unverified", "pending", "verified"]
PublishStatus = Literal["published", "draft"]
BookingStatus = Literal["pending", "confirmed", "rejected", "cancelled"]

# Booking request spam rokne ke liye hadh (road report wali soch).
booking_limiter = RateLimiter(max_attempts=20, window_seconds=60 * 60)

TIME_PATTERN = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")

# Purani 14 curated listings: ye asal, mashhoor hotels hain jo haath se
# jode gaye the, is liye in ki listing verified maani jati hai.
# Nayi listings hamesha unverified se
# shuru hoti hain aur admin ki verification ke baad badge milta hai.
CURATED_HOTELS = {
    "Millennium Inn Naran": "hotel",
    "Hotel Demanchi Naran": "hotel",
    "Rose Valley Hotel Naran": "hotel",
    "Heritage Huts Naran": "hut",
    "Pine Park Shogran": "hotel",
    "Arcadian Sprucewoods Shogran": "resort",
    "Hotel Elites Nathia Gali": "hotel",
    "Amore Hotel Nathia Gali": "hotel",
    "Arcadian Riverside Khanian": "resort",
    "Hotel Lalazar Kaghan": "hotel",
    "PTDC Motel Ayubia": "motel",
    "Pines Hotel Ayubia": "hotel",
    "Thandiani Rest House": "rest_house",
    "Hotel Hill View Thandiani": "hotel",
}


def ensure_hotels(db: Session) -> None:
    """Purani listings ko Module 4 ki shakal deta hai. Safe aur idempotent.

    - Curated hotels ko un ki asal type aur verified listing milti hai,
      lekin sirf jab woh abhi tak kisi owner se jude nahi aur unverified
      hain — admin ya owner ki tabdeeli kabhi nahi badli jati.
    - Har curated hotel ke liye ek indicative "Standard Room" maujooda
      price range se banta hai (normal = price_min, peak = price_max),
      taake booking request ka andaza lag sake. Asal kamray owner/admin
      bharega; ye sirf shuruaat hai aur indicative likha hai.
    """
    hotels = db.scalars(
        select(Hotel).where(Hotel.name.in_(CURATED_HOTELS), Hotel.deleted_at.is_(None))
    ).all()
    changed = False
    for hotel in hotels:
        if hotel.owner_id is None and hotel.verification_status == "unverified":
            hotel.hotel_type = CURATED_HOTELS[hotel.name]
            hotel.verification_status = "verified"
            changed = True
        has_room = db.scalar(
            select(func.count())
            .select_from(HotelRoom)
            .where(HotelRoom.hotel_id == hotel.id, HotelRoom.deleted_at.is_(None))
        )
        if not has_room:
            db.add(
                HotelRoom(
                    hotel_id=hotel.id,
                    name="Standard Room",
                    capacity_adults=2,
                    capacity_children=1,
                    price_normal=hotel.price_min,
                    price_peak=hotel.price_max,
                    amenities=hotel.services,
                    is_indicative=True,
                    sort_order=0,
                )
            )
            changed = True
    if changed:
        db.commit()


# ---------- Schemas ----------

class PlaceRef(BaseModel):
    id: int
    name: str
    slug: str


class RoomOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    hotel_id: int
    name: str
    capacity_adults: int
    capacity_children: int
    beds: str | None = None
    price_normal: int
    price_weekend: int | None = None
    price_peak: int | None = None
    amenities: str | None = None
    total_units: int | None = None
    is_indicative: bool = True
    status: str = "published"
    sort_order: int = 0


class HotelOut(BaseModel):
    """Hotel ki public shakal. Purane fields bilkul waisay hi hain taake
    purana frontend toote nahi; naye fields un ke saath jud gaye hain."""

    id: int
    destination_id: int
    name: str
    description: str | None = None
    price_min: int
    price_max: int
    services: str | None = None
    phone: str | None = None
    image_url: str | None = None
    hotel_type: str = "hotel"
    verification_status: str = "unverified"
    is_verified: bool = False
    star_category: int | None = None
    address: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    whatsapp: str | None = None
    check_in_time: str | None = None
    check_out_time: str | None = None
    family_policy: str | None = Field(default=None, max_length=2000)
    cancellation_policy: str | None = Field(default=None, max_length=2000)
    status: str = "published"
    destination: PlaceRef | None = None
    district: PlaceRef | None = None
    # Asal review rating (Module 8); review na ho to None.
    rating_average: float | None = None
    rating_count: int = 0


class HotelDetailOut(HotelOut):
    rooms: list[RoomOut] = []
    # Tasveer hotel ki apni na ho to jagah ki tasveer istemal hoti hai;
    # frontend ye bata sakta hai ke tasveer jagah ki hai, hotel ki nahi.
    image_is_destination: bool = False


def hotel_out(hotel: Hotel) -> HotelOut:
    destination = hotel.destination
    district = destination.district if destination else None
    return HotelOut(
        id=hotel.id,
        destination_id=hotel.destination_id,
        name=hotel.name,
        description=hotel.description,
        price_min=hotel.price_min,
        price_max=hotel.price_max,
        services=hotel.services,
        phone=hotel.phone,
        image_url=hotel.image_url,
        hotel_type=hotel.hotel_type,
        verification_status=hotel.verification_status,
        is_verified=hotel.verification_status == "verified",
        star_category=hotel.star_category,
        address=hotel.address,
        latitude=hotel.latitude,
        longitude=hotel.longitude,
        whatsapp=hotel.whatsapp,
        check_in_time=hotel.check_in_time,
        check_out_time=hotel.check_out_time,
        family_policy=hotel.family_policy,
        cancellation_policy=hotel.cancellation_policy,
        status=hotel.status,
        destination=(
            PlaceRef(id=destination.id, name=destination.name, slug=destination.slug)
            if destination
            else None
        ),
        district=(
            PlaceRef(id=district.id, name=district.name, slug=district.slug)
            if district
            else None
        ),
        rating_average=getattr(hotel, "rating_average", None),
        rating_count=getattr(hotel, "rating_count", 0) or 0,
    )


def hotel_detail_out(hotel: Hotel) -> HotelDetailOut:
    base = hotel_out(hotel)
    rooms = [
        RoomOut.model_validate(room)
        for room in hotel.rooms
        if room.deleted_at is None and room.status == "published"
    ]
    image_url = hotel.image_url
    image_is_destination = False
    if not image_url and hotel.destination and hotel.destination.image_url:
        image_url = hotel.destination.image_url
        image_is_destination = True
    return HotelDetailOut(
        **{**base.model_dump(), "image_url": image_url},
        rooms=rooms,
        image_is_destination=image_is_destination,
    )


class HotelIn(BaseModel):
    """Hotel banane/badlane ka data (admin aur owner dono ke liye).

    Owner ke liye verification_status, status aur owner_id nazar-andaz
    hote hain — woh khud ko verified ya published nahi kar sakta.
    """

    model_config = ConfigDict(str_strip_whitespace=True)

    destination_id: int
    name: str = Field(min_length=2, max_length=150)
    description: str | None = Field(default=None, max_length=5000)
    price_min: int = Field(ge=0, le=10_000_000)
    price_max: int = Field(ge=0, le=10_000_000)
    services: str | None = Field(default=None, max_length=2000)
    phone: str | None = Field(default=None, max_length=30)
    image_url: str | None = Field(default=None, max_length=500)
    hotel_type: HotelType = "hotel"
    star_category: int | None = Field(default=None, ge=1, le=5)
    address: str | None = Field(default=None, max_length=300)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    whatsapp: str | None = Field(default=None, max_length=30)
    check_in_time: str | None = Field(default=None, max_length=10)
    check_out_time: str | None = Field(default=None, max_length=10)
    family_policy: str | None = None
    cancellation_policy: str | None = None
    # Sirf admin ke liye; owner bheje to bhi asar nahi hota.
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

    @model_validator(mode="after")
    def check_prices_and_times(self):
        if self.price_max < self.price_min:
            raise ValueError("The maximum price cannot be lower than the minimum price")
        for value in (self.check_in_time, self.check_out_time):
            if value and not TIME_PATTERN.match(value):
                raise ValueError("Please enter the time in 24-hour format, for example 14:00")
        return self


class RoomIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=2, max_length=120)
    capacity_adults: int = Field(default=2, ge=1, le=20)
    capacity_children: int = Field(default=0, ge=0, le=20)
    beds: str | None = Field(default=None, max_length=120)
    price_normal: int = Field(ge=0, le=10_000_000)
    price_weekend: int | None = Field(default=None, ge=0, le=10_000_000)
    price_peak: int | None = Field(default=None, ge=0, le=10_000_000)
    amenities: str | None = Field(default=None, max_length=2000)
    total_units: int | None = Field(default=None, ge=1, le=1000)
    status: PublishStatus = "published"
    sort_order: int = Field(default=0, ge=-1000, le=1000)


class BookingIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    room_id: int | None = None
    guest_name: str = Field(min_length=2, max_length=100)
    guest_phone: str = Field(min_length=7, max_length=30)
    guest_email: str | None = Field(default=None, max_length=100)
    check_in: date
    check_out: date
    guests: int = Field(default=2, ge=1, le=50)
    rooms_requested: int = Field(default=1, ge=1, le=20)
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
    def check_dates(self):
        today = pk_today()
        if self.check_in < today:
            raise ValueError("The check-in date cannot be in the past")
        if self.check_out <= self.check_in:
            raise ValueError("Check-out must be after check-in")
        if (self.check_out - self.check_in).days > 60:
            raise ValueError("A single request can cover at most 60 nights")
        if self.check_in > today + timedelta(days=365):
            raise ValueError("Check-in cannot be more than one year ahead")
        return self


class BookingOut(BaseModel):
    id: int
    hotel_id: int
    hotel_name: str
    destination_name: str | None = None
    room_id: int | None = None
    room_name: str | None = None
    guest_name: str
    guest_phone: str
    guest_email: str | None = None
    check_in: date
    check_out: date
    nights: int
    guests: int
    rooms_requested: int
    message: str | None = None
    status: str
    price_per_night: int | None = None
    estimated_total: int | None = None
    decision_note: str | None = None
    handled_at: datetime | None = None
    created_at: datetime
    # Mehman kamray ki gunjaish se zyada hon to ye note aata hai; request
    # rukti nahi, hotel extra bed/room khud confirm karta hai.
    capacity_note: str | None = None


def booking_out(booking: BookingRequest) -> BookingOut:
    nights = (booking.check_out - booking.check_in).days
    capacity_note = None
    if booking.room is not None:
        capacity = (
            booking.room.capacity_adults + booking.room.capacity_children
        ) * booking.rooms_requested
        if booking.guests > capacity:
            capacity_note = (
                "The number of guests is above the room's usual capacity — "
                "the hotel will confirm an extra bed or an extra room."
            )
    return BookingOut(
        id=booking.id,
        hotel_id=booking.hotel_id,
        hotel_name=booking.hotel.name if booking.hotel else "",
        destination_name=(
            booking.hotel.destination.name
            if booking.hotel and booking.hotel.destination
            else None
        ),
        room_id=booking.room_id,
        room_name=booking.room.name if booking.room else None,
        guest_name=booking.guest_name,
        guest_phone=booking.guest_phone,
        guest_email=booking.guest_email,
        check_in=booking.check_in,
        check_out=booking.check_out,
        nights=nights,
        guests=booking.guests,
        rooms_requested=booking.rooms_requested,
        message=booking.message,
        status=booking.status,
        price_per_night=booking.price_per_night,
        estimated_total=booking.estimated_total,
        decision_note=booking.decision_note,
        handled_at=booking.handled_at,
        created_at=booking.created_at,
        capacity_note=capacity_note,
    )


class DecisionIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    status: Literal["confirmed", "rejected", "cancelled"]
    note: str | None = Field(default=None, max_length=300)


# Faisle ki ijazat wali tabdeeliyan. Rejected/cancelled aakhri halat hai;
# confirmed sirf cancel ho sakti hai, wapas pending nahi.
ALLOWED_TRANSITIONS = {
    "pending": {"confirmed", "rejected", "cancelled"},
    "confirmed": {"cancelled"},
    "rejected": set(),
    "cancelled": set(),
}


def apply_decision(
    db: Session, booking: BookingRequest, actor: User, data: DecisionIn
) -> BookingRequest:
    if data.status not in ALLOWED_TRANSITIONS.get(booking.status, set()):
        raise HTTPException(
            status_code=400,
            detail=f"A {booking.status} request cannot be changed to {data.status}",
        )
    old_status = booking.status
    booking.status = data.status
    booking.handled_by = actor.id
    booking.handled_at = datetime.now(timezone.utc)
    booking.decision_note = data.note
    write_audit(
        db,
        actor,
        f"booking.{data.status}",
        "booking_request",
        booking.id,
        f"{booking.hotel.name if booking.hotel else booking.hotel_id}: "
        f"{old_status} -> {data.status} ({booking.guest_name})",
    )
    # Faisla request wale ko app ke andar bata dete hain (Module 8).
    # Khud cancel kiya ho to apne aap ko khabar nahi bhejte.
    if actor.id != booking.user_id:
        hotel_name = booking.hotel.name if booking.hotel else "Hotel"
        titles = {
            "confirmed": "Booking request confirmed",
            "rejected": "Booking request could not be confirmed",
            "cancelled": "Booking request cancelled",
        }
        body = (
            f"{hotel_name}: your request for {booking.check_in} to "
            f"{booking.check_out} is {data.status}."
        )
        if data.note:
            body += f" Hotel's note: {data.note}"
        notify_requester(
            db, booking.user_id, booking.guest_email,
            "booking_decided", titles[data.status], body, "/account",
        )
    db.commit()
    db.refresh(booking)
    return booking


# ---------- Public: directory aur booking request ----------

router = APIRouter(tags=["hotels"])


def _published_hotels_query():
    # Hotel tabhi public hai jab us ki jagah bhi published ho — draft
    # ya delete shuda jagah ka hotel public list mein nahi aata.
    return (
        select(Hotel)
        .join(Destination, Hotel.destination_id == Destination.id)
        .where(
            Hotel.status == "published",
            Hotel.deleted_at.is_(None),
            Destination.status == "published",
            Destination.deleted_at.is_(None),
        )
        .options(
            selectinload(Hotel.destination).selectinload(Destination.district),
        )
    )


@router.get(
    "/hotels",
    response_model=list[HotelOut],
    summary="List published hotels",
    description=(
        "Public read. Only published hotels at published destinations are "
        "returned. price_min/price_max are indicative ranges, not a "
        "confirmed quote or availability; the hotel confirms the final "
        "price. is_verified reflects the platform verification badge, "
        "separate from being published. Supports destination/district/"
        "type/verified/max_price/search filters, sorting and pagination; "
        "total count is in X-Total-Count. Example values are illustrative."
    ),
    responses={200: {"description": "Published hotels", "content": {"application/json": {"example": [
        {"id": 7, "destination_id": 3, "name": "Example Hotel", "price_min": 6000,
         "price_max": 9000, "hotel_type": "hotel", "verification_status": "unverified",
         "is_verified": False, "status": "published", "rating_average": None, "rating_count": 0}
    ]}}}},
)
def list_hotels(
    response: Response,
    destination_id: int | None = None,
    destination: str | None = None,
    district: str | None = None,
    hotel_type: HotelType | None = None,
    verified: bool | None = None,
    max_price: int | None = Query(default=None, ge=0),
    search: str | None = Query(default=None, max_length=100),
    sort: Literal["recommended", "price_low", "price_high", "name"] = "recommended",
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    """Published hotels, filter aur pagination ke saath.

    Jawab hamesha list hai (purana frontend bhi yehi samajhta hai); kul
    ginti X-Total-Count header mein milti hai.
    """
    conditions = []
    if destination_id is not None:
        conditions.append(Hotel.destination_id == destination_id)
    if destination:
        conditions.append(
            Hotel.destination_id.in_(
                select(Destination.id).where(Destination.slug == destination)
            )
        )
    if district:
        conditions.append(
            Hotel.destination_id.in_(
                select(Destination.id)
                .join(District, Destination.district_id == District.id)
                .where(District.slug == district)
            )
        )
    if hotel_type:
        conditions.append(Hotel.hotel_type == hotel_type)
    if verified is not None:
        conditions.append(
            Hotel.verification_status == "verified"
            if verified
            else Hotel.verification_status != "verified"
        )
    if max_price is not None:
        conditions.append(Hotel.price_min <= max_price)
    if search:
        pattern = like_pattern(search)
        conditions.append(
            or_(
                func.lower(Hotel.name).like(pattern, escape="\\"),
                func.lower(func.coalesce(Hotel.description, "")).like(
                    pattern, escape="\\"
                ),
                func.lower(func.coalesce(Hotel.services, "")).like(
                    pattern, escape="\\"
                ),
            )
        )

    query = _published_hotels_query()
    count_query = (
        select(func.count())
        .select_from(Hotel)
        .join(Destination, Hotel.destination_id == Destination.id)
        .where(
            Hotel.status == "published",
            Hotel.deleted_at.is_(None),
            Destination.status == "published",
            Destination.deleted_at.is_(None),
        )
    )
    for condition in conditions:
        query = query.where(condition)
        count_query = count_query.where(condition)

    if sort == "price_low":
        query = query.order_by(Hotel.price_min, Hotel.name)
    elif sort == "price_high":
        query = query.order_by(Hotel.price_min.desc(), Hotel.name)
    elif sort == "name":
        query = query.order_by(Hotel.name)
    else:
        # Recommended: verified listing pehle, phir naam ki tartib.
        query = query.order_by(
            (Hotel.verification_status == "verified").desc(), Hotel.name
        )

    response.headers["X-Total-Count"] = str(db.scalar(count_query) or 0)
    hotels = db.scalars(query.limit(limit).offset(offset)).all()
    attach_hotel_ratings(db, list(hotels))
    return [hotel_out(hotel) for hotel in hotels]


def find_published_hotel(hotel_id: int, db: Session) -> Hotel:
    hotel = db.scalar(
        _published_hotels_query()
        .where(Hotel.id == hotel_id)
        .options(selectinload(Hotel.rooms))
    )
    if hotel is None:
        raise HTTPException(status_code=404, detail="Hotel not found")
    return hotel


@router.get(
    "/hotels/{hotel_id}",
    response_model=HotelDetailOut,
    summary="Get one published hotel with its published rooms",
    description=(
        "Public read. Room prices are indicative (is_indicative) and do "
        "not promise availability; booking is a request the hotel "
        "confirms, with payment at the hotel. Draft/deleted hotels, and "
        "hotels at draft destinations, return 404. image_is_destination "
        "is true when the photo is the destination's, not the hotel's. "
        "Example values are illustrative."
    ),
    responses={200: {"description": "Hotel detail", "content": {"application/json": {"example":
        {"id": 7, "destination_id": 3, "name": "Example Hotel", "price_min": 6000,
         "price_max": 9000, "status": "published", "rating_average": None, "rating_count": 0,
         "rooms": [{"id": 11, "hotel_id": 7, "name": "Double room", "capacity_adults": 2,
                    "capacity_children": 1, "price_normal": 7000, "is_indicative": True,
                    "status": "published", "sort_order": 0}],
         "image_is_destination": False}
    }}}, 404: {"description": "Hotel not found", "content": {"application/json": {"example": {"detail": "Hotel not found"}}}}},
)
def get_hotel(hotel_id: int, db: Session = Depends(get_db)):
    hotel = find_published_hotel(hotel_id, db)
    attach_hotel_ratings(db, [hotel])
    return hotel_detail_out(hotel)


@router.post(
    "/hotels/{hotel_id}/booking-requests", response_model=BookingOut, status_code=201
)
def create_booking_request(
    hotel_id: int,
    data: BookingIn,
    request: Request,
    user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    """Booking request bhejna. Guest bhi bhej sakta hai.

    Ye pakki booking nahi hai: hotel availability aur pakki qeemat
    confirm karega, payment abhi platform par nahi hoti.
    """
    booking_limiter.check(f"booking:{client_ip(request)}")
    hotel = find_published_hotel(hotel_id, db)

    room = None
    if data.room_id is not None:
        room = db.scalar(
            select(HotelRoom).where(
                HotelRoom.id == data.room_id,
                HotelRoom.hotel_id == hotel.id,
                HotelRoom.status == "published",
                HotelRoom.deleted_at.is_(None),
            )
        )
        if room is None:
            raise HTTPException(status_code=404, detail="This room does not belong to this hotel")

    nights = (data.check_out - data.check_in).days
    price_per_night = room.price_normal if room else hotel.price_min
    booking = BookingRequest(
        hotel_id=hotel.id,
        room_id=room.id if room else None,
        user_id=user.id if user else None,
        guest_name=data.guest_name,
        guest_phone=data.guest_phone,
        guest_email=data.guest_email or (user.email if user else None),
        check_in=data.check_in,
        check_out=data.check_out,
        guests=data.guests,
        rooms_requested=data.rooms_requested,
        message=data.message,
        status="pending",
        price_per_night=price_per_night,
        estimated_total=price_per_night * nights * data.rooms_requested,
    )
    db.add(booking)
    db.commit()
    db.refresh(booking)
    return booking_out(booking)


@router.get("/auth/me/booking-requests", response_model=list[BookingOut])
def my_booking_requests(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    """Login wala tourist apni booking requests aur un ki halat dekhta hai."""
    bookings = db.scalars(
        select(BookingRequest)
        .where(BookingRequest.user_id == user.id)
        .options(
            selectinload(BookingRequest.hotel).selectinload(Hotel.destination),
            selectinload(BookingRequest.room),
        )
        .order_by(BookingRequest.created_at.desc(), BookingRequest.id.desc())
        .limit(100)
    ).all()
    return [booking_out(booking) for booking in bookings]


@router.patch("/auth/me/booking-requests/{booking_id}", response_model=BookingOut)
def cancel_my_booking_request(
    booking_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Tourist apni pending ya confirmed request cancel kar sakta hai."""
    booking = db.scalar(
        select(BookingRequest)
        .where(BookingRequest.id == booking_id, BookingRequest.user_id == user.id)
        .options(
            selectinload(BookingRequest.hotel).selectinload(Hotel.destination),
            selectinload(BookingRequest.room),
        )
    )
    if booking is None:
        raise HTTPException(status_code=404, detail="Booking request not found")
    return booking_out(
        apply_decision(db, booking, user, DecisionIn(status="cancelled"))
    )


# ---------- Hotel owner: sirf apne hotels ----------

owner_router = APIRouter(prefix="/owner", tags=["hotel-owner"])
owner_only = require_roles(Role.HOTEL_OWNER)


def find_own_hotel(hotel_id: int, owner: User, db: Session) -> Hotel:
    """Owner ka apna hotel; dusre ka ho to 404 (pata hi nahi chalta)."""
    hotel = db.scalar(
        select(Hotel)
        .where(
            Hotel.id == hotel_id,
            Hotel.owner_id == owner.id,
            Hotel.deleted_at.is_(None),
        )
        .options(
            selectinload(Hotel.destination).selectinload(Destination.district),
            selectinload(Hotel.rooms),
        )
    )
    if hotel is None:
        raise HTTPException(status_code=404, detail="Hotel not found")
    return hotel


def check_destination(destination_id: int, db: Session) -> None:
    destination = db.get(Destination, destination_id)
    if destination is None or destination.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Destination not found")


@owner_router.get("/hotels", response_model=list[HotelDetailOut])
def owner_list_hotels(owner: User = Depends(owner_only), db: Session = Depends(get_db)):
    hotels = db.scalars(
        select(Hotel)
        .where(Hotel.owner_id == owner.id, Hotel.deleted_at.is_(None))
        .options(
            selectinload(Hotel.destination).selectinload(Destination.district),
            selectinload(Hotel.rooms),
        )
        .order_by(Hotel.name)
    ).all()
    return [hotel_detail_out(hotel) for hotel in hotels]


@owner_router.post("/hotels", response_model=HotelDetailOut, status_code=201)
def owner_create_hotel(
    data: HotelIn, owner: User = Depends(owner_only), db: Session = Depends(get_db)
):
    """Owner naya hotel jodta hai: draft + pending verification se shuru.

    Public site par tab aayega jab admin verify karke publish karega.
    """
    check_destination(data.destination_id, db)
    fields = data.model_dump(exclude={"verification_status", "status", "owner_id"})
    hotel = Hotel(
        **fields,
        owner_id=owner.id,
        verification_status="pending",
        status="draft",
    )
    db.add(hotel)
    db.commit()
    db.refresh(hotel)
    return hotel_detail_out(find_own_hotel(hotel.id, owner, db))


@owner_router.put("/hotels/{hotel_id}", response_model=HotelDetailOut)
def owner_update_hotel(
    hotel_id: int,
    data: HotelIn,
    owner: User = Depends(owner_only),
    db: Session = Depends(get_db),
):
    hotel = find_own_hotel(hotel_id, owner, db)
    check_destination(data.destination_id, db)
    fields = data.model_dump(exclude={"verification_status", "status", "owner_id"})
    for field, value in fields.items():
        setattr(hotel, field, value)
    db.commit()
    return hotel_detail_out(find_own_hotel(hotel_id, owner, db))


def find_own_room(
    hotel: Hotel, room_id: int, db: Session
) -> HotelRoom:
    room = db.scalar(
        select(HotelRoom).where(
            HotelRoom.id == room_id,
            HotelRoom.hotel_id == hotel.id,
            HotelRoom.deleted_at.is_(None),
        )
    )
    if room is None:
        raise HTTPException(status_code=404, detail="Room not found")
    return room


@owner_router.post("/hotels/{hotel_id}/rooms", response_model=RoomOut, status_code=201)
def owner_create_room(
    hotel_id: int,
    data: RoomIn,
    owner: User = Depends(owner_only),
    db: Session = Depends(get_db),
):
    hotel = find_own_hotel(hotel_id, owner, db)
    room = HotelRoom(hotel_id=hotel.id, is_indicative=False, **data.model_dump())
    db.add(room)
    db.commit()
    db.refresh(room)
    return room


@owner_router.put("/hotels/{hotel_id}/rooms/{room_id}", response_model=RoomOut)
def owner_update_room(
    hotel_id: int,
    room_id: int,
    data: RoomIn,
    owner: User = Depends(owner_only),
    db: Session = Depends(get_db),
):
    hotel = find_own_hotel(hotel_id, owner, db)
    room = find_own_room(hotel, room_id, db)
    for field, value in data.model_dump().items():
        setattr(room, field, value)
    # Owner khud qeemat likh raha hai, ab ye sirf andaza nahi raha.
    room.is_indicative = False
    db.commit()
    db.refresh(room)
    return room


@owner_router.delete("/hotels/{hotel_id}/rooms/{room_id}", status_code=204)
def owner_delete_room(
    hotel_id: int,
    room_id: int,
    owner: User = Depends(owner_only),
    db: Session = Depends(get_db),
):
    hotel = find_own_hotel(hotel_id, owner, db)
    room = find_own_room(hotel, room_id, db)
    room.deleted_at = datetime.now(timezone.utc)
    db.commit()
    return None


@owner_router.get("/booking-requests", response_model=list[BookingOut])
def owner_booking_requests(
    status: BookingStatus | None = None,
    owner: User = Depends(owner_only),
    db: Session = Depends(get_db),
):
    """Owner ko sirf apne hotels ki requests nazar aati hain."""
    query = (
        select(BookingRequest)
        .join(Hotel, BookingRequest.hotel_id == Hotel.id)
        .where(Hotel.owner_id == owner.id)
        .options(
            selectinload(BookingRequest.hotel).selectinload(Hotel.destination),
            selectinload(BookingRequest.room),
        )
        .order_by(BookingRequest.created_at.desc(), BookingRequest.id.desc())
        .limit(200)
    )
    if status:
        query = query.where(BookingRequest.status == status)
    return [booking_out(booking) for booking in db.scalars(query).all()]


@owner_router.patch("/booking-requests/{booking_id}", response_model=BookingOut)
def owner_decide_booking(
    booking_id: int,
    data: DecisionIn,
    owner: User = Depends(owner_only),
    db: Session = Depends(get_db),
):
    booking = db.scalar(
        select(BookingRequest)
        .join(Hotel, BookingRequest.hotel_id == Hotel.id)
        .where(BookingRequest.id == booking_id, Hotel.owner_id == owner.id)
        .options(
            selectinload(BookingRequest.hotel).selectinload(Hotel.destination),
            selectinload(BookingRequest.room),
        )
    )
    if booking is None:
        raise HTTPException(status_code=404, detail="Booking request not found")
    return booking_out(apply_decision(db, booking, owner, data))


# ---------- Admin: saare hotels, verification, saari requests ----------

admin_router = APIRouter(prefix="/admin", tags=["admin-hotels"])
manager_only = require_roles(*MANAGER_ROLES)


def find_any_hotel(hotel_id: int, db: Session) -> Hotel:
    hotel = db.scalar(
        select(Hotel)
        .where(Hotel.id == hotel_id, Hotel.deleted_at.is_(None))
        .options(
            selectinload(Hotel.destination).selectinload(Destination.district),
            selectinload(Hotel.rooms),
        )
    )
    if hotel is None:
        raise HTTPException(status_code=404, detail="Hotel not found")
    return hotel


class AdminHotelOut(HotelDetailOut):
    owner_id: int | None = None
    owner_name: str | None = None
    owner_email: str | None = None
    pending_bookings: int = 0


def admin_hotel_out(hotel: Hotel, db: Session) -> AdminHotelOut:
    detail = hotel_detail_out(hotel)
    # Admin ko draft kamray bhi dikhne chahiyein, public ko sirf published.
    rooms = [
        RoomOut.model_validate(room) for room in hotel.rooms if room.deleted_at is None
    ]
    pending = db.scalar(
        select(func.count())
        .select_from(BookingRequest)
        .where(
            BookingRequest.hotel_id == hotel.id,
            BookingRequest.status == "pending",
        )
    )
    return AdminHotelOut(
        **{**detail.model_dump(), "rooms": rooms},
        owner_id=hotel.owner_id,
        owner_name=hotel.owner.name if hotel.owner else None,
        owner_email=hotel.owner.email if hotel.owner else None,
        pending_bookings=pending or 0,
    )


@admin_router.get("/hotels", response_model=list[AdminHotelOut])
def admin_list_hotels(
    status: PublishStatus | None = None,
    verification_status: VerificationStatus | None = None,
    search: str | None = Query(default=None, max_length=100),
    admin: User = Depends(manager_only),
    db: Session = Depends(get_db),
):
    query = (
        select(Hotel)
        .where(Hotel.deleted_at.is_(None))
        .options(
            selectinload(Hotel.destination).selectinload(Destination.district),
            selectinload(Hotel.rooms),
            selectinload(Hotel.owner),
        )
        .order_by(Hotel.name)
    )
    if status:
        query = query.where(Hotel.status == status)
    if verification_status:
        query = query.where(Hotel.verification_status == verification_status)
    if search:
        query = query.where(
            func.lower(Hotel.name).like(like_pattern(search), escape="\\")
        )
    return [
        admin_hotel_out(hotel, db)
        for hotel in db.scalars(query.limit(500)).all()
    ]


def check_owner(owner_id: int | None, db: Session) -> None:
    if owner_id is None:
        return
    owner = db.get(User, owner_id)
    if owner is None:
        raise HTTPException(status_code=404, detail="Owner user not found")
    if owner.role != Role.HOTEL_OWNER.value:
        raise HTTPException(
            status_code=400,
            detail="A hotel can only be assigned to a user with the hotel_owner role",
        )


@admin_router.post("/hotels", response_model=AdminHotelOut, status_code=201)
def admin_create_hotel(
    data: HotelIn, admin: User = Depends(manager_only), db: Session = Depends(get_db)
):
    check_destination(data.destination_id, db)
    check_owner(data.owner_id, db)
    fields = data.model_dump()
    fields["verification_status"] = fields["verification_status"] or "unverified"
    fields["status"] = fields["status"] or "published"
    hotel = Hotel(**fields)
    db.add(hotel)
    db.flush()
    write_audit(
        db, admin, "hotel.created", "hotel", hotel.id,
        f"{hotel.name} ({hotel.verification_status}, {hotel.status})",
    )
    db.commit()
    return admin_hotel_out(find_any_hotel(hotel.id, db), db)


@admin_router.put("/hotels/{hotel_id}", response_model=AdminHotelOut)
def admin_update_hotel(
    hotel_id: int,
    data: HotelIn,
    admin: User = Depends(manager_only),
    db: Session = Depends(get_db),
):
    hotel = find_any_hotel(hotel_id, db)
    check_destination(data.destination_id, db)
    # Purana admin form sirf bunyadi fields bhejta hai; jo field bheja hi
    # nahi gaya woh purani value par rehta hai, khaali nahi hota.
    sent = data.model_dump(exclude_unset=True)
    if "owner_id" in sent:
        check_owner(sent["owner_id"], db)
    for field, value in sent.items():
        if value is None and field in ("verification_status", "status"):
            continue
        setattr(hotel, field, value)
    write_audit(
        db, admin, "hotel.updated", "hotel", hotel.id,
        f"{hotel.name} ({hotel.verification_status}, {hotel.status})",
    )
    db.commit()
    return admin_hotel_out(find_any_hotel(hotel_id, db), db)


@admin_router.delete("/hotels/{hotel_id}", status_code=204)
def admin_delete_hotel(
    hotel_id: int, admin: User = Depends(manager_only), db: Session = Depends(get_db)
):
    """Soft delete: public site se hat jata hai, record aur booking
    history mehfooz rehti hai."""
    hotel = find_any_hotel(hotel_id, db)
    hotel.deleted_at = datetime.now(timezone.utc)
    write_audit(db, admin, "hotel.deleted", "hotel", hotel.id, hotel.name)
    db.commit()
    return None


class VerificationIn(BaseModel):
    verification_status: VerificationStatus
    # Verify karne par aam tor par publish bhi karna hota hai (owner ki
    # draft listing); admin chahe to alag se rok sakta hai.
    publish: bool = True


@admin_router.patch("/hotels/{hotel_id}/verification", response_model=AdminHotelOut)
def admin_set_verification(
    hotel_id: int,
    data: VerificationIn,
    admin: User = Depends(manager_only),
    db: Session = Depends(get_db),
):
    hotel = find_any_hotel(hotel_id, db)
    old_status = hotel.verification_status
    hotel.verification_status = data.verification_status
    if data.verification_status == "verified" and data.publish:
        hotel.status = "published"
    write_audit(
        db, admin, "hotel.verification_changed", "hotel", hotel.id,
        f"{hotel.name}: {old_status} -> {data.verification_status}",
    )
    db.commit()
    return admin_hotel_out(find_any_hotel(hotel_id, db), db)


@admin_router.post("/hotels/{hotel_id}/rooms", response_model=RoomOut, status_code=201)
def admin_create_room(
    hotel_id: int,
    data: RoomIn,
    admin: User = Depends(manager_only),
    db: Session = Depends(get_db),
):
    hotel = find_any_hotel(hotel_id, db)
    room = HotelRoom(hotel_id=hotel.id, is_indicative=False, **data.model_dump())
    db.add(room)
    db.flush()
    write_audit(
        db, admin, "hotel_room.created", "hotel_room", room.id,
        f"{hotel.name}: {room.name}",
    )
    db.commit()
    db.refresh(room)
    return room


@admin_router.put("/hotels/{hotel_id}/rooms/{room_id}", response_model=RoomOut)
def admin_update_room(
    hotel_id: int,
    room_id: int,
    data: RoomIn,
    admin: User = Depends(manager_only),
    db: Session = Depends(get_db),
):
    hotel = find_any_hotel(hotel_id, db)
    room = find_own_room(hotel, room_id, db)
    for field, value in data.model_dump().items():
        setattr(room, field, value)
    room.is_indicative = False
    write_audit(
        db, admin, "hotel_room.updated", "hotel_room", room.id,
        f"{hotel.name}: {room.name}",
    )
    db.commit()
    db.refresh(room)
    return room


@admin_router.delete("/hotels/{hotel_id}/rooms/{room_id}", status_code=204)
def admin_delete_room(
    hotel_id: int,
    room_id: int,
    admin: User = Depends(manager_only),
    db: Session = Depends(get_db),
):
    hotel = find_any_hotel(hotel_id, db)
    room = find_own_room(hotel, room_id, db)
    room.deleted_at = datetime.now(timezone.utc)
    write_audit(
        db, admin, "hotel_room.deleted", "hotel_room", room.id,
        f"{hotel.name}: {room.name}",
    )
    db.commit()
    return None


@admin_router.get("/booking-requests", response_model=list[BookingOut])
def admin_booking_requests(
    status: BookingStatus | None = None,
    hotel_id: int | None = None,
    admin: User = Depends(manager_only),
    db: Session = Depends(get_db),
):
    query = (
        select(BookingRequest)
        .options(
            selectinload(BookingRequest.hotel).selectinload(Hotel.destination),
            selectinload(BookingRequest.room),
        )
        .order_by(BookingRequest.created_at.desc(), BookingRequest.id.desc())
        .limit(200)
    )
    if status:
        query = query.where(BookingRequest.status == status)
    if hotel_id is not None:
        query = query.where(BookingRequest.hotel_id == hotel_id)
    return [booking_out(booking) for booking in db.scalars(query).all()]


@admin_router.patch("/booking-requests/{booking_id}", response_model=BookingOut)
def admin_decide_booking(
    booking_id: int,
    data: DecisionIn,
    admin: User = Depends(manager_only),
    db: Session = Depends(get_db),
):
    booking = db.scalar(
        select(BookingRequest)
        .where(BookingRequest.id == booking_id)
        .options(
            selectinload(BookingRequest.hotel).selectinload(Hotel.destination),
            selectinload(BookingRequest.room),
        )
    )
    if booking is None:
        raise HTTPException(status_code=404, detail="Booking request not found")
    return booking_out(apply_decision(db, booking, admin, data))
