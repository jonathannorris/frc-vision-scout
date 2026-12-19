// The comments API of the unlisted review page (/review/): GET list, POST save, DELETE by id, under /review/api/.
// See README.md, "Review page and comments API". Records live in the D1 database frc-review-notes (binding REVIEW_DB).
//
//   - Every request, of any method, must carry `Authorization: Bearer <key>`; the key is compared in constant time
//     with the Worker secret REVIEW_KEY. Without it the answer is 401 and nothing else.
//   - Same origin only, like /data/: no Access-Control-* headers, and a request that says it comes from another site
//     is refused.
//   - Only the expected JSON is accepted: known fields, each checked for type and size; anything else is 400.
//   - DELETE never removes a row: it sets deleted_at. Every save and delete is also appended to the history table.
//   - Caps: body 16 KB, text 4,000 characters, 5,000 records (deleted ones included), 100,000 history rows.

export const API_PREFIX = "/review/api/";
const NOTES = API_PREFIX + "notes";

const MAX_BODY = 16 * 1024;
const MAX_TEXT = 4000;
const MAX_RECORDS = 5000;
const MAX_HISTORY = 100000;

const HEADERS = {
  "Content-Type": "application/json; charset=utf-8",
  "Cache-Control": "no-store",
  "X-Content-Type-Options": "nosniff",
  "Cross-Origin-Resource-Policy": "same-origin",
  "X-Robots-Tag": "noindex",
};

function json(status, body, extra = {}) {
  return new Response(body === null ? null : JSON.stringify(body) + "\n", { status, headers: { ...HEADERS, ...extra } });
}
const fail = (status, error, extra) => json(status, { error }, extra);

// the key from the request, compared with the secret in constant time (both hashed first, so lengths always match)
async function keyOk(request, env) {
  const secret = env.REVIEW_KEY;
  if (typeof secret !== "string" || secret.length < 32) return false; // not set up: nobody gets in
  const m = /^Bearer ([\x21-\x7e]{1,512})$/.exec(request.headers.get("Authorization") || "");
  const given = m ? m[1] : "";
  const enc = new TextEncoder();
  const [a, b] = await Promise.all([
    crypto.subtle.digest("SHA-256", enc.encode(given)),
    crypto.subtle.digest("SHA-256", enc.encode(secret)),
  ]);
  return crypto.subtle.timingSafeEqual(a, b) && m !== null;
}

// ---- the record ------------------------------------------------------------------------------------------------
const ISO_RE = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?Z$/;
const nullable = (check) => (v) => v === null || check(v);
const str = (re) => (v) => typeof v === "string" && re.test(v);
const int = (lo, hi) => (v) => Number.isInteger(v) && v >= lo && v <= hi;
const num = (lo, hi) => (v) => typeof v === "number" && Number.isFinite(v) && v >= lo && v <= hi;
const oneOf = (...xs) => (v) => xs.includes(v);
// text a person typed: any characters but control ones other than tab and newline
const typed = (max) => (v) => typeof v === "string" && v.length <= max && !/[\x00-\x08\x0b-\x1f\x7f]/.test(v);

const FIELDS = {
  id: str(/^[A-Za-z0-9_:.-]{1,120}$/),
  kind: oneOf("comment", "verdict"),
  match_key: str(/^[A-Za-z0-9_]{1,64}$/),
  video: nullable(str(/^[A-Za-z0-9_.-]{1,160}$/)),
  stretch: nullable(int(0, 100000)),
  stretch_frames: nullable(str(/^\d{1,7}-\d{1,7}$/)),
  stretch_robot: nullable(typed(120)),
  verdict: nullable(oneOf("bumper", "visual", "both_wrong", "unsure")),
  text: typed(MAX_TEXT),
  time_s: nullable(num(0, 100000)),
  frame: nullable(int(0, 10000000)),
  created: str(ISO_RE),
  updated: str(ISO_RE),
};
const REQUIRED = ["id", "kind", "match_key"];

// the record as stored, or a reason it is refused
function checkRecord(rec) {
  if (rec === null || typeof rec !== "object" || Array.isArray(rec)) return [null, "body must be one JSON object"];
  for (const k of Object.keys(rec)) {
    if (!Object.hasOwn(FIELDS, k)) return [null, `unknown field: ${k.slice(0, 40)}`];
    if (!FIELDS[k](rec[k])) return [null, `bad value for ${k}`];
  }
  for (const k of REQUIRED) if (!Object.hasOwn(rec, k)) return [null, `missing field: ${k}`];
  // same field order every time, whatever order the page sent
  const out = {};
  for (const k of Object.keys(FIELDS)) if (Object.hasOwn(rec, k)) out[k] = rec[k];
  return [out, null];
}

