"""Dan Dare: Pilot of the Future (Virgin Games, 1986, 48K) - engine 'dan_dare': the three figures the compositor draws
(Dan and the two enemy slots: Treens, the flying mines, the Mekon) and the wall guns' shots become hardware sprites;
the ULA keeps the scenery, panel, text and the figures' bullets. Facts and decisions: games/dan_dare.md; hooks:
asm/dan_dare_hooks.asm (the design is in its header).

The pixel stores of the compositor's two passes, of the shots and of the forced ink become LD A,(HL) (same length,
time and memory cycle; A dead after each), so nothing of a figure reaches the screen. The compositor's two entries
and the shot routine's call are wrapped: after the original returns, its record gives the sprites - the shape's
pixels where the draw pass ORed them, masked columns left out, colours from a table built here from the colour map.
"""
import collections
import json
import os

from . import enginekit

RECORD = 'dan_dare'
ROM_ORG = 0x386E
ALT_PAGE = 24                   # the alt ROM image's page (bank 12)
STATE = 21                      # z80tonex.STUB_PAGE_HI: hook_page_data, at slot 4 (0x8000) inside the hooks
CTP = 26                        # colour table pages 26-30 (banks 13-15), at slot 0 inside the figure hook
CT_PAGES = 5
TAIL_ADDR = 0x6500              # untouched from the tape start (scan, 4,000 frames into play) and in the recording;
                                # 0x5B00 is NEXLOAD's: the plain and sprite builds hung in JNext with it there
SPRTAB, GFX0 = 0xCF00, 0xD100
DRAWF, SHOTS = 0x6296, 0x6299
SLOTS = (0xC011, 0xC03B, 0xC065)          # Dan, enemy 1, enemy 2
E_ERASE, E_DRAW, BODY = 0xAF37, 0xAF3A, 0xAF3F
SHOT_CALL, SHOT_RET, SHOT_RTN = 0x9CEB, 0x9CEE, 0xAE33
FORCE = 0xA8D8                            # the ink forcing routine (43160)
STORES = (45133, 45143, 45153, 45163, 45173,     # the erase pass's LD (HL),A (0xB03E)
          45220, 45229, 45238, 45247, 45256,     # the draw pass's (0xB096)
          44630, 44679, 43257)                   # the shots' erase and draw, the forced ink
SPR_SHOT = 36
COLOURS = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'docs', 'profiles', 'dan_dare_colours.json')

SITES = {   # addr: (original, new opcode or None, hook symbol, kind, continuation)
    E_ERASE: ('af1802', 0xC3, 'e_c0', 'figure', None),
    E_DRAW: ('3eff32', 0xC3, 'e_c1', 'figure', None),
    SHOT_CALL: ('cd33ae', 0xCD, 'e_sh', 'shots', SHOT_RET),
    0xB556: ('112100', 0xC3, 'e_clr', 'play-area clear', 0xB559),
    0xB54C: ('3e4711', 0xC3, 'e_pnl', 'panel', 0xB551),
    0x9D37: ('af3201', 0xC3, 'e_fad', 'fade', 0x9D3B),
    0xB105: ('dc0cb1', 0xDC, 'e_mir', 'mirror', 0xB108),
    0xAA23: ('fd210062', 0xC3, 'e_bul', 'bullets', None),       # the 4th byte (0x62) stays, never reached
}
CMP = [i for i in list(range(0, 24)) + [26, 27]]              # all but T, MEMPTR; R (15) included (patch.preserve-r)
BUL = 0xAA23
BULLETS = 0x6200
DASH_PCS = (43660, 43713)
BUL_STORES = {43660: ('36ff', '1eff'), 43713: ('3600', '1e00'),   # dash drawn / erased -> LD E,n (one M1, E dead)
              43673: ('77', '7e'), 43738: ('77', '7e')}           # the bullet's ink / the room's put back -> LD A,(HL)
SPR_BUL, PAT_BUL = 40, 44
STORE_PCS = frozenset(STORES) | frozenset(BUL_STORES)
BUL_CMP = [i for i in CMP if i != 0]     # A at 0xAA23's return: the last entry's restore left the attribute in A (the
                                         # patch: the unrestored one); dead at all three returns (0xB41C, 0xBA5E, a HALT
                                         # then 0xBE8C load A first)
# interior addresses the original's own flow reaches inside a site (expected counts: the site's) and the rest (never)
SEQUELS = {0xAF38: (E_ERASE,), 0xAF3C: (E_ERASE, E_DRAW), 0xB54E: (0xB54C,), 0x9D38: (0x9D37,)}
INTERIORS = tuple(a + k for a, s in SITES.items() for k in (1, 2))


def load_profile():
    return enginekit.load_profile(RECORD)


def is_dan_dare(snap):
    try:
        return enginekit.signature_matches(snap, load_profile(), '48K')
    except FileNotFoundError:
        return False


# ---------------------------------------------------------------------------------------------
# colours: the palette, the default colour of each type, the colour map (graphics byte -> 8 nibbles)
# ---------------------------------------------------------------------------------------------

PALETTE = [0x00, 0x34, 0xF6, 0x2C, 0x92, 0x49, 0x1F, 0xC0, 0x80, 0x9C, 0x1C, 0xF4, 0x6E, 0xE0, 0xFC, 0xFF]
# 16 sprite colours, RRRGGGBB, index 0 transparent: 1 Dan's uniform, 2 skin, 3 Dan's cap, 4 gun metal, 5 boots, 6 the
# bullets' cyan, 7 Treen tunic, 8 Treen legs, 9 Treen skin, 10 the Mekon's head, 11 its chair, 12 mine shell, 13 mine
# lights, 14 wall-gun shots, 15 white (the flash frames, the bullets' white)
TYPE_COLOUR = {0: 1, 1: 1, 2: 1, 3: 1, 4: 1, 5: 1, 6: 15, 7: 1, 8: 1, 9: 1, 10: 1, 11: 15, 12: 1, 13: 1, 14: 1, 15: 1, 16: 7, 17: 7, 18: 7, 19: 7, 20: 7, 21: 7, 22: 7, 23: 7, 24: 7, 25: 7, 26: 7, 27: 7, 28: 7, 29: 7, 30: 7, 31: 7, 32: 7, 33: 7, 34: 7, 35: 7, 36: 7, 37: 7, 38: 7, 39: 7, 40: 15, 41: 7, 42: 15, 43: 10, 44: 10, 45: 10, 46: 10, 47: 10, 48: 10, 49: 12, 50: 12, 51: 12, 52: 12, 64: 14, 65: 6, 66: 15}
# each type's default index; 64 the wall-gun shots, 65 / 66 the bullets' dashes (ink 5 / 7)


def colours_from_map(cmap):
    """The colours a build uses from a colour map {key: [check, kind, 8 indexes]} (key: the graphics byte's address
    as hex, as the tape has it; check: that byte, so a map from another release is ignored)."""
    return {'palette': list(PALETTE), 'types': dict(TYPE_COLOUR),
            'map': {int(k, 16): (list(e[2]), e[0]) for k, e in cmap.items() if k != 'palette'}}


def load_colours(path=None):
    """{'palette', 'types', 'map': {address: (8 indexes, check)}} from the build's colour map
    (recolour.build_colours_path: the selftest guard's empty map when set)."""
    from . import coloursheet
    from .recolour import build_colours_path
    return colours_from_map(coloursheet.load(path or build_colours_path(COLOURS)))


def type_info(mem, t):
    e = SPRTAB + 4 * t
    return mem[e] | ((mem[e + 1] + 209) & 255) << 8, mem[e + 2], mem[e + 3]


def colour_of(cols, t, g, bit, mem=None):
    """Palette index of bit `bit` (7 = left) of graphics byte g of type t (mem: the tape's graphics, for the entry's
    check byte; an entry whose check differs is ignored)."""
    e = cols['map'].get(g)
    if e and e[0][7 - bit] and (mem is None or e[1] == mem[g]):
        return e[0][7 - bit]
    return cols['types'].get(t, 1)


