"""Removes records that have expired, so storage stays inside its free limits."""

import time

from ..db import db
from . import storage

_EXPIRED = (
    ("sessions", "expires_at<?"),
    ("password_resets", "expires_at<?"),
)


def run() -> int:
    """Returns how many records were removed."""
    now, removed = int(time.time()), 0
    with db() as connection:
        for table, condition in _EXPIRED:
            removed += connection.execute("DELETE FROM %s WHERE %s" % (table, condition), (now,)).rowcount
        removed += connection.execute("DELETE FROM training_temp WHERE expires_at<=?", (now,)).rowcount
        removed += connection.execute("DELETE FROM session_signals WHERE created_at<datetime('now','-10 minutes')").rowcount
        removed += connection.execute("DELETE FROM ai_usage_people WHERE day<date('now','-30 days')").rowcount
        removed += connection.execute("DELETE FROM ai_usage_daily WHERE day<date('now','-365 days')").rowcount
        # Moderator notices stay until the person has seen them.
        removed += connection.execute("DELETE FROM notifications WHERE created_at<datetime('now','-90 days') AND (read_at IS NOT NULL OR kind<>'moderation_notice')").rowcount
        unused = [row[0] for row in connection.execute("SELECT storage_key FROM community_files WHERE attached_to_id IS NULL AND expires_at<=CURRENT_TIMESTAMP")]
        connection.executemany("DELETE FROM community_files WHERE storage_key=?", [(key,) for key in unused])
        for key in unused:
            storage.forget(connection, storage.COMMUNITY, key)
    for key in unused:
        storage.discard(storage.COMMUNITY, key)
    return removed + len(unused)
