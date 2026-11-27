"""Record the caregiver dashboard driving real model calls. usage: rec_dash.py <url> <outdir>
Writes <outdir>/raw.webm and <outdir>/marks.json (seconds from video start)."""
import json, os, sys, time
from playwright.sync_api import sync_playwright

url, outdir = sys.argv[1], sys.argv[2]
os.makedirs(outdir, exist_ok=True)
EVENTS = [
    "Dr. Romero saw Dad today and found atrial fibrillation. He started warfarin 5 mg every evening. Also, Dad has been taking ibuprofen for his knee most days.",
    "Urgent care just gave him Bactrim DS, one tablet twice a day for 7 days, for a urinary infection.",
]
marks = {"events": []}
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    ctx = b.new_context(viewport={"width": 1920, "height": 1080}, record_video_dir=outdir,
                        record_video_size={"width": 1920, "height": 1080})
    pg = ctx.new_page(); T0 = time.time()
    errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto(url); pg.wait_for_timeout(4000)
    for i, ev in enumerate(EVENTS):
        m = {"i": i, "type_start": time.time() - T0}
        pg.click("#ev"); pg.fill("#ev", "")
        pg.type("#ev", ev, delay=28)
        pg.wait_for_timeout(700)
        m["click"] = time.time() - T0
        pg.click("#go")
        first_content = None
        while True:
            pg.wait_for_timeout(500)
            st = pg.inner_text("#st")
            if first_content is None and st.startswith("Writing"):
                first_content = time.time() - T0
            if st in ("Board updated", "No update", "Error"):
                break
            if time.time() - T0 > 3600:
                break
        m["first_content"] = first_content; m["done"] = time.time() - T0
        m["status"] = pg.inner_text("#st"); m["stats"] = pg.inner_text("#stats")
        m["content"] = pg.evaluate("window.__lastContent || ''")
        pg.wait_for_timeout(6000)
        pg.screenshot(path=f"{outdir}/final-{i}.png")
        # camera tour: glide down to show the rest of the board, then back to the top
        m["tour_start"] = time.time() - T0
        H = pg.evaluate("document.documentElement.scrollHeight - innerHeight")
        steps = 90
        for k in range(1, steps + 1):
            pg.evaluate(f"scrollTo(0, {H} * (1 - Math.cos(Math.PI * {k}/{steps})) / 2)"); pg.wait_for_timeout(45)
        pg.wait_for_timeout(5000)
        pg.screenshot(path=f"{outdir}/bottom-{i}.png")
        for k in range(steps, -1, -1):
            pg.evaluate(f"scrollTo(0, {H} * (1 - Math.cos(Math.PI * {k}/{steps})) / 2)"); pg.wait_for_timeout(30)
        m["tour_end"] = time.time() - T0
        pg.wait_for_timeout(3000 if i < len(EVENTS) - 1 else 6000)
        marks["events"].append(m)
        print(json.dumps({k: v for k, v in m.items() if k != "content"}), flush=True)
    marks["end"] = time.time() - T0; marks["errors"] = errs
    vid = pg.video.path()
    ctx.close(); b.close()
    os.replace(vid, f"{outdir}/raw.webm")
    json.dump(marks, open(f"{outdir}/marks.json", "w"), indent=1)
    print("RECORDED", marks["end"], errs, flush=True)
