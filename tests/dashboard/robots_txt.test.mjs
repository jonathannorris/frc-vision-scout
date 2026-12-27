// dashboard/robots.txt: valid under RFC 9309, blocks nothing, says the same to every crawler, names the sitemap and no unlisted page
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";

const text = fs.readFileSync(new URL("../../dashboard/robots.txt", import.meta.url), "utf8");
const rules = text.split("\n").map((l) => l.replace(/#.*/, "").trim()).filter(Boolean)
  .map((l) => { const i = l.indexOf(":"); return [l.slice(0, i).trim().toLowerCase(), l.slice(i + 1).trim()]; });
// a group is one or more User-agent lines and the rules under them; a Sitemap line belongs to no group
const groups = [];
let last = "";
for (const [key, value] of rules) {
  if (key === "user-agent") { if (last !== key) groups.push({ agents: [], rules: [] }); groups.at(-1).agents.push(value); }
  else if (key !== "sitemap") { assert.ok(groups.length, `${key} before the first User-agent line`); groups.at(-1).rules.push([key, value]); }
  last = key;
}
const [everyone, search, training] = groups;

test("three groups: every crawler, AI search and answers, AI training", () => {
  assert.equal(groups.length, 3);
  assert.deepEqual(everyone.agents, ["*"]);
  for (const a of ["OAI-SearchBot", "ChatGPT-User", "Claude-SearchBot", "Claude-User", "PerplexityBot"]) assert.ok(search.agents.includes(a), a);
  for (const a of ["GPTBot", "ClaudeBot", "Claude-Web", "Google-Extended", "Applebot-Extended", "CCBot"]) assert.ok(training.agents.includes(a), a);
  const all = groups.flatMap((g) => g.agents.map((a) => a.toLowerCase()));
  assert.equal(new Set(all).size, all.length, "a crawler is in one group only");
});

test("a crawler named in a group ignores the * group, so each group has its own rules", () => {
  for (const g of groups) assert.deepEqual(g.rules, [["content-signal", "search=yes, ai-input=yes, ai-train=yes"], ["allow", "/"]], g.agents[0]);
});

test("one sitemap line", () => {
  assert.deepEqual(rules.filter(([k]) => k === "sitemap"), [["sitemap", "https://frcscout.app/sitemap.xml"]]);
});

test("the unlisted review page is not given away", () => {
  assert.doesNotMatch(text, /review/i);
});
