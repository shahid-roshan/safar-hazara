from datetime import date, datetime
from enum import StrEnum

from sqlalchemy import JSON, Boolean, CheckConstraint, Date, String, Text, Float, Integer, DateTime, ForeignKey, Index, false, func, text, true
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database import Base


class Role(StrEnum):
    """Platform ke saare roles (Sir ke roadmap Phase 1).

    Database mein role ek saada string hai taake naya role add karna
    migration ke baghair ho jaye; API par sirf yehi values qabool hoti hain.
    """

    SUPER_ADMIN = "super_admin"
    REGIONAL_ADMIN = "regional_admin"
    MODERATOR = "moderator"
    HOTEL_OWNER = "hotel_owner"
    TRANSPORT_OPERATOR = "transport_operator"
    TOUR_GUIDE = "tour_guide"
    VERIFIED_REPORTER = "verified_reporter"
    LOCAL_CONTRIBUTOR = "local_contributor"
    TOURIST = "tourist"


# Dashboard kholne wale roles: moderator verification queues aur
# advisories sambhalta hai, regional/super admin sab kuch.
ADMIN_ROLES = (Role.SUPER_ADMIN, Role.REGIONAL_ADMIN, Role.MODERATOR)
# Destinations/hotels/transport/emergency ka CRUD sirf in ke paas hai;
# moderator reports/reviews ki verification aur advisories karta hai.
# Hotel owner aur transport operator ke apne panel alag hain — woh
# sirf apni listing aur apni requests dekh sakte hain.
MANAGER_ROLES = (Role.SUPER_ADMIN, Role.REGIONAL_ADMIN)


# ---------- Geography: Hazara code mein bandha hua nahi, data hai ----------
# Country -> Province -> Division -> District -> Destination. Kal ko Gilgit ya
# Kashmir add karna ho to sirf nayi rows aayengi, code nahi badlega.

class Country(Base):
    __tablename__ = "countries"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    name_ur: Mapped[str | None] = mapped_column(String(100))
    slug: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    code: Mapped[str | None] = mapped_column(String(3))  # PK
    provinces: Mapped[list["Province"]] = relationship(back_populates="country")


