# Freddy Hardest (48K game in a 128K snapshot, side-view fighter in an alien base, figures composed in a back buffer)

Techniques: `detect.pacing-structure`, `patch.scratch-redirect`, `optimise.pattern-cache`, `patch.pace-limiter`, `patch.preserve-r`

## Next session
Stage: analysis only (gate re-proved on the whole recording, design proposed, sites table planned). Nothing built: no engine, no hooks, no record. Inputs: game.z80 sha256 266ab577746b, rec.rzx 7c500a954abe (59,163 frames, one recording, human). Start with: a builder re-proves every address here by bytes, then builds `patch.scratch-redirect` on the address helper 0xF677 (Design) and the commit at 0xF6DB; rename the planned sites table to .json when the engine is registered.
Findings not yet lessons: none; every one is in "## Open
- The start-up tail at 0x5B00-0x5BFF is proven untouched over the whole recording (256 bytes only: a builder checks the boot and hook code fits, else uses 0xAF81-0xB138).
- Exact T of 0xF562 per (width, rows, x&7, flip) is not modelled; only the measured spread (4,371 to 88,729 T).
- Colour per type is a proposal; the owner has not approved one.

## Lessons
- [kb lesson.sprite-vs-pattern-limit: here 379 raw, 345 mirror-canonical tiles over the whole recording] worked: capture the picture and mask streams at the post-clip point of the plotter (0xF5E2) in a C-simulator trace hook for all 50,496 plots, drop clipped variants, count distinct 16x16 tiles with and without mirrors, then run an LRU-128 replay for the upload rate (7,137 uploads in 15,396 updates, worst 14 in one update). A 5,001-frame view would have shown far fewer images because the late scenes (interlude, ship) bring their own.
- [kb lesson.figure-colour-cells-read-back-as-map: the attribute map is read here, but never a figure's own paint] worked: probe the four readers of the attribute buffer (0xCF4F, 0xCFC1, 0xD449, 0xD502) with the clean copy at 0x7200 and the rectangles painted by 0xF8A9 in the same update; 45 of 4,610 reads hit a painted cell and the compare outcome never changed. The reads are of scenery cells; the one figure painter (shots, 0xEEA4) is removable and a builder proves it by undoing its stores.
- [kb lesson.128k-snapshot-may-be-48k-game: a 128K snapshot (7FFD 0x10) that is a 48K game] worked: port census over the whole recording: 1,216,436 OUT, all to 0xFE, no 7FFD, no AY. But the game still fetches the 48K ROM 46.5 million times for the keyboard scan (0x028E-0x02B1), so the engine must keep the ROM paged; "48K game" does not mean "no ROM".
- [kb lesson.survey-frames-are-where-it-stopped: gate saw 5,001 of 59,163 frames] failed: the gate's short window (no frame sync, five callers, no interlude) missed the starfield interlude (dots on black), the end ship scene (caller 0xFCBD) and 11 of 16 CALL sites' later behaviour; the claimed free tail at 0x5B00 held up on the whole recording but only by this re-run. Warning sign: a gate line that lists "N callers reached" with fewer than the CALL sites a disassembly finds. Cost: a full re-run (about 45 minutes for the survey) and every table redone.
- [local: picture and mask stream polarity of this game's plotter, not shared] failed: the first tile counter treated mask 0xFF as "empty" and padded with 0xFF; the real mask bit 1 is the silhouette that is cleared, so padding and the empty test were wrong and early tile totals were inflated. Caught by rendering the images to a sheet and looking at them; render a sample of every size before counting.
- [local: this analysis's replay probe, not a shared recipe yet] worked: a SkoolKit C-simulator trace hook (one pass, hooks at the plotter, readers and commit) replays all 59,163 frames in about 100 to 140 seconds against about 9 minutes for one writers pass and 35 to 45 for the whole-recording run of the shared pipeline, so each new question about the whole recording cost about two minutes.
- [local: the sprite callers EC06 and EC53 are drawn between aliens and Freddy] process: depth is draw order, so a figure plotted between two sprite figures must be a sprite or it shows through; list callers in relative plot order before deciding which stay on the ULA, not only which move.
- [local: shared 0xF677 address helper shows the redirect point] process: 66,921 calls of one constant-length helper by plot, save and restore make it the single redirect point; look for the routine that turns (x,y) into a buffer address before looking at the plot loops.
- [local: 0xF677 is called by four routines, so it is not one redirect point] failed: the analysis named 0xF677 the single redirect point; the call list is F5E2, F63E (OR plotter), F88A and FCDA. The redirect that holds is the three bytes at the post-clip point 0xF5E2, which sees only plots; found by listing callers of the helper before designing on it.
- [local: plot cost and R are exact functions of (shifted, w, h)] worked: replaying 400 captured plot states from 0xF5E2 to the return gives T aligned = 571 + h*(202+122*w) and T shifted = 567 + h*(198+261*w) exactly, and R advance mod 128 fixed per (shifted, w, h); a pace window and a preserve-R need no per-image table.
- [local: play-area paper is always black here] worked: the attribute census shows paper 0 in every play-area cell, so a sprite silhouette can be an opaque black index; the silhouette needs two composer runs (zero and 0xFF scratch).
- [local: tile content is made at run time after flip, clip and shift] process: a static pair table cannot exist for this plotter; the pattern keys must be content hashes through the shared cache, which is a design change from the analysis (see Design changes).

- [card patch.scratch-redirect §Failure lookup] failed: redirecting the plotter to a scratch buffer after the post-clip point left A', B', H' different from the original (they carry data read from the scenery bytes), so a register compare at the hook site cannot pass. Run the original composition on the real buffer last instead.
- [local: free-memory scan done with the shared access tool, no card for it] worked: one access scan with --writers over the whole recording proved 7,477 bytes of the ROM page (0x22CB-0x3FFF) and six game spans (0x5B00-0x5BFF 256, 0xAF81-0xB138 440, 0x8CDC-0x8E39 350, 0xB9EF-0xBB06 280, 0xA412-0xA4B7 166, 0x9B6E-0x9C11 164 bytes) never read or written in 59,163 frames; ROM is read only below 0x22CB by 15 instructions.
- [local: shifted composer] failed: assuming the shifted composer is (b and mask) or picture; it is an XOR with the picture, so picture bits outside the mask toggle the background (7 of 37,640 bytes differ from the ink/silhouette model in 400 states).
- [card patch.scratch-redirect §Contract] worked: the hook saves every register (both sets, IX, IY), runs the composer twice on scratch images, restores them and runs the game's own path on the real buffer with a trampoline return; 2000 frames, 644 plots: no register (R included) and no memory difference outside the figure's own rectangle, which holds the buffer as before the plot. Applies when a plot's results depend on scenery bytes (patch.scratch-redirect failed bullet above).
- [card patch.preserve-r §Contract] worked: aligned dR = 64 + h*(20w+28), shifted dR = 68 + h*(42w+28) (mod 128), fitted on a 6 x 5 grid of widths and heights by re-running one captured state with F78C/F78D overwritten; the hook's entry 4 and exit 2 M1 constants were right first time.
- [tool tools/asm2profile.py] failed: (the sites table reaches sjasmplus as -D names, and sjasmplus replaces the front of a longer name) sites named local.caller.freddy and local.caller.freddy_pose2 gave 'Digit not in base: 0xCEA1_POSE2' because SITE_LOCAL_CALLER_FREDDY replaced the front of the longer name. Renamed the first to freddy_main. Warning sign: one site name being a prefix of another. Cost: one assemble.
- [local: shifted composer is not ink/silhouette] failed: the two-image model (ink = zero-background result, black = 0xFF-background clear bits) differs from the original in 12 of 513,856 pixels over 2000 frames, all in plots with x&7 = 2 or 4 (the XOR toggles of picture bits outside the mask, seen before in 400 states). Resolved in B2: see the next bullet.
- [card patch.scratch-redirect §Contract] worked: the shifted plot's toggle pixels (picture bit set where the mask is clear: A = 1 and B = 0 in the two scratch images) are exactly the pixels whose result is the complement of the scenery; the hook reads the real buffer byte at those bits only (rare path) and makes the pixel black where the scenery bit was set, ink where clear. 513,856 pixels in 2000 frames, 0 differ (12 before); cost +1.7% of the hook's T. No documented exception is needed.
- [card optimise.pattern-cache §Contract] worked: key first, build on a miss. The key is a 24-bit hash (16-bit cache key + one check byte per slot) of the 64 composed (ink, black) bytes of a tile; the 4-bit pattern is built and uploaded only for a new key. Hook T over the first 2000 frames: 180 M (build and hash every tile) to 117 M; hits cost about 13 thousand T at 28 MHz, a miss about 23 thousand more (build 17 thousand, upload of 256 bytes by the CPU). A 16-bit key alone gave about 7 expected false hits over the whole recording (64 slots compared per miss).
- [local: hook verified only through a stand-in, A and F loss unseen until B2] failed: the first B2 verify of the commit and hide hooks showed registers A and F wrong in both: the exit `ld a,123 / call hlib_r_set` lost AF, and B1 had never run these hooks in its verify (a stand-in reset the list). Fixed with push af / pop af around the call. Warning sign: a hook whose verify event is a stand-in. Cost: one verify run.
- [tool nexclash/freddy_hardest.py] failed: scripted edits of a CRLF source with LF search strings failed silently (the replace found nothing) and the layout constants stayed on the old addresses: the verify then read an empty list (tiles 0). The module now reads the page layout from the asm's EQU lines, so the two cannot differ.
- [local: assembler shift precedence, seen in the listing] failed: `SCRB >> 8 - SCRA >> 8` in the assembler parses as a shift by a difference (sjasmplus follows C precedence); parenthesise every shift in an expression. Found by reading the listing before the first run, no cost.
- [local: game composer wraps rows at a 256-byte page, found only past frame 5000] failed: a 20000-frame verify showed 247 pixels differing at four plots (x&7 = 0, widths 2 and 4). The original plot's row advance does not carry into the high byte there: rows that cross a 256-byte boundary of the back buffer land 8 rows higher, above the figure's own rectangle (the buffer then holds a one-frame glitch above the figure that the copier shows on the ULA, identical in the patched build because the original path runs on the real buffer). The scratch image keeps no such phase, so the tile shows the rectangle only. Named exception in the verify (counted, not a failure): `plots wrapped at a 256-byte page`; found by tracing the original's writes with the PC of each. A 24-bit hash change made on the way (xor to xor-rotate-add) was not the cause.

## Design changes
- cause: wrong-hook-site: the shared helper 0xF677 has four callers; the hook goes at 0xF5E2 (post-clip) and non-sprite callers (0xE22C, 0xE3F1) take the original path.
- cause: design-change: tiles are built after flip and shift, so keys are content hashes (hlib_pc_upload) and not build-time rows. Built in B1 (2026-12-14); in B2 the hash is over the composed rows and the key is 24 bits (a check byte per slot), the tile is built only on a miss.
- cause: design-change: the hook page layout moved in B2 (state at 0x3000, scratch images at 0x3400 and 0x3A00 with the second at +0x600, 64 list entries) to leave 0x22D0-0x2FFF for code: pace limiter, hide and shot-paint hooks.
- cause: design-change: the hide site is the room-entry screen clear (0xD3A3) only: the menu screens in the recording (frames 56117 and 57417) start with the same clear, and the ending text follows a commit with an empty list.

## Friction
- reuse: [none: the shared probes for tile counts, readers and cost were enough; the stream capture needed a new hook, kept in scratch only]
- retries: [none: no attempt lost to a toolkit mistake that changes the plan; the polarity error was ours and is in Lessons]
- environment: [none: no git or harness workaround; the whole survey took 45 minutes in the background]
- hand-rolled: [local: stream capture at the post-clip point and the clean-copy attribute compare were hand-written C-simulator hooks; a shared "capture streams per plot" probe would help the next game]
- scratch: [local: scratch probes in the analyst's folder are not kept, the numbers above are the record]

## Technique use
- patch.scratch-redirect: helped (recognise lists the buffer copy and the shared address helper; both exist here; no failure to correct).
- optimise.pattern-cache: helped (the count over 128 decided it).
- patch.preserve-r: helped (one reader 0xE866).

## Lesson use
- lesson.sprite-vs-pattern-limit: used
- lesson.figure-colour-cells-read-back-as-map: used
- lesson.128k-snapshot-may-be-48k-game: used
- lesson.survey-frames-are-where-it-stopped: used
- lesson.count-moving-figures-not-plotter-records: used
- lesson.sprite-slot-follows-figure-not-record-index: helped (sprite index by draw order)
- lesson.bound-check-partial-plots-and-hook-site-writes: helped (the 9,142 clipped plots)
- lesson.prove-identity-from-own-bytes: used

## Stage log
- 2026-12-14 stage 0 (analysis: whole-recording re-proof, design, sites table): about 2 h, usage not found (no Claude Code transcript for this folder: --usage TEXT).
