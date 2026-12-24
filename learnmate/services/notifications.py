"""Messages about activity that concerns one person."""

from typing import Any, Dict

from ..db import db


def recent(user: Dict[str, Any]) -> Dict[str, Any]:
    with db() as connection:
        rows = connection.execute("SELECT id,kind,title,body,read_at,created_at FROM notifications WHERE user_id=? ORDER BY created_at DESC,rowid DESC LIMIT 50", (user["id"],)).fetchall()
        unread = connection.execute("SELECT COUNT(*) FROM notifications WHERE user_id=? AND read_at IS NULL", (user["id"],)).fetchone()[0]
    return {"notifications": [dict(row) for row in rows], "unread": unread}


def mark_read(user: Dict[str, Any], notification_id: str) -> Dict[str, Any]:
    with db() as connection:
        if not connection.execute("UPDATE notifications SET read_at=COALESCE(read_at,CURRENT_TIMESTAMP) WHERE id=? AND user_id=?", (notification_id, user["id"])).rowcount:
            raise LookupError("Notification not found.")
    return {"read": True}


def mark_all_read(user: Dict[str, Any]) -> Dict[str, Any]:
    """Moderator notices are left out, because each needs to be seen on its own."""
    with db() as connection:
        changed = connection.execute("UPDATE notifications SET read_at=CURRENT_TIMESTAMP WHERE user_id=? AND read_at IS NULL AND kind<>'moderation_notice'", (user["id"],)).rowcount
    return {"read": changed}
