"""Module 5 (Transport Directory + Requests) ke tests.

Directory ke filters, fare guide ki seed (bina farzi operator ke),
request ki validation aur fare snapshot, guest/login wale ki request,
operator ki isolation (ek operator dusre ke profile/request ko haath
nahi laga sakta), khud ko verified karne ki rok, admin verification
aur audit, rate limit, role gates aur purani schema par nayi tables —
sab yahan check hota hai.
"""

from datetime import timedelta

import pytest
from sqlalchemy import create_engine, inspect, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from validation import pk_today
from database import Base
from main import hash_password
from models import (
    AuditLog,
    Destination,
    District,
    Division,
    Province,
    Country,
    Role,
    TransportFare,
    TransportOperator,
    TransportRequest,
    User,
)
from transport import FARE_GUIDE, ensure_transport, transport_limiter

PASSWORD = "test-password-123"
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


def make_operator(db_session, name="Naran Jeep Service", **fields):
    fields.setdefault("base_place", "Naran")
    fields.setdefault("base_destination_id", 1)
    operator = TransportOperator(name=name, **fields)
    db_session.add(operator)
    db_session.commit()
    db_session.refresh(operator)
    return operator


def make_fare(db_session, **fields):
    fields.setdefault("from_place", "Naran")
    fields.setdefault("to_place", "Lake Saif-ul-Malook")
    fields.setdefault("fare_min", 6000)
    fields.setdefault("fare_max", 10000)
    fare = TransportFare(**fields)
    db_session.add(fare)
    db_session.commit()
    db_session.refresh(fare)
    return fare


def request_payload(**overrides):
    payload = {
        "guest_name": "Ali Raza",
        "guest_phone": "0341-1234567",
        "from_place": "Naran",
        "to_place": "Lake Saif-ul-Malook",
        "travel_date": (TODAY + timedelta(days=7)).isoformat(),
        "passengers": 4,
    }
    payload.update(overrides)
    return payload


@pytest.fixture(autouse=True)
def clear_transport_limiter():
    transport_limiter._attempts.clear()
    yield
    transport_limiter._attempts.clear()


# ---------- Fare guide seed: farzi operator nahi, sirf kiraye ----------

def test_fare_guide_seeds_without_fake_operators(client, db_session):
    ensure_transport(db_session)
    fares = client.get("/transport/fares").json()
    assert len(fares) == len(FARE_GUIDE)
    assert all(f["operator_id"] is None for f in fares)
    assert all(f["is_indicative"] is True for f in fares)
    # Directory khaali hai jab tak asal operator register na kare.
    assert client.get("/transport/operators").json() == []
    # Naran destination se juday kiraye destination filter se milte hain.
    naran_fares = client.get("/transport/fares", params={"destination": "naran"}).json()
    assert {f["to_place"] for f in naran_fares} >= {"Lake Saif-ul-Malook", "Babusar Top"}


def test_fare_guide_seed_is_idempotent_and_keeps_admin_edits(client, db_session):
    ensure_transport(db_session)
    fare = db_session.scalar(
        select(TransportFare).where(TransportFare.to_place == "Lake Saif-ul-Malook")
    )
    fare.fare_min = 7000  # admin ne kiraya badla
    db_session.commit()
    ensure_transport(db_session)
    ensure_transport(db_session)
    fares = client.get("/transport/fares").json()
    assert len(fares) == len(FARE_GUIDE)  # dobara nahi bane
    saif = [f for f in fares if f["to_place"] == "Lake Saif-ul-Malook"][0]
    assert saif["fare_min"] == 7000  # admin ki tabdeeli mehfooz


def test_fare_guide_filters(client, db_session):
    ensure_transport(db_session)
    jeep = client.get("/transport/fares", params={"vehicle_type": "jeep"}).json()
    assert jeep and all(f["vehicle_type"] == "jeep" for f in jeep)
    by_from = client.get("/transport/fares", params={"from_place": "balakot"}).json()
    assert {f["to_place"] for f in by_from} == {"Naran", "Shogran"}
    by_search = client.get("/transport/fares", params={"search": "siri"}).json()
    assert [f["from_place"] for f in by_search] == ["Shogran"]


# ---------- Public directory ----------

