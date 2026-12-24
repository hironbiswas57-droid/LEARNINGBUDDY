"""Curated retrieval over the supplied, unverified mathematics examples."""

import hashlib
import json
import re
from typing import Any, Dict, List

from ..config import ROOT
from ..db import db
from . import relevance


SOURCE = "math_k12_to_college.json"
TOPICS = {
    "fractions": ("fraction", "fractions", "rational number"),
    "percentages": ("percentage", "percent", "percentages"),
    "ratios": ("ratio", "ratios", "proportion", "proportions"),
    "algebra": ("algebra", "algebraic", "linear equation", "linear equations"),
    "quadratics": ("quadratic", "quadratics", "discriminant"),
    "polynomials": ("polynomial", "polynomials"),
    "geometry": ("geometry", "geometric", "geometrical"),
    "triangles": ("triangle", "triangles", "pythagoras", "pythagorean"),
    "circles": ("circle", "circles", "circumference"),
    "mensuration": ("mensuration", "surface area", "volume"),
    "trigonometry": ("trigonometry", "trigonometric", "sine", "cosine", "tangent"),
    "calculus": ("calculus",),
    "derivatives": ("derivative", "derivatives", "differentiation", "differentiate", "product rule", "quotient rule", "chain rule", "power rule"),
    "integrals": ("integral", "integrals", "integration", "integrate"),
    "limits": ("limit", "limits", "l'hopital"),
    "matrices": ("matrix", "matrices", "determinant", "determinants"),
    "vectors": ("vector", "vectors", "dot product"),
    "probability": ("probability", "probabilities", "conditional probability"),
    "conditional probability": ("conditional probability", "bayes theorem", "bayes' theorem"),
    "statistics": ("statistics", "statistical", "variance", "standard deviation", "median"),
    "sets": ("set theory", "venn diagram", "venn diagrams"),
    "sequences": ("sequence", "sequences", "arithmetic progression", "geometric progression"),
    "functions": ("function", "functions", "domain and range"),
    "logarithms": ("logarithm", "logarithms", "logarithmic"),
    "number theory": ("number theory", "prime number", "prime numbers", "factorization", "factorisation"),
    "combinatorics": ("combinatorics", "permutation", "permutations", "combination", "combinations"),
    "complex numbers": ("complex number", "complex numbers", "imaginary number"),
    "arithmetic": ("arithmetic", "integer", "integers", "place value"),
}

STOP = set("what when where which who why how can could would should does did is are was were the a an to me you please explain tell about it its this that these those they them and then of for in on with from give find solve show example examples problem problems question answer math maths mathematics calculate calculation".split())


def _words(text: str) -> set:
    return {word for word in re.findall(r"[a-z0-9]+", text.casefold()) if len(word) > 1 and word not in STOP}


def _topics(text: str) -> set:
    normalized = " " + re.sub(r"[^a-z0-9]+", " ", text.casefold()).strip() + " "
    return {topic for topic, aliases in TOPICS.items()
            if any(" " + re.sub(r"[^a-z0-9]+", " ", alias) + " " in normalized for alias in aliases)}


def _focus_topics(text: str) -> set:
    topics = _topics(text)
    if "conditional probability" in topics:
        topics.discard("probability")
    if topics & {"derivatives", "integrals", "limits"}:
        topics.discard("calculus")
    return topics