class Province(Base):
    __tablename__ = "provinces"
    id: Mapped[int] = mapped_column(primary_key=True)
    country_id: Mapped[int] = mapped_column(ForeignKey("countries.id"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    name_ur: Mapped[str | None] = mapped_column(String(100))
    slug: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    country: Mapped[Country] = relationship(back_populates="provinces")
    divisions: Mapped[list["Division"]] = relationship(back_populates="province")


class Division(Base):
    __tablename__ = "divisions"
    id: Mapped[int] = mapped_column(primary_key=True)
    province_id: Mapped[int] = mapped_column(ForeignKey("provinces.id"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    name_ur: Mapped[str | None] = mapped_column(String(100))
    slug: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    province: Mapped[Province] = relationship(back_populates="divisions")
    districts: Mapped[list["District"]] = relationship(back_populates="division")


class District(Base):
    __tablename__ = "districts"
    id: Mapped[int] = mapped_column(primary_key=True)
    division_id: Mapped[int] = mapped_column(ForeignKey("divisions.id"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    name_ur: Mapped[str | None] = mapped_column(String(100))
    slug: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    division: Mapped[Division] = relationship(back_populates="districts")
    destinations: Mapped[list["Destination"]] = relationship(back_populates="district")


# Destination ki qisam. API par sirf yehi values qabool hoti hain.
DESTINATION_CATEGORIES = ("town", "valley", "lake", "pass", "hill_station", "waterfall", "historical")


class Destination(Base):
    __tablename__ = "destinations"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    slug: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    description: Mapped[str] = mapped_column(Text)
    latitude: Mapped[float] = mapped_column(Float)
    longitude: Mapped[float] = mapped_column(Float)
    best_season: Mapped[str | None] = mapped_column(String(100))
    transport: Mapped[str | None] = mapped_column(Text)
    packing_tips: Mapped[str | None] = mapped_column(Text)
    local_tips: Mapped[str | None] = mapped_column(Text)
    image_url: Mapped[str | None] = mapped_column(String(500))
    # --- Module 2: geography aur professional fields (sab additive) ---
    district_id: Mapped[int | None] = mapped_column(ForeignKey("districts.id"), index=True)
    # Attraction apni bari jagah ke neeche rehti hai (Saif-ul-Malook -> Naran),
    # lekin us ka apna page aur purana URL phir bhi chalta hai.
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("destinations.id"), index=True)
    category: Mapped[str] = mapped_column(
        String(30), default="valley", server_default="valley", index=True
    )
    altitude_m: Mapped[int | None] = mapped_column(Integer)
    history: Mapped[str | None] = mapped_column(Text)
    entry_fee: Mapped[str | None] = mapped_column(String(120))
    accessibility: Mapped[str | None] = mapped_column(Text)
    # None ka matlab "abhi maloom nahi" — andaza laga kar haan/na nahi likhte.
    family_suitable: Mapped[bool | None] = mapped_column(Boolean)
    facilities: Mapped[str | None] = mapped_column(Text)
    mobile_coverage: Mapped[str | None] = mapped_column(String(200))
    restrictions: Mapped[str | None] = mapped_column(Text)
    is_featured: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    status: Mapped[str] = mapped_column(
        String(20), default="published", server_default="published", index=True
    )  # published / draft
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime | None] = mapped_column(DateTime, onupdate=func.now())
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime)  # soft delete

    district: Mapped[District | None] = relationship(back_populates="destinations")
    parent: Mapped["Destination | None"] = relationship(
        remote_side="Destination.id", back_populates="attractions"
    )
    attractions: Mapped[list["Destination"]] = relationship(back_populates="parent")
    images: Mapped[list["DestinationImage"]] = relationship(
        back_populates="destination", cascade="all, delete-orphan",
        order_by="DestinationImage.sort_order",
    )

    __table_args__ = (
        Index("ix_destinations_status_category", "status", "category"),
    )


class DestinationImage(Base):
    """Gallery ki tasaveer; pehli tasveer image_url wali hi rehti hai."""
    __tablename__ = "destination_images"
    id: Mapped[int] = mapped_column(primary_key=True)
    destination_id: Mapped[int] = mapped_column(ForeignKey("destinations.id"), index=True)
    image_url: Mapped[str] = mapped_column(String(500))
    caption: Mapped[str | None] = mapped_column(String(200))
    sort_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    destination: Mapped[Destination] = relationship(back_populates="images")


# ---------- Roads: route aur us ke hisse (segments) ----------
# Sir ke roadmap ka core point: road status jagah (destination) par nahi,
# raste ke har hisse par alag hota hai. Mansehra se Naran tak ek hissa band
# ho sakta hai jab ke baaki khula ho — is liye status segment par rehta hai.

# Segment par kam se kam kis gaari se guzra ja sakta hai.
VEHICLE_SUITABILITY = ("car", "suv", "jeep", "4x4")
# Report mein road ki halat (roadmap Module 3).
ROAD_STATUSES = ("open", "difficult", "restricted", "closed")
ROAD_CONDITIONS = ("good", "damaged", "under_construction")
CLOSURE_REASONS = ("snowfall", "landslide", "flooding", "maintenance", "other")
VERIFICATION_STATES = ("pending", "approved", "rejected")


class Route(Base):
    """Ek mukammal rasta, masalan Mansehra se Babusar Top tak."""

    __tablename__ = "routes"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(150))
    slug: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    description: Mapped[str | None] = mapped_column(Text)
    start_place: Mapped[str] = mapped_column(String(100))
    end_place: Mapped[str] = mapped_column(String(100))
    # Fasla takreeban hai (local maloomat); jahan pakka na ho wahan khaali.
    total_distance_km: Mapped[float | None] = mapped_column(Float)
    is_published: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    sort_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime | None] = mapped_column(DateTime, onupdate=func.now())

    segments: Mapped[list["RoadSegment"]] = relationship(
        back_populates="route", order_by="RoadSegment.sort_order"
    )


class RoadSegment(Base):
    """Route ka ek hissa: ek jagah se dusri jagah tak.

    from/to destination sirf tab bhare hain jab woh jagah platform par
    destination bhi hai (Naran, Kaghan); Balakot ya Kiwai jaisi jaghein
    sirf naam se rehti hain.
    """

    __tablename__ = "road_segments"

    id: Mapped[int] = mapped_column(primary_key=True)
    route_id: Mapped[int] = mapped_column(ForeignKey("routes.id"), index=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    from_place: Mapped[str] = mapped_column(String(100))
    to_place: Mapped[str] = mapped_column(String(100))
    from_destination_id: Mapped[int | None] = mapped_column(
        ForeignKey("destinations.id"), index=True
    )
    to_destination_id: Mapped[int | None] = mapped_column(
        ForeignKey("destinations.id"), index=True
    )
    distance_km: Mapped[float | None] = mapped_column(Float)  # takreeban
    travel_minutes: Mapped[int | None] = mapped_column(Integer)  # aam halat mein
    altitude_from_m: Mapped[int | None] = mapped_column(Integer)
    altitude_to_m: Mapped[int | None] = mapped_column(Integer)
    vehicle_suitability: Mapped[str] = mapped_column(
        String(10), default="car", server_default="car"
    )
    seasonal_note: Mapped[str | None] = mapped_column(String(300))
    alternative_note: Mapped[str | None] = mapped_column(String(300))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime | None] = mapped_column(DateTime, onupdate=func.now())

    route: Mapped[Route] = relationship(back_populates="segments")
    from_destination: Mapped[Destination | None] = relationship(
        foreign_keys=[from_destination_id]
    )
    to_destination: Mapped[Destination | None] = relationship(
        foreign_keys=[to_destination_id]
    )

    __table_args__ = (Index("ix_road_segments_route_order", "route_id", "sort_order"),)


# ---------- Accommodation: hotels, rooms aur booking requests ----------
# Module 4 (hotels): pehle directory + "Contact Hotel" / "Request
# Booking", payment baad mein (Phase 3). Is liye booking request sirf ek
# darkhwast hai — hotel confirm kare to booking pakki hoti hai, us se pehle
# nahi. Qeematein indicative hain (takreeban), pakki qeemat hotel batata hai.

HOTEL_TYPES = ("hotel", "resort", "guest_house", "hut", "motel", "rest_house", "camp")
# verified ka matlab sirf itna hai ke listing ki maujoodgi platform ne
# confirm ki hai; quality ya availability ki guarantee nahi hai.
HOTEL_VERIFICATION = ("unverified", "pending", "verified")
BOOKING_STATUSES = ("pending", "confirmed", "rejected", "cancelled")


class Hotel(Base):
    __tablename__ = "hotels"

    id: Mapped[int] = mapped_column(primary_key=True)
    destination_id: Mapped[int] = mapped_column(ForeignKey("destinations.id"), index=True)
    name: Mapped[str] = mapped_column(String(150))
    description: Mapped[str | None] = mapped_column(Text)
    # Indicative qeemat ki range (per night, PKR). Asal qeemat season aur
    # kamray par hai, is liye range rakhi hai, ek pakki qeemat nahi.
    price_min: Mapped[int] = mapped_column(Integer)
    price_max: Mapped[int] = mapped_column(Integer)
    services: Mapped[str | None] = mapped_column(Text)
    phone: Mapped[str | None] = mapped_column(String(30))
    image_url: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    # --- Module 4: owner, verification aur professional fields (additive) ---
    # Owner null ka matlab hai hotel abhi kisi account se juda nahi (purani
    # curated listings aisi hi hain; claim/assign baad mein admin karega).
    owner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)
    hotel_type: Mapped[str] = mapped_column(
        String(20), default="hotel", server_default="hotel", index=True
    )
    verification_status: Mapped[str] = mapped_column(
        String(15), default="unverified", server_default="unverified", index=True
    )
    star_category: Mapped[int | None] = mapped_column(Integer)  # sirf jab maloom ho
    address: Mapped[str | None] = mapped_column(String(300))
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)
    whatsapp: Mapped[str | None] = mapped_column(String(30))
    check_in_time: Mapped[str | None] = mapped_column(String(10))  # "14:00"
    check_out_time: Mapped[str | None] = mapped_column(String(10))  # "12:00"
    # Policies saade alfaaz mein; jahan maloom nahi wahan khaali, andaza nahi.
    family_policy: Mapped[str | None] = mapped_column(Text)
    cancellation_policy: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(
        String(20), default="published", server_default="published", index=True
    )  # published / draft
    updated_at: Mapped[datetime | None] = mapped_column(DateTime, onupdate=func.now())
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime)  # soft delete

    destination: Mapped[Destination] = relationship()
    owner: Mapped["User | None"] = relationship(foreign_keys=[owner_id])
    rooms: Mapped[list["HotelRoom"]] = relationship(
        back_populates="hotel", order_by="HotelRoom.sort_order, HotelRoom.id"
    )

    __table_args__ = (
        Index("ix_hotels_destination_status", "destination_id", "status"),
        Index("ix_hotels_status_verified", "status", "verification_status"),
    )


