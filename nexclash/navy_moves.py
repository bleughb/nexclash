"""Navy Moves, part 1 (Dinamic, 1988, 48K) - engine 'navy_moves': every moving figure as hardware sprites. Facts and
decisions: games/navy_moves.md; hooks: asm/navy_moves_hooks.asm; places: docs/sites/navy_moves.json.

The game draws into a buffer and copies it to the screen about 7 times a second. In the build its two figure plotters note
each picture and do all their work with their stores turned into loads, so the buffer holds scenery only; every copy sends the
noted pictures' patterns to the half of the sprite memory that is not on show, waits for the beam to leave the window, changes
sprites and window together and waits out the rest of the original copy's time. The 108 pictures come from the user's file.

verify() runs the recording twice in step: the original, and the build (its real hooks and patched bytes on a model of the
Next) with the original's port reads and its interrupts at the same places of the game's code (inside a hook where the
original was inside its copy). After every copy the build's sprites must be the ones the original's own calls ask for, and
screen and sprites together must show the original's picture; after every pass the game's memory must be the original's.
"""
import collections
import copy
import hashlib
import json
import os

from . import figoutline, hooklib, hwaddr, runchecks, scenerypaint, seethrough, sitetable, tailplace, visiblecheck
from . import recolour as rc

NAME = 'navy_moves'
T = sitetable.load(NAME)
S = T.site
STUBS, GFX, LISTS = S('scratch.area'), S('gfx.table'), S('local.list.start')
GFX_END = GFX + 0x2230                               # not-address: a size
BUFFER, NOISEP = S('buffer.base'), S('local.noise.pointer')
BUF_ATTR = BUFFER + 3072
WIDTH, LINES = 32, 96                                # the buffer: bytes a line, lines
PAGE, PAT0, SLOT = 24, 25, 0x2000                    # not-address: Next pages: hooks, patterns; a page's size
NOISE = 0x0400                                       # not-address: the ROM bytes the interrupt handler reads for a noise
FULL, MOST = 64, 100                                 # not-address: notes and patterns a half; sprites
WORK = (33, 0x3000)                                  # not-address: the work area of zone 1's window: page, place at slot 1
SEA, RINGS, SRCS, CONST = WORK[1], 0x3300, 0x3600, 0x3700        # not-address: as in the hooks
TILE = 128                                           # not-address: bytes a 16 x 16 pattern of 4 bits a pixel
INK, BLACK, WHITE, CYAN = 1, 2, 9, 7                 # colours inside a figure's palette group
GFX_MD5 = '2840eb00aa2329c3ab2233c3e7c194a0'         # every picture, the way the file has it
WAVE_LINE = 76                                       # the line every wave stands on; the sea's cyan row starts at line 88
KINDS = ('player', 'boat', 'mine', 'jetski', 'mast', 'monster', 'shot', 'wave')
PALETTE = (0xB6, 0x16, 0xE3, 0xB4, 0x14, 0xA0, 0xB6, 0xB6)      # RRRGGGBB, one fixed colour a figure type (setup's `palette`)
_KIND = {                                            # picture (its address in the file) -> figure type
    'player': '79EE 7A20 7A62 7A94 7AC6 7AF8 7B2A 7BA4 7C06 7C88 8068 80BA 810C 8E0C 8EAE 8F50 8386',
    'boat': '7898 790A 797C 7E0A 7E1C 7E2E 7E50 7E72 7E94 7EC6 7EF8 7F2A 7F5C 7FEE 815E 81B0 8202 8254 835A 8374 8418 8462 '
            '8544 8626 8670 86A2 8A4C 8A7E 8D56 8D78 8DAA 921E 9338 9452 956C 95FE 9634 9676 96F0 96FA 9758',
    'mine': '7C9A 7CAC',
    'jetski': '7CBE 7D20 7D3A 7D84 8348',
    'mast': '8AB0 8B32 8B94 7DE6 7DF8',
    'monster': '82B8 82EA 832C 8336 86EC 876E 87F0 8872 88F4 8976 89A8 89EA 8BD6 8C08 8C52 8CB4 8FF2 9024 906E 90D0 9132 9194 '
               '9704 970E',
    'shot': '91F6 9200 920A 9214 9610 9622 9730 973A 9744 974E',
    'wave': '7530 760A 76E4 77BE'}
KIND_OF = {int(a, 16): KINDS.index(k) for k, v in _KIND.items() for a in v.split()}
WAVES = tuple(int(a, 16) for a in _KIND['wave'].split())
STATIC = [(S('local.crew.colour') + o, b'\x77', b'\xBE') for o in (2, 4, 9, 11, 13, 15)]
STORES = {S('plotter.write'): 0x77, S('local.plotter.colour'): 0x77}
COLOURS = os.path.join(rc.HERE, 'docs', 'profiles', NAME + '_colours.json')
RECOLOUR = dict(game=NAME, output='sprites', colours='docs/profiles/%s_colours.json' % NAME, clear=True,
                note='Key picture:byte (the picture\'s address in the file, hex; its byte number, the way the file starts); '
                     'nibbles index the 16 colours of the figure type\'s palette group.')
scenery_map = scenerypaint.ula_map
CMP = hooklib.CMP_R                                  # every register at the unit cases, R too


# Figures the game puts together from several pictures. Their joints are where the game's own mask clears nothing (a flat edge at a byte's
# end) or where the part is drawn without a mask (UNMASKED): an outline there would run through the figure.
PARTS = {k: tuple(int(a, 16) for a in v.split()) for k, v in {
    'boat and man': '7898 790A 797C 79EE 7A20 7A62 7A94 7AC6 7AF8', 'jet-ski and rider': '7CBE 7D20 7D3A 7D84',
    'shark': '7E94 7E2E 7E50 7E72 7EC6 7EF8 7F2A 96F0', 'octopus': '8418 8626 8670 86A2 8462 8544 9634 9676 96FA 921E 9338 9452',
    'crane': '82B8 82EA 832C 8336 8348', 'monster': '86EC 876E 87F0 8872 88F4 8976 89A8 89EA', 'small submarine': '8A4C 8A7E',
    'diver and air': '815E 81B0 8202 9758', 'the end': '956C 95FE'}.items()}
PART_OF = {a: k for k, v in PARTS.items() for a in v}
UNMASKED = (0x86EC, 0x876E, 0x87F0, 0x8872, 0x88F4, 0x8976)     # the monster's heads and the left halves of its neck


def is_navy_moves(snap):
    """The detector: the unpatched game's bytes at every named site (machine included)."""
    return T.accepts(snap)


def load_profile():
    from . import enginekit
    return enginekit.load_profile(NAME)


# ---------------------------------------------------------------------------------------------
# Pictures: from the game's own records
# ---------------------------------------------------------------------------------------------

def _mirror(b):
    return int('{:08b}'.format(b)[::-1], 2)


def pictures(peek):
    """{address: (width in bytes, height, bytes)} the way the file starts (a record turned round now is turned back)."""
    out = {}
    for a in sorted(KIND_OF):
        h, w = peek(a), peek(a + 1)
        raw = [peek(a + 2 + i) for i in range(w * (h & 127))]
        if h & 0x80:
            raw = [_mirror(raw[y * w + w - 1 - x]) for y in range(h & 127) for x in range(w)]
        out[a] = (w, h & 127, bytes(raw))
    return out


def gfx_md5(pics):
    return hashlib.md5(b''.join(a.to_bytes(2, 'little') + bytes(pics[a][:2]) + pics[a][2] for a in sorted(pics))).hexdigest()


def ink_of(pic):
    w, h, raw = pic
    return {(x * 8 + k, y) for y in range(h) for x in range(w) for k in range(8) if raw[y * w + x] >> (7 - k) & 1}


def ring(w, h, raw):
    """The mask the game makes from a picture (0xC604), byte by byte as its code does it, with its slips at the byte edges:
    [w + 2 bytes a line]: the 8 pixels left of the picture, the picture's, the 8 to its right; a 0 bit is cleared."""
    n = w + 2
    m = bytearray(b''.join((raw[y * w:y * w + w] + b'\0\0') * 2 for y in range(h)))
    e = (0xAB3E + len(m)) & 255                      # not-address: the low byte the copy before it leaves in E
    at = n - 1
    for y in range(h):
        for _x in range(w + 1):
            low = 0
            for src, keep in ((at + 2 * n, True), (at - 3 * n, False)):
                a = 0
                if 0 <= src < len(m):
                    a = h0 = m[src]
                    c, a = a >> 7, a << 1 & 255      # RLA (carry clear)
                    c, e = e >> 7, (e << 1 | c) & 255        # RL E
                    a |= h0
                    c, e = e & 1, e >> 1             # RR E (carry clear)
                    c, a = a & 1, a >> 1 | c << 7    # RRA
                    c, a = a & 1, a >> 1 | c << 7    # RRA
                    c, e = e & 1, e >> 1 | c << 7    # RR E
                    a |= h0
                    c, e = e >> 7, e << 1 & 255      # RL E (carry clear)
                    a = (a << 1 | c) & 255           # RLA
                    if keep:
                        m[src] = a
                low |= a
            m[at] = ~(low | m[at]) & 255
            at += 1
        m[at] = 255
        at += n + 1
    return [bytes(m[2 * n * y + n - 1:2 * n * y + 2 * n - 1]) for y in range(h)]


