"""Reports, blocks, moderator actions, and staff roles."""

import uuid
from typing import Any, Dict, List, Tuple

from ..config import settings
from ..db import db
from ..security import password_hash
from . import policy
from .errors import ServiceError
from .paging import FIRST, Listing, Page, fetch


CATEGORIES = ("harassment", "hate", "spam", "personal_information", "sexual_content", "threat", "self_harm", "child_safety", "other")
URGENT = ("sexual_content", "threat", "self_harm", "child_safety")
TARGETS = ("post", "comment", "chat", "direct_message", "profile", "file", "room", "curiosity_message")
ACTIONS = ("hide", "restore", "warn", "suspend", "unsuspend", "dismiss")
ROLES = ("LEARNER", "MODERATOR", "ADMIN")
# Several people reporting the same thing hides it until a moderator looks.
REPORTS_BEFORE_HIDING = 3


def audit(connection, actor_id: str, action: str, resource_type: str, resource_id: str, detail: str = "") -> None:
    connection.execute("INSERT INTO audit_logs(id,actor_id,action,resource_type,resource_id,detail) VALUES(?,?,?,?,?,?)", (str(uuid.uuid4()), actor_id, action, resource_type, resource_id, detail[:500]))


def _find_target(connection, user: Dict[str, Any], target_type: str, target_id: str) -> Tuple[str, str]:
    """Return the owner and a text snapshot, but only for content the reporter can reach."""
    missing = LookupError("That content is not available to report.")
    community = None
    if target_type == "post":
        row = connection.execute("SELECT user_id,title||char(10)||body AS text,community_id FROM discussions WHERE id=?", (target_id,)).fetchone()
        community = row and row["community_id"]
    elif target_type == "comment":
        row = connection.execute("SELECT c.user_id,c.body AS text,d.community_id FROM community_post_comments c JOIN discussions d ON d.id=c.discussion_id WHERE c.id=?", (target_id,)).fetchone()
        community = row and row["community_id"]
    elif target_type == "chat":
        row = connection.execute("SELECT sender_id AS user_id,body AS text,community_id FROM community_chat_messages WHERE id=?", (target_id,)).fetchone()
        community = row and row["community_id"]
    elif target_type == "direct_message":
        row = connection.execute("SELECT sender_id AS user_id,body AS text FROM community_direct_messages WHERE id=? AND recipient_id=?", (target_id, user["id"])).fetchone()
    elif target_type == "file":
        row = connection.execute("""SELECT f.uploader_id AS user_id,f.file_name AS text,f.community_id FROM community_files f WHERE f.id=? AND f.attached_to_id IS NOT NULL
            AND (f.attached_to_type<>'direct_message' OR EXISTS(SELECT 1 FROM community_direct_messages d WHERE d.id=f.attached_to_id AND d.recipient_id=?))""", (target_id, user["id"])).fetchone()
        community = row and row["community_id"]
    elif target_type == "profile":
        row = connection.execute("""SELECT u.id AS user_id,u.display_name||char(10)||COALESCE(p.bio,'') AS text FROM users u LEFT JOIN community_profiles p ON p.user_id=u.id WHERE u.id=?
            AND (EXISTS(SELECT 1 FROM community_memberships a JOIN community_memberships b ON a.community_id=b.community_id WHERE a.user_id=? AND b.user_id=u.id AND a.status='active')
              OR EXISTS(SELECT 1 FROM session_participants a JOIN session_participants b ON a.session_id=b.session_id WHERE a.user_id=? AND b.user_id=u.id))""", (target_id, user["id"], user["id"])).fetchone()
    elif target_type == "room":
        row = connection.execute("SELECT educator_id AS user_id,title||char(10)||COALESCE(description,'') AS text FROM live_sessions WHERE id=?", (target_id,)).fetchone()
    else:
        row = connection.execute("SELECT m.user_id,m.body AS text FROM curiosity_room_messages m JOIN curiosity_rooms r ON r.id=m.room_id WHERE m.id=? AND r.is_active=1 AND r.age_min<=? AND r.age_max>=?", (target_id, policy.age(user), policy.age(user))).fetchone()
    if not row or (community and not policy.is_member(connection, user, community)):
        raise missing
    if row["user_id"] == user["id"]:
        raise ValueError("You cannot report your own content.")
    # A block must not stop someone reporting, so only the age group is checked here.
    if not connection.execute("SELECT 1 FROM users WHERE id=? AND age_bracket=?", (row["user_id"], policy.audience(user))).fetchone():
        raise missing
    return row["user_id"], str(row["text"] or "")[:2000]


