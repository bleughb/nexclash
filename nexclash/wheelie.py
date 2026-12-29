"""Wheelie (Microsphere, 1983, 48K): rider and bike, ghost rider, flag, hedgehogs, wallabies, balls and bees as hardware sprites.
Facts and design: games/wheelie.md; hooks: asm/wheelie_hooks.asm; the game's places: docs/sites/wheelie.json (no game address
stands in this module).

One cell-list walker draws every figure over the landscape, which the game scrolls on the screen itself. In the build the walker
runs on unchanged, but on a copy of the cells in a page of ours: the list it keeps, the colours and dots it tests for a hit and the
bytes the game takes its chances from stay the original's, and the screen holds the bare landscape. The figures are ready-made
pictures, made here from the game's own cell lists at build time: 1 body, 2 the closed gaps, 3 the outline, 4-15 free for painting.

Verify: the original and the patched code from the same recorded state at every patched place: registers, memory (the list
included), the bare landscape, the speed, and the sprite layer dot for dot against pictures read from the walker's own cells
(never the build's tables); every dot the original's figures light on its screen has a sprite dot at the end of each pass.
"""
import collections
import copy
import hashlib
import json
import os

from . import enginekit, hooklib, hwaddr, runchecks, scenerypaint, sitetable, spritecheck, startauto, startpics, tailplace, visiblecheck

GAME = 'wheelie'
T = sitetable.load(GAME)
S = T.site

RAM, PAGE = hwaddr.BANK_SIZE, 0x2000                    # not-address: a Next memory page
ALT_PAGE, SPAGE, LIB_PAGE, GAME_PAGE = 24, 25, 26, 4    # not-address: Next pages: alt ROM image, the asm's SPAGE, LIB, GAMEP
ROM_ORG, ROM_FREE_END = 0x386E, 0x3D00                  # not-address: the alt ROM image's free span
SCREEN_END = hwaddr.ATTR + 0x300                        # not-address: end of the screen memory
PTRS, LISTS, LISTS_END = 0x1000, 0x1200, 0x1800         # not-address: the state page: the asm's PTRS and what they point to
SLOT4 = 4 * PAGE                                        # not-address: slot 4, where the state page stands
PLACE0, PLACES = 112, 8                                 # not-address: the asm's PLACE0: two places of 8 patterns
WALK, ERASE, CLEAR, PICTURES = S('plotter.entry'), S('local.erase.entry'), S('screen.clear'), S('local.picture.table')
_W = T.expected('plotter.entry')
COUNT, LIST_END = (int.from_bytes(_W[k:k + 2], 'little') for k in (8, 4))       # the walker's own operands, never patched
ENTRY = 7                                               # not-address: bytes of a list entry: four lines, colour, address
# a pass's draws: (site, hook, the game's routine)
DRAWS = {S(n): (n, h, S(t)) for n, h, t in (
    ('local.pass.scroll', 'h_all', 'local.draw.all'), ('local.pass.still', 'h_all', 'local.draw.all'),
    ('local.hit.bike', 'h_bike', 'local.draw.bike'), ('local.hit.others', 'h_others', 'local.draw.others'),
    ('local.fall.draw', 'h_bike', 'local.draw.bike'), ('local.fall.last', 'h_bike', 'local.draw.bike'),
    ('local.fuel.draw', 'h_bike', 'local.draw.bike'), ('local.ghost.met', 'h_met', 'local.ghost.far'))}
DONE = {a + 3: a for a in DRAWS}                        # behind the CALL: the pass has drawn
OUTS = {S(n): n for n in ('local.turn.right', 'local.turn.left', 'local.restart', 'local.won')}
COPY = (('local.walk.address.full', 1, 0x80), ('local.walk.address.full', 3, 0x88), ('local.walk.address.half', 1, 0x80),
        ('local.walk.address.half', 3, 0x88), ('local.walk.address.next', 1, 0x80), ('local.walk.address.next', 3, 0x88),
        ('local.walk.colour.cell', 2, 0x88), ('local.walk.colour.cell', 5, 0x99))        # not-address: high bytes of the copy
INTERIORS = {a + k: a for a in (WALK, ERASE, CLEAR, *DRAWS, *OUTS) for k in (1, 2)}
CMP = hooklib.CMP                                       # all but R (the game never reads it), T, MEMPTR
DEAD = 32                                               # not-address: game stack bytes below SP a hook may use
FAST = 6.5                                              # 28 MHz over 3.5 with the memory's waits, the slower core's
RSP, RPC, RT = 12, 24, 25                               # not-address: simulator register indexes
VIEW_H = 128                                            # not-address: lines of the play area; the walker cuts its cells there
STACK = 64                                              # not-address: bytes below SP that are dead

# ---- the pictures ----------------------------------------------------------------------------------------------------------
KINDS = {'rider': (*range(0x02, 0x20), *range(0x42, 0x60), *range(0x80, 0x8F), *range(0xC0, 0xCF)), 'ghost': (0x00, 0x01),
         'flag': (0x40, 0x41), 'hedgehog': (*range(0x97, 0x9B), *range(0xD7, 0xDB)), 'wallaby': (*range(0x8F, 0x93), *range(0xCF, 0xD3)),
         'ball': (*range(0x93, 0x97), *range(0xD3, 0xD7)), 'bee': (*range(0x9B, 0x9F), *range(0xDB, 0xDF))}      # not-address: picture numbers
KIND_OF = {n: k for k, ns in KINDS.items() for n in ns}
COLOUR_OF = {'rider': 0xB6, 'ghost': 0x1C, 'flag': 0xFF, 'hedgehog': 0xE0, 'wallaby': 0xE3, 'ball': 0x1F, 'bee': 0xFC}  # RRRGGGBB: the game's own
GAME_COLOUR = {'rider': 0x07, 'ghost': 0x44, 'flag': 0x47, 'hedgehog': 0x42, 'wallaby': 0x43, 'ball': 0x45, 'bee': 0x46}  # not-address: colour bytes
BODY, INSIDE, OUTLINE, BLACK = 1, 2, 3, 0
ROWS_OF = tuple(KINDS)                                  # palette rows
FREE = (0x02, 0x03, 0xA0, 0xE0, 0xA2, 0xE3, 0x14, 0x1C, 0x16, 0x1F, 0xFC, 0xFF)         # not-address: entries 4-15: the computer's colours
HALF = 0x20                                             # not-address: picture bit 5: four lines higher


