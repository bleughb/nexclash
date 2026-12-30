# abadia_del_crimen (128K, isometric monastery adventure, one-colour play window)

Techniques: `patch.pixel-ownership`, `patch.xor-overlay-keep-ula`, `patch.pace-limiter`, `detect.pacing-structure`

## Next session
Branch nxb-abadia (2026-12-16): 1.1 with the painted rooms in a .nxb beside the patch. The record now rebuilds every
build the release carries (inputs: the snapshot, both .tzx releases and the 410 painted inputs under
reference/abadia_del_crimen/assets/; outputs: the 11 .nex and the .nxb). Waiting on: the owner's KS3 play of the test
copy (test/La Abadia nxb); the Russian text_by credit (his call); a .NEXCLASH loader that fills in a pack's path; the
assets and both tapes into specnext/reference/abadia_del_crimen; then `selftest.py --game abadia_del_crimen --verify
--stamp` (the verified stamp is 1.0's) and stage_close. evidence/2026-12-16-nxb-abadia: the round trip, the coverage
check, the OverSpec cases, the release script.

Record and rebuild (2026-12-23, settled 2026-12-30): the record's MD5s are right. The front end's text pictures (pages 58-60,
68-73, 76) are laid out with Pillow's Raqm; a Windows Pillow has Raqm only when a `fribidi-0.dll` is on PATH (GIMP, Inkscape and
FreeCAD ship one). Without it the words sit a pixel apart and every sprite build has another MD5 (plain and .nxb do not); with it
all recorded files come out, and `_ttf` now warns when it is missing. A release zip has no Noto Serif and no art, so `patch` stops
there: use the published patch.

## New features
- New feature: In-game menu: press G and H together in play
- New feature: English text, Russian too (option Language)
- New feature: Music off (option)

