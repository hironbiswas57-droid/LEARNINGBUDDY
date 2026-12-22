"""Teaching patterns from bundled examples and bounded answer-quality feedback."""

import hashlib
import json
import re
from collections import Counter, defaultdict
from typing import Any, Dict

from ..config import ROOT
from ..db import db
from . import maths, science

SOURCE = "academic_stem_tutoring_qa.json"
ISSUES = {
    "relevance": "Answer the exact question first and omit unrelated subjects.",
    "accuracy": "Check each factual claim and calculation. State uncertainty where evidence is incomplete.",
    "notation": "Define symbols and units, and check that equations are consistent.",
    "clarity": "Use plain language and explain unfamiliar terms before using them.",
    "assumptions": "State the conditions and assumptions needed for the result.",
    "depth": "Match the requested depth and include a useful example when appropriate.",
    "other": "Keep the explanation focused and check that it answers the question.",
}
INTENTS = {
    "calculation": r"\b(calculate|compute|evaluate|solve|find the value|how much)\b",
    "derivation": r"\b(derive|derivation|prove|proof|show that)\b",
    "comparison": r"\b(compare|contrast|difference|differentiate between|versus|vs)\b",
    "application": r"\b(application|applications|apply|real.world|use case|example)\b",
    "definition": r"\b(what is|what are|define|definition|meaning of)\b",
    "explanation": r"\b(explain|why|how|describe|understand)\b",
}
FEATURES = {
    "definition": r"(?im)^\s*#{1,5}\s*(?:definition|core idea|concept|overview)\b",
    "steps": r"(?im)^\s*(?:\d+[.)]\s|#{1,5}\s*(?:steps|derivation|solution|working))",
    "notation": r"\$[^$\n]+\$|\\(?:frac|int|sum|sqrt|times|begin)",
    "example": r"(?i)\b(?:for example|worked example|example|for instance)\b",
    "assumptions": r"(?i)\b(?:assume|assumptions|conditions|given that)\b",
    "takeaway": r"(?im)^\s*#{1,5}\s*(?:conclusion|summary|takeaway|key takeaway)\b",
    "check": r"(?i)\b(?:check your understanding|try this|practice question|common mistake|pitfall)\b",
}
INTENT_GUIDANCE = {
    "calculation": "Identify the given values and the unknown. Show the relationship, substitution and result, checking units and arithmetic.",
    "derivation": "State assumptions and explain why each step follows. Use consistent notation and check the final result.",
    "comparison": "Compare the concepts on the same basis and explain the meaningful difference with an example if useful.",
    "application": "Connect the principle to one concrete example and explain why it applies.",
    "definition": "Give a precise definition first, then explain its significance and one relevant example when helpful.",
    "explanation": "Explain the mechanism in a logical sequence, then connect it to the learner's question.",
    "general": "Answer the specific question directly and add only context that improves understanding.",
}


def intent(question: str) -> str:
    return next((name for name, pattern in INTENTS.items() if re.search(pattern, question, re.I)), "general")


def subject(question: str, hint: str = "") -> str:
    if hint.strip().casefold() in {"math", "maths", "mathematics"}:
        return "Mathematics"
    plan = science.intent_plan(question, hint)
    if plan["primary_subject"]:
        return plan["primary_subject"]
    return "Mathematics" if maths.is_math_question(question, hint) else "General"


def seed_library() -> None:
    path = ROOT / "data" / SOURCE
    if not path.exists():
        return
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    with db() as connection:
        previous = connection.execute("SELECT digest FROM stem_guide_imports WHERE source=?", (SOURCE,)).fetchone()
        if previous and previous["digest"] == digest:
            return
        records = json.loads(raw.decode("utf-8-sig"))
        if not isinstance(records, list):
            raise ValueError("The STEM tutoring guide must contain a list of examples.")
        profiles = defaultdict(Counter)
        totals = Counter()
        count = 0
        for record in records:
            if not isinstance(record, dict):
                continue
            question = record.get("enhanced_prompt")
            answer = record.get("enhanced_completion")
            if not isinstance(question, str) or not isinstance(answer, str) or not question.strip() or not answer.strip():
                continue
            area, task = subject(question), intent(question)
            flags = [name for name, pattern in FEATURES.items() if re.search(pattern, answer)]
            for key in ((area, task), ("All", task)):
                totals[key] += 1
                profiles[key].update(flags)
            count += 1
        connection.execute("DELETE FROM stem_guide_profiles")
        connection.executemany(
            "INSERT INTO stem_guide_profiles(subject,intent,examples,feature_counts) VALUES(?,?,?,?)",
            [(area, task, total, json.dumps(profiles[(area, task)])) for (area, task), total in totals.items()],
        )
        connection.execute(
            """INSERT INTO stem_guide_imports(source,digest,records) VALUES(?,?,?)
               ON CONFLICT(source) DO UPDATE SET digest=excluded.digest,records=excluded.records,imported_at=CURRENT_TIMESTAMP""",
            (SOURCE, digest, count),
        )


