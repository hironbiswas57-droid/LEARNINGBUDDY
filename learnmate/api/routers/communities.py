"""Communities, posts, chat, direct messages, profiles, files, and signing devices."""

from typing import Any

from fastapi import APIRouter, Request
from starlette.concurrency import run_in_threadpool
from starlette.responses import StreamingResponse

from ...services import communities, community_files, devices, events, messaging
from ..core import Body, Flag, Learner, OptionalLearner, Paging, data, upload

router = APIRouter(tags=["communities"])


def _told(result: dict[str, Any]) -> list[str]:
    """The notification topics of people mentioned in something just shared."""
    return ["notifications:" + person["user_id"] for person in result["mentions"]]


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
def list_communities(user: OptionalLearner):
    return data(communities.communities(user))


@router.get("/community/devices")
def list_devices(user: Learner):
    return data(devices.community_devices(user))


@router.post("/community/devices")
def register_device(user: Learner, body: Device):
    return data(devices.register_community_device(user, body.sent()), 201)


@router.delete("/community/devices/{device_id}")
def revoke_device(user: Learner, device_id: str):
    return data(devices.revoke_community_device(user, device_id))


@router.get("/community/profile")
def own_profile(user: Learner):
    return data(communities.community_profile(user, user["id"]))


@router.patch("/community/profile")
def change_profile(user: Learner, body: Bio):
    return data(communities.update_community_profile(user, body.bio))


@router.get("/community/profiles/{profile_id}")
def profile(user: Learner, profile_id: str):
    return data(communities.community_profile(user, profile_id))


@router.post("/community/files")
async def upload_file(user: Learner, request: Request):
    # The body is read here, after the account check, because it can be large.
    async with upload(request, NewFile) as (body, file):
        return data(await run_in_threadpool(community_files.upload_community_file, user, body.sent(), file), 201)


@router.get("/community/files/{file_id}")
def file(user: Learner, file_id: str):
    return StreamingResponse(community_files.as_json(*community_files.community_file(user, file_id)), media_type="application/json")


@router.get("/communities/{community_id}/members")
def members(user: Learner, community_id: str, page: Paging):
    return data(communities.community_members(user, community_id, page=page))


@router.post("/communities/{community_id}/members/{member_id}/follow")
def follow(user: Learner, community_id: str, member_id: str, body: Follow):
    return data(communities.follow_community_member(user, community_id, member_id, body.follow))


@router.get("/communities/{community_id}/chat")
def chat(user: Learner, community_id: str, page: Paging):
    return data(messaging.community_chat(user, community_id, page=page))


@router.post("/communities/{community_id}/chat")
def send_chat(user: Learner, community_id: str, body: Message):
    result = messaging.community_chat(user, community_id, body.sent())
    events.publish("chat:" + community_id, *_told(result))
    return data(result, 201)


@router.get("/communities/{community_id}/direct-messages/{peer_id}")
def direct_messages(user: Learner, community_id: str, peer_id: str, page: Paging):
    return data(messaging.direct_messages(user, peer_id, community_id, page=page))


@router.post("/communities/{community_id}/direct-messages/{peer_id}")
def send_direct_message(user: Learner, community_id: str, peer_id: str, body: Message):
    result = messaging.direct_messages(user, peer_id, community_id, body.sent())
    events.publish(events.messages_topic(community_id, user["id"], peer_id), "notifications:" + peer_id)
    return data(result, 201)


@router.post("/communities/{community_id}/join")
def join(user: Learner, community_id: str):
    return data(communities.join_community(user, community_id), 201)


@router.get("/communities/{community_id}/discussions")
def posts(user: Learner, community_id: str, page: Paging):
    return data(communities.discussions(user, community_id, page=page))


@router.post("/communities/{community_id}/discussions")
def create_post(user: Learner, community_id: str, body: Post):
    result = communities.create_discussion(user, community_id, body.sent())
    events.publish(*_told(result))
    return data(result, 201)


@router.patch("/communities/{community_id}/discussions/{post_id}")
def change_post(user: Learner, community_id: str, post_id: str, body: PostChange):
    result = communities.edit_discussion(user, post_id, body.sent())
    events.publish(*_told(result))
    return data(result)


@router.get("/community/posts/{post_id}/comments")
def comments(user: Learner, post_id: str, page: Paging):
    return data(communities.community_post_comments(user, post_id, page=page))


@router.post("/community/posts/{post_id}/comments")
def comment(user: Learner, post_id: str, body: Message):
    result = communities.community_post_comments(user, post_id, body.sent())
    events.publish("notifications:" + result["post_owner_id"])
    return data(result, 201)


@router.post("/community/posts/{post_id}/likes")
def like(user: Learner, post_id: str, body: Like):
    return data(communities.react_to_community_post(user, post_id, body.liked))


@router.post("/community/posts/{post_id}/reposts")
def repost(user: Learner, post_id: str, body: Repost):
    return data(communities.repost_community_post(user, post_id, body.sent()), 201)
