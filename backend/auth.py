"""Authentication aur role-based access (Module 1: Users + Roles).

Tareeqa:
- Register par account banta hai, role hamesha "tourist" se shuru hota hai.
  Bara role sirf super admin dashboard se deta hai.
- Login par do token milte hain: access token (JWT, 1 ghanta) jo har
  request ke saath jata hai, aur refresh token (30 din) jo naya access
  token lene ke kaam aata hai. Refresh token database mein sirf hash ki
  shakal mein rehta hai aur har istemal par badal jata hai (rotation).
- Har protected request par user database se parha jata hai, is liye role
  badalna ya suspend karna foran asar karta hai — purana token bhi naya
  role nahi de sakta.
"""

import hashlib
import hmac
import ipaddress
import logging
import os
import re
import secrets
import threading
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from typing import Literal

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from database import SessionLocal
from models import AuditLog, RefreshToken, Role, User
from validation import like_pattern

logger = logging.getLogger(__name__)


def resolve_jwt_secret(
    jwt_secret: str | None, database_url: str | None
) -> str:
    """Token sign karne ki chabi tay karta hai.

    Usool saaf hai:
    - JWT_SECRET set ho to wahi istemal hota hai (aage peeche ki khaali
      jagah kaat kar).
    - Asli database (PostgreSQL/Neon) ke saath JWT_SECRET na ho to
      server shuru hi nahi hota — DATABASE_URL ko chabi banana kabhi
      theek nahi, kyun ke database ka address kai jagah nazar aa sakta
      hai aur phir koi bhi jaali token bana sakta hai.
    - Sirf local/test (SQLite ya DATABASE_URL hi nahi) par ek wazeh
      dev-only chabi chalti hai, warning ke saath, taake tests aur
      local kaam bina setting ke chalein lekin live par kabhi na chale.
    """
    secret = (jwt_secret or "").strip()
    if secret:
        if len(secret) < 32:
            logger.warning(
                "JWT_SECRET chhota hai (%d harf); kam az kam 32 harf ki "
                "lambi random string rakhein.",
                len(secret),
            )
        return secret
    database_url = (database_url or "").strip()
    if database_url and not database_url.lower().startswith("sqlite"):
        raise RuntimeError(
            "JWT_SECRET set nahi hai. Live server par ye lazmi hai: "
            "environment mein ek lambi random string JWT_SECRET ke naam "
            "se rakhein (masalan Vercel ki settings mein). "
            "DATABASE_URL token ki chabi ke tor par istemal nahi hota."
        )
    logger.warning(
        "JWT_SECRET set nahi — sirf local/test ke liye dev chabi "
        "istemal ho rahi hai. Live par JWT_SECRET lazmi rakhein."
    )
    return "safar-hazara-dev-only-secret-not-for-production"


def _positive_env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        value = int(raw)
    except ValueError:
        raise RuntimeError(f"{name} number hona chahiye, '{raw}' nahi.") from None
    if value <= 0:
        raise RuntimeError(f"{name} zero se bara hona chahiye.")
    return value


# Token ki chabi server ki mehfooz setting se aati hai, code mein nahi likhi.
JWT_SECRET = resolve_jwt_secret(os.getenv("JWT_SECRET"), os.getenv("DATABASE_URL"))
ACCESS_TOKEN_MINUTES = _positive_env_int("ACCESS_TOKEN_MINUTES", 60)
REFRESH_TOKEN_DAYS = _positive_env_int("REFRESH_TOKEN_DAYS", 30)

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
# Pakistani number ki naram si shakal: 03xx, +92, landline — sab chalega,
# bas huroof aur bohat chhota number nahi chalega. (hotels/transport bhi
# yehi pattern istemal karte hain.)
PHONE_PATTERN = re.compile(r"^\+?[0-9][0-9\s\-]{6,18}$")

# Login fail ho to hamesha yehi ek jawab — is se pata nahi chalta ke email
# maujood hai ya password ghalat hai (user enumeration se bachao).
LOGIN_FAILED = "Email ya password ghalat hai"


# ---------- Password hashing ----------
# Password seedha kabhi save nahi hota. Har password ke saath ek random "salt"
# mila kar PBKDF2 hash banta hai; database mein sirf "salt$hash" save hota hai.

def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 200_000).hex()
    return f"{salt}${digest}"


