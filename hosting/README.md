# Hosting

The dashboard is live at **https://frcscout.app**, in the owner's Cloudflare account. It was first deployed on 2026-12-04
at another address, which since 2026-12-22 redirects to frcscout.app. Public: anyone with an address can open it. Search
engines may list the public pages (the owner's decision, 27 Dec 2026); `/review/*`, `/data/*` and `/review/api/*` send
`X-Robots-Tag: noindex`.

Two names are left open in this file. `<old address>` is the first address, the second `pattern` under `routes` in `wrangler.jsonc`.
`<bucket>` is the bucket of the match data, `bucket_name` in the same file.

Both addresses are custom domains of the same Worker. Since 2026-12-22 `frcscout.app` is the main address (the
owner's choice), and every request for the old address gets a redirect to the same path and query on
`frcscout.app`. The part after `#` is kept by the browser, so old links such as `/#/team/610` land on the right page.
The redirect is a Redirect Rule on the old address's zone (Rules, Redirect Rules, rule `frc_to_frcscout`,
expression `http.host eq "<old address>"`, status 308, query kept); it touches no other host in that zone
and runs before the Worker, so static pages are covered too. Things a browser keeps per address (robot-photo marks
on `#/training`, view choices) made on the old address are not reachable while the redirect is on; they were not
deleted. Cloudflare's managed `robots.txt` still answers 200 on the old address. `frcscout.app` is the bare name only
(no `www`). In `wrangler.jsonc` the first address in `routes` must stay `frcscout.app`: `sync.py --verify` reads the
first one as the site's address. Nothing in the Worker or the site names a host: the Worker compares a request's Origin
and Referer with the request's own address, and the security policy allows `'self'` only. Each address has its own
cached copies of the data files.

| Piece | Where | Notes |
| --- | --- | --- |
| Page, styles, scripts | Worker `frc-vision-scout`, static assets | Copied from `dashboard/` by `build.py`. Served without running Worker code. Since 2026-12-14 `/` is the landing page (`index.html`) and the app is `app.html`, served as `/app` (see below). |
| Match data | R2 bucket `frc-public-data` (binding `PUBLIC`), **public** at `https://data.frcscout.app/<key>` | Any website may read it. No `r2.dev` address. The Worker also answers `/data/<key>` from it, for older pages and scripts. Since 30 Dec 2026. |
| The private bucket (binding `DATA`) | R2, no `r2.dev` address, no custom domain. **Never make it public** | Robot photos, `statbotics/`, the records of what was uploaded (`_sync/`), old indexes (`_history/`), and things that are not the site's. The match data that was there before 30 Dec 2026 is still there; the Worker falls back to it for a file the public bucket does not have. |
| Robot photos (`/data/library/<event>/<team>/*.jpg`) | The private bucket | Small stills of one robot each (about 160 px, 7 KB), cut from match video for the "Training data: robot photos" page (`#/training`). Published 2026-12-11. |
| The Data page's ZIPs (`downloads/<event>.zip`) | The public bucket | One per event: every match's two files, `field.json` and a README, made by `dashboard/event_zips.py`. With the photos, the only files served that are not JSON. 51 files, 2.1 GB (28 Dec 2026). |
| The simulated matches' videos as downloads (`/data/videos/sim_…_broadcast_1080p.mp4`) | The public clip bucket `frc-share-clips` (binding `VIDEOS`) | The same files play in the browser at the bucket's own address; the Worker adds "save this" and serves nothing else from that bucket (`VIDEO_RE`). Since 1 Jan 2027. |
| Team icons (`icons/<team>.png`) and their list (`icons/index.json`) | The public bucket | The teams' own 40 x 40 avatars, one plain PNG each, 3,077 files, 6 MB (1 Jan 2027). Made by `dashboard/team_avatars.py`, read by the pages straight from `data.frcscout.app`, the one outside address the security policy's `img-src` allows; the Worker does not serve them. |
| Match video, and the site's own video on the homepage | YouTube's embedded player | Not part of the site's files. The one exception is the homepage's short clip, `img/landing/clip.mp4`, a static asset of the Worker (owner's choice, 22 Dec 2026). |
| 3D library (three.js 0.170.0) | `cdn.jsdelivr.net`, one pinned file | Loaded by the match page's 3D field view (`js/replay3d/three.js`). The security policy's `script-src` allows exactly that file, not the host. The owner chose the CDN over hosting the file (2026-12-11). |

Folders named `frc-<four digits>/` in the private bucket are not the site's: the Worker serves only the
site's own kinds of files (`KEY_RE`, `PHOTO_RE`, `ZIP_RE` in `src/worker.js`, the same in `sync.py`), and `sync.py` never writes,
deletes or counts anything under `frc-<four digits>/`. Never touch them by hand either.

There is no `*.workers.dev` address and no preview address; the two custom domains are the only way in.

The Worker had another name until 2026-12-12. It was renamed by deploying the same site under the new
name, which moved the custom domain to it. The old Worker was deleted the same day with the owner's approval. The
bucket kept its name. Version history (`wrangler versions list`, `wrangler rollback`)
starts again from the rename; the versions from before it went with the old Worker.

## The data address, data.frcscout.app

An R2 custom domain on the public bucket, so Cloudflare's cache answers without running the Worker. How long a file is kept:

| Address | Cloudflare | Browser |
| --- | --- | --- |
| any file with `?v=...` | 1 year | 1 year, immutable |
| `index.json` | 1 hour | 60 s |
| `queue.json` | 1 hour | 5 min |
| `field.json`, `replay3d/team_types.json` | 30 days | 1 day |
| every other plain address | 1 day | 5 min |
| not found | 60 s | 60 s |

- Browser times, and Cloudflare's for `index.json` and `queue.json`, are the files' own `Cache-Control` (`cache_control()` in `sync.py`). Everything else is rules on the
  zone, for this host only. Cache Rules: `data_plain` (cache JSON too, as the file says), `data_day`, `data_month` and `data_versioned` (`?v=`). Response header
  rules: `data_cors` (`Access-Control-Allow-Origin: *` on every answer, so a cached copy never lacks it), `data_versioned`, `data_missing`.
  Smart Tiered Cache is on.
- **Clearing Cloudflare's copies:** with an API token in `.cf_purge_token` (project folder, git-ignored; permission Zone, Cache Purge,
  this zone only) `sync.py` clears what it uploaded, then uploads `index.json` and clears that; `put_queue.py` clears the queue. **If the token is ever removed, turn off the Cache Rules
  `data_day` and `data_month` first:** nothing would be cleared, and old copies would stay for a day or a month.
- Cloudflare keeps one copy per asking website (the `Origin` header is part of its key), so files are cleared by prefix (one per match),
  which takes every copy; a purge by address would leave other websites' copies. More than 2,000 prefixes: the whole host at once, and all of the Worker's copies.
  A Cache Rule's own lifetime is 2 hours at least on the free plan.
- A Configuration Rule, `data_scripts`, turns the zone's Browser Integrity Check off for this host only (owner's choice, 29 Dec 2026), so
  scripts with a default `User-Agent` such as `Python-urllib/...` can read it. The site itself keeps the check.

