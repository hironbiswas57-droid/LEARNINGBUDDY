"""Live study rooms: joining, signalling, notes, and transcripts."""

from datetime import datetime, timedelta, timezone
import base64
import hashlib
import hmac
import json
import time
import uuid
from typing import Any, Dict, List, Optional

from ..config import settings
from ..db import db
from . import policy
from .paging import FIRST, Listing, Page, fetch
from .validation import integer


# Browsers slow timers in background tabs to about once a minute, so allow two missed polls.
ROOM_TIMEOUT = "-150 seconds"
# Someone who was let in but has not come yet. They can still come in later if there is space.
ROOM_WAIT = "-10 minutes"
ROOM_IDLE = "-15 minutes"
ROOM_NO_SHOW = "-24 hours"
PAST_SECONDS = 3600
FUTURE_DAYS = 366
MAX_PLANNED = 20


def _sweep_rooms(connection) -> None:
    """Release places held by people who disconnected, and finish rooms nobody is using."""
    connection.execute("""UPDATE session_participants SET status='left',timed_out=1,updated_at=CURRENT_TIMESTAMP
        WHERE status='joined' AND COALESCE(last_seen_at,updated_at)<datetime('now',?)
        AND session_id IN (SELECT id FROM live_sessions WHERE status='live')""", (ROOM_TIMEOUT,))
    connection.execute("""UPDATE session_participants SET status='left',timed_out=1,updated_at=CURRENT_TIMESTAMP
        WHERE status='accepted' AND updated_at<datetime('now',?)
        AND session_id IN (SELECT id FROM live_sessions WHERE status='live' AND datetime(starts_at)<datetime('now',?))""", (ROOM_WAIT, ROOM_WAIT))
    connection.execute("""UPDATE live_sessions SET status='completed',ends_at=COALESCE(ends_at,CURRENT_TIMESTAMP)
        WHERE status='live' AND MAX(datetime(starts_at),COALESCE(last_active_at,'')) <datetime('now',?)
        AND NOT EXISTS(SELECT 1 FROM session_participants p WHERE p.session_id=live_sessions.id AND p.status='joined')""", (ROOM_IDLE,))
    connection.execute("UPDATE live_sessions SET status='completed' WHERE status='scheduled' AND datetime(starts_at)<datetime('now',?)", (ROOM_NO_SHOW,))


def _open_room(connection, user: Dict[str, Any], session_id: str):
    """Find an open room this person may take part in."""
    policy.require_social(user)
    visible, values = policy.visible_author(user)
    row = connection.execute("SELECT l.id,l.capacity,l.status,l.hosting_mode,l.educator_id FROM live_sessions l JOIN users u ON u.id=l.educator_id WHERE l.id=? AND l.status IN ('scheduled','live') AND" + visible + "AND" + policy.not_hidden("room", "l.id"), (session_id, *values)).fetchone()
    if not row:
        raise LookupError("This study room is not available.")
    return row


def _require_place(connection, session, user_id: str) -> None:
    taken = connection.execute("SELECT COUNT(*) FROM session_participants WHERE session_id=? AND status IN ('joined','accepted') AND user_id<>?", (session["id"], user_id)).fetchone()[0]
    if taken >= session["capacity"]:
        raise ValueError("This study room is full.")


def _require_no_blocks(connection, user: Dict[str, Any], session_id: str) -> None:
    """Keep someone out of a room with a person they blocked, or who blocked them, unless they were already part of it."""
    if connection.execute("SELECT 1 FROM attendance_records WHERE session_id=? AND user_id=?", (session_id, user["id"])).fetchone():
        return
    people = connection.execute("SELECT user_id FROM session_participants WHERE session_id=? AND status IN ('joined','accepted')", (session_id,)).fetchall()
    if any(not policy.can_interact(connection, user, row["user_id"]) for row in people):
        raise PermissionError("This study room is not available to you.")


def live_sessions(user: Optional[Dict[str, Any]] = None, page: Page = FIRST) -> Listing:
    with db() as connection:
        _sweep_rooms(connection)
        known = bool(user and policy.can_browse(user))
        viewer = user if known else {"id": "", "age_bracket": "adult"}
        visible, values = policy.visible_author(viewer)
        # Guests can see what is on, but not who is hosting it.
        return fetch(connection, "SELECT l.id,l.title,l.description,l.provider,l.starts_at,l.ends_at,l.capacity,l.status,l.hosting_mode,l.educator_id AS host_id,u.display_name AS host,(SELECT COUNT(*) FROM session_participants p WHERE p.session_id=l.id AND p.status IN ('joined','accepted')) AS attendee_count,(SELECT CASE WHEN p.status='left' AND p.timed_out=1 THEN 'accepted' ELSE p.status END FROM session_participants p WHERE p.session_id=l.id AND p.user_id=?) AS my_status,CASE WHEN l.educator_id=? THEN 1 ELSE 0 END AS is_host FROM live_sessions l JOIN users u ON u.id=l.educator_id WHERE l.status IN ('scheduled','live') AND" + visible + "AND" + policy.not_hidden("room", "l.id"), (viewer["id"], viewer["id"], *values), ("l.starts_at", "l.id"), page, descending=False,
                     build=lambda row: row if known else {**row, "host": "a LearnMate learner", "host_id": None})