def status() -> Dict[str, Any]:
    with db() as connection:
        row = connection.execute("SELECT records,imported_at FROM stem_guide_imports WHERE source=?", (SOURCE,)).fetchone()
    return {"subject": "STEM teaching guide", "source_dataset": SOURCE, "import_status": "ready" if row else "missing",
            "received_records": row["records"] if row else 0, "review_note": "Only structural patterns are used. Examples are not verified facts.",
            "updated_at": row["imported_at"] if row else None}


def issue_from_reason(reason: str) -> str:
    text = reason.casefold()
    for issue, pattern in (
        ("relevance", r"off.topic|irrelevant|question|does not answer|misses"),
        ("notation", r"unit|symbol|notation|dimension|equation"),
        ("assumptions", r"assum|condition|premise"),
        ("accuracy", r"incorrect|error|fact|calculat|arithmetic|wrong|unsupported"),
        ("clarity", r"unclear|confus|vague|terminology"),
    ):
        if re.search(pattern, text):
            return issue
    return "other"


def guidance(question: str, area: str = "") -> str:
    area = area or subject(question)
    task = intent(question)
    lines = [INTENT_GUIDANCE[task]]
    with db() as connection:
        profile = connection.execute(
            "SELECT examples,feature_counts FROM stem_guide_profiles WHERE subject=? AND intent=?", (area, task)
        ).fetchone()
        if not profile or profile["examples"] < 5:
            profile = connection.execute(
                "SELECT examples,feature_counts FROM stem_guide_profiles WHERE subject='All' AND intent=?", (task,)
            ).fetchone()
        if profile and profile["examples"] >= 5:
            counts = json.loads(profile["feature_counts"])
            for feature, _ in sorted(counts.items(), key=lambda pair: (-pair[1], pair[0]))[:3]:
                if counts[feature] >= profile["examples"] * 0.25:
                    hints = {
                        "definition": "Define unfamiliar terms before using them.",
                        "steps": "Show intermediate steps when they help the learner follow the reasoning.",
                        "notation": "Use standard notation where useful and define each symbol.",
                        "example": "Use one relevant example if it clarifies the concept.",
                        "assumptions": "Make relevant assumptions explicit.",
                        "takeaway": "End with a brief takeaway if the explanation is long.",
                        "check": "Offer a short understanding check when helpful.",
                    }
                    if feature in hints:
                        lines.append(hints[feature])
        issues = connection.execute(
            """SELECT issue,COUNT(*) AS n FROM ai_answer_quality_events
               WHERE subject=? AND intent=? AND created_at>=datetime('now','-60 days')
               GROUP BY issue HAVING COUNT(*)>=2 ORDER BY n DESC,issue LIMIT 2""", (area, task)
        ).fetchall()
        lines.extend(ISSUES[row["issue"]] for row in issues if row["issue"] in ISSUES)
    return " ".join(dict.fromkeys(lines))


def record_review_issue(connection, message_id: str, area: str, question: str, reason: str) -> None:
    connection.execute(
        """INSERT OR REPLACE INTO ai_answer_quality_events(message_id,origin,reporter_id,subject,intent,issue)
           VALUES(?,'reviewer','',?,?,?)""",
        (message_id, area or subject(question), intent(question), issue_from_reason(reason)),
    )


def record_feedback(user: Dict[str, Any], message_id: str, issue: str) -> Dict[str, Any]:
    if issue not in ISSUES:
        raise ValueError("Choose a valid answer issue.")
    with db() as connection:
        row = connection.execute(
            """SELECT q.subject_filter,q.query_text FROM ai_retrieval_queries q
               JOIN ai_conversations c ON c.id=q.conversation_id
               WHERE q.assistant_message_id=? AND c.user_id=?""", (message_id, user["id"])
        ).fetchone()
        if not row:
            raise LookupError("Tutor answer not found.")
        connection.execute(
            """INSERT INTO ai_answer_quality_events(message_id,origin,reporter_id,subject,intent,issue)
               VALUES(?,'learner',?,?,?,?) ON CONFLICT(message_id,origin,reporter_id) DO UPDATE SET
               issue=excluded.issue,created_at=CURRENT_TIMESTAMP""",
            (message_id, user["id"], row["subject_filter"] or subject(row["query_text"]), intent(row["query_text"]), issue),
        )
    return {"saved": True, "issue": issue}
