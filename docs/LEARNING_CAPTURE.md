# Capturing what a conversion learns (rules for games added after the cut-off)

learncheck checks form; this page says what to capture, where and when.
Cut-off: records with `order` >= 429 (`LEARN_RULES_FROM` in tools/learncheck.py); older games are not checked
by the rules marked (cut-off). Editions of a base game (`_ed<hash>` records) are exempt.

## 1. Failures and successes, both, every stage (cut-off)
Each "## Lessons" bullet is `- [tag] failed|worked|process: text`.
- `failed:` an approach, design, probe or estimate that did not work: what was tried, how it failed,
  evidence, what it cost (attempts, hours), the earlier warning sign.
- `worked:` a technique, probe or shortcut that did: what, evidence, when it applies and when it would not.
- `process:` a finding about the way of working (batching, hand-over, checks), not about a game.
- One `failed:` and one `worked:` bullet at least; a kind with nothing: `- [none: why] failed: -` (or `worked: -`).
- A failed technique reaches its card: tag the bullet `[card <id> §Did not work when]` and add a lesson file with
  `"card": "<id>"` (when it fails, the sign that warned, what to do instead). A "## Technique use" line `no help` or
  `corrected` for a card needs such a bullet. A worked technique is `[card <id> §...]` too (use / helped line).
- `[local: reason]` needs 25+ characters that say what is true of this game only ("this game only" fails).
  A game whose lessons are all `[local]` / `[none]` prints a WARNING (a reviewer looks, not a failure).

## 2. Retries and design changes (cut-off)
Retries logged with a cause (stage_close `--retries N --cause C`): Friction `retries`
must not be `[none]`, a non-`[none]` `failed:` lesson must exist, and each logged cause name appears in the
`retries` line or a `failed:` bullet. Cause `design-change` or `wrong-hook-site` needs a "## Design changes"
section (what changed, why, the earlier warning sign). A hook-site table that changed between stage 2 and the
final record without a logged cause is a manual rule: say so under "## Design changes" (not machine-detected).
Stops the run wrote into the cost file (`stops`): `retries` cannot be `[none]`; say which were
the game's own (`[local: ...]`) and which the toolkit's (`[repair: ...]`).

## 2b. Facts, not a verdict (new games)
A trouble line (Friction `retries` / `environment` / `hand-rolled`, a `failed:` lesson) tagged local or repair
states the tool or stage step and the cost inside the tag:
`[local: at <tool or step>; cost <runs | attempts | minutes | not measured>; <what went wrong>]`.
stage_close refuses a new game's bare tag. `local` is only your suggestion: a reviewer decides
(docs/BATCH_REVIEW.md). A fault that could be in RELEASED games does not wait: your reply (a contributor: the
upload's or PR's text) starts `RELEASED GAMES AT RISK: <tool> - <what> - <evidence>`, and the line is `[repair: ...]`.

## 3. Research database entry (cut-off)
A game record needs docs/kb/games/<game>.json, and its outcome is not "analysed" once the record is verified.
`stage_close.py` needs `--survey DIR` (runs `kb add`); without a survey give `--no-survey REASON`, recorded in
the Stage log line and cost sidecar. Re-run `kb add` at the last stage so the outcome says "converted".

## 4. Capture as you go
Write each finding into "## Lessons" the moment it is known, and commit with every WIP push; do not wait for
stage end. A hand-over (session or agent: analyst, builder, finisher) lists under "## Next session" the findings
not yet in the notes; the receiver moves them into "## Lessons". A private note is not a record.

## 5. Blocked or held games
A game analysed but blocked, held or skipped still lands its notes and lessons: a documentation-only PR
(notes, lessons, kb entry), the blocker at the top of "## Next session", engine or not. Not left on a branch.

## 6. Coordinator and batch findings
Findings across several conversions are shared lessons: `docs/kb/lessons/<id>.json` with `"area": "process"`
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
