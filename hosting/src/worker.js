// Serves the dashboard's match data, /data/*, from two R2 buckets on the site's own hostname: JSON files, and
// the robot photos of the "Training data" page (JPEGs, only under library/<event>/<team>/), and the Data page's ZIP of
// each event (only downloads/<event>.zip). Also the simulated matches' videos as downloads (/data/videos/), from the public clip bucket.
//
// Everything else on the site is a static asset and never reaches this code (wrangler.jsonc: assets.run_worker_first
// lists only /data/*, /review/api/* and /_md/*). The match data is also public at https://data.frcscout.app/; the photos are only here.
// /review/api/* is the review page's comments API, in review_api.js; it never touches the bucket.
// /_md/* is the markdown version of the pages, in markdown.js: only requests that ask for text/markdown get there.
//
//   - Same origin as the page, and no Access-Control-* headers, so another website's scripts cannot read the data.
//   - A request that says it comes from another site (Sec-Fetch-Site, Origin or Referer) is refused with 403.
//     That stops other websites and hotlinks. It does not stop someone fetching the URL directly (curl, or typing
//     it in the address bar): only a login in front of the site (Cloudflare Access) would.
//   - The Cache API keeps index.json for 60 s, a verified ?v= for a year, other files for 5 minutes.

import { API_PREFIX, reviewApi } from "./review_api.js";
import { MD_PREFIX, markdownPage } from "./markdown.js";

// The JSON files served: the site's own, each kind named, and nothing else. The bucket also holds things that are not the
// site's (the video downloader's, under frc-<year>/), so a name that merely ends in .json is not enough. A new kind of file
// goes in here and in hosting/sync.py, which refuses to upload what this does not serve.
const KEY_RE = /^(?:(?:index|field|season|season_matches|queue)\.json|\d{4}[a-z0-9]{2,12}_[a-z0-9]+\/(?:meta|frames)\.json|(?:tba|statbotics|library)\/\d{4}[a-z0-9]{2,12}\.json|statbotics\/season_\d{4}\.json|library\/index\.json|replay3d\/team_types\.json|downloads\/index\.json|lists\/(?:seasons|season-202[4-7]|teams-202[457])\.json)$/;
// files served that are not JSON: library/<event>/<team>/<name>.jpg (robot photos, #/training)
const PHOTO_RE = /^library\/[A-Za-z0-9][A-Za-z0-9_-]*\/[A-Za-z0-9][A-Za-z0-9_-]*\/[A-Za-z0-9][A-Za-z0-9_.-]*\.jpg$/;
// the Data page's downloads: downloads/<event>.zip, at that depth only (downloads/index.json lists them)
const ZIP_RE = /^downloads\/\d{4}[a-z0-9]{2,12}\.zip$/;
// the simulated matches' videos, /data/videos/<file>: on the public clip bucket, where a browser plays them; from here it saves them
const VIDEO_RE = /^videos\/(sim_\d{4}[a-z0-9]{2,12}_[a-z0-9]+_[a-z0-9]+_broadcast_1080p\.mp4)$/;
const VERSION_RE = /^[A-Za-z0-9][A-Za-z0-9:.+_-]{0,63}$/; // an export time, e.g. 2026-12-04T21:08:51+00:00
const PREFIX = "/data/";
// Only in the private bucket (DATA). Everything else is in the public one, https://data.frcscout.app/<key>; DATA still has
// what was there before 30 Dec 2026, and answers for a file the public bucket does not have.
const PRIVATE_RE = /^(?:library|statbotics)\//;

async function fromBucket(env, key, method = "get") {
  const found = PRIVATE_RE.test(key) ? null : await env.PUBLIC[method](key);
  return found || env.DATA[method](key);
}

const CC_INDEX = "public, max-age=60";
const CC_VERSIONED = "public, max-age=31536000, immutable";
const CC_OTHER = "public, max-age=300";
const CC_MISSING = "public, max-age=60";

