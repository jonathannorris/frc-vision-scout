// The pictures of the README (docs/images/): node dashboard/screenshots.mjs <site address> <output folder> [name ...]
//
//   python3 dashboard/server.py --port 8775 &  then  node dashboard/screenshots.mjs http://127.0.0.1:8775 /tmp/shots  and  python3 dashboard/screenshots_pack.py /tmp/shots
//
// Takes them from the running site with Google Chrome (macOS path below), so they can be taken again after a change or new data. Writes
// PNG files and, for the animation, frames/; dashboard/screenshots_pack.py makes the README's files from them.
// The Playback picture shows a video only where the address given has one for the match: YouTube does not play in a headless browser.
import { spawn } from "node:child_process"; import fs from "node:fs"; import os from "node:os"; import path from "node:path";
const [site, out, ...only] = process.argv.slice(2), sleep = (ms) => new Promise((r) => setTimeout(r, ms));
if (!site || !out) { console.error("node dashboard/screenshots.mjs <site address> <output folder> [name ...]"); process.exit(2); }
const MATCH = "2026onnob_sf7m1", SCENE = "2026oncmp2_qm75", PHONE = { width: 390, height: 844, deviceScaleFactor: 2, mobile: true };
fs.mkdirSync(out, { recursive: true });
const dir = fs.mkdtempSync(path.join(os.tmpdir(), "shots-"));
const chrome = spawn("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", ["--headless=new", "--remote-debugging-port=0", `--user-data-dir=${dir}`, "--no-first-run", "--mute-audio", "--hide-scrollbars", "about:blank"], { stdio: ["ignore", "ignore", "pipe"] });
const end = (code) => { chrome.kill("SIGTERM"); setTimeout(() => { fs.rmSync(dir, { recursive: true, force: true, maxRetries: 5 }); process.exit(code); }, 700); };
const address = await new Promise((r) => { let b = ""; chrome.stderr.on("data", (d) => { b += d; const m = b.match(/ws:\/\/\S+/); if (m) r(m[0]); }); });
const tab = (await (await fetch(`http://127.0.0.1:${new URL(address).port}/json`)).json()).find((t) => t.type === "page");
const ws = new WebSocket(tab.webSocketDebuggerUrl); await new Promise((r) => { ws.onopen = r; });
let id = 0; const waiting = new Map();
ws.onmessage = (e) => { const m = JSON.parse(e.data); if (m.id) { waiting.get(m.id)(m); waiting.delete(m.id); } else if (m.method === "Runtime.exceptionThrown") console.error("script error:", m.params.exceptionDetails.exception?.description); };
const send = (method, params = {}) => new Promise((r) => { waiting.set(++id, r); ws.send(JSON.stringify({ id, method, params })); });
const run = async (js) => { const r = (await send("Runtime.evaluate", { expression: js, awaitPromise: true, returnByValue: true })).result; if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text); return r.result.value; };
const until = async (js, ms = 15000) => { for (let t = 0; t < ms; t += 150) { if (await run(`!!(${js})`).catch(() => false)) return; await sleep(150); } throw new Error(`not there in time: ${js}`); };
const shoot = async (file, clip) => { const r = await send("Page.captureScreenshot", { format: "png", ...(clip ? { clip: { ...clip, scale: 1 } } : {}) }); fs.writeFileSync(path.join(out, file), Buffer.from(r.result.data, "base64")); };
const open = async (page, there, size = PHONE) => { await send("Emulation.setDeviceMetricsOverride", size); await send("Emulation.setTouchEmulationEnabled", { enabled: !!size.mobile }); await send("Page.navigate", { url: site + page }); await sleep(300); await until(there); await sleep(900); };
const box = (q) => run(`(()=>{const r=document.querySelector(${JSON.stringify(q)}).getBoundingClientRect();return {x:r.x,y:r.y,width:r.width,height:r.height}})()`);

// the 3D replay alone, over an empty page: opts are the replay's own (js/replay3d/replay.js), at: seconds of the match
const scene = async (match, at, opts, w = 960, h = 540) => {
  await open("/teams", `document.querySelector(".tl-top a")`, { width: w, height: h, deviceScaleFactor: 1, mobile: false });
  await run(`(async()=>{document.body.innerHTML='<div id="r" style="position:fixed;inset:0;background:#121316"></div>';const g=(u)=>fetch(u).then((r)=>r.json());
    const [frames,meta,field,index,replay]=await Promise.all([g("/data/${match}/frames.json"),g("/data/${match}/meta.json"),g("/data/field.json"),g("/data/index.json"),import("/js/replay3d/replay.js")]);
    const t=index.team_types; window.h=await replay.mount(document.getElementById("r"),{matchId:"${match}",siteData:{frames,meta},field,teamTypes:t&&t.file?"/data/"+t.file:null,autoplay:false,clock:"host",keyboard:"none",...${JSON.stringify(opts)}});
    const w=h.whenBalls(${at}); if(w) await w; h.seek(${at}); return 1})()`);
  await sleep(2600);
};

