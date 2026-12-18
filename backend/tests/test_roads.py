"""Module 3 (Routes + Segments + Verification) ke tests.

Asal workflow yahan check hota hai: report bheji -> pending (public ko
nazar nahi) -> moderator approve -> segment ka status badla -> 48 ghante
baad stale/unknown. Saath mein RBAC, rate limit, duplicate guard, purani
destination report ka chalna aur purani database schema ki migration.
"""

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from main import (
    REPORT_NEW_COLUMNS,
    hash_password,
    migrate_columns,
    migrate_reports_destination_nullable,
)
from models import AuditLog, Report, RoadSegment, Role, User
from roads import ensure_routes, report_limiter

PASSWORD = "password-123"


def make_user(db_session, email, role, name="Test User"):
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
    response = client.post("/auth/login", json={"email": email, "password": PASSWORD})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture
def seeded(client, db_session):
    """Routes/segments seed ke saath client (conftest mein sirf Naran hai)."""
    ensure_routes(db_session)
    return client


@pytest.fixture
def moderator_header(seeded, db_session):
    make_user(db_session, "mod@test.com", Role.MODERATOR, "Moderator")
    return header_for(seeded, "mod@test.com")


def kaghan_route(client):
    routes = client.get("/routes").json()
    return next(r for r in routes if r["slug"] == "mansehra-babusar-top")


def segment_by_label(client, label):
    for route in client.get("/routes").json():
        for segment in route["segments"]:
            if f"{segment['from_place']} → {segment['to_place']}" == label:
                return segment
    raise AssertionError(f"segment nahi mila: {label}")


def submit(client, segment_id, name="Ali Raza", status="closed", **extra):
    return client.post(
        f"/segments/{segment_id}/reports",
        json={"status": status, "reporter_name": name, **extra},
    )


# ---------- Seed aur public routes ----------

def test_seed_creates_routes_and_segments_in_order(seeded):
    routes = seeded.get("/routes").json()
    assert [r["slug"] for r in routes] == [
        "mansehra-babusar-top",
        "abbottabad-galiyat",
        "abbottabad-thandiani",
        "balakot-shogran",
        "naran-saif-ul-malook",
    ]
    kaghan = kaghan_route(seeded)
    assert [s["to_place"] for s in kaghan["segments"]] == [
        "Balakot",
        "Kaghan",
        "Naran",
        "Babusar Top",
    ]
    # Seed se status kabhi nahi banta: verified report nahi to unknown.
    assert kaghan["overall_status"] == "unknown"
    assert all(s["current_status"] == "unknown" for s in kaghan["segments"])
    assert all(s["stale"] is False for s in kaghan["segments"])


def test_seed_is_idempotent_and_keeps_admin_edits(seeded, db_session):
    segment = segment_by_label(seeded, "Kaghan → Naran")
    record = db_session.get(RoadSegment, segment["id"])
    record.alternative_note = "Admin ki note"
    db_session.commit()

    ensure_routes(db_session)
    ensure_routes(db_session)

    routes = seeded.get("/routes").json()
    assert len(routes) == 5
    assert sum(len(r["segments"]) for r in routes) == 10
    assert segment_by_label(seeded, "Kaghan → Naran")["alternative_note"] == "Admin ki note"


def test_vehicle_suitability_from_local_knowledge(seeded):
    assert segment_by_label(seeded, "Naran → Lake Saif-ul-Malook")[
        "vehicle_suitability"
    ] == "jeep"
    assert segment_by_label(seeded, "Kiwai → Shogran")["vehicle_suitability"] == "jeep"
    assert segment_by_label(seeded, "Abbottabad → Nathia Gali")[
        "vehicle_suitability"
    ] == "car"


def test_route_detail_and_unknown_slug(seeded):
    body = seeded.get("/routes/abbottabad-galiyat").json()
    assert body["start_place"] == "Abbottabad"
    assert len(body["segments"]) == 2
    assert seeded.get("/routes/nowhere").status_code == 404
    assert seeded.get("/segments/99999").status_code == 404


# ---------- Verification workflow ----------

