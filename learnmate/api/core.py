"""Pieces shared by every router: limits, sign-in checks, request bodies, and responses."""

from contextlib import asynccontextmanager
from typing import Annotated, Any, Dict, Optional

from fastapi import Depends, Query, Request
from fastapi.responses import JSONResponse
from starlette.datastructures import UploadFile
from pydantic import BaseModel, BeforeValidator, ConfigDict, StrictBool

from ..config import settings
from ..ratelimit import RateLimiter, client_address, network, parse_networks
from ..security import read_token
from ..services import auth
from ..services.errors import ServiceError
from ..services.paging import Listing, Page
from ..services.tutor import TutorService

API_PREFIX = "/api/v1"
DEFAULT_BODY_LIMIT = 256_000
BODY_LIMITS = {API_PREFIX + "/documents": 8_100_000, API_PREFIX + "/community/files": 6_100_000, "/webhooks/tally": 1_000_000}
# Staff keep their own learning tools, and admins can do everything moderators can.
GRANTED = {"ADMIN": ("ADMIN", "MODERATOR", "LEARNER"), "MODERATOR": ("MODERATOR", "LEARNER")}

limiter = RateLimiter()
tutor = TutorService()
_trusted_proxies = parse_networks(settings.trusted_proxies)


def data(value: Any, status: int = 200, meta: Optional[Dict[str, Any]] = None) -> JSONResponse:
    if isinstance(value, Listing):
        meta = {**(meta or {}), "next_cursor": value.next_cursor}
    return JSONResponse({"data": value} if meta is None else {"data": value, "meta": meta}, status)


def error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "message": message}}, status)


def address(request: Request) -> str:
    return network(client_address(request.client.host if request.client else "", request.headers.get("x-forwarded-for", ""), _trusted_proxies))


def visitor(request: Request, user: Optional[Dict[str, Any]]) -> str:
    """Who to count a request against: the account, or the address of someone who is not signed in."""
    return "user:" + user["id"] if user else "address:" + address(request)


SESSION_COOKIE = "learnmate_refresh"


def wants_cookie(request: Request) -> bool:
    """The workspace keeps its refresh token in a cookie that scripts cannot read. A page on another site cannot send
    this header, so it cannot use the cookie either."""
    return request.headers.get("x-session-mode") == "cookie"


def session_cookie(request: Request) -> tuple[str, bool]:
    """The refresh token, and whether the person asked to stay signed in."""
    kept, _, token = request.cookies.get(SESSION_COOKIE, "").partition(".")
    return token, kept == "1"


def signed_in(request: Request, result: Dict[str, Any], status: int = 200, keep: bool = False) -> JSONResponse:
    """Answer with the session. For the workspace, the refresh token goes only into the cookie."""
    if not wants_cookie(request):
        return data(result, status)
    tokens = dict(result["tokens"])
    value = "%d.%s" % (keep, tokens.pop("refresh_token"))
    response = data({**result, "tokens": tokens}, status)
    response.set_cookie(SESSION_COOKIE, value, max_age=settings.refresh_token_days * 86400 if keep else None, **_cookie_scope(request))
    return response


def signed_out(request: Request, response: JSONResponse) -> JSONResponse:
    if request.cookies.get(SESSION_COOKIE):
        response.delete_cookie(SESSION_COOKIE, **_cookie_scope(request))
    return response


def _cookie_scope(request: Request) -> Dict[str, Any]:
    # Browsers may refuse secure cookies on this computer's own address, which never leaves it.
    local = request.url.hostname in ("127.0.0.1", "localhost", "::1")
    return {"path": API_PREFIX + "/auth", "httponly": True, "samesite": "strict", "secure": not local}


def limit(key: str, maximum: int, window: float = 60) -> None:
    if not limiter.allow(key, maximum, window):
        raise ServiceError("rate_limited", "Too many requests. Please try again shortly.", 429)


def limit_request(request: Request) -> None:
    """Limit signed-in people by account, so a shared network does not share one allowance."""
    room = request.url.path.startswith(API_PREFIX + "/live-sessions/")
    maximum = max(settings.request_rate_per_minute, 300) if room else settings.request_rate_per_minute
    kind = "room:" if room else "api:"
    try:
        limit(kind + "user:" + str(read_token(_bearer(request))["sub"]), maximum)
    except (ValueError, KeyError):
        limit(kind + "address:" + address(request), maximum)


def limit_sign_in(request: Request, email: str) -> None:
    client, email = address(request), email.strip().lower()[:254]
    limit("sign-in:address:" + client, 30)
    # The account-wide limit is higher, so a stranger cannot easily lock someone out.
    limit("sign-in:pair:" + client + ":" + email, 10, 900)
    limit("sign-in:account:" + email, 60, 900)


def _bearer(request: Request) -> str:
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    return token.strip() if scheme.lower() == "bearer" else ""


def _signed_in(role: str = ""):
    def check(request: Request) -> Dict[str, Any]:
        token = _bearer(request)
        if not token:
            raise ServiceError("unauthorized", "Sign in to continue.", 401)
        user = auth.authenticate(token)
        if role and role not in GRANTED.get(user["role"], (user["role"],)):
            raise ServiceError("forbidden", "Your account does not have permission to access this resource.", 403)
        user["timezone"] = request.headers.get("x-timezone", "")
        return user
    return check


_learner = _signed_in("LEARNER")


def _visitor_or_learner(request: Request) -> Optional[Dict[str, Any]]:
    return _learner(request) if request.headers.get("authorization", "").strip() else None


Account = Annotated[Dict[str, Any], Depends(_signed_in())]
Learner = Annotated[Dict[str, Any], Depends(_learner)]
OptionalLearner = Annotated[Optional[Dict[str, Any]], Depends(_visitor_or_learner)]
Moderator = Annotated[Dict[str, Any], Depends(_signed_in("MODERATOR"))]
Admin = Annotated[Dict[str, Any], Depends(_signed_in("ADMIN"))]


def _page(limit: Annotated[int | None, Query(description="Items per page, 1 to 100")] = None,
          cursor: Annotated[str, Query(max_length=1000, description="meta.next_cursor from the previous page")] = "") -> Page:
    return Page(None if limit is None else max(1, limit), cursor)


Paging = Annotated[Page, Depends(_page)]


def _not_boolean(value: Any) -> Any:
    if isinstance(value, bool):
        raise ValueError("must be a whole number")
    return value


Whole = Annotated[int, BeforeValidator(_not_boolean)]
Flag = StrictBool


class Body(BaseModel):
    """A JSON request body. Models check types; services check the rules and explain them."""

    model_config = ConfigDict(extra="ignore", coerce_numbers_to_str=True)

    def sent(self) -> Dict[str, Any]:
        """Only the fields the client included."""
        return self.model_dump(exclude_unset=True)


@asynccontextmanager
async def upload(request: Request, model: type[Body], lists: tuple = ()):
    """Read one file and its form fields. Large files wait on disk, not in memory."""
    async with request.form(max_files=1, max_fields=40, max_part_size=64_000) as form:
        file = form.get("file")
        if not isinstance(file, UploadFile):
            raise ServiceError("invalid_request", "Choose a file to upload.")
        fields = {key: form.getlist(key) if key in lists else form[key] for key in form if key != "file"}
        yield model.model_validate(fields), file.file
