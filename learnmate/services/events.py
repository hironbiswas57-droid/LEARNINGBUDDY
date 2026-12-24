"""Tells open pages that something changed, so they do not have to keep asking.

An event only names what changed. The page then loads it through the normal routes, which check access again.
"""

import asyncio
from typing import Any, AsyncIterator, Dict, List, Optional, Set

from .. import db as database
from ..db import db
from . import live_sessions, policy
from .errors import ServiceError

LONGEST_STREAM_SECONDS = 300  # The page then reconnects, which repeats the access checks.
QUIET_SECONDS = 15
MAX_STREAMS = 500
MAX_FOR_PERSON = 12  # Open tabs of one account.
MAX_FOR_ADDRESS = 60  # Visitors without an account. A school may share one address.
MAX_TOPICS = 4

_streams: Set["Stream"] = set()


class Stream:
    def __init__(self, topics: List[str], visitor: str = ""):
        self.visitor = visitor
        self.topics, self.changed = set(topics), set()
        self.loop, self.ready = asyncio.get_running_loop(), asyncio.Event()

    def add(self, topic: str) -> None:
        self.changed.add(topic)
        self.ready.set()


def publish(*topics: str) -> None:
    """Call after the change is saved. Safe to call from any thread."""
    for stream in list(_streams):
        for topic in stream.topics.intersection(topics):
            try:
                stream.loop.call_soon_threadsafe(stream.add, topic)
            except RuntimeError:
                _streams.discard(stream)  # Its server has stopped.


def messages_topic(community_id: str, one: str, other: str) -> str:
    return "messages:%s:%s" % (community_id, ":".join(sorted((one, other))))


def check(user: Optional[Dict[str, Any]], names: List[str], visitor: str = "") -> List[str]:
    """Turn the requested names into topics this person may follow, or refuse."""
    if not 0 < len(names) <= MAX_TOPICS:
        raise ValueError("Follow between 1 and %d things." % MAX_TOPICS)
    own = sum(stream.visitor == visitor for stream in list(_streams)) if visitor else 0
    if len(_streams) >= MAX_STREAMS or own >= (MAX_FOR_PERSON if user else MAX_FOR_ADDRESS):
        raise ServiceError("busy", "Live updates are busy. The page will keep refreshing by itself.", 503)
    topics = []
    with db() as connection:
        for name in names:
            kind, _, rest = name.partition(":")
            if name == "sessions":
                topics.append(name)
                continue
            if not user:
                raise ServiceError("unauthorized", "Sign in to continue.", 401)
            if name == "notifications":
                topics.append("notifications:" + user["id"])
                continue
            policy.require_social(user)
            community_id, _, peer = rest.partition(":")
            if kind == "chat" and policy.is_member(connection, user, rest):
                topics.append(name)
            elif kind == "messages" and peer != user["id"] and policy.is_member(connection, user, community_id) and policy.can_interact(connection, user, peer):
                topics.append(messages_topic(community_id, user["id"], peer))
            elif kind == "circle" and connection.execute("SELECT 1 FROM curiosity_rooms WHERE id=? AND is_active=1 AND age_min<=? AND age_max>=?", (rest, policy.age(user), policy.age(user))).fetchone():
                topics.append(name)
            elif kind == "session":
                live_sessions.require_in_room(connection, user, rest)
                topics.append(name)
            else:
                raise PermissionError("You cannot follow this.")
    return topics


async def follow(topics: List[str], visitor: str = "") -> AsyncIterator[bytes]:
    stream = Stream(topics, visitor)
    _streams.add(stream)
    ends = stream.loop.time() + LONGEST_STREAM_SECONDS
    try:
        yield b"event: open\ndata: {}\n\n"
        while stream.loop.time() < ends and not (database.replica and database.replica.closed):
            try:
                await asyncio.wait_for(stream.ready.wait(), QUIET_SECONDS)
            except asyncio.TimeoutError:
                yield b": still here\n\n"
                continue
            await asyncio.sleep(0.05)  # Group changes that happen together.
            stream.ready.clear()
            stream.changed.clear()
            yield b"event: change\ndata: {}\n\n"
    finally:
        _streams.discard(stream)
