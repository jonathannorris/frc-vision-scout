---
name: independent-review
description: Get a major code change, a new model, a performance claim or an important result checked by a second agent, best of another model family, that does not know the author's conclusion. Use when asked for a "second opinion", "independent review", "double-check this change", "have another model look at it", and before such a change is merged or becomes the default.
---

# Have it checked by somebody else

**When** (owner, 1 January 2027): major code changes, questions of speed, training and comparing models. **A major change is one that changes results, names, counts, limits, the release tools, the Worker or the security headers.** Also findings that would change many live matches, and rules with new limits.
**Not for:** a line of text or the look of a page (the tests and a look are enough), a fix with a test that shows it, or a single match (`check-event`, `check-robot-names` have their own second reader).

## Who

- Not the author, and not an agent that has read the author's reasoning. Best a model of another family, started fresh.
- One review at a time. It reads only: no edits, no uploads, no runs on the shared machine without a yes.

## Steps

1. **Before you ask, fix what would count.** For a model or a rule: the question, the measure, the limit for "better", and which matches are for choosing and which for the final answer. Write it down **before** the first result.
2. **Write a neutral brief.** What was to be solved, where the diff is (`git diff <base>...<branch>`), how to run the tests, which data may be read. Leave out your conclusion, your doubts and the answer you hope for.
   For a result: the table and how it was made, not what it shows.
3. **Ask for this form:** most severe first; each finding with file and line, the input that makes it fail, what happens then, how sure, and the smallest fix; at most 500 words; "nothing found in <parts>" is an answer.
   And: "Name what you did not look at."
4. **Ask about these** where they apply: wrong season or event type; missing value shown as 0; old files of an earlier export; official scores that leak into a result; matches of the same event on both sides of a split;
   metres and feet; what happens when it is stopped half way; what it does to matches already live.
5. **Check every finding yourself** before you change anything: make it fail. A reviewer is wrong as calmly as it is right. Then fix, add a test that failed before, and say which findings you refused and why.
6. After fixes of weight, the same reviewer looks at the new diff only.

## Rules for models and measurements

- **Sealed test matches stay closed.** They are opened once, for the decision, after the limit is written down. Never to look, never to tune, never for a picture in a report.
- Training and test hold no match, and where the question is a new venue no event, in common.
- Only real pictures or Blender renders, in training and in tests. Nothing painted or generated.
- Speed is measured on the batch PC, on the same matches, with nothing else running, the old and the new in turns; say how many runs.
- Equal results are shown by comparing files, not by "looks the same". If numbers change, list which, in how many matches, and look at the largest in pictures.
- One good event is no proof. Say where it is worse.

## Watch for

- **A brief that gives the answer away.** An agent that is handed a conclusion tends to confirm it.
- **A limit chosen after the result.** Any result passes then.
- **Findings taken as facts.** Names an audit had called wrong were proven again from stored data before one live match was changed: 24 of 10,544 matches stood the proof.
- **Another commit than the one to be merged.** Name the commit in the brief and ask for it in the answer.

## Record and report

In the change's pull request or run entry: who reviewed (model, as an agent), which commit, findings accepted / refused / open. Report: the verdict in one sentence; findings by weight with what was done; what was not reviewed;
for a model the written limit beside the result. An open severe finding means: not merged.