def verify_password(password: str, stored: str) -> bool:
    try:
        salt, digest = stored.split("$")
    except ValueError:
        return False
    new_digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 200_000).hex()
    return hmac.compare_digest(new_digest, digest)


# Ek farzi hash, taake email maujood na ho tab bhi password check jitna hi
# waqt lage aur jawab ke waqt se email ka pata na chale.
_DUMMY_HASH = hash_password(secrets.token_hex(16))


# ---------- Rate limiting ----------
# Login/register par baar baar koshish rokne ke liye chhoti si in-memory
# hadh. Ek hi server process ke liye kaafi hai; zyada servers hon to ye
# Redis par chali jayegi.

class RateLimiter:
    def __init__(self, max_attempts: int, window_seconds: int):
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        self._attempts: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str) -> None:
        now = time.monotonic()
        with self._lock:
            # Purani keys saaf karte rehte hain taake har naye email/IP
            # par memory hamesha ke liye na barhti jaye.
            if len(self._attempts) > 1000:
                stale = [
                    old_key
                    for old_key, old in self._attempts.items()
                    if not old or old[-1] <= now - self.window_seconds
                ]
                for old_key in stale:
                    del self._attempts[old_key]
            attempts = self._attempts[key]
            while attempts and attempts[0] <= now - self.window_seconds:
                attempts.popleft()
            if len(attempts) >= self.max_attempts:
                raise HTTPException(
                    status_code=429,
                    detail="Bohat zyada koshishen ho gayi hain. Thodi dair baad dobara koshish karein.",
                )
            attempts.append(now)


login_limiter = RateLimiter(max_attempts=10, window_seconds=5 * 60)
refresh_limiter = RateLimiter(max_attempts=60, window_seconds=10 * 60)
register_limiter = RateLimiter(max_attempts=10, window_seconds=60 * 60)


def client_ip(request: Request) -> str:
    """Rate limit ke liye client ka IP.

    Live server Vercel (proxy) ke peeche hai: wahan request.client
    proxy ka address hota hai, is liye asal client x-real-ip /
    x-forwarded-for header mein aata hai — warna saare users ek hi
    rate-limit bucket mein gir jate. Header ki value pehle IP ki
    shakal mein check hoti hai; ghalat shakal ho to seedha connection
    wala address istemal hota hai. (Apna server seedha internet par
    lagayein to ye headers client khud bhi bhej sakta hai — wahan
    proxy ko inhein overwrite karna chahiye, Vercel ye khud karta hai.)
    """
    candidates = []
    real_ip = request.headers.get("x-real-ip")
    if real_ip:
        candidates.append(real_ip.strip())
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        candidates.append(forwarded.split(",")[0].strip())
    for candidate in candidates:
        try:
            return str(ipaddress.ip_address(candidate))
        except ValueError:
            continue
    return request.client.host if request.client else "unknown"


# ---------- Tokens ----------

def create_access_token(user: User) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user.email,
        "uid": user.id,
        "role": user.role,
        "type": "access",
        "iat": now,
        "exp": now + timedelta(minutes=ACCESS_TOKEN_MINUTES),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm="HS256")


def _hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode()).hexdigest()


def create_refresh_token(db: Session, user: User) -> str:
    """Naya refresh token banata hai; database mein sirf hash jata hai."""
    raw_token = secrets.token_urlsafe(48)
    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=_hash_token(raw_token),
            expires_at=datetime.now(timezone.utc) + timedelta(days=REFRESH_TOKEN_DAYS),
        )
    )
    db.commit()
    return raw_token


def revoke_refresh_token(db: Session, raw_token: str) -> None:
    record = db.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == _hash_token(raw_token))
    )
    if record is not None and record.revoked_at is None:
        record.revoked_at = datetime.now(timezone.utc)
        db.commit()


def revoke_all_refresh_tokens(db: Session, user_id: int) -> None:
    now = datetime.now(timezone.utc)
    records = db.scalars(
        select(RefreshToken).where(
            RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None)
        )
    ).all()
    for record in records:
        record.revoked_at = now
    db.commit()


# ---------- Dependencies: current user aur role check ----------

