# The design as data, and its check (stage A1)

A sprite design is a file, `FOLDER/design/design.json`: facts, no program. Shared code replays the recording and proves or refutes
them before anything is built.

    python -m nexclash.designcheck FOLDER/design/design.json --rzx RECORDING            the quick steps (minutes)
    ... --steps stage      what stage A1 runs      ... --steps all        every step      ... --steps proof,exits     only these      ... --plant     each step with a fault put in: it must be CAUGHT

One line a step. OK: proved over the whole recording. FAULT: the design is wrong there. CANNOT SAY: the design lacks what the step
needs, or the recording never showed it; this is never an OK. NOT READY: a required fact is missing (named). Exit 0, 1, 3, 4.
The short steps run first and tell all their faults; a FAULT there ends the run before the long ones (`--anyway` runs them too). Details and pictures: `check/STEP.txt`, `check/*.png` beside the design (`--out DIR`). LOOK at identity.png.
Stage A1 (`check`) runs the quick steps, proof, faults, edges, kinds and every step in a file of its own (`nexclash/designstep_*.py`): NOT READY and FAULT stop it; each CANNOT SAY needs a line in the notes,
`- Design check STEP: <an address 0x.... and what you saw there>`; without an address and three words it is no answer. A run begun before this step, and a route that converts no figure, are not asked.
The result is kept (`check.json`) until the design, a recording or a toolkit module it used changes.

## How to fill it in
Go through the required fields in this order; run the check after each group. An address is `"0x9000"` or a number. A range is `"0x9000-0x90FF"`,
in a bank `"bank4:0xC000-0xC0FF"`. An address of code in a paged bank: `"bank0:0xF0B8"`. A value that depends on the moment is an expression over registers (`a`, `hl`, `ixl`),
`peek(address)` (a byte), `peekw(address)` (two): `"b * 8 + (c & 7)"`, `"8 if a > 3 else 0"`, `"c <= 159"`.

