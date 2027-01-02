# The look: what the finished pictures must show, and the rules behind it

For the agent in B2 whose build is looked at, for the designer in A1 who picks colours and outlines, and for whoever reads a failing item.
The forms of the notes lines stand in docs/NOTES_LINES.md.

## In this order (B2)
1. `runner.py -d FOLDER static` (a minute at most): every notes, record and source test of the stage's `check` alone. Each line is FAIL
   (only another build cures it), STOP (`check` refuses it: a fix), TO WRITE (a line only the pictures give) or WARN; the first
   three end it, and the precheck, with exit 1. `notes [STAGE]` (A1, B1, B2) lists every notes problem and names the steps it did not run; at A1 also every `- Routine`
   line against the code, and a site name that starts another (`python -m nexclash.sites unclash GAME` renames them).
   `spans` runs B1's hook span step alone on FOLDER/out.
2. `md5s [--write]` holds the record's .nex MD5s to the full build command (seconds to minutes); the precheck does it first.
   `early [--nex FILES]` starts the finished .nex files from their title in JNext, plain beside sprites: play reached, not blank
   or frozen, sprites on (a step of B1 and, before the whole recording, of B3).
3. `precheck` before the counted `check`. It is free: no attempt, mark, flag or notes line. One line for each step on FOLDER/out's build: the dry
   runs, the start-up (sprite patterns read past their page, a see-through hole in the screen's 32 colours), a short JNext reach probe of
   every .nex (no JNext: said, a fail for 128K), the pace, the divergence check (48K; `check` takes its result) and the checklist below.
   `--verify` first runs the 2000- and 20000-frame quick verifies, with the planted faults counted; `--nex FILES` checks other files.
   `check` reuses a pass of a quick verify, its own or `precheck --verify`'s, on the same build, inputs, package versions and `NEXCLASH_*`
   settings, notes edits aside (`REUSED`; `--rerun` runs it).
4. Look at the pictures, write one `- Look moment K:` line for each (K = 1 to 4; "fault: ..." is a fault; the lines of an earlier
   build do not count), and the `- Pace loop:` lines asked for. Then `check`.

Bulk `check` exits 6, NOT COUNTED, when no precheck passed on the record's .nex MD5s with the same version of the checks, the same pace lines and
the same look settings (`See-through`, `Figure colours`, `Figure outline`, `Figure mask`, `Player colour`, `Attribute squares`, a default not
covered); when a 128K game's JNext is unset; when the look's moments reached no figure (start keys needed); or on an exception in the toolkit or
the engine with no FAIL verdict before it. FOLDER/out gets the verify's own build (this checkout's, checked against the record's MD5s; a build made with `--nex` gives
`*_sprites.nex`): pace and look never use an older one. In single mode the user looks (docs/BULK.md, the table).

## The checklist a-h (`bulkmode.LOOK_ITEMS`)
Measured at every moment. A failing item is a counted fault.
- **a It reached play.** Fails too when the sprite build never reaches a moment's game progress (twice the frames); when neither the simulator
  nor the emulator gave a pace; when every moment shows the same still screen with no sprite (a start schedule is needed; no sprite or room
  fault is reported then); when no sprite was ever shown (when the before side never ran the `Pace pass`, the reason names the start keys: a notes fix).
- **b The same room or area** (figure cells left out). Between the moments the two runs are read frame by frame, second screen and Layer 2
  as shown: a room change shown wrong for two frames or more fails (one room's dots in the other's colours, a figure of the old room left in the
  new: `nexclash/roomshown.py`, look/room_change.png; `- Room change: kept: <reason>`).
- **c Every figure a sprite, solid inside its mask, with its outline.** No transparent pixel enclosed by one figure's own sprites
  (`bulkmode.mask_holes`), counted only where the original draws its figure there (`bulkmode.original_figure_holes`): a gap between two touching
  figures is none, nor one the original's own mask blanks. An outline where the figure would merge into its surroundings
  (`bulkmode.missing_surround`): its ink is the paper's own colour, or meets its own colour over more than a tenth of its edge (the paper, or
  scenery ink or a sprite where the original shows another colour: its mask kept them apart). What the build's clip window (NR 0x19) cuts off is not counted. Touching the same colour where the original does too is the original's look.
  The outline comes in place of the game's own mask surround, or from the shape; against a contrasting colour it is allowed, not required.
  No outline where the answers say `Outlines: no`.
