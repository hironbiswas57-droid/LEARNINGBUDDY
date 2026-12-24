"""Live updates as a stream of server-sent events."""

from typing import Annotated

from fastapi import APIRouter, Query
from starlette.responses import StreamingResponse

from ...services import events
from ..core import OptionalLearner

router = APIRouter(tags=["events"])


@router.get("/events")
def follow(user: OptionalLearner, topic: Annotated[list[str], Query(description="sessions, notifications, chat:{community}, messages:{community}:{person}, circle:{room}, or session:{id}")]):
    """Sends a `change` event when something in the followed topics changes."""
    topics = events.check(user, topic)
    return StreamingResponse(events.follow(topics), media_type="text/event-stream", headers={"Cache-Control": "no-store, no-transform", "X-Accel-Buffering": "no"})
