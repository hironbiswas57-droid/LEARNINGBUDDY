"""Sends queued messages to outside services in the background, with a limited number of retries."""

import json
import logging
import threading
import time
from typing import Any, Callable, Dict, Optional
import uuid

from ..db import db

log = logging.getLogger(__name__)
MAX_ATTEMPTS = 5
LONGEST_WAIT_SECONDS = 6 * 3600
PERSISTENT = {"file_removal": 60}  # Someone asked for this data to go, so keep trying for about two weeks.
LEASE_SECONDS = 60  # Another worker may take over a delivery that has not finished by then.
KEEP_FAILED_SECONDS = 7 * 86400


def add(kind: str, payload: Dict[str, Any], connection: Any = None, after_seconds: int = 0) -> None:
    """Queue a delivery. Pass a connection to save it together with the change that causes it."""
    if connection is None:
        with db() as own:
            return add(kind, payload, own, after_seconds)
    connection.execute("INSERT INTO outbox(id,kind,payload,next_attempt_at) VALUES(?,?,?,?)", (str(uuid.uuid4()), kind, json.dumps(payload, ensure_ascii=False), int(time.time()) + after_seconds))
    return None


def deliver_next(senders: Dict[str, Callable[[Dict[str, Any]], bool]], now: Optional[int] = None) -> bool:
    """Try one due delivery. Returns False when nothing is due."""
    now = int(time.time()) if now is None else now
    with db(immediate=True) as connection:
        row = connection.execute("SELECT id,kind,payload,attempts FROM outbox WHERE failed_at IS NULL AND next_attempt_at<=? ORDER BY next_attempt_at LIMIT 1", (now,)).fetchone()
        if not row:
            connection.execute("DELETE FROM outbox WHERE failed_at<?", (now - KEEP_FAILED_SECONDS,))
            return False
        connection.execute("UPDATE outbox SET attempts=attempts+1,next_attempt_at=? WHERE id=?", (now + LEASE_SECONDS, row["id"]))
    try:
        sent = senders[row["kind"]](json.loads(row["payload"]))
    except Exception as exc:
        log.warning("Delivery %s raised %s.", row["id"], type(exc).__name__)
        sent = False
    attempts = row["attempts"] + 1
    with db() as connection:
        if sent:
            connection.execute("DELETE FROM outbox WHERE id=?", (row["id"],))
        elif attempts >= PERSISTENT.get(row["kind"], MAX_ATTEMPTS):
            log.error("Delivery %s (%s) failed %d times and was stopped.", row["id"], row["kind"], attempts)
            connection.execute("UPDATE outbox SET failed_at=? WHERE id=?", (now, row["id"]))
        else:
            connection.execute("UPDATE outbox SET next_attempt_at=? WHERE id=?", (now + min(LONGEST_WAIT_SECONDS, 30 * 4 ** (attempts - 1)), row["id"]))
    return True


class Worker:
    def __init__(self, senders: Dict[str, Callable[[Dict[str, Any]], bool]], every: float = 5, hourly: Callable[[], Any] = lambda: None):
        self._hourly, self._hourly_due = hourly, 0.0
        self._senders, self._every, self._stopping = senders, every, threading.Event()
        self._thread = threading.Thread(target=self._run, name="outbox", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stopping.set()
        self._thread.join(timeout=5)

    def _run(self) -> None:
        while not self._stopping.wait(self._every):
            try:
                while not self._stopping.is_set() and deliver_next(self._senders):
                    pass
                if time.monotonic() >= self._hourly_due:
                    self._hourly_due = time.monotonic() + 3600
                    self._hourly()
            except Exception as exc:
                log.error("Background work failed: %s.", type(exc).__name__)
