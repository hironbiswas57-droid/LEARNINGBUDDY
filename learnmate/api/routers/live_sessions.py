from typing import Any

from fastapi import APIRouter, Query

from ...services import events, live_sessions
from ..core import Body, Flag, Learner, OptionalLearner, Paging, Whole, data

router = APIRouter(prefix="/live-sessions", tags=["live sessions"])


class NewSession(Body):
    title: str = ""
    description: str = ""
    starts_at: str = ""
    capacity: Whole = 6
    hosting_mode: str = "single_host"


class Decision(Body):
    decision: str = ""


class Consent(Body):
    granted: Flag


class Signal(Body):
    recipient_id: str = ""
    signal_type: str = ""
    payload: dict[str, Any]


class Notes(Body):
    notes: str = ""


class Transcript(Body):
    transcript: str = ""


@router.get("")
def sessions(user: OptionalLearner, page: Paging):
    return data(live_sessions.live_sessions(user, page))


@router.post("")
def create(user: Learner, body: NewSession):
    result = live_sessions.create_live_session(user, body.sent())
    events.publish("sessions")
    return data(result, 201)


@router.get("/past")
def past(user: Learner, page: Paging):
    return data(live_sessions.past_sessions(user, page))


@router.get("/{session_id}/record")
def record(user: Learner, session_id: str):
    return data(live_sessions.session_record(user, session_id))


@router.get("/ice-config")
def ice_config(user: Learner):
    return data(live_sessions.ice_config(user))


@router.post("/{session_id}/join")
def ask_to_join(user: Learner, session_id: str):
    result = live_sessions.join_live_session(user, session_id)
    events.publish("session:" + session_id, "sessions")
    return data(result, 201)


@router.post("/{session_id}/participants/{participant_id}/decision")
def decide(user: Learner, session_id: str, participant_id: str, body: Decision):
    result = live_sessions.session_decide(user, session_id, participant_id, body.decision)
    events.publish("session:" + session_id, "sessions")
    return data(result)


@router.post("/{session_id}/enter")
def enter(user: Learner, session_id: str):
    result = live_sessions.session_join_accepted(user, session_id)
    events.publish("session:" + session_id, "sessions")
    return data(result)


@router.post("/{session_id}/leave")
def leave(user: Learner, session_id: str):
    result = live_sessions.session_leave(user, session_id)
    events.publish("session:" + session_id, "sessions")
    return data(result)


@router.post("/{session_id}/end")
def end(user: Learner, session_id: str):
    result = live_sessions.end_live_session(user, session_id)
    events.publish("session:" + session_id, "sessions")
    return data(result)


@router.post("/{session_id}/consent")
def consent(user: Learner, session_id: str, body: Consent):
    result = live_sessions.session_consent(user, session_id, body.granted)
    events.publish("session:" + session_id)
    return data(result)


@router.get("/{session_id}/room-state")
def room_state(user: Learner, session_id: str, after: int = Query(0, ge=0, le=2**53)):
    return data(live_sessions.session_room_state(user, session_id, after))


@router.post("/{session_id}/signals")
def signal(user: Learner, session_id: str, body: Signal):
    result = live_sessions.session_signal(user, session_id, body.sent())
    events.publish("session:" + session_id)
    return data(result, 201)


@router.get("/{session_id}/notes")
def notes(user: Learner, session_id: str):
    return data(live_sessions.session_notes(user, session_id))


@router.put("/{session_id}/notes")
def save_notes(user: Learner, session_id: str, body: Notes):
    return data(live_sessions.session_notes(user, session_id, body.notes))


@router.post("/{session_id}/transcripts")
def transcript(user: Learner, session_id: str, body: Transcript):
    result = live_sessions.session_transcript(user, session_id, body.sent())
    events.publish("session:" + session_id)
    return data(result, 201)
