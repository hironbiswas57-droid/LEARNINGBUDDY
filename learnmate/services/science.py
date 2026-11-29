"""Unverified, source-attributed science datasets used by LearnMate workflows."""

import json
import re
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from ..db import db


DATA_DIR = Path(__file__).resolve().parents[1] / "data"
_BIOLOGY_IMPORT = {
    "source_dataset": "k12_biology_sql_dataset.json",
    "subject": "Biology",
    "received_records": 1000,
    "imported_records": 0,
    "excluded_records": 1000,
    "import_status": "needs_review",
    "review_note": "This file is mostly SQL schema-generation prompts and generated database blueprints, not consistently structured biology lessons. It is excluded from AI retrieval and quiz generation until reviewed and normalized.",
}


def seed_library() -> None:
    path = DATA_DIR / "science_library.json"
    materials = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    with db() as connection:
        for item in materials:
            structured = {key: item.get(key) for key in (
                "prerequisites", "key_terms", "equations", "worked_examples",
                "common_misconceptions", "check_for_understanding", "safety_notes",
            ) if item.get(key)}
            connection.execute(
                """INSERT OR IGNORE INTO learning_materials
                (id,subject,title,topic,subtopic,level,summary,explanation,structured_content,
                 source_title,source_url,source_dataset,source_record,verification_status)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (item["id"], item["subject"], item["title"], item["topic"], item["subtopic"],
                 item["level"], item["summary"], item["explanation"], json.dumps(structured, ensure_ascii=False),
                 item["source_title"], item["source_url"], item["source_dataset"], item["source_record"],
                 "dataset_unverified"),
            )
        for subject, filename in (("Physics", "physics_edu_instructions.json"), ("Chemistry", "chemistry_educational_qa.json")):
            imported = sum(1 for item in materials if item["source_dataset"] == filename)
            connection.execute(
                """INSERT INTO science_dataset_imports
                (source_dataset,subject,received_records,imported_records,excluded_records,import_status,review_note)
                VALUES(?,?,?,?,?,'ready',?) ON CONFLICT(source_dataset) DO UPDATE SET
                imported_records=excluded.imported_records, excluded_records=excluded.excluded_records,
                import_status='ready', review_note=excluded.review_note, updated_at=CURRENT_TIMESTAMP""",
                (filename, subject, 1000, imported, 1000 - imported,
                 "Structured educational records imported; each remains dataset-unverified until reviewed."),
            )
        connection.execute(
            """INSERT INTO science_dataset_imports
            (source_dataset,subject,received_records,imported_records,excluded_records,import_status,review_note)
            VALUES(:source_dataset,:subject,:received_records,:imported_records,:excluded_records,:import_status,:review_note)
            ON CONFLICT(source_dataset) DO UPDATE SET received_records=excluded.received_records,
            imported_records=excluded.imported_records,excluded_records=excluded.excluded_records,
            import_status=excluded.import_status,review_note=excluded.review_note,updated_at=CURRENT_TIMESTAMP""",
            _BIOLOGY_IMPORT,
        )


def dataset_status() -> List[Dict[str, Any]]:
    with db() as connection:
        return [dict(row) for row in connection.execute(
            "SELECT source_dataset,subject,received_records,imported_records,excluded_records,import_status,review_note FROM science_dataset_imports ORDER BY subject"
        )]


def _list_fields(row: Dict[str, Any]) -> Dict[str, Any]:
    item = dict(row)
    item["structured_content"] = json.loads(item.pop("structured_content") or "{}")
    return item


def resources(query: str = "", subject: str = "", limit: int = 40) -> List[Dict[str, Any]]:
    terms = [word for word in re.findall(r"[\w-]{3,}", query.casefold())][:8]
    clauses, values = [], []
    if subject.strip().casefold() in ("biology", "physics", "chemistry"):
        clauses.append("subject=?")
        values.append(subject.strip().title())
    if terms:
        clauses.append("(" + " OR ".join("lower(title || ' ' || topic || ' ' || subtopic || ' ' || summary) LIKE ?" for _ in terms) + ")")
        values.extend("%" + term + "%" for term in terms)
    values.append(max(1, min(int(limit), 100)))
    sql = "SELECT id,subject,title,topic,subtopic,level,summary,source_title,source_url,verification_status,source_dataset FROM learning_materials"
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY subject,topic,title LIMIT ?"
    with db() as connection:
        return [dict(row) for row in connection.execute(sql, values)]


def resource(material_id: str) -> Dict[str, Any]:
    with db() as connection:
        row = connection.execute("SELECT * FROM learning_materials WHERE id=?", (material_id,)).fetchone()
        if not row:
            raise LookupError("Science resource not found.")
        return _list_fields(row)


def retrieve(question: str, subject_hint: str = "", limit: int = 4) -> List[Dict[str, Any]]:
    terms = [word for word in re.findall(r"[a-zA-Z][a-zA-Z0-9-]{3,}", question.casefold())
             if word not in {"what", "when", "where", "which", "would", "could", "should", "about", "explain", "help", "please", "that", "this", "with", "from", "does", "your", "have", "make", "more"}]
    if not terms:
        return []
    subject = subject_hint.strip().title()
    if subject not in ("Biology", "Physics", "Chemistry"):
        match = re.search(r"\b(biology|physics|chemistry)\b", question, re.I)
        subject = match.group(1).title() if match else ""
    with db() as connection:
        rows = connection.execute("SELECT id,subject,title,topic,subtopic,level,summary,explanation,source_title,source_url,verification_status FROM learning_materials" + (" WHERE subject=?" if subject else ""), ((subject,) if subject else ())).fetchall()
    ranked = []
    for row in rows:
        item = dict(row)
        fields = [item["title"].casefold(), item["topic"].casefold(), item["subtopic"].casefold(), item["summary"].casefold()]
        score = sum((5 if term in fields[0] else 0) + (3 if term in fields[1] else 0) + (2 if term in fields[2] else 0) + (1 if term in fields[3] else 0) for term in terms)
        if score:
            ranked.append((score, item))
    ranked.sort(key=lambda pair: (-pair[0], pair[1]["title"]))
    return [item for _, item in ranked[:limit]]


def illustration(user: Optional[Dict[str, Any]], title: str, notes: str, material_id: str = "") -> Dict[str, Any]:
    title = title.strip()[:160]
    notes = notes.strip()[:10000]
    material = resource(material_id) if material_id else None
    if material:
        title = title or material["title"]
        source_text = material["explanation"]
        source_label = material["title"]
        status = material["verification_status"]
    else:
        source_text = notes
        source_label = "Learner-provided notes"
        status = "unverified"
    if not title or len(source_text) < 80:
        raise ValueError("Choose a science resource or provide a topic and at least 80 characters of notes.")
    sentences = [part.strip() for part in re.split(r"(?<=[.!?])\s+|\n+", source_text) if len(part.strip()) >= 30]
    if not sentences:
        sentences = [source_text[:180]]
    stages = [title] + sentences[:4]
    nodes = [{"id": str(index), "label": label[:160], "x": 60 + index * 220, "y": 72, "width": 190, "height": 150}
             for index, label in enumerate(stages)]
    content = {"kind": "academic_illustration", "title": title, "source_label": source_label,
               "verification_status": status, "nodes": nodes,
               "edges": [{"from": str(i), "to": str(i + 1), "label": "leads to"} for i in range(len(nodes) - 1)],
               "note": "Concept map built from source text; verify scientific claims against the cited material."}
    artifact_id = "artifact-" + uuid.uuid4().hex
    if user:
        with db() as connection:
            connection.execute("INSERT INTO generated_artifacts(id,user_id,artifact_type,title,source_kind,source_id,content,verification_status) VALUES(?,?,'tool',?,'science_dataset',?,?,?)",
                               (artifact_id, user["id"], "Illustration: " + title, material_id or None, json.dumps(content, ensure_ascii=False), status))
    return {"id": artifact_id if user else None, "title": title, "content": content, "verification_status": status, "saved": bool(user)}
