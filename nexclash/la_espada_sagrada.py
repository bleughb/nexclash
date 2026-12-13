"""La Espada Sagrada (Topo Soft, 1990, 48K) - engine 'la_espada_sagrada': every figure of the entity loop as hardware sprites.
Facts and decisions: games/la_espada_sagrada.md; hooks: asm/la_espada_sagrada_hooks.asm; places: docs/sites/la_espada_sagrada.json.

The game walks two record lists and calls ONE plotter per figure, which masks the figure's image (AND / OR) into a back buffer
and paints the figure's attribute; an interrupt-time copier then sends the dirty cells to the screen. The hook at that call
notes the figure (position, mirror flag, colour, the tile list of its image) instead of plotting it; the commit at the end of the
interrupt work (just before the HUD) shows the figures' 16 x 16 tiles as sprites. 287 distinct tiles do not fit the 128 hardware
patterns, so the pattern pairs (256 bytes: the shared hook library's cache row) sit in Next pages and the library's content cache
uploads a pair on a miss. An image the table does not know, a 17th figure or more than 28 tiles run the game's own plotter. The
window and text calls hide every sprite first.

The verify replays the recording on the ORIGINAL game; at every site the patched hook and the original code run from the same
state to the same resume point, and the sprite layer after each commit is compared with the pixels the game's own plotter stores
for the same calls on a copy whose buffer reads 0 and 0xFF.
"""
import collections
import copy
import os
import random

from . import hwaddr, runchecks, sitetable
from .detectors import is_la_espada_sagrada      # noqa: F401  (the registry's detector)

ENGINE = 'la_espada_sagrada'
T = sitetable.load(ENGINE)
S = T.site
PLOT, COMMIT, PLOTTER, HUD = S('local.plotter.call'), S('local.commit.call'), S('plotter.entry'), S('local.hud.entry')
CLEAR, TEXT = S('local.window.clear'), S('local.window.text')
CLEAR_CALLS = [S('local.window.clear.call%d' % i) for i in range(1, 6)]
TEXT_CALLS = [S('local.window.text.call%d' % i) for i in range(1, 9)]
TAIL_ADDR = S('start.tail')
PAGE_BASE = 0x2000                      # not-address: the hooks' page (MMU slot 1)
CODE_ORG = 0x3000                       # not-address: where the page's code starts
REGBLOCK = 0x3F00                       # not-address: the 20-byte register block the stub writes
SETUP_ORG = 0xD000                      # not-address: the loader stub's setup origin
ALT_PAGE = 24                           # not-address: the hooks' 8K page (bank 12)
PAT_PAGE0 = 26                          # not-address: first 8K page of the pattern pairs (bank 13)
BUF, BUFN = 0x6190, 28 * 160            # not-address: the back buffer (28 cells x 160 rows); screen x = 16 + buffer x
NFIG, NTILEMAX = 16, 28                 # not-address: figures and tiles per commit the hooks take
LIST = 0x2080                           # not-address: the page layout (see the asm)
PCACHE, STAMP, PAIROF, SLOTOF = 0x2100, 0x2180, 0x21C0, 0x2200
IMG_LO, IMG_HI, IMG_C, IMG_B, TLP_LO, TLP_HI, TLISTS = 0x2300, 0x2400, 0x2500, 0x2600, 0x2700, 0x2800, 0x2900
V_N, V_TILES, V_PREV, V_SER = 0x2000, 0x2001, 0x2002, 0x2003
CLIP = (16, 239, 0, 159)                # not-address: the sprite clip window x1 x2 y1 y2 = the play area
CMP_ALL = list(range(0, 15)) + list(range(16, 25)) + [26, 27]   # every register but R, T, MEMPTR
CMP_KEEP = [8, 9, 10, 11, 12, 14, 26, 27]                       # IX IY SP I IFF IM MEMPTR
DEAD = 200                              # not-address: stack bytes below SP a hook may leave different
COLOURS = bytes([0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0x00, 0x03, 0xE0, 0xE3, 0x1C, 0x1F, 0xFC, 0xFF])
INK_NAMES = ['black', 'blue', 'red', 'magenta', 'green', 'cyan', 'yellow', 'white']
COLOUR_NOTE = ("the sprite colour is the figure's own attribute ink (hero 70 = bright yellow, 7 white, 6 yellow, 3 magenta, "
               "71 bright white, 67 bright magenta); a figure the game draws with no attribute (0) is bright cyan")
