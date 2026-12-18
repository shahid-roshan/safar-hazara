"""Module 8 (Community + Map + Hardening) ke tests.

Reviews ki moderation aur rating ka asal hisaab, favourites ki ownership,
notifications ka asal waqia par banna (booking faisla, advisory scope),
map layers ki shakal, audit log ki RBAC, security headers aur purani
database par additive migration — sab yahan check hota hai.
"""

from datetime import date, timedelta

import pytest
from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from auth import login_limiter, refresh_limiter, register_limiter
from community import favourite_limiter, review_limiter
from database import Base
from main import hash_password, migrate_columns, EMERGENCY_NEW_COLUMNS
from models import (
    AuditLog,
    Destination,
    District,
    Division,
    EmergencyContact,
    Favourite,
    Hotel,
    Notification,
    Review,
    Role,
    User,
)

PASSWORD = "test-password-123"
TODAY = date.today()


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


def make_hotel(db_session, name="Test Hotel", **fields):
    fields.setdefault("price_min", 5000)
    fields.setdefault("price_max", 10000)
    hotel = Hotel(destination_id=1, name=name, **fields)
    db_session.add(hotel)
    db_session.commit()
    db_session.refresh(hotel)
    return hotel


@pytest.fixture(autouse=True)
def clear_limiters():
    for limiter in (review_limiter, favourite_limiter, login_limiter,
                    register_limiter, refresh_limiter):
        limiter._attempts.clear()
    yield
    for limiter in (review_limiter, favourite_limiter, login_limiter,
                    register_limiter, refresh_limiter):
        limiter._attempts.clear()


def write_review(client, headers, slug="naran", rating=5, body="Bohat khoobsurat jagah hai, safar yaadgar raha."):
    return client.post(
        f"/destinations/{slug}/reviews",
        json={"rating": rating, "title": "Zabardast", "body": body},
        headers=headers,
    )


# ---------- Reviews ----------

def test_review_needs_login_and_starts_pending(client, db_session):
    assert write_review(client, {}).status_code == 401
    make_user(db_session, "ali@test.pk")
    headers = header_for(client, "ali@test.pk")
    response = write_review(client, headers)
    assert response.status_code == 201, response.text
    assert response.json()["status"] == "pending"
    # Pending review public list aur rating mein nahi aata.
    public = client.get("/destinations/naran/reviews").json()
    assert public["reviews"] == []
    assert public["rating_average"] is None
    assert public["rating_count"] == 0
    # Likhne wala apna pending review dekh sakta hai.
    mine = client.get("/destinations/naran/reviews", headers=headers).json()
    assert mine["my_review"]["status"] == "pending"
    # Card par bhi farzi rating nahi.
    card = client.get("/destinations").json()[0]
    assert card["rating_average"] is None and card["rating_count"] == 0


def test_review_moderation_and_real_average(client, db_session):
    make_user(db_session, "ali@test.pk")
    make_user(db_session, "sara@test.pk")
    make_user(db_session, "mod@test.pk", role=Role.MODERATOR)
    ali = header_for(client, "ali@test.pk")
    sara = header_for(client, "sara@test.pk")
    mod = header_for(client, "mod@test.pk")

    first = write_review(client, ali, rating=5).json()
    second = write_review(client, sara, rating=3).json()

    # Tourist moderation nahi kar sakta.
    assert client.patch(
        f"/admin/reviews/{first['id']}", json={"status": "approved"}, headers=ali
    ).status_code == 403
    # Pending queue moderator ko milti hai.
    queue = client.get("/admin/reviews", headers=mod).json()
    assert {row["id"] for row in queue} == {first["id"], second["id"]}

    approved = client.patch(
        f"/admin/reviews/{first['id']}", json={"status": "approved"}, headers=mod
    )
    assert approved.status_code == 200
    # Reject ki wajah lazmi hai.
    assert client.patch(
        f"/admin/reviews/{second['id']}", json={"status": "rejected"}, headers=mod
    ).status_code == 422
    rejected = client.patch(
        f"/admin/reviews/{second['id']}",
        json={"status": "rejected", "reason": "Maloomat adhoori hai"},
        headers=mod,
    )
    assert rejected.status_code == 200

    public = client.get("/destinations/naran/reviews").json()
    assert public["rating_average"] == 5.0
    assert public["rating_count"] == 1
    assert len(public["reviews"]) == 1
    # Card par asal rating aati hai.
    card = client.get("/destinations").json()[0]
    assert card["rating_average"] == 5.0 and card["rating_count"] == 1
    # Dono likhne walon ko khabar mili.
    ali_notes = client.get("/auth/me/notifications", headers=ali).json()
    assert ali_notes["unread_count"] == 1
    assert ali_notes["notifications"][0]["type"] == "review_moderated"
    sara_notes = client.get("/auth/me/notifications", headers=sara).json()
    assert "adhoori" in sara_notes["notifications"][0]["body"]
    # Audit log mein dono faisle hain.
    actions = {row.action for row in db_session.scalars(select(AuditLog)).all()}
    assert {"review.approved", "review.rejected"} <= actions