bearer_scheme = HTTPBearer(auto_error=False)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Token check karke asal user database se lata hai.

    User suspend ho chuka ho ya delete, to purana token bhi kaam nahi karta.
    """
    if credentials is None:
        raise HTTPException(status_code=401, detail="Login dobara karein")
    try:
        payload = jwt.decode(credentials.credentials, JWT_SECRET, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise HTTPException(
            status_code=401, detail="Login dobara karein"
        ) from None
    if payload.get("type") != "access":
        raise HTTPException(status_code=401, detail="Login dobara karein")

    user = db.scalar(select(User).where(User.email == payload.get("sub")))
    if user is None or not user.is_active:
        raise HTTPException(status_code=401, detail="Login dobara karein")
    return user


def get_optional_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User | None:
    """Login ho to user, na ho to None — guest ke liye darwaza band nahi.

    Road report jaisi jagah guest bhi bhej sakta hai; login wala bheje to
    report us ke account se jud jati hai. Ghalat/expired token par bhi
    guest hi maana jata hai, error nahi aata.
    """
    if credentials is None:
        return None
    try:
        return get_current_user(credentials, db)
    except HTTPException:
        return None


def require_roles(*roles: Role):
    """Dependency factory: sirf diye gaye roles ko aage jane deta hai.

    Misal: Depends(require_roles(Role.SUPER_ADMIN)) — tourist ya moderator
    aaye to 403, token hi na ho to 401.
    """

    def dependency(user: User = Depends(get_current_user)) -> User:
        if user.role not in {role.value for role in roles}:
            raise HTTPException(
                status_code=403, detail="Is kaam ki ijazat aap ke role ko nahi hai"
            )
        return user

    return dependency


def write_audit(
    db: Session, actor: User, action: str, entity_type: str, entity_id: int, details: str
) -> None:
    db.add(
        AuditLog(
            actor_id=actor.id,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            details=details,
        )
    )


# ---------- Schemas ----------

class RegisterIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=2, max_length=100)
    email: str = Field(min_length=3, max_length=100)
    password: str = Field(min_length=8, max_length=100)
    phone: str | None = Field(default=None, max_length=30)

    @field_validator("email")
    @classmethod
    def email_must_look_valid(cls, value: str) -> str:
        value = value.lower()
        if not EMAIL_PATTERN.match(value):
            raise ValueError("Email ka format theek nahi hai")
        return value

    @field_validator("phone")
    @classmethod
    def phone_must_look_valid(cls, value: str | None) -> str | None:
        if value and not PHONE_PATTERN.match(value):
            raise ValueError("Phone number theek likhein, masalan 03xx-xxxxxxx")
        return value


class LoginIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    email: str = Field(min_length=3, max_length=100)
    password: str = Field(min_length=1, max_length=100)

    @field_validator("email")
    @classmethod
    def email_lowercase(cls, value: str) -> str:
        return value.lower()


class RefreshIn(BaseModel):
    refresh_token: str = Field(min_length=10, max_length=200)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: str
    phone: str | None = None
    role: str
    is_active: bool
    created_at: datetime


class AuthOut(BaseModel):
    access_token: str
    refresh_token: str
    token_type: Literal["bearer"] = "bearer"
    user: UserOut


def auth_response(db: Session, user: User) -> AuthOut:
    return AuthOut(
        access_token=create_access_token(user),
        refresh_token=create_refresh_token(db, user),
        user=UserOut.model_validate(user),
    )


# ---------- Auth endpoints ----------

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=AuthOut, status_code=201)
def register(data: RegisterIn, request: Request, db: Session = Depends(get_db)):
    register_limiter.check(f"register:{client_ip(request)}")
    if db.scalar(select(User).where(User.email == data.email)) is not None:
        raise HTTPException(status_code=409, detail="Is email par account pehle se maujood hai")
    user = User(
        name=data.name,
        email=data.email,
        phone=data.phone,
        password_hash=hash_password(data.password),
        role=Role.TOURIST.value,
        is_active=True,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        # Do register ek hi waqt mein ek email par aayein to database
        # dusre ko rokta hai; woh 500 nahi, saaf 409 hai.
        db.rollback()
        raise HTTPException(
            status_code=409, detail="Is email par account pehle se maujood hai"
        ) from None
    db.refresh(user)
    return auth_response(db, user)


@router.post("/login", response_model=AuthOut)
def login(data: LoginIn, request: Request, db: Session = Depends(get_db)):
    login_limiter.check(f"login:{client_ip(request)}:{data.email}")
    user = db.scalar(select(User).where(User.email == data.email))
    # Email na ho tab bhi farzi hash check hota hai taake jawab ke waqt se
    # pata na chale ke account maujood hai ya nahi.
    password_ok = verify_password(
        data.password, user.password_hash if user is not None else _DUMMY_HASH
    )
    if user is None or not password_ok or not user.is_active:
        raise HTTPException(status_code=401, detail=LOGIN_FAILED)
    return auth_response(db, user)


@router.post("/refresh", response_model=AuthOut)
def refresh(data: RefreshIn, request: Request, db: Session = Depends(get_db)):
    """Purana refresh token de kar naya jora (access + refresh) leta hai.

    Purana token usi waqt revoke ho jata hai, is liye chori hua token
    dobara istemal ho to reject ho jata hai.
    """
    refresh_limiter.check(f"refresh:{client_ip(request)}")
    record = db.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == _hash_token(data.refresh_token))
    )
    now = datetime.now(timezone.utc)
    if record is None or record.revoked_at is not None:
        raise HTTPException(status_code=401, detail="Login dobara karein")
    expires_at = record.expires_at
    if expires_at.tzinfo is None:  # SQLite timezone nahi rakhta
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= now:
        raise HTTPException(status_code=401, detail="Login dobara karein")

    user = db.get(User, record.user_id)
    if user is None or not user.is_active:
        raise HTTPException(status_code=401, detail="Login dobara karein")

    record.revoked_at = now
    db.commit()
    return auth_response(db, user)


@router.post("/logout", status_code=204)
def logout(data: RefreshIn, db: Session = Depends(get_db)):
    """Refresh token khatam kar deta hai; access token apni muddat par khud khatam hota hai."""
    revoke_refresh_token(db, data.refresh_token)
    return None


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user


# ---------- Admin: users aur roles (sirf super admin) ----------

admin_router = APIRouter(prefix="/admin/users", tags=["admin-users"])
super_admin_only = require_roles(Role.SUPER_ADMIN)


class UserListOut(BaseModel):
    items: list[UserOut]
    total: int
    limit: int
    offset: int


class RoleChangeIn(BaseModel):
    role: Role


class StatusChangeIn(BaseModel):
    is_active: bool


@admin_router.get("", response_model=UserListOut)
def list_users(
    limit: int = 50,
    offset: int = 0,
    search: str | None = None,
    admin: User = Depends(super_admin_only),
    db: Session = Depends(get_db),
):
    limit = max(1, min(limit, 100))
    offset = max(0, offset)
    query = select(User)
    count_query = select(func.count()).select_from(User)
    if search:
        pattern = like_pattern(search)
        condition = func.lower(User.email).like(
            pattern, escape="\\"
        ) | func.lower(User.name).like(pattern, escape="\\")
        query = query.where(condition)
        count_query = count_query.where(condition)
    total = db.scalar(count_query) or 0
    items = db.scalars(query.order_by(User.id).limit(limit).offset(offset)).all()
    return {"items": items, "total": total, "limit": limit, "offset": offset}


@admin_router.patch("/{user_id}/role", response_model=UserOut)
def change_user_role(
    user_id: int,
    data: RoleChangeIn,
    admin: User = Depends(super_admin_only),
    db: Session = Depends(get_db),
):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User nahi mila")
    if user.id == admin.id and data.role != Role.SUPER_ADMIN:
        raise HTTPException(
            status_code=400, detail="Aap apna super admin role khud nahi hata sakte"
        )
    old_role = user.role
    user.role = data.role.value
    write_audit(
        db, admin, "user.role_changed", "user", user.id,
        f"{user.email}: {old_role} -> {data.role.value}",
    )
    db.commit()
    db.refresh(user)
    return user


@admin_router.patch("/{user_id}/status", response_model=UserOut)
def change_user_status(
    user_id: int,
    data: StatusChangeIn,
    admin: User = Depends(super_admin_only),
    db: Session = Depends(get_db),
):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User nahi mila")
    if user.id == admin.id and not data.is_active:
        raise HTTPException(status_code=400, detail="Aap apna account khud suspend nahi kar sakte")
    user.is_active = data.is_active
    write_audit(
        db, admin,
        "user.activated" if data.is_active else "user.suspended",
        "user", user.id, user.email,
    )
    db.commit()
    if not data.is_active:
        # Suspend hote hi saare refresh tokens khatam — dobara login bhi nahi hoga.
        revoke_all_refresh_tokens(db, user.id)
    db.refresh(user)
    return user
