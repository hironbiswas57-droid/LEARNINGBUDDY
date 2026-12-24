from fastapi import APIRouter, Request
from starlette.concurrency import run_in_threadpool

from ...services import documents
from ..core import Body, Flag, Learner, Whole, data

router = APIRouter(tags=["documents"])


class NewDocument(Body):
    title: str = ""
    subject: str = ""
    tags: list[str] = []
    content_base64: str = ""
    contribute_for_refinement: Flag = False
    rights_confirmed: Flag = False


class DocumentResponse(Body):
    prompt: str = ""
    selected_text: str = ""
    response: str = ""
    page_number: Whole | None = None


@router.get("/documents")
def list_documents(user: Learner):
    return data(documents.documents(user))


@router.post("/documents")
async def save_document(user: Learner, request: Request):
    # The body is read here, after the account check, because it can be large.
    body = NewDocument.model_validate_json(await request.body())
    return data(await run_in_threadpool(documents.save_document, user, body.sent()), 201)


@router.post("/documents/{document_id}/responses")
def save_response(user: Learner, document_id: str, body: DocumentResponse):
    return data(documents.save_document_response(user, document_id, body.sent()), 201)


@router.get("/documents/{document_id}/insights")
def insights(user: Learner, document_id: str):
    return data(documents.document_insights(user, document_id))
