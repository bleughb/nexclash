# The mouse: an NXC option (shared)

The Next presents its PS/2 mouse as a Kempston mouse, the common Spectrum mouse. `nexclash/mouse.py` lets a game use it: by turning on the
reader the game has, or by adding the mouse where the game moves its pointer or bat. A game gets the option only when its notes ask for it;
it is off by default, and the build tells the player ("Mouse support: an option, off by default").

**No real mouse has checked any of this yet.** Checked: the Next core's published source, a simulated mouse, and finished builds in an emulator
that models the Next's mouse. Still open: how a real mouse feels (speed), and the test below on a board.

## What the Next gives

| Port | What |
|---|---|
| 0xFBDF | X: counts up to the right, wraps at 256 |
| 0xFFDF | Y: counts up when the mouse goes up (away from you), wraps |
| 0xFADF | bit 0 right, bit 1 left, bit 2 middle: **0 = pressed**; bit 3 always 1; bits 7-4 the wheel |

- Only the low byte and address lines 11-8 are looked at. Movement is the difference between two reads, as a signed byte.
- 0 = pressed is what the core's source and the games' own readers do. The core's port list and the Next manual say 1: do not follow them.
- NextReg 0x0A (speed, left and right swapped) is the user's own setting: never write it. NextReg 0x83 bit 5 switches the ports: leave it on.
- The PS/2 socket must be set to Mouse in the Next's settings (the default from core 3.00).
- With no mouse the counters stand still and the buttons read as up, so the option does no harm.

## Which route

`python -m nexclash.mouse look GAME.z80` (the survey prints the same) says whether the game reads a Kempston mouse.

| The game | Notes line | The build |
|---|---|---|
| reads one, and its own menu offers it | `- Mouse: own: where the player chooses it` | nothing to build |
| reads one behind a switch no menu sets | `- Mouse: switch ADDR:OLD>NEW: evidence` | the option sets the byte |
| has a pointer or a bat, no mouse | `- Mouse: patch ...: evidence` | hooks add the mouse's step |
| is steered by keys only | `- Mouse: none: why` | none: a mouse turned into key presses plays badly |
| drives an AMX mouse | `- Mouse: amx ...: evidence`, or `switch` when it has a Kempston choice too | the Next's counts go to its own mouse code, see below |

## The patch

    - Mouse: patch x 8E2D a limit 14; left 848A (9595)|10; org EC00; ram EF00: evidence

All numbers are hex. The parts, `;` between them:

- `x SITE a`: at SITE, register A holds this pass's signed step. The mouse's step is added to it, so the game's own walls and rules still hold.
  The best choice where the game has such a place.
- `x SITE (ADDR) LO..HI`: the position is the byte at ADDR; the hook moves it and keeps it inside LO..HI. For `y`, larger = lower on the screen.
- `x SITE (ADDR) LO..HI-(ADDR2)`: the last place is HI less the byte at ADDR2, for a bat whose width changes: HI is where its right edge stops. Batty.
- `by 2`, `by 4`, `by 8`, in the place of the scale: whole steps of that size only, for a figure the game shows only there; the rest waits for the next pass. Batty.
- `limit N`: the most added in a pass (default 18); the rest waits for the next pass. Of a move of
  64 or more in one pass the rest is dropped: kept, it would pass 127 in the end and read as a move back. Keep the game's largest own
  step plus the limit under what its wall test can take.
- `/2`, `/4`, `*2`: the scale. `flip`: the other way round.
- `left SITE (ADDR)|MASK` or `(ADDR)&MASK`: while the button is held, the bits are set (or cleared) after the code at SITE ran. SITE is
  where the game stores its input byte.
- `right ...`, `middle ...`: the same for the other two buttons. The Next gives three buttons and a wheel, no fourth or fifth.
- `left SITE (ADDR)=HELD/UP`: for a game that keeps no input byte. Each pass the byte at ADDR becomes HELD while the button is held and UP if not; UP is what
  the game has there. Good for the jump behind the game's key test. One part a byte; not for the wheel.
- `wheel up SITE (ADDR)|MASK hold N`, `wheel down ...`: one notch is one press: the bits are set for N passes (2 without `hold`), then left alone for N, then
  the next notch. Good for "next weapon" and "previous". Up is away from you; read from the core's source, not tried with a real wheel.
- `wheel up SITE call ADDR`: the game's own routine at ADDR is called once for each notch ("next job"). AF, BC, DE and HL are kept round it; say in the
  evidence that it leaves IX, IY and the other register set alone and does not run through another SITE.
- `left+right+middle SITE ...`: any of the named buttons is the one key.
- `x SITE (ADDR) LO..HI move ADDR2`: the step that was made also goes to ADDR2, for a game that keeps its figure's movement in a byte of its own. Several `x`
  (or `y`) parts are fine when the game moves its figure in more than one place: Arkanoid's last round has a loop of its own.
- Buttons and wheel parts may name the same SITE: where a game stores one input byte, all of them go there.
- `org ADDR; ram ADDR`: free RAM for the hooks (60 to 120 bytes a part) and 6 bytes for their values, 3 more for each wheel part. Both must be zero in the build.
- `page NN`: `org` and `ram` lie at 2000-3FFF in the engine's own Next page NN (hex), for a game with no free RAM. Say in the evidence that the build keeps
  this page there whenever the game runs. The bytes must be zero. The option is then never on together with one that gives the plain conversion, which
  has no such page (NAME_outputs.json "excludes", docs/NXC_PATCHES.md). Not with `never pages`; `trial` cannot run it, so try it there with free RAM.