class HotelRoom(Base):
    """Hotel ka ek kamra type: gunjaish aur indicative qeematein.

    Purane hotels ke liye sirf ek "Standard Room" maujooda price range se
    bana hai aur indicative likha hai — asal kamron ki tafseel owner ya
    admin bharega, hum andaze se inventory nahi banate.
    """

    __tablename__ = "hotel_rooms"

    id: Mapped[int] = mapped_column(primary_key=True)
    hotel_id: Mapped[int] = mapped_column(ForeignKey("hotels.id"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    capacity_adults: Mapped[int] = mapped_column(Integer, default=2, server_default="2")
    capacity_children: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    beds: Mapped[str | None] = mapped_column(String(120))  # "1 double bed"
    price_normal: Mapped[int] = mapped_column(Integer)  # indicative, per night
    price_weekend: Mapped[int | None] = mapped_column(Integer)
    price_peak: Mapped[int | None] = mapped_column(Integer)
    amenities: Mapped[str | None] = mapped_column(Text)
    total_units: Mapped[int | None] = mapped_column(Integer)  # maloom ho to
    is_indicative: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    status: Mapped[str] = mapped_column(
        String(20), default="published", server_default="published", index=True
    )
    sort_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime | None] = mapped_column(DateTime, onupdate=func.now())
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime)

    hotel: Mapped[Hotel] = relationship(back_populates="rooms")

    __table_args__ = (Index("ix_hotel_rooms_hotel_status", "hotel_id", "status"),)


