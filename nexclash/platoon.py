"""Platoon (Ocean 1988, 128K): masked figure draws become 4-bit hardware sprites whose pixels take the colours of the
owner's painted sheets (asm/platoon_hooks.asm).

The game keeps three program overlays from 0x7100 and exchanges them byte for byte with banks 3/4 and
6/7 at section changes. Overlay 0 (jungle) is in place at the start, overlay 1 (tunnel, bunker) is
stored from bank 6 offset 0 and overlay 2 (3D jungle) from bank 3 offset 0, so the hooks are written
into those stored copies and travel with the code. games/platoon.md has the design and results.

1.1: each figure pixel's colour comes from its graphics bit (colour map key role/overlay/image byte, the
sheet's). The draw routines run on five colour planes; for plane k they read copies of their graphics whose
image bytes hold bit k of each opaque pixel's state (colour_data). The default build takes the shaded
default map (docs/profiles/platoon_colours.json), the Enhanced colour set the painted one
(platoon_enhanced_colours.json); `recolour` rewrites only the colour pages and the sprite palette.
"""

import hashlib
import os
from pathlib import Path

from . import enginekit, z80tonex
from .hooklib import CMP_R

CMP = CMP_R

RECORD = 'platoon'
ROOT = Path(__file__).resolve().parent.parent
PROFILE = ROOT / "docs/profiles/platoon.json"
COLOURS_PATH = str(ROOT / "docs/profiles/platoon_colours.json")
ENHANCED_PATH = str(ROOT / "docs/profiles/platoon_enhanced_colours.json")
TAIL_ADDR = 0x8C00              # write-first over the whole archive (games/platoon.md)
LOADING_MD5 = "fbd7815d275e476af3afa86d275f8060"
ROM_ORG = 0x2000
ALT_PAGE = 24
P0PG, HPG = 32, 38              # planes P0-P4 (colour) and PO (opacity) at pages 32-37, hook work page (asm)
RELPG, OV1PG, OV25PG, OV26PG, IMGPG = 46, 64, 76, 82, 88    # colour pages (asm): + variant x NPL + plane
NPL = 6                         # planes a draw runs on: five colour bits, then the opacity plane (its image bits 0)
RELSHOT, RELSML, FAKE12 = 0x1900, 0x1A00, 0x1A80             # slot 0 (RELPG pages): shots, small figures, graphic 0x12
FAKE12_IMG, FAKE12_MASK = 0x1A90, 0x1AC0
FAKE34, FAKE34_DATA = 0x1B00, 0x1B40
V_IMG = 0x171D                  # hook work page: the section whose slot-7 graphics the planes hold (asm)
HALF1 = 0x1F00                  # page IMGPG: a section's palette half 1 used (1) or not (the hooks skip plane 4), x 3     # overlay 1 graphic 0x22 (its data runs over the id table at 0xDEC5): descriptor, pairs
TABLES = {1: ((0xDEC5, 0xDEC5 + 76),), 2: ((0xB598, 0xB6EE),)}    # data the routines read in the slots they remap
GEND = {0: 0xE624, 1: 0xE634, 2: 0xE5CE}     # each overlay's buffer area start: its graphics end there (asm)
GAP = 6                         # interrupts between two uncopied draws that start a new draw cycle (asm newcyc)

# 1.0's colour per kind (owner, 2026-11-29): the sheet's default for every pixel a map leaves unpainted (index in
# PALETTE): the mask's fill in the kind's colour, the image black (the bunker's OR draw: the image in the colour).
COLOURS = {
    'Squad soldier': 12, 'Jungle patrol': 10, 'Villager': 13, 'Concealed sniper': 10, 'Tripwire': 14,
    'TNT box': 13, 'Flat ground object': 13, 'Horizontal effect': 15, 'Blast': 14, 'Jungle round': 15,
    'Sight': 15, 'Tunnel rifleman': 10, 'Close attacker': 11, 'Water ambush': 10, 'Tunnel projectile': 14,
    'Tunnel impact': 15, 'Bunker attacker': 10, 'Bunker flare': 14, 'Arms-raised figure': 12,
    'Jungle runner': 10, 'Barnes': 11, 'Final blast': 14, 'Thrown grenade': 14, 'Final round': 15,
}
# The sheet's palette: index -> Next colour (RRRGGGBB). 0 unused (transparent grey), 1-15 the Spectrum's
# (1.0's sprite palette), then the painting's swatches (Enhanced, then the shaded default's own), then every
# other master colour, so any repaint in the master palette reads back exactly.
NEXT_BASE = [0xE3, 0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0x03, 0xE0, 0xE7, 0x1C, 0x1F, 0xFC, 0xFF]
SHEET_BASE = [(100, 100, 100), (0, 0, 0), (0, 0, 182), (182, 0, 0), (182, 0, 182), (0, 182, 0), (0, 182, 182),
              (182, 182, 0), (182, 182, 182), (0, 0, 255), (255, 0, 0), (255, 0, 255), (0, 255, 0), (0, 255, 255),
              (255, 255, 0), (255, 255, 255)]
SWATCHES = [0x05, 0x20, 0x24, 0x25, 0x28, 0x2A, 0x41, 0x44, 0x48, 0x49, 0x4D, 0x50, 0x64, 0x6C, 0x72, 0x73, 0x85,
            0x88, 0x8C, 0x91, 0x92, 0x95, 0xA4, 0xA8, 0xA9, 0xAD, 0xB0, 0xB1, 0xD0, 0xD5, 0xDA, 0xEC, 0xF8, 0xF9,
            0x29, 0x4E, 0x60, 0x61, 0x86, 0x94, 0x97, 0xCE, 0xE8]


def _palette():
    from .coloursheet import palette_rgb
    pal, rgb = list(NEXT_BASE), list(SHEET_BASE)
    for c in SWATCHES:
        pal.append(c)
        rgb.append(tuple(palette_rgb([c])[0]))
    seen = set(rgb[1:])
    for c in range(256):
        t = tuple(palette_rgb([c])[0])
        if t not in seen:
            pal.append(c)
            rgb.append(t)
            seen.add(t)
    return pal, rgb


PALETTE, SHEET_RGB = _palette()


def _ids(spans):
    return {i: k for lo, hi, k in spans for i in range(lo, hi + 1)}


# Graphic id -> kind per routine. Jungle (0x82F9, ids 0x00-0x3E): pose lists take their caller's kind (POSE); the
# table is for direct draws (0x0F, 0x33, 0x34-0x37, 0x3B), and its shared leg and fall ids (04-0B, 17, 1B, 1C, 1E,
# 1F) are never drawn directly. Overlay 1 ids 04-09 are the tunnel rifleman, and the bunker attacker in OR mode.
KINDS0 = _ids(((0x00, 0x0E, 'Squad soldier'), (0x0F, 0x0F, 'Tripwire'), (0x10, 0x11, 'Squad soldier'),
               (0x12, 0x13, 'Jungle patrol'), (0x14, 0x14, 'Squad soldier'), (0x15, 0x16, 'Jungle patrol'),
               (0x17, 0x1A, 'Squad soldier'), (0x1B, 0x1B, 'Jungle patrol'), (0x1C, 0x1D, 'Squad soldier'),
               (0x1E, 0x1E, 'Jungle patrol'), (0x1F, 0x2B, 'Squad soldier'), (0x2C, 0x2F, 'Jungle patrol'),
               (0x30, 0x32, 'Horizontal effect'), (0x33, 0x33, 'TNT box'), (0x34, 0x37, 'Blast'),
               (0x38, 0x39, 'Villager'), (0x3A, 0x3A, 'Flat ground object'), (0x3B, 0x3E, 'Concealed sniper')))
KINDS1 = _ids(((0x00, 0x03, 'Sight'), (0x04, 0x0F, 'Tunnel rifleman'), (0x10, 0x15, 'Close attacker'),
               (0x16, 0x19, 'Tunnel projectile'), (0x1A, 0x1A, 'Tunnel impact'), (0x1B, 0x1E, 'Bunker flare'),
               (0x1F, 0x25, 'Water ambush')))
KINDS2 = _ids(((0x00, 0x0C, 'Squad soldier'), (0x0D, 0x0E, 'Arms-raised figure'), (0x0F, 0x16, 'Final blast'),
               (0x17, 0x23, 'Squad soldier'), (0x24, 0x26, 'Barnes'), (0x27, 0x2A, 'Jungle runner'),
               (0x2B, 0x37, 'Squad soldier'), (0x38, 0x38, 'Jungle runner')))
POSE = {0x724D: 'Squad soldier', 0x82D3: ('Jungle patrol', 'Villager')}     # jungle pose caller -> kind (0x5F9C)
SMALL = {0x8D97: 'Final round', 0x8D89: 'Thrown grenade', 0x8D7C: 'Thrown grenade', 0x8D6D: 'Thrown grenade'}
SHOT = 'Jungle round'
NONE = 'Final round'            # an id or pointer outside the tables above: unreachable (games/platoon.md)
# The variants each overlay's colour pages come in (asm col_): the jungle's pose lists share legs between squad,
# patrol and villager; overlay 1's ids 04-09 are the rifleman and, in the bunker's OR draw, the attacker.
VARIANTS = {0: ('Squad soldier', 'Jungle patrol', 'Villager'), 1: ('Tunnel rifleman', 'Bunker attacker'), 2: (None,)}
# Over the archive recording, at every copy: the 16x16 tiles each kind's figure pixels were in (TILES_SEEN) and the
# tiles two kinds shared (PAIRS_SEEN). A tile whose pixels lie in both palette halves becomes two sprites and is
# converted twice: these weigh the half each kind's colours go to (ColourData._halves; games/platoon.md "Design 1.1").
TILES_SEEN = {0: {'Squad soldier': 22818, 'Jungle patrol': 5895, 'Villager': 1553, 'Jungle round': 1192, 'Tripwire': 563,
                  'Concealed sniper': 84, 'TNT box': 42, 'Blast': 20},
              1: {'Bunker attacker': 16648, 'Sight': 11939, 'Tunnel rifleman': 3433, 'Water ambush': 2638,
                  'Close attacker': 849, 'Bunker flare': 104},
              2: {'Squad soldier': 4948, 'Jungle runner': 2004, 'Final round': 884, 'Barnes': 380, 'Final blast': 175,
                  'Thrown grenade': 86}}
