"""Sai Combat (48K, one-on-one fighting) - engine 'sai_combat': both fighters, the throwing star and the hit mark as
hardware sprites over the game's own clean scene. Facts: games/sai_combat.md; hooks: asm/sai_combat_hooks.asm; sites:
docs/sites/sai_combat.json.

The game's plotters run unchanged, so its work page, registers and time are its own. The verify replays the recording on
the original and, at each hook, runs original and patched code from the same state: registers, memory, and the picture
(the patched screen with the sprites over it against the original screen, bit for bit).
"""
import json
import collections
import hashlib
import os

from . import coloursheet, enginekit, figoutline, hwaddr, runchecks, sitetable, visiblecheck
from . import recolour as recolour_mod
from .hooklib import CMP_R as CMP                  # what is compared at a hook's end: all but T and MEMPTR

T = sitetable.load('sai_combat')
S = T.site
KEEP, COPY, AFTER, STARCALL = S('local.view.keep'), S('local.view.copy'), S('local.view.after'), S('local.star.call')
MARKIN, MARKATTR = S('local.mark.enter'), S('local.mark.attr')
HITON, HITOFF, ROW = S('local.star.hit_on'), S('local.star.hit_off'), S('local.scene.row')
STUB, TAIL = S('local.scratch.stubs'), S('local.start.tail')
PICTURES, VSTACK = S('local.table.pictures'), S('local.verify.stack')
RECS = (S('local.rec.left'), S('local.rec.right'))
STARAT, STARPIC, MARKCELL = S('local.var.starat'), S('local.var.starpic'), S('local.var.markcell')
MARKDATA, STARDATA = S('local.data.mark'), S('local.data.star')
STUB_SIZE = 0x180                       # not-address: bytes kept for the stubs
NPIC = 53                               # not-address: pictures 1-52 the fighter, 53 the seated woman
PG_HOOK = 32                            # not-address: 8K page (asm)
BANK0 = PG_HOOK // 2
PINFO, TILES, KEPT, LINES, SMALL = 0x800, 0x9C0, 0x1000, 0x1800, 0x1E80    # not-address: offsets in the hook page (asm)
LBASE = 100                             # not-address: (asm)
PALS, OUTLINED = 0x1C00, 0x1C00 + 75    # not-address: offsets in the hook page: the palettes (asm), then 1 = built with outlines
PAGE = 0x2000                           # not-address: an 8K page
FRAME, LINE, FIRST = 69888, 224, 14335  # not-address: 48K frame, line, first contended T
TAIL_MAX = 0xB0                         # not-address: bytes of the start-up tail
DEAD = 48                               # not-address: stack bytes below SP a hook may leave different
NSPR = 42                               # not-address: sprites used
# hook event: first instruction -> where both versions have finished
EVENTS = {KEEP: ('keep', KEEP + 3), COPY: ('show', AFTER), STARCALL: ('star', STARCALL + 3), MARKIN: ('mark', MARKATTR + 5),
          HITON: ('hit on', HITON + 7), HITOFF: ('hit off', HITOFF + 5), ROW: ('row', ROW + 3)}
# paint: palette entries of offset 0 (left man), 1 (right), 2 (star), 3, 4 (hit red, green); indexes 1-4 of each:
# ink, body, outline, ink inside the body (RRRGGGBB). "Coloured fighters" changes these bytes and nothing else.
# Palette offsets 0-4: left man, right man, star, red, green. Entries 1-4: ink, body, outline, ink inside the body (the left
# man's is body: his rule of drawing). Entries 5-15 are the same everywhere, never drawn by the build: free for a paint file.
LOOK = ((0x00, 0xB4, 0x00, 0xB4), (0x00, 0xB4, 0x00, 0x00), (0x00, 0x00, 0xB4, 0x00), (0xE0, 0xE0, 0x00, 0xE0),
        (0x1C, 0x1C, 0x00, 0x1C))
COLOURED = ((0x00, 0xB6, 0x00, 0xB6), (0x00, 0xA0, 0x00, 0x00)) + LOOK[2:]     # the option: left white, right red
PAINTS = (0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0xE0, 0x1C, 0xFC, 0xFF)
NAME = 'sai_combat'
COLOURS = 'docs/profiles/sai_combat_colours.json'
RECOLOUR = dict(game=NAME, output='sprites', colours=COLOURS, clear=True,
                note='the figures\' patterns: key man|star|mark:picture:line:byte',
                # pattern values: 1 the drawing, 2 the body's fill, 3 the outline, 4 ink inside the body; the bytes from
                # SMALL in the hook page: two star pictures, the mark, spare, then the library pages
                roles=dict(banks=tuple(range(BANK0, BANK0 + 6)), at=SMALL, body=1, inside=2, outline=3))


def palettes(coloured=False):
    return b''.join(bytes(p + PAINTS) for p in (COLOURED if coloured else LOOK))


def _load_map():
    p = recolour_mod.build_colours_path(COLOURS)
    return coloursheet.load(p)
MIRROR = bytes(int('{:08b}'.format(i)[::-1], 2) for i in range(256))


def load_profile():
    return enginekit.load_profile('sai_combat')


def is_sai_combat(snap):
    return T.accepts(snap)