class BookingRequest(Base):
    """Tourist ki booking darkhwast — payment nahi, sirf request.

    Guest bhi bhej sakta hai (naam + phone lazmi); login wala bheje to
    account jud jata hai aur woh apni requests account mein dekh sakta hai.
    estimated_total sirf andaza hai (raatein x indicative qeemat); pakki
    qeemat aur availability hotel confirm karte waqt batata hai.
    """

    __tablename__ = "booking_requests"

    id: Mapped[int] = mapped_column(primary_key=True)
    hotel_id: Mapped[int] = mapped_column(ForeignKey("hotels.id"), index=True)
    room_id: Mapped[int | None] = mapped_column(ForeignKey("hotel_rooms.id"), index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)
    guest_name: Mapped[str] = mapped_column(String(100))
    guest_phone: Mapped[str] = mapped_column(String(30))
    guest_email: Mapped[str | None] = mapped_column(String(100))
    check_in: Mapped[date] = mapped_column(Date)
    check_out: Mapped[date] = mapped_column(Date)
    guests: Mapped[int] = mapped_column(Integer, default=2, server_default="2")
    rooms_requested: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    message: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(
        String(15), default="pending", server_default="pending", index=True
    )
    # Qeemat ka snapshot: request ke waqt jo indicative qeemat thi wahi
    # record mein rehti hai, baad mein hotel qeemat badle to bhi.
    price_per_night: Mapped[int | None] = mapped_column(Integer)
    estimated_total: Mapped[int | None] = mapped_column(Integer)
    handled_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    handled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decision_note: Mapped[str | None] = mapped_column(String(300))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), onupdate=func.now()
    )

    hotel: Mapped[Hotel] = relationship()
    room: Mapped[HotelRoom | None] = relationship()

    __table_args__ = (
        Index("ix_booking_requests_hotel_status", "hotel_id", "status"),
        Index("ix_booking_requests_user_created", "user_id", "created_at"),
        Index("ix_booking_requests_dates", "check_in", "check_out"),
    )


# ---------- Transport: operators, indicative fares aur requests ----------
# Module 5 (transport): local jeep services, car rental, private
# drivers, estimated fares, vehicle type/capacity, operator verification
# aur transport booking requests. Payment Phase 3 mein hai; abhi request
# operator ke paas jati hai aur woh confirm ya reject karta hai.
#
# Ek ahem usool: platform par koi farzi operator nahi banta. Jab tak asal
# driver/operator register nahi karta, directory khaali rehti hai aur
# sirf fare guide (takreeban kirayon ki rehnumai, bina kisi naam/number
# ke) nazar aata hai. Kiraya hamesha indicative hai — pakka kiraya safar
# se pehle driver se tay hota hai.

# Operator kis qisam ki service deta hai.
TRANSPORT_SERVICE_TYPES = ("jeep_service", "car_rental", "private_driver", "public_transport")
VEHICLE_TYPES = ("jeep", "4x4", "car", "van", "bus", "motorcycle")
FARE_TYPES = ("per_vehicle", "per_person")
TRANSPORT_REQUEST_STATUSES = ("pending", "confirmed", "rejected", "cancelled")


class TransportOperator(Base):
    """Ek transport operator: jeep wala, car rental ya private driver.

    Owner null ka matlab hai listing abhi kisi account se judi nahi
    (admin ne haath se jodi ho sakti hai). Base destination woh jagah
    hai jahan se gaari aam tor par chalti hai (Naran, Balakot waghera);
    base_place saade alfaaz mein wahi baat hai taake woh jagah bhi likhi
    ja sake jo platform par destination nahi hai.
    """

    __tablename__ = "transport_operators"

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)
    # Business ka naam, ya driver ka apna naam agar business nahi hai.
    name: Mapped[str] = mapped_column(String(150))
    driver_name: Mapped[str | None] = mapped_column(String(100))
    service_type: Mapped[str] = mapped_column(
        String(25), default="jeep_service", server_default="jeep_service", index=True
    )
    vehicle_type: Mapped[str] = mapped_column(
        String(15), default="jeep", server_default="jeep", index=True
    )
    vehicle_model: Mapped[str | None] = mapped_column(String(100))  # "Toyota Land Cruiser"
    seats_capacity: Mapped[int] = mapped_column(Integer, default=7, server_default="7")
    description: Mapped[str | None] = mapped_column(Text)
    base_destination_id: Mapped[int | None] = mapped_column(
        ForeignKey("destinations.id"), index=True
    )
    base_place: Mapped[str] = mapped_column(String(120))
    # Kin ilaqon mein jata hai, comma se alag naam: "Naran, Saif-ul-Malook, Babusar".
    # Saada text rakha hai kyun ke har chhoti jagah destination nahi hoti;
    # search isi par chalti hai.
    service_areas: Mapped[str | None] = mapped_column(Text)
    phone: Mapped[str | None] = mapped_column(String(30))
    whatsapp: Mapped[str | None] = mapped_column(String(30))
    image_url: Mapped[str | None] = mapped_column(String(500))
    # verified ka matlab sirf itna hai ke operator ki maujoodgi platform
    # ne confirm ki hai; gaari ki halat ya availability ki guarantee nahi.
    verification_status: Mapped[str] = mapped_column(
        String(15), default="unverified", server_default="unverified", index=True
    )
    status: Mapped[str] = mapped_column(
        String(20), default="published", server_default="published", index=True
    )  # published / draft
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime | None] = mapped_column(DateTime, onupdate=func.now())
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime)  # soft delete

    owner: Mapped["User | None"] = relationship(foreign_keys=[owner_id])
    base_destination: Mapped[Destination | None] = relationship(
        foreign_keys=[base_destination_id]
    )
    fares: Mapped[list["TransportFare"]] = relationship(
        back_populates="operator",
        order_by="TransportFare.sort_order, TransportFare.id",
    )

    __table_args__ = (
        Index("ix_transport_operators_base_status", "base_destination_id", "status"),
        Index("ix_transport_operators_status_verified", "status", "verification_status"),
        Index("ix_transport_operators_vehicle_status", "vehicle_type", "status"),
    )


