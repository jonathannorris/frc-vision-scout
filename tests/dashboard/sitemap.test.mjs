// dashboard/sitemap.xml (written by dashboard/sitemap.py, which landing_bake.py runs): a valid sitemap, every address is a
// page of the app in its shortest form, and it was made from the same data as the homepage
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { isAppPath, partsOf } from "../../dashboard/js/route.js";

const read = (f) => fs.readFileSync(new URL(`../../dashboard/${f}`, import.meta.url), "utf8");
const xml = read("sitemap.xml");
const locs = [...xml.matchAll(/<loc>([^<]*)<\/loc>/g)].map((m) => m[1]);
const paths = locs.map((l) => l.replace("https://frcscout.app", ""));
// the off-season events that may be on the site (src/frc_vision_scout/config.py): their pages are listed, and nothing of them is in the homepage's counts
const offseason = new Set(fs.readFileSync(new URL("../../src/frc_vision_scout/config.py", import.meta.url), "utf8").match(/^OFFSEASON_EVENTS = \(([^)]*)\)/m)[1].match(/\d{4}\w+/g));
const keys = (page) => paths.map(partsOf).filter((p) => p[0] === page && p.length === 2).map((p) => p[1]);

test("the form the sitemap protocol asks for", () => {
  assert.match(xml, /^<\?xml version="1\.0" encoding="UTF-8"\?>\n<urlset xmlns="http:\/\/www\.sitemaps\.org\/schemas\/sitemap\/0\.9">\n(<url><loc>https:\/\/frcscout\.app\/[A-Za-z0-9_\/]*<\/loc><\/url>\n)+<\/urlset>\n$/);
  assert.ok(locs.length <= 50000 && Buffer.byteLength(xml) <= 50e6);
  assert.equal(new Set(locs).size, locs.length, "no address twice");
});

test("one address for each page, and the app knows it", () => {
  assert.deepEqual(paths.slice(0, 6), ["/", "/events", "/teams", "/compare", "/data", "/queue"]);
  for (const p of paths.slice(6)) {
    assert.ok(isAppPath(p), p);
    assert.match(p, /^\/(events\/202[4-7]|teams\/202[457]|event\/\d{4}[a-z0-9]+|team\/\d{1,5}[A-Z]?|match\/\d{4}[a-z0-9]+_(qm\d+|(sf|f)\d+m\d+))$/);
  }
});

test("pages that are not for the public are not in it", () => {
  assert.doesNotMatch(xml, /review|training/i);
});

test("made from the same data as the homepage: run landing_bake.py and commit all it writes", () => {
  const html = read("index.html"), count = (id) => +html.match(new RegExp(`<b id="${id}">([\\d,]+)</b>`))[1].replace(/,/g, "");
  const events = new Set(keys("event")), teams = new Set(keys("team")), matches = keys("match");
  const official = matches.filter((m) => !offseason.has(m.split("_")[0]));
  assert.equal(official.length, count("nMatches"));
  // a team whose only matches are off-season has a page too, and is not counted
  if (official.length === matches.length) assert.equal(teams.size, count("nTeams"));
  else assert.ok(teams.size >= count("nTeams"));
  assert.deepEqual(keys("events"), ["2024", "2025", "2026", "2027"]);
  for (const [year, n] of [["2024", 190], ["2025", 203], ["2026", 215]]) {
    assert.equal([...events].filter((k) => k.startsWith(year) && !offseason.has(k)).length, n);
  }
  assert.ok(events.has("2027oncmp1"));
  for (const m of matches) assert.ok(events.has(m.split("_")[0]), m);
  for (const t of Object.keys(JSON.parse(read("img/landing/teams.json")))) assert.ok(teams.has(t), `team ${t}`);
  for (const [, href] of html.matchAll(/href="(\/event\/[^"\/]+)"/g)) assert.ok(paths.includes(href), href);
});
