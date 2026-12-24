"""Study views a learner creates, and quizzes."""

from typing import Any

from fastapi import APIRouter

from ...services import quizzes, study_views
from ..core import Body, Learner, OptionalLearner, Paging, data, limit, tutor

router = APIRouter(tags=["study"])


class NewArtifact(Body):
    artifact_type: str = ""
    title: str = ""
    content: dict[str, Any] | list[Any] | str
    source_kind: str = "prompt"
    source_id: str = ""


class NewQuiz(Body):
    title: str = ""
    notes: str = ""


class Attempt(Body):
    responses: dict[str, Any] = {}


@router.get("/learning/artifacts")
def list_artifacts(user: Learner, page: Paging):
    return data(study_views.artifacts(user, page))


@router.post("/learning/artifacts")
def create_artifact(user: Learner, body: NewArtifact):
    return data(study_views.create_artifact(user, body.sent()), 201)


@router.get("/learning/quizzes")
def list_quizzes(user: OptionalLearner, page: Paging):
    return data(quizzes.quizzes(user, page))


@router.post("/learning/quizzes/generate")
def generate_quiz(user: Learner, body: NewQuiz):
    limit("tutor:" + user["id"], 12)
    return data(quizzes.generate_quiz(user, body.sent(), tutor.client), 201)


@router.get("/learning/quizzes/{assessment_id}/questions")
def questions(user: OptionalLearner, assessment_id: str):
    return data(quizzes.quiz_questions(user, assessment_id))


@router.post("/learning/quizzes/{assessment_id}/attempts")
def attempt(user: OptionalLearner, assessment_id: str, body: Attempt):
    return data(quizzes.submit_quiz(user, assessment_id, body.responses), 201)