async function readBody(request) {
  const type = (request.headers.get("Content-Type") || "").split(";")[0].trim().toLowerCase();
  if (type !== "application/json") return [null, fail(415, "Content-Type must be application/json")];
  const declared = Number(request.headers.get("Content-Length") || "0");
  if (declared > MAX_BODY) return [null, fail(413, `body over ${MAX_BODY} bytes`)];
  // read at most MAX_BODY bytes whatever Content-Length said
  const reader = request.body ? request.body.getReader() : null;
  const chunks = [];
  let size = 0;
  while (reader) {
    const { done, value } = await reader.read();
    if (done) break;
    size += value.byteLength;
    if (size > MAX_BODY) { await reader.cancel(); return [null, fail(413, `body over ${MAX_BODY} bytes`)]; }
    chunks.push(value);
  }
  const bytes = new Uint8Array(size);
  let at = 0;
  for (const c of chunks) { bytes.set(c, at); at += c.byteLength; }
  let parsed;
  try { parsed = JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(bytes)); }
  catch { return [null, fail(400, "body is not valid JSON")]; }
  return [parsed, null];
}

// ---- handlers --------------------------------------------------------------------------------------------------
async function list(env, url) {
  const all = url.searchParams.get("all") === "1";
  const q = all
    ? "SELECT record, created_at, updated_at, deleted_at FROM notes ORDER BY created_at, id"
    : "SELECT record FROM notes WHERE deleted_at IS NULL ORDER BY created_at, id";
  const { results } = await env.REVIEW_DB.prepare(q).all();
  const records = results.map((r) => {
    const rec = JSON.parse(r.record);
    // with ?all=1 (for sessions reading comments back): deleted ones too, and the server's own times
    if (all) rec._server = { created_at: r.created_at, updated_at: r.updated_at, deleted_at: r.deleted_at };
    return rec;
  });
  return json(200, { records });
}

async function save(request, env) {
  const [body, bad] = await readBody(request);
  if (bad) return bad;
  const [rec, why] = checkRecord(body);
  if (why) return fail(400, why);

  const db = env.REVIEW_DB;
  const counts = await db.prepare(
    "SELECT (SELECT COUNT(*) FROM notes) AS n, (SELECT COUNT(*) FROM history) AS h, " +
    "(SELECT COUNT(*) FROM notes WHERE id = ?1) AS here").bind(rec.id).first();
  if (counts.h >= MAX_HISTORY) return fail(507, "comment store is full (history)");
  if (!counts.here && counts.n >= MAX_RECORDS) return fail(507, "comment store is full");

  const now = new Date().toISOString();
  const text = JSON.stringify(rec);
  await db.batch([
    db.prepare(
      "INSERT INTO notes (id, record, match_key, kind, created_at, updated_at, deleted_at) " +
      "VALUES (?1, ?2, ?3, ?4, ?5, ?5, NULL) " +
      "ON CONFLICT(id) DO UPDATE SET record = excluded.record, match_key = excluded.match_key, " +
      "kind = excluded.kind, updated_at = excluded.updated_at, deleted_at = NULL",
    ).bind(rec.id, text, rec.match_key, rec.kind, now),
    db.prepare("INSERT INTO history (at, op, id, record) VALUES (?1, 'save', ?2, ?3)").bind(now, rec.id, text),
  ]);
  return json(200, { record: rec });
}

async function remove(env, id) {
  if (!FIELDS.id(id)) return fail(404, "no such record");
  const db = env.REVIEW_DB;
  const now = new Date().toISOString();
  const [upd] = await db.batch([
    db.prepare("UPDATE notes SET deleted_at = ?1 WHERE id = ?2 AND deleted_at IS NULL").bind(now, id),
    db.prepare(
      "INSERT INTO history (at, op, id, record) SELECT ?1, 'delete', id, NULL FROM notes WHERE id = ?2 AND deleted_at = ?1",
    ).bind(now, id),
  ]);
  if (!upd.meta.changes) return fail(404, "no such record");
  return json(204, null);
}

// why the request counts as coming from another site, or null (same rule as /data/)
function otherSite(request, origin) {
  const site = request.headers.get("Sec-Fetch-Site");
  if (site && site !== "same-origin" && site !== "none") return `Sec-Fetch-Site is ${site}`;
  const from = request.headers.get("Origin");
  if (from && from !== origin) return "Origin is another site";
  return null;
}

export async function reviewApi(request, env) {
  if (!(await keyOk(request, env))) return fail(401, "unauthorized", { "WWW-Authenticate": "Bearer" });
  const url = new URL(request.url);
  const why = otherSite(request, url.origin);
  if (why) return fail(403, `same-origin only (${why})`);
  if (!env.REVIEW_DB) return fail(503, "comment store not configured");

  const path = url.pathname;
  if (path === NOTES) {
    if (request.method === "GET") return list(env, url);
    if (request.method === "POST") return save(request, env);
    return fail(405, "method not allowed", { Allow: "GET, POST" });
  }
  if (path.startsWith(NOTES + "/")) {
    if (request.method !== "DELETE") return fail(405, "method not allowed", { Allow: "DELETE" });
    let id;
    try { id = decodeURIComponent(path.slice(NOTES.length + 1)); } catch { return fail(404, "no such record"); }
    return remove(env, id);
  }
  return fail(404, "not found");
}
