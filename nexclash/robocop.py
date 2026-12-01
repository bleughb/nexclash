"""RoboCop (Ocean, 1988, 128K): every figure part, shot and the hostage scenes' crosshair as 4-bit hardware sprites.

Facts, design and results: games/robocop.md. Hooks: asm/robocop_hooks.asm (profile docs/profiles/robocop.json;
after an edit `python tools/asm2profile.py robocop`). The plots run as the game's own code into a scratch page at
MMU slot 7, so the back buffer the blit copies holds only the scenery; the parts logged on the way become sprites
at the blit.

    python -m nexclash.robocop build GAME.z80 -o OUT.nex        the sprite build (and OUT_plain.nex)
    python -m nexclash.robocop verify START.z80 RZX [--stop N]   the differential test
"""
import collections
import json
import os

from . import enginekit
from .hooklib import CMP_R

RECORD = 'robocop'
CMP = CMP_R
_HERE = os.path.dirname(os.path.abspath(__file__))

HPG, SCRPG, SPG, GPG7, ALT_PAGE = 26, 27, 10, 1, 24
ROM_LO = 0x2000                  # tables 0x2000-0x24FF, code from 0x2500 (the game never reads the ROM)
CODE_ORG = 0x2500
TAIL_ADDR = 0x8300               # 0x82F0-0x83FE: never read or written over the whole recording (scan)
TAIL_END = 0x83F0                # keep 0x83FF / 0x8400 (the IM 2 vector the Next's bus 0xFF reads)
H_BASE = 0x4000                  # page H at slot 2 while a hook runs

# site -> (original bytes, None = a byte the game rewrites, symbol). Bank sites: (bank, offset).
SITES = {
    0x8B52: ('7a9623', 'e_ls'),
    0x8D58: ('7a9623', 'e_lm'),
    0x8C0C: ('f3ed739f8c', 'e_pe'),
    0x8E25: ('f3ed739f8c', 'e_pm'),
    0x8C9E: ('31....', 'e_px'),          # LD SP,nn: nn written by 0x8C0C / 0x8E25 (both hooked)
    0x9AF2: ('f3ed73789b', 'e_be'),
    0x9B41: ('c141cb38', 'e_sh'),
    0x9B77: ('31....', 'e_bx'),          # LD SP,nn: nn written by 0x9AF2 (hooked)
    0x94B1: ('f3212f40', 'e_cm'),
    0x857D: ('21a194', 'e_cx1'),
    0x61EF: ('3acd9c', 'e_cx2'),
    0x61E0: ('21ffef', 'e_h1'),
    0x6501: ('2100f0', 'e_h2'),
    0x620B: ('210040', 'e_h3'),
    0x62E7: ('0e001601', 'e_h4'),
    0x720E: ('0110c7', 'e_xv'),          # level code (hostage scenes): also its copies below
    0x7222: ('3a4672', 'e_xh'),
}
# the hostage scenes' code is copied to 0x7200 from these banks at a level change (bank, offset of 0x7200)
LEVEL_COPIES = ((4, 0x18E8), (7, 0x35E8))   # banks 4 and 7 never change in play (bank 0 0xE300 held a loading leftover)
LEVEL_SITES = (0x720E, 0x7222)

# palette (RRRGGGBB, the master palette): 16 slices of 16; a figure's sprites take its kind's slice: 1 ink (black),
# 2 body, 3 skin (the head rows of an upper part). Slice 1 the crosshair (2 = the play area's paper, set at run
# time), slice 2 the shots.
INK_C, SKIN_C, SHOT_C = 0x00, 0xF6, 0xFC
PALX, PALS = 1, 2
SLICES = {3: ('RoboCop: steel blue-grey', 0x97), 4: ('leather brown', 0x88), 5: ('denim blue', 0x2A), 6: ('red', 0xC4),
          7: ('green', 0x34), 8: ('purple', 0x86), 9: ('orange', 0xEC), 10: ('khaki', 0x91), 11: ('dark grey', 0x49),
          12: ('light dress', 0xFA), 13: ('pink', 0xCA), 14: ('light grey', 0xB6), 15: ('olive', 0x90)}
# enemy object type (IY+10) -> (palette slice, head rows coloured as skin in the upper part). The proposal.
TYPES = {0: (4, 8), 1: (5, 8), 2: (6, 8), 3: (7, 8), 4: (8, 8), 5: (9, 8), 6: (10, 8), 7: (11, 8), 8: (13, 8),
         9: (5, 8), 10: (4, 8), 11: (6, 8), 18: (7, 8), 19: (8, 8), 23: (9, 8), 255: (10, 8),
         12: (11, 0), 14: (11, 0), 15: (11, 0), 20: (11, 0),
         16: (12, 8), 17: (12, 8), 21: (12, 8), 22: (12, 8), 254: (12, 8)}
DEFAULT_TYPE = (14, 0)
PLAYER = (3, 0)
LEVEL_SLICE = 11
# The painting (docs/COLOURS.md; games/robocop.md "Painting"): one palette for every painted figure, sprite palette
# slice 0 = [-, ink, skin, the slices' colours 3-15], so a pixel left unpainted keeps its kind's colour by index.
# Painted images: per (level, graphic) in pages the game never maps; the commit merges them (asm imgfind / pbp). One
# painting per graphic (the enemy types share most graphics); a pixel left unpainted keeps the kind's own colour.
DIRPG, IMG_PAGE0 = 28, 29                       # the image directory page, the first image page
DIR_N = 1024
COLOURS = os.path.join(_HERE, '..', 'docs', 'profiles', 'robocop_colours.json')
IMAGES = os.path.join(_HERE, '..', 'docs', 'profiles', 'robocop_images.json')
NOTE = 'RoboCop painting: palette slice 0 indices (1 ink, 2 skin, 3-15 the kinds\' colours) per graphics byte pair'


def paint_palette(slices=None):
    """The painting's 16 colours (RRRGGGBB): 0 unused, 1 ink, 2 skin, 3-15 the slices' colours."""
    sl = dict((k, v[1]) for k, v in SLICES.items())
    sl.update(slices or {})
    return [0, INK_C, SKIN_C] + [sl[k] for k in range(3, 16)]


def pair_key(pre, g, a):
    """The colour-map key of the graphics byte pair at a in graphic g: shared by every level whose graphic at g has
    the same bytes (pre ''), else 'L<the first such level>:'."""
    return '%sG%04X:%04X' % (pre, g, a)


def load_images(path=IMAGES):
    """The image list (docs/profiles/robocop_images.json): [[level, graphic, rows, width, key prefix, md5]]."""
    if not os.path.exists(path):
        return []
    return [tuple(e) for e in json.load(open(path))['images']]


def images_md5(imgs=None):
    import hashlib
    imgs = load_images() if imgs is None else imgs
    return hashlib.md5(json.dumps([list(e) for e in imgs]).encode()).hexdigest()


def load_colours(path=None):
    from . import coloursheet as cs
    from .recolour import build_colours_path
    return cs.load(path or build_colours_path(COLOURS))


def image_slots(imgs):
    """{(prefix, graphic): (page, offset)}: a fixed place for every image the list can paint (a recolour rewrites
    bytes in place), and the number of pages."""
    slots, page, off = {}, IMG_PAGE0, 0
    for lv, g, B, W, pre, md5 in sorted(imgs, key=lambda e: (e[4], e[1], e[0])):
        k = (pre, g)
        if k in slots:
            continue
        n = 4 * B * W
        if off + n > 8192:
            page, off = page + 1, 0
        slots[k] = (page, off)
        off += n
    return slots, page - IMG_PAGE0 + 1


def dir_index(lv, g):
    return ((g & 0xFF) ^ lv) | ((g >> 8) & 3) << 8