class TransportFare(Base):
    """Ek raste ka indicative kiraya: kahan se kahan tak, takreeban kitna.

    operator_id null ho to ye platform ki fare guide hai — mashhoor
    raston ke takreeban kiraye, bina kisi operator ke naam ke, taake
    tourist ko andaza ho jaye ke jeep wala kitna maang sakta hai.
    Operator ki apni fare usi ke profile par rehti hai. Dono hi
    indicative hain; pakka kiraya season aur gaari par hai, is liye
    range (min-max) rakhi hai, ek pakki qeemat nahi. Jahan kiraya
    maloom hi nahi wahan khaali rehta hai, andaza nahi lagaya jata.
    """

    __tablename__ = "transport_fares"

    id: Mapped[int] = mapped_column(primary_key=True)
    operator_id: Mapped[int | None] = mapped_column(
        ForeignKey("transport_operators.id"), index=True
    )
    from_place: Mapped[str] = mapped_column(String(120))
    to_place: Mapped[str] = mapped_column(String(120))
    # Jagah platform par destination ho to link bhi jud jata hai, taake
    # destination page par wahan ke kiraye khud nazar aa jayein.
    from_destination_id: Mapped[int | None] = mapped_column(
        ForeignKey("destinations.id"), index=True
    )
    to_destination_id: Mapped[int | None] = mapped_column(
        ForeignKey("destinations.id"), index=True
    )
    fare_min: Mapped[int | None] = mapped_column(Integer)  # indicative, PKR
    fare_max: Mapped[int | None] = mapped_column(Integer)
    fare_type: Mapped[str] = mapped_column(
        String(15), default="per_vehicle", server_default="per_vehicle"
    )
    vehicle_type: Mapped[str | None] = mapped_column(String(15))
    season_note: Mapped[str | None] = mapped_column(String(200))
    note: Mapped[str | None] = mapped_column(Text)
    is_indicative: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    status: Mapped[str] = mapped_column(
        String(20), default="published", server_default="published", index=True
    )
    sort_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime | None] = mapped_column(DateTime, onupdate=func.now())
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime)

    operator: Mapped[TransportOperator | None] = relationship(back_populates="fares")
    from_destination: Mapped[Destination | None] = relationship(
        foreign_keys=[from_destination_id]
    )
    to_destination: Mapped[Destination | None] = relationship(
        foreign_keys=[to_destination_id]
    )

    __table_args__ = (
        Index("ix_transport_fares_operator_status", "operator_id", "status"),
    )


class TransportRequest(Base):
    """Tourist ki transport darkhwast — payment nahi, sirf request.

    Request kisi khaas operator ko bhi ja sakti hai aur aam bhi ho
    sakti hai (operator_id khaali): aam request admin dekhta hai aur
    munasib operator se rabta karwata hai. Guest bhi bhej sakta hai
    (naam + phone lazmi); login wala bheje to account jud jata hai.
    fare_estimate request ke waqt ke indicative kiraye ka snapshot hai;
    pakka kiraya operator confirm karte waqt batata hai.
    """

    __tablename__ = "transport_requests"

    id: Mapped[int] = mapped_column(primary_key=True)
    operator_id: Mapped[int | None] = mapped_column(
        ForeignKey("transport_operators.id"), index=True
    )
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)
    guest_name: Mapped[str] = mapped_column(String(100))
    guest_phone: Mapped[str] = mapped_column(String(30))
    guest_email: Mapped[str | None] = mapped_column(String(100))
    from_place: Mapped[str] = mapped_column(String(120))
    to_place: Mapped[str] = mapped_column(String(120))
    travel_date: Mapped[date] = mapped_column(Date)
    passengers: Mapped[int] = mapped_column(Integer, default=2, server_default="2")
    vehicle_preference: Mapped[str | None] = mapped_column(String(15))
    message: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(
        String(15), default="pending", server_default="pending", index=True
    )
    fare_estimate_min: Mapped[int | None] = mapped_column(Integer)
    fare_estimate_max: Mapped[int | None] = mapped_column(Integer)
    fare_type: Mapped[str | None] = mapped_column(String(15))
    handled_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    handled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decision_note: Mapped[str | None] = mapped_column(String(300))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), onupdate=func.now()
    )

    operator: Mapped[TransportOperator | None] = relationship()

    __table_args__ = (
        Index("ix_transport_requests_operator_status", "operator_id", "status"),
        Index("ix_transport_requests_user_created", "user_id", "created_at"),
        Index("ix_transport_requests_status_date", "status", "travel_date"),
    )


