// The stand-alone page (index.html): mounts the replay (replay.js) on #app with the prebuilt files next to the page.
// Link state in the hash: #t=<s from match start>&p=1 (paused)&sel=B2&cam=follow|top|ds_R1|...&look=tx,ty,tz,radius,az,pol
// &perf=1 (console timing) &fsfb=1 (force the fill-the-window full screen, for testing). ?match=<id> picks a match
// listed in data/index.json.
import { mount } from "./replay.js";

const root = document.getElementById("app");
async function start() {
  const r = await fetch("data/index.json");
  if (!r.ok) throw new Error(`data/index.json: HTTP ${r.status}`);
  const idx = await r.json();
  const want = new URLSearchParams(location.search).get("match");
  const id = want && idx.matches && idx.matches[want] ? want : idx.default;
  const h = new URLSearchParams(location.hash.slice(1));
  const look = h.has("look") ? h.get("look").split(",").map(Number) : null;
  const replay = await mount(root, {
    matchId: id,
    data: { match: `data/${id}.json` },
    field: "data/field.json",
    standalone: true,
    keyboard: "global",
    time: h.has("t") ? parseFloat(h.get("t")) : undefined,
    autoplay: h.get("p") !== "1",
    select: h.get("sel") || undefined,
    camera: h.get("cam") || undefined,
    look,
    perf: h.get("perf") === "1",
    fullscreenFallback: h.get("fsfb") === "1",
  });
  window.replay3d = replay; // for checks from the console
}
start().catch((e) => {
  console.error(e);
  root.textContent = `Could not load the replay: ${e.message}`;
});