- **d The front figure hides the back one, in the original's order.** Where two sprites overlap, the original's pixel says which is in front. Only
  overlaps where the original also shows a figure vote, never scenery, and an XOR-drawn original does not (`bulkmode.depth_votes`).
  Not judged while the original hides part of a figure behind scenery and our sprite shows it (`nexclash/hiddendots.py`,
  look/front_scenery.png): cut it, or `- Front scenery: <figure, place: why it is right>`.
- **e No sprite where the original shows no ink**, nor one left on the first screen after play ends, when the run gets there
  (`bulkmode.left_on_menu`; else said as not judged). A figure over its own game's ink on the build's screen is no left-over: the moments are out of
  step, so it is judged against the build's own screen and listed as a `LOOK NOTE`; a stale sprite has no ink of its game under it
  and still fails. Before it fails, the original also runs with its R register turned: a control run whose figures stand where the build's do judges the moment.
  Where a game's figures go by its timing, a moment with the two pictures in different states is "not comparable" for e, never a
  pass; a sprite that stands through two moments still fails.
- **f Sprite colours stand out from the paper behind them, one fixed colour per figure type**, from the colours the original shows at some moment
  of its run (dark white is always allowed; any other fails). A colour it has not shown by the last moment: its run goes on to the build's limit, twice the
  frames, then the recording's play is searched (`recorded_colours`). Counted on the sprites and the aligned scenery only, without the cells
  whose attribute blinks in the original within 12 frames (`bulkmode.compared_pixels`).
- **g HUD and scenery unchanged** (cells away from the figures). Other scenery at a moment with no sprite is looked for in all of the original's run:
  there, the build is only out of step, a `LOOK NOTE`; nowhere, not judged, with the shares. No cell in a screen colour the build never wrote and the Next shows wrongly (`nexclash/setupcheck.py`).
- **h No gap of a figure filled in** (`bulkmode.filled_holes`). Solid is the figure's body (`nexclash/figmask.body_masks`: the game's mask, else its
  shape), so the space between legs, under an arm or inside a ring shows the scenery. Two figures that touch are judged each by itself;
  another figure standing in a gap, told by its sprites, fills nothing. A sprite covering a gap past a 1-pixel surround fails; a closed plain
  region (a shirt or a ring) is asked, not failed, and a `- Figure mask:` line settles one either way (matched by its size and place in the figure,
  said in a `LOOK NOTE`). A gap the original's own mask blanks (its scenery ink is hidden there) may stay open or be filled in one
  fixed colour; a fill in the colours of the cells behind fails. The figure is the original's ink against the build's own screen, or, where the
  build keeps its figures there, against another moment of the room or plain paper; none told at any moment: not judged.

Two more that only warn for now: the precheck's row `sprites left on or off` (nexclash/standcheck.py, docs/CHECKS.md) plays the recording round
every kind of clear, box, death and level change in both builds at every frame: look at look/stand. Neither it nor the room check sees a
room the two runs do not both reach, or a screen that scrolls; a `LOOK NOTE` says so.

A route that converts no figure (Defaults 1, 3 and 5 `not covered`) has c-e not applicable, and a sprite shown then fails c (a Layer 2 line overlay is no
sprite). A game set `- See-through: yes` has the pixels through its figures show what the original shows, and the pieces of one outline sprite are one figure.

What an item could not judge stands in the checklist (`f pass, but not judged: ...`) and in FOLDER/look/bulk_look.json `not_judged` ({letter: why}); an
item with a fault is never listed there (`unsure` keeps its open parts).

