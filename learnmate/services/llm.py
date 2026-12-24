"""Calls to an OpenAI-compatible AI provider, with a time limit, retries, a circuit breaker, and a fallback model."""

import http.client
import json
import logging
import random
import threading
import time
from typing import Any, Dict, Iterator, List, Optional, Tuple
import urllib.error
import urllib.request

from ..config import settings
from . import ai_usage
from .errors import AIUnavailable

log = logging.getLogger(__name__)

CALL_SECONDS = 25  # One attempt may be silent for this long.
LEAST_SECONDS = 2  # Not worth starting a call with less time than this.
FAILURES_TO_OPEN = 4
OPEN_SECONDS = 45


class Deadline:
    def __init__(self, seconds: float):
        self._end = time.monotonic() + seconds

    def left(self) -> float:
        return self._end - time.monotonic()


class _Failed(Exception):
    def __init__(self, status: int = 0, wait: float = 0):
        self.status, self.wait = status, wait
        self.temporary = status in (0, 408, 409, 425, 429) or status >= 500


class Breaker:
    """After repeated failures, skip a model for a while. Then let one call test it."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._failures: Dict[str, int] = {}
        self._open_until: Dict[str, float] = {}

    def allows(self, model: str) -> bool:
        with self._lock:
            if self._failures.get(model, 0) < FAILURES_TO_OPEN:
                return True
            if time.monotonic() < self._open_until.get(model, 0):
                return False
            self._open_until[model] = time.monotonic() + OPEN_SECONDS
            return True

    def worked(self, model: str) -> None:
        with self._lock:
            self._failures.pop(model, None)

    def failed(self, model: str) -> None:
        with self._lock:
            self._failures[model] = self._failures.get(model, 0) + 1
            if self._failures[model] >= FAILURES_TO_OPEN:
                self._open_until[model] = time.monotonic() + OPEN_SECONDS


def _tokens(text: str) -> int:
    return len(text) // 4  # A usual estimate, for providers that do not report usage.


class LLMClient:
    def __init__(self) -> None:
        self.breaker = Breaker()
        self._plain: set = set()

    @staticmethod
    def ready() -> bool:
        return settings.llm_provider != "mock" and bool(settings.llm_api_key and settings.llm_base_url and settings.llm_model)

    def chat(self, model: str, messages: List[Dict[str, str]], temperature: float = 0.4, purpose: str = "answer", deadline: Optional[Deadline] = None, max_tokens: int = 900) -> str:
        return "".join(self._run(model, messages, temperature, purpose, deadline, max_tokens, False))

    def stream(self, model: str, messages: List[Dict[str, str]], temperature: float = 0.4, purpose: str = "answer", deadline: Optional[Deadline] = None, max_tokens: int = 900) -> Iterator[str]:
        return self._run(model, messages, temperature, purpose, deadline, max_tokens, True)

    def _run(self, model: str, messages: List[Dict[str, str]], temperature: float, purpose: str, deadline: Optional[Deadline], max_tokens: int, stream: bool) -> Iterator[str]:
        if not settings.llm_api_key or not settings.llm_base_url or not model:
            log.warning("AI provider credentials or model are not configured.")
            raise AIUnavailable()
        deadline = deadline or Deadline(settings.ai_timeout_seconds)
        attempts = [model, model] + ([settings.llm_fallback_model] if settings.llm_fallback_model not in ("", model) else [])
        skip, busy = set(), False
        for index, name in enumerate(attempts):
            if name in skip or deadline.left() < LEAST_SECONDS or not self.breaker.allows(name):
                continue
            started, parts, usage = time.monotonic(), [], {}
            failure = None
            try:
                for piece in self._attempt(name, messages, temperature, deadline, max_tokens, stream, usage):
                    parts.append(piece)
                    yield piece
                if not "".join(parts).strip():
                    raise _Failed()
            except _Failed as exc:
                failure = exc
            ai_usage.record(name, purpose, bool(failure), int(usage.get("prompt_tokens") or _tokens("".join(item["content"] for item in messages))),
                            int(usage.get("completion_tokens") or _tokens("".join(parts))), round((time.monotonic() - started) * 1000))
            if not failure:
                self.breaker.worked(name)
                return
            # Log the kind of failure only. Provider errors can repeat the learner's question.
            log.warning("AI call failed: %s, status %s.", purpose, failure.status or "none")
            busy = busy or failure.status == 429
            if failure.temporary:
                self.breaker.failed(name)
            else:
                skip.add(name)
            if parts or failure.status in (401, 403):
                break  # Part of an answer is already on screen, or no model would accept this key.
            if name in attempts[index + 1:] and name not in skip:
                wait = max(failure.wait, random.uniform(0.3, 1.2))
                if wait > 5 or wait + LEAST_SECONDS > deadline.left():
                    skip.add(name)
                else:
                    time.sleep(wait)
        raise AIUnavailable(busy)

    def _attempt(self, model: str, messages: List[Dict[str, str]], temperature: float, deadline: Deadline, max_tokens: int, stream: bool, usage: Dict[str, Any]) -> Iterator[str]:
        """Yield the answer. Always read it as it arrives, so that the time limit holds for slow answers too."""
        payload: Dict[str, Any] = {"model": model, "messages": messages}
        # Some providers stop after 256 tokens unless told otherwise.
        options: Dict[str, Any] = {"max_tokens": max_tokens}
        if "generativelanguage.googleapis.com" not in settings.llm_base_url:
            options["temperature"] = temperature
        if stream:
            payload["stream"] = True
            options["stream_options"] = {"include_usage": True}
        try:
            try:
                response = self._open({**payload, **({} if model in self._plain else options)}, deadline)
            except urllib.error.HTTPError as exc:
                if exc.code != 400 or model in self._plain:
                    raise
                exc.close()
                response = self._open(payload, deadline)  # Not every model accepts the optional settings.
                self._plain.add(model)
            with response:
                if stream:
                    yield from self._events(response, deadline, usage)
                else:
                    body = b""
                    while chunk := response.read1(65536):
                        body += chunk
                        if deadline.left() <= 0:
                            raise _Failed()
                    yield self._message(json.loads(body.decode("utf-8")), usage)
        except urllib.error.HTTPError as exc:
            wait = exc.headers.get("Retry-After", "") if exc.headers else ""
            exc.close()
            raise _Failed(exc.code, float(wait) if wait.isdigit() else 0) from None
        except (OSError, http.client.HTTPException, ValueError, KeyError, IndexError, TypeError, AttributeError) as exc:
            log.warning("AI provider request failed: %s.", type(exc).__name__)
            raise _Failed() from None

    @staticmethod
    def _open(payload: Dict[str, Any], deadline: Deadline):
        request = urllib.request.Request(settings.llm_base_url.rstrip("/") + "/chat/completions", data=json.dumps(payload).encode("utf-8"),
                                         headers={"Authorization": "Bearer " + settings.llm_api_key, "Content-Type": "application/json"}, method="POST")
        return urllib.request.urlopen(request, timeout=max(1.0, min(CALL_SECONDS, deadline.left())))

    @staticmethod
    def _message(body: Dict[str, Any], usage: Dict[str, Any]) -> str:
        usage.update(body.get("usage") or {})
        return body["choices"][0]["message"]["content"].strip()

    def _events(self, response: Any, deadline: Deadline, usage: Dict[str, Any]) -> Iterator[str]:
        finished = False
        for line in response:
            if deadline.left() <= 0:
                raise _Failed()
            line = line.strip()
            if line.startswith(b"{"):  # This provider ignored the request to stream.
                yield self._message(json.loads(line + response.read()), usage)
                return
            if not line.startswith(b"data:"):
                continue
            if line[5:].strip() == b"[DONE]":
                return
            event = json.loads(line[5:])
            usage.update(event.get("usage") or {})
            for choice in event.get("choices") or []:
                text = (choice.get("delta") or {}).get("content")
                if text:
                    yield text
                finished = finished or bool(choice.get("finish_reason"))
        if not finished:
            raise _Failed()  # The connection closed in the middle of the answer.


def split_time(seconds: float, reserve: float) -> Tuple[Deadline, Deadline]:
    """One limit for the whole request, and an earlier one that leaves time for what follows."""
    return Deadline(seconds), Deadline(max(seconds - reserve, seconds / 2))
