"""Engine registry: which dedicated engine builds a snapshot (`nexclash.py auto`, cmd_auto).

A new engine adds ONE line here and its detector `is_<engine>` to nexclash/detectors.py (nothing in buildcore.py).
Order matters: the first engine whose detector accepts the snapshot builds it; snapshots no detector accepts go to
the generic TID / Dizzy path in buildcore.py.

Why separate files: every game's evidence depends on buildcore.py, so the dispatch line a new game used to add there
was a shared-code change, and `selftest.py --affected --verify` then replayed games (records.CANARIES) for a one-line
table entry. This file and detectors.py run no verification code - they only pick the module - so records.plan()
treats both as rebuild-only (REBUILD_ONLY: no canary replays): a wrong or missing entry or a detector that accepts
the wrong snapshot changes which engine builds a game, and the rebuild's MD5s catch that.
When no detector accepts a snapshot, nexclash/footprint.py may take it for the engine whose sites table it matches
byte for byte (another dump of a converted game); it never overrides a detector.
The detectors are in detectors.py, not in the engine modules, so a game's build runs the detectors of the engines
ahead of its own and imports ONLY the accepted engine's module (selftest --tools: dispatch_trace_check).
Keep it that way: a table and a loop, nothing else.
"""
import importlib

from . import detectors as D

