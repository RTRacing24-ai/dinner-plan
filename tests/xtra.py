"""The family's own items ("Ekstra varer") on the shopping list: shown with the groceries, with a shared checkbox."""
import re
from playwright.sync_api import sync_playwright
B = "http://localhost:8788"; PW = "testpass-12345"; errs = []; F = [0]
def ok(c, m): print(("PASS " if c else "FAIL ") + m); F[0] += 0 if c else 1
POST = "([p,b])=>fetch(p,{method:'POST',headers:{'Content-Type':'application/json','X-MP':'1'},body:JSON.stringify(b)}).then(r=>r.json())"
with sync_playwright() as p:
    br = p.chromium.launch()
    def page():
        pg = br.new_context(viewport={"width": 390, "height": 844}).new_page(); pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.route(re.compile(r"fonts\.(googleapis|gstatic)"), lambda r: r.abort()); return pg
    post = lambda g, path, body: g.evaluate(POST, [path, body])
    extras = lambda g: g.evaluate("fetch('/api/state').then(r=>r.json()).then(j=>j.extras)")
    shop = lambda g: (g.click('.tabbar [data-v="indkob"]'), g.wait_for_timeout(300))
    badge = lambda g: int(g.locator('.tabbar [data-v="indkob"] .badge').text_content())
    a = page(); a.goto(B + "/login"); a.wait_for_timeout(400)
    a.fill("#name", "RTJ"); a.fill("#user", "rtj"); a.fill("#pw", PW); a.fill("#pw2", PW); a.click("#go"); a.wait_for_url(B + "/"); a.wait_for_timeout(700)
    def user(n, perms):
        j = post(a, "/api/admin/users", {"create": 1, "name": n, "username": n.lower(), "p": perms}); g = page(); g.goto(j["link"]); g.wait_for_timeout(400)
        g.fill("#pw", PW); g.fill("#pw2", PW); g.click("#go"); g.wait_for_url(B + "/"); g.wait_for_timeout(700); return g
    b = user("ATJ", {"shop": 1, "add": 1}); v = user("VTJ", {"rate": 1})
    shop(a); shop(b); n0 = badge(a)
    b.fill("#xin", "Rundstykker"); b.click("#xadd button"); b.wait_for_timeout(500)
    ok(b.locator("#xin").input_value() == "", "the field is emptied after adding")
    a.fill("#xin", "havre"); a.focus("#xin"); a.wait_for_timeout(4800)
    it = a.locator("#cols .col").first.locator("li.xi:has-text('Rundstykker')")
    ok(it.count() == 1 and "ATJ" in it.inner_text(), "the item is in the main store's card, with who wrote it")
    ok(a.locator("#xtra li").count() == 0, "and no longer in its own list")
    ok(a.locator("#xin").input_value() == "havre" and a.evaluate("document.activeElement.id") == "xin", "typing isn't lost when another phone adds something")
    ok(badge(a) == n0 + 1, "the badge counts it")
    it.scroll_into_view_if_needed(); a.screenshot(path="/tmp/madplan-test-xitems.png")
    it.locator("input").check(); a.wait_for_timeout(500); ok("done" in it.get_attribute("class") and badge(a) == n0, "ticked: crossed out and not counted")
    b.wait_for_timeout(4500); bi = b.locator("#cols li.xi"); ok(bi.locator("input").is_checked() and "RTJ" in bi.locator(".tby").inner_text(), "the other phone sees the tick and who made it")
    a.reload(); a.wait_for_timeout(800); ok(a.locator("#cols li.xi input").is_checked(), "still ticked after opening again")
    ok(b.locator("[data-quick='Rundstykker']").count() == 1, "a bought item can be added again with one tap")
    b.click("[data-quick='Rundstykker']"); b.wait_for_timeout(500); x = extras(b); ok(len(x) == 1 and not x[0]["got"], "adding it again puts it back, unticked and only once")
    b.locator("#cols li.xi input").check(); b.wait_for_timeout(400); b.click("#uncheck"); b.wait_for_timeout(500); ok(not extras(b)[0]["got"] and not b.locator("#cols li.xi input").is_checked(), "'remove all ticks' also clears it")
    v.reload(); v.wait_for_timeout(700); shop(v); ok("Rundstykker" in v.locator("#cols").inner_text() and v.locator("#cols li.xi input").is_hidden() and v.locator("[data-xdel]").count() == 0, "without the right: visible, but no checkbox or ✕")
    ok("error" in post(v, "/api/extra", {"tick": x[0]["id"], "on": True}), "and the server refuses the tick")
    shop(a); a.wait_for_timeout(4500); a.evaluate("navigator.share=undefined;Object.defineProperty(navigator,'clipboard',{value:{writeText:async t=>{window.T=t}},configurable:true})")
    a.click("#copy"); a.wait_for_timeout(200); ok("Rundstykker" in a.evaluate("window.T"), "copied list has it")
    a.locator("#cols li.xi input").check(); a.wait_for_timeout(400); a.locator("#toRema").evaluate("b=>b.click()"); a.wait_for_timeout(300); ok("- Rundstykker" in a.evaluate("window.T"), "ticked own items go along to the REMA basket")
    a.locator("#cols li.xi [data-xdel]").click(); a.wait_for_timeout(500); ok(extras(a) == [] and a.locator("#cols .xg").count() == 0, "✕ removes it, heading too")
    # no dinners at all this week: the items still show
    post(a, "/api/extra", {"add": "Mælk"}); w = a.evaluate("+document.querySelector('.kicker').textContent.match(/Uge (\\d+)/)[1]"); pl = a.evaluate("fetch('/plan.json').then(r=>r.json())")
    post(a, "/api/plan", {"week": w, "meal": pl["meal"], "home": [0] * 7, "ppl": [4] * 7}); a.reload(); a.wait_for_timeout(1500); shop(a)
    ok(a.locator("#cols li.xi:has-text('Mælk') input").is_visible(), "no dinners planned: own items still show with a checkbox")
    br.close()
ok(not errs, "no page errors"); print("errors:", errs); print("FAILS", F[0])