def _focused_excerpt(content: str, topics: set, definition: bool) -> str:
    """Select a topical statement instead of passing an entire generated essay."""
    parts = [part.strip() for part in re.split(r"(?<=[.!?])\s+|\n+", content) if part.strip()]
    candidates = []
    for index, part in enumerate(parts):
        matched = topics & _focus_topics(part)
        plain = re.sub(r"[*_>#|]+", "", part).strip()
        if not matched or len(plain) < 45 or len(plain.split()) < 8 or part.lstrip().startswith(("#", "|")):
            continue
        lower = part.casefold()
        if any(phrase in lower for phrase in ("as a professor", "greetings", "you are tasked", "your task", "please analyze")):
            continue
        declarative = bool(re.search(r"\b(is|are|means|defined|refers|represents|equals|measures|denotes)\b|:\s*(?:the|a|an)\b", plain.casefold()))
        instruction = bool(re.search(r"\b(define|calculate|compute|explain|identify|describe|determine)\b", lower))
        if not declarative or instruction:
            continue
        score = 5 * len(matched) + (4 if definition and declarative else 0) - (2 if instruction else 0)
        candidates.append((score, index))
    if not candidates:
        return ""
    _, index = max(candidates, key=lambda entry: (entry[0], -entry[1]))
    selected = [parts[index]]
    if index + 1 < len(parts) and (topics & _focus_topics(parts[index + 1]) or re.search(r"[=∫∑√]|\\\\frac|\\\\int", parts[index + 1])):
        selected.append(parts[index + 1])
    return " ".join(selected)[:900]


# These also have an everyday or scientific meaning, such as the function of the kidneys.
_EVERYDAY = set("function functions sequence sequences limit limits volume vector vectors circle circles triangle triangles integral integrals integration integrate "
                "matrix matrices combination combinations proportion proportions ratio ratios derivative derivatives differentiation differentiate tangent determinant determinants "
                "integer median statistics statistical percent percentage percentages variance probability probabilities".split())
_MATHS_SETTING = re.compile(
    r"[=+^∫√%]|\d.*\d|\b(?:maths?|mathematics|solve|calculate|compute|evaluate|simplify|graphs?|plot|equations?|formulas?|area|perimeter|radius|diameter|angles?|sides?|theorem|sum|sums|domain|range|slope|"
    r"prove|proof|numbers?|algebra|add|adding|subtract|subtracting|multiply|multiplying|divide|dividing|dot|cross|scalar|unit|inverse|composite|exponential|linear|trig|right|isosceles|"
    r"equilateral|scalene|similar|congruent|arithmetic|geometric|fibonacci|converge\w*|by parts|substitution|definite|cone|cylinder|sphere|cube|cuboid|prism|pyramid|infinity|x|y|n|sin|cos|tan|log|"
    r"mean|mode|dice|roll\w*|coins?|cards?|chance|rows?|columns?|identity|eigen\w*|polynomials?|curve|differentiable|continuous|calculus|geometry|fractions?|decimals?)\b", re.I)


def is_math_question(question: str, subject_hint: str = "") -> bool:
    if subject_hint.strip().casefold() in {"math", "maths", "mathematics"} or re.search(r"\b(?:math|maths|mathematics)\b", question, re.I):
        return True
    topics = _topics(question)
    if not topics:
        return False
    # One everyday word is not enough, unless the question is about nothing else.
    clear = any(" " + re.sub(r"[^a-z0-9]+", " ", alias) + " " in " " + re.sub(r"[^a-z0-9]+", " ", question.casefold()) + " "
                for topic in topics for alias in TOPICS[topic] if alias not in _EVERYDAY)
    everyday = {word for word in relevance.words(question) if word in _EVERYDAY}
    others = [term for term in relevance.terms(question) if term not in {relevance.stem(word) for word in everyday}]
    return clear or len(topics) > 1 or not others or bool(_MATHS_SETTING.search(question))


def _chunks(text: str, size: int = 1500) -> List[str]:
    """Keep paragraph boundaries where possible and bound every context excerpt."""
    parts = [part.strip() for part in re.split(r"\n\s*\n", text) if part.strip()]
    output, current = [], ""
    for part in parts:
        while len(part) > size:
            split = part.rfind(" ", 0, size)
            split = split if split > size // 2 else size
            if current:
                output.append(current)
                current = ""
            output.append(part[:split].strip())
            part = part[split:].strip()
        if current and len(current) + len(part) + 2 > size:
            output.append(current)
            current = ""
        current = (current + "\n\n" + part).strip()
    if current:
        output.append(current)
    return [part for part in output if len(part) >= 60]


