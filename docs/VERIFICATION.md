# Verification record

Historical SkoolKit RZX checks compared same-state registers except R/T, non-screen RAM and
pixels; startup restored registers/RAM. Current scopes and reproducible checksums live in
docs/records (`python selftest.py`); the checksum list below is generated from them.

| Game | Recording | Plots | Erases | Other | Result |
|---|---|---|---|---|---|
| Treasure Island Dizzy | dizzy2 RZX + 29 underwater checkpoints | 6,338 | 6,326 | 25,299 ISR, 18 wipes, 7,436 bubble tests (340 Dizzy-dependent) | all identical |
| Dizzy 1 | dizzy1rzx, 6,345 frames | 2,364 | (XOR) | 40,881 collision tests, 24 wipes | all identical (A after erase is dead) |
| Fantasy World Dizzy | dizzy3rzx, 8,761 frames | 1,613 | 1,591 | 3,319 ISR, 44 wipes, 40 boxes; 30,976 pixel tests unaffected | all identical |
| Magicland Dizzy | dizzy4rzx, 10,074 frames | 1,690 | 1,670 | 3,486 ISR, 51 wipes, 44 boxes; 33,294 pixel tests unaffected | identical except 4 undo-buffer-only diffs (original's ghost pixels; nothing else reads it) |
| Spellbound Dizzy (Dizzy V) | Dean's dzzy5rzx (7,051 frames, dialogue boxes; autosave stripped; NOT in specnext/reference, so selftest cannot repeat it) | 1,400 | 1,399 | slot-1 page = ROM at all 240 font bytes read | all identical (8 erases: A/F dead) |
| Spellbound Dizzy (Dizzy V) | auto RZX, 4,018 frames (from the loader snapshot) | 470 | 470 | 0 logic reads of player pixels; 1,098 visual-only overwrites while drawn | all identical (7 erases: A/F differ at return, overwritten before use) |
| Chuckie Egg | Dean's RZX, 8,626 frames (levels 1-2; autosave stripped) | 7,854 player/duck + 878 hen | 881 hen | 15 screen clears, 549,345 sprite pixels | all identical |

| Spellbound Dizzy (Dizzy V), altrom | auto RZX, 6,227 frames, 16 segments (from the loader snapshot) | 1,479 | 1,463 | ROM view = ROM at all 136 ROM bytes read in 0x2000-0x3FFF; per-segment resync | all identical (6 erases: A/F differ at return, overwritten before use); `--strategy slot1` identical results |

Simulated boot (nextboot.py, every sprite build since 2026-09-28): stub, alt-ROM fill and tail on a
model Next from ROM 0; checks all registers, RAM 0x4000-0xFFFF except the tail, the slot 0/1 view,
paging lock, MMU and $8C = $80. Caught controls: no 1FFD write, 7FFD locked without the $08 unlock,
hook bytes not copied. TID's generic altrom build booted; its printer/slot1/plain outputs matched
the pre-altrom toolkit byte for byte.

## Output checksums (MD5) - the toolkit must reproduce these
Canonical record names (`auto` names outputs after its input); `altrom` where proven, dedicated
builders printer-only; `--strategy` lines rebuild the pre-altrom outputs.
<!-- generated from docs/records by `python -m nexclash.records views`: do not edit by hand -->
Every game's verified outputs (`selftest.py` rebuilds them; the record says how):

- Chuckie Egg (chuckie_egg): `chuckie_egg.nex` daa588edf9cd3a913689da0439f32081, `chuckie_egg_sprites.nex` dcd7f744a73eb59e7ce3236b57c8cef9; verified 2026-12-23
- Rainbow Islands (128K) (rainbow): `rainbow.nex` 66d3262c22b7a3a7e38acb01b1146186, `rainbow_sprites.nex` 7a751370fc7422aa4f6d79ae73cec21b, `rainbow_sprites_diag.nex` 3bf9d2a3f51c18a39e2bc2c9e645d02e; verified 2026-10-13
- Rainbow Islands (128K, Z80N) (rainbow_z80n): `rainbow_z80n.nex` 66d3262c22b7a3a7e38acb01b1146186, `rainbow_z80n_sprites.nex` 391128c5f5b6215c254661fd8e6951b1, `rainbow_z80n_sprites_diag.nex` fac541b2e36dc9f7df3e003a382def36; verified 2026-11-08
- Everyone's a Wally (wally): `wally.nex` d4e66ebf9ea8c1ff3d6d758eb4786e04, `wally_sprites.nex` dac2ee8116d5e7fbcfa29dcd0853b2ba; verified 2026-10-13
- Everyone's a Wally (updated) (everyones_a_wally_updated): `everyones_a_wally_updated.nex` d4e66ebf9ea8c1ff3d6d758eb4786e04, `everyones_a_wally_updated_sprites.nex` 2ea43029d47a2c502c7bc2004182a9e8; verified 2026-12-02
- Spellbound Dizzy (Dizzy V) (dizzy5): `dizzy5.nex` 11a900138ded68217c176af97db49565, `dizzy5_sprites.nex` 3c676bbdae0b762d244240c14da11110, `dizzy5_sprites.nex --strategy slot1` e9f945be3984028b8f1ab8eeac664731 (re-checked 2026-09-28; 00a7c496... had an EMPTY font page: dialogue text blank on hardware); verified 2026-12-02 (machine-played)
- Prince of the Yolkfolk (Dizzy 6) (dizzy6): `Dizzy6.nex` 0b29b580915cb360df5837cff95032d2, `Dizzy6_sprites.nex` 6f22200d2cbd27d07ae0273f34dba6fc; verified 2026-12-23
- Fantasy World Dizzy (fantasy_world_dizzy): `fantasy_world_dizzy.nex` 1f0c272a669c8d557f8ee21d8d7a93b9, `fantasy_world_dizzy_sprites.nex` 7e972f511ceb19c707b1e0358b7d4231, `fantasy_world_dizzy_sprites.nex --strategy printer` 51129bd72539e57939d4d4fa00584cd4; verified 2026-12-23 (machine-played)
- Magicland Dizzy (magicland_dizzy): `magicland_dizzy.nex` 36832579c31a8dc7bb77a0524e288c3a, `magicland_dizzy_sprites.nex` f0e32785990472fb01a8370e3a187e78, `magicland_dizzy_sprites.nex --strategy slot1` 8ff3d10c0a600924a938d0541cd87fa2; verified 2026-12-24 (machine-played)
- Treasure Island Dizzy (treasure_island_dizzy): `treasure_island_dizzy.nex` 6dc4fec1e4dd2bd28882d520c70456dc, `treasure_island_dizzy_sprites.nex` 7251663345f34cef7f3b1626a57a8c9c; verified 2026-12-02 (machine-played)
- Treasure Island Dizzy (title screen) (treasure_island_title): `treasure_island_title.nex` cc8fcb90942d294d66d33c0b836f24c1, `treasure_island_title_sprites.nex` 3f887a8475fc214d7174cd59259f8fb4; verified 2026-12-02
- Treasure Island Dizzy (title screen) (treasure_island_title_edbe18ee): `treasure_island_title_edbe18ee.nex` 4b2324c01226cc3dccbcffd5c1e921b0, `treasure_island_title_edbe18ee_sprites.nex` 4b209bb80aed223d4dacadcc3461305a; verified never [edition of treasure_island_title]
- Treasure Island Dizzy (title screen) (treasure_island_title_ed54ded4): `treasure_island_title_ed54ded4.nex` 3d203952d6051035abb97da575cc87f5, `treasure_island_title_ed54ded4_sprites.nex` 2277519d3ae6234b7a01ef76bf467ef0; verified never [edition of treasure_island_title]
- Treasure Island Dizzy (title screen) (treasure_island_title_ed270e7f): `treasure_island_title_ed270e7f.nex` 1ead15206bba57dc46e7d9627672411f, `treasure_island_title_ed270e7f_sprites.nex` 77905d1f02916684047a1aa04f71e757; verified never [edition of treasure_island_title]
- Treasure Island Dizzy (title screen) (treasure_island_title_ed217c3a): `treasure_island_title_ed217c3a.nex` d74d48386dbbbd649c6f24b6e09e731f, `treasure_island_title_ed217c3a_sprites.nex` cfe5180c77e67cb6ac2dc1e9e0df8b91; verified never [edition of treasure_island_title]
- Treasure Island Dizzy (title screen) (treasure_island_title_ed8a6944): `treasure_island_title_ed8a6944.nex` d74d48386dbbbd649c6f24b6e09e731f, `treasure_island_title_ed8a6944_sprites.nex` cfe5180c77e67cb6ac2dc1e9e0df8b91; verified never [edition of treasure_island_title]
- Treasure Island Dizzy (title screen) (treasure_island_title_ed314d0e): `treasure_island_title_ed314d0e.nex` de03c06059b721e68bb9557ba15af41f, `treasure_island_title_ed314d0e_sprites.nex` 22371c84d66e8e88c534f421cc8c7375; verified never [edition of treasure_island_title]
- Dizzy: The Ultimate Cartoon Adventure (dizzy1): `dizzy1.nex` 7714c95e4d1c43d37f7b7e292770274a, `dizzy1_sprites.nex` 90e4ce0e37bdd1f9f542dd4066450172; verified 2026-11-30
- Commando (commando): `commando.nex` 509b4ad6c9ef57ea95dedc91f0830a48, `commando_sprites.nex` e51bc661ce0576082c038cfd159d34c8; verified 2026-12-21
- Crystal Kingdom Dizzy (128K) (crystal_kingdom_dizzy): `crystal_kingdom_dizzy_sprites.nex` 7197d77cccb091e7c0095dde2f044cec; verified 2026-12-02 (machine-played)
- Midnight Resistance (128K) (midnight_resistance): `midnight_resistance.nex` 6d489652889fcfbadb7980c4fe92806e, `midnight_resistance_sprites.nex` f28fbbc0e861c5aebcfd47b9de583837; verified 2026-12-14
- Smash TV (smash_tv): `smash_tv.nex` f20b781d70b4bc24d5cc7502aaf3c103, `smash_tv_sprites.nex` af7a59f22315e03299bda91758fbe20e; verified 2026-12-02
- Target Renegade (128K) (target_renegade): `target_renegade.nex` 452e75d8ba20171f9a4a3dc6f7b451d6, `target_renegade_sprites.nex` d8e3e19f2d92cad896b4931fa0c9162a; verified 2026-12-02
- Jetpac (jetpac): `jetpac.nex` abbbaae6b77a27b8b89d272d33d32327, `jetpac_sprites.nex` cd416e6392e44423646e2f78ce849269; verified 2026-12-02 (machine-played)
- Lode Runner (lode_runner): `lode_runner.nex` 96b073771a9f712f37f3ff97f2dafb44, `lode_runner_sprites.nex` 49a1719bdf70d5db3da4eaf4c0d66b34; verified 2026-12-02
- Match Day (match_day): `match_day.nex` 7241054fac66f2752c4f7375de91a874, `match_day_sprites.nex` f7a8e6ad4f2e8c7ff7c9f3e37c955cfc; verified 2026-12-03
- Cyclone (cyclone): `cyclone.nex` 0497202d81162430984beb99d2903794, `cyclone_sprites.nex` 3df74d9cf0af961091deac17c7cb2594; verified 2026-12-02
- The Incredible Shrinking Fireman (incredible_shrinking_fireman-add-OPUS): `incredible_shrinking_fireman-add-OPUS.nex` 9acfda921f6bd72387f1bca61caec186, `incredible_shrinking_fireman-add-OPUS_sprites.nex` f0d136e446f1091be16b51b5de1a9cf9; verified 2026-12-02
- Atic Atac (atic_atac): `Atic_Atac_1983_Ultimate_Play_The_Game_a.nex` 3a10ced8b127d09de3c68b411f8283da, `Atic_Atac_1983_Ultimate_Play_The_Game_a_sprites.nex` 5ec3d88fb2a28ab604aa9f0bdf42d667; verified 2026-12-23
- The Incredible Shrinking Fireman (GPT6_ASTRA) (incredible_shrinking_fireman-add-GPT6_ASTRA): `incredible_shrinking_fireman_plain-add-GPT6_ASTRA.nex` 3b5fb60c50e7b2cc1391a02e0c2f4adb, `incredible_shrinking_fireman_sprites-add-GPT6_ASTRA.nex` a96d5d9b45de8e28eb59ac81d89fc4f2; verified 2026-12-02
- Cauldron (cauldron): `Cauldron_1985_Palace_Software_a.nex` b2de3ca3afe037e39e95d3050cb2d197, `Cauldron_1985_Palace_Software_a_sprites.nex` 7f8cad1f784cedd64263058ee3b1aac0; verified 2026-12-25
- Arkanoid (arkanoid): `arkanoid.nex` 99fdae2d9d98d232c83f1c3ee0ea0ed9, `arkanoid_sprites.nex` 1a54138ea899da04024654f4dcdfe431; verified 2026-12-25 (machine-played)
- Jet Set Willy (jet_set_willy): `jet_set_willy.nex` e6da94d233366f87aec67f9da2358859, `jet_set_willy_sprites.nex` e7e16baae5df2b97ec66d615a0579f78; verified 2026-12-02 (machine-played)
- Manic Miner (manic_miner): `manic_miner.nex` 6b205fc37cc5791dc07d5caa4df5b139, `manic_miner_sprites.nex` 57e9b6df0fc78205566d09648a9553a5; verified 2026-12-02 (machine-played)
- Nemesis the Warlock (nemesis_the_warlock): `nemesis_the_warlock.nex` d1f685c80642ca96b8f454b7171f34b8, `nemesis_the_warlock_sprites.nex` 9e20d8e7cf40ae4d654bdc59ba7111dd; verified 2026-12-02
- Arkanoid (arkanoid_edc47b79): `arkanoid_edc47b79.nex` 0f19f256fb77f5693875ebfb6e438c0d, `arkanoid_edc47b79_sprites.nex` 567266909a98c31a162152c7c3a0c355; verified never [edition of arkanoid]
- Arkanoid (arkanoid_ed86f0e3): `arkanoid_ed86f0e3.nex` 14dd8355ac6b4f749543ae0ec52fefde, `arkanoid_ed86f0e3_sprites.nex` 53695f9fc8b3ecfbab58288a832e05e3; verified never [edition of arkanoid]
- Arkanoid (arkanoid_ed093fe8): `arkanoid_ed093fe8.nex` dbd7f661044ed26a1f659515459095b6, `arkanoid_ed093fe8_sprites.nex` 6a01124bb0d185961b7fc0e21cbabbe2; verified never [edition of arkanoid]
- Bomb Jack (bomb_jack): `bomb_jack.nex` 55a84a1452b6624d726f682917027d34, `bomb_jack_sprites.nex` 3494df60c092860d2c9ad18987d92920; verified 2026-12-01 (machine-played)
- Inferno (inferno): `inferno.nex` 3a6be198a4633848b1cea1f9e24fcefe; verified never
- Bomb Jack (bomb_jack_ed85c3f2): `bomb_jack_ed85c3f2.nex` 696880d78bdb9e33302f02ce5f15d014, `bomb_jack_ed85c3f2_sprites.nex` 4aa6ec59649c8941782bc742925cb288; verified never [edition of bomb_jack]
- Bomb Jack (bomb_jack_edaefb79): `bomb_jack_edaefb79.nex` c57c25ae2cc47b33ffc05d2a5188c0bf, `bomb_jack_edaefb79_sprites.nex` 71d845a355b542a7615c82464d6ef390; verified never [edition of bomb_jack]
- Bomb Jack (bomb_jack_ed2f4b35): `bomb_jack_ed2f4b35.nex` 4123fc71d0078e5e1653d35f68891a79, `bomb_jack_ed2f4b35_sprites.nex` 2bc53dc9899e52d6fba65c0f5e98db66; verified never [edition of bomb_jack]
- Bomb Jack (bomb_jack_ed237abc): `bomb_jack_ed237abc.nex` 9b37eb90043939c487264fb5e2e031e3, `bomb_jack_ed237abc_sprites.nex` a499833cdf6948090cc846d3d5f41fb5; verified never [edition of bomb_jack]
- Bomb Jack (bomb_jack_eda65208): `bomb_jack_eda65208.nex` 16d81f34a6ed1246a0798a9b0e98223c, `bomb_jack_eda65208_sprites.nex` 5748a04a5274164732e4687c0acf1c6e; verified never [edition of bomb_jack]
- Bomb Jack (bomb_jack_ed16f1f5): `bomb_jack_ed16f1f5.nex` db48cd100eb107731dd6fcf806ab628e, `bomb_jack_ed16f1f5_sprites.nex` cf06f1ad991ed8417a3799fc5e4c9334; verified never [edition of bomb_jack]
- Bomb Jack (bomb_jack_edf69499): `bomb_jack_edf69499.nex` 363d72e70c4680e25b5cfdd586333727, `bomb_jack_edf69499_sprites.nex` b11f965fb95cf4c4d90a52034c513902; verified never [edition of bomb_jack]
- Bomb Jack (bomb_jack_ed02f8a6): `bomb_jack_ed02f8a6.nex` acb7a9b29484d2905f7d75e11cec5a66, `bomb_jack_ed02f8a6_sprites.nex` 2d73a7c46224ea1358e340b47070155c; verified never [edition of bomb_jack]
- Bomb Jack (bomb_jack_eddfeabe): `bomb_jack_eddfeabe.nex` 298ecadc9d060330fcedc514515467f5, `bomb_jack_eddfeabe_sprites.nex` 9f6d893a8aa56008cf10ab06be8cd7a6; verified never [edition of bomb_jack]
- Altered Beast (128K) (altered_beast): `altered_beast.nex` 4c847497065404015f21c481a11183b7, `altered_beast_sprites.nex` 8e80296872c6605582742099f5abe4c3, `altered_beast_enhanced.nex` 6bd81a4396eb37e0a73f48779b4fa16d, `altered_beast_smooth.nex` 08bc442d7dbf0fddadb85daeab12c253, `altered_beast_enhanced_smooth.nex` d4e5be69790599be0f8c84c19f13b39b, `altered_beast_sprites_loading.nex` 2325a6c38110d7d179112979aad04a18, `altered_beast_smooth_loading.nex` 3d3b51aec6c75ef3c21e0fdb18117f0b, `altered_beast_enhanced_loading.nex` ac6e6430999025c19cc5ec2ea0cf293b, `altered_beast_enhanced_smooth_loading.nex` 77059c197f8882b8f40cec9933d3dd2b; verified 2026-12-01 (machine-played)
- Ghosts 'n Goblins (ghosts_n_goblins): `ghosts_n_goblins.nex` 61b31a77638e7c6393695f61473a518b, `ghosts_n_goblins_sprites.nex` 49b9383466196c36335b50943e6101b4, `ghosts_n_goblins_enhanced.nex` fff9a32e8e4ab38f395550639c8af3b7, `ghosts_n_goblins_sprites_loading.nex` 5f2bd47639ddecd8960998536be05f79, `ghosts_n_goblins_enhanced_loading.nex` d1627c16e3edf7f691f24d73614bf64f; verified 2026-12-02 (machine-played)
- Green Beret (green_beret): `green_beret.nex` 283484a93a6eda05a4ecc5c7a9d1447b, `green_beret_sprites.nex` f9ee0661576e11216db9598d3d591bf4, `green_beret_sprites_loading.nex` 3bc3373216912fff9f31b76aaf187167, `green_beret_enhanced.nex` efb07e67b9148eb57f6e6289e037b5e2, `green_beret_enhanced_loading.nex` 75b25faf2d651d2177f7effd21496354, `green_beret_painted_loading.nex` 2511c29cd0f78268b287a53b0d6ab09c, `green_beret_enhanced_painted_loading.nex` 2142aa2e1697d5abce36c527d8e17e6b; verified 2026-12-23 (machine-played)
- Green Beret (green_beret_ed131169): `green_beret_ed131169.nex` b0a44e4d04b45b6bd1ef02806d159a40, `green_beret_ed131169_sprites.nex` 10421a9188b695b78b6782041279f5fd, `green_beret_ed131169_sprites_loading.nex` 2899d17af74fd7b08430c4e6459a179b, `green_beret_ed131169_enhanced.nex` a8ba6b9846903f8180d2477c6b6b3022, `green_beret_ed131169_enhanced_loading.nex` b256967ba6ca8704e152d372b2b74ecf, `green_beret_ed131169_painted_loading.nex` fc9c56575ae29059fc71025183481ed4, `green_beret_ed131169_enhanced_painted_loading.nex` 6a210fc1e3e8e4f7fe5bcbf426bfab22; verified never [edition of green_beret]
- Nightshade (nightshade): `nightshade.nex` c2555ad8f43e1ebda5f07094a48bd041, `nightshade_sprites.nex` 37a5c792172120f2c5f5406e476e83bf, `nightshade_enhanced.nex` a09286f6c193f4f911a87a2a2317ebb8; verified 2026-12-01
- Nightshade (nightshade_edb5a94b): `nightshade_edb5a94b.nex` 203bede2e33533a3fb36d9fae3331e61, `nightshade_edb5a94b_sprites.nex` 8c58f55b524e4be7b2aa561522e29614, `nightshade_edb5a94b_enhanced.nex` 4401c28626da7aed4f93aaf881cc26dd; verified never [edition of nightshade]
- Knight Tyme (128K) (knight_tyme): `knight_tyme.nex` ec43a9c6bd1ac6631ab7c8dde3ee36dd, `knight_tyme_sprites.nex` 5c8c9d657225adab30cea7a16eea16f6; verified 2026-11-30
- Spellbound (128K, Magic Knight 2) (spellbound_magic_knight): `spellbound_magic_knight.nex` a3a71c4bc642afb58842e368ebf64682, `spellbound_magic_knight_sprites.nex` 9c89ad385253830e0e073e3ed782a002, `spellbound_magic_knight_enhanced.nex` 0e325f510a58f5b366faffb759ec18ec; verified 2026-12-02 (player unconfirmed)
- Rambo (rambo): `rambo.nex` 415bec0fff4c750e7e9847a3e42fbf9c, `rambo_sprites.nex` f2dcfb9dc70a9f334402faf098509032, `rambo_enhanced.nex` 42c234ddd73912b69e8954315ed1a422; verified 2026-12-02 (machine-played)
- Ikari Warriors (48K form) (ikari_warriors): `ikari_warriors.nex` ac6de2c937b824f92167616d3aad6960, `ikari_warriors_sprites.nex` 3a063dfb187e60010525ea2528dd0985, `ikari_warriors_enhanced.nex` def27c350118aaee48b4216a3418d6da; verified 2026-12-02 (machine-played)
- Renegade (128K) (renegade): `renegade.nex` 59c50d991f292728f95a59170196959c, `renegade_sprites.nex` 99f6d3abbb8f34ff8d6c1d28e6497b53, `renegade_sprites_nooutline.nex` 99f6d3abbb8f34ff8d6c1d28e6497b53, `renegade_sprites_blackoutline.nex` 4e9b74e76a5467ce4556bc04cb7366c2, `renegade_enhanced.nex` d032ec5d0286ad68d32fef2f96b4018f; verified 2026-12-02 (machine-played)
- Three Weeks in Paradise (128K) (three_weeks): `three_weeks_128.nex` 40e4041f450f383f993cb1b230d403f2, `three_weeks_128_sprites.nex` 0dad91d9e6355e5560811b7bb5ce3a28, `three_weeks_128_enhanced.nex` 0c7ca78122a257696323d86e90170957; verified 2026-12-02
- Starquake (starquake): `starquake.nex` 85ae15cc51b64c370489185dde3ab48a, `starquake_sprites.nex` a6033f392f2164eaa8219dc5b4208909, `starquake_sprites_loading.nex` ab0ed1b4fa860c10747d950d0ade1756; verified 2026-11-29
- Lunar Jetman (lunar_jetman): `lunar_jetman.nex` 033e72dcbe37bb59d7e8041006b0e1bb, `lunar_jetman_sprites.nex` c0ec7afef916748108c7a31fcc8ab5d4, `lunar_jetman_sprites_loading.nex` c2c9ceff35befc30e067dcb2a5004868, `lunar_jetman_enhanced.nex` 1620d594d38d532f645c56078b2a1d97, `lunar_jetman_enhanced_loading.nex` cc93802ae980417da3c4c9dae1af7aa3; verified 2026-12-09
- Robin of the Wood (128K) (robin_of_the_wood): `robin_of_the_wood.nex` 39a5b46fee82a921384a412d6508c4ce, `robin_of_the_wood_sprites_raw.nex` b768afb1388eae992aa9de0c94a6a206, `robin_of_the_wood_sprites.nex` 6a7b1bc5601b0446eaee6514bf5ad77c, `robin_of_the_wood_enhanced_raw.nex` 06d4ad74f551530b92a7e1d63ad9127b, `robin_of_the_wood_enhanced.nex` 639782ad4c646de640aac15234693bca; verified 2026-12-02
- Cobra (cobra): `cobra.nex` bcc8a3e0a4829dba251d0aabbbb96ecb, `cobra_sprites.nex` 9b10ddf0b74a181265938e83437bc61d, `cobra_enhanced.nex` 7ba3548312f8530cc568739e098a6a65, `cobra_scenery.nex` 7de8ff39c016bdd5ba6ab42fef7bce85, `cobra_both.nex` 28a48ea18d404a49da117cafcf1843fd; verified 2026-12-10 (machine-played)
- Cobra (cobra_ed800e5a): `cobra_ed800e5a.nex` 6cdefea89c689bee4456ed75b3609d10, `cobra_ed800e5a_sprites.nex` 036b8cba57156d5fd3f8635fa625c763, `cobra_ed800e5a_enhanced.nex` ee27c03fed673ac39e661ba616b51d3a, `cobra_ed800e5a_scenery.nex` 99d3e846bee9fe6c77e98afb4e66e669, `cobra_ed800e5a_both.nex` ba2831805cc752be366802b66f2a6bc9; verified never [edition of cobra]
- Cobra (cobra_ed35b0a0): `cobra_ed35b0a0.nex` 2fd2dd5c99cc70a18519c864d9615924, `cobra_ed35b0a0_sprites.nex` 4b4805014160d306de5330beb7186af7, `cobra_ed35b0a0_enhanced.nex` 7b36e3a6bfed7c69547fd501554ac263, `cobra_ed35b0a0_scenery.nex` 7e9f3fa27c6e7ab0875ee4d231340890, `cobra_ed35b0a0_both.nex` 65e24d367b136687d940b33ab500014a; verified never [edition of cobra]
- Cobra (cobra_edb02fd2): `cobra_edb02fd2.nex` c9deee45a979e930272a0a95ea43770e, `cobra_edb02fd2_sprites.nex` 8684c3e5bcd7dcc691996f0a9b1de397, `cobra_edb02fd2_enhanced.nex` d6cfe792a067d80dab72214081cffaf1, `cobra_edb02fd2_scenery.nex` 33205fc00ab0b09ceeffa817b481c36e, `cobra_edb02fd2_both.nex` 3d58ad9df6de7ebc173f56a2fb803a2b; verified never [edition of cobra]
- Gryzor (gryzor): `gryzor.nex` 23dcc64340b83477b1a289d1d01fd547, `gryzor_sprites.nex` f956832d10fa5592423bfaf563beaaf2, `gryzor_sprites_outline.nex` 33c0296d5b725560557e3ae52551df31, `gryzor_sprites_outline_loading.nex` cfb3414faf1c998fbe4727dda1b177b7; verified 2026-12-03 (machine-played)
- Sabre Wulf (sabre_wulf): `sabre_wulf.nex` 774de1f0205a19b3cdd107203cdc73fe, `sabre_wulf_sprites.nex` 70e9ea08a649c3b562b3ed9674d43016; verified 2026-12-02 (machine-played)
- Sabre Wulf (sabre_wulf_edfcacee): `sabre_wulf_edfcacee.nex` e0dfa0f6629657131a1e820dca6927eb, `sabre_wulf_edfcacee_sprites.nex` b850454a15f3d0ae08082bc1b77d31d9; verified never [edition of sabre_wulf]
- Solomon's Key (solomons_key): `solomons_key.nex` c537a1c7dc6223a42b9e9d015971db36, `solomons_key_sprites.nex` e01332fe4eda912929e7535a132e9968; verified 2026-12-02 (machine-played)
- Solomon's Key (solomons_key_ed30c09e): `solomons_key_ed30c09e.nex` 81feb32f177c1c3e971bd4c33bb104e7, `solomons_key_ed30c09e_sprites.nex` 736896965165fae19139f02131d3088d; verified never [edition of solomons_key]
- Solomon's Key (solomons_key_ede0faa3): `solomons_key_ede0faa3.nex` 2910c355428e72b190570b763c1e5890, `solomons_key_ede0faa3_sprites.nex` 92ea6fa2dc3cfdbcc04b39879ee75c28; verified never [edition of solomons_key]
- Solomon's Key (solomons_key_ede48110): `solomons_key_ede48110.nex` 6e8debc556b3b2bf65ee28dd8cf89f34, `solomons_key_ede48110_sprites.nex` 8457ce349b1e815546cf0e4106cf2b4f; verified never [edition of solomons_key]
- Dynamite Dan (dynamite_dan): `dynamite_dan.nex` 772dc3336f75dc8ba1f28ac62871cb18, `dynamite_dan_sprites.nex` 8125daa979a8cfd4cd32f0796a7e2afb; verified 2026-12-02 (machine-played)
- Pyjamarama (pyjamarama): `pyjamarama.nex` 443377971b57154c94b8d14dcdf6907e, `pyjamarama_sprites.nex` a1c61cf5c241ce0b04067b934d5998d3, `pyjamarama_enhanced.nex` 04dcb98c887222a4aa3e6a334267f22f; verified 2026-12-03 (machine-played)
- Nodes of Yesod (nodes_of_yesod): `nodes_of_yesod.nex` 7f24d66a5c649eab0b9202287c62af8d, `nodes_of_yesod_sprites.nex` 70915970232cf745aec00d6ba046eedb, `nodes_of_yesod_enhanced.nex` 4ebd1687d66408f61a58f80f6b5f3a5c, `nodes_of_yesod_backdrops.nex` 0761fb1eadf8d35e325a57c5b8d27448, `nodes_of_yesod_enhanced_backdrops.nex` 2a171a7c6ae768de37dd63e89644fdf3, `nodes_of_yesod_sprites_loading.nex` f4c050769b8d2ad7636bdd8848660ad3, `nodes_of_yesod_enhanced_loading.nex` c41f63b0eaa38e90aa384f793a250513, `nodes_of_yesod_backdrops_loading.nex` d3727cf45ad73d0cb9a024f665866b15, `nodes_of_yesod_enhanced_backdrops_loading.nex` 6eddcc04d11bd01ab8ca6dd4be198256, `nodes_of_yesod.nxb` 7902d37b525ad362d1c06222c859ff44; verified 2026-12-13
- The New Zealand Story (new_zealand_story): `new_zealand_story_sprites.nex` ebd9689c5da3434a40e8700f530a02da, `new_zealand_story_smooth.nex` 6e3aa27c2c1f15eba3169c90d3ca27c1, `new_zealand_story_backdrops.nex` 1c3cbeb9c3dd7b674c8f806d4a023e00, `new_zealand_story_smooth_backdrops.nex` 0c82d07b9f594affed8b858b23dd233b, `new_zealand_story.nxb` 5eb4383041fbd7d896278fe5739b53fa; verified 2026-12-23 (machine-played)
- Beyond the Ice Palace (128K) (beyond_the_ice_palace): `beyond_the_ice_palace_sprites.nex` 54f755bd59ee680e5ed4c7f6060ba177, `beyond_the_ice_palace_sprites_loading.nex` 5b05d5236cac7e451d9a6f59bbc2f609; verified 2026-12-01 (machine-played)
- Pac-Mania (128K) (pac_mania): `pac_mania_sprites.nex` 90ea1da25f0cdf6c8dd5b86bf34f67ae, `pac_mania_enhanced.nex` a131a2abc9617b478d2d23b889fc2bfc; verified 2026-12-02 (machine-played)
- Pentagram (pentagram): `pentagram.nex` 718d6a4fd3ece6df3db60c53434b3415, `pentagram_sprites.nex` 8fa89e9acb35245bd0695ab067a059b7, `pentagram_enhanced.nex` e2b342b349b1cdbfc3bcc28a75683ea5, `pentagram_loading.nex` eccd4ef26576435ed8a29c7da29e86cb, `pentagram_sprites_loading.nex` 795ff97eba947bd9ad3e2a9c976f03cb, `pentagram_enhanced_loading.nex` c69d345bc266693dd0d83eb0fcd9c061; verified 2026-12-02
- Pentagram (pentagram_ed3932d5): `pentagram_ed3932d5.nex` 7624fc2449c58110818159ba123875cd, `pentagram_ed3932d5_sprites.nex` 346b827b13eaee20a49c82208b63b26e, `pentagram_ed3932d5_enhanced.nex` 94a6f7894ff3ee1ee2c041407dc149cd, `pentagram_ed3932d5_loading.nex` f98b6ec5ea5f43c8066ce80e9f6ed0d3, `pentagram_ed3932d5_sprites_loading.nex` 1597c521021029721df2d6941d0f78bf, `pentagram_ed3932d5_enhanced_loading.nex` 6b4e5a2c31dea03b050d432d6cefdd4f; verified never [edition of pentagram]
- Abu Simbel Profanation (abu_simbel): `abu_simbel.nex` 1cb4729ad763c147625bec0a8ce6b14f, `abu_simbel_sprites.nex` 75ed5dbfa892de1188d51bfc9d53e3d6, `abu_simbel_enhanced.nex` 8f8aec94d62cbcf37c7c2e10c803d79a, `abu_simbel_english.nex` 0678b953370ede18d99a326a10b4ee5b, `abu_simbel_english_enhanced.nex` 1661e9c766c7284b6961623caf145ec5; verified 2026-12-01 (machine-played)
- Bubbler (bubbler): `bubbler.nex` bbd7dda43b96377795776c8e6cdf52fd, `bubbler_sprites.nex` 1a4bcd4eaeabd335559e2db20d060452, `bubbler_enhanced.nex` 31be2226ce2867037c792680dbe7a889; verified 2026-12-02
- Martianoids (martianoids): `martianoids.nex` 1c1204e84911a63e37d3b80d2b1d6832, `martianoids_sprites.nex` a222a3dd8b632184998cdee9ed9b041c, `martianoids_enhanced.nex` 73e08730f0216e0a43133157c77abf57; verified 2026-12-02
- Martianoids (martianoids_ed670bd0): `martianoids_ed670bd0.nex` 8960482e1c8f2efe69a50ac5139744de, `martianoids_ed670bd0_sprites.nex` 51053ff05aa9839f5e6941e0e6f360df, `martianoids_ed670bd0_enhanced.nex` 36d9f3468059afbae9f9c4b9250bc49a; verified never [edition of martianoids]
- Martianoids (martianoids_ed77c816): `martianoids_ed77c816.nex` 130fcc1a1be2c08bce567d88a80785bf, `martianoids_ed77c816_sprites.nex` 6e2a29ff404c70b6340234741a4a9f1e, `martianoids_ed77c816_enhanced.nex` 36f45131105be286334bdc49d569edba; verified never [edition of martianoids]
- Cybernoid - The Fighting Machine (cybernoid): `cybernoid.nex` 7c7bd61154709c7c0ac37ef63e59e165, `cybernoid_sprites.nex` c08867f3174b9b8c73cbad5af84d25c7; verified 2026-12-02
- Cybernoid - The Fighting Machine (cybernoid_ed816369): `cybernoid_ed816369.nex` 4e7e2016f173e1ac682b851589f7f37a, `cybernoid_ed816369_sprites.nex` 42e8f515fa04fb84eb49b341ae2b24d2; verified never [edition of cybernoid]
- Cybernoid - The Fighting Machine (cybernoid_edb19e9f): `cybernoid_edb19e9f.nex` 89486f70472b739935b6d1d5912ba660, `cybernoid_edb19e9f_sprites.nex` f11a50aa3e5fc3061acd5e1d2862975a; verified never [edition of cybernoid]
- Underwurlde (underwurlde): `underwurlde.nex` 8b57d05dd0dff7c43d5f461076957237, `underwurlde_sprites.nex` e45d07f5650fc6b718092e611cd5d9e7; verified 2026-12-23
- Knight Lore (knight_lore): `knight_lore.nex` 3d886bf550b0de02cad356748288e315; verified never
- Alien 8 (alien_8): `alien_8.nex` bf107e59d0a9d51820a067b119916a90, `alien_8_enhanced.nex` 185d218f6b0bd77d46ce5e10609ef6dc; verified never
- Alien 8 (alien_8_ed2aae69): `alien_8_ed2aae69.nex` 1c3d8dbdaaa4ed3d5bd8fc982b824fbb, `alien_8_ed2aae69_enhanced.nex` b6bd6bbf8aa0d4cd8c32eba11fbe48f6; verified never [edition of alien_8]
- Alien 8 (alien_8_edec9e75): `alien_8_edec9e75.nex` c2de67e4a43b042c6700d9c55ce15a5e, `alien_8_edec9e75_enhanced.nex` fa1d651e04193644e779225622421fe4; verified never [edition of alien_8]
- Alien 8 (alien_8_ed73048a): `alien_8_ed73048a.nex` 2c2d9e7e24fe22c3745d858dc04e01e7, `alien_8_ed73048a_enhanced.nex` b08f337df94df123d490b49f515ef9d2; verified never [edition of alien_8]
- Alien 8 (alien_8_ed1668bd): `alien_8_ed1668bd.nex` 3c5ae98ca4b68f4a2a337ac21bdc90f8, `alien_8_ed1668bd_enhanced.nex` e543a06b5f6eb5a7fd71ba18b2bdcac2; verified never [edition of alien_8]
- Alien 8 (alien_8_ed4c9ce4): `alien_8_ed4c9ce4.nex` 15fa5fa323a5c25fb08e8636f99f035a, `alien_8_ed4c9ce4_enhanced.nex` 53a48fbb98f9490ded1759167bea3435; verified never [edition of alien_8]
- Alien 8 (alien_8_ed105c16): `alien_8_ed105c16.nex` 6b403586d74d01bd517d33b4af19bd98, `alien_8_ed105c16_enhanced.nex` 35c186c445ac04955d4621a75edbc668; verified never [edition of alien_8]
- Gunfright (gunfright): `gunfright.nex` a0893534af6db797084760dbe867e407, `gunfright_enhanced.nex` 90a75069a4dbec52349c574f101300f6; verified 2026-12-23
- Army Moves (army_moves): `army_moves_sprites.nex` 339146b333d69d2cb4f67c531dd2f4df, `army_moves_sprites_loading.nex` 2c74cfb04153a1228fac583507f8d3e2, `army_moves_painted.nex` e5e277a8b0521da527272427ef2d396d, `army_moves_painted_loading.nex` 7344b10503d29f42fc116bbc5905296e; verified 2026-12-03 (machine-played)
- Army Moves (army_moves_edcf1548): `army_moves_edcf1548_sprites.nex` 7126c65c77882a21a717f5af72e4566a, `army_moves_edcf1548_sprites_loading.nex` 5cd987dac52e279811205acda75e3bff, `army_moves_edcf1548_painted.nex` 748d1937e0494f52f4193c92c9d6a1eb, `army_moves_edcf1548_painted_loading.nex` 3c7c7262896ac3f3f8230e65f4e0ef3f; verified never [edition of army_moves]
- Game Over (game_over): `game_over_sprites.nex` 15eb0de4ef223ad0d0b53ceef5b63f13, `game_over_sprites_loading.nex` 8eef81ec5549d5de1733d47e8f352de5, `game_over_painted.nex` df59fcfb2ee904bf54a30cb9b9d1247e, `game_over_painted_loading.nex` 57dac832a7834f87c4303eefa779e7e7; verified 2026-12-03 (machine-played)
- Game Over (game_over_ed0b9f53): `game_over_ed0b9f53_sprites.nex` 0911d9547e0b55d9b1f640ce6682a38b, `game_over_ed0b9f53_sprites_loading.nex` e2f006f7c689bcdaebd823a5d0f341f3, `game_over_ed0b9f53_painted.nex` 8732e3d026a65955a1dcf2e7b372a91e, `game_over_ed0b9f53_painted_loading.nex` 294a9747b1df65dfc7c2d13a27c2a791; verified never [edition of game_over]
- Chase H.Q. (chase_hq): `chase_hq.nex` 26d072e215166d94b4a1050b9b1afb50, `chase_hq_speed.nex` 440824a836c77a29abbf5690f66265f8, `chase_hq_orig_pace.nex` a6a78043039c4b98bebaaf13e2f1942f; verified never
- Chase H.Q. (chase_hq_ed37e443): `chase_hq.nex` 7af20de37826be1001efb091ac874f19, `chase_hq_speed.nex` fa1ea2bfe8a6ef95835050fa2b4217ee, `chase_hq_orig_pace.nex` db05b9f9cf03c691603f2faa20dbe7e1; verified never [edition of chase_hq]
- Chase H.Q. (chase_hq_edf5e98b): `chase_hq.nex` e2317e83223a33c69fc862ab057bce02, `chase_hq_speed.nex` fa825f574fccdd9f66a34ff7d3ed55a4, `chase_hq_orig_pace.nex` 90d97a0e6227c1b3e156d5ef2e715e1f; verified never [edition of chase_hq]
- Silkworm (silkworm): `silkworm.nex` ebfedb75fe5d04df236e3e28bb0d58c2, `silkworm_loading.nex` 696d4c1811af50f822fdcbd0080602cb, `silkworm_enhanced.nex` 98bb762e2023873e09ef911851135113, `silkworm_enhanced_loading.nex` 366ebf7b0116b32c887f666dd81370a8; verified 2026-12-02 (machine-played)
- Into the Eagle's Nest (into_the_eagles_nest): `into_the_eagles_nest.nex` 9cb2840fd7312db1b793c6014703359d, `into_the_eagles_nest_loading.nex` c042ccfd28323cbdbe1a293b389bd48d, `into_the_eagles_nest_enhanced.nex` 829c1eba9bf1a785cfb407bcb717d688, `into_the_eagles_nest_enhanced_loading.nex` 0f84e47244f250c84cfe4efb202e72f3; verified 2026-12-02 (machine-played)
- Into the Eagle's Nest (into_the_eagles_nest_ed4e98fb): `into_the_eagles_nest_ed4e98fb.nex` 6db709c6286bbdb0fb4f0964b5b93b39, `into_the_eagles_nest_ed4e98fb_loading.nex` 6281d264d2fd6a6e7fb3b0f441c60832, `into_the_eagles_nest_ed4e98fb_enhanced.nex` 7b4c88f86e19b19ad7e37c0de2035600, `into_the_eagles_nest_ed4e98fb_enhanced_loading.nex` 7a1925403630cf6f1e9e980f39d29d79; verified never [edition of into_the_eagles_nest]
- Atom Ant (atom_ant): `atom_ant.nex` b9652c798a834eb130e14f905a7932d1, `atom_ant_loading.nex` 90d513dc30b322aa46b0c49d58179e54, `atom_ant_enhanced.nex` 32ecbdebb2aaa1c17fa5c51b5057b8a4, `atom_ant_enhanced_loading.nex` 9add845f2ed6d7b2237d4f93b8db4646; verified 2026-12-01 (player unconfirmed)
- Ruff and Reddy in the Space Adventure (ruff_and_reddy): `ruff_and_reddy.nex` 5ffde90e442cc5b7c30fbc2271c9ea06, `ruff_and_reddy_loading.nex` 174008d46ed1b4dac423c14d2e25a461, `ruff_and_reddy_enhanced.nex` e8017c93011341ec41acecbf417a949e, `ruff_and_reddy_enhanced_loading.nex` e6b3a2e82407295ad217947b6e1f1e09; verified 2026-12-02 (player unconfirmed)
- Gunrunner (gunrunner): `gunrunner.nex` 91ac6cc6ef836637fd225cae6fb600d7, `gunrunner_loading.nex` 7cb1984f1758022536799ce706d73597, `gunrunner_enhanced.nex` 2b8991079d665f55ebf523e58a781d05, `gunrunner_enhanced_loading.nex` f509de2eb7fff67cbd12d1afb91ec3fe; verified 2026-12-02
- Gunrunner (gunrunner_edfce9a8): `gunrunner_edfce9a8.nex` b550ccfd3d57c16d4bcab35e428865c1, `gunrunner_edfce9a8_loading.nex` c9735d496967a5db7d1c6499a57149d7, `gunrunner_edfce9a8_enhanced.nex` 86348bd66e401784e74b82d90695d892, `gunrunner_edfce9a8_enhanced_loading.nex` dbaccca1cd849ec0ed200e6ac1a351ea; verified never [edition of gunrunner]
- Gunrunner (gunrunner_edd47a6a): `gunrunner_edd47a6a.nex` c960c90a0c5178dcff7ac3e01876af5e, `gunrunner_edd47a6a_loading.nex` eb6adc1d9bb5e176a6733ec35085f957, `gunrunner_edd47a6a_enhanced.nex` 6d734068d8560a61c75400209b8d4083, `gunrunner_edd47a6a_enhanced_loading.nex` fddfe460db266fd10a935e015e75531a; verified never [edition of gunrunner]
- Scooby Doo in the Castle Mystery (scooby_doo): `scooby_doo.nex` 4554d6885e020aad0524671b299a8546, `scooby_doo_loading.nex` d0cc766ed1cf99af5b4764d4b35008c1, `scooby_doo_enhanced.nex` 03425207a4562dc6de85cbee19a2434e, `scooby_doo_enhanced_loading.nex` 66f664b0198e7beef5ec783513ffdbdd; verified 2026-12-02 (player unconfirmed)
- Mad Mix 2 - en el Castillo de los Fantasmas (mad_mix_2): `mad_mix_2_sprites.nex` 259a464a36cf4c68d385d6705d5b9ad0, `mad_mix_2_sprites_loading.nex` 1c1d116585a067ecdaa89c3fc1a38762, `mad_mix_2_enhanced.nex` 532c47182be034001b0e6398efb98352, `mad_mix_2_enhanced_loading.nex` edc192338a25df497455260c684ac46e; verified 2026-12-09 (player unconfirmed)
- Phantis / Game Over 2, part 1 (phantis): `phantis1_sprites.nex` 9bc7be780ee378c9d42bbd18f5e8829a, `phantis1_sprites_loading.nex` f54f7969be2f6aa68930dc165cbfb27a, `phantis1_enhanced.nex` 7b754be4bb97a99bff3429839c526853, `phantis1_enhanced_loading.nex` 873aa581572cd978c3ac7a6fb4947952; verified 2026-12-02 (player unconfirmed)
- Phantis / Game Over 2, part 1 (phantis_ed159e88): `phantis_ed159e88_sprites.nex` 5142672fe3409214346b12c3064a65dd, `phantis_ed159e88_sprites_loading.nex` 57ad2437f00da846a5b366344b28aca0, `phantis_ed159e88_enhanced.nex` 55368c45116920cd3076de44e5e1d752, `phantis_ed159e88_enhanced_loading.nex` cfd45230d89038f9f2c4856938366a12; verified never [edition of phantis]
- Phantis / Game Over 2, part 2 (phantis2): `phantis2_sprites.nex` 684bdadd06394e0409a3ae347335f7e2, `phantis2_sprites_loading.nex` fc07a3048883981f6f620730285ee4b6; verified 2026-11-20 (player unconfirmed)
- Booty (booty): `booty.nex` 91f8b0c6a627bb3f93aa3a06b6f6848a, `booty_loading.nex` 5fa9ab15cd91d6041cc67521cd5cf6c5, `booty_enhanced.nex` 0ffd319cd2693cc607303f71ae376420, `booty_enhanced_loading.nex` 2982ad3b1e4ba850fcb1eeb03975ca29; verified 2026-12-01 (player unconfirmed)
- Flying Shark (flying_shark): `flying_shark_sprites.nex` 62def398462731ce0e858bb73ab909b5; verified 2026-12-02 (machine-played)
- Booty (booty_ed15bcfe): `booty_ed15bcfe.nex` eb5245aa4d0cd34c35fa342b1f39eef7, `booty_ed15bcfe_loading.nex` 462aada858bf114a080acde29fe966b5, `booty_ed15bcfe_enhanced.nex` ab7e2bd54d850e3dd3d39e59b314bc3a, `booty_ed15bcfe_enhanced_loading.nex` bdd9f8bf18277443b138e4a45f41fb67; verified never [edition of booty]
- Booty (booty_ed5f2b22): `booty_ed5f2b22.nex` d5d3721bd52d250a6a210cf009dccca0, `booty_ed5f2b22_loading.nex` cbf76e167094eb1188eed8e4fb711924, `booty_ed5f2b22_enhanced.nex` 41c7f909b485b774ebeb92a4d736a569, `booty_ed5f2b22_enhanced_loading.nex` 328776bdec489e02103eee34277ccf36; verified never [edition of booty]
- Booty (booty_ed89b5a7): `booty_ed89b5a7.nex` 97753aaeff9d401ebd74707a9b8eb61d, `booty_ed89b5a7_loading.nex` e0eb69313b8a790b9e32c6fecd0a5f0f, `booty_ed89b5a7_enhanced.nex` 79a39c91e6c6c5a2beddb54f7ab9c8a3, `booty_ed89b5a7_enhanced_loading.nex` 01b7bcf1c9cde559b1dd9160bf8a5d39; verified never [edition of booty]
- Booty (booty_ed7d3eba): `booty_ed7d3eba.nex` 9ade1b5e80ab1698200cd3439afcd890, `booty_ed7d3eba_loading.nex` ae9d69b1828837039eb4dc1b6fd258fd, `booty_ed7d3eba_enhanced.nex` 34d63cfb03fe45f09e387cc34bb44cfa, `booty_ed7d3eba_enhanced_loading.nex` 8096ed845c59d5fa9e9f6e646ca69bff; verified never [edition of booty]
- Booty (booty_ed4843c1): `booty_ed4843c1.nex` fa6547857502fc5179daf869db655ed0, `booty_ed4843c1_loading.nex` 78a63bf3f6aec79ed96af8e461472b42, `booty_ed4843c1_enhanced.nex` 86e933316af6b4db8d3c797d374dff66, `booty_ed4843c1_enhanced_loading.nex` 5184174c196cea936f9cc10eb9398092; verified never [edition of booty]
- The Official Father Christmas Game (father_christmas): `father_christmas_sprites.nex` 0a9357198747b9db78648c36b8bb25a4; verified 2026-12-02 (machine-played)
- Comando Quatro (comando_quatro): `comando_quatro_sprites.nex` 4c043b47801164617477c423da9b9ff8, `comando_quatro_sprites_loading.nex` 4d5b233a4e42580fd2993ea5089ab1ca; verified 2026-12-02 (machine-played)
- Comando Quatro (comando_quatro_ed92a8f7): `comando_quatro_ed92a8f7_sprites.nex` 3001b048e2325cd42a2afd0dc6597c8a, `comando_quatro_ed92a8f7_sprites_loading.nex` 1ce01da722d0757594bac649661ca242; verified never [edition of comando_quatro]
- Comando Quatro (comando_quatro_ed5708b4): `comando_quatro_ed5708b4_sprites.nex` 6905bd6c2d706adb439859ff7d60f59c, `comando_quatro_ed5708b4_sprites_loading.nex` 312616de2cbc95d8d06f5b00b7e91658; verified never [edition of comando_quatro]
- Head Over Heels (head_over_heels): `head_over_heels.nex` b7ef0e9211c48e54c9d9c44ef229ae8e, `head_over_heels_enhanced.nex` aa5fb0b363c52a00782a27a5a47946e3; verified 2026-12-20 (player unconfirmed)
- Page and the Curse of the Pharaoh (page_pharaoh): `page_pharaoh_sprites.nex` 6763c47a878852bba0020412d170bcc7, `page_pharaoh_sprites_loading.nex` 75b7ae1bdb9038f610c39765283399d0, `page_pharaoh_enhanced.nex` f9f705e610465dcc2f42c99f4de73763, `page_pharaoh_enhanced_loading.nex` fb742cd5b18e72c6dda1a5a46e870642; verified 2026-12-02 (machine-played)
- Jilly's Farm Volume 1 - SokoBAArn! (jillys_farm): `jillys_farm.nex` db45ec7ca0d109dde32c51071122090f, `jillys_farm_loading.nex` 7414c1e97d936421998d89c8bed5e774, `jillys_farm_enhanced.nex` 57dfada5da227093a3adc00b2768a5af, `jillys_farm_enhanced_loading.nex` 04450eafe454c5fb60cf5621c8993355; verified 2026-12-02 (player unconfirmed)
- That Sinking Feeling (that_sinking_feeling): `that_sinking_feeling_sprites.nex` 2f55bcb650e97b1e0c82564abf326360, `that_sinking_feeling_sprites_loading.nex` 98cf0e0113fc6c627a24de26362c3fde, `that_sinking_feeling_painted.nex` cfdb1b6f69e3b5a360b6f6a5698c8e03, `that_sinking_feeling_painted_loading.nex` acbe73d93f616bd3f9bc06e9f8de809d, `that_sinking_feeling_enhanced.nex` b75fd9a8aad1ea6c78b98941a74a59e7, `that_sinking_feeling_enhanced_loading.nex` bff591ca3f3816c0f77b94c5199725d0, `that_sinking_feeling_enhanced_painted.nex` fe912f97f2a122e04238c8aa932f006a, `that_sinking_feeling_enhanced_painted_loading.nex` f65562d5b872fbf7e9f82c46b4ba0962; verified 2026-12-23 (player unconfirmed)
- Movie (movie): `movie.nex` c5c6775ae89e87942fc6e916647af212, `movie_sprites.nex` ca40e11410641189f5dcbd190bb5a2a4, `movie_enhanced.nex` 85639bf0956d54bde4e764fadc1063a3, `movie_sprites_loading.nex` efb645298dd12a25a6ba6f320e7ff902, `movie_enhanced_loading.nex` 58ba78940b60c9e23cda63dbbda136fb; verified 2026-12-02
- Bruce Lee (bruce_lee): `bruce_lee.nex` 7906d5691b504f78c040a28ef6690437, `bruce_lee_sprites.nex` 1b9e3d4474d480877908817e651cc006, `bruce_lee_enhanced.nex` 45d870293a6c0b3fb4feb682c27242de, `bruce_lee_sprites_loading.nex` a1fedc58046f2e6c2bbf405e75ae7528, `bruce_lee_enhanced_loading.nex` d3fcb6b84ac571b605e770a9a5418567; verified 2026-12-02
- Highway Encounter (highway_encounter): `highway_encounter.nex` 6756618c9be463425332270e5692ee0f, `highway_encounter_sprites.nex` d87bf6c4b7d2d5a7ab9c476c662975d5, `highway_encounter_enhanced.nex` 120660f84965bfedc4d9c55df33a7bc7, `highway_encounter_sprites_loading.nex` d67f82c483459c4c10b94b4d7730cea0, `highway_encounter_enhanced_loading.nex` fccadbf8626aed9c9c92778f84a3a2ec; verified 2026-12-02
- Exolon (exolon): `exolon.nex` 275e4063049d4082b4119d1cc31a8f24, `exolon_sprites.nex` abb910dca2ce9e420afc144f2ee1e9cd, `exolon_enhanced.nex` 1f83bf6a30f46a97204bf5c31a4387ad, `exolon_sprites_loading.nex` 713c95ea8401971fe9b920c6c6e78806, `exolon_enhanced_loading.nex` 44a493bee436466df172fa952dce0fbc; verified 2026-12-25 (player unconfirmed)
- 3D Stock Car Championship (3d_stock_car_championship): `3d_stock_car_championship.nex` 1e5d9d12cce23a4dac0e146576f2a2d9, `3d_stock_car_championship_sprites.nex` 9311098c33f4f290f2d8c7243c0df18e; verified 2026-12-19 (machine-played)
- Gauntlet (gauntlet): `gauntlet_p1.nex` 24d0b7b932ccfef4119beb8d686d5283, `gauntlet_p1_sprites.nex` f53ba7424f6366cab9898b733fa0a77c, `gauntlet_p1_steady.nex` c435d2d12f7b3a3ca1e3fa8d6fcff4ff; verified 2026-12-02
- The Arc of Yesod (arc_of_yesod): `arc_of_yesod.nex` cf3ad5b7ab250bd9e0400febd046990c, `arc_of_yesod_sprites.nex` 409421e631796f8c5d4c250103abb22f, `arc_of_yesod_enhanced.nex` fd94d49792885b3d23b06889b039f479, `arc_of_yesod_sprites_loading.nex` 71f9d93964c723c65568a8b2a2559d67, `arc_of_yesod_enhanced_loading.nex` bfa951c58d234fdc36335c9bb56523d8; verified 2026-12-01
- Gauntlet (gauntlet_tape): `gauntlet_start_sprites.nex` 9a2f2559f3ef7f238600272796818bd6, `gauntlet_start_steady.nex` 2703cb61eab5d70eebfe1d8b692b579c, `gauntlet_start_painted.nex` 699d9c57edbda959074164d23e22d33c, `gauntlet_start_steady_painted.nex` 5cfb1eb624f35ef6c591b45a16da02dc; verified 2026-12-23
- Heartland (heartland): `heartland.nex` 62ee38aed9832c67c07dd3b4e088db2e, `heartland_sprites.nex` f3a67794cef7cdbd4cc7441b0b1c6376, `heartland_enhanced.nex` 7cd85c634b19d1ec0f713e2d55081e4d; verified 2026-12-21
- Heartland (heartland_ed7758a2): `heartland_ed7758a2.nex` 5e30ab7e60113fa550baaf3e07f20ff3, `heartland_ed7758a2_sprites.nex` 4f722d3d0f7d89190234c8b8601cc0b4, `heartland_ed7758a2_enhanced.nex` d7ebdf20843026b735a08fe14838531c; verified never [edition of heartland]
- Cisco Heat (cisco_heat): `cisco_heat.nex` 0319b44327eebba269c88f9de9954385, `cisco_heat_orig_pace.nex` 95421e2f3ce3534be441a24d07e1f2d5; verified 2026-12-02
- The Simpsons: Bart vs. the Space Mutants (simpsons_l1): `simpsons_l1.nex` 550b5e66e48fea5b86e244400680e146, `simpsons_l1_sprites.nex` 2ca0c918cccacc4de78ced515164f6ff, `simpsons_l1_enhanced.nex` fee0540c463a383b7af513cc6ab5c15d; verified 2026-12-02
- Stormbringer (128K) (stormbringer): `stormbringer.nex` 74f64c674eda981e940da907018aa9b2, `stormbringer_sprites.nex` 7cc084bdf3aef293d7b85926fda3cf19; verified 2026-12-02 (machine-played)
- Stormbringer (128K) (stormbringer_ed8b8b53): `stormbringer_ed8b8b53.nex` 92cd45eb09f65e88973c42313028c228, `stormbringer_ed8b8b53_sprites.nex` ba6d7e766928a59c7d1cdcbac55fdad8; verified never [edition of stormbringer]
- The Simpsons: Bart vs. the Space Mutants (simpsons_l2): `simpsons_l2.nex` b3a0365e78f6ac5d9b03240b0245646f, `simpsons_l2_sprites.nex` 3479fe6f18c92c31ec8586c8493787f9, `simpsons_l2_enhanced.nex` 27db6520e93230788b7ff1d5bc3f430d; verified 2026-12-02
- The Simpsons: Bart vs. the Space Mutants (simpsons_l3): `simpsons_l3.nex` b126213428643bd14d968451e33c01df, `simpsons_l3_sprites.nex` 0fd724c79f63ebfdeaff2bba6624de9e, `simpsons_l3_enhanced.nex` 0bb06480bdda67a094328ea483b39db7; verified 2026-12-02
- The Simpsons: Bart vs. the Space Mutants (simpsons_l4): `simpsons_l4.nex` 0ead1c229f029f4a3233b557665f4787, `simpsons_l4_sprites.nex` 6e0a23e9ea0a3a722f19f9c28da38256, `simpsons_l4_enhanced.nex` dff5e185e031e6b0742de631e1f77dbf; verified 2026-12-02
- The Simpsons: Bart vs. the Space Mutants (simpsons_l5): `simpsons_l5.nex` 10d969b7422baa73a56d6ca966d5ab1a, `simpsons_l5_sprites.nex` bd94f22adc91666f0f246aa59d6dd14e, `simpsons_l5_enhanced.nex` 05a6527d7607b730667358be7fd2fea5; verified 2026-12-02
- Olli and Lissa: The Ghost of Shilmoore Castle (olli_and_lissa): `olli_and_lissa.nex` cc6e717b9aa35e6d08d5a772bd5c7310, `olli_and_lissa_sprites.nex` 76d0bbf64039237d7270eb181f7c4919, `olli_and_lissa_enhanced.nex` 75c66a0ddedf6c218b5d55cde3bc51a0; verified 2026-12-02
- Olli and Lissa III: The Candlelight Adventure (olli_and_lissa_3): `olli_and_lissa_3.nex` bed57f9136b944c575ab52f9f6f8c525, `olli_and_lissa_3_sprites.nex` a536ceb5a6e77b0fcb1b52ec3deddfaf, `olli_and_lissa_3_enhanced.nex` d529d4139e9adbb4a105369533575e9f; verified 2026-12-02 (machine-played)
- Olli and Lissa III: The Candlelight Adventure (olli_and_lissa_3_edae51d9): `olli_and_lissa_3_edae51d9.nex` 0874e6f7b99169636ff45712446e22f9, `olli_and_lissa_3_edae51d9_sprites.nex` 218557c90c8d85916a0f2ba9a8c00634, `olli_and_lissa_3_edae51d9_enhanced.nex` 71891515a0c57a4affd75afdcbbba799; verified never [edition of olli_and_lissa_3]
- Olli and Lissa II: Halloween (olli_and_lissa_2): `olli_and_lissa_2.nex` 2713f076427d909706660b204c27e1a1, `olli_and_lissa_2_sprites.nex` 5b710e071b0623cab32e48c8966863f2, `olli_and_lissa_2_enhanced.nex` ae8c4eaa53adf3286c768cc78e4c3347; verified 2026-12-02
- Olli and Lissa II: Halloween (olli_and_lissa_2_edeee72f): `olli_and_lissa_2_edeee72f.nex` 408700e5abc78122e1509a5a600e89e4, `olli_and_lissa_2_edeee72f_sprites.nex` 03e4c606a99e642265bd79d1079db533, `olli_and_lissa_2_edeee72f_enhanced.nex` 1a38b00f19a91705aabfd5eb2aa3f960; verified never [edition of olli_and_lissa_2]
- Pssst (pssst): `pssst.nex` acb40bf686174fcfc9ae2b68375faf2d, `pssst_sprites.nex` 275dcd59c5d7fc9563913619f2f117f2, `pssst_enhanced.nex` 1a45b565ee8eb3e56b98be2e171fd0f0; verified 2026-12-02 (machine-played)
- Pssst (pssst_ed9fe5c9): `pssst_ed9fe5c9.nex` 5e4f78ca592145ae24a86a471bb12940, `pssst_ed9fe5c9_sprites.nex` 454bc842798c0f7d0f238c8ed843e8be, `pssst_ed9fe5c9_enhanced.nex` 02ab99b26e822a8da94815ab0b9a2a3a; verified never [edition of pssst]
- Cookie (cookie): `cookie.nex` f79626650e54545a5818fd0067e33ee5, `cookie_sprites.nex` 350767afe81d88de4126c88db1e5d7df, `cookie_enhanced.nex` cd1ec11109c2fd8833178d33527310a7; verified 2026-12-02 (machine-played)
- Cookie (cookie_ed427bc0): `cookie_ed427bc0.nex` 4b07aacb923cf0bcdc79359018c0bb24, `cookie_ed427bc0_sprites.nex` f6fb74ef86e2c9835cb97d4f43faec7f, `cookie_ed427bc0_enhanced.nex` 5f54b84ab114d19a2cffe56abc95e0a4; verified never [edition of cookie]
- Cookie (cookie_edaacb4d): `cookie_edaacb4d.nex` 03b8e56dc86429efb89576156cd38866, `cookie_edaacb4d_sprites.nex` bf10d7b3aebfb62606fd860502ca19da, `cookie_edaacb4d_enhanced.nex` 1b0d7709e196cd237a262b1120e365d9; verified never [edition of cookie]
- Cookie (cookie_ede08b3d): `cookie_ede08b3d.nex` b51588cf5cec2b1d296e57e143a21a8d, `cookie_ede08b3d_sprites.nex` d090d95a78ab20b1807f7edf2d903d53, `cookie_ede08b3d_enhanced.nex` b1ed5ed8dfdf0ac1a26a29d8e817b7e1; verified never [edition of cookie]
- Cookie (cookie_ed5cb948): `cookie_ed5cb948.nex` 7c5cdaa9f849d4017dc515eb42d77c29, `cookie_ed5cb948_sprites.nex` cf931955dce57d5b4c1313a7827de048, `cookie_ed5cb948_enhanced.nex` 6e9fe4570dea7b075f792e67022930bd; verified never [edition of cookie]
- Tranz Am (tranz_am): `tranz_am.nex` 5b7ed517c752b2899bddd6539aaedfc9, `tranz_am_sprites.nex` 62b76f0325fec6055b068f57434bf602, `tranz_am_enhanced.nex` 2d9e69880cf7a8c9a8a8fc27303bc0b3; verified 2026-12-23 (machine-played)
- Tranz Am (tranz_am_ed762ef9): `tranz_am_ed762ef9.nex` 4cbbc2578b244e34af6d81983b92b9a2, `tranz_am_ed762ef9_sprites.nex` 5f34d52c0c38547c2849c6b9b4e85ad1, `tranz_am_ed762ef9_enhanced.nex` 61f2c45245a8c0c0752197ae706ad4be; verified never [edition of tranz_am]
- R-Type (r_type): `r_type_sprites.nex` 39d465e4b07f6fabfb0883f85113134c, `r_type_sprites_loading.nex` c27d07021cd44d4db8e99120fb10ce0f, `r_type_tape_sprites.nex` 40dc062372212dabac037ed290e22d45, `r_type_tape_sprites_loading.nex` 299c60937714682b66302e47ba855f09, `r_type_tape_start.z80` e9642d1a06747f8398481b0b2dfffc1c; verified 2026-12-10
- Winter Sports (winter_sports): `winter_sports.nex` 518144ff82bc534b5fa33a7df8d49176, `winter_sports_sprites.nex` dc0711f0a74c3e3025059010c99b0d5d; verified 2026-12-03 (machine-played)
- Monty is Innocent (monty_is_innocent): `monty_is_innocent.nex` 673011349213f7feceff3f528bf9b4ea, `monty_is_innocent_sprites.nex` a776f3429f34364eb7263a1cde03b1c8; verified 2026-12-19
- Monty is Innocent (monty_is_innocent_edadfc6e): `monty_is_innocent_edadfc6e.nex` a34e77cdf32fac0e0ad5bc7774fcb9cb, `monty_is_innocent_edadfc6e_sprites.nex` c5282d423b8116772b2687f7338d97a7; verified never [edition of monty_is_innocent]
- Finders Keepers (finders_keepers): `finders_keepers.nex` b434bc905a813514567d3cbd38dbe670, `finders_keepers_sprites.nex` 6fb74817fa2c3c3263bdce1db6e82823; verified 2026-12-25 (machine-played)
- Finders Keepers (finders_keepers_ed312117): `finders_keepers_ed312117.nex` fe006e6033625f8a63e13a11a526f305, `finders_keepers_ed312117_sprites.nex` cdd204f7ad1d780992cbffc8a15c58ab; verified never [edition of finders_keepers]
- Finders Keepers (finders_keepers_ed461b09): `finders_keepers_ed461b09.nex` 177944f8fbedfc0ab7a91d3ea5f6b7d1, `finders_keepers_ed461b09_sprites.nex` 327b363e639870bda819199bd45122fa; verified never [edition of finders_keepers]
- Monty on the Run (monty_on_the_run): `monty_on_the_run.nex` 86c30493dbd683b5076dfa43098180bb, `monty_on_the_run_sprites.nex` bce409a337fd87c156ea6be355f97e0f; verified 2026-12-03
- Monty on the Run (monty_on_the_run_ed4261a8): `monty_on_the_run_ed4261a8.nex` fec2ad717a667d19bc1104f714787a0a, `monty_on_the_run_ed4261a8_sprites.nex` bd5f3c6492c9d275d9fcc9b5e1a818bd; verified never [edition of monty_on_the_run]
- Monty on the Run (monty_on_the_run_eddd8b01): `monty_on_the_run_eddd8b01.nex` 81421777d06043426b6f58fb3f740181, `monty_on_the_run_eddd8b01_sprites.nex` 0a504f5a2b8065fff513ea1f609338b6; verified never [edition of monty_on_the_run]
- Auf Wiedersehen Monty (auf_wiedersehen_monty): `auf_wiedersehen_monty.nex` a29cf9b873dec7c71238c90004b8df9c, `auf_wiedersehen_monty_sprites.nex` ad20fe1d69ccc920798b6c1dc5ba89d9; verified 2026-12-02
- Auf Wiedersehen Monty (auf_wiedersehen_monty_edfe2564): `auf_wiedersehen_monty_edfe2564.nex` 7abfb57634420c5867bc8b3b724c8f88, `auf_wiedersehen_monty_edfe2564_sprites.nex` aa49cd308865d3439cd19e497f4ee877; verified never [edition of auf_wiedersehen_monty]
- Elite (elite): `elite.nex` e611573d6c45159be56936fc09dfd84d, `elite_sprites.nex` 93c35409631f7682e8e505dcd0284139; verified 2026-12-02
- Hard Drivin' (hard_drivin): `hard_drivin.nex` d74f75e6995eb0f54eaec2122a5164d0, `hard_drivin_smooth.nex` e78f5999a362dcf7b3b3ef88bb05c3f4, `hard_drivin_steps.nex` 51cdf7660045acd366642db189cdc528, `hard_drivin_steps_loading.nex` 4fe6cbe2446f444946db35245b1e581b, `hard_drivin_smooth_loading.nex` f1e39222cf7c0ed3921f2e5c813d8f62; verified 2026-12-19 (player unconfirmed)
- Hard Drivin' (hard_drivin_edb67660): `hard_drivin_edb67660.nex` 19993cc673abc6f5ea6116c088a9b2a9, `hard_drivin_edb67660_smooth.nex` f26f476a466f7928b8c0377f6f6b98f9, `hard_drivin_edb67660_steps.nex` f1378953f7b0628a3edebd6ba6b2f3e1, `hard_drivin_edb67660_steps_loading.nex` 1c227451738ec9138f75efd5576097ed, `hard_drivin_edb67660_smooth_loading.nex` d17399f54f547e4732e52023c1500b8b; verified never [edition of hard_drivin]
- Hard Drivin' (hard_drivin_ed7e98f7): `hard_drivin_ed7e98f7.nex` 16808458de05026f618eb6041fd5a3e6, `hard_drivin_ed7e98f7_smooth.nex` 5efd6d3dc23501d3fb31c158835f708a, `hard_drivin_ed7e98f7_steps.nex` 135ac7d8d06db3d0dfc1f176fc3f0a2b, `hard_drivin_ed7e98f7_steps_loading.nex` 906079586bd7982010bcfa65f3884149, `hard_drivin_ed7e98f7_smooth_loading.nex` 9e87cc4baff57e5f24be87d11611f3b3; verified never [edition of hard_drivin]
- Elite (standard Firebird release) (elite_std): `elite_std.nex` 4b3cbe16f9839c4746e04f92f1ecbf7e; verified 2026-11-29
- Jack the Nipper (jack_the_nipper): `jack_the_nipper.nex` e16cf411e852104abab355c4757ed0f5, `jack_the_nipper_sprites.nex` dfee03ae40053a4dcaced7e2b762d3b9, `jack_the_nipper_enhanced.nex` 645fdaf327d95fc2b7591ef99af5d423; verified 2026-11-28
- Jack the Nipper II - In Coconut Capers (jack_the_nipper_2): `jack_the_nipper_2.nex` e63f00da62e1ac853765bf7825f2241a, `jack_the_nipper_2_sprites.nex` 24d8b204ec3948616bd372dbc2e497f2, `jack_the_nipper_2_enhanced.nex` bc99c10512829195519e0179f19847bb; verified 2026-12-02
- Alien Highway (alien_highway): `alien_highway.nex` 5e81768e428adca7fedd571d184e5ee9, `alien_highway_sprites.nex` 4169efbd290b4c136b4023d46ffb68b4; verified 2026-11-28
- Batman (batman): `Batman.nex` 0d606cdd8fddf6d61e7bc5add1c6d0cf, `Batman_loading.nex` b09d9c7fa45c4a25df8102c73dbbc780, `Batman_enhanced.nex` 3608b680e7dd95453e2734b2b3337377, `Batman_enhanced_loading.nex` 3382e888d7047f2d31927cdf80e69256; verified 2026-11-29
- Comando Tracer (comando_tracer): `Comando Tracer (1989)(Dinamic Software)(es).nex` ef30f4332766ee0f515b8cf6ad171587, `Comando Tracer (1989)(Dinamic Software)(es)_sprites.nex` a70ebf33d22b2f2d7708c130a0cea65b, `Comando Tracer (1989)(Dinamic Software)(es)_sprites_loading.nex` 6b8d30a7c56e602c18098876e97b9a6a; verified 2026-11-29
- Cyberun (cyberun): `cyberun_trainer_baseline.nex` a96f34ce8f491dee4f27e9e12cf721f5; verified never (no automated rebuild yet)
- Darkman (darkman): `darkman_memory_loader.nex` d17768d88cd5f9cd42d7c1cce8f0746a, `darkman_sprites.nex` 0d4551ac45a87e34fcda0a17f8c02ebd; verified 2026-12-23
- Double Dragon (double_dragon): `double_dragon_start.nex` 34cba67385395864db8818e020f18d97, `double_dragon_start_sprites.nex` db4bc831a4bf171efbf59ba1801775f7; verified 2026-11-28
- Fairlight (fairlight): `fairlight.nex` 53c1d2e831f9901cc057941cce989909, `fairlight_colour.nex` 07b0a4ad792807e4cbec606e7de2d41b; verified 2026-12-02
- Firelord (firelord): `Firelord trainer diagnostic.nxc` e285cd0ca4a1e96fee069fc33af507ca, `Firelord actor diagnostic.nxc` f52a84f82b4e2a8b5620484050a9ce7f, `firelord-actors.nex` f5ee0065c8a4d7f0337977a57f64e45b; verified never (no automated rebuild yet)
- The Great Escape (great_escape): `great_escape.nex` 326a79986f348693816f6a7d6b6bf535, `great_escape_enhanced.nex` cf5a145118186b702f6b56b76e696e6c, `great_escape_enhanced_loading.nex` b0a2eb65b2196d81ab26704b7558fb5c, `great_escape_sprites.nex` ee15439f43bc1cbbe2b87a3ca8856487, `great_escape_sprites_loading.nex` 3afab68205cb2cf33f9034889ed5d516, `great_escape_cpu.nex` 6d59598f8664a8256978bd2cac6497b8, `great_escape_cpu_enhanced.nex` 0e00340b42de04b2241276b4fcc36cc3, `great_escape_cpu_enhanced_loading.nex` 2625dae7297a996c26d49285c6f34fb9, `great_escape_cpu_loading.nex` 9400b357cd6454f94f47a3cc03311d8b, `great_escape_mcqueen.nex` 8681d7ef8491c8a5c71b17ea89f88a31, `great_escape_mcqueen_enhanced.nex` 23981f529b0a4e6ca57ce359c203a868, `great_escape_mcqueen_enhanced_loading.nex` cd20b24059632b6900aa296f71f293a5, `great_escape_mcqueen_loading.nex` 72dd767a771dcd33690555b63f7f3fe2; verified 2026-12-02
- Heartbroken (heartbroken): `heartbroken.nex` 7edf42d593bfdfab3f93c2939570314b, `heartbroken_sprites.nex` f205cc013390f38571ab188dcef8a70e; verified 2026-11-28
- Kosmos (kosmos): `Kosmos (1989)(Atlantis Software)_sprites.nex` 7542545a4ea6bfe4c9b0ca9ea9bd0cfc; verified 2026-11-30
- Moley Christmas (moley_christmas): `Moley Christmas (1987)(Gremlin Graphics Software - Your Sinclair).nex` ef9cbf7fca2de1b4c142ad34e7b5bf5a, `Moley Christmas (1987)(Gremlin Graphics Software - Your Sinclair)_sprites.nex` d9d24db1042374a3647a28c55a787774, `Moley Christmas (1987)(Gremlin Graphics Software - Your Sinclair)_sprites_loading.nex` b58e8005fbfd2ea5ce4af169cf90e32e; verified 2026-12-02
- North Star (north_star): `north_star.nex` a0c2e0d9be915208303046c30d80ed43, `north_star_sprites.nex` cdbec73ced1545d678d849a508bdbf35, `north_star_sprites_loading.nex` 650eddff57431785a87e4d6bfb04eb2d; verified 2026-11-28
- Platoon (platoon): `Platoon (1988)(Ocean)[128K].nex` 523797210501fa9df4aa4cbf2a8e8a6a, `Platoon (1988)(Ocean)[128K]_sprites.nex` f2e09372c0ccf0aa8f877984fcfbbb4f, `Platoon (1988)(Ocean)[128K]_sprites_loading.nex` c8b6d67cf7f32b4c68d51856dc0675dc, `Platoon (1988)(Ocean)[128K]_enhanced.nex` d72d14c16578c33d7790a497c324629f, `Platoon (1988)(Ocean)[128K]_enhanced_loading.nex` b023bd5332126a2149791568eb1ee5bf; verified 2026-12-10
- Road Runner and Wile E. Coyote (128K) (road_runner): `rzx-start-128.nex` 0b1500112af17ef8c1bc490cdde1bff2, `rzx-start-128_sprites.nex` 41946de3d125e1ebc1f817383a1a1565, `rzx-start-128_enhanced.nex` f95a28a825ccabc9ce5894781f7c1065; verified 2026-12-23
- The Simpsons: Bart vs. the Space Mutants (simpsons_single): `simpsons_sprites.nex` 87610d5d4efdf50a309c864a2a5f8b60, `simpsons_enhanced.nex` 7bfed266ccafdc1296cd3508445c2bd5; verified 2026-12-03
- Space Harrier (space_harrier): ; verified never (no automated rebuild yet)
- Trantor - The Last Stormtrooper (trantor): `Trantor - The Last Stormtrooper (1987)(Go!).nex` 5a595a3c7a952cf255cec0dbc04e3eaa, `Trantor - The Last Stormtrooper (1987)(Go!)_sprites.nex` c012477004ecd176dd3f8e3616e0dfa6, `Trantor - The Last Stormtrooper (1987)(Go!)_sprites_loading.nex` ef270e801843d826eac56bf41afbc7d8; verified 2026-11-28
- Wanted! Monty Mole (wanted_monty_mole): `wanted_monty_mole.nex` 0d8d704da79d5220664fa54ff19cc1b4, `wanted_monty_mole_sprites.nex` 1a6a8825cf7827625656a70cbc68a521; verified 2026-12-21
- Heartbroken (heartbroken_ed4e9c61): `heartbroken_ed4e9c61.nex` 083c5a56299554f0951e9cada19fa8ce, `heartbroken_ed4e9c61_sprites.nex` 245d02e5f7be4247daf9a6ef6c9eeaf6; verified never [edition of heartbroken]
- Heartbroken (heartbroken_edf40c53): `heartbroken_edf40c53.nex` 951c6b38fdbff2351e8f9444be37b780, `heartbroken_edf40c53_sprites.nex` 0b5a888b99ecc8ef22cc2ecccf7cd6ae; verified never [edition of heartbroken]
- Heartbroken (heartbroken_edf343f7): `heartbroken_edf343f7.nex` 76bf8c5cc5bb8978afdef82e98ca44ad, `heartbroken_edf343f7_sprites.nex` e3a188c3ee8af3fc4460c5e9c6862b8c; verified never [edition of heartbroken]
- Heartbroken (heartbroken_eddffdc9): `heartbroken_eddffdc9.nex` 130fa09c7b9419d7867386b543775efe, `heartbroken_eddffdc9_sprites.nex` ff14ed6d21ce677a383f014e0b7bf3c0; verified never [edition of heartbroken]
- North Star (north_star_ed1f8f89): `north_star_ed1f8f89.nex` 383107c1a5fde0d38522bc9877622d84, `north_star_ed1f8f89_sprites.nex` b4db66c6098bbc85ccd897fb2be96892, `north_star_ed1f8f89_sprites_loading.nex` 3e01020bb2ac59d5257e01fd49d03df3; verified never [edition of north_star]
- Wanted! Monty Mole (wanted_monty_mole_ed6ab6aa): `wanted_monty_mole_ed6ab6aa.nex` 1809948e9e2f99159f4cf6f248f33599, `wanted_monty_mole_ed6ab6aa_sprites.nex` ad1b52828bc68cdbeb7c622ebc80de7f; verified never [edition of wanted_monty_mole]
- Wanted! Monty Mole (wanted_monty_mole_edc5a70b): `wanted_monty_mole_edc5a70b.nex` 1658a91e8b3ef248fd405076c46adc16, `wanted_monty_mole_edc5a70b_sprites.nex` 5e1410ca348cc999de03548af20ca7d2; verified never [edition of wanted_monty_mole]
- Platoon (platoon_ed12b2b9): `platoon_ed12b2b9.nex` d648fa40ea62895ea46c1f34ff5ee05c, `platoon_ed12b2b9_sprites.nex` ae2cdddc9725232cbdbeac84355ee555, `platoon_ed12b2b9_sprites_loading.nex` 5dfb0bee41b42591dfde624f70bc97ec, `platoon_ed12b2b9_enhanced.nex` c45dc935935beb8eefbc0e8a881a96d1, `platoon_ed12b2b9_enhanced_loading.nex` 25712aea871e25351599142c2ffd6f26; verified never [edition of platoon]
- Platoon (platoon_ed16b769): `platoon_ed16b769.nex` 53e4d8607564e00e57514334b5c3f37d, `platoon_ed16b769_sprites.nex` 32859710516e085f00992600dd77eb73, `platoon_ed16b769_sprites_loading.nex` a580af739d3e04594412baec96c55dfe, `platoon_ed16b769_enhanced.nex` a3f357d9a1d6deec8677fd4c77029980, `platoon_ed16b769_enhanced_loading.nex` d2ba6ab1763abb9c4eec2ce3520b22b5; verified never [edition of platoon]
- BraveStarr (bravestarr): `BraveStarr (1987)(Go!)[128K].nex` 501885aeb33805e4ad66ec9b77cd38da, `BraveStarr (1987)(Go!)[128K]_sprites.nex` be574f299977ab6a30192e916d35136b; verified 2026-11-28
- Hysteria (hysteria): `hysteria.nex` b436dd5cdfd05500ea312e5da0c11274, `hysteria_sprites.nex` 95bfbe00f6a82664408a1108d7cd147e, `hysteria_sprites_loading.nex` c5a8e65cc1a7a4f47d7f6cc9538ffee3, `hysteria_enhanced.nex` f9e1dd30bbd5dfbb3f174928f3e9c025, `hysteria_enhanced_loading.nex` d0adb0b5d3cd2505f70d40ef4e4e82ff; verified 2026-11-30
- Rick Dangerous (rick_dangerous): `rick_dangerous.nex` dbad3abc75a5233b899fd30497c64e4c, `rick_dangerous_sprites.nex` cf99af97db20885a95922fa8c02570a6, `rick_dangerous_enhanced.nex` c17182c907fb7f7451ca08adffbb547f; verified 2026-11-30
- Turrican II - The Final Fight (turrican_2): `turrican_2_start_sprites.nex` c23c413f66f145fe0716639534f5a04d, `turrican_2_start.nex` 258962977f154ddc803ddebfda811220, `turrican_2_start_default.nex` 967242018809fca89e81de087e1c28af, `turrican_2_start_steady.nex` 571f9199fb75b3a208df558121405bc8, `turrican_2_start_enhanced.nex` dec66944a8692363cad0aa08ec2c388a, `turrican_2_start_enhanced_check.nex` 197c9a8bd2c44d7a4de0f3045e126d45, `turrican_2_start_music.nex` def9bb37e08ab064d224663e9831f816, `turrican_2_start_music_check.nex` 1bfe02225a8d21052707fa2788b2a4f2; verified 2026-11-30
- Yie Ar Kung-Fu (128K) (yie_ar_kung_fu): `yie_ar_kung_fu.nex` fa391314578494bfd3ec58e784cc8489, `yie_ar_kung_fu_sprites.nex` 83c9e01092307ed7343308eb6739f77e, `yie_ar_kung_fu_enhanced.nex` 212af048fafff2f22a2fd7e575e60b0a, `yie_ar_kung_fu_sprites_loading.nex` caf9dbe04f6d33f956f0e2746bd00d71, `yie_ar_kung_fu_enhanced_loading.nex` de25e935b3c41fa284847996a6773563; verified 2026-12-09 (machine-played)
- Yie Ar Kung-Fu (128K) (yie_ar_kung_fu_ed241926): `yie_ar_kung_fu_ed241926.nex` 6d5586a16b8b34c2450114a0de075ee8, `yie_ar_kung_fu_ed241926_sprites.nex` ea477b03024c6bc688e5182883ade37e, `yie_ar_kung_fu_ed241926_enhanced.nex` a8675624298f925ffe1b4f32a78c294d, `yie_ar_kung_fu_ed241926_sprites_loading.nex` 56cb2164f2fdccb010bea86290a4d6c1, `yie_ar_kung_fu_ed241926_enhanced_loading.nex` 242ed72067898ba3d1a4c6b2fba2b988; verified never [edition of yie_ar_kung_fu]
- Cabal (cabal): `Cabal (1988)(Ocean)[128K].nex` 12002c3743a4637350f6cda2bcdaba20, `Cabal (1988)(Ocean)[128K]_sprites.nex` d4740a396f58db366d358833d3d0738c, `Cabal (1988)(Ocean)[128K]_sprites_loading.nex` 61d34110ff8426f76c9ba9bf709002ef, `Cabal (1988)(Ocean)[128K]_enhanced.nex` dcf1e37ab7a5ada8b1e67ef5b61d501b, `Cabal (1988)(Ocean)[128K]_enhanced_loading.nex` cce2a4cc0ce2e660d80a175ee7ea1ef1; verified 2026-11-30
- Dynamite Dan II (dynamite_dan_2): `dynamite_dan_2.nex` bd2f61c4cb9afa242807c1db5c6f3ab1, `dynamite_dan_2_sprites.nex` 970de29cb522cc0f003d2002f24ef766, `dynamite_dan_2_enhanced.nex` 84bdbe4da4da49da248aa76cd670a1eb; verified 2026-12-03
- Impossamole (impossamole): `impossamole-tape-entry.nex` 6efa5ef1570236a18b16e36b1ce6d000, `impossamole-tape-entry_sprites.nex` 5f705c8398ed2c168792661d1b4edf21; verified 2026-12-02
- Rick Dangerous 2 (rick_dangerous_2): `rick_dangerous_2.nex` ec9e41fd3bc47d8adb62816261acdf76, `rick_dangerous_2_sprites.nex` 8b05f13d28238ba4131551de0d67adec, `rick_dangerous_2_enhanced.nex` 132f715d8eb5b37ba24824a7415bb6fc; verified 2026-11-30
- Dynamite Dan II (dynamite_dan_2_edecfbbe): `dynamite_dan_2_edecfbbe.nex` 9a316fdf4595a5dd96cf8bbaadcb2063, `dynamite_dan_2_edecfbbe_sprites.nex` 21e67e84f0d5fa360848a2e77bae3aa3, `dynamite_dan_2_edecfbbe_enhanced.nex` 811c46b4765b47da50a0e91a431d1ab5; verified never [edition of dynamite_dan_2]
- Dynamite Dan II (dynamite_dan_2_edd61800): `dynamite_dan_2_edd61800.nex` fbc40d5a324eaeac9c52086b9664f284, `dynamite_dan_2_edd61800_sprites.nex` 097036915bd7d7fe3f348692838a3c86, `dynamite_dan_2_edd61800_enhanced.nex` 6288605819c2a22e1793c1e4f48ac747; verified never [edition of dynamite_dan_2]
- Dynamite Dan II (dynamite_dan_2_ed015197): `dynamite_dan_2_ed015197.nex` 8721f507ca9d020e2d2addc56f1b53ad, `dynamite_dan_2_ed015197_sprites.nex` 94d873904e805b9e46a3ff2327266791, `dynamite_dan_2_ed015197_enhanced.nex` f08b789f31273e9ea3267e7b2c8c0c92; verified never [edition of dynamite_dan_2]
- Match Day II (match_day_2): `match_day_2.nex` 18789c671a998d3c79ce652269f18a59, `match_day_2_sprites.nex` 2feebffefc0f0b298d4055471a910806; verified 2026-12-02 (player unconfirmed)
- Match Day II (match_day_2_ed5d92f9): `match_day_2_ed5d92f9.nex` 5c4dca214246b1e4b57f90b00e4a5d6e, `match_day_2_ed5d92f9_sprites.nex` d69085db78392e7a74a03dd7072ed27e; verified never [edition of match_day_2]
- Seymour Goes to Hollywood (seymour): `seymour.nex` dc400aaecacf33b96273cc57603c2e95, `seymour_sprites.nex` 07f9c080b5fbce7d2e4a85f4d1f21148, `seymour_sprites_loading.nex` 3aa330de9ba1fc5903eb3d470e03bf65, `seymour_sprites_loading_orig.nex` 1fdf28325581db3ecdcdda1d03ce6a98, `seymour_sprites_loading_lives.nex` b8d1a447068c1098599771d46787fcb5, `seymour_sprites_loading_energy.nex` 785f047b248b567d6f13e5aa70717e5d; verified 2026-12-20 (machine-played)
- Super Tank Simulator (super_tank_simulator): `super_tank_simulator.nex` 4a2b31422108212c9c0a6913d9dd9d27, `super_tank_simulator_sprites.nex` c3ca92cde600fcd37c8ce18890eb1197, `super_tank_simulator_sprites_enhanced.nex` 6fdf5a81453e36210286f3e1cbc42735, `super_tank_simulator_sprites_scenery.nex` 1a928bd112af946bec289de7eb0bb40a, `super_tank_simulator_sprites_lives.nex` afb10ebdfc0b05425b0e4d9a606000bd, `super_tank_simulator_sprites_immunity.nex` a88a48059c5e70400df2794d9c89fe93, `super_tank_simulator_sprites_level2.nex` 06e20e4e80719c8103da087a80f3fbfa, `super_tank_simulator_sprites_painted.nex` d3d7908b3a7851e557ce700631fe1429, `super_tank_simulator.nxb` 26ccd445178e55b474754f27ba5ef690; verified 2026-12-02 (machine-played)
- Renegade III - The Final Chapter (renegade_3): `renegade_3.nex` f1aaee79a6bcb508e3767abeef964bde, `renegade_3_sprites.nex` 144508943da4e9008d2db0f49f04e3be, `renegade_3_sprites_loading.nex` a4120c0d6bde6a28679ea2726f37a7bb, `renegade_3_enhanced.nex` 3c223170bc15a30b36364802cd86d54d, `renegade_3_enhanced_loading.nex` 591b778e63962850ab6b014a0dbb4f4d; verified 2026-12-21
- Cauldron II: The Pumpkin Strikes Back (cauldron_2): `cauldron2-start.nex` 1f6c4364e2ae2f2f4fedd483194cd77e, `cauldron2-start_sprites.nex` 7a506fdcc4c5de00f6523009fd58f313; verified 2026-12-02
- Herbert's Dummy Run (herberts_dummy_run): `herberts_dummy_run_sprites.nex` 78f48913cb93258ef6289255f4e85bd9, `herberts_dummy_run_sprites_loading.nex` 7df91b7cfde9eefb8d4b484ebde02ca0, `herberts_dummy_run_enhanced.nex` d845854b1012156d78c6c366de822f09, `herberts_dummy_run_enhanced_loading.nex` f568c81d95d812fc52eaf5fd8c53f831; verified never
- Quazatron (quazatron): `quazatron.nex` 4ac54e20b9a5ef1f68f3ac2e563fd401, `quazatron_mono.nex` 2d9d30d4d464cc1f678d328e173f3c91, `quazatron_mono_space.nex` f3a2ea1609cdef53921331a4240fab76, `quazatron_mono_centred.nex` 32264ec75de1a504814f52b86ed29a28, `quazatron_mono_centred_space.nex` 8242be7408b6fb1b79385d12bdc756b3, `quazatron_mono_fastscroll.nex` ba98da8d1bbb8ff24ee7da37b7f008b8, `quazatron_mono_fastscroll_space.nex` 9ffcdd7f89ee2d12dff65ea5616d2e69, `quazatron_mono_fastscroll_centred.nex` 9d58ced51188ed763722c5983703825d, `quazatron_mono_fastscroll_centred_space.nex` c1cb84777d4ccbcb87195f99a8cc302a, `quazatron_colour.nex` 9c9a9a468c5591a6a5a9851c0105e78e, `quazatron_colour_space.nex` 1522d19f5d45a736d2e84d62d7ed566f, `quazatron_colour_centred.nex` 0c0730f78eee71a07ca9ae99eeffdaba, `quazatron_colour_centred_space.nex` f22503c140a0291e9ee9052a442cf847, `quazatron_colour_fastscroll.nex` a969c7006afaeaf2c24358fa192af572, `quazatron_colour_fastscroll_space.nex` 257a1ebf799956f01bb32890d8874c90, `quazatron_colour_fastscroll_centred.nex` e6dbbf6881e73647bbabb4fb42d0cfd6, `quazatron_colour_fastscroll_centred_space.nex` 0a11c134a45c2b4730b3805cbfc441ab; verified never
- Quazatron (quazatron_ed268b47): `quazatron_ed268b47.nex` f7909ed2bf77f400c7c52dac675fd061, `quazatron_ed268b47_mono.nex` ce927cdb3d7a38279981d8aabb7b5aa8, `quazatron_ed268b47_mono_space.nex` 2dc244f047b8b1900dc68a154740e5b2, `quazatron_ed268b47_mono_centred.nex` d9b41390c4a0a99558506f3ff25433f7, `quazatron_ed268b47_mono_centred_space.nex` 2d232b7d85af184611e8be328403377b, `quazatron_ed268b47_mono_fastscroll.nex` 36a87736653ba27765c0df096f229ff1, `quazatron_ed268b47_mono_fastscroll_space.nex` 3c875e38e54ba07bae87b8204f090945, `quazatron_ed268b47_mono_fastscroll_centred.nex` e93ee506e7487d98b382c84ed57f1ecf, `quazatron_ed268b47_mono_fastscroll_centred_space.nex` c94d3f3303e787cc1ad732ca64791706, `quazatron_ed268b47_colour.nex` f4389db5b881aa6fc37d7865fa181a4d, `quazatron_ed268b47_colour_space.nex` 4f6d0225b5b157c3ec2b1abca8483c7d, `quazatron_ed268b47_colour_centred.nex` 1a90497103ffaec041b81a50502a60d4, `quazatron_ed268b47_colour_centred_space.nex` 13fde42633c2c56d33088536fb922b50, `quazatron_ed268b47_colour_fastscroll.nex` 991c9e25a003eaa3877d72f26d948157, `quazatron_ed268b47_colour_fastscroll_space.nex` 3606055cb38e09bcb64dc7150c6a7e68, `quazatron_ed268b47_colour_fastscroll_centred.nex` 02cc27e1557f88396fc19b97e9740eae, `quazatron_ed268b47_colour_fastscroll_centred_space.nex` d0b4b6628774fbad6f26734d2e909958; verified never [edition of quazatron]
- Metabolis (metabolis): `metabolis_sprites.nex` f120facd7d0b2f40f9a58765a0dba0e0, `metabolis_sprites_loading.nex` 276d0146b6bdf48f1e581b20336392e1; verified never
- Bubble Bobble (bubble_bobble): `bubble_bobble.nex` 0361edf3c8f7aa408467518718480f83, `bubble_bobble_sprites.nex` a0d4e90d1e001cc2e07bca414a7c8801, `bubble_bobble_sprites_loading.nex` 2788435271e04090d5cf37394e99e697, `bubble_bobble_enhanced.nex` 10756ff45a0acab5dfd4c8c555f90865, `bubble_bobble_enhanced_loading.nex` ce436856001851b94c63ae6505e850d9; verified 2026-11-30
- Bubble Bobble (bubble_bobble_edf7fe67): `bubble_bobble_edf7fe67.nex` 5680becf4678e04f98699e319269b7fc, `bubble_bobble_edf7fe67_sprites.nex` b34b6dc0cf0a146a8e3508819211066a, `bubble_bobble_edf7fe67_sprites_loading.nex` 578457a27dc4e8572f35c1f65c10f85d, `bubble_bobble_edf7fe67_enhanced.nex` 5a4449410d0acbed9890bb5a9b280ed3, `bubble_bobble_edf7fe67_enhanced_loading.nex` fafdf0ab3353858bac03bbe5b9f801f5; verified never [edition of bubble_bobble]
- Inferno (inferno_nxc_1_2): `english/Inferno_full_game.nex` c7ed3328f2caf49291329f82671f34a9, `czech/Inferno_full_game.nex` 9aec889372bf8133e430f21e608882f5; verified never
- RoboCop (Ocean, 1988, 128K) (robocop): `robocop.nex` a7e85f6c3177e29c47ea365921253c72, `robocop_sprites.nex` 638ad966921402e30038cccbc6f5ad78; verified 2026-12-10
- Skool Daze (skool_daze): `skool_daze.nex` 5a7e3a54ea31711f020c0733689f8b65, `skool_daze_sprites.nex` 07067083020aa8f42d9f1364a8062f6f; verified 2026-12-01
- Stormlord (stormlord): `stormlord.nex` 79362f1033198b8d4b764ed703afb0b6, `stormlord_sprites.nex` b76b02c2b82192d7e8f005b4edd6fd9f, `stormlord_sprites_enhanced.nex` be037dac21c8034aaaf751d0630a1436; verified 2026-12-03
- RoboCop (Ocean, 1988, 128K) (robocop_edca7328): `robocop_edca7328.nex` 176834ae2bcb87a1e2a6c3f19bef889f, `robocop_edca7328_sprites.nex` 743dbabbde312917dbfc01d9ce1ca914; verified never [edition of robocop]
- Back to Skool (back_to_skool): `back_to_skool.nex` d157d4fd5cb5a212ee44a3086ad73618, `back_to_skool_sprites.nex` 928ab6bbe93426cc8f39dab8c4c3ef38; verified never
- Dan Dare: Pilot of the Future (dan_dare): `dan_dare.nex` b37c4eb023570560cf85e4fbf3d9e55e, `dan_dare_sprites.nex` 36a63ad24db313e34ba1b65833ae609a, `dan_dare_sprites_loading.nex` 16bb82fb8d095e9006323b63f6fabfce; verified 2026-12-03
- Uridium (uridium): `uridium.nex` 1727abb8be312d04f73b874f4a01630d, `uridium_sprites.nex` 30d1a0428a5b5a60cbe6f19054ce95e7; verified 2026-12-03
- Fred (fred): `fred.nex` 0e313f674f8081b901f0d5c1b08895b6, `fred_sprites.nex` 3c811c56039ee09fefe74d10fa4d9f04; verified 2026-12-06 (player unconfirmed)
- Light Force (lightforce): `lightforce.nex` 4d8a1afa11efdc4e7a03aa8475f7e7cd, `lightforce_sprites.nex` 353b79a714f4b9d50651451dd2d629c4, `lightforce_stock.nex` 859d5631ed1dc2d22a4752a0ff06cbdc, `lightforce_sprites_es.nex` 60f517d1751dd8160ce951963a3c8bcd, `lightforce_stock_es.nex` a86d5c555fc2b8e010344dd73db34539; verified 2026-12-09
- Where Time Stood Still (where_time_stood_still): `where_time_stood_still.nex` e8c5e50a32e8868c9740d742104da786, `where_time_stood_still_sprites.nex` 09c4b1abac6743ac58dd8b824ee03835; verified 2026-12-24
- La Abadia del Crimen (abadia_del_crimen): `abadia_del_crimen.nex` 7b6635c9f0ea6724d032ecbcbfd3cf50, `abadia_del_crimen_off.nex` 8b412a912d6416d3ff1c30c5628ad66c, `abadia_del_crimen_off_es.nex` a7b067963019d4978d369976b7e6f0c9, `abadia_del_crimen_off_ru.nex` b843efee7f16dc80db7a39222b856e2b, `abadia_del_crimen_enhanced.nex` 5f30ddd4f56cc16b09769be969cefb76, `abadia_del_crimen_enhanced_es.nex` 06c305f8495cc057309528e483032e8f, `abadia_del_crimen_enhanced_ru.nex` e05a3b5ea416b1fa021addf42c74e608, `abadia_del_crimen_off_musicoff.nex` 4dc32b496ce496ac5955f9a4d45a5993, `abadia_del_crimen_enhanced_musicoff.nex` 2a33312396eb0004c9086cde1233f9ae, `abadia_del_crimen_off_scenery.nex` 389a8720b410c7cd4f04f045698ffc89, `abadia_del_crimen_enhanced_scenery.nex` 1bd08ac7c5722a95eb17e4d2aa665c96, `abadia_del_crimen.nxb` 3ba0e583a876722eed4f81474bf84f25; verified 2026-12-08
- Dragontorc (dragontorc): `dragontorc.nex` c2bd4e51e4671a7fec43dd6061c6f950, `dragontorc_sprites.nex` cd6df4b07d20003a1325a6983ab7a71d; verified 2026-12-11
- Cybernoid II: The Revenge (Hewson, 1988, 128K) (cybernoid_ii_the_revenge): `cybernoid_ii_the_revenge.nex` 0568fc862faf8d3e2de309a808833e68, `cybernoid_ii_the_revenge_sprites.nex` e65b634a945ea1abb71defc7175dca99; verified 2026-12-11
- Switchblade (switchblade): `switchblade.nex` 3a60bfab18a4adb4ba8f70ee805af8da, `switchblade_sprites.nex` d4d1acfaaa35a08c1eeb0411a2ac0fb8; verified 2026-12-11
- Galaxians clone (48K) (galaxians): `galaxians.nex` 8b1ba94f202af8ef8536f29347d9d27f, `galaxians_sprites.nex` 9e3f2383f62a2d3e29df4417f38c3d47; verified 2026-12-12
- Navy SEALs (128K) (navy_seals): `navy_seals.nex` 12a19c61cc52822454a82fb2c168f144, `navy_seals_sprites.nex` e487fe9e7aa21a67cd78d25155141573; verified 2026-12-20
- Uridium Plus (uridium_plus): `uridium_plus.nex` f32f278aabbb8f372c8a39235472fa04, `uridium_plus_sprites.nex` 83d8661268900d117b00e90ba371e97d; verified 2026-12-12
- El Misterio del Nilo (Zigurat, 48K) (el_misterio_del_nilo): `el_misterio_del_nilo.nex` af6e56ebe75d4c97fab8b7f9b061c796, `el_misterio_del_nilo_sprites.nex` 7656908bf0a693a0aae5f0ec8c2a440b; verified 2026-12-25
- H.E.R.O. (h_e_r_o): `h_e_r_o.nex` a3029899c390fc2d329e0ca748db5522, `h_e_r_o_sprites.nex` cc220287f475ee911ca9506f6eaf1851; verified 2026-12-12
- International Karate (48K karate fighting) (international_karate): `international_karate.nex` e66fe3f837023b53a440e596e065b17f, `international_karate_sprites.nex` fd3ae4b119434556bddee9489fe75745; verified 2026-12-13
- Barbarian: The Ultimate Warrior (barbarian_the_ultimate_warrior): `barbarian_the_ultimate_warrior.nex` e69a04003e65ea7aca5be9baee6a7eb2, `barbarian_the_ultimate_warrior_sprites.nex` bec789df7542c322307f9f374da434d5; verified 2026-12-13
- Match Point (match_point): `match_point.nex` 7abaa4ed0ce7e9404cb6a8107e32141f, `match_point_sprites.nex` 0c3209d80bf309ff264a535629c4fdc5; verified 2026-12-12
- Krakout (krakout): `krakout.nex` 9353fd3c33c734a307feeea69811310a, `krakout_sprites.nex` 0af166ff1d42233e3f04c3ea621b797e; verified 2026-12-25
- Who Dares Wins II (who_dares_wins_ii): `who_dares_wins_ii.nex` 757fe83fd05dc1c7320f2ce1bca8c9cf, `who_dares_wins_ii_sprites.nex` cb18a977235ec59107e84ca70534d036; verified 2026-12-13
- Druid (druid): `druid.nex` c7da92ac6454bf60a85c674877eec1fc, `druid_sprites.nex` c30dbe391fad5f3e0372738839a9f0ba; verified 2026-12-13
- Antiquity Jones (antiquity_jones): `antiquity_jones.nex` 13dd13a9d8ec98b991c9610158657107, `antiquity_jones_sprites.nex` 629c2602ece2cc9db1fd3315709c0f7a; verified 2026-12-24
- Majikazo (majikazo): `majikazo.nex` a93d8daee95fff11ca5bb209fcd9e289, `majikazo_sprites.nex` 6ed402a2c3ec76a024a89938ab03c7e8; verified 2026-12-13
- Kinetik (Firebird, 1987, 48K game on a 128K snapshot) (kinetik): `kinetik.nex` 9b54dc4f7f773b07028e30b3d77fcd98, `kinetik_sprites.nex` 34036e6a87d00d24a2bd34374d7c57eb; verified 2026-12-13
- Eugene - Lord of the Bathroom (eugene_lord_of_the_bathroom): `eugene_lord_of_the_bathroom.nex` e978d57d4c6a2de7cafe84987bd56177, `eugene_lord_of_the_bathroom_sprites.nex` 41d9cef25d5ee150d0fee2957fdb488a; verified 2026-12-13
- Karnov (karnov): `karnov.nex` 179986522d1dad0fec84155fcbf84c71, `karnov_sprites.nex` f6cf9d5f26b64cda69f3a129b1770d9e, `karnov_nooutline.nex` ebd6bc8803d49e553cdea66fac1ab672; verified 2026-12-24
- Thunderbirds (thunderbirds): `thunderbirds.nex` f934a10ef89865f0764e13a4eaba07ec, `thunderbirds_sprites.nex` eda99c4e784aca9d1d3797ab4ba68c65; verified 2026-12-24
- Sir Lancelot (sir_lancelot): `sir_lancelot.nex` 2e1c43897bf61696291bc677c43a67d3, `sir_lancelot_sprites.nex` 53bcd940b4a4b1dd8d1f294935b91cda; verified 2026-12-25
- Three Weeks in Paradise (48K) (three_weeks_in_paradise): `three_weeks_in_paradise.nex` 2f9a03d42dca91bfb51f5e25a60b9eba, `three_weeks_in_paradise_sprites.nex` c02b34683dfc3fb06e88ccd51bac793f; verified 2026-12-13
- La Espada Sagrada (la_espada_sagrada): `game.nex` 26f7e8393307efc0784118bd081489f3, `game_sprites.nex` dd52fbef535cae2a15158132ddda2cc3; verified 2026-12-13
- Automania (Mikro-Gen, 1985, 48K game on a 128K snapshot) (automania): `automania.nex` dea816f7d62648a86f3cc55f982e7d8d, `automania_sprites.nex` 5e4b246c3ad0dc519c2c55de4b0f8886; verified 2026-12-13
- Dingo (dingo): ; verified 2026-12-13
- Snare (Holburn, 128K) (snare): `snare.nex` 746d0da5b800491ec2d6b19f396eb2e9, `snare_sprites.nex` 081baed2a7592d46cd8460a6750d014b; verified 2026-12-13
- Freddy Hardest (freddy_hardest): `freddy_hardest.nex` 393df8048ec3caf9a27188fd808d9710, `freddy_hardest_sprites.nex` 99390e892942803c28f1f8f480e6dd96; verified 2026-12-24
- Jet Set Willy II (jet_set_willy_2): `jet_set_willy_2.nex` af25f2c8f7f8b20d68adf8ae042a29fe, `jet_set_willy_2_sprites.nex` edfacc7f51b8e0a721146e2067e9b941; verified 2026-12-14
- The Sacred Armour of Antiriad (48K) (the_sacred_armour_of_antiriad): `the_sacred_armour_of_antiriad.nex` da6ff8f0b4bf648cb3ad9406e435c8b1, `the_sacred_armour_of_antiriad_sprites.nex` 653f3976d6a305e53d36e8c2cce599b8; verified 2026-12-14
- Action Force II (48K) (action_force_2): `action_force_2.nex` 14ad7a986c6f8eb93ad47b8c307848b6, `action_force_2_sprites.nex` f27a26f2ddb10d29c28150ab2504f617; verified 2026-12-25
- Alter Ego (128K) (alter_ego): `alter_ego.nex` d8b512825a48cfce9b91a61a0a8aa545, `alter_ego_sprites.nex` 37649cedbd05268f8626873ac6b8d5a7; verified never
- Avenger (48K) (avenger): `avenger.nex` b49c6f39b4f7645382e238ae70f56905, `avenger_sprites.nex` 04666caa8f3e8aa0c7532725c5409625, `avenger_nooutline.nex` b42b01c92bee0574433bd3cfaf77a676, `avenger_red.nex` 7b92b5b109e89ff4d21f27c869f79bd2; verified never
- B.C. Bill (48K) (b_c_bill): `b_c_bill.nex` caa254b7d7bdfc0606536efb6b51ff2f, `b_c_bill_sprites.nex` 6f8f96282a6e9a566127f344ccc9e1e1; verified 2026-12-21
- Batman: The Caped Crusader, A Fete Worse than Death (128K) (batman_the_caped_crusader): `batman_the_caped_crusader.nex` a402a72e1df3828714a1e33c48c2ed65, `batman_the_caped_crusader_sprites.nex` ee4106a7bb194d9372526f2ee1a9cd2b; verified never
- Batman: The Movie (128K) (batman_the_movie): `batman_the_movie.nex` 553ebfd19d575ba5b79e63dbe0640c14, `batman_the_movie_sprites.nex` 00f5f9ddd222aa094d4e2409199ae04f; verified never
- Bounder (48K) (bounder): `bounder.nex` e7af58f50e5f9aeb0f39c6219cd7e5ee, `bounder_sprites.nex` f87b664033e63d4ac7b1585c6e9395c0, `bounder_nooutline.nex` 527a027a882a7b194dcb1dc1c0f6d3e5; verified never
- Brian Bloodaxe (The Edge, 1985, 48K) (brian_bloodaxe): `brian_bloodaxe.nex` bcc164ffc00ed6421872988f3bcc9ab7, `brian_bloodaxe_sprites.nex` 11332fcd0fe530de8357ff3fc7eb17e8; verified never
- Carlos Sainz: Campeonato del Mundo de Rallies (48K) (carlos_sainz): `carlos_sainz.nex` a20e88301e0339c1c9e1d349e77dc3e5, `carlos_sainz_sprites.nex` a7eda7b26b036898a5dcf02c640d2def, `carlos_sainz_original.nex` 6ef8c045f4dcbd3977202c96a6fb0e01; verified never
- City Connection (48K) (city_connection): `city_connection.nex` bed32316e3c17624abdf068c5eb8d19b, `city_connection_sprites.nex` 44f0ada6481331455ee90c24bdeaec0e, `city_connection_nooutline.nex` c4b56390e7cb5c5bf4dcc4a9d9d6e604; verified never
- Contact Sam Cruise (48K) (contact_sam_cruise): `contact_sam_cruise.nex` 1a4ef64156c50fd4ac18691f8884288f, `contact_sam_cruise_sprites.nex` 519b076b3a55c30aaaa2c94ced15edc6, `contact_sam_cruise_sprites_nooutline.nex` 25a65cdb427901622e663e8ae94bf937; verified never
- Deathchase (48K) (deathchase_1983_micromega_16k): `deathchase_1983_micromega_16k.nex` 542a22e3b1dad2cb448729876a97b87d, `deathchase_1983_micromega_16k_sprites.nex` 8a8d25d8a3d40fca196a7e58b55d13d8; verified 2026-12-20 (machine-played)
- Dun Darach (48K) (dun_darach): `dun_darach.nex` b7f81b63c2c4597283186811c4b113ef, `dun_darach_sprites.nex` d4a5917b599dee26ae5d9115a4ca1c48; verified never
- Dustin (48K) (dustin): `dustin.nex` 1f89031b5edd36d337a4c2e5befef001, `dustin_sprites.nex` 73f3359fff55d5ffc06e02f931099d77, `dustin_nooutline.nex` a352ae2c0016b821c0ac24eccccd7f7e; verified never
- Elevator Action (48K-128K) (elevator_action): `elevator_action.nex` 340701b7ad9514417fb05b8ebf106e84, `elevator_action_sprites.nex` b661fa0f1508cd9e7bc757c20a64a059, `elevator_action_nooutline.nex` 738454be025bf134213d2237f2e17828, `elevator_action_white.nex` 4d323e368e1dceab6a6542262a9de51f, `elevator_action_yellow.nex` 6c00135fa70e982b7a6f9a8ebcc0dffb; verified never
- Fantastic Voyage (128K) (fantastic_voyage): `fantastic_voyage.nex` 7b0558f488627a2b4dd8a2bffc1d0d36, `fantastic_voyage_sprites.nex` 457f60981d1721bb2828e4b0caa97e27, `fantastic_voyage_nooutline.nex` 6d332e4edc7b0af57e934bbcb20d7540, `fantastic_voyage_player.nex` 7719a819ecefc7c4ed853e6c9b0a4f85; verified never
- Fist II - The Legend Continues (128K) (fist_ii_the_legend_continues): `fist_ii_the_legend_continues.nex` 20e4dafbee96b35a94f79c373f566185, `fist_ii_the_legend_continues_sprites.nex` c53a7b7a2fc13a3e29216c59d92bea38, `fist_ii_the_legend_continues_nooutline.nex` 5301029f6055f7ffb2c907a1d0ca8992, `fist_ii_the_legend_continues_clean.nex` fb68d789133a8fced20aa2e0da96c337, `fist_ii_the_legend_continues_clean_nooutline.nex` d17a8f75908fd16f58bc59a71a088e5d, `fist_ii_the_legend_continues_steps.nex` 255fe00a917cccb804f489adc7f8351c, `fist_ii_the_legend_continues_clean_steps.nex` 764c9cd450c024eec0e6e04f66d7d3a6, `fist_ii_the_legend_continues_steps_nooutline.nex` b8dc6972977892d16f270cfdaf2400e1, `fist_ii_the_legend_continues_clean_steps_nooutline.nex` f265ec05d151307c3089b240f8becda8; verified never
- Gyroscope (128K) (gyroscope): `gyroscope.nex` 8eeff0523bbdc3bd356358b300f92571, `gyroscope_sprites.nex` b39b6a6ae55233e1437a0c3728fef934; verified never
- Hobgoblin (128K) (hobgoblin): `hobgoblin.nex` ae843df8d1be41afca60d57bd0f8a313, `hobgoblin_sprites.nex` cfe1a6306acf8df225c0a41edd64536a, `hobgoblin_nooutline.nex` f2d53ac8db8dcde6f0e9870cd909d193; verified never
- Hop 'n' Chop (48K) (hop_n_chop): `hop_n_chop.nex` fbae50b6b550af2d46828d16ea9ac2f1, `hop_n_chop_sprites.nex` f7a8c90b909717d1af2e60d0ffd0eeaf, `hop_n_chop_nooutline.nex` 6bf490d0dd1e0cd1c699264b5fa166b8, `hop_n_chop_joystick.nex` 959b20d27bd8ea0695d8541db205a442; verified never (machine-played)
- Hudson Hawk (128K) (hudson_hawk): `hudson_hawk.nex` 9107db88da2c86f69805e1fa4ecd95aa, `hudson_hawk_sprites.nex` f1e025d4255a8f3281aaec25cebb9a40, `hudson_hawk_nooutline.nex` 8a21b09c4f14f8cff1ce081bc83cd6af, `hudson_hawk_joystick.nex` b1093d448d3875ec70e1f83776144913; verified never
- Impossaball (Hewson Consultants, 1987, 48K) (impossaball): `impossaball.nex` dde8176295d1e7b48f084b90d6959cff, `impossaball_sprites.nex` d36a612946d9837624baba2802527a0d; verified never
- Kokotoni Wilf 1984 Elite Systems (48K) (kokotoni_wilf_1984_elite_systems): `kokotoni_wilf_1984_elite_systems.nex` b448131f56208aa0f61fe880bde95c02, `kokotoni_wilf_1984_elite_systems_sprites.nex` 2936cabc1f9a4a9e652dd45ab8a83553; verified 2026-12-19
- La Corona Encantada (48K) (la_corona_encantada): `la_corona_encantada.nex` 540032a301962bec2c2e06479cde357e, `la_corona_encantada_sprites.nex` d2d80102fe5fb8bee8742a48c911fc0c; verified never
- Laser Squad (128K) (laser_squad): `laser_squad.nex` 2f89a74dcfd982c2e191e4f07614e7e7, `laser_squad_sprites.nex` 6a2b5231dbd7dff73184569e698c65d9; verified never
- Mad Mix Game (128K) (mad_mix_game): `mad_mix_game.nex` 84d156666f2dc98d6de3fc9e7f73f23c, `mad_mix_game_sprites.nex` 383243b1f20f9d5c69705180c6b83125, `mad_mix_game_nooutline.nex` 67a8f4d79a3bfd32c40677a290d4bb8d; verified never
- Battlecar Marauder (128K) (marauder): `marauder.nex` e70743399fd007ef02c47d44e66541ca, `marauder_sprites.nex` 500db8c7461a33aeafa184af0cf7e686; verified never
- Marsport (48K) (marsport): `marsport.nex` 600b9062f210262b5570c3902fb6d9ff, `marsport_sprites.nex` 5b974017172b495355d691e2336d4c9c, `marsport_nooutline.nex` d35c7b494319054ead6956297ae086f9; verified 2026-12-25
- Mercenary: Escape from Targ (48K) (mercenary): `mercenary.nex` 9b4c691f5c84a6394d4900795509d395, `mercenary_sprites.nex` 3b9567f43a03c2337dc6c68e5a4d8734, `mercenary_fast.nex` 197c90a5deffc6315fec1d42e739ffa0; verified never
- Mikie (48K) (mikie): `mikie.nex` 6b3e4b8f38e00039800e50fbce5723e3, `mikie_sprites.nex` 77b677a53dec4d8eaf7ba652ba1b5140; verified 2026-12-21
- Ms. Pac-Man (128K) (ms_pac_man): `ms_pac_man.nex` 03611b1ca82657d004baaf57fa471bf4, `ms_pac_man_sprites.nex` 4f4abe8269f1d2cc36f57cbc801e4afb; verified never
- Navy Moves, part 1 (48K) (navy_moves): `navy_moves.nex` 007f1e9e011324a714297160fab2c914, `navy_moves_sprites.nex` 66dd8e8a03b51785670a94d4fe6cb7ce, `navy_moves_nooutline.nex` de12857bc0f08c6b3aae9f64bf6d2f55, `navy_moves_seethrough.nex` ed808b1fdc2015f3b8c2d9cf1cd5dd08; verified never
- Nebulus (48K) (nebulus): `nebulus.nex` 7b4464d1e42aa0106d044e4333da7952, `nebulus_sprites.nex` 39cd9d980d7e1542e790f38b4753a2f3; verified never
- Nether Earth (48K) (nether_earth): `nether_earth.nex` bc601e5995fd3cea2c94bede237f6b22, `nether_earth_sprites.nex` daf7cfc429ce9ed8a24fd62c16ff3baf; verified 2026-12-22
- Pang (128K) (pang): `pang.nex` b49112ee89b32d52f396da3188d5d5ab, `pang_sprites.nex` 0ac348b7db5c78e38bcac57700bfddf6, `pang_nooutline.nex` b77a44c3121d154a2b12629df911b223, `pang_yellow.nex` cb659461af55466a77122427b6b0b289, `pang_magenta.nex` c04f4a0dcb290f7aa8b124e9ee2a46ac; verified never
- Phantomas (Dinamic, 1986, 48K) (phantomas): `phantomas.nex` d3d44b28f28db061aedf72d386b9eaca, `phantomas_sprites.nex` 17dc48698e4b0fe7ccf5bf88300eb7ee; verified never
- Pinball Wizard (16K) (pinball): `pinball.nex` 618106007690c021a4718a48e2be1ed8, `pinball_sprites.nex` 00f788cc0d29a8dd7af1d1e269e2f914, `pinball_nooutline.nex` d5e7d83534041e36b020dc8ffef9005d, `pinball_seethrough.nex` bd58bf7aaea3f9db806ea5c01df3fad9, `pinball_blackball.nex` f2b7606d045151a77578334950f596c3; verified never
- Pippo (48K) (pippo): `pippo.nex` 6ee5e513d7dc48fd33cfdc353f3ad8d9, `pippo_sprites.nex` 448979fb68a61c6aafbee9be79f1d751, `pippo_nooutline.nex` 7f7a0f7b79f4b549b670605d6e0dd572, `pippo_original.nex` 8e53d840478329e695c0410fad6d0982, `pippo_steps.nex` c8705f83fe10d0a29bdf6c1922b2c7b8; verified never
- Pogo (48K) (pogo): `pogo.nex` b4e07dae7fae259bf8a6a1675a164492, `pogo_sprites.nex` 4fcb49ff0afdfd140c16cfae386d66d6, `pogo_nooutline.nex` d8c17cb917bf11b54725c87736b4b33f, `pogo_solid.nex` 240e3cafc98ff3856d7f8cfd79bfea9e, `pogo_solidmagenta.nex` d31d53c62330a0bb54127995885aed9a; verified 2026-12-24
- Preliminary Monty (128K) (preliminary_monty): `preliminary_monty.nex` 4014b8c790fb053e3d38a13ebdb6e000, `preliminary_monty_sprites.nex` 1e12ae9db3d141e3a7d17943b1301884; verified never
- Quadrax (48K) (quadrax): `quadrax.nex` 9739e9cfd3718c323f545d0991039696, `quadrax_sprites.nex` 51bfc910559de0c97b274a0af494bbdc, `quadrax_nooutline.nex` 3a6a8c3700c54db5c2e90082d97e79a2, `quadrax_joystick.nex` 4fbc1684112a5e76d140e10a8786f214; verified never
- Ranarama (48K) (ranarama): `ranarama.nex` ac70ac074091f76c6468fb868f2ee569, `ranarama_sprites.nex` ddeef6e2d21f006f800d857df2a2b23b; verified 2026-12-20
- Rebelstar - 1 Player (48K) (rebelstar): `rebelstar.nex` 23c8f5ef4425f46b85d28d5a8aca132e, `rebelstar_sprites.nex` f1e2854010e0cfa0d0a35548e06a5b1c, `rebelstar_faster_turns.nex` c1b18dbcf908a6c99a97183569a44281; verified never (machine-played)
- Rex (128K) (rex): `rex.nex` 41095aa97441cd2a6210c22b09deb9b8, `rex_sprites.nex` 36830e0af73034efad7444c3eb497a8d; verified never (player unconfirmed)
- Samurai Warrior: The Battles of Usagi Yojimbo (48K) (samurai_warrior): `samurai_warrior.nex` 4fe823e55b0f9b2ebea661ef91d43dd7, `samurai_warrior_sprites.nex` 720f62aafa05ab6a7de3c11277913ee5, `samurai_warrior_nooutline.nex` d97e832c6ca36c5dab11b61add139075, `samurai_warrior_yellow.nex` 4aff9c718baf0734faf5c41279947fe8, `samurai_warrior_cyan.nex` 0bc7e6b3692cf33bd65ea5a6f259f72d; verified never
- Sir Fred (48K) (sir_fred): `sir_fred.nex` 0ad2a267c3caa861cd42d7bc92f55bc0, `sir_fred_sprites.nex` 04974062fbf318276b8599a9aff006f9; verified never
- Soldier of Fortune (1988, 48K) (soldier_of_fortune_1988_firebird): `soldier_of_fortune_1988_firebird.nex` 8c46594f7479d9051a00cd229b9306f2, `soldier_of_fortune_1988_firebird_sprites.nex` 92db4480d48754f9019802a27fbfdeed; verified 2026-12-20 (machine-played)
- Spellbound (48K) (spellbound_48k): `spellbound_48k.nex` 500b8f1e997fb38ba4715ca37e195d43, `spellbound_48k_sprites.nex` c0c4022446809afcf0f7b4713adc487d; verified 2026-12-20
- Spindizzy (48K) (spindizzy): `spindizzy.nex` ab5beb6e6074e228c9ec2e4563da8b2c, `spindizzy_sprites.nex` 965a60820a06467ef9e2bae4fc2dd343, `spindizzy_nooutline.nex` b7b32870c25c7ddfd2b163720f54ef4d; verified never
- Strike Force Cobra (48K) (strike_force_cobra): `strike_force_cobra.nex` ca62d91c9b9a85dea78bd716a1260acd, `strike_force_cobra_sprites.nex` f264a7256f4f0966711718c6c0a67760, `strike_force_cobra_sprites_nooutline.nex` f70eb566796951bb1238bea128b7c8d1; verified never
- Terra Cresta (128K) (terra_cresta): `terra_cresta.nex` b8bc2dbae98346941f673fbc4c1002ef, `terra_cresta_sprites.nex` 32f9e3debf3266110ce4562c0d83555c; verified never
- Terramex (128K) (terramex): `terramex.nex` 5fba98100e65329a9a26a2a9abf3b231, `terramex_sprites.nex` cf48d84d1dd6056c5bacd79ca8f9df54, `terramex_nooutline.nex` 828a8604268ea2c69c320d36283b72aa, `terramex_clean.nex` 98adebfbd2410f09d635eeb593fe1392, `terramex_clean_nooutline.nex` b0a9d0a2076686db8c2edfdda8aa1e21; verified never
- Through the Trap Door (48K) (through_the_trap_door): `through_the_trap_door.nex` de5feb1fc59a5885d73357b97863cbfc, `through_the_trap_door_sprites.nex` 8deb561a3e6439abfb0b562b2357d9cf, `through_the_trap_door_nooutline.nex` 9c148136b1b6d882a3baadca29f6284e, `through_the_trap_door_blueplayer.nex` 02f1d7e46ab4f4c944b2cc7b8545f89d; verified never
- Thrust (48K) (thrust): `thrust.nex` 23eaf62a1e211ffed84dd0ed1d811ca3, `thrust_sprites.nex` 3c1007b713bdfdfc50eb84d448ea5404, `thrust_nooutline.nex` 521fafb51fdc36e0ec043404ead61685, `thrust_original.nex` 8ff68e0bb2cdd63a4dd8e8343f1db25c, `thrust_joystick.nex` 6923d855b54e96d1e38c0c0e446d9a7e; verified never
- Tir Na Nog (48K) (tir_na_nog): `tir_na_nog.nex` b447e7e23026d668a800d3d1decb6857, `tir_na_nog_sprites.nex` 269c8c7b5bffc76149bb1bd37ac978bb, `tir_na_nog_nooutline.nex` d402b2fa5800c185c3c37b2c1b751f8e, `tir_na_nog_seethrough.nex` a4ea28a43cb643c911dddb92726b3f77, `tir_na_nog_joystick.nex` 3565b7bfdf46a3cd10eaeffc36056b5b; verified never
- Trashman (48K) (trashman): `trashman.nex` ef55896801aa9421615d58d410b4e9b4, `trashman_sprites.nex` d0e8756e3bbdb8993a482dc2e68218e5, `trashman_nooutline.nex` f67746e512f810585bbbb0fd1711a501; verified never
- Turmoil (48K) (turmoil): `turmoil.nex` caf85ddb25a5d16d8ffbf78f5c265ad4, `turmoil_sprites.nex` efc2acfbd43ae886abf4101ae2cf194c; verified never
- Under Ground (48K) (underground): `underground.nex` ea37e616a3f297694b17c246de1239d8, `underground_sprites.nex` bcb3b96d3d8836ac4d6377e6653f40fd, `underground_nooutline.nex` 613e058712a0411fbb06f37a51dba7d9, `underground_seethrough.nex` 3583134e9686a0d45acfb0f504ff6ce4; verified never (machine-played)
- Venturama (48K) (venturama): `venturama.nex` 0ff126374524e9041a7ebe6197bf00cc, `venturama_sprites.nex` d5771f63064d4ac67b0c123fde88a01c, `venturama_nooutline.nex` b5b320776e58b85d536320fef4c5be56, `venturama_steps.nex` 5ce16fb76aeb536c1ddd1ead305138a3; verified never
- Video Pool (48K) (video_pool): `video_pool.nex` 9610ac66f52d2058040c2b42887f2300, `video_pool_sprites.nex` 913714c0eb85a552af9a8ecb1649bbb1; verified never
- Way of the Tiger (way_of_the_tiger_1986_kixx): `way_of_the_tiger_1986_kixx.nex` 4b00abdadcad716c489519c8447c3233, `way_of_the_tiger_1986_kixx_sprites.nex` 89e8f8cd6bf1b9d9d3f89cdedf1a9a1c; verified 2026-12-19 (machine-played; deferred to a person 2026-12-19: first round on a machine-played recording only; a person's playthrough is owed before this counts as fully verified)
- Zombie Calavera Prologue (48K) (zombie_calavera_prologue): `zombie_calavera_prologue.nex` b3f690869c25c92c6f46be62771a0326, `zombie_calavera_prologue_sprites.nex` 30852201c33958cb7fda0be6f09c55ea, `zombie_calavera_prologue_coloured.nex` a371bfebfe4dcffa3e2e4c08426f9f91, `zombie_calavera_prologue_nooutline.nex` adfb0cde568de918dcf9053c57cef5cc; verified never
- Zorro (48K) (zorro): `zorro.nex` e8bc019a7e0658f7b5416bd29cee1bc8, `zorro_sprites.nex` aaf05804800f5ddfa235535f62df06d0, `zorro_nooutline.nex` ac2680e3eb7e69537dbca94f31c9364c, `zorro_black.nex` eea104b687e3e3bdb3c8b76f4c2dcc11, `zorro_red.nex` f0612aab5384572833523659c84d289f; verified never
- Zynaps (48K) (zynaps): `zynaps.nex` 3883e4d7a62715f5f123ab13dfd66b29, `zynaps_sprites.nex` 6efd028e608bfcf4abfc02f2adb2ee3e; verified 2026-12-20
<!-- end generated -->

## Finish proof: a finished game checked without its recording - 2026-12-19
Owner: recordings stay on the owner's PC. At B3, `python -m nexclash.finproof make <slug>` picks windows of the
recording that reach every site the build changes, saves their start states (one .tar.xz for the reference repo)
and keys as scripts; the record keeps scripts, state digests and the pass and counts. `--verify` replays the proof
(units, negative controls as always; never a proof made for other outputs or short of a site), else a held
recording, else WARN skip. Monty is Innocent: 5 states, 2,400 frames, 26,568-byte pack, 3 of 3 sites; passed with
no RZX; a broken build failed.

## Evidence records + selective selftest - 2026-10-13
Toolkit change: docs/records (one per game), nexclash/records.py, `auto --decisions` and a
records-driven selftest. No game output changed.
- Baseline (main 32ad905, old full selftest) seeded the `verified` stamps: Fantasy World, Magicland,
  Dizzy 1, Treasure Island (+ title), Dizzy V and Chuckie Egg OK.
- Every game rebuilt from snapshot + stored decisions: all 27 outputs, including the three
  `--strategy` builds, byte-identical (19.5 s).
- `selftest.py --affected --verify --stamp --jobs 2` (about 1.5 h): every re-verification passed
  with the MD5s above; boots OK; derived decisions equal the stored ones; auto recordings deterministic.
- `python -m nexclash.records selfcheck` catches three broken plan() variants; an engine file change
  -> that game only; z80tonex.py -> every game rebuilt, representatives re-verified.

## Rainbow Islands, Z80N version (128K, engine `rainbow_z80n`) - 2026-10-22
Fork of engine `rainbow` (cf017271, now deprecated) onto nexclash/z80n.py, Z80N hooks (13 SWAPNIB,
2 MIRROR A, 2 ADD HL,A) and the rsafe raster pair read (Open 1b). Before the hook changes the fork
rebuilt 7ac543fb / cf017271 / c16751b0 byte for byte. `selftest.py --game rainbow_z80n --verify
--stamp`: PASSED - rainbow.rzx 7,178 frames / 2,216 renders and rainbownew.rzx 11,799 frames / 3,530
renders IDENTICAL, diagnostic IDENTICAL, unit PASS incl. one as-NOP negative control per Z80N
instruction (SWAPNIB, MIRROR A, ADD HL,A). Outputs: plain 7ac543fb (unchanged), sprites bda21ab6,
diagnostic bb2058c8. First quick verify with NEXTREG timed found the rsafe crossing (1 of 1416
renders); fixed. Hardware 2026-10-22: bda21ab6 works on a real Next, "feels smoother" (user).

## Rainbow Islands (128K, engine `rainbow`) - 2026-09-28
`nexclash.py auto rainbow.z80 --rzx rainbow.rzx --rzx rainbownew.rzx --no-record` (defaults: ink white, outline black)
- `rainbow.nex` 7ac543fb51c7a3c4137778eeb3cdc175 (plain, tail 0x9F00) - boot sim OK
- `rainbow_sprites.nex` 0c191d94d5c3291e96f282cc6b1e4984 (altrom stubs + RAM pages 26/28/29) - boot sim OK
- rainbow.rzx: 7178 frames, 11865 pieces, max 27/frame, 257 stars on the ULA - IDENTICAL
- rainbownew.rzx: 11799 frames, 29314 pieces, max 30/frame, 613 stars on the ULA - IDENTICAL
- `--outline transparent` on rainbow.rzx - IDENTICAL (outline pixels counted as expected drops)
- unit tests: edge columns, last slot, passthrough at 32 pieces, negative control, class colour - PASS
- Hardware: runs (Dean, 2026-09-28); detailed visual checklist results not reported

## Rainbow Islands - 2026-10-19 no rainbow border + collectable insides (cf017271 / diag c16751b0)
- RELEASE `auto rainbow.z80 --rzx rainbow.rzx --rzx rainbownew.rzx --no-record`, profile class colours
  (C3 no outline): rainbow_stripped 7178 frames, 11865 pieces -> IDENTICAL; rainbownew_stripped 11799
  frames, 29314 pieces -> IDENTICAL; diagnostic 1506 frames IDENTICAL; unit PASS, 22 object negative
  controls detected (new: 'collectables' inside pixels not drawn'; 'no black border' now on a profile
  copy with borders on, its base PASS).
- Found on the way: with the class colours the pixel check failed (62 ink pixels of thrown-rainbow
  pieces, IX 60130, not covered): attr2 took CLASSTAB's bit 0 (no-outline flag) as X8. Registers and
  memory matched; only the per-pixel check against the original plot saw it.
- Bookmark verify (playthrough rounds, boss rounds of islands 7..1): see games/rainbow_islands.md.

## Rainbow Islands - 2026-10-19 no raster wait + music queue + faster tiles and commit
RELEASE level (`auto rainbow.z80 --rzx rainbow.rzx --rzx rainbownew.rzx --no-record`). Changed:
rainbow.py, rainbow_hooks.asm, rainbow_islands.json (hook hex, symbols); two new bank-1 sites (music).
- `rainbow.nex` 7ac543fb51c7a3c4137778eeb3cdc175 - UNCHANGED, boot sim OK
- `rainbow_sprites.nex` c5e1823de3a66b3c468961ebb72d383d - boot sim OK
- `rainbow_sprites_diag.nex` 712221059d9351bece24629e3ae7a77d - boot sim OK
- rainbow.rzx: 7178 frames, 11865 pieces; commits 2212 checked where they happened (716 at the render
  end, 1499 at the next interrupt, 3 dropped after a non-play screen); 34673 AY writes, 6681 player
  ticks queued, chip = the original's registers after every tick sent; 36119 object tiles - IDENTICAL.
- rainbownew.rzx: 11799 frames, 29314 pieces; commits 3525 (170 / 3360 / 4); 16473 AY writes, 10757
  ticks; 139988 object tiles; overflow entries 2 - IDENTICAL.
- Diagnostic build: first 1506 frames - IDENTICAL.
- Timing (simulated, 28 MHz, beam modelled from the interrupt at line 248): whole game frame max
  18.1 / 22.9 ms, frames over 20 ms 0 / 2 (e50733b2: 9 / 16 before its raster wait, avg 3.4 ms, was
  counted). Render-end hook avg 0.45 / 0.08 ms (commit mostly at the interrupt).
- New checks: render end commits at once exactly when the line read is >= 240 and line + sprites
  <= 307, else defers with no sprite / tilemap / pattern writes; the deferred commit = the staged
  state at the next interrupt, or dropped (no writes) after a non-play screen; bank-1 sites: patched
  = original (registers incl. F, memory), entry-point proofs for both; AYModel (queue + chip vs the
  original's chip state).
- New unit tests: AY queue against the model on 400 frames of play-shaped sequences (1040 ticks
  sent, overruns, writes outside a tick, registers >= 14, full queue) + control (value OUT removed:
  detected); commit at once / deferred at lines 100 / 175 / 15 / 176 / 200 / 239 / 240 / 300 / 309 with
  the deferred commit run at line 248 and dropped with $7F set + control (CALL C -> CALL: detected);
  diagnostic border (blue = deferred commit). Four older unit checks whose failure key could never
  fail ('FAIL! detail') fixed.

## Rainbow Islands - 2026-10-12 collectables without border + diagnostic build
RELEASE level. Changed: rainbow.py, rainbow_hooks.asm, rainbow_islands.json (objects: opaque 15-255
border false; hook hex; symbols). Patch sites unchanged; ROM stubs e_hx (now maps page 26 and jumps
to dfend) and the limiter run path (jumps to dfst) changed.
- `rainbow.nex` 7ac543fb51c7a3c4137778eeb3cdc175 - UNCHANGED, boot sim OK
- `rainbow_sprites.nex` e50733b2b7e2db32f004c1436a2e0461 - boot sim OK
- `rainbow_sprites_diag.nex` 8f25bc6146b9d7f7ae1f12a1d227447e - boot sim OK
- rainbow.rzx: 7178 frames, 11865 pieces, 2215 commits; 26528 cell hooks, 606 tiles dropped,
  36119 object tiles (max 114 per render), 43621 band ends - IDENTICAL; same-map redraws of opaque
  objects 300 with the stored tile, 0 different.
- rainbownew.rzx: 11799 frames, 29314 pieces, 3530 commits, overflow entries 2; 49707 cell hooks,
  2660 tiles dropped, 139988 object tiles (max 110), 70579 band ends - IDENTICAL; same-map redraws
  677 / 0 different.
- Diagnostic build: first 1506 frames of each recording - IDENTICAL (border writes only).
- Timing (simulated, 28 MHz, no raster wait): whole game frame max 21.4 / 24.8 ms, frames over 20 ms
  9 / 16 (bffd9357: 9 / 17).
- New unit tests: diagnostic build - render with a cold cache and the beam at line 100 (red around
  every tile built, blue while waiting, black at the end), beam at line 200 (no wait: one black
  write), frame start / end with and without an interrupt during the frame (yellow only with), no
  stack use (SP unchanged when jumping back); normal build: no border write at all. Control: the
  OUT removed -> detected.
- ITERATE (rainbow.rzx 2912 frames) PASSED before the RELEASE.
- 2026-10-12 (merge into the repo): reassembled = profile hex (6 blocks, 63 symbols); the repo
  rebuilds all three .nex byte-identical, boot OK.

## Rainbow Islands - 2026-10-11 objects on the tilemap
RELEASE level. Changed: rainbow.py, rainbow_hooks.asm, rainbow_islands.json (hook hex, code blocks
page2 0x1F10 / page3 0x0E60 / page4 0x0D60, symbols, new `objects` section); new
object catalogue tool (removed 2026-12). Same patch sites as before (no new ones).
- `rainbow.nex` 7ac543fb51c7a3c4137778eeb3cdc175 - UNCHANGED, boot sim OK
- `rainbow_sprites.nex` bffd9357d772e2df975ec5f40dc9e4cb - boot sim OK
- rainbow.rzx: 7178 frames, 11865 pieces, 2215 commits; 26528 cell hooks (60853 25770 / 60839
  717 / 60965 41), 606 tiles dropped by a cell change, 36119 object tiles shown (max 114 per
  render), 43621 band ends (297462 screen bytes set to the map tile) - IDENTICAL. Object model =
  the game's back-buffer cell 36773 times, 0 differences. Opaque objects 717; redraw from the same
  map byte: 300 with the stored tile, 0 different (cell reused for another map cell: 159 / 88).
- rainbownew.rzx: 11799 frames, 29314 pieces, 3530 commits, overflow entries 2; 49707 cell hooks
  (45886 / 3152 / 669), 2660 tiles dropped, 139988 object tiles (max 110), 70579 band ends - IDENTICAL.
  Object model = back buffer 149087 times. Opaque objects 3152; same-map redraws 677 / 0 different.
- Timing (simulated T, 28 MHz, no wait states): render-start tilemap build max 12.0 / 12.8 ms;
  object hooks per game frame avg 2.8 / 5.4 ms; commit avg 1.6 / 2.0 ms; whole game frame max 21.5
  / 24.8 ms; frames over 20 ms 9 / 17 (0 without the object hooks; ab97c76a: 9 / 15). The raster
  wait is not in these numbers.
- Checked per event: cell hooks = original (all registers incl. F, memory) + object map (TILES,
  OBJO, OBJM1/2, FLAGS, CTILE, RCNT, OCCM) = model + a dropped tile cleared exactly in the shadow map
  and the map on screen; at every redraw of an opaque object's cell from the same map byte the
  game's tile = the stored tile; render start: the modelled objects reproduce the game's back-buffer
  cell (map tile or opaque object, then each masked object), the shadow map = the model (tile +
  palette offset per visible object cell, 0 elsewhere), each tile's 32 bytes = the composed
  objects and its key, tiles on screen untouched, no stale CTILE, remembered inks = model; band
  ends: screen writes = the model's map-tile rows + colours for that char row; render end: map rows
  = the shadow map, $6E/$6F/$6B/clip, or the layer off; sprites-off hooks: $15 = 0, $6B = 0, $7F = 1.
- Unit tests (both RZX states): 270 cell-hook cases (random object maps, map bytes, scroll of each
  map, dropped tiles, full lists, 'leave as drawn' and fixed-ink classes); 2 render paths on a
  synthetic map of every cell kind (fruit alone, on a mirrored tile, rainbow opaque, two / four
  masked, fruit + rainbow with and without a remembered ink, FF, unknown background, ULA class,
  fixed ink + no border, partial bottom row, off-screen row with a stale tile, shared key, star
  attribute) twice (second render from the cache); cache full (every tile on screen); cache flush;
  raster wait (lines 100/175/15/176/200/300); profile tables. 17 negative controls detected: carry
  not restored, opaque object not recorded, occupancy mask not kept, no black border, background
  tile not drawn, map not cleared, fruit behind rainbows, off-screen tile left assigned, one-ink
  tile with the ink in its pixels, on-screen tile reused, flush ignored, no raster wait, + the
  figure / store / limiter controls.
- ITERATE (rainbow.rzx 2912 frames incl. the bonus scene) PASSED before the RELEASE.
- 2026-10-12, from the public repo (selftest.py, Dean's rainbow.z80 4c98b980 / rainbow.rzx 55046d18
  / rainbownew.rzx 47bb2b16): rainbow.nex 7ac543fb and rainbow_sprites.nex bffd9357 reproduced, both
  RZX IDENTICAL with the same counts as above, unit tests PASS (17/17 controls), boot OK.

## Rainbow Islands - 2026-10-11 opaque-item base tile + raster-synced commit
RELEASE level. Changed: rainbow.py, rainbow_hooks.asm, rainbow_islands.json (hook hex, new `page3`
block 0x0E60, symbols). No new patch sites.
- `rainbow.nex` 7ac543fb51c7a3c4137778eeb3cdc175 - UNCHANGED, boot sim OK
- `rainbow_sprites.nex` ab97c76ae0edd3937e3149b0dac5e52f - boot sim OK
- rainbow.rzx: 7178 frames, 11865 pieces, 2215 commits; 26528 cell hooks (60853 25770 / 60839
  717 / 60965 41), 43621 band ends, 13558 item sprites (max 67 per render, 104 sprites in all) -
  IDENTICAL. Item rows 105453 as modelled, 3011 under a figure, 0 other. Opaque items 289; the
  game's redraw of such a cell at the same scroll: 179 with the stored tile, 0 different (other
  scroll = cell reused: 61 / 27).
- rainbownew.rzx: 11799 frames, 29314 pieces, 3530 commits, overflow entries 2; 49707 cell hooks
  (45886 / 3152 / 669), 70579 band ends, 67570 item sprites (max 72, 116 in all) - IDENTICAL.
  Item rows 528330 / 12178 / 0. Opaque items 1412; same-scroll redraws 376 stored / 0 different
  (other scroll 657 / 93).
- Item sprite and item-row counts equal eb9836fe's (the first ITERATE showed 119 fewer sprites:
  a masked draw of the same code over an opaque item went to FF; fixed before the RELEASE).
- Timing (simulated T, 28 MHz, no wait states): commit avg 1.0 / 2.0 ms, max 5.4 / 6.2 ms; item
  hooks per game frame avg 1.2 / 2.8 ms; game frames over 20 ms 9 / 15 (0 without item hooks).
  The raster wait itself is not in these numbers (the verifier's video line is fixed at 200).
- New checks in the verifier: TILES (page 27) = model at every cell hook; at every 60853 redraw of
  an opaque item's cell at the same scroll the game's tile = the stored tile (fail otherwise);
  band-end screen writes for opaque items = the tile rows of the model.
- New unit tests: cell hooks with random BC' (map byte) and random TILES; same code over an opaque
  item; render paths with 3 opaque items (tile < 128, tile >= 128 mirrored, one crossing the
  bottom of the play area); raster wait: video line at render end 100 / 175 / 176 / 15 / 200 / 300
  -> first sprite write at line 178 / 178 / 178 / 17 / 202 / 302 (waits for 176 only inside the
  play area, never longer). New controls detected: opaque tile rows not drawn; raster wait
  removed. 10/10 item controls detected.
- ITERATE (rainbow.rzx, 2912 frames incl. the bonus scene) PASSED before the RELEASE.

## Rainbow Islands - 2026-10-11 collectables as sprites
RELEASE level. Changed: rainbow.py, rainbow_hooks.asm, rainbow_islands.json (hook hex + new `page2`
block + symbols; 4 new sites: 60853 / 60839 / 60965 cell drawers, 59547 band end).
- `rainbow.nex` 7ac543fb51c7a3c4137778eeb3cdc175 - UNCHANGED, boot sim OK
- `rainbow_sprites.nex` eb9836fe60a70df02087920603c673b4 - boot sim OK
- rainbow.rzx: 7178 frames, 11865 pieces, 2215 commits; 26528 cell hooks, 2216 render starts,
  43621 band ends, 13558 item sprites (max 67 per render, max 104 sprites in all) - IDENTICAL.
  Item rows: 105453 shown as modelled on the original screen, 3011 under a figure the original
  plotted at render time, 0 other.
- rainbownew.rzx: 11799 frames, 29314 pieces, 3530 commits, overflow entries 2; 49707 cell hooks,
  70579 band ends, 67570 item sprites (max 72 per render, max 116 sprites in all) - IDENTICAL.
  Item rows: 528330 as modelled, 12178 under a figure, 0 other.
- Checked per event: cell hooks = original (all registers incl. F, memory) + page-27 shadow map
  = model; render start = original, item records + cached patterns + count + figure limit =
  model; band ends = original + screen writes = the model's for that char row; render end: no
  screen writes, every item row/attribute was on a band, item sprites = model (attributes,
  committed pattern = item graphics), figures at NI.. = staged; entry-point proofs for the four
  new sites.
- Timing (simulated T at 28 MHz, no wait states; the verifier now measures it): render-end commit
  avg 1.0 / 2.0 ms, max 5.4 / 6.3 ms; item hooks per game frame avg 1.2 / 2.7 ms, max 13.3 / 14.8
  ms (full item rebuild in the bonus scene); whole game frame max 23.4 / 25.2 ms; game frames over
  20 ms: 8 / 13 (0 without the item hooks) - each costs one extra interrupt.
- Unit tests PASS (states from rainbownew.rzx): all earlier tests + 216 item cell-hook cases, 4
  item render paths (render start, 22 band ends, render end) on synthetic shadow maps (scroll 3
  with wrapped top rows and a partial bottom at 155 rows, X8 columns, unknown colour, a
  several-object cell, a star-changed attribute, 90 cells -> the 80-item cap), list reuse + ink
  refresh (the cap case was raised from 70 to 90 cells after the RELEASE run and the item unit
  tests re-run: PASS; .nex unchanged); 8 item
  negative controls detected (overlay does not clear the cell, carry not restored, mask not
  applied, ink drawn as outline, pattern never built, band fixes rows of other bands, inks never
  refreshed, figures committed over the item sprite numbers). The figure "negative control" and
  "store stale-pattern control" read the committed attributes and had been n/a on every state
  since bddea69e; now read from the staged state: detected 39/40 each.
- Prototype's 58 mismatches (rainbow.rzx 2500 frames, replicated: 485 ok / 58): 36 figures plotted
  over the item, 16 items overwritten by the untracked full-tile drawer 60839, 6 rows below the
  160-row play area.
- Before any change the toolkit (hand-transcribed into the sandbox) reproduced plain 7ac543fb and
  sprites bddea69e byte for byte.

## Rainbow Islands - 2026-10-02 render-end commit + sprites off on non-play screens
RELEASE level. Changed: rainbow.py, rainbow_hooks.asm, rainbow_islands.json (hook hex, sites 65029 /
65076).
- `rainbow.nex` 7ac543fb51c7a3c4137778eeb3cdc175 - UNCHANGED, boot sim OK
- `rainbow_sprites.nex` bddea69edaf6cf0a83dba8633c8f6618 - boot sim OK
- rainbow.rzx: 11865 pieces, 2215 commits checked (patterns + attributes = staged), sprites-off
  path 3 times - IDENTICAL
- rainbownew.rzx: 29314 pieces, max 84 sprites/render, store hits 96%, 3530 commits, sprites-off
  5, overflow entries 2 - IDENTICAL (an earlier run of the build without overflow entries FAILED
  on exactly those 2 pieces: ULA fallback; fixed)
- unit tests PASS; new control: commit writing attribute 4 to the wrong register -> detected
  (2026-10-11: the figure "negative control" and "store stale-pattern control" were n/a on every
  state of this build - see the 2026-10-11 entry)

## Rainbow Islands - 2026-10-01 frame limiter + turbo
RELEASE level. Changed: rainbow.py, rainbow_hooks.asm, rainbow_islands.json (hook hex, 2 new sites).
- `rainbow.nex` 7ac543fb51c7a3c4137778eeb3cdc175 - UNCHANGED, boot sim OK
- `rainbow_sprites.nex` cbb5a1d4ba4e84cec40191d3a3259f5a - boot sim OK
- rainbow.rzx: 11865 pieces, 2216 game frames (limiter + handler exit each) - IDENTICAL
- rainbownew.rzx: 29314 pieces, 3530 game frames, max 84 sprites/render, store hits 94% - IDENTICAL
  (re-run alone after the sandbox killed the first run)
- unit tests PASS: limiter skip path = original POP AF/EI/RET (tick counted, 3.5 MHz), run path =
  original at 65175 (F dead: CP 3 next) with 28 MHz, control (skip jump removed) detected; plus
  all earlier tests

## Rainbow Islands - 2026-10-01 speed build (direct conversion + 256K store + sprites per piece)
RELEASE level. Changed: rainbow.py, rainbow_hooks.asm, rainbow_islands.json (hook hex + `plotters`
layout table, replaces `stream_len`).
- `rainbow.nex` 7ac543fb51c7a3c4137778eeb3cdc175 - UNCHANGED, boot sim OK
- `rainbow_sprites.nex` 7559f940bb72211456b3ec53a0bdff60 - boot sim OK
- rainbow.rzx: 7178 frames, 11865 pieces, max 62 sprites/render, store hits 93% - IDENTICAL
- rainbownew.rzx: 11799 frames, 29314 pieces, max 84 sprites/render, store hits 94% - IDENTICAL
- unit tests PASS: direct conversion = original plotter on random streams (66 plotter/carry
  cases), corrupted layout detected; page 245 = bit reversal; store hit / changed-stream miss /
  garbage store never hits; controls detected: stream compare removed, stale stored patterns;
  LEFT4, edge columns, last sprites, passthrough, ink/outline swap control, SWAPNIB, setup
- 28 MHz hook T per piece: store hit ~9.2k, miss ~36k; average ~11.6k (4dce14af: 28.1k)

## Rainbow Islands - 2026-09-30 pattern cache
Same command (RELEASE level). Changed: rainbow.py, rainbow_hooks.asm, rainbow_islands.json (hook
hex + stream_len table); new figure catalogue tool (removed 2026-12).
- `rainbow.nex` 7ac543fb51c7a3c4137778eeb3cdc175 - UNCHANGED, boot sim OK
- `rainbow_sprites.nex` 78b9ed99ab714ef77024f84558987441 - boot sim OK
- rainbow.rzx: 11865 pieces, max 27/render, cache hits 67% - IDENTICAL
- rainbownew.rzx: 11799 frames, 29314 pieces, max 30/render, cache hits 48% - IDENTICAL
- unit tests PASS incl. cache: repeat piece hits (no upload, registers, pixels), changed stream
  misses; controls detected: stream compare removed (39/39, 1 n/a: flipped byte draws the same),
  stale cached patterns (39/39, 1 n/a: no pixels)
- per piece (28 MHz hook T): hit 6.3k, miss 35.6k (previous build 28.1k every piece)

## Rainbow Islands - 2026-09-29 boss-spider fix + pattern-upload optimisation
Same command. Changed: rainbow.py, rainbow_hooks.asm, rainbow_islands.json (hook hex regenerated).
- `rainbow.nex` 7ac543fb51c7a3c4137778eeb3cdc175 - UNCHANGED, boot sim OK
- `rainbow_sprites.nex` 4dce14afce8977fe39086923328a5e12 (fix + optimisation) - boot sim OK
  (boot check now also runs setup: pattern RAM zeroed)
- rainbow.rzx: 7178 frames, 11865 pieces, max 27/frame - IDENTICAL
- rainbownew.rzx: 11799 frames, 29314 pieces, max 30/frame, 613 stars - IDENTICAL
- unit tests PASS: previous set + window vs 35 plotter extents (control: old window misses exactly
  the 4 LEFT4 entries - detected), 96 synthetic LEFT4 pieces (control detected 76/76 with pixels),
  SWAPNIB exhaustive self-test + SWAPNIB-as-NOP control detected, setup zeroing + control detected
- fix-only build 4132ae00ce87b2e046859cd89344ecd3: boot OK, rainbow.rzx IDENTICAL, unit tests PASS
  (rainbownew run stopped; the final build contains the same fix and passed it)
- worst hook T per render (32 pieces): 1,122,492 previous / 1,132,924 fixed / 909,084 final
- not reached by any RZX: the boss (LEFT4 plotters proven by unit tests only); hardware pending

## Everyone's a Wally (128K snapshot, engine `wally`) - 2026-09-28
`nexclash.py auto wally.z80 --rzx wallyrzx.rzx` (wally.z80 = World of Spectrum snapshot)
- `wally.nex` 2e615b3e7ae995e6d6a6ed9e3f586d4d (plain, tail 0x6B00) - boot sim OK
- `wally_sprites.nex` f7605489c3af55b8e8c6a580c1c26150 (altrom stubs + RAM page 26) - boot sim OK
- wallyrzx.rzx (11 autosave snapshots stripped): 15225 frames, A 4299 / B 1058 plots converted
  (0 passthrough), 3938 commits, max 12 sprites, 1,913,362 sprite pixels - IDENTICAL
- unit tests: 2664 plot cases (1626 converted, 1038 guard/full-table passthrough), 3 commit cases,
  negative control (ink/outline swapped NIBTAB) detected 12/12 - PASS
- Hardware: boots and runs (Dean, 2026-09-29); detailed visual checklist results not reported
- 2026-10-11 selftest (Dean's wally.z80 a9eeb555 + wallyrzx.rzx 72c7d1f6): both MD5s reproduced, RZX
  IDENTICAL, unit PASS; the report said FAILED only because Rainbow's pattern-RAM zero check had been
  applied to Wally's boot check (Wally uploads full patterns) - check scoped to Rainbow.

## Everyone's a Wally, updated (128K snapshot, engine `wally2`) - 2026-10-14
The first version above is frozen (record wally "excluded"; `--engine wally` rebuilds it: both MD5s
reproduced 2026-10-14). `nexclash.py auto wally.z80 --rzx wallyrzx.rzx` (wally2 is the default):
- `everyones_a_wally_updated.nex` 2e615b3e7ae995e6d6a6ed9e3f586d4d (plain, tail 0x6B00) - boot sim OK
- `everyones_a_wally_updated_sprites.nex` 31c3ef131330d26238b01a69b35c647e (altrom stubs + pages
  26/27, Layer 2 banks 16-21, 14 canvas pages 44-57; no colours painted yet) - boot sim OK (set-up:
  $15 = 0, $69 = $80, $12/$13 = 16/19, $14 = $E3, Layer 2 pages empty)
- wallyrzx.rzx (11 autosave snapshots stripped): 15225 frames; A 4299, B 1058, C 3003 plots
  converted (0 passthrough), 3938 commits (max 9 plots), 3900 restores, 36 clears, 2,219,552 Layer 2
  pixels - IDENTICAL: at every hook site registers (AF' included) and memory outside the back /
  attribute buffers vs the original, each plot's staged entry (canvas, position, colour, orientation,
  joined) and canvas ink vs the original's graphics bytes, the whole Layer 2 image on show after every
  commit vs the model (wally2.Model), restore drops the list, clear hides Layer 2, no PC inside a JP
- unit tests: 930 position / guard cases (543 converted, 387 passthrough), 921 graphic cases (every
  graphic as stored, mirrored in place, and with a changed byte = passthrough), joined pairs B and C +
  their commits, 4 commit rounds (box clearing: no stale pixels), restore; negative control (ink /
  outline codes swapped in the canvas pages) detected 3/3 - PASS
- recolour: {} = the build byte for byte; a synthetic map = the build made with that map; and back
- speed (simulator T, hooks at 28 MHz ~1/8): plots A/B/C original 61.6M / 7.5M / 8.0M T, hooks
  50.4M / 7.6M / 14.1M; commit hook mean 156,896 T, max 736,534 T per render (~0.3 / ~1.3 frames of
  3.5 MHz time at 28 MHz) - the plots' saved time roughly pays for the mean commit
- Hardware: untested

## Chuckie Egg (48K, engine `chuckie`) - 2026-10-11
`nexclash.py auto Chuckie_Egg.z80 --rzx Chuckie_Egg.rzx --no-record`
(Chuckie_Egg_1983_A__F_Software_a.z80, title screen; Dean's RZX: 9 autosave snapshots stripped,
8626 frames, levels 1-2, game over, high-score entry; lifts and the free duck not reached)
- `Chuckie_Egg.nex` ec0df71e70fae35836eaed521f300777 (plain, tail 0x5B00) - boot sim OK
- `Chuckie_Egg_sprites.nex` bfad6be1e7c8a2c797a6242d7f339e35 (altrom, stateless hooks) - boot sim OK;
  setup simulated: 6144 pattern bytes uploaded = the 48 built patterns, palette 1 = 0xB4 / 17 = 0x16,
  $4B = 0, 128 sprites hidden, $15 = 1
- RZX: 7854 player/duck plots, 878 hen draws, 881 hen erases, 15 screen clears, 549,345 sprite
  pixels - IDENTICAL. Per event: all registers (AF' included), all memory except the screen, the
  player buffer 29344-29391 (write-first, read only by the plotter) and dead stack below the final
  SP; sprite pixels = the original's own pixels from a canvas run (screen zeroed for hens, tile
  graphics zeroed for player/duck); player/duck screen block = background | figure; no attribute
  writes; hen erase and clears write exactly the original's screen bytes and leave the right sprites
  hidden; entry-point proof for every patched instruction; no game write to a patch site.
- Unit tests PASS: player/duck 1560 cases (frames 0-31 x 10 positions x player/duck), hens 1764
  (A' 0-15 x x 0/8/100/240/249/255 x 3 heights x 2 table entries), 1008 hen guard cases (no table
  entry -> no sprite), hen erase 12, clears 3, negative control (patterns shifted one pixel)
  detected 5/5 (1 n/a: blank duck frame 12). Edge cases classified, not game cases (the RZX never
  reaches them; any occurrence with pixels would fail its pixel check): player/duck at x > 240
  (360) and hens at x = 248 (252) - the ULA wraps the last byte into the next column, the sprite
  clips.
- Shared code: nexclash.py gained one dispatch block (before the 48K identify). Wally / Rainbow /
  Dizzy MD5s not re-run in that session (their reference files were not there): `selftest.py`
  covers them once reference/ holds them (STATUS open work 1).
- Hardware: untested.

## Commando (128K, engine `commando`) - 2026-10-12
`nexclash.py auto commando.z80 --rzx commando.rzx --no-record`
(Commando_1985_Elite_Systems_t_128K.z80 = BASIC loader at line 30, trainer version; Dean's RZX
starts in game from its own SZX: 8 autosave snapshots stripped, 3,279 frames, area 1, deaths)
- Start-up: the loader is run in SkoolKit (real 128K ROMs, SPACE, N) to the game entry 25089; the
  .nex starts in a front end that redoes PAUSE 0 + "INFY LIVES(Y/N)?" + the POKE. front_tests: N
  and Y reach 25089 with all registers (R aside) and RAM = the loader's entry state (Y: + 27653 =
  182) except 0x5D00-0x5E1F; negative controls (register, POKE) caught. First builds 5642e4b4 /
  f22a9452 started in 128K BASIC: hardware corruption / crash on the first key (ROM 0).
- `commando.nex` a206f950c12f58a8e7f26b366f5a2480 (plain, tail 0x6D00) - boot sim OK
- `commando_sprites.nex` 5c1081b73765978a7f3e055a66578542 (altrom hooks + bank-5 state set up by
  e_init at the game entry) - boot sim OK; patched snapshot = original except the 7 sites (25
  bytes); alt ROM = 48K ROM except its $FF area 0x386E-0x3C98
- Boot path (not in the RZX): the .z80 simulated with SPACE, N: USR 25088 at frame 41, IM 2 at 52,
  menu at 53; after the USR nothing touches 0x5B00-0x5E1F or the tail, and 7FFD is only ever
  0x10 / 0x11 (ROM 1) - the loader before it writes 0x00 (ROM 0) 1,378 times (300 frames)
- RZX: 4,332 converted plots, 507 figure plots on the ULA (edge / top clip; 0 for a full table),
  887 other plots, 11 clears, max 6 figures, 570,425 sprite pixels - IDENTICAL. Per call: all
  registers (AF' included), all memory except the screen and the hook RAM; patched screen = the
  original minus the new frame's bits, which the sprite shows exactly (clip window 0-191); no game
  access to the hook RAM, tail, patch sites or alt-ROM hook range; 7FFD always selects ROM 1;
  25630 never re-entered; patched instruction interiors never executed.
- e_init: 16 cases (random registers/flags, the loader's own RAM in the hook area, all sprites
  visible) - registers as the original JP 27090, no memory outside the hook RAM written, hook RAM =
  the model's start state, sprites 0-47 hidden; negative control (swapped nibble table) 16/16.
- Unit tests PASS: 16,128 position cases (8 columns incl. edges 28-31/255 x column step -1/0/+1/+2 x 7 rows incl. 4/5/95/96 x 2 heights x row step -1/+1/= row pairs; 3,744 converted, 12,384 passthrough, 8,064 step-guard cases), 12 table-full, 12 other-descriptor (explosion slot), 12 page-guard (page 32), negative control (swapped nibble table, its own tables) 6/6 - every case: converted iff the guard says so, registers + memory as the original, sprite pixels = the original's new-frame bits
- First build (earlier session) failed three ways, all fixed here: it wrote the hook state over
  the BASIC loader's RAM (would not have reached the game), kept invisible entries for soldiers
  leaving at the bottom (table full in 239 plots), and converted column/row steps the game never
  makes (the plotter draws past its frame there; guarded now).
- Depth + scenery restore (5c1081b7): RZX IDENTICAL as above with 4,287 of the 4,332 converted
  plots putting back the scenery their erase cut (ULA unchanged by the plot - checked per call),
  66,170 scenery pixels drawn in front of figures by the rule, 543,349 sprite pixels; depth table
  re-derived from the game = the profile (18 types with walk boxes); depth unit 315 cases (150
  behind), negative control (no walk boxes) 150/150; restore negative control (svrest = RET) 6/6.
  Boot path: nothing touches 0x5C00-0x5F5F after the game entry (300 frames); RZX: the game only
  touches 0x5B11-0x5BFF and its stack (>= 0x61C4) in 0x5B00-0x61FF. 5ab928e9 (start-up fix only)
  runs on hardware (Dean).
- Shared code: nexclash.py gained one dispatch block (before the 48K identify); selftest.py gained
  a `commando` RZX_GAMES entry (slow). `selftest.py --smoke` (Chuckie Egg) PASSED; other games
  not re-run (game session).
- Solid build (541e34e2, after Dean's hardware report on 5c1081b7: flicker, menu ELITE logo and
  stray dots in play, soldier visible through a rock). Root causes: sprites hidden at plot entry
  (flicker); svsave/svrest/occl borrowed IY, which the game's IM 2 handler reads (IY+7 flags ->
  menu logo routine 26826). Same RZX: IDENTICAL (4,332 converted, 507 on the ULA, 887 other, 11
  clears, max 6 figures), 676,249 sprite pixels compared exactly with the model (ink 1 / yellow
  fill 2 / hidden by solid scenery), 31,132 figure pixels hidden behind solid shapes, 136,956
  fill pixels; scenery restore 4,287 plots.
  New checks: Static (1,425 hook instructions disassembled, no IX/IY write); Interrupt (47.1M hook
  instructions: IX, IY, I, IFF unchanged, SP on the hook or game stack, only NextRegs 7/0x34-0x39
  and ports 0x5B/0x303B; negative control LD IY in e_ent detected); Depth (table + 144 solid shape
  variants, 4,196 bytes, re-derived from the game = the profile); Cache (2,764 of 4,332 converted
  plots reused a pattern slot; negative control - lookup ignores the frame offset - caught within
  400 frames); unit tests 16,128 position + 12 table-full + 12 slot-full (11 entries show slots,
  every slot keyed: the plot takes the free one) + 12 other-descriptor + 12 page-guard, negative
  control 6/6 (cold slot cache: a broken patch builds with its own tables); depth unit 315 (138
  behind), negative 138/138; restore negative 6/6; e_init 16 cases, negative control (slot keys not
  emptied) 16/16. Hook RAM now 0x5C00-0x60FF: no game access in the RZX (checked per access).
- d601385e (2026-10-12): 541e34e2 crashed on hardware and in CSpect at the first figure with hook
  code at 0x3D00-0x3DFF (probable cause the DivMMC automap on fetch; BRIEFING A1, not confirmed). Hooks moved to 0x3600-0x3CDB + 0x3F00-0x3F96, the
  pair tables to 0x3D00/0x3E00. Static check and per-instruction check now fail on code fetched
  in 0x3D00-0x3DFF. Same results as above (RZX IDENTICAL, 676,249 sprite pixels, cache 2,764,
  every test and negative control PASS). Runs on hardware (Dean).
- Shared code unchanged (commando.py, its .asm and profile only); `selftest.py --smoke` PASSED.
- Hardware: d601385e runs (Dean, 2026-10-12); checklist items not yet reported.

## Midnight Resistance (128K, engine `midres`) - 2026-10-13
`nexclash.py auto midnight_resistance.z80 --rzx midnight_resistance.rzx --no-record` (~20 min)
(Midnight_Resistance_1990_Ocean_128K.z80 67bf05d3 at the title; Dean's RZX b75ecd5f from its own
SZX: 8 autosave snapshots stripped, 4,709 frames: title, level 1 to the end-of-level tank, game over)
- `midnight_resistance.nex` 17239acaaf67b0f8011478053e17829d (plain, tail 0x7B7E-0x7BCD below SP:
  write-first in the RZX, untouched in a 600-frame free run of the .z80) - boot sim OK
- `midnight_resistance_sprites.nex` e8f0ece9e41c314d76471c96f4595854 (alt ROM hooks 0x2000-0x2EA1
  + page 26 at slot 5 during hooks) - boot sim OK; 12 patch sites (5 CALL operands, 5 loop exits,
  commit 0x8950, loop exit test 0x8993), original bytes checked
- RZX: 4,463 converted plots (97E1 1,138 / 9813 143 / 7DC5 870 / 9E3F 1,799 + mirrored 513), 3,065
  passed through (bullets, explosions, small objects, 4 player plots before the first commit), 758
  commits (max 36 sprites), 1,656,090 sprite pixels, 1 game-over exit (sprites hidden) - IDENTICAL.
  Per plot: all registers (AF' included), all memory except the buffer bytes the original drew
  (dead stack included); per commit: registers + memory, sprite layer = the original plots' pixels
  (each plot re-run on a 0x00 and a 0xFF buffer) in plot order, expected colours, clip window;
  MMU5 = 5 and 3.5 MHz after every hook; interiors of the patched blocks never executed
  (fall-throughs DJNZ -> RET / EXX checked, interrupts between them allowed).
- Unit: 2,103 guard cases (positions incl. edges, widths, line pairs 1-33, OR opcode NOP / XOR,
  figure / sprite budget at and past the limits, game-loop flag, foreign caller, graphics in slot 5
  / wrapping) - converted iff the Python model says so, registers + memory as the original, FIG
  entry and sprite count as the model; 15 single-figure commits; negative control (ink and
  outline swapped, its own tables) 12/12 informative cases.
- Interrupt safety: after every hook instruction (22.9M): IX, IY, I, IFF unchanged, SP on the
  hook stack with 24 bytes of room or at/above the game's SP - 4, no fetch at 0x3D00-0x3DFF;
  negative control (LD IY at every CALL hook) 15/15. Static: no DD/FD/DI/EI/LD I/IM in the hook
  code. ISR slot scan (full RZX): the handler reads slot 0 (0x0000), reads/writes/runs slots 3
  and 7 only.
- Shared code: nexclash.py gained one dispatch block (before the 48K identify).
  `selftest.py --smoke` and `--tools` PASSED; `--affected` rebuild: see the PR.

### Midnight Resistance round 2-4 - every figure a sprite, shop, colour map (2026-10-13)
- `midnight_resistance_sprites.nex` a4fb69a2c8eaa820bf69da2edd589be1 (hook code 3,168 bytes; sites:
  6 CALL operands, 6 loop exits, commit 0x8950, loop exits 0x8993 / 0x8988, shop 0xB893 / 0xB89B /
  0xB8A5) - boot sim OK, static PASS.
- RZX 1 (4,709 frames): 7,499 converted plots, 29 passed through (before the first commit / after
  game over), 758 commits (max 58 sprites), 1,847,906 sprite pixels - IDENTICAL.
- RZX 2 (Dean, 11,804 frames, the shop): 18,028 converted, 146 passed through (outside the loops),
  2,264 commits incl. 477 in the shop (max 57 sprites), 4,040,431 sprite pixels, 1 level exit, 1
  shop exit (sprites hidden) - IDENTICAL; also IDENTICAL with a colour map read back from a
  randomly repainted sheet (60 % of the opaque pixels).
- MMU2 = 10, MMU4 = 4, MMU5 = 5, 3.5 MHz after every hook; the shop-exit hooks leave the game's dead
  stack as the original (a first version CALLed on it and was caught).
- Unit: 8,856 guard cases, 60 single-figure commits, negative control 48/48; derived states for
  0x7E06 and vertically flipped draws (not in either RZX); full sprite table (64 sprites; fails on
  the old 8-bit N * 5 - negative control 3/3); level exit 0x8988; colour map (synthetic, wrong
  check byte ignored, negative control 48/48).
- Interrupt safety: 110M hook instructions checked, negative control 60/60.
- With Dean's painted colours (444 graphics bytes): `midnight_resistance_sprites.nex`
  670f94034af175ed56df97f8cdb1ef29 - both RZX IDENTICAL (sprite pixels compared in the painted
  colours), unit + map + interrupt (119M instructions) PASS; hardware OK (Dean, 2026-10-14).

## Smash TV (48K, engine `smashtv`) - 2026-10-13
`nexclash.py auto smash_tv.z80 --rzx smash_tv.rzx --no-record` (~5 min)
(Smash_TV.z80 3b89344c = the BASIC loader at the trainer prompt; Dean's RZX ed4ee1a0 from its own
SZX ~12 s later at the same prompt: 8 autosave snapshots stripped, 4,085 frames played: title,
arenas 1-2, game over, title; N pressed)
- `smash_tv.nex` c72ea298486b14036ac1a87ac89c3f0e (plain: the loader as it is; tail 0x5B00:
  zero in the snapshot, write-first by the entry code 59823 in the RZX and in a 1,500-frame free
  run) - boot sim OK
- `smash_tv_sprites.nex` 03979d5438cf55410ecec8aac76f05ec (alt ROM hooks 0x2100-0x27E6 + page 26
  at slot 7 during hooks; built from the start snapshot = the loader run with N to USR 59776 +
  front end 0x5D00 + prompt row) - boot sim OK; 7 patch sites, original bytes checked.
- Front end: N / Y / SYM+Y (ignored, then N) reach 59776 with every register (R, IFF aside: 59776
  is DI) and all RAM equal to the loader's own entry state except 0x5D00-0x5D6C (Y: 33465 = 201).
- RZX: 7,010 converted plots (24x24 3,680 / mirrored 3,091, 8x8 227 / mirrored 12), 3 invisible
  (converted, no sprites), 0 on the ULA; 669 restores (real + scratch); 683 commits (max 25
  figures / 100 sprites); 8 hide-all (53868); 1,183,835 sprite pixels - IDENTICAL. Per plot: all
  registers (AF' included), all memory except the back buffer, the hook's decision = an
  independent Python model (column, visibility, sprite table, cache lookup), sprite pixels = the
  model of the graphic (ink bits, mirror, cell inks, clip) AND the model = the ink the original
  plot drew (its attr-painter bytes aside); per restore: registers + all memory identical incl. the
  real buffer, scratch = the restored buffer; per blit loop end: registers + memory; per commit:
  the shown sprite layer = the figures plotted since the last commit, in plot order; per 53868:
  every sprite hidden; slot 7 = page 1 and 3.5 MHz after every hook; game code never writes the
  hook state; interiors never executed, 53869 only after 53868; the game never changes a patch
  site or the restore routine (the delay 51175 copies RAM onto itself).
- Unit (12 captured plot states, 4 plotters): 840 position cases (columns 0-2 / 28-31, lines at
  every edge; conv 420 / invisible 180 / ULA 240 incl. the double real + scratch run), 48
  sprite-table cases at and past 128, 12 cache-full cases (ULA path); decision = model, registers
  + memory as the original; negative controls (colour table shifted; guard column 31) 24/24.
- Static: 886 hook instructions: no DI/EI/IM/LD I/RETI/RETN, no IX/IY, nothing at 0x3D00-0x3DFF;
  alt image = ROM at 0x0000-0x20FF and 0x3800-0x3FFF (0x386E check byte, font).
- Speed (simulated, 28 MHz parts / 8): +14,475 T per game frame (~5.8% of ~250K T).
- Shared code: nexclash.py gained one dispatch block; selftest.py prints its usage on an unknown
  flag (it started a release run). `selftest.py --canary`: see the PR.

## Target Renegade (128K, engine `renegade`) - 2026-10-14
`nexclash.py auto target_renegade.z80 --rzx target_renegade.rzx --no-record` (~12 min)
(Renegade_II_Target_Renegade_1988_Imagine_Software_128K.z80 1895877d = the 128K BASIC loader at its
last PAUSE 0; Dean's RZX 464d4eea from its own SZX at the game menu, 9 autosaves stripped, 7,039
frames: level 1 (car park), bikers, the motorbike, the floor weapon)
- `target_renegade.nex` a0be8dc03a1be8c6d67dc3e0229abc35 (plain; start = the loader run in the toolkit
  to 23340, after the entry code's OUT (0x1FFD),4: 7FFD = 4, ROM 0; front end 0x6480; tail 0x6400,
  write-first in the RZX and a free run) - boot sim OK (registers, banks, RAM, 7FFD 4 / 1FFD 0, MMU).
- `target_renegade_sprites.nex` e0b246e35d028c34170e1d1c52f00f5f (hooks 0x2200-0x2902 in alt ROM
  images 0 AND 1; page 26 (H) at slot 2 during hooks, page 27 (Q) at slot 2 during the game's copy;
  colour store pages 28-39) - boot sim OK incl. both alt images and $8C; 9 patch sites, original bytes
  checked; static check: no DD/FD, DI/EI, IM, LD I, RETI/RETN in 1,774 hook bytes.
- Front end: 9 cases (a key in each keyboard row; a key held at start must be released first): every
  register (R aside) and all RAM = the loader's own state at 23340, except 0x6480-0x64FF.
- RZX: 24,670 plots (12,234 / 12,436 mirrored), 2,258 draw-alls, 2,257 commits + copies (max 33
  sprites), 2,256 restores, 3 scenery redraws, 106 text prints, 1 screen clear (with ROM 1 selected)
  - IDENTICAL. Per event: original vs patched from the same state to the same point (the copy: to its
  return, the patched copy writing page Q): all registers (AF' included), all memory (the screen only
  at the draw-all and the copy, checked by the model instead); interrupt safety after every hook
  instruction (IX, IY, I, IFF, SP: hook stack or the site SP minus the displaced PUSHes, no fetch at
  0x3D00-0x3DFF); MMU slots 2/3/7 and 3.5 MHz restored; no port read, no OUT but NextReg / sprite ports.
  Per commit: (1) the patched ULA play area = the clean buffer (scenery); (2) the sprite layer = the
  plots of the frame, each the ORIGINAL plotter run on a 0x00 and a 0xFF buffer (ink / body / clear;
  3,735 runs, cached per unclipped graphic), composed in plot order, coloured ink 8 / body 7 or by the
  map: 3,849,290 pixels; (3) end to end: the original screen after its copy = ULA + sprites (ink where
  the top sprite pixel is ink, else the ULA bit). No jump into a patched instruction; the game never
  changes a site's bytes; every site reached with bank 0 at 0xC000 (the clear: ROM 1, bank 0).
- Plot model (renegade.plot_params / plot_writes) = every written address and byte of all 24,669
  plots (separate check, phase A).
- Unit (3 captured commits): 215 commit cases (267 parts converted, 140 not by the guard: W 0/7,
  R 0/65, record or graphic below 0x6000; widths 1/2/6, clipped left / right, line 127 wrap, a graphic
  in bank 0, mirrored with bytes 58 - the mirror table's one non-reverse entry), the same commits again
  from the cache, 4 plot-hook cases (the 64th part logged, the 65th dropped; registers / memory as the
  original), log full (65 parts), patterns full (40 four-pattern parts: 32 shown, 8 dropped), a
  synthetic colour map (219 entries, transparent and outline pixels) and the same map with wrong check
  bytes (ignored). Negative controls 5/5 detected: the map left out, ink / body swapped (3), LD IY
  in a hook.
- Recolour: recolour(build, map) = the build made with that map (NEXCLASH_COLOURS) and
  recolour(that, {}) = the build, byte for byte (banks 13, 16-18 changed).
- Speed (simulated): +145K simulator T per 3-frame game frame in the 28 MHz hooks (~18K T at 3.5 MHz)
  + 3.8K T in the plot hooks; the game HALTs ~35K T per game frame (RZX).
- Shared code: nexclash.py gained one dispatch block. `selftest.py --canary`: see the PR.

## Dizzy: The Ultimate Cartoon Adventure (48K, engine `dizzy1`) - 2026-10-14
Objects on Layer 2 through a 1-bit shadow screen, solid (enclosed paper black, display-only fill
shadow), transparent painting; Dizzy = hardware sprites 0-3 in front, his own shadow
(games/dizzy_ultimate_cartoon_adventure.md). Hardware round 1 (16a00451): runs; Dizzy mixed with
objects -> this build.
`nexclash.py auto dizzy1.z80 --no-record --rzx dizzy1.rzx` (the record's verify recipe):
- Static: hook code 1,984 bytes at 0x2000-0x27BF (sprite table skipped), no EXX / EX AF / IY / I /
  IM / DI / EI, nothing at 0x3D00. Boot (nextboot): registers, RAM, ROM view, paging, $8C OK; Layer
  2 bank 16, port 0x123B = 2, palette 0-15 (0 = $E3), banks 16-18 zero. Plain dizzy1.nex unchanged
  (7892b2e0), build decisions = stored. Interior masks: 3,888 graphics bytes, 7,921 pixels, no byte
  in two frames, Dizzy's shifted copies identical to frames 0-38 shifted. Dizzy: 88 patterns.
- dizzy1.rzx, 6,346 frames: PASSED. Forked at every hooked routine from the real state - 7,086
  converted + 1,356 kept plotter-2 calls (76 with the clipped-row helper), 2,364 Dizzy calls (whole
  calls to their return), 7,030 attribute reads, 21,686 + 19,195 collision reads, 425 type-3 and
  1,192 type-7 effect folds, 24 + 24 wipes: all registers (AF' included), all memory, screen and
  attributes as ULA ^ objects ^ Dizzy == the original, the object / fill / Dizzy shadows and
  2,050,456 Layer 2 pixels against the independent model; after every Dizzy plot, wipe and pending
  hide the sprite registers rendered from the patterns = the expected Dizzy image at x = 4E,
  y = 192 - L - rows (hidden / pending / shown as the expected parity), and that image's ink = the
  pixels the game's plotter drew into his shadow; per hook instruction IY / I / IFF / IM / alternate
  set unchanged, hook stack room >= 18 bytes, nothing pushed below the game SP, slot 3 and 3.5 MHz
  restored, only sprites 0-3 written; ROM 0x0038 handler at every site; no unhooked access to a
  figure byte or cell; no game write to a patch site; site interiors entered only sequentially.
- Unit: 53 cases PASSED (every plotter mode, converted and kept; draws over figure bits; rows past
  line 191; off-screen reads; every effect branch with figures inside; wipes; synthetic colour map
  with transparent masks; Dizzy erase -> pending, pending + plotter 2 / wipe -> hidden, a plot the
  original skips -> nothing, Dizzy partly above the screen). Negative controls 9/9: no virtual read,
  no fold (rotator, wipe), room renderer converted, hook stack too deep, colour map left out,
  interiors left out, Dizzy sprite one pixel off, Dizzy patterns left out.
- coloursheet (`selftest.py --tools`): transparent painting golden checks PASSED.
- Speed (no frame sync in the game): median frame -1,069 T (faster than the original), worst frame
  (room change) +168,970 T, 28 MHz parts counted / 8.

## Dizzy 1: Dean's painted colours (2026-10-14)
Painted sheet (160x486 = layout) read back with `python -m nexclash.dizzy1 colours PNG --layout
LAYOUT` -> docs/profiles/dizzy1_colours.json (new; no earlier map to merge): 1,846 pixels recoloured,
109 painted transparent, 633 graphics bytes with colours, 0 painted differently in two places, 0 off
the palette; 264 painted pixels ignored (black on paper open to the outside of a figure: the door's
gaps, one "from the code" figure, edge pixels of 13 Dizzy frames - outside paper is see-through by
design). Sheets redrawn from the map: the PAINTING sheet equals the painted one except exactly those
264 pixels (round trip exact).
Verify recipe (`auto dizzy1.z80 --no-record --rzx dizzy1.rzx`) with the map in use ("Colours: 633
colour-map entries"): static, boot, Layer 2 OK; dizzy1.rzx 6,346 frames PASSED (same counts as the
section above; 2,050,456 Layer 2 pixels against the model in the painted colours); unit 53 cases
PASSED, negative controls 9/9 (incl. colour map left out); build decisions = stored. Dizzy: 92
patterns (88 before: painted frames no longer share patterns). dizzy1_sprites.nex 38e1a491, plain
dizzy1.nex unchanged (7892b2e0). Speed: median -989 T, worst +168,970 T.

### Outlines (painted paper bits, coloursheet paint_clear) - 2026-10-14
Dean's outlined painting (2,471 outline pixels, 118 recolours) -> dizzy1_sprites_painted.nex
79218527 (map 1,633 bytes; 233 outline bits on Layer 2 figures, the rest on Dizzy; 95 patterns).
- Defaults unchanged: recolour with no map -> 83ea050d (the recorded build). Dean's previous map
  -> 166 bytes differ, all Dizzy shifted-copy colour nibbles on PAPER bits (now 0) + their
  has-colours flags: the dz_keys right-edge wrap fixed (never drawn: not ink, not in a fill mask);
  patterns unchanged. Profile colour_inputs 14,571 -> 14,532 bytes (the 39 wrapped bytes no longer
  read; recomputed from the snapshot = the .nex's).
- Sheets regenerated with the reference map: both PNGs pixel-identical, figure boxes identical;
  the sheet drawn with the new map = Dean's painting pixel for pixel, re-read -> the same map.
- Midnight Resistance (the other coloursheet user): old vs new coloursheet on its reference layout:
  write (painting + reference) byte-identical, read (its sheet + a 4,000-pixel random repaint, clear
  on / off) the same maps and reports.
- Differential verify of dizzy1.rzx with Dean's map: PASSED (6,346 frames, 7,086 converted +
  1,356 kept plotter-2 calls, 2,364 Dizzy calls, 2,050,536 figure pixels, 2,395 sprite checks).
- Unit: 55 cases PASSED; synthetic map now with 11,379 outline pixels (random paper colours on
  plotter-2 graphics, a black outline on Dizzy). Negative controls 11/11: + outlines left out of the
  plane, + outlines left out of Dizzy's patterns.
- `selftest.py --tools` PASSED (+ 4 paint_clear golden checks), `--canary` PASSED (stage 1).
- After merging main (Dean's map = the build default, shared recolour): `auto dizzy1.z80 --no-record
  --rzx dizzy1.rzx` -> dizzy1_sprites.nex fb4cb148 (was 38e1a491: 127 bytes of Dizzy shifted-copy
  PAPER nibbles -> 0 + 41 has-colours flags, nothing drawn changes; 92 patterns), plain 7892b2e0
  unchanged; dizzy1.rzx PASSED (6,346 frames, 2,050,456 figure pixels), unit 55 cases, negative
  controls 11/11 PASSED; `selftest.py --game dizzy1` PASSED (rebuild MD5s + recolour guard both
  ways); `nexclash.py recolour` on Dean's outlined painting -> 79218527 (as above).

## Jetpac (48K / 16K game, engine `jetpac`) - 2026-10-19
No recording (Dean): differential test on a free run (`jetpac.free_keys`, 6000 frames), same method
as an RZX run - at every hook site (29263 draw, 29344/29349 erase, 24717 clear) and at the colour
paint 29135 the original and the patched code run from the same state to the routine's return:
all registers but R/T/MEMPTR, all memory outside the screen (and 64 bytes of dead stack), no screen
or attribute write by the patched code, sprite pixels = the original's figure drawn on a zero screen,
sprite colour = the object's ink, no other sprite changed, NEXTREG only $07 (left at 0) and $34-$39.

| Check | Result |
|---|---|
| free run 6000 frames | 20433 draws, 100 erases, 23192 colour paints, 5 clears, 2193166 sprite pixels: IDENTICAL |
| 29264/29265 reached only after 29263; CALL-site interiors never | OK |
| unit: every graphic (static, 8 levels' aliens, 12 carried parts) x 8 positions (both edges) x 3 inks x objects 0/16 | 5616 PASS |
| unit: erase, clear, IX outside the object table (no sprite) | PASS |
| negative control (patterns shifted 1 px) | detected 40/40 |
| setup pattern upload (simulated: 10240 bytes across both pages of bank 11 = the built patterns), palette | OK |
| boot simulation, plain + sprites | OK |
| selftest --game jetpac (rebuild, MD5s, asm2profile) | PASSED |
Not proven: the game's own paths beyond the free run (rocket build, fuel, items, levels 2+, two
players) - hooks covered by unit tests only; hardware untested.

## Match Day (48K, engine `matchday`) - 2026-10-20
Dean's Fuse RZX (Match_Day_1985_Ocean.rzx: 1 autosave stripped; title, menu, walk-on, ~6 match
minutes, a goal, a keeper dive) + the spectrumcomputing.co.uk RZX (50,404 frames, its own start
snapshot, same code). At every hook event (image build 0x8DEC, 4-row clear 0x8D63, player draw
0x8B45 including the XOR draw 0x8ECE, ball 0x9D15, match loop pass 0x817F, screen clear 0xE62C,
loop exit 0x819D) original and patched code run from the same state to the event's end: all
registers but R/T/MEMPTR, all memory outside the screen / attributes and 64 bytes of dead stack (the
hook stack 0x5BA8-0x5BFF included: every hook puts the cup team names back), every patched screen
write equal to the original's and the original's other screen writes exactly the removed figure
writes; sprite pixels = each figure's own XOR footprint on the original screen (the image as it is
AT the draw), depth order by bottom y, the dive's spare half locked to the keeper half's camera
position; per instruction inside a hook: IX / IY / I / IFF unchanged (IFF = 0 only after e_exit's
replayed DI), >= 32 free bytes of hook stack, slot 3 untouched, slot 6 only the state / row pages;
no game write to a patch site; no jump into a patched instruction. Boot: both builds booted with the
printer buffer overwritten as NEXLOAD leaves it (nextboot `nexload`): every RAM byte equals the
snapshot.

| Check | Result |
|---|---|
| match_day.rzx, 6211 frames | 36,605 draws, 92 builds, 2,299 ball, 2,301 passes, 2 clears, 1,797,409 sprite pixels: IDENTICAL; speed +1,584 T per frame (+2.3 %) |
| match_day_spectrumcomputing.rzx, 50,404 frames | 376,695 draws, 186 builds, 24,230 ball, 24,251 passes, 23 clears, 2 exits, 20,597,211 sprite pixels: IDENTICAL; speed +2,431 T per frame (+3.5 %) |
| explained notes (the original's behaviour) | edge-dispatch debris 71 / 678, column culled at the screen edge 18 / 114, overwriter debris 6 + ball 5 |
| unit: every frame 0-115, every upper body 0-17, dive across the left edge, walks off / onto both edges and the bottom, x shifts 0-6, full palette banks, object outside the table (guard), 80 captured states | 461 PASS |
| negative controls: x shift ignored / state page at slot 3 (interrupt safety) / hook stack bytes not put back | 3/3 detected |

## Lode Runner (48K, engine `loderunner`) - 2026-10-20
Dean's Fuse RZX (LODERUNN.rzx: 8 autosaves stripped; key definition, level 1, two lives lost; the
.z80 is its own first snapshot) + a 6000-frame free run (`loderunner.free_keys`: play to game over).
At every patch site (draws 0x9A5C / 0x970C / 0x9E1B, guard death 0x96B6, level-start prints 0x8E5F /
0x8E74, fade 0x854F, clear 0x8541, the five figure paints, and the untouched erases 0x9A47 / 0x9E03
whose plotter writes are removed) original and patched code run from the same state to the site's
end: all registers but R/T/MEMPTR, all memory outside the screen / attributes and 64 bytes of dead
stack, no screen / attribute write by the patched code (level-start prints: the blank tile exactly
over the figure's cell), sprite pixels and colours = the original's figure drawn on a zero screen,
no other sprite changed, NEXTREG only $34-$39, the patched code's lowest SP >= 0xAB03 (IM 2 table
below). Over the whole run, a model of the patched game's screen and attributes: at every frame end
(outside a fade) ULA difference = the XOR of the visible sprites' graphics; every screen / attribute
read by game code sees the same value in both (classified: the plotter's and the cell XOR's own
reads, the fade's mask / target reads - always followed by the full clear - and 0x9665's attribute
read, whose result only selects a figure paint the build removes; A and F are overwritten at
0x9671-0x9674); no game write to a patch site or hook byte; no jump into a patched instruction.

| Check | Result |
|---|---|
| lode_runner.rzx, 4567 frames | 3254 draws, 3254 erases, 10 level-start prints, 8303 paints, 7 fades + clears, 59003 sprite pixels, 4352 frame checks, 3 harmless attribute reads, lowest hook SP 0xAB17: IDENTICAL |
| free run, 6000 frames (play to game over) | 1006 draws, 1006 erases, 25 level-start prints, 3002 paints, 9 fades + clears, 18885 sprite pixels, 5779 frame checks, lowest SP 0xAB19: IDENTICAL |
| unit: graphics 16-30 x 8 slots x 48 positions (edges 0 / 248, 0 / 175) at 0x9A5C; respawn 0x970C x 7 guards; runner 0x9E1B | 5760 + 105 + 45 PASS |
| unit: guard death (7), level-start prints (runner 4, guards 28), fade, clear, paints (5 sites x 3 colours x 4 cells) | PASS |
| unit guards: IX not a figure record (6), graphic outside 16-30 (4), print outside the guard list (4: the original print) | PASS |
| unit: synthetic colour map (every graphics byte of both kinds, transparent pixels, a wrong check byte ignored), expected colours computed independently | 30 PASS |
| negative controls: patterns shifted 1 px / paints as NOP NOP NOP (flags) / fade without its hook | 6/6, 6/6, 6/6 detected |
| set-up simulated from the .nex: pattern upload = the built patterns (3840 bytes), palette, transparency, 128 sprites hidden, sprites on, MMU restored (negative: one pattern byte changed -> detected) | OK |
| recolour: {} -> the build byte for byte; synthetic map -> bank 11 only, back to {} -> the build; plain .nex refused | OK |
| boot simulation, plain + sprites (tail 0xA400) | OK |
| hook RAM 0xA33C-0xAAFE untouched: RZX + free runs to game over and through the editor / key redefinition (30000 frames each) | OK |
Not proven: tape LOAD / SAVE SCREENS, hall of fame name entry, level 2+ in a recording, a guard
trapped and respawned in a recording (unit tests only); hardware untested.

## The Incredible Shrinking Fireman (48K, engine `incredible_shrinking_fireman_add_opus`) - 2026-10-25
Build 53f2665e (replaces 400d0d11 after hardware round 2: interrupts deferred while a plot runs, the
IM 2 set-up patched too; 400d0d11 replaced dc65565c after round 1: plot entry hook, black mask).
Dean's Fuse RZX (incrediblefireman.rzx, 32492 frames, no autosaves; the .z80 replays it). At every
hook site (plotter entry 0xB950 and exit 0xBC5C, diamond draw 0xECFF, clears 0xC4A7 / 0xC5B1 /
0xB4AD) original and patched code run from the same state to the site's end: all registers but
R/T/MEMPTR (AF' included), all memory outside 64 bytes of dead stack, NEXTREG only $07 / $34-$39 /
$56 (pages 26-30) / $57 (shape pages 32-63), MMU6 / MMU7 back to pages 0 / 1, no ROM write, no write
to a shape page; interrupt safety at every patched instruction executed with IFF set (IX the site's or
POP IX's, IY, I, alternate set unchanged, SP at most one push below the site, MMU6 / MMU7 unmapped, no
fetch at 0x3D00-0x3DFF). After every event the patched machine's sprite layer (attributes + pattern
RAM rendered) = an independent Python model: objects as last plotted with their black 4-neighbour
mask, each object's pending image from its plot entry to its exit, objects 1 and 2 on one spot with
one frame hidden (XOR cancel), the diamonds drawn since the last clear, live inks / colour map. The
model is tied to the ULA: every plot's screen change = old ^ new image of the model, and from entry
to exit every pixel of the old and the new image is under a visible sprite (the half-done XOR plot is
never uncovered); the exit's (x, y, frame) = the entry's prediction; every diamond = its 7 graphics
bytes at (C / 8, B - j). The removed figure attribute painting (0xBCDF): every attribute read by game
code (0xCAA2, 0xCABF, 0xB3F4, 0xB3C5, 0xB42C, 0xC2E4 / 0xC2E8) checked against the cells the patched
game leaves unpainted. The graphics the build precomputes from are never written; no game write to a
patch site (except the game's IM 2 set-up 0xC234 rewriting JP 0xC24C at 0xFFF4 on a restart, frame
32335: the patched set-up writes the hook, unit-tested); 0xB952 / 0xBC5E reached only from their sites;
no jump into a patched instruction. Interrupts: every interrupt that arrives while a plot runs (entry
hook to exit hook) is deferred: the handler is entered once, from the exit hook at depth 0, with the
plot's caller as return address (_defer_check from the live state).

| Check | Result |
|---|---|
| incrediblefireman.rzx, 32492 frames | 27883 plot entries + exits, 29891 interrupts (54 deferred to a plot exit), 79 diamonds, 165 clears, 49170529 sprite pixels, 5117824 transient pixels covered, 1112377 plot screen bytes, 553 diamond bytes, 169038 attribute reads, 19737 interrupt-safety points: IDENTICAL |
| non-figure screen writes under a visible sprite | none in the whole RZX |
| plot entries of a pair-hidden figure (its old pixels uncovered while it moves) | 242 (known limit, games/ Open) |
| speed (hook cost per 69888-T frame, 28 MHz parts / 6) | mean 2331 T, 99 % of frames with hooks <= 10185 T, max 16584 T (room entry: three ink tables built) |
| unit: an interrupt injected at 20 points spread over each of 2 main-code plots (patched: plot = no interrupt) | 2 PASS (the original corrupts 0 and 19 of 20) |
| unit: the IM 2 set-up 0xC234 writes JP e_isr to 0xFFF4 | 1 PASS |
| unit: entry + exit, fireman, every frame 0-255 x 4 moves (incl. x / y carries) | 1024 PASS |
| unit: entry + exit, figures (appear, wrapped frames, vanish, same image) | 10 PASS |
| unit: exit alone (fallback), fireman every frame 0-255 x 36 positions; figures 7 frames x 3 positions x 4 inks | 9216 + 168 PASS |
| unit: pair rule, object guard, cache sequence, colour map (painted frames below / above the 8-bit wrap, a wrong check byte ignored) | 3 + 1 + 1 + 2 PASS |
| unit: diamonds k 0-4 x 4 positions x 3 cell inks; loop counter 0 / 6 (guard); screen clears | 36 + 24 + 3 PASS |
| negative controls: sprite X 1 px off / pair rule left out / diamond 1 line low / cache ignores the ink / colour map left out / pending sprites not shown at the entry / mask left out / interrupt not deferred during a plot / IM 2 set-up operand left out | 9/9 detected |
| recolour: {} -> the build byte for byte (banks 13-31); a changed patch site refused; selftest guard | OK |
| boot simulation with NEXLOAD, plain + sprites (tail 0x5D00, printer buffer put back) | OK |
Hardware: dc65565c ran on a real Next (Dean, 2026-10-25): flicker on the bulb / enemy fireman (the
half-done plot uncovered between hooks: fixed by the entry hook), no mask (added). 400d0d11: corruption
in room 5 (the ISR's plot inside a main-code plot; the plotter is not re-entrant: fixed by the
deferral). 53f2665e untested.
Not proven: the 21 graphics the RZX never draws (unit-tested only); a painted colour map in play.

## Toolkit: colour sheets show only the paintable pixels (2026-10-14)
coloursheet.write greys only the pixels the read-back uses; the rest of a box keeps the background
colour, which the read-back ignores. Old vs new code on the same figures: Midnight Resistance
painting sheet 14,818 pixels grey -> background (only those; the old code reproduces the reference
sheet pixel for pixel), reference sheet 17,866 (the same), layouts identical, untouched read-back =
the map with no ignored paint; Dizzy 1 sheets unchanged (every pixel in its boxes is paintable).
`selftest.py --tools` PASSED (+ 2 golden checks), `--canary` PASSED.

## Toolkit: two-stage tool-chain canary (2026-10-13)
`selftest.py --canary`: stage 1 Chuckie Egg rebuild (both MD5s) PASSED in 0.6 s. Negative control
(stage-1 MD5s forced wrong): stage 1 FAILED -> stage 2 ran (Midnight Resistance: profile = pinned
assembler output, both rebuild MD5s, 300-frame differential verify PASSED, 56 s) -> verdict "tool
chain works; the stage-1 fault is specific to chuckie_egg", exit 1. Full selftest runs with a
failed game call the same stage 2 (diagnose()).

## Toolkit: pinned sjasmplus + asm2profile (2026-10-12)
`python tools/asm2profile.py --check --all` with the pinned sjasmplus 1.24.0 (tag v1.24.0, commit
d379eeac): chuckie_egg, commando, everyones_a_wally, rainbow_islands IDENTICAL (every hook block
byte-for-byte, every exported symbol) - with the bundled static binary and with a fresh source
build of the tag. Negative checks: one extra NOP in wally_hooks.asm -> DIFFERS (blocks + 6
symbols named); an unknown --add-sym -> DIFFERS. Profiles gained only "assembled_with" (Commando
also "source"); no .nex changes (`selftest.py --smoke` PASSED). The full selftest now runs the
check first.

## Toolkit: analysis commands inspect / scan / isr / cost (2026-10-12)
`python selftest.py --tools` (~30 s) PASSED: inspect commando = 128K BASIC loader, USR 25088 /
25630, ROM 0 warning; chuckie = 48K, IM 2, no warning. scan commando start-up (free run SPACE, N,
from USR 25088, 400 frames) and RZX (300 frames): 0x5C00-0x60FF untouched. isr commando: reads the
interrupted IY (BIT 1 / SET 0 / RES 2 (IY+7)), not IX, stack switch at 25177; chuckie: handler
40092, no index-register reads. cost commando 39120 (1500 frames): 2577 calls, median 4477 T (=
the earlier one-off measurement), 10.4 % of frame time. Negative control: a data-flow model that
treats every IY use as a write fails the isr check. Inspect also checked by eye on Wally, Rainbow,
Spellbound (loader flagged), Crystal Kingdom. `selftest.py --smoke` PASSED; no .nex changes.
- 2026-10-12: asm/dizzy5_hooks.asm (no profile hooks section) assembled by the pinned sjasmplus =
  dizzy5.hook_code() for the Dizzy V profile, 227 bytes identical; now part of `selftest.py --tools`
  (negative check: one changed instruction -> FAIL).

## El Capitan Trueno (48K, contributor's prototype outside the toolkit) - 2026-10-14
Built by `trueno/build/make_nex.py` (the contributor's project, sent with this file; not a toolkit
engine yet: no profile and no evidence record - a record would make selftest rebuild it through the
toolkit). Recipe and facts: games/el_capitan_trueno.md.
- Inputs: `Capitan Trueno, El (1990)(Dinamic)(ES).z80` 15e128b05c471678d2f0fae2fbb8cedc (CRC32
  320337B0, title screen), `trueno1.rzx` d07fcc914f385aabfe42c4a5cbaf1bba (the contributor's play).
- `Trueno.nex` ca49e0f4c92da6fe96d71062c2ed15a3 (plain, `--tail 0xA6C9`) - boot sim OK (maintainer
  re-check 2026-10-14; v0.1.4 and main give the same file). SUPERSEDED: the contributor listed
  4b415b4c19cb4ff0c820fd2f79216cc7 here, but that is the DEFAULT-tail build (`auto` output, tail
  below SP above 0xC000), which fails the boot sim ('boot did not reach PC 61166').
- `Trueno_sprites.nex` a9befbb250a040734555ce80aea208b8 (altrom hooks + hook page 26, 328,192 bytes)
  - nextboot.check (boot sim) OK. Options (2026-10-14): `--en` (English texts) da3f1b0a1ba8226573c638bc06cb34d5, `--immortal` deaf4577f982991774d7aa17f60d1aab,
  both 867bda87225d060964772b36c0ed2aeb (--immortal changes one byte, 0x7A1F; --en the texts and the title redraw).
- Whole-RZX checks (build/check_*.py, C simulator): render order (no plot while a render waits for
  the copy), cover (every figure pixel the game changes lies under an opaque sprite pixel: 10,508
  renders, 0 uncovered), screen reads and buffer reads (no logic reads figure pixels), no-draw
  (RAM differs only in generated row code, unread restore-list bytes and dead stack).
- NOT done: the per-call differential verification of the hooks (registers + memory), unit tests,
  negative control (games/el_capitan_trueno.md recipe step 6).
- [MAME] MAME 0.289 (not hardware): the contributor played part 1 to the end with and without the immortality cheat
  (2026-10-13/14): sprites, depth, bushes and fix cells, pause menu, the dragon's energy bar, the
  access code screen, title menu, explosions, game over - all as wanted.
- Hardware: untested (the contributor expects no problems).
- Maintainer re-check (2026-10-14, from the contributor's archive): `build_all.py` rebuilds
  `Trueno_sprites.nex` a9befbb250a040734555ce80aea208b8 byte for byte, with their tk 0.1.4 AND with
  nexclash main; `make_nex.py --en / --immortal / --en --immortal` reproduce da3f1b0a / deaf4577 /
  867bda87. Inputs' MD5s as above. Files: specnext/reference/el_capitan_trueno/.
