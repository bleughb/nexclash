# Agent instructions - nexclash (Spectrum Next colour-clash remover, GPL-3.0-or-later)

`.z80` -> `.nex` with game figures as Next hardware sprites; gameplay proven extremely close (not 1:1;
owner 2026-11-10) by differential tests against real recordings (PLAYBOOK 6 "Equivalence").
Sessions: **add a game** (a contributor's SESSION.md or a maintainer's prompt), **maintain** (toolkit, releases, contributions: docs/MAINTAIN.md).
Never put game data (.z80/.rzx/.nex/.tap/...) in this repo or a contribution: the user's files stay
on their machine; maintainers' reference files live in bleughb/specnext (currently public).

## A game, stage by stage (docs/PLAYBOOK.md; meaningful session boundaries)
0. Intake: `python -m nexclash.survey GAME.z80 --rzx R` -> survey.md (Findings: model, pacing, known
   code). Unreached callers or a desync (WARNING with the frame) -> ask for a recording first.
   No moving figures (its WARNING; look at the game) -> stop: not suitable.
   Notes: start from tools/templates/game_notes.md; `stage_close.py --dry-run GAME` checks the format.
1. Design: ONE question - the design defaults + this game's exceptions, preview, plain .nex (3c); unknown engine: feasibility first (3d).
2. Build: engine files only, quick runs ONLY, never the full replay (docs/stages/README.md: B1, B2).
3. Prove + deliver: the ONE full verification, `selftest.py --game <record> --verify --stamp`
   (6a); sprite build + colour sheets (docs/COLOURS.md) + hardware checklist to the user.
NOT done until it prints `stamped: <game> (verified)` - hours of work (PLAYBOOK intro): never stop
early by choice. After later edits: `selftest.py --game <record> --stamp` (rebuild; doccheck).
4. Hardware + colour rounds: recolour (skill) for paintings; fixes as stage 2-3.
5. Close: "End of every stage" below.
Each stage keeps the "Next session" block in games/<game>.md; give a new-chat prompt when handing off
(PLAYBOOK "Sessions"); a continuing session starts from that block, never from chat history, then
in a Git checkout follows the source-freeze and refresh rules (docs/LEARNING.md 1: fetch, read the incoming
changes, merge). The game may already have notes and files (games/<game>.md, STATUS.md): read them
first. Names: folder and games/<game>.md after the game, lower case, underscores.

## Setup
First run: `tools/depcheck.py --for build|maintain`, then AGENTS.md "First run" (ask before installing).
Start a game: the runner is the path (A0-A1, B1-B3): `tools/runner.py -d FOLDER init SLUG --snapshot S --rzx R`, `next`, `check` (AGENTS.md).
sjasmplus (.asm edits only) is bundled and pinned: `python tools/asm2profile.py <engine>` assembles and updates the profile (never build or download another
version; tools/sjasmplus/README.md). Maintainers: docs/MAINTAIN.md.

## Tokens: read, write, print as little as needed
- Read: this file, PLAYBOOK intro + your stage, games/<game>.md, survey.md. Look things up in
  BRIEFING (platform + toolkit facts, C2 = backlog), LEARNINGS (lessons; all: `python tools/knowledge.py lessons WORD` | `--facts GAME`), TECHNIQUES (Next techniques, other projects):
  `grep -n '^#' FILE` is the map, then grep the subject and Read +-30 lines, never end to end.
  MAME: `grep -n '\[MAME\]' docs/*.md`.
- Patch plan first (PLAYBOOK 2): docs/techniques/index.json, then at most 3
  cards; add cards required by the design, then targeted functions (`grep -n '^def \|^class ' FILE`); explain whole-module reads in the Stage log. Engine files: docs/ENGINE_CONTRACT.md. Read changed
  modules and their callers/dependencies; do not reread unchanged material.
- Write: change files with Edit, never rewrite a large file whole; write a new engine in
  stages (sites, hooks, verify, unit tests), each checked before the next.
- Print: `python tools/run_logged.py --log run.log -- CMD ARG...` keeps the full log and exit
  status, prints bounded warnings and a tail, returns the command status; long runs go to the background.
  Disassemble only flagged routines (BRIEFING SkoolKit Disassembler).
- Replies: no recaps or file pastes; say what changed.
- No helper agents unless asked (each re-reads the docs). Long chat: start a new one.

## Rules (contributions are checked against them)
- For every new game, evaluate DMA and core 3.03.00 DDMA for hook cost, compatibility and fallback
  using docs/DDMA.md: prefer blitter with core gating and a no-blitter option; measure whole hooks
  (docs/DDMA_IMPLEMENTATION.md).
- Style: terse; results, decisions, files first.
- Verify the original bytes at every patch site (the engine refuses a snapshot that differs).
- Z80N instructions may always be used in hooks; a verifier gets them from `z80n.install(sim,
  nextreg)` (all 29), never a per-engine copy.
- Test changes against the RZX: registers, live memory, sprite pixels, no jumps into patched
  instructions' interiors. PLAYBOOK 6 defines comparisons and evidence-backed exceptions.
- Cover paths the RZX does not reach with unit tests: guard edges, table-full cases, and a negative
  control that uses the broken patch's own tables - restore only the run-time byte ranges of captured
  states (a copy of the whole state area puts the good tables back and the control passes: Smash TV).
- Keep changes additive and limited to the new engine: one module, one .asm, one profile, one
  games/ file, one line in nexclash/engines.py + is_<game> in detectors.py, one record docs/records/<game>.json.
  Both are rebuild-only (they pick the module): a new game re-verifies alone.
