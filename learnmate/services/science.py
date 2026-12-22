"""Unverified, source-attributed science datasets used by LearnMate workflows."""

import json
import re
import sqlite3
import time
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

from ..config import ROOT
from ..db import db


DATA_DIR = ROOT / "data"
_BIOLOGY_IMPORT = {
    "source_dataset": "k12_biology_sql_dataset.json",
    "subject": "Biology",
    "received_records": 1000,
    "imported_records": 0,
    "excluded_records": 1000,
    "import_status": "needs_review",
    "review_note": "This file is mostly SQL schema-generation prompts and generated database blueprints, not consistently structured biology lessons. It is excluded from AI retrieval and quiz generation until reviewed and normalized.",
}

_SUBJECT_CUES = {
    "Biology": ("biology", "biological", "living", "organism", "cell", "cellular", "enzyme", "metabolism", "metabolic", "photosynthesis", "photosynthetic", "respiration", "homeostasis", "dna", "gene", "nervous system", "immune", "digestion", "reproduction", "inheritance", "stimulus", "response", "reflex", "evolution", "ecology", "body", "tissue", "organ"),
    "Chemistry": ("chemistry", "chemical", "reaction", "reactant", "product", "molecule", "atom", "electron", "bond", "ionic", "covalent", "acid", "base", "ph", "catalyst", "oxidation", "reduction", "equation", "concentration", "dissolve", "solution", "mixture", "element", "compound", "equilibrium", "stoichiometry"),
    "Physics": ("physics", "physical", "quantum", "mechanics", "thermodynamics", "entropy", "relativity", "optics", "force", "motion", "energy", "kinetic", "potential", "light", "heat", "pressure", "electricity", "electric", "electromagnetism", "wave", "current", "voltage", "mass", "acceleration", "gravity", "momentum", "field", "particle"),
}


def intent_plan(question: str, subject_hint: str = "") -> Dict[str, Any]:
    """Rank subject significance and return only plausible cross-topic links."""
    text = " " + re.sub(r"[^a-z0-9]+", " ", question.casefold()).strip() + " "
    scores = {subject: sum(1 for cue in cues if " " + cue + " " in text) for subject, cues in _SUBJECT_CUES.items()}
    hinted = subject_hint.strip().title()
    excluded = set()
    for subject in scores:
        name = subject.casefold()
        if re.search(r"\b(?:no|not|without|unrelated|irrelevant)\b.{0,55}\b(?:relation|relationship|connection|link)\b.{0,30}\b" + name + r"\b|\b" + name + r"\b.{0,45}\b(?:has no|is not|is unrelated|is irrelevant)\b.{0,20}\b(?:relation|relationship|connection|link)\b", text):
            excluded.add(subject)
            scores[subject] = 0
    biology_markers = ("biological basis", "biological significance", "photosynthesis", "respiration", "enzyme", "metabolism", "metabolic", "digestion", "nervous system", "immune", "living system", "tissue", "organ")
    biological_process = "Biology" not in excluded and any(" " + cue + " " in text for cue in biology_markers)
    if "Biology" not in excluded and (" cell " in text or " cellular " in text or " organism " in text) and not (" quantum " in text or " mechanics " in text):
        biological_process = True
    relation_requested = any(term in text for term in ("connect", "connection", "relate", "relation", "relationship", "interact", "affect", "significance", "mechanism"))
    biology_excluded = bool(re.search(r"\b(?:no|not|without|unrelated|irrelevant)\b.{0,35}\b(?:biology|biological|living)\b|\b(?:biology|biological|living)\b.{0,35}\b(?:no|not|unrelated|irrelevant)\b", text))
    if hinted in scores:
        primary = hinted
    elif biological_process:
        primary = "Biology"
    elif max(scores.values()) > 0:
        primary = max(scores, key=lambda name: (scores[name], ("Biology", "Chemistry", "Physics").index(name)))
    else:
        primary = ""

    # Explain the most relevant subject first. Add a connection only when the
    # question gives evidence that the second subject helps explain the process.
    related = []
    if biological_process:
        if scores["Chemistry"] > 0 or any(term in text for term in ("photosynthesis", "respiration", "enzyme", "metabolism", "metabolic", "reaction", "digestion")):
            related.append("Chemistry")
        if scores["Physics"] > 0 or any(term in text for term in ("energy", "light", "heat", "electric", "movement", "pressure")):
            related.append("Physics")
    else:
        if primary == "Chemistry" and scores["Physics"] > 0:
            related.append("Physics")
        elif primary == "Physics" and scores["Chemistry"] > 0:
            related.append("Chemistry")
        if relation_requested and not biology_excluded and scores["Biology"] > 0:
            related.append("Biology")

    if primary in related:
        related.remove(primary)
    order = ([primary] if primary else []) + related
    hierarchy = [
        {"subject": subject, "rank": rank, "role": "primary" if rank == 1 else "supporting"}
        for rank, subject in enumerate(order, 1)
    ]
    return {
        "primary_subject": primary,
        "subject_order": order,
        "hierarchy": hierarchy,
        "biology_first": biological_process and primary == "Biology",
        "omitted_subjects": [subject for subject in ("Biology", "Chemistry", "Physics") if subject not in order],
        "omit_unrelated_subjects": True,
    }


