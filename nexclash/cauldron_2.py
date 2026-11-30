"""Cauldron II: The Pumpkin Strikes Back (Palace Software, 1986, 48K) - engine 'cauldron_2': every figure a
hardware sprite over the game's own XOR pixels (overlay), the plotter's attribute XOR (the colour clash) kept off
the screen in a delta that the game's one attribute reader adds back. Facts and decisions: games/cauldron_2.md;
hooks: asm/cauldron_2_hooks.asm.

A plot: 0xE047 shifts graphic A (table 0xE996: bytes a row, rows, address; 155 graphics) into a buffer; 0xDF6A
XORs it at (2E, D) and XORs each attribute cell of its box with the graphic's value (0xEC06 + A); 0xDEE2 goes to
0xDF6A through 0xDF5E (E - 12) when (24022) > 1, else draws clipped at (2E - 24, D) with no attribute XOR (0xDEF2).
The collision code reads screen pixels (0xD6A2, 0xD753) and, through 0xDFEE, attributes (a list of solid colours at
0xE1D0): every pixel write stays; 0xDFEE returns the screen's attribute XOR the delta, i.e. the original's.
"""
import collections
import json
import os

ROM_ORG = 0x386E
ALT_PAGE = 24                   # alt ROM image (bank 12)
WORK_BANK, WP = 13, 26          # the work page (asm WP)
PAT_BANK0 = 14                  # pattern pages 28.. (banks 14-18)
NPAT_BANKS = 5
TAIL_ADDR = 0x6200                # 0x61E3-0x652B: untouched in the whole recording, no code reference (games/cauldron_2.md)
RECORD = 'cauldron_2'
GFX_TABLE, PAINT, NGFX = 0xE996, 0xEC06, 155
EMPTY_ATTR = 0x46               # the play area's empty cell: bright yellow on black
WB = 0xA000                     # the work page at slot 5 inside the hooks
DELTA, FREEST, NFREE, ERASE, NOVER = 0x000, 0x300, 0x340, 0x341, 0x342
GDYN, LIVE, GIDX, NLIVE = 0x400, 0x700, 0x800, 16
_HERE = os.path.dirname(os.path.abspath(__file__))

SITES = {   # addr: (original bytes, hook symbol, resume (the original's next instruction after the event), kind)
    0xDF6A: ('f5e5d5', 'e_plot', 0xDFD6, 'plot'),         # entry .. the attribute part's end (0xDFA3 inside)
    0xDFA3: ('2106ec', 'e_attr', 0xDFD6, 'plot attributes'),
    0xDEF2: ('f1dde5', 'e_clip', 0xDF59, 'clipped plot'),
    0xDF59: ('f1d1dd', 'e_clipx', None, 'clipped plot end'),
    0xDFEE: ('7ccb3f', 'e_rd', 0xDFFC, 'attribute read'),
    0xD3C5: ('218058', 'e_room', None, 'room clear'),
    0xCF5F: ('21005b', 'e_cls', None, 'screen clear'),
    0xD051: ('cdb0d8', 'e_fade', None, 'room fade'),           # a CALL: the hook calls 0xD8B0 on
}
CALL_SITES = (0xD051,)
INTERIORS = tuple(a + k for a in SITES for k in (1, 2))
CMP = list(range(0, 13)) + [14] + list(range(16, 25)) + [26, 27]   # all registers but R, T, MEMPTR

