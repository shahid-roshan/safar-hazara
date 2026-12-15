"""Module 1 (Users + Roles + Auth) ke tests.

Register, login, refresh rotation, logout, RBAC (kis role ko kya ijazat
hai), super admin ke user-management kaam aur audit log — sab yahan check
hota hai. Har test ko conftest se naya khaali database milta hai.
"""
import pytest
from sqlalchemy import select

from main import hash_password
from models import AuditLog, Role, User

SUPER_EMAIL = "super@test.com"
SUPER_PASSWORD = "super-secret-1"


def make_user(db_session, email, role=Role.TOURIST, password="password-123", name="Test User"):
    user = User(
        name=name,
        email=email,
        password_hash=hash_password(password),
        role=role.value,
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


def login(client, email, password="password-123"):
    return client.post("/auth/login", json={"email": email, "password": password})


def header_for(client, email, password="password-123"):
    response = login(client, email, password)
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture
def super_client(client, db_session):
    make_user(db_session, SUPER_EMAIL, Role.SUPER_ADMIN, SUPER_PASSWORD, "Super Admin")
    return client


# ---------- Register ----------

def test_register_creates_tourist_and_returns_tokens(client):
    response = client.post(
        "/auth/register",
        json={"name": "Ali Raza", "email": "Ali@Test.com", "password": "password-123"},
    )
    assert response.status_code == 201
    body = response.json()
    assert body["access_token"] and body["refresh_token"]
    assert body["user"]["email"] == "ali@test.com"  # email hamesha chhoti haroof mein
    assert body["user"]["role"] == "tourist"
    assert body["user"]["is_active"] is True


def test_register_duplicate_email_conflict(client):
    payload = {"name": "Ali", "email": "ali@test.com", "password": "password-123"}
    assert client.post("/auth/register", json=payload).status_code == 201
    assert client.post("/auth/register", json=payload).status_code == 409


def test_register_rejects_short_password_and_bad_email(client):
    short = client.post(
        "/auth/register",
        json={"name": "Ali", "email": "ali@test.com", "password": "short"},
    )
    assert short.status_code == 422
    bad_email = client.post(
        "/auth/register",
        json={"name": "Ali", "email": "ali-test.com", "password": "password-123"},
    )
    assert bad_email.status_code == 422


def test_register_cannot_choose_own_role(client):
    # Form mein role bhej bhi dein to account tourist hi banta hai —
    # bara role sirf super admin deta hai.
    response = client.post(
        "/auth/register",
        json={
            "name": "Chalak",
            "email": "chalak@test.com",
            "password": "password-123",
            "role": "super_admin",
        },
    )
    assert response.status_code == 201
    assert response.json()["user"]["role"] == "tourist"


# ---------- Login / me ----------

def test_login_returns_profile_with_role(client, db_session):
    make_user(db_session, "mod@test.com", Role.MODERATOR)
    response = login(client, "mod@test.com")
    assert response.status_code == 200
    assert response.json()["user"]["role"] == "moderator"


def test_login_wrong_password_and_unknown_email_same_message(client, db_session):
    make_user(db_session, "ali@test.com")
    wrong = login(client, "ali@test.com", "ghalat-password")
    unknown = login(client, "koi@nahi.com", "password-123")
    assert wrong.status_code == unknown.status_code == 401
    # Ek hi jawab — pata nahi chalta account hai ya nahi.
    assert wrong.json()["detail"] == unknown.json()["detail"]


def test_me_returns_current_user(client, db_session):
    make_user(db_session, "ali@test.com", name="Ali Raza")
    response = client.get("/auth/me", headers=header_for(client, "ali@test.com"))
    assert response.status_code == 200
    assert response.json()["name"] == "Ali Raza"


def test_me_without_token_rejected(client):
    assert client.get("/auth/me").status_code == 401


def test_suspended_user_cannot_login(client, db_session):
    user = make_user(db_session, "band@test.com")
    user.is_active = False
    db_session.commit()
    assert login(client, "band@test.com").status_code == 401


def test_login_rate_limited(client, db_session):
    make_user(db_session, "target@test.com")
    for _ in range(10):
        assert login(client, "target@test.com", "ghalat-password").status_code == 401
    # Gyarhveen koshish par hadh lag jati hai, sahi password par bhi.
    assert login(client, "target@test.com").status_code == 429


# ---------- Refresh rotation / logout ----------

def test_refresh_rotates_and_old_token_dies(client, db_session):
    make_user(db_session, "ali@test.com")
    first = login(client, "ali@test.com").json()
    refreshed = client.post("/auth/refresh", json={"refresh_token": first["refresh_token"]})
    assert refreshed.status_code == 200
    second = refreshed.json()
    assert second["refresh_token"] != first["refresh_token"]
    # Purana refresh token dobara nahi chalta.
    again = client.post("/auth/refresh", json={"refresh_token": first["refresh_token"]})
    assert again.status_code == 401
    # Naya wala chalta hai.
    third = client.post("/auth/refresh", json={"refresh_token": second["refresh_token"]})
    assert third.status_code == 200


def test_logout_revokes_refresh_token(client, db_session):
    make_user(db_session, "ali@test.com")
    tokens = login(client, "ali@test.com").json()
    assert client.post("/auth/logout", json={"refresh_token": tokens["refresh_token"]}).status_code == 204
    assert client.post("/auth/refresh", json={"refresh_token": tokens["refresh_token"]}).status_code == 401


def test_refresh_garbage_token_rejected(client):
    assert client.post("/auth/refresh", json={"refresh_token": "x" * 40}).status_code == 401


# ---------- RBAC ----------

def test_tourist_blocked_from_admin(client, db_session):
    make_user(db_session, "tourist@test.com", Role.TOURIST)
    headers = header_for(client, "tourist@test.com")
    assert client.get("/admin/stats", headers=headers).status_code == 403
    assert client.get("/admin/reports", headers=headers).status_code == 403
    assert client.get("/admin/users", headers=headers).status_code == 403


def test_moderator_can_moderate_but_not_manage(client, db_session):
    make_user(db_session, "mod@test.com", Role.MODERATOR)
    headers = header_for(client, "mod@test.com")
    assert client.get("/admin/stats", headers=headers).status_code == 200
    assert client.get("/admin/reports", headers=headers).status_code == 200
    # Destinations banana moderator ka kaam nahi.
    created = client.post(
        "/admin/destinations",
        json={
            "name": "Thandiani", "slug": "thandiani", "description": "Test jagah",
            "latitude": 34.2, "longitude": 73.3,
        },
        headers=headers,
    )
    assert created.status_code == 403
    # Users ki list bhi sirf super admin ki hai.
    assert client.get("/admin/users", headers=headers).status_code == 403


def test_regional_admin_can_manage_content_but_not_users(client, db_session):
    make_user(db_session, "region@test.com", Role.REGIONAL_ADMIN)
    headers = header_for(client, "region@test.com")
    assert client.get("/admin/stats", headers=headers).status_code == 200
    created = client.post(
        "/admin/destinations",
        json={
            "name": "Thandiani", "slug": "thandiani", "description": "Test jagah",
            "latitude": 34.2, "longitude": 73.3,
        },
        headers=headers,
    )
    assert created.status_code == 201
    assert client.get("/admin/users", headers=headers).status_code == 403


def test_role_change_takes_effect_immediately(client, db_session):
    """Token purana ho tab bhi naya role foran lagta hai (role DB se aata hai)."""
    user = make_user(db_session, "ali@test.com", Role.TOURIST)
    headers = header_for(client, "ali@test.com")
    assert client.get("/admin/stats", headers=headers).status_code == 403
    user.role = Role.MODERATOR.value
    db_session.commit()
    assert client.get("/admin/stats", headers=headers).status_code == 200


# ---------- Super admin: users management + audit ----------

def test_super_admin_lists_users_paginated(super_client, db_session):
    for i in range(3):
        make_user(db_session, f"user{i}@test.com")
    headers = header_for(super_client, SUPER_EMAIL, SUPER_PASSWORD)
    body = super_client.get("/admin/users?limit=2&offset=0", headers=headers).json()
    assert body["total"] == 4  # super admin + 3 users
    assert len(body["items"]) == 2
    page2 = super_client.get("/admin/users?limit=2&offset=2", headers=headers).json()
    assert len(page2["items"]) == 2
    found = super_client.get("/admin/users?search=user1", headers=headers).json()
    assert found["total"] == 1 and found["items"][0]["email"] == "user1@test.com"


def test_super_admin_changes_role_and_audit_written(super_client, db_session):
    user = make_user(db_session, "ali@test.com")
    headers = header_for(super_client, SUPER_EMAIL, SUPER_PASSWORD)
    response = super_client.patch(
        f"/admin/users/{user.id}/role", json={"role": "hotel_owner"}, headers=headers
    )
    assert response.status_code == 200
    assert response.json()["role"] == "hotel_owner"
    audit = db_session.scalar(select(AuditLog).where(AuditLog.action == "user.role_changed"))
    assert audit is not None
    assert audit.entity_id == user.id
    assert "tourist -> hotel_owner" in audit.details


def test_super_admin_suspends_user_and_tokens_die(super_client, db_session):
    user = make_user(db_session, "ali@test.com")
    tokens = login(super_client, "ali@test.com").json()
    headers = header_for(super_client, SUPER_EMAIL, SUPER_PASSWORD)
    response = super_client.patch(
        f"/admin/users/{user.id}/status", json={"is_active": False}, headers=headers
    )
    assert response.status_code == 200
    assert response.json()["is_active"] is False
    # Login band, purana refresh token bhi band, purana access token bhi band.
    assert login(super_client, "ali@test.com").status_code == 401
    assert super_client.post(
        "/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    ).status_code == 401
    assert super_client.get(
        "/auth/me", headers={"Authorization": f"Bearer {tokens['access_token']}"}
    ).status_code == 401
    audit = db_session.scalar(select(AuditLog).where(AuditLog.action == "user.suspended"))
    assert audit is not None and audit.entity_id == user.id
    # Wapas active karne par login phir chalta hai.
    super_client.patch(f"/admin/users/{user.id}/status", json={"is_active": True}, headers=headers)
    assert login(super_client, "ali@test.com").status_code == 200


def test_super_admin_cannot_demote_or_suspend_self(super_client, db_session):
    headers = header_for(super_client, SUPER_EMAIL, SUPER_PASSWORD)
    me = super_client.get("/auth/me", headers=headers).json()
    demote = super_client.patch(
        f"/admin/users/{me['id']}/role", json={"role": "tourist"}, headers=headers
    )
    assert demote.status_code == 400
    suspend = super_client.patch(
        f"/admin/users/{me['id']}/status", json={"is_active": False}, headers=headers
    )
    assert suspend.status_code == 400


def test_change_role_unknown_user_404(super_client):
    headers = header_for(super_client, SUPER_EMAIL, SUPER_PASSWORD)
    response = super_client.patch(
        "/admin/users/9999/role", json={"role": "moderator"}, headers=headers
    )
    assert response.status_code == 404


def test_invalid_role_rejected(super_client, db_session):
    user = make_user(db_session, "ali@test.com")
    headers = header_for(super_client, SUPER_EMAIL, SUPER_PASSWORD)
    response = super_client.patch(
        f"/admin/users/{user.id}/role", json={"role": "king"}, headers=headers
    )
    assert response.status_code == 422