## The moments
The plain build (or the original snapshot) and the sprite build run with the same keys (the pace start and the held keys, not the recording) in the
toolkit's simulator. Four moments are compared. The sprite build's is taken when it has run the `Pace pass` address as often as the
original had (game progress, not the frame: a slower build is not on another screen), then the frame nearest the original's screen within a 20th of the
frames (attributes only). Without passes: the nearest screen either side of the frame. A `LOOK ALIGN` line says how. The moments come after the
start schedule ends (`20-700:1` holds 1 to frame 700: no moment falls on the menu). With a person's recording they follow its route (docs/PACE.md).
- A moment whose build picture still shows another room is "not comparable" (only the build's own checks there). With no comparable moment the look is no
  pass and no counted fault: fix the `Pace pass` or the start keys.
- When the rooms or the scenery differ, the original runs again at other interrupt phases (timing-random games) first.
- Random numbers that go by the timing part the two sides after some seconds: `- Look frames: N: <why, with the address of the seed>` takes the
  moments within the first N frames of play (200 or more). Only when the usual ones show the figures in different places.

## The rules for colours, outlines and items
One place for these rules: every other page points here. They are the owner's (2026-12-22, 2026-12-26, 2026-12-31).

### The player's colour
1. A player with a colour of its own in the original keeps it, black included: `- Player colour: game ink N, bright B: <evidence>`, or, when the game itself
   sets it level by level, `game by level: <evidence>`.
2. Without one (it takes the colour of whatever cell it stands on, or the room's one ink) it is judged for this game, by what reads best:
   `judged white: <evidence>`, `judged dark white: <evidence>` (`dark white: <evidence>` is the same), `judged black: <evidence>` (never without an outline), or, only
   in a monochrome or low-colour game, one calm colour: `judged muted <colour>: <evidence>` (not bright), with the word monochrome or low-colour and what shows it.
3. The person making the build may pick another: `chosen ink N, bright B: <who>, YYYY-MM-DD, "<their words>"`.
4. No player figure at all: `none: <why>`. Two players: each its own fixed colour, player 1 as above.

In bulk mode the notes' own colour counts, else the answers' `Player colour:` key, else what you judge: never a question.

A1 shows the choice as a picture. `runner.py -d FOLDER player` draws frames with their pixel scale, from the run's recording or, with none (or `--keys`),
from the snapshot played with the start keys and moves. Pick one where the figure the keys move stands clear of others and of detail, run
it again with `FRAME X,Y` (a point on its middle) and copy the `- Player figure:` line it prints (a player who stays put over a
scrolling view: a frame with a plain part behind him). `check` then makes `design/player_colours.png` in the run folder (never committed), the outline as the
notes give it: the whole player and nothing else must be in the new colour, or take another frame. `not told: <why>` only where the frames do not show who the player is, or there is no recording and the start keys are not known; the colour is then asked in words.

### Every other figure
- **One fixed colour for each kind of figure, chosen once. Never read from the screen's cells at run time**: figures flicker colour as they move.
  In a monochrome or low-colour game it may be a muted colour; bright ones beside each other look wrong there.
- A figure follows varying colours only where the game itself writes that figure's own colours: `- Figure colours: game: <figure>, <figure>:
  <evidence>` covers those figures only; `by type: <evidence>` where two kinds share one shape in their own fixed colours.
- A colour the original never shows fails item f unless the owner kept it: `- Colours kept: #RRGGBB, ...: owner YYYY-MM-DD, "<their words>"`. Words
  that exist, copied, never written for them; only those colours, and the checklist says so.
- **Items** (pickups, objects, enemies, anything drawn over the scenery) carry their colour inside their own shape and outline, as sprites, never as attribute squares. One the hooks cannot
  convert: `- Attribute squares: kept: <reason and evidence>`.

### Outlines
- **On by default** when the sprites are single colour, and wherever a figure merges into objects or other sprites. **An NXC option always**: `No figure outlines`, off, or
  `Figure outlines`, off, where the default has none.
- **One dot wide, in four directions** (up, down, left, right; no diagonals), **one fixed colour: the play area's main background colour in its exact shade**
  (black on black, dark white on dark white: a clean gap, never a brighter ring). Rooms of one colour each: that room's, from the game's room data.
- What the game's own picture already has round it IS its outline and stays as drawn. A dark line stays dark, never trimmed for ours; a ring of lit dots
  outside it takes the floor's colour, never the body's. No second ring: ours only where a lit body dot would touch the scenery.
- A mainly black figure the dark scenery swallows keeps a visible outline, dark white. Light figures on a bright field (white and yellow on bright green) take black.
- One single-colour figure that needs none beside outlined ones: `- Figure without outline: <colour> <what it is>: <evidence>`; never the player's nor black.
- Since 2026-12-26 every figure's sprites keep a 1-pixel margin, outline or not, and the option is pattern data only: an engine with
  `RECOLOUR['roles']` and `paint_figures` (`nexclash/figpaint`) needs no toggle code, its build gets the twin and the menu line from the patterns. Else
  `figoutline.toggle(<build without>)` / `figoutline.toggle_on(<build with>)` adds the entry to NAME_outputs.json "toggles".

### See-through
The original's own see-through effects are looked for, not guessed (`nexclash/seethrough`, a provisional rule): figures XORed or ORed over scenery,
figures wearing the colours of the cells they cross, a mask that leaves scenery showing. The survey prints `- See-through effect: yes|no|unsure: ...`;
A1 needs it answered. The default build stays solid; a `yes` keeps the original's look as the NXC option `Original see-through`, off
(`seethrough.toggle(<build as the original>)`); B2 fails (no attempt) a `yes` without its option. Where the look is a taste call, both are built: the standing design is the default, the other the option.

### The owner's words
"sprite should stay 1 colour only, for the main player, this should be the dark white colour. for other items, a single colour only (unless the
game provides varying colours)"; "not every game should have a white character"; "''up down left right'' pixels only, no diagonals. Outlines should always
stay a single colour"; "outlines are tricky and aesthetic, generally YES, when sprites are single colour"; "outlines are optional in NXC so should be
togglable", "the safest is to always allow for it"; "the original game has a clever transparency effect which should be maintained"; "all the other items shouldn't have attribute squares ....The colour can be contained within their outlines."

## What enforces them
- A1 and B1 fail a `- Default 4:` line that reads the colour from the screen (`bulkmode.default4_problem`; its word list is an early warning only: item f judges what the build shows).
- Item c: an outline pixel that touches its figure only diagonally, a second ring, a second outline colour, in one figure or over the run; a
  single-colour figure with no outline at any moment and no `- Figure outline: none: <evidence>`; a declared outline no figure shows
  (`outline_problems`). The outline is the ring reached from outside the figure (`nexclash/figsplit.py`), so the graphic's own lines in that
  colour are none, nor is an edge line the original's picture shows itself (its mask's surround is no line; on plain ground its corner dots are not judged where the notes say
  `none`); two pixels deep with the original's lines unknown is not judged. Two build rules hang on item c: an outline fault marks only `outline-1px-4way`, a hole or a lost surround only `sprites-solid-depth`.
