"""Find recipes on the approved sites from the Opskrifter tab and add one as a family dish (sites are stand-ins: fixtures/sites)."""
import re
from playwright.sync_api import sync_playwright
B = "http://localhost:8788"; PW = "testpass-12345"; errs = []; F = [0]
def ok(c, m): print(("PASS " if c else "FAIL ") + m); F[0] += 0 if c else 1
POST = "([p,b])=>fetch(p,{method:'POST',headers:{'Content-Type':'application/json','X-MP':'1'},body:JSON.stringify(b)}).then(async r=>Object.assign(await r.json(),{_s:r.status}))"
with sync_playwright() as p:
    br = p.chromium.launch()
    def page():
        pg = br.new_context(viewport={"width": 390, "height": 844}).new_page(); pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.route(re.compile(r"fonts\.(googleapis|gstatic)"), lambda r: r.abort()); return pg
    post = lambda g, path, body: g.evaluate(POST, [path, body])
    a = page(); a.goto(B + "/login"); a.wait_for_timeout(400)
    a.fill("#name", "RTJ"); a.fill("#user", "rtj"); a.fill("#pw", PW); a.fill("#pw2", PW); a.click("#go"); a.wait_for_url(B + "/"); a.wait_for_timeout(700)
    def user(n, perms):
        j = post(a, "/api/admin/users", {"create": 1, "name": n, "username": n.lower(), "p": perms}); g = page(); g.goto(j["link"]); g.wait_for_timeout(400)
        g.fill("#pw", PW); g.fill("#pw2", PW); g.click("#go"); g.wait_for_url(B + "/"); g.wait_for_timeout(700); return g
    v = user("VTJ", {"rate": 1})
    # --- server
    j = post(a, "/api/recipefind", {"q": "kylling"})
    srcs = {r["src"] for r in j["results"]}; urls = [r["url"] for r in j["results"]]; names = [r["n"] for r in j["results"]]
    ok(srcs == {"Valdemarsro", "Mummum", "Madens Verden"} and not j["failed"], "search covers all three sites (Madens Verden via its search page): %s" % sorted(srcs))
    ok("https://www.valdemarsro.dk/kyllingefrikadeller/" in urls and "Kylling i cremet parmesan- og hvidløgssauce" in names, "Valdemarsro results parsed from the search page, entities decoded")
    ok(not any("/opskrifter/" in u or "/om/" in u or "/kontakt/" in u or "bamse" in u or "category" in u for u in urls), "menu links are not results")
    ok(not any("madplan" in n.lower() for n in names) and not any("example.com" in u for u in urls), "meal plans and other sites are left out")
    ok("Asiatisk bowl med kylling & risnudler" in names, "titles from the WordPress search are decoded")
    ok(post(a, "/api/recipefind", {"q": "k"})["_s"] == 400, "too short search is refused")
    r = post(a, "/api/recipeimport", {"url": "https://mummum.dk/orzo-med-kylling-og-citron/"})
    ok(r.get("n") == "Orzo med kylling og citron" and r["serv"] == 4 and r["t"] == 20 and r["total"] == 35 and r["src"] == "Mummum", "JSON-LD recipe: name, servings, work and total time")
    ok(len(r["ing"]) == 12 and r["s"] == ["Trin et: steg kyllingen.", "Trin to: kog orzo & rør fløde i.", "Trin tre: vend spinat og citron i."], "ingredient lines and steps (sections flattened)")
    r2 = post(a, "/api/recipeimport", {"url": "https://madensverden.dk/kyllingelaar-i-hvidvin/"})
    ok(r2.get("n") == "Kyllingelår i hvidvin" and r2["serv"] == 4 and r2["t"] == 15 and len(r2["s"]) == 2, "Recipe inside a Yoast @graph")
    r3 = post(a, "/api/recipeimport", {"url": "https://www.valdemarsro.dk/kyllingefrikadeller/"})
    ok(r3.get("n") == "Kyllingefrikadeller" and r3["t"] == 30 and r3["total"] == 60 and r3["serv"] == 4 and len(r3["ing"]) == 5 and r3["s"] == ["Rør farsen.", "Steg frikadellerne."], "microdata recipe (Valdemarsro)")
    ok(post(a, "/api/recipeimport", {"url": "https://madensverden.dk/ugens-madplan-uge-53/"})["_s"] == 422, "a page without a recipe says so")
    ok(post(a, "/api/recipeimport", {"url": "https://example.com/opskrift/"})["_s"] == 400 and post(a, "/api/recipeimport", {"url": "http://mummum.dk/x/"})["_s"] == 400, "only https links to the approved sites")
    ok(post(v, "/api/recipeimport", {"url": "https://mummum.dk/orzo-med-kylling-og-citron/"})["_s"] == 403, "importing needs the right to edit dishes")
    ok(post(v, "/api/recipefind", {"q": "kylling"})["_s"] == 200, "everyone logged in may search")
    # --- page: search, add, save
    a.click('.tabbar [data-v="opskrifter"]'); a.wait_for_timeout(300)
    ok(a.locator("#xSrch a").count() == 0 and not a.locator("#xFind .xfbtn").count(), "no site search button before typing")
    a.fill("#recQ", "kylling"); a.wait_for_timeout(200)
    ok("Valdemarsro, Mummum og Madens Verden" in a.locator("#xFind .xfbtn").inner_text(), "search button names the sites")
    a.click("#xFind .xfbtn"); a.wait_for_timeout(1200)
    n = a.locator("#xFind .xres li").count(); ok(n == 6 and a.locator("[data-xall]").count() == 1, "first 6 results with 'Vis alle' (%d)" % n)
    a.click("[data-xall]"); a.wait_for_timeout(200); ok(a.locator("#xFind .xres li").count() > 6, "Vis alle shows the rest")
    ok(a.locator("#xFind .xres li a").first.get_attribute("target") == "_blank", "each result links to the site")
    li = a.locator("#xFind .xres li", has_text="Orzo med kylling og citron"); li.locator("[data-ximp]").click(); a.wait_for_timeout(1200)
    ok(a.locator("#recDlg").is_visible() and a.locator("#recH").inner_text() == "Ny ret fra Mummum", "'+ Tilføj' opens a new dish filled from the recipe")
    ok(a.locator("#recDlg input[name=n]").input_value() == "Orzo med kylling og citron" and a.locator("#recDlg input[name=t]").input_value() == "20" and a.locator("#recDlg input[name=url]").input_value() == "https://mummum.dk/orzo-med-kylling-og-citron/", "name, work time and link filled in")
    ok("Tid i alt 35 min." in a.locator("#recDlg textarea[name=en]").input_value(), "total time in the description")
    rows = a.evaluate("[...document.querySelectorAll('#recDlg .ir')].map(r=>[r.querySelector('.ik').value,r.querySelector('.iqn').value,r.querySelector('.ipp').value,(r.querySelector('.iorig')||{}).textContent||''])")
    keys = [x[0] for x in rows]
    ok(len(rows) == 10, "salt, pepper and oil are skipped (%d rows)" % len(rows))
    ok(rows[0][:3] == ["kyl", "150", "1"], "600 g kyllingebryst for 4 → 150 g per person: %s" % rows[0][:3])
    ok(keys[1] == "pasta" and keys[2] == "hvidlog" and rows[2][1] == "0.5" and keys[3] == "log" and keys[4] == "flode" and rows[4][1] == "0.5" and keys[5] == "citron" and keys[6] == "parm" and keys[7] == "bspin", "ingredients matched: %s" % keys)
    ok(keys[8] == "paprika" and rows[8][2] == "0", "spice in packs: per dish")
    ok(keys[9] == "" and "kokosmælk" in rows[9][3], "unknown ingredient left to choose, with the recipe's own line")
    ok("Fra opskriften: 600 g kyllingebryst" in rows[0][3], "each row shows the recipe's line")
    ok(a.locator("#recDlg textarea[name=s]").input_value().split("\n") == ["Trin et: steg kyllingen.", "Trin to: kog orzo & rør fløde i.", "Trin tre: vend spinat og citron i."], "the site's steps are copied")
    ok("1 linje mangler" in a.locator("#recMsg").inner_text(), "says how many lines need a choice")
    a.click("#recDlg button[type=submit]"); a.wait_for_timeout(500)
    ok("Vælg en ingrediens" in a.locator("#recMsg").inner_text(), "can't save before every line has an ingredient")
    a.locator("#recDlg .ir").nth(9).locator(".idel").click()
    a.click("#recDlg button[type=submit]"); a.wait_for_timeout(1500)
    ok("Gemt" in a.locator("#recMsg").inner_text(), "saved")
    st = a.evaluate("fetch('/api/state').then(r=>r.json())")
    own = [x for x in st["recipes"] if x["custom"]]
    d = own[0]["d"] if own else {}
    ok(len(own) == 1 and d.get("src") == "Mummum" and d.get("url") == "https://mummum.dk/orzo-med-kylling-og-citron/" and len(d.get("s", [])) == 3 and len(d.get("i", [])) == 9, "stored as the family's own dish with source Mummum")
    a.click("#recDlg [data-rclose]"); a.fill("#recQ", "orzo med kylling"); a.wait_for_timeout(300)
    ok(a.locator("#recList .rc", has_text="Orzo med kylling og citron").count() == 1 and "Mummum" in a.locator("#recList .rc", has_text="Orzo med kylling og citron").inner_text(), "the new dish is in the recipe list")
    # paste a link in "+ Ny ret"
    a.fill("#recQ", ""); a.click(".rnew"); a.wait_for_timeout(300)
    a.fill("#rimpUrl", "https://www.valdemarsro.dk/kyllingefrikadeller/"); a.press("#rimpUrl", "Enter"); a.wait_for_timeout(1200)
    rows = a.evaluate("[...document.querySelectorAll('#recDlg .ir')].map(r=>[r.querySelector('.ik').value,r.querySelector('.iqn').value])")
    ok(a.locator("#recDlg input[name=n]").input_value() == "Kyllingefrikadeller" and rows[0] == ["hkyl", "100"] and rows[2] == ["aeg", "0.25"] and rows[3] == ["mel", "10"] and rows[4] == ["kart", "250"], "pasting a link fills the dish: %s" % rows)
    a.fill("#rimpUrl", "https://example.com/x"); a.click("[data-rimp]"); a.wait_for_timeout(800)
    ok("Linket skal være" in a.locator("#recMsg").inner_text(), "other sites are refused with a Danish message")
    a.click("#recDlg [data-rclose]")
    # a family member without the right: can search, can't add
    v.click('.tabbar [data-v="opskrifter"]'); v.wait_for_timeout(300); v.fill("#recQ", "kylling"); v.click("#xFind .xfbtn"); v.wait_for_timeout(1200)
    ok(v.locator("#xFind .xres li").count() > 0 and v.locator("[data-ximp]").count() == 0, "without the right: results but no '+ Tilføj'")
    br.close()
ok(not errs, "no page errors"); print("errors:", errs); print("FAILS", F[0])
