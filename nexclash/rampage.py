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

from . import enginekit, figoutline, hooklib, hwaddr, scenerypaint, sitetable, startauto, startpics, tailplace

GAME = 'rampage'
T = sitetable.load(GAME)
S = T.site
RAM = hwaddr.BANK_SIZE
PAGE = 0x2000                   # not-address: a Next memory page
ALT_PAGE, HOOK_PAGE, LIST_PAGE, PLANE_PAGE, PAT_PAGE = 24, 26, 27, 28, 32       # not-address: alt ROM image 1; as in the asm
ROM_END = 0x3D00                # not-address: end of the 48K ROM's free bytes
PAT = 128                       # not-address: bytes of a 16 x 16 4-bit pattern
FLAG_KEEP, FLAG_BARE = PAGE - 1, PAGE - 2       # not-address: two free bytes at the end of the hook's page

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
PLAIN_KINDS = ('effect', 'far_heli', 'shot')    # all paper is body, all ink a black line, no outline worked out (a shot is a dot and its light ring)
BAR_KINDS = ('far_heli', 'shot')
LEG_MENU = 'Original Ralph leg'          # the NXC option: the plain square beside his knee, as the original shows it
LEG_WHAT = 'the plain square beside one of Ralph\'s knees stays, as in the original; the default build leaves it out'
VARIANTS = ((False, True), (True, True), (False, False), (True, False))         # (flaw kept, outline) of the four builds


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


def flaws(prof):
    """{picture: its cells that are a drawing flaw of the original} (profile: flaws): left out unless the build keeps them"""
    return {int(n): tuple(c) for n, c in prof.get('flaws', {}).items()}


