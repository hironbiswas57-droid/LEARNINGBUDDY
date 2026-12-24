"""Answer curation, study guides, labs, documents, generated study tools, quizzes, groups, and study sessions."""

from collections import Counter
from datetime import datetime, timedelta, timezone
import base64
import hashlib
import hmac
import json
import re
import time
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, utils

from ..config import settings
from ..db import db
from . import integrations, policy, training
from .validation import integer


_ANSWERS = [
    ("answer-blue-light", "Physics", "Light", "Why does the sky look blue?", "Why does daylight from a clear sky contain more blue light than red light?", ["Light travels as waves."], ["The atmosphere is clear and the Sun is above the horizon."], ["Sunlight contains many visible wavelengths.", "Air molecules scatter shorter blue wavelengths more strongly than longer red wavelengths.", "Scattered blue light reaches your eyes from many directions across the sky."], "The sky looks blue because air scatters blue sunlight toward us more strongly than red sunlight.", ["The sky is not blue because it reflects the ocean.", "Near sunrise and sunset, sunlight crosses more atmosphere, so much of the blue light scatters away before it reaches you."], [{"label":"NASA Space Place","url":"https://spaceplace.nasa.gov/blue-sky/"}], ["physics","light","atmosphere"], "expert_verified", 0.98),
    ("answer-fractions", "Mathematics", "Fractions", "Why do we need a common denominator to add fractions?", "How can fractions with differently sized parts be combined fairly?", ["A fraction names equal parts of a whole."], ["The wholes being compared are the same size."], ["A denominator tells us the size of each part.", "Rewrite both fractions using equal-sized parts.", "Add the numerators while keeping that shared part size."], "Only like-sized parts can be added directly; a common denominator makes the units match.", ["Do not add denominators when adding fractions.", "Use the least common denominator when it keeps the arithmetic simple."], [{"label":"OpenStax Prealgebra","url":"https://openstax.org/"}], ["math","fractions","number sense"], "community_verified", 0.91),
    ("answer-crow-tools", "Biology", "Animal cognition", "How can a crow make a tool without being shown how?", "What can learning and problem-solving explain about a young crow making a tool?", ["Animals can learn from experience and explore objects."], ["A study result describes the tested birds and task, not every crow in every situation."], ["A bird can notice how an object behaves.", "It can try actions, keep useful ones, and adjust after failure.", "Researchers compare this behavior with observation and social learning to understand what the result supports."], "Tool use can emerge from exploration and learning; one experiment alone cannot prove a human-like plan.", ["Avoid saying one study proves all crows are born knowing how to make tools.", "Separate what researchers observed from explanations of why it happened."], [{"label":"Nature","url":"https://www.nature.com/articles/433121a"}], ["biology","research","animal minds"], "ai_reviewed", 0.82),
]

_GUIDES = [
    ("guide-science", "Science", "Read a science question like an investigator", "All levels", {"approach":["Preview diagrams, headings, and units before reading.","Name the claim, the evidence, and the method separately.","Ask what would change the result and what the study cannot show."],"prioritize":["Core vocabulary","Cause and effect","Evidence quality"],"practice":["Explain the result without jargon.","Draw the process from memory."]}, 1),
    ("guide-mathematics", "Mathematics", "A strategy for unfamiliar problems", "All levels", {"approach":["Translate the prompt into knowns and unknowns.","Draw a model or choose a representation.","Solve one step at a time and check the units."],"prioritize":["Prerequisites","Worked examples","Retrieval practice"],"practice":["Estimate before calculating.","Substitute your result back into the question."]}, 2),
    ("guide-humanities", "Humanities", "Read closely, then build an argument", "All levels", {"approach":["Read once for the main claim.","Mark evidence and the perspective behind it.","Compare sources before forming a conclusion."],"prioritize":["Context","Evidence","Counterarguments"],"practice":["Summarize a source in one sentence.","Explain what evidence would weaken your view."]}, 3),
]

_LABS = [
    ("lab-paper-bridge", "Engineering", "How much can a paper bridge hold?", "How does folding a sheet change its strength?", ["Two identical sheets of paper","Books or blocks","Small coins","A flat table"], ["Predict which fold will hold more weight.","Rest one flat sheet between two supports.","Add coins one at a time and record the count.","Fold the second sheet into an accordion and repeat.","Compare results and sketch the load path."], ["Keep the bridge low over the table.","Use small, light objects and stop if a stack becomes unstable."], ["What changed besides the material amount?","How would you make the comparison fairer?"]),
    ("lab-evaporation", "Earth science", "Where does a puddle go?", "Which conditions change how quickly water evaporates?", ["Three small plates","A spoon of water per plate","A timer","A sunny and a shaded location"], ["Add the same amount of water to each plate.","Place plates in different safe locations.","Record the water line at regular intervals.","Compare temperature, airflow, and light."], ["Keep water away from electrical devices.","Do not use heat sources or leave water where someone could slip."], ["Which variable changed most?","What would you control in a second trial?"]),
    ("lab-paper-airplane", "Physics", "Can a paper airplane reveal drag?", "How do wing shape and launch angle affect flight distance?", ["One sheet of paper","A measuring tape","A clear indoor lane"], ["Fold one baseline plane and predict its range.","Mark a launch line and use the same gentle throw each time.","Record three distances.","Change one fold only, then repeat the trials."], ["Throw only in a clear area away from faces and fragile objects."], ["Why repeat three trials?","Which change affected lift or drag?"]),
]

_COMMUNITIES = [
    ("community-science", "Wonder Lab", None, 13, 17, "general", "A teen space for questions across science."),
    ("community-make", "Make & Imagine", None, 13, 17, "general", "Share creative projects and learn by making."),
    ("community-study", "Study Commons", None, 18, 99, "general", "A welcoming place for adult learners to study together."),
    ("community-general-teen", "Teen Commons", None, 13, 17, "general", "Meet other teen learners and share what you are working on."),
    ("community-general-adult", "Learner Commons", None, 18, 99, "general", "A general community for adult learners."),
    ("community-biology-teen", "Biology Field Lab", "biology", 13, 17, "subject", "Cells, ecosystems, health, and living systems."),
    ("community-biology-adult", "Biology Exchange", "biology", 18, 99, "subject", "Discuss biology questions and discoveries."),
    ("community-physics-teen", "Physics Playground", "physics", 13, 17, "subject", "Explore motion, light, energy, and the universe."),
    ("community-physics-adult", "Physics Exchange", "physics", 18, 99, "subject", "Discuss physics ideas and problem solving."),
    ("community-chemistry-teen", "Chemistry Lab Notes", "chemistry", 13, 17, "subject", "Talk molecules, materials, and safe chemistry."),
    ("community-chemistry-adult", "Chemistry Exchange", "chemistry", 18, 99, "subject", "Discuss reactions, materials, and chemistry concepts."),
]

_QUIZZES = [
    ("quiz-science-signals", "course-python", "Science of signals", "quiz"),
]


def _json_fields(row: Dict[str, Any], fields: tuple) -> Dict[str, Any]:
    item = dict(row)
    for field in fields:
        item[field] = json.loads(item.get(field) or "[]")
    return item


