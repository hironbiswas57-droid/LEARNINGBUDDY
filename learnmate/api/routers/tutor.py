"""Tutor conversations, answer feedback, and the review of contributed study material."""

import json
import logging
from typing import Any, Dict, Iterator, Tuple

from fastapi import APIRouter
from starlette.responses import StreamingResponse

from ...services import ai_usage, science, stem_guide, training
from ...services.errors import ServiceError
from ..core import Admin, Body, Flag, Learner, Paging, data, limit, tutor

router = APIRouter(tags=["tutor"])
log = logging.getLogger(__name__)


class Question(Body):
    message: str = ""
    conversation_id: str | None = None
    subject: str = ""
    use_my_documents: Flag = False


class SubjectFeedback(Body):
    helpful: Flag
    note: str = ""


class QualityFeedback(Body):
    issue: str = ""


class Review(Body):
    decision: str = ""
    note: str = ""


@router.post("/ai/tutor/messages")
def ask(user: Learner, body: Question):
    limit("tutor:" + user["id"], 12)
    return data(tutor.reply(user, body.message, body.conversation_id or None, body.subject, use_my_documents=body.use_my_documents), 201)


def _as_events(first: Tuple[str, Dict[str, Any]], rest: Iterator[Tuple[str, Dict[str, Any]]]) -> Iterator[str]:
    kind, value = first
    try:
        while True:
            yield "event: %s\ndata: %s\n\n" % (kind, json.dumps(value))
            kind, value = next(rest)
    except StopIteration:
        return
    except ServiceError as exc:
        yield "event: error\ndata: %s\n\n" % json.dumps({"code": exc.code, "message": exc.message})
    except Exception as exc:
        log.error("A tutor stream failed (%s).", type(exc).__name__)
        yield "event: error\ndata: %s\n\n" % json.dumps({"code": "internal_error", "message": "Something went wrong. Please try again."})
    finally:
        rest.close()


@router.post("/ai/tutor/messages/stream")
def ask_and_follow(user: Learner, body: Question):
    """The same as asking, but sends `start`, `text`, `checking`, and `done` events while the answer is prepared."""
    limit("tutor:" + user["id"], 12)
    events = tutor.answer(user, body.message, body.conversation_id or None, body.subject, use_my_documents=body.use_my_documents, stream=True)
    return StreamingResponse(_as_events(next(events), events), media_type="text/event-stream", headers={"Cache-Control": "no-store, no-transform", "X-Accel-Buffering": "no"})


@router.post("/ai/tutor/messages/{message_id}/subject-feedback")
def subject_feedback(user: Learner, message_id: str, body: SubjectFeedback):
    return data(training.record_plan_feedback(user, message_id, body.helpful, body.note))


@router.post("/ai/tutor/messages/{message_id}/quality-feedback")
def quality_feedback(user: Learner, message_id: str, body: QualityFeedback):
    return data(stem_guide.record_feedback(user, message_id, body.issue))


@router.get("/ai/tutor/conversations")
def conversations(user: Learner, page: Paging):
    return data(tutor.conversations(user, page))


@router.get("/ai/tutor/conversations/{conversation_id}/messages")
def conversation_messages(user: Learner, conversation_id: str, page: Paging):
    return data(tutor.messages(user, conversation_id, page))


@router.delete("/ai/tutor/conversations/{conversation_id}")
def forget_conversation(user: Learner, conversation_id: str):
    return data(tutor.forget(user, conversation_id))


@router.get("/ai/tutor/conversations/{conversation_id}/retrievals")
def retrievals(user: Learner, conversation_id: str, page: Paging):
    return data(science.retrieval_history(user, conversation_id, page))


@router.get("/ai/training/contributions")
def contributions(user: Learner, page: Paging):
    return data(training.own_contributions(user, page))


@router.delete("/ai/training/contributions/{contribution_id}")
def revoke_contribution(user: Learner, contribution_id: str):
    return data(training.revoke(user, contribution_id))


@router.get("/admin/ai-training/contributions")
def review_queue(_admin: Admin, page: Paging):
    return data(training.review_queue(page))


@router.get("/admin/ai-training/contributions/{contribution_id}")
def review_detail(_admin: Admin, contribution_id: str):
    return data(training.review_detail(contribution_id))


@router.patch("/admin/ai-training/contributions/{contribution_id}")
def review_contribution(admin: Admin, contribution_id: str, body: Review):
    return data(training.review_contribution(admin, contribution_id, body.decision, body.note))


@router.get("/admin/ai-training/examples")
def example_queue(_admin: Admin, page: Paging):
    return data(training.example_queue(page))


@router.patch("/admin/ai-training/examples/{example_id}")
def review_example(admin: Admin, example_id: str, body: Review):
    return data(training.review_example(admin, example_id, body.decision, body.note))


@router.get("/admin/ai-training/export")
def export_examples(_admin: Admin):
    return data(training.export_approved_examples())


@router.get("/admin/ai-training/subject-feedback")
def subject_feedback_queue(_admin: Admin, page: Paging):
    return data(training.subject_feedback_queue(page))


@router.get("/admin/ai-usage")
def usage(_admin: Admin):
    """Daily totals of calls, failures, tokens, and response times. Nothing about who asked or what."""
    return data(ai_usage.report())
