import json
import re
import sys
from pathlib import Path

source_dir = Path(sys.argv[1])
output_path = Path(__file__).resolve().parents[1] / "learnmate" / "data" / "science_library.json"


def as_text(value, limit=8000):
    if isinstance(value, str):
        return value.strip()[:limit]
    if isinstance(value, list):
        parts = []
        for item in value:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict):
                parts.append("; ".join(f"{k}: {v}" for k, v in item.items() if isinstance(v, (str, int, float))))
        return "\n".join(parts)[:limit]
    return ""


def as_material(value, limit=4500):
    if isinstance(value, str):
        return value.strip()[:limit]
    if isinstance(value, (list, dict)):
        return json.dumps(value, ensure_ascii=False)[:limit]
    return ""


def parse_completion(value):
    text = value.strip()
    text = re.sub(r"^```(?:json|jsonl)?\s*|\s*```$", "", text, flags=re.I)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return None


def source_link(item):
    candidate = item.get("source_url") or item.get("citation") or item.get("source_location") or ""
    if isinstance(candidate, list):
        candidate = next((entry.get("url", "") for entry in candidate if isinstance(entry, dict)), "")
    if isinstance(candidate, str):
        match = re.search(r"https?://[^\s\]\[<>()]+", candidate)
        return match.group(0).rstrip(".,;")[:500] if match else ""
    return ""

materials = []
for subject, filename in (("Chemistry", "chemistry_educational_qa.json"), ("Physics", "physics_edu_instructions.json")):
    rows = json.loads((source_dir / filename).read_text(encoding="utf-8"))
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            continue
        item = parse_completion(str(row.get("enhanced_completion", "")))
        if isinstance(item, list):
            item = next((entry for entry in item if isinstance(entry, dict)), None)
        if not isinstance(item, dict):
            continue
        title = as_text(item.get("title"), 240)
        summary = as_text(item.get("summary"), 1500)
        explanation = as_text(item.get("explanation"), 8000)
        topic = as_text(item.get("topic"), 120) or subject
        if not title or not summary or len(explanation) < 100:
            continue
        record_id = re.sub(r"[^A-Za-z0-9-]+", "-", as_text(item.get("id"), 100)).strip("-") or f"{subject.lower()}-{index + 1}"
        materials.append({
            "id": f"dataset-{subject.lower()}-{record_id}-{index + 1}"[:180],
            "subject": subject,
            "title": title,
            "topic": topic,
            "subtopic": as_text(item.get("subtopic"), 240),
            "level": as_text(item.get("level"), 120) or "Unspecified",
            "summary": summary,
            "explanation": explanation,
            "prerequisites": as_material(item.get("prerequisites"), 1200),
            "key_terms": as_material(item.get("key_terms"), 1600),
            "equations": as_material(item.get("equations"), 3500),
            "worked_examples": as_material(item.get("worked_examples"), 4500),
            "common_misconceptions": as_material(item.get("common_misconceptions"), 1400),
            "check_for_understanding": as_material(item.get("check_for_understanding"), 2200),
            "safety_notes": as_material(item.get("safety_notes") or item.get("safety_warnings"), 1200),
            "source_title": as_text(item.get("source_title") or item.get("source_location"), 400),
            "source_url": source_link(item),
            "source_dataset": filename,
            "source_record": index,
            "verification_status": "dataset_unverified",
        })

materials.sort(key=lambda row: (row["subject"], row["topic"].casefold(), row["title"].casefold()))
output_path.write_text(json.dumps(materials, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
print(f"Wrote {len(materials)} structured Physics/Chemistry records to {output_path} ({output_path.stat().st_size:,} bytes)")