// Only the leading fields written by the exporters. A nested version (e.g. a ZIP in downloads/index.json)
// cannot vouch for the file. frames.json has no export time of its own.
const EXPORT = /^\s*\{\s*(?:"id"\s*:\s*"[^"\\]*"\s*,\s*)?"exported_at"\s*:\s*"([^"\\]*)"\s*[,}]/;
const BUILD = /^\s*\{\s*(?:"event"\s*:\s*"[^"\\]*"\s*,\s*)?(?:"generated_at"\s*:\s*"[^"\\]*"\s*,\s*)?"version"\s*:\s*"([^"\\]*)"\s*[,}]/;
function versionPattern(key) {
  if (key.endsWith("/meta.json")) return EXPORT;
  return /^(?:season(?:_matches)?|library\/[^/]+|replay3d\/team_types)\.json$/.test(key) ? BUILD : null;
}

async function versionOf(response, pattern) {
  if (!response.body) return;
  const reader = response.clone().body.getReader(), head = new Uint8Array(256);
  let n = 0;
  try {
    while (n < head.length) {
      const { done, value } = await reader.read();
      if (done) break;
      const part = value.subarray(0, head.length - n);
      head.set(part, n);
      n += part.length;
    }
  } finally {
    reader.cancel(); // the other branch still has to go to the visitor
  }
  return pattern.exec(new TextDecoder().decode(head.subarray(0, n)))?.[1];
}

// on every answer from this Worker; deliberately no Access-Control-* header anywhere
const BASE_HEADERS = {
  "X-Content-Type-Options": "nosniff",
  "Cross-Origin-Resource-Policy": "same-origin",
  "X-Robots-Tag": "noindex",
};

function plain(status, text, extra = {}) {
  return new Response(text + "\n", {
    status,
    headers: { ...BASE_HEADERS, "Content-Type": "text/plain; charset=utf-8", "Cache-Control": "no-store", ...extra },
  });
}

// why the request counts as coming from another site, or null
function otherSite(request, origin) {
  const site = request.headers.get("Sec-Fetch-Site");
  // browsers send: same-origin (the dashboard), none (typed address or bookmark), same-site, cross-site
  if (site && site !== "same-origin" && site !== "none") return `Sec-Fetch-Site is ${site}`;
  const from = request.headers.get("Origin");
  if (from && from !== origin) return "Origin is another site";
  const referer = request.headers.get("Referer");
  if (referer) {
    let refOrigin = null;
    try { refOrigin = new URL(referer).origin; } catch { /* not a URL */ }
    if (refOrigin !== origin) return "Referer is another site";
  }
  return null;
}

const bareTag = (t) => t.trim().replace(/^W\//, "");
function notModified(request, etag) {
  const inm = request.headers.get("If-None-Match");
  if (!inm || !etag) return false;
  return inm.trim() === "*" || inm.split(",").some((t) => bareTag(t) === bareTag(etag));
}

// the answer to send: a cached or fresh 200 turned into 304 / HEAD as the request asks, marked with where it came from
function finish(request, stored, source, lifetime) {
  const headers = new Headers(stored.headers);
  for (const [k, v] of Object.entries(BASE_HEADERS)) headers.set(k, v);
  // restated on every answer: the zone's "Browser Cache TTL" setting (4 hours by default) otherwise replaces a
  // shorter max-age on answers that come out of the cache
  headers.set("Cache-Control", stored.status === 404 ? CC_MISSING : lifetime);
  headers.set("X-Data-Source", source); // "cache" or "r2"
  if (stored.status === 200 && notModified(request, headers.get("ETag"))) {
    headers.delete("Content-Length");
    return new Response(null, { status: 304, headers });
  }
  return new Response(request.method === "HEAD" ? null : stored.body, { status: stored.status, headers });
}

// A ZIP goes straight from the bucket to the visitor, without the Cache API: putting a copy in the cache while a slow
// visitor downloads would hold up to 68 MB in this Worker's memory, which has 128 MB for all requests it is serving.
async function sendZip(request, env, key) {
  const head = request.method === "HEAD";
  const object = await fromBucket(env, key, head ? "head" : "get");
  if (!object) return finish(request, plain(404, "Not found"), "r2", CC_MISSING);
  const headers = new Headers({
    "Content-Type": "application/zip",
    "Content-Length": String(object.size),
    "ETag": object.httpEtag,
    "Last-Modified": object.uploaded.toUTCString(),
  });
  return finish(request, new Response(head ? null : object.body, { status: 200, headers }), "r2", CC_OTHER);
}

// Whole, or from where a download was broken off (Range). Like a ZIP never through the Cache API.
async function sendVideo(request, env, name) {
  const head = request.method === "HEAD", found = await env.VIDEOS.head(name);
  if (!found) return finish(request, plain(404, "Not found"), "r2", CC_MISSING);
  const size = found.size, same = request.headers.get("If-Range"), asked = !head && (!same || same === found.httpEtag) && /^bytes=(\d+)-(\d*)$/.exec(request.headers.get("Range") || "");
  const from = asked ? +asked[1] : 0, to = asked && asked[2] ? Math.min(+asked[2], size - 1) : size - 1;
  if (asked && from > to) return plain(416, "No such part", { "Content-Range": `bytes */${size}` });
  const headers = new Headers({
    "Content-Type": "video/mp4",
    "Content-Disposition": `attachment; filename="${name}"`,
    "Content-Length": String(to - from + 1),
    "Accept-Ranges": "bytes",
    "ETag": found.httpEtag,
    "Last-Modified": found.uploaded.toUTCString(),
  });
  if (asked) headers.set("Content-Range", `bytes ${from}-${to}/${size}`);
  if (head || notModified(request, found.httpEtag)) return finish(request, new Response(null, { status: 200, headers }), "r2", CC_OTHER);
  const object = await env.VIDEOS.get(name, asked ? { range: { offset: from, length: to - from + 1 } } : {});
  if (!object) return finish(request, plain(404, "Not found"), "r2", CC_MISSING);
  return finish(request, new Response(object.body, { status: asked ? 206 : 200, headers }), "r2", CC_OTHER);
}

export default {
  async fetch(request, env, ctx) {
    const url = new URL(request.url);
    if (url.pathname.startsWith(API_PREFIX)) return reviewApi(request, env);
    if (url.pathname.startsWith(`${MD_PREFIX}/`)) return markdownPage(request, env, (r) => this.fetch(r, env, ctx));
    if (!url.pathname.startsWith(PREFIX)) return plain(404, "Not found");
    if (request.method !== "GET" && request.method !== "HEAD") return plain(405, "Method not allowed", { Allow: "GET, HEAD" });

    const why = otherSite(request, url.origin);
    if (why) return plain(403, `This data is served only to the dashboard at ${url.origin}/ (${why}).`);

    let key;
    try { key = decodeURIComponent(url.pathname.slice(PREFIX.length)); } catch { return plain(400, "Bad path"); }
    const photo = PHOTO_RE.test(key);
    const zip = ZIP_RE.test(key);
    const video = VIDEO_RE.exec(key);
    if (video) return sendVideo(request, env, video[1]);
    if (!(KEY_RE.test(key) || photo || zip) || key.includes("..")) return plain(404, "Not found");

    const version = url.searchParams.get("v");
    if (version !== null && !VERSION_RE.test(version)) return plain(400, "Bad version");

    if (zip) return sendZip(request, env, key);

    // A new internal path leaves all copies kept before version checks out of reach, at every location.
    const cacheUrl = `${url.origin}${PREFIX}v2/${key}${version ? `?v=${encodeURIComponent(version)}` : ""}`;
    const cacheKey = new Request(cacheUrl, { method: "GET" });
    const cache = caches.default;

    const pattern = version && versionPattern(key);
    let lifetime = key === "index.json" || key === "lists/seasons.json" ? CC_INDEX : CC_OTHER;

    const hit = await cache.match(cacheKey);
    if (hit) {
      if (!pattern) return finish(request, hit, "cache", lifetime);
      if (hit.status === 200 && await versionOf(hit, pattern) === version) return finish(request, hit, "cache", CC_VERSIONED);
      hit.body?.cancel(); // stale or missing: go straight to the bucket once
    }

    const object = await fromBucket(env, key);
    if (!object) {
      const missing = plain(404, "Not found", { "Cache-Control": CC_MISSING });
      if (!pattern) ctx.waitUntil(cache.put(cacheKey, missing.clone()));
      return finish(request, missing, "r2", lifetime);
    }
    const headers = new Headers({
      // a photo is always image/jpeg and nothing else ever is, whatever type was stored with the object
      "Content-Type": photo ? "image/jpeg" : (object.httpMetadata && object.httpMetadata.contentType) || "application/json",
      "ETag": object.httpEtag,
      "Last-Modified": object.uploaded.toUTCString(),
    });
    const fresh = new Response(object.body, { status: 200, headers });
    if (pattern) {
      const actual = await versionOf(fresh, pattern);
      if (actual === undefined) return finish(request, fresh, "r2", CC_OTHER);
      if (actual !== version) {
        fresh.body.cancel();
        return finish(request, plain(503, "This file is being updated. Try again in a few minutes.", { "Retry-After": "120" }), "r2", "no-store");
      }
      lifetime = CC_VERSIONED;
    }
    fresh.headers.set("Cache-Control", lifetime);
    ctx.waitUntil(cache.put(cacheKey, fresh.clone()));
    return finish(request, fresh, "r2", lifetime);
  },
};