def _np():
    import numpy
    return numpy


def load_profile():
    return enginekit.load_profile(GAME)


def is_wheelie(snap):
    """The unpatched game's bytes at every named site (machine included), in a SkoolKit snapshot or a z80tonex one."""
    if getattr(snap, 'machine', None) is None and hasattr(snap, 'banks'):
        if getattr(snap, 'is128', False):
            return False
        from types import SimpleNamespace
        snap = SimpleNamespace(machine='48K', memory=bytes(RAM) + bytes(snap.banks[5]) + bytes(snap.banks[2]) + bytes(snap.banks[0]))
    return T.accepts(snap)


def signed(v):
    return v - 256 if v > 127 else v


def cells(get, n):
    """Picture n's cells: [(dx, dy, its eight bytes)], as the walker reads them."""
    p = get(PICTURES + 2 * n) | get(PICTURES + 2 * n + 1) << 8
    out, x, y = [], 0, 0
    while len(out) < 64:                                # not-address: more cells than any picture has
        x, y, p = x + signed(get(p)), y + signed(get(p + 1)), p + 2
        while True:
            out.append((x, y, bytes(get(p + k) for k in range(8))))
            p += 8
            if get(p) == 0xFF:
                break
            y += 1
        p += 1
        if get(p) == 0x80:
            return out
    raise ValueError('picture %02X has no end' % n)


def heights(get, n):
    """The picture's numbers in play: its own, and the one four lines higher where the game's table has the same cells for it."""
    same = all(get(PICTURES + 2 * n + k) == get(PICTURES + 2 * (n | HALF) + k) for k in (0, 1))
    return (n, n | HALF) if same else (n,)


def beside(d):
    """Dots up, down, left or right of a dot."""
    np = _np()
    p = np.pad(d, 1)
    return p[:-2, 1:-1] | p[2:, 1:-1] | p[1:-1, :-2] | p[1:-1, 2:]


def look(ink):
    """Ink with a margin of one dot -> the picture: body, closed gaps, outline."""
    np = _np()
    d = np.pad(ink, 1)
    out = np.zeros(d.shape, bool)
    out[0], out[-1], out[:, 0], out[:, -1] = True, True, True, True
    out &= ~d
    while True:
        more = (out | beside(out)) & ~d
        if (more == out).all():
            break
        out = more
    img = d * BODY + (~d & ~out) * INSIDE
    img[beside(d) & (img == 0)] = OUTLINE
    return img.astype(np.uint8)


def picture(parts):
    """Cells -> (x, y of the first dot from the figure's cell, the picture)."""
    np = _np()
    x0, y0 = min(c[0] for c in parts), min(c[1] for c in parts)
    w, h = max(c[0] for c in parts) - x0 + 1, max(c[1] for c in parts) - y0 + 1
    ink = np.zeros((8 * h, 8 * w), bool)
    for x, y, b in parts:                               # a later cell covers an earlier one, as on the screen
        ink[8 * (y - y0):8 * (y - y0) + 8, 8 * (x - x0):8 * (x - x0) + 8] = np.unpackbits(np.frombuffer(b, np.uint8)).reshape(8, 8) > 0
    ys, xs = np.nonzero(ink)
    top, left = int(ys.min()), int(xs.min())
    return 8 * x0 + left - 1, 8 * y0 + top - 1, look(ink[top:ys.max() + 1, left:xs.max() + 1])