# Figure kinds: (name, graphics, colour, where the colour comes from). Colour = Spectrum index 1-15 (8 = black).
# 'game': the graphic's own attribute XOR on the empty play area (0x46 ^ value), the colour the original shows it
# in there; 'cauldron': the painted Cauldron colour of the same figure (colour round 2026-11-27), carried per pixel
# where the bitmaps match (docs/profiles/cauldron_2_colours.json) and this colour elsewhere; 'proposal': the game
# gives no colour of its own (it takes the cell's ink): proposed, the owner's to change; 'panel': drawn only in the
# panel (y < 32), which stays the game's own drawing, so never a sprite.
KINDS = [
    ('pumpkin (the player)', list(range(0, 16)), 6, 'cauldron'),
    ('sparkle', list(range(16, 23)), 14, 'cauldron'),
    ('star burst', [23] + list(range(25, 31)), 10, 'cauldron'),
    ('blank', [24], 15, 'proposal'),
    ('skeleton', list(range(31, 39)) + list(range(80, 88)), 15, 'proposal'),
    ('blue head', [39, 40, 41], None, 'game'),
    ('frog head', [42, 43], 11, 'proposal'),
    ('bat', [44, 45, 46], 3, 'cauldron'),
    ('hand', list(range(47, 53)), None, 'game'),
    ('panel hag', list(range(53, 59)), 7, 'panel'),     # drawn in the panel only: never a sprite
    ('drips', [59, 60], 13, 'proposal'),
    ('spider', list(range(61, 67)), 10, 'proposal'),
    ('imp', [67, 68, 69], None, 'game'),
    ('hunchback', list(range(70, 78)), None, 'game'),
    ('worm', [78, 79], 2, 'proposal'),
    ('dragon', [88, 89, 90], None, 'game'),
    ('fish', [91, 92, 93, 94], None, 'game'),
    ('scissors', [95, 96, 97, 98], None, 'game'),
    ('caterpillar', [99, 100, 101, 102], 4, 'proposal'),
    ('dagger', [103, 104], None, 'game'),
    ('mouse', list(range(105, 111)), 7, 'proposal'),
    ('spark', [111, 112], 15, 'proposal'),
    ('hammer', [113, 114, 115], None, 'game'),
    ('ghost', [116, 117, 118], 5, 'cauldron'),
    ('spiky', list(range(119, 126)), 5, 'game'),
    ('cauldron', [126], None, 'game'),
    ('broom', [127, 128, 129], 6, 'cauldron'),
    ('growing pumpkin', list(range(130, 141)), 6, 'cauldron'),
    ('door', [141, 142, 143, 144], None, 'game'),
    ('arrow', [145], 14, 'proposal'),
    ('bolt', [146], 15, 'proposal'),
    ('ingredient', list(range(147, 153)), 14, 'proposal'),
    ('unicorn', [153, 154], None, 'game'),
]


def _profile_path():
    return os.path.join(_HERE, '..', 'docs', 'profiles', RECORD + '.json')


def load_profile():
    return json.load(open(_profile_path()))


COLOURS = os.path.join(_HERE, '..', 'docs', 'profiles', RECORD + '_colours.json')


def load_colours(path=None):
    """The colour map {key: [check, 'g', [8 indices]]} (key = a graphics byte, hex): docs/COLOURS.md."""
    from .recolour import build_colours_path
    from .coloursheet import load
    p = path or build_colours_path(COLOURS)
    if not p or not os.path.exists(p):
        return {}
    return load(p)


def is_cauldron_2(snap):
    try:
        sg = load_profile()['signature']
    except (FileNotFoundError, KeyError):
        return False
    if snap.machine != '48K':
        return False
    sig = bytes.fromhex(sg['bytes'])
    return bytes(snap.memory[sg['addr']:sg['addr'] + len(sig)]) == sig


# ---------------------------------------------------------------------------------------------
# Graphics, colours, patterns
# ---------------------------------------------------------------------------------------------

def graphics(get):
    """[(bytes a row, rows, address)] of the 155 graphics."""
    out = []
    for i in range(NGFX):
        a = GFX_TABLE + 4 * i
        out.append((get(a), get(a + 1), get(a + 2) | get(a + 3) << 8))
    return out


def game_colour(v):
    """Spectrum index (1-15, 8 = black) of a figure drawn with attribute XOR v on the empty play area."""
    a = EMPTY_ATTR ^ v
    return (a & 7) | (8 if a & 0x40 else 0) or 8


def kind_colours(get):
    """{graphic: (kind name, colour, source)}."""
    out = {}
    for name, gs, col, src in KINDS:
        for g in gs:
            c = col if col is not None else game_colour(get(PAINT + g))
            out[g] = (name, c, src)
    missing = set(range(NGFX)) - set(out)
    if missing:
        raise ValueError('graphics with no kind: %s' % sorted(missing))
    return out


def geometry(w, rows):
    """(columns, rows) of 16x16 cells, cells, pairs."""
    cols, rr = (8 * w + 15) // 16, (rows + 15) // 16
    n = cols * rr
    return cols, rr, n, (n + 1) // 2


