"""Wraps every request with limits, timeouts, security headers, an ID, and one log line."""

import asyncio
import json
import logging
import time
import uuid

from starlette.datastructures import MutableHeaders
from starlette.requests import ClientDisconnect, Request

from ..services.errors import ServiceError
from ..metrics import metrics
from . import headers as security
from .core import API_PREFIX, BODY_LIMITS, DEFAULT_BODY_LIMIT, error, limit_request

log = logging.getLogger("learnmate.requests")
SILENCE_SECONDS = 30  # How long a client may pause while sending a body.
DISCARD_BYTES = 12_000_000  # How much of an unwanted body to read before answering.


class Gateway:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request, request_id = Request(scope), uuid.uuid4().hex[:16]
        started, status = time.monotonic(), 0
        is_api = scope["path"].startswith((API_PREFIX, "/webhooks/"))
        body_done = not int(length) if (length := request.headers.get("content-length", "0").strip()).isdecimal() else True
        scope.setdefault("state", {})["request_id"] = request_id

        async def timed_receive():
            nonlocal body_done
            if body_done:
                return await receive()
            try:
                message = await asyncio.wait_for(receive(), SILENCE_SECONDS)
            except asyncio.TimeoutError:
                raise ClientDisconnect() from None
            body_done = message["type"] != "http.request" or not message.get("more_body")
            return message

        async def discard_body():
            """Read what is left of the body. Otherwise the client sees a dropped connection, not the answer."""
            nonlocal body_done
            remaining = DISCARD_BYTES
            while not body_done and remaining > 0:
                try:
                    message = await asyncio.wait_for(receive(), 1)
                except asyncio.TimeoutError:
                    return
                remaining -= len(message.get("body", b""))
                body_done = message["type"] != "http.request" or not message.get("more_body")

        async def labelled_send(message):
            nonlocal status
            if message["type"] == "http.response.start":
                await discard_body()
                status = message["status"]
                headers = MutableHeaders(scope=message)
                headers["X-Request-ID"] = request_id
                headers.update(security.for_response(is_api, request.url.hostname or ""))
                if is_api:
                    headers.setdefault("Cache-Control", "no-store")
            await send(message)

        async def reply(response):
            if not status:
                await response(scope, timed_receive, labelled_send)

        try:
            if is_api:
                limit_request(request)
            self._check_length(request)
            await self.app(scope, timed_receive, labelled_send)
        except ServiceError as exc:
            await reply(error(exc.status, exc.code, exc.message))
        except ClientDisconnect:
            status = status or 499
        except Exception as exc:
            # The message may contain private text, so only the type is logged.
            log.error("Unhandled %s in request %s", type(exc).__name__, request_id)
            await reply(error(500, "internal_error", "Something went wrong. Please try again."))
        finally:
            route = getattr(scope.get("route"), "path", None) or ("(unmatched)" if is_api else "(page)")
            ms = round((time.monotonic() - started) * 1000)
            metrics.request(route, status, ms)
            log.info(json.dumps({"request": request_id, "method": scope["method"], "route": route, "status": status, "ms": ms}))

    @staticmethod
    def _check_length(request):
        if request.headers.get("transfer-encoding"):
            raise ServiceError("length_required", "Send the request with a Content-Length header.", 411)
        raw = request.headers.get("content-length", "0").strip()
        if not (raw.isascii() and raw.isdigit()):
            raise ServiceError("invalid_length", "Content-Length must be a whole number.", 400)
        if int(raw) > BODY_LIMITS.get(request.url.path, DEFAULT_BODY_LIMIT):
            raise ServiceError("payload_too_large", "This request is too large.", 413)
