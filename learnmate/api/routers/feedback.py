"""Product feedback from learners."""

from fastapi import APIRouter

from ...services import feedback
from ..core import Admin, Body, Flag, OptionalLearner, Paging, Whole, data

router = APIRouter(tags=["feedback"])


class NewFeedback(Body):
    category: str = "other"
    rating: Whole = 0
    message: str = ""
    share_with_team: Flag = False


class Status(Body):
    status: str = ""


@router.post("/feedback")
def submit(user: OptionalLearner, body: NewFeedback):
    return data(feedback.submit(user, body.sent()), 201)


@router.get("/admin/feedback")
def queue(_admin: Admin, page: Paging):
    return data(feedback.queue(page))


@router.patch("/admin/feedback/{feedback_id}")
def update_status(_admin: Admin, feedback_id: str, body: Status):
    return data(feedback.update_status(feedback_id, body.status))
