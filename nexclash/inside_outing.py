"""Inside Outing (The Edge 1988, 48K) - engine 'inside_outing': figures on Layer 2 over the game's own empty rooms.
Facts and decisions: games/inside_outing.md; hooks: asm/inside_outing_hooks.asm; places: docs/sites/inside_outing.json
("register": true; no game address stands in this module).

The game paints figures and furniture back to front into the buffer of one window and copies it to the screen. The build empties
the figures' pictures, so its painter leaves them out with the same instructions; the hooks note the order of the objects painted
and put the window together again on Layer 2, from ready coloured pictures: figures in one fixed colour a kind, furniture in
front of them as holes.

verify() replays the recording on the original. For every window the game's own code runs a second time on the emptied pictures
(it must take the same time and the same fetches), then the build's real copy hook on a model of the Next; every STRIDE-th window
runs in the build's code from the start, its hooks in the painter included. Registers with R, memory and time must be the
original's, the screen must hold the bare room, and the bare room with Layer 2 over it must be the original's screen, dot for dot,
but for the dots of the added outline.
"""
import collections
import hashlib
import json
import os

from . import enginekit, figoutline, hooklib, hwaddr, runchecks, scenerypaint, sitetable, spritecheck, startpics, visiblecheck, z80n

GAME = 'inside_outing'
T = sitetable.load(GAME)
S = lambda n: T.site(n if n.startswith('start.') else 'local.' + n)
PAGE = hwaddr.BANK_SIZE // 2
ALL = 0x10000                                   # not-address: 64K
ORG = 0x2000                                    # not-address: slot 1, where the hooks' page stands
PG_HOOK, PG_L2, PG_SH, PG_ART, PG_TRUE = 24, 32, 40, 48, 64      # not-address: Next pages
TRANS, BLACK, DARK_WHITE = 0xE3, 0x00, 0xB6     # not-address: Layer 2 colours RRRGGGBB
HOLE = 255                                      # not-address: the entry of furniture in front of a figure
TAIL, TAIL_ROOM = S('start.tail'), 143          # not-address: a length
KINDS = ('hero', 'man', 'woman', 'ball', 'mouse', 'bird', 'plant', 'gem', 'flame', 'thing')
PARTS = ('body', 'inside', 'outline')           # the lit dots, the black ones, the line of one dot added where a lit dot has no black edge
ENTRY = {(k, p): 16 * (i + 1) + 1 + j for i, k in enumerate(KINDS) for j, p in enumerate(PARTS)}     # not-address: 16 entries a kind
FREE = {k: tuple(range(16 * (i + 1) + 4, 16 * (i + 1) + 16)) for i, k in enumerate(KINDS)}            # not-address: free for painting
# one fixed colour a kind, of the game's own palette (never read from the screen): why, see the notes
BODY = dict(hero=DARK_WHITE, man=0x1C, woman=0x1C, ball=0x1C, mouse=0x1F, bird=0x14, plant=0x1C, gem=0xE7, flame=0xFC,    # not-address: RRRGGGBB
            thing=0xFC)                         # not-address: RRRGGGBB
JP, CALL = 0xC3, 0xCD                           # not-address: instructions
HOOKS = (('object.copy', 'h_box', CALL), ('second_object_copy', 'h_box', CALL), ('strip.copy', 'h_strip', CALL),
         ('call_painter', 'h_paint', CALL), ('loose_painter', 'h_loose', CALL), ('interrupt.entry', 'h_int', JP))
COLOURS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'docs', 'profiles', GAME + '_colours.json')
RECOLOUR = {'game': GAME, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'roles': dict(made='every kind has 16 palette entries of its own', kinds=KINDS, body=1, inside=2, outline=3,
                          entries={k: tuple(ENTRY[k, p] for p in PARTS) for k in KINDS}),
            'note': 'Key kind:picture:line:byte (kind as in "figures"; picture = its number in the kind, in the order of "pictures" in '
                    'docs/profiles/inside_outing.json; the man has the hero\'s): [its ink and mask bytes, its 8 colours RRRGGGBB; '
                    '0 = the figure\'s own colour, 256 = black]. The picture turned round follows by itself.'}
scenery_map = scenerypaint.ula_map              # the room's colours are the screen's cells


def load_profile():
    return enginekit.load_profile(GAME)


def is_inside_outing(snap):
    """The unpatched game's bytes at every named site, in a SkoolKit snapshot or a z80tonex one."""
    from types import SimpleNamespace
    if getattr(snap, 'machine', None) is None and hasattr(snap, 'banks'):
        mem = bytes(hwaddr.BANK_SIZE) + b''.join(bytes(snap.banks[b]) for b in (5, 2, top(snap)))
    else:                                       # a 48K program: the recording's snapshot was made on a 128K, which changes nothing
        mem = snap.memory
    return T.accepts(SimpleNamespace(machine='128K', memory=mem))            # the table says 128K, as the recording's file does: only so is it found


def top(snap):
    """The bank at 0xC000."""
    return snap.port7ffd & 7 if getattr(snap, 'is128', False) else 0


# ---- pictures ---------------------------------------------------------------------------------------------------------
def listed(prof):
    """-> [(kind, number in its kind, place, bytes a line, lines, the game's numbers)]; the man has the hero's pictures"""
    out = []
    for kind in KINDS:
        rows = [q for q in prof['pictures'] if q['kind'] == ('hero' if kind == 'man' else kind)]
        out += [(kind, n, int(q['at'], 16), q['width'], q['lines'], tuple(q['numbers'])) for n, q in enumerate(rows)]
    return out


def word(peek, a):
    return peek(a) | peek(a + 1) << 8


def entry(peek, k):
    """The game's picture number k -> (place of its bitmap, place of its descriptor of 8 bytes)."""
    a = word(peek, S('pictures') + 2 * k) + S('pictures') - 2
    d = (S('shapes') if k < 128 else S('second_shapes')) + 8 * (k & 127)          # not-address: a number's lower half
    if k > 127:                                                             # not-address: the game doubles the number in a byte first
        d = S('second_shapes') + (2 * k & 255) * 4                                # not-address: a byte
    return a, d


def pieces(peek, prof):
    """Numbers whose bitmap is a figure's and whose descriptor is smaller: the game's painter clips the box by the descriptor,
    so it draws the figure picture's first columns and lines. -> [(kind, number in its kind, place, bytes, lines, game number)]"""
    rows = listed(prof)
    have = {k for q in rows for k in q[5]}
    places = {q[2]: q for q in rows if q[0] != 'man'}
    out = []
    for k in range(256):                                                    # not-address: a byte's values
        a, d = entry(peek, k)
        if k in have or a not in places:
            continue
        kind, n, _a, width, lines, _numbers = places[a]
        w, h = (peek(d + 2) + 7) // 8, peek(d + 3)                          # not-address: dots a byte
        if 0 < w <= width and 0 < h <= lines:
            out.append((kind, n, a, w, h, k))
    return out


def shape(peek, k):
    """The game's picture k -> (place, bytes a line, lines), or None: the table holds no picture there."""
    a, d = entry(peek, k)
    if not hwaddr.SCREEN < a < ALL - 2:
        return None
    w, h = peek(a), peek(d + 3)
    ok = 0 < w <= 8 and 0 < h <= peek(a + 1) and w == (peek(d + 2) + 7) // 8                # not-address: small numbers
    return (a, w, h) if ok else None


