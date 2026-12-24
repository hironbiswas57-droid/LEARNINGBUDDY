"""Community chat and direct messages."""

import json
import uuid
from typing import Any, Dict, Optional

from ..db import db
from . import policy
from .communities import ensure_profile, notify_mentions, resolve_mentions
from .community_files import claim_files


def _community_can_chat(connection, user: Dict[str, Any], community_id: str) -> bool:
    policy.require_social(user)
    return policy.is_member(connection, user, community_id)


def community_chat(user: Dict[str, Any], community_id: str, data: Optional[Dict[str, Any]] = None) -> Any:
    with db() as connection:
        if not _community_can_chat(connection, user, community_id):
            raise PermissionError("Join this community before using its chat.")
        if data is None:
            visible, values = policy.visible_author(user)
            rows = connection.execute("SELECT m.id,m.body,m.mentions,m.attachments,m.created_at,u.id AS user_id,u.display_name,p.handle FROM community_chat_messages m JOIN users u ON u.id=m.sender_id LEFT JOIN community_profiles p ON p.user_id=u.id WHERE m.community_id=? AND" + visible + "AND" + policy.not_hidden("chat", "m.id") + "ORDER BY m.created_at DESC,m.rowid DESC LIMIT 60", (community_id, *values)).fetchall()
            result = []
            for row in reversed(rows):
                profile = ensure_profile(connection, row["user_id"], row["display_name"])
                result.append({**dict(row), **profile, "mentions": json.loads(row["mentions"] or "[]"), "attachments": json.loads(row["attachments"] or "[]")})
            return result
        body = str(data.get("body", "")).strip()
        file_ids = data.get("attachments", [])
        if len(body) > 4000 or not isinstance(file_ids, list) or len(file_ids) > 5 or (not body and not file_ids):
            raise ValueError("A chat message needs text under 4000 characters or an attachment (up to 5 files).")
        policy.check_text(user, body)
        message_id = str(uuid.uuid4())
        mentions = resolve_mentions(connection, user, community_id, body)
        attachments = claim_files(connection, community_id, user["id"], file_ids, "chat", message_id)
        connection.execute("INSERT INTO community_chat_messages(id,community_id,sender_id,body,mentions,attachments) VALUES(?,?,?,?,?,?)", (message_id, community_id, user["id"], body, json.dumps(mentions), json.dumps(attachments)))
        notify_mentions(connection, mentions, user, message_id, "chat message")
        return {"id": message_id, "community_id": community_id, "body": body, "mentions": mentions, "attachments": attachments, "user_id": user["id"], "display_name": user["display_name"]}


def direct_messages(user: Dict[str, Any], peer_id: str, community_id: str, data: Optional[Dict[str, Any]] = None) -> Any:
    with db() as connection:
        if peer_id == user["id"] or not _community_can_chat(connection, user, community_id) or not connection.execute("SELECT 1 FROM community_memberships WHERE community_id=? AND user_id=? AND status='active'", (community_id, peer_id)).fetchone():
            raise PermissionError("Direct messages are available between members of the same community.")
        if not policy.can_interact(connection, user, peer_id):
            raise PermissionError("You cannot exchange direct messages with this learner.")
        if data is None:
            rows = connection.execute("SELECT d.id,d.community_id,d.sender_id,d.recipient_id,d.body,d.attachments,d.created_at,d.read_at,u.display_name,p.handle FROM community_direct_messages d JOIN users u ON u.id=d.sender_id LEFT JOIN community_profiles p ON p.user_id=u.id WHERE d.community_id=? AND ((d.sender_id=? AND d.recipient_id=?) OR (d.sender_id=? AND d.recipient_id=?)) AND" + policy.not_hidden("direct_message", "d.id") + "ORDER BY d.created_at DESC,d.rowid DESC LIMIT 60", (community_id, user["id"], peer_id, peer_id, user["id"])).fetchall()
            return [{**dict(row), "attachments": json.loads(row["attachments"] or "[]")} for row in reversed(rows)]
        body = str(data.get("body", "")).strip()
        file_ids = data.get("attachments", [])
        if len(body) > 4000 or not isinstance(file_ids, list) or len(file_ids) > 5 or (not body and not file_ids):
            raise ValueError("A direct message needs text under 4000 characters or an attachment (up to 5 files).")
        policy.check_text(user, body)
        message_id = str(uuid.uuid4())
        attachments = claim_files(connection, community_id, user["id"], file_ids, "direct_message", message_id)
        connection.execute("INSERT INTO community_direct_messages(id,community_id,sender_id,recipient_id,body,attachments) VALUES(?,?,?,?,?,?)", (message_id, community_id, user["id"], peer_id, body, json.dumps(attachments)))
        connection.execute("INSERT INTO notifications(id,user_id,kind,title,body) VALUES(?,?,'community_dm',?,?)", (str(uuid.uuid4()), peer_id, "New community message", user["display_name"] + " sent you a direct message."))
        return {"id": message_id, "community_id": community_id, "sender_id": user["id"], "recipient_id": peer_id, "body": body, "attachments": attachments, "display_name": user["display_name"]}
