# Match dashboard

A web app to browse a season's events, matches and teams (laid out like The Blue Alliance: events, an event's
match table, a team's season) and to replay a match beside its broadcast video (YouTube's full-field upload, or the
local file with the pipeline's outputs drawn over it), on a 3D field (default) or the 2D map. Static HTML/CSS/JS plus
exported JSON (no build step); the only outside requests are YouTube's embedded player and, only while the 3D field
is shown, one pinned three.js file from cdn.jsdelivr.net. A small Python server serves it locally.

## Two pages: the front door and the app

- **`robots.txt`** (served at `/robots.txt`) lets every crawler read the site; search engines may list the public pages
  (the owner's decision, 27 Dec 2026). Its last line names the sitemap. The unlisted `/review/` page is kept out of search
  by its own `noindex` header (`hosting/build.py`), not by `robots.txt`. Never name it there: the file is public and would
  give the address away, and a crawler that is told not to fetch a page never sees its `noindex`.
  It has three groups: every crawler, AI search and answer crawlers, and AI training crawlers. All are allowed, training
  included (the owner's choice, 27 Dec 2026), with `Content-Signal: search=yes, ai-input=yes, ai-train=yes`. A crawler named in a group ignores the `*` group, so
  each group repeats its rules. To refuse training, set `Disallow: /` in the training group and change to `ai-train=no` in all three
  Content-Signal lines; the signal alone is not enough, because ClaudeBot follows the rule that names it. The test and the
  file's comment change with it.
- **`sitemap.xml`** lists the homepage, Events, one list per year, Teams, Compare, Data, the queue, every official event and
  every event, team and match in the published index. Each address appears once, without tabs. Stage the
  [calendars](../docs/seasons.md#event-calendars-on-the-website) before running `landing_bake.py` or
  `python3 dashboard/sitemap.py`. The former refreshes the homepage and team names as well.
  Three events of 2026 are kept out of it and of every list: `2026isde3` and `2026isde4`, which The Blue Alliance lists but were never played, and `2026isde1`,
  which has no match videos (the owner's decision, 1 Jan 2027): `LEFT_OUT` in `dashboard/js/eventnames.js` and in `dashboard/sitemap.py`. A season with tracked events lists only those; the others are on the queue page.
- **`index.html` is the landing page** (served at `/`, replaced on 22 Dec 2026): what the site is, ten seconds of a real
  broadcast with the tracking drawn on it, two search fields (team, event), the ten latest events as small charts of
  their matches with a link to all of them, and one robot's whole-match record. Its files: `landing.css`, `js/landing.js`, `js/front-door.js`,
  `img/landing/`. It follows the same security policy as the app and loads nothing from another host.
- **`app.html` is the app** (everything in "Site structure" below). Each of its pages has a plain address (`/events`,
  `/match/2026onwat_f1m2/play`, `/team/610`) since 22 Dec 2026. The server answers every address whose first word is
  `events`, `event`, `match`, `teams`, `team`, `compare` or `training`, or that is `data` or `queue` alone, with `app.html`, and `js/route.js` shows the page (History
  API). That list is in three places that must agree: `PAGES` in `js/route.js`, `APP_PAGES` in `server.py` (a test
  compares the two) and the hosted site's routing in `hosting/`. Because an address can have several parts, everything
  the app loads is asked for from the root (`/data/...`, `/js/...`). Its name link in the top bar goes to the landing
  page (`/`) and carries the same mark and lettering (`.brand` in `style.css` and `landing.css`).
- **Old links keep working.** `app.html#/<route>` (14 to 22 Dec 2026) and `/#/<route>` (before that) are turned into
  today's address without a history entry: `js/front-door.js`, a plain script in the landing page's head, sends the second
  form to the app, and `fromHash()` in `js/route.js` translates both, with the older route names below.
- **The page is complete before any script runs.** Everything drawn from data (the field, the first frame's boxes, the
  table, the whole-match map and figures, the events) is written into `index.html` between `<!--bake:...-->` marks by
  `python3 dashboard/landing_bake.py`. **Run it and commit the result after an event is published or re-run**, or the
  ten latest events, their charts and the team names (`img/landing/teams.json`) stay as they were; the counts and the
  event search follow `data/index.json` by themselves. District names are in `js/eventnames.js`, shared with the Events
  page.
- **The clip.** `2026onnob_sf7m1` (Playoff 7 at North Bay), team 610, frames 4604 to 4903.
  `python3 dashboard/landing_clip.py [--video]` writes `img/landing/clip.json` (boxes, steadied boxes, positions, the
  red alliance's fuel, the match record) and, with `--video`, `clip.mp4` and two stills from the source video on the
  NAS (share `FRC_SHARE_DIR`, default `~/nas/Backup`); run `landing_bake.py` after it, and again after that match is re-run. `js/landing.js` draws the boxes for the
  frame on screen. It fetches the clip whole and plays it from memory (`blob:`), because the host (Workers static
  assets) answers a request for part of a file with the whole file, which some versions of Safari refuse to play. With reduced
  motion or data saving nothing is downloaded until Play is pressed. `*.mp4` is git-ignored: `clip.mp4` was added with
  `git add -f`.
- **No scoring attempts are counted on this page.** In this clip the software credits 610 with 17 of about 40 (an agent's count from
  the video frames), so the table shows the red alliance's fuel from the score bar.
- **The season in numbers** ends the page: a pile of balls for the fuel scored (the official total; one ball is a round
  number of fuel), miles driven against a real distance from Toronto, match and scoring time in days
  (`seasonPictures` in `js/seasonnumbers.js`). `season.json` is loaded when the reader is about a screen away; the
  pictures move once, the first time they are on screen, and stand still with reduced motion.
- **The search fields** are our own list under a text field (the ARIA combobox pattern, `combo()` in `js/landing.js`).
  Teams come from `lists/start.json` and `img/landing/teams.json`. The event field opens with the latest tracked
  season grouped by district. Typing loads `lists/event-search.json` for all four years.
- **610's match as three small maps**: where it drove (averaged over about a second, thin where it was hidden), its shots
  (each with a line to its hub) and its passes (each with a line to where it came down). Scores come only from the alliance zone (the owner's
  rule); from further out, fuel sent at least 10 ft toward the own wall is a pass (`launchKind` in `js/data.js`, `kind` in
  `landing_clip.py`). The rest, which cannot be told, is left out.
- **The clip in 3D** (`js/homesim.js`): the video and the live 3D replay of the same ten seconds take turns, equally long, and the
  plan and the table keep step with both. The replay is the match page's own (`js/replay3d/`), as a picture only (`ui: "none"`, the
  element is `inert`). It looks from where the broadcast camera stood, solved from the match's positions on the field and in the
  picture (half within 0.4 px; as a plain centred lens within 1.3 px). It loads once the video plays (about 0.5 MB plus three.js)
  and joins when its balls are worked out. Without WebGL 2, with reduced motion or data saving, or if anything fails, the video
  repeats alone.
- **Words (22 Dec 2026, the owner's rule):** what a visitor reads says "scoring", "passing" and "scoring attempts" (balls sent at
  the hub, in or not) and "fuel" (not "balls"), never "shots", "shooting", "fired" or "launches"; so do the README and the public architecture page
  (`tests/dashboard/wording.test.mjs` checks them, the pages, the scripts and the 3D replay). Names in code and data keep their
  old words. The export's
  `shooting` flag also covers passing (about 17% of that time in a sample of 60 matches), so the match and auto pages
  say "scoring" or "passing" for the moment shown (`fuelActionAt` in `js/data.js`), and totals say "scoring and passing".
- The landing page's wording keeps to the site's rules: fuel per robot is an estimate with a range, alliance totals
  come from the score bar, the software does not see every launch or every pass, the 3D view's balls are simulated.

### Pages as markdown

On the hosted site a request with `Accept: text/markdown` gets the homepage, `/events`, `/events/<year>`, `/event/<key>`, `/teams`, `/team/<n>`,
`/match/<id>` and `/data` as short markdown, made by the Worker (`hosting/src/markdown.js`; `hosting/README.md`, "Markdown
pages"). `server.py` does not do this. It uses functions of `js/data.js`, `seasons.js`, `eventnames.js`, `eventcharts.js`, `fuelcount.js`, `home.js`,
`tba.js` and `datapage.js`, so these must stay loadable without a browser, and a number or a rule changed on a page may need the same
change there; `tests/hosting/markdown.test.mjs` compares the two.

## Site structure

The top bar in `app.html` links to the homepage, **Events**, **Teams** and **Data**. The search box in `js/search.js`
finds teams by number or nickname. The Teams page has its own box as well, which marks a team in the chart and filters
the list; on a phone it is the only one there. Arrow keys move through results and Enter opens
the selected result.

Both the homepage and the top bar find events by short or official name, district, place or key. Type the start of each
word (`searchEvent` and `findEvents` in `js/eventnames.js`). The newest tracked season comes first. Other results show
their year. District championships start with the region, as in “ONT Provincials, Science” and “MI State, DTE Energy”.
The official name and dates appear below.

| Route | Page | Main data |
| --- | --- | --- |
| `/events`, `/events/<year>` | The newest tracked season or the year chosen beside the title. Grouped by week first, or by district, or **By strength**: one list of the official events by the fuel per match of their best, 8th best, 24th best or average robot, by our count, EPA or OPR (`js/strength.js`); the choice holds for every year. Tracked events keep their match charts. An expandable section lists the rest with dates and places. Years with no tracking show the whole schedule, with upcoming weeks first. | `lists/seasons.json`, one calendar, and for a tracked year the start list, `lists/scores.json` and available season figures |
| `/event/<event>[/<tab>]` | Tracked events have **Scouting**, **Matches** and **Rankings**. The old `teams` and `numbers` addresses open Rankings and Scouting. Other official events show dates, place, district, week, tracking status and a link to The Blue Alliance. | The tracked event’s lists and season files, or its calendar and any queue entry |
| `/match/<id>[/play\|robots\|auto][/<frame>]` | Match: header + sub-tabs **Playback** (default; its field is the 3D replay by default, or the 2D map, see "Field: 3D or 2D"), **Robots**, **Auto** | that match's `meta.json` (+ `frames.json` for Playback; with the 3D field also `replay3d/team_types.json` and the replay's modules) |
| `/teams` | Teams of the newest tracked season: a hill with a dot per team, the top teams by the same measure, a wall of team icons, and the season ranking table in a fold | `lists/teams.json`, `season.json`, `icons/` and event lists for a chosen district |
| `/teams/<year>` | The same page for the year chosen beside the title. 2024 and 2025 show EPA, records and places from official results, 2027 the teams registered so far; those teams open The Blue Alliance. `/teams/<number>` still opens that team, except for the four years. The top bar keeps a chosen year between Events and Teams | `lists/seasons.json` and `lists/teams-<year>.json` |
| an event, team or match that is not here, or an unknown address | `js/missing.js`: a small animated picture of the field (the tracking box looks everywhere, the robot is always just behind it; still with reduced motion), a search button and all events. For an address outside the list of pages the host must send `app.html` (with status 404); `server.py` answers those with a plain 404 | nothing more |
| `/team/<n>[/auto\|matches]` | Team: tabs **Scouting** (default), **Autos**, **Matches** | `lists/teams.json`, `season.json`, the team’s event lists and official results, district lists for Scouting and match metadata for maps and Autos |
| `/compare[/<red>[/<blue>]]` | Compare: up to three teams a side, split by commas (`/compare/610/1114`, `/compare/610,1114`; `-` is an empty red side). Opened by "Compare" on a team's page and on a match's | `lists/teams.json`, `season.json`, selected teams’ event lists and official results, then the `meta.json` of one event per team |
| `/data[?match=<id>]` | Data: everything the site measured, to download. Also the GitHub link and the public pages about the project (`PAGES_ABOUT` in `js/datapage.js`). Linked from the top bar (the GitHub icon; no tab), every footer, the homepage and under a match | `lists/data.json`, `downloads/index.json` and the simulation lists. Spreadsheet inputs, one match’s files or an event’s ZIP on demand |
| `/queue[?q=<team or event>]` | Processing queue: how much of the season is done, what is worked on, each waiting event's place in line, and a search by team or event. While every event is gone through again (`redo` in the file) it shows that instead, by group, with the events not on the site yet as a short list at the end; an event's Scouting tab says in its source line that its numbers will change. Both go by themselves when every event is live or the field is missing (`js/queuepage.js`, `js/queue.js`). Linked from the footer, the Events page and the Data page | `queue.json`, made anew every hour apart from the exports; `index.json` wins over it, so an event that goes live leaves the queue by itself |
| `/event/<event>` of an event still in the queue | Its place in line, teams, official matches and scores (`js/soonpage.js`); none of our own numbers. The usual event page takes over as soon as `index.json` has the event | `queue.json`, `tba/<event>.json` (not named in `index.json`; the page does without it) |
| `/training[/<event>]` | Training data: robot photos (linked only from the footer, "Robot photos"; no top-bar tab). See "Training data" below | `lists/teams.json`, `library/index.json`, `library/<event>.json`, the event's JPEGs |

Older route names are translated too: `#/home` -> `/events`, `#/home/<event>` ->
`/event/<event>`, `#/play/<id>[/<frame>]` -> `/match/<id>[/play/<frame>]`, `#/robots/<id>` ->
`/match/<id>/robots`, `#/auto/<id>[/<frame>]` -> `/match/<id>/auto[/<frame>]`, `#/autoteam/<n>` ->
`/team/<n>/auto`. A frame link: `/match/qm31/play/2034`, `/match/qm31/auto/400`.

- **Event > Matches**: The Blue Alliance's layout: Qualifications, then Playoffs, every official match in the event's
  TBA file plus any tracked match TBA does not list. Each row: match name, red and blue teams, official scores (winner
  bold). The match's name opens the replay; on a team page its result stands under (or beside) it. A match with no replay is greyed with the reason ("not
  played", "no video" when TBA lists no video, else "not tracked"). Desktop and tablets (> 760 px): one row per match
  in a grid, from 1000 px on two columns of them; phones: red over blue, with the match name on the left;
  no sideways scrolling. (Until 22 Dec 2026 the rows also had "Fuel, video", the score bar's fuel: removed as unneeded.)
  Above the list: *Every score*, a bar for every match, red up and blue down, the winner bright (touch or point to read a
  match), and *Playoffs*, the double elimination bracket (`BRACKET` in `js/eventcharts.js`: which match feeds which; where it does not
  fit it scrolls sideways, with a faded edge and buttons to each round). The alliance numbers come from round 1's fixed pairings, because the TBA file here has no alliance
  list. An event with finals only lists its matches instead.
  Yellow dots at a qualification score (also on team pages) are bonus ranking points: the total less 3 for a win or 1 for a
  tie. The event file does not say which bonuses they were; the match page does.
- **Event: one source of numbers per tab** (22 Dec 2026, owner's request to tell scouting data from rankings and ratings):
  Matches = official results; Scouting = this project's video tracking (yellow marks what to look at, grey-blue is the rest: `--scout`, `--bar`, `--bar-po` in style.css); Rankings = official ranks and ratings
  worked out from official scores (violet). The pictures are in `js/eventcharts.js`, tested in
  `tests/dashboard/event_charts.test.mjs`. No request beyond `season.json` and `season_matches.json`.
- **Rows that scroll sideways** (`js/scrollcue.js`, 27 Dec 2026): a row of choices (`.ec-seg`) or another scroller fades at the edge that has more.
  Call `cueRows(root)` after drawing rows of choices, and again after a redraw; `cueEdges(el)` for one other scroller. Rows of four choices
  or fewer wrap onto a second line instead (style.css alone).
- **The event a visitor came from** (27 Dec 2026): team links on an event's page go to `/team/<number>/matches?event=<key>` (`inEvent`
  in `js/pages.js`; to the matches since 1 Jan 2027, the owner's wish), and the tab scrolls to that event's matches. The team page opens
  Scouting and Autos with that event chosen, keeps it in the links of its tabs, and writes another choice into the address without a history entry
  (`setAddress` in `js/route.js`); `?event=all` is the season. Without it, or with an event the team has no tracked match at, the newest is chosen.
- **Event > Scouting**: *Each robot, match by match* (a dot per match, the average with its unit, a band over the middle half, with a key above; ordered by the average, the highest or lowest match, or either end of the middle half (`SORTS` in
  `js/eventcharts.js`), and the number at the end of a row is the one it is ordered by; passes are never ranked; fuel, auto
  fuel, passes, distance or stopped time; a measure no match here has is left out), *As the event went on* (first against second half of
  a team's tracked qualification matches, from 6 matches and a change of 10 fuel), *Where they spend the match* (own zone,
  middle with the bumps, opponents' zone; press a zone to order by it), *How much defence is
  played* (share of robots that played defence in qualifications and playoffs beside the average event, seconds of it per
  match and the event's place among all, the teams that did it most), *Does it match the ratings?* (our fuel
  estimate against EPA or OPR for fuel), the full table of tracked numbers, folded,
  and the event's totals as text.
- **Time defended** (23 Dec 2026): the same seconds seen from the other robot, `defd_s` per slot (last of `fields`) and `defd_s`, `defd_n` per team, `defended` per event
  and season (robots with 10 s or more, of those counted). Made by the season build; no check against video of its own yet.
- **Defence** (22 Dec 2026, owner's request): *close defence*, seconds of teleop within 5 ft of an opponent on their side of
  the field, both past the neutral zone; blocking in the neutral zone is not counted, nor is a robot that has stopped for 15 seconds. Worked out by
  `src/frc_vision_scout/defence.py` in the season build: `season_matches.json` `def_s` per slot (null = seen for less than 60 %
  of teleop, or no numbers for the robot), `season.json` `def_s`, `def_n`, `def_played` per team and `defence` per event. 10
  seconds or more is "played defence". Rankings ask for 3 matches where it was counted;
  events are ranked and averaged from 20 matches on (not the finals events of 2 and 16). An export without these hides it all.
  Checked blind against video by a Claude agent (24 stretches, 6 robots without any): see `defence.py`.
- The header of a team's page, an event's page and a match's Robots tab sticks while scrolling: its row of tabs with the name beside it
  (`js/pinhead.js`). Beside the name at the top is a link to The Blue Alliance (`eventMark`, `teamMark` in `js/tba.js`).
- **Event > Rankings**, first *How strong the field was* (`js/strength.js`): a bar per robot by our count, fuel EPA or fuel OPR, and the
  event's place among the official events by its 8th best robot. It needs 24 robots with a number. Our count is the one thing on this tab
  that is from our video, and the line at the top says so. Below it the official rank and record beside the rating, as bars with auto lighter, in order of either. The
  rating is EPA (see "EPA ratings" below), or TBA's OPR for an event without one (none on 24 Dec 2026);
  a mark shows a rating at least a sixth of the field (5 places or more) away from the rank. The full table is folded.
- **Match header**: breadcrumb (Events › event › match), the match's long name, ‹ › previous / next match of the same
  event (tracked matches only), a compact score box (teams with links, official scores, WIN) and the official result
  line with a TBA link (hidden on phones), then the sub-tabs. In qualification matches each
  alliance's score is followed by its official ranking points ("4 RP") and three dots for the bonus points in The Blue
  Alliance's order (Energized, Supercharged, Traversal), filled when earned. The total comes from the event's TBA file;
  the dots are filled in by `matchHeaderBonus` once the match's `meta.json`, which names the bonuses, has loaded.
  Playoff matches have no ranking points and show none (12 Dec 2026, owner's request).
  On phones (up to 700 px wide) the tab row is 34 px tall and the Field / camera / # row 32 px, below the usual 44 px
  touch size on purpose, to leave the height to the video and the field view (12 Dec 2026, owner's request).
- **Event files are loaded as needed** (12 Dec 2026): a match page or an event page requests only its own event's
  `tba/<event>.json`; the home, teams, team and training pages, and the first use of the search box, request the rest
  (`loadTba(index, keys)` in `js/tba.js`, called from `route()` in `js/app.js`). A first visit to a match page makes 6
  data requests instead of 16, which matters because every data request runs the hosting Worker.
- **Team page** (`js/teampage.js`, 22 Dec 2026) has three tabs. It replaced
  Matches, Compare matches and Auto routines; `/team/<n>/compare` opens Scouting.
  - **Scouting** (default, our video): the team in a few sentences (`js/teamsummary.js`, 23 Dec 2026), written by fixed rules from the
    numbers below, each linked to its place on the page: with fewer than 8 tracked matches, that first; two or more matches it did not play; the season, then the chosen event's usual auto start and favourite
    place in teleop (the most time for its size). Never what is not measured: loading, climbing, how well it defends. Then *Where it plays* (23 Dec 2026, `js/heat.js`), for one event or the season: teleop as a heat
    map, added up in the browser from the paths in `meta.json` (own wall left; out of sight for over 2 seconds is left out),
    beside all its autos as paths; *Match by match*, a bar per tracked match in groups by event with each event's average
    (fuel with its auto part and its range, auto fuel, passes, distance, stopped time; touch or point to read a match and
    open it). Under it its matches, one section per event (1 Jan 2027, `eventFolds`): bars of the chosen measure, or with the
    Bars / Table switch every number per match. The event whose bar is pointed at opens, with that match marked. On a phone the
    number stands on its bar. The CSV button saves all its tracked matches (`teamMatchesCsv` in `js/datapage.js`: the robots' file and the time stopped). On *Fuel* the chart also has lines that compare the video with ratings from official scores (below).
    *Against other robots* shows its average on a line with every other team (from 3 matches) and its place, among all
    robots, at its district's events, at the provincials (or its state or district championship) or at the championship in
    Houston, counting only the matches played there; *Time in each
    zone*, field zones per event beside the average robot; *How often it plays defence*, a square per match, and *How often it is defended*, the same for `defd_s` (the seconds an opponent is within
    5 ft of it in its own zone; everything about it stays hidden while the data has no `defd_s`).
    What a chart shows is behind the "?" beside its title (`js/help.js`, the browser's popover), not in a paragraph under it.
  - **The tabs stay at the top while scrolling**, with the team's icon, number and (on a wide screen) name (`pinHead`). The CSS variable
    `--pinned` is where that row ends; the page's `scroll-padding-top` uses it, so a jump or the Tab key does not end up under it.
  - **The fuel chart of *Match by match*** (`js/teamfuel.js`, 1 Jan 2027: the bars and the former season chart in one) covers all the team's events here,
    whatever event the maps show. A bar is our video estimate, with its auto part and a thin line for its range; each event's average is under its name. The
    white line averages the last 10 counted matches, carrying the average through gaps. The dashed violet line is fuel EPA after each official match, even where
    there is no video. The dotted cyan line is The Blue Alliance's fuel OPR (`coprs[team].fuel_total`), one value for each
    whole event. Missing ratings leave gaps. Total EPA includes tower points, so the chart leaves it out.
    A button per line, with its value at the chosen match, hides or shows it. A match is at least 12 px wide, so a long season scrolls sideways on a phone,
    the newest match first in view; the scale stays. Tap or point at a match, or focus the chart and press the arrow keys, Home or End: its event opens in
    the list below. A team without a fuel count has the two ratings only, with a title of their own (`fuelRatingsHtml`).
    Matches follow TBA's times of play within each event where available. EPA keeps its original schedule order, so a late
    replay can put an earlier rating at the right of the chart. The page flags this difference. The markdown team table
    gives fuel EPA at the end of each event and the event's fuel OPR using the files it already reads.
  - **Autos** (our video): the autos of one event at a time (first the newest with six or more; "All" for the season), grouped by where the
    robot started, then each auto on its own field. All paths are in the own-alliance frame (blue ones turned round), own
    wall left, outpost at the bottom. It and the maps on Scouting load the `meta.json` of the event's matches (about 40 KB each when compressed), kept for both.
  - **Matches** (official): season record and EPA, buttons to each event, then per event, the newest first, the rank, playoff result, EPA (or OPR for fuel) and every
    match with the team outlined, its W or L and the bonus ranking points. A team with no tracked match has this tab only.
- **Compare** (`js/comparepage.js`, 27 Dec 2026): two sides with the site's team search, then a row per measure with a bar per team on one
  scale (the three zones share theirs), the highest in yellow. The numbers are the team page's own: season averages from `season.json`,
  `defenceCount` and `defendedCount` in `js/teampage.js`, and the sentence about the usual start from `eventWords`, for the event the team page
  opens on. `tests/dashboard/compare_page.test.mjs` compares them with the team page's functions on the real files. A side of three gets
  the sum of its fuel, worded as an estimate and never as a prediction. Teams under 8 matches are named above the rows; unknown and
  repeated teams in the address are left out and named. Every change of a side is a new address, so Back undoes it.

### Off-season events

An off-season event (Chezy Champs, a local invitational) has pages like any other and a neutral "Off-season" label wherever it is listed.
The homepage's list of recent events leaves it out (the owner, 1 January 2027); its search finds it. On `/events` it stands in its own group after the official weeks, in both groupings. It is in no number of the season: counts, averages,
records, ranks, EPA, the Teams page, Compare, the season charts and the "All" download are official events only. A team's page lists its
off-season events under their own heading. A number that is not an official team (9970 to 9999, a second robot such as `610B`, or one in
the event's list) says "Not an official team" and has no page and no link to The Blue Alliance. When a robot's bumpers showed another
colour or number than the match list, the match page says so in a sentence; its alliance stays the one of the match list.
On the Events page they are the last group; the words "Also N off-season events" at the top open it and go there.

`js/offseason.js` is the one place that knows the names of these facts in the data (`FIELDS`), and `offseason.py` has the same names for
the scripts. Any page that adds up events or teams must ask it: `isOffseason(event)`, `offseasonAt(key)` (`js/tba.js`), `inSeason(index,
team)` (`js/data.js`). `season.json` must come with `season` totals, and each team's `season`, made from official matches only (`null` for
a team without any): the pages cannot take the others out again. Tests: `tests/dashboard/offseason.test.mjs`, `tests/test_offseason.py`.

## Training data: robot photos (`/training`)

A low-key page (footer link "Robot photos"; `js/training.js`) showing the robot
photo library: up to 12 clear field-view crops of each team at each event, the reference a vision model compares
against when the tracker may have swapped two robots. Photos were chosen by the software's bumper reads; a Claude
agent may approve one (bumper number clearly visible, or very clearly matches an approved photo of the same robot).
No photo has been approved by a person, and the page says so.

- Per event (picker, and a table of every event: photos, teams with 4 or more / 1 to 3 / no photo, approved, not
  checked, rejected) and per team (all teams of the event, teams with no photo as empty rows): each photo with a
  bumper-colour border, match (link to the replay at that frame when the match is on the site) and time into the
  match, speed (ft/s) and nearest other robot (ft and m), status ("Approved by a Claude agent: number visible",
  "... matches an approved photo" with a "See the photo it matches" fold, "Not checked yet", "Rejected"; who checked
  it and when in the tooltip) and source ("Chosen by the software's bumper reads" or "Read by a vision model"). The
  check's note is shown as one plain sentence per rule ("Bumper number read as this team by a Claude agent.",
  "Number not clearly legible; matched by a Claude agent to an approved photo of this team."); other notes are shown
  without internal experiment or step names. The data keep the full note.
  Filters: event, team (number or nickname), status, my marks (and source, when the library has more than one).
- Review without a server: three buttons per photo (Looks right, Wrong robot, Unclear; pressing the lit one again
  clears it), and an "All look right" button beside each team that marks that team's photos shown on the page
  that have no mark yet (marks already set stay). Marks are kept only in this browser (`localStorage` key `frc.training.review.v1`, every access in
  try/catch; with storage blocked the page still works and says the marks last only until the page is left). The
  count is shown with "Copy my review" / "Download my review" (CSV `file,event,team,mark,marked_at`, mark =
  `looks_right|wrong_robot|unclear`; `file` is the library's own photo path, the same key as the approvals file) and
  "Clear my marks". Nothing is sent anywhere.
- Images: `loading="lazy"` with width and height; a photo the server does not have is replaced by "Photo file not
  available here".

Data: `src/frc_vision_scout/dashboard_library.py` (see its docstring) writes `data/dashboard/library/`: `index.json`
(counts, per-event summary and versions), one `<event>.json` per event and the JPEGs
`<event>/<team>/<match>_f<frame>.jpg` (quality 85, never upscaled; 3,008 photos of the 11 Ontario events, 20 MB).
Its input is a library folder (`index.csv` + PNGs), an optional approvals CSV
(`file,status,rule,ref_file,checked_by,checked_on,note`; status `approved|rejected|unchecked`, rule
`number_visible|matches_photo|` empty), optional photos to leave out (`--exclude`, `--exclude-map`) and an optional
coverage table (teams with no photo). Re-running reuses the earlier JPEGs when the PNGs are missing (the Mac has only
some of them), so an approvals file can be applied here; `--backup DIR` keeps the replaced export. `write_index()`
then adds `"library": {"file", "version"}` to `index.json`; the page asks for `library/index.json?v=<version>`, the
event files with `?v=` from that file and each photo with `?v=<hash of the JPEG>`.

```sh
E=data/work/exp16_library_20261211
uv run python -m frc_vision_scout.dashboard_library $E/library --exclude $E/tables/audit_claude.csv \
    --exclude-map $E/tables/audit_teams.csv --coverage $E/tables/lib_coverage.csv [--approvals approvals.csv]
uv run python -c "from frc_vision_scout.dashboard_export import write_index; write_index()"
```

Hosted copy: published. `hosting/sync.py` uploads the library JSON and the photos under
`library/<event>/<team>/*.jpg`, and the Worker serves a `.jpg` only at that depth (see
[hosting/README.md](../hosting/README.md)).

## Field: 3D or 2D (Playback)

Playback's field, beside the video (one column: directly under it), is the **3D replay** by default. A two-state
switch above it, **Field 3D | 2D**, brings back the 2D map (the map, its key and everything drawn on it are unchanged
and behave exactly as before). The choice is kept in this browser (`localStorage` key `frcdash.fieldView`, `"3d"` or
`"2d"`, every access in try/catch; without storage the page starts in 3D each time). `js/field3d.js` holds the glue.

When a browser's graphics fail (seen in Firefox on Windows), it empties everything drawn on the graphics card. So every 2D canvas
goes through `context2d()` in `js/draw.js`, which keeps it in ordinary memory; never call `getContext("2d")` yourself
(`tests/dashboard/canvas_memory.test.mjs`). The 3D view is built again once the graphics are back; if they fail a second time in the same
match, or stay away, the 2D map takes over with a note, and pressing 3D tries again. The homepage goes back to its video alone.


- The replay is a component with its own repository, [frc-match-3d-replay](https://github.com/jonathannorris/frc-match-3d-replay)
  (see its `docs/index.html`). It is the git submodule `replay3d/`; its scripts
  are served as `/js/replay3d/` (below). The page imports `js/replay3d/replay.js` with a dynamic `import()` only
  when the 3D field is shown, so the 2D view never loads it or three.js.
- Data: the match's `frames.json` and `meta.json` the page has already loaded (passed as objects; the replay copies
  what it needs and changes nothing; `js/data.js` keeps only the last loaded `frames.json`, for any other match the
  replay gets the file's versioned URL), `field.json`, and `replay3d/team_types.json?v=<version>` (season robot types,
  tall or low; below). Without the team types every robot is drawn tall.
- The page drives time. The replay is mounted with `clock: "host"` (while playing it runs on between the frames the page sends
  and steers to them, so the picture moves at the screen's rate, not at 30 frames a second; paused it shows exactly the frame sent; no call the
  page makes on it fires a callback, so nothing echoes), `keyboard: "none"` (the page's keys work everywhere, also in
  full screen) and `ui: {scoreBar: "fullscreen", timeline: "fullscreen", chips: "fullscreen"}`: its own score bar,
  play / scrub / speed row and team chips are hidden in the page (which has its own score strip, transport, timeline
  and robot buttons) and shown in its full screen. With the timeline and chips hidden the replay puts its camera menu
  and labels button as small controls at the bottom left of the view.
  - Page to replay, on every render of Playback (each frame change, and each play / pause / speed change of the
    page's player, which re-renders): `seek(sec)` to the frame shown, in seconds from the match start (`meta.json`
    `events.match_start`, else the first tracked frame, as the replay counts), and `play()` / `pause()` / `setRate(x)`
    when the player's state differs from what was last given: they start, stop and pace the replay's time between
    frames, and its full-screen controls show the truth.
  - Replay to page: its controls only ask. `onRequestPlay` / `onRequestPause` play or pause the page's player;
    `onRequestSeek(sec)` seeks the page to that frame (light "scrub" seeks while asked repeatedly, one full seek
    200 ms after the last, then the frame is sent back, because the replay ignores `seek()` while its bar is dragged);
    `onRequestRate(x)` sets the player's nearest speed (asking above the player's fastest wraps to the speed nearest
    0.5, as the replay's 0.5 / 1 / 2 / 4 button cycles) and reports the speed actually set with `setRate`.
  - Robot selection both ways: the page's selection (robot buttons, map, cards, keys 1-6) calls `handle.select(slot)`,
    which fires no callback; a team chosen in the replay (its chips in full screen, Follow, the card's close) arrives
    through `onSelect` and goes through the page's own select, so the detail panel, timeline and cards follow it.
    Selecting a team also switches the 3D view to Follow robot; deselecting it goes back to the view before.
  - One team picker: the page's robot buttons under the field (`#robotPick`, `js/playback.js` `pickHtml`) are the only
    ones shown while the replay is embedded: red 1-3 then blue 1-3, each outlined in its alliance colour (the replay's
    chip look: radius 8, weight 800, tabular figures), the team number in bold, the selected one white (outline kept), a
    robot with no measured position in the match dimmed (still selectable), then ✕ (clear). One row on a 375 px phone (two at most:
    the red three, then the blue three). Each button's small shape (the 2D map's marker key) shows only with the 2D
    map: `js/field3d.js` sets `.f3d` on `#robotPick` while the 3D view is shown.
- **Broadcast looks from the video's side of the field** (27 Dec 2026), and so do the wide Overview, Follow robot and the light; the
  replay's own score bar (full screen) has the alliances in the video's order. At 26 of 45 events the video has red on the right.
  `redOnRight` in `sitedata.js` reads it from the tracks (x along the field against u in the picture), with too few points
  from `meta.broadcast.bar_swap`, else red on the left. Top-down, the tall Overview, the views behind the walls and the page's
  2D map and score strip do not turn. Tests: `tests/side.test.mjs` and `?run=side` on the test page, both in the replay's repository.
- Kept from the replay: drag to turn (on a touch screen embedded in the page, sideways; a vertical one-finger swipe
  scrolls the page; one-finger orbit in full screen), pinch or ctrl + scroll to zoom, the camera menu, team chips (full screen only; select, follow),
  labels, its **About** panel (what is measured, inferred and simulated; the balls are simulated and the software does
  not see every launch) and its **⛶ full screen** button: the browser's full screen of the replay, or where that is
  missing or refused (iPhone Safari; or no answer in 1.5 s) a fill-the-window mode with "Close full screen". That mode
  is `position: fixed`; no ancestor of the view has a transform, filter, contain or will-change. The view's box has
  `isolation: isolate` (keeps the replay's About layer under the pinned video and the docked transport while the page
  scrolls), lifted while the replay reports full screen (`.fs`).
- Size: 4:3, at least 240 px high; one column (<= 1100 px) at most 62% of the screen height. While it loads the box
  says "Loading the 3D view…" (then the replay's own "Loading match…"). The field and the robots show first;
  play waits (the button shows "…") until the 3D view has balls for the next 15 s of match, at most 10 s; YouTube's own
  play button too (paused, then started; pressed again it plays at once). The balls are simulated in a worker (`js/replay3d/sim-worker.js`, a plain file of this site, so
  `script-src 'self'` covers it).
- Falls back to the 2D map with a short note above it when WebGL 2 is not available, when the replay's code or its
  three.js file cannot be loaded (offline, blocked, or not published), when mounting fails, or when the replay reports
  `status.level` `"none"` with its reason (no robot can be shown, or its data or WebGL failed; no match on the site is
  in that state today). `"partial"` (some robots or the launches missing) keeps the 3D view and puts the reason in the note line,
  e.g. "3D view: robot positions were measured for 5 of 6 robots." The visitor's choice stays 3D; pressing 3D tries
  again. The replay is destroyed when the visitor switches to 2D, opens another match or leaves Playback (another tab
  or page); a mount still loading is aborted.

The replay is the git submodule `replay3d/` at the top of this project. `git submodule update --init` fetches the version this
project names (without it matches show the 2D map). `server.py` and `hosting/build.py` serve its `js/` folder as `/js/replay3d/`, all but
`main.js`, which belongs to its stand-alone page. To use a newer version, move the submodule to it and commit that here. The build stops when the
folder is empty or when a script imports an outside address that `server.py`'s script-src does not allow.

Season robot types (a designed export, never by hand):

```sh
python3 src/frc_vision_scout/robot_sizes.py                              # rescan all matches (2 min for 13,173)
uv run python -m frc_vision_scout.dashboard_replay3d                     # -> data/dashboard/replay3d/team_types.json
                                                                         #    + write_index(); --check, --no-index
```

`src/frc_vision_scout/dashboard_replay3d.py` checks `data/analysis/team_types.json` (every team
`tall` or `low`), adds `version` (12 hex digits of SHA-1 over the sorted content, as for `season.json`) and
`generated_at`, and writes `data/dashboard/replay3d/team_types.json` (232 kB, 3,280 teams on 30 Dec 2026) with a temporary file and a
rename. `write_index()` then adds `"team_types": {"file": "replay3d/team_types.json", "version"}` to `index.json`; an
unchanged source keeps its version and URL. Run both after every added event: a team without an entry is drawn tall.

Security policy: `server.py` allows exactly one more script, `https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.min.js`
(the file, not the host); everything else is as before (style-src keeps `'unsafe-inline'`, which the replay's
shadow-root stylesheet needs). Restart the server after changing it.

Hosted copy: published. `hosting/build.py` copies `js/` with its sub-folders and the replay (as `js/replay3d/`), and takes the
policy from `server.py`; `replay3d/team_types.json` is uploaded by `hosting/sync.py` like any other `*.json`.

## Video: picked automatically

Playback and Auto pick the video by themselves; there is no source switch (a source remembered by an older version
of the page is ignored):

1. the match's **YouTube full-field video** when the exporter found one (embedded player on
   `www.youtube.com` since 22 Dec 2026; `youtube-nocookie.com` before, which cannot tell that a viewer is signed in
   and so is refused with error 150 on networks YouTube distrusts). Nothing is drawn over the YouTube player and nothing is cropped: the robots are shown
   on the field map, timeline and cards, all following YouTube's clock;
2. else the **local file** when the server has it (only `server.py`, never the hosted site);
3. else a **virtual clock**, with the message "No video for this match (...). The field and timeline play on a
   virtual clock." A match that has neither a YouTube video nor a local file (all off-season matches so far) says it
   shorter: "We have no video for this match. The field and the timeline still play."

If YouTube fails to play, the page switches to the local file (or the virtual clock), says why and links to the
video on YouTube (errors 101 and 150 are worded as a likely sign-in request, not as the owner's choice); if the local file
fails, to YouTube. The local-file-only controls (Overlay on video, Boxes / Flights, Field camera / Full frame) are
shown only while the local file plays. The code for both sources stays (`js/player.js`).

- **YouTube**: which video is chosen by the exporter (see "How it works"). Play/pause, the step buttons, the keys,
  the timeline and the Auto scrubber drive YouTube's player; YouTube's own controls work too (the page follows
  any seek or speed change made there). Speeds are YouTube's (0.25-2x). Frame steps (`←`/`→`, `⟨` `⟩`) pause and
  seek to the middle of the next/previous frame; YouTube shows that frame exactly when paused (measured below).
  Keys go to YouTube's player once you click inside it; click the page outside the player to get them back.
  A muted YouTube player may show auto-generated captions: turn them off with its CC button.
- **Local file** (`data/videos/<match>.webm`, served only by `server.py`, so not on a static host): exact frame
  sync (`requestVideoFrameCallback`) and the optional drawing on the video ("Overlay on video", key `O`, off by
  default; then the Boxes and Flights layers, and Field camera / Full frame, key `V`).
- **Neither** (no YouTube video known and no local file, or both fail): the map, timeline and cards play on a
  virtual clock and the page says why.

Links can point at a moment: `/match/qm31/play/2034` and `/match/qm31/auto/400` open at that video frame (the old
`/play/qm31/2034` and `/auto/qm31/400` redirect there).

## Run it

```sh
uv run python -m frc_vision_scout.dashboard_export   # (re-)export every match in data/out -> data/dashboard
git submodule update --init                      # once: the 3D replay
python3 dashboard/server.py                      # then open http://127.0.0.1:8765/ (landing page) or /app.html (the app)
```

- Re-export after the pipeline has rewritten `data/out/<match>/` (e.g. `frc-vision-scout run qm27 --force`), then
  reload the page. `--match qm27` exports one match. A new match appears on its event page automatically once
  it has `tracks.csv` and `overlay.csv` in `data/out/<match>/` (the video, YouTube or `data/videos/<match>.webm`,
  is optional).
- `season.json` and `season_matches.json` (the list pages' aggregates) are rebuilt by the exporter every time it
  writes `index.json`. To rebuild them alone: `uv run python -m frc_vision_scout.dashboard_season` (`--check` prints the
  summary and writes nothing). Their versions in `index.json` change only at the next export (or `write_index()`):
  until then the page shows none of their numbers, as it takes only the version the index names (`ofIndex` in `js/home.js`).
- `server.py` is standard-library only (Python >= 3.9), listens on 127.0.0.1 only, `--port N` to change the
  port. `.claude/launch.json` (project folder) has a `frc-dashboard` entry for the same command.
- YouTube mode works in any current browser, phones included. The local file (AV1 WebM) needs
  Chrome/Chromium/Edge/Firefox; Safari plays AV1 only on Macs with hardware AV1 decode (M3 and later). If the
  local file cannot play, the page falls back to YouTube (or the virtual clock) and says so.

## What it shows

**Teams** (`/teams`, `js/teamlist.js`; rebuilt 22 Dec 2026): one measure (fuel, auto, defence, distance or top speed) at all
events, one district's or Houston's (`places`, `ranking`: teams with fewer than three matches there are left out; at some events only, averages are made from the matches'
own numbers by the rules of `season.json`, `averageAt` and `matchNumbers` in `js/teampage.js`, here and on the team page) drives
two pictures: the hill, a dot per team stacked over its number (`stack`; tap a dot or search for a team to see it in
yellow with its place), and the top teams with bars. The wall lists every team by number; the full table is made when its
fold is opened: 50 rows and a button for more, in a box of its own that keeps the column names and the team in view, with the Data page's file of team averages above it.
The Teams and team pages rank regional averages rounded as in `season.json` (one decimal, two for median speed). Ties share a place.
On phones the regions are a dropdown, and this year's page has no search box of its own: the one in the top bar finds a team. The lists of the other years keep theirs, as the top bar
does not know their teams. Enter in the page's search box opens the team when one is meant (`meant`). Team icons (here and on the team page) are the teams' own FIRST avatars, from The Blue Alliance's API:
`team_avatars.py` makes one small PNG per team, `data/dashboard/icons/<team>.png`, and the list `icons/index.json` with each one's version.
They are not in the repository: `hosting/sync.py` puts them in the public bucket, and the pages fetch `icons/<team>.png?v=<version>` from there, in the long
lists only as they come near the screen (`ICON_BASE` in `js/teamicons.js` is the one place that says where). On 1 Jan 2027 3,077 teams had one, among them 2,826 of the 3,636 with tracked
matches in 2026. The others, and any icon that does not load, get a pixel robot drawn from their number (`robotIcon`). A download made with `get_data.py` has no icons, so it shows robots.

**Data** (`/data`, `js/datapage.js`; 23 Dec 2026): spreadsheets (CSV) of every robot in every match and of the team averages, for the
season or one event; one ZIP per event with every match's `meta.json` and `frames.json`; one match's files and its positions as a CSV
(its `heading_sure` says which headings can be trusted: `sure` in `docs/headings.md`; the front is settled for about 7% of them, 27 Dec 2026);
and a short Python script that takes the ZIPs. The browser makes only the spreadsheet requested, when its button is pressed.
The initial view gets counts, sizes, the first six rows, match choices and file versions from `lists/data.json`.
Team averages need `season.json` and the team names. Robot rows use the official scores and one event list
or, for the whole season, `index.json` and `season_matches.json`. Positions use one match’s files.
Files are in metres, spreadsheets in feet. Passes are left out of the spreadsheets (`PASS_NOTE` in `js/data.js`). `/data` is the page
and `/data/...` are the data files, so it is in `EXACT_PAGES` (`server.py`, `js/route.js`) and not in `APP_PAGES`. The script names
itself, because Cloudflare refuses Python's default name.

Every title on the page is a link to itself (`title()` in `js/datapage.js`; its id is the title in lower case with hyphens), so `/data#spreadsheets` opens the page there. The homepage
links to `/data#how-long-a-match-takes`: change that title and the homepage's link has to change too.

**Where the data files are** (`js/datahome.js`; 29 Dec 2026): on frcscout.app the pages read them from `https://data.frcscout.app/`, a public bucket behind
Cloudflare's cache; on any other server from its own `/data/`. Always make an address with `dataUrl(path, version)`. The robot photos and their lists
(`library/`) are not in that bucket and stay at `/data/library/`. The policy in `server.py` names the address (`DATA_HOST`). Other apps may use the files:
the Data page says how under *Use the data* (`FILES`, `FILES_SAY`, `CACHE_SAY`; the times must be those the bucket has). A browser opens a JSON file of another address
instead of saving it, so the page fetches it and saves it itself.

**Small lists and packed copies.** Pages with tracking start with `lists/start.json` (events, file versions and which teams played
where) and load `lists/<event>.json` for the events they show (matches and their numbers). `dashboard/site_lists.py` makes both from
`index.json`: `hosting/sync.py` when it publishes, `server.py` when asked. In the pages, `loadLists(index, events)` (`js/data.js`) adds events to
`app.index`; until then `index.partial` is true and `index.matches` has only what was loaded, so count with `matchCount` and `teamCount`. If a list is missing or
newer than the start file, the page loads `index.json` instead. On frcscout.app each JSON file is read from `br/<same name>`, packed with Brotli 11
(`dashboard/pack.py`, kept in `packed/` beside the data folder), and from the plain address when that fails (`fetchJson` in `js/datahome.js`).

The start list also names three summaries by content version. `lists/scores.json` also has `opr`, four numbers for each event's strength
by fuel OPR (`field_strength` in `site_lists.py`, the same rule as `strengthOf` in `js/strength.js`, with a test for both); until it is there
the Events page leaves OPR out. `lists/scores.json` supplies the bars and official
counts. `lists/teams.json` carries event details, team names, places, ranks and records. Full official results
come from `tba/<event>.json` on an event or match page and for the teams selected on Team or Compare, including
appearances without video. `lists/data.json` uses the same ordering and column functions as the download buttons.
Missing or mismatched summaries fall back to the older files, including the whole index and figures for an old Data page.
Failed calendar and official file requests can be retried on the next visit or when the browser comes online.

Pass `read` to `site_lists.build` to read official files one event at a time and the published season totals.
With season figures, the publisher, packer and local server use Node to run `dashboard/download_list.mjs` during
list generation. For a local comparison, save the returned lists in a temporary directory and run
`node tests/check_summaries.mjs data/dashboard /path/to/temp/lists`. It compares event groups, bars,
official records, rankings, team names, examples and the season and per-event CSVs.

For the team chart, pass `site_lists.load_ratings(DATA_DIR, index)` as the third argument to `site_lists.build(index, figures, ratings)`,
where `DATA_DIR` is the dashboard data folder. The local server and packer do this. The event list gains
`fuel_epa[match_key][team]` for official matches, including those missing from the video index. This is part of the list's
version. Without match ratings the bytes stay the same. `addList` keeps these values on `index.events[ek]`. An older list
or a page using the whole index can still show video estimates and OPR without another request.

**Simulated matches** (above the spreadsheets): every whole match drawn in Blender, newest look first, with its video, its exact data and the
real match it follows, in three groups that fold (`simGroups`): Ontario provincials (open), Houston, Ontario district events. The list is `img/landing/sim.json`; the list, the stills and one ZIP per match come from `python3 dashboard/sim_matches.py
--from FOLDER --out FOLDER [--stills]` (FOLDER needs only the new matches: the others keep their line). The ZIPs and videos are on the public clip bucket (`experiments/synthetic/VIDEOS.md`), not on the
site: upload a new match's ZIP before the page that links to it goes live. A press on a match's picture plays it in YouTube's player (`films` in `js/film.js`); its id comes from
`dashboard/sim_youtube.json`, so add a new match there first. Its "Video" button saves the file through the Worker (`/data/videos/<file>`), which the local server does not have.
Below them the finals of 2025 and 2024 (`img/landing/sim_past.json`, from `python3 dashboard/sim_matches.py --past [--stills]`): no score, because the video repeats the real
match's, and "Real match" goes to The Blue Alliance. The bigger downloads (training packages, bumper pictures) are one link to the simulated matches' public page; the full list is
[experiments/synthetic/DATA.md](../experiments/synthetic/DATA.md).

**Train your own model** (after the script): the public training pictures of our models, `TRAINING` and `MORE_TRAINING` in `js/datapage.js`; also in the markdown version of the page. The files are on
the public clip bucket ([docs/training-data.md](../docs/training-data.md)), not on the site.

**How accurate is it?** (after the simulated matches): figures typed in as `ACCURACY` and `ACCURACY_SAYS` in `js/datapage.js`, which the text version uses too. A new
measurement changes them together with [docs/status.md](../docs/status.md).

**How long a match takes** (below the spreadsheets): a table of the steps with seconds a match, typed in as `STEPS` in `js/datapage.js`, not generated. One column
for the home PC (RX 9070 XT, 85 matches of a whole event) and one for a Mac mini M4 (six matches, one at a time), both of 27 Dec 2026; the comment above `STEPS` says how they were measured.
Above it: `EVENT_TIMES`, whole events on the home PC (31 s a match with the field camera only, 54 s for Waterloo with both alliance cameras), and `THEN_NOW`, the same five
Waterloo matches with the pipeline of 23 Dec 2026 and now (178 s and 54 s). Do not say the cameras alone make the difference between the two events: an event with them run by itself also overlaps its steps less.

**The ZIPs** are made by `python3 dashboard/event_zips.py`, after an export and before `hosting/sync.py`: `data/dashboard/downloads/<event>.zip`
and the list of them, `downloads/index.json` (version = hash of the file, asked for with `?v=`). A rerun makes only the events that
changed; `--check` compares every ZIP with the match files, byte for byte. Where the site has newer matches than a ZIP, the page says so;
an event without a ZIP shows neither the ZIP nor the script. One ZIP is one request, where an event's files one by one are about
120: on Cloudflare's free plan the site's data stops after 100,000 requests in a day (`hosting/README.md`).

**Events, event totals and rankings** (`/events`, `/event/<event>/scouting`, `/event/<event>/rankings`, `/teams`;
`js/home.js`, pages in `js/pages.js`)
- Event list: one card per event (name, dates, matches tracked of official with quals / playoffs, teams), by start
  date; each opens `/event/<event>`.
- Totals for one event (its Scouting tab), as text (`seasonFigures` in `js/seasonnumbers.js`):
  matches, robot fuel (estimate) and the fuel on the score bars, shots at the hub, passes to the own zone, dead time, and
  how many team names were worked out by software or are flagged for a check.
- Team rankings, season-wide on the Teams page (an event selector there opens that event's Rankings tab) or per
  event, folded under "All scouting numbers" (tracked and identity columns) on its Scouting tab and "All ranking numbers"
  (official and EPA columns) on its Rankings tab, sorted by any column (click the
  heading, again to reverse; team column pinned while the table scrolls sideways). Tracked columns (per match, all
  estimates from the video): fuel scored with low-high range, auto, teleop, hub launches, passes, seconds shooting,
  dead time (s), distance (ft), top speed (ft/s: each match's 95th-percentile speed, then the median over the team's matches),
  share of time in its own alliance zone / neutral zone / opponents' zone, detected share, share of matches whose fuel
  grade is A or B. Identity columns: matches where the team was named by software (grey "A") and matches where its
  alliance is flagged for an identity check. Official columns (TBA, shaded): qualification rank (all events: best
  rank) and W-L-T (all events: summed), and per event the fuel component OPR. No climb / tower figures.
  EPA columns (shaded violet, heading links to statbotics.io; see "EPA ratings" below): EPA, EPA rank, Fuel EPA,
  Auto fuel, Teleop fuel. One event: the team's EPA at the end of that event and its rank among that event's teams;
  all events: its season EPA (after its last match of the year) and world rank (tooltip: district rank). A dash where
  a team has no rating.
  **Passes** = fuel the robot launched toward its own alliance zone from the neutral zone or the opponents' side, per
  match (not aimed at a hub, need not be seen landing; tooltip on a number: how many were seen landing inside the
  zone). **Dead s** = seconds per match it sat still for no visible reason (not while launching, not at its tower in
  the endgame; the auto-teleop pause and frozen-video stretches left out). Both count only what the software saw (it
  does not see every launch). They come from per robot-match analyses, not from `meta.json`: a dash where a team's
  matches have not been analysed, and `*` (tooltip "from k of n tracked matches") where only some have. The older
  shot-detector count "launches classed as passes" (`pass` in `season.json`) is no longer shown.
- Minimum-matches rule: a team with fewer than 3 tracked matches (in the chosen scope) is marked "few", gets no
  position number and is listed after every team with 3 or more, whatever the sort; a checkbox hides them. Slots
  without a team number (R1-B3 "team unknown") cannot be ranked; they are counted in the event numbers and the note
  under the table says how many were left out.
- Rankings use the small lists above and `season.json` (which carries the EPA ratings). If the season
  file and the index list different matches (one rebuilt before the other, or matches left out of a publish), a line
  under the title says so.

**Playback** (`/match/<match>`, the match page's default tab)
- Order of the blocks, phones and tablets (<= 1100 px, one column): match header; the video (pinned at the top while
  the page scrolls) with the **score strip** directly under it (pinned with it); the local-file controls (only while
  the local file plays); the Field 3D | 2D switch and the **field (3D view, or the 2D map and its key)**; the robot
  buttons (then, on matches with name certainty, the closed key to the name labels); the timeline; the selected robot's detail; the
  official result.
  The transport is docked at the bottom of the screen as one row (when the window is at least 521 px tall; on shorter,
  landscape phones it follows the map). On phones (under 560 px, 47 px high) it holds 5 s back, play, 5 s forward, speed,
  sound and ⋯ (`#moreBtn`), which opens a second row above it with the one-frame and previous / next phase buttons
  (`.t-more`). There is no video time in it: the match clock is in the score strip, and the timeline's tooltip gives the
  video time. On a 375 x 812
  phone the match header, the video and the whole map fit on the first screen with the transport below them.
- Wide screens (> 1100 px): two columns, the video on the left with the score strip and transport under it, the field on the right next to the video with the switch, the robot buttons and the selected
  robot's detail under it; then the timeline and the official result across the full width. The match header is one
  compact row there (breadcrumb, title, previous/next, both alliances and scores). The video is sized from the window
  height as well as the column width, so the video, the score strip and the transport are all on screen without
  scrolling, and the field view (3D or 2D) is exactly as tall as the video; the 3D/2D switch sits under the view.
  A draggable divider between the two columns gives more width to one or the other: drag it, or focus it and use the
  arrow keys (Shift for bigger steps, Home/End for the limits); double-click or Enter resets it. The default is half and half
  in a window at least 1600 px wide and about 64% for the video in a narrower one. The split is kept in
  this browser (`localStorage` key `frcdash.playSplit`, every access in try/catch). Phones and portrait tablets have
  no divider and keep their own layout.
- The robot buttons' clear button (✕, and "Clear" on the Auto tab) is disabled while no robot is selected. Phones have
  none, it took a row of its own: a second tap on the picked robot clears, and so does the ✕ on the 3D view's label. The six
  Playback buttons fit one row there.
- The video (YouTube, untouched; or the local file, see above). With the local file and "Overlay on video" on
  (field camera only, or the full frame with the hub views and score bar: `V`), a canvas overlay locked to the
  displayed frame: detection box (alliance colour), marker at the tracked position (shape per
  robot number: 1 circle, 2 square, 3 triangle; shade per robot, as in `review.mp4`), team label, 2 s trail.
  Coasted (estimated) positions are hollow with a dashed ring, dashed label border and dashed trail.
  Yellow rays while a robot is inside a detected launch burst (grey for robots whose launches the fuel
  estimate treats as false). Optional "Flights" layer: each detected launch as a straight line from its launch
  point to the end of its detected flight (not the real arc), with a dot moving along it.
- Top-down field map in the camera's orientation (red end left, far side on top), same markers and trails; the
  selected robot's whole path so far is drawn faintly. Before the match, where the data has no positions, each robot waits
  at its starting place (`startPlace`: where its track begins); one that the camera first saw more than a second into the
  match is left out, as it is after the start.
- Score strip (`#liveStrip`, `js/playback.js` `liveAt` / `liveStripHtml`), one line under the video: red score, match
  clock, period (with the shift and its countdown in teleop, e.g. `TELEOP · Shift 2 · 0:18`), blue score, each score
  on its alliance colour; **HUB** is filled white on the alliance whose hub is counting now, faint when it is not and
  hidden outside the match. All values are the score bar read from the video at the frame shown (`ovAt`), updated
  with the other readouts (at most every 120 ms while playing, at once on a seek). Tabular figures and fixed-width
  numbers, so it does not jitter; worst case about 342 px wide by a character-width estimate, so one line on a 375 px phone (below 360 px the phase
  name is dropped while a shift is shown). During teleop the strip shows the shift's name and, beside it, the time left in the
  shift (`.ss-left`) in the match clock's weight: in its own box on wide screens, plain on phones so the strip stays on
  one line at 375 px.
- Timeline (click or drag to seek, hover for values; on a touch screen tap to seek and see the values, drag
  sideways to scrub, swipe up/down to scroll the page, tap a lane's left edge to select that robot): shifts named as in
  the official results (`shiftName`; the broadcast numbers them 1 to 6), hub counting, and a lane per robot (`drawLane`, shared with Auto): a grey band while it is
  in view, scoring yellow, passing light grey, a gap where it was out of view, and at its end the robot's fuel so far. Below, the two alliances' fuel, and the
  selected robot's estimate with its range in yellow. The time axis is video time.
- Detail panel for the selected robot, and the official result (see "The Blue Alliance").

> 2026-12-07, Playback trims: under the field map only the key is shown (detected, estimated, shooting). The
> Trails / Names / Shooting chips are hidden in Playback by `#view-play #layerToggles { display: none; }` in `style.css`
> (layers stay on; keys T, N and S still switch them; the Auto tab keeps its own chips). The robot detail box is hidden until a robot is selected (no "Select a robot" hint).

**Scoring attempts** (matches re-tracked since December 2026; `meta.json` `tables.robot_launches`, `season_matches.json` `att`, `att_few`,
`season.json` `att`, `att_n`): a column or a choice appears only where a robot has the number (`attemptsOf` in `js/data.js`). Not
counted is a dash, never 0; where far fewer were seen than scored (`attempts_low`, `att_few`) the match page says "at least" and
the averages leave the match out. The matches behind passes, dead time and attempts come from `pass_n`, `dead_n` and `att_n`
(`behind` in `js/home.js`); season files from before have only `extras_n`, and both are read. The older "Attempts seen" column is
shown until a table has counted attempts.

**Robot passes are not counted at present** (since the re-match of 23 Dec 2026 no match has them: `pass_own` is null and pages show a dash;
before, most were missed). Until a counter is good enough, no page highlights, sorts or ranks by passes, and `PASS_NOTE`
(`js/data.js`) stands where they are shown: match page, event page, team page and the season tables.

**Robots** (`/match/<match>/robots`, `js/stats.js`; rebuilt 22 Dec 2026): the six robots side by side (fuel, fuel in auto,
passes, defence, distance; the highest in each column but passes in yellow, a thin line for the range of each fuel estimate), under each
alliance its total with the fuel no robot in the rows has (human player, not known, a robot left out: `allianceTotal`), the check against the
official count (one sentence when both agree), a small heat map of each (`mapsHtml`; press one to pick it), then the picked one, at first the one with the most
fuel: a sentence with its numbers, its fuel shift by shift with the range of each estimate, where it was (time
spent, or its path), and its time by zone. Passes and defence come from `season_matches.json`, the rest from `meta.json`.
The full tables, and our fuel count beside the official one, are in the "All numbers" fold. Shifts have the game
manual's names on every tab: the broadcast's shift 1 of 6 is the transition, 2 to 5 are shifts 1 to 4, 6 is the end game.

Old and new fuel ranges. A match's `meta.json` has `fuel_method` (`range`, `grade`) only when its fuel files were
made since 14 Dec 2026; `season_matches.json` then has `range_method` / `grade_method` for that match, and the
totals of a season or event with at least one such match have `fuel_range_new_matches`. The match page words
both kinds the same way ("could be 54 to 212"); the "who scored it" table shows a range for the human player and the
balls nobody could be named for only without the key. The A to D grades are no longer shown on the match page.

`made_with` in `meta.json` (`detections`, `tracks`, `fuel`, `export`): the version of the results the match was made with (`src/frc_vision_scout/version.py`), since 2 Jan 2027. The page does not show it.

**Team links**: every team number or nickname shown anywhere (detail panel, tables,
official results, partners/opponents, Auto and Teams views) is a link to that team's page here (`<a href="/team/N">`,
so keyboard, middle-click and Back work). A team that has
no page (not in any analysed match, i.e. not in `index.json` `teams`) keeps its link to The Blue Alliance instead; the
team's page keeps a small labelled "The Blue Alliance" / "TBA" link.

**Team identities**: wherever a robot is named, the page shows its team number, not R1-R3 / B1-B3. Labels on the
map, timeline, buttons, headings and tables show the number alone, with no "?" for any team. How a slot was named, and
whether and why its alliance is flagged for a check, is in the data but not shown on the match page; `idMark` in `js/data.js` (a small grey "A" with
that text) is used there only for a slot without a team that may not have played. The table "All scouting numbers" counts both for each team. A slot with no team shows the slot label in italics with
"team unknown"; the page never guesses a team. The exporter copies `identity.json`'s per-slot confident reads
(`robots[slot].identity_reads`) and per-alliance flag (`identity_check`) into `meta.json`.

**How sure each name is, moment by moment** (19 Dec 2026, experiment 75; the grades are experiment 71's,
`src/frc_vision_scout/identity_certainty.py`). A match exported with name grades on (the default since
19 Dec 2026) has, per slot in
`frames.json`, `id_state` (`C` confirmed, `P` probable, `U` unknown, `-` none; one character per frame, indexed like
`status`), `id_cert` (the class letter) and `id_ok`, and `meta.identity_certainty` (rule, bar, and per robot
`named_s`, `confirmed_s`, `by_class_s`). Which events have them is in the
[status page](../docs/status.md).
The grades are the software's, from its own evidence (bumper reads, the visual
matcher); nobody checked them by hand, and the page says "confirmed by evidence", never confirmed by a person.
- Moving labels (2D map, video overlay, Auto map; `drawLabel(..., name)` in `js/draw.js`, `moveLabel` in
  `js/data.js`): confirmed = the filled label as before; probable = outlined (dark inside, shade border, the team
  number kept); unknown = the slot label (R1 … B3) in grey, no number. The border is dashed while the position is
  estimated, in every state; the marker stays filled / hollow by position as before. No "?" anywhere.
- No flicker: `smoothStates` shows a state shorter than 0.5 s that sits between two other stretches as a
  neighbour's (equal neighbours: theirs; else the nearer in certainty, on a tie the less certain). Display only; the
  data and the per-robot shares are unchanged. `render.smooth_states` uses the same rule.
- The detail panel and the Robots tab say for how much of its time on the field the software was sure of the number.
- Key: a closed fold "What the labels on the field mean" under the robot buttons.
- Not changed: the 3D view (it shows every number, see "Field: 3D or 2D"), the robot buttons, headings and tables,
  and every statistic (a team's numbers still count its whole track under its one name).
- Matches without the fields: `m.tracks[s].name` is null, `m.hasNames` false, and every page draws exactly as before
  (checked by hashing the map, timeline, cards, picker, detail panel and Robots view against main on 2026onwat_qm22).
  Tests: `node --test tests/dashboard` (`name_certainty.test.mjs`).

**A recording that skips the end of the match** (25 Dec 2026): the bar's clock jumps from, say, 0:13 to 0:00 and the
picture to the field after the match. `skippedNote(meta)` (js/fuelcount.js) says so above the comparison on the Robots
tab and below the official result on the Match tab, where `meta.match_window.bar.clock_vs_video_s` is 2 seconds or more
(63 matches: 52 of Windsor, 8 of Newton, 2026iscmp_qm43, 2026oncmp2_qm67, 2026onwel_qm15). The pictures of 15 of
them were looked at (all 8 of Newton, 5 of Windsor, the two others in Ontario): each jumps from play to the field after
the match. A match with
`meta.clock_gaps` shows the `note` of each gap instead (clock_gap.py, gaps anywhere in the match). Below 0 the bar stood still and nothing is missing. Stalls earlier in the match (`cuts`) do not count towards it.

**A part of the match of which the broadcast showed less than half** (26 Dec 2026, `not_shown.py`, docs/pipeline.md): `meta.not_shown.periods` names the parts
(`auto`, `shift1` to `shift6`). There the robots' numbers are null, never 0, and so are the sums that need them. The pages show a dash or leave the number out:
the comparison, the robot's own part, the tables, the auto cards ("Not seen in auto"), the event and team pages. In `robot_fuel` such rows also carry
`fuel_not_known`, which makes the bars per shift draw a dash; `scouting_summary` does not, because the page's words for that are "the scoreboard in the
video broke". `frames.json` has no position where there was no picture (null, `status` `-`) and no running fuel from the start of that part on. Null in the season files needs nothing new: it is what a
robot that may not have played has.

**Not seen: a gap longer than a second is not drawn as known** (19 Dec 2026, experiment 75; the same rule in the 3D
view and the comparison-overlay script). A robot is *not seen* for the whole of any unbroken run of `status` `c`
(position estimated) longer than round(1.0 × fps) frames (30 at 30 fps); a run of that length or shorter stays
"estimated" (hollow marker, dashed) as before. It needs only `status`, so it applies to every match. Display only:
the exports and every statistic are unchanged (they still count the estimated positions).
- Helpers in `js/data.js`: `NOT_SEEN_S` (1.0), `notSeenFrames(fps)`, `coastDepth(status)`, `coastRunLength(status)`,
  `notSeenMask(status, fps)`, `notSeenAt(m, s, f)` (`{ secs, lastFrame, last }`, `secs` counted from the last
  detected frame), `notSeenText` ("not seen 4 s", "<1 s" in the first second), `seenShare(m, s)`, `seenBarHtml(m, s)`;
  `decode` adds `m.tracks[s].cDepth` / `cRun`, `m.notSeenN`, `m.notSeenRuns`, `m.estRuns`, and `trackAt` returns
  `notSeen`. The renderer's copy is `render.not_seen_mask` (see below).
- Video overlay (Playback and Auto, local file): nothing for that robot (no box, marker, label, trail or rays) from
  the first frame of the gap; other frames' trails leave not-seen points out.
- 2D map and Auto map: a faint hollow marker (`NOT_SEEN_ALPHA` 0.4; its label, which follows the name rules, 0.6)
  held at the last detected position before the gap; its trail stays frozen there and grows no further. When the
  robot is seen again the marker jumps to it: no line is drawn across the gap (clearer on a phone than a dashed
  link). The Auto map's bold "driven so far" path also leaves not-seen stretches out; its faint whole-auto path (the
  exported `meta.auto` summary, estimated parts dashed) is unchanged.
- Detail panel: "out of view" in place of zone and speed; the tooltips say "not seen N s".
- Timeline and Auto scrubber: a gap in the robot's lane.
- Key: one line under the 2D maps ("faint: out of view, shown where last seen"). Tests: `tests/dashboard/not_seen.test.mjs`, `tests/test_render_not_seen.py`.
- Review video (`render.py`): the same rule (`NOT_SEEN_S`, `not_seen_frames`, `coast_depth`, `coast_run_length`,
  `not_seen_mask`; `SlotArrays` works it out over each slot's whole track and adds `not_seen`, `ns_depth`,
  `last_x_m`, `last_y_m`); nothing on the camera view, a faint marker and label at the last seen spot on the minimap
  (`draw_not_seen`), and "not seen N s" in the panel row in place of zone and speed. Frames with no robot not seen in
  the 2 s trail window are byte-identical to the renderer before the rule.

**Seen in alliance camera** (19 Dec 2026, experiment 75, branch `feat/site-view-seen`; export fields in
`docs/pipeline.md`, "Alliance views in the site data"). When a slot has `pos_state` (same length as `status`), `v`
there counts as seen; without it (an event with "none" under alliance views in the [status page](../docs/status.md), as a rule) the page works from `status` exactly as before
(checked by hashing the Playback map, timeline, cards, picker, detail panel and key, and the Auto map, scrubber and
key, against main on 2026onwat_qm22).
- The rule: the state of slot s at frame f is read from `pos_state` if present, else `status`: `d` detected, `v` seen
  in an alliance camera, `c` estimated, `-` no track. The not-seen rule runs over that string: a robot is not seen for
  the whole of any unbroken run of `c` longer than round(1.0 × fps) frames, so a `v` frame breaks a run. "Not seen
  N s" counts from the last `d` or `v` frame, and the last-seen position is that frame's position. The seen share and
  bar count `d`, `v`, and `c` in a run of at most a second. The k-th `v` (counting from 0) uses `pos_view[k]` (`r`
  or `b`) and `pos_vbox[k]` (`[x0, y0, x1, y1]`, 1920×1080 video pixels); lists whose length differs from the `v`
  count are ignored (the robot is still drawn as seen, with no box on the video).
- One place answers "what state is this robot in at this frame": `stateAt(m, s, f)` in `js/data.js` returns `d`, `v`,
  `c`, `n` (not seen) or null. `posFields(t)` decodes a slot (`pos`, `seenSrc`, `cDepth`, `cRun`, `vIdx`, `view`,
  `vbox`); `trackAt` adds `inView`, `view`, `vbox`, `state` (and `coasted` is false on a `v` frame); `decode` adds
  `m.hasViews` and `m.viewRuns`. Wording: `VIEW_TEXT` ("seen in alliance camera"), `seenWord(t, long)`.
- 2D map and Auto map: a `v` robot is drawn at its tracked (x, y) as a filled marker at full strength, with a small
  light-grey camera mark (`drawViewMark`, `js/draw.js`) at its lower right. Key line only when `m.hasViews`
  (`VIEW_MARK_SVG`, "seen in alliance camera (under the field view)").
- Readouts: card "seen in alliance camera", detail panel and tooltips "seen in alliance camera (red|blue)".
- Timeline and Auto scrubber: a thin solid line in the robot's colour along `v` stretches.
- Video overlay (local file): nothing at the projected spot (u, v); the box from `pos_vbox` in that alliance camera's
  picture, in the alliance colour, with its label and the camera mark. Trails leave `v` points out. In "Field cam
  only" mode that part of the frame is hidden, so the box is not visible.
- Tests: `tests/dashboard/view_seen.test.mjs`. The 3D view (`js/replay3d/`) and `render.py` are not changed here.

**Teams that did not play**: when the tracker's no-show rule finds that a scheduled team was not on the field
(`docs/pipeline.md`, "When a robot does not show up"), the export sets `robots[slot].absent: true`,
`absent_basis` (`rule`, `rule_dq` or `checked_list`), `absent_note` (one short sentence) and `absent_reason` (the
long rule sentence with shares and percentages), keeps the team number, and the slot has no track (status `-` in
`frames.json`). The page shows only the short note, without how it was checked (`shortNote`). The page then:

- match page: the header and the robot button show the number crossed out with "DNP"; selecting it shows a short
  "did not play" note instead of live values; the 2D map draws no robot for it and the timeline row says "DNP";
  the 3D view (which does not read the flag yet) shows a note above it saying the team did not play and that a
  parked robot may still appear there;
- Robots tab: "Did not play this match" in its row and the short note when picked; the tables show "did not play";
- Auto tab: "Did not play this match" instead of a path;
- headings and tables: a small dashed "did not play" tag after the number (instead of the grey "A");
- event and team pages: the team is listed in the match row with "DNP" and its number crossed out; the team's own
  row says "did not play"; "Matches tracked" does not count it and says "did not play in N";
- rankings and season tables: the match is not in the team's averages; `season.json` adds `dnp` (count) to the
  team's STATS and `absent_slots` to the event and season groups; `season_matches.json` adds `dnp` (slots) to the
  match. All three keys appear only where a no-show exists.

**Auto** (`/match/<match>/auto`, the match page's Auto tab; a team's autos are on its own page, `/team/<team>/auto`): the
autonomous period only. Its block order
follows Playback (video, map, map toggles, then the rest; transport docked at the bottom on phones and tablets). Its frame range is the score bar's AUTO phase (`overlay.csv` `phase == auto`, e.g. qm31 frames 163-761).
- The auto video (YouTube or the local file with the optional overlay, as in Playback), played and
  scrubbed over the auto period only (Loop toggle; stops at the end of auto; ±1 s and previous/next 5 s mark buttons), synced to a field map with all six auto paths (detected = solid, estimated =
  dashed and thinner; faint = still to come, bold = driven so far; arrowheads for direction, white dots every 5 s,
  start = marker in a white/black ring (hollow when the start position was estimated), end = cross, rays where it sent
  fuel off: yellow for scoring, light grey for passing, the timeline's colours). A scrubber in seconds of auto has
  the same lanes as Playback's timeline. A line under the map says when the picked robot scores and passes (`#aTimes`,
  `autoTimesLine`). On phones the bar at the bottom is one row as in Playback, with Loop, and without the auto seconds (the
  scrubber shows them). `/match/<match>/auto?team=610` opens with that team's robot picked; a team that is not in the match
  is ignored. Below, a small picture per robot, drawn as on the team pages (`drawAutos`: own
  wall on the left), with its fuel and that estimate's range (`barHtml`), where it started, when it scored and when it passed (`autoWords`).
- Scoring or passing, one rule (`mostlyPasses` in `js/data.js`): a stretch in which a robot sent fuel off is passing when it holds more passes than
  scores (`launchKind`), else scoring. `autoBursts` gives the sentence and the maps the timeline's answer; a stretch the export joined from several is what
  most of its time on the timeline is. Team pages load no frames, so they count the same rule from the auto's own rows, which do not say where the fuel
  landed: 34 of 5,230 stretches read differently there (sample of 2,555 robot autos, 26 Dec 2026).
- `null` in the data is "not known" and shown as a dash or left out, never as 0. A part of the match of which more than half was not shown
  (`meta.not_shown.periods`) is named under the official result and on the Robots tab (`notShownText` in `js/fuelcount.js`); when it is auto, the cards
  here say "Not shown in the broadcast". Where a second or more of the part was shown (`shown_s`) both say "most of" it, "Mostly not shown".
- Auto times are match time. The export counts them from the first frame of auto on the video, so where the video begins after the match did
  (`start.not_shown_s` on the robots and a negative `events.match_start`) `autoLead` adds the missing seconds to all of them: the sentence, the clock, the
  scrubber, its tooltip and the marks on the map. Where the video runs from the start but shows something else, `match_start` is not negative and nothing is
  added. In both cases the scrubber hatches the seconds not shown.
- A team's autos are drawn in one "own-alliance" frame. The REBUILT field is point-symmetric: the red and
  blue towers (y 4.32 / 3.75 m), depots (2.11 / 5.96 m) and outposts (7.40 / 0.67 m) and the AprilTags map onto each
  other under a 180-degree rotation about the field centre, (x, y) -> (L - x, W - y), not under a mirror (which would
  swap the depot and outpost sides). Blue runs are rotated into the red frame: own wall on the left, outpost at the
  bottom, depot at the top.

**The Blue Alliance** (official data, fetched by the exporter, never by the page): team numbers, match names and
the event link out to thebluealliance.com (small ↗; plain links, the page itself never contacts TBA; team numbers
link to the dashboard's own team page when the team has one). Event pages: match list, scores, ranks and records
from the event file. Match header: official scores and winner. A small TBA link sits beside the match's name. Playback:
the official result (`officialResult` in `js/tba.js`): a box score with a row per alliance and a column per part of
the match (a row adds up to its score; tower, fouls and adjustment only when they gave points), then ranking points,
surrogates and disqualifications in words, and links to the match on The Blue Alliance and on FIRST's results site (`firstUrl`;
checked 22 Dec 2026 on a sample from every event on the site: same teams and scores). Robots, under "All numbers": official hub fuel per period
beside the score bar's count for the same period (bar shift 1 = transition, 2-5 = shifts 1-4, 6 = endgame). Auto: official auto fuel per alliance. Team page: nickname, event rank and record, TBA
ranking averages, component OPR for fuel vs the pipeline's per-match estimate, and every match the team has at the
event (partners, opponents, score, result, RP) with the analysed ones marked and a Replay button. Nicknames appear
next to team numbers. Official numbers are tagged OFFICIAL · TBA; TBA has alliance totals only, so per-robot fuel
is always an estimate. Without TBA data (no key, no network and no cache, `--no-tba`) the links still work (they
need only `event_key` in `match.json`) and the official parts say they are unavailable.

```sh
uv run python -m frc_vision_scout.dashboard_export --tba-refresh   # revalidate cached TBA data now (else after 6 h)
uv run python -m frc_vision_scout.dashboard_export --tba-offline   # TBA cache only;  --no-tba: no TBA at all
uv run python -m frc_vision_scout.tba fetch 2026onham2             # just fill / refresh the cache (data/tba/)
```

**EPA ratings** (worked out on this Mac by an explicit command, never by the exporter or the page): EPA is
Statbotics' rating of a team's contribution to its alliance's official score. `src/frc_vision_scout/epa.py` works it out
from the official results with Statbotics' method (statbotics.io has failed for most events since 14 Dec 2026), not from
this project's video. Where we hold Statbotics' own ratings of an event, ours are within 0.02 points on average.

```sh
uv run python -m frc_vision_scout.epa fetch --year 2026   # official results not held yet (The Blue Alliance) -> data/epa_results/
uv run python -m frc_vision_scout.epa rate                # rate every event in index.json, no network -> data/dashboard/epa/
uv run python -m frc_vision_scout.epa compare             # against the Statbotics files we hold, no network
```

- **When to run it:** `hosting/add_event.py` does it for a new event. By hand: fetch, rate, then `write_index()`, which
  folds the files into `season.json` and gives it a new version. `rate` knows only the events already in `index.json`.
- The season and list builds read `data/dashboard/epa/<event>.json` (`ok`, `status`, `fetched_at`,
  `teams{team: {epa, auto, tele, fuel, rank, of, n}}`, `matches{TBA match key: {team: {fuel, epa}}}`) and `epa/season_<year>.json` (`teams{team: {epa, auto, tele, fuel,
  rank_w, of_w, rank_d, of_d, district, n}}`).
- Run `rate` again to add match ratings to older files before building the lists. EPA starts from earlier seasons and
  changes slowly. Each match records all six teams after the update, including an unchanged rating when the method
  skips an update. The last entry for each real team in rating order agrees with its event rating. The lists take only fuel.
  Placeholders 9970–9999 stay in match history. EPA team rows, ranks and counts exclude them.
- Fields: `epa` = all points without the opponents' fouls (includes tower points; no tower column on purpose); `auto` /
  `tele` / `fuel` = fuel points in auto, in the rest of the match (transition, shifts and the endgame period), and both;
  `rank` / `of` = place by `epa` among the event's teams; `rank_w` / `rank_d` = place in the world / the district; `n` =
  matches counted.
- `2026oncmp` holds only the 6 teams of the provincial finals (the divisions are `2026oncmp1` / `2026oncmp2`), rated as
  they stood right after it. Statbotics' file for it holds their ratings after Houston, so `compare` shows 29 points there.
- `statbotics.py` and `data/dashboard/statbotics/` (Statbotics' own answers, same shape) are used only for a season
  without a file in `epa/`; the pages tell the two apart by `statbotics.source` in `season.json` (`computed` or `statbotics.io`).

Units: speeds are shown in ft/s and distances in feet everywhere in the page; the exported data stay in metres
(conversion only in `js/data.js`).

### Keys

Space/K play-pause · ←/→ or ,/. one frame · Shift+←/→ 1 s · J/L 5 s · PgUp/PgDn previous/next phase or shift
start · Home/End match start/end (Auto view: auto start/end; PgUp/PgDn: previous/next 5 s mark) · [ ] speed · 1-6 select the robots in button order (red 1-3, blue 1-3; the order of the official teams, `slotOrder` in `js/data.js`) · Esc/0 clear · T N S layers
(trails, names, shooting) · M sound. Local file only: O overlay on the video, B F its boxes and flights
layers, V field camera / full frame.

Everything has a touch path: the transport buttons (⏮ −5 s ⟨ ▶ ⟩ +5 s ⏭ = previous phase, 5 s, one frame,
play, ...; on phones some are behind ⋯), the robot buttons under the map (select, and a second tap clears), tapping a robot on the map, its row or its timeline
lane, and tapping anything that shows a tooltip with a mouse (chart bars, table headers, tags).

### Phones and tablets

Portrait phones (375-430 px): top bar in two rows (title, Events / Teams, ?; then the search box full width), no
sideways page scrolling anywhere; event and team match lists stacked (red over blue), tables scroll sideways inside
their own box, the team list in one column, controls at least 44 px on touch screens. Match page: breadcrumb shows
the event only, ‹ › without labels, the official result line hidden (it is at the end of Playback); the video is
pinned at the top of Playback and Auto while the rest scrolls under it, the map sized to the width directly under it,
the transport docked at the bottom (see Playback for the full order). Phones in landscape: the player is pinned on
the left and the rest scrolls on the right (the transport then sits in the right column). Tablets (<= 1100 px): one
column like phones. YouTube's player needs at least 200x200 px, so on phones it runs edge to edge.

## How it works

- `src/frc_vision_scout/dashboard_export.py` reads `data/out/<match>/` (read-only) and writes
  `data/dashboard/<match>/meta.json` (stats tables, heat grids, 10 Hz paths, events; ~0.2 MB) and
  `frames.json` (per-frame tracks, boxes, status, zone, shooting flags, fuel estimates, score bar as change
  points, launches; ~1.9 MB), plus `field.json` (geometry from `field_geometry.py`, colours parsed from
  `render.py`/`field.py` without importing them) and `index.json` (matches and team -> matches).
  It accepts a CSV only if it did not change while being read, ends with a newline and has consistent rows
  (six robots per frame for tracks); otherwise it retries (`--retries`, `--wait`). Each match is written to a
  temporary folder and swapped in, so a failed or interrupted export leaves the previous one. Files older than
  their inputs (e.g. `fuel_timeline.csv` older than `tracks.csv`) are flagged in `meta.json`
  `warnings` (not shown on the site).
- Frame rate: from the video header (ffprobe, container only) cross-checked against `overlay.csv`'s `t`
  column (qm31 30/1, qm27 30000/1001). Both videos are constant-rate with every packet within 0.5 ms of
  k/fps, so data frame k is the browser's frame at time k/fps.
- Which YouTube video: the exporter takes the match's videos from TBA (`data/tba/`), looks up each one's
  title once through YouTube's oEmbed endpoint (no key; cached in `data/youtube/oembed.json`, failures retried
  after a day) and picks the one whose title contains "Full Field" (case and spacing ignored). It warns, and
  picks none, when there are several or none. Overrides, strongest first: `youtube_id` in the match's
  `match.json`; an 11-character id in brackets in `match.json` `source_video` (the analysed file's name; a
  warning is printed if it differs from the title rule). `youtube_offset_s` in `match.json` (default 0) shifts
  the clock when the upload is not the same cut as the local file. `--youtube-offline` uses the cache only,
  `--no-youtube` skips YouTube. Match folders in `data/out/` without `tracks.csv` or `overlay.csv` (still being
  processed) are skipped and listed, never exported half-done.
- Sync, local file: `requestVideoFrameCallback` gives the presented frame (`round(mediaTime * fps)`); without
  it the page polls `currentTime` each animation frame. Seeks go to the middle of the target frame
  (`(f + 0.5) / fps`). The overlay canvas is sized to the video box (ResizeObserver) and scaled by
  width / 1920, so it stays aligned at any size and in both crop modes.
- Sync, YouTube (`js/player.js`): YouTube time = local file time + `youtube_offset_s`; data frame k is shown at
  YouTube time `(k + 0.5) / fps + offset`. The page reads `getCurrentTime()` on every animation frame (and on
  a 20 ms timer when the browser throttles animation frames while the cross-origin player plays), extrapolates
  between reports with the playback rate, eases towards each new report and re-anchors on play, pause, seek,
  rate change and buffering. After a seek it holds the requested time until YouTube reports it. Pausing
  re-seeks to the middle of the frame being shown, so a paused picture and the data always agree.
- Measured (Chrome in the Claude desktop app, both matches, 30 fps and 29.97 fps): paused after a seek, the
  burned-in score-bar clock changed exactly at the data's clock-change frame at all 8 checked ticks (offset 0
  for both uploads); frame steps landed on the expected frame. Playing at 1x, the page's frame was within
  about 1-2 frames (30-70 ms) of the picture at the observed ticks, at most ~3 frames; `getCurrentTime()` vs
  the shown frame: median 0.7 frame behind, worst 5 frames when the throttled timer was late. At a fast
  robot's 12-15 ft/s, 2 frames is under 1 ft on the map.
- `server.py` serves `dashboard/` at `/`, `data/dashboard/` at `/data/`, `data/videos/` at `/video/` (videos
  are never copied), with single-range `Range` support (206 / 416), HEAD, keep-alive, `Cache-Control:
  no-cache` and a Content-Security-Policy that allows only the page's own files plus YouTube's player script
  (`https://www.youtube.com/iframe_api`, `https://www.youtube.com/s/player/`), player frame
  (`https://www.youtube.com`), the 3D field's one three.js file
  (`https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.min.js`) and Cloudflare's visitor
  counter, which only the hosted site has (`https://static.cloudflareinsights.com/beacon.min.js/`; `hosting/README.md`, "Visitor numbers").
- Hosted copy: https://frcscout.app (Cloudflare; see `hosting/README.md` for deploy, data sync and roll
  back). `dashboard/` plus `data/dashboard/` as `/data/` is the whole app. The local file is unavailable there (the
  page detects that and uses YouTube). The CSP header is copied from `server.py` at deploy time. `meta.json`
  `video` holds the local file's relative path, size and URL (harmless, but unused when hosted).
- Data URLs: `js/data.js` asks for match and event files as `...json?v=<export time>` (from `index.json`), so the
  hosted site can cache each export for good and a re-export is a new URL. `server.py` ignores the query. The bucket keeps only the newest export, so a page opened before an
  update could get the two files of a match from two exports: `matchFiles` compares them (`sameExport`: paths and fuel totals) and asks again.
  The same goes for `season.json` and `season_matches.json`, whose numbers are found by slot: of another version than the open page's index they are
  not used (`ofIndex`), and the page has no such numbers until it is loaded again. A team's page leaves out a `meta.json` that has another team in the slot.
  `index.json` and `field.json` are asked for without a version and re-checked on every load. `season.json` is asked
  for as `season.json?v=<version>` from `index.json` `"season": {"file", "version"}`, where the version is a hash of
  the file's content (not a time), so an unchanged aggregate keeps its URL. Without that entry the page has no season
  numbers and says so: a file of an earlier build may still be there under that name.
- Season aggregate: `src/frc_vision_scout/dashboard_season.py` (standard library only) reads every
  `data/dashboard/<match>/meta.json` (the folders `write_index()` lists) and writes `data/dashboard/season.json`
  (temporary file + rename; 729 kB for 1,967 matches / 745 teams). `write_index()` calls it just before writing
  `index.json`, inside a try/except, so a failure there only means the index has no `"season"` entry. Shape:
  `season` and `events[event_key]` hold matches, quals / playoffs, teams, robot slots, slots without a team,
  matches with such a slot, totals (robot fuel estimate and range, score-bar fuel, official fuel and in how many
  matches, distance, hub launches, passes, shooting seconds) and identity counts (hand / software / flagged);
  `teams[team]` holds `season` and `events[event_key]` stats: `n`, mean per match of the scouting summary's
  `total_fuel_est` / `_low` / `_high`, `auto_fuel_est`, `teleop_fuel_est`, `hub_launches_detected`,
  `seconds_shooting`, shots summary `launches_pass` (summed over periods), robot summary `distance_m`,
  `detected_frac`, zone shares from `s_<zone>` (own / opponent by the team's alliance), the median of
  `p95_speed_mps`, the mean share of match time in gaps of more than 5 s where the distance is a guess (`dist_gap`, null for matches exported before
  26 Dec 2026), the count of fuel grades, and identity counts (`id_hand`, `id_soft`, `id_flag`, as the grey "A"
  in `js/data.js` `identityOf`). Metres and m/s, like every exported file; the page converts. `build_season(exclude=...)`
  leaves matches out (e.g. ones not published). When `data/dashboard/epa/` (or `statbotics/`) has files, each team's `season` and
  `events[event_key]` entry also gets `sb` (the EPA figures above) and the file a top-level `statbotics`
  summary (per event `ok`, `status`, fetch date); these are added keys only, so an older page ignores them, and they
  are part of the content hash, so new ratings give a new `?v=`.
- Per-match figures for the list pages: the same build also writes `data/dashboard/season_matches.json` (temporary
  file + rename; 641 kB raw / 140 kB gzipped for 1,967 matches): `{generated_at, version, slots, fields, matches{id:
  {bar: [red, blue] score-bar fuel, s: [R1..B3 rows]}}}` where each slot row follows `fields` = `fuel`, `fuel_lo`,
  `fuel_hi`, `auto` (fuel estimates, whole numbers), `pass_own`, `pass_own_land` (whole numbers), `dead_s`, `dist_m`
  (one decimal), `grade` (A-D or null), `def_s` (one decimal), `att`, `att_lo`, `att_hi` (whole numbers) and `att_few` (1 or 0);
  null where the match has no such figure. New fields go at the end. Slots are the site's own (meta.json),
  so the event and team pages join it to the TBA match rows through `index.json`'s match id and slot, never through a
  TBA team list. `version` is a hash of the content; `write_index()` adds `"season_matches": {"file", "version"}` to
  `index.json` (an added key; `season.json` and its version are unchanged by this file).
- Scoring attempts (added keys, `dashboard_season.py`): from `tables.robot_launches` (docs/pipeline.md, "Fuel from the alliance
  views"), which only matches made with that counter have. Per match and slot `att`, `att_lo`, `att_hi`, all null where nothing was
  counted (older matches; an alliance that could not be seen), and `att_few` = 1 where far fewer attempts were seen than fuel
  scored. Each team's stats get the means `att`, `att_lo`, `att_hi` over `att_n` matches, null below `min_matches` (3).
  Matches with `att_few` are in no mean; the stats key `att_few` counts them (only when there are any). `season` / `events[...]` get
  `attempts {robots, n, few}` (robots counted, their attempts, robots with too few seen), only when something was counted. In these
  matches `hub` is the same count, not `hub_launches_detected`. Nothing on the site or in the season build reads `tables.shots_summary`
  for them; for older matches the season build still takes `pass` from it.
- Passes and dead time in matches with `tables.robot_launches`: never from the extras file below, which belongs to the tracks before.
  `pass_own` is that table's `passes`, null while passes are not counted; `pass_own_land` is null; `dead_s` is worked out from the
  match's own `frames.json` by `src/frc_vision_scout/dead_time.py` (the analysis' rule, kept in `data/analysis/dead_time_cache.json`).
  `extras_n` and `extras` count the file's matches only. The matches behind a mean are `pass_n` and `dead_n` in the stats, and
  `passes {matches, robots, n}` and `dead {matches, robots, s}` in `season` / `events[...]`, old and new matches together.
- Passes and dead time in older matches (added keys): `src/frc_vision_scout/dashboard_extras.py` writes `data/analysis/robot_match_extras_v1.csv`
  (one row per robot-match: `pass_own`, `pass_own_land`, `dead_s`) from the finished analyses in
  `data/work/zone_transfers_20261206/` and `data/work/dead_defence_20261206/`
  (`uv run python -m frc_vision_scout.dashboard_extras build`, `check`). The season build joins it on match id + slot
  (a slot whose alliance differs is not joined), so the site's own team, events and matches apply; each team's stats
  get `pass_own`, `pass_own_land`, `dead_s` (means over the matches that have them, else null) and `extras_n`, each
  `season` / `events[...]` group gets `extras {matches, robot_slots, passes_own, passes_own_land, dead_s}`, and the
  file a top-level `extras {file, rows, matches}`. No file: nulls and zero counts, no error. `FRC_DASH_EXTRAS`
  overrides the path (empty = off). On 22 Dec 2026 it covers 727 matches, all in Ontario. Matches published later are
  covered once the analyses are re-run for them and
  the file rebuilt (`build --force`).

## Files

```
dashboard/app.html, style.css        the app: page and styles (dark theme)
dashboard/index.html, landing.css    the landing page (the front door); js/landing.js (clip, search fields, counts),
                                      js/front-door.js (old "/#/..." links -> the app), img/landing/, landing_clip.py
                                      (makes the clip and clip.json), landing_bake.py (writes the data into index.html)
dashboard/sitemap.py                  writes sitemap.xml, the list of public pages (landing_bake.py runs it); robots.txt names it
dashboard/js/app.js                   routing (and old-link redirects), selection, keyboard, detail panel, Robots view
dashboard/js/route.js                 addresses: the list of pages, old links, following links without a reload
dashboard/js/events.js                Events page
dashboard/js/pinhead.js               the header that sticks: tabs and name of a team, an event, a match's Robots tab
dashboard/js/strength.js              how strong the robots of an event were: the list and the chart
dashboard/js/seasonnumbers.js         the season in numbers: pictures on the landing page, text on an event's Scouting tab
dashboard/js/eventnames.js            event names, districts and weeks (Events page), and the names both searches find
dashboard/js/home.js                  season.json / season_matches.json loading, team ranking table
dashboard/js/pages.js                 event page, match header
dashboard/js/search.js                the search box in the top bar
dashboard/js/missing.js               the page for an event, team, match or address that is not here
dashboard/js/datahome.js              where the data files are: data.frcscout.app on the site, /data/ elsewhere
dashboard/js/datapage.js              Data page: spreadsheets, an event's ZIP, one match's files, the script
dashboard/js/teamlist.js              Teams page: hill of dots, top teams, wall of icons
dashboard/js/seasonteams.js           Teams page of a season without tracking: official results, or who has registered
dashboard/season_teams.py             makes those seasons' team lists from saved answers (docs/seasons.md)
dashboard/js/teamicons.js             a team's icon or its drawn robot: Teams page, team page, both searches
dashboard/screenshots.mjs             takes the pictures of the main README; screenshots_pack.py makes the files
dashboard/event_zips.py               makes data/dashboard/downloads/: one ZIP per event, and the list of them
dashboard/sim_matches.py              makes the simulated matches' ZIPs, stills and list (img/landing/sim.json, sim_past.json)
dashboard/team_avatars.py             makes data/dashboard/icons/ (the team icons)
dashboard/js/eventcharts.js           the pictures on an event's page (scores, playoffs, scouting, ratings)
dashboard/js/teamsummary.js           the team page's opening sentences
dashboard/js/teampage.js              the team page: Scouting, Autos, Matches
dashboard/js/help.js                  the "?" beside a title, with its text in a popover
dashboard/js/teamfuel.js              the team's fuel estimates, their average over the last 10 matches, fuel EPA and fuel OPR across the season
dashboard/js/comparepage.js           the Compare page: up to three teams against three
dashboard/js/player.js                the clock: YouTube player / local file / virtual clock, automatic source choice
dashboard/js/scrollcue.js             the faded edge of rows that scroll sideways
dashboard/js/touch.js                 timeline pointer handling (mouse and touch), tap-to-show tooltips
dashboard/js/playback.js              Playback view: video controls (shared with Auto), overlay (drawVideoOverlay,
                                      shared with Auto), field map, timeline, live cards
dashboard/js/autoview.js              Auto view (one match; one team across matches, own-alliance frame)
dashboard/js/startrule.js             where a robot stands at the start, where the track begins late or the robot is hidden: the 3D replay's rule
                                      (replay3d/js/start.js, docs/START_RULE.md there) for the 2D maps, the Auto tab and the team pages' start
                                      figures. Always drawn and worded as an estimate; no measured number changes
dashboard/js/heat.js                  heat maps: one match, or a team's teleop over many
dashboard/js/fuelcount.js             the official fuel count beside ours: a match's Robots tab, and the Fuel view of the match
                                      lists (offered once season_matches.json has "off", the official [red, blue])
dashboard/js/stats.js                 Robots tab: six robots compared, one in detail, tables
dashboard/js/draw.js                  field drawing, markers, trails, labels
dashboard/js/data.js                  loading and decoding of the exported JSON; display units (m -> ft)
dashboard/js/tba.js                   TBA links, official result / per-period tables, team event panel and match list
dashboard/js/queue.js                 the events not processed yet (queue.json): stages, places in line, search
dashboard/js/queuepage.js             the Queue page (/queue)
dashboard/js/soonpage.js              the page of an event that is not processed yet
dashboard/js/training.js              Training data: robot photos (/training), review marks kept in the browser
dashboard/js/field3d.js               Playback's field switch (3D | 2D) and the 3D replay's mount, clock sync, fall back
replay3d/                             the 3D replay (git submodule frc-match-3d-replay), served as /js/replay3d/
src/frc_vision_scout/robot_sizes.py        which robots fit under the trench, over all matches -> data/analysis/team_types.json
src/frc_vision_scout/dashboard_replay3d.py season robot types -> data/dashboard/replay3d/team_types.json (3D view)
src/frc_vision_scout/dashboard_library.py  robot photo library -> data/dashboard/library/ (JSON + JPEG)
src/frc_vision_scout/tba.py                TBA API client (key, cache, refresh), reduction to data/dashboard/tba/<event>.json,
                                      match-input helper
dashboard/server.py                   local server
dashboard/get_data.py                 fetches one event's public data from frcscout.app, for people without an export of their own
src/frc_vision_scout/dashboard_export.py   exporter
src/frc_vision_scout/dashboard_season.py   season aggregate and per-match figures for the list pages
                                      (data/dashboard/season.json, data/dashboard/season_matches.json)
src/frc_vision_scout/epa.py                EPA ratings (explicit command) -> data/dashboard/epa/*.json
src/frc_vision_scout/statbotics.py         Statbotics' own EPA (fallback; explicit command) -> data/dashboard/statbotics/*.json
data/dashboard/                       exported data (re-generated by the exporter)
data/youtube/oembed.json              cached YouTube titles (oEmbed) used for the "Full Field" rule
```