def pixel_colour(get, g, x, y, kinds, cmap):
    """Colour of the set pixel (x, y) of graphic g: the map's nibble when its check byte matches, else the kind's."""
    w, rows, addr = graphics_entry(get, g)
    a = addr + y * w + (x >> 3)
    e = cmap.get('%04X' % a)
    if e and e[0] == get(a):
        v = e[2]                        # eight hex nibbles, or eight integers (recolour's loaded form)
        n = int(v[x & 7], 16) if isinstance(v, str) else int(v[x & 7])
        if n:
            return n
    return kinds[g][1]


def graphics_entry(get, g):
    a = GFX_TABLE + 4 * g
    return get(a), get(a + 1), get(a + 2) | get(a + 3) << 8


def patterns(get, g, kinds, cmap):
    """Graphic g as 4-bit 16x16 patterns, cells in rows of columns, padded to whole pairs (256 bytes each)."""
    w, rows, addr = graphics_entry(get, g)
    cols, rr, n, pairs = geometry(w, rows)
    out = bytearray(256 * pairs)
    for k in range(n):
        cx, cy = k % cols, k // cols
        base = 128 * k
        for j in range(16):
            y = 16 * cy + j
            if y >= rows:
                break
            for i in range(16):
                x = 16 * cx + i
                if x >= 8 * w or not get(addr + y * w + (x >> 3)) & (0x80 >> (x & 7)):
                    continue
                c = pixel_colour(get, g, x, y, kinds, cmap)
                o = base + 8 * j + (i >> 1)
                out[o] |= c if i & 1 else c << 4
    return bytes(out)


def pattern_banks(get, cmap):
    """-> ({bank: 16K}, [(page, offset / 256, pairs, columns, rows, cells)] per graphic)."""
    kinds = kind_colours(get)
    pages = [bytearray(8192) for _ in range(2 * NPAT_BANKS)]
    idx, page, off = [], 0, 0
    for g in range(NGFX):
        w, rows, _ = graphics_entry(get, g)
        cols, rr, n, pairs = geometry(w, rows)
        if off + pairs > 32:
            page, off = page + 1, 0
        if page >= len(pages):
            raise ValueError('patterns do not fit %d pages' % len(pages))
        pages[page][256 * off:256 * (off + pairs)] = patterns(get, g, kinds, cmap)
        idx.append((2 * PAT_BANK0 + page, off, pairs, cols, rr, n))
        off += pairs
    banks = {PAT_BANK0 + b: bytes(pages[2 * b] + pages[2 * b + 1]) for b in range(NPAT_BANKS)}
    return banks, idx


def work_page(idx):
    """The work page as the build leaves it (asm layout): 8K."""
    p = bytearray(8192)
    p[FREEST:FREEST + 64] = bytes(range(64))
    p[NFREE] = 64
    p[ERASE] = 0xFF
    for g in range(NGFX):
        p[GDYN + 4 * g:GDYN + 4 * g + 4] = b'\xff\xff\xff\x00'
        p[GIDX + 8 * g:GIDX + 8 * g + 6] = bytes(idx[g])
    for i in range(NLIVE):
        p[LIVE + 8 * i] = 0xFF
    return bytes(p)


# ---------------------------------------------------------------------------------------------
# The patch
# ---------------------------------------------------------------------------------------------

