"""Subject guides and practical labs."""

import uuid
from typing import Any, Dict, List

from ..db import db
from .paging import FIRST, Listing, Page, fetch
from .validation import json_fields

MAX_NOTES = 4000


def guides() -> List[Dict[str, Any]]:
    with db() as connection:
        return [json_fields(row, ("guide",)) for row in connection.execute("SELECT id,subject,title,level,guide FROM subject_guides WHERE is_active=1 ORDER BY sort_order,title")]


def labs() -> List[Dict[str, Any]]:
    with db() as connection:
        return [json_fields(row, ("materials", "steps", "safety_notes", "reflection_prompts")) for row in connection.execute("SELECT id,subject,title,question,materials,steps,safety_notes,reflection_prompts FROM practical_labs WHERE is_active=1 ORDER BY subject,title")]


def save_lab_run(user: Dict[str, Any], lab_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
    fields = {key: str(data.get(key, "")).strip() for key in ("prediction", "observations", "conclusion")}
    if any(len(text) > MAX_NOTES for text in fields.values()):
        raise ValueError("Keep each lab note under %d characters." % MAX_NOTES)
    if not fields["observations"]:
        raise ValueError("Add at least one observation before saving your lab run.")
    run_id = str(uuid.uuid4())
    with db() as connection:
        if not connection.execute("SELECT 1 FROM practical_labs WHERE id=? AND is_active=1", (lab_id,)).fetchone():
            raise LookupError("Lab not found.")
        connection.execute("INSERT INTO lab_runs(id,lab_id,user_id,prediction,observations,conclusion) VALUES(?,?,?,?,?,?)", (run_id, lab_id, user["id"], fields["prediction"], fields["observations"], fields["conclusion"]))
        connection.execute("INSERT OR IGNORE INTO achievements(id,user_id,badge_key) VALUES(?,?,?)", ("badge-first-lab-" + user["id"], user["id"], "first_lab"))
        return {"id": run_id, "lab_id": lab_id, **fields}


def lab_runs(user: Dict[str, Any], lab_id: str, page: Page = FIRST) -> Listing:
    with db() as connection:
        return fetch(connection, "SELECT id,lab_id,prediction,observations,conclusion,created_at FROM lab_runs WHERE user_id=? AND lab_id=?", (user["id"], lab_id), ("created_at", "rowid"), page, 10)