| Required | What it says |
|---|---|
| `figures` | a list, one entry for the pictures of one kind and format (below) |
| `draws` | the places that draw a figure: `at` (address of the first instruction), `x`, `y` in screen dots of the top left corner, `picture` (its address); optional `when` (only then a figure), `mirror` (true when this draw turns the picture left to right), `place` (where the game keeps the pointer to the picture), `dots`, `lines` (size when the picture is not listed) |
| `player` | the `kind` of the figure the keys move |
| `most_figures` | the most figures shown at once |
| `hooks` | every address the build patches |
| `sites` | the planned site names |
| `free`, `tail` | memory the build takes; where the start-up tail goes (below 0xC000). `rom_free`: unused ROM bytes |
| `tail_restored` | in place of `tail`, when the tail lies on bytes the game needs and the build puts them back: `"0x5B00-0x5B7F"` (proof: the run folder's `out/*.nex`) or `{"range": , "build": }`. Each build's own boot is run: a byte not put back at the game's first instruction is a FAULT, no build CANNOT SAY |
| `rom_ok` | instructions that read the ROM and ROM entries the design handles, addresses or ranges; `[]` when there is none |
| `proof` | `start` (the picture is complete without figures), `shown` (complete with them), addresses or lists; `buffer` (address, or `"screen"`), `bytes` a line, `lines`, `"rows": "up"` when line 0 is the lowest or `"screen"` for a buffer laid out like the screen, `left`, `top` (screen dot of its corner), `draw`: `mask`, `or`, `xor` |

A figure entry: `name`, `kind`, `picture` (address, list of them, or `{"first": , "step": , "count": }`), `width` in bytes, `lines`, `planes`, `colour`
(`"bright cyan"`: the one fixed colour of the kind). `planes` lists what the bytes hold: `ink` (1 = lit), `dark` (1 = black),
`mask`. Optional: `by`: `block` (plane after plane, the default), `row`, `byte` (planes take turns); `order`: `down`, `up`, `columns`, `cells`;
`mask`: `scenery` (a 1 keeps the scenery, the default) or `body` (a 1 is figure); `mask_at` (one mask for all); `mirror`; `black`: true when no dot of it is lit; `mirrored`: true when the
game turns the picture left to right in its own memory (`constant` then wants every draw to be as loaded or the exact mirror); `bank`; `names`.

| Optional | For the step |
|---|---|
| `recordings` (more of them, beside the design), `keys` (`["O P", "SPACE"]`), `in_play` (expression, true in play), `timer` (frames without a key) | keys, find |
| `unused_behind` `{"0x8123": "a f de"}`: registers and flags the hook may destroy, by the address after it (a value that is only pushed, or lies in the other set, counts as unread) | exits |
| `picture_memory` (watched in place of the pictures), `constant` (ranges that must never change) | constant |
| `repaired` `{"by": "0x811C", "at": "0x811D"}`: the game damages watched bytes and puts them back; `by` writes them last, and at every pass of `at` all are as at the start. `loaded` `[{"range": , "level": "peek(0x9000)"}]`: loaded once per level; a change between two draws with `level` unchanged is a FAULT, one level in every recording CANNOT SAY: patterns made once are proven for that level only. Several tape blocks of one length and address are the sign of such a game | constant |
| `not_pictures` (addresses looked at and found to be none) | neighbours |
| `edges` `{"area": [first dot, end], "handled": {"x248": "why it is right"}, "never": {"left": "why it cannot occur"}}`; sides: `x248`, `over`, `left`, `hidden`. A `never` side seen in the recording is a FAULT | edges |
| `sprites`, only for a design without a sprite set for each figure: `{"grid": [12, 10]}` (all figures composed into these 16 x 16 squares; with proof in the run, what the figures of one picture span must fit) or `{"layer2": "why no sprites"}` | paint |
| `rom_writes` `{"0xB190": "what keeps the Next's memory safe"}`: instructions that write below 0x4000. The original loses such a write; on the Next it lands in RAM the build pages in there | rom |
| `loops` `{"0x9000": "how its pace is kept"}`: every loop beside the main one (`loop`) that waits by a HALT of its own and draws, by its HALT or by the CALL to a waiting routine; `{}` says there is none. After the build each gets its `- Pace loop:` line | loops |
| `ready`: `true` (the standard: every picture is ready BEFORE PLAY, made at start-up from the game's own banks by the recipe the engine gives (nexclash/startpics.py), none carried in the .nex; in play it is only uploaded, cut or stacked for depth), `{"before_play": "what is made on the Next, and when"}` or `{"run_time": "why the pictures cannot be listed"}`, also `{"run_time": {"KIND": "why"}}` for some kinds only. A colour read from the screen is no reason. Without an answer: FAULT | ready |
| `start`: the start keys, `"20-30:SPACE; 200-210:1"`, `""` when the snapshot stands in play, or `{"keys": , "frames": 900}` (how long play may take to begin after them); the notes' `- Pace start:` takes the same text | start |
| `changes` `{"0x8123": "what this screen change is"}` | changes |
| `timing` `{"at", "first_t", "line_t", "new_t", "up"}`: the original's copy, T-states to its first line and for each line; `new_t` the design's | proof, faults |
| `drawers` `[{"name", "entry", "key": [expressions], "t", "r", "must": [[key values]], "force": [{"b": 2}]}]`: T-states and opcode fetches by formula; `exit`: the address after a piece that ends without a RET | rcount |
| `model`: a Python file beside the design | below |
| `list` (one entry for each thing in the game's own list of figures): `at` (where the design reads it), `first`, `size`, `count`; `x`, `y` (screen dot, top left) and `when` (it gives a sprite), with ix the entry's address; `near` (8); `kept` `{"x", "y", "width", "lines", "when"}` for a design that keeps a figure until the game writes its place again: the dots each entry writes | list |
| `hidden` `{"0x8414": "what the design does there", "0x9100-0x91FF": "..", "ink": ".."}`: the places (the instruction that writes the screen; `ink`: ink = paper) that take a shown figure off; `{}` says there is none. Each text says `off`, `cut` (a part stays, or it goes piece by piece) or `stays` | hidden, wipes |
| `readers` `{"0xDB3B": "what it is for and how it stays right"}` (or a range): every instruction that reads screen or buffer bytes holding figure dots and uses the value; `{"kept": "why"}`: the figures' dots stay in the screen and buffer, not concerned | readers |
| `other_ways` `{"0x86F1": "what the build does there"}`: code that enters a hooked routine past its hook, by the address it comes from | hooks |
| `no_hook` `{"0x9675": "why nothing is needed there"}` (the key as in `hidden`): a named place no hook reaches; a `changes` or `readers` entry is asked only as `{"work": ".."}` | hooks |
| `pace` `{"0x9275": {"3x16": 4690}}` (T-states the hook leaves out; the step measures and prints it) or `"why no wait is needed"`: for hooked draws, unless `timing` or `drawers` | hooks |
| `snapshot` (the file a player starts from, beside the design; also `--snapshot`, the runner's own), `rom_start` `"how the build starts"`: it stands in the ROM | start |
| `pages` `[{"slot": 1, "mapped": "hook", "interrupts": "off"}]`: the MMU slots the build's code and data stand in, `mapped` `always` or `hook` (inside a hook only), or `"alt_rom": 1` (the alternate ROM image); `[]`: none. `writes_7ffd` `{"0x9000": "how the page comes back"}` | paging |
| `gaps` `{"small": "all 218: body: eyes and hatching, looked at gaps_1.png", "9400": {"7,12": "air", "3,4": "body"}}` or a file beside the design: where the scenery may show through. One line for all small places; a larger one by the picture's address and a dot of it, which answers for the same shape in the next pictures too | gaps |
| `tape` `{"0x8100": "level 2: its block from the .nex, hooks put back at 0x8130"}` (or a range): every place the game itself loads from tape: what, when, how the build serves it, what puts the hooks back | tape |
| `writers` `{"0x9000-0x9040": "the figure drawer", "0x9A10": "the countdown: stays the game's"}`: what draws things that move | writers |
| `patterns` `{"bits4": 90, "bits8": 0}` (kept on the Next), or `{"cache": {"bits": 4, "two_passes": 57, "upload_t": 9000}}`; a list with `part` for parts of their own | budget |
| `speed` `{"wait": {"at": "0x8000", "to": "0x8010"}, "code": [{"file": "hooks.asm", "at": "0x2800"}], "pieces": [{"at": "0x9000", "to": "0x9040", "entry": "draw"}]}`: the hooks' own Z80 (source, bytes, tables), what each leaves out of the original (`at` to `to`) and at what `mhz` it starts, and where the game waits for its frame (or `"none: why"`). Every field: the head of nexclash/designstep_speed.py. Without it the design is NOT READY | speed, rough |
| `figure_frames`: frames of each recording the two steps above replay (20000; 0: all) | list, hidden |
| `loop`: the address every pass of the main loop reaches once; `routines` `{"0x9000": "sound: the engine noise"}` (`drawing`, `sound`, `waiting` or `game`) overrules the step's guess for a routine and all it calls; `in_play` | slowdown |

A game that builds its pictures in a way no field covers brings a `model` file: functions there replace those of `Design` in nexclash/designfile.py
with the same name (`stops`, `check`, `identities`, `kind_colours`, `own_colour`, `pictures`, `beam`, `in_play`, and `shape(m, picture)` -> (kind, ink, body, dots right, dots down) or None, the figure a draw puts up), and `proof` says `{"model": true}`. A function must not take the name of something the design holds, such as `window`.
A model's `check` object reports to paint what each picture asks for: its `self.sprites = Sprites()` (of designfile), given for each picture by `add` the frame and a dot mask of each figure.
The required fields stay required. A remark goes into `notes` or a field whose name ends in `_why` or `_notes`, at any place; any other name nothing reads is told (step fields).

## Ask of every design
No step proves these. Answer each in the notes before building (yes with the address, or no):

| Ask | Why it matters |
|---|---|
| Is a picture borrowed: does the game draw one kind with another kind's picture, or one record get another's? | colour and sprite go by kind, not by picture |
| Is a figure hidden by paper colour (ink = paper in its cells), or are parts of it drawn in the paper? | a sprite shows what the original hides, or loses what it shows |
| Are ROM bytes used as pictures or noise? | the Next's ROM differs: the build must carry the bytes |
| Is there a second painter of the screen or of a second screen (bank 7, a cart, a colour copy)? | unhooked, it paints over or leaves paint behind |
| Does scenery hide figures (drawn again over them, or figures behind it)? | a sprite lies in front of everything |
| Is the view copied twice with nothing drawn between (a level opening)? | the second copy must show the same sprites |

## The steps
| Step | Proves | Quick |
|---|---|---|
| fields | every field of the design is one a step reads; an unknown one is named with the nearest known. A warning for now | yes |
| names | no site name begins another one | yes |
| sheet | every picture decodes to something: identity.png. Every picture a draw gives is listed: a listed address never drawn inside a drawn one is a wrong address. With a `model` (`check` or `shape`): an unlisted value beside listed ones of the same draw is CANNOT SAY; a draw that gives no picture address at all is the model's | yes |
| paint | a 1-dot paint margin fits the 128 sprites: `most_figures` x the largest picture's tiles; over that, the most one picture of the replay asked for (needs proof in the same run, else CANNOT SAY) | yes |
| free | free memory is never read, written or run (ROM bytes of a 48K game on a 128K recording: in a 48K run too); none of it, and no hook, in a block the game loads or saves itself (`"save_blocks": "why"` when looked at). `holds` `{"0x5D20-0x5DAF": ".."}`: what non-zero bytes there are, and the address of never-run code that writes there (`holds`: CANNOT SAY without; warns of the ROM's variables and the stack's edge) | yes |
| rom | every ROM read, entry and write is declared | yes |
| constant | pictures, hook sites and tables never change; names the pictures no recording draws | yes |
| neighbours | no unlisted picture beside the listed ones, in tables or given by any draw. The sheets (neighbours.png, neighbours_2.png, ..) show each beside the listed figure, laid out as that one is; `lines` a draw really used stand for the whole table, and spots inside a drawn strip are left out | yes |
| proof | scenery + listed figures = the shown picture, dot for dot. `plants`: a `model` is run on changed copies of design.json; moved or left-out pictures it does not see: CANNOT SAY. `paper`: figure dots on cells of ink = paper need `hidden` `ink` | |
| faults | six faults in the list; the proof sees each. A swapped order (d) that shows in no picture: every overlapping pair of the whole recording is drawn both ways; a pair that differs is planted, none: no order to prove | |
| edges, exits, rcount | figures at the sides; registers behind the hooks: the recordings can prove a read, the code (nexclash/liveness.py) that every path writes the register first. OK needs that for all of `unused_behind` (`{}`: the hooks keep every register). Without the field the step prints it filled in: copy what the hooks change. CANNOT SAY names the address that reads it or stops the search (`python -m nexclash.liveness RECORDING ADDRESS`); T and R formulas (no `drawers`: OK only when no LD A,R runs) | |
| changes | pictures of each large screen change, to be looked at | |
| colour, kinds | the original's colours of the player and of each kind; a wrong `colour` is a FAULT. A kind whose `colour` is lost on what it stands on in over a quarter of its pictures: CANNOT SAY with a clearer one, unless it is the original's own or the entry gives its reason, `colour_why` | |
| keys | every key and half row from states in play | |
| list | each figure the original drew that stands on its screen dot for dot has an entry in what the design read before (or kept). A list of changes only fails: a figure standing still is not in it. Figures partly covered, or wholly inside others drawn then, are not asked about. Without `list` the draws are the list: each figure standing at `proof.shown` (or `loop`) was drawn in that pass, else CANNOT SAY. `kept` does not see a screen change outside the list (a new room): a kept place may stay too long | |
| hidden | every place that takes a shown figure off the screen is in `hidden`. A figure drawn again close by moved and is not counted, so a hiding in the very frames of a move goes unseen; an end the recording never reaches is not covered | |
| wipes | every place where something else goes over the figures' picture (clear, wipe, box, text, level) is in `hidden` with `off`, `cut` or `stays`, and that is what the original does there (measured: at once, piece by piece, a part stays, others stand on). Named: `seen`; `ran` with no figure there; `not seen`, a clear in code the recording never reached (LDIR, LDDR, PUSHes, the ROM's CLS from constants). wipes.txt also tells other never-run writers: look. **A warning, no stop, for now**: it named known faults in 3 old designs; of 5 finished ones two gave a false alarm (a copy of colours alone, an answer with two of the words). Half an hour a game. Strict when 6 finished designs give none | |
| hooks | no code enters a hooked routine past its hook unanswered (the flow of what ran; a RET passed with no hook before it: CANNOT SAY); every place of `hidden` (and `{"work":}` of `changes`, `readers`) has a hook in it, before it in its routine, on the CALL of it or named in its text, or a `no_hook`; hooked draws have their times. Code never run is not seen | |
| loops | every loop that waits by HALT and draws is known, so that its time is thought of before the build; a wait without HALT is not seen | |
| readers | every hit test, way test, saved background or spark that reads figure dots is answered: with the dots gone the game would play differently. A value counts unless it only goes back into the screen or buffer, or is written over, on every way the code can take (nexclash/designflow.py; in doubt it counts). Figures that are in no `draws` and what the recording never reaches are not covered. readers.txt lists them | |
| ready | the figures' pictures are ready-made, or the reason is written down; names the room they take. That the list is complete is for proof and neighbours, and for the build's count of figures without their picture | |
| start | the start keys lead into play in a free run from the player's file (`snapshot`). Without the field it tries the recording's own and prints them. FAULT: `in_play` true with no key pressed or on a menu screen of the recording; a snapshot in the ROM without `rom_start` | |
| paging | no write to port 0x7FFD, in the pass or the interrupt, takes a page of the build away (such a write resets MMU slots 0, 1, 6 and 7). What a hook runs of the game's own code while its page is mapped is not seen | |
| gaps | each enclosed place, each pocket with a narrow mouth and each spill of body colour outside the drawing is judged air or body, each distinct shape once; one without an answer is a FAULT, a warning for now. LOOK at gaps_1.png .. (enlarged, numbered); check/gaps.json is the list to fill in. Neither the answers nor the build's paint are proved | |
| release | the file a player starts from (`snapshot`) holds the recording's bytes at every hook and draw and in more than half the pictures; no such file: CANNOT SAY. A warning for now | |
| tape | every tape loader in the recordings' memory that the code they ran can reach is answered in `tape`; one that nothing seen leads to: CANNOT SAY. Disk loads are not seen. A warning for now | |
| writers | every routine that draws something that moves in play is named, and every CALL of such a drawer that no recording ran: a kind left out | |
| leaving | a recording leaves the part (`in_play` true, then false for 10 frames); none does: CANNOT SAY, the sprites' end there was not seen. LOOK at leaving.png | |
| budget | the patterns kept fit the Next's 16,384 bytes (128 of 4 bits, 64 of 8), or a cache is named with its numbers | |
| compared | which of place, mirror, picture, dots and colour the proof compares; a model's own `check` says it by `COMPARES = ('place', 'mirror', 'picture', 'dots')`; without picture or dots: FAULT | |
| speed | the pace, MEASURED: the hooks' code is run on the recording's own passes (2,000 spread evenly, the 200 busiest) with the 28 MHz memory waits, the ULA's waits and the DMA counted, and the game's own wait says when a pass ends. The lower of the two figures counts: OK from 0.98, a WARNING in the line from 0.96, FAULT under it; under 1.00 is always said, and a WARNING over 1.02 (faster only as an option). Read also the worst stretch and the passes that end a frame late or early. A piece "at" a HALT is refused. Not seen: a wait for a line of the picture, music, whether the hooks draw right, a board | |
| rough | `--steps rough`: the same on the busiest passes of 20 stretches, in about two minutes, once the drawing part is written (`"t"`: T of a stub still missing). Run it BEFORE the rest of the design is worked out | |
| find | not a check: unused stretches of memory (only when named) | |
| slowdown | not a proof: does the original slow down in busy scenes, and where the time goes (drawing, sound, game code, waiting, by routine). Information for the design, never a FAULT, and it stops stage A1 only when `loop` is missing; CANNOT SAY without `loop`, under 200 passes in play, or when the recording never gets busy. Read STEP.txt; `?` marks a guess (nexclash/designstep_slowdown.py says how far to trust the times) | |

A recording proves what it shows and no more. Lines and frames are timed as on the recording's machine (48K, 128K or Pentagon). The replay has no slow memory: `designsim.M.slow(clock)` gives a machine with the 48K's waits for a timing question.
A step of its own: `nexclash/designstep_NAME.py` with `run(d, plant)`; `--steps all` finds it. Self-check: `python -m nexclash.designcheck --selfcheck` (a made-up program).

## Findings: what was found wrong, and what is done so that it does not come back
One file a game: `FOLDER/design/findings.json`, later `docs/kb/findings/GAME.json`. Whoever finds a fault (the check of the design by a second person, the builder, a look,
a board, a player) writes it there, not in free text; `python -m nexclash.loopcheck findings` (nexclash/findings.py) has the commands:

    ... findings looked FILE --by "design check" --what "all pictures, hooks, memory"      also when nothing was found
    ... findings add FILE --by "design check" --class GAPS-BY-DRAWING --what ".." --evidence ".." [--fatal]
    ... findings answer FILE F1 --state planned|repaired|left|"no fault" --repair ".." --cause ".." [--caught B2="why it did not see it"] [--missed ".."]
    ... findings take GAME FILE        into the game's own file      ... findings        the overview

- B1 does not start while a finding has no answer, or nobody wrote down a look. B2 does not pass while one has no class, cause or evidence, or is only planned.
- A new version of a released game (`tools/marks.py version`, and CI) needs a finding with `version`, its `cause` (design choice, missing or wrong rule, tool, hand-over)
  and `why_not_caught` for each stage that could have seen it. "not known yet" may stand and stays on the overview. The notes' section `## 1.1 ..` may say what was wrong (leave `what` out);
  what the toolkit has to repair stays the notes' `[repair: ..]` tag. A version that repairs nothing: `--feature`.
- A class (docs/fault_classes.json; a new one: `--means`) that was fatal once or hit two games has a check or a dated task with an owner. A rule in a document is no check. When a
  finding's class has a check, the tool asks why the check missed it. A task or a warning past its day is OVERDUE: the overview tells it first and a release waits for it; no other work does.
- A check that is not reliable yet is a warning and stops nothing; its entry holds the real case it was proved on, the false alarms on good games and the day it is decided on again.
  A step newer than the run only warns too.

## Two made-up designs
Masked sprites in a buffer, copied to the screen in one go:

```json
{"game": "made-up one", "player": "runner", "most_figures": 5, "ready": true,
 "figures": [{"name": "runner", "kind": "runner", "picture": {"first": "0x9400", "step": 64, "count": 8}, "width": 2, "lines": 16,
              "planes": ["ink", "mask"], "colour": "white"},
             {"name": "guard", "kind": "guard", "picture": ["0x9600", "0x9640"], "width": 2, "lines": 16, "planes": ["ink", "mask"], "colour": "bright cyan"}],
 "draws": [{"at": "0x8200", "x": "b * 8 + (a & 7)", "y": "c", "picture": "hl", "place": "ix + 5"}],
 "hooks": ["0x8020", "0x802A"], "sites": ["drawer.entry", "copier"], "free": ["0xB000-0xB1FF"], "tail": "0xB000-0xB07F",
 "rom_ok": ["0x0038"], "unused_behind": {"0x802D": "a f bc de hl"},
 "proof": {"start": "0x8010", "shown": "0x802D", "buffer": "0xA000", "bytes": 32, "lines": 128, "top": 64}}
```

XOR figures drawn straight on the screen, ink and size from a record at IX:

```json
{"game": "made-up two", "player": "ship", "most_figures": 9, "ready": true,
 "figures": [{"name": "ship", "kind": "ship", "picture": "0x7000", "width": 1, "lines": 8, "planes": ["ink"], "colour": "yellow"},
             {"name": "rock", "kind": "rock", "picture": {"first": "0x7008", "step": 32, "count": 4}, "width": 2, "lines": 16, "planes": ["ink"],
              "order": "columns", "colour": "bright white"}],
 "draws": [{"at": "0x6100", "when": "peek(ix) != 0", "x": "peek(ix + 1)", "y": "peek(ix + 2)", "picture": "peekw(ix + 3)"}],
 "hooks": ["0x6100"], "sites": ["plot.entry"], "free": ["0xF000-0xF0FF"], "tail": "0xB800-0xB87F", "rom_ok": [],
 "proof": {"start": "0x6040", "shown": "0x6080", "buffer": "screen", "bytes": 32, "lines": 192, "draw": "xor"}}
```
