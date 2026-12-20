# Ønskeret, the shared shopping list between phones, and cooking mode (Cloudflare version)
import re, json, os
from playwright.sync_api import sync_playwright
R=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
cur=open(R+"/index.html",encoding="utf-8").read(); W=int(re.search(r"const WEEK=(\d+)",cur).group(1))
mine=not os.path.exists(R+"/naeste.html")
if mine:  # a stand-in next week, like tests/next.py
    NW=W%53+1
    open(R+"/naeste.html","w",encoding="utf-8").write(cur.replace(f"const WEEK={W};",f"const WEEK={NW};").replace(f"-w{W}-",f"-w{NW}-"))
    json.dump({"week":NW,"label":f"Uge {NW} · testuge"},open(R+"/naeste.json","w"))
else: NW=json.load(open(R+"/naeste.json"))["week"]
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
    r=pa.request.post(B+"/api/admin/users",data=json.dumps({"create":1,"name":"CTJ","username":"ctj","p":{"rate":1,"attend":1,"shop":1,"add":1},"fam":True}),headers=H).json()
    cb=br.new_context(viewport={"width":390,"height":844}); pb=page(cb,"CTJ")
    pb.goto(B+r["link"] if r["link"].startswith("/") else r["link"]); pb.wait_for_timeout(400)
    pb.fill("#pw",PW); pb.fill("#pw2",PW); pb.click("#go"); pb.wait_for_url(B+"/"); pb.wait_for_timeout(1500)

    # ---- "new meal plan" pop-up
    pop=pb.locator("dialog#nwPop")
    ok(pop.is_visible() and "Næste uges madplan er klar" in pop.inner_text() and "Sæt dit navn på de dage, du er med til aftensmad, og giv lyd, hvis der er en ret, du ikke kan lide." in pop.inner_text(),"a new meal plan shows a pop-up")
    ok(pop.locator(".nwl li").count()>=4 and pop.locator(".nwl li .nwn").count()+0>=1,"the pop-up lists next week (days off grouped in one line)")
    b0=pop.locator("[data-nwa]").first; day=int(b0.get_attribute("data-nwa")); b0.click(); pb.wait_for_timeout(600)
    st=pb.evaluate("fetch('/api/state').then(r=>r.json())")
    ok("CTJ" in json.dumps(((st.get("attend") or {}).get(str(NW)) or {}).get(str(day),[])) and "ikke med" in pop.locator("#nwMsg").inner_text(),"'Spiser ikke med' in the pop-up is saved for next week")
    pop.locator("[data-nwa]").first.click(); pb.wait_for_timeout(500)
    dk=pop.locator("[data-nwd]").first; did=dk.get_attribute("data-nwd"); dk.click(); pb.wait_for_timeout(600)
    info=br.new_context().request.get(B+"/api/recipesinfo").json()
    ok(any(x["id"]==did for x in info.get("disliked",[])) and "CTJ" not in json.dumps(info),"'Kan ikke lide' is saved and shown to the Saturday plan without names")
    pop.locator("[data-nwx=close]").click(); pb.wait_for_timeout(500)
    ok(not pop.is_visible(),"Færdig closes the pop-up")
    pb.reload(); pb.wait_for_timeout(1500)
    ok(pb.locator("dialog#nwPop[open]").count()==0,"the pop-up comes only once per new plan")
    pa.goto(B+"/admin"); pa.wait_for_timeout(700); pa.click("#popAll"); pa.wait_for_timeout(500)
    ok("Alle får pop-uppen" in pa.locator("#pMsg").inner_text(),"Administration can show the pop-up to everyone again")
    pb.reload(); pb.wait_for_timeout(1500)
    ok(pb.locator("dialog#nwPop[open]").count()==1,"after that the pop-up comes again")
    pb.click("dialog#nwPop [data-nwx=go]"); pb.wait_for_url(B+"/naeste"); pb.wait_for_timeout(800)
    pb.goto(B+"/"); pb.wait_for_timeout(1500)
    ok(pb.locator("dialog#nwPop[open]").count()==0,"'Se næste uge' opens next week and the pop-up counts as seen"); pa.goto(B+"/"); pa.wait_for_timeout(900)
    pa.reload(); pa.wait_for_timeout(1500)
    if pa.locator("dialog#nwPop[open]").count(): pa.keyboard.press("Escape"); pa.wait_for_timeout(400)
    tab(pb,"opskrifter"); pb.fill("#recQ",""); pb.evaluate("RF='alle';renderRec()")

    # ---- phone notifications (Web Push): a stand-in phone subscription and the stand-in push service in tests/server.mjs
    import base64, os as _os
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives import serialization, hashes
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature
    b64u=lambda b: base64.urlsafe_b64encode(b).rstrip(b"=").decode(); unb=lambda s: base64.urlsafe_b64decode(s+"="*(-len(s)%4))
    uapriv=ec.generate_private_key(ec.SECP256R1()); uapub=uapriv.public_key().public_bytes(serialization.Encoding.X962,serialization.PublicFormat.UncompressedPoint); auth=_os.urandom(16)
    k=pb.request.get(B+"/api/push").json()
    ok(len(unb(k["key"]))==65 and k["on"] is False,"the app has a public key for notifications (made automatically)")
    sub={"endpoint":B+"/__push/ctj","keys":{"p256dh":b64u(uapub),"auth":b64u(auth)}}
    ok(pb.request.post(B+"/api/push",data=json.dumps({"on":True,"sub":sub}),headers=H).ok and pb.request.get(B+"/api/push").json()["on"],"a phone can turn notifications on")
    pb.request.post(B+"/api/push",data=json.dumps({"on":True,"sub":{"endpoint":B+"/__push/gone","keys":sub["keys"]}}),headers=H)
    ok(pb.request.post(B+"/api/admin/push",data=json.dumps({"text":"x"}),headers=H).status==403,"only the admin can send to everyone")
    def decrypt(e):
        body=base64.b64decode(e["body"]); salt,keyid,ct=body[:16],body[21:86],body[86:]
        shared=uapriv.exchange(ec.ECDH(),ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(),keyid))
        ikm=HKDF(hashes.SHA256(),32,auth,b"WebPush: info\0"+uapub+keyid).derive(shared)
        cek=HKDF(hashes.SHA256(),16,salt,b"Content-Encoding: aes128gcm\0").derive(ikm); nonce=HKDF(hashes.SHA256(),12,salt,b"Content-Encoding: nonce\0").derive(ikm)
        pt=AESGCM(cek).decrypt(nonce,ct,None); return json.loads(pt.rstrip(b"\x00")[:-1])
    def vapid_ok(e):
        a=e["headers"].get("authorization",""); m=re.match(r"vapid t=([^.]+)\.([^.]+)\.([^,]+), k=(\S+)",a)
        if not m: return False
        pub=ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(),unb(m.group(4))); sig=unb(m.group(3))
        try: pub.verify(encode_dss_signature(int.from_bytes(sig[:32],"big"),int.from_bytes(sig[32:],"big")),(m.group(1)+"."+m.group(2)).encode(),ec.ECDSA(hashes.SHA256())); return json.loads(unb(m.group(2)))["aud"]==B
        except Exception: return False
    r1=pa.request.post(B+"/api/admin/push",data=json.dumps({"text":"Husk Spiser med"}),headers=H).json()
    log=pa.request.get(B+"/__pushlog").json(); e1=[e for e in log if e["path"]=="/__push/ctj"][-1]
    ok(r1["sent"]==1 and r1["gone"]==1,"Administration sends to every phone and drops phones that are gone: "+json.dumps(r1))
    ok(decrypt(e1)["body"]=="Husk Spiser med" and e1["headers"].get("content-encoding")=="aes128gcm" and vapid_ok(e1),"the message is encrypted for the phone (aes128gcm) and signed (VAPID)")
    r2=br.new_context().request.get(B+"/api/pushnext").json(); r3=br.new_context().request.get(B+"/api/pushnext").json()
    log=pa.request.get(B+"/__pushlog").json(); e2=[e for e in log if e["path"]=="/__push/ctj"][-1]
    ok(r2.get("sent")==1 and "Næste uges madplan er klar"==decrypt(e2)["title"] and decrypt(e2)["url"]=="/naeste","a new plan sends 'Næste uges madplan er klar' to the phones")
    ok(r3.get("sent")==0 and "allerede" in r3.get("why",""),"…only once per new plan")
    pb.request.post(B+"/api/push",data=json.dumps({"on":False,"sub":sub}),headers=H)
    ok(pb.request.get(B+"/api/push").json()["on"] is False,"a phone can turn notifications off")
    tab(pb,"mere"); pb.wait_for_timeout(500)
    ok("Beskeder på telefonen" in pb.locator("#pushCard").inner_text(),"Mere has a card for notifications")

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

    # ---- search with several words
    pa.goto(B+"/"); pa.wait_for_timeout(700); tab(pa,"opskrifter"); pa.evaluate("RF='alle'"); pa.fill("#recQ","kylling, broccoli"); pa.wait_for_timeout(300)
    names=pa.locator("#recList .rcn b").all_inner_texts()
    ok(len(names)>=1 and any("broccoli" in n.lower() for n in names),"search for several words finds dishes with all of them: "+", ".join(names[:5]))
    hrefs=pa.locator("#xSrch a").evaluate_all("as=>as.map(a=>a.href)")
    ok(len(hrefs)==6 and "valdemarsro.dk/?s=kylling%20broccoli" in hrefs[0] and "mummum.dk" in hrefs[1] and "madensverden.dk" in hrefs[2] and "rema1000.dk" in hrefs[3] and pa.locator("#xSrch a").first.get_attribute("target")=="_blank","external search links to the recipe sites with the same words")
    pa.fill("#recQ","kylling"); pa.wait_for_timeout(300); n1=pa.locator("#recList .rcn b").count()
    ok(len(names)<n1,"more words narrow the list")
    pa.fill("#recQ",""); pa.wait_for_timeout(200)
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
if mine:
    for f in ("naeste.html","naeste.json"): os.remove(R+"/"+f)
print("errors",errs,"FAILS",F[0])
