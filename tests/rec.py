import re, json
from playwright.sync_api import sync_playwright
B="http://localhost:8788"; PW="testpass-12345"; errs=[]; F=[0]
def ok(c,m): print(("PASS " if c else "FAIL ")+m); F[0]+=0 if c else 1
def view(pg,v): pg.click(f'.tabbar [data-v="{v}"]'); pg.wait_for_timeout(250)
with sync_playwright() as p:
    br=p.chromium.launch(); c=br.new_context(viewport={"width":390,"height":844}); pg=c.new_page()
    pg.on("pageerror",lambda e:errs.append(str(e))); pg.route(re.compile(r"fonts\.(googleapis|gstatic)"),lambda r:r.abort())
    pg.goto(B+"/login"); pg.wait_for_timeout(400)
    pg.fill("#name","RTJ"); pg.fill("#user","rtj"); pg.fill("#pw",PW); pg.fill("#pw2",PW); pg.click("#go"); pg.wait_for_url(B+"/"); pg.wait_for_timeout(800)
    # compact week
    ok(pg.locator("#rows .csum").count()==7,"7 compact day boxes")
    ok(pg.locator("#rows .row.open").count()<=1,"days start closed (except today)")
    pg.evaluate("document.querySelectorAll('#rows .csum[aria-expanded=true]').forEach(b=>b.click())"); pg.wait_for_timeout(200)
    h=pg.evaluate("document.querySelector('#rows').getBoundingClientRect().height"); ok(h<800,"whole week, closed, is short: %d px"%h)
    pg.locator('#rows .csum[data-cs="0"]').click(); pg.wait_for_timeout(200)
    ok(pg.locator("#rows > li").first.locator("[data-swap]").is_visible(),"tapping a day opens it")
    pg.reload(); pg.wait_for_timeout(700); ok(pg.locator("#rows > li").first.get_attribute("class").find("open")>=0,"open days stay open after reload")
    # recipes tab
    view(pg,"opskrifter")
    n=pg.locator("#recList .rc").count(); ok(n>20,"recipe list has %d dishes"%n)
    ok(pg.locator("#plan").is_hidden(),"week rows hidden in Opskrifter")
    pg.fill("#recQ","kebab"); pg.wait_for_timeout(200)
    ok(pg.locator("#recList .rc").count()>=1 and all("kebab" in t.lower() for t in pg.locator("#recList .rc b").all_inner_texts()),"search by name")
    pg.fill("#recQ","kalv og flæsk"); pg.wait_for_timeout(200); ok(any("Frikadeller" in t for t in pg.locator("#recList .rc b").all_inner_texts()),"search by ingredient finds the frikadeller")
    pg.fill("#recQ",""); pg.click('button[data-rf="hurtig"]'); pg.wait_for_timeout(200)
    ts=[int(re.search(r"(\d+) min",t).group(1)) for t in pg.locator("#recList .rcn span").all_inner_texts() if " min" in t]
    ok(ts and max(ts)<=20,"Hurtige shows only ≤20 min (%d dishes)"%len(ts))
    pg.click('button[data-rf="alle"]'); pg.wait_for_timeout(200)
    first=pg.locator("#recList [data-ropen]").first; rid=first.get_attribute("data-ropen"); first.click(); pg.wait_for_timeout(200)
    card=pg.locator("#recList .rc.open"); ok(card.count()==1 and card.locator("ul.ing li").count()>2,"recipe opens with ingredients")
    before=card.locator("ul.ing").inner_text(); card.locator('[data-rpp][data-d="1"]').click(); pg.wait_for_timeout(200)
    card=pg.locator("#recList .rc.open"); ok(card.locator(".rpp output").inner_text()=="5" and card.locator("ul.ing").inner_text()!=before,"+ person scales the ingredients")
    # put a dish on the plan: pick one that is not planned, put it on day 0
    pg.fill("#recQ","frikadeller"); pg.wait_for_timeout(200)
    b=pg.locator("#recList [data-ropen]").first; fid=b.get_attribute("data-ropen"); name=b.locator("b").inner_text()
    if b.get_attribute("aria-expanded")!="true": b.click(); pg.wait_for_timeout(200)
    pg.select_option(f'#rday-{fid}', "0"); pg.click(f'[data-rput="{fid}"]'); pg.wait_for_timeout(2500)
    ok("Sat på mandag" in pg.locator(f"#rmsg-{fid}").inner_text(),"'Sæt på planen' confirms")
    view(pg,"uge"); ok(name in pg.locator('#rows .csum[data-cs="0"]').inner_text(),"Monday now shows "+name)
    st=pg.evaluate("fetch('/api/state').then(r=>r.json()).then(j=>Object.values(j.plans||{})[0])")
    ok(st and st["meal"][0]==fid,"plan saved for the family")
    # sub-tabs
    view(pg,"opskrifter"); pg.click('#recSec button[data-sub="b"]'); pg.wait_for_timeout(300)
    ok(pg.locator("#extra").is_visible() and pg.locator("#recWrap").is_hidden(),"Morgenmad sub-tab shows breakfast ideas")
    pg.click('#recSec button[data-sub="s"]'); pg.wait_for_timeout(300); ok("mellemmåltider" in pg.locator("#xlead").inner_text().lower(),"Mellemmåltider sub-tab")
    pg.click('#recSec button[data-sub="d"]'); pg.wait_for_timeout(300); ok(pg.locator("#recList").is_visible() and pg.locator("#plan").is_hidden(),"back to dinner recipes")
    view(pg,"uge"); ok(pg.locator("#rows").is_visible() and pg.locator("#extra").is_hidden(),"week view unaffected")
    view(pg,"mere"); ok(pg.locator(".mhint.hp").is_visible() and pg.locator("#compare").is_hidden(),"hint shown when Priser is off")
    pg.locator('label[for="showPrice"]').click(); pg.wait_for_timeout(300); ok(pg.locator(".mhint.hp").is_hidden() and pg.locator("#compare").is_visible(),"Priser on: store comparison shows, hint gone")
    pg.screenshot(path="/tmp/madplan-test-week.png"); view(pg,"opskrifter"); pg.screenshot(path="/tmp/madplan-test-recipes.png")
    br.close()
print("errors",errs,"FAILS",F[0])
