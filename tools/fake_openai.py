"""Tiny fake OpenAI-compatible server for tests: streams <think> reasoning inside content, then a fixture answer."""
import json, os, sys, time
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

FIX = json.load(open(sys.argv[2])) if len(sys.argv) > 2 else {"headline": "ok", "medications": []}
ANSWER = json.dumps(FIX)
SEEN = []


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path.endswith("/models"):
            ok = self.headers.get("Authorization") == "Bearer test-key"
            b = json.dumps({"data": [{"id": "lingsante-3.1-flash"}, {"id": "other-model"}]} if ok else {"error": "no key"}).encode()
            self.send_response(200 if ok else 401); self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        print("REQ model=%s auth=%s stream_options=%s" % (body["model"], self.headers.get("Authorization"), "stream_options" in body), flush=True)
        if "stream_options" in body and os.environ.get("REJECT_STREAM_OPTIONS"):
            self.send_response(400); self.end_headers(); self.wfile.write(b'{"error":"unknown field stream_options"}'); return
        self.send_response(200); self.send_header("Content-Type", "text/event-stream"); self.end_headers()
        # reasoning inside content, with tags split across chunks; a brace inside the reasoning to trip naive parsers
        pieces = ["<thi", "nk>Check warfarin {and} Bactrim", " interaction.</th", "ink>"]
        pieces += [ANSWER[i:i + 40] for i in range(0, len(ANSWER), 40)]
        for p in pieces:
            self.wfile.write(b"data: " + json.dumps({"choices": [{"delta": {"content": p}}]}).encode() + b"\n\n"); self.wfile.flush()
            time.sleep(0.01)
        self.wfile.write(b"data: " + json.dumps({"choices": [], "usage": {"prompt_tokens": 100, "completion_tokens": 200}}).encode() + b"\n\n")
        self.wfile.write(b"data: [DONE]\n\n")


ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1])), H).serve_forever()
