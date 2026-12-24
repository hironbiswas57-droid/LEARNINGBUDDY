from typing import Any

from fastapi import APIRouter, Query

from ...services import studio
from ..core import Body, Flag, Learner, OptionalLearner, Whole, data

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
def sessions(user: OptionalLearner):
    return data(studio.live_sessions(user))


@router.post("")
def create(user: Learner, body: NewSession):
    return data(studio.create_live_session(user, body.sent()), 201)


@router.get("/ice-config")
def ice_config(user: Learner):
    return data(studio.ice_config(user))


@router.post("/{session_id}/join")
def ask_to_join(user: Learner, session_id: str):
    return data(studio.join_live_session(user, session_id), 201)


@router.post("/{session_id}/participants/{participant_id}/decision")
def decide(user: Learner, session_id: str, participant_id: str, body: Decision):
    return data(studio.session_decide(user, session_id, participant_id, body.decision))


@router.post("/{session_id}/enter")
def enter(user: Learner, session_id: str):
    return data(studio.session_join_accepted(user, session_id))


@router.post("/{session_id}/leave")
def leave(user: Learner, session_id: str):
    return data(studio.session_leave(user, session_id))


@router.post("/{session_id}/end")
def end(user: Learner, session_id: str):
    return data(studio.end_live_session(user, session_id))


@router.post("/{session_id}/consent")
def consent(user: Learner, session_id: str, body: Consent):
    return data(studio.session_consent(user, session_id, body.granted))


@router.get("/{session_id}/room-state")
def room_state(user: Learner, session_id: str, after: int = Query(0, ge=0, le=2**53)):
    return data(studio.session_room_state(user, session_id, after))


@router.post("/{session_id}/signals")
def signal(user: Learner, session_id: str, body: Signal):
    return data(studio.session_signal(user, session_id, body.sent()), 201)


@router.get("/{session_id}/notes")
def notes(user: Learner, session_id: str):
    return data(studio.session_notes(user, session_id))


@router.put("/{session_id}/notes")
def save_notes(user: Learner, session_id: str, body: Notes):
    return data(studio.session_notes(user, session_id, body.notes))


@router.post("/{session_id}/transcripts")
def transcript(user: Learner, session_id: str, body: Transcript):
    return data(studio.session_transcript(user, session_id, body.sent()), 201)
