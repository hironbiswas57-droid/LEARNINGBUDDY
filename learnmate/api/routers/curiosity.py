"""Curiosity articles, questions, and the rooms for teens."""

from fastapi import APIRouter

from ...services import curiosity, events
from ..core import Body, Flag, Learner, OptionalLearner, Paging, data, limit, tutor

router = APIRouter(tags=["curiosity"])


class Preferences(Body):
    recommendations_enabled: Flag


class Question(Body):
    question: str = ""
    article_id: str | None = None
    conversation_id: str | None = None


class Helpful(Body):
    helpful: Flag


class ArticleEvent(Body):
    event: str = ""


class RoomMessage(Body):
    body: str = ""


class Report(Body):
    reason: str = ""


@router.get("/curiosity/articles")
def articles(user: OptionalLearner):
    if user:
        return data(curiosity.get_articles(user))
    return data({"articles": curiosity.get_public_articles(), "recommendations_enabled": False, "recommended_topics": []})


@router.post("/curiosity/articles/{article_id}/events")
def article_event(user: Learner, article_id: str, body: ArticleEvent):
    return data(curiosity.article_event(user, article_id, body.event), 201)


@router.get("/curiosity/preferences")
def preferences(user: Learner):
    return data(curiosity.preferences(user))


@router.patch("/curiosity/preferences")
def change_preferences(user: Learner, body: Preferences):
    return data(curiosity.preferences(user, body.recommendations_enabled))


@router.get("/curiosity/questions")
def questions(user: Learner, page: Paging):
    return data(curiosity.history(user, page))


@router.post("/curiosity/questions")
def ask(user: Learner, body: Question):
    limit("tutor:" + user["id"], 12)
    return data(curiosity.ask(user, body.sent(), tutor), 201)


@router.post("/curiosity/untangle")
def untangle(user: Learner, body: Question):
    limit("tutor:" + user["id"], 12)
    return data(curiosity.untangle(user, body.sent(), tutor), 201)


@router.post("/curiosity/questions/{question_id}/feedback")
def feedback(user: Learner, question_id: str, body: Helpful):
    return data(curiosity.feedback(user, question_id, body.helpful))


@router.get("/communities/rooms")
def rooms(user: OptionalLearner):
    return data(curiosity.rooms(user))


@router.get("/communities/rooms/{room_id}/messages")
def messages(user: Learner, room_id: str, page: Paging):
    return data(curiosity.messages(user, room_id, page))


@router.post("/communities/rooms/{room_id}/messages")
def post_message(user: Learner, room_id: str, body: RoomMessage):
    result = curiosity.post_message(user, room_id, body.body)
    events.publish("circle:" + room_id)
    return data(result, 201)


@router.post("/communities/messages/{message_id}/report")
def report_message(user: Learner, message_id: str, body: Report):
    return data(curiosity.report_message(user, message_id, body.reason), 201)
