"""Reads the text of a PDF in a process of its own, so a heavy file cannot slow down or stop the server.

    python pdf_text.py < file.pdf     prints {"pages": 3, "text": "..."} or {"error": "..."}

This file uses nothing else from LearnMate, so it starts quickly.
"""

import io
import json
import sys
import time

MAX_PAGES, MAX_TEXT = 250, 150_000
READ_SECONDS = 30  # Between pages. The text found so far is kept.
STOP_SECONDS = 45  # For the whole process.
MEMORY_BYTES = 384 * 1024 * 1024


def read(stream, seconds: float = READ_SECONDS) -> dict:
    from pypdf import PdfReader
    ends = time.monotonic() + seconds
    try:
        reader = PdfReader(stream, strict=False)
        count = len(reader.pages)
        if count > MAX_PAGES:
            return {"error": "PDFs are limited to %d pages." % MAX_PAGES}
        texts, length = [], 0
        for page in reader.pages:
            if length >= MAX_TEXT or time.monotonic() > ends:
                break
            texts.append(page.extract_text() or "")
            length += len(texts[-1])
    except Exception:  # pypdf raises many unrelated types for damaged or locked files
        return {"error": "This PDF could not be read. It may be damaged or password protected."}
    return {"pages": count, "text": "\n\n".join(texts)[:MAX_TEXT]}


def _limit_memory() -> None:
    try:
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, MEMORY_BYTES))
    except (ImportError, ValueError, OSError):
        pass  # Windows and macOS do not offer this limit.


if __name__ == "__main__":
    _limit_memory()
    try:
        result = read(io.BytesIO(sys.stdin.buffer.read()))
    except MemoryError:
        result = {"error": "This PDF is too complex to read. Try saving it again as a simpler PDF."}
    # Escaped, so it needs no agreement about text encoding. Broken characters are dropped later.
    sys.stdout.write(json.dumps(result))
