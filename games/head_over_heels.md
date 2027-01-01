# Head Over Heels (Ocean, 1987)

## Next session

Stage: 4 (hardware). v2.0 built and packed 2026-12-31, not published by this branch; published is .nxc 1.4 with the earlier colours. No 2.0 on a real Next yet.
Inputs (staged by the record, never in this repo): the 128K snapshot (MD5 757bbabf), three recordings, the loading screen `head_over_heels.scr` (9ce8b2d5), the colours `colours.bin`, `palette.bin`, `dark_dots.txt` and the music's kept trace `head_over_heels_st.ymt` (f691ea82).
Build: `nexclash.py auto` writes `NAME.nex`, `NAME_enhanced.nex`, `NAME_music.nex` and `NAME_enhanced_music.nex` (MD5s in the record; base builds carry the music's banks empty when the trace is there).
Checks: `selftest.py --game head_over_heels --verify` with the Next's ROM (NEXCLASH_NEXT_ROM).
Start with: publish 2.0 in nxc, then the hardware checklist below.
Open: walking pace against the original, play to the end, a sound effect's start with Enhanced colours.

## Inputs and presentation

- Exact 128K archive Z80: MD5 757bbabf443a643cbe376ebfb11baa79, 46,256 bytes, eight RAM banks.
  PC0051/SPFFDA is a captured ROM interrupt, not a BASIC loader; IM2/I97/DI, port7FFD10.
- Default: the original's one colour a room. No colour clash is removed and none is claimed. Both lines are off at the start.
- Enhanced colours: after the Amiga version (Ocean, 1989), the colours and not the drawings. That program holds the Spectrum's
  drawings in four planes under the same numbers, its palettes (eight room schemes, two for pages) and the same room list; the exact
  values were read from the running game. Every lit Spectrum dot has a colour. 577 dark dots have one too: only inside the figure's
  own mask and only where `dark_dots.txt` names them. In 59 drawings the Amiga's picture is another one: nearest colours there.
- Panel: an item's icon is grey until owned; Head or Heels is in colour while played (DrawSprite's own style number).
- Atari ST music: the two tunes of the ST version (Keith Tinman, 1989) on the second AY. ST tune 1 for the driver's 0xC3 (theme), ST tune 2 for
  0xC1 (start of a game). The Amiga program, which still has the driver's numbers, plays the same two pieces for these two numbers
  (compared note for note). For 0xC2, 0xC4-0xC8 and the effects the ST's file has nothing: they stay the Spectrum's.
- Trainers (archive POK MD5 96fa7154f6c45130715db4e6dd0dd7a5): lives 42195=0; immunity 41837=24; ammo 35315=0; spring 35333/35334=0;
  mega 43132=0; respawn 34803=134; hush puppies 36944=0; all items 41602=7 / 41609=153. The archive's first address for lives, 42198, still
  takes a life. The starter addresses are filled again at a new game, so the templates are changed.
- The published 1.4's "Next presentation" line changed three bytes, the G + H hook at 7383; the finished patch has that hook anyway. Nothing is lost without it.

## Runtime and memory

- The game's own bitmap, memory and drawing code stay. Hooks draw the same shapes a second time, a byte for each dot, into a private
  ring at 2000 (the game's B800-B8FF, eight times), and copy the composed rectangle to Layer 2.
- One plane for each drawing with a see-through colour (14, SEE) and LDIX, in place of an image and a mask plane; straight runs for
  shifts, turns, columns and clears; SP pushes for the full-screen clear.
- Scheme hook: the game's one routine that sets attributes gets the scheme number in A (0-7 rooms, 8 all black while a room is drawn,
  9 and 10 pages). The 16 colours are sent there, so the change falls where the game's own does.
- Pace: the hooks' time is a debt. The shift of a drawing and the composing of a rectangle, the game's own code, run at 28 MHz and
  wait at their end until their original time less the debt is over (RENDER_K 104, 6.5 times). Interrupt time counts nowhere.
- Pages: 24 hook code, 25 interrupt stack, 26 helpers, palettes and picture code, 28-75 colours, 76-81 Layer 2, 82-87 music frames, 88 player;
  hidden ROM banks 46/47. Highest bank 47: fits 1 MB with every line on.
