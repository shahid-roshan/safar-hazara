"""Module 2 ke tests: geography, destination filters, RBAC, migration safety."""

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from database import Base
from main import hash_password
from models import AuditLog, Destination, District, Role, User
from places import ensure_geography

ADMIN = ("admin@test.com", "admin-pass-123")


@pytest.fixture(autouse=True)
def fresh_rate_limits():
    """Har test ko login ki nayi hadh milti hai (warna 429 aa jata hai)."""
    from auth import login_limiter, register_limiter

    login_limiter._attempts.clear()
    register_limiter._attempts.clear()


@pytest.fixture
def seeded(db_session):
    """11 asal jaghon jaisa chhota sa data + geography seed."""
    places = [
        ("Naran", "naran", 34.9026, 73.6505),
        ("Lake Saif-ul-Malook", "saif-ul-malook", 34.8783, 73.6953),
        ("Ansoo Lake", "ansoo-lake", 34.8133, 73.7333),
        ("Nathia Gali", "nathia-gali", 34.07, 73.38),
        ("Ayubia", "ayubia", 34.0728, 73.4728),
    ]
    for name, slug, lat, lng in places:
        if slug == "naran":
            continue  # conftest pehle se daalta hai
        db_session.add(
            Destination(name=name, slug=slug, description="Test", latitude=lat, longitude=lng)
        )
    db_session.commit()
    ensure_geography(db_session)
    return db_session


@pytest.fixture
def admin_client(client, seeded):
    seeded.add(
        User(name="Admin", email=ADMIN[0], password_hash=hash_password(ADMIN[1]),
             role=Role.SUPER_ADMIN.value)
    )
    seeded.commit()
    return client


