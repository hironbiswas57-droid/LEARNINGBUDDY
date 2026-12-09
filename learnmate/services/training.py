"""Consent-based source review and supervised-example preparation."""

import json
import re
import uuid
from typing import Any, Dict, List

from ..db import db


CONSENT_VERSION = "shared-study-refinement-v1"
SUBJECTS = {"biology": "Biology", "chemistry": "Chemistry", "physics": "Physics"}


def own_contributions(user: Dict[str, Any]) -> List[Dict[str, Any]]:
    with db() as connection:
        rows = connection.execute(
            """SELECT c.id,c.document_id,d.title,d.subject,c.status,c.consented_at,c.review_note,
                      (SELECT COUNT(*) FROM ai_training_examples e WHERE e.contribution_id=c.id AND e.status!='revoked') AS candidate_examples
               FROM ai_training_contributions c JOIN learning_documents d ON d.id=c.document_id
               WHERE c.user_id=? ORDER BY c.created_at DESC""", (user["id"],)
        ).fetchall()
        return [dict(row) for row in rows]


def revoke(user: Dict[str, Any], contribution_id: str) -> Dict[str, Any]:
    with db() as connection:
        row = connection.execute(
            "SELECT shared_material_id FROM ai_training_contributions WHERE id=? AND user_id=?",
            (contribution_id, user["id"]),
        ).fetchone()
        if not row:
            raise LookupError("Training contribution not found.")
        if row["shared_material_id"]:
            connection.execute(
                "UPDATE learning_materials SET is_active=0,title='Withdrawn source',topic='',subtopic='',summary='Contributor withdrew this source.',explanation='Contributor withdrew this source.' WHERE id=?",
                (row["shared_material_id"],),
            )
        connection.execute(
            "UPDATE ai_training_examples SET status='revoked',prompt='',completion='' WHERE contribution_id=?",
            (contribution_id,),
        )
        connection.execute(
            "UPDATE ai_training_contributions SET status='revoked',revoked_at=CURRENT_TIMESTAMP,updated_at=CURRENT_TIMESTAMP WHERE id=?",
            (contribution_id,),
        )
        return {"id": contribution_id, "status": "revoked", "shared_source_disabled": bool(row["shared_material_id"])}


def review_queue(limit: int = 30) -> List[Dict[str, Any]]:
    with db() as connection:
        rows = connection.execute(
            """SELECT c.id,c.user_id,c.document_id,c.consent_version,c.consented_at,
                      d.title,d.subject,d.page_count,length(d.extracted_text) AS text_characters,
                      substr(d.extracted_text,1,6000) AS text_preview
               FROM ai_training_contributions c JOIN learning_documents d ON d.id=c.document_id
               WHERE c.status='pending_review' ORDER BY c.created_at LIMIT ?""",
            (max(1, min(int(limit), 100)),),
        ).fetchall()
        return [dict(row) for row in rows]


def review_detail(contribution_id: str) -> Dict[str, Any]:
    with db() as connection:
        row = connection.execute(
            """SELECT c.id,c.user_id,c.document_id,c.consent_version,c.status,c.consented_at,
                      d.title,d.subject,d.page_count,d.extracted_text
               FROM ai_training_contributions c JOIN learning_documents d ON d.id=c.document_id WHERE c.id=?""",
            (contribution_id,),
        ).fetchone()
        if not row:
            raise LookupError("Training contribution not found.")
        return dict(row)


def review_contribution(reviewer: Dict[str, Any], contribution_id: str, decision: str, note: str = "") -> Dict[str, Any]:
    if decision not in ("approve", "reject"):
        raise ValueError("Decision must be approve or reject.")
    with db() as connection:
        row = connection.execute(
            """SELECT c.id,c.status,c.shared_material_id,d.title,d.subject,d.extracted_text
               FROM ai_training_contributions c JOIN learning_documents d ON d.id=c.document_id WHERE c.id=?""",
            (contribution_id,),
        ).fetchone()
        if not row:
            raise LookupError("Training contribution not found.")
        if row["status"] != "pending_review":
            raise ValueError("Only pending contributions can be reviewed.")
        material_id = row["shared_material_id"]
        if decision == "approve":
            subject = SUBJECTS.get(str(row["subject"] or "").strip().casefold())
            content = re.sub(r"\s+", " ", row["extracted_text"] or "").strip()
            if not subject or len(content) < 80:
                raise ValueError("Only substantial Biology, Chemistry, or Physics notes can enter shared retrieval.")
            material_id = "contribution-" + uuid.uuid4().hex
            summary = content[:360]
            connection.execute(
                """INSERT INTO learning_materials
                   (id,subject,title,topic,subtopic,level,summary,explanation,structured_content,
                    source_title,source_url,source_dataset,source_record,verification_status,is_active)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,'human_reviewed_contribution',1)""",
                (material_id, subject, row["title"][:180], row["title"][:120], "Learner-contributed notes",
                 "General", summary, content[:150000], "{}", "Reviewed learner contribution", "",
                 "user_contributed_notes", 0),
            )
            status = "approved_for_retrieval"
        else:
            status = "rejected"
            connection.execute(
                "UPDATE ai_training_examples SET status='rejected',prompt='',completion='',review_note=? WHERE contribution_id=? AND status='pending_review'",
                (str(note)[:500], contribution_id),
            )
        connection.execute(
            """UPDATE ai_training_contributions SET status=?,shared_material_id=?,reviewer_id=?,review_note=?,
               reviewed_at=CURRENT_TIMESTAMP,updated_at=CURRENT_TIMESTAMP WHERE id=?""",
            (status, material_id if decision == "approve" else None, reviewer["id"], str(note)[:500], contribution_id),
        )
        return {"id": contribution_id, "status": status, "shared_material_id": material_id if decision == "approve" else None}