def colour_identity(peek):
    """What a colour map's keys mean and which pictures they belong to."""
    d = hashlib.md5()
    for no in range(1, NPIC + 1):
        d.update(repr(sorted(pixels(peek, no).items())).encode())
    d.update(bytes(peek(a) for a in (*range(STARDATA, STARDATA + 16), *range(MARKDATA, MARKDATA + 8))))
    return dict(schema=1, game=NAME, engine=NAME, keys='man|star|mark:picture:line:byte v1', geometry=None,
                inputs={'graphics': d.hexdigest()})


def scenery_map(peek):
    from . import scenerypaint
    return scenerypaint.ula_map(peek)


def _w(peek, a):
    return peek(a) | peek(a + 1) << 8


def rows(peek, no):
    """Picture `no`, rows from the bottom up: None, or (first column, mask bytes, ink bytes)."""
    a, k = _w(peek, PICTURES + 4 * no), _w(peek, PICTURES + 4 * no + 2)
    n, a, out = peek(a), a + 1, []
    for _ in range(n):
        c, a = peek(a), a + 1
        if not c:
            out.append(None)
            continue
        o, w = c & 15, c >> 4
        out.append((o, [peek(k + i) for i in range(w)], [peek(a + i) for i in range(w)]))
        a, k = a + w, k + w
    return out


def pixels(peek, no):
    """{(x from the place's column, rows above the bottom line): index 1 ink, 2 body, 4 ink inside the body, 3 outline}"""
    out = {}
    for dy, q in enumerate(rows(peek, no)):
        if not q:
            continue
        o, mask, ink = q
        for c, (m, i) in enumerate(zip(mask, ink)):
            for b in range(8):
                body, black = not m >> (7 - b) & 1, i >> (7 - b) & 1
                if body or black:
                    out[((o + c) * 8 + b, dy)] = (4 if body else 1) if black else 2
    for (x, y), v in list(out.items()):
        if v in (2, 4):
            for p in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                out.setdefault(p, 3)
    return out


