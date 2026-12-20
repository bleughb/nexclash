"""Engine detectors: which dedicated engine accepts a snapshot (`engines.find`, nexclash/engines.py).

One block per engine, in the order of the engine table. A detector is a per-game signature by nature: it is
self-contained, labelled by its engine, and shares nothing with another game's detector except the helpers
named in the imports below (profile reader, snapshot views, the dizzy / identify code a few detectors call).
The engine modules hold the build code and are imported only AFTER their detector accepted a snapshot, so
no other engine's code runs when a game is built: this file, its imports and the engine's own closure are
the whole dispatch dependency of a game (records.py: DISPATCH_MODULES; rebuild-only like engines.py).

Names are `<engine>_<name>` for an engine's helpers and constants, `is_<engine>` for its detector. An engine
module that also uses one of these names (its profile reader, a signature table) imports it from here, so
there is one copy. Keep this file free of build code: nothing here may need an engine module.
"""
from hashlib import sha256
from pathlib import Path
import json
import os
import re

from . import build
from . import dizzy_patch
from . import enginekit
from . import z80tonex
from .identify import identify
from .nextmodel import mem64
from .simrun import addr_view


# ----------------------------------------------------------------------------
# robocop  (is_robocop)
# ----------------------------------------------------------------------------

robocop_RECORD = 'robocop'


def robocop_load_profile():
    return enginekit.load_profile(robocop_RECORD)


def is_robocop(snap):
    try:
        return enginekit.signature_matches(snap, robocop_load_profile(), '128K')
    except FileNotFoundError:
        return False


# ----------------------------------------------------------------------------
# darkman  (is_darkman)
# ----------------------------------------------------------------------------

def darkman_load_profile():
    return enginekit.load_profile('darkman')


