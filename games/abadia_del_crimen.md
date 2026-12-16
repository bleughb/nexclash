# abadia_del_crimen (128K, isometric monastery adventure, one-colour play window)

Techniques: `patch.pixel-ownership`, `patch.xor-overlay-keep-ula`, `patch.pace-limiter`, `detect.pacing-structure`

## Next session
Branch nxb-abadia (2026-12-16): the painted rooms moved from the .nex's tail to a .nxb beside the patch (below). Waiting
on: the owner's KS3 play of the test copy (test/La Abadia nxb: the path-baked TEST build and the release candidate);
the Russian text_by credit (his call); a .NEXCLASH loader that fills in a pack's path, for the release candidate's
Painted scenery; then `selftest.py --game abadia_del_crimen --verify --stamp`, the record (docs/records still holds
1.0's outputs), stage_close. Inputs as before (env.sh's NXC_ABADIA_*); evidence/2026-12-16-nxb-abadia holds the
round trip, the coverage check, the OverSpec cases and the release script.

## Owner decisions
- 2026-12-08, owner: "both games are monochrome, we we need to turn the game into hardware sprites, build out the nxc/nxcr for both with the poke. then for La Abadia del Crimen we should build out the translation for english from spanish. both should be in the menu. secondly we should mark where all the sprints are and the background for both." Then: "theres no colour clash to fix due to the monochrome state of the originals" and "we also need the huds in the nxcrs as well".
- 2026-12-08, owner: "remember the work we did for leonis's game and also for fred for languages", then "languages need to be using the new language standard/method": English is the patch's default build, Spanish (the release's) a language set, as Fred and El Capitan Trueno.
- 2026-12-08, owner, on the patch menu: "theyre no colour to have a clash with so no reason to have that as an option. we have hardware sprites.", "enhanced colour is not colour clash fix", and "it can be in there but if users wont notice the difference no need for a nxc option". So the hardware sprites are the build and no Original graphics (Stock graphics) set is offered: the menu is the two trainers and Language. Enhanced colours come later from people working from the .nxcr ("the nxcr file you produced are meant to include the information for people to work on those without having to do any ai run").
- Mine, not the owner's: the figures keep the play window's colours (yellow ink, blue paper); one colour pair for every figure; the screen stays the original's and the sprites sit in front; the English wording (my own translation, not the English edition's); text_by not set.

## Snapshot and start (0b)
128K, PC 0xBFBF, IM 2 (I 0xBE, vector 0xBEFF -> 0xBFBF -> 0x67FB), DI, SP 0xBFB0, border 0. 7FFD 0x1C: ROM 1, bank 4 at 0xC000, shadow screen (bank 7) displayed. Plain .nex: compact tail at 0xBF60; boot not simulated (128K). Printer buffer 0x5B00-0x5BFF holds code that runs (123 bytes executed): the build needs keep_printer_buffer.

## Suitability and coverage (stage 0)
Moving figures: yes (gate pass; survey GATE OK on 15,001 frames after the survey learned which screen is shown). Play window 256 x 160, one ink on black; text line and panel below it.

