// Events as people know them: short name, district and week of the season, and the groups made of them. Used by the Events page
// (events.js) and the landing page's event search (landing.js); it imports nothing, so the landing page stays light.
// a district event's name starts with its district: "ONT District North Bay Event"
const DISTRICTS = { ONT: "Ontario", CA: "California", FCH: "Chesapeake", FIN: "Indiana", ISR: "Israel", FIM: "Michigan", FMA: "Mid-Atlantic", NE: "New England", FNC: "North Carolina",
  PNW: "Pacific Northwest", PCH: "Peachtree", FSC: "South Carolina", FIT: "Texas", WIN: "Wisconsin" };
const PROVINCIALS = { oncmp1: "Provincials, Science", oncmp2: "Provincials, Technology", oncmp: "Ontario Provincial Championship" };
// a district's own championship: the letters before "cmp" in its key
const CMP = { on: "ONT", ca: "CA", ch: "FCH", ga: "PCH", in: "FIN", is: "ISR", mi: "FIM", mr: "FMA", nc: "FNC", ne: "NE", pn: "PNW", sc: "FSC", tx: "FIT", wi: "WIN" };
const HOUSTON = ["cmptx", "arc", "cur", "dal", "gal", "hop", "joh", "mil", "new"], CHAMPS = "Championship in Houston", REGIONALS = "Regionals", OTHER = "Other events";
const WEEK_1 = { 2026: "2026-03-02" }; // the Monday of the season's first week, as The Blue Alliance counts the weeks
const DAY = 86400000;

// the week of the season an event is played in (1, 2, ...); null for a season without a first week here, and for an event
// moved out of the season (Israel's, to July 2026), which goes by its date
export function seasonWeek(key, start) {
  const first = WEEK_1[key.slice(0, 4)];
  if (!first || !start) return null;
  const w = Math.floor((Date.parse(start) - Date.parse(first)) / (7 * DAY)) + 1;
  return w > 0 && w <= 8 ? w : null;
}

// "Mid-Atlantic champs", with its division or half of the state where it has them; Ontario's are the provincials. The region is
// always in it: the team pages, the weeks and the Data page show the name without the district's heading
function champName(code, name, own) {
  const part = / - (.+?) Division/.exec(name) || /\b(Northern|Southern) State\b/.exec(name);
  return PROVINCIALS[code] || `${own} champs${part ? `, ${part[1].replace(/ Foundation$/, "")}` : ""}`;
}

export const shortDay = (d) => new Date(`${d}T00:00:00Z`).toLocaleDateString("en-US", { month: "short", day: "numeric", timeZone: "UTC" });

// one line of the index; info: the event's name, short_name, start_date and TBA type
export function eventLine(key, info) {
  const code = key.slice(4), name = info.name || "", houston = HOUSTON.includes(code), cmp = /^([a-z]{2})s?cmp\d?$/.exec(code), prefix = /^([A-Z]{2,4}) District /.exec(name);
  const own = cmp && CMP[cmp[1]] ? DISTRICTS[CMP[cmp[1]]] : code === "cancmp" ? DISTRICTS.CA : null;
  const district = houston ? CHAMPS : own || (prefix ? DISTRICTS[prefix[1]] || `${prefix[1]} District` : info.type === "Regional" || /\bRegional\b/.test(name) ? REGIONALS : OTHER);
  return { key, district, name: own ? champName(code, name, own) : info.short_name || name || key, week: houston ? null : seasonWeek(key, info.start_date), start: info.start_date || "", order: houston ? HOUSTON.indexOf(code) : 0 };
}

// [[heading, lines]]: districts by name with Ontario first, or weeks in order; then regionals, others and Houston
export function groupLines(lines, by) {
  const headOf = (l) => (l.district === CHAMPS ? CHAMPS : by === "week" ? (l.week ? `Week ${l.week}` : OTHER) : l.district);
  const rank = (h) => (h === CHAMPS ? 9 : h === OTHER ? 8 : h === REGIONALS ? 7 : h === DISTRICTS.ONT ? 0 : 1);
  const heads = new Map();
  for (const l of [...lines].sort((a, b) => a.order - b.order || a.start.localeCompare(b.start) || a.name.localeCompare(b.name))) {
    const h = headOf(l);
    if (!heads.has(h)) heads.set(h, []);
    heads.get(h).push(l);
  }
  return [...heads].sort(([a], [b]) => rank(a) - rank(b) || a.localeCompare(b, "en", { numeric: true }));
}

export const isHouston = (line) => line.district === CHAMPS;
// what stands beside the name: the week, or the date of an event outside the weeks; nothing for Houston's, under their heading
export const whenOf = (l) => (l.week ? `Week ${l.week}` : isHouston(l) || !l.start ? "" : shortDay(l.start));