def _set_visibility(connection, target_type: str, target_id: str, status: str) -> None:
    if target_type == "curiosity_message":
        connection.execute("UPDATE curiosity_room_messages SET status=? WHERE id=?", (status, target_id))
    elif status == "visible":
        connection.execute("DELETE FROM content_moderation WHERE target_type=? AND target_id=?", (target_type, target_id))
    else:
        connection.execute("INSERT INTO content_moderation(target_type,target_id,status) VALUES(?,?,?) ON CONFLICT(target_type,target_id) DO UPDATE SET status=excluded.status,updated_at=CURRENT_TIMESTAMP", (target_type, target_id, status))


def _visibility(connection, target_type: str, target_id: str) -> str:
    if target_type == "curiosity_message":
        row = connection.execute("SELECT status FROM curiosity_room_messages WHERE id=?", (target_id,)).fetchone()
    else:
        row = connection.execute("SELECT status FROM content_moderation WHERE target_type=? AND target_id=?", (target_type, target_id)).fetchone()
    return row["status"] if row else "visible"


def report(user: Dict[str, Any], data: Dict[str, Any]) -> Dict[str, Any]:
    target_type, target_id = str(data.get("target_type", "")), str(data.get("target_id", ""))
    category, reason = str(data.get("category", "other")), str(data.get("reason", "")).strip()[:500]
    if target_type not in TARGETS or not target_id:
        raise ValueError("Choose something that can be reported.")
    if category not in CATEGORIES:
        raise ValueError("Choose one of the listed report categories.")
    if category == "other" and not reason:
        raise ValueError("Add a short reason for the report.")
    # Suspended people can still report harm done to them, so require_social is not used.
    if not user.get("age_confirmed"):
        raise ServiceError("age_confirmation_required", "Confirm your age group before using community features.", 403)
    with db(immediate=True) as connection:
        owner_id, snapshot = _find_target(connection, user, target_type, target_id)
        inserted = connection.execute(
            "INSERT OR IGNORE INTO moderation_reports(id,reporter_id,target_type,target_id,reason,category,owner_id,snapshot) VALUES(?,?,?,?,?,?,?,?)",
            (str(uuid.uuid4()), user["id"], target_type, target_id, reason, category, owner_id, snapshot)).rowcount
        changed = True
        if not inserted:
            earlier = connection.execute("SELECT id,status,snapshot FROM moderation_reports WHERE reporter_id=? AND target_type=? AND target_id=?", (user["id"], target_type, target_id)).fetchone()
            if earlier["status"] != "open":
                # A moderator has decided once already, so only new content is hidden again before the next decision.
                changed, inserted = earlier["snapshot"] != snapshot, 1
                connection.execute("UPDATE moderation_reports SET status='open',reason=?,category=?,owner_id=?,snapshot=?,created_at=CURRENT_TIMESTAMP,resolved_by=NULL,resolved_at=NULL WHERE id=?", (reason, category, owner_id, snapshot, earlier["id"]))
        if inserted and changed:
            open_reports = connection.execute("SELECT COUNT(*) FROM moderation_reports WHERE target_type=? AND target_id=? AND status='open'", (target_type, target_id)).fetchone()[0]
            if (category in URGENT or open_reports >= REPORTS_BEFORE_HIDING) and _visibility(connection, target_type, target_id) == "visible":
                _set_visibility(connection, target_type, target_id, "pending_review")
        return {"reported": True, "already_reported": not inserted, "status": _visibility(connection, target_type, target_id)}


def blocks(user: Dict[str, Any], page: Page = FIRST) -> Listing:
    with db() as connection:
        return fetch(connection, "SELECT u.id,u.display_name,b.created_at FROM user_blocks b JOIN users u ON u.id=b.blocked_id WHERE b.blocker_id=?", (user["id"],), ("b.created_at", "b.rowid"), page)