def test_submitted_report_is_pending_and_not_public(seeded, moderator_header):
    segment = segment_by_label(seeded, "Kaghan → Naran")
    response = submit(seeded, segment["id"], note="Landslide near Jared")
    assert response.status_code == 201
    assert response.json()["verification_status"] == "pending"

    # Public status abhi bhi unknown hai aur report kahin nazar nahi aati.
    assert segment_by_label(seeded, "Kaghan → Naran")["current_status"] == "unknown"
    detail = seeded.get(f"/segments/{segment['id']}").json()
    assert detail["recent_reports"] == []

    # Moderator ki qataar mein hai.
    pending = seeded.get("/admin/reports/pending", headers=moderator_header).json()
    assert len(pending) == 1
    assert pending[0]["segment_label"] == "Kaghan → Naran"
    assert pending[0]["route_name"] == "Mansehra to Babusar Top"


def test_approve_publishes_and_updates_segment_status(seeded, moderator_header, db_session):
    segment = segment_by_label(seeded, "Naran → Babusar Top")
    report_id = submit(
        seeded, segment["id"], status="restricted", closure_reason="snowfall",
        note="Lulusar ke paas baraf",
    ).json()["id"]

    approved = seeded.post(
        f"/admin/reports/{report_id}/approve", headers=moderator_header
    )
    assert approved.status_code == 200

    updated = segment_by_label(seeded, "Naran → Babusar Top")
    assert updated["current_status"] == "restricted"
    assert updated["stale"] is False
    assert updated["last_verified_at"] is not None
    assert updated["latest_report"]["closure_reason"] == "snowfall"
    # Route ka majmooi status sab se sakht hisse se banta hai.
    assert kaghan_route(seeded)["overall_status"] == "restricted"

    detail = seeded.get(f"/segments/{segment['id']}").json()
    assert [r["id"] for r in detail["recent_reports"]] == [report_id]

    # Audit log mein faisla likha gaya.
    audit = db_session.scalar(
        select(AuditLog).where(AuditLog.action == "report.approved")
    )
    assert audit is not None and audit.entity_id == report_id

    # Dobara approve nahi ho sakta.
    again = seeded.post(f"/admin/reports/{report_id}/approve", headers=moderator_header)
    assert again.status_code == 409


def test_reject_needs_reason_and_never_publishes(seeded, moderator_header, db_session):
    segment = segment_by_label(seeded, "Balakot → Kaghan")
    report_id = submit(seeded, segment["id"]).json()["id"]

    no_reason = seeded.post(
        f"/admin/reports/{report_id}/reject", json={}, headers=moderator_header
    )
    assert no_reason.status_code == 422

    rejected = seeded.post(
        f"/admin/reports/{report_id}/reject",
        json={"reason": "Purani tasveer hai, aaj ki nahi"},
        headers=moderator_header,
    )
    assert rejected.status_code == 200
    assert segment_by_label(seeded, "Balakot → Kaghan")["current_status"] == "unknown"
    record = db_session.get(Report, report_id)
    assert record.verification_status == "rejected"
    assert record.rejection_reason == "Purani tasveer hai, aaj ki nahi"
    assert seeded.get("/admin/reports/pending", headers=moderator_header).json() == []


def test_freshness_expiry_marks_segment_stale(seeded, moderator_header, db_session):
    segment = segment_by_label(seeded, "Mansehra → Balakot")
    report_id = submit(seeded, segment["id"], status="open").json()["id"]
    seeded.post(f"/admin/reports/{report_id}/approve", headers=moderator_header)
    assert segment_by_label(seeded, "Mansehra → Balakot")["current_status"] == "open"

    # Waqt guzar gaya: verification 72 ghante purani kar dete hain.
    record = db_session.get(Report, report_id)
    past = datetime.now(timezone.utc) - timedelta(hours=72)
    record.moderated_at = past
    record.expires_at = past + timedelta(hours=48)
    db_session.commit()

    updated = segment_by_label(seeded, "Mansehra → Balakot")
    assert updated["current_status"] == "unknown"
    assert updated["stale"] is True
    assert updated["last_verified_at"] is not None


def test_moderation_needs_moderator_role(seeded, db_session):
    segment = segment_by_label(seeded, "Kaghan → Naran")
    report_id = submit(seeded, segment["id"]).json()["id"]

    assert seeded.get("/admin/reports/pending").status_code == 401
    assert seeded.post(f"/admin/reports/{report_id}/approve").status_code == 401

    make_user(db_session, "tourist@test.com", Role.TOURIST)
    tourist = header_for(seeded, "tourist@test.com")
    assert seeded.get("/admin/reports/pending", headers=tourist).status_code == 403
    assert (
        seeded.post(f"/admin/reports/{report_id}/approve", headers=tourist).status_code
        == 403
    )


