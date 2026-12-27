// Cloudflare Pages: login, users and shared data for the family dinner plan.
// Runs in front of every request. Storage is a D1 database bound as "DB".
// The GitHub Pages copy of the site ignores this folder.

const PERMS = ["rate", "attend", "edit", "recipes", "shop", "add", "watch", "price", "mac", "extra", "others"];
const DEF_PERMS = { rate: 1, attend: 1, edit: 0, recipes: 0, shop: 1, add: 1, watch: 1, price: 1, mac: 1, extra: 1, others: 0 };
const ALL_PERMS = Object.fromEntries(PERMS.map(p => [p, 1]));
const COOKIE = "__Host-mp_s"; // __Host-: only this exact site, only over HTTPS
const SESSION_DAYS = 180, ADMIN_DAYS = 30;
const MIN_PW = 10;
const INVITE_DAYS = 14;
const ITER = 20000; // Cloudflare's free plan allows ~10 ms CPU per request; 20k PBKDF2 rounds take ~5 ms
const RAW = "https://raw.githubusercontent.com/RTRacing24-ai/dinner-plan/main/";

const PUBLIC = [/^\/login(\.html)?$/, /^\/api\/auth\//, /^\/icons\//, /^\/manifest\.webmanifest$/, /^\/sw\.js$/, /^\/favicon/];
const PAGES = new Set(["/", "/index.html", "/naeste", "/app.html", "/admin.html", "/admin"]);

// ---------- helpers ----------
const enc = new TextEncoder();
const b64u = buf => btoa(String.fromCharCode(...new Uint8Array(buf))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
const rnd = n => b64u(crypto.getRandomValues(new Uint8Array(n)));
const sha = async s => b64u(await crypto.subtle.digest("SHA-256", enc.encode(s)));
const now = () => Math.floor(Date.now() / 1000);
const json = (o, status = 200, headers = {}) =>
  new Response(JSON.stringify(o), { status, headers: Object.assign({ "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store" }, headers) });
const err = (msg, status = 400) => json({ error: msg }, status);
// Aalborg grocery chains (dealer names on eTilbudsavis) -> price hunter keys
const HUNT_DEALERS = { "netto": "netto", "rema 1000": "rema", "bilka": "bilka", "føtex": "foetex", "lidl": "lidl", "365discount": "coop365", "kvickly": "kvickly", "superbrugsen": "superbrugsen", "dagli'brugsen": "daglibrugsen", "meny": "meny", "spar": "spar", "min købmand": "minkobmand", "løvbjerg": "lovbjerg", "abc lavpris": "abc" };
const VARIANT = new Set(["max", "zero", "free", "fri", "light", "let", "mini", "kalorier", "0", "sukker", "uden", "lime", "cherry", "vanilla", "sukkerfri", "sugarfree", "original", "classic", "diet", "lemon", "orange"]);
const WISH_DAYS = 10;
const cphDate = d => d.toLocaleDateString("sv-SE", { timeZone: "Europe/Copenhagen" });
// A watched term may hold a size, e.g. "Pepsi Max 24x33 cl" or "smør 500 g": the words are matched
// against the offer's name, the size against the offer's quantity (ad names rarely contain the size)
const UNIT = { ml: ["ml", 1], cl: ["ml", 10], dl: ["ml", 100], l: ["ml", 1000], g: ["g", 1], kg: ["g", 1000] };
function huntTerm(term) {
  let t = norm(term).replace(/(\d),(\d)/g, "$1.$2"), pieces = null, size = null;
  const m = t.match(/(?:^|\s)(\d+)\s*[x×*]\s*(\d+(?:\.\d+)?)\s*(ml|cl|dl|l|g|kg)\b/) || t.match(/(?:^|\s)()(\d+(?:\.\d+)?)\s*(ml|cl|dl|l|g|kg)\b/);
  if (m) { if (m[1]) pieces = +m[1]; size = { b: UNIT[m[3]][0], v: +m[2] * UNIT[m[3]][1] }; t = t.replace(m[0], " "); }
  const pk = !m && t.match(/(?:^|\s)(\d+)\s*(?:stk|pak|pk)\b/);
  if (pk) { pieces = +pk[1]; t = t.replace(pk[0], " "); }
  return { words: t.split(" ").filter(w => w && w !== "x"), pieces, size };
}
function huntSizeOk(pt, q) {
  if (!pt.size && !pt.pieces) return true;
  q = q || {};
  const pc = q.pieces || {}, sz = q.size || {}, u = UNIT[String(q.unit?.symbol || "").toLowerCase()];
  if (pt.pieces) { const a = pc.from ?? 1, b = pc.to ?? a; if (pt.pieces < a || pt.pieces > b) return false; }
  if (pt.size) {
    if (!u || sz.from == null) return false;
    if (u[0] !== pt.size.b) return false;
    const a = sz.from * u[1], b = (sz.to ?? sz.from) * u[1];
    if (pt.size.v < a * 0.98 || pt.size.v > b * 1.02) return false;
  }
  return true;
}
const fmtN = n => String(Math.round(n * 100) / 100).replace(".", ",");
const clean = (s, n) => String(s == null ? "" : s).replace(/[\u0000-\u001f<>]/g, "").trim().slice(0, n);

// ---------- recipe search and import (approved recipe sites only) ----------
const RSITES = { "valdemarsro.dk": "Valdemarsro", "mummum.dk": "Mummum", "madensverden.dk": "Madens Verden", "rema1000.dk": "REMA 1000", "shop.rema1000.dk": "REMA 1000", "arla.dk": "Arla", "arlafoods.co.uk": "Arla" };
const rsite = u => { try { const x = new URL(u); if (x.protocol !== "https:") return null; return RSITES[x.hostname.replace(/^www\./, "")] || null; } catch (e) { return null; } };
const ENT = { amp: "&", lt: "<", gt: ">", quot: '"', apos: "'", nbsp: " ", aelig: "æ", AElig: "Æ", oslash: "ø", Oslash: "Ø", aring: "å", Aring: "Å", eacute: "é", ndash: "–", mdash: "—", hellip: "…", frac12: "½", frac14: "¼", frac34: "¾", rsquo: "’", lsquo: "‘", rdquo: "”", ldquo: "“", deg: "°" };
const unent = s => String(s || "").replace(/&(#x[0-9a-f]+|#\d+|[a-z]+);/gi, (m, e) => e[0] === "#" ? String.fromCodePoint(e[1] === "x" || e[1] === "X" ? parseInt(e.slice(2), 16) : +e.slice(1)) : ENT[e] ?? m);
const untag = s => unent(String(s || "").replace(/<br\s*\/?>/gi, " ").replace(/<[^>]*>/g, " ")).replace(/\s+/g, " ").trim();
const isoMin = s => { const m = /P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?/i.exec(String(s || "")); return m ? (+m[1] || 0) * 1440 + (+m[2] || 0) * 60 + (+m[3] || 0) : 0; };
const pageGet = async (env, u, accept) => {
  const r = await fetch(env.RECIPE_PROXY ? env.RECIPE_PROXY + encodeURIComponent(u) : u, { headers: { "User-Agent": "Mozilla/5.0 (compatible; Familiens-madplan/1.0)", "Accept": accept || "text/html,application/xhtml+xml", "Accept-Language": "da,en;q=0.8" }, redirect: "follow", signal: AbortSignal.timeout(9000) });
  if (!r.ok) throw new Error("status " + r.status);
  if (!env.RECIPE_PROXY && r.url && !rsite(r.url)) throw new Error("redirect");
  return (await r.text()).slice(0, 3000000);
};
// find a schema.org Recipe in the page: JSON-LD first, then microdata, then WP Recipe Maker markup
const findRecipe = html => {
  const walk = o => { if (!o || typeof o !== "object") return null; if (Array.isArray(o)) { for (const x of o) { const r = walk(x); if (r) return r; } return null; }
    const t = o["@type"]; if (t === "Recipe" || (Array.isArray(t) && t.includes("Recipe"))) return o; return walk(o["@graph"]) || walk(o.mainEntity); };
  for (const m of html.matchAll(/<script[^>]*application\/ld\+json[^>]*>([\s\S]*?)<\/script>/gi)) { try { const r = walk(JSON.parse(m[1].trim())); if (r) return r; } catch (e) {} }
  const ip = (name, all) => { const re = new RegExp(`<(\\w+)[^>]*itemprop=["']${name}["'][^>]*?(?:content=["']([^"']*)["'][^>]*)?(?:\\/>|>([\\s\\S]*?)<\\/\\1>)`, "gi"); const out = []; for (const m of html.matchAll(re)) { out.push(m[2] != null ? unent(m[2]) : m[3] || ""); if (!all) break; } return all ? out : out[0]; };
  const ing = ip("recipeIngredient", 1).concat(ip("ingredients", 1)).map(untag).filter(Boolean);
  if (ing.length) {
    const ins = ip("recipeInstructions", 1), steps = [];
    for (const b of ins) { const li = [...b.matchAll(/<(li|p)[^>]*>([\s\S]*?)<\/\1>/gi)].map(m => untag(m[2])).filter(Boolean); steps.push(...(li.length ? li : [untag(b)])); }
    const dt = n => { const m = new RegExp(`itemprop=["']${n}["'][^>]*(?:content|datetime)=["']([^"']+)["']|(?:content|datetime)=["']([^"']+)["'][^>]*itemprop=["']${n}["']`, "i").exec(html); return m ? m[1] || m[2] : ""; };
    return { name: untag(ip("name") || ""), recipeIngredient: ing, recipeInstructions: steps, prepTime: dt("prepTime"), totalTime: dt("totalTime"), cookTime: dt("cookTime"), recipeYield: untag(ip("recipeYield") || "") };
  }
  const cls = c => [...html.matchAll(new RegExp(`<(li|div|span|h2)[^>]*class=["'][^"']*\\b${c}\\b[^"']*["'][^>]*>([\\s\\S]*?)<\\/\\1>`, "gi"))].map(m => untag(m[2])).filter(Boolean);
  const wi = cls("wprm-recipe-ingredient");
  if (wi.length) return { name: cls("wprm-recipe-name")[0] || "", recipeIngredient: wi, recipeInstructions: cls("wprm-recipe-instruction-text"), recipeYield: cls("wprm-recipe-servings")[0] || "" };
  return null;
};
const recipeSteps = x => {
  const out = [], add = v => { if (!v) return; if (typeof v === "string") { const t = untag(v); if (t) out.push(t); return; } if (Array.isArray(v)) return v.forEach(add);
    if (v.itemListElement) return add(v.itemListElement); add(v.text || v.name || ""); };
  add(x); return out;
};
// split long steps at sentence ends so each one fits (max 600 characters)
const fitSteps = a => { const out = []; for (const s of a) { if (s.length <= 600) { out.push(s); continue; } let cur = ""; for (const p of s.split(/(?<=[.!?])\s+/)) { if (cur && (cur + " " + p).length > 600) { out.push(cur); cur = ""; } cur = (cur ? cur + " " : "") + p; } if (cur) out.push(cur.slice(0, 600)); } return out.slice(0, 20); };
const NAVSLUG = new Set(["opskrifter", "om", "kontakt", "privatlivspolitik", "cookiepolitik", "nyhedsbrev", "shop", "blog", "kategorier", "madplan", "madplaner", "search", "soeg", "wp-admin", "wp-login", "feed", "tilbud"]);
const dkAscii = s => s.toLowerCase().replace(/æ/g, "ae").replace(/ø/g, "oe").replace(/å/g, "aa").replace(/é/g, "e");
const NOTRECIPE = /madplan|nyhedsbrev|konkurrence|vind |giveaway/i;
const okName = s => /^[\p{L}\p{N} ._-]{1,20}$/u.test(s);
const okUser = s => /^[a-z0-9._-]{2,30}$/.test(s);
const norm = t => String(t || "").trim().toLowerCase().replace(/\s+/g, " ");
const DUMMY = "pbkdf2$" + 20000 + "$dummysaltdummysalt$AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA";

async function hashPw(pw, salt = rnd(16), iter = ITER) {
  const key = await crypto.subtle.importKey("raw", enc.encode(pw), "PBKDF2", false, ["deriveBits"]);
  const bits = await crypto.subtle.deriveBits({ name: "PBKDF2", hash: "SHA-256", salt: enc.encode(salt), iterations: iter }, key, 256);
  return `pbkdf2$${iter}$${salt}$${b64u(bits)}`;
}
async function checkPw(pw, stored) {
  if (!stored) return false;
  const [, iter, salt, h] = stored.split("$");
  const again = await hashPw(pw, salt, +iter);
  const a = again.split("$")[3];
  if (a.length !== h.length) return false;
  let d = 0; for (let i = 0; i < a.length; i++) d |= a.charCodeAt(i) ^ h.charCodeAt(i);
  return d === 0;
}
const perms = u => u.admin ? Object.assign({}, ALL_PERMS) : Object.assign({}, DEF_PERMS, JSON.parse(u.perms || "{}"));
const normPerms = p => Object.fromEntries(PERMS.map(k => [k, p && p[k] ? 1 : 0]));

function cookieOf(req) {
  const m = /(?:^|;\s*)__Host-mp_s=([A-Za-z0-9_-]+)/.exec(req.headers.get("Cookie") || "");
  return m ? m[1] : null;
}
const setCookie = (tok, days) =>
  `${COOKIE}=${tok}; Path=/; Max-Age=${days * 86400}; HttpOnly; Secure; SameSite=Lax`;

// Browser protection for every response: no embedding in other sites, no loading code or sending data elsewhere
const SEC = {
  "Content-Security-Policy": "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src https://fonts.gstatic.com; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'; object-src 'none'",
  "X-Frame-Options": "DENY",
  "X-Content-Type-Options": "nosniff",
  "Referrer-Policy": "same-origin",
  "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=()",
  "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
  "Cross-Origin-Opener-Policy": "same-origin",
};
function harden(res) {
  const h = new Headers(res.headers);
  for (const [k, v] of Object.entries(SEC)) h.set(k, v);
  return new Response(res.body, { status: res.status, statusText: res.statusText, headers: h });
}
const ipOf = req => req.headers.get("CF-Connecting-IP") || req.headers.get("X-Forwarded-For") || "local";
const ipShort = ip => ip.includes(":") ? ip.split(":").slice(0, 3).join(":") + ":…" : ip.split(".").slice(0, 3).join(".") + ".x";

// ---------- database ----------
let ready = false;
async function schema(db) {
  if (ready) return;
  await db.batch([
    db.prepare(`CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL, username TEXT UNIQUE NOT NULL, pw TEXT, admin INTEGER DEFAULT 0, perms TEXT, fam INTEGER DEFAULT 1, invite TEXT, invite_exp INTEGER, fails INTEGER DEFAULT 0, lock_until INTEGER DEFAULT 0, created INTEGER, last_seen INTEGER)`),
    db.prepare(`CREATE TABLE IF NOT EXISTS sessions(id TEXT PRIMARY KEY, uid INTEGER NOT NULL, exp INTEGER NOT NULL)`),
    db.prepare(`CREATE TABLE IF NOT EXISTS ratings(meal TEXT NOT NULL, name TEXT NOT NULL, score INTEGER NOT NULL, PRIMARY KEY(meal, name))`),
    db.prepare(`CREATE TABLE IF NOT EXISTS attend(week INTEGER NOT NULL, day INTEGER NOT NULL, name TEXT NOT NULL, at INTEGER, PRIMARY KEY(week, day, name))`),
    db.prepare(`CREATE TABLE IF NOT EXISTS plans(week INTEGER PRIMARY KEY, data TEXT NOT NULL, by TEXT, at INTEGER)`),
    db.prepare(`CREATE TABLE IF NOT EXISTS extras(id INTEGER PRIMARY KEY, text TEXT NOT NULL, by TEXT, at INTEGER)`),
    db.prepare(`CREATE TABLE IF NOT EXISTS hist(k TEXT PRIMARY KEY, label TEXT NOT NULL, n INTEGER DEFAULT 0, last INTEGER)`),
    db.prepare(`CREATE TABLE IF NOT EXISTS authfail(ip TEXT PRIMARY KEY, n INTEGER, first INTEGER, until INTEGER)`),
    db.prepare(`CREATE TABLE IF NOT EXISTS loginlog(id INTEGER PRIMARY KEY, at INTEGER, who TEXT, ok INTEGER, ip TEXT, ua TEXT, what TEXT)`),
    db.prepare(`CREATE TABLE IF NOT EXISTS recipes(id TEXT PRIMARY KEY, data TEXT, hidden INTEGER DEFAULT 0, custom INTEGER DEFAULT 0, by TEXT, at INTEGER)`),
    db.prepare(`CREATE TABLE IF NOT EXISTS watch(id INTEGER PRIMARY KEY, uid INTEGER NOT NULL, term TEXT NOT NULL, max REAL, at INTEGER)`),
    db.prepare(`CREATE TABLE IF NOT EXISTS wishes(id INTEGER PRIMARY KEY, uid INTEGER NOT NULL, name TEXT NOT NULL, mid TEXT NOT NULL, at INTEGER)`),
    db.prepare(`CREATE TABLE IF NOT EXISTS pushsubs(endpoint TEXT PRIMARY KEY, uid INTEGER NOT NULL, name TEXT, p256dh TEXT NOT NULL, auth TEXT NOT NULL, at INTEGER)`),
    db.prepare(`CREATE TABLE IF NOT EXISTS kv(k TEXT PRIMARY KEY, v TEXT)`),
    db.prepare(`CREATE TABLE IF NOT EXISTS dislikes(uid INTEGER NOT NULL, name TEXT NOT NULL, mid TEXT NOT NULL, at INTEGER, PRIMARY KEY(uid, mid))`),
    db.prepare(`CREATE TABLE IF NOT EXISTS ticks(week INTEGER NOT NULL, k TEXT NOT NULL, by TEXT, at INTEGER, PRIMARY KEY(week, k))`),
  ]);
  // extras.got = who ticked the item (gotat = when); a ticked item leaves the list after a day
  // Added later: users.away = "normally not eating with us"; attend.inn = 1 marks a day such a person does eat with us
  for (const q of [`ALTER TABLE users ADD COLUMN away INTEGER DEFAULT 0`, `ALTER TABLE attend ADD COLUMN inn INTEGER DEFAULT 0`, `ALTER TABLE users ADD COLUMN seen INTEGER DEFAULT 0`,
    `ALTER TABLE extras ADD COLUMN got TEXT`, `ALTER TABLE extras ADD COLUMN gotat INTEGER`]) {
    try { await db.prepare(q).run(); } catch (e) { /* column exists */ }
  }
  ready = true;
}

const extrasQ = db => db.prepare(`SELECT id, text, by, got FROM extras WHERE got IS NULL OR gotat > ? ORDER BY id`).bind(now() - 86400);

async function userFromReq(db, req) {
  const tok = cookieOf(req);
  if (!tok) return null;
  const sid = await sha(tok);
  const u = await db.prepare(`SELECT u.* FROM sessions s JOIN users u ON u.id = s.uid WHERE s.id = ? AND s.exp > ?`).bind(sid, now()).first();
  if (u && (!u.last_seen || now() - u.last_seen > 3600)) await db.prepare(`UPDATE users SET last_seen = ? WHERE id = ?`).bind(now(), u.id).run();
  return u || null;
}
async function startSession(db, uid) {
  const tok = rnd(32);
  const u = await db.prepare(`SELECT admin FROM users WHERE id = ?`).bind(uid).first();
  const days = u && u.admin ? ADMIN_DAYS : SESSION_DAYS; // the admin logs in again every month
  await db.batch([
    db.prepare(`DELETE FROM sessions WHERE exp < ?`).bind(now()),
    db.prepare(`INSERT INTO sessions(id, uid, exp) VALUES(?, ?, ?)`).bind(await sha(tok), uid, now() + days * 86400),
  ]);
  return setCookie(tok, days);
}
// Guessing protection per network address: max 20 failed attempts in 15 min, then 30 min pause
async function ipBlocked(db, req) {
  const r = await db.prepare(`SELECT until FROM authfail WHERE ip = ?`).bind(ipOf(req)).first();
  return r && r.until > now();
}
async function ipFail(db, req) {
  const ip = ipOf(req), t = now();
  const r = await db.prepare(`SELECT * FROM authfail WHERE ip = ?`).bind(ip).first();
  if (!r || t - r.first > 900) await db.prepare(`INSERT OR REPLACE INTO authfail(ip, n, first, until) VALUES(?, 1, ?, 0)`).bind(ip, t).run();
  else await db.prepare(`UPDATE authfail SET n = n + 1, until = ? WHERE ip = ?`).bind(r.n + 1 >= 20 ? t + 1800 : 0, ip).run();
  await db.prepare(`DELETE FROM authfail WHERE first < ? AND until < ?`).bind(t - 86400, t).run();
}
async function logAuth(db, req, who, ok, what) {
  await db.batch([
    db.prepare(`INSERT INTO loginlog(at, who, ok, ip, ua, what) VALUES(?, ?, ?, ?, ?, ?)`).bind(now(), clean(who, 30) || "?", ok ? 1 : 0, ipShort(ipOf(req)), clean(req.headers.get("User-Agent"), 120), what),
    db.prepare(`DELETE FROM loginlog WHERE id NOT IN (SELECT id FROM loginlog ORDER BY id DESC LIMIT 300)`),
  ]);
}

async function famNames(db) {
  const r = await db.prepare(`SELECT name FROM users WHERE fam = 1 ORDER BY admin DESC, id`).all();
  return r.results.map(x => x.name);
}

async function state(db, u) {
  const p = perms(u);
  const [fam, rt, at, pl, ex, hs, wa, rc, wi, tk, dl] = await Promise.all([
    famNames(db),
    db.prepare(`SELECT meal, name, score FROM ratings`).all(),
    db.prepare(`SELECT week, day, name, inn FROM attend WHERE at > ?`).bind(now() - 40 * 86400).all(),
    db.prepare(`SELECT week, data FROM plans WHERE at > ? ORDER BY at DESC LIMIT 4`).bind(now() - 60 * 86400).all(),
    extrasQ(db).all(),
    db.prepare(`SELECT label FROM hist WHERE n > 0 ORDER BY n DESC, last DESC LIMIT 14`).all(),
    db.prepare(`SELECT id, term, max FROM watch WHERE uid = ? ORDER BY id`).bind(u.id).all(),
    db.prepare(`SELECT id, data, hidden, custom FROM recipes ORDER BY at`).all(),
    db.prepare(`SELECT id, name, mid, at FROM wishes WHERE at > ? ORDER BY at`).bind(now() - WISH_DAYS * 86400).all(),
    db.prepare(`SELECT week, k, by FROM ticks WHERE at > ?`).bind(now() - 21 * 86400).all(),
    db.prepare(`SELECT name, mid FROM dislikes ORDER BY at`).all(),
  ]);
  const scores = {};
  for (const r of rt.results) {
    if (!p.others && !u.admin && r.name !== u.name) continue; // hide who gave what; averages come separately
    (scores[r.meal] = scores[r.meal] || {})[r.name] = r.score;
  }
  const avg = {};
  for (const r of rt.results) { const a = avg[r.meal] = avg[r.meal] || [0, 0]; a[0] += r.score; a[1]++; }
  const attend = {}, attin = {};
  for (const r of at.results) { const m = r.inn ? attin : attend, w = m[r.week] = m[r.week] || {}; (w[r.day] = w[r.day] || []).push(r.name); }
  const away = (await db.prepare(`SELECT name FROM users WHERE fam = 1 AND away = 1`).all()).results.map(x => x.name);
  const plans = {};
  for (const r of pl.results) { try { plans[r.week] = JSON.parse(r.data); } catch (e) {} }
  const ticks = {};
  for (const r of tk.results) (ticks[r.week] = ticks[r.week] || {})[r.k] = r.by;
  return { me: { name: u.name, admin: !!u.admin, p, seen: u.seen || 0 }, fam, away, wishes: wi.results, ticks, dislikes: dl.results, attin, scores, avg, attend, plans, extras: ex.results, quick: hs.results.map(x => x.label), watch: p.watch ? wa.results : [],
    recipes: rc.results.map(x => { let d = null; try { d = x.data ? JSON.parse(x.data) : null; } catch (e) {} return { id: x.id, d, hidden: !!x.hidden, gone: x.hidden === 2, custom: !!x.custom }; }) };
}

// ---------- API ----------
async function api(req, env, path, u) {
  const db = env.DB;
  const body = req.method === "POST" ? await req.json().then(b => b && typeof b === "object" && !Array.isArray(b) ? b : {}, () => ({})) : {};

  // public auth endpoints
  if (path === "/api/auth/status") {
    const n = await db.prepare(`SELECT COUNT(*) AS n FROM users`).first();
    return json({ setup: !n.n, user: u ? { name: u.name, admin: !!u.admin } : null });
  }
  if (path.startsWith("/api/auth/") && req.method === "POST" && path !== "/api/auth/logout" && await ipBlocked(db, req))
    return err("For mange forkerte forsøg herfra. Vent en halv time og prøv igen.", 429);
  if (path === "/api/auth/setup" && req.method === "POST") {
    const n = await db.prepare(`SELECT COUNT(*) AS n FROM users`).first();
    if (n.n) return err("Der er allerede en administrator.", 403);
    const name = clean(body.name, 20), username = clean(body.username, 30).toLowerCase(), pw = String(body.password || "");
    if (!okName(name)) return err("Skriv et navn på 1–20 tegn.");
    if (!okUser(username)) return err("Brugernavnet må kun have små bogstaver, tal, punktum og bindestreg (2–30 tegn).");
    if (pw.length < MIN_PW) return err(`Adgangskoden skal være mindst ${MIN_PW} tegn.`);
    const r = await db.prepare(`INSERT INTO users(name, username, pw, admin, perms, fam, created) VALUES(?, ?, ?, 1, ?, 1, ?)`)
      .bind(name, username, await hashPw(pw), JSON.stringify(ALL_PERMS), now()).run();
    await logAuth(db, req, name, true, "oprettede administrator");
    return json({ ok: true }, 200, { "Set-Cookie": await startSession(db, r.meta.last_row_id) });
  }
  if (path === "/api/auth/login" && req.method === "POST") {
    const username = clean(body.username, 30).toLowerCase(), pw = String(body.password || "");
    const usr = await db.prepare(`SELECT * FROM users WHERE username = ?`).bind(username).first();
    if (usr && usr.lock_until > now()) { await logAuth(db, req, username, false, "låst"); return err("For mange forsøg. Vent et par minutter og prøv igen.", 429); }
    const good = await checkPw(pw, usr && usr.pw ? usr.pw : DUMMY); // same work for unknown users
    if (!usr || !usr.pw || !good) {
      if (usr) {
        const f = (usr.fails || 0) + 1;
        await db.prepare(`UPDATE users SET fails = ?, lock_until = ? WHERE id = ?`).bind(f >= 5 ? 0 : f, f >= 5 ? now() + 300 : 0, usr.id).run();
      }
      await ipFail(db, req);
      await logAuth(db, req, username, false, "forkert adgangskode");
      return err("Forkert brugernavn eller adgangskode.", 401);
    }
    await db.prepare(`UPDATE users SET fails = 0, lock_until = 0 WHERE id = ?`).bind(usr.id).run();
    await logAuth(db, req, usr.name, true, "logget ind");
    return json({ ok: true }, 200, { "Set-Cookie": await startSession(db, usr.id) });
  }
  if (path === "/api/auth/invite") {
    const t = String(req.method === "POST" ? body.t : new URL(req.url).searchParams.get("t") || "");
    if (!/^[A-Za-z0-9_-]{20,80}$/.test(t)) { if (req.method === "POST") await ipFail(db, req); return err("Linket er ikke gyldigt.", 404); }
    const usr = await db.prepare(`SELECT * FROM users WHERE invite = ? AND invite_exp > ?`).bind(await sha(t), now()).first();
    if (!usr) { await ipFail(db, req); return err("Linket er udløbet eller allerede brugt. Bed om et nyt.", 404); }
    if (req.method !== "POST") return json({ name: usr.name, username: usr.username });
    const pw = String(body.password || "");
    if (pw.length < MIN_PW) return err(`Adgangskoden skal være mindst ${MIN_PW} tegn.`);
    await logAuth(db, req, usr.name, true, "valgte adgangskode via link");
    await db.prepare(`UPDATE users SET pw = ?, invite = NULL, invite_exp = NULL, fails = 0, lock_until = 0 WHERE id = ?`).bind(await hashPw(pw), usr.id).run();
    await db.prepare(`DELETE FROM sessions WHERE uid = ?`).bind(usr.id).run();
    return json({ ok: true }, 200, { "Set-Cookie": await startSession(db, usr.id) });
  }
  if (path === "/api/auth/logout") {
    const tok = cookieOf(req);
    if (tok) await db.prepare(`DELETE FROM sessions WHERE id = ?`).bind(await sha(tok)).run();
    return json({ ok: true }, 200, { "Set-Cookie": setCookie("x", 0) });
  }

  if (path === "/api/pushnext") {
    // Called by the Saturday plan task after it publishes: sends "Næste uges madplan er klar" once per new week
    const r = await pushNextIfNew(env, new URL(req.url));
    return json(r);
  }
  if (path === "/api/wishes") {
    // The family's dish wishes for next week, without names (most wished first). The Saturday plan task reads this.
    const r = await db.prepare(`SELECT mid, COUNT(*) AS n, MIN(at) AS first FROM wishes WHERE at > ? GROUP BY mid ORDER BY n DESC, first`).bind(now() - WISH_DAYS * 86400).all();
    return json({ wishes: r.results.map(x => ({ id: x.mid, n: x.n })) });
  }
  if (path === "/api/watchterms") {
    // What the family's price hunter watches, without names. The Sunday task reads this.
    const r = await db.prepare(`SELECT term FROM watch`).all();
    return json({ terms: [...new Set(r.results.map(x => norm(x.term)))].sort() });
  }
  if (path === "/api/recipesinfo") {
    // For the Sunday plan task: which dinners the family hid, and their own dinners
    const [r, dk] = await Promise.all([db.prepare(`SELECT id, data, hidden, custom FROM recipes`).all(), db.prepare(`SELECT mid, COUNT(*) AS n FROM dislikes GROUP BY mid ORDER BY n DESC`).all()]);
    return json({ disliked: dk.results.map(x => ({ id: x.mid, n: x.n })), hidden: r.results.filter(x => x.hidden).map(x => x.id), own: r.results.filter(x => x.custom && !x.hidden).map(x => { try { return Object.assign({ id: x.id }, JSON.parse(x.data)); } catch (e) { return null; } }).filter(Boolean) });
  }

  if (path === "/api/ratingsavg") {
    // Average stars per dinner, without names, for the Sunday plan task
    const r = await db.prepare(`SELECT meal, ROUND(AVG(score), 2) AS avg, COUNT(*) AS n FROM ratings GROUP BY meal`).all();
    return json({ ratings: Object.fromEntries(r.results.map(x => [x.meal, { avg: x.avg, n: x.n }])) });
  }

  if (!u) return err("Log ind først.", 401);
  const p = perms(u);
  if (path === "/api/state") return json(await state(db, u));

  if (req.method !== "POST" && path !== "/api/admin/users" && path !== "/api/admin/log" && path !== "/api/ticks" && path !== "/api/nextplan" && path !== "/api/push") return err("Ukendt adresse.", 404);

  if (path === "/api/rate") {
    if (!p.rate) return err("Du må ikke give stjerner.", 403);
    const id = clean(body.id, 40), n = +body.n;
    if (!/^[a-z0-9_-]{1,40}$/.test(id)) return err("Ukendt ret.");
    if (n >= 1 && n <= 5) await db.prepare(`INSERT INTO ratings(meal, name, score) VALUES(?, ?, ?) ON CONFLICT(meal, name) DO UPDATE SET score = excluded.score`).bind(id, u.name, Math.round(n)).run();
    else await db.prepare(`DELETE FROM ratings WHERE meal = ? AND name = ?`).bind(id, u.name).run();
    return json(await state(db, u));
  }
  if (path === "/api/attend") {
    const name = clean(body.name, 20), week = +body.week, day = +body.day;
    if (!(week >= 1 && week <= 53 && day >= 0 && day <= 6)) return err("Ukendt dag.");
    if (!(u.admin || (p.attend && name === u.name))) return err("Du må ikke ændre det for andre.", 403);
    const who = await db.prepare(`SELECT away FROM users WHERE name = ?`).bind(name).first();
    if (!who) return err("Ukendt person.");
    // Someone who normally doesn't eat with us is stored the other way round: a row = eats with us that day
    const row = who.away ? !body.out : !!body.out;
    if (row) await db.prepare(`INSERT OR REPLACE INTO attend(week, day, name, at, inn) VALUES(?, ?, ?, ?, ?)`).bind(week, day, name, now(), who.away ? 1 : 0).run();
    else await db.prepare(`DELETE FROM attend WHERE week = ? AND day = ? AND name = ?`).bind(week, day, name).run();
    await db.prepare(`DELETE FROM attend WHERE at < ?`).bind(now() - 40 * 86400).run();
    return json(await state(db, u));
  }
  if (path === "/api/plan") {
    if (!p.edit) return err("Du må ikke ændre planen.", 403);
    const week = +body.week, ok7 = a => Array.isArray(a) && a.length === 7;
    if (!(week >= 1 && week <= 53) || !ok7(body.meal) || !ok7(body.home) || !ok7(body.ppl)) return err("Planen ser forkert ud.");
    const data = { week, meal: body.meal.map(x => clean(x, 40)), home: body.home.map(x => x ? 1 : 0), ppl: body.ppl.map(x => Math.max(1, Math.min(12, Math.round(+x) || 1))) };
    if (data.meal.some(x => !x)) return err("Planen ser forkert ud.");
    await db.batch([
      db.prepare(`DELETE FROM plans WHERE at < ?`).bind(now() - 60 * 86400),
      db.prepare(`INSERT OR REPLACE INTO plans(week, data, by, at) VALUES(?, ?, ?, ?)`).bind(week, JSON.stringify(data), u.name, now()),
    ]);
    return json({ ok: true, plan: data });
  }
  if (path === "/api/extra") {
    if (body.add != null) {
      if (!p.add) return err("Du må ikke tilføje varer.", 403);
      const t = clean(body.add, 60);
      if (!t) return err("Skriv en vare.");
      // adding something already ticked off puts it back on the list as a new item
      const old = (await db.prepare(`SELECT id, text, gotat FROM extras WHERE got IS NOT NULL`).all()).results.filter(x => x.gotat <= now() - 86400 || norm(x.text) === norm(t));
      if (old.length) await db.batch(old.map(x => db.prepare(`DELETE FROM extras WHERE id = ?`).bind(x.id)));
      const c = await db.prepare(`SELECT COUNT(*) AS n FROM extras`).first();
      if (c.n >= 60) return err("Listen er fuld. Slet nogle varer først.");
      await db.batch([
        db.prepare(`INSERT INTO extras(text, by, at) VALUES(?, ?, ?)`).bind(t, u.name, now()),
        db.prepare(`INSERT INTO hist(k, label, n, last) VALUES(?, ?, 1, ?) ON CONFLICT(k) DO UPDATE SET n = n + 1, last = excluded.last, label = excluded.label`).bind(norm(t), t, now()),
        db.prepare(`DELETE FROM hist WHERE k NOT IN (SELECT k FROM hist ORDER BY n DESC, last DESC LIMIT 200)`),
      ]);
    } else if (body.del != null) {
      if (!(p.add || p.shop)) return err("Du må ikke slette varer.", 403);
      await db.prepare(`DELETE FROM extras WHERE id = ?`).bind(+body.del).run();
    } else if (body.tick != null) {
      if (!p.shop) return err("Du må ikke bruge indkøbslisten.", 403);
      await db.prepare(`UPDATE extras SET got = ?, gotat = ? WHERE id = ?`).bind(body.on ? u.name : null, body.on ? now() : null, +body.tick).run();
    } else if (body.forget != null) {
      if (!p.add) return err("Du må ikke ændre listen.", 403);
      await db.prepare(`DELETE FROM hist WHERE k = ?`).bind(norm(clean(body.forget, 60))).run();
    } else if (body.clear) {
      if (!(p.add || p.shop)) return err("Du må ikke slette varer.", 403);
      await db.prepare(`DELETE FROM extras`).run();
    }
    return json(await state(db, u));
  }

  if (path === "/api/watch") {
    if (!p.watch) return err("Du må ikke bruge prisjægeren.", 403);
    if (body.add != null) {
      const t = clean(body.add, 40).replace(/\s+/g, " ");
      if (t.length < 2) return err("Skriv en vare, fx Pepsi Max.");
      const c = await db.prepare(`SELECT COUNT(*) AS n FROM watch WHERE uid = ?`).bind(u.id).first();
      if (c.n >= 30) return err("Du holder allerede øje med 30 varer. Slet nogle først.");
      const mine = await db.prepare(`SELECT id, term FROM watch WHERE uid = ?`).bind(u.id).all();
      const dup = mine.results.find(x => norm(x.term) === norm(t));
      const mx = body.max === "" || body.max == null ? null : Math.max(0, Math.min(10000, Math.round(+String(body.max).replace(",", ".") * 100) / 100));
      if (dup) await db.prepare(`UPDATE watch SET max = ? WHERE id = ?`).bind(Number.isFinite(mx) ? mx : null, dup.id).run();
      else await db.prepare(`INSERT INTO watch(uid, term, max, at) VALUES(?, ?, ?, ?)`).bind(u.id, t, Number.isFinite(mx) ? mx : null, now()).run();
    } else if (body.del != null) {
      await db.prepare(`DELETE FROM watch WHERE id = ? AND uid = ?`).bind(+body.del, u.id).run();
    }
    return json(await state(db, u));
  }

  if (path === "/api/dislike") {
    // "Kan ikke lide": a person marks a dish they don't like (kept until they remove it)
    if (!p.rate) return err("Du må ikke bedømme retter.", 403);
    const mid = clean(body.mid, 40);
    if (!/^[a-z0-9_-]+$/i.test(mid)) return err("Ukendt ret.");
    if (body.on) await db.prepare(`INSERT OR REPLACE INTO dislikes(uid, name, mid, at) VALUES(?, ?, ?, ?)`).bind(u.id, u.name, mid, now()).run();
    else await db.prepare(`DELETE FROM dislikes WHERE uid = ? AND mid = ?`).bind(u.id, mid).run();
    return json(await state(db, u));
  }

  if (path === "/api/push") {
    // phone notifications: get the public key, or save / remove this phone's subscription
    if (body.key || req.method === "GET") return json({ key: (await vapid(db)).pub, on: !!(await db.prepare(`SELECT 1 FROM pushsubs WHERE uid = ?`).bind(u.id).first()) });
    const sub = body.sub || {};
    const ep = String(sub.endpoint || "").slice(0, 600);
    if (!/^https:\/\//.test(ep) && !(env.PUSH_TEST && ep.startsWith("http://localhost"))) return err("Ugyldigt abonnement.");
    if (body.on) {
      const k = sub.keys || {};
      if (!/^[A-Za-z0-9_-]{40,140}$/.test(k.p256dh || "") || !/^[A-Za-z0-9_-]{10,40}$/.test(k.auth || "")) return err("Ugyldigt abonnement.");
      await db.prepare(`INSERT OR REPLACE INTO pushsubs(endpoint, uid, name, p256dh, auth, at) VALUES(?, ?, ?, ?, ?, ?)`).bind(ep, u.id, u.name, k.p256dh, k.auth, now()).run();
    } else await db.prepare(`DELETE FROM pushsubs WHERE endpoint = ? AND uid = ?`).bind(ep, u.id).run();
    return json({ ok: true });
  }

  if (path === "/api/seen") {
    // the "new meal plan" pop-up was seen for this week
    const wk = Math.round(+body.week);
    if (!(wk >= 1 && wk <= 53)) return err("Ugen ser forkert ud.");
    await db.prepare(`UPDATE users SET seen = ? WHERE id = ?`).bind(wk, u.id).run();
    return json({ ok: true, seen: wk });
  }

  if (path === "/api/nextplan") {
    // next week's dinners for the pop-up: read from naeste.html, with the family's changes for that week
    const nx = await nextWeek(env, new URL(req.url));
    if (!nx) return json({ next: null });
    let html = "";
    try { const r = await env.ASSETS.fetch(new Request(new URL(req.url).origin + "/naeste")); if (r.ok) html = await r.text(); } catch (e) {}
    const pick = re => { const m = html.match(re); if (!m) return null; try { return JSON.parse(m[1]); } catch (e) { return null; } };
    const days = pick(/const DAYS=(\[[^;]*?\]);/) || [];
    const def = html.match(/const DEF=\{[^\n]*/)?.[0] || "";
    const arr = k => { const m = def.match(new RegExp("\\b" + k + ":(\\[[^\\]]*\\])")); try { return m ? JSON.parse(m[1]) : null; } catch (e) { return null; } };
    let meal = arr("meal") || [], home = arr("home") || [];
    const pl = await db.prepare(`SELECT data FROM plans WHERE week = ? AND at > ?`).bind(nx.week, now() - 60 * 86400).first();
    if (pl) { try { const d = JSON.parse(pl.data); if (Array.isArray(d.meal) && d.meal.length === 7) { meal = d.meal; home = d.home || home; } } catch (e) {} }
    const rc = (await db.prepare(`SELECT id, data FROM recipes`).all()).results;
    const nameOf = id => {
      const own = rc.find(x => x.id === id); if (own) { try { const d = JSON.parse(own.data); if (d.n) return String(d.n); } catch (e) {} }
      const m = html.match(new RegExp(`\\{id:"${id.replace(/[^a-z0-9_-]/gi, "")}"[^\\n]*?\\bn:"((?:[^"\\\\]|\\\\.)*)"`));
      return m ? m[1].replace(/\\"/g, '"') : id;
    };
    return json({ next: nx, days: days.slice(0, 7).map((d, i) => ({ day: d[0], date: d[1], holiday: d[2] || "", home: home[i] ? 1 : 0, id: meal[i] || "", n: meal[i] ? nameOf(meal[i]) : "" })) });
  }

  if (path === "/api/wish") {
    // "Ønsk til næste uge": up to 3 open wishes per person; a wish lasts WISH_DAYS days
    if (!p.rate) return err("Du må ikke ønske retter.", 403);
    if (body.add != null) {
      const mid = clean(body.add, 40);
      if (!/^[a-z0-9_-]+$/i.test(mid)) return err("Ukendt ret.");
      const mine = (await db.prepare(`SELECT id, mid FROM wishes WHERE uid = ? AND at > ?`).bind(u.id, now() - WISH_DAYS * 86400).all()).results;
      if (!mine.some(x => x.mid === mid)) {
        if (mine.length >= 3) return err("Du har allerede ønsket 3 retter. Fjern en først.");
        await db.prepare(`INSERT INTO wishes(uid, name, mid, at) VALUES(?, ?, ?, ?)`).bind(u.id, u.name, mid, now()).run();
      }
    } else if (body.del != null) {
      const mid = clean(body.del, 40);
      await db.prepare(`DELETE FROM wishes WHERE mid = ? AND (uid = ? OR ? = 1)`).bind(mid, u.id, u.admin && body.all ? 1 : 0).run();
    }
    await db.prepare(`DELETE FROM wishes WHERE at < ?`).bind(now() - WISH_DAYS * 86400).run();
    return json(await state(db, u));
  }

  if (path === "/api/ticks") {
    // the shared shopping list: who ticked what this week (phones poll this while the list is open)
    if (!p.shop) return err("Du må ikke bruge indkøbslisten.", 403);
    const wk = Math.round(+(body.week ?? new URL(req.url).searchParams.get("week")));
    if (!(wk >= 1 && wk <= 53)) return err("Ugen ser forkert ud.");
    if (req.method === "POST") {
      if (body.clear) await db.batch([db.prepare(`DELETE FROM ticks WHERE week = ?`).bind(wk), db.prepare(`UPDATE extras SET got = NULL, gotat = NULL WHERE gotat > ?`).bind(now() - 86400)]);
      else if (Array.isArray(body.keys)) {
        const keys = body.keys.slice(0, 200).map(k => clean(k, 40)).filter(Boolean);
        if (keys.length) await db.batch(keys.map(k => body.on
          ? db.prepare(`INSERT INTO ticks(week, k, by, at) VALUES(?, ?, ?, ?) ON CONFLICT(week, k) DO UPDATE SET by = excluded.by, at = excluded.at`).bind(wk, k, u.name, now())
          : db.prepare(`DELETE FROM ticks WHERE week = ? AND k = ?`).bind(wk, k)));
      }
      await db.prepare(`DELETE FROM ticks WHERE at < ?`).bind(now() - 21 * 86400).run();
    }
    const [t, ex] = await Promise.all([
      db.prepare(`SELECT k, by FROM ticks WHERE week = ?`).bind(wk).all(),
      extrasQ(db).all(),
    ]);
    return json({ week: wk, ticks: Object.fromEntries(t.results.map(x => [x.k, x.by])), extras: ex.results });
  }

  if (path === "/api/watchsearch") {
    // "Søg nu": look up the user's watched items in the current ads (eTilbudsavis/Tjek) for Aalborg
    if (!p.watch) return err("Du må ikke bruge prisjægeren.", 403);
    const mine = (await db.prepare(`SELECT term FROM watch WHERE uid = ? ORDER BY id`).bind(u.id).all()).results.map(x => x.term).slice(0, 30);
    if (!mine.length) return json({ made: cphDate(new Date()), live: true, checked: [], items: {} });
    const api = env.HUNT_API || "https://squid-api.tjek.com/v2/offers/search";
    const today = cphDate(new Date());
    const items = {};
    let ok = 0;
    const one = async term => {
      const pt = huntTerm(term), words = pt.words;
      if (!words.length) { items[term.toLowerCase()] = []; ok++; return; }
      // search the full term, and also the brand alone: ads that list several products
      // ("Faxe Kondi/Pepsi/Coca-Cola") don't name the variant, so the full search misses them
      const qs = [words.join(" ")];
      if (words.length > 1) qs.push(words[0]);
      const lists = await Promise.all(qs.map(async w => {
        try {
          const r = await fetch(`${api}?query=${encodeURIComponent(w)}&r_lat=57.048&r_lng=9.9187&r_radius=15000&limit=80`, { headers: { Accept: "application/json" }, cf: { cacheTtl: 600 } });
          if (!r.ok) return null;
          const j = await r.json();
          return Array.isArray(j) ? j : null;
        } catch (e) { return null; }
      }));
      if (lists.every(x => !x)) return;
      const list = lists.flatMap(x => x || []);
      ok++;
      const out = [], seen = new Set();
      for (const o of list) {
        const s = HUNT_DEALERS[norm(o?.dealer?.name || o?.branding?.name || "")];
        if (!s) continue;
        const name = String(o.heading || "").slice(0, 120);
        const hay = norm(name);
        // every word must be in the ad's name or text. One exception: an ad that lists several products
        // ("Faxe Kondi/Pepsi/Coca-Cola") often leaves out the variant, so a missing variant word
        // (max, zero, light …) is allowed there, and the offer is marked "maybe"
        const txt = hay + " " + norm(o.description || "");
        const missing = words.filter(w => !txt.includes(w));
        let maybe = false;
        if (missing.length) {
          if (!(/\/|,\s*[a-zæøå]|\beller\b/.test(hay) && hay.split(/[^a-zæøå0-9]+/).includes(words[0]) && missing.every(w => VARIANT.has(w)))) continue;
          maybe = true;
        }
        if (!huntSizeOk(pt, o.quantity)) continue;
        const price = +o?.pricing?.price;
        if (!(price > 0)) continue;
        const to = o.run_till ? cphDate(new Date(o.run_till.replace(/\+0000$/, "Z"))) : "";
        if (to && to < today) continue;
        const from = o.run_from ? cphDate(new Date(o.run_from.replace(/\+0000$/, "Z"))) : "";
        const k = s + "|" + hay + "|" + price;
        if (seen.has(k)) continue;
        seen.add(k);
        const qn = o.quantity || {}, un = qn.unit?.symbol || "", sz = qn.size || {}, pc = qn.pieces || {}, qu = UNIT[un.toLowerCase()];
        const rng = (a, b) => a == null ? "" : (b != null && b !== a ? `${fmtN(a)}–${fmtN(b)}` : fmtN(a));
        let d = sz.from != null && un ? `${rng(sz.from, sz.to)} ${un}` : "";
        if (pc.from > 1) d = `${rng(pc.from, pc.to)} × ${d || "stk"}`.trim();
        const offer = { s, n: name, p: price, to };
        if (d && !hay.replace(/\s/g, "").includes(norm(d).replace(/\s/g, ""))) offer.d = d;
        if (from) offer.from = from;
        if (+o?.pricing?.pre_price > price) offer.was = +o.pricing.pre_price;
        const lims = [];
        // coupon price (e.g. Lidl Plus): the ad text holds two unit prices ("Pr. l 8,71 Pr. l 7,45"); the lower one is the coupon price
        const desc = String(o.description || "");
        if (/kupon/i.test(desc)) {
          const ups = [...desc.matchAll(/pr\.\s*(l|kg)\s*(\d+(?:,\d+)?)/gi)].map(m => [m[1].toLowerCase(), +m[2].replace(",", ".")]);
          const amt = qu && sz.from != null ? (pc.from || 1) * sz.from * qu[1] / 1000 : 0; // litres or kg
          if (ups.length >= 2 && amt > 0 && ups.every(x => (x[0] === "l") === (qu[0] === "ml"))) {
            let cp = Math.min(...ups.map(x => x[1])) * amt;
            cp = Math.abs(cp - Math.round(cp)) < 0.15 ? Math.round(cp) : Math.round(cp * 100) / 100;
            if (cp < price * 0.98) { offer.p = cp; offer.was = undefined; lims.push(`${s === "lidl" ? "Med Lidl Plus-kupon" : "Kuponpris"} (ellers ${fmtN(price)} kr)`); }
          }
        }
        if (pc.max) lims.push(`Maks. ${pc.max} pr. kunde`);
        if (maybe) lims.push("Annoncen nævner flere varer – tjek at din variant er med");
        if (lims.length) offer.lim = lims.join(" · ");
        if (offer.was === undefined) delete offer.was;
        out.push(offer);
      }
      items[term.toLowerCase()] = out.sort((a, b) => a.p - b.p).slice(0, 12);
    };
    for (let i = 0; i < mine.length; i += 6) await Promise.all(mine.slice(i, i + 6).map(one));
    if (!ok) return err("Kunne ikke hente tilbudsaviserne lige nu. Prøv igen om lidt.", 502);
    return json({ made: today, live: true, checked: [...new Set(Object.values(HUNT_DEALERS))], items });
  }

  if (path === "/api/recipefind") {
    // search Valdemarsro, Mummum and Madens Verden for dishes (REMA 1000 and Arla have no search we can use)
    const q = clean(body.q, 60).replace(/[^\p{L}\p{N} -]/gu, " ").replace(/\s+/g, " ").trim();
    if (q.length < 2) return err("Skriv mindst 2 bogstaver.");
    const words = q.toLowerCase().split(" ").filter(w => w.length > 1 && !["og", "med", "i", "eller", "på"].includes(w));
    const wp = async (host, name) => {
      const j = JSON.parse(await pageGet(env, `https://${host}/wp-json/wp/v2/search?search=${encodeURIComponent(q)}&per_page=10&subtype=post`, "application/json"));
      return (Array.isArray(j) ? j : []).map(x => ({ n: untag(x.title), url: String(x.url || ""), src: name }));
    };
    const html = async (host, name) => {
      const h = await pageGet(env, `https://${host}/?s=${encodeURIComponent(q)}`), out = [], seen = new Set();
      const re = new RegExp(`<a\\s[^>]*href=["'](https://(?:www\\.)?${host.replace(/^www\./, "").replace(/\./g, "\\.")}/([a-z0-9-]+)/?)["'][^>]*>([\\s\\S]*?)</a>`, "gi");
      for (const m of h.matchAll(re)) {
        const url = m[1], slug = m[2], n = untag(m[3]);
        if (!n || /^https?:/.test(n) || NAVSLUG.has(slug) || seen.has(slug) || n.length < 4) continue;
        const hay = dkAscii(slug + " " + n);
        if (words.length && !words.some(w => hay.includes(dkAscii(w)))) continue;
        seen.add(slug); out.push({ n, url: url.endsWith("/") ? url : url + "/", src: name });
      }
      return out;
    };
    const sites = [["www.valdemarsro.dk", "Valdemarsro", [html]], ["mummum.dk", "Mummum", [wp, html]], ["madensverden.dk", "Madens Verden", [wp, html]]];
    const failed = [];
    const lists = await Promise.all(sites.map(async ([host, name, ways]) => {
      for (const w of ways) { try { return (await w(host, name)).filter(r => rsite(r.url) && r.n && !NOTRECIPE.test(r.n)).slice(0, 8); } catch (e) {} }
      failed.push(name); return [];
    }));
    return json({ q, results: lists.flat(), failed });
  }

  if (path === "/api/recipeimport") {
    // read a recipe page on an approved site and return its name, times, servings, ingredient lines and steps
    if (!p.recipes) return err("Du må ikke rette retter.", 403);
    const url = String(body.url || "").trim().replace(/#.*$/, "");
    const src = rsite(url);
    if (!src || url.length > 300) return err("Linket skal være til en opskrift hos Valdemarsro, Mummum, Madens Verden, REMA 1000 eller Arla.");
    let h;
    try { h = await pageGet(env, url); } catch (e) { return err(`Kunne ikke hente siden hos ${src} lige nu. Prøv igen om lidt.`, 502); }
    const r = findRecipe(h);
    if (!r || !r.recipeIngredient) return err(`Fandt ingen opskrift på siden. Er det linket til selve opskriften hos ${src}?`, 422);
    const ing = (Array.isArray(r.recipeIngredient) ? r.recipeIngredient : [r.recipeIngredient]).map(untag).filter(Boolean).slice(0, 40).map(x => x.slice(0, 160));
    const y = Array.isArray(r.recipeYield) ? r.recipeYield.join(" ") : String(r.recipeYield || "");
    const serv = +((/(\d+)/.exec(y) || [])[1] || 0);
    const prep = isoMin(r.prepTime), cook = isoMin(r.cookTime), total = isoMin(r.totalTime) || prep + cook;
    const og = (/<meta[^>]*property=["']og:title["'][^>]*content=["']([^"']+)["']/i.exec(h) || [])[1];
    return json({ url, src, n: clean(untag(r.name) || unent(og || "").split(/ [-|–] /)[0], 60), en: clean(untag(r.description), 240), t: prep || total || 0, total,
      serv: serv > 0 && serv <= 20 ? serv : 0, ing, s: fitSteps(recipeSteps(r.recipeInstructions)) });
  }

  if (path === "/api/recipe") {
    if (!p.recipes) return err("Du må ikke rette retter.", 403);
    const okId = x => /^[a-z0-9_-]{1,40}$/.test(x);
    let id = String(body.id || "");
    if (id && !okId(id)) return err("Ukendt ret.");
    const cur = id ? await db.prepare(`SELECT * FROM recipes WHERE id = ?`).bind(id).first() : null;
    if (body.del) { // own dish: delete; built-in dish: drop the changes (back to the original)
      if (cur) await db.prepare(`DELETE FROM recipes WHERE id = ?`).bind(id).run();
      return json(await state(db, u));
    }
    if (body.deleted != null && !body.data) { // delete or restore a dish for the whole family
      if (!id) return err("Ukendt ret.");
      if (cur && cur.custom) { // the family's own dish: gone for good
        if (body.deleted) await db.prepare(`DELETE FROM recipes WHERE id = ?`).bind(id).run();
        return json(await state(db, u));
      }
      const h = body.deleted ? 2 : 0; // built-in dish: hidden = 2 marks it deleted (it can be restored)
      if (cur) await db.prepare(`UPDATE recipes SET hidden = ?, by = ?, at = ? WHERE id = ?`).bind(h, u.name, now(), id).run();
      else await db.prepare(`INSERT INTO recipes(id, data, hidden, custom, by, at) VALUES(?, NULL, ?, 0, ?, ?)`).bind(id, h, u.name, now()).run();
      return json(await state(db, u));
    }
    if (body.hidden != null && !body.data) {
      if (!id) return err("Ukendt ret.");
      if (cur) await db.prepare(`UPDATE recipes SET hidden = ?, by = ?, at = ? WHERE id = ?`).bind(body.hidden ? 1 : 0, u.name, now(), id).run();
      else await db.prepare(`INSERT INTO recipes(id, data, hidden, custom, by, at) VALUES(?, NULL, ?, 0, ?, ?)`).bind(id, body.hidden ? 1 : 0, u.name, now()).run();
      return json(await state(db, u));
    }
    const d = body.data || {};
    const n = clean(d.n, 60), en = clean(d.en, 300), t = Math.round(+d.t);
    if (!n) return err("Retten skal have et navn.");
    if (!(t >= 1 && t <= 240)) return err("Skriv en tid mellem 1 og 240 minutter.");
    if (!Array.isArray(d.i) || !d.i.length || d.i.length > 30) return err("Retten skal have 1–30 ingredienser.");
    const ing = [];
    for (const r of d.i) {
      const k = String(r && r[0] || ""), q = +(r && r[1]);
      if (!/^[A-Za-z0-9_]{1,24}$/.test(k) || !(q > 0 && q <= 5000)) return err("En ingrediens mangler en mængde.");
      ing.push([k, Math.round(q * 1000) / 1000, r[2] ? 1 : 0]);
    }
    const steps = (Array.isArray(d.s) ? d.s : []).map(x => clean(x, 600)).filter(Boolean).slice(0, 20);
    const url = /^https:\/\/[^\s<>"]{3,290}$/.test(String(d.url || "")) ? String(d.url) : "";
    const data = { n, en, t, i: ing, s: steps };
    if (url) { data.url = url; data.src = clean(d.src, 40) || new URL(url).hostname.replace(/^www\./, ""); }
    else if (d.src) data.ins = clean(d.src, 60);
    if (!id) {
      const c = await db.prepare(`SELECT COUNT(*) AS n FROM recipes WHERE custom = 1`).first();
      if (c.n >= 200) return err("Der er allerede 200 egne retter.");
      id = "eg" + rnd(6).toLowerCase().replace(/[^a-z0-9]/g, "x");
      await db.prepare(`INSERT INTO recipes(id, data, hidden, custom, by, at) VALUES(?, ?, 0, 1, ?, ?)`).bind(id, JSON.stringify(data), u.name, now()).run();
    } else if (cur) {
      await db.prepare(`UPDATE recipes SET data = ?, hidden = ?, by = ?, at = ? WHERE id = ?`).bind(JSON.stringify(data), body.hidden ? 1 : 0, u.name, now(), id).run();
    } else {
      await db.prepare(`INSERT INTO recipes(id, data, hidden, custom, by, at) VALUES(?, ?, ?, 0, ?, ?)`).bind(id, JSON.stringify(data), body.hidden ? 1 : 0, u.name, now()).run();
    }
    return json(Object.assign(await state(db, u), { saved: id }));
  }
  // ---------- admin ----------
  if (!path.startsWith("/api/admin/")) return err("Ukendt adresse.", 404);
  if (!u.admin) return err("Kun for administratoren.", 403);
  const host = new URL(req.url).origin;
  const listUsers = async () => {
    const r = await db.prepare(`SELECT id, name, username, admin, perms, fam, away, pw IS NOT NULL AS active, invite_exp, last_seen FROM users ORDER BY admin DESC, id`).all();
    return r.results.map(x => ({ id: x.id, name: x.name, username: x.username, admin: !!x.admin, fam: !!x.fam, away: !!x.away, active: !!x.active, invited: !!x.invite_exp && x.invite_exp > now(), last_seen: x.last_seen, p: perms(x) }));
  };
  const invite = async id => {
    const t = rnd(24);
    await db.prepare(`UPDATE users SET invite = ?, invite_exp = ? WHERE id = ?`).bind(await sha(t), now() + INVITE_DAYS * 86400, id).run();
    return `${host}/login#invite=${t}`;
  };
  if (path === "/api/admin/users") {
    const name = clean(body.name, 20), username = clean(body.username, 30).toLowerCase();
    if (body.create) {
      if (!okName(name)) return err("Skriv et navn på 1–20 tegn (bogstaver, tal, mellemrum).");
      if (!okUser(username)) return err("Brugernavnet må kun have små bogstaver, tal, punktum og bindestreg (2–30 tegn).");
      const dup = await db.prepare(`SELECT name, username FROM users WHERE name = ? OR username = ?`).bind(name, username).first();
      if (dup) return err(dup.name === name ? "Navnet er allerede brugt." : "Brugernavnet er allerede brugt.");
      const r = await db.prepare(`INSERT INTO users(name, username, admin, perms, fam, away, created) VALUES(?, ?, 0, ?, ?, ?, ?)`)
        .bind(name, username, JSON.stringify(normPerms(body.p || DEF_PERMS)), body.fam === false && !body.away ? 0 : 1, body.away ? 1 : 0, now()).run();
      const link = await invite(r.meta.last_row_id);
      return json({ users: await listUsers(), link, id: r.meta.last_row_id });
    }
    return json({ users: await listUsers() });
  }
  if (path === "/api/admin/user") {
    const id = +body.id;
    const t = await db.prepare(`SELECT * FROM users WHERE id = ?`).bind(id).first();
    if (!t) return err("Ukendt bruger.", 404);
    if (body.del) {
      if (t.admin) return err("Administratoren kan ikke slettes.");
      // also what is stored by user id: otherwise the phone keeps getting messages, and a new user could take over the id
      await db.batch([...["sessions", "pushsubs", "watch", "wishes", "dislikes"].map(t => db.prepare(`DELETE FROM ${t} WHERE uid = ?`).bind(id)), db.prepare(`DELETE FROM users WHERE id = ?`).bind(id)]);
      return json({ users: await listUsers() });
    }
    if (body.rename) { // new name and/or username; stars, "Spiser med" etc. are stored by name and move along
      const name = clean(body.name, 20), username = clean(body.username, 30).toLowerCase();
      if (!okName(name)) return err("Skriv et navn på 1–20 tegn (bogstaver, tal, mellemrum).");
      if (!okUser(username)) return err("Brugernavnet må kun have små bogstaver, tal, punktum og bindestreg (2–30 tegn).");
      const dup = await db.prepare(`SELECT name, username FROM users WHERE (name = ? OR username = ?) AND id <> ?`).bind(name, username, id).first();
      if (dup) return err(dup.name === name ? "Navnet er allerede brugt." : "Brugernavnet er allerede brugt.");
      const st = [db.prepare(`UPDATE users SET name = ?, username = ? WHERE id = ?`).bind(name, username, id)];
      if (name !== t.name) for (const q of [`UPDATE ratings SET name = ? WHERE name = ?`, `UPDATE attend SET name = ? WHERE name = ?`,
        `UPDATE extras SET by = ? WHERE by = ?`, `UPDATE extras SET got = ? WHERE got = ?`, `UPDATE recipes SET by = ? WHERE by = ?`, `UPDATE plans SET by = ? WHERE by = ?`,
        `UPDATE wishes SET name = ? WHERE name = ?`, `UPDATE dislikes SET name = ? WHERE name = ?`, `UPDATE ticks SET by = ? WHERE by = ?`, `UPDATE pushsubs SET name = ? WHERE name = ?`])
        st.push(db.prepare(q).bind(name, t.name));
      await db.batch(st);
      return json({ users: await listUsers() });
    }
    let link = null;
    if (body.p && !t.admin) await db.prepare(`UPDATE users SET perms = ? WHERE id = ?`).bind(JSON.stringify(normPerms(body.p)), id).run();
    // "Spiser normalt ikke med" only makes sense for family members: ticking it adds them to the family, leaving the family clears it
    if (body.fam != null) await db.prepare(body.fam ? `UPDATE users SET fam = 1 WHERE id = ?` : `UPDATE users SET fam = 0, away = 0 WHERE id = ?`).bind(id).run();
    if (body.away != null) {
      await db.prepare(body.away ? `UPDATE users SET away = 1, fam = 1 WHERE id = ?` : `UPDATE users SET away = 0 WHERE id = ?`).bind(id).run();
      const nm = (await db.prepare(`SELECT name FROM users WHERE id = ?`).bind(id).first() || {}).name;
      if (nm) await db.prepare(`DELETE FROM attend WHERE name = ?`).bind(nm).run(); // old marks meant the opposite
    }
    if (body.reinvite && !t.admin) link = await invite(id);
    if (body.logout) await db.prepare(`DELETE FROM sessions WHERE uid = ?`).bind(id).run();
    return json({ users: await listUsers(), link });
  }
  if (path === "/api/admin/log") {
    const r = await db.prepare(`SELECT at, who, ok, ip, ua, what FROM loginlog ORDER BY id DESC LIMIT 40`).all();
    const b = await db.prepare(`SELECT COUNT(*) AS n FROM authfail WHERE until > ?`).bind(now()).first();
    return json({ log: r.results, blocked: b.n });
  }
  if (path === "/api/admin/push") {
    // "Send besked til alle nu", or just count who gets notifications
    const subs = (await db.prepare(`SELECT name FROM pushsubs`).all()).results;
    if (body.count) return json({ n: subs.length, names: [...new Set(subs.map(x => x.name))] });
    const title = clean(body.title, 60) || "Familiens madplan", text = clean(body.text, 200);
    if (!text) return err("Skriv en besked.");
    return json(await pushAll(env, { title, body: text, url: clean(body.url, 40) || "/" }));
  }
  if (path === "/api/admin/popup") {
    // show the "Næste uges madplan er klar" pop-up again for everyone (next time they open the app)
    const r = await db.prepare(`UPDATE users SET seen = 0`).run();
    return json({ ok: true, n: r.meta?.changes ?? null });
  }
  if (path === "/api/admin/logoutall") {
    await db.prepare(`DELETE FROM sessions`).run();
    await logAuth(db, req, u.name, true, "loggede alle ud");
    return json({ ok: true }, 200, { "Set-Cookie": setCookie("x", 0) });
  }
  if (path === "/api/admin/import") {
    // Copy stars and "Spiser med" from the GitHub version (one-off, or again when switching over)
    const get = async f => { try { const r = await fetch(RAW + f + "?t=" + Date.now(), { cf: { cacheTtl: 0 } }); return r.ok ? await r.json() : null; } catch (e) { return null; } };
    const [rt, at] = await Promise.all([get("ratings.json"), get("attend.json")]);
    const st = [];
    let nr = 0, na = 0;
    if (rt && rt.scores) for (const [meal, by] of Object.entries(rt.scores)) for (const [name, s] of Object.entries(by || {})) {
      if (!/^[a-z0-9_-]{1,40}$/.test(meal) || !(s >= 1 && s <= 5)) continue;
      st.push(db.prepare(`INSERT INTO ratings(meal, name, score) VALUES(?, ?, ?) ON CONFLICT(meal, name) DO UPDATE SET score = excluded.score`).bind(meal, clean(name, 20), Math.round(s))); nr++;
    }
    if (at && at.week && at.out) for (const [day, names] of Object.entries(at.out)) for (const name of names || []) {
      st.push(db.prepare(`INSERT OR REPLACE INTO attend(week, day, name, at) VALUES(?, ?, ?, ?)`).bind(+at.week, +day, clean(name, 20), now())); na++;
    }
    if (st.length) await db.batch(st);
    return json({ ok: true, ratings: nr, attend: na, found: { ratings: !!rt, attend: !!at } });
  }
  return err("Ukendt adresse.", 404);
}

// ---------- request handler ----------
export async function onRequest(ctx) {
  return harden(await handle(ctx));
}
async function nextWeek(env, url) {
  try {
    if (!env.ASSETS) return null;
    const r = await env.ASSETS.fetch(new Request(url.origin + "/naeste.json"));
    if (!r.ok) return null;
    const j = await r.json();
    const week = +j.week;
    return week >= 1 && week <= 53 ? { week, label: String(j.label || "").slice(0, 60) } : null;
  } catch (e) { return null; }
}

async function handle(ctx) {
  const { request: req, env, next } = ctx;
  const url = new URL(req.url);
  const path = url.pathname;
  if (!env.DB) return new Response("Databasen (D1) er ikke koblet på endnu.", { status: 503, headers: { "Content-Type": "text/plain; charset=utf-8" } });
  await schema(env.DB);

  if (path.startsWith("/api/") && req.method === "POST" && req.headers.get("X-MP") !== "1") return err("Ugyldig forespørgsel.", 403);

  let u = null;
  if (path.startsWith("/api/") || !PUBLIC.some(r => r.test(path))) u = await userFromReq(env.DB, req);

  if (path.startsWith("/api/")) {
    try { return await api(req, env, path, u); }
    catch (e) { return err("Serverfejl: " + (e && e.message || e), 500); }
  }
  if (/^\/(functions|tests|tools|\.github)\//.test(path) || /\.md$/i.test(path)) return new Response("Not found", { status: 404 });

  if (PUBLIC.some(r => r.test(path))) return next();
  if (!u) {
    if (PAGES.has(path) || path.endsWith(".html")) return Response.redirect(url.origin + "/login", 302);
    return new Response("Log ind først.", { status: 401 });
  }
  if ((path === "/admin.html" || path === "/admin") && !u.admin) return Response.redirect(url.origin + "/", 302);

  const res = await next();
  if ((path === "/" || path === "/index.html" || path === "/naeste") && res.status === 200) {
    // Hand the page who is logged in, their rights and the family's data, before any of its own scripts run
    const st = await state(env.DB, u);
    // Next week's plan ("Næste uge"), built on Saturday as naeste.html; naeste.json says which week it is
    st.next = await nextWeek(env, url);
    if (st.next && ctx.waitUntil) ctx.waitUntil(pushNextIfNew(env, url).catch(() => {})); // in case the Saturday task's call didn't happen
    if (env.SHOP_ALLDAYS) st.shopall = 1; // the local test server: shopping list covers the whole week (tests/shopdays.py checks "from today")
    if (env.NO_POPUP) st.nopop = 1; // the local test server turns the 'new meal plan' pop-up off for the other test suites
    const html = await res.text();
    const tag = `<script>window.CF=${JSON.stringify(st).replace(/</g, "\\u003c")};</script>`;
    const out = html.replace(/<head>/i, m => m + tag);
    const h = new Headers(res.headers);
    h.set("Cache-Control", "no-store");
    h.delete("Content-Length"); h.delete("ETag");
    return new Response(out, { status: res.status, headers: h });
  }
  if (res.status >= 300 && res.status < 400) return res;
  const h = new Headers(res.headers);
  h.set("Cache-Control", "no-store");
  return new Response(res.body, { status: res.status, headers: h });
}

// ---- Phone notifications (Web Push, RFC 8030/8291/8292) with WebCrypto only.
// The VAPID key pair is made on first use and kept in D1 (table kv), so nothing has to be set up by hand.
const unb64u = str => Uint8Array.from(atob(str.replace(/-/g, "+").replace(/_/g, "/") + "===".slice((str.length + 3) % 4)), c => c.charCodeAt(0));
const cat = (...a) => { const o = new Uint8Array(a.reduce((n, x) => n + x.length, 0)); let i = 0; for (const x of a) { o.set(x, i); i += x.length; } return o; };
const te = s => new TextEncoder().encode(s);
async function vapid(db) {
  const row = await db.prepare(`SELECT v FROM kv WHERE k = 'vapid'`).first();
  if (row) return JSON.parse(row.v);
  const kp = await crypto.subtle.generateKey({ name: "ECDSA", namedCurve: "P-256" }, true, ["sign", "verify"]);
  const v = { pub: b64u(await crypto.subtle.exportKey("raw", kp.publicKey)), jwk: await crypto.subtle.exportKey("jwk", kp.privateKey) };
  await db.prepare(`INSERT OR IGNORE INTO kv(k, v) VALUES('vapid', ?)`).bind(JSON.stringify(v)).run();
  return JSON.parse((await db.prepare(`SELECT v FROM kv WHERE k = 'vapid'`).first()).v);
}
async function hkdf(salt, ikm, info, len) {
  const k = await crypto.subtle.importKey("raw", ikm, "HKDF", false, ["deriveBits"]);
  return new Uint8Array(await crypto.subtle.deriveBits({ name: "HKDF", hash: "SHA-256", salt, info }, k, len * 8));
}
async function pushOne(v, sub, payload) {
  const ep = new URL(sub.endpoint);
  // VAPID: a signed token saying who sends
  const head = b64u(te(JSON.stringify({ typ: "JWT", alg: "ES256" }))), claim = b64u(te(JSON.stringify({ aud: ep.origin, exp: now() + 12 * 3600, sub: "https://madplan-cfs.pages.dev" })));
  const key = await crypto.subtle.importKey("jwk", v.jwk, { name: "ECDSA", namedCurve: "P-256" }, false, ["sign"]);
  const sig = await crypto.subtle.sign({ name: "ECDSA", hash: "SHA-256" }, key, te(head + "." + claim));
  // encrypt the message for this phone (aes128gcm)
  const ua = unb64u(sub.p256dh), auth = unb64u(sub.auth);
  const eph = await crypto.subtle.generateKey({ name: "ECDH", namedCurve: "P-256" }, true, ["deriveBits"]);
  const as = new Uint8Array(await crypto.subtle.exportKey("raw", eph.publicKey));
  const uaKey = await crypto.subtle.importKey("raw", ua, { name: "ECDH", namedCurve: "P-256" }, false, []);
  const shared = new Uint8Array(await crypto.subtle.deriveBits({ name: "ECDH", public: uaKey }, eph.privateKey, 256));
  const ikm = await hkdf(auth, shared, cat(te("WebPush: info\0"), ua, as), 32);
  const salt = crypto.getRandomValues(new Uint8Array(16));
  const cek = await hkdf(salt, ikm, te("Content-Encoding: aes128gcm\0"), 16), nonce = await hkdf(salt, ikm, te("Content-Encoding: nonce\0"), 12);
  const aes = await crypto.subtle.importKey("raw", cek, "AES-GCM", false, ["encrypt"]);
  const ct = new Uint8Array(await crypto.subtle.encrypt({ name: "AES-GCM", iv: nonce }, aes, cat(te(JSON.stringify(payload)), new Uint8Array([2]))));
  const body = cat(salt, new Uint8Array([0, 0, 16, 0]), new Uint8Array([65]), as, ct);
  const r = await fetch(sub.endpoint, { method: "POST", body, headers: { "Content-Encoding": "aes128gcm", "Content-Type": "application/octet-stream", TTL: "86400", Urgency: "normal", Authorization: `vapid t=${head}.${claim}.${b64u(sig)}, k=${v.pub}` } });
  return r.status;
}
async function pushAll(env, payload) {
  const db = env.DB, v = await vapid(db);
  const subs = (await db.prepare(`SELECT endpoint, p256dh, auth FROM pushsubs`).all()).results;
  let sent = 0, gone = 0, failed = 0;
  await Promise.all(subs.map(async sb => {
    try {
      const st = await pushOne(v, sb, payload);
      if (st >= 200 && st < 300) sent++;
      else if (st === 404 || st === 410) { gone++; await db.prepare(`DELETE FROM pushsubs WHERE endpoint = ?`).bind(sb.endpoint).run(); }
      else failed++;
    } catch (e) { failed++; }
  }));
  return { ok: true, sent, gone, failed, total: subs.length };
}
async function pushNextIfNew(env, url) {
  const nx = await nextWeek(env, url);
  if (!nx) return { ok: true, sent: 0, why: "ingen næste uge" };
  const db = env.DB;
  // claim this week first, so two calls at the same time can't both send
  const r = await db.prepare(`INSERT INTO kv(k, v) VALUES('pushed', ?) ON CONFLICT(k) DO UPDATE SET v = excluded.v WHERE kv.v <> excluded.v`).bind(String(nx.week)).run();
  if (!r.meta || !r.meta.changes) return { ok: true, sent: 0, why: "allerede sendt for uge " + nx.week };
  return pushAll(env, { title: "Næste uges madplan er klar", body: `${nx.label || "Uge " + nx.week}. Sæt dit navn på de dage, du er med til aftensmad, og giv lyd, hvis der er en ret, du ikke kan lide.`, url: "/naeste" });
}
