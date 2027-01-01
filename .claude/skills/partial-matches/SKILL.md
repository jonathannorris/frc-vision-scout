---
name: partial-matches
description: Decide what may be published from a recording that shows only a part of the field or of the robots - withhold the match, leave out one robot, keep paths but not fuel. Use when asked about "partial matches", "partial videos", "half the field is hidden", "robots we barely see", or when over half of the robots' time in an event is unseen.
---

# Recordings that show only a part

**When:** a finished event whose camera hides part of the field (people, a screen, the picture's edge), or single matches in which robots are barely seen.
**Not for:** seconds missing in time (`python -m frc_vision_scout.not_shown`), and broadcasts that cut between cameras: those are left out (`screen-event-videos`).

**The rules live in [`hosting/PARTIAL.md`](../../../hosting/PARTIAL.md) and the numbers in `hosting/partial.py`.** This page says how to use them. Where they differ from this page, they are right.
A revision of the rules was being reviewed on 1 January 2027 (marked below with *rev.*): check which of the two `partial.py` holds (`grep -n "^NORMAL" hosting/partial.py`; the revision names four events).

**You need:** the event's archive with its SHA256 list, the videos, and a list of reviewed intervals (who looked, which seconds).

## Steps

1. **Measure first, edit later.** Average of the six robots' seen shares, match by match. Every later decision is taken on the shares from *before* anything was masked.
2. **Look at pictures before you mask.** A place where boxes stand still is only a tablet, a screen or a referee if you saw it; write down the match and the second. The same place in three matches or more is a fixed object.
3. Run it into a **new** folder; it never edits the archive:

   ```sh
   python3 hosting/partial.py <archive> partial.txt <new folder>
   ```

   Only the folder's `staged` part belongs on the site. The audit and the review notes stay private.
4. Read the audit: each match with its six shares, what was left out and why, and what the alliance's fuel did.
5. Look at pictures of five matches: the lowest that stayed in, the highest that went out, and three by chance. One question: is what the page says about this robot true?
6. `check-event` over the result, then `publish-site`. Note the event's row with the number of partial matches.

## Limits

| What | Limit | Then |
|---|---|---|
| Six robots' seen share, averaged | under 50 % | the match is withheld |
| Two robots | under 10 % each | the match is withheld |
| One robot | under 10 % | that robot's numbers are left out ("Too little of this robot was visible") |
| Alliance's counted fuel | from 25 under to 1 over the official count | inside: individual fuel stays with its grades; outside or missing: individual fuel is withheld |
| Human player | more than 2 fuel for each throw seen | individual fuel is withheld; *rev.:* only if the excess is 10 % or more of the alliance's fuel |
| Nobody's fuel | *rev.:* 10 or more and 25 % or more | individual fuel is withheld |
| Counted autonomous fuel | *rev.:* more than 10 above the official count | withheld |
| A robot's fuel scored while it was masked | *rev.:* 10 or more and half of it or more | that robot's fuel is withheld |
| Average of a robot | *rev.:* at least 3 matches | fewer: no average |

They were set on the partial recordings of December 2026. The official count decides whether a number is *shown*; it never changes one.

## Rules

- A missing number is a dash, never a 0.
- Partial matches count in no season average, unless the event is one of the normal ones (`NORMAL`) or `partial.count` is true.
- Official results stay as they are. Paths stay with their marking for estimated stretches; driving summaries of affected robots are left out.
- The reason on the page says what was hidden, in one sentence, and claims nothing about the robot.
- Masking is not a repair. If a better recording exists, use that one.

## Mistakes that happened

- **Stricter than for a normal event.** The first version deleted estimated positions that every live match shows with their marking, and measured "seen" on an inner part of the field. Same rules as everywhere, plus a label.
- **The human player rule without a floor** took away 576 robot figures, most over two or three fuel. Hence the 10 %.
- **Equal to the bar instead of to the results screen.** Where the screen adds fuel after the buzzer, that difference belongs to nobody; the robots' figures stay.
- **Human player fuel counted as nobody's** (48 figures). They are two columns.
- **A fixed object masked in one match only,** though it stands in the same place all day.

## Record and report

In the check log: event, matches normal / partial / withheld, robots left out, who looked at which matches. Report the same, with the lowest match that stayed in, and every case you could not decide. Unsure = withhold.