def test_one_review_per_target_and_edit_remoderates(client, db_session):
    make_user(db_session, "ali@test.pk")
    make_user(db_session, "mod@test.pk", role=Role.MODERATOR)
    ali = header_for(client, "ali@test.pk")
    mod = header_for(client, "mod@test.pk")
    first = write_review(client, ali, rating=4).json()
    client.patch(
        f"/admin/reviews/{first['id']}", json={"status": "approved"}, headers=mod
    )
    # Dobara likhna naya review nahi banata, wahi edit hota hai aur
    # phir pending ho jata hai.
    edited = write_review(
        client, ali, rating=2, body="Is dafa tajurba pehle jaisa nahi raha, bheer bohat thi."
    )
    assert edited.status_code == 201
    assert edited.json()["id"] == first["id"]
    assert edited.json()["status"] == "pending"
    assert db_session.scalar(select(Review)) is not None
    assert len(db_session.scalars(select(Review)).all()) == 1
    public = client.get("/destinations/naran/reviews").json()
    assert public["rating_count"] == 0  # edit ke baad rating wapas khaali


def test_hotel_review_and_owner_cannot_review_own_hotel(client, db_session):
    owner = make_user(db_session, "owner@test.pk", role=Role.HOTEL_OWNER)
    make_user(db_session, "ali@test.pk")
    hotel = make_hotel(db_session, owner_id=owner.id)
    owner_headers = header_for(client, "owner@test.pk")
    ali = header_for(client, "ali@test.pk")
    payload = {"rating": 5, "body": "Kamra saaf tha aur khana bhi acha tha."}
    assert client.post(
        f"/hotels/{hotel.id}/reviews", json=payload, headers=owner_headers
    ).status_code == 403
    response = client.post(
        f"/hotels/{hotel.id}/reviews", json=payload, headers=ali
    )
    assert response.status_code == 201
    assert response.json()["hotel_name"] == "Test Hotel"
    # Ghalat rating reject hoti hai.
    assert client.post(
        f"/hotels/{hotel.id}/reviews",
        json={"rating": 6, "body": "x" * 20},
        headers=ali,
    ).status_code == 422


def test_delete_review_only_owner(client, db_session):
    make_user(db_session, "ali@test.pk")
    make_user(db_session, "sara@test.pk")
    ali = header_for(client, "ali@test.pk")
    sara = header_for(client, "sara@test.pk")
    review = write_review(client, ali).json()
    assert client.delete(f"/reviews/{review['id']}", headers=sara).status_code == 404
    assert client.delete(f"/reviews/{review['id']}", headers=ali).status_code == 204


# ---------- Favourites ----------

def test_favourite_toggle_and_ownership(client, db_session):
    make_user(db_session, "ali@test.pk")
    make_user(db_session, "sara@test.pk")
    ali = header_for(client, "ali@test.pk")
    sara = header_for(client, "sara@test.pk")
    hotel = make_hotel(db_session)

    saved = client.post(
        "/auth/me/favourites/toggle", json={"destination_id": 1}, headers=ali
    )
    assert saved.json()["saved"] is True
    client.post(
        "/auth/me/favourites/toggle", json={"hotel_id": hotel.id}, headers=ali
    )
    mine = client.get("/auth/me/favourites", headers=ali).json()
    assert {row["destination_name"] or row["hotel_name"] for row in mine} == {
        "Naran", "Test Hotel"
    }
    # Dusre user ki list khaali hai.
    assert client.get("/auth/me/favourites", headers=sara).json() == []
    # Dobara toggle hatata hai.
    removed = client.post(
        "/auth/me/favourites/toggle", json={"destination_id": 1}, headers=ali
    )
    assert removed.json()["saved"] is False
    # Dono target ya koi bhi nahi — 422.
    assert client.post(
        "/auth/me/favourites/toggle",
        json={"destination_id": 1, "hotel_id": hotel.id},
        headers=ali,
    ).status_code == 422
    assert client.post(
        "/auth/me/favourites/toggle", json={}, headers=ali
    ).status_code == 422
    assert client.post(
        "/auth/me/favourites/toggle", json={"destination_id": 999}, headers=ali
    ).status_code == 404
    assert client.get("/auth/me/favourites").status_code == 401


