"""The Untouchables (Ocean 1989, 128K): the figures of its five parts as 4-bit hardware sprites over the game's own view.
asm/the_untouchables_hooks.asm, facts games/the_untouchables.md, addresses docs/sites/the_untouchables.json.

Each part of the game draws its figures with code of its own into a buffer that a later pass copies to the screen. The build leaves the
buffer without them: a drawer's hook adds the picture to a list of sprites, and the list is shown with the buffer it belongs to. The
hooks stand in the alternate ROM image, written into a part each time the game swaps or loads it. Parts 4 and 5, and the parts a new
game loads again, come from the player's tape, held in memory. The pictures are made at start-up from the same tape blocks."""
import collections
import hashlib
import json
import os

from . import figoutline, hooklib, lookcheck, runchecks, scenerypaint, sitetable, spritecheck, startpics, tailplace, visiblecheck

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
PG_PART, PG_PIC, PG_TAPE = 48, 24, 54           # not-address: Next pages: a part's page each, the patterns, the tape's parts
ULA = (0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0x00, 0x03, 0xE0, 0xE7, 0x1C, 0x1F, 0xFC, 0xFF)      # the screen's colours, RRRGGGBB
ATTRS = 0x5800                                  # not-address: the attributes, the whole screen from its first cell
LIFT = 0x8000                                   # not-address: where a tape page's first byte lies in the game
FRONT = 0x700                                   # not-address: where a part's first byte stands in its first bank
BLOCK = 30436                                   # not-address: bytes of a part on the tape
MOVED = 0x1000                                  # not-address: a part's first bytes stand 4K lower when it runs
PARTS = (1, 2, 3, 4, 5)
BLACK, RING, BODY, INSIDE = 1, 2, 3, 4          # palette entries of a kind; 0 = see-through
KINDS = ('agent', 'gang', 'flash', 'thing')
CYAN = (0, 7, 7)                                # RGB333: the scenery's bright cyan paper
COLOUR = {'agent': (6, 6, 5), 'gang': (6, 4, 2), 'flash': (7, 7, 6), 'thing': CYAN}       # settled by the owner (variant C)
DARK = {'agent': (2, 2, 2), 'gang': (2, 1, 0), 'flash': (2, 2, 2), 'thing': (0, 0, 0)}
CMP = hooklib.CMP_R             # all but T, MEMPTR; the dead ones by exit: EXITS
AGENT = at_('p2.agent.base')
LINES = 144                                     # not-address: lines of the largest view
VIEW = {1: (16, 240, 112), 2: (16, 240, 144), 3: (0, 256, 144), 4: (16, 240, 128), 5: (0, 256, 144)}      # not-address: first and last column, lines
BIAS = 88                                       # not-address: the hooks' line 0
NOWHERE = 0xA100                                # not-address: a picture no list has, for a unit case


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


