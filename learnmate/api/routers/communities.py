"""Communities, posts, chat, direct messages, profiles, files, and signing devices."""

from typing import Any

from fastapi import APIRouter, Request
from starlette.concurrency import run_in_threadpool

from ...services import studio
from ..core import Body, Flag, Learner, OptionalLearner, data

router = APIRouter(tags=["communities"])


class Bio(Body):
    bio: str = ""


class Device(Body):
    device_id: str = ""
    public_key: dict[str, Any]


class NewFile(Body):
    community_id: str = ""
    device_id: str = ""
    file_name: str = ""
    mime_type: str = ""
    sha256: str = ""
    signature: str = ""
    content_base64: str = ""


class Follow(Body):
    follow: Flag = True


class Message(Body):
    body: str = ""
    attachments: list[str] = []


class Post(Message):
    title: str = ""


class PostChange(Body):
    title: str = ""
    body: str = ""


class Like(Body):
    liked: Flag = True


class Repost(Body):
    caption: str = ""


@router.get("/communities")
def communities(user: OptionalLearner):
    return data(studio.communities(user))


@router.get("/community/devices")
def devices(user: Learner):
    return data(studio.community_devices(user))


@router.post("/community/devices")
def register_device(user: Learner, body: Device):
    return data(studio.register_community_device(user, body.sent()), 201)


@router.delete("/community/devices/{device_id}")
def revoke_device(user: Learner, device_id: str):
    return data(studio.revoke_community_device(user, device_id))


@router.get("/community/profile")
def own_profile(user: Learner):
    return data(studio.community_profile(user, user["id"]))


@router.patch("/community/profile")
def change_profile(user: Learner, body: Bio):
    return data(studio.update_community_profile(user, body.bio))


@router.get("/community/profiles/{profile_id}")
def profile(user: Learner, profile_id: str):
    return data(studio.community_profile(user, profile_id))


@router.post("/community/files")
async def upload_file(user: Learner, request: Request):
    # The body is read here, after the account check, because it can be large.
    body = NewFile.model_validate_json(await request.body())
    return data(await run_in_threadpool(studio.upload_community_file, user, body.sent()), 201)


@router.get("/community/files/{file_id}")
def file(user: Learner, file_id: str):
    return data(studio.community_file(user, file_id))


@router.get("/communities/{community_id}/members")
def members(user: Learner, community_id: str):
    return data(studio.community_members(user, community_id))


@router.post("/communities/{community_id}/members/{member_id}/follow")
def follow(user: Learner, community_id: str, member_id: str, body: Follow):
    return data(studio.follow_community_member(user, community_id, member_id, body.follow))


@router.get("/communities/{community_id}/chat")
def chat(user: Learner, community_id: str):
    return data(studio.community_chat(user, community_id))


@router.post("/communities/{community_id}/chat")
def send_chat(user: Learner, community_id: str, body: Message):
    return data(studio.community_chat(user, community_id, body.sent()), 201)


@router.get("/communities/{community_id}/direct-messages/{peer_id}")
def direct_messages(user: Learner, community_id: str, peer_id: str):
    return data(studio.direct_messages(user, peer_id, community_id))


@router.post("/communities/{community_id}/direct-messages/{peer_id}")
def send_direct_message(user: Learner, community_id: str, peer_id: str, body: Message):
    return data(studio.direct_messages(user, peer_id, community_id, body.sent()), 201)


@router.post("/communities/{community_id}/join")
def join(user: Learner, community_id: str):
    return data(studio.join_community(user, community_id), 201)


@router.get("/communities/{community_id}/discussions")
def posts(user: Learner, community_id: str):
    return data(studio.discussions(user, community_id))


@router.post("/communities/{community_id}/discussions")
def create_post(user: Learner, community_id: str, body: Post):
    return data(studio.create_discussion(user, community_id, body.sent()), 201)


@router.patch("/communities/{community_id}/discussions/{post_id}")
def change_post(user: Learner, community_id: str, post_id: str, body: PostChange):
    return data(studio.edit_discussion(user, post_id, body.sent()))


@router.get("/community/posts/{post_id}/comments")
def comments(user: Learner, post_id: str):
    return data(studio.community_post_comments(user, post_id))


@router.post("/community/posts/{post_id}/comments")
def comment(user: Learner, post_id: str, body: Message):
    return data(studio.community_post_comments(user, post_id, body.sent()), 201)


@router.post("/community/posts/{post_id}/likes")
def like(user: Learner, post_id: str, body: Like):
    return data(studio.react_to_community_post(user, post_id, body.liked))


@router.post("/community/posts/{post_id}/reposts")
def repost(user: Learner, post_id: str, body: Repost):
    return data(studio.repost_community_post(user, post_id, body.sent()), 201)