### The team icons

```sh
PYTHONPATH=src .venv/bin/python dashboard/team_avatars.py                     # from data/team_icons_raw.json, offline
PYTHONPATH=src .venv/bin/python dashboard/team_avatars.py --fetch 2027onwat   # first ask The Blue Alliance for an event's avatars
```

It writes `data/dashboard/icons/`, only what is new or changed. `sync.py` then checks that the folder holds exactly the icons of its list and that each is a
plain PNG of 40 x 40 pixels without text, colour profile or anything else, and uploads the new ones, 250 in a batch of at least 75 seconds, before the list.
All 3,077 take 13 batches, about 16 minutes, once; a run that stops goes on where it was. The pages ask for `icons/<team>.png?v=<start of its SHA-1>`, so an icon is
kept for a year and a new one has a new address. Icons have no packed copy; the list has one. `sync.py` stops when the site has icons and the folder is gone.
A `sync.py` from before 1 Jan 2027 refuses the folder: merge the code first, then make the icons.

### The site's own extras: lists/ and br/

Only in the public bucket, made by `sync.py` at each upload from what it uploads; not in the ZIPs, not on the Data page.

- `lists/start.json` and `lists/<event>.json` (`dashboard/site_lists.py`): the index in small parts, so a page need not load all of it.
- Rebuild `lists/scores.json`, `lists/teams.json` and `lists/data.json` with every event update. The publisher
  reads the official files from its upload selection. With season figures, it runs `dashboard/download_list.mjs`
  using Node on PATH to measure the CSV rows and prepare examples with the page’s column definitions.
  Each summary has a content version in `lists/start.json`. The app reads the public bucket directly.
  These keys stay outside the Worker’s Markdown allowlist.
- For the first release, publish and verify the data before releasing the pages. Upload event files and lists,
  summaries, ZIPs and season files with the applicable packed copies. Clear changed data URLs and verify them
  before publishing `index.json`, `lists/seasons.json` and `lists/start.json` and their packed copies.
  Clear and verify those entry files, then release the static pages. Keep the old event files for old tabs.
