---
name: deploy
description: Put a new version of the website's page code online at frcscout.app, in the right order with new data, compare the live files and headers, check at phone width, and roll back if it is wrong. Use when asked to "deploy", "release the site", "put this page change live", "ship it", "update frcscout.app", "roll back the site", or "which goes first, data or pages".
---

# Deploy the site

**This skill:** page code and the Worker (`dashboard/`, `hosting/src/`, `replay3d/`), the order when data changes too, and rollback.
**The data** (new events, corrected matches, season files): the [`publish-site`](../publish-site/SKILL.md) skill. Making the change: `dashboard-dev`.
Reference: `hosting/README.md` ("Deploy the site", "Caching", "Roll back").

## Before you start

**Three places you need.** Two of them are private, so they are not written here:

| | Where to look | Not found |
|---|---|---|
| `LOCK`, the release lock's folder | the release notes in the project's private work folder; else ask the session that coordinates the releases | **do not release.** A lock of your own protects nobody |
| `LIVE`, the commit that is live | the last release in the check log or the last report; else `git log --oneline -5 origin/main -- dashboard hosting replay3d` | prove it, see below |
| `OLD`, the public folder of the last live build | beside the last release's notes | build it again, see below |

```sh
hosting/clean_copy.sh $LIVE <new folder> && (cd <new folder>/hosting && python3 build.py)       # OLD=<new folder>/hosting/public
python3 hosting/live_files.py <new folder>/hosting/public                                       # 0 differences: this commit is the live one. Otherwise try the one before
```

This sees pages and headers, not the Worker's own code: when `git log $LIVE..<commit> -- hosting/src hosting/wrangler.jsonc` is not empty, the Worker changes too. No commit gives 0 differences: somebody has deployed something that is not on `main`. Stop and say so.

- **One release at a time, data or pages.** Two that started in the same minute on 1 January 2027 both had to be undone. Take the lock with one step that fails if it is taken (`mkdir "$LOCK"`), never "look, then
  create". If it is taken, wait; never stop or help along another agent's release. Free it at the end (`rmdir "$LOCK"`), also after a failure.
- An interrupted release: find out how far it got (its log, `git log`, `wrangler versions list`, the live `index.json`) before anything is started again.
- Only code that is committed and on `main` goes live. **A major change needs `independent-review` first: one that changes results, names, counts, limits, the release tools, the Worker or the security headers.** Everything else,
  such as a line of text or a colour on a page, needs the tests and a look at the page (step 4), no review.

## What needs the owner's yes, every time

- The security headers and the Content-Security-Policy (`CSP` in `dashboard/server.py`, `hosting/build.py`), and any new outside host for scripts, styles or data.
- Cloudflare's zone settings: cache rules, redirect and rewrite rules, DNS, who may crawl the site.
- Deleting anything: no `sync.py --prune`, no `wrangler r2 object delete`, no `wrangler delete`.
- Anything that costs money or changes the plan.

Other finished changes need no question (owner, December 2026): show a picture of a visible change, release it by itself, report afterwards. Do not collect changes for one big release.

## 1. Which order

| Changed | Order |
|---|---|
| Page code only | steps 2 to 5 |
| Data only | `publish-site`, and its last step for the homepage |
| New or changed data, and pages that show it | data first, live and checked; then the pages |
| A Worker, cache or reader change that the new data needs | pages and Worker first, working with the old data too; then the data |

If neither order works for a visitor in between, the page has to read both forms first. Build that.

## 2. Test and build from a clean copy

```sh
git fetch origin && git log --oneline $LIVE..<commit>          # exactly what goes out; nobody else's half-done work
hosting/clean_copy.sh <commit> <new folder> && cd <new folder>          # the commit with its replay submodule
node --test tests/dashboard/*.test.mjs tests/hosting/*.test.mjs
python -m pytest -q tests/test_hosting_build.py tests/test_hosting_sync.py tests/test_event_zips.py
cd hosting && python3 build.py                                          # writes hosting/public
diff -rq $OLD public                                                     # only files you expect (diff then ends with code 1: that is no error)
wrangler deploy --dry-run
```

- Build only from the clean copy: a working folder holds other people's changes. The copy has no `.venv` and no `data/`: `python` is the main checkout's `.venv/bin/python` with its full path; `node` and `brotli` must be on the `PATH`.
- `diff` names a file you did not mean to change: stop and find out why. Keep each live build's `public` folder and its commit for the next comparison.
- `build.py` stops when a script imports a host that the policy does not allow, or the submodule is empty. Do not widen the policy to get past it.

## 3. Deploy

```sh
wrangler versions list        # note the version that is live now: the way back
wrangler deploy               # from hosting/ of the clean copy; runs build.py again
```

## 4. Check the live site

```sh
sleep 25; python3 hosting/live_files.py hosting/public        # in the clean copy's first folder: every file and the headers, twice; 0 differences
```

Differences in the first minute can be two data centres: run it once more. Then `curl -sI https://<old address>/` (the second `pattern` in `hosting/wrangler.jsonc`) answers 308 to the main address.

In the browser, **at 375 px first**, then once at desktop width, without errors in the console:

- `/`: the clip plays, the counts are those of the data; an old link such as `/#/events` lands on the events page;
- the page you changed, with a full example, a poor one (missing numbers) and an empty one;
- one match page: video, score strip and field in the first screen, 3D view or its fallback; units are ft and ft/s; no sideways scrolling;
- `/match/<id>/auto` opened directly and reloaded; `/eventsx` is a 404; `/queue` opens.

## 5. Roll back

If something is wrong for visitors, go back first and look for the cause afterwards.

- **Pages and Worker:** `cd hosting && wrangler rollback` (or with the version noted in step 3), then step 4 again with the old `public` folder. Keep the Worker's cache generation (`hosting/README.md`, "Releasing the corrected matches").
- **Data:** `publish-site`, "Undo".
- If the new pages need the new data, take both back, pages first.

## Watch for

- **Two releases at once** (1 January 2027): each builds on the state before the other.
- **A deploy from a working folder** takes unfinished changes along: hence the clean copy.
- **Live pages "differ":** Cloudflare adds its own lines to every HTML page. `live_files.py` knows them; a plain `diff` does not.
- **The homepage's counts in front of the data:** `landing_bake.py` goes out after the event is live, never before.

## Report

Commit and version now live, and the one before; what a visitor sees differently (with a picture); tests and the comparison with the last build; the `live_files.py` line; what was looked at, at which width; anything
held back for the owner. Add the change to the docs in the same work (`docs/keeping-docs-current.md`).