class Report(Base):
    """Raste ki khabar: tourist ya local jo halat batata hai.

    Module 3 ke baad report segment par hoti hai aur pehle moderator ki
    verification se guzarti hai (pending -> approved/rejected). Sirf
    approved aur taaza (48 ghante ke andar verified) report hi public
    status banati hai. Purani destination-level reports bhi yahin rehti
    hain taake purana data aur purani app dono chalte rahein.
    """

    __tablename__ = "reports"

    id: Mapped[int] = mapped_column(primary_key=True)
    # Segment wali report mein destination khaali ho sakta hai, aur purani
    # report mein segment khaali — dono mein se ek hamesha hota hai.
    destination_id: Mapped[int | None] = mapped_column(
        ForeignKey("destinations.id"), index=True
    )
    segment_id: Mapped[int | None] = mapped_column(
        ForeignKey("road_segments.id"), index=True
    )
    status: Mapped[str] = mapped_column(String(20))  # open/difficult/restricted/closed
    condition: Mapped[str | None] = mapped_column(String(25))  # good/damaged/under_construction
    closure_reason: Mapped[str | None] = mapped_column(String(20))
    note: Mapped[str | None] = mapped_column(String(300))
    reporter_name: Mapped[str] = mapped_column(String(50))
    # Login wala user report kare to account jud jata hai; guest sirf naam deta hai.
    submitted_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)
    source: Mapped[str] = mapped_column(
        String(30), default="tourist", server_default="tourist"
    )  # tourist / local_contributor / verified_reporter / official
    evidence_url: Mapped[str | None] = mapped_column(String(500))
    # Purani reports pehle se publish shuda theen, is liye default approved
    # hai; nayi segment reports hamesha pending se shuru hoti hain.
    verification_status: Mapped[str] = mapped_column(
        String(15), default="approved", server_default="approved", index=True
    )
    moderator_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    moderated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rejection_reason: Mapped[str | None] = mapped_column(String(300))
    # Approved report kab tak taaza maani jayegi (verification + 48 ghante).
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    segment: Mapped[RoadSegment | None] = relationship()
    destination: Mapped[Destination | None] = relationship()

    __table_args__ = (
        Index("ix_reports_segment_state_created", "segment_id", "verification_status", "created_at"),
        Index("ix_reports_state_created", "verification_status", "created_at"),
    )


class User(Base):
    """Platform ka har account: tourist se super admin tak.

    Password kabhi seedha save nahi hota; hash (salt ke saath) save hota hai,
    is liye database dekhne wale ko bhi asal password nahi mil sakta.
    Role batata hai ke user ko kya karne ki ijazat hai; har API request par
    role database se check hota hai, frontend par bharosa nahi kiya jata.
    """
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    # Purane admin record mein naam nahi tha, is liye default khaali string hai.
    name: Mapped[str] = mapped_column(String(100), default="", server_default="")
    email: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(300))
    phone: Mapped[str | None] = mapped_column(String(30))
    role: Mapped[str] = mapped_column(
        String(30), default=Role.TOURIST.value, server_default=Role.TOURIST.value, index=True
    )
    # Suspended user login nahi kar sakta; us ke refresh tokens bhi khatam ho jate hain.
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime | None] = mapped_column(DateTime, onupdate=func.now())

    refresh_tokens: Mapped[list["RefreshToken"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )


class RefreshToken(Base):
    """Lambi muddat wala login token, database mein sirf us ka hash.

    Access token (JWT) sirf 1 ghante ka hota hai. Us ke khatam hone par
    refresh token naya access token deta hai aur khud bhi badal jata hai
    (rotation) — purana refresh token dobara istemal ho to reject ho jata
    hai. Logout ya suspend par token revoke ho jata hai.
    """
    __tablename__ = "refresh_tokens"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    user: Mapped[User] = relationship(back_populates="refresh_tokens")


class AuditLog(Base):
    """Admin ke hassas kaamon ka record: kis ne, kya, kis ke saath, kab.

    Role badalna ya user suspend karna yahan likha jata hai taake baad mein
    sawal uthe to jawab maujood ho. Yehi verified history aage chal kar
    platform ke data ko qabil-e-bharosa banati hai.
    """
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)
    action: Mapped[str] = mapped_column(String(60))  # user.role_changed / user.suspended ...
    entity_type: Mapped[str] = mapped_column(String(40))  # user
    entity_id: Mapped[int | None] = mapped_column(Integer)
    details: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


# ---------- Advisories aur emergency directory ----------
# Sir ke roadmap Phase 1: weather/travel advisories admin haath se publish
# karta hai — platform par koi farzi "live weather" nahi hai. Advisory ek
# elaan hai jis ki muddat hoti hai: starts_at se pehle aur ends_at ke baad
# woh public ko nazar nahi aati, chahe status published hi kyun na ho.
# Scope bhi saaf hai: destination ho to sirf us jagah ke liye, district ho
# to poore district ke liye, dono khaali hon to poori Hazara ke liye.
#
# Emergency directory mein sirf woh number seed hote hain jo pakke aur
# mashhoor hain (1122, 15, 130, 1422). Local hospital, mechanic ya petrol
# pump ke number andaze se nahi likhe jate — admin tasdeeq karke jodega,
# kyun ke ghalat emergency number na hone se zyada khatarnak hai.

ADVISORY_TYPES = ("weather", "road", "official", "safety", "event")
ADVISORY_SEVERITIES = ("info", "caution", "warning", "danger")
ADVISORY_STATUSES = ("draft", "published", "archived")
EMERGENCY_CATEGORIES = (
    "rescue",
    "police",
    "tourist_police",
    "helpline",
    "hospital",
    "mechanic",
    "petrol",
    "tourism_office",
    "other",
)


