"""Answer curation, study guides, labs, documents, generated study tools, quizzes, groups, and study sessions."""

from collections import Counter
from datetime import datetime, timezone
import base64
import json
import re
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from ..config import settings
from ..db import db
from . import training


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

_COMMUNITIES = [("community-science", "Wonder Lab", 13, 17), ("community-make", "Make & Imagine", 13, 17), ("community-study", "Study Commons", 13, 99)]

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
        connection.executemany("INSERT OR IGNORE INTO communities(id,name,subject_id,age_min,age_max,is_moderated) VALUES(?,?,NULL,?,?,1)", _COMMUNITIES)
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
        total = (counts["yes"] or 0) + (counts["no"] or 0)
        status = "community_verified" if (counts["yes"] or 0) >= 3 and (counts["yes"] or 0) / max(total, 1) >= 0.8 else "ai_reviewed"
        connection.execute("UPDATE curated_answers SET verification_status=CASE WHEN verification_status='expert_verified' THEN verification_status ELSE ? END WHERE id=?", (status, answer_id))
        return {"saved": True, "helpful_count": counts["yes"] or 0, "needs_work_count": counts["no"] or 0, "verification_status": status}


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
        return {"id": run_id, "lab_id": lab_id, **fields}


def _insights(text: str) -> Dict[str, Any]:
    words = [w.lower() for w in re.findall(r"[A-Za-z][A-Za-z'-]{3,}", text)]
    stop = {"that", "this", "with", "from", "have", "were", "they", "their", "because", "about", "there", "which", "would", "could", "should", "what", "when", "where", "into", "then", "than", "also", "some", "more", "most", "very", "your", "them", "will", "does", "each", "such", "like", "been", "were", "while", "after", "before", "these", "those"}
    terms = [{"term": term, "count": count} for term, count in Counter(w for w in words if w not in stop).most_common(8)]
    return {"key_terms": terms, "word_count": len(words), "response_length": len(text), "review_hint": "Compare your explanation with the source evidence and note any claim you still want to check."}


def _extract_pdf(data: bytes) -> tuple:
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise RuntimeError("PDF extraction is unavailable until the pypdf dependency is installed.") from exc
    from io import BytesIO
    reader = PdfReader(BytesIO(data), strict=False)
    if len(reader.pages) > 250:
        raise ValueError("PDFs are limited to 250 pages.")
    pages = [page.extract_text() or "" for page in reader.pages]
    text = "\n\n".join(pages)[:150000]
    return len(reader.pages), text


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
            if contribute:
                connection.execute(
                    "INSERT INTO ai_training_contributions(id,user_id,document_id,consent_version,status) VALUES(?,?,?,?, 'pending_review')",
                    (str(uuid.uuid4()), user["id"], document_id, training.CONSENT_VERSION),
                )
    except Exception:
        path.unlink(missing_ok=True)
        raise
    return {"id": document_id, "title": title, "subject": str(data.get("subject", ""))[:80], "tags": tags, "byte_size": len(raw), "page_count": pages, "extraction_status": "complete", "text_characters": len(text), "contribution_status": "pending_review" if contribute else None}


def documents(user: Dict[str, Any]) -> List[Dict[str, Any]]:
    with db() as connection:
        rows = connection.execute("""SELECT d.id,d.title,d.subject,d.tags,d.byte_size,d.page_count,d.extraction_status,d.created_at,
                    c.id AS contribution_id,c.status AS contribution_status
                    FROM learning_documents d LEFT JOIN ai_training_contributions c ON c.document_id=d.id AND c.user_id=d.user_id
                    WHERE d.user_id=? ORDER BY d.created_at DESC""", (user["id"],)).fetchall()
        return [_json_fields(row, ("tags",)) for row in rows]


