"""Builds and runs the LearnMate web application."""

import logging
from contextlib import asynccontextmanager

import anyio.to_thread
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError
from starlette.exceptions import HTTPException
import uvicorn

from . import __version__, db as database, replica
from .api import pages
from .api.core import API_PREFIX, error
from .api.gateway import Gateway
from .api.routers import ROUTERS
from .config import check_startup, settings
from .db import migrate
from .seed import seed
from .services import catalog, cleanup, curiosity, integrations, maths, moderation, science, stem_guide
from .services.errors import ServiceError
from .services.outbox import Worker

# Tutor requests wait on an AI provider, so allow more of them than the default of 40.
WORKER_THREADS = 100


def _invalid_input(_request, exc: RequestValidationError | ValidationError):
    problem = exc.errors()[0]
    location = [part for part in problem["loc"] if part not in ("body", "query", "path")]
    if problem["type"] == "json_invalid":
        return error(400, "invalid_json", "Request body must be valid JSON.")
    if not location:
        return error(400, "invalid_body", "Request body must be a JSON object.")
    return error(400, "invalid_request", str(location[0]).replace("_", " ").capitalize() + " is missing or has the wrong type.")


def _http_error(request, exc: HTTPException):
    if exc.status_code == 405:
        return error(405, "method_not_allowed", "This method is not supported here.")
    if exc.status_code == 404:
        return error(404, "not_found", "This route does not exist.")
    return error(exc.status_code, "invalid_request", "The request could not be read.")


def _missing(_request, exc: LookupError):
    # KeyError and IndexError messages describe the code, not the person's request.
    return error(404, "not_found", str(exc) if type(exc) is LookupError else "The requested item was not found.")


@asynccontextmanager
async def _lifespan(app):
    anyio.to_thread.current_default_thread_limiter().total_tokens = WORKER_THREADS
    worker = Worker(integrations.SENDERS, hourly=cleanup.run) if app.state.background else None
    if worker:
        worker.start()
    yield
    if worker:
        await anyio.to_thread.run_sync(worker.stop)
    if app.state.background and database.replica:
        await anyio.to_thread.run_sync(database.replica.stop)
    database.close_idle()


def build_app(background: bool = False) -> FastAPI:
    """Create the web application. Use background=True to also deliver queued messages."""
    application = FastAPI(title="LearnMate API", version=__version__, docs_url=None, redoc_url=None, openapi_url=API_PREFIX + "/openapi.json", redirect_slashes=False, lifespan=_lifespan)
    application.state.background = background
    application.add_middleware(Gateway)
    application.add_exception_handler(RequestValidationError, _invalid_input)
    application.add_exception_handler(ValidationError, _invalid_input)
    application.add_exception_handler(HTTPException, _http_error)
    application.add_exception_handler(ServiceError, lambda _request, exc: error(exc.status, exc.code, exc.message))
    application.add_exception_handler(PermissionError, lambda _request, exc: error(403, "forbidden", str(exc)))
    application.add_exception_handler(LookupError, _missing)
    application.add_exception_handler(ValueError, lambda _request, exc: error(400, "invalid_request", str(exc)))
    for router in ROUTERS:
        application.include_router(router, prefix=API_PREFIX)
    application.include_router(pages.webhooks)
    # Runs only when no route matches the address, so a wrong method still returns 405.
    application.router.default = pages.fallback
    return application


def prepare() -> None:
    """Check settings, then create or update the database and its built-in content."""
    from .library import start_from_prebuilt
    check_startup(settings)
    copy = replica.configured()
    start_from_prebuilt()
    if copy:
        copy.restore()
    load_content()
    if copy:
        copy.begin()
    moderation.bootstrap_admin()  # After copying has started, so the new admin is copied too.


def load_content() -> None:
    migrate()
    seed()
    curiosity.seed_catalog()
    catalog.seed_catalog()
    science.seed_library()
    maths.seed_library()
    stem_guide.seed_library()


def serve() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    prepare()
    print("LearnMate AI is starting on http://%s:%s" % (settings.host, settings.port), flush=True)
    uvicorn.run(build_app(background=True), host=settings.host, port=settings.port, http="h11", access_log=False, server_header=False,
                proxy_headers=False, timeout_keep_alive=65, timeout_graceful_shutdown=8, log_config=None)
