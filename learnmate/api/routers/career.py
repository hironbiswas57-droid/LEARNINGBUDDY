from fastapi import APIRouter

from ...services import career
from ..core import Body, Learner, OptionalLearner, data

router = APIRouter(prefix="/career", tags=["career"])


class Attempt(Body):
    selected_option: str = ""
    response: str = ""


@router.get("/simulations")
def simulations(user: OptionalLearner):
    return data(career.simulations(user["id"] if user else None))


@router.post("/simulations/{simulation_id}/attempts")
def attempt(user: OptionalLearner, simulation_id: str, body: Attempt):
    return data(career.submit(user, simulation_id, body.sent()), 201)


@router.get("/portfolio")
def portfolio(user: Learner):
    return data(career.portfolio(user["id"]))


@router.get("/credentials/{credential_id}")
def credential(user: Learner, credential_id: str):
    return data(career.credential(user["id"], credential_id))
