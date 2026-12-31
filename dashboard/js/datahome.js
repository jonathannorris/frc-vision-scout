// Where the site's data files are. On frcscout.app they come straight from Cloudflare's cache in front of the public bucket, at
// data.frcscout.app, which other apps may use too; anywhere else (dashboard/server.py) from /data/ of the same server.
// The robot photos and their lists (library/) are not in the public bucket: always /data/library/.
export const PUBLIC_DATA = "https://data.frcscout.app/";
export const dataHome = (host = globalThis.location ? location.hostname : "") => (host === "frcscout.app" ? PUBLIC_DATA : "/data/");
// path: "field.json", "2026oncmp1_qm1/meta.json". version: the export it is of (index.json), kept for a year under that address
export const dataUrl = (path, version = null, host) => `${dataHome(host)}${path}${version ? `?v=${encodeURIComponent(version)}` : ""}`;
// The pages read each JSON file from br/, where the same file lies packed as small as it gets (hosting/sync.py): about a third less to load.
// The plain file is for other apps, and for a page when the packed one is missing or cannot be read
export const packedUrl = (url) => (url.startsWith(PUBLIC_DATA) && /\.json(?:\?|$)/.test(url) ? `${PUBLIC_DATA}br/${url.slice(PUBLIC_DATA.length)}` : url);
// a connection that breaks (fetch throws a TypeError; an answer such as 404 does not) is tried again after these waits, in ms
export const WAITS = [500, 2000];
export async function fetchJson(url, options = {}, waits = WAITS) {
  for (let i = 0; ; i++) {
    try { return await fetchOnce(url, options); } catch (e) {
      if (!(e instanceof TypeError)) throw e;
      if (i >= waits.length) throw Object.assign(e, { offline: true }); // loadFailed: the connection, not a fault in our code
      await new Promise((r) => setTimeout(r, waits[i]));
    }
  }
}
// what a visitor reads when the data did not load; on our own machine, what to run
export function loadFailed(e, host = globalThis.location ? location.hostname : "") {
  if (dataHome(host) !== PUBLIC_DATA) return `Could not load the data (${e.message}). If there is none yet, run: uv run python -m frc_vision_scout.dashboard_export`;
  return e.offline
    ? "The match data did not load. Check your connection and reload the page.\nIf it keeps happening, your network may be blocking data.frcscout.app. Try another network, such as mobile data."
    : `The match data did not load (${e.message}). Reload the page in a minute.`;
}
// Under that message when the connection is the trouble: Cloudflare's own test pages to open, and where to send what they show.
export const CONTACT = "frcvisionscout@gmail.com";
const TESTS = [["Test 1: our data", "https://data.frcscout.app/cdn-cgi/trace"], ["Test 2: Cloudflare", "https://cloudflare-ech.com/cdn-cgi/trace"]];
export const loadHelpHtml = () => `<div class="load-help"><h2>Help us find the cause</h2>
<ol><li>Open both test pages and note which ones load:<br>${TESTS.map(([name, url]) => `<a href="${url}" target="_blank" rel="noopener">${name}</a>`).join(" ")}</li>
<li>Tell us the result, and whether you are on a school, team or home network. Email <a data-mail href="${mailTo("")}">${CONTACT}</a> or send a direct message to <a href="https://www.chiefdelphi.com/u/Jonathan_Norris" target="_blank" rel="noopener">Jonathan_Norris on Chief Delphi</a>.</li></ol></div>`;
// the email, begun for the visitor, who sees it before sending. trace: the text of /cdn-cgi/trace; its IP address and browser lines are left out
export function mailTo(trace, page = "") {
  const lines = trace.split("\n").filter((l) => /^(colo|http|loc|tls|sni|warp|gateway)=/.test(l));
  const body = ["Test 1 loads (yes/no): ", "Test 2 loads (yes/no): ", "Network (school, team, home, mobile): ", "Works on mobile data (yes/no): ", "",
    ...(page ? [`Page: ${page}`] : []), ...(lines.length ? [`Connection: ${lines.join(", ")}`] : [])].join("\r\n");
  return `mailto:${CONTACT}?subject=${encodeURIComponent("FRC Vision Scout: data did not load")}&body=${encodeURIComponent(body)}`;
}
async function fetchOnce(url, options) {
  const small = packedUrl(url);
  if (small !== url) {
    try { const r = await fetch(small, options); if (r.ok) return await r.json(); } catch { /* the plain file, then */ }
  }
  const r = await fetch(url, options);
  if (!r.ok) throw new Error(`${url}: HTTP ${r.status}`);
  return r.json();
}
