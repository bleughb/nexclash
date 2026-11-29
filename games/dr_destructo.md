# The Island of Dr. Destructo (Bulldog, 1987)

## Next session

Stage 0, figure coverage open. Branch `add-dr-destructo`, based on `77983489`.
Use the original TOSEC TAP and `tape-entry.z80` for packaging. Replay
`destructo.rzx` with its embedded `rzx-start.z80`. All four files are in
`reference-local/dr_destructo/`. Start with the coverage evidence below.
Trace an actual game entry into $A7F8, or establish from control flow that the
original cannot invoke it. An isolated call with invented registers cannot
identify the figure or the caller. Release decisions are already settled.

## Inputs and packaging

| Input | MD5 | Relation to the recording |
| --- | --- | --- |
| Embedded Z80 | cc85f72fc3f09018ea2e2c1ccf66fd49 | SPIN 0.5, 128K, PC $A014, SP $966D, 7FFD $10, interrupts disabled |
| Archive RZX | 8d98b93b9e141ea46be4b10a888d8c34 | One snapshot and 128,288 input frames |
| TOSEC main TAP | 1ae5e44bed5978003a3ce0b0b27a70f2 | Selected player file, 48,027 bytes |
| TOSEC main TZX | 9b5cb20d0646aa52879bfebd94b96924 | All eight tape blocks match the TAP |
| TOSEC main Z80 | 7e84bc9e7c774efd8eaa4173489963ee | 48K. 258 differences across the tape load range |
| destructo-supercollection.z80 | 72c88c89e2bf0598cbbd2226070dd89e | 48K. 322 differences over that range |
| dr-destructo-supercollection.z80 | 6f5a530844ffcf6e07f754034c79bd69 | 48K. 321 differences over that range |

The embedded state runs the original tape program. Of 40,510 bytes loaded at
$61C2, 39,729 match the tape. The 781 differences are 768 bytes in the
attribute workspace ($8E03..$9102) and 13 stack bytes ($966E..$967C).
All 5,516 distinct bytes covered by executed instructions match the tape at
intake. The three standalone snapshots differ at 18, 17 and 17 such bytes
respectively, including operands the game rewrites. The file from which SPIN's
operator originally loaded the game is unknown.

The first plain NEX used the embedded 128K state. Its tape rebuild was exact
(MD5 45019f3449b586eb0749141005f549e7), but the first island stayed still in
OverSpec. Frames 1,451, 1,951 and 2,451 had identical pictures. The two classic
snapshot controls each gave three distinct pictures. Disabling DivMMC automap
and converting the same visible RAM and registers to a 48K start gave the
same still picture. The 79-byte startup routine overwrote $960E..$965C.
The recording executed 34 instruction addresses in that range 2,361,445 times.
In a live OverSpec state, 27 of the first 30 bytes still matched the startup
routine. Two were rewritten by the game at $A37D and the stub supplies the
NextReg $08 operand. Moving the startup routine to $6000 gave three different
play pictures with the same inputs. This was a diagnostic relocation.
The tape-entry route below avoids that overwrite.

Load the original TAP to its first game instruction with
`tap2sna.py --start 34147 GAME.tap tape-entry.z80`. The four data blocks loaded
at $5CCB (BASIC), $4000, $61C2 and $4000 respectively. This 48K start (MD5
e8e048e5772b813b37c903537bae5098) has all 40,510 payload bytes exactly as
on the tape. Its first instruction at $8563 is DI.

The automap-off plain NEX from this start is 66,048 bytes, MD5
882d7f452f005bb8a324896f5f727348. The toolkit sourced 47,873 bytes in
11 tape copies. The 182 residual bytes in eight spans all lie below the game
payload. The 6,912-byte loading picture starts at tape file offset 392
(MD5 e8ece4c0e0ae88805bc83447cce8fc6e). OverSpec loaded the trainer probe
through its menu, showed the tape picture, and showed aircraft in three
different play captures at 32.0, 37.2 and 42.5 seconds. This establishes the
packaging route. The probe contains the original rendering.

## Figure coverage

The archive replay finished in sync. It contains 128,287 nonempty frames and
one trailing zero-fetch frame. Projecting its visible RAM and registers to 48K
and reusing the recorded input gave the same CPU registers, 49,152 RAM bytes
and border at every nonempty frame. This is a SkoolKit comparison. A second, instruction-level pass counted
1,114,391,116 instructions at 2,912 distinct addresses. No EI executed.
The menu clear at $8574, absent from the free run, did execute.

| Original entry | Role in play | Archive entries | Unreached route |
| --- | --- | ---: | --- |
| $915F | Prepare and clip a figure | 1,511,963 | CALL $A7FA |
| $9237 | XOR clipped figure rows into bitmap | 729,423 | JP $A801 |
| $9280 | Restore attributes from the scenery table | 363,810 | CALL $A7FE |
| $92B1 | Paint figure-cell ink | 365,613 | All 3 direct CALL sites executed |
| $9484 | XOR a two-row mark, including shots and stars | 182,085 | All 3 direct CALL sites executed |