def block(user: Dict[str, Any], target_id: str) -> Dict[str, Any]:
    if target_id == user["id"]:
        raise ValueError("You cannot block yourself.")
    with db() as connection:
        if not connection.execute("SELECT 1 FROM users WHERE id=? AND age_bracket=?", (target_id, policy.audience(user))).fetchone():
            raise LookupError("That learner is not available.")
        connection.execute("INSERT OR IGNORE INTO user_blocks(blocker_id,blocked_id) VALUES(?,?)", (user["id"], target_id))
        connection.execute("DELETE FROM community_follows WHERE (follower_id=? AND followed_user_id=?) OR (follower_id=? AND followed_user_id=?)", (user["id"], target_id, target_id, user["id"]))
    return {"blocked": True, "user_id": target_id}


def unblock(user: Dict[str, Any], target_id: str) -> Dict[str, Any]:
    with db() as connection:
        if not connection.execute("DELETE FROM user_blocks WHERE blocker_id=? AND blocked_id=?", (user["id"], target_id)).rowcount:
            raise LookupError("You have not blocked this learner.")
    return {"blocked": False, "user_id": target_id}


def notices(user: Dict[str, Any]) -> List[Dict[str, Any]]:
    with db() as connection:
        return [dict(row) for row in connection.execute("SELECT id,title,body,created_at FROM notifications WHERE user_id=? AND kind='moderation_notice' AND read_at IS NULL ORDER BY created_at,rowid", (user["id"],))]


def read_notice(user: Dict[str, Any], notice_id: str) -> Dict[str, Any]:
    with db() as connection:
        if not connection.execute("UPDATE notifications SET read_at=CURRENT_TIMESTAMP WHERE id=? AND user_id=? AND kind='moderation_notice'", (notice_id, user["id"])).rowcount:
            raise LookupError("Notice not found.")
    return {"read": True}


def queue(status: str = "open", page: Page = FIRST) -> Listing:
    if status not in ("open", "resolved", "dismissed"):
        raise ValueError("Status must be open, resolved, or dismissed.")
    marks = ",".join("?" * len(URGENT))
    with db() as connection:
        return fetch(
            connection, "SELECT r.id,r.target_type,r.target_id,r.category,r.reason,r.status,r.snapshot,r.created_at,r.resolved_at,r.owner_id,o.display_name AS owner_name,o.age_bracket AS owner_age_group,o.social_suspended AS owner_suspended,"
            "(SELECT COUNT(*) FROM moderation_reports x WHERE x.target_type=r.target_type AND x.target_id=r.target_id) AS report_count "
            "FROM moderation_reports r LEFT JOIN users o ON o.id=r.owner_id WHERE r.status=?",
            (*URGENT, status), ("CASE WHEN r.category IN (" + marks + ") THEN 0 ELSE 1 END", "r.created_at", "r.rowid"), page, 100, descending=False,
            build=lambda row: {**row, "urgent": row["category"] in URGENT, "visibility": _visibility(connection, row["target_type"], row["target_id"])})