def is_darkman(snap):
    if snap.machine != '128K' or snap.pc != 0xBF2F:
        return False
    return all(bytes(snap.memory[s['addr']:s['addr'] + len(s['bytes'])//2]).hex() == s['bytes']
               for s in darkman_load_profile()['signature'])


# ----------------------------------------------------------------------------
# kosmos  (is_kosmos)
# ----------------------------------------------------------------------------

def is_kosmos(snapshot):
    if snapshot.machine != '48K':
        return False
    # Heartbroken has the same blitter. Check Kosmos-specific dispatcher,
    # update-loop and star-plot callers before selecting this engine.
    sites = ((0xa7f7, '210f00'), (0xbb33, '2100e7cdddf8'),
             (0xb04d, 'cd59fa'), (0xce6c, 'cddf22'))
    return all(bytes(snapshot.memory[pc:pc + len(code) // 2]) == bytes.fromhex(code)
               for pc, code in sites)


# ----------------------------------------------------------------------------
# platoon  (is_platoon)
# ----------------------------------------------------------------------------

# (overlay, address, original bytes, hook symbol). Overlay None = resident code.
platoon_SITES = (
    (None, 0x6876, "F48268", "isr_h"),
    (0, 0x82F9, "F5F53A995F", "h_82f9"),
    (0, 0x7BF9, "DD7E00FECB", "h_7bf9"),
    (0, 0x812A, "F3ED738481", "h_c0"),
    (0, 0x856C, "2147583E09", "h_panel"),
    (1, 0x8BA6, "F5212383", "h_8ba6"),
    (1, 0x8A7C, "F3ED73D48A", "h_c1"),
    (1, 0x851F, "06090EFFEDA0", "h_851f"),
    (2, 0x84ED, "CDF284FBC9", "h_84ed"),
    (2, 0x8659, "CD5E86FBC9", "h_8659"),
    (2, 0x7A6A, "CD6F7AFBC9", "h_7a6a"),
    (2, 0x88E4, "ED733D8931", "h_c2"),
)


def platoon_load_profile():
    return enginekit.load_profile('platoon')


def platoon__section_slots(snap):
    """(overlay in place, overlay stored from bank 3) from the game's own table at 0x704B / 0x704C."""
    return snap.banks[5][0x304B], snap.banks[5][0x304C]


def platoon__locate(snap, overlay, addr):
    """(bank, offset) of a code byte: in place for the loaded overlay and resident code, else in the banks
    the exchange keeps it in (3/4 for the overlay named at 0x704C, 6/7 for the other)."""
    here, low = platoon__section_slots(snap)
    if overlay is None or overlay == here or not 0x7100 <= addr < 0xE680:
        return {0x4000: 5, 0x8000: 2, 0xC000: 0}[addr & 0xC000], addr & 0x3FFF
    bank = 3 if overlay == low else 6
    off = addr - 0x7100
    return bank + off // 0x4000, off % 0x4000


def platoon_read(snap, overlay, addr, n):
    out = bytearray()
    while n:
        bank, off = platoon__locate(snap, overlay, addr)
        k = min(n, 0x4000 - off)
        out += bytes(snap.banks[bank][off:off + k])
        addr, n = addr + k, n - k
    return bytes(out)


def is_platoon(snap):
    """128K and the profile's signature at the jungle figure routine (z80tonex.Z80Snapshot or skoolkit's)."""
    sig = platoon_load_profile()["signature"]
    addr, code = int(sig["addr"], 16), bytes.fromhex(sig["bytes"])
    if hasattr(snap, "is128") and hasattr(snap, "banks"):
        if not snap.is128:
            return False
        return bytes(snap.banks[2][addr - 0x8000:addr - 0x8000 + len(code)]) == code and all(
            platoon_read(snap, ov, a, len(bytes.fromhex(old))) == bytes.fromhex(old) for ov, a, old, _ in platoon_SITES)
    if getattr(snap, "machine", "48K") == "48K":
        return False
    return bytes(snap.memory[addr:addr + len(code)]) == code


# ----------------------------------------------------------------------------
# seymour  (is_seymour)
# ----------------------------------------------------------------------------

seymour_RECORD = 'seymour'


seymour_START_PC = 0x80A4


def seymour_load_profile():
    return enginekit.load_profile(seymour_RECORD)


def is_seymour(snap):
    """The start state (PC 0x80A4, the loader copied to 0x8000) or the unpacked game (the plot entry)."""
    if getattr(snap, 'machine', '') != '128K':
        return False
    m = snap.memory
    try:
        if snap.pc == seymour_START_PC and bytes(m[0x8000:0x8003]) == bytes.fromhex('e5dde1') \
                and bytes(m[0x816F:0x8172]) == bytes.fromhex('2180a9'):
            return True
        return enginekit.signature_matches(snap, seymour_load_profile(), '128K')
    except (IndexError, KeyError, FileNotFoundError):
        return False


# ----------------------------------------------------------------------------
# super_tank_simulator  (is_super_tank_simulator)
# ----------------------------------------------------------------------------

super_tank_simulator_START_PC = 0x6000               # the tape's 62-byte loader


def super_tank_simulator_load_profile():
    return enginekit.load_profile('super_tank_simulator')


def is_super_tank_simulator(snap):
    """The start state (PC 0x6000, the 62-byte loader: two CALL 0x0556 through 0x6034) or the loaded game (the
    plotter entry, the profile's signature)."""
    if getattr(snap, 'machine', '48K') not in ('48K', None) and getattr(snap, 'is128', False):
        return False
    m = snap.memory
    try:
        if snap.pc == super_tank_simulator_START_PC and bytes(m[0x6034:0x6037]) == b'\xcd\x56\x05' \
                and bytes(m[0x6031:0x6034]) == b'\xc3\x45\x90':
            return True
        sg = super_tank_simulator_load_profile()['signature']
        return bytes(m[sg['addr']:sg['addr'] + len(bytes.fromhex(sg['bytes']))]) == bytes.fromhex(sg['bytes']) \
            and bytes(m[0x946E:0x9471]) == b'\xf3\xed\x73'
    except (IndexError, KeyError, FileNotFoundError):
        return False


# ----------------------------------------------------------------------------
# bravestarr  (is_bravestarr)
# ----------------------------------------------------------------------------

def bravestarr_load_profile():
    return enginekit.load_profile('bravestarr_render')


def is_bravestarr(snap):
    if getattr(snap, 'machine', '') != '128K' or snap.pc != 0x5bad:
        return False
    signature = bravestarr_load_profile()['signature']
    start = int(signature['address'], 16)
    expected = bytes.fromhex(signature['hex'])
    return bytes(snap.memory[start:start+len(expected)]) == expected


# ----------------------------------------------------------------------------
# heartbroken  (is_heartbroken)
# ----------------------------------------------------------------------------

def is_heartbroken(snap):
    if getattr(snap, 'is128', False) or getattr(snap, 'machine', '48K') != '48K':
        return False
    signature = bytes.fromhex('21005be5af47772310fcd1')
    if hasattr(snap, 'memory'):
        return bytes(snap.memory[0xe700:0xe700+len(signature)]) == signature
    return snap.banks[0][0x2700:0x2700+len(signature)] == signature


# ----------------------------------------------------------------------------
# comando_tracer  (is_comando_tracer)
# ----------------------------------------------------------------------------

def comando_tracer_load_profile():
    return enginekit.load_profile('comando_tracer')


def is_comando_tracer(snap):
    if getattr(snap, 'is128', False) or getattr(snap, 'machine', '48K') != '48K':
        return False
    sig = comando_tracer_load_profile()['signature']
    address, test = int(sig['address'], 16), bytes.fromhex(sig['bytes'])
    if hasattr(snap, 'memory'):
        return bytes(snap.memory[address:address+len(test)]) == test
    offset = address % 16384
    return snap.banks[2][offset:offset+len(test)] == test


# ----------------------------------------------------------------------------
# north_star  (is_north_star)
# ----------------------------------------------------------------------------

# Address, whole displaced sequence, branch kind, destination.
north_star_SITES = (
    (0xFB23, "26006c545c", 0xC3, "g_pad"),
    (0xFB2A, "16402680", 0xC3, "g_begin"),
    (0xFC4D, "e1d1c1", 0xC3, "g_finish"),
    (0xA642, "01ff20", 0xC3, "g_pose"),
    (0xC589, "cd31c4", 0xCD, "g_name"),
    (0xC06C, "218f40", 0xC3, "g_wipe"),
    (0xC080, "c3c0bb", 0xC3, "g_wipe_end"),
    (0xC32C, "cd2fc4", 0xCD, "g_final"),
)


def north_star_load_profile():
    return enginekit.load_profile('north_star')


def is_north_star(snap):
    if snap.machine != "48K":
        return False
    signature = north_star_load_profile()["signature"]
    addr = signature["addr"]
    code = bytes.fromhex(signature["bytes"])
    if bytes(snap.memory[addr : addr + len(code)]) != code:
        return False
    # Two independent native paths distinguish this from other LDI copiers.
    return all(
        bytes(snap.memory[pc : pc + len(bytes.fromhex(old))]) == bytes.fromhex(old) for pc, old, _, _ in north_star_SITES
    )


# ----------------------------------------------------------------------------
# batman  (is_batman)
# ----------------------------------------------------------------------------

def batman_load_profile():
    return enginekit.load_profile('batman')


def is_batman(snap):
    if snap.machine != '48K' or snap.memory[0x8E1D] != 0xE9:
        return False
    return all(bytes(snap.memory[s['addr']:s['addr'] + len(s['bytes']) // 2]).hex() == s['bytes']
               for s in batman_load_profile()['signature'])


# ----------------------------------------------------------------------------
# road_runner  (is_road_runner)
# ----------------------------------------------------------------------------

def road_runner_load_profile():
    return enginekit.load_profile('road_runner')


def is_road_runner(snap):
    signature = road_runner_load_profile()["signature"]
    start = signature["addr"]
    match = bytes.fromhex(signature["bytes"])
    return snap.machine == "128K" and bytes(addr_view(snap)[start : start + len(match)]) == match


# ----------------------------------------------------------------------------
# cisco_heat  (is_cisco_heat)
# ----------------------------------------------------------------------------

def cisco_heat_load_profile(name='cisco_heat'):
    return enginekit.load_profile(name)


def cisco_heat__sig():
    return {int(a, 16): bytes.fromhex(v) for a, v in cisco_heat_load_profile()['signature'].items()}


def cisco_heat__read(banks, port7ffd, a):
    bank = 5 if 0x4000 <= a < 0x8000 else 2 if 0x8000 <= a < 0xC000 else port7ffd & 7
    return banks[bank][a & 0x3FFF]


def is_cisco_heat(snap):
    """128K and the profile's signature bytes (zt.Z80Snapshot or skoolkit's Snapshot)."""
    banks = getattr(snap, 'banks', None)
    try:
        if banks is not None and hasattr(snap, 'is128'):
            if not snap.is128:
                return False
            return all(bytes(cisco_heat__read(banks, snap.port7ffd, a + i) for i in range(len(v))) == v for a, v in cisco_heat__sig().items())
        if getattr(snap, 'machine', '48K') == '48K':
            return False
        return all(bytes(snap.memory[a:a + len(v)]) == v for a, v in cisco_heat__sig().items())
    except (KeyError, TypeError, IndexError, AttributeError):
        return False


# ----------------------------------------------------------------------------
# winter_sports  (is_winter_sports)
# ----------------------------------------------------------------------------

def winter_sports_load_profile():
    return enginekit.load_profile('winter_sports')


def is_winter_sports(snap):
    if snap.machine != '48K':
        return False
    return all(bytes(snap.memory[s['addr']:s['addr'] + len(s['bytes']) // 2]).hex() == s['bytes']
               for s in winter_sports_load_profile()['signature'])


# ----------------------------------------------------------------------------
# yie_ar_kung_fu  (is_yie_ar_kung_fu)
# ----------------------------------------------------------------------------

yie_ar_kung_fu_SIG = (0xB3F9, bytes.fromhex('01fd7f'))


def is_yie_ar_kung_fu(snap):
    a, b = yie_ar_kung_fu_SIG
    try:
        m = snap.ram(-1)
    except Exception:
        return False
    if len(m) != 0x20000:
        return False
    bank2 = snap.memory.banks[2]
    return bytes(bank2[a - 0x8000:a - 0x8000 + len(b)]) == b and bytes(bank2[0xB4EC - 0x8000:0xB4EF - 0x8000]) == bytes.fromhex('cdd8b5')


# ----------------------------------------------------------------------------
# stock_car_3d  (is_stock_car_3d)
# ----------------------------------------------------------------------------

def stock_car_3d_load_profile():
    return enginekit.load_profile('3d_stock_car_championship')


def is_stock_car_3d(snap):
    try:
        return enginekit.signature_matches(snap, stock_car_3d_load_profile(), '48K')
    except FileNotFoundError:
        return False


# ----------------------------------------------------------------------------
# alien_highway  (is_alien_highway)
# ----------------------------------------------------------------------------

def alien_highway_load_profile():
    return enginekit.load_profile('alien_highway')


def is_alien_highway(snap):
    if getattr(snap, 'is128', False) or getattr(snap, 'machine', '48K') != '48K':
        return False
    signature = alien_highway_load_profile()['signature']
    address = int(signature['address'], 16)
    expected = bytes.fromhex(signature['hex'])
    if hasattr(snap, 'memory'):
        return bytes(snap.memory[address:address + len(expected)]) == expected
    return snap.banks[2][address - 0x8000:address - 0x8000 + len(expected)] == expected


# ----------------------------------------------------------------------------
# highway_encounter  (is_highway_encounter)
# ----------------------------------------------------------------------------

def is_highway_encounter(snap):
    if getattr(snap, 'is128', False) or getattr(snap, 'machine', '48K') != '48K':
        return False
    memory = getattr(snap, 'memory', None)
    if memory is not None:              # SkoolKit: by address. Its bank for 0xC000 is 0 for a version 1 .z80 and 1 for
        entry = memory[0xF260:0xF276]   # versions 2 and 3, so banks[0] is None there (Atic Atac, Starquake)
    else:                               # z80tonex.Z80Snapshot: the 48K's top 16K is its bank 0
        bank = (getattr(snap, 'banks', None) or {}).get(0)
        entry = bank[0x3260:0x3276] if bank else b''
    return bytes(entry) == bytes.fromhex('f33100002160f111005b010001edb03ef9ed4fc3e0b0')


# ----------------------------------------------------------------------------
# exolon  (is_exolon)
# ----------------------------------------------------------------------------

exolon_SITES={0x9e85:(bytes.fromhex("3A989E"),"padding_in",0x9e88),0x9e8a:(bytes.fromhex("D0473E1090"),"padding_branch",0x9e8f),0x9e95:(bytes.fromhex("10FBC9"),"padding_next",0x9e98),0x9e92:(bytes.fromhex("CDFB92"),"dummy_effect",0x9e95),0x7ce7:(bytes.fromhex("E1D1C1"),"paint_exit",0x7cea),0xb04b:(bytes.fromhex("0E0021FF5A"),"clear_all",0xb050),0xb061:(bytes.fromhex("0E00210058"),"clear_play",0xb066),0x76da:(b'\xf5\xc5\xd5','large_in',0x76dd),0x795c:(b'\xf5\xc5\xd5','small_in',0x795f),0x92fb:(b'\xf5\xc5\xd5','effect_in',0x92fe),0x7897:(b'\xe1\xdd\xe1','large_exit',0x789a),0x7ab0:(b'\xe1\xdd\xe1','small_exit',0x7ab3),0x935d:(b'\xe1\xd1\xc1','effect_exit',0x9360)}
exolon_SITES.update({0x8333:(bytes.fromhex('D1E1C1'),'bullet_exit',0x8336),0x906c:(bytes.fromhex('E1D1C1'),'cannon_exit',0x906f)})


def is_exolon(snap):
 from .simrun import addr_view
 m=addr_view(snap)
 return getattr(snap,'machine','')=='128K' and all(bytes(m[a:a+len(old)])==old for a,(old,_,_)in exolon_SITES.items())


# ----------------------------------------------------------------------------
# bruce_lee  (is_bruce_lee)
# ----------------------------------------------------------------------------

bruce_lee_SITES={0xC7D2:(bytes.fromhex('dd211ccb'),'h_commit',0xC7D6),
       0xCAC0:(bytes.fromhex('21ddfc'),'h_gameover',0xCAC3),
       0xC1F8:(bytes.fromhex('214060'),'h_roomdraw',0xC216),
       0xC2EC:(bytes.fromhex('dd7e0a'),'h_copy',None),
       0xC2AC:(bytes.fromhex('af320bfe'),'h_full',0xC2B0),
       0xC3CB:(bytes.fromhex('dde5e1'),'h_plot',0xC3CE),
       0xC2B8:(bytes.fromhex('2aa8fe'),'h_tile',0xC2BB),
       0xD636:(bytes.fromhex('e511005d'),'h_lantern',0xD63A),
       0xC16E:(bytes.fromhex('f33a03fe'),'h_room',0xC172),
       0xC4BD:(bytes.fromhex('3e07320b60'),'h_title',0xC4C2)}


bruce_lee_IRQ_ENTRY=bytes.fromhex('f5c5d5')


def is_bruce_lee(snap):
    if getattr(snap,'is128',False)or getattr(snap,'machine','48K')!='48K':return False
    peek=snap.read if hasattr(snap,'read')else lambda a:snap.memory[a]
    return (bytes(peek(0xC003+i)for i in range(3))==bruce_lee_IRQ_ENTRY and
            all(bytes(peek(a+i)for i in range(len(old)))==old for a,(old,_,_)in bruce_lee_SITES.items()))


# ----------------------------------------------------------------------------
# movie  (is_movie)
# ----------------------------------------------------------------------------

def movie_load_profile():
    return enginekit.load_profile('movie')


def is_movie(snap):
    sig = movie_load_profile()['signature']
    if getattr(snap, 'machine', '') not in ('48K', '48K/128K'):
        return False
    memory = snap.memory() if callable(getattr(snap, 'memory', None)) else snap.memory
    return bytes(memory[sig['addr']:sig['addr'] + len(bytes.fromhex(sig['hex']))]) == bytes.fromhex(sig['hex'])


# ----------------------------------------------------------------------------
# hard_drivin  (is_hard_drivin)
# ----------------------------------------------------------------------------

hard_drivin__HERE = os.path.dirname(os.path.abspath(__file__))


# ----------------------------------------------------------------------------------------------------- profile
def hard_drivin__profile_path():
    for p in (os.path.join(hard_drivin__HERE, '..', 'docs', 'profiles', 'hard_drivin.json'),
              os.path.join(hard_drivin__HERE, 'hard_drivin.json')):
        if os.path.exists(p):
            return p
    raise FileNotFoundError('hard_drivin.json profile not found')


hard_drivin__PROF = []


def hard_drivin_load_profile():
    if not hard_drivin__PROF:
        hard_drivin__PROF.append(json.load(open(hard_drivin__profile_path())))
    return hard_drivin__PROF[0]


def is_hard_drivin(snap):
    try:
        if snap.machine == '48K':
            return False
        sg = hard_drivin_load_profile()['signature']
        a, b = sg['addr'], bytes.fromhex(sg['bytes'])
        if not 0x8000 <= a < 0xC000 - len(b):
            return False
        ram = snap.ram(-1)
        o = 2 * 0x4000 + a - 0x8000                # bank 2 at 0x8000
        return bytes(ram[o:o + len(b)]) == b
    except (FileNotFoundError, AttributeError, KeyError, ValueError, IndexError):
        return False


# ----------------------------------------------------------------------------
# head_over_heels  (is_head_over_heels)
# ----------------------------------------------------------------------------

head_over_heels_ENTRIES = (
    (0xA19A, '3A57A0', 'h_plot'), (0x7376, 'F5C5E5', 'normal_irq'),
    (0x9EF6, '3D87D9', 'h_shift'), (0x9F36, 'F13C08', 'h_shift_done'),
    (0xAECD, 'E5D5EB', 'h_mirror_three'), (0xAF09, 'E5D5EB', 'h_mirror_four'),
    (0x9ECE, 'D516B9', 'h_mirror_two'), (0xA339, '0E060602', 'h_xor'),
    (0xA279, '73230B', 'h_clear'), (0x81EE, 'EDB0E1', 'h_copy_forward'),
    (0x76DB, 'EDB8C9', 'h_copy_backward'), (0x9D6D, '3E04EDA0', 'h_edge'),
    (0x820D, '0EFC1813', 'h_crop'), (0x9DF8, 'D947EB', 'h_clear_column_one'),
    (0x9E07, 'D947EB', 'h_clear_column_two'), (0x9EAE, '477E12', 'h_stored_column_one'),
    (0x9EBC, '477E12', 'h_stored_column_two'), (0x9E57, '26006F', 'h_tiled_column_two'),
    (0x9E91, '26006F', 'h_tiled_column_one'), (0x9562, '7C2100B8', 'h_ui'),
    (0xA0B6, 'ED5354A0', 'h_render_begin'), (0x93E8, '2A52A0', 'h_display_copy'),
    (0xA59A, 'E5FDE1', 'h_player'))


def is_head_over_heels(snap):
    from .simrun import addr_view
    if getattr(snap, 'machine', '') not in ('128K', '+2', '+2A', '+3'):
        return False
    mem = addr_view(snap)
    return all(bytes(mem[pc:pc + len(bytes.fromhex(old))]) == bytes.fromhex(old)
               for pc, old, _ in head_over_heels_ENTRIES)


# ----------------------------------------------------------------------------
# bubbler  (is_bubbler)
# ----------------------------------------------------------------------------

bubbler__peek = enginekit.peek


def is_bubbler(snap):
    if getattr(snap, 'machine', '48K') != '48K' or getattr(snap, 'is128', False):
        return False
    try:
        peek = bubbler__peek(snap)
        expected = bytes.fromhex('21005e01b4917e2f77230b78b120f7c3005e')
        return bytes(peek(0xF000+i) for i in range(len(expected))) == expected
    except (AttributeError, KeyError, TypeError, IndexError):
        return False


# ----------------------------------------------------------------------------
# underwurlde  (is_underwurlde)
# ----------------------------------------------------------------------------

def underwurlde_load_profile():
    return enginekit.load_profile('underwurlde')


def is_underwurlde(snap):
    if len(snap.ram(-1)) != 49152:
        return False
    s = underwurlde_load_profile()['signature']
    want = bytes.fromhex(s['bytes'])
    ram = bytes(snap.ram(-1))
    return any(ram[s['addr'] + d - 16384:s['addr'] + d - 16384 + len(want)] == want for d in (0, 1))


# ----------------------------------------------------------------------------
# martianoids  (is_martianoids)
# ----------------------------------------------------------------------------

martianoids_SITES={0x99EF:(0xBF22,'h_open'),0x99FE:(0xA739,'h_close')}


martianoids__peek=enginekit.peek


def is_martianoids(snap):
    if getattr(snap,'machine','48K')!='48K' or getattr(snap,'is128',False):return False
    try:
        peek=martianoids__peek(snap)
        checks={0x9601:bytes.fromhex('f3310060ed56'),0xB2BC:bytes.fromhex('dd7e00876f260001a360'),
                **{a:b'\xcd'+z80tonex.w16(body) for a,(body,_) in martianoids_SITES.items()}}
        return all(bytes(peek(a+k) for k in range(len(v)))==v for a,v in checks.items())
    except (AttributeError,KeyError,TypeError,IndexError):return False


# ----------------------------------------------------------------------------
# gng  (is_gng)
# ----------------------------------------------------------------------------

def gng_load_profile():
    return enginekit.load_profile('ghosts_n_goblins')


def is_gng(snap):
    if len(snap.ram(-1)) != 49152:
        return False
    sig = gng_load_profile()['signature']
    b = bytes.fromhex(sig['bytes'])
    m = snap.memory
    return bytes(m[sig['addr'] + k] for k in range(len(b))) == b


# ----------------------------------------------------------------------------
# quazatron  (is_quazatron)
# ----------------------------------------------------------------------------

def quazatron_load_profile():
    return enginekit.load_profile('quazatron')


def is_quazatron(snap):
    """Quazatron's signature (B07D, the list drawer), 48K."""
    try:
        return enginekit.signature_matches(snap, quazatron_load_profile(), '48K')
    except FileNotFoundError:
        return False


# ----------------------------------------------------------------------------
# rainbow_z80n_sky  (is_rainbow_z80n_sky)
# ----------------------------------------------------------------------------

def rainbow_z80n_sky_load_profile():
    return enginekit.load_profile('rainbow_z80n')


def rainbow_z80n_sky_identify_rb(mem):
    """mem: 64K view with bank 0 at C000. True if the Rainbow Islands list walker is present."""
    sg = rainbow_z80n_sky_load_profile()['signature']
    a, sig = sg['addr'], bytes.fromhex(sg['bytes'])
    return bytes(mem[a:a + len(sig)]) == sig


def rainbow_z80n_sky_mem64(snap):
    """64K view of a SkoolKit 128K snapshot with bank 0 at C000 (where the engine code lives)."""
    b = snap.memory.banks
    return bytes(16384) + bytes(b[5]) + bytes(b[2]) + bytes(b[0])


def rainbow_z80n_sky_is_rainbow(snap):
    return snap.machine != '48K' and rainbow_z80n_sky_identify_rb(rainbow_z80n_sky_mem64(snap))


rainbow_z80n_sky_REWORK = 'rainbow_z80n_sky'             # NEXCLASH_REWORK value that opts in


def is_rainbow_z80n_sky(snap):
    """Rainbow Islands (is_rainbow) and the opt-in asked for: NEXCLASH_REWORK=rainbow_z80n_sky."""
    return os.environ.get('NEXCLASH_REWORK') == rainbow_z80n_sky_REWORK and rainbow_z80n_sky_is_rainbow(snap)


# ----------------------------------------------------------------------------
# nodes_of_yesod  (is_nodes_of_yesod)
# ----------------------------------------------------------------------------

def nodes_of_yesod_load_profile():
    return enginekit.load_profile('nodes_of_yesod')


def is_nodes_of_yesod(snap):
    try:
        sg = nodes_of_yesod_load_profile()['signature']
    except FileNotFoundError:
        return False
    if snap.machine != '128K':
        return False
    sig = bytes.fromhex(sg['bytes'])
    return bool(sig) and bytes(snap.memory[sg['addr']:sg['addr'] + len(sig)]) == sig


# ----------------------------------------------------------------------------
# arc_of_yesod  (is_arc_of_yesod)
# ----------------------------------------------------------------------------

def arc_of_yesod_load_profile():
    return enginekit.load_profile('arc_of_yesod')


def is_arc_of_yesod(snap):
    try:
        sg = arc_of_yesod_load_profile()['signature']
    except FileNotFoundError:
        return False
    if snap.machine != '128K':
        return False
    sig = bytes.fromhex(sg['bytes'])
    return bool(sig) and bytes(snap.memory[sg['addr']:sg['addr'] + len(sig)]) == sig


# ----------------------------------------------------------------------------
# pyjamarama  (is_pyjamarama)
# ----------------------------------------------------------------------------

def pyjamarama_load_profile():
    return enginekit.load_profile('pyjamarama')


def is_pyjamarama(snap):
    try:
        return enginekit.signature_matches(snap, pyjamarama_load_profile(), '48K')
    except FileNotFoundError:
        return False


# ----------------------------------------------------------------------------
# rainbow_z80n  (is_rainbow_z80n)
# ----------------------------------------------------------------------------

def rainbow_z80n_load_profile():
    return enginekit.load_profile('rainbow_z80n')


def rainbow_z80n_identify_rb(mem):
    """mem: 64K view with bank 0 at C000. True if the Rainbow Islands list walker is present."""
    sg = rainbow_z80n_load_profile()['signature']
    a, sig = sg['addr'], bytes.fromhex(sg['bytes'])
    return bytes(mem[a:a + len(sig)]) == sig


def rainbow_z80n_mem64(snap):
    """64K view of a SkoolKit 128K snapshot with bank 0 at C000 (where the engine code lives)."""
    b = snap.memory.banks
    return bytes(16384) + bytes(b[5]) + bytes(b[2]) + bytes(b[0])


def is_rainbow_z80n(snap):
    return snap.machine != '48K' and rainbow_z80n_identify_rb(rainbow_z80n_mem64(snap))


# ----------------------------------------------------------------------------
# rainbow  (is_rainbow)
# ----------------------------------------------------------------------------

rainbow__HERE = os.path.dirname(os.path.abspath(__file__))


def rainbow__profile_path():
    for p in (os.path.join(rainbow__HERE, '..', 'docs', 'profiles', 'rainbow_islands.json'),
              os.path.join(rainbow__HERE, 'rainbow_islands.json')):
        if os.path.exists(p):
            return p
    raise FileNotFoundError('rainbow_islands.json profile not found')


def rainbow_load_profile():
    return json.load(open(rainbow__profile_path()))


def rainbow_identify_rb(mem):
    """mem: 64K view with bank 0 at C000. True if the Rainbow Islands list walker is present."""
    sg = rainbow_load_profile()['signature']
    a, sig = sg['addr'], bytes.fromhex(sg['bytes'])
    return bytes(mem[a:a + len(sig)]) == sig


def is_rainbow(snap):
    return snap.machine != '48K' and rainbow_identify_rb(mem64(snap))


# ----------------------------------------------------------------------------
# wally2  (is_wally2)
# ----------------------------------------------------------------------------

def wally2_load_profile():
    return enginekit.load_profile('everyones_a_wally_updated')


def wally2_mem64(snap):
    b = snap.memory.banks
    return bytes(16384) + bytes(b[5]) + bytes(b[2]) + bytes(b[0])


def wally2_identify(mem):
    sg = wally2_load_profile()['signature']
    a, sig = sg['addr'], bytes.fromhex(sg['bytes'])
    return bytes(mem[a:a + len(sig)]) == sig


def is_wally2(snap):
    try:
        if snap.machine == '48K':
            return wally2_identify(bytes(snap.memory[0:65536]))      # the clean release: auto wraps it (to128)
        return wally2_identify(wally2_mem64(snap))
    except FileNotFoundError:
        return False


# ----------------------------------------------------------------------------
# wally  (is_wally)
# ----------------------------------------------------------------------------

wally__HERE = os.path.dirname(os.path.abspath(__file__))


def wally__profile_path():
    for p in (os.path.join(wally__HERE, '..', 'docs', 'profiles', 'everyones_a_wally.json'),
              os.path.join(wally__HERE, 'everyones_a_wally.json')):
        if os.path.exists(p):
            return p
    raise FileNotFoundError('everyones_a_wally.json profile not found')


def wally_load_profile():
    return json.load(open(wally__profile_path()))


def wally_identify_wally(mem):
    sg = wally_load_profile()['signature']
    a, sig = sg['addr'], bytes.fromhex(sg['bytes'])
    return bytes(mem[a:a + len(sig)]) == sig


def is_wally(snap):
    try:
        return snap.machine != '48K' and wally_identify_wally(mem64(snap))
    except FileNotFoundError:
        return False


# ----------------------------------------------------------------------------
# chuckie  (is_chuckie)
# ----------------------------------------------------------------------------

def chuckie_load_profile():
    return enginekit.load_profile('chuckie_egg')


def is_chuckie(snap):
    try:
        return enginekit.signature_matches(snap, chuckie_load_profile(), '48K')
    except FileNotFoundError:
        return False


# ----------------------------------------------------------------------------
# dan_dare  (is_dan_dare)
# ----------------------------------------------------------------------------

dan_dare_RECORD = 'dan_dare'


def dan_dare_load_profile():
    return enginekit.load_profile(dan_dare_RECORD)


def is_dan_dare(snap):
    try:
        return enginekit.signature_matches(snap, dan_dare_load_profile(), '48K')
    except FileNotFoundError:
        return False


# ----------------------------------------------------------------------------
# rambo  (is_rambo)
# ----------------------------------------------------------------------------

def rambo_load_profile():
    return enginekit.load_profile('rambo')


def is_rambo(snap):
    try:
        return enginekit.signature_matches(snap, rambo_load_profile(), '48K')
    except FileNotFoundError:
        return False


# ----------------------------------------------------------------------------
# ikari_warriors  (is_ikari_warriors)
# ----------------------------------------------------------------------------

ikari_warriors_SIG = (0x6D0E, bytes.fromhex('ed73b0e46f2600'))


def is_ikari_warriors(snap):
    ram = snap.ram(-1)
    if len(ram) != 0xC000:
        return False
    a, b = ikari_warriors_SIG
    return bytes(ram[a - 0x4000:a - 0x4000 + len(b)]) == b


# ----------------------------------------------------------------------------
# nemesis  (is_nemesis)
# ----------------------------------------------------------------------------

def nemesis_load_profile():
    return enginekit.load_profile('nemesis_the_warlock')


def is_nemesis(snap):
    try:
        return enginekit.signature_matches(snap, nemesis_load_profile(), '48K')
    except FileNotFoundError:
        return False


# ----------------------------------------------------------------------------
# jetpac_v11  (is_jetpac_v11)
# ----------------------------------------------------------------------------

def jetpac_v11_load_profile():
    return enginekit.load_profile('jetpac_v11')


def is_jetpac_v11(snap):
    try:
        return enginekit.signature_matches(snap, jetpac_v11_load_profile(), '48K')
    except FileNotFoundError:
        return False


# ----------------------------------------------------------------------------
# jetpac  (is_jetpac)
# ----------------------------------------------------------------------------

def jetpac_load_profile():
    return enginekit.load_profile('jetpac')


def is_jetpac(snap):
    try:
        return enginekit.signature_matches(snap, jetpac_load_profile(), '48K')
    except FileNotFoundError:
        return False


# ----------------------------------------------------------------------------
# pssst  (is_pssst)
# ----------------------------------------------------------------------------

pssst_SIGNATURE = (0x75D0, '79a728270dc5e51a2fa677132c10f8e1cd8575c1d979a7280f0dc5e51ab677132c10f9e1cd8575c1d918d5')


def is_pssst(snap):
    if getattr(snap, 'machine', '48K') != '48K':
        return False
    sig = bytes.fromhex(pssst_SIGNATURE[1])
    try:
        return bytes(snap.memory[pssst_SIGNATURE[0]:pssst_SIGNATURE[0] + len(sig)]) == sig
    except Exception:
        return False


# ----------------------------------------------------------------------------
# cookie  (is_cookie)
# ----------------------------------------------------------------------------

cookie_SIGNATURE = (0x763A, '79a728100dcd7176d979a728040dcdaf76d918ecd979a720f4d93a195f4f3a1a5fb1c8af32195fd9')


def is_cookie(snap):
    if getattr(snap, 'machine', '48K') != '48K':
        return False
    sig = bytes.fromhex(cookie_SIGNATURE[1])
    try:
        return bytes(snap.memory[cookie_SIGNATURE[0]:cookie_SIGNATURE[0] + len(sig)]) == sig
    except Exception:
        return False


# ----------------------------------------------------------------------------
# tranz_am  (is_tranz_am)
# ----------------------------------------------------------------------------

tranz_am_SIGNATURE = (0x7170, '79a728570de53a405e47ebd556235e23a728eaebaf298f10fcebe32fa6772c7a2fa6772c7b2fa677')


def is_tranz_am(snap):
    if getattr(snap, 'machine', '48K') != '48K':
        return False
    sig = bytes.fromhex(tranz_am_SIGNATURE[1])
    try:
        return bytes(snap.memory[tranz_am_SIGNATURE[0]:tranz_am_SIGNATURE[0] + len(sig)]) == sig
    except Exception:
        return False


# ----------------------------------------------------------------------------
# tid128_v11  (is_tid128_v11)
# ----------------------------------------------------------------------------

def is_tid128_v11(snap):
    return os.environ.get('NEXCLASH_REWORK') == 'tid128_v11' and is_tid128(snap)


# ----------------------------------------------------------------------------
# tid128  (is_tid128)
# ----------------------------------------------------------------------------

def tid128__peek128(banks):
    def peek(a):
        if a < 0x8000:
            return banks[5][a - 0x4000]
        if a < 0xC000:
            return banks[2][a - 0x8000]
        return banks[0][a - 0xC000]
    return peek


def is_tid128(snap):
    if snap.machine != '128K':
        return False
    b = snap.memory.banks
    peek = tid128__peek128(b)
    return all(bytes(peek(a + k) for k in range(len(old))) == old for a, old, new in dizzy_patch.site_patches())


# ----------------------------------------------------------------------------
# loderunner_v3  (is_loderunner_v3)
# ----------------------------------------------------------------------------

def loderunner_v3_load_profile():
    return enginekit.load_profile('lode_runner_v3')


loderunner_v3_REWORK = 'loderunner_v3'                 # NEXCLASH_REWORK value that opts in (engines.py: before loderunner_v2)


def is_loderunner_v3(snap):
    """The 128K release with Dean's plotter (the 48K file goes to his `loderunner`), and the opt-in asked for:
    NEXCLASH_REWORK=loderunner_v3. Without it the 128K file still goes to loderunner_v2 (1.0, as published)."""
    if os.environ.get('NEXCLASH_REWORK') != loderunner_v3_REWORK:
        return False
    try:
        return enginekit.signature_matches(snap, loderunner_v3_load_profile(), '128K')
    except (FileNotFoundError, KeyError):
        return False


# ----------------------------------------------------------------------------
# loderunner_v2  (is_loderunner_v2)
# ----------------------------------------------------------------------------

def loderunner_v2_load_profile():
    return enginekit.load_profile('lode_runner')


def is_loderunner_v2(snap):
    """The 128K release with Dean's plotter (the 48K file goes to his `loderunner`)."""
    try:
        return enginekit.signature_matches(snap, loderunner_v2_load_profile(), '128K')
    except (FileNotFoundError, KeyError):
        return False


# ----------------------------------------------------------------------------
# fwd128  (is_fwd128)
# ----------------------------------------------------------------------------

fwd128_FWD = {'plotter': 56705, 'plot_site': 63940, 'eraser': 57020, 'wipe': 61865, 'box': 62343, 'isr_hide_call': 63725,
       'frame_table': 57183, 'undo_buffer': 57083}


def fwd128__flat(banks):
    return [0] * 0x4000 + list(banks[5]) + list(banks[2]) + list(banks[0])


def is_fwd128(snap):
    if snap.machine != '128K':
        return False
    prof = identify(fwd128__flat(snap.memory.banks))
    return bool(prof.get('ok')) and prof.get('engine') == 'tid' and all(prof.get(k) == v for k, v in fwd128_FWD.items())


# ----------------------------------------------------------------------------
# magicland128  (is_magicland128)
# ----------------------------------------------------------------------------

magicland128_PROFILE = {'engine': 'tid', 'plotter': 39744, 'eraser': 40059, 'eraser_spsave': 40115, 'eraser_cont': 40064,
           'plotter_writes': [39865, 39876, 39887, 40003, 40014, 40025, 40039], 'eraser_writes': [40087, 40091, 40096, 40100],
           'plot_site': 40445, 'plot_site_kind': 'JP', 'frame_table': 24644, 'frame_base': 24722, 'wipe': 37091,
           'box': 37690, 'isr_hide_call': 65380, 'pixel_test': 41268, 'wipe_ix': 23748, 'wipe_cont': 37095,
           'box_var': 39741, 'box_cont': 37693, 'sound_tick': 37810, 'undo_buffer': 23552, 'ok': True}


def magicland128__flat(banks):
    return bytes(banks[5]) + bytes(banks[2]) + bytes(banks[0])


def is_magicland128(snap):
    if snap.machine != '128K':
        return False
    b = snap.memory.banks
    if any(x is None for x in (b[0], b[2], b[5])):
        return False
    ram = magicland128__flat(b)
    syms = build.T['slot1']['syms']
    if bytes(ram[0xFF4F - 0x4000:0xFF56 - 0x4000]) != bytes.fromhex('3a8e72a7c4c99c'):
        return False
    return all(ram[a - 0x4000:a - 0x4000 + len(old)] == old for a, old, new in build.tid_sites(magicland128_PROFILE, syms))


# ----------------------------------------------------------------------------
# yolk128  (is_yolk128)
# ----------------------------------------------------------------------------

yolk128_PROFILE_FILE = os.path.join(os.path.dirname(__file__), '..', 'docs', 'profiles', 'dizzy6_prince_of_the_yolkfolk.json')


yolk128_AY_CALL = (0xF046, bytes.fromhex('cdda78'))          # the ISR's CALL 0x78DA: bank 3 paged, the AY player, bank 0 back


def yolk128_load_profile():
    """Dean's profile (docs/profiles/dizzy6_prince_of_the_yolkfolk.json) as his _auto_dizzy6 uses it."""
    p = json.load(open(yolk128_PROFILE_FILE))
    return dict(p, engine='tid')


def yolk128__flat(banks):
    return bytes(banks[5]) + bytes(banks[2]) + bytes(banks[0])


# verbatim copy of dizzy6._ABS_OPS / _w / layout (selftest: the copy equals dizzy6, so the detector accepts what the build can lay out)
yolk128__ABS_OPS = {0xC3, 0xC2, 0xCA, 0xD2, 0xDA, 0xE2, 0xEA, 0xF2, 0xFA, 0xCD, 0x32, 0x3A, 0x22, 0x2A, 0x01, 0x11, 0x21}


def yolk128__w(m, a):
    return m[a] | m[a + 1] << 8


def yolk128_layout(prof, m):
    """Copy range, relocations and mirror call sites, all from the snapshot bytes."""
    P, E, sp = prof['plotter'], prof['eraser'], prof['eraser_spsave']
    tail = bytes([0xED, 0x7B, sp & 255, sp >> 8, 0xFB, 0xC9])      # LD SP,(spsave) / EI / RET
    end = bytes(m).find(tail, E) + len(tail)
    assert E < end < E + 80, 'eraser end not found'
    rel = [a - P for a in range(P + 1, end - 1) if m[a - 1] in yolk128__ABS_OPS and P <= yolk128__w(m, a) < end]
    ptr = prof['undo_ptr']
    call_e = bytes([0xCD, E & 255, E >> 8])
    mer = [a for a in range(0x4000, 0xFFF8) if bytes(m[a:a + 3]) == call_e
           and bytes(m[a - 4:a]) == bytes([0xED, 0x43, ptr & 255, ptr >> 8])]
    assert len(mer) == 1, 'mirror erase call not unique: %s' % mer
    return {'start': P, 'end': end, 'reloc': rel, 'plot_call': prof['plot_site2'], 'erase_call': mer[0]}


def is_yolk128(snap):
    if snap.machine != '128K':
        return False
    b = snap.memory.banks
    if any(x is None for x in (b[0], b[2], b[5])):
        return False
    ram = yolk128__flat(b)
    prof = yolk128_load_profile()
    if ram[yolk128_AY_CALL[0] - 0x4000:yolk128_AY_CALL[0] - 0x4000 + 3] != yolk128_AY_CALL[1]:
        return False
    if not all(ram[a - 0x4000:a - 0x4000 + len(old)] == old for a, old, new in build.tid_sites(prof, build.T['slot1']['syms'])):
        return False
    m = [0] * 0x4000 + list(ram)
    try:
        yolk128_layout(prof, m)
    except AssertionError:
        return False
    return True


# ----------------------------------------------------------------------------
# loderunner  (is_loderunner)
# ----------------------------------------------------------------------------

def loderunner_load_profile():
    return enginekit.load_profile('lode_runner')


def is_loderunner(snap):
    try:
        return enginekit.signature_matches(snap, loderunner_load_profile(), '48K')
    except (FileNotFoundError, KeyError):
        return False


# ----------------------------------------------------------------------------
# commando  (is_commando)
# ----------------------------------------------------------------------------

def commando_load_profile():
    return enginekit.load_profile('commando')


def commando_identify_commando(mem):
    sg = commando_load_profile()['signature']
    a, sig = sg['addr'], bytes.fromhex(sg['bytes'])
    return bytes(mem[a:a + len(sig)]) == sig


def is_commando(snap):
    try:
        if snap.machine == '48K':
            return commando_is_clean_release(snap)
        return commando_identify_commando(mem64(snap))
    except FileNotFoundError:
        return False


commando_CLEAN_PC = 0xFCFC                               # the clean release (.z80, 48K): saved at the IM 2 handler's entry


def commando_is_clean_release(snap):
    """The clean (untrained) release as a 48K .z80, saved in play at the IM 2 handler (64764): the published
    patch's target (MD5 ddd8f28c). Built from its RAM re-entered at the game entry 25630 (clean_start)."""
    return snap.machine == '48K' and snap.pc == commando_CLEAN_PC and commando_identify_commando(
        bytes(16384) + bytes(snap.memory[0x4000:0x10000]))


# ----------------------------------------------------------------------------
# midres  (is_midres)
# ----------------------------------------------------------------------------

def midres_load_profile():
    return enginekit.load_profile('midnight_resistance')


def midres_identify_midres(mem):
    sg = midres_load_profile()['signature']
    a, sig = sg['addr'], bytes.fromhex(sg['bytes'])
    return bytes(mem[a:a + len(sig)]) == sig


def midres_mem64(snap):
    b = snap.memory.banks
    return bytes(16384) + bytes(b[5]) + bytes(b[2]) + bytes(b[0])


def is_midres(snap):
    try:
        return snap.machine != '48K' and midres_identify_midres(midres_mem64(snap))
    except FileNotFoundError:
        return False


# ----------------------------------------------------------------------------
# smashtv  (is_smashtv)
# ----------------------------------------------------------------------------

def smashtv_load_profile():
    return enginekit.load_profile('smash_tv')


def is_smashtv(snap):
    try:
        sg = smashtv_load_profile()['signature']
    except FileNotFoundError:
        return False
    if snap.machine != '48K' and not smashtv_is_locked48(snap):
        return False
    a, sig = int(sg['addr']), bytes.fromhex(sg['bytes'])
    return bytes(snap.memory[a:a + len(sig)]) == sig


def smashtv_is_locked48(snap):
    """A 128K snapshot locked in 48K mode (7FFD bit 5): the clean release's .z80 (the published patch's target,
    MD5 78a6c5b0), its BASIC loader waiting in the 48K ROM."""
    return snap.machine != '48K' and bool(getattr(snap, 'out7ffd', 0) & 0x20)


# ----------------------------------------------------------------------------
# renegade_v12  (is_renegade_v12)
# ----------------------------------------------------------------------------

renegade_v12_REWORK = 'target_renegade_v12'          # NEXCLASH_REWORK value that opts in


def is_renegade_v12(snap):
    """Target Renegade (renegade.is_renegade) and the opt-in asked for: NEXCLASH_REWORK=target_renegade_v12."""
    return os.environ.get('NEXCLASH_REWORK') == renegade_v12_REWORK and is_renegade(snap)


# ----------------------------------------------------------------------------
# renegade  (is_renegade)
# ----------------------------------------------------------------------------

renegade_ENTRY = 40576                    # USR target of the loader


renegade_PLOT, renegade_PLOT_M = 55276, 55722


renegade_SIG = (renegade_PLOT, bytes.fromhex('e5d52b2b7a962387577b96235fe5'))


def is_renegade(snap):
    a, sig = renegade_SIG
    return snap.machine != '48K' and bytes(snap.memory[a:a + len(sig)]) == sig and \
        bytes(snap.memory[renegade_ENTRY:renegade_ENTRY + 4]) == bytes.fromhex('f311085b')


# ----------------------------------------------------------------------------
# matchday_v23  (is_matchday_v23)
# ----------------------------------------------------------------------------

matchday_v23__HERE = os.path.dirname(os.path.abspath(__file__))


matchday_v23_REWORK = 'matchday_v23'


def is_matchday_v23(snap):
    """Match Day and the opt-in asked for: NEXCLASH_REWORK=matchday_v23."""
    return os.environ.get('NEXCLASH_REWORK') == matchday_v23_REWORK and matchday_v21_is_matchday(snap)


# ----------------------------------------------------------------------------
# matchday_v21  (is_matchday_v21)
# ----------------------------------------------------------------------------

matchday_v21_REWORK = 'matchday_v21'                  # NEXCLASH_REWORK value that opts in


def is_matchday_v21(snap):
    """Match Day and the opt-in asked for: NEXCLASH_REWORK=matchday_v21."""
    return os.environ.get('NEXCLASH_REWORK') == matchday_v21_REWORK and matchday_v21_is_matchday(snap)


def matchday_v21_load_profile():
    return enginekit.load_profile('match_day_v21')


def matchday_v21_is_matchday(snap):
    try:
        return enginekit.signature_matches(snap, matchday_v21_load_profile(), '48K')
    except (FileNotFoundError, KeyError):
        return False


# ----------------------------------------------------------------------------
# matchday_v2  (is_matchday_v2)
# ----------------------------------------------------------------------------

def matchday_v2_load_profile():
    return enginekit.load_profile('match_day')


def is_matchday_v2(snap):
    try:
        return enginekit.signature_matches(snap, matchday_v2_load_profile(), '48K')
    except (FileNotFoundError, KeyError):
        return False


# ----------------------------------------------------------------------------
# matchday  (is_matchday)
# ----------------------------------------------------------------------------

def matchday_load_profile():
    return enginekit.load_profile('match_day')


def is_matchday(snap):
    try:
        return enginekit.signature_matches(snap, matchday_load_profile(), '48K')
    except (FileNotFoundError, KeyError):
        return False


# ----------------------------------------------------------------------------
# cyclone  (is_cyclone)
# ----------------------------------------------------------------------------

def cyclone_load_profile():
    return enginekit.load_profile('cyclone')


def is_cyclone(snap):
    try:
        return enginekit.signature_matches(snap, cyclone_load_profile(), '48K')
    except (FileNotFoundError, KeyError):
        return False


# ----------------------------------------------------------------------------
# incredible_shrinking_fireman_add_GPT6_ASTRA  (is_incredible_shrinking_fireman_add_GPT6_ASTRA)
# ----------------------------------------------------------------------------

def incredible_shrinking_fireman_add_GPT6_ASTRA_load_profile():
    return enginekit.load_profile('incredible_shrinking_fireman-add-GPT6_ASTRA')


def is_incredible_shrinking_fireman_add_GPT6_ASTRA(snap):
    try:
        return enginekit.signature_matches(snap, incredible_shrinking_fireman_add_GPT6_ASTRA_load_profile(), '48K')
    except (FileNotFoundError, KeyError):
        return False


# ----------------------------------------------------------------------------
# incredible_shrinking_fireman_add_opus  (is_incredible_shrinking_fireman_add_opus)
# ----------------------------------------------------------------------------

def incredible_shrinking_fireman_add_opus_load_profile():
    return enginekit.load_profile('incredible_shrinking_fireman-add-OPUS')


def is_incredible_shrinking_fireman_add_opus(snap):
    try:
        return enginekit.signature_matches(snap, incredible_shrinking_fireman_add_opus_load_profile(), '48K')
    except (FileNotFoundError, KeyError):
        return False


# ----------------------------------------------------------------------------
# atic_atac_v14  (is_atic_atac_v14)
# ----------------------------------------------------------------------------

def atic_atac_v14_load_profile():
    return enginekit.load_profile('atic_atac_v14')


atic_atac_v14_REWORK = 'atic_atac_v14'            # NEXCLASH_REWORK value that opts in


def is_atic_atac_v14(snap):
    """Atic Atac (is_atic_atac) and the opt-in asked for: NEXCLASH_REWORK=atic_atac_v14."""
    return os.environ.get('NEXCLASH_REWORK') == atic_atac_v14_REWORK and atic_atac_v14_is_atic_atac(snap)


def atic_atac_v14_is_atic_atac(snap):
    """48K, the game's signature at its 0x9EDC blitter (the loader state has it too)."""
    try:
        return enginekit.signature_matches(snap, atic_atac_v14_load_profile(), '48K')
    except FileNotFoundError:
        return False


# ----------------------------------------------------------------------------
# atic_atac_v13  (is_atic_atac_v13)
# ----------------------------------------------------------------------------

def atic_atac_v13_load_profile():
    return enginekit.load_profile('atic_atac_v13')


atic_atac_v13_REWORK = 'atic_atac_v13'            # NEXCLASH_REWORK value that opts in


def is_atic_atac_v13(snap):
    """Atic Atac (is_atic_atac) and the opt-in asked for: NEXCLASH_REWORK=atic_atac_v13."""
    return os.environ.get('NEXCLASH_REWORK') == atic_atac_v13_REWORK and atic_atac_v13_is_atic_atac(snap)


def atic_atac_v13_is_atic_atac(snap):
    """48K, the game's signature at its 0x9EDC blitter (the loader state has it too)."""
    try:
        return enginekit.signature_matches(snap, atic_atac_v13_load_profile(), '48K')
    except FileNotFoundError:
        return False


# ----------------------------------------------------------------------------
# atic_atac  (is_atic_atac)
# ----------------------------------------------------------------------------

def atic_atac_load_profile():
    return enginekit.load_profile('atic_atac')


def is_atic_atac(snap):
    """48K, the game's signature at its 0x9EDC blitter (the loader state has it too)."""
    try:
        return enginekit.signature_matches(snap, atic_atac_load_profile(), '48K')
    except FileNotFoundError:
        return False


# ----------------------------------------------------------------------------
# renegade128  (is_renegade128)
# ----------------------------------------------------------------------------

def renegade128_load_profile():
    return enginekit.load_profile('renegade128')


def is_renegade128(snap):
    try:
        sg = renegade128_load_profile()['signature']
    except FileNotFoundError:
        return False
    if snap.machine != '128K':
        return False
    sig = bytes.fromhex(sg['bytes'])
    return bool(sig) and bytes(snap.memory[sg['addr']:sg['addr'] + len(sig)]) == sig


# ----------------------------------------------------------------------------
# cauldron_v11  (is_cauldron_v11)
# ----------------------------------------------------------------------------

def cauldron_v11_load_profile():
    return enginekit.load_profile('cauldron_v11')     # v1.1 hooks (Dean's: cauldron.json)


def is_cauldron_v11(snap):
    try:
        return enginekit.signature_matches(snap, cauldron_v11_load_profile(), '48K')
    except (FileNotFoundError, KeyError):
        return False


# ----------------------------------------------------------------------------
# cauldron  (is_cauldron)
# ----------------------------------------------------------------------------

def cauldron_load_profile():
    return enginekit.load_profile('cauldron')


def is_cauldron(snap):
    try:
        return enginekit.signature_matches(snap, cauldron_load_profile(), '48K')
    except (FileNotFoundError, KeyError):
        return False


# ----------------------------------------------------------------------------
# nightshade  (is_nightshade)
# ----------------------------------------------------------------------------

nightshade_SITE_FIG, nightshade_SITE_BL, nightshade_SITE_CLS, nightshade_SITE_HB = 0xE45E, 0xE200, 0xE59D, 0xBEC4


nightshade_SITES_ORIG = {nightshade_SITE_FIG: 'ed73aebb', nightshade_SITE_BL: 'cd48e1', nightshade_SITE_CLS: 'cda8e5', nightshade_SITE_HB: 'cd98c8'}


def is_nightshade(snap):
    if getattr(snap, 'machine', '48K') != '48K' and getattr(snap, 'is128', False):
        return False
    try:
        mem = snap.memory
        return all(mem[a + i] == b for a, h in nightshade_SITES_ORIG.items() for i, b in enumerate(bytes.fromhex(h)))
    except Exception:
        return False


# ----------------------------------------------------------------------------
# knight_tyme  (is_knight_tyme)
# ----------------------------------------------------------------------------

knight_tyme_SIG = (0xAD54, bytes.fromhex('cdbbac'))


knight_tyme_SIG2 = (0x8F84, bytes.fromhex('fdcb41ce0832acb2'))


def is_knight_tyme(snap):
    if snap.machine == '48K':
        return False
    return all(bytes(snap.memory[a:a + len(s)]) == s for a, s in (knight_tyme_SIG, knight_tyme_SIG2))


# ----------------------------------------------------------------------------
# stormbringer  (is_stormbringer)
# ----------------------------------------------------------------------------

stormbringer_SIG = (0xA8C4, bytes.fromhex('cd28a8'))


stormbringer_SIG2 = (0x90A3, bytes.fromhex('fdcb41ce08327daf'))


def is_stormbringer(snap):
    if snap.machine == '48K':
        return False
    return all(bytes(snap.memory[a:a + len(s)]) == s for a, s in (stormbringer_SIG, stormbringer_SIG2))


# ----------------------------------------------------------------------------
# spellbound_magic_knight  (is_spellbound_magic_knight)
# ----------------------------------------------------------------------------

spellbound_magic_knight_SIG = (0xA63B, bytes.fromhex('cd9fa5'))


spellbound_magic_knight_SIG2 = (0x90BD, bytes.fromhex('fdcb41ce0832b1ac'))


def is_spellbound_magic_knight(snap):
    if snap.machine == '48K':
        return False
    return all(bytes(snap.memory[a:a + len(s)]) == s for a, s in (spellbound_magic_knight_SIG, spellbound_magic_knight_SIG2))


# ----------------------------------------------------------------------------
# crystal_kingdom_dizzy_sprites  (is_crystal_kingdom_dizzy_sprites)
# ----------------------------------------------------------------------------

def crystal_kingdom_dizzy_sprites_load_profile():
    return enginekit.load_profile('crystal_kingdom_dizzy_sprites')


def is_crystal_kingdom_dizzy_sprites(snap):
    try:
        sg = crystal_kingdom_dizzy_sprites_load_profile()['signature']
    except FileNotFoundError:
        return False
    sig, a = bytes.fromhex(sg['bytes']), sg['addr']
    banks = getattr(snap, 'banks', None)
    if banks is not None:                       # z80tonex.Z80Snapshot: banks, is128, port7ffd
        if not getattr(snap, 'is128', False) or snap.port7ffd & 7:
            return False
        mem = bytes(banks[5]) + bytes(banks[2]) + bytes(banks[0])
        return mem[a - 0x4000:a - 0x4000 + len(sig)] == sig
    if getattr(snap, 'machine', '48K') == '48K' or getattr(snap, 'out7ffd', 0) & 7:   # SkoolKit's Snapshot (engines.find)
        return False
    return bytes(snap.memory[a:a + len(sig)]) == sig


# ----------------------------------------------------------------------------
# finders_keepers  (is_finders_keepers)
# ----------------------------------------------------------------------------

finders_keepers_RECORD = 'finders_keepers'


def finders_keepers_load_profile():
    return enginekit.load_profile(finders_keepers_RECORD)


def is_finders_keepers(snap):
    try:
        return enginekit.signature_matches(snap, finders_keepers_load_profile(), '48K')
    except FileNotFoundError:
        return False


# ----------------------------------------------------------------------------
# three_weeks  (is_three_weeks)
# ----------------------------------------------------------------------------

def three_weeks_load_profile():
    return enginekit.load_profile('three_weeks')


def is_three_weeks(snap):
    try:
        sg = three_weeks_load_profile()['signature']
    except FileNotFoundError:
        return False
    if snap.machine == '48K':
        return False
    sig = bytes.fromhex(sg['bytes'])
    a = int(sg['addr'], 16)
    return bytes(snap.memory[a + k] for k in range(len(sig))) == sig


# ----------------------------------------------------------------------------
# starquake  (is_starquake)
# ----------------------------------------------------------------------------

def starquake_load_profile():
    return enginekit.load_profile('starquake')


def is_starquake(snap):
    try:
        return enginekit.signature_matches(snap, starquake_load_profile(), '48K')
    except FileNotFoundError:
        return False


# ----------------------------------------------------------------------------
# lunar_jetman  (is_lunar_jetman)
# ----------------------------------------------------------------------------

# (address, original, new, hook symbol or None)
lunar_jetman_SITES = [
    (34558, '0ec9', None, 'h_new'),        # LD C,0 / RET (end of the plotter's new-image setup) -> JP
    (34431, 'afdd7709', None, 'h_clr'),    # XOR A / LD (IX+9),A (object outside the window: its state cleared)
    (34368, 'af32595e', None, 'h_eo'),     # XOR A / LD (24153),A (erase-only entry)
    (34383, 'af32595e', None, 'h_teo'),    # XOR A / LD (24153),A (truck erase-only entry)
    (34958, '0ec9', None, 'h_tnew'),       # LD C,0 / RET (end of the truck plotter's setup)
    (34011, 'cdad84', None, 'h_cls'),      # CALL 33965 (pixel clear of the whole screen, 34008)
    (35749, '21bf57', None, 'h_msg'),      # LD HL,22463 (entry of the play-area clear: missile warning, new screens)
]
lunar_jetman_SITES[0] = (34558, '0e00c9', None, 'h_new')
lunar_jetman_SITES[4] = (34958, '0e00c9', None, 'h_tnew')


def is_lunar_jetman(snap):
    try:
        ram = snap.ram()
    except Exception:
        return False
    if len(ram) != 49152:
        return False
    m = bytes(16384) + bytes(ram)
    ok = lambda m: all(m[a:a + len(bytes.fromhex(o))] == bytes.fromhex(o) for a, o, _, _ in lunar_jetman_SITES)
    if ok(m):
        return True
    # the file's own state at the decrypter (the build input, rzx/s_pre.z80): the sites after decryption
    return m[0x5B80:0x5B80 + len(lunar_jetman_DECRYPTER)] == lunar_jetman_DECRYPTER and ok(lunar_jetman_decrypt(m)[0])


# The tape's code is stored nibble-rotated: the printer-buffer decrypter at 0x5B80 (XOR A; RRD from 0x7FFF up,
# 0x7C00 bytes; JP 0x8000) restores it at the start. A build from the archive file (stopped at 0x5B80) keeps it so:
# the patched bytes are written in the same rotation, so the decrypter yields the patched game, and the file and
# the .nex differ only where the patch does.
lunar_jetman_CRYPT_LO, lunar_jetman_CRYPT_N = 0x7FFF, 0x7C00


lunar_jetman_DECRYPTER = bytes.fromhex('21ff7f017c00afed67231 0fb0d20f8c30080'.replace(' ', ''))


def lunar_jetman_decrypt(m):
    """m: 64K image (encrypted) -> decrypted copy (and A's low nibble left over)."""
    d = bytearray(m)
    a = 0
    for i in range(lunar_jetman_CRYPT_N):
        x = lunar_jetman_CRYPT_LO + i
        old = m[x]
        d[x] = (a << 4 | old >> 4) & 0xFF
        a = old & 15
    return d, a


# ----------------------------------------------------------------------------
# dynamite_dan  (is_dynamite_dan)
# ----------------------------------------------------------------------------

def dynamite_dan_load_profile():
    return enginekit.load_profile('dynamite_dan')


def is_dynamite_dan(snap):
    try:
        return enginekit.signature_matches(snap, dynamite_dan_load_profile(), '48K')
    except FileNotFoundError:
        return False


# ----------------------------------------------------------------------------
# monty_on_the_run  (is_monty_on_the_run)
# ----------------------------------------------------------------------------

def monty_on_the_run_load_profile():
    return enginekit.load_profile('monty_on_the_run')


def is_monty_on_the_run(snap):
    try:
        return enginekit.signature_matches(snap, monty_on_the_run_load_profile(), '48K')
    except FileNotFoundError:
        return False


# ----------------------------------------------------------------------------
# sabre_wulf  (is_sabre_wulf)
# ----------------------------------------------------------------------------

def sabre_wulf_load_profile():
    return enginekit.load_profile('sabre_wulf')


def is_sabre_wulf(snap):
    try:
        sg = sabre_wulf_load_profile()['signature']
    except FileNotFoundError:
        return False
    if snap.machine != '48K':
        return False
    sig = bytes.fromhex(sg['bytes'])
    return bool(sig) and bytes(snap.memory[sg['addr']:sg['addr'] + len(sig)]) == sig


# ----------------------------------------------------------------------------
# solomons_key  (is_solomons_key)
# ----------------------------------------------------------------------------

def solomons_key_load_profile():
    return enginekit.load_profile('solomons_key')


def is_solomons_key(snap):
    try:
        return enginekit.signature_matches(snap, solomons_key_load_profile(), '48K')
    except FileNotFoundError:
        return False


# ----------------------------------------------------------------------------
# robin_of_the_wood  (is_robin_of_the_wood)
# ----------------------------------------------------------------------------

robin_of_the_wood_SITES_ORIG = {0xC7DD: 'CD7EC6', 0xC08D: 'CD55C9', 0xC16B: '21027C', 0xC05F: 'CD73CE', 0xBBB5: 'CDECBB',
              0xBBCB: 'CDECBB', 0xD702: '32C2D8', 0xD6F1: 'AF321DD8'}


def is_robin_of_the_wood(snap):
    """The 128K release: every patch site holds RobinPatch's original bytes (bank 0 at 0xC000, as the game runs)."""
    if getattr(snap, 'machine', '48K') == '48K':
        return False
    banks = getattr(getattr(snap, 'memory', None), 'banks', None)
    if not banks:
        return False
    peek = lambda a: banks[{1: 5, 2: 2, 3: 0}[a >> 14]][a & 0x3FFF]
    return all(bytes(peek(a + k) for k in range(len(o) // 2)) == bytes.fromhex(o) for a, o in robin_of_the_wood_SITES_ORIG.items())


# ----------------------------------------------------------------------------
# cobra  (is_cobra)
# ----------------------------------------------------------------------------

def cobra_load_profile():
    return enginekit.load_profile('cobra')


def is_cobra(snap):
    try:
        return enginekit.signature_matches(snap, cobra_load_profile(), '48K')
    except FileNotFoundError:
        return False


# ----------------------------------------------------------------------------
# heartland  (is_heartland)
# ----------------------------------------------------------------------------

def heartland_load_profile():
    return enginekit.load_profile('heartland')


def is_heartland(snap):
    try:
        sg = heartland_load_profile()['signature']
    except FileNotFoundError:
        return False
    if snap.machine != '48K':
        return False
    sig = bytes.fromhex(sg['bytes'])
    return bool(sig) and bytes(snap.memory[sg['addr']:sg['addr'] + len(sig)]) == sig


# ----------------------------------------------------------------------------
# gryzor  (is_gryzor)
# ----------------------------------------------------------------------------

def gryzor_load_profile():
    return enginekit.load_profile('gryzor')


def is_gryzor(snap):
    try:
        return enginekit.signature_matches(snap, gryzor_load_profile(), '48K')
    except FileNotFoundError:
        return False


# ----------------------------------------------------------------------------
# green_beret  (is_green_beret)
# ----------------------------------------------------------------------------

green_beret__HERE = os.path.dirname(os.path.abspath(__file__))


def green_beret__profile_path():
    return os.path.join(green_beret__HERE, '..', 'docs', 'profiles', 'green_beret.json')


def green_beret_load_profile():
    return json.load(open(green_beret__profile_path()))


def is_green_beret(snap):
    try:
        sg = green_beret_load_profile()['signature']
    except FileNotFoundError:
        return False
    if snap.machine != '48K':
        return False
    sig = bytes.fromhex(sg['bytes'])
    return bool(sig) and bytes(snap.memory[sg['addr']:sg['addr'] + len(sig)]) == sig


# ----------------------------------------------------------------------------
# new_zealand_story  (is_new_zealand_story)
# ----------------------------------------------------------------------------

def new_zealand_story_load_profile():
    return enginekit.load_profile('new_zealand_story')


def is_new_zealand_story(snap):
    if snap.machine == '48K':
        return False
    return all(bytes(snap.memory[s['addr']:s['addr'] + len(s['bytes']) // 2]).hex() == s['bytes']
               for s in new_zealand_story_load_profile()['signature'])


# ----------------------------------------------------------------------------
# ice_palace  (is_ice_palace)
# ----------------------------------------------------------------------------

ice_palace_SITES = {0x7407: (0xBEE6, 'player'), 0x7457: (0xBEE6, 'player'), 0x7C9A: (0xBEE6, 'enemy'),
         0x8ECE: (0xBD9F, 'projectile'), 0x6B36: (0x6C03, 'copy_play'),
         0x79CF: (0x6C03, 'copy_death'), 0x94D9: (0x6C03, 'copy_other')}


ice_palace_RESET = (0x91E4, bytes.fromhex('06181800'))         # LD B,24 / JR $+2 -> JP reset / NOP


def ice_palace__peek(snap):
    banks = getattr(getattr(snap, 'memory', None), 'banks', None) or getattr(snap, 'banks', None)
    return lambda a: banks[{1: 5, 2: 2, 3: 0}[a >> 14]][a & 0x3FFF]


def is_ice_palace(snap):
    """The Elite 128K release: 128K machine and every patch site holding its original bytes."""
    if getattr(snap, 'machine', '48K') == '48K':
        return False
    try:
        peek = ice_palace__peek(snap)
        sites = [(a, b'\xcd' + z80tonex.w16(body)) for a, (body, _) in ice_palace_SITES.items()] + [ice_palace_RESET]
        return all(bytes(peek(a + k) for k in range(len(o))) == o for a, o in sites)
    except (TypeError, IndexError, KeyError):
        return False


# ----------------------------------------------------------------------------
# pacmania  (is_pacmania)
# ----------------------------------------------------------------------------

def pacmania_load_profile():
    return enginekit.load_profile('pac_mania')


def is_pacmania(snap):
    try:
        return enginekit.signature_matches(snap, pacmania_load_profile(), '128K')
    except FileNotFoundError:
        return False


# ----------------------------------------------------------------------------
# abu_simbel  (is_abu_simbel)
# ----------------------------------------------------------------------------

def abu_simbel_load_profile():
    return enginekit.load_profile('abu_simbel')


def is_abu_simbel(snap):
    try:
        return enginekit.signature_matches(snap, abu_simbel_load_profile(), '48K')
    except FileNotFoundError:
        return False


# ----------------------------------------------------------------------------
# knight_lore  (is_knight_lore)
# ----------------------------------------------------------------------------

def knight_lore_load_profile():
    return enginekit.load_profile('knight_lore')


def is_knight_lore(snap):
    """48K snapshot with Knight Lore's actor-update entry at the profile's signature address."""
    ram=bytes(snap.ram(-1))
    if len(ram)!=49152:
        return False
    s=knight_lore_load_profile()['signature']
    want=bytes.fromhex(s['hex'])
    return ram[s['addr']-16384:s['addr']-16384+len(want)]==want


# ----------------------------------------------------------------------------
# alien_8  (is_alien_8)
# ----------------------------------------------------------------------------

def alien_8_load_profile():
    return enginekit.load_profile('alien_8')


def is_alien_8(snap):
    """48K snapshot with Alien 8's actor-update entry at the profile's signature address."""
    ram = bytes(snap.ram(-1))
    if len(ram) != 49152:
        return False
    s = alien_8_load_profile()['signature']
    want = bytes.fromhex(s['hex'])
    return ram[s['addr'] - 16384:s['addr'] - 16384 + len(want)] == want


# ----------------------------------------------------------------------------
# gunfright  (is_gunfright)
# ----------------------------------------------------------------------------

def gunfright_load_profile():
    return enginekit.load_profile('gunfright')


def is_gunfright(snap):
    if getattr(snap, 'machine', '48K') != '48K':
        return False
    sig = gunfright_load_profile()['signature']
    a = sig['addr']; b = bytes.fromhex(sig['bytes'])
    return bytes(snap.memory[a:a+len(b)]) == b


# ----------------------------------------------------------------------------
# army_moves  (is_army_moves)
# ----------------------------------------------------------------------------

army_moves_SIGNATURE = {0xA26F: 'CDD4A3', 0x9EC7: 'CD62A4', 0x9EBB: '21F069', 0xBA63: '3A8F5C', 0xBA84: 'E5D113'}


def is_army_moves(snap):
    """The 128K re-release at its first part's code: zt.Z80Snapshot (banks) or skoolkit's Snapshot (memory, nexclash.py auto)."""
    banks = getattr(snap, 'banks', None)
    if banks is None:
        if getattr(snap, 'machine', '48K') == '48K':
            return False
        return all(bytes(snap.memory[a:a + len(v) // 2]) == bytes.fromhex(v) for a, v in army_moves_SIGNATURE.items())
    if not getattr(snap, 'is128', False):
        return False
    try:
        return all(bytes(banks[2][a - 0x8000:a - 0x8000 + len(v) // 2]) == bytes.fromhex(v) for a, v in army_moves_SIGNATURE.items())
    except (KeyError, TypeError, IndexError):
        return False


# ----------------------------------------------------------------------------
# game_over  (is_game_over)
# ----------------------------------------------------------------------------

game_over_SIGNATURE = {0xB381: 'CDEFB4', 0x966C: 'CD4BAF', 0x964D: '21C079', 0xBA63: '3A8F5C'}


def is_game_over(snap):
    """The 128K re-release at its first world's code: zt.Z80Snapshot (banks) or skoolkit's Snapshot (memory, nexclash.py auto)."""
    banks = getattr(snap, 'banks', None)
    if banks is None:
        if getattr(snap, 'machine', '48K') == '48K':
            return False
        return all(bytes(snap.memory[a:a + len(v) // 2]) == bytes.fromhex(v) for a, v in game_over_SIGNATURE.items())
    if not getattr(snap, 'is128', False):
        return False
    try:
        return all(bytes(banks[2][a - 0x8000:a - 0x8000 + len(v) // 2]) == bytes.fromhex(v) for a, v in game_over_SIGNATURE.items())
    except (KeyError, TypeError, IndexError):
        return False


# ----------------------------------------------------------------------------
# simpsons  (is_simpsons)
# ----------------------------------------------------------------------------

simpsons_SIG_ENTRY = bytes.fromhex('DD5E00DD7E01E607')       # LD E,(IX+0) / LD A,(IX+1) / AND 7, 14 bytes after the entry


simpsons_SIG_SHAPE = bytes.fromhex('E1D1F97BCB3FCB3F47')     # POP HL / POP DE / LD SP,HL / LD A,E / SRL A / SRL A / LD B,A


def simpsons__pat(*parts):
    """A byte pattern: hex strings are literal bytes, None is one operand word (a group)."""
    return re.compile(b''.join(b'(..)' if p is None else re.escape(bytes.fromhex(p)) for p in parts), re.S)


simpsons_RE_NOTE = simpsons__pat('22', None, 'EB78D90203D9')       # LD (nn),HL / EX DE,HL / LD A,B / EXX / LD (BC),A / INC BC / EXX


simpsons_RE_ALL = simpsons__pat('2A', None, '36003A')              # LD HL,(nn) / LD (HL),0 / LD A,(nn): the draw pass, after its counter


simpsons_RE_FLIP = simpsons__pat('EE0132', None, '21')             # XOR 1 / LD (nn),A / LD HL,nn, after LD A,n whose operand it stores


def simpsons_find_sites(mem):
    """The sites in a level's memory (64K as in play: banks 5, 2 and the paged one) -> dict, or None when the routines
    are not there. A the routine that draws every object, S the shape taken, N the width loop chosen, P the flip; F the
    draw routine's entry (not patched: the verifier times the original there)."""
    mem = bytes(mem)
    i = mem.find(simpsons_SIG_ENTRY, 0x5B00)
    if i < 0 or mem.find(simpsons_SIG_ENTRY, i + 1) >= 0:
        return None
    f = i - 14
    if mem[f:f + 2] != b'\xED\x73':
        return None
    s = mem.find(simpsons_SIG_SHAPE, f, f + 0x200)
    n = simpsons_RE_NOTE.search(mem, s, s + 0x200) if s >= 0 else None
    flips = [m for m in simpsons_RE_FLIP.finditer(mem, 0x5B00) if int.from_bytes(m.group(1), 'little') == m.start() - 1 and mem[m.start() - 2] == 0x3E]
    alls = list(simpsons_RE_ALL.finditer(mem, f - 0x80, f))
    if s < 0 or not n or len(flips) != 1 or len(alls) != 1:
        return None
    p = flips[0].start() + 2
    return {'A': alls[0].start(), 'F': f, 'S': s, 'N': n.start(), 'P': p, 'a_hl': int.from_bytes(alls[0].group(1), 'little'),
            'n_op': int.from_bytes(n.group(1), 'little'), 'p_op': int.from_bytes(flips[0].group(1), 'little')}


def simpsons_play_view(snap):
    """64K of a SkoolKit 128K snapshot as the game sees it (ROM zeros)."""
    from .simrun import addr_view
    return bytes(addr_view(snap))


def is_simpsons(snap):
    if getattr(snap, 'machine', '48K') == '48K':
        return False
    try:
        return simpsons_find_sites(simpsons_play_view(snap)) is not None
    except Exception:
        return False


# ----------------------------------------------------------------------------
# gauntlet  (is_gauntlet)
# ----------------------------------------------------------------------------

gauntlet_TITLE_SIG = (0xFF00, bytes.fromhex('31005cdd2100861110523e80cd3bffcdf2c1'))     # the tape's loader, the front end loaded


gauntlet_SIGNATURE = (0x9CD7, bytes.fromhex('76f3cdfbb83e402100c0cd3b9d3e282100d8cda39d3e602100c8cd3b9d'))


def gauntlet_play_view(snap):
    """64K of a SkoolKit 128K snapshot as the game sees it (ROM zeros)."""
    from .simrun import addr_view
    return bytes(addr_view(snap))


def is_gauntlet(snap):
    if getattr(snap, 'machine', '48K') == '48K':
        return False
    try:
        m = gauntlet_play_view(snap)
        return m[gauntlet_SIGNATURE[0]:gauntlet_SIGNATURE[0] + len(gauntlet_SIGNATURE[1])] == gauntlet_SIGNATURE[1] or m[gauntlet_TITLE_SIG[0]:gauntlet_TITLE_SIG[0] + len(gauntlet_TITLE_SIG[1])] == gauntlet_TITLE_SIG[1]
    except Exception:
        return False


# ----------------------------------------------------------------------------
# olli_and_lissa  (is_olli_and_lissa)
# ----------------------------------------------------------------------------

olli_and_lissa_FIG, olli_and_lissa_WIPE = 0x89DA, 0x82EB


olli_and_lissa_SIGNATURE = (olli_and_lissa_FIG, bytes.fromhex('d55e2356ed53a08b235e2356ed53a28b7857c60747d6b0380a'))


def olli_and_lissa_play_view(snap):
    """64K of a SkoolKit 128K snapshot as the game sees it (ROM zeros)."""
    from .simrun import addr_view
    return bytes(addr_view(snap))


def is_olli_and_lissa(snap):
    if getattr(snap, 'machine', '48K') == '48K':
        return False
    try:
        m = olli_and_lissa_play_view(snap)
        return m[olli_and_lissa_SIGNATURE[0]:olli_and_lissa_SIGNATURE[0] + len(olli_and_lissa_SIGNATURE[1])] == olli_and_lissa_SIGNATURE[1]
    except Exception:
        return False


# ----------------------------------------------------------------------------
# olli_and_lissa_3  (is_olli_and_lissa_3)
# ----------------------------------------------------------------------------

olli_and_lissa_3_ADDER, olli_and_lissa_3_PLAYER = 0x86B8, 0x8863


olli_and_lissa_3_SIGNATURE = (olli_and_lissa_3_ADDER, bytes.fromhex('dde5dd2a0888d511f6ffdd19d17ad6b0380e0528e8c5'))


def olli_and_lissa_3_play_view(snap):
    """64K of a SkoolKit 48K snapshot (ROM zeros)."""
    return bytes(16384) + bytes(snap.ram(-1))


def is_olli_and_lissa_3(snap):
    if getattr(snap, 'machine', '48K') != '48K':
        return False
    try:
        m = olli_and_lissa_3_play_view(snap)
        return m[olli_and_lissa_3_SIGNATURE[0]:olli_and_lissa_3_SIGNATURE[0] + len(olli_and_lissa_3_SIGNATURE[1])] == olli_and_lissa_3_SIGNATURE[1]
    except Exception:
        return False


# ----------------------------------------------------------------------------
# olli_and_lissa_2  (is_olli_and_lissa_2)
# ----------------------------------------------------------------------------

olli_and_lissa_2_ADDER, olli_and_lissa_2_PLAYER = 0x92E7, 0x9453


olli_and_lissa_2_SIGNATURE = (olli_and_lissa_2_ADDER, bytes.fromhex('ed53fe925e2356ed530a94b72808235e2356ed53ba93'))


def olli_and_lissa_2_play_view(snap):
    """64K of a SkoolKit 48K snapshot (ROM zeros)."""
    return bytes(16384) + bytes(snap.ram(-1))


def is_olli_and_lissa_2(snap):
    if getattr(snap, 'machine', '48K') != '48K':
        return False
    try:
        m = olli_and_lissa_2_play_view(snap)
        return m[olli_and_lissa_2_SIGNATURE[0]:olli_and_lissa_2_SIGNATURE[0] + len(olli_and_lissa_2_SIGNATURE[1])] == olli_and_lissa_2_SIGNATURE[1]
    except Exception:
        return False


# ----------------------------------------------------------------------------
# chase_hq  (is_chase_hq)
# ----------------------------------------------------------------------------

def chase_hq_load_profile(name='chase_hq'):
    return enginekit.load_profile(name)


def is_chase_hq(snap):
    """The 128K release at its main loop (profile signature in bank 2): zt.Z80Snapshot (banks) or skoolkit's Snapshot."""
    sig = {int(a, 16): bytes.fromhex(v) for a, v in chase_hq_load_profile()['signature'].items()}
    banks = getattr(snap, 'banks', None)
    if banks is None:
        if getattr(snap, 'machine', '48K') == '48K':
            return False
        return all(bytes(snap.memory[a:a + len(v)]) == v for a, v in sig.items())
    if not getattr(snap, 'is128', False):
        return False
    try:
        return all(bytes(banks[2][a - 0x8000:a - 0x8000 + len(v)]) == v for a, v in sig.items())
    except (KeyError, TypeError, IndexError):
        return False


# ----------------------------------------------------------------------------
# auf_wiedersehen_monty  (is_auf_wiedersehen_monty)
# ----------------------------------------------------------------------------

def auf_wiedersehen_monty_load_profile():
    return enginekit.load_profile('auf_wiedersehen_monty')


def is_auf_wiedersehen_monty(snap):
    """The 128K release at its figure loop: zt.Z80Snapshot (banks) or skoolkit's Snapshot (memory)."""
    try:
        sg = auf_wiedersehen_monty_load_profile()['signature']
    except FileNotFoundError:
        return False
    sig, a = bytes.fromhex(sg['bytes']), sg['addr']
    banks = getattr(snap, 'banks', None)
    if banks is None:
        if getattr(snap, 'machine', '48K') == '48K':
            return False
        return bytes(snap.memory[a:a + len(sig)]) == sig
    if not getattr(snap, 'is128', False):
        return False
    return bytes(banks[2][a - 0x8000:a - 0x8000 + len(sig)]) == sig


# ----------------------------------------------------------------------------
# wanted_monty_mole  (is_wanted_monty_mole)
# ----------------------------------------------------------------------------

def wanted_monty_mole_load_profile():
    return enginekit.load_profile('wanted_monty_mole')


def is_wanted_monty_mole(snap):
    return enginekit.signature_matches(snap, wanted_monty_mole_load_profile(), '48K')


# ----------------------------------------------------------------------------
# monty_is_innocent  (is_monty_is_innocent)
# ----------------------------------------------------------------------------

def monty_is_innocent_load_profile():
    return enginekit.load_profile('monty_is_innocent')


def is_monty_is_innocent(snap):
    try:
        sg = monty_is_innocent_load_profile()['signature']
    except FileNotFoundError:
        return False
    sig, a = bytes.fromhex(sg['bytes']), sg['addr']
    banks = getattr(snap, 'banks', None)
    if banks is not None:                       # the 48K game only: build() keeps the printer buffer (48K in the converter)
        if getattr(snap, 'is128', False):
            return False
        mem = bytes(banks[5]) + bytes(banks[2]) + bytes(banks[0])
        return mem[a - 0x4000:a - 0x4000 + len(sig)] == sig
    if getattr(snap, 'machine', '48K') != '48K':
        return False
    return bytes(snap.memory[a:a + len(sig)]) == sig


# ----------------------------------------------------------------------------
# moley_christmas  (is_moley_christmas)
# ----------------------------------------------------------------------------

def moley_christmas_load_profile():
    return enginekit.load_profile('moley_christmas')


def is_moley_christmas(snap):
    return enginekit.signature_matches(snap, moley_christmas_load_profile(), '48K')


# ----------------------------------------------------------------------------
# atom_ant  (is_atom_ant)
# ----------------------------------------------------------------------------

atom_ant_SIGNATURE = {0x9FF4: '31BF5D', 0x9E4A: 'CD71A7', 0xAB76: '3A5C5B', 0xA184: 'ED73F7A1'}


def is_atom_ant(snap):
    """The tape's 128K start state: bank 2 holds the code, bank 3 the music. zt.Z80Snapshot (banks) or skoolkit's Snapshot
    (memory.banks, nexclash.py auto)."""
    if getattr(snap, 'banks', None) is None:
        banks = getattr(getattr(snap, 'memory', None), 'banks', None)
        if getattr(snap, 'machine', '48K') == '48K' or banks is None:
            return False
        try:
            return (bytes(banks[3][0xE75E - 0xC000:0xE75E - 0xC000 + 4]) == bytes.fromhex('21000FCD') and
                    all(bytes(banks[2][a - 0x8000:a - 0x8000 + len(v) // 2]) == bytes.fromhex(v) for a, v in atom_ant_SIGNATURE.items()))
        except (KeyError, TypeError, IndexError):
            return False
    if not getattr(snap, 'is128', False):
        return False
    try:
        if snap.banks[3][0xE75E - 0xC000:0xE75E - 0xC000 + 4] != bytes.fromhex('21000FCD'):
            return False
        return all(bytes(snap.banks[2][a - 0x8000:a - 0x8000 + len(v) // 2]) == bytes.fromhex(v) for a, v in atom_ant_SIGNATURE.items())
    except (KeyError, TypeError, IndexError):
        return False


# ----------------------------------------------------------------------------
# silkworm  (is_silkworm)
# ----------------------------------------------------------------------------

silkworm_SIGNATURE = {0x946B: 'CD5EA2', 0x9483: 'C32194', 0xA25E: 'F3ED738D9C313EA0', 0x5B00: 'F331FFFFCD039E'}


def is_silkworm(snap):
    """The 128K release at its title: zt.Z80Snapshot (banks) or skoolkit's Snapshot (memory)."""
    if getattr(snap, 'banks', None) is None:
        if getattr(snap, 'machine', '48K') == '48K':
            return False
        return all(bytes(snap.memory[a:a + len(v) // 2]) == bytes.fromhex(v) for a, v in silkworm_SIGNATURE.items())
    if not getattr(snap, 'is128', False):
        return False
    return all(bytes(snap.read(a + i) for i in range(len(v) // 2)) == bytes.fromhex(v) for a, v in silkworm_SIGNATURE.items())


# ----------------------------------------------------------------------------
# ruff_and_reddy  (is_ruff_and_reddy)
# ----------------------------------------------------------------------------

ruff_and_reddy_SIGNATURE = {0xA506: '31A49E', 0xA5E6: '31BF5D', 0xA468: 'CD6CA6', 0xA4BC: 'CD67A8', 0x818B: 'CDDDAA'}


def is_ruff_and_reddy(snap):
    """The 128K release: zt.Z80Snapshot (banks) or skoolkit's Snapshot (memory)."""
    banks = getattr(snap, 'banks', None)
    if banks is None:
        if getattr(snap, 'machine', '48K') == '48K':
            return False
        return all(bytes(snap.memory[a:a + len(v) // 2]) == bytes.fromhex(v) for a, v in ruff_and_reddy_SIGNATURE.items())
    if not getattr(snap, 'is128', False):
        return False
    try:
        return all(bytes(banks[2][a - 0x8000:a - 0x8000 + len(v) // 2]) == bytes.fromhex(v) for a, v in ruff_and_reddy_SIGNATURE.items())
    except (KeyError, TypeError, IndexError):
        return False


# ----------------------------------------------------------------------------
# into_the_eagles_nest  (is_into_the_eagles_nest)
# ----------------------------------------------------------------------------

into_the_eagles_nest_SIGNATURE = {0x8500: '4F3A50BF477B90FE18', 0x8152: 'CD22A6', 0x83AB: 'F53A4CBF', 0x8729: '28F8'}


def is_into_the_eagles_nest(snap):
    """The 128K [a][a] dump at its menu: zt.Z80Snapshot (banks) or skoolkit's Snapshot (memory)."""
    if getattr(snap, 'banks', None) is None:
        if getattr(snap, 'machine', '48K') == '48K':
            return False
        return all(bytes(snap.memory[a:a + len(v) // 2]) == bytes.fromhex(v) for a, v in into_the_eagles_nest_SIGNATURE.items())
    if not getattr(snap, 'is128', False):
        return False
    return all(bytes(snap.read(a + i) for i in range(len(v) // 2)) == bytes.fromhex(v) for a, v in into_the_eagles_nest_SIGNATURE.items())


# ----------------------------------------------------------------------------
# phantis  (is_phantis)
# ----------------------------------------------------------------------------

phantis_ROOT = Path(__file__).resolve().parents[1]


class phantis_Part:
    def __init__(self, n, md5, plot, plot_old, copy, copy_old, mid, mid_old, stop, live_table, table, table_rows, work_attr, clean_attr, cls, signature, gvars, bitmap, xoff=3, wide=26, stride=30, stars=0xD07B, shiftbuf=0xE9DE):
        self.xoff, self.wide, self.stride, self.stars, self.shiftbuf = xoff, wide, stride, stars, shiftbuf
        self.n, self.md5, self.plot, self.plot_old = n, md5, plot, plot_old
        self.copy, self.copy_old, self.mid, self.mid_old, self.stop, self.live_table = copy, copy_old, mid, mid_old, stop, live_table
        self.table, self.table_rows, self.work_attr, self.clean_attr = table, table_rows, work_attr, clean_attr
        self.cls, self.signature, self.g, self.bitmap = cls, signature, gvars, bitmap
        self.profile = phantis_ROOT / ('docs/profiles/phantis%d.json' % n)


phantis_P1 = phantis_Part(1, 'c39caed696ba547f693546b707c9cee8', 0xC6DF, '1103C9', 0xC92D, '31B8B5', 0xC976, 'ED7B14C9', 0xC97A, 0x5B00, 0xE9FC, 15, 0xFE00, 0xEE2E,
          (0xC602, 0xC612, 0xC6CE), {0xC6DF: '1103C9', 0xC976: 'ED7B14C9', 0xC6CE: '210040', 0xE9FC: 'F0EF'},
          dict(ptr=0xC903, rows=0xC905, cols=0xC906, x=0xC907, y=0xC908, skip=0xC84B, ink=0xC910, mask=0xC911, count=0xC90F, cells=0xE563), 0xEFF0)


phantis_P2 = phantis_Part(2, '55c89bb16ffde2f58a43ed3be7b95bcf', 0xC759, '1184C9', 0xC995, 'DD21A4B5', None, None, None, None, None, 0, 0xFE00, 0xEF3C,
          (0xC74B, 0xFBF5, 0xBA6F), {0xC759: '1184C9', 0xC995: 'DD21A4B5', 0xC74B: '210040', 0xFBF5: '210040', 0xBA6F: '210040'},
          dict(ptr=0xC984, rows=0xC986, cols=0xC987, x=0xC988, y=0xC989, skip=0xC8C5, ink=0xC991, mask=0xC992, count=0xC990, cells=None), 0xF0E0, xoff=2, wide=28, stride=28, stars=None)


phantis_PARTS = {1: phantis_P1, 2: phantis_P2}


def phantis_part_of(snap):
    banks = getattr(snap, 'banks', None)
    for p in phantis_PARTS.values():
        try:
            if banks is None:
                if getattr(snap, 'machine', '48K') != '48K':
                    continue
                ok = all(bytes(snap.memory[a:a + len(v) // 2]) == bytes.fromhex(v) for a, v in p.signature.items())
            else:
                if getattr(snap, 'is128', False):
                    continue
                ok = all(phantis__peek(banks, a, len(v) // 2) == bytes.fromhex(v) for a, v in p.signature.items())
        except (KeyError, TypeError, IndexError):
            continue
        if ok:
            return p
    return None


def is_phantis(snap):
    return phantis_part_of(snap) is not None


def phantis__peek(banks, a, n):
    b = {0x4000: 5, 0x8000: 2, 0xC000: 0}[a & 0xC000]
    return bytes(banks[b][a & 0x3FFF:(a & 0x3FFF) + n])


# ----------------------------------------------------------------------------
# father_christmas  (is_father_christmas)
# ----------------------------------------------------------------------------

father_christmas_SANTA, father_christmas_ELF, father_christmas_DRAW, father_christmas_ROOM = 0x7EE7, 0x8FEE, 0x90AB, 0x7FB4


father_christmas_CALLS = {0x893D: (father_christmas_SANTA, 'h_santa', 'santa'), 0x8F41: (father_christmas_ELF, 'h_elf', 'elf'), 0x8FE7: (father_christmas_ELF, 'h_elf', 'elf'),
         0x895A: (father_christmas_DRAW, 'h_draw', 'draw'), 0x88D4: (father_christmas_ROOM, 'h_room', 'room'),
         0x893A: (0x8E2E, 'h_rest_e', 'body'), 0x8951: (0x8E2E, 'h_rest_e', 'body'), 0x8954: (0x8E00, 'h_rest_s', 'body'), 0x8940: (0x8DD2, 'h_save_s', 'body')}


father_christmas_CLS, father_christmas_CLS_OLD, father_christmas_CLS_TO = 0x83A5, bytes.fromhex('210058'), 0x83A8


def is_father_christmas(snap):
    try:
        ram = bytes(16384) + bytes(snap.ram(-1))
    except (AttributeError, TypeError):
        return False
    return len(ram) == 65536 and all(ram[a:a + 3] == b'\xcd' + z80tonex.w16(t) for a, (t, _, _) in father_christmas_CALLS.items()) and ram[father_christmas_CLS:father_christmas_CLS + 3] == father_christmas_CLS_OLD


# ----------------------------------------------------------------------------
# comando_quatro  (is_comando_quatro)
# ----------------------------------------------------------------------------

comando_quatro_SIGNATURE = {0xB602: 'CD63B6', 0xB657: 'CD0AEB', 0xB65E: 'C430B8', 0xC554: 'CD49B5', 0xB153: '210058'}


def is_comando_quatro(snap):
    banks = getattr(snap, 'banks', None)
    mem = bytes(16384) + banks[5] + banks[2] + banks[0] if banks is not None else bytes(snap.memory)
    try:
        return all(mem[a:a + len(v) // 2] == bytes.fromhex(v) for a, v in comando_quatro_SIGNATURE.items())
    except (TypeError, IndexError):
        return False


# ----------------------------------------------------------------------------
# gunrunner  (is_gunrunner)
# ----------------------------------------------------------------------------

gunrunner_SIGNATURE = {0xBC0C: 'CDA3D5CDB1D5CD3DDD', 0xD3C4: 'ED7398ECED7B9AECF3', 0xCAC6: 'DD7E053281E6', 0xF230: '38F7B65C8C45'}


def is_gunrunner(snap):
    try:
        mem = snap.memory if hasattr(snap, 'memory') else (bytes(16384) + snap.banks[5] + snap.banks[2] + snap.banks[0])
        return all(bytes(mem[a:a + len(bytes.fromhex(v))]) == bytes.fromhex(v) for a, v in gunrunner_SIGNATURE.items())
    except (AttributeError, KeyError, TypeError, IndexError):
        return False


# ----------------------------------------------------------------------------
# scooby_doo  (is_scooby_doo)
# ----------------------------------------------------------------------------

scooby_doo_SIGNATURE = {0x73AB: '21B961', 0x75B1: '21C06C35C0', 0x7320: 'ED73DD703AB861'}


def is_scooby_doo(snap):
    try:
        mem = snap.memory if hasattr(snap, 'memory') else (bytes(16384) + snap.banks[5] + snap.banks[2] + snap.banks[0])
        return all(bytes(mem[a:a + len(bytes.fromhex(v))]) == bytes.fromhex(v) for a, v in scooby_doo_SIGNATURE.items())
    except (AttributeError, KeyError, TypeError, IndexError):
        return False


# ----------------------------------------------------------------------------
# trantor  (is_trantor)
# ----------------------------------------------------------------------------

def trantor_load_profile():
    return enginekit.load_profile('trantor')


def is_trantor(snap):
    if getattr(snap, 'machine', None) != '48K':
        return False
    signature = trantor_load_profile()['signature']
    addr = signature['addr']
    expected = bytes.fromhex(signature['bytes'])
    return bytes(snap.memory[addr:addr+len(expected)]) == expected


# ----------------------------------------------------------------------------
# booty  (is_booty)
# ----------------------------------------------------------------------------

booty_SIGNATURE = {0xE9D9: '01D0070B78B120FBC9', 0xE6F9: '1B0608', 0xA834: '1B0608'}


def is_booty(snap):
    try:
        mem = snap.memory if hasattr(snap, 'memory') else (bytes(16384) + snap.banks[5] + snap.banks[2] + snap.banks[0])
        return all(bytes(mem[a:a + len(bytes.fromhex(v))]) == bytes.fromhex(v) for a, v in booty_SIGNATURE.items())
    except (AttributeError, KeyError, TypeError, IndexError):
        return False


# ----------------------------------------------------------------------------
# page_pharaoh  (is_page_pharaoh)
# ----------------------------------------------------------------------------

page_pharaoh_SIGNATURE = {0x8BB7: 'CD638C', 0x8BAA: 'CD4E8C', 0x8364: 'CD1D88', 0x7815: 'CDAF0D'}


def is_page_pharaoh(snap):
    banks = getattr(snap, 'banks', None)
    mem = bytes(16384) + banks[5] + banks[2] + banks[0] if banks is not None else bytes(snap.memory)
    try:
        return all(mem[a:a + len(v) // 2] == bytes.fromhex(v) for a, v in page_pharaoh_SIGNATURE.items())
    except (TypeError, IndexError):
        return False


# ----------------------------------------------------------------------------
# mad_mix_2  (is_mad_mix_2)
# ----------------------------------------------------------------------------

mad_mix_2_SIGNATURE = {0xABEF: 'D3FF', 0xAC43: 'D3FF', 0x6001: '01', 0x8818: 'CD76A7'}


def is_mad_mix_2(snap):
    banks = getattr(snap, 'banks', None)
    if banks is None:
        if getattr(snap, 'machine', '48K') == '48K':
            return False
        return all(bytes(snap.memory[a:a + len(v) // 2]) == bytes.fromhex(v) for a, v in mad_mix_2_SIGNATURE.items())
    if not getattr(snap, 'is128', False):
        return False
    bank = {0x4000: 5, 0x8000: 2}
    try:
        return all(bytes(banks[bank[a & 0xC000]][a & 0x3FFF:(a & 0x3FFF) + len(v) // 2]) == bytes.fromhex(v) for a, v in mad_mix_2_SIGNATURE.items())
    except (KeyError, TypeError, IndexError):
        return False


# ----------------------------------------------------------------------------
# flying_shark  (is_flying_shark)
# ----------------------------------------------------------------------------

flying_shark_STREAM = 0x9E86                 # the loader's packed stream (word zero run, word literal run, ...)


flying_shark_DEST = 0x5B00


flying_shark_BLIT, flying_shark_PLOT, flying_shark_IDLE = 0xC772, 0xAC8D, 0xA0B0


flying_shark_CALLS = {0xA112: (flying_shark_BLIT, 'h_blit', 'blit'), 0x6A9A: (flying_shark_BLIT, 'h_blit', 'blit'), 0x64C4: (flying_shark_BLIT, 'h_blank', 'blank'),
         0xA124: (flying_shark_PLOT, 'h_plot', 'plot'), 0x6A97: (flying_shark_PLOT, 'h_plot', 'plot')}


def flying_shark_stream_map(ram):
    """{live address: stream address} of the literal bytes of the loader's stream; ram is 64K."""
    out = {}
    src, dst = flying_shark_STREAM, flying_shark_DEST
    while True:
        n = ram[src] | ram[src + 1] << 8
        src += 2
        dst += n
        n = ram[src] | ram[src + 1] << 8
        src += 2
        if not n:
            return out, dst, src
        for i in range(n):
            out[(dst + i) & 0xFFFF] = src + i
        src += n
        dst += n


def is_flying_shark(snap):
    try:
        ram = bytes(16384) + bytes(snap.ram(-1))
    except (AttributeError, TypeError):
        return False
    if len(ram) != 65536 or ram[0x9E3A:0x9E3E] != bytes.fromhex('F3210058'):
        return False
    try:
        where = flying_shark_stream_map(ram)[0]
        return all(ram[where[a + i]] == b for a, (t, _, _) in flying_shark_CALLS.items() for i, b in enumerate(b'\xcd' + z80tonex.w16(t)))
    except (KeyError, IndexError):
        return False


# ----------------------------------------------------------------------------
# jillys_farm  (is_jillys_farm)
# ----------------------------------------------------------------------------

jillys_farm_SIGNATURE = {0x8200: '31C0FEF33E80ED47ED5EFB', 0x8181: 'F5E5218FA134', 0x83A8: 'C34C83'}


def is_jillys_farm(snap):
    try:
        mem = snap.memory if hasattr(snap, 'memory') else (bytes(16384) + snap.banks[5] + snap.banks[2] + snap.banks[0])
        return all(bytes(mem[a:a + len(bytes.fromhex(v))]) == bytes.fromhex(v) for a, v in jillys_farm_SIGNATURE.items())
    except (AttributeError, KeyError, TypeError, IndexError):
        return False


# ----------------------------------------------------------------------------
# that_sinking_feeling  (is_that_sinking_feeling)
# ----------------------------------------------------------------------------

that_sinking_feeling_SIGNATURE = {0x8BC0: 'CD6C8C', 0x8BCD: 'CD668C', 0x884D: '3A087D'}


def is_that_sinking_feeling(snap):
    banks = getattr(snap, 'banks', None)
    mem = bytes(16384) + banks[5] + banks[2] + banks[0] if banks is not None else bytes(snap.memory)
    try:
        return all(mem[a:a + len(v) // 2] == bytes.fromhex(v) for a, v in that_sinking_feeling_SIGNATURE.items())
    except (TypeError, IndexError):
        return False


# ----------------------------------------------------------------------------
# jsw  (is_jsw)
# ----------------------------------------------------------------------------

def jsw_load_profile():
    return enginekit.load_profile('jet_set_willy')


def is_jsw(snap):
    try:
        return enginekit.signature_matches(snap, jsw_load_profile(), '48K')
    except FileNotFoundError:
        return False


# ----------------------------------------------------------------------------
# altered_beast  (is_altered_beast)
# ----------------------------------------------------------------------------

altered_beast_SIG = (0xCF0B, bytes.fromhex('0608c50669'))


altered_beast_SIG2 = (0xAE3F, bytes.fromhex('76cdeb60cde46d'))


def is_altered_beast(snap):
    if snap.machine == '48K':
        return False
    return all(bytes(snap.memory[a:a + len(s)]) == s for a, s in (altered_beast_SIG, altered_beast_SIG2))


# ----------------------------------------------------------------------------
# bomb_jack  (is_bomb_jack)
# ----------------------------------------------------------------------------

def bomb_jack_load_profile():
    return enginekit.load_profile('bomb_jack')


def is_bomb_jack(snap):
    try:
        return enginekit.signature_matches(snap, bomb_jack_load_profile(), '48K')
    except FileNotFoundError:
        return False


# ----------------------------------------------------------------------------
# double_dragon  (is_double_dragon)
# ----------------------------------------------------------------------------

def double_dragon_load_profile():
    return enginekit.load_profile('double_dragon')


def is_double_dragon(snap):
    sig = double_dragon_load_profile()['signature']
    addr, code = int(sig['addr']), bytes.fromhex(sig['bytes'])
    return snap.machine.startswith('128K') and bytes(snap.memory[addr : addr + len(code)]) == code


# ----------------------------------------------------------------------------
# manic_miner  (is_manic_miner)
# ----------------------------------------------------------------------------

def manic_miner_load_profile():
    return enginekit.load_profile('manic_miner')


def is_manic_miner(snap):
    try:
        return enginekit.signature_matches(snap, manic_miner_load_profile(), '48K')
    except FileNotFoundError:
        return False


# ----------------------------------------------------------------------------
# arkanoid  (is_arkanoid)
# ----------------------------------------------------------------------------

def arkanoid_load_profile():
    return enginekit.load_profile('arkanoid')


def is_arkanoid(snap):
    try:
        return enginekit.signature_matches(snap, arkanoid_load_profile(), '48K')
    except FileNotFoundError:
        return False


# ----------------------------------------------------------------------------
# cybernoid  (is_cybernoid)
# ----------------------------------------------------------------------------

def cybernoid_load_profile():
    return enginekit.load_profile('cybernoid')


def is_cybernoid(snap):
    """Machine + the profile's signature bytes. The code at the signature is what the sites depend on."""
    try:
        s = cybernoid_load_profile()['signature']
        b = bytes.fromhex(s['bytes'])
        ram = snap.ram()
        if len(snap.ram(-1)) != 131072:
            return False
        return bytes(ram[s['addr'] - 16384:s['addr'] - 16384 + len(b)]) == b
    except (AttributeError, KeyError, ValueError):
        return False


# ----------------------------------------------------------------------------
# pentagram  (is_pentagram)
# ----------------------------------------------------------------------------

pentagram_SITES_ORIG={0xB03B:bytes.fromhex('cd9eb1'),0xB952:bytes.fromhex('d3fd'),0xB3EA:bytes.fromhex('dd7e1a'),0xB075:bytes.fromhex('cd78b1'),0xC344:bytes.fromhex('cd78b1')}


def pentagram_load_profile():
    return enginekit.load_profile('pentagram')


def is_pentagram(snap):
 if getattr(snap,'is128',False):return False
 try:
  mem=snap.memory;sig=pentagram_load_profile()['signature'];addr=sig['addr'];sigbytes=bytes.fromhex(sig['bytes'])
  return bytes(mem[addr:addr+len(sigbytes)])==sigbytes and all(bytes(mem[a:a+len(b)])==b for a,b in pentagram_SITES_ORIG.items())and bytes(mem[0xB3D3:0xB3D8])==bytes.fromhex('dd7e00fe01')
 except(TypeError,IndexError,AttributeError):return False


# ----------------------------------------------------------------------------
# elite_std  (is_elite_std)
# ----------------------------------------------------------------------------

elite_std__CACHE = {}


def elite_std_load_profile():
    return enginekit.load_profile('elite_std')


def elite_std__sigs():
    if 'sig' not in elite_std__CACHE:
        elite_std__CACHE['sig'] = {v: {int(a, 16): bytes.fromhex(b) for a, b in s.items()}
                         for v, s in elite_std_load_profile()['versions'].items()}
    return elite_std__CACHE['sig']


def elite_std__peek_of(snap):
    if hasattr(snap, 'is128'):
        if snap.is128:
            return None
        ram = snap.banks[5] + snap.banks[2] + snap.banks[0]
        return lambda a: ram[a - 0x4000]
    if getattr(snap, 'machine', '48K') != '48K':
        return None
    return lambda a: snap.memory[a]


def elite_std_version_of(snap):
    """'a' / 'jcv' / 'e128' for a start state of that version (48K, the profile's per-version signature), else None.
    Signatures hold at the start state only (a's 0xD09E init is later overwritten by commander data)."""
    try:
        peek = elite_std__peek_of(snap)
        if peek is None:
            return None
        for v, sig in elite_std__sigs().items():
            if all(bytes(peek(a + i) for i in range(len(b))) == b for a, b in sig.items()):
                return v
    except (KeyError, TypeError, IndexError, AttributeError):
        pass
    return None


def is_elite_std(snap):
    """A start state of one of the three standard 48K versions (version_of)."""
    return elite_std_version_of(snap) is not None


# ----------------------------------------------------------------------------
# elite  (is_elite)
# ----------------------------------------------------------------------------

elite__CACHE = {}


def elite_load_profile():
    return enginekit.load_profile('elite')


def elite__sig():
    if 'sig' not in elite__CACHE:
        elite__CACHE['sig'] = {int(a, 16): bytes.fromhex(v) for a, v in elite_load_profile()['signature'].items()}
    return elite__CACHE['sig']


def elite__read(banks, port7ffd, a):
    bank = 5 if 0x4000 <= a < 0x8000 else 2 if 0x8000 <= a < 0xC000 else port7ffd & 7
    return banks[bank][a & 0x3FFF]


def is_elite(snap):
    """The Russian 128K hack: 128K and the profile's signature bytes - the ship draw wrapper's JP at 0x9E44 and its
    body at 0xF8B4 (bank 0 at 0xC000). snap: zt.Z80Snapshot or skoolkit's Snapshot (engines.find)."""
    banks = getattr(snap, 'banks', None)
    try:
        if banks is not None and hasattr(snap, 'is128'):
            if not snap.is128:
                return False
            return all(bytes(elite__read(banks, snap.port7ffd, a + i) for i in range(len(v))) == v for a, v in elite__sig().items())
        if getattr(snap, 'machine', '48K') == '48K':
            return False
        return all(bytes(snap.memory[a:a + len(v)]) == v for a, v in elite__sig().items())
    except (KeyError, TypeError, IndexError, AttributeError):
        return False


# ----------------------------------------------------------------------------
# great_escape  (is_great_escape)
# ----------------------------------------------------------------------------

def is_great_escape(snap):
    signature=great_escape_load_profile()['signature'];at=signature['addr'];data=bytes.fromhex(signature['hex'])
    if getattr(snap,'is128',False) or getattr(snap,'machine','48K')!='48K' or snap.pc!=0x5BC5:return False
    peek=enginekit.peek(snap);actual=bytes(peek(a) for a in range(at,at+len(data)))
    return actual==data


def great_escape_load_profile():
    return enginekit.load_profile('great_escape')


# ----------------------------------------------------------------------------
# jack_the_nipper  (is_jack_the_nipper)
# ----------------------------------------------------------------------------

def jack_the_nipper_load_profile():
    return enginekit.load_profile('jack_the_nipper')


def is_jack_the_nipper(snap):
    """True only for Jack the Nipper: 48K and the address helper 0x87BB's bytes."""
    try:
        sg = jack_the_nipper_load_profile()['signature']
    except FileNotFoundError:
        return False
    if snap.machine != '48K':
        return False
    a, sig = int(sg['addr']), bytes.fromhex(sg['bytes'])
    return bytes(snap.memory[a:a + len(sig)]) == sig


# ----------------------------------------------------------------------------
# hysteria  (is_hysteria)
# ----------------------------------------------------------------------------

hysteria_GATES = 0x6208


hysteria_SCRATCH = 0xB900


# The native transition script supplies the text coordinates, width and terminator.
hysteria_MESSAGE_HASH = "630bc18809ecd3d79dbd5c5c83f9b5a351a09912e93bc4acb6858c7be50edbaf"


hysteria_GATE_DIGESTS = {
    "b3ab6982980fddf460a2f47adb428475ce9afa89092fd034499d017a35993f05",
    "fed6bfd65ee5da66fc0e409ea35bb6aa8096684702c5f059a84c2775f1fb683f",
}


# The terminal handover relies on these two native tests and their call order.
hysteria_GAME_OVER_TESTS = {
    0x8EC6: bytes.fromhex("cd31a6cd559d"),
    0x9D5E: bytes.fromhex("3ac78ab7c2588f"),
    0x8F58: bytes.fromhex("3a029e3d32029e2030cd2aab"),
}


hysteria_SITES = (
    (0xA0F9, "ed73baaa", "regular"),
    (0x9995, "ed73baaa", "giant"),
    (0xA184, "ed73baaa", "effect"),
    (0xA232, "ed73baaa", "raw"),
    (0xA3E3, "21ba88", "ground"),
    (0xA794, "ed7bbaaa", "sky"),
    (0xA2AB, "ed7bbaaa", "middle"),
    (0xA47E, "ed7bbaaa", "low_band"),
    (0xA7DD, "fdcb0e56", "bolt"),
    (0xAB66, "cd86ab", "print8"),
    (0xAB7B, "cd3fad", "print1"),
    (0x8EC3, "cd8aa3", "begin"),
    (0x8EEA, "cd9f91", "normal"),
    (0x8F1D, "c3bf8e", "finish"),
    (0x8ECF, "cd67a7", "resume_turbo"),
    (0xA0D1, "cdf1ac", "opening_xy"),
    (0x8CF1, "cd8e91", "boot_gate"),
    (0x8CF7, "cd8e91", "leave_gate"),
    (0x8ECC, "cdb0a2", "scroll"),
    (0xAC34, "01ff17", "reset"),
)


def hysteria_load_profile(retail=False):
    return enginekit.load_profile('hysteria_retail' if retail else 'hysteria')


def is_hysteria(snap):
    if snap.machine not in ("48K", "128K"):
        return False
    if sha256(bytes(snap.memory[hysteria_GATES:0x6300])).hexdigest() not in hysteria_GATE_DIGESTS:
        return False
    if snap.machine == "128K" and any(snap.memory.banks[7][0x1B00:0x2000]):
        return False
    scratch_size = len(hysteria_load_profile(retail=snap.machine == "48K")["hooks"]["scratch"]) // 2
    if any(snap.memory[hysteria_SCRATCH : hysteria_SCRATCH + scratch_size]):
        return False
    if sha256(bytes(snap.memory[0x8E79:0x8E99])).hexdigest() != hysteria_MESSAGE_HASH:
        return False
    if any(bytes(snap.memory[addr:addr + len(old)]) != old for addr, old in hysteria_GAME_OVER_TESTS.items()):
        return False
    return all(
        bytes(snap.memory[addr : addr + len(old) // 2]).hex() == old
        for addr, old, _ in hysteria_SITES
    )


# ----------------------------------------------------------------------------
# jack_the_nipper_2  (is_jack_the_nipper_2)
# ----------------------------------------------------------------------------

def jack_the_nipper_2_load_profile():
    return enginekit.load_profile('jack_the_nipper_2')


def is_jack_the_nipper_2(snap):
    """True only for Jack the Nipper II: 48K and the draw 0xB28B's first bytes."""
    try:
        sg = jack_the_nipper_2_load_profile()['signature']
    except FileNotFoundError:
        return False
    if snap.machine != '48K':
        return False
    a, sig = int(sg['addr']), bytes.fromhex(sg['bytes'])
    return bytes(snap.memory[a:a + len(sig)]) == sig


# ----------------------------------------------------------------------------
# rick_dangerous  (is_rick_dangerous)
# ----------------------------------------------------------------------------

def rick_dangerous_load_profile():
    return enginekit.load_profile('rick_dangerous')


def is_rick_dangerous(snap):
    """True only for Rick Dangerous's 128K run: the copier, the figure walk and the aligned draw's entry."""
    try:
        sg = rick_dangerous_load_profile()['signature']
    except FileNotFoundError:
        return False
    if snap.machine == '48K':
        return False
    return all(bytes(snap.memory[int(a, 16):int(a, 16) + len(bytes.fromhex(v))]) == bytes.fromhex(v)
               for a, v in sg.items())


# ----------------------------------------------------------------------------
# bubble_bobble  (is_bubble_bobble)
# ----------------------------------------------------------------------------

def bubble_bobble_load_profile():
    return enginekit.load_profile('bubble_bobble')


def is_bubble_bobble(snap):
    """128K and the profile's signature bytes (z80tonex.Z80Snapshot or SkoolKit's Snapshot)."""
    try:
        sig = bubble_bobble_load_profile()['signature']
    except (OSError, ValueError, KeyError):
        return False
    if not getattr(snap, 'is128', getattr(snap, 'machine', '') == '128K'):
        return False
    mem = bubble_bobble__addr_reader(snap)
    for a, hx in sig.items():
        a = int(a, 16)
        want = bytes.fromhex(hx)
        if bytes(mem(a + k) for k in range(len(want))) != want:
            return False
    return True


def bubble_bobble__addr_reader(snap):
    if hasattr(snap, 'banks') and isinstance(snap.banks, (list, dict)) and not hasattr(snap, 'ram'):
        o7 = getattr(snap, 'port7ffd', None)
        if o7 is None:
            o7 = getattr(snap, 'out7ffd', 0)
        banks = snap.banks
        top = o7 & 7

        def get(a):
            if a < 0x8000:
                return banks[5][a - 0x4000]
            if a < 0xC000:
                return banks[2][a - 0x8000]
            return banks[top][a - 0xC000]
        return get
    from .simrun import addr_view
    m = addr_view(snap)
    return lambda a: m[a]


# ----------------------------------------------------------------------------
# turrican_2  (is_turrican_2)
# ----------------------------------------------------------------------------

def turrican_2_load_profile():
    return enginekit.load_profile('turrican_2')


def is_turrican_2(snap):
    sig = turrican_2_load_profile()['signature']
    addr, code = int(sig['addr'], 16), bytes.fromhex(sig['bytes'])
    return snap.machine.startswith('128K') and bytes(snap.memory[addr:addr + len(code)]) == code


# ----------------------------------------------------------------------------
# fairlight  (is_fairlight)
# ----------------------------------------------------------------------------

fairlight__CACHE = {}


def fairlight_load_profile():
    return enginekit.load_profile('fairlight')


def fairlight__sig():
    if 'sig' not in fairlight__CACHE:
        fairlight__CACHE['sig'] = {int(a, 16): bytes.fromhex(v) for a, v in fairlight_load_profile()['signature'].items()}
    return fairlight__CACHE['sig']


def fairlight__read(banks, port7ffd, a):
    bank = 5 if 0x4000 <= a < 0x8000 else 2 if 0x8000 <= a < 0xC000 else port7ffd & 7
    return banks[bank][a & 0x3FFF]


def is_fairlight(snap):
    """The 128K release: the profile's signature bytes (composer row end, room clear, attribute fill, object pass)
    with bank 0 at 0xC000. snap: zt.Z80Snapshot or skoolkit's Snapshot (engines.find)."""
    banks = getattr(snap, 'banks', None)
    try:
        if banks is not None and hasattr(snap, 'is128'):
            if not snap.is128:
                return False
            return all(bytes(fairlight__read(banks, snap.port7ffd, a + i) for i in range(len(v))) == v for a, v in fairlight__sig().items())
        if getattr(snap, 'machine', '48K') == '48K':
            return False
        return all(bytes(snap.memory[a:a + len(v)]) == v for a, v in fairlight__sig().items())
    except (KeyError, TypeError, IndexError, AttributeError):
        return False


# ----------------------------------------------------------------------------
# rick_dangerous_2  (is_rick_dangerous_2)
# ----------------------------------------------------------------------------

def rick_dangerous_2_load_profile():
    return enginekit.load_profile('rick_dangerous_2')


def is_rick_dangerous_2(snap):
    """True only for Rick Dangerous 2's 128K run: the copier, the figure walk and the aligned draw's entry."""
    try:
        sg = rick_dangerous_2_load_profile()['signature']
    except FileNotFoundError:
        return False
    if snap.machine == '48K':
        return False
    return all(bytes(snap.memory[int(a, 16):int(a, 16) + len(bytes.fromhex(v))]) == bytes.fromhex(v)
               for a, v in sg.items())


# ----------------------------------------------------------------------------
# match_day_2  (is_match_day_2)
# ----------------------------------------------------------------------------

def match_day_2_load_profile():
    return enginekit.load_profile('match_day_2')


def is_match_day_2(snap):
    try:
        sg = match_day_2_load_profile()['signature']
    except FileNotFoundError:
        return False
    if snap.machine != '48K' or not sg.get('bytes'):
        return False
    sig = bytes.fromhex(sg['bytes'])
    a = int(sg['addr'])
    return bytes(snap.memory[a:a + len(sig)]) == sig


# ----------------------------------------------------------------------------
# renegade_3  (is_renegade_3)
# ----------------------------------------------------------------------------

# (address, original bytes, new: symbol or bytes). All in bank 2.
renegade_3_SITES = (
    (0x876D, 'CD8798', ('CD', 'e_top')),
    (0x87AD, 'CD119C', ('CD', 'e_copy')),
    (0x9849, 'CD55A1', ('CD', 'e_draw')),
    (0xA043, '21FF5A', ('CD', 'e_cls')),
    (0x65EB, '2135A0', ('CD', 'e_new')),
)


def is_renegade_3(snap):
    """The 128K game with bank 0 at $C000 and every site's original bytes (zt.Z80Snapshot or skoolkit Snapshot)."""
    try:
        if hasattr(snap, 'is128') and hasattr(snap, 'banks'):
            if not snap.is128:
                return False
            read = lambda a, n: bytes(snap.banks[5 if a < 0x8000 else 2][(a & 0x3FFF):(a & 0x3FFF) + n])
        else:
            if not getattr(snap, 'machine', '48K').startswith('128'):
                return False
            read = lambda a, n: bytes(snap.memory[a:a + n])
        return all(read(a, len(old) // 2) == bytes.fromhex(old) for a, old, _ in renegade_3_SITES)
    except (KeyError, TypeError, IndexError, AttributeError):
        return False


# ----------------------------------------------------------------------------
# cauldron_2  (is_cauldron_2)
# ----------------------------------------------------------------------------

def cauldron_2_load_profile():
    return enginekit.load_profile('cauldron_2')


def is_cauldron_2(snap):
    try:
        return enginekit.signature_matches(snap, cauldron_2_load_profile(), '48K')
    except (FileNotFoundError, KeyError):
        return False


# ----------------------------------------------------------------------------
# cabal  (is_cabal)
# ----------------------------------------------------------------------------

def cabal_load_profile():
    return enginekit.load_profile('cabal')


def is_cabal(snap):
    signature = cabal_load_profile()["signature"]
    addr = signature["addr"]
    expected = bytes.fromhex(signature["bytes"])
    return snap.machine == "128K" and bytes(snap.ram(0)[addr-0x4000:addr-0x4000+len(expected)]) == expected


# ----------------------------------------------------------------------------
# dynamite_dan_2  (is_dynamite_dan_2)
# ----------------------------------------------------------------------------

dynamite_dan_2_RECORD = 'dynamite_dan_2'


dynamite_dan_2__HERE = os.path.dirname(os.path.abspath(__file__))


def dynamite_dan_2__profile_path(enhanced=False):
    return os.path.join(dynamite_dan_2__HERE, '..', 'docs', 'profiles', dynamite_dan_2_RECORD + ('_enhanced' if enhanced else '') + '.json')


def dynamite_dan_2_load_profile(enhanced=False):
    return json.load(open(dynamite_dan_2__profile_path(enhanced)))


def is_dynamite_dan_2(snap):
    try:
        sg = dynamite_dan_2_load_profile()['signature']
    except FileNotFoundError:
        return False
    if snap.machine != '48K' or not sg.get('bytes'):
        return False
    sig = bytes.fromhex(sg['bytes'])
    a = int(sg['addr'])
    return bytes(snap.memory[a:a + len(sig)]) == sig


# ----------------------------------------------------------------------------
# impossamole  (is_impossamole)
# ----------------------------------------------------------------------------

# (address, original bytes, symbol or literal bytes). All sites are in bank 0 at $C000-$FFFF.
impossamole_SITES = (
    (0xC044, 'DD21B4BE', ('CD', 'h_pass', '00')),
    (0xC060, 'DD21B4BE', ('CD', 'h_pass', '00')),
    (0xC20D, 'CD7AE4', ('CD', 'h_kern0')),
    (0xC27E, 'CD7AE4', ('CD', 'h_kern1')),
    (0xC34C, 'CD7AE4', ('CD', 'h_kern2')),
    (0xC3F2, 'CD7AE4', ('CD', 'h_kern3')),
    (0xC869, '210040', ('CD', 'h_cls')),
    (0xCCCE, 'CD21FF', ('CD', 'h_sync')),
    (0xCD65, '210017', ('CD', 'h_pause')),
    (0xCD90, '212865', ('CD', 'h_resume')),
    (0xCDC3, 'CD21FF', ('CD', 'h_syncs')),
    (0xCDD5, 'CD21FF', ('CD', 'h_sync10')),
    (0xCDE7, 'CD21FF', ('CD', 'h_sync12')),
    (0xCE1A, 'CD61C5', ('CD', 'h_pub2')),
    (0xD638, 'CD69C8', ('C3', 'h_load')),
)


def is_impossamole(snap):
    """The 128K tape entry with bank 0 at $C000 (zt.Z80Snapshot or skoolkit's Snapshot): the first three sites."""
    try:
        if hasattr(snap, 'is128') and hasattr(snap, 'banks'):
            if not snap.is128 or snap.port7ffd & 7:
                return False
            read = lambda a, n: bytes(snap.banks[0][a - 0xC000:a - 0xC000 + n])
        else:
            if not getattr(snap, 'machine', '48K').startswith('128'):
                return False
            read = lambda a, n: bytes(snap.memory[a:a + n])
        return all(read(a, len(old) // 2) == bytes.fromhex(old) for a, old, _ in impossamole_SITES[:3])
    except (KeyError, TypeError, IndexError, AttributeError):
        return False


# ----------------------------------------------------------------------------
# r_type  (is_r_type)
# ----------------------------------------------------------------------------

def r_type_load_profile():
    return enginekit.load_profile('r_type')


def is_r_type(snap):
    """The 128K game at its display code: zt.Z80Snapshot (banks) or skoolkit's Snapshot (memory)."""
    sig = r_type_load_profile()['signature']
    banks = getattr(snap, 'banks', None)
    try:
        if banks is None:
            if getattr(snap, 'machine', '48K') == '48K':
                return False
            return all(bytes(snap.memory[int(a, 16):int(a, 16) + len(v) // 2]) == bytes.fromhex(v) for a, v in sig.items())
        if not getattr(snap, 'is128', False):
            return False
        return all(bytes(banks[2][int(a, 16) - 0x8000:int(a, 16) - 0x8000 + len(v) // 2]) == bytes.fromhex(v)
                   if int(a, 16) < 0xC000 else
                   bytes(banks[0][int(a, 16) - 0xC000:int(a, 16) - 0xC000 + len(v) // 2]) == bytes.fromhex(v)
                   for a, v in sig.items())
    except (KeyError, TypeError, IndexError):
        return False


# ----------------------------------------------------------------------------
# herbert  (is_herbert)
# ----------------------------------------------------------------------------

def herbert_load_profile():
    return enginekit.load_profile('herbert')


def is_herbert(snap):
    """The Mikro-Gen 48K release: the OR plotter at 8CA3 (the profile's signature)."""
    return enginekit.signature_matches(snap, herbert_load_profile(), '48K')


# ----------------------------------------------------------------------------
# metabolis  (is_metabolis)
# ----------------------------------------------------------------------------

# Site, complete displaced instructions, hook entry and fixed rejoin (if any).
metabolis_SITES = {
    0xecb2: ('00000000000000', 'irq_clock', None),
    0xecf3: ('cd6dec', None, 0xecf6),
    0xd3b5: ('227cffed4378ff', 'publish_walk', 0xd3bc),
    0xdaeb: ('ed4378ff16053a7eff', 'publish_lift', 0xdaf4),
    0xd01d: ('232304', 'row_clock_cf', 0xd020),
    0xe339: ('232304', 'row_clock_e2', 0xe33c),
    0xcfe6: ('cd76cf', 'entry_clock', 0xcfe9),
    0xe2dc: ('cd76cf', 'entry_clock', 0xe2df),
    0xcfbb: ('d92afcff', 'figure_begin', 0xcfbf),
    0xd02c: ('c1e1d1', 'figure_end', 0xd02f),
    0xe2b1: ('d92afcff', 'overlap_begin', 0xe2b5),
    0xe303: ('c1e1d1', 'overlap_end', 0xe306),
    0xcc11: ('21a05a36001120001936002b3600193600c9', 'hud_clear', None),
    0xcff3: ('56235e', 'gfx_de', 0xcff6),
    0xd030: ('7e2356', 'gfx_ad', 0xd033),
    0xd0ab: ('c5790602e6072807041804', 'bright_x', None),
    0xd0b6: ('c57818f3', 'bright_y', None),
    0xd0ba: ('7ee64020031910f8', None, 0xd0c2),
    0xd0c2: ('c1c9', None, None),
    0xd6db: ('3ec332fbff', 'tile', 0xd6e0),
    0xcb99: ('cd50e1', 'tile_text', 0xe150),
    0xe794: ('cd50e1', 'tile_text', 0xe150),
    0xde09: ('e1c110f4', 'tile_sequence', None),
    0xd19f: ('aefe0a', 'random_xor', 0xd1a2),
    0xd142: ('21426011080047', 'begin_room', 0xd149),
    0xd1f6: ('772377', 'platform', 0xd1f9),
    0xd4f5: ('7efe07', 'place', 0xd4f8),
    0xd521: ('7ee603', 'random_direction', 0xd524),
    0xd5d7: ('7eee42772310f9', 'heart', 0xd5de),
    0xd9f4: ('7e3de6075f7ee6f8b377', 'cycle_down', 0xd9fe),
    0xdd2c: ('7eee5577231b7ab320f6', 'flash', 0xdd36),
    0xdd6c: ('360723', 'final_fill', 0xdd6f),
    0xe00a: ('210058010003', 'start_fill', 0xe018),
    0xe021: ('010018', None, 0xe024),
    0xe032: ('c110e8', None, None),
    0xe024: ('1ad557', 'wipe_de', 0xe027),
    0xe099: ('210058', 'wheel_fill', 0xe0c8),
    0xe002: ('cdade0', 'cycle_up', 0xe005),
    0xe110: ('edb0c9', 'hud_copy', None),
    0xe184: ('12d179', 'text', 0xe187),
    0xe30f: ('56235e', 'row_de', 0xe312),
    0xe345: ('7e2356', 'row_ad', 0xe348),
    0xe351: ('cd9acf', 'paint', 0xe354),
    0xe36b: ('c943fa', 'finish_paint', None),
    0xe72b: ('cd9ad7', 'title_paint', 0xe72e),
    0xe72e: ('76cdfed3', None, 0xe732),
    0xe751: ('c13e01', None, 0xe754),
    0xe8b9: ('c90000', None, None),
    0xcfaa: ('c658', None, 0xcfac),
    0xe88a: ('210058018002', 'title_fill', 0xe890),
    0xe898: ('2100003e08', 'title_pass', 0xe89d),
    0xeb89: ('722310fc', 'hud_left', 0xeb8d),
    0xeb91: ('722310fc', 'hud_right', 0xeb95),
    0xf1a2: ('3e2032eacf', 'rising_done', 0xf1a7),
    0xf16a: ('7efe0a', 'random_rise', 0xf16d),
    0xf20c: ('1ae647f6047723130b78b120f3', 'end_colour', 0xf219),
}


def is_metabolis(snap):
    """The Gremlin Graphics 48K release: every patch site holds its original instructions."""
    return snap.machine == '48K' and all(bytes(snap.memory[pc:pc + len(old) // 2]) == bytes.fromhex(old)
                                         for pc, (old, _, _) in metabolis_SITES.items())


# ----------------------------------------------------------------------------
# stormlord  (is_stormlord)
# ----------------------------------------------------------------------------

stormlord_RECORD = 'stormlord'


def stormlord_load_profile():
    return enginekit.load_profile(stormlord_RECORD)


def is_stormlord(snap):
    try:
        return enginekit.signature_matches(snap, stormlord_load_profile(), '48K')
    except FileNotFoundError:
        return False


# ----------------------------------------------------------------------------
# uridium  (is_uridium)
# ----------------------------------------------------------------------------

uridium_RECORD = 'uridium'


def uridium_load_profile():
    return enginekit.load_profile(uridium_RECORD)


def is_uridium(snap):
    try:
        return enginekit.signature_matches(snap, uridium_load_profile(), '48K')
    except FileNotFoundError:
        return False


# ----------------------------------------------------------------------------
# fred  (is_fred)
# ----------------------------------------------------------------------------

fred_RECORD = 'fred'


def fred_load_profile():
    return enginekit.load_profile(fred_RECORD)


def is_fred(snap):
    try:
        return enginekit.signature_matches(snap, fred_load_profile(), '48K')
    except FileNotFoundError:
        return False


# ----------------------------------------------------------------------------
# abadia_del_crimen  (is_abadia_del_crimen)
# ----------------------------------------------------------------------------

abadia_del_crimen_RECORD = 'abadia_del_crimen'


def abadia_del_crimen_load_profile():
    return enginekit.load_profile(abadia_del_crimen_RECORD)


def is_abadia_del_crimen(snap):
    """La Abadia del Crimen (Opera Soft, 128K): every site of its sites table holds the release's bytes (docs/SITES.md:
    a new engine accepts by its table's footprint), in a SkoolKit snapshot or a z80tonex one (given its machine)."""
    from types import SimpleNamespace
    from . import sitetable
    if getattr(snap, 'machine', None) is None and getattr(snap, 'is128', False):
        snap = SimpleNamespace(machine='128K', banks=snap.banks)
    try:
        return sitetable.load(abadia_del_crimen_RECORD).accepts(snap)
    except FileNotFoundError:
        return False


# ----------------------------------------------------------------------------
# where_time_stood_still  (is_where_time_stood_still)
# ----------------------------------------------------------------------------

def is_where_time_stood_still(snap):
    """128K, and every site of docs/sites/where_time_stood_still.json holds the unpatched game's bytes. A SkoolKit
    snapshot says '128K' in .machine; a z80tonex one has only .is128."""
    from . import sitetable
    try:
        t = sitetable.load('where_time_stood_still')
        if getattr(snap, 'machine', None) is None:
            return bool(getattr(snap, 'is128', False)) and not [m for m in t.check(snap) if m[0] != 'machine']
        return t.accepts(snap)
    except (FileNotFoundError, KeyError, ValueError, AttributeError, IndexError, TypeError):
        return False


# ----------------------------------------------------------------------------
# lightforce  (is_lightforce)
# ----------------------------------------------------------------------------

lightforce_SIGNATURE = {
    0x9A73: 'F3CD4BD2CDB5DDCDC2A7CD619F',
    0xA7C2: 'C325DC',
    0xD24B: '3A04B6FE063A03B630063CFE183801AF',
    0xD2A8: 'DDE5E5D5C5F52A785C2322785CCD',
    0xD80C: 'DDE53203D8ED4306D82204D82100002201D8CB47',
    0xD86B: '21B1B5CBBE23CBBE7E87573A04D892E603C43EDB',
    0xD951: '3A03D8CB47C207DA2A08D83AB2B54F3A04D8E60328010CDDE5DD21A0AF',
    0xDA07: '2A08D83A04D8E603200F3A03D8CB47280BFE01CAACDADDE1C9DDE1C9',
    0xDBBE: 'E5DDE15E2356237E32DEDB3207DCED44C62032E6DB320EDC',
    0xDC25: '21A0AF0E007E23B62819E52346235E16002323237BCB3BCB3BCB3B835F1910FD0C18E279A7280AE12BF5CDBEDBF13D18F321000022A0AFC9',
    0xDE99: '2600292911BC621911AFB5EDA0EDA0EDA07E12C9',
}


def lightforce_mem48(snap):
    banks = getattr(snap, 'banks', None)
    return bytes(16384) + banks[5] + banks[2] + banks[0] if banks is not None else bytes(snap.memory)


def is_lightforce(snap):
    if getattr(snap, 'is128', False) or getattr(snap, 'machine', '48K') != '48K':
        return False
    try:
        mem = lightforce_mem48(snap)
        return all(mem[a:a + len(v) // 2] == bytes.fromhex(v) for a, v in lightforce_SIGNATURE.items())
    except (TypeError, IndexError, KeyError):
        return False


# ----------------------------------------------------------------------------
# dragontorc  (is_dragontorc)
# ----------------------------------------------------------------------------

def is_dragontorc(snap):
    """48K, and every site of docs/sites/dragontorc.json holds the unpatched game's bytes. A SkoolKit snapshot says
    '48K' in .machine; a z80tonex one has only .is128."""
    from . import sitetable
    try:
        t = sitetable.load('dragontorc')
        if getattr(snap, 'machine', None) is None:
            return not getattr(snap, 'is128', True) and not [m for m in t.check(snap) if m[0] != 'machine']
        return t.accepts(snap)
    except (FileNotFoundError, KeyError, ValueError, AttributeError, IndexError, TypeError):
        return False


# ----------------------------------------------------------------------------
# cybernoid_ii_the_revenge  (is_cybernoid_ii_the_revenge)
# ----------------------------------------------------------------------------

def is_cybernoid_ii_the_revenge(snap):
    """128K, and every site of docs/sites/cybernoid_ii_the_revenge.json holds the unpatched game's bytes. A SkoolKit
    snapshot says '128K' in .machine; a z80tonex one has only .is128."""
    from . import sitetable
    try:
        t = sitetable.load('cybernoid_ii_the_revenge')
        if getattr(snap, 'machine', None) is None:
            return bool(getattr(snap, 'is128', False)) and not [m for m in t.check(snap) if m[0] != 'machine']
        return t.accepts(snap)
    except (FileNotFoundError, KeyError, ValueError, AttributeError, IndexError, TypeError):
        return False


# switchblade  (is_switchblade)
# ----------------------------------------------------------------------------

def is_switchblade(snap):
    """48K, and every site of docs/sites/switchblade.json holds the unpatched game's bytes. A SkoolKit snapshot says
    '48K' in .machine; a z80tonex one has only .is128."""
    from . import sitetable
    try:
        t = sitetable.load('switchblade')
        if getattr(snap, 'machine', None) is None:
            return not getattr(snap, 'is128', True) and not [m for m in t.check(snap) if m[0] != 'machine']
        return t.accepts(snap)
    except (FileNotFoundError, KeyError, ValueError, AttributeError, IndexError, TypeError):
        return False


# uridium_plus  (is_uridium_plus)
# ----------------------------------------------------------------------------

def uridium_plus_load_profile():
    return enginekit.load_profile('uridium_plus')


def is_uridium_plus(snap):
    """48K, and every site of docs/sites/uridium_plus.json holds the unpatched game's bytes. A SkoolKit snapshot says
    '48K' in .machine; a z80tonex one has only .is128."""
    from . import sitetable
    try:
        t = sitetable.load('uridium_plus')
        if getattr(snap, 'machine', None) is None:
            return not getattr(snap, 'is128', True) and not [m for m in t.check(snap) if m[0] != 'machine']
        return t.accepts(snap)
    except (FileNotFoundError, KeyError, ValueError, AttributeError, IndexError, TypeError):
        return False


# ----------------------------------------------------------------------------
# galaxians  (is_galaxians)
# ----------------------------------------------------------------------------

def is_galaxians(snap):
    """48K, and every site of docs/sites/galaxians.json holds the unpatched game's bytes. A SkoolKit snapshot says
    '48K' in .machine; a z80tonex one has only .is128."""
    from . import sitetable
    try:
        t = sitetable.load('galaxians')
        if getattr(snap, 'machine', None) is None:
            return not getattr(snap, 'is128', True) and not [m for m in t.check(snap) if m[0] != 'machine']
        return t.accepts(snap)
    except (FileNotFoundError, KeyError, ValueError, AttributeError, IndexError, TypeError):
        return False


# match_point  (is_match_point)
# ----------------------------------------------------------------------------

def is_match_point(snap):
    """48K, and every site of docs/sites/match_point.json holds the unpatched game's bytes. A SkoolKit snapshot says
    '48K' in .machine; a z80tonex one has only .is128."""
    from . import sitetable
    try:
        t = sitetable.load('match_point')
        if getattr(snap, 'machine', None) is None:
            return not getattr(snap, 'is128', True) and not [m for m in t.check(snap) if m[0] != 'machine']
        return t.accepts(snap)
    except (FileNotFoundError, KeyError, ValueError, AttributeError, IndexError, TypeError):
        return False


# h_e_r_o  (is_h_e_r_o)
# ----------------------------------------------------------------------------

def is_h_e_r_o(snap):
    """48K, and every site of docs/sites/h_e_r_o.json holds the unpatched game's bytes. A SkoolKit snapshot says '48K' in
    .machine; a z80tonex one has only .is128."""
    from . import sitetable
    try:
        t = sitetable.load('h_e_r_o')
        if getattr(snap, 'machine', None) is None:
            return not getattr(snap, 'is128', True) and not [m for m in t.check(snap) if m[0] != 'machine']
        return t.accepts(snap)
    except (FileNotFoundError, KeyError, ValueError, AttributeError, IndexError, TypeError):
        return False


# el_misterio_del_nilo  (is_el_misterio_del_nilo)
# ----------------------------------------------------------------------------

def el_misterio_del_nilo_load_profile():
    return enginekit.load_profile('el_misterio_del_nilo')


def is_el_misterio_del_nilo(snap):
    """48K, and every site of docs/sites/el_misterio_del_nilo.json holds the unpatched game's bytes."""
    from . import sitetable
    try:
        t = sitetable.load('el_misterio_del_nilo')
        if getattr(snap, 'machine', None) is None:
            return not getattr(snap, 'is128', True) and not [m for m in t.check(snap) if m[0] != 'machine']
        return t.accepts(snap)
    except (FileNotFoundError, KeyError, ValueError, AttributeError, IndexError, TypeError):
        return False


# international_karate  (is_ik)
# ----------------------------------------------------------------------------

def is_international_karate(snap):
    """48K, and every site of docs/sites/international_karate.json holds the unpatched game's bytes. A SkoolKit snapshot says '48K' in
    .machine; a z80tonex one has only .is128."""
    from . import sitetable
    try:
        t = sitetable.load('international_karate')
        if getattr(snap, 'machine', None) is None:
            return not getattr(snap, 'is128', True) and not [m for m in t.check(snap) if m[0] != 'machine']
        return t.accepts(snap)
    except (FileNotFoundError, KeyError, ValueError, AttributeError, IndexError, TypeError):
        return False


# barbarian_the_ultimate_warrior  (is_barbarian_the_ultimate_warrior)
# ----------------------------------------------------------------------------

def is_barbarian_the_ultimate_warrior(snap):
    """48K, and every site of docs/sites/barbarian_the_ultimate_warrior.json holds the unpatched game's bytes. A SkoolKit
    snapshot says '48K' in .machine; a z80tonex one has only .is128."""
    from . import sitetable
    try:
        t = sitetable.load('barbarian_the_ultimate_warrior')
        if getattr(snap, 'machine', None) is None:
            return not getattr(snap, 'is128', True) and not [m for m in t.check(snap) if m[0] != 'machine']
        return t.accepts(snap)
    except (FileNotFoundError, KeyError, ValueError, AttributeError, IndexError, TypeError):
        return False


# krakout  (is_krakout)
# ----------------------------------------------------------------------------

def is_krakout(snap):
    """48K, and every site of docs/sites/krakout.json holds the unpatched game's bytes. A SkoolKit snapshot says
    '48K' in .machine; a z80tonex one has only .is128."""
    from . import sitetable
    try:
        t = sitetable.load('krakout')
        if getattr(snap, 'machine', None) is None:
            return not getattr(snap, 'is128', True) and not [m for m in t.check(snap) if m[0] != 'machine']
        return t.accepts(snap)
    except (FileNotFoundError, KeyError, ValueError, AttributeError, IndexError, TypeError):
        return False


# who_dares_wins_ii  (is_who_dares_wins_ii)
# ----------------------------------------------------------------------------

def is_who_dares_wins_ii(snap):
    """48K, and every site of docs/sites/who_dares_wins_ii.json holds the unpatched game's bytes. A SkoolKit snapshot
    says '48K' in .machine; a z80tonex one has only .is128."""
    from . import sitetable
    try:
        t = sitetable.load('who_dares_wins_ii')
        if getattr(snap, 'machine', None) is None:
            return not getattr(snap, 'is128', True) and not [m for m in t.check(snap) if m[0] != 'machine']
        return t.accepts(snap)
    except (FileNotFoundError, KeyError, ValueError, AttributeError, IndexError, TypeError):
        return False


# druid  (is_druid)
# ----------------------------------------------------------------------------

def is_druid(snap):
    """48K, and every site of docs/sites/druid.json holds the unpatched game's bytes. A SkoolKit snapshot says '48K' in
    .machine; a z80tonex one has only .is128."""
    from . import sitetable
    try:
        t = sitetable.load('druid')
        if getattr(snap, 'machine', None) is None:
            return not getattr(snap, 'is128', True) and not [m for m in t.check(snap) if m[0] != 'machine']
        return t.accepts(snap)
    except (FileNotFoundError, KeyError, ValueError, AttributeError, IndexError, TypeError):
        return False


def is_antiquity_jones(snap):
    """128K, and every site of docs/sites/antiquity_jones.json holds the unpatched game's bytes. A SkoolKit snapshot says
    '128K' in .machine; a z80tonex one has only .is128."""
    from . import sitetable
    try:
        t = sitetable.load('antiquity_jones')
        if getattr(snap, 'machine', None) is None:
            return bool(getattr(snap, 'is128', False)) and not [m for m in t.check(snap) if m[0] != 'machine']
        return t.accepts(snap)
    except (FileNotFoundError, KeyError, ValueError, AttributeError, IndexError, TypeError):
        return False


# majikazo  (is_majikazo)
# ----------------------------------------------------------------------------

def majikazo_load_profile():
    return enginekit.load_profile('majikazo')


def is_majikazo(snap):
    """48K, and every site of docs/sites/majikazo.json holds the unpatched game's bytes."""
    from . import sitetable
    try:
        t = sitetable.load('majikazo')
        if getattr(snap, 'machine', None) is None:
            return not getattr(snap, 'is128', True) and not [m for m in t.check(snap) if m[0] != 'machine']
        return t.accepts(snap)
    except (FileNotFoundError, KeyError, ValueError, AttributeError, IndexError, TypeError):
        return False


# kinetik  (is_kinetik)
# ----------------------------------------------------------------------------

def is_kinetik(snap):
    """128K snapshot, and every site of docs/sites/kinetik.json holds the unpatched game's bytes. A SkoolKit snapshot
    says '128K' in .machine; a z80tonex one has only .is128."""
    from . import sitetable
    try:
        t = sitetable.load('kinetik')
        if getattr(snap, 'machine', None) is None:
            return bool(getattr(snap, 'is128', False)) and not [m for m in t.check(snap) if m[0] != 'machine']
        return t.accepts(snap)
    except (FileNotFoundError, KeyError, ValueError, AttributeError, IndexError, TypeError):
        return False


# eugene_lord_of_the_bathroom  (is_eugene_lord_of_the_bathroom)
# ----------------------------------------------------------------------------

def is_eugene_lord_of_the_bathroom(snap):
    """128K, and every site of docs/sites/eugene_lord_of_the_bathroom.json holds the unpatched game's bytes (48K Manic
    Miner hack on a 128K snapshot). A SkoolKit snapshot says '128K' in .machine; a z80tonex one has only .is128."""
    from . import sitetable
    try:
        t = sitetable.load('eugene_lord_of_the_bathroom')
        if getattr(snap, 'machine', None) is None:
            return bool(getattr(snap, 'is128', False)) and not [m for m in t.check(snap) if m[0] != 'machine']
        return t.accepts(snap)
    except (FileNotFoundError, KeyError, ValueError, AttributeError, IndexError, TypeError):
        return False


# karnov  (is_karnov)
# ----------------------------------------------------------------------------

def is_karnov(snap):
    """48K, and every site of docs/sites/karnov.json holds the unpatched game's bytes."""
    from . import sitetable
    try:
        t = sitetable.load('karnov')
        if getattr(snap, 'machine', None) is None:
            return not getattr(snap, 'is128', True) and not [m for m in t.check(snap) if m[0] != 'machine']
        return t.accepts(snap)
    except (FileNotFoundError, KeyError, ValueError, AttributeError, IndexError, TypeError):
        return False


# thunderbirds  (is_thunderbirds)
# ----------------------------------------------------------------------------

def is_thunderbirds(snap):
    """128K, and every site of docs/sites/thunderbirds.json holds the unpatched game's bytes."""
    from . import sitetable
    try:
        return sitetable.load('thunderbirds').accepts(snap)
    except (FileNotFoundError, KeyError, ValueError, AttributeError, IndexError, TypeError):
        return False


# sir_lancelot  (is_sir_lancelot)
# ----------------------------------------------------------------------------

def is_sir_lancelot(snap):
    """48K, and every site of docs/sites/sir_lancelot.json holds the unpatched game's bytes. A SkoolKit snapshot says
    '48K' in .machine; a z80tonex one has only .is128."""
    from . import sitetable
    try:
        t = sitetable.load('sir_lancelot')
        if getattr(snap, 'machine', None) is None:
            return not getattr(snap, 'is128', True) and not [m for m in t.check(snap) if m[0] != 'machine']
        return t.accepts(snap)
    except (FileNotFoundError, KeyError, ValueError, AttributeError, IndexError, TypeError):
        return False


# three_weeks_in_paradise  (is_three_weeks_in_paradise)
# ----------------------------------------------------------------------------

def is_three_weeks_in_paradise(snap):
    """48K, and every site of docs/sites/three_weeks_in_paradise.json holds the unpatched game's bytes (the 128K release
    is engine three_weeks)."""
    from . import sitetable
    try:
        t = sitetable.load('three_weeks_in_paradise')
        if getattr(snap, 'machine', None) is None:
            return not getattr(snap, 'is128', True) and not [m for m in t.check(snap) if m[0] != 'machine']
        return t.accepts(snap)
    except (FileNotFoundError, KeyError, ValueError, AttributeError, IndexError, TypeError):
        return False


# la_espada_sagrada  (is_la_espada_sagrada)
# ----------------------------------------------------------------------------

def is_la_espada_sagrada(snap):
    """48K, and every site of docs/sites/la_espada_sagrada.json holds the unpatched game's bytes."""
    from . import sitetable
    try:
        t = sitetable.load('la_espada_sagrada')
        if getattr(snap, 'machine', None) is None:
            return not getattr(snap, 'is128', True) and not [m for m in t.check(snap) if m[0] != 'machine']
        return t.accepts(snap)
    except (FileNotFoundError, KeyError, ValueError, AttributeError, IndexError, TypeError):
        return False


# automania  (is_automania)
# ----------------------------------------------------------------------------

def is_automania(snap):
    """128K snapshot, and every site of docs/sites/automania.json holds the unpatched game's bytes. A SkoolKit snapshot
    says '128K' in .machine; a z80tonex one has only .is128."""
    from . import sitetable
    try:
        t = sitetable.load('automania')
        if getattr(snap, 'machine', None) is None:
            return bool(getattr(snap, 'is128', False)) and not [m for m in t.check(snap) if m[0] != 'machine']
        return t.accepts(snap)
    except (FileNotFoundError, KeyError, ValueError, AttributeError, IndexError, TypeError):
        return False


# dingo  (is_dingo)
# ----------------------------------------------------------------------------

def is_dingo(snap):
    """48K, and every site of docs/sites/dingo.json holds the unpatched game's bytes."""
    from . import sitetable
    try:
        t = sitetable.load('dingo')
        if getattr(snap, 'machine', None) is None:
            return not getattr(snap, 'is128', True) and not [m for m in t.check(snap) if m[0] != 'machine']
        return t.accepts(snap)
    except (FileNotFoundError, KeyError, ValueError, AttributeError, IndexError, TypeError):
        return False


# snare  (is_snare)
# ----------------------------------------------------------------------------

def is_snare(snap):
    """128K, and every site of docs/sites/snare.json holds the unpatched game's bytes. The snapshot's header says '+2'
    (SkoolKit '+2' or '128K'), so the machine string is not compared; the sites decide."""
    from . import sitetable
    try:
        t = sitetable.load('snare')
        if getattr(snap, 'machine', None) is None:
            return getattr(snap, 'is128', False) and not [m for m in t.check(snap) if m[0] != 'machine']
        return snap.machine in ('128K', '+2') and not [m for m in t.check(snap) if m[0] != 'machine']
    except (FileNotFoundError, KeyError, ValueError, AttributeError, IndexError, TypeError):
        return False


# freddy_hardest  (is_freddy_hardest)
# ----------------------------------------------------------------------------

def is_freddy_hardest(snap):
    """128K, and every site of docs/sites/freddy_hardest.json holds the unpatched game's bytes (48K game on a 128K snapshot)."""
    from . import sitetable
    try:
        t = sitetable.load('freddy_hardest')
        if getattr(snap, 'machine', None) is None:
            return bool(getattr(snap, 'is128', False)) and not [m for m in t.check(snap) if m[0] != 'machine']
        return t.accepts(snap)
    except (FileNotFoundError, KeyError, ValueError, AttributeError, IndexError, TypeError):
        return False


# jet_set_willy_2  (is_jet_set_willy_2)
# ----------------------------------------------------------------------------

def is_jet_set_willy_2(snap):
    """48K, and every site of docs/sites/jet_set_willy_2.json holds the unpatched game's bytes."""
    from . import sitetable
    try:
        t = sitetable.load('jet_set_willy_2')
        if getattr(snap, 'machine', None) is None:
            return not getattr(snap, 'is128', True) and not [m for m in t.check(snap) if m[0] != 'machine']
        return t.accepts(snap)
    except (FileNotFoundError, KeyError, ValueError, AttributeError, IndexError, TypeError):
        return False


def is_the_sacred_armour_of_antiriad(snap):
    """48K, and every site of docs/sites/the_sacred_armour_of_antiriad.json holds the unpatched game's bytes. A
    SkoolKit snapshot says '48K' in .machine; a z80tonex one has only .is128."""
    from . import sitetable
    try:
        t = sitetable.load('the_sacred_armour_of_antiriad')
        if getattr(snap, 'machine', None) is None:
            return not getattr(snap, 'is128', True) and not [m for m in t.check(snap) if m[0] != 'machine']
        return t.accepts(snap)
    except (FileNotFoundError, KeyError, ValueError, AttributeError, IndexError, TypeError):
        return False


# way_of_the_tiger_1986_kixx  (is_way_of_the_tiger_1986_kixx)
# ----------------------------------------------------------------------------

def is_way_of_the_tiger_1986_kixx(snap):
    """48K, and every site of docs/sites/way_of_the_tiger_1986_kixx.json holds the unpatched game's bytes."""
    from . import sitetable
    try:
        t = sitetable.load('way_of_the_tiger_1986_kixx')
        if getattr(snap, 'machine', None) is None:
            return not getattr(snap, 'is128', True) and not [m for m in t.check(snap) if m[0] != 'machine']
        return t.accepts(snap)
    except (FileNotFoundError, KeyError, ValueError, AttributeError, IndexError, TypeError):
        return False


# ----------------------------------------------------------------------------
# skool_daze  (is_skool_daze)
# ----------------------------------------------------------------------------

def skool_daze_load_profile():
    return enginekit.load_profile('skool_daze')


def is_skool_daze(snap):
    """48K, and the signature of docs/profiles/skool_daze.json."""
    try:
        return enginekit.signature_matches(snap, skool_daze_load_profile(), '48K')
    except FileNotFoundError:
        return False


# ----------------------------------------------------------------------------
# back_to_skool  (is_back_to_skool)
# ----------------------------------------------------------------------------

def back_to_skool_load_profile():
    return enginekit.load_profile('back_to_skool')


def is_back_to_skool(snap):
    """48K, and the signature of docs/profiles/back_to_skool.json."""
    try:
        return enginekit.signature_matches(snap, back_to_skool_load_profile(), '48K')
    except FileNotFoundError:
        return False


# ----------------------------------------------------------------------------
# navy_seals  (is_navy_seals)
# ----------------------------------------------------------------------------

def is_navy_seals(snap):
    """128K, and every site of docs/sites/navy_seals.json holds the loader snapshot's bytes. A SkoolKit snapshot says
    '128K' in .machine; a z80tonex one has only .is128."""
    from . import sitetable
    try:
        t = sitetable.load('navy_seals')
        if getattr(snap, 'machine', None) is None:
            return bool(getattr(snap, 'is128', False)) and not [m for m in t.check(snap) if m[0] != 'machine']
        return t.accepts(snap)
    except (FileNotFoundError, KeyError, ValueError, AttributeError, IndexError, TypeError):
        return False