- Normal IM2 path FFFF->FFF4->7376 and private IM1 forwarding both run the original ISR 7376-7394 and the banked AY routine.
- Temporary NEXLOAD5B00-5BFF workspace is restored completely.
- Music: 12 bytes of the driver's writer (bank 1, C000) become a call to page 88. The driver runs on as ever, so memory, R and
  registers stay the original's; while one of the two tunes plays, the first AY has no volume and the second gets the ST's frame. H held: the tune stands still.
- DMA and DDMA evaluated against docs/DDMA.md: neither does the masked copy or the shifts; the LDIX and straight runs need no core gate. No DMA is used.

## Evidence and scope

- Recordings: walk 12,000, death 1,200, game over 2,200 frames; every hook's registers with R, all game banks, the drawn dots
  against a separate two-plane model. Death and game over start from a captured collision with set lives; no change after that.
- Broken builds that must fail, each for its own sign: source, position, refresh count, style, scheme, dark dot. Five broken colour sets must be refused.
- All 301 rooms of the game's list: the scheme is the list's (the Amiga version's list is the same), no wrong dot.
- Pace in JNext, 24 rooms (the 16 busiest of 301 by median, 8 others), 60 updates each, standing still, equal random numbers and objects:

| Build | least | mean | most | rooms over 2 % |
|---|---|---|---|---|
| 1.4 | -0.2 % | +18 % | +58.6 % | 18 |
| 2.0 | -0.6 % | +0.4 % | +1.9 % | 0 |

  Longest single update of 2.0: +30 %. Page changes 1.4 to 1.5 frames longer, the picture of a new room 2.2 frames longer, its drawing 3 frames shorter to 0.6 longer.
- Music: driver and player beside the original over a made-up order with every tune and change, and over the recordings' own orders: no
  difference in memory, R or registers; second AY equal to the trace frame by frame. Interrupt: +12 to +39 T in the model, +1 to +4 T on average in JNext. Six broken players must fail.
- The packed 2.0 in OverSpec from the Browser with loaders 26.12.29, .30 and .31: everything on, and ENTER alone, where joystick page, title, crowns page
  and first room are the untouched game's dot for dot; G + H on the title, in a page change and in play. The second AY's log is the trace; behind G + H it stops and goes on at the next frame.
- Sound with Enhanced colours, measured in 1.0's native trials and not again for 2.0:
  Music channelsA/B match; asynchronous channelC effects differ in interrupt phase.
- Not checked: walking pace against the original, pace anywhere but JNext, 2.0 on a real Next, play to the end.

## Rebuild and artwork

- `python -m nexclash.head_over_heels SOURCE.z80 OUT.nex` builds the original presentation; `--assets DIR --loading SCREEN.scr` the coloured one.
- `python -m nexclash.head_over_heels_music trace PSGPLAY Head_Over_Heels.sndh OUT.ymt` makes the music's trace.
- Colours, sources, tool and pack script are private (intake/head_over_heels). Never commit snapshots, recordings, ROMs, colour planes, music or NEX files.

## Hardware review (2.0 not yet played)

- Every line off: loading screen, menus, one room, G + H.
- Enhanced colours: title, joystick page, crowns page; a busy room (moving belts, several enemies); some rooms one after another; panel icons
  before and after taking the bag, the hooter and the bunnies; swap Head and Heels; key selection page; death and game over.
- Atari ST music: theme on the title, start tune, then the game's own sounds; H held; G + H in the theme.

## Design changes

- 2026-12-31: image and mask planes gave way to one plane with a see-through colour. Reason: busy rooms ran up to 59 % slower than the original in 1.4. Earlier warning sign: the
  first pace measurement had only two scenes, both with time to spare.
- 2026-12-31: the shared 1220-line floor and the four-interrupt wait alone gave way to the debt repaid in the shift and the composing: a floor cannot give time back.

## Technique use

- detect.buffer-layout-producer: used: classify all writers feeding the final dirty rectangle.
- detect.drawing-parameters: used: capture actual clipped dimensions and source addresses.
- detect.gameplay-screen-readers: used: retain all original game memory and original screen writes.
- patch.iff-safe-read: used: shared safe reads and exact caller-IFF restoration.
- patch.preserve-r: used: refresh wrap/bit7, original IRQ credits and failing negative controls.
- patch.restore-speed: used: four clocks plus nested rendering and original AY clock.
- patch.pace-limiter: used: 2.0 repays a debt in the game's own code; the minimum guard stays for quiet rooms.
- patch.isr-deferral: no help: timely forwarding is required throughout long drawing spans.

## Lesson use

- lesson.displaced-loop-entries: helped: its loop-trampoline rule fixed the site choice; its scan
  covered back edges only, so the A277/A279 label pair was missed (new lesson in Lessons).
- lesson.pace-debt-fast-body: helped: the debt repaid by the game's own drawing at 28 MHz.

## Lessons


- [kb lesson.snapshot-taken-in-loader: Head Over Heels entry] PC0051 is a captured interrupt, not sufficient evidence of a
  loader. Original simulator execution reaches the menu and rooms; retain the exact archive source.
- [local: Head Over Heels colour source] Its colour reference really is128K and every ninth
  monochrome byte matches its snapshot. All70 figure families match after four horizontal flips; the archive executable is retained.
- [kb lesson.mask-ink-composition: Head Over Heels masks] Colour masks are not binary transparency. Ignoring their painted
  bits made the first offline colour image hollow; preserve the original AND/OR composition per plane.
- [kb lesson.nexload-printer-buffer: Head Over Heels boot] Restore the entire256-byte NEXLOAD printer buffer, not only the
  shorter startup tail. Exact eight-bank comparison passed with the temporary workspace erased.
- [local: Head Over Heels trainers] Runtime data pokes can be valid yet disappear at new-game reset.
  Translate them to the original nine-byte template and test the complete menu-to-play path.
- [local: Head Over Heels dynamic art] A static sprite match does not cover animation XORs or
  constructed doors. The independent monochrome companion exposed both; model their original
  writes before judging a colour picture complete.
- [kb lesson.native-not-simulator-timing: Head Over Heels render budget] A renderer can fit normal update intervals and still
  slow room changes substantially. Include full-room work periods, and label estimates separately
  from native pace measurements. Direct expanded copies avoid the costly bit-plane transpose.
- [kb lesson.paging-write-hides-hook-code: Head Over Heels IRQ stack] Original7FFD writes replace MMU1, so a forwarded music ISR
  cannot retain a private stack at3Exx. A separate stack in spare page25/MMU2 survives those writes;
  the original ISR's observed memory footprint excludes MMU2. Cover the entry stack switch too,
  before the safe IFF read, and bypass the normal bridge when a private bridge calls the original.
- [kb lesson.interrupt-equivalence-needs-timing: Head Over Heels interrupt evidence] Injection checks alone missed the native stack race.
  Run the known failing later-room input again; count original handler entries as well as hardware
  acknowledgements when a pending latch can forward a missed pulse. Equal counts do not prove
  equal timing: the25.132ms gap required a separate per-row poll.
- [kb lesson.im2-ffff-vector: Head Over Heels refresh vector] The actual IM2 route is FFFF to FFF4 to7376. Start the
  reference at interrupt acknowledgement rather than assuming a refresh count at the ISR entry.
- [kb lesson.ay-async-channel-differs: Head Over Heels sound scope] AY channelsA/B match while asynchronous channelC effects
  differ in native traces. Report that distinction; equal write rates alone are not sound proof.
- [kb lesson.nextreg-select-shared-state: Head Over Heels NextREG reads] An ISR can change the shared register-select port between
  OUT243B and IN253B. The mutation selector is now latched during the existing entry DI window;
  boundary injection caught the old version even though register/R and game RAM still matched.
- [kb lesson.interrupt-pulse-in-original-di-window: Head Over Heels pulse phase] Added drawing changes can place a ULA pulse inside the
  original967B sound-bank DI window. Trace the actual interrupted PC, then recover the pending
  pulse between companion drawing spans; do not change the sound routine or dismiss a real40ms handler gap.
- [local: Head Over Heels shift cost] Polling every row adds cost when the row never disables
  interrupts. The shift kernel keeps hardware IRQs enabled and polls pending status every four rows;
  use native handler deadlines and pace to check this separately from pixel equivalence.

- [kb lesson.displaced-loop-entries: Head Over Heels loop entries] Entry-only ABI checks missed loops branching into
  displaced bytes. Keep small whole loops in immutable trampolines, or move the patch ahead of
  every back edge; check original and patched routines through return and run the native room.
- [kb lesson.reserved-transparent-palette-index: Head Over Heels palette transparency] Index255 is painted white, not free transparency.
  Reserve exact duplicate71 and remap painted71 to63 only at final copy; keep source mask values
  untouched. Changing global transparency also requires resetting ULA bright-black entry24.
- [local: Head Over Heels nested clock] Accelerated original drawing nests colour hooks. Track
  the outer game clock separately so both IRQ bridges run AY at3.5MHz even while drawing at28MHz.

- [local: Head Over Heels pace guard] Keep the original four-IRQ wait. A shared1220-line
  minimum guard prevents acceleration of steady play without adding a second four-frame wait;
  subtract held ISR time from the target and discard busy-window debt before the next update.
- [local: Head Over Heels menu glyphs] The fixed one-byte/eight-row menu font uses source
  addresses that overlap companion scenery. Keep these UI rectangles transparent to the original
  ULA, as with the game-built B66D glyphs. Native menu inspection caught a mistake shared by the model.
- [kb lesson.title-key-sequences: Head Over Heels startup automation] A loading screen changes input timing. Anchor
  startup keys to the restored0051/SPFFDA entry, and assert actual player updates before accepting
  a long soak; screenshots of a live menu alone do not prove play.
- [kb lesson.jnext-execute-probe-fires-twice: Head Over Heels event traces] An execute breakpoint can fire twice around an interrupt
  before its instruction actually runs. Count effects at967C, after the original DI, with the
  argument already in D; do not interpret an entry duplicate as another effect request.

- [local: Head Over Heels interrupt paging] The original ISR can leave bank1 selected.
  A recorded interrupt check must start from the recording's current7FFD bank and compare
  the original handler's resulting mapping, not require bank0. Registers/R, game banks
  and AY writes matched at the formerly rejected event; the corrected5000-frame check passes.

- [kb lesson.hook-overwrites-neighbouring-entry: Head Over Heels fill-entry] failed: the Enhanced build
  hooked A277 and its JP's high byte became the first opcode at A279 (fill with E; 0x2F, CPL), so key
  redefinition (762B, E=FF) filled nothing. No recording reaches762B; found by byte proof of the call
  graph (all23 sites: no other entry inside a displaced span). Fixed 2026-12-20: hook A279, A277 falls in.
- [kb lesson.hook-overwrites-neighbouring-entry: R count] failed: two NOPs in place of the dropped
  LD E,0 kept later labels in place but added two R increments; the first A279 replay check caught it.
  Delete a replayed instruction, never pad it.
- [local: Head Over Heels fill-entry verifier] worked: A279 is also its own loop head. The replay
  compares only entries, not re-entries by the taken JR NZ at A27E; hook comparisons and pixels
  stayed68,515 and2,669,808 over the three recordings.
- [kb lesson.snapshot-128k-bank-at-c000: Head Over Heels hook span 0x820F] The hook-span check flagged JR NZ 81B4
  into the crop hook at 820D (target 820F). 8060-81DB is the score/ending string table; 81B4 is ' Y' of 'PEOPLE SALUTE
  YOUR HEROISM'. the static reach got there through CALL C216 at 9684 decoded in the snapshot's bank 0 (7FFD 0x10),
  where the game pages bank 1 first (967F), then fell through data. Proven harmless, not moved: the crown pickup 8895
  sets the fifth bit of 866B and 8D9E prints string CA; original and Enhanced read all 61 string bytes as data, run no
  PC in the table or 820E-8210, and end with equal screens and registers (loopcheck now reads the paged bank).
- [tool tools/asm2profile.py] failed: on Windows it rewrote this LF profile as CRLF (text-mode write),
  so the whole file showed as changed. It now keeps the file's own line ending.

- [local: Head Over Heels upstream] A stamp from a frozen branch does not carry over: main's shared boot code had changed since its base, and the stamp named another Next ROM, so it was verified and stamped again on main's tree with the ROM most games use.

- [kb lesson.masked-plot-one-plane-ldix: Head Over Heels one plane] worked: one byte a dot with one unused colour as see-through, copied by LDIX, replaced an image plane and a mask plane.
  With straight runs for the shifts the coloured drawing ran three to six times faster. It needs a colour that no drawing uses, and figures whose masks only hide or show.
- [kb lesson.pace-debt-fast-body: Head Over Heels busy rooms] worked: the hooks' time is a debt; the shift and the composing run at 28 MHz and each waits at its end until its original time less the debt is over.
  24 rooms went from up to +58.6 % to -0.6..+1.9 %. The time outside a hook's two readings of the line must be measured hook by hook and is scaled by K like the rest: guessed, it made rooms 6 % too fast.
- [kb lesson.pace-compare-equal-random-and-objects: Head Over Heels pace comparison] failed: the first room ranking compared builds in which the menu's wait had stepped the random numbers differently, so enemies stood elsewhere.
  8 of 24 room numbers were not in the game's list and still drew a room. Now: the random step out of all copies, every object's place compared, room numbers from the list, rooms ranked by the median update.
- [local: Head Over Heels average ranking] failed: at the pace ranking; cost one ranking of 301 rooms; the average put rooms first in which the player was hit and the room drawn again. The median does not.
- [local: Head Over Heels full-screen copies] failed: at the page changes; cost one more round of the drawing code; the updates were at the original's pace while page and room changes still were not, for their clears and columns (in 1.4 a new room's drawing took 8 to 14 frames longer). Measure page and room changes apart from updates.
- [local: Head Over Heels unit memory] failed: at the unit tests; cost two runs; a unit with zeroed memory passed code that read the scheme table with the wrong bank in. The units now start from the snapshot's memory.
- [kb lesson.nxc-toggle-adds-no-banks: Head Over Heels music line] failed: the first pack was refused, as a toggle of an .nxc may not add banks (a colour set may).
  The base build and the colour build now carry the music's four banks empty, so the line changes bytes only.
