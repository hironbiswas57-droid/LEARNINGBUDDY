"""Live updates as a stream of server-sent events."""

from typing import Annotated

from fastapi import APIRouter, Query, Request
from starlette.responses import StreamingResponse

from ...services import events
from ..core import OptionalLearner, visitor

router = APIRouter(tags=["events"])


@router.get("/events")
def follow(request: Request, user: OptionalLearner, topic: Annotated[list[str], Query(description="sessions, notifications, chat:{community}, messages:{community}:{person}, circle:{room}, or session:{id}")]):
    """Sends a `change` event when something in the followed topics changes."""
    who = visitor(request, user)
    topics = events.check(user, topic, who)
    return StreamingResponse(events.follow(topics, who), media_type="text/event-stream", headers={"Cache-Control": "no-store, no-transform", "X-Accel-Buffering": "no"})
