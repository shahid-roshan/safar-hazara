"""Module 6 (Advisories + Emergency Directory) ke tests.

Advisory ki muddat (future/expired public ko nazar nahi aati), scope
filter (destination par district aur poori Hazara wali bhi laagu),
publish/archive ka flow, moderator advisory publish kar sakta hai lekin
emergency number sirf manager badalta hai, seed ke sirf pakke number,
validation, audit aur purani schema par nayi tables — sab yahan check
hota hai.
"""

from datetime import datetime, timedelta, timezone

from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from assistance import SEED_CONTACTS, ensure_assistance, is_active
from database import Base
from main import hash_password
from models import (
    Advisory,
    AuditLog,
    Country,
    Destination,
    District,
    Division,
    EmergencyContact,
    Province,
    Role,
    User,
)

PASSWORD = "TestPass123"
NOW = datetime.now(timezone.utc)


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
    response = client.post("/auth/login", json={"email": email, "password": PASSWORD})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def make_geography(db_session):
    country = Country(name="Pakistan", slug="pakistan", code="PK")
    db_session.add(country)
    db_session.flush()
    province = Province(country_id=country.id, name="Khyber Pakhtunkhwa", slug="kp")
    db_session.add(province)
    db_session.flush()
    division = Division(province_id=province.id, name="Hazara", slug="hazara")
    db_session.add(division)
    db_session.flush()
    mansehra = District(division_id=division.id, name="Mansehra", slug="mansehra")
    abbottabad = District(division_id=division.id, name="Abbottabad", slug="abbottabad")
    db_session.add_all([mansehra, abbottabad])
    db_session.flush()
    naran = db_session.scalar(select(Destination).where(Destination.slug == "naran"))
    naran.district_id = mansehra.id
    db_session.commit()
    return mansehra, abbottabad, naran


def make_advisory(db_session, title="Baraf bari ki peshgoi", **fields):
    fields.setdefault("body", "Agle do din baraf bari ka imkaan hai, safar ehtiyaat se karein.")
    fields.setdefault("advisory_type", "weather")
    fields.setdefault("severity", "warning")
    fields.setdefault("status", "published")
    fields.setdefault("starts_at", NOW - timedelta(hours=1))
    fields.setdefault("published_at", NOW - timedelta(hours=1))
    advisory = Advisory(title=title, **fields)
    db_session.add(advisory)
    db_session.commit()
    db_session.refresh(advisory)
    return advisory


def advisory_payload(**overrides):
    payload = {
        "title": "Babusar road baraf ki wajah se band",
        "body": "Babusar Top ka rasta baraf ki wajah se band hai. Agla elaan tak safar na karein.",
        "advisory_type": "road",
        "severity": "danger",
        "source": "District administration Mansehra",
        "status": "published",
    }
    payload.update(overrides)
    return payload


# ---------- Active window ----------

def test_only_active_advisories_are_public(client, db_session):
    make_advisory(db_session, "Active advisory")
    make_advisory(db_session, "Draft advisory", status="draft")
    make_advisory(db_session, "Archived advisory", status="archived")
    make_advisory(db_session, "Future advisory", starts_at=NOW + timedelta(days=1))
    make_advisory(
        db_session, "Expired advisory",
        starts_at=NOW - timedelta(days=2), ends_at=NOW - timedelta(hours=1),
    )
    make_advisory(db_session, "Open ended advisory", ends_at=None)

    titles = [row["title"] for row in client.get("/advisories").json()]
    assert titles == ["Active advisory", "Open ended advisory"] or set(titles) == {
        "Active advisory", "Open ended advisory"
    }


def test_inactive_advisory_detail_is_404(client, db_session):
    expired = make_advisory(
        db_session, "Expired", ends_at=NOW - timedelta(minutes=5)
    )
    draft = make_advisory(db_session, "Draft", status="draft")
    active = make_advisory(db_session, "Active")
    assert client.get(f"/advisories/{expired.id}").status_code == 404
    assert client.get(f"/advisories/{draft.id}").status_code == 404
    response = client.get(f"/advisories/{active.id}")
    assert response.status_code == 200
    assert response.json()["is_active"] is True
    assert response.json()["scope_label"] == "All of Hazara"


