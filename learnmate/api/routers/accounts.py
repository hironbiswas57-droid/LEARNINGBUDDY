from fastapi import APIRouter, Request

from ... import __version__
from ...services import auth, integrations
from ..core import Account, Body, address, data, limit, limit_sign_in

router = APIRouter(tags=["accounts"])


class Registration(Body):
    email: str = ""
    password: str = ""
    display_name: str = ""
    age_bracket: str | None = None
    role: str = "LEARNER"


class SignIn(Body):
    email: str = ""
    password: str = ""


class Refresh(Body):
    refresh_token: str = ""


class AgeGroup(Body):
    age_bracket: str = ""


@router.get("/health")
def health():
    return data({"status": "ok", "version": __version__})


@router.get("/integrations/public-config")
def public_config():
    return data(integrations.public_config())


@router.post("/auth/register")
def register(request: Request, body: Registration):
    limit("register:address:" + address(request), 20, 3600)
    return data(auth.register(body.sent()), 201)


@router.post("/auth/login")
def login(request: Request, body: SignIn):
    limit_sign_in(request, body.email)
    return data(auth.login(body.email, body.password))


@router.post("/auth/refresh")
def refresh(body: Refresh):
    return data(auth.refresh(body.refresh_token))


@router.post("/auth/logout")
def logout(user: Account):
    auth.logout(user)
    return data({"signed_out": True})


@router.get("/auth/me")
def me(user: Account):
    return data(auth.public_user(user))


@router.post("/auth/age-group")
def age_group(user: Account, body: AgeGroup):
    return data(auth.confirm_age(user, body.age_bracket))
