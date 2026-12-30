# Finders Keepers (Mastertronic, 1985; 48K, Magic Knight 1) - engine `finders_keepers`

Techniques: `detect.gameplay-screen-readers`, `patch.xor-overlay-keep-ula`, `patch.whole-altrom-image`, `patch.restore-speed`

## Facts
- Figure plotters: 0x9A05-0x9CD8: the one XOR plotter, draw and erase
- Snapshot: Finders Keepers (1985)(Mastertronic)[Magic Knight 1].z80 (TOSEC), in game at the menu (8 = play), IM 1.
- One plotter 0x9A05 for the five figures (0 the Knight, 1-4 the room's creatures; the enemy loop at 0x75C7 plots
  5 - B). Table 43632, 8 bytes: x, y, frame, ., dx, dy, colour, mask. A call XORs the old image (entry frame at the
  entry place) with the new one (frame 41328 at 41329, 41330), then writes the entry back (0x9CD0). Frame f is
  16 x 16 at 43696 + 32 f (the plotter walks it backwards from 43727 + 32 f); frame 0 is blank, so a first draw and
  an erase are the same call.
- Attribute painter 0x9CD9 (called at 0x9A3E): cells = (attr AND mask) OR (colour AND NOT mask), skipped where the
  room map at 43197 is set. The Knight 0x47/0xB8, creatures 0x0n/0xF8; the spinning axe and the dragons sometimes
  0x28/0x00 or 0x00/0x00 (whole cells: black on cyan, blacked out).
- Room set-up 0x7A26 (8 callers) copies the room's four entries; 0x88F7 zeroes every frame before a full-screen
  window (0x7818); room number 41656; 0x703F starts a life in that room. Strength 41530 (72), hit routine 0x8579.
- Readers of the screen and attributes: the plotter's own XOR, LDIR fills, the painter: the game never reads figure
  pixels or colours back.

## Decisions (defaults; whole-cell figures kept as drawn)
Every figure with its own ink becomes sprite n over its own pixels in its ink (BRIGHT from the entry, or from the
cell when the mask keeps it); the painter is skipped for it. A figure whose mask is 0 or keeps the ink stays as the
game draws and paints it. Rooms, panel, text stay on the ULA.

## Results (2026-11-21)
Recordings (machine-played, the toolkit recorder): fk_s1/2/3 (exploring, seeds 1-3, 12,000+ frames each) and
fk_rooms (rooms 0-22, 600 frames each, room poked, entered at 0x703F with the Knight's frame 0 as the game's own
callers do). Verify IDENTICAL on all four (52,127 frames, 16.3M sprite pixels); unit tests pass (the plot hook
6,912, room and erase-all hooks from every state, each at the four CPU speeds); negatives 9/9 (2026-11-22, after
the hooks were changed to restore the caller's CPU speed). Record docs/records/finders_keepers.json, stamped.
Tang board: loads with automap on and 124 leftover sprites, plays. OverSpec from the .nxc menu: plays.
Verifier limits, counted: a segment snapshot taken inside a plot, or in a transition, leaves that figure unchecked
until the next room set-up.

### 1.1 (2026-12-25): the original's speed
1.0 ran at 0.945 of the original's speed: every draw sends the figure's picture (128 pattern bytes) and built each byte pixel by pixel,
95 T a byte at 28 MHz. A table of 16 x 2 bytes (4 pixels -> their 2 pattern bytes) on a page boundary brings it to about 40 T: 0.998 in
JNext (1,094 updates), the picture the same byte for byte. Nothing else changed.

### 1.2 (2026-12-26): no figures over the text windows
Owner, KS3, 1.1: "does the original leave sprites on the screen once the character has left the first room?" It does not. The get, trade
and list windows wipe the play area through 0x84E8 / 0x84ED (common part 0x84F0), not through 0x88F7, so the sprites stayed on them, in 1.0
too. The hook at 0x84F0 hides all five; the game draws them again when the window closes. The window's text and its key are the original's.

The two edition records (dumps [a] and [a2]) kept their 1.1 MD5s then; moved to 1.2 on 2026-12-30. Builds from the commit
before the window hook give their 1.1 MD5s, from the hook's commit their 1.2 MD5s; the hooked bytes and 0x84E8-0x850F are the
main dump's. No recording of either dump: no replay, no window check.

## Open
- A check that names an edition record whose engine stamps are older than its primary's after the primary got a new version.

## Lessons
- [deferred Open: reconsider when a check compares an edition with its primary] failed (1.2): a shared engine change moved
  the main record only; the edition records were found by the full rebuild before 1.6.0.
- [local: a wipe of the play area with no hook] failed (1.0, 1.1): the replays compared the figures at the loop head only, when a window is already
  closed. Look for every routine that clears the area the sprites stand on, and open every window once in the picture check.
- [kb lesson.window-check-both-ways: nexclash.windowcheck on a recording that opens the windows] worked: 1.1 fails (the Knight left over the GET window), 1.2 passes.
- [kb lesson.pattern-upload-cost: a table of 4 pixels -> 2 pattern bytes] worked (1.1): no cache and no RAM needed, pace 0.945 -> 0.998.
- [local: negative controls] the room set-up and erase-all controls were caught only when a recording reached them
  after a sprite was shown; unit cases from captured states (every sprite shown, the hook run) now catch them always.
- [kb lesson.speed-latch-restore-caller-speed: the card already covers it] every hook left NR 7 at 3.5 MHz; HK_IN keeps the caller's speed on the stack (card patch.restore-speed).

## Friction
- reuse: [local: Magic Knight's verifier shape (events, truth layers, units) followed; patch.restore-speed card as written]
- retries: [local: the first record run missed two negatives on three recordings; unit cases added, re-run]
- environment: [local: reference files staged from the scratchpad; not yet in specnext]
- hand-rolled: [none: the hook unit cases use the engine's own event()]
- scratch: [none: the staging script stays in the session's scratchpad]

## Lesson use
- lesson.pattern-upload-cost: used (1.1: the upload was the lost time; the table was enough, so no cache)

## Technique use
- detect.gameplay-screen-readers: helped: `scan --writers` showed only the plotter's XOR reads figure pixels.
- patch.xor-overlay-keep-ula: used: the XOR kept, one sprite per figure.
- patch.whole-altrom-image: used: hooks at 0x386E in the 48K ROM image.
- patch.restore-speed: used: the caller's NR 7 kept and put back.

## Next session
Version 1.1, 2026-12-25. Open: a play of 1.1 on a board (1.0 was played on a KS3, 2026-11-27). Keys: 8 starts; K X N I in play (what each does: not noted).