def test_danger_comes_before_info(client, db_session):
    make_advisory(db_session, "Info wali", severity="info")
    make_advisory(db_session, "Danger wali", severity="danger")
    make_advisory(db_session, "Caution wali", severity="caution")
    titles = [row["title"] for row in client.get("/advisories").json()]
    assert titles == ["Danger wali", "Caution wali", "Info wali"]


def test_type_and_severity_filters(client, db_session):
    make_advisory(db_session, "Mosam", advisory_type="weather", severity="warning")
    make_advisory(db_session, "Road", advisory_type="road", severity="danger")
    rows = client.get("/advisories", params={"type": "road"}).json()
    assert [row["title"] for row in rows] == ["Road"]
    rows = client.get("/advisories", params={"severity": "warning"}).json()
    assert [row["title"] for row in rows] == ["Mosam"]
    assert client.get("/advisories", params={"type": "galat"}).status_code == 422


# ---------- Scope ----------

def test_destination_scope_includes_district_and_global(client, db_session):
    mansehra, abbottabad, naran = make_geography(db_session)
    make_advisory(db_session, "Poori Hazara wali")
    make_advisory(db_session, "Mansehra wali", district_id=mansehra.id)
    make_advisory(db_session, "Abbottabad wali", district_id=abbottabad.id)
    make_advisory(db_session, "Naran wali", destination_id=naran.id)

    rows = client.get("/advisories", params={"destination_id": naran.id}).json()
    assert {row["title"] for row in rows} == {
        "Poori Hazara wali", "Mansehra wali", "Naran wali"
    }
    rows = client.get("/advisories", params={"district_id": abbottabad.id}).json()
    assert {row["title"] for row in rows} == {"Poori Hazara wali", "Abbottabad wali"}
    labels = {row["title"]: row["scope_label"] for row in client.get("/advisories").json()}
    assert labels["Mansehra wali"] == "District Mansehra"
    assert labels["Naran wali"] == "Naran"
    assert client.get("/advisories", params={"destination_id": 9999}).status_code == 404


# ---------- Publish flow + RBAC ----------

def test_moderator_can_publish_and_archive(client, db_session):
    make_user(db_session, "mod@example.com", Role.MODERATOR)
    headers = header_for(client, "mod@example.com")

    created = client.post(
        "/admin/advisories", json=advisory_payload(status="draft"), headers=headers
    )
    assert created.status_code == 201, created.text
    advisory_id = created.json()["id"]
    assert client.get("/advisories").json() == []

    published = client.patch(f"/admin/advisories/{advisory_id}/publish", headers=headers)
    assert published.status_code == 200
    assert published.json()["is_active"] is True
    assert published.json()["published_at"] is not None
    assert [row["id"] for row in client.get("/advisories").json()] == [advisory_id]

    archived = client.patch(f"/admin/advisories/{advisory_id}/archive", headers=headers)
    assert archived.status_code == 200
    assert client.get("/advisories").json() == []

    actions = [
        row.action
        for row in db_session.scalars(
            select(AuditLog).where(AuditLog.entity_type == "advisory")
        ).all()
    ]
    assert actions == ["advisory.created", "advisory.published", "advisory.archived"]


def test_tourist_cannot_touch_advisories(client, db_session):
    make_user(db_session, "tourist@example.com", Role.TOURIST)
    headers = header_for(client, "tourist@example.com")
    assert client.post(
        "/admin/advisories", json=advisory_payload(), headers=headers
    ).status_code == 403
    assert client.get("/admin/advisories", headers=headers).status_code == 403
    assert client.post("/admin/advisories", json=advisory_payload()).status_code == 401


def test_advisory_validation(client, db_session):
    make_user(db_session, "admin@example.com", Role.SUPER_ADMIN)
    headers = header_for(client, "admin@example.com")
    # Ikhtitam aaghaz se pehle nahi ho sakta.
    bad = advisory_payload(
        starts_at=(NOW + timedelta(days=2)).isoformat(),
        ends_at=(NOW + timedelta(days=1)).isoformat(),
    )
    assert client.post("/admin/advisories", json=bad, headers=headers).status_code == 422
    assert client.post(
        "/admin/advisories",
        json=advisory_payload(severity="bohat-khatra"),
        headers=headers,
    ).status_code == 422
    assert client.post(
        "/admin/advisories",
        json=advisory_payload(title="Ab"),
        headers=headers,
    ).status_code == 422
    assert client.post(
        "/admin/advisories",
        json=advisory_payload(district_id=9999),
        headers=headers,
    ).status_code == 422


