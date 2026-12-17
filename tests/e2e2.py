import re, json
from playwright.sync_api import sync_playwright
B="http://localhost:8788"; PW="testpass-12345"; errs=[]; F=[0]
def ok(c,m): print(("PASS " if c else "FAIL ")+m); F[0]+=0 if c else 1
with sync_playwright() as p:
    br=p.chromium.launch(); a=br.new_context(viewport={"width":390,"height":844}); pa=a.new_page()
    pa.on("pageerror",lambda e:errs.append(str(e)))
    pa.route(re.compile(r"fonts\.(googleapis|gstatic)"),lambda r:r.abort())
    pa.goto(B+"/"); pa.wait_for_url("**/login"); pa.wait_for_timeout(300)
    pa.fill("#name","RTJ"); pa.fill("#user","rtj"); pa.fill("#pw",PW); pa.fill("#pw2",PW); pa.click("#go"); pa.wait_for_url(B+"/")
    pa.evaluate("localStorage.setItem('dinnerplan-showshop','1')"); pa.reload(); pa.wait_for_timeout(800)
    ok(pa.locator("#huntSec").is_visible(),"price hunter section visible")
    for t in ["Pepsi Max","Smør","Kaffe"]:
        pa.fill("#win",t); pa.click("#wadd button"); pa.wait_for_timeout(400)
    txt=pa.locator("#hunt").inner_text(); print(txt[:600])
    ok("10,00 kr" in txt and "29,00" in txt and "under" not in txt,"all Pepsi offers shown, no max price")
    ok("Normalpris i REMA 1000: 21,95 kr" in txt,"Smør normal price")
    ok("Kaffe" in txt and "Bliver tjekket" not in txt,"Kaffe shown without the Sunday text")
    ok(pa.locator("#huntNote").is_visible() and "1 af dine varer" in pa.locator("#huntNote").inner_text(),"header note")
    pa.locator("[data-hadd]").first.click(); pa.wait_for_timeout(500)
    ok("(Netto, 10,00 kr)" in pa.locator("#xtra").inner_text() or "(Lidl, 9,00 kr)" in pa.locator("#xtra").inner_text(),"deal added to list")
    ok(pa.locator("[data-hadd]").first.is_disabled(),"button shows on list")
    # quick chips: add Mælk, delete, then chip appears
    pa.fill("#xin","Mælk"); pa.click("#xadd button"); pa.wait_for_timeout(400)
    pa.locator("#xtra li:has-text('Mælk') [data-xdel]").click(); pa.wait_for_timeout(400)
    ok(pa.locator("[data-quick='Mælk']").count()==1,"quick chip for Mælk")
    pa.click("[data-quick='Mælk']"); pa.wait_for_timeout(400)
    ok("Mælk" in pa.locator("#xtra ul").inner_text() and pa.locator("[data-quick='Mælk']").count()==0,"quick chip adds Mælk")
    r=br.new_context().request.get(B+"/api/watchterms"); ok(r.json()=={"terms":["kaffe","pepsi max","smør"]},"public term list "+r.text())
    pa.locator("[data-wdel]").last.click(); pa.wait_for_timeout(400); ok("Kaffe" not in pa.locator("#hunt").inner_text(),"remove watched item")
    pa.goto(B+"/#huntSec"); pa.wait_for_timeout(600); pa.locator("#huntSec").scroll_into_view_if_needed(); pa.screenshot(path="/tmp/madplan-test-hunt.png")
    pa.goto(B+"/"); pa.wait_for_timeout(500); pa.screenshot(path="/tmp/madplan-test-hero.png")
    pa.locator("#xtra").scroll_into_view_if_needed(); pa.screenshot(path="/tmp/madplan-test-xtra.png")
    br.close()
print("errors",errs,"FAILS",F[0])
