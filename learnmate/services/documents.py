"""Private PDF library: upload, search, and notes."""

from collections import Counter
import json
import re
import uuid
from pathlib import Path
from typing import Any, BinaryIO, Dict, List, Tuple

from ..db import db
from . import integrations, storage, training
from .paging import FIRST, Listing, Page, fetch
from .validation import integer, json_fields


MAX_BYTES = 8_000_000


def _insights(text: str) -> Dict[str, Any]:
    words = [w.lower() for w in re.findall(r"[A-Za-z][A-Za-z'-]{3,}", text)]
    stop = {"that", "this", "with", "from", "have", "were", "they", "their", "because", "about", "there", "which", "would", "could", "should", "what", "when", "where", "into", "then", "than", "also", "some", "more", "most", "very", "your", "them", "will", "does", "each", "such", "like", "been", "while", "after", "before", "these", "those"}
    terms = [{"term": term, "count": count} for term, count in Counter(w for w in words if w not in stop).most_common(8)]
    return {"key_terms": terms, "word_count": len(words), "response_length": len(text), "review_hint": "Compare your explanation with the source evidence and note any claim you still want to check."}


def _extract_pdf(stream: BinaryIO) -> tuple:
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise RuntimeError("PDF extraction is unavailable until the pypdf dependency is installed.") from exc
    try:
        reader = PdfReader(stream, strict=False)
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


def save_document(user: Dict[str, Any], data: Dict[str, Any], stream: BinaryIO) -> Dict[str, Any]:
    title = str(data.get("title", "")).strip()[:180]
    if not title:
        raise ValueError("Give this PDF a title.")
    contribute = data.get("contribute_for_refinement") is True
    if contribute and data.get("rights_confirmed") is not True:
        raise ValueError("Confirm you have permission to share the material before contributing it.")
    normalized_subject = str(data.get("subject", "")).strip().title()
    if contribute and normalized_subject not in ("Biology", "Chemistry", "Physics"):
        raise ValueError("Choose Biology, Chemistry, or Physics before contributing study material.")
    tags = data.get("tags", [])
    if not isinstance(tags, list) or len(tags) > 20 or not all(isinstance(tag, str) and len(tag) <= 40 for tag in tags):
        raise ValueError("Tags must be a list of up to 20 short labels.")
    size = storage.size_of(stream)
    if size > MAX_BYTES or stream.read(5) != b"%PDF-":
        raise ValueError("Upload a valid PDF of 8 MB or less.")
    pages, text = _extract_pdf(stream)
    extracted_topics = _insights(text).get("key_terms", [])
    document_id = str(uuid.uuid4())
    key = document_id + ".pdf"
    storage.save(storage.DOCUMENTS, key, stream)
    try:
        with db() as connection:
            connection.execute("INSERT INTO learning_documents(id,user_id,title,subject,tags,storage_key,byte_size,page_count,extracted_text,extraction_status) VALUES(?,?,?,?,?,?,?,?,?,?)", (document_id, user["id"], title, str(data.get("subject", ""))[:80], json.dumps(tags), key, size, pages, text, "complete"))
            connection.executemany("INSERT OR IGNORE INTO learning_document_chunks(id,document_id,user_id,chunk_index,content) VALUES(?,?,?,?,?)", [(document_id + ":" + str(index), document_id, user["id"], index, chunk) for index, chunk in enumerate(_document_chunks(text))])
            connection.executemany("INSERT OR IGNORE INTO learning_document_topics(id,document_id,user_id,topic,frequency) VALUES(?,?,?,?,?)", [(str(uuid.uuid4()), document_id, user["id"], item["term"], item["count"]) for item in extracted_topics])
            if contribute:
                connection.execute(
                    "INSERT INTO ai_training_contributions(id,user_id,document_id,consent_version,status) VALUES(?,?,?,?, 'pending_review')",
                    (str(uuid.uuid4()), user["id"], document_id, training.CONSENT_VERSION),
                )
    except Exception:
        storage.delete(storage.DOCUMENTS, key)
        raise
    if contribute:
        integrations.sync_upload_index(document_id, title, normalized_subject, tags, [item["term"] for item in extracted_topics], pages)
    return {"id": document_id, "title": title, "subject": str(data.get("subject", ""))[:80], "tags": tags, "byte_size": size, "page_count": pages, "extraction_status": "complete", "text_characters": len(text), "contribution_status": "pending_review" if contribute else None}


def documents(user: Dict[str, Any], page: Page = FIRST) -> Listing:
    with db() as connection:
        result = fetch(connection, """SELECT d.id,d.title,d.subject,d.tags,d.byte_size,d.page_count,d.extraction_status,d.created_at,
                    c.id AS contribution_id,c.status AS contribution_status
                    FROM learning_documents d LEFT JOIN ai_training_contributions c ON c.document_id=d.id AND c.user_id=d.user_id
                    WHERE d.user_id=?""", (user["id"],), ("d.created_at", "d.rowid"), page, build=lambda row: json_fields(row, ("tags",)))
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


def original_file(user: Dict[str, Any], document_id: str) -> Tuple[Path, str]:
    with db() as connection:
        row = connection.execute("SELECT title,storage_key FROM learning_documents WHERE id=? AND user_id=?", (document_id, user["id"])).fetchone()
    if not row:
        raise LookupError("PDF not found.")
    path = storage.path_for(storage.DOCUMENTS, row["storage_key"])
    if not path.is_file():
        raise LookupError("The original PDF is no longer stored.")
    return path, (re.sub(r"[^\w .()-]+", " ", row["title"]).strip() or "document") + ".pdf"


def delete_document(user: Dict[str, Any], document_id: str) -> Dict[str, Any]:
    """Remove the PDF, its text and notes, and any copy shared for review."""
    with db() as connection:
        row = connection.execute("SELECT storage_key FROM learning_documents WHERE id=? AND user_id=?", (document_id, user["id"])).fetchone()
        shared = connection.execute("SELECT id FROM ai_training_contributions WHERE document_id=? AND user_id=?", (document_id, user["id"])).fetchone()
    if not row:
        raise LookupError("PDF not found.")
    if shared:
        training.revoke(user, shared["id"])
    with db() as connection:
        connection.execute("DELETE FROM learning_documents WHERE id=? AND user_id=?", (document_id, user["id"]))
    storage.delete(storage.DOCUMENTS, row["storage_key"])
    return {"deleted": True, "id": document_id}
