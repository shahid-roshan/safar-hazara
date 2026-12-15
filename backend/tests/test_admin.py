"""Admin login aur dashboard endpoints ke tests.

Admin user test database mein haath se banta hai (bilkul waisay jaisay
ensure_admin() live server par env variables se banata hai).
"""
import pytest

from main import hash_password
from models import Role, User

ADMIN_EMAIL = "admin@test.com"
ADMIN_PASSWORD = "test-pass-123"


@pytest.fixture
def admin_client(client, db_session):
    db_session.add(
        User(
            name="Admin",
            email=ADMIN_EMAIL,
            password_hash=hash_password(ADMIN_PASSWORD),
            role=Role.SUPER_ADMIN.value,
        )
    )
    db_session.commit()
    return client


def login(client, password=ADMIN_PASSWORD):
    return client.post("/auth/login", json={"email": ADMIN_EMAIL, "password": password})


def auth_header(client):
    response = login(client)
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_login_wrong_password_rejected(admin_client):
    response = login(admin_client, password="bilkul-ghalat")
    assert response.status_code == 401


def test_login_unknown_email_rejected(admin_client):
    response = admin_client.post(
        "/auth/login", json={"email": "koi@nahi.com", "password": ADMIN_PASSWORD}
    )
    assert response.status_code == 401


def test_admin_endpoints_need_token(admin_client):
    response = admin_client.get("/admin/stats")
    assert response.status_code in (401, 403)


def test_admin_endpoints_reject_bad_token(admin_client):
    response = admin_client.get(
        "/admin/stats", headers={"Authorization": "Bearer ghalat-token"}
    )
    assert response.status_code == 401


def test_stats_with_token(admin_client):
    response = admin_client.get("/admin/stats", headers=auth_header(admin_client))
    assert response.status_code == 200
    body = response.json()
    assert body["destinations"] == 1  # conftest sirf Naran daalta hai
    assert body["hotels"] == 0
    assert body["reports"] == 0


NEW_DESTINATION = {
    "name": "Thandiani",
    "slug": "thandiani",
    "description": "Abbottabad ke paas thanda hill station.",
    "latitude": 34.22,
    "longitude": 73.35,
    "best_season": "May se September",
    "image_url": "/thandiani.jpg",
}


def test_create_destination_with_token(admin_client):
    response = admin_client.post(
        "/admin/destinations", json=NEW_DESTINATION, headers=auth_header(admin_client)
    )
    assert response.status_code == 201
    assert response.json()["slug"] == "thandiani"
    # Public list mein bhi aa gayi
    slugs = [d["slug"] for d in admin_client.get("/destinations").json()]
    assert "thandiani" in slugs


def test_create_destination_duplicate_slug_rejected(admin_client):
    headers = auth_header(admin_client)
    assert admin_client.post("/admin/destinations", json=NEW_DESTINATION, headers=headers).status_code == 201
    response = admin_client.post("/admin/destinations", json=NEW_DESTINATION, headers=headers)
    assert response.status_code == 400


def test_create_destination_without_token_rejected(admin_client):
    response = admin_client.post("/admin/destinations", json=NEW_DESTINATION)
    assert response.status_code in (401, 403)


def test_update_and_delete_destination(admin_client):
    headers = auth_header(admin_client)
    created = admin_client.post("/admin/destinations", json=NEW_DESTINATION, headers=headers).json()
    changed = {**NEW_DESTINATION, "name": "Thandiani Top"}
    response = admin_client.put(f"/admin/destinations/{created['id']}", json=changed, headers=headers)
    assert response.status_code == 200
    assert response.json()["name"] == "Thandiani Top"
    assert admin_client.delete(f"/admin/destinations/{created['id']}", headers=headers).status_code == 204
    assert admin_client.get("/destinations/thandiani").status_code == 404


def test_admin_can_moderate_reports(admin_client):
    headers = auth_header(admin_client)
    # Pehle ek public report banti hai
    created = admin_client.post(
        "/destinations/naran/reports",
        json={"status": "closed", "reporter_name": "Tester", "note": "Baraf hai"},
    )
    assert created.status_code == 201
    report_id = created.json()["id"]
    # Admin list mein dikhti hai, jagah ke naam ke saath
    reports = admin_client.get("/admin/reports", headers=headers).json()
    assert len(reports) == 1
    assert reports[0]["destination_name"] == "Naran"
    # Admin use delete kar sakta hai
    assert admin_client.delete(f"/admin/reports/{report_id}", headers=headers).status_code == 204
    assert admin_client.get("/admin/reports", headers=headers).json() == []