def reference_tape():
    """The tape in the reference folder, for a tool that names none."""
    d = os.path.join(os.environ.get('NEXCLASH_REFERENCE', ''), RECORD)
    for f in sorted(os.listdir(d)) if os.path.isdir(d) else ():
        if f.lower().endswith('.tzx'):
            return os.path.join(d, f)
    raise ValueError('The Untouchables needs its tape')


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
        a = a + MOVED if AGENT >> 8 << 8 <= a < LIFT else a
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
                r.pairs(at(p.addr), p.wide, h, RING if outline else 0, BLACK, BODY, INSIDE)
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
    tail_in_rom = 0x3B00                        # not-address: alternate ROM image 1 behind the hooks; no byte of RAM is surely unused
    setup_call = 0xD000                         # not-address: the stub bank's setup

    def __init__(self, tape=None, prof=None, poke=None, outline=True, cmap=None):
        """tape: the player's tape, or {part: bytes}. poke: {label: bytes} for a broken build (negative controls)"""
        self.prof, self.poke, self.outline, self.cmap = prof or load_profile(), dict(poke or {}), outline, dict(cmap or {})
        self.parts = tape if isinstance(tape, dict) else tape_parts(tape or reference_tape())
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
        self.first_part = {at_('p1.' + n): b + y[to].to_bytes(2, 'little')         # the start state holds part 1 loaded: patched and set up here
                           for n, b, to in (('man.entry', b'\xc3', 'h1_man'), ('shot.entry', b'\xc3', 'h1_shot'), ('commit', b'\xcd', 'h1_commit'), ('blot', b'\xcd', 'h_wipe'))}
        banks = {}
        for k in range(1, 6):
            for i, b in enumerate((bytes(FRONT) + self.parts[k][:BANK - FRONT], self.parts[k][BANK - FRONT:])):
                banks[PG_TAPE // 2 + 2 * (k - 1) + i] = b
        self.pictures(banks)
        tailplace.bring_rom128(self, ROM_PAGE)
        self.page = self.code + self.page[len(self.code):]
        self.extra_banks[ROM_PAGE // 2] = self.page + self.altrom_low[1]

    def pictures(self, banks):
        self.pics, self.first, self.boxes, page, banks = catalogue(self.prof), {}, {}, 0, {b: bytearray(v) for b, v in banks.items()}
        put = lambda b, o, d: banks.setdefault(b, bytearray(BANK)).__setitem__(slice(o, o + len(d)), d)      # noqa: E731
        self.numbers = []                       # (part, picture, tile, pattern among all)
        for k in PARTS:
            self.first[k], n, mem = page, 0, Image(self.parts[k])
            table, tiles = bytearray((len(self.pics[k]), PG_PIC + page, VIEW[k][0] == 0, BIAS + VIEW[k][2])), bytearray()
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
            pg = PG_PART + k - 1
            put(pg // 2, pg % 2 * PAGE + self.syms['t_pics'] - SCREEN, bytes(table + tiles))
            if k == 1:                          # as h_part's `begin` leaves a part's page
                for name, v in (('v_port', b'\xff'), ('v_pass', b'\x02'), ('v_slotlo', b'\xff' * 256), ('v_slotof', b'\xff' * 512), ('v_lp', self.syms['v_list'].to_bytes(2, 'little'))):
                    put(pg // 2, pg % 2 * PAGE + self.syms[name] - SCREEN, v)
            page += -(-n // 64)                 # not-address: patterns a page
        if PG_PIC + page > ROM_PAGE:
            raise ValueError('the pictures need %d pages' % page)
        self.pages, self.extra_banks = page, {b: bytes(v) for b, v in banks.items()}
        self.start_pictures = recipe(self.pics, self.first, self.boxes, self.outline, self.cmap)
        self.start_pictures.bank = 37           # not-address: the first bank behind the tape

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
        b2 = bytearray(snap.banks[2])
        here = bytes(b2[at_('p1.sign') - LIFT:][:3]) == BYTES[1]        # another part in memory: h_part patches it when it begins
        for a, new in self.first_part.items() if here else ():
            b2[a - LIFT:a - LIFT + 3] = new
        snap.banks[2] = bytes(b2)

class Plain(Patch):
    """The plain build: the original with only its tape's parts from memory; its own drawing, screen and pace"""
    name = 'The Untouchables, the original with its tape from memory'
    setup_call = None

    def pictures(self, banks):
        self.extra_banks, self.stub_extra, self.sites, self.first_part = {b: bytes(v) for b, v in banks.items()}, b'', self.sites[1:3], {}


# ---- painting (docs/COLOURS.md, docs/ENGINE_CONTRACT.md) -----------------------------------------------------------------

COLOURS = 'docs/profiles/the_untouchables_colours.json'         # a painted colour map; none yet: the colours above
PAT_BANKS = tuple(range(PG_PIC // 2, PG_PIC // 2 + 10))         # not-address: the patterns' banks
OPEN = {n: 'the picture fills its box to the edge' for n in load_profile()['no_margin']}      # no room there for a ring round them
RECOLOUR = {'game': 'the_untouchables', 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'roles': dict(banks=PAT_BANKS, count=128 * 10, body=BODY, inside=INSIDE, outline=RING, open=OPEN),     # not-address: patterns
            'note': 'key = KIND:pPART_ADDRESS:line,byte of the picture; eight values 1-15, 0 = the default'}
scenery_map = scenerypaint.ula_map


def map_key(k):
    name, at = k.rsplit(':', 1)
    y, b = at.split(',')
    return name, int(y), int(b)


def colour_map():
    from . import coloursheet, recolour as rc
    p = rc.build_colours_path(COLOURS)
    p = p if os.path.isabs(p) else os.path.join(HERE, p)
    if not os.path.exists(p):
        return {}
    return {map_key(k) if isinstance(k, str) else k: v for k, v in coloursheet.load(p).items()}


def nex_peek(nex):
    """peek(address, bank) of the tape's parts held in a .nex of this game; bank: the part"""
    parts = nex_parts(nex)
    held = {k: Image(v) for k, v in parts.items()}
    return lambda a, bank=2: held[bank][a]


def nex_parts(nex):
    from .recolour import banks
    have = banks(nex)
    if any(PG_TAPE // 2 + n not in have for n in range(10)):        # not-address: banks of the tape
        raise ValueError('not a build of The Untouchables')
    return {k: (bytes(have[PG_TAPE // 2 + 2 * k - 2])[FRONT:] + bytes(have[PG_TAPE // 2 + 2 * k - 1]))[:BLOCK] for k in range(1, 6)}


def colour_identity(peek):
    """The colour map's keys and the game bytes they follow: every picture."""
    d = hashlib.md5()
    for k, pics in catalogue(load_profile()).items():
        for p in pics:
            a = p.addr if p.addr > 5 else at_('p2.agent.tops') + 256 * (p.addr - 1)       # not-address: the agent's five upper parts
            d.update(bytes(peek(a + i, k) for i in range(2 * p.wide * p.lines if p.addr > 5 else 180)))       # not-address: nine lines of 20
    d.update(bytes(peek(AGENT + i, 2) for i in range(456)))         # not-address: 38 lines of 12
    return {'schema': 1, 'game': GAME, 'engine': GAME, 'keys': 'the_untouchables-2: KIND:pPART_ADDRESS:line,byte', 'inputs': d.hexdigest(), 'geometry': None}


def recolour(nex, cmap):
    """This engine's sprite .nex + a colour map -> (new .nex, info): the start-up recipe made again with the colours"""
    from .recolour import banks
    p = Patch(nex_parts(nex), cmap={map_key(k) if isinstance(k, str) else k: v for k, v in cmap.items()})
    if banks(nex).get(ROM_PAGE // 2, b'')[:len(p.code)] != p.code:
        raise ValueError('not a sprite build of The Untouchables of this version')
    out, changed = startpics.repaint(nex, p, {b: p.extra_banks[b] for b in PAT_BANKS})
    return out, {'banks changed': changed, 'map entries': len(cmap)}


def paint_figures(nex):
    """The pictures of a build as their patterns (figpaint), by kind, part and address"""
    p = Patch(nex_parts(nex))
    out = {}
    for _k, q, i, n in p.numbers:
        out.setdefault(q.name, ('at', []))[1].append((16 * (i % q.tc), 16 * (i // q.tc), n))
    return out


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
        if self.part == 1 and self.kind == 'man':           # one drawer; the record says which way he faces
            base, wide, mir = int(mem[ix + 4]) | int(mem[ix + 5]) << 8, int(mem[ix + 22]) // 2, mem[ix + 3] != 0      # not-address: places in a record
            rows, n, skip, step, buf, top = int(mem[self.op('rows')]), wide, 0, 1, de, (hl - base & 0xFFFF) // (2 * wide)
        elif self.kind in ('man', 'mirror'):
            base, wide = int(mem[ix + 5]) | int(mem[ix + 6]) << 8, int(mem[ix + 9])
            rows, n = int(mem[self.op('rows')]), int(mem[self.op('wide')])
            skip = int(mem[self.op('skip')]) // 2 if self.part != 2 else 0
            step = -1 if self.op('step') and mem[self.op('step')] == 0xD6 else 1
            mir = self.kind == 'mirror'
            ptr, buf = (hl, de) if mir or self.part == 2 else (de, hl)
            top = (ptr - base & 0xFFFF) // (2 * wide)
        else:
            base = R[12] if self.part != 1 else at_('p1.shot.pic')
            rows, n = {'shot': (4 if self.linear or self.part == 1 else 8, 1), 'flash': (b, 2 if a or self.part != 2 else 1), 'agent': (38, 6)}[self.kind]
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
            page = int(mem[self.op('page')]) << 8 if self.part != 1 else 0x9F00       # not-address: part 1's mirror table
            m, i = mem[page + m.astype(int)][:, ::-1], mem[page + i.astype(int)][:, ::-1]
        key = 1 + int(mem[at_('p2.agent.kind')]) if base == AGENT and self.kind == 'agent' else base
        return dict(key=key, wide=wide, rows=rows, n=n, top=top, skip=skip, line=line, col=col, step=step, mir=mir,
                    mask=np.unpackbits(m.astype(np.uint8), axis=1), ink=np.unpackbits(i.astype(np.uint8), axis=1), none=(rows, n) == (1, 1))


NAMES = {s['name'] for s in T.data['sites']}
SITES = {(s.part, s.pc): s for s in (
    Site(1, 'man', 'man'), Site(1, 'shot', 'shot'),
    Site(2, 'man', 'man'), Site(2, 'flash', 'flash'), Site(2, 'shot', 'shot'), Site(2, 'agent', 'agent'),
    Site(3, 'man', 'man'), Site(3, 'mirror', 'mirror'), Site(3, 'flash', 'flash'), Site(3, 'shot', 'shot'),
    Site(4, 'man', 'man', True), Site(4, 'mirror', 'mirror', True), Site(4, 'shot', 'shot', True),
    Site(5, 'man', 'man'), Site(5, 'mirror', 'mirror'), Site(5, 'flash', 'flash'), Site(5, 'shot', 'shot'))}
COMMITS = {(1, at_('p1.commit')): 0, (2, at_('p2.commit')): 0, (3, at_('p3.commit')): 0, (4, at_('p4.commit.main')): 0, (4, at_('p4.commit.b')): 1,
           (5, at_('p5.commit.main')): 0, (5, at_('p5.commit.b')): 1}
PORTRAIT = 2, at_('p2.portrait')
WIPE = 1, at_('p1.blot')
SIGN = {k: at_('p%d.sign' % k) for k in PARTS}
BYTES = {1: b'\xdd\x21\x6f', 2: b'\xcd\x21\xb6', 3: b'\xcd\x9a\xb1', 4: b'\xf3\x0e\x30', 5: b'\xcd\x52\xba'}


class Next(hooklib.NextModel):
    """hooklib's Next with a RAM page at slot 2 or 3 (0x4000-0x7FFF) over the game's own."""

    def __init__(self, sim, patch, **k):
        self.dim, self.pages, self.palette, self.at, self.half, self.window, self.wat = {}, {}, [0] * 512, 0, 0, [0, 255, 0, 191], 0
        for b, v in patch.extra_banks.items():
            for i in (0, 1):
                self.pages[2 * b + i] = bytearray(v.ljust(BANK, b'\0')[i * PAGE:(i + 1) * PAGE])
        self.slots, self.keep = {2: 10, 3: 11}, {}
        hooklib.NextModel.__init__(self, sim, **k)

    def nextreg(self, reg, v):
        hooklib.NextModel.nextreg(self, reg, v)
        if reg in (0x52, 0x53):                 # not-address: a NextReg number
            s, at, mem = reg - 0x50, (reg - 0x50) * PAGE, self.sim.memory       # not-address: a NextReg number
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
        elif reg == 0x40:                       # not-address: a NextReg number
            self.at, self.half = v, 0
        elif reg == 0x41 and self.nr.get(0x43, 0) >> 4 == 6:       # not-address: the sprites' second palette
            self.dim[self.at] = v
            self.at = self.at + 1 & 255
        elif reg == 0x44:                       # not-address: a NextReg number
            self.palette[2 * self.at + self.half] = v
            self.half ^= 1
            self.at = self.at + (not self.half) & 255
        elif reg == 0x1C:                       # not-address: a NextReg number
            self.wat = 0
        elif reg == 0x19:                       # not-address: a NextReg number
            self.window[self.wat] = v
            self.wat = self.wat + 1 & 3

    def layer(self):
        """The sprites over the view: (lines 0-143, 256) of palette place, 0 = none; later numbers in front; the window applied"""
        np = _np()
        out = np.zeros((272, 352), np.int16)    # not-address: room at every side
        for a in self.attrs:
            if a[3] & 0x80 and self.nr.get(0x15, 0) & 1:        # not-address: a NextReg number
                x, y, p = a[0] + 256 * (a[2] & 1), a[1], (a[3] & 63) * 2 + (a[4] >> 6 & 1)
                b = np.frombuffer(bytes(self.pattern[128 * p:128 * p + 128]), np.uint8).reshape(16, 8)
                d = np.stack((b >> 4, b & 15), 2).reshape(16, 16).astype(np.int16)
                d = d[::-1] if a[2] & 4 else d
                d = d[:, ::-1] if a[2] & 8 else d
                spot = out[y:y + 16, x:x + 16]
                d = d[:spot.shape[0], :spot.shape[1]]
                spot[:] = np.where(d > 0, d + (a[2] & 0xF0), spot)
        x0, x1, y0, y1 = self.window
        if self.nr.get(0x15, 0) & 0x22 == 2:    # not-address: over the border, not cut there: the window does nothing
            return out[40:40 + LINES, 32:288]   # not-address: as below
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
        self.frame, self.part, self.sites, self.states = 0, 1, dict(patch.first_part), {}       # part 1 stands loaded
        self.last_begin = None
        self.items, self.shown, self.want, self.n = [], [], None, 0
        self.unlisted = collections.Counter()
        m, r = self.sim.memory, self.sim.registers
        at = patch.syms['SETUP_ORG']
        m[at:at + len(patch.stub_extra)] = patch.stub_extra
        r[12], r[24] = 0xFF00, at               # not-address: a made-up stack
        m[0xFF00:0xFF02] = b'\x00\x50'          # not-address: a way back for the set-up
        self.run(0x5000)                        # not-address: the same reason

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
        pg = self.nx.pages[PG_PART + self.part - 1]
        o = self.patch.syms[name] - SCREEN
        return int.from_bytes(pg[o:o + n], 'little')

    def put(self, name, v, n=1):
        pg = self.nx.pages[PG_PART + self.part - 1]
        o = self.patch.syms[name] - SCREEN
        pg[o:o + n] = (v & (1 << 8 * n) - 1).to_bytes(n, 'little')

    lean = None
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
            nx.nextreg(0x53, 11)                # not-address: a NextReg number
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
        if (self.part, pc) == PORTRAIT:
            self.lean = (4 if mem[at_('p2.side')] == 0xA5 else 20) if mem[at_('p2.leaning')] else None      # not-address: the columns it begins at
            self.c['passes with the portrait'] += self.lean is not None
            return None
        if (self.part, pc) == WIPE:
            return self.wipe(R, mem)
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
        self.part, self.items, self.shown, self.want, self.lean = k, [], [], None, None
        self.sites = {}
        if k:
            for a in [q for n, q in [*SITES, *COMMITS, WIPE] if n == k]:
                self.sites[a] = p[0][a:a + 3]
                if p[0][a] not in (0xC3, 0xCD):
                    self.fail('a place of the part is not patched', (k, '%04X' % a))
            part = self.patch.parts[k]
            d = [i for i in range(0x1000, len(part)) if flat[at_('view.game') + i] != part[i]]       # not-address: past the back buffer
            self.c['bytes of a part unlike the tape'] = max(self.c['bytes of a part unlike the tape'], len(d))
        self.same('part', R, flat, o, p, (15,), [(R[24], R[24] + 3)] + [(R[12] - 40, R[12])])
        if self.nx.nr.get(0x15, 0) & 1 or any(a[3] & 0x80 for a in self.nx.attrs):      # not-address: a NextReg number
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

    def faded(self):
        """The sprites are shown from the second palette (a fade's)"""
        return bool(self.nx.nr.get(0x43, 0) & 8)        # not-address: a NextReg number

    def fill(self, R, mem):
        flat = bytes(mem)
        on = self.nx.nr.get(0x15, 0) & 1        # not-address: a NextReg number
        o, p = self.go(R, flat, R[24] + 3), self.go(R, flat, R[24] + 3, {R[24]: self.patch.sites[3][2]})
        self.same('fill', R, flat, o, p, (15,), [(R[24], R[24] + 3), (R[12] - 10, R[12])])
        whole = (R[6] << 8 | R[7]) in (at_('fill.view.a'), at_('fill.view.b'), ATTRS) and R[2] >= 28        # not-address: columns of the view
        self.c['the view is filled'] += whole
        ret = int(mem[R[12]]) | int(mem[R[12] + 1 & 0xFFFF]) << 8
        ink, paper = R[0] & 7, R[0] >> 3 & 7
        if whole and mem[ret] == 0xD9 and mem[ret + 1 & 0xFFFF] == 0x10 and ink != paper:     # not-address: EXX / DJNZ
            self.c['steps of a fade'] += 1
            if on:                              # the original's figure dots stay in its picture: ours take the step's colours
                b = R[0] >> 3 & 8
                want = [ULA[b + (ink if i & 15 in (BLACK, INSIDE) else paper)] for i in range(64)]       # not-address: entries
                if not self.nx.nr.get(0x15, 0) & 1 or not self.faded() or [self.nx.dim.get(i) for i in range(64)] != want:        # not-address: as above
                    self.fail('the figures do not fade with their scene')
        elif whole and self.nx.nr.get(0x15, 0) & 1:     # not-address: a NextReg number
            self.fail('the figures stay when the view is filled')

    last_copy, still = 0, None

    def idle(self, n, m):
        """Each frame: figures on show and no copy for half a second: the view under them must stand still (a wipe or a text would show them on it)"""
        if n - self.last_copy < 25 or n % 5 or not self.last_copy or not self.nx.nr.get(0x15, 0) & 1 or not any(a[3] & 0x80 for a in self.nx.attrs):       # not-address: frames, NextReg
            return
        y1, v = VIEW[self.part][2] // 8, m.view()
        now = (b'' if self.faded() else bytes(v[0x5820:0x5820 + 32 * y1])) + bytes(v[0x4020:0x4040])      # not-address: the view's attributes and a line of its dots
        if self.still and self.still[0] == (self.last_copy, self.faded()) and self.still[1] != now:
            self.fail('the figures stay on a view that is no longer theirs', (self.part, n - self.last_copy))
        self.still = (self.last_copy, self.faded()), now

    def wipe(self, R, mem):
        flat = bytes(mem)
        o, p = self.go(R, flat, R[24] + 4), self.go(R, flat, R[24] + 4, self.sites)
        self.same('wipe', R, flat, o, p, (0, 15), [(R[12] - 10, R[12])])
        self.c['the view is wiped'] += 1
        if self.nx.nr.get(0x15, 0) & 1:         # not-address: a NextReg number
            self.fail('the figures stay when the view is wiped')

    def draw(self, site, R, mem):
        flat, k = bytes(mem), self.part
        it = site.item(R, mem)
        self.n += 1
        wait = self.n % self.every == 1
        self.put('v_owed', 0 if wait else -16000, 2)
        o = self.go(R, flat, site.exit)
        dead = set(range(8)) | ({12} if k <= 2 or site.kind in ('shot', 'flash') else set()) | (set(range(16, 18)) if k == 1 else set())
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
            if not -500 - t // 40 < own - t < 1500:      # not-address: T, two lines and 2.5 % less to seven lines more
                self.fail('the time is not the original\'s', (k, site.name, int(t), int(own)))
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
            self.states.setdefault((k, 'begin'), self.last_begin or ([*R[:24], at_('part.start'), *R[25:]], flat))

    def compose(self, items, mem):
        """What the original's buffer shows of the figures, in the build's colours, and whose dots they are"""
        np = _np()
        out, who = np.zeros((LINES + 16, 256), np.int16), np.zeros((LINES + 16, 256), np.int16)
        for n, it in enumerate(items):
            box = self.patch.boxes[self.part, it['key']]
            cut = box[it['top']:it['top'] + it['rows'], 8 * it['skip']:8 * (it['skip'] + it['n'])]
            size = next(p.lines for p in self.patch.pics[self.part] if p.addr == it['key']) - it['top']
            if self.part == 1 and it['rows'] > size:            # a man changes his picture a pass before its size: the lines of the next picture stay out
                self.c['passes with lines of the next picture left out'] += 1
                it['rows'], cut = size, cut[:size]
                it['mask'], it['ink'] = it['mask'][:size], it['ink'][:size]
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
        if self.part == 2 and self.lean is not None:            # drawn over the figures where the game said when it drew it
            col = self.lean
            out[:56, 8 * col:8 * col + 56] = 0
            who[:56, 8 * col:8 * col + 56] = 0
        x0, x1, y1 = VIEW[self.part]
        for v in (out, who):
            v[:, :x0], v[:, x1:], v[y1:] = 0, 0, 0
        return out, who

    def commit(self, pc, R, mem):
        np, flat, self.last_copy = _np(), bytes(mem), self.frame
        self.put('v_owed', -16000, 2)
        o, p = self.go(R, flat, pc + 3), self.go(R, flat, pc + 3, self.sites)
        self.same('commit', R, flat, o, p, (), [(R[12] - 4, R[12])])
        self.c['T of a list'] = max(self.c['T of a list'], int(p[2]))
        self.c['passes'] += 1
        self.c['passes part %d' % self.part] += 1
        if self.faded():
            self.fail('the figures keep a fade\'s colours')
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
            elif mine.any():
                self.own.figures += 1
        self.seen.add(self.frame, need, got)
        self.shown, self.items, self.lean = self.items, [], None


COMMON = {at_('part.start'), at_('tape.header'), at_('tape.block'), at_('fill.entry')}
PCS = sorted({a for _k, a in list(SITES) + list(COMMITS) + [PORTRAIT, WIPE]} | COMMON)


def _hit(chk, limits=None):
    def hit(n, m):
        chk.frame = n
        pc = m.reg('pc')
        if (limits is None or limits(n)) and (pc < 3 * BANK or not m.out7ffd & 7) and (pc in COMMON or (chk.part, pc) in SITES or (chk.part, pc) in COMMITS or (chk.part, pc) in (PORTRAIT, WIPE)):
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
        chk.idle(n, m)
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
    designsim.play(m, frames, PCS, _hit(chk), keys=keys, each=chk.idle)
    return chk


def hook_times(checker):
    """The patched places' 3.5 MHz T: (the original's, the build's), the draws that were timed"""
    return checker.chk.c['T original'], checker.chk.c['T build']


# ---- unit cases and broken builds ----------------------------------------------------------------------------------------

def _case(chk, site, state, p, line, col, top=0, rows=None, skip=0, n=None, up=False, late=False, port=None, face=0):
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
        if site.part == 1:
            mem[ix + 4:ix + 6], mem[ix + 3], mem[ix + 22] = p.addr.to_bytes(2, 'little'), face, 2 * p.wide       # not-address: places in a record
        else:
            mem[ix + 5:ix + 7] = p.addr.to_bytes(2, 'little')
            mem[ix + 8], mem[ix + 9] = rows, p.wide
        ptr, first = p.addr + 2 * p.wide * top, site.kind == 'mirror' or site.part <= 2
        pair(6, ptr if first else buf)
        pair(4, buf if first else ptr)
        mem[site.op('rows')] = rows
        if site.part != 1:
            mem[site.op('wide')] = n
        if site.op('skip') and site.part > 2:
            mem[site.op('skip')] = 2 * skip
        if site.op('step'):
            mem[site.op('step')] = 0xD6 if up else 0xC6     # not-address: SUB n, ADD A,n
        if site.part != 1:
            jump(mem, site, n, 2 * (p.wide - skip - n))
        if site.kind == 'man' and site.part > 2:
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
        mem[at_('p2.side')], mem[at_('p2.lean')] = {None: (0, 0), 4: (0xA5, 0), 20: (0xB4, 0x1C)}[port]      # not-address: the game's own values
    R[26] = 1 if late and site.kind in ('man', 'mirror') and site.part > 2 else R[26]
    chk.line = 247 if late else 20              # not-address: lines of the beam
    chk.draw(site, R, np.frombuffer(bytes(mem), np.uint8))
    chk.line = 20
    chk.lean = port
    pc = next(a for k, a in COMMITS if k == site.part)
    C = list(R)
    C[24], C[26], C[12] = pc, 0, 0xFFFD         # not-address: the loop's own stack
    chk.commit(pc, C, np.frombuffer(bytes(mem), np.uint8))
    chk.c['unit cases'] += 1


def jump(mem, site, n, after):
    """A drawer enters its line at the byte pair it starts with: the operand of that jump, and the bytes left out behind it"""
    mem[site.op('jump')] = mem[site.op('jumps') + n]
    if site.op('after'):
        mem[site.op('after')] = after


def unit_tests(patch, states, neg=False, enough=None):
    """Every picture whole and cut at each side by each of its drawers, and the ways the recording may not take -> Counter"""
    chk = Checker(patch, every=9)
    for k in PARTS:
        sites, lent = [s for (q, _a), s in SITES.items() if q == k], next((v for (q, a), v in states.items() if q == k and a != 'begin'), None)
        if lent is None:
            chk.c['no state for a part!'] += 1
            continue
        R, flat = states[k, 'begin']
        chk.begin(R, _np().frombuffer(flat, _np().uint8))
        for s in sites:
            st = states.get((k, s.pc))
            if st is None and s.kind == 'shot':         # a bullet not fired so far: its drawer reads only SP and HL, which the case sets
                st = lent[0][:24] + [s.pc] + lent[0][25:26] + [0] + lent[0][27:], lent[1]
            if st is None:
                chk.c['no state for a drawer!'] += 1
                continue
            chk.c['drawers'] += 1
            mine = [p for p in patch.pics[k] if ({'shot': p.shot, 'flash': p.kind == 'flash', 'agent': p.agent}.get(s.kind, not p.shot and p.kind != 'flash' and not p.agent))]
            for i, p in enumerate(mine):
                w, h = p.wide, p.lines
                lo, hi = VIEW[k][0] // 8, VIEW[k][1] // 8
                mid = lo + (3 + 5 * i) % max(1, hi - lo - w)
                if s.kind not in ('man', 'mirror'):
                    for line, col in ((8 + i, mid), (40 + i, mid)) if s.kind != 'agent' else ((106, mid),):
                        _case(chk, s, st, p, line, col)
                    continue
                _case(chk, s, st, p, 20 + i % 40, mid, late=i % 3 == 1)
                if k == 2:
                    for side in (4, 20):
                        for c in (side - 1, side + 2, side + 6):
                            _case(chk, s, st, p, 12 + i % 50, min(c, hi - w), port=side)
                if neg and i % 7:
                    continue
                cut = 1 + i % h
                if k == 1:                      # facing the other way, at both sides of the view, over its lower edge as the game cuts it
                    _case(chk, s, st, p, 20 + i % 40, mid, face=1)
                    for c in (1, hi - 1, hi - w + 1):
                        for f in (0, 1):
                            _case(chk, s, st, p, 40 + i % 30, c, face=f)
                    _case(chk, s, st, p, 0, mid, top=min(cut, h - 1), face=1)
                _case(chk, s, st, p, 0, mid, top=min(cut, h - 1))
                _case(chk, s, st, p, VIEW[k][2] - cut if cut < h else 0, mid, rows=cut)
                if k > 2 and w > 1:
                    for c in range(1, w):
                        _case(chk, s, st, p, 30, lo, skip=c)
                        _case(chk, s, st, p, 30, hi - c, n=c)
                if k == 4:
                    _case(chk, s, st, p, 90 + i % 40, mid, up=True)
                    _case(chk, s, st, p, VIEW[k][2] - 2, mid, top=min(cut, h - 1), up=True)
                    _case(chk, s, st, p, min(cut, 60) - 1, mid, rows=min(cut, 60), up=True)
                    if w > 1:
                        _case(chk, s, st, p, 100, lo, skip=1, up=True)
            if s.kind in ('man', 'mirror'):             # a picture the build does not hold: the game draws it
                _case(chk, s, st, Pic(k, NOWHERE, 3, 20, 'gang'), 30, 8)
            if enough and sum(v for q, v in chk.c.items() if q.endswith('!')) >= enough:
                unit_tests.ex = dict(chk.ex)
                return chk.c
        if chk.n:
            fill_case(chk, k)
        if k == 1:
            chk.nx.nr[0x15] = 1                 # not-address: a NextReg number
            chk.wipe([*lent[0][:12], 0xFFF0, *lent[0][13:24], WIPE[1], *lent[0][25:]], _np().frombuffer(lent[1], _np().uint8))       # not-address: the game's stack
        if not neg and not chk.c['interrupts taken late'] and k > 2:
            chk.fail('no interrupt was taken late', (k,))
    unit_tests.ex, unit_tests.last = dict(chk.ex), chk
    return chk.c


def fill_case(chk, k):
    """The view and the whole screen filled with the figures on show: a clear takes them off; a fade's step gives them
    its colours, its last step takes them off"""
    mem = bytearray(0x10000)                    # not-address: the whole memory
    mem[SCREEN:LIFT] = bytes(chk.patch.bank5)
    entry, old, _new = chk.patch.sites[3]       # the original's own first instruction, whether this build was applied to a state or not
    mem[entry:entry + 3] = old
    fader, plain = 0x9000, 0x9004               # not-address: made-up callers, one of them a fade's
    mem[fader:fader + 2] = b'\xd9\x10'
    view = at_('fill.view.b' if k in (3, 5) else 'fill.view.a'), 32 if k in (3, 5) else 28, 18
    for v, wide, rows in (view, (ATTRS, 32, 24)):
        for ret, attr in ((plain, 0x68), (fader, 0x68), (fader, 0x50), (fader, 0x00)):       # not-address: attributes
            chk.nx.nr[0x15] = 1             # not-address: a NextReg number. The palette stays as the last step left it: the next list must undo it
            R = [0] * 29
            R[0], R[6], R[7], R[2], R[3], R[12], R[24], R[26] = attr, v >> 8, v & 255, wide, rows, 0xFFF0, at_('fill.entry'), 0       # not-address: the filler's call
            mem[0xFFF0:0xFFF2] = ret.to_bytes(2, 'little')  # not-address: the made-up stack
            chk.fill(R, _np().frombuffer(bytes(mem), _np().uint8))


def negative_patches(tape):
    """name -> a build with one fault planted"""
    p = lambda **k: Patch(tape, **k)            # noqa: E731
    ret = b'\xc9'
    return [('a drawer adds no sprite', p(poke={'figure': b'\xb7\xc9'})), ('cuts are not made', p(poke={'cut.turn': ret, 'cut.four': b'\x3e\x04\xed\x31\xc9'})),
            ('upside down is not seen', p(poke={'upwards': ret})), ('the list is not reset', p(poke={'fresh': ret})),
            ('the last list\'s sprites stay', p(poke={'show.neg_left': b'\x18\x08'})), ('the figures stay on a filled view', p(poke={'h_fill.neg_fill': bytes(4)})),
            ('the figures stay when the whole screen fades', p(poke={'h_fill.neg_all': bytes(3)})),
            ('the figures keep their colours over a fade', p(poke={'h_fade.neg_dim': bytes(3)})), ('a fade\'s colours stay', p(poke={'show.neg_bright': bytes(4)})),
            ('a part is not patched', p(poke={'h_part.neg_patch': b'\x09\x00'})), ('the figures stay on a wiped view', p(poke={'h_wipe.neg_wipe': bytes(4)})), ('IX is lost', p(poke={('leave', 7): bytes(4)})),
            ('no time is given back', p(poke={'settle': ret})), ('the window ends at the same line in every part', p(poke={('begin.rows', 4): b'\x3e\xe8\x00'})),
            ('part 1: the way a man faces is not seen', p(poke={'h1_man.way': bytes(3)}))]


def plain_faults(plain, tape):
    """The plain build brings the tape's own bytes, changes two CALLs and no more -> problems"""
    chk, out = Checker(Patch(tape)), []
    chk.patch, chk.nx.pages = plain, {**chk.nx.pages, **{2 * b + i: bytearray(v.ljust(BANK, b'\0')[i * PAGE:(i + 1) * PAGE])
                                                         for b, v in plain.extra_banks.items() for i in (0, 1)}}
    if [a for a, _o, _n in plain.sites] != [at_('tape.header'), at_('tape.block')] or plain.stub_extra or getattr(plain, 'start_pictures', None):
        out.append('the plain build carries more than its tape')
    for want in range(0xB1, 0xB6):              # not-address: the parts' names on the tape
        for pc in (at_('tape.header'), at_('tape.block')):
            mem = bytearray(0x10000)            # not-address: the whole memory
            mem[at_('tape.want')] = want
            R = [0] * 29
            R[12], R[24], R[25] = 0xFFF0, pc, 0       # not-address: a made-up stack
            chk.tape(pc, R, _np().frombuffer(bytes(mem), _np().uint8))
    return out + [k for k, v in chk.c.items() if k.endswith('!')]


def build(z80, tape, out, name, say=print):
    import copy
    from . import z80tonex as zt
    from .nextboot import check
    good, patch, cmap = True, None, colour_map()
    for label, tail, patch in (('Plain', '', Plain(tape)), ('Outline', '_nooutline', Patch(tape, outline=False, cmap=cmap)), ('Sprites', '_sprites', Patch(tape, cmap=cmap))):
        path = os.path.join(out, name + tail + '.nex')
        conv = zt.convert(z80, path, None, True, quiet=True, patch=patch, keep_printer_buffer=True)
        at = (conv[1], conv[1] + len(conv[2]))
        boot = tailplace.boot_check if patch.tail_addr is None and getattr(patch, 'tail_place', None) else None
        bad = (boot(path, z80, copy.deepcopy(patch)) + boot(path, z80, copy.deepcopy(patch), nexload=True) if boot else
               check(path, z80, copy.deepcopy(patch), at) + check(path, z80, copy.deepcopy(patch), at, nexload=True))
        with open(path, 'rb') as f:
            md5 = hashlib.md5(f.read()).hexdigest()
        say('%-10s: %s  %s  tail %04X  boot %s' % (label, os.path.basename(path), md5, conv[1], 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:300]))
        good = good and not bad
    return good, patch


FREE = 700                                      # not-address: frames of each part played with no recording


def auto(a, z80, name, out, say):
    from . import tapeset
    say('Game      : %s' % name)
    say('Engine    : %s (the figures of all five parts as sprites, pictures made at start-up, the tape\'s parts from memory)' % GAME)
    given = [str(t) for t in getattr(a, 'tape', None) or ()]
    if not given:                                               # a tool that names none: the reference folder's
        try:
            given = [reference_tape()]
        except ValueError:
            raise SystemExit('The Untouchables needs its tape: --tape FILE')
    tapeset.load(given, TAPE_SETS)
    parts = tape_parts(given[0])
    ok, patch = build(z80, parts, out, name, say)
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        json.dump({'default': name + '_sprites.nex', 'plain': name + '.nex', 'toggles': figoutline.toggle(name + '_nooutline.nex'), 'other': []}, f, indent=1)
    bad = plain_faults(Plain(parts), parts)
    broken = Plain(parts)
    broken.extra_banks = dict(broken.extra_banks)
    broken.extra_banks[PG_TAPE // 2 + 6] = bytes(FRONT) + bytes(BANK - FRONT)       # not-address: part 4's first bank
    missed = not plain_faults(broken, parts)
    say('Plain     : the tape\'s parts from memory -> %s; negative control: %s' % ('its own bytes' if not bad else 'FAILED %s' % bad, 'MISSED' if missed else 'caught'))
    ok, states = ok and not bad and not missed, {}
    quick = getattr(a, 'quick', None)
    for i, r in enumerate(list(a.rzx or [])):
        c, ex, _st = verify(patch, r, stop=quick, collect=1)
        chk = verify.last
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        states.update(chk.states)
        if not i:
            for k in PARTS:                     # each part on its own as well: a short run of the recording is part 1 only
                f = Checker(patch, 1)
                f.seen, f.own = chk.seen, chk.own
                free_run(patch, z80, k, FREE, chk=f)
                states.update({q: v for q, v in f.states.items() if q not in states})
                fails.update({'part %d alone: %s' % (k, q): v for q, v in f.c.items() if q.endswith('!')})
                ex.update({'part %d alone: %s' % (k, q): v for q, v in f.ex.items() if q != 'times'})
                if f.c['passes'] < 40 or not f.c['draws']:      # not-address: passes
                    fails['part %d did not run' % k] = 1
                say('Alone     : part %d, %d passes, %d draws, %d sprite dots; hooks T original %d, build %d -> %s' % (
                    k, f.c['passes'], f.c['draws'], f.c['sprite dots compared'], f.c['T original'], f.c['T build'],
                    'PASS' if not any(q.endswith('!') for q in f.c) else 'FAIL'))
        text = spritecheck.report(runchecks.RUN, chk.seen, declared='')
        if chk.seen.without or not chk.seen.figures:
            fails['figures without a sprite'] = chk.seen.without
        looks = lookcheck.own(runchecks.RUN, chk.own, source='data')
        if chk.own.wrong or not chk.own.figures:
            fails['a figure is not drawn as the original draws it'] = 1
        ex.pop('times', None)
        say('Verify    : %s  %d frames; passes %s; %d draws, %d given back, %d sprite dots, most sprites %d, parts from memory %d; %s -> %s' % (
            os.path.basename(str(r)), c['frames'], '/'.join(str(c['passes part %d' % k]) for k in PARTS), c['draws'], c['draws given back'], c['sprite dots compared'],
            c['most sprites'], c['parts from memory'], text, 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        say('            hooks T original %d, build %d; a list %d T at most; unlisted %s' % (c['T original'], c['T build'], c['T of a list'], str(dict(chk.unlisted))[:300]))
        say('            ' + looks)
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:220]))
        if not i:
            u = unit_tests(patch, states)
            fails.update({k: v for k, v in u.items() if k.endswith('!')})
            say('Unit      : %d cases, %d drawers, every picture by each drawer of its kind, all cuts; interrupts taken late %d -> %s' % (u['unit cases'], u['drawers'], u['interrupts taken late'],
                'PASS' if not any(k.endswith('!') for k in u) else 'FAIL %s' % str({k: v[:2] for k, v in unit_tests.ex.items() if k != 'times'})[:500]))
            outcomes = {}
            for n, p in negative_patches(parts):
                bad = sorted(k for k in unit_tests(p, states, neg=True, enough=3) if k.endswith('!'))
                outcomes[n] = bool(bad)
                say('Negative  : %s -> %s' % (n, 'caught (%s)' % bad[0][:-1] if bad else 'MISSED'))
            runchecks.negatives(runchecks.RUN, outcomes)
            say('Negative  : %d of %d caught' % (sum(outcomes.values()), len(outcomes)))
            ok = ok and all(outcomes.values())
            vis = [chk.own.figures, 0, chk.own.figures]
            ok = visiblecheck.report(runchecks.RUN, 'the buffer under each draw: the build writes none of the figure', *vis).get('status') != 'fail' and ok
        ok = ok and not fails
    if not a.rzx:
        say('Verify    : no recording: build only')
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
