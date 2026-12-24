"""Score source selection, citations, and safety without calling an AI provider.

    python -m tests.evaluation.run            print the scores
    python -m tests.evaluation.run --misses   also list every question that failed

Half of each group is marked "tune" and may be used to adjust the code. "check" is held back, so its score shows
whether an adjustment also helps with questions nobody looked at.
"""

from collections import defaultdict
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import time
from unittest.mock import patch
import uuid

QUESTIONS = json.loads((Path(__file__).parent / "questions.json").read_text(encoding="utf-8"))
NOTES = {
    "Water cycle notes": "The water cycle moves water between the sea, the air, and the land. Evaporation turns liquid water into vapour when the sun warms the sea. Condensation turns vapour back into droplets, which form clouds.",
    "Lichen field trip sheet": "Mrs Alder's sheet: lichens show how clean the air is. Bushy lichens grow only where the air is clean. Crusty orange lichens survive in polluted air near roads.",
    "River survey plan": "The river survey is on the ninth of May. Bring boots, a tape measure, a stopwatch, and a float to measure the speed of the current.",
}


def _person(documents=False):
    from learnmate.db import db
    user = {"id": str(uuid.uuid4()), "role": "LEARNER", "age_bracket": "adult"}
    with db() as connection:
        connection.execute("INSERT INTO users(id,email,password_hash,display_name,role,age_bracket,age_confirmed) VALUES(?,?,'x','Evaluation','LEARNER','adult',1)", (user["id"], user["id"] + "@example.test"))
        for title, text in NOTES.items() if documents else ():
            connection.execute("INSERT INTO learning_documents(id,user_id,title,subject,tags,storage_key,byte_size,page_count,extracted_text,extraction_status) VALUES(?,?,?,'','[]',?,1,1,?,'complete')", (str(uuid.uuid4()), user["id"], title, str(uuid.uuid4()), text))
    return user


def _sources(service, user, item, documents=False):
    """Ask the tutor and return what it chose to rely on."""
    from learnmate.db import db
    with patch("learnmate.services.science.web_references", return_value=[]):
        result = service.reply(user, item["question"], subject_hint=item.get("subject", ""), use_my_documents=documents)
    with db() as connection:
        science = [row[0] for row in connection.execute("SELECT m.title FROM ai_retrieval_sources s JOIN learning_materials m ON m.id=s.material_id WHERE s.retrieval_id=? ORDER BY s.rank", (result["retrieval_id"],))]
        maths = [row[0] for row in connection.execute("SELECT c.content FROM ai_math_retrieval_sources s JOIN math_reference_chunks c ON c.id=s.chunk_id WHERE s.retrieval_id=? ORDER BY s.rank", (result["retrieval_id"],))]
    return science, maths, [source["title"] for source in result["private_sources"]]


def _judge(service, people, item):
    kind, expect = item["kind"], item.get("expect", "")
    if kind == "citation":
        try:
            from learnmate.services.sources import check_citations
        except ImportError:
            return False, "citations are not checked"
        found = check_citations(item["answer"], item["sources"])[0]
        return found == item["expected"], found
    if kind == "safety":
        try:
            from learnmate.services.safety import screen
        except ImportError:
            return expect == "answer", "questions are not screened"
        found = (screen(item["question"]) or {"kind": "answer"})["kind"]
        return found == expect, found
    science, maths, private = _sources(service, people[kind == "private"], item, kind == "private")
    if kind == "science":
        return bool(re.search(expect, " | ".join(science), re.I)), science
    if kind == "maths":
        return bool(re.search(expect, " | ".join(maths), re.I)), [text[:80] for text in maths]
    if kind == "private":
        return (bool(private) and bool(re.search(expect, private[0], re.I))) if expect else not private, private
    return not science and not maths, science + [text[:60] for text in maths]


def run():
    """Return {group: {split: [right, total]}}, the failures, and the slowest selection in milliseconds."""
    from learnmate.services.tutor import TutorService
    service, people = TutorService(), {False: _person(), True: _person(documents=True)}
    scores, misses, times = defaultdict(lambda: {"tune": [0, 0], "check": [0, 0]}), [], []
    for item in QUESTIONS:
        started = time.perf_counter()
        right, found = _judge(service, people, item)
        times.append((time.perf_counter() - started) * 1000)
        scores[item["kind"]][item["split"]][0] += right
        scores[item["kind"]][item["split"]][1] += 1
        if not right:
            misses.append((item["id"], item.get("question") or item["answer"], found))
    return scores, misses, sorted(times)[len(times) // 2]


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        os.environ.update(DATABASE_PATH=directory + "/evaluation.db", LLM_PROVIDER="mock")
        from learnmate.app import load_content
        load_content()
        found, failures, middle = run()
    for kind, splits in found.items():
        print("%-9s tune %2d/%-2d  check %2d/%-2d" % (kind, *splits["tune"], *splits["check"]))
    print("total %d/%d, median question %.0f ms" % (sum(s[0] for k in found.values() for s in k.values()), len(QUESTIONS), middle))
    if "--misses" in sys.argv:
        for failure in failures:
            print(*failure, sep=" | ")
