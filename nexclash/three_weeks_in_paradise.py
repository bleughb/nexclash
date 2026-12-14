"""Three Weeks in Paradise (Mikro-Gen 1986, 48K release) engine 'three_weeks_in_paradise'. Additive module.

The same game as the 128K release (engine three_weeks), differences only: the game composes in a back buffer with a
save-under list, in DI, never in ROM; hooks (asm/three_weeks_in_paradise_hooks.asm) log each plot, the blit restores the
save-under list first (the game's own restore later writes the same bytes again) and takes the attributes from the clean
copy, so nothing differs from the original but the screen. Every figure has a fixed colour by its graphics (FIGS), never
the cell it stands in. No banks (the graphics are in the one 64K), no colour store, no go-behind scenery: the room's own
front routine puts its cells on Layer 2. Places: docs/sites/three_weeks_in_paradise.json. Facts and decisions:
games/three_weeks_in_paradise.md.
"""
import collections
import hashlib
import json
import os

from . import enginekit, hwaddr, runchecks, sitetable

T = sitetable.load('three_weeks_in_paradise')
S = T.site
RECORD = 'three_weeks_in_paradise'
ROM_ORG = 0x386E                 # not-address: the hooks' origin in the alt ROM's free area (below 0x4000)
ALT_PAGE = 24
HPG = 26
BUF = S('buffer.base')
BUFFER = (BUF, BUF + S('buffer.size'))
SCREEN = (hwaddr.SCREEN, hwaddr.PRINTER_BUFFER)     # pixels and attributes
TAIL_ADDR = BUF + 0x500          # not-address: the tail's place in the back buffer, write-first (the scan over the whole recording)
P_OR16, P_M24, P_WAL, P_OR24, P_M16 = (S('local.plot.' + n) for n in ('or16', 'm24', 'wally', 'or24', 'm16'))
P_UND, P_BL, P_WP, P_AW = S('local.save.restore'), S('copier.entry'), S('local.room.wipe'), S('local.room.built')
P_CLS, P_FX, P_AT = S('screen.clear'), S('local.room21.effect'), S('attr.writer')
P_FON, P_FOF, P_TILE = S('local.front.on'), S('local.front.off'), S('local.tile.print')
CLEAN, PAINT = S('local.attr.clean'), S('local.attr.painted')
L2PG = 68                        # not-address: Next page of Layer 2's first bank
L2BANKS = (34, 35, 36)
SLOT4 = 0x8000                   # not-address: where MMU slot 4 maps, Layer 2's window
SHD = 0x1400                     # not-address: hook page offsets
FCL = 0x1800                     # not-address: hook page offset
V_FCP = 0x37
INK = 0x130                      # not-address: hook page offset
PLOTS = (P_OR16, P_M24, P_WAL, P_OR24, P_M16)
SITE_SYM = {P_OR16: 'e_or16', P_M24: 'e_m24', P_WAL: 'e_wal', P_OR24: 'e_or24', P_M16: 'e_m16', P_UND: 'e_und',
            P_BL: 'e_bl', P_WP: 'e_wp', P_AW: 'e_aw', P_CLS: 'e_cls', P_FX: 'e_fx', P_AT: 'e_at', P_FON: 'e_fon', P_FOF: 'e_fof', P_TILE: 'e_tile'}
# the instruction bytes the stubs displace (the first 3), from the sites table
SITES_ORIG = {a: T.expected(n)[:3].hex() for a, n in (
    (P_OR16, 'local.plot.or16'), (P_M24, 'local.plot.m24'), (P_WAL, 'local.plot.wally'), (P_OR24, 'local.plot.or24'),
    (P_M16, 'local.plot.m16'), (P_UND, 'local.save.restore'), (P_BL, 'copier.entry'), (P_WP, 'local.room.wipe'),
    (P_AW, 'local.room.built'), (P_CLS, 'screen.clear'), (P_FX, 'local.room21.effect'), (P_AT, 'attr.writer'),
    (P_FON, 'local.front.on'), (P_FOF, 'local.front.off'), (P_TILE, 'local.tile.print'))}
# where the original code resumes after the hook (the replaced instruction's end; P_AW jumps to the restore)
BACK = {P_OR16: P_OR16 + 3, P_M24: P_M24 + 3, P_WAL: P_WAL + 3, P_OR24: P_OR24 + 3, P_M16: P_M16 + 3, P_UND: P_UND + 3,
        P_WP: P_WP + 3, P_AW: P_UND, P_CLS: P_CLS + 3, P_FX: P_FX + 3, P_FON: P_FON + 3, P_FOF: P_FOF + 3, P_TILE: P_TILE + 3}
INTERIOR = {a + k: a for a in SITES_ORIG for k in (1, 2)}
INTERIOR[P_BL + 3] = P_BL
PALETTE = [0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0x00, 0x03, 0xE0, 0xE7, 0x1C, 0x1F, 0xFC, 0xFF]
CBLACK = 8
CMP = list(range(0, 15)) + list(range(16, 25)) + [26, 27, 28]
ROOM, ROOMAT = S('local.var.room'), S('local.table.room.ink')
WX, WFR = S('local.var.wally.x'), S('local.var.wally.frame')
WY = WX + 1
BX, SX = S('local.var.big.x'), S('local.var.small.x')
BY, SY, SY2 = BX + 1, SX + 1, SX + 2
BASE = S('local.gfx.base')
WCOL, UCNT, UPTR = S('local.var.wally.paint'), S('local.var.save.count'), S('local.var.save.ptr')
ITEMRET, ITEMT, WALLY = S('local.item.return'), S('local.table.item.paint'), S('local.gfx.wally')
V_FX_ = 4
OUTLINE_BLACK = 0x00
V_OCFG = 0x152                  # not-address: outline: 0 as the game's (white), 1 black, 2 none (the hook page byte the NXC toggles differ in)
MINOUT = 24
PAL_AT, INKT_AT = 0x1C00, 0x1D00    # not-address: hook page offsets
FIGS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'docs', 'profiles', 'three_weeks_in_paradise_figs.json')


def load_profile():
    return enginekit.load_profile('three_weeks_in_paradise')


# figure colours by graphics range: lo, hi, ink nibble (0 = the room's), palette line << 4. First entry: Wally.
def _figs_default():
    with open(FIGS_FILE) as f:
        return [tuple(x) for x in json.load(f)]


FIGS = _figs_default()
V_N, V_PREV, V_FX, V_DROP = 0, 1, 4, 9
CACHE, NSM, NLG, ESZ = 0x1000, 14, 12, 12    # not-address: hook page offset
FLEN = (32, 64, 96, 192)
SHAPE = {0: (2, 2, 16), 1: (2, 4, 16), 2: (3, 3, 32), 3: (3, 6, 32)}    # K: columns, bytes per row, rows
_HERE = os.path.dirname(os.path.abspath(__file__))


def hook_page(code, figs=None, pal=None, outline=2):
    p = bytearray(8192)
    p[0x200:0x200 + len(code)] = code
    if 0x200 + len(code) > CACHE:
        raise ValueError('hook code reaches the cache')
    p[V_FCP] = FCL & 255
    p[V_FCP + 1] = FCL >> 8
    p[INK:INK + 16] = bytes(PALETTE)
    p[V_OCFG] = outline
    for i in range(NSM + NLG):
        e = CACHE + i * ESZ
        p[e] = 0xFF
        p[e + 10] = i * 4 if i < NSM else NSM * 4 + (i - NSM) * 6
    tab = pal if pal is not None else bytes(PALETTE) * 16
    if len(tab) != 256:
        raise ValueError('palette table is 16 x 16')
    p[PAL_AT:PAL_AT + 256] = tab
    o = INKT_AT
    for lo, hi, ink, line in (figs if figs is not None else FIGS):
        p[o:o + 6] = bytes([lo & 255, lo >> 8, hi & 255, hi >> 8, ink, line])
        o += 6
    if o > 0x1E80:     # not-address: the figure table's end in the hook page
        raise ValueError('figure table too long')
    return bytes(p)