class Advisory(Base):
    """Admin/moderator ka publish kiya hua elaan (mosam, road, safety...).

    source batata hai khabar kahan se aayi (PDMA, Met Office, district
    administration, admin note) taake tourist ko pata ho ye baat kis ki
    hai. published_by/published_at record rehta hai; archive karne se
    advisory public se hat jati hai lekin history mehfooz rehti hai.
    """

    __tablename__ = "advisories"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(180))
    body: Mapped[str] = mapped_column(Text)
    advisory_type: Mapped[str] = mapped_column(
        String(15), default="official", server_default="official", index=True
    )
    severity: Mapped[str] = mapped_column(
        String(10), default="info", server_default="info", index=True
    )
    # Scope: dono khaali = poori Hazara. Destination wali advisory us ke
    # district par bhi laagu samjhi jati hai jab destination se filter ho.
    district_id: Mapped[int | None] = mapped_column(ForeignKey("districts.id"), index=True)
    destination_id: Mapped[int | None] = mapped_column(
        ForeignKey("destinations.id"), index=True
    )
    source: Mapped[str | None] = mapped_column(String(150))
    starts_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    status: Mapped[str] = mapped_column(
        String(12), default="draft", server_default="draft", index=True
    )  # draft / published / archived
    published_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), onupdate=func.now()
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    district: Mapped[District | None] = relationship()
    destination: Mapped[Destination | None] = relationship()

    __table_args__ = (
        Index("ix_advisories_status_window", "status", "starts_at", "ends_at"),
        Index("ix_advisories_scope", "district_id", "destination_id"),
    )


class EmergencyContact(Base):
    """Emergency directory ka ek number: rescue, police, hospital waghera.

    district/destination dono khaali hon to ye qaumi/soobai number hai
    (1122, 1422) jo har jagah dikhta hai. Local number admin tasdeeq ke
    baad jodta hai; platform khud koi number ijaad nahi karta.
    """

    __tablename__ = "emergency_contacts"

    id: Mapped[int] = mapped_column(primary_key=True)
    category: Mapped[str] = mapped_column(String(20), index=True)
    name: Mapped[str] = mapped_column(String(150))
    phone: Mapped[str] = mapped_column(String(30))
    whatsapp: Mapped[str | None] = mapped_column(String(30))
    district_id: Mapped[int | None] = mapped_column(ForeignKey("districts.id"), index=True)
    destination_id: Mapped[int | None] = mapped_column(
        ForeignKey("destinations.id"), index=True
    )
    address: Mapped[str | None] = mapped_column(String(300))
    # Map par pin ke liye; sirf tab bharein jab jagah pakki maloom ho.
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)
    notes: Mapped[str | None] = mapped_column(Text)
    is_24h: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    sort_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    status: Mapped[str] = mapped_column(
        String(12), default="published", server_default="published", index=True
    )  # published / draft
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime | None] = mapped_column(DateTime, onupdate=func.now())
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime)

    district: Mapped[District | None] = relationship()
    destination: Mapped[Destination | None] = relationship()

    __table_args__ = (
        Index("ix_emergency_category_district", "category", "district_id"),
        Index("ix_emergency_status_sort", "status", "sort_order"),
    )


# ---------- Trip planner: saved trips ----------
# Module 7: Manual Trip Planner (flagship) aur Budget Calculator. Plan hamesha deterministic rules se banta hai —
# templates, database filtering aur saaf hisaab, AI nahi (woh Phase 4 hai).
# Guest plan bana sakta hai lekin save sirf login wala user karta hai.
# Save karte waqt inputs ke saath poora result snapshot bhi mehfooz hota
# hai, taake baad mein qeematein ya road status badal jayein to bhi user
# ko wahi plan nazar aaye jo us ne save kiya tha. Share link ek lamba
# random token hai jo andaze se nahi mil sakta; link wala sirf plan
# parh sakta hai, badal ya delete nahi kar sakta.

TRIP_VEHICLES = ("own_car", "own_jeep", "rented_jeep", "public")
TRIP_TRAVEL_TYPES = ("family", "couple", "friends", "solo", "adventure", "relaxed")
STAY_LEVELS = ("economy", "standard", "premium")


class Trip(Base):
    """User ka save kiya hua trip plan (inputs + result snapshot)."""

    __tablename__ = "trips"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    destination_id: Mapped[int | None] = mapped_column(
        ForeignKey("destinations.id"), index=True
    )
    title: Mapped[str] = mapped_column(String(160))
    # Planner ke inputs jaisay user ne diye thay (start, din, log, budget...).
    inputs: Mapped[dict] = mapped_column(JSON)
    # Plan ka poora jawab (itinerary + budget) save ke waqt ka snapshot.
    result: Mapped[dict] = mapped_column(JSON)
    total_estimated: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    # Share link ka token; khaali ho to plan sirf owner ko nazar aata hai.
    share_token: Mapped[str | None] = mapped_column(
        String(48), unique=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), onupdate=func.now()
    )

    user: Mapped[User] = relationship()
    destination: Mapped[Destination | None] = relationship()

    __table_args__ = (Index("ix_trips_user_created", "user_id", "created_at"),)


