from datetime import UTC, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from app.core.database import utcnow
from app.core.errors import AppError
from app.core.runtime import Runtime
from app.models import LoginSession, User
from app.schemas.api import LoginView, Register, UserView

hasher = PasswordHasher(time_cost=3, memory_cost=32768, parallelism=2)
dummy_hash = hasher.hash("nexusai-timing-comparison")


def verifies(stored_hash: str, password: str) -> bool:
    try:
        return hasher.verify(stored_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def normalize_email(email: str) -> str:
    return email.strip().lower()


def ensure_email_available(app: Runtime, email: str):
    with app.sessions() as db:
        existing = db.scalar(select(User.id).where(User.email == email).limit(1))
    if existing is not None:
        raise AppError(409, "email_taken", "该邮箱已被注册")


def register(app: Runtime, body: Register) -> UserView:
    email = normalize_email(body.email)
    ensure_email_available(app, email)
    user = User(email=email, display_name=body.display_name, password_hash=hasher.hash(body.password))
    try:
        with app.sessions.begin() as db:
            db.add(user)
            db.flush()
            result = UserView.model_validate(user)
    except IntegrityError:
        # A concurrent registration can claim the address after the initial check.
        ensure_email_available(app, email)
        raise
    return result


def login(app: Runtime, email: str, password: str) -> LoginView:
    with app.sessions() as db:
        accounts = db.execute(
            select(User.id, User.password_hash).where(User.email == normalize_email(email)).limit(2)
        ).all()
    account = accounts[0] if len(accounts) == 1 else None
    if not verifies(account.password_hash if account else dummy_hash, password) or account is None:
        raise AppError(401, "invalid_credentials", "邮箱或密码错误")

    now = utcnow()
    expiry = now + timedelta(minutes=app.settings.jwt_expire_minutes)
    with app.sessions.begin() as db:
        user = db.get(User, account.id, with_for_update=True)
        if user is None or user.password_hash != account.password_hash:
            raise AppError(401, "invalid_credentials", "邮箱或密码错误")
        if hasher.check_needs_rehash(user.password_hash):
            user.password_hash = hasher.hash(password)
        session = LoginSession(user_id=user.id, expires_at=expiry)
        db.add(session)
        db.flush()
        payload = {
            "sub": user.id, "jti": session.id, "aud": "nexusai", "iss": "nexusai",
            "iat": now.replace(tzinfo=UTC), "exp": expiry.replace(tzinfo=UTC),
        }
        token = jwt.encode(payload, app.settings.jwt_secret_key.get_secret_value(), algorithm="HS256")
        result = LoginView(access_token=token, user=UserView.model_validate(user))
    return result


def change_password(app: Runtime, user_id: str, current: str, new: str):
    with app.sessions() as db:
        stored_hash = db.scalar(select(User.password_hash).where(User.id == user_id))
    if not stored_hash or not verifies(stored_hash, current):
        raise AppError(400, "wrong_password", "当前密码错误")
    new_hash = hasher.hash(new)
    with app.sessions.begin() as db:
        user = db.get(User, user_id, with_for_update=True)
        if not user or user.password_hash != stored_hash:
            raise AppError(409, "password_changed", "密码已变更，请重新登录")
        user.password_hash = new_hash
        db.execute(delete(LoginSession).where(LoginSession.user_id == user_id))