def pixel_colour(mem, cols, t, r, x, mirrored):
    """Colour index of pixel x (0 = left) of line r of type t as drawn (0 = not set). mem holds the graphics as the
    tape has them; mirrored: the game has flipped them (the colour map is keyed by the tape's bytes)."""
    g0, w, h = type_info(mem, t)
    if mirrored:
        x = 8 * w - 1 - x
    g, bit = g0 + r * w + x // 8, 7 - x % 8
    return colour_of(cols, t, g, bit, mem) if mem[g] >> bit & 1 else 0


def colour_table(mem, cols):
    """-> (pages bytes (CT_PAGES x 8K), directory 192 bytes, mirrored directory 192 bytes): per type, 4 pattern bytes
    per graphics byte, as the tape has the graphics and mirrored; no block across a page."""
    pages = bytearray(CT_PAGES * 8192)
    dirs = [bytearray(192), bytearray(192)]
    pg, off = 0, 0
    for t in range(64):
        g0, w, h = type_info(mem, t)
        if not w or not h:
            continue
        n = 4 * w * h
        for mir in (0, 1):
            if off + n > 8192:
                pg, off = pg + 1, 0
            if pg >= CT_PAGES:
                raise ValueError('colour table: more than %d pages' % CT_PAGES)
            dirs[mir][3 * t:3 * t + 3] = bytes([pg, off & 255, off >> 8])
            k = pg * 8192 + off
            for r in range(h):
                for x in range(0, 8 * w, 2):
                    pages[k] = pixel_colour(mem, cols, t, r, x, mir) << 4 | pixel_colour(mem, cols, t, r, x + 1, mir)
                    k += 1
            off += n
    return bytes(pages), bytes(dirs[0]), bytes(dirs[1])


SHOT_TYPE = 64                  # the colour table's key for the shots' default colour


BUL_TYPES = (65, 66)            # the colour table's keys for the bullets' dashes: ink 5, ink 7


def shot_patterns(mem, cols):
    """-> (the bullets' two dash patterns, 4-bit 16 x 16, 8 x 1 at the top left: 256 bytes; the shots' colour rows:
    4 directions x 8 rows x 4 pattern bytes, 128 bytes)."""
    dash = bytearray()
    for t in BUL_TYPES:
        c = cols['types'].get(t, 15)
        dash += bytes([c << 4 | c] * 4) + bytes(124)
    ct = bytearray()
    for d in range(4):
        g = mem[49717 + 2 * d] | mem[49718 + 2 * d] << 8
        for r in range(8):
            b = mem[g + r]
            for q in range(4):
                hi, lo = 7 - 2 * q, 6 - 2 * q
                ct.append((colour_of(cols, SHOT_TYPE, g + r, hi, mem) if b >> hi & 1 else 0) << 4 |
                          (colour_of(cols, SHOT_TYPE, g + r, lo, mem) if b >> lo & 1 else 0))
    return bytes(dash), bytes(ct)


# ---------------------------------------------------------------------------------------------
# the patch
# ---------------------------------------------------------------------------------------------