def closed(ink, w, h):
    """The gaps the lines close in: background pixels no walk up / down / left / right from outside reaches."""
    todo, out = [(-1, -1)], {(-1, -1)}
    while todo:
        x, y = todo.pop()
        for p in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if -1 <= p[0] <= w and -1 <= p[1] <= h and p not in ink and p not in out:
                out.add(p)
                todo.append(p)
    return {(x, y) for x in range(w) for y in range(h)} - out - ink


def pixels(a, pic, outline=True, cmap=None):
    """{(x, y): palette index} of a picture's sprite: the lines in the figure's colour, closed gaps black, a 1-pixel black
    outline up / down / left / right. A front wave shows what the game shows of it: its line in the sea's own colours (white,
    cyan in the lowest row) and the game's black ring without its corners (the outline rule), inside the picture's own bytes."""
    ink, (w, h, raw) = ink_of(pic), pic
    if a in WAVES:
        near = figoutline.outline(ink)
        out = {(x * 8 + k, y): BLACK for y, row in enumerate(ring(w, h, raw)) for x in range(w) for k in range(8)
               if not row[x + 1] >> (7 - k) & 1 and (x * 8 + k, y) in near}
        out.update({(x, y): CYAN if WAVE_LINE + y >= 88 else WHITE for x, y in ink})
    else:
        body = ink | closed(ink, w * 8, h)
        out = {p: BLACK for p in (body | figoutline.outline(body) if outline else body)}
        out.update({p: INK for p in ink})
    ent = rc.entries(cmap or {})
    for i, b in enumerate(raw):
        e = ent.get('%04X:%d' % (a, i))
        if e and e[0] == b:
            for k in range(8):
                p = (i % w * 8 + k, i // w)
                if e[2][k]:
                    out[p] = e[2][k]
                elif len(e) > 3 and e[3] & (0x80 >> k):
                    out[p] = 0
    return {p: v for p, v in out.items() if v}


def behind(a, pic):
    """The black pixels of a part, outline and closed gaps, that go behind every part of its figure: all the game's own mask does not clear."""
    if a not in PART_OF:
        return set()
    ink, (w, h, raw) = ink_of(pic), pic
    gaps = closed(ink, w * 8, h)
    edge = figoutline.outline(ink | gaps) | gaps
    if a in UNMASKED:
        return edge
    return edge - {(x * 8 + k, y) for y, row in enumerate(ring(w, h, raw)) for x in range(-1, w + 1) for k in range(8) if not row[x + 1] >> (7 - k) & 1}


def tiles(px):
    """A picture's 16 x 16 pieces: [(dx, dy, 128 bytes)]; dx even (the game's cuts and places are)."""
    out = []
    if not px:
        return out
    y0, y1 = min(y for _x, y in px), max(y for _x, y in px)
    while y0 <= y1:
        band = {p: v for p, v in px.items() if y0 <= p[1] < y0 + 16}
        while band:
            x0 = min(x for x, _y in band) & ~1
            data = bytes(band.get((x0 + x, y0 + y), 0) << 4 | band.get((x0 + x + 1, y0 + y), 0) for y in range(16) for x in range(0, 16, 2))
            out.append((x0, y0, data))
            band = {p: v for p, v in band.items() if p[0] >= x0 + 16}
        y0 += 16
    return out


class Art:
    """Every picture's pieces, and the build's pages: the tables behind the hooks, the pattern pages."""

    def __init__(self, pics, outline=True, cmap=None, layers=True):
        self.pics = pics
        self.px = {a: pixels(a, p, outline, cmap) for a, p in pics.items()}
        self.back = {}                               # outlines in sprites behind the figures' (layers False: the fault this is for, for the tests)
        for a in pics if outline and layers else ():
            back = {p for p in behind(a, pics[a]) if self.px[a].get(p) == BLACK}
            if back:
                self.back[a] = tiles({p: BLACK for p in back})
                self.px[a] = {p: v for p, v in self.px[a].items() if p not in back}
        self.tiles = {a: tiles(p) for a, p in self.px.items()}
        self.pages, self.at = [bytearray()], {}
        for a in sorted(pics):
            for k, ts in ((a, self.tiles[a]), ((a, 'back'), self.back.get(a, ()))):
                data = b''.join(t[2] for t in ts)
                if len(self.pages[-1]) + len(data) > SLOT:
                    self.pages.append(bytearray())
                self.at[k] = (PAT0 + len(self.pages) - 1, SLOT + len(self.pages[-1]))
                self.pages[-1] += data
        full = WORK[0] - PAT0 + 1
        if len(self.pages) > full or len(self.pages) == full and len(self.pages[-1]) > SEA - SLOT:
            raise ValueError('the patterns run into the work area')
        while len(self.pages) < full:
            self.pages.append(bytearray())
        self.pages[-1] = bytearray(self.pages[-1]).ljust(SLOT, b'\0')
        for a, v in self.work().items():
            self.pages[-1][a - SLOT:a - SLOT + len(v)] = v
        self.patterns = b''.join(bytes(p).ljust(SLOT, b'\0') for p in self.pages)

    def work(self):
        """The work area of zone 1's window: the waves' rings, the lines and colours that never change, and where each line of the
        lower six rows comes from (0xF505's list: eight lines and their colours, six times): 28 empty lines, the 20 of the waves."""
        rings = b''.join(row[1:10] for a in WAVES for row in ring(*self.pics[a]))
        const = bytes(32) + b'\x07' * 32 + b'\x07' * 29 + b'\x05' * 3 + b'\x05' * 32
        src, line = b'', 48
        for row in range(6, 12):
            for _k in range(8):
                src += (CONST if line < WAVE_LINE else SEA + 32 * (line - WAVE_LINE)).to_bytes(2, 'little')
                line += 1
            src += (CONST + (96 if row == 11 else 64 if row == 10 else 32)).to_bytes(2, 'little')
        return {RINGS: rings, SRCS: src, CONST: const}

    def tables(self, page, syms):
        """HTAB and INFO written into the hook page."""
        at, h0 = syms['INFO'], GFX >> 8
        by = collections.defaultdict(list)
        for a in sorted(self.pics):
            by[a >> 8].append(a)
        info = {}
        for a in sorted(self.pics):
            w, h, _raw = self.pics[a]
            rec = b''
            for ts, (pg, adr), more in ((self.tiles[a], self.at[a], a in self.back), (self.back.get(a, ()), self.at[a, 'back'], False)):
                if ts or not rec:
                    rec += bytes((KIND_OF[a] << 4, len(ts), pg, adr & 255, adr >> 8, 0xFF, h | more << 7))
                    rec += b''.join(bytes((dx & 255, dy & 255, (w * 8 - 16 - dx) & 255)) for dx, dy, _d in ts)
            info[a] = at
            page[at:at + len(rec)] = rec
            at += len(rec)
        for hi in range(h0, h0 + 36):                # not-address: HSIZE in the hooks
            page[syms['HTAB'] + 2 * (hi - h0):syms['HTAB'] + 2 * (hi - h0) + 2] = at.to_bytes(2, 'little')
            rec = b''.join(bytes((a & 255,)) + info[a].to_bytes(2, 'little') for a in by.get(hi, ())) + b'\xff'
            page[at:at + len(rec)] = rec
            at += len(rec)
        if at > SLOT:
            raise ValueError('hook tables too long: %04X' % at)
        self.table_end = at


# ---------------------------------------------------------------------------------------------
# The build
# ---------------------------------------------------------------------------------------------

class Patch:
    name = 'Navy Moves figures -> hardware sprites (plotters that store nothing, copies in step with the beam)'
    hook_page_data = b''
    uses_printer_buffer = False
    tail_addr = None

    def __init__(self, prof=None, outline=True, see=False, cmap=None):
        from .build import rom48
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.stubs, self.code = bytes.fromhex(h['stubs']), bytes.fromhex(h['page'])
        self.stub_extra, self.setup_call = bytes.fromhex(h['setup']), self.syms['setup']
        self.outline, self.see = outline, see
        self.cmap = cmap if cmap is not None else _load_map(rc.build_colours_path(COLOURS))
        self.rom = rom48()
        jp = lambda s: b'\xc3' + self.syms[s].to_bytes(2, 'little')
        heads = [('plotter.entry', 's_note'), ('local.boat.entry', 's_fig1'), ('local.list.empty', 's_clear'),
                 ('local.buffer.empty', 's_empty'), ('local.copy.six', 's_six'), ('local.copy.ten', 's_ten'),
                 ('copier.entry', 's_all'), ('local.copy.fight', 's_fight'),
                 ('screen.clear', 's_cls'), ('irq.handler', 's_isr_in'), ('local.irq.end', 's_isr_out')]
        self.sites = [(S(n), T.expected(n)[:3], jp(s)) for n, s in heads] + STATIC
        self.sites.append((S('local.page.clear'), T.expected('local.page.clear')[:3], b'\xcd' + jp('s_page')[1:]))
        self.sites.append((STUBS, bytes(len(self.stubs)), self.stubs))
        self.extra_banks = {}

    def art(self, pics):
        return Art(pics, self.outline, self.cmap)

    def hook_page(self, art):
        page = bytearray(SLOT)
        page[:len(self.code)] = self.code
        page[NOISE:NOISE + 256] = self.rom[NOISE:NOISE + 256]
        page[self.syms['see']] = 3 if self.see else 0xFF
        art.tables(page, self.syms)
        return bytes(page)

    def apply(self, snap):
        if snap.is128:
            raise ValueError('Navy Moves patch expects the 48K snapshot')
        n = hwaddr.BANK_SIZE
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])

        class View:                                  # the converter's snapshot has no machine field: a 48K view
            machine = '48K'
            memory = bytes(n) + bytes(ram)
        bad = T.check(View)
        if bad:
            raise ValueError('not the Navy Moves dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        art = self.art(_checked(View.memory.__getitem__))
        for a, old, new in self.sites:
            cur = bytes(ram[a - n:a - n + len(old)])
            if cur != old:
                raise ValueError('unexpected bytes at %04X (%s, expected %s)' % (a, cur.hex()[:40], old.hex()[:40]))
            ram[a - n:a - n + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:n]), bytes(ram[n:2 * n]), bytes(ram[2 * n:])
        self.tail_place = None
        tailplace.place(self, snap)
        self.extra_banks = _banks(self.hook_page(art), art.patterns)


