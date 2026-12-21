// Return the asynchronous result to Baku. This also lets Node check the script as CommonJS.
return (async () => {
const p = C.preferences.addons.get("cycles").preferences;
const before = {type: p.compute_device_type, devices: Array.from(p.devices).map(d => [d.name, d.type, d.use])};
let res = null;
try { res = await ba.render.frame({path: "/root/blender/probe/probe.png", engine: "CYCLES", samples: 16, device: "GPU"}); } catch (e) { res = String(e); }
const after = {type: p.compute_device_type, devices: Array.from(p.devices).map(d => [d.name, d.type, d.use])};
return {before, after, res};
})();