class DanDarePatch:
    name = 'Dan Dare figures and shots -> hardware sprites (altrom + state page at slot 4, colour table at slot 0)'

    def __init__(self, prof=None, cols=None):
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code = bytes.fromhex(h['rom'])
        self.page_code = bytes.fromhex(h['page'])
        self.stub_extra = bytes.fromhex(h['setup'])
        self.setup_call = 0xD000
        self.uses_printer_buffer = False
        self.tail_addr = TAIL_ADDR
        self.cols = cols or load_colours()
        self.regblock = ROM_ORG + len(self.rom_code)
        if self.regblock + 20 > 0x3D00:
            raise ValueError('ROM hooks too long')
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (ROM_ORG, self.regblock + 20)
        from .build import rom48
        rom = rom48()
        if any(b != 0xFF for b in rom[ROM_ORG:self.regblock + 20]):
            raise ValueError('alt ROM hook range is not free ($FF) in the 48K ROM')
        page = bytearray(rom[0x2000:0x4000])
        page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(self.rom_code)] = self.rom_code
        self.page = bytes(page)
        self.sites = []
        for a, (old, op, sym, kind, cont) in SITES.items():
            self.sites.append((a, bytes.fromhex(old), bytes([op]) + self.syms[sym].to_bytes(2, 'little')))
        for a in STORES:
            self.sites.append((a, b'\x77', b'\x7e'))
        for a, (old, new) in BUL_STORES.items():
            self.sites.append((a, bytes.fromhex(old), bytes.fromhex(new)))
        self.hook_page_data = self.page_code
        self.ct = b''
        self.extra_banks = {}

    def tables(self, mem):
        """The state page and colour table from the game's graphics (mem: 64K view) and the colours."""
        ct, dirb, dir2 = colour_table(mem, self.cols)
        p = bytearray(self.page_code)
        s = self.syms
        p[s['DIR'] - 0x8000:s['DIR'] - 0x8000 + 192] = dirb
        p[s['DIR2'] - 0x8000:s['DIR2'] - 0x8000 + 192] = dir2
        dash, sct = shot_patterns(mem, self.cols)
        p[s['DASHPAT'] - 0x8000:s['DASHPAT'] - 0x8000 + 256] = dash
        p[s['SHOTCT'] - 0x8000:s['SHOTCT'] - 0x8000 + 128] = sct
        p[s['PALETTE'] - 0x8000:s['PALETTE'] - 0x8000 + 16] = bytes(self.cols['palette'])
        return bytes(p), ct

    def apply(self, snap):
        if snap.is128:
            raise ValueError('Dan Dare patch expects the 48K snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        for a, old, new in self.sites:
            cur = bytes(ram[a - 0x4000:a - 0x4000 + len(old)])
            if cur != old:
                raise ValueError('unexpected code at %04X (%s, expected %s)' % (a, cur.hex(), old.hex()))
        mem = bytes(0x4000) + bytes(ram)
        self.hook_page_data, self.ct = self.tables(mem)
        for a, old, new in self.sites:
            ram[a - 0x4000:a - 0x4000 + len(new)] = new
        snap.banks[5] = bytes(ram[0:16384])
        snap.banks[2] = bytes(ram[16384:32768])
        snap.banks[0] = bytes(ram[32768:49152])
        ct = self.ct + bytes(6 * 8192 - len(self.ct))
        self.extra_banks = {12: self.page + bytes(8192), 13: ct[:16384], 14: ct[16384:32768], 15: ct[32768:]}


# ---------------------------------------------------------------------------------------------
# colour sheets and recolour (docs/COLOURS.md)
# ---------------------------------------------------------------------------------------------

RECOLOUR = {'game': RECORD, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'note': 'Dan Dare colours: graphics byte (hex, as the tape has it) -> [the byte, kind, 8 palette indexes, '
                    'bit 7 first]; 0 = the type\'s default (nexclash/dan_dare.py TYPE_COLOUR, PALETTE).'}
GFX_END = 0xE220                # the drawn types' graphics: 0xD100-0xE21F (types 0-52); the shots' at 0xC215-0xC234
SHOT_GFX = (0xC215, 0xC235)


def colour_identity(peek):
    """What a colour map or sheet means for this build (docs/COLOURS.md "Identity")."""
    import hashlib
    src = bytes(peek(a) for a in range(SPRTAB, GFX_END)) + bytes(peek(a) for a in range(*SHOT_GFX))
    return {'schema': 1, 'game': RECORD, 'engine': 'dan_dare',
            'keys': 'dan_dare-1: graphics byte address as the tape has it (unmirrored), bit 7 the left pixel',
            'inputs': hashlib.md5(src).hexdigest(), 'geometry': None}


def _is_build(nex):
    """ValueError unless nex is this engine's sprite build: the hook code in the alt ROM page and the sites."""
    from .recolour import banks
    bk = banks(nex)
    prof = load_profile()
    rom = bytes.fromhex(prof['hooks']['rom'])
    if bk.get(12, b'')[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(rom)] != rom:
        raise ValueError('not a Dan Dare sprite build (no dan_dare hooks in bank 12)')
    page = bytes.fromhex(prof['hooks']['page'])
    code = prof['hooks']['syms']['DIR']
    code = int(code, 16) - 0x8000
    if bk.get(10, b'')[0x2000:0x2000 + code] != page[:code]:
        raise ValueError('not a Dan Dare sprite build (the state page code differs)')
    ram = bk[5] + bk[2] + bk[0]
    for a, (old, op, sym, kind, cont) in SITES.items():
        want = bytes([op]) + int(prof['hooks']['syms'][sym], 16).to_bytes(2, 'little')
        if ram[a - 0x4000:a - 0x4000 + 3] != want:
            raise ValueError('not a Dan Dare sprite build (site %04X)' % a)
    return bk


def recolour(nex, cmap):
    """A build -> the same build with the colours of map cmap: the state page's colour data (bank 10's upper page)
    and the colour table (banks 13-15), which the game never reads. -> (bytes, info)"""
    from .recolour import nex_peek, splice
    bk = _is_build(nex)
    peek = nex_peek(nex)
    mem = [peek(a) for a in range(65536)]
    patch = DanDarePatch(cols=colours_from_map(cmap))
    page, ct = patch.tables(mem)
    ct = ct + bytes(6 * 8192 - len(ct))
    b10 = bytearray(bk[10])
    b10[0x2000:0x2000 + len(page)] = page
    out, changed = splice(nex, {10: bytes(b10), 13: ct[:16384], 14: ct[16384:32768], 15: ct[32768:]})
    return out, {'banks changed': changed}


def sheets(z80, directory, cmap=None):
    """The painting and reference sheets (docs/COLOURS.md): every drawn figure type whole, as the tape has it, by
    kind, and the four wall-gun shot shapes. -> figures written"""
    from skoolkit.snapshot import Snapshot
    from . import coloursheet
    from .simrun import addr_view
    mem = addr_view(Snapshot.get(z80))
    cols = colours_from_map(cmap) if cmap is not None else load_colours()
    groups = (('Dan Dare', range(0, 16)), ('Treens', range(16, 43)), ('The Mekon', range(43, 49)),
              ('Flying mines', range(49, 53)))
    figures = []

    def part(pid, g0, w, h, default):
        pixels, entries = [], {}
        for r in range(h):
            for c in range(w):
                g = g0 + r * w + c
                key = '%04X' % g
                entries[key] = [mem[g], 'fig']
                for bit in range(8):
                    if mem[g] & 0x80 >> bit:
                        pixels.append((8 * c + bit, r, key, bit, 1, default))
        return dict(id=pid, w=8 * w, h=h, dx=0, dy=0, dmir=0, pixels=pixels, entries=entries)

    for name, types in groups:
        for t in types:
            g0, w, h = type_info(mem, t)
            if w and h:
                figures.append(dict(group=name, count=1, parts=[part(t, g0, w, h, cols['types'].get(t, 1))]))
    for d in range(4):
        g = mem[49717 + 2 * d] | mem[49718 + 2 * d] << 8
        figures.append(dict(group='Wall-gun shots', count=1, parts=[part(100 + d, g, 1, 8, cols['types'].get(SHOT_TYPE))]))
    os.makedirs(directory, exist_ok=True)
    have = {'%04X' % k: [v[1], 'fig', v[0]] for k, v in cols['map'].items()}
    for suffix in ('PAINTING_SPRITES', 'REFERENCE_ALL_SPRITES'):
        n = os.path.join(directory, 'DanDare_' + suffix)
        coloursheet.write(figures, n + '.png', n + '_layout.json', coloursheet.palette_rgb(cols['palette']), have,
                          identity=colour_identity(mem.__getitem__))
    return len(figures)


# ---------------------------------------------------------------------------------------------
# machines
# ---------------------------------------------------------------------------------------------

class _Ov:
    """64K view of the live memory; writes stay in ov; writes below 0x4000 (the ROM) are dropped."""

    def __init__(self, get, blank=False):
        self.get, self.ov, self.blank, self.romw = get, {}, blank, 0

    def __getitem__(self, a):
        v = self.ov.get(a)
        if v is not None:
            return v
        if self.blank and 0x4000 <= a < 0x5800:
            return 0
        return self.get(a)

    def __setitem__(self, a, v):
        if a >= 0x4000:
            self.ov[a] = v
        else:
            self.romw += 1

    def __len__(self):
        return 65536


class _OvS(_Ov):
    """The live memory with the pixel screen replaced by a shadow {address: byte} (0 elsewhere); dash keeps what the
    two dash stores (0xAA8C drawn, 0xAAC1 erased) write, by the writing instruction's PC (R: the simulator's
    registers; R[24] is the current instruction's during its writes). A gun the bullet destroys writes tiles too."""

    def __init__(self, get, shadow):
        _Ov.__init__(self, get)
        self.shadow, self.dash, self.R = shadow, {}, None

    def __setitem__(self, a, v):
        _Ov.__setitem__(self, a, v)
        if 0x4000 <= a < 0x5800 and self.R is not None and self.R[24] in DASH_PCS:
            self.dash[a] = v

    def __getitem__(self, a):
        v = self.ov.get(a)
        if v is not None:
            return v
        if 0x4000 <= a < 0x5800:
            return self.shadow.get(a, 0)
        return self.get(a)


class _OvSw(_Ov):
    """The live memory with some code bytes swapped (the stores alone, no hook)."""

    def __init__(self, get, sw):
        _Ov.__init__(self, get)
        self.sw = sw

    def __getitem__(self, a):
        v = self.sw.get(a)
        return v if v is not None else _Ov.__getitem__(self, a)


class _OvP(_Ov):
    """The patched machine: alt ROM below 0x4000 (a colour table page at slot 0 when NR 0x50 names one), site bytes
    patched, the state page at 0x8000 when NR 0x54 = STATE."""

    def __init__(self, get, alt, psite, nm, state, ct):
        _Ov.__init__(self, get)
        self.alt, self.psite, self.nm, self.state, self.ct = alt, psite, nm, state, ct
        self.statew = 0
        self.R, self.storew = None, []          # writes made by a replaced store (PC in STORE_PCS): must be none

    def __getitem__(self, a):
        if a < 0x2000:
            p = self.nm.nr.get(0x50, 0xFF)
            if CTP <= p < CTP + CT_PAGES:
                return self.ct[(p - CTP) * 8192 + a]
            return self.alt[a]
        if a < 0x4000:
            return self.alt[a]
        if 0x8000 <= a < 0xA000 and self.nm.nr.get(0x54) == STATE:
            return self.state[a - 0x8000]
        v = self.psite.get(a)
        if v is not None:
            return v
        return _Ov.__getitem__(self, a)

    def __setitem__(self, a, v):
        if a < 0x4000:
            self.romw += 1
        elif 0x8000 <= a < 0xA000 and self.nm.nr.get(0x54) == STATE:
            self.state[a - 0x8000] = v
            self.statew += 1
        else:
            self.ov[a] = v
            if self.R is not None and self.R[24] in STORE_PCS and len(self.storew) < 3:
                self.storew.append((self.R[24], a))


def _rw():
    from .dizzy6 import _rw_simulator
    return _rw_simulator()


def _alt(patch):
    from .build import rom48
    alt = bytearray(rom48())
    alt[0x2000:0x4000] = patch.page
    return alt


def _nm(speed=0):
    from .hooklib import NextModel
    from skoolkit.simulator import Simulator
    nm = NextModel(Simulator(bytearray(65536), {}), speed=speed)
    nm.nr[0x54] = 4
    nm.nr[0x50] = 0xFF
    return nm


def _bind(nm, sim):
    from .z80n import install
    from skoolkit.simutils import T
    nm.real = nm.now()
    nm.sim, nm.R = sim, sim.registers
    nm.t_last = sim.registers[T]
    install(sim, nm.nextreg)
    sim.set_tracer(nm)


class _NoPorts:
    def read_port(self, regs, port):
        return 0xFF

    def write_port(self, regs, port, value, *x):
        pass


def _dead(a, top):
    return 0 < (top - a) & 0xFFFF <= 64


def _run_to(sim, pc, sp, limit=600000):
    """Run until PC == pc with SP == sp (the caller's return)."""
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while not (R[24] == pc and R[12] == sp):
        ops[mem[R[24]]]()
        n += 1
        if n > limit:
            return False
    return True


SP_FLOOR = 0x62EF + 30         # 0x62EF-0x63AF is never touched (scan): an interrupt pushes up to 30 bytes below SP


def _run_guarded(sim, pc, sp, nm, patch, limit=600000, iy_ok=(), floor=SP_FLOOR):
    """_run_to with the interrupt-safety check at every instruction (the hooks run with interrupts on, so the game's
    handler may land anywhere): at a hook instruction (alt ROM hooks, the state page mapped) IX, I and IFF as at the
    entry and IY as at the entry or in iy_ok; at every instruction SP at or above floor. -> (reached, failures)"""
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    lo, hi = ROM_ORG, patch.syms['rom_end']
    ref = None
    bad = []
    n = 0
    while not (R[24] == pc and R[12] == sp):
        p = R[24]
        if lo <= p < hi or 0x8000 <= p < 0xA000 and nm.nr.get(0x54) == STATE:
            if ref is None:                         # the registers as the game left them on entering the hook
                ref = (R[8], R[9], R[10] << 8 | R[11], R[14], R[26])
            if (R[8], R[9]) != ref[:2] and len(bad) < 3:
                bad.append('IX changed in a hook at %04X' % p)
            iy = R[10] << 8 | R[11]
            if iy != ref[2] and iy not in iy_ok and len(bad) < 3:
                bad.append('IY changed in a hook at %04X' % p)
            if (R[14] != ref[3] or R[26] != ref[4]) and len(bad) < 3:
                bad.append('I or IFF changed in a hook at %04X' % p)
        else:
            ref = None
        if R[12] < floor and len(bad) < 3:
            bad.append('SP %04X below the interrupt floor at %04X' % (R[12], p))
        ops[mem[p]]()
        n += 1
        if n > limit:
            return False, bad
    return True, bad


# ---------------------------------------------------------------------------------------------
# truth and the sprite layer
# ---------------------------------------------------------------------------------------------

def screen_xy(a):
    return ((a & 31) * 8, ((a >> 5) & 0xC0) | ((a >> 8) & 7) | ((a >> 2) & 0x38))


def pixels(ov):
    """{(x, y)} of the set bits the run left in the (blank) screen."""
    out = set()
    for a, v in ov.items():
        if 0x4000 <= a < 0x5800 and v:
            x, y = screen_xy(a)
            for k in range(8):
                if v & (0x80 >> k):
                    out.add((x + k, y))
    return out


def sprite_pixels(nm, slots):
    """{(x, y): colour index} of the visible 4-bit sprites among slots."""
    out = {}
    for s in slots:
        a0, a1, a2, a3, a4 = nm.attrs[s]
        if not a3 & 0x80:
            continue
        x = a0 + (a2 & 1) * 256 - 32
        y = a1 + (a4 & 1) * 256 - 32
        base = (a3 & 0x3F) * 256 + (128 if a4 & 0x40 else 0)
        for j in range(16):
            for k in range(8):
                b = nm.pattern[(base + j * 8 + k) & 0x3FFF]
                for h, v in ((0, b >> 4), (1, b & 15)):
                    if v:
                        out[(x + 2 * k + h, y + j)] = v
    return out


def expected_colours(cols, tape, get, ix, truth, mirrored):
    """{(x, y): index} the colour map gives the figure's pixels (tape: the graphics as the tape has them)."""
    t, y, xb = get(ix + 3), get(ix + 1), get(ix + 2)
    g0, w, h = type_info(tape, t)
    top = (y + 1 - h) & 255
    return {(px, py): pixel_colour(tape, cols, t, py - top, px - 8 * xb, mirrored) for (px, py) in truth}


class _Get:
    def __init__(self, get):
        self.get = get

    def __getitem__(self, a):
        return self.get(a)


def type_info_get(get, t):
    return type_info(_Get(get), t)


# ---------------------------------------------------------------------------------------------
# events
# ---------------------------------------------------------------------------------------------

def _compare(fl, so, sp, o, p, get, skip=(), screen_ok=False, attr_ok=False, cmp=CMP):
    if p.storew:
        fl.append('a replaced store wrote (PC %d)' % p.storew[0][0])
    for i in cmp:
        if so.registers[i] != sp.registers[i]:
            fl.append('register %d: original %02X, patched %02X' % (i, so.registers[i], sp.registers[i]))
    top = sp.registers[12]
    for a in sorted(set(o.ov) | set(p.ov)):
        if a in skip or _dead(a, top):
            continue
        vo, vp = o.ov.get(a, get(a)), p.ov.get(a, get(a))
        if 0x4000 <= a < 0x5800:                    # the patch writes the screen only as the original does (scenery:
            if a in p.ov and p.ov[a] != get(a) and p.ov[a] != vo:      # a destroyed gun), never a figure or a dash
                fl.append('patched wrote the screen at %04X' % a)
                return
            continue
        if 0x5800 <= a < 0x5B00 and attr_ok:    # the stores' attributes left out; others as the original's
            if a in p.ov and p.ov[a] != get(a) and p.ov[a] != vo:
                fl.append('patched wrote an attribute at %04X' % a)
                return
            continue
        if vo != vp:
            fl.append('memory %04X: original %02X, patched %02X' % (a, vo, vp))
            return


def figure_event(patch, pc, R, get, nm, state, alt, psite, ct, floor=SP_FLOOR):
    """At 0xAF37 / 0xAF3A: original, original on a blank screen, patched, each to the caller's return.
    -> (failures, truth pixels, slot index or None)"""
    from .simpool import machine
    Sim = _rw()
    fl = []
    sp0 = R[12]
    ret = get(sp0) | get(sp0 + 1) << 8
    o = _Ov(get)
    so = machine(Sim, o, list(R), 'o')
    so.set_tracer(_NoPorts())
    if not _run_to(so, ret, (sp0 + 2) & 0xFFFF):
        return ['original did not return'], set(), None
    ob = _Ov(get, blank=True)
    sb = machine(Sim, ob, list(R), 'b')
    sb.set_tracer(_NoPorts())
    _run_to(sb, ret, (sp0 + 2) & 0xFFFF)
    p = _OvP(get, alt, psite, nm, state, ct)
    sp = machine(Sim, p, list(R), 'p')
    p.R = sp.registers
    _bind(nm, sp)
    speed = nm.nr.get(7, 0)
    try:
        ok, bad = _run_guarded(sp, ret, (sp0 + 2) & 0xFFFF, nm, patch, floor=floor)
        if not ok:
            return ['hook did not return'], set(), None
    except Exception as x:
        return ['hook crashed: %s' % str(x)[:80]], set(), None
    fl += bad
    _compare(fl, so, sp, o, p, get)
    if nm.nr.get(7, 0) != speed:
        fl.append('speed not restored: %d -> %d' % (speed, nm.nr.get(7, 0)))
    if nm.nr.get(0x54) != 4 or nm.nr.get(0x50) != 0xFF:
        fl.append('slots left mapped: 0x50 %s 0x54 %s' % (nm.nr.get(0x50), nm.nr.get(0x54)))
    ix = R[8] << 8 | R[9]
    k = SLOTS.index(ix) if ix in SLOTS else None
    return fl, pixels(ob.ov), k


def call_event(patch, pc, R, get, nm, state, alt, psite, ct, stop, blank=False, cmp=CMP):
    """A wrapped call or a hide site: original and patched to `stop` (SP as at the site, a CALL's return popped).
    -> (failures, truth pixels of the original on a blank screen)"""
    from .simpool import machine
    Sim = _rw()
    fl = []
    sp0 = R[12]
    o = _Ov(get)
    so = machine(Sim, o, list(R), 'o')
    so.set_tracer(_NoPorts())
    if not _run_to(so, stop, sp0):
        return ['original did not reach %04X' % stop], set()
    truth = set()
    if blank:
        ob = _Ov(get, blank=True)
        sb = machine(Sim, ob, list(R), 'b')
        sb.set_tracer(_NoPorts())
        _run_to(sb, stop, sp0)
        truth = pixels(ob.ov)
    p = _OvP(get, alt, psite, nm, state, ct)
    sp = machine(Sim, p, list(R), 'p')
    p.R = sp.registers
    _bind(nm, sp)
    speed = nm.nr.get(7, 0)
    try:
        ok, bad = _run_guarded(sp, stop, sp0, nm, patch)
        if not ok:
            return ['hook did not reach %04X' % stop], truth
    except Exception as x:
        return ['hook crashed: %s' % str(x)[:80]], truth
    fl += bad
    _compare(fl, so, sp, o, p, get, cmp=cmp)
    if nm.nr.get(7, 0) != speed:
        fl.append('speed not restored')
    if nm.nr.get(0x54) != 4 or nm.nr.get(0x50) != 0xFF:
        fl.append('slots left mapped')
    return fl, truth


def bullet_event(patch, R, get, nm, state, alt, psite, ct, shadow):
    """At 0xAA23 (the bullets): original, original over the dash shadow, patched, each to the caller's return.
    -> (failures, the shadow's new bytes, attribute writes of the original {address: value})"""
    from .simpool import machine
    Sim = _rw()
    fl = []
    sp0 = R[12]
    ret = get(sp0) | get(sp0 + 1) << 8
    o = _Ov(get)
    so = machine(Sim, o, list(R), 'o')
    so.set_tracer(_NoPorts())
    if not _run_to(so, ret, (sp0 + 2) & 0xFFFF, 100000):
        return ['original did not return'], {}, {}
    ob = _OvS(get, shadow)
    sb = machine(Sim, ob, list(R), 'b')
    ob.R = sb.registers
    sb.set_tracer(_NoPorts())
    _run_to(sb, ret, (sp0 + 2) & 0xFFFF, 100000)
    p = _OvP(get, alt, psite, nm, state, ct)
    sp = machine(Sim, p, list(R), 'p')
    p.R = sp.registers
    _bind(nm, sp)
    speed = nm.nr.get(7, 0)
    try:
        ok, bad = _run_guarded(sp, ret, (sp0 + 2) & 0xFFFF, nm, patch, 100000, iy_ok=(BULLETS, BULLETS + 100))
        if not ok:
            return ['hook did not return'], {}, {}
    except Exception as x:
        return ['hook crashed: %s' % str(x)[:80]], {}, {}
    _compare(fl, so, sp, o, p, get, attr_ok=True, cmp=BUL_CMP)
    if bad:
        return bad, {}, {}
    if fl and all(f.startswith('register') for f in fl):
        # the dash stores write nothing, so a later bullet of this pass can read the byte unwritten and take the other
        # path (no recolour of a full byte: 14 M1s). The original with only the stores swapped (no hook) must then
        # match the patch exactly: the difference is the stores', not the hook's (games/dan_dare.md "R").
        sw = _OvSw(get, {a + k: v for a, (old, new) in BUL_STORES.items() for k, v in enumerate(bytes.fromhex(new))})
        s2 = machine(Sim, sw, list(R), 'w')
        s2.set_tracer(_NoPorts())
        _run_to(s2, ret, (sp0 + 2) & 0xFFFF, 100000)
        if all(s2.registers[i] == sp.registers[i] for i in BUL_CMP):
            fl = ['explained: a dash read unwritten in the same pass']
    if nm.nr.get(7, 0) != speed:
        fl.append('speed not restored')
    if nm.nr.get(0x54) != 4 or nm.nr.get(0x50) != 0xFF:
        fl.append('slots left mapped')
    new = dict(ob.dash)
    attrs = {a: v for a, v in o.ov.items() if 0x5800 <= a < 0x5B00}
    return fl, new, attrs


def shadow_pixels(shadow):
    out = set()
    for a, v in shadow.items():
        x, y = screen_xy(a)
        for k in range(8):
            if v & (0x80 >> k):
                out.add((x + k, y))
    return out


def force_event(patch, R, get, nm, state, alt, psite, ct):
    """At 0xA8D8 (the ink forcing): original and patched to its return; the patched writes no attribute, the rest
    equal. -> (failures, cells the original forced)"""
    from .simpool import machine
    Sim = _rw()
    fl = []
    sp0 = R[12]
    ret = get(sp0) | get(sp0 + 1) << 8
    o = _Ov(get)
    so = machine(Sim, o, list(R), 'o')
    so.set_tracer(_NoPorts())
    _run_to(so, ret, (sp0 + 2) & 0xFFFF, 20000)
    p = _OvP(get, alt, psite, nm, state, ct)
    sp = machine(Sim, p, list(R), 'p')
    p.R = sp.registers
    sp.set_tracer(_NoPorts())
    if not _run_to(sp, ret, (sp0 + 2) & 0xFFFF, 20000):
        return ['forcing did not return'], {}
    _compare(fl, so, sp, o, p, get, attr_ok=True)
    forced = {a: v for a, v in o.ov.items() if 0x5800 <= a < 0x5B00 and v != get(a)}
    return fl, forced


def run_setup(patch, nm, state):
    """The stub's setup call (0xD000, the state page at 0xE000) on the Next model: palette, every sprite hidden, the
    shot patterns uploaded. -> failures"""
    from .simpool import machine
    m = bytearray(65536)
    m[0xD000:0xD000 + len(patch.stub_extra)] = patch.stub_extra
    m[0xE000:0xE000 + len(state)] = state[:8192]
    m[0xBFFE:0xC000] = b'\x00\xC0'
    regs = [0] * 30
    regs[12], regs[24] = 0xBFFE, 0xD000
    sim = machine(_rw(), m, regs, 's')
    _bind(nm, sim)
    if not _run_to(sim, 0xC000, 0xC000, 100000):
        return ['setup did not return']
    if nm.visible():
        return ['setup left %d sprites shown' % len(nm.visible())]
    return []


SHOT_CMP = [i for i in CMP if i != 0]    # A at 0x9CEE: the shots' last LD (HL),A left the screen byte in A (the patch:
                                         # the old byte); dead: 0x9CEE CALL 0xB93F loads A first


def _cleared(pc, a):
    """The screen byte a is cleared by the play-area clear (0xB556: rows 1-18, columns 1-30) or the panel (0xB54C:
    rows 6-20, columns 1-30)."""
    x, y = screen_xy(a)
    r, col = y // 8, x // 8
    r0, r1 = (1, 19) if pc == 0xB556 else (6, 21)
    return r0 <= r < r1 and 1 <= col <= 30


def slot_sprites(k):
    return range(12 * k, 12 * k + 12)


# ---------------------------------------------------------------------------------------------
# verify
# ---------------------------------------------------------------------------------------------

def verify(patch, rzx_path, stop=None, collect=0, progress=None, nm=None):
    """Replay the RZX (C simulator); an event at every site: the figure (registers incl. R, memory, no screen write,
    the slot's sprite pixels against the original's draw on a blank screen, colours against the map, every other
    slot as it last was), the shots (the same, three shots), the ink forcing (no attribute written, the rest equal),
    the clears and the fade (every sprite hidden). The fade length with the patched attributes is checked against
    the original's. -> (Counter, examples[, states])"""
    from . import rzx
    from .simrun import addr_view
    c = collections.Counter()
    ex = collections.defaultdict(list)
    alt = _alt(patch)
    psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}
    nm = nm or _nm()
    states = []
    cur = {'frame': 0, 'truth': [set(), set(), set()], 'shots': set(), 'diff': {}, 'dash': {}}
    seen = collections.Counter()
    prep = {}

    def fail(k, info=()):
        c[k + '!'] += 1
        if len(ex[k]) < 5:
            ex[k].append((cur['frame'],) + tuple(info))

    def on_frame_end(sim):
        cur['frame'] += 1
        if progress and cur['frame'] % 5000 == 0:
            progress(cur['frame'], c)

    def tables(get):
        if 'state' not in prep:
            mem = [get(a) for a in range(65536)]
            pg, ct = patch.tables(mem)
            prep['state'], prep['ct'], prep['tape'] = bytearray(pg), ct, mem
            for f in run_setup(patch, nm, prep['state']):
                fail('setup: %s' % f)
        return prep['state'], prep['ct']

    def layer_check(where):
        for k in range(3):
            got = set(sprite_pixels(nm, slot_sprites(k)))
            if got != cur['truth'][k]:
                fail('%s: slot %d sprites != its last drawing' % (where, k), (len(got), len(cur['truth'][k])))
        got = set(sprite_pixels(nm, range(SPR_SHOT, SPR_SHOT + 3)))
        if got != cur['shots']:
            fail('%s: shot sprites != the shots drawn' % where, (sorted(got)[:3], sorted(cur['shots'])[:3]))
        got = set(sprite_pixels(nm, range(SPR_BUL, SPR_BUL + 30)))
        want = shadow_pixels(cur['dash'])
        if got != want:
            fail('%s: bullet sprites != the dashes drawn' % where, (sorted(got - want)[:3], sorted(want - got)[:3]))

    def attr_diff(get, written):
        """The original wrote these attributes and the patch did not: the cells where the patch keeps another value."""
        d = cur['diff']
        for a, v in written.items():
            pv = d.get(a, get(a))
            if pv == v:
                d.pop(a, None)
            else:
                d[a] = pv

    def on_pc(pc, sim):
        R = list(sim.registers)
        mem = sim.memory
        get = mem.__getitem__
        seen[pc] += 1
        if pc in SEQUELS or pc in INTERIORS:
            return
        state, ct = tables(get)
        if pc in (E_ERASE, E_DRAW):
            c['figure'] += 1
            if collect and len(states) < collect and c['figure'] % 397 == 5:
                states.append(('figure', pc, R, bytes(mem[0:65536]), bytes(state), [list(a) for a in nm.attrs]))
            fl, truth, k = figure_event(patch, pc, R, get, nm, state, alt, psite, ct)
            for f in fl:
                fail('figure: %s' % f)
            if k is None:
                fail('figure: a record outside the three slots')
                return
            ix = SLOTS[k]
            c['figure slot %d' % k] += 1
            got = sprite_pixels(nm, slot_sprites(k))
            if set(got) != truth:
                fail('figure: sprites != the draw', (k, get(ix + 3), len(got), len(truth),
                                                     sorted(set(got) ^ truth)[:3]))
            else:
                c['sprite pixels compared'] += len(got)
                mir = state[patch.syms['MIRB'] - 0x8000 + get(ix + 3)] & 1
                want = expected_colours(patch.cols, prep['tape'], get, ix, truth, mir) if truth else {}
                if any(got[xy] != want[xy] for xy in truth):
                    fail('figure: colours != the map', (k, get(ix + 3)))
            c['drawn' if truth else 'not drawn or hidden'] += 1
            cur['truth'][k] = truth
            layer_check('figure')
            c['max sprites shown'] = max(c['max sprites shown'], len(nm.visible()))
        elif pc == SHOT_CALL:
            c['shots'] += 1
            if collect and c['shots'] % 173 == 5 and sum(1 for x in states if x[0] == 'shot') < 2:
                states.append(('shot', pc, R, bytes(mem[0:65536]), bytes(state), [list(a) for a in nm.attrs]))
            fl, truth = call_event(patch, pc, R, get, nm, state, alt, psite, ct, SHOT_RET, blank=True, cmp=SHOT_CMP)
            for f in fl:
                fail('shots: %s' % f)
            cur['shots'] = truth
            c['shot pixels compared'] += len(truth)
            layer_check('shots')
        elif pc == FORCE:
            c['forcing'] += 1
            fl, forced = force_event(patch, R, get, nm, state, alt, psite, ct)
            for f in fl:
                fail('forcing: %s' % f)
            c['forced cells left with the scenery\'s colour'] += len(forced)
            attr_diff(get, forced)
        elif pc == BUL:
            c['bullets'] += 1
            if collect and c['bullets'] % 211 == 3 and sum(1 for x in states if x[0] == 'bullet') < 3:
                states.append(('bullet', pc, R, bytes(mem[0:65536]), bytes(state), [list(a) for a in nm.attrs]))
            fl, new, attrs = bullet_event(patch, R, get, nm, state, alt, psite, ct, cur['dash'])
            for f in fl:
                if f.startswith('explained'):
                    c['bullets: ' + f] += 1
                else:
                    fail('bullets: %s' % f)
            for a, v in new.items():
                if v:
                    cur['dash'][a] = v
                else:
                    cur['dash'].pop(a, None)
            attr_diff(get, attrs)
            c['dash pixels compared'] += len(cur['dash']) * 8
            layer_check('bullets')
        elif pc == 43658:                                 # a bullet reads its new byte: zero or not picks a path
            a = R[6] << 8 | R[7]
            v = get(a)
            x0, y = screen_xy(a)
            fig = 0
            for k in range(8):
                xy = (x0 + k, y)
                if xy in cur['shots'] or any(xy in t for t in cur['truth']):
                    fig |= 0x80 >> k
            pv = v & ~fig & ~cur['dash'].get(a, 0)
            if (v == 0) != (pv == 0):
                c['bullet byte zero in one build only (R may part from here)'] += 1
        elif pc == 0xB105:
            if R[1] & 1:                                  # CALL C taken: a type's graphics mirrored
                c['mirror'] += 1
                fl, _ = call_event(patch, pc, R, get, nm, state, alt, psite, ct, 0xB108)
                for f in fl:
                    fail('mirror: %s' % f)
        elif pc in SITES:
            kind = SITES[pc][3]
            c[kind] += 1
            if collect and c[kind] <= 2:
                states.append(('hide', pc, R, bytes(mem[0:65536]), bytes(state), [list(a) for a in nm.attrs]))
            fl, _ = call_event(patch, pc, R, get, nm, state, alt, psite, ct, SITES[pc][4])
            for f in fl:
                fail('%s: %s' % (kind, f))
            if nm.visible():
                fail('%s: %d sprites left shown' % (kind, len(nm.visible())))
            cur['truth'] = [set(), set(), set()]
            cur['shots'] = set()
            if kind in ('play-area clear', 'panel'):
                cur['dash'] = {a: v for a, v in cur['dash'].items() if not _cleared(pc, a)}
            if kind == 'fade':
                def mx(g):
                    return max(max(g(0x5800 + 32 * r + q) & 7, g(0x5800 + 32 * r + q) >> 3 & 7)
                               for r in range(1, 19) for q in range(1, 31))
                d = cur['diff']
                if mx(get) != mx(lambda a: d.get(a, get(a))):
                    fail('fade length differs with the scenery\'s own colours')
                else:
                    c['fades of the same length'] += 1
            if kind == 'play-area clear':
                cur['diff'] = {}

    pcs = set(SITES) | {FORCE, 43658} | set(INTERIORS) | set(SEQUELS)
    frames, desync = rzx.trace(rzx_path, pcs, on_pc, stop=stop, on_frame_end=on_frame_end)
    c['frames'] = cur['frame']
    if desync:
        fail('replay desynchronised', (desync[:120],))
    for a in INTERIORS:
        if a in SEQUELS:
            want = sum(seen[s] for s in SEQUELS[a])
            if seen[a] != want:
                fail('interior %04X reached %d times, its sites %d' % (a, seen[a], want))
        elif seen[a]:
            fail('jump into a patched instruction (%04X) x%d' % (a, seen[a]))
    return (c, dict(ex), states) if collect else (c, dict(ex))


