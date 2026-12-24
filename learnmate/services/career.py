"""Role-inspired practice simulations and learner-owned skill credentials."""

import json
import uuid
from typing import Any, Dict, List, Optional

from ..db import db


BADGE_KEY = "career_lab_foundations"


def simulations(user_id: Optional[str] = None) -> List[Dict[str, Any]]:
    with db() as connection:
        rows = connection.execute("""SELECT j.id,j.title,s.name AS skill,j.content
            FROM job_simulations j LEFT JOIN skills s ON s.id=j.skill_id
            WHERE j.id LIKE 'sim-%' ORDER BY j.id""").fetchall()
        # LEFT JOIN user progress separately so the public scenario never includes its answer key.
        output = []
        for row in rows:
            content = json.loads(row["content"] or "{}")
            item = {"id": row["id"], "title": row["title"], "skill": row["skill"],
                    "role": content.get("role", "Learning role"), "level": content.get("level", "Starter"),
                    "duration_minutes": content.get("duration_minutes", 12), "scenario": content.get("scenario", ""),
                    "task": content.get("task", ""), "options": content.get("options", []),
                    "skills": content.get("skills", [])}
            if user_id:
                progress = connection.execute("""SELECT COUNT(*) AS attempts,
                    MAX(passed) AS passed,MAX(score) AS best_score
                    FROM career_simulation_attempts WHERE user_id=? AND simulation_id=?""",
                    (user_id, row["id"])).fetchone()
                item.update({"attempt_count": progress["attempts"], "passed": bool(progress["passed"]),
                             "best_score": progress["best_score"]})
            else:
                item.update({"attempt_count": 0, "passed": False, "best_score": None})
            output.append(item)
        return output