def _banks(page, patterns):
    data = page + patterns
    data = data.ljust(-(-len(data) // hwaddr.BANK_SIZE) * hwaddr.BANK_SIZE, b'\0')
    return {PAGE // 2 + i: data[i * hwaddr.BANK_SIZE:(i + 1) * hwaddr.BANK_SIZE] for i in range(len(data) // hwaddr.BANK_SIZE)}


def _checked(peek):
    pics = pictures(peek)
    if gfx_md5(pics) != GFX_MD5:
        raise ValueError('the figures\' pictures are not the expected ones: %s' % gfx_md5(pics))
    return pics


def _load_map(path):
    from . import coloursheet as cs
    return cs.load(path) if os.path.exists(path) else {}


def colour_identity(peek):
    """What a colour map's keys mean and which graphics they belong to."""
    return dict(schema=1, game=NAME, engine=NAME, keys='picture:byte v1', geometry=None, inputs={'graphics': gfx_md5(pictures(peek))})


def recolour(nex, cmap):
    """A build of this engine with the colour map cmap: only the hook page's tables and the pattern pages change."""
    banks = rc.banks(nex)
    k = PAGE // 2
    p = Patch(cmap={})
    n = p.syms['see']
    if k not in banks or banks[k][n + 1:NOISE] != p.code[n + 1:NOISE]:
        raise ValueError('not a Navy Moves sprite build of this version')
    pics = _checked(rc.nex_peek(nex))
    p.see = banks[k][n] == 3
    old = {b: banks[b] for b in banks if b >= k}
    p.outline = any(all(old.get(b) == v for b, v in _banks(p.hook_page(Art(pics, o)), Art(pics, o).patterns).items()) for o in (True,)) or \
        not all(old.get(b) == v for b, v in _banks(p.hook_page(Art(pics, False)), Art(pics, False).patterns).items())
    p.cmap = cmap
    art = p.art(pics)
    new = _banks(p.hook_page(art), art.patterns)
    out, changed = rc.splice(nex, {b: v for b, v in new.items() if b in banks})
    return out, {'banks changed': changed}


# ---------------------------------------------------------------------------------------------
# The build as a machine: the hook page and the pattern pages at slots 0 and 1, patched memory, the Next's sprites
# ---------------------------------------------------------------------------------------------

class Model(hooklib.NextModel):
    """The Next as the hooks see it, plus slots 0 and 1, the clip window and the game's port reads from a queue."""

    def __init__(self, sim, rom, page, patterns, **kw):
        self.pages = {0xFF: list(rom[:SLOT]), PAGE: list(page)}
        self.rom1, self.patterns, self.low, self.high = list(rom[SLOT:2 * SLOT]), patterns, 0xFF, 0xFF
        self.last = list(patterns[-SLOT:])
        self.clip, self.clipi, self.pal = [0, 255, 0, 191], 0, {}
        self.feed, self.outs, self.short = collections.deque(), [], 0
        hooklib.NextModel.__init__(self, sim, **kw)

    def nextreg(self, reg, v):
        m = self.sim.memory
        if reg == hwaddr.NR_MMU0:
            if v != self.low:
                if self.low == PAGE:
                    self.pages[PAGE] = m[0:SLOT]     # the hook page is RAM; the ROM is not
                self.low = v
                m[0:SLOT] = self.pages[v]
        elif reg == hwaddr.NR_MMU0 + 1:
            k = (v - PAT0) * SLOT
            if self.high == WORK[0]:
                self.last = m[SLOT:2 * SLOT]         # this page is written too
            self.high = v
            m[SLOT:2 * SLOT] = self.rom1 if v == 0xFF else self.last if v == WORK[0] else list(self.patterns[k:k + SLOT])
        elif reg == 0x1C and v & 2:
            self.clipi = 0
        elif reg == 0x19:
            self.clip[self.clipi & 3] = v
            self.clipi += 1
        elif reg == 0x41:
            i = self.nr.get(0x40, 0)
            self.pal[i] = v
            self.nr[0x40] = (i + 1) & 255
        hooklib.NextModel.nextreg(self, reg, v)

    def hook(self, a):
        """A byte of the hook page, mapped or not."""
        return self.sim.memory[a] if self.low == PAGE else self.pages[PAGE][a]

    def hook2(self, a):
        return self.hook(a) | self.hook(a + 1) << 8

    def read_port(self, regs, port):
        if port in (hwaddr.PORT_NEXT_REG_SELECT, hwaddr.PORT_NEXT_REG_DATA):
            return hooklib.NextModel.read_port(self, regs, port)
        if self.feed:
            return self.feed.popleft()
        self.short += 1
        return 0xFF

    def write_port(self, regs, port, value, *x):
        if port & 1:
            hooklib.NextModel.write_port(self, regs, port, value, *x)

    def sprites(self):
        """[(x, y, palette group, turned round, 128 pattern bytes)] of every visible sprite, in number order."""
        out = []
        for a in self.attrs:
            if not a[3] & 0x80:
                continue
            if not (a[3] & 0x40 and a[4] & 0x80) or a[2] & 6 or a[4] & 0x3F:
                raise ValueError('not a plain 4-bit sprite: %s' % a)
            base = (a[3] & 63) * 256 + (TILE if a[4] & 0x40 else 0)
            out.append((a[0] | (a[2] & 1) << 8, a[1], a[2] >> 4, a[2] >> 3 & 1, bytes(self.pattern[base:base + TILE])))
        return out


W2 = 512                                             # bits of a picture row: sprite x 0-511


def _rows(data, turned):
    """A pattern's 16 rows -> [(ink bits, black bits)], 16 bits each, the left pixel highest."""
    out = []
    for y in range(16):
        i = b = 0
        for x in range(8):
            v = data[y * 8 + x]
            for n in (v >> 4, v & 15):
                i, b = i << 1 | (n not in (0, BLACK)), b << 1 | (n == BLACK)
        out.append((int('{:016b}'.format(i)[::-1], 2), int('{:016b}'.format(b)[::-1], 2)) if turned else (i, b))
    return out


def layer(sprites, clip):
    """Sprites -> {screen line: (ink bits, black bits)}, bit 511 - (x + 32), the later sprite in front, the clip window kept."""
    out = {}
    full = sum(1 << (W2 - 1 - (x + 32)) for x in range(clip[0], clip[1] + 1))
    for x, y, _p, turned, data in sprites:
        for r, (i, b) in enumerate(_rows(data, turned)):
            line = ((y + r) & 255) - 32
            if not (i | b) or not clip[2] <= line <= clip[3]:
                continue
            sh = W2 - 16 - x
            i, b = (i << sh if sh >= 0 else i >> -sh) & full, (b << sh if sh >= 0 else b >> -sh) & full
            oi, ob = out.get(line, (0, 0))
            out[line] = (oi & ~(i | b) | i, ob & ~(i | b) | b)
    return out


SAME = (2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 18, 19, 20, 21, 22, 23)      # not-address: every register but A, F, R at an interrupt


class Twin:
    """The build's machine from the original's memory and registers."""

    def __init__(self, patch, mem, regs, pics, patched=True):
        self.wait, self.waiting = (patch.syms['copy.beam'], patch.syms['copy.go']), False
        from .sk import _rw_simulator
        self.patch, self.pics, self.patched = patch, pics, patched
        m = [mem[a] for a in range(0x10000)]
        art = patch.art(pics)
        self.art = art
        self.sim = _rw_simulator()(m, None, None, {'int_active': 0})     # interrupts come from here only, none upsets LD A,I
        self.mem, self.R = self.sim.memory, self.sim.registers
        self.nx = Model(self.sim, m[:2 * SLOT], patch.hook_page(art), art.patterns)
        if patched:
            for a, _old, new in patch.sites:
                self.mem[a:a + len(new)] = list(new)
            self.R[:] = list(regs)[:len(self.R)]
            self.setup(patch)
        self.R[:len(regs)] = list(regs)[:len(self.R)]
        self.R[25] = self.nx.t_last = int(self.R[25])
        self.nx.real = 0.0
        self.count = 0

    def setup(self, patch):
        m, R = self.mem, self.R
        org, code = patch.setup_call, patch.stub_extra
        keep = m[org:org + len(code)]
        m[org:org + len(code)] = list(code)
        sp = 0xBFF0                                  # not-address: any stack outside the code
        k2 = m[sp - 16:sp + 2]
        m[sp], m[sp + 1] = 0, 0
        R[12], R[24] = sp, org
        n = 0
        while R[24] != 0 and n < 400000:             # not-address: the end marker
            self.sim.opcodes[m[R[24]]]()
            n += 1
        m[org:org + len(code)], m[sp - 16:sp + 2] = keep, k2

    def interrupt(self):
        """The frame interrupt, IM 2."""
        R, m = self.R, self.mem
        sp = (R[12] - 2) & 0xFFFF
        m[sp], m[(sp + 1) & 0xFFFF] = R[24] & 255, R[24] >> 8
        v = R[14] << 8 | 0xFF                        # not-address: the bus byte
        R[12], R[24], R[26] = sp, m[v] | m[(v + 1) & 0xFFFF] << 8, 0
        R[25] += 19                                  # not-address: T
        R[15] = R[15] & 0x80 | (R[15] + 1) & 0x7F    # not-address: the acknowledge counts as a fetch

    def run(self, stop, limit=6000000, at=None, hits=(), bar=False, same=SAME, rand=None):
        """On to PC in stop (and, with at, to those registers too) -> PC, or None. hits: instruction counts at which an
        interrupt comes as soon as the build takes one."""
        R, ops, m, n = self.R, self.sim.opcodes, self.mem, 0
        hits = list(hits)
        if at is not None and R[24] in stop and all(R[k] == at[k] for k in same) and (rand is None or m[NOISEP] == rand):
            return R[24]                             # there already
        last = 0
        while True:
            pc = R[24]
            if self.nx is not None and self.nx.low != 0xFF and (pc == self.wait[0] or last == self.wait[1]):
                self.waiting = pc == self.wait[0]    # to the end of the DI
            # not right after an EI; while a copy waits for the beam, only where the frame interrupt truly comes (line 248): the wait
            # goes by the line it read, and a hit at any other line would come between that and the DI, which the machine cannot do
            if hits and n >= hits[0] and R[26] and m[last] != 0xFB and not (self.waiting and not 248 <= self.nx.line() < 252):
                hits.pop(0)
                self.interrupt()
                pc = R[24]
            last = pc
            if m[pc] == 0x76:                        # HALT: the interrupt that ends it comes from the caller
                R[24] = (pc + 1) & 0xFFFF
            else:
                ops[m[pc]]()
            n += 1
            if R[24] in stop and (at is None or all(R[k] == at[k] for k in same)) and (rand is None or m[NOISEP] == rand):
                for _h in hits:
                    here = R[24]
                    self.interrupt()
                    self.run({here})
                self.count = n
                return R[24]
            if n > limit or bar and R[24] in COPIES:
                return None




def expected(notes, art, see=False):
    """The sprites the original's own plotter calls ask for: [(x, y, group, turned round, pattern bytes)]."""
    out = []
    for places, (rec, x, line, turned, top, end) in [(art.back, n) for n in notes] + [(art.tiles, n) for n in notes]:
        w = art.pics[rec][0] * 8
        h = art.pics[rec][1]
        line += 256 if line < -64 else 0             # no picture is higher than 63 lines: this one is below the window
        cut = top and line < top or line + h > end + 1 and end + 1 != LINES
        for dx, dy, data in places.get(rec, ()):
            if cut:
                data = b''.join(data[8 * r:8 * r + 8] if top <= line + dy + r <= end else bytes(8) for r in range(16))
            out.append(((x + (w - 16 - dx if turned else dx) + 40) & 511, (line + dy + 40) & 255, KIND_OF[rec], turned, data))
    return out


COPIES = {S('local.copy.six'): (56, 8), S('local.copy.ten'): (24, 8), S('copier.entry'): (8, 8), S('local.copy.fight'): (24, 72)}
ENDS = (S('local.lines.main') + 17, S('local.lines.fight') + 22)      # the RET of the copies


def _windows(m, nx, y0, x0):
    """The window on the build's screen with its sprites, line by line: (scenery ink, figure ink, black) as bits of 256."""
    lay = layer(nx.sprites(), nx.clip)
    out = []
    for y in range(y0, 104):                         # not-address: the window's last line is 103
        a = hwaddr.SCREEN | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2
        u = int.from_bytes(bytes(m[a + x0 // 8:a + 31]), 'big') << 8
        i, b = lay.get(y, (0, 0))
        out.append((u, i >> (W2 - 32 - 256), b >> (W2 - 32 - 256)))
    return out


def model(clean, notes, art, y0, x0):
    """The original's own drawing done again, bit by bit: clean = the window's lines without figures; every noted picture in
    order: its black ring cleared (the game's: every neighbour, corners too) unless the game draws it without one, its lines
    set, only on the lines it may show on."""
    rows = list(clean)
    keep = (1 << (256 - x0)) - (1 << 8)
    for rec, x, line, turned, top, end, masked in notes:
        w, h, raw = art.pics[rec]
        if turned:
            raw = bytes(_mirror(raw[y * w + w - 1 - k]) for y in range(h) for k in range(w))
        rings = ring(w, h, raw) if masked else None
        lines = []
        for y in range(h):
            v = int.from_bytes(raw[y * w:y * w + w], 'big')
            sh = 256 - 8 - x - 8 * w                 # not-address: the window starts at x 8
            lines.append((v << sh if sh >= 0 else v >> -sh))
        for r in range(h):
            y = line + r
            if not (top <= y <= end) or not 0 <= y + 8 - y0 < len(rows):
                continue
            k = y + 8 - y0
            if masked:                               # made before the picture is shifted, drawn in whole bytes
                room = 8 * w + (8 if x & 7 else 0)
                at = 256 - 8 - (x & ~7) - room
                box = ((1 << room) - 1) << at if at >= 0 else ((1 << room) - 1) >> -at
                gap = ~int.from_bytes(rings[r], 'big') & ((1 << 8 * (w + 2)) - 1)
                at = 256 - 8 - x - 8 * (w + 1)
                rows[k] &= ~((gap << at if at >= 0 else gap >> -at) & box)
            rows[k] = (rows[k] | lines[r]) & keep
    return rows


def seams(notes, pics, rows, ours, y0, x0):
    """Pixels where black of ours runs through a figure made of parts: ours black, the original's screen (rows) with the ink of a part
    there, and no other figure in front. Asked of the sprites on show, not of how they were made. -> [(x, y)]"""
    ns = [n for n in notes if n[0] not in WAVES]
    if sum(n[0] in PART_OF for n in ns) < 2:
        return []
    out = []
    lift = lambda s, n: {((pics[n[0]][0] * 8 - 1 - x if n[3] else x) + n[1] + 8, y + n[2] + 8) for x, y in s if n[4] <= y + n[2] <= n[5]}
    of = [PART_OF.get(n[0]) for n in ns]
    ink = [lift(ink_of(pics[n[0]]), n) for n in ns]
    body = [i | lift(closed(ink_of(pics[n[0]]), pics[n[0]][0] * 8, pics[n[0]][1]), n) for i, n in zip(ink, ns)]
    for k, (o, (_u, _f, b)) in enumerate(zip(rows, ours)):
        v = o & b
        while v:
            x, y = 255 - (v.bit_length() - 1), y0 + k
            v &= ~(1 << 255 - x)
            for i, f in enumerate(of):               # a thing of its own in front (a shot, an explosion, a fish) keeps its outline
                if f and (x, y) in ink[i] and of.count(f) > 1 and not any(of[j] != f and (
                        (x, y) in body[j] or (x, y) in figoutline.outline(body[j])) for j in range(i + 1, len(ns))):
                    out.append((x, y))
                    break
    return out


def compare(om, t, nx, notes, art, y0, x0, c, fail, exact=True):
    """The original's window against the build's after the same copy: scenery + the noted pictures drawn the original's way must
    be the original's screen to the pixel (so every note has its true place), and the sprites must be exactly those pictures."""
    ours = _windows(t, nx, y0, x0)
    got = model([u for u, _f, _b in ours], notes, art, y0, x0)
    for k, v in enumerate(got):
        y = y0 + k
        a = hwaddr.SCREEN | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2
        o = int.from_bytes(bytes(om[i] for i in range(a + x0 // 8, a + 31)), 'big') << 8
        if o != v and exact:
            fail('the original shows something else', (y, bin(o ^ v).count('1'), hex(o ^ v)))
            break
    shown = [int.from_bytes(bytes(om[i] for i in range(a + x0 // 8, a + 31)), 'big') << 8 for a in (
        hwaddr.SCREEN | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 for y in range(y0, y0 + len(ours)))]
    cuts = seams(notes, art.pics, shown, ours, y0, x0)
    c['copies looked at for an outline through a figure of parts'] += 1
    if cuts:
        c['outline pixels through a figure of parts'] += len(cuts)
        fail('an outline runs through a figure made of parts', (len(cuts), cuts[:3], [('%04X' % n[0],) + tuple(n[1:4]) for n in notes]))
    want = expected([n[:6] for n in notes], art)
    have = nx.sprites()
    if have != want:
        k = next((k for k in range(min(len(have), len(want))) if have[k] != want[k]), min(len(have), len(want)))
        fail('sprites', (len(have), len(want), k, [v[k][:4] + (v[k][4].hex(),) if k < len(v) else None for v in (have, want)], [n[:6] for n in notes]))
    if nx.clip != [x0, 247, y0, 103]:                # not-address: the window
        fail('clip window', (nx.clip,))
    c['figure pixels compared'] += sum(bin(f).count('1') for _u, f, _b in ours)
    c['sprites compared'] += len(have)
    cells = {(x >> 3, k + y0 >> 3) for k, (_u, f, _b) in enumerate(ours) if f for x in range(256) if f >> (255 - x) & 1} if c['copies'] % 8 == 0 else ()
    c['visible colour cells checked'] += len(cells)
    for cx, cy in cells:                             # a colour the original has and the build has not is the figure's
        c['colour cells the original gave a figure'] += om[hwaddr.ATTR + 32 * cy + cx] != t[hwaddr.ATTR + 32 * cy + cx]


# ---------------------------------------------------------------------------------------------
# The replay
# ---------------------------------------------------------------------------------------------

NOTE2, NOTE1, CLEARED, EMPTIED = S('plotter.entry'), S('local.boat.entry'), S('local.list.empty') + 8, S('local.buffer.empty')
SCENERY = {S('local.water.call') + 3, S('local.quay.call.a') + 3, S('local.quay.call.b') + 3, S('local.wave.end.call') + 3}
WAVE = S('local.wave.call') + 3
LOWER = S('local.copy.six') + 77                     # the RET of the routine that empties the lower half (zone 1), 0xF552
WIPES = (S('local.clear.fill') + 8,)                  # the RET of the fill: twice a clearing, colours first
CLEAR_ITEM = S('local.copy.six') + 40                # 0xF52D: that routine's return from the list's clearing
R_PC = 24                                            # not-address: a simulator register
STACK_LOW = 0xFF80                                   # not-address: the game's stack and the bytes under it
INSIDE = {S(n) + k: S(n) for n, m in (('plotter.entry', 6), ('local.boat.entry', 7), ('screen.clear', 6)) for k in range(1, m)}


def _signed(v):
    return v - 256 if v > 127 else v


def verify(patch, rzx_path, stop=None, collect=0, progress=None, pics=None, seed=1):
    """The recording on the original with the build in step. -> (Counter, examples[, states])."""
    import random
    from .simrun import play_rzx
    rnd = random.Random(seed)
    c, ex, states = collections.Counter(), collections.defaultdict(list), []
    WATCH = {NOTE2, NOTE1, CLEARED, EMPTIED, LOWER, *COPIES, *ENDS, *WIPES}
    skip = [(a, a + len(n)) for a, _o, n in patch.sites] + [(a, a + 1) for a in STORES]
    skip += [(hwaddr.SCREEN, hwaddr.ATTR + hwaddr.ATTR_SIZE), (STACK_LOW, 0x10000)]
    skip.append((BUF_ATTR + 12 * WIDTH, BUF_ATTR + 14 * WIDTH))     # below the window: the crew's colours while it sinks away
    seen = set()

    class H:
        def __init__(h):
            h.R = h.mem = h.tw = None
            h.frame, h.notes, h.copying, h.pend, h.dead, h.at_copy = 0, [], None, 0, False, 0

        def on_sim(h, sim):
            c['segments'] += 1
            h.R, h.mem, h.tw, h.notes, h.copying, h.dead = sim.registers, sim.memory, None, [], None, False

        def on_desync(h, *a):
            h.fail('replay desynchronised', a[:2])

        def on_frame(h, n):
            h.frame = n
            if h.tw is not None and not h.dead and not h.copying and n - h.at_copy >= 14 and n % 4 == 0:
                h.standing()
            if progress and n % 1000 == 0:
                progress(n, c)

        def fail(h, k, info=()):
            c[k + '!'] += 1
            if len(ex[k]) < 5:
                ex[k].append((h.frame,) + tuple(info))

        def start(h):
            h.tw = Twin(patch, h.mem, h.R, pics if pics is not None else pictures(h.mem.__getitem__))

        def on_interrupt(h, sim, prev):
            if h.tw is None:
                h.start()
            if h.dead:
                return
            pc = h.R[R_PC]
            c['interrupts'] += 1
            if h.copying:
                h.pend += 1
                return
            if (h.tw.run({INSIDE[pc]}, at=h.R, bar=True, same=(4, 5, 8, 9, 10, 11, 12), rand=h.mem[NOISEP]) if pc in INSIDE else
                    h.tw.run({pc}, at=h.R, bar=True, rand=h.mem[NOISEP],
                             same=(4, 5, 6, 7) if WIPES[0] - 8 <= pc <= WIPES[0] else SAME)) is None:
                h.lost('an interrupt', pc)
                return
            h.tw.nx.feed.clear()
            h.tw.interrupt()

        def standing(h):
            """No copy for a while: do the figures the sprites show still stand on the original's screen? (A page or a menu that
            wipes the window without a copy.)"""
            nx = h.tw.nx
            if not nx.sprites():
                return
            f = o = 0
            for k, (_u, i, _b) in enumerate(_windows(h.tw.mem, nx, nx.clip[2], nx.clip[0])):
                y = nx.clip[2] + k
                a = hwaddr.SCREEN | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2
                f += bin(i).count('1')
                o += bin(i & int.from_bytes(bytes(h.mem[j] for j in range(a, a + 32)), 'big')).count('1')
            c['pictures without a copy looked at'] += 1
            if 2 * o < f:
                h.fail('sprites stand where the original has wiped its figures', (f, o))

        def lost(h, what, pc):
            h.fail('the build is at another point', (what, hex(pc), hex(h.tw.R[R_PC]), h.R[:24]))
            h.dead = True

        def feed(h, v):
            if h.tw is not None:
                h.tw.nx.feed.append(v)

        def before(h, pc):
            if h.tw is None:
                h.start()
            if pc not in WATCH or h.dead:
                return
            R, m = h.R, h.mem
            sp = R[12]
            ret = m[sp] | m[(sp + 1) & 0xFFFF] << 8
            if pc in (NOTE2, NOTE1):
                rec = R[6] << 8 | R[7]
                seen.add(rec)
                turned = m[rec] >> 7
                if ret in SCENERY:
                    c['scenery drawn by a figure plotter'] += 1
                    return
                if pc == NOTE2:
                    if patch.see and m[S('local.mask.mode')] == 3:
                        return
                    h.notes.append((rec, 2 * _signed(R[4]), _signed(R[5]), turned, m[S('local.clip.top')],
                                    m[S('local.clip.bottom')], m[S('local.mask.mode')] != 3 and m[S('local.mask.spread')] != 0))
                elif ret != WAVE or m[S('local.mask.spread')]:
                    h.notes.append((rec, 4 * _signed(R[5]), _signed(R[4]), turned, 0, m[S('local.boat.bottom') + 1] - 1,
                                    m[S('local.mask.spread')] != 0))
            elif pc == EMPTIED:
                c['lists dropped with the buffer'] += bool(h.notes)
                h.notes = []
            elif pc in COPIES:
                h.copying, h.pend, h.r0 = pc, 0, R[15]
            elif pc in ENDS and h.copying:
                h.copied(ret)
            elif pc in WIPES:
                if h.tw.run({pc}, at=R, same=(2, 3, 4, 5, 6, 7, 12)) is None:
                    h.lost('a wipe', pc)
                elif R[4] == hwaddr.ATTR >> 8 and h.tw.nx.sprites():
                    h.fail('sprites left at a wipe', (hex(pc),))
                c['screens cleared with every sprite off'] += R[4] == hwaddr.ATTR >> 8
            elif pc == CLEARED:
                h.notes = []
                if ret != CLEAR_ITEM:
                    h.same(pc)
            elif pc == LOWER:
                h.same(pc)

        def same(h, pc):
            """The game's memory after its figures are gone: the original's and the build's."""
            tw = h.tw
            if tw.run({pc}, at=h.R, bar=True) is None:
                h.lost('a pass', pc)
                return
            c['passes'] += 1
            if h.shown is not None and pc == CLEARED:        # the picture that was copied held no figure: the undo changed nothing
                c['windows free of figures'] += 1
                if h.shown != tw.mem[BUFFER:BUF_ATTR + 12 * WIDTH]:
                    c['cells still a figure colour'] += 1
                    h.fail('a figure in the window')
            h.shown = None
            o, t = [h.mem[i] for i in range(0x10000)], tw.mem
            if c['passes'] % 4 and c['passes'] > 60:
                return
            c['whole memories compared'] += 1
            if collect and len(states) < collect and c['copies'] > 40 * len(states) + 5:
                states.append((list(h.R), [h.mem[i] for i in range(0x10000)]))
            pos = 0x4000                             # not-address: where the RAM begins
            for a, b in sorted(skip + [(LISTS, BUFFER)]) + [(0x10000, 0x10000)]:       # not-address: the end
                if a > pos:
                    k = next((i for i in range(pos, a) if o[i] != t[i]), None)
                    if k is not None:
                        h.fail('memory differs', (hex(pc), hex(k), o[k], t[k]))
                        break
                pos = max(pos, b)

        def zone1(h):
            return h.last == S('local.copy.six')

        last = shown = None

        def copied(h, ret):
            tw, nx, kind = h.tw, h.tw.nx, h.copying
            h.copying, h.last, h.at_copy = None, kind, h.frame
            if tw.run({kind}, at=None) is None:
                h.lost('a copy', kind)
                return
            r0 = tw.R[15]
            hits = sorted(rnd.randrange(3000) for _ in range(h.pend))
            nx.events.clear()
            if tw.run({ret}, hits=hits) is None or tw.R[12] != (h.R[12] + 2) & 0xFFFF:
                h.lost('the end of a copy', ret)
                return
            if not h.pend and (tw.R[15] - r0 - h.R[15] - 1 + h.r0) & 127:
                h.fail('R after a copy', (hex(kind), r0, tw.R[15], h.r0, h.R[15]))
            c['copies'] += 1
            c['copies with an interrupt inside the hook'] += bool(hits)
            for i in (2, 3, 4, 5, 6, 7, 0):
                if h.R[i] != tw.R[i]:
                    h.fail('register %d after a copy' % i, (h.R[i], tw.R[i]))
            if nx.nr[7] & 3 or nx.low != 0xFF or nx.high != 0xFF or tw.mem[patch.syms['f_hook']]:
                h.fail('the hook left its speed or its pages', (nx.nr[7], nx.low, nx.high))
            if nx.c['upload into a shown pattern!']:
                h.fail('a pattern on show was changed', (nx.c['upload into a shown pattern!'],))
                nx.c['upload into a shown pattern!'] = 0
            y0, x0 = COPIES[kind]
            a, b = nx.hook2(patch.syms['B_START']), nx.hook2(patch.syms['B_STOP'])
            c['worst lines of a change (report)'] = max(c['worst lines of a change (report)'], (b - a) % 312)
            if (b - a) % 312 > (y0 - 1 - a) % 312 or 104 > a >= y0 or a < 249 and a + (b - a) % 312 >= 246 and a >= 104:
                h.fail('the change ran into the beam or the frame interrupt', (a, b))
            compare(h.mem, tw.mem, nx, h.notes, tw.art, y0, x0, c, h.fail)
            h.shown = None
            if h.zone1():                            # zone 1's rows as the game paints them before its figures: white, the lowest
                for r in range(7, 13):               # cyan (and the last cell above it, which is left out here)
                    if set(tw.mem[hwaddr.ATTR + r * WIDTH + 1:hwaddr.ATTR + r * WIDTH + 30]) != {5 if r == 12 else 7}:
                        c['cells still a figure colour'] += 1
                        h.fail('a colour of a figure in the window', (r,))
                        break
            elif not patch.see:
                h.shown = tw.mem[BUFFER:BUF_ATTR + 12 * WIDTH]
            c['copies: %04X' % kind] += 1
            c['most notes (report)'] = max(c['most notes (report)'], len(h.notes))

    h = H()
    real = _feeding(h)
    try:
        c['frames'] = play_rzx(rzx_path, h, stop=stop)
    finally:
        real()
    c['pictures of the 108 seen'] = len(seen)
    ex['pictures'] = sorted(set(KIND_OF) - seen)
    return (c, dict(ex), states) if collect else (c, dict(ex))


def _feeding(h):
    """The replay's port reads copied to the build's queue. -> undo()"""
    import skoolkit.rzxplay as rz
    old = rz.RZXTracer.read_port

    def read_port(self, *a):
        v = old(self, *a)
        h.feed(v)
        return v
    rz.RZXTracer.read_port = read_port

    def undo():
        rz.RZXTracer.read_port = old
    return undo


# ---------------------------------------------------------------------------------------------
# Unit tests: every picture through both plotters and every copy, against the original from the same state
# ---------------------------------------------------------------------------------------------

BACK = 0x5B80                                        # not-address: the test's return address
TEST_SP = 0xFFF8                                     # not-address: the game's stack


class Pair:
    """The original and the build from one captured state, with a scenery of the test's own in the buffer."""

    def __init__(self, patch, state, pics):
        regs, mem = state
        self.mem, self.regs = list(mem), list(regs)
        for i in range(LINES * WIDTH):
            self.mem[BUFFER + i] = (i * 37 ^ i >> 5) & (0x92 if i >> 5 & 4 else 0x44)
        for i in range(12 * WIDTH):
            self.mem[BUF_ATTR + i] = 1 + i % 7
        self.mem[LISTS] = 0xFF                       # not-address: the end mark
        self.mem[S('local.list.pointer')], self.mem[S('local.list.pointer') + 1] = LISTS & 255, LISTS >> 8
        self.o, self.t = Twin(patch, self.mem, regs, pics, patched=False), Twin(patch, self.mem, regs, pics)
        self.regs[26] = 1                            # not-address: interrupts on, as the game has them
        self.notes, self.patch = [], patch

    def load(self, speed=0):
        for tw in (self.o, self.t):
            t = tw.R[25]
            tw.mem[hwaddr.SCREEN:] = self.mem[hwaddr.SCREEN:]
            tw.R[:len(self.regs)] = self.regs[:len(tw.R)]
            tw.R[25] = tw.nx.t_last = t
            tw.R[26] = 1                             # not-address: the simulator's IFF
        for a, _old, new in self.patch.sites:
            self.t.mem[a:a + len(new)] = list(new)
        self.t.nx.set_speed(speed)
        self.notes, self.z1, self.mixed = [], False, False

    def sea(self):
        """Zone 1's own state: the lower half of the buffer as the game empties it, both machines."""
        for tw in (self.o, self.t):
            tw.mem[BUFFER + 48 * WIDTH:BUFFER + LINES * WIDTH] = [0] * (48 * WIDTH)
            tw.mem[BUF_ATTR + 6 * WIDTH:BUF_ATTR + 12 * WIDTH] = [7] * (4 * WIDTH + 29) + [5] * (WIDTH + 3)

    def call(self, at, ret=BACK, regs=None, hits=(), poke=None):
        """Both run the routine at `at` to its return. -> '' or what went wrong"""
        for tw in (self.o, self.t):
            m, R = tw.mem, tw.R
            for a, v in (poke or {}).items():
                m[a] = v
            R[12], R[24] = TEST_SP, at
            m[TEST_SP], m[TEST_SP + 1] = ret & 255, ret >> 8
            for k, v in (regs or {}).items():
                R[k] = v
            R[15] = 0x9B                             # not-address: any R with bit 7 set
            if tw.run({ret}, 3000000, hits=hits if tw is self.t else [0] * len(hits)) is None:
                return 'no return from %04X' % at
        if self.o.R[15] != self.t.R[15]:
            return 'R after %04X: original %02X, build %02X' % (at, self.o.R[15], self.t.R[15])
        return ''

    def draw(self, rec, x, line, zone1=False, turned=0, top=0, end=95, mode=0, spread=1, ret=BACK, hits=()):
        """One picture through a plotter, both machines; x in the plotter's own steps."""
        flip = {rec: self.mem[rec] & 0x7F | turned << 7}
        self.z1 = zone1
        w, h, raw = self.t.pics[rec]
        if turned:                                   # as the game turns it: the picture's bytes in place
            raw = bytes(_mirror(raw[y * w + w - 1 - k]) for y in range(h) for k in range(w))
        flip.update({rec + 2 + i: v for i, v in enumerate(raw)})
        flip.update({S('local.mask.spread'): spread, S('local.mask.mode'): mode, S('local.clip.top'): top, S('local.clip.bottom'): end,
                     S('local.boat.bottom') + 1: end + 1})
        if zone1:
            flip.update({S('local.boat.bottom') + k: end + 1 for k in (1, 45)})
        why = self.call(NOTE1 if zone1 else NOTE2, ret, {6: rec >> 8, 7: rec & 255, 4: (line if zone1 else x) & 255,
                                                         5: (x if zone1 else line) & 255}, poke=flip, hits=hits)
        if ret in SCENERY or zone1 and ret == WAVE and not spread:
            return why
        if not zone1 and self.patch.see and mode == 3:
            self.mixed = True                        # drawn by the game, sprites always in front: only the sprites can be compared
            return why
        self.notes.append((rec, (4 if zone1 else 2) * x, line, turned, 0 if zone1 else top, end, mode != 3 and spread != 0))
        return why

    def copy(self, kind, hits=(), clean=True):
        """The copy: the original's window and the build's compared. -> '' or the first difference"""
        why = self.call(kind, hits=hits)
        if why:
            return why
        c, bad = collections.Counter({'copies': 1}), []
        nx = self.t.nx
        y0, x0 = COPIES[kind]
        compare(self.o.mem, self.t.mem, nx, self.notes, self.t.art, y0, x0, c, lambda k, info=(): bad.append('%s %s' % (k, str(info)[:120])),
                not self.mixed)
        if [i for i in range(13) if (self.o.R[i] ^ self.t.R[i]) & (0xD7 if i == 1 else 0xFFFF)]:     # F's bits 3 and 5: the last byte
            bad.append('registers %s' % [(i, hex(self.o.R[i]), hex(self.t.R[i])) for i in range(13) if self.o.R[i] != self.t.R[i]])
        if nx.c['upload into a shown pattern!']:
            bad.append('a pattern on show was changed')
            nx.c['upload into a shown pattern!'] = 0
        if nx.low != 0xFF or nx.high != 0xFF or self.t.mem[self.patch.syms['f_hook']] or not self.t.R[26]:
            bad.append('pages %02X %02X, flag %d, interrupts %d' % (nx.low, nx.high, self.t.mem[self.patch.syms['f_hook']], self.t.R[26]))
        o, t = self.o.mem, self.t.mem
        if self.z1 and o[BUFFER:BUF_ATTR + 12 * WIDTH] != t[BUFFER:BUF_ATTR + 12 * WIDTH]:
            bad.append('zone 1: the buffer is not the original\'s')
        if self.z1 and any(t[hwaddr.SCREEN | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | x] for y in range(56, 84) for x in range(1, 31)):
            bad.append('a figure in the window above the waves')
        own = self.patch.see or not clean or self.z1
        if not own and self.t.mem[BUFFER + (y0 - 8) * WIDTH:BUFFER + 76 * WIDTH] != self.mem[BUFFER + (y0 - 8) * WIDTH:BUFFER + 76 * WIDTH]:
            bad.append('a figure in the buffer')
        if not own and self.t.mem[BUF_ATTR:BUF_ATTR + 12 * WIDTH] != self.mem[BUF_ATTR:BUF_ATTR + 12 * WIDTH]:
            bad.append('a figure\'s colour in the buffer')
        return bad[0] if bad else ''

    def clear(self):
        """The game's own undo, both machines: the buffers must be equal, and clean, after it."""
        why = self.call(S('local.list.undo'))
        self.notes = []
        o, t = self.o.mem, self.t.mem
        return why or ('' if o[BUFFER:BUF_ATTR + 12 * WIDTH] == t[BUFFER:BUF_ATTR + 12 * WIDTH] == self.mem[BUFFER:BUF_ATTR + 12 * WIDTH]
                       else 'the buffer is not clean')


def unit_tests(patch, states, neg=False, pics=None):
    """Every picture both ways round at places all over and beyond the window, every copy, every speed, interrupts inside the
    hooks, scenery told from figures, the cuts, a full list, the screen's clearing. -> Counter, failures end in FAIL!"""
    c = collections.Counter()

    def result(label, why):
        c[label + (' FAIL!' if why else ' ok')] += 1
        if why and c['  example'] < 6:
            c['  example'] += 1
            c['  %s: %s' % (label, why)] += 1
    if not states:
        return c
    pics = pics or pictures(states[0][1].__getitem__)
    P = Pair(patch, states[0], pics)
    recs = [a for a in sorted(pics) if a not in WAVES]
    kinds = sorted(COPIES)
    step = 3 if neg else 1
    n = 0
    for i in range(0, 2 * len(recs), 3 * step):      # three pictures a list, zones 2 and 3
        speed = n % 4
        P.load(speed)
        why = ''
        for j in range(3):
            k = (i + j) % (2 * len(recs))
            x, line = (n * 23 + j * 41) % 150 - 24, (n * 17 + j * 29) % 130 - 32
            why = why or P.draw(recs[k % len(recs)], x, line, turned=k // len(recs), mode=3 * (k % 4 == 1), spread=int(k % 4 != 1))
        kind = kinds[n % 4]
        why = why or P.copy(kind, hits=[(n * 131) % 3000] if n % 3 == 0 else ())
        if not why and P.t.nx.nr[7] & 3 != speed:
            why = 'speed not given back'
        result('three pictures, zones 2 and 3', why)
        if not why and n % 5 == 0:
            result('the same list shown twice', P.copy(kinds[(n + 1) % 4]))
        result('the undo leaves a clean buffer', why or P.clear())
        result('no notes left: every sprite off', why or P.copy(S('copier.entry')) or ('sprites' if P.t.nx.sprites() else ''))
        n += 1
    for i in range(0, 2 * len(recs), 4 * step):      # zone 1: a wave behind, two figures, a wave in front
        P.load(n % 4)
        P.sea()
        why = P.draw(WAVES[n % 4], n * 2 % 60 - 18, WAVE_LINE, True, spread=0, ret=WAVE)
        for j in range(2):
            k = (i + j * 5) % (2 * len(recs))
            why = why or P.draw(recs[k % len(recs)], (n * 11 + j * 13) % 64 - 6, 48 + (n * 7 + j * 9) % 40, True, turned=k // len(recs),
                                end=87 if n % 3 == 0 and j else 95)
        why = why or P.draw(WAVES[(n + 1) % 4], n * 6 % 60 - 16, WAVE_LINE, True, ret=WAVE)
        result('zone 1 with a wave in front', why or P.copy(S('local.copy.six')))
        n += 1
    for i, (top, end) in enumerate(((18, 95), (0, 83), (18, 95), (0, 83)) * (1 if neg else 6)):
        P.load()
        why = P.draw(recs[(i * 7) % len(recs)], 20 + i, top - 9 + i if top else end - 12 + i, turned=i & 1, top=top, end=end)
        result('a picture the game cuts', why or P.copy(S('copier.entry')))
        P.clear()
    for i in range(4 if neg else 24):                # the end of zone 1: waves only, with their rings, and what sinks
        P.load(i % 4)
        P.sea()
        why = ''
        for j in range(5):
            why = why or P.draw(WAVES[(i + j) % 4], 2 * ((i * 5 + j * 9) % 40) - 18, WAVE_LINE, True, ret=S('local.wave.end.call') + 3)
        why = why or P.draw(recs[i * 3 % len(recs)], 10 + i, 70, True)
        result('zone 1, the waves at its end', why or P.copy(S('local.copy.six' if i % 3 else 'copier.entry'), clean=False))
    for ret in sorted(SCENERY - {S('local.wave.end.call') + 3}):
        P.load()
        why = P.draw(recs[30], 40, 40, ret=ret) or P.draw(recs[31], 60, 30)
        result('scenery drawn by the figure plotter stays', why or P.copy(S('copier.entry'), clean=False))
        P.clear()
    # an interrupt at every instruction of a note's hook, each way through it, and of the small hooks: R keeps its fetches
    ways = [('a figure', dict(ret=BACK)), ('a figure, zone 1', dict(zone1=True)), ('a wave in front', dict(zone1=True, ret=WAVE)),
            ('a wave behind', dict(zone1=True, ret=WAVE, spread=0)), ('the last waves', dict(zone1=True, ret=S('local.wave.end.call') + 3))]
    ways += [('scenery at %04X' % a, dict(ret=a)) for a in sorted(SCENERY - {S('local.wave.end.call') + 3})]
    for k in range(0, 130, 7 if neg else 1):         # not-address: instructions; a note's hook has under 120
        for name, kw in ways:
            P.load(k % 4)
            result('an interrupt inside the hook of %s' % name, P.draw(recs[30], 20, 60, hits=[k], **kw))
        for name, at in (('undo', 'local.list.undo'), ('emptying', None), ('page', 'local.page.clear')):
            if k < 45:                               # not-address
                P.load(k % 4)
                result('an interrupt inside the hook of the %s' % name, P.call(S(at) if at else EMPTIED, hits=[k], **(
                    {'ret': S(at) + 3} if name == 'page' else {})))
    P.load()                                         # more pictures than the list holds: the rest is drawn by the game
    why = ''
    for i in range(FULL + 3):
        why = why or P.draw(int(_KIND['shot'][:4], 16), i * 3 % 110, 20 + i)
    extra, P.notes = P.notes[FULL:], P.notes[:FULL]
    result('a full list', why or P.call(S('copier.entry')) or ('' if len(P.t.nx.sprites()) == FULL and len(extra) == 3 else
                                                               'sprites %d' % len(P.t.nx.sprites())))
    P.clear()
    for speed in range(4):
        P.load(speed)
        why = P.draw(recs[40], 40, 40) or P.copy(S('copier.entry'))
        if not why and not P.t.nx.sprites():
            why = 'no sprite before'
        why = why or P.call(S('screen.clear'))
        if not why and (P.t.nx.sprites() or P.t.nx.nr[7] & 3 != speed or P.t.nx.low != 0xFF):
            why = 'sprites left, speed or page'
        if not why and P.o.mem[hwaddr.SCREEN:hwaddr.ATTR] != P.t.mem[hwaddr.SCREEN:hwaddr.ATTR]:
            why = 'the screens differ'
        result('the screen cleared', why)
        P.load(speed)
        P.clear()
        P.load(speed)
        why = P.draw(recs[42], 40, 40) or P.copy(S('copier.entry')) or P.call(S('local.page.clear'), ret=S('local.page.clear') + 3)
        result('the page between two zones', why or ('sprites left' if P.t.nx.sprites() or P.t.nx.nr[7] & 3 != speed else ''))
        P.load(speed)
        why = P.draw(recs[41], 40, 40) or P.call(EMPTIED) or P.copy(S('copier.entry'))
        result('the buffer emptied without its undo', '' if not P.t.nx.sprites() else 'sprites left')
        P.load(speed)
        P.clear()
    return c


def _broken(patch, sym, new, off=0):
    q = copy.copy(patch)
    a = patch.syms[sym] + off
    code = bytearray(patch.code)
    code[a:a + len(new)] = new
    q.code = bytes(code)
    return q


def _find(patch, seq, new, nth=0):
    q = copy.copy(patch)
    code, at = bytearray(patch.code), -1
    for _ in range(nth + 1):
        at = patch.code.index(seq, at + 1)
    code[at:at + len(new)] = new
    q.code = bytes(code)
    return q


def _stub(patch, seq, new):
    """The same for the stubs in the game's memory."""
    q = copy.copy(patch)
    at = patch.stubs.index(seq)
    q.stubs = patch.stubs[:at] + new + patch.stubs[at + len(new):]
    q.sites = [s if s[0] != STUBS else (s[0], s[1], q.stubs) for s in patch.sites]
    return q


def _without(patch, name):
    q = copy.copy(patch)
    q.sites = [s if s[0] != S(name) else (s[0], s[1], s[1]) for s in patch.sites]
    return q


def negative_patches(patch):
    le = lambda v: v.to_bytes(2, 'little')
    s = patch.syms
    turned = copy.copy(patch)
    one = copy.copy(patch)
    one.art = lambda pics: Art(pics, patch.outline, patch.cmap, layers=False)
    turned.art = lambda pics: Art({a: (w, h, bytes(_mirror(raw[y * w + w - 1 - k]) for y in range(h) for k in range(w)))
                                   for a, (w, h, raw) in pics.items()}, patch.outline, patch.cmap)
    return [('the figures stay in the buffer too', _find(patch, b'\x3e\x7e\x32', b'\x3e\x77\x32')),
            ('zone 1 shown from the game\'s buffer', _find(patch, b'\xe6\x01\xc8\x32' + le(s['V_Z1']), b'\xe6\x00\xc8\x32' + le(s['V_Z1']))),
            ('the front waves without their ring', _find(patch, b'\xdd\xa6\x00\x4f', b'\xdd\xb6\x00\x4f')),
            ('the notes are not dropped at the undo', _without(patch, 'local.list.empty')),
            ('sprites left when the screen is cleared', _without(patch, 'screen.clear')),
            ('sprites left on the page between two zones', _without(patch, 'local.page.clear')),
            ('one half of the pattern memory only', _find(patch, b'\x3a' + le(s['V_HALF']) + b'\xee\x40', b'\x3a' + le(s['V_HALF']) + b'\xee\x00')),
            ('a turned picture shown unturned', _find(patch, b'\x07\x07\x07\x07\xb0', b'\xaf\xaf\xaf\xaf\xb0')),
            ('every part of a figure with its whole outline in front', one),
            ('every picture the wrong way round', turned),
            ('the game\'s cuts forgotten', _find(patch, b'\x3e\x01\x32' + le(s['V_CUT']), b'\x3e\x00\x32' + le(s['V_CUT']))),
            ('R\'s correction interrupted and not started again', _stub(patch, b'\x7e\x92\x77', b'\x7e\x00\x77')),        # s_isr_out: SUB D -> NOP
            ('the change let go just before the frame interrupt', _find(patch, b'\xfe\x93\x38', b'\xfe\x78\x38')),          # CP 147 -> CP 120
            ('28 MHz not given back', _find(patch, b'\x3a' + le(s['V_SPD']) + b'\x28\x01\xfb', b'\x3e\x03\x00\x28\x01\xfb'))]


# ---------------------------------------------------------------------------------------------
# The builds
# ---------------------------------------------------------------------------------------------

def build(z80, out, name, say=print):
    """The plain, the sprite and the options' builds with their boot checks. -> (ok, patch)"""
    from . import z80tonex as zt
    from .nextboot import check
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    path = lambda end: os.path.join(str(out), name + end)
    plain = path('.nex')
    conv = zt.convert(str(z80), plain, None, True, quiet=True)
    bad = check(plain, str(z80), None, (conv[1], conv[1] + len(conv[2])))
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    state = {'ok': not bad}

    def sprites(label, end, patch):
        zt.convert(str(z80), path(end), None, True, quiet=True, patch=patch)
        b = tailplace.boot_check(path(end), str(z80), patch)
        say('%-10s: %s  %s  boot %s' % (label, os.path.basename(path(end)), md5(path(end)), 'OK' if not b else 'MISMATCH %s' % str(b[:3])[:200]))
        state['ok'] = state['ok'] and not b
        return patch
    first = sprites('Sprites', '_sprites.nex', Patch())
    say(tailplace.line(first.tail_place))
    sprites('No outline', '_nooutline.nex', Patch(outline=False))
    sprites('See-through', '_seethrough.nex', Patch(see=True))
    toggles = dict(figoutline.toggle(name + '_nooutline.nex'))
    toggles.update(seethrough.toggle(name + '_seethrough.nex'))
    with open(path('_outputs.json'), 'w') as f:
        json.dump({'default': name + '_sprites.nex', 'plain': name + '.nex', 'toggles': toggles}, f, indent=1)
    return state['ok'], first


VIS_METHOD = ('the build\'s window and its colours after every copy against the same window once the game has undone its figures '
              '(zone 1: against the colours it paints its rows in)')
NEG_FRAMES = 1500                                    # not-address: frames of a negative control's replay, when the unit cases miss it


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : %s (plotters that store nothing, sprites and window changed together out of the beam)' % NAME)
    ok, patch = build(z80, out, name, say)
    say('Colours   : %s; outline black' % ', '.join('%s 0x%02X' % (k, v) for k, v in zip(KINDS, PALETTE)))
    from skoolkit.snapshot import Snapshot
    start = [0] * hwaddr.SCREEN + list(Snapshot.get(str(z80)).ram(-1))
    pics = _checked(start.__getitem__)
    for r in list(a.rzx or []):
        quick = getattr(a, 'quick', None)
        c, ex, states = verify(patch, r, stop=quick, collect=1, pics=pics)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['copies'] or not c['figure pixels compared']:
            fails['no figure compared: nothing verified'] = 1
        u = unit_tests(patch, states, pics=pics)
        if not states or not u:
            fails['no unit case ran'] = 1
        fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
        us = unit_tests(Patch(see=True, cmap=patch.cmap), states, pics=pics)
        fails.update({'see-through: ' + k: v for k, v in us.items() if k.endswith('FAIL!')})
        caught = {}
        for nm, q in negative_patches(patch):
            hit = any(k.endswith('FAIL!') for k in unit_tests(q, states, neg=True, pics=pics))
            if not hit:
                hit = any(k.endswith('!') for k in verify(q, r, stop=min(quick or NEG_FRAMES, NEG_FRAMES), pics=pics)[0])
            caught[nm] = hit
        runchecks.negatives(runchecks.RUN, caught)
        missed = [nm for nm, hit in caught.items() if not hit]
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        say('Unit      : %s; negative controls: %d of %d caught' % (
            ', '.join('%s %d' % (k, v) for k, v in sorted(u.items()) if not k.startswith('  ')), len(caught) - len(missed), len(caught)))
        for k in sorted(list(u) + list(us)):
            if k.startswith('  ') and k != '  example':
                say('           %s' % k[:200])
        vc = visiblecheck.report(runchecks.RUN, VIS_METHOD, c['visible colour cells checked'], c['cells still a figure colour'],
                                 c['colour cells the original gave a figure'])
        if vc.get('status') == 'fail':
            fails['visible colour cells: %s' % vc.get('why')] = 1
        say('Visible   : method %s; cells checked %d; still a figure colour %d; original %d' % (
            VIS_METHOD, c['visible colour cells checked'], c['cells still a figure colour'], c['colour cells the original gave a figure']))
        ok = ok and not fails
        say('Verify    : %s  %d frames, %d copies, %d sprites, %d figure pixels, %d passes -> %s' % (
            os.path.basename(str(r)), c['frames'], c['copies'], c['sprites compared'], c['figure pixels compared'], c['passes'],
            'IDENTICAL' if not fails else 'FAILED %s' % fails))
        for k in sorted(c):
            if not k.endswith('!') and k not in ('frames', 'copies', 'sprites compared', 'figure pixels compared', 'passes'):
                say('            %s: %d' % (k, c[k]))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(['%04X' % x for x in v] if k == 'pictures' else v)[:300]))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
