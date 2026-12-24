"""One place that decides who can see, contact, or share content with whom."""

import re
import unicodedata
from typing import Any, Dict, Optional, Tuple

from .errors import ServiceError


REPRESENTATIVE_AGE = {"toddler": 5, "child": 10, "teen": 16, "adult": 25}


def age(user: Dict[str, Any]) -> int:
    return REPRESENTATIVE_AGE.get(user.get("age_bracket", ""), 5)


def audience(user: Dict[str, Any]) -> str:
    return str(user.get("age_bracket", ""))


def require_social(user: Dict[str, Any]) -> None:
    if not user.get("age_confirmed"):
        raise ServiceError("age_confirmation_required", "Confirm your age group before using community features.", 403)
    if audience(user) not in ("teen", "adult"):
        raise ServiceError("forbidden", "Community features are not available for this age group.", 403)
    if user.get("social_suspended"):
        raise ServiceError("social_suspended", "A moderator has paused your access to community features. You can still use your learning tools.", 403)


def can_browse(user: Optional[Dict[str, Any]]) -> bool:
    """Whether listings can be personalised. Everyone else sees the guest view."""
    return bool(user and user.get("age_confirmed") and audience(user) in ("teen", "adult"))


def visible_author(user: Dict[str, Any], alias: str = "u") -> Tuple[str, Tuple[str, str, str]]:
    """SQL condition for authors this person may see, with its parameters."""
    sql = (
        " {a}.age_confirmed=1 AND {a}.age_bracket=? AND NOT EXISTS(SELECT 1 FROM user_blocks ub "
        "WHERE (ub.blocker_id=? AND ub.blocked_id={a}.id) OR (ub.blocker_id={a}.id AND ub.blocked_id=?)) "
    ).format(a=alias)
    return sql, (audience(user), user["id"], user["id"])


def not_hidden(target_type: str, column: str) -> str:
    return " NOT EXISTS(SELECT 1 FROM content_moderation cm WHERE cm.target_type='%s' AND cm.target_id=%s) " % (target_type, column)


def can_interact(connection, user: Dict[str, Any], other_id: str) -> bool:
    if other_id == user["id"]:
        return True
    condition, values = visible_author(user)
    return bool(connection.execute("SELECT 1 FROM users u WHERE u.id=? AND u.is_active=1 AND" + condition, (other_id,) + values).fetchone())


def is_member(connection, user: Dict[str, Any], community_id: str) -> bool:
    return bool(connection.execute(
        "SELECT 1 FROM community_memberships m JOIN communities c ON c.id=m.community_id "
        "WHERE m.community_id=? AND m.user_id=? AND m.status='active' AND c.age_min<=? AND c.age_max>=?",
        (community_id, user["id"], age(user), age(user)),
    ).fetchone())


_EMAIL = re.compile(r"[\w.+-]+\s?(?:@|\(at\)|\[at\])\s?[\w-]+\s?(?:\.|\(dot\)|\[dot\])\s?[a-z]{2,}", re.I)
_PHONE = re.compile(
    r"(?<![\w.])\+\d{1,3}[\s().-]?\d(?:[\s().-]?\d){7,12}(?![\w.])"      # +91 98765 43210
    r"|(?<![\d.])\(?\d{3}\)?[\s.-]\d{3}[\s.-]\d{4}(?![\d.])"             # (555) 123-4567
    r"|(?<![\d.])0?[6-9]\d{4}[\s-]\d{5}(?![\d.])"                        # 98765 43210
)
_PHONE_REQUEST = re.compile(r"\b(?:call|text|ring|phone|mobile|number|whatsapp|msg|message)\b\D{0,25}\d(?:[\s-]?\d){8,12}\b", re.I)
_PLATFORM = r"(?:instagram|insta|snapchat|snap|whatsapp|telegram|discord|tiktok|facebook|messenger|kik|wechat|signal)"
_HANDLE = re.compile(
    r"\b(?:my|add me on|find me on|dm me on|message me on|follow me on|text me on|hit me up on|what'?s your|your)\s+" + _PLATFORM + r"\b"
    r"|\b(?:instagram|insta|snapchat|telegram|discord|tiktok|kik)\s*(?::|=|@|\bis\b)\s*@?[\w.]{3,}"
    r"|\b(?:discord\.gg|discord\.com/invite|t\.me|wa\.me|instagram\.com|snapchat\.com|facebook\.com|m\.me|tiktok\.com)/\S+", re.I)
_UNSAFE = re.compile(
    r"\b(?:kill|hurt|harm)\s+(?:your|ur)\s*self\b|\bkys\b"
    r"|\b(?:send|share|trade|want)\s+(?:me\s+)?(?:your\s+|some\s+|ur\s+)?(?:nudes?|naked|sexy)\b|\bnudes\b"
    r"|\b(?:where do you live|what(?:'s| is) your (?:home )?address|meet (?:me|up) (?:alone|in person|irl)|don'?t tell (?:your|ur) (?:parents|mom|mum|dad|teacher))\b", re.I)


def check_text(user: Dict[str, Any], *texts: str) -> None:
    """Keep contact details and clearly unsafe requests out of teen spaces."""
    if audience(user) != "teen":
        return
    for text in texts:
        value = unicodedata.normalize("NFKC", str(text or ""))
        value = "".join(char for char in value if unicodedata.category(char) != "Cf").replace("\u2019", "'")
        if _UNSAFE.search(value):
            raise ServiceError("unsafe_content", "This cannot be posted because it may put someone at risk. If you or a friend feel unsafe, talk to an adult you trust.", 422)
        if any(pattern.search(value) for pattern in (_EMAIL, _PHONE, _PHONE_REQUEST, _HANDLE)):
            raise ServiceError("contact_details", "For your safety, leave out phone numbers, email addresses, and social accounts. You can keep talking here.", 422)