# (module, detector (its name in nexclash/detectors.py), extra condition on the auto arguments or None)
ENGINES = [
    ('robocop', 'is_robocop', None),                                    # RoboCop (Ocean, 128K), figures, shots and crosshair as sprites
    ('darkman', 'is_darkman', None),                                    # Ocean tape start, original graphics
    ('kosmos', 'is_kosmos', None),  # Atlantis shares its masked blitter with Heartbroken
    ('platoon', 'is_platoon', None),                                    # Platoon (128K), masked figures as sprites
    ('seymour', 'is_seymour', None),                                     # Seymour Goes to Hollywood (128K), packed tape start
    ('super_tank_simulator', 'is_super_tank_simulator', None),    # Super Tank Simulator (48K), tape target
    ('bravestarr', 'is_bravestarr', None),
    ('heartbroken', 'is_heartbroken', None),
    ('comando_tracer', 'is_comando_tracer', None),
    ('north_star', 'is_north_star', None),
    ('batman', 'is_batman', None),                                      # Batman (Ocean, 48K), original picture
    ('road_runner', 'is_road_runner', None),
    ('cisco_heat', 'is_cisco_heat', None),                               # Cisco Heat (128K), smooth engine
    ('winter_sports', 'is_winter_sports', None),                        # Winter Sports (48K), six tape events embedded; plain build
    ('yie_ar_kung_fu', 'is_yie_ar_kung_fu', None),                        # Yie Ar Kung-Fu, 128K edition
    ('stock_car_3d', 'is_stock_car_3d', None),                           # 3D Stock Car Championship (48K)
    ('alien_highway', 'is_alien_highway', None),                     # Alien Highway (48K), tape target
    ('highway_encounter', 'is_highway_encounter', None),             # Highway Encounter (48K), optional Enhanced
    ('exolon', 'is_exolon', None),                                   # Exolon (128K), optional Enhanced
    ('bruce_lee', 'is_bruce_lee', None),                                # Bruce Lee (48K), optional Enhanced
    ('movie', 'is_movie', None),                                       # Movie (48K), optional Enhanced
    ('hard_drivin', 'is_hard_drivin', None),                            # Hard Drivin' (128K), smoother 3D view
    ('head_over_heels', 'is_head_over_heels', None),                    # Head Over Heels (128K), optional Enhanced
    ('bubbler', 'is_bubbler', None),                                    # Bubbler (48K), optional Enhanced
    ('underwurlde', 'is_underwurlde', None),                              # Underwurlde (48K)
    ('martianoids', 'is_martianoids', None),                            # Martianoids (48K)
    ('gng', 'is_gng', None),                                            # Ghosts 'n Goblins (48K)
    ('quazatron', 'is_quazatron', None),                                  # Quazatron (48K): monochrome base, Colour set (nxc 1.5)
    ('rainbow_z80n_sky', 'is_rainbow_z80n_sky', None),                          # Rainbow Islands sky fix: opt-in rework of rainbow_z80n (NEXCLASH_REWORK)
    ('nodes_of_yesod', 'is_nodes_of_yesod', None),
    ('arc_of_yesod', 'is_arc_of_yesod', None),
    ('pyjamarama', 'is_pyjamarama', None),
    ('rainbow_z80n', 'is_rainbow_z80n', lambda a: getattr(a, 'engine', None) != 'rainbow'),  # Rainbow Islands (128K), Z80N
    ('rainbow', 'is_rainbow', None),                                      # Rainbow Islands: deprecated (--engine rainbow)
    ('wally2', 'is_wally2', lambda a: getattr(a, 'engine', None) != 'wally'),  # Everyone's a Wally, updated
    ('wally', 'is_wally', None),                                          # Everyone's a Wally (frozen: --engine wally)
    ('chuckie', 'is_chuckie', None),                                      # Chuckie Egg (48K)
    ('dan_dare', 'is_dan_dare', None),                                    # Dan Dare: Pilot of the Future (48K)
    ('rambo', 'is_rambo', None),                                          # Rambo (48K)
    ('ikari_warriors', 'is_ikari_warriors', None),                        # Ikari Warriors (48K)
    ('nemesis', 'is_nemesis', None),                                      # Nemesis the Warlock (48K)
    ('jetpac_v11', 'is_jetpac_v11', lambda a: getattr(a, 'altrom_fill', None) == 'whole'),  # Jet Pac v1.1: opt-in rework of jetpac
    ('jetpac', 'is_jetpac', None),                                        # Jetpac (16K)
    ('pssst', 'is_pssst', None),                                          # Pssst (16K): the game's own colours
    ('cookie', 'is_cookie', None),                                        # Cookie (16K): the game's own colours
    ('tranz_am', 'is_tranz_am', None),                                    # Tranz Am (16K): the game's own colours
    ('tid128_v11', 'is_tid128_v11', None),                                # opt-in shared-library rework
    ('tid128', 'is_tid128', None),                                        # Treasure Island Dizzy 128K: opt-in rework of dizzy_patch
    ('loderunner_v3', 'is_loderunner_v3', None),                          # Lode Runner 128K v1.1: opt-in rework of loderunner_v2 (NEXCLASH_REWORK)
    ('loderunner_v2', 'is_loderunner_v2', None),                          # Lode Runner 128K: opt-in rework of loderunner
    ('fwd128', 'is_fwd128', None),                                        # Fantasy World Dizzy 128K: opt-in rework of the generic TID build
    ('magicland128', 'is_magicland128', None),                            # Magicland Dizzy 128K: opt-in rework of the generic TID build
    ('yolk128', 'is_yolk128', None),                                      # Prince of the Yolkfolk 128K: opt-in rework of tid_mirror
    ('loderunner', 'is_loderunner', None),                                # Lode Runner (48K)
    ('commando', 'is_commando', None),                                    # Commando (128K)
    ('midres', 'is_midres', None),                                        # Midnight Resistance (128K)
    ('smashtv', 'is_smashtv', None),                                      # Smash TV (48K, BASIC loader)
    ('renegade_v12', 'is_renegade_v12', None),                            # Target Renegade v1.2: opt-in rework of renegade (NEXCLASH_REWORK)
    ('renegade', 'is_renegade', None),                                    # Target Renegade (128K, BASIC loader)
    ('matchday_v23', 'is_matchday_v23', lambda a: getattr(a, 'altrom_fill', None) == 'whole'),  # Match Day 2.3: painted look options over v2.1 (NEXCLASH_REWORK)
    ('matchday_v21', 'is_matchday_v21', lambda a: getattr(a, 'altrom_fill', None) == 'whole'),  # Match Day v2.1: speed pass of matchday_v2 (NEXCLASH_REWORK)
    ('matchday_v2', 'is_matchday_v2', lambda a: getattr(a, 'altrom_fill', None) == 'whole'),  # Match Day: opt-in rework of matchday
    ('matchday', 'is_matchday', None),                                    # Match Day (48K)
    ('cyclone', 'is_cyclone', None),                                      # Cyclone (48K)
    ('incredible_shrinking_fireman_add_GPT6_ASTRA', 'is_incredible_shrinking_fireman_add_GPT6_ASTRA', lambda a: getattr(a, 'z80', '').endswith('-add-GPT6_ASTRA.z80')),
    ('incredible_shrinking_fireman_add_opus', 'is_incredible_shrinking_fireman_add_opus', None),  # The Incredible Shrinking Fireman (48K)
    ('atic_atac_v14', 'is_atic_atac_v14', None),                          # Atic Atac v1.4: opt-in rework (v1.3 + pace limiter; NEXCLASH_REWORK)
    ('atic_atac_v13', 'is_atic_atac_v13', None),                          # Atic Atac v1.3: opt-in rework of atic_atac (NEXCLASH_REWORK)
    ('atic_atac', 'is_atic_atac', None),                                  # Atic Atac (48K)
    ('renegade128', 'is_renegade128', None),                              # Renegade (128K release)
    ('cauldron_v11', 'is_cauldron_v11', lambda a: getattr(a, 'altrom_fill', None) == 'whole'),  # Cauldron v1.1: opt-in rework of cauldron
    ('cauldron', 'is_cauldron', None),                                    # Cauldron (48K)
    ('nightshade', 'is_nightshade', None),                                # Nightshade (48K)
    ('knight_tyme', 'is_knight_tyme', None),                              # Knight Tyme (128K)
    ('stormbringer', 'is_stormbringer', None),                            # Stormbringer (128K): Knight Tyme engine relocated
    ('spellbound_magic_knight', 'is_spellbound_magic_knight', None),      # Spellbound (128K, Magic Knight 2)
    ('crystal_kingdom_dizzy_sprites', 'is_crystal_kingdom_dizzy_sprites', None),  # Crystal Kingdom Dizzy (128K) sprites
    ('finders_keepers', 'is_finders_keepers', None),                      # Finders Keepers (48K, Magic Knight 1)
    ('three_weeks', 'is_three_weeks', None),                              # Three Weeks in Paradise (128K)
    ('starquake', 'is_starquake', None),                                  # Starquake (48K)
    ('lunar_jetman', 'is_lunar_jetman', None),                            # Lunar Jetman (48K)
    ('dynamite_dan', 'is_dynamite_dan', None),                            # Dynamite Dan (48K)
    ('monty_on_the_run', 'is_monty_on_the_run', None),                    # Monty on the Run (48K)
    ('sabre_wulf', 'is_sabre_wulf', None),                                # Sabre Wulf (48K)
    ('solomons_key', 'is_solomons_key', None),                            # Solomon's Key (48K)
    ('robin_of_the_wood', 'is_robin_of_the_wood', None),                  # Robin of the Wood (128K)
    ('cobra', 'is_cobra', None),                                          # Cobra (48K)
    ('heartland', 'is_heartland', None),                                  # Heartland (48K)
    ('gryzor', 'is_gryzor', None),                                        # Gryzor (48K)
    ('green_beret', 'is_green_beret', None),                              # Green Beret (48K)
    ('new_zealand_story', 'is_new_zealand_story', None),                  # The New Zealand Story (128K, tape set: --tape)
    ('ice_palace', 'is_ice_palace', None),                                # Beyond the Ice Palace (128K)
    ('pacmania', 'is_pacmania', None),                                    # Pac-Mania (128K)
    ('abu_simbel', 'is_abu_simbel', None),                                # Abu Simbel Profanation (48K)
    ('knight_lore', 'is_knight_lore', None),                              # Knight Lore (48K): default build; Enhanced needs private assets
    ('alien_8', 'is_alien_8', None),                                      # Alien 8 (48K): default and Enhanced
    ('gunfright', 'is_gunfright', None),                                  # Gunfright (48K): default and Enhanced
    ('army_moves', 'is_army_moves', None),                                # Army Moves (128K, both parts)
    ('game_over', 'is_game_over', None),                                  # Game Over (128K, both worlds)
    ('simpsons', 'is_simpsons', None),                                    # The Simpsons: Bart vs. the Space Mutants (128K, a level a snapshot)
    ('gauntlet', 'is_gauntlet', None),                                    # Gauntlet (128K snapshot of the 48K game): painted tile layer
    ('olli_and_lissa', 'is_olli_and_lissa', None),                        # Olli and Lissa (128K snapshot of the 48K game): figures as sprites
    ('olli_and_lissa_3', 'is_olli_and_lissa_3', None),                    # Olli and Lissa III (48K): figures staged from the draw list
    ('olli_and_lissa_2', 'is_olli_and_lissa_2', None),                    # Olli and Lissa II: Halloween (48K): default and Enhanced
    ('chase_hq', 'is_chase_hq', None),                                    # Chase H.Q. (128K): Speed, Enhanced in two sets (local art)
    ('auf_wiedersehen_monty', 'is_auf_wiedersehen_monty', None),          # Auf Wiedersehen Monty (128K): figures as sprites
    ('wanted_monty_mole', 'is_wanted_monty_mole', None),                    # Wanted! Monty Mole (48K)
    ('monty_is_innocent', 'is_monty_is_innocent', None),                  # Monty is Innocent (48K): figures as sprites
    ('moley_christmas', 'is_moley_christmas', None),                      # Moley Christmas (48K)
    ('atom_ant', 'is_atom_ant', None),                                    # Atom Ant (128K tape form): default and Enhanced
    ('silkworm', 'is_silkworm', None),                                    # Silkworm (128K): default and Enhanced
    ('ruff_and_reddy', 'is_ruff_and_reddy', None),                        # Ruff and Reddy (128K): default and Enhanced
    ('into_the_eagles_nest', 'is_into_the_eagles_nest', None),            # Into the Eagle's Nest (128K): default and Enhanced
    ('phantis', 'is_phantis', None),                                      # Phantis / Game Over 2 (48K, both parts): part 1 Enhanced (local table)
    ('father_christmas', 'is_father_christmas', None),                    # The Official Father Christmas Game (48K): level 1 figures on Layer 2
    ('comando_quatro', 'is_comando_quatro', None),                        # Comando Quatro (48K): figures on Layer 2
    ('gunrunner', 'is_gunrunner', None),                                  # Gunrunner (48K): default and Enhanced
    ('scooby_doo', 'is_scooby_doo', None),                                # Scooby Doo in the Castle Mystery (48K): default, Enhanced (local set)
    ('trantor', 'is_trantor', None),                                  # Trantor (48K Go!)
    ('booty', 'is_booty', None),                                          # Booty (48K): default and Enhanced
    ('page_pharaoh', 'is_page_pharaoh', None),                                    # Page and the Curse of the Pharaoh (48K): default and Enhanced
    ('mad_mix_2', 'is_mad_mix_2', None),                                  # Mad Mix 2 (128K): default, Enhanced stages 1-3 (local table)
    ('flying_shark', 'is_flying_shark', None),                            # Flying Shark (48K): Layer 2 outline
    ('jillys_farm', 'is_jillys_farm', None),                                   # Jilly's Farm Volume 1 - SokoBAArn! (48K): default and Enhanced
    ('that_sinking_feeling', 'is_that_sinking_feeling', None),                             # That Sinking Feeling (128K tape form): default and Enhanced
    ('jsw', 'is_jsw', None),                                              # Jet Set Willy (48K)
    ('altered_beast', 'is_altered_beast', None),                          # Altered Beast (128K)
    ('bomb_jack', 'is_bomb_jack', None),                                  # Bomb Jack (48K)
    ('double_dragon', 'is_double_dragon', None),                         # Double Dragon (128K, original TAP)
    ('manic_miner', 'is_manic_miner', None),                              # Manic Miner (48K)
    ('arkanoid', 'is_arkanoid', None),                                    # Arkanoid (48K)
    ('cybernoid', 'is_cybernoid', None),                                  # Cybernoid (48K)
    ('pentagram', 'is_pentagram', None),                                 # Pentagram (48K), original presentation + optional Enhanced
    ('elite_std', 'is_elite_std', None),                                  # Elite (48K, standard Firebird release): the original from its real start (M2)
    ('elite', 'is_elite', None),                                          # Elite (128K, the Russian hack): viewport on Layer 2 in colour, 50 fps
    ('great_escape', 'is_great_escape', None),                           # The Great Escape (48K), optional Enhanced
    ('where_time_stood_still', 'is_where_time_stood_still', None),       # Where Time Stood Still (128K): figures as sprites, original pace
    ('jack_the_nipper', 'is_jack_the_nipper', None),                      # Jack the Nipper (48K)
    ('hysteria', 'is_hysteria', None),                                    # Hysteria: plain conversion; sprite timing diagnostic
    ('jack_the_nipper_2', 'is_jack_the_nipper_2', None),                  # Jack the Nipper II: Coconut Capers (128K)
    ('rick_dangerous', 'is_rick_dangerous', None),                        # Rick Dangerous (the 128K run)
    ('bubble_bobble', 'is_bubble_bobble', None),                          # Bubble Bobble (128K), figures as sprites over the ULA
    ('turrican_2', 'is_turrican_2', None),                                # Turrican II (128K, original TZX): all 11 levels
    ('fairlight', 'is_fairlight', None),                                  # Fairlight (128K): figures in colour on Layer 2
    ('rick_dangerous_2', 'is_rick_dangerous_2', None),                    # Rick Dangerous 2 (128K): figures as sprites, levels from memory
    ('match_day_2', 'is_match_day_2', None),                              # Match Day II (48K): every figure as sprites
    ('renegade_3', 'is_renegade_3', None),                                # Renegade III - The Final Chapter (128K)
    ('cauldron_2', 'is_cauldron_2', None),                                # Cauldron II (48K): sprites over the XOR figures
    ('cabal', 'is_cabal', None),                                          # Cabal (128K): every moving figure a sprite
    ('dynamite_dan_2', 'is_dynamite_dan_2', None),                        # Dynamite Dan II (48K): Dan as sprites
    ('impossamole', 'is_impossamole', None),                              # Impossamole (128K tape entry): glyph cells as sprites
    ('r_type', 'is_r_type', None),                                        # R-Type (128K): Layer 2 scroll, sprites, glide, intro (not verified)
    ('herbert', 'is_herbert', None),                                      # Herbert's Dummy Run (48K): default and Enhanced
    ('metabolis', 'is_metabolis', None),                                  # Metabolis (48K): figures as sprites, attribute shadow
    ('stormlord', 'is_stormlord', None),                                  # Stormlord (48K): the redraw's objects as sprites
    ('uridium', 'is_uridium', None),                                      # Uridium (48K): composed figures and shots as sprites
    ('fred', 'is_fred', None),                                            # Fred (48K, Spanish tape): cell-map figures as sprites
    ('abadia_del_crimen', 'is_abadia_del_crimen', None),                  # La Abadia del Crimen (128K): owner-plane figures as sprites
    ('lightforce', 'is_lightforce', None),                                # Light Force (48K): every masked figure as sprites
    ('dragontorc', 'is_dragontorc', None),                                # Dragontorc (48K): figures on Layer 2 from the shared plotter
    ('cybernoid_ii_the_revenge', 'is_cybernoid_ii_the_revenge', None),    # Cybernoid II: The Revenge (128K): every figure as sprites
    ('switchblade', 'is_switchblade', None),                              # Switchblade (48K): figures as sprites over the ULA (owner plane)
    ('uridium_plus', 'is_uridium_plus', None),                            # Uridium Plus (48K, Uridium with moved code): composed figures and shots as sprites
    ('galaxians', 'is_galaxians', None),                                  # Galaxians clone (48K): every XOR figure a sprite over the ULA
    ('match_point', 'is_match_point', None),                              # Match Point (48K): figures as sprites over the one masked plotter
    ('h_e_r_o', 'is_h_e_r_o', None),                                      # H.E.R.O. (48K): figures as sprites over the XOR plots
    ('el_misterio_del_nilo', 'is_el_misterio_del_nilo', None),            # El Misterio del Nilo (48K): composed figures as sprites
    ('international_karate', 'is_international_karate', None),                                                # International Karate (48K): the two fighters as sprites over the game's own scenery
    ('barbarian_the_ultimate_warrior', 'is_barbarian_the_ultimate_warrior', None),                  # Barbarian: The Ultimate Warrior (48K): every figure as sprites (two-plane scratch redirect)
    ('krakout', 'is_krakout', None),                                      # Krakout (48K): the figure records as sprites over the ULA
    ('who_dares_wins_ii', 'is_who_dares_wins_ii', None),                  # Who Dares Wins II (48K): OR plotter and XOR dot replaced by sprites, no clash
    ('druid', 'is_druid', None),                                          # Druid (48K): figures and shots as sprites over the ULA plots
    ('antiquity_jones', 'is_antiquity_jones', None),                                                  # Antiquity Jones (128K): the figures as sprites over the XOR plotter
    ('majikazo', 'is_majikazo', None),                                    # Majikazo (48K): every draw-phase figure a sprite
    ('kinetik', 'is_kinetik', None),                                           # Kinetik (48K game on a 128K snapshot): every figure as sprites over the game's own screen
    ('eugene_lord_of_the_bathroom', 'is_eugene_lord_of_the_bathroom', None),                        # Eugene - Lord of the Bathroom (128K snapshot of a 48K Manic Miner hack): every figure as sprites
    ('karnov', 'is_karnov', None),                                        # Karnov (48K): every plot-loop figure as sprites over the game's own buffer
    ('thunderbirds', 'is_thunderbirds', None),                            # Thunderbirds (128K): figure plots caught as per-slot ink, hardware sprites over the ULA
    ('sir_lancelot', 'is_sir_lancelot', None),                            # Sir Lancelot (48K): moving figures as sprites over the XOR plots
    ('three_weeks_in_paradise', 'is_three_weeks_in_paradise', None),      # Three Weeks in Paradise (48K): figures as sprites over the back buffer's blit
    ('la_espada_sagrada', 'is_la_espada_sagrada', None),                  # La Espada Sagrada (48K): every figure of the entity loop a sprite, tile pairs cached
    ('automania', 'is_automania', None),                                  # Automania (48K game on a 128K snapshot): every XOR figure a sprite over the ULA
    ('dingo', 'is_dingo', None),                                           # Dingo (48K): the monsters, Dingo and Ted as sprites over the game's own XOR plots
    ('snare', 'is_snare', None),                                                          # Snare (128K): the moving figures as hardware sprites (record-driven plotter hook)
    ('freddy_hardest', 'is_freddy_hardest', None),                         # Freddy Hardest (48K game on a 128K snapshot): the figures as hardware sprites
    ('jet_set_willy_2', 'is_jet_set_willy_2', None),                      # Jet Set Willy II (48K): guardians, arrows and Willy as sprites over the game's own back buffer
    ('the_sacred_armour_of_antiriad', 'is_the_sacred_armour_of_antiriad', None),   # The Sacred Armour of Antiriad (48K): colour map shadowed in a Next page
    ('way_of_the_tiger_1986_kixx', 'is_way_of_the_tiger_1986_kixx', None),   # Way of the Tiger (1986)(Kixx) (48K): the two fighters as sprites over the game's own scenery
    ('skool_daze', 'is_skool_daze', None),                                # Skool Daze (48K): the Skool engine, characters as sprites
    ('back_to_skool', 'is_back_to_skool', None),                          # Back to Skool (48K): the Skool design, every object a sprite
    ('navy_seals', 'is_navy_seals', None),                                # Navy SEALs (128K): every figure of the list drawer as sprites
]


def find(snapshot, args=None):
    """-> the engine module that builds this snapshot, or None (generic path). Only the detectors of the engines
    ahead of the accepted one run; the accepted engine's module is imported after its detector said yes."""
    for name, detector, cond in ENGINES:
        fn = getattr(D, detector, None)
        if fn is None:
            raise RuntimeError("engines.py row '%s' names detector %s, which nexclash/detectors.py does not define: "
                               "move the engine's is_%s there (its block, in table order)" % (name, detector, name))
        if fn(snapshot) and (cond is None or cond(args)):
            return importlib.import_module('nexclash.' + name)
    from . import footprint                     # no detector accepted: another dump of a converted game? (docs/EDITIONS.md)
    name = footprint.accepted(snapshot, ENGINES)
    return importlib.import_module('nexclash.' + name) if name else None