def test_verified_reporter_still_goes_through_verification(seeded, db_session):
    """Roadmap auto-publish nahi kehta; trusted reporter bhi pending se shuru."""
    make_user(db_session, "reporter@test.com", Role.VERIFIED_REPORTER, "Trusted")
    header = header_for(seeded, "reporter@test.com")
    segment = segment_by_label(seeded, "Kaghan → Naran")
    response = seeded.post(
        f"/segments/{segment['id']}/reports",
        json={"status": "open", "reporter_name": "Trusted"},
        headers=header,
    )
    assert response.status_code == 201
    assert response.json()["verification_status"] == "pending"
    record = db_session.get(Report, response.json()["id"])
    assert record.source == "verified_reporter"
    assert record.submitted_by is not None
    assert segment_by_label(seeded, "Kaghan → Naran")["current_status"] == "unknown"


def test_duplicate_pending_report_is_blocked(seeded):
    segment = segment_by_label(seeded, "Kaghan → Naran")
    assert submit(seeded, segment["id"]).status_code == 201
    duplicate = submit(seeded, segment["id"], status="open")
    assert duplicate.status_code == 409
    # Dusra shakhs usi hisse par report kar sakta hai.
    assert submit(seeded, segment["id"], name="Sana Malik").status_code == 201


def test_report_validation(seeded):
    segment = segment_by_label(seeded, "Kaghan → Naran")
    assert submit(seeded, segment["id"], status="flooded").status_code == 422
    assert submit(seeded, segment["id"], name="A").status_code == 422
    assert submit(seeded, segment["id"], note="x" * 301).status_code == 422
    assert submit(seeded, 99999).status_code == 404


def test_report_rate_limit(seeded, monkeypatch):
    segment = segment_by_label(seeded, "Kaghan → Naran")
    monkeypatch.setattr(report_limiter, "max_attempts", 2)
    report_limiter._attempts.clear()
    assert submit(seeded, segment["id"], name="Pehla Banda").status_code == 201
    assert submit(seeded, segment["id"], name="Dusra Banda").status_code == 201
    assert submit(seeded, segment["id"], name="Teesra Banda").status_code == 429
    report_limiter._attempts.clear()


def test_legacy_destination_report_still_works(seeded, db_session):
    """Purana destination-level rasta chalta hai, lekin ab woh bhi
    verification se guzarta hai — seedha publish nahi hota."""
    created = seeded.post(
        "/destinations/naran/reports",
        json={"status": "open", "reporter_name": "Shahid", "note": "Rasta saaf hai"},
    )
    assert created.status_code == 201
    assert created.json()["verification_status"] == "pending"
    # Moderator se pehle public ko nazar nahi aati.
    body = seeded.get("/destinations/naran/reports").json()
    assert body["current_status"] == "unknown"
    assert body["reports"] == []
    # Moderator approve kare (yahan seedha database se) to publish.
    report = db_session.scalar(select(Report))
    report.verification_status = "approved"
    db_session.commit()
    body = seeded.get("/destinations/naran/reports").json()
    assert body["current_status"] == "open"
    assert len(body["reports"]) == 1


def test_pending_segment_report_not_in_destination_list(seeded):
    """Segment ki pending report destination ki public list mein nahi aati."""
    segment = segment_by_label(seeded, "Kaghan → Naran")
    submit(seeded, segment["id"], status="closed")
    body = seeded.get("/destinations/naran/reports").json()
    assert body["current_status"] == "unknown"
    assert body["reports"] == []


# ---------- Admin: routes/segments management ----------

@pytest.fixture
def manager_header(seeded, db_session):
    make_user(db_session, "manager@test.com", Role.REGIONAL_ADMIN, "Manager")
    return header_for(seeded, "manager@test.com")


