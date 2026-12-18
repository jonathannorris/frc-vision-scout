/* Robot ID review (experiment 57).
 *
 * One case at a time: crops of one robot where the bumper reader and the visual matcher disagree, the question
 * "Which team is this robot?", and the reference photos of the alliance's three teams.
 *
 * Saving: one db document per case, "answers/<case id>", written only when the owner taps an answer (or undoes
 * one). A second document per case, "marks/<case id>", holds the crops the owner marked "no robot" or "can't
 * tell" (at most one mark per crop) and the owner's comment; it is written when a mark or the comment changes and
 * deleted when all are empty. Documents from version "c" have no can't-tell fields and load as none marked.
 * Both are mirrored into localStorage, which is the store when the db is not available.
 * Nothing is ever written on load. All stored and loaded values are shown with textContent.
 */
"use strict";

(function () {
  const PAGE_VERSION = "exp57-review-2026-12-18g";
  const LS_ANSWERS = "robotIdReview.answers.v1";
  const LS_MARKS = "robotIdReview.marks.v1";
  const LS_POS = "robotIdReview.position.v1";
  const LOAD_LIMIT_MS = 10000;
  const KINDS = ["team", "cannot_tell", "not_a_robot"];
  /* answers from these page versions kept the comment only in "note"; it is shown as the comment until edited */
  const LEGACY_NOTE_VERSIONS = new Set(["exp57-review-2026-12-18", "exp57-review-2026-12-18b"]);

  const S = {
    cases: [],              // queue cases (order 1..queueN) first, then the set-aside ones
    queueN: 0,              // cases in the queue: set-aside cases are not stepped through or counted (version g)
    byId: new Map(),
    otherLocal: { answers: {}, marks: {} },   // this device's copies for cases the page no longer has (never shown, never sent)
    teams: new Map(),
    answers: new Map(),     // case id -> answer document
    status: new Map(),      // case id -> "saved" | "saving" | "device" | "error"
    marks: new Map(),       // case id -> marks document (only cases with a mark or a comment)
    mstatus: new Map(),     // case id -> status of its marks document, same values as status
    sessionTaps: new Set(), // case ids tapped this visit before the db was ready (written once it loads)
    mSessionTaps: new Set(),// the same for marks and comments
    store: "connecting",    // "connecting" | "loading" | "db" | "device" | "load_failed"
    db: null,
    idx: 0,
    view: "case",
    undo: [],
    filters: { state: "all", event: "", match: "", answer: "" },   // state: all | unanswered | answered | marked
    ui: { reveal: new Set() },   // reveal: cases whose software-hidden photos the owner asked to see
  };

  const $ = (id) => document.getElementById(id);

  /* ------------------------------------------------------------------ small helpers */

  function el(tag, attrs, ...kids) {
    const n = document.createElement(tag);
    if (attrs) {
      for (const [k, v] of Object.entries(attrs)) {
        if (v === null || v === undefined || v === false) continue;
        if (k === "class") n.className = v;
        else if (k === "text") n.textContent = v;
        else if (k === "style") n.setAttribute("style", v);
        else if (k.startsWith("on")) n.addEventListener(k.slice(2), v);
        else n.setAttribute(k, v === true ? "" : String(v));
      }
    }
    for (const kid of kids) {
      if (kid === null || kid === undefined || kid === false) continue;
      n.appendChild(typeof kid === "string" ? document.createTextNode(kid) : kid);
    }
    return n;
  }

  function fmtS(s) {
    return (Math.round(Number(s) * 10) / 10).toFixed(1);
  }

  function safeImg(path) {
    return typeof path === "string" && /^(cases|teams)\/[A-Za-z0-9_.-]+\.jpg$/.test(path) ? path : null;
  }

  function safeHttps(url) {
    return typeof url === "string" && url.startsWith("https://") ? url : null;
  }

  function lsGet(key) {
    try { return window.localStorage.getItem(key); } catch (e) { return null; }
  }

  function lsSet(key, value) {
    try { window.localStorage.setItem(key, value); return true; } catch (e) { return false; }
  }

  function allianceName(a) {
    return a === "red" ? "Red alliance" : a === "blue" ? "Blue alliance" : String(a);
  }

  /* ------------------------------------------------------------------ answers: validation, local mirror */

  function cleanAnswer(id, d) {
    if (!d || typeof d !== "object") return null;
    const c = S.byId.get(id);
    if (!c) return null;
    const kind = String(d.answer_kind || "");
    if (!KINDS.includes(kind)) return null;
    let team = d.answer_team === null || d.answer_team === undefined ? null : Number(d.answer_team);
    if (kind === "team" && !Number.isFinite(team)) return null;
    if (kind !== "team") team = null;
    return {
      case_id: id,
      match: c.match,
      alliance: c.alliance,
      slot: c.slot,
      bumper_team: c.bumper_team,
      visual_team: c.visual_team,
      answer_kind: kind,
      answer_team: team,
      note: typeof d.note === "string" ? d.note.slice(0, 1000) : "",
      answered_at: typeof d.answered_at === "string" ? d.answered_at : "",
      page_version: typeof d.page_version === "string" ? d.page_version : "",
    };
  }

  function loadLocal() {
    const raw = lsGet(LS_ANSWERS);
    if (!raw) return;
    try {
      const obj = JSON.parse(raw);
      const a = obj && obj.answers ? obj.answers : {};
      for (const [id, d] of Object.entries(a)) {
        if (!S.byId.has(id)) { S.otherLocal.answers[id] = d; continue; }   // a case this page no longer has: kept as is
        const clean = cleanAnswer(id, d);
        if (clean) {
          S.answers.set(id, clean);
          S.status.set(id, "device");
        }
      }
    } catch (e) {
      /* a damaged mirror is ignored; it is never overwritten until the owner answers again */
    }
  }

  function mirrorLocal() {
    const answers = Object.assign({}, S.otherLocal.answers);   // device copies for cases no longer on the page stay
    for (const [id, d] of S.answers) answers[id] = d;
    return lsSet(LS_ANSWERS, JSON.stringify({ version: 1, saved_at: new Date().toISOString(), answers }));
  }

  /* ------------------------------------------------------------------ marks and comments: validation, local mirror */

  /* the marks document as stored: frames are checked against the case's own crops, positions are recomputed;
     a crop holds at most one mark ("no robot" wins if a damaged document has both) */
  function pickCrops(c, frames, except) {
    const set = new Set(frames);
    const out = [];
    (c.crops || []).forEach((x, i) => {
      if (set.has(x.frame) && !(except && except.has(x.frame))) out.push({ frame: x.frame, moment: i + 1 });
    });
    out.sort((a, b) => a.frame - b.frame);
    return out;
  }

  function buildMarks(c, frames, cantFrames, comment, updatedAt, pageVersion) {
    const crops = c.crops || [];
    const marked = pickCrops(c, frames, null);
    const cant = pickCrops(c, cantFrames, new Set(marked.map((m) => m.frame)));
    return {
      case_id: c.id,
      match: c.match,
      alliance: c.alliance,
      slot: c.slot,
      no_robot_frames: marked.map((m) => m.frame),
      no_robot_moments: marked.map((m) => m.moment),
      cant_tell_frames: cant.map((m) => m.frame),
      cant_tell_moments: cant.map((m) => m.moment),
      crops_total: crops.length,
      comment: String(comment || "").slice(0, 1000),
      updated_at: updatedAt,
      page_version: pageVersion,
    };
  }

  function cleanMarks(id, d) {
    if (!d || typeof d !== "object") return null;
    const c = S.byId.get(id);
    if (!c) return null;
    const nums = (v) => (Array.isArray(v) ? v.map(Number).filter(Number.isFinite) : []);
    const m = buildMarks(c, nums(d.no_robot_frames), nums(d.cant_tell_frames),   // missing (older shape) = none
      typeof d.comment === "string" ? d.comment : "",
      typeof d.updated_at === "string" ? d.updated_at : "", typeof d.page_version === "string" ? d.page_version : "");
    return marksNonEmpty(m) ? m : null;
  }

  function loadLocalMarks() {
    const raw = lsGet(LS_MARKS);
    if (!raw) return;
    try {
      const obj = JSON.parse(raw);
      const a = obj && obj.marks ? obj.marks : {};
      for (const [id, d] of Object.entries(a)) {
        if (!S.byId.has(id)) { S.otherLocal.marks[id] = d; continue; }
        const clean = cleanMarks(id, d);
        if (clean) {
          S.marks.set(id, clean);
          S.mstatus.set(id, "device");
        }
      }
    } catch (e) {
      /* a damaged mirror is ignored, as for answers */
    }
  }

  function mirrorMarks() {
    const marks = Object.assign({}, S.otherLocal.marks);
    for (const [id, d] of S.marks) marks[id] = d;
    return lsSet(LS_MARKS, JSON.stringify({ version: 1, saved_at: new Date().toISOString(), marks }));
  }

  /* the case's comment: the marks document's, else an older page's answer note (shown only, never copied on load) */
  function commentFor(id) {
    const m = S.marks.get(id);
    if (m) return m.comment;
    const a = S.answers.get(id);
    return a && a.note && LEGACY_NOTE_VERSIONS.has(a.page_version) ? a.note : "";
  }

  function marksNonEmpty(m) {
    return !!(m.no_robot_frames.length || m.cant_tell_frames.length || m.comment);
  }

  function markedFrames(id) {
    const m = S.marks.get(id);
    return new Set(m ? m.no_robot_frames : []);
  }

  function cantTellFrames(id) {
    const m = S.marks.get(id);
    return new Set(m ? m.cant_tell_frames : []);
  }

  /* the mark on one crop: "no_robot", "cant_tell" or null */
  function markOf(id, frame) {
    if (markedFrames(id).has(frame)) return "no_robot";
    if (cantTellFrames(id).has(frame)) return "cant_tell";
    return null;
  }

  function hasMarks(id) {
    return markedFrames(id).size > 0 || cantTellFrames(id).size > 0 || !!commentFor(id);
  }

  /* the software's verdict on one photo (crop.auto, from the photo filter): hidden unless the owner marked it */
  function autoHides(c, x) {
    return !!(x && x.auto && x.auto.hide === true) && !markOf(c.id, x.frame);
  }

  /* set aside by software (cases.json set_aside, version g): nothing to judge, so out of the queue; still listed and answerable */
  function aside(c) {
    return !!(c && c.set_aside);
  }

  function asideText(c) {
    const t = c && c.set_aside && c.set_aside.text;
    return typeof t === "string" && t ? t : "nothing to judge";
  }

  /* the queue case one step from case index i (dir -1 or +1), or -1; from a set-aside case, steps are taken from
     the queue case that followed it (Skip goes there, Back to the one before it) */
  function stepFrom(i, dir) {
    let k = i;
    const c = S.cases[i];
    if (aside(c)) {
      const r = c.set_aside.resume_id ? S.cases.findIndex((x) => x.id === c.set_aside.resume_id && !aside(x)) : -1;
      if (r >= 0) {
        if (dir > 0) return r;
        k = r;
      } else {
        k = S.queueN;   // nothing followed it: Back goes to the last queue case, Skip has nowhere to go
        if (dir > 0) return -1;
      }
    }
    for (let j = k + dir; j >= 0 && j < S.cases.length; j += dir) if (!aside(S.cases[j])) return j;
    return -1;
  }

  /* "1 no robot · 1 can't tell" (empty when no photo is marked) */
  function tallyText(id) {
    const parts = [];
    const n = markedFrames(id).size, k = cantTellFrames(id).size;
    if (n) parts.push(n + " no robot");
    if (k) parts.push(k + " can't tell");
    return parts.join(" · ");
  }

  /* ------------------------------------------------------------------ db */

  function startDb() {
    const c = window.claude;
    if (!c || typeof c.use !== "function") {
      S.store = "device";
      renderStore();
      return;
    }
    let p;
    try { p = c.use("db"); } catch (e) { p = Promise.resolve(null); }
    Promise.resolve(p).then(
      (db) => {
        if (!db) {
          S.store = "device";
          renderStore();
          return;
        }
        S.db = db;
        loadFromDb();
      },
      () => {
        S.store = "device";
        renderStore();
      }
    );
  }

  function loadFromDb() {
    S.store = "loading";
    renderStore();
    let timer = null;
    const limit = new Promise((_, reject) => {
      timer = setTimeout(() => reject(new Error("timed out after 10 s")), LOAD_LIMIT_MS);
    });
    let qa, qm;
    try { qa = S.db.collection("answers").get(); } catch (e) { qa = Promise.reject(e); }
    try { qm = S.db.collection("marks").get(); } catch (e) { qm = Promise.reject(e); }
    Promise.race([Promise.all([qa, qm]), limit]).then(
      ([sa, sm]) => {
        clearTimeout(timer);
        mergeFromDb(sa && Array.isArray(sa.docs) ? sa.docs : []);
        mergeMarksFromDb(sm && Array.isArray(sm.docs) ? sm.docs : []);
        S.store = "db";
        flushSessionTaps();
        renderStore();
        refreshAll();
      },
      (err) => {
        clearTimeout(timer);
        console.warn("could not load saved answers:", err && err.message ? err.message : err);
        S.store = "load_failed";
        renderStore();
      }
    );
  }

  function snapDocs(docs) {
    const out = [];
    for (const snap of docs) {
      if (!snap || snap.exists !== true) continue;
      let data;
      try { data = snap.data(); } catch (e) { continue; }
      const id = data && typeof data.case_id === "string" ? data.case_id : (snap.id || "");
      out.push([id, data]);
    }
    return out;
  }

  function mergeFromDb(docs) {
    const fromDb = new Map();
    for (const [id, data] of snapDocs(docs)) {
      const clean = cleanAnswer(id, data);
      if (clean) fromDb.set(id, clean);
    }
    for (const [id, d] of fromDb) {
      if (S.sessionTaps.has(id)) continue;                     // tapped this visit: that tap wins
      const local = S.answers.get(id);
      if (local && local.answered_at > d.answered_at && !sameAnswer(local, d)) {
        S.status.set(id, "device");                            // newer answer kept on this device only
        continue;
      }
      S.answers.set(id, d);
      S.status.set(id, "saved");
    }
    for (const id of S.answers.keys()) {
      if (!fromDb.has(id) && !S.sessionTaps.has(id)) S.status.set(id, "device");
    }
    mirrorLocal();
  }

  function sameMarks(a, b) {
    return a.comment === b.comment && a.no_robot_frames.join(",") === b.no_robot_frames.join(",") &&
      a.cant_tell_frames.join(",") === b.cant_tell_frames.join(",");
  }

  function mergeMarksFromDb(docs) {
    const fromDb = new Map();
    for (const [id, data] of snapDocs(docs)) {
      const clean = cleanMarks(id, data);
      if (clean) fromDb.set(id, clean);
    }
    for (const [id, d] of fromDb) {
      if (S.mSessionTaps.has(id)) continue;
      const local = S.marks.get(id);
      if (local && local.updated_at > d.updated_at && !sameMarks(local, d)) {
        S.mstatus.set(id, "device");
        continue;
      }
      S.marks.set(id, d);
      S.mstatus.set(id, "saved");
    }
    for (const id of S.marks.keys()) {
      if (!fromDb.has(id) && !S.mSessionTaps.has(id)) S.mstatus.set(id, "device");
    }
    mirrorMarks();
  }

  function sameAnswer(a, b) {
    return a.answer_kind === b.answer_kind && a.answer_team === b.answer_team && a.note === b.note;
  }

  function flushSessionTaps() {
    for (const id of S.sessionTaps) {
      const d = S.answers.get(id);
      if (d) enqueue(id, { type: "set", doc: d });
      /* an answer tapped and undone before loading finished is simply not written */
    }
    S.sessionTaps.clear();
    for (const id of S.mSessionTaps) {
      const m = S.marks.get(id);
      enqueue(id, m ? { type: "set", doc: m } : { type: "delete" }, "marks");
    }
    S.mSessionTaps.clear();
  }

  const queues = new Map();   // one write at a time per document; the latest wish wins

  /* kind "answers" (default) or "marks": the collection, and which status map the result goes to */
  function enqueue(id, op, kind) {
    kind = kind || "answers";
    const key = kind + "/" + id;
    let q = queues.get(key);
    if (!q) {
      q = { busy: false, next: null };
      queues.set(key, q);
    }
    q.next = op;
    if (!q.busy) pump(id, kind, q);
  }

  async function pump(id, kind, q) {
    q.busy = true;
    while (q.next) {
      const op = q.next;
      q.next = null;
      setStatus(id, "saving", kind);
      try {
        const ref = S.db.doc(kind + "/" + id);
        if (op.type === "set") await ref.set(op.doc);
        else await ref.delete();
        if (!q.next) setStatus(id, op.type === "set" ? "saved" : null, kind);
      } catch (e) {
        console.warn("saving", kind, id, "failed:", e && e.message ? e.message : e);
        if (!q.next) setStatus(id, "error", kind);
      }
    }
    q.busy = false;
  }

  function setStatus(id, st, kind) {
    const map = kind === "marks" ? S.mstatus : S.status;
    if (st) map.set(id, st);
    else map.delete(id);
    refreshStatus(id);
  }

  /* retry a failed write: the document as it stands now, or its deletion */
  function retry(id, kind) {
    if (kind === "marks") {
      const m = S.marks.get(id);
      enqueue(id, m ? { type: "set", doc: m } : { type: "delete" }, "marks");
    } else {
      enqueue(id, { type: "set", doc: S.answers.get(id) });
    }
  }

  /* ------------------------------------------------------------------ answering, undo */

  function applyAnswer(id, doc) {
    if (doc) S.answers.set(id, doc);
    else S.answers.delete(id);
    const mirrored = mirrorLocal();
    if (!mirrored) console.warn("could not keep a copy on this device");
    if (S.store === "db") {
      enqueue(id, doc ? { type: "set", doc } : { type: "delete" });
    } else {
      if (S.store === "connecting" || S.store === "loading") S.sessionTaps.add(id);
      setStatus(id, doc ? "device" : null);
    }
    renderProgress();
  }

  function answerCurrent(kind, team) {
    const c = S.cases[S.idx];
    if (!c) return;
    const prev = S.answers.get(c.id) || null;
    const doc = {
      case_id: c.id,
      match: c.match,
      alliance: c.alliance,
      slot: c.slot,
      bumper_team: c.bumper_team,
      visual_team: c.visual_team,
      answer_kind: kind,
      answer_team: kind === "team" ? Number(team) : null,
      note: commentFor(c.id),          // the case's comment as it stands at the tap
      answered_at: new Date().toISOString(),
      page_version: PAGE_VERSION,
    };
    S.undo.push({ id: c.id, prev });
    applyAnswer(c.id, doc);
    showToast(c, doc);
    const next = nextUnanswered(S.idx);
    goTo(next === -1 ? S.idx : next);
    if (next === -1) {
      S.ui.allDone = true;
      renderCase();
    }
  }

  /* ------------------------------------------------------------------ marks and comments: changing them */

  function applyMarks(id, doc) {
    if (doc) S.marks.set(id, doc);
    else S.marks.delete(id);
    if (!mirrorMarks()) console.warn("could not keep a copy of the marks on this device");
    if (S.store === "db") {
      enqueue(id, doc ? { type: "set", doc } : { type: "delete" }, "marks");
    } else {
      if (S.store === "connecting" || S.store === "loading") S.mSessionTaps.add(id);
      setStatus(id, doc ? "device" : null, "marks");
    }
  }

  function changeMarks(c, frames, cantFrames, comment) {
    const doc = buildMarks(c, [...frames], [...cantFrames], comment, new Date().toISOString(), PAGE_VERSION);
    applyMarks(c.id, marksNonEmpty(doc) ? doc : null);
    refreshMarksUI(c.id);
  }

  /* kind "no_robot" or "cant_tell": tapping the mark a photo has clears it; tapping the other one switches to it */
  function toggleMark(c, frame, kind, fromZoom) {
    const nr = markedFrames(c.id), ct = cantTellFrames(c.id);
    const on = markOf(c.id, frame) === kind;
    nr.delete(frame);
    ct.delete(frame);
    if (!on) (kind === "no_robot" ? nr : ct).add(frame);
    changeMarks(c, nr, ct, commentFor(c.id));
    if (!on) advanceAfterMark(c, frame, !!fromZoom);   // setting a mark moves on; undoing one does not
  }

  /* after a photo mark: the next photo (in gallery order) with no mark yet, after a short beat so the mark is seen;
     on the last photo, or when every later photo is marked, it stays */
  function advanceAfterMark(c, frame, fromZoom) {
    const m = S.ui.marksCtx;
    if (!m || m.id !== c.id) return;
    const i = m.order.indexOf(frame);
    if (i < 0) return;
    let j = -1;
    for (let k = i + 1; k < m.order.length; k++) {
      if (!markOf(c.id, m.order[k])) { j = k; break; }
    }
    if (j < 0) return;
    clearTimeout(S.ui.advanceTimer);
    S.ui.advanceTimer = setTimeout(() => {
      if (S.ui.marksCtx !== m || S.view !== "case") return;
      if (fromZoom) {
        if ($("zoom").hidden || !Z.mark || Z.mark.frame !== frame) return;
        const s = m.slides.get(m.order[j]);
        if (s) openZoom(c.sheet, s.x, s.zoomCap, { c, frame: m.order[j] });
      }
      if (m.sc) m.sc.to(j);
    }, 250);
  }

  function saveComment(c, text) {
    const comment = String(text || "").trim().slice(0, 1000);
    const anyMark = markedFrames(c.id).size || cantTellFrames(c.id).size;
    if (comment === commentFor(c.id) && S.marks.has(c.id) === !!(anyMark || comment)) return;
    changeMarks(c, markedFrames(c.id), cantTellFrames(c.id), comment);
  }

  function undoLast() {
    const u = S.undo.pop();
    if (!u) return;
    applyAnswer(u.id, u.prev);
    hideToast();
    const i = S.cases.findIndex((c) => c.id === u.id);
    S.view = "case";
    goTo(i >= 0 ? i : S.idx);
  }

  /* the next unanswered queue case after index from (set-aside cases are never landed on) */
  function nextUnanswered(from) {
    const n = S.cases.length;
    if (!n) return -1;
    let start = from;
    if (aside(S.cases[from])) {
      const r = stepFrom(from, 1);
      start = r >= 0 ? r - 1 : from;
    }
    for (let k = 1; k <= n; k++) {
      const i = (((start + k) % n) + n) % n;
      if (!aside(S.cases[i]) && !S.answers.has(S.cases[i].id)) return i;
    }
    return -1;
  }

  /* ------------------------------------------------------------------ labels */

  function answerLabel(d) {
    if (!d) return "";
    if (d.answer_kind === "team") return "Team " + d.answer_team;
    if (d.answer_kind === "cannot_tell") return "Can't tell";
    return "Not a robot / bad track";
  }

  function statusLabel(id, kind) {
    const marks = kind === "marks";
    const st = (marks ? S.mstatus : S.status).get(id);
    if (st === "saving") return { text: "Saving…", cls: "" };
    if (st === "error") return { text: "Not saved", cls: "bad" };
    if (!(marks ? S.marks : S.answers).has(id)) return { text: "", cls: "" };
    if (st === "saved") return { text: "Saved", cls: "ok" };
    if ((marks ? S.mSessionTaps : S.sessionTaps).has(id) && (S.store === "connecting" || S.store === "loading")) {
      return { text: "On this device, saving once connected", cls: "" };
    }
    return { text: "Only on this device", cls: "bad" };
  }

  function agentLabel(c) {
    const j = c.agent && c.agent.judged_right;
    if (j === "visual") return "the visual matcher was right (" + (c.visual_team === null ? "unnamed" : c.visual_team) + ")";
    if (j === "bumper") return "the bumper reader was right (" + c.bumper_team + ")";
    return "could not tell";
  }

  function groupLabel(g) {
    if (g === "set_aside") return "Set aside: nothing to judge (software)";
    if (g === "unsettled") return "No agent could settle these";
    return "A Claude agent judged these from stills (shown after you answer)";
  }

  function crowdFor(c, team) {
    const tags = [];
    if (c.bumper_team === team) tags.push(el("span", { class: "chip chip-b", text: "bumper reader" }));
    if (c.visual_team === team) tags.push(el("span", { class: "chip chip-v", text: "visual matcher" }));
    if (!tags.length) tags.push(el("span", { class: "chip chip-n", text: "neither method" }));
    return tags;
  }

  /* ------------------------------------------------------------------ sheet cells */

  function cellView(sheet, cell, alt) {
    const src = safeImg(sheet);
    const box = el("div", { class: "cell", style: "aspect-ratio: " + cell.w + " / " + cell.h });
    if (!src || !(cell._sheetW > 0) || !(cell.w > 0) || !(cell.h > 0)) return box;
    /* the whole sheet, scaled so one cell fills the box, shifted so that cell shows */
    const img = el("img", { src, alt: alt || "", loading: "lazy", decoding: "async", draggable: "false" });
    img.style.width = (cell._sheetW / cell.w) * 100 + "%";
    img.style.left = (-cell.x / cell.w) * 100 + "%";
    img.style.top = (-cell.y / cell.h) * 100 + "%";
    box.appendChild(img);
    return box;
  }

  function withSheet(cell, w, h) {
    return Object.assign({}, cell, { _sheetW: w, _sheetH: h });
  }

  /* ------------------------------------------------------------------ zoom */

  const Z = { level: 1, sheet: null, cell: null, mark: null };

  /* mark: { c, frame } when the zoomed photo is one of the top crops, so it can be marked there too */
  function openZoom(sheet, cell, caption, mark) {
    Z.sheet = sheet;
    Z.cell = cell;
    Z.level = 1;
    Z.mark = mark || null;
    $("zoom-caption").textContent = caption || "";
    $("zoom").hidden = false;
    document.body.style.overflow = "hidden";
    drawZoom();
    $("zoom-close").focus();
  }

  function fillZoomMark() {
    const b = $("zoom-norobot"), t = $("zoom-canttell");
    b.hidden = t.hidden = !Z.mark;
    if (!Z.mark) return;
    const mk = markOf(Z.mark.c.id, Z.mark.frame);
    const nr = mk === "no_robot", ct = mk === "cant_tell";
    b.textContent = nr ? "Undo no robot" : "No robot";
    b.setAttribute("aria-pressed", nr ? "true" : "false");
    b.setAttribute("aria-label", nr ? "This photo is marked no robot; tap to undo" : "Mark this photo: no robot");
    b.classList.toggle("on", nr);
    t.textContent = ct ? "Undo can't tell" : "Can't tell";
    t.setAttribute("aria-pressed", ct ? "true" : "false");
    t.setAttribute("aria-label", ct ? "This photo is marked can't tell; tap to undo" :
      "Mark this photo: can't tell what is in the corners (does not answer the case)");
    t.classList.toggle("on", ct);
    $("zoom-stage").classList.toggle("marked", nr);
    $("zoom-stage").classList.toggle("cant", ct);
  }

  function drawZoom() {
    const stage = $("zoom-stage");
    stage.textContent = "";
    const bar = (document.querySelector(".zoom-bar") || {}).offsetHeight || 60;
    const vw = window.innerWidth, vh = window.innerHeight - bar;
    const aspect = Z.cell.w / Z.cell.h;
    const fit = Math.max(120, Math.min(vw, vh * aspect));
    stage.style.width = Math.round(fit * Z.level) + "px";
    stage.classList.toggle("zoomed", Z.level > 1);
    const v = cellView(Z.sheet, Z.cell, "zoomed photo");
    v.addEventListener("click", () => {
      Z.level = Z.level > 1 ? 1 : 2.5;
      drawZoom();
    });
    stage.appendChild(v);
    $("zoom-toggle").textContent = Z.level > 1 ? "Fit" : "Zoom in";
    fillZoomMark();
    const sc = $("zoom-scroll");
    requestAnimationFrame(() => {   // start a zoomed view at its centre, where the robot is
      sc.scrollLeft = Math.max(0, (sc.scrollWidth - sc.clientWidth) / 2);
      sc.scrollTop = Math.max(0, (sc.scrollHeight - sc.clientHeight) / 2);
    });
  }

  function closeZoom() {
    $("zoom").hidden = true;
    $("zoom-stage").textContent = "";
    Z.mark = null;
    document.body.style.overflow = "";
  }

  /* ------------------------------------------------------------------ sideways scrollers */

  function scroller(strip, countEl, total, label, range) {
    let ticking = false;
    function visible() {   // how many items fit side by side (1 for the crop gallery)
      if (!range) return 1;
      const kids = strip.querySelectorAll("[data-snap]");
      if (kids.length < 2) return 1;
      const step = kids[1].offsetLeft - kids[0].offsetLeft;
      if (!(step > 0)) return 1;
      return Math.max(1, Math.min(kids.length, Math.floor((strip.clientWidth + 8) / step)));
    }
    function text(i) {
      const v = visible();
      const first = Math.max(0, Math.min(i, total - v));
      const last = Math.min(total, first + v);
      return (v > 1 && last > first + 1 ? (first + 1) + "–" + last : String(first + 1)) + " of " + total + lab();
    }
    function lab() {   // label may be a function, for a count that also shows the "no robot" tally
      const l = typeof label === "function" ? label() : label;
      return l ? " " + l : "";
    }
    function index() {
      const kids = strip.querySelectorAll("[data-snap]");
      if (!kids.length) return 0;
      const x = strip.scrollLeft;
      let best = 0, bestD = Infinity;
      kids.forEach((k, i) => {
        const d = Math.abs(k.offsetLeft - strip.firstElementChild.offsetLeft - x);
        if (d < bestD) { bestD = d; best = i; }
      });
      return best;
    }
    function update() {
      ticking = false;
      if (target !== null) return;
      if (countEl) countEl.textContent = text(index());
    }
    strip.addEventListener("scroll", () => {
      if (!ticking) { ticking = true; requestAnimationFrame(update); }
    }, { passive: true });
    let target = null, settle = null;   // so quick repeated taps keep counting during a smooth scroll
    function go(delta, abs) {
      const kids = strip.querySelectorAll("[data-snap]");
      const base = target === null ? index() : target;
      const i = Math.max(0, Math.min(kids.length - visible(), abs === undefined ? base + delta : abs));
      const k = kids[i];
      if (!k) return;
      target = i;
      clearTimeout(settle);
      settle = setTimeout(() => { target = null; }, 700);
      if (countEl) countEl.textContent = text(i);
      strip.scrollTo({ left: k.offsetLeft - strip.firstElementChild.offsetLeft, behavior: "smooth" });
    }
    update();
    const refresh = () => { if (countEl) countEl.textContent = text(target === null ? index() : target); };
    return { prev: () => go(-1), next: () => go(1), to: (i) => go(0, i), update, refresh,
      index: () => (target === null ? index() : target) };
  }

  /* ------------------------------------------------------------------ case view */

  function eventShort(c) {
    return c.event === "2026dal" ? "Daly" : "Ontario";
  }

  function matchShort(c) {
    const m = String(c.match || "");
    let r = /_qm(\d+)$/.exec(m);
    if (r) return "Q" + r[1];
    r = /_sf(\d+)m\d+$/.exec(m);
    if (r) return "Playoff " + r[1];
    return String(c.match_label || m);
  }

  function tagText(c, team) {
    const tags = [];
    if (c.bumper_team === team) tags.push("bumper reader");
    if (c.visual_team === team) tags.push("visual matcher");
    return tags.length ? tags.join(" + ") : "neither";
  }

  function renderBar(c, ans) {
    const box = $("bar-teams");
    box.textContent = "";
    c.teams.forEach((t, i) => {
      const chosen = !!(ans && ans.answer_kind === "team" && ans.answer_team === t);
      const tag = tagText(c, t);
      const kind = c.bumper_team === t ? " tag-b" : c.visual_team === t ? " tag-v" : " tag-n";
      const b = el("button", { type: "button", class: "team-btn" + (chosen ? " chosen" : ""),
        "aria-pressed": chosen ? "true" : "false",
        "aria-label": "Team " + t + ", " + (tag === "neither" ? "named by neither method" : "named by the " + tag) +
          " (key " + (i + 1) + ")" },
        el("span", { class: "team-btn-num", text: String(t) }),
        el("span", { class: "team-btn-tag" + kind, text: tag }));
      b.addEventListener("click", () => answerCurrent("team", t));
      box.appendChild(b);
    });
    for (const [id, kind] of [["btn-cannot", "cannot_tell"], ["btn-notrobot", "not_a_robot"]]) {
      const chosen = !!(ans && ans.answer_kind === kind);
      $(id).classList.toggle("chosen", chosen);
      $(id).setAttribute("aria-pressed", chosen ? "true" : "false");
    }
    $("btn-back").disabled = stepFrom(S.idx, -1) < 0;
    $("btn-skip").disabled = stepFrom(S.idx, 1) < 0;
    syncBarHeight();
  }

  function renderCase() {
    const root = $("case-view");
    root.textContent = "";
    S.ui.marksCtx = null;
    const c = S.cases[S.idx];
    if (!c) return;
    lsSet(LS_POS, c.id);
    const ans = S.answers.get(c.id) || null;
    $("top-pos").textContent = aside(c) ? "Set aside" : "Case " + c.order + " of " + S.queueN;

    if (S.ui.allDone) {
      S.ui.allDone = false;
      root.appendChild(el("div", { class: "panel done-box" },
        el("h2", { text: "Every case has an answer" }),
        el("p", { text: "You can still go back through any case, change an answer, or copy your answers from the list." })));
    }

    if (aside(c)) {
      root.appendChild(el("p", { class: "panel aside-note" },
        "Set aside by software: " + asideText(c) + ". It is not in the " + S.queueN +
        " cases you step through and not counted; you can still answer it here."));
    }

    const grid = el("div", { class: "case-grid" });
    root.appendChild(grid);

    /* compact header: one line */
    grid.appendChild(el("div", { class: "case-head" },
      el("h1", { text: eventShort(c) + " " + matchShort(c) + " · " + (c.alliance === "red" ? "Red" : c.alliance === "blue" ? "Blue" : String(c.alliance)) +
        " · " + (Number(c.seconds) < 10 ? fmtS(c.seconds) : Math.round(Number(c.seconds))) + " s" })));

    /* crops: a square capped to part of the screen height, count and Previous/Next on the image.
       Photos the software found no robot in (crop.auto.hide) are left out unless the owner marked them or asked to
       see them; the software's verdict is only shown, never saved as the owner's. */
    const crops = (c.crops || []).map((x) => withSheet(x, c.sheet_w, c.sheet_h));
    const cropSec = el("section", { class: "crops", "aria-label": "Crops of the robot in question" });
    const revealed = S.ui.reveal.has(c.id);
    const softHidden = crops.filter((x) => autoHides(c, x));
    const shown = crops.filter((x) => revealed || !autoHides(c, x));
    S.ui.marksCtx = { id: c.id, c, slides: new Map(), order: [], sc: null, commentText: null, marksState: null };
    if (shown.length) {
      const box = el("div", { class: "crop-box" });
      const strip = el("div", { class: "gallery" });
      const slides = S.ui.marksCtx.slides;   // frame -> its photo wrapper and toggles
      crops.forEach((x, i) => {
        if (!shown.includes(x)) return;
        const cap = el("figcaption", { class: "slide-cap" }, "match " + fmtS(x.match_s) + " s");   // match time only (version f)
        if (x.boxes_differ) cap.appendChild(document.createTextNode(" · pink corners: the visual matcher's box is elsewhere"));
        const zoomCap = c.match_label + ", moment " + (i + 1) + " of " + crops.length + " · " +
          "match " + fmtS(x.match_s) + " s" +
          (x.boxes_differ ? " · pink corners: the visual matcher's box at this moment is somewhere else" : "");
        const btn = el("button", { type: "button", class: "cell-btn", "aria-label": "Zoom moment " + (i + 1) },
          cellView(c.sheet, x, "Robot in question, moment " + (i + 1)));
        btn.addEventListener("click", () => openZoom(c.sheet, x, zoomCap, { c, frame: x.frame }));
        /* "no robot" or "can't tell" for this one photo: neither answers the case; tap again to undo */
        const toggle = el("button", { type: "button", class: "nr-toggle", "aria-pressed": "false" }, "No robot");
        toggle.addEventListener("click", () => toggleMark(c, x.frame, "no_robot", false));
        const cant = el("button", { type: "button", class: "nr-toggle ct-toggle", "aria-pressed": "false" }, "Can't tell");
        cant.addEventListener("click", () => toggleMark(c, x.frame, "cant_tell", false));
        const label = el("div", { class: "nr-label", "aria-hidden": "true", text: "No robot in this photo" });
        const ctLabel = el("div", { class: "ct-label", "aria-hidden": "true", text: "Can't tell from this photo" });
        const pills = el("div", { class: "mark-pills" }, toggle, cant);
        const wrap = el("div", { class: "slide-img" }, btn, label, ctLabel, pills);
        const soft = el("div", { class: "soft-tag", text: "Hidden by software" });
        wrap.appendChild(soft);
        slides.set(x.frame, { wrap, toggle, cant, soft, moment: i + 1, x, zoomCap });
        S.ui.marksCtx.order.push(x.frame);
        strip.appendChild(el("figure", { class: "slide", "data-snap": "1" }, wrap, cap));
      });
      const count = el("span", { class: "crop-count", "aria-live": "polite" });
      box.appendChild(strip);
      const tally = () => {
        const t = tallyText(c.id);
        return t ? "· " + t : "";
      };
      const sc = scroller(strip, count, shown.length, tally);
      S.ui.marksCtx.sc = sc;
      if (shown.length > 1) {
        box.appendChild(el("button", { type: "button", class: "crop-nav crop-prev", onclick: sc.prev, "aria-label": "Previous moment" }, "‹"));
        box.appendChild(el("button", { type: "button", class: "crop-nav crop-next", onclick: sc.next, "aria-label": "Next moment" }, "›"));
      }
      box.appendChild(count);
      cropSec.appendChild(box);
    } else if (!crops.length) {
      cropSec.appendChild(el("p", { class: "panel", text: "No crops could be cut for this case." }));
    }
    if (softHidden.length) {
      const all = softHidden.length === crops.length;
      const toggleReveal = () => {
        if (revealed) S.ui.reveal.delete(c.id);
        else S.ui.reveal.add(c.id);
        renderCase();
      };
      const n = softHidden.length;
      const what = all ? "Software found no robot in any photo of this case" :
        n + " photo" + (n === 1 ? "" : "s") + " hidden: software found no robot";
      cropSec.appendChild(el("p", { class: "soft-line" + (all && !revealed ? " soft-all" : "") },
        (revealed ? (all ? what + " (shown, marked \u201chidden by software\u201d)" : n + " photo" + (n === 1 ? "" : "s") +
          " the software found no robot in " + (n === 1 ? "is" : "are") + " shown") : what) + ".",
        el("button", { type: "button", class: "btn btn-small", onclick: toggleReveal }, revealed ? "Hide" : (all ? "Show photos" : "Show"))));
    }
    grid.appendChild(cropSec);

    /* reference photos, directly under the crops */
    grid.appendChild(renderLibrary(c));

    /* the owner's comment, and the saved state of the marks and comment */
    const commentText = el("p", { class: "comment-text" });
    const marksState = el("p", { class: "marks-state" });
    const commentSec = el("section", { class: "comment-block", "aria-label": "Your comment and marks" },
      el("div", { class: "comment-head" },
        el("span", { class: "comment-title", text: "Your comment" }),
        el("button", { type: "button", class: "btn btn-small", onclick: openComment }, "Edit")),
      commentText, marksState);
    grid.appendChild(commentSec);
    if (!S.ui.marksCtx) S.ui.marksCtx = { id: c.id, c, slides: new Map(), sc: null };
    Object.assign(S.ui.marksCtx, { commentSec, commentText, marksState });

    /* everything else, below */
    const details = el("section", { class: "details" });
    grid.appendChild(details);

    if (c.wide && c.wide.in_match) {            // a field view outside match time is never shown
      const w = withSheet(c.wide, c.sheet_w, c.sheet_h);
      const btn = el("button", { type: "button", class: "cell-btn", "aria-label": "Zoom the field view" },
        cellView(c.sheet, w, "Field view with the robot ringed"));
      btn.addEventListener("click", () => openZoom(c.sheet, w, "Where on the field, match " + fmtS(w.match_s) + " s"));
      details.appendChild(el("figure", { class: "wide" }, btn,
        el("figcaption", { class: "wide-cap", text: "Where on the field (yellow ring), match " + fmtS(w.match_s) + " s" })));
    }

    const legend = el("p", { class: "legend" },
      el("b", { text: "White corners" }), " mark the robot in question (where the bumper reader's track is). ",
      el("b", { text: "Pink corners" }), " show the visual matcher's box when it is somewhere else.");
    if (c.visual_box_elsewhere) {
      legend.appendChild(document.createTextNode(" Here it is elsewhere at " + c.visual_box_elsewhere + " of " +
        crops.length + " moments."));
    }
    details.appendChild(legend);

    const sub = el("div", { class: "case-sub" },
      el("div", { text: c.event_name + " · " + c.match_label + " · " + allianceName(c.alliance) + " " + c.slot }),
      el("div", { text: fmtS(c.seconds) + " s stretch · match time " + fmtS(c.match_s_start) +
        " to " + fmtS(c.match_s_end) + " s · video " + fmtS(c.video_s_start) + " s" }));
    if (c.visual_team === null) sub.appendChild(el("div", { text: "The visual matcher left this robot unnamed." }));
    if (c.event === "2026dal") sub.appendChild(el("span", { class: "badge", text: "Flagged Championship match" }));
    details.appendChild(sub);

    const url = safeHttps(c.video_url);
    if (url) {
      details.appendChild(el("a", { class: "watch", href: url, target: "_blank", rel: "noopener noreferrer" },
        "Watch this moment"));
      details.appendChild(el("p", { class: "watch-note", text: "Opens the comparison video at " +
        fmtS(Math.max(0, c.video_s_start - 1)) + " s. Its labels show both names, and its panel shows the earlier Claude check." }));
    }

    /* answer state, and the earlier agent judgement only after answering */
    const stateLine = el("p", { class: "answer-state", id: "answer-state" });
    details.appendChild(stateLine);
    S.ui.stateLine = stateLine;
    S.ui.stateCase = c.id;
    fillStateLine(c.id);

    if (ans) {
      details.appendChild(el("div", { class: "after" },
        el("div", { text: "Earlier, from three stills, a Claude agent said: " + agentLabel(c) +
          (c.agent && c.agent.note ? " (“" + c.agent.note + "”)." : ".") }),
        el("div", { text: "That is a Claude agent's judgement, not a person's. Your answer above is the one recorded as yours." })));
    }

    renderBar(c, ans);
    refreshMarksUI(c.id);
  }

  /* marks and comment on the page as they stand now, without re-rendering (the gallery keeps its place) */
  function refreshMarksUI(id) {
    const m = S.ui.marksCtx;
    const c = S.cases[S.idx];
    if (c && c.id === id) {
      const n = commentFor(id);
      $("btn-comment").classList.toggle("has", !!n);
      $("btn-comment").setAttribute("aria-label", n ? "Comment (this case has one)" : "Comment");
    }
    if (m && m.id === id) {
      for (const [frame, s] of m.slides) {
        const mk = markOf(id, frame);
        const on = mk === "no_robot", ct = mk === "cant_tell";
        s.wrap.classList.toggle("marked", on);
        s.wrap.classList.toggle("cant", ct);
        s.toggle.textContent = on ? "Undo no robot" : "No robot";
        s.toggle.setAttribute("aria-pressed", on ? "true" : "false");
        s.toggle.setAttribute("aria-label", on ? "Moment " + s.moment + " is marked no robot; tap to undo" :
          "Mark moment " + s.moment + " as no robot in this photo");
        s.soft.hidden = !autoHides(m.c, s.x);
        s.cant.textContent = ct ? "Undo can't tell" : "Can't tell";
        s.cant.setAttribute("aria-pressed", ct ? "true" : "false");
        s.cant.setAttribute("aria-label", ct ? "Moment " + s.moment + " is marked can't tell; tap to undo" :
          "Mark moment " + s.moment + ": can't tell from this photo (does not answer the case)");
      }
      if (m.sc) m.sc.refresh();
      if (m.commentSec) {
        const text = commentFor(id);
        m.commentText.textContent = text;
        m.commentSec.querySelector(".comment-head").hidden = !text;
        fillMarksState(id);
      }
    }
    if (Z.mark && Z.mark.c.id === id && !$("zoom").hidden) fillZoomMark();
    if (S.view === "list") renderList();
    refreshUpload();
  }

  function fillMarksState(id) {
    const m = S.ui.marksCtx;
    if (!m || m.id !== id || !m.marksState) return;
    const line = m.marksState;
    line.textContent = "";
    const st = statusLabel(id, "marks");
    const nFrames = markedFrames(id).size, kFrames = cantTellFrames(id).size;
    m.commentSec.hidden = !commentFor(id) && !nFrames && !kFrames && !st.text;   // nothing to show: no empty box
    if (!st.text && !nFrames && !kFrames) return;
    const what = [];
    if (nFrames) what.push(nFrames + " photo" + (nFrames === 1 ? "" : "s") + " marked no robot");
    if (kFrames) what.push((nFrames ? kFrames + " can't tell" : kFrames + " photo" + (kFrames === 1 ? "" : "s") + " marked can't tell"));
    if (S.marks.has(id) && S.marks.get(id).comment) what.push("comment");
    const said = what.length > 1 ? what.slice(0, -1).join(", ") + " and " + what[what.length - 1] : what[0];
    line.appendChild(document.createTextNode((said || "Marks") + (st.text ? " · " : "")));
    if (st.text) line.appendChild(el("span", { class: st.cls, text: st.text }));
    if (S.mstatus.get(id) === "error") {
      line.appendChild(document.createTextNode(" "));
      line.appendChild(el("button", { type: "button", class: "btn btn-small", onclick: () => retry(id, "marks") }, "Try again"));
    }
  }

  /* ------------------------------------------------------------------ comment sheet */

  function openComment() {
    const c = S.cases[S.idx];
    if (!c || S.view !== "case") return;
    S.ui.commentCase = c.id;
    $("sheet-title").textContent = aside(c) ? "Comment on this set-aside case" : "Comment on case " + c.order;
    const ta = $("comment-input");
    ta.value = commentFor(c.id);
    fillCommentCount();
    $("sheet").hidden = false;
    document.body.style.overflow = "hidden";
    ta.focus();
  }

  function fillCommentCount() {
    $("comment-count").textContent = $("comment-input").value.length + " / 1000";
  }

  function closeComment() {
    $("sheet").hidden = true;
    document.body.style.overflow = "";
    S.ui.commentCase = null;
    $("btn-comment").focus();
  }

  function submitComment() {
    const c = S.byId.get(S.ui.commentCase);
    if (c) saveComment(c, $("comment-input").value);
    closeComment();
  }

  function fillStateLine(id) {
    const line = S.ui.stateLine;
    if (!line || S.ui.stateCase !== id) return;
    line.textContent = "";
    const d = S.answers.get(id);
    if (!d) {
      line.appendChild(document.createTextNode("Not answered yet."));
      return;
    }
    const st = statusLabel(id);
    line.appendChild(document.createTextNode("Your answer: " + answerLabel(d) + " · "));
    line.appendChild(el("span", { class: st.cls, text: st.text }));
    if (S.status.get(id) === "error") {
      line.appendChild(document.createTextNode(" "));
      line.appendChild(el("button", { type: "button", class: "btn btn-small", onclick: () => retry(id, "answers") }, "Try again"));
    }
  }

  function photoOrder(c) {
    const first = [];
    if (c.bumper_team !== null) first.push(c.bumper_team);
    if (c.visual_team !== null && c.visual_team !== c.bumper_team) first.push(c.visual_team);
    const rest = c.teams.filter((t) => !first.includes(t));
    return first.filter((t) => c.teams.includes(t)).concat(rest);
  }

  function sourceShort(p) {
    return p.source === "site" ? "library · Claude-checked" : p.source === "seed" ? "bumper reads · unchecked" : String(p.label || "");
  }

  function renderLibrary(c) {
    const wrap = el("section", { class: "library", "aria-label": "Reference photos of the alliance's three teams" });
    for (const team of photoOrder(c)) {
      const t = S.teams.get(team);
      const row = el("div", { class: "team-row" });
      const head = el("div", { class: "team-row-head" },
        el("span", { class: "team-row-num", text: String(team) }), ...crowdFor(c, team));
      row.appendChild(head);
      const photos = t && t.sheet ? t.photos || [] : [];
      if (!photos.length) {
        row.appendChild(el("p", { class: "no-photos", text: "No reference photos for team " + team + "." }));
        wrap.appendChild(row);
        continue;
      }
      const strip = el("div", { class: "photo-strip", "aria-label": "Photos of team " + team });
      photos.forEach((p, i) => {
        const cell = withSheet(p, t.sheet_w, t.sheet_h);
        const where = p.match ? String(p.match).replace(/^2026/, "") : String(p.event || "");
        const capText = (p.label || "") + (where ? " · " + where : "");
        const btn = el("button", { type: "button", class: "cell-btn", "aria-label": "Zoom photo " + (i + 1) + " of team " + team },
          cellView(t.sheet, cell, "Team " + team + " reference photo " + (i + 1)));
        btn.addEventListener("click", () => openZoom(t.sheet, cell, "Team " + team + ", photo " + (i + 1) + " of " + photos.length + " · " + capText));
        strip.appendChild(el("figure", { class: "photo", "data-snap": "1" }, btn,
          el("figcaption", { class: "photo-cap", text: sourceShort(p) })));
      });
      strip.appendChild(el("div", { class: "photo-strip-end", "aria-hidden": "true" }));
      const count = el("span", { class: "photo-count" });
      const sc = scroller(strip, count, photos.length, "", true);
      head.appendChild(el("span", { class: "team-row-nav" },
        el("button", { type: "button", class: "btn btn-tiny", onclick: sc.prev, "aria-label": "Previous photos of team " + team }, "‹"),
        count,
        el("button", { type: "button", class: "btn btn-tiny", onclick: sc.next, "aria-label": "Next photos of team " + team }, "›")));
      row.appendChild(strip);
      wrap.appendChild(row);
      requestAnimationFrame(sc.update);   // widths are known once the row is on the page
    }
    wrap.appendChild(el("p", { class: "library-note", text: "Reference photos: the two disputed teams first. " +
      "No person has checked them: library photos were approved by Claude agents (library · Claude-checked); " +
      "crops from bumper reads in other matches of the same event were checked by nobody (bumper reads · unchecked)." }));
    return wrap;
  }

  /* ------------------------------------------------------------------ list view */

  function fillFilterOptions() {
    const ev = $("f-event"), m = $("f-match");
    const events = new Map(), matches = new Map();
    for (const c of S.cases) {
      events.set(c.event, c.event_name);
      if (!matches.has(c.match)) matches.set(c.match, (c.event === "2026dal" ? "Daly " : "Ontario ") + c.match_label);
    }
    for (const [k, v] of events) ev.appendChild(el("option", { value: k, text: v }));
    const ms = [...matches.entries()].sort((a, b) => a[1].localeCompare(b[1], undefined, { numeric: true }));
    for (const [k, v] of ms) m.appendChild(el("option", { value: k, text: v }));
    for (const [id, key] of [["f-state", "state"], ["f-event", "event"], ["f-match", "match"], ["f-answer", "answer"]]) {
      $(id).addEventListener("change", (e) => {
        S.filters[key] = e.target.value;
        renderList();
      });
    }
  }

  function passes(c) {
    const f = S.filters;
    const d = S.answers.get(c.id);
    if (f.state === "unanswered" && d) return false;
    if (f.state === "answered" && !d) return false;
    if (f.state === "marked" && !hasMarks(c.id)) return false;
    if (f.event && c.event !== f.event) return false;
    if (f.match && c.match !== f.match) return false;
    if (f.answer) {
      if (!d) return false;
      if (f.answer === "bumper" && !(d.answer_kind === "team" && d.answer_team === c.bumper_team)) return false;
      if (f.answer === "visual" && !(d.answer_kind === "team" && d.answer_team === c.visual_team)) return false;
      if (f.answer === "third" && !(d.answer_kind === "team" && d.answer_team !== c.bumper_team && d.answer_team !== c.visual_team)) return false;
      if ((f.answer === "cannot_tell" || f.answer === "not_a_robot") && d.answer_kind !== f.answer) return false;
    }
    return true;
  }

  function renderList() {
    const list = $("case-list");
    list.textContent = "";
    const shown = S.cases.filter(passes);
    const qShown = shown.filter((c) => !aside(c)).length, aShown = shown.length - qShown;
    $("list-count").textContent = qShown + " of " + S.queueN + " cases shown" + (aShown ? " · " + aShown + " set aside" : "");
    let group = null;
    const counts = {};
    const groupOf = (c) => (aside(c) ? "set_aside" : c.group);
    for (const c of shown) counts[groupOf(c)] = (counts[groupOf(c)] || 0) + 1;
    for (const c of shown) {
      if (groupOf(c) !== group) {
        group = groupOf(c);
        list.appendChild(el("div", { class: "group-head" }, groupLabel(group) + " ", el("small", { text: "(" + counts[group] + ")" })));
      }
      const d = S.answers.get(c.id);
      const st = d ? statusLabel(c.id) : null;
      const row = el("button", { type: "button", class: "case-row" + (S.cases[S.idx] === c ? " current" : "") },
        el("span", { class: "case-row-num", text: aside(c) ? "\u2013" : String(c.order) }),
        el("span", { class: "case-row-main" },
          el("div", { class: "case-row-title", text: (c.event === "2026dal" ? "Daly " : "Ontario ") + c.match_label + " · " + c.alliance + " " + c.slot }),
          el("div", { class: "case-row-sub", text: fmtS(c.seconds) + " s · bumper reader " + c.bumper_team +
            " · visual matcher " + (c.visual_team === null ? "unnamed" : c.visual_team) }),
          aside(c) ? el("div", { class: "case-row-sub aside-reason", text: "Set aside: " + asideText(c) }) : null),
        el("span", { class: "case-row-ans" + (d ? "" : " none") },
          d ? answerLabel(d) : "Unanswered",
          d && st && st.cls === "bad" ? el("div", { class: "case-row-sub", text: st.text }) : null,
          marksMarker(c)));
      row.addEventListener("click", () => {
        S.view = "case";
        goTo(S.cases.indexOf(c));
      });
      list.appendChild(row);
    }
    if (!shown.length) list.appendChild(el("p", { class: "list-count", text: "No cases match these filters." }));
  }

  /* the small list marker: photos marked "no robot" or "can't tell", a comment, and whether they are only here */
  function marksMarker(c) {
    if (!hasMarks(c.id)) return null;
    const parts = [];
    const t = tallyText(c.id);
    if (t) parts.push(t);
    if (commentFor(c.id)) parts.push("comment");
    const st = statusLabel(c.id, "marks");
    return el("div", { class: "case-row-mark" + (st.cls === "bad" ? " bad" : ""),
      text: parts.join(" · ") + (st.cls === "bad" ? " · " + st.text.toLowerCase() : "") });
  }

  /* ------------------------------------------------------------------ store line, progress */

  function deviceOnlyCount() {
    let n = 0;
    for (const id of S.answers.keys()) if (S.status.get(id) === "device") n++;
    for (const id of S.marks.keys()) if (S.mstatus.get(id) === "device") n++;
    return n;
  }

  function refreshUpload() {
    const up = $("btn-upload");
    const n = deviceOnlyCount();
    up.hidden = !(S.store === "db" && n > 0);
    up.textContent = "Save " + n + " device-only item" + (n === 1 ? "" : "s") + " (answers, marks, comments) to the database";
  }

  function renderStore() {
    const line = $("store-line"), detail = $("store-detail");
    let text = "", warn = false;
    if (S.store === "connecting") text = "Connecting to saved answers… answers you give now are kept on this device and saved once connected.";
    else if (S.store === "loading") text = "Loading saved answers…";
    else if (S.store === "db") text = "Answers are saved to this page's database as you tap.";
    else if (S.store === "load_failed") { text = "Could not load saved answers. New answers stay on this device until loading works."; warn = true; }
    else { text = "Answers are only on this device (saving is not available here)."; warn = true; }
    line.textContent = text;
    line.classList.toggle("warn", warn);
    line.hidden = S.store === "db";            // when saving works, the small mark in the top line is enough
    $("saved-mark").hidden = S.store !== "db";
    detail.textContent = text;
    detail.classList.toggle("warn", warn);
    $("btn-retry-load").hidden = !(S.store === "load_failed" && S.db);
    refreshUpload();
    if (S.view === "list") renderList();
    if (S.ui.stateCase) fillStateLine(S.ui.stateCase);
    if (S.ui.marksCtx) fillMarksState(S.ui.marksCtx.id);
  }

  function renderProgress() {
    const n = S.queueN;
    let a = 0;
    for (const c of S.cases) if (!aside(c) && S.answers.has(c.id)) a++;
    $("progress-text").textContent = a + " of " + n + " answered";
    $("progress-fill").style.width = n ? (100 * a / n).toFixed(1) + "%" : "0";
    $("btn-undo").disabled = S.undo.length === 0;
  }

  function refreshStatus(id) {
    fillStateLine(id);
    fillMarksState(id);
    const t = $("toast");
    if (!t.hidden && S.ui.toastCase === id) fillToast(id);
    if (S.view === "list") renderList();
    refreshUpload();
  }

  function refreshAll() {
    renderProgress();
    if (S.view === "case") renderCase();
    else renderList();
  }

  /* ------------------------------------------------------------------ toast */

  let toastTimer = null;

  function showToast(c, d) {
    S.ui.toastCase = c.id;
    S.ui.toastText = (aside(c) ? "Set-aside case" : "Case " + c.order) + ": " + answerLabel(d);
    fillToast(c.id);
    $("toast").hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(hideToast, 6000);
  }

  function fillToast(id) {
    const st = statusLabel(id);
    $("toast-text").textContent = S.ui.toastText + (st.text ? " · " + st.text : "");
  }

  function hideToast() {
    $("toast").hidden = true;
    S.ui.toastCase = null;
  }

  /* the page keeps room at the bottom for the answer bar, and the toast sits above it */
  function syncBarHeight() {
    const bar = $("answerbar");
    const h = bar.hidden ? 0 : Math.ceil(bar.getBoundingClientRect().height);
    document.documentElement.style.setProperty("--bar-h", h + "px");
  }

  /* ------------------------------------------------------------------ navigation */

  /* Back and Skip: the previous or next queue case, passing over set-aside ones */
  function step(dir) {
    const j = stepFrom(S.idx, dir);
    if (j >= 0) goTo(j);
  }

  function goTo(i) {
    if (!S.cases.length) return;
    S.idx = Math.max(0, Math.min(S.cases.length - 1, i));
    showView(S.view);
    window.scrollTo(0, 0);
  }

  function showView(v) {
    S.view = v;
    $("case-view").hidden = v !== "case";
    $("list-view").hidden = v !== "list";
    $("answerbar").hidden = v !== "case";
    $("btn-comment").hidden = v !== "case";
    if (v !== "case") $("top-pos").textContent = "All cases";
    syncBarHeight();
    $("btn-list").textContent = v === "case" ? "List" : "Review";
    $("btn-list").setAttribute("aria-label", v === "case" ? "Open the list of cases" : "Back to the current case");
    if (v === "case") renderCase();
    else renderList();
  }

  /* ------------------------------------------------------------------ copy answers */

  function answersText() {
    const out = [];
    for (const c of S.cases) {
      const d = S.answers.get(c.id);
      if (d) out.push(Object.assign({}, d, { saved: S.status.get(c.id) === "saved" }));
    }
    const marks = [];
    for (const c of S.cases) {
      const m = S.marks.get(c.id);
      if (m) marks.push(Object.assign({}, m, { saved: S.mstatus.get(c.id) === "saved" }));
      else if (commentFor(c.id)) marks.push({ case_id: c.id, comment: commentFor(c.id), from_answer_note: true });
    }
    return JSON.stringify({ page_version: PAGE_VERSION, copied_at: new Date().toISOString(), count: out.length, answers: out,
      marks_count: marks.length, marks }, null, 1);
  }

  function copyAnswers() {
    const text = answersText();
    const status = $("copy-status");
    const fallback = () => {
      const ta = $("copy-fallback");
      ta.value = text;
      ta.hidden = false;
      ta.focus();
      ta.select();
      status.textContent = "Copying was not allowed here: the text is selected below, copy it yourself.";
    };
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(text).then(
          () => {
            status.textContent = "Copied " + S.answers.size + " answers and " + S.marks.size + " cases' marks and comments.";
            $("copy-fallback").hidden = true;
          },
          fallback
        );
      } else {
        fallback();
      }
    } catch (e) {
      fallback();
    }
  }

  function uploadDeviceOnly() {
    if (S.store !== "db") return;
    for (const [id, d] of S.answers) {
      if (S.status.get(id) === "device") enqueue(id, { type: "set", doc: d });
    }
    for (const [id, m] of S.marks) {
      if (S.mstatus.get(id) === "device") enqueue(id, { type: "set", doc: m }, "marks");
    }
  }

  /* ------------------------------------------------------------------ keyboard (desktop) */

  function onKey(e) {
    if (!$("zoom").hidden) {
      if (e.key === "Escape") closeZoom();
      return;
    }
    if (!$("sheet").hidden) {
      if (e.key === "Escape") closeComment();
      return;
    }
    const tag = (e.target && e.target.tagName) || "";
    if (tag === "TEXTAREA" || tag === "INPUT" || tag === "SELECT") return;
    if (e.metaKey || e.ctrlKey || e.altKey) return;
    if (S.view !== "case") return;
    const c = S.cases[S.idx];
    if (!c) return;
    if (e.key >= "1" && e.key <= "3") {
      const t = c.teams[Number(e.key) - 1];
      if (t !== undefined) answerCurrent("team", t);
    } else if (e.key === "c") answerCurrent("cannot_tell", null);
    else if (e.key === "x") answerCurrent("not_a_robot", null);
    else if (e.key === "ArrowLeft") step(-1);
    else if (e.key === "ArrowRight") step(1);
    else if (e.key === "u") undoLast();
  }

  /* ------------------------------------------------------------------ start */

  async function fetchJson(path) {
    const r = await fetch(path, { cache: "no-cache" });
    if (!r.ok) throw new Error(path + ": HTTP " + r.status);
    return r.json();
  }

  function wire() {
    $("btn-list").addEventListener("click", () => showView(S.view === "case" ? "list" : "case"));
    $("btn-undo").addEventListener("click", undoLast);
    $("toast-undo").addEventListener("click", undoLast);
    $("btn-back").addEventListener("click", () => step(-1));
    $("btn-skip").addEventListener("click", () => step(1));
    $("btn-cannot").addEventListener("click", () => answerCurrent("cannot_tell", null));
    $("btn-notrobot").addEventListener("click", () => answerCurrent("not_a_robot", null));
    if (typeof ResizeObserver === "function") new ResizeObserver(syncBarHeight).observe($("answerbar"));
    window.addEventListener("resize", syncBarHeight);
    $("btn-copy").addEventListener("click", copyAnswers);
    $("btn-retry-load").addEventListener("click", () => { if (S.db) loadFromDb(); });
    $("btn-upload").addEventListener("click", uploadDeviceOnly);
    $("zoom-close").addEventListener("click", closeZoom);
    $("zoom-toggle").addEventListener("click", () => { Z.level = Z.level > 1 ? 1 : 2.5; drawZoom(); });
    $("zoom-norobot").addEventListener("click", () => { if (Z.mark) toggleMark(Z.mark.c, Z.mark.frame, "no_robot", true); });
    $("zoom-canttell").addEventListener("click", () => { if (Z.mark) toggleMark(Z.mark.c, Z.mark.frame, "cant_tell", true); });
    $("btn-comment").addEventListener("click", openComment);
    $("comment-cancel").addEventListener("click", closeComment);
    $("comment-save").addEventListener("click", submitComment);
    $("comment-input").addEventListener("input", fillCommentCount);
    $("sheet").addEventListener("click", (e) => { if (e.target === $("sheet")) closeComment(); });
    window.addEventListener("resize", () => { if (!$("zoom").hidden) drawZoom(); });
    document.addEventListener("keydown", onKey);
  }

  async function start() {
    wire();
    let cases, teams;
    try {
      [cases, teams] = await Promise.all([fetchJson("cases.json"), fetchJson("teams.json")]);
    } catch (e) {
      const p = $("load-error");
      p.textContent = "The case data could not be loaded (" + (e && e.message ? e.message : e) + "). Reload the page to try again.";
      p.hidden = false;
      $("progress-text").textContent = "Not loaded";
      return;
    }
    const all = (Array.isArray(cases) ? cases : []).slice().sort((a, b) => a.order - b.order);
    S.cases = all.filter((c) => !aside(c)).concat(all.filter(aside));   // queue first, set-aside last
    S.queueN = S.cases.filter((c) => !aside(c)).length;
    for (const c of S.cases) S.byId.set(c.id, c);
    for (const t of Array.isArray(teams) ? teams : []) S.teams.set(Number(t.team), t);
    loadLocal();
    loadLocalMarks();
    startDb();   // only after the cases are known: saved answers are matched to cases when they load
    fillFilterOptions();
    const pos = lsGet(LS_POS);
    let i = pos ? S.cases.findIndex((c) => c.id === pos) : -1;
    if (i >= 0 && aside(S.cases[i])) i = stepFrom(i, 1);   // a saved place on a set-aside case moves on, never back
    if (i < 0) {
      i = S.cases.findIndex((c) => !aside(c) && !S.answers.has(c.id));
      if (i < 0) i = 0;
    }
    S.idx = i;
    renderProgress();
    renderStore();
    showView("case");
  }

  start();
})();
