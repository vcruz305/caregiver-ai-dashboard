import json, sys
from playwright.sync_api import sync_playwright
ok_url, bad_url, out = sys.argv[1], sys.argv[2], sys.argv[3]
res = {}
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    # 1. unit checks on helpers
    pg = b.new_page(viewport={"width": 1920, "height": 1080})
    errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto(ok_url); pg.wait_for_timeout(1200)
    res["units"] = pg.evaluate("""() => { const A = window.__app; const r = {};
      r.partial_mid_string = JSON.stringify(A.parsePartial('{"headline":"War'));
      r.partial_dangling_key = JSON.stringify(A.parsePartial('{"headline":"x","medications":[{"name":"A","do'));
      r.partial_array_str = JSON.stringify(A.parsePartial('{"questions":["one","tw'));
      r.complete_truncated = A.parseComplete('{"a":[1,2');
      r.complete_fenced = JSON.stringify(A.parseComplete('```json\\n{"a":"}x{"}\\n```'));
      r.times = JSON.stringify([A.normTimes(['with dinner']), A.normTimes('once daily at bedtime'), A.normTimes(['twice daily']), A.normTimes(['whenever']), A.normTimes([]), A.normTimes(['every day'])]);
      const cur = [{name:'Metformin',status:'active',times:['morning']},{name:'Aspirin',status:'active',times:['morning']}];
      r.merge_drop = JSON.stringify(A.mergeMeds(cur, [{name:'Metformin 500',status:'changed',times:['morning']}], true).map(m=>[m.name,m.status]));
      return r; }""")
    pg.screenshot(path=out + "-idle.png")
    # 2. XSS-ish event text renders inert
    pg.fill("#ev", "<img src=x onerror=window.__pwned=1> test"); 
    # 3. mobile layout
    mp = b.new_page(viewport={"width": 390, "height": 844}, is_mobile=True, device_scale_factor=2)
    mp.goto(ok_url); mp.wait_for_timeout(1200)
    res["mobile_overflow"] = mp.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
    mp.screenshot(path=out + "-mobile.png", full_page=True)
    # 4. failure path against a broken endpoint
    fp = b.new_page(viewport={"width": 1920, "height": 1080})
    fp.goto(bad_url); fp.wait_for_timeout(1000)
    before = fp.evaluate("JSON.stringify(window.__app.state().medications.map(m=>m.name))")
    fp.fill("#ev", "<img src=x onerror=window.__pwned=1> started warfarin"); fp.click("#go")
    fp.wait_for_function("!document.getElementById('go').disabled", timeout=60000); fp.wait_for_timeout(500)
    res["fail_status"] = fp.inner_text("#st"); res["fail_stats"] = fp.inner_text("#stats")
    res["fail_meds_unchanged"] = before == fp.evaluate("JSON.stringify(window.__app.state().medications.map(m=>m.name))")
    res["fail_log_marked"] = fp.evaluate("!!document.querySelector('.log li.failed')")
    res["xss"] = fp.evaluate("!!window.__pwned")
    fp.screenshot(path=out + "-fail.png")
    # 5. reset + persistence
    fp.reload(); fp.wait_for_timeout(1000)
    res["persisted_failed_log"] = fp.evaluate("window.__app.state().timeline.length")
    fp.click("#reset"); fp.wait_for_timeout(300)
    res["after_reset_log"] = fp.evaluate("window.__app.state().timeline.length")
    res["errors"] = errs
    b.close()
print(json.dumps(res, indent=1))
