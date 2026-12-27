# Familiens madplan – project notes for Claude

A weekly family dinner plan for a Danish family in Aalborg. Dinners are built from the week's supermarket offers (tilbudsaviser), with prices compared between stores, a shopping list, macros, star ratings and a price hunter. The family uses it as a home-screen web app on their iPhones.

## Two versions of the same page

| | GitHub version | Cloudflare version |
|---|---|---|
| Address | https://rtracing24-ai.github.io/dinner-plan/ | https://madplan-cfs.pages.dev |
| Branch | `main` (GitHub Pages) | `cloudflare` (Cloudflare Pages project "madplan") |
| Login | none; write access via GitHub fine-grained keys stored on the phones | username + password, admin module |
| Shared data | JSON files in the repo (`plan.json`, `ratings.json`, `access.json`, `attend.json`) | Cloudflare D1 database `madplan-db`, bound as `DB` |

- The family is moving to the Cloudflare version. The GitHub version must keep working unchanged until the owner decides to switch.
- `.github/workflows/sync-cloudflare.yml` merges every push to `main` into `cloudflare` automatically. `promote-next.yml` switches to next week on Monday night (see "Next week"). **Never let the two branches drift so far that this merge conflicts** (see "Merge safety").
- `index.html` is the same app on both branches. On `cloudflare` it has extra code that only runs when the server injects `window.CF` (the logged-in user, rights and family data). In the GitHub version `window.CF` is undefined and that code does nothing.

## Rules from the owner (always follow)

- **Changes the owner asks for go on the `cloudflare` branch only** (Dec 2026: the family uses the Cloudflare version now). Don't add new features to the GitHub version. Exception: new dishes and ingredients (M, IT, NUT, AREA) still go on `main`, because the weekly plan task builds from `main` and editing those lines on `cloudflare` would break the automatic merge. The weekly plan task and the price hunter keep working on `main`/`naeste` as before, and the sync still merges them into `cloudflare`.
- **All user-facing text is Danish.** Code comments may be English.
- **Only tested recipes** for new dinners: published recipes from REMA 1000, Arla (arla.dk blocks fetching; use arlafoods.co.uk), Valdemarsro, Mummum, or another site the owner approves (Madens Verden is approved). Give each recipe `url` + `src`, and write steps in your own words, max 3 short steps. Never copy method text. Muskelmad dishes (Rene Macapili's book, from the owner's photos) are allowed with `ins:"Muskelmad"`.
- **Never change an existing recipe `id`.** Ratings are stored by id.
- **Never change or reset `ratings.json`, `access.json`, `attend.json`**, or the family's data in D1.
- **Don't change this week's plan** (`plan.json`, `DEF.meal`) unless the owner asks.
- **Max 30 min per dinner** (`DEF.tmax`); high protein; macro targets in `DEF.tg` (2750 kcal, 160 g protein, 355 g carbs, 75 g fat, dinner 35 %).
- **One-store shopping:** he only goes to a second store when the saving is meaningful (adjustable threshold in the page).
- **Only dinners go on the shopping list.** Breakfast and snacks (tabs Morgenmad / Mellemmåltider) are inspiration and macros only.
- **The owner pays and logs in himself.** Never type passwords, keys or tokens into any site; never check out a basket.
- Shops: chains with a store in Aalborg on etilbudsavis.dk, both for the dinners and the price hunter.

## index.html data model (main script)

- `IT` ingredients: `key: [name, unit("g"|"dl"|"stk"|"pk"), pantry 0/1, NettoProduct|null, REMAProduct]`, product = `[label, packSize, price, flag]`, flag `o` offer / `r` shelf price / `l` loose.
- `XO` offers from the other Aalborg chains, filled by the Sunday update: `XO[chain][key]=[label, packSize, price, "o"]`; chain names in `XCN` (foetex, lidl, coop365, kvickly, superbrugsen, daglibrugsen, meny, spar, minkobmand, lovbjerg, abc). Items a chain has no offer on use REMA's shelf price, marked "ikke tjekket" (as for Netto). Each chain becomes a store in `ST`/`SN`, the comparison, the main-store switch and the shopping list.
- `BK` BilkaToGo products by key. `NUT` nutrition per 100 g / dl / stk: `[kcal, protein, carbs, fat]`. `AREA[key]` store area for the sorted shopping list.
- `M` dinners: `{id, t (min), n (name), en (Danish description), i: [[key, qty, perPerson 1|0]], s: [steps], url?, src?, ins?}`.
- `X` breakfast/snack ideas (`c:"b"|"s"`), `DAYS`, `DEF` (default plan), `KEY` (localStorage key, bump per week), `WEEK`.
- Cloudflare-only extra ingredients for the recipe editor are in `XIT` (added only if `IT` lacks the key, so the weekly price wins).

