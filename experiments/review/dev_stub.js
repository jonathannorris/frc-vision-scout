/* Local test stub of the artifact db API, for testing only. index.html does NOT load this file and it is not
 * published. To use it, serve a copy of the page whose HTML loads dev_stub.js before app.js.
 *
 * Mode from the page URL's query: ?stub=ok (default), ?stub=null (db unavailable), ?stub=slow (load takes 15 s, so
 * the page's 10 s limit fires), ?stub=fail (load rejects), ?stub=writefail (every write rejects). devStubMode("ok") in
 * the console switches it while the page is open.
 * Documents persist in localStorage under "devStub.db" so a reload shows what was "saved". ?seed=oldmarks (once)
 * stores version "c" marks documents without the can't-tell fields, to test that they still load. ?seed=removed
 * (once) stores documents for a removed case and removed photos (see below).
 */
"use strict";

(function () {
  let mode = new URLSearchParams(location.search).get("stub") || "ok";
  window.devStubMode = (m) => { mode = m; };   // switch while the page is open, e.g. to let a retry succeed
  const KEY = "devStub.db";
  const log = (...a) => console.log("[dev stub]", ...a);

  function readAll() {
    try { return JSON.parse(localStorage.getItem(KEY) || "{}"); } catch (e) { return {}; }
  }
  function writeAll(o) {
    localStorage.setItem(KEY, JSON.stringify(o));
  }
  const wait = (ms) => new Promise((r) => setTimeout(r, ms));

  /* ?seed=oldmarks: put marks in the version "c" shape (no can't-tell fields) into the fake db (case 1) and into
     the page's own device mirror (case 2), to check that older documents still load. Use it on one load only. */
  if (new URLSearchParams(location.search).get("seed") === "oldmarks") {
    const old = (id, frames, moments, comment) => ({ case_id: id, match: "2026dal_qm25", alliance: "blue", slot: id.split("_")[2],
      no_robot_frames: frames, no_robot_moments: moments, crops_total: 6, comment,
      updated_at: "2026-12-18T12:00:00.000Z", page_version: "exp57-review-2026-12-18c" });
    const all = readAll();
    all["marks/2026dal_qm25_B2_209"] = old("2026dal_qm25_B2_209", [1258], [2], "old-shape db document");
    writeAll(all);
    localStorage.setItem("robotIdReview.marks.v1", JSON.stringify({ version: 1, saved_at: "2026-12-18T12:00:00.000Z",
      marks: { "2026dal_qm25_B3_812": old("2026dal_qm25_B3_812", [812, 5452], [1, 6], "") } }));
    log("seeded old-shape marks");
  }

  /* ?seed=removed (once): documents for a case and for photos the page no longer has (version "f", match time
     only): an answer and a marks document for a removed case in the fake db and in the device mirror, and a marks
     document for a kept case naming one kept photo (5049) and two removed ones (5317, 5451). They must load without
     error, not count in progress, and never be deleted or rewritten on load. */
  if (new URLSearchParams(location.search).get("seed") === "removed") {
    const gone = "2026oncmp2_qm41_R1_5170", kept = "2026oncmp2_sf9m1_B1_5049";
    const all = readAll();
    all["answers/" + gone] = { case_id: gone, match: "2026oncmp2_qm41", alliance: "red", slot: "R1", bumper_team: 1, visual_team: 2,
      answer_kind: "cannot_tell", answer_team: null, note: "", answered_at: "2026-12-18T12:00:00.000Z", page_version: "exp57-review-2026-12-18e" };
    all["marks/" + gone] = { case_id: gone, match: "2026oncmp2_qm41", alliance: "red", slot: "R1", no_robot_frames: [5170], no_robot_moments: [1],
      cant_tell_frames: [], cant_tell_moments: [], crops_total: 6, comment: "removed-case comment",
      updated_at: "2026-12-18T12:00:00.000Z", page_version: "exp57-review-2026-12-18e" };
    all["marks/" + kept] = { case_id: kept, match: "2026oncmp2_sf9m1", alliance: "blue", slot: "B1", no_robot_frames: [5317, 5451], no_robot_moments: [3, 4],
      cant_tell_frames: [5049], cant_tell_moments: [1], crops_total: 6, comment: "",
      updated_at: "2026-12-18T12:00:00.000Z", page_version: "exp57-review-2026-12-18e" };
    writeAll(all);
    localStorage.setItem("robotIdReview.answers.v1", JSON.stringify({ version: 1, saved_at: "2026-12-18T12:00:00.000Z",
      answers: { "2026oncmp2_qm41_R3_5216": { case_id: "2026oncmp2_qm41_R3_5216", answer_kind: "team", answer_team: 4039,
        answered_at: "2026-12-18T12:00:00.000Z", note: "", page_version: "exp57-review-2026-12-18e" } } }));
    log("seeded documents for removed cases and photos");
  }

  /* ?seed=owner (once): the owner's state from a read-only snapshot, served next to the page as owner_seed.json
     ({answers: {id: data}, marks: {id: data}}, made from owner_snapshots/ for the test only, never published), with
     the saved place on the case the owner was looking at (pass it as &pos=<case id>). Version "g" test. */
  if (new URLSearchParams(location.search).get("seed") === "owner") {
    const x = new XMLHttpRequest();
    x.open("GET", "owner_seed.json", false);
    x.send();
    const o = JSON.parse(x.responseText);
    const all = {};
    for (const [id, d] of Object.entries(o.answers || {})) all["answers/" + id] = d;
    for (const [id, d] of Object.entries(o.marks || {})) all["marks/" + id] = d;
    writeAll(all);
    localStorage.removeItem("robotIdReview.answers.v1");
    localStorage.removeItem("robotIdReview.marks.v1");
    const pos = new URLSearchParams(location.search).get("pos");
    if (pos) localStorage.setItem("robotIdReview.position.v1", pos);
    log("seeded the owner's snapshot", Object.keys(o.answers || {}).length, "answers", Object.keys(o.marks || {}).length, "marks");
  }

  function snap(id, data) {
    const frozen = data ? Object.freeze(Object.assign({}, data)) : undefined;
    return { id, exists: !!data, data: () => frozen, metadata: { fromCache: false } };
  }

  const db = Object.freeze({
    doc(path) {
      const id = path.split("/").pop();
      return Object.freeze({
        async get() { await wait(80); return snap(id, readAll()[path]); },
        async set(data) {
          await wait(250);
          if (mode === "writefail") throw new Error("stub write refused");
          const all = readAll(); all[path] = JSON.parse(JSON.stringify(data)); writeAll(all);
          log("set", path, data.answer_kind, data.answer_team, data.option);
        },
        async delete() {
          await wait(250);
          if (mode === "writefail") throw new Error("stub write refused");
          const all = readAll(); delete all[path]; writeAll(all);
          log("delete", path);
        },
      });
    },
    collection(name) {
      return Object.freeze({
        async get() {
          if (mode === "slow") await wait(15000);
          else await wait(300);
          if (mode === "fail") throw new Error("stub load refused");
          const all = readAll();
          const docs = Object.keys(all).filter((k) => k.startsWith(name + "/")).map((k) => snap(k.split("/").pop(), all[k]));
          log("collection get", name, docs.length, "docs");
          return { docs, empty: docs.length === 0, size: docs.length, metadata: { fromCache: false } };
        },
      });
    },
  });

  window.claude = Object.freeze({
    use(name) {
      return new Promise((resolve) => setTimeout(() => resolve(name === "db" && mode !== "null" ? db : null), 700));
    },
  });
  log("mode", mode);
})();
