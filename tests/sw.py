import re
from playwright.sync_api import sync_playwright
B="http://localhost:8788"; PW="testpass-12345"; errs=[]; F=[0]
def openall(pg): pg.evaluate("for(let i=0;i<7;i++){const b=document.querySelector('#rows .csum[data-cs=\"'+i+'\"]');if(b&&b.getAttribute('aria-expanded')==='false')b.click()}")
def ok(c,m): print(("PASS " if c else "FAIL ")+m); F[0]+=0 if c else 1
with sync_playwright() as p:
    br=p.chromium.launch()
    _nc=br.new_context
    def _ctx(**kw):
        c=_nc(**kw); c.add_init_script("try{sessionStorage.setItem('mp-open','[0,1,2,3,4,5,6]')}catch(e){}"); return c
    br.new_context=_ctx
    c=br.new_context(viewport={"width":390,"height":844},service_workers="allow"); pg=c.new_page()
    pg.on("pageerror",lambda e:errs.append(str(e)))
    def fix(route):
        r=route.fetch(max_redirects=0)
        if r.status!=200: route.fulfill(response=r); return
        b=r.text().replace('location.protocol==="https:"','true'); route.fulfill(response=r,body=b)
    pg.route(re.compile(r"fonts\.(googleapis|gstatic)"),lambda r:r.abort())
    pg.route(B+"/",fix)
    pg.goto(B+"/login"); pg.wait_for_timeout(500)
    pg.fill("#name","RTJ"); pg.fill("#user","rtj"); pg.fill("#pw",PW); pg.fill("#pw2",PW); pg.click("#go"); pg.wait_for_url(B+"/"); pg.wait_for_timeout(1500)
    ok(pg.evaluate("navigator.serviceWorker.controller!==null || navigator.serviceWorker.getRegistration().then(r=>!!r)"),"service worker registered")
    pg.unroute(B+"/"); pg.reload(); pg.wait_for_timeout(1000)
    ok(pg.evaluate("!!navigator.serviceWorker.controller"),"page controlled by service worker")
    ok(pg.evaluate("!!window.CF && document.documentElement.classList.contains('cf')"),"page loads through SW with login data")
    pg.goto(B+"/admin"); pg.wait_for_timeout(800); ok(pg.url.endswith("/admin") and pg.locator("#list .card").count()==1,"admin page through SW")
    pg.goto(B+"/"); pg.wait_for_timeout(800); openall(pg)
    pg.click('.tabbar [data-v="mere"]'); pg.wait_for_timeout(250); pg.click("#cfOut"); pg.wait_for_url("**/login"); pg.wait_for_timeout(500)
    ok(pg.evaluate("caches.keys().then(async ks=>{let n=0;for(const k of ks)n+=(await (await caches.open(k)).keys()).filter(r=>!/\\/login/.test(r.url)).length;return n})")==0,"logging out removes the saved copy of the plan")
    pg.goto(B+"/"); pg.wait_for_timeout(1000); openall(pg)
    ok(pg.url.endswith("/login") and pg.locator("#go").is_visible(),"logged out: / goes to login through SW ("+pg.url+")")
    pg.fill("#user","rtj"); pg.fill("#pw",PW); pg.click("#go"); pg.wait_for_url(B+"/"); pg.wait_for_timeout(1000)
    ok(pg.evaluate("!!window.CF"),"log in again works")
    pg.goto(B+"/index.html"); pg.wait_for_timeout(800); ok(pg.url==B+"/" and pg.evaluate("!!window.CF"),"home-screen start address /index.html works")
    c.set_offline(True); pg.reload(); pg.wait_for_timeout(1000)
    ok(pg.locator("h1").first.inner_text()=="Vores madplan","offline: cached plan shows")
    c.set_offline(False)
    # wrong invite link
    pg.goto(B+"/login#invite=AAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"); pg.wait_for_timeout(600)
    ok("udløbet" in pg.locator("#msg").inner_text(),"bad invite link explained: "+pg.locator("#msg").inner_text())
    # unknown username
    pg.goto(B+"/login"); pg.wait_for_timeout(500)
    print("   logged-in user on /login ->",pg.url)
    br.close()
print("errors",errs,"FAILS",F[0])