def test_operator_list_filters_and_detail(client, db_session):
    make_operator(db_session, name="Verified Jeeps", verification_status="verified",
                  vehicle_type="jeep", seats_capacity=7,
                  service_areas="Naran, Saif-ul-Malook, Babusar")
    make_operator(db_session, name="City Cars", vehicle_type="car",
                  service_type="car_rental", seats_capacity=4, base_place="Abbottabad",
                  base_destination_id=None)
    make_operator(db_session, name="Draft Jeeps", status="draft")

    response = client.get("/transport/operators")
    assert response.headers["X-Total-Count"] == "2"
    # Recommended: verified pehle; draft public ko nazar nahi aata.
    assert [o["name"] for o in response.json()] == ["Verified Jeeps", "City Cars"]
    assert response.json()[0]["is_verified"] is True
    assert response.json()[0]["base_destination"]["slug"] == "naran"

    assert len(client.get("/transport/operators", params={"verified": True}).json()) == 1
    assert len(client.get("/transport/operators", params={"vehicle_type": "car"}).json()) == 1
    assert len(client.get("/transport/operators", params={"base": "naran"}).json()) == 1
    assert [o["name"] for o in client.get(
        "/transport/operators", params={"search": "babusar"}).json()] == ["Verified Jeeps"]
    assert [o["name"] for o in client.get(
        "/transport/operators", params={"sort": "seats"}).json()] == [
        "Verified Jeeps", "City Cars"]


def test_operator_detail_includes_fares_only_published(client, db_session):
    operator = make_operator(db_session)
    make_fare(db_session, operator_id=operator.id)
    make_fare(db_session, operator_id=operator.id, to_place="Babusar Top",
              status="draft")
    detail = client.get(f"/transport/operators/{operator.id}").json()
    assert [f["to_place"] for f in detail["fares"]] == ["Lake Saif-ul-Malook"]
    assert detail["fare_count"] == 1
    assert client.get("/transport/operators/9999").status_code == 404


def test_operator_district_filter(client, db_session):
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
    db_session.commit()
    make_operator(db_session)
    result = client.get("/transport/operators", params={"district": "mansehra"}).json()
    assert len(result) == 1
    assert result[0]["district"]["slug"] == "mansehra"
    assert client.get(
        "/transport/operators", params={"district": "abbottabad"}).json() == []


# ---------- Transport requests ----------

def test_guest_general_request_with_guide_fare_snapshot(client, db_session):
    ensure_transport(db_session)
    response = client.post("/transport/requests", json=request_payload())
    assert response.status_code == 201, response.text
    req = response.json()
    assert req["status"] == "pending"
    assert req["operator_id"] is None
    # Fare guide se indicative snapshot jud gaya.
    assert (req["fare_estimate_min"], req["fare_estimate_max"]) == (6000, 10000)
    assert req["fare_type"] == "per_vehicle"


def test_operator_request_prefers_operator_fare_and_capacity_note(client, db_session):
    ensure_transport(db_session)
    operator = make_operator(db_session, seats_capacity=4)
    make_fare(db_session, operator_id=operator.id, fare_min=5500, fare_max=8000)
    response = client.post(
        "/transport/requests",
        json=request_payload(operator_id=operator.id, passengers=6),
    )
    assert response.status_code == 201, response.text
    req = response.json()
    assert req["operator_name"] == operator.name
    # Operator ki apni fare guide se pehle aati hai.
    assert (req["fare_estimate_min"], req["fare_estimate_max"]) == (5500, 8000)
    # 6 musafir, 4 seats — note aata hai, request rukti nahi.
    assert req["capacity_note"]


def test_request_validation(client, db_session):
    past = request_payload(travel_date=(TODAY - timedelta(days=1)).isoformat())
    assert client.post("/transport/requests", json=past).status_code == 422
    assert client.post(
        "/transport/requests", json=request_payload(passengers=0)
    ).status_code == 422
    assert client.post(
        "/transport/requests", json=request_payload(passengers=51)
    ).status_code == 422
    assert client.post(
        "/transport/requests", json=request_payload(guest_phone="abc")
    ).status_code == 422
    # Draft operator ko request nahi ja sakti.
    draft = make_operator(db_session, status="draft")
    assert client.post(
        "/transport/requests", json=request_payload(operator_id=draft.id)
    ).status_code == 404


