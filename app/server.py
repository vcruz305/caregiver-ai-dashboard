#!/usr/bin/env python3
"""Caregiver dashboard backend: serves the UI and relays one model call per care event.

env: LING_BASE_URL LING_API_KEY LING_MODEL (any OpenAI-compatible endpoint), HW_LABEL (shown in the UI), PORT, MAX_TOKENS
POST /api/update {"event": str, "state": {...}} -> text/event-stream of
  {"t":"reasoning","n":tokens}  {"t":"content","d":delta}  {"t":"done","usage":...,"secs":..}  {"t":"error","msg":..}
"""
import json, os, time, urllib.error, urllib.request
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = os.environ.get("LING_BASE_URL", "http://127.0.0.1:8000/v1").rstrip("/")
KEY = os.environ.get("LING_API_KEY", "none")
MODEL = os.environ.get("LING_MODEL", "lingsante-3.1-flash")
HW = os.environ.get("HW_LABEL", "")
MAXTOK = int(os.environ.get("MAX_TOKENS", "24000"))

SYSTEM = """You maintain a family caregiver's medication dashboard for an older adult. The caregiver reports a change in plain words. Update the whole dashboard to reflect it, checking every medication against every other one and against the patient's conditions, kidney function, age and allergies.

Reply with ONLY one JSON object, no prose before or after, in exactly this shape and key order:
{
 "headline": "at most 22 words: what changed and the single most important thing to know",
 "medications": [ {"name": "", "dose": "", "how": "", "times": ["morning"|"midday"|"evening"|"bedtime"|"as needed"], "for": "", "prescriber": "", "status": "active"|"new"|"changed"|"ask doctor"|"stopped", "note": "short, only if needed"} ],
 "alerts": [ {"severity": "high"|"medium"|"low", "title": "short", "involves": ["med or condition"], "why": "one plain sentence, at most 30 words", "action": "what the caregiver should do, at most 25 words"} ],
 "monitoring": [ {"what": "", "when": ""} ],
 "questions": ["question for the doctor or pharmacist"],
 "timeline_entry": "care-log note, at most 15 words"
}
Rules: keep every current medication in the list unless the caregiver says it was stopped; never stop or change a prescription yourself — mark it "ask doctor" and say why. Give at most 5 alerts, most serious first; at most 4 monitoring items and 4 questions; medication notes at most 15 words. Use plain language a family member understands. This supports a caregiver; it is not medical advice."""


class H(SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        super().__init__(*a, directory=HERE, **k)

    def log_message(self, format, *args):
        pass

    def end_headers(self):
        if self.command == "GET":
            self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def do_GET(self):
        if self.path == "/api/meta":
            return self._json({"model": MODEL, "hw": HW})
        if self.path == "/":
            self.path = "/index.html"
        return super().do_GET()

    def _json(self, o):
        b = json.dumps(o).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

    def _sse(self, o):
        self.wfile.write(b"data: " + json.dumps(o).encode() + b"\n\n"); self.wfile.flush()

    def do_POST(self):
        if self.path != "/api/update":
            return self.send_error(404)
        try:
            n = int(self.headers.get("Content-Length") or 0)
            if not 0 < n < 2_000_000:
                raise ValueError("bad length")
            body = json.loads(self.rfile.read(n))
            assert isinstance(body.get("event"), str) and body["event"].strip() and isinstance(body.get("state"), dict)
            body["event"] = body["event"][:4000]
        except Exception:
            return self.send_error(400, "expected JSON {event, state}")
        user = ("CURRENT DASHBOARD:\n" + json.dumps(body["state"], indent=1) +
                "\n\nCAREGIVER UPDATE (" + time.strftime("%b %d") + "):\n" + body["event"])
        req = {"model": MODEL, "stream": True, "stream_options": {"include_usage": True}, "max_tokens": MAXTOK,
               "temperature": 0.6, "top_p": 0.95,
               "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}]}
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream"); self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        t0 = time.time(); n_reason = 0; usage = None; first = None
        try:
            r = urllib.request.Request(BASE + "/chat/completions", data=json.dumps(req).encode(),
                                       headers={"Authorization": "Bearer " + KEY, "Content-Type": "application/json"})
            with urllib.request.urlopen(r, timeout=3600) as f:
                for raw in f:
                    line = raw.decode("utf-8", "ignore").strip()
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    j = json.loads(data)
                    if j.get("usage"):
                        usage = j["usage"]
                    for ch in j.get("choices") or []:
                        d = ch.get("delta") or {}
                        rc = d.get("reasoning_content") or d.get("reasoning")
                        if rc:
                            first = first or time.time()
                            n_reason += 1
                            self._sse({"t": "reasoning", "n": n_reason, "d": rc, "secs": round(time.time() - t0, 1)})
                        if d.get("content"):
                            first = first or time.time()
                            self._sse({"t": "content", "d": d["content"]})
            secs = time.time() - t0
            self._sse({"t": "done", "usage": usage, "secs": round(secs, 1),
                       "ttft": round((first or time.time()) - t0, 1)})
        except (BrokenPipeError, ConnectionResetError):
            return  # browser went away: leaving the with-block closes the upstream stream too
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "ignore")[:300]
            try:
                self._sse({"t": "error", "msg": f"model endpoint HTTP {e.code}: {detail}"})
            except Exception:
                pass
        except Exception as e:
            try:
                self._sse({"t": "error", "msg": f"{type(e).__name__}: {str(e)[:300]}"})
            except Exception:
                pass


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8766"))
    print(f"caregiver dashboard on http://127.0.0.1:{port}  model={MODEL}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()