def past_sessions(user: Dict[str, Any], page: Page = FIRST) -> Listing:
    """Finished rooms this person was in."""
    visible, values = policy.visible_author(user)
    with db() as connection:
        _sweep_rooms(connection)
        return fetch(connection, "SELECT l.id,l.title,l.starts_at,CASE WHEN l.educator_id=a.user_id THEN 1 ELSE 0 END AS is_host,EXISTS(SELECT 1 FROM session_notes n WHERE n.session_id=l.id AND n.user_id=a.user_id AND n.notes<>'') AS has_notes,(SELECT COUNT(*) FROM session_transcripts t WHERE t.session_id=l.id AND a.joined_at<=t.created_at) AS transcript_count FROM attendance_records a JOIN live_sessions l ON l.id=a.session_id JOIN users u ON u.id=l.educator_id WHERE a.user_id=? AND l.status='completed' AND (u.id=a.user_id OR" + visible + ") AND" + policy.not_hidden("room", "l.id"), (user["id"], *values), ("l.starts_at", "l.id"), page)


def session_record(user: Dict[str, Any], session_id: str) -> Dict[str, Any]:
    """What someone keeps from a room they were in: their own notes and the transcripts saved while they were part of it."""
    visible, values = policy.visible_author(user)
    with db() as connection:
        room = connection.execute("SELECT l.id,l.title,l.starts_at,l.status FROM attendance_records a JOIN live_sessions l ON l.id=a.session_id JOIN users u ON u.id=l.educator_id WHERE a.user_id=? AND l.id=? AND (u.id=a.user_id OR" + visible + ") AND" + policy.not_hidden("room", "l.id"), (user["id"], session_id, *values)).fetchone()
        if not room:
            raise LookupError("This study room is not available.")
        notes = connection.execute("SELECT notes FROM session_notes WHERE session_id=? AND user_id=?", (session_id, user["id"])).fetchone()
        return {**dict(room), "notes": notes["notes"] if notes else "", "transcripts": _transcripts(connection, user, session_id)}


def _transcripts(connection, user: Dict[str, Any], session_id: str) -> List[Dict[str, Any]]:
    rows = connection.execute("SELECT t.id,t.user_id,t.transcript,t.created_at FROM session_transcripts t JOIN attendance_records a ON a.session_id=t.session_id AND a.user_id=? WHERE t.session_id=? AND a.joined_at<=t.created_at ORDER BY t.created_at DESC,t.rowid DESC LIMIT 20", (user["id"], session_id)).fetchall()
    return [dict(row) for row in rows]


def create_live_session(user: Dict[str, Any], data: Dict[str, Any]) -> Dict[str, Any]:
    title = str(data.get("title", "")).strip()
    description = str(data.get("description", "")).strip()[:1000]
    if not title or len(title) > 160:
        raise ValueError("Session title is required and must be under 160 characters.")
    try:
        start = datetime.fromisoformat(str(data.get("starts_at", "")).strip().replace("Z", "+00:00"))
        starts_at = (start if start.tzinfo else start.replace(tzinfo=timezone.utc)).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    except (ValueError, OverflowError) as exc:
        raise ValueError("starts_at must be an ISO 8601 date and time.") from exc
    capacity = integer(data.get("capacity", 6), "Capacity", 2, 6, clamp=True)
    hosting_mode = str(data.get("hosting_mode", "single_host"))
    if hosting_mode not in ("single_host", "multi_host"):
        raise ValueError("hosting_mode must be single_host or multi_host.")
    policy.require_social(user)
    policy.check_text(user, title, description)
    now = datetime.now(timezone.utc)
    if not now - timedelta(seconds=PAST_SECONDS) <= datetime.strptime(starts_at, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc) <= now + timedelta(days=FUTURE_DAYS):
        raise ValueError("Choose a time from now up to a year ahead.")
    session_id = str(uuid.uuid4())
    with db(immediate=True) as connection:
        _sweep_rooms(connection)
        if connection.execute("SELECT COUNT(*) FROM live_sessions WHERE educator_id=? AND status IN ('scheduled','live')", (user["id"],)).fetchone()[0] >= MAX_PLANNED:
            raise ValueError("You can have up to %d open rooms. End one you no longer need first." % MAX_PLANNED)
        connection.execute("INSERT INTO live_sessions(id,educator_id,provider,provider_meeting_id,starts_at,title,description,capacity,status,hosting_mode) VALUES(?,?,'webrtc',NULL,?,?,?,?, 'scheduled',?)", (session_id, user["id"], starts_at, title, description, capacity, hosting_mode))
        connection.execute("INSERT INTO session_participants(session_id,user_id,status) VALUES(?,?,'joined')", (session_id, user["id"]))
        return {"id": session_id, "title": title, "description": description, "starts_at": starts_at, "capacity": capacity, "status": "scheduled", "hosting_mode": hosting_mode, "host": user["display_name"], "host_id": user["id"], "my_status": "joined", "is_host": True}