- Stage the [four calendars](../docs/seasons.md#event-calendars-on-the-website) beside the export before publishing.
  `site_lists.py` refreshes `lists/seasons.json`, `lists/season-2024.json` through `lists/season-2027.json` and
  `lists/event-search.json` from the published matches. Markdown reads the manifest and individual calendars.
  Search uses the public bucket directly. The Worker and the publisher allow `lists/seasons.json` and
  `lists/season-202[4-7].json` for Markdown, and the team lists `lists/teams-2024.json`, `-2025` and `-2027`
  ([`season_teams.py`](../docs/seasons.md#event-calendars-on-the-website)), staged in the same folder and uploaded as they are. Without
  any of them the publisher, `landing_bake.py` and `sitemap.py` stop. The publisher puts the manifest in the last group with `lists/start.json`.
  To give it the same edge lifetime as the start list, exclude both `/lists/seasons.json` and `/br/lists/seasons.json`
  from the `data_day` cache rule.
- `br/<key>`: every JSON file packed with Brotli 11 (`dashboard/pack.py`), about a third smaller than what Cloudflare packs by itself. Cloudflare
  sends those bytes as they are to a browser, and unpacks them for a program that cannot. `queue.json`'s copy comes from `put_queue.py`. The packed files are kept by
  checksum in `packed/` beside the data folder; `sync.py` checks that each one unpacks to its file before it goes up, and records it under the plain file's checksum.
- `lists/start.json` and the packed copies of it, of `index.json` and of `queue.json` live as long as `index.json`; the others like their plain file. The Cache Rule `data_day` names these exceptions.
- A new event is 4 files a match plus 17.

## What the Worker's /data/ does and does not do

The data is served on the site's own hostname, with no `Access-Control-*` headers and
`Cross-Origin-Resource-Policy: same-origin`, and the Worker answers 403 when `Sec-Fetch-Site`, `Origin` or `Referer`
says the request comes from another site.

- Stops: another website's scripts reading `/data/`, which since 30 Dec 2026 matters only for the robot photos and their lists; and anyone
  listing or reading the private bucket directly.
- Does not stop: someone fetching `https://frcscout.app/data/...` directly (curl, or the address bar). The
  site is public, so its data is too. Only a login in front of the site (Cloudflare Access) would stop that.

## Caching

The Worker keeps `/data/` answers in the Cache API at each Cloudflare data centre. `X-Data-Source` says
`cache` or `r2`. These rules apply to **frcscout.app**. The public bucket at **data.frcscout.app** has its own
rules above and serves most browser requests directly.

| Request | Lifetime | Check |
| --- | --- | --- |
| `/data/index.json`, `/data/lists/seasons.json` | 60 s | The list of matches and the current season, even with `?v=`. |
| `/data/<match>/meta.json?v=…` | 1 year, immutable | The file's `exported_at` equals `v`. |
| `season.json`, `season_matches.json`, `library/*.json`, `replay3d/team_types.json` under `/data/` with `?v=…` | 1 year, immutable | The file's own `version` equals `v`. |
| A different version in the file | 503, no-store | Retry after 2 minutes. |
| Other files, including unverified versions | 5 min | Frames have no export time. An event's `?v=` is the index time. Photos and ZIPs have no inner version. ZIPs stream from R2 without a Cache API copy to keep memory down. |
| Missing file | 60 s | The Worker skips the Cache API write for a requested export or build that is missing. |

On cache hits and bucket reads the Worker checks only the first 256 bytes of the files with an inner version.
The exporter puts that field first or just after `id`, `event` or `generated_at`. The check starts at the opening
brace so a nested value cannot qualify. If the layout changes and the check cannot tell, the Worker skips the
cache write and gives the browser 5 minutes. It never parses frames to check a version. A wrong or unverifiable
cached export gets one direct bucket read. Only a verified replacement goes back under that key.

The purge in `sync.py` and `put_queue.py` names these copies too (`frcscout.app/data/v2/<file>`), because a purge of
data.frcscout.app does not reach them: the index, lists, season files, queue and event files are new on both addresses
right after an upload. A browser still keeps its own copy for the time in the table, and a request that is under way during the
purge can put the old file back for that time. A match's files under `/data/` are cleared only by a very large release (the whole
host at once). Otherwise frames and addresses without a version expire after 5 minutes, and `meta.json?v=` is checked.
The pages do not read them there.

Page, styles and scripts are re-checked by the browser on every load (Cloudflare's default for static assets), so a
deploy shows up at once.

### Releasing the corrected matches

1. Deploy the Worker first. Its internal keys now start with `frcscout.app/data/v2/`. That makes the old
   unchecked entries unreachable at every data centre without a purge. Keep this change in any rollback.
2. Give every changed match a fresh `exported_at`. Publish the files and rebuilt lists, season files and ZIPs
   before the new index and start list. Confirm the publisher's **data.frcscout.app** purge succeeded. For
   5,500 matches it should clear that whole host, including `br/`, plain files, all query strings and Origin
   variants, then clear `index.json`, `lists/start.json` and their `br/` copies after uploading them. If in doubt,
   purge that whole host after all uploads. Its versioned URLs still get a year without a Worker check.
3. For an immediate cutover after the last upload, purge the **frcscout.app/data/** prefix zone-wide too.
   Unless it cleared the whole host, the publisher clears only the Worker's copies of the index, lists, season, queue and event files. This covers both generations of Worker keys, including any index and short-lived copies filled during the
   upload. A purge by URL or prefix on one host cannot clear the other. A Worker's `cache.delete` clears
   only its own data centre. The old site address redirects before reaching this Worker.
4. Markdown itself has no Cache API entry. Allow 60 seconds for a previously served page or index to expire.
   Cloudflare purges cannot clear a browser's immutable copies. Never reuse a version that could already
   have reached a browser with the wrong content. Open tabs need to reload for the new index.

## Deploy the site (after changing `dashboard/`)

Follow the [`deploy` skill](../.claude/skills/deploy/SKILL.md): the release lock, tests, a build from a clean copy of a commit on `main` (`hosting/clean_copy.sh`), the comparison with the last live build, and the check of the
live files. Never deploy from a working folder: it takes along whatever lies there. This section says what the deploy does.

`wrangler deploy` runs `build.py` first, which copies the landing page (`index.html`, `landing.css`), the app
(`app.html`, `style.css`), `robots.txt` and `sitemap.xml`, every script under `js/`, the 3D replay as `js/replay3d/` (from the git submodule `replay3d/`; `hosting/clean_copy.sh` makes a copy of a commit with it, which `git archive` does not) and the landing
page's files in `img/landing/` (`.json`, `.svg`, `.jpg`, `.mp4` only)
into `public/`, and writes `public/_redirects`
(the app's addresses, below) and `public/_headers` (the Content-Security-Policy is taken from `dashboard/server.py`,
so local and hosted match; to change the policy, change it there). Nothing else in `dashboard/` is published: no Python files (`server.py`, `landing_bake.py`,
`landing_clip.py`), no README. The homepage's short broadcast clip, `img/landing/clip.mp4`, is the only video published.
`wrangler deploy --dry-run` shows what would go up. The security headers apply to every page, both addresses.

Two pages: `/` is the landing page, and the app is `app.html`. **Addresses of the app** (since 2026-12-22):

- Every address whose first part is exactly `events`, `event`, `match`, `teams`, `team`, `compare` or `training` (such as
  `/match/2026oncmp_f1m2/auto` or `/compare/610,2056/1114`) is answered with the app, status 200, at that same address; `js/route.js` then shows
  the page. `build.py` writes two rules per page into `public/_redirects`, `/match /app 200` and `/match/* /app 200`,
  from `APP_PAGES` in `dashboard/server.py`. `js/route.js` has the same list; tests compare them. Code 200 is a
  rewrite ("proxying" in Cloudflare's docs for Workers static assets), not a redirect.
- `/data` is the Data page, at that one address: one rule, `/data /app 200`, from `EXACT_PAGES` in
  `dashboard/server.py` (also in `js/route.js`). There must never be a rule for `/data/*`: those are the data files, which
  the Worker serves. `run_worker_first` lists `/data/*`, which does not cover `/data` itself (checked with
  `wrangler dev`, 23 Dec 2026). `/data/`, with a slash, is the Worker's and a 404.
- **It costs no Worker requests.** The rules are applied by the static assets, before and without the Worker, so a
  page view uses the Worker only for `/data/*`, as before. `_headers` applies to these answers too: policy and caching are the same as for `/app`. (With `run_worker_first` each page view would cost one more request.)
- Anything else that is not a file, such as `/eventsx` or `/matches`, is still a 404 from the Worker.
- Old links keep working. `/app` still serves the app, and `/app.html` answers with a 307 redirect to `/app` (the default
  `html_handling`; that is why the rules name `/app`). The browser keeps the `#/...` part, and `js/route.js` turns it
  into today's address. `/#/<route>` goes through `js/front-door.js` on the landing page. No history entry is added.
- A new page of the app needs its first word in `APP_PAGES` and `js/route.js`, then a deploy; `build.py` writes its rules.
  A page at one address only, with nothing under it, goes in `EXACT_PAGES` in both files instead. If the Worker serves
  anything under the same first word, check on the built site that it still does.

Static files go out compressed (Brotli) to browsers that accept it, and so do the data files from the Worker.

Wrangler uses the login from `wrangler login` (a browser sign-in; no token is kept in this project).

## Markdown pages

Since 27 Dec 2026, a request whose `Accept` names `text/markdown` gets a page as short markdown with full links,
at the same address; browsers keep getting HTML. Pages include `/`, `/events`, `/events/<year>`, `/event/<key>`, `/teams`, `/teams/<year>`, `/team/<n>`, `/match/<id>`
(with their tabs, which give the same text) and `/data`; also `/event/<key>` of an event still in the queue. `src/markdown.js` makes the text from the published JSON.
`/compare` and `/queue` are not among them: they answer HTML to everybody, because the rule below does not name them. For `/queue` the text is ready in
`src/markdown.js`; it is used as soon as the rule names it.

- **How a request gets there.** A URL rewrite rule on the `frcscout.app` zone sends only such requests to `/_md/<the page's path>`, and
  `run_worker_first` gives `/_md/*` to the Worker. Page views in a browser do not match the rule, so they still cost no Worker
  request. (Listing the pages in `run_worker_first` instead would cost one per page view.) Cloudflare's own "Markdown for Agents" needs a paid zone plan and converts the HTML, which for the app's pages is an empty shell.
- **The rule** (Rules, Create rule, URL Rewrite Rule; phase `http_request_transform`; name `markdown_pages`). Rewrite rules are on every plan, 10 on
  the free one, and this one needs no regular expression. Path: rewrite to, *Dynamic*, `concat("/_md", http.request.uri.path)`. Query: preserve. Expression:

  ```
  (http.host eq "frcscout.app" and http.request.method in {"GET" "HEAD"} and any(lower(http.request.headers["accept"][*])[*] contains "text/markdown") and (http.request.uri.path in {"/" "/data"} or starts_with(http.request.uri.path, "/event") or starts_with(http.request.uri.path, "/team") or starts_with(http.request.uri.path, "/match")))
  ```

  The rule exists since 27 Dec 2026, on the owner's yes: rule `814996554a954cd0b9e7b287cec52af6` (ref `markdown_pages`), the only one in ruleset
  `cd9fb9dded8544a694825cc2c3237af8`. Do not make a second one. To turn the feature off, disable the rule. Do that also before going back to a Worker
  version older than `c26658e1-e7b6-4c4b-a9c2-f33bc1e08c29`: without the Worker part, such requests would get a 404.
- **The Worker decides.** The rule only looks for the words; `wantsMarkdown` reads the `q` values. Markdown when `text/markdown` is named and not ranked below
  HTML; else the HTML page, from the static files (binding `ASSETS`). `/_md/...` asked for without `text/markdown` is a 404. Unknown pages are a
  404 in markdown. The review page and `/training` have no markdown.
- **Headers.** `Vary: Accept` on both versions (`build.py`, `vary()`, for the HTML). The markdown takes the policy, referrer and indexing
  headers from the HTML page at the same address, so a change in `build.py` covers both. A successful page is kept for 60 s.
  A match listed in the index needs metadata with that exact `exported_at` before any score or robot numbers are shown.
  If unavailable, the page asks the reader to try again in a few minutes (503, `no-store`, `Retry-After: 120`).
  An unlisted match still gets a 404.
- **Cost.** One Worker request per markdown page. Inside it the Worker reads the data files as `/data/` does, through the same cache.
- **CPU.** The aim is under 10 ms a request. Parsing `index.json` alone took 10 to 20 ms on the Mac, so the big files are read as text and only the entries a page
  needs are cut out and parsed: 0.4 to 7 ms once warm, more on the first request of a new Worker instance. Measured on Cloudflare on 27 Dec 2026, over the first 59 requests after the rule was made (all of the Worker's): half took under 6.3 ms, one in ten over 10.4 ms, the slowest 21 ms, and none failed. This relies on how the exporter
  writes `index.json`, `season.json` and `season_matches.json`: without spaces, and with `match` first in a team's list, `season` first in a team's
  numbers and `matches` first in an event's. `tests/hosting/markdown.test.mjs` compares the cut parts with the whole files.
- **Test:** `node --test tests/hosting/*.test.mjs`, with `DASHBOARD_DATA=<folder>` where `data/dashboard` is not in the checkout (else the tests on real
  files are skipped).

## Search for Agents

Cloudflare's "Search for Agents" is on for `frcscout.app` (since 27 Dec 2026; the owner's decision the same day: leave it on). It crawls the public
pages into an AI Search index, every 24 hours by default, and answers searches at `/.well-known/search`. It also puts four `agent:` meta tags into every HTML
page, so the live pages differ from `public/` by those tags. `/review/` was not in the index on 27 Dec 2026 (17 pages). Usage falls under
Cloudflare's AI Search pricing. The switch is in the Cloudflare dashboard, on the domain's Overview page.

## Visitor numbers

Cloudflare Web Analytics, on since 2 January 2027 (the owner's choice). To see the numbers: Cloudflare dashboard, the account, **Web Analytics**, then the
site `frcscout.app` ([direct link](https://dash.cloudflare.com/?to=/:account/web-analytics)).

- **How it works:** Cloudflare adds its script to each HTML page on the way to a browser; it is not in our files. The security policy allows that
  one script (`ANALYTICS` in `dashboard/server.py`) and not the rest of its host. The address ends with a `/` because Cloudflare adds a version to it.
  The report goes to the page's own address, `/cdn-cgi/rum`, which Cloudflare answers before the Worker. So `connect-src` did not change.
- **What is measured:** page views, visits (a page view that comes from another site or from nowhere), the page's address and the one before it (the script leaves out what follows `?` or `#`),
  country, browser, system, kind of device, and how fast the page loaded. It counts visits, not persons.
- **Page changes inside the app are counted**, also where the browser loads nothing anew (tried on 2 January 2027 with a click, a tab and the Queue page, in
  Chrome and with the two older ways the script falls back to). Two things to know: in Chrome each letter typed into the Queue page's search is one
  more view of `/queue` (the script does not report the letters; the browser's `Referer` header can carry them to Cloudflare, as with every request to the site), and going back may not be counted there.
- **Not counted:** visitors from the EU, the EEA, the UK and Switzerland (this site's setting in Web Analytics), browsers that block the script, the markdown pages, downloads and
  everything on `data.frcscout.app`, and the unlisted review page, whose policy leaves the script out (`review_csp()` in `build.py`).
- **Cookies:** none. [Cloudflare's documentation](https://developers.cloudflare.com/use-cases/performance/monitoring/) says that it measures without cookies
  and [does not collect or use visitors' personal data](https://developers.cloudflare.com/web-analytics/about/). The script of that day has no code for cookies or browser storage.
- `live_files.py` gets the pages without the script (Cloudflare adds it only for a browser's `Accept` header), so its comparison is unchanged.
  It checks both policies, the site's and the review page's, against the build's own `_headers`.
- To turn it off: switch the site off in Web Analytics. To close the policy again too, take out `ANALYTICS` in `dashboard/server.py`, its use in `review_csp()` and their tests.

## Publish data (after an export)

```sh
python3 dashboard/event_zips.py       # first: make the ZIP of every event that changed, and the list of ZIPs
python3 hosting/sync.py --dry-run     # check, and list what would be uploaded
python3 hosting/sync.py               # check, then upload new and changed files; index.json last
python3 hosting/sync.py --verify      # same, then fetch every file through the site and compare with data/dashboard
```

- **The data lives on the external disk.** Since 2026-12-18 `data/dashboard` (and `data/tba`) is a link to
  a folder on that disk (`ls -l data/dashboard` shows where). Before any sync, check the disk is mounted (`mount`).
  With it unplugged the folder looks missing, not empty, and `sync.py` stops with "index.json missing"; never re-run
  the exporter or `add_event.py` to "fix" that.
- Only `data/dashboard/**/*.json`, the robot photos `data/dashboard/library/<event>/<team>/*.jpg` and the ZIPs
  `data/dashboard/downloads/<event>.zip` are uploaded.
  The Worker serves a `.jpg` only at that depth under `library/`; a `.jpg` anywhere else is refused (404).
- **Photos.** Each one must be a plain JPEG with no metadata block (no EXIF, comment or other text) and no bytes after the
  end of the picture, even another end marker. A photo that fails this check
  stops the run like any other privacy hit. Photos go up first, 250 at a time through `wrangler r2 bulk put` (about
  200 a minute: 2,449 photos in 12 minutes), and the bucket's record is saved after every batch, so a run that stops
  can simply be started again. The sync also stops if a library file lists a photo that is missing or whose `?v=`
  does not match the file.
- **ZIPs.** An event's ZIP goes up in the same run as its matches: after them, then `downloads/index.json`, the two season files and
  `index.json`, so the page never offers a file that is not there. The pages use the season files only if they are the version `index.json` names,
  and a match's numbers only if its export time agrees, so never upload one of them without the others. The sync stops before anything is uploaded if an
  event has no ZIP, if a ZIP is older than its match files or is not the one the list names (run
  `dashboard/event_zips.py`), or if a ZIP holds anything but its event's match files as they are here, `field.json`
  and the fixed README: no second or hidden entry, no comment, no extra field, not one byte before, between or after
  the entries. With `--changed-only` a ZIP is opened when it or a file in it differs from the last upload.
- After a review pass on the photos (only library JSON changes, perhaps a few new photos):
  `python3 hosting/sync.py --changed-only --verify`.
- **Privacy check first.** Both publishers need a readable `.tba_key` with at least 16 characters after trimming
  whitespace, even for a dry run. They stop before contacting the bucket if they cannot check for the key.
  The check covers the file text and decoded JSON strings, including field names. It looks for The Blue Alliance key,
  email addresses, private and loopback IP addresses, MAC addresses and local paths. One hit stops the upload.
  `--check-only` runs just this check. `--show-matches` hides match details for any file that contains the key.
- `--verify` asks for each file the way the page does (`?v=` taken from the new index) and fails if the site
  serves anything else. To check a match file by hand, add its `?v=<exported_at>` from `index.json`: the same
  address without `?v=` is cached for 5 minutes, so it can show the previous export for that long after a sync.
  The page never asks for a match file without `?v=`.
- Nothing is deleted unless `--prune` is given (it lists the files and asks). It does not go with `--hold-unchecked`: what is held back would count as gone.
- `--hold-unchecked` leaves out matches where a team was named by software alone (automatic read, elimination,
  fill) or an alliance is flagged for a check, and uploads an index without them. Off by default: such matches are
  published; the dashboard gives those teams a small grey "A" mark in headings and tables.
  With matches held back, `season.json` and `season_matches.json` are left out too, also ones of an earlier build (they were built from every match), and the home page says
  the season numbers are not available. The photo library and the ZIPs are left out as well, for the same reason (ZIPs
  already in the bucket stay there).
- `season.json`, `season_matches.json` and `index.json` must be written together (`write_index()` does all three);
  the sync stops if either season file, `library/index.json` or `replay3d/team_types.json` is not the version the
  index names. A rebuild that changes nothing keeps the
  version, so the page keeps the copy it has; `--verify` reports that as ok ("same content and version").
- `--force` uploads everything again.
- `--changed-only` privacy-checks and verifies only the files that differ from the last upload (the bucket's own
  record, `_sync/manifest.json`), plus `index.json`. A one-match correction takes about half a minute this way; a
  full run reads and re-fetches everything (3.8 GB on 22 Dec 2026; about 25 minutes when it was 1.5 GB). Every file already in the bucket passed the
  check when it went up. Use the full run after a change to the check itself, or when in doubt.
- Every run says how much the site's own files will take, and warns above 8 GB. The warning is no reason to stop (see Cost below). `--dry-run` says it too.
- Files are read one at a time, so a run needs little memory although the data is about 11 GB with the ZIPs.
- `_sync/manifest_public.json` and `_sync/manifest.json`, both in the private bucket, record what was uploaded to each bucket (hashes); the Worker never serves names starting
  with `_`.
- The matches' files go up like the photos, 250 at a time through one `wrangler r2 bulk put`, with the same `wrangler login`
  and no token; the record is saved after every batch. At most about 200 files a minute, to stay under Cloudflare's API limit;
  measured on 24 Dec 2026 on a busy Mac: 3,500 files in 27 minutes, about 130 a minute, so 400 matches take six to seven minutes, their ZIPs not counted.
  When Cloudflare's own servers fail (500, 502, 503, 504 or "internal error"), the file is tried again after 10, 30, 60, 120 and 240 seconds, and a failed
  batch goes up file by file. Six failures of one file, more than an hour lost this way, or any other error (a 4xx) stops the run; started again, it skips what is recorded.
  With `--verify`, `index.json` goes up only after every other uploaded file was fetched through the site and is the same.
  `--changed-only --verify` then compares only what was left, so compare the earlier batches with the site too. Before 24 Dec 2026 every file was a wrangler of its own, 1.5 to 3 s each. The other files (lists, event files, ZIPs) still go up one by one, `index.json` last.

## Add a finished event from the batch PC

The all-events batch runs on the SteamOS PC and writes its exports to that PC's `data/dashboard`. To bring an event
to this Mac and publish it (only after the batch session says the event is finished; `FVS_PC` names the PC as in the ssh
settings, default `frc-pc`, and `FVS_PC_WAKE` a script that wakes it):

```sh
.venv/bin/python hosting/add_event.py 2026onwel 2026oncmp   # copy from the PC, event files, index
PYTHONPATH=src .venv/bin/python dashboard/team_avatars.py --fetch 2026onwel 2026oncmp   # optional, never within an event release (its upload check stops at icons): new or changed team icons, then sync.py
python3 dashboard/event_zips.py                             # the events' ZIPs for the Data page
python3 hosting/sync.py --dry-run                           # privacy check, list
python3 hosting/sync.py --verify                            # upload, then compare every file through the site
```

Then the homepage's counts and its team search list (since 24 Dec 2026 the hosting session does this itself):

1. After `add_event.py`, run `python3 dashboard/landing_bake.py`.
2. `git diff --stat` may show only `dashboard/index.html`, `dashboard/img/landing/teams.json` and `dashboard/sitemap.xml` (the
   list of public pages, which `landing_bake.py` also writes: commit it with the other two), and in `index.html` only the
   counts may differ. If anything else changed, for example the bars of the latest events, stop: the website session looks at it.
3. Run the page tests (`node --test tests/dashboard/*.test.mjs tests/hosting/*.test.mjs`), commit to main as "feat(dashboard):
   homepage counts with ...", and push: `git fetch` first, fast-forward only.
4. Release the pages after the data is live and verified, never before.

The event's row and the totals in the docs go on a branch, for the main session to merge.

- `--skip <match id>...` leaves those match folders uncopied (a match held for review, or a live export that must
  not be replaced by the PC's older copy). A skipped folder already on the Mac stays in the index; one that is not
  here stays out.
- `--from-dir <folder>...` takes the match folders from folders on this Mac instead of the PC, for example an
  experiment's export folder on the NAS (read only there). `--only <match id>...` limits either source to the named
  matches, so a folder that also holds matches not ready to publish can be used as it is: every named match must be
  found, on the PC or in exactly one folder. Everything is checked before the first file is copied. A match folder already in
  `data/dashboard` with different contents stops the run unless `--replace` is given. Used on 2026-12-14 for 25
  recovered Durham and Humber matches:
  `add_event.py 2026onosh 2026ontor --from-dir ".../runs/durham/dashboard" ".../runs/humber/dashboard" --only <25 ids>`.
- `add_event.py` copies only `<event>_<match>/frames.json` and `meta.json` (rsync over ssh, read only on the PC,
  about 2 MB a match), wakes the PC with the script `FVS_PC_WAKE` if it is asleep, and never matches another event's folders (`2026oncmp` does not
  pick up `2026oncmp1_*`).
- It then writes `data/dashboard/tba/<event>.json` on the Mac with the project's own Blue Alliance client (the key
  stays in `.tba_key` here; the PC has none, so its copy of that file has no teams, rankings or ratings) and rebuilds
  `index.json` with the project's `write_index()`, which lists every match folder in `data/dashboard`.
- It also works out the EPA ratings of every event on the site (`frc_vision_scout.epa`): it asks The Blue Alliance for
  the season's official results that `data/epa_results/` does not hold yet, then writes `data/dashboard/epa/`.
  `--no-epa` skips this; a failure is reported and does not stop the run. An event fetched while it was still being
  played, or on the day after, is asked for again at the next run; `python -m frc_vision_scout.epa fetch --year 2026 --refresh` asks for all again.
  `season.json` is built from `epa/`. The pages never ask for that folder, so `sync.py` passes over it.
- `data/dashboard/statbotics/` holds older answers from statbotics.io. Used only
  for a season without a file in `epa/`.
- The Mac's `data/dashboard` therefore has to keep every published match: `index.json` is built from the folders.
  At about 2 MB a match that is 26.2 GB for 13,173 matches (30 Dec 2026), and 5.6 GB of ZIPs beside them.
- Match files go up in batches, about 130 a minute: a 69-match event (138 files) in a minute or two.

## The processing queue

`/queue` shows which events are waiting to be processed. Its data, `/data/queue.json`, is made and uploaded every hour, apart from
everything else:

```sh
python3 hosting/put_queue.py path/to/queue.json      # or set FVS_QUEUE_FILE; --dry-run uploads nothing
```

- It compares `queue.json` and the unpacked contents of `br/queue.json` before writing either. It uploads only
  missing or different copies and never deletes. Exit 0 means online, 2 means refused and 1 means the upload,
  login or cache purge failed.
- It refuses a file that is invalid or fails the privacy check, one older than either copy online, and one with fewer than 100 events in the
  queue when the missing ones are not on the site either (a broken run). Events that go live leave the queue, so it may shrink to nothing.
- A browser keeps the file for 5 minutes. Cloudflare can keep it for an hour. With the purge token, every
  upload run clears both files, and the Worker's own copy for `/data/queue.json`, even if both files already match. After an interruption or failed purge,
  rerun the same command. A dry run writes nothing and leaves the cache alone.
- `sync.py` passes over it: a `queue.json` in `data/dashboard` is only for the local server, and the one online is never replaced or deleted.

The page of an event in the queue takes its teams, schedule, results and rankings from `/data/tba/<event>.json`, the same file a processed event has:

```sh
.venv/bin/python hosting/queue_events.py path/to/queue.json      # writes data/dashboard/tba/<event>.json; then sync.py
```

It uses The Blue Alliance's cached answers and asks only for what is missing. An event without teams or matches gets no file. These events are not in
`index.json`, so they are in no count. `add_event.py` replaces the file when the event goes live.

## Roll back

- **Site code:** `cd hosting && wrangler rollback` (previous version), or `wrangler versions list` and
  `wrangler rollback <version-id>`.
- **Match list:** each sync keeps the index it replaces as `_history/index.<time>.json` in the private bucket. To put one
  back: `wrangler r2 object get <private bucket>/_history/index.<time>.json --file old.json --remote`, then
  `wrangler r2 object put <public bucket>/index.json --file old.json --content-type application/json --cache-control "public, max-age=60, s-maxage=60" --remote`.
  The season files in the bucket are then newer than that index, so the pages show no season numbers until the next full publish.
- **Match files** are replaced in place (the exporter does not write hash-named files yet), so the bucket holds no
  older copy. Roll back by re-exporting from `data/out` and running `sync.py`.
- **Take the site offline:** `cd hosting && wrangler delete` removes the Worker and its address; the bucket and its
  data stay.

## Cost, alerts and the spend cap

The site's data was 13,173 matches in 29,614 files, 26,244 MB, on 2026-12-30, and about 31.9 GB with the events' ZIPs (the bucket also keeps
old index copies and some files the site does not list).
`python3 hosting/site_counts.py` prints today's. At 2.4 MB a match, ZIPs included, the site's own files alone are now over the 10 GB that R2 stores for free. That sets no limit for new events: one adds less than a cent a month. Inside the free allowances are 1 million writes and 10 million reads a month; static assets are free. Every `/data/` request runs the Worker.
Measured on the live site on 2026-12-28, with 48 events: a first visit to a match page makes 6 (index, field, that event's results
file, the match's two files and the 3D view's team types) and each later match in the same event makes 2. The homepage makes 1, and a few
more on the way down the page. The event list makes 51, the Data page 53 and a team page about 50 and one for each match it draws: these load every
event's results file, so every new event adds one. A browser keeps the files it has, so later pages of the same visit ask for few of them again.

- **Budget alerts** (email only, they do not stop anything): Cloudflare dashboard,
  Manage Account, Billing, Billable Usage.
- **Spend cap:** Manage Account, Billing, Spend limits can put a hard cap on Workers. R2 has no hard cap; the
  alerts are its only control.
- **Room for downloads** (Data page): an event's ZIP is one request, and the page's script makes one more for the list. One file at a time an event is up to about 300 requests, the season about 8,750. ZIPs are not cached (see Caching), so each one is also one R2 read; 10 million a month are free.
- **Caching at the edge does not lower the count.** Cloudflare counts a request answered from a Worker's cache like one
  that runs the Worker. Fewer requests need fewer files (which is what the ZIPs do), or a way around the Worker.

## Review page and comments API

An unlisted page, `/review/`, for going
through the bumper-reader-against-visual-matcher comparison videos with comments and verdicts per match. Not linked
from the site, and the only page that sends `noindex` (`headers()` in `build.py`). `robots.txt` does not name it: that file
is public, and a crawler told to stay away would never see the `noindex`.

- **Page:** `build.py` copies the `.html`, `.js`, `.json` and `.css` files at the top of
  `experiments/synthetic/review/` into `public/review/` once `REVIEW_PAGE_LIVE = True` in `build.py`; until then
  `/review/` is a one-line placeholder. The page plays its videos straight from the public clips bucket
  (`https://pub-5a2d113b61cf4af8a34edaa1f81f73a3.r2.dev`); the videos are never in the data bucket.
- **Policy:** `/review/*` gets the site's Content-Security-Policy with that one host added to `media-src`, and
  the visitor counter taken out of `script-src`, nothing else changed (`build.py`, `review_csp()`; `_headers` drops the site policy for these paths with `!` and
  sets this one). Every other path keeps the site policy exactly. No inline scripts on the page either.
- **API:** `/review/api/*` runs the Worker (`src/review_api.js`). Storage is the D1 database `frc-review-notes`
  (binding `REVIEW_DB`, schema in `migrations/`), not KV and not the data bucket, so `sync.py` never sees it.
- **Key:** every request, of any method, needs `Authorization: Bearer <key>`, compared in constant time with the
  Worker secret `REVIEW_KEY`; otherwise 401 and nothing else. The page takes the key once from the address's
  fragment (`#k=...`, never sent to the server), keeps it on the device and drops it from the address bar. The only
  copy on the Mac is `.review_key` at the project root (git-ignored, mode 600). Never print it, never put it in a
  query string, a path, a log or a message. To change it: write a new one to `.review_key`, then
  `npx wrangler secret put REVIEW_KEY < ../.review_key` (from `hosting/`), and give the owner the new link.
- **Read comments back:** `python3 hosting/review_comments.py list` (`--match <key>`, `--all` for deleted ones too,
  `--json`). It reads the key itself and never prints it. Or, without the key:
  `npx wrangler d1 execute frc-review-notes --remote --command "SELECT record FROM notes WHERE deleted_at IS NULL"`.

| Request | Answer |
|---|---|
| `GET /review/api/notes` | 200 `{"records": [...]}`, live records, oldest first. `?all=1` adds deleted ones, each with `"_server": {created_at, updated_at, deleted_at}`. |
| `POST /review/api/notes`, body one record | 200 `{"record": {...}}`, the record as stored. Saves by `id`: a new id adds a record, a known id replaces it (and brings back a deleted one). |
| `DELETE /review/api/notes/<id>` | 204. Marks the record deleted (`deleted_at`); the row stays. 404 if there is no live record with that id. |

A record is one JSON object with only these fields: `id` (required; letters, digits, `_:.-`, up to 120),
`kind` (required; `comment` or `verdict`), `match_key` (required; letters, digits, `_`, up to 64), `video`
(file name or null), `stretch` (integer or null), `stretch_frames` (`"<f0>-<f1>"` or null), `stretch_robot` (text up
to 120, or null), `verdict` (`bumper`, `visual`, `both_wrong`, `unsure` or null), `text` (up to 4,000 characters; no
control characters but tab and newline), `time_s` (number or null), `frame` (integer or null), `created`, `updated`
(UTC times like `2026-12-19T13:00:00.000Z`). Refused: any other field or type (400), a body that is not
`application/json` (415) or over 16 KB (413), a request that says it is from another site (403). The store takes
5,000 records, deleted ones included, and 100,000 history rows; past that a new record gets 507 (changing an
existing one still works). Every save and delete is also appended to the `history` table.

## Not done / to know


- To put a login in front of the site later: Cloudflare Zero Trust, Access, add an application for
  `frcscout.app`.

## Files

```
hosting/wrangler.jsonc   Worker name, address, assets folder, bucket binding, logs
hosting/src/worker.js    serves /data/* from the bucket: other-site refusal, cache, lifetimes, ZIPs (tests/hosting/)
hosting/src/markdown.js  the pages as markdown for requests that ask for it (/_md/*, tests/hosting/)
hosting/src/review_api.js  the review page's comments API (/review/api/*): key check, record checks, D1
hosting/migrations/      D1 schema of the review comments (frc-review-notes)
hosting/review_comments.py  read the review comments back (reads ../.review_key, never prints it)
hosting/build.py         dashboard/ -> public/ (allowlist) and public/_headers
hosting/sync.py          privacy check and upload of data/dashboard/ (tests/test_hosting_sync.py)
hosting/put_queue.py     upload the processing queue, /data/queue.json, every hour (tests/test_hosting_queue.py)
hosting/queue_events.py  results files of the events in the queue
hosting/add_event.py     copy a finished event from the batch PC (or named matches from a folder), write its event file, rebuild the index
hosting/public/          build output (generated; do not edit)
```