# ---------------------------------------------------------------------------------------------
# unit tests: figures the recording never drew (the Mekon 45-47, Dan 11-12, Treen 37), edges, masks, mirrored
# graphics, four speeds; the shots' four shapes; the hide hooks with every sprite shown
# ---------------------------------------------------------------------------------------------

def _mirror(m, t):
    """The game's mirror (0xB10C) of type t's graphics in m: each byte bit-reversed, the columns of a line swapped."""
    g0, w, h = type_info(m, t)
    for r in range(h):
        row = [int('{:08b}'.format(m[g0 + r * w + c])[::-1], 2) for c in range(w)]
        m[g0 + r * w:g0 + r * w + w] = bytes(row[::-1])


def _figure_case(patch, st, typ, y, xb, masks, speed, mir, alt, psite, ct):
    kind, pc, R, mem, stt, attrs = st
    m = bytearray(mem)
    ix = R[8] << 8 | R[9]
    state = bytearray(stt)
    mb = patch.syms['MIRB'] - 0x8000
    if (state[mb + typ] & 1) != mir:                # the graphics as the case wants them, the hook's bit with them
        _mirror(m, typ)
    state[mb + typ] = mir
    tape = bytearray(m)                             # the tape's orientation, for the colour map's keys
    if mir:
        _mirror(tape, typ)
    m[ix + 1], m[ix + 2], m[ix + 3] = y, xb, typ
    g0, w, h = type_info(m, typ)
    top = (y + 1 - h) & 255
    for r in range(6):                              # the cell map's scenery-in-front bit over the figure's cells
        for c in range(w):
            a = 0x5C00 + ((top >> 3) + r) * 32 + xb + c
            if a < 0x5F00:
                m[a] = m[a] & 0x7F | (0x80 if masks >> (5 - r) & 1 and c == 1 else 0)
    R2 = list(R)
    R2[24] = E_DRAW
    nm = _nm(speed)
    for k in range(128):
        nm.attrs[k] = list(attrs[k])
    fl, truth, k = figure_event(patch, E_DRAW, R2, m.__getitem__, nm, state, alt, psite, ct)
    got = sprite_pixels(nm, slot_sprites(k))
    if set(got) != truth:
        fl.append('sprite != draw (%d / %d pixels)' % (len(got), len(truth)))
    elif truth:
        want = expected_colours(patch.cols, tape, m.__getitem__, ix, truth, mir)
        if any(got[xy] != want[xy] for xy in truth):
            fl.append('colours != map')
    return fl, truth


