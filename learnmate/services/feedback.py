"""Product feedback intake and moderation queue."""

import uuid
from typing import Any, Dict, Optional

from ..db import db
from . import integrations
from .paging import FIRST, Listing, Page, fetch


def submit(user: Optional[Dict[str, Any]], data: Dict[str, Any], source: str = "learnmate", external_id: Optional[str] = None) -> Dict[str, Any]:
    category = str(data.get("category", "other")).strip().lower()
    message = str(data.get("message", "")).strip()
    try:
        rating = int(data.get("rating", 0))
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("Choose a rating from 1 to 5.") from exc
    if category not in ("idea", "bug", "content", "other"):
        raise ValueError("Choose an idea, bug, content, or other feedback category.")
    if not 1 <= rating <= 5 or not 10 <= len(message) <= 2000:
        raise ValueError("Choose a 1–5 rating and write 10–2000 characters of feedback.")
    integration_consent = bool(data.get("share_with_team")) or source == "tally"
    feedback_id = str(uuid.uuid4())
    with db() as connection:
        cursor = connection.execute("INSERT OR IGNORE INTO product_feedback(id,user_id,category,rating,message,source,external_id,integration_consent) VALUES(?,?,?,?,?,?,?,?)", (feedback_id, user["id"] if user else None, category, rating, message, source, external_id, int(integration_consent)))
        if not cursor.rowcount and external_id:
            row = connection.execute("SELECT id FROM product_feedback WHERE external_id=?", (external_id,)).fetchone()
            return {"id": row["id"], "saved": True, "duplicate": True}
    if integration_consent:
        integrations.sync_feedback(feedback_id, category, rating, message, source)
        integrations.notify_slack("new feedback", feedback_id, category + " · " + str(rating) + "/5")
    return {"id": feedback_id, "saved": True, "sent_to_integrations": integration_consent}


def ingest_tally(payload: Dict[str, Any]) -> Dict[str, Any]:
    if payload.get("eventType") != "FORM_RESPONSE" or not isinstance(payload.get("data"), dict):
        raise ValueError("Only Tally form responses can be imported.")
    event = payload["data"]
    fields = event.get("fields") if isinstance(event.get("fields"), list) else []
    labeled = {}
    for field in fields:
        if not isinstance(field, dict):
            continue
        label = str(field.get("label", "")).strip().lower()
        value = field.get("value", "")
        if isinstance(value, list):
            value = ", ".join(str(part) for part in value)
        if label:
            labeled[label] = str(value).strip()
    category_value = next((v.casefold() for k, v in labeled.items() if "category" in k or "type" in k), "other")
    category = next((item for item in ("idea", "bug", "content", "other") if item in category_value), "other")
    rating_value = next((v for k, v in labeled.items() if "rating" in k or "score" in k), "0")
    try:
        rating = int(float(rating_value))
    except (ValueError, OverflowError):
        rating = 0
    message = next((v for k, v in labeled.items() if any(word in k for word in ("feedback", "review", "message", "suggestion", "comment")) and v), "")
    if not message:
        raise ValueError("The Tally form needs a field labeled Feedback, Review, Message, Suggestion, or Comment.")
    external_id = str(payload.get("eventId") or event.get("submissionId") or event.get("responseId") or "")[:120] or None
    result = submit(None, {"category": category, "rating": rating, "message": message}, "tally", external_id)
    return result


def queue(page: Page = FIRST) -> Listing:
    with db() as connection:
        return fetch(connection, "SELECT f.id,f.category,f.rating,f.message,f.source,f.status,f.created_at,u.display_name FROM product_feedback f LEFT JOIN users u ON u.id=f.user_id", (), ("f.created_at", "f.rowid"), page, 100)


def update_status(feedback_id: str, status: str):
    if status not in ("reviewed", "planned", "closed"):
        raise ValueError("Choose reviewed, planned, or closed.")
    with db() as connection:
        result = connection.execute("UPDATE product_feedback SET status=? WHERE id=?", (status, feedback_id))
        if not result.rowcount:
            raise LookupError("Feedback item not found.")
        return dict(connection.execute("SELECT id,status FROM product_feedback WHERE id=?", (feedback_id,)).fetchone())
