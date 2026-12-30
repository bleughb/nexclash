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
| reads an AMX mouse | `- Mouse: none: AMX` | none, see below |

## The patch

    - Mouse: patch x 8E2D a limit 14; left 848A (9595)|10; org EC00; ram EF00: evidence

All numbers are hex. The parts, `;` between them:

- `x SITE a`: at SITE, register A holds this pass's signed step. The mouse's step is added to it, so the game's own walls and rules still hold.
  The best choice where the game has such a place.
- `x SITE (ADDR) LO..HI`: the position is the byte at ADDR; the hook moves it and keeps it inside LO..HI. For `y`, larger = lower on the screen.
- `limit N`: the most added in a pass (default 18); the rest waits for the next pass, so a fast move is not lost. Keep the game's largest own
  step plus the limit under what its wall test can take.
- `/2`, `/4`, `*2`: the scale. `flip`: the other way round.
- `left SITE (ADDR)|MASK` or `(ADDR)&MASK`: while the button is held, the bits are set (or cleared) after the code at SITE ran. SITE is
  where the game stores its input byte.
- `org ADDR; ram ADDR`: free RAM for the hooks (60 to 120 bytes a part) and 6 bytes for their values. Both must be zero in the build.

A SITE is whole instructions, 3 bytes or more, that move into the hook. None may jump, use the stack or read a port, and nothing may jump
into them past the first byte (read the code: the module cannot see that). Hooks keep every register, the flags and R.

A mouse moved while the game is not reading it (a "Round 1" card) is caught up when play starts again, up to 127 counts.

## Prove it

    python -m nexclash.mouse trial GAME.z80 games/SLUG.md --watch x=94B8,left=9595:10 --start "20-26:1" --split 1040

runs the game with and without the option to frame `--split` (it must be in play there), then moves a simulated mouse each way and holds each
button. A still mouse must leave the position as the original has it, frame by frame. Then drive the finished `_mouse_` build in an emulator with
a Next mouse (OverSpec: the `mouse` command; `dx`, `dy` are totals over `frames`, `dy` counts down the screen) and look at the picture.

Tried in full, as trials that no release has: Arkanoid (patch: bat and fire) and Lemmings (switch: the game's own reader). Black Raven's reader
(switch 79B2:00>01) follows the mouse from its menu; play needs its second disc.

## On a real Next

    python tools/hwtests/build.py mousetest -o OUTDIR

`mousetest.nex` asks for one movement or button at a time and prints PASS, FAIL or SKIP, then shows a pointer to try. SPACE skips. Please send a
photograph of the last screen. "Most a frame" is the fastest move it saw: the number to choose a `limit` by.

## AMX and other mice

The AMX mouse is another machine: a Z80 PIO at ports 1F, 3F, 5F and 7F that interrupts the Spectrum at each step. The Next has none, and 1F is its
joystick. A program that knows only this mouse needs its mouse code replaced by hand; nearly all are art programs, and some of those offer
Kempston too. `look` names the candidates; nothing is built for them.