def planes(get, n, drop=()):
    """Picture n -> (body, ink) as dots: the body is what the mask clears or the drawing sets; drop: cells left out"""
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
    body |= ink
    for c in drop:
        z = slice(c // w * 8, c // w * 8 + 8), slice(c % w * 8, c % w * 8 + 8)
        body[z] = ink[z] = False
    return body, ink


def _near(a):
    np = _np()
    out = np.zeros_like(a)
    out[1:] |= a[:-1]
    out[:-1] |= a[1:]
    out[:, 1:] |= a[:, :-1]
    out[:, :-1] |= a[:, 1:]
    return out


def look(body, ink, plain=False, outline=True):
    """The decided look of a whole figure (all its pictures laid together, a dot of room round it): the artist's own line is the outline. The
    paper beside that line at the figure's edge is not shown; an edge with no line gets one (outline False: it stays body, the artist's
    own line stays); lines inside are a dark shade"""
    np = _np()
    if plain:
        return np.where(ink, OUTLINE, np.where(body, BODY, 0)).astype(np.uint8)
    paper = body & ~ink
    rim = paper & _near(~body)
    gone = rim & _near(ink)
    line = ink & _near(~body | gone)
    if outline:
        line |= rim & ~gone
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
    """Patterns, the lists' page and figpaint's figures, from the game's bytes. cmap: {(name, line, byte): 8 entries}; keep: the
    original's drawing flaws stay; outline False: no black dots where an edge has no line. The four builds number their patterns
    alike (two patterns are one only when they are alike in all four), so their files differ in a few data bytes."""

    def __init__(self, get, prof, cmap=None, keep=False, outline=True):
        np = _np()
        self.cmap = cmap or {}
        self.keep, self.outline, self.flaws = keep, outline, flaws(prof)
        self.w, self.planes, self.cells, self.both = {}, {}, {}, {False: {}, True: {}}
        for n, _k in prof['pictures']:
            self.both[True][n] = planes(get, n)
            self.both[False][n] = planes(get, n, self.flaws[n]) if n in self.flaws else self.both[True][n]
            self.planes[n], self.cells[n] = self.both[keep][n], cells(get, n)
            self.w[n] = self.cells[n][0]
        self.patterns, self.key, self.owner, self.at, self.steps, self.boxes, self.closed = [], {}, {}, {}, [], {}, {}
        # the 1-bit planes, one behind the other: the groups are laid together from them
        self.plane_at, data = {}, bytearray()
        used = {n + 64 * m for g in prof['groups'] for n in [g[0]] + [q[0] for q in g[1:]] for m in range(3)}      # not-address: monsters
        for n in [n for n, k in prof['pictures'] if n in used or k in BAR_KINDS]:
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
        flawed = any(n in self.flaws for n, _x, _y in parts)
        laid = {}
        for keep in (False, True):
            body, ink = np.zeros((h, w), bool), np.zeros((h, w), bool)
            for n, dx, dy in parts:
                b, i = self.both[keep][n]
                z = slice(dy - y0, dy - y0 + b.shape[0]), slice(dx - x0, dx - x0 + b.shape[1])
                body[z] |= b
                ink[z] = (ink[z] & ~b) | i
            laid[keep] = body, ink
        pics = []
        for keep, outline in VARIANTS:
            body, ink = laid[keep]
            p = look(body, ink, kind in PLAIN_KINDS, outline)
            for c, k in enumerate(inks or ()):
                if k:
                    z = slice(None), slice(8 * c - x0, 8 * c - x0 + 8)
                    p[z] = np.where(body[z], BAR[k - 1], 0)
            pics.append(p)
        mine = VARIANTS.index((self.keep, self.outline))
        pic, (body, ink) = pics[mine], laid[self.keep]
        bare = [(int(x), int(y)) for y, x in zip(*np.nonzero(body & ~ink & _near(~body) & (look(body, ink, kind in PLAIN_KINDS) > 0)))]
        if len(bare) <= startauto.FEW and not flawed:      # few dots of an edge without a line: fewer steps, and those dots by their places
            self.closed[name] = bare
        own = pic.copy()
        for (nm, y, b), v in self.cmap.items():
            if nm == name:
                for i in range(8):
                    if y < h and 8 * b + i < w and pic[y, 8 * b + i] and v[i]:
                        own[y, 8 * b + i] = v[i]
        big, painted = (np.pad(p, ((0, 16), (0, 16))) for p in (pic, own))
        all_four = [np.pad(p, ((0, 16), (0, 16))) for p in pics]
        spots, new = [], []
        for y in range(1, h, 16):
            for x in range(1, w, 16):
                p, q = big[y:y + 16, x:x + 16], painted[y:y + 16, x:x + 16]
                four = [v[y:y + 16, x:x + 16] for v in all_four]
                if not any(v.any() for v in four):
                    continue
                key, data = (kind, b''.join(v.tobytes() for v in four)), bytes((q[:, ::2] << 4 | q[:, 1::2]).ravel())
                if key not in self.key:
                    self.key[key] = len(self.patterns)
                    self.owner[key] = name
                    self.patterns.append(data)
                    new.append((x, y))
                elif self.patterns[self.key[key]] != data and (p != q).any():
                    raise ValueError('%s: a part of it is the same pattern as in %s: paint it there' % (name, self.owner[key]))
                spots.append((x + x0, y + y0, self.key[key]))
        self.at[name], self.boxes[name] = ('at', spots), own
        self.steps.append((name, kind, [(n, dx - x0, dy - y0) for n, dx, dy in parts], inks, x0, y0, w, h, new))

    def table(self, prof, figs):
        """The page the hooks read (asm: LISTS)"""
        base = self.base = 0xC000               # not-address: start of slot 6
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


def recipe(art):
    """The same planes and patterns as steps for the start-up (startpics.py). A picture alone is dressed where it is read; only those that
    stand in a group or in front of a bar leave their planes behind, and of a group only what is no other figure's is worked out."""
    r = startpics.Recipe()
    line = OUTLINE if art.outline else BODY     # the black dots the build adds where an edge has no line
    r.dest(PAT_PAGE // 2)

    def quick(q):                               # 1 paper, 2 ink, 4 nothing: an edge of paper has a line beside it
        q.near(4, 6, 8)                         # paper at the edge: not shown
        q.near(12, 0xFF & ~2, 64)               # not-address: a line at the edge
        q.map({1: BODY, 2: INSIDE, 66: OUTLINE}, 0)

    def dressed(q):                             # and where some edge has none
        q.near(4, 6, 8)                         # paper at the edge
        q.near(2, 6, 16)                        # paper beside a line
        q.map({9: 32, 17: 1, 25: 4})            # an edge with no line, inside, not shown
        q.near(4, 0xFF & ~2, 64)                # not-address: a line at the edge
        q.map({1: BODY, 2: INSIDE, 32: line, 66: OUTLINE}, 0)

    def paint(name, sx=0, sy=0, w=128, h=128):
        rows = [(8 * b - sx, y - sy, v) for (nm, y, b), v in art.cmap.items() if nm == name and any(v)]
        if rows:
            r.paint([q for q in rows if q[0] >= 0 and 0 <= q[1] < h])
    for name, kind, parts, inks, _x0, _y0, w, h, new in art.steps:
        if not new and not (len(parts) == 1 and not inks and parts[0][0] in art.plane_at):
            continue
        r.mark()
        sx = sy = 0
        if len(parts) == 1 and not inks:
            n = parts[0][0]
            cw, ch, data, mask = art.cells[n]
            r.size(w, h)
            for bit, have, invert in ((2, data, False), (1, mask, True)):
                ats = [(a, 1 + c % cw * 8, 1 + c // cw * 8, 0xFF) for c, a in enumerate(have)
                       if a is not None and c not in art.flaws.get(n, ())]
                if ats:
                    r.read(bit, ats[0][0], 1, 8, x=ats[0][1], y=ats[0][2], invert=invert, again=ats[1:])
            for c in range(cw * ch):
                if data[c] is not None and mask[c] is None and c not in art.flaws.get(n, ()):
                    r.box(1 + c % cw * 8, 1 + c // cw * 8, 8, 8, 1)
            for c in art.flaws.get(n, ()):      # the same steps in every build; without the flaw they set no bit
                x, y = 1 + c % cw * 8, 1 + c // cw * 8
                r.read(2 if art.keep else 0, data[c], 1, 8, x=x, y=y)
                r.box(x, y, 8, 8, 1 if art.keep else 0)
            r.piece('body', lambda q: q.map({0: 4, 3: 2}))
            if n in art.plane_at:
                for k, bit in enumerate((3, 2)):
                    off = art.plane_at[n] + k * cw * 8 * ch
                    r.pack(bit, PLANE_PAGE // 2 + off // RAM, off % RAM, cw, 8 * ch, x=1, y=1)
            if not new:
                continue
        else:
            # the new patterns, two lines and a cell round them
            sx, sy = max(min(x for x, _y in new) - 9, 0), max(min(y for _x, y in new) - 2, 0)
            w, h = min(w, max(x for x, _y in new) + 24) - sx, min(h, max(y for _x, y in new) + 18) - sy
            r.size(w, h)
            for i, (n, x, y) in enumerate(parts):
                cw, ch = art.cells[n][:2]
                c0, r0 = max(0, (sx - x + 7) // 8), max(0, sy - y)
                c1, r1 = min(cw, (sx + w - x) // 8), min(8 * ch, sy + h - y)
                if c0 >= c1 or r0 >= r1:
                    continue
                for k in (0, 1):
                    off = art.plane_at[n] + k * cw * 8 * ch + r0 * cw + c0
                    r.read(1 << 2 * i + k, (PLANE_PAGE // 2 + off // RAM, off % RAM), c1 - c0, r1 - r0, line=cw,
                           x=x + 8 * c0 - sx, y=y + r0 - sy)
            table = {0: 4}                      # the last picture that covers a dot says what it is
            for v in range(1, 4 ** len(parts)):
                top = max(i for i in range(len(parts)) if v >> 2 * i & 3)
                table[v] = 2 if v >> 2 * top & 2 else 1
            if inks:
                if kind not in PLAIN_KINDS and not all(inks):
                    raise ValueError('a figure half in front of a bar whose outline is worked out: no steps for that')
                for c, k in enumerate(inks):
                    r.box(1 + 8 * c - sx, 0, 8, h, 16 * k + 16)
                r.piece('bar', lambda q: q.map(dict([(17, BODY), (18, OUTLINE), (19, OUTLINE)] + [
                    (16 * (k + 1) + v, BAR[k - 1]) for k in (1, 2, 3) for v in (1, 2, 3)]), 0))
                paint(name, sx, sy, w, h)
                r.cut([(x - sx, y - sy) for x, y in new])
                continue
            r.piece('laid %d' % len(parts), lambda q, t=table: q.map(t))
        r.piece(*(('plain', lambda q: q.map({1: BODY, 2: OUTLINE}, 0)) if kind in PLAIN_KINDS else
                  ('quick', quick) if name in art.closed else ('dressed', dressed)))
        bare = [(x - sx, y - sy, line) for x, y in art.closed.get(name, ()) if 0 <= x - sx < w and 0 <= y - sy < h]
        if bare and kind not in PLAIN_KINDS:
            r.dot(bare)
        paint(name, sx, sy, w, h)
        r.cut([(x - sx, y - sy) for x, y in new])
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
    tail_addr = 0x5DD8                  # not-address: zeros between the start's jump and the stack, never used
    setup_call = 0xD000                 # not-address: the loader stub's own setup origin

    def __init__(self, prof=None, cmap=None, poke=None, unhook=(), keep=False, outline=True):
        """poke: {label or (label, offset) or 'palette': bytes} for a broken build; unhook: places left as the game's; keep: the
        original's drawing flaw stays (an option); outline False: the option without the black dots the build adds."""
        from .build import rom48
        self.prof, self.cmap, self.poke = prof or load_profile(), cmap, dict(poke or {})
        self.keep, self.outline = keep, outline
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
        self.art = art = Art(lambda a: ram[a - RAM], self.prof, self.cmap, self.keep, self.outline)
        hook = bytearray(self.code.ljust(PAGE, b'\0'))
        hook[FLAG_KEEP], hook[FLAG_BARE] = self.keep, not self.outline      # which build this is: recolour() reads them
        self.pages = {HOOK_PAGE: bytes(hook), LIST_PAGE: art.lists.ljust(PAGE, b'\0')}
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
            'roles': dict(banks=(16, 17, 18, 19), body=BODY, inside=INSIDE, outline=OUTLINE, bare={k: OWN for k in PLAIN_KINDS}),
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
    ram, hook = have[5] + have[2] + have[0], have.get(HOOK_PAGE // 2, b'').ljust(PAGE, b'\0')
    p = Patch(cmap=cmap, keep=bool(hook[FLAG_KEEP]), outline=not hook[FLAG_BARE])
    if hook[:64] != p.code[:64]:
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
    for name, _kind, parts, inks, _x0, _y0, w, h, _new in art.steps:
        np = _np()
        body, ink, pic = np.zeros((h, w), bool), np.zeros((h, w), bool), art.boxes[name]
        for n, x, y in parts:
            b, i = art.planes[n]
            z = slice(y, y + b.shape[0]), slice(x, x + b.shape[1])
            body[z] |= b
            ink[z] = (ink[z] & ~b) | i
        if not inks:        # the build's line is the artist's own, the mask all the original's mask clears, his ring with it
            out.append((name, dots(ink), dots((pic > 0) & (pic != OUTLINE)), dots(pic == OUTLINE), dots(body)))
    return out


# ---- build -------------------------------------------------------------------------------------------------------------------

def build(z80, out, name, say=print):
    import copy
    from . import z80tonex as zt
    from .nextboot import check
    good, built = True, None
    cmap = colour_map()
    for label, tail, patch in (('Plain', '', tailplace.PlainAltrom(keep_printer_buffer=True)), ('Sprites', '_sprites', Patch(cmap=cmap)),
                               (figoutline.MENU, '_nooutline', Patch(cmap=cmap, outline=False)),
                               (LEG_MENU, '_ralphleg', Patch(cmap=cmap, keep=True))):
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
        if label != 'Plain':
            same, told = startpics.line(path)
            say(told)
            good = good and same
        if label == 'Sprites':
            built = patch
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        toggles = figoutline.toggle(name + '_nooutline.nex')
        toggles[LEG_MENU] = {'logic': False, 'what': LEG_WHAT, 'default': name + '_ralphleg.nex', 'loading': None, 'colours': {}}
        json.dump({'default': name + '_sprites.nex', 'plain': name + '.nex', 'toggles': toggles}, f, indent=1)
    return good, built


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
    """Build and prove (nexclash.py)"""
    from . import lookcheck, runchecks, spritecheck, visiblecheck
    from . import rampage_check as ck
    say('Game      : %s' % name)
    say('Engine    : %s (the game\'s own screen; every figure a sprite, its pictures made at start-up)' % GAME)
    ok, patch = build(z80, out, name, say)
    say('Pictures  : %d in %d patterns' % (len(patch.art.at), len(patch.art.patterns)))
    quick = getattr(a, 'quick', None)
    quick = quick and max(quick, ck.SHORTEST)
    for i, r in enumerate(list(a.rzx or [])):
        c, ex, states = ck.verify(patch, r, stop=quick, collect=2)
        last = ck.verify.last
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['sprite layers compared'] or not c['draws']:
            fails['nothing checked'] = 1
        text = spritecheck.report(runchecks.RUN, last.seen, declared='')
        if last.seen.without or not last.seen.figures:
            fails['figures without a sprite'] = last.seen.without
        looks = lookcheck.own(runchecks.RUN, last.own, source='screen')
        if last.own.wrong or not last.own.figures:
            fails['a figure is not drawn as the original draws it'] = 1
        u = ck.unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('!')})
        say('Unit      : %d cases, %d sprite layers, every picture and group both ways at every edge -> %s' % (
            u['unit cases'], u['layers'], 'PASS' if not any(k.endswith('!') for k in u) else 'FAIL %s' % dict(u)))
        say('Verify    : %s  %d frames; %s; %d sprite layers, %d dots; most figures %d, sprites %d, on a line %d, patterns on show %d, loaded at once %d; %s -> %s' % (
            os.path.basename(str(r)), c['frames'], ', '.join('%d %s' % (c[k], k) for k in ck.NAMES.values()),
            c['sprite layers compared'], c['sprite dots compared'], c['most figures'], c['most sprites'], c['most sprites on a line'],
            c['most patterns on show'], c['most patterns loaded at once'], text, 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        say('            T added, 3.5 MHz: %s; stack %d bytes' % (
            ', '.join('%s at most %d' % (k, c['T most ' + k]) for k in ck.NAMES.values() if c[k]), c['stack, most bytes']))
        say('            unlisted pictures: %s' % (sorted(k.split()[-1] for k in c if k.startswith('unlisted picture')) or 'none'))
        say('            ' + looks)
        for k, v in list(ex.items()) + list(ck.UNIT_EX.items()):
            say('            %s: %s' % (k, str(v)[:300]))
        if not i:
            outcomes = {}
            for n, p in ck.negative_patches(z80):
                bad = sorted(k for k in ck.unit_tests(p, states, enough=3) if k.endswith('!'))
                outcomes[n] = bool(bad)
                say('Negative  : %s -> %s' % (n, 'caught (%s)' % bad[0][:-6] if bad else 'MISSED'))
            runchecks.negatives(runchecks.RUN, outcomes)
            say('Negative  : %d of %d caught' % (sum(outcomes.values()), len(outcomes)))
            ok = ok and all(outcomes.values())
            left = c['the plotter still writes the buffer!']
            ok = visiblecheck.report(runchecks.RUN, ck.VIS_METHOD, c['draws'], left, c['draws that would show']).get('status') != 'fail' and ok
        if not i:                       # the two options, each the build of its own data
            for menu, kw in ((figoutline.MENU, dict(outline=False)), (LEG_MENU, dict(keep=True))):
                u = ck.unit_tests(ck.applied(Patch(cmap=colour_map(), **kw), z80), states)
                wrong = {k: v for k, v in u.items() if k.endswith('!')}
                say('Option    : %s: %d cases, %d sprite layers -> %s' % (menu, u['unit cases'], u['layers'], wrong or 'PASS'))
                ok = ok and not wrong
        ok = ok and not fails
    if not a.rzx:
        say('Verify    : no recording: build only')
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
