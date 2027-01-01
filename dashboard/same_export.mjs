// node dashboard/same_export.mjs <data folder> [data.js] < ids.json: the page's own check (js/data.js sameExport) that the two files of a match come from one
// export, for the matches listed. One BAD line, with what differs, for each that fails. Called by season_store.py, which adds the matches checked before.
// node dashboard/same_export.mjs --code [data.js]: what the check is made of. Most changes of data.js are not in it, so they are no reason to check every match again.
import fs from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";

const [data, js = new URL("js/data.js", import.meta.url).pathname] = process.argv.slice(2);
const page = await import(pathToFileURL(path.resolve(js)));
const source = page.sameExport.toString(), SLOTS = JSON.stringify(page.SLOTS);
if (data === "--code") { console.log(process.version, SLOTS, source); process.exit(); }
// made from that text and SLOTS alone: if it comes to use anything else of data.js, this stops with "... is not defined"
const sameExport = new Function(`"use strict"; const SLOTS = ${SLOTS}; return (${source});`)();
const J = (f) => JSON.parse(fs.readFileSync(f, "utf8"));
for (const id of J(0)) {
  const a = J(path.join(data, id, "meta.json")), f = J(path.join(data, id, "frames.json"));
  if (sameExport(a, f)) continue;
  console.log("BAD", id);
  for (const s of page.SLOTS) {
    const r = a.tables.scouting_summary.find((x) => x.slot === s) || {}, l = ((f.fuel || {})[s] || []).filter((x) => x[1]).pop(), p = a.robots[s]?.path, t = f.tracks[s];
    const bad = [];
    if (p && t) for (const k of ["x", "y"]) p[k].forEach((x, i) => { const v = t[k][p.f0 + i * p.step - f.tracks_f0]; if (!(x === null || v === null ? x === v : Math.abs(x - v) < 0.02)) bad.push([k, i, x, v]); });
    console.log(" ", s, "meta", r.total_fuel_est, "frames", l && l[1], "fuel entry", JSON.stringify((f.fuel || {})[s]).slice(0, 140), "path mismatches", bad.length, JSON.stringify(bad[0]));
  }
}
