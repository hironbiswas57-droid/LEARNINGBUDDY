"""Curated answers, votes, and verification."""

import uuid
from typing import Any, Dict, List, Optional

from ..db import db
from .validation import json_fields


def answers(user: Optional[Dict[str, Any]], query: str = "", subject: str = "", limit: int = 30) -> List[Dict[str, Any]]:
    where = ["1=1"]
    values: List[Any] = []
    if query.strip():
        where.append("(a.question LIKE ? OR a.topic LIKE ? OR a.tags LIKE ?)")
        term = "%" + query.strip()[:100] + "%"
        values.extend([term, term, term])
    if subject.strip():
        where.append("a.subject = ?")
        values.append(subject.strip()[:80])
    values.extend([user["id"] if user else "", max(1, min(int(limit), 100))])
    with db() as connection:
        rows = connection.execute(f"""SELECT a.*,
            (SELECT COUNT(*) FROM answer_feedback f WHERE f.answer_id=a.id AND f.vote=1) AS helpful_count,
            (SELECT COUNT(*) FROM answer_feedback f WHERE f.answer_id=a.id AND f.vote=-1) AS needs_work_count,
            (SELECT vote FROM answer_feedback f WHERE f.answer_id=a.id AND f.user_id=?) AS my_vote
          FROM curated_answers a WHERE {' AND '.join(where)}
          ORDER BY CASE a.verification_status WHEN 'expert_verified' THEN 0 WHEN 'community_verified' THEN 1 WHEN 'ai_reviewed' THEN 2 ELSE 3 END,
            a.confidence DESC, helpful_count DESC, a.created_at DESC LIMIT ?""", [user["id"] if user else ""] + values[:-2] + values[-1:]).fetchall()
        return [json_fields(row, ("prerequisites", "assumptions", "steps", "pitfalls", "sources", "tags")) for row in rows]


def vote_answer(user: Dict[str, Any], answer_id: str, vote: int, note: str = "") -> Dict[str, Any]:
    if vote not in (-1, 1):
        raise ValueError("Vote must be 1 (helpful) or -1 (needs work).")
    with db() as connection:
        if not connection.execute("SELECT 1 FROM curated_answers WHERE id=?", (answer_id,)).fetchone():
            raise LookupError("Curated answer not found.")
        connection.execute("INSERT INTO answer_feedback(answer_id,user_id,vote,note) VALUES(?,?,?,?) ON CONFLICT(answer_id,user_id) DO UPDATE SET vote=excluded.vote,note=excluded.note,created_at=CURRENT_TIMESTAMP", (answer_id, user["id"], vote, str(note)[:500]))
        counts = connection.execute("SELECT SUM(CASE WHEN vote=1 THEN 1 ELSE 0 END) AS yes,SUM(CASE WHEN vote=-1 THEN 1 ELSE 0 END) AS no FROM answer_feedback WHERE answer_id=?", (answer_id,)).fetchone()
        # Votes are a signal for reviewers. Only a reviewer changes the verification status.
        status = connection.execute("SELECT verification_status FROM curated_answers WHERE id=?", (answer_id,)).fetchone()[0]
        return {"saved": True, "helpful_count": counts["yes"] or 0, "needs_work_count": counts["no"] or 0, "verification_status": status}


def set_answer_verification(reviewer: Dict[str, Any], answer_id: str, status: str) -> Dict[str, Any]:
    if status not in ("expert_verified", "community_verified", "ai_reviewed", "unverified"):
        raise ValueError("Choose a listed verification status.")
    with db() as connection:
        if not connection.execute("UPDATE curated_answers SET verification_status=? WHERE id=?", (status, answer_id)).rowcount:
            raise LookupError("Curated answer not found.")
        connection.execute("INSERT INTO audit_logs(id,actor_id,action,resource_type,resource_id,detail) VALUES(?,?,'answer.verification_changed','curated_answer',?,?)", (str(uuid.uuid4()), reviewer["id"], answer_id, status))
    return {"id": answer_id, "verification_status": status}
