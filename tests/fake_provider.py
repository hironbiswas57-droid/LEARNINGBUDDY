"""A local stand-in for the AI provider. `python -m tests.fake_provider 9000` runs it for manual checks."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import sys
import threading
import time

ANSWER = "Osmosis is the net movement of water across a membrane [R1]. Read https://elsewhere.example/page for more [R9]."


def usual(request):
    """Approve every review, and give the same answer to every question."""
    system = request["messages"][0]["content"]
    if system.startswith("Review the draft"):
        return '{"approved": true, "reason": "Correct."}'
    return ANSWER


class FakeProvider:
    """`respond` gets the request and returns text, an HTTP status, or a function that writes the response itself."""

    def __init__(self, respond=usual, port=0, delay=0.0):
        self.respond, self.requests, self.delay = respond, [], delay
        provider = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def do_POST(self):
                request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                provider.requests.append(request)
                answer = provider.respond(request)
                if callable(answer):
                    return answer(self)
                if isinstance(answer, int):
                    self.send_response(answer)
                    self.end_headers()
                    return None
                self.send_response(200)
                self.end_headers()
                usage = {"prompt_tokens": 100, "completion_tokens": 20}
                if not request.get("stream"):
                    time.sleep(provider.delay * 15)
                    self.wfile.write(json.dumps({"choices": [{"message": {"content": answer}}], "usage": usage}).encode())
                    return None
                for word in answer.split(" "):
                    self.event({"choices": [{"delta": {"content": word + " "}}]})
                    time.sleep(provider.delay)
                self.event({"choices": [{"delta": {}, "finish_reason": "stop"}], "usage": usage})
                self.wfile.write(b"data: [DONE]\n\n")

            def event(self, value):
                self.wfile.write(b"data: " + json.dumps(value).encode() + b"\n\n")
                self.wfile.flush()

        self.server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
        self.server.daemon_threads = True
        self.url = "http://127.0.0.1:%d/v1" % self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, args=(0.05,), daemon=True)
        self.thread.start()

    def stop(self):
        self.server.shutdown()
        self.server.server_close()


if __name__ == "__main__":
    print(FakeProvider(port=int(sys.argv[1]), delay=0.08).url, flush=True)
    threading.Event().wait()
