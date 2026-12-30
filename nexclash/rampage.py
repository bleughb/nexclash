"""Rampage (Activision 1987, 48K): monsters, people, vehicles, helicopters and shots as hardware sprites over the game's own screen.
Facts and design: games/rampage.md; hooks: asm/rampage_hooks.asm; the game's places: docs/sites/rampage.json (no game address stands
in this module). Verify: nexclash/rampage_check.py.

The game draws its figures into a back buffer and copies it to the screen. The build turns the plotter's stores into loads (the same
time), so the buffer holds the scenery alone; the hooks note what is drawn, and the copy puts the noted figures up as sprites.
The pictures are made at start-up from the player's own copy (startpics.Recipe): 1 body, 2 the artist's lines inside a figure (a dark
shade of the body), 3 his lines round it (black), 4-15 free for painting. A monster is up to three pictures: its outline goes round
all of them, so each such group is a figure of its own (profile: groups); patterns that come out alike are kept once.
"""
import hashlib
import json
import os

from . import enginekit, hooklib, hwaddr, scenerypaint, sitetable, startpics, tailplace

GAME = 'rampage'
T = sitetable.load(GAME)
S = T.site
RAM = hwaddr.BANK_SIZE
PAGE = 0x2000                   # not-address: a Next memory page
ALT_PAGE, HOOK_PAGE, LIST_PAGE, PLANE_PAGE, PAT_PAGE = 24, 26, 27, 28, 32       # not-address: alt ROM image 1; as in the asm
ROM_END = 0x3D00                # not-address: end of the 48K ROM's free bytes
PAT = 128                       # not-address: bytes of a 16 x 16 4-bit pattern

PLOT, FLIP, RESTORE, STORY = S('local.plot.entry'), S('local.plot.flip'), S('local.buffer.restore'), S('local.buffer.story')
COPY, START = S('local.copy.entry'), S('local.program.start') + 1       # not-address: the instruction behind XOR A
TABLE, LIST = S('local.table'), S('local.scratch.list')
FIRST = LIST + 2                # not-address: the first entry of the list
EMPTY = 54                      # not-address: a cell of a picture with nothing in it
# place, entry, opcode, name
HOOKS = ((PLOT, 't_plot', 0xC3, 'figures'), (FLIP, 't_flip', 0xC3, 'turned figures'), (RESTORE, 't_restore', 0xC3, 'buffer restores'),
         (STORY, 't_story', 0xC3, 'pages of text'), (COPY, 't_copy', 0xC3, 'copies'), (START, 't_start', 0xCD, 'program starts'))
CMP = tuple(i for i in hooklib.CMP_R if i != 15)        # not-address: R: the game has no LD A,R (the verify counts one as a fault)

BODY, INSIDE, OUTLINE = 1, 2, 3
BAR = (5, 6, 7)                 # the energy bars' inks: a small figure in front of a bar is ink on ink, as in the original
KINDS = ('george', 'lizzie', 'ralph', 'person', 'soldier', 'vehicle', 'effect', 'truss', 'heli', 'far_heli', 'shot')
RED, GREEN, WHITE, YELLOW, BWHITE, BLACK = 0xA0, 0x14, 0xB6, 0xB4, 0xFF, 0      # not-address: the Spectrum's colours as the Next's bytes
COLOUR = dict(george=RED, lizzie=GREEN, ralph=WHITE, person=YELLOW, soldier=BWHITE, vehicle=YELLOW, effect=YELLOW, truss=WHITE,
              heli=WHITE, far_heli=BLACK, shot=YELLOW)
SHADE = {RED: 0x40, GREEN: 0x08, WHITE: 0x49, YELLOW: 0x48, BWHITE: 0x6D, BLACK: 0}      # not-address: a dark shade of each
FREE = (0x03, 0xE0, 0x1C, 0xFF, 0xA0, 0x14, 0xB6, 0xB4, 0xFC, 0x1F, 0xE3, 0x16)          # not-address: entries 4-15; 5-7 the bars' inks
PLAIN_KINDS = ('effect', 'far_heli')            # all paper is body, all ink a black line, no outline worked out
BAR_KINDS = ('far_heli', 'shot')