def unit_tests(patch, states):
    c = collections.Counter()
    alt = _alt(patch)
    psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}
    figs = [s for s in states if s[0] == 'figure'][:3]
    hides = [s for s in states if s[0] == 'hide']
    ct = None
    for n, st in enumerate(figs):
        if ct is None:
            _, ct = patch.tables(list(st[3]))
        cases = []
        for typ in (11, 12, 37, 45, 46, 47, 33, 34, 49, 0, 20):     # never drawn in the recording first
            cases.append((typ, 120, 10, 0))
        for xb in (0, 1, 27, 28, 29):                                # the right edge: 29 for 3 wide, 28 for 4
            cases.append((35 if xb == 28 else 3, 100, xb, 0))
        for y in (31, 39, 47, 63, 100, 151):
            cases.append((45 if y > 40 else 3, y, 12, 0))
        for masks in (0x3F, 0x21, 0x0C):                             # scenery in front of column 1, some rows
            cases.append((2, 90, 14, masks))
        for k, (typ, y, xb, masks) in enumerate(cases):
            for mir in (0, 1):
                fl, truth = _figure_case(patch, st, typ, y, xb, masks, (k + n) % 4, mir, alt, psite, ct)
                key = 'figure case'
                c[key + (' FAIL!' if fl else ' ok')] += 1
                if not fl and not truth and typ not in (19,):
                    c['figure case with no pixels'] += 1
                if fl and c['  example'] < 6:
                    c['  example'] += 1
                    c['  type %d y %d x %d masks %02X mirrored %d: %s' % (typ, y, xb, masks, mir, fl[:2])] += 1
    # the hide hooks from captured states (and from figure states at each site) with every sprite shown
    cases = [(s[1], s[2], s[3], s[4]) for s in hides]
    for st in figs[:2]:
        for pc in (0xB556, 0xB54C, 0x9D37):
            R = list(st[2])
            R[24] = pc
            cases.append((pc, R, st[3], st[4]))
    for pc, R, mem, stt in cases:
        if ct is None:
            _, ct = patch.tables(list(mem))
        for speed in range(4):
            nm = _nm(speed)
            for k in range(128):
                nm.attrs[k] = [40, 40, 0, 0xC0 | (k >> 1), 0x80]
            fl, _ = call_event(patch, pc, R, mem.__getitem__, nm, bytearray(stt), alt, psite, ct, SITES[pc][4])
            if nm.visible():
                fl.append('%d sprites left shown' % len(nm.visible()))
            c['%s hook' % SITES[pc][3] + (' FAIL!' if fl else ' ok')] += 1
            if fl and c['  example'] < 6:
                c['  example'] += 1
                c['  hide %04X: %s' % (pc, fl[:2])] += 1
    # bullets: a fresh bullet in entry 9 stepped six times from captured states (both directions, the edges, both
    # inks, scenery in front of its path, the range running out); the sprites against the original's dashes on a shadow
    buls = [s for s in states if s[0] == 'bullet'][:2]
    for n, (_, pc, R, mem, stt, attrs) in enumerate(buls):
        if ct is None:
            _, ct = patch.tables(list(mem))
        for k, (d, x, ink, rng, front) in enumerate(((1, 10, 5, 20, None), (129, 20, 7, 20, None), (1, 28, 7, 20, None),
                                                    (129, 2, 5, 20, None), (1, 12, 5, 2, None), (1, 8, 7, 20, 11))):
            m = bytearray(mem)
            e = 0x6200 + 90
            row, line = 9, 3                                   # character row 9, pixel line 3
            m[e:e + 10] = bytes([d, (row & 7) << 5, 0x40 | (row & 0x18) | line, x | 64, x | 64, x | 64, x | 64, ink, 0, rng])
            if front is not None:
                m[0x5C00 + row * 32 + front] |= 0x80
            nm = _nm((k + n) % 4)
            state = bytearray(stt)
            fl = run_setup(patch, nm, state)            # the dash patterns, as at boot
            for q in range(128):
                nm.attrs[q] = list(attrs[q])
            shadow = {}
            for step in range(6):
                f1, new, _ = bullet_event(patch, R, m.__getitem__, nm, state, alt, psite, ct, shadow)
                fl += [f for f in f1 if not f.startswith('explained')]
                for a, v in new.items():
                    if v:
                        shadow[a] = v
                    else:
                        shadow.pop(a, None)
                got = set(sprite_pixels(nm, range(SPR_BUL + 27, SPR_BUL + 30)))
                want = {xy for xy in shadow_pixels(shadow)}
                if got != want:
                    fl.append('step %d: sprites != dashes (%d / %d)' % (step, len(got), len(want)))
                o = _Ov(m.__getitem__)                        # step the original's state on: run it for real
                so = _machine_for(o, R)
                sp0 = R[12]
                _run_to(so, m[sp0] | m[sp0 + 1] << 8, (sp0 + 2) & 0xFFFF, 100000)
                for a, v in o.ov.items():
                    if a >= 0x5B00:
                        m[a] = v
            c['bullet case' + (' FAIL!' if fl else ' ok')] += 1
            if fl and c['  example'] < 8:
                c['  example'] += 1
                c['  bullet d %d x %d ink %d: %s' % (d, x, ink, fl[:2])] += 1
    if not buls:
        c['no bullet state captured FAIL!'] += 1
    # shots: a later shot erasing an earlier one's cell with the same or another shape, three at once, the right edge;
    # the sprites against the original's shots on a blank screen
    shs = [s for s in states if s[0] == 'shot'][:2]
    for n, (_, pc, R, mem, stt, attrs) in enumerate(shs):
        if ct is None:
            _, ct = patch.tables(list(mem))
        for k, (d0, d1, y, x, third) in enumerate(((2, 2, 64, 8, False), (2, 3, 64, 8, False), (3, 0, 72, 12, False),
                                                  (2, 2, 64, 8, True), (2, 2, 96, 30, False))):
            m = bytearray(mem)
            dy, dx = (m[49725 + 2 * d0] ^ 0x80) - 0x80, m[49726 + 2 * d0]
            t = [8, y, x, d0, 136, (y + dy) & 255, x + dx, d1, 0, 0, 0, 0]       # shot 1 drawn where shot 0 will move
            if third:
                t[8:12] = [136, (y + dy) & 255, x + dx, d0]                     # and shot 2 too
            m[0x6299:0x6299 + 12] = bytes(t)
            nm = _nm((k + n) % 4)
            state = bytearray(stt)
            fl = run_setup(patch, nm, state)
            for q in range(128):
                nm.attrs[q] = list(attrs[q])
            f1, truth = call_event(patch, pc, R, m.__getitem__, nm, state, alt, psite, ct, SHOT_RET, blank=True,
                                   cmp=SHOT_CMP)
            fl += f1
            got = set(sprite_pixels(nm, range(SPR_SHOT, SPR_SHOT + 3)))
            if got != truth:
                fl.append('sprites != shots (%d / %d pixels)' % (len(got), len(truth)))
            c['shot case' + (' FAIL!' if fl else ' ok')] += 1
            if fl and c['  example'] < 8:
                c['  example'] += 1
                c['  shot %d %d y %d x %d: %s' % (d0, d1, y, x, fl[:2])] += 1
    if not shs:
        c['no shot state captured FAIL!'] += 1
    # the interrupt-safety check itself: a figure hook that writes IX, and a stack floor above the stack, are caught
    if figs:
        kind, pc, R, mem, stt, attrs = figs[0]
        st2 = bytearray(stt)                                                    # LD IX,0 at the figure hook's start
        a = patch.syms['fig'] - 0x8000
        st2[a:a + 4] = b'\xdd\x21\x00\x00'
        nm = _nm(0)
        fl, _, _ = figure_event(patch, pc, R, mem.__getitem__, nm, st2, alt, psite, ct)
        c['interrupt check catches an IX write' + (' ok' if any('IX changed' in f for f in fl) else ' FAIL!')] += 1
        nm = _nm(0)
        fl, _, _ = figure_event(patch, pc, R, mem.__getitem__, nm, bytearray(stt), alt, psite, ct, floor=0xFFFF)
        c['interrupt check catches a low stack' + (' ok' if any('interrupt floor' in f for f in fl) else ' FAIL!')] += 1
    if not figs:
        c['no figure state captured FAIL!'] += 1
    return c