def test_publish_expired_advisory_restarts_window(client, db_session):
    make_user(db_session, "admin@example.com", Role.SUPER_ADMIN)
    headers = header_for(client, "admin@example.com")
    old = make_advisory(
        db_session, "Purani advisory", status="archived",
        starts_at=NOW - timedelta(days=10), ends_at=NOW - timedelta(days=9),
    )
    response = client.patch(f"/admin/advisories/{old.id}/publish", headers=headers)
    assert response.status_code == 200
    assert response.json()["is_active"] is True
    assert response.json()["ends_at"] is None


# ---------- Emergency directory ----------

def test_seed_has_only_well_known_numbers(client, db_session):
    ensure_assistance(db_session)
    ensure_assistance(db_session)  # dobara chalane par duplicate nahi
    rows = client.get("/emergency-contacts").json()
    assert [row["phone"] for row in rows] == ["1122", "15", "130", "1422"]
    assert all(row["is_24h"] for row in rows)
    assert all(row["scope_label"] == "All of Hazara" for row in rows)
    # Koi local hospital/mechanic number seed se nahi banta.
    assert {row["category"] for row in rows} <= {"rescue", "police", "helpline"}
    assert len(SEED_CONTACTS) == 4


def test_seed_does_not_resurrect_deleted(client, db_session):
    ensure_assistance(db_session)
    contact = db_session.scalar(
        select(EmergencyContact).where(EmergencyContact.phone == "15")
    )
    contact.deleted_at = datetime.now()
    db_session.commit()
    ensure_assistance(db_session)
    phones = [row["phone"] for row in client.get("/emergency-contacts").json()]
    assert phones == ["1122", "130", "1422"]


def test_emergency_filters_grouping_and_search(client, db_session):
    mansehra, abbottabad, naran = make_geography(db_session)
    ensure_assistance(db_session)
    db_session.add_all([
        EmergencyContact(
            category="hospital", name="District Hospital Mansehra (test)",
            phone="0997-000000", district_id=mansehra.id, sort_order=10,
        ),
        EmergencyContact(
            category="mechanic", name="Naran Workshop (test)",
            phone="0341-0000000", destination_id=naran.id, sort_order=11,
        ),
        EmergencyContact(
            category="hospital", name="Draft Hospital", phone="0992-000000",
            district_id=abbottabad.id, status="draft", sort_order=12,
        ),
    ])
    db_session.commit()

    # District filter par qaumi number hamesha saath aate hain, draft nahi.
    rows = client.get(
        "/emergency-contacts", params={"district_id": mansehra.id}
    ).json()
    names = [row["name"] for row in rows]
    assert "Rescue 1122" in names and "District Hospital Mansehra (test)" in names
    assert "Draft Hospital" not in names

    rows = client.get(
        "/emergency-contacts", params={"destination_id": naran.id}
    ).json()
    names = [row["name"] for row in rows]
    assert "Naran Workshop (test)" in names
    assert "District Hospital Mansehra (test)" in names  # district bhi laagu

    rows = client.get("/emergency-contacts", params={"category": "hospital"}).json()
    assert [row["name"] for row in rows] == ["District Hospital Mansehra (test)"]

    rows = client.get("/emergency-contacts", params={"q": "workshop"}).json()
    assert [row["name"] for row in rows] == ["Naran Workshop (test)"]

    groups = client.get("/emergency-contacts", params={"grouped": True}).json()
    by_category = {group["category"]: group["contacts"] for group in groups}
    assert by_category["rescue"][0]["phone"] == "1122"
    assert "hospital" in by_category and "mechanic" in by_category