class Cauldron2Patch:
    name = 'Cauldron II figures -> hardware sprites over the XOR figures (overlay; attribute XOR to a delta)'

    def __init__(self, prof=None, rom_code=None, cmap=None, get=None):
        """get: the game's memory (graphics and the table) for the pattern pages; cmap: the colour map
        (None = the build default)."""
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code = rom_code or bytes.fromhex(h['rom'])
        self.stub_extra = bytes.fromhex(h['setup'])
        self.setup_call = 0xD000
        self.hook_page_data = b''
        self.uses_printer_buffer = False
        self.tail_addr = TAIL_ADDR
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
        self.sites = [(a, bytes.fromhex(s[0]), (b'\xCD' if a in CALL_SITES else b'\xC3') + self.syms[s[1]].to_bytes(2, 'little'))
                      for a, s in SITES.items()]
        self.cmap = load_colours() if cmap is None else cmap
        self.extra_banks = {}
        self.get = get
        self.trainers = ()

    def banks_for(self, get):
        pb, idx = pattern_banks(get, self.cmap)
        out = {12: self.page + bytes(8192), WORK_BANK: work_page(idx) + bytes(8192)}
        out.update(pb)
        return out

    def apply(self, snap):
        if snap.is128:
            raise ValueError('Cauldron II patch expects the 48K snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        for a, old, new in self.sites:
            cur = bytes(ram[a - 0x4000:a - 0x4000 + len(old)])
            if cur != old:
                raise ValueError('unexpected code at %d (%s, expected %s)' % (a, cur.hex(), old.hex()))
        get = lambda a: ram[a - 0x4000] if a >= 0x4000 else 0
        self.extra_banks = self.banks_for(get)
        for a, old, new in self.sites:
            ram[a - 0x4000:a - 0x4000 + len(new)] = new
        for name in self.trainers:
            for a, old, new in TRAINERS[name]:
                if ram[a - 0x4000] != old:
                    raise ValueError('trainer %r: 0x%04X holds %02X, expected %02X' % (name, a, ram[a - 0x4000], old))
                ram[a - 0x4000] = new
        snap.banks[5] = bytes(ram[0:16384])
        snap.banks[2] = bytes(ram[16384:32768])
        snap.banks[0] = bytes(ram[32768:49152])


# ---------------------------------------------------------------------------------------------
# Build
# ---------------------------------------------------------------------------------------------

def _snap_get(z80):
    from skoolkit.snapshot import Snapshot
    from .simrun import addr_view
    m = addr_view(Snapshot.get(z80))
    return lambda a: m[a & 0xFFFF]


def build(z80, out, name, say=print, cmap=None, trainers=()):
    """Plain control and sprite build. trainers: names in TRAINERS, applied to the sprite build (the menu's cheats)."""
    import hashlib
    from . import z80tonex as zt
    from .nextboot import check
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    plain = os.path.join(out, name + '.nex')
    conv = zt.convert(z80, plain, TAIL_ADDR, True, quiet=True)
    bad = check(plain, z80, None, (conv[1], conv[1] + len(conv[2])))
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    patch = Cauldron2Patch(cmap=cmap)
    patch.trainers = tuple(trainers)
    spr = os.path.join(out, name + '_sprites.nex')
    conv = zt.convert(z80, spr, None, True, quiet=True, patch=patch)
    bad2 = check(spr, z80, patch, (conv[1], conv[1] + len(conv[2])))
    say('Sprites   : %s  %s  boot %s' % (os.path.basename(spr), md5(spr), 'OK' if not bad2 else 'MISMATCH %s' % str(bad2[:3])[:200]))
    return not bad and not bad2, patch, spr


# ---------------------------------------------------------------------------------------------
# Cheats, the .nxc, the test checks
# ---------------------------------------------------------------------------------------------

# name: [(address, original, new)], all in bank 0 (0xC000 up). Proof: games/cauldron_2.md "Cheats".
TRAINERS = {
    'Infinite lives': [(0xCEEE, 0x3D, 0x00)],                       # archive: DEC A of the lives store -> NOP
    'Immunity': [(0xDCFB, 0x3E, 0xC9), (0xE0F2, 0x12, 0x1A)],         # archive: the death routine returns at once,
                                                                    # the magic digit store becomes a load
    'Free spells': [(0xCFE1, 0xCD, 0x00), (0xCFE2, 0xE0, 0x00), (0xCFE3, 0xE0, 0x00)],   # new: a shot's CALL 0xE0E0
                                                                    # (1% magic) -> NOPs
    'No ingredients needed': [(0xDDEE, 0xC2, 0x00), (0xDDEF, 0xFB, 0x00), (0xDDF0, 0xDC, 0x00)],   # new: the witch's
                                                                    # JP NZ,0xDCFB (death without all seven) -> NOPs
}
TAP = 'Cauldron II - The Pumpkin Strikes Back (1986)(Palace Software).tap'
TAP_MD5 = '96a4417aac819d1c40b4ee70280fc506'
START = 'cauldron2-start.z80'
START_MD5 = '8c6aaadb35bb9811ea5ecf0a4d4325bf'
STOPS = {'cauldron2.rzx': 65951}    # the recording desyncs at frame 65,952 (its last 301 frames do not replay)
SCREEN_OFFSET = 1149            # the screen inside the tape's headerless block (block data at 149, + 1000)
ZXDB = '851'


def package(start, tape, nex, out, proof=None, patch_by=None):
    """The .nxc: the player's TOSEC TAP, the recording's start state (its game body is the tape's block), the
    loading picture from the player's file while patching, four cheats off by default. -> (bytes, tape summary)."""
    from pathlib import Path
    from . import nxc, nxcout
    nxc.ZX0_DIR = nxcout.zx0_dir()
    trainers = [nxc.trn1(name, [(0, a - 0xC000, new) for a, _, new in edits]) for name, edits in TRAINERS.items()]
    fields = dict(file=TAP, title='Cauldron II: The Pumpkin Strikes Back', zxdb_entry=ZXDB)
    info = dict(version='1.0', fix_label='Colour clash fix', publisher='Palace Software, 1986',
                build_screen=str(SCREEN_OFFSET),
                trainers_played='Each checked against the game code and in play on the recording.',
                cheats_source='Infinite lives, Immunity: the archive POKEs (Immunity needs both of its writes). '
                              'Free spells, No ingredients needed: new.')
    if patch_by:
        info['patch_by'] = patch_by
    summary = {}
    f, _ = nxc.make(str(tape), str(nex), fields, info, start=str(start), trainer_blocks=trainers, tape_summary=summary,
                    proof=proof or {'emulator': 'JNext 1.1.104 headless', 'hardware': 'Awaiting a Spectrum Next test'})
    Path(out).write_bytes(f)
    return f, summary


def menu_check(start, tape, sprites, f, work, say=print):
    """Every one of the 16 cheat selections rebuilds the build with those cheats, byte for byte."""
    import itertools
    from . import nxc, z80tonex as zt
    raw = open(tape, 'rb').read()
    names = list(TRAINERS)
    n = 0
    for r in range(len(names) + 1):
        for combo in itertools.combinations(range(len(names)), r):
            got = nxc.apply(f, game=raw, chosen=[i + 1 for i in combo])
            if combo:
                _, _, want = build(start, work, 'want', say=lambda *x: None, trainers=[names[i] for i in combo])
            else:
                want = sprites
            w = open(want, 'rb').read()
            if got not in (w, zt.automap_off(w)):
                raise ValueError('cheats %s: the .nxc does not rebuild their build' % [names[i] for i in combo])
            n += 1
    return n


def _nex_get(nex):
    from .recolour import nex_offsets
    d = bytes(nex)
    off = nex_offsets(d)
    ram = b''.join(d[off[b]:off[b] + 16384] for b in (5, 2, 0))
    return lambda a: ram[(a & 0xFFFF) - 0x4000] if (a & 0xFFFF) >= 0x4000 else 0


def colour_inputs_md5(get):
    import hashlib
    b = bytearray()
    for w, rows, addr in graphics(get):
        b += bytes(get(addr + k) for k in range(w * rows))
    return hashlib.md5(bytes(b)).hexdigest(), len(b)


def colour_identity(get):
    return {'schema': 1, 'game': RECORD, 'engine': 'cauldron_2',
            'keys': 'cauldron_2-g-1: %04X graphics byte (table 0xE996), bit = pixel; nibble 0 = the kind colour',
            'inputs': colour_inputs_md5(get)[0], 'geometry': None}


NOTE = ('Cauldron II colour map (docs/COLOURS.md): key = graphics byte (hex address; check = its value); 8 nibbles, '
        '0 = the figure kind\'s colour (nexclash/cauldron_2.KINDS)')
RECOLOUR = {'game': RECORD, 'output': 'sprites', 'colours': 'docs/profiles/cauldron_2_colours.json', 'clear': False,
            'note': NOTE}


def recolour(nex, cmap):
    """A built cauldron2_sprites.nex + a colour map -> (new .nex bytes, info): only the pattern banks 14-18 are
    rewritten (the game never reads them). Refuses another build."""
    from .recolour import nex_offsets
    d = bytearray(nex)
    off = nex_offsets(d)
    need = {5, 2, 0, 12, WORK_BANK} | set(range(PAT_BANK0, PAT_BANK0 + NPAT_BANKS))
    if not need <= set(off):
        raise ValueError('not a Cauldron II sprite build: banks %s missing' % sorted(need - set(off)))
    get = _nex_get(d)
    p = Cauldron2Patch(cmap=cmap)
    for a, old, new in p.sites:
        if bytes(get(a + k) for k in range(len(new))) != new:
            raise ValueError('0x%04X does not hold this build\'s hook jump' % a)
    if bytes(d[off[12]:off[12] + 8192]) != p.page:
        raise ValueError('hook code differs from this version\'s (rebuild with nexclash.py auto)')
    banks, idx = pattern_banks(get, cmap)
    if bytes(d[off[WORK_BANK]:off[WORK_BANK] + 8192]) != work_page(idx):
        raise ValueError('the work page differs from this version\'s (rebuild with nexclash.py auto)')
    changed = []
    for b, data in banks.items():
        if bytes(d[off[b]:off[b] + 16384]) != data:
            changed.append(b)
            d[off[b]:off[b] + 16384] = data
    return bytes(d), {'banks changed': changed, 'map entries': len(cmap)}


def sheet_parts(get, kinds):
    """coloursheet composites: every graphic once, whole, as a figure of its own (the sheet covers all 155, not only
    what a recording reached). Panel-only graphics (never sprites) are left out."""
    from . import coloursheet as cs
    col = cs.Collector(family=lambda p: None)
    for g in range(NGFX):
        if kinds[g][2] == 'panel':
            continue
        w, rows, addr = graphics_entry(get, g)
        px = []
        for y in range(rows):
            for x in range(8 * w):
                a = addr + y * w + (x >> 3)
                ink = get(a) & (0x80 >> (x & 7))
                px.append((x, y, '%04X' % a, x & 7, 1 if ink else 0, kinds[g][1] if ink else 0))
        if not any(q[4] for q in px):
            continue
        entries = {'%04X' % (addr + k): [get(addr + k), 'g'] for k in range(w * rows)}
        col.add_frame([{'id': g, 'group': 0, 'size': rows, 'w': 8 * w, 'h': rows, 'x': 0, 'y': 0, 'mir': 0, 'pixels': px,
                        'entries': entries}])
    return col.composites()


PALETTE = (0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0x00, 0x03, 0xE0, 0xE3, 0x1C, 0x1F, 0xFC, 0xFF)


def sheets(z80_or_get, prefix, colours=None):
    """<prefix>_PAINTING_SPRITES.png / _REFERENCE_ALL_SPRITES.png (+ layouts) of every figure graphic."""
    from . import coloursheet as cs
    get = _snap_get(z80_or_get) if isinstance(z80_or_get, str) else z80_or_get
    comps = sheet_parts(get, kind_colours(get))
    out = []
    for suffix in ('_PAINTING_SPRITES', '_REFERENCE_ALL_SPRITES'):
        png = prefix + suffix + '.png'
        n = cs.write(comps, png, os.path.splitext(png)[0] + '_layout.json', cs.palette_rgb(PALETTE),
                     colours if colours is not None else load_colours(), unique=False, identity=colour_identity(get))
        out.append((png, n))
    return out


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    from .cauldron_2_verify import verify as v
    return v(patch, rzx_path, stop=stop, collect=collect, progress=progress)


def unit_tests(patch, states, quick=False):
    from .cauldron_2_verify import unit_tests as u
    return u(patch, states, quick)


def negative_patches(patch):
    from .cauldron_2_verify import negative_patches as n
    return n(patch)


def auto(a, z80, name, out, say):
    """Plain control and sprite build with boot checks, every recording through the differential check, unit cases,
    negative controls, the .nxc with its 16 cheat selections rebuilt."""
    import collections
    import hashlib
    import tempfile
    from . import runchecks
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    say('Game      : %s' % name)
    say('Engine    : cauldron_2 (XOR plotters, sprites as an overlay, the attribute XOR in a delta)')
    if md5(z80) != START_MD5:
        raise ValueError('expected the Cauldron II recording start state %s (MD5 %s)' % (START, START_MD5))
    ok, patch, spr = build(z80, out, name, say)
    patch.extra_banks = patch.banks_for(_snap_get(z80))
    quick = getattr(a, 'quick', None)
    states, totals = {}, collections.Counter()
    for r in list(getattr(a, 'rzx', None) or []):
        stop = STOPS.get(os.path.basename(r))
        stop = min(quick, stop) if quick and stop else (quick or stop)
        c, ex, st = verify(patch, r, stop=stop, collect=3)
        for k, v in st.items():
            states.setdefault(k, v)
        wrong = sum(v for k, v in c.items() if k.endswith('!'))
        runchecks.measured(runchecks.RUN, 'figure sprites ' + os.path.basename(r), c['sprite pixels compared'], wrong,
                           coverage=dict(c))
        say('Verify    : %s  %d frames, %d plots (%d clipped), %d room clears, %d screen clears, %d attribute reads, '
            '%d sprite pixels, %d full checks -> %s' % (
                os.path.basename(r), c['frames'], c['plot'] + c['clipped plot'], c['clipped plot'], c['room clear'],
                c['screen clear'], c['attribute read'], c['sprite pixels compared'], c['full checks'],
                'IDENTICAL' if not wrong else 'FAILED %s' % {k: v for k, v in c.items() if k.endswith('!')}))
        for k, v in list(ex.items())[:6]:
            say('            %s: %s' % (k, str(v)[:220]))
        ok = ok and not wrong
    if not states:
        say('Unit      : no recording: not run')
        say('Result    : %s' % ('PASSED (rebuilt, not verified)' if ok else 'FAILED'))
        return ok
    u = unit_tests(patch, states, quick=bool(quick))
    ufail = [k for k in u if k.endswith('!')]
    say('Unit      : %s' % ', '.join('%s %d' % (k, v) for k, v in sorted(u.items()) if not k.startswith('  ')))
    rzx0 = (getattr(a, 'rzx', None) or [None])[0]
    missed = []
    for label, q in negative_patches(patch):
        q.extra_banks = patch.extra_banks
        cq = verify(q, rzx0, stop=min(1500, STOPS.get(os.path.basename(rzx0), 1500)))[0]
        uq = unit_tests(q, states, quick=True)
        if not any(k.endswith('!') for k in cq) and not any(k.endswith('!') for k in uq):
            missed.append(label)
    say('Negative  : %d of %d caught%s' % (len(negative_patches(patch)) - len(missed), len(negative_patches(patch)),
                                         '; MISSED %s' % missed if missed else ''))
    ok = ok and not ufail and not missed
    tape = os.path.join(os.path.dirname(z80), TAP)
    if os.path.exists(tape) and md5(tape) == TAP_MD5:
        with tempfile.TemporaryDirectory(prefix='cauldron2-nxc-') as d:
            f, summ = package(z80, tape, spr, os.path.join(d, 'c.nxc'))
            n = menu_check(z80, tape, spr, f, d)
        say('NXC       : %d bytes, %d from the tape, %d carried; %d cheat selections rebuild their builds' % (
            len(f), summ.get('from_tape', 0), summ.get('residual', 0), n))
    else:
        say('NXC       : the TOSEC tape (%s) not beside the start state: not checked' % TAP)
    a.no_nxc = True                     # a tape target: package() / python -m nexclash.cauldron_2 nxc
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok


def main():
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    sub = ap.add_subparsers(dest='cmd')
    n = sub.add_parser('nxc', help='the .nxc from the start state, the TOSEC tape and a sprite build')
    n.add_argument('start'); n.add_argument('tape'); n.add_argument('nex'); n.add_argument('out')
    n.add_argument('--patch-by')
    s = sub.add_parser('sheet', help='the colour sheets of every figure graphic')
    s.add_argument('start'); s.add_argument('prefix')
    a = ap.parse_args()
    if a.cmd == 'nxc':
        f, summ = package(a.start, a.tape, a.nex, a.out, patch_by=a.patch_by)
        print('%s: %d bytes; %s' % (a.out, len(f), summ))
    elif a.cmd == 'sheet':
        for png, k in sheets(a.start, a.prefix):
            print(png, k)
    else:
        ap.print_help()


if __name__ == '__main__':
    main()