def _np():
    import numpy
    return numpy


def load_profile():
    return enginekit.load_profile(GAME)


def is_rampage(snap):
    return T.accepts(snap)


# ---- the pictures ----------------------------------------------------------------------------------------------------------

def entry(get, n):
    """Picture n's line of the game's table: cells wide, cells high, address"""
    a = TABLE + 4 * (n - 1)
    return get(a), get(a + 1), get(a + 2) | get(a + 3) << 8


def stream(get, a, cells):
    """[address of a cell's eight lines, or None]"""
    out = []
    for _ in range(cells):
        out.append(None if get(a) == EMPTY else a + 1)
        a += 1 if get(a) == EMPTY else 9        # not-address: a byte before the eight lines
    return out


def cells(get, n):
    """Picture n -> (wide, high, the drawing's cells, its mask's)"""
    w, h, a = entry(get, n)
    return w, h, stream(get, a, w * h), stream(get, entry(get, n + 1)[2], w * h)


def planes(get, n):
    """Picture n -> (body, ink) as dots: the body is what the mask clears or the drawing sets"""
    np = _np()
    w, h, data, mask = cells(get, n)
    ink, body = np.zeros((8 * h, 8 * w), bool), np.zeros((8 * h, 8 * w), bool)

    def eight(a):
        return np.unpackbits(np.array([[get(a + i)] for i in range(8)], np.uint8), axis=1).astype(bool)
    for c in range(w * h):
        z = slice(c // w * 8, c // w * 8 + 8), slice(c % w * 8, c % w * 8 + 8)
        if data[c] is not None:
            ink[z] = eight(data[c])
            body[z] = True
        if mask[c] is not None:
            body[z] = ~eight(mask[c])
    return body | ink, ink


def _near(a):
    np = _np()
    out = np.zeros_like(a)
    out[1:] |= a[:-1]
    out[:-1] |= a[1:]
    out[:, 1:] |= a[:, :-1]
    out[:, :-1] |= a[:, 1:]
    return out


def look(body, ink, plain=False):
    """The decided look of a whole figure (all its pictures laid together, a dot of room round it): the artist's own line is the outline. The
    paper beside that line at the figure's edge is not shown; an edge with no line gets one; lines inside are a dark shade"""
    np = _np()
    if plain:
        return np.where(ink, OUTLINE, np.where(body, BODY, 0)).astype(np.uint8)
    paper = body & ~ink
    rim = paper & _near(~body)
    gone = rim & _near(ink)
    line = (ink & _near(~body | gone)) | (rim & ~gone)
    return np.where(line, OUTLINE, np.where(ink, INSIDE, np.where(paper & ~gone, BODY, 0))).astype(np.uint8)


def figures(prof):
    """[(name, kind, [(picture, dx, dy)], inks of the bar cells or None)]: every picture alone, the groups for each monster, the small figures
    in front of the bars"""
    kind = {n: k for n, k in prof['pictures']}
    out = [('%s:%d' % (k, n), k, [(n, 0, 0)], None) for n, k in prof['pictures']]
    for m in range(3):                          # the three monsters' pictures stand 64 apart, in one order
        for first, *more in prof['groups']:
            ids = [(first + 64 * m, 0, 0)] + [(n + 64 * m, 8 * dx, 8 * dy) for n, dx, dy in more]      # not-address: monsters' pictures
            if all(i[0] in kind for i in ids):
                out.append(('%s:%s' % (KINDS[m], '+'.join(str(i[0]) for i in ids)), KINDS[m], ids, None))
    return out


def bar_of(col):
    """Which energy bar stands in a column: 1, 2, 3 or 0"""
    return next((i + 1 for i, a in enumerate((2, 12, 22)) if a <= col < a + 8), 0)


class Art:
    """Patterns, the lists' page and figpaint's figures, from the game's bytes. cmap: {(name, line, byte): 8 entries}"""

    def __init__(self, get, prof, cmap=None):
        np = _np()
        self.cmap = cmap or {}
        self.w, self.planes, self.cells = {}, {}, {}
        for n, _k in prof['pictures']:
            self.planes[n], self.cells[n] = planes(get, n), cells(get, n)
            self.w[n] = self.cells[n][0]
        self.patterns, self.key, self.owner, self.at, self.steps, self.boxes = [], {}, {}, {}, [], {}
        # the 1-bit planes, one behind the other: the groups are laid together from them
        self.plane_at, data = {}, bytearray()
        for n in self.planes:
            size = 2 * sum(p.size for p in self.planes[n]) // 16
            if len(data) % PAGE + size > PAGE:
                data += bytes(-len(data) % PAGE)
            self.plane_at[n] = len(data)
            for p in self.planes[n]:
                data += np.packbits(p, axis=1).tobytes()
        self.plane_data = bytes(data)
        figs = figures(prof)
        for name, kind, parts, _i in figs:
            self.figure(name, kind, parts)
        self.bars = {}
        for n, kind in prof['pictures']:
            if kind in BAR_KINDS:
                for m in (0, 1):
                    for col in range(-1, 32):
                        inks = [bar_of(col + c) for c in range(self.w[n])]
                        inks = tuple(inks[::-1] if m else inks)
                        name = '%s:%d' % (kind, n)
                        if any(inks):
                            name += '/' + ''.join('.RGW'[i] for i in inks)
                            if name not in self.at:
                                self.figure(name, kind, [(n, 0, 0)], inks)
                        self.bars[n, m, col] = name
        self.lists = self.table(prof, figs)

    def figure(self, name, kind, parts, inks=None):
        np = _np()
        shapes = [(dx, dy, *self.planes[n]) for n, dx, dy in parts]
        x0, y0 = (min(s[i] for s in shapes) // 16 * 16 - 1 for i in (0, 1))
        w = max(s[0] + s[2].shape[1] for s in shapes) - x0 + 1
        h = max(s[1] + s[2].shape[0] for s in shapes) - y0 + 1
        body, ink = np.zeros((h, w), bool), np.zeros((h, w), bool)
        for dx, dy, b, i in shapes:
            z = slice(dy - y0, dy - y0 + b.shape[0]), slice(dx - x0, dx - x0 + b.shape[1])
            body[z] |= b
            ink[z] = (ink[z] & ~b) | i
        pic = look(body, ink, kind in PLAIN_KINDS)
        for c, k in enumerate(inks or ()):
            if k:
                z = slice(None), slice(8 * c - x0, 8 * c - x0 + 8)
                pic[z] = np.where(body[z], BAR[k - 1], 0)
        own = pic.copy()
        for (nm, y, b), v in self.cmap.items():
            if nm == name:
                for i in range(8):
                    if y < h and 8 * b + i < w and pic[y, 8 * b + i] and v[i]:
                        own[y, 8 * b + i] = v[i]
        big, painted = (np.pad(p, ((0, 16), (0, 16))) for p in (pic, own))
        spots, new = [], []
        for y in range(1, h, 16):
            for x in range(1, w, 16):
                p, q = big[y:y + 16, x:x + 16], painted[y:y + 16, x:x + 16]
                if not p.any():
                    continue
                key, data = (kind, p.tobytes()), bytes((q[:, ::2] << 4 | q[:, 1::2]).ravel())
                if key not in self.key:
                    self.key[key] = len(self.patterns)
                    self.owner[key] = name
                    self.patterns.append(data)
                    new.append((x, y))
                elif self.patterns[self.key[key]] != data and (p != q).any():
                    raise ValueError('%s: a part of it is the same pattern as in %s: paint it there' % (name, self.owner[key]))
                spots.append((x + x0, y + y0, self.key[key]))
        self.at[name], self.boxes[name] = ('at', spots), own
        self.steps.append((name, kind, [(n, dx - x0, dy - y0) for n, dx, dy in parts], inks, x0, w, h, new))

    def table(self, prof, figs):
        """The page the hooks read (asm: LISTS)"""
        base = self.base = 0xC000               # not-address: slot 6
        out = bytearray(512)                    # not-address: a word a picture number
        at = {}

        def lists(name):
            if name not in at:
                at[name] = base + len(out)
                spots = self.at[name][1]
                out.append(len(spots))
                for x, y, k in spots:
                    out.extend(bytes([x & 255, y & 255]) + k.to_bytes(2, 'little'))
            return at[name].to_bytes(2, 'little')
        groups = {}
        for name, _k, parts, _i in figs:
            if len(parts) > 1:
                groups.setdefault(parts[0][0], []).append((name, parts))
                lists(name)
        for n, kind in prof['pictures']:
            bar = group = 0
            if kind in BAR_KINDS:
                words = b''.join(lists(self.bars[n, m, col]) for m in (0, 1) for col in range(-1, 32))
                bar = base + len(out)
                out += words
            if n in groups:
                group = base + len(out)
                out.append(len(groups[n]))
                for name, parts in sorted(groups[n], key=lambda g: -len(g[1])):
                    row = bytes([len(parts) - 1]) + lists(name)
                    for p, dx, dy in parts[1:]:
                        row += bytes([p, dy // 8 & 255, dx // 8 & 255, self.w[n] - self.w[p] - dx // 8 & 255])
                    out += row.ljust(11, b'\0')         # not-address: two pictures more at most
            out[2 * n:2 * n + 2] = (base + len(out)).to_bytes(2, 'little')
            out += bytes([KINDS.index(kind) << 4, 8 * self.w[n] - 16 & 255]) + bar.to_bytes(2, 'little') + group.to_bytes(2, 'little')
            spots = self.at['%s:%d' % (kind, n)][1]
            out.append(len(spots))
            for x, y, k in spots:
                out.extend(bytes([x & 255, y & 255]) + k.to_bytes(2, 'little'))
        if len(out) > PAGE:
            raise ValueError('the lists do not fit: %d bytes' % len(out))
        return bytes(out)


def recipe(art, outline=True):
    """The same planes and patterns as steps for the start-up (startpics.py)"""
    r = startpics.Recipe()
    ink, body = 1, 2
    for n, (w, h, data, mask) in art.cells.items():
        r.mark()
        r.size(8 * w, 8 * h)
        for bit, have, invert in ((ink, data, False), (body, mask, True)):
            ats = [(a, c % w * 8, c // w * 8, 0xFF) for c, a in enumerate(have) if a is not None]
            if ats:
                r.read(bit, ats[0][0], 1, 8, x=ats[0][1], y=ats[0][2], invert=invert, again=ats[1:])
        for c in range(w * h):
            if data[c] is not None and mask[c] is None:
                r.box(c % w * 8, c // w * 8, 8, 8, body)
        r.piece('body', lambda q: q.map({ink: ink | body}))
        at, size = art.plane_at[n], w * 8 * h
        for bit, off in ((body, at), (ink, at + size)):
            r.pack(bit, PLANE_PAGE // 2 + off // RAM, off % RAM, w, 8 * h)
    r.dest(PAT_PAGE // 2)

    def dressed(q):                             # 1 paper, 2 ink, 4 nothing
        q.near(4, 6, 8)                         # paper at the edge
        q.near(2, 6, 16)                        # paper beside a line
        q.map({9: 32, 17: 1, 25: 4, 2: 2, 1: 1, 4: 4})          # an edge with no line, inside, not shown
        q.near(4, 0xFF & ~2, 64)                # not-address: a line at the edge
        q.map({1: BODY, 2: INSIDE, 32: OUTLINE if outline else 0, 66: OUTLINE if outline else 0}, 0)
    for name, kind, parts, inks, x0, w, h, new in art.steps:
        if not new:
            continue
        r.mark()
        r.size(w, h)
        for i, (n, x, y) in enumerate(parts):
            cw, ch = art.cells[n][:2]
            for k in (0, 1):
                off = art.plane_at[n] + k * cw * 8 * ch
                r.read(1 << 2 * i + k, (PLANE_PAGE // 2 + off // RAM, off % RAM), cw, 8 * ch, x=x, y=y)
        # the last picture that covers a dot says what it is
        table = {}
        for v in range(1, 4 ** len(parts)):
            top = max(i for i in range(len(parts)) if v >> 2 * i & 3)
            table[v] = 2 if v >> 2 * top & 2 else 1
        table[0] = 4
        if inks:
            table = {0: 0, 1: 1, 2: 2, 3: 2}
        r.piece('laid %d%s' % (len(parts), ' bar' if inks else ''), lambda q, t=table: q.map(t))
        if inks:
            for c, k in enumerate(inks):
                r.box(8 * c - x0, 0, 8, h, 16 * (k + 1))
            plain = kind in PLAIN_KINDS
            if not plain and not all(inks):
                raise ValueError('a figure half in front of a bar whose outline is worked out: no steps for that')
            r.piece('bar', lambda q: q.map(dict([(17, BODY), (18, OUTLINE)] + [(16 * (k + 1) + v, BAR[k - 1]) for k in (1, 2, 3) for v in (1, 2)]), 0))
        elif kind in PLAIN_KINDS:
            r.piece('plain', lambda q: q.map({1: BODY, 2: OUTLINE}, 0))
        else:
            r.piece('dressed', dressed)
        painted = [(8 * b, y, v) for (nm, y, b), v in art.cmap.items() if nm == name and any(v)]
        if painted:
            r.paint(painted)
        r.cut(new)
    return r


def palette():
    out = bytearray()
    for k in KINDS:
        out += bytes((0, COLOUR[k], SHADE[COLOUR[k]], BLACK)) + bytes(FREE)
    return bytes(out.ljust(256, b'\0'))


class Patch:
    name = 'Rampage figures -> hardware sprites over the game\'s own screen (pictures made at start-up)'
    uses_printer_buffer = True          # the list of a pass lies there
    keep_printer_buffer = True
    hook_page_data = b''
    tail_addr = 0xC590                  # not-address: free bytes between the game's tables
    setup_call = 0xD000                 # not-address: the loader stub's own setup origin

    def __init__(self, prof=None, cmap=None, poke=None, unhook=()):
        """poke: {label or (label, offset) or 'palette': bytes} for a broken build; unhook: places left as the game's."""
        from .build import rom48
        self.prof, self.cmap, self.poke = prof or load_profile(), cmap, dict(poke or {})
        h = self.prof['hooks']
        self.syms = y = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code, self.code, setup = (bytearray.fromhex(h[k]) for k in ('rom', 'code', 'setup'))
        pal = bytearray(palette())
        for k, v in self.poke.items():
            if k == 'palette':
                for i, c in v.items():
                    pal[i] = c
                continue
            at = y[k] if isinstance(k, str) else y[k[0]] + k[1]
            part, org = (self.code, y['CODE_ORG']) if at >= y['CODE_ORG'] else (self.rom_code, y['ROM_ORG'])
            part[at - org:at - org + len(v)] = v
        self.rom_code, self.code = bytes(self.rom_code), bytes(self.code)
        regs = y['ROM_ORG'] + len(self.rom_code)
        self.slot1, self.altrom, self.sinclair_rom = (ALT_PAGE, regs), (y['ROM_ORG'], regs + 20), True
        rom = rom48()
        if regs + 20 > ROM_END or any(b != 0xFF for b in rom[y['ROM_ORG']:regs + 20]):
            raise ValueError('the hooks\' range is not free (0xFF) in the 48K ROM')
        page = bytearray(rom[PAGE:RAM])
        page[y['ROM_ORG'] - PAGE:regs - PAGE] = self.rom_code
        self.page = bytes(page)
        self.stub_extra = bytes(setup) + bytes(pal)
        self.sites = []
        for a, e, op, _n in HOOKS:
            if a not in unhook:
                was = {START: T.expected('local.program.start')[1:4]}.get(a) or T.expected(SITE_OF[a])[:3]
                self.sites.append((a, was, bytes([op]) + y[e].to_bytes(2, 'little')))
        for a in self.prof['stores']:
            if int(a, 16) not in unhook:
                self.sites.append((int(a, 16), b'\x02', b'\x0A'))        # LD (BC),A -> LD A,(BC)
        self.sites.append((LIST, bytes(2), FIRST.to_bytes(2, 'little')))         # the list's first free entry
        self.extra_banks, self.pages, self.art = {}, {}, None

    def set_art(self, ram):
        self.art = art = Art(lambda a: ram[a - RAM], self.prof, self.cmap)
        self.pages = {HOOK_PAGE: self.code.ljust(PAGE, b'\0'), LIST_PAGE: art.lists.ljust(PAGE, b'\0')}
        if len(art.patterns) > self.syms['SLOTKEY'] - self.syms['KEYSLOT']:
            raise ValueError('too many patterns: %d' % len(art.patterns))
        if len(art.plane_data) > PAGE * (PAT_PAGE - PLANE_PAGE):
            raise ValueError('the planes do not fit: %d bytes' % len(art.plane_data))
        for first, data in ((PLANE_PAGE, art.plane_data), (PAT_PAGE, b''.join(art.patterns))):
            for i in range(2 * -(-len(data) // RAM)):
                self.pages[first + i] = data[PAGE * i:PAGE * (i + 1)].ljust(PAGE, b'\0')
        self.start_pictures = recipe(art)
        self.extra_banks = {ALT_PAGE // 2: self.page + bytes(PAGE)}
        for p in range(HOOK_PAGE, max(self.pages) + 1, 2):
            self.extra_banks[p // 2] = self.pages.get(p, bytes(PAGE)) + self.pages.get(p + 1, bytes(PAGE))

    def apply(self, snap):
        if snap.is128:
            raise ValueError('Rampage patch expects a 48K snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        for s in T.check(_view(ram)):
            raise ValueError('not the Rampage program this was made from: site %s holds %s, expected %s' % (s[0], s[2], s[1]))
        for a, old, _new in self.sites:
            if a != LIST and bytes(ram[a - RAM:a - RAM + len(old)]) != bytes(old):
                raise ValueError('not the Rampage program this was made from: %04X' % a)
        self.set_art(ram)
        self.ram = bytes(ram)
        for a, _old, new in self.sites:
            ram[a - RAM:a - RAM + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:RAM]), bytes(ram[RAM:2 * RAM]), bytes(ram[2 * RAM:])


SITE_OF = {PLOT: 'local.plot.entry', FLIP: 'local.plot.flip', RESTORE: 'local.buffer.restore', STORY: 'local.buffer.story',
           COPY: 'local.copy.entry', START: 'local.program.start'}


def _view(ram):
    class View:
        machine = '48K'
        memory = bytes(RAM) + bytes(ram)
    return View


# ---- painting (docs/COLOURS.md, docs/ENGINE_CONTRACT.md) ---------------------------------------------------------------------

COLOURS = 'docs/profiles/rampage_colours.json'     # a painted colour map; none yet
OWN = 'its black lines are the picture itself: no outline is worked out'

RECOLOUR = {'game': GAME, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'roles': dict(banks=(16, 17, 18, 19), body=BODY, inside=INSIDE, outline=OUTLINE, bare={k: OWN for k in PLAIN_KINDS + ('shot',)}),
            'note': 'key = KIND:picture:line,byte of the figure\'s box (one dot of margin round it); eight values 1-15, 0 = the default; '
                    'a monster of several pictures is KIND:picture+picture'}
scenery_map = scenerypaint.ula_map


def map_key(k):
    kind, n, at = k.split(':')
    y, b = at.split(',')
    return kind + ':' + n, int(y), int(b)


def colour_map():
    from . import coloursheet, recolour as rc
    p = rc.build_colours_path(COLOURS)
    p = p if os.path.isabs(p) else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), p)
    return {map_key(k) if isinstance(k, str) else k: v for k, v in coloursheet.load(p).items()}


def colour_identity(peek):
    d = hashlib.md5()
    for n, kind in load_profile()['pictures']:
        body, ink = planes(peek, n)
        d.update(('%s:%d' % (kind, n)).encode() + body.tobytes() + ink.tobytes())
    return {'schema': 1, 'game': GAME, 'engine': GAME, 'keys': 'rampage-1: KIND:picture:line,byte', 'inputs': d.hexdigest(), 'geometry': None}


def _build_of(nex, cmap=None):
    from .recolour import banks
    have = banks(nex)
    ram, p = have[5] + have[2] + have[0], Patch(cmap=cmap)
    if have.get(HOOK_PAGE // 2, b'')[:64] != p.code[:64]:
        raise ValueError('not a Rampage sprite build of this version')
    p.set_art(ram)
    return p


def recolour(nex, cmap):
    from .recolour import banks
    p = _build_of(nex, {map_key(k) if isinstance(k, str) else k: v for k, v in cmap.items()})
    have = banks(nex)
    new = {b: p.extra_banks[b] for b in range(PLANE_PAGE // 2, max(p.extra_banks) + 1)}
    if any(len(have.get(b, b'')) != len(v) for b, v in new.items()):
        raise ValueError('not a Rampage sprite build of this version')
    out, changed = startpics.repaint(nex, p, new)
    return out, {'banks changed': changed, 'map entries': len(cmap)}


def paint_figures(nex):
    return _build_of(nex).art.at


def look_pictures(snapshot):
    """For the look check: [(name, ink, body, line, mask)] of every figure as sets of dots: the original's set dots, what the build
    fills, the artist's own lines round it, all the original's mask clears"""
    from skoolkit.snapshot import Snapshot
    ram = bytes(Snapshot.get(snapshot).ram())
    art, out = Art(lambda a: ram[a - RAM], load_profile()), []

    def dots(a):
        np = _np()
        return {(int(x), int(y)) for y, x in zip(*np.nonzero(a))}
    for name, _kind, parts, inks, _x0, w, h, _new in art.steps:
        np = _np()
        body, ink, pic = np.zeros((h, w), bool), np.zeros((h, w), bool), art.boxes[name]
        for n, x, y in parts:
            b, i = art.planes[n]
            z = slice(y, y + b.shape[0]), slice(x, x + b.shape[1])
            body[z] |= b
            ink[z] = (ink[z] & ~b) | i
        if not inks:
            out.append((name, dots(ink), dots((pic > 0) & (pic != OUTLINE)), dots(ink), dots(body)))
    return out


# ---- build -------------------------------------------------------------------------------------------------------------------

def build(z80, out, name, say=print):
    import copy
    from . import z80tonex as zt
    from .nextboot import check
    good, patch = True, None
    cmap = colour_map()
    for label, tail, patch in (('Plain', '', tailplace.PlainAltrom(keep_printer_buffer=True)), ('Sprites', '_sprites', Patch(cmap=cmap))):
        if label == 'Plain':
            patch.tail_addr = Patch.tail_addr
        path = os.path.join(out, name + tail + '.nex')
        conv = zt.convert(z80, path, None, True, quiet=True, patch=patch, keep_printer_buffer=True)
        at = (conv[1], conv[1] + len(conv[2]))
        bad = check(path, z80, copy.deepcopy(patch), at) + check(path, z80, copy.deepcopy(patch), at, nexload=True)
        with open(path, 'rb') as f:
            md5 = hashlib.md5(f.read()).hexdigest()
        say('%-10s: %s  %s  tail %04X  boot %s' % (label, os.path.basename(path), md5, conv[1], 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:300]))
        good = good and not bad
        if label == 'Sprites':
            same, told = startpics.line(path)
            say(told)
            good = good and same
    return good, patch


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """Replay the original -> (Counter, examples[, states]); failures end in '!'."""
    from . import rampage_check
    return rampage_check.verify(patch, rzx_path, stop, collect, progress)


def unit_tests(patch, states=(), enough=None):
    from . import rampage_check
    return rampage_check.unit_tests(patch, states, enough)


def hook_times(checker):
    """The patched places' total 3.5 MHz T: (the original's, the build's)."""
    return checker.c['T original'], checker.c['T build']


def auto(a, z80, name, out, say):
    from . import rampage_check
    return rampage_check.auto(a, z80, name, out, say)
