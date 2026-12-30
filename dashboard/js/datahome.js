// Where the site's data files are. On frcscout.app they come straight from Cloudflare's cache in front of the public bucket, at
// data.frcscout.app, which other apps may use too; anywhere else (dashboard/server.py) from /data/ of the same server.
// The robot photos and their lists (library/) are not in the public bucket: always /data/library/.
export const PUBLIC_DATA = "https://data.frcscout.app/";
export const dataHome = (host = globalThis.location ? location.hostname : "") => (host === "frcscout.app" ? PUBLIC_DATA : "/data/");
// path: "field.json", "2026oncmp1_qm1/meta.json". version: the export it is of (index.json), kept for a year under that address
export const dataUrl = (path, version = null, host) => `${dataHome(host)}${path}${version ? `?v=${encodeURIComponent(version)}` : ""}`;
