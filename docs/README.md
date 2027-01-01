# Docs

| Page | Read it for |
|---|---|
| [architecture.md](architecture.md) | The system end to end: the broadcast frame, each pipeline stage and how well it measures, the machines and data flow, the website, hosting, the 3D replay, lessons learned, where things stand |
| [status.md](status.md) | What to trust and what not, every event with the version that made it, and notes on single events |
| [pipeline.md](pipeline.md) | Running the pipeline: setup, commands, per-match inputs, output files, screen layouts, detector, scoring attempts and fuel, the batch runner, the data folder, known limits |
| [identity.md](identity.md) | Which robot is which team: the bumper reader, the visual matcher, how the two are combined, name certainty grades, and the experiments behind them |
| [headings.md](headings.md) | Which way each robot points: the optional heading step, its settings and how well it measures |
| [models.md](models.md) | The trained models: where to download them, which licence each has, and what is not on the page |
| [seasons.md](seasons.md) | What belongs to one year's game, how to add the next, and how to teach the robot detector a new game |
| [season-queue.md](season-queue.md) | Whole events as a background job on the batch PC: status, pause, adding an event or a new venue |
| [vast-rematch.md](vast-rematch.md) | Whole events on rented machines: the recipe, how equal the results are, time and cost, the quality check |
| [training-data.md](training-data.md) | The public training pictures of our models: what is in them, how to download them |
| [keeping-docs-current.md](keeping-docs-current.md) | Which fact lives where, what to update when something changes, and the script that writes the site's counts into the docs |
| [architecture/index.html](architecture/index.html) | Source of the public [architecture explainer](https://claude.ai/artifact/UjrL9TJNk6RH7gGhd6r3hW), the living version with the run-by-run history |

Elsewhere in the repository: [dashboard/README.md](../dashboard/README.md) (the website), [hosting/README.md](../hosting/README.md)
(Cloudflare hosting and publishing), [experiments/pc_rematch/README.md](../experiments/pc_rematch/README.md) (whole events on the home PC, and the checks before one goes out), and [docs/index.html in frc-match-3d-replay](https://github.com/jonathannorris/frc-match-3d-replay/blob/main/docs/index.html)
(source of the [3D replay explainer](https://claude.ai/artifact/AghFgbcMYTcJBcuiqyyt3w)).

The explainer pages are the living, illustrated versions; these Markdown pages are the in-repo summary and can lag
behind them.

## What is in which folder

| Path | What it holds |
|---|---|
| [`src/frc_vision_scout/`](../src/frc_vision_scout/) | The pipeline package: `overlay*` score bar, `field*` calibration, `detect*` detector, `identity*` team names (reader, matcher, grades), `view*` alliance views, `track*` tracker, `stalls` broadcast freezes, `not_shown` and `distance_seen` what the video did not show, `one_pass` and `kept_crops` one reading of the video, `native*` the parts in Blood, `render` review outputs, `dashboard_*` export, `batch` event runner, `season_queue` background queue, `tba` and `statbotics` clients, `epa` ratings, `cli` |
| [`src/frc_vision_scout/seasons/`](../src/frc_vision_scout/seasons/) | What belongs to one year's game: field, clock and layouts of 2024, 2025 and 2026, and 2026's scoring (`shots*` fuel flights, `view_*` scoring counter, `fuel*` fuel split, `results_screen`) ([docs/seasons.md](seasons.md)) |
| [`dashboard/`](../dashboard/) | The static website (HTML, CSS, JavaScript, no build step) and a local server, `server.py` |
| [`hosting/`](../hosting/) | Cloudflare Worker, site build, data sync with its privacy check, the script that brings an event in from the batch machine, and the one that counts the site for the docs |
| [`experiments/replay3d/`](../experiments/replay3d/) | Only a pointer: the three.js 3D replay has [its own repository](https://github.com/jonathannorris/frc-match-3d-replay), the git submodule `replay3d/` |
| [`experiments/synthetic/`](../experiments/synthetic/) | Simulated matches with exact truth, and the overlay videos |
| [`experiments/sim_truth_eval/`](../experiments/sim_truth_eval/) | Scores each stage against the simulated matches |
| [`experiments/split_check/`](../experiments/split_check/) | Judges the fuel split between partners against official fuel counts, with the rating's noise taken out |
| [`experiments/orientation/`](../experiments/orientation/) | The robot heading study |
| [`experiments/robot_types/`](../experiments/robot_types/) | What kind of scoring mechanism each robot has, read from match video, for the 3D replay |
| [`experiments/new_game_detector/`](../experiments/new_game_detector/) | Teaching the robot detector a new game from a few labelled pictures |
| [`experiments/event_checks/`](../experiments/event_checks/) | Scripts that look over every match of a finished event before its release: fuel, clock, names |
| [`experiments/pc_rematch/`](../experiments/pc_rematch/), [`experiments/vast_rematch/`](../experiments/vast_rematch/) | Whole events on the home PC and on rented machines: setup, checks before an event goes out |
| [`experiments/review/`](../experiments/review/) | A page on which a person marks blind picture cases |
| [`docs/`](.) | These docs, the [season queue](season-queue.md), and the architecture explainer's source page |
| [`tests/`](../tests/) | Tests for the pipeline (Python) and the site (`node --test`) |
| [`.claude/`](../.claude/skills/) | `launch.json` (local preview servers) and `skills/`, the [skills for agents](#skills-for-agents) |
| [`.agents/skills`](../.agents/skills) | A link to `.claude/skills/`, where Codex and other agents look |
| `pyproject.toml`, `uv.lock`, `.python-version` | Python 3.12 project managed with uv |

## Skills for agents

Every step that an agent does by judgement has a skill: a page with the steps, the commands, the limits and the mistakes that were made before. They live once, in [`.claude/skills/`](../.claude/skills/); `.agents/skills` is a
link to that folder, so Claude Code and Codex read the same files. Any other agent (or a person) can simply open them. Start with `add-event`: it is the map that names the skill for each stage.

| Skill | Use it to |
|---|---|
| [`add-event`](../.claude/skills/add-event/SKILL.md) | Take an event from its videos to the site; the map of all stages. Off-season events have a page beside it |
| [`screen-event-videos`](../.claude/skills/screen-event-videos/SKILL.md) | See which recordings can be used, before anything runs |
| [`teach-screen-layout`](../.claude/skills/teach-screen-layout/SKILL.md) | Teach the reader a new score bar or screen |
| [`fit-camera`](../.claude/skills/fit-camera/SKILL.md) | Make, judge and approve camera fits, with the wall tags read by hand |
| [`process-match`](../.claude/skills/process-match/SKILL.md) | Run the pipeline on a match or an event; its switches |
| [`approve-robot-photos`](../.claude/skills/approve-robot-photos/SKILL.md) | Approve photos for the matcher's library and the site |
| [`check-robot-names`](../.claude/skills/check-robot-names/SKILL.md) | Settle which robot is which, and who was not there, from the video |
| [`check-event`](../.claude/skills/check-event/SKILL.md) | Check a finished event before its release, with the limits |
| [`partial-matches`](../.claude/skills/partial-matches/SKILL.md) | Decide what may be shown from recordings that hide a part |
| [`publish-site`](../.claude/skills/publish-site/SKILL.md) | Release data: new events, more matches, corrections of live ones |
| [`deploy`](../.claude/skills/deploy/SKILL.md) | Put page code online, in the right order with data; roll back |
| [`dashboard-dev`](../.claude/skills/dashboard-dev/SKILL.md) | Work on the website |
| [`independent-review`](../.claude/skills/independent-review/SKILL.md) | Have a major change, a model or a result checked by another agent |
| [`report-results`](../.claude/skills/report-results/SKILL.md) | Write up a run or an experiment |
| [`overlay-video`](../.claude/skills/overlay-video/SKILL.md), [`render-sim-match`](../.claude/skills/render-sim-match/SKILL.md) | Make tracker overlay videos and simulated matches |
