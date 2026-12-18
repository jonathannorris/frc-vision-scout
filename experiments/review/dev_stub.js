/* Local test stub of the artifact db API, for testing only. index.html does NOT load this file and it is not
 * published. To use it, serve a copy of the page whose HTML loads dev_stub.js before app.js.
 *
 * Mode from the page URL's query: ?stub=ok (default), ?stub=null (db unavailable), ?stub=slow (load takes 15 s, so
 * the page's 10 s limit fires), ?stub=fail (load rejects), ?stub=writefail (every write rejects).
 * Documents persist in localStorage under "devStub.db" so a reload shows what was "saved".
 */
"use strict";

(function () {
  const mode = new URLSearchParams(location.search).get("stub") || "ok";
  const KEY = "devStub.db";
  const log = (...a) => console.log("[dev stub]", ...a);

  function readAll() {
    try { return JSON.parse(localStorage.getItem(KEY) || "{}"); } catch (e) { return {}; }
  }
  function writeAll(o) {
    localStorage.setItem(KEY, JSON.stringify(o));
  }
  const wait = (ms) => new Promise((r) => setTimeout(r, ms));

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
          log("set", path, data.answer_kind, data.answer_team);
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
