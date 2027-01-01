// A team's icon: its own FIRST avatar, one small file per team (icons/, made by dashboard/team_avatars.py), else a robot drawn from its
// number. For the Teams page, the team page, Compare, the search in the top bar and the homepage's; only datahome.js is imported here,
// so the homepage stays light. The styles (.ico) are in style.css and, for the homepage, landing.css.
import { dataUrl, fetchJson } from "./datahome.js";

// Where the icons and their list are: this one line. The pages' security policy (img-src in dashboard/server.py) has to allow it;
// where it does not, every icon fails to load and is drawn instead.
export const ICON_BASE = dataUrl("icons/");

let icons = null;
export function loadIcons() {
  if (!icons) {
    icons = fetchJson(`${ICON_BASE}index.json`).then((d) => ({ at: new Map(Object.entries(d.icons)), light: new Set((d.light || []).map(String)) })).catch(() => null);
    globalThis.document?.addEventListener?.("error", (e) => drawInstead(e.target), true); // an image's error does not bubble
  }
  return icons;
}
// an icon that did not load becomes the drawn robot, and is not asked for again on this visit
export function drawInstead(el) {
  const team = el?.dataset?.icon;
  if (!team) return;
  icons?.then((I) => I?.at.delete(team));
  el.outerHTML = robotIcon(team);
}
// I: what loadIcons gave (null: they did not load, so all are drawn), or undefined while it is on its way: a plain square.
// lazy: for the long lists, whose icons are fetched as they come near the screen
export function iconHtml(I, team, lazy = false) {
  if (I === undefined) return `<i class="ico" aria-hidden="true"></i>`;
  const version = I && I.at.get(String(team));
  return !version ? robotIcon(team) : `<img class="ico${I.light.has(String(team)) ? " lt" : ""}" src="${ICON_BASE}${team}.png?v=${version}" data-icon="${team}" width="40" height="40" alt=""${lazy ? ' loading="lazy"' : ""}>`;
}
// a team without an avatar gets a pixel robot drawn from its number: always the same one, in the size and manner of the real ones
const GROUND = ["#2f6f6a", "#5a4a86", "#3f7044", "#8a5230", "#7d3f63", "#3d5f87", "#6b6a35", "#5b616d"];
export function robotIcon(team) {
  let h = 2166136261;
  for (const c of `frc${team}`) h = Math.imul(h ^ c.charCodeAt(0), 16777619);
  h ^= h >>> 15; h = Math.imul(h, 2246822519); h ^= h >>> 13;
  const pick = (n) => { const v = (h >>> 0) % n; h = Math.imul(h ^ (h >>> 9), 1597334677) >>> 0; return v; };
  const ground = GROUND[pick(8)], out = [], r = (x, y, w, t, c) => { out.push(`<path fill="${c}" d="M${x} ${y}h${w}v${t}h-${w}z"/>`); if (x + w !== 12 - x) out.push(`<path fill="${c}" d="M${12 - x - w} ${y}h${w}v${t}h-${w}z"/>`); };
  const skin = ["#e8eaee", "#c3cad6", "#f0dfc0"][pick(3)], dark = "#1b1d21";
  [() => { r(5, 1, 2, 2, skin); }, () => { r(3, 1, 1, 2, skin); }, () => { r(4, 2, 4, 1, skin); r(5, 1, 2, 1, "#ffd83a"); }, () => { r(2, 1, 1, 1, skin); r(3, 2, 1, 1, skin); }][pick(4)](); // on its head
  r(2, 3, 8, 6, skin);                                                                                                                                                                     // the head
  [() => r(1, 5, 1, 2, skin), () => r(1, 4, 1, 1, skin), () => {}][pick(3)]();                                                                                                              // ears
  [() => r(3, 4, 2, 2, dark), () => r(4, 4, 1, 2, dark), () => r(3, 4, 6, 2, dark), () => { r(3, 4, 2, 2, dark); r(4, 4, 1, 1, "#fff"); }][pick(4)]();                                         // eyes
  [() => r(4, 7, 4, 1, dark), () => r(3, 7, 1, 1, dark), () => r(5, 7, 2, 1, dark), () => { r(3, 7, 6, 1, dark); r(4, 7, 1, 1, skin); }][pick(4)]();                                           // mouth
  [() => r(3, 9, 6, 2, "#8d95a3"), () => r(3, 9, 2, 2, "#8d95a3"), () => { r(4, 9, 4, 1, "#8d95a3"); r(2, 10, 8, 1, "#8d95a3"); }][pick(3)]();                                                // what it stands on
  return `<svg class="ico gen" viewBox="0 0 12 12" shape-rendering="crispEdges" aria-hidden="true" style="background:${ground}">${out.join("")}</svg>`;
}
