# Cauldron v1.1 (opt-in rework of cauldron; moved from games/cauldron.md, its size budget)

## Rework (opt-in) v11 (engine `cauldron_v11`; Jon Attree, 2026-11-05)
Dean's build stays the default. "Bats clash with the trees" = the Q4 rule: a type 0 image took a scenery cell's ink
(cave bats, v 5, red by trunks). v11: type 0 -> v (`ink`), unit cases + Dean's rule as a negative. Speed pass: image
cache built offline (pages 36-43, commonest ink, OUTINB; XLT for other inks; off with a colour map), every hook at 28
MHz restoring the caller's speed (latches), a limiter on the attribute hooks (JNext's original durations). sprites
b25577e4: RZX 89,596 frames IDENTICAL, 90 cases, 22 negatives, clock matrix 68 cases PASS; pace -1.4 to -1.7 % (the
body copy runs from uncontended RAM); 23 one-frame flicker transients in 900 frames (none in the original's): open.

Round 2 (2026-11-05, sprites 08ddd639; pilot runs/dean_cauldron work/r2):
- Cause (JNext headless, one PNG per video frame, every plot entry / show / erase hide logged with FRAME and CVC,
  work/r2/blinkrun.py + cause.py): an erase hid its sprite at its end and the next draw showed the new one at its start;
  in between neither the sprite nor the ULA figure (XOR-erased) was there. All 23 transients of b25577e4 in frames
  600-1499 fall on a frame whose beam crossed a hidden sprite's rows in such a gap (14 all rows, 9 some), 0 at other
  frame offsets. The original has the same gap, at a beam phase that its slower, contended plotter keeps off the figure.
- Fix (asm, page 26: padd / pmark / commit / bwait / phide / pfree / ptouch / pall): an erase moves its slot to a
  pending list (sprite still shown over the erased ULA figure). A draw marks the pending entries whose rectangle meets
  its own, or that have already seen a draw elsewhere, and its commit hides them and shows its own sprite in one burst
  (under 3 lines at 28 MHz) once the beam (NR 0x1E / 0x1F) is off all their rows (6 above, 2 below); then their slots
  go to the free stack in pending order. A screen writer over a pending sprite, a taint of everything, or a draw that
  finds no free slot hides it at once. Game memory and the ULA at every hook exit are as before (IDENTICAL).
- Model: Model.pend / _mark / _commit, table bytes V_NP / PEND, a model beam (4 lines a read) and beam_check: every
  sprite attribute write of a plot hook with the beam off the rows of the image its slot shows or stops showing.
- Pace: hlib_pace (asm/lib) around the plot hook: popen at the entry, target = rows x PT[width, shifted, type 2]
  (JNext on the unpatched game, 10,762 plots: work/r2/pfit2.py) x 0.95; pwait at the exit at the caller's speed.
- Results: RZX 89,596 frames IDENTICAL; 105 unit cases (15 new: pending, commit, beam), 24 negatives (new: the hide at
  the erase's end, a commit without the beam wait; "erase never hides" now the commit leaving them shown); clock matrix
  68 PASS, forced 3.5 MHz exit detected; ROM paths pass. JNext flicker 900 frames: 0 one-frame transients, 0 vanished,
  0 out of step, 1.20 picture changes a game update (was 1.40; original 1.72). Pace (10 trials each, main loop 0x809D):
  quiet -0.45 %, busy +0.47 % (-0.16 to +0.77), sound +0.49 % (-0.15 to +0.93). 15-minute soak clean.
- Open: 3 of 30 trials warn "interrupts held off longer than the original (59.9 ms against 39.9)", as the speed pass
  did (2 of 30). A pending sprite stays up to the next draw (usually under a line; after a death or a HALT pause until
  the next plot or writer); not seen in the flicker or soak captures.

Round 3 (2026-11-26, Jon's KS3 play test: "when it scrolls to the next screen the trees scroll off but the bats stay on
the screen in the same position until the next screen is fully moved to"):
- Cause: round 2's pending hides. The game erases every figure before the screen scrolls and draws none until the new
  screen is in; an erased figure's sprite stays pending until the next draw, and the scrolls (0xDED2 / 0xDEEA) hide only
  pending sprites in their own rows (128-191). cauldron.rzx frames 912-975: 649 sprite pixels (the witch and two bats)
  stood still through the scroll, the original shows none (verify shots, png in the session scratch).
- Fix: asm dotall (alt ROM, 15 bytes): the scroll hooks touch as before, then hide every pending sprite (pall, no beam
  wait: no figure follows). Model.pall at the same sites. Unit cases: the old "scroll left, pending images in column 31
  only: kept" now hidden, and a scroll right with pending images in the sky; negative: the scrolls calling dotouch again
  (caught by both). Quick run (2,000 frames, 160 right scrolls) IDENTICAL; the replay's sprite pixels 3.41M -> 1.28M.
- Known in the quick run, also on main: rom_paths flags the 4 ROM-site JPs without NEXCLASH_NEXT_ROM; "left attribute
  scroll skips the shadow" needs a left scroll (none in the first 2,000 frames).

## How the published builds were made (2026-11-30)
- nxc 1.1-1.3 (jattree/nxc) = this rework's sprite build (`auto --altrom-fill whole --rzx cauldron.rzx`, the input the
  snapshot inside cauldron.rzx) plus three steps the patch repo did, none in the toolkit: nexclash-patch
  build/all2/add_screen.py (the tape's screen in bank 5's screen area, a stub in a new bank 22 that shows it for 5 s or a
  key, then starts the game), the patch repo's automap_fix.py (1.2: automap off, 19 bytes at the entry bank's 0x1E00, here the stub
  bank) and the picture in the file (2026-11-29, header byte 10 = 2: shown while the patch applies). Packaged against
  TOSEC `Cauldron (1985)(Palace).z80` (d0788bcf, in the newest TOSEC Z80 set, 2023-06-10): its RAM is the recording's
  build at another moment (3,311 bytes differ, 483 outside the screen); the .nxc carries them.
- Why recolour refused 1.3 (colour round 2026-11-27): `nexclash.py recolour` takes one module a record (Dean's
  `cauldron`); this module's RECOLOUR names `cauldron_v11`, no record, so Dean's engine looked at a v1.1 build and missed
  its own hook jump at 0xB2A0. This module's recolour() also read a loading build's bank 5 (the picture) as the shadow.
- Now: with `cauldron_loading.scr` beside the snapshot (MD5 bcf80ab6, bytes 158-7069 of TOSEC
  `Cauldron (1985)(Palace)(Side A)[m tzxtools].tap`, 7f757334), auto also writes `_sprites_loading.nex`: asm ldscr
  (add_screen's stub for bank 22), loading_nex (the picture in the file and bank 5), then auto's automap step on the stub
  bank. = e504f68e, which applying the published 1.3 .nxc to the TOSEC file gives. Record rework v11: output
  sprites_loading, input the screen. specnext reference/cauldron/ does not hold the screen yet (a maintainer adds it;
  until then selftest skips reworks v11 and v14). recolour() reads a loading build's bank 5 from the stub's copy.

## 1.4 (2026-11-30, record rework v14; owner: "cauldron 27 november looks good we should use those")
`NEXCLASH_REWORK=cauldron_v14` with `--altrom-fill whole`: the same hooks and pages as 1.3 byte for byte; two colour maps.
- Enhanced (docs/profiles/cauldron_v14_enhanced_colours.json, 2,984 entries): the 27 November painting (pilot
  runs/colour-round-20261127/cauldron, copied to runs/cauldron_14/painting), read back from its sheet onto the empty map
  (`python -m nexclash.cauldron_v11 v14 RZX PAINTED.png`); equal to the colour round's map. Not repainted.
- Default (cauldron_v14_colours.json, 3,271 entries, kinds_map; the owner's rule: figures have their own colours, never
  the cell's ink, and a series looks the same): every ink pixel of all 92 images painted, the outline black. Kinds
  Cauldron II shares (cauldron_2.KINDS source `cauldron`) as Cauldron II carried them: the painting per pixel, its
  unpainted pixels the image's v1.1 ink: broom, sparkle (4 images), pumpkin (the small one, 4), bat (4), ghost (4),
  star burst (3). Every other kind one colour, the painting's main colour over its images (Spectrum index): witch (20
  images) 3, door 6, gate 2, ribcage 7, skull 7, crossbones 7, bird 7, snake 5, red claw 10, big pumpkin 6, chimney
  smoke 5, green bar 6, magenta bar 3, rat 3, frog 14, berry 3, key 6, mandrake 12, leaf 14, newt 12, potion 11, chest 2.
  Kind names are read off the sheet. Check against Cauldron II (runs/cauldron_14/c2check.py): its 14 graphics that match a
  Cauldron image, 1,183 pixels, 0 differ (7 pixels Cauldron lacks). Bright magenta is index 11 in both, 0xE7 here (the
  painting's sheet) and 0xE3 in Cauldron II: one shade apart on the bats' 12 pixels.
- Speed: with any map, cfind skipped the image cache and every draw took the canvas path: the painting ran +17.6 to
  +23.1% slower than the original (JNext busy, 3 trials; 1.3 +0.3 to +0.8). image_cache now bakes the map in at build
  time: painted pixels fixed, the rest in a stored ink no painted pixel uses (stored_ink), which XLT turns into the
  draw's ink; the colour index stays empty so cfind serves it. No hook byte changed; a map with no free stored ink keeps
  the canvas path (bake=False in the unit cases tests it).
- Builds (MD5, after automap): sprites f9d2d1a5, sprites_loading 172aab20, enhanced da11e16b, enhanced_loading ca6028ed;
  plain b2de3ca3. recolour() turns each into the other and into the 1.3 build (no map) byte for byte.
- JNext 1.1.104 headless (runs/cauldron_14/jnext), Enhanced on, the plain .nex as control, profile cauldron_kemp.json:
  pace (main loop 0x809D, lockstep) quiet -0.42% (10 trials), busy +0.51% (+0.07 to +1.00), sound +0.57% (-0.18 to
  +1.39); 2 of 30 warn interrupts held off 59.9 ms against 39.9, as 1.3; the default build busy the same to the
  hundredth. Flicker 900 frames (600-1499): 0 out of step, 0 vanished, 0 one-frame transients, 1.21 picture changes a
  game update (original 1.70). Soak 15 minutes: no crash; one still picture flagged, the game-over message waiting for
  a key with another score than the original's (32 s against 20 s); the 1.3 build gives the same finding at the same
  frames, so it is the input's timing, not 1.4.
- OverSpec headless first (the owner's rule, 2026-11-30; runs/cauldron_14/ovchecks.py over OverSpec's MCP server):
  pace, quiet scene, 200 updates in lockstep against the plain .nex: -0.90% for 1.3, 1.4 and 1.4 Enhanced alike (the
  limiter decides the time; JNext's -0.42%); busy and sound stayed in JNext, as OverSpec cannot hold input while it runs
  to a breakpoint (input keyed to game updates). Flicker 900 frames (600-1499), the profile's frame-keyed input: 0
  shown sprites gone for one frame, one 1-pixel one-frame transient at frame 1050 in 1.3 and 1.4 alike (the original:
  496 frames); OverSpec has no per-layer frame capture, so out-of-step stays JNext's. Soak 15 minutes, frame-keyed
  input: no still picture, no tight loop (1.3 the same; the original waits 30 s at its game-over message). Every
  menu selection (8) reached
  play from the .nxc menu; captures from the menu as before / after pictures.
- Verified and stamped 2026-11-30 (`selftest.py --game cauldron --verify --stamp`, NEXCLASH_NEXT_ROM 8c34d957): both 1.4
  builds, cauldron.rzx 89,596 frames IDENTICAL (84,638 plots, 203,995,284 sprite pixels each against the model with
  the map), unit 117 cases / 25 negatives (default) and 94 / 20 (Enhanced) PASS, the two cell-ink negatives not run on a
  painted build (caught on 1.3: 117 cases, 27 negatives); clock matrix 68 cases; ROM paths pass. 1.3 and Dean's base
  passed in the same run. recolour() of the published 1.3 .nex with the two maps gives the 1.4 loading builds byte for
  byte.
- .nxc 1.4 (runs/cauldron_14/package.py from the 1.3 patch's target, trainers and ROM need): build
  cauldron_v14_sprites_loading, nex_md5 172aab20, Enhanced as a colour set (8,734 bytes in 3 banks); all 8 selections
  rebuild their builds byte for byte. Test copy: /home/jon/nxc-test/Cauldron 1.4 test (.nxc, the TOSEC .z80, .nfo,
  README.txt, OverSpec captures of 1.3, 1.4 and 1.4 Enhanced from the menu).
- Open: the owner's test; specnext reference/cauldron/ needs cauldron_loading.scr; `nexclash.py recolour` cannot pick
  this module (its RECOLOUR names no record; Jetpac v1.1 the same), so a repaint goes through the engine's maps or
  recolour() directly.