PAIRS_SEEN = {0: {('Jungle patrol', 'Squad soldier'): 616, ('Squad soldier', 'Villager'): 225,
                  ('Jungle patrol', 'Jungle round'): 83, ('Jungle round', 'Squad soldier'): 57},
              1: {('Bunker attacker', 'Sight'): 1860, ('Sight', 'Tunnel rifleman'): 1103, ('Sight', 'Water ambush'): 393,
                  ('Close attacker', 'Sight'): 116, ('Bunker attacker', 'Bunker flare'): 50},
              2: {('Jungle runner', 'Squad soldier'): 194, ('Final round', 'Jungle runner'): 109,
                  ('Barnes', 'Final blast'): 104, ('Final round', 'Squad soldier'): 93}}
TRANSPARENT = 15                # plane states: nibble (P0-P3) + 16 for palette half 1 (P4 = 0); nibble 15 transparent


def variant_of(ov, kind):
    """Colour page variant (index in VARIANTS[ov]) for a draw of this kind."""
    v = VARIANTS[ov]
    return v.index(kind) if kind in v else 0

# Bytes the colour runs patch for their time and put back (overlay, address, original): the jungle's graphic base
# (LD DE,0xCD52 x 2), the small figures' pointers (LD HL,nn opcodes; the caller writes the operands), overlay 1's
# draw mode (00 masked, B1 OR C).
BASES = ((0, 0x833E, "1152CD"), (0, 0x8452, "1152CD"), (2, 0x7AA2, "21"), (2, 0x7AA6, "21"))

