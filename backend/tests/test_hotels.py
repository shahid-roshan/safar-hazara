"""Module 4 (Hotels + Rooms + Booking Requests) ke tests.

Directory ke filters, kamray, booking request ki validation, guest aur
login wale ki request, owner ki isolation (ek owner dusre ke hotel ko
haath nahi laga sakta), admin verification, faisle ki tabdeeliyan, rate
limit aur purani hotel list ki shakal — sab yahan check hota hai.
"""

from datetime import timedelta

import pytest
from sqlalchemy import select

from validation import pk_today
from hotels import booking_limiter, ensure_hotels
from main import hash_password
from models import AuditLog, Destination, District, Division, Hotel, HotelRoom, Role, User

PASSWORD = "test-password-1"
TODAY = pk_today()  # server Pakistan ki tareekh se naapta hai


def make_user(db_session, email, role=Role.TOURIST, name="Test User"):
    user = User(
        name=name,
        email=email,
        password_hash=hash_password(PASSWORD),
        role=role.value,
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


def header_for(client, email):
    response = client.post(
        "/auth/login", json={"email": email, "password": PASSWORD}
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def make_hotel(db_session, destination_id=1, name="Test Hotel", **fields):
    fields.setdefault("price_min", 5000)
    fields.setdefault("price_max", 10000)
    hotel = Hotel(
        destination_id=destination_id,
        name=name,
        description="Test hotel",
        services="WiFi, Parking",
        **fields,
    )
    db_session.add(hotel)
    db_session.commit()
    db_session.refresh(hotel)
    return hotel


def booking_payload(**overrides):
    payload = {
        "guest_name": "Ali Raza",
        "guest_phone": "0341-1234567",
        "check_in": (TODAY + timedelta(days=7)).isoformat(),
        "check_out": (TODAY + timedelta(days=9)).isoformat(),
        "guests": 2,
        "rooms_requested": 1,
    }
    payload.update(overrides)
    return payload


@pytest.fixture(autouse=True)
def clear_booking_limiter():
    booking_limiter._attempts.clear()
    yield
    booking_limiter._attempts.clear()


# ---------- Public directory ----------

def test_hotel_list_keeps_legacy_shape_and_adds_new_fields(client, db_session):
    make_hotel(db_session, name="Heritage Huts Naran", hotel_type="hut",
               verification_status="verified")
    response = client.get("/hotels")
    assert response.status_code == 200
    assert response.headers["X-Total-Count"] == "1"
    hotel = response.json()[0]
    # Purane fields bilkul waisay hi (purana frontend tootta nahi).
    for field in ("id", "destination_id", "name", "description", "price_min",
                  "price_max", "services", "phone", "image_url"):
        assert field in hotel
    assert hotel["hotel_type"] == "hut"
    assert hotel["is_verified"] is True
    assert hotel["destination"]["slug"] == "naran"


def test_hotel_filters(client, db_session):
    make_hotel(db_session, name="Sasta Hotel", price_min=3000, price_max=6000)
    make_hotel(db_session, name="Mehenga Resort", price_min=15000, price_max=30000,
               hotel_type="resort", verification_status="verified")
    make_hotel(db_session, name="Draft Hotel", status="draft")

    assert [h["name"] for h in client.get("/hotels").json()] == [
        "Mehenga Resort",  # verified pehle (recommended)
        "Sasta Hotel",
    ]  # draft public ko nazar nahi aata
    assert len(client.get("/hotels", params={"verified": True}).json()) == 1
    assert len(client.get("/hotels", params={"hotel_type": "resort"}).json()) == 1
    assert [h["name"] for h in client.get(
        "/hotels", params={"max_price": 4000}).json()] == ["Sasta Hotel"]
    assert [h["name"] for h in client.get(
        "/hotels", params={"search": "mehenga"}).json()] == ["Mehenga Resort"]
    assert [h["name"] for h in client.get(
        "/hotels", params={"sort": "price_low"}).json()] == [
        "Sasta Hotel", "Mehenga Resort"]
    assert len(client.get("/hotels", params={"destination": "naran"}).json()) == 2
    assert len(client.get("/hotels", params={"destination_id": 1}).json()) == 2
    page = client.get("/hotels", params={"limit": 1, "offset": 1})
    assert len(page.json()) == 1 and page.headers["X-Total-Count"] == "2"


def test_hotel_filter_by_district(client, db_session):
    division = Division(province_id=1, name="Hazara", slug="hazara-division")
    # Province ki row lazmi nahi; FK SQLite tests mein enforce nahi hoti,
    # lekin asal tartib ke liye district ko division se jodte hain.
    from models import Country, Province

    country = Country(name="Pakistan", slug="pakistan", code="PK")
    db_session.add(country)
    db_session.flush()
    province = Province(country_id=country.id, name="KP", slug="kp")
    db_session.add(province)
    db_session.flush()
    division.province_id = province.id
    db_session.add(division)
    db_session.flush()
    district = District(division_id=division.id, name="Mansehra", slug="mansehra")
    db_session.add(district)
    db_session.commit()
    naran = db_session.scalar(select(Destination).where(Destination.slug == "naran"))
    naran.district_id = district.id
    db_session.commit()
    make_hotel(db_session)
    assert len(client.get("/hotels", params={"district": "mansehra"}).json()) == 1
    assert len(client.get("/hotels", params={"district": "abbottabad"}).json()) == 0
    hotel = client.get("/hotels").json()[0]
    assert hotel["district"]["slug"] == "mansehra"


def test_hotel_detail_includes_rooms_and_destination_image(client, db_session):
    naran = db_session.scalar(select(Destination).where(Destination.slug == "naran"))
    naran.image_url = "/naran.jpg"
    db_session.commit()
    hotel = make_hotel(db_session)
    db_session.add(HotelRoom(hotel_id=hotel.id, name="Family Room",
                             capacity_adults=4, price_normal=9000))
    db_session.add(HotelRoom(hotel_id=hotel.id, name="Draft Room",
                             price_normal=1000, status="draft"))
    db_session.commit()

    body = client.get(f"/hotels/{hotel.id}").json()
    assert [room["name"] for room in body["rooms"]] == ["Family Room"]
    assert body["image_url"] == "/naran.jpg"
    assert body["image_is_destination"] is True
    assert client.get("/hotels/9999").status_code == 404


def test_ensure_hotels_marks_curated_and_seeds_indicative_room(db_session):
    hotel = make_hotel(db_session, name="Heritage Huts Naran",
                       price_min=10000, price_max=20000)
    other = make_hotel(db_session, name="Koi Aur Hotel")
    ensure_hotels(db_session)
    ensure_hotels(db_session)  # dobara chalane par kuch dobara nahi banta
    db_session.refresh(hotel)
    db_session.refresh(other)
    assert hotel.hotel_type == "hut"
    assert hotel.verification_status == "verified"
    rooms = db_session.scalars(
        select(HotelRoom).where(HotelRoom.hotel_id == hotel.id)).all()
    assert len(rooms) == 1
    assert rooms[0].is_indicative is True
    assert rooms[0].price_normal == 10000 and rooms[0].price_peak == 20000
    # Jo curated nahi, usay andaze se badge ya kamra nahi milta.
    assert other.verification_status == "unverified"


# ---------- Booking requests ----------

def test_guest_booking_request_with_estimate(client, db_session):
    hotel = make_hotel(db_session)
    room = HotelRoom(hotel_id=hotel.id, name="Standard Room",
                     capacity_adults=2, capacity_children=1, price_normal=6000)
    db_session.add(room)
    db_session.commit()

    response = client.post(
        f"/hotels/{hotel.id}/booking-requests",
        json=booking_payload(room_id=room.id, guests=5),
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "pending"
    assert body["nights"] == 2
    assert body["price_per_night"] == 6000
    assert body["estimated_total"] == 12000
    # Mehman gunjaish se zyada: request rukti nahi, note aa jata hai.
    assert body["capacity_note"]


def test_booking_validation(client, db_session):
    hotel = make_hotel(db_session)
    url = f"/hotels/{hotel.id}/booking-requests"
    past = booking_payload(check_in=(TODAY - timedelta(days=1)).isoformat())
    assert client.post(url, json=past).status_code == 422
    backwards = booking_payload(
        check_out=(TODAY + timedelta(days=7)).isoformat())
    assert client.post(url, json=backwards).status_code == 422
    bad_phone = booking_payload(guest_phone="abc")
    assert client.post(url, json=bad_phone).status_code == 422
    too_many = booking_payload(guests=99)
    assert client.post(url, json=too_many).status_code == 422
    other_room = HotelRoom(hotel_id=make_hotel(db_session, name="Dusra").id,
                           name="Room", price_normal=1000)
    db_session.add(other_room)
    db_session.commit()
    wrong_room = booking_payload(room_id=other_room.id)
    assert client.post(url, json=wrong_room).status_code == 404
    draft = make_hotel(db_session, name="Draft", status="draft")
    assert client.post(
        f"/hotels/{draft.id}/booking-requests", json=booking_payload()
    ).status_code == 404


def test_logged_in_tourist_sees_and_cancels_own_requests(client, db_session):
    make_user(db_session, "tourist@test.com")
    header = header_for(client, "tourist@test.com")
    hotel = make_hotel(db_session)
    created = client.post(
        f"/hotels/{hotel.id}/booking-requests",
        json=booking_payload(), headers=header,
    )
    assert created.status_code == 201
    booking_id = created.json()["id"]
    # Guest ki request account mein nazar nahi aati.
    client.post(f"/hotels/{hotel.id}/booking-requests", json=booking_payload())

    mine = client.get("/auth/me/booking-requests", headers=header).json()
    assert [b["id"] for b in mine] == [booking_id]
    cancelled = client.patch(
        f"/auth/me/booking-requests/{booking_id}", headers=header)
    assert cancelled.json()["status"] == "cancelled"
    # Cancel shuda dobara cancel nahi hoti.
    again = client.patch(
        f"/auth/me/booking-requests/{booking_id}", headers=header)
    assert again.status_code == 400
    assert client.get("/auth/me/booking-requests").status_code == 401


def test_booking_rate_limit(client, db_session):
    hotel = make_hotel(db_session)
    url = f"/hotels/{hotel.id}/booking-requests"
    for _ in range(20):
        assert client.post(url, json=booking_payload()).status_code == 201
    assert client.post(url, json=booking_payload()).status_code == 429


# ---------- Owner isolation ----------

@pytest.fixture
def two_owners(client, db_session):
    owner_a = make_user(db_session, "owner-a@test.com", Role.HOTEL_OWNER, "Owner A")
    owner_b = make_user(db_session, "owner-b@test.com", Role.HOTEL_OWNER, "Owner B")
    hotel_a = make_hotel(db_session, name="Hotel A", owner_id=owner_a.id,
                         verification_status="verified")
    hotel_b = make_hotel(db_session, name="Hotel B", owner_id=owner_b.id,
                         verification_status="verified")
    return {
        "a": header_for(client, "owner-a@test.com"),
        "b": header_for(client, "owner-b@test.com"),
        "hotel_a": hotel_a,
        "hotel_b": hotel_b,
    }


def test_owner_sees_only_own_hotels_and_requests(client, two_owners):
    client.post(f"/hotels/{two_owners['hotel_a'].id}/booking-requests",
                json=booking_payload())
    client.post(f"/hotels/{two_owners['hotel_b'].id}/booking-requests",
                json=booking_payload(guest_name="Dusra Mehman"))

    mine = client.get("/owner/hotels", headers=two_owners["a"]).json()
    assert [h["name"] for h in mine] == ["Hotel A"]
    requests = client.get("/owner/booking-requests", headers=two_owners["a"]).json()
    assert [r["hotel_name"] for r in requests] == ["Hotel A"]


def test_owner_cannot_touch_other_owners_hotel_room_or_booking(client, two_owners, db_session):
    room_b = HotelRoom(hotel_id=two_owners["hotel_b"].id, name="Room B",
                       price_normal=7000)
    db_session.add(room_b)
    db_session.commit()
    booking_b = client.post(
        f"/hotels/{two_owners['hotel_b'].id}/booking-requests",
        json=booking_payload()).json()

    header = two_owners["a"]
    hotel_b_id = two_owners["hotel_b"].id
    update = {
        "destination_id": 1, "name": "Qabza Hotel",
        "price_min": 1, "price_max": 2,
    }
    assert client.put(f"/owner/hotels/{hotel_b_id}", json=update,
                      headers=header).status_code == 404
    assert client.post(f"/owner/hotels/{hotel_b_id}/rooms",
                       json={"name": "Room", "price_normal": 100},
                       headers=header).status_code == 404
    assert client.put(f"/owner/hotels/{hotel_b_id}/rooms/{room_b.id}",
                      json={"name": "Room", "price_normal": 100},
                      headers=header).status_code == 404
    assert client.delete(f"/owner/hotels/{hotel_b_id}/rooms/{room_b.id}",
                         headers=header).status_code == 404
    assert client.patch(f"/owner/booking-requests/{booking_b['id']}",
                        json={"status": "confirmed"},
                        headers=header).status_code == 404


def test_owner_new_hotel_starts_draft_pending_and_cannot_self_verify(client, db_session):
    make_user(db_session, "owner@test.com", Role.HOTEL_OWNER)
    header = header_for(client, "owner@test.com")
    response = client.post(
        "/owner/hotels",
        json={
            "destination_id": 1, "name": "Mera Guest House",
            "price_min": 4000, "price_max": 8000, "hotel_type": "guest_house",
            # Owner khud ko verified/published karne ki koshish kare to bhi nahi.
            "verification_status": "verified", "status": "published",
        },
        headers=header,
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "draft"
    assert body["verification_status"] == "pending"
    assert client.get("/hotels").json() == []  # public ko nazar nahi aata


def test_owner_manages_rooms_and_decides_booking(client, two_owners):
    header = two_owners["a"]
    hotel_id = two_owners["hotel_a"].id
    room = client.post(
        f"/owner/hotels/{hotel_id}/rooms",
        json={"name": "Family Room", "capacity_adults": 4, "price_normal": 9000},
        headers=header,
    )
    assert room.status_code == 201
    assert room.json()["is_indicative"] is False

    booking = client.post(
        f"/hotels/{hotel_id}/booking-requests", json=booking_payload()).json()
    confirmed = client.patch(
        f"/owner/booking-requests/{booking['id']}",
        json={"status": "confirmed", "note": "Kamra pakka, payment hotel par"},
        headers=header,
    )
    assert confirmed.json()["status"] == "confirmed"
    # Confirmed wapas rejected nahi hoti; sirf cancel ho sakti hai.
    invalid = client.patch(
        f"/owner/booking-requests/{booking['id']}",
        json={"status": "rejected"}, headers=header)
    assert invalid.status_code == 400
    cancelled = client.patch(
        f"/owner/booking-requests/{booking['id']}",
        json={"status": "cancelled"}, headers=header)
    assert cancelled.json()["status"] == "cancelled"


def test_owner_endpoints_need_hotel_owner_role(client, db_session):
    make_user(db_session, "tourist2@test.com")
    header = header_for(client, "tourist2@test.com")
    assert client.get("/owner/hotels", headers=header).status_code == 403
    assert client.get("/owner/hotels").status_code == 401


# ---------- Admin ----------

@pytest.fixture
def admin_header(client, db_session):
    make_user(db_session, "admin@test.com", Role.SUPER_ADMIN, "Admin")
    return header_for(client, "admin@test.com")


def test_admin_verification_publishes_owner_hotel(client, db_session, admin_header):
    owner = make_user(db_session, "owner3@test.com", Role.HOTEL_OWNER)
    hotel = make_hotel(db_session, name="Naya Hotel", owner_id=owner.id,
                       status="draft", verification_status="pending")
    response = client.patch(
        f"/admin/hotels/{hotel.id}/verification",
        json={"verification_status": "verified"}, headers=admin_header)
    assert response.status_code == 200
    assert response.json()["status"] == "published"
    assert response.json()["is_verified"] is True
    assert len(client.get("/hotels").json()) == 1
    audit = db_session.scalars(
        select(AuditLog).where(AuditLog.action == "hotel.verification_changed")
    ).all()
    assert len(audit) == 1


def test_admin_assigns_owner_only_to_hotel_owner_role(client, db_session, admin_header):
    tourist = make_user(db_session, "tourist3@test.com")
    owner = make_user(db_session, "owner4@test.com", Role.HOTEL_OWNER)
    payload = {"destination_id": 1, "name": "Assign Hotel",
               "price_min": 1000, "price_max": 2000}
    bad = client.post("/admin/hotels", json={**payload, "owner_id": tourist.id},
                      headers=admin_header)
    assert bad.status_code == 400
    good = client.post("/admin/hotels", json={**payload, "owner_id": owner.id},
                       headers=admin_header)
    assert good.status_code == 201
    assert good.json()["owner_email"] == "owner4@test.com"


def test_admin_old_form_update_keeps_new_fields(client, db_session, admin_header):
    hotel = make_hotel(db_session, hotel_type="resort",
                       verification_status="verified", whatsapp="0341-9999999")
    # Purana admin form sirf bunyadi fields bhejta hai.
    response = client.put(
        f"/admin/hotels/{hotel.id}",
        json={"destination_id": 1, "name": "Naya Naam", "price_min": 6000,
              "price_max": 12000},
        headers=admin_header,
    )
    assert response.status_code == 200
    body = response.json()
    assert body["name"] == "Naya Naam"
    assert body["hotel_type"] == "resort"
    assert body["verification_status"] == "verified"
    assert body["whatsapp"] == "0341-9999999"


def test_admin_soft_delete_and_booking_decision_audit(client, db_session, admin_header):
    hotel = make_hotel(db_session)
    booking = client.post(
        f"/hotels/{hotel.id}/booking-requests", json=booking_payload()).json()
    decided = client.patch(
        f"/admin/booking-requests/{booking['id']}",
        json={"status": "rejected", "note": "Kamray bharay hue hain"},
        headers=admin_header)
    assert decided.json()["status"] == "rejected"
    assert db_session.scalar(
        select(AuditLog).where(AuditLog.action == "booking.rejected")) is not None

    assert client.delete(f"/admin/hotels/{hotel.id}",
                         headers=admin_header).status_code == 204
    assert client.get("/hotels").json() == []
    # Record mehfooz hai (soft delete), booking history bhi.
    db_session.expire_all()
    assert db_session.get(Hotel, hotel.id).deleted_at is not None
    stats = client.get("/admin/stats", headers=admin_header).json()
    assert stats["hotels"] == 0 and stats["pending_bookings"] == 0


def test_admin_hotels_need_manager_role(client, db_session):
    make_user(db_session, "mod@test.com", Role.MODERATOR)
    header = header_for(client, "mod@test.com")
    assert client.get("/admin/hotels", headers=header).status_code == 403
    assert client.get("/admin/booking-requests", headers=header).status_code == 403


def test_old_hotels_table_migrates_without_losing_rows():
    """Live Neon par purani hotels table hai (Module 4 se pehle ki).

    Naye columns sirf ADD hone chahiyein, purani row mehfooz rehni
    chahiye, aur ensure_hotels usay verified + indicative room de.
    """
    from sqlalchemy import create_engine, text
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    from database import Base
    from main import HOTEL_NEW_COLUMNS, migrate_columns

    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    with engine.begin() as connection:
        connection.execute(text(
            "CREATE TABLE destinations (id INTEGER PRIMARY KEY, name VARCHAR(100), "
            "slug VARCHAR(100), description TEXT, latitude FLOAT, longitude FLOAT)"
        ))
        connection.execute(text(
            "INSERT INTO destinations VALUES (1, 'Naran', 'naran', 'Test', 34.9, 73.6)"
        ))
        # Module 4 se pehle wali hotels table, bilkul purani shakal mein.
        connection.execute(text(
            "CREATE TABLE hotels (id INTEGER PRIMARY KEY, destination_id INTEGER, "
            "name VARCHAR(150), description TEXT, price_min INTEGER, "
            "price_max INTEGER, services TEXT, phone VARCHAR(30), "
            "image_url VARCHAR(500), created_at TIMESTAMP)"
        ))
        connection.execute(text(
            "INSERT INTO hotels VALUES (1, 1, 'Heritage Huts Naran', 'Huts', "
            "10000, 20000, 'WiFi', NULL, NULL, CURRENT_TIMESTAMP)"
        ))

    migrate_columns("hotels", HOTEL_NEW_COLUMNS, bind=engine)
    Base.metadata.create_all(engine)  # hotel_rooms + booking_requests bante hain

    session = sessionmaker(bind=engine, autoflush=False)()
    ensure_hotels(session)
    hotel = session.get(Hotel, 1)
    assert hotel.name == "Heritage Huts Naran"
    assert hotel.price_min == 10000
    assert hotel.hotel_type == "hut"
    assert hotel.verification_status == "verified"
    assert hotel.status == "published"
    rooms = session.scalars(select(HotelRoom)).all()
    assert len(rooms) == 1 and rooms[0].is_indicative is True
    session.close()
