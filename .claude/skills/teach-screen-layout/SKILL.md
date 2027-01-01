---
name: teach-screen-layout
description: Teach the pipeline a broadcast screen it does not know - a new score bar, another place of the field picture, side views, or a screen that changes during the match - and prove that it is read correctly. Use when asked to "add a layout", "read a new score bar", "the overlay is not found", or when the batch says layout_unsupported or no_bar.
---

# Teach the reader a new screen layout

**When:** the batch ends in `layout_unsupported` or `no_bar`, or `screen-event-videos` met a screen that `docs/pipeline.md` ("The layouts that are known") does not list.
**Not for:** another season's game (`docs/seasons.md`), or a known layout at a new venue (`fit-camera`).

**You need:** whole frames (1920 x 1080) of three matches, a qualification and a playoff among them: during autonomous, in teleop with three-digit fuel, in the last seconds,
and the results screen afterwards.

## Where things live

| Place | Holds |
|---|---|
| `src/frc_vision_scout/layout.py` | `CANON` (the small bar's places, which every screen is brought to), `LARGE`, `BAR_STYLES`, `COMPOSITES` and `STRIPS` (named screens), `LAYOUT_WEIGHTS` (detector weights per screen) |
| `match.json`, `broadcast` | the same by hand for single matches: `bar`, `field_y0`, `field_rows`, `bar_swap`, `end_views`, `side_views`, `side_place`, `later` (`docs/pipeline.md`, "Per-match inputs") |
| `overlay_templates.py`, `overlay_templates.npz` | the digits |
| `docs/pipeline.md`, "The layouts that are known" | the list people read |

## Steps

1. **Is it really new?** Compare with the list. Often only the field picture's first row, or the side red stands on, differs: then `broadcast` in `match.json` is enough and no code changes.
2. **Measure** in the whole frame, to the pixel: clock, both fuel counters, the target beside them, the arrows that show the active hub, first and last row of the field picture,
   and everything drawn over the field (sponsor, captions, event name). Measure in two matches.
3. **Try it on one match** without code: `experiments/pc_rematch/set_layout.py <venue>/out '<broadcast JSON>' <match> ...`, then
   `python -m frc_vision_scout.batch run <event> --until calibration --matches <match>`, and look at the field picture that comes out: nothing of the bar in it, both ends of the field present.
4. **The digits.** If the clock jumps or a counter goes back, the font differs: cut the ten digits from one match. Ten seconds of a match gave all of them for 2024 and for 2025.
5. **Prove the bar** on every match of the group, not one: the last reading against the official fuel count, and the results screen where it is shown. Name every match that is off and say why
   (a replayed play, a late change by the referees, a misreading). The official count only checks; it is never put in.
6. **Side views** have to be measured for each event before its run: `experiments/pc_rematch/side_row.py tags`, and `field` after the first ten matches. More than 40 rows apart, or only one way
   possible: `FRC_SIDE_VIEWS=off` (`docs/pipeline.md`, "Side views elsewhere").
7. **Make it known in code** when more than a few matches use it: an entry in `layout.py`, a test beside `tests/test_layout*.py`, and proof that the known screens still give the same bytes
   (`tests/test_layout_bytes.py`). Set the detector weights on purpose and run with `FRC_DETECT_LAYOUT_WEIGHTS=require`.
8. **Scoring attempts are counted on a new screen only after a test of its own** (`view_launches.COUNTED_SCREENS`): ten matches from the fuel step on, with and without the count. Until then the event runs without.
9. **Docs** in the same commit: the list in `docs/pipeline.md`, the layout table in `docs/architecture.md`, `add-event`, and the score-bar card of the architecture page.

## Limits

| Check | Good enough | From |
|---|---|---|
| Bar against the official count | equal, but for matches you can explain one by one | the official count can include fuel that scores after the buzzer |
| Attempts and fuel go together, by alliance and period | 0.96 or more; 0.93 to 0.95 was refused | table in `docs/pipeline.md`, "Houston and California" |
| Attempts per fuel | at most one or two of some 40 periods with 10 fuel or more under 0.8 | the same table |
| Side views' row | the two ways at most 40 rows apart | 40 rows move a robot by about half a foot |

## Mistakes that happened

- **The bar stands still and then jumps**, or covers the last seconds: that is a fault of the broadcast, not of your places (`docs/pipeline.md`, "A score bar that stands still").
- **The screen changes during the match** (other cameras below, the field lower): one picture every 10 s of a whole match shows it. Use `later`.
- **Red on the left.** Bar, field and side views can be swapped one by one: check each of the three.
- **Side views taken over by name.** Their centre row is 1002 at Central Valley and about 840 in New England, on the same screen. Measure every event.
- **Finished matches and new code.** A screen that is suddenly taken for another one gives an event made in two ways. The season queue pauses for this; do not work round it.

## Record and report

In the event's notes: the `broadcast` JSON, the frames measured, who measured (an agent is named as an agent). Report: what was new, where it is entered, bar against official count (matches
checked / equal / explained / open), the tests run, and whether attempts are counted. Stop and say so when a counter cannot be read safely in every match.
