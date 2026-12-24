from fastapi import APIRouter, BackgroundTasks, Request

from ...services import accounts, auth, integrations, notifications
from ..core import Account, Body, Flag, Paging, address, data, error, limit, limit_sign_in, session_cookie, signed_in, signed_out, wants_cookie

router = APIRouter(tags=["accounts"])


class Registration(Body):
    email: str = ""
    password: str = ""
    display_name: str = ""
    age_bracket: str | None = None
    role: str = "LEARNER"
    keep_signed_in: Flag = False


class SignIn(Body):
    email: str = ""
    password: str = ""
    keep_signed_in: Flag = False


class Refresh(Body):
    refresh_token: str = ""


class PasswordChange(Body):
    current_password: str = ""
    new_password: str = ""


class ForgottenPassword(Body):
    email: str = ""


class PasswordReset(Body):
    token: str = ""
    password: str = ""


class Confirmation(Body):
    password: str = ""


class AgeGroup(Body):
    age_bracket: str = ""


@router.get("/integrations/public-config")
def public_config():
    return data(integrations.public_config())


@router.post("/auth/register")
def register(request: Request, body: Registration):
    limit("register:address:" + address(request), 20, 3600)
    return signed_in(request, auth.register(body.sent()), 201, body.keep_signed_in)


@router.post("/auth/login")
def login(request: Request, body: SignIn):
    limit_sign_in(request, body.email)
    return signed_in(request, auth.login(body.email, body.password), keep=body.keep_signed_in)


@router.post("/auth/refresh")
def refresh(request: Request, body: Refresh):
    """Send `X-Session-Mode: cookie` to use the refresh cookie. Otherwise send the token in the body."""
    if not wants_cookie(request):
        return data(auth.refresh(body.refresh_token))
    token, keep = session_cookie(request)
    try:
        return signed_in(request, auth.refresh(token), keep=keep)
    except auth.AuthError as exc:
        return signed_out(request, error(exc.status, exc.code, exc.message))


@router.post("/auth/logout")
def logout(request: Request, user: Account):
    auth.logout(user)
    return signed_out(request, data({"signed_out": True}))


@router.get("/auth/me")
def me(user: Account):
    return data(auth.public_user(user))


@router.post("/auth/age-group")
def age_group(user: Account, body: AgeGroup):
    return data(auth.confirm_age(user, body.age_bracket))


@router.post("/auth/change-password")
def change_password(user: Account, body: PasswordChange):
    limit("password:" + user["id"], 10, 900)
    return data(accounts.change_password(user, body.current_password, body.new_password))


@router.post("/auth/forgot-password")
def forgot_password(request: Request, body: ForgottenPassword, tasks: BackgroundTasks):
    accounts.require_mail()
    limit("reset:address:" + address(request), 10, 3600)
    limit("reset:account:" + body.email.strip().lower()[:254], 3, 3600)
    tasks.add_task(accounts.send_reset, body.email)
    response = data({"sent": True})
    response.background = tasks
    return response


@router.post("/auth/reset-password")
def reset_password(request: Request, body: PasswordReset):
    limit("reset-use:address:" + address(request), 20, 3600)
    return data(accounts.reset_password(body.token, body.password))


@router.get("/account/export")
def export_account(user: Account):
    limit("export:" + user["id"], 10, 3600)
    response = data(accounts.export(user))
    response.headers["Content-Disposition"] = 'attachment; filename="learnmate-export.json"'
    return response


@router.delete("/account")
def delete_account(request: Request, user: Account, body: Confirmation):
    limit("password:" + user["id"], 10, 900)
    return signed_out(request, data(accounts.delete(user, body.password)))


@router.get("/notifications")
def list_notifications(user: Account, page: Paging):
    found = notifications.recent(user, page)
    return data(found, meta={"next_cursor": found["notifications"].next_cursor})


@router.post("/notifications/read-all")
def read_all_notifications(user: Account):
    return data(notifications.mark_all_read(user))


@router.post("/notifications/{notification_id}/read")
def read_notification(user: Account, notification_id: str):
    return data(notifications.mark_read(user, notification_id))