def test_favourite_merge_on_login(client, db_session):
    make_user(db_session, "ali@test.pk")
    ali = header_for(client, "ali@test.pk")
    hotel = make_hotel(db_session)
    client.post(
        "/auth/me/favourites/toggle", json={"destination_id": 1}, headers=ali
    )
    merged = client.post(
        "/auth/me/favourites/merge",
        json={"destination_ids": [1, 999], "hotel_ids": [hotel.id]},
        headers=ali,
    )
    assert merged.status_code == 200
    # Duplicate nahi banta, ghalat id chup chaap chhoot jati hai.
    assert len(merged.json()) == 2
    assert len(db_session.scalars(select(Favourite)).all()) == 2


# ---------- Notifications: asal waqia par ----------

def test_booking_decision_notifies_requester(client, db_session):
    make_user(db_session, "ali@test.pk")
    make_user(db_session, "admin@test.pk", role=Role.SUPER_ADMIN)
    ali = header_for(client, "ali@test.pk")
    admin = header_for(client, "admin@test.pk")
    hotel = make_hotel(db_session)
    payload = {
        "guest_name": "Ali Raza",
        "guest_phone": "0341-1234567",
        "check_in": (TODAY + timedelta(days=7)).isoformat(),
        "check_out": (TODAY + timedelta(days=9)).isoformat(),
        "guests": 2,
        "rooms_requested": 1,
    }
    booking = client.post(
        f"/hotels/{hotel.id}/booking-requests", json=payload, headers=ali
    ).json()
    decided = client.patch(
        f"/admin/booking-requests/{booking['id']}",
        json={"status": "confirmed", "note": "Kamra tayyar hoga"},
        headers=admin,
    )
    assert decided.status_code == 200, decided.text
    notes = client.get("/auth/me/notifications", headers=ali).json()
    assert notes["unread_count"] == 1
    note = notes["notifications"][0]
    assert note["type"] == "booking_decided"
    assert "confirm" in note["title"]
    assert "Kamra tayyar hoga" in note["body"]
    # Parha hua nishan lagta hai, ginti ghat jati hai.
    read = client.patch(
        f"/auth/me/notifications/{note['id']}/read", headers=ali
    )
    assert read.json()["is_read"] is True
    assert client.get(
        "/auth/me/notifications/unread-count", headers=ali
    ).json() == {"unread_count": 0}


def test_guest_booking_with_account_email_does_not_notify(client, db_session):
    # Guest kisi aur ka email likh sakta hai, is liye guest booking ki
    # khabar us email wale account ko NAHI jati — sirf login wale
    # user ko apni booking ki khabar milti hai.
    make_user(db_session, "ali@test.pk")
    make_user(db_session, "admin@test.pk", role=Role.SUPER_ADMIN)
    ali = header_for(client, "ali@test.pk")
    admin = header_for(client, "admin@test.pk")
    hotel = make_hotel(db_session)
    payload = {
        "guest_name": "Ali Raza",
        "guest_phone": "0341-1234567",
        "guest_email": "ali@test.pk",
        "check_in": (TODAY + timedelta(days=7)).isoformat(),
        "check_out": (TODAY + timedelta(days=9)).isoformat(),
        "guests": 2,
        "rooms_requested": 1,
    }
    booking = client.post(
        f"/hotels/{hotel.id}/booking-requests", json=payload
    ).json()
    client.patch(
        f"/admin/booking-requests/{booking['id']}",
        json={"status": "rejected"},
        headers=admin,
    )
    notes = client.get("/auth/me/notifications", headers=ali).json()
    assert notes["unread_count"] == 0


