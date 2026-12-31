// The landing page (dashboard/index.html): every file it names is there, and the clip's data fits the clip.
import test from "node:test";
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { pageOf } from "../../hosting/src/markdown.js";

const at = (p) => new URL(`../../dashboard/${p}`, import.meta.url);
const html = readFileSync(at("index.html"), "utf8"), js = readFileSync(at("js/landing.js"), "utf8");

test("every local file the page and its script name exists", () => {
  const names = [...html.matchAll(/(?:src|href|poster)="((?:js|img)\/[^"#]+|landing\.css|app\.html)/g), ...js.matchAll(/"(img\/landing\/[^"]+)"/g)].map((m) => m[1]);
  assert.ok(names.length > 5);
  for (const n of new Set(names)) assert.ok(existsSync(at(n)), n);
});

test("no inline script and no other host, as the security policy asks", () => {
  assert.doesNotMatch(html, /<script(?![^>]*\bsrc="js\/)/);
  assert.doesNotMatch(html, /\bon[a-z]+="/);
  assert.doesNotMatch(html, /(?:src|poster)="https?:/);
});

test("the clip's data covers every frame, and the table adds up", () => {
  const clip = JSON.parse(readFileSync(at("img/landing/clip.json"), "utf8"));
  assert.equal(clip.red_fuel.length, clip.frames);
  for (const r of Object.values(clip.robots)) assert.equal(r.box_smooth.length, clip.frames);
  const rows = [...html.matchAll(/<td>(\d+) <span class="n">\+(\d+)<\/span>/g)].map((m) => [Number(m[1]), Number(m[2])]);
  assert.equal(rows.length, 5);
  for (let i = 1; i < rows.length; i++) assert.equal(rows[i - 1][0] + rows[i - 1][1], rows[i][0]);
});

test("the latest events, each once, and a way to all of them", () => {
  const keys = [...html.matchAll(/data-event="([^"]+)"/g)].map((m) => m[1]);
  assert.equal(keys.length, 10);
  assert.equal(new Set(keys).size, keys.length);
  assert.match(html, /<a href="\/events" data-all>/);
});

test("the pipeline shows each step in order and the same model notes in markdown", async () => {
  const how = html.match(/<section [^>]*id="how"[^>]*>(.*?)<\/section>/s)[1];
  const steps = [...how.match(/<ol\b[^>]*>(.*?)<\/ol>/s)[1].matchAll(/<li>(.*?)<\/li>/gs)].map((m) => m[1]);
  const title = (s) => s.match(/<h3>(.*?)<\/h3>/)[1];
  assert.deepEqual(steps.map(title), ["Read the broadcast", "Robot finder", "Heading model", "Photo matcher", "Bumper reader", "Trace each path", "Estimate fuel scored", "Share the match"]);
  const models = steps.filter((s) => s.includes('class="training"'));
  assert.deepEqual(models.map(title), ["Robot finder", "Heading model", "Photo matcher", "Bumper reader"]);
  for (const step of models) {
    assert.match(step, /\d,\d{3}/, title(step));
    assert.match(step, /\d%/, title(step));
  }
  for (const step of steps) assert.equal(step.includes("Our model, "), step.includes('class="training"'), title(step)); // no step of plain code is called a model
  assert.match(models[0], /Houston/);

  const md = await pageOf("/")({ site: "https://frcscout.app", index: "{}" });
  const words = (s) => s.replace(/\s+/g, " ").trim();
  const twin = md.match(/## How it works(.*?)\n\nMatch data:/s)[1]
    .replace("## How far to trust it", "").replace(/^ *(?:\d+\.|-) |\*\*/gm, "").replace(/\[([^\]]+)\]\([^)]+\)/g, "$1");
  const prose = how.replace(/<\/?b>/g, "").replace(/<!--.*?-->|<text\b.*?<\/text>|<[^>]+>/gs, " ");
  assert.equal(words(twin), words(prose.replace("How it works", "")));
});

test("the clip's match files are asked for by the export time that index.json gives", () => {
  const py = readFileSync(new URL("../../src/frc_vision_scout/dashboard_export.py", import.meta.url), "utf8");
  const field = /version: m && m\.(\w+)/.exec(js)[1];
  assert.match(py, new RegExp(`"${field}": m\\.get\\("exported_at"\\)`));
});