## Observations (basis; scope: the first 6,000 to 15,000 frames of this recording)
- observed: the game shows bank 7 all the time and never bank 5; code runs in bank 5 from 0x4000 and in the printer buffer. 7FFD only ever holds 0x1B, 0x1C, 0x1F (banks 3, 4, 7; ROM 1; shadow screen), all set by the helper at 0x8DD1-0x8E09. No read or execution below 0x4000, no HALT (probes/mem_probe.py, 6,000 frames).
- observed: the interrupt handler (0x67FB) touches slots 2 to 5 only, uses 26 bytes of stack, saves IX.
- observed: sprite records, 20 bytes each from 0x68C7 (0xFF ends the table, 0xFE an unused record; +0 bit 7 to redraw, bit 6 buffer made; +1,+2 position and +5,+6 size in 4-pixel columns and lines; +12,+13 the rectangle's corner, +14,+15 its size, +16,+17 its buffer).
- observed: the sprite update 0x875F: sorts the records to redraw by depth; for each, a rectangle (old and new place, grown to whole tiles) gets a buffer in 0xB600-0xBDFE, cleared (0x886E/0x8870), then filled back to front: scenery tile layers by depth (0x8C35; a tile is 16 x 8, 32 bytes of mask and ink pairs at 0xE000 + 32 * tile in bank 4, drawn by 0x8DAA) and the figures in the rectangle (loop 0x897C-0x899D: a graphic byte is 4 pixels, turned into a mask nibble and an ink nibble by tables at 0xC800 and 0xC900, zero bytes skipped); the tiles in front last. Then 0x8A6A copies each buffer to the screen (0x8AA8, bank 7 paged in), clipped to the window (columns 8 to 71, lines 40 to 199 of the game's grid).
- observed: the same room tiles go straight to the screen at a room change (0x8D88, 32 bytes a tile at 0xDB00 + 32 * tile in bank 7; 0x553A draws the whole window).
- observed: one sprite update takes 320,973 T (median; 4.5 frames), up to 523,097 T; updates start 4.7 frames apart (median). The game is processor-bound: hook time is slowdown.
- observed (probes/own_probe.py, 6,000 frames, 1,433 copies): an owner bit beside every buffer bit (set by a figure's opaque bits, cleared by a tile's opaque bits, the darkness routine 0x8A4D and the buffer clear) gives clean figure cut-outs at each copy, figures behind arches and columns included (evidence/own/own_sheet.png). Rectangles 16 x 32 to 48 x 56 pixels; at most 9 cells of 16 x 16 hold owned pixels in one copy; at most 38 cells are live at once over all records.
- observed: other code writes 0xB600-0xBDFF too (0x8359, 0x751A, 0x4687, 0x67E0, 0x83B7 and more): to be placed (not between a clear and a copy, to be confirmed).
- inferred: the darkness routine and the door and object records behave like any record; not looked at yet.
- unknown: the rest of the recording (271,000 frames); the busiest scene's cell count; where the title scroll and the end screens leave the sprite layer.

## Feasibility
- Pacing: no frame sync (no HALT; an update lasts 4.5 frames and the next starts 0.2 frames later). Added hook time slows the game by the same amount, so hooks run at 28 MHz and give back what they save (the tile draw has constant time and is replaced whole; its saving pays for the sprite pass and the pattern uploads). Budget: an update must last what the original's did within the pace check's limit; to be measured in stage 2.
- Removal: none. No original routine is removed or skipped; the buffer, the screen and every game byte stay the original's. The sprites show, in front of the unchanged screen, exactly the pixels the owner plane gives to figures.
- Memory: the game never reads or runs the ROM and only selects ROM 1, so veneers go in alt ROM image 1 and a hook page is mapped at slot 1 while a hook runs, interrupts off (the handler never touches slots 0, 1, 6, 7).
- Constraint (implementation choice): one owner bit a pixel, no figure identity, so two overlapping figures cannot have different colours in the first build.
- Experiment done: constraint "figures can be told from scenery after the game's own back-to-front draws" -> probes/own_probe.py -> criterion: cut-outs are whole figures, nothing of the scenery, occluded parts missing -> result: met on 60 sampled and the 20 largest copies.

## Patch plan (STANDARD 4-5)
- Chosen: patch.pixel-ownership in its cheap form (owner plane beside the game's buffer), with patch.xor-overlay-keep-ula's rule that the ULA keeps every original write and sprites cover the figure pixels in front. Sites planned: the buffer clear (0x886A), the tile draw's call (0x8CB5), the figure row loop (0x897A) or a pass after it, the darkness routine (0x8A44), the copy's call (0x8A80), and the room draw and non-play screens to hide the layer.
- Rejected: patch.scratch-redirect (the plotters draw tiles and figures into one buffer in depth order; a scratch copy would lose the tiles drawn in front; untested). Comparing the final buffer with a figure-free one (visually exact in one colour, but a figure's ink over scenery ink stays scenery, so a recoloured figure would be speckled; reasoned, not built).

## Design
- Owner plane: one bit beside every bit of the sprite buffers (0xB600-0xBDFF, data page 26 at 0x1800): the buffer clear (0x886A) and a tile's opaque bits (0x8DAA) clear it, a figure's opaque bits (0x898C) set it, the lamp's darkness (0x89DE, 0x8A2B, 0x8A4D) clears it. Each copied row (0x8B2E) carries its owner bits to a screen-shaped plane (data page, 0x0000-0x17FF).
- After each copy (0x8A80) the 16 x 16 cells it touched get a sprite from a pool of 96 when they hold owned pixels (4-bit pattern: 0 transparent, 1 the window's paper, 2 its ink), or give theirs back; new patterns go into sprites not on show and the attribute writes come in one run.
- The update (0x879B with something to draw, to its one exit 0x8796) runs at 28 MHz in a K window (K = 104). At its end the target (window lines x K) is 24 bits, the small hooks' time comes off it by their counts (a figure byte 38, a tile 120, a darkness block 68, a copied row 50 and 94/64 a byte, in sixteenths, measured), and the wait runs in parts of at most 0xF000 (wait_long: hlib_pace_waitk's 16-bit target saturates). The buffer clear and the darkness fills are nest windows; the tile and darkness hooks read the clock every 8th run, so no stretch of an update goes a frame unread. The window redraws (0x5551, where 0x553A's entry and the JR from 0x5533 meet; 0x8CE7; 0x7D84) hide all 128 sprites.
- The in-game menu: G and H at the update's end (interrupts off), the runtime on its own stack, its pictures in page 28, the AY's volumes silenced; Options switches Infinite obedience (0x961C) and Infinite days (0x956C). (The engine still has an original-graphics build, Patch(stock=True), hooking 0x8796 alone; the patch no longer offers it.)
- Named sites (docs/SITES.md): every game address in the module and the hook source comes from docs/sites/abadia_del_crimen.json (45 sites, the release's bytes); the detector accepts by the table's footprint.
- Tapes: the patch also accepts three release tapes (Opera Soft [a].tzx, [a2].tzx, [a].tap), each through nxc.add_target with at most 21,504 bytes of start state not on the tape (20,802 measured); every build and trainer checked with each. Refused (other data): the MCM re-release, [a3], [m].
- Languages (the NXC standard): the default build is English (a new dictionary and phrase table in the release's pool, one pointer moved, the fixed strings at the release's lengths, the hours, the font's W as its M upside down); Spanish, the release's, is the language set. No Original graphics route (owner, 2026-12-08): nexclash/nxcout.py now takes a language profile without `stock`. Not translated: "S:N" (its key is read elsewhere) and the panel's Gothic "Dia"/"obsequium" pictures.

## Enhanced colours (test build, 2026-12-09; branch abadia-enhanced, not committed, not stamped)
- Owner, 2026-12-09: "do all four games if they look good for me to test in the morning with enhanced colours". Built from the paint kit's 45 fixed figures (exports/paint/kit/returned/fixed, 50 colours), passed to every Patch by NXC_ABADIA_PAINT. The test .nxc carries it as the sprite build; a release would offer it as an "Enhanced colours" set beside the plain sprite build (owner, 2026-12-08: "enhanced colour is not colour clash fix").
- Colour table (pages 30-37, 64K): four colours for every byte of bank 4 (its opaque pixels' painted colours from palette 3, or 2 ink / 1 paper as the game's tables 0xC800 / 0xC900 give them; a hole in a painting takes the nearest painted pixel's colour). Pixel k of a source byte lands on pixel k of the buffer nibble (the tables are nibble-symmetric).
- The figure byte (0x898C, fcol): each opaque pixel's colour into a buffer colour plane (pages 38-39, a byte a pixel, (address - 0xB600) x 8 + bit); the table is read through slot 7 (bank 4's upper half, put back as page 9: the figure loop always has bank 4). A source byte below 0xC000 (none in the recording) gets 2 / 1 from L'.
- The copy: crow_body notes the first buffer row and the stride (from the second row: more than G_CNT when the copy is clipped); copy_post copies the rectangle's colours, a row of 8 x G_CNT at a time, from the buffer plane (slot 0) to a screen-shaped colour plane (pages 40-45, offset x 8 + bit) through slot 7 (read with NextREG $57 and put back), inside its nest window. Each cell's 8-bit pattern (sprite n = pattern n, pool 64) is its owned pixels' colours, read straight from the screen plane; others 0 (transparent, NR $4B = 0). The setup loads the painted palette (9-bit) from entry 3.
- The game mirrors a figure's graphics in place when a character turns (0x7053: B rows of C bytes from HL, each row end for end, each byte through the full bit-reverse table at 0xC700, which reverses the 2-bit pixels and swaps codes 1 and 2, both ink). New site local.figure.mirror (0x7053 LD A,(8DFD)): mirror_body reverses each row's 4 x C colours in the table (through a bounce buffer, pcopy), at 28 MHz in a nest window.
- Pace: the figure byte costs 168.2 T (82.5 before); its credit is 64 + 52/4 sixteenths (a sixteenth a byte is 2.7% of the pace: about 400 bytes an update, each x 6.5), and the hook reads the clock every 32 bytes (TICK_B: without it a long run of figure bytes lost a frame, pace -5%). Rows keep their old credit (the colours are in copy_post's nest window).
- Verifier: buffer and screen colour planes modelled from the game's state (col_figure, col_row) and compared whole after every sampled hook; the colour table and bank 4 mirrored at 0x7053 and compared; every figure byte the game reads checked against the mirrored bank 4 ('figure byte not bank 4's'); the sprite layer is 8-bit, an owned pixel its plane colour (or 2 / 1 by the screen bit); slot 7 must come back as it went in. Broken builds added: a colour never written (neg_col), a copied row's colours lost (neg_ccopy), a mirror half reversed (neg_mirror).
- Results: full auto (the whole recording, 2026-12-09) PASSED: 277,028 frames, 415,501 hooks run, 27,063 updates, 50,438 copies, 44,148,746 sprite pixels IDENTICAL (with both colour planes and the table compared), pace +0.25% over 583 timed updates, most sprites on show 36 (pool 64); unit and menu cases PASSED; 13 of 13 broken builds caught; ROM paths as recorded. The first whole run found two things the first 6,000 frames never met: col_rect took a row of colours that ends exactly at the buffer plane's page end (0x2000) for one that crosses it, and its second LDIR then ran with BC = 0 (64K over the code page); and a chunk of the recording starts after characters have turned, so verify starts a chunk's table from bank 4 as the recording has it there (table_now: a painted figure whose rows are all the game's mirror of the start's has its painting mirrored). OverSpec (probes/enh/ab_os_enh.py): after a walk, a turn and a walk the sprites OverSpec holds are the owned pixels in their painted colours and the palette the painted one: PASSED, the .nex and the .nxc through the NXC loader beside the [a].tzx (evidence/os_enh, os_enh_nxc). Test files: ~/Dev_Projects/nexclash/intake/abadia_del_crimen/play_enhanced_TEST (.nex MD5 77b1b7bcc09f, .nxc sha256 8cd1b77393fa).

## Results
- Full verification (2026-12-08, `selftest.py --game abadia_del_crimen --verify --stamp`): `stamped: abadia_del_crimen (verified)`; the five outputs rebuilt and replayed as recorded (3 PASSED, boot OK); 79 minutes with the first verifier.
- Full `auto` (2026-12-08, the whole recording, 277,028 frames), the Spanish sprite build: 408,903 hook runs (8,335,978 sites met), 27,063 updates, 50,438 copies, every register and R at each hook run, 20,098,400,256 RAM bytes, 3,349,733,376 owner-plane bytes and 44,148,746 sprite pixels compared: IDENTICAL; at most 36 sprites on show; pace +0.42% over 581 timed updates. Unit cases (40 site cases at every speed, the pool empty, the three window redraws, the update window at each speed) and menu cases (all four builds) PASSED; 10 of 10 broken builds caught; rom_paths: every byte the game runs as recorded, 5 ROM bytes used. 61 minutes with the first verifier.
- The same `auto` with the faster verifier (pooled reference simulator, the replay in 24 chunks side by side): 204 seconds for the replay, the same frames, updates, copies, rows and sprite pixels, IDENTICAL, pace +0.40%; unit, menu and broken builds by 219 seconds; the shared ROM-path replay 1,026 seconds (cache off); every .nex byte-identical to the first verifier's run.
- Menu changed (owner, 2026-12-08: hardware sprites only, no Original graphics): `stamped: abadia_del_crimen (verified)` again (selftest --verify --stamp, three outputs, 33 minutes with the ROM-path replay uncached). Full `auto` with the tape: 412,341 hook runs, 27,063 updates, 50,438 copies, 44,148,746 sprite pixels compared: IDENTICAL; pace +0.30% over 583 timed updates; unit, menu and broken-build cases PASSED; 420 seconds in all.
- Delivered pair (build/auto5, copied to exports/final and play/; INF1 `tested` set, as every published patch needs): abadia_del_crimen.nxc 54,956 bytes, sha256 a123a35dceea46908c37407baa57aff053cb295e1eecd8749fb8aee58c4e760a; abadia_del_crimen.nxcr 61,186 bytes, sha256 a6b4d51b3d15a797a94c77d61853fb24b2f1553ff30683997652063e8ba58370. Builds unchanged: plain 7b6635c9, sprites (English) cd5b5fd3, sprites (Spanish) dcb4fc14. Menu: Infinite obedience, Infinite days, Language (English default, Spanish); accepts the start snapshot and the three Opera Soft tapes. The recipe maps 45 figure graphics (12 whole figures, the door, 12 bodies, 14 heads, 6 objects; evidence/figures-decoded-2bpp.png), both tile sets, the panel, the hours, the font, both languages' text and the loading picture.
- Quick `auto` (2,000 frames, 2026-12-08), the Spanish sprite build: 18,415 hook runs, 368 copies, 362,430 sprite pixels and every register, R, all RAM and both owner planes compared: IDENTICAL; pace +0.56% over 42 timed updates. 6,000 frames earlier the same with 1,433 copies.
- Unit cases PASSED (every site at every speed, the pool empty, window redraws with every sprite shown, the update window at each speed); menu cases PASSED in all four builds; 10 of 10 broken builds and the menu's control caught; rom_paths: every byte the game runs as recorded, no ROM used.
- Boot: the plain conversion and all four builds, with and without NEXLOAD: registers with R, the 48K the game sees, 7FFD, both alt ROM images.
- Quick auto with the tapes (2026-12-08): PASSED; the .nxc (55,370 bytes) accepts the start snapshot and the three tapes, every build and trainer checked with each; the .nxcr maps 35 figure graphics, both tile sets, the panel, the hours, the font, both languages' text and the tape's loading picture.
- English: 56 phrases read back by the game's rules; shown through the game's scroller (evidence/phrase1_es_en.png). The English and Spanish builds differ only in the translation's bytes and the menu's pictures.

## Hardware checklist
1. Boot the .nxc with the game file: figures as sprites in the first room, the screen otherwise the original's.
2. Walk behind columns and arches: the figure is cut where the original cuts it.
3. Room changes and the spiral wipe: no sprite left over.
4. Night with the lamp: figures dark where the original's are.
5. Pace against the Spectrum in a quiet and a busy room (several monks).
6. G and H in play: the menu, both trainers on and off, resume with the music back.
7. Language: English and Spanish; the NXC menu offers only the trainers and Language.

## Full colour (Enhanced colours, test build, 2026-12-09)
Owner, 2026-12-09: "why arent you giving me the whole colour enhanced?" (the play window, not only the figures); Adso
"coloured as two different charaters": a black novice habit in every frame; the .nxc line Enhanced colours ON/OFF.
- Paintings: exports/paint/consistent (probes/enh/consistency.py from the kit's fixed folder): Adso's six frames to
  one look by each pixel's class (the game's mask / ink tables) and band (head / habit), the 12 shared monk bodies to
  one brown; 256 scenery tiles as painted. 53 colours (palette 3-55 of Layer 2's).
- Design: Layer 2 (16K banks 20-22 = the screen colour plane, y x 256 + x) shown in front of the ULA, clipped to the
  window (256 x 160); no sprites. Buffer colours: a tile (8DAA) by LDIX rows from the tile colour pages (TT_PAGE 46,
  0 where the tile is transparent: LDIX leaves those), a figure byte (fcol), the clear and the darkness the paper; the
  copy (col_rect) into Layer 2's lines; the window clear (553B) fills Layer 2's window; each room tile drawn straight
  onto the screen (new sites 8D6B / 8D72 CALL NZ,8D88) into Layer 2. The screen's tiles are the buffer's (checked).
  The menu hides Layer 2 (port 0x123B) while it is up. The sprite pass is gone (its code made room).
- Verifier: models the buffer colours (tiles, clear, darkness, figures) and Layer 2 (rows, window clear, room tiles),
  compared whole at each hook run; and the game's own pixels beside them: each copied row's bytes and the window at
  each copy and update start must be what the modelled writes leave (catches an unmodelled writer). The buffers
  themselves are not compared whole: other code uses them as scratch between draws (82C5, 67DE, 4687, the pathfinder's
  stack at 0xBDFE): every record's buffer is cleared before it is drawn.
- Pace: the tile hook's credit 645 sixteenths (1,414 T at the sprite build's 2.19 T a sixteenth), the darkness block's
  68 + 169 (calibrated in the lamp-lit library, frame 239,000); ordinary sections +2.0, +1.9, -2.0%; the opening's 41
  timed updates -12.8% and the library's -15.9% at those values... the whole recording -0.94% over 583 timed updates.
- Found on the way: the verifier's LDIX refuses writes below 0x4000 unless the simulator has low_writes (slot 0 holds
  a RAM page here); col_rect's DJNZ out of range; the window clear's owner-plane clear depended on the sprite pass.
- Results (exports/full_colour, auto PASSED): the whole recording IDENTICAL; unit and menu cases PASSED; 14 of 14
  broken builds caught (the darkness one through a chunk at frame 239,000, NEG_CHUNK); OverSpec .nex and .nxc
  (Enhanced colours ON) PASSED, the menu over it. .nxc (probes/enh/ab_onoff.py): OFF cd5b5fd3 (the release), ON 07ba91de.

## Whole-room pictures (Enhanced colours, 2026-12-10)
Owner, 2026-12-09/10: piece-by-piece scenery colour "barely improved"; "flips or scrolls, the flattening and painting the
rooms/levels as a complete item and not piece by piece"; "so the edges need to be the same edges"; on the pilot's flat
fills: "the floors dont look like an old monastery more like a modern building", "things need texture and weathering";
on the aged pilot: "thats looks a LOT better!". Brown stone chosen.
- Rooms: 94 in the floor tables (23841 ground, 23985 first floor, 23993 library; a cell y_hi x 16 + x_hi); 58 and 59
  have empty room records (2 bytes, 0xFF): nothing drawn. Captured by probes/enh/room_capture*.py (SkoolKit, the room
  change entered at 24178 with the place set, 8D88 calls from 8D6B/8D72): 92 rooms. The library's dark rooms (20526 set
  at 24210: floor 22 but its entrance) are drawn only by lamp light: captured with 21658's dark test and 21705's tile-draw
  test jumped over in the simulator (the scenery is the same).
- Art (~/Dev_Projects/nexclash/intake/abadia_del_crimen/exports/room_paint): each room is painted flat in the brown-stone
  palette with the 1987 outlines locked (AGENT.md, AGENT_BATCH.md, check.py), then aged (texture_kit); probes/
  enh/room_lock.py puts the aged picture back on the flat one's exact outlines (each material its own palette by k-means,
  snapped to the Next's colours; the flat painting's face shading; invented openings flattened; floors dithered).
- Engine (asm pics block at 0x3D00 in the code page, past the veneers: the ROM there is its font): the build's rooms
  (rooms_dir: room_NNN.png) are packed as 5 strips of 32 lines each (zx0, a page each at most) from page 90 (16K bank
  45, then 48-111: 46/47 are z80tonex's ROM sources), a directory of 128 x 5 x (page, address) first. pic_get unpacks the
  room's picture (local.room.number) into 5 pages from PR_PAGE 84 at each window clear; pic_show copies it into Layer 2
  at the room draw (8CE7: lit rooms only; the dark library shows it through the lamp's light); col_rect puts each copied
  row's picture back (LDIR) and the figures over it (LDIRX skipping PAPER, which the clear and a tile's opaque pixels
  write); the room tiles (8D88) take no colours; the darkness is black (palette 0). A tile's colours are all PAPER.
- Night: the game writes its window colours from 7D1B (7D45 by day, 7D4A at night, an entry a floor: 0E/0F/02 by day,
  01/03/02 at night). New site 7D4F (LD A,(HL) / LD HL,D800): with pictures the night's palette (night_colour: darker,
  toward blue) or the day's into Layer 2's first palette on a change; unpainted, Layer 2's paper and ink the game's own
  (before, the OFF build kept yellow on blue at night). The verifier keeps the palette as the hooks write it (Model.
  nextreg) and checks it at every 7D4F.
- Memory: flat rooms 3-5 KB zx0 each, aged ~11.7 KB (7.9-14.5; the texture, not the floors' dither: half the colours
  saves 3%): all 92 aged 1,076,822 bytes, so the pictures need a 2 MB Next (owner to confirm). They did not fit the
  130 pages of banks 45 and 48-111 (strips laid one after another also waste about half a strip a page), so (2026-12-10):
  pack_pictures places the largest strip first into the fullest page it fits (best fit decreasing); the front end's
  title and controls page, 48K each and stored raw, are zx0 streams a Layer 2 page each in SCREEN_PAGES 58-60
  (pack_screens; f_screen unpacks them with the code page's dzx0; the models unpack them with nxc.unzx0), which frees
  pages 61-63 and 78-83; and page 89 (bank 44's half past the unpacked picture). 139 pages used, 67,114 bytes free.
- All 92 rooms aged (2026-12-10); 42 and 57 redone (their plain grey floors had come back smooth: their briefs now
  name those areas). Review page: the "La Abadía aged rooms" artifact (day, night by night_colour, 1987, in-game
  mock-ups); folder exports/art_review/rooms_gallery.
- Test .nxc, all 92 aged rooms (2026-12-10, owner: "are you ready to spit out a nxc?"): play_v11_rooms_TEST (.nxc 1,239,577 bytes, sha256 b8ba12ea0809; builds OFF f094e868, OFF es 8ba1ddd1, Enhanced 0cbc96a8, Enhanced es 82a6253c; boot and hold PASSED). The Enhanced .nex now sets header byte 8 ("needs 2MB": build(), as Stock Car 3D) when it lists banks 48-111; without it the packager refused the set ("a set that adds banks must be the same build...": extended_header sets it). On a 1MB Next the NXC menu leaves the Enhanced colours line out (menu_lines at NEXT_1MB). INF1 tested/notes now say test build (2,000 frames) and describe the title; restore "the whole replay" at release. OverSpec through the .nxc, ON and OFF: the start room painted, figures over it, pause menu (probes/enh/ab_os_rooms_nxc.py; the scroll takes no key in its first frames, so it needs ENTER twice). Room changes not walked in OverSpec (the route stays in the start room); the quick replay showed 5.
- Quick checks, all 92 aged rooms (2026-12-10): IDENTICAL (15,073,280 Layer 2 pixels); unit, menu, hold and front
  PASSED (title and controls page unpacked and compared); Languages and Colours YES; 18 of 18 broken builds caught;
  the opening's pace -3.48%.
- Quick checks (2,000 frames, interim rooms): IDENTICAL, 368 copies, 5 pictures shown, 15,073,280 Layer 2 pixels; unit,
  menu and front PASSED; 19 of 19 broken builds caught (4 new: a row's picture not put back, a picture never shown,
  never unpacked, the night's colours never loaded (chunk 14,000: the first night)). Chunks 6,000-18,000: IDENTICAL, 7
  night palettes checked. The opening's pace -2.98% (-12.1% the same 2,000 frames without pictures: the known opening).

## v1.1 round 3 (2026-12-10): rooms from the card, music, the reflection, Russian
- Rooms from the card: the packed pictures are the .nex's tail (attach_tail; 66 banks, 1,081,344 bytes); the header asks
  NEXLOAD to keep the file open and write its handle at 0xE003 (HOLD_HANDLE, the stub bank); setup copies it to sd_handle
  (SD_PAGE 80). sd_room (slot 7) reads a room (at most 14,472 bytes) in pieces of 8K into BUF0/BUF1 (78, 79): automap on,
  the alt ROM off, MMU0/1 = ROM, interrupts off; a frame interrupt latched in NR 0xC8 meanwhile is serviced after through
  the game's own IM 2 vector, on the caller's stack. Any Next (highest bank 47). Model: run_hook serves F_SEEK/F_READ from
  the tail at the owner's KS3 timing (esx_call); sd_cases (no handle, errors, a latched interrupt on/off, a control);
  handle_cases (the boot copies NEXLOAD's handle). Owner's KS3 prototype: 27-28 ticks (64 ms) a raw 40K room, bytes right.
- Music: each song the register stream of the model it was composed with (music_regs, checked IDENTICAL against the
  renderers), 1024-frame zx0 chunks with keyframes in SONG_PAGES, the player in MUSIC_PAGE 89 (music.*); h_music at
  local.isr.sound (0x6805 CALL 4B30) plays AY 2/3 at 28 MHz in a nest window when no hook is running (uncredited it cost
  +3.3% pace inside the update window), its own R (R_MUSIC); the hour local.hour 0x6831, the end local.game.over 0x7A8C;
  the front end plays the intro itself (interrupts off); pause_sound/resume_sound mute and restore it. The Music off toggle
  (music.on = 0) is shown as "Music [ON]" by INF1 toggle_on_1. music_cases: each song through the hook against its stream.
- The reflection: local.figure.copy 0x94A0 (LDIR / POP HL) notes the copy (fslot_put, notes in SD_PAGE); the mirror of a
  copy flips its note; fcol's slow path gives a copy's byte its source's colours (reversed when mirrored). The replay takes
  an LDIR site's first hit only (fcont). 'figure pixels in the original's colours': 0 over the whole recording.
- Russian: our reviewed translation (abadia_del_crimen_ru); the font moved to the alt ROM at 0x3D00 (local.font.base
  0x779C points at it; the alt ROM fill now runs to 0x4000), Cyrillic codes from 0x5B; the pause menu's pictures and its
  redefine prompts in the same font (menu_font, REDEF_FONT in the pictures' page, pz_line). English and Russian read back
  IDENTICAL; translation_only takes the language's own ranges. Options lines checked against the ON/OFF column (25).
- Figures: art_fixes/paint_final (owner: "Pink free"). Version 1.1, changes and the Extensum credit (permission: never
  sold, credited) in INF1; PRF1 display_model says the play area has no colour clash (the .nfo's wording).

## 1.1 with a .nxb (2026-12-16): the rooms from a picture pack
- The rooms' pictures are the .nxb beside the patch (draft 1.0, docs/formats/NXB.md): 92 entries, kind 0, the game's
  room numbers, codec nxc.layer2-256x160-zx0@1 (five 32-line strips, zx0; an empty strip is all PAPER), fits
  rooms.<CRC-32 of pal9>. The shared reader (lib/nxb_reader.asm) is page 74 (SD_PAGE: its path area must be in a
  16K bank's first 8K, so the page is even), the buffers 78-79; sd_room asks it for the room's entry, checks its CRC
  and unpacks it; a room the pack lacks or fails shows the game's own tiles. The story's masks now take pages 70-73
  (ITEXT_PAGES 4: Russian's 407 rows).
- INF1: one line after the menu keys, nxb=la-abadia-del-crimen-1988 rooms.611814ed 2 37:1024, ending at byte 191 of
  the 252 a loader reads (nxb.set_inf1, called again after the tape steps add build_screen).
- NEXCLASH_PACK_PATH bakes a path into the reader (test builds only): the test copy reads
  c:/nxc/Tests/La Abadia nxb/abadia_del_crimen.nxb.
- The patch takes the snapshot and the two .tzx releases (build_screen=447); the [a].tap, whose loading picture is at
  410, is left out (build with --tape from the intake's media folder, where all three are).
- The recipe: every asset the options and the pack add is mapped (174 assets, 95 pending: the rooms and the phrases),
  every hook and switch is a feature, PAGE_MAP names every page above the game's. NEXCLASH_ASSETS_FROM rebuilds every
  option and the pack from an export; only the songs (no codec) and the front end's lettering (Noto Serif) are still
  read from their folders.

## Lessons
- [tool nexclash/survey.py] A 128K game that shows the shadow screen from the start and never the normal one (7FFD bit 3) keeps its own code and data in bank 5 from 0x4000; the survey, the gate and the preview counted every write there as a pixel write and drew bank 5 as the picture. Now a write to 0x4000-0x5AFF counts only once the normal screen has been the shown one, and the preview draws bank 7 when it is shown (survey.py, gate.py, preview.py).
- [kb lesson.k-window-target-saturates] `hlib_pace_waitk`'s target (window lines x K) saturates at 0xFFFF sixteenths (4,096 original lines, about 630 window lines at K = 104): with the small hooks' time inside the window (credited after), late updates came near it and waited short. Now the update's end takes a 24-bit target, takes the credits off it and waits in parts of at most 0xF000 (wait_long); the library is unchanged (every K engine's bytes).
- [kb lesson.pace-window-needs-tick] A reading more than a frame after the last loses that frame (one wrap allowed): in the lamp-lit library (from frame 239,000) one update ran 545 lines between readings and that stretch ran 59% fast; the first 2,000 frames never came near. The tile and darkness hooks now read every 8th run (TICK_N).
- [local: this engine's credits by count] A credit per run undercounts a hook whose work grows with a length: the copied row's owner copy (now 50 a row + 94/64 a byte, measured 1 to 32 bytes), the buffer clear and the darkness fills (now nest windows, exact). Both ends of the recording then -0.26%.
- [doc docs/LEARNINGS.md §2.1a Finding the code and the figures (analysis)] A JR at 0x5533 enters the window clear at 0x5551, past the hook on its entry 0x553B: sprites left on show in 42 late frames. The hook moved to 0x5551, where both ways in pass (LD B,160 / LD (fill),A, a JP site). The lesson on every CALL/JP into a hooked routine now names JR and DJNZ.
- [doc docs/PLAYBOOK.md §6. Verify (differential test)] The darkness hooks' R constants were placeholders (0) because the quick runs never met darkness and unit cases come from their states; the full run reported 17,155 R differences 70 minutes in. New lesson: list the kinds the quick run never met and quick-verify a recording cut from the long one's late part (here media/tail239.rzx, 38,028 frames, 15 minutes).
- [doc docs/LEARNINGS.md §2.6 Process / tokens (this sandbox)] The reference run built a new SkoolKit simulator at every compared hook: `simpool.machine` was given a flat 64K buffer without copy=True, which builds one each call (create_opcodes, 47 of 83 profiled seconds). Pooled, 1,500 frames took 18 seconds instead of 179 with every counter equal; the lesson on simpool now names copy=True.
- [kb lesson.verify-in-chunks] The whole recording replays in chunks side by side (verify_parallel): each chunk cut with rzx.cut, 1,500 lead-in frames run but not counted, counts and pace sums merged. 24,000 frames: the same frames, updates, copies, rows and sprite pixels as the serial run; the whole recording's replay 204 seconds instead of 61 minutes.
- [tool nexclash.nxcout] The shared packager required an Original graphics build beside every translation (`language_options`: "needs stock graphics"). For a monochrome game the owner wants none, so `stock` is now optional there and in `verify_languages`; no existing build changes. Checked by a new case in tools/nxcr_checks.py (a language patch without Original graphics: views plain, base, set-0; an undeclared route refused).
- [local: this game's two-part figures] The figure list held two entries inside the sprite buffers (bank 2 at 0xBBDC and 0xBCD6: the buffer's contents in the snapshot, not graphics) and fourteen heads sized as whole figures (5 bytes x 35 lines, so each export showed three heads stacked): a figure whose drawing entry has bit 7 of its byte 11 clear is drawn in two parts (0x89A5), 10 rows from IY+7 and the rest from the body table at 0x8713. Found only by decoding every entry at two bits a pixel; now 45 entries (heads 10 rows, 12 bodies from the table, each matching the table and ending where the next starts).

- [local: this engine's module] The front end's `KEY_NAMES = 'ABC...'` (redefinable key names, 2026-12-09) shadowed the
  keyboard table KEY_NAMES further up: key_cases indexed a string (IndexError) and the unit cases never ran. Renamed
  LETTER_NAMES. Found by the first quick auto after the front end.
- [local: this engine's checks] colours_only had not learnt ENH_PAPER (2026-12-09): the window paper's pair in the
  set-up differs between OFF and ON by design. It now allows it, the code page's four colour switches and the pictures'
  banks.
- [local: room_lock.py, exports/room_paint] The lock flattened room 12's shaded walls as "invented openings": darkness
  was judged against every pixel of the same flat colour, and the dark grey (36,36,36) is both the lit faces' mortar
  and whole faces in shadow. Now against the flat painting's own light around the pixel (5 x 5 mean), and an opening
  must be compact and doorway-sized; the face-shading step leaves that grey alone (dark_light=0). Room 35's invented
  door is still caught; every room re-locked, median change 4.4%, the shaded walls keep their brickwork.
- [local: this engine's memory] Budget a picture engine's memory from the final art, not the pilot: the aged rooms came
  to 2.4 times the flat ones and 0.6% over the pages set aside. Packing (best fit, the front end's raw screens packed)
  found 9% more room without touching the art.
- [local: this engine's build] z80tonex.write_nex writes header byte 8 = 0 whatever the banks; a set adding banks above 47 must set it (the packager compares extended_header). Stock Car 3D, Chase H.Q., Inferno set it by hand too: a shared fix in write_nex would change no existing build only if every listed-above-47 build already sets it (backlog).
- [local: the negatives] a broken build is "caught" when its run's pace is beyond the limit; in a quick run whose own
  pace already is (the opening), a build whose fault never runs looks caught. neg_lcol is left out with the pictures
  (room tiles take no colours there).

- [doc] An LDIR at a patched site is met once per byte by the replay (the CPU runs its address again each time): take
  the first hit only (fcont), or the model notes the copy's last byte.
- [local] The code page's state has a fixed ORG; moving it up a page gave the code room (the space after the state was
  free); the veneer block holds more than veneers, and routines run only with the code page can leave it.
- [local] A hook in the interrupt must run in a nest window when no other hook is running: inside the update's pace
  window its time otherwise counts as the game's work, scaled (+3.3% pace over the recording; quick runs did not show it).
- [local] Never edit the hook source while a full auto runs: every Patch reads the profile from disk, so its workers
  would verify other code than its builds.
- [local: this release's text layout] A recipe's text assets must stop where the game's reading stops: the release's
  Spanish dictionary is followed by 76 bytes nothing reads, which nxc's release check refused as unmapped glyphs. Count
  the words by the phrases' word numbers and the phrases by their ends, not by the space up to the next pointer.
- [local: this engine's packaging] build_screen was set once per accepted tape, so the last tape's offset won: 410,
  the .tap's, for the two .tzx releases too (1.1 test build 5 shipped it). One offset serves every target: the
  release the recipe names sets it, and a release that disagrees is not accepted.
- [local: this engine's page plan] The pack reader's path area must lie in the first 8K of its 16K bank (the loader
  writes it through one 8K window): an odd reader page breaks it. Choose the page even, and say so where it is chosen.
- [kb] Translations: a Context column from the first draft; % or an invariant word where a raw number is printed; one
  register across every table; check the source beside an English pivot; draw every letter of reserved font slots.

## Friction
- reuse: [tool nexclash.pausemenu] the in-game menu's pictures, their unpacking and a keyboard script for menu cases, written here as a shared module (no game in it).
- retries: [kb lesson.k-window-target-saturates] the first full verification (70 minutes) failed on three things the first 2,000 frames never reach: the darkness hooks' R constants, a JR past the window-clear hook, and the pace window late in the game (no reading for over a frame; the 16-bit K target). Fixed and re-checked on a cut of the late part (media/tail239.rzx) before the second run.
- environment: [none: SkoolKit 10.2 needed a second venv, ~/Dev_Projects/nexclash/intake/venv-2026-12]
- hand-rolled: [doc docs/PLAYBOOK.md §6. Verify (differential test)] cutting the recording's late part and quick-verifying it was done by hand (`rzxplay.py --stop N IN OUT`); the playbook now says to.
- scratch: [none: the scratchpad scripts (a verify of any recording cut, per-site hook timing, the row hook timed at 1 to 32 bytes) read this engine's verify; dropped, the engine's own report gives hook time per kind]

## Technique use
- patch.pixel-ownership: used: the owner bit beside every buffer bit, carried by the copy to a screen-shaped plane
- patch.pace-limiter: corrected: its K window's 16-bit target saturates (lesson.k-window-target-saturates; the card is at its word budget)
- detect.pacing-structure: helped: the update's one entry with something to draw and its one exit
- patch.xor-overlay-keep-ula: used: the screen stays the original's and the sprites sit in front

## Lesson use
- lesson.pace-window-needs-tick: helped: the late stretch's lost frame was this pitfall
- lesson.exact-time-waits: no help: a K window with counted credits was kept; both ends of the recording within 0.3%

## Stage log
- 2026-12-08 stage 2 (owner-plane sprite engine; four builds (English default, Spanish language set, Original graphics each); in-game menu with both trainers; recipe with figures, tiles, panel, font and both languages' text; quick auto and quick selftest PASSED): 5 retries (verifier-mistake), usage not found (no Claude Code transcript for this folder: --usage TEXT).
- 2026-12-08 stage 3 (the one full verification stamped (whole recording IDENTICAL, pace +0.42%); full auto PASSED with three tapes; first full run failed on late-game paths (darkness R constants, a JR past the window hook, the pace window), fixed; verifier made about 15x faster (pooled reference simulator, chunked replay)): 1 retry (pacing), usage not found (no Claude Code transcript for this folder: --usage TEXT).
- 2026-12-08 stage 3 (menu per owner: hardware sprites only, no Original graphics set (shared nxcout: stock optional in the language profile, NXCR check added); verified stamp again; pair rebuilt (trainers and Language)): usage not found (no Claude Code transcript for this folder: --usage TEXT).