def join_live_session(user: Dict[str, Any], session_id: str) -> Dict[str, Any]:
    with db(immediate=True) as connection:
        _sweep_rooms(connection)
        session = _open_room(connection, user, session_id)
        if session["educator_id"] == user["id"]:
            return {"requested": False, "host": True, "status": "accepted", "session_id": session_id}
        _require_no_blocks(connection, user, session_id)
        current = connection.execute("SELECT status,timed_out FROM session_participants WHERE session_id=? AND user_id=?", (session_id, user["id"])).fetchone()
        if current and current["status"] == "left" and current["timed_out"]:
            return {"requested": False, "status": "accepted", "session_id": session_id}
        if current and current["status"] in ("requested", "accepted", "joined"):
            return {"requested": current["status"] == "requested", "status": current["status"], "session_id": session_id}
        _require_place(connection, session, user["id"])
        connection.execute("INSERT INTO session_participants(session_id,user_id,status) VALUES(?,?,'requested') ON CONFLICT(session_id,user_id) DO UPDATE SET status='requested',timed_out=0,requested_at=CURRENT_TIMESTAMP,updated_at=CURRENT_TIMESTAMP", (session_id, user["id"]))
        return {"requested": True, "status": "requested", "session_id": session_id}


def session_decide(user: Dict[str, Any], session_id: str, participant_id: str, decision: str) -> Dict[str, Any]:
    if decision not in ("accept", "decline"):
        raise ValueError("decision must be accept or decline.")
    with db(immediate=True) as connection:
        _sweep_rooms(connection)
        session = _open_room(connection, user, session_id)
        if session["educator_id"] != user["id"]:
            raise PermissionError("Only the host can accept or decline join requests.")
        target = connection.execute("SELECT status FROM session_participants WHERE session_id=? AND user_id=?", (session_id, participant_id)).fetchone()
        if not target or target["status"] != "requested":
            raise LookupError("There is no pending request for this learner.")
        if decision == "accept":
            if not policy.can_interact(connection, user, participant_id):
                raise PermissionError("This learner cannot join your study room.")
            _require_place(connection, session, participant_id)
        state = "accepted" if decision == "accept" else "declined"
        connection.execute("UPDATE session_participants SET status=?,updated_at=CURRENT_TIMESTAMP WHERE session_id=? AND user_id=?", (state, session_id, participant_id))
        return {"session_id": session_id, "user_id": participant_id, "status": state}


def session_join_accepted(user: Dict[str, Any], session_id: str) -> Dict[str, Any]:
    with db(immediate=True) as connection:
        _sweep_rooms(connection)
        session = _open_room(connection, user, session_id)
        participant = connection.execute("SELECT status,timed_out FROM session_participants WHERE session_id=? AND user_id=?", (session_id, user["id"])).fetchone()
        returning = participant and participant["status"] == "left" and participant["timed_out"]
        if session["educator_id"] != user["id"] and not returning and (not participant or participant["status"] not in ("accepted", "joined")):
            raise PermissionError("Wait for the host to accept your join request.")
        _require_no_blocks(connection, user, session_id)
        _require_place(connection, session, user["id"])
        connection.execute("INSERT INTO session_participants(session_id,user_id,status,last_seen_at) VALUES(?,?,'joined',CURRENT_TIMESTAMP) ON CONFLICT(session_id,user_id) DO UPDATE SET status='joined',timed_out=0,last_seen_at=CURRENT_TIMESTAMP,updated_at=CURRENT_TIMESTAMP", (session_id, user["id"]))
        connection.execute("INSERT INTO attendance_records(session_id,user_id,joined_at,left_at) VALUES(?,?,CURRENT_TIMESTAMP,NULL) ON CONFLICT(session_id,user_id) DO UPDATE SET left_at=NULL", (session_id, user["id"]))
        connection.execute("UPDATE live_sessions SET status='live',last_active_at=CURRENT_TIMESTAMP WHERE id=?", (session_id,))
        cursor = connection.execute("SELECT COALESCE(MAX(id),0) FROM session_signals WHERE session_id=?", (session_id,)).fetchone()[0]
        return {"joined": True, "session_id": session_id, "cursor": cursor}