def _machine_for(o, R):
    from .simpool import machine
    sm = machine(_rw(), o, list(R), 'u')
    sm.set_tracer(_NoPorts())
    return sm


def _broken(patch, sym, new, page=False):
    import copy
    q = copy.copy(patch)
    if page:
        a = patch.syms[sym] - 0x8000
        b = bytearray(patch.page_code)
        b[a:a + len(new)] = new
        q.page_code = bytes(b)
    else:
        a = patch.syms[sym] - 0x2000
        b = bytearray(patch.page)
        b[a:a + len(new)] = new
        q.page = bytes(b)
    return q


def negative_patches(patch):
    import copy
    stores = copy.copy(patch)
    stores.sites = [s for s in patch.sites if s[0] not in STORES]
    bstores = copy.copy(patch)
    bstores.sites = [s for s in patch.sites if s[0] not in BUL_STORES]
    wrong_r = _broken(patch, 'back11', bytes([0x47, 0xD6, 10]))   # SUB 11 -> SUB 10: R one off
    return [('figure makes no sprite', _broken(patch, 'neg_fig', b'\0\0\0')),
            ('new set never shown', _broken(patch, 'neg_show', b'\0\0\0', page=True)),
            ('shots make no sprite', _broken(patch, 'neg_sh', b'\0\0\0')),
            ('play-area clear leaves the sprites', _broken(patch, 'neg_clr', b'\0\0\0')),
            ('panel leaves the sprites', _broken(patch, 'neg_pnl', b'\0\0\0')),
            ('fade leaves the sprites', _broken(patch, 'neg_fad', b'\0\0\0')),
            ('mirror not tracked', _broken(patch, 'neg_mir', b'\0')),
            ('R one off on the way out', wrong_r),
            ('pixel stores left writing', stores),
            ('bullets make no sprite', _broken(patch, 'neg_bul', b'\0\0\0')),
            ('bullet stores left writing', bstores)]


