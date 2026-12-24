from fastapi import APIRouter, Request
from starlette.concurrency import run_in_threadpool
from starlette.responses import FileResponse

from ...services import documents
from ..core import Body, Learner, Paging, Whole, data, limit, upload

router = APIRouter(tags=["documents"])


class NewDocument(Body):
    title: str = ""
    subject: str = ""
    tags: list[str] = []
    contribute_for_refinement: bool = False
    rights_confirmed: bool = False


class DocumentResponse(Body):
    prompt: str = ""
    selected_text: str = ""
    response: str = ""
    page_number: Whole | None = None


@router.get("/documents")
def list_documents(user: Learner, page: Paging):
    return data(documents.documents(user, page))


@router.post("/documents")
async def save_document(user: Learner, request: Request):
    limit("documents:" + user["id"], 6)
    # The body is read here, after the account check, because it can be large.
    async with upload(request, NewDocument, lists=("tags",)) as (body, file):
        return data(await run_in_threadpool(documents.save_document, user, body.sent(), file), 201)


@router.post("/documents/{document_id}/responses")
def save_response(user: Learner, document_id: str, body: DocumentResponse):
    return data(documents.save_document_response(user, document_id, body.sent()), 201)


@router.get("/documents/{document_id}/insights")
def insights(user: Learner, document_id: str):
    return data(documents.document_insights(user, document_id))


@router.get("/documents/{document_id}/file")
def original_file(user: Learner, document_id: str):
    path, name = documents.original_file(user, document_id)
    return FileResponse(path, media_type="application/pdf", filename=name, headers={"Cache-Control": "private, no-store"})


@router.delete("/documents/{document_id}")
def delete_document(user: Learner, document_id: str):
    return data(documents.delete_document(user, document_id))