- Speed: every simulator a verifier builds per event comes from `simpool.machine(Sim, mem, regs,
  slot)` (~3 ms each, more than the code it runs). Profile before guessing: `python -m cProfile -s
  tottime nexclash.py auto ... --quick 300 | head -30`.
- Ask the user before decisions that change what they see (figures, colours, anything left on the
  ULA): the stage-1 question; a new one later (a figure the first recording never showed) gets its
  own question - never decide it.
- Existing builds stay byte-identical (docs/REFACTOR.md): a verified stamp follows the output MD5s,
  so a shared change costs rebuilds, not replays (records.py) - put helpers in shared modules, never
  copy or import them game-to-game. Shared changes need `python selftest.py --canary`; docs use
  doccheck; record changes use records views + plan. Maintainers run --affected (docs/MAINTAIN.md);
  contributors report shared changes and missing references, and run no other game but the
  canary.
- Never `pkill -f` / `pgrep -f` to kill, or in a loop (`! pgrep -f X`, `kill -0 $(pgrep -f X)`): the pattern matches your own
  shell or the loop itself and never ends. `pgrep -fa`, read the PID, then `kill -0 PID` / kill it; or read the log.
- The start-up tail must end below 0xC000, 48K too (the stub's bank 10 sits at 0xC000-0xFFFF;
  Trueno never booted). z80tonex.choose_tail_addr refuses such a tail; nextboot.check catches it.
- Heredocs that write docs: quote the delimiter (`<<'EOF'`), or the shell runs backticked examples.
- Analysis: shared commands first (`survey`, `gate`, `inspect`, `scan`, `isr`, `cost`, `preview`;
  BRIEFING C4). One falls short -> IMPROVE IT (keep its output lines and arguments, add a golden
  check in selftest.py tools_check, `python selftest.py --tools`), never copy it.
  Verifier logic stays per engine; skeleton shared.

## End of every stage
- games/<game>.md: facts, decisions, status, results (counters, MD5s), hardware checklist,
  Next session block. `python -m nexclash.kb add <survey dir> --game <game>` (docs/kb;
  skipped games too). docs/VERIFICATION.md is not appended to: results live in games/<game>.md and the record.
- At stage 2-3: the evidence record docs/records/<game>.json (PLAYBOOK 7), then `python -m
  nexclash.records views` (writes STATUS.md's table, VERIFICATION.md's checksum list, verified.json;
  never edit those by hand - selftest fails when they are stale).
- Learning loop (docs/LEARNING.md, LEARNING_CAPTURE.md; a stage is not complete without it): every finding a line in
  games/<game>.md "## Lessons" with its disposition tag (card / doc / tool / backlog / probe / kb / local
  / deferred), each acted on now: card or doc amended, wrong or reasonless rules fixed in place,
  repeat mistakes' warnings sharpened, hardware-only failures in BRIEFING A1. "## Friction"
  sweep (docs/LEARNING.md 2b): toolkit + environment lessons, scratch scripts to tools/probes/
  or dropped. "## Technique use" / "## Lesson use": which cards / probes / lessons helped. Record matches the build. Grep
  before adding a line; sharpen the existing one. Say in the reply what you wrote.
- `python tools/stage_close.py GAME --stage N --note .. --survey DIR` (or --no-survey WHY) must PASS; retries > 0: `--retries N --cause C` (docs/kb/cost-causes.json).
- At delivery or close, contributors provide the contribution zip and upload step; maintainers use
  a PR and reference files (docs/MAINTAIN.md). Reply: results, artifacts,
  a hardware checklist with a build, the next prompt if needed.

## Layout
| Path | What |
|---|---|
| nexclash.py | CLI launcher: users patch / new / contribute; builds in nexclash/buildcore.py; record / inspect / scan / isr / cost / preview in devcli.py |
| selftest.py | acceptance test, driven by docs/records (needs the reference files) |
| nexclash/ | toolkit modules + engines (one module per engine: nexclash/engines.py; games: STATUS.md; build.py = TID generic); simpool.py = reusable verify simulators; userflow.py = patch/new/contribute; survey (`python -m nexclash.survey`) + simrun + snapinfo/memscan/isrinfo/drawcost = the analysis commands |
| asm/ | hook sources (Setup); dizzy5_hooks.asm: dizzy5.py emits the bytes, selftest compares them |
| docs/profiles/ | per-game profiles (hook hex read by the engines), signatures.json, verified.json (generated) |
| docs/records/ | one evidence record per game: inputs, dependencies, recipes, outputs, status, stamps (nexclash/records.py) |
| games/ | one file per game, named like its folder in specnext/reference/ (facts, decisions, results, checklist, lessons, Next session); tid_engine.md = shared TID facts |
| docs/ | LEARNING (learning loop), techniques/ (STANDARD, cards, index.json), PLAYBOOK, ENGINE_CONTRACT (what an engine provides), COLOURS, MAINTAIN, BRIEFING (facts + backlog C2), LEARNINGS, TECHNIQUES (Next techniques), VERIFICATION (results log + checksums), RECORDING_CHECKLIST, NEXT_REGISTERS, GUIDE_R3_REVIEW, CHECKS, DEPENDENCIES, ENGINE_TEMPLATES, NXC_PATCHES, REFACTOR, risks.json, contribute.json |
| tools/ | doccheck.py (+ learncheck.py), probes/, asm2profile.py, sjasmplus/, hwtests/, make_package.py, merge_contribution.py, prototypes |