def test_advisory_notifies_only_scoped_favouriters(client, db_session):
    # Geography: Naran Mansehra district mein hai.
    from models import Country, Province

    country = Country(name="Pakistan", slug="pakistan", code="PK")
    db_session.add(country)
    db_session.flush()
    province = Province(country_id=country.id, name="KP", slug="kp")
    db_session.add(province)
    db_session.flush()
    division = Division(province_id=province.id, name="Hazara", slug="hazara")
    db_session.add(division)
    db_session.flush()
    district = District(division_id=division.id, name="Mansehra", slug="mansehra")
    db_session.add(district)
    db_session.flush()
    naran = db_session.get(Destination, 1)
    naran.district_id = district.id
    other = Destination(
        name="Shogran", slug="shogran", description="Test",
        latitude=34.6, longitude=73.4,
    )
    db_session.add(other)
    db_session.commit()

    ali = make_user(db_session, "ali@test.pk")      # Naran save kiya
    sara = make_user(db_session, "sara@test.pk")    # Shogran save kiya
    make_user(db_session, "admin@test.pk", role=Role.SUPER_ADMIN)
    db_session.add_all([
        Favourite(user_id=ali.id, destination_id=1),
        Favourite(user_id=sara.id, destination_id=other.id),
    ])
    db_session.commit()
    admin = header_for(client, "admin@test.pk")

    created = client.post(
        "/admin/advisories",
        json={
            "title": "Naran road par barf ki khabar",
            "body": "Kaghan se aage barf hai, jeep ke baghair safar na karein.",
            "advisory_type": "weather",
            "severity": "warning",
            "destination_id": 1,
            "status": "draft",
        },
        headers=admin,
    )
    assert created.status_code == 201, created.text
    # Draft par koi khabar nahi.
    assert db_session.scalars(select(Notification)).all() == []
    published = client.patch(
        f"/admin/advisories/{created.json()['id']}/publish", headers=admin
    )
    assert published.status_code == 200
    notes = db_session.scalars(select(Notification)).all()
    assert len(notes) == 1
    assert notes[0].user_id == ali.id
    assert notes[0].type == "advisory_published"
    # Dobara publish par dobara khabar nahi jati.
    client.patch(f"/admin/advisories/{created.json()['id']}/publish", headers=admin)
    assert len(db_session.scalars(select(Notification)).all()) == 1


def test_notifications_are_private(client, db_session):
    ali = make_user(db_session, "ali@test.pk")
    make_user(db_session, "sara@test.pk")
    db_session.add(
        Notification(user_id=ali.id, type="booking_decided",
                     title="Test", body="Test body", link="/account")
    )
    db_session.commit()
    note = db_session.scalar(select(Notification))
    sara = header_for(client, "sara@test.pk")
    assert client.patch(
        f"/auth/me/notifications/{note.id}/read", headers=sara
    ).status_code == 404
    assert client.get("/auth/me/notifications", headers=sara).json()["notifications"] == []
    ali_headers = header_for(client, "ali@test.pk")
    marked = client.post("/auth/me/notifications/read-all", headers=ali_headers)
    assert marked.json() == {"marked_read": 1, "unread_count": 0}


# ---------- Map layers ----------

def test_map_layers_shape_and_honest_coordinates(client, db_session):
    make_hotel(db_session)  # apne coordinates nahi hain
    make_hotel(db_session, name="Pin Hotel", latitude=34.91, longitude=73.65)
    db_session.add(
        EmergencyContact(
            category="rescue", name="Rescue 1122", phone="1122",
            status="published", sort_order=1,
        )
    )
    db_session.commit()
    response = client.get("/map/layers")
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "public, max-age=60"
    data = response.json()
    assert data["destinations"][0]["slug"] == "naran"
    assert data["destinations"][0]["rating_average"] is None
    by_name = {row["name"]: row for row in data["hotels"]}
    # Coordinates na hon to destination ki jagah, approximate saaf likha.
    assert by_name["Test Hotel"]["approximate"] is True
    assert by_name["Test Hotel"]["latitude"] == 34.9
    assert by_name["Pin Hotel"]["approximate"] is False
    assert data["road_segments"] == []
    emergency = data["emergency"][0]
    assert emergency["phone"] == "1122"
    assert emergency["latitude"] is None  # qaumi number ka pin nahi banta


