"""A daily allowance for each person, and totals that show what the AI provider is used for."""

from datetime import datetime, timezone
import logging
import sqlite3
from typing import Any, Dict, List

from ..config import settings
from ..db import db
from ..metrics import metrics
from .errors import ServiceError

log = logging.getLogger(__name__)


def _today() -> str:
    return datetime.now(timezone.utc).date().isoformat()


def take(user_id: str) -> str:
    """Use one question from today's allowance. Returns the day, so that it can be given back."""
    day = _today()
    with db(immediate=True) as connection:
        row = connection.execute("SELECT questions FROM ai_usage_people WHERE user_id=? AND day=?", (user_id, day)).fetchone()
        if row and row[0] >= settings.ai_questions_per_day:
            raise ServiceError("ai_limit", "You have used today's %d questions for the study assistant. You can ask again after midnight UTC. The library, labs, and your notes still work." % settings.ai_questions_per_day, 429)
        connection.execute("INSERT INTO ai_usage_people(user_id,day,questions) VALUES(?,?,1) ON CONFLICT(user_id,day) DO UPDATE SET questions=questions+1", (user_id, day))
    return day


def give_back(user_id: str, day: str) -> None:
    with db() as connection:
        connection.execute("UPDATE ai_usage_people SET questions=MAX(questions-1,0) WHERE user_id=? AND day=?", (user_id, day))


def record(model: str, purpose: str, failed: bool, input_tokens: int, output_tokens: int, ms: int) -> None:
    metrics.ai_call(failed)
    try:
        with db() as connection:
            connection.execute(
                """INSERT INTO ai_usage_daily(day,model,purpose,calls,failures,input_tokens,output_tokens,total_ms,slowest_ms) VALUES(?,?,?,1,?,?,?,?,?)
                   ON CONFLICT(day,model,purpose) DO UPDATE SET calls=calls+1,failures=failures+excluded.failures,input_tokens=input_tokens+excluded.input_tokens,
                   output_tokens=output_tokens+excluded.output_tokens,total_ms=total_ms+excluded.total_ms,slowest_ms=MAX(slowest_ms,excluded.slowest_ms)""",
                (_today(), model, purpose, int(failed), input_tokens, output_tokens, ms, ms))
    except (sqlite3.Error, ServiceError) as exc:
        log.warning("AI usage was not recorded (%s).", type(exc).__name__)  # Counting must never cost someone their answer.


def report(days: int = 30) -> List[Dict[str, Any]]:
    with db() as connection:
        return [{**dict(row), "average_ms": round(row["total_ms"] / row["calls"])} for row in connection.execute(
            "SELECT * FROM ai_usage_daily WHERE day>=date('now',?) ORDER BY day DESC,model,purpose", ("-%d days" % days,))]
