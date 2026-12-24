"""Reports, blocks, notices, and the tools moderators and admins use."""

from fastapi import APIRouter

from ...services import events, moderation
from ..core import Account, Admin, Body, Moderator, Paging, data

router = APIRouter(tags=["safety"])


class Report(Body):
    target_type: str = ""
    target_id: str = ""
    category: str = "other"
    reason: str = ""


class Block(Body):
    user_id: str = ""


class Action(Body):
    action: str = ""
    note: str = ""


class Role(Body):
    email: str = ""
    role: str = ""


@router.post("/reports")
def report(user: Account, body: Report):
    return data(moderation.report(user, body.sent()), 201)


@router.get("/blocks")
def blocks(user: Account, page: Paging):
    return data(moderation.blocks(user, page))


@router.post("/blocks")
def block(user: Account, body: Block):
    return data(moderation.block(user, body.user_id), 201)


@router.delete("/blocks/{user_id}")
def unblock(user: Account, user_id: str):
    return data(moderation.unblock(user, user_id))


@router.get("/notices")
def notices(user: Account):
    return data(moderation.notices(user))


@router.post("/notices/{notice_id}/read")
def read_notice(user: Account, notice_id: str):
    return data(moderation.read_notice(user, notice_id))


@router.get("/moderation/reports")
def queue(_moderator: Moderator, page: Paging, status: str = "open"):
    return data(moderation.queue(status, page))


@router.post("/moderation/reports/{report_id}/actions")
def act(moderator: Moderator, report_id: str, body: Action):
    result = moderation.act(moderator, report_id, body.action, body.note)
    events.publish("notifications:%s" % result["owner_id"])
    return data(result)


@router.get("/moderation/audit-log")
def audit_log(_moderator: Moderator, page: Paging):
    return data(moderation.audit_log(page))


@router.post("/admin/roles")
def set_role(admin: Admin, body: Role):
    return data(moderation.set_role(admin, body.email, body.role.upper()))
