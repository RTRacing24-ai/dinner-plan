import re, json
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
    def ctx(tag):
        c=br.new_context(viewport={"width":390,"height":844}); pg=c.new_page()
        pg.on("pageerror",lambda e:errs.append(f"{tag}: {e}")); pg.route(re.compile(r"fonts\.(googleapis|gstatic)"),lambda r:r.abort()); return pg
    pa=ctx("admin")
    pa.goto(B+"/login"); pa.wait_for_timeout(400)
    pa.fill("#name","RTJ"); pa.fill("#user","rtj"); pa.fill("#pw",PW); pa.fill("#pw2",PW); pa.click("#go"); pa.wait_for_url(B+"/")
    pa.evaluate("localStorage.setItem('dinnerplan-showshop','1')"); pa.reload(); pa.wait_for_timeout(800)
    first=pa.locator("#rows .row").first; old=first.locator("h3").inner_text(); mid=pa.evaluate("document.querySelector('#rows [data-redit]').dataset.redit")
    # edit a built-in dish from its recipe
    first.locator("details.rec summary").click(); first.locator("[data-redit]").click(); pa.wait_for_timeout(300)
    ok(pa.locator("#recDlg[open]").count()==1,"editor opens from the recipe")
    pa.fill("#recForm input[name=n]",old+" (vores)")
    pa.click("[data-iadd]"); r=pa.locator("#recForm .ir").last
    r.locator(".ik").select_option(label="Hakket skinkekød 4-7%"); r.locator(".iqn").fill("50"); r.locator(".ipp").select_option("1")
    ok(r.locator(".iu").inner_text()=="g","unit follows ingredient")
    pa.fill("#recForm textarea[name=s]","Trin et\nTrin to")
    pa.click("#recForm button[type=submit]"); pa.wait_for_timeout(600)
    ok("Gemt" in pa.locator("#recMsg").inner_text(),"saved: "+pa.locator("#recMsg").inner_text())
    pa.click("[data-rclose]"); pa.wait_for_timeout(300)
    t=pa.locator("#rows .row").first.inner_text(); ti=pa.locator("#rows .row").first.locator("ul.ing").text_content()
    ok(old+" (vores)" in t and "rettet af familien" in t and "skinkekød" in ti.lower(),"plan shows the edited dish with new ingredient and steps")
    ok("Trin to" in pa.locator("#rows .row").first.text_content(),"new steps shown")
    ok("skinkekød" in pa.locator("#cols").text_content().lower(),"new ingredient on shopping list")
    pa.reload(); pa.wait_for_timeout(800); openall(pa); ok(old+" (vores)" in pa.locator("#rows .row").first.inner_text(),"edit kept after reload")
    # new own dish
    pa.click('.tabbar [data-v="mere"]'); pa.wait_for_timeout(250); pa.click("#cfRec"); pa.wait_for_timeout(300); pa.click("[data-rnew]"); pa.wait_for_timeout(200)
    pa.fill("#recForm input[name=n]","Familiens kyllingegryde"); pa.fill("#recForm input[name=t]","25")
    r=pa.locator("#recForm .ir").first; r.locator(".ik").select_option(label="Hakket kalv og flæsk 8-12%"); r.locator(".iqn").fill("150")
    pa.fill("#recForm textarea[name=s]","Brun kødet\nKog det hele")
    pa.click("#recForm button[type=submit]"); pa.wait_for_timeout(600)
    ok("Gemt" in pa.locator("#recMsg").inner_text(),"own dish saved (with kalv og flæsk)")
    pa.click("[data-rclose]"); pa.click('.tabbar [data-v="uge"]'); pa.wait_for_timeout(250)
    D=pa.evaluate("[...document.querySelectorAll('#rows select')].map(s=>+s.dataset.i).filter(i=>i>0)[0]"); print("   using day",D)
    opts=pa.locator(f"#sel{D} option").all_inner_texts(); ok("Familiens kyllingegryde" in opts,"own dish can be chosen in the plan")
    pa.evaluate(f"(()=>{{const b=document.querySelector('#rows > li:nth-child({D+1}) .chgbtn');if(b&&b.getAttribute('aria-expanded')==='false')b.click()}})()"); pa.wait_for_timeout(150)
    pa.locator(f"#sel{D}").select_option(label="Familiens kyllingegryde"); pa.wait_for_timeout(2500)
    t=pa.locator("#rows .row").nth(D).inner_text(); ok("Familiens kyllingegryde" in t and "familiens egen ret" in t,"own dish planned")
    pa.reload(); pa.wait_for_timeout(900); openall(pa); ok("Familiens kyllingegryde" in pa.locator("#rows .row").nth(D).inner_text(),"own dish stays planned after reload")
    ok("kalv og flæsk" in pa.locator("#rows .row").nth(D).text_content().lower() and "HK gris & kalv 8-12%" in pa.locator("#cols").text_content(),"kalv og flæsk in recipe and shopping list (REMA 29,95)")
    print("   shop has kalv:", "kalv" in pa.locator("#cols").text_content().lower())
    # second user sees it, cannot edit
    pa.goto(B+"/admin"); pa.wait_for_timeout(400); (pa.locator("#nf").is_hidden() and pa.click("#newBtn")); pa.fill("#nName","CTJ"); pa.fill("#nUser","ctj"); pa.click("#nf button[type=submit]"); pa.wait_for_timeout(500)
    link=pa.locator("#nLink .link span").first.inner_text()
    pc=ctx("ctj"); pc.goto(link); pc.wait_for_timeout(400); pc.fill("#pw",PW); pc.fill("#pw2",PW); pc.click("#go"); pc.wait_for_url(B+"/"); pc.wait_for_timeout(900)
    ok("Familiens kyllingegryde" in pc.locator("#rows .row").nth(D).inner_text() and old+" (vores)" in pc.locator("#rows .row").first.inner_text(),"family member sees edited and own dishes")
    ok(pc.locator("[data-redit]").count()==0 and pc.locator("#cfRec").is_hidden(),"no editor without the right")
    r=pc.request.post(B+"/api/recipe",data=json.dumps({"id":mid,"hidden":True}),headers={"Content-Type":"application/json","X-MP":"1"}); ok(r.status==403,"server refuses edits without the right")
    # hide a dish
    pa.goto(B+"/"); pa.wait_for_timeout(800); openall(pa); pa.click('.tabbar [data-v="mere"]'); pa.wait_for_timeout(250); pa.click("#cfRec"); pa.wait_for_timeout(300)
    third=pa.evaluate("byId=null") if False else pa.locator("#rows .row").nth(D+1).locator("h3").inner_text()
    pa.locator(f"#recDlg .rl li:has(b:text-is('{third}')) [data-rhide]").click(); pa.wait_for_timeout(500)
    ok("skjult" in pa.locator(f"#recDlg .rl li:has(b:text-is('{third}'))").inner_text(),"dish hidden in list")
    pa.click("[data-rclose]"); pa.click('.tabbar [data-v="uge"]'); pa.wait_for_timeout(250)
    o0=pa.locator("#sel0 option").all_inner_texts(); ok(third not in o0,"hidden dish not offered on other days")
    # reset the edited one
    pa.locator("#rows .row").first.locator("details.rec summary").click(); pa.locator("#rows .row").first.locator("[data-redit]").click(); pa.wait_for_timeout(300)
    pa.click("[data-rreset]"); pa.wait_for_timeout(600); pa.click("[data-rclose]"); pa.wait_for_timeout(300)
    ok(pa.locator("#rows .row").first.locator("h3").inner_text()==old,"original restored")
    # delete own dish while planned
    pa.locator("#rows .row").nth(D).locator("details.rec summary").click(); pa.locator("#rows .row").nth(D).locator("[data-redit]").click(); pa.wait_for_timeout(300)
    pa.click("[data-rdel]"); pa.click("[data-rdel]"); pa.wait_for_timeout(700); pa.click("[data-rclose]"); pa.wait_for_timeout(300)
    pa.reload(); pa.wait_for_timeout(900); openall(pa)
    ok(pa.locator("#rows .row").count()==7,"page still works after deleting a planned own dish")
    ok("Familiens kyllingegryde" not in pa.locator("#sel0").inner_text(),"deleted dish no longer offered")
    pa.click('.tabbar [data-v="mere"]'); pa.wait_for_timeout(250); pa.click("#cfRec"); pa.wait_for_timeout(300); pa.click("[data-rnew]"); pa.wait_for_timeout(200); pa.screenshot(path="/tmp/madplan-test-editor.png")
    pa.click("[data-rlist]"); pa.wait_for_timeout(200); pa.screenshot(path="/tmp/madplan-test-reclist.png"); pa.click("[data-rclose]")
    # "+ Ny ret" in the Opskrifter tab
    pa.click('.tabbar [data-v="opskrifter"]'); pa.wait_for_timeout(300)
    ok(pa.locator("#recSec .rnew").is_visible(),"'+ Ny ret' button in Opskrifter"); pa.click("#recSec .rnew"); pa.wait_for_timeout(300)
    ok(pa.locator("#recDlg[open] #recH").inner_text()=="Ny ret","it opens an empty new dish"); pa.click("[data-rclose]")
    # delete a built-in dish for the family, then restore it
    did,dn=pa.evaluate("(()=>{const r=[...document.querySelectorAll('#recList .rc')].find(li=>!/på planen|egen ret/.test(li.textContent));return [r.querySelector('[data-ropen]').dataset.ropen,r.querySelector('b').textContent]})()")
    pa.click('.tabbar [data-v="mere"]'); pa.wait_for_timeout(250); pa.click("#cfRec"); pa.wait_for_timeout(300)
    pa.locator(f'#recDlg .rl [data-redit="{did}"]').click(); pa.wait_for_timeout(300)
    pa.click("[data-rdel]"); pa.click("[data-rdel]"); pa.wait_for_timeout(700)
    ok(pa.locator(f'#recDlg .rl > li [data-redit="{did}"]').count()==0 and "Slettede retter (1)" in pa.locator("#recDlg .rdels summary").inner_text(),"built-in dish deleted: under 'Slettede retter'")
    info=pa.evaluate("fetch('/api/recipesinfo').then(r=>r.json())"); ok(did in info["hidden"],"deleted dish is skipped by the Sunday plan task")
    pa.click("[data-rclose]"); pa.click('.tabbar [data-v="opskrifter"]'); pa.wait_for_timeout(300); pa.fill("#recQ",dn); pa.wait_for_timeout(200)
    ok(dn not in pa.locator("#recList").inner_text(),"deleted dish gone from Opskrifter")
    pa.reload(); pa.wait_for_timeout(900); pa.click('.tabbar [data-v="mere"]'); pa.wait_for_timeout(250); pa.click("#cfRec"); pa.wait_for_timeout(300)
    pa.click("#recDlg .rdels summary"); pa.click(f'[data-rundel="{did}"]'); pa.wait_for_timeout(700)
    ok(pa.locator(f'#recDlg .rl [data-redit="{did}"]').count()==1 and pa.locator("#recDlg .rdels").count()==0,"restored from 'Slettede retter'")
    pa.click("[data-rclose]"); pa.click('.tabbar [data-v="opskrifter"]'); pa.wait_for_timeout(300); pa.fill("#recQ",dn); pa.wait_for_timeout(200)
    ok(dn in pa.locator("#recList").inner_text(),"restored dish back in Opskrifter"); pa.fill("#recQ","")
    # delete straight from the recipe card, and from the editor's list
    pa.fill("#recQ",dn); pa.wait_for_timeout(200); b=pa.locator(f'#recList [data-ropen="{did}"]')
    if b.get_attribute("aria-expanded")!="true": b.click(); pa.wait_for_timeout(200)
    pa.click(f'[data-rcdel="{did}"]'); pa.click(f'[data-rcdel="{did}"]'); pa.wait_for_timeout(800)
    ok(dn not in pa.locator("#recList").inner_text() and "slettet" in pa.locator("#recCount").inner_text(),"'Slet retten' on the recipe card deletes it")
    pa.click('.tabbar [data-v="mere"]'); pa.wait_for_timeout(250); pa.click("#cfRec"); pa.wait_for_timeout(300)
    pa.click("#recDlg .rdels summary"); pa.click(f'[data-rundel="{did}"]'); pa.wait_for_timeout(700)
    pa.click(f'[data-rdelid="{did}"]'); pa.click(f'[data-rdelid="{did}"]'); pa.wait_for_timeout(700)
    ok("Slettede retter (1)" in pa.locator("#recDlg .rdels summary").inner_text(),"'Slet' in the editor list deletes it")
    pa.click("#recDlg .rdels summary"); pa.click(f'[data-rundel="{did}"]'); pa.wait_for_timeout(700); pa.click("[data-rclose]"); pa.click('.tabbar [data-v="opskrifter"]'); pa.wait_for_timeout(250); pa.fill("#recQ","")
    br.close()
print("errors",errs,"FAILS",F[0])
