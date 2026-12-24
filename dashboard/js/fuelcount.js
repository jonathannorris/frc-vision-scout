// Each alliance's fuel, the official count beside ours. Official: The Blue Alliance's hub count (meta.tba, or "off" in
// season_matches.json). Ours: the last number read from the score on the broadcast (meta.final, or "bar"). Ours stops at the
// buzzer, so it is usually a little lower. The two agree on an alliance's total; that says nothing of how it is shared between robots.
const fin = Number.isFinite;
const AL = [["red", "Red"], ["blue", "Blue"]];

// A match whose video shows a play that was stopped and played again: ours is of the first play, the official result of the second
// ("video_of_replayed_play", in meta.json and in season_matches.json's entry of the match)
export const REPLAYED = "This match was played twice. The video and the robots' numbers are from the first play, the official score is from the replay.";
export const isReplayed = (x) => !!x && x.video_of_replayed_play === true;

// [{a, name, off, ours}] of a match page's meta.json; empty where the official count is missing
export function matchCounts(meta) {
  const t = meta.tba || {}, f = meta.final || {};
  const l = AL.map(([a, name]) => ({ a, name, off: ((t[a] || {}).hub || {}).totalCount, ours: f[`${a}_fuel`] })).map((x) => ({ ...x, ours: fin(x.ours) ? Math.round(x.ours) : null }));
  return l.every((x) => fin(x.off)) ? l : [];
}
export const diffWords = (off, ours) => (!fin(off) || !fin(ours) ? "" : ours === off ? "the same" : `${Math.abs(ours - off)} ${ours < off ? "fewer" : "more"}`);
export function countsHtml(meta) {
  if (isReplayed(meta)) return `<p class="ec-say">${REPLAYED}</p>`;
  const l = matchCounts(meta);
  if (!l.length) return "";
  return `<h2 class="rb-h">Fuel, official and our count</h2>
    <table class="fc"><thead><tr><td></td><th scope="col">Official</th><th scope="col">Our count</th><td></td></tr></thead><tbody>${l.map((x) => `<tr class="${x.a}"><th scope="row">${x.name}</th><td>${x.off}</td><td>${x.ours ?? "–"}</td><td class="d">${x.ours === null ? "not read" : diffWords(x.off, x.ours)}</td></tr>`).join("")}</tbody></table>
    <p class="note small">Our count is read from the score on the broadcast. It stops at the buzzer, so it is usually a little lower. It checks an alliance's total, not how we share it between the robots.</p>`;
}

// ------------------------------------------------------------------ the match lists: score or fuel
// one alliance (0 red, 1 blue) of a season_matches.json match: [official, ours], null where there is none
export const listCounts = (fm, i) => [fm && fm.off, fm && !isReplayed(fm) && fm.bar].map((x) => (x && fin(x[i]) ? x[i] : null));
export const hasCounts = (rows, figs) => rows.some((r) => r.t && figs && figs.matches && listCounts(figs.matches[r.t.id], 0)[0] !== null);
export function countCell(fm, i) {
  const [off, ours] = listCounts(fm, i);
  return off === null ? `<span class="dim">–</span>` : `<span class="fu"><b>${off}</b><small title="${isReplayed(fm) ? "the video shows a play that was later replayed" : ours === null ? "the score could not be read" : "our count"}">${ours ?? "–"}</small></span>`;
}
export const countSeg = (on) => `<div class="ec-seg" data-seg="count" role="group" aria-label="Show the score or the fuel">${[["score", "Score"], ["fuel", "Fuel"]].map(([id, name]) => `<button type="button" data-c="${id}" class="${on === id ? "on" : ""}" aria-pressed="${on === id}">${name}</button>`).join("")}</div>`;
export function countKey(rows, figs) {
  const d = rows.filter((r) => r.t).flatMap((r) => [0, 1].map((i) => listCounts(figs.matches[r.t.id], i))).filter(([o, b]) => o !== null && b !== null).map(([o, b]) => b - o);
  const m = d.length ? Math.round(d.reduce((a, b) => a + b, 0) / d.length) : 0;
  const own = rows.filter((r) => r.t).map((r) => figs.matches[r.t.id]).filter((m) => listCounts(m, 0)[0] !== null);
  const why = [own.some(isReplayed) ? "the video shows a play that was later replayed" : "", own.some((m) => !isReplayed(m) && [0, 1].some((i) => listCounts(m, i)[1] === null)) ? "the score could not be read" : ""].filter(Boolean);
  return `<p class="ec-say"><b>Large:</b> the official fuel count. <b>Small:</b> ours, read from the score on the broadcast.${d.length ? ` Ours is ${m ? `${Math.abs(m)} ${m < 0 ? "lower" : "higher"}` : "the same"} on average${m < 0 ? ", mostly because it stops at the buzzer" : ""}.` : ""}${why.length ? ` A dash: ${why.join(", or ")}.` : ""}</p>`;
}
