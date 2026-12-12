# RESUME h_e_r_o (T096)
Clone: ag_conv_h_e_r_o, branch add-h_e_r_o. Started 2026-12-12.
Stage 2 started. Notes copied to games/h_e_r_o.md.
Next: read cards patch.xor-overlay-keep-ula, patch.attribute-shadow, ENGINE_CONTRACT, nearest engine (fireman).
2026-12-12: analysis so far (see games/h_e_r_o.md when updated): hero = CFCA (one call D545, erase old BF8B/BF93/BF8D + draw new BF97/BF9F/BF99, 24 rows, XOR); 0xD330 = generic 16/24/12-row 1-image XOR plotter (22 call sites; entities IX=C071 x4 16B each: C35C draw, C3D6 erase, C440 draw); attr painters (D53A hero, C398 creatures, B0EB) only write cells <8, all readers test >7/bit7 -> painter removable (prove in verify). Laser beam XOR strips C89A.. read pixels for collision (ULA kept). Plan = FK-shaped alt-ROM overlay engine h_e_r_o with named sites docs/sites/h_e_r_o.json.
census probe running in bg: python tools/probes/rzx_census.py ../top500s01/inputs/T096/rec.rzx --pc ... (slow, shared PC)

## 2026-12-12 status (stopped before engine code; nothing built, nothing verified)
FACT: rec.rzx is 84,798 frames (survey saw only the first 5001). Full-recording D330 call-site census: B05A 3, B0B8 27, B1E6 0, B23C 0, B274 1, C35C 450, C3D6 37847, C440 37641, C666 22, C705 22, C712 22, C74D 0, CB30 219, CB40 219, CE09 6, CE35 2711, CEA3 2711, D4E0 0, D6D7 114, D706 3830, D739 3719, D886 292; hero CFCA via D545 79847. Unreached: B1E6, B23C, C74D, D4E0 (list as not covered).
Hook plan: JP at plotter entries D330 (3 bytes displaced, resume D333), CFCA (4 bytes, resume CFCE), B298; hide-all at AA7B and D849. Hook reads return address from stack and looks it up in a ROM site table (action, slot). Slots: hero 0 (two sprites, rows 0-15/16-23), entities 1-4 from IX=C071+16n, CE-figure, C666 frame figure (IX=C0B1), explosion (D6D7/D706/D739).
Model probe (scratch model1.py): per-slot pixel model from plotter-register images vs XOR-delta layers over 3000 frames: entity slots match; hero (slot 0) mismatches because B0B8 paths and the B298 per-row path (B328/B32D, A=1 rows, called 4512x from f660) also draw the hero and were not mapped; slots 1/6 mismatch at f2026 (projectile C666 pair: two images per frame, ids need splitting by DE). Hero-draw sites B298 (A=1 per row, attribute gated) need their own SHOW logic.
Laser strips C89A..C8F9 left on ULA (collision reads pixels) - to list as not covered.
Attribute painters D53A/C398/D6EB/D6F5 appear removable (readers test >7 / bit7) but unproven.
Unwritten: docs/sites/h_e_r_o.json, nexclash/h_e_r_o.py, asm/h_e_r_o_hooks.asm, profile, detector, registry row, record, stage_close logs, verify.
Cost so far: roughly 100 tool calls, ~3 h wall (shared PC), 0 stages closed.

## 2026-12-12 (resumed agent) status
Census done (scratch census2.json): gated B328/B32D 27576 calls each (frames 660-84649, walk-in), B284/B040 once; creature IX+9 colours seen 3,4,6,7 (all <8); attr reader PCs (19): b0e6 b2b7 b2c7 b2d6 d5d1 d535 c1d3 c25b c288 c268 d817 d83a d841 c12c c55f c390 c977 c92c c139 d2ec (still to classify as >=8/bit7 tests).
Written, uncommitted until checked: docs/sites/h_e_r_o.json (39 sites), asm/h_e_r_o_hooks.asm (assembles, profile docs/profiles/h_e_r_o.json), nexclash/h_e_r_o.py (engine+verify draft, never run).
Design: CALL operands patched to h_plot/h_hero/h_gate (return address -> table), clears hide all, painter stores removed. Gated hero left on ULA.
TODO: detectors.is_h_e_r_o + engines.py row; fix draft bugs by running --quick; record; stage_close; full verify in background; PR draft.

## 2026-12-12 later
Quick verify 4000 frames PASSED (before the blast_a window fix D6EA). Record docs/records/h_e_r_o.json written (mkrecord; order 408; inputs staged in ref2/reference/h_e_r_o). Layer model: laser strips overwrite figure bytes on ULA, sprite covers them (counted, not a failure).
Attribute readers (20 PCs): class tests (CP 8, CP 7, BIT 7) at B0E6 B2B7 B2C7 B2D6 D5D1 D535 C1D3 C25B C288 C268 D817 C12C C390 C977 C92C C139; ink-only readers C55F (AND B8 +5), D2EC / D817 / D841 (AND 7 write-back), D83A (AND F8 = 70 test on cells; painted cells are <8 so never match): they differ only in the low 3 bits of a figure's cell.
Running: quick 10000 via scratch q.py (bg task bma5uk6tv). Next: full verify in background (tools/run_logged.py), stage_close, notes, checks, draft PR.

## 2026-12-12 end of session (handed back, unfinished)
Full verify run once (7.5 min, 84799 frames): FAILED only 'slot 0 ink != sprite' x95 frames 43232-43326 (gated hero ghost B284..B040). Fix written: flag BF88 (local.hero.ghost); h_hero hides sprites while set; verify mirrors it. asm2profile re-run, rules OK. Quick verify to 46000 was started (log ag_conv_h_e_r_o_scratch/q46.log, bg python started by me); check it, then run the full verify ONCE (tools/run_logged.py --log ... -- python selftest.py --game h_e_r_o --verify --stamp), re-run mkrecord outputs md5 (rebuild seeds), then plan/rebuild-check, pre-PR checks, stage_close (none closed yet), games/h_e_r_o.md notes, draft PR. Not-covered: B1E6 B23C C74D D4E0 unreached; laser strips over figures; CD7F chaser extra rows; windows/pause.