def save_document_response(user: Dict[str, Any], document_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
    response = str(data.get("response", "")).strip()
    prompt = str(data.get("prompt", "")).strip()[:1000]
    if not response or len(response) > 5000:
        raise ValueError("A response of 1 to 5000 characters is required.")
    response_id = str(uuid.uuid4())
    insight = _insights(response)
    with db() as connection:
        doc = connection.execute("SELECT id,title FROM learning_documents WHERE id=? AND user_id=?", (document_id, user["id"])).fetchone()
        if not doc:
            raise LookupError("PDF not found.")
        contribution = connection.execute("SELECT id,status FROM ai_training_contributions WHERE document_id=? AND user_id=?", (document_id, user["id"])).fetchone()
        if contribution and contribution["status"] != "revoked" and len(prompt) < 5:
            raise ValueError("Add the question your response answers before saving a refinement candidate.")
        connection.execute("INSERT INTO document_responses(id,document_id,user_id,page_number,prompt,selected_text,response,insights) VALUES(?,?,?,?,?,?,?,?)", (response_id, document_id, user["id"], data.get("page_number"), prompt or "My notes and response", str(data.get("selected_text", ""))[:3000], response, json.dumps(insight)))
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
        return {"document_id": doc["id"], "title": doc["title"], "response_count": len(rows), "recurring_terms": [{"term": k, "count": v} for k, v in terms.most_common(10)], "responses": [dict(row) for row in rows], "extracted_text_preview": doc["extracted_text"][:5000]}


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
        review = [{"question_id": question_id, "correct": str(responses.get(question_id, "")) == question["answer_key"], "explanation": question["explanation"]} for question_id, question in expected.items()]
        return {"attempt_id": attempt_id, "score": score, "correct": correct, "total": len(expected), "review": review}


def communities(user: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    age = 16 if user and user.get("age_bracket") == "teen" else (25 if user else 13)
    with db() as connection:
        rows = connection.execute("SELECT c.id,c.name,c.age_min,c.age_max,COALESCE(s.name,'General') AS subject,EXISTS(SELECT 1 FROM community_memberships m WHERE m.community_id=c.id AND m.user_id=? AND m.status='active') AS is_member,(SELECT COUNT(*) FROM discussions d WHERE d.community_id=c.id) AS discussion_count FROM communities c LEFT JOIN subjects s ON s.id=c.subject_id WHERE c.age_min<=? AND c.age_max>=? ORDER BY c.name", (user["id"] if user else "", age, age)).fetchall()
        return [dict(row) for row in rows]


def join_community(user: Dict[str, Any], community_id: str) -> Dict[str, Any]:
    age = 16 if user.get("age_bracket") == "teen" else 25
    with db() as connection:
        if not connection.execute("SELECT 1 FROM communities WHERE id=? AND age_min<=? AND age_max>=?", (community_id, age, age)).fetchone():
            raise LookupError("Community not found for this learner.")
        connection.execute("INSERT INTO community_memberships(community_id,user_id,status) VALUES(?,?,'active') ON CONFLICT(community_id,user_id) DO UPDATE SET status='active'", (community_id, user["id"]))
        return {"joined": True, "community_id": community_id}


def discussions(user: Dict[str, Any], community_id: str) -> List[Dict[str, Any]]:
    with db() as connection:
        if not connection.execute("SELECT 1 FROM community_memberships WHERE community_id=? AND user_id=? AND status='active'", (community_id, user["id"])).fetchone():
            raise PermissionError("Join this community before opening its discussions.")
        rows = connection.execute("SELECT d.id,d.title,d.body,d.created_at,u.display_name,(SELECT COUNT(*) FROM messages m WHERE m.discussion_id=d.id) AS reply_count FROM discussions d JOIN users u ON u.id=d.user_id WHERE d.community_id=? ORDER BY d.created_at DESC LIMIT 50", (community_id,)).fetchall()
        return [dict(row) for row in rows]


def create_discussion(user: Dict[str, Any], community_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
    title, body = str(data.get("title", "")).strip(), str(data.get("body", "")).strip()
    if not title or len(title) > 180 or not body or len(body) > 5000:
        raise ValueError("A discussion needs a title under 180 characters and a body under 5000 characters.")
    discussion_id = str(uuid.uuid4())
    with db() as connection:
        if not connection.execute("SELECT 1 FROM community_memberships WHERE community_id=? AND user_id=? AND status='active'", (community_id, user["id"])).fetchone():
            raise PermissionError("Join this community before posting.")
        connection.execute("INSERT INTO discussions(id,community_id,user_id,title,body) VALUES(?,?,?,?,?)", (discussion_id, community_id, user["id"], title, body))
        return {"id": discussion_id, "title": title, "body": body, "display_name": user["display_name"]}


def live_sessions(user: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    with db() as connection:
        rows = connection.execute("SELECT l.id,l.title,l.description,l.provider,l.starts_at,l.ends_at,l.capacity,l.status,l.hosting_mode,l.educator_id AS host_id,u.display_name AS host,(SELECT COUNT(*) FROM session_participants p WHERE p.session_id=l.id AND p.status='joined') AS attendee_count,(SELECT p.status FROM session_participants p WHERE p.session_id=l.id AND p.user_id=?) AS my_status,CASE WHEN l.educator_id=? THEN 1 ELSE 0 END AS is_host FROM live_sessions l JOIN users u ON u.id=l.educator_id WHERE l.status IN ('scheduled','live') ORDER BY l.starts_at LIMIT 50", (user["id"] if user else "", user["id"] if user else "")).fetchall()
        return [dict(row) for row in rows]


def create_live_session(user: Dict[str, Any], data: Dict[str, Any]) -> Dict[str, Any]:
    title = str(data.get("title", "")).strip()
    starts_at = str(data.get("starts_at", "")).strip()
    description = str(data.get("description", "")).strip()[:1000]
    if not title or len(title) > 160:
        raise ValueError("Session title is required and must be under 160 characters.")
    try:
        datetime.fromisoformat(starts_at.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("starts_at must be an ISO 8601 date and time.") from exc
    capacity = max(2, min(int(data.get("capacity", 6)), 6))
    hosting_mode = str(data.get("hosting_mode", "single_host"))
    if hosting_mode not in ("single_host", "multi_host"):
        raise ValueError("hosting_mode must be single_host or multi_host.")
    session_id = str(uuid.uuid4())
    with db() as connection:
        connection.execute("INSERT INTO live_sessions(id,educator_id,provider,provider_meeting_id,starts_at,title,description,capacity,status,hosting_mode) VALUES(?,?,'webrtc',NULL,?,?,?,?, 'scheduled',?)", (session_id, user["id"], starts_at, title, description, capacity, hosting_mode))
        connection.execute("INSERT INTO session_participants(session_id,user_id,status) VALUES(?,?,'joined')", (session_id, user["id"]))
        return {"id": session_id, "title": title, "description": description, "starts_at": starts_at, "capacity": capacity, "status": "scheduled", "hosting_mode": hosting_mode, "host": user["display_name"], "host_id": user["id"], "my_status": "joined", "is_host": True}


def join_live_session(user: Dict[str, Any], session_id: str) -> Dict[str, Any]:
    with db() as connection:
        session = connection.execute("SELECT id,capacity,status,educator_id FROM live_sessions WHERE id=? AND status IN ('scheduled','live')", (session_id,)).fetchone()
        if not session:
            raise LookupError("This session is not available to join.")
        if session["educator_id"] == user["id"]:
            connection.execute("INSERT INTO session_participants(session_id,user_id,status) VALUES(?,?,'joined') ON CONFLICT(session_id,user_id) DO UPDATE SET status='joined',updated_at=CURRENT_TIMESTAMP", (session_id, user["id"]))
            return {"requested": False, "host": True, "status": "joined", "session_id": session_id}
        current = connection.execute("SELECT status FROM session_participants WHERE session_id=? AND user_id=?", (session_id, user["id"])).fetchone()
        if current and current["status"] in ("requested", "accepted", "joined"):
            return {"requested": current["status"] == "requested", "status": current["status"], "session_id": session_id}
        count = connection.execute("SELECT COUNT(*) FROM session_participants WHERE session_id=? AND status IN ('joined','accepted')", (session_id,)).fetchone()[0]
        if count >= session["capacity"]:
            raise ValueError("This study room has reached its six-person limit.")
        connection.execute("INSERT INTO session_participants(session_id,user_id,status) VALUES(?,?,'requested') ON CONFLICT(session_id,user_id) DO UPDATE SET status='requested',requested_at=CURRENT_TIMESTAMP,updated_at=CURRENT_TIMESTAMP", (session_id, user["id"]))
        return {"requested": True, "status": "requested", "session_id": session_id}


def session_decide(user: Dict[str, Any], session_id: str, participant_id: str, decision: str) -> Dict[str, Any]:
    if decision not in ("accept", "decline"):
        raise ValueError("decision must be accept or decline.")
    with db() as connection:
        session = connection.execute("SELECT educator_id,capacity FROM live_sessions WHERE id=? AND status IN ('scheduled','live')", (session_id,)).fetchone()
        if not session:
            raise LookupError("Study room not found.")
        if session["educator_id"] != user["id"]:
            raise PermissionError("Only the host can accept or decline join requests.")
        target = connection.execute("SELECT status FROM session_participants WHERE session_id=? AND user_id=?", (session_id, participant_id)).fetchone()
        if not target or target["status"] != "requested":
            raise LookupError("There is no pending request for this learner.")
        if decision == "accept":
            count = connection.execute("SELECT COUNT(*) FROM session_participants WHERE session_id=? AND status IN ('joined','accepted')", (session_id,)).fetchone()[0]
            if count >= session["capacity"]:
                raise ValueError("This study room has reached capacity.")
        state = "accepted" if decision == "accept" else "declined"
        connection.execute("UPDATE session_participants SET status=?,updated_at=CURRENT_TIMESTAMP WHERE session_id=? AND user_id=?", (state, session_id, participant_id))
        return {"session_id": session_id, "user_id": participant_id, "status": state}


def session_join_accepted(user: Dict[str, Any], session_id: str) -> Dict[str, Any]:
    with db() as connection:
        session = connection.execute("SELECT capacity,status FROM live_sessions WHERE id=? AND status IN ('scheduled','live')", (session_id,)).fetchone()
        if not session:
            raise LookupError("Study room is not open.")
        participant = connection.execute("SELECT status FROM session_participants WHERE session_id=? AND user_id=?", (session_id, user["id"])).fetchone()
        if not participant or participant["status"] not in ("accepted", "joined"):
            raise PermissionError("Wait for the host to accept your join request.")
        count = connection.execute("SELECT COUNT(*) FROM session_participants WHERE session_id=? AND status='joined'", (session_id,)).fetchone()[0]
        if participant["status"] != "joined" and count >= session["capacity"]:
            raise ValueError("This study room has reached capacity.")
        connection.execute("UPDATE session_participants SET status='joined',updated_at=CURRENT_TIMESTAMP WHERE session_id=? AND user_id=?", (session_id, user["id"]))
        connection.execute("INSERT INTO attendance_records(session_id,user_id,joined_at,left_at) VALUES(?,?,CURRENT_TIMESTAMP,NULL) ON CONFLICT(session_id,user_id) DO UPDATE SET joined_at=CURRENT_TIMESTAMP,left_at=NULL", (session_id, user["id"]))
        connection.execute("UPDATE live_sessions SET status='live' WHERE id=? AND status='scheduled'", (session_id,))
        return {"joined": True, "session_id": session_id}


def session_leave(user: Dict[str, Any], session_id: str) -> Dict[str, Any]:
    with db() as connection:
        row = connection.execute("UPDATE session_participants SET status='left',updated_at=CURRENT_TIMESTAMP WHERE session_id=? AND user_id=? AND status='joined'", (session_id, user["id"]))
        if not row.rowcount:
            raise LookupError("You are not in this study room.")
        connection.execute("UPDATE attendance_records SET left_at=CURRENT_TIMESTAMP WHERE session_id=? AND user_id=?", (session_id, user["id"]))
        return {"left": True, "session_id": session_id}


def session_room_state(user: Dict[str, Any], session_id: str, after_id: int = 0) -> Dict[str, Any]:
    with db() as connection:
        member = connection.execute("SELECT p.status,l.hosting_mode,l.educator_id,l.status AS session_status FROM session_participants p JOIN live_sessions l ON l.id=p.session_id WHERE p.session_id=? AND p.user_id=?", (session_id, user["id"])).fetchone()
        if not member or member["status"] != "joined":
            raise PermissionError("Join this room before connecting.")
        people = connection.execute("SELECT p.user_id AS id,u.display_name,p.status,p.updated_at FROM session_participants p JOIN users u ON u.id=p.user_id WHERE p.session_id=? AND p.status IN ('joined','requested') ORDER BY p.requested_at", (session_id,)).fetchall()
        signals = connection.execute("SELECT id,sender_id,signal_type,payload FROM session_signals WHERE session_id=? AND recipient_id=? AND id>? ORDER BY id LIMIT 80", (session_id, user["id"], max(0, after_id))).fetchall()
        cursor = max([after_id] + [row["id"] for row in signals])
        notes = connection.execute("SELECT notes,updated_at FROM session_notes WHERE session_id=? AND user_id=?", (session_id, user["id"])).fetchone()
        transcript = connection.execute("SELECT id,user_id,transcript,created_at FROM session_transcripts WHERE session_id=? ORDER BY created_at DESC LIMIT 20", (session_id,)).fetchall()
        return {"session_id": session_id, "hosting_mode": member["hosting_mode"], "host_id": member["educator_id"], "participants": [dict(row) for row in people], "signals": [{**dict(row), "payload": json.loads(row["payload"])} for row in signals], "cursor": cursor, "notes": notes["notes"] if notes else "", "transcripts": [dict(row) for row in transcript]}


def session_signal(user: Dict[str, Any], session_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
    peer_id, kind, payload = str(data.get("recipient_id", "")), str(data.get("signal_type", "")), data.get("payload")
    if kind not in ("offer", "answer", "ice") or not isinstance(payload, dict):
        raise ValueError("A valid WebRTC offer, answer, or ICE candidate is required.")
    encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    if len(encoded) > 24000:
        raise ValueError("Signaling message is too large.")
    with db() as connection:
        statuses = connection.execute("SELECT user_id,status FROM session_participants WHERE session_id=? AND user_id IN (?,?)", (session_id, user["id"], peer_id)).fetchall()
        if len(statuses) != 2 or any(row["status"] != "joined" for row in statuses):
            raise PermissionError("Both learners must be in the room before signaling.")
        connection.execute("INSERT INTO session_signals(session_id,sender_id,recipient_id,signal_type,payload) VALUES(?,?,?,?,?)", (session_id, user["id"], peer_id, kind, encoded))
    return {"sent": True}


def session_notes(user: Dict[str, Any], session_id: str, notes: Optional[str] = None) -> Dict[str, Any]:
    with db() as connection:
        if not connection.execute("SELECT 1 FROM session_participants WHERE session_id=? AND user_id=? AND status='joined'", (session_id, user["id"])).fetchone():
            raise PermissionError("Only current room participants can access these notes.")
        if notes is not None:
            notes = notes.strip()
            if len(notes) > 20000:
                raise ValueError("Session notes are limited to 20,000 characters.")
            connection.execute("INSERT INTO session_notes(session_id,user_id,notes) VALUES(?,?,?) ON CONFLICT(session_id,user_id) DO UPDATE SET notes=excluded.notes,updated_at=CURRENT_TIMESTAMP", (session_id, user["id"], notes))
        row = connection.execute("SELECT notes,updated_at FROM session_notes WHERE session_id=? AND user_id=?", (session_id, user["id"])).fetchone()
        return dict(row) if row else {"notes": ""}


def session_transcript(user: Dict[str, Any], session_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
    text, consent = str(data.get("transcript", "")).strip(), data.get("consent_confirmed")
    if not text or len(text) > 30000:
        raise ValueError("Add transcript text up to 30,000 characters.")
    if consent is not True:
        raise ValueError("Confirm that everyone in the room agreed before saving a transcript.")
    transcript_id = str(uuid.uuid4())
    with db() as connection:
        if not connection.execute("SELECT 1 FROM session_participants WHERE session_id=? AND user_id=? AND status='joined'", (session_id, user["id"])).fetchone():
            raise PermissionError("Only current room participants can save a transcript.")
        connection.execute("INSERT INTO session_transcripts(id,session_id,user_id,transcript,consent_confirmed) VALUES(?,?,?,?,1)", (transcript_id, session_id, user["id"], text))
        return {"id": transcript_id, "transcript": text, "created_at": datetime.now(timezone.utc).isoformat()}
