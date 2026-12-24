"""Messages about activity that concerns one person."""

from typing import Any, Dict
import uuid

from ..db import db
from .paging import FIRST, Page, fetch


def tell(connection, user_id: str, kind: str, title: str, body: str, link: str = "") -> None:
    """`link` is an address inside the workspace."""
    connection.execute("INSERT INTO notifications(id,user_id,kind,title,body,link) VALUES(?,?,?,?,?,?)", (str(uuid.uuid4()), user_id, kind, title, body, link))


def recent(user: Dict[str, Any], page: Page = FIRST) -> Dict[str, Any]:
    with db() as connection:
        rows = fetch(connection, "SELECT id,kind,title,body,link,read_at,created_at FROM notifications WHERE user_id=?", (user["id"],), ("created_at", "rowid"), page)
        unread = connection.execute("SELECT COUNT(*) FROM notifications WHERE user_id=? AND read_at IS NULL", (user["id"],)).fetchone()[0]
    return {"notifications": rows, "unread": unread}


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
