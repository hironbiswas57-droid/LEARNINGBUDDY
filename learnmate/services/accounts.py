"""Password changes, and exporting or deleting everything an account holds."""

import hashlib
import json
import secrets
import time
import uuid
from typing import Any, Dict

from ..config import settings
from ..db import db
from ..security import password_hash, password_matches
from . import mail, storage, training
from .errors import ServiceError

RESET_SECONDS = 30 * 60
# Where a person's own records are kept: section, table, and the column with their ID.
OWNED = (
    ("profile", "learner_profiles", "user_id"), ("community_profile", "community_profiles", "user_id"), ("goals", "learning_goals", "user_id"),
    ("courses", "course_enrollments", "user_id"), ("completed_lessons", "lesson_completions", "user_id"), ("focus_sessions", "study_sessions", "user_id"),
    ("streaks", "streak_records", "user_id"), ("achievements", "achievements", "user_id"), ("certificates", "certificates", "user_id"),
    ("tutor_conversations", "ai_conversations", "user_id"), ("curiosity_questions", "curiosity_questions", "user_id"), ("curiosity_preferences", "curiosity_preferences", "user_id"),
    ("curiosity_room_messages", "curiosity_room_messages", "user_id"), ("article_activity", "research_article_events", "user_id"), ("answer_votes", "answer_feedback", "user_id"),
    ("documents", "learning_documents", "user_id"), ("document_notes", "document_responses", "user_id"), ("shared_material", "ai_training_contributions", "user_id"),
    ("study_views", "generated_artifacts", "user_id"), ("quizzes", "assessments", "created_by"), ("quiz_attempts", "quiz_attempts", "user_id"), ("lab_runs", "lab_runs", "user_id"),
    ("ai_questions_by_day", "ai_usage_people", "user_id"),
    ("career_attempts", "career_simulation_attempts", "user_id"), ("career_badges", "career_credentials", "user_id"),
    ("communities", "community_memberships", "user_id"), ("posts", "discussions", "user_id"), ("comments", "community_post_comments", "user_id"),
    ("chat_messages", "community_chat_messages", "sender_id"), ("direct_messages_sent", "community_direct_messages", "sender_id"), ("community_files", "community_files", "uploader_id"),
    ("live_sessions_hosted", "live_sessions", "educator_id"), ("live_session_notes", "session_notes", "user_id"), ("live_session_transcripts", "session_transcripts", "user_id"),
    ("reposts", "community_post_reposts", "user_id"), ("liked_posts", "community_post_reactions", "user_id"), ("people_followed", "community_follows", "follower_id"), ("signing_devices", "community_devices", "user_id"),
    ("live_sessions_joined", "session_participants", "user_id"), ("live_session_attendance", "attendance_records", "user_id"), ("live_session_transcript_consents", "session_transcript_consents", "user_id"),
    ("notes_on_tutor_answers", "ai_tutor_plan_feedback", "user_id"), ("blocked_people", "user_blocks", "blocker_id"), ("reports_made", "moderation_reports", "reporter_id"), ("notifications", "notifications", "user_id"), ("feedback", "product_feedback", "user_id"),
)
_PRIVATE_COLUMNS = {"storage_key", "resolved_by", "reviewer_id", "owner_id", "snapshot"}
# Records others rely on stay, without the link to this person.
_UNLINK = (("audit_logs", "actor_id"), ("moderation_reports", "reporter_id"), ("moderation_reports", "owner_id"), ("moderation_reports", "resolved_by"),
           ("ai_training_contributions", "reviewer_id"), ("ai_training_examples", "reviewer_id"))
_DELETE = (("attendance_records", "user_id"), ("certificates", "user_id"), ("career_profiles", "user_id"), ("projects", "user_id"), ("messages", "sender_id"),
           ("ai_answer_quality_events", "reporter_id"), ("consent_records", "granted_by"), ("content_moderation", "target_id"), ("discussions", "user_id"), ("live_sessions", "educator_id"))


def _check_new_password(password: str) -> None:
    if not 10 <= len(password) <= 256:
        raise ServiceError("weak_password", "Use a password between 10 and 256 characters.")


def _confirm_password(connection, user: Dict[str, Any], password: str) -> None:
    row = connection.execute("SELECT password_hash FROM users WHERE id=?", (user["id"],)).fetchone()
    if not password_matches(password[:256], row["password_hash"]):
        raise ServiceError("wrong_password", "Your current password is not correct.", 403)


def _set_password(connection, user_id: str, password: str, keep_session: str = "") -> None:
    connection.execute("UPDATE users SET password_hash=? WHERE id=?", (password_hash(password), user_id))
    connection.execute("UPDATE sessions SET revoked_at=CURRENT_TIMESTAMP WHERE user_id=? AND id<>? AND revoked_at IS NULL", (user_id, keep_session))
    connection.execute("DELETE FROM password_resets WHERE user_id=?", (user_id,))
    connection.execute("INSERT INTO audit_logs(id,actor_id,action,resource_type,resource_id) VALUES(?,?,'account.password_changed','user',?)", (str(uuid.uuid4()), user_id, user_id))


def change_password(user: Dict[str, Any], current: str, new: str) -> Dict[str, Any]:
    _check_new_password(new)
    with db() as connection:
        _confirm_password(connection, user, current)
        _set_password(connection, user["id"], new, keep_session=user["session_id"])
    return {"changed": True, "other_sessions_ended": True}


def require_mail() -> None:
    if not mail.available():
        raise ServiceError("email_unavailable", "Password reset by email is not set up on this server.", 503)