def cut(img):
    """The picture in as few 16 x 16 pieces as a grid gives -> [(x, y, piece)]."""
    np = _np()
    best = None
    for oy in range(16):
        for ox in range(16):
            full = np.zeros((-(-(img.shape[0] + oy) // 16) * 16, -(-(img.shape[1] + ox) // 16) * 16), np.uint8)
            full[oy:oy + img.shape[0], ox:ox + img.shape[1]] = img
            got = [(x - ox, y - oy, full[y:y + 16, x:x + 16]) for y in range(0, full.shape[0], 16) for x in range(0, full.shape[1], 16)
                   if full[y:y + 16, x:x + 16].any()]
            if best is None or len(got) < len(best):
                best = got
    return best


class Art:
    """Every picture cut into patterns, and the hook's tables. cmap: a painted map (recolour)."""

    def __init__(self, get, cmap=None):
        np = _np()
        self.tiles, self.at, self.boxes = [], {}, {}
        ptrs, lists, used = bytearray(512), bytearray(), set()                          # not-address: a word a picture number
        for kind in sorted(KINDS, key=lambda k: k == 'rider'):                          # the rider's pictures last: loaded in play
            if kind == 'rider':
                self.fixed = len(self.tiles)
                if self.fixed > PLACE0:
                    raise ValueError('%d patterns that stay, %d places' % (self.fixed, PLACE0))
            for n in KINDS[kind]:
                x0, y0, img = picture(cells(get, n))
                for (y, x), v in ((k[2:], v) for k, v in (cmap or {}).items() if k[:2] == (kind, n)):
                    if y < img.shape[0] and 8 * x < img.shape[1]:
                        part = img[y, 8 * x:8 * x + 8]
                        new = np.array(v[:len(part)], np.uint8)
                        part[:] = np.where((new > 0) & (part > 0), new, part)
                        used.add((kind, n, y, x))
                got = cut(img)
                if len(got) > PLACES:
                    raise ValueError('picture %02X: %d patterns' % (n, len(got)))
                if kind == 'rider' and len(self.tiles) // 64 != (len(self.tiles) + len(got) - 1) // 64:        # not-address: patterns a page
                    self.tiles += [bytes(128)] * (-len(self.tiles) % 64)                                       # not-address: bytes, patterns
                first = len(self.tiles)
                self.tiles += [(q[:, 0::2] << 4 | q[:, 1::2]).tobytes() for _x, _y, q in got]
                self.at['%s:%02X' % (kind, n)] = ('at', [(x, y, first + i) for i, (x, y, _q) in enumerate(got)])
                self.boxes[n] = (x0, y0, img)
                page = LIB_PAGE + first // 64 if kind == 'rider' else 0                                        # not-address: patterns a page
                for a in heights(get, n):
                    ptrs[2 * a:2 * a + 2] = (SLOT4 + LISTS + len(lists)).to_bytes(2, 'little')
                lists += bytes((len(got), 16 * ROWS_OF.index(kind), page, first % 64 if page else first))      # not-address: patterns a page
                lists += b''.join(bytes(((x0 + x) & 255, (y0 + y) & 255)) for x, y, _q in got)
        if len(lists) > LISTS_END - LISTS:
            raise ValueError('the lists are %d bytes' % len(lists))
        self.tables = bytes(ptrs + lists)
        left = set(cmap or {}) - used
        if left:
            raise ValueError('no such place in a picture: %s' % (sorted(left)[:3],))


def palette():
    return b''.join(bytes((c, 1 if c & 3 else 0)) for k in ROWS_OF for c in (0, COLOUR_OF[k], BLACK, BLACK, *FREE))


# ---- the patch ---------------------------------------------------------------------------------------------------------------
class Patch:
    name = 'Wheelie figures -> hardware sprites (the walker runs on a copy; the screen keeps the bare landscape)'
    uses_printer_buffer = True          # the snapshot holds 202 live bytes in 0x5B00-0x5BFF; the stub puts them back
    keep_printer_buffer = True
    hook_page_data = b''
    setup_call = 0xD000                 # not-address: the loader stub's own setup origin, outside the game's memory

    def __init__(self, prof=None, cmap=None, poke=None, unhook=()):
        """poke: {label: bytes} for a broken build; unhook: places left as the game's."""
        from .build import rom48
        self.prof, self.cmap = prof or load_profile(), cmap
        h = self.prof['hooks']
        self.syms = y = {k: int(v, 16) for k, v in h['syms'].items()}
        parts = {'rom': (bytearray.fromhex(h['rom']), ROM_ORG), 'setup': (bytearray.fromhex(h['setup']), self.setup_call)}

        def put(key, at, data):
            b, org = parts[key]
            b[at - org:at - org + len(data)] = data
        put('setup', y['colours'], palette())
        for k, v in (poke or {}).items():
            put('rom', y[k], v)
        self.rom_code, self.stub_extra = (bytes(parts[k][0]) for k in ('rom', 'setup'))
        self.tail_addr = None
        regs = self.regblock = ROM_ORG + len(self.rom_code)
        self.slot1, self.altrom = (ALT_PAGE, regs), (ROM_ORG, regs + 20)
        rom = rom48()
        if regs + 20 + 100 > ROM_FREE_END or any(b != 0xFF for b in rom[ROM_ORG:regs + 120]):     # not-address: registers, the tail's put-back
            raise ValueError('the hooks\' range is not free (0xFF) in the 48K ROM')
        page = bytearray(rom[PAGE:RAM])
        page[ROM_ORG - PAGE:regs - PAGE] = self.rom_code
        self.page = bytes(page)
        w = lambda sym: y[sym].to_bytes(2, 'little')
        sites = [(WALK, 'plotter.entry', b'\xc3' + w('h_walk')), (ERASE, 'local.erase.entry', b'\xc3' + w('h_erase')),
                 (CLEAR, 'screen.clear', b'\xc3' + w('h_clr'))]
        sites += [(a, n, b'\xcd' + w(hk)) for a, (n, hk, _t) in DRAWS.items()] + [(a, n, b'\xcd' + w('h_out')) for a, n in OUTS.items()]
        self.sites = [(a, T.expected(n)[:3], new) for a, n, new in sites if n not in unhook]
        self.sites += [(S(n) + k, T.expected(n)[k:k + 1], bytes((v,))) for n, k, v in COPY]
        self.extra_banks, self.pages, self.art = {}, {}, None

    def set_art(self, get):
        self.art = Art(get, self.cmap)
        st = bytearray(PAGE)
        st[PTRS:PTRS + len(self.art.tables)] = self.art.tables
        tiles = b''.join(self.art.tiles)
        tiles = tiles.ljust(-(-len(tiles) // (2 * PAGE)) * 2 * PAGE, b'\0')
        self.pages = {SPAGE: bytes(st)}
        self.pages.update({LIB_PAGE + i: tiles[i * PAGE:(i + 1) * PAGE] for i in range(len(tiles) // PAGE)})
        if len(self.pages) - 1 != 2 * len(RECOLOUR['roles']['banks']):
            raise ValueError('the pictures fill %d pages' % (len(self.pages) - 1))

    def apply(self, snap):
        if not is_wheelie(snap):
            raise ValueError('Not the supported Wheelie snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        self.set_art(lambda a: ram[a - RAM])
        for a, old, new in self.sites:
            if bytes(ram[a - RAM:a - RAM + len(old)]) != old:
                raise ValueError('unexpected code at %04X' % a)
            ram[a - RAM:a - RAM + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:RAM]), bytes(ram[RAM:2 * RAM]), bytes(ram[2 * RAM:])
        self.info = tailplace.place(self, snap, keep_printer_buffer=True)
        self.extra_banks = {ALT_PAGE // 2: self.page + self.pages[SPAGE]}
        self.extra_banks.update({b: self.pages[2 * b] + self.pages[2 * b + 1] for b in RECOLOUR['roles']['banks']})
        self.start_pictures = startauto.auto(self.art.at, RECOLOUR['roles'], keep=GAME, plain=self.cmap and (lambda: self.unpainted(bytes(ram))))

    def unpainted(self, ram):
        """{bank: bytes} of the pictures without the colour map (startauto.py)"""
        p = Patch(cmap={})
        p.set_art(lambda a: ram[a - RAM])
        return {b: p.pages[2 * b] + p.pages[2 * b + 1] for b in RECOLOUR['roles']['banks']}


# ---- painting (docs/COLOURS.md, docs/ENGINE_CONTRACT.md) ---------------------------------------------------------------------
COLOURS = 'docs/profiles/wheelie_colours.json'          # a painted colour map; none yet: the colours above
RECOLOUR = {'game': GAME, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'roles': dict(banks=(13, 14, 15), body=BODY, inside=INSIDE, outline=OUTLINE),        # not-address: banks from LIB_PAGE on
            'note': 'key = KIND:picture (hex):line,byte of the picture (its margin included); eight values 1-15, 0 = the default'}
scenery_map = scenerypaint.ula_map


def map_key(k):
    kind, n, at = k.split(':')
    y, b = at.split(',')
    return kind, int(n, 16), int(y), int(b)


def colour_map():
    from . import coloursheet, recolour as rc
    p = rc.build_colours_path(COLOURS)
    p = p if os.path.isabs(p) else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), p)
    return {map_key(k) if isinstance(k, str) else k: v for k, v in coloursheet.load(p).items()}


def colour_identity(peek):
    """The colour map's keys and the game bytes they follow: the figures' cell lists."""
    d = hashlib.md5()
    for ns in KINDS.values():
        for n in ns:
            for x, y, b in cells(peek, n):
                d.update(b'%d,%d,%d' % (n, x, y) + b)
    return {'schema': 1, 'game': GAME, 'engine': GAME, 'keys': GAME + '-1: KIND:picture:line,byte', 'inputs': d.hexdigest(), 'geometry': None}


def _build_of(nex, cmap=None):
    from .recolour import banks
    have = banks(nex)
    ram, p = have[5] + have[2] + have[0], Patch(cmap=cmap)
    code = slice(ROM_ORG - PAGE, p.regblock - PAGE)      # behind it the start-up keeps its own bytes
    if have.get(ALT_PAGE // 2, b'')[code] != p.page[code] or any(b not in have for b in RECOLOUR['roles']['banks']):
        raise ValueError('not a Wheelie sprite build of this version')
    p.set_art(lambda a: ram[a - RAM])
    return p


def recolour(nex, cmap):
    """This engine's sprite .nex + a colour map -> (new .nex, info): the patterns made again; anything else is refused."""
    from .recolour import splice
    p = _build_of(nex, {map_key(k) if isinstance(k, str) else k: v for k, v in cmap.items()})
    out, changed = splice(nex, {b: p.pages[2 * b] + p.pages[2 * b + 1] for b in RECOLOUR['roles']['banks']})
    return out, {'banks changed': changed, 'map entries': len(cmap)}


def paint_figures(nex):
    """The pictures of a build as their patterns (figpaint): KIND:picture."""
    return _build_of(nex).art.at


def build(z80, out, name, say=print):
    """The plain and the sprite build with their boot checks. -> (ok, patch applied)"""
    from . import z80tonex as zt
    good, patch = True, Patch(cmap=colour_map())
    plain = tailplace.PlainAltrom(keep_printer_buffer=True)
    plain.uses_printer_buffer = True                    # as Patch: the snapshot's printer buffer is live
    for label, tail, p in (('Plain', '', plain), ('Sprites', '_sprites', patch)):
        path = os.path.join(out, name + tail + '.nex')
        zt.convert(z80, path, None, True, quiet=True, patch=p)
        bad = [b for nexload in (False, True) for b in tailplace.boot_check(path, z80, copy.deepcopy(p), nexload=nexload)]
        with open(path, 'rb') as f:
            md5 = hashlib.md5(f.read()).hexdigest()
        say(tailplace.line(p.info))
        say('%-10s: %s  %s  boot %s' % (label, os.path.basename(path), md5, 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
        good = good and not bad
    good = startpics.told(path, patch, say) and good
    return good, patch


# ---- the verifier: what the screen must show, from the walker's own cells -----------------------------------------------------
def listed(mem):
    """The list's entries, first to last: (lines 0, 2, 4, 6, colour, colour address)."""
    end = mem[LIST_END] | mem[LIST_END + 1] << 8
    n = mem[COUNT]
    return [(bytes(mem[p:p + 4]), mem[p + 4], mem[p + 5] | mem[p + 6] << 8) for p in range(end - ENTRY * n, end, ENTRY)]


def dots_at(cell):
    """Colour cell address -> its first dot line's address."""
    off = cell - hwaddr.ATTR
    return hwaddr.SCREEN | (off >> 8) << 11 | off & 0xFF


def bare(mem):
    """The screen without this pass's figures: the list taken back as the original's erase does."""
    s = bytearray(mem[RAM:SCREEN_END])
    for lines, colour, cell in reversed(listed(mem)):
        s[cell - RAM] = colour
        q = dots_at(cell) - RAM
        for i in range(8):
            s[q + 256 * i] = 0 if i & 1 else lines[i // 2]                              # not-address: a dot line
    return bytes(s)


class Figures:
    """The figures of the pass in work, and those on show since the last one ended."""
    looks = {}

    def __init__(self):
        self.now, self.show = [], []

    def copy(self):
        f = Figures()
        f.now, f.show = list(self.now), list(self.show)
        return f

    def draw(self, mem, n, colour, row, col):
        parts = cells(mem.__getitem__, n)
        key = n & ~HALF, tuple(parts)
        if key not in self.looks:
            self.looks[key] = picture(parts)
        x, y, img = self.looks[key]
        if not mem[COUNT]:
            self.now = []
        kind = KIND_OF.get(n & ~HALF)
        self.now.append((8 * signed(col) + x, 8 * signed(row) + y - (4 if n & HALF else 0), img, 16 * ROWS_OF.index(kind) if kind else 240))
        return kind

    def layer(self, figs):
        """The dots of the figures, later ones in front: the play area alone."""
        np = _np()
        img = np.zeros((VIEW_H + 256, 256 + 256), np.uint8)                             # not-address: room round the play area
        for x, y, p, row in figs:
            if -128 < y < VIEW_H and -128 < x < 256:                                    # not-address: near enough to be seen
                box = img[y + 128:y + 128 + p.shape[0], x + 128:x + 128 + p.shape[1]]   # not-address: that room
                q = p[:box.shape[0], :box.shape[1]]
                box[q > 0] = row + q[q > 0]
        return img[128:128 + VIEW_H, 128:384]                                           # not-address: that room


def shown(nx):
    """The machine's sprite layer in the play area, the same way."""
    np = _np()
    img = np.zeros((288, 560), np.uint8)                # not-address: dots, nine bits of x and room
    for a in nx.attrs:
        if not a[3] & 0x80:
            continue
        p = (a[3] & 63) * 2 + (a[4] >> 6 & 1)
        raw = np.frombuffer(bytes(nx.pattern[p * 128:p * 128 + 128]), np.uint8).reshape(16, 8)
        d = np.stack([raw >> 4, raw & 15], 2).reshape(16, 16)
        x, y = a[0] | (a[2] & 1) << 8, a[1] | (a[4] & 1) << 8
        if y >= 272:                                    # not-address: below everything
            continue
        box = img[y:y + 16, x:x + 16]
        box[d > 0] = (a[2] & 0xF0) + d[d > 0]
    return img[32:32 + VIEW_H, 32:288]


class Next(hooklib.NextModel):
    """hooklib's Next with slot 4."""

    def __init__(self, sim, patch, **k):
        self.store, self.slot = {p: bytearray(b) for p, b in patch.pages.items()}, GAME_PAGE
        hooklib.NextModel.__init__(self, sim, **k)
        self.write_port(None, hwaddr.PORT_NEXT_REG_SELECT, 7)      # as the start-up and every hook leave it
        both = b''.join(patch.pages[LIB_PAGE + i] for i in (0, 1))
        self.pattern[:len(both)] = both                            # as the start-up left them

    def nextreg(self, reg, v):
        hooklib.NextModel.nextreg(self, reg, v)
        if reg == 0x54 and v != self.slot:                         # not-address: NextReg of slot 4
            mem = self.sim.memory
            self.store[self.slot] = bytearray(mem[SLOT4:SLOT4 + PAGE])
            mem[SLOT4:SLOT4 + PAGE] = self.store[v]
            self.slot = v


def quick_run(mem, R, start, stop):
    """Plain Z80 code on SkoolKit's compiled simulator -> (memory, registers)"""
    from skoolkit import CSimulator
    s = CSimulator(bytearray(mem))
    for i in range(len(R)):
        s.registers[i] = R[i]
    s.run(start, stop)
    return s.memory, list(s.registers)


NAMES = {WALK: 'figure draws', ERASE: 'erases', CLEAR: 'screen clears'}
NAMES.update({a: 'pass draws' for a in DRAWS})
NAMES.update({a: 'pass ends' for a in DONE})
NAMES.update({a: 'figures off' for a in OUTS})
WATCH = tuple(NAMES)


class Checker:
    """Original and build from one state at every patched place, over any source of states: a recording or made-up ones."""

    def __init__(self, patch, collect=0, speed=0):
        from .build import rom48
        from .sk import _rw_simulator
        if patch.art is None:
            raise ValueError('the patch has no pictures yet: apply() it to the snapshot first')
        self.patch, self.speed = patch, speed
        self.rom, self.rom_p = bytes(rom48()), bytes(rom48())[:PAGE] + patch.page
        self.sim = _rw_simulator()(bytearray(0x10000), {}, config={'int_active': 0})       # not-address: 64K
        self.sim.memory[:RAM] = self.rom_p
        self.nx = Next(self.sim, patch, speed=speed, fast=FAST)
        self.fig = Figures()
        self.c, self.ex = collections.Counter(), collections.defaultdict(list)
        self.states, self.collect, self.kept, self.frame = [], collect, collections.Counter(), 0
        self.seen = spritecheck.Passes()

    def fail(self, k, info=()):
        self.c[k + '!'] += 1
        if len(self.ex[k]) < 5:
            self.ex[k].append((self.frame,) + tuple(info))

    def frame_end(self, _sim=None):
        self.frame += 1

    def on_pc(self, pc, sim):
        if pc in NAMES:
            self.step(pc, list(sim.registers), bytes(sim.memory[0:0x10000]))               # not-address: 64K

    def patched(self, pc, R, mem, scr, stop, sp):
        """-> error or None; the machine is left as the patched code leaves it."""
        sim = self.sim
        m, r, ops = sim.memory, sim.registers, sim.opcodes
        m[RAM:] = mem[RAM:]
        m[RAM:SCREEN_END] = scr
        for a, _old, new in self.patch.sites:
            m[a:a + len(new)] = new
        r[:] = R
        r[RPC], low = pc, R[RSP]
        for _ in range(100000):                 # not-address: instruction budget
            if r[RPC] == stop and r[RSP] == sp:
                self.depth = R[RSP] - low
                return None
            ops[m[r[RPC]]]()
            low = min(low, r[RSP]) if r[RSP] > RAM else low
        return 'the patched code did not come back'

    def step(self, pc, R, mem):
        """-> the original's memory behind the place"""
        c, nx, name = self.c, self.nx, NAMES[pc]
        c[name] += 1
        sp = R[RSP]
        ret = mem[sp] | mem[sp + 1 & 0xFFFF] << 8                                       # not-address: 64K
        kind = None
        if pc == WALK:
            n, colour = R[0], R[3]
            kind = KIND_OF.get(n & ~HALF)
        key = pc, kind, bool(mem[COUNT]), pc == WALK and bool(R[0] & HALF)
        if self.collect and self.kept[key] < self.collect:
            self.kept[key] += 1
            self.states.append((pc, list(R), mem, key, nx_state(nx), self.fig.copy()))
        scr = bare(mem)
        start_pc, stop, end_sp, start_R, before = pc, ret, (sp + 2) & 0xFFFF, R, mem
        if pc in DONE:                          # the original does nothing here; the build comes back through h_com
            om, oR = mem, R
            start_R = list(R)
            start_R[RSP] = sp - 2
            before = bytearray(mem)
            before[sp - 2], before[sp - 1] = pc & 255, pc >> 8
            start_pc, stop, end_sp = self.patch.syms['h_com'], pc, sp
        elif pc in DRAWS:                       # up to the game's own routine
            stop, end_sp = DRAWS[pc][2], sp - 2
            om, oR = quick_run(mem, R, pc, stop)
            end_sp = sp - 4                     # h_com lies between the routine and its caller
        elif pc in OUTS:
            stop, end_sp = pc + 3, sp
            om, oR = quick_run(mem, R, pc, stop)
        elif pc == CLEAR:
            stop, end_sp = pc + 3, sp
            om, oR = quick_run(mem, R, pc, stop)
        else:
            om, oR = quick_run(mem, R, pc, stop)
        clock, start = nx.nr[7] & 3, nx.now()
        nx.real, nx.t_last = start, start_R[RT]
        page = SPAGE if pc == WALK else GAME_PAGE
        try:
            bad = self.patched(start_pc, start_R, before, scr, stop, end_sp)
        except Exception as e:                  # a broken hook running away (a negative control)
            bad = 'the patched code crashed: %s' % str(e)[:80]
        if bad:
            self.fail('%s: did not return' % name, (bad,))
            nx.nextreg(0x54, GAME_PAGE)         # not-address: NextReg of slot 4
            return bytes(om[0:0x10000])         # not-address: 64K
        took, had = nx.now() - start, oR[RT] - R[RT]
        m, r = self.sim.memory, self.sim.registers
        c['T original'] += had
        c['T build'] += took
        c['T added by ' + name] += took - had
        diff = [(i, oR[i], r[i]) for i in CMP if oR[i] != r[i] and i != RSP]
        if diff:
            self.fail('%s: registers' % name, diff[:4])
        if nx.nr.get(7, 0) & 3 != clock:
            self.fail('%s: speed not put back' % name, (clock, nx.nr.get(7, 0)))
        if nx.slot != GAME_PAGE or nx.sel != 7:
            self.fail('%s: a page or the NextReg selection left' % name, (nx.slot, nx.sel, page))
            nx.nextreg(0x54, GAME_PAGE)         # not-address: NextReg of slot 4
        c['most stack bytes'] = max(c['most stack bytes'], self.depth)
        if self.depth > DEAD:
            self.fail('%s: stack' % name, (self.depth,))
        if bytes(m[:RAM]) != self.rom_p:
            self.fail('%s: the ROM image was written' % name)
            m[:RAM] = self.rom_p
        self.memory(name, om, m, sp, pc)
        want = bare(om) if pc != CLEAR else scr
        if bytes(m[RAM:SCREEN_END]) != want:
            self.fail('%s: the bare landscape' % name, (sum(a != b for a, b in zip(m[RAM:SCREEN_END], want)),))
        if pc == WALK:
            kind = self.fig.draw(mem, n, colour, R[4], R[5])                               # not-address: registers D, E
            if kind is None or GAME_COLOUR[kind] != colour:
                self.fail('a picture or colour that is no known figure', ('%02X' % n, '%02X' % colour))
            c['kind %s' % kind] += 1
            c['drawn over a figure'] += len({e[2] for e in listed(om)}) < om[COUNT]
        elif pc in DONE:
            self.fig.show = list(self.fig.now) if mem[COUNT] else []
        elif pc in OUTS or pc == CLEAR:
            self.fig.now, self.fig.show = [], []
        self.compare(name, pc in DONE and mem)
        return bytes(om[0:0x10000])             # not-address: 64K

    def memory(self, name, om, m, sp, pc):
        np = _np()
        a, b = np.frombuffer(bytes(om[0:0x10000]), np.uint8).copy(), np.frombuffer(bytes(m[0:0x10000]), np.uint8).copy()   # not-address: 64K
        for q, _old, new in self.patch.sites:
            b[q:q + len(new)] = a[q:q + len(new)]
        a[sp - STACK:sp] = b[sp - STACK:sp] = 0
        d = np.nonzero(a[SCREEN_END:] != b[SCREEN_END:])[0]
        if len(d):
            self.fail('%s: memory' % name, [hex(SCREEN_END + int(i)) for i in d[:4]])

    def compare(self, name, mem):
        np, c = _np(), self.c
        want, have = self.fig.layer(self.fig.show), shown(self.nx)
        bad = want != have
        on = sum(1 for a in self.nx.attrs if a[3] & 0x80)
        c['most sprites'], c['most figures'] = max(c['most sprites'], on), max(c['most figures'], len(self.fig.show))
        if bad.any():
            y, x = np.argwhere(bad)[0]
            less, more = bool(((want > 0) & (have == 0)).any()), bool(((want == 0) & (have > 0)).any())
            self.fail('a figure for a pass without its picture' if less else 'an old copy of a figure is left' if more else 'the sprites are not the figures',
                      (name, int(bad.sum()), 'first dot', int(x), int(y), int(want[y, x]), int(have[y, x])))
        if not mem:
            return
        c['passes compared'] += 1
        self.figures_seen(have)
        c['sprite dots compared'] += int((want > 0).sum())
        lit, area = np.zeros((VIEW_H, 256), bool), np.frombuffer(bytes(mem[RAM:SCREEN_END]), np.uint8)
        for cell in {e[2] for e in listed(mem)}:                    # the cells the original's figures stand in, as its screen shows them
            q, off = dots_at(cell) - RAM, cell - hwaddr.ATTR
            y, x = off // 32 * 8, off % 32 * 8
            lit[y:y + 8, x:x + 8] = np.unpackbits(area[q:q + 2048:256]).reshape(8, 8) > 0
        grid = lambda q: int(q.reshape(16, 8, 32, 8).any((1, 3)).sum())                    # not-address: cells of the play area
        c['cells checked'] += len({e[2] for e in listed(mem)})
        c['cells with a figure, original'] += grid(lit)
        c['cells with an uncovered figure'] += grid(lit & (have == 0))
        if (lit & (have == 0)).any():
            self.fail('a figure for a pass without its picture', (name, 'dots of the original not covered', int((lit & (have == 0)).sum())))

    def figures_seen(self, have):
        """The original's figures on show (those with a dot nothing later covers) and those whose own dots the sprites hold."""
        np = _np()
        want = self.fig.layer(self.fig.show)
        owner = self.fig.layer([(x, y, (p > 0).view(np.uint8), i) for i, (x, y, p, _row) in enumerate(self.fig.show)])
        on = [i for i in range(len(self.fig.show)) if (owner == i + 1).any()]
        self.seen.add(self.frame, on, [i for i in on if (have[owner == i + 1] == want[owner == i + 1]).all()])

    def result(self):
        self.c['frames'] = self.frame
        return self.c, dict(self.ex)


def nx_state(nx):
    return ({SPAGE: bytes(nx.store[SPAGE])}, [list(a) for a in nx.attrs], bytes(nx.pattern), dict(nx.nr))


def nx_load(nx, st):
    store, attrs, pat, nr = st
    for p, b in store.items():
        nx.store[p] = bytearray(b)
    for i, a in enumerate(attrs):
        nx.attrs[i][:] = a
    nx.pattern[:] = pat
    nx.nr.update(nr)


def verify(patch, rzx_path, stop=None, collect=0, progress=None, seen=None):
    """Replay the original -> (Counter, examples[, states]); failures end in '!'."""
    from . import rzx as RZ
    chk = Checker(patch, collect)
    chk.seen = chk.seen if seen is None else seen

    def frame_end(sim):
        chk.frame_end(sim)
        if progress and not chk.frame % 2000:           # not-address: frames between progress lines
            progress(chk.frame, chk.c)
    n, err = RZ.trace(rzx_path, WATCH, chk.on_pc, stop=stop, on_frame_end=frame_end)
    chk.frame = n
    if err:
        chk.fail('replay stopped', (err,))
    if not chk.c['sprite dots compared']:
        chk.fail('no figure shown: nothing verified')
    c, ex = chk.result()
    return (c, ex, chk.states) if collect else (c, ex)


def hook_times(checker):
    """The patched places' total 3.5 MHz T: (the original's, the build's), waits included."""
    return checker.c['T original'], checker.c['T build']


# ---- unit cases and broken builds ----------------------------------------------------------------------------------------
UNIT_EX = {}


def unit_tests(patch, states, enough=None):
    """Every kept state again at four speeds, and made-up passes: every picture at a full and a half cell, at the edges of the play
    area, figures over one another (the bike's hit), a full pass, 260 passes on end, turns, clears. -> Counter, failures end in '!'."""
    UNIT_EX.clear()
    total = collections.Counter()
    full = lambda: enough and sum(v for k, v in total.items() if k.endswith('!')) >= enough

    def book(chk):
        total['unit cases'] += 1
        for k, v in chk.c.items():
            if k.endswith('!'):
                total[k] += v
                UNIT_EX.setdefault(k, chk.ex[k[:-1]][:1])
    for pc, R, mem, _k, st, fig in states:
        for speed in (0, 1, 2, 3):              # not-address: CPU speeds
            if full():
                return total
            chk = Checker(patch, speed=speed)
            nx_load(chk.nx, st)
            chk.nx.nr[7] = speed
            chk.fig = fig.copy()
            chk.step(pc, R, mem)
            book(chk)
    first = next((s for s in states if s[0] == WALK and s[3][1] == 'rider' and not s[2][COUNT]), None)
    end = next((s for s in states if s[0] in DONE), None)
    if not first or not end:
        return total
    base, Rw = first[2], first[1]

    def passes(chk, mem, figs, then=None):
        """One pass: the figures (picture, row, column) drawn, the sprites changed, the list emptied."""
        for n, row, col in figs:
            R = list(Rw)
            R[0], R[3], R[4], R[5] = n, GAME_COLOUR[KIND_OF[n & ~HALF]], row & 255, col & 255            # not-address: registers A, C, D, E
            mem = chk.step(WALK, R, mem)
        R = list(end[1])
        mem = chk.step(end[0], R, mem)
        R = list(Rw)
        if then in OUTS:
            R[RSP] = end[1][RSP]
        elif then == CLEAR:
            mem = bytearray(chk.step(CLEAR, R, mem))
            start = (mem[LIST_END] | mem[LIST_END + 1] << 8) - ENTRY * mem[COUNT]
            mem[COUNT], mem[LIST_END], mem[LIST_END + 1] = 0, start & 255, start >> 8                 # a new game empties the list itself
            mem[RAM:SCREEN_END] = bytes(SCREEN_END - RAM)
            return bytes(mem)
        return chk.step(then or ERASE, R, mem)
    every = [n for ns in KINDS.values() for n in ns]
    cases = [[([(a, 6 + k, 14 + k)], None) for k, a in enumerate(heights(base.__getitem__, n))] for n in every]
    cases += [[([(n, y, x)], None)] for n in (0x08, 0x48, 0x1D, 0x5D, 0x00, 0x97, 0xD3) for y, x in ((-1, 5), (0, 0), (15, 9), (14, 31), (3, -2), (6, 32))]
    cases += [[([(n | HALF, y, x)], None)] for n in (0x08, 0x4B) for y, x in ((0, 5), (1, 0), (15, 9), (16, 20))]
    cases.append([([(0x08, 8, 13), (0x97, 9, 14), (0x9B, 9, 13)], None), ([(0x08, 8, 13)], None), ([], None)])
    crowd = [(0x5D, 4, 18), (0x97, 2, 3), (0xD7, 3, 5), (0x8F, 4, 26), (0xCF, 9, 26), (0x93, 11, 2), (0xD3, 11, 6), (0x9B, 12, 9), (0xDB, 1, 12), (0x00, 5, 9)]
    cases.append([(crowd, None), (crowd[2:], None), (crowd[:1], None), ([], None)])
    cases += [[([(0x08, 8, 13), (0x93, 8, 20)], pc), ([(0x48, 8, 18)], None)] for pc in (*OUTS, CLEAR)]
    cases.append([([(0x04 + i % 9, 6, 10 + i % 3), (0x97, 6 + i % 2, 12)], None) for i in range(260)])     # not-address: more than 256 passes
    for steps in cases:
        if full():
            break
        chk, mem = Checker(patch), base
        for figs, then in steps:
            mem = passes(chk, mem, figs, then)
        book(chk)
    return total


NOP3 = bytes(3)
NEGATIVES = (('28 MHz left on', dict(poke={'neg_walk_speed': b'\xf1' + NOP3})),
             ('28 MHz left on at a pass\'s end', dict(poke={'neg_speed': b'\xf1' + NOP3})),
             ('the list keeps the copy\'s addresses', dict(poke={'neg_list': b'\xd6\0'})),
             ('a cell brought in again over a figure', dict(poke={'neg_stamp': b'\xf6\1'})),
             ('half cells left out', dict(poke={'neg_half': b'\x11\0\0'})),
             ('sprites never switched on', dict(poke={'neg_show': b'\xe6\x3f'})),
             ('a bike picture taken for loaded', dict(poke={'neg_holds': b'\x18'})),
             ('sprites of a pass not sent', dict(poke={'neg_attr': b'\0\0'})),
             ('old sprites left on', dict(poke={'neg_hide': b'\xc9'})),
             ('sprites stay at a turn or a clear', dict(poke={'neg_off': NOP3})),
             ('the bike\'s own passes not shown', dict(unhook=('local.pass.scroll', 'local.pass.still'))),
             ('the walker still draws on the screen', dict(unhook=('plotter.entry',))))


def applied(patch, z80):
    from . import z80tonex as zt
    patch.apply(zt.Z80Snapshot(z80))
    return patch


def negative_patches(z80):
    return [(n, applied(Patch(**k), z80)) for n, k in NEGATIVES]


# ---- auto ------------------------------------------------------------------------------------------------------------------
VIS_METHOD = 'at the end of every pass: the cells the original lists as covered, lit on its screen, and those where a lit dot has no sprite dot'
PACE = (960, 1040)              # per mille of the original's time over all patched places


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : %s (the walker draws on a copy, the screen keeps the bare landscape; every figure as ready-made sprites)' % GAME)
    ok, _p = build(z80, out, name, say)
    patch = applied(Patch(cmap=colour_map()), z80)
    say('Pictures  : %d; %d patterns stay in sprite memory, the rider\'s come in as he needs them' % (len(patch.art.at), patch.art.fixed))
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        json.dump({'default': name + '_sprites.nex', 'plain': name + '.nex'}, f, indent=1)
    quick, seen = getattr(a, 'quick', None), spritecheck.Passes()
    for i, r in enumerate(list(a.rzx or [])):
        c, ex, states = verify(patch, r, stop=quick, collect=3, seen=seen)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        frames = max(1, c['frames']) * 69888            # not-address: T a frame
        pace = 1000 * frames / (frames + c['T build'] - c['T original'])
        if not PACE[0] <= pace <= PACE[1]:
            fails['not the original\'s time (%d per mille)' % pace] = 1
        u = unit_tests(patch, states)
        if u['unit cases'] < 150:                       # not-address: fewer: the kept states were missing
            fails['unit cases not run'] = 1
        fails.update({k: v for k, v in u.items() if k.endswith('!')})
        say('Unit      : %d cases -> %s' % (u['unit cases'], 'PASS' if not any(k.endswith('!') for k in u) else 'FAIL %s' % dict(u)))
        count = lambda k: c[k + '!']
        say('Verify    : %s  %d frames; %s; %d drawn over another figure; %d sprite dots; most sprites %d, most figures %d; figures for a pass '
            'without their picture: %d; old copies left: %d -> %s' % (
                os.path.basename(str(r)), c['frames'], ', '.join('%d %s' % (c[n], n) for n in sorted(set(NAMES.values()))), c['drawn over a figure'],
                c['sprite dots compared'], c['most sprites'], c['most figures'], count('a figure for a pass without its picture'),
                count('an old copy of a figure is left'), 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        say('            pace %.4f of the original; added T a call: %s' % (pace / 1000, ', '.join(
            '%s %d' % (n, c['T added by ' + n] / max(1, c[n])) for n in sorted(set(NAMES.values())))))
        for k, v in list(ex.items()) + list(UNIT_EX.items()):
            say('            %s: %s' % (k, str(v)[:220]))
        if not i:
            outcomes = {}
            for n, p in negative_patches(z80):
                bad = sorted(k for k in unit_tests(p, states, enough=3) if k.endswith('!'))
                outcomes[n] = bool(bad)
                say('Negative  : %s -> %s' % (n, 'caught (%s)' % bad[0][:-1] if bad else 'MISSED'))
            runchecks.negatives(runchecks.RUN, outcomes)
            say('Negative  : %d of %d caught' % (sum(outcomes.values()), len(outcomes)))
            ok = ok and all(outcomes.values())
            vis = [c[k] for k in ('cells checked', 'cells with an uncovered figure', 'cells with a figure, original')]
            ok = visiblecheck.report(runchecks.RUN, VIS_METHOD, *vis).get('status') != 'fail' and ok
            say('Visible   : cells a figure stands in %d; with a figure dot no sprite covers %d; original %d' % tuple(vis))
        ok = ok and not fails
    if a.rzx:
        say('Sprites   : %s' % spritecheck.report(runchecks.RUN, seen))
        ok = ok and runchecks.RUN[-1]['status'] != 'fail'
    if not a.rzx:
        say('Verify    : no recording: build only (a rebuild; the verify recipe replays the recording)')
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
