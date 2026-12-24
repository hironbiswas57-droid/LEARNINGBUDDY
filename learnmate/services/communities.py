"""Communities, posts, comments, follows, and profiles."""

import json
import re
import uuid
from typing import Any, Dict, List, Optional

from ..db import db
from . import integrations, policy
from .community_files import claim_files
from .notifications import tell
from .paging import FIRST, Listing, Page, fetch
from .validation import json_fields


def communities(user: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    if user and policy.can_browse(user):
        youngest = oldest = policy.age(user)
        visible, values = policy.visible_author(user)
    else:  # Visitors see the names and sizes of every group, and the ages it is for, but nothing people wrote.
        youngest, oldest = 99, 13
        visible, values = " u.age_confirmed=1 ", ()
    with db() as connection:
        rows = connection.execute("SELECT c.id,c.name,c.description,c.kind,c.age_min,c.age_max,COALESCE(s.name,'General') AS subject,EXISTS(SELECT 1 FROM community_memberships m WHERE m.community_id=c.id AND m.user_id=? AND m.status='active') AS is_member,(SELECT COUNT(*) FROM discussions d JOIN users u ON u.id=d.user_id WHERE d.community_id=c.id AND" + visible + "AND" + policy.not_hidden("post", "d.id") + ") AS discussion_count,(SELECT COUNT(*) FROM community_chat_messages m JOIN users u ON u.id=m.sender_id WHERE m.community_id=c.id AND" + visible + "AND" + policy.not_hidden("chat", "m.id") + ") AS chat_count,(SELECT COUNT(*) FROM community_memberships m JOIN users u ON u.id=m.user_id WHERE m.community_id=c.id AND m.status='active' AND u.is_active=1 AND" + visible + "AND" + policy.not_hidden("profile", "u.id") + ") AS member_count FROM communities c LEFT JOIN subjects s ON s.id=c.subject_id WHERE c.age_min<=? AND c.age_max>=? ORDER BY CASE c.kind WHEN 'general' THEN 0 ELSE 1 END,c.name", (user["id"] if user else "", *values, *values, *values, youngest, oldest)).fetchall()
        return [dict(row) for row in rows]


def join_community(user: Dict[str, Any], community_id: str) -> Dict[str, Any]:
    policy.require_social(user)
    age = policy.age(user)
    with db() as connection:
        if not connection.execute("SELECT 1 FROM communities WHERE id=? AND age_min<=? AND age_max>=?", (community_id, age, age)).fetchone():
            raise LookupError("Community not found for this learner.")
        connection.execute("INSERT INTO community_memberships(community_id,user_id,status,joined_at) VALUES(?,?,'active',CURRENT_TIMESTAMP) ON CONFLICT(community_id,user_id) DO UPDATE SET status='active',joined_at=CURRENT_TIMESTAMP", (community_id, user["id"]))
        return {"joined": True, "community_id": community_id}


def discussions(user: Dict[str, Any], community_id: str, page: Page = FIRST) -> Listing:
    policy.require_social(user)
    author, author_values = policy.visible_author(user)
    commenter, commenter_values = policy.visible_author(user, "cu")
    reposter, reposter_values = policy.visible_author(user, "ru")
    with db() as connection:
        if not policy.is_member(connection, user, community_id):
            raise PermissionError("Join this community before opening its discussions.")
        feed = """(
            SELECT d.*,d.created_at AS feed_at,NULL AS reposted_by,NULL AS reposted_by_name,d.id AS feed_key FROM discussions d WHERE d.community_id=?
            UNION ALL
            SELECT d.*,r.created_at AS feed_at,r.user_id AS reposted_by,ru.display_name AS reposted_by_name,d.id||'-repost-'||r.user_id AS feed_key
              FROM community_post_reposts r JOIN discussions d ON d.id=r.discussion_id JOIN users ru ON ru.id=r.user_id WHERE d.community_id=? AND""" + reposter + ")"
        return fetch(connection, """SELECT f.id,f.feed_key,f.feed_at,f.reposted_by,f.reposted_by_name,f.title,f.body,f.mentions,f.attachments,f.created_at,f.updated_at,u.id AS user_id,u.display_name,p.handle,
            (SELECT COUNT(*) FROM community_post_comments c JOIN users cu ON cu.id=c.user_id WHERE c.discussion_id=f.id AND""" + commenter + "AND" + policy.not_hidden("comment", "c.id") + """) AS reply_count,
            (SELECT COUNT(*) FROM community_post_reactions r WHERE r.discussion_id=f.id AND r.reaction='like') AS like_count,
            EXISTS(SELECT 1 FROM community_post_reactions r WHERE r.discussion_id=f.id AND r.user_id=? AND r.reaction='like') AS is_liked,
            (SELECT COUNT(*) FROM community_post_reposts r WHERE r.discussion_id=f.id) AS repost_count,
            EXISTS(SELECT 1 FROM community_post_reposts r WHERE r.discussion_id=f.id AND r.user_id=?) AS is_reposted
          FROM """ + feed + """ f JOIN users u ON u.id=f.user_id LEFT JOIN community_profiles p ON p.user_id=u.id
          WHERE""" + author + "AND" + policy.not_hidden("post", "f.id"), (*commenter_values, user["id"], user["id"], community_id, community_id, *reposter_values, *author_values), ("f.feed_at", "f.feed_key"), page, build=lambda row: json_fields(row, ("mentions", "attachments")))


def create_discussion(user: Dict[str, Any], community_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
    title, body = str(data.get("title", "")).strip(), str(data.get("body", "")).strip()
    attachment_ids = data.get("attachments", [])
    if not title or len(title) > 180 or len(body) > 5000 or not isinstance(attachment_ids, list) or len(attachment_ids) > 5 or (not body and not attachment_ids):
        raise ValueError("A post needs a title, text under 5000 characters, or an attachment (up to 5 files).")
    policy.require_social(user)
    policy.check_text(user, title, body)
    discussion_id = str(uuid.uuid4())
    with db() as connection:
        if not policy.is_member(connection, user, community_id):
            raise PermissionError("Join this community before posting.")
        mentions = resolve_mentions(connection, user, community_id, body)
        attachments = claim_files(connection, community_id, user["id"], attachment_ids, "post", discussion_id)
        connection.execute("INSERT INTO discussions(id,community_id,user_id,title,body,mentions,attachments) VALUES(?,?,?,?,?,?,?)", (discussion_id, community_id, user["id"], title, body, json.dumps(mentions), json.dumps(attachments)))
        notify_mentions(connection, mentions, user, "post", "/communities/%s?post=%s" % (community_id, discussion_id))
    integrations.notify_slack("community post", discussion_id)
    return {"id": discussion_id, "title": title, "body": body, "display_name": user["display_name"], "user_id": user["id"], "mentions": mentions, "attachments": attachments}


def ensure_profile(connection, user_id: str, display_name: str = "") -> Dict[str, Any]:
    row = connection.execute("SELECT handle,bio FROM community_profiles WHERE user_id=?", (user_id,)).fetchone()
    if row:
        return dict(row)
    if not display_name:
        found = connection.execute("SELECT display_name FROM users WHERE id=?", (user_id,)).fetchone()
        display_name = found[0] if found else "learner"
    base = re.sub(r"[^a-z0-9]+", "-", display_name.casefold()).strip("-")[:18] or "learner"
    handle = base + "-" + re.sub(r"[^a-z0-9]", "", user_id.casefold())[-5:]
    connection.execute("INSERT OR IGNORE INTO community_profiles(user_id,handle) VALUES(?,?)", (user_id, handle))
    return dict(connection.execute("SELECT handle,bio FROM community_profiles WHERE user_id=?", (user_id,)).fetchone())


def update_community_profile(user: Dict[str, Any], bio: str) -> Dict[str, Any]:
    bio = str(bio or "").strip()
    if len(bio) > 500:
        raise ValueError("Your profile bio must be under 500 characters.")
    policy.require_social(user)
    policy.check_text(user, bio)
    with db() as connection:
        profile = ensure_profile(connection, user["id"], user["display_name"])
        connection.execute("UPDATE community_profiles SET bio=? WHERE user_id=?", (bio, user["id"]))
        return {"user_id": user["id"], "display_name": user["display_name"], "handle": profile["handle"], "bio": bio}


def community_members(user: Dict[str, Any], community_id: str, page: Page = FIRST) -> Listing:
    policy.require_social(user)
    visible, values = policy.visible_author(user)
    age = policy.age(user)
    with db() as connection:
        if not connection.execute("SELECT 1 FROM community_memberships m JOIN communities c ON c.id=m.community_id WHERE m.community_id=? AND m.user_id=? AND m.status='active' AND c.age_min<=? AND c.age_max>=?", (community_id, user["id"], age, age)).fetchone():
            raise PermissionError("Join this community before viewing its members.")
        return fetch(connection, "SELECT u.id,u.display_name,u.age_bracket,p.handle,p.bio,m.joined_at,EXISTS(SELECT 1 FROM community_follows f WHERE f.community_id=m.community_id AND f.follower_id=? AND f.followed_user_id=u.id) AS is_following,(SELECT COUNT(*) FROM community_follows f WHERE f.community_id=m.community_id AND f.followed_user_id=u.id) AS follower_count FROM community_memberships m JOIN users u ON u.id=m.user_id LEFT JOIN community_profiles p ON p.user_id=u.id WHERE m.community_id=? AND m.status='active' AND u.is_active=1 AND" + visible + "AND" + policy.not_hidden("profile", "u.id"), (user["id"], community_id, *values), ("lower(u.display_name)", "u.id"), page, descending=False,
                     build=lambda row: {**row, **ensure_profile(connection, row["id"], row["display_name"])})


def _discussion_access(connection, user: Dict[str, Any], discussion_id: str):
    policy.require_social(user)
    visible, values = policy.visible_author(user)
    age = policy.age(user)
    row = connection.execute("SELECT d.id,d.community_id,d.user_id,d.title,d.body,d.mentions FROM discussions d JOIN community_memberships m ON m.community_id=d.community_id AND m.user_id=? AND m.status='active' JOIN communities c ON c.id=d.community_id JOIN users u ON u.id=d.user_id WHERE d.id=? AND c.age_min<=? AND c.age_max>=? AND" + visible + "AND" + policy.not_hidden("post", "d.id"), (user["id"], discussion_id, age, age, *values)).fetchone()
    if not row:
        raise LookupError("This post is not available in your community.")
    return row


def edit_discussion(user: Dict[str, Any], discussion_id: str, data: Dict[str, Any]):
    title, body = str(data.get("title", "")).strip(), str(data.get("body", "")).strip()
    if not title or len(title) > 180 or len(body) > 5000:
        raise ValueError("A post needs a title under 180 characters and text under 5000 characters.")
    policy.check_text(user, title, body)
    with db() as connection:
        post = _discussion_access(connection, user, discussion_id)
        if post["user_id"] != user["id"]:
            raise PermissionError("You can only edit your own posts.")
        mentions = resolve_mentions(connection, user, post["community_id"], body)
        connection.execute("UPDATE discussions SET title=?,body=?,mentions=?,updated_at=CURRENT_TIMESTAMP WHERE id=?", (title, body, json.dumps(mentions), discussion_id))
        told = {item["user_id"] for item in json.loads(post["mentions"] or "[]")}
        notify_mentions(connection, [item for item in mentions if item["user_id"] not in told], user, "post", "/communities/%s?post=%s" % (post["community_id"], discussion_id))
    return {"id": discussion_id, "title": title, "body": body, "mentions": mentions, "updated": True}


def community_post_comments(user: Dict[str, Any], discussion_id: str, data: Optional[Dict[str, Any]] = None, page: Page = FIRST):
    with db() as connection:
        post = _discussion_access(connection, user, discussion_id)
        if data is None:
            visible, values = policy.visible_author(user)
            return fetch(connection, "SELECT c.id,c.body,c.created_at,u.id AS user_id,u.display_name,p.handle FROM community_post_comments c JOIN users u ON u.id=c.user_id LEFT JOIN community_profiles p ON p.user_id=u.id WHERE c.discussion_id=? AND" + visible + "AND" + policy.not_hidden("comment", "c.id"), (discussion_id, *values), ("c.created_at", "c.rowid"), page, 100, descending=False,
                         build=lambda row: {**row, **ensure_profile(connection, row["user_id"], row["display_name"])})
        body = str(data.get("body", "")).strip()
        if not body or len(body) > 2000:
            raise ValueError("A comment must contain 1–2000 characters.")
        policy.check_text(user, body)
        comment_id = str(uuid.uuid4())
        connection.execute("INSERT INTO community_post_comments(id,discussion_id,user_id,body) VALUES(?,?,?,?)", (comment_id, discussion_id, user["id"], body))
        owner = post["user_id"]
        if owner != user["id"]:
            tell(connection, owner, "community_comment", "New comment on your post", "%s commented on “%s”." % (user["display_name"], post["title"]), "/communities/%s?post=%s" % (post["community_id"], discussion_id))
    integrations.notify_slack("community comment", comment_id)
    return {"id": comment_id, "discussion_id": discussion_id, "post_owner_id": owner, "body": body, "user_id": user["id"], "display_name": user["display_name"]}


def react_to_community_post(user: Dict[str, Any], discussion_id: str, like: bool):
    with db() as connection:
        _discussion_access(connection, user, discussion_id)
        if like:
            connection.execute("INSERT OR IGNORE INTO community_post_reactions(discussion_id,user_id,reaction) VALUES(?,?,'like')", (discussion_id, user["id"]))
        else:
            connection.execute("DELETE FROM community_post_reactions WHERE discussion_id=? AND user_id=? AND reaction='like'", (discussion_id, user["id"]))
        count = connection.execute("SELECT COUNT(*) FROM community_post_reactions WHERE discussion_id=? AND reaction='like'", (discussion_id,)).fetchone()[0]
    return {"liked": like, "like_count": count}


def repost_community_post(user: Dict[str, Any], discussion_id: str, data: Dict[str, Any]):
    caption = str(data.get("caption", "")).strip()[:500]
    policy.check_text(user, caption)
    with db() as connection:
        _discussion_access(connection, user, discussion_id)
        connection.execute("INSERT OR IGNORE INTO community_post_reposts(discussion_id,user_id,caption) VALUES(?,?,?)", (discussion_id, user["id"], caption))
        count = connection.execute("SELECT COUNT(*) FROM community_post_reposts WHERE discussion_id=?", (discussion_id,)).fetchone()[0]
    integrations.notify_slack("community repost", discussion_id)
    return {"reposted": True, "repost_count": count}


def follow_community_member(user: Dict[str, Any], community_id: str, target_id: str, follow: bool):
    if target_id == user["id"]:
        raise ValueError("You cannot follow your own profile.")
    policy.require_social(user)
    with db() as connection:
        age = policy.age(user)
        members = connection.execute("SELECT u.id FROM community_memberships a JOIN community_memberships b ON a.community_id=b.community_id JOIN users u ON u.id=b.user_id JOIN communities c ON c.id=a.community_id WHERE a.community_id=? AND a.user_id=? AND a.status='active' AND b.user_id=? AND b.status='active' AND u.age_bracket=? AND c.age_min<=? AND c.age_max>=?", (community_id, user["id"], target_id, user.get("age_bracket", "adult"), age, age)).fetchall()
        if len(members) != 1 or not policy.can_interact(connection, user, target_id):
            raise PermissionError("Follow only learners in a community you share.")
        if follow:
            connection.execute("INSERT OR IGNORE INTO community_follows(community_id,follower_id,followed_user_id) VALUES(?,?,?)", (community_id, user["id"], target_id))
        else:
            connection.execute("DELETE FROM community_follows WHERE community_id=? AND follower_id=? AND followed_user_id=?", (community_id, user["id"], target_id))
        count = connection.execute("SELECT COUNT(*) FROM community_follows WHERE community_id=? AND followed_user_id=?", (community_id, target_id)).fetchone()[0]
    return {"following": follow, "follower_count": count}


def community_profile(user: Dict[str, Any], profile_id: str) -> Dict[str, Any]:
    if profile_id != user["id"]:
        policy.require_social(user)
    with db() as connection:
        hidden = connection.execute("SELECT 1 FROM content_moderation WHERE target_type='profile' AND target_id=?", (profile_id,)).fetchone()
        if profile_id != user["id"] and (hidden or not policy.can_interact(connection, user, profile_id)):
            raise LookupError("This learner profile is not available to you.")
        if profile_id != user["id"] and not connection.execute("""SELECT 1 FROM community_memberships a JOIN community_memberships b ON a.community_id=b.community_id JOIN users target ON target.id=b.user_id WHERE a.user_id=? AND a.status='active' AND b.user_id=? AND b.status='active' AND target.age_bracket=?""", (user["id"], profile_id, user.get("age_bracket", "adult"))).fetchone():
            raise LookupError("This learner profile is not available to you.")
        row = connection.execute("SELECT u.id,u.display_name,u.age_bracket,p.handle,p.bio FROM users u LEFT JOIN community_profiles p ON p.user_id=u.id WHERE u.id=? AND u.is_active=1", (profile_id,)).fetchone()
        if not row:
            raise LookupError("Learner profile not found.")
        profile = ensure_profile(connection, row["id"], row["display_name"])
        return {**dict(row), **profile}


def resolve_mentions(connection, user: Dict[str, Any], community_id: str, text: str) -> List[Dict[str, str]]:
    handles = set(re.findall(r"@([a-z0-9][a-z0-9-]{1,31})", text.casefold()))
    if not handles:
        return []
    result = []
    for handle in handles:
        row = connection.execute("SELECT u.id,u.display_name,p.handle FROM community_profiles p JOIN users u ON u.id=p.user_id JOIN community_memberships m ON m.user_id=u.id WHERE p.handle=? AND m.community_id=? AND m.status='active'", (handle, community_id)).fetchone()
        if row and policy.can_interact(connection, user, row["id"]):
            result.append({"user_id": row["id"], "display_name": row["display_name"], "handle": row["handle"]})
    return result


def notify_mentions(connection, mentions: List[Dict[str, str]], actor: Dict[str, Any], target_type: str, link: str) -> None:
    for mention in mentions:
        if mention["user_id"] != actor["id"]:
            tell(connection, mention["user_id"], "community_mention", "You were mentioned", actor["display_name"] + " mentioned you in a community " + target_type + ".", link)