def seed_catalog() -> None:
    with db() as connection:
        for item in _ANSWERS:
            answer_id, subject, topic, question, restatement, prerequisites, assumptions, steps, takeaway, pitfalls, sources, tags, status, confidence = item
            connection.execute("""INSERT OR IGNORE INTO curated_answers(id,subject,topic,question,restatement,prerequisites,assumptions,steps,final_takeaway,pitfalls,sources,tags,verification_status,confidence)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", (answer_id, subject, topic, question, restatement, json.dumps(prerequisites), json.dumps(assumptions), json.dumps(steps), takeaway, json.dumps(pitfalls), json.dumps(sources), json.dumps(tags), status, confidence))
        for item in _GUIDES:
            guide_id, subject, title, level, body, order = item
            connection.execute("INSERT OR IGNORE INTO subject_guides(id,subject,title,level,guide,sort_order) VALUES(?,?,?,?,?,?)", (guide_id, subject, title, level, json.dumps(body), order))
        for item in _LABS:
            lab_id, subject, title, question, materials, steps, safety, reflections = item
            connection.execute("INSERT OR IGNORE INTO practical_labs(id,subject,title,question,materials,steps,safety_notes,reflection_prompts) VALUES(?,?,?,?,?,?,?,?)", (lab_id, subject, title, question, json.dumps(materials), json.dumps(steps), json.dumps(safety), json.dumps(reflections)))
        connection.executemany("INSERT OR IGNORE INTO communities(id,name,subject_id,age_min,age_max,is_moderated,kind,description) VALUES(?,?,?,?,?,1,?,?)", _COMMUNITIES)
        connection.execute("INSERT OR IGNORE INTO assessments(id,course_id,title,assessment_type) VALUES(?,?,?,?)", _QUIZZES[0])
        if not connection.execute("SELECT 1 FROM questions WHERE assessment_id=? LIMIT 1", (_QUIZZES[0][0],)).fetchone():
            questions = [
                ("q-signal-units", "quiz-science-signals", "Why should you estimate before calculating?", ["To check whether a result is plausible", "To make every answer a whole number", "To avoid showing your reasoning"], "To check whether a result is plausible", "An estimate gives you a quick reasonableness check.", 1),
                ("q-signal-variable", "quiz-science-signals", "In a fair experiment, what should you change first?", ["Several factors at once", "One factor while keeping others steady", "The result you hope to see"], "One factor while keeping others steady", "Changing one factor helps you connect a cause to an observed result.", 1),
            ]
            connection.executemany("INSERT INTO questions(id,assessment_id,prompt,options,answer_key,explanation,difficulty) VALUES(?,?,?,?,?,?,?)", [(q[0], q[1], q[2], json.dumps(q[3]), q[4], q[5], q[6]) for q in questions])


def answers(user: Optional[Dict[str, Any]], query: str = "", subject: str = "", limit: int = 30) -> List[Dict[str, Any]]:
    where = ["1=1"]
    values: List[Any] = []
    if query.strip():
        where.append("(a.question LIKE ? OR a.topic LIKE ? OR a.tags LIKE ?)")
        term = "%" + query.strip()[:100] + "%"
        values.extend([term, term, term])
    if subject.strip():
        where.append("a.subject = ?")
        values.append(subject.strip()[:80])
    values.extend([user["id"] if user else "", max(1, min(int(limit), 100))])
    with db() as connection:
        rows = connection.execute(f"""SELECT a.*,
            (SELECT COUNT(*) FROM answer_feedback f WHERE f.answer_id=a.id AND f.vote=1) AS helpful_count,
            (SELECT COUNT(*) FROM answer_feedback f WHERE f.answer_id=a.id AND f.vote=-1) AS needs_work_count,
            (SELECT vote FROM answer_feedback f WHERE f.answer_id=a.id AND f.user_id=?) AS my_vote
          FROM curated_answers a WHERE {' AND '.join(where)}
          ORDER BY CASE a.verification_status WHEN 'expert_verified' THEN 0 WHEN 'community_verified' THEN 1 WHEN 'ai_reviewed' THEN 2 ELSE 3 END,
            a.confidence DESC, helpful_count DESC, a.created_at DESC LIMIT ?""", [user["id"] if user else ""] + values[:-2] + values[-1:]).fetchall()
        return [_json_fields(row, ("prerequisites", "assumptions", "steps", "pitfalls", "sources", "tags")) for row in rows]


def vote_answer(user: Dict[str, Any], answer_id: str, vote: int, note: str = "") -> Dict[str, Any]:
    if vote not in (-1, 1):
        raise ValueError("Vote must be 1 (helpful) or -1 (needs work).")
    with db() as connection:
        if not connection.execute("SELECT 1 FROM curated_answers WHERE id=?", (answer_id,)).fetchone():
            raise LookupError("Curated answer not found.")
        connection.execute("INSERT INTO answer_feedback(answer_id,user_id,vote,note) VALUES(?,?,?,?) ON CONFLICT(answer_id,user_id) DO UPDATE SET vote=excluded.vote,note=excluded.note,created_at=CURRENT_TIMESTAMP", (answer_id, user["id"], vote, str(note)[:500]))
        counts = connection.execute("SELECT SUM(CASE WHEN vote=1 THEN 1 ELSE 0 END) AS yes,SUM(CASE WHEN vote=-1 THEN 1 ELSE 0 END) AS no FROM answer_feedback WHERE answer_id=?", (answer_id,)).fetchone()
        # Votes are a signal for reviewers. Only a reviewer changes the verification status.
        status = connection.execute("SELECT verification_status FROM curated_answers WHERE id=?", (answer_id,)).fetchone()[0]
        return {"saved": True, "helpful_count": counts["yes"] or 0, "needs_work_count": counts["no"] or 0, "verification_status": status}


def set_answer_verification(reviewer: Dict[str, Any], answer_id: str, status: str) -> Dict[str, Any]:
    if status not in ("expert_verified", "community_verified", "ai_reviewed", "unverified"):
        raise ValueError("Choose a listed verification status.")
    with db() as connection:
        if not connection.execute("UPDATE curated_answers SET verification_status=? WHERE id=?", (status, answer_id)).rowcount:
            raise LookupError("Curated answer not found.")
        connection.execute("INSERT INTO audit_logs(id,actor_id,action,resource_type,resource_id,detail) VALUES(?,?,'answer.verification_changed','curated_answer',?,?)", (str(uuid.uuid4()), reviewer["id"], answer_id, status))
    return {"id": answer_id, "verification_status": status}


def guides() -> List[Dict[str, Any]]:
    with db() as connection:
        return [_json_fields(row, ("guide",)) for row in connection.execute("SELECT id,subject,title,level,guide FROM subject_guides WHERE is_active=1 ORDER BY sort_order,title")]


def labs() -> List[Dict[str, Any]]:
    with db() as connection:
        return [_json_fields(row, ("materials", "steps", "safety_notes", "reflection_prompts")) for row in connection.execute("SELECT id,subject,title,question,materials,steps,safety_notes,reflection_prompts FROM practical_labs WHERE is_active=1 ORDER BY subject,title")]


def save_lab_run(user: Dict[str, Any], lab_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
    fields = {key: str(data.get(key, "")).strip()[:3000] for key in ("prediction", "observations", "conclusion")}
    if not fields["observations"]:
        raise ValueError("Add at least one observation before saving your lab run.")
    run_id = str(uuid.uuid4())
    with db() as connection:
        if not connection.execute("SELECT 1 FROM practical_labs WHERE id=? AND is_active=1", (lab_id,)).fetchone():
            raise LookupError("Lab not found.")
        connection.execute("INSERT INTO lab_runs(id,lab_id,user_id,prediction,observations,conclusion) VALUES(?,?,?,?,?,?)", (run_id, lab_id, user["id"], fields["prediction"], fields["observations"], fields["conclusion"]))
        connection.execute("INSERT OR IGNORE INTO achievements(id,user_id,badge_key) VALUES(?,?,?)", ("badge-first-lab-" + user["id"], user["id"], "first_lab"))
        return {"id": run_id, "lab_id": lab_id, **fields}


def _insights(text: str) -> Dict[str, Any]:
    words = [w.lower() for w in re.findall(r"[A-Za-z][A-Za-z'-]{3,}", text)]
    stop = {"that", "this", "with", "from", "have", "were", "they", "their", "because", "about", "there", "which", "would", "could", "should", "what", "when", "where", "into", "then", "than", "also", "some", "more", "most", "very", "your", "them", "will", "does", "each", "such", "like", "been", "while", "after", "before", "these", "those"}
    terms = [{"term": term, "count": count} for term, count in Counter(w for w in words if w not in stop).most_common(8)]
    return {"key_terms": terms, "word_count": len(words), "response_length": len(text), "review_hint": "Compare your explanation with the source evidence and note any claim you still want to check."}


def _extract_pdf(data: bytes) -> tuple:
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise RuntimeError("PDF extraction is unavailable until the pypdf dependency is installed.") from exc
    from io import BytesIO
    try:
        reader = PdfReader(BytesIO(data), strict=False)
        page_count = len(reader.pages)
        pages = [page.extract_text() or "" for page in reader.pages] if page_count <= 250 else []
    except Exception as exc:  # pypdf raises many unrelated types for damaged or locked files
        raise ValueError("This PDF could not be read. It may be damaged or password protected.") from exc
    if page_count > 250:
        raise ValueError("PDFs are limited to 250 pages.")
    return page_count, "\n\n".join(pages)[:150000]


def _document_chunks(text: str, chunk_words: int = 180, overlap_words: int = 32) -> List[str]:
    words = re.findall(r"\S+", text or "")
    if not words:
        return []
    chunks = []
    step = max(1, chunk_words - overlap_words)
    for start in range(0, len(words), step):
        chunk = " ".join(words[start:start + chunk_words]).strip()
        if chunk:
            chunks.append(chunk)
        if start + chunk_words >= len(words):
            break
    return chunks


def retrieve_private_documents(user: Dict[str, Any], query: str, subject_hint: str = "", limit: int = 4) -> List[Dict[str, Any]]:
    """Retrieve relevant excerpts from only the requesting learner's own PDF vault."""
    stop = {"what", "when", "where", "which", "who", "why", "how", "can", "could", "would", "should", "does", "did", "is", "are", "was", "were", "the", "a", "an", "to", "me", "you", "please", "explain", "tell", "about", "it", "its", "this", "that", "these", "those", "and", "then", "from", "with", "for", "into", "your"}
    terms = [term for term in re.findall(r"[a-z0-9]{3,}", query.casefold()) if term not in stop]
    if not terms:
        return []
    query_terms = set(terms)
    subject = subject_hint.strip().casefold()
    with db() as connection:
        documents = connection.execute("SELECT id,title,subject,tags,extracted_text FROM learning_documents WHERE user_id=? AND extraction_status='complete' AND extracted_text<>'' ORDER BY created_at DESC", (user["id"],)).fetchall()
        candidates = []
        for document in documents:
            chunks = connection.execute("SELECT id,chunk_index,content FROM learning_document_chunks WHERE document_id=? AND user_id=? ORDER BY chunk_index", (document["id"], user["id"])).fetchall()
            if not chunks:
                created = _document_chunks(document["extracted_text"])
                connection.executemany("INSERT OR IGNORE INTO learning_document_chunks(id,document_id,user_id,chunk_index,content) VALUES(?,?,?,?,?)", [(document["id"] + ":" + str(index), document["id"], user["id"], index, content) for index, content in enumerate(created)])
                chunks = connection.execute("SELECT id,chunk_index,content FROM learning_document_chunks WHERE document_id=? AND user_id=? ORDER BY chunk_index", (document["id"], user["id"])).fetchall()
            tags = " ".join(json.loads(document["tags"] or "[]")).casefold()
            title = document["title"].casefold()
            for chunk in chunks:
                content = chunk["content"]
                words = re.findall(r"[a-z0-9]{3,}", content.casefold())
                word_counts = Counter(words)
                hits = query_terms.intersection(word_counts)
                if not hits:
                    continue
                coverage = len(hits) / len(query_terms)
                frequency = sum(min(word_counts[t], 3) for t in hits) / max(1, len(words) ** 0.35)
                title_boost = 0.15 if any(term in title for term in query_terms) else 0
                tag_boost = 0.1 if any(term in tags for term in query_terms) else 0
                subject_boost = 0.08 if subject and document["subject"].casefold() == subject else 0
                phrase_boost = 0.2 if len(" ".join(terms)) > 8 and " ".join(terms) in content.casefold() else 0
                score = min(1.0, coverage * 0.6 + min(frequency, 0.22) + title_boost + tag_boost + subject_boost + phrase_boost)
                if score >= 0.18:
                    candidates.append({"id": chunk["id"], "document_id": document["id"], "chunk_index": chunk["chunk_index"], "title": document["title"], "subject": document["subject"] or "Learner notes", "summary": content[:240], "explanation": content[:2400], "_retrieval_score": round(score, 4), "_private_document": True})
        candidates.sort(key=lambda item: (-item["_retrieval_score"], item["title"], item["chunk_index"]))
        return candidates[:max(1, min(limit, 6))]


def save_document(user: Dict[str, Any], data: Dict[str, Any]) -> Dict[str, Any]:
    title = str(data.get("title", "")).strip()[:180]
    encoded = data.get("content_base64")
    if not title or not isinstance(encoded, str):
        raise ValueError("A title and base64 encoded PDF are required.")
    contribute = data.get("contribute_for_refinement") is True
    if contribute and data.get("rights_confirmed") is not True:
        raise ValueError("Confirm you have permission to share the material before contributing it.")
    normalized_subject = str(data.get("subject", "")).strip().title()
    if contribute and normalized_subject not in ("Biology", "Chemistry", "Physics"):
        raise ValueError("Choose Biology, Chemistry, or Physics before contributing study material.")
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (ValueError, base64.binascii.Error) as exc:
        raise ValueError("PDF content must be valid base64.") from exc
    if not raw.startswith(b"%PDF-") or len(raw) > 8_000_000:
        raise ValueError("Upload a valid PDF of 8 MB or less.")
    pages, text = _extract_pdf(raw)
    extracted_topics = _insights(text).get("key_terms", [])
    document_id = str(uuid.uuid4())
    directory = Path(settings.database_path).parent / "uploads"
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / (document_id + ".pdf")
    path.write_bytes(raw)
    tags = data.get("tags", [])
    if not isinstance(tags, list) or len(tags) > 20 or not all(isinstance(tag, str) and len(tag) <= 40 for tag in tags):
        path.unlink(missing_ok=True)
        raise ValueError("Tags must be a list of up to 20 short labels.")
    try:
        with db() as connection:
            connection.execute("INSERT INTO learning_documents(id,user_id,title,subject,tags,storage_key,byte_size,page_count,extracted_text,extraction_status) VALUES(?,?,?,?,?,?,?,?,?,?)", (document_id, user["id"], title, str(data.get("subject", ""))[:80], json.dumps(tags), path.name, len(raw), pages, text, "complete"))
            connection.executemany("INSERT OR IGNORE INTO learning_document_chunks(id,document_id,user_id,chunk_index,content) VALUES(?,?,?,?,?)", [(document_id + ":" + str(index), document_id, user["id"], index, chunk) for index, chunk in enumerate(_document_chunks(text))])
            connection.executemany("INSERT OR IGNORE INTO learning_document_topics(id,document_id,user_id,topic,frequency) VALUES(?,?,?,?,?)", [(str(uuid.uuid4()), document_id, user["id"], item["term"], item["count"]) for item in extracted_topics])
            if contribute:
                connection.execute(
                    "INSERT INTO ai_training_contributions(id,user_id,document_id,consent_version,status) VALUES(?,?,?,?, 'pending_review')",
                    (str(uuid.uuid4()), user["id"], document_id, training.CONSENT_VERSION),
                )
    except Exception:
        path.unlink(missing_ok=True)
        raise
    if contribute:
        integrations.sync_upload_index(document_id, title, normalized_subject, tags, [item["term"] for item in extracted_topics], pages)
    return {"id": document_id, "title": title, "subject": str(data.get("subject", ""))[:80], "tags": tags, "byte_size": len(raw), "page_count": pages, "extraction_status": "complete", "text_characters": len(text), "contribution_status": "pending_review" if contribute else None}


def documents(user: Dict[str, Any]) -> List[Dict[str, Any]]:
    with db() as connection:
        rows = connection.execute("""SELECT d.id,d.title,d.subject,d.tags,d.byte_size,d.page_count,d.extraction_status,d.created_at,
                    c.id AS contribution_id,c.status AS contribution_status
                    FROM learning_documents d LEFT JOIN ai_training_contributions c ON c.document_id=d.id AND c.user_id=d.user_id
                    WHERE d.user_id=? ORDER BY d.created_at DESC""", (user["id"],)).fetchall()
        result = [_json_fields(row, ("tags",)) for row in rows]
        for item in result:
            item["topic_terms"] = [row[0] for row in connection.execute("SELECT topic FROM learning_document_topics WHERE document_id=? AND user_id=? ORDER BY frequency DESC,topic LIMIT 12", (item["id"], user["id"]))]
        return result


def save_document_response(user: Dict[str, Any], document_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
    response = str(data.get("response", "")).strip()
    prompt = str(data.get("prompt", "")).strip()[:1000]
    if not response or len(response) > 5000:
        raise ValueError("A response of 1 to 5000 characters is required.")
    page_number = data.get("page_number")
    if page_number is not None:
        page_number = integer(page_number, "Page number", 1, 250)
    response_id = str(uuid.uuid4())
    insight = _insights(response)
    with db() as connection:
        doc = connection.execute("SELECT id,title FROM learning_documents WHERE id=? AND user_id=?", (document_id, user["id"])).fetchone()
        if not doc:
            raise LookupError("PDF not found.")
        contribution = connection.execute("SELECT id,status FROM ai_training_contributions WHERE document_id=? AND user_id=?", (document_id, user["id"])).fetchone()
        if contribution and contribution["status"] != "revoked" and len(prompt) < 5:
            raise ValueError("Add the question your response answers before saving a refinement candidate.")
        connection.execute("INSERT INTO document_responses(id,document_id,user_id,page_number,prompt,selected_text,response,insights) VALUES(?,?,?,?,?,?,?,?)", (response_id, document_id, user["id"], page_number, prompt or "My notes and response", str(data.get("selected_text", ""))[:3000], response, json.dumps(insight)))
        if contribution and contribution["status"] in ("pending_review", "approved_for_retrieval"):
            connection.execute("INSERT INTO ai_training_examples(id,contribution_id,response_id,prompt,completion) VALUES(?,?,?,?,?)",
                               (str(uuid.uuid4()), contribution["id"], response_id, prompt, response))
    return {"id": response_id, "insights": insight, "refinement_candidate": bool(contribution and contribution["status"] in ("pending_review", "approved_for_retrieval"))}


def document_insights(user: Dict[str, Any], document_id: str) -> Dict[str, Any]:
    with db() as connection:
        doc = connection.execute("SELECT id,title,extracted_text FROM learning_documents WHERE id=? AND user_id=?", (document_id, user["id"])).fetchone()
        if not doc:
            raise LookupError("PDF not found.")
        rows = connection.execute("SELECT response,insights,created_at FROM document_responses WHERE document_id=? AND user_id=? ORDER BY created_at", (document_id, user["id"])).fetchall()
        terms = Counter()
        for row in rows:
            for item in json.loads(row["insights"]).get("key_terms", []):
                terms[item["term"]] += item["count"]
        topics = [dict(row) for row in connection.execute("SELECT topic,frequency FROM learning_document_topics WHERE document_id=? AND user_id=? ORDER BY frequency DESC,topic LIMIT 12", (doc["id"], user["id"]))]
        return {"document_id": doc["id"], "title": doc["title"], "response_count": len(rows), "topics": topics, "recurring_terms": [{"term": k, "count": v} for k, v in terms.most_common(10)], "responses": [dict(row) for row in rows], "extracted_text_preview": doc["extracted_text"][:5000]}


def create_artifact(user: Dict[str, Any], data: Dict[str, Any]) -> Dict[str, Any]:
    allowed = {"mind_map", "flashcards", "summary", "knowledge_graph", "tool"}
    kind = str(data.get("artifact_type", ""))
    title = str(data.get("title", "")).strip()[:160]
    content = data.get("content")
    if kind not in allowed or not title or not isinstance(content, (dict, list, str)):
        raise ValueError("Choose a supported study view and provide a title and structured content.")
    serialized = json.dumps(content, ensure_ascii=False)
    if len(serialized) > 30000:
        raise ValueError("A generated study view cannot exceed 30 KB.")
    artifact_id = str(uuid.uuid4())
    with db() as connection:
        connection.execute("INSERT INTO generated_artifacts(id,user_id,artifact_type,title,source_kind,source_id,content,verification_status) VALUES(?,?,?,?,?,?,?,'unverified')", (artifact_id, user["id"], kind, title, str(data.get("source_kind", "prompt"))[:40], str(data.get("source_id", ""))[:100] or None, serialized))
    return {"id": artifact_id, "artifact_type": kind, "title": title, "content": content, "verification_status": "unverified"}


def artifacts(user: Dict[str, Any]) -> List[Dict[str, Any]]:
    with db() as connection:
        rows = connection.execute("SELECT id,artifact_type,title,source_kind,source_id,content,verification_status,created_at FROM generated_artifacts WHERE user_id=? ORDER BY created_at DESC LIMIT 50", (user["id"],)).fetchall()
        result = [dict(row) for row in rows]
        for row in result:
            row["content"] = json.loads(row["content"])
        return result


def quizzes(user: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    with db() as connection:
        rows = connection.execute("SELECT a.id,a.title,a.assessment_type,COUNT(q.id) AS question_count FROM assessments a LEFT JOIN questions q ON q.assessment_id=a.id WHERE a.created_by IS NULL OR a.created_by=? GROUP BY a.id ORDER BY a.created_at DESC", (user["id"] if user else "",)).fetchall()
        return [dict(row) for row in rows]


def quiz_questions(user: Optional[Dict[str, Any]], assessment_id: str) -> List[Dict[str, Any]]:
    with db() as connection:
        if not connection.execute("SELECT 1 FROM assessments WHERE id=? AND (created_by IS NULL OR created_by=?)", (assessment_id, user["id"] if user else "")).fetchone():
            raise LookupError("Assessment not found.")
        rows = connection.execute("SELECT id,prompt,options,difficulty FROM questions WHERE assessment_id=? ORDER BY difficulty,id", (assessment_id,)).fetchall()
        return [{**dict(row), "options": json.loads(row["options"])} for row in rows]


def generate_quiz(user: Dict[str, Any], data: Dict[str, Any]) -> Dict[str, Any]:
    """Build an extractive draft quiz from learner-provided notes, with no invented facts."""
    title = str(data.get("title", "")).strip()[:120]
    notes = str(data.get("notes", "")).strip()[:12000]
    if not title or len(notes) < 80:
        raise ValueError("Add a quiz title and at least 80 characters of source notes.")
    statements = [part.strip(" -•\t\r\n") for part in re.split(r"(?<=[.!?])\s+|\n+", notes) if len(part.strip()) >= 22]
    if len(statements) < 2:
        raise ValueError("Add at least two clear facts or sentences so the quiz has meaningful choices.")
    selected = statements[:min(5, len(statements))]
    quiz_id = "quiz-" + uuid.uuid4().hex
    question_rows = []
    for index, correct in enumerate(selected):
        distractors = [statement for i, statement in enumerate(selected) if i != index]
        options = [correct] + distractors[:3]
        options = options[:4]
        # Stable but varied option order keeps the answer key independent of position.
        rotate = index % len(options)
        options = options[rotate:] + options[:rotate]
        prompt = "Which idea appears first in your source notes?" if index == 0 else "Which idea comes next after: “%s”?" % selected[index - 1][:120]
        question_rows.append(("q-" + uuid.uuid4().hex, quiz_id, prompt, json.dumps(options, ensure_ascii=False), correct, "This choice is next in the order of the notes you provided. Reopen the source and explain the idea in your own words.", 1))
    with db() as connection:
        connection.execute("INSERT INTO assessments(id,course_id,title,assessment_type,created_by,source_notes) VALUES(?,NULL,?,'quiz',?,?)", (quiz_id, title, user["id"], notes))
        connection.executemany("INSERT INTO questions(id,assessment_id,prompt,options,answer_key,explanation,difficulty) VALUES(?,?,?,?,?,?,?)", question_rows)
    return {"id": quiz_id, "title": title, "assessment_type": "source-note draft", "question_count": len(question_rows), "verification_status": "unverified"}


def submit_quiz(user: Optional[Dict[str, Any]], assessment_id: str, responses: Dict[str, Any]) -> Dict[str, Any]:
    if not isinstance(responses, dict) or not responses:
        raise ValueError("Submit at least one answer.")
    attempt_id = str(uuid.uuid4())
    with db() as connection:
        if not connection.execute("SELECT 1 FROM assessments WHERE id=? AND (created_by IS NULL OR created_by=?)", (assessment_id, user["id"] if user else "")).fetchone():
            raise LookupError("Assessment not found.")
        questions = connection.execute("SELECT id,answer_key,explanation FROM questions WHERE assessment_id=?", (assessment_id,)).fetchall()
        if not questions:
            raise LookupError("Assessment not found or it has no questions.")
        expected = {row["id"]: row for row in questions}
        if set(responses) - set(expected):
            raise ValueError("One or more submitted questions do not belong to this assessment.")
        correct = sum(1 for question_id, answer in responses.items() if str(answer) == expected[question_id]["answer_key"])
        score = round(correct / len(expected) * 100, 1)
        if user:
            connection.execute("INSERT INTO quiz_attempts(id,user_id,assessment_id,score) VALUES(?,?,?,?)", (attempt_id, user["id"], assessment_id, score))
            for question_id, question in expected.items():
                answer = str(responses.get(question_id, ""))
                connection.execute("INSERT INTO quiz_responses(attempt_id,question_id,response,is_correct) VALUES(?,?,?,?)", (attempt_id, question_id, answer[:1000], int(answer == question["answer_key"])))
            if score >= 80:
                connection.execute("INSERT OR IGNORE INTO achievements(id,user_id,badge_key) VALUES(?,?,?)", (str(uuid.uuid4()), user["id"], "quiz_ace"))
        review = [{"question_id": question_id, "correct": str(responses.get(question_id, "")) == question["answer_key"], "explanation": question["explanation"]} for question_id, question in expected.items()]
        return {"attempt_id": attempt_id, "score": score, "correct": correct, "total": len(expected), "review": review}


def communities(user: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    age = policy.age(user) if user and policy.can_browse(user) else 13
    with db() as connection:
        rows = connection.execute("SELECT c.id,c.name,c.description,c.kind,c.age_min,c.age_max,COALESCE(s.name,'General') AS subject,EXISTS(SELECT 1 FROM community_memberships m WHERE m.community_id=c.id AND m.user_id=? AND m.status='active') AS is_member,(SELECT COUNT(*) FROM discussions d WHERE d.community_id=c.id) AS discussion_count,(SELECT COUNT(*) FROM community_chat_messages m WHERE m.community_id=c.id) AS chat_count,(SELECT COUNT(*) FROM community_memberships m WHERE m.community_id=c.id AND m.status='active') AS member_count FROM communities c LEFT JOIN subjects s ON s.id=c.subject_id WHERE c.age_min<=? AND c.age_max>=? ORDER BY CASE c.kind WHEN 'general' THEN 0 ELSE 1 END,c.name", (user["id"] if user else "", age, age)).fetchall()
        return [dict(row) for row in rows]


def join_community(user: Dict[str, Any], community_id: str) -> Dict[str, Any]:
    policy.require_social(user)
    age = policy.age(user)
    with db() as connection:
        if not connection.execute("SELECT 1 FROM communities WHERE id=? AND age_min<=? AND age_max>=?", (community_id, age, age)).fetchone():
            raise LookupError("Community not found for this learner.")
        connection.execute("INSERT INTO community_memberships(community_id,user_id,status,joined_at) VALUES(?,?,'active',CURRENT_TIMESTAMP) ON CONFLICT(community_id,user_id) DO UPDATE SET status='active',joined_at=CURRENT_TIMESTAMP", (community_id, user["id"]))
        return {"joined": True, "community_id": community_id}


def discussions(user: Dict[str, Any], community_id: str) -> List[Dict[str, Any]]:
    policy.require_social(user)
    author, author_values = policy.visible_author(user)
    reposter, reposter_values = policy.visible_author(user, "ru")
    with db() as connection:
        if not policy.is_member(connection, user, community_id):
            raise PermissionError("Join this community before opening its discussions.")
        rows = connection.execute("""WITH feed AS (
            SELECT d.*,d.created_at AS feed_at,NULL AS reposted_by,NULL AS reposted_by_name,d.id AS feed_key FROM discussions d WHERE d.community_id=?
            UNION ALL
            SELECT d.*,r.created_at AS feed_at,r.user_id AS reposted_by,ru.display_name AS reposted_by_name,d.id||'-repost-'||r.user_id AS feed_key
              FROM community_post_reposts r JOIN discussions d ON d.id=r.discussion_id JOIN users ru ON ru.id=r.user_id WHERE d.community_id=? AND""" + reposter + """
          )
          SELECT f.id,f.feed_key,f.feed_at,f.reposted_by,f.reposted_by_name,f.title,f.body,f.mentions,f.attachments,f.created_at,f.updated_at,u.id AS user_id,u.display_name,p.handle,
            (SELECT COUNT(*) FROM community_post_comments c WHERE c.discussion_id=f.id) AS reply_count,
            (SELECT COUNT(*) FROM community_post_reactions r WHERE r.discussion_id=f.id AND r.reaction='like') AS like_count,
            EXISTS(SELECT 1 FROM community_post_reactions r WHERE r.discussion_id=f.id AND r.user_id=? AND r.reaction='like') AS is_liked,
            (SELECT COUNT(*) FROM community_post_reposts r WHERE r.discussion_id=f.id) AS repost_count,
            EXISTS(SELECT 1 FROM community_post_reposts r WHERE r.discussion_id=f.id AND r.user_id=?) AS is_reposted
          FROM feed f JOIN users u ON u.id=f.user_id LEFT JOIN community_profiles p ON p.user_id=u.id
          WHERE""" + author + "AND" + policy.not_hidden("post", "f.id") + "ORDER BY f.feed_at DESC LIMIT 50", (community_id, community_id, *reposter_values, user["id"], user["id"], *author_values)).fetchall()
        return [{**dict(row), "mentions": json.loads(row["mentions"] or "[]"), "attachments": json.loads(row["attachments"] or "[]")} for row in rows]


def create_discussion(user: Dict[str, Any], community_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
    title, body = str(data.get("title", "")).strip(), str(data.get("body", "")).strip()
    attachment_ids = data.get("attachments", [])
    if not title or len(title) > 180 or len(body) > 5000 or not isinstance(attachment_ids, list) or len(attachment_ids) > 5 or (not body and not attachment_ids):
        raise ValueError("A post needs a title, text under 5000 characters, or an attachment (up to 5 files).")
    policy.require_social(user)
    policy.check_text(user, title, body)
    discussion_id = str(uuid.uuid4())
    with db() as connection:
        if not policy.is_member(connection, user, community_id):
            raise PermissionError("Join this community before posting.")
        mentions = _resolve_community_mentions(connection, user, community_id, body)
        attachments = _claim_community_files(connection, community_id, user["id"], attachment_ids, "post", discussion_id)
        connection.execute("INSERT INTO discussions(id,community_id,user_id,title,body,mentions,attachments) VALUES(?,?,?,?,?,?,?)", (discussion_id, community_id, user["id"], title, body, json.dumps(mentions), json.dumps(attachments)))
        _notify_mentions(connection, mentions, user, discussion_id, "post")
    integrations.notify_slack("community post", discussion_id)
    return {"id": discussion_id, "title": title, "body": body, "display_name": user["display_name"], "user_id": user["id"], "mentions": mentions, "attachments": attachments}


def _ensure_community_profile(connection, user_id: str, display_name: str = "") -> Dict[str, Any]:
    row = connection.execute("SELECT handle,bio FROM community_profiles WHERE user_id=?", (user_id,)).fetchone()
    if row:
        return dict(row)
    if not display_name:
        found = connection.execute("SELECT display_name FROM users WHERE id=?", (user_id,)).fetchone()
        display_name = found[0] if found else "learner"
    base = re.sub(r"[^a-z0-9]+", "-", display_name.casefold()).strip("-")[:18] or "learner"
    handle = base + "-" + re.sub(r"[^a-z0-9]", "", user_id.casefold())[-5:]
    connection.execute("INSERT OR IGNORE INTO community_profiles(user_id,handle) VALUES(?,?)", (user_id, handle))
    return dict(connection.execute("SELECT handle,bio FROM community_profiles WHERE user_id=?", (user_id,)).fetchone())


def update_community_profile(user: Dict[str, Any], bio: str) -> Dict[str, Any]:
    bio = str(bio or "").strip()
    if len(bio) > 500:
        raise ValueError("Your profile bio must be under 500 characters.")
    policy.require_social(user)
    policy.check_text(user, bio)
    with db() as connection:
        profile = _ensure_community_profile(connection, user["id"], user["display_name"])
        connection.execute("UPDATE community_profiles SET bio=? WHERE user_id=?", (bio, user["id"]))
        return {"user_id": user["id"], "display_name": user["display_name"], "handle": profile["handle"], "bio": bio}


def community_members(user: Dict[str, Any], community_id: str) -> List[Dict[str, Any]]:
    policy.require_social(user)
    visible, values = policy.visible_author(user)
    age = policy.age(user)
    with db() as connection:
        if not connection.execute("SELECT 1 FROM community_memberships m JOIN communities c ON c.id=m.community_id WHERE m.community_id=? AND m.user_id=? AND m.status='active' AND c.age_min<=? AND c.age_max>=?", (community_id, user["id"], age, age)).fetchone():
            raise PermissionError("Join this community before viewing its members.")
        rows = connection.execute("SELECT u.id,u.display_name,u.age_bracket,p.handle,p.bio,m.joined_at,EXISTS(SELECT 1 FROM community_follows f WHERE f.community_id=m.community_id AND f.follower_id=? AND f.followed_user_id=u.id) AS is_following,(SELECT COUNT(*) FROM community_follows f WHERE f.community_id=m.community_id AND f.followed_user_id=u.id) AS follower_count FROM community_memberships m JOIN users u ON u.id=m.user_id LEFT JOIN community_profiles p ON p.user_id=u.id WHERE m.community_id=? AND m.status='active' AND u.is_active=1 AND" + visible + "AND" + policy.not_hidden("profile", "u.id") + "ORDER BY u.display_name COLLATE NOCASE", (user["id"], community_id, *values)).fetchall()
        result = []
        for row in rows:
            profile = _ensure_community_profile(connection, row["id"], row["display_name"])
            result.append({**dict(row), **profile})
        return result


def _discussion_access(connection, user: Dict[str, Any], discussion_id: str):
    policy.require_social(user)
    visible, values = policy.visible_author(user)
    age = policy.age(user)
    row = connection.execute("SELECT d.id,d.community_id,d.user_id,d.title,d.body,d.mentions FROM discussions d JOIN community_memberships m ON m.community_id=d.community_id AND m.user_id=? AND m.status='active' JOIN communities c ON c.id=d.community_id JOIN users u ON u.id=d.user_id WHERE d.id=? AND c.age_min<=? AND c.age_max>=? AND" + visible + "AND" + policy.not_hidden("post", "d.id"), (user["id"], discussion_id, age, age, *values)).fetchone()
    if not row:
        raise LookupError("This post is not available in your community.")
    return row


def edit_discussion(user: Dict[str, Any], discussion_id: str, data: Dict[str, Any]):
    title, body = str(data.get("title", "")).strip(), str(data.get("body", "")).strip()
    if not title or len(title) > 180 or len(body) > 5000:
        raise ValueError("A post needs a title under 180 characters and text under 5000 characters.")
    policy.check_text(user, title, body)
    with db() as connection:
        post = _discussion_access(connection, user, discussion_id)
        if post["user_id"] != user["id"]:
            raise PermissionError("You can only edit your own posts.")
        mentions = _resolve_community_mentions(connection, user, post["community_id"], body)
        connection.execute("UPDATE discussions SET title=?,body=?,mentions=?,updated_at=CURRENT_TIMESTAMP WHERE id=?", (title, body, json.dumps(mentions), discussion_id))
        _notify_mentions(connection, mentions, user, discussion_id, "post")
    return {"id": discussion_id, "title": title, "body": body, "mentions": mentions, "updated": True}


def community_post_comments(user: Dict[str, Any], discussion_id: str, data: Optional[Dict[str, Any]] = None):
    with db() as connection:
        post = _discussion_access(connection, user, discussion_id)
        if data is None:
            visible, values = policy.visible_author(user)
            rows = connection.execute("SELECT c.id,c.body,c.created_at,u.id AS user_id,u.display_name,p.handle FROM community_post_comments c JOIN users u ON u.id=c.user_id LEFT JOIN community_profiles p ON p.user_id=u.id WHERE c.discussion_id=? AND" + visible + "AND" + policy.not_hidden("comment", "c.id") + "ORDER BY c.created_at,c.rowid LIMIT 100", (discussion_id, *values)).fetchall()
            result = []
            for row in rows:
                profile = _ensure_community_profile(connection, row["user_id"], row["display_name"])
                result.append({**dict(row), **profile})
            return result
        body = str(data.get("body", "")).strip()
        if not body or len(body) > 2000:
            raise ValueError("A comment must contain 1–2000 characters.")
        policy.check_text(user, body)
        comment_id = str(uuid.uuid4())
        connection.execute("INSERT INTO community_post_comments(id,discussion_id,user_id,body) VALUES(?,?,?,?)", (comment_id, discussion_id, user["id"], body))
        owner = post["user_id"]
        if owner != user["id"]:
            connection.execute("INSERT INTO notifications(id,user_id,kind,title,body) VALUES(?,?,'community_comment','New comment on your post',?)", (str(uuid.uuid4()), owner, user["display_name"] + " commented in a community you share."))
    integrations.notify_slack("community comment", comment_id)
    return {"id": comment_id, "discussion_id": discussion_id, "body": body, "user_id": user["id"], "display_name": user["display_name"]}


def react_to_community_post(user: Dict[str, Any], discussion_id: str, like: bool):
    with db() as connection:
        _discussion_access(connection, user, discussion_id)
        if like:
            connection.execute("INSERT OR IGNORE INTO community_post_reactions(discussion_id,user_id,reaction) VALUES(?,?,'like')", (discussion_id, user["id"]))
        else:
            connection.execute("DELETE FROM community_post_reactions WHERE discussion_id=? AND user_id=? AND reaction='like'", (discussion_id, user["id"]))
        count = connection.execute("SELECT COUNT(*) FROM community_post_reactions WHERE discussion_id=? AND reaction='like'", (discussion_id,)).fetchone()[0]
    return {"liked": like, "like_count": count}


def repost_community_post(user: Dict[str, Any], discussion_id: str, data: Dict[str, Any]):
    caption = str(data.get("caption", "")).strip()[:500]
    policy.check_text(user, caption)
    with db() as connection:
        _discussion_access(connection, user, discussion_id)
        connection.execute("INSERT OR IGNORE INTO community_post_reposts(discussion_id,user_id,caption) VALUES(?,?,?)", (discussion_id, user["id"], caption))
        count = connection.execute("SELECT COUNT(*) FROM community_post_reposts WHERE discussion_id=?", (discussion_id,)).fetchone()[0]
    integrations.notify_slack("community repost", discussion_id)
    return {"reposted": True, "repost_count": count}


def follow_community_member(user: Dict[str, Any], community_id: str, target_id: str, follow: bool):
    if target_id == user["id"]:
        raise ValueError("You cannot follow your own profile.")
    policy.require_social(user)
    with db() as connection:
        age = policy.age(user)
        members = connection.execute("SELECT u.id FROM community_memberships a JOIN community_memberships b ON a.community_id=b.community_id JOIN users u ON u.id=b.user_id JOIN communities c ON c.id=a.community_id WHERE a.community_id=? AND a.user_id=? AND a.status='active' AND b.user_id=? AND b.status='active' AND u.age_bracket=? AND c.age_min<=? AND c.age_max>=?", (community_id, user["id"], target_id, user.get("age_bracket", "adult"), age, age)).fetchall()
        if len(members) != 1 or not policy.can_interact(connection, user, target_id):
            raise PermissionError("Follow only learners in a community you share.")
        if follow:
            connection.execute("INSERT OR IGNORE INTO community_follows(community_id,follower_id,followed_user_id) VALUES(?,?,?)", (community_id, user["id"], target_id))
        else:
            connection.execute("DELETE FROM community_follows WHERE community_id=? AND follower_id=? AND followed_user_id=?", (community_id, user["id"], target_id))
        count = connection.execute("SELECT COUNT(*) FROM community_follows WHERE community_id=? AND followed_user_id=?", (community_id, target_id)).fetchone()[0]
    return {"following": follow, "follower_count": count}


def community_profile(user: Dict[str, Any], profile_id: str) -> Dict[str, Any]:
    if profile_id != user["id"]:
        policy.require_social(user)
    with db() as connection:
        hidden = connection.execute("SELECT 1 FROM content_moderation WHERE target_type='profile' AND target_id=?", (profile_id,)).fetchone()
        if profile_id != user["id"] and (hidden or not policy.can_interact(connection, user, profile_id)):
            raise LookupError("This learner profile is not available to you.")
        if profile_id != user["id"] and not connection.execute("""SELECT 1 FROM community_memberships a JOIN community_memberships b ON a.community_id=b.community_id JOIN users target ON target.id=b.user_id WHERE a.user_id=? AND a.status='active' AND b.user_id=? AND b.status='active' AND target.age_bracket=?""", (user["id"], profile_id, user.get("age_bracket", "adult"))).fetchone():
            raise LookupError("This learner profile is not available to you.")
        row = connection.execute("SELECT u.id,u.display_name,u.age_bracket,p.handle,p.bio FROM users u LEFT JOIN community_profiles p ON p.user_id=u.id WHERE u.id=? AND u.is_active=1", (profile_id,)).fetchone()
        if not row:
            raise LookupError("Learner profile not found.")
        profile = _ensure_community_profile(connection, row["id"], row["display_name"])
        return {**dict(row), **profile}


def _resolve_community_mentions(connection, user: Dict[str, Any], community_id: str, text: str) -> List[Dict[str, str]]:
    handles = set(re.findall(r"@([a-z0-9][a-z0-9-]{1,31})", text.casefold()))
    if not handles:
        return []
    result = []
    for handle in handles:
        row = connection.execute("SELECT u.id,u.display_name,p.handle FROM community_profiles p JOIN users u ON u.id=p.user_id JOIN community_memberships m ON m.user_id=u.id WHERE p.handle=? AND m.community_id=? AND m.status='active'", (handle, community_id)).fetchone()
        if row and policy.can_interact(connection, user, row["id"]):
            result.append({"user_id": row["id"], "display_name": row["display_name"], "handle": row["handle"]})
    return result


def _notify_mentions(connection, mentions: List[Dict[str, str]], actor: Dict[str, Any], target_id: str, target_type: str) -> None:
    for mention in mentions:
        if mention["user_id"] != actor["id"]:
            connection.execute("INSERT INTO notifications(id,user_id,kind,title,body) VALUES(?,?,'community_mention',?,?)", (str(uuid.uuid4()), mention["user_id"], "You were mentioned", actor["display_name"] + " mentioned you in a community " + target_type + "."))


def _claim_community_files(connection, community_id: str, user_id: str, file_ids: List[str], target_type: str, target_id: str) -> List[Dict[str, Any]]:
    if not isinstance(file_ids, list) or len(file_ids) > 5 or any(not isinstance(item, str) for item in file_ids):
        raise ValueError("Choose up to 5 valid community files.")
    result = []
    for file_id in file_ids:
        row = connection.execute("SELECT f.*,d.fingerprint FROM community_files f JOIN community_devices d ON d.device_id=f.device_id WHERE f.id=? AND f.community_id=? AND f.uploader_id=? AND f.attached_to_id IS NULL AND f.expires_at>CURRENT_TIMESTAMP AND d.revoked_at IS NULL", (file_id, community_id, user_id)).fetchone()
        if not row:
            raise ValueError("An attachment is expired, already used, or does not belong to this account and community.")
        result.append({"id": row["id"], "file_name": row["file_name"], "mime_type": row["mime_type"], "byte_size": row["byte_size"], "sha256": row["sha256"], "device_fingerprint": row["fingerprint"], "signature_verified": True})
        connection.execute("UPDATE community_files SET attached_to_type=?,attached_to_id=?,expires_at=NULL WHERE id=?", (target_type, target_id, file_id))
    return result


def register_community_device(user: Dict[str, Any], data: Dict[str, Any]) -> Dict[str, Any]:
    device_id = str(data.get("device_id", "")).strip()
    jwk = data.get("public_key")
    if not device_id or len(device_id) > 80 or not isinstance(jwk, dict) or jwk.get("kty") != "EC" or jwk.get("crv") != "P-256":
        raise ValueError("Register a valid P-256 device signing key.")
    try:
        x = base64.urlsafe_b64decode(str(jwk["x"]) + "===")
        y = base64.urlsafe_b64decode(str(jwk["y"]) + "===")
        if len(x) != 32 or len(y) != 32:
            raise ValueError
        ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), b"\x04" + x + y)
    except (KeyError, ValueError, TypeError) as exc:
        raise ValueError("The device public key is malformed.") from exc
    canonical_jwk = {key: str(jwk[key]) for key in ("crv", "kty", "x", "y")}
    jwk_json = json.dumps(canonical_jwk, sort_keys=True, separators=(",", ":"))
    fingerprint = hashlib.sha256(jwk_json.encode("utf-8")).hexdigest()
    with db() as connection:
        existing = connection.execute("SELECT user_id,fingerprint FROM community_devices WHERE device_id=?", (device_id,)).fetchone()
        if existing and (existing["user_id"] != user["id"] or existing["fingerprint"] != fingerprint):
            raise PermissionError("This device identifier is already registered to another key or account.")
        if not existing and connection.execute("SELECT 1 FROM community_devices WHERE user_id=? AND fingerprint=?", (user["id"], fingerprint)).fetchone():
            raise ValueError("This signing key is already registered under another device identifier.")
        # Registering again from a signed-in account makes a revoked device active.
        connection.execute("INSERT INTO community_devices(device_id,user_id,public_key_jwk,fingerprint) VALUES(?,?,?,?) ON CONFLICT(device_id) DO UPDATE SET revoked_at=NULL", (device_id, user["id"], jwk_json, fingerprint))
        return {"device_id": device_id, "fingerprint": fingerprint, "algorithm": "ECDSA P-256 / SHA-256"}


def community_devices(user: Dict[str, Any]) -> List[Dict[str, Any]]:
    with db() as connection:
        return [dict(row) for row in connection.execute("SELECT device_id,fingerprint,created_at,revoked_at FROM community_devices WHERE user_id=? ORDER BY created_at DESC", (user["id"],))]


def revoke_community_device(user: Dict[str, Any], device_id: str) -> Dict[str, Any]:
    with db() as connection:
        result = connection.execute("UPDATE community_devices SET revoked_at=CURRENT_TIMESTAMP WHERE device_id=? AND user_id=? AND revoked_at IS NULL", (device_id, user["id"]))
        if not result.rowcount:
            raise LookupError("Active signing device not found.")
        return {"revoked": True, "device_id": device_id}


_COMMUNITY_FILE_TYPES = {
    ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif", ".webp": "image/webp",
    ".pdf": "application/pdf", ".txt": "text/plain", ".mp3": "audio/mpeg", ".ogg": "audio/ogg", ".wav": "audio/wav",
    ".m4a": "audio/mp4", ".mp4": "video/mp4", ".webm": "video/webm",
}


def _file_magic_matches(name: str, mime: str, content: bytes) -> bool:
    suffix = Path(name).suffix.casefold()
    if suffix == ".png": return content.startswith(b"\x89PNG\r\n\x1a\n")
    if suffix in (".jpg", ".jpeg"): return content.startswith(b"\xff\xd8\xff")
    if suffix == ".gif": return content.startswith((b"GIF87a", b"GIF89a"))
    if suffix == ".webp": return len(content) >= 12 and content[:4] == b"RIFF" and content[8:12] == b"WEBP"
    if suffix == ".pdf": return content.startswith(b"%PDF-")
    if suffix == ".txt":
        try: return b"\x00" not in content and content.decode("utf-8") is not None
        except UnicodeDecodeError: return False
    if suffix in (".ogg",): return content.startswith(b"OggS")
    if suffix == ".wav": return len(content) >= 12 and content[:4] == b"RIFF" and content[8:12] == b"WAVE"
    if suffix == ".mp3": return content.startswith(b"ID3") or (len(content) > 1 and content[0] == 0xff and content[1] & 0xe0 == 0xe0)
    if suffix in (".m4a", ".mp4"): return len(content) >= 12 and content[4:8] == b"ftyp"
    if suffix == ".webm": return content.startswith(b"\x1a\x45\xdf\xa3")
    return False


def upload_community_file(user: Dict[str, Any], data: Dict[str, Any]) -> Dict[str, Any]:
    community_id = str(data.get("community_id", ""))
    device_id = str(data.get("device_id", ""))
    file_name = re.split(r"[/\\]", str(data.get("file_name", "")))[-1].strip()[:120]
    suffix = Path(file_name).suffix.casefold()
    mime_type = str(data.get("mime_type", "")).casefold()
    policy.require_social(user)
    policy.check_text(user, file_name)
    if suffix not in _COMMUNITY_FILE_TYPES or _COMMUNITY_FILE_TYPES[suffix] != mime_type:
        raise ValueError("This file type is not supported. Use an image, audio, video, PDF, or text file.")
    try:
        content = base64.b64decode(str(data.get("content_base64", "")), validate=True)
    except (ValueError, TypeError) as exc:
        raise ValueError("The uploaded file data is invalid.") from exc
    if not content or len(content) > 6_000_000 or not _file_magic_matches(file_name, mime_type, content):
        raise ValueError("The file is empty, larger than 6 MB, or does not match its declared file type.")
    digest = hashlib.sha256(content).hexdigest()
    if str(data.get("sha256", "")).casefold() != digest:
        raise ValueError("The file hash did not match its contents.")
    signed_payload = json.dumps({"community_id": community_id, "device_id": device_id, "file_name": file_name, "mime_type": mime_type, "size": len(content), "sha256": digest}, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    with db() as connection:
        age = policy.age(user)
        if not connection.execute("SELECT 1 FROM community_memberships m JOIN communities c ON c.id=m.community_id WHERE m.community_id=? AND m.user_id=? AND m.status='active' AND c.age_min<=? AND c.age_max>=?", (community_id, user["id"], age, age)).fetchone():
            raise PermissionError("Join this community before sharing a file.")
        device = connection.execute("SELECT public_key_jwk,fingerprint FROM community_devices WHERE device_id=? AND user_id=? AND revoked_at IS NULL", (device_id, user["id"])).fetchone()
        if not device:
            raise PermissionError("Register this device before signing a community file.")
        try:
            jwk = json.loads(device["public_key_jwk"])
            x, y = base64.urlsafe_b64decode(jwk["x"] + "==="), base64.urlsafe_b64decode(jwk["y"] + "===")
            public_key = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), b"\x04" + x + y)
            signature_raw = base64.b64decode(str(data.get("signature", "")), validate=True)
            if len(signature_raw) != 64:
                raise ValueError("Invalid signature length.")
            der_signature = utils.encode_dss_signature(int.from_bytes(signature_raw[:32], "big"), int.from_bytes(signature_raw[32:], "big"))
            public_key.verify(der_signature, signed_payload, ec.ECDSA(hashes.SHA256()))
        except (InvalidSignature, ValueError, KeyError, TypeError) as exc:
            raise ValueError("The device signature is invalid; this file was not accepted.") from exc
        expired = connection.execute("SELECT storage_key FROM community_files WHERE uploader_id=? AND attached_to_id IS NULL AND expires_at<=CURRENT_TIMESTAMP", (user["id"],)).fetchall()
        root = Path(settings.database_path).parent / "community_uploads"
        for old in expired:
            (root / old["storage_key"]).unlink(missing_ok=True)
        connection.execute("DELETE FROM community_files WHERE uploader_id=? AND attached_to_id IS NULL AND expires_at<=CURRENT_TIMESTAMP", (user["id"],))
        file_id, storage_key = str(uuid.uuid4()), uuid.uuid4().hex
        root.mkdir(parents=True, exist_ok=True)
        file_path = root / storage_key
        file_path.write_bytes(content)
        try:
            connection.execute("INSERT INTO community_files(id,community_id,uploader_id,device_id,file_name,mime_type,byte_size,sha256,signature,storage_key,expires_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)", (file_id, community_id, user["id"], device_id, file_name, mime_type, len(content), digest, str(data["signature"]), storage_key, (datetime.now(timezone.utc) + timedelta(hours=1)).strftime("%Y-%m-%d %H:%M:%S")))
        except Exception:
            file_path.unlink(missing_ok=True)
            raise
        return {"id": file_id, "file_name": file_name, "mime_type": mime_type, "byte_size": len(content), "sha256": digest, "device_fingerprint": device["fingerprint"], "signature_verified": True}


def community_file(user: Dict[str, Any], file_id: str) -> Dict[str, Any]:
    policy.require_social(user)
    with db() as connection:
        row = connection.execute("""SELECT f.*,d.fingerprint FROM community_files f JOIN community_devices d ON d.device_id=f.device_id
            JOIN community_memberships m ON m.community_id=f.community_id AND m.user_id=? AND m.status='active'
            WHERE f.id=? AND f.attached_to_id IS NOT NULL AND
            (f.attached_to_type<>'direct_message' OR EXISTS(SELECT 1 FROM community_direct_messages dm WHERE dm.id=f.attached_to_id AND (dm.sender_id=? OR dm.recipient_id=?)))""", (user["id"], file_id, user["id"], user["id"])).fetchone()
        hidden = connection.execute("SELECT 1 FROM content_moderation WHERE (target_type='file' AND target_id=?) OR (target_type=? AND target_id=?)", (file_id, row["attached_to_type"], row["attached_to_id"])).fetchone() if row else None
        if not row or hidden or not policy.is_member(connection, user, row["community_id"]) or not policy.can_interact(connection, user, row["uploader_id"]):
            raise LookupError("Community file not found.")
        storage = Path(settings.database_path).parent / "community_uploads" / row["storage_key"]
        if not storage.is_file():
            raise LookupError("Community file is no longer available.")
        content = storage.read_bytes()
        if len(content) != row["byte_size"] or hashlib.sha256(content).hexdigest() != row["sha256"]:
            raise ValueError("File integrity check failed. Do not use this attachment.")
        return {"id": row["id"], "file_name": row["file_name"], "mime_type": row["mime_type"], "byte_size": row["byte_size"], "sha256": row["sha256"], "device_fingerprint": row["fingerprint"], "signature_verified": True, "content_base64": base64.b64encode(content).decode("ascii")}


def _community_can_chat(connection, user: Dict[str, Any], community_id: str) -> bool:
    policy.require_social(user)
    return policy.is_member(connection, user, community_id)


def community_chat(user: Dict[str, Any], community_id: str, data: Optional[Dict[str, Any]] = None) -> Any:
    with db() as connection:
        if not _community_can_chat(connection, user, community_id):
            raise PermissionError("Join this community before using its chat.")
        if data is None:
            visible, values = policy.visible_author(user)
            rows = connection.execute("SELECT m.id,m.body,m.mentions,m.attachments,m.created_at,u.id AS user_id,u.display_name,p.handle FROM community_chat_messages m JOIN users u ON u.id=m.sender_id LEFT JOIN community_profiles p ON p.user_id=u.id WHERE m.community_id=? AND" + visible + "AND" + policy.not_hidden("chat", "m.id") + "ORDER BY m.created_at DESC,m.rowid DESC LIMIT 60", (community_id, *values)).fetchall()
            result = []
            for row in reversed(rows):
                profile = _ensure_community_profile(connection, row["user_id"], row["display_name"])
                result.append({**dict(row), **profile, "mentions": json.loads(row["mentions"] or "[]"), "attachments": json.loads(row["attachments"] or "[]")})
            return result
        body = str(data.get("body", "")).strip()
        file_ids = data.get("attachments", [])
        if len(body) > 4000 or not isinstance(file_ids, list) or len(file_ids) > 5 or (not body and not file_ids):
            raise ValueError("A chat message needs text under 4000 characters or an attachment (up to 5 files).")
        policy.check_text(user, body)
        message_id = str(uuid.uuid4())
        mentions = _resolve_community_mentions(connection, user, community_id, body)
        attachments = _claim_community_files(connection, community_id, user["id"], file_ids, "chat", message_id)
        connection.execute("INSERT INTO community_chat_messages(id,community_id,sender_id,body,mentions,attachments) VALUES(?,?,?,?,?,?)", (message_id, community_id, user["id"], body, json.dumps(mentions), json.dumps(attachments)))
        _notify_mentions(connection, mentions, user, message_id, "chat message")
        return {"id": message_id, "community_id": community_id, "body": body, "mentions": mentions, "attachments": attachments, "user_id": user["id"], "display_name": user["display_name"]}


def direct_messages(user: Dict[str, Any], peer_id: str, community_id: str, data: Optional[Dict[str, Any]] = None) -> Any:
    with db() as connection:
        if peer_id == user["id"] or not _community_can_chat(connection, user, community_id) or not connection.execute("SELECT 1 FROM community_memberships WHERE community_id=? AND user_id=? AND status='active'", (community_id, peer_id)).fetchone():
            raise PermissionError("Direct messages are available between members of the same community.")
        if not policy.can_interact(connection, user, peer_id):
            raise PermissionError("You cannot exchange direct messages with this learner.")
        if data is None:
            rows = connection.execute("SELECT d.id,d.community_id,d.sender_id,d.recipient_id,d.body,d.attachments,d.created_at,d.read_at,u.display_name,p.handle FROM community_direct_messages d JOIN users u ON u.id=d.sender_id LEFT JOIN community_profiles p ON p.user_id=u.id WHERE d.community_id=? AND ((d.sender_id=? AND d.recipient_id=?) OR (d.sender_id=? AND d.recipient_id=?)) AND" + policy.not_hidden("direct_message", "d.id") + "ORDER BY d.created_at DESC,d.rowid DESC LIMIT 60", (community_id, user["id"], peer_id, peer_id, user["id"])).fetchall()
            return [{**dict(row), "attachments": json.loads(row["attachments"] or "[]")} for row in reversed(rows)]
        body = str(data.get("body", "")).strip()
        file_ids = data.get("attachments", [])
        if len(body) > 4000 or not isinstance(file_ids, list) or len(file_ids) > 5 or (not body and not file_ids):
            raise ValueError("A direct message needs text under 4000 characters or an attachment (up to 5 files).")
        policy.check_text(user, body)
        message_id = str(uuid.uuid4())
        attachments = _claim_community_files(connection, community_id, user["id"], file_ids, "direct_message", message_id)
        connection.execute("INSERT INTO community_direct_messages(id,community_id,sender_id,recipient_id,body,attachments) VALUES(?,?,?,?,?,?)", (message_id, community_id, user["id"], peer_id, body, json.dumps(attachments)))
        connection.execute("INSERT INTO notifications(id,user_id,kind,title,body) VALUES(?,?,'community_dm',?,?)", (str(uuid.uuid4()), peer_id, "New community message", user["display_name"] + " sent you a direct message."))
        return {"id": message_id, "community_id": community_id, "sender_id": user["id"], "recipient_id": peer_id, "body": body, "attachments": attachments, "display_name": user["display_name"]}


# Browsers slow timers in background tabs to about once a minute, so allow two missed polls.
ROOM_TIMEOUT = "-150 seconds"
ROOM_IDLE = "-15 minutes"
ROOM_NO_SHOW = "-24 hours"


def _sweep_rooms(connection) -> None:
    """Release places held by people who disconnected, and finish rooms nobody is using."""
    connection.execute("""UPDATE session_participants SET status='left',timed_out=1,updated_at=CURRENT_TIMESTAMP
        WHERE status='joined' AND COALESCE(last_seen_at,updated_at)<datetime('now',?)
        AND session_id IN (SELECT id FROM live_sessions WHERE status='live')""", (ROOM_TIMEOUT,))
    connection.execute("""UPDATE live_sessions SET status='completed',ends_at=COALESCE(ends_at,CURRENT_TIMESTAMP)
        WHERE status='live' AND MAX(datetime(starts_at),COALESCE(last_active_at,'')) <datetime('now',?)
        AND NOT EXISTS(SELECT 1 FROM session_participants p WHERE p.session_id=live_sessions.id AND p.status='joined')""", (ROOM_IDLE,))
    connection.execute("UPDATE live_sessions SET status='completed' WHERE status='scheduled' AND datetime(starts_at)<datetime('now',?)", (ROOM_NO_SHOW,))


def _open_room(connection, user: Dict[str, Any], session_id: str):
    """Find an open room this person may take part in."""
    policy.require_social(user)
    visible, values = policy.visible_author(user)
    row = connection.execute("SELECT l.id,l.capacity,l.status,l.hosting_mode,l.educator_id FROM live_sessions l JOIN users u ON u.id=l.educator_id WHERE l.id=? AND l.status IN ('scheduled','live') AND" + visible + "AND" + policy.not_hidden("room", "l.id"), (session_id, *values)).fetchone()
    if not row:
        raise LookupError("This study room is not available.")
    return row


def _require_place(connection, session, user_id: str) -> None:
    taken = connection.execute("SELECT COUNT(*) FROM session_participants WHERE session_id=? AND status IN ('joined','accepted') AND user_id<>?", (session["id"], user_id)).fetchone()[0]
    if taken >= session["capacity"]:
        raise ValueError("This study room is full.")


def _require_no_blocks(connection, user: Dict[str, Any], session_id: str) -> None:
    people = connection.execute("SELECT user_id FROM session_participants WHERE session_id=? AND status IN ('joined','accepted')", (session_id,)).fetchall()
    if any(not policy.can_interact(connection, user, row["user_id"]) for row in people):
        raise PermissionError("This study room is not available to you.")


def live_sessions(user: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    with db() as connection:
        _sweep_rooms(connection)
        known = bool(user and policy.can_browse(user))
        viewer = user if known else {"id": "", "age_bracket": "adult"}
        visible, values = policy.visible_author(viewer)
        rows = connection.execute("SELECT l.id,l.title,l.description,l.provider,l.starts_at,l.ends_at,l.capacity,l.status,l.hosting_mode,l.educator_id AS host_id,u.display_name AS host,(SELECT COUNT(*) FROM session_participants p WHERE p.session_id=l.id AND p.status='joined') AS attendee_count,(SELECT p.status FROM session_participants p WHERE p.session_id=l.id AND p.user_id=?) AS my_status,CASE WHEN l.educator_id=? THEN 1 ELSE 0 END AS is_host FROM live_sessions l JOIN users u ON u.id=l.educator_id WHERE l.status IN ('scheduled','live') AND" + visible + "AND" + policy.not_hidden("room", "l.id") + "ORDER BY l.starts_at LIMIT 50", (viewer["id"], viewer["id"], *values)).fetchall()
        # Guests can see what is on, but not who is hosting it.
        return [dict(row) if known else {**dict(row), "host": "a LearnMate learner", "host_id": None} for row in rows]


def create_live_session(user: Dict[str, Any], data: Dict[str, Any]) -> Dict[str, Any]:
    title = str(data.get("title", "")).strip()
    description = str(data.get("description", "")).strip()[:1000]
    if not title or len(title) > 160:
        raise ValueError("Session title is required and must be under 160 characters.")
    try:
        start = datetime.fromisoformat(str(data.get("starts_at", "")).strip().replace("Z", "+00:00"))
        starts_at = (start if start.tzinfo else start.replace(tzinfo=timezone.utc)).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    except (ValueError, OverflowError) as exc:
        raise ValueError("starts_at must be an ISO 8601 date and time.") from exc
    capacity = integer(data.get("capacity", 6), "Capacity", 2, 6, clamp=True)
    hosting_mode = str(data.get("hosting_mode", "single_host"))
    if hosting_mode not in ("single_host", "multi_host"):
        raise ValueError("hosting_mode must be single_host or multi_host.")
    policy.require_social(user)
    policy.check_text(user, title, description)
    session_id = str(uuid.uuid4())
    with db() as connection:
        connection.execute("INSERT INTO live_sessions(id,educator_id,provider,provider_meeting_id,starts_at,title,description,capacity,status,hosting_mode) VALUES(?,?,'webrtc',NULL,?,?,?,?, 'scheduled',?)", (session_id, user["id"], starts_at, title, description, capacity, hosting_mode))
        connection.execute("INSERT INTO session_participants(session_id,user_id,status) VALUES(?,?,'joined')", (session_id, user["id"]))
        return {"id": session_id, "title": title, "description": description, "starts_at": starts_at, "capacity": capacity, "status": "scheduled", "hosting_mode": hosting_mode, "host": user["display_name"], "host_id": user["id"], "my_status": "joined", "is_host": True}


def join_live_session(user: Dict[str, Any], session_id: str) -> Dict[str, Any]:
    with db(immediate=True) as connection:
        _sweep_rooms(connection)
        session = _open_room(connection, user, session_id)
        if session["educator_id"] == user["id"]:
            return {"requested": False, "host": True, "status": "accepted", "session_id": session_id}
        _require_no_blocks(connection, user, session_id)
        current = connection.execute("SELECT status,timed_out FROM session_participants WHERE session_id=? AND user_id=?", (session_id, user["id"])).fetchone()
        if current and current["status"] == "left" and current["timed_out"]:
            return {"requested": False, "status": "accepted", "session_id": session_id}
        if current and current["status"] in ("requested", "accepted", "joined"):
            return {"requested": current["status"] == "requested", "status": current["status"], "session_id": session_id}
        _require_place(connection, session, user["id"])
        connection.execute("INSERT INTO session_participants(session_id,user_id,status) VALUES(?,?,'requested') ON CONFLICT(session_id,user_id) DO UPDATE SET status='requested',timed_out=0,requested_at=CURRENT_TIMESTAMP,updated_at=CURRENT_TIMESTAMP", (session_id, user["id"]))
        return {"requested": True, "status": "requested", "session_id": session_id}


def session_decide(user: Dict[str, Any], session_id: str, participant_id: str, decision: str) -> Dict[str, Any]:
    if decision not in ("accept", "decline"):
        raise ValueError("decision must be accept or decline.")
    with db(immediate=True) as connection:
        _sweep_rooms(connection)
        session = _open_room(connection, user, session_id)
        if session["educator_id"] != user["id"]:
            raise PermissionError("Only the host can accept or decline join requests.")
        target = connection.execute("SELECT status FROM session_participants WHERE session_id=? AND user_id=?", (session_id, participant_id)).fetchone()
        if not target or target["status"] != "requested":
            raise LookupError("There is no pending request for this learner.")
        if decision == "accept":
            if not policy.can_interact(connection, user, participant_id):
                raise PermissionError("This learner cannot join your study room.")
            _require_place(connection, session, participant_id)
        state = "accepted" if decision == "accept" else "declined"
        connection.execute("UPDATE session_participants SET status=?,updated_at=CURRENT_TIMESTAMP WHERE session_id=? AND user_id=?", (state, session_id, participant_id))
        return {"session_id": session_id, "user_id": participant_id, "status": state}


def session_join_accepted(user: Dict[str, Any], session_id: str) -> Dict[str, Any]:
    with db(immediate=True) as connection:
        _sweep_rooms(connection)
        session = _open_room(connection, user, session_id)
        participant = connection.execute("SELECT status,timed_out FROM session_participants WHERE session_id=? AND user_id=?", (session_id, user["id"])).fetchone()
        returning = participant and participant["status"] == "left" and participant["timed_out"]
        if session["educator_id"] != user["id"] and not returning and (not participant or participant["status"] not in ("accepted", "joined")):
            raise PermissionError("Wait for the host to accept your join request.")
        _require_no_blocks(connection, user, session_id)
        _require_place(connection, session, user["id"])
        connection.execute("INSERT INTO session_participants(session_id,user_id,status,last_seen_at) VALUES(?,?,'joined',CURRENT_TIMESTAMP) ON CONFLICT(session_id,user_id) DO UPDATE SET status='joined',timed_out=0,last_seen_at=CURRENT_TIMESTAMP,updated_at=CURRENT_TIMESTAMP", (session_id, user["id"]))
        connection.execute("INSERT INTO attendance_records(session_id,user_id,joined_at,left_at) VALUES(?,?,CURRENT_TIMESTAMP,NULL) ON CONFLICT(session_id,user_id) DO UPDATE SET joined_at=CURRENT_TIMESTAMP,left_at=NULL", (session_id, user["id"]))
        connection.execute("UPDATE live_sessions SET status='live',last_active_at=CURRENT_TIMESTAMP WHERE id=?", (session_id,))
        cursor = connection.execute("SELECT COALESCE(MAX(id),0) FROM session_signals WHERE session_id=?", (session_id,)).fetchone()[0]
        return {"joined": True, "session_id": session_id, "cursor": cursor}


def session_leave(user: Dict[str, Any], session_id: str) -> Dict[str, Any]:
    with db() as connection:
        row = connection.execute("UPDATE session_participants SET status='left',timed_out=0,updated_at=CURRENT_TIMESTAMP WHERE session_id=? AND user_id=? AND status='joined'", (session_id, user["id"]))
        if not row.rowcount:
            raise LookupError("You are not in this study room.")
        connection.execute("UPDATE attendance_records SET left_at=CURRENT_TIMESTAMP WHERE session_id=? AND user_id=?", (session_id, user["id"]))
        return {"left": True, "session_id": session_id}


def end_live_session(user: Dict[str, Any], session_id: str) -> Dict[str, Any]:
    with db() as connection:
        if not connection.execute("UPDATE live_sessions SET status='completed',ends_at=CURRENT_TIMESTAMP WHERE id=? AND educator_id=? AND status IN ('scheduled','live')", (session_id, user["id"])).rowcount:
            raise LookupError("You are not hosting an open study room with this link.")
        connection.execute("UPDATE session_participants SET status='left',timed_out=0,updated_at=CURRENT_TIMESTAMP WHERE session_id=? AND status IN ('joined','accepted','requested')", (session_id,))
        connection.execute("UPDATE attendance_records SET left_at=CURRENT_TIMESTAMP WHERE session_id=? AND left_at IS NULL", (session_id,))
        return {"ended": True, "session_id": session_id}


def ice_config(user: Dict[str, Any]) -> Dict[str, Any]:
    """Connection servers for a video call, with a one-hour TURN credential when TURN is set up."""
    servers: List[Dict[str, Any]] = [{"urls": ["stun:stun.l.google.com:19302"]}]
    if settings.webrtc_turn_url and settings.webrtc_turn_shared_secret:
        username = "%d:%s" % (int(time.time()) + 3600, user["id"])
        credential = base64.b64encode(hmac.new(settings.webrtc_turn_shared_secret.encode("utf-8"), username.encode("utf-8"), hashlib.sha1).digest()).decode("ascii")
        servers.append({"urls": [settings.webrtc_turn_url], "username": username, "credential": credential})
    return {"ice_servers": servers, "turn_configured": len(servers) > 1}


def _require_in_room(connection, user: Dict[str, Any], session_id: str):
    session = _open_room(connection, user, session_id)
    if not connection.execute("SELECT 1 FROM session_participants WHERE session_id=? AND user_id=? AND status='joined'", (session_id, user["id"])).fetchone():
        raise PermissionError("Join this room before connecting.")
    return session


def _consent(connection, session_id: str) -> Dict[str, bool]:
    """Consent of everyone who has been in the room, including people who already left."""
    rows = connection.execute("SELECT a.user_id,COALESCE(c.granted,0) AS granted FROM attendance_records a LEFT JOIN session_transcript_consents c ON c.session_id=a.session_id AND c.user_id=a.user_id WHERE a.session_id=?", (session_id,)).fetchall()
    return {row["user_id"]: bool(row["granted"]) for row in rows}


def session_room_state(user: Dict[str, Any], session_id: str, after_id: int = 0) -> Dict[str, Any]:
    with db() as connection:
        session = _require_in_room(connection, user, session_id)
        connection.execute("UPDATE session_participants SET last_seen_at=CURRENT_TIMESTAMP WHERE session_id=? AND user_id=?", (session_id, user["id"]))
        connection.execute("UPDATE live_sessions SET last_active_at=CURRENT_TIMESTAMP WHERE id=?", (session_id,))
        _sweep_rooms(connection)
        consent = _consent(connection, session_id)
        people = connection.execute("SELECT p.user_id AS id,u.display_name,p.status,p.updated_at FROM session_participants p JOIN users u ON u.id=p.user_id WHERE p.session_id=? AND p.status IN ('joined','requested') ORDER BY p.requested_at,p.rowid", (session_id,)).fetchall()
        signals = connection.execute("SELECT id,sender_id,signal_type,payload FROM session_signals WHERE session_id=? AND recipient_id=? AND id>? ORDER BY id LIMIT 80", (session_id, user["id"], max(0, after_id))).fetchall()
        cursor = max([after_id] + [row["id"] for row in signals])
        notes = connection.execute("SELECT notes,updated_at FROM session_notes WHERE session_id=? AND user_id=?", (session_id, user["id"])).fetchone()
        transcript = connection.execute("SELECT id,user_id,transcript,created_at FROM session_transcripts WHERE session_id=? ORDER BY created_at DESC,rowid DESC LIMIT 20", (session_id,)).fetchall()
        return {"session_id": session_id, "hosting_mode": session["hosting_mode"], "host_id": session["educator_id"], "participants": [{**dict(row), "transcript_consent": consent.get(row["id"], False)} for row in people], "transcript_allowed": bool(consent) and all(consent.values()), "signals": [{**dict(row), "payload": json.loads(row["payload"])} for row in signals], "cursor": cursor, "notes": notes["notes"] if notes else "", "transcripts": [dict(row) for row in transcript]}


def session_signal(user: Dict[str, Any], session_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
    peer_id, kind, payload = str(data.get("recipient_id", "")), str(data.get("signal_type", "")), data.get("payload")
    if kind not in ("offer", "answer", "ice") or not isinstance(payload, dict):
        raise ValueError("A valid WebRTC offer, answer, or ICE candidate is required.")
    encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    if len(encoded) > 24000:
        raise ValueError("Signaling message is too large.")
    with db() as connection:
        _require_in_room(connection, user, session_id)
        peer = connection.execute("SELECT status FROM session_participants WHERE session_id=? AND user_id=?", (session_id, peer_id)).fetchone()
        if peer_id == user["id"] or not peer or peer["status"] != "joined" or not policy.can_interact(connection, user, peer_id):
            raise PermissionError("Both learners must be in the room before signaling.")
        connection.execute("DELETE FROM session_signals WHERE created_at<datetime('now','-10 minutes')")
        connection.execute("INSERT INTO session_signals(session_id,sender_id,recipient_id,signal_type,payload) VALUES(?,?,?,?,?)", (session_id, user["id"], peer_id, kind, encoded))
    return {"sent": True}


def session_consent(user: Dict[str, Any], session_id: str, granted: bool) -> Dict[str, Any]:
    with db() as connection:
        _require_in_room(connection, user, session_id)
        connection.execute("INSERT INTO session_transcript_consents(session_id,user_id,granted) VALUES(?,?,?) ON CONFLICT(session_id,user_id) DO UPDATE SET granted=excluded.granted,updated_at=CURRENT_TIMESTAMP", (session_id, user["id"], int(granted)))
        consent = _consent(connection, session_id)
        return {"transcript_consent": granted, "transcript_allowed": bool(consent) and all(consent.values())}


def session_notes(user: Dict[str, Any], session_id: str, notes: Optional[str] = None) -> Dict[str, Any]:
    with db() as connection:
        _require_in_room(connection, user, session_id)
        if notes is not None:
            notes = notes.strip()
            if len(notes) > 20000:
                raise ValueError("Session notes are limited to 20,000 characters.")
            connection.execute("INSERT INTO session_notes(session_id,user_id,notes) VALUES(?,?,?) ON CONFLICT(session_id,user_id) DO UPDATE SET notes=excluded.notes,updated_at=CURRENT_TIMESTAMP", (session_id, user["id"], notes))
        row = connection.execute("SELECT notes,updated_at FROM session_notes WHERE session_id=? AND user_id=?", (session_id, user["id"])).fetchone()
        return dict(row) if row else {"notes": ""}


def session_transcript(user: Dict[str, Any], session_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
    text = str(data.get("transcript", "")).strip()
    if not text or len(text) > 30000:
        raise ValueError("Add transcript text up to 30,000 characters.")
    transcript_id = str(uuid.uuid4())
    with db() as connection:
        _require_in_room(connection, user, session_id)
        consent = _consent(connection, session_id)
        if not consent or not all(consent.values()):
            raise PermissionError("Everyone who has been in this room needs to agree before a transcript is saved.")
        connection.execute("INSERT INTO session_transcripts(id,session_id,user_id,transcript,consent_confirmed) VALUES(?,?,?,?,1)", (transcript_id, session_id, user["id"], text))
        return {"id": transcript_id, "transcript": text, "created_at": datetime.now(timezone.utc).isoformat()}
