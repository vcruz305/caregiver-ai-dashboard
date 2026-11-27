import json, sys
from playwright.sync_api import sync_playwright
import os
url, out = sys.argv[1], sys.argv[2]
FIX = sys.argv[3] if len(sys.argv) > 3 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "fixtures", "sample-response-2.json")
fin = json.load(open(FIX))
SCROLLERS = """() => [...document.querySelectorAll('*')].filter(e => { const s = getComputedStyle(e);
  return /(auto|scroll)/.test(s.overflowY + s.overflowX) && (e.scrollHeight > e.clientHeight + 1 || e.scrollWidth > e.clientWidth + 1); })
  .map(e => `${e.tagName}.${e.className}#${e.id}`)"""
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    for name, w, h, mob in [("phone", 390, 844, True), ("small", 360, 740, True), ("landscape", 844, 390, True), ("tablet", 1024, 1366, True), ("ipadland", 1180, 820, True), ("laptop", 1280, 800, False), ("laptop14", 1440, 900, False), ("desk", 1920, 1080, False)]:
        ctx = b.new_context(viewport={"width": w, "height": h}, is_mobile=mob, has_touch=mob, device_scale_factor=2 if mob else 1)
        pg = ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.goto(url); pg.wait_for_timeout(900)
        pg.evaluate("""f => { const A = window.__app, s = A.state(); const before = s.medications.map(m => ({...m}));
          const meds = A.mergeMeds(before, f.medications, true);
          Object.assign(s, {headline: f.headline, alerts: f.alerts, monitoring: f.monitoring, questions: f.questions, medications: meds});
          s.timeline.push({date: "Nov 27", text: "Caregiver: Urgent care gave him Bactrim DS."});
          localStorage.setItem('careboard.v2', JSON.stringify(s)); }""", fin)
        pg.reload(); pg.wait_for_timeout(1200)
        sc = pg.evaluate(SCROLLERS)
        dims = pg.evaluate("[document.documentElement.scrollWidth, innerWidth, document.documentElement.scrollHeight]")
        small_tap = pg.evaluate("""() => [...document.querySelectorAll('button,textarea')].filter(e => { const r = e.getBoundingClientRect(); return r.width && r.height < 40; }).map(e => e.id || e.className)""")
        tiny_text = pg.evaluate("""() => [...new Set([...document.querySelectorAll('body *')].filter(e => e.childNodes.length && [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim()) && e.getClientRects().length && parseFloat(getComputedStyle(e).fontSize) < 11).map(e => e.tagName + '.' + e.className))]""")
        ta = pg.evaluate("parseFloat(getComputedStyle(document.getElementById('ev')).fontSize)")
        print(name, w, h, "doc", dims, "scrollers", sc, "smalltap", small_tap, "tinytext", tiny_text, "textarea_px", ta, "errs", errs)
        pg.screenshot(path=f"{out}-{name}.png", full_page=name in ("phone", "small"))
        if name == "phone":
            pg.screenshot(path=f"{out}-phone-top.png")
        ctx.close()
    b.close()
