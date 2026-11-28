# Hysteria (Software Projects, 1987)

## Next session

Stage 1 feasibility, stopped at the owner's pixel-ownership gate on 2026-11-28. Branch `add-hysteria`, source `e759250f9b9c`. The standing design decisions cover all figures. No owner decision is pending.

Resume when the shared renderer can represent a foreground erasure followed by another actor and can sample the original screen during a masked effect. Start with update 2, then run the full foreground probe. Require zero wrongly visible figure bits, exact screen reads and correct late actors. The private evidence folder is `pilot/runs/hysteria/to-test`. It holds `foreground_probe.py`, `trainer_probe.py`, captures, the original survey and two plain diagnostic builds. The reference folder is `hysteria/` under `NEXCLASH_REFERENCE`.

## Target and startup

The player file is the original `Hysteria (1987)(Software Projects).z80`, MD5 `744a9304515fb959cc2cc2abdef7eb80`. OverSpec starts at CHOOSE and reaches play. PC $818C is the keyboard read in the title sound routine. The snapshot is 48K, IM 1, interrupts enabled, SP $FFCC. Its game routines are already resident.

The one RZX segment starts on a 128K machine, PC $FFFF, IM 2, interrupts disabled, SP $FFCC, 7FFD $10. The extracted start has MD5 `d498c9919a8350d1f47d7034c0b829fc`. Of the 49,152 visible RAM bytes, 45,644 match the original. Four ranges match in all three inputs (original TAP, Z80 and RZX): main loop $8EBF, 97/97 bytes, masked plotter $A0C5, 166/166, damage $AE28, 36/36, contact $95E9, 47/47. The recording exercises the original edition's game code in a different machine state. Use it for evidence and build from the original Z80. The full original snapshot and the extracted recording start are distinct inputs.

Plain builds use a tail at $8708. All 80 original-start bytes were written first by $A6C1 in a 700-frame keyed run that reached $8EBF. All 79 replay-start bytes were written first there in the first 900 recorded frames. The whole survey also marks $8708-$87FF write-first. Both diagnostics passed the boot comparison with NEXLOAD printer-buffer overwrite simulated and DivMMC automap off. The ordinary stub otherwise loses 255 original-start or 256 replay-start printer-buffer bytes. The diagnostic explicitly restores them. For the original these 256 bytes are a row-address table: byte i is (4*i AND $E0) for i below 192 and zero thereafter. An eventual release can generate it at boot. The original plain NEX already takes all 49,152 game-bank bytes unchanged from the player file. Its only extra bank is the toolkit stub in bank 10.

The original TAP's block 3 begins at file offset 171. The loader reads $1B04 bytes to $4000. The first 6,912 payload bytes at offset 174 are the CHOOSE screen. The next four bytes are outside screen RAM. The extracted `hysteria-loading.scr` has MD5 `4bb503bcb4a1c1f5ee5b2492524fd7e8`. Use this SCR with `build_screen=nex` for the snapshot target. Offset 174 is relative to the TAP.

## Feasibility

The RZX header has 18,952 input frames. The survey counts 18,953 calls to advance the frame, including the terminal call. All six top routines passed the survey's CALL-site check (3/3, 2/2, 3/3, 2/2, 5/5, 2/2). Two JP entries to the masked plotter were outside that CALL check. The trace reached the end without desync.

The ordinary plot loops at $A103 and $A13D write (screen AND mask) OR graphic. In each gameplay update, the calls at $8EDE and $8EE1 draw figures. The call at $8EE4 repaints the foreground from row data and draws another figure at $A3E6. We compared each changed figure bit immediately before and after the foreground paint, before that later figure. The negative control keeps those earlier bits visible.

| Whole-recording check | Result |
|---|---:|
| Completed foreground passes | 8,545 |
| Passes reversing at least one figure bit | 1,159 |
| Byte observations containing a reversal | 11,046 |
| Figure bit changes reversed by the foreground | 20,625 |
| Later actor byte writes changing the same 152-167 line band | 62,450 |

At update 2, the byte at $5078 (x 192-199, y 152) went from $39 to $FF during the actor pass, then back to $39. Four changed pixels would show through the ground if the sprite stayed in front. Clipping every figure in that band also removes pixels the later actor draws. The private `foreground.png` shows the original, the failed overlay and the differing pixels for update 4,037.

