"""A tiny OpenAI-compatible streaming server that replays scripted responses, for offline tests."""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def _chunk(delta, finish=None, usage=None):
    body = {"id": "x", "object": "chat.completion.chunk", "created": 0, "model": "fake",
            "choices": [{"index": 0, "delta": delta, "finish_reason": finish}]}
    if usage:
        body = {**body, "choices": [], "usage": usage}
    return f"data: {json.dumps(body)}\n\n"


def text(t):
    return [_chunk({"role": "assistant", "content": ""})] + [_chunk({"content": t[i:i + 3]}) for i in range(0, len(t), 3)] + [_chunk({}, "stop")]


def tool(name, args, call_id="call_1"):
    a = json.dumps(args)
    third = max(len(a) // 3, 1)
    pieces = [a[:third], a[third:2 * third], a[2 * third:]]
    return ([_chunk({"role": "assistant", "tool_calls": [{"index": 0, "id": call_id, "type": "function",
                                                          "function": {"name": name, "arguments": ""}}]})]
            + [_chunk({"tool_calls": [{"index": 0, "function": {"arguments": p}}]}) for p in pieces]
            + [_chunk({}, "tool_calls")])


class FakeServer:
    """script: list of responses; each is a list of SSE chunks (from text()/tool()) or a plain string for non-stream."""

    def __init__(self, script):
        self.script, self.requests = list(script), []
        server = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                server.requests.append(body)
                item = server.script.pop(0)
                usage = {"prompt_tokens": 100, "completion_tokens": 10, "total_tokens": 110, "cost": 0.001}
                if not body.get("stream"):
                    out = json.dumps({"id": "x", "object": "chat.completion", "created": 0, "model": "fake", "usage": usage,
                                      "choices": [{"index": 0, "finish_reason": "stop",
                                                   "message": {"role": "assistant", "content": item}}]})
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(out.encode())
                    return
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.end_headers()
                for c in item + [_chunk({}, usage=usage)]:
                    self.wfile.write(c.encode())
                self.wfile.write(b"data: [DONE]\n\n")

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}/v1"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self):
        self.httpd.shutdown()
