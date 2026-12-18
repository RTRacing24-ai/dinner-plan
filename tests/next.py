"""'Næste uge': next week's plan as its own page (/naeste) in the Cloudflare version.
The Saturday task writes naeste.html + naeste.json on the cloudflare branch. If they are not there,
this test makes a stand-in copy of index.html with the next week number and removes it again."""
import re, json, os
from playwright.sync_api import sync_playwright
B = "http://localhost:8788"; PW = "testpass-12345"; errs = []; F = [0]
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def ok(c, m): print(("PASS " if c else "FAIL ") + m); F[0] += 0 if c else 1

cur = open(R + "/index.html", encoding="utf-8").read()
W = int(re.search(r"const WEEK=(\d+)", cur).group(1))
mine = not os.path.exists(R + "/naeste.html")
if mine:
    NW = W % 53 + 1
    s = cur.replace(f"const WEEK={W};", f"const WEEK={NW};").replace(f"-w{W}-", f"-w{NW}-")
    s = re.sub(r'<p class="kicker">[^<]*</p>', f'<p class="kicker">Uge {NW} · testuge</p>', s, count=1)
    open(R + "/naeste.html", "w", encoding="utf-8").write(s)
    json.dump({"week": NW, "label": f"Uge {NW} · testuge"}, open(R + "/naeste.json", "w"))
else:
    NW = json.load(open(R + "/naeste.json"))["week"]
    ok(re.search(r"const WEEK=(\d+)", open(R + "/naeste.html", encoding="utf-8").read()).group(1) == str(NW), "naeste.html and naeste.json name the same week")

def state(pg): return pg.evaluate("fetch('/api/state').then(r=>r.json())")
try:
    with sync_playwright() as p:
        br = p.chromium.launch(); c = br.new_context(viewport={"width": 390, "height": 844}); pg = c.new_page()
        pg.on("pageerror", lambda e: errs.append(str(e))); pg.route(re.compile(r"fonts\.(googleapis|gstatic)"), lambda r: r.abort())
        # not logged in: the next-week page is closed too
        g = br.new_context().new_page(); g.goto(B + "/naeste"); g.wait_for_timeout(300)
        ok(g.url.endswith("/login"), "/naeste needs login"); g.close()
        pg.goto(B + "/login"); pg.wait_for_timeout(400)
        pg.fill("#name", "RTJ"); pg.fill("#user", "rtj"); pg.fill("#pw", PW); pg.fill("#pw2", PW); pg.click("#go"); pg.wait_for_url(B + "/"); pg.wait_for_timeout(800)
        sw = pg.locator("#wkSw")
        ok(sw.is_visible() and f"Næste uge · uge {NW}" in sw.inner_text(), "this week shows the switch with next week's number")
        ok(pg.locator('#wkSw a[href="/"]').get_attribute("aria-current") == "page", "'Denne uge' is marked")
        pg.click('.tabbar [data-v="opskrifter"]'); pg.wait_for_timeout(250); ok(sw.is_hidden(), "switch only in the Uge view")
        pg.click('.tabbar [data-v="uge"]'); pg.wait_for_timeout(250)
        pg.click('#wkSw a[href="/naeste"]'); pg.wait_for_url(B + "/naeste"); pg.wait_for_timeout(900)
        ok(f"Uge {NW}" in pg.locator(".kicker").text_content(), "next-week page shows its own week")
        ok(pg.locator(".tabbar").count() == 1 and pg.locator("#rows .csum").count() == 7, "logged in, with tabs and 7 days")
        ok(pg.locator('#wkSw a[href="/naeste"]').get_attribute("aria-current") == "page" and pg.locator(".wknote").is_visible(), "'Næste uge' marked, with a short note")
        # change Monday on next week: saved for next week only
        before = state(pg); old_this = (before.get("plans") or {}).get(str(W))
        pg.evaluate("document.querySelectorAll('#rows .csum[aria-expanded=false]').forEach(b=>b.click())"); pg.wait_for_timeout(200)
        m0 = pg.locator("#rows > li").first.locator(".csum b").nth(1).inner_text()
        pg.locator("#rows > li").first.locator(".chgbtn").click(); pg.wait_for_timeout(150); pg.locator("#rows > li").first.locator("[data-swap]").first.click(); pg.wait_for_timeout(2800)
        m1 = pg.locator("#rows > li").first.locator(".csum b").nth(1).inner_text()
        st = state(pg); pl = (st.get("plans") or {})
        ok(m1 != m0 and str(NW) in pl, f"swapping a dish on next week saves week {NW} ({m0} → {m1})")
        ok(pl.get(str(W)) == old_this, "this week's family plan is untouched")
        pg.click('#wkSw a[href="/"]'); pg.wait_for_url(B + "/"); pg.wait_for_timeout(800)
        ok(f"Uge {W}" in pg.locator(".kicker").text_content(), "back on this week")
        if mine:
            json.dump({"week": W}, open(R + "/naeste.json", "w")); pg.reload(); pg.wait_for_timeout(800)
            ok(pg.locator("#wkSw").count() == 0, "after Monday's switch-over (same week) the switch is gone")
            os.remove(R + "/naeste.json"); pg.reload(); pg.wait_for_timeout(800)
            ok(pg.locator("#wkSw").count() == 0, "no next week yet: no switch")
        ok(not errs, "no page errors")
        br.close()
finally:
    if mine:
        for f in ("naeste.html", "naeste.json"):
            try: os.remove(R + "/" + f)
            except FileNotFoundError: pass
print("errors:", errs)