- `never pages`: a 128K game whose 7FFD never changes in play may have its sites and hooks at C000-FFFF too. Say in the evidence how you know.
  `trial` fails the option at the first OUT that pages another bank there; frames it does not run are not proven.
- `paged back`: the same for a 128K game whose interrupt or sound calls page another bank at C000 and put the snapshot's bank back before they return. The sites
  must lie outside those routines. `trial` looks at the bank at every read a hook makes. Revenge of Doh.

A game with a reader of its own can have the extra buttons as well: `- Mouse: switch ADDR:00>01; right SITE (ADDR)|MASK; org ADDR; ram ADDR: evidence`.

A SITE is whole instructions, 3 bytes or more, that move into the hook. None may jump, use the stack or read a port, and nothing may jump
into them past the first byte (read the code: the module cannot see that). Hooks keep every register, the flags and R.

A mouse moved while the game is not reading it (a "Round 1" card) is caught up when play starts again, up to 127 counts.

## Prove it

    python -m nexclash.mouse trial GAME.z80 games/SLUG.md --watch x=94B8,left=9595:10 --start "20-26:1" --split 1040

runs the game with and without the option to frame `--split` (it must be in play there), then moves a simulated mouse each way and holds each
button. A still mouse must leave the position as the original has it, frame by frame. Then drive the finished `_mouse_` build in an emulator with
a Next mouse (OverSpec: the `mouse` command; `dx`, `dy` are totals over `frames`, `dy` counts down the screen) and look at the picture.

Played in the emulator: Arkanoid (patch: bat and fire) and Lemmings (switch: the game's own reader). Lemmings showed that one flag can move the
pointer while the buttons wait for a second one: try every button, not only the pointer, before a switch is called done. Black Raven's reader
(switch 79B2:00>01) follows the mouse from its menu; play needs its second disc.

## On a real Next

    python tools/hwtests/build.py mousetest -o OUTDIR

`mousetest.nex` asks for one movement or button at a time and prints PASS, FAIL or SKIP, then shows a pointer to try. SPACE skips. Please send a
photograph of the last screen. "Most a frame" is the fastest move it saw: the number to choose a `limit` by.

## AMX programs

The AMX mouse is another machine: a Z80 PIO that interrupts the Spectrum at each step (IM 2, a vector for X and one for Y). The Next has none. Its
drivers all have the same shape, so one route serves them: each frame, a hook on the frame's own interrupt reads the Next's counters and
runs the program's own step routine once a count. Its speed setting, walls and menus work as they did.

    - Mouse: amx x AAC8 y AAD1 tick AAF0 buttons AAFC init AA79; set 87FF:00>04,87F9:00>01; org 3B10; ram 8705: evidence

- `x`, `y`: the step routines (`IN A,(1F)` and `IN A,(3F)` near their start). `tick`: what the vector at xxFF runs. `python -m nexclash.mouse look`
  finds the driver; read it with a disassembler.
- `buttons`: every `IN A,(DF)`, with commas. One left out reads some mouse port by chance, so it is refused.
- `init`: the routine that sets the PIO and IM 2, for a snapshot taken after the program's own start of it.
- `set`: the bytes that choose the AMX mouse and its speed. A speed of 0 can hang the program (it divides by it).
- `org` (about 150 bytes): best 3B10, unused bytes of the ROM copy that `build` puts in a 48K program; else free RAM. `ram` (4 bytes): free RAM.
  Zero bytes are not proof of free RAM: these programs build tape headers and print or cut pictures through 0x5B00-0x5BFF, which looks empty. `limit N`: the most steps a frame (default 40 hex); the rest of a faster move is dropped.
- Buttons: bit 7 is the main one, the Next's left (AMX Art asks for "EXEC" and waits for that bit alone). Which of bits 6 and 5 is middle or
  right is not proven (`BUTTON_AMX`); the programs below take any of them for the rest.

A program with no engine here is built from its snapshot, the mouse always on:

    python -m nexclash.mouse build PROGRAM.z80 OUT.nex "amx x ... ; org ... ; ram ..."

It keeps the machine's own ROMs, which these programs call, and is booted once as the Next's loader leaves memory: the loader writes over
0x5B00-0x5BFF, and a hook lost there is refused, not shipped. An emulator that loads the .nex itself does not show that fault.

| Program | Line (after `- Mouse: `) | Seen in an emulator with a Next mouse |
|---|---|---|
| OCP Art Studio (48K) | `amx x AAC8 y AAD1 tick AAF0 buttons AAFC init AA79; set 87FF:00>04,87F9:00>01; org 3B10; ram 8705` | menus, pen, drawing |
| Advanced Art Studio (128K) | `switch 87FF:02>05,87F9:00>01` (its own Kempston choice) | menus, pen, drawing |
| AMX Art (48K) | `amx x 82E7 y 8302 tick 8315 buttons 83BF,83CD,83DB; org 3B10; ram 6200` | menus, save and load a page |

These are for one snapshot of each; check the bytes of another (the module refuses what does not match).

`build` also puts their tape saves on the SD card, by name: docs/SDSAVE.md, "Art programs".