## Owner decisions
- 2026-12-08: "both games are monochrome, we we need to turn the game into hardware sprites, build out the nxc/nxcr for
  both with the poke ... build out the translation for english from spanish. both should be in the menu"; "theres no
  colour clash to fix"; "we also need the huds in the nxcrs as well". Languages by the new standard: English the
  default build, Spanish (the release's) a language set. No Original graphics set: "enhanced colour is not colour clash
  fix"; "if users wont notice the difference no need for a nxc option".
- 2026-12-09/10: Enhanced colours for the whole play window, not only the figures ("why arent you giving me the whole
  colour enhanced?"); Adso and the monks each one look; the rooms painted whole ("flips or scrolls, the flattening and
  painting the rooms/levels as a complete item and not piece by piece"), aged ("things need texture and weathering";
  "thats looks a LOT better!"), brown stone; figures "Pink free"; the loading picture held 4 s or a key.
- 2026-12-15: "Enhanced Colours are Sprites and indivudals items in the scenery not the blanket painted backdrop": the
  rooms' pictures are their own option, Painted scenery, from a .nxb.
- Extensum (2016, Daniel Celemín and Manuel Pazos; music David Cañadas): figures' colours, objects and two themes used
  with permission, credited, never sold. Russian letters after Sunsoft's (1994), credited.
- Mine, not the owner's: the English and Russian wording (our own translations); text_by not set.

## Snapshot and start (0b)
128K, PC 0xBFBF, IM 2 (I 0xBE, vector 0xBEFF -> 0xBFBF -> 0x67FB), DI, SP 0xBFB0, border 0. 7FFD 0x1C: ROM 1, bank 4 at 0xC000, shadow screen (bank 7) displayed. Plain .nex: compact tail at 0xBF60; boot not simulated (128K). Printer buffer 0x5B00-0x5BFF holds code that runs (123 bytes executed): the build needs keep_printer_buffer.

## Suitability and coverage (stage 0)
Moving figures: yes (gate pass; survey GATE OK on 15,001 frames after the survey learned which screen is shown). Play window 256 x 160, one ink on black; text line and panel below it.

## Observations (basis; scope: the first 6,000 to 15,000 frames of this recording)
- observed: the game shows bank 7 all the time, never bank 5; code runs in bank 5 from 0x4000 and in the printer
  buffer. 7FFD only ever 0x1B, 0x1C, 0x1F (set by 0x8DD1-0x8E09). No read or run below 0x4000, no HALT
  (probes/mem_probe.py).
- observed: the interrupt handler (0x67FB) touches slots 2 to 5 only, 26 bytes of stack, saves IX.
- observed: sprite records, 20 bytes each from 0x68C7 (0xFF ends, 0xFE unused; +0 bit 7 redraw, bit 6 buffer made;
  +1,+2 position, +5,+6 size; +12..+17 the rectangle's corner, size and buffer).
- observed: the sprite update 0x875F sorts the records by depth; each rectangle gets a buffer in 0xB600-0xBDFE, cleared
  (0x886E/0x8870), filled back to front: tile layers (0x8C35; a tile 16 x 8, 32 bytes of mask and ink pairs at 0xE000 +
  32 * tile in bank 4, drawn by 0x8DAA) and the figures (0x897C-0x899D: a byte is 4 pixels, mask and ink nibbles by the
  tables at 0xC800 / 0xC900). 0x8A6A copies each buffer to the screen (0x8AA8), clipped to the window.
- observed: room tiles go straight to the screen at a room change (0x8D88, 0xDB00 + 32 * tile in bank 7; 0x553A draws
  the whole window).
- observed: one update 320,973 T (median, 4.5 frames), up to 523,097 T; updates 4.7 frames apart: processor-bound.
- observed (probes/own_probe.py, 1,433 copies): an owner bit beside every buffer bit (set by a figure's opaque bits,
  cleared by a tile's, the darkness 0x8A4D and the clear) gives clean figure cut-outs, behind arches too.
- observed: other code uses 0xB600-0xBDFF as scratch (0x8359, 0x751A, 0x4687, 0x67E0, 0x83B7, the pathfinder's stack
  at 0xBDFE): every record's buffer is cleared before it is drawn.

## Feasibility
- Pacing: no frame sync (no HALT; an update lasts 4.5 frames, the next starts 0.2 frames later). Hook time is
  slowdown, so hooks run at 28 MHz and the update waits out the original's time.
- Removal: none. The buffer, the screen and every game byte stay the original's.
- Memory: the game never reads or runs the ROM and selects only ROM 1: veneers in alt ROM image 1, a hook page at slot
  1 while a hook runs, interrupts off (the handler never touches slots 0, 1, 6, 7).
- Experiment: "figures can be told from scenery after the game's own back-to-front draws" -> probes/own_probe.py ->
  cut-outs whole figures, no scenery, occluded parts missing: met on 60 sampled and the 20 largest copies.

## Patch plan (STANDARD 4-5)
- Chosen: patch.pixel-ownership (owner plane beside the game's buffer) with patch.xor-overlay-keep-ula's rule: the ULA
  keeps every original write; the colours sit in front (1.0: sprites; 1.1: Layer 2).
- Rejected: patch.scratch-redirect (tiles and figures share one buffer in depth order); comparing the buffer with a
  figure-free one (a figure's ink over scenery ink stays scenery: speckled figures).

## Design (1.1)
- Display: Layer 2 (16K banks 20-22, y x 256 + x) in front of the ULA, clipped to the 256 x 160 window; no sprites (1.0
  had the figures as 4-bit sprites from the owner plane). Buffer colours: a tile by LDIX rows from its colour pages
  (TT_PAGE 46, 0 transparent), a figure byte (fcol, 0x898C) through the colour table (pages 30-37: four colours for
  every byte of bank 4), the clear and the darkness the paper; each copied row (col_rect) into Layer 2; the window
  clear (hooked at 0x5551, where 0x553A's entry and the JR from 0x5533 meet) and the room tiles (8D6B / 8D72 CALL NZ
  8D88) into Layer 2. The owner plane still cuts the figures out. The menus hide Layer 2 (port 0x123B).
- Turning and reflection: 0x7053 mirrors a figure in place; mirror_body reverses its colours in the table.
  local.figure.copy 0x94A0 notes a copied figure (fslot_put); fcol gives a copy's byte its source's colours.
- Painted scenery: the room's picture from the .nxb (draft 1.0, docs/formats/NXB.md; 92 entries, kind 0, the game's
  room numbers, codec nxc.layer2-256x160-zx0@1: five 32-line strips, an empty one all PAPER; fits rooms.611814ed). The
  shared reader (lib/nxb_reader.asm) on page 74 (even: its path area must be in a 16K bank's first 8K), buffers 78-79;
  sd_room asks for the entry, checks its CRC, unpacks it at the window clear; pic_show copies it to Layer 2 at the room
  draw (8CE7, lit rooms; the dark library through the lamp); col_rect puts each row's picture back and the figures over
  it (LDIRX skipping PAPER); the darkness is black. A room the pack lacks or fails shows the game's own tiles. INF1:
  `nxb=la-abadia-del-crimen-1988 rooms.611814ed 2 37:1024`, ending at byte 191 of 252. NEXCLASH_PACK_PATH bakes a
  path (test builds only).
- Night: site 7D4F (the game's window colours, 7D45 day / 7D4A night): the night's palette (night_colour) or the day's
  into Layer 2's first palette; unpainted, the game's own paper and ink.
- Pace: the update (0x879B to its one exit 0x8796) at 28 MHz in a K window (K = 104); a 24-bit target, the small hooks'
  time credited by count (a figure byte 64 + 52/4 sixteenths, a tile 645, a darkness block 68 + 169, a row 50 + 94/64 a
  byte), waited in parts of at most 0xF000 (wait_long); the tile and darkness hooks read the clock every 8th run, the
  figure byte every 32nd; the clear and the darkness fills are nest windows.
- Music (six songs: the two parchment themes after Extensum's, night, bells, two days): each song the register stream
  of its model, 1024-frame zx0 chunks with keyframes in SONG_PAGES, the player in page 89; h_music at
  local.isr.sound 0x6805 plays AY 2/3 at 28 MHz in a nest window when no hook runs (R_MUSIC); the hour 0x6831, the end
  0x7A8C. Music off is a toggle (INF1 toggle_on_1).
- Front end: the tape's loading picture held 200 frames or a key, the story scroll (masks in pages 70-73), the title
  and controls page (zx0 in SCREEN_PAGES 58-60), a start menu; G+H in play: the pause menu (Infinite obedience 0x961C,
  Infinite days 0x956C, redefine keys) at the update's end, its own stack, the AY muted and restored.
- Languages: English the default (a new dictionary and phrase table in the release's pool, one pointer moved, the fixed
  strings at their lengths, the hours); Spanish the release's; Russian our own, the font in the alt ROM at 0x3D00
  (local.font.base 0x779C), Cyrillic from 0x5B, the menus in the same font. Not translated: "S:N", the panel's Gothic
  "Dia" / "obsequium".
- Builds: plain; Enhanced colours OFF / ON, each English, Spanish, Russian; Music off and Painted scenery, each OFF
  / ON; the .nxb. A .nex listing banks above 47 sets header byte 8. Sites: docs/sites/abadia_del_crimen.json.
- Releases: the snapshot and Opera Soft's [a].tzx and [a2].tzx (build_screen 447, at most 21,504 bytes of start state
  not on the tape); the [a].tap (its picture at 410) left out; the MCM re-release, [a3] and [m] refused.
- Recipe: every asset the options and the pack add (175 mapped, 95 pending: the rooms and the phrases), every hook and
  switch a feature, PAGE_MAP for every page above the game's; NEXCLASH_ASSETS_FROM rebuilds every build and the pack
  from an export. The songs (no codec) and the Noto Serif lettering are still read from their folders.
- Record: the painted inputs (art, paint, rooms, hud, music) are staged under assets/; an audited run packs the rooms
  itself (the zx0 cache in ~/.cache is no input).

## Results
- 1.0 (2026-12-08; `stamped: abadia_del_crimen (verified)`, twice): the whole recording (277,028 frames) IDENTICAL,
  408,903 hook runs, 44,148,746 sprite pixels compared, pace +0.42% over 581 timed updates; unit and menu cases PASSED;
  10 of 10 broken builds caught. Builds: plain 7b6635c9, sprites cd5b5fd3, sprites (Spanish) dcb4fc14; .nxc sha256
  a123a35dceea, .nxcr a6b4d51b3d15. The replay in 24 chunks side by side: 204 seconds instead of 61 minutes.
- Enhanced colours (2026-12-09, the figures): the whole recording IDENTICAL, pace +0.25%, 13 of 13 caught; the whole
  window: IDENTICAL, 14 of 14 caught, pace -0.94%.
- 1.1 with the .nxb (2026-12-16, fd9b8f2c): full auto PASSED: the whole recording IDENTICAL with Enhanced colours,
  Painted scenery and the Spanish text (607 rooms read from the pack as the card gives them, 594 pictures shown) and
  with Enhanced colours alone; 537,418 hooks run, 9,418,510 sites met; pace +1.00% and +1.43% (limit 2%); unit cases
  PASSED; 23 of 23 broken builds caught. OverSpec under NextZXOS (the test copy, nxc main's loader, the [a].tzx): on,
  the rooms 23, 22, 21 painted, every entry passed; off, the game's rooms; the pack missing, the game's rooms, no hang.
  The recipe both ways: 270 assets exported and read back the same, the rebuild from them .nxc and .nxb identical;
  every byte the builds change is an asset, a hook site or a page PAGE_MAP names (0 unexplained). Each pair of builds
  differs only in its option's or language's bytes; the English and Russian text read back IDENTICAL by the game's
  rules.
- Record rebuild and re-verify (2026-12-16, declared inputs only, both tape sets; no stamp): the 11 .nex and the
  .nxb as recorded; the whole recording IDENTICAL on Enhanced + Painted scenery + Spanish and on Enhanced alone,
  pace +0.73% and +1.00%, 23 of 23 broken builds caught.
- Phrase tables (2026-12-16, dba320ab): masked in every view that shows them. nxc's release check (PR #78's tools)
  on the kit: 25 views, 270 exports, 0 pending, no warnings; only the .nxcr changed. One phrase a language edited
  through nxc's tools reaches all 24 views that are not plain; the toolkit's build of the same edit gives the same
  25 views and .nxb (the .nxc differs only in INF1's nex_md5, which nxc's save leaves at the unedited build's).

## Hardware checklist
1. The .nxc with the game file: the loading picture, the story, the title; play starts in the first room.
2. Walk behind columns and arches: the figure is cut where the original cuts it.
3. Room changes and the spiral wipe: nothing left over.
4. Night with the lamp: figures dark where the original's are; the night's colours.
5. Pace against the Spectrum in a quiet and a busy room (several monks).
6. G and H in play: the menu, both trainers, redefine keys, resume with the music back.
7. Enhanced colours, Music off, Painted scenery (the .nxb beside the patch; renamed: the game's own rooms), and English,
   Spanish and Russian.

## Lessons
- [none: only "New feature" lines were added, from facts these notes already held] process: nothing tried here; the lines tell the player what the build already did
- [tool nexclash/survey.py] A 128K game that shows the shadow screen from the start and never the normal one (7FFD bit 3) keeps its own code and data in bank 5 from 0x4000; the survey, the gate and the preview counted every write there as a pixel write. Now a write to 0x4000-0x5AFF counts only once the normal screen has been shown, and the preview draws bank 7 when it is shown.
- [kb lesson.k-window-target-saturates] `hlib_pace_waitk`'s target (window lines x K) saturates at 0xFFFF sixteenths (4,096 original lines, about 630 window lines at K = 104): late updates waited short. Now a 24-bit target, the credits off it, waited in parts of at most 0xF000 (wait_long); the library unchanged.
- [kb lesson.pace-window-needs-tick] A reading more than a frame after the last loses that frame: in the lamp-lit library (from frame 239,000) one update ran 545 lines between readings and ran 59% fast. The tile and darkness hooks now read every 8th run (TICK_N).
- [local: this engine's credits by count] A credit per run undercounts a hook whose work grows with a length: the copied row (now 50 a row + 94/64 a byte, measured 1 to 32 bytes), the clear and the darkness fills (now nest windows).
- [doc docs/LEARNINGS.md §2.1a Finding the code and the figures (analysis)] A JR at 0x5533 enters the window clear at 0x5551, past the hook on its entry 0x553B: sprites left on show in 42 late frames. The hook moved to 0x5551; the lesson on every CALL/JP into a hooked routine now names JR and DJNZ.
- [doc docs/PLAYBOOK.md §6. Verify (differential test)] The darkness hooks' R constants were placeholders because the quick runs never met darkness; the full run reported 17,155 R differences. List the kinds the quick run never met and quick-verify a cut of the long recording's late part (media/tail239.rzx).
- [doc docs/LEARNINGS.md §2.6 Process / tokens (this sandbox)] The reference run built a SkoolKit simulator at every compared hook (`simpool.machine` without copy=True): pooled, 1,500 frames took 18 seconds instead of 179.
- [kb lesson.verify-in-chunks] The whole recording replays in chunks side by side (verify_parallel: rzx.cut, 1,500 lead-in frames not counted, counts merged): the same counts; the whole recording's replay 204 seconds instead of 61 minutes.
- [tool nexclash.nxcout] The packager required an Original graphics build beside every translation; `stock` is now optional in `language_options` and `verify_languages` (a case in tools/nxcr_checks.py); no existing build changes.
- [local: this game's two-part figures] The figure list held two sprite-buffer contents as graphics and fourteen heads sized as whole figures: a figure whose entry has bit 7 of byte 11 clear is drawn in two parts (0x89A5), 10 rows from IY+7, the rest from the body table at 0x8713. Found by decoding every entry at two bits a pixel; now 45 entries.
- [local: this engine's module] The front end's `KEY_NAMES = 'ABC...'` shadowed the keyboard table KEY_NAMES: key_cases indexed a string and the unit cases never ran. Renamed LETTER_NAMES.
- [local: this engine's checks] colours_only had not learnt ENH_PAPER: the window paper's pair differs between OFF and ON by design. It now allows it, the code page's colour switches and the pictures' banks.
- [local: room_lock.py, exports/room_paint] The lock flattened room 12's shaded walls as "invented openings": darkness was judged against every pixel of one flat colour, and the dark grey is both mortar and faces in shadow. Now against the painting's own light around the pixel (5 x 5 mean), an opening compact and doorway-sized; room 35's invented door still caught.
- [local: this engine's memory] Budget a picture engine's memory from the final art, not the pilot: the aged rooms came to 2.4 times the flat ones. Best-fit packing and the front end's screens packed found 9% more room.
- [kb lesson.nex-header-bank-byte: the pages above 47 here too] z80tonex.write_nex writes header byte 8 = 0 whatever the banks; a set adding banks above 47 must set it (the packager compares extended_header). Stock Car 3D, Chase H.Q., Inferno set it by hand too (backlog: a shared fix).
- [local: the negatives] A broken build is "caught" when its pace is beyond the limit; in a quick run whose own pace already is (the opening), a build whose fault never runs looks caught. neg_lcol is left out with the pictures.
- [kb lesson.simulator-ldir-one-iteration: a patched LDIR met once per byte] An LDIR at a patched site is met once per byte by the replay: take the first hit only (fcont), or the model notes the copy's last byte.
- [local: this engine's code page] The code page's state has a fixed ORG; moving it up a page gave the code room; routines run only with the code page can leave the veneer block.
- [local: this engine's interrupt hook] A hook in the interrupt must run in a nest window when no other hook runs: inside the update's pace window its time counts as the game's work, scaled (+3.3% pace; quick runs did not show it).
- [local: this engine's Patch reads its profile at every build] Never edit the hook source while a full auto runs: its workers would verify other code than its builds.
- [local: this release's text layout] A recipe's text assets must stop where the game's reading stops: the Spanish dictionary is followed by 76 bytes nothing reads, which nxc's release check refused as unmapped glyphs. Count the words by the phrases' word numbers and the phrases by their ends.
- [local: this engine's packaging] build_screen was set once per accepted tape, so the last tape's offset won: 410, the .tap's, for the two .tzx releases too (1.1 test build 5). The release the recipe names sets it; a release that disagrees is not accepted.
- [local: this engine's page plan] The pack reader's path area must lie in the first 8K of its 16K bank (the loader writes it through one 8K window): choose the page even, and say so where it is chosen.
- [local: this game's three translations] Translations: a Context column from the first draft; % or an invariant word where a raw number is printed; one register across every table; check the source beside an English pivot; draw every letter of reserved font slots.
- [tool nexclash.nxcr] A pending asset's bank bytes were not masked in the views that show them (only the features' mapped assets were): nxc's release check warned for the three phrase tables in every view, and an editor refused their edits. nxcr.create now masks an editable pending asset's spans in every view its owner reaches (3D Stock Car's engine-pitch table too).
- [local: this record's outputs] The engine's report prints each build's MD5 before the build core's last step (automap off, every .nex) rewrites the file: a first record update took them from a folder read while the run was still going. Take a record's outputs from the files once the run has ended.
- [tool selftest.py] A record's assets could not keep folders of their own: stage copied each to assets/<name> with only assets/ made. It now makes the name's folder (checked by reference_pack.safe_relative), so the painted inputs keep art/, paint/, rooms/, hud/, music/. The same rebuild read the engine's zx0 room cache in ~/.cache, no input of the record: the engine skips it when NEXCLASH_INPUT_AUDIT is set.
- [local: the only engine that draws its pages from a TrueType font] failed: the record's MD5s, made where Pillow has the Raqm text layout, cannot be rebuilt on a Windows PC: Pillow without fribidi lays words out a pixel apart. Sign: every sprite build differs, the plain build and the .nxb do not, only text pages change.
- [tool nexclash.abadia_del_crimen] worked (2026-12-30): with a fribidi-0.dll on PATH the recorded MD5s come out on Windows; the engine warns when Raqm is missing. The note alone did not stop the same failure in a later full rebuild.

## Friction
- reuse: [tool nexclash.pausemenu] the in-game menu's pictures, their unpacking and a keyboard script for menu cases, written here as a shared module (no game in it).
- retries: [kb lesson.k-window-target-saturates] the first full verification (70 minutes) failed on three things the first 2,000 frames never reach: the darkness hooks' R constants, a JR past the window-clear hook, and the pace window late in the game. Fixed and re-checked on a cut of the late part (media/tail239.rzx) before the second run.
- environment: [none: SkoolKit 10.2 needed a second venv, ~/Dev_Projects/nexclash/intake/venv-2026-12]
- hand-rolled: [doc docs/PLAYBOOK.md §6. Verify (differential test)] cutting the recording's late part and quick-verifying it was done by hand (`rzxplay.py --stop N IN OUT`); the playbook now says to.
- scratch: [none: the scratchpad scripts (a verify of any recording cut, per-site hook timing, the row hook timed at 1 to 32 bytes) read this engine's verify; dropped, the engine's own report gives hook time per kind]

## Technique use
- patch.pixel-ownership: used: the owner bit beside every buffer bit, carried by the copy to a screen-shaped plane
- patch.pace-limiter: corrected: its K window's 16-bit target saturates (lesson.k-window-target-saturates; the card is at its word budget)
- detect.pacing-structure: helped: the update's one entry with something to draw and its one exit
- patch.xor-overlay-keep-ula: used: the screen stays the original's and the colours sit in front

## Lesson use
- lesson.pace-window-needs-tick: helped: the late stretch's lost frame was this pitfall
- lesson.exact-time-waits: no help: a K window with counted credits was kept; both ends of the recording within 0.3%

## Stage log
- 2026-12-08 stage 2 (owner-plane sprite engine; four builds (English default, Spanish language set, Original graphics each); in-game menu with both trainers; recipe with figures, tiles, panel, font and both languages' text; quick auto and quick selftest PASSED): 5 retries (verifier-mistake), usage not found (no Claude Code transcript for this folder: --usage TEXT).
- 2026-12-08 stage 3 (the one full verification stamped (whole recording IDENTICAL, pace +0.42%); full auto PASSED with three tapes; first full run failed on late-game paths (darkness R constants, a JR past the window hook, the pace window), fixed; verifier made about 15x faster (pooled reference simulator, chunked replay)): 1 retry (pacing), usage not found (no Claude Code transcript for this folder: --usage TEXT).
- 2026-12-08 stage 3 (menu per owner: hardware sprites only, no Original graphics set (shared nxcout: stock optional in the language profile, NXCR check added); verified stamp again; pair rebuilt (trainers and Language)): usage not found (no Claude Code transcript for this folder: --usage TEXT).
