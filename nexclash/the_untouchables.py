"""The Untouchables (Ocean 1989, 128K): the figures of parts 2 to 5 as 4-bit hardware sprites over the game's own view.
asm/the_untouchables_hooks.asm, facts games/the_untouchables.md, addresses docs/sites/the_untouchables.json.

Each part of the game draws its figures with code of its own into a buffer that a later pass copies to the screen. The build leaves the
buffer without them: a drawer's hook adds the picture to a list of sprites, and the list is shown with the buffer it belongs to. The
hooks stand in the alternate ROM image, written into a part each time the game swaps or loads it. Parts 4 and 5, and the parts a new
game loads again, come from the player's tape, held in memory. The pictures are made at start-up from the same tape blocks."""
import collections
import hashlib
import json
import os

from . import hooklib, lookcheck, runchecks, scenerypaint, sitetable, spritecheck, startpics, tailplace, visiblecheck

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAME = 'The Untouchables (Ocean, 128K)'
RECORD = 'the_untouchables'
TAPE_SETS = [['08404d73cded49c50a0fc7fd3b1a8bbc']]                 # the tapes this build takes: files of a set by their MD5
T = sitetable.load('the_untouchables')


def at_(n):
    return T.site('local.' + n)


BANK, PAGE = 0x4000, 0x2000                     # not-address: a 128K bank, a Next page
SCREEN = 0x4000                                 # not-address: the screen
ROM_PAGE = 46                                   # not-address: the Next pages with the 128K's ROM 1 (and the hooks) and ROM 0
PG_PART, PG_PIC, PG_TAPE = 48, 52, 72           # not-address: Next pages: a part's page each, the patterns, the tape's parts
LIFT = 0x8000                                   # not-address: where a tape page's first byte lies in the game
BLOCK = 30436                                   # not-address: bytes of a part on the tape
MOVED = 0x1000                                  # not-address: a part's first bytes stand 4K lower when it runs
PARTS = (2, 3, 4, 5)
BLACK, RING, BODY, INSIDE = 1, 2, 3, 4          # palette entries of a kind; 0 = see-through
KINDS = ('agent', 'gang', 'flash', 'thing')
CYAN = (0, 7, 7)                                # RGB333: the scenery's bright cyan paper
COLOUR = {'agent': (6, 6, 5), 'gang': (6, 4, 2), 'flash': (7, 7, 6), 'thing': CYAN}       # settled by the owner (variant C)
DARK = {'agent': (2, 2, 2), 'gang': (2, 1, 0), 'flash': (2, 2, 2), 'thing': (0, 0, 0)}
CMP = hooklib.CMP_R             # all but T, MEMPTR; the dead ones by exit: EXITS
AGENT = at_('p2.agent.base')
LINES = 144                                     # not-address: lines of the view
VIEW = {2: (16, 240), 3: (0, 256), 4: (16, 240), 5: (0, 256)}
LOW = ('A', 'F', 'B', 'C', 'D', 'E', 'H', 'L')


def _np():
    import numpy
    return numpy


def load_profile():
    with open(os.path.join(HERE, 'docs', 'profiles', 'the_untouchables.json'), encoding='utf-8') as f:
        return json.load(f)


def is_the_untouchables(snap):
    return T.accepts(snap)


def tape_parts(path):
    """The five parts of the tape: {part: 30,436 bytes}, by the header in front of each"""
    from . import tapeset
    tapeset.match([path], TAPE_SETS)
    with open(path, 'rb') as f:
        bl, out = tapeset.data_blocks(f.read(), tapeset.kind(path)), {}
    for a, b in zip(bl, bl[1:]):
        if len(a) == 4 and a[1] == a[2] and len(b) == BLOCK + 2 and 0xB1 <= a[1] <= 0xB5:
            out.setdefault(a[1] - 0xB0, bytes(b[1:-1]))
    if sorted(out) != [1, 2, 3, 4, 5]:
        raise ValueError('The Untouchables: the tape does not hold the five parts')
    return out


def tape_place(part, a):
    """(bank, offset) of the byte a part has at address a when it runs"""
    a = (a + MOVED if a < at_('view.game') else a) - LIFT
    return PG_TAPE // 2 + 2 * (part - 1) + a // BANK, a % BANK


