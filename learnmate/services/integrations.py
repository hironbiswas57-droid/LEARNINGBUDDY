"""Optional, privacy-minimizing adapters for Tally, Slack, Airtable, and Vapi."""

import hashlib
import hmac
import json
import logging
import re
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

from ..config import settings
from . import outbox, storage

log = logging.getLogger(__name__)


def public_config():
    """Only return browser-safe integration settings. Never expose tokens or webhook URLs."""
    tally_url = settings.tally_form_url.strip()
    if not re.fullmatch(r"https://(?:www\.)?tally\.so/(?:r|forms)/[A-Za-z0-9_-]+/?", tally_url):
        tally_url = ""
    return {
        "tally_form_url": tally_url,
        "airtable_enabled": bool(settings.airtable_pat and settings.airtable_base_id),
        "vapi_enabled": bool(settings.vapi_public_key and settings.vapi_assistant_id),
        "vapi_public_key": settings.vapi_public_key if settings.vapi_assistant_id else "",
        "vapi_assistant_id": settings.vapi_assistant_id if settings.vapi_public_key else "",
    }


def verify_tally_signature(raw_body: bytes, signature: str, payload=None) -> bool:
    secret = settings.tally_signing_secret
    if not secret or not signature:
        return False
    candidates = [raw_body]
    if payload is not None:
        candidates.append(json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
    for body in candidates:
        expected = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).digest()
        if hmac.compare_digest(signature.strip(), __import__("base64").b64encode(expected).decode("ascii")):
            return True
    return False


def _post_json(url: str, payload: dict, headers=None) -> bool:
    request = Request(url, data=json.dumps(payload, ensure_ascii=False).encode("utf-8"), headers={"Content-Type": "application/json", **(headers or {})}, method="POST")
    try:
        with urlopen(request, timeout=3) as response:
            return 200 <= response.status < 300
    except (HTTPError, URLError, TimeoutError, OSError, ValueError) as exc:
        # Do not log payloads, credentials, or provider responses.
        log.warning("Optional integration delivery failed (%s).", type(exc).__name__)
        return False


def notify_slack(event_type: str, record_id: str, summary: str = "") -> None:
    url = settings.slack_feedback_webhook.strip()
    if not url.startswith("https://hooks.slack.com/services/"):
        return
    # Review text, account details, and uploaded content are intentionally excluded.
    safe_summary = re.sub(r"[^A-Za-z0-9 .,:'()/_-]", "", summary)[:100]
    outbox.add("slack", {"text": "LearnMate · %s · %s%s" % (event_type[:40], record_id[:48], (" · " + safe_summary) if safe_summary else "")})


def sync_airtable(table: str, fields: dict) -> None:
    if settings.airtable_pat and re.fullmatch(r"app[A-Za-z0-9]+", settings.airtable_base_id):
        outbox.add("airtable", {"table": table, "fields": fields})


def _send_airtable(payload: dict) -> bool:
    url = "https://api.airtable.com/v0/%s/%s" % (settings.airtable_base_id, quote(payload["table"], safe=""))
    return _post_json(url, {"records": [{"fields": payload["fields"]}]}, {"Authorization": "Bearer " + settings.airtable_pat})


# Addresses and tokens are read from settings at delivery time, so none are stored in the queue.
SENDERS = {"slack": lambda payload: _post_json(settings.slack_feedback_webhook.strip(), payload), "airtable": _send_airtable, storage.REMOVAL: storage.remove_copy}


def sync_feedback(feedback_id: str, category: str, rating: int, message: str, source: str) -> None:
    sync_airtable(settings.airtable_feedback_table, {
        "LearnMate ID": feedback_id, "Category": category, "Rating": rating,
        "Message": message[:2000], "Source": source, "Status": "new",
    })


def sync_upload_index(document_id: str, title: str, subject: str, tags: list, topics: list, pages: int) -> None:
    # The index is metadata only. The PDF and extracted text remain in the learner vault.
    sync_airtable(settings.airtable_upload_table, {
        "LearnMate ID": document_id, "Title": title[:180], "Subject": subject[:80],
        "Tags": ", ".join(tags[:20]), "Topics": ", ".join(topics[:12]),
        "Pages": pages, "Status": "pending human review",
    })
