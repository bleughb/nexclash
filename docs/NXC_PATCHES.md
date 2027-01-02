# An NXC patch for the nxc repo

`auto` writes a .nxc beside each build. Section 0 takes a game's record to the finished files of a release. The sections after
it are the work by hand: when `auto` makes none (a tape, a multiload: BRIEFING C2 #46), or for options on the loader's menu.

## Before you start
- A checkout of the nxc repo: `git clone https://github.com/jattree/nxc NXC_REPO`. In this file `nxc.py`, make_nfo.py,
  play_menu.py and catalogue_add.py are the ones in its `tools/`. This repository's nexclash/nxc.py is an older copy for `auto`
  (`nxcout.NXC_PIN` names the commit): never edit it, never give its output to the nxc repo's tools without trying it there.
- `nxc.py` packs with zx0: after one `auto`, `NXC_ZX0_DIR` is the folder `python -c "from nexclash import nxcout; print(nxcout.zx0_dir())"` prints.
- The real loader's test needs sjasmplus on PATH and Python's `z80` package.
- The format: NXC_REPO/spec/NXC-FORMAT.md; the commands: NXC_REPO/README.md, `python NXC_REPO/tools/nxc.py -h`.

## 0. A release in one command
- `python tools/nxc_release.py SLUG --repo NXC_REPO --out FOLDER --dumps FILE_OR_FOLDER`: builds the game, compares it with
  its record, stops on carried pictures (section 5), accepts every dump it can, tries every choice with every dump and on the
  real loader, and writes the .nxc, .nxcr and .nfo. `--help` lists the settings one game may need (words, cheats, menu in play).
- Every patch gets the cheats' menu in play (G+H). nexclash/menuhook.py finds the place for it on the recording and the build, then opens it and
  switches a cheat on and off in OverSpec ($NEXCLASH_OVERSPEC needed); pictures in FOLDER/work. It takes the start from the notes' `- Pace start:`.
  No safe place or no proven cheat: it stops with the reasons. Then: a place by hand (`"play_menu"`, tested the same way), a key the game
  uses itself freed (`"play_menu": {"free": "ADDR:WAS:NOW"}`), or `"no_play_menu"` / `"no_cheats"` with the reason, 5 words or more.
- Nothing may go on inside the hook: the bytes are searched for jumps and addresses into it (also by the checkout's play_menu.py; one without that
  check is refused), and 3,000 frames of the recording run with the hook in and without it must end in one state. A place by hand the search names
  needs `"judged"` in `"play_menu"`: why those bytes are no address.
- It does not see: a hook in the ROM copy, a game that unpacks or moves its code later (play_menu.py's --late, --live, --moved: by hand).
- Keys: whatever the player must press that the original lacks (G+H, SD save and load, mouse, a switch) stands in INF1 `notes` as one passage
  `Keys: ...`, and so in the .nfo. Source: the notes' `- Player keys: KIND: text` lines (NOTES_LINES.md), written for keys seen working. A game
  that saves to SD, has a mouse or an option with a key, and has no such line, stops the release. By hand: `python -m nexclash.playerkeys add`.
- A game the nxc repo has already becomes an update: `--version`, `--changes`; it keeps the published names, files, cheats,
  words, loading picture and menu. `--remake PATCH.nxc` proves the route: the same release again, compared byte for byte.
- It changes nothing in the checkout and sends nothing; its last lines say what to run there.
- One patch, several dumps: `python -m nexclash.nxcdumps PATCH.nxc KNOWN DUMP... -o OUT.nxc --tool NXC_REPO/tools/nxc.py`.
  Snapshots of one game differ in variables, the stack and the screen: where they do, the patch carries the build's bytes
  (`SIT1`), at most 8,192 for all together (the format's limit, never raised). Over it a dump is refused, with its count. A .sna
  is refused too: the loader on the Next does not read one.

## 1. Build options as menu toggles
- Give each option ONE byte of its own (hook RAM or the hook page), read at run time. Each variant is
  then the base build with that byte changed: the same length, no two options on one byte, which is
  what a toggle must be (NXC-FORMAT "Toggles").
- Build every variant and diff them against the base byte by byte before packaging.
- Variants built by calling the engine's `build()` directly miss what `auto` adds last
  (`finish_outputs`): apply `z80tonex.automap_off` to each, or the patch starts with DivMMC automap on
  (Cisco Heat 1.0, fixed in 1.1). An engine that packs its own .nxc inside `auto` does it before
  `finish_outputs` too (Winter Sports 1.0). Check: the variant with the bare build's options equals the
  record's MD5; the applied builds hold `automap_off_code`.
- Display-only options are kind 3 (`--toggle "Name=VAR.nex"`); one that changes game logic is kind 4
  (`--toggle-logic`, plus a `toggle_N` proof line). Without rules a menu lets two be on at once;
  `--no-cap` lifts that when any combination plays.
- Verify each variant's own state on at least one recording. Name toggles by what the player sees (at most 25 characters).
- Options belong in the patch, not as extra builds: one patch, one menu.
- A fix to a published tape-target patch: keep every earlier hook address (new code after the last table,
  same-length call swaps). A moved hook changes the game's site bytes, which come from the player's tape,
  and `automap_fix.rewrite` refuses that bank; otherwise the hook page is rewritten in place (Cisco Heat 1.2).
- A whole other build of the same length and bank layout can be a toggle too: `auto` packages what the
  engine declares in NAME_outputs.json "toggles" (Hard Drivin').
  Two options that share no byte but must not be on together: "excludes": [[A, B]] there; a name no option has is an error.
- A new default and a new toggle on a verified release (Turrican II 1.1): the old default still builds (its MD5 the
  release's), the new one is it plus its own bytes, counted by place; the toggle's code goes in space the old build leaves free.
- A toggle with a lot of data over a published release (Green Beret 1.4 test, Painted scenery: 48,606 bytes): it may
  not add banks, so its code and packed data go in pages the release lists and leaves zero in every colour build,
  and buffers in banks used only at run time (a 1MB Next has 0-47); no byte Enhanced writes, so both combine. Alt
  ROM bytes past a build's own hook range go into Sinclair's ROM copy (bank 47 page 95): the stub copies the hook
  page only up to the build's register block (games/green_beret.md "Painted scenery").
- `Clean scenery` (card patch.clean-scenery) is the colours line, not a toggle: a colour set may bring a bank of its own, a
  toggle may not. The default build lists nothing for it. That line holds one choice: a game with Enhanced colours offers a
  third set with both. Declare it with `cleanscenery.outputs(BUILD.nex)` in NAME_outputs.json, and each toggle's build with it on.
- Only two looks, painted or original (no plain sprites): a colour line starts [OFF] on every menu and rules
  never touch the main line, so the base is the build with every hook site back to the game's bytes and the
  one colour set (`--colours "Painted=BUILD.nex"`) puts the jumps back (RoboCop 1.0: Enhanced colours off =
  the original; check each combination on the Z80 harness).

## 2. A tape target
- `nxc.py make BASE.nex GAME.tap --start START.z80 --tape-bank N,N -o OUT.nxc`: the start is the
  snapshot the build was made from (an RZX's embedded snapshot is fine); `--tape-bank` names the extra
  banks that hold a multiload's blocks, so the tape supplies them too. The tool prints what comes from
  the tape and what is carried (sites, at most 8,192 bytes; Cisco Heat 61,044 and 3,096).
- A packed tape (its loader unpacks the game, so the unpacked game is on no tape): a start at the end of the tape
  carries everything the unpackers made. Start at the loader's own entry instead (`tap2sna.py --start ENTRY`), keep
  the loader's blocks as extra banks from the tape, replace its block-load routine by a feeder that copies the next
  block, and install the hooks at the loader's final jump into the game, or later if the game's own entry still
  moves its code (Seymour: the installer at the jump writes a second jump into the entry code, after its copy into
  place). Check it in the simulator: the fed run must reach that point with every RAM byte equal to the end-of-tape
  start's own run (Seymour Goes to Hollywood, 2026-11-29: 565 bytes carried instead of 19,936; games/seymour.md).
- A packed tape whose unpacker is simple, added to a build that keeps its start (Kosmos 1.1): model the unpacker, copy every
  literal byte from where it reads it, carry only the rest: 4,352 bytes where the 16-byte search left 8,307
  (`kosmos.packed_table`, `add_tapes`). Tapes whose block numbers differ need a table each.
- A conversion whose unpacker makes what the tape holds raw (R-Type: Rtype.z80 unpacks levels the tapes store
  plain): a start with the raw blocks in the unpacker's banks and the rest as extra banks, a copy at the unpack
  call; first check the build's own art from both is equal (R-Type 2026-12-01: 587 bytes carried, not 79,829).
- Three layers (owner, 2026-12-01): start + delivery = TAP1, applied with the fix on AND off; SIT1, BNK1 and sets
  only with it on. Whatever loads the game without the tape (a feeder, a fetch, the jump to it, the tape prompts' removal) goes in the start,
  carried as residual sites, never in SIT1: the engine's `delivery_tests` proves the start alone (ENGINE_CONTRACT;
  R-Type). A feeder with no absolute jump can be the build's own bytes copied into the start at RAM the game
  overwrites later, the builds unchanged (SIT1 puts their bytes back): Seymour 1.1, t_feed at 0x5E00. A feeder
  that also runs an installer (enhancement) gets a RAM copy without it: Super Tank Simulator 1.2, at 0x5E00.
- A multiload's level change (three layers): our own small loader in the start, in a 128K bank the game never pages,
  reached by a trampoline over the change's dead prompt bytes; `delivery_tests` runs every level load on the start
  alone against the build's own load (Impossamole 1.1: games/impossamole.md). TAP1 fills a `--tape-bank` bank with
  the tape's bytes only (the rest of it is SIT1): a stage header or length the build keeps there goes in the loader's
  own table (Cisco Heat 1.3: games/cisco_heat.md).
- A plain-block TAP can differ from the original tape (Rick Dangerous 2: another loader call, 72 bytes in two levels): compare
  it with the TZX and the recordings; the build keeps the original's bytes, which the patch carries (SIT1).
- Name the folder and patch as the other patches (TOSEC-style title); `--file` is only the default name:
  the loader also finds the game under any name by length and MD5. `--zxdb ENTRY`.
- Another dump of the same release: a tape can be a further target of a snapshot-built patch (its table carries what the
  start has and the tape does not, up to the residual limit). `nxc.py add-dump` refuses a .z80 that differs from the start
  outside the build's own sites; nexclash.nxcdumps takes it (section 0).
- A game on two tapes: `nxc.py make SPRITES.nex SIDE_A --also SIDE_B --start START.z80 -o OUT.nxc`, with `--tape-bank` for the
  banks the later parts bring; another set of the same tapes joins with `nxc.py add-dump ... --also SIDE_B`.
- Targets (owner's rule, 2026-11-30): every target a file a player can get and put beside the patch exactly as
  downloaded: by name and MD5 in the newest TOSEC DAT pack (tosecdev.org; the Spectrum [Z80], [TAP], [TZX] DATs),
  named as that set names it, or in the game's Spectrum Computing (ZXDB) download. A snapshot extracted from a
  recording, a conversion or anything needing a tool first is never a target, and a snapshot made here may be
  an extra target, never the only one (Kosmos 1.0's was, and was called TOSEC: jattree/nxc issue 16).

## 3. The loading screen at ENTER
- `nxc.py set PATCH GAME build_screen OFFSET`: the SCREEN$ data's offset in the .tap. A .tap block is
  2 length bytes, a flag byte, data, a checksum, so the data of the 6,914-byte block starts 3 bytes in.
  It shows before the game is checked, read from the player's own file (`nex` instead shows SCR1, after
  the key is made).
- The owner's rule (2026-11-22): no hold of the screen after loading in the NXC build (Cisco Heat:
  boot_frames 0; the bare .nex keeps 4 s or a key).
- A snapshot target (what `auto` packages) or a tape without a SCREEN$ block has no screen in the
  player's file: stage the screen file beside the snapshot as a record input and build the `_loading`
  variant; the .nxc carries it as SCR1 (Chase H.Q.; Hard Drivin', the user's .scr; Skool Daze: the TAP has none,
  the TZX's turbo block holds it in the clear), with `build_screen nex`.

## 4. Cheats
- The archive .pok: spectrumcomputing.co.uk/zxdb/sinclair/pokes/<letter>/<Title (Year)(Publisher)>.pok,
  linked from the game's entry page (the entry id is its ZXDB number).
- `python -m nexclash.pokecheck SNAPSHOT --rzx PLAY.rzx --pok FILE.pok` first: it reports each POKE that patches no code that
  ran and no value the play code writes, or lands in a table or a pointer, or stores NOP / RET / JR on an operand
  byte rather than an instruction's first byte (suspicious, never passed silently).
- Read each POKE's code, then run it: the simulator from captured states against the plain build. Leave out a
  POKE that does not help the player and say why in `trainers_played`. A skip-level POKE that jumps out of a called routine leaves its
  pushes on the stack: use it several times, then reach game over, watching SP (Bubble Bobble's PAUSE: 4 bytes a
  pause, a crash at game over after three; kept as POP AF / the tune back / POP HL / JP).
- A packed start (section 2): a trainer pokes the start state, where the game is still packed. Give each cheat a
  byte of its own as a logic toggle and let the installer write it over its checked original after unpacking
  (Seymour Goes to Hollywood 1.0). More than four (the toggle limit): trainers that POKE flag bytes the installer
  reads, the same with the fix off (Bubble Bobble 1.0: seven, in its feeder page in bank 4).
- `nxc.py import-pok PATCH GAME.pok GAME -o OUT --only "Name"`; a .pok's bank 8 is the bank paged when the POKE was
  made, not the start's: read the address in every bank first (Where Time Stood Still: bank 0 paged, zeros there, the
  code in bank 3; its engine writes its own .pok with bank 3 named). A POKE in bank 8 at 0xC000+ on a 128K
  game needs `--top-bank`, or the bank named in the .pok (Hard Drivin': code at 0xC000 up runs from bank 0,
  the snapshot is saved with bank 3 there). An engine that writes the .pok (exolon, hard_drivin
  `trainer_pok`) checks each original byte first; compare `nxc.apply(..., chosen=[T])` with the engine's
  own trainer-on build.
- A tape whose table makes banks above 7 gets, with the fix off, the plain .nex (NXC-FORMAT "Clash fix off") only if
  the start leaves its tail a place (88 zero bytes at 0x5B00, or room below SP under 0xC000); else the .z80 without
  them (Bubble Bobble: SP 0xC339, the 128K ROM's routines at 0x5B00, which its start zeroes; the nxc repo's plain_room).
  The plain stub (the nxc repo's firmware/plain_stub.asm) clears NextReg 0x06 bit 4, which on current cores is the
  NMI button only, so NextZXOS's DivMMC automap (0x0A bit 4) stays on: a game that reads keys through the ROM's
  RST 56 / IM 1 scan gets NextZXOS's handler instead and no key counts (Bubble Bobble 1.0's controls menu, JNext).
  Until the stub clears 0x0A bit 4, the game's own code must (Bubble Bobble: the feeder's first call).
  Code that leaves through a ROM byte (a RET after NEXTREG 0x50,0xFF) must find the same byte in NextZXOS's ROM 3,
  which the plain .nex pages, as in Sinclair's: NextZXOS changes the tape routines (0x04AA-0x04C1 among them), so
  Bubble Bobble's exit at 0x04C1 fell into SA-BYTES and saved; 0x0D6A (TEMPS' RET) is the same in both. Model it
  with NEXCLASH_NEXT_ROM set.
- A tape target with the fix off and no plain .nex writes only the start's machine banks with the POKEs, and
  refuses a POKE elsewhere: a trainer the hooks read goes in a byte of those banks (Turrican II: bank 5's
  0x4040, which the game overwrites before reading it, copied to the hooks at boot). The same POKEs land in the fix-on build: any that serve only
  the fix off must be undone by the build's set-up at boot (Turrican II: the main block's handover, pl_p's bytes).
- A cheat in code a tape load replaces needs, with the fix off, code the original runs after every load: carry it
  in a machine bank the game never pages, in the start `make` is given (Turrican II 1.0: bank 1 of the fix-off
  start, `plain_start`; the fix-on build keeps the start's bank and SIT1 puts it back), entered through a stub
  patch and a screen trampoline, with only the arm as TRN1 POKEs (24; a loader holds at least 128). Prove it in
  lockstep against the archive POKE written at each level start, every load path (Double Dragon 1.0: bank 1).

## 5. Text and order
- `--proof-file` takes PRF1 keys only (replay, emulator, hardware, coverage, pace...). INF1 notes
  (`tested`, `notes`, `changes`, `trainers_played`, `cheats_source`, `build_screen`) go in with
  `nxc.py set`, one call each; help lines with `nxc.py help --line fix=... --line toggle_N=...` (two rows
  of 32). Then trainers (`import-pok`), then the nxc repo's make_nfo.py (its tools folder).
- New features: every `- New feature: ...` line of `games/<slug>.md` (a thing the build does and the original does not,
  option or not; up to 60 characters, one phrase, no `;`) reaches the player. `auto` writes them; a patch made by hand or by a
  release command: `python -m nexclash.newfeat add PATCH.nxc GAME [GAME_2] --game SLUG` after the last `nxc.py set`, before
  make_nfo.py; `... check PATCH.nxc --game SLUG` fails on a line the patch lacks. They are INF1 `notes` ("New features: A; B."
  first: NXC Games' detail card, key I, "What it changes"; the .nfo's Note) and the main line's help on the patch's menu.
  `changes` stays the history of versions. Busy scenes without the slowdown: card patch.steady-busy-scenes. Not a new feature: colours, outlines, our own faults repaired, trainers.
- A patch carries no finished pictures of the game and no other game data: pictures are made at start-up from the player's own
  copy (nexclash/startpics.py). `python -m nexclash.derived BUILD.nex --game START.z80 --record SLUG` measures a build or a patch and
  writes the numbers into the record: copies, pictures in any bank (the game's own too), masks and outlines made from them. What
  nothing explains is listed bank by bank: look there. Title-screen bytes are part of patching; a table the build makes from
  numbers alone is known, or named with `--own BANK:FROM-TO="where it comes from"`.
- `python -m nexclash.derived --release` (CI runs it) looks at the records a branch changes. A new game or version with 1,024 bytes of
  pictures or more and no `--why "..."` in its record fails; fewer, masks, 32 KB that nothing explains, or nobody measured it: a warning.
  `auto` puts one sentence in the patch's notes (`Pictures: made from your own copy of the game when it starts.` / `Carries N bytes
  made from the game.`): do not take it out.

## 6. Checks before committing
- A rebuild's .nxc (`auto --no-record`) carries the record's verified proof only if the report has no line starting
  "Verify": nxcout.proof takes `Verify    : not requested` as this run's replay (Where Time Stood Still prints
  `Replay    : none in this run` instead). Read the PRF1 replay line of the pair you send.
- In NexClash, nxc.apply_enter and nxc.original_with_pokes on a stock-graphics patch need firmware/pakstub.bin, which is
  in the nxc repo only: check the Original graphics set with nxc.apply there (Where Time Stood Still).
- `nxc.py PATCH GAME --bare [--toggle T]...` must equal each variant's MD5; try toggles together, a
  trainer, the menu .nex and `--original`.
- The game's own set-up menus, every choice (controls, define keys, one and two players), to play on the builds, the fix on
  and off, and the fix off started from NextZXOS (JNext). Gate it in the engine (Bubble Bobble 1.0 did not).
- The real loader on the nxc repo's Z80 harness (tests/nexclash_harness.py, as
  tests/test_nexclash_build_screen.py does): the menu's lines, the screen before the game check, each
  toggle, all together, a trainer, fix off. OverSpec
  runs an .nxc as the .nex that carries its menu, where the main line is fixed [ ON] by the format: a scripted
  fix-off there does nothing (RoboCop 1.0); test fix off on the harness or with `nxc.py --original`.
- The repo: patches/<folder>/<name>.nxc + .nfo and one patches/manifest.tsv line (patch, title, game
  file, patch MD5; the repo stores LF). Commit `feat: <Game> 1.0` with what was verified and what was not.

## 7. Delivery checklist (an `auto` pair for the catalogue)
Each line is a check on what the player gets, not only on the toolkit's runs; a game is delivered when every line holds.
- Inputs first: the start snapshot, one recording that reaches the late game, every release tape. A work folder with
  its env.sh; a worktree from the latest main (fetch first).
- In every build offered: the G+H in-game menu (asm/pause, docs/PAUSE-MENU.md); the notes say G+H opens it in play.
- Trainers: the archive POKEs, each original byte checked in the game's code; a `.pok` beside the snapshot.
- Languages: English is the default build, every other language (the original's too) a language set
  (`a.nxc_language_profile`, docs/formats/NXCR-EXPORT.md). Text assets carry `-en` / `-es` / `-ru` IDs.
- Shared ingredients and game IDs (`PACK_GAME_ID`): `jattree/nxc-common`, private; its rules in
  docs/formats/NXC_COMMON.md.
- A monochrome game (no colour to clash): the hardware-sprite build alone, no Original graphics choice: leave
  `stock` out of the language profile and declare no colour set (owner, 2026-12-08).
- Release tapes: each accepted through `nxc.add_target`, every build and trainer checked with each.
- INF1 `tested` set by the engine's packaging step (how it was tested; "not yet played on a ZX Spectrum Next" when
  so): the nxc repo's tests refuse a published patch without it.
- Recipe: every mapped asset decoded the way the game draws it and looked at (a sheet of all of them), not only
  compared byte for byte; a figure drawn in parts mapped as its parts; the loading picture; the trainer table.
- Quick runs on the recording's start and on a late cut (PLAYBOOK 6, "Iterate fast"); profile the verifier on
  1,500 frames before the full run (simulators from simpool; the replay in chunks with nexclash/chunkverify.py);
  then the one full verification and stamp, the ROM-path cache off.
- The pair from a full `auto` with `--tape` (or `--no-record` after the stamp: its PRF1 replay line must be the
  record's verified one); started in OverSpec through the NXC menu: its lines, a language, a trainer, G+H in play.
- Publishing: a NexClash PR (main merged in, `python tools/prepush.py` passing: every CI step, the
  rebuild checks the merge asks for); then the nxc repo's `tools/catalogue_add.py add` and, after merging main,
  `recount`. A release is the owner's call.
