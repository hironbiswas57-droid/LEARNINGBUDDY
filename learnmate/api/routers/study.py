"""Study views a learner creates, and quizzes."""

from typing import Any

from fastapi import APIRouter

from ...services import studio
from ..core import Body, Learner, OptionalLearner, data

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
def artifacts(user: Learner):
    return data(studio.artifacts(user))


@router.post("/learning/artifacts")
def create_artifact(user: Learner, body: NewArtifact):
    return data(studio.create_artifact(user, body.sent()), 201)


@router.get("/learning/quizzes")
def quizzes(user: OptionalLearner):
    return data(studio.quizzes(user))


@router.post("/learning/quizzes/generate")
def generate_quiz(user: Learner, body: NewQuiz):
    return data(studio.generate_quiz(user, body.sent()), 201)


@router.get("/learning/quizzes/{assessment_id}/questions")
def questions(user: OptionalLearner, assessment_id: str):
    return data(studio.quiz_questions(user, assessment_id))


@router.post("/learning/quizzes/{assessment_id}/attempts")
def attempt(user: OptionalLearner, assessment_id: str, body: Attempt):
    return data(studio.submit_quiz(user, assessment_id, body.responses), 201)
