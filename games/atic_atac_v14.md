# Atic Atac reworks (opt-in): v1.3 at the end, v1.4 the pace limiter, v1.6 the room window and catch-up, v1.8 the pocket icons' colour

## New features
- New feature: QAOP + Space keys (option)
- New feature: Second fire button picks up, Kempston (option)

## Rework (opt-in): Atic Atac .nxc v1.4, the pace limiter (engine atic_atac_v14, `NEXCLASH_REWORK=atic_atac_v14`)
Jon Attree, 2026-11-06: the published v1.3 ran slightly FAST (JNext 1.2.0 sweep, the published method: busy -2.79%); his
rule is within 2% and never faster. v1.4 = v1.3 (atic_atac_v13, untouched: a copy as atic_atac_v14.py,
asm/atic_atac_v14_hooks.asm + _qaop.asm, docs/profiles/atic_atac_v14*.json) + the limiter. Picture, both colour sets,
the QAOP + Space toggle and the trainers as v1.3; R still changes with the hooks (as v1.3: the verifier excludes R).
- Why it ran fast: the row hooks draw a row 13-52 units (1 unit = 1/64 line = 3.5 T) faster than the original
  blitter, which at 3.5 MHz also pays ULA contention on the screen and its stack (rows on paper lines ~290 cycles of
  28 MHz more than in the border); a setup hook costs more than the two instructions it displaces. Shorter masked
  stretches also made the build miss fewer interrupts (v1.3 busy 452 ISRs in 500 frames, original 421): the game's
  clock and its FRAMES waits (0x9746 beeps until FRAMES changes) count interrupts, so the game is partly frame-locked.
- The limiter (asm "pace limiter"; hook RAM V_DEBT 0x5BA9, V_L0, V_FR, V_PG; variables end 0x5BB0): each figure
  setup (h_setm / h_seta) is the account. Open: interrupts since the last setup x KISR (the ROM ISR runs at 28 MHz
  when it lands in a hook, 17-19% of them), window start on the video line (NR 0x1E / 0x1F). Close: T = V_DEBT +
  the rows this plot draws through the row hooks (min(h, y + 1); none for x >= 192) x the set's saving at this shift
  (CRA / CRB, JNext 1.2.0 means original minus v1.3 over quiet, busy and sound) + SETK; the hook waits on the video
  line at the caller's clock until T has passed since the window start, whatever the interrupt state (each plot then
  lasts as the original's, masked stretches included); V_DEBT = T - the lines taken (carried, -192 .. +312 lines).
  Hooks slower than their original (text 23, scenery drawers 87, room line 39, character setup 60 units) take
  their extra off V_DEBT (pace_debit), so later plots wait less. SETK -76 = 6 original + 6 painter NOPs - 106 entry
  and exit outside the measured interval + 18 margin. Hooks keep every register; the wait gives up after 2048 polls.
- Verifier: models NR 0x1E / 0x1F from the wall clock (3.5 MHz T / 224, 312 lines); HSTK_MIN follows the new
  variables; limiter_units (setups with interrupts off / on, 0 / 20 lines ahead; the limiter removed must not wait).
- Results (2026-11-06; pilot runs/atic_atac/v14): builds sprites bc9657c5, Enhanced b0209166, QAOP 9b6e6753 / f7376520;
  all four IDENTICAL on walk1, walk2, t (per build 21,003 frames, 40,623 setups, 666,275 rows, 45.1M sprite pixels);
  units per set 1,483 cases, controls 3/3, rework negatives 22/22, 432 incoming-clock cases; limiter 72 cases,
  limiter removed detected 36/36; toggle keys 924 / 832, both negatives detected. Pace (published method, 10 runs a
  scene, JNext 1.2.0 = 1.1.104): busy +0.83%, sound +0.53%, quiet +14.53% (encounters; encounter-free runs -0.3 to
  +1.2%); v1.3 -1.83% / -1.74% / +12.85%; limiter removed busy -1.74%. Flicker 3 windows clean; soak 15 min clean.
  Hardware: none. Real-hardware caveat: NR 0x1E / 0x1F and 312 lines (50 Hz) assumed; contention figures are JNext's.

## Shared pace library (engine refactor, 2026-11-07): not ported, by decision
- Interrupts: v1.4 runs Sinclair's IM 1 handler untouched from the alt ROM image and credits each interrupt from
  FRAMES (KISR 44 units). hlib_pace leaves interrupt time out only through an ISR wrapper (hold / resume): 0x0038 would
  have to change, and the image outside the hooks is Sinclair's by design.