def act(moderator: Dict[str, Any], report_id: str, action: str, note: str = "") -> Dict[str, Any]:
    note = str(note or "").strip()[:500]
    if action not in ACTIONS:
        raise ValueError("Action must be one of: " + ", ".join(ACTIONS) + ".")
    with db(immediate=True) as connection:
        item = connection.execute("SELECT r.*,o.role AS owner_role FROM moderation_reports r LEFT JOIN users o ON o.id=r.owner_id WHERE r.id=?", (report_id,)).fetchone()
        if not item:
            raise LookupError("Report not found.")
        if item["owner_id"] == moderator["id"]:
            raise PermissionError("Another moderator needs to review reports about you.")
        if item["owner_role"] in ("ADMIN", "MODERATOR") and moderator["role"] != "ADMIN":
            raise PermissionError("Only an admin can act on a moderator or admin.")
        target = (item["target_type"], item["target_id"])
        title = body = ""
        if action == "hide":
            _set_visibility(connection, *target, "hidden")
            title, body = "Something you shared was hidden", "A moderator hid it because it did not follow the community rules."
        elif action == "restore":
            _set_visibility(connection, *target, "visible")
        elif action == "dismiss":
            if _visibility(connection, *target) == "pending_review":
                _set_visibility(connection, *target, "visible")
        elif action == "warn":
            title, body = "A note from the moderators", "Something you shared did not follow the community rules. Please keep this space kind and safe."
        else:
            suspended = action == "suspend"
            connection.execute("UPDATE users SET social_suspended=? WHERE id=?", (int(suspended), item["owner_id"]))
            title = "Community access paused" if suspended else "Community access restored"
            body = "You can still use all of your learning tools." if suspended else "Welcome back. Please keep this space kind and safe."
        if title and item["owner_id"]:
            connection.execute("INSERT INTO notifications(id,user_id,kind,title,body) VALUES(?,?,'moderation_notice',?,?)", (str(uuid.uuid4()), item["owner_id"], title, body))
        status = "dismissed" if action == "dismiss" else "resolved"
        # The decision covers everyone who reported the same content.
        connection.execute("UPDATE moderation_reports SET status=?,resolved_by=?,resolved_at=CURRENT_TIMESTAMP WHERE target_type=? AND target_id=? AND (status='open' OR id=?)", (status, moderator["id"], *target, report_id))
        audit(connection, moderator["id"], "moderation." + action, target[0], target[1], note)
        return {"id": report_id, "action": action, "status": status, "visibility": _visibility(connection, *target)}


def audit_log(page: Page = FIRST) -> Listing:
    with db() as connection:
        return fetch(connection, "SELECT a.id,a.action,a.resource_type,a.resource_id,a.detail,a.created_at,u.display_name AS actor FROM audit_logs a LEFT JOIN users u ON u.id=a.actor_id WHERE a.action LIKE 'moderation.%' OR a.action='role.changed'", (), ("a.created_at", "a.rowid"), page, 100)


def set_role(admin: Dict[str, Any], email: str, role: str) -> Dict[str, Any]:
    if role not in ROLES:
        raise ValueError("Role must be LEARNER, MODERATOR, or ADMIN.")
    with db(immediate=True) as connection:
        row = connection.execute("SELECT id,display_name,role,age_bracket,age_confirmed FROM users WHERE email=?", (str(email).strip().lower(),)).fetchone()
        if not row:
            raise LookupError("No account uses that email address.")
        if row["id"] == admin["id"]:
            raise PermissionError("Another admin needs to change your role.")
        if role != "LEARNER" and not (row["age_bracket"] == "adult" and row["age_confirmed"]):
            raise ValueError("Moderators and admins must have a confirmed adult account.")
        connection.execute("UPDATE users SET role=? WHERE id=?", (role, row["id"]))
        audit(connection, admin["id"], "role.changed", "user", row["id"], row["role"] + " to " + role)
        return {"id": row["id"], "display_name": row["display_name"], "role": role}


def bootstrap_admin() -> None:
    """Create the first admin from deployment secrets. Never promotes an existing account."""
    email, password = settings.bootstrap_admin_email.strip().lower(), settings.bootstrap_admin_password
    if not email and not password:
        return
    if "@" not in email or len(password) < 12:
        raise RuntimeError("Set LEARNMATE_BOOTSTRAP_ADMIN_EMAIL and a LEARNMATE_BOOTSTRAP_ADMIN_PASSWORD of at least 12 characters, or neither.")
    with db(immediate=True) as connection:
        row = connection.execute("SELECT role FROM users WHERE email=?", (email,)).fetchone()
        if row:
            if row["role"] != "ADMIN":
                print("Bootstrap admin skipped: that email already belongs to a non-admin account.")
            return
        user_id = str(uuid.uuid4())
        connection.execute("INSERT INTO users(id,email,password_hash,display_name,role,age_bracket,age_confirmed) VALUES(?,?,?,'LearnMate Admin','ADMIN','adult',1)", (user_id, email, password_hash(password)))
        connection.execute("INSERT INTO learner_profiles(user_id) VALUES(?)", (user_id,))
        audit(connection, user_id, "role.changed", "user", user_id, "created from deployment settings")
