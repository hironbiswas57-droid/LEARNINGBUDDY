from pydantic import ConfigDict
from fastapi import APIRouter

from ...services import learning
from ..core import Body, Flag, Learner, OptionalLearner, Paging, Whole, data

router = APIRouter(tags=["learning"])


class ProfileChange(Body):
    # Unknown fields reach the service, which names them in its error.
    model_config = ConfigDict(extra="allow")


class NewGoal(Body):
    title: str = ""
    detail: str = ""
    category: str = "Learning"
    due_date: str | None = None


class GoalChange(Body):
    completed: Flag


class NewFocus(Body):
    planned_minutes: Whole = 25
    course_id: str | None = None


class FocusChange(Body):
    state: str = "completed"


@router.get("/learners/me")
def profile(user: Learner):
    return data(learning.profile_for(user["id"], user["timezone"]))


@router.patch("/learners/me")
def change_profile(user: Learner, body: ProfileChange):
    return data(learning.update_profile(user["id"], body.sent()))


@router.get("/analytics/overview")
def overview(user: Learner):
    return data(learning.overview(user))


@router.get("/courses")
def courses(user: OptionalLearner):
    found = learning.courses_for(user)
    return data(found, meta={"count": len(found)})


@router.post("/courses/{course_id}/enroll")
def enroll(user: Learner, course_id: str):
    return data(learning.enroll(user, course_id), 201)


@router.get("/courses/{course_id}/lessons")
def lessons(user: Learner, course_id: str):
    return data(learning.lessons_for(course_id, user["id"]))


@router.get("/courses/{course_id}/certificate")
def certificate(user: Learner, course_id: str):
    return data(learning.course_certificate(user["id"], course_id))


@router.post("/lessons/{lesson_id}/complete")
def complete_lesson(user: Learner, lesson_id: str):
    return data(learning.complete_lesson(user["id"], lesson_id))


@router.get("/goals")
def goals(user: Learner, page: Paging):
    return data(learning.goals_for(user["id"], page))


@router.post("/goals")
def create_goal(user: Learner, body: NewGoal):
    return data(learning.create_goal(user["id"], body.sent(), user["timezone"]), 201)


@router.patch("/goals/{goal_id}")
def change_goal(user: Learner, goal_id: str, body: GoalChange):
    return data(learning.update_goal(user["id"], goal_id, body.completed))


@router.delete("/goals/{goal_id}")
def delete_goal(user: Learner, goal_id: str):
    return data(learning.delete_goal(user["id"], goal_id))


@router.post("/focus/sessions")
def start_focus(user: Learner, body: NewFocus):
    return data(learning.start_focus(user["id"], body.sent()), 201)


@router.patch("/focus/sessions/{session_id}")
def change_focus(user: Learner, session_id: str, body: FocusChange):
    return data(learning.update_focus(user["id"], session_id, body.state, user["timezone"]))