The first three missing instructions belong to one helper starting at $A7F8.
The preceding routine returns at $A7F7. The game payload has no literal
little-endian reference to the helper entry and no relative branch into it.
That suggests unused code. The recording alone cannot establish it. The
two-player route from the main 48K Z80 (5,000 frames) and team play from the
paired tape start (95,000 frames) also missed the helper. Both reached the
player-two initialization at $8814 which the archive never visited. A third
input (1,099 frames) selected team play from the tape entry, paused with H and
quit with Q. It reached the game-over message at $A3A9 and missed $A7F8.

An initial-byte control-flow walk from the tape entry and the entire archive
PC map visited 3,109 addresses without finding an incoming edge. The only
indirect jumps it found were the beeper's two JP (IY) instructions. The
program also writes instructions and uses the stack as workspace. This walk
does not prove all possible runtime targets.

The play loop walks 16 old/new figure records at $A037. Two XOR store instructions executed
15,832,444 and 17,841,503 times at $925E and $9277. The separate mark routine
executed 162,501 stores at each of $94B8 and $94BE. The sun/moon draw, end-of-island
figures and twinkling stars also ran. The title's $AC1D hotspot alone would
have missed the main play renderer.

## Trainer checks on the original

The two POK files contain ten entries at five distinct addresses. Three patch
a DEC A ($3D), two change the value 7 in a starting-lives instruction.
The archive's 256 is a prompt for a value. For a toggle, use the other file's
fixed 255. The HUD prints one glyph per player at $A967.

| Candidate | Original-game observation | Disposition |
| --- | --- | --- |
| P1/P2 start with 255 lives, $A323 / $8815 | In team play either or both counters started at 255. In solo play the P2 option leaves the second pilot out. | Retain the two fixed options for a future build. Omit duplicate prompts. |
| Immunity, $98CF to 0 | At archive frame 1,518 the spawn protection timer stayed at 80 instead of dropping to 79. The routine uses IX for the current pilot. | Retain as spawn immunity. |
| Infinite days, $A615 to 0 | At frame 22,059 the days counter stayed at 7 instead of dropping to 6. The archive executed the decrement six times. | Retain. |
| Infinite lives, $98E0 to 0 | At solo startup the pilots had 8 and 1 lives instead of 7 and 0. With P1 set to 255, they had 0 and 1. In team play with both set to 255, both were eliminated. | Drop this byte change. It also alters the inactive pilot and the startup bookkeeping. |
| Hold fire to repeat, $9847..$9848 from 20 4A to 00 00 | At frame 1,543, holding fire normally skipped allocation. With the change, the same input wrote seven bytes in a free bullet record. The shot pool check still runs. | New candidate, absent from both supplied POK files. A publication search found no matching Spectrum POKE. Worldwide novelty is unproven. |

All 64 subsets of the six candidates were started in both one-player and team
modes on the TOSEC Z80 (128 runs). All 64 starts with the raw infinite-lives
option disabled gave the expected lives and participation. All 64 with it
enabled differed. A separate 1,138-byte tape-entry NXC containing the remaining five options
rebuilt all 32 selections exactly, each with a different MD5. Replaying three
actual shot, immunity and day-counter events for each selection passed 96/96
checks. These are
original-game and packaging checks. Trainer-on release play remains open.

## Design decisions and hardware checklist

Use every moving figure, effect and pickup the game draws, in its original
colours, with opaque black detail and no white rim. Start with the 128-sprite
setup and DivMMC automap off. Leave trainers off by default. Enhanced colours
are deferred. The selected build inputs are the TOSEC main TAP plus its 48K
tape-entry snapshot. Keep the archive replay paired with its own 128K start.

Preserve the XOR bitmap and distinguish the game's scenery attribute workspace
from its live figure paint. Measure destructive overlaps before choosing where
to use pixel ownership. The paired source has no frame interrupt for a present.
Any hook must restore caller speed and fit the original contended time. Check
per-sprite publication outside scanned rows, including the sun/moon transition
and shots against ships. A hardware checklist begins with boot, colours,
clipping and game-over transitions in both modes. Pace, soak, flicker and
physical Next checks require a sprite build.

## Lessons

- [local: tape provenance] The tape carries the same program as the 128K recording. The renderer and its operands are already unpacked at the recorded start.
- [local: shared pilot state] Removing the shared lives decrement makes the inactive second pilot live. Testing the decrement in isolation misses the new-game failure.
- [local: unused helper under investigation] A single helper feeds figure setup, attribute restore and bitmap XOR. Count its jumps as well as its calls.

## Technique use

- detect.pacing-structure: helped identify the interrupt-free path before budgeting hooks.
- patch.xor-overlay-keep-ula: helped distinguish the bitmap the game reads from the ink painted into whole attribute cells.

## Friction

- reuse: [local: Bulldog tape layout] The original tape's SCREEN$ block can be used directly at offset 392.
- retries: [none: both supplied starts and a separate team-play input were checked]
- environment: [none: local inputs and pinned Python available]
- hand-rolled: [local: pilot startup] A full instruction count and a captured-state trainer check isolated the solo startup conflict.
- scratch: [local: intake evidence] The counters, input comparisons, diagnostic package and pictures are kept in the intake work folder.

## Stage log

2026-11-28, stage 0. Archive and two-player investigations, original-game trainer matrix and plain packaging probe. No release stamp.
