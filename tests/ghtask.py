import re
from playwright.sync_api import sync_playwright
F=[0]
def ok(c,m): print(("PASS " if c else "FAIL ")+m); F[0]+=0 if c else 1
with sync_playwright() as p:
    br=p.chromium.launch(); errs=[]
    pg=br.new_page(viewport={"width":375,"height":800}); pg.on("pageerror",lambda e:errs.append(str(e)))
    pg.route(re.compile(r"fonts\.|api\.github\.com"),lambda r:r.abort())
    pg.goto("http://localhost:8799/index.html"); pg.wait_for_timeout(1200)
    ok("ro" in pg.evaluate("document.documentElement.className").split(),"a) ro without key")
    ok(pg.locator("#rows .row").count()==7,"a) 7 dishes")
    ok(pg.locator("[data-swap]:visible").count()==0 and pg.locator(".stars .mine button:visible").count()==0,"a) no swap or star buttons")
    ok(pg.locator(".att").count()>0,"a) Spiser med chips")
    ok(pg.locator("#huntSec").is_hidden() and pg.locator("#rowCf").is_hidden(),"a) no Cloudflare parts")
    c2=br.new_context(viewport={"width":375,"height":800}); q=c2.new_page(); q.on("pageerror",lambda e:errs.append(str(e)))
    q.route(re.compile(r"fonts\.|api\.github\.com"),lambda r:r.abort())
    q.goto("http://localhost:8799/index.html")
    q.evaluate("['dinnerplan-showmacros','dinnerplan-showprices','dinnerplan-showshop'].forEach(k=>localStorage.setItem(k,'1'));localStorage.setItem('dinnerplan-ghtoken','test')"); q.reload(); q.wait_for_timeout(1200)
    q.click("#settings > summary")
    ok(q.locator(".stars .mine button:visible").count()>0,"b) star buttons")
    ok(q.locator("#rater").is_visible(),"b) Hvem bedømmer? picker")
    ok(q.locator("#rowAcc").is_visible(),"b) Familiens adgang")
    ok(q.locator("#cols li").count()>5 and q.locator("#tbody tr").count()>5,"b) comparison and shopping list")
    ok(q.locator("#xtra").count()==0 or q.locator("#xtra").inner_html()=="","b) no extra-items box on GitHub")
    print("errors",errs,"FAILS",F[0])