# ---------- Audit log ----------

def test_audit_logs_super_admin_only_with_filters(client, db_session):
    make_user(db_session, "admin@test.pk", role=Role.SUPER_ADMIN)
    make_user(db_session, "mod@test.pk", role=Role.MODERATOR)
    make_user(db_session, "ali@test.pk")
    admin = header_for(client, "admin@test.pk")
    mod = header_for(client, "mod@test.pk")
    ali = header_for(client, "ali@test.pk")
    # Ek asal audit entry banayein: review approve.
    review = write_review(client, ali).json()
    client.patch(
        f"/admin/reviews/{review['id']}", json={"status": "approved"}, headers=mod
    )
    assert client.get("/admin/audit-logs", headers=mod).status_code == 403
    assert client.get("/admin/audit-logs", headers=ali).status_code == 403
    assert client.get("/admin/audit-logs").status_code == 401
    logs = client.get("/admin/audit-logs", headers=admin).json()
    assert logs["total"] >= 1
    entry = logs["items"][0]
    assert entry["action"] == "review.approved"
    assert entry["actor_email"] == "mod@test.pk"
    filtered = client.get(
        "/admin/audit-logs", params={"action": "review.rejected"}, headers=admin
    ).json()
    assert filtered["total"] == 0


# ---------- Hardening ----------

def test_security_headers_and_error_shape(client, db_session):
    response = client.get("/")
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert "frame-ancestors" in response.headers["Content-Security-Policy"]
    assert response.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
    # 404 bhi wohi shakal: {"detail": "..."}
    missing = client.get("/destinations/na-maujood")
    assert missing.status_code == 404
    assert isinstance(missing.json()["detail"], str)
    # Validation ghalti bhi saada jumla, list nahi.
    bad = client.post("/auth/register", json={"name": "A"})
    assert bad.status_code == 422
    assert isinstance(bad.json()["detail"], str)


def test_oversized_request_rejected(client, db_session):
    response = client.post(
        "/auth/login",
        content=b"x" * 1_000_001,
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 413


def test_stats_has_real_aggregates(client, db_session):
    make_user(db_session, "admin@test.pk", role=Role.SUPER_ADMIN)
    admin = header_for(client, "admin@test.pk")
    stats = client.get("/admin/stats", headers=admin).json()
    assert stats["users_by_role"]["super_admin"] == 1
    assert stats["pending_reviews"] == 0
    assert isinstance(stats["destinations_by_district"], list)
    assert isinstance(stats["booking_requests_by_status"], dict)


# ---------- Purani database par additive migration ----------

def test_old_schema_gets_new_tables_and_columns():
    """Purani (Module 7 tak ki) database: nayi tables banti hain,
    emergency_contacts mein coordinates judte hain, purana data rehta hai."""
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    with engine.begin() as connection:
        # Module 7 tak ki emergency_contacts shakal (coordinates ke baghair).
        connection.execute(text(
            "CREATE TABLE emergency_contacts ("
            "id INTEGER PRIMARY KEY, category VARCHAR(20), name VARCHAR(150), "
            "phone VARCHAR(30), whatsapp VARCHAR(30), district_id INTEGER, "
            "destination_id INTEGER, address VARCHAR(300), notes TEXT, "
            "is_24h BOOLEAN DEFAULT 0, sort_order INTEGER DEFAULT 0, "
            "status VARCHAR(12) DEFAULT 'published', created_at TIMESTAMP, "
            "updated_at TIMESTAMP, deleted_at TIMESTAMP)"
        ))
        connection.execute(text(
            "INSERT INTO emergency_contacts (category, name, phone) "
            "VALUES ('rescue', 'Rescue 1122', '1122')"
        ))
    Base.metadata.create_all(engine)
    migrate_columns("emergency_contacts", EMERGENCY_NEW_COLUMNS, bind=engine)
    tables = set(inspect(engine).get_table_names())
    assert {"reviews", "favourites", "notifications"} <= tables
    columns = {c["name"] for c in inspect(engine).get_columns("emergency_contacts")}
    assert {"latitude", "longitude"} <= columns
    session = sessionmaker(bind=engine)()
    contact = session.scalar(select(EmergencyContact))
    assert contact.name == "Rescue 1122"
    assert contact.latitude is None
    session.close()
