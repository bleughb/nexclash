"""Treasure Island Dizzy's colours on every graphic of Fantasy World, Magicland and Prince of the Yolkfolk (Jon Attree,
2026-11-30). GPL-3.0-or-later.

The owner (2026-11-30): "the ask was for more sprites, items etc. so its a real colour enhanced". The three games draw
everything but Dizzy (items, objects, creatures, the Yolkfolk, scenery, text) with one object renderer from one image
table, as Treasure Island does, whose Enhanced build (tid128_colour) colours that renderer on a Layer 2 surface from
its Spec256 colour source. This module gives the other three the same kind of surface, opt-in (NEXCLASH_DIZZY_OBJECTS=1
with the series' NEXCLASH_DIZZY_COLOURS / _PALETTE), shared by fwd128, magicland128 and yolk128:

- Colours: every image of the game's table is matched by bitmap against Treasure Island's images (exact, shifted,
  mirrored, near: a few pixels apart) and takes their Spec256 colours where the bitmaps agree; any other image, and any
  pixel Treasure Island's lacks, has colour 0. carry() / expanded().
- Surface: Layer 2 (bank 16) over the ULA, index 0 see-through: a pixel with no colour shows the ULA, the game's own
  colours. The ULA keeps every write (the game's pixel test reads the screen). asm/tid_layer2.asm repeats each drawing
  step of the renderer (whole-byte and half-byte rows, XOR or replace, forward or mirrored) and of the room wipe and the
  box clear on Layer 2. Spec256 black on an ink pixel is index 255 (opaque black: the black lines stay); a paper pixel
  of Spec256 black is see-through (the ULA's paper); Spec256 colour 255 is see-through as Treasure Island's build has it.
- Banks: code page 28 (bank 14), Layer 2 banks 16-18, the expanded source from page 41 (bank 20; pages 40 and the one
  after the source are zero, for mirrored and forward reads past its ends), the stubs at 0x3000 in alt ROM image 1.

The default builds never read this module's output: a build without NEXCLASH_DIZZY_OBJECTS keeps its published bytes.
"""
import hashlib
import json
import os

from . import l2pal

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROFILE = os.path.join(ROOT, 'docs', 'profiles', 'tid_layer2.json')
ENV = 'NEXCLASH_DIZZY_OBJECTS'
CODE_BANK, L2_BANK, SRC_BANK = 14, 16, 20
CODE_PAGE, L2_PAGE, SRC_PAGE = 28, 32, 41          # page 40 (bank 20's first half) is the zero page before the source
BLACK = 255                                        # Layer 2 index of the opaque black (Spec256 black on an ink pixel)
TID_TABLE, TID_BASE = 0x7CF4, 0x7EF4               # Treasure Island's image table (128K release)
SITES = ('row', 'halves', 'wipe', 'box')
SITE_BYTES = {'row': 4, 'halves': 3, 'wipe': 3, 'box': 3}
NEAR = 0.10                                        # near: at most this share of the pixels (or 2) differ

# Per game: the profile section and what the hooks do not name (the image table, the ISR hide call, Dean's T_ISR).
GAMES = {
    'fwd': dict(section='hooks', title='Fantasy World Dizzy', record='fantasy_world_dizzy', table=0xBEF9, isr_call=63725,
                entry=0xBB4C, yolkfolk=(32, 33, 34, 35, 36, 37)),
    'ml': dict(section='ml_hooks', title='Magicland Dizzy', record='magicland_dizzy', table=0xC20F, isr_call=65380,
               entry=0x8D3E, yolkfolk=(35, 36, 37, 247, 248, 249, 250, 251)),
    'yolk': dict(section='yolk_hooks', title='Prince of the Yolkfolk', record='dizzy6', table=0xAE87, isr_call=61507,
                 entry=0x8A80, mirror_ptr=38731, undo=23552,      # the plotter's undo pointer: 23652 = the mirrored Dizzy
                 yolkfolk=(148, 149, 161, 162, 223, 224, 247)),
}


def enabled():
    return os.environ.get(ENV) == '1'


def spec(game):
    """The game's addresses: GAMES plus the profile section's defines (as ints) and its blocks and symbols."""
    prof = json.load(open(PROFILE))
    g = dict(GAMES[game])
    sec = prof[g['section']]
    d = {}
    for item in sec['defines']:
        k, v = item.split('=')
        d[k] = int(v, 0)
    g.update(d=d, stubs=bytes.fromhex(sec['stubs']), main=bytes.fromhex(sec['main']),
             syms={k: int(v, 16) for k, v in sec['syms'].items()})
    g['base'], g['end'] = d['BASE'], d['BASE'] + d['SPAN']
    g['sites'] = {'row': d['ROW'], 'halves': d['HALVES'], 'wipe': d['WIPE'], 'box': d['BOX']}
    g['pages'] = (d['SPAN'] + 1023) // 1024
    return g


# ---------------------------------------------------------------------------------------------
# Images and colours
# ---------------------------------------------------------------------------------------------