def colour_pages(cmap, imgs=None):
    """Colour map -> ({page: 8192 bytes} directory + image pages, painted images): every image with a painted pixel
    gets a directory entry (asm imgfind); image bytes = 4 a pair, 2 pixels a byte, palette slice 0 indices, 0 =
    the kind's own colour."""
    imgs = load_images() if imgs is None else imgs
    slots, npg = image_slots(imgs)
    pages = {DIRPG: bytearray(b'\xff' * 8192)}
    for k in range(npg):
        pages[IMG_PAGE0 + k] = bytearray(8192)
    painted, ents = {}, []
    for lv, g, B, W, pre, md5 in imgs:
        pg, off = slots[(pre, g)]
        b = bytearray(4 * B * W)
        for i in range(B * W):
            e = cmap.get(pair_key(pre, g, g + 2 + 2 * i))
            if e:
                nib = e[2]
                if any(n > 15 for n in nib):
                    raise ValueError('a colour beyond the 16 of the painting palette at %s' % pair_key(pre, g, g + 2 + 2 * i))
                b[4 * i:4 * i + 4] = bytes(nib[2 * j] << 4 | nib[2 * j + 1] for j in range(4))
        if any(b):
            pages[pg][off:off + len(b)] = b
            painted[(lv, g)] = bytes(b)
            ents.append((lv, g, pg, off))
    if len(ents) > DIR_N // 2:
        raise ValueError('%d painted images: the directory holds %d' % (len(ents), DIR_N // 2))
    d = pages[DIRPG]
    for lv, g, pg, off in ents:
        i = dir_index(lv, g)
        while d[8 * i] != 0xFF:
            i = (i + 1) % DIR_N
        d[8 * i:8 * i + 8] = bytes([lv, g & 0xFF, g >> 8, 0, pg, off & 0xFF, off >> 8, 0])
    return {k: bytes(v) for k, v in pages.items()}, painted
ZX = [0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0x00, 0x03, 0xE0, 0xE3, 0x1C, 0x1F, 0xFC, 0xFF]


def load_profile():
    return enginekit.load_profile(RECORD)


def is_robocop(snap):
    try:
        return enginekit.signature_matches(snap, load_profile(), '128K')
    except FileNotFoundError:
        return False


def syms():
    return {k: int(v, 16) for k, v in load_profile()['hooks']['syms'].items()}


def tables():
    """TN0 TN1 TS0 TS1 (256 each, index = mask nibble << 4 | data nibble; TN0 / TS0 = pixels 0-1 of the four, TN1 /
    TS1 = pixels 2-3): 1 ink (data bit set), 2 body (mask and data clear; 3 in the TS tables: skin), 0 transparent."""
    out = bytearray()
    for body in (2, 3):
        t = [bytearray(256), bytearray(256)]
        for idx in range(256):
            m, d = idx >> 4, idx & 15
            px = [1 if d & (8 >> b) else (body if not m & (8 >> b) else 0) for b in range(4)]
            t[0][idx], t[1][idx] = px[0] << 4 | px[1], px[2] << 4 | px[3]
        out += t[0] + t[1]
    return bytes(out)


def cross_patterns():
    v = bytearray(128)
    for r in range(16):
        v[r * 8 + 1], v[r * 8 + 2] = 0x21, 0x20          # pixels 2, 3, 4: paper, ink, paper
    h = bytearray(128)
    h[0:8], h[8:16], h[16:24] = b'\x22' * 8, b'\x11' * 8, b'\x22' * 8
    return bytes(v + h)


def palette(slices=None):
    """256 bytes: 16 slices of 16 (entries 1-3 used); slice 0 the painting's palette."""
    sl = dict((k, v[1]) for k, v in SLICES.items())
    sl.update(slices or {})
    p = bytearray(256)
    p[0:16] = bytes(paint_palette(slices))
    p[16 + 1], p[16 + 2] = 0x00, 0xFF                  # crosshair: ink, paper (set at run time)
    p[32 + 1] = p[32 + 2] = SHOT_C
    for s, c in sl.items():
        p[16 * s + 1], p[16 * s + 2], p[16 * s + 3] = INK_C, c, SKIN_C
    return bytes(p)


H_IDENT = 0xC0                          # page H: the image list's MD5 (16 bytes; the build's colour identity)


def hook_page(types=None, painted=False):
    """Page H (0x4000 at slot 2 while a hook runs): variables, logs, the attribute table, the colour tables."""
    types = TYPES if types is None else types
    h = bytearray(8192)
    h[0xB0] = int(bool(painted))            # V_NIMG
    h[H_IDENT:H_IDENT + 16] = bytes.fromhex(images_md5())
    h[0x18], h[0x19], h[0x1A] = PLAYER[0], PLAYER[1], LEVEL_SLICE
    h[0x12] = 0x5A                          # V_RND seed
    for t in range(256):
        s_, hr = types.get(t, DEFAULT_TYPE)
        h[0x600 + t], h[0x700 + t] = s_, hr
    h[0x800:0x810] = bytes(ZX)
    h[0xA00:0xC00] = b'\xff' * 512         # KEYS: no pattern cached
    h[0xC00:0xC80] = b'\x80' * 128         # STAMP: far from the first updates
    return bytes(h)


class RobocopPatch:
    name = 'RoboCop figures, shots and crosshair -> hardware sprites (alt ROM image 0, page 26 at slot 2, scratch 27 at slot 7)'

    def __init__(self, prof=None, types=None, colours=None, cmap=None, imgs=None):
        self.prof = prof or load_profile()
        self.cmap = load_colours() if cmap is None else cmap
        self.cpages, self.painted = colour_pages(self.cmap, imgs)
        h = self.prof['hooks']
        self.rom_code = bytes.fromhex(h['rom'])
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        if CODE_ORG + len(self.rom_code) != self.syms['rom_end']:
            raise ValueError('hook code length differs from the profile symbols')
        self.stub_extra = bytes.fromhex(h['setup']) + palette(colours)
        self.slices = colours
        self.setup_call = 0xD000
        self.hook_page_data = b''
        self.uses_printer_buffer = False
        self.keep_printer_buffer = True    # the font lives at 0x5B00 (glyph printer 0x9B90): NEXLOAD would leave its own bytes
        self.tail_addr = TAIL_ADDR
        self.max_tail = TAIL_END - TAIL_ADDR
        self.regblock = self.syms['rom_end']
        if self.regblock + 20 > 0x3D00:
            raise ValueError('hooks reach 0x3D00')
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (ROM_LO, self.regblock + 20)
        self.altrom0 = (ROM_LO, self.regblock + 20)
        pg = bytearray(8192)
        pg[0:0x400] = tables()
        pg[0x400:0x500] = cross_patterns()
        pg[CODE_ORG - 0x2000:CODE_ORG - 0x2000 + len(self.rom_code)] = self.rom_code
        self.page = pg
        self.hpage = bytearray(hook_page(types, self.painted))
        self.sites = []
        for a, (old, sym) in SITES.items():
            n = len(old) // 2
            new = b'\xC3' + self.syms[sym].to_bytes(2, 'little') + b'\x00' * (n - 3)
            self.sites.append((a, old, new))
        self._banks()

    def _banks(self):
        self.extra_banks = {12: bytes(self.page) + bytes(8192), 13: bytes(self.hpage) + bytes(8192)}
        for pg in range(DIRPG, max(self.cpages) + 1, 2):        # the directory and image pages, in banks
            self.extra_banks[pg // 2] = self.cpages.get(pg, bytes(8192)) + self.cpages.get(pg + 1, bytes(8192))

    @staticmethod
    def matches(cur, old):
        return len(cur) * 2 == len(old) and all(old[2 * i:2 * i + 2] == '..' or int(old[2 * i:2 * i + 2], 16) == b
                                                for i, b in enumerate(cur))

    def bank_sites(self):
        """(bank, offset, original, new) for every site byte run, the level copies included."""
        out = []
        for a, old, new in self.sites:
            if a < 0x8000:
                out.append((5, a - 0x4000, old, new))
            elif a < 0xC000:
                out.append((2, a - 0x8000, old, new))
            else:
                out.append((0, a - 0xC000, old, new))
            if a in LEVEL_SITES:
                for b, off in LEVEL_COPIES:
                    out.append((b, off + a - 0x7200, old, new))
        return out

    def check(self, banks):
        """Sites whose bytes differ. The hostage scenes' level code at 0x7200 (bank 5) is there only in the levels
        that use it: elsewhere its copies in banks 4, 7 and 0 carry the hooks in when the game copies it."""
        bad = []
        for b, o, old, new in self.bank_sites():
            cur = bytes(banks[b][o:o + len(new)])
            if not self.matches(cur, old) and not (b == 5 and o + 0x4000 in LEVEL_SITES):
                bad.append((b, o, cur.hex(), old))
        return bad

    def apply(self, snap):
        if not snap.is128 or snap.port7ffd & 0x17 != 0:
            raise ValueError('RoboCop patch expects the 128K snapshot with bank 0 and ROM 0 (7FFD 0)')
        banks = {b: bytearray(snap.banks[b]) for b in range(8)}
        bad = self.check(banks)
        if bad:
            raise ValueError('unexpected code at the patch sites: %s' % bad[:4])
        for b, o, old, new in self.bank_sites():
            if self.matches(bytes(banks[b][o:o + len(new)]), old):
                banks[b][o:o + len(new)] = new
        from . import z80tonex as zt
        regs = zt.build_tail(snap, 0x8000, self.slot1, True)[3]
        self.page[self.regblock - 0x2000:self.regblock - 0x2000 + len(regs)] = regs
        self._banks()
        for b in range(8):
            snap.banks[b] = bytes(banks[b])


def build(z80, out, quiet=True, types=None, colours=None, cmap=None):
    """The sprite build of z80 -> out (.nex, DivMMC automap off at the start), painted with cmap (default: the
    record's colour map, docs/profiles/robocop_colours.json). -> (patch, tail address)."""
    from . import z80tonex as zt
    p = RobocopPatch(types=types, colours=colours, cmap=cmap)
    snap, tail_addr, tail, _ = zt.convert(z80, out, patch=p, quiet=quiet)
    if tail_addr + len(tail) > TAIL_END:
        raise ValueError('tail reaches 0x%04X' % (tail_addr + len(tail)))
    nex = zt.automap_off(open(out, 'rb').read())
    open(out, 'wb').write(nex)
    return p, (tail_addr, tail_addr + len(tail))


def build_plain(z80, out):
    from . import z80tonex as zt
    snap, tail_addr, tail, _ = zt.convert(z80, out, tail_req=TAIL_ADDR, quiet=True, keep_printer_buffer=True)
    nex = zt.automap_off(open(out, 'rb').read())
    open(out, 'wb').write(nex)
    return tail_addr, tail_addr + len(tail)


def boot_check(nex, z80, patch=None, tail=None):
    """Boot the NEX in the Next model to the snapshot PC: registers, banks = the (patched) snapshot's, RAM view,
    MMU, paging (7FFD 0: ROM 0, bank 0), $8C, the alt ROM images' hook bytes, sprites on."""
    import copy
    from . import nextboot, z80tonex as zt
    s = zt.Z80Snapshot(z80)
    if patch is not None:
        patch = copy.deepcopy(patch)
        patch.apply(s)
    st = nextboot.boot(nex, s.pc)
    R, mem = st['R'], st['mem']
    bad = [b for b in st['bad'] if not (patch is not None and b[0] == 'read of ROM 0')]
    w = lambda h, l: R[h] * 256 + R[l]
    got = [w(2, 3), w(4, 5), w(6, 7), w(0, 1), w(8, 9), w(10, 11), w(18, 19), w(20, 21), w(22, 23),
           w(16, 17), R[12], R[14], R[27], R[26]]
    exp = [s.bc, s.de, s.hl, s.a * 256 + s.f, s.ix, s.iy, s.bc_, s.de_, s.hl_, s.a_ * 256 + s.f_,
           s.sp, s.i, s.im, s.iff1]
    bad += [('register', i, g, e) for i, (g, e) in enumerate(zip(got, exp)) if g != e]
    banks, _, _ = nextboot.load_nex(nex)
    for b in range(8):
        if bytes(banks[b]) != bytes(s.banks[b]):
            bad.append(('NEX bank differs from the (patched) snapshot', b))
    top = s.port7ffd & 7
    ram = s.banks[5] + s.banks[2] + s.banks[top]
    t0, t1 = tail if tail else (TAIL_ADDR, TAIL_END)
    diffs = [a for a in range(0x4000, 0x10000) if mem[a] != ram[a - 0x4000] and not t0 <= a < t1]
    if diffs:
        bad.append(('RAM differs', len(diffs), diffs[:6]))
    if st['p7ffd'] != s.port7ffd or st['p1ffd'] != 0:
        bad.append(('paging', hex(st['p7ffd']), hex(st['p1ffd'])))
    if st['mmu'] != [0xFF, 0xFF, 10, 11, 4, 5, 2 * top, 2 * top + 1]:
        bad.append(('MMU', st['mmu']))
    st2 = nextboot.boot(nex, s.pc, nexload=True)       # as NEXLOAD loads it: the printer buffer (the font) put back
    d2 = [a for a in range(0x5B00, 0x5C00) if st2['mem'][a] != ram[a - 0x4000]]
    if d2:
        bad.append(('NEXLOAD: printer buffer differs', len(d2), [hex(a) for a in d2[:4]]))
    if patch is not None:
        lo, hi = patch.altrom
        if bytes(st['alt'][0][lo:hi]) != bytes(patch.page[lo - 0x2000:hi - 0x2000]):
            bad.append(('alt image 0 hook bytes differ',))
        if st['nr'].get(0x8C) != 0x80:
            bad.append(('$8C', st['nr'].get(0x8C)))
        if (0x15, 0x01) not in st['nrlog']:
            bad.append(('sprites not enabled',))
    return bad


# ---------------------------------------------------------------------------------------------------------------
# Differential verification. The recording replays with every figure and shot plot writing a scratch copy of the
# buffer (the patched game's buffer: scenery only; the removal experiment keeps the replay in step). At every
# hook site the original and the patched code run from the same state to the same return point: registers (R
# included), every visible byte but the sites; plots also: the scratch page gets exactly the original's buffer
# writes and the buffer none. At every blit the sprite layer the commit leaves is compared pixel by pixel (clip
# window) with the figures the original drew since the last blit: each part's truth from the original plotter run
# on a 0x00 and a 0xFF buffer (ink, body, transparent), in plot order, then the shots, then the crosshair.
# ---------------------------------------------------------------------------------------------------------------

import numpy as np

BUF = 0xF000
PLOT_SITES = (0x8C0C, 0x8E25)
SHOTS_SITE = 0x9AF2
LOG_SITES = {0x8B52: 0x8B55, 0x8D58: 0x8D5B}
COMMIT = 0x94B1
HIDE_STOP = {0x61E0: 0x61E3, 0x6501: 0x6504, 0x620B: 0x620E, 0x62E7: 0x62EB}
CROSS_STOP = {0x720E: 0x7211, 0x7222: 0x7225}
CX_STOP = {0x857D: 0x8580, 0x61EF: 0x61F2}   # the blit's return: the pace wait and the speed back
CROSS_END = 0x7242
DEAD_STOPS = {0x84F7}             # the dead probe runs on through the music call and into the blit (E = A there)
CLIPX, CLIPY = (8, 224), (8, 136)
PACE_LINES = (4021 + 15) // 16
REG_NAMES = 'A F B C D E H L IXh IXl IYh IYl SPl SPh I R ^A ^F ^B ^C ^D ^E ^H ^L PC T IFF IM'.split()


def rom0():
    from . import z80tonex as zt
    return zt.rom128_0()


def flat(banks, o7ffd, rom):
    m = bytearray(65536)
    m[0:0x4000] = rom
    m[0x4000:0x8000] = banks[5]
    m[0x8000:0xC000] = banks[2]
    m[0xC000:0x10000] = banks[o7ffd & 7]
    return m


class NM(object):
    """The Next for one hook run: z80n NEXTREG, MMU slots 2 and 7 swapped into the flat memory, sprite ports,
    the sprite palette. Persistent parts (pages, patterns, attributes, palette) live in `state`."""

    def __init__(self, sim, state):
        from .hooklib import NextModel
        self.sim, self.st, self.mem = sim, state, sim.memory
        self.slot = {2: SPG, 7: GPG7 if state['o7'] & 7 == 0 else 2 * (state['o7'] & 7) + 1}
        self.nm = NextModel(sim, state.get('speed', 0))
        if state.get('line') == 'end':                  # the window's start line + its target + 2: no wait
            h = state['pages'][HPG]
            self.nm.real = float(((h[0x40] | h[0x41] << 8) + PACE_LINES + 2) % 311 * 228)
            self.nm.t_line, self.nm.lines = 228, 311
        self.nm.pattern = state['pattern']
        self.nm.attrs = state['attrs']
        self.inner = self.nm.nextreg
        from . import z80n
        z80n.install(sim, self.nextreg)
        self.shown4 = {(a[3] & 63) * 2 + ((a[4] >> 6) & 1) for a in state['attrs'] if a[3] & 0x80}
        self.into_shown = 0
        wp = self.nm.write_port

        sel = [None]

        def write_port(regs, port, value, *x):
            if port == 0x303B:                # selects a pattern (or, for 0x57, a sprite): checked at its first byte
                sel[0] = (value & 63) * 2 + (value >> 7 & 1)
            elif port & 255 == 0x5B and sel[0] is not None:
                if sel[0] in self.shown4:
                    self.into_shown += 1      # the 128-byte pattern a sprite shows now (4-bit: half a slot)
                sel[0] = None
            return wp(regs, port, value, *x)
        self.nm.write_port = write_port
        sim.set_tracer(self.nm)

    def nextreg(self, reg, v):
        if reg in (0x52, 0x57):
            s, base = reg - 0x50, (reg - 0x50) * 0x2000
            cur = self.slot[s]
            if v != cur:
                pages = self.st['pages']
                pages[cur] = bytearray(self.mem[base:base + 0x2000])
                if v not in pages:
                    raise ValueError('MMU slot %d -> page %d: not modelled' % (s, v))
                self.mem[base:base + 0x2000] = pages[v]
                self.slot[s] = v
        elif reg == 0x40:
            self.st['pidx'] = v
        elif reg == 0x41:
            self.st['palette'][(self.st.get('palsel', 0x20) & 0x40 and 256 or 0) + self.st['pidx']] = v
            if not self.st.get('palsel', 0x20) & 0x80:
                self.st['pidx'] = (self.st['pidx'] + 1) & 255
        elif reg == 0x43:
            self.st['palsel'] = v
        self.inner(reg, v)


def _sim(mem, regs, slot='p'):
    """A pooled simulator on a copy of mem: slot 'o' original, 'p' patched, 'c' probes and truth runs."""
    from skoolkit.simulator import Simulator
    from . import simpool
    sim = simpool.machine(Simulator, mem, None, slot, copy=True)
    sim.registers[:] = regs
    return sim


def run_to(sim, stop, limit=3000000):
    """Run until stop(R) is true (checked before each instruction). -> instructions run."""
    R, m, ops = sim.registers, sim.memory, sim.opcodes
    n = 0
    while not stop(R):
        ops[m[R[24]]]()
        n += 1
        if n > limit:
            raise RuntimeError('no stop after %d instructions (PC %04X)' % (limit, R[24]))
    return n


def _ret_stop(regs, mem):
    sp = regs[12] + 256 * regs[13]
    ret = mem[sp] | mem[(sp + 1) & 0xFFFF] << 8
    sp2 = (sp + 2) & 0xFFFF
    return lambda R: R[24] == ret and (R[12] | R[13] << 8) == sp2


def _site_ranges(patch, o7ffd):
    """CPU address ranges of every site byte visible with this paging."""
    out = []
    for a, old, new in patch.sites:
        if a < 0xC000 or o7ffd & 7 == 0:
            out.append((a, a + len(new)))
    if o7ffd & 7 in (0, 4, 7):
        for b, off in LEVEL_COPIES:
            if b == o7ffd & 7:
                for a in LEVEL_SITES:
                    o = off + a - 0x7200 + 0xC000
                    out.append((o, o + 3))
    return out


def _mask(ranges):
    m = np.ones(65536, bool)
    for lo, hi in ranges:
        m[lo:hi] = False
    return m


def buf_pixels(buf):
    """4096 buffer bytes -> 128 x 256 bit image (line, x) of the buffer's columns 0-31."""
    a = np.frombuffer(bytes(buf), np.uint8).reshape(16, 8, 32)       # [line & 15][band][col]
    a = a.transpose(1, 0, 2).reshape(128, 32)
    return np.unpackbits(a, axis=1)


def truth(b0, b1):
    """Two plot results (on 0x00 and 0xFF) -> (ink, opaque) 128 x 256 bool images."""
    p0, p1 = buf_pixels(b0), buf_pixels(b1)
    return p0.astype(bool), (p0 | (1 - p1)).astype(bool)


def sprite_layer(state):
    """The sprite layer in the clip window: 192 x 256 int image of colours (RRRGGGBB through the sprite palette),
    -1 transparent."""
    img = np.full((192, 256), -1, np.int16)
    pat, pal = state['pattern'], state['palette']
    for n, a in enumerate(state['attrs']):
        if not a[3] & 0x80:
            continue
        x = a[0] + ((a[2] & 1) << 8) - 32
        five = a[3] & 0x40
        y = a[1] + (((a[4] & 1) << 8) if five else 0) - 32
        if not five or not a[4] & 0x80 or a[2] & 0x0E or a[4] & 0x3E:
            raise ValueError('sprite %d: attributes %s not the 4-bit plain form the hooks write' % (n, a))
        base = (a[3] & 63) * 256 + ((a[4] >> 6) & 1) * 128
        off = (a[2] >> 4) << 4
        px = np.frombuffer(bytes(pat[base:base + 128]), np.uint8)
        nib = np.empty(256, np.int16)
        nib[0::2], nib[1::2] = px >> 4, px & 15
        nib = nib.reshape(16, 16)
        for r in range(16):
            yy = y + r
            if not CLIPY[0] <= yy < CLIPY[1]:
                continue
            for c in range(16):
                xx = x + c
                v = int(nib[r, c])
                if v and CLIPX[0] <= xx < CLIPX[1]:
                    img[yy, xx] = pal.get(off | v, 0)
    return img


def expected_layer(parts, shots, cross, paper=0xFF):
    """The figures the original drew, in the design's colours: -1 transparent; loose = dissolving pixels (opaque
    must match, the colour is any of the figure's: the static is the hook's own)."""
    img = np.full((192, 256), -1, np.int16)
    loose = np.zeros((192, 256), bool)
    for p in parts:
        ink, opq, top, hr = p['ink'], p['opq'], p['top'], p['skin']
        body = SLICES[p['slice']][1]
        paint = p.get('paint') or {}
        ys, xs = np.nonzero(opq)
        for y, x in zip(ys, xs):
            c = paint.get((int(y), int(x)))
            img[y + 8, x] = c if c is not None else (INK_C if ink[y, x] else (SKIN_C if hr and 0 <= y - top < hr else body))
            loose[y + 8, x] = p['diss']
    for sh in shots:
        ys, xs = np.nonzero(sh['opq'])
        for y, x in zip(ys, xs):
            img[y + 8, x] = SHOT_C
            loose[y + 8, x] = False
    if cross is not None:
        ys, xs = np.nonzero(cross['opq'])
        for y, x in zip(ys, xs):
            img[y + 8, x] = INK_C if cross['ink'][y, x] else paper
            loose[y + 8, x] = False
    win = np.zeros((192, 256), bool)
    win[CLIPY[0]:CLIPY[1], CLIPX[0]:CLIPX[1]] = True
    for p in parts:
        if p.get('box'):
            y0, y1, x0, x1 = p['box']
            win[max(0, y0 + 8):max(0, y1 + 8), max(0, x0):max(0, x1)] = False
    return np.where(win, img, -1), loose


def part_kind(ret, iy_type):
    """(palette slice, head rows) the proposal gives a part: by its caller, enemies by their type (IY+10)."""
    if ret in (0x891E, 0x8928, 0x8513):
        return PLAYER[0], (PLAYER[1] if ret == 0x891E else 0)
    if ret in (0x876A, 0x8784):
        s_, hr = TYPES.get(iy_type, DEFAULT_TYPE)
        return s_, (hr if ret == 0x876A else 0)
    return LEVEL_SLICE, 0


class Verifier(object):
    def __init__(self, patch, collect=0):
        self.p = patch
        self.rom = rom0()
        alt = bytearray(self.rom)
        lo, hi = patch.altrom0
        alt[lo:hi] = patch.page[lo - 0x2000:hi - 0x2000]
        self.alt = bytes(alt)
        self.c = collections.Counter()
        self.ex = collections.defaultdict(list)
        pages = {HPG: bytearray(patch.hpage), SCRPG: bytearray(8192)}
        pages.update((k, bytearray(v)) for k, v in patch.cpages.items())
        self.state = {'pages': pages,
                      'pattern': bytearray(16384), 'attrs': [[0] * 5 for _ in range(128)],
                      'palette': {}, 'pidx': 0, 'o7': 0}
        # the setup's palette (stub) as the build writes it
        for i, v in enumerate(patch.stub_extra[-256:]):
            self.state['palette'][i] = v
        self.parts, self.shots, self.cross = [], [], None
        self.cmp_pend = None
        self.pending = {}
        self.collect = collect
        self.states = []

    def bad(self, key, ex):
        self.c[key] += 1
        if len(self.ex[key]) < 5:
            self.ex[key].append(ex)

    def patched_banks(self, banks):
        out = [bytearray(b) for b in banks]
        for b, o, old, new in self.p.bank_sites():
            if self.p.matches(bytes(out[b][o:o + len(new)]), old):
                out[b][o:o + len(new)] = new
        return out

    def run_pair(self, pc, regs, banks, o7, stop, original_buf=None):
        """-> (original sim, patched sim, patched NM). original_buf: replace bank 0 0xF000-0xFFFF in both first."""
        self.probe_banks = (banks, o7)
        om = flat(banks, o7, self.rom)
        if original_buf is not None:
            om[BUF:BUF + 4096] = original_buf
        osim = _sim(om, regs, 'o')
        so = stop
        run_to(osim, so)
        o_mem = bytes(osim.memory)
        o_regs = list(osim.registers)
        pm = flat(self.patched_banks(banks), o7, self.alt)
        self.state['o7'] = o7
        psim = _sim(pm, regs)
        nm = NM(psim, self.state)
        run_to(psim, so)
        return o_mem, o_regs, psim, nm

    def dead_probe(self, o_mem, o_regs, p_regs, idx, limit=6000):
        """The original's continuation from its return state (128K paging: the music call pages bank 3), once as it
        is and once with the registers idx as the patched run left them: equal after `limit` instructions (or at
        the frame's HALT) = the values are dead."""
        from skoolkit.pagingtracer import Memory
        from skoolkit.simulator import Simulator
        banks, o7 = self.probe_banks
        out = []
        for regs in (o_regs, [p_regs[i] if i in idx else v for i, v in enumerate(o_regs)]):
            bk = [bytearray(b) for b in banks]
            bk[5][:] = o_mem[0x4000:0x8000]
            bk[2][:] = o_mem[0x8000:0xC000]
            bk[o7 & 7][:] = o_mem[0xC000:0x10000]
            mem = Memory(bk, o7)
            sim = Simulator(mem, {})
            sim.registers[:] = regs

            class Tr(object):
                def read_port(self, r, port):
                    return 0xFF

                def write_port(self, r, port, value, *x):
                    if port & 0x8002 == 0:
                        mem.out7ffd(value)
            sim.set_tracer(Tr())
            R, ops = sim.registers, sim.opcodes
            for n in range(limit):
                if R[24] in DEAD_STOPS:
                    break
                ops[mem[R[24]]]()
            out.append((list(R[:24]), [bytes(b) for b in bk], mem.o7ffd))
        return out[0] == out[1]

    def compare(self, site, o_mem, o_regs, psim, nm, skip=(), dead=()):
        R = psim.registers
        diffs = [REG_NAMES[i] for i in CMP if R[i] != o_regs[i]]
        dd = [i for i in CMP if R[i] != o_regs[i] and i in dead]
        if dd and len(dd) == len(diffs):
            if self.dead_probe(o_mem, o_regs, list(R), set(dd)):
                self.c['plot exit: %s differ, dead (probe)' % '/'.join(REG_NAMES[i] for i in dd)] += 1
                diffs = []
        if diffs:
            rd = (o_regs[15] - R[15]) & 0x7F if 'R' in diffs else None
            self.bad('registers differ at %04X!' % site, (diffs, rd))
        if nm.slot != {2: SPG, 7: (GPG7 if self.state['o7'] & 7 == 0 else 2 * (self.state['o7'] & 7) + 1)}:
            self.bad('MMU not restored at %04X!' % site, dict(nm.slot))
        pm = np.frombuffer(bytes(psim.memory), np.uint8)
        om = np.frombuffer(o_mem, np.uint8)
        mask = _mask(_site_ranges(self.p, self.state['o7']) + list(skip))
        mask[0:0x4000] = False
        d = np.nonzero((pm != om) & mask)[0]
        if len(d):
            self.bad('memory differs at %04X!' % site, [hex(int(a)) for a in d[:6]])
        # keep the pages the hooks left mapped out
        self.state['pages'][HPG] = self.state['pages'][HPG]

    def event(self, pc, sim, frame):
        regs = list(sim.registers)
        mem = sim.memory
        banks = [bytes(b) for b in mem.banks]
        o7 = mem.o7ffd
        self.c['events'] += 1
        if pc in LOG_SITES:
            sp = regs[12] | regs[13] << 8
            ret = mem[sp] | mem[sp + 1] << 8
            iy = regs[10] << 8 | regs[11]
            self.pending['part'] = (ret, mem[(iy + 10) & 0xFFFF], regs[4], regs[5], regs[6] << 8 | regs[7],
                                    int(pc == 0x8D58))
            stop = LOG_SITES[pc]
            o_mem, o_regs, psim, nm = self.run_pair(pc, regs, banks, o7, lambda R: R[24] == stop)
            self.compare(pc, o_mem, o_regs, psim, nm)
            self.c['log hooks'] += 1
        elif pc in PLOT_SITES or pc == SHOTS_SITE:
            self.plot_event(pc, regs, banks, o7, frame)
        elif pc == COMMIT:
            self.commit_event(pc, regs, banks, o7, frame)
        elif pc in HIDE_STOP:
            stop = HIDE_STOP[pc]
            o_mem, o_regs, psim, nm = self.run_pair(pc, regs, banks, o7, lambda R: R[24] == stop)
            self.compare(pc, o_mem, o_regs, psim, nm)
            self.parts, self.shots, self.cross = [], [], None
            if any(a[3] & 0x80 for a in self.state['attrs']):
                self.bad('sprite shown after a hide hook!', (hex(pc), frame))
            self.c['hide hooks'] += 1
        elif pc in CX_STOP:
            stop = CX_STOP[pc]
            self.state['line'] = 'end'                  # the wait sees its target already reached (time: JNext pace)
            o_mem, o_regs, psim, nm = self.run_pair(pc, regs, banks, o7, lambda R: R[24] == stop)
            self.state.pop('line', None)
            self.compare(pc, o_mem, o_regs, psim, nm)
            want = self.state.pop('speed_in', self.state.get('speed', 0))
            if nm.nm.nr[7] & 3 != want:
                self.bad('speed not given back at the blit return!', (hex(pc), frame, nm.nm.nr[7]))
            self.state['speed'] = nm.nm.nr[7] & 3
            self.c['blit returns'] += 1
            if nm.into_shown:
                self.bad('upload into a shown pattern!', frame)
            if self.cmp_pend is not None:
                self.layer_check()
        elif pc in CROSS_STOP:
            old = SITES[pc][0]
            if mem[pc] != int(old[:2], 16) or mem[pc + 1] != int(old[2:4], 16):
                return                              # other level code at this address
            stop = CROSS_STOP[pc]
            o_mem, o_regs, psim, nm = self.run_pair(pc, regs, banks, o7, lambda R: R[24] == stop)
            self.compare(pc, o_mem, o_regs, psim, nm)
            if pc == 0x720E:
                self.cross_truth(regs, banks, o7)
            self.c['crosshair hooks'] += 1

    def plot_event(self, pc, regs, banks, o7, frame):
        if o7 & 7:
            self.bad('plot with bank %d at 0xC000!' % (o7 & 7), frame)
            return
        buf = banks[0][0x3000:0x4000]
        om = flat(banks, o7, self.rom)
        stop = _ret_stop(regs, om)
        o_mem, o_regs, psim, nm = self.run_pair(pc, regs, banks, o7, stop)
        # scratch: start as the buffer, so its result must equal the original's buffer
        self.compare(pc, o_mem, o_regs, psim, nm, skip=[(BUF, 0x10000)], dead=(0, 1))
        pbuf = bytes(psim.memory[BUF:BUF + 4096])
        if pbuf != bytes(buf):
            self.bad('the plot wrote the buffer!', (hex(pc), frame))
        # the scratch's content before this plot is the previous plot's: rerun the check on equal starts
        t = {}
        for fill in (0x00, 0xFF):
            m = flat(banks, o7, self.rom)
            m[BUF:BUF + 4096] = bytes([fill]) * 4096
            s = _sim(m, regs, 'c')
            run_to(s, stop)
            t[fill] = bytes(s.memory[BUF:BUF + 4096])
        ink, opq = truth(t[0x00], t[0xFF])
        if pc == SHOTS_SITE:
            self.shots_truth(t)
            self.c['shot plots'] += 1
            return
        ret, ty, d, e, hl, cy = self.pending.pop('part', (None, 0, 0, 0, 0, 0))
        if ret is None:
            self.bad('plot without its log event!', frame)
            return
        slice_, hr = part_kind(ret, ty)
        m = om
        yoff = m[hl]
        top = (d - yoff) & 0xFF
        top = top - 256 if top >= 128 else top
        if top < 0:
            top = top & ~1
        diss = (m[0x8C21] == 0xAD) if not cy else (m[0x8E3C] == 0x02 and m[0x8E3D] == 0x8D)
        g = m[hl + 2] | m[hl + 3] << 8
        w = m[g + 1]
        x0 = ((e - m[hl + 1] + 1) if not cy else (e + m[hl + 1] + 1 - (w - 1))) & 0xFF    # 8-bit, as the hooks
        x0 = x0 - 256 if x0 >= 128 else x0
        box = None
        if diss and (x0 < 1 or x0 + w - 1 > 27):
            # the dissolving variant (0x8CAD / 0x8D02) skips no graphic bytes per row when clipped at a side (C = 4
            # x the hidden columns on the left): the game's silhouette there is cut from the wrong bytes. The sprite
            # shows the figure's own silhouette; its box is left out of the comparison (games/robocop.md).
            ncl = max(0, 1 - x0)              # hidden columns on the left: the game then writes 4 x ncl bytes a row
            box = [top, top + m[g], x0 * 8, max((x0 + w) * 8, (1 + 4 * ncl) * 8)]
            ys, xs = np.nonzero(opq)          # and wherever the game's own draw went
            if len(xs):
                box = [min(box[0], int(ys.min())), max(box[1], int(ys.max()) + 1),
                       min(box[2], int(xs.min())), max(box[3], int(xs.max()) + 1)]
            box = tuple(box)
            self.c['dissolving part clipped at a side: box not compared (game bug)'] += 1
        paint = None
        img = None if diss else self.p.painted.get((m[0x9CCD], g))
        if img is not None:                   # painted: each opaque pixel's nibble, 0 = the kind's own colour
            paint, pal, B = {}, paint_palette(self.p.slices), m[g]
            ys, xs = np.nonzero(opq)
            for y, x in zip(ys, xs):
                r, cpos = int(y) - top, int(x) - x0 * 8
                kc, b = cpos >> 3, cpos & 7
                if cy:
                    kc, b = w - 1 - kc, 7 - b
                if not (0 <= r < B and 0 <= kc < w):
                    self.bad('painted pixel outside its graphic!', (frame, hex(g)))
                    continue
                i = r * w + (kc if r % 2 == 0 else w - 1 - kc)
                v = img[4 * i + b // 2]
                n = v >> 4 if b % 2 == 0 else v & 15
                if n:                         # a clear pixel stays clear (opq: drawn pixels only)
                    paint[(int(y), int(x))] = pal[n]
            self.c['painted plots'] += 1
        self.parts.append({'ink': ink, 'opq': opq, 'slice': slice_, 'skin': hr, 'top': top, 'diss': diss, 'box': box,
                           'kind': (ret, ty), 'paint': paint})
        self.c['figure plots'] += 1
        if diss:
            self.c['dissolving plots'] += 1

    def shots_truth(self, t):
        ink, opq = truth(t[0x00], t[0xFF])
        if opq.any():
            self.shots.append({'ink': ink, 'opq': opq})

    def cross_truth(self, regs, banks, o7):
        t = {}
        for fill in (0x00, 0xFF):
            m = flat(banks, o7, self.rom)
            m[BUF:BUF + 4096] = bytes([fill]) * 4096
            s = _sim(m, regs, 'c')
            run_to(s, lambda R: R[24] == CROSS_END)
            t[fill] = bytes(s.memory[BUF:BUF + 4096])
        p0, p1 = buf_pixels(t[0x00]), buf_pixels(t[0xFF])
        forced = (p0 == p1)
        self.cross = {'ink': (p0 == 1) & forced, 'opq': forced}

    def commit_event(self, pc, regs, banks, o7, frame):
        if len(self.states) < self.collect and self.parts and frame % 7 == 0:
            self.states.append({'regs': list(regs), 'banks': [bytes(b) for b in banks], 'o7': o7, 'frame': frame,
                                'parts': list(self.parts), 'shots': list(self.shots), 'cross': self.cross,
                                'hpage': bytes(self.state['pages'][HPG])})
        om = flat(banks, o7, self.rom)
        stop = _ret_stop(regs, om)
        self.state['speed_in'] = self.state.get('speed', 0)
        o_mem, o_regs, psim, nm = self.run_pair(pc, regs, banks, o7, stop)
        self.compare(pc, o_mem, o_regs, psim, nm)
        self.state['speed'] = nm.nm.nr[7] & 3          # 28 MHz until the blit returns (e_cx)
        if nm.into_shown:
            self.bad('upload into a shown pattern!', frame)
        at = banks[5][0x1821]
        paper = ZX[((at >> 3) & 7) | (8 if at & 0x40 else 0)]
        exp, loose = expected_layer(self.parts, self.shots, self.cross, paper)
        self.cmp_pend = (exp, loose, [p for p in self.parts if p.get('box')], frame)   # compared at the blit's return
        self.parts, self.shots, self.cross = [], [], None
        self.pending.pop('part', None)

    def layer_check(self):
        """The sprite layer after the attribute burst (the blit's return) against the figures of the last commit."""
        exp, loose, boxed, frame = self.cmp_pend
        self.cmp_pend = None
        got = sprite_layer(self.state)
        for p in boxed:
            y0, y1, x0, x1 = p['box']
            got[max(0, y0 + 8):max(0, y1 + 8), max(0, x0):max(0, x1)] = -1
        got = np.where((np.arange(256)[None, :] >= CLIPX[0]) & (np.arange(256)[None, :] < CLIPX[1]) &
                       (np.arange(192)[:, None] >= CLIPY[0]) & (np.arange(192)[:, None] < CLIPY[1]), got, -1)
        diff = (exp != got) & ~(loose & (exp >= 0) & (got >= 0))
        n = int(diff.sum())
        self.c['commits'] += 1
        self.c['sprite pixels compared'] += int((exp >= 0).sum())
        if n:
            ys, xs = np.nonzero(diff)
            self.bad('sprite layer differs from the figures!', (frame, n, [(int(y), int(x), int(exp[y, x]), int(got[y, x])) for y, x in zip(ys[:4], xs[:4])]))
        self.c['sprites shown (max)'] = max(self.c['sprites shown (max)'], sum(1 for a in self.state['attrs'] if a[3] & 0x80))



def verify(patch, rzx_path, stop=None, collect=0, progress=None, start=0):
    """The differential test over a recording (module docstring above). -> (Counter, examples, states):
    states = up to `collect` machine states at commits (unit cases). start: events from that frame on (debugging)."""
    from . import rzx
    v = Verifier(patch, collect)
    fr = [0]
    saved = [None]
    sites = set(LOG_SITES) | {COMMIT, SHOTS_SITE} | set(PLOT_SITES) | set(HIDE_STOP) | set(CROSS_STOP) | set(CX_STOP)
    exits = {0x8C9E, 0x9B77}

    def on_pc(pc, sim):
        m = sim.memory
        if pc in sites and fr[0] >= start:
            v.event(pc, sim, fr[0])
        if pc in PLOT_SITES or pc == SHOTS_SITE:
            saved[0] = bytes(m.banks[0][0x3000:0x4000])
        elif pc in exits and saved[0] is not None:
            m.banks[0][0x3000:0x4000] = saved[0]          # the patched game's buffer: the plot went to the scratch
            saved[0] = None

    def on_end(sim):
        fr[0] += 1
        if progress and fr[0] % 1000 == 0:
            progress(fr[0], v.c)
    n, err = rzx.trace(rzx_path, sites | exits, on_pc, stop=stop, on_frame_end=on_end)
    v.c['frames'] = n
    if err:
        v.c['desync!'] += 1
        v.ex['desync!'].append(err)
    if not v.c['commits'] or not v.c['figure plots']:
        v.c['nothing verified (no commit or no plot reached)!'] += 1
    return v.c, v.ex, v.states


# ---------------------------------------------------------------------------------------------------------------
# Unit cases (paths the recording does not reach) and negative controls
# ---------------------------------------------------------------------------------------------------------------

V_NP, V_NB, V_XF, V_XC, V_XY, V_DB, V_DROP = 0x04, 0x05, 0x06, 0x07, 0x08, 0x10, 0x17
MAXP, MAXS = 24, 128             # the asm's part log size and sprite count


def _start_banks(z80):
    """The 128K banks of the snapshot the run builds from (its level code holds the hostage scenes' crosshair)."""
    from skoolkit.snapshot import Snapshot
    ram = bytes(Snapshot.get(z80).ram(-1))
    return [ram[k * 0x4000:(k + 1) * 0x4000] for k in range(8)]


def unit_tests(patch, states, z80):
    """-> Counter; failures end in 'FAIL!'. z80: the snapshot the run builds from."""
    c = collections.Counter()

    def fail(k):
        c[k + ' FAIL!'] += 1
    st = states[0] if states else None
    banks = list(st['banks']) if st else _start_banks(z80)
    o7 = st['o7'] if st else 0
    regs = list(st['regs']) if st else [0] * 28
    # U1 the part log full: nothing logged, the game's three instructions as the original
    v = Verifier(patch)
    v.state['pages'][HPG][V_NP] = MAXP
    before = bytes(v.state['pages'][HPG])
    r = list(regs)
    r[6], r[7], r[24] = 0x9C, 0xCE, 0x8B52
    o_mem, o_regs, psim, nm = v.run_pair(0x8B52, r, banks, o7, lambda R: R[24] == 0x8B55)
    v.compare(0x8B52, o_mem, o_regs, psim, nm)
    if any(k.endswith('!') for k in v.c) or bytes(v.state['pages'][HPG])[:0x200] != before[:0x200] and \
            v.state['pages'][HPG][V_NP] != MAXP:
        fail('log full')
    c['log full'] += 1
    # U2 pattern and sprite budget: 24 parts of the biggest graphic, commit: at most 64 patterns, the rest dropped
    if st:
        v = Verifier(patch)
        h = v.state['pages'][HPG]
        # a record of the recording's largest part: from the commit state's own log (first entry, repeated)
        h[:] = st['hpage']
        if h[V_NP]:
            e = bytes(h[0x100:0x108])
            for k in range(MAXP):
                h[0x100 + 8 * k:0x108 + 8 * k] = e
            h[V_NP] = MAXP
            r = list(st['regs'])
            om = flat(st['banks'], o7, v.rom)
            o_mem, o_regs, psim, nm = v.run_pair(COMMIT, r, st['banks'], o7, _ret_stop(r, om))
            r2 = list(o_regs)
            r2[24] = 0x857D
            v.state['line'] = 'end'
            o_mem, o_regs, psim, nm2 = v.run_pair(0x857D, r2, st['banks'], o7, lambda R: R[24] == 0x8580)
            shown = sum(1 for a in v.state['attrs'] if a[3] & 0x80)
            if shown > MAXS or nm.into_shown or nm2.into_shown:
                fail('pattern budget')
            c['pattern budget (%d sprites shown, %d dropped)' % (shown, v.state['pages'][HPG][V_DROP])] += 1
    # U3 every hide hook with every sprite shown (and the commit's own count saying so)
    for site, stop in HIDE_STOP.items():
        v = Verifier(patch)
        for a in v.state['attrs']:
            a[:] = [100, 100, 0, 0xC0, 0x80]
        v.state['pages'][HPG][V_DB + 1] = 128
        r = list(regs)
        r[24] = site
        b2 = [bytearray(b) for b in banks]
        o_mem, o_regs, psim, nm = v.run_pair(site, r, b2, o7, lambda R, s=stop: R[24] == s)
        if any(a[3] & 0x80 for a in v.state['attrs']):
            fail('hide %04X' % site)
        c['hide hooks with every sprite shown'] += 1
    # U4 the commit at each CPU speed: 28 MHz through the blit, the speed it found given back at the blit's return
    if st:
        for speed in (0, 1, 2, 3):
            v = Verifier(patch)
            v.state['pages'][HPG][:] = st['hpage']
            v.state['speed'] = speed
            r = list(st['regs'])
            om = flat(st['banks'], o7, v.rom)
            o_mem, o_regs, psim, nm = v.run_pair(COMMIT, r, st['banks'], o7, _ret_stop(r, om))
            v.state['speed'] = nm.nm.nr[7] & 3
            r2 = list(o_regs)
            r2[24] = 0x857D
            v.state['line'] = 'end'
            o_mem, o_regs, psim, nm2 = v.run_pair(0x857D, r2, st['banks'], o7, lambda R: R[24] == 0x8580)
            if nm.nm.nr[7] & 3 != 3 or nm2.nm.nr[7] & 3 != speed:
                fail('speed %d' % speed)
            c['commit speed kept'] += 1
    # U5 crosshair geometry: columns and rows the hostage scenes may use, against the game's own lines
    sb = _start_banks(z80)
    for col in (1, 2, 13, 26, 27):
        for ycode in range(0, 256, 23):
            v = Verifier(patch)
            b2 = [bytearray(b) for b in sb]
            b2[5][0x3245], b2[5][0x3246] = col, ycode
            r = [0] * 28
            r[6], r[7], r[12], r[13], r[24] = ycode, col, 0x00, 0xA0, 0x720E
            b2 = [bytes(b) for b in b2]
            o_mem, o_regs, psim, nm = v.run_pair(0x720E, r, b2, 0, lambda R: R[24] == CROSS_END)
            v.cross_truth(r, b2, 0)
            r2 = list(r)
            r2[24] = COMMIT
            om = flat(b2, 0, v.rom)
            sp = 0x9FF0
            r2[12], r2[13] = sp & 255, sp >> 8
            v.run_pair(COMMIT, r2, b2, 0, lambda R: R[24] == 0x95C1)
            r3 = list(r2)
            r3[24] = 0x857D
            v.state['line'] = 'end'
            v.run_pair(0x857D, r3, b2, 0, lambda R: R[24] == 0x8580)
            at = b2[5][0x1821]
            exp, loose = expected_layer([], [], v.cross, ZX[((at >> 3) & 7) | (8 if at & 0x40 else 0)])
            got = sprite_layer(v.state)
            if int((exp != got).sum()):
                fail('crosshair col %d y %d' % (col, ycode))
            c['crosshair positions'] += 1
    return c


def _neg(patch, label, start_sym, find, new):
    """A copy of the patch with `find` replaced by `new` in its hook code (from start_sym on)."""
    import copy
    q = copy.deepcopy(patch)
    lo = q.syms[start_sym] - 0x2000
    i = bytes(q.page).find(bytes.fromhex(find), lo)
    if i < 0:
        raise ValueError('negative control %s: bytes %s not found' % (label, find))
    q.page[i:i + len(bytes.fromhex(new))] = bytes.fromhex(new)
    return label, q


def negative_patches(patch=None):
    """Broken builds every check must catch: plots into the buffer, mirror table skipped, R one short, a hide hook
    that leaves sprites shown, faces in the clothes' colour."""
    p = patch or RobocopPatch()
    out = [_neg(p, 'plot not redirected', 'e_pe', 'ed91571b', 'ed915701'),
           _neg(p, 'mirror table skipped', 'e_cm', '2680' + '6a' + '56' + '6b' + '5e', '000000000000'),
           _neg(p, 'R one short at the commit', 'e_cm', 'c6' + '%02x' % 113, 'c6' + '%02x' % 112),
           _neg(p, 'hide hook hides nothing', 'e_h1', 'cd', '00')]
    # the head rows table (Python data) emptied: faces in the clothes' colour
    import copy
    q = copy.deepcopy(p)
    q.hpage[0x700:0x800] = bytes(256)
    q._banks()
    out.append(('faces not skin', q))
    if p.painted:                             # a painted build: the painting left out (V_NIMG 0)
        q = copy.deepcopy(p)
        q.hpage[0xB0] = 0
        q._banks()
        out.append(('painting ignored', q))
    return out


def auto(a, z80, name, out, say):
    import hashlib
    md5 = lambda f: hashlib.md5(open(f, 'rb').read()).hexdigest()
    say('Game      : %s' % name)
    say('Engine    : robocop (figure parts, shots and the crosshair as 4-bit sprites; plots into a scratch page)')
    plain = os.path.join(out, name + '.nex')
    tail = build_plain(z80, plain)
    bad = boot_check(plain, z80, None, tail)
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else bad[:3]))
    spr = os.path.join(out, name + '_sprites.nex')
    patch, tail2 = build(z80, spr)
    bad2 = boot_check(spr, z80, patch, tail2)
    say('Sprites   : %s  %s  boot %s' % (os.path.basename(spr), md5(spr), 'OK' if not bad2 else bad2[:3]))
    ok = not bad and not bad2
    for r in list(a.rzx or []):
        c, ex, states = verify(patch, r, stop=getattr(a, 'quick', None), collect=4)
        fails = {k: n for k, n in c.items() if k.endswith('!')}
        u = unit_tests(patch, states, z80)
        fails.update({k: n for k, n in u.items() if k.endswith('FAIL!')})
        negs = negative_patches(patch)
        missed = []
        for label, q in negs:
            cq = verify(q, r, stop=1500)[0]
            uq = unit_tests(q, states[:1], z80) if label in ('hide hook hides nothing', 'faces not skin') else {}
            if not (any(k.endswith('!') for k in cq) or any(k.endswith('FAIL!') for k in uq)):
                missed.append(label)
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        say('Units     : %s; negative controls: %d of %d caught' % (
            ', '.join('%s %d' % kv for kv in sorted(u.items())), len(negs) - len(missed), len(negs)))
        from . import runchecks
        runchecks.measured(runchecks.RUN, 'verify %s' % os.path.basename(r), c['sprite pixels compared'],
                           sum(n for k, n in c.items() if k.endswith('!')),
                           coverage={'frames': c['frames'], 'commits': c['commits'], 'figure plots': c['figure plots']})
        runchecks.measured(runchecks.RUN, 'unit cases', sum(n for k, n in u.items() if not k.endswith('!')),
                           sum(n for k, n in u.items() if k.endswith('FAIL!')))
        runchecks.measured(runchecks.RUN, 'negative controls', len(negs), len(missed))
        say('Verify    : %s  %d frames, %d figure plots (%d dissolving, %d painted), %d shot plots, %d commits, %d hook '
            'events, %d sprite pixels compared -> %s' % (
                os.path.basename(r), c['frames'], c['figure plots'], c['dissolving plots'], c['painted plots'],
                c['shot plots'], c['commits'], c['events'], c['sprite pixels compared'],
                'IDENTICAL' if not fails else 'FAILED %s' % fails))
        say('            game bug kept: %d dissolving parts clipped at a side, box not compared (games/robocop.md)'
            % c['dissolving part clipped at a side: box not compared (game bug)'])
        for k, e in ex.items():
            say('            %s: %s' % (k, str(e)[:220]))
        ok = ok and not fails
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok


# ---------------------------------------------------------------------------------------------------------------
# Colour sheets (docs/COLOURS.md): every figure part the recording draws, keyed per graphics byte and level
# ---------------------------------------------------------------------------------------------------------------

def kind_name(ret, ty):
    s_, hr = part_kind(ret, ty)
    if ret in (0x891E, 0x8928, 0x8513):
        return 'RoboCop', s_, hr
    if ret in (0x876A, 0x8784):
        return 'type %d' % ty, s_, hr
    return 'level objects', s_, hr


HOSTAGE_LEVELS = {1: 'hostage scene 1 (captor: object type 2 or 0; hostage: type 17)',
                  8: 'final hostage scene (captor: object type 2 or 0; President: type 21)'}


def sheet_part(get, ret, ty, d, e, hl, cy, level, pre):
    """One plot as a coloursheet part: staging = the graphic as stored (rows serpentine undone), key per graphics
    byte pair pair_key(), code 1 ink / 2 body / 0 clear, default = the painting palette's index of today's colour
    (1 ink, 2 skin, the kind's slice for the body). pre(level, graphic) -> the key prefix (image list)."""
    yoff, xoff = get(hl), get(hl + 1)
    g = get(hl + 2) | get(hl + 3) << 8
    B, W = get(g), get(g + 1)
    top = (d - yoff) & 0xFF
    top = top - 256 if top >= 128 else top
    if top < 0:
        top &= ~1
    left = ((e - xoff + 1) if not cy else (e + xoff + 1 - (W - 1))) & 0xFF
    left = left - 256 if left >= 128 else left
    name, s_, hr = kind_name(ret, ty)
    role = ret
    if ret in (0x876A, 0x8784) and level in HOSTAGE_LEVELS:
        name, role = HOSTAGE_LEVELS[level], (ret, ty)     # captor and hostage: one picture, each painted apart
    upper = ret in (0x891E, 0x876A)
    px, ent = [], {}
    p_ = pre(level, g)
    for r in range(B):
        for k in range(W):
            a = g + 2 + 2 * (r * W + k)
            m, dd = get(a), get(a + 1)
            col = k if r % 2 == 0 else W - 1 - k
            key = pair_key(p_, g, a)
            ent[key] = [m << 8 | dd, 'mask, data']
            for b in range(8):
                bit = 0x80 >> b
                code = 1 if dd & bit else (2 if not m & bit else 0)
                dflt = 0 if not code else (1 if code == 1 else (2 if upper and r < hr else s_))
                px.append((col * 8 + b, r, key, b, code, dflt))
    return {'id': '%sG%04X %s' % (p_, g, 'type %d' % ty if name.startswith(('type', 'hostage', 'final')) else name),
            'size': B, 'w': W * 8, 'h': B, 'x': left * 8, 'y': top + 8,
            'mir': cy, 'role': role, 'group': name, 'pixels': px, 'entries': ent}


def _log_part(m, R, pc):
    """At a log site: (ret, type, D, E, record, mirrored, dissolving)."""
    sp = R[12] | R[13] << 8
    ret = m[sp] | m[(sp + 1) & 0xFFFF] << 8
    iy = R[10] << 8 | R[11]
    diss = (m[0x8C21] == 0xAD) if pc == 0x8B52 else (m[0x8E3C] == 0x02)
    return ret, m[(iy + 10) & 0xFFFF], R[4], R[5], R[6] << 8 | R[7], int(pc == 0x8D58), diss


def capture_images(rzx_path, stop=None):
    """The image list: every (level, graphic) the recording draws (not dissolving) with its size and the MD5 of its
    bytes; key prefix '' for a graphic whose bytes are the same in every level that draws it, else 'L<n>:' (the
    first level with those bytes). Graphics bytes stay out of it (docs/COLOURS.md: reference only)."""
    import hashlib
    from . import rzx
    seen = {}

    def on_pc(pc, sim):
        m = sim.memory
        ret, ty, d, e, hl, cy, diss = _log_part(m, sim.registers, pc)
        if diss:
            return
        g = m[(hl + 2) & 0xFFFF] | m[(hl + 3) & 0xFFFF] << 8
        B, W = m[g], m[g + 1]
        k = (m[0x9CCD], g)
        if k not in seen:
            seen[k] = (B, W, hashlib.md5(bytes(m[g + i] for i in range(2 + 2 * B * W))).hexdigest())
    rzx.trace(rzx_path, set(LOG_SITES), on_pc, stop=stop)
    first = {}
    for (lv, g), (B, W, md5) in sorted(seen.items()):
        first.setdefault((g, md5), lv)
    variants = collections.defaultdict(set)
    for (lv, g), (B, W, md5) in seen.items():
        variants[g].add(md5)
    out = []
    for (lv, g), (B, W, md5) in sorted(seen.items()):
        pre = '' if len(variants[g]) == 1 else 'L%d:' % first[(g, md5)]
        out.append((lv, g, B, W, pre, md5))
    return out


def save_images(imgs, path=IMAGES):
    import hashlib
    body = json.dumps([list(e) for e in imgs])
    json.dump({'note': 'RoboCop painted images: [level, graphic, rows, width, key prefix, MD5 of the graphic bytes] '
                       'from the reference recording (python -m nexclash.robocop images RZX)',
               'md5': hashlib.md5(body.encode()).hexdigest(), 'images': [list(e) for e in imgs]},
              open(path, 'w'), indent=0)


def colour_identity(peek=None):
    """What a colour map / sheet layout means (docs/COLOURS.md "Identity"): keys per graphics byte pair of an image in
    the image list, whose MD5 is the input (a build holds it in page H: nex_peek)."""
    inputs = images_md5() if peek is None else bytes(peek(0x4000 + H_IDENT + i) for i in range(16)).hex()
    return {'schema': 1, 'game': RECORD, 'engine': 'robocop',
            'keys': 'robocop-pair-1: [L<n>:]G<graphic>:<pair address>, bit = pixel, painting palette (slice 0)',
            'inputs': inputs, 'geometry': None}


def nex_peek(nex):
    """Page H of a build (bank 13 low) at 0x4000-0x5FFF, for colour_identity."""
    from .recolour import banks
    h = banks(nex).get(13, bytes(16384))
    return lambda a: h[a - 0x4000] if 0x4000 <= a < 0x6000 else 0


RECOLOUR = {'game': RECORD, 'output': 'sprites', 'colours': 'docs/profiles/robocop_colours.json', 'clear': False,
            'note': NOTE}


def recolour(nex, cmap):
    """Built robocop_sprites.nex bytes + colour map -> (new .nex bytes, info): the directory and image pages (banks 14
    up) and page H's painted flag rewritten; the game's banks and the hook code untouched. Refuses a .nex that is not
    this engine's build of this image list (hook code, page H, the patch sites)."""
    from .recolour import banks, splice
    bk = banks(nex)
    p0 = RobocopPatch(cmap={})
    for b, o, old, new in p0.bank_sites():
        if b in bk and o + len(new) <= 16384 and not (b == 5 and o + 0x4000 in LEVEL_SITES) and \
                bytes(bk[b][o:o + len(new)]) != new:
            raise ValueError('patch site in bank %d at %04X does not hold this build\'s hook jump' % (b, o))
    n = p0.regblock - 0x2000
    if 12 not in bk or bk[12][:n] != bytes(p0.page[:n]):
        raise ValueError('hook code differs from this version\'s (rebuild with nexclash.py auto)')
    h = bytearray(bk.get(13, b''))
    want = bytearray(p0.hpage)
    if len(h) != 16384 or h[:0xB0] + h[0xB1:8192] != want[:0xB0] + want[0xB1:]:
        raise ValueError('page H differs from this version\'s (another image list or engine version)')
    p = RobocopPatch(cmap=cmap)
    new = {b: v for b, v in p.extra_banks.items() if b >= DIRPG // 2}
    if set(new) - set(bk):
        raise ValueError('image banks %s missing from this .nex' % sorted(set(new) - set(bk)))
    h[0xB0] = p.hpage[0xB0]
    new[13] = bytes(h)
    out, changed = splice(nex, new)
    return out, {'banks changed': changed, 'painted images': len(p.painted), 'map entries': len(cmap)}


def capture(rzx_path, stop=None, imgs=None):
    """The recording's figure parts, frame by frame (between commits) -> coloursheet.Collector."""
    from . import rzx, coloursheet
    imgs = load_images() if imgs is None else imgs
    pres = {(lv, g): pre for lv, g, B, W, pre, md5 in imgs}
    col = coloursheet.Collector()
    cur = []

    def on_pc(pc, sim):
        m = sim.memory
        if pc in LOG_SITES:
            ret, ty, d, e, hl, cy, diss = _log_part(m, sim.registers, pc)
            if not diss:
                cur.append(sheet_part(lambda a: m[a & 0xFFFF], ret, ty, d, e, hl, cy, m[0x9CCD],
                                      lambda lv, g: pres[(lv, g)]))
        elif pc == COMMIT:
            if cur:
                col.add_frame(list(cur))
            cur[:] = []
    rzx.trace(rzx_path, set(LOG_SITES) | {COMMIT}, on_pc, stop=stop)
    return col


def sheets(rzx_path, out_dir, prefix='RoboCop', stop=None, colours=None):
    """<prefix>_PAINTING_SPRITES.png (the fewest whole figures showing every graphics pixel, docs/COLOURS.md) and
    _REFERENCE_ALL_SPRITES.png (every figure), with their layouts, in the painting palette (one for all figures:
    1 ink, 2 skin, 3-15 the kinds' colours), the build's colour map shown. -> (figures, painting figures)."""
    from . import coloursheet as cs
    col = capture(rzx_path, stop)
    order = ['RoboCop'] + ['type %d' % t for t in sorted(TYPES) + [t for t in range(256) if t not in TYPES]] + \
        sorted(HOSTAGE_LEVELS.values()) + ['level objects']
    comps = col.composites(order)
    rgb = cs.palette_rgb(paint_palette())
    cmap = load_colours() if colours is None else colours
    os.makedirs(out_dir, exist_ok=True)
    ident = colour_identity()
    n = []
    for suffix in ('_PAINTING_SPRITES', '_REFERENCE_ALL_SPRITES'):
        pp = os.path.join(out_dir, prefix + suffix)
        n.append(cs.write(comps, pp + '.png', pp + '_layout.json', rgb, cmap, unique=False, identity=ident))
    lay = cs.load_layout(os.path.join(out_dir, prefix + '_PAINTING_SPRITES_layout.json'))
    return len(comps), len(lay['composites'])


def _main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description='RoboCop engine')
    sub = ap.add_subparsers(dest='cmd', required=True)
    b = sub.add_parser('build')
    b.add_argument('z80')
    b.add_argument('-o', '--out', required=True)
    vv = sub.add_parser('verify')
    vv.add_argument('rzx')
    vv.add_argument('--stop', type=int)
    vv.add_argument('--start', type=int, default=0)
    sh = sub.add_parser('sheet')
    sh.add_argument('rzx')
    sh.add_argument('-o', '--out', required=True)
    sh.add_argument('--stop', type=int)
    im = sub.add_parser('images', help='the image list (docs/profiles/robocop_images.json) from the recording')
    im.add_argument('rzx')
    im.add_argument('--stop', type=int)
    vv.add_argument('--colours', help='a colour map json to build and verify with (default: the record\'s)')
    a = ap.parse_args(argv)
    if a.cmd == 'images':
        imgs = capture_images(a.rzx, a.stop)
        save_images(imgs)
        print('%d images, %d to paint' % (len(imgs), len({(e[4], e[1]) for e in imgs})))
        return
    if a.cmd == 'sheet':
        print('figures %d, on the painting sheet %d' % sheets(a.rzx, a.out, stop=a.stop))
        return
    if a.cmd == 'build':
        p, tail = build(a.z80, a.out, quiet=False)
        print('boot check:', boot_check(a.out, a.z80, p, tail) or 'OK')
    else:
        def prog(f, c):
            print('frame %d: %s' % (f, ', '.join('%s %d' % kv for kv in sorted(c.items()) if kv[0].endswith('!') or kv[0] in ('commits', 'figure plots'))), flush=True)
        cm = load_colours(a.colours) if a.colours else None
        c, ex, _ = verify(RobocopPatch(cmap=cm), a.rzx, stop=a.stop, progress=prog, start=a.start)
        for k, n in sorted(c.items()):
            print('%-40s %d' % (k, n))
        for k, e in ex.items():
            print(k, e[:3])
        print('Result :', 'FAILED' if any(k.endswith('!') for k in c) else 'PASSED')


if __name__ == '__main__':
    _main()
