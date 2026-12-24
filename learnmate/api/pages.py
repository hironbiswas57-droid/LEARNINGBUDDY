"""The landing page, workspace, documentation, and other files, plus the feedback webhook."""

import json
import mimetypes

from fastapi import APIRouter, Request
from starlette.concurrency import run_in_threadpool
from starlette.responses import FileResponse

from ..config import ROOT
from ..services import feedback, integrations
from ..services.errors import ServiceError
from .core import API_PREFIX, data, error

STATIC = ROOT / "static"
WORKSPACE = STATIC / "react-build" / "index.html"
PAGES = {
    "/": ROOT / "index.html", "/index.html": ROOT / "index.html",
    "/docs": STATIC / "docs.html", "/architecture": ROOT / "docs" / "architecture.md",
    "/research": ROOT / "docs" / "research" / "index.html", "/research/": ROOT / "docs" / "research" / "index.html",
}
FOLDERS = (("/research/", ROOT / "docs" / "research"), ("/data/", ROOT / "data"), ("/assets/", ROOT / "assets"), ("/", STATIC))
# Set here because Windows takes types from its registry, which may call scripts plain text. Browsers refuse to run those.
CONTENT_TYPES = {
    ".md": "text/markdown; charset=utf-8", ".webmanifest": "application/manifest+json; charset=utf-8",
    ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8", ".html": "text/html; charset=utf-8",
    ".svg": "image/svg+xml", ".webp": "image/webp", ".woff2": "font/woff2", ".mp4": "video/mp4",
}
CONTENT_SECURITY_POLICY = "default-src 'self'; img-src 'self' data: blob:; media-src 'self' blob:; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; script-src 'self' 'unsafe-inline' https://unpkg.com; connect-src 'self' https://*.vapi.ai wss://*.vapi.ai; font-src 'self' data: https://fonts.gstatic.com"

webhooks = APIRouter()


def _find(path: str):
    if path == "/workspace" or path.startswith("/workspace/"):
        return WORKSPACE  # The workspace reads the rest of the address itself.
    if path in PAGES:
        return PAGES[path]
    prefix, folder = next((prefix, folder) for prefix, folder in FOLDERS if path.startswith(prefix))
    root = folder.resolve()
    try:
        target = (root / path.removeprefix(prefix)).resolve()
    except (OSError, ValueError):
        return None
    if root not in target.parents or (prefix == "/data/" and target.suffix.lower() != ".json"):
        return None
    return target


def _caching(path: str) -> str:
    """Built files have a new name whenever they change, so they never need checking again."""
    return "public, max-age=31536000, immutable" if path.startswith("/react-build/assets/") else "no-cache"


async def fallback(scope, receive, send):
    """Serve a file for any address without a route."""
    if scope["type"] != "http":
        await send({"type": "websocket.close", "code": 1000})
        return
    path = scope["path"]
    if path.startswith(API_PREFIX):
        response = error(404, "not_found", "This API route does not exist.")
    elif scope["method"] not in ("GET", "HEAD"):
        response = error(404, "not_found", "This route does not exist.")
    else:
        target = _find(path)
        if target is None or not target.is_file():
            response = error(503, "not_built", "The workspace has not been built. Run: npm run build --prefix frontend") if target == WORKSPACE else error(404, "not_found", "File not found.")
        else:
            content_type = CONTENT_TYPES.get(target.suffix) or mimetypes.guess_type(str(target))[0] or "application/octet-stream"
            response = FileResponse(target, media_type=content_type, headers={"Content-Security-Policy": CONTENT_SECURITY_POLICY, "Cache-Control": _caching(path)})
    await response(scope, receive, send)


@webhooks.post("/webhooks/tally", include_in_schema=False)
async def tally(request: Request):
    raw = await request.body()
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as exc:
        raise ServiceError("invalid_json", "Tally webhook body must be valid JSON.") from exc
    if not integrations.verify_tally_signature(raw, request.headers.get("tally-signature", ""), payload):
        raise ServiceError("invalid_signature", "Tally signature could not be verified.", 401)
    return data(await run_in_threadpool(feedback.ingest_tally, payload), 201)
