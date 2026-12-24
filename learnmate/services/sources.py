"""Keep reference text apart from instructions, and keep only citations that hold up."""

import html
import re
from typing import Dict, List, Tuple

from .relevance import present, terms

_MARKER = re.compile(r"\s?\[((?:[RP]\d+)(?:\s*[,;]\s*[RP]\d+)*)\]")


def block(ref: str, title: str, text: str) -> str:
    """Wrap a source so that nothing inside it can close the wrapper or look like another part of the request."""
    return '<source id="%s" title="%s">\n%s\n</source>' % (ref, html.escape(title[:200]), html.escape(text, quote=False))


def check_citations(answer: str, sources: Dict[str, str]) -> Tuple[str, List[str]]:
    """Remove web addresses and unsupported citations. Returns the text and the sources it really cites."""
    answer = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", answer)
    answer = re.sub(r"\[([^\]]+)\]\(\s*(?:https?:|www\.|//)[^)]*\)", r"\1", answer)
    answer = re.sub(r"\s?<?(?:https?://|www\.)[^\s<>)]+>?", "", answer)
    used: List[str] = []

    def keep(match) -> str:
        before = re.split(r"(?<=[.!?])\s+|\n", answer[:match.start()])
        claim = next((part for part in reversed(before) if terms(_MARKER.sub("", part))), "")
        wanted = terms(_MARKER.sub("", claim))
        good = [ref for ref in re.findall(r"[RP]\d+", match.group(1)) if ref in sources and len(present(wanted, sources[ref])) >= min(2, len(wanted))]
        used.extend(ref for ref in good if ref not in used)
        return match.group(0)[:match.group(0).index("[")] + "".join("[%s]" % ref for ref in good) if good else ""

    return _MARKER.sub(keep, answer).strip(), used
