"""Cursor pages for lists that keep growing."""

import base64
import json
from typing import Any, Callable, Iterable, List, NamedTuple, Optional, Tuple

MAXIMUM = 100


class Page(NamedTuple):
    limit: Optional[int] = None
    cursor: str = ""


FIRST = Page()


class Listing(list):
    """One page of results. next_cursor is None on the last page."""

    next_cursor: Optional[str] = None


def _encode(position: Iterable[Any]) -> str:
    return base64.urlsafe_b64encode(json.dumps(list(position), separators=(",", ":")).encode()).decode().rstrip("=")


def _decode(cursor: str, size: int) -> List[Any]:
    try:
        position = json.loads(base64.b64decode(cursor + "=" * (-len(cursor) % 4), altchars=b"-_", validate=True))
    except (ValueError, RecursionError) as exc:
        raise ValueError("The page cursor is not valid.") from exc
    valid = isinstance(position, list) and len(position) == size and all(isinstance(item, str) or (type(item) is int and abs(item) < 2**63) for item in position)
    if not valid:
        raise ValueError("The page cursor is not valid.")
    return position


def fetch(connection, sql: str, values: Tuple, order: Tuple[str, ...], page: Page = FIRST, default: int = 50,
          descending: bool = True, build: Callable[[Any], Any] = dict) -> Listing:
    """Read one page of `sql`, which starts with SELECT.

    `order` lists SQL expressions for the sort position. The last one must be unique, so no row is skipped or repeated.
    """
    limit = max(1, min(page.limit or default, MAXIMUM))
    keys = ["_key%d" % index for index in range(len(order))]
    selected = ",".join("%s AS %s" % pair for pair in zip(order, keys, strict=True))
    direction = " DESC" if descending else ""
    where = ""
    if page.cursor:
        values = (*values, *_decode(page.cursor, len(keys)))
        where = " WHERE (%s)%s(%s)" % (",".join(keys), "<" if descending else ">", ",".join("?" * len(keys)))
    rows = connection.execute("SELECT * FROM (SELECT %s,%s)%s ORDER BY %s LIMIT ?" % (selected, sql.strip()[len("SELECT "):], where, ",".join(key + direction for key in keys)), (*values, limit + 1)).fetchall()
    result = Listing(build({name: row[name] for name in row.keys() if name not in keys}) for row in rows[:limit])
    if len(rows) > limit:
        result.next_cursor = _encode(rows[limit - 1][key] for key in keys)
    return result


def oldest_first(listing: Listing) -> Listing:
    """Show a page of newest messages in reading order. Its cursor still leads to older ones."""
    listing.reverse()
    return listing