def test_request_rate_limit(client, db_session):
    for _ in range(20):
        assert client.post(
            "/transport/requests", json=request_payload()
        ).status_code == 201
    assert client.post(
        "/transport/requests", json=request_payload()
    ).status_code == 429


def test_logged_in_user_sees_and_cancels_own_requests(client, db_session):
    make_user(db_session, "tourist@example.com")
    make_user(db_session, "other@example.com")
    headers = header_for(client, "tourist@example.com")
    created = client.post(
        "/transport/requests", json=request_payload(), headers=headers
    ).json()
    # Guest request account mein nazar nahi aati.
    client.post("/transport/requests", json=request_payload(guest_name="Guest Banda"))

    mine = client.get("/auth/me/transport-requests", headers=headers).json()
    assert [r["id"] for r in mine] == [created["id"]]

    other = header_for(client, "other@example.com")
    assert client.patch(
        f"/auth/me/transport-requests/{created['id']}", headers=other
    ).status_code == 404

    cancelled = client.patch(
        f"/auth/me/transport-requests/{created['id']}", headers=headers
    )
    assert cancelled.json()["status"] == "cancelled"
    # Cancel shuda request dobara cancel nahi hoti.
    assert client.patch(
        f"/auth/me/transport-requests/{created['id']}", headers=headers
    ).status_code == 400


# ---------- Operator panel: isolation aur self-verify rok ----------

def operator_payload(**overrides):
    payload = {
        "name": "Kaghan Jeep Stand",
        "driver_name": "Muhammad Aslam",
        "service_type": "jeep_service",
        "vehicle_type": "jeep",
        "vehicle_model": "Toyota Land Cruiser",
        "seats_capacity": 7,
        "base_destination_id": 1,
        "base_place": "Naran",
        "service_areas": "Naran, Saif-ul-Malook",
        "phone": "0341-1234567",
    }
    payload.update(overrides)
    return payload


def test_operator_creates_draft_and_cannot_self_verify(client, db_session):
    make_user(db_session, "driver@example.com", role=Role.TRANSPORT_OPERATOR)
    headers = header_for(client, "driver@example.com")
    response = client.post(
        "/operator/operators",
        json=operator_payload(verification_status="verified", status="published"),
        headers=headers,
    )
    assert response.status_code == 201, response.text
    profile = response.json()
    # Khud ko verified/published karne ki koshish nazar-andaz hui.
    assert profile["verification_status"] == "pending"
    assert profile["status"] == "draft"
    assert client.get("/transport/operators").json() == []

    updated = client.put(
        f"/operator/operators/{profile['id']}",
        json=operator_payload(name="Kaghan Jeep Stand Naran",
                              verification_status="verified", status="published"),
        headers=headers,
    ).json()
    assert updated["name"] == "Kaghan Jeep Stand Naran"
    assert updated["verification_status"] == "pending"
    assert updated["status"] == "draft"


def test_operator_isolation(client, db_session):
    owner_a = make_user(db_session, "a@example.com", role=Role.TRANSPORT_OPERATOR)
    make_user(db_session, "b@example.com", role=Role.TRANSPORT_OPERATOR)
    profile_a = make_operator(db_session, owner_id=owner_a.id)
    fare_a = make_fare(db_session, operator_id=profile_a.id)
    req = TransportRequest(
        operator_id=profile_a.id, guest_name="Ali", guest_phone="0341-1234567",
        from_place="Naran", to_place="Babusar Top",
        travel_date=TODAY + timedelta(days=3), passengers=4,
    )
    db_session.add(req)
    db_session.commit()

    headers_b = header_for(client, "b@example.com")
    # Dusre ka profile, fare aur request — sab 404, pata hi nahi chalta.
    assert client.put(
        f"/operator/operators/{profile_a.id}",
        json=operator_payload(), headers=headers_b,
    ).status_code == 404
    assert client.delete(
        f"/operator/operators/{profile_a.id}", headers=headers_b
    ).status_code == 404
    assert client.put(
        f"/operator/operators/{profile_a.id}/fares/{fare_a.id}",
        json={"from_place": "Naran", "to_place": "Babusar Top"},
        headers=headers_b,
    ).status_code == 404
    assert client.get(
        "/operator/transport-requests", headers=headers_b
    ).json() == []
    assert client.patch(
        f"/operator/transport-requests/{req.id}",
        json={"status": "confirmed"}, headers=headers_b,
    ).status_code == 404

    headers_a = header_for(client, "a@example.com")
    assert [o["id"] for o in client.get(
        "/operator/operators", headers=headers_a).json()] == [profile_a.id]
    decided = client.patch(
        f"/operator/transport-requests/{req.id}",
        json={"status": "confirmed", "note": "Jeep tayyar hai"},
        headers=headers_a,
    )
    assert decided.json()["status"] == "confirmed"
    assert decided.json()["decision_note"] == "Jeep tayyar hai"
    # Confirmed sirf cancel ho sakti hai, reject nahi.
    assert client.patch(
        f"/operator/transport-requests/{req.id}",
        json={"status": "rejected"}, headers=headers_a,
    ).status_code == 400


