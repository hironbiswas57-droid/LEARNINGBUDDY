"""Shared and self-made quizzes."""

import json
import re
import uuid
from typing import Any, Dict, List, Optional

from ..db import db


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