# ---------------------------------------------------------------------------------------------
# build and auto
# ---------------------------------------------------------------------------------------------

def build(z80, out, name, say=print):
    import hashlib
    from . import z80tonex as zt
    from .nextboot import check
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    plain = os.path.join(out, name + '.nex')
    conv = zt.convert(z80, plain, TAIL_ADDR, True, quiet=True)
    bad = check(plain, z80, None, (conv[1], conv[1] + len(conv[2])))
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    patch = DanDarePatch()
    spr = os.path.join(out, name + '_sprites.nex')
    conv = zt.convert(z80, spr, TAIL_ADDR, True, quiet=True, patch=patch)
    bad2 = check(spr, z80, patch, (conv[1], conv[1] + len(conv[2])))
    say('Sprites   : %s  %s  boot %s' % (os.path.basename(spr), md5(spr), 'OK' if not bad2 else 'MISMATCH %s' % str(bad2[:3])[:200]))
    from skoolkit.snapshot import Snapshot
    screen = bytes(Snapshot.get(z80).ram(-1)[:6912])
    if hashlib.md5(screen).hexdigest() == LOADING_MD5:
        dst = spr[:-4] + '_loading.nex'
        open(dst, 'wb').write(loading_nex(open(spr, 'rb').read(), screen))
        say('Loading   : %s  %s  (the tape\'s loading screen, as the snapshot holds it)' % (os.path.basename(dst), md5(dst)))
    else:
        say('Loading   : the snapshot\'s screen is not the loading screen (MD5 %s): no loading variant' % hashlib.md5(screen).hexdigest())
    return not bad and not bad2, patch