def test_operator_fares_crud(client, db_session):
    owner = make_user(db_session, "driver@example.com", role=Role.TRANSPORT_OPERATOR)
    profile = make_operator(db_session, owner_id=owner.id)
    headers = header_for(client, "driver@example.com")
    created = client.post(
        f"/operator/operators/{profile.id}/fares",
        json={"from_place": "Naran", "to_place": "Babusar Top",
              "fare_min": 12000, "fare_max": 16000, "vehicle_type": "jeep"},
        headers=headers,
    )
    assert created.status_code == 201, created.text
    fare_id = created.json()["id"]
    assert created.json()["is_indicative"] is True

    # Ulta kiraya range qabool nahi.
    assert client.post(
        f"/operator/operators/{profile.id}/fares",
        json={"from_place": "Naran", "to_place": "Kaghan",
              "fare_min": 9000, "fare_max": 5000},
        headers=headers,
    ).status_code == 422

    updated = client.put(
        f"/operator/operators/{profile.id}/fares/{fare_id}",
        json={"from_place": "Naran", "to_place": "Babusar Top",
              "fare_min": 13000, "fare_max": 17000},
        headers=headers,
    ).json()
    assert updated["fare_min"] == 13000
    assert client.delete(
        f"/operator/operators/{profile.id}/fares/{fare_id}", headers=headers
    ).status_code == 204
    detail = client.get(f"/transport/operators/{profile.id}").json()
    assert detail["fares"] == []


def test_role_gates(client, db_session):
    make_user(db_session, "tourist@example.com")
    make_user(db_session, "hotel@example.com", role=Role.HOTEL_OWNER)
    make_user(db_session, "mod@example.com", role=Role.MODERATOR)
    for email in ("tourist@example.com", "hotel@example.com"):
        headers = header_for(client, email)
        assert client.get("/operator/operators", headers=headers).status_code == 403
        assert client.get(
            "/admin/transport/operators", headers=headers
        ).status_code == 403
    # Moderator reports verify karta hai, transport manage nahi karta.
    headers = header_for(client, "mod@example.com")
    assert client.get("/admin/transport/requests", headers=headers).status_code == 403
    assert client.get("/operator/operators").status_code == 401


# ---------- Admin: verification, fare guide, requests, audit ----------

def test_admin_verification_publishes_and_audits(client, db_session):
    make_user(db_session, "admin@example.com", role=Role.SUPER_ADMIN)
    owner = make_user(db_session, "driver@example.com", role=Role.TRANSPORT_OPERATOR)
    profile = make_operator(
        db_session, owner_id=owner.id,
        verification_status="pending", status="draft",
    )
    headers = header_for(client, "admin@example.com")
    response = client.patch(
        f"/admin/transport/operators/{profile.id}/verification",
        json={"verification_status": "verified"},
        headers=headers,
    )
    assert response.status_code == 200, response.text
    assert response.json()["verification_status"] == "verified"
    assert response.json()["status"] == "published"
    assert response.json()["owner_email"] == "driver@example.com"
    # Ab public directory mein nazar aata hai.
    assert [o["id"] for o in client.get("/transport/operators").json()] == [profile.id]
    audit = db_session.scalar(
        select(AuditLog).where(
            AuditLog.action == "transport_operator.verification_changed"
        )
    )
    assert audit is not None and audit.entity_id == profile.id