# ---------- Community: reviews, favourites, notifications ----------
# Module 8: Community (reviews/favourites) aur Notifications.
# Review sirf login wala user likhta hai aur pehle moderator ki nazar se
# guzarta hai (pending -> approved/rejected) — bilkul road report wali
# soch, taake platform par farzi ya na-munasib review khud se publish na
# ho jaye. Rating ka average sirf approved reviews se banta hai; review
# hi na ho to average khaali rehta hai, andaze ki rating nahi banti.
#
# Favourite woh jagah/hotel hai jo user ne dil wale button se save kiya.
# Advisory publish ho to unhi users ko khabar jati hai jinhon ne us ilaqay
# ki jagah save ki hui hai — har kisi ko har elaan nahi bheja jata.
#
# Notification sirf app ke andar hai (in-app). Email/SMS/WhatsApp Phase 2
# ki baat hai; platform woh dawa nahi karta jo woh karta nahi.

REVIEW_STATUSES = ("pending", "approved", "rejected")
NOTIFICATION_TYPES = (
    "booking_decided",
    "transport_decided",
    "report_moderated",
    "advisory_published",
    "review_moderated",
)


class Review(Base):
    """Ek user ka ek jagah ya ek hotel par review.

    destination_id aur hotel_id mein se bilkul ek bhara hota hai — ye
    pabandi database mein bhi hai, sirf API par bharosa nahi. Ek user ek
    jagah par ek hi review de sakta hai; raaye badle to wahi review edit
    hota hai aur dobara moderation se guzarta hai.
    """

    __tablename__ = "reviews"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    destination_id: Mapped[int | None] = mapped_column(
        ForeignKey("destinations.id"), index=True
    )
    hotel_id: Mapped[int | None] = mapped_column(ForeignKey("hotels.id"), index=True)
    rating: Mapped[int] = mapped_column(Integer)  # 1 se 5 sitaare
    title: Mapped[str | None] = mapped_column(String(120))
    body: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(
        String(12), default="pending", server_default="pending", index=True
    )  # pending / approved / rejected
    moderator_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    moderated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rejection_reason: Mapped[str | None] = mapped_column(String(300))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), onupdate=func.now()
    )

    user: Mapped[User] = relationship(foreign_keys=[user_id])
    destination: Mapped[Destination | None] = relationship()
    hotel: Mapped[Hotel | None] = relationship()

    __table_args__ = (
        CheckConstraint(
            "(destination_id IS NULL) <> (hotel_id IS NULL)",
            name="ck_reviews_one_target",
        ),
        CheckConstraint("rating >= 1 AND rating <= 5", name="ck_reviews_rating"),
        Index(
            "uq_reviews_user_destination",
            "user_id",
            "destination_id",
            unique=True,
            sqlite_where=text("destination_id IS NOT NULL"),
            postgresql_where=text("destination_id IS NOT NULL"),
        ),
        Index(
            "uq_reviews_user_hotel",
            "user_id",
            "hotel_id",
            unique=True,
            sqlite_where=text("hotel_id IS NOT NULL"),
            postgresql_where=text("hotel_id IS NOT NULL"),
        ),
        Index("ix_reviews_destination_status", "destination_id", "status"),
        Index("ix_reviews_hotel_status", "hotel_id", "status"),
        Index("ix_reviews_status_created", "status", "created_at"),
    )


class Favourite(Base):
    """User ki save ki hui jagah ya hotel (dil wala button).

    Review ki tarah yahan bhi bilkul ek target hota hai, aur ek user ek
    jagah ko ek hi dafa save kar sakta hai.
    """

    __tablename__ = "favourites"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    destination_id: Mapped[int | None] = mapped_column(
        ForeignKey("destinations.id"), index=True
    )
    hotel_id: Mapped[int | None] = mapped_column(ForeignKey("hotels.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    user: Mapped[User] = relationship()
    destination: Mapped[Destination | None] = relationship()
    hotel: Mapped[Hotel | None] = relationship()

    __table_args__ = (
        CheckConstraint(
            "(destination_id IS NULL) <> (hotel_id IS NULL)",
            name="ck_favourites_one_target",
        ),
        Index(
            "uq_favourites_user_destination",
            "user_id",
            "destination_id",
            unique=True,
            sqlite_where=text("destination_id IS NOT NULL"),
            postgresql_where=text("destination_id IS NOT NULL"),
        ),
        Index(
            "uq_favourites_user_hotel",
            "user_id",
            "hotel_id",
            unique=True,
            sqlite_where=text("hotel_id IS NOT NULL"),
            postgresql_where=text("hotel_id IS NOT NULL"),
        ),
    )


class Notification(Base):
    """App ke andar ki khabar: booking ka faisla, advisory, waghera.

    link woh page hai jahan user tap karke jayega (masalan /account ya
    /advisories). is_read se bell par ginti banti hai. Khabar sirf asal
    waqia par banti hai — koi farzi "welcome" ya marketing nahi.
    """

    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    type: Mapped[str] = mapped_column(String(30), index=True)
    title: Mapped[str] = mapped_column(String(180))
    body: Mapped[str] = mapped_column(Text)
    link: Mapped[str | None] = mapped_column(String(300))
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    user: Mapped[User] = relationship()

    __table_args__ = (
        Index("ix_notifications_user_read_created", "user_id", "is_read", "created_at"),
    )