class ThreeWeeksPatch:
    name = 'Three Weeks in Paradise (48K) figures -> hardware sprites (alt ROM stubs, page 26 at slot 0, blit without figures)'

    def __init__(self, prof=None, code=None, rom_code=None, extra_sites=(), figs=None, pal=None, outline=2, outline_colour=None):
        # outline_colour (RGB332): None the game's outline (outline= 0 / 2); 0x00 black (the "Black outline" toggle).
        # Another colour needs a free palette entry, and the 4-bit sprites have none, so it is refused, not faked.
        if outline_colour is not None:
            if outline_colour != OUTLINE_BLACK:
                raise ValueError('outline colour 0x%02X: the sprite palette has no free entry, only black (0x00) is available' % outline_colour)
            outline = 1
        self.outline = outline
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.rom_code = rom_code if rom_code is not None else bytes.fromhex(h['rom'])
        self.code = code if code is not None else bytes.fromhex(h['hook'])
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.stub_extra = bytes.fromhex(h['setup'])
        self.figs = figs if figs is not None else FIGS
        self.setup_call = 0xD000                 # not-address: the loader stub's setup origin, outside the game's memory
        self.hook_page_data = b''
        self.uses_printer_buffer = False
        self.tail_addr = TAIL_ADDR
        self.regblock = ROM_ORG + len(self.rom_code)
        if self.regblock + 20 > 0x3D00:          # not-address: the end of the free alt ROM area
            raise ValueError('ROM stubs too long')
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (ROM_ORG, self.regblock + 20)
        from .build import rom48
        rom = rom48()
        if any(b != 0xFF for b in rom[ROM_ORG:self.regblock + 20]):
            raise ValueError('alt ROM stub range is not free ($FF) in the 48K ROM')
        pg = bytearray(rom[0x2000:0x4000])       # not-address: the alt ROM's upper half in its page
        pg[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(self.rom_code)] = self.rom_code
        self.page = bytes(pg)
        self.hpage = bytearray(hook_page(self.code, self.figs, pal, outline))
        self.pal = pal
        self.sites = [(a, bytes.fromhex(old), b'\xC3' + self.syms[SITE_SYM[a]].to_bytes(2, 'little'))
                      for a, old in SITES_ORIG.items()]
        self.sites += list(extra_sites)
        self.pats = None
        self.num_patterns = 128
        self._banks()

    def _banks(self):
        self.extra_banks = {12: bytes(self.page) + bytes(8192), 13: bytes(self.hpage) + bytes(8192)}
        for b in L2BANKS:
            self.extra_banks[b] = bytes([0xE3]) * hwaddr.BANK_SIZE

    def apply(self, snap):
        if snap.is128:
            raise ValueError('expects the 48K snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        for a, old, new in self.sites:
            o = a - hwaddr.SCREEN
            if bytes(ram[o:o + len(old)]) != old:
                raise ValueError('unexpected code at 0x%04X' % a)
        for a, old, new in self.sites:
            ram[a - hwaddr.SCREEN:a - hwaddr.SCREEN + len(new)] = new
        snap.banks[5] = bytes(ram[0:hwaddr.BANK_SIZE])
        snap.banks[2] = bytes(ram[hwaddr.BANK_SIZE:2 * hwaddr.BANK_SIZE])
        snap.banks[0] = bytes(ram[2 * hwaddr.BANK_SIZE:3 * hwaddr.BANK_SIZE])
        self._banks()

    def alt_view(self, rom_get):
        lo, hi = self.altrom
        pg = self.page
        return lambda a: pg[a - 0x2000] if lo <= a < hi else rom_get(a)    # not-address: the alt ROM's upper half in its page


# ---------------------------------------------------------------------------------------------
# The plot model: independent of the hook code
# ---------------------------------------------------------------------------------------------

def nib(a):
    k = a & 7
    if not k:
        return CBLACK
    return k + 8 if a & 0x40 else k


def fig_entry(g, figs, wally=False):
    if wally:
        return figs[0][2], figs[0][3]
    for lo, hi, ink, line in figs[1:]:
        if lo <= g < hi:
            return ink, line
    return 0, 0


def plot_params(get, R, pc, figs=None):
    """-> dict(K, g, x, y, ink[4], item, wally, line) at a plotter's entry, or None (off the buffer)."""
    figs = FIGS if figs is None else figs
    a = R[0]
    w = lambda p: get(p) | get((p + 1) & 0xFFFF) << 8
    room = nib(get(ROOMAT + get(ROOM)))
    item = False
    if pc == P_OR16:
        K, g, x, y = 0, (w(BASE) + a * 32) & 0xFFFF, get(SX), get(SY)
        if get(SY2):
            return None
    elif pc == P_M16:
        K, g, x, y = 1, (w(BASE) + a * 64) & 0xFFFF, get(SX), get(SY)
        if w(R[12]) == ITEMRET:
            item = True
    elif pc == P_OR24:
        K, g, x, y = 2, (w(BASE) + a * 96) & 0xFFFF, get(BX), get(BY)
    elif pc == P_M24:
        K, g, x, y = 3, (w(BASE) + a * 192) & 0xFFFF, get(BX), get(BY)
    else:
        K, g, x, y = 3, (WALLY + get(WFR) * 192) & 0xFFFF, get(WX), get(WY)
    fi, line = fig_entry(g, figs, pc == P_WAL)
    ink = [fi or room] * 4
    if pc == P_WAL and get(WCOL):
        ink = [room] * 4
    if item:
        for i in range(4):
            v = get(ITEMT + a * 4 + i)
            if v != 255:
                ink[i] = nib(v)
    return dict(K=K, g=g, x=x, y=y, ink=ink, item=item, pc=pc, ret=w(R[12]), wally=pc == P_WAL, line=line)

def figure_masks(rd, K, g, inks0):
    """Independent of the hook code. Box coordinates, a margin of one pixel on all four sides: per box row a 32-bit int
    (bit 31 = box column 0, which is graphic column -1): opaque, fill, ring; the ring's nibble."""
    cols, S, rows = SHAPE[K]
    masked = K & 1
    vis = [0]
    n = 0
    for r in range(rows):
        row = g + r * S
        v = 0
        for c in range(cols):
            if masked:
                b = (~rd((row + c) & 0xFFFF) | rd((row + cols + c) & 0xFFFF)) & 0xFF
            else:
                b = rd((row + c) & 0xFFFF)
            n += bin(b).count('1')
            v |= b << (24 - 8 * c)
        vis.append(v >> 1)
    vis.append(0)
    empty = [0] * (rows + 2)
    if min(n, 255) < MINOUT:
        return vis, empty, empty, 0
    fill = []
    M = 0xFFFFFFFF
    for r in range(rows + 2):
        above = 0
        for k in range(r):
            above |= vis[k]
        below = 0
        for k in range(r + 1, rows + 2):
            below |= vis[k]
        v = vis[r]
        left = right = 0
        for i in range(32):
            bit = 1 << (31 - i)
            if v >> (32 - i) if i else 0:           # an opaque pixel left of i
                left |= bit
            if v & (bit - 1):                       # an opaque pixel right of i
                right |= bit
        fill.append(above & below & left & right & ~v & M)
    all_ = [a | b for a, b in zip(vis, fill)]
    ring = []
    for r in range(rows + 2):
        v = all_[r]
        x = ((v >> 1) | (v << 1)) & M
        if r:
            x |= all_[r - 1]
        if r < rows + 1:
            x |= all_[r + 1]
        ring.append(x & ~v & M)
    oc = CBLACK if (inks0 & 7) == 7 else 15
    return all_, fill, ring, oc


def set_nb(plots):
    """Parts of one figure (h_nb): 16 x 16 plots of one kind whose frames follow one another (graphics 32 or 64
    apart) and that abut exactly: 'nb' = 1 a part to the right, 2 left, 4 below, 8 above. No outline where they meet."""
    for p in plots:
        p['nb'] = 0
        if p['K'] >= 2:
            continue
        fl = 32 if p['K'] == 0 else 64
        for q in plots:
            if q is p or q['K'] != p['K'] or abs(q['g'] - p['g']) != fl:
                continue
            dx, dy = (q['x'] - p['x']) & 255, (q['y'] - p['y']) & 255
            if dy == 0:
                p['nb'] |= {16: 1, 240: 2}.get(dx, 0)
            elif dx == 0:
                p['nb'] |= {16: 4, 240: 8}.get(dy, 0)


def _parts(p, q):
    """two plots that are parts of one figure (set_nb's rule)"""
    if p['K'] != q['K'] or p['K'] >= 2 or abs(q['g'] - p['g']) != (32 if p['K'] == 0 else 64):
        return False
    dx, dy = (q['x'] - p['x']) & 255, (q['y'] - p['y']) & 255
    return (dy == 0 and dx in (16, 240)) or (dx == 0 and dy in (16, 240))


def plot_pixels(get, p, outline=0):
    """Yield (x, y, nibble, code) over the box: code 1 ink, 2 the game's black mask pixel, 0 otherwise: the added fill
    and outline, which the game's buffer does not have."""
    K, g = p['K'], p['g']
    cols, S_, rows = SHAPE[K]
    masked = K & 1
    _, fill, ring, oc = figure_masks(get, K, g, p['ink'][0])
    if oc and outline == 1:                           # the build's outline mode (V_OCFG, h_outl): 1 always black, 2 none
        oc = CBLACK
    elif outline == 2:
        oc = 0
    width = cols * 8
    nb = p.get('nb', 0)
    for r in range(-1, rows + 1):
        row = g + r * S_
        for c in range(-1, cols + 1):
            if 0 <= r < rows and 0 <= c < cols:
                gb = get((row + (cols if masked else 0) + c) & 0xFFFF)
                mb = get((row + c) & 0xFFFF) if masked else 0xFF
            else:
                gb, mb = 0, 0xFF
            q = (2 if r >= 8 else 0) + c if K < 2 and c >= 0 else 0
            for b in range(8):
                gx = c * 8 + b                        # graphic column; the margin is one pixel
                if not -1 <= gx <= width:
                    continue
                bit = 0x80 >> b
                ink = bool(gb & bit)
                out = not ink and not (mb & bit)
                code = 1 if ink else (2 if out else 0)
                n = p['ink'][q if q < 4 else 0] if ink else (CBLACK if out else 0)
                if not ink and not out:
                    sh = 30 - (gx)                    # box column gx + 1
                    if fill[r + 1] >> sh & 1:
                        n = CBLACK
                    elif ring[r + 1] >> sh & 1 and not (nb & 1 and gx == width or nb & 2 and gx == -1 or
                                                        nb & 4 and r == rows or nb & 8 and r == -1):
                        n = oc
                yield p['x'] + gx, p['y'] + r, n, code


def expected_layer(get, plots, outline=0):
    """Sprite layer {(x, y): palette line + nibble} and {(x, y): code} of the plots in plot order (later on top). A
    transparent pixel with no code leaves what is under it."""
    lay, code = {}, {}
    if any('nb' not in p for p in plots):
        set_nb(plots)
    own = {}                                          # pixel -> the plot whose own graphic pixel is there
    expected_layer.cuts = 0
    for p in sorted(plots, key=lambda q: not q.get('item')):     # items (collectables) first: under every figure
        if p['y'] >= 128:
            continue
        for x, y, n, k in plot_pixels(get, p, outline):
            if 0 <= x < 256 and 0 <= y < 128:
                if k:
                    own[(x, y)] = p
                elif n and (x, y) in own and own[(x, y)] is not p and p.get('nb') and _parts(own[(x, y)], p):
                    expected_layer.cuts += 1         # a part's outline or fill over the other part of the same figure
                if n:
                    lay[(x, y)] = n | p.get('line', 0)
                if k:
                    code[(x, y)] = k
    return lay, code


# ---------------------------------------------------------------------------------------------
# Build
# ---------------------------------------------------------------------------------------------

def build(z80, out, name, say=print):
    from . import z80tonex as zt
    from .nextboot import check
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    plain = os.path.join(out, name + '.nex')
    conv = zt.convert(z80, plain, TAIL_ADDR, True, quiet=True)
    bad = check(plain, z80, None, (conv[1], conv[1] + len(conv[2])))
    say('Plain     : %s  %s  boot %s  (tail 0x%04X)' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:300], TAIL_ADDR))
    patch = ThreeWeeksPatch()
    spr = os.path.join(out, name + '_sprites.nex')
    conv = zt.convert(z80, spr, None, True, quiet=True, patch=patch)
    bad2 = check(spr, z80, patch, (conv[1], conv[1] + len(conv[2])))
    say('Sprites   : %s  %s  boot %s' % (os.path.basename(spr), md5(spr), 'OK' if not bad2 else 'MISMATCH %s' % str(bad2[:3])[:300]))
    # the outline toggles (NXC "Outline off", "Black outline" on the sprites set): the same build, only the hook page's outline byte differs
    ok4 = True
    for mode, label in ((2, 'nooutline'), (1, 'blackoutline')):
        po = ThreeWeeksPatch(outline=mode)    # the black one is outline_colour=OUTLINE_BLACK
        fo = os.path.join(out, '%s_sprites_%s.nex' % (name, label))
        conv = zt.convert(z80, fo, None, True, quiet=True, patch=po)
        bo = check(fo, z80, po, (conv[1], conv[1] + len(conv[2])))
        ok4 = ok4 and not bo
        say('Sprites %-12s: %s  %s  boot %s' % (label, os.path.basename(fo), md5(fo), 'OK' if not bo else 'MISMATCH %s' % str(bo[:3])[:300]))
    return (not bad and not bad2 and ok4), (plain, spr), patch


