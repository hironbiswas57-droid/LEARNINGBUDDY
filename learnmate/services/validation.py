"""Input checks shared by services."""

import json
from datetime import date, datetime, timezone
from typing import Any, Dict, Optional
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


def today_in(timezone_name: Optional[str], moment: Optional[datetime] = None) -> date:
    """Today's date where the learner is, or the date there at a moment. An unknown zone counts as UTC."""
    zone: Any = timezone.utc
    if timezone_name and len(timezone_name) <= 64:
        try:
            zone = ZoneInfo(timezone_name)
        except (KeyError, ValueError, OSError):
            pass
    return (moment or datetime.now(timezone.utc)).astimezone(zone).date()


def json_fields(row: Dict[str, Any], fields: tuple) -> Dict[str, Any]:
    item = dict(row)
    for field in fields:
        item[field] = json.loads(item.get(field) or "[]")
    return item
