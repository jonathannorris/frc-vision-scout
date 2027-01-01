// Off-season events: events after the season that are not official, such as Chezy Champs. They have pages of their own and are in no number of the
// season. This is the ONE place that knows what the data calls these facts (dashboard/offseason.py has the same names for the scripts). It imports nothing.
// An event here is its entry in index.json or season.json, or "event" of its tba/<event>.json.
export const FIELDS = {
  offseason: "offseason",          // index.json events[<event>]: true
  unofficial: "unofficial_teams",  // index.json events[<event>]: [9980, 9981], the teams that are not official ones
  colour: "bumper_colour",         // meta.json robots[<slot>]: "red" or "blue", the bumpers it wore; only needed where it differs
  number: "bumper_number",         // meta.json robots[<slot>]: "9999", the number on its bumpers; only needed where it differs
  odd: "not_official",             // meta.json robots[<slot>]: true for a number that is no official team
  unnamed: "unnamed",              // meta.json robots[<slot>]: why the robot has no team (the text is for us; the page says it in its own words)
};
export const OFFSEASON = "Off-season", NOT_OFFICIAL = "Not an official team";
const CODES = [99, 100], TYPES = ["Offseason", "Preseason"]; // The Blue Alliance's event types and their names, which its files have already
const DEMO = [9970, 9999]; // numbers that events give to robots without a team of their own

export function isOffseason(event) {
  if (!event) return false;
  if (typeof event[FIELDS.offseason] === "boolean") return event[FIELDS.offseason];
  return CODES.includes(event.event_type) || TYPES.includes(event.type);
}
// Only at an off-season event: an official one has no such teams, and its pages stay as they are
export function isUnofficialTeam(team, event) {
  const t = String(team ?? "");
  if (!t || !isOffseason(event)) return false;
  return (event[FIELDS.unofficial] || []).some((x) => String(x) === t) || (+t >= DEMO[0] && +t <= DEMO[1]) || /^\d+[A-Z]$/.test(t); // "610B": a second robot
}
// what a robot (meta.json robots[slot]) wore that the match list does not say, in sentences. Its alliance stays the one of the match list
export function bumperNotes(robot) {
  const { alliance, team } = robot || {}, colour = robot?.[FIELDS.colour], number = String(robot?.[FIELDS.number] ?? "");
  return [["red", "blue"].includes(colour) && alliance && colour !== alliance ? `Wore ${colour} bumpers in this match, played for ${alliance}.` : "",
    !/^\d{1,5}[A-Z]?$/.test(number) || number === String(team) ? "" : team ? `Its bumpers showed ${number}; the match list says ${team}.` : `Its bumpers showed ${number}, which is not in the match list.`,
    robot?.[FIELDS.unnamed] && !team ? "We could not tell which team this robot is." : ""].filter(Boolean);
}
// the robots of a match that need a word: [[team, or its slot without one, sentences]]; slots: the order to name them in, odd(team): is it no official team here
export const matchNotes = (meta, slots, odd = () => false) => slots.map((s) => [s, meta.robots?.[s]]).map(([s, r]) => [String(r?.team || s), [r?.[FIELDS.odd] === true || odd(r?.team) ? `${NOT_OFFICIAL}.` : "", ...bumperNotes(r)].filter(Boolean).join(" ")]).filter(([, say]) => say);
// "9980 and 9981 are not official teams."; "" without any
export const unofficialSay = (teams) => { const l = [...teams].sort((a, b) => parseInt(a) - parseInt(b)).join(", ").replace(/, ([^,]*)$/, " and $1"); return !teams.length ? "" : teams.length > 1 ? `${l} are not official teams.` : `${l} is not an official team.`; };

export const offTagHtml = `<span class="off-season">${OFFSEASON}</span>`;