def test_admin_operator_create_assigns_only_operator_role(client, db_session):
    make_user(db_session, "admin@example.com", role=Role.REGIONAL_ADMIN)
    tourist = make_user(db_session, "tourist@example.com")
    driver = make_user(db_session, "driver@example.com", role=Role.TRANSPORT_OPERATOR)
    headers = header_for(client, "admin@example.com")
    assert client.post(
        "/admin/transport/operators",
        json=operator_payload(owner_id=tourist.id), headers=headers,
    ).status_code == 400
    created = client.post(
        "/admin/transport/operators",
        json=operator_payload(owner_id=driver.id), headers=headers,
    )
    assert created.status_code == 201, created.text
    assert created.json()["owner_id"] == driver.id
    assert created.json()["status"] == "published"
    assert created.json()["verification_status"] == "unverified"


def test_admin_fare_guide_crud_and_audit(client, db_session):
    make_user(db_session, "admin@example.com", role=Role.SUPER_ADMIN)
    headers = header_for(client, "admin@example.com")
    created = client.post(
        "/admin/transport/fares",
        json={"from_place": "Balakot", "to_place": "Manoor Valley",
              "fare_min": 7000, "fare_max": 11000, "vehicle_type": "jeep"},
        headers=headers,
    )
    assert created.status_code == 201, created.text
    fare_id = created.json()["id"]
    assert created.json()["operator_id"] is None
    assert [f["id"] for f in client.get("/transport/fares").json()] == [fare_id]

    updated = client.put(
        f"/admin/transport/fares/{fare_id}",
        json={"from_place": "Balakot", "to_place": "Manoor Valley",
              "fare_min": 8000, "fare_max": 12000, "vehicle_type": "jeep"},
        headers=headers,
    ).json()
    assert updated["fare_min"] == 8000

    assert client.delete(
        f"/admin/transport/fares/{fare_id}", headers=headers
    ).status_code == 204
    assert client.get("/transport/fares").json() == []
    actions = {
        row.action
        for row in db_session.scalars(select(AuditLog)).all()
    }
    assert {"transport_fare.created", "transport_fare.updated",
            "transport_fare.deleted"} <= actions


def test_admin_sees_general_requests_and_decides(client, db_session):
    make_user(db_session, "admin@example.com", role=Role.SUPER_ADMIN)
    headers = header_for(client, "admin@example.com")
    created = client.post("/transport/requests", json=request_payload()).json()
    general = client.get(
        "/admin/transport/requests", params={"general_only": True}, headers=headers
    ).json()
    assert [r["id"] for r in general] == [created["id"]]
    decided = client.patch(
        f"/admin/transport/requests/{created['id']}",
        json={"status": "rejected", "note": "Us din jeep dastiyab nahi"},
        headers=headers,
    )
    assert decided.json()["status"] == "rejected"
    audit = db_session.scalar(
        select(AuditLog).where(AuditLog.action == "transport_request.rejected")
    )
    assert audit is not None


def test_admin_stats_include_transport(client, db_session):
    make_user(db_session, "admin@example.com", role=Role.SUPER_ADMIN)
    make_operator(db_session)
    client.post("/transport/requests", json=request_payload())
    headers = header_for(client, "admin@example.com")
    stats = client.get("/admin/stats", headers=headers).json()
    assert stats["transport_operators"] == 1
    assert stats["pending_transport_requests"] == 1


# ---------- Migration: purani schema par nayi tables ----------

def test_new_tables_add_to_old_schema_without_touching_data():
    """Live Neon par yehi hoga: create_all sirf nayi tables jodta hai,
    purana data bilkul mehfooz rehta hai."""
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    # Purani schema: sirf woh tables jo Module 5 se pehle theen.
    old_tables = [
        table
        for name, table in Base.metadata.tables.items()
        if not name.startswith("transport_")
    ]
    Base.metadata.create_all(engine, tables=old_tables)
    session = sessionmaker(bind=engine, autoflush=False)()
    session.add(
        Destination(name="Naran", slug="naran", description="Purana data",
                    latitude=34.9, longitude=73.6)
    )
    session.commit()

    Base.metadata.create_all(engine)  # Module 5 ki tables jud gayeen
    tables = set(inspect(engine).get_table_names())
    assert {"transport_operators", "transport_fares", "transport_requests"} <= tables
    assert session.scalar(select(Destination)).name == "Naran"
    ensure_transport(session)
    assert session.scalar(select(TransportFare)) is not None
    session.close()