def header(client, email=ADMIN[0], password=ADMIN[1]):
    res = client.post("/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_geography_tree_with_counts(client, seeded):
    res = client.get("/geography")
    assert res.status_code == 200
    country = res.json()[0]
    assert country["name"] == "Pakistan"
    division = country["provinces"][0]["divisions"][0]
    assert division["name"] == "Hazara Division"
    counts = {d["slug"]: d["destinations"] for d in division["districts"]}
    assert counts["mansehra"] == 3
    assert counts["abbottabad"] == 2
    assert counts["haripur"] == 0


def test_ensure_geography_is_idempotent(seeded):
    ensure_geography(seeded)
    ensure_geography(seeded)
    assert seeded.query(District).count() == 6
    naran = seeded.query(Destination).filter_by(slug="naran").one()
    assert naran.district.slug == "mansehra"
    assert naran.category == "town"
    saif = seeded.query(Destination).filter_by(slug="saif-ul-malook").one()
    assert saif.parent.slug == "naran"
    assert saif.altitude_m == 3224
    assert saif.category == "lake"


def test_destination_filters_search_pagination(client, seeded):
    res = client.get("/destinations", params={"district": "abbottabad"})
    assert {d["slug"] for d in res.json()} == {"nathia-gali", "ayubia"}
    assert res.headers["x-total-count"] == "2"

    res = client.get("/destinations", params={"category": "lake"})
    assert {d["slug"] for d in res.json()} == {"saif-ul-malook", "ansoo-lake"}

    res = client.get("/destinations", params={"family_friendly": "true"})
    assert "ansoo-lake" not in {d["slug"] for d in res.json()}

    res = client.get("/destinations", params={"search": "saif"})
    assert [d["slug"] for d in res.json()] == ["saif-ul-malook"]

    res = client.get("/destinations", params={"limit": 2, "offset": 2, "sort": "name"})
    assert len(res.json()) == 2
    assert res.headers["x-total-count"] == "5"


def test_detail_enrichment_and_old_url(client, seeded):
    res = client.get("/destinations/saif-ul-malook")
    assert res.status_code == 200
    body = res.json()
    assert body["district"]["name"] == "Mansehra"
    assert body["district"]["division"] == "Hazara Division"
    assert body["district"]["country"] == "Pakistan"
    assert body["parent"]["slug"] == "naran"
    assert body["nearby"][0]["slug"] == "ansoo-lake"  # sab se qareeb
    assert body["nearby"][0]["distance_km"] < 10
    distances = [n["distance_km"] for n in body["nearby"]]
    assert distances == sorted(distances)

    res = client.get("/destinations/naran")
    assert {a["slug"] for a in res.json()["attractions"]} == {
        "saif-ul-malook", "ansoo-lake"
    }


def test_draft_hidden_from_public(admin_client, seeded):
    naran = seeded.query(Destination).filter_by(slug="naran").one()
    res = admin_client.patch(
        f"/admin/destinations/{naran.id}/status",
        json={"status": "draft"}, headers=header(admin_client),
    )
    assert res.status_code == 200
    assert admin_client.get("/destinations/naran").status_code == 404
    slugs = {d["slug"] for d in admin_client.get("/destinations").json()}
    assert "naran" not in slugs
    # Admin ko phir bhi dikhta hai.
    admin_slugs = {
        d["slug"]
        for d in admin_client.get("/admin/destinations", headers=header(admin_client)).json()
    }
    assert "naran" in admin_slugs


def test_admin_create_destination_with_audit(admin_client, seeded):
    district = seeded.query(District).filter_by(slug="abbottabad").one()
    res = admin_client.post(
        "/admin/destinations",
        json={
            "name": "Thandiani", "slug": "thandiani",
            "description": "Abbottabad ki unchi thandi jagah.",
            "latitude": 34.2453, "longitude": 73.3489,
            "district_id": district.id, "category": "hill_station",
            "family_suitable": True,
        },
        headers=header(admin_client),
    )
    assert res.status_code == 201
    assert res.json()["district"]["name"] == "Abbottabad"
    actions = [a.action for a in seeded.query(AuditLog).all()]
    assert "destination.created" in actions


def test_admin_validation_and_rbac(admin_client, seeded):
    # Ghalat coordinates aur ghalat category reject.
    bad = {"name": "X Place", "slug": "x-place", "description": "Test place",
           "latitude": 200, "longitude": 73}
    assert admin_client.post(
        "/admin/destinations", json=bad, headers=header(admin_client)
    ).status_code == 422
    bad = {**bad, "latitude": 34, "category": "castle"}
    assert admin_client.post(
        "/admin/destinations", json=bad, headers=header(admin_client)
    ).status_code == 422
    # Slug ka format bhi check hota hai.
    bad = {**bad, "category": "valley", "slug": "Bad Slug!"}
    assert admin_client.post(
        "/admin/destinations", json=bad, headers=header(admin_client)
    ).status_code == 422

    # Tourist admin kaam nahi kar sakta; moderator bhi destinations nahi.
    for email, role in [("t@test.com", Role.TOURIST), ("m@test.com", Role.MODERATOR)]:
        seeded.add(User(name="U", email=email, password_hash=hash_password("pass-12345"),
                        role=role.value))
    seeded.commit()
    for email in ("t@test.com", "m@test.com"):
        res = admin_client.get(
            "/admin/destinations", headers=header(admin_client, email, "pass-12345")
        )
        assert res.status_code == 403
    assert admin_client.get("/admin/destinations").status_code == 401


def test_soft_delete_keeps_record(admin_client, seeded):
    ayubia = seeded.query(Destination).filter_by(slug="ayubia").one()
    res = admin_client.delete(
        f"/admin/destinations/{ayubia.id}", headers=header(admin_client)
    )
    assert res.status_code == 204
    assert admin_client.get("/destinations/ayubia").status_code == 404
    seeded.expire_all()
    assert seeded.get(Destination, ayubia.id).deleted_at is not None


def test_geography_admin_add_district(admin_client, seeded):
    division_id = seeded.query(District).first().division_id
    res = admin_client.post(
        "/admin/geography/districts",
        json={"division_id": division_id, "name": "Upper Kohistan",
              "slug": "upper-kohistan"},
        headers=header(admin_client),
    )
    assert res.status_code == 201
    # Wahi slug dobara nahi ban sakta.
    res = admin_client.post(
        "/admin/geography/districts",
        json={"division_id": division_id, "name": "Upper Kohistan",
              "slug": "upper-kohistan"},
        headers=header(admin_client),
    )
    assert res.status_code == 400


def test_old_schema_database_survives_migration():
    """Purani (Module 1 se pehle wali) destinations table par naye columns
    add ho jayein aur purani row mehfooz rahe — Neon par yehi hoga."""
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    with engine.begin() as conn:
        conn.execute(text(
            "CREATE TABLE destinations (id INTEGER PRIMARY KEY, name VARCHAR(100),"
            " slug VARCHAR(100) UNIQUE, description TEXT, latitude FLOAT,"
            " longitude FLOAT, best_season VARCHAR(100), transport TEXT,"
            " packing_tips TEXT, local_tips TEXT, image_url VARCHAR(500),"
            " created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)"
        ))
        conn.execute(text(
            "INSERT INTO destinations (name, slug, description, latitude, longitude)"
            " VALUES ('Naran', 'naran', 'Purani row', 34.9, 73.65)"
        ))
    Base.metadata.create_all(engine)  # nayi tables (geography waghera)
    from main import DESTINATION_NEW_COLUMNS, migrate_columns
    import main as main_module

    original = main_module.engine
    main_module.engine = engine
    try:
        migrate_columns("destinations", DESTINATION_NEW_COLUMNS)
    finally:
        main_module.engine = original

    columns = {c["name"] for c in inspect(engine).get_columns("destinations")}
    assert {"district_id", "category", "status", "deleted_at"} <= columns
    session = sessionmaker(bind=engine)()
    naran = session.query(Destination).filter_by(slug="naran").one()
    assert naran.description == "Purani row"
    assert naran.status == "published"
    assert naran.category == "valley"
    ensure_geography(session)
    session.expire_all()
    assert session.query(Destination).filter_by(slug="naran").one().district.slug == "mansehra"
    session.close()
