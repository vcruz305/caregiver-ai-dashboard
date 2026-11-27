"""Cut the dashboard recording: real time for typing and results, sped-up thinking/writing with on-screen labels.
usage: edit_dash.py <recording_dir> <out.mp4>"""
import json, os, subprocess, sys
from playwright.sync_api import sync_playwright

rd, out = sys.argv[1], sys.argv[2]
mk = json.load(open(f"{rd}/marks.json"))
raw = f"{rd}/raw.webm"
FONTS = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app", "fonts", "fonts.css"))
import base64, re
FONT_CSS = re.sub(r"url\(/fonts/([^)]+)\)", lambda m: "url(data:font/woff2;base64,%s)" % base64.b64encode(
    open(os.path.join(os.path.dirname(FONTS), m.group(1)), "rb").read()).decode(), open(FONTS).read())
THINK_TARGET, WRITE_TARGET = 9.0, 10.0

# segments: (start, end, speed, label or None)
segs = [(0, mk["events"][0]["type_start"], 1, "intro")]
labels = {"intro": "Maria types what changed. Ling Sante 3.1 Flash re-checks every medicine."}
for e in mk["events"]:
    i, fc = e["i"], e["first_content"] or e["done"]
    segs.append((e["type_start"], e["click"] + 1.5, 1, None))
    think = fc - (e["click"] + 1.5)
    ts = max(1, round(think / THINK_TARGET))
    segs.append((e["click"] + 1.5, fc, ts, f"think{i}"))
    labels[f"think{i}"] = f"Model thinking · shown {ts}× faster · real elapsed time in the bar below"
    write = e["done"] - fc
    ws = max(1, round(write / WRITE_TARGET))
    segs.append((fc, e["done"], ws, f"write{i}" if ws > 1 else None))
    labels[f"write{i}"] = f"Model writing the board live · shown {ws}× faster"
    nxt = mk["events"][i + 1]["type_start"] if i + 1 < len(mk["events"]) else mk["end"] - 0.5
    segs.append((e["done"], nxt, 1, None))

# render label pills with the page's own fonts
os.makedirs(f"{rd}/labels", exist_ok=True)
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    pg = b.new_page(viewport={"width": 1920, "height": 120})
    for k, t in labels.items():
        pg.set_content(f"""<html><head><style>{FONT_CSS}</style></head>
        <body style="margin:0;background:transparent;display:flex;justify-content:center;align-items:center;height:120px">
        <div style="font:600 30px 'Instrument Sans';color:#fbf8f1;background:rgba(31,45,39,.93);padding:18px 30px;border-radius:16px;
        box-shadow:0 10px 30px rgba(0,0,0,.18)">{t}</div></body></html>""")
        pg.wait_for_timeout(400)
        pg.screenshot(path=f"{rd}/labels/{k}.png", omit_background=True)
    b.close()

inputs = ["-i", raw]; lab_idx = {}
for k in labels:
    lab_idx[k] = len(inputs) // 2
    inputs += ["-i", f"{rd}/labels/{k}.png"]
fc = ["[0:v]fps=30,split=%d%s" % (len(segs), "".join(f"[s{j}]" for j in range(len(segs))))]
for j, (a, z, sp, lab) in enumerate(segs):
    chain = f"[s{j}]trim=start={a:.3f}:end={z:.3f},setpts=(PTS-STARTPTS)/{sp}"
    if lab:
        if lab.startswith("think"):  # hide the in-page streamed-chunk counter (it counts chunks, not tokens)
            chain += ",drawbox=x=168:y=1044:w=122:h=30:color=0xfffaf5@1:t=fill"
        chain += f"[v{j}a];[v{j}a][{lab_idx[lab]}:v]overlay=0:895:format=auto"
    fc.append(chain + f",fps=30[v{j}]")
fc.append("".join(f"[v{j}]" for j in range(len(segs))) + f"concat=n={len(segs)}:v=1:a=0,format=yuv420p[out]")
cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", *inputs, "-filter_complex", ";".join(fc), "-map", "[out]",
       "-c:v", "libx264", "-preset", "slow", "-crf", "18", "-movflags", "+faststart", out]
subprocess.run(cmd, check=True)
for s in segs:
    print(f"{s[0]:7.1f} → {s[1]:7.1f}  x{s[2]:<3} {s[3] or ''}")
print("wrote", out)
