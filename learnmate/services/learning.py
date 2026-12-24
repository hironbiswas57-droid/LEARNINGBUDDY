"""Learner profile, catalog, progress, goals, and focus operations."""

from datetime import date, datetime, timedelta
import json
import uuid
from typing import Any, Dict, List, Optional

from ..db import db
from . import policy
from .paging import FIRST, Listing, Page, fetch
from .validation import integer, iso_date, today_in


def _streak(connection, user_id: str, today: date) -> int:
    """Count consecutive study days. Today only adds to a streak; it does not break one."""
    active = {row[0] for row in connection.execute("SELECT record_date FROM streak_records WHERE user_id=? AND minutes>0", (user_id,))}
    day = today if today.isoformat() in active else today - timedelta(days=1)
    streak = 0
    while day.isoformat() in active:
        streak += 1
        day -= timedelta(days=1)
    return streak


def profile_for(user_id: str, timezone: Optional[str] = None) -> Dict[str, Any]:
    with db() as connection:
        row = connection.execute("SELECT u.id,u.email,u.display_name,u.role,u.age_bracket,u.preferred_language,p.* FROM users u LEFT JOIN learner_profiles p ON p.user_id=u.id WHERE u.id=?", (user_id,)).fetchone()
        if not row:
            return {}
        result = dict(row)
        result["streak_days"] = _streak(connection, user_id, today_in(timezone))
        for key in ("interests", "accessibility_preferences"):
            if result.get(key):
                result[key] = json.loads(result[key])
        return result


