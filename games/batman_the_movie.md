# batman_the_movie (128K, Ocean 1989 flip-screen and driving action game)

## Next session
Stage: A0 done; A1 (design) open. Inputs: batman_the_movie.z80 (the recording's start state) sha256 45516e4c4281, batman_the_movie.rzx sha256 b63ea83e03e1 (50443 frames; the first 15000 surveyed), file to process md5 74d842ce22966e2ed66084c99c65ab51. Start with: `python tools/runner.py -d FOLDER next` (stage A1), then `dis` 0xD838, 0xDECF, 0xCFB6.

## Snapshot and start (0b)
128K; recording start PC 0x5F9F, IM 2, DI, I = 0xEE, SP 0xEFEA, border 0, 7FFD = 0x00 (ROM 0, bank 0). The file to process is a menu-time snapshot. Plain: batman_the_movie.nex, tail 0x6271 (128 bytes untouched over the replay); 0x5B00-0x5BFF kept (112 bytes read there); boot not simulated (128K).
- Keys from the file to process (tested, SkoolKit simulator, 7FFD paged, 48K frame timing): ENTER (title), 1 (keyboard), then ENTER at the level card; first game pass about 70 frames later. Without the second ENTER no game pass by frame 900.
- In play (tested): K and L change the player's X word 0xD899, A changes the player's part frames, SPACE adds sprite draws (fire). Up/jump key not identified.
- Start-state warnings (survey): ROM 0 (128K editor) selected: the Next has no ROM 0 image for the patched build (alt ROM image 0 is not filled) - run to a point where the game selects ROM 1. Handled by: not yet (stage 1): boot from a point where the game has ROM 1 paged, or prove it never reads ROM.
- Recording proof: 139/163 chunks of Batman - The Movie (1989)(Ocean)(128K).z80 in the recording's start RAM (85%; needs 64): proved, the recording holds the file to process
- Snapshot code: keep. The 131 bytes that differ from the file to process are the game's own run-time state in a recording that starts in mid play (self-modified operands: saved SP, LD HL/A operands, JP and CALL targets; object records at 0xCB1B up, blank in the menu-time dump), no trainer or POKE: nothing to restore.

## Suitability and coverage (stage 0)
Moving figures: yes (Batman, gunmen, level 2 cars and Batmobile in preview.png). GATE: OK - every CALL site to the top plot routines in code that ran was reached. UNPROVEN 24 screen writers/callers never ran.
- Open calls: none.
- Decision: suitable

## Observations (basis; scope: this recording)
- observed: main level loop around 0xCE1D-0xCE5B (CALL 0xD362, 0xD0CC, 0xDBA8, 0x60DE, 0xD838, 0xCE9D, 0xCF82, 0xD9B6, 0xD8EB, 0xDA4C ...); 0xCE37 ran 100 times in 300 frames of play in the simulator (about 3 frames a pass; candidate `Pace pass`, simulator timing is 48K).
- observed: back buffer 0xF000-0xFFFF in bank 0, copied to the screen by SP copiers 0xDE70 (78% of pixel bytes), 0xDDF4, 0xCEB3, 0xCE25-area; bank 5 shown throughout.
- observed: player draw 0xD838: up to three layered sprites (frame numbers 0xD8A1, 0xD8A0, 0xD89F; table page 0x67; position DE = (0xD8A2)) through CALL 0xDECF at 0xD857 and 0xD86B and JP 0xDECF at 0xD87F.
- observed: object draw from records at 0xCB10 (routine around 0xCFB6-0xD073, IY) through CALL 0xDECF at 0xD04E and 0xD06F; 0xD04E ran most often. 0xDECF is the shared sprite plotter (buffer writer 0xDED2).
- observed: background composer 0xDBA8 writes most of the buffer; 0xCF63 also writes it; 0xC9B7, 0xC4D6, 0xD207, 0xD26E write 0x8580-0xBBFF (work area read by 0xCFB6).
- observed: interrupts off most of the time (5384 accepted in 15001 frames); IM 2 with two tables (I = 0xEE and 0xDE), handlers 0xEFEF / 0xDFDF page 7FFD; banks 0, 1, 3, 6, 7 paged; 71 addresses run different code per bank. Self-modified code 96 bytes (saved SP and operands).
- observed: clash 2.2% of frames; figures are drawn with OR into the buffer and take the zone's cell colour (preview).
- inferred: 0xD838 is the player (Batman): position shared by the three parts, frames change with keys A, K, L.
- unknown: the second level (driving) plotters and the other levels' engines; which keys jump / swing; whether logic reads figure pixels; R register use.

## Patch plan (STANDARD 4-5)
- Routine not yet (stage 1): leads under Observations.

## Lessons
- [local: recording-start state of a multiload 128K game, one title only] worked: the 131 executed bytes differing from the menu-time dump were operands the game writes itself; reading each run against the self-modified list showed no trainer, so the recording was kept with a `- Snapshot code:` line.
- [tool tools/runner.py] failed: bulk mode drops a person's recording for any executed byte that differs from the file to process, including the game's own self-modified operands when the dump and the recording start at different moments; cost one dropped survey and about 40 minutes.

## Friction
- reuse: [none: nothing built this stage]
- retries: [none: no counted attempt was lost]
- environment: [none: the toolkit runs under its own virtual environment, no workaround]
- hand-rolled: [local: one-off probe of this game's menu keys] start-key and control tests done with a small script over nexclash.pacerun; no runner command tries keys from a menu snapshot.
- scratch: [none: scratch scripts dropped]

## Technique use
- [none: no card or probe used this stage]

## Lesson use
- [none: no shared lesson read; the survey printed its list only]

## Stage log
- 2026-12-22 stage 0 (intake: survey, gate, notes).
