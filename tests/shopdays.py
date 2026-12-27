"""The shopping list covers only the days from today on; days that are over are left out ("Vis hele ugen" brings them back)."""
import re, datetime
from playwright.sync_api import sync_playwright
B = "http://localhost:8788"; PW = "testpass-12345"; errs = []; F = [0]
def ok(c, m): print(("PASS " if c else "FAIL ") + m); F[0] += 0 if c else 1
POST = "([p,b])=>fetch(p,{method:'POST',headers:{'Content-Type':'application/json','X-MP':'1'},body:JSON.stringify(b)}).then(r=>r.json())"
MO = ["jan","feb","mar","apr","maj","jun","jul","aug","sep","okt","nov","dec"]
with sync_playwright() as p:
    br = p.chromium.launch()
    # find the page's days, then pretend "today" is one of them
    c0 = br.new_context(); g = c0.new_page(); g.route(re.compile(r"fonts\.(googleapis|gstatic)"), lambda r: r.abort())
    g.goto(B + "/login"); g.wait_for_timeout(400)
    g.fill("#name", "RTJ"); g.fill("#user", "rtj"); g.fill("#pw", PW); g.fill("#pw2", PW); g.click("#go"); g.wait_for_url(B + "/"); g.wait_for_timeout(700)
    days = g.locator("#rows .csum .cd span").all_inner_texts(); week = int(re.search(r"Uge (\d+)", g.locator(".kicker").inner_text()).group(1)); meal = g.evaluate("fetch('/plan.json').then(r=>r.json())")["meal"]
    g.evaluate(POST, ["/api/plan", {"week": week, "meal": meal, "home": [1] * 7, "ppl": [4] * 7}])
    cookies = c0.cookies(); c0.close()
    def date_of(i):
        d, m = days[i].replace(".", "").split(); t = datetime.date.today()
        cand = [datetime.date(t.year + y, MO.index(m) + 1, int(d)) for y in (-1, 0, 1)]
        return min(cand, key=lambda x: abs((x - t).days))
    def at(i):
        c = br.new_context(viewport={"width": 390, "height": 844}); c.add_cookies(cookies); pg = c.new_page(); pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.route(re.compile(r"fonts\.(googleapis|gstatic)"), lambda r: r.abort())
        d = date_of(i); pg.clock.install(time=datetime.datetime(d.year, d.month, d.day, 17, 0)); pg.goto(B + "/"); pg.wait_for_timeout(1200)
        pg.click('.tabbar [data-v="indkob"]'); pg.wait_for_timeout(300); return c, pg
    c, pg = at(0)
    ok(pg.evaluate("cfShopFrom()") == 0 and pg.locator("#shopDays").is_hidden(), "first day of the week: whole week, no note")
    full = pg.evaluate("need()"); tot0 = pg.evaluate("Object.values(analyse().tot).reduce((a,b)=>Math.min(a,b))"); c.close()
    c, pg = at(4)
    ok(pg.evaluate("cfShopFrom()") == 4, "day 5: the list starts today")
    part = pg.evaluate("need()")
    ok(set(part) <= set(full) and all(part[k] <= full[k] + 1e-9 for k in part) and sum(part.values()) < sum(full.values()), "only part of the week is counted (%d of %d items)" % (len(part), len(full)))
    t4 = pg.evaluate("Object.values(analyse().tot).reduce((a,b)=>Math.min(a,b))")
    ok(t4 < tot0, "the list costs less than the whole week (%d < %d kr)" % (t4, tot0))
    note = pg.locator("#shopDays").inner_text()
    ok(pg.locator("#shopDays").is_visible() and "kun fra i dag" in note and "3 aftensmåltider" in note and "De 4 dage, der er gået, er taget ud." in note, "note says which days: " + note.split("\n")[0])
    pg.click("[data-shopall='1']"); pg.wait_for_timeout(400)
    ok(pg.evaluate("cfShopFrom()") == 0 and pg.evaluate("need()") == full and "hele ugen" in pg.locator("#shopDays").inner_text(), "'Vis hele ugen' brings back every day")
    pg.reload(); pg.wait_for_timeout(1200); ok(pg.evaluate("cfShopFrom()") == 0, "the choice is kept on this phone")
    pg.click('.tabbar [data-v="indkob"]'); pg.click("[data-shopall='0']"); pg.wait_for_timeout(400); ok(pg.evaluate("cfShopFrom()") == 4, "'Kun fra i dag' goes back"); c.close()
    c, pg = at(6)
    n6 = pg.locator("#shopDays").inner_text(); p6 = pg.evaluate("need()"); ok(sum(p6.values()) < sum(part.values()) and "1 aftensmåltid)" in n6, "last day: only today's dinner")
    # a new day starts while the app is open: the list follows when it comes back
    c.close(); c, pg = at(5)
    pg.clock.fast_forward("12:00:00"); pg.evaluate("document.dispatchEvent(new Event('visibilitychange'))"); pg.wait_for_timeout(500)
    ok(pg.evaluate("cfShopFrom()") == 6 and pg.evaluate("need()") == p6, "past midnight, the app drops the day that is over")
    c.close()
    # main store: only REMA 1000 or Netto; other chains are extra stops for their offers
    c, pg = at(0); pg.click('.tabbar [data-v="mere"]'); pg.evaluate("document.getElementById('showPrice').click()"); pg.wait_for_timeout(300); pg.click('#mainSw [data-m="auto"]'); pg.wait_for_timeout(300)
    ok([b.inner_text() for b in pg.locator("#mainSw button:visible").all()] == ["Billigst", "Netto", "REMA 1000"], "main store choices: Billigst, Netto, REMA 1000")
    bd = pg.locator("#boards .board"); ok(bd.count() == 2 and "priser kendt" in pg.locator("#boards").inner_text(), "totals only for REMA 1000 and Netto, with how many prices are known")
    ok("bruges kun som ekstra stop" in pg.locator("#verdict").inner_text(), "the other chains are named as extra stops")
    ok(pg.locator("#tbody td.na").count() > 0 and "REMA-pris" not in pg.locator("#tbody").inner_text(), "unknown prices show as '–', not as a borrowed REMA price")
    c.close(); br.close()
ok(not errs, "no page errors"); print("errors:", errs); print("FAILS", F[0])