def test_admin_segment_crud(seeded, manager_header):
    route = kaghan_route(seeded)
    created = seeded.post(
        f"/admin/routes/{route['id']}/segments",
        json={
            "sort_order": 5,
            "from_place": "Babusar Top",
            "to_place": "Chilas",
            "distance_km": 40,
            "travel_minutes": 75,
            "vehicle_suitability": "jeep",
        },
        headers=manager_header,
    )
    assert created.status_code == 201
    segment_id = created.json()["id"]

    updated = seeded.put(
        f"/admin/segments/{segment_id}",
        json={
            "sort_order": 5,
            "from_place": "Babusar Top",
            "to_place": "Chilas",
            "distance_km": 42,
            "travel_minutes": 80,
            "vehicle_suitability": "4x4",
            "alternative_note": "Baraf mein KKH wala lamba rasta",
        },
        headers=manager_header,
    )
    assert updated.status_code == 200
    assert updated.json()["vehicle_suitability"] == "4x4"

    assert (
        seeded.delete(f"/admin/segments/{segment_id}", headers=manager_header).status_code
        == 204
    )
    assert segment_by_label(seeded, "Kaghan → Naran")  # baaki segments mehfooz


def test_segment_with_reports_cannot_be_deleted(seeded, manager_header):
    segment = segment_by_label(seeded, "Kaghan → Naran")
    submit(seeded, segment["id"])
    response = seeded.delete(
        f"/admin/segments/{segment['id']}", headers=manager_header
    )
    assert response.status_code == 409


def test_route_crud_needs_manager_role(seeded, moderator_header, manager_header):
    payload = {
        "name": "Test Route",
        "slug": "test-route",
        "start_place": "Abbottabad",
        "end_place": "Balakot",
    }
    # Moderator verification karta hai, routes manage nahi karta.
    assert seeded.post("/admin/routes", json=payload, headers=moderator_header).status_code == 403
    created = seeded.post("/admin/routes", json=payload, headers=manager_header)
    assert created.status_code == 201
    duplicate = seeded.post("/admin/routes", json=payload, headers=manager_header)
    assert duplicate.status_code == 409
    route_id = created.json()["id"]
    assert seeded.delete(f"/admin/routes/{route_id}", headers=manager_header).status_code == 204


def test_stats_include_pending_reports(seeded, moderator_header):
    segment = segment_by_label(seeded, "Kaghan → Naran")
    submit(seeded, segment["id"])
    stats = seeded.get("/admin/stats", headers=moderator_header).json()
    assert stats["pending_reports"] == 1


# ---------- Purani database schema ki migration ----------

def test_old_reports_schema_migrates_without_losing_data():
    """Module 3 se pehle wali reports table: naye columns + nullable destination."""
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    with engine.begin() as connection:
        connection.execute(
            text(
                "CREATE TABLE destinations (id INTEGER PRIMARY KEY, name VARCHAR(100), "
                "slug VARCHAR(100), description TEXT, latitude FLOAT, longitude FLOAT)"
            )
        )
        connection.execute(
            text(
                "INSERT INTO destinations VALUES (1, 'Naran', 'naran', 'Test', 34.9, 73.6)"
            )
        )
        connection.execute(
            text(
                "CREATE TABLE reports (id INTEGER PRIMARY KEY, "
                "destination_id INTEGER NOT NULL REFERENCES destinations(id), "
                "status VARCHAR(20) NOT NULL, note VARCHAR(300), "
                "reporter_name VARCHAR(50) NOT NULL, created_at DATETIME)"
            )
        )
        connection.execute(
            text(
                "INSERT INTO reports VALUES (1, 1, 'open', 'Purani report', 'Shahid', "
                "'2026-12-10 10:00:00')"
            )
        )

    migrate_columns("reports", REPORT_NEW_COLUMNS, bind=engine)
    migrate_reports_destination_nullable(bind=engine)

    columns = {c["name"]: c for c in inspect(engine).get_columns("reports")}
    assert columns["destination_id"]["nullable"] is True
    for name in REPORT_NEW_COLUMNS:
        assert name in columns

    session = sessionmaker(bind=engine)()
    old = session.get(Report, 1)
    assert old is not None and old.note == "Purani report"
    # Purani report publish shuda thi, is liye approved maani jati hai.
    assert old.verification_status == "approved"

    # Segment report baghair destination ke bhi save hoti hai.
    session.add(
        Report(
            segment_id=None,
            destination_id=None,
            status="closed",
            reporter_name="Ali",
            verification_status="pending",
        )
    )
    session.commit()
    session.close()