# the figure images the recording draws, but three whose bytes change while it runs (0xACA3, 0xB571, 0xBA3E: 382 of 43,755 plots; they
# run the game's own plotter): (graphics pointer, width in cells, rows). Other images run the game's plotter.
IMAGES = (
    (0x9E34, 3, 32), (0x9EF4, 3, 32), (0x9FB4, 3, 32), (0xA07A, 2, 16), (0xA0BA, 2, 16), (0xA0FA, 2, 16),  # not-address: figure image pointer, cells, rows the plotter is called with
    (0xA18B, 2, 16), (0xA1CB, 2, 16), (0xA20B, 2, 16), (0xA24B, 2, 16), (0xA28B, 1, 8), (0xA28B, 1, 9),  # not-address: figure image pointer, cells, rows the plotter is called with
    (0xA28B, 1, 10), (0xA28B, 1, 11), (0xA28B, 1, 12), (0xA28B, 1, 13), (0xA28B, 1, 14), (0xA28B, 1, 15),  # not-address: figure image pointer, cells, rows the plotter is called with
    (0xA28B, 1, 16), (0xA28B, 1, 17), (0xA28B, 1, 18), (0xA28B, 1, 19), (0xA28B, 1, 20), (0xA28B, 1, 21),  # not-address: figure image pointer, cells, rows the plotter is called with
    (0xA28B, 1, 22), (0xA28B, 1, 23), (0xA28B, 1, 24), (0xA28B, 1, 25), (0xA28B, 1, 26), (0xA28B, 1, 27),  # not-address: figure image pointer, cells, rows the plotter is called with
    (0xA28B, 1, 28), (0xA28B, 1, 29), (0xA28B, 1, 30), (0xA28B, 1, 31), (0xA2E1, 3, 24), (0xA371, 3, 24),  # not-address: figure image pointer, cells, rows the plotter is called with
    (0xA40B, 2, 16), (0xA44B, 2, 16), (0xA497, 4, 16), (0xA517, 4, 16), (0xA597, 4, 16), (0xA61F, 3, 16),  # not-address: figure image pointer, cells, rows the plotter is called with
    (0xA67F, 3, 16), (0xA6DF, 3, 16), (0xA74D, 3, 24), (0xA7DD, 3, 24), (0xA86D, 3, 24), (0xA8FD, 3, 24),  # not-address: figure image pointer, cells, rows the plotter is called with
    (0xA9A3, 4, 24), (0xAA63, 4, 24), (0xAB23, 4, 24), (0xABE3, 4, 24), (0xB031, 3, 5),  # not-address: figure image pointer, cells, rows the plotter is called with
    (0xB031, 3, 9), (0xB031, 3, 13), (0xB031, 3, 17), (0xB031, 3, 21), (0xB031, 3, 25), (0xB031, 3, 29),  # not-address: figure image pointer, cells, rows the plotter is called with
    (0xB031, 3, 32), (0xB0F1, 3, 32), (0xB1B1, 3, 32), (0xB271, 3, 32), (0xB331, 3, 32), (0xB3F1, 3, 32),  # not-address: figure image pointer, cells, rows the plotter is called with
    (0xB4B1, 3, 32), (0xB674, 3, 32), (0xB734, 3, 32), (0xB7F4, 3, 32), (0xB8BE, 3, 32),  # not-address: figure image pointer, cells, rows the plotter is called with
    (0xB97E, 3, 32), (0xBB0E, 3, 32), (0xBBCE, 3, 32), (0xBC98, 3, 32), (0xBD58, 3, 32),  # not-address: figure image pointer, cells, rows the plotter is called with
    (0xBE18, 3, 32), (0xBED8, 3, 32), (0xBF9E, 3, 32), (0xC05E, 3, 32), (0xC124, 3, 32), (0xC1E4, 3, 32),  # not-address: figure image pointer, cells, rows the plotter is called with
    (0xC2B0, 2, 16), (0xC2F0, 2, 16), (0xC33E, 2, 16), (0xC37E, 2, 16), (0xC47E, 2, 16), (0xC4BE, 2, 16),  # not-address: figure image pointer, cells, rows the plotter is called with
    (0xC53E, 2, 16), (0xC5BE, 2, 16), (0xC5FE, 2, 16), (0xC63E, 2, 16), (0xC67E, 2, 16), (0xC868, 1, 48),  # not-address: figure image pointer, cells, rows the plotter is called with
    (0xC86C, 1, 46), (0xC870, 1, 44), (0xC874, 1, 42), (0xC878, 1, 40), (0xC87C, 1, 38), (0xC880, 1, 36),  # not-address: figure image pointer, cells, rows the plotter is called with
    (0xC884, 1, 34), (0xC888, 1, 32), (0xC88C, 1, 30), (0xC890, 1, 28), (0xC894, 1, 26), (0xC898, 1, 24),  # not-address: figure image pointer, cells, rows the plotter is called with
    (0xC89C, 1, 22), (0xC8A0, 1, 20), (0xC8A4, 1, 18), (0xC8A8, 1, 16), (0xC8AC, 1, 14), (0xC8B0, 1, 12),  # not-address: figure image pointer, cells, rows the plotter is called with
    (0xC8B4, 1, 10), (0xC8B8, 1, 8), (0xC8EC, 1, 46), (0xC8F0, 1, 44), (0xC8F4, 1, 42), (0xC8F8, 1, 40),  # not-address: figure image pointer, cells, rows the plotter is called with
    (0xC8FC, 1, 38), (0xC900, 1, 36), (0xC904, 1, 34), (0xC908, 1, 32), (0xC90C, 1, 30), (0xC910, 1, 28),  # not-address: figure image pointer, cells, rows the plotter is called with
    (0xC914, 1, 26), (0xC918, 1, 24), (0xC91C, 1, 22), (0xC920, 1, 20), (0xC924, 1, 18), (0xC928, 1, 16),  # not-address: figure image pointer, cells, rows the plotter is called with
    (0xC92C, 1, 14), (0xC930, 1, 12), (0xC934, 1, 10), (0xC938, 1, 8), (0xC948, 2, 16), (0xC988, 2, 16),  # not-address: figure image pointer, cells, rows the plotter is called with
    (0xC9D2, 3, 10), (0xC9D8, 3, 10), (0xC9DE, 3, 10), (0xCAD4, 3, 16), (0xCB34, 3, 16), (0xCB94, 3, 16),  # not-address: figure image pointer, cells, rows the plotter is called with
    (0xCBFE, 3, 16), (0xCC5E, 3, 16), (0xCCBE, 3, 16), (0xCD26, 2, 16), (0xCD66, 2, 16), (0xCDA6, 2, 16),  # not-address: figure image pointer, cells, rows the plotter is called with
)
INTERIORS = {}
CALL_SITES = {PLOT: ('h_plot', 'plot'), COMMIT: ('h_commit', 'commit')}
for _a in CLEAR_CALLS:
    CALL_SITES[_a] = ('h_clear', 'clear')
for _a in TEXT_CALLS:
    CALL_SITES[_a] = ('h_text', 'text')
for _a in CALL_SITES:
    INTERIORS[_a + 1] = _a
    INTERIORS[_a + 2] = _a


def load_profile():
    from . import enginekit
    return enginekit.load_profile(ENGINE)


def _rw():
    from .sk import _rw_simulator
    return _rw_simulator()


def _rom():
    from .build import rom48
    return rom48()


# ---------------------------------------------------------------------------------------------
# The images: tiles from the game's own plotter, on the snapshot
# ---------------------------------------------------------------------------------------------

def _plot_run(mem, ptr, cells, rows, flag, e, d, fill, attr=7):
    """The game's plotter drawing one image at e (half cells) x d (rows) on a buffer of `fill`: -> the buffer bytes."""
    m = bytearray(mem)
    m[BUF:BUF + BUFN] = bytes([fill]) * BUFN
    sim = _rw()(m, {})
    R = sim.registers
    R[:] = [0] * len(R)
    R[4], R[5], R[2], R[3], R[6], R[7] = d, e, rows, cells, ptr >> 8, ptr & 255
    R[18], R[19] = flag, attr
    R[12] = 0xFE00  # not-address: the probe stack in the simulator
    m[0xFE00], m[0xFE01] = 0xF0, 0xFF  # not-address: the probe stack in the simulator
    R[24] = PLOTTER
    ops, n = sim.opcodes, 0
    while R[24] != 0xFFF0:  # not-address: the probe return address in the simulator
        ops[m[R[24]]]()
        n += 1
        if n > 400000:
            raise ValueError('plotter did not return for image %04X' % ptr)
    return bytes(m[BUF:BUF + BUFN])


def _buf_pixels(buf, want):
    out = set()
    for r in range(160):
        for c in range(28):
            b = buf[r * 28 + c]
            for k in range(8):
                if (b >> (7 - k) & 1) == want:
                    out.add((c * 8 + k, r))
    return out


def image_pixels(mem, ptr, cells, rows):
    """(ink pixels, silhouette pixels) of the flag-0 shift-0 image, relative to its top left corner: the plotter run on a
    buffer of 0 (what it sets) and of 0xFF (what it clears but does not set)."""
    a = _buf_pixels(_plot_run(mem, ptr, cells, rows, 0, 40, 40, 0), 1)
    b = _buf_pixels(_plot_run(mem, ptr, cells, rows, 0, 40, 40, 0xFF), 0)
    ink = {(x - 160, y - 40) for x, y in a}
    blk = {(x - 160, y - 40) for x, y in b} - ink
    return ink, blk


def pattern_bytes(tile):
    """A 16 x 16 tile (256 values 0/1/2, row-major) -> the 128 bytes of a 4-bit sprite pattern (leftmost pixel = high nibble)."""
    return bytes(tile[i] << 4 | tile[i + 1] for i in range(0, 256, 2))


