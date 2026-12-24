"""Mind maps, flashcards, and other views a learner saves."""

import json
import uuid
from typing import Any, Dict

from ..db import db
from .paging import FIRST, Listing, Page, fetch
from .validation import json_fields

MAX_SAVED = 300


def create_artifact(user: Dict[str, Any], data: Dict[str, Any]) -> Dict[str, Any]:
    allowed = {"mind_map", "flashcards", "summary", "knowledge_graph", "tool"}
    kind = str(data.get("artifact_type", ""))
    title = str(data.get("title", "")).strip()[:160]
    content = data.get("content")
    if kind not in allowed or not title or not isinstance(content, (dict, list, str)):
        raise ValueError("Choose a supported study view and provide a title and structured content.")
    serialized = json.dumps(content, ensure_ascii=False)
    if len(serialized) > 30000:
        raise ValueError("A generated study view cannot exceed 30 KB.")
    artifact_id = str(uuid.uuid4())
    with db(immediate=True) as connection:
        if connection.execute("SELECT COUNT(*) FROM generated_artifacts WHERE user_id=?", (user["id"],)).fetchone()[0] >= MAX_SAVED:
            raise ValueError("You can keep up to %d study views. Delete one you no longer need first." % MAX_SAVED)
        connection.execute("INSERT INTO generated_artifacts(id,user_id,artifact_type,title,source_kind,source_id,content,verification_status) VALUES(?,?,?,?,?,?,?,'unverified')", (artifact_id, user["id"], kind, title, str(data.get("source_kind", "prompt"))[:40], str(data.get("source_id", ""))[:100] or None, serialized))
    return {"id": artifact_id, "artifact_type": kind, "title": title, "content": content, "verification_status": "unverified"}


def artifacts(user: Dict[str, Any], page: Page = FIRST) -> Listing:
    with db() as connection:
        return fetch(connection, "SELECT id,artifact_type,title,source_kind,source_id,content,verification_status,created_at FROM generated_artifacts WHERE user_id=?", (user["id"],), ("created_at", "rowid"), page, build=lambda row: json_fields(row, ("content",)))