def seed_library() -> None:
    path = ROOT / "data" / SOURCE
    if not path.exists():
        return
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    with db() as connection:
        previous = connection.execute("SELECT digest FROM math_reference_imports WHERE source=?", (SOURCE,)).fetchone()
        if previous and previous["digest"] == digest:
            return
        records = json.loads(raw.decode("utf-8-sig"))
        if not isinstance(records, list):
            raise ValueError("The mathematics dataset must contain a list of examples.")
        # Chunk IDs are referenced by retrieval traces. Clear those traces on a source replacement.
        connection.execute("DELETE FROM math_reference_chunks")
        count = 0
        for record_index, record in enumerate(records):
            if not isinstance(record, dict):
                continue
            prompt = str(record.get("enhanced_prompt") or "").strip()
            completion = str(record.get("enhanced_completion") or "").strip()
            if not prompt or not completion or not _topics(prompt + " " + completion[:300]):
                continue
            for chunk_index, content in enumerate(_chunks(completion)):
                connection.execute(
                    "INSERT INTO math_reference_chunks(record_index,chunk_index,prompt,content) VALUES(?,?,?,?)",
                    (record_index, chunk_index, prompt[:1200], content),
                )
                count += 1
        connection.execute(
            """INSERT INTO math_reference_imports(source,digest,records,chunks) VALUES(?,?,?,?)
               ON CONFLICT(source) DO UPDATE SET digest=excluded.digest,records=excluded.records,
               chunks=excluded.chunks,imported_at=CURRENT_TIMESTAMP""",
            (SOURCE, digest, len(records), count),
        )


def status() -> Dict[str, Any]:
    with db() as connection:
        row = connection.execute("SELECT source,records,chunks,imported_at FROM math_reference_imports WHERE source=?", (SOURCE,)).fetchone()
        return {"subject": "Mathematics", "source_dataset": SOURCE, "import_status": "ready" if row else "missing",
                "received_records": row["records"] if row else 0, "imported_chunks": row["chunks"] if row else 0,
                "review_note": "Generated examples are unverified reference material.", "updated_at": row["imported_at"] if row else None}


def retrieve(question: str, limit: int = 3) -> List[Dict[str, Any]]:
    topics = _focus_topics(question)
    if not topics:
        return []
    words = _words(question)
    aliases = {alias for topic in topics for alias in TOPICS[topic]}
    terms = sorted(words | {word for alias in aliases for word in _words(alias)})[:48]
    if not terms:
        return []
    query = " OR ".join('"' + term + '"' for term in terms)
    with db() as connection:
        rows = connection.execute(
            """SELECT c.id,c.record_index,c.chunk_index,c.prompt,c.content
               FROM math_reference_fts JOIN math_reference_chunks c ON c.id=math_reference_fts.rowid
               WHERE math_reference_fts MATCH ? ORDER BY bm25(math_reference_fts, 4.0, 1.0) LIMIT 120""",
            (query,),
        ).fetchall()
    ranked = []
    for row in rows:
        prompt_topics, content_topics = _topics(row["prompt"]), _focus_topics(row["content"])
        matched = topics & content_topics
        if not matched:
            continue
        excerpt = _focused_excerpt(row["content"], topics, bool(re.search(r"\b(what is|what are|define|definition|meaning)\b", question, re.I)))
        if not excerpt:
            continue
        # Require topic overlap in the actual excerpt, then prefer matching question wording.
        score = 5 * len(matched) + 2 * len(topics & prompt_topics) + len(words & _words(row["content"]))
        score += min(4, len(words & _words(row["prompt"])))
        score += 2 * len(words & _words(excerpt))
        ranked.append((score, {**dict(row), "content": excerpt}))
    ranked.sort(key=lambda pair: (-pair[0], pair[1]["record_index"], pair[1]["chunk_index"]))
    results, seen = [], set()
    for score, item in ranked:
        if item["record_index"] in seen:
            continue
        seen.add(item["record_index"])
        results.append({**item, "_retrieval_score": score})
        if len(results) >= max(1, min(limit, 5)):
            break
    return results
