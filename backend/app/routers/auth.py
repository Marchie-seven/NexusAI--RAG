from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import delete

from app.core.errors import AppError
from app.models import LoginSession, User
from app.routers.dependencies import IdentityDep, RuntimeDep
from app.schemas.api import Envelope, Login, LoginView, PasswordUpdate, ProfileUpdate, Register, UserView
from app.services import authentication

router = APIRouter(prefix="/auth", tags=["用户"])


def throttle(request: Request, app: RuntimeDep):
    app.cache.rate_limit("auth", request.client.host if request.client else "unknown", app.settings.auth_requests_per_minute)


@router.post("/register", response_model=Envelope[UserView], status_code=201, dependencies=[Depends(throttle)])
def register(body: Register, app: RuntimeDep):
    return Envelope(data=authentication.register(app, body), message="注册成功")


@router.post("/login", response_model=Envelope[LoginView], dependencies=[Depends(throttle)])
def login(body: Login, app: RuntimeDep):
    return Envelope(data=authentication.login(app, str(body.email), body.password))


@router.post("/token", include_in_schema=False, dependencies=[Depends(throttle)])
def oauth_token(form: Annotated[OAuth2PasswordRequestForm, Depends()], app: RuntimeDep):
    if len(form.username) > 254 or len(form.password) > 128:
        raise AppError(401, "invalid_credentials", "邮箱或密码错误")
    token = authentication.login(app, form.username, form.password)
    return {"access_token": token.access_token, "token_type": token.token_type}


@router.get("/me", response_model=Envelope[UserView])
def profile(app: RuntimeDep, identity: IdentityDep):
    with app.sessions() as db:
        return Envelope(data=UserView.model_validate(db.get(User, identity.user_id)))


@router.patch("/me", response_model=Envelope[UserView])
def update_profile(body: ProfileUpdate, app: RuntimeDep, identity: IdentityDep):
    with app.sessions.begin() as db:
        user = db.get(User, identity.user_id)
        user.display_name = body.display_name
        db.flush()
        return Envelope(data=UserView.model_validate(user), message="个人信息已保存")


@router.post("/password", response_model=Envelope[None])
def update_password(body: PasswordUpdate, app: RuntimeDep, identity: IdentityDep):
    authentication.change_password(app, identity.user_id, body.current_password, body.new_password)
    return Envelope(data=None, message="密码已更新，请重新登录")


@router.post("/logout", response_model=Envelope[None])
def logout(app: RuntimeDep, identity: IdentityDep):
    with app.sessions.begin() as db:
        db.execute(delete(LoginSession).where(LoginSession.id == identity.session_id, LoginSession.user_id == identity.user_id))
    return Envelope(data=None, message="已退出登录")