def submit(user: Optional[Dict[str, Any]], simulation_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
    selected = str(data.get("selected_option", "")).strip()[:80]
    response = str(data.get("response", "")).strip()
    if not selected or len(response) < 24 or len(response) > 2500:
        raise ValueError("Choose an approach and add a short explanation of at least 24 characters.")
    with db(immediate=True) as connection:
        row = connection.execute("SELECT id,title,content FROM job_simulations WHERE id=? AND id LIKE 'sim-%'", (simulation_id,)).fetchone()
        if not row:
            raise LookupError("Career simulation not found.")
        content = json.loads(row["content"] or "{}")
        options = content.get("options", [])
        if selected not in {option.get("id") for option in options}:
            raise ValueError("Choose one of the listed approaches.")
        choice_correct = selected == content.get("correct_option")
        normalized = response.casefold()
        rubric = []
        points = 40 if choice_correct else 0
        for criterion in content.get("criteria", []):
            matched = any(str(term).casefold() in normalized for term in criterion.get("terms", []))
            if matched:
                points += 20
            rubric.append({"label": criterion.get("label", "Explain your reasoning"), "met": matched})
        score = min(100, points)
        passed = score >= 70
        encouragement = ("Your decision is well supported. " if choice_correct else "You made a clear choice. Compare it with the scenario goals and refine your reasoning. ")
        next_steps = ["Add a point about " + item["label"].lower() + "." for item in rubric if not item["met"]]
        feedback = encouragement + ("For a stronger work sample, " + " ".join(next_steps) if next_steps else content.get("coach_note", "Keep the evidence and constraints visible in your explanation."))
        if not user:
            return {"saved": False, "score": score, "passed": passed, "feedback": feedback,
                    "rubric": rubric, "choice_aligned": choice_correct,
                    "progress": {"completed": 0, "total": _simulation_count(connection)},
                    "credential": None}

        previous_pass = connection.execute("SELECT 1 FROM career_simulation_attempts WHERE user_id=? AND simulation_id=? AND passed=1 LIMIT 1", (user["id"], simulation_id)).fetchone()
        connection.execute("""INSERT INTO career_simulation_attempts
            (id,user_id,simulation_id,selected_option,response_text,score,passed,rubric_result)
            VALUES(?,?,?,?,?,?,?,?)""",
            (str(uuid.uuid4()), user["id"], simulation_id, selected, response, score, int(passed), json.dumps(rubric)))
        xp_awarded = 0
        if passed and not previous_pass:
            xp_awarded = 20
            connection.execute("UPDATE learner_profiles SET xp=xp+? WHERE user_id=?", (xp_awarded, user["id"]))
            connection.execute("INSERT OR IGNORE INTO achievements(id,user_id,badge_key) VALUES(?,?,?)", (str(uuid.uuid4()), user["id"], "career_simulation_first_pass"))
        total = _simulation_count(connection)
        completed = connection.execute("SELECT COUNT(DISTINCT simulation_id) FROM career_simulation_attempts WHERE user_id=? AND passed=1", (user["id"],)).fetchone()[0]
        credential = None
        if total and completed >= total:
            credential = connection.execute("SELECT id,title,credential_code,issued_at,evidence FROM career_credentials WHERE user_id=? AND credential_key=?", (user["id"], BADGE_KEY)).fetchone()
            if not credential:
                evidence = {"completed_simulations": int(completed), "total_simulations": int(total), "basis": "Passed LearnMate practice simulations. This is a platform badge, not an external professional certification."}
                connection.execute("""INSERT INTO career_credentials(id,credential_code,user_id,credential_key,title,evidence)
                    VALUES(?,?,?,?,?,?)""",
                    ("career-" + uuid.uuid4().hex, "LM-" + uuid.uuid4().hex[:10].upper(), user["id"], BADGE_KEY, "Career Lab Foundations", json.dumps(evidence)))
                credential = connection.execute("SELECT id,title,credential_code,issued_at,evidence FROM career_credentials WHERE user_id=? AND credential_key=?", (user["id"], BADGE_KEY)).fetchone()
                connection.execute("INSERT OR IGNORE INTO achievements(id,user_id,badge_key) VALUES(?,?,?)", (str(uuid.uuid4()), user["id"], BADGE_KEY))
        return {"saved": True, "score": score, "passed": passed, "feedback": feedback,
                "rubric": rubric, "choice_aligned": choice_correct, "xp_awarded": xp_awarded,
                "progress": {"completed": int(completed), "total": int(total)},
                "credential": _credential(credential) if credential else None}


def portfolio(user_id: str) -> Dict[str, Any]:
    with db() as connection:
        total = _simulation_count(connection)
        rows = connection.execute("""SELECT id,title,credential_code,evidence,issued_at
            FROM career_credentials WHERE user_id=? ORDER BY issued_at DESC""", (user_id,)).fetchall()
        completed = connection.execute("SELECT COUNT(DISTINCT simulation_id) FROM career_simulation_attempts WHERE user_id=? AND passed=1", (user_id,)).fetchone()[0]
        return {"completed_simulations": int(completed), "total_simulations": int(total),
                "credentials": [{**dict(row), "evidence": json.loads(row["evidence"] or "{}")} for row in rows]}


def credential(user_id: str, credential_id: str) -> Dict[str, Any]:
    with db() as connection:
        row = connection.execute("SELECT id,title,credential_code,evidence,issued_at FROM career_credentials WHERE id=? AND user_id=?", (credential_id, user_id)).fetchone()
        if not row:
            raise LookupError("Career badge not found.")
        result = dict(row)
        result["evidence"] = json.loads(result["evidence"] or "{}")
        return result


def _simulation_count(connection) -> int:
    return int(connection.execute("SELECT COUNT(*) FROM job_simulations WHERE id LIKE 'sim-%'").fetchone()[0])


def _credential(row) -> Optional[Dict[str, Any]]:
    if not row:
        return None
    result = dict(row)
    result["evidence"] = json.loads(result["evidence"] or "{}")
    return result