# (overlay, address, original bytes, hook symbol). Overlay None = resident code.
SITES = (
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
# The copies' exits the hooks jump to (LD SP,nn / EI / ...), checked as well.
EXITS = ((0, 0x8183, "31"), (1, 0x8AD3, "31"), (2, 0x893C, "31"))
# Patched-instruction interiors (bytes after each 3-byte JP that belonged to the displaced code).
INTERIORS = tuple((ov, a + 1, a + 2) for ov, a, _, _ in SITES)


def load_profile():
    return enginekit.load_profile('platoon')


def _section_slots(snap):
    """(overlay in place, overlay stored from bank 3) from the game's own table at 0x704B / 0x704C."""
    return snap.banks[5][0x304B], snap.banks[5][0x304C]


def _locate(snap, overlay, addr):
    """(bank, offset) of a code byte: in place for the loaded overlay and resident code, else in the banks
    the exchange keeps it in (3/4 for the overlay named at 0x704C, 6/7 for the other)."""
    here, low = _section_slots(snap)
    if overlay is None or overlay == here or not 0x7100 <= addr < 0xE680:
        return {0x4000: 5, 0x8000: 2, 0xC000: 0}[addr & 0xC000], addr & 0x3FFF
    bank = 3 if overlay == low else 6
    off = addr - 0x7100
    return bank + off // 0x4000, off % 0x4000


def read(snap, overlay, addr, n):
    out = bytearray()
    while n:
        bank, off = _locate(snap, overlay, addr)
        k = min(n, 0x4000 - off)
        out += bytes(snap.banks[bank][off:off + k])
        addr, n = addr + k, n - k
    return bytes(out)


# ------------------------------------------------------------------------------------------ figure geometry
def posekind(j):
    """The kind of jungle pose list j (the sheet's): squad 0-20 and 47-50, villager 35-42, sniper 43-46, else patrol."""
    if j <= 20 or j >= 47:
        return 'Squad soldier'
    if 35 <= j <= 42:
        return 'Villager'
    if 43 <= j <= 46:
        return 'Concealed sniper'
    return 'Jungle patrol'


def p_kind(ov, i):
    """The kind of a graphic drawn on its own (the sheet's)."""
    if ov == 0:
        return {15: 'Tripwire', 51: 'TNT box', 58: 'Flat ground object'}.get(i) or (
            'Jungle round' if i >= 63 else 'Horizontal effect' if 48 <= i <= 50 else 'Blast' if 52 <= i <= 55 else
            'Concealed sniper' if 59 <= i <= 62 else None)
    if ov == 1:
        return KINDS1[i]
    if i == 57:
        return 'Final round'
    if i > 57:
        return 'Thrown grenade'
    return KINDS2[i]


def graphics(snap):
    """Every graphic the draw routines read: [(overlay, id, {kinds}, [(image address, mask address), ...], width)].
    Jungle and overlay 1: (mask, image) pairs down each column from the descriptors; the jungle's pose lists (0x8A68)
    give their ids the list's kind (31 and 32 the villager's too). Overlay 2: three image bytes a row and the masks
    `size` after (the plotter reads three a row: graphic 0x12, two wide, is width 2). Shots, small figures as drawn."""
    def w(ov, a):
        b = read(snap, ov, a, 2)
        return b[0] | b[1] << 8
    used = {}
    for j in range(51):
        k = w(0, 0x8A68 + 2 * j)
        while read(snap, 0, k, 1)[0] != 255:
            i = read(snap, 0, k, 1)[0]
            used.setdefault(i, set()).add(posekind(j))
            if j in (31, 32):
                used[i].add('Villager')
            k += 1
    out = []
    for ov, nt, tbl, desc, gfx in ((0, 63, 0xC944, 0xC9C2, 0xCD52), (1, 38, 0xDEC5, 0xBDE9, 0xC0C0)):
        for i in range(nt):
            p = desc + w(ov, tbl + 2 * i)
            a = gfx + w(ov, p + 1)
            pairs = []
            for j in range(read(snap, ov, p, 1)[0]):
                h = read(snap, ov, p + 5 + 3 * j, 3)[2]
                for n in range(h):
                    pairs.append((a + 1, a))
                    a += 2
            kinds = (used.get(i) or {p_kind(0, i)}) if ov == 0 else \
                {KINDS1[i]} | ({'Bunker attacker'} if 4 <= i <= 9 else set())
            out.append((ov, i, kinds, pairs, 3))
    for i in range(8):
        src = 0x879E + 16 * i
        out.append((0, 63 + i, {'Jungle round'}, [(src + 4 * y + 2 * x + 1, src + 4 * y + 2 * x)
                                                  for y in range(4) for x in range(2)], 2))
    for i in range(57):
        d = read(snap, 2, 0xB598 + 6 * i, 6)
        src, wd, h, size = 0xB6EE + (d[0] | d[1] << 8), d[2], d[3], d[4] | d[5] << 8
        out.append((2, i, {p_kind(2, i)}, [(src + 3 * y + x, src + size + 3 * y + x) for y in range(h) for x in range(3)],
                    wd))
    for i, (src, h) in enumerate(((0x8D93, 4), (0x8D83, 6), (0x8D75, 7), (0x8D65, 8)), 57):
        out.append((2, i, {p_kind(2, i)}, [(src + y, src + h + y) for y in range(h)], 1))
    # The final round's second picture: 0x7744 points the small routine's image at 0x8D8F (mask 0x8D97, as 0x8D93).
    # It is not on the sheet: its pixels keep the kind's default colours.
    out.append((2, 61, {'Final round'}, [(0x8D8F + y, 0x8D97 + y) for y in range(4)], 1))
    return out


def roles(geo):
    """{(overlay, image address): {kinds}} over every graphic."""
    r = {}
    for ov, i, kinds, pairs, wd in geo:
        for a, m in pairs:
            r.setdefault((ov, a), set()).update(kinds)
    return r


def key(role, ov, addr):
    return '%s/%d/%04X' % (role, ov, addr)


def pixel_colour(cmap, role, ov, addr, bit, ink):
    """PALETTE index of one figure pixel: the map's, else the default (1.0's sheet: the mask's fill in the kind's
    colour, the image black; the bunker's OR draw: the image in the colour)."""
    e = cmap.get(key(role, ov, addr))
    if e and e[2][bit]:
        return e[2][bit]
    if role == 'Bunker attacker' or not ink:
        return COLOURS[role]
    return 1


def role_for(rl, ov, addr, variant_role):
    have = rl.get((ov, addr), ())
    if variant_role in have:
        return variant_role
    return min(have) if have else variant_role


# ------------------------------------------------------------------------------------------ colour data
def _load_map(path):
    from . import coloursheet
    return coloursheet.load(path)


def build_colours_path(path=COLOURS_PATH):
    """The map a build loads: $NEXCLASH_COLOURS for either look when set (the selftest guard's empty-map build)."""
    from .recolour import build_colours_path as bcp
    return bcp(path)


class ColourData:
    """Everything the colours put in the build, from the game's graphics (snap) and a colour map:
    pages {page: 8K}, palette (96 9-bit pairs: section x half x 16), states {ov: {Next colour: state}}."""

    def __init__(self, snap, cmap):
        self.geo = graphics(snap)
        self.rl = roles(self.geo)
        self.cmap = cmap
        # every opaque pixel each overlay's pages hold: (ov, variant, addr) -> [Next colour or None] x 8
        self.pix, counts = {}, {0: {}, 1: {}, 2: {}}
        img = {}
        for ov, i, kinds, pairs, wd in self.geo:
            for a, m in pairs:
                img.setdefault(ov, {})[a] = m
        self.img = img
        self.orpairs = [p for ov, i, k, pairs, wd in self.geo if ov == 1 and 4 <= i <= 9 for p in pairs]
        self.g12 = [g for g in self.geo if g[0] == 2 and g[1] == 0x12][0]
        if self.g12[4] != 2 or len(self.g12[3]) != 45:
            raise ValueError('unexpected Platoon overlay 2 graphic 0x12')
        self.g34 = [g for g in self.geo if g[0] == 1 and g[1] == 0x22][0]
        if len(self.g34[3]) != 420 or self.g34[3][0] != (0xDC7B, 0xDC7A):
            raise ValueError('unexpected Platoon overlay 1 graphic 0x22')
        self.snap = snap
        mem = {ov: {} for ov in range(3)}

        def byte(ov, a):
            d = mem[ov]
            if a not in d:
                d[a] = read(snap, ov, a, 1)[0]
            return d[a]
        self.byte = byte
        orset = {a for a, m in self.orpairs}
        for ov in range(3):
            for v, vr in enumerate(VARIANTS[ov]):
                for a, m in img[ov].items():
                    self.pix[(ov, v, a)] = self._pixels(ov, vr, a, m, (ov, v) == (1, 1) and a in orset)
        a12 = self.g12[3]                                   # graphic 0x12 as the plotter reads it
        for a, m in a12:
            self.pix[(2, 'g12', a, m)] = self._pixels(2, None, a, m, False)
        seen = set()
        for k, px in self.pix.items():
            for b, rc in enumerate(px):
                if rc is not None and (k[0], k[2], b, rc[0]) not in seen:
                    seen.add((k[0], k[2], b, rc[0]))
                    d = counts[k[0]].setdefault(rc[0], {})
                    d[rc[1]] = d.get(rc[1], 0) + 1
        self.gcols = {0: {}, 1: {}, 2: {}}        # kind -> [colours of each of its graphics]
        for ov, i, kinds, pairs, wd in self.geo:
            for kd in kinds:
                v = VARIANTS[ov].index(kd) if kd in VARIANTS[ov] else 0
                cs = {rc[1] for a, m in pairs for rc in self.pix.get((ov, v, a), ()) if rc is not None and rc[0] == kd}
                if cs:
                    self.gcols[ov].setdefault(kd, []).append(cs)
        self.state_of, self.states, self.half1 = {}, {}, {}
        for ov in range(3):
            self._halves(ov, counts[ov])
        self.colours_used = {ov: len(set(self.states[ov].values())) for ov in range(3)}

    def _halves(self, ov, counts):
        """Plane states for each (kind, colour) of the section, in two palette halves of 15. Every kind gets a home
        half; each half holds the colours its kinds use most (a colour two halves need has an entry in each), and a
        kind's colours left out of its home half go to the other (its pixels there make a tile two sprites). The
        homes are chosen over all assignments for the least cost: each kind's share of graphics with a colour off its
        home half times its tiles (TILES_SEEN), and the tiles two kinds of different homes share (PAIRS_SEEN); at no
        cost, one half alone (every default section: the hooks then skip plane 4)."""
        kinds = sorted(counts, key=lambda kd: (-sum(counts[kd].values()), kd))
        allc = {c for kd in kinds for c in counts[kd]}
        best = None
        for bits in range(1 << len(kinds)):
            home = {kd: bits >> i & 1 for i, kd in enumerate(kinds)}
            want = ({}, {})
            for kd in kinds:
                w = (TILES_SEEN[ov].get(kd, 0) + 1) / sum(counts[kd].values())
                for c, n in counts[kd].items():
                    want[home[kd]][c] = want[home[kd]].get(c, 0) + n * w
            halves = [[], []]                           # every colour in the half that wants it more
            for c in sorted(allc):
                halves[0 if want[0].get(c, 0) >= want[1].get(c, 0) else 1].append(c)
            ok = True
            for h in (0, 1):                            # too many: the least wanted to the other half
                halves[h].sort(key=lambda c: (-want[h].get(c, 0), c))
                while len(halves[h]) > 15:
                    if len(halves[1 - h]) >= 15:
                        ok = False
                        break
                    halves[1 - h].append(halves[h].pop())
            if not ok:
                continue
            for h in (0, 1):                            # room left: a colour of the other half this half's kinds use
                for c in sorted((c for c in halves[1 - h] if want[h].get(c, 0) > 0), key=lambda c: (-want[h][c], c)):
                    if len(halves[h]) >= 15:
                        break
                    halves[h].append(c)
            cost = 0
            for kd in kinds:
                gs = self.gcols[ov].get(kd) or [set(counts[kd])]
                mixed = sum(1 for g in gs if not g <= set(halves[home[kd]]))
                cost += (TILES_SEEN[ov].get(kd, 0) + 1) * mixed / len(gs)
            cost += sum(n for (x, y), n in PAIRS_SEEN[ov].items() if x in home and y in home and home[x] != home[y])
            key = (cost, bool(halves[1]), len(halves[0]) + len(halves[1]))
            if best is None or key < best[0]:
                best = (key, home, halves)
        if best is None:
            raise ValueError('overlay %d uses %d colours: the two palette halves do not hold them' % (ov, len(allc)))
        (cost, _, _), home, halves = best
        for kd in kinds:
            for c in counts[kd]:
                h = home[kd] if c in halves[home[kd]] else 1 - home[kd]
                self.state_of[(ov, kd, c)] = 16 * h + halves[h].index(c)
        self.states[ov] = {16 * h + i: c for h in (0, 1) for i, c in enumerate(halves[h])}
        self.half1[ov] = bool(halves[1])
        self.split = getattr(self, 'split', {})
        self.split[ov] = cost

    def _pixels(self, ov, vr, a, m, ormode):
        rl = role_for(self.rl, ov, a, vr)
        ink, mask = self.byte(ov, a), self.byte(ov, m)
        out = []
        for b in range(8):
            bit = 0x80 >> b
            opaque = bool(ink & bit) if ormode else not mask & bit
            out.append((rl, PALETTE[pixel_colour(self.cmap, rl, ov, a, b, bool(ink & bit))]) if opaque else None)
        return out

    def sub(self, ov, px, k):
        """The image byte plane k reads for each opaque pixel: P0-P3 its state's nibble, P4 1 for palette half 0
        (so a section with one half leaves P4 at 0xFF and skips it), PO 0."""
        v = 0
        for b, rc in enumerate(px):
            if rc is None:
                continue
            st = self.state_of[(ov,) + rc]
            if (k < 4 and st >> k & 1) or (k == 4 and st < 16):
                v |= 0x80 >> b
        return v

    def _region(self, ov, lo, hi, v, k, skip=()):
        page = bytearray(read(self.snap, ov, lo, hi - lo))
        for a in self.img[ov]:
            if lo <= a < hi and a not in skip:
                page[a - lo] = self.sub(ov, self.pix[(ov, v, a)], k)
        if (ov, v) == (1, 1) and lo == 0xC000:
            for a, m in self.orpairs:
                page[a - lo] = self.sub(ov, self.pix[(ov, v, a)], k)
                page[m - lo] = ~self.byte(ov, a) & 255
        return page

    def pages(self):
        out = {}
        skip12 = {a for a, m in self.g12[3]}
        skip34 = {a for a, m in self.g34[3]}
        for ov, sk in ((1, skip34), (2, skip12)):          # no table byte is substituted
            for lo, hi in TABLES[ov]:
                if any(lo <= a < hi for a in set(self.img[ov]) - sk):
                    raise ValueError('overlay %d: an image byte in its tables %04X-%04X' % (ov, lo, hi))
        e34 = 0xDEC5 + 2 * 0x22
        d34 = 0xBDE9 + (self.byte(1, e34) | self.byte(1, e34 + 1) << 8)
        desc34 = bytearray(read(self.snap, 1, d34, 5 + 3 * self.byte(1, d34)))
        if self.byte(1, d34 + 1) | self.byte(1, d34 + 2) << 8 != 0xDC7A - 0xC0C0:
            raise ValueError('unexpected Platoon overlay 1 descriptor for graphic 0x22')
        desc34[1:3] = ((FAKE34_DATA - 0xC0C0) & 0xFFFF).to_bytes(2, 'little')
        for k in range(NPL):
            for v in range(3):
                pg = bytearray(8192)
                pg[0:GEND[0] - 0xCD52] = self._region(0, 0xCD52, GEND[0], v, k)
                pg[RELSHOT:RELSHOT + 0x80] = self._region(0, 0x879E, 0x881E, v, k)
                pg[RELSML:RELSML + 0x36] = self._region(2, 0x8D65, 0x8D9B, 0, k)
                src = self.g12[3][0][0]
                d = bytearray(read(self.snap, 2, 0xB598 + 6 * 0x12, 6))
                d[0:2] = ((FAKE12_IMG - 0xB6EE) & 0xFFFF).to_bytes(2, 'little')
                d[4:6] = (FAKE12_MASK - FAKE12_IMG).to_bytes(2, 'little')
                pg[FAKE12:FAKE12 + 6] = d
                for n, (a, m) in enumerate(self.g12[3]):
                    pg[FAKE12_IMG + n] = self.sub(2, self.pix[(2, 'g12', a, m)], k)
                    pg[FAKE12_MASK + n] = self.byte(2, m)
                if src != 0xC5A6:
                    raise ValueError('unexpected Platoon overlay 2 graphic 0x12 address')
                pg[FAKE34:FAKE34 + len(desc34)] = desc34
                for n, (a, m) in enumerate(self.g34[3]):
                    pg[FAKE34_DATA + 2 * n] = self.byte(1, m)
                    pg[FAKE34_DATA + 2 * n + 1] = self.sub(1, self.pix[(1, 0, a)], k)
                out[RELPG + NPL * v + k] = bytes(pg)
            for v in range(2):
                pg = self._region(1, 0xC000, 0xE000, v, k, skip34)
                pg[e34 - 0xC000:e34 - 0xC000 + 2] = ((FAKE34 - 0xBDE9) & 0xFFFF).to_bytes(2, 'little')
                out[OV1PG + NPL * v + k] = bytes(pg)
            out[OV25PG + k] = bytes(self._region(2, 0xA000, 0xC000, 0, k, skip12))
            out[OV26PG + k] = bytes(self._region(2, 0xC000, 0xE000, 0, k, skip12))
        for k in range(NPL):
            pg = bytearray(out.get(IMGPG + k // 2, bytes(8192)))
            base = 0x1000 * (k & 1)
            r1 = self._region(1, 0xE000, GEND[1], 0, k)
            r2 = self._region(2, 0xE000, GEND[2], 0, k, skip12)
            pg[base:base + len(r1)] = r1
            pg[base + 0x800:base + 0x800 + len(r2)] = r2
            out[IMGPG + k // 2] = bytes(pg)
        pg = bytearray(out[IMGPG])
        pg[HALF1:HALF1 + 3] = bytes(int(self.half1[ov]) for ov in range(3))
        out[IMGPG] = bytes(pg)
        return out

    def palette(self):
        out = bytearray(192)
        for ov in range(3):
            for st, c in self.states[ov].items():
                i = 2 * (32 * ov + st)
                out[i:i + 2] = bytes((c, 1 if c & 3 else 0))
        return bytes(out)

    def colour(self, ov, state):
        """Next colour of a plane state in overlay ov (None: transparent; -1 a state no colour has)."""
        if state == TRANSPARENT:
            return None
        return self.states[ov].get(state, -1)


def plane_state(pb, bit):
    """A pixel's state from its five colour plane bytes pb: the P0-P3 nibble, + 16 where P4 is 0 (palette half 1)."""
    return sum(1 << k for k in range(4) if pb[k] & bit) + (0 if pb[4] & bit else 16)


def tables():
    """The hook work page's constant tables (asm T01, T23, SPRD): four pixels' plane nibbles -> their colour
    nibbles' bits, a P4 byte -> four pattern bytes with nibble F where its bit is set."""
    t = bytearray(8192)
    for idx in range(256):
        lo, hi = idx & 15, idx >> 4
        for base, sh in ((0x0000, 0), (0x0200, 2)):
            n = [((lo >> (3 - j) & 1) | (hi >> (3 - j) & 1) << 1) << sh for j in range(4)]
            t[base + idx] = n[0] << 4 | n[1]
            t[base + 0x100 + idx] = n[2] << 4 | n[3]
        for j in range(4):
            t[0x0400 + 0x100 * j + idx] = (0xF0 if idx >> (7 - 2 * j) & 1 else 0) | (0x0F if idx >> (6 - 2 * j) & 1 else 0)
    t[V_IMG] = 0xFF                 # asm V_IMG: no section's slot-7 graphics in the planes yet
    return bytes(t)


def plane_page(isr_w):
    """A colour plane as seen at 0xE000-0xFFFF: 0xFF to the buffer area's end (newsec puts the section's graphics
    in), the interrupt vector into isr_w and the IM 2 table's two read bytes."""
    page = bytearray(b'\xFF' * 0x1D00) + bytearray(0x300)
    page[0x1DFD:0x1E00] = b"\xC3" + isr_w.to_bytes(2, "little")
    page[0x1EFF:0x1F01] = b"\xFD\xFD"
    return bytes(page)


class PlatoonPatch:
    name = "Platoon masked figures as hardware sprites in the painted colours"
    setup_call = 0xD000
    hook_page_data = b""
    uses_printer_buffer = False
    keep_printer_buffer = True
    tail_addr = TAIL_ADDR

    def __init__(self, native=False, colours=None):
        hooks = load_profile()["hooks"]
        self.syms = {k: int(v, 16) for k, v in hooks["syms"].items()}
        rom = bytes.fromhex(hooks["rom"])
        if ROM_ORG + len(rom) > self.syms["REGS"]:
            raise ValueError("Platoon hooks overlap the register block")
        page = bytearray(z80tonex.rom48()[8192:])
        page[0:len(rom)] = rom
        page[0x1D00:0x2000] = bytes(0x300)                 # hook variables and the interrupt stack (asm 0x3D00-)
        self.page = bytes(page)
        self.slot1 = (ALT_PAGE, self.syms["REGS"])
        self.altrom = (ROM_ORG, 0x4000)
        self.setup = bytes.fromhex(hooks["setup"])
        self.native = native
        self.cmap = _load_map(build_colours_path()) if colours is None else colours
        self.cd = None
        self.stub_extra = self.setup + bytes(192)
        self.sites = [(ov, a, bytes.fromhex(old), b"\xC3" + self.syms[sym].to_bytes(2, "little"))
                      for ov, a, old, sym in SITES]
        if native:
            # Same machine set-up (alt ROM, sprites hidden), original game bytes.
            self.sites = []
        self.extra_banks = {12: self.page + bytes(8192)}

    def check(self, snap):
        if not snap.is128:
            raise ValueError("Platoon expects a 128K snapshot")
        for ov, a, old, _ in SITES:
            if read(snap, ov, a, len(bytes.fromhex(old))) != bytes.fromhex(old):
                raise ValueError("unexpected Platoon code at %04X (overlay %s)" % (a, ov))
        for ov, a, old in EXITS + BASES:
            if read(snap, ov, a, len(bytes.fromhex(old))) != bytes.fromhex(old):
                raise ValueError("unexpected Platoon code at %04X (overlay %s)" % (a, ov))
        if read(snap, 1, 0x8C1F, 1)[0] not in (0x00, 0xB1):
            raise ValueError("unexpected Platoon overlay 1 draw mode at 8C1F")

    def apply(self, snap):
        self.check(snap)
        banks = {b: bytearray(snap.banks[b]) for b in range(8)}
        for ov, a, _, new in self.sites:
            bank, off = _locate(snap, ov, a)
            banks[bank][off:off + len(new)] = new
        if not self.native:
            banks[0][0x3E40:0x3E80] = bytes(0x40)      # hook state, 0xFE40-0xFE7F (IM 2 table, never read: bus 0xFF)
            self.cd = ColourData(snap, self.cmap)
            self.stub_extra = self.setup + self.cd.palette()
            self.extra_banks.update(colour_banks(self.cd, self.syms["isr_w"]))
        for b in range(8):
            snap.banks[b] = bytes(banks[b])


def colour_banks(cd, isr_w):
    """{bank: 16K} for the planes, the work page and the colour pages."""
    pages = cd.pages()
    plane = plane_page(isr_w)
    for k in range(NPL):
        pages[P0PG + k] = plane
    pages[HPG] = tables()
    out = {}
    for pg, data in pages.items():
        b = pg // 2
        cur = bytearray(out.get(b, bytes(16384)))
        cur[(pg & 1) * 8192:(pg & 1) * 8192 + 8192] = data
        out[b] = bytes(cur)
    return out


def build(source, output, native=False, tail=None, colours=None):
    patch = PlatoonPatch(native, colours)
    if tail is not None:
        patch.tail_addr = tail
    result = z80tonex.convert(str(source), str(output), patch=patch, quiet=True, keep_printer_buffer=True)
    path = Path(output)
    path.write_bytes(z80tonex.automap_off(path.read_bytes()))
    return patch, result


def is_platoon(snap):
    """128K and the profile's signature at the jungle figure routine (z80tonex.Z80Snapshot or skoolkit's)."""
    sig = load_profile()["signature"]
    addr, code = int(sig["addr"], 16), bytes.fromhex(sig["bytes"])
    if hasattr(snap, "is128") and hasattr(snap, "banks"):
        if not snap.is128:
            return False
        return bytes(snap.banks[2][addr - 0x8000:addr - 0x8000 + len(code)]) == code and all(
            read(snap, ov, a, len(bytes.fromhex(old))) == bytes.fromhex(old) for ov, a, old, _ in SITES)
    if getattr(snap, "machine", "48K") == "48K":
        return False
    return bytes(snap.memory[addr:addr + len(code)]) == code


def md5(path):
    return hashlib.md5(Path(path).read_bytes()).hexdigest()


# ---------------------------------------------------------------------------------------------- recolour
NOTE = ('Platoon colour map (docs/COLOURS.md): key = figure kind / overlay / image byte (hex) of the graphics a draw '
        'reads; eight palette indices (the layout palette: 1-15 the Spectrum colours, then the master palette), 0 = '
        'the default (the mask fill in the kind\'s 1.0 colour, the image black)')
RECOLOUR = {'game': RECORD, 'output': 'sprites', 'colours': 'docs/profiles/platoon_colours.json', 'clear': False,
            'note': NOTE, 'outputs': ('sprites', 'sprites_loading', 'enhanced', 'enhanced_loading')}
KEYS = 'review-v1: role/overlay/source image byte, bit 0 left'


class _NexSnap:
    """The game's eight banks of a .nex, as the colour data reads them (z80tonex.Z80Snapshot's fields)."""
    is128 = True

    def __init__(self, nex):
        from .recolour import banks
        b = banks(nex)
        self.banks = {k: b[k] for k in range(8)}


def nex_peek(nex):
    s = _NexSnap(nex)
    return lambda a: s.banks[a >> 14][a & 0x3FFF]


def _inputs(snap):
    """MD5 of the game bytes the colour pages derive from: every graphic's image and mask bytes (graphics()) and
    the tables that place them (descriptors, pose lists, the small figures' block)."""
    h = hashlib.md5()
    for ov, i, kinds, pairs, wd in graphics(snap):
        h.update(bytes([ov, i & 255]) + b''.join(read(snap, ov, a, 1) + read(snap, ov, m, 1) for a, m in pairs))
    return h.hexdigest()


def colour_identity(peek):
    """The colour sheet's identity (docs/COLOURS.md "Identity"): peek(bank x 0x4000 + offset) over the game's
    eight banks (the snapshot's or a build's: the pages hold no patch site)."""
    class S:
        is128 = True
        banks = {b: bytes(peek(b * 0x4000 + o) for o in range(0x4000)) for b in range(8)}
    return dict(schema=1, game=RECORD, engine=RECORD, keys=KEYS, inputs=_inputs(S), geometry=None)


def recolour(nex, cmap):
    """Rewrite the colour pages and the sprite palette of a Platoon build for cmap. Refuses a .nex that is not this
    engine's build of the expected snapshot (hook code, sites, graphics)."""
    from .recolour import banks, splice
    b = banks(nex)
    p = PlatoonPatch(colours=cmap)
    if b.get(12, b'')[:8192] != p.page:
        raise ValueError('not a Platoon 1.1 sprite build: alt ROM hook page differs')
    snap = _NexSnap(nex)
    for ov, a, old, new in p.sites:
        if read(snap, ov, a, len(new)) != new:
            raise ValueError('Platoon hook site %04X (overlay %s) differs' % (a, ov))
    want = load_profile().get('colour_inputs')
    got = _inputs(snap)
    if want and got != want:
        raise ValueError('Platoon graphics differ from the expected snapshot (%s, expected %s)' % (got, want))
    stub = bytearray(b[10])
    if stub[0x1000:0x1000 + len(p.setup)] != p.setup:
        raise ValueError('Platoon palette setup differs')
    cd = ColourData(snap, cmap)
    stub[0x1000 + len(p.setup):0x1000 + len(p.setup) + 192] = cd.palette()
    new = colour_banks(cd, p.syms['isr_w'])
    new[10] = bytes(stub)
    out, changed = splice(nex, {k: v for k, v in new.items() if k in b})
    return out, {'banks changed': changed, 'colours per section': [cd.colours_used[ov] for ov in range(3)]}


def default_map_for_nex(nex):
    """The map this build holds: the default or the Enhanced one (whichever reproduces it), else the default."""
    maps = [_load_map(COLOURS_PATH), _load_map(ENHANCED_PATH)]
    for m in maps:
        try:
            if recolour(nex, m)[0] == nex:
                return m
        except ValueError:
            pass
    return maps[0]


def wide_layout(layout, snap):
    """A painting layout (the sheet's geometry) with this engine's palette (SHEET_RGB: every master colour reads
    back exactly), its swatches across the top (the Spectrum's, then the painting's), no map, its identity."""
    lay = dict(layout)
    lay['palette'] = [list(c) for c in SHEET_RGB]
    lay['swatches'] = [[1 + 7 * i, 1, i + 1] for i in range(15 + len(SWATCHES))]
    lay['colours'] = {}
    lay['identity'] = colour_identity(lambda a: snap.banks[a >> 14][a & 0x3FFF])
    return lay


def sheets(layout_path, out, stem='Platoon'):
    """The two painting sheets a build is issued with, redrawn from the wide layout: <stem>_PAINTING_SPRITES.png
    (the default map) and <stem>_ENHANCED_PAINTING_SPRITES.png (the Enhanced map), each with its layout."""
    from . import coloursheet as cs
    res = []
    for tag, path in (('', COLOURS_PATH), ('_ENHANCED', ENHANCED_PATH)):
        base = os.path.join(out, '%s%s_PAINTING_SPRITES' % (stem, tag))
        cs.redraw(layout_path, _load_map(path), base + '.png', base + '_layout.json')
        res.append(base + '.png')
    return res


# ---------------------------------------------------------------------------------------------- verification
# Masked stores of every figure routine: (overlay, pc) -> (name, decoder of destination, mask, image).
def _hl(r):
    return r[6] << 8 | r[7]


def _de(r):
    return r[4] << 8 | r[5]


def _xhl(r):
    return r[22] << 8 | r[23]


def _w(m, a):
    return m[a] | m[a + 1] << 8


def _from_hl(r, m):
    return _de(r), m[(_hl(r) - 2) & 0xFFFF], m[(_hl(r) - 1) & 0xFFFF]


def _mirrored(r, m):
    t = r[20] << 8                                  # alternate D: the mirror table
    return _de(r), m[t | m[(_hl(r) - 2) & 0xFFFF]], m[t | r[21]]


def _regs(mi, ii):
    return lambda r, m: (_hl(r), r[mi], r[ii])


def _table(mi, ii):
    return lambda r, m: (_hl(r), m[r[22] << 8 | r[mi]], m[r[22] << 8 | r[ii]])


STORES = {
    (0, 0x83FB): ("jungle figure", _from_hl), (0, 0x8513): ("jungle mirrored figure", _mirrored),
    (0, 0x7C30): ("jungle shot", _from_hl), (0, 0x7C37): ("jungle shot", _from_hl),
    (1, 0x8C20): ("overlay 1 figure", _from_hl),
    (2, 0x8611): ("overlay 2 figure", _regs(2, 18)), (2, 0x8618): ("overlay 2 figure", _regs(3, 19)),
    (2, 0x861F): ("overlay 2 figure", _regs(4, 20)), (2, 0x8626): ("overlay 2 figure", _regs(5, 21)),
    (2, 0x7B16): ("overlay 2 small figure", _regs(2, 18)), (2, 0x7B1D): ("overlay 2 small figure", _regs(3, 19)),
    (2, 0x878A): ("overlay 2 mirrored figure", _table(5, 21)), (2, 0x8796): ("overlay 2 mirrored figure", _table(4, 20)),
    (2, 0x87A2): ("overlay 2 mirrored figure", _table(3, 19)), (2, 0x87AE): ("overlay 2 mirrored figure", _table(2, 18)),
}


def _shift(m, patched, base, size):
    w = _w(m, patched)
    return 7 if w == 0 else (w - base) // size


def sources(ov, pc, r, m):
    """Where each of a store's eight pixels came from (independent of the hooks: the routines as the game runs
    them): [(image address, bit, mask address, mask bit) or None (shifted-in fill: transparent)], pixel 0 left."""
    if (ov, pc) in ((0, 0x83FB), (0, 0x7C30), (0, 0x7C37), (1, 0x8C20)):
        a = (_hl(r) - 1) & 0xFFFF
        return [(a, j, a - 1, j) for j in range(8)]
    if (ov, pc) == (0, 0x8513):
        a = (_hl(r) - 1) & 0xFFFF
        return [(a, 7 - j, a - 1, 7 - j) for j in range(8)]
    if ov != 2:
        return None
    if pc in (0x8611, 0x8618, 0x861F, 0x8626):
        d, s = (0x8611, 0x8618, 0x861F, 0x8626).index(pc), _shift(m, 0x863B, 0x8590, 7)
        img, msk, w = _xhl(r) - 3, _w(m, 0x8628) - 3, 24
        qs = [8 * d + j for j in range(8)]
    elif pc in (0x878A, 0x8796, 0x87A2, 0x87AE):
        d, s = 3 - (0x878A, 0x8796, 0x87A2, 0x87AE).index(pc), _shift(m, 0x87C8, 0x86FF, 7)
        img, msk, w = _w(m, 0x87B4) - 3, _w(m, 0x87B0) - 3, 24
        qs = [8 * d + 7 - j for j in range(8)]
    else:
        d, s = (0x7B16, 0x7B1D).index(pc), _shift(m, 0x7B33, 0x7AD1, 3)
        img, msk, w = _xhl(r) - 1, _w(m, 0x7B20) - 1, 8
        qs = [8 * d + j for j in range(8)]
    out = []
    for q in qs:
        p = q - s
        out.append((img + p // 8, p % 8, msk + p // 8, p % 8) if 0 <= p < w else None)
    return out


COPIES = {0x812F: (0x31, "jungle"), 0x8A81: (0xF9, "overlay 1"), 0x88E8: (0x31, "overlay 2")}
DRAWS = {(0, 0x82F9), (0, 0x7BF9), (1, 0x8BA6), (2, 0x84ED), (2, 0x8659), (2, 0x7A6A)}     # hooked draw entries
RUN_FROM = {(0, 0x82F9): 0x82F9, (0, 0x7BF9): 0x7BF9, (1, 0x8BA6): 0x8BA6, (2, 0x84ED): 0x84F2, (2, 0x8659): 0x865E,
            (2, 0x7A6A): 0x7A6F}
SENTINEL = 0x3CF8


def kind_of(ov, pc, r, m):
    """The kind a hooked draw has (its graphics' role), from the registers and memory at its entry; None when its id
    or pointer is outside the tables."""
    def w(a):
        return m[a & 0xFFFF] | m[(a + 1) & 0xFFFF] << 8
    sp = r[12]
    if (ov, pc) == (0, 0x82F9):
        if w(sp) == 0x82F4:
            caller = w(sp + 6)
            if caller == 0x724D:
                return POSE[0x724D]
            if caller == 0x82D3:
                return POSE[0x82D3][1 if m[0x5F9C] else 0]
        return KINDS0.get(r[0])
    if (ov, pc) == (0, 0x7BF9):
        return SHOT
    if (ov, pc) == (1, 0x8BA6):
        if m[0x8C1F] == 0xB1 and 0x04 <= r[0] <= 0x09:
            return 'Bunker attacker'
        return KINDS1.get(r[0])
    if (ov, pc) in ((2, 0x84ED), (2, 0x8659)):
        return KINDS2.get(r[0])
    return SMALL.get(r[6] << 8 | r[7])


def page_variant(ov, pc, r, m):
    """The colour page variant the hooks take for a draw (asm col_; the hook's own rule, checked against kind_of's
    in the model): jungle pose lists by caller, direct draws the squad's; overlay 1 by the draw mode."""
    if ov == 0 and pc == 0x82F9:
        sp = r[12]
        w = lambda a: m[a & 0xFFFF] | m[(a + 1) & 0xFFFF] << 8
        if w(sp) == 0x82F4 and w(sp + 6) == 0x82D3:
            return 2 if m[0x5F9C] else 1
        return 0
    if ov == 1:
        return 1 if m[0x8C1F] == 0xB1 else 0
    return 0


class _Planes:
    """The colour planes as the hooks keep them (their slot-7 pages), the draw routines run on them by a simulator."""

    def __init__(self, patch):
        from skoolkit import CSimulator

        class Ports:
            border = outfe = out7ffd = outfffd = out1ffd = 0
            ay = [0] * 16
            spkr = None

            def read_port(self, *a):
                return 255

            def write_port(self, *a):
                pass
        self.patch = patch
        self.pages = {}
        for b, data in patch.extra_banks.items():
            self.pages[2 * b], self.pages[2 * b + 1] = data[:8192], data[8192:]
        self.planes = [bytearray(self.pages[P0PG + k]) for k in range(NPL)]
        self.sim = CSimulator(bytearray(65536), {})
        self.sim.set_tracer(Ports())
        self.stuck = 0
        self.cd = patch.cd

    def newsec(self, ov):
        for k in range(NPL):
            p = self.planes[k]
            g = GEND[ov] - 0xE000
            if ov:
                src = self.pages[IMGPG + k // 2]
                o = 0x1000 * (k & 1) + (0x800 if ov == 2 else 0)
                p[0:g] = src[o:o + g]
            else:
                p[0:g] = b'\xFF' * g
            p[g:0x1D00] = b'\xFF' * (0x1D00 - g)

    def clear(self, ov):
        g = GEND[ov] - 0xE000
        for p in self.planes:
            p[g:0x1D00] = b'\xFF' * (0x1D00 - g)

    def column(self, de):
        for p in self.planes:
            for n in range(9):
                p[(de + 36 * n) - 0xE000] = 0xFF

    def draw(self, ov, pc, regs, mem, variant):
        """Run 1 then the five plane runs, as the hook runs them (asm DRAWHOOK, col_). mem: 64K at the entry."""
        s, R = self.sim, self.sim.registers
        start = RUN_FROM[(ov, pc)]
        sp = regs[12]

        def run(m):
            s.memory[:] = m
            for i in range(29):
                R[i] = regs[i]
            R[12] = (sp - 2) & 0xFFFF
            s.memory[R[12]] = SENTINEL & 255
            s.memory[R[12] + 1] = SENTINEL >> 8
            R[26] = 0
            if s.trace(start, SENTINEL, 400000, 0, 0, None, None, [0] * 8, None, None)[0] != 3:
                self.stuck += 1
            return s.memory
        post = bytearray(run(mem))
        img = bytearray(post)
        if ov == 0 and pc == 0x82F9:
            img[0x833F:0x8341] = img[0x8453:0x8455] = b'\x00\x00'
            p0 = RELPG + NPL * variant
        elif ov == 0:
            p0 = RELPG
        elif ov == 2 and pc == 0x7A6A:
            p0 = RELPG
            for a in (0x7AA3, 0x7AA7):
                v = (_w(img, a) + RELSML - 0x8D65) & 0xFFFF
                img[a:a + 2] = v.to_bytes(2, 'little')
        elif ov == 2 and regs[0] == 0x12:
            p0 = RELPG
            img[0x5E24:0x5E26] = FAKE12.to_bytes(2, 'little')
        elif ov == 1 and regs[0] == 0x22:
            p0 = RELPG
        else:
            p0 = None
        if ov == 1 and variant == 1:
            img[0x8C1F] = 0
        saved = list(regs)
        if ov == 0 and pc == 0x7BF9:
            de = (_de(regs) + RELSHOT - 0x879E) & 0xFFFF
            regs = list(regs)
            regs[4], regs[5] = de >> 8, de & 255
        for k in range(NPL):
            if k == 4 and not self.cd.half1[ov]:
                continue                            # one palette half: P4 stays 0xFF (the hook skips it too)
            if p0 is not None:
                img[0:0x2000] = self.pages[p0 + k]
            if ov == 1:
                img[0xC000:0xE000] = self.pages[OV1PG + NPL * variant + k]
            elif ov == 2 and pc != 0x7A6A:
                img[0xA000:0xC000] = self.pages[OV25PG + k]
                img[0xC000:0xE000] = self.pages[OV26PG + k]
            img[0xE000:0x10000] = self.planes[k]
            out = run(img)
            self.planes[k][:] = out[0xE000:0x10000]
        regs[:] = saved
        return post

    def state(self, a, j):
        """(colour state of P0-P4, opaque by PO)."""
        bit = 0x80 >> j
        o = a - 0xE000
        return plane_state([self.planes[k][o] for k in range(5)], bit), not self.planes[5][o] & bit


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """Replay the original recording. At every hooked draw the draw routine runs again, as the hooks run it, on the
    colour planes with the build's colour pages (run 1, then five plane runs; _Planes.draw). Independently every
    masked store is decoded to its pixels' sources (`sources`: the routine's own shift and mirror), each must
    reproduce the stored byte, and each opaque pixel gets the colour the map gives its graphics bit for the draw's
    kind (kind_of). At every copy each pixel the planes hold must have the model's colour (transparent where the
    model has none), and the model's pixels composed over the replaced bytes must give the game's back buffer.
    The hooks' clearing rules apply to both (new draw cycle, section start, the bunker column). Failure keys end
    in '!'."""
    from collections import Counter
    from . import rzx
    c, ex = Counter(), []
    pl = _Planes(patch)
    cd = patch.cd
    st = {"col": {}, "img": {}, "base": {}, "frm": 0, "drawf": 0, "pend": False, "kind": None, "var": 0,
          "sec": None, "draw": None}

    def note(k, msg):
        c[k] += 1
        if len(ex) < 8:
            ex.append(msg)

    def mem64(sim):
        mm = sim.memory.memory
        return bytearray(bytes(mm[0]) + bytes(mm[1]) + bytes(mm[2]) + bytes(mm[3]))

    def hit(pc, sim):
        r, m = sim.registers, sim.memory
        ov = m[0x704B]
        if pc == 0x6876:                            # the interrupt handler (isr_h counts V_FRM)
            st["frm"] += 1
            return
        if (ov, pc) in DRAWS:
            if pc == 0x7BF9 and 0xCB <= m[(r[8] << 8 | r[9]) & 0xFFFF] < 0xDC:
                return                              # the shot's end: no draw
            if st["pend"] and st["frm"] - st["drawf"] >= GAP:      # newcyc
                c["new_draw_cycles"] += 1
                st["col"], st["img"], st["base"] = {}, {}, {}
                pl.clear(ov)
            st["pend"], st["drawf"] = True, st["frm"]
            k = kind_of(ov, pc, r, m)
            if k is None:
                note("off_sheet_draws!", "draw outside the sheet: overlay %d at %04X, A %02X" % (ov, pc, r[0]))
                k = NONE
            v = page_variant(ov, pc, r, m)
            if VARIANTS[ov][v] is not None and k in VARIANTS[ov] and VARIANTS[ov].index(k) != v:
                note("variant!", "overlay %d %04X: kind %s, pages %s" % (ov, pc, k, VARIANTS[ov][v]))
            st["kind"], st["ov"] = k, ov
            c["draws " + k] += 1
            pl.draw(ov, pc, list(r), mem64(sim), v)
            return
        if pc in COPIES:
            if m[pc] != COPIES[pc][0]:
                return
            c["copies"] += 1
            st["pend"], st["drawf"] = False, st["frm"]
            if st["sec"] != ov:                     # the hook empties the planes at a section's first copy
                st["sec"] = ov
                c["section_starts"] += 1
                st["col"], st["img"], st["base"] = {}, {}, {}
                pl.newsec(ov)
                return
            check(ov, m)
            st["col"], st["img"], st["base"] = {}, {}, {}
            pl.clear(ov)
            return
        if ov == 1 and pc == 0x8523:                # the opaque column after the figures (hook h_851f)
            a = _de(r)
            for n in range(9):
                b = a + 36 * n
                for d in (st["col"], st["img"], st["base"]):
                    d.pop(b, None)
            pl.column(a)
            return
        k = STORES.get((ov, pc))
        if k is None:
            return
        a, mk, im = k[1](r, m)
        old, new = m[a], r[0]
        orm = pc == 0x8C20 and m[0x8C1F] == 0xB1
        want = (old & mk) | im | (old if orm else 0)
        c["stores"] += 1
        if new != want:
            note("formula!", "%s at %04X: %02X -> %02X, formula %02X" % (k[0], pc, old, new, want))
        src = sources(ov, pc, r, m)
        dm = di = 0
        for j, s in enumerate(src):
            if s is None:
                dm |= 0x80 >> j
            else:
                dm |= (0x80 >> j) if m[s[2]] & (0x80 >> s[3]) else 0
                di |= (0x80 >> j) if m[s[0]] & (0x80 >> s[1]) else 0
        if (dm, di) != (mk, im):
            note("decode!", "%s at %04X: decoded mask %02X image %02X, store %02X %02X" % (k[0], pc, dm, di, mk, im))
        if a not in st["col"]:
            st["base"][a], st["col"][a], st["img"][a] = old, [None] * 8, [None] * 8
        role = st["kind"]
        vr = role
        cl, ig = st["col"][a], st["img"][a]
        for j, s in enumerate(src):
            if s is None:
                continue
            bit = 0x80 >> j
            ink = bool(im & bit)
            if (ink if orm else not mk & bit):
                rl = role_for(cd.rl, ov, s[0], vr)
                if (ov, s[0]) not in cd.rl:
                    c["pixels_without_a_key"] += 1
                    if c["pixels_without_a_key"] < 4:
                        ex.append("no key: %s at %04X, source %04X bit %d (mask %04X), kind %s" % (
                            k[0], pc, s[0], s[1], s[2], role))
                cl[j] = PALETTE[pixel_colour(cd.cmap, rl, ov, s[0], s[1], ink)]
                ig[j] = ink

    def check(ov, m):
        import numpy as np
        g = GEND[ov] - 0xE000
        touched = set(st["col"])
        for k in range(NPL):
            arr = np.frombuffer(bytes(pl.planes[k][g:0x1D00]), dtype=np.uint8)
            touched.update(int(o) + 0xE000 + g for o in np.nonzero(arr != 0xFF)[0])
        for a in touched:
            cl = st["col"].get(a, [None] * 8)
            own = img = 0
            for j in range(8):
                s, opaque = pl.state(a, j)
                got = cd.colour(ov, s)
                if opaque != (got is not None):
                    note("opacity!", "copy %04X pixel %d: state %d, opacity plane %s" % (a, j, s, opaque))
                if got != cl[j]:
                    note("wrong_pixels!", "copy %04X pixel %d: planes %s (state %d), model %s" % (
                        a, j, got, s, cl[j]))
                if cl[j] is not None:
                    own |= 0x80 >> j
                    img |= (0x80 >> j) if st["img"][a][j] else 0
                    c["figure_pixels"] += 1
            if a in st["col"]:
                comp = (st["base"][a] & ~own) | img
                c["figure_bytes"] += 1
                if m[a] != comp:
                    note("composition!", "copy %04X: game %02X, model %02X" % (a, m[a], comp))

    pcs = {pc for _, pc in STORES} | set(COPIES) | {0x8523} | {pc for _, pc in DRAWS} | {0x6876}
    frames, err = rzx.trace(str(rzx_path), pcs, hit, stop=stop)
    c["frames"] = frames
    if pl.stuck:
        c["plane_runs_without_return!"] += pl.stuck
    if err:
        c["desync!"] += 1
        ex.append(err)
    return (c, ex, {}) if collect else (c, ex)


HOOK_PASS = {"h_82f9_p": (0, 0x82F9), "h_7bf9_p": (0, 0x7BF9), "h_8ba6_p": (1, 0x8BA6), "h_84ed_p": (2, 0x84ED),
             "h_8659_p": (2, 0x8659), "h_7a6a_p": (2, 0x7A6A)}
PLANE_DUMP = ((0x45C0, 0x5D00), (0x65C0, 0x7D00), (0x85C0, 0x9D00), (0xA5C0, 0xBD00), (0xC5C0, 0xDD00), (0xE5C0, 0xFD00),
              (0xFE40, 0xFEA8), (0x1700, 0x1720))     # at cp_m: P0-P4 at slots 2-6, the buffer, the hook state
PO_DUMP = ((0xE5C0, 0xFD00),)                       # at cp_o: PO at slot 7
V_OVL, V_PGS = 0x1718, (0xFE6F, 0xFE7C, 0xFE7D)     # asm: the copy's section (hook work page), a draw's pages


def _dumps(ranges):
    return "".join("  dump_mem 0x%04X %d\n" % (a, min(4096, end - a)) for lo, end in ranges for a in range(lo, end, 4096))


def expected_pages(ov, pc, m, mode):
    """(V_PG0, V_PG5, V_PG6) the hook must choose for a draw (asm col_), from memory at its pass point (the saved
    inputs at 0xFE88, the game stack) and overlay 1's draw mode before the hook switched it."""
    r = [0] * 32
    r[0], r[12] = m[0xFE93], (m[0xFE60] | m[0xFE61] << 8) + 12
    if (ov, pc) == (0, 0x82F9):
        return RELPG + NPL * page_variant(0, pc, r, m), 0, 0
    if (ov, pc) in ((0, 0x7BF9), (2, 0x7A6A)):
        return RELPG, 0, 0
    if ov == 1:
        return (RELPG if r[0] == 0x22 else 0), 0, OV1PG + (NPL if mode == 0xB1 else 0)
    return (RELPG if r[0] == 0x12 else 0), OV25PG, OV26PG


def jnext_pictures(nex, work, start, frames, keys=(), card=None, cd=None):
    """Run a build in headless JNext. At every copy dump the five planes and the buffer and compare the next frame's
    picture: the ULA playfield equals the buffer, every plane state is one of the section's colours, and the
    sprite layer is exactly the planes' states in their colours (palette entries checked against the colour data
    too). At every draw the pages the hook chose equal the ones its inputs call for. cd = the build's ColourData.
    -> Counter (failure keys end in '!')."""
    import re
    from collections import Counter
    from . import jnext
    syms = {k: int(v, 16) for k, v in load_profile()["hooks"]["syms"].items()}
    work = os.path.abspath(work)
    os.makedirs(work, exist_ok=True)
    s = jnext.Script(jnext.start_frame(nex))
    s.start_line(nex)
    for f, k, h in keys:
        s.hold(f, [k], h)
    s.rule('on execute %d do\n  log "PLANES F=${FRAME}"\n%send\n' % (syms["cp_m"], _dumps(PLANE_DUMP)))
    s.rule('on execute %d do\n  log "OPACITY F=${FRAME}"\n%send\n' % (syms["cp_o"], _dumps(PO_DUMP)))
    for a in (0x8183, 0x8AD3, 0x893C):
        s.rule('on execute %d do\n  log "SHOWN F=${FRAME}"\nend\n' % a)
    s.rule('on execute %d do\n  log "MODE"\n%send\n' % (syms["h_8ba6"], _dumps(((0x8C1F, 0x8C20),))))
    state = _dumps(((0xFE40, 0xFEA8), (0xFF00, 0x10000), (0x5F9C, 0x5F9D), (0x7048, 0x7050)))
    for name in HOOK_PASS:
        s.rule('on execute %d do\n  log "DRAW %s"\n%send\n' % (syms[name], name, state))
    for f in range(start, start + frames):
        s.at(f, '  save_snapshot "%s/f%06d.jns"\n' % (work, f))
    s.exit_at(start + frames)
    c = Counter()
    if jnext.run_all([(nex, s.text(), work, start + frames, jnext.card(card), os.path.join(work, "home"))]) != [0]:
        c["jnext_run!"] += 1
        return c
    line_re = re.compile(r"\] (?:0x)?([\da-fA-F]{4}): ((?:[\da-fA-F]{2}(?: |$))+)")
    ev_re = re.compile(r"\] (PLANES|SHOWN|OPACITY) F=(\d+)|\] DRAW (\w+)|\] (MODE)")
    ups, draws, cur, mode = [], [], None, None
    for line in open(os.path.join(work, "run.log")):
        m = ev_re.search(line)
        if m:
            if m.group(3):
                cur = {"draw": m.group(3), "mem": bytearray(65536), "mode": mode}
                draws.append(cur)
            elif m.group(4):
                cur = {"mem": bytearray(65536), "modeline": True}
            elif m.group(1) == "PLANES":
                cur = {"mem": bytearray(65536)}
            elif m.group(1) == "OPACITY":
                if cur is not None and "draw" not in cur:
                    cur["po"] = True                # the dump that follows goes to the PO copy
                    cur["pomem"] = bytearray(65536)
            elif cur is not None and "draw" not in cur and "modeline" not in cur:
                cur["shown"] = int(m.group(2))
                ups.append(cur)
                cur = None
            continue
        m = line_re.search(line)
        if m and cur is not None:
            a = int(m.group(1), 16)
            b = bytes.fromhex(m.group(2).replace(" ", ""))
            cur["pomem" if cur.get("po") else "mem"][a:a + len(b)] = b
            if "modeline" in cur:
                mode = cur["mem"][0x8C1F]
    for d in draws:
        mm = d["mem"]
        ov, pc = HOOK_PASS[d["draw"]]
        if mm[0x704B] != ov:
            c["draw_overlay!"] += 1
            continue
        c["draws"] += 1
        want = expected_pages(ov, pc, mm, d["mode"])
        if tuple(mm[a] for a in V_PGS) != want:
            c["draw_pages!"] += 1
        c["draws variant %d" % ((want[0] - RELPG) // NPL if ov == 0 and want[0] else (want[2] - OV1PG) // NPL if ov == 1 else 0)] += 1
    off = jnext.start_frame(nex)
    for u in ups:
        p = "%s/f%06d.jns" % (work, u["shown"] - off)
        if not os.path.exists(p):
            continue
        fr, m = jnext.Frame(p), u["mem"]
        ov = m[V_OVL]
        buf, end = m[0xFE70] | m[0xFE71] << 8, m[0xFE72] | m[0xFE73] << 8
        rows, a = {}, buf
        for _ in range(200):
            dst = m[a] | m[a + 1] << 8
            if dst < 0x5800:
                rows[(dst >> 8 & 7) | (dst >> 2 & 0x38) | (dst >> 5 & 0xC0)] = a + 2
            a += 36
            if m[a - 2] | m[a - 1] << 8 == end:
                break
        exp, bad_ula = {}, 0
        for y, ra in rows.items():
            for bx in range(32):
                ba = ra + bx
                pb = [m[ba - 0xA000 + 0x2000 * k] for k in range(5)]
                po = u["pomem"][ba] if "pomem" in u else 0xFF
                for j in range(8):
                    bit = 0x80 >> j
                    st = plane_state(pb, bit)
                    if (st == TRANSPARENT) != bool(po & bit):
                        c["opacity!"] += 1
                    if st == TRANSPARENT:
                        continue
                    col = cd.colour(ov, st)
                    if col is None or col == -1:
                        c["unknown_states!"] += 1
                        continue
                    exp[(bx * 8 + j, y)] = fr.spal[16 * (2 * ov + (st >> 4)) + (st & 15)]
                sa = ((y & 0xC0) << 5) | ((y & 7) << 8) | ((y & 0x38) << 2) | bx
                bad_ula += fr.ula[sa] != m[ba]
        lay = fr.layer()
        c["pictures"] += 1
        c["figure_pixels"] += len(exp)
        c["wrong_sprite_pixels!"] += sum(1 for k in exp if lay.get(k) != exp[k]) + sum(1 for k in lay if k not in exp)
        if bad_ula:
            c["pictures_with_later_screen_writes"] += 1     # the squad panel or a message drawn after the copy
        n = len(fr.sprites())
        c["most_sprites"] = max(c["most_sprites"], n)
        c["sprites"] += n
        for st, col in cd.states[ov].items():
            if fr.spal[16 * (2 * ov + (st >> 4)) + (st & 15)] != jnext.rgb333(col << 1 | (1 if col & 3 else 0)):
                c["palette!"] += 1
    c["updates"] = len(ups)
    return c


# (name, ((pok bank, address, value, original), ...)). Bank 8: the jungle code in place (banks 5 and 2); banks 6 and
# 3 at 0xC000 + (address - 0x7100): the tunnel / bunker and final overlays where the target stores them. Each
# option joins the same effect in every section that has it (games/platoon.md "Trainers").
TRAINERS = (
    ('Infinite ammo', ((8, 31011, 60, 183), (8, 31012, 119, 200), (6, 51374, 58, 205), (3, 51209, 182, 53))),
    ('Infinite grenades', ((8, 31143, 182, 53),)),
    ('Infinite hits', ((8, 31287, 182, 52), (6, 50842, 182, 52), (6, 51950, 182, 52), (6, 54211, 182, 52))),
    ('Infinite morale', ((8, 33166, 0, 237), (6, 49605, 0, 237), (6, 50170, 0, 237), (6, 55776, 0, 43))),
    ('Infinite time', ((3, 49688, 0, 1),)),
    ('Barnes falls in one hit', ((3, 49217, 1, 5),)),
    ('Five-minute airstrike', ((3, 49227, 5, 2),)),
)


def trainer_pok(source=None):
    """The checked 128K trainers (games/platoon.md "Trainers"), as an NXC POK with original bytes."""
    if source is not None:
        snap = z80tonex.Z80Snapshot(str(source))
        for name, pokes in TRAINERS:
            for bank, addr, _, old in pokes:
                b, off = ({0x4000: 5, 0x8000: 2}[addr & 0xC000], addr & 0x3FFF) if bank == 8 else (bank, addr - 0xC000)
                if snap.banks[b][off] != old:
                    raise ValueError("unexpected trainer byte for %s at bank %d %04X" % (name, b, off))
    lines = []
    for name, pokes in TRAINERS:
        lines.append("N" + name)
        for i, (bank, addr, new, old) in enumerate(pokes):
            lines.append("%s %d %d %d %d" % ("Z" if i == len(pokes) - 1 else "M", bank, addr, new, old))
    return "\n".join(lines + ["Y", ""])


def _loading(nex_bytes, screen):
    data = bytearray(nex_bytes)
    data[10] = 2
    data[512:512] = screen
    return bytes(data)


def auto(a, z80, name, out, say):
    from . import nextboot, runchecks
    src, dest = Path(z80), Path(out)
    say("Engine    : Platoon 1.1, masked figures as hardware sprites in the painted colours over the original screen")
    for label, native, filename in (("Plain", True, name + ".nex"), ("Sprites", False, name + "_sprites.nex")):
        path = dest / filename
        patch, (snap, tail, body, _) = build(src, path, native)
        for nexload in (False, True):
            faults = nextboot.check(str(path), str(src), patch, (tail, tail + len(body)), nexload=nexload)
            if faults:
                say("Boot      : FAILED %s %s" % (filename, faults[:3]))
                return False
        say("%-10s: %s  %s  boot OK" % (label, filename, md5(path)))
    sprites = (dest / (name + "_sprites.nex")).read_bytes()
    enhanced, info = recolour(sprites, _load_map(build_colours_path(ENHANCED_PATH)))
    (dest / (name + "_enhanced.nex")).write_bytes(enhanced)
    say("Enhanced  : %s_enhanced.nex  %s  (the sprite build recoloured: banks %s; colours a section %s)" % (
        name, hashlib.md5(enhanced).hexdigest(), info['banks changed'], info['colours per section']))
    scr = src.parent / "loading.scr"
    if scr.is_file():
        # The original tape's picture (games/platoon.md "Target, loading and boot"), shown while patching.
        screen = scr.read_bytes()
        if hashlib.md5(screen).hexdigest() != LOADING_MD5:
            raise ValueError("Platoon loading screen differs")
        for tag, data in (("sprites", sprites), ("enhanced", enhanced)):
            ld = _loading(data, screen)
            (dest / ("%s_%s_loading.nex" % (name, tag))).write_bytes(ld)
            say("Loading   : %s_%s_loading.nex  %s" % (name, tag, hashlib.md5(ld).hexdigest()))
    if not getattr(a, "pok", None):
        p = dest / (name + "_trainers.pok")
        p.write_text(trainer_pok(src))
        a.pok = str(p)
    if not getattr(a, "publisher", None):
        a.publisher = "Ocean Software, 1988"
    if not getattr(a, "title", None):
        a.title = "Platoon"
    if not getattr(a, "target_file", None):
        a.target_file = "Platoon (1988)(Ocean)[128K].z80"
    ok = True
    for look, path in (("default", build_colours_path()), ("enhanced", build_colours_path(ENHANCED_PATH))):
        patch = PlatoonPatch(colours=_load_map(path))
        patch.apply(z80tonex.Z80Snapshot(str(src)))
        for rec in a.rzx or []:
            counts, examples = verify(patch, rec, a.quick)
            failures = sum(v for k, v in counts.items() if k.endswith("!"))
            runchecks.measured(runchecks.RUN, "split_%s_%s" % (Path(rec).stem, look), counts["copies"], failures,
                               why=str(dict(counts)))
            say("Verify    : %s %s %s: %s" % (Path(rec).name, look, "PASSED" if not failures else "FAILED", dict(counts)))
            if failures:
                say("            %s" % examples)
                ok = False
    if a.rzx and os.environ.get("NEXCLASH_JNEXT_CARD"):
        cases = unit_tests({"out": dest, "name": name, "source": str(src)}, quick=a.quick)
        failures = sum(v for k, v in cases.items() if k.endswith("!"))
        runchecks.measured(runchecks.RUN, "jnext_pictures", cases["pictures"], failures, why=str(dict(cases)))
        say("Unit      : %s %s" % ("PASSED" if not failures else "FAILED", dict(cases)))
        ok = ok and not failures
    say("Result    : %s" % ("PASSED" if ok else "FAILED"))
    return ok


START_KEYS = ((300, "0", 10), (400, "space", 10), (500, "0", 10), (700, "K:FIRE", 10), (1000, "K:RIGHT", 100),
              (1200, "K:FIRE", 20), (1300, "K:LEFT", 100))


def guards(source):
    """Each checked byte changed in turn: the build must refuse every one. -> (refused, missed)."""
    checked = SITES + tuple((ov, a, o, None) for ov, a, o in EXITS + BASES) + ((1, 0x8C1F, "B1", None),)
    ok = bad = 0
    for ov, a, old, _ in checked:
        for i in range(len(bytes.fromhex(old))):
            snap = z80tonex.Z80Snapshot(source)
            bank, off = _locate(snap, ov, a + i)
            raw = bytearray(snap.banks[bank])
            raw[off] ^= 0xFF
            snap.banks[bank] = bytes(raw)
            try:
                PlatoonPatch(native=True).check(snap)
                bad += 1
            except ValueError:
                ok += 1
    return ok, bad


def neg_body_black(cmap, source):
    """Negative control map: every image (ink) pixel black again, as 1.0's sheet drew the bodies."""
    snap = z80tonex.Z80Snapshot(source)
    cd = ColourData(snap, cmap)
    out = {k: [v[0], v[1], list(v[2])] + list(v[3:4]) for k, v in cmap.items()}
    for (ov, a), kinds in cd.rl.items():
        ink = cd.byte(ov, a)
        for kd in kinds:
            if kd == 'Bunker attacker':
                continue
            e = out.setdefault(key(kd, ov, a), [0, kd, [0] * 8])
            for b in range(8):
                if ink & 0x80 >> b:
                    e[2][b] = 1
    return out


def neg_hole_opaque(patch):
    """Negative control: one mask hole of the squad soldier's first graphic made opaque in the jungle's colour
    pages (a set mask bit with opaque pixels left and right of it in its row). -> (patch, hole address)."""
    cd = patch.cd
    pairs = [p for x in cd.geo if x[0] == 0 and 'Squad soldier' in x[2] for p in x[3]]
    for a, mk in pairs:
        mv = cd.byte(0, mk)
        for b in range(1, 7):
            if mv & (0x80 >> b) and not mv & (0x80 >> (b - 1)) and not mv & (0x80 >> (b + 1)):
                bit = 0x80 >> b
                for v in range(3):
                    for k in range(NPL):
                        pg, o = RELPG + NPL * v + k, mk - 0xCD52
                        bank = pg // 2
                        data = bytearray(patch.extra_banks[bank])
                        data[(pg & 1) * 8192 + o] &= ~bit & 255
                        patch.extra_banks[bank] = bytes(data)
                return patch, (mk, b)
    raise ValueError('no mask hole found')


def unit_tests(states, quick=None):
    """The built NEX in JNext (jungle play from the start), every checked byte's guard, and the negative controls:
    the bodies black again and a mask hole made opaque (host replay against the model: wrong pixels), and a build
    whose four-pixel table is broken (JNext: wrong sprite pixels)."""
    import tempfile
    from collections import Counter
    out, name = Path(states["out"]), states["name"]
    src = states["source"]
    c = Counter()
    snap = z80tonex.Z80Snapshot(src)
    good = PlatoonPatch()
    good.apply(snap)
    c.update(jnext_pictures(str(out / (name + "_sprites.nex")), str(out / "jnext_pictures"), 1000, 300, START_KEYS,
                            cd=good.cd))
    ok, bad = guards(src)
    c["guards"] += ok
    c["guard_missed!"] += bad
    rzx = Path(src).parent / "platoon.rzx"
    n = min(quick or 3000, 3000)
    real = good.cmap
    neg = PlatoonPatch(colours=neg_body_black(real, src))
    neg.apply(z80tonex.Z80Snapshot(src))
    neg.cd.cmap = real                              # the model keeps the real map: the pages paint bodies black
    nc, _ = verify(neg, rzx, n)
    c["negative_body_black_wrong_pixels"] = nc["wrong_pixels!"]
    if not nc["wrong_pixels!"]:
        c["negative_control_passed!"] += 1
    hp = PlatoonPatch()
    hp.apply(z80tonex.Z80Snapshot(src))
    hp, where = neg_hole_opaque(hp)
    hc, _ = verify(hp, rzx, n)
    c["negative_hole_wrong_pixels"] = hc["wrong_pixels!"]
    if not hc["wrong_pixels!"]:
        c["negative_control_passed!"] += 1
    with tempfile.TemporaryDirectory(prefix="platoon-neg-") as tmp:
        bp, _ = build(src, Path(tmp) / "neg.nex")
        data = bytearray((Path(tmp) / "neg.nex").read_bytes())
        from .recolour import nex_offsets
        o = nex_offsets(data)[HPG // 2] + (HPG & 1) * 8192
        data[o:o + 0x100] = bytes(reversed(data[o:o + 0x100]))  # T01's first half reversed
        (Path(tmp) / "neg.nex").write_bytes(bytes(data))
        jn = jnext_pictures(str(Path(tmp) / "neg.nex"), str(Path(tmp) / "pic"), 1000, 200, START_KEYS, cd=bp.cd)
    c["negative_table_wrong_pixels"] = jn["wrong_sprite_pixels!"]
    if not jn["wrong_sprite_pixels!"]:
        c["negative_control_passed!"] += 1
    return c
