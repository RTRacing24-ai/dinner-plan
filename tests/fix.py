"""Regression tests for errors found in the December 2026 review: weekday names, a deleted own dish on the plan,
long dishes, renaming/deleting users, the offline copy and offers that haven't started yet."""
import re, json, datetime
from playwright.sync_api import sync_playwright
B = "http://localhost:8788"; PW = "testpass-12345"; errs = []; F = [0]
def ok(c, m): print(("PASS " if c else "FAIL ") + m); F[0] += 0 if c else 1
POST = "([p,b])=>fetch(p,{method:'POST',headers:{'Content-Type':'application/json','X-MP':'1'},body:JSON.stringify(b)}).then(r=>r.json())"
with sync_playwright() as p:
    br = p.chromium.launch(); c = br.new_context(viewport={"width": 390, "height": 844}, bypass_csp=True); pg = c.new_page()
    pg.on("pageerror", lambda e: errs.append(str(e))); pg.route(re.compile(r"fonts\.(googleapis|gstatic)"), lambda r: r.abort())
    def hook(route):  # the page's code lives inside a block, so give the test a way in
        r = route.fetch(max_redirects=0)
        if r.status != 200: route.fulfill(response=r); return
        route.fulfill(response=r, body=r.text().replace('const KEY="familymealplan', 'window.__t=x=>eval(x);const KEY="familymealplan', 1))
    pg.route(B + "/", hook); js = lambda code: pg.evaluate("c=>window.__t(c)", code)
    post = lambda path, body, page=None: (page or pg).evaluate(POST, [path, body])
    state = lambda page=None: (page or pg).evaluate("fetch('/api/state').then(r=>r.json())")
    pg.goto(B + "/login"); pg.wait_for_timeout(400)
    pg.fill("#name", "RTJ"); pg.fill("#user", "rtj"); pg.fill("#pw", PW); pg.fill("#pw2", PW); pg.click("#go"); pg.wait_for_url(B + "/"); pg.wait_for_timeout(800)
    week, dmeal = js("[WEEK, DEF.meal.slice()]")

    # 1 weekday names: tirsdag and torsdag have an extra s
    for i, name in ((0, "mandag"), (1, "tirsdag"), (3, "torsdag"), (5, "lørdag")):
        js(f"toggleAtt({i},'RTJ')"); pg.wait_for_timeout(500)
        t = pg.locator("#rnote").text_content(); ok(t.endswith(name + "."), f"day name {name}: {t}")

    # 2 a dish over the time limit that someone puts on the plan stays there
    ok(js("okT(byId.mmcalzone)") is False, "test dish is over the time limit")
    js("S.home[0]=1;S.meal[0]='mmcalzone';all()"); pg.wait_for_timeout(200)
    ok(js("S.meal[0]") == "mmcalzone", "a long dish put on the plan is not swapped away")
    ok(pg.evaluate("document.getElementById('sel0').value") == "mmcalzone", "the dish menu shows the long dish")
    pg.wait_for_timeout(2600); pg.reload(); pg.wait_for_timeout(1200)
    ok(js("S.meal[0]") == "mmcalzone", "still there after opening the app again")

    # 3 deleting the family's own dish only replaces that day; the rest of the family's plan is kept
    st = post("/api/recipe", {"id": "", "data": {"n": "Testret", "en": "", "t": 20, "i": [["kart", 200, 1]], "s": ["Kog."]}}); own = st["saved"]
    meals = [own, "bolognese", "karry", "pizza", "burger", "aeggekage", "kot"]
    post("/api/plan", {"week": week, "meal": meals, "home": [1] * 7, "ppl": [4] * 7})
    pg.evaluate("localStorage.clear()"); pg.reload(); pg.wait_for_timeout(1200)
    ok(js("S.meal") == meals, "plan with an own dish loads")
    post("/api/recipe", {"id": own, "deleted": True})
    pg.evaluate("localStorage.clear()"); pg.reload(); pg.wait_for_timeout(3500)
    now_ = js("S.meal"); ok(now_[1:] == meals[1:] and now_[0] == dmeal[0], f"other days are kept after the dish is deleted: {now_}")
    ok(state()["plans"][str(week)]["meal"][1:] == meals[1:], "and the family's saved plan is not overwritten")

    # 4 rename: wishes, dislikes and ticks follow the new name; 5 delete: nothing is left behind
    j = post("/api/admin/users", {"create": 1, "name": "CTJ", "username": "ctj", "p": {"rate": 1, "watch": 1, "shop": 1}}); uid = j["id"]; link = j["link"]
    c2 = br.new_context(); g = c2.new_page(); g.goto(link); g.wait_for_timeout(400); g.fill("#pw", PW); g.fill("#pw2", PW); g.click("#go"); g.wait_for_url(B + "/"); g.wait_for_timeout(600)
    post("/api/wish", {"add": "karry"}, g); post("/api/dislike", {"mid": "medister", "on": True}, g); post("/api/watch", {"add": "Kaffe"}, g)
    post("/api/ticks", {"week": week, "keys": ["kart"], "on": True}, g)
    post("/api/push", {"on": True, "sub": {"endpoint": B + "/__push/ctj", "keys": {"p256dh": "A" * 87, "auth": "B" * 22}}}, g)
    post("/api/admin/user", {"id": uid, "rename": True, "name": "CAM", "username": "ctj"}); s = state()
    ok([w["name"] for w in s["wishes"]] == ["CAM"], "rename: wishes follow"); ok([d["name"] for d in s["dislikes"]] == ["CAM"], "rename: dislikes follow")
    ok(s["ticks"][str(week)]["kart"] == "CAM", "rename: ticks follow"); ok(post("/api/admin/push", {"count": 1})["names"] == ["CAM"], "rename: phone notifications follow")
    post("/api/admin/user", {"id": uid, "del": True}); s = state()
    ok(not s["wishes"] and not s["dislikes"], "deleted user: wishes and dislikes are gone")
    ok(post("/api/admin/push", {"count": 1})["n"] == 0, "deleted user: no more phone notifications")
    ok("kaffe" not in pg.evaluate("fetch('/api/watchterms').then(r=>r.json())")["terms"], "deleted user: watched items are gone")

    # 6 an offer that starts later says so
    d = lambda n: (datetime.date.today() + datetime.timedelta(days=n)).isoformat()
    post("/api/watch", {"add": "Kaffe"}); pg.reload(); pg.wait_for_timeout(900)
    js("WJ=" + json.dumps({"made": d(0), "items": {"kaffe": [{"s": "netto", "n": "Kaffe nu", "p": 30, "from": d(0), "to": d(6)}, {"s": "rema", "n": "Kaffe senere", "p": 25, "from": d(2), "to": d(6)}]}}) + ";renderHunt()")
    li = pg.locator("#hunt .deals li"); a, b = li.nth(0).text_content(), li.nth(1).text_content()
    ok("senere" in a and "gælder fra" in a and "gælder fra" not in b, "an offer that starts later shows its start date: " + a)
    c2.close()

    # 7 offline copy: one saved copy per file, and the newest one is used
    c3 = br.new_context(service_workers="allow"); h = c3.new_page(); h.goto(B + "/login"); h.wait_for_timeout(300)
    h.evaluate("navigator.serviceWorker.register('/sw.js').then(()=>navigator.serviceWorker.ready)"); h.wait_for_timeout(500); h.reload(); h.wait_for_timeout(500)
    n = h.evaluate("(async()=>{for(const i of [1,2,3])await fetch('/manifest.webmanifest?t='+i);await new Promise(r=>setTimeout(r,400));let n=0;for(const k of await caches.keys())n+=(await (await caches.open(k)).keys()).filter(r=>r.url.includes('manifest.webmanifest')).length;return n})()")
    ok(n == 1, f"one saved copy per file ({n})")
    br.close()
ok(not errs, "no page errors"); print("errors:", errs); print("FAILS", F[0])
