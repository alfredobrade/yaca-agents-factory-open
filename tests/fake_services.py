"""Stand-ins for Telegram and DeepSeek, on this machine only."""
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

TOKEN = "123456789:" + "A" * 35
KEY = "sk-" + "f" * 24
OWNER = 11111111


class Fake:
    def __init__(self):
        self.updates, self.sent, self.model_calls, self.other = [], [], [], []
        self.reply = lambda body: {"content": "ok"}
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args): pass

            def answer(self, status, body):
                data = json.dumps(body).encode()
                self.send_response(status)
                self.send_header("content-type", "application/json")
                self.send_header("content-length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def params(self):
                raw = self.rfile.read(int(self.headers.get("content-length") or 0))
                if "json" in (self.headers.get("content-type") or ""):
                    return json.loads(raw)
                query = {k: v[0] for k, v in parse_qs(urlparse(self.path).query).items()}
                return {**query, **{k: v[0] for k, v in parse_qs(raw.decode("utf-8", "replace")).items()}}

            def do_GET(self): self.handle_any()
            def do_POST(self): self.handle_any()

            def handle_any(self):
                path, params = urlparse(self.path).path, self.params()
                if path.startswith("/bot"):
                    token, method = path[4:].split("/", 1)
                    if token != TOKEN:
                        return self.answer(401, {"ok": False, "error_code": 401, "description": "Unauthorized"})
                    return self.answer(200, {"ok": True, "result": fake.telegram(method, params)})
                if self.headers.get("authorization") != f"Bearer {KEY}":
                    return self.answer(401, {})
                if path == "/user/balance":
                    return self.answer(200, {"is_available": True})
                if path == "/models":
                    return self.answer(200, {"data": [{"id": "deepseek-flash"}]})
                if path != "/chat/completions":
                    return self.answer(404, {})
                fake.model_calls.append(params)
                message = {"role": "assistant", "content": None, **fake.reply(params)}
                reason = "tool_calls" if message.get("tool_calls") else "stop"
                base = {"id": "1", "created": 1, "model": params["model"]}
                if not params.get("stream"):
                    return self.answer(200, {**base, "object": "chat.completion", "choices": [{"index": 0, "message": message, "finish_reason": reason}],
                                             "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}})
                self.send_response(200)
                self.send_header("content-type", "text/event-stream")
                self.end_headers()
                for delta, end in ((message, None), ({}, reason)):
                    chunk = {**base, "object": "chat.completion.chunk", "choices": [{"index": 0, "delta": delta, "finish_reason": end}]}
                    self.wfile.write(f"data: {json.dumps(chunk)}\n\n".encode())
                self.wfile.write(b"data: [DONE]\n\n")

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def telegram(self, method, params):
        if method == "getMe":
            return {"id": 123456789, "is_bot": True, "first_name": "Test", "username": "test_bot"}
        if method == "getUpdates":
            offset, end = int(params.get("offset") or 0), time.monotonic() + min(int(float(params.get("timeout") or 0)), 2)
            while True:
                pending = [u for u in self.updates if u["update_id"] >= offset]
                if pending or time.monotonic() >= end:
                    return pending
                time.sleep(.05)
        if method in ("sendMessage", "editMessageText"):
            self.sent.append(params)
            return {"message_id": len(self.sent) + 1000, "date": 1, "chat": {"id": OWNER, "type": "private"}, "text": str(params.get("text"))}
        self.other.append((method, params))
        return True

    def message(self, text, sender=OWNER, chat_type="private"):
        n = len(self.updates) + 1
        self.updates.append({"update_id": n, "message": {
            "message_id": n, "date": int(time.time()), "text": text,
            "chat": {"id": sender, "type": chat_type, "first_name": "Ana"},
            "from": {"id": sender, "is_bot": False, "first_name": "Ana"}}})