def example_queue(limit: int = 50) -> List[Dict[str, Any]]:
    with db() as connection:
        rows = connection.execute(
            """SELECT e.id,e.contribution_id,e.prompt,e.completion,e.created_at,d.title,d.subject
               FROM ai_training_examples e JOIN ai_training_contributions c ON c.id=e.contribution_id
               JOIN learning_documents d ON d.id=c.document_id
               WHERE e.status='pending_review' AND c.status='approved_for_retrieval'
               ORDER BY e.created_at LIMIT ?""",
            (max(1, min(int(limit), 100)),),
        ).fetchall()
        return [dict(row) for row in rows]


def review_example(reviewer: Dict[str, Any], example_id: str, decision: str, note: str = "") -> Dict[str, Any]:
    if decision not in ("approve", "reject"):
        raise ValueError("Decision must be approve or reject.")
    with db() as connection:
        row = connection.execute(
            """SELECT e.id,c.status FROM ai_training_examples e JOIN ai_training_contributions c
               ON c.id=e.contribution_id WHERE e.id=? AND e.status='pending_review'""",
            (example_id,),
        ).fetchone()
        if not row:
            raise LookupError("Training example not found.")
        if row["status"] != "approved_for_retrieval":
            raise ValueError("Review the source contribution before its answer example.")
        status = "approved" if decision == "approve" else "rejected"
        connection.execute(
            """UPDATE ai_training_examples SET status=?,reviewer_id=?,review_note=?,reviewed_at=CURRENT_TIMESTAMP
               WHERE id=?""",
            (status, reviewer["id"], str(note)[:500], example_id),
        )
        return {"id": example_id, "status": status}


def export_approved_examples() -> Dict[str, Any]:
    """Return portable chat SFT rows; this does not fine-tune a model."""
    with db() as connection:
        rows = connection.execute(
            """SELECT e.prompt,e.completion FROM ai_training_examples e
               JOIN ai_training_contributions c ON c.id=e.contribution_id
               WHERE e.status='approved' AND c.status='approved_for_retrieval'
               ORDER BY e.created_at"""
        ).fetchall()
        examples = [{"messages": [
            {"role": "user", "content": row["prompt"]},
            {"role": "assistant", "content": row["completion"]},
        ]} for row in rows]
        jsonl = "\n".join(json.dumps(example, ensure_ascii=False) for example in examples)
        return {"format": "chat-supervised-fine-tuning-jsonl", "count": len(examples), "examples": examples, "jsonl": jsonl,
                "note": "Exported examples are curated candidates. Uploading this file to a compatible training service is a separate, explicit operation."}


def record_plan_feedback(user: Dict[str, Any], message_id: str, helpful: Any, note: str = "") -> Dict[str, Any]:
    if not isinstance(helpful, bool):
        raise ValueError("Mark whether the subject order was helpful.")
    with db() as connection:
        owned = connection.execute(
            """SELECT m.id FROM ai_messages m JOIN ai_conversations c ON c.id=m.conversation_id
               WHERE m.id=? AND m.role='assistant' AND c.user_id=?""",
            (message_id, user["id"]),
        ).fetchone()
        if not owned:
            raise LookupError("Tutor answer not found.")
        connection.execute(
            """INSERT INTO ai_tutor_plan_feedback(message_id,user_id,helpful,note) VALUES(?,?,?,?)
               ON CONFLICT(message_id,user_id) DO UPDATE SET helpful=excluded.helpful,note=excluded.note,created_at=CURRENT_TIMESTAMP""",
            (message_id, user["id"], int(helpful), str(note)[:300]),
        )
        return {"saved": True, "helpful": helpful, "used_for_automatic_training": False}


def subject_feedback_queue(limit: int = 100) -> List[Dict[str, Any]]:
    with db() as connection:
        rows = connection.execute(
            """SELECT f.message_id,f.user_id,f.helpful,f.note,f.created_at,q.query_text,q.subject_plan,q.retrieval_method
               FROM ai_tutor_plan_feedback f
               JOIN ai_retrieval_queries q ON q.assistant_message_id=f.message_id
               ORDER BY f.created_at DESC LIMIT ?""",
            (max(1, min(int(limit), 250)),),
        ).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            item["helpful"] = bool(item["helpful"])
            item["subject_plan"] = json.loads(item["subject_plan"] or "{}")
            result.append(item)
        return result