A second path at $A181 uses the existing destination, mask, art and a separate screen read at $A19F (and five matching sites). Across 169 calls, 6,776 of 16,224 destination writes included 11,914 set bits contributed only by the sampled screen. For example, at update 1,666 the sample at $40B2 changes the result at $49F0 from $5C to $7F. A sprite generated only from the art and mask loses those bits. The screen-to-screen scroll instructions at $A93B and $A995 also read attributes. Whether any gameplay decision reads a changed figure attribute requires a separate check.

The main loop calls $AA5A. It enables interrupts, clears bit 7 of R and waits for the ISR to set it. Sound loops also test this bit between writes to port $FE. The loop disables interrupts at $8EC2 during drawing. The full survey counted 10,363 accepted interrupts. In the first 1,800 recorded frames, all 639 complete updates accepted one interrupt each. Median update cost was 137,534 T. Entry to the next accepted interrupt was 8,858 / 26,538 / 60,248 T minimum / median / maximum. The pacing probe put 7.51% below 5 ms and 81.38% below 10 ms. Those intervals can include beeper work.

## Design and hardware checklist

Keep the original draw order, colours, black linework, screen reads and pace. The first release calls for hardware sprites for every moving figure, including pickups and effects, with the 128-sprite setup and DivMMC automap off. Both trainers default off. Enhanced colours are a later round.

The missing part is a per-pixel record of which figure remains visible across the foreground redraw, late actor and screen-sampled effect. Mirroring the band copies can reproduce their bytes but still needs that ownership information. IRQ pacing, screen-derived pixels and erasures must all survive conversion. DMA or core-gated DDMA could move completed patterns. Neither supplies the missing visibility mask. No transfer budget has been assigned.

After integration, check both emulator and board at the ground edge, during the screen-sampled effect, on pickups, on the HUD and through a stage change. Compare update rate, music and interrupt counts against the baseline. Check original black lines, dirty sprite slots, DivMMC boot, loading-screen display at ENTER and the four cheat selections. Packaging, patch-menu play, the full stamp and hardware remain pending.

## Cheats

The archive's only entry, Infinite Energy, writes 201 to 44588 ($AE2C), changing RET Z to RET. It returns before the code that depletes the energy display and tests it for exhaustion. Keep it. A separate candidate, Move after contact, writes 0 to 38412 ($960C), the immediate operand of LD A,3. It removes the three-update wait before directional input resumes after the traced contact. It leaves the damage code active. It was found in the original code. Publication priority is unknown.

At update 225 the contact routine sets ten pending damage ticks. Four branches ran the original game instructions from this contact to $8F17. The unmodified branch matched the recording on all 49,152 visible RAM bytes and all 26 compared register fields. Update 226's recorded movement check was then run in isolation with each resulting timer.

| Energy | Move after contact | Damage ticks left | Energy pixels cleared | Movement timer | Next movement check takes input |
|---|---|---:|---:|---:|---|
| Off | Off | 9 | 4 | 3 | No |
| On | Off | 10 | 0 | 3 | No |
| Off | On | 9 | 4 | 0 | Yes |
| On | On | 10 | 0 | 0 | Yes |

All four passed this hit. Whole-game trainer play and the loader's four combinations remain unverified. No archive entry was dropped. Omit the separately published 44527,201 alternative. It returns from $ADEF before both the damage path and the distinct branch at $AE09. [1994 cheat listing](https://zxpress.ru/en/books/chapter/2190)

## Lessons

- [local: Hysteria foreground order] The two calls to $A38A bracket different actor sets. The second hides earlier figure pixels and plots a later actor in the same band.
- [local: Hysteria effect at $A181] Sampling screen bits changes the effect even when its graphic and mask are held fixed.

## Technique use

- detect.pacing-structure: used the wait entry and beeper calls to measure the original pace.
- tools/probes/pacing_census.py: used with update $8EBF and limiter $AA5A for the first 1,800 frames.
- patch.xor-overlay-keep-ula: helped reject a fixed front overlay for masked actors with a later foreground.
- patch.attribute-shadow: helped distinguish the attribute scroll from evidence of a gameplay decision.

## Friction

- reuse: [local: Hysteria-specific draw phases] The foreground comparison uses the order of three calls in this loop.
- retries: [local: two recording states] The movement check happens in the next update. The comparison now checks the hit and the next input branch separately.
- environment: [none: the pinned tools and local inputs were available]
- hand-rolled: [local: Hysteria effect] Counted the contribution of its second screen source at the six stores.
- scratch: [local: Hysteria regression inputs] The private run keeps the phase comparison and trainer probe for the shared renderer. No shared probe was added.

## Stage log

2026-11-28. Stages 0 and 1. About 10 minutes, roughly 50 tool calls, zero design questions. Stage 2 is gated on the shared renderer.
