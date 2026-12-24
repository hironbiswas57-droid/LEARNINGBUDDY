"""Input checks shared by services."""

from datetime import date, datetime, timezone
from typing import Any, Optional
from zoneinfo import ZoneInfo


def integer(value: Any, name: str, minimum: int, maximum: int, clamp: bool = False) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        raise ValueError(name + " must be a whole number.")
    try:
        number = int(value)
    except ValueError as exc:
        raise ValueError(name + " must be a whole number.") from exc
    if clamp:
        return max(minimum, min(number, maximum))
    if not minimum <= number <= maximum:
        raise ValueError("%s must be between %d and %d." % (name, minimum, maximum))
    return number


def iso_date(value: Any, name: str) -> str:
    try:
        parsed = date.fromisoformat(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(name + " must be a date such as 2026-01-31.") from exc
    return parsed.isoformat()


def today_in(timezone_name: Optional[str]) -> date:
    """Today's date where the learner is, falling back to UTC for an unknown zone."""
    zone: Any = timezone.utc
    if timezone_name and len(timezone_name) <= 64:
        try:
            zone = ZoneInfo(timezone_name)
        except (KeyError, ValueError, OSError):
            pass
    return datetime.now(zone).date()
