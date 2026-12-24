import re, json, sys
from playwright.sync_api import sync_playwright
B="http://localhost:8788"
PW="testpass-12345"
errs=[]
def watch(pg,tag):
    pg.on("pageerror",lambda e:errs.append(f"{tag}: {e}"))
    pg.on("console",lambda m:errs.append(f"{tag} console: {m.text}") if m.type=="error" and "fonts.g" not in m.text and "Failed to load resource" not in m.text else None)
def openall(pg): pg.evaluate("for(let i=0;i<7;i++){const b=document.querySelector('#rows .csum[data-cs=\"'+i+'\"]');if(b&&b.getAttribute('aria-expanded')==='false')b.click()}")
def ok(c,msg):
    print(("PASS " if c else "FAIL ")+msg)
    if not c: ok.fail+=1
ok.fail=0
with sync_playwright() as p:
    br=p.chromium.launch()
    _nc=br.new_context
    def _ctx(**kw):
        c=_nc(**kw); c.add_init_script("try{sessionStorage.setItem('mp-open','[0,1,2,3,4,5,6]')}catch(e){}"); return c
    br.new_context=_ctx
    # 1 admin setup
    a=br.new_context(viewport={"width":390,"height":844}); pa=a.new_page(); watch(pa,"admin")
    pa.route(re.compile(r"fonts\.(googleapis|gstatic)"),lambda r:r.abort())
    pa.goto(B+"/"); pa.wait_for_url("**/login"); pa.wait_for_timeout(300)
    ok(pa.locator("#h").inner_text()=="Opret administrator","setup mode on first visit")
    pa.fill("#name","RTJ"); pa.fill("#user","rtj"); pa.fill("#pw",PW); pa.fill("#pw2",PW); pa.click("#go")
    pa.wait_for_url(B+"/"); pa.wait_for_timeout(800)
    pa.wait_for_timeout(600); openall(pa)
    cls=pa.evaluate("document.documentElement.className")
    ok("cf" in cls and "cfadm" in cls and "seeall" in cls and " ro" not in " "+cls,"admin classes: "+cls)
    pa.click('.tabbar [data-v="mere"]'); pa.wait_for_timeout(250); ok(pa.locator("#cfAdmin").is_visible(),"admin button visible")
    ok(pa.locator("#rowEdit").is_hidden() and pa.locator("#rowJoin").is_hidden(),"GitHub key rows hidden")
    # 2 admin page: create users
    pa.click("#cfAdmin"); pa.wait_for_url("**/admin"); pa.wait_for_timeout(500)
    ok("RTJ" in pa.locator("#list").inner_text(),"admin listed")
    def create(name,user,set_={}):
        (pa.locator("#nf").is_hidden() and pa.click("#newBtn")); pa.fill("#nName",name); pa.fill("#nUser",user)
        for k,v in set_.items():
            c=pa.locator(f'#nPerms [data-p="{k}"]')
            if c.is_checked()!=bool(v): c.click()
        pa.click("#nf button[type=submit]"); pa.wait_for_timeout(500)
        t=pa.locator("#nLink .link span").first.inner_text()
        # reset form checkboxes to default for next
        pa.goto(B+"/admin"); pa.wait_for_timeout(400)
        return t
    l_ctj=create("CTJ","ctj")
    l_atj=create("ATJ","atj",{"edit":1,"price":0,"mac":0,"extra":0,"others":0,"shop":0,"add":0})
    ok("/login#invite=" in l_ctj and "/login#invite=" in l_atj,"invite links made")
    ok(pa.locator("#list .card").count()==3,"3 users listed")
    pa.click("#imp"); pa.wait_for_timeout(600); print("   import:",pa.locator("#iMsg").inner_text())
    # duplicate name error
    (pa.locator("#nf").is_hidden() and pa.click("#newBtn")); pa.fill("#nName","CTJ"); pa.fill("#nUser","ctj2"); pa.click("#nf button[type=submit]"); pa.wait_for_timeout(400)
    ok("allerede" in pa.locator("#nMsg").inner_text(),"duplicate name refused")
    # 3 CTJ joins via invite
    c=br.new_context(viewport={"width":390,"height":844}); pc=c.new_page(); watch(pc,"ctj")
    pc.route(re.compile(r"fonts\.(googleapis|gstatic)"),lambda r:r.abort())
    pc.goto(l_ctj); pc.wait_for_timeout(500)
    ok("Velkommen, CTJ" in pc.locator("#h").inner_text(),"invite page greets CTJ")
    pc.fill("#pw",PW); pc.fill("#pw2",PW); pc.click("#go"); pc.wait_for_url(B+"/"); pc.wait_for_timeout(800)
    cls=pc.evaluate("document.documentElement.className")
    ok("ro" in cls.split() and "seeall" not in cls and "nox" not in cls,"CTJ classes: "+cls)
    ok(pc.locator("#xin").count()==1,"CTJ can add items")
    # rate first dish 4
    ok(pc.locator(".tabbar [data-v]").count()==5 and pc.locator("#rows .row").first.is_visible(),"bottom tabs, week view first")
    btn=pc.locator("#rows [data-rate][data-s='4']").first; mid=btn.get_attribute("data-rate"); btn.click(); pc.wait_for_timeout(600)
    ok("gemt" in pc.locator("#rnote").inner_text(),"CTJ rating saved: "+pc.locator("#rnote").inner_text())
    ok(pc.locator("#rows .stars .who").first.is_hidden() if pc.locator("#rows .stars .who").count() else True,"CTJ cannot see who rated")
    # attendance: own chip enabled, others disabled
    ok(pc.locator('#rows [data-att="0"][data-n="CTJ"]').is_enabled() and pc.locator('#rows [data-att="0"][data-n="RTJ"]').is_disabled(),"CTJ can only change own Spiser med")
    pc.click('#rows [data-att="0"][data-n="CTJ"]'); pc.wait_for_timeout(600)
    ok("spiser ikke med" in pc.locator("#rnote").inner_text(),"CTJ marked out monday")
    pc.evaluate("localStorage.setItem('dinnerplan-showshop','1')");pc.reload();pc.wait_for_timeout(700)
    pc.click('.tabbar [data-v="indkob"]'); pc.wait_for_timeout(250)
    pc.fill("#xin","Mælk"); pc.click("#xadd button"); pc.wait_for_timeout(500)
    ok("Mælk" in pc.locator("#cols").inner_text(),"extra item added")
    # 4 ATJ restricted
    t=br.new_context(viewport={"width":390,"height":844}); pt=t.new_page(); watch(pt,"atj")
    pt.route(re.compile(r"fonts\.(googleapis|gstatic)"),lambda r:r.abort())
    pt.goto(l_atj); pt.wait_for_timeout(400); pt.fill("#pw",PW); pt.fill("#pw2",PW); pt.click("#go"); pt.wait_for_url(B+"/"); pt.wait_for_timeout(800)
    pt.evaluate("localStorage.setItem('dinnerplan-showshop','1');localStorage.setItem('dinnerplan-showprices','1');localStorage.setItem('dinnerplan-showmacros','1')");pt.reload();pt.wait_for_timeout(700)
    cls=pt.evaluate("document.documentElement.className").split()
    ok(all(x in cls for x in ["nox","noprice","nomac","noshopdo","noadd"]) and "ro" not in cls,"ATJ classes: "+" ".join(cls))
    ok(pt.locator(".tabs").is_hidden() and pt.locator('#recSec button[data-sub="b"]').count()==0,"ATJ: no breakfast in Opskrifter")
    pt.click('.tabbar [data-v="indkob"]'); pt.wait_for_timeout(250)
    ok(pt.locator("#xin").count()==0,"ATJ cannot add items")
    ok("Mælk" in pt.locator("#cols").inner_text() and pt.locator("[data-xdel]").count()==0,"ATJ sees extra but cannot delete")
    pt.click('.tabbar [data-v="mere"]'); pt.wait_for_timeout(250); ok(pt.locator('label[for="showMac"]').is_hidden() and pt.locator('label[for="showPrice"]').is_hidden(),"ATJ: macro/price switches hidden")
    ok(pt.locator("#cfAdmin").is_hidden(),"ATJ: no admin button")
    # ATJ edits plan: swap tuesday
    before=pt.evaluate("JSON.parse(localStorage.getItem('dinnerplan-v3')||localStorage.getItem(Object.keys(localStorage).find(k=>k.startsWith('dinnerplan-v'))||'null')||'null')")
    pt.click('.tabbar [data-v="uge"]'); pt.wait_for_timeout(250); pt.locator('#rows .chgbtn').nth(1).click(); pt.wait_for_timeout(150); pt.locator('#rows [data-swap]:visible').first.click(); pt.wait_for_timeout(3000)
    st=pt.locator("#editStat").inner_text(); ok("Gemt for familien" in st,"ATJ plan change saved: "+st)
    # ATJ blocked from admin + rating? (rate allowed default) ; others' api
    r=pt.request.get(B+"/api/admin/users"); ok(r.status==403,"ATJ admin api blocked")
    pt.goto(B+"/admin"); pt.wait_for_timeout(300); ok(pt.url==B+"/","ATJ redirected away from admin page")
    # 5 admin sees CTJ's rating breakdown + plan change + attendance
    pa.goto(B+"/"); pa.wait_for_timeout(900); openall(pa); pa.click('.tabbar [data-v="uge"]'); pa.wait_for_timeout(250)
    sc=pa.evaluate("fetch('/api/state').then(r=>r.json()).then(j=>j.scores)")
    ok((sc.get(mid) or {}).get("CTJ")==4,"admin's data has CTJ's 4 stars on "+mid)
    w=pa.locator("#rows .stars .who"); ok(w.count()>0 and w.first.is_visible(),"admin sees who-rated lines: "+(w.first.inner_text() if w.count() else ""))
    sc2=pc.evaluate("fetch('/api/state').then(r=>r.json()).then(j=>j.scores)")
    ok(all(set(v.keys())<= {"CTJ"} for v in sc2.values()),"CTJ's data holds only her own stars")
    ok(pa.locator('#rows [data-att="0"][data-n="CTJ"]').get_attribute("aria-pressed")=="false","admin sees CTJ out on Monday")
    ok(pa.locator('#rows [data-att="0"][data-n="RTJ"]').is_enabled(),"admin can change others' Spiser med")
    # 6 rights change takes effect: give ATJ prices
    pa.goto(B+"/admin"); pa.wait_for_timeout(400)
    card=pa.locator('#list .card:has-text("ATJ")'); card.locator("summary").click(); card.locator('[data-p="price"]').click(); pa.wait_for_timeout(400)
    ok("Gemt" in card.locator(".msg").inner_text(),"rights saved")
    pt.goto(B+"/"); pt.wait_for_timeout(600); openall(pt); ok("noprice" not in pt.evaluate("document.documentElement.className").split() or pt.evaluate("localStorage.getItem('dinnerplan-showprices')")!="1","ATJ price perm now allowed (switch default off)")
    pt.click('.tabbar [data-v="mere"]'); pt.wait_for_timeout(250); ok(pt.locator('label[for="showPrice"]').is_visible(),"ATJ price switch visible after rights change")
    # 7 lockout
    x=br.new_context(); px=x.new_page()
    for i in range(5):
        r=px.request.post(B+"/api/auth/login",data=json.dumps({"username":"ctj","password":"wrong"}),headers={"Content-Type":"application/json","X-MP":"1"})
    r=px.request.post(B+"/api/auth/login",data=json.dumps({"username":"ctj","password":PW}),headers={"Content-Type":"application/json","X-MP":"1"})
    ok(r.status==429,"locked after 5 wrong passwords (%d)"%r.status)
    r=px.request.post(B+"/api/rate",data=json.dumps({"id":"x","n":3}),headers={"Content-Type":"application/json"})
    ok(r.status==403,"POST without X-MP refused")
    # 8 logout
    pc.click('.tabbar [data-v="mere"]'); pc.wait_for_timeout(250); pc.click("#cfOut"); pc.wait_for_url("**/login"); pc.goto(B+"/"); pc.wait_for_timeout(300)
    ok(pc.url.endswith("/login"),"logged out user sent to login")
    pc.fill("#user","ctj"); pc.fill("#pw","nope-nope"); pc.click("#go"); pc.wait_for_timeout(400)
    print("   wrong login msg:",pc.locator("#msg").inner_text())
    pa.goto(B+"/"); pa.wait_for_timeout(300); openall(pa); pa.screenshot(path="/tmp/madplan-test-admin_home.png",full_page=False)
    pt.goto(B+"/#shop"); pt.wait_for_timeout(400); pt.click('.tabbar [data-v="indkob"]'); pt.wait_for_timeout(250); pt.locator("#cols").scroll_into_view_if_needed(); pt.screenshot(path="/tmp/madplan-test-atj_shop.png")
    pa.goto(B+"/admin"); pa.wait_for_timeout(400); pa.screenshot(path="/tmp/madplan-test-admin_page.png",full_page=True)
    br.close()
print("errors:",errs)
print("FAILS",ok.fail)
