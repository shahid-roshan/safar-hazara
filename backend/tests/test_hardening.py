"""Review fixes ke tests: JWT secret, rate-limit IP, moderation usool,
scope/draft leaks aur validation ki sakhti.

Ye woh maslay hain jo bahar ke review mein pakray gaye thay; har test
ek asal ghalti ko dobara aanay se rokta hai.
"""

from datetime import datetime, timedelta, timezone

import pytest
from starlette.requests import Request

from auth import client_ip, hash_password, resolve_jwt_secret
from main import SECURITY_HEADERS
from models import (
    Advisory,
    Destination,
    District,
    Division,
    Hotel,
    Province,
    Country,
    Report,
    Role,
    User,
)
from validation import check_http_url, check_image_url, like_pattern

PASSWORD = "test-password-123"


def make_user(db_session, email, role=Role.TOURIST):
    user = User(
        name="Test User",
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


# ---------- JWT secret ----------

def test_jwt_secret_required_with_real_database():
    # Asli (PostgreSQL) database ke saath secret na ho to server
    # shuru hi nahi hona chahiye — DATABASE_URL chabi nahi banta.
    with pytest.raises(RuntimeError, match="JWT_SECRET"):
        resolve_jwt_secret(None, "postgresql://user:pass@host/db")
    with pytest.raises(RuntimeError, match="JWT_SECRET"):
        resolve_jwt_secret("   ", "postgresql+psycopg://user:pass@host/db")


def test_jwt_secret_dev_fallback_only_for_sqlite():
    dev = resolve_jwt_secret(None, "sqlite://")
    assert "dev" in dev
    assert resolve_jwt_secret(None, None) == dev
    assert resolve_jwt_secret("", "") == dev


def test_jwt_secret_set_value_is_used_and_trimmed():
    secret = "x" * 40
    assert resolve_jwt_secret(f"  {secret}  ", "postgresql://h/db") == secret


# ---------- Rate limit ka IP (proxy ke peeche) ----------

def _request(headers):
    scope = {
        "type": "http",
        "headers": [(k.lower().encode(), v.encode()) for k, v in headers.items()],
        "client": ("10.0.0.1", 1234),
    }
    return Request(scope)


def test_client_ip_prefers_proxy_headers():
    assert client_ip(_request({"x-real-ip": "203.0.113.7"})) == "203.0.113.7"
    assert (
        client_ip(_request({"x-forwarded-for": "198.51.100.9, 10.0.0.1"}))
        == "198.51.100.9"
    )


def test_client_ip_rejects_garbage_header():
    assert client_ip(_request({"x-real-ip": "not-an-ip"})) == "10.0.0.1"
    assert client_ip(_request({})) == "10.0.0.1"


# ---------- Search wildcard aur URL validation ----------

def test_like_pattern_escapes_wildcards():
    assert like_pattern("100%_x\\") == "%100\\%\\_x\\\\%"


def test_search_percent_is_literal(client, db_session):
    db_session.add(
        Destination(
            name="Percent % Wala", slug="percent-wala", description="Test",
            latitude=34.9, longitude=73.6,
        )
    )
    db_session.commit()
    body = client.get("/destinations", params={"search": "%"}).json()
    # % wildcard hota to saari jaghein aa jati; ab sirf wohi jiss ke
    # naam mein asal % hai.
    assert [place["slug"] for place in body] == ["percent-wala"]


def test_url_validators_reject_script_schemes():
    with pytest.raises(ValueError):
        check_image_url("javascript:alert(1)")
    with pytest.raises(ValueError):
        check_http_url("javascript:alert(1)")
    assert check_image_url("/naran.jpg") == "/naran.jpg"
    assert check_image_url("https://example.com/a.jpg")
    assert check_http_url("https://example.com/evidence")


# ---------- Legacy report bhi verification se guzarti hai ----------

def test_legacy_report_duplicate_pending_blocked(client):
    payload = {"status": "open", "reporter_name": "Ali", "note": "Rasta saaf"}
    assert client.post("/destinations/naran/reports", json=payload).status_code == 201
    assert client.post("/destinations/naran/reports", json=payload).status_code == 409


def test_destination_status_uses_verification_expiry(client, db_session):
    # Report 3 din pehle bheji gayi, moderator ne aaj approve ki:
    # segment status ki tarah destination status bhi taaza hai.
    now = datetime.now(timezone.utc)
    db_session.add(
        Report(
            destination_id=1,
            status="closed",
            reporter_name="Ali",
            verification_status="approved",
            created_at=now - timedelta(hours=72),
            moderated_at=now,
            expires_at=now + timedelta(hours=48),
        )
    )
    db_session.commit()
    body = client.get("/destinations/naran/reports").json()
    assert body["current_status"] == "closed"


# ---------- Security headers har jawab par ----------

def test_security_headers_on_413_and_404(client):
    big = client.post(
        "/destinations/naran/reports",
        content=b"x" * 1_000_001,
        headers={"Content-Type": "application/json"},
    )
    assert big.status_code == 413
    for name in SECURITY_HEADERS:
        assert big.headers[name] == SECURITY_HEADERS[name]
    missing = client.get("/destinations/nowhere")
    assert missing.status_code == 404
    for name in SECURITY_HEADERS:
        assert missing.headers[name] == SECURITY_HEADERS[name]


# ---------- Draft jagah ka data public nahi hota ----------

def _geography(db_session):
    country = Country(name="Pakistan", slug="pakistan")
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
    return district


def test_hotel_at_draft_destination_is_hidden(client, db_session):
    draft = Destination(
        name="Draft Jagah", slug="draft-jagah", description="Test",
        latitude=34.9, longitude=73.6, status="draft",
    )
    db_session.add(draft)
    db_session.flush()
    hotel = Hotel(
        destination_id=draft.id, name="Chhupa Hotel",
        price_min=5000, price_max=9000, status="published",
    )
    db_session.add(hotel)
    db_session.commit()
    assert client.get("/hotels").json() == []
    assert client.get(f"/hotels/{hotel.id}").status_code == 404
    assert client.get(f"/hotels/{hotel.id}/reviews").status_code == 404
    layers = client.get("/map/layers").json()
    assert layers["hotels"] == []


def test_advisory_scope_does_not_leak_to_sibling_destination(client, db_session):
    district = _geography(db_session)
    naran = db_session.query(Destination).filter_by(slug="naran").one()
    naran.district_id = district.id
    other = Destination(
        name="Kaghan", slug="kaghan", description="Test",
        latitude=34.77, longitude=73.52, district_id=district.id,
    )
    db_session.add(other)
    db_session.flush()
    now = datetime.now(timezone.utc)
    db_session.add_all([
        Advisory(
            title="Sirf Naran ki advisory", body="Ye sirf Naran ke liye hai.",
            district_id=district.id, destination_id=naran.id,
            status="published", starts_at=now - timedelta(hours=1),
            published_at=now,
        ),
        Advisory(
            title="Poore district ki advisory", body="Ye district ke liye hai.",
            district_id=district.id, destination_id=None,
            status="published", starts_at=now - timedelta(hours=1),
            published_at=now,
        ),
    ])
    db_session.commit()
    titles = [
        item["title"]
        for item in client.get(
            "/advisories", params={"destination_id": other.id}
        ).json()
    ]
    assert titles == ["Poore district ki advisory"]


# ---------- Booking guest email aur review dobara faisla ----------

def test_booking_rejects_bad_guest_email(client, db_session):
    hotel = Hotel(
        destination_id=1, name="Test Hotel", price_min=5000, price_max=9000
    )
    db_session.add(hotel)
    db_session.commit()
    from validation import pk_today

    response = client.post(
        f"/hotels/{hotel.id}/booking-requests",
        json={
            "guest_name": "Ali",
            "guest_phone": "0341-1234567",
            "guest_email": "ye-email-nahi-hai",
            "check_in": str(pk_today() + timedelta(days=2)),
            "check_out": str(pk_today() + timedelta(days=3)),
            "guests": 2,
            "rooms_requested": 1,
        },
    )
    assert response.status_code == 422


def test_review_same_decision_twice_is_409(client, db_session):
    make_user(db_session, "ali@test.pk")
    make_user(db_session, "mod@test.pk", role=Role.MODERATOR)
    ali = header_for(client, "ali@test.pk")
    mod = header_for(client, "mod@test.pk")
    review = client.post(
        "/destinations/naran/reviews",
        json={
            "rating": 5,
            "title": "Zabardast",
            "body": "Bohat khoobsurat jagah hai, safar yaadgar raha.",
        },
        headers=ali,
    ).json()
    first = client.patch(
        f"/admin/reviews/{review['id']}",
        json={"status": "approved"},
        headers=mod,
    )
    assert first.status_code == 200
    second = client.patch(
        f"/admin/reviews/{review['id']}",
        json={"status": "approved"},
        headers=mod,
    )
    assert second.status_code == 409