- Item f: one figure in two body colours over the whole run (`figure_colour_faults`; `nexclash/figlog.py` follows each figure through every frame,
  whatever sprite or pattern slot it uses). A fault: one shape in two colours in one figure or at different times, or a figure whose colour goes
  with its pose or place and back. A `LOOK NOTE`, yours to judge from the pictures: two figures of one shape on screen together, each in its own
  colour; a figure that changes once, or while it stands still, or part of one that is painted. `game:` covers as many changing figures as it names; `by type:` still holds each figure on screen to one colour.
- Item g: a cell under a sprite whose attribute differs from its figure-free value at another moment of the same room, or a square left behind
  (`attribute_squares`). Only where the scenery round the figure stands the same at both moments (a room that scrolled is no evidence); left behind: only where the
  build's own colour changed since a figure came (`left_cells`: the original's trail is not the build's). Where a figure stands from the room's first
  frame on, who coloured the original's cell tells: its room drawer, then the build's other colour is a square left; the figure's own code, then a build with the room's colour is clean and any other is not judged.
- A hook's write that a ROM swallows (`pacerun.watch_rom`: hook variables beside alternate-ROM code never change on the machine) fails the look, the divergence check and hookdiff.
- The player's colour is no part of item f: the look cannot tell which figure is the player. The checklist line and bulk_look.json `player_colour` say
  how many figures shown have the colour, `not confirmed`; the rule `player-colour` is met only by the owner's look at that build. Neither the notes' words nor an engine's `COLOURS` / `colour_identity` (what a paint file's keys mean) stand in for it.
