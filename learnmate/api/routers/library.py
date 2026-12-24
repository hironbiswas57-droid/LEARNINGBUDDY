"""Shared study material: science resources, illustrations, curated answers, guides, and labs."""

from fastapi import APIRouter

from ...services import answers, labs, maths, science, stem_guide
from ..core import Admin, Body, Learner, OptionalLearner, Paging, Whole, data

router = APIRouter(tags=["library"])


class Illustration(Body):
    title: str = ""
    notes: str = ""
    material_id: str = ""


class Vote(Body):
    vote: Whole
    note: str = ""


class Verification(Body):
    status: str = ""


class LabRun(Body):
    prediction: str = ""
    observations: str = ""
    conclusion: str = ""


@router.get("/learning/resources")
def resources(q: str = "", subject: str = "", limit: int = 40):
    return data(science.resources(q, subject, max(1, min(limit, 100))))


@router.get("/learning/resources/{material_id}")
def resource(material_id: str):
    return data(science.resource(material_id))


@router.get("/learning/dataset-status")
def dataset_status():
    return data(science.dataset_status() + [maths.status(), stem_guide.status()])


@router.get("/learning/illustrations")
def illustrations(q: str = "", subject: str = "", limit: int = 36):
    return data(science.illustration_gallery(q, subject, max(1, min(limit, 100))))


@router.post("/learning/illustrations/generate")
def illustrate(user: OptionalLearner, body: Illustration):
    return data(science.illustration(user, body.title, body.notes, body.material_id), 201)


@router.get("/curation/answers")
def list_answers(user: OptionalLearner, q: str = "", subject: str = ""):
    return data(answers.answers(user, q, subject))


@router.post("/curation/answers/{answer_id}/feedback")
def vote(user: Learner, answer_id: str, body: Vote):
    return data(answers.vote_answer(user, answer_id, body.vote, body.note), 201)


@router.patch("/admin/answers/{answer_id}/verification")
def verify(admin: Admin, answer_id: str, body: Verification):
    return data(answers.set_answer_verification(admin, answer_id, body.status))


@router.get("/learning/guides")
def list_guides():
    return data(labs.guides())


@router.get("/learning/labs")
def list_labs():
    return data(labs.labs())


@router.post("/learning/labs/{lab_id}/runs")
def save_lab_run(user: Learner, lab_id: str, body: LabRun):
    return data(labs.save_lab_run(user, lab_id, body.sent()), 201)


@router.get("/learning/labs/{lab_id}/runs")
def list_lab_runs(user: Learner, lab_id: str, page: Paging):
    return data(labs.lab_runs(user, lab_id, page))