- Debt: v1.4's is signed and carries "ahead" time up to +312 lines (WMAX waits of 300 lines). The per-shift costs (CRA /
  CRB) were tuned against that over ten builds (runs/atic_atac/v14 b14v14b..j). hlib_pace's debt is behind-only, so
  the port is a re-tune, and the published pace (10 runs a scene: busy +0.83 %, sound +0.53 %) a re-proof.
- RAM: the printer buffer is full (variables 0x5B80-0x5BAF, the hook stack down to HSTK_MIN 0x5BC2, atic_atac_v14.py). The library's 26 bytes
  could go only in the shadow page's table area (0x7800-), which is at slot 3 only part of each hook. Every pace call would
  need that mapping, so the room is not clean.

## v1.6: room window, catch-up, faster image build (pace audit of 2026-11-08; published .nxc 1.6, jattree/nxc 238e98a)
Audit (pilot runs/pace-audit-20261108/REPORT-2.md): 1.5 whole +1.82 to +4.52%, busy up to +4.63%, stretches of 20 passes up to +18.6% (31.2% in longer runs). The rule (Jon, 2026-11-07): within 2% where the original runs steadily, faster fine where it lags, never slower. Causes, traced: (1) a room change's hooks: room-line and scenery hooks slower than what they displace, 2-3 frames in the sequence and 3 in the first pass; UMIN dropped all of it past 192 lines. (2) `build`, the appear / death effect's image: one for every row, about 16 ms each at 28 MHz (257 to 297 lines measured), 12 to 18 in a row. The sound dominates those passes in the original, so there is little game time to win it back from. (3) No way for the account to be repaid but skipping the limiter's own waits, about 2% of the time.
- Room window: h_clear from the room change (return 0x9150) leaves 28 MHz on; h_room (new site 0x9159, the CALL that queues the room's sound; `CALL 0xA403` -> `CALL h_room`) closes it, waits at the caller's clock to the original's time, and takes the account's sign into that wait. Target = lines x KROOM / 16 - ROFF, a fit over 107 rooms in JNext (original = 3.41 x window - 0.78 frame; largest error 0.35 frame). Setups, debits and interrupt credits are off in the window.
- Catch-up: at a setup's end, 64 lines or more behind, the caller's clock is kept in V_RS and the game's code runs at 7 MHz to the next setup, which credits the gap x 2 (the account may go ahead, the next setups wait that out). The first pass after a room change always runs so. Sound keeps its clock without paying for it: while catch-up is on the first bytes of 0xA3AA (tone) and 0xA46E (noise) are JPs to h_beep / h_noise, which end catch-up and give the speed back; off, they are the game's own bytes. A tone with C = 1 (a sweep's step: the code between its tones is part of the sound) does not resume catch-up after it. 28 MHz and 14 MHz catch-up were tried first: their credit varies too much by gap (hooks in the gap against contended writes), and it over-ran by up to 33%.
- `build`: same image, about 3 times faster: unmasked rows left outside from the start, paper before a row's first ink and after its last marked outside as read, the flood found by CPIR / CPDR and stopped when no cell is left, rows with no masked neighbour skipped. Replays and the unit tests compare its pixels.
- UMIN -192 -> -448 lines. pace_close: a setup of 256 lines or more, or an overflow in the account, is UMIN, no longer a wrap to "ahead". SETK -76 -> -84. hook RAM to 0x5BBA; HSTK_MIN follows.
- hlib_pace stays out, for the reasons above; hlib_speed too (v1.3's save_speed latches at any clock).
- Verifier: every hook's exit speed against the state (28 MHz in the window, 7 MHz in catch-up, else the caller's), V_RS kept; h_room's wait against its target from the state; catch-up_units with negatives: window never opened, never waits, h_beep / h_noise keeping the fast clock; beeper writes compared with the original's, at the caller's clock. BEEPB bytes are the hook's, left out of the memory compare.
- Measurement limits: the audit's fixture in both arms (R per site, FRAMES reads, the player group's decision from a table); as shipped the arms do not hold lockstep. Three recordings, few rooms walked; JNext's timing only, KROOM, KBOOST and SETK tuned on it. Results and the before / after tables: pilot runs/atic_atac/pacefix-20261108/NOTES.md.

## v1.8: the pocket icons keep their colour (player report on the published 1.7, 2026-12-20)
Report: "keys that coded by colors, change the colors when you change rooms" (default colours, Enhanced off).
- Reproduced in OverSpec headless, the published 1.7 default and Enhanced against the original, same keys and pokes
  (a green key under the knight's start, picked up with Z, then down into room 7): the pocket's first slot is 0x44 in
  the original in both rooms, 0x05 then 0x02 in 1.7, the scroll's colour. The empty slots are 0x00 in the original and the
  panel colour in 1.7 (invisible: the empty icon is blank). Keys lying in rooms are sprites and were right.
- Cause: 0xA13B puts each slot into IX 0xA17D (x 0xC8 / 0xD8 / 0xE8, y 0x2C, IX+5 the item's colour), plots it and calls
  the figure painter (0xA174: CALL 0xA00E), whose no-move fill writes IX+5 at 0xA07D. The build NOPs that write (PAINTER)
  for every figure, but the icons are not converted (x >= 192, decision 1), so they kept the panel colour 0xA240 sets
  from each room's colour. Why missed: the verifier allowed any painter-skipped cell no game code reads, and walk1,
  walk2 and t never pick up an item (the pocket stays empty: colour 0 on a blank icon).
- Fix: site 0xA174 CALL 0xA00E -> CALL h_ppnt: the game's painter, then the cells its no-move fill writes (rows from
  (0x5E11), columns from (0x5E10), the cell from 0x9BD2), with IX+5; hook stack, the caller's speed, every register kept;
  PPK 90 units to the limiter (+313 T a call measured at 3.5 MHz). FACTS pin the slot loop, the painter's sums and handler
  0, 0x926C and 0x9BD2. Verifier: a panel cell (column >= 24) that differs fails; a painter event for a figure at
  x >= 192 fails; pocket_units (carried items: every key colour, 2-4 cell rows, empty slots; 3.5 MHz and the room window)
  with the site unhooked as negative; a fourth replay negative, the pocket paint unhooked on t.
- Results (2026-12-20; `selftest.py --game atic_atac --verify`, record outputs updated): builds sprites e018bbc1,
  Enhanced 6b6c9a07, QAOP d7234976 / 9027ffeb. All four IDENTICAL on walk1, walk2 and t (21,003 frames each, 40,623
  setups, 666,275 rows, 230,847 painter / 91,084 vacate events, 45.1M sprite pixels; the recordings carry no item, so
  their pocket paints show only empty slots). Per colour set: units 1,483 cases, controls 3/3, rework negatives 22/22,
  500 incoming-clock cases; limiter 72, removed detected 36/36; catch-up 68, negatives 4/4; pocket 16 cases, site
  unhooked detected 12/12, +313 T a call at 3.5 MHz. Toggle keys 924 / 832, both negatives detected. Replay negatives on
  t 4/4, the new one "pocket A174: attribute written by one machine only!". Old build: the published 1.7 profile under
  this verifier fails t the same way (6 pocket events). Not stamped: the record's own AticAtac.rzx is missing, so
  selftest stamps nothing (as before). OverSpec (headless, the script above): the first slot 0x44 in rooms 0 and 7,
  the empty slots 0x00, panel rows 2-6 equal to the original's, default and Enhanced. Random events still differ
  from the original after the pick-up (R; see v1.3). Hardware: none.

## Kempston Fire2 pickup (opt-in toggle on v14)

Contributed by hgage2003 (pull request 718). NXC menu line **Kempston Fire2 pickup**, off by default: with Kempston chosen on
the game's menu, joystick Fire2 (port 0x1F bit 5; the C button of a Mega Drive pad) acts as Z / Symbol Shift (pick up /
drop). Fire 1, the keyboard and the cursor keys as before; combines with **QAOP + Space**.

- Joystick: none: the game reads Kempston itself (0x93C9 IN A,(0x1F) with (0x5E00) & 6 = 2), so neither route of
  docs/JOYSTICK.md applies (they give a joystick to a game with fixed keys and no Kempston read). This toggle adds a
  button to the game's own Kempston mode; NR 0x05 is not written, the user's joystick mode stays.
- Site: 0x938B (the pickup key routine, called once a main-loop pass from 0x7E6A) -> JP 0xD510. Stub of 38 bytes in game
  RAM (asm/atic_atac_v14_kemp2_stub.asm; the bytes are `KEMP2_STUB` in atic_atac_v14.py): zeros in the start state, and
  no byte of 0xD4C0-0xD560 is read or written in walk1, walk2 and t (scan --range, 21,003 frames). In game RAM on purpose: the
  QAOP toggle owns the alt ROM image, and two .nxc toggles may not change the same byte. Limit: the three recordings walk few
  rooms; the 243 zeros 0xD50C-0xD5FE follow the last graphic, and no word in the code points into the stub's bytes.
- The stub leaves every register and flag as the original routine (its first form changed E and F, which the next
  calls do not read). The added time is under 100 T a main-loop pass.
- Builds: `sprites_kemp2` 4349b66d, `enhanced_kemp2` 7b86b9de; the default, Enhanced and the two QAOP builds are byte for
  byte those of v1.8 (e018bbc1, 6b6c9a07, d7234976, 9027ffeb). The toggle changes 39 bytes of the default build.
- Units (`kemp2_units`, the built bytes): four menu selections x six key sets x 64 Kempston bytes against the original
  with Z held where Fire2 counts: registers, flags, memory, OUTs. On the default build (the toggle off), the toggle
  build, and both toggles together; negative: the default build taken as the toggle build fails.
- Results (2026-12-23, `selftest.py --game atic_atac --verify`): all six builds IDENTICAL on walk1, walk2 and t (whole recordings), every
  negative detected; the recordings use the keyboard, so Fire2 itself is proved by the units only.
- Not tested on a board by us: the stub's bytes changed after the contributor's own check of the first form.

## Rework (opt-in): Atic Atac .nxc v1.3 (engine atic_atac_v13, `NEXCLASH_REWORK=atic_atac_v13`)
Ported from Jon Attree's .nxc work, 2026-11-04 (pilot runs/atic_atac/nexclash: d7abd1c + d12f9d9, 0dff248, 9d44fb7).
Published .nxc: **Atic Atac v1.3** (github.com/jattree/nxc, patch ed872411). Dean's files and build (59493b75, pin
rom3) are untouched and stay the default.
- What and why: v1.1 hook speed (image cache, row-mask table, bounded scans, unrolled OUTI, caller's speed
  restored; penalty +8-10% -> about -1..-3%, picture unchanged). v1.2 flicker (REFACTOR.md 5): the figure painter's
  nine `LD (HL),E` vacated-cell writes (0xA091-0xA132) are NOPs like its `LD (HL),D`: with the D writes gone they
  only turned door / furniture cells by a moving figure to the room colour; and the menu clear 0x80B4 is hooked
  (h_cls; before, menu icons stayed as sprites for 7 frames). v1.3: the "QAOP + Space" toggle (profile _qaop; hooks
  0x93CD key read, 0x948A pause: Caps Shift alone pauses).