def images(peek, table, base):
    """The image table: {number: (address of its header, width in nibbles, height, data bytes)}; 0xFFxx = none."""
    out = {}
    for n in range(256):
        o = peek(table + 2 * n) | peek(table + 2 * n + 1) << 8
        if o >> 8 == 0xFF:
            continue
        a = base + o
        w, h = peek(a), peek(a + 1)
        out[n] = (a, w, h, bytes(peek(a + 2 + i) for i in range(w // 2 * h)))
    return out


def ink(img):
    """{(x, y)} of an image's set bits."""
    a, w, h, data = img
    bw = w // 2
    return {(i * 8 + k, r) for r in range(h) for i in range(bw) for k in range(8) if data[r * bw + i] & (128 >> k)}


def _crop(px):
    x0, y0 = min(x for x, y in px), min(y for x, y in px)
    return frozenset((x - x0, y - y0) for x, y in px), (x0, y0)


def tid_images(source, palette):
    """Treasure Island's images and their Spec256 colours from its colour source: (images, {n: {(x, y): index}}, rgb).
    The source's bitmap plane must hold Treasure Island's image bytes (refused otherwise)."""
    from . import tid128_colour as TC
    from .z80tonex import Z80Snapshot   # noqa: F401  (the planes come from the .256 alone)
    master, expanded, rgb = TC.planes(source, palette)
    peek = lambda a: master[a]
    imgs = images(peek, TID_TABLE, TID_BASE)
    cols = {}
    for n, (a, w, h, data) in imgs.items():
        bw = w // 2
        cols[n] = {(i * 8 + k, r): expanded[(a + 2 + r * bw + i - 16384) * 8 + k]
                   for r in range(h) for i in range(bw) for k in range(8)}
    return imgs, cols, rgb


def l2_index(c, is_ink):
    """A Spec256 colour on an ink or paper pixel -> the Layer 2 index (0 = see-through)."""
    if c == 255:
        return 0
    if c == 0:
        return BLACK if is_ink else 0
    return c


def carry(imgs, tid):
    """Each image of a game against Treasure Island's: {n: {'how': exact / shift / mirror / near / none / blank, 'from':
    (tid image, mirrored, dx, dy), 'cols': {(x, y): Layer 2 index} over its whole box, 'kept': ink pixels Treasure
    Island lacks (colour 0)}}."""
    timgs, tcols, _ = tid
    index = {}
    for n, img in timgs.items():
        px = ink(img)
        if not px:
            continue
        bw8 = img[1] // 2 * 8
        for mir in (0, 1):
            p = {(bw8 - 1 - x, y) for x, y in px} if mir else px
            c, o = _crop(p)
            index.setdefault(c, (n, mir, o))
    exact = {(img[1], img[2], img[3]): n for n, img in timgs.items()}
    out = {}
    for n, img in imgs.items():
        px = ink(img)
        if not px:
            out[n] = dict(how='blank', cols={}, kept=0)
            continue
        c, o = _crop(px)
        hit, how = index.get(c), None
        if hit is None:
            best = None
            for cc, h in index.items():
                if abs(max(x for x, y in cc) - max(x for x, y in c)) <= 1 and \
                        abs(max(y for x, y in cc) - max(y for x, y in c)) <= 1:
                    d = len(cc ^ c)
                    if d <= max(2, NEAR * len(c)) and (best is None or d < best[0]):
                        best = (d, h)
            if best:
                hit, how = best[1], 'near'
        if hit is None:
            out[n] = dict(how='none', cols={}, kept=len(px))
            continue
        tn, mir, to = hit
        timg = timgs[tn]
        tink, tw = ink(timg), timg[1] // 2 * 8
        cols, kept = {}, 0
        a, w, h, data = img
        for y in range(h):
            for x in range(w // 2 * 8):
                tx, ty = x - o[0] + to[0], y - o[1] + to[1]
                if mir:
                    tx = tw - 1 - tx
                is_ink = (x, y) in px
                tc = tcols[tn].get((tx, ty))
                if tc is None or is_ink != ((tx, ty) in tink):
                    kept += is_ink
                    cols[x, y] = 0
                else:
                    cols[x, y] = l2_index(tc, is_ink)
        if how is None:
            how = 'exact' if (img[1], img[2], img[3]) in exact and exact[img[1], img[2], img[3]] == tn and not mir \
                else 'mirror' if mir else 'shift'
        out[n] = dict(how=how, cols=cols, kept=kept, **{'from': (tn, mir, o[0] - to[0], o[1] - to[1])})
    return out


def expanded(g, imgs, carried):
    """The colour source pages: one Layer 2 index per pixel, 8 bytes per graphics byte from the game's image base, the
    pages SRC_PAGE.. (whole 8K pages)."""
    out = bytearray(g['pages'] * 8192)
    for n, (a, w, h, data) in imgs.items():
        cols = carried[n]['cols']
        bw = w // 2
        for r in range(h):
            for i in range(bw):
                off = (a + 2 + r * bw + i - g['base']) * 8
                if not 0 <= off < len(out):
                    raise ValueError('image %d lies outside the colour window' % n)
                for k in range(8):
                    out[off + k] = cols.get((i * 8 + k, r), 0)
    return bytes(out)


GRAN = 32                                          # source bytes a flag of the hook's skip table covers


def granules(src, g):
    """The hook's skip table: per 32 source bytes, 1 when any of their pixels has colour (asm quiet)."""
    n = (g['d']['SPAN'] + GRAN - 1) // GRAN
    if n > 0x200:
        raise ValueError('the colour window needs %d granule flags; the table holds 512' % n)
    return bytes(int(any(src[i * GRAN * 8:(i + 1) * GRAN * 8])) for i in range(n))


def palette(rgb):
    """Layer 2 palette (NR 0x44 pairs): 0 see-through (0xE3), 1-254 Treasure Island's Spec256 colours, 255 black."""
    from .tid128_colour import rgb9
    pal = bytearray(rgb9((0, 0, 0)) * 256)
    for i in range(1, 255):
        pal[2 * i:2 * i + 2] = rgb9(rgb[i])
    pal[0:2] = bytes([0xE3, 0])
    return bytes(pal[:2]) + l2pal.fix(bytes(pal[2:]), 'pairs')


def setup_code(org, call, pal):
    """Stub code at org: CALL the build's own set-up, Layer 2 on (bank 16, 256 x 192, no scroll, full clip, global
    transparency 0xE3), its palette, RET; the 512 palette bytes follow."""
    c = bytearray([0xCD, call & 0xFF, call >> 8])
    for r, v in ((0x12, L2_BANK), (0x14, 0xE3), (0x70, 0), (0x16, 0), (0x17, 0), (0x71, 0), (0x1C, 1)):
        c += bytes([0xED, 0x91, r, v])
    for v in (0, 255, 0, 191):
        c += bytes([0xED, 0x91, 0x18, v])
    c += bytes.fromhex('ED914310ED914000')
    tbl = org + len(c) + 29
    c += bytes([0x21, tbl & 0xFF, tbl >> 8, 0x06, 0x00])
    c += bytes.fromhex('7EED924423' '7EED924423' '10F4')
    c += bytes.fromhex('ED914300' '013B12' '3E02' 'ED79' 'C9')
    assert org + len(c) == tbl, (len(c), tbl - org)
    return bytes(c) + pal


# ---------------------------------------------------------------------------------------------
# The build: applied after a game's own Enhanced apply()
# ---------------------------------------------------------------------------------------------

def _bank_poke(snap, a, data):
    bank, off = (5, a - 0x4000) if a < 0x8000 else (2, a - 0x8000) if a < 0xC000 else (0, a - 0xC000)
    b = bytearray(snap.banks[bank])
    b[off:off + len(data)] = data
    snap.banks[bank] = bytes(b)


def apply(patch, snap, game, original_peek, source):
    """Add the Layer 2 colour surface to an Enhanced patch already applied to snap. original_peek: the game's own
    memory (before any patch). source: (.256, .pal). Sets patch.l2 (the build's facts) and patch.colour_sites."""
    from .dizzy_series import ENV_COLOURS  # noqa: F401
    g = spec(game)
    d, sy = g['d'], g['syms']
    tid = tid_images(*source)
    imgs = images(original_peek, g['table'], g['table'] + 0x200)
    carried = carry(imgs, tid)
    src = expanded(g, imgs, carried)
    pal = palette(tid[2])
    # the sites: JP into the stubs (ROW keeps a NOP for its fourth byte)
    expect = {'row': bytes([0x2B, 0x3A, d['COUNT'] & 0xFF, d['COUNT'] >> 8]),
              'halves': bytes([0x3A, d['COUNT'] & 0xFF, d['COUNT'] >> 8]),
              'wipe': bytes.fromhex('DD6E00'), 'box': bytes.fromhex('DD6E00')}
    patch.colour_sites = []
    for k in SITES:
        a = g['sites'][k]
        old = bytes(original_peek(a + i) for i in range(SITE_BYTES[k]))
        if old != expect[k]:
            raise ValueError('unexpected code at the %s colour site 0x%04X: %s' % (k, a, old.hex()))
        e = sy['e_' + k]
        new = bytes([0xC3, e & 0xFF, e >> 8]) + bytes(SITE_BYTES[k] - 3)
        _bank_poke(snap, a, new)
        patch.colour_sites.append((a, old, new))
    # the renderer at 28 MHz (its first instruction, LD A,(RFLAG), to the scope stub)
    a, f, e = d['RENDER'], d['RFLAG'], sy['scope']
    old = bytes(original_peek(a + i) for i in range(3))
    if old != bytes([0x3A, f & 0xFF, f >> 8]):
        raise ValueError('unexpected code at the renderer entry 0x%04X: %s' % (a, old.hex()))
    new = bytes([0xC3, e & 0xFF, e >> 8])
    _bank_poke(snap, a, new)
    patch.scope_sites = [(a, old, new)]
    # the ISR hide call through isr_wrap (it clears the interrupt latch)
    t_isr, wrap, isr = d['T_ISR'], sy['isr_wrap'], g['isr_call']
    sites = []
    for a, old, new in patch.sites:
        if a == isr:                    # (apply() may run again on a copy: nextboot.check)
            if new not in (bytes([0xCD, t_isr & 0xFF, t_isr >> 8]), bytes([0xCD, wrap & 0xFF, wrap >> 8])):
                raise ValueError('the ISR hide call 0x%04X does not call T_ISR' % a)
            new = bytes([0xCD, wrap & 0xFF, wrap >> 8])
            _bank_poke(snap, a, new)
        sites.append((a, old, new))
    if not any(a == isr for a, old, new in sites):
        raise ValueError('no ISR hide call at 0x%04X in the build' % isr)
    patch.sites = sites
    # the stubs in alt ROM image 1, where the 48K ROM's bytes were
    from .build import rom48
    lo = d['STUBORG'] - 0x2000
    page = bytearray(patch.page)
    if bytes(page[lo:lo + len(g['stubs'])]) not in (rom48()[d['STUBORG']:d['STUBORG'] + len(g['stubs'])], g['stubs']):
        raise ValueError('alt ROM 0x%04X-0x%04X is not free (not the 48K ROM\'s bytes)' %
                         (d['STUBORG'], d['STUBORG'] + len(g['stubs'])))
    page[lo:lo + len(g['stubs'])] = g['stubs']
    patch.page = bytes(page)
    patch.extra_banks[12] = patch.page + patch.extra_banks[12][0x2000:]
    patch.l2_stubs = (d['STUBORG'], d['STUBORG'] + len(g['stubs']))
    lo_a, hi_a = patch.altrom                       # the stub copies these bytes of the page into alt ROM image 1
    patch.altrom = (min(lo_a, patch.l2_stubs[0]), max(hi_a, patch.l2_stubs[1]))
    # the banks: code page, Layer 2 (see-through), the source between zero pages
    code = bytearray(16384)
    code[:len(g['main'])] = g['main']
    gt = granules(src, g)
    code[sy['gran']:sy['gran'] + len(gt)] = gt
    patch.extra_banks[CODE_BANK] = bytes(code)
    for b in range(3):
        patch.extra_banks[L2_BANK + b] = bytes(16384)
    pages = bytes(8192) + src + bytes(8192)
    pages += bytes(-len(pages) % 16384)
    for i in range(len(pages) // 16384):
        patch.extra_banks[SRC_BANK + i] = pages[i * 16384:(i + 1) * 16384]
    # the set-up: the build's own, then Layer 2 and its palette
    org = 0xD000 + len(patch.stub_extra)
    patch.stub_extra = patch.stub_extra + setup_code(org, patch.setup_call, pal)
    patch.setup_call = org
    patch.l2 = dict(game=game, spec=g, images=imgs, carried=carried, source=src, palette=pal, rgb=tid[2],
                    source_md5=hashlib.md5(open(source[0], 'rb').read()).hexdigest())
    return patch.l2


def summary(l2):
    """Counts by how each image was carried, and coloured pixels."""
    import collections
    c = collections.Counter(v['how'] for v in l2['carried'].values())
    px = sum(1 for v in l2['carried'].values() for x in v['cols'].values() if x)
    return c, px


def report(say, l2):
    c, px = summary(l2)
    say('Objects   : Layer 2 colour surface (tid_layer2): %d images, carried from Treasure Island %s; %d left to '
        'paint, %d blank; %d coloured pixels; source %s' % (
            len(l2['carried']), ', '.join('%s %d' % (k, c[k]) for k in ('exact', 'shift', 'mirror', 'near') if c[k]),
            c['none'], c['blank'], px, l2['source_md5'][:8]))


# ---------------------------------------------------------------------------------------------
# The verifier: every colour hook of a recording, against the original and an independent model
# ---------------------------------------------------------------------------------------------

def xy(a):
    """Screen byte address -> (x of its first pixel, y)."""
    o = a - 0x4000
    return (o & 31) * 8, ((o >> 8) & 7) | ((o >> 2) & 56) | ((o >> 5) & 192)


class _Src:
    """The colour of graphics byte a, bit b (0 = left): the build's expanded source, 0 outside its window."""

    def __init__(self, g, source):
        self.base, self.end, self.x = g['base'], g['end'], source

    def __call__(self, a, b):
        return self.x[(a - self.base) * 8 + b] if self.base <= a < self.end else 0


def model_event(g, kind, peek, R, src):
    """Independent model of one drawing step: ([(screen byte, bit, colour, xor)], {screen byte: (src byte, bit) map})
    -> the Layer 2 pixels and, for the ULA cross-check, each written screen byte's source bits."""
    d = g['d']
    de, hl = R[4] << 8 | R[5], R[6] << 8 | R[7]
    px = []
    if kind in ('row', 'halves'):
        if kind == 'row':
            n, mirror, xor = peek(d['COUNT']) * 8, peek(d['MIRFLAG']) == 0xC3, peek(d['XOROP']) == 0xAE
            doff = soff = 0
        else:
            f = peek(d['HALF'])
            r = peek(d['NIBPTR']) | peek(d['NIBPTR'] + 1) << 8
            if r not in (d['NIB_XF'], d['NIB_RF'], d['NIB_XM'], d['NIB_RM']):
                raise ValueError('half-byte routine pointer 0x%04X is none of the four' % r)
            n, mirror, xor = peek(d['COUNT']) * 4, r in (d['NIB_XM'], d['NIB_RM']), r in (d['NIB_XF'], d['NIB_XM'])
            doff, soff = (0, 4) if f else (4, 0)
        for k in range(n):
            di, si = doff + k, soff + k
            sa, sb = (de - si // 8, 7 - si % 8) if mirror else (de + si // 8, si % 8)
            px.append((hl + di // 8, di % 8, sa, sb, xor))
    else:
        if kind == 'wipe':
            a, n = (peek(R[8] << 8 | R[9]) | peek((R[8] << 8 | R[9]) + 1) << 8) + de, peek(d['WIPE'] + 12)
        else:
            ix = R[8] << 8 | R[9]
            a = (peek(ix) | peek(ix + 1) << 8) + (peek(d['BOX'] + 7) | peek(d['BOX'] + 8) << 8)
            n = peek(d['BOX'] + 11) or 256
        for j in range(n):
            for b in range(8):
                px.append(((a + j) & 0xFFFF, b, None, 0, False))
    return [(sa_b, b, src(sa, sb) if sa is not None else 0, xor, sa, sb) for sa_b, b, sa, sb, xor in px]


class _Raw(object):
    """The paused original's memory read without the replay's hooks."""

    def __init__(self, mem, get):
        self.mem, self.get = mem, get

    def __getitem__(self, a):
        return self.get(self.mem, a)


class _OMem(object):
    """The original's displaced instructions run on the paused memory (writes kept aside)."""

    def __init__(self, parent):
        self.parent, self.changed = parent, {}

    def __getitem__(self, a):
        v = self.changed.get(a)
        return self.parent[a] if v is None else v

    def __setitem__(self, a, v):
        self.changed[a] = v


class _PMem(object):
    """The patched machine's memory for one hook run: the original's paused memory (parent) under the patch's site
    bytes and alt ROM, with the slots the hook maps (0: code page, 5: Layer 2, 6-7: source) as page bytearrays."""

    def __init__(self, rom_lo, rom_hi, fixed, pages):
        self.rom_lo, self.rom_hi, self.fixed, self.pages = rom_lo, rom_hi, fixed, pages
        self.parent, self.changed, self.slot, self.l2rows = None, {}, {}, set()

    def __getitem__(self, a):
        if type(a) is slice:
            return [self[x] for x in range(*a.indices(65536))]
        pg = self.slot.get(a >> 13)
        if pg is not None:
            return pg[1][a & 8191]
        if a < 0x4000:
            return self.rom_hi[a - 0x2000] if a >= 0x2000 else self.rom_lo[a]
        v = self.changed.get(a)
        if v is not None:
            return v
        v = self.fixed.get(a)
        if v is not None:
            return v
        return self.parent[a]

    def __setitem__(self, a, v):
        if type(a) is slice:
            for x, b in zip(range(*a.indices(65536)), v):
                self[x] = b
            return
        pg = self.slot.get(a >> 13)
        if pg is not None:
            pg[1][a & 8191] = v
            if L2_PAGE <= pg[0] < L2_PAGE + 6:
                self.l2rows.add((pg[0], (a & 8191) >> 8))
            return
        if a < 0x4000:
            raise ValueError('write to ROM 0x%04X' % a)
        self.changed[a] = v


def run_hook(patch, peek_parent, R, kind, nr_init, latch=0, stop_isr=False, limit=200000, inject_pc=None, glitch=False):
    """Run the patched code from a colour site to its continuation: (registers, NR state, changed game memory,
    Layer 2 rows written, steps). peek_parent: the original's memory (indexable). nr_init: {7, 0x55, 0x56, 0x57}.
    Unit tests: latch = the interrupt latch at entry; inject_pc = latch an interrupt when the hook first reaches that
    address; glitch = the first LD A,I reads PO although interrupts are on (an interrupt taken at its end);
    stop_isr = stop where the game's ISR starts (a serviced interrupt)."""
    from . import simpool, z80n
    from .dizzy6 import _rw_simulator
    st = patch.l2_state
    g = patch.l2['spec']
    m = st['mem']
    m.parent, m.changed, m.slot, m.l2rows = peek_parent, {}, {}, set()
    nr = dict(nr_init)
    nr.setdefault(0x50, 0xFF)
    nr[0xC8] = latch
    default = {5: nr_init[0x55], 6: nr_init[0x56], 7: nr_init[0x57]}

    def nextreg(reg, val):
        if reg == 0xC8:
            nr[0xC8] &= ~val
            return
        nr[reg] = val
        if reg == 0x50:
            if val == 0xFF:
                m.slot.pop(0, None)
            else:
                m.slot[0] = (val, st['pages'][val])
        elif 0x55 <= reg <= 0x57:
            s = reg - 0x50
            if val == default[s]:
                m.slot.pop(s, None)
            else:
                if val not in st['pages']:
                    raise ValueError('hook maps page %d' % val)
                m.slot[s] = (val, st['pages'][val])
    sim = simpool.machine(_rw_simulator(), m, list(R), 'p')
    sim.int_active = 0          # no interrupt inside a hook run: LD A,I reads the true IFF (the read glitch: unit tests)
    z80n.install(sim, nextreg)

    class Tr:
        sel = 0

        def read_port(self, regs, port):
            return nr.get(Tr.sel, 0) & (3 if Tr.sel == 7 else 0xFF) if port == 0x253B else 0xFF

        def write_port(self, regs, port, value, *x):
            if port == 0x243B:
                Tr.sel = value
    sim.set_tracer(Tr())
    if kind == 'scope':                                         # to the renderer's caller
        cont, sp0 = peek_parent[R[12]] | peek_parent[R[12] + 1] << 8, R[12] + 2
    else:
        cont, sp0 = g['sites'][kind] + SITE_BYTES[kind], R[12]
    regs, n = sim.registers, 0
    isr_target = None
    if stop_isr:
        v = 0xFE * 256 + 0xFF
        isr_target = peek_parent[v] | peek_parent[v + 1] << 8
    while not (regs[24] == cont and regs[12] == sp0):
        if stop_isr and regs[24] == isr_target and regs[12] == sp0 - 2:
            break
        pc = regs[24]
        if inject_pc is not None and pc == inject_pc:
            nr[0xC8] |= 1
            inject_pc = None
        read_i = glitch and m[pc] == 0xED and m[(pc + 1) & 0xFFFF] == 0x57
        sim.opcodes[m[pc]]()
        if read_i and regs[26]:
            regs[1] &= ~4
            glitch = False
        n += 1
        if n > limit:
            raise RuntimeError('colour hook %s did not return (PC 0x%04X)' % (kind, regs[24]))
    return list(regs), nr, dict(m.changed), set(m.l2rows), n


def l2_state(patch):
    """The patched machine's persistent pieces: its pages (code, Layer 2 as the build leaves it, source)."""
    g = patch.l2['spec']
    pages = {}
    for bank, data in patch.extra_banks.items():
        for h in range(2):
            pages[2 * bank + h] = bytearray(data[h * 8192:(h + 1) * 8192]).ljust(8192, b'\0')
    fixed = {}
    for a, old, new in patch.colour_sites + patch.sites + getattr(patch, 'scope_sites', []):
        if a >= 0x4000:
            for i, v in enumerate(new):
                fixed[a + i] = v
    lo = patch.extra_banks[12][0x2000:0x4000]
    patch.l2_state = dict(pages=pages, mem=_PMem(lo, patch.page, fixed, pages))
    return patch.l2_state


def l2_canvas(st):
    return b''.join(bytes(st['pages'][L2_PAGE + i]) for i in range(6))


def verify(patch, rzx_path, stop=None, collect=0, on_event=None):
    """Replay the ORIGINAL game's recording. At every colour site the original reaches: the original's displaced
    instructions and the patched hook from the same state (registers, game memory, MMU and speed back, interrupts
    as they were), the Layer 2 pixels the hook writes against the independent model on a persistent canvas, and the
    model's 1-bit image of the step against the bytes the game then writes to the ULA. Every other screen write is
    checked against the canvas: a byte the ULA changes under a coloured pixel is hidden by Layer 2 (counted).
    on_event(kind, raw memory, canvas): called before each event (pictures). -> {'passed', 'stats', 'examples',
    'states', 'canvas'}."""
    import collections
    import skoolkit.rzxplay as rzxplay
    from skoolkit.simulator import Simulator
    from . import simpool
    from .verify import REGS
    g = patch.l2['spec']
    d = g['d']
    st = l2_state(patch)
    src = _Src(g, patch.l2['source'])
    canvas = bytearray(49152)
    stats, log, states = collections.Counter(), [], []
    sites = {a: k for k, a in g['sites'].items()}
    synced = set(range(d['ROW'], d['NIB_RM'] + 0x40)) | {d['WIPE'] + 13, d['BOX'] + 12}
    dizzy = set(patch.prof.get('plotter_writes', ())) | set(patch.prof.get('eraser_writes', ()))
    mirror_ptr = g.get('mirror_ptr')
    pending = {}
    REG = [None]
    last = [None, -1, 0]

    def note(what, *info):
        stats[what] += 1
        if len(log) < 8:
            log.append((what,) + info)

    def settle(mem):
        for a, (want, _) in pending.items():
            if mem[a] != want:
                note('ULA MODEL MISMATCH', hex(a), mem[a], want)
            else:
                stats['ULA bytes as modelled'] += 1
        pending.clear()

    def event(kind, raw, R):
        if on_event:
            on_event(kind, raw, canvas)
        settle(raw)
        peek = raw.__getitem__
        o7 = getattr(raw.mem, 'o7ffd', 0x10)
        nr_init = {7: 0, 0x55: 5, 0x56: 2 * (o7 & 7), 0x57: 2 * (o7 & 7) + 1}
        iff = R[26]
        if collect and stats['collected ' + kind] < collect:
            stats['collected ' + kind] += 1
            states.append((kind, [raw[a] for a in range(65536)], list(R), nr_init))
        # the original's displaced instructions
        om = _OMem(raw)
        orig = simpool.machine(Simulator, om, list(R), 'o')
        cont = g['sites'][kind] + SITE_BYTES[kind]
        while orig.registers[24] != cont:
            orig.opcodes[om[orig.registers[24]]]()
        if om.changed:
            note('DISPLACED INSTRUCTIONS WROTE MEMORY (%s)' % kind)
        # the patched hook
        try:
            regs, nr, changed, rows, n = run_hook(patch, raw, R, kind, nr_init)
        except Exception as e:                                      # a hook that does not return is a failure
            note('HOOK FAILED (%s)' % kind, str(e)[:120])
            return
        stats['%s events' % kind] += 1
        stats['%s with interrupts %s' % (kind, 'on' if iff else 'off')] += 1
        stats['hook steps'] += n
        bad = [i for i in REGS if orig.registers[i] != regs[i]]
        if bad:
            note('REGISTER MISMATCH (%s)' % kind, bad, [orig.registers[i] for i in bad], [regs[i] for i in bad])
        sp = R[12]
        wild = [a for a in changed if not sp - 6 <= a < sp]          # the stub pushes AF, BC, DE
        if wild:
            note('GAME MEMORY WRITTEN (%s)' % kind, [hex(a) for a in wild[:4]])
        if nr.get(7) != nr_init[7] or nr.get(0x50) != 0xFF or any(nr.get(r) != nr_init[r] for r in (0x55, 0x56, 0x57)):
            note('SPEED OR MMU NOT RESTORED (%s)' % kind, {k: v for k, v in nr.items()})
        # the model: Layer 2 and the ULA bytes
        touched = set()
        ula = {}
        for a, b, c, xor, sa, sb in model_event(g, kind, peek, R, src):
            x, y = xy(a)
            i = y * 256 + x + b
            canvas[i] = canvas[i] ^ c if xor else c
            touched.add((L2_PAGE + (y >> 5), y & 31))
            bit = 0 if sa is None else (peek(sa) >> (7 - sb)) & 1
            cur = ula.get(a, peek(a))
            m = 128 >> b
            ula[a] = (cur ^ (m if bit else 0)) if xor else ((cur | m) if bit else (cur & ~m))
        for a, v in ula.items():
            pending[a] = (v, kind)
        rows |= touched
        for pg, row in rows:
            got = st['pages'][pg][row * 256:row * 256 + 256]
            off = (pg - L2_PAGE) * 8192 + row * 256
            if bytes(got) != bytes(canvas[off:off + 256]):
                diff = [i for i in range(256) if got[i] != canvas[off + i]]
                note('LAYER 2 PIXEL MISMATCH (%s)' % kind, 'y=%d' % ((pg - L2_PAGE) * 32 + row), diff[:6])
                st['pages'][pg][row * 256:row * 256 + 256] = canvas[off:off + 256]   # one report per fault
            else:
                stats['Layer 2 rows as modelled'] += 1

    hooks = set(sites)
    site_bytes = {h + i for h in hooks for i in range(SITE_BYTES[sites[h]])}
    render = d['RENDER']
    site_bytes |= {render, render + 1, render + 2}
    scopes = [0]
    lo_stub, hi_stub = patch.l2_stubs

    def install(memory):
        base = type(memory)
        MG, MS = base.__getitem__, base.__setitem__

        class W(base):
            def __getitem__(s, a):
                R = REG[0]
                if type(a) is int and R is not None:
                    pc = R[24]
                    if a in hooks and pc == a and last[0] != (a, R[25], last[2]):   # once per execution
                        last[0] = (a, R[25], last[2])
                        event(sites[a], _Raw(s, MG), list(R))
                    elif a == render and pc == a and last[0] != (a, R[25], last[2]):
                        last[0] = (a, R[25], last[2])
                        scopes[0] += 1                          # the renderer's 28 MHz scope: sampled states
                        if collect and scopes[0] % 400 == 1 and stats['collected scope'] < 4 * collect:
                            stats['collected scope'] += 1
                            states.append(('scope', [MG(s, x) for x in range(65536)], list(R),
                                           {7: 0, 0x55: 5, 0x56: 2 * (s.o7ffd & 7), 0x57: 2 * (s.o7ffd & 7) + 1}
                                           if hasattr(s, 'o7ffd') else {7: 0, 0x55: 5, 0x56: 0, 0x57: 1}))
                    elif lo_stub <= a < hi_stub:
                        note('COLOUR STUB BYTES READ BY THE GAME', hex(a), hex(pc))
                return MG(s, a)

            def __setitem__(s, a, v):
                R = REG[0]
                if R is not None and type(a) is int:
                    if 0x4000 <= a < 0x5800:
                        pc = R[24]
                        if pc in synced:
                            if a not in pending:
                                note('UNPREDICTED RENDERER WRITE', hex(a), hex(pc))
                        else:
                            pending.pop(a, None)
                            mirror = mirror_ptr and (MG(s, mirror_ptr) | MG(s, mirror_ptr + 1) << 8) != g['undo']
                            if pc not in dizzy or mirror:
                                x, y = xy(a)
                                if any(canvas[y * 256 + x:y * 256 + x + 8]) and MG(s, a) != v:
                                    note('ULA WRITE UNDER A COLOURED PIXEL (hidden)', hex(a), hex(pc))
                    elif a in site_bytes:
                        note('COLOUR SITE WRITTEN BY THE GAME', hex(a), hex(R[24]))
                MS(s, a, v)
        memory.__class__ = W
        return memory

    class S(Simulator):
        def __init__(self, memory, registers=None, state=None, config=None):
            super().__init__(install(memory), registers, state, config)
            REG[0] = self.registers

    old = (rzxplay.Simulator, rzxplay.CSimulator, rzxplay.RZXTracer.next_frame)
    nf = rzxplay.RZXTracer.next_frame

    def next_frame(self):                                       # the replay restarts T each frame: count frames
        last[2] += 1
        return nf(self)
    rzxplay.Simulator, rzxplay.CSimulator, rzxplay.RZXTracer.next_frame = S, None, next_frame
    try:
        rzxplay.main(['--python', '--quiet', '--no-screen', '--fps', '0'] + (['--stop', str(stop)] if stop else []) +
                     [rzx_path])
    except SystemExit:
        pass
    finally:
        rzxplay.Simulator, rzxplay.CSimulator, rzxplay.RZXTracer.next_frame = old
    REG[0] = None
    want = l2_canvas(st)
    if want != bytes(canvas):
        note('FINAL LAYER 2 CANVAS DIFFERS', sum(1 for a, b in zip(want, canvas) if a != b))
    stats['renderer entries (28 MHz scope)'] = scopes[0]
    hard = ('MISMATCH', 'FAILED', 'WRITTEN', 'NOT RESTORED', 'READ BY', 'UNPREDICTED', 'DIFFERS')
    failed = any(any(h in k for h in hard) for k in stats)
    return {'passed': not failed and stats['row events'] > 0, 'stats': dict(stats), 'examples': log, 'states': states,
            'canvas': bytes(canvas)}


def _hook_case(patch, state, kind, R, nr, **kw):
    mem = state
    regs, nro, changed, rows, n = run_hook(patch, mem, R, kind, nr, **kw)
    l2 = {(pg, r): bytes(patch.l2_state['pages'][pg][r * 256:(r + 1) * 256]) for pg, r in rows}
    return regs, nro, changed, l2


def unit_tests(patch, states):
    """The paths a replay does not take, from captured states (kind, 64K, registers, NR): each hook at the four incoming
    clocks and with interrupts off and on (the same result, the speed and IFF back); an interrupt latched while the
    hook runs (interrupts on: serviced at the exit through the game's IM 2 vector, the continuation on the stack;
    off: left latched); a stale latch at entry (cleared, nothing serviced); the LD A,I read glitch. -> Counter."""
    import collections
    from .verify import REGS
    c = collections.Counter()
    g = patch.l2['spec']
    done = g['syms']['done']
    for kind, mm, R, nr in states:
        snap_pages = {k: bytearray(v) for k, v in patch.l2_state['pages'].items()}

        def fresh():
            for k, v in snap_pages.items():
                patch.l2_state['pages'][k][:] = v
        if kind == 'scope':
            c.update(scope_case(patch, mm, R, nr))
            fresh()
            continue
        cont = g['sites'][kind] + SITE_BYTES[kind]

        def case(name, ok):
            c['%s %s' % (name, 'ok' if ok else 'FAILED!')] += 1

        def safe(*a, **kw):
            try:
                return _hook_case(*a, **kw)
            except Exception:
                return [0] * 30, {7: -1, 0x50: -1, 0xC8: -1}, {}, {}
        base = None
        for iff in (0, 1):
            for clock in range(4):
                fresh()
                r = list(R)
                r[26] = iff
                n = dict(nr)
                n[7] = clock
                regs, nro, changed, l2 = safe(patch, mm, kind, r, n, stop_isr=True)
                ok = regs[24] == cont and regs[26] == iff and nro[7] == clock and nro.get(0x50) == 0xFF
                key = (tuple(regs[i] for i in REGS if i != 26), tuple(sorted(l2.items())))
                if base is None:
                    base = key
                case('clock and interrupt-state matrix', ok and key == base)
        # an interrupt latched inside the hook, interrupts on: serviced at the exit
        fresh()
        r = list(R)
        r[26] = 1
        regs, nro, changed, l2 = safe(patch, mm, kind, r, dict(nr), inject_pc=done, stop_isr=True)
        v = 0xFEFF
        target = mm[v] | mm[v + 1] << 8
        sp = R[12] - 2
        top = changed.get(sp, mm[sp]) | changed.get(sp + 1, mm[sp + 1]) << 8
        case('interrupt during the hook serviced at the exit', regs[24] == target and regs[12] == sp and top == cont
             and regs[26] == 0 and nro[7] == nr[7])
        # interrupts off: left latched, no service
        fresh()
        r[26] = 0
        regs, nro, changed, l2 = safe(patch, mm, kind, r, dict(nr), inject_pc=done)
        case('interrupt during a hook with interrupts off left latched', regs[24] == cont and regs[26] == 0 and
             nro[0xC8] & 1)
        # a stale latch at entry: cleared while interrupts are on, nothing serviced
        fresh()
        r[26] = 1
        regs, nro, changed, l2 = safe(patch, mm, kind, r, dict(nr), latch=1, stop_isr=True)
        case('stale latch at entry cleared, not serviced', regs[24] == cont and regs[26] == 1 and not nro[0xC8] & 1)
        # the LD A,I glitch: the second read finds interrupts on
        fresh()
        regs, nro, changed, l2 = safe(patch, mm, kind, r, dict(nr), glitch=True, stop_isr=True)
        case('LD A,I read glitch', regs[24] == cont and regs[26] == 1)
        fresh()
    return c


def scope_case(patch, mm, R, nr):
    """The renderer from its entry to its return, the original against the build (its 28 MHz scope, the colour hooks
    inside it) at each incoming clock: registers, every byte the renderer writes, the speed and MMU back."""
    import collections
    from skoolkit.simulator import Simulator
    from .verify import REGS
    c = collections.Counter()
    om = _OMem(mm)
    orig = Simulator(om, {})
    orig.registers[:] = R
    ret, sp1, n = mm[R[12]] | mm[R[12] + 1] << 8, R[12] + 2, 0
    while not (orig.registers[24] == ret and orig.registers[12] == sp1):
        orig.opcodes[om[orig.registers[24]]]()
        n += 1
        if n > 500000:
            raise RuntimeError('the original renderer did not return')
    dead = set(range(R[12] - 64, R[12]))
    for clock in range(4):
        x = dict(nr)
        x[7] = clock
        try:
            regs, nro, changed, rows, _ = run_hook(patch, mm, R, 'scope', x, limit=2000000)
        except Exception:
            c['renderer scope FAILED!'] += 1
            continue
        mem_ok = all(changed.get(a, mm[a]) == om.changed.get(a, mm[a])
                     for a in (set(changed) | set(om.changed)) - dead)
        ok = (all(regs[i] == orig.registers[i] for i in REGS) and mem_ok and nro[7] == clock and
              nro.get(0x50) == 0xFF and all(nro.get(r) == nr[r] for r in (0x55, 0x56, 0x57)))
        c['renderer scope at clock %d %s' % (clock, 'ok' if ok else 'FAILED!')] += 1
    return c


def negatives(patch):
    """Broken builds the checks must catch: {what: (patch, 'replay' or 'unit')}."""
    import copy
    out = {}
    g = patch.l2['spec']

    def with_code(edit, what):
        n = copy.copy(patch)
        n.extra_banks = dict(patch.extra_banks)
        code = bytearray(n.extra_banks[CODE_BANK])
        edit(code)
        n.extra_banks[CODE_BANK] = bytes(code)
        out[what] = (n, 'replay')
        return n
    # the source one pixel late (a misaligned colour import)
    n = copy.copy(patch)
    n.extra_banks = dict(patch.extra_banks)
    for b in range(SRC_BANK, SRC_BANK + 8):
        if b in n.extra_banks:
            d = n.extra_banks[b]
            n.extra_banks[b] = d[-1:] + d[:-1]
    out['colour source one pixel late'] = (n, 'replay')
    main = g['main']

    def find(seq):
        i = main.find(seq)
        if i < 0 or main.find(seq, i + 1) >= 0:
            raise ValueError('negative: %s not unique in the hook code' % seq.hex())
        return i
    xorop = g['d']['XOROP']
    i = find(bytes([0x3A, xorop & 0xFF, xorop >> 8, 0xFE, 0xAE]))
    xf, xm = (g['d'][k] for k in ('NIB_XF', 'NIB_XM'))
    i2 = find(bytes([0x01, 0x01, 0x00, 0x11, xf & 0xFF, xf >> 8]))
    i3 = find(bytes([0x01, 0x01, 0x01, 0x11, xm & 0xFF, xm >> 8]))

    def no_xor(c):
        c[i + 4] = 0xFF                                          # rows: never XOR
        c[i2 + 1] = c[i3 + 1] = 0                                # half-byte rows: never XOR
    with_code(no_xor, 'XOR drawn as replace')
    mir = g['d']['MIRFLAG']
    j = find(bytes([0x3A, mir & 0xFF, mir >> 8, 0xFE, 0xC3]))
    with_code(lambda c: c.__setitem__(j + 4, 0xFF), 'mirrored rows drawn forward')
    k = find(bytes.fromhex('8747AF121310FC'))                     # clear: LD B,A / XOR A / LD (DE),A / INC DE / DJNZ
    with_code(lambda c: c.__setitem__(k + 2, 0x78), 'clears leave colour (fill = the count)')
    # the exit's latch read: never pending / the entry never clears a stale latch
    n = copy.copy(patch)
    pg = bytearray(patch.page)
    lo = g['d']['STUBORG'] - 0x2000
    stubs = bytes(pg[lo:lo + len(g['stubs'])])
    wrap = g['syms']['isr_wrap'] - g['d']['STUBORG']
    a = stubs.find(bytes.fromhex('ED91C801'))
    while 0 <= a < wrap:                                         # every entry's clear, not isr_wrap's
        pg[lo + a:lo + a + 4] = bytes(4)
        a = stubs.find(bytes.fromhex('ED91C801'), a + 4)
    n.page = bytes(pg)
    out['entry leaves a stale latch'] = (n, 'unit')
    n = copy.copy(patch)
    pg = bytearray(patch.page)
    se = g['syms']['scope_exit'] - 0x2000
    i = bytes(pg[se:se + 8]).index(bytes.fromhex('ED9207'))
    pg[se + i:se + i + 3] = bytes(3)
    n.page = bytes(pg)
    out['the renderer scope never restores the speed'] = (n, 'unit')
    n = copy.copy(patch)
    pg = bytearray(n.page)
    a = stubs.find(bytes.fromhex('E60120'))                      # the exits' AND 1 / JR NZ,pending: never pending
    while 0 <= a < wrap:
        pg[lo + a + 1] = 0
        a = stubs.find(bytes.fromhex('E60120'), a + 3)
    n.page = bytes(pg)
    out['a latched interrupt never serviced'] = (n, 'unit')
    return out


def check(say, patch, rzxs, quick=None):
    """The colour surface's whole proof for auto: every recording (verify), the unit cases on states it collected, the
    negative builds (a replay one must fail a replay of the first recording's first 1,500 frames or the whole of a
    later one; a unit one its unit cases). -> True when all pass."""
    import collections
    ok, states, total = True, [], collections.Counter()
    for r in rzxs:
        v = verify(patch, r, stop=quick, collect=2)
        states += v['states']
        s = {k: x for k, x in v['stats'].items() if not k.startswith('collected')}
        total.update(s)
        ok = ok and v['passed']
        say('Colour    : %s  %s -> %s %s' % (os.path.basename(r), ', '.join('%s %d' % kv for kv in sorted(s.items())),
                                            'IDENTICAL' if v['passed'] else 'FAILED', str(v['examples'])[:300]))
    if not rzxs:
        return ok
    miss = [k for k in SITES if not total['%s events' % k]]
    say('Colour    : every colour hook ran: %s' % ('yes' if not miss else 'NO, never: %s' % ', '.join(miss)))
    ok = ok and not miss
    u = unit_tests(patch, states)
    bad = {k: x for k, x in u.items() if k.endswith('!')}
    say('Colour    : unit %s -> %s' % (', '.join('%s %d' % kv for kv in sorted(u.items())), 'PASS' if not bad else 'FAIL'))
    ok = ok and not bad
    caught = 0
    neg = negatives(patch)
    for what, (n, how) in neg.items():
        l2_state(n)
        if how == 'unit':
            det = any(k.endswith('!') for k in unit_tests(n, states))
            where = 'unit cases'
        else:
            det, where = False, None
            for i, r in enumerate(rzxs):
                v = verify(n, r, stop=quick or (1500 if i == 0 else None))
                if not v['passed']:
                    det, where = True, os.path.basename(r)
                    break
        caught += det
        say('Colour    : negative %s -> %s' % (what, 'DETECTED (%s)' % where if det else 'NOT DETECTED!'))
    l2_state(patch)
    return ok and caught == len(neg)


# ---------------------------------------------------------------------------------------------
# Sheets and recolour: the object images' colours, read from and written back to a build
# ---------------------------------------------------------------------------------------------
OBJ_KEYS = ('dizzy-obj-1: I<MD5 of an object image (width, height, bytes), 10 hex digits>R<row>B<byte> = one graphics '
            'byte of it, bit = pixel (0 = left), check = the byte; value = its Layer 2 colour: 0 = the game\'s own '
            '(see-through), 255 = black, 1-254 = Treasure Island Dizzy\'s Spec256 palette')
OBJ_KEY = __import__('re').compile(r'I([0-9a-f]{10})R(\d\d)B(\d+)$')


def ident(img, k=0):
    """An image's key stem: MD5 of its width, height and bytes; the k-th further image of a game with the very same
    bytes (Treasure Island's 106 and 107, coloured apart) adds k."""
    a, w, h, data = img
    return hashlib.md5(bytes([w, h]) + data + (bytes([k]) if k else b'')).hexdigest()[:10]


def idents(imgs):
    """{image: key stem}, images in number order."""
    seen, out = {}, {}
    for n, img in sorted(imgs.items()):
        base = ident(img)
        k = seen.get(base, 0)
        seen[base] = k + 1
        out[n] = ident(img, k)
    return out


def okey(iid, r, bx):
    return 'I%sR%02dB%d' % (iid, r, bx)


class Objects:
    """The object images of a Layer 2 Enhanced build (this module's banks), or of Treasure Island Dizzy's (tid=True:
    its address-wide colour banks 20-43; its own values: 255 see-through, 0 black, converted to the common ones)."""

    def __init__(self, nex, game):
        from .recolour import banks
        from .dizzy_sheets import peek_of
        b = banks(nex)
        self.nex, self.banks, self.game = nex, b, game
        self.peek = peek_of(b)
        if game == 'tid':
            if not all(n in b for n in range(20, 44)):
                raise ValueError('not Treasure Island Dizzy\'s Enhanced build (its colour banks 20-43 are missing)')
            self.imgs = images(self.peek, TID_TABLE, TID_BASE)
            self.base, self.first = 0x4000, 20 * 16384
        else:
            g = self.g = spec(game)
            if CODE_BANK not in b or b[CODE_BANK][:len(g['main'])] != g['main']:
                raise ValueError('not a Layer 2 Enhanced build (no colour surface code in bank %d): build Enhanced with '
                                 '%s=1' % (CODE_BANK, ENV))
            self.imgs = images(self.peek, g['table'], g['table'] + 0x200)
            self.base, self.first = g['base'], SRC_PAGE * 8192
        self.mem = bytearray(b''.join(b.get(n, bytes(16384)) for n in range(self.first // 16384, 48)))

    def _at(self, a):
        return (a - self.base) * 8 + self.first - (self.first // 16384) * 16384

    def get(self, a, bit, is_ink):
        v = self.mem[self._at(a) + bit]
        if self.game == 'tid':
            return (0 if v == 255 else BLACK if v == 0 else v) if is_ink else (0 if v in (0, 255) else v)
        return v

    def put(self, a, bit, is_ink, v):
        if self.game == 'tid':
            v = (255 if v == 0 else 0 if v == BLACK else v) if is_ink else (0 if v in (0, BLACK) else v)
        self.mem[self._at(a) + bit] = v

    def pixels(self):
        """[(image, ident, (x, y), address, bit, is_ink)] for every pixel of every image's box."""
        out = []
        ids = idents(self.imgs)
        for n, img in sorted(self.imgs.items()):
            a, w, h, data = img
            bw, iid = w // 2, ids[n]
            for r in range(h):
                for i in range(bw):
                    for k in range(8):
                        out.append((n, iid, (i * 8 + k, r), a + 2 + r * bw + i, k,
                                    bool(data[r * bw + i] & (128 >> k))))
        return out

    def build_map(self):
        cmap = {}
        for n, iid, (x, y), a, k, is_ink in self.pixels():
            v = self.get(a, k, is_ink)
            if v:
                key = okey(iid, y, x // 8)
                cmap.setdefault(key, [self.peek(a), 1, [0] * 8])[2][k] = v
        return cmap

    def recolour(self, cmap):
        """Object keys of cmap -> {bank: bytes} of the colour banks (keys of images this game lacks are ignored; a key of
        an image it has must hold the image's byte)."""
        have = {}
        for n, iid, (x, y), a, k, is_ink in self.pixels():
            have.setdefault(okey(iid, y, x // 8), []).append((a, k, is_ink))
        for key, e in cmap.items():
            if OBJ_KEY.match(key) and key in have:
                a = have[key][0][0]
                if e[0] != self.peek(a):
                    raise ValueError('colour map key %s: check %s, the build holds %02X' % (key, e[0], self.peek(a)))
                if any(not 0 <= v <= 255 for v in e[2]):
                    raise ValueError('colour map key %s: a value outside 0-255' % key)
        for key, px in have.items():
            e = cmap.get(key)
            for a, k, is_ink in px:
                self.put(a, k, is_ink, e[2][k] if e else 0)
        lo = self.first // 16384
        out = {lo + i: bytes(self.mem[i * 16384:(i + 1) * 16384]) for i in range(len(self.mem) // 16384)
               if lo + i in self.banks}
        if self.game != 'tid':                                   # the hook's skip table follows the colours
            g = self.g
            off = SRC_PAGE * 8192 - lo * 16384
            gt = granules(bytes(self.mem[off:off + g['pages'] * 8192]), g)
            code = bytearray(self.banks[CODE_BANK])
            code[g['syms']['gran']:g['syms']['gran'] + len(gt)] = gt
            out[CODE_BANK] = bytes(code)
        return out


def sheet_parts(objs, palette_white):
    """Sheet composites of every object image: [(image, ident, how, part dict)] for dizzy_sheets.part()."""
    out = []
    ids = idents(objs.imgs)
    for n, img in sorted(objs.imgs.items()):
        iid = ids[n]
        a, w, h, data = img
        bw = w // 2
        if not w or not h:
            continue
        pixels, entries = [], {}
        for r in range(h):
            for i in range(bw):
                key = okey(iid, r, i)
                b = data[r * bw + i]
                entries[key] = [b, 1]
                for k in range(8):
                    is_ink = bool(b & (128 >> k))
                    pixels.append((i * 8 + k, r, key, k, 1 if is_ink else 2, palette_white if is_ink else BLACK))
        out.append((n, iid, pixels, entries, bw * 8, h))
    return out


def common_palette(objects):
    """The build's Layer 2 palette as 256 RGB333 in the map's index space (255 = black; Treasure Island's own 255 is
    see-through)."""
    from .dizzy_sheets import rgb333
    b10 = objects.banks[10]
    sig = bytes.fromhex('ED914310ED91400021')
    i = b10.find(sig)
    if i < 0 or b10.find(sig, i + 1) >= 0:
        raise ValueError('no single Layer 2 palette loader in the set-up')
    at = (b10[i + 9] | b10[i + 10] << 8) - 0xC000
    pal = [rgb333(b10[at + 2 * k], b10[at + 2 * k + 1]) for k in range(256)]
    pal[0], pal[BLACK] = (0, 0, 0), (0, 0, 0)
    return pal


def is_l2(nex, game):
    try:
        Objects(nex, game)
        return True
    except (ValueError, KeyError):
        return False


def is_l2_peek(peek, game):
    """A build whose memory holds this module's colour site jumps (from its .nex banks 5 / 2 / 0)."""
    g = spec(game)
    a, e = g['sites']['row'], g['syms']['e_row']
    return (peek(a), peek(a + 1), peek(a + 2)) == (0xC3, e & 0xFF, e >> 8)