def painted(kind, no, pix, ent):
    """A colour map on a picture: key kind:picture:line:byte -> [check byte (the line's ink), -, 8 palette entries,
    see-through bits]. -> the pixels, a see-through one with value 0 (its tile stays). The ring can be painted or removed."""
    if not ent:
        return pix
    ink, out = collections.defaultdict(int), dict(pix)
    for (x, y), v in pix.items():
        if v in (1, 4):
            ink[y, x // 8] |= 0x80 >> (x % 8)
    for x, y in pix:
        e = ent.get('%s:%d:%d:%d' % (kind, no, y, x // 8))
        if e and e[0] == ink.get((y, x // 8), 0):
            n = int(e[2][x % 8], 16) if isinstance(e[2], str) else e[2][x % 8]
            if len(e) > 3 and e[3] & 0x80 >> (x % 8):
                out[x, y] = 0
            elif n:
                out[x, y] = n
    return out


def tiles(pix, outline, no=0, ent=None):
    """-> [(x offset, y offset from the bottom line (down is +), 128 bytes)] for the 16 x 16 tiles that hold anything."""
    if not pix:
        return []
    if not outline:                     # a ring pixel: no value, its tile stays: the option changes pattern bytes only
        pix = {k: 0 if v == 3 else v for k, v in pix.items()}
    pix = painted('man', no, pix, ent)
    for (x, y), v in list(pix.items()):
        if v and v != 3:                # room for a painted outline round the drawing's own lines too: no value, its tile stays
            for p in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                pix.setdefault(p, 0)
    bx0 = min(x for x, _ in pix)
    top = max(y for _, y in pix)
    cells = collections.defaultdict(lambda: bytearray(128))
    for (x, y), v in pix.items():
        i, j = (x - bx0) // 16, (top - y) // 16
        c, px, py = cells[(i, j)], (x - bx0) % 16, (top - y) % 16
        c[py * 8 + px // 2] |= v << (0 if px & 1 else 4)
    return [(bx0 + 16 * i, 16 * j - top, bytes(cells[(i, j)])) for i, j in sorted(cells, key=lambda k: (k[1], k[0]))]


def small_pattern(data, outline, kind=None, no=0, ent=None):
    """An 8 x 8 picture at (1, 1) of a 16 x 16 tile, with its outline. Paint keys count x and line from the picture."""
    pix = {(b, r): 1 for r in range(8) for b in range(8) if data[r] >> (7 - b) & 1}
    for x, y in list(pix):
        for p in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            pix.setdefault(p, 3)
    if not outline:
        pix = {k: v for k, v in pix.items() if v != 3}
    c = bytearray(128)
    for (x, y), v in painted(kind, no, pix, ent).items():
        c[(y + 1) * 8 + (x + 1) // 2] |= v << (0 if (x + 1) & 1 else 4)
    return bytes(c)


def copy_t(t):
    """T of the original 0x6955..RET on a 48K (memory waits: the model) from the frame T of its first fetch."""
    s = t
    pat = (6, 5, 4, 3, 2, 1, 0, 0)

    def acc(a, n, t):
        if 0x4000 <= a < 0x8000:                                  # not-address: the slow memory
            d = t % FRAME - FIRST
            if 0 <= d < 192 * LINE and d % LINE < 128:
                t += pat[d % 8]
        return t + n
    for pc in (COPY, COPY + 3, COPY + 6):
        t = acc(pc, 4, t)
        t = acc(pc + 1, 3, t)
        t = acc(pc + 2, 3, t)
    for i in range(2048):                                         # not-address: bytes copied
        de = S('local.view.screen') + i
        t = acc(COPY + 9, 4, t)
        t = acc(COPY + 10, 4, t)
        t = acc(S('local.work.view') + i, 3, t)
        t = acc(de, 3, t)
        t = acc(de, 1, t)
        t = acc(de, 1, t)
        if i < 2047:
            for _ in range(5):
                t = acc(de, 1, t)
    return t + 14 - s


_LINES = []


def line_table():
    """Lines the build waits, less LBASE, by the raster line the copy starts at."""
    if not _LINES:
        _LINES.extend((copy_t(FIRST + LINE * n + LINE // 2) - LINE // 2) // LINE - LBASE for n in range(312))
    return bytes(_LINES)


def data_pages(peek, outline, cmap=None):
    """-> (the tables and small patterns as {offset: bytes} of the hook page, the library pages, tiles in all)."""
    info, lists, lib, total = bytearray(8 * (NPIC + 1)), bytearray(), [bytearray()], 0
    ent = recolour_mod.entries(cmap or {})
    for no in range(1, NPIC + 1):
        tl = tiles(pixels(peek, no), outline, no, ent)
        blob = b''.join(t[2] for t in tl)
        if len(lib[-1]) + len(blob) > PAGE:
            lib.append(bytearray())
        a, lp = PAGE + len(lib[-1]), TILES + len(lists)
        info[8 * no:8 * no + 6] = bytes((len(tl), PG_HOOK + len(lib), a & 255, a >> 8, lp & 255, lp >> 8))
        lib[-1] += blob
        for x, y, _ in tl:
            lists += bytes((x & 255, y & 255))
        total += len(tl)
    if TILES + len(lists) > KEPT:
        raise ValueError('tile lists do not fit')
    small = b''.join(small_pattern([peek(a + i) for i in range(8)], outline, kind, n, ent)
                     for a, kind, n in ((STARDATA, 'star', 0), (STARDATA + 8, 'star', 1), (MARKDATA, 'mark', 0)))
    return ({PINFO: bytes(info), TILES: bytes(lists), LINES: line_table(), SMALL: small},
            [bytes(p) + bytes(PAGE - len(p)) for p in lib], total)


class Patch:
    name = 'Sai Combat fighters, star and hit mark -> hardware sprites over the game\'s own clean scene'
    hook_page_data = b''
    uses_printer_buffer = True           # the game runs code and keeps data at 0x5B00
    keep_printer_buffer = True           # NextZXOS leaves its own bytes there: the stub puts the page back

    def __init__(self, snap, outline=True, coloured=False, prof=None, poke=None, cmap=None):
        """poke: {hook symbol: bytes} - a planted fault (negative control)."""
        h = (prof or load_profile())['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        stub, code = bytearray.fromhex(h['stub']), bytearray.fromhex(h['code'])
        setup = bytearray.fromhex(h['setup'])
        for sym, val in (poke or {}).items():
            a = self.syms[sym.split('+')[0]] + int((sym.split('+') + ['0'])[1])
            dst, base = (code, 0) if a < 0x2000 else (setup, self.syms['setup']) if a >= self.syms['setup'] else (stub, STUB)
            dst[a - base:a - base + len(val)] = val
        self.stub_extra = bytes(setup)
        self.setup_call = self.syms['setup']
        self.tail_addr, self.max_tail = TAIL, TAIL_MAX
        peek = enginekit.peek(snap) if snap is not None else None
        tables, lib, self.tiles = data_pages(peek, outline, _load_map() if cmap is None else cmap)
        page = bytearray(PAGE)
        page[:len(code)] = code
        for a, b in tables.items():
            page[a:a + len(b)] = b
        page[PALS:OUTLINED] = palettes(coloured)
        page[OUTLINED] = int(outline)
        self.pages = [bytes(page)] + lib
        pages = self.pages + [bytes(PAGE)] * (len(self.pages) & 1)
        self.extra_banks = {BANK0 + i // 2: pages[i] + pages[i + 1] for i in range(0, len(pages), 2)}
        # the start stands in BASIC and the game takes random numbers from the ROM: Sinclair's ROM whole, as the plain build
        from .z80tonex import rom48
        self.page = rom48()[PAGE:2 * PAGE]
        self.slot1, self.altrom, self.sinclair_rom = (24, 0x386E), (0x386E, 0x386E + 20), True     # not-address: free ROM
        self.extra_banks[12] = self.page + bytes(8192)

        def call(sym, pad):
            return bytes((0xCD,)) + self.syms[sym].to_bytes(2, 'little') + pad
        exp = T.expected
        self.sites = [
            (STUB, bytes(len(stub)), bytes(stub)),
            (KEEP, exp('local.view.keep'), call('s_keep', b'')),
            (COPY, exp('local.view.copy'), call('s_show', b'\x18\x06' + bytes(6))),
            (STARCALL, exp('local.star.call'), call('s_star', b'')),
            (MARKATTR, exp('local.mark.attr'), call('s_mark', bytes(2))),
            (HITON, exp('local.star.hit_on'), call('s_hon', bytes(4))),
            (HITOFF, exp('local.star.hit_off'), call('s_hoff', bytes(2))),
            (ROW, exp('local.scene.row'), call('s_wipe', b''))]

    def apply(self, snap):
        n = hwaddr.BANK_SIZE
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        for a, old, new in self.sites:
            cur = bytes(ram[a - n:a - n + len(old)])
            if cur != old:
                raise ValueError('unexpected bytes at %04X (%s, expected %s)' % (a, cur.hex(), old.hex()))
            ram[a - n:a - n + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:n]), bytes(ram[n:2 * n]), bytes(ram[2 * n:])


def recolour(nex, cmap):
    """A sprite build painted with cmap -> (bytes, info). Only the pattern pages change: the game never reads them."""
    banks, peek = recolour_mod.banks(nex), recolour_mod.nex_peek(nex)
    code = bytes.fromhex(load_profile()['hooks']['code'])
    if BANK0 not in banks or bytes(banks[BANK0][:len(code)]) != code:
        raise ValueError('not a Sai Combat sprite build of this version')
    page = bytearray(banks[BANK0][:PAGE])
    tables, lib, _ = data_pages(peek, bool(page[OUTLINED]), cmap)
    for a, b in tables.items():
        page[a:a + len(b)] = b
    pages = [bytes(page)] + lib
    pages += [bytes(PAGE)] * (len(pages) & 1)
    out, changed = recolour_mod.splice(nex, {BANK0 + i // 2: pages[i] + pages[i + 1] for i in range(0, len(pages), 2)})
    return out, {'banks changed': changed}


def paint_figures(nex):
    """Every picture's patterns for a paint file's "figures" part -> {'kind:picture': ('at', [(x, y, pattern)])}; dots from the
    picture's corner. Pattern 0 is at SMALL in the hook page (star, star, mark); the library pages follow it."""
    banks = recolour_mod.banks(nex)
    page, out = banks[BANK0][:PAGE], {}
    lib = (PAGE - SMALL) // 128                  # not-address: patterns between SMALL and the first library page
    s8 = lambda v: v - 256 if v > 127 else v     # noqa: E731
    for no in range(1, NPIC + 1):
        n, pg, al, ah, ll, lh = page[PINFO + 8 * no:PINFO + 8 * no + 6]
        if not n:
            continue
        first = lib + 64 * (pg - PG_HOOK - 1) + ((al | ah << 8) - PAGE) // 128    # not-address: 64 patterns a page
        lp = ll | lh << 8
        at = [(s8(page[lp + 2 * i]), s8(page[lp + 2 * i + 1])) for i in range(n)]
        x0, y0 = min(x for x, _ in at), min(y for _, y in at)
        out['%s:%d' % ('man' if no < NPIC else 'woman', no)] = ('at', [(x - x0, y - y0, first + i) for i, (x, y) in enumerate(at)])
    for i, name in enumerate(('star:0', 'star:1', 'mark:0')):
        out[name] = ('at', [(0, 0, i)])
    return out


# ---------------------------------------------------------------------------------------------------------------
# The Next side: NextRegs, sprite attributes, patterns and palette, the two slots, the beam
# ---------------------------------------------------------------------------------------------------------------

class Next:
    def __init__(self, patch):
        from .build import rom48
        rom = bytes(rom48())
        self.rom = (rom[:PAGE], rom[PAGE:2 * PAGE])
        self.pages = {PG_HOOK + i: bytearray(p) for i, p in enumerate(patch.pages)}
        self.nr = {7: 0, 0x15: 0, 0x50: 0xFF, 0x51: 0xFF}
        self.attr = [[0] * 5 for _ in range(128)]
        self.pat = bytearray(16384)                  # not-address: size of the sprite pattern memory
        self.pal = [0] * 256
        self.patp = self.sel = self.clipi = 0
        self.clip = [0, 255, 0, 191]
        self.mem = self.sim = None
        self.beam = self.tlast = 0
        self.writes = []                  # beam lines at which the picture changed

    def now(self):
        t = self.sim.registers[25]
        self.beam += (t - self.tlast) / (8 if self.nr[7] == 3 else 1)
        self.tlast = t
        return self.beam

    def start(self, sim, beam):
        self.sim, self.mem = sim, sim.memory
        self.beam, self.tlast, self.writes = beam, sim.registers[25], []

    def line(self):
        return int((self.now() - FIRST) // LINE) % 312

    def nextreg(self, reg, val):
        if reg == 7:
            self.now()
        if reg in (0x50, 0x51):
            a = (reg - 0x50) * PAGE
            old = self.nr[reg]
            if old != 0xFF:
                self.pages[old][:] = bytes(self.mem[a:a + PAGE])
            self.mem[a:a + PAGE] = self.rom[reg - 0x50] if val == 0xFF else self.pages[val]
        self.nr[reg] = val
        if 0x35 <= reg <= 0x39:
            self.attr[self.nr.get(0x34, 0) & 0x7F][reg - 0x35] = val
            self.writes.append(self.line())
        elif reg == 0x1C:
            self.clipi = 0
        elif reg == 0x19:
            self.clip[self.clipi & 3] = val
            self.clipi += 1
        elif reg == 0x40:
            self.nr['pi'] = val
        elif reg == 0x41:
            self.pal[self.nr['pi']] = val
            self.nr['pi'] = (self.nr['pi'] + 1) & 255

    def read_port(self, regs, port):
        if port == hwaddr.PORT_NEXT_REG_DATA:
            if self.sel in (0x1E, 0x1F):
                n = self.line()
                return n >> 8 if self.sel == 0x1E else n & 255
            return self.nr.get(self.sel, 0)
        return 0xFF

    def write_port(self, regs, port, value, *x):
        if port & 0xFF == 0x5B:
            self.pat[self.patp % len(self.pat)] = value
            self.patp += 1
        elif port == hwaddr.PORT_SPRITE_SLOT:
            self.patp = (value & 0x3F) * 256 + (128 if value & 0x80 else 0)
        elif port == hwaddr.PORT_NEXT_REG_SELECT:
            self.sel = value

    def sprites(self):
        """{(x, y): (colour, index, sprite)} of what is on show, higher sprites in front."""
        out = {}
        x0, x1, y0, y1 = self.clip
        if not self.nr[0x15] & 1:
            return out
        for i in range(128):
            a0, a1, a2, a3, a4 = self.attr[i]
            if not a3 & 0x80:
                continue
            x = a0 + (a2 & 1) * 256
            x = x - 512 - 32 if x >= 384 else x - 32          # not-address: wraps at 512
            y = a1 - 32
            base = (a3 & 0x3F) * 256 + (128 if a4 & 0x40 else 0)
            for j in range(16):
                for k in range(16):
                    b = self.pat[base + j * 8 + k // 2]
                    v = b & 15 if k & 1 else b >> 4
                    if v:
                        px, py = x + (15 - k if a2 & 8 else k), y + j
                        if x0 <= px <= x1 and y0 <= py <= min(y1, 191):
                            out[(px, py)] = (self.pal[(a2 & 0xF0) + v], v, i)
        return out


def screen_bit(mem, x, y):
    a = hwaddr.SCREEN + ((y & 0xC0) << 5) + ((y & 7) << 8) + ((y & 0x38) << 2) + (x >> 3)
    return mem[a] >> (7 - (x & 7)) & 1


def _rw():
    from .sk import _rw_simulator
    return _rw_simulator()


def _run(sim, stop, limit=1500000):                        # not-address: instruction budget
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    for n in range(limit):
        ops[mem[R[24]]]()
        if R[24] == stop:
            return True
    return False


class Rig:
    """Original and patched code from one state to one common point; the Next's state lasts from event to event."""

    def __init__(self, patch, outline=True):
        from . import hooklib
        from .z80n import install
        self.patch, self.outline = patch, outline
        self.Sim, self.CMP = _rw(), hooklib.CMP_R
        self.install = install
        self.nx = Next(patch)
        self.psite = {a + k: v for a, _o, new in patch.sites for k, v in enumerate(new)}
        m = bytearray(65536)
        m[:2 * PAGE] = self.nx.rom[0] + self.nx.rom[1]
        m[patch.setup_call:patch.setup_call + len(patch.stub_extra)] = patch.stub_extra    # the loader stub's setup
        m[VSTACK:VSTACK + 2] = (0, 0)
        sim = self.sim(m, None)
        sim.registers[12], sim.registers[24] = VSTACK, patch.setup_call
        self.nx.start(sim, 0)
        _run(sim, 0)
        # the recording is checked with the 48K's memory waits (the table of copy_t); the toolkit's own simulator has none
        self.nx.pages[PG_HOOK][self.patch.syms['v_cont']] = 1

    def sim(self, mem, regs):
        sim = self.Sim(mem, {})
        if regs is not None:
            sim.registers[:] = regs
        self.install(sim, self.nx.nextreg)
        sim.set_tracer(self.nx)
        return sim

    def event(self, mem64, regs, stop=None):
        """-> (failures, original memory, patched memory, T of the patched code at 3.5 MHz)"""
        R = list(regs)
        pc = R[24]
        stop = stop or EVENTS[pc][1]
        o = bytearray(mem64)
        so = self.Sim(o, {})
        so.registers[:] = R
        so.set_tracer(self)
        fl = []
        if not _run(so, stop):
            return ['original did not reach the resume point'], o, o, 0
        p = bytearray(mem64)
        for a, v in self.psite.items():
            p[a] = v
        sp = self.sim(p, R)
        beam = R[25] % FRAME
        self.nx.start(sp, beam)
        try:
            reached = _run(sp, stop)
        except Exception as x:
            reached = False
            fl.append('hook crashed: %s' % str(x)[:60])
        t = self.nx.now() - beam
        if not reached:
            fl.append('hook did not reach the resume point')
            for r in (0x50, 0x51):
                self.nx.nextreg(r, 0xFF)
            self.nx.nextreg(7, 0)
            return fl, o, p, t
        self.endsp = so.registers[12]
        for i in self.CMP:
            if so.registers[i] != sp.registers[i]:
                fl.append('register %d differs' % i)
                if i == 15 and os.environ.get('SAI_R'):
                    print('RDELTA', EVENTS.get(pc, ('edge',))[0], (so.registers[15] - sp.registers[15]) & 127, flush=True)
        if self.nx.nr[7] != 0 or self.nx.nr[0x50] != 0xFF or self.nx.nr[0x51] != 0xFF:
            fl.append('speed or slot not given back')
        return fl, o, p, t

    def port(self, *a):
        return 0xFF

    def read_port(self, regs, port):
        return 0xFF

    def write_port(self, *a):
        pass

    def differ(self, mem64, o, p, sp, skip=()):
        skip = list(skip) + [(STUB, STUB + STUB_SIZE), (sp - DEAD, sp)]
        for a, v in self.psite.items():
            if p[a] == v and o[a] == mem64[a]:
                p[a] = o[a]
        for lo, hi in skip:
            p[lo:hi] = o[lo:hi]
        p[:2 * PAGE] = o[:2 * PAGE]
        if p != o:
            a = next(i for i in range(65536) if o[i] != p[i])
            return ['memory %04X differs' % a]
        return []

    def picture(self, o, p, extra=None):
        """The view as the Next shows it against the original's, bit for bit."""
        sp = self.nx.sprites()
        bad = []
        for y in range(64, 128):
            for x in range(256):
                q = sp.get((x, y))
                want = screen_bit(o, x, y)
                got = screen_bit(p, x, y) if q is None else int(q[0] == 0)
                if got != want and not (q and q[1] == 3 and self.outline):
                    bad.append((x, y))
        return bad


def check_event(rig, c, mem64, R, fail):
    pc = R[24]
    kind = EVENTS[pc][0]
    c[kind] += 1
    fl, o, p, t = rig.event(mem64, R)
    nx = rig.nx
    skip = []
    if fl and 'resume' in fl[-1]:
        for k in fl:
            fail('%s: %s' % (kind, k))
        return
    if kind == 'show':
        bad = rig.picture(o, p)
        if bad:
            fl.append('picture differs')
            c['picture pixels wrong'] += len(bad)
            fail('show: pixels', (len(bad), bad[0]))
        sp = nx.sprites()
        c['sprite pixels compared'] += len(sp)
        c['most sprites'] = max(c['most sprites'], sum(1 for a in nx.attr if a[3] & 0x80))
        if any(a[3] & 0x80 for a in nx.attr[40:]):
            fl.append('star or mark left on')
        if any(64 <= n < 128 for n in nx.writes):
            fl.append('sprites written with the beam on the view')
        keepn = rig.patch.syms['v_keepn']
        keepn = nx.pages[PG_HOOK][keepn] | nx.pages[PG_HOOK][keepn + 1] << 8
        want = copy_t(R[25] % FRAME) - keepn * LINE     # the scene's keeping at hook 1 comes out of the wait
        d = int(t - want)
        c['time: passes over by 2 lines or more'] += d > 2 * LINE
        c['time: most T over'] = max(c['time: most T over'], d)
        c['time: most T under'] = max(c['time: most T under'], -d)
        if d < -2 * LINE:
            fl.append('the copy takes less time than the original')
        skip = [(hwaddr.SCREEN + 0x800, hwaddr.SCREEN + 0x1000)]      # not-address: the middle third
    elif kind == 'star':
        a = o[STARAT] | o[STARAT + 1] << 8
        want = {(x, y) for y in range(64, 128) for x in range(256)
                if (x >> 3) == (a & 31) and 0 <= y - (64 + ((a & 0xE0) >> 2)) < 8 and
                o[STARDATA + 8 * (o[STARPIC] & 1) + y - (64 + ((a & 0xE0) >> 2))] >> (7 - (x & 7)) & 1}
        got = {k for k, v in nx.sprites().items() if v[2] == 40 and v[1] == 1}
        if got != want:
            fl.append('star sprite not on the star')
    elif kind == 'mark':
        cell = o[MARKCELL] | o[MARKCELL + 1] << 8
        col, row = cell & 31, (cell - hwaddr.SCREEN - 0x1800) >> 5     # not-address: the attribute area
        want = {(col * 8 + b, row * 8 + r) for r in range(8) for b in range(8) if o[MARKDATA + r] >> (7 - b) & 1}
        sp = nx.sprites()
        got = {k for k, v in sp.items() if v[2] == 41 and v[1] == 1}
        if 8 <= row < 16 and got != want:
            fl.append('hit mark sprite not on the mark')
        if sp and got and {v[0] for k, v in sp.items() if k in got} != {0xE0 if o[cell] & 7 == 2 else 0x1C}:
            fl.append('hit mark colour')
        pix = hwaddr.SCREEN + ((row >> 3) << 11) + ((row & 7) << 5) + col
        skip = [(pix + 256 * r, pix + 256 * r + 1) for r in range(8)] + [(cell, cell + 1)]
        colour_cell(c, fl, mem64, o, p, cell)
    elif kind in ('hit on', 'hit off'):
        pal = nx.attr[40][2] >> 4
        cell = _w(o.__getitem__, S('local.var.starcell'))
        if kind == 'hit on':
            if pal != (3 if o[cell] & 7 == 2 else 4):
                fl.append('star not in the flash colour')
            skip = [(cell, cell + 1)]                                  # the square is left out
            colour_cell(c, fl, mem64, o, p, cell)
        elif pal != 2:
            fl.append('star not back in its colour')
    elif kind == 'row':
        h = R[6]
        if h == 0x48:                                                   # not-address: the view's third
            r = R[7] >> 5
            if any(y < 72 + 8 * r for _x, y in nx.sprites()):
                fl.append('men left over the painted rows')
    fl += rig.differ(mem64, o, p, rig.endsp, skip)
    for k in fl:
        fail('%s: %s' % (kind, k))


VIS_METHOD = ('at each event where the original colours a square for a figure (the hit mark, the star\'s hit), that colour cell '
              'after the original\'s code and after the build\'s, each against the cell before the event')
VIS_ZERO = 'no hit in the frames replayed: the fighters themselves write no colours'


def colour_cell(c, fl, before, o, p, cell):
    """One square the original colours for a figure: the build must leave it as it was."""
    c['visible colour cells checked'] += 1
    c['visible colour cells of the original with a figure colour'] += o[cell] != before[cell]
    if p[cell] != before[cell]:
        c['visible colour cells holding a figure colour'] += 1
        fl.append('a figure colour in a colour cell')


def _mem64(m):
    m = m.m if hasattr(m, 'm') else m
    if len(m) == 65536:
        return bytearray(m)
    return bytearray(m[i] for i in range(65536))


def verify(patch, rzx_path, stop=None, start=0, outline=True, collect=0, progress=None, first_fail=False):
    """Replay the recording on the original; every hook event from frame `start` checked. -> (Counter, examples, states)"""
    from .simrun import play_rzx
    c, ex, states = collections.Counter(), collections.defaultdict(list), []
    rig = Rig(patch, outline)
    sites = {a for a, _o, _n in patch.sites[1:]}
    inter = {a + k for a, o, _n in patch.sites[1:] for k in range(1, len(o))} - set(EVENTS)

    class Stop(Exception):
        pass

    class H:
        frame = 0

        def on_sim(h, sim):
            h.R, h.mem = sim.registers, sim.memory
            c['segments'] += 1

        def on_desync(h, *a):
            h.fail('replay desynchronised', a[:2])

        def on_frame(h, n):
            h.frame = n

        def fail(h, k, info=()):
            c[k + '!'] += 1
            if len(ex[k]) < 4:
                ex[k].append((h.frame,) + tuple(info))
            if first_fail:
                raise Stop

        def before(h, pc):
            if pc in EVENTS and h.frame >= start:
                R = list(h.R)
                mem = _mem64(h.mem)
                if pc == KEEP:
                    for rec in RECS:
                        col = mem[rec] & 31
                        c['man column %02d, byte +2 %+d' % (col, mem[rec + 2] - col)] += 1
                if pc == KEEP and len(states) < collect:
                    states.append((R, bytes(mem)))
                check_event(rig, c, mem, R, h.fail)

        def on_write(h, a, v, pc, mem):
            if STUB <= a < STUB + STUB_SIZE:
                h.fail('game wrote the stubs', (a,))

    try:
        c['frames'] = play_rzx(rzx_path, H(), stop=stop, keep_snapshots=True)
    except Stop:
        pass
    return c, dict(ex), states


# The columns a fighter can stand in. A record's byte +2 is the column of its address plus one (the two round starts at
# 0x66CC and 0x67D9 hold 3 and 18), and only the two plotters change either: they step both together and stop when +2 is
# 19 (0x66F6, 0x6803) or 2 (0x6702, 0x680F). So the address columns are 1 to 18. Outside them the original itself draws a
# figure over the next text line (a mirrored one starts 13 columns to the right): no state of the game, not tested.
MAN_COLUMNS = range(1, 19)


def off_screen(mem, no, col, face):
    """The data bytes of picture `no` that fall outside the 32 columns for a fighter whose address is column `col`: the
    original writes them over the far edge of another line. -> [(mask address, ink address)]. A row's byte numbers run
    from column `col` rightwards, or (facing 0, mirrored) from column col + 12 leftwards."""
    peek = mem.__getitem__
    a, k = _w(peek, PICTURES + 4 * no), _w(peek, PICTURES + 4 * no + 2)
    n, a, out = peek(a), a + 1, []
    for _ in range(n):
        c, a = peek(a), a + 1
        if not c:
            continue
        o, w = c & 15, c >> 4
        for i in range(w):
            x = col + o + i if face else col + 12 - o - i
            if not 0 <= x <= 31:
                out.append((k + i, a + i))
        a, k = a + w, k + w
    return out


def unit_tests(patch, state, outline=True, columns=MAN_COLUMNS, pictures=range(1, 53)):
    """The whole view routine from 0x6923 with each man in every column he can stand in, both facings, every picture:
    the places the recording never reaches. The original's plotters are the truth.
    One cure: a long blow at a side (picture 25 in column 1 or 18) is wider than the screen there, and the original puts
    the rest on the far side of another line. The build leaves it out. The truth for such a case is the original's own
    plotters on the same state with just those data bytes made empty (mask 0xFF, ink 0); the other man then stands in
    picture 1, because both men read one picture table."""
    R0, mem = state
    rig = Rig(patch, outline)
    c, ex = collections.Counter(), []
    for no in pictures:
        for col in columns:
            for face in (0, 1):
                cols = (col, columns[0] + columns[-1] - col)
                wide = [w for w in (0, 1) if off_screen(mem, no, cols[w], face)]
                for cut in wide or [None]:
                    m = bytearray(mem)
                    for w, rec in enumerate(RECS):
                        cc = cols[w]
                        a = S('local.work.view') + 0xE0 + (7 << 8) + cc     # not-address: the view's bottom line
                        m[rec], m[rec + 1], m[rec + 2], m[rec + 3] = a & 255, a >> 8, cc + 1, face
                        m[rec + 6] = no if cut in (None, w) else 1
                    if cut is not None:
                        for mask, ink in off_screen(mem, no, cols[cut], face):
                            m[mask], m[ink] = 0xFF, 0
                        c['edge cases cut at a side'] += 1
                    R = list(R0)
                    fl, o, p, _t = rig.event(m, R, stop=AFTER)
                    bad = rig.picture(o, p) if not fl else []
                    c['edge cases'] += 1
                    if fl or bad:
                        c['edge cases FAIL!'] += 1
                        if len(ex) < 6:
                            ex.append((no, col, face, fl[:2], len(bad), bad[:2]))
    return c, ex


def plants():
    """(name, poke): each must be caught."""
    nop = lambda n: bytes(n)
    h = load_profile()['hooks']
    d_show = bytes.fromhex(h['stub'])[int(h['syms']['neg_r'], 16) + 1 - STUB]
    return [('the other man in front', {'neg_order': nop(3)}), ('mirrored man one pixel off', {'neg_mir+1': bytes((32 + 87,))}),
            ('scene not kept', {'neg_keep': nop(2)}), ('DE not given back to the caller', {'neg_de': nop(3)}),
            ('IX not given back to the caller', {'neg_ix': nop(2)}), ('no wait after the copy', {'neg_wait': nop(2)}),
            ('no wait for the beam', {'neg_beam+1': bytes((40,))}), ('men not wiped with a new scene', {'neg_wipe': nop(3)}),
            ('no star sprite', {'neg_star': nop(3)}), ('no hit mark sprite', {'neg_mark': nop(3)}),
            ('star not turned at a hit', {'neg_hon': nop(3)}), ('star colour not given back', {'neg_hoff': nop(4)}),
            ('R one off', {'neg_r+1': bytes(((d_show + 1) & 127,))})]


NEG_FRAMES = 1500                               # not-address: a planted fault is looked for here first, then in the whole recording


def caught_plants(z80, recording):
    """{planted fault: True if the replay finds it}"""
    from . import z80tonex as zt
    out = {}
    for name, poke in plants():
        bad = Patch(zt.Z80Snapshot(str(z80)), poke=poke)
        out[name] = any(any(k.endswith('!') for k in verify(bad, recording, stop=stop, first_fail=True)[0]) for stop in (NEG_FRAMES, None))
    return out


def build(source, destination, **kw):
    from . import z80tonex as zt
    p = Patch(zt.Z80Snapshot(str(source)), **kw)
    conv = zt.convert(str(source), str(destination), None, True, quiet=True, patch=p)
    return p, conv


def auto(a, z80, name, out, say):
    from . import z80tonex as zt
    from .nextboot import check
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    say('Game      : %s' % name)
    say('Engine    : sai_combat (both fighters, star and hit mark as sprites over the game\'s own clean scene)')
    plain = os.path.join(str(out), name + '.nex')
    conv = zt.convert(str(z80), plain, TAIL, True, quiet=True, keep_printer_buffer=True)
    bad = check(plain, str(z80), None, (conv[1], conv[1] + len(conv[2])))
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    ok = not bad
    patch, made = None, {}
    for tail, kw in (('_sprites', {}), ('_nooutline', {'outline': False}), ('_coloured', {'coloured': True}),
                     ('_coloured_nooutline', {'coloured': True, 'outline': False})):
        path = os.path.join(str(out), name + tail + '.nex')
        p, conv = build(z80, path, **kw)
        patch = patch or p
        made[tail] = os.path.basename(path)
        bad = check(path, str(z80), p, (conv[1], conv[1] + len(conv[2])))
        say('Sprites   : %s  %s  boot %s' % (os.path.basename(path), md5(path), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
        ok = ok and not bad
    both = lambda f: {'Coloured fighters': {'default': made[f], 'loading': None}}
    with open(os.path.join(str(out), name + '_outputs.json'), 'w') as h:
        json.dump(dict(default=made['_sprites'], plain=os.path.basename(plain), colours=both('_coloured'),
                       toggles=figoutline.toggle(made['_nooutline'], colours=both('_coloured_nooutline')), other=[]), h, indent=1)
    say('Library   : %d tiles in %d pages' % (patch.tiles, len(patch.pages) - 1))
    for r in list(a.rzx or []):
        c, ex, states = verify(patch, r, stop=getattr(a, 'quick', None), collect=1)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['show']:
            fails['no copy of the view compared'] = 1
        runchecks.measured(runchecks.RUN, 'views compared with the original picture', c['show'], sum(fails.values()))
        say('Verify    : %s  %d frames, %s -> %s' % (os.path.basename(str(r)), c['frames'], dict(c),
                                                     'IDENTICAL' if not fails else 'FAILED %s' % dict(ex)))
        ok = ok and not fails
        vis = [c['visible colour cells ' + k] for k in ('checked', 'holding a figure colour', 'of the original with a figure colour')]
        vc = visiblecheck.report(runchecks.RUN, VIS_METHOD, *vis, original_zero_reason='' if vis[2] else VIS_ZERO)
        say('Visible   : %s: cells checked %d; still a figure colour %d; original %d' % ((vc.get('status'),) + tuple(vis)))
        ok = ok and vc.get('status') != 'fail'
        if states:                  # the columns the recording does not reach, each fighter picture in each
            e, ex = unit_tests(patch, states[0])
            say('Edges     : %s %s' % (dict(e), 'IDENTICAL' if not e['edge cases FAIL!'] else 'FAILED %s' % ex))
            ok = ok and not e['edge cases FAIL!']
        neg = caught_plants(z80, r) if not fails else {}
        runchecks.negatives(runchecks.RUN, neg, why='' if neg else 'the replay failed')
        say('Negatives : %d of %d planted faults caught' % (sum(neg.values()), len(plants())))
        ok = ok and len(neg) == len(plants()) and all(neg.values())
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