- Kept apart: nexclash/atic_atac_v13.py, asm/atic_atac_v13_hooks.asm + _qaop.asm, docs/profiles/atic_atac_v13*.json;
  engines.py picks it only with that switch; the pinned rom3 fill stays (as published). Moved in:
  the Enhanced set (atic_atac_enhanced_colours.json, read back from the published store; from the MVV .256) and the
  loading screen (atic_atac_loading.scr, bank 23 stub `ldscr`); both specnext inputs only.
- Rebuild = `nxc.py --bare`, every set and option: default b87774a2, Enhanced 47f0e72c, + QAOP 19318e4f / 1f58e936;
  one .nxc holds all four, QAOP + Space as a toggle.
- Verify (`selftest.py --game atic_atac --verify`, 2026-11-04, ~15 min wall): all four builds
  IDENTICAL on walk1, walk2, t (21,003 frames; per build 40,623 setups, 91,084 vacated sites with no attribute
  written, 45.1M sprite pixels; Enhanced as ink; toggle builds with every QWERT read
  translated: 16,148 key reads, 6,252 pause checks). Units per set: 1,483 cases, controls 3/3, the rework negatives
  (7 kinds) detected, 432 incoming-clock cases PASS. Toggle units: on 924 / off 832 PASS; O-P swapped and on-as-off
  detected. Replay negatives on t detected. Dean's verify skipped: AticAtac.rzx missing (record "missing").
- Hardware: none. Checklist: below + no red flash by doors, no menu icons left, QAOP+Space.

## Lessons
- [none: only "New feature" lines were added, from facts these notes already held] process: nothing tried here; the lines tell the player what the build already did

## Technique use
- [none: only "New feature" lines were added]

## Lesson use
- [none: only "New feature" lines were added]