def dots(peek, a, w, h, stride=None):
    """-> (lit, clear): lines of 0 / 1 from the pairs of ink and mask bytes; stride: the bitmap's bytes a line, if more than w"""
    b = [[[peek(a + 2 + 2 * (y * (stride or w) + x) + q) for x in range(w)] for y in range(h)] for q in (0, 1)]
    return [[[r[x // 8] >> 7 - x % 8 & 1 for x in range(8 * w)] for r in part] for part in b]


def pattern(lit, clear, kind, paint=None):
    """Palette entries with a margin of one dot on every side: 0 nothing, body, inside; the outline: dots right above, below,
    left and right of a lit dot that the picture itself leaves open."""
    h, w = len(lit), len(lit[0])
    out = [[0] * (w + 2) for _ in range(h + 2)]
    for y in range(h):
        for x in range(w):
            if lit[y][x] or not clear[y][x]:
                own = ENTRY[kind, 'body' if lit[y][x] else 'inside']
                out[y + 1][x + 1] = ((paint or {}).get((y, x // 8)) or [0] * 8)[x % 8] or own
    for y in range(h):
        for x in range(w):
            if lit[y][x]:
                for b, a in ((y, x + 1), (y + 2, x + 1), (y + 1, x), (y + 1, x + 2)):
                    out[b][a] = out[b][a] or ENTRY[kind, 'outline']
    return out


def reaches(rows, kind):
    """An outline dot outside the picture's own box?"""
    o = ENTRY[kind, 'outline']
    return o in rows[0] or o in rows[-1] or any(r[0] == o or r[-1] == o for r in rows)


def allot(cmap):
    """A map's colours -> {kind: {colour: entry}}: 12 more a kind, further ones become the nearest."""
    out = {}
    for k in KINDS:
        have = {}
        for key, v in sorted((cmap or {}).items()):
            if key.split(':')[0] == k and key.count(':') == 3:              # not-address: colons of a key
                for c in v[2]:
                    if c and c not in have:
                        rgb = lambda q: (q >> 5, q >> 2 & 7, 2 * (q & 3))
                        if len(have) < len(FREE[k]):
                            have[c] = FREE[k][len(have)]
                        else:
                            have[c] = have[min(have, key=lambda q: sum((i - j) ** 2 for i, j in zip(rgb(q & 255), rgb(c & 255))))]
        out[k] = have
    return out


def load_colours():
    from . import coloursheet, recolour as rc
    return coloursheet.load(rc.build_colours_path(COLOURS))


# ---- the pictures made at start-up (startpics.py): pattern() said as steps --------------------------------------------
def recipe_of(figures, holes, true, differ):
    """figures: [(place, bytes a line in the bitmap, bytes, lines, kind, [(page, offset)])]; holes: [(place, bytes a line in the
    bitmap, bytes, lines, a wall, (page, offset))] (furniture); true: the game's 0x6000-0xBFFF kept in pages from PG_TRUE, but
    for the places `differ`, which the file does not hold as the game's. -> Recipe"""
    r = startpics.Recipe()

    def read(a, stride, w, h, edge):
        for bit, q in ((1, 0), (4, 1)):                     # not-address: bits; ink, then the dots the mask does not clear
            r.read(bit, a + 2 + q, w, h, byte=2, line=2 * stride, x=edge, y=edge, invert=bool(q))

    def put(places, w, h):
        for page, at in places:
            r.dest(page // 2, (page & 1) * PAGE + at - 0xC000)          # not-address: slot 6 begins there
            r.rect([(0, 0)], w, h)
    for a, stride, w, h, kind, places in figures:
        r.mark()
        r.size(8 * w + 2, h + 2)
        read(a, stride, w, h, 1)
        r.near(1, 1 | 4, 8)                                 # not-address: bits; the outline: an open dot beside a lit one
        r.map({1: ENTRY[kind, 'body'], 5: ENTRY[kind, 'body'], 4: ENTRY[kind, 'inside'], 8: ENTRY[kind, 'outline'], 0: 0})    # not-address: bits
        put(places, 8 * w + 2, h + 2)
    for a, stride, w, h, wall, place in holes:
        r.mark()
        r.size(8 * w, h)
        read(a, stride, w, h, 0)
        r.map({4: HOLE, 5: HOLE, 1: 0 if wall else HOLE, 0: 0})          # not-address: bits
        put([place], 8 * w, h)
    at, end = 3 * PAGE, 3 * PAGE + len(true)                             # not-address: 0x6000 and what follows
    while at < end:
        if at in differ:
            at += 1
            continue
        n = 1
        while at + n < end and at + n not in differ and (at + n) % PAGE:
            n += 1
        k = at - 3 * PAGE
        r.copy(at, n, PG_TRUE // 2 + k // hwaddr.BANK_SIZE, k % hwaddr.BANK_SIZE)
        at += n
    return r


class StartPictures:
    """What z80tonex takes: the recipe, and behind it whatever a paint file changes."""

    def __init__(self, recipe, plain):
        self.recipe, self.plain, self.seconds = recipe, plain, 0.0

    def __deepcopy__(self, _memo):
        return self

    def worked(self, game, made):
        base = self.plain and {**made, **self.plain()}
        if not base or all(bytes(made[b]) == bytes(base[b]) for b in base):
            return self.recipe
        import copy
        r, wrote = copy.deepcopy(self.recipe), {}
        r.whole = True
        maker, page = startpics.layout(r, max({*game, *made}) + 1)
        startpics.run_page(startpics._pages({**game, **base, **maker}), page, wrote)
        for b in sorted(base):
            if bytes(made[b]) != bytes(base[b]):
                startpics.changes(r, b, base[b], made[b], wrote)
        return r


# ---- the patch --------------------------------------------------------------------------------------------------------
class Patch:
    name = 'Inside Outing figures -> Layer 2 over the game\'s empty rooms (alternate ROM, one RAM page in slot 1 while a hook draws)'
    uses_printer_buffer = False
    keep_printer_buffer = True          # the game keeps its table of turned bytes there
    hook_page_data = b''
    tail_addr, max_tail = TAIL, TAIL_ROOM

    def __init__(self, prof=None, outline=True, cmap=None, poke=None):
        """outline False: without the added dots round the figures; poke: {label or (label, offset): bytes} for a broken build."""
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = y = {k: int(v, 16) for k, v in h['syms'].items()}
        self.outline = outline
        self.cmap = load_colours() if cmap is None else cmap
        code = bytearray.fromhex(h['code'])
        for k, v in (poke or {}).items():
            at = (y[k] if isinstance(k, str) else y[k[0]] + k[1]) - ORG
            code[at:at + len(v)] = v
        self.code = bytes(code)
        self.stub_extra = bytes.fromhex(h['setup'])
        self.setup_call = y['setup']
        self.slot1 = (PG_HOOK, y['regs'])
        self.altrom = (y['h_paint'], (y['regs'] + 20 + 255) & ~255)        # not-address: the register block's length
        self.sites = [(S(n), T.expected('local.' + n)[:3], bytes((op,)) + y[s].to_bytes(2, 'little')) for n, s, op in HOOKS]
        self.extra_banks = {}

    def palette(self, extra=None):
        pal = bytearray([TRANS] * 256)
        for (k, p), i in ENTRY.items():
            pal[i] = BODY[k] if p == 'body' else BLACK if p == 'inside' or self.outline else TRANS
            if p == 'outline':
                pal[i - 3] = pal[i]                         # the same line, put where nothing was (the ring round a window)
        for have in (extra or {}).values():
            for c, i in have.items():
                pal[i] = BLACK if c > 255 else c - 2 if c == TRANS else c             # not-address: a colour
        return bytes(pal)

    def make(self, peek):
        """The hooks' page and the pictures' pages from the unpatched game."""
        y, page = self.syms, bytearray(PAGE)
        page[:len(self.code)] = self.code
        put = lambda at, data: page.__setitem__(slice(at - ORG, at - ORG + len(data)), data)
        extra, art = allot(self.cmap), [bytearray(), bytearray()]           # the hero's page, the man's at the same places

        def store(p, i=None):
            data = bytes(v for r in p for v in r)
            if i is None:
                i = next((i for i, q in enumerate(art) if i > 1 and len(q) + len(data) <= PAGE), len(art))
                if i == len(art):
                    art.append(bytearray())
            at = len(art[i])
            art[i].extend(data)
            return PG_ART + i, at + 0xC000                                  # not-address: slot 6 begins there
        rows, self.pictures, self.blank = {}, {}, []
        ring = {}
        made, figures, holes = [], [], []
        whole = listed(self.prof)
        stride = {q[2]: q[3] for q in whole}
        full = {q[5] for q in whole}
        for kind, n, a, w, h, numbers in whole + [(*q[:5], (q[5],)) for q in pieces(peek, self.prof)]:
            lit, clear = dots(peek, a, w, h, stride[a])
            paint = {}
            for (yy, b) in ((yy, b) for yy in range(h) for b in range(w)):
                v = self.cmap.get('%s:%d:%d:%d' % (kind, n, yy, b))
                if v:
                    paint[yy, b] = [extra[kind].get(c, 0) for c in v[2]]
            p = pattern(lit, clear, kind, paint)
            ring[kind] = ring.get(kind, False) or reaches(p, kind)
            made.append((kind, a, w, h, numbers, p))
        for kind, a, w, h, numbers, p in made:
            pg, at = store(p, KINDS.index(kind) if kind in ('hero', 'man') else None)
            figures.append((a, stride[a], w, h, kind, [(pg, at)]))
            for k in numbers:
                self.pictures[kind, k] = p
                if kind != 'man':
                    rows[k] = bytes((16 * (KINDS.index(kind) + 1), 8 * w + 2, h + 2, 1, pg, at & 255, at >> 8, int(ring[kind])))
            if kind != 'man' and numbers in full:
                if (a + 2) >> 13 != (a + 1 + 2 * w * h) >> 13:              # not-address: 8K pages
                    raise ValueError('a figure picture lies over a page\'s end: %04X' % a)
                self.blank.append((a + 2, w * h))
        self.ring, have, places = {k for k in ring if ring[k]}, {}, {a for a, _n in self.blank}
        for k in range(256):                                                # not-address: a byte's values
            q = None if k in rows else shape(peek, k)
            if q and q[0] + 2 not in places:                                # a number without a picture points at a figure's
                if q not in have:
                    lit, clear = dots(peek, *q)                             # the walls' ink changes from room to room, their mask does not
                    p = [[HOLE if not c or (i and q[0] not in self.walls(peek)) else 0 for i, c in zip(*r)] for r in zip(lit, clear)]
                    have[q] = store(p) + (p,)
                    holes.append((q[0], q[1], q[1], q[2], q[0] in self.walls(peek), have[q][:2]))
                pg, at, p = have[q]
                self.pictures['furniture', k] = p
                rows[k] = bytes((1, 8 * q[1], q[2], 0, pg, at & 255, at >> 8, 0))
        for k, r in rows.items():
            put(y['pics'] + 8 * k, r)
            put(y['classes'] + k, bytes((int(r[0] > 1),)))
        put(y['pal'], self.palette(extra))
        self.page = bytes(page)
        self.art = [bytes(p).ljust(PAGE, b'\0') for p in art]
        self.true = [bytes(peek(3 * PAGE + i) for i in range(k * PAGE, k * PAGE + PAGE)) for k in range(3)]
        if len(self.art) > PG_TRUE - PG_ART:
            raise ValueError('more pictures than there are pages')
        self.figures, self.holes = figures, holes
        return self

    def walls(self, peek):
        return {s[0] for s in (shape(peek, k) for k in self.prof['walls']) if s}

    def empty(self, ram, base=0):
        """The figures' pictures: ink 0, mask 255."""
        for a, n in self.blank:
            ram[a - base:a - base + 2 * n] = b'\0\xFF' * n
        return ram

    def apply(self, snap):
        if not is_inside_outing(snap):
            raise ValueError('Not the supported Inside Outing snapshot')
        n = hwaddr.BANK_SIZE
        ram = bytearray(bytes(n) + snap.banks[5] + snap.banks[2] + snap.banks[top(snap)])
        for a, old, _new in self.sites:
            if bytes(ram[a:a + 3]) != old:
                raise ValueError('unexpected code at %04X' % a)
        self.make(bytes(ram).__getitem__)
        peek, before = bytes(ram).__getitem__, bytes(ram)
        for a, _old, new in self.sites:
            ram[a:a + 3] = new
        self.start(snap, ram)
        # the figures' pictures stay in the file as the game's own; the setup empties them when the maker has read them
        self.stub_extra = bytes.fromhex(self.prof['hooks']['setup']) + b''.join(
            a.to_bytes(2, 'little') + n.to_bytes(2, 'little') for a, n in self.blank) + bytes(2)
        snap.banks[5], snap.banks[2], snap.banks[top(snap)] = (bytes(ram[k * n:k * n + n]) for k in (1, 2, 3))
        self.extra_banks = {PG_HOOK // 2: self.page + bytes(PAGE)}
        for at, pages in ((PG_ART, self.art), (PG_TRUE, self.true)):
            self.extra_banks.update(banked(at, pages))
        differ = {a for a in range(3 * PAGE, 6 * PAGE) if ram[a] != before[a]}          # not-address: 0x6000-0xBFFF
        plain = self.cmap and (lambda: banked(PG_ART, Patch(self.prof, self.outline, {}).make(peek).art))
        self.start_pictures = StartPictures(recipe_of(self.figures, self.holes, b''.join(self.true), differ), plain)


    def start(self, snap, ram):
        """A file saved between the interrupt's first three instructions (the known one is) would go on inside our JP: it starts at
        the interrupt's entry instead, what had run taken back."""
        k = snap.pc - S('interrupt.entry')
        if k == 2:                                          # not-address: DI and PUSH AF have run
            if snap.iff1 or word(ram.__getitem__, snap.sp) != snap.a << 8 | snap.f:
                raise ValueError('the interrupt\'s start is not as expected')
            snap.sp += 2                                    # not-address: a word
        if k in (1, 2):
            snap.pc -= k
            snap.r = snap.r & 128 | snap.r - k & 127        # not-address: R counts in 7 bits
        elif any(a < snap.pc < a + 3 for a, _old, _new in self.sites):                      # not-address: an instruction's length
            raise ValueError('the file starts inside a patched instruction: %04X' % snap.pc)


def banked(at, pages):
    a, n = b''.join(pages), hwaddr.BANK_SIZE
    a += bytes(-len(a) % n)
    return {at // 2 + k // n: a[k:k + n] for k in range(0, len(a), n)}


class PlainPatch:
    """The conversion alone; the start-up tail stands in the same dead bytes."""
    name, stub_extra, setup_call, hook_page_data, sites = 'plain conversion', b'', None, b'', []
    uses_printer_buffer, keep_printer_buffer, tail_addr, max_tail = False, True, TAIL, TAIL_ROOM

    def __init__(self):
        self.extra_banks = {}

    def apply(self, snap):
        if not is_inside_outing(snap):
            raise ValueError('Not the supported Inside Outing snapshot')


def build(z80, out, name, say=print):
    from . import z80tonex as zt
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    ok, first, files = True, None, {}
    for suffix, what, p in (('', 'Plain     ', PlainPatch()), ('_sprites', 'Sprites   ', Patch()),
                            ('_sprites_nooutline', 'No outline', Patch(outline=False))):
        f = os.path.join(str(out), name + suffix + '.nex')
        zt.convert(str(z80), f, None, True, quiet=True, patch=p)
        bad = boot_check(f, z80, p)
        ok = ok and not bad
        files[suffix] = os.path.basename(f)
        first = first or (p if isinstance(p, Patch) else None)
        say('%s: %s  %s  boot %s' % (what, os.path.basename(f), md5(f), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:300]))
    toggles = dict(figoutline.toggle(files['_sprites_nooutline']))
    toggles['Original look'] = {'logic': False, 'what': 'the original\'s own drawing on the screen, one ink a room',
                                'default': files[''], 'loading': None, 'colours': {}}
    with open(os.path.join(str(out), name + '_outputs.json'), 'w') as f:
        json.dump({'default': files['_sprites'], 'plain': files[''], 'toggles': toggles}, f, indent=1)
    return ok, first


def boot_check(nex, z80, patch):
    """Boot the .nex through its stub and tail, with and without NEXLOAD: registers, paging and every RAM byte 0x4000-0xFFFF the
    snapshot's own (patched places included) but the tail's dead bytes."""
    import copy
    from . import nextboot, z80tonex as zt
    bad = []
    for nexload in (False, True):
        s = zt.Z80Snapshot(str(z80))
        copy.deepcopy(patch).apply(s)
        try:
            st = nextboot.boot(nex, s.pc, nexload=nexload, sysrom=nextboot.system_rom3()[0])
        except (ValueError, RuntimeError) as e:
            bad.append((nexload, 'boot never reached the game start', str(e)[:120]))
            continue
        R, mem = st['R'], st['mem']
        w = lambda h, l: R[h] * 256 + R[l]
        got = {'BC': w(2, 3), 'DE': w(4, 5), 'HL': w(6, 7), 'AF': w(0, 1), 'IX': w(8, 9), 'IY': w(10, 11), "BC'": w(18, 19),
               "DE'": w(20, 21), "HL'": w(22, 23), "AF'": w(16, 17), 'SP': R[12], 'I': R[14], 'IM': R[27], 'IFF': R[26],
               '7FFD': st['p7ffd'] & 0x3F}                         # not-address: port value
        exp = {'BC': s.bc, 'DE': s.de, 'HL': s.hl, 'AF': s.a * 256 + s.f, 'IX': s.ix, 'IY': s.iy, "BC'": s.bc_, "DE'": s.de_,
               "HL'": s.hl_, "AF'": s.a_ * 256 + s.f_, 'SP': s.sp, 'I': s.i, 'IM': s.im, 'IFF': s.iff1,
               '7FFD': s.port7ffd & 0x3F}                         # not-address: port value
        bad += [(nexload, 'register at the game start', k, got[k], exp[k]) for k in exp if got[k] != exp[k]]
        ram = bytearray(bytes(hwaddr.BANK_SIZE) + bytes(s.banks[5]) + bytes(s.banks[2]) + bytes(s.banks[top(s)]))
        if isinstance(patch, Patch):
            q = copy.deepcopy(patch)
            q.apply(zt.Z80Snapshot(str(z80)))
            q.empty(ram)                        # the setup takes the figures' pictures out
        diffs = [a for a in range(hwaddr.SCREEN, len(ram)) if mem[a] != ram[a] and not TAIL <= a < TAIL + TAIL_ROOM]
        if diffs:
            bad.append((nexload, 'RAM at the game start differs', len(diffs), ['%04X' % a for a in diffs[:6]]))
        bad += [(nexload, 'the game starts inside a patched instruction', s.pc) for a, _o, _n in patch.sites if a < s.pc < a + 3]   # not-address
        if isinstance(patch, Patch):
            bad += [(nexload, *x) for x in pages_differ(st, patch, zt.Z80Snapshot(str(z80)))]
    return bad


def pages_differ(st, patch, snap):
    """What the start-up leaves in the alternate ROM and in every page of the build against what verify()'s model of the Next starts
    from: a flag the start-up sets before the ROM is filled, a page it wipes, a page the file lacks show here."""
    from . import nextboot
    q = Patch(outline=patch.outline, cmap=patch.cmap)
    q.apply(snap)
    model, regs = Machine(q).nx.pages, q.syms['regs'] - ORG
    alt = [int(v) for v in st['alt'][1]]
    want = {'alternate ROM': ([int(v) for v in nextboot.alt_image(q)][ORG:ORG + PAGE], alt[ORG:ORG + PAGE]),
            'alternate ROM, the model\'s': (list(model['rom', 1]), alt[ORG:ORG + PAGE])}
    for page, data in model.items():
        if isinstance(page, int) and page >= PG_HOOK and not PG_SH <= page < PG_ART:
            want['page %d' % page] = list(data), [int(v) for v in st['pages'].get(page, ())]
    out = []
    for name, (a, b) in want.items():
        d = [i for i in range(PAGE) if i >= len(b) or a[i] != b[i]]
        d = [i for i in d if not regs <= i < regs + 20]     # not-address: the register block, written by the stub
        out += [(name + ' is not the model\'s', len(d), ['%04X' % i for i in d[:6]])] if d else []
    which = q.syms['which'] - ORG
    if alt[ORG + which] or not st['pages'][PG_HOOK][which]:
        out.append(('the hooks cannot tell the ROM from their page', alt[ORG + which]))
    return out


# ---- painting -----------------------------------------------------------------------------------------------------------
def nex_peek(nex):
    """A built .nex -> the game's memory with the figures' pictures as they were (the build keeps them for the panel)."""
    from . import recolour as rc
    have = rc.banks(nex)
    ram = bytearray(bytes(hwaddr.BANK_SIZE) + bytes(have[5]) + bytes(have[2]) + bytes(have[0]))
    true = b''.join(bytes(have.get(PG_TRUE // 2 + k) or b'') for k in range(2))[:3 * PAGE]
    if len(true) == 3 * PAGE:                               # the sprite build
        ram[3 * PAGE:6 * PAGE] = true                       # not-address: 0x6000-0xBFFF
    return bytes(ram).__getitem__


def colour_identity(peek):
    b = hashlib.md5()
    for kind, n, a, w, h, _k in listed(load_profile()):
        b.update(repr((kind, n, w, h, bytes(peek(a + 2 + i) for i in range(2 * w * h)))).encode())
    return {'schema': 1, 'game': GAME, 'engine': GAME, 'keys': 'inside-outing-bytes-1: kind:picture:line:byte', 'inputs': b.hexdigest(),
            'geometry': None}


# the colours a "figures" section names, 1-15: 1 = the kind's own body, 2 = its inside, 3 = its outline's own, then black, white, dark white,
# red, orange, yellow, green, dark green, cyan, blue, magenta, dark magenta
PAINTS = (None, BLACK, BLACK, BLACK, 0xFF, DARK_WHITE, 0xE0, 0xF0, 0xFC, 0x1C, 0x14, 0x1F, 0x03, 0xE7, 0xA2)        # not-address: RRRGGGBB


def _hook_bank(nex):
    from . import recolour as rc
    bank, y = bytearray(rc.banks(nex).get(PG_HOOK // 2) or b''), Patch(cmap={}).syms
    at = y['pal'] - ORG
    if not bank or bank[at] != TRANS or bank[at + ENTRY['hero', 'inside']] == TRANS or bank[at + 255] != TRANS:           # not-address: entries
        raise ValueError('not an Inside Outing sprite build')
    return bank, at


def dress_figures(nex, rules):
    """A paint file's "figures" section on a built sprite .nex: every kind's body, inside and outline are palette entries of its own."""
    from . import figpaint, recolour as rc
    bank, at = _hook_bank(nex)
    if any(':' in k for k in rules):
        raise ValueError('figures: a whole kind takes a colour here; one picture is painted byte by byte ("entries")')
    for k in KINDS:
        rule = figpaint.rule_for(rules, k)
        for part, name in zip(PARTS, ('body', 'inside', 'outline')):
            if name in rule:
                new = (BODY[k] if rule[name] == 1 else PAINTS[rule[name] - 1]) if rule[name] else None
                bank[at + ENTRY[k, part]] = new if new is not None else TRANS if part == 'outline' else BLACK
                if part == 'outline':
                    bank[at + ENTRY[k, part] - 3] = bank[at + ENTRY[k, part]]
    return rc.splice(nex, {PG_HOOK // 2: bytes(bank)})[0]


def recolour(nex, cmap):
    """Built sprite .nex bytes + colour map -> (new .nex bytes, info). Only pictures, their places and the palette change."""
    from .recolour import splice
    bank, at = _hook_bank(nex)
    p = Patch(outline=bank[at + ENTRY['hero', 'outline']] != TRANS, cmap=cmap).make(nex_peek(nex))
    banks = banked(PG_ART, p.art)
    banks[PG_HOOK // 2] = p.page + bytes(bank[PAGE:])
    out, changed = splice(nex, banks)
    kinds = {'%s:%d' % (k, n): (w, h) for k, n, _a, w, h, _q in listed(p.prof)}

    def hit(key):
        k = key.split(':')
        z = kinds.get(':'.join(k[:2]))
        return len(k) == 4 and z and k[2].isdigit() and k[3].isdigit() and int(k[2]) < z[1] and int(k[3]) < z[0]            # not-address: a small number
    used = sum(1 for k in cmap if hit(k))
    return out, {'banks changed': changed, 'map entries used': used, 'map entries ignored': len(cmap) - used}


# ---- the machines -------------------------------------------------------------------------------------------------------
RIX, RIY, RSP, RI, RR, RPC, RT = 8, 10, 12, 14, 15, 24, 25      # not-address: SkoolKit's register numbers
MAIN = tuple(range(12)) + tuple(range(16, 24))          # AF, BC, DE, HL, IX, IY and the second set
CMP = MAIN + (RSP, RI, RR)                              # every register, R included
STOPAT = 0x5BFC                                         # not-address: a return address of a unit case, never run
FAST28 = 6.4                                            # 28 MHz with memory that waits: what the hooks count with
STRIDE = 40                                             # not-address: every so many windows the painter's hooks run too
SHOTS = (hwaddr.SCREEN, hwaddr.SCREEN + hwaddr.SCREEN_SIZE)
COPIES = tuple(S(n) for n in ('object.copy', 'second_object_copy', 'strip.copy'))
PAINTERS = tuple(S(n) for n in ('call_painter', 'loose_painter'))
ROOMS = tuple(S(n) for n in ('strips.right', 'strips.left'))
LIST = S('free.list')
W0 = S('window')
OBJ = {k: S('obj.' + k) for k in ('flags', 'left', 'right', 'top', 'bottom', 'side', 'picture', 'line')}


def _np():
    import numpy
    return numpy


class Mem(list):
    """64K; a write to slot 0 or 1 is lost while the ROM stands there."""
    nx = None

    def __setitem__(self, a, v):
        if a.__class__ is int and a < hwaddr.SCREEN and self.nx is not None and self.nx.slot[a >> 13] == 0xFF:       # not-address: the ROM
            self.nx.c['a hook writes into the ROM: lost on the machine!'] += 1
            return
        list.__setitem__(self, a, v)


class Next(hooklib.NextModel):
    """Slots 0, 1 and 6; the rest is the game's."""

    def __init__(self, sim, pages, **k):
        self.pages, self.slot = pages, [0xFF, 0xFF, None, None, None, None, 0, 1]           # not-address: the ROM
        hooklib.NextModel.__init__(self, sim, fast=FAST28, **k)
        sim.memory.nx = self

    def put(self, s, v):
        m = self.sim.memory
        if v == self.slot[s]:
            return
        z = slice(s * PAGE, s * PAGE + PAGE)
        own = ('rom', s) if self.slot[s] == 0xFF else self.slot[s]                          # not-address: the ROM
        self.pages[own] = list.__getitem__(m, z)            # what was written stays
        p = ('rom', s) if v == 0xFF else v                  # not-address: the ROM
        for t in (0, 1, 6):                                 # not-address: the page stands in another slot too: what is there now
            if t != s and self.slot[t] == p:
                self.pages[p] = list.__getitem__(m, slice(t * PAGE, t * PAGE + PAGE))
        if p not in self.pages:
            self.c['an unknown page %s in slot %d!' % (v, s)] += 1
            return
        list.__setitem__(m, z, self.pages[p])
        self.slot[s] = v

    def nextreg(self, reg, v):
        if reg - hwaddr.NR_MMU0 in (0, 1, 6):               # not-address: slots
            self.put(reg - hwaddr.NR_MMU0, v)
        hooklib.NextModel.nextreg(self, reg, v)


class Machine:
    """The build: its real hooks and pages; the game's memory is given for every window."""

    def __init__(self, patch, speed=0):
        from .build import rom48
        from .sk import rw_simulator
        rom = rom48()
        self.patch, self.caller, self.y = patch, speed, patch.syms
        m = Mem(list(rom[:hwaddr.BANK_SIZE]) + [0] * (ALL - hwaddr.SCREEN))
        self.sim = rw_simulator()(m, dict())
        self.sim.low_writes = True
        self.mem, self.R, self.bad = self.sim.memory, self.sim.registers, []
        lo, hi = patch.altrom
        alt = list(rom[ORG:lo]) + list(patch.page[lo - ORG:hi - ORG]) + list(rom[hi:ORG + PAGE])
        ram = list(patch.page)
        pages = {PG_L2 + i: [0] * PAGE for i in range(6)}
        pages.update({PG_SH + i: [0x55] * PAGE for i in range(6)})
        pages.update({PG_ART + i: list(p) for i, p in enumerate(patch.art)})
        pages.update({PG_TRUE + i: list(p) for i, p in enumerate(patch.true)})
        pages.update({('rom', 0): list(rom[:PAGE]), ('rom', 1): alt, PG_HOOK: ram, 0: None, 1: None})
        m[ORG:ORG + PAGE] = alt
        self.nx = Next(self.sim, pages, speed=speed)
        self.list = [0] * 128                               # not-address: the noted objects

    def load(self, mem, regs, screen=None):
        """mem: 64K of the game, its figure pictures emptied; screen: the build's own."""
        m = self.mem
        list.__setitem__(m, slice(hwaddr.SCREEN, ALL), list(mem[hwaddr.SCREEN:ALL]))
        if screen is not None:
            list.__setitem__(m, slice(*SHOTS), list(screen))
        for a, _o, new in self.patch.sites:
            list.__setitem__(m, slice(a, a + 3), list(new))
        list.__setitem__(m, slice(LIST, LIST + 128), self.list)                             # not-address: its length
        self.R[:RT] = [int(v) for v in regs[:RT]]

    def var(self, name, n=1):
        a, nx = self.y[name] - ORG, self.nx
        p = self.mem[ORG:ORG + PAGE] if nx.slot[1] == PG_HOOK else nx.pages[PG_HOOK]
        return sum(p[a + i] << 8 * i for i in range(n))

    def interrupt(self):
        R, ops, m = self.R, self.sim.opcodes, self.mem
        sp, back, entry, end = R[RSP], R[RPC], S('interrupt.entry'), S('interrupt.rest')
        fast = self.nx.slot[1] == PG_HOOK
        R[RSP] = sp - 2 & 0xFFFF                            # not-address: 16 bits
        m[R[RSP]], m[R[RSP] + 1] = back & 255, back >> 8
        R[RPC], R[26] = entry, 0                            # not-address: the interrupt flag
        for _n in range(400000):                            # not-address: an instruction budget
            if R[RPC] == back and R[RSP] == sp:
                break
            if R[RPC] == end and fast and self.nx.nr[7] & 3 != self.caller:
                self.bad.append('interrupt: the music plays at speed %d' % (self.nx.nr[7] & 3))
            if R[RPC] == end and self.nx.slot[6] != 0:
                self.bad.append('interrupt: the music without the game\'s memory')
            ops[m[R[RPC]]]()
        else:
            self.bad.append('interrupt: the handler does not come back')

    def run(self, stop, sp, limit=8000000, inject=None):
        """On to stop with this stack pointer -> T at 3.5 MHz, or None."""
        R, ops, m, nx = self.R, self.sim.opcodes, self.mem, self.nx
        t0 = nx.now()
        for n in range(limit):
            pc = R[RPC]
            if pc == stop and R[RSP] == sp:
                self.steps = n
                return nx.now() - t0
            if n == inject:
                self.interrupt()
            ops[m[pc]]()
        return None

    def picture(self, raw=False):
        """Layer 2: 192 x 256 palette entries. raw False: an outline the ring put (entry 0 of a kind) reads as the outline."""
        np, nx = _np(), self.nx
        a = np.array([nx.pages[PG_L2 + i] for i in range(6)], np.uint8).reshape(192, 256)
        return a if raw else np.where((a != 0) & (a & 15 == 0), a | 3, a)


ROW = [((y & 0xC0) << 5) | (y & 7) << 8 | (y & 0x38) << 2 for y in range(192)]          # not-address: the screen's lines


def lit(screen):
    np = _np()
    a = np.frombuffer(bytes(screen), np.uint8)
    return np.unpackbits(a[np.array(ROW)[:, None] + np.arange(32)], axis=1).astype(bool)


class Pair:
    """The original's windows and the build's, one after the other. The truth is the original's own screen."""

    def __init__(self, patch, screen, speed=0):
        self.patch, self.b = patch, Machine(patch, speed)
        self.c, self.why = collections.Counter(), []
        self.times, self.worst = [0, 0.0], [0, 0]
        self.bare = bytes(screen)                           # the screen without figures
        np = _np()
        self.art = {q: np.array(p, np.uint8) for q, p in patch.pictures.items()}
        self.turn = {q: p[:, ::-1] for q, p in self.art.items()}
        self.when = collections.Counter()                   # an object's last window in this room
        self.place = {}                                     # ... where it stood then
        self.span = {}                                      # ... and its columns
        self.inject = None                                  # an interrupt behind so many instructions of every window
        self.right = True                                   # the way the strips of a new room go
        self.odd = np.zeros((192, 256), bool)               # where the original's screen holds a dot of a fault of its own (window())
        self.age = np.zeros((192, 256), int)                # for so many passes
        self.seen = np.zeros((192, 256), bool)              # what a window has shown so far (a recording may begin inside one)
        self.on_show = [], []                               # the last pass's figures on show, those of them with their dots

    def fail(self, what, info=''):
        self.why.append((what, info))

    def layer(self, mem, i, hero):
        """Object i as a layer: (its dots, first column, first line, kind), None: nothing the build knows."""
        k, flags = mem[OBJ['picture'] + i], mem[OBJ['flags'] + i]
        c = self.patch.page[self.patch.syms['pics'] - ORG + 8 * k]                          # not-address: a row's length
        if not c or c > 1 and not flags & 16:
            return None
        kind = 'furniture' if c == 1 else KINDS[(c >> 4) - 1]
        kind = 'man' if kind == 'hero' and i != hero else kind
        p = (self.turn if flags & 2 else self.art)[kind, k]
        side, top = mem[OBJ['side'] + i], mem[OBJ['line'] + i]
        m = int(kind != 'furniture')
        if flags & 2:
            side = side - p.shape[1] + 2 * m & 255
        side -= 256 * (side > mem[OBJ['left'] + i])         # not-address: a byte
        top -= 256 * (top > mem[OBJ['top'] + i])            # not-address: a byte
        return p, side + 8 - m, top - m, kind

    def expect(self, mem, order, x0, x1, y0, y1, but=None):
        """The window x0 .. x1 - 1, y0 .. y1 - 1 of Layer 2, put together anew. but (for the ring): a figure placed
        after this one's last window ends where its own window ended: no window has painted more of it. -> (entries, [kinds])"""
        np = _np()
        out, kinds = np.zeros((y1 - y0, x1 - x0), np.uint8), []
        for i in order:
            q = self.layer(mem, i, mem[S('hero.number')])
            if not q or q[3] == 'furniture' and not kinds:
                continue
            p, x, y, kind = q
            a, b, t, e = max(x, x0), min(x + p.shape[1], x1), max(y, y0), min(y + p.shape[0], y1)
            left, right = mem[OBJ['left'] + i], mem[OBJ['right'] + i]
            if but is not None and i != but and kind != 'furniture' and right - left != p.shape[1] - 2 and self.when[i] > self.when[but]:
                if mem[OBJ['flags'] + i] & 2:
                    a = max(a, self.span[i][0])
                else:
                    b = min(b, self.span[i][1])
            if a >= b or t >= e:
                continue
            kinds.append(kind)
            z, d = out[t - y0:e - y0, a - x0:b - x0], p[t - y:e - y, a - x:b - x]
            z[d > 0] = d[d > 0]
        return out, kinds

    def window(self, pre, regs, post, after, order, site, orig_t, truth, loose=0, full=None, inject=None, whole=None, beside=None):
        """One window. pre: 64K before the copy as the emptied pictures leave it (its screen: the bare one); regs there; post: the
        original's registers behind the copy; after: the 64K behind the copy of the emptied run; order: the objects painted;
        orig_t: the original's time of the copy; truth: the original's screen behind it. full: (64K, registers, time) at the start
        of the window: the painter's hooks run too. whole: the original's screen with the window painted from settled figures (Watch.odd):
        there the original's own shows an object with two pictures at once, and the build is held against this one. beside: (order,
        a figure among them?): what the original's own code paints, and in what order, for the window and the dot round it, when an
        object stands right beside the window (Watch.wide): it is not in order, yet the ring round the window lies on it."""
        np, B, c = _np(), self.b, self.c
        was = B.picture(True)
        put = (was != 0) & (was & 15 == 0)                  # outline dots the ring put where nothing was
        was = np.where(put, was | 3, was)
        strip = site == S('strip.copy')
        if full:
            B.load(full[0], full[1], self.bare)
            t = full[2]
        else:
            B.list = list(order)[:127] + [0] * (127 - len(order)) + [len(order)]            # not-address: the list's length
            regs = list(regs)                               # the painter's hooks have fetched 6 more for each object
            regs[RR] = regs[RR] & 128 | regs[RR] + 6 * len(order) & 127                     # not-address: R counts in 7 bits
            B.load(pre, regs, self.bare)
            t = orig_t
        x0, x1, _b0, _b1, y0, y1 = pre[W0:W0 + 6]           # not-address: the window's bytes
        x0, x1 = x0 + 8, x1 + 8
        owed = B.var('v_debt', 2)
        inject = self.inject if inject is None else inject
        try:
            tb = B.run(site + 3, post[RSP], inject=inject)
        except z80n.Z80NError:                              # a broken build ran into data
            tb = None
        if tb is None:
            return self.fail('a window does not end')
        if not full:
            tb += 49 * len(order) + 165 * loose             # not-address: T of the painter's hooks (measured in the full runs)
        B.list = B.mem[LIST:LIST + 128]                     # not-address: its length
        for r in CMP:
            if B.R[r] != post[r] and not (inject is not None and r == RR):
                self.fail('register differs', '%d: %02X %02X' % (r, B.R[r], post[r]))
        if B.nx.slot[:2] != [0xFF, 0xFF] or B.nx.slot[6] or B.nx.nr[7] & 3 != B.caller:     # not-address: the ROM
            self.fail('the hook leaves other pages or another speed', (list(B.nx.slot), B.nx.nr[7] & 3))
        for k in [k for k in B.nx.c if k.endswith('!')]:
            self.fail(k.rstrip('!'))
            del B.nx.c[k]
        self.why += [(w, '') for w in B.bad]
        B.bad = []
        # memory: the emptied run's own, with the bare screen
        got, sp = bytes(B.mem[hwaddr.SCREEN:ALL]), regs[RSP]
        want = bytearray(after[hwaddr.SCREEN:ALL])
        for a, _o, new in self.patch.sites:
            want[a - hwaddr.SCREEN:a - hwaddr.SCREEN + 3] = new
        same = lambda a, n: want.__setitem__(slice(a - hwaddr.SCREEN, a - hwaddr.SCREEN + n), got[a - hwaddr.SCREEN:a - hwaddr.SCREEN + n])
        same(LIST, 128)                                     # not-address: the list's length
        same(sp - 80, 80)                                   # not-address: what lies under the stack
        if got != bytes(want) and inject is None:
            d = [i + hwaddr.SCREEN for i in range(len(want)) if got[i] != want[i]]
            self.fail('memory differs', '%d: %s' % (len(d), ['%04X %02X %02X' % (i, got[i - hwaddr.SCREEN], want[i - hwaddr.SCREEN]) for i in d[:4]]))
        self.bare = bytes(after[slice(*SHOTS)])
        self.times[0] += t
        self.times[1] += tb
        self.worst = [min(self.worst[0], tb - t), max(self.worst[1], tb - t)]
        if tb < t - 40 - owed and inject is None and not B.caller:           # not-address: T; a round of the wait and what the time's sums leave over
            self.fail('a window is shorter than the original\'s', (tb, t, owed))
        if abs(B.var('v_want', 2) + 17 - orig_t) > 3:              # not-address: with the CALL
            self.fail('the copy\'s time is worked out wrong', (B.var('v_want', 2), orig_t))
        if B.var('v_lost'):
            self.fail('more layers than the list holds')
        now = B.picture()
        c['windows'] += 1
        c['strips'] += strip
        c['windows with the painter\'s hooks'] += bool(full)
        # Layer 2 in the window: every entry
        e, kinds = self.expect(pre, order, x0, x1, y0, y1)
        z = (slice(y0, y1), slice(x0, x1))
        g = now[z]
        same_ = np.where(e == HOLE, 0, e) == np.where(g == HOLE, 0, g)
        if strip:                                           # an outline dot of the strip before may stay in the first column
            near = np.zeros_like(same_)
            near[:, 0 if self.right else -1] = True
            stay = near & (e == 0) & (g & 15 == 3)
            c['outline dots kept beside a strip'] += int(stay.sum())
            same_ |= stay
        if not same_.all():
            yy, xx = np.argwhere(~same_)[0]
            self.fail('Layer 2 in the window', '%d dots, first %d,%d: %02X for %02X; order %s' % (
                (~same_).sum(), x0 + xx, y0 + yy, g[yy, xx], e[yy, xx], list(order)))
        c['most layers'] = max(c['most layers'], len(kinds))
        c['figure dots compared'] += int(((e > 0) & (e != HOLE)).sum())
        # outside it: the outline of the window's own object only, a dot round it (a strip: one column on both sides)
        out = now != was
        out[z] = False
        if out.any():
            ys, xs = np.nonzero(out)
            if xs.min() < x0 - 1 or xs.max() > x1 or ys.min() < y0 - 1 or ys.max() > y1:
                self.fail('dots outside the window change', '%d' % out.sum())
            v = now[out]
            if (strip and ((v != 0) & (v & 15 != 3)).any()) or (not strip and ((was[out] != 0) & (was[out] != HOLE) & (was[out] & 15 != 3)).any()):
                self.fail('other dots than outlines change outside the window', sorted(set(v.tolist())))
            new = ((was[out] == 0) | (was[out] == HOLE)) & (v != 0) & (v != HOLE) & (v & 15 != 3)
            if new.any():                                   # a figure whose own window has not come yet
                self.fail('a dot of a figure is put outside the window', sorted(set(v[new].tolist())))
            c['outline dots outside a window'] += int((v != 0).sum())
        if strip:
            self.when.clear()
            self.place.clear()
        for i in order:
            k = pre[OBJ['picture'] + i]
            if not self.patch.page[self.patch.syms['pics'] - ORG + 8 * k]:                  # not-address: a row's length
                self.fail('a picture the table does not hold', k)
        own = self.layer(pre, regs[0], pre[S('hero.number')]) if not strip else None
        if own and own[3] in self.patch.ring:
            line, t = ENTRY[own[3], 'outline'], max(0, y0 - 1)
            area = x0 - 1, x1 + 1, t, min(192, y1 + 1)
            ring, _k = self.expect(pre, beside[0] if beside else order, *area)
            z2 = (slice(t, min(192, y1 + 1)), slice(x0 - 1, x1 + 1))
            free = (was[z2] == 0) | (was[z2] == HOLE) | (was[z2] == line)
            free[y0 - t:y1 - t, 1:-1] = False
            boxed = self.expect(pre, beside[0] if beside else order, *area, but=regs[0])[0]
            bad = free & ((ring == line) != (now[z2] == line)) & ((boxed == line) != (now[z2] == line))
            if beside and not beside[1]:                    # furniture beside it: an outline may stand on it (a known limit)
                bad &= (self.expect(pre, order, *area)[0] == line) != (now[z2] == line)
            stood = was[z2] == line                         # an outline taken away leaves what stands behind it, no gap in a figure
            stood[y0 - t:y1 - t, 1:-1] = False
            ring = np.where((ring == line) & (now[z2] == line), ring, boxed)
            back = np.where((ring == HOLE) | put[z2] & (ring != line), 0, ring)      # put over nothing: nothing comes back
            wrong = stood & (back != np.where(now[z2] == HOLE, 0, now[z2]))
            if beside and not beside[1]:
                wrong &= now[z2] != line
            bad |= wrong
            # whatever the order says: where an outline went, the original's own screen is to be seen
            r = now[z2]
            gone = stood & (r != line) & self.seen[z2] & ~self.odd[z2]
            gone &= (r == 0) | (r == HOLE) | (r & 15 != 3)  # another figure's outline covers the picture as everywhere
            gone &= np.where((r == 0) | (r == HOLE), lit(self.bare)[z2], r & 15 == 1) != lit(truth)[z2]
            last = np.zeros_like(gone)                      # columns the original's painter never paints (notes: faults), the build does
            for i in beside[0] if beside else order:
                q = self.layer(pre, i, pre[S('hero.number')])
                if q and q[3] != 'furniture':
                    a, b, y = q[1] + 1, q[1] + q[0].shape[1] - 1, q[2] - t                  # the picture's columns
                    if pre[OBJ['flags'] + i] & 2:
                        b = b - q[0].shape[1] + 3 & ~7      # not-address: dots of a byte
                    else:
                        a = b - 1 + 7 & ~7                  # not-address: dots of a byte
                    last[max(0, y):max(0, y + q[0].shape[0]), max(0, a - x0 + 1):max(0, b - x0 + 1)] = True
            last &= gone & (r != 0) & (r != HOLE)
            self.odd[z2] |= last                            # ... as in a window; it stays wrong there until one covers it
            self.age[z2] = np.where(last, 0, self.age[z2])
            c['dots of a picture\'s last column the original leaves out'] += int(last.sum())
            gone &= ~last
            gone[:, :max(0, 9 - x0)] = gone[:, max(0, 249 - x0):] = False                   # not-address: outside the game's view
            c['windows with an object right beside them'] += bool(beside)
            if gone.any():
                self.fail('an outline that went leaves another picture than the original\'s', '%d dots, first %s' % (
                    gone.sum(), (np.argwhere(gone)[0] + (t, x0 - 1))[::-1].tolist()))
            c['outline dots taken away over a figure'] += int((stood & (ring != line) & (ring != 0) & (ring != HOLE)).sum())
            c['outline dots round a window compared'] += int((free & (ring == line)).sum())
            if bad.any():
                self.fail('the outline round the window', '%d dots (%s)' % (bad.sum(), own[3]))
        if not strip:
            i = regs[0]
            box = [pre[OBJ[k] + i] for k in ('left', 'right', 'top', 'bottom')]
            place = box, pre[OBJ['flags'] + i] & 2
            # another step at the same place, no more than the box painted: beyond it all stays as older windows left it
            if self.place.get(i) != place or [x0 - 8, x1 - 8, y0, y1] != box or own and own[3] in self.patch.ring:
                self.when[i], self.span[i], self.place[i] = c['windows'], (x0, x1), place
        # what is seen: the bare room with Layer 2 over it is the original's screen, but for the outline
        o, bare = lit(truth), lit(self.bare)
        right = o if whole is None else lit(whole)
        part = g & 15
        see = np.where((g == 0) | (g == HOLE), bare[z], part == 1)
        ring = (part == 3) & (g != 0)
        off = (see != right[z]) & ~ring
        edge = np.zeros_like(off)                           # the original's painter leaves a picture's last column out when it falls
        for q in (self.layer(pre, i, pre[S('hero.number')]) for i in order):                # on a byte of its own; the build draws it
            if q:
                m = int(q[3] != 'furniture')
                for x in (q[1] + m - x0, q[1] + q[0].shape[1] - 1 - m - x0):
                    if 0 <= x < edge.shape[1]:
                        edge[:, x] = True
        edge &= off & (g != 0)
        c['dots of a picture\'s last column the original leaves out'] += int(edge.sum())
        off &= ~edge
        if off.any():
            yy, xx = np.argwhere(off)[0]
            self.fail('the picture is not the original\'s', '%d dots, first %d,%d entry %02X; order %s' % (
                off.sum(), x0 + xx, y0 + yy, g[yy, xx], list(order)))
        # dots the original's screen has wrong stay there until a window covers them: whole() knows them by this map
        self.seen[z] = True
        self.odd[z] = (see != o[z]) & ~ring
        self.age[z] = 0
        if whole is not None:
            wrong = right[z] != o[z]
            c['windows with a figure the original paints with two pictures'] += 1
            c['... their dots'] += int(wrong.sum())
            c['... most in a window'] = max(c['... most in a window'], int(wrong.sum()))
        c['outline dots that cover the room'] += int((ring & right[z]).sum())
        body = (part == 1) & (g != 0) & (g != HOLE)
        if body.any():
            q = np.pad(body, ((y0 % 8, -y1 % 8), (x0 % 8, -x1 % 8)))
            c['visible colour cells'] += int(q.reshape(q.shape[0] // 8, 8, q.shape[1] // 8, 8).any(axis=(1, 3)).sum())
        return kinds

    def kind_at(self, mem, i):
        return self.patch.page[self.patch.syms['classes'] - ORG + int(mem[OBJ['picture'] + i])]

    def whole(self, mem, screen):
        """A pass of the game: every figure it shows has its dots; the whole picture is the original's but for outlines."""
        np, c = _np(), self.c
        e, o, bare = self.b.picture(), lit(screen), lit(self.bare)
        part = e & 15
        see = np.where((e == 0) | (e == HOLE), bare, part == 1)
        off = (see != o) & ~((part == 3) & (e != 0) & (e != HOLE))
        off[:, :8] = off[:, 248:] = False                   # outside the game's view
        off &= self.seen
        self.age += self.odd
        c['most passes a wrong dot of the original stays'] = max(c['most passes a wrong dot of the original stays'], int((self.age * off).max()))
        off = off & ~self.odd
        miss = off & ((e == 0) | (e == HOLE))
        c['passes'] += 1
        n = shown = 0
        on, have = [], []
        for i in range(1, mem[S('objects')]):
            if not mem[OBJ['right'] + i] or not mem[OBJ['flags'] + i] & 16 or not self.kind_at(mem, i):
                continue
            q = self.layer(mem, i, mem[S('hero.number')])
            if not q:                                   # on show by the game's memory, the build has no picture for it
                on.append(i)
                continue
            p, x, y, kind = q
            shown += 1
            z = (slice(max(0, y), max(0, y + p.shape[0])), slice(max(8, x), max(8, min(248, x + p.shape[1]))))
            gone = not (e[z] >> 4 == KINDS.index(kind) + 1).any() and miss[z].any()
            n += bool(gone)
            if e[z].size:                               # none: wholly outside the view, so not on show
                on.append(i)
                have += [] if gone else [i]
        self.on_show = on, have
        c['most figures on show'] = max(c['most figures on show'], shown)
        c['figures on show'] += shown
        if n:
            self.fail('a figure on show has no dots', n)
        if off.any():
            self.fail('the picture at the end of a pass', '%d dots, first %s' % (off.sum(), np.argwhere(off)[0][::-1].tolist()))
        return off


class Watch:
    """What is done at the stops of the original's run, the recording's or a unit case's."""
    loose, busy, frame, pair, first = 0, None, 0, None, None

    def __init__(h, patch, stride=STRIDE, collect=0, begin=0, sink=None):
        from . import designsim
        h.patch, h.stride, h.collect, h.begin, h.sink, h.wait = patch, stride, collect, begin, sink, bool(begin)
        h.order, h.c, h.ex, h.states, h.sim = [], collections.Counter(), collections.defaultdict(list), [], designsim
        h.inter = {a + k for a, old, _n in patch.sites if old[0] == CALL for k in (1, 2)}
        h.seen = spritecheck.Passes()
        h.live = {S('compose'), S('pass.start'), *(ROOMS if begin else ()), *PAINTERS, *COPIES, *(a + 3 for a in COPIES), *h.inter}

    def take(h):
        for what, info in h.pair.why:
            h.c[what + '!'] += 1
            if len(h.ex[what]) < 4:                       # not-address: examples kept
                h.ex[what].append((h.frame, info))
        h.pair.why = []

    def second(h, m):
        """The same state with the emptied pictures and the bare screen."""
        q = m.copy()
        q.keys_idle()
        for a, n in h.patch.blank:
            q.poke(a, *(b'\0\xFF' * n))
        at = q.ph(hwaddr.SCREEN)
        q.block[at:at + hwaddr.SCREEN_SIZE] = h.pair.bare
        return q

    def paint(h, q, ends, sp):
        """The game's own code from the start of a window to one of these places, at this stack pointer. -> the objects painted"""
        calls, seen = [], []

        def at(z, p):                                   # an icon of the panel gets its true picture for the call, as the build does
            if p in PAINTERS:
                i = z.reg('a')
                seen.append(i)
                if p == PAINTERS[1] and h.pair.kind_at(z.view(), i):
                    a = entry(z.peek, z.peek(OBJ['picture'] + i))[0]                       # the whole bitmap, by its own two bytes
                    w, hh = z.peek(a), z.peek(a + 1)
                    true = [h.first[0].peek(a + 2 + k) for k in range(2 * w * hh)]
                    z.poke(a + 2, *true)
                    calls.append((a, w * hh))
            elif p == PAINTERS[1] + 3 and calls:
                a, k = calls.pop()
                z.poke(a + 2, *(b'\0\xFF' * k))
            return p in ends and z.reg('sp') == sp
        try:
            for _k in range(400):                       # not-address: a budget
                q.run(20000, {*ends, *PAINTERS, PAINTERS[1] + 3}, at)                       # not-address: fetches a slice
            h.c['the painter does not end!'] += 1
        except h.sim._Stop:
            pass
        return seen

    def odd(h):
        """The game changes a figure's number and side (new) and places it when its own window is drawn (old picture, box and side
        until then). A window between the two is painted with the columns of the new and the dots of the old: columns that are not the
        picture's, a figure out of its place. -> the pokes that settle every such figure of this window as it was placed last"""
        z, new = h.first[0], []
        wide = lambda k: z.peek(entry(z.peek, k & 255)[1] + 2) - 1 & 0xF8                   # not-address: whole bytes, as the painter
        for i in dict.fromkeys(h.order):
            f, n, k = (z.peek(at + i) for at in (OBJ['flags'], S('obj.number'), OBJ['picture']))
            if not f & 16 or not h.pair.kind_at(z.view(), i):                               # not-address: flags
                continue
            if (f >> 7 ^ f >> 1) & 1 or wide(n + (f >> 6 & 1)) != wide(k):                    # not-address: flags
                new += [(OBJ['flags'] + i, f & 0x3F | (f & 2) << 6), (S('obj.number') + i, k)]                              # not-address: flags
        return new

    def once_more(h, q, pc):
        """What the build does then, behind the copy of the emptied window: the painter for all but the figures, the copy. -> the 64K"""
        q.poke(S('buffer'), *([0] * 400))               # not-address: its length
        v = q.view()
        loose = [i for i in h.order if h.pair.kind_at(v, i) and not v[OBJ['flags'] + i] & 16]                              # not-address: flags
        steps = [(S('painter'), i) for i in h.order if i in loose or not h.pair.kind_at(v, i)] + [(S('copy'), 0)]
        for at, i in steps:
            k = q.peek(OBJ['picture'] + i)
            a = entry(q.peek, k)[0]
            n = 2 * q.peek(a) * q.peek(a + 1) if at == S('painter') and i in loose else 0
            q.poke(a + 2, *(h.first[0].peek(a + 2 + j) for j in range(n)))                  # an icon's true picture
            q.reg('a', i)
            q.reg('sp', h.sp - 2)
            q.poke(h.sp - 2, pc + 3 & 255, pc + 3 >> 8)                                     # not-address: a return address
            q.reg('pc', at)
            try:
                for _k in range(40):                    # not-address: a budget
                    q.run(20000, {pc + 3}, lambda z, p: z.reg('sp') == h.sp)                # not-address: fetches a slice
            except h.sim._Stop:
                pass
            q.poke(a + 2, *(b'\0\xFF' * (n // 2)))
        return bytes(q.view())

    def wide(h, q, own):
        """Does something stand right beside the window of object own? -> None or (what the original's own code paints for the window
        and the dot round it, in its order, a figure among those beside it?)"""
        v = q.view()
        x0, x1, _a, _b, y0, y1 = [int(v[W0 + i]) for i in range(6)]                         # not-address: the window's bytes
        near = []
        for i in range(1, int(v[S('objects')])):
            a, b, t, e = (int(v[OBJ[k] + i]) for k in ('left', 'right', 'top', 'bottom'))
            if b and (v[OBJ['flags'] + i] & 16 or not h.pair.kind_at(v, i)) and a <= x1 and b >= x0 and t <= y1 and e >= y0 and (a == x1 or b == x0 or t == y1 or e == y0):
                near.append(i)                              # not-address: a flag
        if not near:
            return None
        z, order = q.copy(), []
        z.keys_idle()
        z.poke(W0, max(0, x0 - 1), x1 + 1, 0, 0, max(0, y0 - 1), min(192, y1 + 1))          # not-address: the screen's lines
        z.reg('sp', h.sp - 2)
        z.poke(h.sp - 2, STOPAT & 255, STOPAT >> 8)         # not-address: a byte
        z.reg('a', own)
        z.reg('pc', S('compose'))

        def hit(p, pc):
            if pc in PAINTERS:
                order.append(p.reg('a'))
            return pc == STOPAT
        try:
            for _k in range(80):                            # not-address: a budget
                z.run(20000, {STOPAT, *PAINTERS}, hit)      # not-address: fetches a slice
        except h.sim._Stop:
            return order, any(h.pair.kind_at(v, i) for i in near)
        h.c['the order for the window and its ring does not end!'] += 1
        return None

    def settled(h, z, new, pc):
        """The window painted and copied from the state z with those pokes -> the 64K, the pokes taken back."""
        q = z.copy()
        q.keys_idle()
        old = [(a, q.peek(a)) for a, _v in new]
        for a, v in new:
            q.poke(a, v)
        if h.paint(q, {pc + 3}, h.sp) != h.order:
            h.c['settled figures are painted in another order!'] += 1
        for a, v in old:
            q.poke(a, v)
        return bytes(q.view())

    def hit(h, n, m):
        h.frame, pc = n, m.reg('pc')
        if h.wait:
            if n < h.begin or pc not in ROOMS or m.reg('a') not in (0, 232):              # not-address: the first column, the last
                return
            h.wait = False
        if h.pair is None:
            v = bytes(m.view())
            h.patch.make(v.__getitem__)
            h.pair = Pair(h.patch, v[slice(*SHOTS)])
        if pc in h.inter:
            h.c['jump into a patched instruction!'] += 1
        elif pc == S('compose'):
            h.order, h.loose = [], 0
            h.first = (m.copy(), n, h.sim.T(m), m.fetchno())
            h.q = h.second(m)
        elif pc in PAINTERS:
            i = m.reg('a')
            h.order.append(i)
            h.loose += pc == PAINTERS[1]
        elif pc in COPIES:
            if h.first is None:                         # the recording begins inside the first window
                if not h.pair.c['windows']:
                    return
                h.c['a copy without a window!'] += 1
                return
            h.at_copy(n, m, pc)
        elif pc - 3 in COPIES and h.busy:
            h.behind(n, m)
        elif pc == S('pass.start') and h.pair.c['windows']:
            v = bytes(m.view())
            off = h.pair.whole(v, v[slice(*SHOTS)])
            h.seen.add(n, *h.pair.on_show)
            h.take()
            if h.sink:
                h.sink(n, m, h.pair, off)

    def at_copy(h, n, m, pc):
        q, h.sp = h.q, m.reg('sp')
        again = h.odd() if pc != S('strip.copy') else []
        t0, f0 = h.sim.T(q), q.fetchno()
        h.paint(q, {pc}, h.sp)
        h.c['painted without figures'] += 1
        if n == h.first[1] and (h.sim.T(q) - t0, q.fetchno() - f0) != (h.sim.T(m) - h.first[2], m.fetchno() - h.first[3]):
            h.c['the painter takes another time with the emptied pictures!'] += 1
            h.ex['painter'].append((n, h.sim.T(q) - t0, h.sim.T(m) - h.first[2]))
        q.R[RR] = m.R[RR]                               # an interrupt between counts fetches too
        pre, regs = bytes(q.view()), [int(v) for v in q.R][:RT]
        t1 = h.sim.T(q)
        h.beside = h.wide(q, regs[0]) if pc != S('strip.copy') else None
        try:
            for _k in range(40):                        # not-address: a budget
                q.run(20000, {pc + 3}, lambda z, p: True)                               # not-address: fetches a slice
        except h.sim._Stop:
            pass
        h.again = (again, h.once_more(q.copy(), pc)) if again else None
        h.busy = (pre, regs, bytes(q.view()), h.sim.T(q) - t1, pc, n, [int(v) for v in q.R][:RT])

    def behind(h, n, m):
        pre, regs, after, t, pc, frame, post = h.busy
        h.busy = None
        v = bytes(m.view())
        if frame != n:                                  # an interrupt fell into the original's copy
            h.c['windows with an interrupt in the copy'] += 1
        elif post[:16] != [int(x) for x in m.R][:16]:       # not-address: the second set is the painter's own
            h.c['the copy of the emptied window ends with other registers!'] += 1
            h.ex['copy'].append((n, post, list(m.R)))
        full = None
        if h.stride and h.pair.c['windows'] % h.stride == 0 and h.first[1] == frame == n:
            s, _n, t_, _f = h.first
            w = bytearray(s.view().tobytes())
            h.patch.empty(w)
            full = (bytes(w), [int(x) for x in s.R][:RT], h.sim.T(m) - t_)
        h.pair.right = v[(m.reg('sp') + 8) & 0xFFFF] == S('strip.back') & 255           # not-address: four words down
        whole = None
        if h.again:                                     # the build paints such a window once more
            new, after = h.again
            whole = h.settled(h.first[0], new, pc)[slice(*SHOTS)]
        h.pair.window(pre, regs, post, after, h.order, pc, t, v[slice(*SHOTS)], h.loose, full, whole=whole, beside=h.beside)
        if len(h.states) < h.collect and (pc == COPIES[0]) == bool(len(h.states) % 4) and h.pair.c['windows'] % 23 == 7:       # not-address: a stride
            h.states.append((h.first[0], pc, h.pair.bare))
        h.first = None
        h.take()


def verify(patch, rzx_path, stop=None, collect=0, progress=None, sink=None, stride=STRIDE, begin=0, seen=None):
    """begin: nothing is compared before the first new room from this frame on.
    -> (Counter, examples, states of windows for the unit cases, the Watch: its pair has the times)"""
    h = Watch(patch, stride, collect, begin, sink)
    h.seen = h.seen if seen is None else seen
    each = (lambda n, m: progress(n, h.c) and None) if progress else None
    _m, n, why = h.sim.walk(rzx_path, h.live, h.hit, each=each, last=stop)
    c = h.c
    c['frames'] = n
    if why:
        c['the replay lost its track!'] += 1
        h.ex['replay'].append(why)
    if h.pair:
        c.update(h.pair.c)
    return c, dict(h.ex), h.states, h.pair


def hook_times(checker):
    """(the original's time, the build's) in all windows so far (nexclash.looppace)."""
    return tuple(checker.pair.times) if checker.pair else (0, 0)


# ---- unit cases -----------------------------------------------------------------------------------------------------------------
class Bench:
    """A window or a new room of our own: the original's code on a changed state, its stops watched as in a replay."""

    def __init__(self, patch, state, speed=0, inject=None):
        from . import designsim
        self.sim, self.m, self.site = designsim, state[0].copy(), state[1]
        self.m.keys_idle()
        self.regs = [int(v) for v in self.m.R]
        self.back = [self.m.peek(self.m.reg('sp') + i) for i in range(8)]                    # not-address: the return address and more
        self.w = Watch(patch, stride=1)
        self.w.pair = Pair(patch, state[2], speed)
        self.w.pair.inject = inject
        # an empty room to begin with: no figure on the screen or on Layer 2
        self.m.poke(hwaddr.SCREEN, *([0] * hwaddr.SCREEN_SIZE))
        self.w.pair.bare = bytes(hwaddr.SCREEN_SIZE)

    def clear(self, count=2):
        """No object but those that put() places."""
        self.m.poke(S('objects'), count)
        for i in range(128):                                # not-address: objects
            self.m.poke(OBJ['right'] + i, 0)
            self.m.poke(OBJ['flags'] + i, 0)

    def put(self, i, k, x, y, turned=False, depth=100, sorted_=True):
        """Object i shows picture k with its left end at x, its first line at y (they may lie outside the view), cut as the game cuts."""
        m = self.m
        d = entry(m.peek, k)[1]
        w, h = m.peek(d + 2), m.peek(d + 3)                                 # not-address: dots a line, lines
        m.poke(OBJ['flags'] + i, 0x20 | 0x10 * sorted_ | 0x82 * turned)                     # not-address: flags
        for name, v in (('picture', k), ('left', max(0, x)), ('right', min(240, x + w)), ('top', max(0, y)), ('bottom', min(192, y + h)),
                        ('side', (x + w if turned else x) & 255), ('line', y & 255)):       # not-address: bytes
            m.poke(OBJ[name] + i, v)
        # its place in the room, for the sort: a cube of its own, the nearer the larger the depth
        for a, v in ((S('obj.number'), k), (S('obj.x'), depth), (S('obj.y'), depth), (S('obj.z'), 60), (S('obj.far_x'), depth + 5),
                     (S('obj.far_y'), depth + 5)):
            m.poke(a + i, v)

    def draw(self, x0, x1, y0, y1, own=1):
        """The window x0 .. x1 - 1, y0 .. y1 - 1 of object own, as 0xBC90 leaves it for the painter."""
        m = self.m = self.m.copy()
        m.keys_idle()
        for i, v in enumerate(self.regs[:RT]):
            m.R[i] = v
        m.poke(m.reg('sp'), *self.back)
        m.poke(W0, x0, x1, m.peek(W0 + 2), m.peek(W0 + 3), y0, y1)                          # not-address: the window's bytes
        m.poke(S('buffer'), *([0] * 400))                   # not-address: its length
        m.reg('a', own)
        self.go(m, self.site + 3)
        self.m = m

    def go(self, m, end):
        """From the start of a window (or of a room's strips) to end."""
        sp, stop = m.reg('sp'), []

        def hit(q, pc):
            if pc in self.w.live:
                self.w.hit(1, q)
            if pc == end and q.reg('sp') >= sp:
                stop.append(1)
                return True
            return False
        live = self.w.live | {end}
        try:
            for _n in range(400):                           # not-address: a budget
                m.run(20000, live, hit)                     # not-address: fetches a slice
        except self.sim._Stop:
            pass
        if not stop:
            self.w.c['a case does not end!'] += 1

    def fails(self):
        return {k: v for k, v in list(self.w.c.items()) + list(self.w.pair.c.items()) if k.endswith('!')}

    def layer2(self):
        return self.w.pair.b.picture()


def unit_tests(patch, states, few=False):
    """-> Counter: cases by name, '... FAIL!' and '  why' lines. few: stop at the first failure (a negative control)."""
    c = collections.Counter()

    class Enough(Exception):
        pass

    def done(name, b, more=None):
        bad = b.fails()
        if more:
            bad[more] = 1
        if bad:
            c[name + ' FAIL!'] += 1
            k = sorted(bad)[0]
            c['  %s: %s %s' % (name, k, str(b.w.ex.get(k.rstrip('!')))[:160])] += 1
            if few:
                raise Enough
        else:
            c[name] += 1
    try:
        _cases(patch, states, done, few)
    except Enough:
        pass
    return c


def _cases(patch, states, done, few):
    st = next(s for s in states if s[1] == COPIES[0])
    kinds = {kind: ks for kind, _n, _a, _w, _h, ks in reversed(listed(patch.prof))}
    hero = kinds['hero'][0]

    def bench(**k):
        b = Bench(patch, st, **k)
        b.clear()
        b.m.poke(S('hero.number'), 1)
        return b
    # every picture, both ways, at every place in a byte; cut by the edges of the view
    n = 0
    for kind, _n, _a, w, h, ks in listed(patch.prof):
        for turned in (False, True):
            n += 1
            b = bench()
            if kind == 'man':
                b.m.poke(S('hero.number'), 2)
            x = 96 + n % 8
            b.put(1, ks[0], x, 70, turned)
            b.draw(x, x + 8 * w - n % 5, 70, 70 + h)
            b.put(1, ks[0], x + 3, 68, turned)              # a step: nothing stays behind
            b.draw(x, x + 8 * w + 3, 68, 70 + h)
            q = bench()
            q.m.poke(S('hero.number'), 2 if kind == 'man' else 1)
            q.put(1, ks[0], x + 3, 68, turned)
            q.draw(x, x + 8 * w + 3, 68, 70 + h)
            done('picture turned round' if turned else 'picture', b, 'dots stay behind a step' if (b.layer2() != q.layer2()).any() else None)
    # a number the game draws as a piece of a figure picture (its box smaller than the bitmap): its dots, turned too
    for kind, _n, _a, w, h, k in pieces(st[0].peek, patch.prof):
        if k not in (24, 63, 121):                      # not-address: picture numbers, one of each shape
            continue
        for turned in (False, True):
            for x in (96, 99):                              # not-address: two places in a byte
                b = bench()
                b.put(1, k, x, 70, turned)
                b.draw(x & ~7, (x + 8 * w + 7) & ~7, 70, 70 + h)                # not-address: whole bytes
                done('piece of a picture', b)
    # number or side changed, not yet placed: the original paints dots beside the picture, the build the figure as it was placed last
    for k, turned, flags, number in ((36, False, 0x30, 30), (37, False, 0x70, 30), (36, True, 0xB2, 30), (36, False, 0xB0, 36),            # not-address: pictures, flags
                                     (37, True, 0x32, 30), (30, False, 0x30, 32)):         # not-address: pictures, flags
        b = bench()
        b.clear(4)
        b.put(1, k, 100, 70, turned)
        b.put(2, kinds['gem'][0], 112, 90, depth=140)
        b.put(3, FRONT, 95, 100, depth=60)
        b.m.poke(OBJ['flags'] + 1, flags)
        b.m.poke(S('obj.number') + 1, number)
        b.draw(88, 136, 64, 120, own=2)
        q = bench()
        q.clear(4)
        q.put(1, k, 100, 70, turned)
        q.put(2, kinds['gem'][0], 112, 90, depth=140)
        q.put(3, FRONT, 95, 100, depth=60)
        q.draw(88, 136, 64, 120, own=2)
        done('two pictures at once', b, 'not the figure as it was placed' if (b.layer2() != q.layer2()).any() or b.w.pair.bare != q.w.pair.bare else
             'its fields are not given back' if (b.m.peek(OBJ['flags'] + 1), b.m.peek(S('obj.number') + 1)) != (flags, number) else None)
    # an outline that stood on a figure behind goes: the figure is whole again
    for dx, dy in ((0, 5), (0, -5), (9, 0), (-9, 0)):       # not-address: steps
        for k in (kinds['mouse'][0], kinds['flame'][0]):
            b, q = bench(), bench()
            w, h = 8 * shape(b.m.peek, k)[1], shape(b.m.peek, k)[2]
            for o in (b, q):
                o.clear(3)
                o.put(2, hero, 97, 60)
                o.draw(97, 113, 60, 102, own=2)
            at = 101, 76
            b.put(1, k, *at, depth=60)
            b.draw(at[0], at[0] + w, at[1], at[1] + h)
            for o in (b, q):
                o.put(1, k, at[0] + dx, at[1] + dy, depth=60)
                o.draw(min(at[0], at[0] + dx), max(at[0], at[0] + dx) + w, min(at[1], at[1] + dy), max(at[1], at[1] + dy) + h)
            done('outline off a figure behind', b, 'a gap stays' if (b.layer2() != q.layer2()).any() else None)
    # an outline put on a figure behind by that one's window stays one when the next window begins right under it (thing 58
    # has its outline along the top, five dots)
    b = bench()
    b.clear(3)
    b.put(2, hero, 97, 60)
    b.put(1, TOPPED, 101, 76, depth=60)
    b.draw(101, 109, 76, 90)
    b.draw(97, 113, 60, 102, own=2)
    e = b.layer2()
    b.draw(101, 109, 76, 90)
    done('outline kept beside a window', b, 'a gap beside the window' if (b.layer2() != e).any() else None)
    # (turned round and cut on the right between two bytes the original's painter reads beside the picture: not met in the recording)
    for k in (hero, kinds['mouse'][0], kinds['flame'][0], kinds['thing'][0]):
        for turned in (False, True):
            for x, y in ((-5, 60), (-9, -7), (233, 60), (232, 170), (100, -12), (100, 180), (0, 0), (100, 63)):              # not-address: places
                b = bench()
                b.put(1, k, x, y, turned)
                L = [b.m.peek(OBJ[q] + 1) for q in ('left', 'right', 'top', 'bottom')]
                b.draw(*L)
                done('cut by the view', b)
    # a new room: the 30 strips either way, the figures of the room before go, outlines run on from strip to strip
    for go in (0, 1):
        b = bench()
        b.put(1, hero, 97, 70)
        b.draw(97, 113, 70, 112)
        b.clear(4)
        b.put(1, kinds['flame'][0], 104, 50)                # its left end on a strip's edge: the outline stands in the one beside
        b.put(2, kinds['mouse'][0], 60, 90, True)
        b.put(3, kinds['gem'][0], 20, 120)
        room(b, go)
        q = bench()
        q.clear(4)
        q.put(1, kinds['flame'][0], 104, 50)
        q.put(2, kinds['mouse'][0], 60, 90, True)
        q.put(3, kinds['gem'][0], 20, 120)
        room(q, 1 - go)
        done('new room', b, 'the two ways give different pictures' if (b.layer2() != q.layer2()).any() else None)
    # recorded windows, moved and with an interrupt anywhere; the caller's speed
    for s in states:
        for dx, dy in ((0, 0), (1, 0), (0, 1), (3, 2)):
            if s[1] != COPIES[0] and dx + dy:
                continue
            b = Bench(patch, s)
            x0, x1, _a, _b, y0, y1 = [b.m.peek(W0 + i) for i in range(6)]                   # not-address: the window's bytes
            if s[1] == COPIES[0]:
                b.draw(x0 + dx, min(240, x1 + dx), y0 + dy, min(192, y1 + dy), b.m.reg('a'))               # not-address: the view
            else:
                b.go(b.m, s[1] + 3)
            done('recorded window, moved', b)
    for speed in (1, 2, 3):
        b = bench(speed=speed)
        b.put(1, hero, 99, 70)
        b.draw(99, 115, 70, 112)
        done('caller\'s speed', b)
    # a panel's picture of a thing: on the screen as it is, nothing on Layer 2
    b = bench()
    b.put(1, kinds['gem'][0], 200, 170, sorted_=False)
    b.draw(200, 212, 170, 182)
    done('icon', b, 'the icon is not on the screen' if not any(b.w.pair.bare) or b.layer2().any() else None)
    # furniture in front takes dots away, behind it does not
    for depth, kept in ((60, False), (140, True)):
        b = bench()
        b.clear(3)
        b.put(1, hero, 99, 70)
        b.put(2, FRONT, 95, 80, depth=depth)
        b.draw(99, 115, 70, 112)
        e = b.layer2()[78:114, 100:126]                     # not-address: dots of the window
        done('furniture', b, 'furniture on the wrong side' if (e == HOLE).any() == kept else None)
    # a figure whose own window has not come: the outline round the window beside it puts none of its dots on show
    b = bench()
    b.clear(3)
    b.put(2, hero, 97, 60)
    b.put(1, kinds['mouse'][0], 101, 80, depth=60)
    b.draw(101, 113, 80, 96)
    done('outline beside a figure not drawn yet', b)
    # the ring puts an outline where nothing stands yet; when its object moves on, the figure under it is not put there
    b = bench()
    b.clear(3)
    b.put(2, hero, 97, 60)
    b.put(1, TOPPED, 101, 76, depth=60)
    b.draw(101, 109, 76, 90)
    put = b.layer2()[75, 108:118]                           # not-address: the line above the window (screen = game + 8)
    b.put(1, TOPPED, 101, 80, depth=60)
    b.draw(101, 109, 76, 94)
    after = b.layer2()[75, 108:118]                         # not-address: the line above the window
    done('outline taken back over nothing', b, 'no outline was put there' if not (put & 15 == 3).any() else
         'a dot of the figure under it is there' if ((after != 0) & (after != HOLE)).any() else None)
    # an outline goes on from a thing whose box only ends where the window begins: the game's list for the window has no such thing
    size = lambda k: (st[0].peek(entry(st[0].peek, k)[1] + 2), st[0].peek(entry(st[0].peek, k)[1] + 3))             # not-address: width, lines
    seen = 0
    for third in (None, FRONT, hero):                       # alone; furniture in front of part of it; furniture beside a man in the window
        for k in (kinds['gem'][0], kinds['mouse'][0], kinds['bird'][0]):
            for dx, dy in ((0, 1), (0, -1), (1, 0), (-1, 0)):
                w, h = size(k)
                still = SOLID if third == hero else BESIDE
                a, e = size(still)
                b = bench()
                b.clear(4)
                sx, sy = 100, 80                            # not-address: a place
                b.put(2, still, sx, sy, depth=100)
                x = sx + (a if dx > 0 else -w if dx < 0 else (a - w) // 2)
                y = sy + (e if dy > 0 else -h if dy < 0 else (e - h) // 2)
                if third == FRONT:                          # it ends where the thing ends
                    c, f = size(FRONT)
                    b.put(3, FRONT, sx + (a - c if dx > 0 else 0 if dx < 0 else a // 2), sy + (e - f if dy > 0 else 0 if dy < 0 else e // 2), depth=80)
                elif third:
                    b.put(3, hero, x + (w - 16) // 2, y + (h - 42) // 2, depth=140)                                 # not-address: his middle
                # its window reaches into the thing first, then not any more
                b.put(1, k, x, y, depth=60)
                b.draw(x - (dx > 0), x + w + (dx < 0), y - (dy > 0), y + h + (dy < 0))
                b.put(1, k, x + dx, y + dy, depth=60)
                b.draw(x - (dx < 0), x + w + (dx > 0), y - (dy < 0), y + h + (dy > 0))
                seen += b.w.pair.c['windows with an object right beside them']
                done('outline goes on from a figure right beside the window', b)
    if not seen:
        done('outline goes on from a figure right beside the window', b, 'nothing stood beside a window')
    # an outline goes on from a dot of the man's picture that lies beyond his box: it stays away if no window has painted it
    # since he stands there; if the gem's own last window has, it is there
    w, h = size(kinds['gem'][0])
    for turned, after, wide, step in ((False, True, 0, 0), (True, True, 0, 0), (False, False, 0, 0), (True, False, 0, 0), (False, True, 3, 0),
                                      (True, True, 3, 0), (False, True, 3, 1), (True, True, 3, 1)):
        b = bench()
        b.clear(3)
        b.m.poke(S('hero.number'), 2)
        x, y = 96 + (-1 if turned else 14) - w // 2, 70 + 13 + 1                            # not-address: where that dot stands
        b.put(1, kinds['gem'][0], x, y, depth=100 if after and not step else 40)
        b.draw(x, x + w, y - 1, y + h)
        b.put(2, hero, 96, 70, turned, depth=60)            # not-address: a place
        b.draw(96 - wide, 110 + wide, 70, 112, 2)           # wide: he came from there, his own window paints that dot
        if step:                                            # another step where he stands, his window no more than his box
            b.put(2, STEP, 96, 70, turned, depth=60)        # not-address: a place
            b.draw(96, 110, 70, 112, 2)
        if not after:
            b.draw(x, x + w, y - 1, y + h)
        b.put(1, kinds['gem'][0], x, y + 1, depth=100 if after and not step else 40)
        b.draw(x, x + w, y, y + h + 1)
        done('outline goes on from a dot beyond a box', b)
    good, steps, n = None, 0, 8 if few else 24              # not-address: places in the hook
    for k in [None] + list(range(n)):
        b = bench(inject=None if k is None else int((2 * k + 1) * steps / (2 * n)))
        b.w.stride = 0
        b.put(1, kinds['mouse'][0], 101, 90, True)
        b.draw(101, 117, 90, 105)
        e = b.layer2()
        if k is None:
            good, steps = e, b.w.pair.b.steps
        done('interrupt in the hooks', b, 'an interrupt spoils the picture' if (e != good).any() else None)


STEP = 32                                                   # not-address: another of the hero's pictures, as wide as his first
SOLID = 134                                                 # not-address: number of a piece of furniture without a gap
BESIDE = 59                                                 # not-address: number of a thing with a black edge all round
TOPPED = 58                                                 # not-address: a picture's number
FRONT = 38                                                  # not-address: number of a piece of furniture


def room(b, left):
    """The strips of a new room, by the game's own loop; left: from right to left."""
    m = b.m = b.m.copy()
    m.keys_idle()
    y = b.regs[RSP] - 4                                     # not-address: AF as the loop's own end takes it off, and a return address
    m.reg('sp', y)
    m.poke(y, 0, 0, STOPAT & 255, STOPAT >> 8)              # not-address: a byte
    m.poke(W0 + 4, 0, 192)                                  # not-address: the lines
    m.poke(S('before_room'), 1)
    m.reg('a', 232 if left else 0)
    m.reg('pc', S('strips.left' if left else 'strips.right'))
    b.go(m, STOPAT)
    b.m = m


def negative_patches():
    """-> [(name, broken build)]: each must be caught by the unit cases."""
    poke = lambda *a: Patch(cmap={}, poke=dict(a))
    shifted = Patch(cmap={})
    make = shifted.make

    def one_line(peek):
        make(peek)
        a = shifted.syms['pics'] - ORG + 8 * 12             # not-address: the hero's first picture
        p = bytearray(shifted.page)
        p[a + 5] = p[a + 5] + 18 & 255                      # not-address: it begins a line later
        shifted.page = bytes(p)
        return shifted
    shifted.make = one_line
    lost = Patch(cmap={})
    whole_make = lost.make

    def no_pieces(peek):
        whole_make(peek)
        p = bytearray(lost.page)
        for q in pieces(peek, lost.prof):
            p[lost.syms['pics'] - ORG + 8 * q[5]] = 0       # not-address: a row's length
        lost.page = bytes(p)
        return lost
    lost.make = no_pieces
    unseen = Patch(cmap={})                                 # the replay's count of figures without a sprite must fail with this one
    all_make = unseen.make

    def no_hero(peek):
        all_make(peek)
        p = bytearray(unseen.page)
        p[unseen.syms['pics'] - ORG + 8 * 12] = 0           # not-address: the hero's first picture, its row's length
        unseen.page = bytes(p)
        return unseen
    unseen.make = no_hero
    return [('objects are not noted', poke((('h_paint.neg_note', -1), b'\0'))),
            ('the panel gets no true picture', poke(('o_true', b'\xC9'))),
            ('furniture in front is left out', poke(('thing.neg_front', b'\xC9'))),
            ('the turned picture is not used', poke((('thing.neg_turn', 1), b'\0'))),
            ('an old outline stays round the window', poke(('ring', b'\xC9'))),
            ('an outline ends at the strip', poke(('keep', b'\xC9'))),
            ('the music finds another page in slot 6', poke(('h_int.neg_int', b'\0\0\0\0'))),
            ('R is one off', poke((('f_window.neg_r', 1), b'\5'))),
            ('the copy\'s time is worked out wrong', poke((('wants.neg_time', 1), b'\x98'))),
            ('a picture one line off', shifted), ('a figure with two pictures is not seen', poke(('wider', b'\xC9'))),
            ('an outline taken away leaves a gap', poke((('hdots', 66), b'\xAF'))),
            ('an outline put over nothing brings a figure with it', poke((('hdots', 52), b'\0'))),
            ('a figure beside the window is not looked for', poke(('near', b'\xB7\xC9'))),
            ('the window with its ring is not sorted anew', poke(('wide', b'\xC9'))),
            ('a figure that comes out of the outline is not looked at anew', poke(('ask', b'\xC9'))),
            ('a picture reaches out of its box into the ring', poke(('boxed', b'\xC9'))),
            ('a picture never reaches out of its box into the ring', poke((('boxed.older', 2), b'\0'))),
            ('what a figure\'s own window painted beyond its box is forgotten', poke((('boxed.older', 8), bytes((S('obj.right') >> 8,))))),
            ('a step at the same place counts as a new place', poke((('front', 43), b'\x18'))),
            ('a piece of a picture is not in the table', lost),
            ('a picture of the hero is not in the table', unseen),
            ('an empty dot counts as the old outline', poke((('f_window.neg_old', 1), b'\0')))]


# ---- auto ---------------------------------------------------------------------------------------------------------------
STATE_FRAMES = 1500                             # not-address: a short run takes its states from here
VIS_METHOD = 'the bare room with Layer 2 over it against the original\'s screen, dot for dot'
VIS_ZERO = 'every dot of every figure drawn is compared with its kind\'s own entry'


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : %s (figures on Layer 2, the screen keeps the bare room)' % GAME)
    ok, _p = build(z80, out, name, say)
    say('Colours   : one fixed colour a kind: hero dark white, man, woman, ball and plant bright green, mouse bright cyan, bird dark green, '
        'gem bright magenta, flame and things bright yellow; inside and outline black')
    seen = spritecheck.Passes()
    for r in list(a.rzx or []):
        quick = getattr(a, 'quick', None)
        patch = Patch(cmap={})
        c, ex, states, pair = verify(patch, r, stop=quick, collect=8, seen=seen)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if len(states) < 8:                                 # not-address: states wanted
            states = verify(Patch(cmap={}), r, stop=STATE_FRAMES, collect=8)[2]
        if not quick and not c['figure dots compared']:
            fails['no figure compared: nothing verified'] = 1
        ready = lambda q: q.make(bytes(states[0][0].view()).__getitem__)
        u = unit_tests(ready(patch), states)
        fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
        caught = {nm: any(k.endswith('FAIL!') for k in unit_tests(ready(q), states, few=True)) for nm, q in negative_patches()}
        runchecks.negatives(runchecks.RUN, caught)
        missed = [nm for nm, hit in caught.items() if not hit]
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        say('Unit      : %s; negative controls: %d of %d caught' % (
            ', '.join('%s %d' % (k, v) for k, v in sorted(u.items()) if not k.startswith('  ')), len(caught) - len(missed), len(caught)))
        for k in sorted(u):
            if k.startswith('  '):
                say('           %s' % k[:240])
        cells = c['visible colour cells'] or (quick and u['picture'])
        vc = visiblecheck.report(runchecks.RUN, VIS_METHOD, cells, 0, 0, VIS_ZERO)
        if vc.get('status') == 'fail':
            fails['visible colour cells: %s' % vc.get('why')] = 1
        say('Visible   : method %s; cells checked %d; still a figure colour 0; original 0 (%s)' % (VIS_METHOD, cells, VIS_ZERO))
        ok = ok and not fails
        say('Verify    : %s  %d frames, %d windows, %d passes, %d figure dots; passes with a figure on show that has no dots: %d -> %s' % (
            os.path.basename(str(r)), c['frames'], c['windows'], c['passes'], c['figure dots compared'], c['a figure on show has no dots!'],
            'IDENTICAL' if not fails else 'FAILED %s' % fails))
        if pair and pair.times[1]:
            say('            time of the windows: %.4f of the original; one window %d T shorter to %d T longer' % (
                pair.times[0] / pair.times[1], -pair.worst[0], pair.worst[1]))
        for k in sorted(c):
            if not k.endswith('!') and k not in ('frames', 'windows', 'passes', 'figure dots compared'):
                say('            %s: %d' % (k, c[k]))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:300]))
    if a.rzx:
        say('Sprites   : %s' % spritecheck.report(runchecks.RUN, seen))
        ok = ok and runchecks.RUN[-1]['status'] != 'fail'
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