## Cloudflare backend: `functions/_middleware.js`

One file runs in front of every request: login, sessions, rights, all `/api/*` routes, and injects `window.CF` into `/`.
- Recipes in D1: `hidden` 1 = hidden from suggestions, 2 = deleted for the family (built-in dishes can be restored in the editor under "Slettede retter"; own dishes are deleted for good). `/api/recipesinfo` lists both as hidden.
- "Spiser normalt ikke med": `users.away` = 1 means the person is out every day by default; for them an `attend` row with `inn` = 1 means "eats with us that day" (the page builds each day's out-list in `cfOut`). Ticking or unticking it in Administration clears that person's old marks.
- D1 tables (created automatically): `users`, `sessions`, `ratings`, `attend`, `plans` (family edits per week, ignored after 60 days), `extras` (Ekstra varer), `hist` (quick-add buttons), `watch` (price hunter, per user), `recipes` (edited/own/hidden dishes), `wishes` (Ønskeret: max 3 open wishes per person, kept 10 days), `ticks` (the shared shopping list: ticked items per week; phones poll `GET /api/ticks?week=` every 4 s while Indkøb is open), `authfail`, `loginlog`.
- Rights (`PERMS`): rate, attend, edit, recipes, shop, add, watch, price, mac, extra, others. The admin always has all.
- Public endpoints (no login, no names): `/api/watchterms`, `/api/ratingsavg`, `/api/recipesinfo`, `/api/wishes` (dish wishes for next week, read by the Saturday plan task), `/api/auth/*`.
- Price hunter "Søg nu": `/api/watchsearch` searches the eTilbudsavis/Tjek offer API (`squid-api.tjek.com/v2/offers/search`, Aalborg position) for the user's terms; sizes in a term are matched against the pack size; mixed ads may miss only a variant word (`VARIANT`); Lidl Plus coupon prices are worked out from the two unit prices in the ad text.
- Phone notifications (web push): each person turns them on in Mere → "Beskeder på telefonen" (iPhone: iOS 16.4+, app opened from the home screen). Subscriptions in D1 `pushsubs`; the VAPID key pair is generated on first use and kept in D1 `kv` (no secrets to set up). `/api/pushnext` (public, idempotent via `kv.pushed`) sends "Næste uges madplan er klar" once per new week; the Saturday plan task calls it after `tools/naeste.sh`, and page loads call it as a fallback. Administration can send a message to everyone (`/api/admin/push`). `sw.js` shows the notification and opens the page on tap. Tests decrypt the pushes from the stand-in push service in `tests/server.mjs`.
- Recipe search ("Find … hos Valdemarsro, Mummum og Madens Verden" in Opskrifter, and "Hent fra et link" in Ny ret): `/api/recipefind` (any logged-in user; WordPress search API, Valdemarsro's search page) and `/api/recipeimport` (right "recipes"; only https links to the approved sites; reads JSON-LD / microdata / WP Recipe Maker). The page maps the ingredient lines to `IT` keys (`mapIng`, `ISYN`) and opens the editor filled in; the owner chose to copy the site's steps for these family dishes. Tests use stand-in pages in `tests/fixtures/sites` (`RECIPE_PROXY`).
- Shopping list from today: in the current week, `need()` skips days before today (`cfShopFrom`, `cfTodayIdx`), so the shopping list and store comparison cover only the remaining days; a note in Indkøb (`#shopDays`) says so, with "Vis hele ugen" (kept per phone in localStorage `mp-shopall-<week>`). The "Næste uge" page always covers the whole week. The local test server sets `SHOP_ALLDAYS` so the other suites see the whole week; `tests/shopdays.py` fakes the date.
- Main store (owner, Dec 2026): only REMA 1000 or Netto can be the main store ("Billigst" = the cheaper of the two). Every other chain, Bilka included, is only an extra stop for its own offers (when one saves more than the threshold). The comparison shows totals only for REMA and Netto, with "N af M priser kendt"; unknown prices in the table show "–" (Cloudflare only; the GitHub version is unchanged).
- Cooking mode ("Start madlavning"): a full-screen dialog with one step at a time, screen wake lock and timers for every "N min" in a step.
- Security: PBKDF2 20 000 rounds (Cloudflare free plan allows ~10 ms CPU per request), `__Host-` cookie, admin sessions 30 days / family 180 days, 5 wrong passwords lock a user 5 min, 20 failed attempts from one network block it 30 min, protection headers (CSP etc.) on every response, POSTs need header `X-MP: 1`.
- Other pages: `login.html` (login, first-time admin setup, invite links `#invite=`), `admin.html` (users and rights, login log, import from GitHub version).

## Merge safety (important)

The Sunday plan task edits `main`'s `index.html`: the kicker line, `BK`, `IT`, `NUT`, `M`, `DAYS`, `DEF`, `KEY`/`WEEK`, the price and offer notes, and the "Tidligere uger" section. Cloudflare changes on the `cloudflare` branch must stay away from those lines, or the automatic merge conflicts and the Cloudflare version silently stops getting new weeks.
- Put Cloudflare-only UI in elements created from script (see the IIFE before `const CF0`), and code inside the existing Cloudflare blocks.
- Changes to shared recipe data (a recipe, an ingredient) belong on `main`, so both versions and the Sunday task see them.
- Before pushing to `cloudflare`, simulate a Sunday edit on `main` and merge it into `cloudflare`; it must merge cleanly.

## Next week ("Næste uge") and the weekly cycle

The plan week is Monday–Sunday. Next week's plan is built on Saturday, when the new ads are out, and shown early:
1. Saturday: the plan task builds next week on the branch **`naeste`** (= `main` + the weekly edits; `main` itself is not changed), then runs `tools/naeste.sh`. That script merges `naeste` into a temporary copy of `cloudflare`, saves the resulting page as `naeste.html` + `naeste.json` (`{"week":NN,"label":kicker text}`) on `cloudflare`, runs `tests/run_all.sh` and pushes.
2. Cloudflare serves it at `/naeste` (login required, `window.CF` injected; `st.next` tells every page which week is ready). The Uge view shows a "Denne uge / Næste uge" switch when `CF0.next.week !== WEEK`. It is the full page for that week, so the family can swap dishes and use "Spiser med" for next week (D1 stores plans and attend by week).
3. Monday 00:11 (Danish time): `.github/workflows/promote-next.yml` merges `naeste` into `main` (next week's `plan.json` wins a conflict; any other conflict stops the job), asks GitHub Pages to rebuild, merges `main` into `cloudflare`, removes `naeste.html`/`naeste.json` and deletes the `naeste` branch.
- The GitHub version has no "Næste uge"; it gets the new week on Monday night.
- `naeste.html`/`naeste.json` exist only on `cloudflare`; never add them to `main`.
- Avoid pushing `index.html` changes to `main` between Saturday's build and Monday night; if you must, rebase `naeste` onto `main` and run `tools/naeste.sh` again.
- Holidays: `DAYS[i][2]` may hold a Danish holiday name; 24, 25, 26 and 31 Dec are "out" (`DEF.home` 0), 1 Jan gets a light dinner.

## Scheduled tasks (claude.ai scheduled tasks, Copenhagen time)

- Sun 07:59 "Weekly meal plan from new ads": updates the old Claude artifact version (needs the owner's computer).
- Sat 10:17 (Sun 10:17 as a fallback) "Madplan: næste uge (Cloudflare-appen)" (recreated 20 Dec 2026; formerly "Weekly dinner plan to GitHub"): builds next week's plan on the branch `naeste` from all Aalborg chains' offers, using only tested recipes; reads star averages, hidden and disliked dishes and wishes from the Cloudflare version (`/api/ratingsavg`, `/api/recipesinfo`, `/api/wishes`) as well as `ratings.json`; runs `tests/ghtask.py`, then `tools/naeste.sh`. The Sunday run stops if `naeste` already holds the coming week.
- Sat 08:43 "Prisjæger: ugens tilbud": reads `/api/watchterms`, checks the Aalborg chains' ads (current and the ones starting this weekend), writes only matches to `watch.json` on `main`.

## Testing

`tests/run_all.sh` runs everything against the current checkout: the Cloudflare suites (only on `cloudflare`, using `tests/server.mjs` as a local Cloudflare stand-in with SQLite) and the GitHub version, including the Sunday task's own checks. Needs Node 22.13+ and Python Playwright with Chromium. Run it before every push; all checks must pass.

## Deploy

- `main` → GitHub Pages redeploys in about a minute; the sync workflow then merges into `cloudflare`.
- `cloudflare` → Cloudflare Pages builds automatically (no build command, output `/`).
- Commit as yourself, push with `git -c push.negotiate=true push`; if rejected, fetch and rebase (the family and the Sunday tasks push too).

## Open items

- When the family switches to Cloudflare for good: delete the GitHub keys "Madplan familie" and "Madplan telefon"; copy ratings and "Spiser med" with the admin import button; update the Sunday plan task to read `/api/ratingsavg` (favourites) and `/api/recipesinfo` (hidden and own dishes) instead of `ratings.json`.
- All dinners now have a tested recipe (`url` + `src`) or are Muskelmad / Rene Macapili dishes (`ins`). In Dec 2026 the 26 untested ones (incl. RetNemt/HelloFresh ideas) were replaced in place with similar tested recipes, keeping their ids.
- Optional: authenticator-app code for the admin login.