class Pic:
    """A picture of a part: its bytes are pairs (mask, dots), line behind line"""

    def __init__(self, part, addr, wide, lines, kind):
        self.part, self.addr, self.wide, self.lines = part, addr, wide, lines
        self.shot, self.kind = kind == 'shot', 'thing' if kind == 'shot' else kind
        self.tc, self.tr = -(-wide // 2), -(-lines // 16)
        self.name = '%s:p%d_%04X' % (self.kind, part, addr)
        self.at = []                            # its patterns' numbers in the part

    def pairs(self, mem):
        """(mask, ink) as bit pictures from the game's memory (a 64K view, or anything indexed by address)"""
        np = _np()
        a = AGENT if self.addr < 6 else self.addr
        d = np.array([mem[a + i & 0xFFFF] for i in range(2 * self.wide * self.lines)], np.uint8)
        if self.addr < 6:                       # the agent from behind: his upper lines are copied in from one of five sets
            src = at_('p2.agent.tops') + (self.addr - 1) * 256
            if mem[AGENT] is not None and not getattr(mem, 'live', False):
                for i in range(9):              # not-address: nine times 20 bytes, four left out
                    d[2 + 24 * i:22 + 24 * i] = [mem[src + 20 * i + j] for j in range(20)]
        d = d.reshape(self.lines, self.wide, 2)
        if self.agent:                          # every other line runs right to left, its pairs the other way round
            d[1::2] = d[1::2, ::-1, ::-1]
        return np.unpackbits(d[:, :, 0], axis=1), np.unpackbits(d[:, :, 1], axis=1)

    @property
    def agent(self):
        return self.part == 2 and (self.wide, self.lines) == (6, 38)

    def box(self, mem, outline=True):
        """The picture as palette entries"""
        np = _np()
        mask, ink = self.pairs(mem)
        o = np.pad((mask == 0) | (ink == 1), 1)
        near = o[:-2, 1:-1] & o[2:, 1:-1] & o[1:-1, :-2] & o[1:-1, 2:]
        solid = o[1:-1, 1:-1] | near            # a hole of one dot is no gap
        s = np.pad(solid, 1)
        rim = solid & ~(s[:-2, 1:-1] & s[2:, 1:-1] & s[1:-1, :-2] & s[1:-1, 2:])
        out = np.zeros(solid.shape, np.uint8)
        out[solid] = BODY
        out[solid & (ink == 1)] = INSIDE
        out[rim & (ink == 1)] = BLACK
        out[rim & (ink == 0)] = RING if outline else 0
        full = np.zeros((16 * self.tr, 16 * self.tc), np.uint8)
        full[:self.lines, :8 * self.wide] = out
        return full


class Image(dict):
    """A part as it lies in memory when it runs, from the tape's bytes"""

    def __init__(self, data):
        self.data = data

    def __missing__(self, a):
        a = a + MOVED if AGENT & 0xFF00 <= a < LIFT else a
        i = a - at_('view.game')
        return self.data[i] if 0 <= i < len(self.data) else 0


def catalogue(prof):
    out, n = {}, 0
    for k in PARTS:
        out[k] = [Pic(k, int(a, 16), w, h, kind) for a, w, h, kind in prof['pictures'][str(k)]]
    return out


def patterns(box):
    np = _np()
    return [(box[y:y + 16, x:x + 16][:, 0::2] << 4 | box[y:y + 16, x:x + 16][:, 1::2]).astype(np.uint8).tobytes()
            for y in range(0, box.shape[0], 16) for x in range(0, box.shape[1], 16)]


def recipe(pics, first, boxes, outline=True, cmap=None):
    """The same pictures in the start-up maker's steps. A dot the short rule gets wrong (a hole of one dot, a dot drawn where the mask is
    open) is put by hand; a picture two parts share is made once and copied."""
    np = _np()
    INK, OUT, RIM = 1, 4, 8
    table = {0: BODY, INK: INSIDE, RIM: RING if outline else 0, INK | RIM: BLACK, OUT: 0, OUT | RIM: 0, OUT | INK: INSIDE, OUT | INK | RIM: BLACK}
    r, made = startpics.Recipe(), {}
    place = lambda k, n: (PG_PIC // 2 + (first[k] * 64 + n) // 128, (first[k] * 64 + n) % 128 * 128)       # noqa: E731  # not-address: patterns a page, a bank
    for k in PARTS:
        for p in pics[k]:
            r.mark()
            full = boxes[(k, p.addr)]
            nums = [n for n in p.at if n is not None]
            same = made.setdefault((full.shape, full.tobytes()), (k, nums[0]))
            if same != (k, nums[0]):
                for i, n in enumerate(nums):
                    r.copy(place(same[0], same[1] + i), 128, *place(k, n))
                continue
            at = lambda a, p=p: tape_place(p.part, a)       # noqa: E731
            w, h = 8 * p.wide, p.lines
            r.size(w, h)
            if not p.agent:
                r.read(INK, at(p.addr + 1), p.wide, h, byte=2, line=2 * p.wide)
                r.read(OUT, at(p.addr), p.wide, h, byte=2, line=2 * p.wide)
            else:
                agent_steps(r, p, at, INK, OUT)
            r.near(OUT, OUT, RIM)
            for b in ((0, 0, w, 1), (0, h - 1, w, 1), (0, 0, 1, h), (w - 1, 0, 1, h)):
                r.box(*b, RIM)
            r.map(table)
            mask, ink = p.raw
            o = np.pad(mask == 1, 1, constant_values=True)
            rim = (mask == 0) & (o[:-2, 1:-1] | o[2:, 1:-1] | o[1:-1, :-2] | o[1:-1, 2:]) | (np.add.outer(np.arange(h) % (h - 1), np.zeros(w, int)) == 0) \
                | (np.add.outer(np.zeros(h, int), np.arange(w) % (w - 1)) == 0)
            have = np.vectorize(table.get)(ink * INK + mask * OUT + rim * RIM)
            true = p.own[outline][:h, :w]
            r.dot([(int(x), int(y), int(true[y, x])) for y, x in np.argwhere(have != true)])
            rows = [(8 * b, y, v) for (n, y, b), v in sorted((cmap or {}).items()) if n == p.name and any(v)]
            if rows:
                r.paint(rows)
            r.dest(*place(k, nums[0]))
            for i, (x, y) in enumerate((x, y) for y in range(p.tr) for x in range(p.tc)):
                if p.at[i] is not None:
                    if place(k, p.at[i])[1] == 0:
                        r.dest(*place(k, p.at[i]))
                    r.cut([(16 * x, 16 * y)])
    return r


def agent_steps(r, p, at, ink, mask):
    base, src = (AGENT, at_('p2.agent.tops') + (p.addr - 1) * 256) if p.addr < 6 else (p.addr, None)
    for y in range(p.lines):
        runs = []                               # (address of the line's pair 0, first pair, pairs)
        if src is None or y >= 18:              # not-address: lines the copied sets reach
            runs = [(base + 12 * y, 0, 6)]
        elif y & 1:
            runs = [(src + 20 * (y // 2) + 10, 0, 5), (base + 12 * y + 10, 5, 1)]
        else:
            runs = [(base + 12 * y, 0, 1), (src + 20 * (y // 2), 1, 5)]
        for a, c, n in runs:
            if y & 1:
                x = 8 * (6 - c - n)
                r.read(ink, at(a + 2 * n - 2), n, 1, byte=-2, line=12, x=x, y=y)
                r.read(mask, at(a + 2 * n - 1), n, 1, byte=-2, line=12, x=x, y=y)
            else:
                r.read(ink, at(a + 1), n, 1, byte=2, line=12, x=8 * c, y=y)
                r.read(mask, at(a), n, 1, byte=2, line=12, x=8 * c, y=y)


class Patch:
    name = 'The Untouchables figures -> hardware sprites (hooks in the alternate ROM, parts from the tape in memory)'
    uses_printer_buffer = False
    keep_printer_buffer = True
    hook_page_data = b''
    tail_addr = None
    setup_call = 0xD000                         # not-address: the stub bank's setup

    def __init__(self, tape, prof=None, poke=None, outline=True, cmap=None):
        """tape: the player's tape, or {part: bytes}. poke: {label: bytes} for a broken build (negative controls)"""
        self.prof, self.poke, self.outline, self.cmap = prof or load_profile(), dict(poke or {}), outline, dict(cmap or {})
        self.parts = tape if isinstance(tape, dict) else tape_parts(tape)
        h = self.prof['hooks']
        self.syms = y = {k: int(v, 16) for k, v in h['syms'].items()}
        code, setup = bytearray.fromhex(h['code']), bytearray.fromhex(h['setup'])
        for k, v in self.poke.items():
            label, off = k if isinstance(k, tuple) else (k, 0)
            at = y[label] + off - y['CODE_ORG']
            code[at:at + len(v)] = v
        o = y['colours'] - y['SETUP_ORG']
        for n, kind in enumerate(KINDS):
            for e, c in ((BLACK, (0, 0, 0)), (RING, CYAN), (BODY, COLOUR[kind]), (INSIDE, DARK[kind])):
                setup[o + 32 * n + 2 * e:o + 32 * n + 2 * e + 2] = bytes((c[0] << 5 | c[1] << 2 | c[2] >> 1, c[2] & 1))
        self.code, self.stub_extra = bytes(code), bytes(setup)
        call = lambda a: b'\xcd' + y[a].to_bytes(2, 'little')       # noqa: E731
        self.sites = [(at_('part.start'), T.expected('local.part.start')[:3], call('h_part')),
                      (at_('tape.header'), T.expected('local.tape.header')[:3], call('h_head')),
                      (at_('tape.block'), T.expected('local.tape.block')[:3], call('h_block')),
                      (at_('fill.entry'), T.expected('local.fill.entry')[:3], b'\xc3' + y['h_fill'].to_bytes(2, 'little'))]
        self.pictures()
        tailplace.bring_rom128(self, ROM_PAGE)
        self.page = self.code + self.page[len(self.code):]
        self.extra_banks[ROM_PAGE // 2] = self.page + self.altrom_low[1]

    def pictures(self):
        self.pics, self.first, self.boxes, page, banks = catalogue(self.prof), {}, {}, 0, {}
        put = lambda b, o, d: banks.setdefault(b, bytearray(BANK)).__setitem__(slice(o, o + len(d)), d)      # noqa: E731
        for k in range(1, 6):
            for i, b in ((0, self.parts[k][:BANK - 0x700]), (1, self.parts[k][BANK - 0x700:])):        # not-address: a part's first bank starts 0x700 in
                put(PG_TAPE // 2 + 2 * (k - 1) + i, 0 if i else 0x700, b)                 # not-address: the same
        self.numbers = []                       # (part, picture, tile, pattern among all)
        for k in PARTS:
            self.first[k], n, mem = page, 0, Image(self.parts[k])
            table, tiles = bytearray((len(self.pics[k]), PG_PIC + page, VIEW[k][0] == 0, 0)), bytearray()
            lists = self.syms['t_pics'] + 4 + 9 * len(self.pics[k])
            for p in self.pics[k]:
                p.raw, p.own = p.pairs(mem), {o: p.box(mem, o) for o in (True, False)}
                box = p.own[self.outline].copy()
                for (name, y, b), v in self.cmap.items():
                    if name == p.name:
                        row = box[y, 8 * b:8 * b + 8]
                        row[:] = [q and (c or q) for q, c in zip(row, v)]
                self.boxes[(k, p.addr)] = box
                table += p.addr.to_bytes(2, 'little') + bytes((p.wide, p.lines, 16 * KINDS.index(p.kind), p.tc, p.tr))
                table += (lists + len(tiles)).to_bytes(2, 'little')
                p.at, mine = [], patterns(box)
                for i, d in enumerate(patterns(p.own[True])):      # the numbers do not go with the look: a tile is empty when the artist's is
                    p.at.append(n if any(d) else None)
                    tiles += (n if any(d) else 0xFFFF).to_bytes(2, 'little')
                    if any(d):
                        q = page * 64 + n           # not-address: patterns a page
                        put(PG_PIC // 2 + q // 128, q % 128 * 128, mine[i])
                        self.numbers.append((k, p, i, q))
                        n += 1
            if n > 512 or lists + len(tiles) > 0x6000:            # not-address: patterns and the page's end
                raise ValueError('part %d: %d patterns, lists to %04X' % (k, n, lists + len(tiles)))
            pg = PG_PART + k - 2
            put(pg // 2, pg % 2 * PAGE + self.syms['t_pics'] - SCREEN, bytes(table + tiles))
            page += -(-n // 64)                 # not-address: patterns a page
        if PG_PIC + page > PG_TAPE:
            raise ValueError('the pictures need %d pages' % page)
        self.pages, self.extra_banks = page, {b: bytes(v) for b, v in banks.items()}
        self.start_pictures = recipe(self.pics, self.first, self.boxes, self.outline, self.cmap)

    bank5 = bytes(BANK)

    def apply(self, snap):
        if not snap.is128:
            raise ValueError('The Untouchables patch expects the 128K snapshot')
        b5 = bytearray(snap.banks[5])
        for a, old, new in self.sites:
            if bytes(b5[a - SCREEN:a - SCREEN + len(old)]) != bytes(old):
                raise ValueError('not The Untouchables: unexpected bytes at %04X' % a)
            b5[a - SCREEN:a - SCREEN + len(new)] = new
        snap.banks[5] = self.bank5 = bytes(b5)
# ---- the verifier ---------------------------------------------------------------------------------------------------------

class Site:
    """A drawer: how its call is read from the game's own state (never from the build)"""

    def __init__(self, part, name, kind, linear=False):
        self.part, self.name, self.kind, self.linear = part, name, kind, linear
        n = 'p%d.%s.' % (part, name)
        self.pc, self.exit = at_(n + 'entry'), at_(n + 'exit')
        self.op = lambda w: at_(n + w) if 'local.' + n + w in NAMES else None

    def item(self, R, mem):
        """-> dict of the draw about to run: the picture, and for every byte pair its picture row and column, buffer line, screen column, mask, dots"""
        np = _np()
        rg = lambda a: R[a] << 8 | R[a + 1]         # noqa: E731
        hl, de, ix, a, b = rg(6), rg(4), rg(8), R[0], R[2]
        if self.kind in ('man', 'mirror'):
            base, wide = int(mem[ix + 5]) | int(mem[ix + 6]) << 8, int(mem[ix + 9])
            rows, n = int(mem[self.op('rows')]), int(mem[self.op('wide')])
            skip = int(mem[self.op('skip')]) // 2 if self.part != 2 else 0
            step = -1 if self.op('step') and mem[self.op('step')] == 0xD6 else 1
            mir = self.kind == 'mirror'
            ptr, buf = (hl, de) if mir or self.part == 2 else (de, hl)
            top = (ptr - base & 0xFFFF) // (2 * wide)
        else:
            base = R[12]
            rows, n = {'shot': (4 if self.linear else 8, 1), 'flash': (b, 2 if a or self.part != 2 else 1), 'agent': (38, 6)}[self.kind]
            wide, skip, step, mir, top = n, 0, 1, False, 0
            buf = hl if self.kind != 'flash' or self.part == 2 else a << 8 | (R[4] if self.part == 3 else R[7])
        off = buf - LIFT
        line, col = (off // 32, off % 32) if self.linear else ((off >> 11 & 3) * 64 + (off >> 5 & 7) * 8 + (off >> 8 & 7), off & 31)
        r, c = np.arange(rows)[:, None], np.arange(n)[None]
        if self.kind == 'agent':
            at = np.where(r & 1, base + 12 * r + 2 * (5 - c), base + 12 * r + 2 * c) & 0xFFFF
            m, i = np.where(r & 1, mem[at + 1], mem[at]), np.where(r & 1, mem[at], mem[at + 1])
        else:
            at = base + 2 * ((top + r) * wide + skip + c) & 0xFFFF
            m, i = mem[at], mem[at + 1 & 0xFFFF]
        if mir:
            page = int(mem[self.op('page')]) << 8
            m, i = mem[page + m.astype(int)][:, ::-1], mem[page + i.astype(int)][:, ::-1]
        key = 1 + int(mem[at_('p2.agent.kind')]) if base == AGENT and self.kind == 'agent' else base
        return dict(key=key, wide=wide, rows=rows, n=n, top=top, skip=skip, line=line, col=col, step=step, mir=mir,
                    mask=np.unpackbits(m.astype(np.uint8), axis=1), ink=np.unpackbits(i.astype(np.uint8), axis=1), none=(rows, n) == (1, 1))


NAMES = {s['name'] for s in T.data['sites']}
SITES = {(s.part, s.pc): s for s in (
    Site(2, 'man', 'man'), Site(2, 'flash', 'flash'), Site(2, 'shot', 'shot'), Site(2, 'agent', 'agent'),
    Site(3, 'man', 'man'), Site(3, 'mirror', 'mirror'), Site(3, 'flash', 'flash'), Site(3, 'shot', 'shot'),
    Site(4, 'man', 'man', True), Site(4, 'mirror', 'mirror', True), Site(4, 'shot', 'shot', True),
    Site(5, 'man', 'man'), Site(5, 'mirror', 'mirror'), Site(5, 'flash', 'flash'), Site(5, 'shot', 'shot'))}
COMMITS = {(2, at_('p2.commit')): 0, (3, at_('p3.commit')): 0, (4, at_('p4.commit.main')): 0, (4, at_('p4.commit.b')): 1,
           (5, at_('p5.commit.main')): 0, (5, at_('p5.commit.b')): 1}
SIGN = {k: at_('p%d.sign' % k) for k in PARTS}
BYTES = {2: b'\xcd\x21\xb6', 3: b'\xcd\x9a\xb1', 4: b'\xf3\x0e\x30', 5: b'\xcd\x52\xba'}


class Next(hooklib.NextModel):
    """hooklib's Next with a RAM page at slot 2 or 3 (0x4000-0x7FFF) over the game's own."""

    def __init__(self, sim, patch, **k):
        self.pages, self.palette, self.at, self.half, self.window, self.wat = {}, [0] * 512, 0, 0, [0, 255, 0, 191], 0
        for b, v in patch.extra_banks.items():
            for i in (0, 1):
                self.pages[2 * b + i] = bytearray(v.ljust(BANK, b'\0')[i * PAGE:(i + 1) * PAGE])
        self.slots, self.keep = {2: 10, 3: 11}, {}
        hooklib.NextModel.__init__(self, sim, **k)

    def nextreg(self, reg, v):
        hooklib.NextModel.nextreg(self, reg, v)
        if reg in (0x52, 0x53):                 # not-address: NextReg number
            s, at, mem = reg - 0x50, (reg - 0x50) * PAGE, self.sim.memory       # not-address: NextReg number
            old = self.slots[s]
            if old == v:
                return
            now = bytes(mem[at:at + PAGE])
            if old in self.pages:
                self.pages[old][:] = now
            else:
                self.keep[s] = now
            if v not in self.pages and v != 8 + s:
                self.c['a slot got a page that is not the game\'s!'] += 1
            mem[at:at + PAGE] = bytes(self.pages[v]) if v in self.pages else self.keep[s]
            self.slots[s] = v
        elif reg == 0x40:                       # not-address: NextReg number
            self.at, self.half = v, 0
        elif reg == 0x44:                       # not-address: NextReg number
            self.palette[2 * self.at + self.half] = v
            self.half ^= 1
            self.at = self.at + (not self.half) & 255
        elif reg == 0x1C:                       # not-address: NextReg number
            self.wat = 0
        elif reg == 0x19:                       # not-address: NextReg number
            self.window[self.wat] = v
            self.wat = self.wat + 1 & 3

    def layer(self):
        """The sprites over the view: (lines 0-143, 256) of palette place, 0 = none; later numbers in front; the window applied"""
        np = _np()
        out = np.zeros((272, 352), np.int16)    # not-address: room at every side
        for a in self.attrs:
            if a[3] & 0x80 and self.nr.get(0x15, 0) & 1:        # not-address: NextReg number
                x, y, p = a[0] + 256 * (a[2] & 1), a[1], (a[3] & 63) * 2 + (a[4] >> 6 & 1)
                b = np.frombuffer(bytes(self.pattern[128 * p:128 * p + 128]), np.uint8).reshape(16, 8)
                d = np.stack((b >> 4, b & 15), 2).reshape(16, 16).astype(np.int16)
                d = d[::-1] if a[2] & 4 else d
                d = d[:, ::-1] if a[2] & 8 else d
                spot = out[y:y + 16, x:x + 16]
                d = d[:spot.shape[0], :spot.shape[1]]
                spot[:] = np.where(d > 0, d + (a[2] & 0xF0), spot)
        x0, x1, y0, y1 = self.window
        out[:32 + y0], out[33 + y1:], out[:, :32 + x0], out[:, 33 + x1:] = 0, 0, 0, 0
        return out[40:40 + LINES, 32:288]       # not-address: the view's place among the sprites


class Checker:
    """Original and build from one state at every patched place."""

    def __init__(self, patch, collect=0, every=40):
        from .sk import _rw_simulator
        self.patch, self.every, self.collect = patch, every, collect
        self.sim = _rw_simulator()(bytearray(0x10000), {}, config={'int_active': 0})     # not-address: the whole memory
        self.rom = bytes(patch.altrom_low[1]) + bytes(patch.page)
        self.sim.memory[0:len(self.rom)] = self.rom
        self.nx = Next(self.sim, patch, fast=6.75, rom=(PAGE, 2 * PAGE))    # not-address: 28 MHz with its waits
        self.c, self.ex = collections.Counter(), collections.defaultdict(list)
        self.seen, self.own = spritecheck.Passes(), lookcheck.Own()
        self.frame, self.part, self.sites, self.states = 0, None, {}, {}
        self.items, self.shown, self.want, self.n = [], [], None, 0
        self.unlisted = collections.Counter()
        m, r = self.sim.memory, self.sim.registers
        at = patch.syms['SETUP_ORG']
        m[at:at + len(patch.stub_extra)] = patch.stub_extra
        r[12], r[24] = 0xFF00, at               # not-address: a stack
        m[0xFF00:0xFF02] = b'\x00\x50'          # not-address: a way back for the set-up
        self.run(0x5000)                        # not-address: the same

    def run(self, stop, limit=400_000):
        sim, m, r = self.sim, self.sim.memory, self.sim.registers
        ops, n = sim.opcodes, 0
        while r[24] != stop or not n:
            ops[m[r[24]]]()
            n += 1
            if n > limit:
                return False
        return True

    def fail(self, k, info=()):
        self.c[k + '!'] += 1
        if len(self.ex[k]) < 4:
            self.ex[k].append((self.frame,) + tuple(info))

    def var(self, name, n=1):
        pg = self.nx.pages[PG_PART + self.part - 2]
        o = self.patch.syms[name] - SCREEN
        return int.from_bytes(pg[o:o + n], 'little')

    def put(self, name, v, n=1):
        pg = self.nx.pages[PG_PART + self.part - 2]
        o = self.patch.syms[name] - SCREEN
        pg[o:o + n] = (v & (1 << 8 * n) - 1).to_bytes(n, 'little')

    line = 20                                   # the beam's when a run begins

    def go(self, R, mem, stop, patches=None, again=False):
        """One run from R, mem to `stop` -> (memory, registers, T at 3.5 MHz)"""
        m, r, nx = self.sim.memory, self.sim.registers, self.nx
        m[SCREEN:0x10000] = mem[SCREEN:0x10000]     # not-address: the whole memory
        for a, b in (patches or {}).items():
            m[a:a + len(b)] = b
        r[:] = R
        nx.t_last, nx.real, nx.nr[7] = R[25], float(self.line * nx.t_line), 0
        real = nx.now()
        if not self.run(stop):
            self.fail('a run does not come back', ('%04X' % R[24],))
        if nx.slots != {2: 10, 3: 11}:
            self.fail('a hook leaves its page in the game\'s memory', ('%04X' % R[24], dict(nx.slots)))
            nx.nextreg(0x52, 10)
            nx.nextreg(0x53, 11)                # not-address: NextReg number
        if again and self.var('v_unk') != again - 1:    # a man given back: the drawer's end came inside the hook's call; once more, at the hook's own end
            ops = self.sim.opcodes
            ops[m[r[24]]]()
            self.run(stop)
        if nx.nr[7] != 0:
            self.fail('the speed is not the game\'s own again', ('%04X' % R[24],))
        return bytes(m[0:0x10000]), list(r), nx.now() - real        # not-address: the whole memory

    def same(self, what, R, mem, o, p, dead=(), skip=()):
        a, b = bytearray(mem), bytearray(p[0])
        for lo, hi in list(skip) + [(at, at + len(v)) for at, v in self.sites.items()]:
            b[lo:hi] = a[lo:hi]
        if a[SCREEN:] != b[SCREEN:]:
            d = [i for i in range(SCREEN, 0x10000) if a[i] != b[i]]     # not-address: the whole memory
            self.fail(what + ': memory', (len(d), ['%04X' % i for i in d[:4]]))
        for i in CMP:
            if o[1][i] != p[1][i] and i not in dead:
                self.fail(what + ': register %d' % i, (o[1][i], p[1][i], (o[1][i] - p[1][i]) & 127))

    # ---- the places
    def place(self, pc, R, mem):
        """An event of the game at `pc`; mem: its 64K, numpy"""
        if pc == at_('part.start'):
            return self.begin(R, mem)
        if pc in (at_('tape.header'), at_('tape.block')):
            return self.tape(pc, R, mem)
        if pc == at_('fill.entry'):
            return self.fill(R, mem)
        if self.part is None or bytes(mem[SIGN[self.part]:SIGN[self.part] + 3]) != BYTES[self.part]:
            return None
        if (self.part, pc) in COMMITS:
            return self.commit(pc, R, mem)
        if (self.part, pc) in SITES:
            return self.draw(SITES[self.part, pc], R, mem)

    def begin(self, R, mem):
        flat = bytes(mem)
        self.last_begin = (R, flat)
        o = self.go(R, flat, R[24] + 3)
        p = self.go(R, flat, R[24] + 3, {R[24]: self.patch.sites[0][2]})
        k = next((k for k in PARTS if flat[SIGN[k]:SIGN[k] + 3] == BYTES[k]), None)
        self.part, self.items, self.shown, self.want = k, [], [], None
        self.sites = {}
        if k:
            for a in [q for n, q in SITES if n == k] + [q for n, q in COMMITS if n == k]:
                self.sites[a] = p[0][a:a + 3]
                if p[0][a] not in (0xC3, 0xCD):
                    self.fail('a place of the part is not patched', (k, '%04X' % a))
            part = self.patch.parts[k]
            d = [i for i in range(0x1000, len(part)) if flat[at_('view.game') + i] != part[i]]       # not-address: past the back buffer
            self.c['bytes of a part unlike the tape'] = max(self.c['bytes of a part unlike the tape'], len(d))
        self.same('part', R, flat, o, p, (15,), [(R[24], R[24] + 3)] + [(R[12] - 40, R[12])])
        if self.nx.nr.get(0x15, 0) & 1 or any(a[3] & 0x80 for a in self.nx.attrs):      # not-address: NextReg number
            self.fail('a figure is left when a part begins')
        self.c['parts begun'] += 1

    def tape(self, pc, R, mem):
        """The original waits for the tape here; the build's block is compared with the tape's bytes"""
        flat, want = bytes(mem), mem[at_('tape.want')]
        site = next(s for s in self.patch.sites if s[0] == pc)
        p = self.go(R, flat, pc + 3, {pc: site[2]})
        a = bytearray(flat)
        a[pc:pc + 3] = p[0][pc:pc + 3]
        if pc == at_('tape.header'):
            a[at_('tape.found'):at_('tape.found') + 2] = bytes((want, want))
        else:
            a[at_('view.game'):at_('view.game') + BLOCK] = self.patch.parts[want - 0xB0]        # not-address: a part's number
        a[R[12] - 40:R[12]] = p[0][R[12] - 40:R[12]]
        if bytes(a[SCREEN:]) != p[0][SCREEN:] or not p[1][1] & 1 or p[1][12] != R[12]:
            self.fail('the part from memory is not the tape\'s', ('%04X' % pc,))
        self.c['parts from memory'] += pc == at_('tape.block')

    def fill(self, R, mem):
        flat = bytes(mem)
        o, p = self.go(R, flat, R[24] + 3), self.go(R, flat, R[24] + 3, {R[24]: self.patch.sites[3][2]})
        self.same('fill', R, flat, o, p, (15,), [(R[24], R[24] + 3), (R[12] - 10, R[12])])
        whole = (R[6] << 8 | R[7]) in (at_('fill.view.a'), at_('fill.view.b')) and R[2] >= 28        # not-address: columns of the view
        self.c['the view is filled'] += whole
        if whole and self.nx.nr.get(0x15, 0) & 1:       # not-address: NextReg number
            self.fail('the figures stay when the view is filled')

    def draw(self, site, R, mem):
        flat, k = bytes(mem), self.part
        it = site.item(R, mem)
        self.n += 1
        wait = self.n % self.every == 1
        self.put('v_owed', 0 if wait else -16000, 2)
        o = self.go(R, flat, site.exit)
        dead = set(range(8)) | ({12} if k == 2 or site.kind in ('shot', 'flash') else set())
        if site.kind == 'mirror' and k == 5:
            dead -= {1}                         # its caller reads the flags
        known = (k, it['key']) in self.patch.boxes
        unk = self.var('v_unk')
        more, taken = {}, self.line != 20 and R[26]
        if taken:                                       # the interrupt falls due while the hook runs: the game's routine stands as EI, RET here
            v = R[14] << 8 | 255
            more = {flat[v] | flat[v + 1] << 8: b'\xfb\xc9'}
        p = self.go(R, flat, site.exit, {**self.sites, **more}, unk + 1 if site.kind == 'man' and k > 2 else 0)
        for a, b in more.items():
            p = (p[0][:a] + flat[a:a + 2] + p[0][a + 2:],) + p[1:]
        if taken:
            self.c['interrupts taken late'] += 1
            if p[1][15] & 127 != o[1][15] + 3 & 127:       # EI, RET and the interrupt's own fetch
                self.fail('R after a late interrupt', (o[1][15] + 3 - p[1][15] & 127,))
            p[1][15] = o[1][15]
        ends = [(R[12] - 60, R[12])] if R[26] or k > 2 and site.kind in ('man', 'mirror') else []       # below the game's own stack
        if self.var('v_unk') != unk:                    # the game draws it itself: the same buffer
            self.same(site.name + ' given back', R, o[0], o, p, dead, ends)
            self.c['draws given back'] += 1
            self.unlisted[k, it['key'], it['wide'], it['rows']] += 1
            if known:
                self.fail('a listed picture is given back', (k, hex(it['key'])))
            return
        self.same('p%d.%s' % (k, site.name), R, flat, o, p, dead, ends)
        self.c['draws'] += 1
        t = o[2]
        if wait:
            own = p[2] + 2 * (lambda v: v - 65536 if v & 0x8000 else v)(self.var('v_owed', 2))        # not-address: a signed word
            self.c['T original'] += int(t)
            self.c['T build'] += int(own)
            self.c['T last'] = int(own - t)
            self.ex['times'].append((k, site.name, int(t), int(own), int(p[2])))
        if self.var('v_short'):
            self.fail('no room for a sprite or a pattern', (k, self.var('v_short')))
            self.put('v_short', 0)
        if it['none']:
            self.c['the game\'s own nothing'] += 1
            return
        if not known:
            self.fail('an unlisted picture is not given back', (k, hex(it['key'])))
            return
        it['kind'] = next(q.kind for q in self.patch.pics[k] if q.addr == it['key'])
        it['shift'] = int(mem[at_('p4.scroll')]) if k == 4 else 0
        self.items.append(it)
        if self.collect and (k, site.pc) not in self.states:
            self.states[k, site.pc] = (R, flat)
            self.states.setdefault((k, 'begin'), self.last_begin)

    def compose(self, items, mem):
        """What the original's buffer shows of the figures, in the build's colours, and whose dots they are"""
        np = _np()
        out, who = np.zeros((LINES + 16, 256), np.int16), np.zeros((LINES + 16, 256), np.int16)
        for n, it in enumerate(items):
            box = self.patch.boxes[self.part, it['key']]
            cut = box[it['top']:it['top'] + it['rows'], 8 * it['skip']:8 * (it['skip'] + it['n'])]
            if cut.shape[1] < 8 * it['n'] or cut.shape[0] < it['rows']:
                self.fail('a picture is larger than the build\'s', (self.part, hex(it['key']), it['rows'], it['n']))
                continue
            cut = cut[:, ::-1] if it['mir'] else cut
            x = 8 * it['col']
            for r in range(it['rows']):
                y = it['line'] + it['step'] * r - it['shift']
                if 0 <= y < LINES:
                    row = cut[r][:256 - x]
                    on = row > 0
                    out[y, x:x + len(row)][on] = row[on] + 16 * KINDS.index(it['kind'])
                    who[y, x:x + len(row)][on] = n + 1
        out, who = out[:LINES], who[:LINES]
        if self.part == 2 and mem[at_('p2.leaning')]:
            col = 4 if mem[at_('p2.side')] == 0xA5 else 20      # not-address: the portrait's place
            out[:56, 8 * col:8 * col + 56] = 0
            who[:56, 8 * col:8 * col + 56] = 0
        x0, x1 = VIEW[self.part]
        out[:, :x0], out[:, x1:], who[:, :x0], who[:, x1:] = 0, 0, 0, 0
        return out, who

    def commit(self, pc, R, mem):
        np, flat = _np(), bytes(mem)
        self.put('v_owed', -16000, 2)
        o, p = self.go(R, flat, pc + 3), self.go(R, flat, pc + 3, self.sites)
        self.same('commit', R, flat, o, p, (), [(R[12] - 4, R[12])])
        self.c['T of a list'] = max(self.c['T of a list'], int(p[2]))
        self.c['passes'] += 1
        self.c['passes part %d' % self.part] += 1
        now = int(mem[at_('p4.scroll')]) if self.part == 4 else 0
        if any(it['shift'] != now for it in self.items):
            self.fail('the view moved between a draw and its copy', (now,))
        want, who = self.compose(self.items, mem)
        have = self.nx.layer()
        self.c['sprite dots compared'] += int((want > 0).sum())
        self.c['most sprites'] = max(self.c['most sprites'], sum(1 for a in self.nx.attrs if a[3] & 0x80))
        if (want != have).any():
            y, x = np.argwhere(want != have)[0]
            n = int(who[y, x])
            self.fail('the sprites are not the figures', (self.part, int((want != have).sum()), int(y), int(x), int(want[y, x]), int(have[y, x]),
                                                          hex(self.items[n - 1]['key']) if n else None))
        # the figures' own dots, from the bytes the original's drawer read, never from the build's pictures
        dark, need, got = np.isin(have & 15, (BLACK, INSIDE)) & (have > 0), set(), set()
        for n, it in enumerate(self.items):
            ink, ys = it['ink'], it['line'] + it['step'] * np.arange(it['rows']) - it['shift']
            ok = (ys >= 0) & (ys < LINES)
            x = 8 * it['col']
            part = ink[ok][:, :256 - x] > 0
            mine = who[ys[ok], x:x + part.shape[1]] == n + 1
            a, b = part & mine, dark[ys[ok], x:x + part.shape[1]] & mine
            if mine.any():
                need.add(n)
                if (have[ys[ok], x:x + part.shape[1]][mine] > 0).any():
                    got.add(n)
            if (a != b).any() or self.c['passes'] % 50 == 1:
                spot = lambda d: {(int(q) + x, int(ys[ok][v])) for v, q in np.argwhere(d)}       # noqa: E731
                if any(self.own.add(self.frame, it['kind'], spot(b), spot(a))):
                    self.fail('a figure is not the original\'s dots', (self.part, hex(it['key'])))
        self.seen.add(self.frame, need, got)
        self.shown, self.items = self.items, []


COMMON = {at_('part.start'), at_('tape.header'), at_('tape.block'), at_('fill.entry')}
PCS = sorted({a for _k, a in list(SITES) + list(COMMITS)} | COMMON)


def _hit(chk, limits=None):
    def hit(n, m):
        chk.frame = n
        pc = m.reg('pc')
        if (limits is None or limits(n)) and (pc < 0xC000 or not m.out7ffd & 7) and (pc in COMMON or (chk.part, pc) in SITES or (chk.part, pc) in COMMITS):
            chk.place(pc, [int(v) for v in m.R], m.view()[:0x10000])       # not-address: the whole memory
        return False
    return hit


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """The recording. A short one (stop) has part 1 only, so parts 2 to 5 run on their own as well (free_run)"""
    from . import designsim
    chk = Checker(patch, collect)

    def each(n, m):
        if progress and not n % 2000:           # not-address: frames between progress lines
            progress(n, chk.c)
    _m, n, err = designsim.walk(rzx_path, PCS, _hit(chk), each=each, last=stop)
    chk.c['frames'] = n
    if err:
        chk.fail('replay stopped', (err,))
    verify.last = chk
    c, ex = chk.c, dict(chk.ex)
    return (c, ex, chk.states) if collect else (c, ex)


KEYS = ('O', 'P', 'Q', 'A', 'SPACE')


def free_run(patch, z80, part, frames=300, collect=0, chk=None):
    """A part from its own start with no recording: the start state's memory, the part put in as the loader does, five keys held in turn"""
    from skoolkit.snapshot import Snapshot
    from . import designsim
    m = designsim.load(Snapshot.get(z80))
    chk = chk or Checker(patch, collect)
    m.poke(at_('view.game'), *patch.parts[part])
    m.reg('pc', at_('part.start'))
    m.reg('sp', 0xFFFF)                         # not-address: the game's own stack
    m.R[26] = 0
    keys = lambda f: (KEYS[f // 25 % 5], '67890'[f // 40 % 5]) if chk.c['passes'] else ('0',) if f % 40 > 34 else ()        # noqa: E731
    designsim.play(m, frames, PCS, _hit(chk), keys=keys)
    return chk


def hook_times(checker):
    """The patched places' 3.5 MHz T: (the original's, the build's), the draws that were timed"""
    return checker.c['T original'], checker.c['T build']


# ---- unit cases and broken builds ----------------------------------------------------------------------------------------

def _case(chk, site, state, p, line, col, top=0, rows=None, skip=0, n=None, up=False, late=False):
    """One draw of picture `p` as the game's own code would ask for it, then its list on show"""
    np, (R, flat) = _np(), state
    R, mem = list(R), bytearray(flat)
    rows, n = p.lines - top if rows is None else rows, p.wide - skip if n is None else n
    if site.linear:
        buf = LIFT + 32 * (line + mem[at_('p4.scroll')]) + col
    else:
        buf = LIFT + ((line >> 6) << 11) + ((line >> 3 & 7) << 5) + ((line & 7) << 8) + col
    pair = lambda i, v: R.__setitem__(slice(i, i + 2), [v >> 8, v & 255])       # noqa: E731
    if site.kind in ('man', 'mirror'):
        ix = R[8] << 8 | R[9]
        mem[ix + 5:ix + 7] = p.addr.to_bytes(2, 'little')
        mem[ix + 8], mem[ix + 9] = rows, p.wide
        ptr, first = p.addr + 2 * p.wide * top, site.kind == 'mirror' or site.part == 2
        pair(6, ptr if first else buf)
        pair(4, buf if first else ptr)
        mem[site.op('rows')], mem[site.op('wide')] = rows, n
        if site.op('skip') and site.part != 2:
            mem[site.op('skip')] = 2 * skip
        if site.op('step'):
            mem[site.op('step')] = 0xD6 if up else 0xC6     # not-address: SUB n, ADD A,n
        jump(mem, site, n, 2 * (p.wide - skip - n))
        if site.kind == 'man' and site.part != 2:
            R[11] = rows                        # the count is loaded before the place of the hook
    else:
        R[12] = AGENT if p.addr < 6 else p.addr
        if p.addr < 6:
            mem[at_('p2.agent.kind')] = p.addr - 1
            for i in range(9):                  # not-address: the game's own copy of his upper lines
                a, b = AGENT + 2 + 24 * i, at_('p2.agent.tops') + 256 * (p.addr - 1) + 20 * i
                mem[a:a + 20] = mem[b:b + 20]
        if site.kind == 'flash':
            R[2] = p.lines
        if site.kind == 'flash' and site.part != 2:
            R[0] = buf >> 8
            R[4 if site.part == 3 else 7] = buf & 255
        else:
            pair(6, buf)
    chk.items = []
    if site.part == 2:
        mem[at_('p2.side')], mem[at_('p2.leaning')] = 0, 0
    R[26] = 1 if late and site.kind in ('man', 'mirror') and site.part > 2 else R[26]
    chk.line = 247 if late else 20              # not-address: lines of the beam
    chk.draw(site, R, np.frombuffer(bytes(mem), np.uint8))
    chk.line = 20
    pc = next(a for k, a in COMMITS if k == site.part)
    C = list(R)
    C[24], C[26], C[12] = pc, 0, 0xFFFD         # not-address: the loop's own stack
    chk.commit(pc, C, np.frombuffer(bytes(mem), np.uint8))
    chk.c['unit cases'] += 1


def jump(mem, site, n, after):
    """A drawer enters its line at the byte pair it starts with: the operand of that jump, and the bytes left out behind it"""
    at = {(3, 'man'): (0xC8, 0xC4A3, 0xC676), (3, 'mirror'): (0xC9, 0xC5AB, 0xC7D2), (4, 'man'): (0xCD, 0xC896, 0xCB76), (4, 'mirror'): (0xCE, 0xC9ED, 0xCCD2),
          (5, 'man'): (0xCA, 0xC68F, 0xC876), (5, 'mirror'): (0xCB, 0xC797, 0xC9D2), (2, 'man'): (0xCA, 0xC852, None)}[site.part, site.kind]
    mem[at[1]] = mem[at[0] << 8 | n]
    if at[2]:
        mem[at[2]] = after


def unit_tests(patch, states, neg=False, enough=None):
    """Every picture whole and cut at each side by each of its drawers, and the ways the recording may not take -> Counter"""
    chk = Checker(patch, every=9)
    for k in PARTS:
        sites = [s for (q, _a), s in SITES.items() if q == k and (k, s.pc) in states]
        if not sites:
            chk.c['no state for a part!'] += 1
            continue
        R, flat = states[k, 'begin']
        chk.begin(R, _np().frombuffer(flat, _np().uint8))
        for s in sites:
            st = states[k, s.pc]
            mine = [p for p in patch.pics[k] if ({'shot': p.shot, 'flash': p.kind == 'flash', 'agent': p.agent}.get(s.kind, not p.shot and p.kind != 'flash' and not p.agent))]
            for i, p in enumerate(mine):
                w, h = p.wide, p.lines
                lo, hi = (2, 30) if k in (2, 4) else (0, 32)        # not-address: columns of the view
                mid = lo + (3 + 5 * i) % max(1, hi - lo - w)
                if s.kind not in ('man', 'mirror'):
                    for line, col in ((8 + i, mid), (40 + i, mid)) if s.kind != 'agent' else ((106, mid),):
                        _case(chk, s, st, p, line, col)
                    continue
                _case(chk, s, st, p, 20 + i % 40, mid, late=i % 3 == 1)
                if neg and i % 7:
                    continue
                cut = 1 + i % h
                _case(chk, s, st, p, 0, mid, top=min(cut, h - 1))
                _case(chk, s, st, p, LINES - cut if cut < h else 0, mid, rows=cut)
                if k != 2 and w > 1:
                    for c in range(1, w):
                        _case(chk, s, st, p, 30, lo, skip=c)
                        _case(chk, s, st, p, 30, hi - c, n=c)
                if k == 4:
                    _case(chk, s, st, p, 90 + i % 40, mid, up=True)
                    _case(chk, s, st, p, LINES - 2, mid, top=min(cut, h - 1), up=True)
                    _case(chk, s, st, p, min(cut, 60) - 1, mid, rows=min(cut, 60), up=True)
                    if w > 1:
                        _case(chk, s, st, p, 100, lo, skip=1, up=True)
            if s.kind in ('man', 'mirror'):             # a picture the build does not hold: the game draws it
                _case(chk, s, st, Pic(k, 0xA100, 3, 20, 'gang'), 30, 8)
            if enough and sum(v for q, v in chk.c.items() if q.endswith('!')) >= enough:
                unit_tests.ex = dict(chk.ex)
                return chk.c
        if chk.n and not neg:
            fill_case(chk, k)
        if not chk.c['interrupts taken late'] and k > 2:
            chk.fail('no interrupt was taken late', (k,))
    unit_tests.ex, unit_tests.last = dict(chk.ex), chk
    return chk.c


def fill_case(chk, k):
    """The view filled with the figures on show: they go"""
    chk.nx.nr[0x15] = 3                         # not-address: NextReg number
    mem = bytearray(0x10000)                    # not-address: the whole memory
    mem[SCREEN:LIFT] = bytes(chk.patch.bank5)
    R = [0] * 29
    v = at_('fill.view.a' if k in (2, 4) else 'fill.view.b')
    R[6], R[7], R[2], R[3], R[12], R[24], R[26] = v >> 8, v & 255, 32 if k in (3, 5) else 28, 18, 0xFFF0, at_('fill.entry'), 0       # not-address: the filler's call
    chk.fill(R, _np().frombuffer(bytes(mem), _np().uint8))


def negative_patches(tape):
    """name -> a build with one fault planted"""
    y = {k: int(v, 16) for k, v in load_profile()['hooks']['syms'].items()}
    del y
    p = lambda **k: Patch(tape, **k)            # noqa: E731
    ret = b'\xc9'
    return [('a drawer adds no sprite', p(poke={'figure': b'\xb7\xc9'})), ('cuts are not made', p(poke={'cut.turn': ret, 'cut.four': b'\x3e\x04\xed\x31\xc9'})),
            ('upside down is not seen', p(poke={'upwards': ret})), ('the list is not reset', p(poke={'fresh': ret})),
            ('the last list\'s sprites stay', p(poke={'show.neg_left': b'\x18\x08'})), ('the figures stay on a filled view', p(poke={'h_fill.neg_fill': bytes(4)})),
            ('a part is not patched', p(poke={'h_part.neg_patch': b'\x09\x00'})), ('IX is lost', p(poke={('leave', 7): bytes(4)})),
            ('no time is given back', p(poke={'settle': ret}))]
