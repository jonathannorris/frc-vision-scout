# Status and limits

What to trust in the data and what not, which version of the software made each event, and what is known about single events.

- [Honest limits](#honest-limits)
- [Every event, and what made it](#every-event-and-what-made-it)
- [Time and versions](#time-and-versions)
- [Notes on single events](#notes-on-single-events)

## Honest limits

- **Identity** is the weakest part (shares in the table). The site shows no number while a name is unknown, and "confirmed"
  means by the software's own evidence. On stretches the owner judged at the provincials, the combined names were right on
  43 of 49, the reader alone on 25. On ten simulated matches the code of 27 Dec 2026 named robots rightly 92.9% of the time (newer figures below), but
  it was partly built on those matches. A new event starts weak, until its photo library has grown.
- **Measured on simulated matches, 28 Dec 2026** (code c91d1441, experiment 110; exact data known; checked by a Claude agent, not by a person). Real matches
  are probably less accurate: robots are detected 92.2% of the time in the same nine as really played
  (site data of 28 Dec; its software version was not checked), and 214 robots marked by hand on real video were off by 0.9 ft (median; 90th percentile 2.5 ft)
  with an older version. Simulated robots are named mostly by the
  bumper number (76% of the time by it alone, in real matches 5%), so this says little about recognizing a robot by its look.

  | | Position, median error | Within 1 ft | Detected | Right / no / wrong number shown | Fuel per robot, mean error | True fuel inside the range | Attempts found, right robot | Listed attempts that did not happen |
  |---|---|---|---|---|---|---|---|---|
  | 9 unseen matches | 0.48 ft | 91.3% | 97.3% | 98.0 / 2.0 / 0.00% | 3.9 of 92.8 | 52 of 54 | 93.7% | 5.4% |
  | All 21 | 0.48 ft | 91.1% | 96.7% | 98.0 / 2.0 / 0.00% | 4.5 of 113.2 | 123 of 126 | 90.7% | 5.1% |

  Attempts are from 8 of the 9 and 20 of the 21. The other 12 matches were partly used while building the software. The nine are no longer unseen.
  Distance driven is measured too short, by 6.5% on the nine and 6.9% on all 21. In two of the nine (Durham Q6, Technology Q14) the automatic camera fit failed and an
  agent read the tag places off the picture, without the exact data.
- **Seeing robots**: robots go unseen for part of every match (last column of the table), mostly behind people
  at the near rail, a hub or another robot. In checked real frames most undetected robots could not be seen at all.
- **Scoring attempts and passes**: the software does not see every one. On ten labelled matches the flight finder saw 31 of 49 pieces
  of fuel sent; 84 of 99 scoring attempts it reported were real. The scoring counter used since is closer: 3.9% below an AI count
  for eight high scorers. **Robot passes are not counted at present**, so the site shows none: on 41 clips of the
  hardest event the older way found 13 where an AI count has 312. A new pass counter finds about half of those, but in one whole
  match about a quarter of what it counted were no passes.
- **Where attempts are not or badly counted**: not at all at Cabarrus, UNC Asheville, Hemlock, Consumers Energy, DTE Energy Foundation, Aptiv, Kentwood, Apollo, the Mid-Atlantic District Championship and the Indiana State Championship, whose broadcasts have no alliance views, nor in 23
  matches at Durham, ten at Humber, one at Half Moon Bay and one in Northern California, nor for blue in Chesapeake's qualifications 16, 90, 99 and 105; there the fuel split is the older one. Where 15% or more of an alliance's fuel was
  scored while hardly any attempt was counted, the ranges are wider: 9 of 1,236 alliances at nine Ontario events.
- **Per-robot fuel** is an estimate with a range that was set on simulated matches. No real match has a true count per robot to check
  it against. Alliance totals come from the results screen after the match, which shows the official count, or from the score bar where the
  video has no such screen. 95.6% of the alliance totals are exactly the official count (26 Dec 2026), before the results screen was read 30%. 6.2% of the official
  count goes to no robot (26 Dec 2026): human players get 4.9%, 1.2% has no source, and 0.1% is not read. At Cabarrus it is 25%, mostly given to human players.
  In 1,004 matches, most of them in Houston, no camera shows the throws of one or both human players. Robots' autonomous fuel is probably too high
  there, often by 2 to 3 each; the match and team pages say so.
  One match, Qualification 1 of the provincials' Science division, has no fuel per robot: its scoreboard broke.
- **Time defended** (new) comes from the same rule as close defence, which was checked on 24 stretches of video; the time
  defended itself has had no check against video.
- **Curie**'s recording weaves every frame from two moments. The code undoes that, and since 24 Dec 2026 the site has Curie's matches made that
  way: 76% of named time is confirmed, before 71%. Galileo now has the lowest share in Houston, 74%.
- **Archimedes** was made again on 26 Dec 2026, all 138 matches, for two reasons. The old camera model was inches off along the walls,
  and the software left out a strip of the picture just below the score bar in which fuel flies in plain sight, so whole bursts of throws
  were not counted. The counted scoring attempts rose by 7% (139,000 to 149,000). Fuel per team is now
  nearer to the official ratings (off by 27.8 a match, before 29.3; correlation 0.90, before 0.89). For a single robot in a single
  match no gain could be measured. In 11 stretches of video where it could be judged, a Claude agent who did not know which count was which
  found the new one nearer in ten and could not decide the last. The alliance totals did not change. A robot's fuel in one match moved by 8
  (median), in 197 of 828 cases by more than 20; a team's average over the event moved by 6, for 6 of 75 teams by more than 20.
  In qualification 38 the camera was turned for the first 80 seconds, and that part comes from a straightened copy of the video.
  The other divisions follow one by one, so until then the Houston divisions are not all made the same way.
- **Fuel scored from behind the own hub** is often missed in Houston, because the main camera does not see the robot there. At Archimedes that
  is about one autonomous period in ten and 1.5% of all fuel; the missed fuel goes partly to the robot's partners.
- **Heading**: the 3D replay turns robots by their measured angle where it is known; which side is the front
  is sure for 15% of the time in Houston and 8 to 11% elsewhere ([docs/headings.md](headings.md)).
- **Coverage**: some official matches are missing. In Ontario the largest groups are McMaster's (18, of which 15 playoffs)
  and Durham's (10, mostly without a readable score bar); Houston's are held mostly for camera fits that could not be trusted.
- **Game-specific parts**: the detector, the field model and camera fit, the score-bar reader, and the flight
  and fuel logic are all built for REBUILT. These are the parts that would need redoing for another season's game.

Labels, eye checks, photo approvals and judge verdicts made by Claude agents are reported as such in these docs; they
are not person-checked. The owner's own marks are: 60 blind detector cases, 38 labelled robots, and naming differences on
review videos.

## Every event, and what made it

This table is the one place that says which version made which event. The part between the markers is written by
`python3 hosting/site_counts.py --write`; what each column means is below it.

<!-- site-counts:events (generated, do not edit by hand) -->
As of 30 Dec 2026 the site has 13,173 matches, 3,280 teams and 161 official in-season events:

| Event | Matches on the site | Detector | Bumper scoring | Named by reader and matcher together | Matches with positions from alliance views | Fuel split by counted attempts | Names confirmed / probable / unknown | Robots not seen |
|---|---|---|---|---|---|---|---|---|
| Pinnacles (California) | 70 of 71 | Houston weights | two-way | 70 | 69 | 70 | 77 / 10 / 13% | 9.8% |
| Half Moon Bay (California) | 66 of 67 | Houston weights | two-way | 66 | 65 | 65 | 78 / 8 / 14% | 11.6% |
| Central Valley (California) | 66 of 67 | Houston weights | two-way | 66 | 49 | 66 | 84 / 6 / 9% | 7.4% |
| San Francisco (California) | 90 of 91 | Houston weights | two-way | 90 | 82 | 90 | 67 / 15 / 18% | 12.6% |
| Utah (Utah) | 84 of 86 | Houston weights | two-way | 84 | 82 | 84 | 92 / 4 / 4% | 3.3% |
| Sacramento (California) | 91 of 91 | Houston weights | two-way | 91 | 89 | 91 | 80 / 9 / 11% | 8.5% |
| Southern California State Championship (California) | 126 of 135 | Houston weights | two-way | 126 | 126 | 126 | 72 / 12 / 16% | 12.0% |
| Northern California State Championship (California) | 132 of 136 | Houston weights | two-way | 132 | 131 | 131 | 80 / 11 / 9% | 6.4% |
| Indiana State Championship (Indiana) | 90 of 92 | Version 4 | two-way | 90 | none | none | 75 / 15 / 10% | 7.7% |
| Chesapeake District Championship (Chesapeake) | 121 of 123 | Version 4 | two-way | 121 | 121 | 121 | 86 / 5 / 9% | 7.0% |
| Israel District Championship (Israel) | 58 of 75 | Houston weights | two-way | 58 | 1 | 58 | 77 / 16 / 7% | 4.4% |
| Tallahassee (Florida) | 81 of 83 | Houston weights | two-way | 81 | 78 | 81 | 90 / 4 / 7% | 5.6% |
| Mid-Atlantic District Championship (Mid-Atlantic) | 147 of 147 | Version 4 | two-way | 147 | none | none | 84 / 11 / 5% | 3.8% |
| South Florida (Florida) | 94 of 94 | Houston weights | two-way | 94 | 94 | 94 | 95 / 1 / 4% | 3.3% |
| Rocket City (Alabama) | 94 of 95 | Houston weights | two-way | 94 | 45 | 94 | 94 / 2 / 5% | 3.8% |
| Green Country (Oklahoma) | 83 of 92 | Houston weights | two-way | 83 | 83 | 83 | 73 / 8 / 19% | 15.9% |
| New York Tech Valley (New York) | 93 of 95 | Houston weights | two-way | 93 | 93 | 93 | 82 / 7 / 11% | 8.0% |
| Greater Pittsburgh (Pennsylvania) | 79 of 82 | Houston weights | two-way | 79 | 79 | 79 | 78 / 7 / 14% | 11.1% |
| Haliç (Türkiye) | 66 of 66 | Version 4 | two-way | 66 | none | none | 92 / 2 / 6% | 4.4% |
| Avrasya (Türkiye) | 75 of 75 | Version 4 | two-way | 75 | none | none | 92 / 2 / 6% | 4.8% |
| UNH (New England) | 77 of 90 | Version 4 | two-way | 77 | 75 | none | 85 / 5 / 10% | 7.9% |
| Hartford (New England) | 88 of 89 | Version 4 | two-way | 88 | 86 | none | 79 / 7 / 14% | 10.2% |
| Minnesota 10,000 Lakes (Minnesota) | 91 of 92 | Houston weights | two-way | 91 | 91 | 91 | 75 / 8 / 17% | 13.0% |
| St. Louis (Missouri) | 83 of 84 | Version 4 | two-way | 83 | 82 | none | 83 / 6 / 11% | 8.1% |
| Ankara (Türkiye) | 71 of 77 | Version 4 | two-way | 71 | none | none | 91 / 2 / 7% | 5.2% |
| Apollo (Texas) | 99 of 105 | Version 4 | two-way | 99 | none | none | 78 / 10 / 12% | 9.3% |
| Aptiv (Michigan) | 93 of 95 | Version 4 | two-way | 93 | none | none | 84 / 6 / 10% | 7.2% |
| DTE Energy Foundation (Michigan) | 94 of 95 | Version 4 | two-way | 94 | none | none | 92 / 3 / 5% | 4.0% |
| Consumers Energy (Michigan) | 93 of 95 | Version 4 | two-way | 93 | none | none | 92 / 4 / 5% | 3.7% |
| Kentwood (Michigan) | 93 of 94 | Version 4 | two-way | 93 | none | none | 92 / 3 / 6% | 4.6% |
| Hemlock (Michigan) | 96 of 97 | Version 4 | two-way | 96 | none | none | 91 / 5 / 5% | 3.7% |
| Ferris State (Michigan) | 93 of 97 | Version 4 | two-way | 93 | none | none | 90 / 3 / 6% | 4.7% |
| Midwest (Illinois) | 68 of 74 | Houston weights | two-way | 68 | 68 | 68 | 79 / 5 / 15% | 12.8% |
| Orlando (Florida) | 91 of 93 | Houston weights | two-way | 91 | 90 | 91 | 93 / 2 / 6% | 4.5% |
| Oklahoma (Oklahoma) | 82 of 92 | Houston weights | two-way | 82 | 82 | 82 | 77 / 8 / 14% | 10.6% |
| Mt Pleasant (Michigan) | 94 of 95 | Version 4 | two-way | 94 | none | none | 92 / 3 / 5% | 3.3% |
| Wayne State (Michigan) | 93 of 95 | Version 4 | two-way | 93 | none | none | 86 / 5 / 9% | 6.1% |
| Saline (Michigan) | 84 of 93 | Version 4 | two-way | 84 | none | none | 91 / 3 / 6% | 4.5% |
| Kearsley (Michigan) | 87 of 97 | Version 4 | two-way | 87 | none | none | 91 / 3 / 6% | 4.6% |
| Columbus (Indiana) | 86 of 89 | Version 4 | two-way | 86 | none | none | 84 / 7 / 9% | 6.5% |
| Lakeland (Wisconsin) | 80 of 81 | Version 4 | two-way | 80 | none | none | 78 / 7 / 16% | 13.7% |
| Silicon Valley (California) | 83 of 89 | Houston weights | two-way | 83 | 83 | 83 | 76 / 7 / 17% | 14.1% |
| Pikes Peak (Colorado) | 80 of 82 | Houston weights | two-way | 80 | 80 | 80 | 82 / 6 / 12% | 9.4% |
| Greater Boston (New England) | 90 of 90 | Houston weights | two-way | 90 | 90 | 90 | 92 / 2 / 6% | 4.8% |
| Finger Lakes (New York) | 92 of 99 | Houston weights | two-way | 92 | 91 | 92 | 74 / 10 / 16% | 12.1% |
| Smoky Mountains (Tennessee) | 92 of 93 | Houston weights | two-way | 92 | 92 | 92 | 92 / 3 / 5% | 3.9% |
| Long Island (New York) | 85 of 87 | Houston weights | two-way | 85 | 57 | 57 | 67 / 9 / 24% | 18.4% |
| Iowa (Iowa) | 77 of 87 | Houston weights | two-way | 76 | 66 | 77 | 75 / 9 / 17% | 13.3% |
| Western NE (New England) | 83 of 91 | Houston weights | two-way | 83 | none | none | 73 / 8 / 19% | 15.6% |
| Midland (Michigan) | 79 of 93 | Version 4 | two-way | 79 | none | none | 91 / 3 / 5% | 3.9% |
| Monterrey (Mexico) | 50 of 87 | Version 4 | two-way | 50 | none | none | 86 / 5 / 9% | 6.0% |
| URI (New England) | 69 of 79 | Houston weights | two-way | 69 | 66 | 68 | 88 / 4 / 8% | 6.5% |
| SunDome (Pacific Northwest) | 42 of 69 | Version 4 | two-way | 42 | none | none | 85 / 3 / 12% | 10.3% |
| Minnesota Bluff Country (Minnesota) | 91 of 91 | Houston weights | two-way | 91 | 91 | 91 | 87 / 3 / 10% | 8.8% |
| Lake City (Michigan) | 83 of 84 | Version 4 | two-way | 83 | none | none | 86 / 3 / 11% | 9.0% |
| Lafayette (Indiana) | 70 of 85 | Version 4 | two-way | 70 | none | none | 84 / 8 / 8% | 6.1% |
| Chelsea (Michigan) | 90 of 93 | Version 4 | two-way | 90 | none | none | 88 / 4 / 8% | 6.9% |
| Central Illinois (Illinois) | 76 of 78 | Houston weights | two-way | 76 | 76 | 76 | 80 / 8 / 12% | 9.0% |
| Bethesda (Chesapeake) | 80 of 81 | Version 4 | two-way | 80 | none | none | 82 / 5 / 13% | 10.3% |
| Sammamish (Pacific Northwest) | 67 of 74 | Version 4 | two-way | 67 | none | none | 83 / 5 / 11% | 9.6% |
| Mount Olive (Mid-Atlantic) | 80 of 81 | Version 4 | two-way | 80 | none | none | 71 / 7 / 21% | 17.5% |
| Berrien Springs (Michigan) | 86 of 87 | Version 4 | two-way | 86 | none | none | 90 / 2 / 7% | 6.2% |
| Belleville (Michigan) | 92 of 94 | Version 4 | two-way | 92 | none | none | 85 / 6 / 9% | 5.9% |
| Granite State (New England) | 80 of 83 | Version 4 | two-way | 80 | none | none | 89 / 3 / 8% | 7.1% |
| Glen Allen (Chesapeake) | 74 of 75 | Version 4 | two-way | 74 | none | none | 73 / 9 / 18% | 14.7% |
| Alexandria (Chesapeake) | 89 of 96 | Version 4 | two-way | 89 | none | none | 82 / 5 / 12% | 10.5% |
| Hudson Valley (New York) | 75 of 95 | Houston weights | two-way | 75 | 72 | 75 | 72 / 10 / 18% | 13.2% |
| Northern Lights (Minnesota) | 92 of 93 | Houston weights | two-way | 92 | none | 92 | 57 / 16 / 27% | 21.1% |
| Appleton (Wisconsin) | 84 of 91 | Version 4 | two-way | 84 | none | none | 72 / 13 / 15% | 11.4% |
| Minnesota North Star (Minnesota) | 91 of 94 | Houston weights | two-way | 91 | 91 | 91 | 72 / 9 / 18% | 13.9% |
| Minnesota Granite City (Minnesota) | 88 of 92 | Houston weights | two-way | 88 | 88 | 88 | 76 / 7 / 17% | 13.2% |
| Bayou (Louisiana) | 79 of 86 | Houston weights | two-way | 79 | 77 | 79 | 78 / 6 / 16% | 12.2% |
| Escanaba (Michigan) | 93 of 95 | Version 4 | two-way | 93 | none | none | 82 / 8 / 11% | 8.3% |
| Hatboro-Horsham (Mid-Atlantic) | 77 of 81 | Version 4 | two-way | 77 | none | none | 88 / 2 / 9% | 7.8% |
| Canadian Pacific (British Columbia) | 81 of 89 | Houston weights | two-way | 81 | 80 | 81 | 76 / 7 / 17% | 12.8% |
| Wake County 1 (North Carolina) | 58 of 74 | Version 4 | two-way | 58 | none | none | 77 / 7 / 16% | 11.3% |
| Orange County (California) | 86 of 89 | Houston weights | two-way | 86 | 86 | 86 | 89 / 4 / 8% | 5.8% |
| San Diego (California) | 72 of 95 | Houston weights | two-way | 72 | 19 | 72 | 72 / 5 / 23% | 18.4% |
| Contra Costa (California) | 68 of 85 | Houston weights | two-way | 68 | 55 | 57 | 68 / 10 / 22% | 17.1% |
| Ventura County (California) | 82 of 87 | Houston weights | two-way | 82 | 80 | 82 | 77 / 6 / 17% | 13.2% |
| Denver (Colorado) | 96 of 98 | Houston weights | two-way | 96 | 95 | 96 | 75 / 10 / 16% | 11.7% |
| Aerospace Valley (California) | 78 of 84 | Version 4 | two-way | 78 | none | none | 71 / 8 / 20% | 15.3% |
| North Shore (New England) | 85 of 91 | Houston weights | two-way | 85 | 78 | 85 | 85 / 4 / 11% | 9.4% |
| Brazil (Brazil) | 37 of 87 | Version 4 | two-way | 37 | none | none | 69 / 9 / 22% | 17.5% |
| Oregon State Fair (Pacific Northwest) | 83 of 85 | Version 4 | two-way | 83 | none | none | 82 / 5 / 13% | 11.2% |
| Heartland (Kansas) | 82 of 84 | Houston weights | two-way | 82 | 82 | 82 | 75 / 11 / 14% | 10.3% |
| WPI (New England) | 92 of 93 | Houston weights | two-way | 92 | none | 92 | 87 / 5 / 8% | 5.7% |
| East Bay (California) | 87 of 93 | Houston weights | two-way | 87 | 87 | 87 | 66 / 13 / 20% | 14.4% |
| West Michigan (Michigan) | 93 of 95 | Version 4 | two-way | 93 | none | none | 93 / 2 / 6% | 5.1% |
| Centennial (Mid-Atlantic) | 79 of 81 | Version 4 | two-way | 79 | none | none | 84 / 6 / 11% | 7.9% |
| Elon University (North Carolina) | 56 of 73 | Version 4 | two-way | 56 | none | none | 86 / 4 / 10% | 8.0% |
| Mercury (Texas) | 91 of 105 | Version 4 | two-way | 91 | none | none | 83 / 6 / 11% | 8.8% |
| Minuteman (New England) | 68 of 73 | Houston weights | two-way | 68 | 51 | 51 | 84 / 5 / 11% | 9.8% |
| Seven Rivers (Wisconsin) | 46 of 83 | Version 4 | two-way | 46 | none | none | 74 / 8 / 19% | 15.9% |
| Idaho (Idaho) | 72 of 85 | Houston weights | two-way | 72 | 71 | 72 | 66 / 13 / 21% | 15.1% |
| Arizona North (Arizona) | 96 of 98 | Houston weights | two-way | 96 | 95 | 96 | 75 / 7 / 18% | 13.7% |
| Wilsonville (Pacific Northwest) | 76 of 79 | Version 4 | two-way | 76 | none | none | 81 / 3 / 15% | 14.0% |
| UNC Pembroke (North Carolina) | 59 of 81 | Version 4 | two-way | 59 | none | none | 80 / 6 / 13% | 9.1% |
| Blacksburg (Chesapeake) | 63 of 76 | Version 4 | two-way | 63 | none | none | 80 / 6 / 13% | 11.3% |
| Glendale (California) | 82 of 90 | Houston weights | two-way | 82 | 70 | 82 | 86 / 5 / 9% | 6.6% |
| Fenton (Michigan) | 98 of 99 | Version 4 | two-way | 98 | none | none | 90 / 4 / 6% | 4.2% |
| Mason (Michigan) | 92 of 95 | Version 4 | two-way | 92 | none | none | 90 / 4 / 6% | 4.5% |
| Woodhaven (Michigan) | 92 of 95 | Version 4 | two-way | 92 | none | none | 89 / 4 / 8% | 6.1% |
| Lakeview (Michigan) | 92 of 92 | Version 4 | two-way | 92 | none | none | 89 / 4 / 7% | 5.7% |
| Las Vegas (Nevada) | 88 of 90 | Houston weights | two-way | 88 | 88 | 88 | 73 / 9 / 19% | 14.3% |
| Buckeye (Ohio) | 89 of 92 | Houston weights | two-way | 89 | none | 89 | 68 / 10 / 22% | 18.0% |
| Battle Creek (Michigan) | 88 of 93 | Version 4 | two-way | 88 | none | none | 89 / 4 / 7% | 5.3% |
| Jackson at Columbia (Michigan) | 86 of 89 | Version 4 | two-way | 86 | none | none | 85 / 6 / 9% | 6.7% |
| Muskegon (Michigan) | 83 of 85 | Version 4 | two-way | 83 | none | none | 84 / 5 / 10% | 8.2% |
| Milford (Michigan) | 82 of 96 | Version 4 | two-way | 82 | none | none | 89 / 3 / 8% | 6.4% |
| Livonia (Michigan) | 97 of 97 | Version 4 | two-way | 97 | none | none | 83 / 6 / 10% | 6.7% |
| Auburn (Pacific Northwest) | 79 of 87 | Version 4 | two-way | 79 | none | none | 86 / 3 / 10% | 9.2% |
| Glacier Peak (Pacific Northwest) | 73 of 76 | Version 4 | two-way | 73 | none | none | 80 / 7 / 13% | 11.4% |
| Seneca (Mid-Atlantic) | 79 of 79 | Version 4 | two-way | 79 | none | none | 86 / 4 / 10% | 8.0% |
| Bensalem (Mid-Atlantic) | 54 of 84 | Version 4 | two-way | 54 | none | none | 83 / 6 / 11% | 8.5% |
| Farmersville (Texas) | 74 of 77 | Version 4 | two-way | 74 | none | none | 91 / 2 / 7% | 5.6% |
| Waco (Texas) | 56 of 65 | Version 4 | two-way | 56 | none | none | 52 / 22 / 27% | 19.1% |
| Space City 1 (Texas) | 53 of 79 | Version 4 | two-way | 53 | none | none | 56 / 19 / 25% | 20.3% |
| Manor (Texas) | 48 of 69 | Version 4 | two-way | 48 | none | none | 66 / 12 / 22% | 18.3% |
| Wake County 2 (North Carolina) | 62 of 73 | Version 4 | two-way | 62 | none | none | 78 / 6 / 17% | 12.0% |
| Severn MD (Chesapeake) | 50 of 85 | Version 4 | two-way | 50 | none | none | 79 / 7 / 14% | 10.9% |
| Pasadena MD (Chesapeake) | 44 of 83 | Version 4 | two-way | 44 | none | none | 72 / 11 / 18% | 13.0% |
| Chesapeake VA (Chesapeake) | 43 of 75 | Version 4 | two-way | 43 | none | none | 68 / 14 / 18% | 12.8% |
| Richland (South Carolina) | 46 of 68 | Version 4 | two-way | 46 | none | none | 72 / 12 / 16% | 10.8% |
| Pine Tree (New England) | 27 of 55 | Houston weights | two-way | 27 | none | 27 | 70 / 9 / 21% | 16.5% |
| Greater Kansas City (Missouri) | 89 of 91 | Houston weights | two-way | 89 | 89 | 89 | 77 / 9 / 14% | 10.1% |
| Robbinsville (Mid-Atlantic) | 72 of 73 | Version 4 | two-way | 72 | none | none | 69 / 12 / 20% | 14.6% |
| New York City (New York) | 83 of 83 | Houston weights | two-way | 83 | 83 | 83 | 66 / 13 / 22% | 15.3% |
| Miami Valley (Ohio) | 91 of 91 | Houston weights | two-way | 91 | 91 | 91 | 70 / 13 / 18% | 13.3% |
| Houston district event (Texas) | 70 of 75 | Version 4 | two-way | 70 | none | 70 | 64 / 14 / 22% | 17.3% |
| Başkent (Türkiye) | 72 of 76 | Houston weights | two-way | 72 | none | 72 | 87 / 3 / 10% | 8.1% |
| NE District Waterbury Event (New England) | 79 of 79 | Version 4 | two-way | 79 | none | none | 69 / 9 / 22% | 15.7% |
| FIRST North Carolina State Championship (North Carolina) | 91 of 115 | Version 4 | two-way | 91 | none | none | 85 / 6 / 9% | 6.3% |
| FIM District LSSU Event (Michigan) | 84 of 97 | Version 4 | two-way | 84 | none | none | 89 / 4 / 8% | 6.5% |
| FIM District Traverse City Event (Michigan) | 84 of 91 | Version 4 | two-way | 84 | none | none | 83 / 6 / 11% | 8.4% |
| CA District Los Angeles Event (California) | 73 of 92 | Version 4 | two-way | 73 | none | none | 82 / 6 / 12% | 7.7% |
| WIN District Mukwonago Event (Wisconsin) | 88 of 88 | Version 4 | two-way | 88 | none | none | 71 / 10 / 19% | 16.1% |
| FIRST Wisconsin State Championship (Wisconsin) | 68 of 87 | Version 4 | two-way | 68 | none | none | 52 / 16 / 32% | 24.9% |
| FMA District Montgomery Event (Mid-Atlantic) | 82 of 83 | Version 4 | two-way | 82 | none | none | 59 / 19 / 22% | 15.0% |
| UNC Asheville (North Carolina) | 75 of 75 | Version 4 | two-way | 75 | none | none | 83 / 7 / 10% | 7.9% |
| Cabarrus (North Carolina) | 71 of 71 | Version 4 | two-way | 71 | none | none | 80 / 11 / 10% | 6.3% |
| Niagara | 69 of 69 | Version 4 | two-way | 69 | 69 | 69 | 87 / 5 / 8% | 4.6% |
| Ontario provincials | 222 of 231 | Version 4 | two-way | 222 | 212 | 222 | 80 / 10 / 10% | 5.3% |
| North Bay | 61 of 65 | Version 4 | two-way | 61 | 60 | 61 | 70 / 12 / 18% | 13.7% |
| Waterloo | 78 of 78 | Version 4 | two-way | 78 | 78 | 78 | 92 / 3 / 5% | 2.9% |
| Durham | 61 of 71 | Version 4 | two-way | 61 | 37 | 38 | 86 / 7 / 7% | 4.9% |
| Georgian | 77 of 79 | Version 4 | two-way | 77 | 77 | 77 | 89 / 4 / 7% | 4.5% |
| Humber | 73 of 74 | Version 4 | two-way | 73 | 63 | 63 | 89 / 4 / 7% | 4.8% |
| McMaster | 57 of 75 | Version 4 | two-way | 57 | 56 | 57 | 94 / 2 / 4% | 2.6% |
| Windsor | 81 of 85 | Version 4 | two-way | 81 | 80 | 81 | 87 / 6 / 7% | 4.0% |
| Houston championship | 1,078 of 1,135 | Houston weights | two-way | 1074 | 1066 | 1078 | 78 / 9 / 13% | 10.2% |

- **Newest versions:** made with detector version 4: Indiana State Championship, Chesapeake District Championship, Mid-Atlantic District Championship, Haliç, Avrasya, UNH, Hartford, St. Louis, Ankara, Apollo, Aptiv, DTE Energy Foundation, Consumers Energy, Kentwood, Hemlock, Ferris State, Mt Pleasant, Wayne State, Saline, Kearsley, Columbus, Lakeland, Midland, Monterrey, SunDome, Lake City, Lafayette, Chelsea, Bethesda, Sammamish, Mount Olive, Berrien Springs, Belleville, Granite State, Glen Allen, Alexandria, Appleton, Escanaba, Hatboro-Horsham, Wake County 1, Aerospace Valley, Brazil, Oregon State Fair, West Michigan, Centennial, Elon University, Mercury, Seven Rivers, Wilsonville, UNC Pembroke, Blacksburg, Fenton, Mason, Woodhaven, Lakeview, Battle Creek, Jackson at Columbia, Muskegon, Milford, Livonia, Auburn, Glacier Peak, Seneca, Bensalem, Farmersville, Waco, Space City 1, Manor, Wake County 2, Severn MD, Pasadena MD, Chesapeake VA, Richland, Robbinsville, Houston district event, NE District Waterbury Event, FIRST North Carolina State Championship, FIM District LSSU Event, FIM District Traverse City Event, CA District Los Angeles Event, WIN District Mukwonago Event, FIRST Wisconsin State Championship, FMA District Montgomery Event, UNC Asheville, Cabarrus, Niagara, Ontario provincials, North Bay, Waterloo, Durham, Georgian, Humber, McMaster and Windsor; the weights for Houston's screen layout: Pinnacles, Half Moon Bay, Central Valley, San Francisco, Utah, Sacramento, Southern California State Championship, Northern California State Championship, Israel District Championship, Tallahassee, South Florida, Rocket City, Green Country, New York Tech Valley, Greater Pittsburgh, Minnesota 10,000 Lakes, Midwest, Orlando, Oklahoma, Silicon Valley, Pikes Peak, Greater Boston, Finger Lakes, Smoky Mountains, Long Island, Iowa, Western NE, URI, Minnesota Bluff Country, Central Illinois, Hudson Valley, Northern Lights, Minnesota North Star, Minnesota Granite City, Bayou, Canadian Pacific, Orange County, San Diego, Contra Costa, Ventura County, Denver, North Shore, Heartland, WPI, East Bay, Minuteman, Idaho, Arizona North, Glendale, Las Vegas, Buckeye, Pine Tree, Greater Kansas City, New York City, Miami Valley, Başkent and Houston championship. Read with the two-way bumper scoring: every event.
  Fuel split by counted scoring attempts: Pinnacles, Half Moon Bay, Central Valley, San Francisco, Utah, Sacramento, Southern California State Championship, Northern California State Championship, Chesapeake District Championship, Israel District Championship, Tallahassee, South Florida, Rocket City, Green Country, New York Tech Valley, Greater Pittsburgh, Minnesota 10,000 Lakes, Midwest, Orlando, Oklahoma, Silicon Valley, Pikes Peak, Greater Boston, Finger Lakes, Smoky Mountains, Long Island, Iowa, URI, Minnesota Bluff Country, Central Illinois, Hudson Valley, Northern Lights, Minnesota North Star, Minnesota Granite City, Bayou, Canadian Pacific, Orange County, San Diego, Contra Costa, Ventura County, Denver, North Shore, Heartland, WPI, East Bay, Minuteman, Idaho, Arizona North, Glendale, Las Vegas, Buckeye, Pine Tree, Greater Kansas City, New York City, Miami Valley, Houston district event, Başkent, Niagara, Ontario provincials, North Bay, Waterloo, Durham, Georgian, Humber, McMaster, Windsor and Houston championship.
- **Names:** over the 13,173 matches with grades 81 / 7 / 12% of named time is confirmed, probable and unknown.
  2500 matches are flagged for a check of the names.
- **Robots that did not play:** 637 in 599 matches have no track or stats (found by the software 2, by Claude
  agents on the video 634, by the owner 1). 771 more in 702 matches "may not have played" and are left out of averages.
- **Not on the site:** 1144 of 14,317 official matches (130 in Chesapeake, 110 in California, 109 in Michigan, 90 in North Carolina, 84 in Texas, 75 in New England, 64 in Wisconsin, 57 in Houston, 50 in Pacific Northwest, 50 in Brazil, 48 in Ontario, 39 in Mid-Atlantic, 37 in Mexico, 31 in New York, 22 in South Carolina, 20 in Indiana, 19 in Oklahoma, 17 in Israel, 13 in Idaho, 10 in Türkiye, 10 in Iowa, 9 in Minnesota, 8 in Illinois, 8 in British Columbia, 7 in Louisiana, 4 in Florida, 4 in Colorado, 3 in Pennsylvania, 3 in Missouri, 3 in Ohio, 2 in Utah, 2 in Kansas, 2 in Arizona, 2 in Nevada, 1 in Alabama, 1 in Tennessee).
<!-- /site-counts:events -->

- **Two rules for the name-check flag:** every event in this table except Hartford, Minnesota 10,000 Lakes, St. Louis, Ferris State, Midwest, Orlando, Oklahoma, Mt Pleasant, Wayne State, Saline, Kearsley, Columbus, Lakeland, Silicon Valley, Pikes Peak, Greater Boston, Finger Lakes, Smoky Mountains, Long Island, Iowa, Western NE, Midland, Monterrey, URI, SunDome, Minnesota Bluff Country, Lake City, Lafayette, Chelsea, Central Illinois, Bethesda, Sammamish, Mount Olive, Berrien Springs, Belleville, Granite State, Glen Allen, Alexandria, Hudson Valley, Northern Lights, Appleton, Minnesota North Star, Minnesota Granite City, Bayou, Escanaba, Hatboro-Horsham, Canadian Pacific, Wake County 1, Orange County, San Diego, Contra Costa, Ventura County, Denver, Aerospace Valley, North Shore, Brazil, Oregon State Fair, Heartland, WPI, East Bay, West Michigan, Centennial, Elon University, Mercury, Minuteman, Seven Rivers, Idaho, Arizona North, Wilsonville, UNC Pembroke, Blacksburg, Glendale, Fenton, Mason, Woodhaven, Lakeview, Las Vegas, Buckeye, Battle Creek, Jackson at Columbia, Muskegon, Milford, Livonia, Auburn, Glacier Peak, Seneca, Bensalem, Farmersville, Waco, Space City 1, Manor, Wake County 2, Severn MD, Pasadena MD, Chesapeake VA, Richland, Pine Tree, Greater Kansas City, Robbinsville, New York City, Miami Valley, the Houston district event, Başkent, NE District Waterbury Event, FIRST North Carolina State Championship, FIM District LSSU Event, FIM District Traverse City Event, CA District Los Angeles Event, WIN District Mukwonago Event, FIRST Wisconsin State Championship and FMA District Montgomery Event was flagged by the old rule (two clear reads of another
  team anywhere in the match). Hartford was the first with the new one, used by every export from 28 December 2026 on (reads of one other
  team at least 0.6 s apart, with no own read in between), which flags about a quarter as many robots. A published match keeps its flag until it
  is exported again for another reason, so do not compare the number of flagged matches between events made with different rules.
- **Start limit:** a robot can start with 8 fuel. Two versions of the limit exist. On the site: a robot that never moves in autonomous gets at most 8 for that
  period. This holds for Iowa and every event added after it, and Long Island, Silicon Valley, Pikes Peak, Lakeland, Columbus, Kearsley, Greater Boston, Finger
  Lakes and Smoky Mountains were corrected afterwards. The other events that were live before Iowa got it on 29 Dec 2026. In the software since the evening of 28 Dec 2026: no robot gets more than 8 until it could first have picked up more, over the whole
  match.
- **Human player's limit** (in the software since the evening of 28 Dec 2026): scoring attempts that start well inside the field no longer count for the human
  player, and one seen throw explains at most two fuel. On 1,749 matches the human players' fuel falls from 8.67% to 8.31%, nearly all of it to nobody.
- **Older matches: the start limit was added afterwards.** The 76 events on the site on 28 Dec 2026 were made before these two changes. On 29 Dec 2026 the
  matches of all older versions were calculated again with the start limit: in 371 matches of 65 events, nine of them added on 29 Dec, a robot no longer shows
  more fuel than it can have had, and its partners, the human player or nobody get the difference. The largest change is 11371 at Haliç in qualification 25,
  from 68 fuel to 8. In 721 matches 761 starting places on the other alliance's half were emptied. The alliance totals are unchanged. 27 matches could not be
  corrected this way and wait until they are processed again, and so does the human player's limit for the 76 events. On simulated matches with exact counts the
  two changes make no real difference to the average error; they remove results that cannot be right.
- **Reading the table:** matches that are not counted under "named by reader and matcher together" were named by the bumper
  reader alone, because a team had no photo yet. "Not seen" is the share of robot time in gaps longer than a second. Houston's
  screen layout has detector weights of its own. DTE Energy Foundation, Aptiv, Apollo, South Florida, Rocket City and Kentwood were read with the
  small number reader, Green Country, New York Tech Valley, Greater Pittsburgh, Chesapeake's championship, Haliç, Avrasya, UNH, Hartford, Minnesota 10,000 Lakes, St. Louis, Ferris State, Midwest, Orlando, Oklahoma, Mt Pleasant, Wayne State, Saline, Kearsley, Columbus, Lakeland, Silicon Valley, Pikes Peak, Greater Boston, Finger Lakes, Smoky Mountains, Long Island, Iowa, Western NE, Midland, Monterrey, URI, SunDome, Minnesota Bluff Country, Lake City, Lafayette, Chelsea, Central Illinois, Bethesda, Sammamish, Mount Olive, Berrien Springs, Belleville, Granite State, Glen Allen, Alexandria, Hudson Valley, Northern Lights, Appleton, Minnesota North Star, Minnesota Granite City, Bayou, Escanaba, Hatboro-Horsham, Canadian Pacific, Wake County 1, Orange County, San Diego, Contra Costa, Ventura County, Denver, Aerospace Valley, North Shore, Brazil, Oregon State Fair, Heartland, WPI, East Bay, West Michigan, Centennial, Elon University, Mercury, Minuteman, Seven Rivers, Idaho, Arizona North, Wilsonville, UNC Pembroke, Blacksburg, Glendale, Fenton, Mason, Woodhaven, Lakeview, Las Vegas, Buckeye, Battle Creek, Jackson at Columbia, Muskegon, Milford, Livonia, Auburn, Glacier Peak, Seneca, Bensalem, Farmersville, Waco, Space City 1, Manor, Wake County 2, Severn MD, Pasadena MD, Chesapeake VA, Richland, Pine Tree, Greater Kansas City, Robbinsville, New York City, Miami Valley, the Houston district event, Başkent, Ankara, NE District Waterbury Event, FIRST North Carolina State Championship, FIM District LSSU Event, FIM District Traverse City Event, CA District Los Angeles Event, WIN District Mukwonago Event, FIRST Wisconsin State Championship and FMA District Montgomery Event with its successor of 27 Dec 2026, all other events with the large one.

## Time and versions

- Every robot has a team number, given by software; no person has confirmed them.
- **One version for the whole site** (the re-match, live since 23 Dec 2026): all 2,037 matches that were on the site, of 23 events, were
  computed afresh with the same methods, and 24 more from Durham were added the same evening. Only what was entered by hand and the checked camera fits were kept. It ran in one day on the home PC and
  on rented machines, for about 22 US dollars ([docs/vast-rematch.md](vast-rematch.md)).
- **Time:** the target is one match length, about 160 s a match, and whole events are well under it. On 27 Dec 2026 the home PC (RX 9070 XT) took
  43 minutes for the 85 matches of the NE District UVM Event, 31 s a match. A Mac mini M4 with 16 GB took 5.7 minutes a match on six of them, one at a
  time ([docs/architecture.md](architecture.md#processing-time)). That event's broadcast has only the field camera. Most
  events (37 of the 50 on the site) also show two alliance cameras; those are used too: the 78 matches of the
  ONT District University of Waterloo Event took 70 minutes, 54 s a match. On the same five Waterloo matches, one after the other, the pipeline takes 54 s a match; on the morning
  of 23 Dec 2026, before our own number reader and the faster code, it took 178 s, so it is 3.3 times faster.
  Our own robot detector and photo matcher were in use before too, so this is not a comparison with and without our models.

What the re-match changed, in numbers, and what each part measured in its own test:
[docs/architecture.md](architecture.md#what-the-re-match-brought).

## Notes on single events

- **San Francisco has the weakest names of all events so far**: 67% of named time is confirmed, 15% probable and 18% unknown. Its
  broadcast cuts off the near corners of the field, and people and monitors stand in front of the near side. For the same reason its
  robots are often out of sight: 12.6% of the time in gaps longer than a second, about 19% with the short gaps counted too.
  In qualification 36 11243 was mostly out of the main camera's sight, as two Claude agents judged, so its numbers are left out.
- **Utah:** the best names of the rows above with Houston's weights, 92% confirmed. Its human players get 4.2% of the fuel and 1.4% has no
  source, since the split was made again on the evening of 24 Dec 2026 (before 1.6% and 4.1%). The camera shows only part of red's throws,
  so red robots' autonomous fuel may be a little too high.
- **South Florida** (Florida): all 94 matches, with the best names so far: 95% confirmed. Fuel per robot fits the official ratings well
  (correlation 0.96 over the qualification matches). 186 of 188 alliance totals are exactly the official ones; the other two (qualification 71)
  are 2 and 3 fuel too low. More attempts are counted here for each fuel than at any other event so far, 1.6; a Claude agent looked at
  pictures of three of the matches with the most attempts, found real misses and no fuel counted twice, and checked no other match. In qualification 19 the blue human player
  gets 84 of 271 fuel, and pictures from four moments show it thrown in over the wall. That a team was absent (10 in 10 matches) was judged by two Claude agents each; no
  person confirmed it. 9779 stood half hidden under a trench in qualification 66, so its numbers are left out.
  Two tags on the red wall sit 5 to 6 inches from where the camera fit puts them; the feet of the towers, looked at in three matches, fit within about 3 inches.
- **Tallahassee** (Florida): 81 of 83 matches, with every alliance total exactly the official one and no match with less than 60% of its
  names confirmed. Fuel per robot fits the official ratings well (correlation 0.95). 3.3% of the fuel has no source, because robots score
  from behind their own hub, where the camera cannot see them. In 80 matches the camera shows only part of a human player's throws. In
  seven alliances too few scoring attempts were seen, and in qualification 61 the split of only 78 fuel is weak (grade D for all robots).
  Where 2992 and 6647 play together (qualification 41, playoffs 1, 7 and 11, both finals), 2992 probably gets too little fuel and 6647 too
  much: 2992 scores from behind in a high arc, and the software mostly sees the robot in front. 2992 averages 99 fuel in those six matches
  and 199 with other partners. Found with the official ratings and a Claude agent's look at one of the matches.
- **Southern California State Championship:** 126 of 135 matches. Four matches are left out because 39 to 47 seconds are missing from the event's own recording
  (qualifications 66, 91 and 103, playoff 5). Playoff 2 has no video, playoff 3's picture is frozen, and playoffs 7, 9 and 10 show the field in another view.
  Fuel per robot fits the official ratings well (correlation 0.96). 246 of 252 alliance totals are exactly the official ones; the other six are 34 too low to 1 too high,
  because qualification 105 and playoff 12 show no results screen and qualification 115 keeps the score bar's count. Human players get 6.1% of the fuel, 0.3% has no source.
  Robots are out of sight for a fifth of the time with the short gaps counted, because the near corners lie outside the picture and referees stand in front of the near
  edge. It does not hit all teams alike: 9084 is not seen 31% of the time, 5199, 9452, 4415 and 3647 26 to 27%, but 4201 and 3749 only 10 to 11%, so the fuel of the first
  group rests on less. 72% of the names are confirmed, the least in qualification 40 (49%). Claude agents read 50 numbers by eye, 44 of them in the side cameras, two agents each;
  no person confirmed them. Two short wrong names remain: in qualification 6 7415 is shown as 696 for three seconds, in 44 9452 briefly as 4322. That 1160
  (qualification 43), 2658 (46) and 1138 (40) were absent was judged by Claude agents; the first of three answers on 2658 differed. 3309 stood hidden behind the hub all through
  qualification 25, so its numbers are left out.
- **Northern California State Championship:** 132 of 136 matches. Qualification 26 has no video, and in 63, 71 and 81 the camera view does not fit.
  Fuel per robot fits the official ratings well (correlation 0.95 over the qualification matches). 262 of 264 alliance totals are exactly the official ones; both alliances of
  qualification 58 are 6 and 14 too low, because its video shows no results screen. Human players get 5.8% of the fuel, 0.1% has no source. Robots are out of sight for an
  eighth of the time with the short gaps counted, mostly behind the referees at the near edge; 4990 most (23%), 1671, 3501, 4135 and 846 least (7%). 80% of the names are
  confirmed, no match below 60%. Team 8 is the weakest, because only a small 8 stands at the corners of its bumper. Qualification 74 was
  broadcast without the side cameras, so it has no counted scoring attempts. In qualification 41 the video jumps twice by three seconds. That 5817 (qualification 23) and 581 (97) were absent was judged by
  Claude agents, two each; no person confirmed it.
- **Indiana State Championship:** 90 of 92 matches; qualification 57 has no video, and in 4 the camera view does not fit. One camera, so no scoring
  attempts are counted. Fuel per robot fits the official ratings less well than at most events (correlation 0.93). 175 of 180 alliance totals are exactly the
  official ones; the other five (qualification 42, playoff 9 and final 3) are 4 to 12 fuel too low, because the results screen could not be used.
  Human players get 7.1% of the fuel and 3.4% has no source. 75% of the names are confirmed. That took Claude agents, who read 66 numbers in the side cameras and
  a few in the main picture (two agents each) and named six teams whose numbers were never read (45, 135, 1024, 3940, 5484 and 9491) by elimination;
  no person confirmed them. The weakest are qualifications 9 (47%), 34 (55%) and 69 and playoff 11 (58%). In qualification 21 3176 stood still beside
  the hub all match, as two Claude agents judged, so its numbers are left out. Robots are unseen for 11.6% of the time with the short gaps counted.
- **Chesapeake District Championship:** 121 of 123 matches; qualifications 46 and 78 have no video. 238 of 242 alliance totals are exactly
  the official ones. The other four (qualifications 12, 44 and 104) are 5 to 13 fuel too low, because their videos end before the results
  screen. Fuel per robot fits the official ratings well (correlation 0.97). Human players get 9.7% of the fuel, more than at most events.
  Robots are unseen for 14.3% of the time with the short gaps counted, all of it outside the picture. On 28 Dec 2026 the names, tracks and fuel of all
  121 matches were made again from the stored detections, with the newest number reader and with the side views' bumpers, which earlier runs had mostly left out:
  86 / 5 / 9% of named time is now confirmed, probable and unknown, before 76 / 13 / 11%, and no match has a smaller confirmed share. In qualification 77
  and playoff 13 a robot had carried a partner's name for 8 seconds as confirmed; that is put right. In qualification 10 3361 stood hidden all
  match, and 5549 (12) and 5587 (6) drove at first and then stood behind a hub out of the main camera's sight, so the numbers of all three are left out.
  Without those matches 5549's season average rises by 4.4 to 122.7 fuel and 5587's falls by 3.5 to 14.2. That 3258 (qualifications 24 and 36) and 5724 (52) were absent was judged by two Claude agents, not by a person.
  68 of 242 alliances are now flagged for a check of the names, before 8. That does not mean more wrong names: two clear reads of another team are
  enough for a flag, however many reads agree, and with the side views there are far more reads (about 250 for each robot).
  The names are weakest in qualification 12, 62% confirmed. The camera fit of qualification 104 is just over a limit (2.7% against 2%); Claude accepted it.
- **Israel District Championship** (July 2026): 58 of 75 matches, with every alliance total exactly the official one, and fuel per robot
  that fits the official ratings very well (correlation 0.98). Qualifications 1 and 2 and the 13 playoff matches before the finals have no
  video on The Blue Alliance; the two finals are left out because red glass spoils their pictures. The videos are small (1280 x 720, but for qualification 43),
  so the names are weaker: 77% confirmed. Claude agents read the numbers of 8 teams by eye, and later more numbers in the side cameras (43 moments,
  two agents each); no person confirmed them. That put right swapped or wrong names in qualifications 32 and 57. 5614 (67% confirmed) and 11480 (71%)
  stay weak. The absences of 11390 (qualification 7), 9303 (33 and 57) and 8223 (47) were judged by Claude agents too. The software itself uses the side cameras in one match only.
  The red wall in the camera fit is off by 3 to 4 inches. Robots are out of sight for 8.5% of the time with the short gaps counted.
- **Kentwood** (Michigan): 93 of 94 matches. Qualification 60 is left out, because its video has another screen layout. 92% of the names are
  confirmed. One camera, so no scoring attempts are counted; fuel per robot fits the official ratings well (correlation 0.97 over the
  qualification matches). In 97 of 186 alliances the counted fuel is below the official number, by 1 to 18 (median 4, 512 of 30,907 in all,
  1.7%). The score bar stops at the buzzer, so fuel still in flight is missing, and in 65 of 93 matches there is no results screen we can use
  to fill it in (37 show none, 25 don't name the match, 3 can't be read). Human players get 11.4% of the fuel. In 20 bursts of throws checked by
  eye in the two matches where they get the most, all came from behind the wall. That 904 (qualification 6), 6081 (23), 5166 (64) and 10664 (73)
  were absent was judged by two Claude agents each; no person confirmed it. 904 in qualification 31 and 6081 in 18 stood
  hidden behind the hub, 6081 from about 5 seconds in, so their numbers are left out. In qualification 55 the track of 10664 is wrong
  from about 48 to 105 seconds; that is still to be put right.
- **Hemlock** (a division of Michigan's state championship): 91% of its names are confirmed. One camera, so no scoring attempts are
  counted. Fuel per robot fits the official ratings less well than at most events (correlation 0.87), because few scoring attempts are seen
  in its high, wide picture. In qualifications 2, 4 and 58 and playoff 10 the results screen could not be read, and 7 alliance totals
  are 4 to 17 fuel too low. Qualification 35 is left out: its video skips 43 seconds of the match. A Claude agent entered team 33's
  number in three matches; no person confirmed it.
- **Rocket City** (Huntsville, Alabama): 94 of 95 matches, the first event from Alabama. There is no video of qualification 38. 94% of the names are confirmed,
  and fuel per robot fits the official ratings well (correlation 0.97 over the qualification matches). 186 of 188 alliance totals are exactly the official ones; the
  other two (playoff 5) are 7 and 9 fuel too low, because its video has no results screen. In eight matches the video shows another picture during the first
  0.6 to 14.6 seconds, so those robots have no starting place. In qualification 11 that is most of the autonomous period: what its robots did there is given as
  not known, not as 0. In qualification 69 two red robots were stuck behind the blue hub for a long time, so that match has the most time
  unseen. That 5125 (qualification 3), 3492 (42) and 5842 (63) were absent was judged by two Claude agents each; no person confirmed it.
- **Green Country** (Oklahoma): 83 of 92 matches, the first event from Oklahoma, and the first one read with the new number reader of 27 Dec 2026. The broadcast hides the
  near side of the field, about a quarter of the floor, behind the picture of the two side cameras. So red robots are out of sight 21% of the time and blue
  robots 24%, and more names than usual stay open: 73% are confirmed and 20% unknown. Qualifications 1 to 5 and 8 to 10 are left out, because their
  picture hides about half of the floor, and playoff 3, whose camera stood in a different place. All 166 alliance totals are exactly the official ones, and fuel per robot
  fits the official ratings (correlation 0.94 over the qualification matches). 1775 did not play in qualification 34. Three blue robots were never seen: 10626 (qualification 36),
  3465 (48) and 9007 (62). They may have stood on the hidden part of the floor all match, so they are given as "may not have played", not as absent. 1832 stood still behind the hub
  for the whole of qualification 42, and 1561 behind the red hub for most of 35, so their numbers are left out. This was judged by Claude agents; no person confirmed it.
- **New York Tech Valley** (New York): 93 of 95 matches, the first event from New York. There is no video of qualification 28, and the one of playoff 1 does
  not show the whole match. 82% of the names are confirmed. All 186 alliance totals are exactly the official ones, and fuel per robot fits the official ratings
  (correlation 0.96 over the qualification matches). People standing along the near side hide part of the field, and the picture cuts off its near corners: red robots
  are out of sight 14% of the time, blue robots 16%. In qualifications 6, 7 and 13 the video shows another picture during the first 5.7 to 6.8 seconds, so what
  the robots did then is given as not known, not as 0. In five matches one robot did not play: 7903 (qualifications 1 and 11), 10202 (20), 10714 (39) and 229 (45).
  In two others one stood hidden all match, 424 (16) and 7903 (57), so their numbers are left out. This was judged by two Claude agents each; no person confirmed it.
- **Greater Pittsburgh Regional** (Pennsylvania): 79 of 82 matches. Qualifications 15, 17 and 66 are left out: the video of 15 starts late, 17 has a hole of 38 seconds,
  and the video of 66 shows the try that was played again and does not count. 78% of the names are confirmed. All 158 alliance totals are exactly the official ones, and fuel
  per robot fits the official ratings (correlation 0.93 over the qualification matches). People stand in front of the near side of the field: red robots are out of sight 16% of
  the time, blue robots 21%. The recordings of six matches have holes: 13, 19, 21 and 34 skip part of the match (13 to 43 seconds in all), 28 stops 13 seconds before the end and 32
  five seconds before it. Fuel scored in such a hole counts for the alliance, not for a robot. In seven matches one robot did not play: 2614 (4), 10300 (5), 9642 (6, 13, 25), 6032 (45)
  and 11456 (47). Four others were on the field, but stood out of sight or were mostly not recognised, so their numbers are left out: 1511 (5), 2641 and 4027 (7) and 10515 (43).
  This was judged by Claude agents; no person confirmed it.
- **Haliç Regional** (Türkiye): all 66 matches, the first event from Türkiye. 93% of the names are confirmed. 129 of 132 alliance totals are exactly the official
  ones; the videos of qualifications 1 and 36 do not show the results screen, so fuel that counted after the buzzer is missing there. Fuel per robot fits the
  official ratings (correlation 0.95 over the qualification matches). Red robots are out of sight 6% of the time, blue robots 7%. The two side views look down on
  half of the field each; the software cannot use them yet, so scoring attempts are not counted. In 17 matches one or two robots did not play, 19 in all. In
  two others one stood out of the main camera's sight for most of the match, 10549 (4) and 10243 (22), so their numbers are left out. This was judged by Claude
  agents; no person confirmed it.
- **Nine matches corrected** on 28 Dec 2026: in eight a robot drove for only part of the match and was out of the main camera's sight for most of the rest, so its
  numbers are left out, and its fuel is not given to its partners: 2373 (Green Country, playoff 10), 4976 (provincials, Science Division, 45), 8089 (Durham, 18),
  971 (Central Valley, 21), 10518 (Apollo, 11), 3543 (North Bay, playoff 13), 10243 (Haliç, 22) and 1561 (Green Country, 35). Claude agents judged this; no person confirmed it. In Israel's qualification 57 the final score was read as 0 : 0 after the bar was set back; it is 424 : 567.
- **Ankara Regional** (Türkiye): 71 of 77 matches. Qualifications 54, 55 and 56 have no video. Three others are left out: the videos of 44 and 61 do not show the
  score bar from the start, and for 25 the camera could not be measured. 91% of the names are confirmed. 141 of 142 alliance totals are exactly the official ones;
  the video of qualification 29 does not show the results screen, so two fuel that counted after the buzzer are missing there. Fuel per robot fits the official
  ratings (correlation 0.95 over the qualification matches). Red robots are out of sight 7% of the time, blue robots 8%. Scoring attempts are not counted. In 9
  matches one or two robots did not play, 11 in all: 10216 (1, 7, 20), 10548 (1, 11), 9479 (4, 7, 12) and 7672 (9, 45, 53). In five others one stood out of the main
  camera's sight for most of the match, 10470 (3 and playoff 6), 9502 (33) and 10043 (11, 49), so their numbers are left out. In qualification 18 10043 stood in the far
  trench nearly all match, but was seen for 41% of it, just enough to keep its numbers. This was judged by Claude agents; no person confirmed it.
- **Avrasya Regional** (Türkiye): all 75 matches. 92% of the names are confirmed. 148 of 150 alliance totals are exactly the official ones; the video of playoff
  13 does not show the results screen, so fuel that counted after the buzzer is missing there. Fuel per robot fits the official ratings (correlation 0.99 over
  the qualification matches). Red robots are out of sight 6% of the time, blue robots 7%. Scoring attempts are not counted. In 21 matches one or two robots did
  not play, 26 in all; in qualification 11 red had one robot, and 22 of its alliance's 33 fuel could not be given to anybody. In four others one stood out of the
  main camera's sight for most of the match, 7758 (9), 7035 (13), 8784 (31) and 11404 (37), so their numbers are left out. This was judged by Claude agents; no
  person confirmed it.
- **NE District UNH Event** (New England): 77 of 90 matches, the first event from New England. Ten matches have no
  video. Three others are left out: the broadcast of qualifications 35 and 37 has another screen, without the two alliance views, for which the camera was not measured,
  and 37 also misses 42 seconds of the match; of 47 our video shows only the first try, which did not count. 85% of the names are confirmed.
  150 of 154 alliance totals are exactly the official ones; the videos of qualifications 26 and 71 do not show the results screen, so fuel that counted after the
  buzzer is missing there, and about 32 seconds of qualification 26 are missing from its video. Fuel per robot fits the official ratings (correlation 0.95 over the
  qualification matches). People at the near rail hide part of the field: red robots are out of sight 9% of the time, blue robots 20%. Scoring attempts are not
  counted. In 5 matches one robot did not play. In four others one stood out of the main camera's sight for much of the match, 1922 (22), 811 (45), 509 (60) and
  1350 (74), so their numbers are left out. Some bumpers are hard to tell by colour: 69's blue is nearly black, 9055 has a red mechanism, and 8046 has a blue-green
  body; in qualification 1 its colour was corrected by hand. This was judged by Claude agents; no person confirmed it.
- **NE District Hartford Event** (New England): 88 of 89 matches; in qualification 61 the main camera was black for the first minute. The final
  files were made with the pipeline version of 28 Dec 2026 (7c7300c0). 79% of the names are confirmed. 174 of 176 alliance totals are exactly the official ones. The other
  two are those of qualification 9: the broadcast's clock jumps seven times there and about 33 seconds are missing, so its robots' numbers are
  too low and the fuel scored in the gaps is given to nobody. Fuel per robot fits the official ratings (correlation 0.96), but is lower than them
  for the strongest teams. Robots are unseen for 17% of the time with the short gaps counted, blue ones more (21%) than red ones (14%), and human players get 11.8% of the fuel. Scoring attempts are not counted, because
  the counter has so far been set up and checked only for the screen used in Houston and California, and Hartford's broadcast has another one. In 8 matches one robot did not play:
  2170 (qualifications 4, 34, 39 and 44), 10266 (45 and 72), 5856 (7) and 1991 (49). In three others a robot stood out of the main camera's sight for much of the match,
  1991 and 10266 (16), 4628 (21) and 10245 (68), so their numbers are left out. In playoff 8, 7407 carries the name of its partner 177 for about 5
  seconds. This was judged by Claude agents; no person confirmed it.
- **Minnesota 10,000 Lakes Regional** (Minnesota): 91 of 92 matches, the first event from Minnesota; qualification 66 has no video. The files were
  made with the pipeline version of 28 Dec 2026 (7c7300c0). 75% of the names are confirmed. 180 of 182 alliance totals are exactly the official ones; in
  playoff 12 both are 2 fuel short. The recording of qualification 11 skips a few seconds after auto. Scoring attempts are counted, 1.31 for each
  fuel scored. Fuel per robot fits the official ratings (correlation 0.94), and human players get 6.3% of the fuel. The near corners of the field are outside the
  picture and people stand before the near edge, so robots are unseen for 20% of the time with the short gaps counted, blue ones more (23%) than
  red ones (18%). In 10 matches one robot did not play: 4277 (qualifications 40, 46 and 52), 8422 (22 and 44), 3880 (10), 5143 (31), 2239 (36), 3038 (61) and
  7068 (64). In five others one stood out of the main camera's sight for much of the match, 5143 (8), 4277 (9), 4664 (13), 8422 (35) and
  2530 (playoff 13), so their numbers are left out. This was judged by Claude agents; no person confirmed it.
- **Midwest Regional** (Illinois): 68 of 74 matches, the first event from Illinois. Qualification 1 to 4, 11 and 52 are not included. In qualification 7, 8, 9, 10 and
  12 the blue side camera did not show the floor, so blue robots are followed less well there. In 8 and 10 one blue robot (4702 and 6651) may not have played; its
  numbers are left out. Robots are in sight 81% of the time on average. The near corners lie outside the main picture: when a robot scores from there, its fuel is an
  estimate, so look at the range too. The files were made with the pipeline version of 28 Dec 2026 (c91d1441). 79% of the names are confirmed. All 136 alliance totals
  are exactly the official ones. Fuel per robot fits the official ratings (correlation 0.93 over 35 teams), and human players get 5.0% of the fuel. In four matches
  robots did not play: 4702 and 8122 (qualification 5), 3734 (9), 4702 (13) and 9669 (17). In six others one stood out of the main camera's sight for all or
  much of the match, 1739 (qualification 14), 4702 (19 and 47), 2338 (26), 7417 (35) and 4787 (playoff 5), so its numbers are left out. This was checked by Claude, not by a person.
- **Orlando Regional** (Florida): 91 of 93 matches. The score bar stops at the buzzer here, so fuel counted after it is missing: in 26 of 182 alliances our total is
  6 to 18 below the official one. Qualification matches 6 and 14 are left out because their videos skip all or most of auto and the first seconds after it. In
  qualification 12 the picture freezes several times between 1:45 and 1:13 on the clock, about 17 seconds in all, so the robots' fuel for that match is not given. The
  video of qualification 24 skips 3 seconds at the start of the driver-controlled period. 93% of the names are confirmed. Fuel per robot fits the official ratings
  (correlation 0.96 over 58 teams), but is lower than them in sum (1,656 against 2,036), and human players get 15.8% of the fuel. In seven matches one robot did not
  play: 6322 (qualification 4 and 17), 10650 (7 and 27), 2152 (11) and 10228 (16 and 26). In six matches one stood out of the main camera's sight all match, 9728
  (4), 5410 (13), 5816 (17), 9300 (32), 3164 (56) and 2797 (58), so its numbers are left out. This was checked by Claude, not by a person.
- **Oklahoma Regional** (Oklahoma): 82 of 92 matches. The score bar stops at the buzzer: in 20 of 164 alliances our total is 6 to 17 below the official one. In
  qualification 5, 8711 tipped over about 100 seconds in. The video of qualification 65 skips the last 9 seconds of the match. Ten matches are left out: in nine
  the camera turns or zooms during the match (qualification 68, 74 and 77, playoff 1, 2, 8, 9 and 12 and final 1), and the video of qualification 14 skips the
  end of auto and the first 20 seconds after it. In qualification 64, 72 and 73 and playoff 5, 10 and 11 the camera was still being aimed for the first 2 to 5
  seconds, so those seconds are not used. 77% of the names are confirmed. Fuel per robot fits the official ratings (correlation 0.96 over 46 teams), but is
  lower than them in sum (1,675 against 1,984), and human players get 13.9% of the fuel. In six matches one robot did not play: 9551 (qualification 1), 31 (4),
  34 (27), 8711 (42), 4500 (44) and 1806 (58). In six matches a robot stood out of the main camera's sight for all or much of the match, so its numbers are left
  out: 9472 (qualification 1), 10661 (7), 3160 (19), 5968 (20), 2457 (21) and 31 (70). This was checked by Claude, not by a person.
- **NE District URI Event** (New England): 69 of 79 matches. Qualification 29 has no video, and the picture of 51 is not usable. Qualification 1 to 6 and 49 and
  playoff 7 are not on the site yet. The score bar stops at the buzzer: in 33 of 138 alliances our total is 6 to 24 below the official one. 88% of the names are
  confirmed. Fuel per robot follows the official ratings (correlation 0.97 over 32 teams), but is lower than them in sum (1,667 against 1,857), and human
  players get 8.1% of the fuel. In one match one robot may not have played, so its numbers are left out: 1350 (qualification 22). Only scripts checked this
  event; nobody has looked at pictures of its matches.
- **PNW District SunDome Event** (Pacific Northwest): 42 of 69 matches. It is the first event from the Pacific Northwest. The playoffs and qualification 4, 5
  and 45 to 54 are not on the site yet. Scoring attempts are not counted. The score bar stops at the buzzer: in 18 of 84 alliances our total is 6 to 21 below
  the official one. 85% of the names are confirmed. Fuel per robot follows the official ratings (correlation 0.96 over 27 teams), but is lower than them in sum
  (1,406 against 1,566), and human players get 8.2% of the fuel. In four matches one robot may not have played, so its numbers are left out: 11347
  (qualification 6), 6845 (15), 5295 (32) and 1595 (35). Only scripts checked this event; nobody has looked at pictures of its matches.
- **Minnesota Bluff Country Regional** (Minnesota): all 91 matches. The score bar stops at the buzzer: in 49 of 182 alliances our total is 6 to 20 below the
  official one. 87% of the names are confirmed. Fuel per robot follows the official ratings (correlation 0.93 over 41 teams), but is lower than them in sum
  (1,889 against 2,013), and human players get 3.3% of the fuel. In one match one robot did not play: 7850 (qualification 15). In one match a robot stood out of
  the main camera's sight for all or much of the match, so its numbers are left out: 5847 (qualification 61). Apart from these two robots, only scripts checked
  this event; nobody has looked at other pictures of its matches.
- **FIM District Lake City Event** (Michigan): 83 of 84 matches. Qualification 66 is left out because no valid set of robot paths was found. Scoring attempts
  are not counted. The score bar stops at the buzzer: in 11 of 166 alliances our total is 6 to 9 below the official one. 86% of the names are confirmed. Fuel
  per robot follows the official ratings (correlation 0.93 over 34 teams), but is lower than them in sum (924 against 1,101), and human players get 13.3% of the
  fuel. In seven matches robots may not have played, so their numbers are left out: 7794 (qualification 9 and 65), 11440 (63 and 67), 5560 (63 and 67), 10421
  (17), 141 (48), 3537 (65) and 9568 (68). Only scripts checked this event; nobody has looked at pictures of its matches.
- **FIN District Lafayette Event** (Indiana): 70 of 85 matches. Qualification 4 and 5, playoff 4 to 13 and final 1 and 2 have no approved camera fit yet. In
  qualification 57 the field is out of the picture for a part of the match, so it is left out. Scoring attempts are not counted. The score bar stops at the
  buzzer: in 34 of 140 alliances our total is 6 to 18 below the official one. 84% of the names are confirmed. Fuel per robot follows the official ratings
  (correlation 0.96 over 35 teams), but is lower than them in sum (1,733 against 2,006), and human players get 11.5% of the fuel. In nine matches robots did not
  play: 234 (qualification 30, 37, 43, 56 and 61), 71 (7, 47 and 53) and 9530 (42 and 56). Only scripts checked this event; nobody has looked at pictures of its
  matches.
- **FIM District Chelsea Event** (Michigan): 90 of 93 matches. Qualification 4 has no approved camera fit yet, and the recording of playoff 7 skips about 43
  seconds. Scoring attempts are not counted. The score bar stops at the buzzer: in 25 of 180 alliances our total is 6 to 15 below the official one. 88% of the
  names are confirmed. Fuel per robot follows the official ratings (correlation 0.97 over 39 teams), but is lower than them in sum (1,586 against 1,800), and
  human players get 9.9% of the fuel. In two matches one robot did not play: 8832 (qualification 16) and 10607 (30). In three matches a robot stood out of the
  main camera's sight for all or much of the match, so its numbers are left out: 10607 (qualification 26 and 37) and 11387 (67). Only scripts checked this
  event; nobody has looked at pictures of its matches.
- **Central Illinois Regional** (Illinois): 76 of 78 matches. Qualification 10 and 11 are not processed yet. It is the only one of the ten events of that release with scoring
  attempts, counted in the views below the main picture. The score bar stops at the buzzer: in 10 of 152 alliances our total is 6 to 20 below the official one.
  80% of the names are confirmed. Fuel per robot follows the official ratings (correlation 0.96 over 31 teams), but is lower than them in sum (1,627 against
  1,791), and human players get 8.6% of the fuel. In two matches a robot stood out of the main camera's sight for all or much of the match, so its numbers are
  left out: 4156 (qualification 14) and 7472 (final 3). In four matches one robot may not have played, so its numbers are left out: 8719 (qualification 48 and
  53), 2039 (46) and 4787 (62). Only scripts checked this event; nobody has looked at pictures of its matches.
- **FCH District Bethesda MD Event** (Chesapeake): 80 of 81 matches. Playoff 3 is left out because the camera moves within the match. Scoring attempts are not
  counted. The score bar stops at the buzzer: in 39 of 160 alliances our total is 6 to 21 below the official one. 82% of the names are confirmed. Fuel per robot
  follows the official ratings (correlation 0.96 over 33 teams), but is lower than them in sum (1,234 against 1,509), and human players get 15.8% of the fuel.
  In 13 matches robots did not play: 5841 (qualification 13, 26, 43, 48, 55 and 65), 1446 (1, 9, 13 and 21), 7886 (14), 5587 (14), 2914 (20), 3714 (38) and 449
  (playoff 13). In three matches a robot stood out of the main camera's sight for all or much of the match, so its numbers are left out: 4638 (qualification 4),
  5841 (8) and 2186 (63). In three matches one robot may not have played, so its numbers are left out: 4464 (qualification 2), 2914 (5) and 8590 (20). Codex
  looked at pictures of its matches, not a person.
- **PNW District Sammamish Event** (Pacific Northwest): 67 of 74 matches. Qualification 1, 2, 6 and 24, playoff 1 and final 3 have no approved camera fit yet,
  and in qualification 41 the camera moves within the match. Scoring attempts are not counted. The score bar stops at the buzzer: in 25 of 134 alliances our
  total is 6 to 22 below the official one. 83% of the names are confirmed. Fuel per robot follows the official ratings (correlation 0.94 over 29 teams), but
  is lower than them in sum (1,426 against 1,764), and human players get 13.4% of the fuel. In two matches one robot did not play: 8248 (qualification 8) and
  1899 (23). In three matches one robot scored near the far wall behind the score graphic and most of its scoring attempts could not be counted for it, so its
  numbers are left out: 2046 (qualification 39, 56 and playoff 11). Codex looked at pictures of some of its matches, not a person.
- **FMA District Mount Olive Event** (Mid-Atlantic): 80 of 81 matches. Qualification 49 has no video. Scoring attempts are not counted. The score bar stops at
  the buzzer: in 26 of 160 alliances our total is 6 to 20 below the official one. 71% of the names are confirmed. Fuel per robot follows the official ratings
  (correlation 0.97 over 33 teams), but is lower than them in sum (1,019 against 1,154), and human players get 4.0% of the fuel. In one match a robot's
  scoring attempts could not be counted for it, so its numbers are left out: 10366 (qualification 37). In 14 matches robots may not have played, so their
  numbers are left out: 10366 (qualification 1, 7, 21, 33 and 58), 10232 (1, 6 and 50), 5732 (4 and playoff 6), 6860 (1), 8117 (10), 555 (13), 430 (30), 223
  (43), 8707 (46) and 8771 (58). Codex looked at pictures of its matches, not a person.
- **FIM District Berrien Springs Event** (Michigan): 86 of 87 matches. Qualification 22 is left out because the camera moves within the match. Scoring attempts
  are not counted. The score bar stops at the buzzer: in 28 of 172 alliances our total is 6 to 24 below the official one. 90% of the names are confirmed. Fuel
  per robot follows the official ratings (correlation 0.97 over 36 teams), but is lower than them in sum (1,281 against 1,521), and human players get 12.0% of
  the fuel. In five matches robots may not have played, so their numbers are left out: 7203 (qualification 1), 7809 (3), 7814 (17), 3620 (24), 2960 (49) and
  11511 (49). In one match the fuel of two partners cannot be told apart, so it is not given for either: 10473 and 5462 (playoff 10). Codex looked at pictures
  of some of its matches, not a person.
- **FIM District Belleville Event** (Michigan): 92 of 94 matches. Qualification 74 and 75 are left out because the broadcast used another screen layout.
  Scoring attempts are not counted. The score bar stops at the buzzer: in 37 of 184 alliances our total is 6 to 18 below the official one. 85% of the names
  are confirmed. Fuel per robot follows the official ratings (correlation 0.96 over 39 teams), but is lower than them in sum (1,404 against 1,680), and human
  players get 13.3% of the fuel. In seven matches one robot did not play: 8623 (qualification 6, 39, 43, 50 and 54) and 66 (10 and 73). In two matches a
  robot's scoring attempts could not be counted for it, so its numbers are left out: 5067 (final 1 and final 3). In qualification 22, 94 stood out of the main
  camera's sight for all or much of the match, so its numbers are left out. Codex looked at pictures of its matches, not a person.
- **NE District Granite State Event** (New England): 80 of 83 matches. Qualification 51 and 52 are not processed yet. Scoring attempts are not counted. The
  score bar stops at the buzzer: in 42 of 160 alliances our total is 6 to 24 below the official one. 89% of the names are confirmed. Fuel per robot follows
  the official ratings (correlation 0.96 over 34 teams), but is lower than them in sum (1,358 against 1,549), and human players get 8.2% of the fuel. In three
  matches one robot did not play: 10937 (qualification 1), 10138 (4) and 9055 (29). In one match a robot's scoring attempts could not be counted for it, so
  its numbers are left out: 3467 (qualification 47). In one match one robot may not have played, so its numbers are left out: 6690 (qualification 68). Codex
  looked at pictures of its matches, not a person.
- **ONT District University of Waterloo Event**: in qualification 31 the score bar stood still for about 21 seconds, so the autonomous fuel of its robots is too
  low. The match's page says so.
- **FCH District Glen Allen VA Event** (Chesapeake): 74 of 75 matches. Qualification 38 has not been processed to the end yet. Scoring attempts are not counted.
  All 148 alliance totals are exactly the official ones. 73% of the names are confirmed. Fuel per robot follows the official ratings (correlation 0.95 over 30
  teams), but is lower than them in sum (772 against 920), and human players get 15.3% of the fuel. In two matches a robot stood out of the main camera's sight
  for all or much of the match, so its numbers are left out: 1599 (qualification 15) and 977 (44). In 20 matches robots may not have played, so their numbers
  are left out: 9214 (qualification 4, 9, 13, 31, 45, 48, 51 and 56), 9709 (3, 10, 14, 18 and 21), 1915 (5, 10 and 24), 3361 (8 and 20), 4286 (32), 6802 (59)
  and 10224 (playoff 13). Codex looked at pictures of some of its matches, not a person.
- **FCH District Alexandria VA Event** (Chesapeake): 89 of 96 matches. Qualification 73, 74 and 76 to 80 have no approved camera fit yet. Scoring attempts are
  not counted. The score bar stops at the buzzer: in 5 of 178 alliances our total is 6 to 11 below the official one. 82% of the names are confirmed. Fuel per
  robot follows the official ratings (correlation 0.95 over 40 teams), but is lower than them in sum (1,061 against 1,198), and human players get 9.3% of the
  fuel. In 14 matches robots did not play: 116 (qualification 3, 9, 18, 22, 28, 41, 58 and 62), 1793 (15, 23, 28 and 75), 10449 (1), 620 (15), 3359 (16) and
  2963 (69). In three matches a robot stood out of the main camera's sight for all or much of the match, so its numbers are left out: 1793 (qualification 6),
  611 (24) and 2363 (playoff 3). In eight matches robots may not have played, so their numbers are left out: 1793 (qualification 11, 37, 41 and 48), 116 (37 and
  49), 539 (1), 3359 (27), 5549 (44) and 2963 (44). Only scripts checked this event; nobody has looked at pictures of its matches.
- **Hudson Valley Regional** (New York): 75 of 95 matches. Qualification 1 to 15, 23, 28, 35 and playoff 11 have no approved camera fit yet. The video of
  playoff 1 shows another play than the official one. The score bar stops at the buzzer: in 5 of 150 alliances our total is 6 to 14 below the official one. 72%
  of the names are confirmed. Fuel per robot follows the official ratings (correlation 0.94 over 48 teams), but is lower than them in sum (1,505 against 1,790),
  and human players get 14.2% of the fuel. In one match a robot stood out of the main camera's sight for all or much of the match, so its numbers are left out:
  7318 (qualification 72). In five matches robots may not have played, so their numbers are left out: 3204 (qualification 36, 61 and 71), 6969 (34), 7668 (42)
  and 7730 (71). Only scripts checked this event; nobody has looked at pictures of its matches.
- **Northern Lights Regional** (Minnesota): 92 of 93 matches. In final 2 the fuel cannot be split between the robots. The score bar stops at the buzzer: in 3 of
  184 alliances our total is 10 to 11 below the official one. 57% of the names are confirmed. Fuel per robot follows the official ratings (correlation 0.95 over
  42 teams), but is lower than them in sum (1,019 against 1,292), and human players get 19.6% of the fuel. In three matches a robot stood out of the main
  camera's sight for all or much of the match, so its numbers are left out: 2500 (qualification 22), 5278 (57) and 10711 (62). In nine matches one robot may not
  have played, so its numbers are left out: 10711 (qualification 43 and 67), 3054 (3), 2052 (21), 2502 (28), 2512 (30), 1622 (35), 6758 (46) and 6907 (69).
  Codex looked at pictures of some of its matches, not a person.
- **WIN District Appleton Event** (Wisconsin): 84 of 91 matches. Qualification 9, 55, 61, 74, 76, playoff 2 and playoff 3 have no approved camera fit yet.
  Scoring attempts are not counted. The score bar stops at the buzzer: in 27 of 168 alliances our total is 6 to 22 below the official one. 72% of the names are
  confirmed. Fuel per robot follows the official ratings (correlation 0.97 over 38 teams), but is lower than them in sum (1,228 against 1,466), and human
  players get 12.8% of the fuel. In three matches one robot did not play: 5096 (qualification 13 and 31) and 8802 (70). In one match a robot stood out of the
  main camera's sight for all or much of the match, so its numbers are left out: 9760 (qualification 1). In one match one robot may not have played, so its
  numbers are left out: 9578 (qualification 36). Only scripts checked this event; nobody has looked at pictures of its matches.
- **Minnesota North Star Regional** (Minnesota): 91 of 94 matches. In qualification 1 the fuel cannot be split between the robots. The video of qualification 41
  shows another play than the official one. Qualification 57 has no approved camera fit yet. The score bar stops at the buzzer: in 8 of 182 alliances our total
  is 6 to 21 below the official one. 72% of the names are confirmed. Fuel per robot follows the official ratings (correlation 0.95 over 47 teams), but is lower
  than them in sum (2,053 against 2,216), and human players get 5.4% of the fuel. In two matches a robot stood out of the main camera's sight for all or much of
  the match, so its numbers are left out: 2606 (qualification 16) and 9157 (73). In five matches robots may not have played, so their numbers are left out: 2518
  (qualification 6 and 37), 8878 (5), 5464 (29), 2606 (31) and 4693 (31). Codex looked at pictures of some of its matches, not a person.
- **Minnesota Granite City Regional** (Minnesota): 88 of 92 matches. In qualification 18 and 66 the fuel cannot be split between the robots. Qualification 5 has
  no approved camera fit yet. Parts of the match are missing from the recording of qualification 14. The score bar stops at the buzzer: in 27 of 176 alliances
  our total is 6 to 18 below the official one. 76% of the names are confirmed. Fuel per robot follows the official ratings (correlation 0.95 over 51 teams), but
  is lower than them in sum (2,500 against 2,747), and human players get 5.4% of the fuel. In one match a robot stood out of the main camera's sight for all or
  much of the match, so its numbers are left out: 2509 (qualification 31). In one match one robot may not have played, so its numbers are left out: 4238
  (qualification 56). Codex looked at pictures of some of its matches, not a person.
- **Bayou Regional** (Louisiana): 79 of 86 matches. Qualification 2, 3, 53, 54, playoff 1 and final 2 have no approved camera fit yet. In qualification 17 the
  fuel cannot be split between the robots. The score bar stops at the buzzer: in 19 of 158 alliances our total is 6 to 33 below the official one. 78% of the
  names are confirmed. Fuel per robot follows the official ratings (correlation 0.96 over 53 teams), but is lower than them in sum (2,631 against 2,860), and
  human players get 5.9% of the fuel. In one match a robot stood out of the main camera's sight for all or much of the match, so its numbers are left out: 9761
  (qualification 47). In four matches one robot may not have played, so its numbers are left out: 5863 (qualification 9 and 65), 9699 (12) and 11260 (34). In
  one match a robot was on the field but mostly not recognised, so its numbers are left out: 2221 (qualification 13). Codex looked at pictures of some of its
  matches, not a person.
- **FIM District Escanaba Event** (Michigan): 93 of 95 matches. Qualification 32 has not been processed to the end yet. In qualification 51 the fuel cannot be
  split between the robots. Scoring attempts are not counted. The score bar stops at the buzzer: in 28 of 186 alliances our total is 6 to 21 below the official
  one. 82% of the names are confirmed. Fuel per robot follows the official ratings (correlation 0.97 over 40 teams), but is lower than them in sum (1,884
  against 2,152), and human players get 10.1% of the fuel. In one match one robot did not play: 10605 (qualification 50). In two matches one robot may not have
  played, so its numbers are left out: 5706 (qualification 12) and 9682 (39). Codex looked at pictures of some of its matches, not a person.
- **FMA District Hatboro-Horsham Event** (Mid-Atlantic): 77 of 81 matches. Playoff 5, playoff 6 and final 1 have no approved camera fit yet. Qualification 2 has
  not been processed to the end yet. Scoring attempts are not counted. The score bar stops at the buzzer: in 17 of 154 alliances our total is 6 to 11 below the
  official one. 88% of the names are confirmed. Fuel per robot follows the official ratings (correlation 0.96 over 33 teams), but is lower than them in sum (737
  against 939), and human players get 17.2% of the fuel. In eight matches robots did not play: 816 (qualification 37, 40, 48 and 56), 7110 (39 and 50), 1626
  (36), 2458 (37), 5684 (38) and 1089 (56). In twelve matches robots may not have played, so their numbers are left out: 816 (qualification 9, 16, 19, 32 and
  63), 1089 (3 and 6), 9014 (55 and 64), 709 (1), 10993 (15), 2458 (32), 2234 (55) and 427 (58). Codex looked at pictures of some of its matches, not a person.
- **Canadian Pacific Regional** (British Columbia): 81 of 89 matches. Parts of the match are missing from the recordings of qualification 54, 64, 73, playoff 1,
  playoff 12 and playoff 13. In qualification 16 the fuel cannot be split between the robots. The score bar of playoff 4 could not be read. The score bar stops
  at the buzzer: in 31 of 162 alliances our total is 6 to 53 below the official one. 76% of the names are confirmed. Fuel per robot follows the official ratings
  (correlation 0.98 over 44 teams), but is lower than them in sum (1,574 against 1,739), and human players get 6.3% of the fuel. In two matches a robot stood
  out of the main camera's sight for all or much of the match, so its numbers are left out: 9649 (qualification 5) and 6188 (33). In 13 matches robots may not
  have played, so their numbers are left out: 11302 (qualification 3, 8 and 19), 7287 (11 and 23), 9649 (50 and 72), 9465 (7), 7332 (23), 10120 (24), 4862 (32),
  11149 (45), 8339 (58) and 610 (playoff 9). Codex looked at pictures of some of its matches, not a person.
- **FNC District Wake County Event #1** (North Carolina): 58 of 74 matches. The recordings of qualification 24, 31, 49, 54, playoff 2 and playoff 6 run at
  double speed. Qualification 27, playoff 12 and playoff 13 have no approved camera fit yet. The score bar of qualification 1 and 3 could not be read.
  Qualification 35 and final 2 have not been processed to the end yet. Qualification 5 has no video. In qualification 15 the camera moves or the whole field is
  not in the picture. Parts of the match are missing from the recording of playoff 7. Scoring attempts are not counted. The score bar stops at the buzzer: in 7
  of 116 alliances our total is 6 to 11 below the official one. 77% of the names are confirmed. Fuel per robot follows the official ratings (correlation 0.89
  over 29 teams), but is lower than them in sum (456 against 612), and human players get 21.9% of the fuel. In 17 matches robots may not have played, so their
  numbers are left out: 4816 (qualification 4, 7, 11, 18, 21, 26 and 34), 10072 (7, 11, 20, 34 and 56), 5160 (7 and playoff 4), 4828 (19 and 22), 435 (34 and
  43), 11161 (2), 5919 (12), 4861 (14) and 9042 (23). Codex looked at pictures of some of its matches, not a person.
- **CA District Orange County Event** (California): 86 of 89 matches. Qualification 72 and playoff 1 have no approved camera fit yet. Qualification 1 has no
  video. The score bar stops at the buzzer: in 6 of 172 alliances our total is 7 to 25 below the official one. 89% of the names are confirmed. Fuel per robot
  follows the official ratings (correlation 0.98 over 37 teams), but is lower than them in sum (1,809 against 2,059), and human players get 11.2% of the fuel.
  In five matches one robot did not play: 6072 (qualification 21 and 26), 5137 (9), 5835 (28) and 6885 (59). In one match robots may not have played, so their
  numbers are left out: 3295 (qualification 2) and 9730 (2). Codex looked at pictures of some of its matches, not a person.
- **CA District San Diego Event** (California): 72 of 95 matches. In qualification 44, 46, 59, 61, 62, 71, 73 and 75 the camera moves or the whole field is not
  in the picture. Qualification 4, 9, 11 to 13, 18 and 20 have no approved camera fit yet. The score bar of qualification 6, 55 to 57 and 80 could not be read.
  In qualification 32 and 33 the fuel cannot be split between the robots. Parts of the match are missing from the recording of qualification 43. The score bar
  stops at the buzzer: in 12 of 144 alliances our total is 6 to 14 below the official one. 72% of the names are confirmed. Fuel per robot follows the official
  ratings (correlation 0.98 over 40 teams), but is lower than them in sum (1,350 against 1,572), and human players get 1.7% of the fuel. 10% of the fuel is
  given to nobody. The reason is the picture: the fuel leaves its upper edge on the way to the hub. In one match one robot did not play: 10392 (qualification
  15). In one match a robot stood out of the main camera's sight for all or much of the match, so its numbers are left out: 9573 (qualification 19). In 15
  matches robots may not have played, so their numbers are left out: 9573 (qualification 24, 47 and 51), 1972 (50, 63 and 67), 2827 (1 and 65), 6885 (7 and 40),
  8006 (1), 10392 (1), 1622 (2), 3965 (8), 6695 (34), 4984 (34), 10586 (38) and 9730 (54). Codex looked at pictures of some of its matches, not a person.
- **CA District Contra Costa Event** (California): 68 of 85 matches. The recordings of qualification 9, 18, 28, 32, 36, 39, 44, 45, 47, 48, 50 and playoff 1 are
  uneven and wait for another run. Qualification 59, 60, 62 and playoff 4 have no video. The score bar of qualification 63 could not be read. The score bar
  stops at the buzzer: in 2 of 136 alliances our total is 8 to 10 below the official one. 68% of the names are confirmed. Fuel per robot follows the official
  ratings (correlation 0.95 over 35 teams), but is lower than them in sum (1,434 against 1,630), and human players get 9.3% of the fuel. In nine matches robots
  may not have played, so their numbers are left out: 10212 (qualification 2, 22 and 42), 5924 (16 and 33), 5728 (4), 9125 (11), 5430 (11), 11463 (19), 6662
  (19), 7777 (23) and 751 (33). Codex looked at pictures of some of its matches, not a person.
- **CA District Ventura County Event** (California): 82 of 87 matches. Qualification 38, 40 and 41 have no approved camera fit yet. In qualification 35 the fuel
  cannot be split between the robots. The score bar of qualification 52 could not be read. The score bar stops at the buzzer: in 38 of 164 alliances our total
  is 6 to 33 below the official one. 77% of the names are confirmed. Fuel per robot follows the official ratings (correlation 0.97 over 36 teams), but is lower
  than them in sum (1,588 against 1,780), and human players get 5.6% of the fuel. In two matches a robot stood out of the main camera's sight for all or much of
  the match, so its numbers are left out: 691 (qualification 9) and 22 (14). In eight matches one robot may not have played, so its numbers are left out: 22
  (qualification 20, 25, 44, 49 and 67) and 5500 (6, 11 and 55). Codex looked at pictures of some of its matches, not a person.
- **Denver Regional** (Colorado): 96 of 98 matches. Qualification 17 and 28 have no video. The score bar stops at the buzzer: in 57 of 192 alliances our total
  is 6 to 30 below the official one. 75% of the names are confirmed. Fuel per robot follows the official ratings (correlation 0.95 over 55 teams), but is lower
  than them in sum (2,978 against 3,365), and human players get 9.4% of the fuel. In one match a robot stood out of the main camera's sight for all or much of
  the match, so its numbers are left out: 6702 (qualification 7). In five matches one robot may not have played, so its numbers are left out: 7737
  (qualification 22, 31, 37 and 47) and 10686 (81). Codex looked at pictures of some of its matches, not a person.
- **CA District Aerospace Valley Event** (California): 78 of 84 matches. Qualification 1, 2, 9 and final 3 have no approved camera fit yet. In qualification 3
  the camera moves or the whole field is not in the picture. The video of qualification 56 shows another play than the official one. Scoring attempts are not
  counted. The score bar stops at the buzzer: in 53 of 156 alliances our total is 6 to 20 below the official one. 71% of the names are confirmed. Fuel per robot
  follows the official ratings (correlation 0.95 over 34 teams), but is lower than them in sum (1,827 against 1,989), and human players get 6.2% of the fuel. In
  one match a robot stood out of the main camera's sight for all or much of the match, so its numbers are left out: 1515 (qualification 68). In eight matches
  one robot may not have played, so its numbers are left out: 7607 (qualification 10 and 21), 2839 (37 and 41), 687 (15), 2637 (43), 589 (48) and 6060 (51).
  Codex looked at pictures of some of its matches, not a person.
- **NE District North Shore Event** (New England): 85 of 91 matches. The score bar of qualification 50 to 53 could not be read. In qualification 44 the fuel
  cannot be split between the robots. In playoff 2 the camera moves or the whole field is not in the picture. The score bar stops at the buzzer: in 35 of 170
  alliances our total is 6 to 23 below the official one. 85% of the names are confirmed. Fuel per robot follows the official ratings (correlation 0.96 over 38
  teams), but is lower than them in sum (1,622 against 1,763), and human players get 3.7% of the fuel. In one match a robot stood out of the main camera's sight
  for all or much of the match, so its numbers are left out: 238 (qualification 16). In two matches one robot may not have played, so its numbers are left out:
  5563 (qualification 30) and 10156 (63). Codex looked at pictures of some of its matches, not a person.
- **Regional Brazil - Festival SESI de Educação** (Brazil): 37 of 87 matches. The recordings of qualification 9, 10, 22, 37, 40, 47, 53, 54, 61 to 68 and
  playoff 13 are uneven and wait for another run. The score bar of qualification 27 to 29, 34 to 36, playoff 10, playoff 11, playoff 12, final 1 and final 2
  could not be read. The recordings of qualification 58, 60 and 69 to 72 end about a minute early. Parts of the match are missing from the recordings of
  qualification 26, 59, playoff 1, playoff 2 and playoff 3. In qualification 52 and 55 to 57 the camera moves or the whole field is not in the picture.
  Qualification 2, 3 and 6 have no video. Qualification 14 and 30 have not been processed to the end yet. Qualification 38 and 39 have no approved camera fit
  yet. Scoring attempts are not counted. The score bar stops at the buzzer: in 7 of 74 alliances our total is 6 to 10 below the official one. 69% of the names
  are confirmed. Fuel per robot follows the official ratings (correlation 0.91 over 47 teams), but is lower than them in sum (1,309 against 1,424), and human
  players get 0.6% of the fuel. 9% of the fuel is given to nobody. The picture is small and many recordings are uneven, so fewer scoring attempts are seen. In
  two matches one robot did not play: 10345 (qualification 12) and 9219 (13). In three matches robots may not have played, so their numbers are left out: 9305
  (qualification 7), 9614 (16), 9046 (45) and 8882 (45). Codex looked at pictures of some of its matches, not a person.
- **PNW District Oregon State Fair Event** (Pacific Northwest): 83 of 85 matches. Qualification 11 and 21 have no video. Scoring attempts are not counted. All
  166 alliance totals are exactly the official ones. 82% of the names are confirmed. Fuel per robot follows the official ratings (correlation 0.93 over 35
  teams), but is lower than them in sum (1,243 against 1,495), and human players get 6.3% of the fuel. 11% of the fuel is given to nobody. The reason is the
  picture: the red hub lies at its upper edge, so much of the fuel for red is seen for a moment only. In 15 matches robots may not have played, so their numbers
  are left out: 3673 (qualification 5, 23, 28 and 31), 6465 (6, 18 and 29), 2733 (4 and 64), 9438 (32 and 65), 955 (8), 5920 (29), 9023 (39), 749 (45) and 6845
  (49). Claude looked at pictures of some of its matches, not a person.
- **Heartland Regional** (Kansas): 82 of 84 matches. Qualification 31 and 39 have no approved camera fit yet. The score bar stops at the buzzer: in 25 of 164
  alliances our total is 6 to 16 below the official one. 75% of the names are confirmed. Fuel per robot follows the official ratings (correlation 0.96 over 41
  teams), but is lower than them in sum (1,303 against 1,598), and human players get 16.2% of the fuel. In 13 matches one robot did not play: 1763
  (qualification 5, 10, 28 and 36), 937 (21, 25, 34 and 38), 5013 (8 and 23), 1994 (1), 5189 (26) and 10682 (43). In one match a robot stood out of the main
  camera's sight for all or much of the match, so its numbers are left out: 8825 (qualification 40). Codex looked at pictures of some of its matches, not a
  person.
- **NE District WPI Event** (New England): 91 of 93 matches. In qualification 51 the names or the fuel of robots cannot be told apart. Qualification 56 has no
  video. The score bar stops at the buzzer: in 71 of 182 alliances our total is 6 to 26 below the official one. 87% of the names are confirmed. Fuel per robot
  follows the official ratings (correlation 0.97 over 39 teams), but is lower than them in sum (2,559 against 2,809), and human players get 6.8% of the fuel. In
  eight matches one robot did not play: 1027 (qualification 15, 37 and 42), 8567 (14), 1474 (47), 1768 (73), 10393 (74) and 2262 (playoff 11). Codex looked at
  pictures of some of its matches, not a person.
- **CA District East Bay Event** (California): 87 of 93 matches. Qualification 8, 28, playoff 1 and playoff 2 have no approved camera fit yet. In playoff 7 and
  final 1 the names or the fuel of robots cannot be told apart. The score bar stops at the buzzer: in 52 of 174 alliances our total is 6 to 19 below the
  official one. 66% of the names are confirmed. Fuel per robot follows the official ratings (correlation 0.97 over 39 teams), but is lower than them in sum
  (1,821 against 2,192), and human players get 14.5% of the fuel. In five matches one robot did not play: 10500 (qualification 5 and 13), 5027 (1), 10221 (9)
  and 10372 (11). In eight matches robots may not have played, so their numbers are left out: 5027 (qualification 22, 29 and 34), 11230 (34, 44 and 50), 10221
  (15), 10372 (27) and 2551 (38). Codex looked at pictures of some of its matches, not a person.
- **FIM District West Michigan Event** (Michigan): 93 of 95 matches. Parts of the match are missing from the recording of qualification 7. In qualification 36
  the names or the fuel of robots cannot be told apart. Scoring attempts are not counted. The score bar stops at the buzzer: in 60 of 186 alliances our total is
  6 to 19 below the official one. 93% of the names are confirmed. Fuel per robot follows the official ratings (correlation 0.96 over 40 teams), but is lower
  than them in sum (2,069 against 2,302), and human players get 6.3% of the fuel. In five matches one robot may not have played, so its numbers are left out:
  5470 (qualification 32), 9542 (33), 5927 (39), 244 (49) and 5610 (51). In one match the fuel of two partners cannot be told apart, so it is not given for
  either: 288 and 4680 (qualification 8). Codex looked at pictures of some of its matches, not a person.
- **FMA District Centennial Event** (Mid-Atlantic): 79 of 81 matches. In qualification 10 and 13 the names or the fuel of robots cannot be told apart. Scoring
  attempts are not counted. The score bar stops at the buzzer: in 4 of 158 alliances our total is 6 to 7 below the official one. 84% of the names are confirmed.
  Fuel per robot follows the official ratings (correlation 0.99 over 33 teams), but is lower than them in sum (1,210 against 1,364), and human players get 9.0%
  of the fuel. In six matches one robot may not have played, so its numbers are left out: 10170 (qualification 1, 37 and 42), 11225 (4 and 7) and 10997 (48).
  Codex looked at pictures of some of its matches, not a person.
- **FNC District Elon University Event** (North Carolina): 56 of 73 matches. Qualification 46, 48 to 51, 53 to 55 and 57 have no approved camera fit yet. The
  score bar of playoff 12, playoff 13, final 1 and final 2 could not be read. In qualification 17, 19 and 20 the fuel cannot be split between the robots.
  Qualification 44 has not been processed to the end yet. Scoring attempts are not counted. The score bar stops at the buzzer: in 6 of 112 alliances our total
  is 7 to 9 below the official one. 86% of the names are confirmed. Fuel per robot follows the official ratings (correlation 0.94 over 29 teams), but is lower
  than them in sum (1,029 against 1,161), and human players get 7.1% of the fuel. In nine matches robots may not have played, so their numbers are left out:
  11285 (qualification 13, 16, 28, 32 and 37), 10354 (4, 10 and 14), 10304 (14) and 587 (15). Codex looked at pictures of some of its matches, not a person.
- **FIRST In Texas District Championship - Mercury Division** (Texas): 91 of 105 matches. The score bar of qualification 1, 5, 10, 16, 21, 29 and 87 could not
  be read. Qualification 14, 38, 58, 60, 75 and playoff 13 have no video. In qualification 40 the names or the fuel of robots cannot be told apart. Scoring
  attempts are not counted. The score bar stops at the buzzer: in 42 of 182 alliances our total is 6 to 36 below the official one. 83% of the names are
  confirmed. Fuel per robot follows the official ratings (correlation 0.94 over 45 teams), but is lower than them in sum (3,376 against 3,899), and human
  players get 11.6% of the fuel. In three matches one robot did not play: 9492 (qualification 33), 8088 (36) and 5417 (37). In one match one robot may not have
  played, so its numbers are left out: 10032 (qualification 17). Codex looked at pictures of some of its matches, not a person.
- **NE District Minuteman Event** (New England): 68 of 73 matches. Qualification 54 and final 2 have no approved camera fit yet. Parts of the match are missing
  from the recording of qualification 8. In qualification 12 the names or the fuel of robots cannot be told apart. The score bar of playoff 7 could not be read.
  The score bar stops at the buzzer: in 29 of 136 alliances our total is 6 to 20 below the official one. 84% of the names are confirmed. Fuel per robot follows
  the official ratings (correlation 0.97 over 29 teams), but is lower than them in sum (1,138 against 1,271), and human players get 4.8% of the fuel. In eight
  matches one robot did not play: 1735 (qualification 23, 26 and 30), 1119 (1), 2064 (11), 4169 (28), 3182 (44) and 3623 (playoff 1). In two matches a robot
  stood out of the main camera's sight for all or much of the match, so its numbers are left out: 3467 (qualification 3) and 2064 (7). In one match one robot
  may not have played, so its numbers are left out: 4169 (qualification 31). Codex looked at pictures of some of its matches, not a person.
- **WIN District Seven Rivers Event** (Wisconsin): 46 of 83 matches. Qualification 32, 49 to 68, playoff 4, playoff 6, playoff 13 and final 2 have no approved
  camera fit yet. Playoff 1, playoff 2, playoff 3, playoff 5, playoff 7, playoff 8, playoff 9, playoff 10, playoff 11, playoff 12 and final 1 have no video. In
  qualification 41 the names or the fuel of robots cannot be told apart. Scoring attempts are not counted. The score bar stops at the buzzer: in 21 of 92
  alliances our total is 6 to 13 below the official one. 74% of the names are confirmed. Fuel per robot follows the official ratings (correlation 0.90 over 34
  teams), but is lower than them in sum (1,378 against 1,588), and human players get 9.2% of the fuel. In two matches one robot did not play: 3381
  (qualification 9) and 8024 (23). In four matches a robot stood out of the main camera's sight for all or much of the match, so its numbers are left out: 3381
  (qualification 6 and 14), 2826 (1) and 3418 (21). Codex looked at pictures of some of its matches, not a person.
- **Idaho Regional** (Idaho): 72 of 85 matches. Qualification 1 to 5, 31, 57 to 59, 67, 70 and playoff 1 have no approved camera fit yet. In qualification 15
  the camera moves or the whole field is not in the picture. The score bar stops at the buzzer: in 35 of 144 alliances our total is 6 to 24 below the official
  one. 66% of the names are confirmed. Fuel per robot follows the official ratings (correlation 0.97 over 35 teams), but is lower than them in sum (1,553
  against 1,804), and human players get 12.4% of the fuel. In three matches one robot did not play: 8885 (qualification 10), 4585 (11) and 5515 (56). In six
  matches one robot may not have played, so its numbers are left out: 8885 (qualification 14 and 18), 11025 (60 and 68), 5871 (53) and 3729 (65). Codex looked
  at pictures of some of its matches, not a person.
- **Arizona North Regional** (Arizona): 96 of 98 matches. In qualification 29 the camera moves or the whole field is not in the picture. Qualification 75 has no
  video. All 192 alliance totals are exactly the official ones. 75% of the names are confirmed. Fuel per robot follows the official ratings (correlation 0.93
  over 55 teams), but is lower than them in sum (1,534 against 1,780), and human players get 14.5% of the fuel. In 19 matches robots may not have played, so
  their numbers are left out: 9091 (qualification 1, 21 and 68), 3243 (18 and 62), 9704 (27 and 77), 244 (33 and 39), 698 (4), 6413 (5), 3944 (5), 1212 (8),
  2080 (8), 3424 (10), 996 (11), 6479 (32), 10380 (44), 11176 (52), 60 (54) and 2662 (78). Claude looked at pictures of some of its matches, not a person.
- **PNW District Wilsonville Event** (Pacific Northwest): 76 of 79 matches. In qualification 33 the fuel cannot be split between the robots. Qualification 38
  has no approved camera fit yet. The score bar of playoff 13 could not be read. Scoring attempts are not counted. The score bar stops at the buzzer: in 1 of
  152 alliances our total is 9 to 9 below the official one. 81% of the names are confirmed. Fuel per robot follows the official ratings (correlation 0.97 over
  32 teams), but is lower than them in sum (1,144 against 1,291), and human players get 7.8% of the fuel. In seven matches one robot may not have played, so its
  numbers are left out: 9613 (qualification 8, 31 and 40), 4488 (2), 2898 (19), 9600 (57) and 3673 (64). Claude looked at pictures of some of its matches, not a
  person.
- **FNC District UNC Pembroke Event** (North Carolina): 59 of 81 matches. Qualification 5, 10, 27, 37 and 43 to 45 have no video. In qualification 14, 15, 26,
  47 and 65 the names or the fuel of robots cannot be told apart. The recordings of qualification 28, 49 and 50 run at double speed. Playoff 9, playoff 11 and
  playoff 12 have no approved camera fit yet. Qualification 63 and playoff 6 have not been processed to the end yet. The score bar of qualification 11 and
  playoff 13 could not be read. Scoring attempts are not counted. The score bar stops at the buzzer: in 26 of 118 alliances our total is 6 to 37 below the
  official one. 80% of the names are confirmed. Fuel per robot follows the official ratings (correlation 0.96 over 33 teams), but is lower than them in sum
  (1,079 against 1,317), and human players get 13.4% of the fuel. In eleven matches one robot may not have played, so its numbers are left out: 10583
  (qualification 7, 20, 34 and 62), 3893 (29 and 36), 4816 (40 and 58), 8758 (23), 9789 (32) and 9042 (38). Codex looked at pictures of some of its matches, not
  a person.
- **FCH District Blacksburg VA Event** (Chesapeake): 63 of 76 matches. Qualification 15, 16, 23, 26 to 28, playoff 11, playoff 13, final 1, final 2 and final 3
  have no approved camera fit yet. Qualification 1 has not been processed to the end yet. In qualification 19 the names or the fuel of robots cannot be told
  apart. Scoring attempts are not counted. The score bar stops at the buzzer: in 35 of 126 alliances our total is 6 to 17 below the official one. 80% of the
  names are confirmed. Fuel per robot follows the official ratings (correlation 0.93 over 30 teams), but is lower than them in sum (1,634 against 1,843), and
  human players get 9.4% of the fuel. In four matches one robot did not play: 3258 (qualification 3, 6 and 12) and 6802 (31). Codex looked at pictures of some
  of its matches, not a person.
- **CA District Glendale Event** (California): 82 of 90 matches. The score bar of qualification 1, 2, 4, 6 and 14 could not be read. In qualification 3, playoff
  12 and final 3 the camera moves or the whole field is not in the picture. The score bar stops at the buzzer: in 11 of 164 alliances our total is 6 to 25 below
  the official one. 86% of the names are confirmed. Fuel per robot follows the official ratings (correlation 0.97 over 37 teams), but is lower than them in sum
  (2,168 against 2,352), and human players get 7.7% of the fuel. In five matches one robot did not play: 10166 (qualification 29 and 34), 10147 (12), 9505 (28)
  and 3965 (41). In one match a robot stood out of the main camera's sight for all or much of the match, so its numbers are left out: 9505 (qualification 33).
  In three matches one robot may not have played, so its numbers are left out: 696 (qualification 57), 10147 (59) and 9520 (62). Codex looked at pictures of
  some of its matches, not a person.
- **FIM District Fenton Event** (Michigan): 97 of 99 matches. In qualification 51 and 60 the names or the fuel of robots cannot be told apart. Scoring attempts
  are not counted. The score bar stops at the buzzer: in 47 of 194 alliances our total is 6 to 19 below the official one. 90% of the names are confirmed. Fuel
  per robot follows the official ratings (correlation 0.95 over 42 teams), but is lower than them in sum (1,671 against 1,989), and human players get 13.0% of
  the fuel. In four matches one robot did not play: 6071 (qualification 7 and 19), 4130 (31) and 1322 (77). Codex looked at pictures of some of its matches, not
  a person.
- **FIM District Mason Event** (Michigan): 92 of 95 matches. In qualification 26 and playoff 1 the names or the fuel of robots cannot be told apart. The video
  of qualification 39 shows another play than the official one. Scoring attempts are not counted. The score bar stops at the buzzer: in 31 of 184 alliances our
  total is 6 to 12 below the official one. 90% of the names are confirmed. Fuel per robot follows the official ratings (correlation 0.98 over 40 teams), but is
  lower than them in sum (1,653 against 1,930), and human players get 11.5% of the fuel. In two matches one robot did not play: 5704 (qualification 10) and 9251
  (playoff 3). Codex looked at pictures of some of its matches, not a person.
- **FIM District Woodhaven Event** (Michigan): 92 of 95 matches. In qualification 9, 20 and 40 the names or the fuel of robots cannot be told apart. Scoring
  attempts are not counted. The score bar stops at the buzzer: in 21 of 184 alliances our total is 6 to 25 below the official one. 89% of the names are
  confirmed. Fuel per robot follows the official ratings (correlation 0.97 over 40 teams), but is lower than them in sum (1,484 against 1,748), and human
  players get 13.8% of the fuel. In three matches one robot did not play: 6914 (qualification 3 and 8) and 9572 (54). In eight matches one robot may not have
  played, so its numbers are left out: 1528 (qualification 66, 71 and 78), 6101 (63 and 67), 5263 (1), 5498 (2) and 10606 (73). Codex looked at pictures of some
  of its matches, not a person.
- **FIM District Lakeview Event** (Michigan): 92 of 92 matches. Scoring attempts are not counted. The score bar stops at the buzzer: in 30 of 184 alliances our
  total is 6 to 16 below the official one. 89% of the names are confirmed. Fuel per robot follows the official ratings (correlation 0.98 over 38 teams), but is
  lower than them in sum (1,130 against 1,361), and human players get 13.2% of the fuel. In seven matches one robot may not have played, so its numbers are left
  out: 7911 (qualification 12, 19 and 23), 11407 (2), 9239 (8), 4453 (24) and 5248 (40). Codex looked at pictures of some of its matches, not a person.
- **Las Vegas Regional** (Nevada): 88 of 90 matches. In qualification 48 and 55 the names or the fuel of robots cannot be told apart. The score bar stops at the
  buzzer: in 9 of 176 alliances our total is 6 to 13 below the official one. 73% of the names are confirmed. Fuel per robot follows the official ratings
  (correlation 0.93 over 45 teams), but is lower than them in sum (2,270 against 2,406), and human players get 5.8% of the fuel. In one match a robot stood out
  of the main camera's sight for all or much of the match, so its numbers are left out: 9233 (qualification 23). In six matches one robot may not have played,
  so its numbers are left out: 7425 (qualification 4), 9534 (5), 8229 (11), 11235 (22), 2375 (39) and 9233 (52). Codex looked at pictures of some of its
  matches, not a person.
- **Buckeye Regional** (Ohio): 89 of 92 matches. Qualification 1, 40 and playoff 7 have no approved camera fit yet. The score bar stops at the buzzer: in 50 of
  178 alliances our total is 6 to 28 below the official one. 68% of the names are confirmed. Fuel per robot follows the official ratings (correlation 0.98 over
  41 teams), but is lower than them in sum (1,692 against 1,882), and human players get 6.8% of the fuel. In four matches one robot may not have played, so its
  numbers are left out: 8140 (qualification 12 and 41), 10208 (32) and 8145 (45). Codex looked at pictures of some of its matches, not a person.
- **FIM District Battle Creek Event** (Michigan): 88 of 93 matches. The score bar of playoff 7, playoff 9, playoff 12 and playoff 13 could not be read.
  Qualification 22 has no approved camera fit yet. Scoring attempts are not counted. The score bar stops at the buzzer: in 11 of 176 alliances our total is 6 to
  17 below the official one. 89% of the names are confirmed. Fuel per robot follows the official ratings (correlation 0.99 over 39 teams), but is lower than
  them in sum (1,777 against 2,084), and human players get 13.1% of the fuel. In three matches one robot may not have played, so its numbers are left out: 9205
  (qualification 76 and playoff 4) and 3234 (9). Codex looked at pictures of some of its matches, not a person.
- **FIM District Jackson at Columbia Event** (Michigan): 86 of 89 matches. Playoff 13, final 1 and final 2 have no approved camera fit yet. Scoring attempts are
  not counted. The score bar stops at the buzzer: in 44 of 172 alliances our total is 6 to 32 below the official one. 85% of the names are confirmed. Fuel per
  robot follows the official ratings (correlation 0.96 over 37 teams), but is lower than them in sum (1,692 against 1,902), and human players get 7.6% of the
  fuel. In six matches one robot did not play: 9212 (qualification 6, 13, 17, 25 and 29) and 9210 (11). Codex looked at pictures of some of its matches, not a
  person.
- **FIM District Muskegon Event** (Michigan): 83 of 85 matches. The score bar of qualification 17 stands still or is missing for part of the match. The score
  bar of qualification 19 could not be read. Scoring attempts are not counted. The score bar stops at the buzzer: in 22 of 166 alliances our total is 6 to 15
  below the official one. 84% of the names are confirmed. Fuel per robot follows the official ratings (correlation 0.98 over 35 teams), but is lower than them
  in sum (1,237 against 1,482), and human players get 13.0% of the fuel. In six matches one robot may not have played, so its numbers are left out: 6079
  (qualification 32, 41 and 46), 11522 (9), 10607 (24) and 5470 (47). Codex looked at pictures of some of its matches, not a person.
- **FIM District Milford Event** (Michigan): 82 of 96 matches. Qualification 8, 11 to 13, 30, 32, 49, 51, 52, 57, 74, playoff 3, playoff 4 and playoff 13 have
  no approved camera fit yet. Scoring attempts are not counted. The score bar stops at the buzzer: in 10 of 164 alliances our total is 6 to 13 below the
  official one. 89% of the names are confirmed. Fuel per robot follows the official ratings (correlation 0.96 over 40 teams), but is lower than them in sum
  (1,436 against 1,708), and human players get 12.5% of the fuel. In four matches one robot did not play: 11473 (qualification 6, 63, 68 and 76). Codex looked
  at pictures of some of its matches, not a person.
- **FIM District Livonia Event** (Michigan): 97 of 97 matches. Scoring attempts are not counted. All 194 alliance totals are exactly the official ones. 83% of
  the names are confirmed. Fuel per robot follows the official ratings (correlation 0.97 over 41 teams), but is lower than them in sum (2,424 against 2,628),
  and human players get 7.2% of the fuel. In nine matches one robot may not have played, so its numbers are left out: 5467 (qualification 4 and 58), 6861 (14),
  9751 (16), 11361 (22), 8623 (30), 9205 (49), 830 (52) and 2604 (78). Claude and Codex looked at pictures of some of its matches, not a person.
- **PNW District Auburn Event** (Pacific Northwest): 79 of 87 matches. Qualification 13, 25, 31, 34, 35 and 55 have no approved camera fit yet. In qualification
  32 the fuel cannot be split between the robots. The score bar of qualification 67 stands still or is missing for part of the match. Scoring attempts are not
  counted. The score bar stops at the buzzer: in 49 of 158 alliances our total is 6 to 36 below the official one. 86% of the names are confirmed. Fuel per robot
  follows the official ratings (correlation 0.96 over 36 teams), but is lower than them in sum (2,001 against 2,245), and human players get 7.4% of the fuel. In
  ten matches one robot did not play: 2906 (qualification 5, 10, 18 and 23), 2927 (38 and 47), 5295 (4), 8302 (21), 3219 (52) and 3786 (58). In two matches a
  robot stood out of the main camera's sight for all or much of the match, so its numbers are left out: 3876 (qualification 49) and 2929 (50). In one match one
  robot may not have played, so its numbers are left out: 8303 (qualification 45). Codex looked at pictures of some of its matches, not a person.
- **PNW District Glacier Peak Event** (Pacific Northwest): 73 of 76 matches. The score bar of qualification 36 and playoff 8 could not be read. In qualification
  3 the camera moves or the whole field is not in the picture. Scoring attempts are not counted. The score bar stops at the buzzer: in 2 of 146 alliances our
  total is 7 to 13 below the official one. 80% of the names are confirmed. Fuel per robot follows the official ratings (correlation 0.94 over 30 teams), but is
  lower than them in sum (991 against 1,124), and human players get 6.3% of the fuel. In three matches robots did not play: 4131 (qualification 1), 1294 (1),
  1899 (27) and 3826 (40). In three matches one robot may not have played, so its numbers are left out: 4173 (qualification 2), 2980 (4) and 1899 (32). Codex
  looked at pictures of some of its matches, not a person.
- **FMA District Seneca Event** (Mid-Atlantic): 79 of 79 matches. Scoring attempts are not counted. The score bar stops at the buzzer: in 18 of 158 alliances
  our total is 7 to 16 below the official one. 86% of the names are confirmed. Fuel per robot follows the official ratings (correlation 0.96 over 32 teams), but
  is lower than them in sum (953 against 1,096), and human players get 9.1% of the fuel. In 14 matches one robot may not have played, so its numbers are left
  out: 4637 (qualification 3, 9, 29, 39, 48 and 55), 11104 (5, 8 and 12), 1923 (40 and 43), 1712 (36), 2722 (playoff 4) and 1640 (playoff 12). Codex looked at
  pictures of some of its matches, not a person.
- **FMA District Bensalem Event** (Mid-Atlantic): 54 of 84 matches. The score bar of playoff 1, playoff 2, playoff 3, playoff 4, playoff 5, playoff 6, playoff
  7, playoff 8, playoff 9, playoff 10, playoff 11, playoff 12, playoff 13, final 1, final 2 and final 3 could not be read. Qualification 43 and 56 to 68 have no
  approved camera fit yet. Scoring attempts are not counted. The score bar stops at the buzzer: in 7 of 108 alliances our total is 6 to 16 below the official
  one. 83% of the names are confirmed. Fuel per robot follows the official ratings (correlation 0.95 over 34 teams), but is lower than them in sum (1,318
  against 1,579), and human players get 16.0% of the fuel. In seven matches one robot may not have played, so its numbers are left out: 4637 (qualification 28
  and 48), 10143 (4), 7587 (21), 10584 (29), 8704 (36) and 1257 (42). In two matches the fuel of a robot is not given, because its scoring attempts could not be
  counted for it: 7414 (qualification 9) and 427 (18). Codex looked at pictures of some of its matches, not a person.
- **FIT District Farmersville Event** (Texas): 74 of 77 matches. The score bar of qualification 5, 7 and playoff 6 could not be read. Scoring attempts are not
  counted. The score bar stops at the buzzer: in 49 of 148 alliances our total is 6 to 25 below the official one. 91% of the names are confirmed. Fuel per robot
  follows the official ratings (correlation 0.98 over 31 teams), but is lower than them in sum (1,721 against 1,965), and human players get 9.1% of the fuel. In
  ten matches one robot did not play: 7091 (qualification 26, 30, 35 and 43), 8749 (1), 9492 (4), 8408 (14), 8816 (29), 3005 (45) and 5411 (final 1). In four
  matches robots may not have played, so their numbers are left out: 7091 (qualification 8, 12 and 19), 5411 (3), 8816 (3) and 9289 (12). Codex looked at
  pictures of some of its matches, not a person.
- **FIT District Waco Event** (Texas): 56 of 65 matches. Qualification 1, 3, 4, 7, 8 and 31 have no approved camera fit yet. The score bar of qualification 2
  and 5 could not be read. Qualification 47 has no video. Scoring attempts are not counted. The score bar stops at the buzzer: in 21 of 112 alliances our total
  is 6 to 17 below the official one. 52% of the names are confirmed. Fuel per robot follows the official ratings (correlation 0.95 over 25 teams), but is lower
  than them in sum (783 against 1,021), and human players get 19.8% of the fuel. In one match one robot did not play: 3282 (qualification 46). In three matches
  a robot stood out of the main camera's sight for all or much of the match, so its numbers are left out: 3282 (qualification 9), 11200 (17) and 5613 (41). In
  six matches robots may not have played, so their numbers are left out: 5682 (qualification 13 and 34), 5866 (27 and 37), 11200 (34 and 39), 5417 (27) and 3282
  (49). In one match the fuel of a robot is not given, because its scoring attempts could not be counted for it: 11200 (playoff 7). Codex looked at pictures of
  some of its matches, not a person.
- **FIT District Space City @ League City Event #1** (Texas): 53 of 79 matches. Qualification 3, 5, 8, 12, 14, 17, 18, 20, 23 to 26, 35, 41, 58, playoff 3,
  playoff 4, playoff 5, playoff 6, playoff 9, playoff 13 and final 2 have no approved camera fit yet. The score bar of qualification 49, playoff 8 and playoff
  12 stands still or is missing for part of the match. In playoff 1 the fuel cannot be split between the robots. Scoring attempts are not counted. The score bar
  stops at the buzzer: in 15 of 106 alliances our total is 6 to 32 below the official one. 56% of the names are confirmed. Fuel per robot follows the official
  ratings (correlation 0.96 over 32 teams), but is lower than them in sum (1,126 against 1,308), and human players get 11.4% of the fuel. In three matches one
  robot did not play: 7115 (qualification 7), 6645 (13) and 9307 (19). In twelve matches robots may not have played, so their numbers are left out: 5923
  (qualification 21, 29 and 40), 8177 (2 and 6), 7115 (4 and 11), 7312 (11), 9307 (15), 3847 (15), 5261 (28), 9478 (38), 5431 (42) and 5414 (59). Codex looked
  at pictures of some of its matches, not a person.
- **FIT District Manor Event** (Texas): 48 of 69 matches. The score bar of qualification 1 to 5, 7 to 9 and 18 could not be read. Qualification 6, 10, 12 to 17
  and final 1 have no approved camera fit yet. Qualification 32 to 34 have no video. Scoring attempts are not counted. The score bar stops at the buzzer: in 30
  of 96 alliances our total is 6 to 18 below the official one. 66% of the names are confirmed. Fuel per robot follows the official ratings (correlation 0.93
  over 27 teams), but is lower than them in sum (1,102 against 1,459), and human players get 21.7% of the fuel. In two matches one robot did not play: 11224
  (qualification 19) and 7088 (49). In two matches a robot stood out of the main camera's sight for all or much of the match, so its numbers are left out: 4076
  (qualification 52) and 2789 (playoff 9). In two matches one robot may not have played, so its numbers are left out: 6901 (qualification 20) and 10913 (24).
  Codex looked at pictures of some of its matches, not a person.
- **FNC District Wake County Event #2** (North Carolina): 62 of 73 matches. The recordings of qualification 44, 45, 48 and playoff 7 run at double speed.
  Qualification 13, playoff 6 and playoff 11 have no approved camera fit yet. The score bar of qualification 4 and 14 could not be read. Qualification 19 and 38
  have no video. Scoring attempts are not counted. The score bar stops at the buzzer: in 17 of 124 alliances our total is 6 to 28 below the official one. 78% of
  the names are confirmed. Fuel per robot follows the official ratings (correlation 0.98 over 29 teams), but is lower than them in sum (825 against 1,010), and
  human players get 10.3% of the fuel. In 21 matches robots may not have played, so their numbers are left out: 3893 (qualification 11, 16, 27, 30, 35, 41, 47,
  50 and 54), 7443 (2, 25, 34, 37, 43, 46, 49 and 54), 8746 (28 and 31), 10077 (53 and 56), 9296 (16), 5511 (22), 10121 (25) and 10072 (53). Codex looked at
  pictures of some of its matches, not a person.
- **FCH District Severn MD Event** (Chesapeake): 50 of 85 matches. Qualification 51 to 70, playoff 1, playoff 2, playoff 3, playoff 4, playoff 5, playoff 6,
  playoff 7, playoff 8, playoff 9, playoff 10, playoff 12, playoff 13, final 1 and final 2 have no approved camera fit yet. Playoff 11 has no video. Scoring
  attempts are not counted. The score bar stops at the buzzer: in 16 of 100 alliances our total is 6 to 20 below the official one. 79% of the names are
  confirmed. Fuel per robot follows the official ratings (correlation 0.96 over 35 teams), but is lower than them in sum (1,491 against 1,633), and human
  players get 1.0% of the fuel. In ten matches one robot did not play: 1915 (qualification 11, 14, 38 and 45), 2963 (27, 31 and 43), 11211 (10), 7770 (35) and
  2914 (37). In three matches a robot stood out of the main camera's sight for all or much of the match, so its numbers are left out: 1915 (qualification 31),
  2534 (46) and 1111 (47). In three matches one robot may not have played, so its numbers are left out: 7770 (qualification 44 and 48) and 11211 (4). Codex
  looked at pictures of some of its matches, not a person.
- **FCH District Pasadena MD Event** (Chesapeake): 44 of 83 matches. The score bar of qualification 2 to 4, 10, 48 to 54, 56 to 64, 66 to 68, playoff 1, playoff
  2, playoff 4, playoff 5, playoff 6, playoff 7, playoff 8, playoff 9, playoff 10, playoff 11, playoff 12, playoff 13, final 1 and final 2 could not be read.
  Qualification 8 and playoff 3 have no approved camera fit yet. Scoring attempts are not counted. The score bar stops at the buzzer: in 10 of 88 alliances our
  total is 6 to 11 below the official one. 72% of the names are confirmed. Fuel per robot follows the official ratings (correlation 0.94 over 34 teams), but is
  lower than them in sum (1,116 against 1,274), and human players get 11.3% of the fuel. In six matches one robot did not play: 5841 (qualification 6 and 25),
  1111 (5), 4505 (14), 4821 (18) and 8726 (23). In two matches a robot stood out of the main camera's sight for all or much of the match, so its numbers are
  left out: 5841 (qualification 41 and 55). In one match one robot may not have played, so its numbers are left out: 5841 (qualification 9). In one match the
  fuel of a robot is not given, because its scoring attempts could not be counted for it: 2849 (qualification 38). Codex looked at pictures of some of its
  matches, not a person.
- **FCH District Chesapeake VA Event** (Chesapeake): 43 of 75 matches. Qualification 44 to 60, playoff 1, playoff 2, playoff 3, playoff 4, playoff 5, playoff 6,
  playoff 7, playoff 8, playoff 9, playoff 10, playoff 11, playoff 12, playoff 13, final 1 and final 2 have no approved camera fit yet. Scoring attempts are not
  counted. The score bar stops at the buzzer: in 15 of 86 alliances our total is 6 to 15 below the official one. 68% of the names are confirmed. Fuel per robot
  follows the official ratings (correlation 0.93 over 30 teams), but is lower than them in sum (1,195 against 1,316), and human players get 3.9% of the fuel. In
  two matches one robot did not play: 9214 (qualification 18) and 1793 (22). In one match one robot may not have played, so its numbers are left out: 9214
  (qualification 24). Codex looked at pictures of some of its matches, not a person.
- **FSC District Richland Event** (South Carolina): 46 of 68 matches. The score bar of qualification 1 to 7, 23, 31 and playoff 13 could not be read.
  Qualification 20, 36, final 1, final 2 and final 3 have no approved camera fit yet. Qualification 29, 34 and 35 have not been processed to the end yet. Parts
  of the match are missing from the recordings of qualification 19 and 37. Qualification 28 and 33 have no video. Scoring attempts are not counted. The score
  bar stops at the buzzer: in 5 of 92 alliances our total is 6 to 8 below the official one. 72% of the names are confirmed. Fuel per robot follows the official
  ratings (correlation 0.91 over 26 teams), but is lower than them in sum (401 against 582), and human players get 23.6% of the fuel. In seven matches robots
  may not have played, so their numbers are left out: 11368 (qualification 10, 15 and 18), 11475 (10, 15 and 24), 6004 (13 and 17) and 1102 (30). Codex looked
  at pictures of some of its matches, not a person.
- **NE District Pine Tree Event** (New England): 27 of 55 matches. Qualification 33 to 40, playoff 1, playoff 2, playoff 3, playoff 4, playoff 7, playoff 8,
  playoff 9, playoff 10, playoff 11, playoff 12, playoff 13, final 1 and final 2 have no approved camera fit yet. The score bar of qualification 1 to 3, 13 and
  29 could not be read. Playoff 5 and playoff 6 have not been processed to the end yet. The score bar stops at the buzzer: in 12 of 54 alliances our total is 8
  to 21 below the official one. 70% of the names are confirmed. Fuel per robot follows the official ratings (correlation 0.96 over 20 teams), but is lower than
  them in sum (989 against 1,091), and human players get 8.7% of the fuel. In two matches one robot did not play: 7907 (qualification 15) and 6691 (16). In one
  match one robot may not have played, so its numbers are left out: 6691 (qualification 22). Codex looked at pictures of some of its matches, not a person.
- **Greater Kansas City Regional** (Missouri): 89 of 91 matches. In qualification 15 the camera moves or the whole field is not in the picture. Qualification 69
  has not been processed to the end yet. All 178 alliance totals are exactly the official ones. 77% of the names are confirmed. Fuel per robot follows the
  official ratings (correlation 0.97 over 41 teams), but is lower than them in sum (2,273 against 2,474), and human players get 8.7% of the fuel. In six matches
  one robot may not have played, so its numbers are left out: 2410 (qualification 20), 7064 (30), 9570 (35), 5098 (55), 3184 (58) and 1827 (68). Claude and
  Gemini looked at pictures of some of its matches, not a person.
- **FMA District Robbinsville Event** (Mid-Atlantic): 72 of 73 matches. In playoff 9 the camera moves or the whole field is not in the picture. Scoring attempts
  are not counted. All 144 alliance totals are exactly the official ones. 69% of the names are confirmed. Fuel per robot follows the official ratings
  (correlation 0.96 over 29 teams), but is lower than them in sum (673 against 805), and human players get 12.8% of the fuel. In seven matches one robot may not
  have played, so its numbers are left out: 5624 (qualification 2 and 45), 1647 (8), 9015 (13), 3340 (49), 7110 (51) and 752 (55). Claude and Gemini looked at
  pictures of some of its matches, not a person.
- **New York City Regional** (New York): 83 of 83 matches. All 166 alliance totals are exactly the official ones. 66% of the names are confirmed. Fuel per
  robot follows the official ratings (correlation 0.98 over 51 teams), but is lower than them in sum (1,886 against 2,283), and human players get 15.2% of the
  fuel. In six matches one robot may not have played, so its numbers are left out: 6024 (qualification 40 and 46), 6969 (3), 10452 (11), 9295 (31) and 9509
  (66). Claude and Gemini looked at pictures of some of its matches, not a person.
- **Miami Valley Regional** (Ohio): 91 of 91 matches. The score bar stops at the buzzer: in 2 of 182 alliances our total is 9 to 11 below the official one. 70%
  of the names are confirmed. Fuel per robot follows the official ratings (correlation 0.94 over 50 teams), but is lower than them in sum (3,220 against 3,566),
  and human players get 9.0% of the fuel. In three matches one robot may not have played, so its numbers are left out: 9139 (qualification 5), 10207 (31) and
  9152 (42). Claude and Gemini looked at pictures of some of its matches, not a person.
- **FIT District Houston Event** (Texas): 70 of 75 matches. Qualification 46 to 49 have no video. Qualification 17 has no approved camera fit yet. The score bar
  stops at the buzzer: in 2 of 140 alliances our total is 7 to 11 below the official one. 64% of the names are confirmed. Fuel per robot follows the official
  ratings (correlation 0.94 over 30 teams), but is lower than them in sum (648 against 923), and human players get 28.0% of the fuel. In three matches one robot
  may not have played, so its numbers are left out: 5261 (qualification 33), 6645 (38) and 5923 (56). Claude and Gemini looked at pictures of some of its
  matches, not a person.
- **Başkent Regional** (Türkiye): 72 of 76 matches. Qualification 12 and 44 have no video. The recording of qualification 8 shows no score bar. Qualification 40
  has no approved camera fit yet. The score bar stops at the buzzer: in 3 of 144 alliances our total is 6 to 18 below the official one. 87% of the names are
  confirmed. Fuel per robot follows the official ratings (correlation 0.98 over 33 teams), but is lower than them in sum (1,354 against 1,449), and human
  players get 5.2% of the fuel. In ten matches robots may not have played, so their numbers are left out: 9247 (qualification 3, 16, 32 and 38), 6874 (24, 29
  and 37), 11022 (1 and 23), 11300 (3), 10940 (4), 10472 (23) and 11099 (24). Claude and Gemini looked at pictures of some of its matches, not a person.
- **NE District Waterbury Event** (New England) includes 79 of 79 matches. The software mistook referees’ tablets for robots. In qualification 37 it credited team 999 with one fuel while following a tablet.
  The software confirmed 69% of named time. Scoring attempts are not counted.
- **FIRST North Carolina State Championship** (North Carolina) includes 91 of 115 matches. Ten recordings run at double speed. Playoff 9 (sf9m1) was played again. The recording shows 477 red and 229 blue fuel, against the official 530 and 317. All eleven are left out.
  The software confirmed 85% of named time. Scoring attempts are not counted.
- **FIM District LSSU Event** (Michigan) includes 84 of 97 matches. Five matches lacked a camera fit before processing. The camera check ruled out eight more matches, qualifications 4, 11, 12, 26, 52, 79 and 80 and playoff 7 (sf7m1).
  The software confirmed 89% of named time. Scoring attempts are not counted.
- **FIM District Traverse City Event** (Michigan) includes 84 of 91 matches. Captions cover the near rail. In qualification 64 the track for 9771 followed someone beside the field for two seconds without gaining fuel.
  The software confirmed 83% of named time. Scoring attempts are not counted.
- **CA District Los Angeles Event** (California) includes 73 of 92 matches. Qualifications 1 to 15 use a different camera. Playoff 11 (sf11m1) is left out because 7042 was credited with 21 autonomous fuel while it stayed by the rail. Its credit rose from 12 to 21 while 3476 and 9408 were sending fuel toward the hub. The human player also threw fuel. The split is unclear.
  The software confirmed 82% of named time. Scoring attempts are not counted.
- **WIN District Mukwonago Event** (Wisconsin) includes 88 of 88 matches. In qualification 39 the software could not assign 40 of the red alliance’s 67 autonomous fuel to a robot or the human player.
  The software confirmed 71% of named time. Scoring attempts are not counted.
- **FIRST Wisconsin State Championship** (Wisconsin) includes 68 of 87 matches. In qualifications 29 and 54 the software read a wrong team number during a colour change but kept the robot on the right alliance.
  The software confirmed 52% of named time. Scoring attempts are not counted.
- **FMA District Montgomery Event** (Mid-Atlantic) includes 82 of 83 matches. Final 2 (f1m2) is left out. The track for 5407 stayed on scoring equipment and received credit for 26 fuel scored by 3637.
  The software confirmed 59% of named time. Scoring attempts are not counted.
- **NE District Western NE Event** (New England): 83 of 91 matches. Qualification 4, 10, 28 and 64 are left out because the camera moves within the match, 23
  and 38 and playoff 4 because two robots of an alliance could not be told apart for part of the match, and playoff 9 because its picture is not usable. 13
  seconds of the recording are missing in qualification 47. Robots near the rail and behind the hubs are often out of sight. Scoring attempts are not counted.
  The score bar stops at the buzzer: in 29 of 166 alliances our total is 6 to 14 below the official one. 73% of the names are confirmed. Fuel per robot follows
  the official ratings (correlation 0.97 over 38 teams), but is lower than them in sum (1,468 against 1,648), and human players get 8.3% of the fuel. In two
  matches a robot stood out of the main camera's sight for all or much of the match, so its numbers are left out: 1991 (qualification 16 and 68). In five
  matches one robot may not have played, so its numbers are left out: 1027 (qualification 2), 9710 (3), 8567 (68), 10945 (71) and 6346 (73). This was checked by
  Claude, not by a person.
- **FIM District Midland Event** (Michigan): 79 of 93 matches. Qualification 1 to 11 are missing because small extra pictures cover the corners of the field
  picture. Qualification 16 and 26 are left out because names were swapped for part of the match, and 24 because one robot was in sight for too little of it.
  Scoring attempts are not counted. The score bar stops at the buzzer: in 11 of 158 alliances our total is 6 to 14 below the official one. 91% of the names are
  confirmed. Fuel per robot follows the official ratings (correlation 0.94 over 39 teams), but is lower than them in sum (1,119 against 1,399), and human
  players get 17.8% of the fuel. In four matches one robot did not play: 9662 (qualification 19), 9731 (31), 9238 (42) and 8873 (68). In two matches one robot
  may not have played, so its numbers are left out: 9662 (qualification 13) and 9238 (74). This was checked by Claude, not by a person.
- **Regional Monterrey** (Mexico): 50 of 87 matches. It is the first event from Mexico. Qualification 1 to 24 are missing because the broadcast gave no steady
  field picture. Qualification 31, 37 and 38 are left out because the camera zooms, 32 because the score bar came late, 39 and 55 because the field is not shown
  in the first seconds, 53 and 54 because a black block covers the blue end of the field, and playoff 9 because two robots of an alliance could not be told
  apart for part of the match. Qualification 43, 49, 52 and 56 are not processed yet or have no approved camera fit. Scoring attempts are not counted. The score
  bar stops at the buzzer: in 20 of 100 alliances our total is 6 to 17 below the official one. 86% of the names are confirmed. Fuel per robot follows the
  official ratings (correlation 0.95 over 43 teams), but is lower than them in sum (1,328 against 1,587), and human players get 9.4% of the fuel. In five
  matches robots did not play: 6170 (qualification 27), 3354 (34), 6832 (44), 4723 (44), 6606 (46) and 7421 (playoff 11). This was checked by Claude, not by a
  person.
- **Iowa Regional** (Iowa): 77 of 87 matches, the first event from Iowa. Qualification 5, 20, 37, 62 and 67, playoff 11 and finals 1 and 3 are filmed from the
  stands without the score bar, playoff 1 skips 49 seconds, and in qualification 65 names were swapped for part of the match, so these ten are left out. Short
  pieces of the recording are missing in qualification 14, 27, 28 and 46. When robots overlap near a hub, scoring can be credited to the wrong partner. All 154
  alliance totals are the official ones, but for one that is 2 lower. 75% of the names are confirmed. Fuel per robot follows the official ratings (correlation
  0.95 over 53 teams), but is lower than them in sum (2,453 against 2,666), and human players get 8.7% of the fuel. In four matches a robot stood out of the
  main camera's sight for all or much of the match, so its numbers are left out: 9061 (qualification 18), 5935 (22), 8766 (57) and 7531 (64). In three matches
  one robot may not have played, so its numbers are left out: 5041 (qualification 21), 4260 (24) and 11241 (40). This was checked by Claude, not by a person.
- **FIRST Long Island Regional** (New York): 85 of 87 matches. Qualification matches 1 to 28 have fuel estimates but no scoring attempts, because the broadcast
  had no side views. Playoff matches 2 and 4 are omitted. The first 16 seconds of final 1 are missing from the tracking. When robots overlap near a hub, scoring
  can be credited to the wrong team. In five matches the fuel of two partners cannot be told apart, so it is not given for either: 2872 and 329 (qualification
  3), 358 and 5736 (20), 2872 and 533 (25), 2869 and 5736 (26) and 7673 and 8267 (62). 25 matches show no starting places. All 170 alliance totals are exactly
  the official ones. 67% of the names are confirmed. Fuel per robot follows the official ratings (correlation 0.95 over 48 teams), and human players get 6.1% of
  the fuel. In two matches one robot did not play: 2869 (qualification 34 and 70). In four matches a robot stood out of the main camera's sight for all or much
  of the match, so its numbers are left out: 4458 (qualification 34), 3624 (59), 5016 (playoff 1) and 7673 (final 2). This was checked by Claude, not by a
  person. Its fuel was divided again with the start limit; this changed 51 matches.
- **Smoky Mountains Regional** (Tennessee): 92 of 93 matches. It is the first event from Tennessee. Qualification 68 is left out because the camera was still
  being turned and zoomed when the match began. The score bar stops at the buzzer: in 28 of 184 alliances our total is 6 to 19 below the official one. 92% of
  the names are confirmed. Fuel per robot follows the official ratings (correlation 0.97 over 46 teams), but is lower than them in sum (1,474 against 1,719),
  and human players get 11.8% of the fuel. In 13 matches one robot did not play: 7428 (qualification 1, 18, 28, 36 and 60), 547 (14), 3959 (15), 4265 (22), 1038
  (26), 7917 (27), 7525 (35), 11337 (57) and 9152 (70). In three matches a robot stood out of the main camera's sight for all or much of the match, so its
  numbers are left out: 3821 (qualification 2 and 28) and 547 (6). This was checked by Claude, not by a person.
- **Finger Lakes Regional** (New York): 92 of 99 matches. In qualification 12, 34 and 56 the main camera shows the roof and the stands instead of the field, in
  44, 45 and 61 the picture stands still again and again, and 54 has no video, so these seven are left out. The broadcast skips most of auto in qualification
  53, so robots' totals are not given there. The near corners lie outside the picture. The score bar stops at the buzzer: in 29 of 184 alliances our total is 6
  to 17 below the official one. 74% of the names are confirmed. Fuel per robot follows the official ratings (correlation 0.92 over 55 teams), but is lower than
  them in sum (2,144 against 2,407), and human players get 8.7% of the fuel. In seven matches robots did not play: 20 (qualification 5 and 21), 7030 (21 and
  47), 7903 (3), 1450 (7), 191 (25) and 3799 (36). In three matches a robot stood out of the main camera's sight for all or much of the match, so its numbers
  are left out: 578 (qualification 39), 4458 (49) and 1450 (79). This was checked by Claude, not by a person.
- **NE District Greater Boston Event** (New England): all 90 matches. The far corners of both alliance zones lie outside the picture. In 62 matches the camera
  was still being aimed for up to a second after the start. The score bar stops at the buzzer: in 74 of 180 alliances our total is 6 to 37 below the official
  one. 92% of the names are confirmed. Fuel per robot follows the official ratings (correlation 0.96 over 37 teams), but is lower than them in sum (2,530
  against 2,726), and human players get 0.9% of the fuel. In six matches one robot did not play: 5962 (qualification 11, 53 and 65), 3958 (35 and 61) and 8023
  (17). In qualification 45 two robots, 5459 and 5735, stood out of the main camera's sight for much of the match, so their numbers are left out. In
  qualification 74 the autonomous fuel of 125 and 5962 cannot be shared between them, so their fuel is not given. The fuel of 125 in qualification 1 and 49 and
  of 2713 in 13 is not given either, because much of their autonomous fuel could not be counted for them. This was checked by Claude, not by a person.
- **Pikes Peak Regional** (Colorado): 80 of 82 matches. It is the first event from Colorado. The score bar of qualification 30 and 31 could not be read, so they
  are left out. The alliance walls and near corners are partly outside the picture. The score bar stops at the buzzer: in 33 of 160 alliances our total is 6 to
  25 below the official one. 82% of the names are confirmed. Fuel per robot follows the official ratings (correlation 0.97 over 33 teams), but is lower than
  them in sum (1,693 against 1,805), and human players get 4.8% of the fuel. In 15 matches robots did not play: 2945 (qualification 3, 10 and 21), 3648 (15, 23
  and 36), 9501 (3 and playoff 1), 3807 (7 and 12), 5493 (45 and 51), 8334 (6), 4550 (37), 1339 (63) and 3288 (66). In two matches a robot stood out of the main
  camera's sight for all or much of the match, so its numbers are left out: 9501 (qualification 34) and 10333 (37). This was checked by Claude, not by a person.
- **CA District Silicon Valley Event** (California): 83 of 89 matches. Left out are qualification 15, 28 and 31, in which the camera turns, 40, in which names
  were swapped for part of the match, and 5 and 51, which have no video. Both ends of the field are cut off, and the framing changes from match to match. The
  score bar stops at the buzzer: in 47 of 166 alliances our total is 6 to 21 below the official one. 76% of the names are confirmed. Fuel per robot follows the
  official ratings (correlation 0.98 over 37 teams), but is lower than them in sum (1,956 against 2,153), and human players get 3.8% of the fuel. In 20 matches
  robots did not play: 7607 (qualification 20, 25, 33, 39, 45 and 54), 10372 (6, 11, 17, 21 and 66), 6822 (16, 38 and 62), 2813 (22 and 26), 6814 (34 and 39),
  5499 (2), 100 (8), 1868 (14) and 1967 (33). In three matches a robot stood out of the main camera's sight for all or much of the match, so its numbers are
  left out: 6059 (qualification 26 and 39) and 5499 (playoff 12). In qualification 16 the fuel of 254 is not given, because most of its autonomous fuel could
  not be counted for it. This was checked by Claude, not by a person.
- **WIN District Lakeland Event** (Wisconsin): 80 of 81 matches. It is the first event from Wisconsin. Qualification 18 has no video. Scoring attempts are not
  counted, because the views below the main picture are not used. The score bar stops at the buzzer: in 26 of 160 alliances our total is 6 to 20 below the
  official one. 78% of the names are confirmed. Fuel per robot follows the official ratings (correlation 0.96 over 33 teams), but is lower than them in sum
  (1,057 against 1,241), and human players get 13.9% of the fuel. In two matches one robot did not play: 6381 (qualification 13) and 2077 (28). In four matches
  a robot stood out of the main camera's sight for all or much of the match, so its numbers are left out: 3197 (qualification 10 and 13), 537 (10), 8701 (11)
  and 2077 (35). This was checked by Claude, not by a person.
- **FIN District Columbus Event** (Indiana): 86 of 89 matches. Qualification 2 and 62 are left out because names were swapped for part of the match, and 31 has
  no video. In qualification 28, 32 and 39 the broadcast shows something other than the usual field picture for a moment, and the video of 42 loses the last
  five seconds or so. Scoring attempts are not counted, because the views below the main picture are not used. The score bar stops at the buzzer: in 25 of 172
  alliances our total is 6 to 20 below the official one. 84% of the names are confirmed. Fuel per robot follows the official ratings (correlation 0.95 over 37
  teams), but is lower than them in sum (1,217 against 1,412), and human players get 10.5% of the fuel. In two matches one robot did not play: 3559
  (qualification 4) and 9071 (5). In two matches a robot stood out of the main camera's sight for all or much of the match, so its numbers are left out: 6956
  (qualification 14) and 9790 (26). This was checked by Claude, not by a person.
- **FIM District Kearsley Event** (Michigan): 87 of 97 matches. Qualification 1, 2, 56, 79, 80 and 82 and playoff 4 have no approved camera fit yet.
  Qualification 8, 36 and 77 are left out because robots carried a wrong name for part of the match. The video of qualification 59 misses about 16 seconds near
  the end. The broadcast has one camera, so scoring attempts are not counted. The score bar stops at the buzzer: in 25 of 174 alliances our total is 6 to 16
  below the official one. 91% of the names are confirmed. Fuel per robot follows the official ratings (correlation 0.97 over 41 teams), but is lower than them
  in sum (1,396 against 1,637), and human players get 10.5% of the fuel. In three matches one robot did not play: 9697 (qualification 4), 11527 (12) and 5150
  (53). In one match a robot stood out of the main camera's sight for all or much of the match, so its numbers are left out: 10547 (qualification 13). This was
  checked by Claude, not by a person.
- **FIM District Saline Event** (Michigan): 84 of 93 matches. Qualification 2, 57 to 62 and 64 are left out because the camera's position could not be worked
  out, and playoff 5 because the camera moved during the match. Scoring attempts are not counted, because the views below the main picture are not used. The
  score bar stops at the buzzer: in 25 of 168 alliances our total is 6 to 29 below the official one. 91% of the names are confirmed. Fuel per robot follows the
  official ratings (correlation 0.95 over 39 teams), but is lower than them in sum (1,457 against 1,775), and human players get 14.1% of the fuel. In seven
  matches one robot did not play: 8899 (qualification 3, 9 and 18), 9727 (4, 10 and 14) and 7660 (36). This was checked by Claude, not by a person.
- **FIM District Wayne State Event** (Michigan): 93 of 95 matches. Qualification 6 is left out because the robots could not be followed reliably, and playoff 6
  because the camera shows only the middle of the field. Human players scored nearly a third of the fuel here. Scoring attempts are not counted, because the
  views below the main picture are not used. The score bar stops at the buzzer: in 8 of 186 alliances our total is 6 to 16 below the official one. 86% of the
  names are confirmed. Fuel per robot follows the official ratings (correlation 0.94 over 40 teams), but is lower than them in sum (442 against 692), and human
  players get 30.7% of the fuel. In eleven matches robots did not play: 5642 (qualification 4, 39 and 43), 7145 (4 and 9), 5225 (10 and 14), 6099 (44 and 53),
  6532 (19), 4854 (43), 5197 (46) and 8899 (61). In one match a robot stood out of the main camera's sight for all or much of the match, so its numbers are left
  out: 5197 (qualification 8). This was checked by Claude, not by a person.
- **FIM District Mt Pleasant Event** (Michigan): 94 of 95 matches. Qualification 2 is left out because the robots could not be followed reliably. The video of
  qualification 51 skips about 6 seconds of the driver-controlled period. The broadcast has one camera, so scoring attempts are not counted. The score bar stops
  at the buzzer: in 20 of 188 alliances our total is 6 to 12 below the official one. 92% of the names are confirmed. Fuel per robot follows the official ratings
  (correlation 0.95 over 40 teams), but is lower than them in sum (1,015 against 1,330), and human players get 20.3% of the fuel. In three matches one robot did
  not play: 9594 (qualification 4), 4422 (39) and 6071 (61). This was checked by Claude, not by a person.
- **FIM District Ferris State Event** (Michigan): 93 of 97 matches; qualifications 41, 43, 80 and 81 are left out. Two pipeline versions of 28 Dec 2026 made the
  files: 7c7300c0 found the robots in 84 matches, c91d1441 in the last nine, and c91d1441 did everything after that for all 93. 90% of the names are confirmed. All
  186 alliance totals are exactly the official ones. Fuel per robot follows the official ratings (correlation 0.97 over 41 teams), but is lower than them in sum
  (1,300 against 1,573), and human players get 15.1% of the fuel. Scoring attempts are not counted: this broadcast arranges the picture differently from the usual
  one, and the counter can't work with it yet. The start of qualification 42 (autonomous and the transition period, the first 41 seconds) and the autonomous of
  qualification 82 are not shown in the video, so robots' fuel is not shown for these two. Qualifications 30, 31 and 42 have short gaps of 3 to 7 seconds. In three
  matches one robot did not play: 7810 (qualification 21), 7911 (22) and 6077 (29). In qualification 7, 5162 stood out of the main camera's sight, so its numbers are
  left out. In final 2, 6100 tipped on end at the far guardrail about 50 seconds in and stayed there. This was judged by Claude agents; no person confirmed it.
- **St. Louis Regional** (Missouri): 83 of 84 matches, the first event from Missouri. Qualification 2 is left out, because the broadcast changes its
  layout during the match. The files were made with the pipeline version of 28 Dec 2026 (7c7300c0). 83% of the names are confirmed. 164 of 166 alliance totals are
  exactly the official ones; the other two are those of qualification 51, where the score bar's last count was 64 and 57 and the official one is 62 and 63. Fuel per
  robot fits the official ratings (correlation 0.98), and human players get 17.8% of the fuel. Scoring attempts are not counted: this broadcast has the red
  alliance on the left, which the counter could not use yet, so the event will be processed again later. Robots are unseen for 14% of the time with the short
  gaps counted, mostly at the ends and along the near edge, blue ones 15% and red ones 14%. In three matches one robot did not play: 1178 (qualification 3), 6744 (38) and 9428 (50).
  In four others one stood out of the main camera's sight for all or much of the match, 3200 (23), 7472 (24), 5060 (51) and 1178 (66), so their numbers are left
  out. In playoff 9, 4329 is placed wrongly for about 24 seconds, and in qualification 16, 11195 carries the name of its partner 5060 for about 12 seconds. This was
  judged by Claude agents; no person confirmed it.
- **Apollo** (a division of the Texas District Championship): the first event from Texas. Qualifications 60 and 88 are left out. In qualification 6 the
  main camera was black for the first 44 seconds, so what its robots did then is given as not known, not as 0. The
  numbers on the bumpers are small and blurred there, so more names than usual stay open: 78% are confirmed and 12% unknown. Of 40 confirmed stretches drawn by
  chance, a Claude agent found 39 right by eye; one could not be judged. All alliance totals are exactly the official ones. One camera, so no scoring attempts are
  counted; fuel per robot fits the official ratings (correlation 0.94 over the qualification matches). In playoffs 10 and 12 the broadcast changed to another cut of
  the field picture for part of the match; those frames were laid back onto the usual picture before the match was measured. From qualification 37 on the camera
  stood a little differently, so heights are not to be trusted there. In qualification 18 only 76 of blue's 132 fuel is given to a robot, because the scorer
  was hidden in the near corner or stood close to another robot. That 4192 (qualification 24), 8177 (8) and 7616 (45) were absent was judged by two Claude agents each; no person confirmed it.
  2714 tipped over about 11 seconds into qualification 66 and lay on its side to the end, so its numbers are left out.
- **Aptiv** (a division of Michigan's state championship): 93 of 95 matches. Qualification 34 and playoff 9 are left out. 84% of the names are confirmed. All 186
  alliance totals are exactly the official ones; fuel per robot fits the official ratings (correlation 0.95 over the qualification matches). One camera, so no
  scoring attempts are counted. Part of the field lies outside the picture, 8% of robot time. The blue end of the field is seen worse than the red one: five teams
  (1701, 5152, 1188, 3536 and 4327) are seen for 16 to 23 points less of their time when they play blue, so their numbers in those matches are too low.
  The blue bumpers of 1701 and 6615 are almost black, and the software took them for red in 15 matches; that is put right where it could be (`box_colours.py`).
  5216 was absent in qualification 43. 4237 stood hidden beside the red hub in qualification 46, so its numbers are left out. Two Claude agents judged both;
  no person confirmed it.
- **DTE Energy Foundation** (a division of Michigan's state championship): 94 of 95 matches. Final 1 is left out, because the camera turns during it. 92% of the names are
  confirmed. One camera, so no scoring attempts are counted; fuel per robot fits the official ratings (correlation 0.93 over the qualification
  matches). All 188 alliance totals are exactly the official ones. Human players get 5.1% of the fuel. The blue bumpers of 67 are almost black, and the software
  took them for red in 11 matches. That is put right where it could be (`box_colours.py`), but 67 is seen for only 67% of its time in blue (94% in red), so its
  numbers in those matches are too low. The bumpers were read with the small reader, and the first pass ran without the photo guard; the second pass had it.
  That 3668 (qualification 29), 8126 (33) and 1502 (75) were absent was judged by two Claude agents each; no person confirmed it.
- **Consumers Energy** (a division of Michigan's state championship): 93 of 95 matches. Qualification 29 and playoff 7 are left out. 92% of the names are
  confirmed. One camera, so no scoring attempts are counted; fuel per robot still fits the official ratings (correlation 0.93 over the qualification
  matches). 185 of 186 alliance totals are exactly the official ones; red's in qualification 47 is 15 too low, because fuel was still
  counted after the score bar had vanished. The near edge of the floor lies below the picture, so robots at the near guardrail are partly cut off.
  The blue bumpers of 3656 are almost black: the software often takes them for red or misses the robot, so 3656 has the weakest names (73% confirmed) and
  is lost for 24% of its time. Human players get 6.9% of the fuel; those on the blue side are hardly in the picture.
  That 5982 (qualification 31), 7598 (46) and 3767 (47) were absent was judged by two Claude agents each; no person confirmed it.
- **Mid-Atlantic District Championship:** all 147 matches, with every alliance total exactly the official one. One camera, so no scoring
  attempts are counted; a team's fuel still fits the official ratings well (correlation 0.95). The bumper reader could not read the
  numbers of 32 teams in about 37 matches: two Claude agents read them by eye, and no person confirmed them. 107 matches are flagged for
  a check of the names. Red human players' throws are hardly in the picture. 98 videos begin with the match itself, and in 18 of them up to
  1.4 seconds of autonomous are missing. Robots are out of sight for 3.8% of the time in gaps longer than a second, 7.3% with the short gaps.
