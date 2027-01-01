// Serves the dashboard's match data, /data/*, from two R2 buckets on the site's own hostname: JSON files, and
// the robot photos of the "Training data" page (JPEGs, only under library/<event>/<team>/), and the Data page's ZIP of
// each event (only downloads/<event>.zip).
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
//   - Responses are kept in Cloudflare's cache (Cache API), so R2 is read only when the cache at that location does
//     not have the file. Lifetimes: index.json 60 s; a URL with ?v=<export time> names one export of a file and is
//     kept for a year; anything else 5 minutes (queue.json, the processing queue, too: it is new every hour and has no version).

import { API_PREFIX, reviewApi } from "./review_api.js";
import { MD_PREFIX, markdownPage } from "./markdown.js";

// The JSON files served: the site's own, each kind named, and nothing else. The bucket also holds things that are not the
// site's (the video downloader's, under frc-<year>/), so a name that merely ends in .json is not enough. A new kind of file
// goes in here and in hosting/sync.py, which refuses to upload what this does not serve.
const KEY_RE = /^(?:(?:index|field|season|season_matches|queue)\.json|\d{4}[a-z0-9]{2,12}_[a-z0-9]+\/(?:meta|frames)\.json|(?:tba|statbotics|library)\/\d{4}[a-z0-9]{2,12}\.json|statbotics\/season_\d{4}\.json|library\/index\.json|replay3d\/team_types\.json|downloads\/index\.json|lists\/(?:seasons|season-202[4-7])\.json)$/;
// files served that are not JSON: library/<event>/<team>/<name>.jpg (robot photos, #/training)
const PHOTO_RE = /^library\/[A-Za-z0-9][A-Za-z0-9_-]*\/[A-Za-z0-9][A-Za-z0-9_-]*\/[A-Za-z0-9][A-Za-z0-9_.-]*\.jpg$/;
// the Data page's downloads: downloads/<event>.zip, at that depth only (downloads/index.json lists them)
const ZIP_RE = /^downloads\/\d{4}[a-z0-9]{2,12}\.zip$/;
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
  headers.set("Cache-Control", stored.status === 200 ? lifetime : CC_MISSING);
  headers.set("X-Data-Source", source); // "cache" or "r2"
  if (stored.status === 200 && notModified(request, headers.get("ETag"))) {
    headers.delete("Content-Length");
    return new Response(null, { status: 304, headers });
  }
  return new Response(request.method === "HEAD" ? null : stored.body, { status: stored.status, headers });
}

// A ZIP goes straight from the bucket to the visitor, without the Cache API: putting a copy in the cache while a slow
// visitor downloads would hold up to 68 MB in this Worker's memory, which has 128 MB for all requests it is serving.
async function sendZip(request, env, key, lifetime) {
  const head = request.method === "HEAD";
  const object = await fromBucket(env, key, head ? "head" : "get");
  if (!object) return finish(request, plain(404, "Not found"), "r2", lifetime);
  const headers = new Headers({
    "Content-Type": "application/zip",
    "Content-Length": String(object.size),
    "ETag": object.httpEtag,
    "Last-Modified": object.uploaded.toUTCString(),
  });
  return finish(request, new Response(head ? null : object.body, { status: 200, headers }), "r2", lifetime);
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
    if (!(KEY_RE.test(key) || photo || zip) || key.includes("..")) return plain(404, "Not found");

    const version = url.searchParams.get("v");
    if (version !== null && !VERSION_RE.test(version)) return plain(400, "Bad version");

    if (zip) return sendZip(request, env, key, version ? CC_VERSIONED : CC_OTHER);

    // one cache entry per file and version; any other query parameter is ignored
    const cacheUrl = `${url.origin}${PREFIX}${key}${version ? `?v=${encodeURIComponent(version)}` : ""}`;
    const cacheKey = new Request(cacheUrl, { method: "GET" });
    const cache = caches.default;

    const lifetime = key === "index.json" || key === "lists/seasons.json" ? CC_INDEX : version ? CC_VERSIONED : CC_OTHER;

    const hit = await cache.match(cacheKey);
    if (hit) return finish(request, hit, "cache", lifetime);

    const object = await fromBucket(env, key);
    if (!object) {
      const missing = plain(404, "Not found", { "Cache-Control": CC_MISSING });
      ctx.waitUntil(cache.put(cacheKey, missing.clone()));
      return finish(request, missing, "r2", lifetime);
    }
    const headers = new Headers({
      // a photo is always image/jpeg and nothing else ever is, whatever type was stored with the object
      "Content-Type": photo ? "image/jpeg" : (object.httpMetadata && object.httpMetadata.contentType) || "application/json",
      "ETag": object.httpEtag,
      "Last-Modified": object.uploaded.toUTCString(),
      "Cache-Control": lifetime,
    });
    const fresh = new Response(object.body, { status: 200, headers });
    ctx.waitUntil(cache.put(cacheKey, fresh.clone()));
    return finish(request, fresh, "r2", lifetime);
  },
};
