import re, json
from playwright.sync_api import sync_playwright
B="http://localhost:8788"; PW="testpass-12345"; F=[0]; errs=[]
def openall(pg): pg.evaluate("for(let i=0;i<7;i++){const b=document.querySelector('#rows .csum[data-cs=\"'+i+'\"]');if(b&&b.getAttribute('aria-expanded')==='false')b.click()}")
def ok(c,m): print(("PASS " if c else "FAIL ")+m); F[0]+=0 if c else 1
with sync_playwright() as p:
    br=p.chromium.launch()
    _nc=br.new_context
    def _ctx(**kw):
        c=_nc(**kw); c.add_init_script("try{sessionStorage.setItem('mp-open','[0,1,2,3,4,5,6]')}catch(e){}"); return c
    br.new_context=_ctx
    c=br.new_context(); pg=c.new_page(); pg.on("pageerror",lambda e:errs.append(str(e)))
    pg.on("console",lambda m:errs.append("console: "+m.text) if m.type=="error" and "Content Security" in m.text else None)
    pg.route(re.compile(r"fonts\."),lambda r:r.abort())
    pg.goto(B+"/login"); pg.wait_for_timeout(300)
    pg.fill("#name","RTJ"); pg.fill("#user","rtj"); pg.fill("#pw","short-pw1"); pg.fill("#pw2","short-pw1"); pg.click("#go"); pg.wait_for_timeout(300)
    ok("10 tegn" in pg.locator("#msg").inner_text(),"9-character password refused")
    pg.fill("#pw",PW); pg.fill("#pw2",PW); pg.click("#go"); pg.wait_for_url(B+"/"); pg.wait_for_timeout(800)
    ck=[x for x in c.cookies() if "mp_s" in x["name"]][0]; ok(ck["name"]=="__Host-mp_s" and ck["httpOnly"] and ck["secure"],"session cookie __Host-, HttpOnly, Secure")
    ok(28*86400 < ck["expires"]-__import__("time").time() < 31*86400,"admin session lasts 30 days")
    r=c.request.get(B+"/"); h=r.headers
    ok("frame-ancestors 'none'" in h.get("content-security-policy","") and h.get("x-frame-options")=="DENY" and h.get("x-content-type-options")=="nosniff","protection headers on the page")
    ok("content-security-policy" in c.request.get(B+"/api/auth/status").headers and "content-security-policy" in c.request.get(B+"/login").headers,"headers on API and login page too")
    # page works under the CSP (no blocked scripts)
    ok(pg.locator("#rows .row").count()==7 and not errs,"plan works with the protection on "+str(errs[:2]))
    # IP guessing block
    x=br.new_context(); 
    for i in range(20): x.request.post(B+"/api/auth/login",data=json.dumps({"username":"user%d"%i,"password":"nopenopenope"}),headers={"Content-Type":"application/json","X-MP":"1"})
    r=x.request.post(B+"/api/auth/login",data=json.dumps({"username":"rtj","password":PW}),headers={"Content-Type":"application/json","X-MP":"1"})
    ok(r.status==429,"after 20 wrong tries from one network, even the right password waits (%d)"%r.status)
    r=x.request.get(B+"/api/auth/invite?t="+"A"*30); ok(r.status in (404,),"bad invite check")
    pg.goto(B+"/admin"); pg.wait_for_timeout(700)
    t=pg.locator("#log").inner_text(); ok("forkert adgangskode" in t and "oprettede administrator" in t,"login log shows attempts")
    ok("spærret" in pg.locator("#blk").inner_text(),"blocked network shown: "+pg.locator("#blk").inner_text())
    pg.screenshot(path="/tmp/madplan-test-sec.png",full_page=True)
    pg.click("#outAll"); pg.click("#outAll"); pg.wait_for_url("**/login"); pg.goto(B+"/"); pg.wait_for_timeout(300); ok(pg.url.endswith("/login"),"log everyone out works")
    for f in ("/CLAUDE.md","/tests/run_all.sh","/tools/naeste.sh","/.github/workflows/promote-next.yml","/functions/_middleware.js"):
        ok(c.request.get(B+f).status==404,"project file is not served: "+f)
    r=c.request.post(B+"/api/auth/login",data="null",headers={"Content-Type":"application/json","X-MP":"1"}); ok(r.status<500,f"login with a null body gives a normal error ({r.status})")
    r=c.request.post(B+"/api/plan",data='{"week":51,"meal":["","","","","","",""],"home":[1,1,1,1,1,1,1],"ppl":[2,2,2,2,2,2,2]}',headers={"Content-Type":"application/json","X-MP":"1"}); ok(r.status in (400,401,403),f"empty dishes are refused ({r.status})")
    br.close()
print("errors",errs,"FAILS",F[0])
