"""Engine registry: which dedicated engine builds a snapshot (`nexclash.py auto`, cmd_auto).

A new engine adds ONE line here and its detector `is_<engine>` to nexclash/detectors.py (nothing in buildcore.py).
Order matters: the first engine whose detector accepts the snapshot builds it; snapshots no detector accepts go to
the generic TID / Dizzy path in buildcore.py.

Why separate files: every game's evidence depends on buildcore.py, so the dispatch line a new game used to add there
was a shared-code change, and `selftest.py --affected --verify` then replayed games (records.CANARIES) for a one-line
table entry. This file and detectors.py run no verification code - they only pick the module - so records.plan()
treats both as rebuild-only (REBUILD_ONLY: no canary replays): a wrong or missing entry or a detector that accepts
the wrong snapshot changes which engine builds a game, and the rebuild's MD5s catch that.
The detectors are in detectors.py, not in the engine modules, so a game's build runs the detectors of the engines
ahead of its own and imports ONLY the accepted engine's module (selftest --tools: dispatch_trace_check).
Keep it that way: a table and a loop, nothing else.
"""
import importlib

from . import detectors as D

# (module, detector (nexclash/detectors.py), extra condition on the auto arguments or None)
ENGINES = [
    ('robocop', D.is_robocop, None),                                    # RoboCop (Ocean, 128K), figures, shots and crosshair as sprites
    ('darkman', D.is_darkman, None),                                    # Ocean tape start, original graphics
    ('kosmos', D.is_kosmos, None),  # Atlantis shares its masked blitter with Heartbroken
    ('platoon', D.is_platoon, None),                                    # Platoon (128K), masked figures as sprites
    ('seymour', D.is_seymour, None),                                     # Seymour Goes to Hollywood (128K), packed tape start
    ('super_tank_simulator', D.is_super_tank_simulator, None),    # Super Tank Simulator (48K), tape target
    ('bravestarr', D.is_bravestarr, None),
    ('heartbroken', D.is_heartbroken, None),
    ('comando_tracer', D.is_comando_tracer, None),
    ('north_star', D.is_north_star, None),
    ('batman', D.is_batman, None),                                      # Batman (Ocean, 48K), original picture
    ('road_runner', D.is_road_runner, None),
    ('cisco_heat', D.is_cisco_heat, None),                               # Cisco Heat (128K), smooth engine
    ('winter_sports', D.is_winter_sports, None),                        # Winter Sports (48K), six tape events embedded; plain build
    ('yie_ar_kung_fu', D.is_yie_ar_kung_fu, None),                        # Yie Ar Kung-Fu, 128K edition
    ('stock_car_3d', D.is_stock_car_3d, None),                           # 3D Stock Car Championship (48K)
    ('alien_highway', D.is_alien_highway, None),                     # Alien Highway (48K), tape target
    ('highway_encounter', D.is_highway_encounter, None),             # Highway Encounter (48K), optional Enhanced
    ('exolon', D.is_exolon, None),                                   # Exolon (128K), optional Enhanced
    ('bruce_lee', D.is_bruce_lee, None),                                # Bruce Lee (48K), optional Enhanced
    ('movie', D.is_movie, None),                                       # Movie (48K), optional Enhanced
    ('hard_drivin', D.is_hard_drivin, None),                            # Hard Drivin' (128K), smoother 3D view
    ('head_over_heels', D.is_head_over_heels, None),                    # Head Over Heels (128K), optional Enhanced
    ('bubbler', D.is_bubbler, None),                                    # Bubbler (48K), optional Enhanced
    ('underwurlde', D.is_underwurlde, None),                              # Underwurlde (48K)
    ('martianoids', D.is_martianoids, None),                            # Martianoids (48K)
    ('gng', D.is_gng, None),                                            # Ghosts 'n Goblins (48K)
    ('quazatron', D.is_quazatron, None),                                  # Quazatron (48K): monochrome base, Colour set (nxc 1.5)
    ('rainbow_z80n_sky', D.is_rainbow_z80n_sky, None),                          # Rainbow Islands sky fix: opt-in rework of rainbow_z80n (NEXCLASH_REWORK)
    ('nodes_of_yesod', D.is_nodes_of_yesod, None),
    ('arc_of_yesod', D.is_arc_of_yesod, None),
    ('pyjamarama', D.is_pyjamarama, None),
    ('rainbow_z80n', D.is_rainbow_z80n, lambda a: getattr(a, 'engine', None) != 'rainbow'),  # Rainbow Islands (128K), Z80N
    ('rainbow', D.is_rainbow, None),                                      # Rainbow Islands: deprecated (--engine rainbow)
    ('wally2', D.is_wally2, lambda a: getattr(a, 'engine', None) != 'wally'),  # Everyone's a Wally, updated
    ('wally', D.is_wally, None),                                          # Everyone's a Wally (frozen: --engine wally)
    ('chuckie', D.is_chuckie, None),                                      # Chuckie Egg (48K)
    ('dan_dare', D.is_dan_dare, None),                                    # Dan Dare: Pilot of the Future (48K)
    ('rambo', D.is_rambo, None),                                          # Rambo (48K)
    ('ikari_warriors', D.is_ikari_warriors, None),                        # Ikari Warriors (48K)
    ('nemesis', D.is_nemesis, None),                                      # Nemesis the Warlock (48K)
    ('jetpac_v11', D.is_jetpac_v11, lambda a: getattr(a, 'altrom_fill', None) == 'whole'),  # Jet Pac v1.1: opt-in rework of jetpac
    ('jetpac', D.is_jetpac, None),                                        # Jetpac (16K)
    ('pssst', D.is_pssst, None),                                          # Pssst (16K): the game's own colours
    ('cookie', D.is_cookie, None),                                        # Cookie (16K): the game's own colours
    ('tranz_am', D.is_tranz_am, None),                                    # Tranz Am (16K): the game's own colours
    ('tid128_v11', D.is_tid128_v11, None),                                # opt-in shared-library rework
    ('tid128', D.is_tid128, None),                                        # Treasure Island Dizzy 128K: opt-in rework of dizzy_patch
    ('loderunner_v3', D.is_loderunner_v3, None),                          # Lode Runner 128K v1.1: opt-in rework of loderunner_v2 (NEXCLASH_REWORK)
    ('loderunner_v2', D.is_loderunner_v2, None),                          # Lode Runner 128K: opt-in rework of loderunner
    ('fwd128', D.is_fwd128, None),                                        # Fantasy World Dizzy 128K: opt-in rework of the generic TID build
    ('magicland128', D.is_magicland128, None),                            # Magicland Dizzy 128K: opt-in rework of the generic TID build
    ('yolk128', D.is_yolk128, None),                                      # Prince of the Yolkfolk 128K: opt-in rework of tid_mirror
    ('loderunner', D.is_loderunner, None),                                # Lode Runner (48K)
    ('commando', D.is_commando, None),                                    # Commando (128K)
    ('midres', D.is_midres, None),                                        # Midnight Resistance (128K)
    ('smashtv', D.is_smashtv, None),                                      # Smash TV (48K, BASIC loader)
    ('renegade_v12', D.is_renegade_v12, None),                            # Target Renegade v1.2: opt-in rework of renegade (NEXCLASH_REWORK)
    ('renegade', D.is_renegade, None),                                    # Target Renegade (128K, BASIC loader)
    ('matchday_v23', D.is_matchday_v23, lambda a: getattr(a, 'altrom_fill', None) == 'whole'),  # Match Day 2.3: painted look options over v2.1 (NEXCLASH_REWORK)
    ('matchday_v21', D.is_matchday_v21, lambda a: getattr(a, 'altrom_fill', None) == 'whole'),  # Match Day v2.1: speed pass of matchday_v2 (NEXCLASH_REWORK)
    ('matchday_v2', D.is_matchday_v2, lambda a: getattr(a, 'altrom_fill', None) == 'whole'),  # Match Day: opt-in rework of matchday
    ('matchday', D.is_matchday, None),                                    # Match Day (48K)
    ('cyclone', D.is_cyclone, None),                                      # Cyclone (48K)
    ('incredible_shrinking_fireman_add_GPT6_ASTRA', D.is_incredible_shrinking_fireman_add_GPT6_ASTRA, lambda a: getattr(a, 'z80', '').endswith('-add-GPT6_ASTRA.z80')),
    ('incredible_shrinking_fireman_add_opus', D.is_incredible_shrinking_fireman_add_opus, None),  # The Incredible Shrinking Fireman (48K)
    ('atic_atac_v14', D.is_atic_atac_v14, None),                          # Atic Atac v1.4: opt-in rework (v1.3 + pace limiter; NEXCLASH_REWORK)
    ('atic_atac_v13', D.is_atic_atac_v13, None),                          # Atic Atac v1.3: opt-in rework of atic_atac (NEXCLASH_REWORK)
    ('atic_atac', D.is_atic_atac, None),                                  # Atic Atac (48K)
    ('renegade128', D.is_renegade128, None),                              # Renegade (128K release)
    ('cauldron_v11', D.is_cauldron_v11, lambda a: getattr(a, 'altrom_fill', None) == 'whole'),  # Cauldron v1.1: opt-in rework of cauldron
    ('cauldron', D.is_cauldron, None),                                    # Cauldron (48K)
    ('nightshade', D.is_nightshade, None),                                # Nightshade (48K)
    ('knight_tyme', D.is_knight_tyme, None),                              # Knight Tyme (128K)
    ('stormbringer', D.is_stormbringer, None),                            # Stormbringer (128K): Knight Tyme engine relocated
    ('spellbound_magic_knight', D.is_spellbound_magic_knight, None),      # Spellbound (128K, Magic Knight 2)
    ('crystal_kingdom_dizzy_sprites', D.is_crystal_kingdom_dizzy_sprites, None),  # Crystal Kingdom Dizzy (128K) sprites
    ('finders_keepers', D.is_finders_keepers, None),                      # Finders Keepers (48K, Magic Knight 1)
    ('three_weeks', D.is_three_weeks, None),                              # Three Weeks in Paradise (128K)
    ('starquake', D.is_starquake, None),                                  # Starquake (48K)
    ('lunar_jetman', D.is_lunar_jetman, None),                            # Lunar Jetman (48K)
    ('dynamite_dan', D.is_dynamite_dan, None),                            # Dynamite Dan (48K)
    ('monty_on_the_run', D.is_monty_on_the_run, None),                    # Monty on the Run (48K)
    ('sabre_wulf', D.is_sabre_wulf, None),                                # Sabre Wulf (48K)
    ('solomons_key', D.is_solomons_key, None),                            # Solomon's Key (48K)
    ('robin_of_the_wood', D.is_robin_of_the_wood, None),                  # Robin of the Wood (128K)
    ('cobra', D.is_cobra, None),                                          # Cobra (48K)
    ('heartland', D.is_heartland, None),                                  # Heartland (48K)
    ('gryzor', D.is_gryzor, None),                                        # Gryzor (48K)
    ('green_beret', D.is_green_beret, None),                              # Green Beret (48K)
    ('new_zealand_story', D.is_new_zealand_story, None),                  # The New Zealand Story (128K, tape set: --tape)
    ('ice_palace', D.is_ice_palace, None),                                # Beyond the Ice Palace (128K)
    ('pacmania', D.is_pacmania, None),                                    # Pac-Mania (128K)
    ('abu_simbel', D.is_abu_simbel, None),                                # Abu Simbel Profanation (48K)
    ('knight_lore', D.is_knight_lore, None),                              # Knight Lore (48K): default build; Enhanced needs private assets
    ('alien_8', D.is_alien_8, None),                                      # Alien 8 (48K): default and Enhanced
    ('gunfright', D.is_gunfright, None),                                  # Gunfright (48K): default and Enhanced
    ('army_moves', D.is_army_moves, None),                                # Army Moves (128K, both parts)
    ('game_over', D.is_game_over, None),                                  # Game Over (128K, both worlds)
    ('simpsons', D.is_simpsons, None),                                    # The Simpsons: Bart vs. the Space Mutants (128K, a level a snapshot)
    ('gauntlet', D.is_gauntlet, None),                                    # Gauntlet (128K snapshot of the 48K game): painted tile layer
    ('olli_and_lissa', D.is_olli_and_lissa, None),                        # Olli and Lissa (128K snapshot of the 48K game): figures as sprites
    ('olli_and_lissa_3', D.is_olli_and_lissa_3, None),                    # Olli and Lissa III (48K): figures staged from the draw list
    ('olli_and_lissa_2', D.is_olli_and_lissa_2, None),                    # Olli and Lissa II: Halloween (48K): default and Enhanced
    ('chase_hq', D.is_chase_hq, None),                                    # Chase H.Q. (128K): Speed, Enhanced in two sets (local art)
    ('auf_wiedersehen_monty', D.is_auf_wiedersehen_monty, None),          # Auf Wiedersehen Monty (128K): figures as sprites
    ('wanted_monty_mole', D.is_wanted_monty_mole, None),                    # Wanted! Monty Mole (48K)
    ('monty_is_innocent', D.is_monty_is_innocent, None),                  # Monty is Innocent (48K): figures as sprites
    ('moley_christmas', D.is_moley_christmas, None),                      # Moley Christmas (48K)
    ('atom_ant', D.is_atom_ant, None),                                    # Atom Ant (128K tape form): default and Enhanced
    ('silkworm', D.is_silkworm, None),                                    # Silkworm (128K): default and Enhanced
    ('ruff_and_reddy', D.is_ruff_and_reddy, None),                        # Ruff and Reddy (128K): default and Enhanced
    ('into_the_eagles_nest', D.is_into_the_eagles_nest, None),            # Into the Eagle's Nest (128K): default and Enhanced
    ('phantis', D.is_phantis, None),                                      # Phantis / Game Over 2 (48K, both parts): part 1 Enhanced (local table)
    ('father_christmas', D.is_father_christmas, None),                    # The Official Father Christmas Game (48K): level 1 figures on Layer 2
    ('comando_quatro', D.is_comando_quatro, None),                        # Comando Quatro (48K): figures on Layer 2
    ('gunrunner', D.is_gunrunner, None),                                  # Gunrunner (48K): default and Enhanced
    ('scooby_doo', D.is_scooby_doo, None),                                # Scooby Doo in the Castle Mystery (48K): default, Enhanced (local set)
    ('trantor', D.is_trantor, None),                                  # Trantor (48K Go!)
    ('booty', D.is_booty, None),                                          # Booty (48K): default and Enhanced
    ('page_pharaoh', D.is_page_pharaoh, None),                                    # Page and the Curse of the Pharaoh (48K): default and Enhanced
    ('mad_mix_2', D.is_mad_mix_2, None),                                  # Mad Mix 2 (128K): default, Enhanced stages 1-3 (local table)
    ('flying_shark', D.is_flying_shark, None),                            # Flying Shark (48K): Layer 2 outline
    ('jillys_farm', D.is_jillys_farm, None),                                   # Jilly's Farm Volume 1 - SokoBAArn! (48K): default and Enhanced
    ('that_sinking_feeling', D.is_that_sinking_feeling, None),                             # That Sinking Feeling (128K tape form): default and Enhanced
    ('jsw', D.is_jsw, None),                                              # Jet Set Willy (48K)
    ('altered_beast', D.is_altered_beast, None),                          # Altered Beast (128K)
    ('bomb_jack', D.is_bomb_jack, None),                                  # Bomb Jack (48K)
    ('double_dragon', D.is_double_dragon, None),                         # Double Dragon (128K, original TAP)
    ('manic_miner', D.is_manic_miner, None),                              # Manic Miner (48K)
    ('arkanoid', D.is_arkanoid, None),                                    # Arkanoid (48K)
    ('cybernoid', D.is_cybernoid, None),                                  # Cybernoid (48K)
    ('pentagram', D.is_pentagram, None),                                 # Pentagram (48K), original presentation + optional Enhanced
    ('elite_std', D.is_elite_std, None),                                  # Elite (48K, standard Firebird release): the original from its real start (M2)
    ('elite', D.is_elite, None),                                          # Elite (128K, the Russian hack): viewport on Layer 2 in colour, 50 fps
    ('great_escape', D.is_great_escape, None),                           # The Great Escape (48K), optional Enhanced
    ('jack_the_nipper', D.is_jack_the_nipper, None),                      # Jack the Nipper (48K)
    ('hysteria', D.is_hysteria, None),                                    # Hysteria: plain conversion; sprite timing diagnostic
    ('jack_the_nipper_2', D.is_jack_the_nipper_2, None),                  # Jack the Nipper II: Coconut Capers (128K)
    ('rick_dangerous', D.is_rick_dangerous, None),                        # Rick Dangerous (the 128K run)
    ('bubble_bobble', D.is_bubble_bobble, None),                          # Bubble Bobble (128K), figures as sprites over the ULA
    ('turrican_2', D.is_turrican_2, None),                                # Turrican II (128K, original TZX): all 11 levels
    ('fairlight', D.is_fairlight, None),                                  # Fairlight (128K): figures in colour on Layer 2
    ('rick_dangerous_2', D.is_rick_dangerous_2, None),                    # Rick Dangerous 2 (128K): figures as sprites, levels from memory
    ('match_day_2', D.is_match_day_2, None),                              # Match Day II (48K): every figure as sprites
    ('renegade_3', D.is_renegade_3, None),                                # Renegade III - The Final Chapter (128K)
    ('cauldron_2', D.is_cauldron_2, None),                                # Cauldron II (48K): sprites over the XOR figures
    ('cabal', D.is_cabal, None),                                          # Cabal (128K): every moving figure a sprite
    ('dynamite_dan_2', D.is_dynamite_dan_2, None),                        # Dynamite Dan II (48K): Dan as sprites
    ('impossamole', D.is_impossamole, None),                              # Impossamole (128K tape entry): glyph cells as sprites
    ('r_type', D.is_r_type, None),                                        # R-Type (128K): Layer 2 scroll, sprites, glide, intro (not verified)
    ('herbert', D.is_herbert, None),                                      # Herbert's Dummy Run (48K): default and Enhanced
    ('metabolis', D.is_metabolis, None),                                  # Metabolis (48K): figures as sprites, attribute shadow
    ('stormlord', D.is_stormlord, None),                                  # Stormlord (48K): the redraw's objects as sprites
    ('uridium', D.is_uridium, None),                                      # Uridium (48K): composed figures and shots as sprites
    ('fred', D.is_fred, None),                                            # Fred (48K, Spanish tape): cell-map figures as sprites
]


def find(snapshot, args=None):
    """-> the engine module that builds this snapshot, or None (generic path). Only the detectors of the engines
    ahead of the accepted one run; the accepted engine's module is imported after its detector said yes."""
    for name, detector, cond in ENGINES:
        if detector(snapshot) and (cond is None or cond(args)):
            return importlib.import_module('nexclash.' + name)
    return None