LOADING_MD5 = '79a31bf1197750abc0246bc9a7ac5471'   # the tape's SCREEN$, in the TOSEC .z80's screen memory (games/dan_dare.md)


def loading_nex(nex, screen):
    """A built .nex -> the same with the loading screen in the NEX file (header byte 10 = 2)."""
    if len(screen) != 6912 or nex[10] != 0:
        raise ValueError('Expected a .nex without a screen and a 6,912-byte loading screen')
    head = bytearray(nex[:512])
    head[10] = 2
    return bytes(head) + screen + nex[512:]


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : dan_dare (the compositor\'s figures and the wall guns\' shots as sprites, the passes read only)')
    ok, patch = build(z80, out, name, say)
    rzxs = list(a.rzx or [])
    if not rzxs:
        say('Verify    : no recording: built only')
    for r in rzxs:
        quick = getattr(a, 'quick', None)
        c, ex, states = verify(patch, r, stop=quick, collect=12)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['figure'] or not c['sprite pixels compared']:
            fails['no figure reached: nothing verified'] = 1
        u = unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
        negs = negative_patches(patch)
        missed = []
        for nname, q in negs:
            cq = verify(q, r, stop=min(quick or 3000, 3000))[0]
            uq = unit_tests(q, states)
            if not ({k for k, v in cq.items() if k.endswith('!')} or any(k.endswith('FAIL!') for k in uq)):
                missed.append(nname)
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        say('Units     : %s; negative controls: %d of %d caught' % (
            ', '.join('%s %d' % (k, v) for k, v in sorted(u.items()) if not k.startswith('  ')), len(negs) - len(missed), len(negs)))
        ok = ok and not fails
        say('Verify    : %s  %d frames, %d figure calls (%d drawn), %d shot calls, %d bullet passes (%d same-pass reads '
            'explained), %d mirrors, %d forcings (%d cells keep the scenery\'s colour), clears %d / panels %d / fades %d '
            '(%d of the same length), %d sprite pixels, %d shot pixels, %d dash pixels, max %d sprites, %d bullet bytes '
            'zero in one build only -> %s' % (
                os.path.basename(r), c['frames'], c['figure'], c['drawn'], c['shots'], c['bullets'],
                c['bullets: explained: a dash read unwritten in the same pass'], c['mirror'], c['forcing'],
                c['forced cells left with the scenery\'s colour'], c['play-area clear'], c['panel'], c['fade'],
                c['fades of the same length'], c['sprite pixels compared'], c['shot pixels compared'],
                c['dash pixels compared'], c['max sprites shown'],
                c['bullet byte zero in one build only (R may part from here)'],
                'IDENTICAL' if not fails else 'FAILED %s' % fails))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:220]))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok


if __name__ == '__main__':
    import sys
    if len(sys.argv) >= 3 and sys.argv[1] == 'sheet':
        print('%d figures' % sheets(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else '.'))
    else:
        print('python -m nexclash.dan_dare sheet GAME.z80 [DIR]: the painting and reference sheets')