- [local: Head Over Heels tune numbers] worked: which ST tune belongs to which of the game's moments was read from the Amiga program, which kept the Spectrum driver's numbers, and not chosen by ear.

## Friction

- reuse: [local: Head Over Heels recorder] Private128K recorder preserves all banks and AY state.
- retries: [local: Head Over Heels menus] Inspect title, menus and game-over as well as rooms.
  2026-12-20, two verifier-mistake retries: NOP padding failed the R check; a reused name in the new
  units patched the wrong colour offset and hid the old-trampoline control until renamed.
  2026-12-31, design-change: the drawing was written again for busy rooms (Design changes).
- environment: [local: Head Over Heels cards] Real-loader writes use disposable card copies only.
- hand-rolled: [local: Head Over Heels proof] Source-only per-event colour oracle is game-specific;
  native timing and IRQ injection cover its deliberate timing abstraction. Room ranking and pace against the original in JNext: scripts kept with the pace audit, outside this repo.
- scratch: [local: Head Over Heels proof] Portable replay and LDDR units are part of the engine;
  capture/input/artwork-source helpers remain private and do not enter the contribution.

## Stage log

- 2026-12-31 stage 4: 2.0: colours after the Amiga version with a palette for each scheme, dark dots by list, faster drawing with the original's pace, the line Atari ST music, the A279 fix of 2026-12-20 now in the packed patch. All three recordings, all rooms and all planted faults again.
-2026-11-09: upstream on current main: registration (the source package's engines.py line), record order 247 (230 is taken), views; rebuilt both published MD5s and re-verified and re-stamped on main's tree, since the shared boot model and record code had changed since c086e2b.
-2026-11-08: published as .nxc 1.0 (nxc 4a18183) at the owner's request, not yet played by him.
-2026-11-08: fetched main c086e2b, verified the archive/reference, recorded original128K play.
-2026-11-08: replaced the rejected repeated-plane design with direct companion pixels;
  fixed loop back edges, nested clock restoration, IRQ stack switching and palette transparency.
-2026-11-08: connected all drawing paths, restored original pace, added shared pace guard,
  source-only replay/units and death/game-over coverage. Built1MB release candidates and NXC.
-2026-11-08: native loading/menu review found fixed glyphs using scenery colours; preserved
  those glyphs and anchored automated startup to the restored game entry. Final native checks and frozen source proof pass.
  Main refresh is deferred while those checks and this work are in flight; knowledge base c086e2b.

-2026-11-08: frozen source 34fd85a passes selftest --verify --stamp. Default and Enhanced
  NEX MD5s733570c090d77d8f8a8bc52cb7a6719b/4e8ba81e7131c86a9c785ae45f7e4137.
  Real .NEXCLASH default/Enhanced/all-trainer modes rebuild exactly and play on disposable
 26.11 card copies;20000-frame native soaks pass both modes. Source-only contribution prepared.
- 2026-12-20 stage 4 (fill-entry hook fix A277->A279, units, re-verified): 2 retries (verifier-mistake), survey skipped: maintenance fix of an existing engine; no new intake.
- 2026-12-21 hook-span suspect 0x820F (from 81B4): proven harmless by bytes and the win-path state; no engine change, builds unchanged.
- 2026-12-31 stage 4 (2.0: the Amiga version's colours by scheme, original pace in busy rooms, Atari ST music line; full verification passed): 1 retry (design-change), survey skipped: an existing engine with new colours and a new line; no new intake.
