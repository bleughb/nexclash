# Joystick to keys: an NXC option (`nexclash/joystick.py`)

A game with fixed keys and no Kempston read ignores a joystick in the Next's default Kempston mode. The option makes
joystick 1 press the game's keys. It is off by default: the default build is unchanged, and the build with the option
is an NXC toggle (same length and layout; only the stub's bank differs).

## A new game gets it by itself (`nexclash/joyauto.py`)

- The survey writes `## Joystick` into survey.md: does the game read port 0x1F (also behind a menu choice), which menu
  words it has (Sinclair, Cursor, define keys), and the route. `python -m nexclash.joyauto look SNAPSHOT --notes FILE`.
- At packaging, a game not in `docs/joystick_before.json` (released games) gets the option, off by default, when its
  fixed keys are known by words (`- Controls: KEY function, ...`, or a controls record made from such a line) and it
  has no Kempston. No engine line. The NXC text tells it as a new feature. Keys the machine player only measured are
  not taken (a scrolling game reads reversed). A released game asks with `- Joystick build: shared`.
- Route: a fixed mode when the keys are its layout, else `keys:`, which waits for a test on a real Next (`KEYS_PROVEN`): until
  then only a game with its own `- Joystick: keys:...` line gets it. The build differs only in the start-up stub.
- `- Joystick: none: why` stops it; any `- Joystick:` route line decides it. The patch route needs one more line:
  `- Joystick sites: [bankN:]ADDR[:fire|all],...; org ADDR; ram ADDR` (no engine change; prove it with `trial`).
- `runner.py precheck` warns when a new game with fixed keys has no option and no reason. Never a failure.
- Detection is a lead: compressed text hides a menu's words, and a read through `IN r,(C)` with C set elsewhere is
  seen only by the port log. No emulator here shows the `keys:` mode (OverSpec 1F port and the fixed modes only).

## NXC options a build can offer

| Option | Module | Menu line | Default |
|---|---|---|---|
| Figure outline | `nexclash/figoutline.py` | `No figure outlines` / `Figure outlines` | on for single-colour sprites |
| Manual-check skip | `nexclash/manualskip.py` | `Skip manual check` (a logic toggle) | off |
| Joystick to keys | `nexclash/joystick.py` | `Joystick: Sinclair 1` / `Sinclair 2` / `Cursor` / `keys` / `Kempston` | off |
| Mouse | `nexclash/mouse.py` (docs/MOUSE.md) | `Mouse` | off |
| Light gun or pen | `nexclash/lightgun.py` (docs/LIGHTGUN.md) | `Aim with mouse`, `Faster mouse`, `Aim with joystick`, `Faster joystick` | off |

## Routes (in order of preference)

1. **Mode, no patching.** NR 0x05 sets joystick 1's mode. With the option on, the stub sets the mode the game's keys
   match and keeps joystick 2 and the scandoubler as the user had them. It also clears the 50 Hz bit in the same write:
   `joystick.stub_code`, read by `z80tonex.build_stub` through `z80tonex.JOYSTICK`.
   - Option values: `sinclair1` (6 left, 7 right, 8 down, 9 up, 0 fire), `sinclair2` (1-5), `cursor` (5 left, 6 down,
     7 up, 8 right, 0 fire).
   - `keys:right=P,left=O,up=Q,down=A,fire=SPACE` is the user-defined key joystick (mode 111). It is written only on
     core 3.01.10+, checked through NR 0x01 and NR 0x0E. An older core reads mode 111 as I/O mode (no joystick at
     all), so older cores keep the user's mode.
2. **Patch**, for fixed keys that no mode matches: `patch:right=P,left=O,up=Q,down=A,fire=SPACE`.
   - `joystick.site_at` and `joystick.hook`: at each of the game's keyboard reads, the hook also reads port 0x1F. It
     then clears the mapped key bits (active low) for the half-rows the read selects.
   - The engine gives only a site list and the key map. Each hook needs 6 bytes of writable hook RAM, and its code may
     go in the alt ROM or the hook page.
   - Both read forms work: `IN A,(n)` (row in A) and `IN r,(C)` (row in B).
   - An "any key" read (all rows) merges every entry. Per site, `merge='fire'` merges only fire, and `merge='none'`
     lists the site but leaves it alone.
   - Kept exactly: R (set to the original's value at the return point), the flags (`IN A,(n)`: unchanged;
     `IN r,(C)`: S Z P F5 F3 from the merged value, H = N = 0, C kept), and every other register.
   - The merge has no branch on the joystick bits (rotate, CPL, AND per key; one row test per half-row), so a held
     direction costs no extra time and a run with the joystick matches a run with the key.
   - Costs: a few hundred T and 8 stack bytes for each read. An interrupt inside a hook loses its M1s from R (card
     patch.preserve-r). The hooks share their 6 bytes of RAM unless `ram` is given per site: a read made by the
     interrupt handler (the ROM's IM 1 scan included) needs RAM of its own, since a hook does not DI.
   - `joystick.apply_snap(snap, [(bank, site)], keymap, org, ram)` writes the hooks into a snapshot's banks (a
     convert() patch's `apply(snap)`). On 128K the hooks go at 0x4000-0xBFFF, paged at every site; hook RAM inside
     the hooks is refused.

## Finding the sites

- `python -m nexclash.joystick sites GAME.z80` lists the static candidates in every bank. These are `IN A,($FE)` and
  `IN r,(C)`, with the half-row when the instruction before names it, all-row reads, key-table reads, and any Kempston
  read.
- These are leads only. Confirm them with the port-read log (lesson read-the-inputs-from-the-code; `joystick.ReadLog`
  on a run).
- `joystick.missing_sites` fails a candidate or a logged read of a mapped half-row that no site covers.

## Trying a patch on the game's snapshot

`python -m nexclash.joystick trial SNAPSHOT NOTES.md --sites [bankN:]ADDR[:fire|all],... --org ADDR --ram ADDR`
(hex) runs `joystick.trial` in the shared machine. It takes `Pace start`, `Pace pass` and the `Joystick` line's key
map from the notes. The hooks add time, so it compares at the game's loop point (`Pace pass`), pass by pass:

- the patch holding the notes' key for a direction = the patch holding that Kempston direction, at every pass;
- each direction changes the game, where the original's key changes it in the window;
- the original ignores Kempston (a note when it does not: the game reads a joystick itself).

Original against patch with no input is a note only: a HALT that ends at another R moves a game that takes R as a
random number. An option that maps a direction to another key fails (the negative). A trial is uncounted.

## Using it in an engine

- Notes line: `- Joystick: sinclair1: <evidence>` (or `none: <why>`). `joystick.setting` reads it.
- Build the variant: `with joystick.building(opt): z80tonex.convert(...)`.
- Check the boot: `joystick.nex_check(nex, pc, opt)` must return no problems for both builds.
- Declare the toggle: `joystick.toggle(variant, opt)` in NAME_outputs.json "toggles" (`logic` false: the input
  routing changes, not the game).

## Facts and proof

`joystick.FACTS` lists each register fact with its source. Every NR 0x05 / 0x28 / 0x29 / 0x2B fact comes from
documentation (core nextreg.txt 3.01.05, the Next manual 3rd ed., the core changelog) and is **unproved on hardware**.
The same goes for the membrane row numbering of the key map, the Next's wiring of each layout, and NR 0x05 after a
reset. A .nex has no exit, so the user's mode is not restored. After a reset, NextZXOS sets NR 0x05 from its own
settings (unproved).

## Tests

`python -m nexclash.joyauto` covers the part above on made-up data.

`python -m nexclash.joystick` (in `selftest.py --tools-ci`) runs on made-up games only:

- The stub sets each mode, by core for `keys`, and keeps joystick 2, the scandoubler and 60 Hz where it should.
- A Sinclair-keys game sees joystick right only with the option on. A 48K build with the option is the default build
  apart from the stub's bank, and the default is unchanged.
- A QAOP patch is identical to the original with no joystick input or with keys held (registers, R, flags, results),
  and each direction reaches the game's key result.
- The trial on a looping made-up snapshot passes, and an option that sends up to another key fails it.
- Negatives that must fail: a mode in joystick 2's bits, a merge into the wrong bit, a missing site (static and from
  the log), R one off, a wrong key map in the trial, and 128K hooks at 0xC000.