def session_leave(user: Dict[str, Any], session_id: str) -> Dict[str, Any]:
    with db() as connection:
        row = connection.execute("UPDATE session_participants SET status='left',timed_out=0,updated_at=CURRENT_TIMESTAMP WHERE session_id=? AND user_id=? AND status='joined'", (session_id, user["id"]))
        if not row.rowcount:
            raise LookupError("You are not in this study room.")
        connection.execute("UPDATE attendance_records SET left_at=CURRENT_TIMESTAMP WHERE session_id=? AND user_id=?", (session_id, user["id"]))
        return {"left": True, "session_id": session_id}


def end_live_session(user: Dict[str, Any], session_id: str) -> Dict[str, Any]:
    with db() as connection:
        if not connection.execute("UPDATE live_sessions SET status='completed',ends_at=CURRENT_TIMESTAMP WHERE id=? AND educator_id=? AND status IN ('scheduled','live')", (session_id, user["id"])).rowcount:
            raise LookupError("You are not hosting an open study room with this link.")
        connection.execute("UPDATE session_participants SET status='left',timed_out=0,updated_at=CURRENT_TIMESTAMP WHERE session_id=? AND status IN ('joined','accepted','requested')", (session_id,))
        connection.execute("UPDATE attendance_records SET left_at=CURRENT_TIMESTAMP WHERE session_id=? AND left_at IS NULL", (session_id,))
        return {"ended": True, "session_id": session_id}


def ice_config(user: Dict[str, Any]) -> Dict[str, Any]:
    """Connection servers for a video call, with a one-hour TURN credential when TURN is set up."""
    servers: List[Dict[str, Any]] = [{"urls": ["stun:stun.l.google.com:19302"]}]
    if settings.webrtc_turn_url and settings.webrtc_turn_shared_secret:
        username = "%d:%s" % (int(time.time()) + 3600, user["id"])
        credential = base64.b64encode(hmac.new(settings.webrtc_turn_shared_secret.encode("utf-8"), username.encode("utf-8"), hashlib.sha1).digest()).decode("ascii")
        servers.append({"urls": [settings.webrtc_turn_url], "username": username, "credential": credential})
    return {"ice_servers": servers, "turn_configured": len(servers) > 1}


def require_in_room(connection, user: Dict[str, Any], session_id: str):
    session = _open_room(connection, user, session_id)
    if not connection.execute("SELECT 1 FROM session_participants WHERE session_id=? AND user_id=? AND status='joined'", (session_id, user["id"])).fetchone():
        raise PermissionError("Join this room before connecting.")
    return session


def _consent(connection, session_id: str) -> Dict[str, bool]:
    """Consent of everyone who has been in the room, including people who already left."""
    rows = connection.execute("SELECT a.user_id,COALESCE(c.granted,0) AS granted FROM attendance_records a LEFT JOIN session_transcript_consents c ON c.session_id=a.session_id AND c.user_id=a.user_id WHERE a.session_id=?", (session_id,)).fetchall()
    return {row["user_id"]: bool(row["granted"]) for row in rows}