def derive(mem, images=IMAGES):
    """-> (pixels {key: (ink, blk)}, tiles_of {key: [(i, j, pair, half)]}, pair data: list of 256-byte rows)."""
    pix, tiles_of, ids, order = {}, {}, {}, []
    for key in images:
        ptr, cells, rows = key
        ink, blk = image_pixels(mem, ptr, cells, rows)
        pix[key] = (ink, blk)
        lst = []
        for i in range((8 * cells + 15) // 16):
            for j in range((rows + 15) // 16):
                t = bytes((1 if (16 * i + xx, 16 * j + yy) in ink else (2 if (16 * i + xx, 16 * j + yy) in blk else 0))
                          for yy in range(16) for xx in range(16))
                if any(t):
                    if t not in ids:
                        ids[t] = len(order)
                        order.append(t)
                    lst.append((i, j, ids[t] >> 1, ids[t] & 1))
        tiles_of[key] = lst
    pairs = []
    for p in range((len(order) + 1) // 2):
        a = pattern_bytes(order[2 * p])
        b = pattern_bytes(order[2 * p + 1]) if 2 * p + 1 < len(order) else bytes(128)
        pairs.append(a + b)
    return pix, tiles_of, pairs


def page_image(code, images, tiles_of):
    """The 8K page: variables, the cache and table areas, the image tables, the tile lists, the hooks at 0x3000."""
    pg = bytearray(8192)
    pg[V_SER - PAGE_BASE] = 0x80                          # every slot starts older than the protected two commits
    pg[PAIROF - PAGE_BASE:PAIROF - PAGE_BASE + 64] = bytes([0xFF]) * 64
    pg[SLOTOF - PAGE_BASE:SLOTOF - PAGE_BASE + 256] = bytes([0xFF]) * 256
    pos = TLISTS
    for n, key in enumerate(images):
        ptr, cells, rows = key
        pg[IMG_LO - PAGE_BASE + n], pg[IMG_HI - PAGE_BASE + n] = ptr & 255, ptr >> 8
        pg[IMG_C - PAGE_BASE + n], pg[IMG_B - PAGE_BASE + n] = cells, rows
        pg[TLP_LO - PAGE_BASE + n], pg[TLP_HI - PAGE_BASE + n] = pos & 255, pos >> 8
        lst = tiles_of[key]
        pg[pos - PAGE_BASE] = len(lst)
        pos += 1
        for t in lst:
            pg[pos - PAGE_BASE:pos - PAGE_BASE + 4] = bytes(t)
            pos += 4
    if pos > CODE_ORG:
        raise ValueError('tile lists end at %04X, over the hooks at %04X' % (pos, CODE_ORG))
    pg[CODE_ORG - PAGE_BASE:CODE_ORG - PAGE_BASE + len(code)] = code
    return bytes(pg)


class Patch:
    name = 'La Espada Sagrada figures -> hardware sprites (hooks, tables in a RAM page over slot 1, tile pairs in Next pages)'

    def __init__(self, prof=None, rom_code=None, setup=None):
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code = rom_code or bytes.fromhex(h['page'])
        self.setup_code = setup or bytes.fromhex(h['setup'])
        self.setup_call = SETUP_ORG
        self.stub_extra = self.setup_code
        self.hook_page_data = b''
        self.uses_printer_buffer = False
        self.tail_addr = TAIL_ADDR
        self.max_tail = 375
        self.slot1 = (ALT_PAGE, REGBLOCK)
        self.extra_banks = {}
        self.images = IMAGES
        self.sites = []
        self.mem = b''
        self.pix = self.tiles_of = self.pairs = None
        self.page = self.patdata = b''
        self.ref = None

    def make(self, mem, derived=None):
        """Everything that depends on the snapshot's image data."""
        self.mem = mem
        self.pix, self.tiles_of, self.pairs = derived or derive(mem, self.images)
        if len(self.pairs) > 192:
            raise ValueError('%d tile pairs: the three pattern banks hold 192' % len(self.pairs))
        self.page = page_image(self.rom_code, self.images, self.tiles_of)
        self.patdata = b''.join(self.pairs)
        self.extra_banks = {ALT_PAGE // 2: self.page + bytes(8192)}
        data = self.patdata + bytes(3 * hwaddr.BANK_SIZE - len(self.patdata))
        for b in range(3):
            self.extra_banks[PAT_PAGE0 // 2 + b] = data[b * hwaddr.BANK_SIZE:(b + 1) * hwaddr.BANK_SIZE]
        self.sites = [(a, bytes([0xCD]) + self.syms[sym].to_bytes(2, 'little')) for a, (sym, _k) in CALL_SITES.items()]

    def apply(self, snap):
        if snap.is128:
            raise ValueError('La Espada Sagrada patch expects the 48K snapshot')
        if not is_la_espada_sagrada(snap):
            raise ValueError('Not the supported La Espada Sagrada snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        mem = bytes(0x4000) + bytes(ram)                  # not-address: the ROM area reads 0 for the derivation
        if any(ram[TAIL_ADDR - hwaddr.SCREEN:TAIL_ADDR - hwaddr.SCREEN + self.max_tail]):
            raise ValueError('the start-up tail place is not empty in this snapshot')
        self.make(mem)
        for a, new in self.sites:
            ram[a - hwaddr.SCREEN:a - hwaddr.SCREEN + len(new)] = new
        snap.banks[5] = bytes(ram[0:hwaddr.BANK_SIZE])
        snap.banks[2] = bytes(ram[hwaddr.BANK_SIZE:2 * hwaddr.BANK_SIZE])
        snap.banks[0] = bytes(ram[2 * hwaddr.BANK_SIZE:3 * hwaddr.BANK_SIZE])


def build(z80, out, name, say=print):
    import hashlib
    from . import z80tonex as zt
    from .nextboot import check
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    plain = os.path.join(out, name + '.nex')
    conv = zt.convert(z80, plain, TAIL_ADDR, True, quiet=True)
    bad = check(plain, z80, None, (conv[1], conv[1] + len(conv[2])))
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    patch = Patch()
    spr = os.path.join(out, name + '_sprites.nex')
    conv = zt.convert(z80, spr, None, True, quiet=True, patch=patch)
    bad2 = check(spr, z80, patch, (conv[1], conv[1] + len(conv[2])))
    say('Sprites   : %s  %s  boot %s' % (os.path.basename(spr), md5(spr), 'OK' if not bad2 else 'MISMATCH %s' % str(bad2[:3])[:200]))
    say('Tiles     : %d images, %d tiles in %d pairs (pairs uploaded on demand into 64 pair slots; %d patterns in all)' % (
        len(patch.images), sum(len(v) for v in patch.tiles_of.values()), len(patch.pairs), 2 * len(patch.pairs)))
    return not bad and not bad2, patch


# ---------------------------------------------------------------------------------------------
# The Next's side: registers, sprite attributes, patterns, palette, the hooks' page, MMU slot 0
# ---------------------------------------------------------------------------------------------

class NextState:
    def __init__(self, page=b''):
        self.nr = {}
        self.attr = [[0, 0, 0, 0, 0] for _ in range(128)]
        self.pat = bytearray(hwaddr.BANK_SIZE)
        self.patp = 0
        self.pal = {}
        self.clip = []
        self.ports = []
        self.uploads = []                                  # (slot, pair-row) per 256-byte upload
        self.bad = []                                      # 'upload into a shown pattern!' ...
        self.page = bytearray(page)

    def nextreg(self, reg, val):
        self.nr[reg] = val
        if 0x35 <= reg <= 0x39:
            self.attr[self.nr.get(0x34, 0) & 0x7F][reg - 0x35] = val
        elif reg == 0x41:
            self.pal[self.nr.get(0x40, 0)] = val
        elif reg == 0x19:
            self.clip.append(val)

    def shown_slots(self):
        return {a[3] & 0x3F for a in self.attr if a[3] & 0x80}

    def port(self, port, val):
        if port & 0xFF == 0x5B:
            slot = (self.patp // 256) % 64
            if slot in self.shown_slots():
                self.bad.append('upload into a shown pattern slot %d' % slot)
            self.pat[self.patp % hwaddr.BANK_SIZE] = val
            self.patp += 1
        elif port == hwaddr.PORT_SPRITE_SLOT:
            self.patp = (val & 0x3F) * 256 + (128 if val & 0x80 else 0)
            self.uploads.append(val & 0x3F)
        else:
            self.ports.append((port & 0xFF, val))

    def shown(self):
        return [i for i in range(128) if self.attr[i][3] & 0x80]

    def layer(self):
        """{(x, y): (palette offset, pixel value)} the visible sprites compose inside the clip window, in screen coordinates;
        a higher sprite number is on top."""
        out = {}
        x1, x2, y1, y2 = (self.clip[-4:] + [0, 255, 0, 191])[:4] if len(self.clip) >= 4 else (0, 255, 0, 191)
        for i in range(128):
            a0, a1, a2, a3, a4 = self.attr[i]
            if not a3 & 0x80:
                continue
            if not (a3 & 0x40 and a4 & 0x80):
                out[('not a 4-bit sprite', i)] = 1
                continue
            x = a0 + (a2 & 1) * 256 - 32
            y = a1 + (a4 & 1) * 256 - 32
            base = (a3 & 0x3F) * 256 + (128 if a4 & 0x40 else 0)
            for j in range(16):
                for k in range(8):
                    b = self.pat[base + j * 8 + k]
                    for dx, v in ((2 * k, b >> 4), (2 * k + 1, b & 15)):
                        if v:
                            xx = x + (15 - dx if a2 & 8 else dx)
                            if x1 <= xx <= x2 and y1 <= y + j <= y2:
                                out[(xx, y + j)] = (a2 >> 4, v)
        return out

    def copy(self):
        c = NextState()
        c.nr, c.attr, c.pal, c.clip = dict(self.nr), [list(a) for a in self.attr], dict(self.pal), list(self.clip)
        c.pat, c.patp, c.page = bytearray(self.pat), self.patp, bytearray(self.page)
        return c


# ---------------------------------------------------------------------------------------------
# Memory views
# ---------------------------------------------------------------------------------------------

class _Ov:
    """64K view of the live memory; writes stay in ov."""

    def __init__(self, get):
        self.get = get
        self.ov = {}
        self.romw = 0

    def __getitem__(self, a):
        v = self.ov.get(a)
        return self.get(a) if v is None else v

    def __setitem__(self, a, v):
        if a >= hwaddr.SCREEN:
            self.ov[a] = v
        else:
            self.romw += 1

    def __len__(self):
        return 65536


class _Fill(_Ov):
    """The game's own memory with the back buffer reading `fill` (the truth run)."""

    def __init__(self, get, fill):
        _Ov.__init__(self, get)
        self.fill = fill

    def __getitem__(self, a):
        v = self.ov.get(a)
        if v is not None:
            return v
        if BUF <= a < BUF + BUFN:
            return self.fill
        return self.get(a)


class _OvP(_Ov):
    """The patched machine: ROM or the pattern page below 0x2000, the hook page, site bytes patched."""

    def __init__(self, get, ns, rom, psite, patdata):
        _Ov.__init__(self, get)
        self.ns, self.rom, self.psite, self.patdata = ns, rom, psite, patdata

    def __getitem__(self, a):
        if a < PAGE_BASE:
            pg = self.ns.nr.get(0x50, 0xFF)
            if pg == 0xFF:
                return self.rom[a]
            i = (pg - PAT_PAGE0) * 8192 + a
            return self.patdata[i] if 0 <= i < len(self.patdata) else 0xFF
        if a < hwaddr.SCREEN:
            return self.ns.page[a - PAGE_BASE]
        v = self.psite.get(a)
        if v is not None:
            return v
        return _Ov.__getitem__(self, a)

    def __setitem__(self, a, v):
        if a < PAGE_BASE:
            self.romw += 1
        elif a < hwaddr.SCREEN:
            self.ns.page[a - PAGE_BASE] = v
        else:
            self.ov[a] = v


class _Ports:
    def __init__(self, ns=None, ports=None):
        self.ns, self.ports = ns, ports

    def read_port(self, regs, port):
        return 0xFF

    def write_port(self, regs, port, value, *x):
        if self.ns is not None:
            self.ns.port(port, value)
        else:
            self.ports.append((port & 0xFF, value))


def _run(sim, stop, limit=400000):
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while not stop(R):
        ops[mem[R[24]]]()
        n += 1
        if n > limit:
            return False
    return True


def _psite(patch):
    return {a + k: v for a, new in patch.sites for k, v in enumerate(new)}


# ---------------------------------------------------------------------------------------------
# The model: what the hooks must do, from the state alone
# ---------------------------------------------------------------------------------------------

def attr_offset(attr):
    off = (attr & 7) | (attr & 0x40) >> 3
    return 13 if off in (0, 8) else off


class Model:
    def __init__(self, patch):
        p = getattr(patch, 'ref', None) or patch
        self.tiles_of = p.tiles_of
        self.known = set(p.images)

    def accepts(self, nfig, ntiles, ptr, cells, rows):
        """True when the hook must note the figure (else it runs the game's plotter)."""
        key = (ptr, cells, rows)
        return key in self.known and nfig < NFIG and ntiles + len(self.tiles_of[key]) <= NTILEMAX


def sx(v):
    return v - 256 if v >= 128 else v


def sy(v):
    return v - 256 if v >= 160 else v


def clip_layer(px, ox, oy, mirror_w, flag, off, val, into):
    """Put the pixel set px (image coordinates) on screen: x = ox + (mirror about mirror_w when flag), y = oy + y, clipped
    to the play window."""
    for x, y in px:
        xx = ox + (mirror_w - 1 - x if flag else x)
        yy = oy + y
        if CLIP[0] <= xx <= CLIP[1] and CLIP[2] <= yy <= CLIP[3]:
            into[(xx, yy)] = (off, val)


def model_layer(pix, plots):
    """The layer the figures `plots` [(ptr, cells, rows, flag, e, d, attr)] make, in order (later on top)."""
    out = {}
    for ptr, cells, rows, flag, e, d, attr in plots:
        ink, blk = pix[(ptr, cells, rows)]
        off = attr_offset(attr)
        ox, oy = 16 + 4 * sx(e), sy(d)
        clip_layer(blk, ox, oy, 8 * cells, flag, off, 2, out)
        clip_layer(ink, ox, oy, 8 * cells, flag, off, 1, out)
    return out


# ---------------------------------------------------------------------------------------------
# One event: the original and the patched code from the same state to the same resume point
# ---------------------------------------------------------------------------------------------

def _truth_pixels(get, R, memo, key):
    """(ink, blk) the game's own plotter stores for the call at PLOT from state R: run it on copies whose buffer reads 0 and
    0xFF. Screen coordinates, clipped by the plotter itself. memo caches by `key`."""
    if key in memo:
        return memo[key]
    from .simpool import machine
    Sim = _rw()
    res = []
    for fill in (0, 0xFF):
        z = _Fill(get, fill)
        sim = machine(Sim, z, list(R), 't')
        sim.set_tracer(_Ports(ports=[]))
        sp0 = R[12]
        if not _run(sim, lambda Rg: Rg[24] == PLOT + 3 and Rg[12] == sp0, 100000):
            memo[key] = None
            return None
        res.append(z.ov)
    out = []
    for fill, ov in zip((0, 0xFF), res):
        want = 1 if fill == 0 else 0                     # on a 0 buffer the plot sets ink bits; on a 0xFF buffer it clears the silhouette
        px = set()
        for a, v in ov.items():
            if BUF <= a < BUF + BUFN:
                r, c = divmod(a - BUF, 28)
                for k in range(8):
                    if (v >> (7 - k) & 1) == want:
                        px.add((16 + c * 8 + k, r))
        out.append(px)
    ink = out[0]
    memo[key] = (ink, out[1] - ink)
    return memo[key]


def event(patch, pc, get, R, ns, rom, psite, memo, model, st):
    """-> (failures, T difference (patched minus original), info). The patched hook changes ns."""
    from .simpool import machine
    from .z80n import install
    Sim = _rw()
    kind = CALL_SITES[pc][1]
    fl, info = [], {}
    sp0 = R[12]
    if kind in ('plot', 'commit'):
        stop = lambda Rg: Rg[24] == pc + 3 and Rg[12] == sp0
    else:
        target = CLEAR if kind == 'clear' else TEXT
        stop = lambda Rg: Rg[24] == target and Rg[12] == (sp0 - 2) & 0xFFFF
    ports = []
    o = _Ov(get)
    so = machine(Sim, o, list(R), 'o')
    so.set_tracer(_Ports(ports=ports))
    if not _run(so, stop):
        fl.append('original did not reach the resume point')
    p = _OvP(get, ns, rom, psite, patch.patdata)
    sp = machine(Sim, p, list(R), 'p')
    install(sp, ns.nextreg)
    sp.set_tracer(_Ports(ns=ns))
    n0 = len(ns.ports)
    nb = len(ns.bad)
    n_before = ns.page[V_N - PAGE_BASE]
    t_before = ns.page[V_TILES - PAGE_BASE]
    iy, ir = (R[10], R[11]), R[14]
    bad = []

    def watch(Rg):
        if (Rg[10], Rg[11]) != iy or Rg[14] != ir:
            bad.append('IY or I changed inside the hook')
        if PAGE_BASE <= Rg[24] < hwaddr.SCREEN and DEAD < (sp0 - Rg[12]) & 0xFFFF < 0x8000:  # not-address: a size limit, not a place
            bad.append('hook used more than %d bytes of stack' % DEAD)
    ops, mem, Rg = sp.opcodes, sp.memory, sp.registers
    n = 0
    try:
        while not stop(Rg):
            ops[mem[Rg[24]]]()
            watch(Rg)
            n += 1
            if n > 400000:
                fl.append('hook did not reach the resume point')
                return fl, 0, {}
    except Exception as x:                               # a broken hook running away (a negative control)
        fl.append('hook crashed: %s' % str(x)[:80])
        return fl, 0, {}
    fl += sorted(set(bad))
    if ns.bad[nb:]:
        fl.append(ns.bad[nb])
    n_after = ns.page[V_N - PAGE_BASE]
    noted = None
    if kind == 'plot':
        d, e = R[4], R[5]
        cells, rows = R[3], R[2]
        ptr = R[6] << 8 | R[7]
        flag, attr = R[18], R[19]
        want = model.accepts(n_before, t_before, ptr, cells, rows)
        got = n_after - n_before
        if got != (1 if want else 0):
            fl.append('noted %d figure(s), expected %d (%s)' % (got, 1 if want else 0, 'known image' if want else 'original draws'))
        elif want:
            k = LIST - PAGE_BASE + 8 * n_before
            ent = tuple(ns.page[k:k + 7])
            tl = ns.page[TLP_LO - PAGE_BASE + patch.images.index((ptr, cells, rows))] | \
                ns.page[TLP_HI - PAGE_BASE + patch.images.index((ptr, cells, rows))] << 8
            exp = (e, d, flag, attr_offset(attr), tl & 255, tl >> 8, cells)
            if ent != exp:
                fl.append('list entry %s, expected %s' % (ent, exp))
            noted = (ptr, cells, rows, flag, e, d, attr)
        info['noted'] = noted
    cmp_ = CMP_ALL if (kind != 'plot' or noted is None) else CMP_KEEP
    for i in cmp_:
        if so.registers[i] != sp.registers[i]:
            fl.append('register %d: original %02X, patched %02X' % (i, so.registers[i], sp.registers[i]))
    if p.romw != o.romw:
        fl.append('hook wrote %d bytes below the screen, the original %d' % (p.romw, o.romw))
    if ports != ns.ports[n0:]:
        fl.append('port writes differ %s %s' % (ports[:3], ns.ports[n0:][:3]))
    del ns.ports[n0:]
    top = sp.registers[12]
    for a in set(o.ov) | set(p.ov):
        if noted is not None and (0x5B00 <= a < 0x7B00 or 0xD481 <= a < 0xD700 or 0xD495 <= a < 0xD800):  # not-address: plotter output areas of the game (dirty map, buffers, plotter scratch and operands) measured by a scan
            continue                                    # the plot's pixels, attribute paint, scratch, dirty marks, self-modified operands
        vo, vp = o.ov.get(a, get(a)), p.ov.get(a, get(a))
        if 0 < (top - a) & 0xFFFF <= DEAD:
            continue
        if vo != vp:
            fl.append('memory %04X: original %02X, patched %02X' % (a, vo, vp))
            break
    info['T'] = sp.registers[25] - so.registers[25]
    info['orig_T'] = so.registers[25] - R[25]
    return fl, info['T'], info


# ---------------------------------------------------------------------------------------------
# Start-up: the stub's setup routine run on the simulator
# ---------------------------------------------------------------------------------------------

def run_setup(patch):
    """-> (NextState after the setup routine ran, failures)."""
    from .z80n import install
    Sim = _rw()
    ns = NextState(patch.page)
    base = bytearray(65536)
    base[SETUP_ORG:SETUP_ORG + len(patch.stub_extra)] = patch.stub_extra
    mem = _Ov(base.__getitem__)
    mem.ov[0xDF00], mem.ov[0xDF01] = 0xF0, 0xDF  # not-address: the probe stack in the simulator
    sim = Sim(mem, {})
    install(sim, ns.nextreg)
    sim.set_tracer(_Ports(ns=ns))
    R = sim.registers
    R[24], R[12] = SETUP_ORG, 0xDF00  # not-address: the probe stack in the simulator
    fl = []
    if not _run(sim, lambda Rg: Rg[24] == 0xDFF0, 100000):  # not-address: the probe return address in the simulator
        fl.append('setup routine did not return')
    return ns, fl


def setup_failures(ns):
    fl = []
    for i, c in enumerate(COLOURS):
        if ns.pal.get(i * 16 + 1) != c or ns.pal.get(i * 16 + 2) != 0:
            fl.append('palette offset %d: %s / %s, expected %02X / 00' % (i, ns.pal.get(i * 16 + 1), ns.pal.get(i * 16 + 2), c))
    if ns.nr.get(0x15) != 1 or ns.nr.get(0x4B) != 0:
        fl.append('sprite enable / transparency not set (NR 0x15 %s, NR 0x4B %s)' % (ns.nr.get(0x15), ns.nr.get(0x4B)))
    if tuple(ns.clip) != CLIP:
        fl.append('sprite clip window %s, expected %s' % (ns.clip, CLIP))
    if ns.shown():
        fl.append('sprites shown after the setup')
    return fl


# ---------------------------------------------------------------------------------------------
# The replay
# ---------------------------------------------------------------------------------------------

def layer_diff(got, exp):
    miss = sorted(k for k in exp if got.get(k) != exp[k])
    extra = sorted(k for k in got if k not in exp)
    return miss, extra


def verify(patch, rzx_path, stop=None, collect=0, progress=None, units=None):
    """Replay the RZX on the original game; an event at every site: the patched hook against the original's code
    (registers, memory) and, after each commit, the sprite layer against the pixels of the game's own plotter.
    -> (Counter, examples[, states])."""
    from .simrun import play_rzx
    c = collections.Counter()
    ex = collections.defaultdict(list)
    rom = _rom()
    psite = _psite(patch)
    model = Model(patch)
    memo = {}
    states = []
    ns0, sfl = run_setup(patch)
    kept = collections.Counter()

    class H:
        def __init__(h):
            h.R = h.mem = None
            h.frame = 0
            h.ns = ns0
            h.plots = []                                # [(ptr, cells, rows, flag, e, d, attr, ink, blk)] noted since the last commit
            h.nfig = h.ntiles = 0
            h.frame_t = 0

        def on_sim(h, sim):
            h.R, h.mem = sim.registers, sim.memory
            c['segments'] += 1

        def on_desync(h, *a):
            h.fail('replay desynchronised', a[:2])

        def on_frame(h, n):
            h.frame = n
            if h.frame_t:
                c['frame hook T max'] = max(c['frame hook T max'], h.frame_t)
                h.frame_t = 0
            if progress and n % 1000 == 0:
                progress(n, c)

        def fail(h, k, info=()):
            c[k + '!'] += 1
            if len(ex[k]) < 5:
                ex[k].append((h.frame,) + tuple(info))

        def get(h, a):
            m = h.mem
            return m.m[a] if hasattr(m, 'm') else m[a]

        def before(h, pc):
            if pc in CALL_SITES:
                h.event(pc)

        def event(h, pc):
            R, get, ns = h.R, h.get, h.ns
            kind = CALL_SITES[pc][1]
            c['events ' + kind] += 1
            keep = collect and kept[kind] < collect
            if keep:
                snap = (kind, list(R), bytes(get(a) for a in range(65536)), ns.copy())
            fl, t, info = event(patch, pc, get, R, ns, rom, psite, memo, model, None)
            c['hook T (3.5 MHz, patched minus original)'] += t
            h.frame_t += t
            for k in fl:
                h.fail('%s: %s' % (kind, k.split(':')[0] if k.startswith('memory') else k))
            if kind == 'plot':
                nt = info.get('noted')
                if nt:
                    ptr, cells, rows, flag, e, d, attr = nt
                    h.nfig += 1
                    h.ntiles += len(patch.tiles_of[(ptr, cells, rows)])
                    key = (ptr, cells, rows, flag, e & 1)
                    clipped = sx(e) < 0 or sx(e) * 4 + 8 * cells > 224 or sy(d) < 0 or sy(d) + rows > 160
                    ref = memo.get(('ref',) + key)
                    if clipped or ref is None:
                        tr = _truth_pixels(get, R, memo, (ptr, cells, rows, flag, e, d, R[19]))
                        c['plotter truth runs'] += 1
                        if not clipped and tr is not None:
                            memo[('ref',) + key] = (tr, e, d)
                    else:
                        (rp, re_, rd) = ref
                        dx, dy = 4 * (sx(e) - sx(re_)), sy(d) - sy(rd)
                        tr = ({(x + dx, y + dy) for x, y in rp[0]}, {(x + dx, y + dy) for x, y in rp[1]})
                    if tr is None:
                        h.fail('plot: truth run did not finish')
                    h.plots.append((nt, tr))
                    c['figures noted'] += 1
                    c['ink %d' % (attr & 7 | (attr & 64) >> 3)] += 1
                else:
                    c['figures not noted (the game draws them)'] += 1
            elif kind == 'commit':
                c['commits'] += 1
                lay = ns.layer()
                exp = {}
                for nt, tr in h.plots:
                    off = attr_offset(nt[6])
                    if tr is None:
                        continue
                    for xy in tr[1]:
                        if CLIP[0] <= xy[0] <= CLIP[1] and CLIP[2] <= xy[1] <= CLIP[3]:
                            exp[xy] = (off, 2)
                    for xy in tr[0]:
                        if CLIP[0] <= xy[0] <= CLIP[1] and CLIP[2] <= xy[1] <= CLIP[3]:
                            exp[xy] = (off, 1)
                miss, extra = layer_diff(lay, exp)
                if miss or extra:
                    h.fail('commit: sprite layer != plotter pixels (missing %d, extra %d)' % (len(miss), len(extra)),
                           (miss[:3], extra[:3], [nt for nt, _t in h.plots][:4]))
                c['sprite pixels compared'] += len(exp)
                c['sprites shown max'] = max(c['sprites shown max'], len(ns.shown()))
                c['sprites shown total'] += len(ns.shown())
                if ns.page[V_N - PAGE_BASE]:
                    h.fail('commit: list not emptied')
                h.plots, h.nfig, h.ntiles = [], 0, 0
            else:
                if ns.shown() or ns.page[V_N - PAGE_BASE]:
                    h.fail('%s: sprites or list left after the hide' % kind)
                if h.plots:
                    c['noted figures dropped by a window or text call'] += len(h.plots)
                h.plots, h.nfig, h.ntiles = [], 0, 0
            if keep and not fl:
                if kind == 'plot' and not info.get('noted'):
                    return
                kept[kind] += 1
                states.append(snap)

    h = H()
    for k in sfl + setup_failures(ns0):
        h.fail('setup: ' + k)
    c['frames'] = play_rzx(rzx_path, h, stop=stop, keep_snapshots=True)
    c['cache uploads (pattern pairs)'] = len(ns0.uploads)
    return (c, dict(ex), states) if collect else (c, dict(ex))


CMP = CMP_ALL


# ---------------------------------------------------------------------------------------------
# Unit tests: the hooks from stored states, with the inputs the recording may not reach
# ---------------------------------------------------------------------------------------------

def _case(patch, rom, psite, memo, model, st, pc, mod=None, page=None):
    """One event from a stored state (kind, registers, 64K, NextState) with the state changed by mod(mem, R) and page(bytearray)."""
    _k, R0, mem0, ns0 = st
    m = bytearray(mem0)
    R = list(R0)
    R[24] = pc
    ns = ns0.copy()
    pg = bytearray(patch.page)                           # the hooks and tables of the patch under test, the state's variables
    pg[:0x300] = ns.page[:0x300]  # not-address: the size of the page variable area
    ns.page = pg
    if mod:
        mod(m, R)
    if page:
        page(ns.page)
    fl, _t, info = event(patch, pc, m.__getitem__, R, ns, rom, psite, memo, model, None)
    return fl, ns, info, R


def _set_plot(R, ptr, cells, rows, flag, e, d, attr):
    R[6], R[7], R[3], R[2], R[18], R[19], R[5], R[4] = ptr >> 8, ptr & 255, cells, rows, flag, attr, e, d


def _entries(patch, ents):
    """The page bytes of a list of figures [(key, flag, e, d, attr)]: -> (page modifier, expected plots)."""
    def pgm(pg):
        for i, (key, flag, e, d, attr) in enumerate(ents):
            n = patch.images.index(key)
            tl = pg[TLP_LO - PAGE_BASE + n] | pg[TLP_HI - PAGE_BASE + n] << 8
            k = LIST - PAGE_BASE + 8 * i
            pg[k:k + 8] = bytes((e, d, flag, attr_offset(attr), tl & 255, tl >> 8, key[1], 0))
        pg[V_N - PAGE_BASE] = len(ents)
    return pgm, [(k[0], k[1], k[2], f, e, d, a) for k, f, e, d, a in ents]


def unit_tests(patch, states, neg=True, per=0):
    """Every image through the plot hook at the edges; the fall-backs; the commit hook over many list states and a
    pattern-cache churn; the hide hooks; the setup routine; the page tables. -> Counter (keys ending 'FAIL!' are failures)."""
    P = getattr(patch, 'ref', None) or patch              # the correct tables: a broken patch is judged against them
    c = collections.Counter()
    rom = _rom()
    psite = _psite(patch)
    model = Model(patch)
    memo = {}
    by = collections.defaultdict(list)
    for st in states:
        by[st[0]].append(st)

    def note(name, fl, extra=''):
        c[name + (' FAIL!' if fl else ' ok')] += 1
        if fl and c['  example'] < 12 and ('  %s' % name) not in c:
            c['  example'] += 1
            c['  %s' % name] += 1
            c['  %s %s: %s' % (name, extra, str(fl[:2])[:200])] += 1
    pl = by['plot'][:1]
    cm = by['commit'][:1]
    if pl:
        # every image, both mirror states, positions at the edges (negative, window edge, middle)
        for key in P.images:
            ptr, cells, rows = key
            for flag, e, d in ((0, 0, 0), (1, 0xF0, 30), (0, 50, 150), (1, 27, 0xF8), (0, 13, 80)):
                fl, ns, info, R = _case(patch, rom, psite, memo, model, pl[0], PLOT, lambda m, R, k=key, f=flag, e=e, d=d: _set_plot(R, k[0], k[1], k[2], f, e, d, 70 if e % 2 else 3))
                note('plot image', fl + ([] if info.get('noted') else ['not noted']), '%04X f%d e%d d%d' % (ptr, flag, e, d))
        k0 = P.images[0]
        ok = lambda m, R: _set_plot(R, k0[0], k0[1], k0[2], 0, 20, 50, 70)
        cases = {
            'unknown image': (lambda m, R: _set_plot(R, 0x8000, 3, 32, 0, 20, 50, 70), None),   # not-address: a test value
            'known pointer, wrong size': (lambda m, R: _set_plot(R, k0[0], k0[1] + 1, k0[2], 0, 20, 50, 70), None),
            'the 17th figure': (ok, lambda pg: pg.__setitem__(V_N - PAGE_BASE, NFIG)),
            'tile cap': (ok, lambda pg: pg.__setitem__(V_TILES - PAGE_BASE, NTILEMAX - 1)),
        }
        for nm, (mod, pgm) in cases.items():
            fl, ns, info, R = _case(patch, rom, psite, memo, model, pl[0], PLOT, mod, pgm)
            note('plot falls back: ' + nm, fl + (['noted'] if info.get('noted') else []))
        fl, ns, info, R = _case(patch, rom, psite, memo, model, pl[0], PLOT, ok, lambda pg: pg.__setitem__(V_TILES - PAGE_BASE, NTILEMAX - len(P.tiles_of[k0])))
        note('plot at the tile cap exactly is noted', fl + ([] if info.get('noted') else ['not noted']))
    if cm:
        ns0, _f = run_setup(patch)
        base = (cm[0][0], cm[0][1], cm[0][2], ns0)
        rnd = random.Random(7)
        keys = sorted(P.images)
        # a list of n figures (tiles <= the cap) at random positions against earlier sprite counts
        for n in (0, 1, 3, 6):
            for prev in (0, 5, 40):
                ents, tiles = [], 0
                while len(ents) < n:
                    key = rnd.choice(keys)
                    if tiles + len(P.tiles_of[key]) > NTILEMAX:
                        break
                    tiles += len(P.tiles_of[key])
                    ents.append((key, rnd.randrange(2), rnd.choice((rnd.randrange(56), rnd.randrange(200, 256))),
                                 rnd.choice((rnd.randrange(160), rnd.randrange(224, 256))), rnd.choice((0, 3, 6, 7, 67, 70, 71))))
                pgm, plots = _entries(patch, ents)

                def pg2(pg, pgm=pgm, prev=prev):
                    pgm(pg)
                    pg[V_PREV - PAGE_BASE] = prev
                    for i in range(prev):                # the earlier commit's patterns: their slots count as used by it
                        pg[STAMP - PAGE_BASE + i % 64] = pg[V_SER - PAGE_BASE]
                st = (base[0], base[1], base[2], base[3].copy())
                for i in range(prev):
                    st[3].attr[i] = [9, 9, 0x10, 0xC0 | i % 64, 0x80]
                fl, ns, info, R = _case(patch, rom, psite, memo, model, st, COMMIT, None, pg2)
                miss, extra = layer_diff(ns.layer(), model_layer(P.pix, plots))
                if miss or extra:
                    fl = fl + ['layer differs: missing %s extra %s' % (miss[:2], extra[:2])]
                if len(ns.shown()) != ns.page[V_PREV - PAGE_BASE]:
                    fl.append('V_PREV %d, %d sprites shown' % (ns.page[V_PREV - PAGE_BASE], len(ns.shown())))
                note('commit n=%d after %d' % (n, prev), fl)
        # every slot used by this or the last commit: a miss must find no slot, and no upload may land in a shown pattern
        keys2 = [k for k in keys if len(P.tiles_of[k]) > 1][:3]
        ents = [(k, 0, 20 + 8 * i, 60, 3) for i, k in enumerate(keys2)]
        pgm, _plots = _entries(patch, ents)

        def pg3(pg, pgm=pgm):
            pgm(pg)
            pg[V_PREV - PAGE_BASE] = 10
            for i in range(64):
                pg[STAMP - PAGE_BASE + i] = (pg[V_SER - PAGE_BASE] + (1 if i >= 10 else 0)) & 255
        st = (base[0], base[1], base[2], base[3].copy())
        for i in range(10):
            st[3].attr[i] = [9, 9, 0x10, 0xC0 | i, 0x80]
        fl, ns, info, R = _case(patch, rom, psite, memo, model, st, COMMIT, None, pg3)
        note('commit with every pattern slot in use: nothing uploaded into a shown slot', fl)
        # the pattern cache: 80 commits of random figures on one carried state (evictions, hits, the two protected commits)
        ns = ns0.copy()
        st = (base[0], base[1], base[2], ns)
        bad = []
        for i in range(80):
            ents, tiles = [], 0
            for _ in range(rnd.randrange(1, 6)):
                key = rnd.choice(keys)
                if tiles + len(P.tiles_of[key]) > NTILEMAX:
                    continue
                tiles += len(P.tiles_of[key])
                ents.append((key, rnd.randrange(2), rnd.randrange(8, 40), rnd.randrange(20, 120), rnd.choice((0, 3, 70))))
            pgm, plots = _entries(patch, ents)
            fl, ns2, info, R = _case(patch, rom, psite, memo, model, st, COMMIT, None, pgm)
            miss, extra = layer_diff(ns2.layer(), model_layer(P.pix, plots))
            if fl or miss or extra:
                bad.append('commit %d: %s' % (i, (fl + ['layer %d/%d' % (len(miss), len(extra))])[:2]))
            st = (st[0], st[1], st[2], ns2)
            c['cache churn uploads'] = len(ns2.uploads)
        note('pattern cache churn (80 commits)', bad[:2])
    # the hide hooks with sprites shown
    for kind in ('clear', 'text'):
        st = (by[kind] or by['commit'])[:1]
        if not st:
            continue
        pc = CLEAR_CALLS[0] if kind == 'clear' else TEXT_CALLS[0]
        for prev in (0, 9):
            def pgm(pg, prev=prev):
                pg[V_PREV - PAGE_BASE] = prev
            s2 = (st[0][0], st[0][1], st[0][2], st[0][3].copy())
            for i in range(prev):
                s2[3].attr[i] = [9, 9, 0x10, 0xC0 | i, 0x80]
            fl, ns, info, R = _case(patch, rom, psite, memo, model, s2, pc, None, pgm)
            if ns.shown():
                fl.append('sprites still shown')
            note('%s hook with %d shown' % (kind, prev), fl)
    ns0, sfl = run_setup(patch)
    sfl += setup_failures(ns0)
    note('setup routine', sfl)
    pg = patch.page
    ok = True
    for n, key in enumerate(P.images):
        ok = ok and (pg[IMG_LO - PAGE_BASE + n], pg[IMG_HI - PAGE_BASE + n], pg[IMG_C - PAGE_BASE + n], pg[IMG_B - PAGE_BASE + n]) == \
            (key[0] & 255, key[0] >> 8, key[1], key[2])
    note('page tables', [] if ok else ['table differs'])
    return c


def _broken(patch, sym, new, off=0):
    q = copy.copy(patch)
    a = patch.syms[sym]
    if a >= SETUP_ORG:
        code = bytearray(patch.setup_code)
        code[a - SETUP_ORG + off:a - SETUP_ORG + off + len(new)] = new
        q.setup_code = q.stub_extra = bytes(code)
    else:
        code = bytearray(patch.rom_code)
        code[a - CODE_ORG + off:a - CODE_ORG + off + len(new)] = new
        q.rom_code = bytes(code)
        q.page = page_image(q.rom_code, patch.images, patch.tiles_of)
    return q


def negative_patches(patch):
    out = _negative_patches(patch)
    for _nm, q in out:
        q.ref = patch
    return out


def _negative_patches(patch):
    out = []
    for nm, site in (('plot site not applied (figures drawn by the game, none noted)', PLOT),
                     ('commit site not applied (sprites never shown)', COMMIT),
                     ('clear site not applied (sprites stay over the windows)', CLEAR_CALLS[0]),
                     ('text site not applied (sprites stay over the windows)', TEXT_CALLS[0])):
        q = copy.copy(patch)
        q.sites = [s for s in patch.sites if s[0] != site]
        out.append((nm, q))
    out.append(('mirror bit lost', _broken(patch, 'neg_mir', b'\x00', 1)))
    out.append(('sprites one pixel right', _broken(patch, 'neg_x', b'\x31', 1)))
    out.append(('sprites one row down', _broken(patch, 'neg_y', b'\x21', 1)))
    out.append(('evicted pair still marked resident', _broken(patch, 'neg_inv', b'\x00', 1)))
    out.append(('cache may evict a pair shown this commit', _broken(patch, 'neg_age', b'\x00', 1)))
    out.append(('tile cap off', _broken(patch, 'neg_cap', b'\xFF', 1)))
    out.append(('clip window one pixel wide', _broken(patch, 'neg_clip', b'\xFF', 3)))
    q = copy.copy(patch)
    q.images = patch.images
    q.tiles_of = dict(patch.tiles_of)
    k = sorted(patch.images)[3]
    q.tiles_of[k] = list(patch.tiles_of[k])[:-1]
    q.page = page_image(q.rom_code, q.images, q.tiles_of)
    out.append(('an image with a tile missing', q))
    return out


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : la_espada_sagrada (every entity-loop figure a hardware sprite; hooks and tables in a RAM page over slot 1, '
        'tile pairs in Next pages through the shared pair cache)')
    ok, patch = build(str(z80), str(out), name, say)
    say('Colours   : %s' % COLOUR_NOTE)
    for r in list(a.rzx or []):
        quick = getattr(a, 'quick', None)
        c, ex, states = verify(patch, r, stop=quick, collect=6)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['figures noted'] or not c['sprite pixels compared']:
            fails['no figure noted: nothing verified'] = 1
        u = unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
        negs = negative_patches(patch)
        missed = []
        for nm, q in negs:
            nc = verify(q, r, stop=min(quick or 1500, 1500))[0]
            if not any(k.endswith('!') for k in nc) and not any(k.endswith('FAIL!') for k in unit_tests(q, states)):
                missed.append(nm)
        runchecks.negatives(runchecks.RUN, {nm: nm not in missed for nm, _q in negs})
        runchecks.measured(runchecks.RUN, "hook events compared with the original code and the plotter's own pixels",
                           sum(v for k, v in c.items() if k.startswith('events ')), sum(v for k, v in c.items() if k.endswith('!')))
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        say('Units     : %s; negative controls: %d of %d caught' % (
            ', '.join('%s %d' % (k, v) for k, v in sorted(u.items()) if not k.startswith('  ')), len(negs) - len(missed), len(negs)))
        fr = max(c['frames'], 1)
        say('Pace      : modelled from the hooks measured on the simulator: hook time minus the original plot time per frame mean %.0f T '
            '(negative = faster than the original), worst frame %d T at 3.5 MHz; frame 69888 T' % (
                c['hook T (3.5 MHz, patched minus original)'] / fr, c['frame hook T max']))
        ok = ok and not fails
        say('Verify    : %s  %d frames, %d commits, %d plot / %d clear / %d text events, %d figures noted (%d not: the game draws them), '
            '%d sprite pixels compared, %d sprites shown at most, %d plotter truth runs -> %s' % (
                os.path.basename(str(r)), c['frames'], c['commits'], c['events plot'], c['events clear'], c['events text'],
                c['figures noted'], c['figures not noted (the game draws them)'], c['sprite pixels compared'],
                c['sprites shown max'], c['plotter truth runs'], 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        for k, v in sorted(c.items()):
            if k.startswith('ink '):
                say('            %s: %d' % (k, v))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:240]))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
