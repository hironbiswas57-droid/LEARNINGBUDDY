"""The landing page, workspace, documentation, and other files, plus the feedback webhook."""

from functools import lru_cache
import gzip
import hashlib
import json
import mimetypes
from pathlib import Path

from fastapi import APIRouter, Request
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import Headers
from starlette.responses import FileResponse, Response

from ..config import ROOT
from ..services import feedback, integrations
from ..services.errors import ServiceError
from .core import API_PREFIX, data, error

STATIC = ROOT / "static"
WORKSPACE = STATIC / "react-build" / "index.html"
PAGES = {
    "/": ROOT / "index.html", "/index.html": ROOT / "index.html",
    "/docs": STATIC / "docs.html", "/architecture": ROOT / "docs" / "architecture.md",
    "/data/research-data.json": ROOT / "data" / "research-data.json",  # The rest of this folder is private.
    "/research": ROOT / "docs" / "research" / "index.html", "/research/": ROOT / "docs" / "research" / "index.html",
}
FOLDERS = (("/research/", ROOT / "docs" / "research"), ("/assets/", ROOT / "assets"), ("/", STATIC))
# Set here because Windows takes types from its registry, which may call scripts plain text. Browsers refuse to run those.
CONTENT_TYPES = {
    ".md": "text/markdown; charset=utf-8", ".webmanifest": "application/manifest+json; charset=utf-8",
    ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8", ".html": "text/html; charset=utf-8",
    ".svg": "image/svg+xml", ".webp": "image/webp", ".woff2": "font/woff2", ".mp4": "video/mp4",
}
# Compressed once, then kept in memory. Pictures and video are already compressed.
COMPRESSED = (".md", ".webmanifest", ".js", ".css", ".html", ".svg", ".json", ".txt", ".xml")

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
        target.is_file()  # Also fails for a name that is too long.
    except (OSError, ValueError):
        return None
    return target if root in target.parents else None


def _caching(path: str) -> str:
    """Built files have a new name whenever they change, so they never need checking again."""
    return "public, max-age=31536000, immutable" if path.startswith("/react-build/assets/") else "no-cache"


@lru_cache(maxsize=256)
def _text(path: str, _changed: int):
    """A file's content, compressed content, and tag. The tag changes only when the content does."""
    content = Path(path).read_bytes()
    return content, gzip.compress(content, 6, mtime=0), 'W/"%s"' % hashlib.sha256(content).hexdigest()[:24]


def _serve(target: Path, path: str, asked: Headers, status: int = 200):
    kind = CONTENT_TYPES.get(target.suffix) or mimetypes.guess_type(str(target))[0] or "application/octet-stream"
    headers = {"Cache-Control": _caching(path)}
    if target.suffix not in COMPRESSED:
        details = target.stat()
        headers["ETag"] = '"%x-%x"' % (details.st_mtime_ns, details.st_size)
        if _unchanged(asked, headers["ETag"]):
            return Response(status_code=304, headers=headers)
        return FileResponse(target, media_type=kind, headers=headers)
    content, small, headers["ETag"] = _text(str(target), target.stat().st_mtime_ns)
    headers["Vary"] = "Accept-Encoding"
    if status == 200 and _unchanged(asked, headers["ETag"]):
        return Response(status_code=304, headers=headers)
    if "gzip" in asked.get("accept-encoding", "") and len(small) < len(content):
        content, headers["Content-Encoding"] = small, "gzip"
    return Response(content, status, headers, kind)


def _unchanged(asked: Headers, tag: str) -> bool:
    known = [item.strip().removeprefix("W/") for item in asked.get("if-none-match", "").split(",")]
    return tag.removeprefix("W/") in known


def _missing(path: str, asked: Headers):
    if "text/html" in asked.get("accept", ""):
        return _serve(STATIC / "404.html", path, asked, 404)
    return error(404, "not_found", "File not found.")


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
        target, asked = _find(path), Headers(scope=scope)
        if target and target.is_file():
            response = await run_in_threadpool(_serve, target, path, asked)
        elif target == WORKSPACE:
            response = error(503, "not_built", "The workspace has not been built. Run: npm run build --prefix frontend")
        else:
            response = _missing(path, asked)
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