def session_room_state(user: Dict[str, Any], session_id: str, after_id: int = 0) -> Dict[str, Any]:
    with db() as connection:
        session = require_in_room(connection, user, session_id)
        connection.execute("UPDATE session_participants SET last_seen_at=CURRENT_TIMESTAMP WHERE session_id=? AND user_id=?", (session_id, user["id"]))
        connection.execute("UPDATE live_sessions SET last_active_at=CURRENT_TIMESTAMP WHERE id=?", (session_id,))
        _sweep_rooms(connection)
        consent = _consent(connection, session_id)
        visible, values = policy.visible_author(user)
        people = connection.execute("SELECT p.user_id AS id,u.display_name,p.status,p.updated_at FROM session_participants p JOIN users u ON u.id=p.user_id WHERE p.session_id=? AND p.status IN ('joined','requested') AND (u.id=? OR" + visible + ") ORDER BY p.requested_at,p.rowid", (session_id, user["id"], *values)).fetchall()
        signals = connection.execute("SELECT id,sender_id,signal_type,payload FROM session_signals WHERE session_id=? AND recipient_id=? AND id>? ORDER BY id LIMIT 80", (session_id, user["id"], max(0, after_id))).fetchall()
        cursor = max([after_id] + [row["id"] for row in signals])
        notes = connection.execute("SELECT notes,updated_at FROM session_notes WHERE session_id=? AND user_id=?", (session_id, user["id"])).fetchone()
        return {"session_id": session_id, "hosting_mode": session["hosting_mode"], "host_id": session["educator_id"], "participants": [{**dict(row), "transcript_consent": consent.get(row["id"], False)} for row in people], "transcript_allowed": bool(consent) and all(consent.values()), "signals": [{**dict(row), "payload": json.loads(row["payload"])} for row in signals], "cursor": cursor, "notes": notes["notes"] if notes else "", "transcripts": _transcripts(connection, user, session_id)}


def session_signal(user: Dict[str, Any], session_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
    peer_id, kind, payload = str(data.get("recipient_id", "")), str(data.get("signal_type", "")), data.get("payload")
    if kind not in ("offer", "answer", "ice") or not isinstance(payload, dict):
        raise ValueError("A valid WebRTC offer, answer, or ICE candidate is required.")
    encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    if len(encoded) > 24000:
        raise ValueError("Signaling message is too large.")
    with db() as connection:
        require_in_room(connection, user, session_id)
        peer = connection.execute("SELECT status FROM session_participants WHERE session_id=? AND user_id=?", (session_id, peer_id)).fetchone()
        if peer_id == user["id"] or not peer or peer["status"] != "joined" or not policy.can_interact(connection, user, peer_id):
            raise PermissionError("Both learners must be in the room before signaling.")
        connection.execute("DELETE FROM session_signals WHERE created_at<datetime('now','-10 minutes')")
        connection.execute("INSERT INTO session_signals(session_id,sender_id,recipient_id,signal_type,payload) VALUES(?,?,?,?,?)", (session_id, user["id"], peer_id, kind, encoded))
    return {"sent": True}


def session_consent(user: Dict[str, Any], session_id: str, granted: bool) -> Dict[str, Any]:
    with db() as connection:
        require_in_room(connection, user, session_id)
        connection.execute("INSERT INTO session_transcript_consents(session_id,user_id,granted) VALUES(?,?,?) ON CONFLICT(session_id,user_id) DO UPDATE SET granted=excluded.granted,updated_at=CURRENT_TIMESTAMP", (session_id, user["id"], int(granted)))
        consent = _consent(connection, session_id)
        return {"transcript_consent": granted, "transcript_allowed": bool(consent) and all(consent.values())}


def session_notes(user: Dict[str, Any], session_id: str, notes: Optional[str] = None) -> Dict[str, Any]:
    with db() as connection:
        # Notes are private, so the last ones can still be saved after the room has ended.
        if not connection.execute("SELECT 1 FROM attendance_records WHERE session_id=? AND user_id=?", (session_id, user["id"])).fetchone():
            raise LookupError("This study room is not available.")
        if notes is not None:
            notes = notes.strip()
            if len(notes) > 20000:
                raise ValueError("Session notes are limited to 20,000 characters.")
            connection.execute("INSERT INTO session_notes(session_id,user_id,notes) VALUES(?,?,?) ON CONFLICT(session_id,user_id) DO UPDATE SET notes=excluded.notes,updated_at=CURRENT_TIMESTAMP", (session_id, user["id"], notes))
        row = connection.execute("SELECT notes,updated_at FROM session_notes WHERE session_id=? AND user_id=?", (session_id, user["id"])).fetchone()
        return dict(row) if row else {"notes": ""}


def session_transcript(user: Dict[str, Any], session_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
    text = str(data.get("transcript", "")).strip()
    if not text or len(text) > 30000:
        raise ValueError("Add transcript text up to 30,000 characters.")
    policy.check_text(user, text)
    transcript_id = str(uuid.uuid4())
    with db() as connection:
        require_in_room(connection, user, session_id)
        consent = _consent(connection, session_id)
        if not consent or not all(consent.values()):
            raise PermissionError("Everyone who has been in this room needs to agree before a transcript is saved.")
        connection.execute("INSERT INTO session_transcripts(id,session_id,user_id,transcript,consent_confirmed) VALUES(?,?,?,?,1)", (transcript_id, session_id, user["id"], text))
        return {"id": transcript_id, "transcript": text, "created_at": datetime.now(timezone.utc).isoformat()}