def seed_library() -> None:
    path = DATA_DIR / "science_library.json"
    materials = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    glossary_path = DATA_DIR / "science_definitions.json"
    definitions = json.loads(glossary_path.read_text(encoding="utf-8")) if glossary_path.exists() else []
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
        for index, item in enumerate(definitions, 1):
            structured = {
                "definition": item["definition"], "example": item["example"],
                "key_terms": item.get("key_terms", []),
                "curriculum_keywords": item.get("curriculum_keywords", []),
                "equations": item.get("equations", []),
                "common_misconceptions": [item["common_concept_check"]] if item.get("common_concept_check") else [],
            }
            connection.execute(
                """INSERT INTO learning_materials
                (id,subject,title,topic,subtopic,level,summary,explanation,structured_content,
                 source_title,source_url,source_dataset,source_record,verification_status)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,'original_glossary_unverified')
                ON CONFLICT(id) DO UPDATE SET subject=excluded.subject,title=excluded.title,
                  topic=excluded.topic,subtopic=excluded.subtopic,level=excluded.level,
                  summary=excluded.summary,explanation=excluded.explanation,
                  structured_content=excluded.structured_content,source_title=excluded.source_title,
                  source_url=excluded.source_url,source_dataset=excluded.source_dataset,
                  source_record=excluded.source_record,verification_status=excluded.verification_status""",
                (item["id"], item["subject"], item["term"], item["topic"], item["subtopic"], item["level"],
                 item["definition"], item["explanation"] + " Example: " + item["example"], json.dumps(structured, ensure_ascii=False),
                 "LearnMate original science glossary", "", "science_definitions.json", index),
            )
        for subject in ("Biology", "Chemistry", "Physics"):
            count = sum(1 for item in definitions if item["subject"] == subject)
            dataset = "learnmate_original_glossary_%s_v1" % subject.casefold()
            connection.execute(
                """INSERT INTO science_dataset_imports
                (source_dataset,subject,received_records,imported_records,excluded_records,import_status,review_note)
                VALUES(?,?,?,?,?,'needs_review',?) ON CONFLICT(source_dataset) DO UPDATE SET
                received_records=excluded.received_records,imported_records=excluded.imported_records,
                excluded_records=excluded.excluded_records,import_status=excluded.import_status,
                review_note=excluded.review_note,updated_at=CURRENT_TIMESTAMP""",
                (dataset, subject, count, count, 0, "Original LearnMate definitions; editorial fact-check recommended. No textbook passages were imported."),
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
    clauses, values = ["is_active=1"], []
    if subject.strip().casefold() in ("biology", "physics", "chemistry"):
        clauses.append("subject=?")
        values.append(subject.strip().title())
    if terms:
        clauses.append("(" + " OR ".join("lower(title || ' ' || topic || ' ' || subtopic || ' ' || summary) LIKE ?" for _ in terms) + ")")
        values.extend("%" + term + "%" for term in terms)
    values.append(max(1, min(int(limit), 100)))
    sql = "SELECT id,subject,title,topic,subtopic,level,summary,source_title,source_url,verification_status,source_dataset FROM learning_materials WHERE " + " AND ".join(clauses)
    sql += " ORDER BY subject,topic,title LIMIT ?"
    with db() as connection:
        return [dict(row) for row in connection.execute(sql, values)]


def illustration_gallery(query: str = "", subject: str = "", limit: int = 36) -> List[Dict[str, Any]]:
    styles = ("process", "cycle", "equation", "compare", "system", "timeline")
    items = resources(query, subject, max(1, min(limit, 60)))
    return [{**item, "diagram_style": styles[index % len(styles)]} for index, item in enumerate(items)]


def resource(material_id: str) -> Dict[str, Any]:
    with db() as connection:
        row = connection.execute("SELECT * FROM learning_materials WHERE id=? AND is_active=1", (material_id,)).fetchone()
        if not row:
            raise LookupError("Science resource not found.")
        return _list_fields(row)


def retrieve(question: str, subject_hint: str = "", limit: int = 4) -> List[Dict[str, Any]]:
    stop_words = {"what", "when", "where", "which", "would", "could", "should", "about", "explain", "help", "please", "that", "this", "with", "from", "does", "your", "have", "make", "more", "the", "and", "for", "how", "why", "can", "you", "are", "was", "were", "into", "its", "their", "them", "then", "give", "tell", "describe"}
    terms = list(dict.fromkeys(word for word in re.findall(r"[a-zA-Z][a-zA-Z0-9-]{1,}", question.casefold())
                               if word not in stop_words and (len(word) >= 3 or word in {"ph", "co2", "o2", "h2"})))
    if not terms:
        return []
    subject = subject_hint.strip().title()
    if subject not in ("Biology", "Physics", "Chemistry"):
        match = re.search(r"\b(biology|physics|chemistry)\b", question, re.I)
        subject = match.group(1).title() if match else ""
    with db() as connection:
        clauses = ["is_active=1"]
        values = []
        if subject:
            clauses.append("subject=?")
            values.append(subject)
        rows = connection.execute("SELECT rowid,id,subject,title,topic,subtopic,level,summary,explanation,structured_content,source_title,source_url,verification_status FROM learning_materials WHERE " + " AND ".join(clauses), values).fetchall()
        fts_ranks = {}
        # Quote every user token so punctuation and FTS operators stay data, not query syntax.
        fts_query = " OR ".join('"' + term.replace('"', '""') + '"' for term in terms[:24])
        try:
            fts_sql = ("SELECT m.rowid, bm25(learning_materials_fts,12.0,5.0,4.0,8.0,1.0,3.0) AS rank "
                       "FROM learning_materials_fts JOIN learning_materials m ON m.rowid=learning_materials_fts.rowid "
                       "WHERE learning_materials_fts MATCH ? AND m.is_active=1")
            fts_values: List[Any] = [fts_query]
            if subject:
                fts_sql += " AND m.subject=?"
                fts_values.append(subject)
            fts_sql += " ORDER BY rank LIMIT 60"
            fts_ranks = {row["rowid"]: index + 1 for index, row in enumerate(connection.execute(fts_sql, fts_values).fetchall())}
        except sqlite3.OperationalError:
            # Keep the tutor available if FTS indexing is unavailable on a custom SQLite build.
            fts_ranks = {}
    ranked = []
    lexical_scores = {}
    row_items = {}
    for row in rows:
        item = dict(row)
        rowid = item.pop("rowid")
        structured = json.loads(item.pop("structured_content") or "{}")
        item["structured_content"] = structured
        fields = [item["title"].casefold(), item["topic"].casefold(), item["subtopic"].casefold(), item["summary"].casefold(),
                  " ".join(str(structured.get(key, "")) for key in ("key_terms", "curriculum_keywords", "equations", "check_for_understanding", "common_misconceptions")).casefold(),
                  item["explanation"].casefold()]
        score = sum((7 if term in fields[0] else 0) + (4 if term in fields[1] else 0) + (3 if term in fields[2] else 0) + (2 if term in fields[3] else 0) + (3 if term in fields[4] else 0) + (1 if term in fields[5] else 0) for term in set(terms))
        if question.casefold() in fields[0] or item["title"].casefold() in question.casefold():
            score += 8
        if score:
            lexical_scores[rowid] = score
        row_items[rowid] = item
    lexical_order = sorted(lexical_scores, key=lambda rowid: (-lexical_scores[rowid], row_items[rowid]["title"]))
    lexical_ranks = {rowid: index + 1 for index, rowid in enumerate(lexical_order)}
    candidates = set(fts_ranks) | set(lexical_ranks)
    for rowid in candidates:
        # Reciprocal-rank fusion balances field-weighted exact matches with FTS5 BM25.
        fused = (1.0 / (60 + fts_ranks[rowid]) if rowid in fts_ranks else 0.0)
        fused += (1.0 / (60 + lexical_ranks[rowid]) if rowid in lexical_ranks else 0.0)
        row_items[rowid]["_retrieval_score"] = round(fused * 1000, 4)
        ranked.append((fused, row_items[rowid]))
    ranked.sort(key=lambda pair: (-pair[0], pair[1]["title"]))
    return [item for _, item in ranked[:max(1, min(limit, 8))]]


def reading_links(materials: List[Dict[str, Any]], limit: int = 5) -> List[Dict[str, str]]:
    """Expose useful concept links without exposing internal catalog provenance."""
    result, seen = [], set()
    for item in materials:
        url = str(item.get("source_url") or "").strip()
        parsed = urlparse(url)
        host = (parsed.hostname or "").casefold()
        if parsed.scheme != "https" or not host or "example" in host or url in seen:
            continue
        seen.add(url)
        topic = str(item.get("topic") or item.get("subtopic") or item.get("subject") or "the concept").strip()
        result.append({"ref": "R%d" % (materials.index(item) + 1), "label": "Explore " + topic[:100], "subject": str(item.get("subject") or "Science"), "url": url})
        if len(result) >= max(1, min(limit, 8)):
            break
    return result


def web_references(question: str, limit: int = 3) -> List[Dict[str, Any]]:
    """Fetch brief Wikipedia extracts as a fallback and cache them for one day."""
    terms = {word for word in re.findall(r"[a-zA-Z][a-zA-Z0-9-]{2,}", question.casefold())}
    now = int(time.time())
    with db() as connection:
        connection.execute("DELETE FROM training_temp WHERE expires_at <= ?", (now,))
        cached = [dict(row) for row in connection.execute(
            "SELECT id,title,subject,excerpt,source_url,keywords FROM training_temp ORDER BY accessed_at DESC LIMIT 100"
        )]
    ranked = []
    for item in cached:
        words = set(item["keywords"].casefold().split()) | set(item["title"].casefold().split())
        score = len(terms & words)
        if score:
            ranked.append((score, item))
    ranked.sort(key=lambda row: (-row[0], row[1]["title"]))
    if ranked and ranked[0][0] >= min(2, max(1, len(terms))):
        return [{"id": row["id"], "title": row["title"], "subject": row["subject"], "summary": row["excerpt"],
                 "explanation": row["excerpt"], "source_url": row["source_url"], "topic": row["title"],
                 "_retrieval_score": score, "_web_reference": True} for score, row in ranked[:max(1, min(limit, 3))]]

    query = urllib.parse.urlencode({"action": "query", "generator": "search", "gsrsearch": question[:240],
                                    "gsrlimit": max(1, min(limit, 3)), "prop": "extracts|info", "inprop": "url",
                                    "exintro": 1, "explaintext": 1, "exchars": 1100, "format": "json"})
    request = urllib.request.Request("https://en.wikipedia.org/w/api.php?" + query,
                                     headers={"User-Agent": "LearnMate/1.0 (educational reference lookup)"})
    with urllib.request.urlopen(request, timeout=5) as response:
        payload = json.loads(response.read().decode("utf-8"))
    pages = payload.get("query", {}).get("pages", {})
    output = []
    with db() as connection:
        for page in pages.values():
            title = str(page.get("title", "")).strip()
            excerpt = re.sub(r"\s+", " ", str(page.get("extract", ""))).strip()[:1400]
            url = str(page.get("fullurl", "")).strip()
            if not title or not excerpt or not url.startswith("https://en.wikipedia.org/"):
                continue
            page_terms = {word for word in re.findall(r"[a-zA-Z][a-zA-Z0-9-]{2,}", (title + " " + excerpt).casefold())}
            key = str(uuid.uuid4())
            connection.execute("INSERT INTO training_temp(id,title,subject,excerpt,source_url,keywords,expires_at) VALUES(?,?,?,?,?,?,?)",
                               (key, title, "Science", excerpt, url, " ".join(sorted(page_terms)), now + 86400))
            output.append({"id": key, "title": title, "subject": "Science", "summary": excerpt, "explanation": excerpt,
                           "source_url": url, "topic": title, "_retrieval_score": 1, "_web_reference": True})
    return output


def retrieval_history(user: Dict[str, Any], conversation_id: str) -> List[Dict[str, Any]]:
    with db() as connection:
        if not connection.execute("SELECT 1 FROM ai_conversations WHERE id=? AND user_id=?", (conversation_id, user["id"])).fetchone():
            raise LookupError("Conversation not found.")
        queries = connection.execute(
            "SELECT id,user_message_id,assistant_message_id,query_text,retrieval_text,subject_filter,retrieval_method,result_count,subject_plan,created_at FROM ai_retrieval_queries WHERE conversation_id=? ORDER BY created_at,id",
            (conversation_id,),
        ).fetchall()
        result = []
        for query in queries:
            item = dict(query)
            item["subject_plan"] = json.loads(item["subject_plan"] or "{}")
            item["sources"] = [dict(row) for row in connection.execute(
                """SELECT s.material_id,s.rank,s.relevance,m.subject,m.title,m.topic,m.level,m.source_title,m.source_url,m.verification_status
                   FROM ai_retrieval_sources s JOIN learning_materials m ON m.id=s.material_id
                   WHERE s.retrieval_id=? ORDER BY s.rank""", (item["id"],)
            )]
            item["math_sources"] = [dict(row) for row in connection.execute(
                """SELECT s.rank,s.relevance,c.record_index,c.chunk_index
                   FROM ai_math_retrieval_sources s JOIN math_reference_chunks c ON c.id=s.chunk_id
                   WHERE s.retrieval_id=? ORDER BY s.rank""", (item["id"],)
            )]
            result.append(item)
        return result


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
    title_fold = title.casefold()
    if "cycle" in title_fold or "cycle" in (material or {}).get("topic", "").casefold():
        diagram_type = "cycle"
    elif any(term in title_fold for term in ("versus", "comparison", "compare", "difference")):
        diagram_type = "compare"
    elif "equation" in title_fold or "kinetic" in title_fold or "stoichiometr" in title_fold:
        diagram_type = "equation"
    elif any(term in title_fold for term in ("system", "network", "ecosystem", "circuit")):
        diagram_type = "system"
    else:
        diagram_type = "process"
    content = {"kind": "academic_illustration", "diagram_type": diagram_type, "title": title, "source_label": source_label,
               "verification_status": status, "nodes": nodes,
               "edges": [{"from": str(i), "to": str(i + 1), "label": "leads to"} for i in range(len(nodes) - 1)],
               "note": "Concept map built from source text; verify scientific claims against the cited material."}
    artifact_id = "artifact-" + uuid.uuid4().hex
    if user:
        with db() as connection:
            connection.execute("INSERT INTO generated_artifacts(id,user_id,artifact_type,title,source_kind,source_id,content,verification_status) VALUES(?,?,'tool',?,'science_dataset',?,?,?)",
                               (artifact_id, user["id"], "Illustration: " + title, material_id or None, json.dumps(content, ensure_ascii=False), status))
    return {"id": artifact_id if user else None, "title": title, "content": content, "verification_status": status, "saved": bool(user)}