def send_reset(email: str) -> None:
    """Runs after the response, so neither its content nor its timing shows which emails have accounts."""
    email = email.strip().lower()
    token = secrets.token_urlsafe(32)
    with db() as connection:
        connection.execute("DELETE FROM password_resets WHERE expires_at<=?", (int(time.time()),))
        user = connection.execute("SELECT id FROM users WHERE email=? AND is_active=1", (email,)).fetchone()
        if not user:
            return
        connection.execute("DELETE FROM password_resets WHERE user_id=?", (user["id"],))
        connection.execute("INSERT INTO password_resets(token_hash,user_id,expires_at) VALUES(?,?,?)", (_digest(token), user["id"], int(time.time()) + RESET_SECONDS))
    # The part after # is never sent to a server, so the token stays out of access logs.
    mail.send(email, "Reset your LearnMate password", "Open this link within 30 minutes to choose a new password:\n\n%s/workspace/reset-password#reset=%s\n\nIf you did not ask for this, you can ignore this email." % (settings.public_url.rstrip("/"), token))


def reset_password(token: str, password: str) -> Dict[str, Any]:
    _check_new_password(password)
    with db(immediate=True) as connection:
        row = connection.execute("SELECT user_id FROM password_resets WHERE token_hash=? AND expires_at>?", (_digest(token), int(time.time()))).fetchone()
        if not row:
            raise ServiceError("invalid_reset_link", "This reset link has expired or was already used. Ask for a new one.")
        _set_password(connection, row["user_id"], password)
    return {"changed": True}


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def export(user: Dict[str, Any]) -> Dict[str, Any]:
    with db() as connection:
        account = connection.execute("SELECT id,email,display_name,role,age_bracket,age_confirmed,preferred_language,created_at FROM users WHERE id=?", (user["id"],)).fetchone()
        result: Dict[str, Any] = {"account": dict(account)}
        for section, table, column in OWNED:
            rows = connection.execute("SELECT * FROM %s WHERE %s=? ORDER BY rowid" % (table, column), (user["id"],))
            result[section] = [{key: row[key] for key in row.keys() if key not in _PRIVATE_COLUMNS} for row in rows]
        messages = connection.execute("SELECT m.conversation_id,m.role,m.content,m.created_at FROM ai_messages m JOIN ai_conversations c ON c.id=m.conversation_id WHERE c.user_id=? ORDER BY m.conversation_id,m.seq", (user["id"],))
        result["tutor_messages"] = [dict(row) for row in messages]
        responses = connection.execute("SELECT r.*,a.assessment_id FROM quiz_responses r JOIN quiz_attempts a ON a.id=r.attempt_id WHERE a.user_id=? ORDER BY r.rowid", (user["id"],))
        result["quiz_responses"] = [dict(row) for row in responses]
        result["tutor_answer_problems"] = [dict(row) for row in connection.execute("SELECT * FROM ai_answer_quality_events WHERE reporter_id=? ORDER BY rowid", (user["id"],))]
    return result


def delete(user: Dict[str, Any], password: str) -> Dict[str, Any]:
    with db() as connection:
        _confirm_password(connection, user, password)
        if user["role"] == "ADMIN" and connection.execute("SELECT COUNT(*) FROM users WHERE role='ADMIN' AND is_active=1").fetchone()[0] < 2:
            raise ServiceError("last_admin", "Make someone else an admin before deleting this account.", 409)
        contributions = [row["id"] for row in connection.execute("SELECT id FROM ai_training_contributions WHERE user_id=?", (user["id"],))]
    for contribution in contributions:
        training.revoke(user, contribution)
    with db(immediate=True) as connection:
        files = [(storage.DOCUMENTS, row[0]) for row in connection.execute("SELECT storage_key FROM learning_documents WHERE user_id=?", (user["id"],))]
        files += [(storage.COMMUNITY, row[0]) for row in connection.execute("SELECT storage_key FROM community_files WHERE uploader_id=?", (user["id"],))]
        for table in ("discussions", "community_chat_messages"):
            for row in connection.execute("SELECT id,mentions FROM %s WHERE instr(mentions,?)" % table, (user["id"],)).fetchall():
                others = [item for item in json.loads(row["mentions"]) if item.get("user_id") != user["id"]]
                connection.execute("UPDATE %s SET mentions=? WHERE id=?" % table, (json.dumps(others), row["id"]))
        for table, column in _UNLINK:
            connection.execute("UPDATE {0} SET {1}=NULL WHERE {1}=?".format(table, column), (user["id"],))
        connection.execute("UPDATE audit_logs SET resource_id=NULL WHERE resource_id=?", (user["id"],))
        connection.execute("UPDATE moderation_reports SET target_id='deleted-'||id WHERE target_type='profile' AND target_id=?", (user["id"],))
        connection.execute("DELETE FROM notifications WHERE link LIKE '%/messages/'||?", (user["id"],))
        # Other people's attendance is tied to the rooms this person hosted.
        connection.execute("DELETE FROM attendance_records WHERE session_id IN (SELECT id FROM live_sessions WHERE educator_id=?)", (user["id"],))
        for table, column in _DELETE:
            connection.execute("DELETE FROM %s WHERE %s=?" % (table, column), (user["id"],))
        connection.execute("DELETE FROM users WHERE id=?", (user["id"],))
        for folder, key in files:
            storage.forget(connection, folder, key)
        connection.execute("INSERT INTO audit_logs(id,action,resource_type) VALUES(?,'account.deleted','user')", (str(uuid.uuid4()),))
    for folder, key in files:
        storage.discard(folder, key)
    return {"deleted": True}
