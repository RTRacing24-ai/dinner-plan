import http from "node:http";
import fs from "node:fs";
import path from "node:path";
import { DatabaseSync } from "node:sqlite";
import { fileURLToPath } from "node:url";
// Local stand-in for Cloudflare Pages: serves the repo, runs functions/_middleware.js, and uses SQLite instead of D1.
// ROOT = repo folder (default: the folder above tests/). WATCH = fixture used as watch.json (price hunter tests).
const PUSHLOG = [];
const ROOT = process.env.ROOT || path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const WATCH = process.env.WATCH || "";
const { onRequest } = await import(ROOT + "/functions/_middleware.js?" + Date.now());
const sq = new DatabaseSync(process.env.DBFILE || ":memory:");
class Stmt { constructor(sql, args = []) { this.sql = sql; this.args = args; }
  bind(...a) { return new Stmt(this.sql, a); }
  async first() { return this.sql.trim().toUpperCase().startsWith("SELECT") ? (sq.prepare(this.sql).get(...this.args) ?? null) : null; }
  async all() { return { results: sq.prepare(this.sql).all(...this.args) }; }
  async run() { const r = sq.prepare(this.sql).run(...this.args); return { meta: { last_row_id: Number(r.lastInsertRowid), changes: r.changes } }; } }
const DB = { prepare: sql => new Stmt(sql), batch: async l => { sq.exec("BEGIN"); try { const o = []; for (const s of l) o.push(await s.run()); sq.exec("COMMIT"); return o; } catch (e) { sq.exec("ROLLBACK"); throw e; } } };
const realFetch = globalThis.fetch;
globalThis.fetch = async (u, o) => { const s = String(u); if (s.startsWith("https://raw.githubusercontent.com/")) { const f = s.split("/main/")[1].split("?")[0]; return new Response(fs.readFileSync(ROOT + "/" + f)); } return realFetch(u, o); };
const MIME = { ".html": "text/html; charset=utf-8", ".js": "text/javascript", ".json": "application/json", ".svg": "image/svg+xml", ".png": "image/png", ".webmanifest": "application/manifest+json" };
async function asset(url) {
  let p = url.pathname;
  if (p.endsWith(".html")) { const t = p === "/index.html" ? "/" : p.slice(0, -5); return new Response(null, { status: 308, headers: { Location: t } }); }
  if (p === "/") p = "/index.html"; else if (!path.extname(p)) p += ".html";
  if (p === "/watch.json" && WATCH) return new Response(fs.readFileSync(WATCH), { headers: { "Content-Type": "application/json" } });
  const f = path.join(ROOT, p);
  if (!f.startsWith(ROOT) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) return new Response("404", { status: 404 });
  return new Response(fs.readFileSync(f), { headers: { "Content-Type": MIME[path.extname(f)] || "application/octet-stream" } });
}
http.createServer(async (req, res) => {
  const url = new URL(req.url, "http://localhost:8788");
  if (url.pathname.startsWith("/__push")) { // stand-in push service (Apple/Google), for the notification tests
    if (url.pathname === "/__pushlog") { res.writeHead(200, { "Content-Type": "application/json" }); res.end(JSON.stringify(PUSHLOG)); return; }
    const chunks = []; for await (const c of req) chunks.push(c);
    PUSHLOG.push({ path: url.pathname, headers: req.headers, body: Buffer.concat(chunks).toString("base64") });
    res.writeHead(url.pathname.endsWith("/gone") ? 410 : 201); res.end(); return;
  }
  if (url.pathname === "/__site") { // stand-in for the recipe sites (search and recipe pages), see fixtures/sites/index.json
    const dir = path.join(path.dirname(fileURLToPath(import.meta.url)), "fixtures", "sites");
    const f = JSON.parse(fs.readFileSync(path.join(dir, "index.json"), "utf8"))[url.searchParams.get("u") || ""];
    if (!f) { res.writeHead(404); res.end("not found"); return; }
    res.writeHead(200, { "Content-Type": f.endsWith(".json") ? "application/json" : "text/html; charset=utf-8" }); res.end(fs.readFileSync(path.join(dir, f))); return;
  }
  if (url.pathname === "/__tjek") { // stand-in for the eTilbudsavis offer search (price hunter "Søg nu")
    const all = JSON.parse(fs.readFileSync(path.join(path.dirname(fileURLToPath(import.meta.url)), "fixtures", "tjek.json"), "utf8"));
    const q = (url.searchParams.get("query") || "").toLowerCase().split(/\s+/).filter(Boolean); // like the real search: every word must be in the name
    res.writeHead(200, { "Content-Type": "application/json" }); const day = n => new Date(Date.now() + n * 864e5).toISOString().slice(0, 10) + "T22:59:59+0000";
    res.end(JSON.stringify(all.filter(o => q.every(w => o.heading.toLowerCase().includes(w))).map(({ from_d, till_d, ...o }) => ({ ...o, run_from: day(from_d), run_till: day(till_d) })))); return;
  }
  const chunks = []; for await (const c of req) chunks.push(c);
  const body = chunks.length ? Buffer.concat(chunks) : undefined;
  const request = new Request(url, { method: req.method, headers: req.headers, body: ["GET", "HEAD"].includes(req.method) ? undefined : body });
  let r;
  try { r = await onRequest({ request, env: { DB, PUSH_TEST: "1", NO_POPUP: process.env.POPUP ? "" : "1", SHOP_ALLDAYS: process.env.SHOPDAYS ? "" : "1", HUNT_API: process.env.HUNT_API || `http://localhost:${process.env.PORT || 8788}/__tjek`, RECIPE_PROXY: `http://localhost:${process.env.PORT || 8788}/__site?u=`, ASSETS: { fetch: r => asset(new URL(r.url)) } }, next: () => asset(url) }); } catch (e) { console.error(e); r = new Response("ERR " + e.message, { status: 500 }); }
  const h = {}; r.headers.forEach((v, k) => { h[k] = v; });
  const sc = r.headers.getSetCookie ? r.headers.getSetCookie() : []; if (sc.length) h["set-cookie"] = sc;
  res.writeHead(r.status, h); res.end(Buffer.from(await r.arrayBuffer()));
}).listen(8788, () => console.log("up"));
