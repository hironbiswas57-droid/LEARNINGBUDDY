"""Health checks, error reports from browsers, and the admin's view of how the service is doing."""

from datetime import datetime, timezone
import os

from fastapi import APIRouter, Request

from ... import __version__
from ... import db as database
from ...config import settings
from ...metrics import metrics, problems
from ...replica import DAILY_WRITES
from ...services import mail
from ..core import Admin, Body, address, data, error, limit

router = APIRouter(tags=["service"])
COMMIT = os.getenv("RENDER_GIT_COMMIT", "")


class ScreenError(Body):
    error: str = ""
    screen: str = ""


def _problems() -> list:
    return problems(metrics.summary(15), metrics.summary(), database.replica.failures if database.replica else 0)


@router.get("/health")
def health():
    return data({"status": "ok", "version": __version__, "commit": COMMIT})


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


@router.get("/health/status")
def status():
    """Whether something needs attention, for the scheduled check: errors, slow, ai, or storage. No numbers."""
    found = _problems()
    return data({"status": "problem" if found else "ok", "problems": found})


@router.post("/screen-errors")
def screen_error(request: Request, body: ScreenError):
    """Count an error in someone's browser: its type and the screen, never its message."""
    limit("screen-error:" + address(request), 10)
    metrics.screen_error(body.error, body.screen)
    return data({"counted": True}, 201)


@router.get("/admin/service")
def service(_admin: Admin):
    """How the service did in the last hour. The numbers start again when the server restarts."""
    with database.db() as connection:
        waiting, failed = connection.execute("SELECT COUNT(*)-COUNT(failed_at),COUNT(failed_at) FROM outbox").fetchone()
    copy = database.replica
    return data({
        "version": __version__, "commit": COMMIT, "started_at": datetime.fromtimestamp(metrics.started, timezone.utc).isoformat(),
        "problems": _problems(), "hour": metrics.summary(),
        "storage": {"kept": copy is not None or not os.getenv("RENDER"), "copied": copy is not None, "failures": copy.failures if copy else 0,
                    "writes_today": copy.head.get("writes", 0) if copy else 0, "writes_allowed": DAILY_WRITES},
        "ai": settings.llm_provider != "mock" and bool(settings.llm_api_key), "email": mail.available(),
        "deliveries": {"waiting": waiting, "failed": failed},
    })