def test_emergency_crud_manager_only(client, db_session):
    make_user(db_session, "mod@example.com", Role.MODERATOR)
    make_user(db_session, "admin@example.com", Role.REGIONAL_ADMIN)
    mod = header_for(client, "mod@example.com")
    admin = header_for(client, "admin@example.com")
    payload = {
        "category": "hospital", "name": "Test Hospital",
        "phone": "0997-123456", "is_24h": True,
    }
    # Moderator advisory publish kar sakta hai, emergency number nahi badal sakta.
    assert client.post(
        "/admin/emergency-contacts", json=payload, headers=mod
    ).status_code == 403
    assert client.get("/admin/emergency-contacts", headers=mod).status_code == 403

    created = client.post("/admin/emergency-contacts", json=payload, headers=admin)
    assert created.status_code == 201, created.text
    contact_id = created.json()["id"]

    updated = client.put(
        f"/admin/emergency-contacts/{contact_id}",
        json={**payload, "phone": "0997-654321"},
        headers=admin,
    )
    assert updated.status_code == 200
    assert updated.json()["phone"] == "0997-654321"

    assert client.delete(
        f"/admin/emergency-contacts/{contact_id}", headers=admin
    ).status_code == 204
    assert client.get("/emergency-contacts").json() == []

    actions = [
        row.action
        for row in db_session.scalars(
            select(AuditLog).where(AuditLog.entity_type == "emergency_contact")
        ).all()
    ]
    assert actions == [
        "emergency_contact.created",
        "emergency_contact.updated",
        "emergency_contact.deleted",
    ]


def test_emergency_validation(client, db_session):
    make_user(db_session, "admin@example.com", Role.SUPER_ADMIN)
    headers = header_for(client, "admin@example.com")
    base = {"category": "hospital", "name": "Test Hospital", "phone": "0997-123456"}
    assert client.post(
        "/admin/emergency-contacts",
        json={**base, "phone": "abc-def"},
        headers=headers,
    ).status_code == 422
    assert client.post(
        "/admin/emergency-contacts",
        json={**base, "category": "khana"},
        headers=headers,
    ).status_code == 422
    assert client.post(
        "/admin/emergency-contacts",
        json={**base, "whatsapp": "12"},
        headers=headers,
    ).status_code == 422
    # Chhota emergency code qabool hai.
    assert client.post(
        "/admin/emergency-contacts",
        json={**base, "category": "rescue", "name": "Rescue", "phone": "1122"},
        headers=headers,
    ).status_code == 201


def test_admin_stats_include_assistance(client, db_session):
    make_user(db_session, "admin@example.com", Role.SUPER_ADMIN)
    headers = header_for(client, "admin@example.com")
    ensure_assistance(db_session)
    make_advisory(db_session, "Active")
    make_advisory(db_session, "Expired", ends_at=NOW - timedelta(hours=1))
    stats = client.get("/admin/stats", headers=headers).json()
    assert stats["active_advisories"] == 1
    assert stats["emergency_contacts"] == 4


def test_is_active_window_logic():
    advisory = Advisory(
        title="T", body="B", status="published",
        starts_at=NOW - timedelta(hours=1), ends_at=NOW + timedelta(hours=1),
    )
    assert is_active(advisory, NOW) is True
    assert is_active(advisory, NOW + timedelta(hours=2)) is False
    advisory.status = "draft"
    assert is_active(advisory, NOW) is False


def test_old_schema_database_gets_new_tables():
    """Purani database (Module 5 tak) par nayi tables ban jati hain, data mehfooz."""
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    with engine.begin() as connection:
        connection.execute(text(
            "CREATE TABLE destinations (id INTEGER PRIMARY KEY, name VARCHAR(100), "
            "slug VARCHAR(100), description TEXT, latitude FLOAT, longitude FLOAT, "
            "best_season VARCHAR(100), transport TEXT, packing_tips TEXT, "
            "local_tips TEXT, image_url VARCHAR(500), "
            "created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)"
        ))
        connection.execute(text(
            "INSERT INTO destinations (id, name, slug, description, latitude, longitude) "
            "VALUES (1, 'Naran', 'naran', 'Test', 34.9, 73.6)"
        ))
    Base.metadata.create_all(engine)
    # Asal server start par purani tables mein naye columns bhi judte hain.
    from main import DESTINATION_NEW_COLUMNS, migrate_columns

    migrate_columns("destinations", DESTINATION_NEW_COLUMNS, bind=engine)
    tables = set(inspect(engine).get_table_names())
    assert {"advisories", "emergency_contacts"} <= tables
    session = sessionmaker(bind=engine)()
    ensure_assistance(session)
    assert session.scalar(select(Destination).where(Destination.slug == "naran"))
    assert len(session.scalars(select(EmergencyContact)).all()) == 4
    session.close()