- Not judged, with how many and where the first is: a figure whose outline (c) or gaps (h) were read at no moment in any pose; a black figure beside
  outlined ones (c); one whose colours were not read in most of its frames, or that only crossed cells of its own colour (f); d with no overlap in the four moments; a figure
  always on cells of another colour than those round it, as in the original (g); g where the notes keep items on the ULA.

## Masks: what belongs to a figure
- `- Figure mask: NAME frame N|all X0,Y0-X1,Y1 hole|body: <evidence>` settles one gap.
- A game that draws through a mask: name it, a line a picture or table,
  `- Game mask: NAME: picture 0xADDR, mask 0xADDR|none, WxH, rows|rows to and fro|columns|cells, set|clear[, N pictures 0xSTEP apart][, bytes N apart][, bank N]: <evidence>`
  (set / clear: which mask bit is the figure; `rows to and fro`: every second row runs from right to left). The look reads the bytes from the start state and takes that mask as the body of a figure that is that picture.
  The line proves nothing by itself: item h fails when the mask does not hold the picture's ink, is a whole box, is read by no code of the game in the
  run, or the original shows scenery inside it. The picture's own ink is never counted as the build's outline (item c), also at a moment the original
  shows another pose, when the game draws the picture mirror-wise, and when the play area's edge cuts it (a third of its ink must show). A mask that
  has the ink's bits set too (AND it, then OR the picture) is refused as a body: give such a picture `mask none`; item c knows it by its ink.
- An engine that puts its figures together at build time (tiles, several masks) names them itself: `look_pictures(snapshot)` -> [(name, ink, body,
  line, mask)], sets of pixels, one a pose, all from the game's bytes: the original's ink, the body, the build's dots in the line's colour, the game's
  own mask. The look believes a body only where the original's screen shows that picture and no scenery inside it (item h); the mask's corner dots
  are the game's, and a figure that is such a picture dot for dot has no outline of the build's (item c); a second outline colour only where scenery in front cuts a figure into strips (ring ropes) is its inside if such a picture says so, else not judged.

## After the checklist
A pass adds `- Look: agent-judged DATE, checklist a-h passed ...; defer-to-owner` (below an owner's look, as a machine recording is below a human one; the
owner may overturn it) and `- Look owed: DATE, ...`. The beta release follows B2 and does not wait. B3, the optional upgrade to the
full-recording proof, does: `next` and `check` at B3 exit 5 ("waiting for the owner's look: <pictures>"; no park, no fail, no attempt: move on to another game) until the
notes hold the owner's `- Look: YYYY-MM-DD, pass: <their words>`. `fail: <their words>` sends the run back to B2 with them as the reason. The pictures
(FOLDER/look/bulk_m*_before.png, _after.png, _flip.gif) wait for the owner's batch look; `batch-report` writes `batch_report.md` (stage, result, reason, pace, cost from the
journal and docs/kb/cost) and `batch_gallery.html` (every pair).

## What the look cannot see
- Keys: without a person's recording the pictures use the pace start and held keys; a game that needs a route to show its figures parks, or passes on what those keys reach.
- Sprites: the picture check draws anchor sprites, mirrored, turned and scaled (no relative sprites), over the ULA in the standard colours. A build
  that shows no sprite at a moment is judged on its Layer 2 (256 x 192 only, the first Layer 2 palette); the tilemap is drawn in its place among them as scenery
  (`nexclash/tilelayer.py`; its colours are not judged: look), and a layer that is on and not drawn is named beside item g. With `- Default 1: not
  covered:` (no figure plotter) that overlay is lines, so items c-f judge no mask, surround or figure colour on it.
- Moments: a figure that appears only between the four is not checked (the owner's batch look is). Aligned by the `Pace pass` count and the nearest screen;
  without a count, a drift longer than the window is not comparable. After a game-flow shift (random numbers stirred by other timing) the build's moment is another
  game moment: item e then reads the build's own screen, which needs a build that still draws its figures on the ULA under the sprites.
- Depth (item d) needs two sprites over the same pixels at a moment, and the original's figures at the same place. Holes (item c) are enclosed pixels of a 4-connected figure: a hole open to the figure's edge is not seen.
