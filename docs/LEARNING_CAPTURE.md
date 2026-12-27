# Capturing what a conversion learns (rules for games added after the cut-off)

Why: eleven conversions merged with 1-3 lessons each while their reports listed many more findings.
`tools/learncheck.py` checks form; this page says what must be captured, where, and when.
Cut-off: records with `order` >= 429 (`LEARN_RULES_FROM` in tools/learncheck.py); older games are not checked
by the rules marked (cut-off). Editions of a base game (`_ed<hash>` records) are exempt.

## 1. Failures and successes, both, every stage (cut-off)
Each "## Lessons" bullet is `- [tag] failed|worked|process: text`.
- `failed:` an approach, design, probe or estimate that did not work: what was tried, how it failed,
  evidence, what it cost (attempts, hours), the earlier warning sign.
- `worked:` a technique, probe or shortcut that did: what, evidence, when it applies and when it would not.
- `process:` a finding about the way of working (batching, hand-over, checks), not about a game.
- At least one `failed:` and one `worked:` bullet, or `- [none: why] failed: -` / `- [none: why] worked: -`
  for the kind with nothing. A plain `- [none: why]` no longer covers a game.
- A failed technique reaches its card: tag the bullet `[card <id> §Did not work when]` and add a lesson file with
  `"card": "<id>"` (when it fails, the sign that warned, what to do instead). A "## Technique use" line `no help` or
  `corrected` for a card needs such a bullet. A worked technique is `[card <id> §...]` too (use / helped line).
- `[local: reason]` needs 25+ characters that say what is true of this game only ("this game only" fails).
  A game whose lessons are all `[local]` / `[none]` prints a WARNING (a reviewer looks, not a failure).

## 2. Retries and design changes (cut-off)
Retries logged with a cause (stage_close `--retries N --cause C`, docs/kb/cost/<game>.json): Friction `retries`
must not be `[none]`, a non-`[none]` `failed:` lesson must exist, and each logged cause name appears in the
`retries` line or a `failed:` bullet. Cause `design-change` or `wrong-hook-site` needs a "## Design changes"
section (what changed, why, the earlier warning sign). A hook-site table that changed between stage 2 and the
final record without a logged cause is a manual rule: say so under "## Design changes" (not machine-detected).
The stage tool writes every stop of the run into the cost file (`stops`): then `retries` cannot be `[none]`. Say which were
the game's own (`[local: ...]`) and which the toolkit caused or should have said sooner (`[repair: ...]`).

## 3. Research database entry (cut-off)
A game record needs docs/kb/games/<game>.json, and its outcome is not "analysed" once the record is verified.
`stage_close.py` needs `--survey DIR` (runs `kb add`); without a survey give `--no-survey REASON`, recorded in
the Stage log line and cost sidecar. Re-run `kb add` at the last stage so the outcome says "converted".

## 4. Capture as you go
Write each finding into "## Lessons" the moment it is known, and commit with every WIP push; do not wait for
stage end. A hand-over (session or agent: analyst, builder, finisher) lists under "## Next session" the findings
not yet in the notes; the receiving session moves them into "## Lessons" before it finishes the game. A private
hand-over note is not a record: whatever matters is in games/<game>.md.

## 5. Blocked or held games
A game analysed but blocked, held or skipped still lands its notes and lessons: a documentation-only PR
(games/<game>.md, lessons, kb entry), with the blocker stated at the top of "## Next session", even when no
engine is merged. Do not leave them on a branch.

## 6. Coordinator and batch findings
Findings made across several conversions (recording lengths, machine-model and identity checks, batch
integration, hand-over failures) are shared lessons: `docs/kb/lessons/<id>.json` with `"area": "process"`
(tools/templates/lesson.json), evidence from each game. An integration PR body ends with "Batch lessons:" listing
those ids, or `[none: why]`. The reviewer checks it by hand.

## 7. Gate and whole-recording rules (before analysis and hook code; batch 2026-12-13)
- Cheap gate first: identity by own bytes, real clash from real attribute values (survey preview tints are per
  plotter, not game colours), colour/pixel read-back, pacing. Figures that never write attributes have no clash
  to remove: stop (11 of 19 gated games had none).
- Measure over the WHOLE recording before any hook is written: clear/erase points, colour read-back, free memory
  for the tail, sprite peak and distinct 16x16 pattern count (total and per-frame peak). A clear point fired once
  in 183,013 frames; three analyses rested on a 5,001-frame survey of much longer recordings.
- A builder re-proves every address and claim in an analyst's notes by bytes before relying on it (wrong plotter
  addresses, stack claim and attribute-map address in three analyses).
- Prior art at the point of use: at the start of design and again before writing hooks, list docs/techniques and
  grep docs/kb/lessons and nexclash/hooklib.py for the mechanism about to be built; record what was found in
  "## Technique use" / "## Lesson use". Two builders planned a new pattern cache: card optimise.pattern-cache,
  helper asm/lib/hlib_pcache.asm, lesson docs/kb/lessons/sprite-vs-pattern-limit.json.
- Same game, another edition: prove by bytes (instruction-stream match of the plotters), then port differences
  only as a separate engine and record.
- A verify that compares only sprite pixels does not prove clash removal; the notes state how the visible colour
  cells were checked (a game passed while figure colours still reached them; a code check is a separate follow-up).
- Never name a scratch script after a standard-library module (dis.py broke the disassembler import for five agents).
