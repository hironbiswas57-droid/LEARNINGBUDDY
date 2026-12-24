from fastapi import APIRouter, BackgroundTasks, Request

from ... import __version__
from ... import db as database
from ...services import accounts, auth, integrations, notifications
from ..core import Account, Body, Paging, address, data, error, limit, limit_sign_in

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


@router.get("/health")
def health():
    return data({"status": "ok", "version": __version__})


@router.get("/health/live")
def live():
    """The process can answer requests."""
    return data({"status": "ok"})


@router.get("/health/ready")
def ready():
    """The database is reachable and up to date."""
    try:
        waiting = database.migrations_pending() or bool(database.replica and database.replica.closed)
    except Exception:
        waiting = True
    return error(503, "not_ready", "The database is not ready.") if waiting else data({"status": "ok", "version": __version__})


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
def delete_account(user: Account, body: Confirmation):
    limit("password:" + user["id"], 10, 900)
    return data(accounts.delete(user, body.password))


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