def update_profile(user_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
    allowed = {"display_name", "preferred_language", "education_level", "learning_pace", "interests", "accessibility_preferences", "daily_target_minutes"}
    unknown = set(data) - allowed
    if unknown:
        raise ValueError("Unsupported profile fields: " + ", ".join(sorted(unknown)))
    with db() as connection:
        if "display_name" in data:
            name = str(data["display_name"]).strip()
            if not name or len(name) > 100:
                raise ValueError("Display name is required and must be under 100 characters.")
            policy.check_text(dict(connection.execute("SELECT age_bracket FROM users WHERE id=?", (user_id,)).fetchone()), name)
            connection.execute("UPDATE users SET display_name=? WHERE id=?", (name, user_id))
        if "preferred_language" in data:
            language = str(data["preferred_language"]).strip()[:12]
            if not language:
                raise ValueError("Preferred language cannot be empty.")
            connection.execute("UPDATE users SET preferred_language=? WHERE id=?", (language, user_id))
        profile_fields = {key: data[key] for key in ("education_level", "learning_pace") if key in data}
        for key, value in profile_fields.items():
            if not isinstance(value, str) or not value.strip() or len(value) > 80:
                raise ValueError(key.replace("_", " ").capitalize() + " must be a non-empty string under 80 characters.")
            connection.execute("UPDATE learner_profiles SET " + key + "=? WHERE user_id=?", (value.strip(), user_id))
        for key in ("interests", "accessibility_preferences"):
            if key in data:
                value = data[key]
                if not isinstance(value, list) or len(value) > 30 or not all(isinstance(item, str) and len(item) <= 80 for item in value):
                    raise ValueError(key.replace("_", " ").capitalize() + " must be a list of up to 30 short strings.")
                connection.execute("UPDATE learner_profiles SET " + key + "=? WHERE user_id=?", (json.dumps(value), user_id))
        if "daily_target_minutes" in data:
            target = integer(data["daily_target_minutes"], "Daily target in minutes", 5, 480)
            connection.execute("UPDATE learner_profiles SET daily_target_minutes=? WHERE user_id=?", (target, user_id))
    return profile_for(user_id)


def courses_for(user: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Visitors see the courses that are open to everyone. Times allow about 100 words a minute, to read and think."""
    age, oldest = (policy.age(user),) * 2 if user else (13, 99)
    with db() as connection:
        rows = connection.execute("""SELECT c.id,c.title,c.description,c.level,(SELECT MAX(1,(COALESCE(SUM(LENGTH(l.content)),0)+599)/600) FROM lessons l WHERE l.course_id=c.id) AS duration_minutes,s.name AS subject,s.color,
          COALESCE(e.progress,0) AS progress, CASE WHEN e.user_id IS NULL THEN 0 ELSE 1 END AS enrolled,
          (SELECT COUNT(*) FROM lessons l WHERE l.course_id=c.id) AS lesson_count
          FROM courses c LEFT JOIN subjects s ON s.id=c.subject_id LEFT JOIN course_enrollments e ON e.course_id=c.id AND e.user_id=?
          WHERE c.is_published=1 AND c.age_min<=? AND c.age_max>=? ORDER BY c.title""", (user["id"] if user else "", age, oldest)).fetchall()
        return [dict(row) for row in rows]


def overview(user: Dict[str, Any]) -> Dict[str, Any]:
    today = today_in(user.get("timezone"))
    start = today - timedelta(days=6)
    with db() as connection:
        profile = connection.execute("SELECT xp,streak_days,daily_target_minutes FROM learner_profiles WHERE user_id=?", (user["id"],)).fetchone()
        minutes = {row["record_date"]: row["minutes"] for row in connection.execute("SELECT record_date,minutes FROM streak_records WHERE user_id=? AND record_date>=?", (user["id"], start.isoformat()))}
        goals = connection.execute("SELECT COUNT(*) total, SUM(completed) complete FROM learning_goals WHERE user_id=? AND due_date=?", (user["id"], today.isoformat())).fetchone()
        sessions = connection.execute("SELECT COUNT(*) total, COALESCE(SUM(CASE WHEN ended_at IS NOT NULL THEN 1 ELSE 0 END),0) completed FROM study_sessions WHERE user_id=? AND started_at>=?", (user["id"], start.isoformat())).fetchone()
        badges = connection.execute("SELECT badge_key,earned_at FROM achievements WHERE user_id=? ORDER BY earned_at DESC LIMIT 6", (user["id"],)).fetchall()
        week = [{"date": (start + timedelta(days=index)).isoformat(), "day": (start + timedelta(days=index)).strftime("%a"), "minutes": minutes.get((start + timedelta(days=index)).isoformat(), 0)} for index in range(7)]
        return {"week": week, "today_minutes": minutes.get(today.isoformat(), 0), "daily_target_minutes": profile["daily_target_minutes"] if profile else 60,
                "streak_days": _streak(connection, user["id"], today), "xp": profile["xp"] if profile else 0,
                "goals_today": {"total": goals["total"] or 0, "completed": goals["complete"] or 0},
                "study_sessions_week": sessions["total"], "badges": [dict(row) for row in badges]}


def goals_for(user_id: str, page: Page = FIRST) -> Listing:
    with db() as connection:
        return fetch(connection, "SELECT id,title,detail,due_date,completed,category FROM learning_goals WHERE user_id=?", (user_id,), ("due_date", "created_at", "rowid"), page, descending=False)


def create_goal(user_id: str, data: Dict[str, Any], timezone: Optional[str] = None) -> Dict[str, Any]:
    title = str(data.get("title", "")).strip()
    if not title or len(title) > 140:
        raise ValueError("Goal title is required and must be under 140 characters.")
    due_date = iso_date(data["due_date"], "Goal date") if data.get("due_date") else today_in(timezone).isoformat()
    goal_id = str(uuid.uuid4())
    with db() as connection:
        connection.execute("INSERT INTO learning_goals(id,user_id,title,detail,due_date,category) VALUES(?,?,?,?,?,?)", (goal_id, user_id, title, str(data.get("detail", ""))[:300], due_date, str(data.get("category") or "Learning")[:40]))
        row = connection.execute("SELECT id,title,detail,due_date,completed,category FROM learning_goals WHERE id=?", (goal_id,)).fetchone()
        return dict(row)


def update_goal(user_id: str, goal_id: str, completed: bool) -> Dict[str, Any]:
    with db() as connection:
        cursor = connection.execute("UPDATE learning_goals SET completed=? WHERE id=? AND user_id=?", (1 if completed else 0, goal_id, user_id))
        if cursor.rowcount == 0:
            raise LookupError("Goal not found.")
        row = connection.execute("SELECT id,title,detail,due_date,completed,category FROM learning_goals WHERE id=?", (goal_id,)).fetchone()
        return dict(row)


def delete_goal(user_id: str, goal_id: str) -> Dict[str, Any]:
    with db() as connection:
        if not connection.execute("DELETE FROM learning_goals WHERE id=? AND user_id=?", (goal_id, user_id)).rowcount:
            raise LookupError("Goal not found.")
    return {"id": goal_id, "deleted": True}


def lessons_for(course_id: str, user_id: str) -> List[Dict[str, Any]]:
    with db() as connection:
        enrolled = connection.execute("SELECT 1 FROM course_enrollments WHERE user_id=? AND course_id=?", (user_id, course_id)).fetchone()
        if not enrolled:
            raise PermissionError("Enroll in this course before opening its lessons.")
        return [dict(row) for row in connection.execute("""SELECT l.id,l.title,l.kind,l.content,l.order_index,
          CASE WHEN c.user_id IS NULL THEN 0 ELSE 1 END AS completed
          FROM lessons l LEFT JOIN lesson_completions c ON c.lesson_id=l.id AND c.user_id=? WHERE l.course_id=? ORDER BY l.order_index""", (user_id, course_id))]


def complete_lesson(user_id: str, lesson_id: str) -> Dict[str, Any]:
    with db() as connection:
        lesson = connection.execute("SELECT course_id FROM lessons WHERE id=?", (lesson_id,)).fetchone()
        enrolled = connection.execute("SELECT 1 FROM course_enrollments WHERE user_id=? AND course_id=?", (user_id, lesson["course_id"])).fetchone() if lesson else None
        if not lesson or not enrolled:
            raise PermissionError("The lesson is unavailable for this learner.")
        inserted = connection.execute("INSERT OR IGNORE INTO lesson_completions(user_id,lesson_id) VALUES(?,?)", (user_id, lesson_id)).rowcount
        total = connection.execute("SELECT COUNT(*) FROM lessons WHERE course_id=?", (lesson["course_id"],)).fetchone()[0]
        done = connection.execute("SELECT COUNT(*) FROM lesson_completions lc JOIN lessons l ON l.id=lc.lesson_id WHERE lc.user_id=? AND l.course_id=?", (user_id, lesson["course_id"])).fetchone()[0]
        progress = done / max(total, 1)
        connection.execute("UPDATE course_enrollments SET progress=? WHERE user_id=? AND course_id=?", (progress, user_id, lesson["course_id"]))
        if inserted:
            connection.execute("UPDATE learner_profiles SET xp=xp+25 WHERE user_id=?", (user_id,))
            connection.execute("INSERT OR IGNORE INTO achievements(id,user_id,badge_key) VALUES(?,?,?)", (str(uuid.uuid4()), user_id, "first_lesson"))
        certificate = connection.execute("SELECT id FROM certificates WHERE user_id=? AND course_id=?", (user_id, lesson["course_id"])).fetchone()
        if total > 0 and done == total:
            if not certificate:
                connection.execute("INSERT OR IGNORE INTO certificates(id,user_id,course_id) VALUES(?,?,?)", ("cert-" + uuid.uuid4().hex, user_id, lesson["course_id"]))
                certificate = connection.execute("SELECT id FROM certificates WHERE user_id=? AND course_id=?", (user_id, lesson["course_id"])).fetchone()
            connection.execute("INSERT OR IGNORE INTO achievements(id,user_id,badge_key) VALUES(?,?,?)", (str(uuid.uuid4()), user_id, "course_complete"))
        return {"lesson_id": lesson_id, "completed": True, "course_progress": progress, "xp_awarded": 25 if inserted else 0, "certificate_id": certificate["id"] if certificate else None}


def course_certificate(user_id: str, course_id: str) -> Dict[str, Any]:
    with db() as connection:
        row = connection.execute("SELECT c.id,c.issued_at,course.title AS course_title,u.display_name FROM certificates c JOIN courses course ON course.id=c.course_id JOIN users u ON u.id=c.user_id WHERE c.user_id=? AND c.course_id=?", (user_id, course_id)).fetchone()
        if not row:
            raise LookupError("Complete every course lesson to earn its certificate.")
        return dict(row)


def enroll(user: Dict[str, Any], course_id: str) -> Dict[str, Any]:
    user_id = user["id"]
    with db() as connection:
        course = connection.execute("SELECT id FROM courses WHERE id=? AND is_published=1 AND age_min<=? AND age_max>=?", (course_id, policy.age(user), policy.age(user))).fetchone()
        if not course:
            raise LookupError("Course not found.")
        connection.execute("INSERT OR IGNORE INTO course_enrollments(user_id,course_id) VALUES(?,?)", (user_id, course_id))
        return dict(connection.execute("SELECT course_id,progress,enrolled_at FROM course_enrollments WHERE user_id=? AND course_id=?", (user_id, course_id)).fetchone())


def start_focus(user_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
    duration = integer(data.get("planned_minutes", 25), "Focus duration in minutes", 1, 180)
    course_id = data.get("course_id")
    if course_id:
        with db() as connection:
            enrolled = connection.execute("SELECT 1 FROM course_enrollments WHERE user_id=? AND course_id=?", (user_id, course_id)).fetchone()
            if not enrolled:
                raise PermissionError("Enroll in a course before attaching it to a focus session.")
    session_id = str(uuid.uuid4())
    with db(immediate=True) as connection:
        # Nobody studies two rounds at once, so a new one replaces a round left open here or on another device.
        connection.execute("UPDATE study_sessions SET focus_state='cancelled',ended_at=CURRENT_TIMESTAMP WHERE user_id=? AND ended_at IS NULL", (user_id,))
        connection.execute("INSERT INTO study_sessions(id,user_id,course_id,started_at,planned_minutes,focus_state) VALUES(?,?,?,CURRENT_TIMESTAMP,?,'active')", (session_id, user_id, course_id, duration))
        return dict(connection.execute("SELECT id,course_id,started_at,planned_minutes,focus_state,distraction_count FROM study_sessions WHERE id=?", (session_id,)).fetchone())


def update_focus(user_id: str, session_id: str, state: str, timezone: Optional[str] = None) -> Dict[str, Any]:
    if state not in ("active", "paused", "completed", "cancelled"):
        raise ValueError("Focus state must be active, paused, completed, or cancelled.")
    with db(immediate=True) as connection:
        session = connection.execute("SELECT focus_state,ended_at FROM study_sessions WHERE id=? AND user_id=?", (session_id, user_id)).fetchone()
        if not session:
            raise LookupError("Study session not found.")
        if not session["ended_at"] and state != session["focus_state"]:
            if session["focus_state"] == "paused":
                connection.execute("UPDATE study_sessions SET paused_seconds=paused_seconds+MAX(0,CAST((julianday('now')-julianday(paused_at))*86400 AS INTEGER)),paused_at=NULL WHERE id=?", (session_id,))
            if state == "paused":
                connection.execute("UPDATE study_sessions SET focus_state='paused',paused_at=CURRENT_TIMESTAMP WHERE id=?", (session_id,))
            elif state == "active":
                connection.execute("UPDATE study_sessions SET focus_state='active' WHERE id=?", (session_id,))
            else:
                connection.execute("UPDATE study_sessions SET focus_state=?,ended_at=CURRENT_TIMESTAMP WHERE id=?", (state, session_id))
            if state == "completed":
                _record_focus(connection, user_id, session_id, timezone)
        return dict(connection.execute("SELECT id,started_at,ended_at,planned_minutes,focus_state,distraction_count FROM study_sessions WHERE id=?", (session_id,)).fetchone())


def _record_focus(connection, user_id: str, session_id: str, timezone: Optional[str]) -> None:
    today = today_in(timezone)
    # A round counts for the day it ran out, even if the laptop was closed and it is saved days later.
    ended = connection.execute("SELECT MIN(datetime(ended_at),datetime(started_at,'+'||(planned_minutes*60+paused_seconds)||' seconds')) FROM study_sessions WHERE id=?", (session_id,)).fetchone()[0]
    day = today_in(timezone, datetime.fromisoformat(ended + "+00:00"))
    minutes = connection.execute("SELECT MIN(planned_minutes,MAX(1,CAST(((julianday(ended_at)-julianday(started_at))*86400-paused_seconds)/60 AS INTEGER))) FROM study_sessions WHERE id=?", (session_id,)).fetchone()[0]
    connection.execute("INSERT INTO streak_records(user_id,record_date,minutes) VALUES(?,?,?) ON CONFLICT(user_id,record_date) DO UPDATE SET minutes=minutes+excluded.minutes", (user_id, day.isoformat(), minutes))
    streak = _streak(connection, user_id, today)
    connection.execute("UPDATE learner_profiles SET streak_days=? WHERE user_id=?", (streak, user_id))
    for days, badge in ((3, "three_day_streak"), (7, "seven_day_streak")):
        if streak >= days:
            connection.execute("INSERT OR IGNORE INTO achievements(id,user_id,badge_key) VALUES(?,?,?)", (str(uuid.uuid4()), user_id, badge))
