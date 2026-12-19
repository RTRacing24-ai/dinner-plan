# Ønskeret, the shared shopping list between phones, and cooking mode (Cloudflare version)
import re, json
from playwright.sync_api import sync_playwright
B="http://localhost:8788"; PW="testpass-12345"; errs=[]; F=[0]
def ok(c,m): print(("PASS " if c else "FAIL ")+m); F[0]+=0 if c else 1
H={"Content-Type":"application/json","X-MP":"1"}
def page(ctx,who):
    pg=ctx.new_page(); pg.on("pageerror",lambda e:errs.append(f"{who}: {e}"))
    pg.route(re.compile(r"fonts\.(googleapis|gstatic)"),lambda r:r.abort()); return pg
def tab(pg,v): pg.click(f'.tabbar [data-v="{v}"]'); pg.wait_for_timeout(250)
with sync_playwright() as p:
    br=p.chromium.launch()
    ca=br.new_context(viewport={"width":390,"height":844}); pa=page(ca,"RTJ")
    pa.goto(B+"/login"); pa.wait_for_timeout(300)
    pa.fill("#name","RTJ"); pa.fill("#user","rtj"); pa.fill("#pw",PW); pa.fill("#pw2",PW); pa.click("#go"); pa.wait_for_url(B+"/")
    r=pa.request.post(B+"/api/admin/users",data=json.dumps({"create":1,"name":"CTJ","username":"ctj","p":{"rate":1,"shop":1,"add":1},"fam":True}),headers=H).json()
    cb=br.new_context(viewport={"width":390,"height":844}); pb=page(cb,"CTJ")
    pb.goto(B+r["link"] if r["link"].startswith("/") else r["link"]); pb.wait_for_timeout(400)
    pb.fill("#pw",PW); pb.fill("#pw2",PW); pb.click("#go"); pb.wait_for_url(B+"/"); pb.wait_for_timeout(800)
    pa.reload(); pa.wait_for_timeout(800)

    # ---- Ønskeret
    tab(pb,"opskrifter"); pb.locator("#recList [data-ropen]").first.click(); pb.wait_for_timeout(200)
    first=pb.locator("#recList li.rc.open b").first.inner_text()
    pb.locator("#recList [data-wish]").first.click(); pb.wait_for_timeout(600)
    ok(pb.locator("#recList [data-wishdel]").count()==1 and "Ønsket" in pb.locator("#recList .rmsg").first.inner_text(),"wish a dish for next week")
    ok("ønsket af CTJ" in pb.locator("#recList li.rc.open .rsrc").inner_text(),"the card says who wished it")
    pub=br.new_context().request.get(B+"/api/wishes").json()
    ok(len(pub["wishes"])==1 and pub["wishes"][0]["n"]==1 and "CTJ" not in json.dumps(pub),"public wish list has the dish without names: "+json.dumps(pub))
    pa.reload(); pa.wait_for_timeout(800)
    ok(pa.locator("#wishNote").is_visible() and first in pa.locator("#wishNote").inner_text() and "CTJ" in pa.locator("#wishNote").inner_text(),"Uge view shows the family's wishes")
    pa.locator("#wishNote [data-wishlink]").click(); pa.wait_for_timeout(300)
    ok(pa.locator("#recCount").inner_text().startswith("1 ret"),"'Ønsk en ret' opens Opskrifter filtered to the wished dishes")
    ids=pb.evaluate("M.filter(m=>!m.own).slice(1,4).map(m=>m.id)") if False else pb.evaluate("[...document.querySelectorAll('#recList [data-ropen]')].slice(1,4).map(b=>b.dataset.ropen)")
    for i in ids: rr=pb.request.post(B+"/api/wish",data=json.dumps({"add":i}),headers=H)
    ok(rr.status==400 and "3 retter" in rr.text(),"at most 3 wishes per person")
    pb.locator("#recList [data-wishdel]").first.click(); pb.wait_for_timeout(600)
    ok(pb.locator("#recList [data-wish]").count()>=1,"remove a wish")

    # ---- Shared shopping list
    tab(pa,"indkob"); tab(pb,"indkob")
    c1=pa.locator("#cols input[data-t]").nth(0); key=c1.get_attribute("data-t"); c1.check(); pa.wait_for_timeout(700)
    pb.wait_for_timeout(5000)
    cbx=pb.locator(f'#cols input[data-t="{key}"]').first
    ok(cbx.is_checked(),"a tick on one phone shows on the other phone within a few seconds")
    ok("RTJ" in pb.locator(f'#cols input[data-t="{key}"]').first.locator("xpath=ancestor::li").inner_text(),"the other phone sees who ticked it")
    cbx.uncheck(); pb.wait_for_timeout(700); pa.wait_for_timeout(5000)
    ok(not pa.locator(f'#cols input[data-t="{key}"]').first.is_checked(),"unticking syncs back")
    pa.locator("#cols input[data-t]").nth(1).check(); pa.wait_for_timeout(600)
    pb.reload(); pb.wait_for_timeout(900); tab(pb,"indkob")
    ok(pb.locator("#cols input[data-t]:checked").count()==1,"ticks are kept after reopening the app")
    pa.fill("#xin","Kaffe"); pa.click("#xadd button"); pa.wait_for_timeout(500); pb.wait_for_timeout(5000)
    ok("Kaffe" in pb.locator("#xtra").inner_text(),"an extra item added on one phone shows on the other")
    pa.click("#uncheck"); pa.wait_for_timeout(600); pb.wait_for_timeout(5000)
    ok(pb.locator("#cols input[data-t]:checked").count()==0,"'Fjern alle flueben' clears every phone")

    # ---- Cooking mode
    tab(pa,"uge")
    li=pa.locator("#rows > li.today").first if pa.locator("#rows > li.today").count() else pa.locator("#rows > li").first
    if li.locator(".csum[aria-expanded=false]").count(): li.locator(".csum").click(); pa.wait_for_timeout(200)
    li.locator("details.rec summary").click(); pa.wait_for_timeout(200)
    li.locator("[data-cook]").click(); pa.wait_for_timeout(400)
    d=pa.locator("dialog#cook")
    ok(d.is_visible() and "Ingredienser" in d.inner_text() and d.locator(".ckings li").count()>0,"cooking mode opens on the ingredients")
    pa.click("dialog#cook .cknext"); pa.wait_for_timeout(200)
    ok("Trin 1 af" in d.inner_text(),"Start goes to step 1")
    n=int(re.search(r"Trin 1 af (\d+)",d.inner_text()).group(1))
    for _ in range(n): pa.click("dialog#cook .cknext"); pa.wait_for_timeout(120)
    ok(d.is_visible() is False,"Færdig closes cooking mode")
    # timers, with a fake clock: "Kogt torsk med sennepssovs" step 2 says "ca. 3 min"
    cc=br.new_context(viewport={"width":390,"height":844},storage_state=ca.storage_state()); pc=page(cc,"RTJ-clock"); pc.clock.install()
    pc.goto(B+"/"); pc.wait_for_timeout(900); tab(pc,"opskrifter"); pc.fill("#recQ","Kogt torsk"); pc.wait_for_timeout(300)
    pc.locator("#recList [data-ropen]").first.click(); pc.wait_for_timeout(200); pc.locator("#recList [data-cookid]").first.click(); pc.wait_for_timeout(300)
    pc.click("dialog#cook .cknext"); pc.click("dialog#cook .cknext"); pc.wait_for_timeout(200)
    t=pc.locator("dialog#cook [data-ck=timer]")
    ok(t.count()==2 and "3 min" in t.first.inner_text() and "12 min" in t.last.inner_text(),"a step that says 3 min and 12 min gets a timer button for each")
    t.first.click(); pc.clock.run_for(2000); pc.wait_for_timeout(200)
    ok(re.search(r"2:5\d",pc.locator("dialog#cook .cktimers").inner_text()) is not None,"the timer counts down: "+pc.locator("dialog#cook .cktimers").inner_text().replace("\n"," "))
    pc.clock.run_for(185000); pc.wait_for_timeout(200)
    ok("Tiden er gået" in pc.locator("dialog#cook .cktimers").inner_text(),"the timer says when time is up")
    cc.close()
    tab(pa,"opskrifter"); pa.evaluate("RF='alle';renderRec()"); pa.locator("#recList [data-ropen]").first.click(); pa.wait_for_timeout(200)
    pa.locator("#recList [data-cookid]").first.click(); pa.wait_for_timeout(300)
    ok(pa.locator("dialog#cook").is_visible() and "4 personer" in pa.locator("dialog#cook").inner_text(),"cooking mode also opens from Opskrifter")
    pa.click("dialog#cook .ckx"); pa.wait_for_timeout(200)
    pa.set_viewport_size({"width":390,"height":844})
    br.close()
print("errors",errs,"FAILS",F[0])
