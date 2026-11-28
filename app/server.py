#!/usr/bin/env python3
"""Caregiver dashboard backend: serves the UI and relays one model call per care event.

Works with any OpenAI-compatible chat endpoint. The endpoint can be set two ways:
  - in the page (Settings: base URL, API key, model), sent with each request, or
  - as server defaults via env: LING_BASE_URL / LING_API_KEY / LING_MODEL
    (OPENAI_BASE_URL / OPENAI_API_KEY / OPENAI_MODEL also work).
Other env: HW_LABEL (header label), PORT (default 8766), MAX_TOKENS (default 24000),
ALLOW_CLIENT_ENDPOINT=0 to ignore endpoints sent by the page.

POST /api/update {"event": str, "state": {...}, "endpoint"?: {...}} -> text/event-stream of
  {"t":"reasoning","n":chunks,"d":text}  {"t":"content","d":delta}  {"t":"done","usage":..,"secs":..}  {"t":"error","msg":..}
POST /api/models {"endpoint"?: {...}} -> {"models": [...]} from GET <base>/models
"""
import json, os, time, urllib.error, urllib.request
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler

HERE = os.path.dirname(os.path.abspath(__file__))
env = lambda *names, default="": next((os.environ[n] for n in names if os.environ.get(n)), default)
BASE = env("LING_BASE_URL", "OPENAI_BASE_URL").rstrip("/")
KEY = env("LING_API_KEY", "OPENAI_API_KEY")
MODEL = env("LING_MODEL", "OPENAI_MODEL", default="lingsante-3.1-flash")
ALLOW_CLIENT = os.environ.get("ALLOW_CLIENT_ENDPOINT", "1") != "0"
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
            return self._json({"model": MODEL if BASE else "", "hw": HW, "has_default": bool(BASE),
                               "allow_client": ALLOW_CLIENT})
        if self.path == "/":
            self.path = "/index.html"
        return super().do_GET()

    def _json(self, o):
        b = json.dumps(o).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

    def _sse(self, o):
        self.wfile.write(b"data: " + json.dumps(o).encode() + b"\n\n"); self.wfile.flush()

    def _endpoint(self, body):
        """(base, key, model) from the page if allowed and given, else the server defaults."""
        ep = body.get("endpoint") if ALLOW_CLIENT and isinstance(body.get("endpoint"), dict) else {}
        base = str(ep.get("base_url") or "").strip().rstrip("/") or BASE
        key = str(ep.get("api_key") or "").strip() if ep.get("base_url") else KEY
        model = str(ep.get("model") or "").strip() or MODEL
        if not base:
            raise ValueError("No model endpoint set. Open Settings and enter an OpenAI-compatible base URL.")
        if not base.startswith(("http://", "https://")):
            raise ValueError("Base URL must start with http:// or https://")
        if base.endswith("/chat/completions"):
            base = base[: -len("/chat/completions")]
        return base, key, model

    def _headers(self, key):
        h = {"Content-Type": "application/json"}
        if key:
            h["Authorization"] = "Bearer " + key
        return h

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if not 0 < n < 2_000_000:
            raise ValueError("bad length")
        return json.loads(self.rfile.read(n))

    def do_POST(self):
        if self.path == "/api/models":
            try:
                base, key, _ = self._endpoint(self._body())
                r = urllib.request.Request(base + "/models", headers=self._headers(key))
                with urllib.request.urlopen(r, timeout=20) as f:
                    j = json.load(f)
                ids = sorted({m.get("id") for m in (j.get("data") or j.get("models") or []) if isinstance(m, dict) and m.get("id")})
                return self._json({"models": ids})
            except urllib.error.HTTPError as e:
                return self._json({"error": f"HTTP {e.code}: {e.read().decode('utf-8', 'ignore')[:200]}"})
            except Exception as e:
                return self._json({"error": f"{type(e).__name__}: {str(e)[:200]}"})
        if self.path != "/api/update":
            return self.send_error(404)
        try:
            body = self._body()
            assert isinstance(body.get("event"), str) and body["event"].strip() and isinstance(body.get("state"), dict)
            body["event"] = body["event"][:4000]
        except Exception:
            return self.send_error(400, "expected JSON {event, state}")
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream"); self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        try:
            base, key, model = self._endpoint(body)
        except ValueError as e:
            return self._sse({"t": "error", "msg": str(e)})
        user = ("CURRENT DASHBOARD:\n" + json.dumps(body["state"], indent=1) +
                "\n\nCAREGIVER UPDATE (" + time.strftime("%b %d") + "):\n" + body["event"])
        req = {"model": model, "stream": True, "stream_options": {"include_usage": True}, "max_tokens": MAXTOK,
               "temperature": 0.6, "top_p": 0.95,
               "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}]}
        t0 = time.time(); n_reason = 0; usage = None; first = None
        in_think = False; hold = ""   # models that put reasoning in <think>...</think> inside the content

        def reason(txt):
            nonlocal n_reason, first
            first = first or time.time(); n_reason += 1
            self._sse({"t": "reasoning", "n": n_reason, "d": txt, "secs": round(time.time() - t0, 1)})

        def content(txt):
            nonlocal in_think, hold, first
            txt = hold + txt; hold = ""
            while txt:
                tag = "</think>" if in_think else "<think>"
                i = txt.find(tag)
                if i < 0:
                    # keep a possible partial tag for the next chunk
                    k = max((j for j in range(1, len(tag)) if txt.endswith(tag[:j])), default=0)
                    out, hold = (txt[:-k], txt[-k:]) if k else (txt, "")
                    if out:
                        if in_think:
                            reason(out)
                        else:
                            first = first or time.time(); self._sse({"t": "content", "d": out})
                    return
                if txt[:i]:
                    if in_think:
                        reason(txt[:i])
                    else:
                        first = first or time.time(); self._sse({"t": "content", "d": txt[:i]})
                in_think = not in_think; txt = txt[i + len(tag):]

        try:
            try:
                f = urllib.request.urlopen(urllib.request.Request(base + "/chat/completions", data=json.dumps(req).encode(),
                                                                  headers=self._headers(key)), timeout=3600)
            except urllib.error.HTTPError as e:
                if e.code not in (400, 422):
                    raise
                req.pop("stream_options")  # some servers reject it; retry once without
                f = urllib.request.urlopen(urllib.request.Request(base + "/chat/completions", data=json.dumps(req).encode(),
                                                                  headers=self._headers(key)), timeout=3600)
            with f:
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
                            reason(rc)
                        if d.get("content"):
                            content(d["content"])
            if hold and not in_think:
                self._sse({"t": "content", "d": hold})
            secs = time.time() - t0
            self._sse({"t": "done", "usage": usage, "secs": round(secs, 1), "model": model,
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
    print(f"caregiver dashboard on http://127.0.0.1:{port}  default endpoint={BASE or '(none: set one in the page)'}  model={MODEL}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()
