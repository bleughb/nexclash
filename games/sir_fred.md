# Sir Fred (48K, platform adventure, knight in a castle)

## Next session
Stage: B1 (build) done in bulk mode (engine sir_fred, quick window 2000 frames verified), B2 (whole recording, pace, look) next. Inputs: sir_fred.z80 (md5 91ae51b6), sir_fred.rzx (md5 09bb6d25, 21576 frames, first 15000 surveyed), TZX 53a61596. Start with: A1 design page.

## Snapshot and start (0b)
48K, PC 0x003A (ROM IM 1 handler), IM 1, DI, SP 0xFFE9, border 0. The snapshot alone gives no start-up tail place (SP in the paged top 16K; the printer buffer 0x5B00 is read before written). `nexclash.py convert GAME.z80 --rzx RECORDING` finds one from the recording's access scan: tail at 0x6147 (128 bytes no instruction read or wrote over the 21576 frames), 0x5B00-0x5BFF kept (116 bytes the game reads there, first 0x5B0C); the plain .nex builds (A1, 2026-12-21). Risk: code the recording never ran could still touch 0x6147-0x61C6.

## Suitability and coverage (stage 0)
Moving figures likely (pixel memory redrawn through 97% of 300 s); GATE: CHECK (2 CALL sites not reached).
- Open call 29716 -> 27786: none. attribute-only: draws no pixels. Disposition: fallback: the call writes colour cells only (0x6C8A has no pixel store); the hooks leave it running as the original, and the sprites take their colour from the cells it writes when a figure appears
- Open call 47287 -> 27786: none. attribute-only: draws no pixels. Disposition: fallback: the same attribute-only writer (no pixel store), left running as the original
- Machine-played calls: 0 (a person's recording sir_fred.rzx; machine search of 765564 frames reached none of the 2)
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: figure plotters 0x80C7 (398k pixel bytes, 142k calls) and 0x8083 (245k bytes), both xor; 0x6CF0 draws 78k bytes; 0x893E 39k bytes; 0x6C8A is an attribute-only writer (24k attr bytes, 6 of 9 call sites reached); ROM 0x0B24 prints text. Clash CLEAR (7.4% of frames). Known code resembles lunar_jetman plotter (0.58).
- inferred: unknown engine, stage 1 (a new engine); several routines draw directly, no back buffer seen.
- unknown: whether the game reads figure cells back as a map; the two unreached attribute calls; frames 15000-21576 of the recording.

## Patch plan (STANDARD 4-5)
- Routine 0x80C7: figure plotter. Evidence: 0x80E2 LD (HL),A
- Routine 0x8083: figure plotter. Evidence: 0x809E LD (HL),A
- Routine 0x8172: back buffer writer. Evidence: 0x8176 LD (HL),A
- Routine 0x84AA: back buffer writer. Evidence: 0x84B3 LDIR
- Routine 0x6CF0: character printer. Evidence: 0x6D05 LD (HL),A
- Routine 0x893E: pixel plotter. Evidence: 0x896A LD (HL),A
- Roles: 0x7FFF draws the hero (Sir Fred) and is called from 36 places (0x5BE8 ... 0xF110, one JP at 0x8E8D): 0x84AA moves the last frame's 16x24 graphic buffer 0x8436 to 0x8466 (0x84B3 LDIR, 48 bytes) and clears 0x8436, 0x80F7 composes the new frame into 0x8436 from part tables 0xABE0 (index 0x849D) and 0xA7F8 (index 0x84A0) by XOR (0x8172: 0x8175 XOR (HL) / 0x8176 LD (HL),A), then 0x8005-0x8055 walks both frames row by row: the new graphic at (0x8496) through 0x8083 (one row, 2 bytes shifted into 3 by self-modified ADD HL,HL count at 0x808C; 0x809D XOR (HL) / 0x809E LD (HL),A) and the old one at (0x8498) through 0x80C7 (shift at 0x80D0; 0x80E1 XOR (HL) / 0x80E2 LD (HL),A): the new frame is XORed on and the old one XORed off, interleaved, 24 rows each (C = 24). No mask: the hero's empty pixels show the screen behind. A probe over the whole recording (a hero XOR layer kept from these six stores) finds the hero over set scenery pixels in 3878 of 21576 frames (91432 pixels inverted by the XOR). 0x6CF0 prints 8x8 tiles by overwrite (0x6D05, optional mirror 0x6D11) from the room builder (0x6A42): 742 frames of the recording, 100-180 bytes a frame (room drawing); scenery. 0x893E XORs two single pixels per point (0x8967 SET n,A self-modified, 0x8969 XOR (HL)) along a list from the record at IX (0x8747, 0x88F5; callers 0x8712, 0x8900, 0x8912): a line of points, 2653 frames, at most 48 bytes a frame: the rope/line effect, stays as the original. 0x6C8A writes attributes only. Other users of the screen address routine 0x8056 the recording never ran as screen writers (0x65DE, 0x664A, 0x66A3, 0x66DF, 0x6789, 0x6A61, 0x6C97, 0x762C, 0x9B82, 0x9B9B, 0x9C3F, 0xA04F, 0xE653, 0xE7BF, 0xE7FF): B1 reads each (lesson.screen-writers-beyond-the-recording).
- Chosen: patch.xor-overlay-keep-ula (render.composition.xor true: 0x809D XOR (HL), 0x80E1 XOR (HL); design.figures_in_front true: standing answers item b, figures solid and in front). The game's own XOR stores stay, so the ULA screen stays byte for byte the original's (any screen read by the game is unchanged); the hero sprite is solid over every pixel the XOR touched, so the XOR image is never seen. Rejected: patch.xor-shadow (mem.hook_page_slot_free false), patch.attribute-shadow (mem.hook_page_slot_free false), patch.scratch-redirect (no back buffer to redirect: the plotters write the screen), patch.pixel-ownership (deferred: other writers over the hero's bytes, 13331 non-figure stores into hero bytes in the probe, are B1's to classify).
- Blitter evaluation: not used because one 16x24 hero (3 sprites of 16x16 stacked, or 2 with a 16x8) needs no copy; the room build (0x6CF0, 8x8 overwrites) stays the game's own. plain zxnDMA/DDMA review is open for B1 with the no-blitter path as the default build (docs/DDMA.md).
- Defaults for this game: 1 every figure a sprite: the hero, every frame 0x7FFF draws (all 36 callers), one sprite set at (0x8496) from the 0x8436 graphic, hidden when 0x7FFF XORs it off without a new frame; B1 checks whether 0x7FFF ever draws another figure from the same record; 2 scenery (0x6CF0 room tiles), the 0x893E point line, the HUD, text (ROM 0x0B24) and attributes (0x6C8A) stay on the ULA; 3 depth: one figure, over all scenery (the original draws him last over the room: XOR on top); 4 colour: the hero writes no attributes, so the standing answer for no colour applies: the ink the original shows in the hero's cells, its most common colour when he crosses cells; 5 sprites off in menus, pause and message windows: the sprite exists only while the game's XOR hero is on the screen, and a room or screen clear hides it.
- Design asks: effects, see-through, outlines, colour none, unconvertible
- Effects in this game: the 0x893E point line (rope) and any flash stay as the original (standing answer item a).
- Figure outline: shape: the hero has no mask (0x809D and 0x80E1 XOR the graphic only), so the paper-colour surround is the 1-pixel outline from the shape (nexclash/figoutline.outline), in the paper of the cell behind; on by default with the shared `No figure outlines` NXC option (figoutline.toggle, main since #670) giving the build without it.
- See-through: no: the XOR shows scenery inside the hero's shape and inverts it (3878 frames), the XOR-broken look; the owner's recorded words on the XOR figures of B.C. Bill (2026-12-21, "default shouldnt be see through") and standing answer item b make the hero solid inside his shape, front hides back.
- Unconvertible: anything the hooks cannot convert stays as the original and is listed (standing answer item d).
- Risk (A1; B1 replaced the tail: see B1 findings): the start-up tail at 0x6147 is proven only by the recording; the hero's XOR stays on the ULA, so a sprite that is one frame late shows the XOR image for that frame (the verify compares the sprite position with the 0x8496 record at each 0x7FFF call).
- Approved by standing answers of 2026-12-19 (sha256 6cb60d1f120d39a4447a7dce443717e7a2e47d1f3ce8943ba5551c6fb0b8695c): 2026-12-19, "your list is good"

## B1 findings (build, 2026-12-21)
- The hero is not the only moving figure. The rows 0x8083/0x80C7 belong to a shared XOR mover at 0x8017 (local.mover.entry): 22 CALL sites (0x6287 ... 0xEDC0) and 0x7FFF falling into it. Over the whole recording it runs 12467 times, at most 5 times a frame, with about 20 graphics (0x8436 the hero 3913 calls; enemies and objects at 0xB9B2, 0xF13B, 0xADC0, 0x9900 and others). Main set: graphic DE at HL (L = x pixel, H = y line), C rows of 2 bytes; alternate set: DE', HL', C'. Either side may have 0 rows. With C' = 0 the same image drawn again erases it (callers 0x70DD, 0x7138).
- Toggle model (lesson.xor-overlay-needs-no-state): each side is keyed by (place, rows, image bytes). A side whose key is shown takes that figure out; any other side puts one in. Whole recording: 5873 erases of a shown key, 3258 redraws that cancel, 232 same image at the same place (no change), 9 erases of a key not shown (caller 0x9DA6: the XOR makes them appear).
- Room clear: 0x73F7 (LD HL,attributes, clears the play-area colours; called from the room setup 0x7236 and from 0x6603) comes before every room draw, and the room draw overwrites figures without the mover. Without a reset there, up to 46 shown keys built up; with the reset the most shown at once is 5. B1 hooks it (local.room.clear): every sprite hidden and the list emptied.
- The 13,331 non-figure stores on the hero's bytes found in A1: the mover's 2-byte path (0x8075/0x80B9 for shift 14, stores 0x8079/0x807D and 0x80BD/0x80C1), which the A1 probe missed; the room tiles 0x6CF0 (overwrite, after the clear); and the XOR writers 0x65E9 (8x8, 5532 stores), the rope 0x896A/0x8972 (5450) and 0x9C52/0x9C57 (16x8, 60). XOR keeps each figure's layer exact. Not XOR: 0x6759 (AND mask, 8x8 at 0x6757, 102 stores at frame 10570), the ROM PLOT/DRAW 0x2303 (365 stores from frame 21137) and ROM print 0x0BBC (16 stores at frame 21422, the end sequence). Where these overlap a shown figure, the sprite stays the figure's last image (listed for B2's whole run).
- The 15 users of 0x8056 the recording never ran as screen writers, read: 0x65DE and 0xE7BF (8x8 XOR through 0x65E5), 0xA04F (8x8 XOR), 0x9C3F (16x8 XOR 0x9C4E); 0x664A, 0x66A3, 0x66DF, 0x6789, 0x6C97, 0x9B82, 0xE653, 0xE7FF go on to 0x9ACB (colour cells; 0xE653 and 0xE7FF store colours); 0x762C is a JP to 0x8056 (the address only); 0x6A61, 0x9B9B and the routines 0x66F6/0x6736 were not followed further (B2: watch for a figure-sized store).
- Colour: ink of the colour cell under the figure's middle (x + 8, y + rows / 2) when it appears, BRIGHT kept; outline in that cell's paper (agent choice, provisional).
- Start-up tail: the build uses the alt ROM tail restore (card patch.tail-restore, 53 bytes at 0x5B00 put back before the game starts), so the 0x6147 risk is gone; no game RAM holds hook code or state (alt ROM image 1 and Next page 25).
- Speed revisit: quick window 2000 frames: mean pace 0.980 (about 1456 T at 3.5 MHz a frame); worst frame 0.834 (frame 1582, three calls that build new patterns, about 13911 T). The hooks run at 28 MHz; B2 measures the pace per game pass.

## Lessons
- [none: nothing failed at A0, survey and machine search ran once] failed: none
- [none: nothing new beyond the survey's shared lessons] worked: none
- [kb lesson.every-path-to-the-plotter] failed (A1): one figure assumed from one record: the plotter rows are a shared mover with 22 callers; census the callers and graphics before naming the figures
- [kb lesson.xor-toggle-reset-at-room-clear] worked (B1): a content-keyed toggle list (place, rows, image) follows every XOR draw, erase and cancel of a shared mover exactly, with a reset at the room clear

## Friction
- reuse: [none: only the alt-ROM stateless layout of an earlier XOR engine, no addresses or logic]
- retries: [none: no attempt lost]
- environment: [none: no workaround]
- hand-rolled: [none: a throwaway recording probe listed the mover's callers, sides and graphics; not kept]
- scratch: [none: probe scripts kept in the run folder, not in the repo]

## Technique use
- patch.xor-overlay-keep-ula: used (B1): the game's XOR stays on the ULA, solid sprites cover it
- patch.tail-restore: used (B1): the start-up tail at 0x5B00 put back from the alt ROM

## Lesson use
- lesson.xor-overlay-needs-no-state: helped: the toggle model keyed by content
- lesson.screen-writers-beyond-the-recording: used: the 15 unrun users of 0x8056 read

## Stage log
- 2026-12-19 stage 0 (intake: survey, gate, notes).
- 2026-12-21 A1 (bulk, standing answers): checkout moved to current main, design rewritten to the solid-figure defaults, plain .nex built with the recording's tail place.
- 2026-12-21 B1 (bulk): engine sir_fred: mover hook 0x8017 (every XOR figure a sprite) and room-clear hook 0x73F7; outline option; quick window verified, 7 of 7 negative controls caught.
