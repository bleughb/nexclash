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

    def apply(self, snap):
        if not snap.is128:
            raise ValueError('The Untouchables patch expects the 128K snapshot')
        b5 = bytearray(snap.banks[5])
        for a, old, new in self.sites:
            if bytes(b5[a - SCREEN:a - SCREEN + len(old)]) != bytes(old):
                raise ValueError('not The Untouchables: unexpected bytes at %04X' % a)
            b5[a - SCREEN:a - SCREEN + len(new)] = new
        snap.banks[5] = bytes(b5)
