"""Settings + endpoint QA. usage: qa_settings.py <dashboard_url_without_default> <fake_base_url> <outprefix>"""
import json, sys
from playwright.sync_api import sync_playwright

url, fake, out = sys.argv[1], sys.argv[2], sys.argv[3]
res = {}
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    for name, vw in [("desk", {"width": 1920, "height": 1080}), ("phone", {"width": 390, "height": 844})]:
        ctx = b.new_context(viewport=vw, is_mobile=name == "phone", has_touch=name == "phone", device_scale_factor=2 if name == "phone" else 1)
        pg = ctx.new_page(); errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.goto(url); pg.wait_for_timeout(1000)
        r = {"auto_opened": pg.evaluate("document.getElementById('settings').open"), "headline": pg.inner_text("#headline")}
        pg.screenshot(path=f"{out}-{name}-settings.png")
        # bad URL is rejected
        pg.fill("#ep-base", "ftp://nope"); pg.click("#ep-save"); pg.wait_for_timeout(200)
        r["bad_url_kept_open"] = pg.evaluate("document.getElementById('settings').open"); r["bad_url_note"] = pg.inner_text("#ep-note")
        # wrong key -> error, right key -> models listed
        pg.fill("#ep-base", fake); pg.fill("#ep-key", "wrong"); pg.click("#ep-load"); pg.wait_for_timeout(800)
        r["wrong_key_note"] = pg.inner_text("#ep-note")
        pg.fill("#ep-key", "test-key"); pg.click("#ep-load"); pg.wait_for_timeout(800)
        r["load_note"] = pg.inner_text("#ep-note"); r["model_autofill"] = pg.input_value("#ep-model")
        pg.fill("#ep-label", "Test endpoint"); pg.click("#ep-save"); pg.wait_for_timeout(300)
        r["closed_after_save"] = not pg.evaluate("document.getElementById('settings').open")
        r["engine"] = pg.inner_text("#engine").replace("\n", " | ")
        # a real update through the fake endpoint (think tags in content, braces in reasoning)
        pg.fill("#ev", "Urgent care gave him Bactrim DS twice a day for 7 days."); pg.click("#go")
        pg.wait_for_function("!document.getElementById('go').disabled", timeout=30000); pg.wait_for_timeout(400)
        r["status"] = pg.inner_text("#st"); r["stats"] = pg.inner_text("#stats")
        r["has_bactrim"] = pg.evaluate("window.__app.state().medications.some(m => /bactrim/i.test(m.name))")
        r["content_has_think"] = pg.evaluate("/think/.test(window.__lastContent)")
        r["persisted"] = pg.evaluate("JSON.parse(localStorage.getItem('careboard.endpoint')).model")
        pg.screenshot(path=f"{out}-{name}-after.png")
        # server default restore
        pg.click("#engine"); pg.wait_for_timeout(200); pg.click("#ep-clear"); pg.wait_for_timeout(200)
        r["after_clear_engine"] = pg.inner_text("#engine").replace("\n", " | ")
        r["errors"] = errs
        res[name] = r
        ctx.close()
    b.close()
print(json.dumps(res, indent=1))
