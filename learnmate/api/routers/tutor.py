"""Tutor conversations, answer feedback, and the review of contributed study material."""

from fastapi import APIRouter

from ...services import science, stem_guide, training
from ..core import Admin, Body, Flag, Learner, Paging, data, tutor

router = APIRouter(tags=["tutor"])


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
    return data(tutor.reply(user, body.message, body.conversation_id or None, body.subject, use_my_documents=body.use_my_documents), 201)


@router.post("/ai/tutor/messages/{message_id}/subject-feedback")
def subject_feedback(user: Learner, message_id: str, body: SubjectFeedback):
    return data(training.record_plan_feedback(user, message_id, body.helpful, body.note))


@router.post("/ai/tutor/messages/{message_id}/quality-feedback")
def quality_feedback(user: Learner, message_id: str, body: QualityFeedback):
    return data(stem_guide.record_feedback(user, message_id, body.issue))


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