# ---------------------------------------------------------------------------------------------
# Differential verification
# ---------------------------------------------------------------------------------------------

class _NS:
    def __init__(self, patch):
        self.nr = {0x07: 0, 0x50: 0xFF, 0x54: 4, 0x15: 5, 0x69: 0, 0x52: 10}
        self.X = bytearray(8192)         # the build's page, slot 2 while a pattern is made
        self.sel = 0
        self.l2 = bytearray([0xE3]) * (6 * 8192)
        self.attr = [[0, 0, 0, 0, 0] for _ in range(128)]
        self.pat = bytearray(hwaddr.BANK_SIZE)
        self.pat_ptr = 0
        self.H = bytearray(patch.hpage)
        self.R = None
        self.ports = 0
        self.fe = []

    def read(self, port):
        if port == hwaddr.PORT_NEXT_REG_DATA:
            if self.sel in (0x1E, 0x1F):          # the video line, for the blit's pace window: from T, 228 T a line
                v = (self.R[25] // 228) % 311 if self.R is not None else 0
                return (v >> 8) & 1 if self.sel == 0x1E else v & 255
            return self.nr.get(self.sel, 0)
        self.ports += 1
        return 0xFF

    def nextreg(self, reg, val):
        self.nr[reg] = val
        if 0x35 <= reg <= 0x39:
            self.attr[self.nr.get(0x34, 0) & 0x7F][reg - 0x35] = val

    def out(self, port, val):
        if port == hwaddr.PORT_NEXT_REG_SELECT:
            self.sel = val
        elif port == hwaddr.PORT_SPRITE_SLOT:
            self.pat_ptr = (val & 0x3F) * 256 + (128 if val & 0x80 else 0)
        elif port & 0xFF == 0x5B:
            self.pat[self.pat_ptr & 0x3FFF] = val
            self.pat_ptr += 1
        elif port & 0xFF == hwaddr.PORT_ULA:
            self.fe.append(val)
        else:
            self.ports += 1

    def sprite_layer(self):
        out = {}
        for i in range(128):
            a0, a1, a2, a3, a4 = self.attr[i]
            ln = a2 & 0xF0
            if not a3 & 0x80:
                continue
            x0 = a0 + (a2 & 1) * 256 - 32
            y0 = a1 + (a4 & 1) * 256 - 32
            base = (a3 & 0x3F) * 256 + (128 if a4 & 0x40 else 0)
            for j in range(16):
                for k in range(16):
                    b = self.pat[base + j * 8 + k // 2]
                    c = (b >> 4) if k % 2 == 0 else (b & 15)
                    x, y = x0 + k, y0 + j
                    if c and 0 <= x <= 255 and 0 <= y <= 127:
                        out[(x, y)] = c | ln
        return out


class _OrigView:
    def __init__(self, get):
        self.get, self.ov = get, {}

    def __getitem__(self, a):
        v = self.ov.get(a)
        return v if v is not None else self.get(a)

    def __setitem__(self, a, v):
        if a >= hwaddr.SCREEN:
            self.ov[a] = v

    def __len__(self):
        return 65536


class _PatchedView(_OrigView):
    """The patched machine: alt ROM, patch sites, slot 0 = H when mapped, slot 2 = the build page, slot 4 = Layer 2."""

    def __init__(self, get, ns, alt, psite, err):
        super().__init__(get)
        self.ns, self.alt, self.psite, self.err = ns, alt, psite, err

    def __getitem__(self, a):
        if a < hwaddr.SCREEN:
            if a < 0x2000 and self.ns.nr[0x50] == HPG:
                return self.ns.H[a]
            return self.alt(a)
        if a < 0x6000 and self.ns.nr[0x52] != 10:        # not-address: slot 2's end, MMU slots are 8K
            return self.ns.X[a - hwaddr.SCREEN]
        if 0x8000 <= a < 0xA000 and self.ns.nr[0x54] != 4:   # not-address: slot 4 (MMU slots are 8K)
            return self.ns.l2[(self.ns.nr[0x54] - L2PG) * 8192 + a - SLOT4]
        v = self.ov.get(a)
        if v is not None:
            return v
        v = self.psite.get(a)
        if v is not None:
            return v
        return self.get(a)

    def __setitem__(self, a, v):
        nr = self.ns.nr
        if a < 0x2000 and nr[0x50] == HPG:
            self.ns.H[a] = v
            return
        if a < hwaddr.SCREEN:
            self.err.append(('ROM write', a))
            return
        if a < 0x6000 and nr[0x52] != 10:                 # not-address: slot 2's end, MMU slots are 8K
            self.ns.X[a - hwaddr.SCREEN] = v
            return
        if 0x8000 <= a < 0xA000 and nr[0x54] != 4:        # not-address: slot 4 window, MMU slots are 8K
            pg = nr[0x54] - L2PG
            if 0 <= pg < 6:
                self.ns.l2[pg * 8192 + a - SLOT4] = v
            else:
                self.err.append(('slot 4: page', nr[0x54]))
            return
        self.ov[a] = v


def _sim_class():
    from .sk import _rw_simulator
    return _rw_simulator()


def _machine(Sim, mem, regs, ns, slot=None):
    from .nextmodel import _machine as m
    return m(Sim, mem, regs, ns, slot)


def _run_until(sim, stop, limit=6000000):
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while not stop(R):
        ops[mem[R[24]]]()
        n += 1
        if n > limit:
            return False
    return True


class _Dummy:
    hpage = bytes(8192)


def _replay(rzx_path, stop, S_, next_frame):
    import skoolkit.rzxplay as rzxplay
    from . import rzx as RZ
    import tempfile
    fd, tmp = tempfile.mkstemp(suffix='.rzx')
    os.close(fd)
    RZ.strip(rzx_path, tmp)
    old = (rzxplay.RZXTracer.next_frame, rzxplay.Simulator, rzxplay.CSimulator)
    nf0 = old[0]
    rzxplay.RZXTracer.next_frame, rzxplay.Simulator, rzxplay.CSimulator = lambda self: (next_frame(), nf0(self))[1], S_, None
    try:
        try:
            rzxplay.main(['--python', '--quiet', '--no-screen', '--fps', '0'] + (['--stop', str(stop)] if stop else []) + [tmp])
        except SystemExit:
            pass
    finally:
        rzxplay.RZXTracer.next_frame, rzxplay.Simulator, rzxplay.CSimulator = old
        os.remove(tmp)


class _Mem:
    """The replay's 48K memory (a list) with a check on writes to a patch site."""

    def __init__(self, m, on_write):
        self.m, self.on_write = m, on_write

    def __len__(self):
        return len(self.m)

    def __getitem__(self, a):
        return self.m[a]

    def __setitem__(self, a, v):
        if type(a) is int:
            self.on_write(a)
        self.m[a] = v


ULA_LOG = None
def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """-> (Counter, examples, states, graphics). Replays the ORIGINAL game; at each patch site original and patched code
    run from the same state and are compared; each commit checks the sprite layer against an independent plot model, and
    ULA + sprites against the original's own buffer pixel by pixel."""
    from skoolkit.simulator import Simulator
    Sim = _sim_class()
    c = collections.Counter()
    ex = collections.defaultdict(list)
    psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}
    site_bytes = {a + k: old[k] for a, old, new in patch.sites for k in range(len(old))}
    ns = _NS(patch)
    st = {'frame': 0, 'prev': None, 'plots': [], 'clean': None, 'hookT': 0, 'gf': 0, 'fx': False,
          'front_on': False, 'fcells': set(), 'front': set()}
    states = []

    def fail(k, info=()):
        c[k + '!'] += 1
        if len(ex[k]) < 5:
            ex[k].append((st['frame'],) + tuple(info))

    def pair(pc, get, R):
        regs = list(R)
        err = []
        sp0 = regs[12]
        if pc == P_BL:
            ret = get(sp0) | get((sp0 + 1) & 0xFFFF) << 8
            stop_ = lambda r: r[24] == ret and r[12] == (sp0 + 2) & 0xFFFF
        else:
            tgt = BACK[pc]
            stop_ = lambda r: r[24] == tgt
        o = _OrigView(get)
        so = _machine(Sim, o, list(regs), _NS(_Dummy), 'o')
        if not _run_until(so, stop_):
            fail('original did not return', (hex(pc),))
            return None
        p = _PatchedView(get, ns, patch.alt_view(get), psite, err)
        sp_ = _machine(Sim, p, list(regs), ns, 'p')
        t0 = sp_.registers[25]
        if not _run_until(sp_, stop_):
            fail('patched did not return', (hex(pc),))
            return None
        dt = (sp_.registers[25] - t0) - (so.registers[25] - regs[25])
        st['hookT'] += dt
        c['hook T at 0x%04X' % pc] += dt
        if pc == P_BL:
            st.setdefault('commitT', []).append((len(st['plots']), dt, so.registers[25] - regs[25]))
        for i in CMP:
            a, b = so.registers[i], sp_.registers[i]
            if i == 1 and pc == P_BL:              # bits 3 and 5 follow the last byte copied; game code overwrites them
                a, b = a & 0xD7, b & 0xD7
            if a != b:
                fail('registers differ', (hex(pc), i, a, b))
        excl_s = pc == P_BL
        excl_b = pc in (P_BL, P_WP)
        dm = []
        for a in set(o.ov) | set(p.ov):
            if a in psite:
                continue
            if excl_s and SCREEN[0] <= a < SCREEN[1]:
                continue
            if excl_b and BUFFER[0] <= a < BUFFER[1]:
                continue
            if excl_s and (sp0 - 2) & 0xFFFF <= a < sp0 + (65536 if sp0 < 2 else 0):   # dead stack: the original's CALL of the LDI chain
                continue
            if o.ov.get(a, get(a)) != p.ov.get(a, get(a)):
                dm.append(a)
        if dm:
            fail('memory differs', (hex(pc), len(dm), [hex(a) for a in sorted(dm)[:4]]))
        if not excl_s and any(SCREEN[0] <= a < SCREEN[1] for a in p.ov):
            fail('screen written by a hook', (hex(pc),))
        if (ns.nr[0x50], ns.nr[0x52], ns.nr[0x54], ns.nr[0x07]) != (0xFF, 10, 4, 0):
            fail('MMU / speed not restored', (hex(pc), ns.nr[0x50], ns.nr[0x52], ns.nr[0x54], ns.nr[0x07]))
            ns.nr.update({0x50: 0xFF, 0x52: 10, 0x54: 4, 0x07: 0})
        if ns.ports:
            fail('port access in a hook', (hex(pc), ns.ports))
            ns.ports = 0
        for e in err:
            fail(str(e[0]), (hex(pc),) + tuple(e[1:]))
        if R[26] and pc not in (P_CLS,):
            fail('hook with interrupts on', (hex(pc),))
        c['pairs 0x%04X' % pc] += 1
        return so, o, sp_, p

    def commit_checks(get, p, plots):
        c['commits'] += 1
        st['gf'] += 1
        # the clean buffer the hook made; the original's buffer holds the figures
        pget = lambda a: p.ov.get(a, get(a))
        exp, code = expected_layer(get, plots, patch.outline)
        lay = ns.sprite_layer()
        c['sprite pixels compared'] += len(exp)
        if expected_layer.cuts:
            fail('a figure cut by its other part\'s outline', (expected_layer.cuts,))
        # on the sprite layer itself: every ink pixel of a part shows in its colour unless a later figure's own pixel covers it
        order = sorted([q for q in plots if q['y'] < 128], key=lambda q: not q.get('item'))
        cut_ = 0
        for i, q in enumerate(order):
            if not q.get('nb'):
                continue
            later = set()                    # what later figures draw: all of another figure, only the own pixels of a part
            for q2 in order[i + 1:]:
                pt = _parts(q, q2)
                later |= {(x, y) for x, y, n, k in plot_pixels(get, q2, patch.outline) if k or (n and not pt)}
            for x, y, n, k in plot_pixels(get, q, patch.outline):
                if k == 1 and n and 0 <= x < 256 and 0 <= y < 128 and (x, y) not in later and lay.get((x, y)) != n | q.get('line', 0):
                    cut_ += 1
        if cut_:
            fail('a part of a figure not shown whole on the sprite layer', (cut_,))
        for q in plots:
            if q.get('nb') and q['y'] < 128:
                c['multi-part figure plots'] += 1
                st.setdefault('parts', collections.Counter())['%04X K%d nb%d' % (q['g'], q['K'], q['nb'])] += 1
        if lay != exp:
            d = [k for k in set(lay) | set(exp) if lay.get(k) != exp.get(k)]
            fail('sprite layer differs from the plots', (len(d), sorted(d)[:3], [(lay.get(k), exp.get(k)) for k in sorted(d)[:3]], [(hex(q['pc']), q['x'], q['y'], hex(q['g'])) for q in plots], [(i, a) for i, a in enumerate(ns.attr) if a[3] & 0x80][:12]))
        wrapx = any(q['x'] + (24 if q['K'] >= 2 else 16) > 248 for q in plots)   # the buffer wraps past column 31
        front_check(get, pget)
        black_check(exp)
        front = st['front']
        bad = 0
        # collectables go under every figure: where an item and another figure overlap the original shows whichever
        # was plotted last; these pixels are counted, not compared
        under = set()
        its_ = [q for q in plots if q.get('item') and q['y'] < 128]
        oth_ = [q for q in plots if not q.get('item') and q['y'] < 128]
        if its_ and oth_:
            a_ = expected_layer(get, its_, patch.outline)
            b_ = expected_layer(get, oth_, patch.outline)
            under = (set(a_[0]) | set(a_[1])) & (set(b_[0]) | set(b_[1]))
            c['item pixels kept under a figure'] += len(under)
        for y in range(128):
            base = BUF + y * 32
            for b in range(32):
                if (b, y >> 3) in front:        # Layer 2 shows the tile: front_check
                    continue
                ob = get(base + b)
                cb = pget(base + b)
                for i in range(8):
                    if (b * 8 + i, y) in under:
                        continue
                    k = code.get((b * 8 + i, y))
                    bit = 0x80 >> i
                    want = (k == 1) if k else bool(cb & bit)
                    if bool(ob & bit) != want:
                        bad += 1
        if bad:
            if wrapx:
                c['margin wrap pixels (original only)'] += bad
            else:
                fail('ULA + sprites differ from the original buffer', (bad, [(q['pc'], q['x'], q['y']) for q in plots][:6]))
        # the ULA play area: pixels = clean buffer via the line map, attributes = clean copy (or the painted one with the effect)
        bad = 0
        src = PAINT if st['fx'] else CLEAN
        for row in range(16):
            for col in range(32):
                if pget(hwaddr.ATTR + row * 32 + col) != get(src + row * 32 + col):
                    bad += 1
        for y in range(128):
            sa = hwaddr.SCREEN | ((y & 0xC0) << 5) | ((y & 7) << 8) | ((y & 0x38) << 2)
            for col in range(32):
                if pget(sa + col) != pget(BUF + y * 32 + col):
                    bad += 1
        if bad:
            fail('ULA play area is not the scenery', (bad,))
        # by layer: what moves on the ULA? Cells of the clean buffer and clean attributes that change within a room
        rm = get(ROOM)
        snap_ = (rm, tuple(tuple(pget(BUF + y_ * 32 + b_) for y_ in range(r_ * 8, r_ * 8 + 8)) + (get(CLEAN + r_ * 32 + b_),) for r_ in range(16) for b_ in range(32)))
        if st.get('ula') and st['ula'][0] == rm and not st.get('fresh'):
            ch = sum(1 for i_, v_ in enumerate(snap_[1]) if v_ != st['ula'][1][i_] and (i_ % 32, i_ // 32) not in front)
            if ch:
                c['ULA cells changed, room %d' % rm] += ch
                if ULA_LOG is not None:
                    ULA_LOG.append((st['frame'], rm, [(i_ % 32, i_ // 32) for i_, v_ in enumerate(snap_[1]) if v_ != st['ula'][1][i_] and (i_ % 32, i_ // 32) not in front]))
        st['ula'] = snap_
        st['fresh'] = False
        c['max sprites in a frame'] = max(c['max sprites in a frame'], sum(1 for a in ns.attr if a[3] & 0x80))
        c['max plots in a frame'] = max(c['max plots in a frame'], len(plots))
        if ns.H[V_DROP]:
            fail('figures dropped', (ns.H[V_DROP],))
            ns.H[V_DROP] = 0
        if ns.H[V_N]:
            fail('log not empty after the commit')

    def front_check(get, cget=None):
        cget = cget or get              # the clean buffer (the hook's restore): the original's holds the figures
        front = st['front'] = {(c_, r_) for c_, r_ in st['fcells'] if c_ < 32 and r_ < 16}
        st['fcells'] = set()
        c['front cells checked'] += len(front)
        bad = 0
        for c_, r_ in front:
            at = get(CLEAN + r_ * 32 + c_)
            br = 8 if at & 0x40 else 0
            ink, pap = PALETTE[(at & 7) + br] or 0xE3, PALETTE[((at >> 3) & 7) + br] or 0xE3    # black: transparent
            for l in range(8):
                y = r_ * 8 + l
                v = cget(BUF + y * 32 + c_)        # the tile without a figure over it: Layer 2 is in front of the sprites
                for b in range(8):
                    if ns.l2[y * 256 + c_ * 8 + b] != (ink if v & (0x80 >> b) else pap):
                        bad += 1
        if bad:
            fail('Layer 2 differs from the front tiles', (bad, sorted(front)[:6]))
        if ns.nr[0x69] != 0x80:
            fail('Layer 2 not on at a commit')
        # nothing else on Layer 2
        for r_ in range(16):
            for c_ in range(32):
                if (c_, r_) not in front and any(ns.l2[(r_ * 8 + l) * 256 + c_ * 8 + b] != 0xE3 for l in (0, 3, 7) for b in (0, 3, 7)):
                    if (c_, r_) not in st.setdefault('l2seen', set()):
                        st['l2seen'].add((c_, r_))
                        c['Layer 2 cells kept from an earlier frame'] += 1

    def black_check(exp):
        # no figure pixel may sit under a black front pixel (Layer 2 over the sprites)
        n_ = 0
        for c_, r_ in st['front']:
            for l in range(8):
                y = r_ * 8 + l
                for b in range(8):
                    x = c_ * 8 + b
                    if ns.l2[y * 256 + x] == 0x00 and (x, y) in exp:
                        n_ += 1
        c['figure pixels under the front layer checked for black'] += 1
        if n_:
            fail('a figure pixel under a black front pixel', (n_, st['frame']))

    def on_event(pc, get, R):
        for a in range(pc, pc + 3):
            if get(a) != site_bytes[a]:
                fail('site bytes changed in the game', (hex(pc),))
                return
        if pc == P_TILE:
            if st['front_on']:
                st['fcells'].add((R[5], R[4]))
            pair(pc, get, R)
            return
        if pc in (P_FON, P_FOF):
            st['front_on'] = pc == P_FON
            pair(pc, get, R)
            return
        if pc in PLOTS:
            pr = plot_params(get, R, pc, patch.figs)
            pair(pc, get, R)
            if pr is None:
                c['plots off the buffer'] += 1
            else:
                if pr['y'] >= 128:
                    c['plots with y >= 128'] += 1
                st['plots'].append(pr)
                c['plots 0x%04X' % pc] += 1
                st.setdefault('rets', collections.Counter())[(pc, pr['ret'])] += 1
                st.setdefault('gfx', set()).add((pr['K'], pr['g']))
            return
        if pc == P_FX:
            st['fx'] = True
            c['effect runs (room %d)' % get(ROOM)] += 1
            pair(pc, get, R)
            return
        if pc == P_BL:
            if collect and len(states) < collect and st['plots'] and st['frame'] >= st.get('next_c', 0):
                st['next_c'] = st['frame'] + 300
                states.append(dict(R=list(R), mem=bytes(get(a) for a in range(65536)), H=bytes(ns.H),
                                   plots=[dict(q) for q in st['plots']]))
            res = pair(pc, get, R)
            if res:
                commit_checks(get, res[3], st['plots'])
                st['clean'] = {a: v for a, v in res[3].ov.items() if BUFFER[0] <= a < BUFFER[1]}
                st['clean_rest'] = True
            st['plots'] = []
            st['fx'] = False
            return
        if pc == P_UND:
            # the original's restore must write what the hook's restore already wrote
            if st.get('clean_rest'):
                sp0 = R[12]
                ret = get(sp0) | get((sp0 + 1) & 0xFFFF) << 8
                o = _OrigView(get)
                so = _machine(Sim, o, list(R), _NS(_Dummy), 'o')
                if _run_until(so, lambda r: r[24] == ret and r[12] == (sp0 + 2) & 0xFFFF):
                    d = [a for a in set(st['clean']) | {a for a in o.ov if BUFFER[0] <= a < BUFFER[1]}
                         if st['clean'].get(a, get(a)) != o.ov.get(a, get(a))]
                    if d:
                        fail('the hook\'s restore differs from the game\'s own', (len(d), hex(sorted(d)[0])))
                    c['restores compared'] += 1
                st['clean_rest'] = False
            if ns.H[V_N]:
                c['plots pending at the restore'] += 1
            pair(pc, get, R)
            if ns.H[V_N]:
                fail('plots left after the restore')
            st['plots'] = []
            st['fcells'] = set()
            return
        if pc == P_WP:
            st['fresh'] = True
            res = pair(pc, get, R)
            if res:
                st['clean'] = {a: v for a, v in res[3].ov.items() if BUFFER[0] <= a < BUFFER[1]}
                st['clean_rest'] = True
                if any(a[3] & 0x80 for a in ns.attr):
                    fail('sprites on show during the wipe')
                if ns.nr[0x69] != 0 or any(v != 0xE3 for v in ns.l2):
                    fail('Layer 2 on show during the wipe')
            return
        if pc == P_AW:
            res = pair(pc, get, R)
            if res:
                exp, code = expected_layer(get, st['plots'], patch.outline)
                lay = ns.sprite_layer()
                c['commits after a wipe'] += 1
                c['sprite pixels compared'] += len(exp)
                if lay != exp:
                    fail('sprite layer differs from the plots (wipe)', (len({k for k in set(lay) | set(exp) if lay.get(k) != exp.get(k)}),))
                front_check(get, lambda a, o_=res[3].ov: o_.get(a, get(a)))
                black_check(exp)
                if ns.H[V_DROP]:
                    fail('figures dropped', (ns.H[V_DROP],))
                    ns.H[V_DROP] = 0
            st['plots'] = []
            return
        if pc == P_CLS:
            fe0 = len(ns.fe)
            res = pair(pc, get, R)
            if res and any(a[3] & 0x80 for a in ns.attr):
                fail('sprites on show after a clear')
            if ns.nr[0x69] != 0:
                fail('Layer 2 on show after a clear')
            if len(ns.fe) - fe0 != 1 or (ns.fe and ns.fe[-1] != 0):
                fail('clear: border write differs')
            return

    class S_(Simulator):
        def __init__(self, memory, registers=None, state_=None, config=None):
            def written(a):
                if a in psite:
                    fail('game wrote a patch site', (hex(a),))
            mem = _Mem(memory, written)
            super().__init__(mem, registers, state_, config)
            R, ops = self.registers, self.opcodes
            get = lambda a: memory[a]

            def mk(f):
                def g():
                    pc = R[24]
                    prev, st['prev'] = st['prev'], pc
                    if pc in INTERIOR and not (prev is not None and INTERIOR[pc] <= prev < pc):
                        fail('jump into a patched instruction', (hex(pc), prev))
                    if pc in SITES_ORIG and pc != P_AT:
                        on_event(pc, get, R)
                    f()
                return g
            for i in range(256):
                ops[i] = mk(ops[i])

    def nf():
        st['frame'] += 1
        c['frames'] = st['frame']
        if progress and st['frame'] % 500 == 0:
            progress(st['frame'], c)

    _replay(rzx_path, stop, S_, nf)
    c['hook T per game frame'] = st['hookT'] // max(1, st['gf'])
    ex['callers'] = sorted(('%04X' % a, '%04X' % b, n) for (a, b), n in st.get('rets', {}).items())
    ex['graphics seen'] = len(st.get('gfx', ()))
    ex['multi-part figures'] = dict(st.get('parts', collections.Counter()).most_common(12))
    ex['commit T'] = st.get('commitT', [])
    st_gfx = st.get('gfx', set())
    return c, ex, states, st_gfx


def unit_tests(patch, states, negatives=()):
    """Cases the recordings do not reach, on captured states: every plot with x, y at the edges, a full log, cache
    pressure; the guard (plots logged, then the save-under list consumed) and the effect flag."""
    c = collections.Counter()
    Sim = _sim_class()
    f = []
    psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}

    def run_commit(pt, st, plots_regs, ns=None):
        ns = ns or _NS(pt)
        ns.H[V_N] = 0
        get = lambda a: st['mem'][a]
        err = []
        p = _PatchedView(get, ns, pt.alt_view(get), psite, err)
        out = []
        for pc, regs, over in plots_regs:
            p.ov.update(over)
            sim = _machine(Sim, p, list(regs), ns, 'p')
            gt = lambda a: p.ov.get(a, get(a))
            pr = plot_params(gt, regs, pc, pt.figs)
            sim.registers[24] = pc
            tgt = BACK[pc]
            if not _run_until(sim, lambda r: r[24] == tgt, 200000):
                err.append(('plot did not return', pc))
                break
            if pr:
                out.append(pr)
        regs = list(st['R'])
        ret = hwaddr.SCREEN
        sp0 = regs[12]
        p.ov[sp0], p.ov[(sp0 + 1) & 0xFFFF] = ret & 255, ret >> 8
        sim = _machine(Sim, p, regs, ns, 'p')
        sim.registers[24] = P_BL
        if not _run_until(sim, lambda r: r[24] == ret):
            err.append(('commit did not return',))
        gt = lambda a: p.ov.get(a, get(a))
        return ns, out, err, gt

    def case(pt, st, pc, a, x, y):
        regs = list(st['R'])
        regs[0] = a
        if pc in (P_OR16, P_M16):
            over = {SX: x, SY: y, SY2: 0}
        elif pc in (P_M24, P_OR24):
            over = {BX: x, BY: y}
        else:
            over = {WX: x, WY: y, WFR: a}
        return pc, regs, over

    for st in states:
        for pc in PLOTS:
            for x, y in ((0, 0), (7, 3), (232, 96), (239, 111), (240, 112), (248, 120), (255, 127), (128, 130)):
                for a in (0, 1):
                    item = case(patch, st, pc, a, x, y)
                    ns, plots, err, gt = run_commit(patch, st, [item])
                    exp, _ = expected_layer(gt, plots, patch.outline)
                    lay = ns.sprite_layer()
                    c['cases'] += 1
                    if err:
                        f.append(('error', hex(pc), x, y, err[:2]))
                        c['case error!'] += 1
                    if lay != exp:
                        f.append(('layer', hex(pc), x, y, a, len(set(lay) ^ set(exp))))
                        c['layer differs!'] += 1
        # a full log and more: 30 plots; 24 kept, the rest counted
        items = [case(patch, st, P_M16, i & 7, 8 * i, 16 + i) for i in range(30)]
        ns, plots, err, gt = run_commit(patch, st, items)
        c['full log cases'] += 1
        if ns.H[V_DROP] != 6:
            c['full log: drop count wrong!'] += 1
            f.append(('drop', ns.H[V_DROP]))
        # cache pressure: more graphics than entries, over several commits, the same NS
        ns = _NS(patch)
        for round_ in range(6):
            items = [case(patch, st, P_M24, (round_ * 7 + i) & 7, 20 * i, 20) for i in range(5)] + \
                    [case(patch, st, P_OR16, (round_ * 11 + i) & 63, 8 * i, 8) for i in range(9)]
            ns, plots, err, gt = run_commit(patch, st, items, ns)
            exp, _ = expected_layer(gt, plots, patch.outline)
            c['pressure commits'] += 1
            if ns.sprite_layer() != exp:
                c['pressure: layer differs!'] += 1
                lay_ = ns.sprite_layer()
                d_ = sorted(k for k in set(lay_) | set(exp) if lay_.get(k) != exp.get(k))
                f.append(('pressure', round_, len(d_), d_[:4], [(lay_.get(k), exp.get(k)) for k in d_[:4]], ns.H[V_DROP],
                          [(hex(q['pc']), q['x'], q['y'], hex(q['g']), q['ink'][0]) for q in plots], hex(st['mem'][BASE] | st['mem'][BASE + 1] << 8)))
        # plots logged, then the save-under list consumed with no blit between: they must go (no recording reaches this)
        item = case(patch, st, P_M16, 1, 40, 40)
        ns = _NS(patch)
        get0 = lambda a: st['mem'][a]
        err = []
        pv = _PatchedView(get0, ns, patch.alt_view(get0), psite, err)
        pv.ov.update(item[2])
        sim = _machine(Sim, pv, list(item[1]), ns, 'p')
        sim.registers[24] = P_M16
        _run_until(sim, lambda r: r[24] == BACK[P_M16], 200000)
        c['guard cases'] += 1
        if ns.H[V_N] != 1:
            c['guard: the plot was not logged!'] += 1
        sim = _machine(Sim, pv, list(st['R']), ns, 'p')
        sim.registers[24] = P_UND
        _run_until(sim, lambda r: r[24] == BACK[P_UND], 200000)
        if ns.H[V_N] != 0:
            c['guard: plots survive the restore!'] += 1
            f.append(('plots survive', ns.H[V_N]))
        # the effect: room 21's flag makes the next blit show the painted attributes
        ns = _NS(patch)
        err = []
        pv = _PatchedView(get0, ns, patch.alt_view(get0), psite, err)
        sim = _machine(Sim, pv, list(st['R']), ns, 'p')
        sim.registers[24] = P_FX
        _run_until(sim, lambda r: r[24] == BACK[P_FX], 200000)
        c['effect cases'] += 1
        if not ns.H[V_FX_]:
            c['effect: flag not set!'] += 1
            f.append(('effect flag', ns.H[V_FX_]))
    return c, f


def negative_patches(patch):
    """Broken builds. Each must be seen by verify on the real recording: {name: patch}."""
    out = {}
    code = bytes(patch.code)
    rom = bytes(patch.rom_code)
    prof = patch.prof
    sy = {k: int(v, 16) for k, v in prof['hooks']['syms'].items()}

    def mk(name, code2=None, rom2=None, extra=()):
        p = ThreeWeeksPatch(prof, code=code2 or code, rom_code=rom2 or rom, figs=patch.figs, pal=patch.pal, outline=patch.outline)
        if extra:
            p.sites = [s for s in p.sites if s[0] not in extra]
        out[name] = p

    def patch_at(buf, pat, off, val, start=0):
        k = bytes(buf).index(bytes(pat), start)
        buf[k + off] = val
    # 1. the blit keeps the figures: h_rest returns at once
    i = sy['h_rest'] - 0x200
    c1 = bytearray(code)
    c1[i] = 0xC9
    mk('no restore before the blit', bytes(c1))
    # 2. the attributes from the painted buffer
    r = bytearray(rom)
    patch_at(r, [0x21, CLEAN & 255, CLEAN >> 8], 2, PAINT >> 8)
    mk('blit with the painted attributes', None, bytes(r))
    # 3. a plot's x is off by one: h_spr adds 33
    c3 = bytearray(code)
    patch_at(c3, [0x7A, 0xC6, 31], 2, 32)
    mk('sprite x off by one', bytes(c3))
    # 4. the hook loses a register: e_or16 does not put BC back
    r = bytearray(rom)
    k = sy['e_or16'] - ROM_ORG
    pos = bytes(r).index(bytes([0xE1, 0xD1, 0xC1, 0xF1]), k)
    r[pos + 2] = 0x00
    r[pos + 3] = 0xF1
    mk('a plot hook loses BC (stack off)', None, bytes(r))
    # 5. Wally's frame: the wrong graphics
    c5 = bytearray(code)
    k = code.index(bytes([0x01, WALLY & 255, WALLY >> 8]))
    c5[k + 1] = (WALLY + 192) & 255
    c5[k + 2] = (WALLY + 192) >> 8
    mk('Wally with the next frame', bytes(c5))
    # 6. the game's mask pixels left out: h_px's black -> transparent
    c6 = bytearray(code)
    k = sy['h_px'] - 0x200
    patch_at(c6, [0xCB, 0x7B, 0x20], 5, 0, k)
    mk('no mask pixels', bytes(c6))
    # 7. the pending plots are not dropped at the restore: e_und keeps V_N
    r = bytearray(rom)
    k = sy['e_und'] - ROM_ORG
    pos = bytes(r).index(bytes([0x36, 0x00]), k)
    r[pos], r[pos + 1] = 0x00, 0x00
    mk('plots survive the restore', None, bytes(r))
    # 9. the front routine's cells are not noted: figures in front of the tiles
    r = bytearray(rom)
    k = sy['e_fon'] - ROM_ORG
    pos = bytes(r).index(bytes([0x36, 0x01]), k)
    r[pos + 1] = 0
    mk('no Layer 2 front cells', None, bytes(r))
    # 8. no hide of old sprites on a clear
    r = bytearray(rom)
    k = sy['e_cls'] - ROM_ORG
    pos = bytes(r).index(bytes([0xED, 0x91, 0x38, 0x00]), k)
    r[pos + 3] = 0x80
    mk('clear leaves sprites', None, bytes(r))
    # 12. figures in the room's colour, not their own
    c = bytearray(code)
    k = sy['h_ink'] - 0x200
    pos = code.index(bytes([0x21, 0x06, 0x1D]), k)        # LD HL,INKT+6
    c[pos + 1], c[pos + 2] = 0xF0, 0x1F                   # an empty table
    mk('fixed colours ignored', bytes(c))
    # Ignore the mode byte, restoring the original white ring.
    c = bytearray(code)
    k = code.index(bytes([0x3A, V_OCFG & 255, V_OCFG >> 8]), sy['h_outl'] - 0x200)
    c[k:k + 3] = bytes([0xAF, 0, 0])
    mk('white ring restored', bytes(c))
    # 14. no fill
    c = bytearray(code)
    k = sy['h_px'] - 0x200
    patch_at(c, [0xCB, 0x7D, 0x3E, CBLACK], 3, 0, k)
    mk('no fill', bytes(c))
    # 15. room 21's effect not passed on: the blit shows the clean attributes
    r = bytearray(rom)
    k = sy['e_fx'] - ROM_ORG
    pos = bytes(r).index(bytes([0x36, 0x01]), k)
    r[pos + 1] = 0
    mk('the effect not shown', None, bytes(r))
    # 17. the box's margin row lost: the outline a row down from where it belongs, so the top row goes
    c = bytearray(code)
    k = sy['h_outl'] - 0x200
    pos = code.index(bytes([0x11, 0x00, 0x41]), k + 16)   # LD DE,OUTL in the ring
    c[pos + 1] = 4
    out['outline a row down'] = ThreeWeeksPatch(prof, code=bytes(c), outline=1)
    # 18-19. the pace window (x_pad in e_at): the wait must leave registers and the clock as the original's blit
    k = sy['e_at'] - ROM_ORG
    r = bytearray(rom)
    pos = bytes(r).index(bytes([0xF5, 0xC5, 0xD5, 0xCD]), k)            # push af, bc, de; call x_pad
    r[pos] = 0
    pos2 = bytes(r).index(bytes([0xD1, 0xC1, 0xF1]), pos)               # pop de, bc, af
    r[pos2 + 2] = 0
    mk('the pace wait loses AF', None, bytes(r))
    r = bytearray(rom)
    a = sy['spd_outw']                                                  # call spd_outw: the latched speed back
    pos = bytes(r).index(bytes([0xCD, a & 255, a >> 8]), k)
    r[pos:pos + 3] = bytes(3)
    mk('the blit left at 28 MHz', None, bytes(r))
    return out


# negatives: the recordings (name, frames; 0 = whole) that reach each case, first that detects counts
# the effect: room 21 is on the recording from frame 37,208 (74 effect runs), so the whole recording is the plan.
# The restore guard: no restore of the recording's 17,619 has a plot pending, so its unit case (unit_tests) carries it
NEG_PLAN = {'plots survive the restore': [], 'the effect not shown': [('t48_play', 0)]}
NEG_DEFAULT = [('t48_play', 3000)]


def _verify_one(patch, r, stop, say, label):
    import time
    t = time.time()
    c, ex, st, g = verify(patch, r, stop=stop, collect=3)
    fails = {k: v for k, v in c.items() if k.endswith('!')}
    say('Verify    : %s%s  %d frames, %d commits (+%d after wipes, max %d sprites, %d plots), %d sprite pixels, %d restores, %.0fs -> %s' % (
        label, os.path.basename(r), c['frames'], c['commits'], c['commits after a wipe'], c['max sprites in a frame'], c['max plots in a frame'],
        c['sprite pixels compared'], c['restores compared'], time.time() - t, 'IDENTICAL' if not fails else 'FAILED %s' % fails))
    say('            pairs: %s' % ', '.join('%s %d' % (k[6:], v) for k, v in sorted(c.items()) if k.startswith('pairs ')))
    say('            hook T per game frame %d (simulator T; hooks at 28 MHz); %s' % (
        c['hook T per game frame'], ', '.join('%s %d' % (k, v) for k, v in sorted(c.items())
                                              if k.startswith(('margin', 'hook T at', 'plots')))))
    say('            callers: %s' % str(ex.pop('callers', ''))[:900])
    say('            graphics seen: %s' % ex.pop('graphics seen', ''))
    for k, v in ex.items():
        say('            %s: %s' % (k, str(v)[:300]))
    return not fails, st


def _workers(n):
    """Pool size for n replays; NEXCLASH_WORKERS=1 runs them one by one in this process (the serial run)."""
    return max(1, min(n, int(os.environ.get('NEXCLASH_WORKERS', 0)) or os.cpu_count() or 1))


class _Later:
    """A serial stand-in for a pool's submit: the job runs in this process when its result is asked for."""
    def __init__(self, fn, *args):
        self.fn, self.args = fn, args

    def result(self):
        return self.fn(*self.args)


def _verify_job(patch, r, stop, label):
    """One replay (module level: a pool worker) -> (report lines, passed, its first 2 states: auto uses 2 at most)."""
    lines = []
    good, st = _verify_one(patch, r, stop, lines.append, label)
    return lines, good, st[:2]


def _negative_one(p, plan):
    """Broken build p on plan [(rzx, frames)], the first that detects counts -> the result text (a pool worker)."""
    res = 'NOT DETECTED'
    for r, n in plan:
        try:
            c, _, _, _ = verify(p, r, stop=n or None)
            fl = {k: v for k, v in c.items() if k.endswith('!')}
            if fl:
                res = 'DETECTED %s %s' % (os.path.basename(r), str(fl)[:120])
        except Exception as e:                      # a crash of the broken build's run is a detection too
            res = 'DETECTED %s (raised %s)' % (os.path.basename(r), type(e).__name__)
        if res.startswith('DETECTED'):
            break
    return res


def start_negatives(rzxs, patch=None, submit=_Later):
    """The negatives' runs queued with submit (a pool's; default: run later in this process) -> [(name, job or None)]."""
    by = {os.path.splitext(os.path.basename(r))[0]: r for r in rzxs}
    out = []
    for name, p in negative_patches(patch or ThreeWeeksPatch()).items():
        plan = [(by[k], n) for k, n in NEG_PLAN.get(name, NEG_DEFAULT) if k in by]
        out.append((name, submit(_negative_one, p, plan) if plan else None))
    return out


def negatives(rzxs, say, patch=None, started=None, unit=None):
    """negative_patches on the recordings that reach each case (NEG_PLAN); -> (detected, total, outcomes). started: the
    jobs start_negatives queued (default: run here, one by one); reported in NEG order whatever order they finish in.
    unit {name: bool}: a case no recording reaches is counted caught when its unit case detects the fault."""
    det = tot = 0
    outcomes = {}
    for name, job in (started if started is not None else start_negatives(rzxs, patch)):
        if job is None:
            if (unit or {}).get(name):
                det += 1
                tot += 1
                outcomes[name] = True
                say('Negative  : %-38s no recording reaches it; its unit case DETECTED it' % name)
            else:
                outcomes[name] = None
                say('Negative  : %-38s not run (no recording reaches it, no unit case caught it)' % name)
            continue
        tot += 1
        res = job.result()
        det += res.startswith('DETECTED')
        outcomes[name] = res.startswith('DETECTED')
        say('Negative  : %-38s %s' % (name, res))
    return det, tot, outcomes


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : three_weeks_in_paradise (back buffer + save-under; blit without figures; every figure -> sprites)')
    ok, (plain, spr), patch = build(z80, out, name, say)
    states = []
    stop = getattr(a, 'quick', None)
    rzxs = list(a.rzx or [])
    jobs = [(patch, r, '') for r in rzxs]
    nneg = len(negative_patches(patch)) if rzxs and not stop else 0
    nw = _workers(len(jobs) + nneg)
    import concurrent.futures
    pool = concurrent.futures.ProcessPoolExecutor(nw) if nw > 1 else None
    submit = pool.submit if pool else _Later
    try:
        done = [None] * len(jobs)
        for i in sorted(range(len(jobs)), key=lambda i: -os.path.getsize(jobs[i][1])):     # the longest first
            done[i] = submit(_verify_job, jobs[i][0], jobs[i][1], stop, jobs[i][2])
        started = start_negatives(rzxs, patch, submit) if nneg else None
        for i in range(len(jobs)):
            lines, good, st = done[i].result()
            for line in lines:
                say(line)
            ok = ok and good
            states += st
        ok = _auto_tail(ok, patch, rzxs, stop, states, started, say)
    except BaseException:
        if pool:
            pool.shutdown(wait=False, cancel_futures=True)
        raise
    if pool:
        pool.shutdown()
    return ok


def _auto_tail(ok, patch, rzxs, stop, states, started, say):
    """auto after the replays: unit tests on the states, the negatives' results, the result line."""
    unit_hit = {}
    if states:
        u, f = unit_tests(patch, states[:2])
        uf = {k: v for k, v in u.items() if k.endswith('!')}
        ok = ok and not uf
        say('Unit      : %d edge cases, %d full-log, %d pressure commits -> %s' % (
            u['cases'], u['full log cases'], u['pressure commits'], 'PASS' if not uf else 'FAIL %s %s' % (uf, f[:4])))
        neg = negative_patches(patch)
        for n in ('plots survive the restore', 'the effect not shown'):
            nu, _ = unit_tests(neg[n], states[:1])
            hit = any(k.endswith('!') for k in nu)
            unit_hit[n] = hit
            ok = ok and hit
            say('Unit neg. : %-38s %s' % (n, 'DETECTED %s' % [k for k in nu if k.endswith('!')] if hit else 'NOT DETECTED'))
    if rzxs and not stop:
        det, tot, outcomes = negatives(rzxs, say, patch, started, unit_hit)
        controls = runchecks.negatives(runchecks.RUN, outcomes, name='three_weeks_in_paradise negative controls')
        ok = ok and det == tot == len(outcomes) and controls['status'] == 'pass'
        say('Negatives : %d of %d DETECTED (%d controls, %s)' % (det, tot, len(outcomes), controls['status']))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
