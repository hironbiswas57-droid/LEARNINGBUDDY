"""Decide whether a text is really about a question, by comparing their meaningful words."""

import math
import re
from typing import Callable, Dict, Iterable, List

_STOP = set("""a about actually after all also am an and any are as at be been before being best between but by can could did differ difference
different do does doing done each etc example examples explain explanation find for from get give had happen happens has have having help her him his how i
if in into is it its just know learn let like list main make mean meaning means me more most much must my need of on or other our please
question really same say she should show so some state such summarise summarize summary take tell than that the their them then there
these they thing things this those to too under understand up us use used using very want was way we were what what's when where which
while who whom whose why will with work works would write wrote you your describe define definition discuss compare contrast term""".split())


def stem(word: str) -> str:
    """Reduce a word to the part its common forms share. Deliberately light, so unrelated words stay apart."""
    word = re.sub(r"'s?$", "", word)
    if len(word) > 4 and word.endswith("ies"):
        word = word[:-3] + "y"
    elif len(word) > 4 and re.search(r"(?:ss|x|z|ch|sh)es$", word):
        word = word[:-2]
    elif len(word) > 3 and word.endswith("s") and not word.endswith(("ss", "us", "is")):
        word = word[:-1]
    if len(word) > 7:
        word = re.sub(r"(?<=[lntr])is(e|ed|ing|ation)$", r"iz\1", word)  # neutralise and neutralize
    for ending in ("ing", "ed"):
        if word.endswith(ending) and len(word) - len(ending) >= 4:
            word = word[:-len(ending)]
            break
    return word[:-1] if len(word) > 5 and word.endswith("e") else word


def words(text: str) -> List[str]:
    return re.findall(r"[a-z0-9]+(?:'[a-z]+)?", text.casefold().replace("\u2019", "'"))


def terms(text: str) -> List[str]:
    """The meaningful words of a question, without repeats."""
    found = (stem(word) for word in words(text) if word not in _STOP and (len(word) > 2 or re.fullmatch(r"ph|[a-z]+\d|dc|ac|uv", word)))
    return list(dict.fromkeys(found))


def matches(term: str, word: str) -> bool:
    return word.startswith(term) and (len(term) >= 7 or len(word) - len(term) <= (3 if len(term) > 3 else 1))


def present(wanted: Iterable[str], text: str) -> set:
    vocabulary = set(words(text))
    vocabulary |= {stem(word) for word in vocabulary}
    return {term for term in wanted if any(matches(term, word) for word in vocabulary)}


def rarity(wanted: Iterable[str], count: Callable[[str], int], total: int) -> Dict[str, float]:
    """Weigh each word by how few texts contain it. A word no text contains weighs most, because nothing here covers it."""
    return {term: math.log((total + 1) / (min(count(term), total) + 1)) + 0.1 for term in wanted}


def covered(weights: Dict[str, float], strong: str, weak: str = "") -> float:
    """How much of the question a text covers, from 0 to 1. Words found only in the weak part count for less."""
    central = present(weights, strong)
    passing = present(set(weights) - central, weak) if weak else set()
    return (sum(weights[term] for term in central) + 0.4 * sum(weights[term] for term in passing)) / (sum(weights.values()) or 1)
