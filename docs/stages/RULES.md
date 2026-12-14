# Rules that bind every stage

Read this page, then your stage page (B1, B2 or B3), then the game's notes `games/<slug>.md` and
`docs/ENGINE_CONTRACT.md`. Nothing else before you write code.

## Files and shared code
- Your files only: `nexclash/<slug>.py`, `asm/<slug>_hooks.asm`, `docs/profiles/<slug>.json`,
  `docs/sites/<slug>.json`, `games/<slug>.md`, `docs/records/<slug>.json`, `docs/kb/**/<slug>.json`, kept probes in
  `tools/probes/`; ONE row appended at the END of the table in `nexclash/engines.py` and `is_<slug>` at the END of
  `nexclash/detectors.py`. Any other shared-code change: stop and report it.
- Never put game data (snapshots, recordings, ROMs, tapes, built .nex) in the repo. Existing builds stay byte-identical.
- Never raise a doc size budget (`tools/doccheck.py`); shorten instead. Keep each file's line endings.
- Names and titles are leads only: prove by bytes. SkoolKit 10.2 only; do not change the Python version.

## Building
- Every game address comes from the sites table; hardware values from `hwaddr`; each patch site keeps its
  original-byte check. After every asm edit: `python tools/asm2profile.py <slug>` (bundled assembler only).
- Use `asm/lib/hlib_*.asm` and `nexclash/hooklib.py` instead of your own copies. Z80N is allowed in hooks; a verifier
  gets it from `z80n.install(sim, nextreg)`. Verify simulators come from `simpool.machine(...)`.
- More than 128 distinct 16x16 tiles means the pattern cache (`asm/lib/hlib_pcache.asm`). The start-up tail ends below 0xC000.
- Design defaults: every moving figure a sprite, from every caller; scenery, HUD, score and text stay on the ULA;
  depth follows the game's own rule; ONE colour per figure type, listed in the notes; sprites off during menus, pause
  and message windows. Bullets, explosions and beams have no default: state what you did.
- No floating-bus substitute wait: note it as a risk only. Convert only what the recording shows; list the rest as
  "not covered".

## Running
- Commands over about 2 minutes: `python tools/run_logged.py --log L -- CMD ...` in the background, then ONE
  `python tools/run_logged.py --wait L`. No command waits on stdin. Stop only processes you started, by id; never `pkill -f`.
- Tests, recolour and play checks use the .nex (`--nex`).
- Never name a scratch script after a standard module.

## Reading budget
- Never read end to end: `docs/PLAYBOOK.md`, `docs/techniques/STANDARD.md`, BRIEFING, LEARNINGS, TECHNIQUES,
  VERIFICATION, CLAUDE.md, another game's notes, or any engine or hooks file over 150 lines.
- Model engine: `grep -n '^def \|^class ' nexclash/<model>.py`, then read only the functions your stage needs; at most two.
- A question: `grep -n WORD docs/*.md docs/techniques/*.md docs/kb/lessons/*.json`, then read 30 lines around. Technique
  cards only when the notes name them. What the notes mark as proven is not re-derived.
- First commit within 30 tool calls. After each step: commit, push, update `RESUME.md` in your working folder
  (done / exact next command / learned so far). Never commit RESUME.md.

## Lessons
Add each to `games/<slug>.md` "## Lessons": `- [tag] failed: what, evidence, cost, earlier warning sign`,
`- [tag] worked: ...`, `- [tag] process: ...`. Tags: `card <id>`, `doc`, `tool`, `backlog`, `probe`, `kb`,
`local: reason of 25+ characters`. Every retry or analyst design change gets a `failed:` line. Commit them in the PR: a squash merge drops body-only lessons.

## Git
Commit with a trailer naming the model you are. Do not run `selftest.py --affected`; do not commit other games' stamps
or generated views.
