from dataclasses import dataclass
from typing import Annotated

import jwt
from fastapi import Depends, Query, Request
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import select

from app.core.database import utcnow
from app.core.errors import AppError
from app.core.runtime import Runtime
from app.models import LoginSession, User

bearer = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/token", auto_error=False)


def runtime(request: Request) -> Runtime:
    return request.app.state.runtime


RuntimeDep = Annotated[Runtime, Depends(runtime)]


@dataclass(frozen=True)
class Identity:
    user_id: str
    session_id: str


def identity(app: RuntimeDep, token: Annotated[str | None, Depends(bearer)]) -> Identity:
    invalid = AppError(401, "unauthorized", "请登录或重新登录")
    if not token or len(token) > 4096:
        raise invalid
    try:
        claims = jwt.decode(
            token, app.settings.jwt_secret_key.get_secret_value(),
            algorithms=["HS256"], audience="nexusai", issuer="nexusai",
            options={"require": ["sub", "jti", "exp", "iat"]},
        )
    except jwt.InvalidTokenError as exc:
        raise invalid from exc
    with app.sessions() as db:
        session = db.scalar(
            select(LoginSession.id)
            .join(User, User.id == LoginSession.user_id)
            .where(LoginSession.id == claims["jti"], User.id == claims["sub"], LoginSession.expires_at > utcnow())
        )
    if session is None:
        raise invalid
    return Identity(claims["sub"], claims["jti"])


IdentityDep = Annotated[Identity, Depends(identity)]


@dataclass(frozen=True)
class Paging:
    page: int
    page_size: int

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size


def paging(
    page: Annotated[int, Query(ge=1, le=1000000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> Paging:
    return Paging(page, page_size)


PagingDep = Annotated[Paging, Depends(paging)]
