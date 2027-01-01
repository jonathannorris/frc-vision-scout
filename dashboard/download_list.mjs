// Run by site_lists.py. Use the page's own ordering, columns and quoting for the sizes and sample.
import { readFileSync } from "node:fs";
import { sortIndex } from "./js/data.js";
import { withGet } from "./js/home.js";
import { unpackScores, nickname, offseasonAt, TBA } from "./js/tba.js";
import { robotRows, teamRows, sheetInfo, downloadEvents, officialTeams } from "./js/datapage.js";

const [index, figures, season, teams, scores] = JSON.parse(readFileSync(0, "utf8"));
sortIndex(index);
TBA.events = teams;
TBA.index = index;
season.teams ??= {};
const results = unpackScores(scores), figs = withGet(figures, index);
const events = downloadEvents(index, results, (ek) => teams[ek]?.event || index.events[ek]);
const robots = robotRows(index, figs, "", results), sheets = {};
const names = new Map(Object.keys(season.teams).map((t) => [t, nickname(t)]));
for (const ek of ["", ...Object.keys(events)]) {
  sheets[ek] = sheetInfo(!ek ? robots : offseasonAt(ek) ? robotRows(index, figs, ek, results) : robots.filter((r) => r.ek === ek), teamRows(season, ek, (t) => names.get(t)));
}
process.stdout.write(JSON.stringify({ events, sheets, teams: officialTeams(season) }));