const SHOTS = {
  "site-home-phone": async (f) => { await open("/", `document.querySelector("#clip").currentTime > 3.4`); await shoot(f); },
  "site-event-phone": async (f) => { await open("/event/2026onnob", `document.querySelector("#ecStrips a.r")`); await shoot(f); },
  "site-teams-phone": async (f) => { await open("/teams", `document.querySelector(".tl-top a")`); await run(`(()=>{const i=document.querySelector("#teamFilter");i.value="610";i.dispatchEvent(new Event("input"));document.querySelector(".tl-seg").scrollIntoView();scrollBy(0,-14)})()`); await sleep(500); await shoot(f); },
  "site-team-phone": async (f) => { await open("/team/610", `document.querySelector("#tpBars .c")`); await shoot(f); },
  "site-match-phone": async (f) => { await open(`/match/${MATCH}/play/4700`, `document.querySelector("#robotPick [data-pick=R3]") && document.querySelector("#field3dLoading.hidden")`); await sleep(5000); await run(`(()=>{document.querySelector("#vControls").style.display="none";document.querySelector("#matchHead").scrollIntoView()})()`); // the two buttons of a local video file: not on the live site
    await sleep(600); await shoot(f); },
  "site-robots-phone": async (f) => { await open(`/match/${MATCH}/robots`, `document.querySelector(".rb-cmp button")`); await run(`document.querySelector("#view-robots").scrollIntoView()`); await sleep(400); await shoot(f); },
  "3d-red2-station-teleop": async (f) => { await scene(SCENE, 62, { camera: "ds_R2", ui: "none" }); await shoot(f); },
  "3d-robot-selected": async (f) => { await scene(SCENE, 71, { camera: "follow", select: "R3", ui: { scoreBar: true, timeline: false, chips: false, camera: false, labels: false } }); await shoot(f); },
  "3d-topdown-auto": async (f) => { await scene(SCENE, 9, { camera: "top", ui: "none" }); await shoot(f); },
  // the clip of the homepage with the software's boxes, and the live replay of the same moment under it
  "replay": async () => {
    const F = path.join(out, "frames"), step = 3, last = 240, size = { width: 1280, height: 860, deviceScaleFactor: 1, mobile: false };
    fs.rmSync(F, { recursive: true, force: true }); fs.mkdirSync(F);
    await open("/", `document.querySelector("#clip").currentTime > 0.4 && !document.querySelector("#clip").loop`, size);
    await run(`(()=>{document.querySelector("#toggle").click();document.querySelector("#toggle").style.display="none";for(const e of document.querySelectorAll(".frame .marks,.frame>.tag,.sim"))e.style.transition="none"})()`);
    const b = await box("#stage");
    for (let k = 0; k * step <= last; k++) {
      await run(`(async()=>{const v=document.querySelector("#clip");const s=new Promise((r)=>v.requestVideoFrameCallback(()=>r(1)));v.currentTime=(${k * step}+0.5)/30;await Promise.race([s,new Promise((r)=>setTimeout(r,600))]);await new Promise((r)=>requestAnimationFrame(()=>requestAnimationFrame(r)));return 1})()`);
      await shoot(`frames/a${String(k).padStart(3, "0")}.png`, b);
    }
    const w = Math.round(b.width), h = Math.round(b.height), S = JSON.parse(await run(`(async()=>{const m=await import("/js/homesim.js"),c=await (await fetch("/img/landing/clip.json")).json();return JSON.stringify({look:m.realLook({x:416,y:114,w:924,h:412.5}),first:c.start_frame,start:(await (await fetch("/data/${MATCH}/meta.json")).json()).events.match_start})})()`));
    await scene(MATCH, (S.first + last + 5 - S.start) / 30, { ui: "none", select: "R3", look: S.look }, w, h);
    for (let k = 0; k * step <= last; k++) { await run(`(async()=>{h.setLook(${JSON.stringify(S.look)},0);h.seek(${(S.first + k * step - S.start + 0.01) / 30});await new Promise((r)=>requestAnimationFrame(()=>requestAnimationFrame(()=>requestAnimationFrame(r))));return 1})()`); await shoot(`frames/b${String(k).padStart(3, "0")}.png`); }
  },
};
await send("Page.enable"); await send("Runtime.enable");
let failed = 0;
for (const [name, take] of Object.entries(SHOTS)) {
  if (only.length && !only.includes(name)) continue;
  try { await take(`${name}.png`); console.log(name); } catch (e) { failed++; console.error(`${name}: ${e.message}`); }
}
end(failed ? 1 : 0);
