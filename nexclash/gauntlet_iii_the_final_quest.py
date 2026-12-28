"""Gauntlet III: The Final Quest (U.S. Gold 1991, 128K tape) - engine 'gauntlet_iii_the_final_quest': figures in colours of their own on
Layer 2, all eight worlds from memory.
Facts and decisions: games/gauntlet_iii_the_final_quest.md; hooks: asm/gauntlet_iii_the_final_quest_hooks.asm; places: docs/sites.

Every pass the game draws map and figures into a view buffer and copies it to the screen. The build leaves the figures out of the buffer and
puts them, in the same order and behind the same scenery, on a hidden Layer 2 picture that is shown with the next copy. Every picture of
the eight heroes and of the forty levels stands ready coloured in Next pages, one byte a dot, with room for a line round it. The tape's
blocks lie packed in Next pages too: both loaders of the game take them from there.

verify() replays a recording on the original. At every hooked routine the original's code and the build's real code run from the same
state on two simulators (the build's with the Next's slots, Layer 2 and speeds); registers, memory, screen and buffer are compared, and
Layer 2 with a picture this module works out from the game's own masks, front masks and order.
"""
import collections
import functools
import hashlib
import json
import os

from . import enginekit, hooklib, hwaddr, scenerypaint, sitetable, spritecheck, z80n

GAME = 'gauntlet_iii_the_final_quest'
T = sitetable.load(GAME)


def S(n):
    return T.site('local.' + n)


PAGE = hwaddr.BANK_SIZE // 2
ORG = 0x2000                                    # not-address: slot 1, where the hooks' page stands
PG_HOOK, PG_LV, PG_L2, PG_FREE = 24, 25, 26, 35           # not-address: Next pages: hooks, lists, Layer 2 (9), pictures and blocks from here
PG_LAST = 95                                    # not-address: the last page of a Next with 1 MB
TRANS, BLACK = 0xE3, 0x00                       # not-address: Layer 2 colours RRRGGGBB
DARK_WHITE, WHITE = 0xB6, 0xFF                  # not-address: as above
TAIL, TAIL_ROOM = 0x745E, 128                   # not-address: zeros that the front end never runs and no recording reads unwritten; block 6 lies over them
LEFT, RIGHT, LINES, SHIFT = 16, 240, 128, 8     # not-address: the view on the screen; how far right the picture lies in Layer 2
BUF = S('buffer')
HEROES = ('hero_1', 'hero_2', 'hero_3', 'hero_4', 'hero_5', 'hero_6', 'hero_7', 'hero_8')      # not-address: in the tape's order
FIXED = {'arrow': (0x7098,), 'magic': (0x7800,), 'treasure': (0x7840,), 'drink': (0x7880,), 'drink_2': (0x78C0,),                 # not-address: pictures here
         'burst': (0x7900, 0x7940, 0x7980, 0x79C0)}                                                                               # not-address: as above
HERO_PIC = [(192 * i, 32) for i in range(20)] + [(0xF00 + 64 * i, 16) for i in range(8)]                                             # not-address: places in a hero's 4,352 bytes
HERO_LEN, NEVER = 0x1100, 0x900                 # not-address: its bytes; from here on pictures that are never turned round
SIZE = {0: (2, 16), 1: (3, 32), 2: (3, 24)}     # a type's size: bytes, lines
PARTS = ('body', 'inside', 'line')              # the game's ink; its mask without ink; the line added round both
NSLOT = 6                                       # kinds of a level that have palette entries of their own at a time
_FREE = [i for i in range(256) if i & 0x21 == 0x21]     # not-address: the lowest bits of green and blue: entries beside a colour that stays
_KINDS = HEROES + ('hero_shot',) + tuple(FIXED)
ENTRY = {(k, p): _FREE[3 * i + j] for i, k in enumerate(_KINDS + tuple(range(NSLOT))) for j, p in enumerate(PARTS)}
BLACK_AT = _FREE[63]                            # not-address: a black for painting
COLOUR = dict({k: DARK_WHITE for k in HEROES}, hero_shot=WHITE, arrow=WHITE, magic=0xE7, treasure=0xB4, drink=0xE0, drink_2=0x16, burst=WHITE)      # not-address: RRRGGGBB here
CALM = (0xB4, 0x16, 0xA0, 0xA2, 0x14)              # not-address: a monster's colour: dark yellow, cyan, red, magenta, green
BRIGHT = (0xFF, 0xE0, 0x1F, 0xE7, 0xFC, 0x1C)      # not-address: white and the bright ones, where no calm one stands apart
APART = 11000                                      # not-address: a calm colour this far (squared) from floor, line, hero and neighbours will do
SPECTRUM = (0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6)     # not-address: the eight colours
JP = 0xC3                                       # not-address: an instruction
# place in the game's own block, the bytes there, the piece that is called: an instruction and the label
HOOKS = (('plot.tall', '110c68', 'e_32', JP), ('plot.mid', '112468', 'e_24', JP), ('plot.small', '113c68', 'e_16', JP),
         ('map.draw', '3aa88c', 'e_map', JP), ('copy.view', 'fd2102', 'e_copy', JP), ('char.print', 'c5d5e5', 'e_char', JP),
         ('turn.picture', '7cb528', 'e_turn', JP), ('level.load', '3a0183', 'e_level', JP), ('world.load.call', 'cd9d80', 'e_load', 0xCD))
scenery_map = scenerypaint.ula_map


def _np():
    import numpy
    return numpy


def load_profile():
    return enginekit.load_profile(GAME)


def is_gauntlet_iii_the_final_quest(snap):
    """The front end's loader at its places, in a SkoolKit snapshot or a z80tonex one (the game itself comes later, from the tape)."""
    if hasattr(snap, 'banks') and not isinstance(snap.banks, (bytes, bytearray)):
        if not getattr(snap, 'is128', True) or not snap.banks[2]:
            return False
        at = lambda a, n: bytes(snap.banks[2][a - 0x8000:a - 0x8000 + n])               # not-address: a bank's start
    else:
        at = lambda a, n: bytes(snap.memory[a:a + n])
    return all(at(T.site(n), len(T.expected(n))) == T.expected(n) for n in ('local.front.load.begin', 'local.front.load.call', 'local.front.load.body'))


# ---- the tape -----------------------------------------------------------------------------------------------------------
class Tape:
    """The blocks by the last character of their names, and the forty levels."""

    def __init__(self, path):
        d, i, head, self.blocks, self.to = open(path, 'rb').read(), 0, None, {}, {}
        while i < len(d):
            n = d[i] | d[i + 1] << 8
            b = d[i + 3:i + 1 + n]
            if n == 19 and not d[i + 2]:                                        # not-address: a header's length
                head = b
            elif head is not None:
                name = head[1:11].decode('latin1')
                if name.startswith('gau3-'):
                    c = name[5]
                    if c not in self.blocks:
                        self.blocks[c], self.to[c] = b, head[13] | head[14] << 8
                head = None
            i += 2 + n
        want = [chr(49 + i) for i in range(7)] + [chr(65 + i) for i in range(32)]                   # not-address: characters here
        if sorted(self.blocks) != sorted(want):
            raise ValueError('not the tape of Gauntlet III: blocks %s' % ''.join(sorted(self.blocks)))
        self.names, self.main, self.bank3 = want, self.blocks['6'], self.blocks['7']
        for n, old, _to, _op in HOOKS:
            if self.game(S(n), 3) != bytes.fromhex(old):
                raise ValueError('unexpected code at %04X in the tape\'s block 6' % S(n))
        self.heroes = self.blocks['3'] + self.blocks['4'] + self.blocks['5']
        self.levels = [self.level(w, n) for w in range(8) for n in range(5)]    # not-address: worlds, levels

    def game(self, a, n):
        a -= self.to['6']
        return self.main[a:a + n]

    def level(self, world, number):
        """-> dict attr, groups [(first type, how many, size, step to the second picture, step to the next, address)], data (0x9200 up)"""
        b3 = lambda a: self.bank3[a - 0xC000]                                   # not-address: bank 3 stands there
        w3 = lambda a: b3(a) | b3(a + 1) << 8
        t = self.game(S('world.table') + 2 * world, 2)
        a = w3((t[0] | t[1] << 8) + 1 + 2 * (number + 1)) + 4                   # not-address: the map's two addresses first
        attr, a = b3(a), a + 8                                                  # not-address: colour and seven more
        pics, data = self.blocks[chr(65 + 4 * world + 3)], b''                  # not-address: a world's fourth part
        n, a = b3(a), a + 1
        for _ in range(n):
            s = w3(a) - 0xC000                                                  # not-address: as above
            data, a = data + pics[s:s + w3(a + 2)], a + 4
        n, a, at, typ, groups = b3(a), a + 1, 0x9200, 53, []                    # not-address: where they go; the first type of a level
        for _ in range(n):
            many, flags, two, step = (b3(a + i) for i in range(4))
            step += two                                         # the loader goes on from the second picture
            groups.append((typ, many, flags & 3, two, step, at))
            at, typ, a = at + many * step, typ + many, a + 4
        return {'world': world, 'number': number, 'attr': attr, 'groups': groups, 'data': data}


@functools.lru_cache(maxsize=2)
def tape(path):
    return Tape(path)


# ---- pictures -----------------------------------------------------------------------------------------------------------
def shape(raw, wide):
    """A picture's bytes (ink, mask) -> lines + 2 x dots + 2: 0 nothing, 1 body, 2 inside, 3 the line round it"""
    np = _np()
    d = np.frombuffer(bytes(raw), np.uint8).reshape(-1, wide, 2)
    ink = np.unpackbits(d[:, :, 0], axis=1)
    solid = (np.unpackbits(d[:, :, 1], axis=1) == 0) | (ink == 1)
    s, i = np.pad(solid, 1), np.pad(ink == 1, 1)
    g = np.pad(s, 1)
    line = (g[:-2, 1:-1] | g[2:, 1:-1] | g[1:-1, :-2] | g[1:-1, 2:]) & ~s
    return np.where(i, 1, np.where(s, 2, np.where(line, 3, 0))).astype(np.uint8)


def _far(a, b):
    f = lambda c: ((c >> 5) * 36, (c >> 2 & 7) * 36, (c & 3) * 85)              # not-address: levels of a colour
    return sum((x - y) ** 2 for x, y in zip(f(a), f(b)))


class Library:
    """Every picture of the game: pictures[(kind, bytes)] = shape; kinds of the levels, their palette slots and colours; lists."""

    def __init__(self, tp):
        self.tp, self.pics, self.order = tp, {}, []
        self.fixed = {}                                         # address -> picture key
        for k, places in FIXED.items():
            for a in places:
                self.fixed[a] = self.add(k, tp.game(a, 64), 2)
        self.heroes = [[self.add('hero_shot' if h == 16 else HEROES[n], tp.heroes[n * HERO_LEN + o:n * HERO_LEN + o + h * (4 if h == 16 else 6)],
                                 2 if h == 16 else 3) for o, h in HERO_PIC] for n in range(8)]                 # not-address: a hero's
        kinds, self.levels, self.where = {}, [], {}
        for lv in tp.levels:
            at, last = {}, None
            for typ, many, size, two, step, a in lv['groups']:
                w, h = SIZE[size]
                n = w * h * 2
                first = lv['data'][a - 0x9200:a - 0x9200 + n]                    # not-address: a level's pictures
                if last and last[1] == size and last[2] and not two and size:
                    kind = last[0]                              # the same monster's second set
                else:
                    kind = kinds.setdefault((size, first), 'monster_%02d' % (len(kinds) + 1) if size else 'thing_%02d' % (len(kinds) + 1))
                last = (kind, size, two)
                self.where.setdefault(kind, set()).add((lv['world'], lv['number']))
                for i in range(many):
                    for q in (a + i * step, a + i * step + two):
                        at[q] = self.add(kind, lv['data'][q - 0x9200:q - 0x9200 + n], w)                      # not-address: as above
            self.levels.append(at)
        self.kinds = sorted(kinds.values())
        together = collections.defaultdict(set)
        for at in self.levels:
            ks = {k for k, _b in at.values()}
            for k in ks:
                together[k] |= ks - {k}
        self.slot, self.colour = {}, {}
        for k in sorted(self.kinds, key=lambda k: (-len(together[k]), k)):
            self.slot[k] = next(i for i in range(NSLOT) if i not in {self.slot.get(o) for o in together[k]})
            seen = {c for w, n in self.where[k] for c in (tp.levels[5 * w + n]['attr'],)}                      # not-address: levels of a world
            back = {SPECTRUM[c & 7] | (SPECTRUM[c & 7] << 1 & 0x49 if c & 64 else 0) for c in seen} | {SPECTRUM[c >> 3 & 7] for c in seen}      # not-address: bits of an attribute
            taken = {self.colour[o] for o in together[k] if o in self.colour}
            score = lambda c: min([_far(c, b) for b in back | {BLACK}] + [_far(c, DARK_WHITE) * 2] + [_far(c, o) for o in taken])
            calm = max(CALM, key=lambda c: (score(c), -CALM.index(c)))
            self.colour[k] = calm if score(calm) >= APART else max(CALM + BRIGHT, key=score)

    def add(self, kind, raw, wide):
        k = (kind, bytes(raw))
        if k not in self.pics:
            self.pics[k] = shape(raw, wide)
            self.order.append(k)
        return k

    def entries(self, kind):
        return tuple(ENTRY[self.slot.get(kind, kind), p] for p in PARTS)


@functools.lru_cache(maxsize=2)
def library(path):
    return Library(tape(path))


# ---- packing: the ZX0 format (standard, version 2); the hooks' unpacker is asm/lib/dzx0.inc --------------------------------------
def pack(data):
    """A greedy packer: longest match of a few candidates. Not the shortest result, but plain Python."""
    out, bit, last, heads = bytearray(), [0, 0], 1, {}

    def put(b):
        if not bit[1]:
            bit[0], bit[1] = len(out), 128                      # not-address: a bit
            out.append(0)
        if b:
            out[bit[0]] |= bit[1]
        bit[1] >>= 1

    def elias(v, flip=0, first=None):
        n = v.bit_length() - 1
        for i in range(n - 1, -1, -1):
            first = first(0) if first else put(0)
            put((v >> i & 1) ^ flip)
        if first:
            first(1)
        else:
            put(1)

    def low(b):
        out[-1] |= b
    i, start, lit = 0, 0, True

    def literals(a, b, begin):
        if not begin:
            put(0)
        elias(b - a)
        out.extend(data[a:b])
    n, first = len(data), True
    length = lambda a, o: next((k for k in range(n - a) if data[a + k] != data[a + k - o]), n - a)
    while i < n:
        best = (0, 0, 0)
        if i:
            if i > start and last <= i:                         # the last offset again only behind literals
                k = length(i, last)
                if k > 1:
                    best = (k * 8 - 4, k, last)                 # not-address: bits gained
            for p in heads.get(bytes(data[i:i + 3]), ())[-12:]:                 # not-address: candidates here
                o = i - p
                k = length(i, o)
                g = k * 8 - 12 - 2 * ((o - 1) // 128 + 1).bit_length() - 2 * k.bit_length()                     # not-address: bits gained
                if k > 1 and g > best[0]:
                    best = (g, k, o)
        if best[0] <= 0:
            k, o = 1, 0
        else:
            _g, k, o = best
            if i > start:
                literals(start, i, first)
                first = False
            if o == last and i > start:
                put(0)
                elias(k)
            else:
                put(1)
                elias((o - 1) // 128 + 1, 1)                    # not-address: the offset's high part
                out.append((127 - (o - 1) % 128) << 1)          # not-address: and its low one
                at = len(out) - 1

                def lead(b, at=at):
                    out[at] |= b
                    return None
                elias(k - 1, 0, lead)
                last = o
            start = i + k
        for q in range(i, i + k):
            heads.setdefault(bytes(data[q:q + 3]), []).append(q)
        i += k
    if start < n:
        literals(start, n, first)
    put(1)
    elias(256, 1)                                               # not-address: the end's mark
    return bytes(out)


def reference_tape():
    """The tape in the reference folder, for a tool that names none."""
    d = os.path.join(os.environ.get('NEXCLASH_REFERENCE', ''), GAME)
    for f in sorted(os.listdir(d)) if os.path.isdir(d) else ():
        if f.lower().endswith('.tap'):
            return os.path.join(d, f)
    raise ValueError('Gauntlet III needs its tape')


# ---- the patch --------------------------------------------------------------------------------------------------------
class Patch:
    name = 'Gauntlet III figures -> two Layer 2 pictures in the game\'s own drawing order; worlds from memory'
    uses_printer_buffer = False
    keep_printer_buffer = True
    hook_page_data = b''
    pieces_at = 0                                               # not-address: from which of the small pieces' bytes on they are written
    tail_addr, max_tail = TAIL, TAIL_ROOM
    altrom = None

    def __init__(self, tape_path=None, outline=True, cmap=None, poke=None, prof=None, stray=False):
        """outline False: no line round anybody; cmap: a paint file's entries; poke: {label or (label, offset): bytes} for a broken build;
        stray: a walker that lost its type is shown as the original does, with another picture"""
        self.lib, self.outline, self.cmap = library(tape_path or reference_tape()), outline, cmap or {}
        h = (prof or load_profile())['hooks']
        self.syms = y = {k: int(v, 16) for k, v in h['syms'].items()}
        code, self.stray = bytearray.fromhex(h['code']), stray
        if stray:
            poke = dict({'h_fig.neg_walk': bytes(3)}, **(poke or {}))
        for k, v in (poke or {}).items():
            at = (y[k] if isinstance(k, str) else y[k[0]] + k[1]) - ORG
            code[at:at + len(v)] = v
        self.pieces, front = bytes.fromhex(h['pieces']), bytes.fromhex(h['front'])
        self.stub_extra, self.setup_call = bytes.fromhex(h['setup']), y['setup']
        n = 'front.load.body'
        self.sites = [(S(n), T.expected('local.' + n)[:len(front)], front)]
        self._make(code)

    def facts(self):
        """What painting needs of the tape's lists: -> (level_kinds, small_places) as they stand in the profile"""
        kinds = {k: [self.lib.slot[k], sorted(5 * w + n for w, n in self.lib.where[k]), self.lib.colour[k]] for k in self.lib.kinds}                  # not-address: levels of a world
        small = {}
        for key, q in self.place.items():
            if self.lib.pics[key].shape[1] == 18:               # not-address: dots of a line
                small.setdefault(str(q[0]), []).append(q[1])
        return kinds, {k: sorted(v) for k, v in sorted(small.items())}

    def piece(self, label):
        return S('pieces') + self.syms[label] - self.syms['x_base']

    def game_sites(self):
        """-> [(address, original bytes, the build's)] in the game's own block"""
        out = [(S(n), bytes.fromhex(old), bytes((op,)) + self.piece(sym).to_bytes(2, 'little')) for n, old, sym, op in HOOKS]
        a = S('disk.prompt')                                    # "turn disk over": there is no disk
        return out + [(a, self.lib.tp.game(a, 2), bytes((0x18, S('disk.promptend') - a - 2)))]                 # not-address: JR here

    def palette(self):
        pal = bytearray(range(256))
        for k in _KINDS:
            pal[ENTRY[k, 'body']], pal[ENTRY[k, 'inside']], pal[ENTRY[k, 'line']] = self.three(COLOUR[k])
        for i in range(NSLOT):
            for p in PARTS:
                pal[ENTRY[i, p]] = BLACK
        pal[0], pal[BLACK_AT] = TRANS, BLACK
        return bytes(pal)

    def three(self, body):
        return body, BLACK, BLACK if self.outline else TRANS

    def picture(self, key):
        """A picture's palette entries, a byte a dot, paint included."""
        np = _np()
        e = self.lib.entries(key[0])
        out = np.array((0,) + e, np.uint8)[self.lib.pics[key]]
        for (y, x), c in self.cmap.get(key, {}).items():
            if self.lib.pics[key][y, x] in (1, 2):
                out[y, x] = c
        return out.tobytes()

    def _make(self, code):
        """The hooks' page, the page of lists, pictures and packed blocks."""
        y, lib, tp = self.syms, self.lib, self.lib.tp
        pages, page, used = {}, PG_FREE, 0
        self.place = {}
        for key in sorted(lib.order, key=lambda k: -lib.pics[k].size):          # big ones first: nearly no waste
            data = self.picture(key)
            n = -(-len(data) // 32) * 32                        # not-address: places are 32 bytes apart
            if used + n > PAGE:
                page, used = page + 1, 0
            pages.setdefault(page, bytearray(PAGE))[used:used + len(data)] = data
            self.place[key] = bytes((page, used // 32))         # not-address: as above
            used += n
        main = bytearray(tp.main)
        for a, old, new in self.game_sites() + [(S('store_of_pieces'), b'', self.pieces)]:
            main[a - tp.to['6']:a - tp.to['6'] + len(new)] = new
        self.game_block = bytes(main)
        table, page = self._blocks(pages, page, used)
        # lists
        lists, first = bytearray(80), len(lib.levels) * 2       # not-address: 40 words
        heroes_at = len(lists)
        for pics in lib.heroes:
            lists += b''.join(self.place[k] for k in pics)
        sigs_at = len(lists)
        sigs = [tp.heroes[n * HERO_LEN + NEVER + SIG:n * HERO_LEN + NEVER + SIG + 8] for n in range(8)]                 # not-address: a hero's bytes
        if len(set(sigs)) < 8:                                  # not-address: heroes here
            raise ValueError('two heroes look the same')
        lists += b''.join(sigs)
        self.colour_at = {}
        for i, at in enumerate(lib.levels):
            lists[2 * i:2 * i + 2] = len(lists).to_bytes(2, 'little')
            here = {lib.slot[k]: k for k, _b in at.values()}
            for s in range(NSLOT):
                self.colour_at.setdefault(here.get(s), []).append(len(lists))
                lists += bytes(self.three(lib.colour[here[s]]) if s in here else (BLACK,) * 3)
            lists.append(len(at))
            for a, key in sorted(at.items()):
                lists += (2 * (a // 16 - 0x700)).to_bytes(2, 'little') + self.place[key]            # not-address: the table's first place
        if len(lists) > PAGE or first != 80:                    # not-address: as above
            raise ValueError('the lists do not fit')
        hook = bytearray(PAGE)
        hook[:len(code)] = code
        put = lambda sym, data, off=0: hook.__setitem__(slice(y[sym] - ORG + off, y[sym] - ORG + off + len(data)), data)
        put('pal', self.palette())
        for a, key in lib.fixed.items():
            put('tab', self.place[key], 2 * (a // 16 - 0x700))  # not-address: as above
        put('slots', bytes(ENTRY[i, p] for i in range(NSLOT) for p in PARTS))
        put('lv_heroes', heroes_at.to_bytes(2, 'little'))
        put('lv_sigs', sigs_at.to_bytes(2, 'little'))
        if len(table) > y['code_end'] - y['blocks']:
            raise ValueError('the table of blocks does not fit')
        put('blocks', table)
        pages[PG_HOOK], pages[PG_LV] = hook, lists.ljust(PAGE, b'\0')
        self._banks(pages)

    def _blocks(self, pages, page, used):
        """The tape's blocks, packed into pages from (page, used) on -> (the hooks' table of them, the last page)"""
        tp, table = self.lib.tp, b''
        for c in tp.names:
            d, items = self.game_block if c == '6' else tp.blocks[c], []
            for i in range(0, len(d), 4096):                    # not-address: a piece
                z = pack(d[i:i + 4096])                         # not-address: as above
                if used + len(z) > PAGE:
                    page, used = page + 1, 0
                pages.setdefault(page, bytearray(PAGE))[used:used + len(z)] = z
                items.append(bytes((page,)) + used.to_bytes(2, 'little'))
                used += len(z)
            table += tp.to[c].to_bytes(2, 'little') + bytes((len(items),)) + b''.join(items)
        if page > PG_LAST:
            raise ValueError('the pictures and blocks need page %d' % page)
        self.last = page
        return table, page

    def _banks(self, pages):
        self.pages = {k: bytes(v) for k, v in pages.items()}
        blank = bytes(PAGE)
        self.extra_banks = {b: self.pages.get(2 * b, blank) + self.pages.get(2 * b + 1, blank) for b in {k // 2 for k in self.pages}}

    def apply(self, snap):
        if not is_gauntlet_iii_the_final_quest(snap):
            raise ValueError('Not the supported Gauntlet III snapshot')
        b = bytearray(snap.banks[2])
        for a, old, new in self.sites:
            o = a - 0x8000                                      # not-address: a bank's start
            if bytes(b[o:o + len(old)]) != old:
                raise ValueError('unexpected code at %04X' % a)
            b[o:o + len(new)] = new
        snap.banks[2] = bytes(b)


class Plain(Patch):
    """The plain build: the original game, its own drawing, screen and pace, with only the delivery of the tape's blocks from
    memory: the front end's loader, the game's own world loader and the disk prompt skip. The same loader code as the sprite
    build's; of the small pieces only the game's loader one is written, and there is no start-up of its own."""
    name = 'Gauntlet III, the original with its tape\'s blocks from memory'
    loaders = ('world.load.call',)

    def __init__(self, tape_path=None, poke=None, prof=None):
        self.lib, self.outline, self.cmap, self.stray = library(tape_path or reference_tape()), False, {}, False
        h = (prof or load_profile())['hooks']
        self.syms = y = {k: int(v, 16) for k, v in h['syms'].items()}
        code = bytearray.fromhex(h['code'])
        for k, v in (poke or {}).items():
            code[y[k] - ORG:y[k] - ORG + len(v)] = v
        self.pieces_at = y['e_load'] - y['x_base']              # the game's loader piece is the last of the small pieces
        self.pieces, front = bytes.fromhex(h['pieces'])[self.pieces_at:], bytes.fromhex(h['front'])
        self.stub_extra, self.setup_call = b'', None
        n = 'front.load.body'
        self.sites = [(S(n), T.expected('local.' + n)[:len(front)], front)]
        tp, main = self.lib.tp, bytearray(self.lib.tp.main)
        for a, _old, new in self.game_sites() + [(S('store_of_pieces') + self.pieces_at, b'', self.pieces)]:
            main[a - tp.to['6']:a - tp.to['6'] + len(new)] = new
        self.game_block = bytes(main)
        pages = {}
        table, _page = self._blocks(pages, PG_FREE, 0)
        hook = bytearray(PAGE)
        hook[:len(code)] = code
        if len(table) > y['code_end'] - y['blocks']:
            raise ValueError('the table of blocks does not fit')
        hook[y['blocks'] - ORG:y['blocks'] - ORG + len(table)] = table
        pages[PG_HOOK] = hook
        self._banks(pages)

    def game_sites(self):
        return [s for s in Patch.game_sites(self) if s[0] in [S(n) for n in self.loaders + ('disk.prompt',)]]

    def own_places(self):
        """-> the addresses of the game's block that are the loader's"""
        out = self.game_sites() + [(S('store_of_pieces') + self.pieces_at, b'', self.pieces)]
        return {a + i for a, _old, new in out for i in range(len(new))}


def plain_tests(plain):
    """The plain build: both loaders bring the tape's bytes, the game's start moves its piece into place, and nowhere but at the
    loader's places does the game's block differ from the tape's -> faults"""
    tp, own = plain.lib.tp, plain.own_places()
    bad = delivery_tests(plain) + start_test(plain)
    other = [tp.to['6'] + i for i, (a, b) in enumerate(zip(plain.game_block, tp.main)) if a != b and tp.to['6'] + i not in own]
    if other:
        bad.append('the plain build changes %d bytes of the game beside the loader, from 0x%04X' % (len(other), other[0]))
    if len(plain.game_block) != len(tp.main) or set(plain.pages) - {PG_HOOK} - set(range(PG_FREE, PG_LAST + 1)):
        bad.append('the plain build carries more than the loader and the blocks')
    return bad


def negative_plain(tape_path):
    """Broken plain builds plain_tests() must catch."""
    drawing, damaged = Plain(tape_path), Plain(tape_path)
    n = HOOKS[0][0]
    q, a = bytearray(drawing.game_block), S(n) - drawing.lib.tp.to['6']
    q[a:a + 3] = bytes((JP, 0, 0))                              # a drawing hook got in
    drawing.game_block = bytes(q)
    at = damaged.syms['blocks'] - ORG + 3                       # not-address: the first block's first piece
    k, o = damaged.pages[PG_HOOK][at], int.from_bytes(damaged.pages[PG_HOOK][at + 1:at + 3], 'little')         # not-address: its page and place
    q = bytearray(damaged.pages[k])
    q[o + 9] ^= 0x10                                            # not-address: a bit
    damaged.pages[k] = bytes(q)
    return [('the plain build has a drawing hook', drawing), ('the plain build has a damaged block', damaged)]


SIG = 24                                        # not-address: where in the first picture that is never turned the heroes are told apart


# ---- the machines -------------------------------------------------------------------------------------------------------
RA, RF, RB, RC, RD, RE, RH, RL, RIXH, RIXL, RSP, RPC, RT, RIFF = 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 12, 24, 25, 26      # not-address: SkoolKit's register numbers
KEPT = (8, 9, 10, 11, RSP, 14, 27, RIFF, 16, 17)        # IX, IY, SP, I, interrupt mode, IFF, AF'
CMP = tuple(range(12)) + (RSP, 14) + tuple(range(16, 24)) + (27, RIFF)          # not compared: T, MEMPTR and R (the game never reads it)
ALL = 0x10000                                           # not-address: 64K here
FAST28 = 8.0, 6.4                                       # 28 MHz; the same where memory waits: the start-up tells the hooks which


class Next(hooklib.NextModel):
    """NextRegs, the 8K slots 0, 1, 5, 6 and 7, Layer 2 with its window."""

    def __init__(self, sim, pages, bank=0, **k):
        self.pages, self.slots = pages, {0: 'rom0', 1: 'rom1', 5: 5, 6: 2 * bank, 7: 2 * bank + 1}
        self.colours, self.pal_at = [0] * 256, 0
        hooklib.NextModel.__init__(self, sim, **k)

    def nextreg(self, reg, v):
        if hwaddr.NR_MMU0 <= reg < hwaddr.NR_MMU0 + 8:
            slot, m = reg - hwaddr.NR_MMU0, self.sim.memory
            if slot < 2 and v == 0xFF:                          # not-address: the ROM
                v = 'rom%d' % slot
            if slot not in self.slots or v not in self.pages:
                self.c['an unknown page or slot!'] += 1
            elif v != self.slots[slot]:
                if v in self.slots.values():                    # a page seen twice for a moment: only its new place counts
                    old = next(s for s, q in self.slots.items() if q == v)
                    self.pages[v] = m[old * PAGE:old * PAGE + PAGE]
                    self.slots[old] = None
                at = slice(slot * PAGE, slot * PAGE + PAGE)
                if self.slots[slot] is not None:
                    self.pages[self.slots[slot]] = m[at]
                m[at] = self.pages[v]
                self.slots[slot] = v
        elif reg == 0x40:                                       # not-address: NextReg numbers here and below
            self.pal_at = v
        elif reg == 0x41:
            self.colours[self.pal_at] = v
            self.pal_at = self.pal_at + 1 & 255
        hooklib.NextModel.nextreg(self, reg, v)


class Machine:
    """The original (patch None) or the build from the same memory and registers."""

    def __init__(self, patch, speed=0, waits=False):
        from .build import rom48
        from .sk import rw_simulator
        from skoolkit.simulator import Simulator
        rom = rom48()
        self.patch = patch
        # int_active 0: this machine never takes an interrupt, so none may look pending (LD A,I would read "off" for one that is
        # accepted at its end; a hook then reads again, which only works when the interrupt has really been taken)
        self.sim = (Simulator if patch is None else rw_simulator())(list(rom) + [0] * (ALL - len(rom)), dict(), config={'int_active': 0})
        self.sim.low_writes = patch is not None
        self.mem, self.R, self.nx, self.total = self.sim.memory, self.sim.registers, None, 0
        if patch is not None:
            pages = {PG_L2 + i: [0] * PAGE for i in range(PG_FREE - PG_L2)}
            pages.update({k: list(v) for k, v in patch.pages.items()})
            pages.update({'rom0': None, 'rom1': None})
            pages.update({i: [0] * PAGE for i in range(16)})
            pages[PG_HOOK][patch.syms['v_mem'] - ORG] = int(not waits)
            self.nx = Next(self.sim, pages, speed=speed, fast=FAST28[waits])
            at = patch.syms['pal'] - ORG
            self.nx.colours = list(patch.pages[PG_HOOK][at:at + 256])
            self.nx.nr[0x12] = PG_L2 // 2                       # not-address: NextReg: Layer 2's bank
            self.sites = [(a, list(new)) for a, _o, new in patch.game_sites()] + [(S('pieces') + patch.pieces_at, list(patch.pieces))]

    def var(self, name, n=1):
        """A variable of the hooks while their page is out."""
        at = self.patch.syms[name] - ORG
        return self.nx.pages[PG_HOOK][at:at + n]

    def load(self, mem, regs):
        self.mem[hwaddr.SCREEN:ALL] = mem[hwaddr.SCREEN:ALL]
        t = self.R[RT]
        self.R[:] = list(regs)[:len(self.R)]
        self.R[RT] = t
        if self.patch is not None:
            b = mem[S('var.bank')] & 7
            self.nx.slots.update({5: 5, 6: 2 * b, 7: 2 * b + 1})
            for a, new in self.sites:
                self.mem[a:a + len(new)] = new

    def now(self):
        return self.nx.now() if self.nx else self.R[RT]

    def run(self, stop, sp, limit=400000):
        """On to stop with this stack pointer -> T at 3.5 MHz, or None"""
        R, ops, m = self.R, self.sim.opcodes, self.mem
        t0 = self.now()
        for _n in range(limit):                                 # not-address: an instruction budget
            pc = R[RPC]
            if pc == stop and R[RSP] == sp:
                t = self.now() - t0
                self.total += t
                return t
            try:
                ops[m[pc]]()
            except z80n.Z80NError:                              # a broken build ran into data
                return None
        return None

    def view(self):
        """Layer 2 as the registers show it: 128 x 224 palette entries, the view's own window."""
        np = _np()
        first = 2 * self.nx.nr[0x12]                            # not-address: as above
        a = np.concatenate([np.array(self.nx.pages[first + i], np.uint8).reshape(32, 256) for i in range(4)])
        return a[:, LEFT + SHIFT:RIGHT + SHIFT]


# ---- what must be seen, from the game's own bytes --------------------------------------------------------------------------------
class Truth:
    def __init__(self, patch):
        np = _np()
        self.patch, self.lib = patch, patch.lib
        self.full = self.bare = None
        self.next, self.shown = (np.zeros((LINES + 80, 320), np.uint8) for _ in range(2))      # not-address: room round the view
        self.fresh, self.figures = True, 0                      # figures plotted since the last copy or map
        self.own, self.seen_own = (np.zeros((LINES + 80, 320), np.int16) for _ in range(2))  # not-address: whose dot, as next, shown
        self.figs, self.seen_figs = {}, {}                      # the figures of the two pictures by number: (name, has dots)
        self.c = collections.Counter()

    def on_show(self):
        """-> the figures the shown picture holds: {name: its number, or None for one with no picture of ours to look for}"""
        own = _np().unique(self.seen_own[40:40 + LINES, 8 + LEFT:8 + RIGHT])                  # not-address: as view()
        out = {self.seen_figs[n][0]: n for n in own.tolist() if n}
        out.update({name: None for name, dots in self.seen_figs.values() if not dots})
        return out

    def buffer(self, m):
        return _np().frombuffer(bytes(m[BUF:BUF + 32 * LINES]), _np().uint8).reshape(LINES, 32)

    def sync(self, m):
        """The buffer before a figure or the copy: what the game itself wrote since the last one belongs to the bare view."""
        b = self.buffer(m)
        if self.fresh or self.full is None:
            self.full, self.bare, self.fresh = b.copy(), b.copy(), False
        else:
            d = b != self.full
            self.bare[d] = b[d]
            self.full = b.copy()

    def kind(self, a, m):
        """The figure kind of the picture at a: by address, level and the heroes' own bytes; None: unknown"""
        k = self.lib.fixed.get(a)
        if k:
            return k[0]
        lv = m[S('var.level')]
        i = 5 * (lv >> 4) + (lv & 15)                           # not-address: levels of a world
        k = self.lib.levels[i].get(a) if i < len(self.lib.levels) else None
        if k:
            return k[0]
        for base in (S('hero.one'), S('hero.two')):
            if base <= a < base + HERO_LEN and (a - base) % 64 == 0:                            # not-address: a small picture's bytes
                if a - base >= 0xF00:                           # not-address: the small ones
                    return 'hero_shot'
                sig = bytes(m[base + NEVER + SIG:base + NEVER + SIG + 8])                       # not-address: length here
                for n in range(8):                              # not-address: heroes here
                    if self.lib.tp.heroes[n * HERO_LEN + NEVER + SIG:][:8] == sig:              # not-address: length here
                        return HEROES[n]
        return None

    def strayed(self, ix, m):
        """A walker whose type is not one of its own (its direction was left over from other work): -> its first picture and lines, or None"""
        t, first = m[ix], m[ix + 13]                            # not-address: fields of an object
        if m[ix + 6] != WALK >> 8 or m[ix + 5] < WALK & 255 or first < 53 or t <= first + 7:    # not-address: as above; a level's types; a walker's
            return None
        a = S('types') + 5 * first                              # not-address: bytes a type
        return m[a + 1] | m[a + 2] << 8, SIZE[m[a] & 3][1]

    def plot(self, R, m, h):
        """A figure, from the state at its plotter's entry -> its kind, or None"""
        np = _np()
        w = 2 if h == 16 else 3                                 # not-address: bytes and lines
        a, y, x = R[RH] << 8 | R[RL], R[RB], R[RC] & 0xF8       # not-address: whole columns
        y -= 256 * (y >= 128)                                   # not-address: a signed byte
        ix = R[RIXH] << 8 | R[RIXL]
        raw = m[a:a + 2 * w * h]
        kind = self.kind(a, m)
        form = shape(raw, w)
        ink = np.unpackbits(np.array(raw, np.uint8).reshape(h, w, 2)[:, :, 0], axis=1)
        front = np.zeros((h, 8 * w), bool)
        if m[ix + 9] & 1:                                       # not-address: the object's flags
            f = S({32: 'front.tall', 24: 'front.mid', 16: 'front.small'}[h])                    # not-address: lines here
            front = np.unpackbits(np.array(m[f:f + 3 * h], np.uint8).reshape(h, 3)[:, :w], axis=1) == 1
            self.c['covered'] += 1
        solid = (form[1:-1, 1:-1] > 0) & (form[1:-1, 1:-1] < 3) & ~front
        r0, r1 = max(0, -y), min(h, LINES - y)
        bits = np.unpackbits(self.full, axis=1).reshape(-1)
        rr, cc = np.nonzero(solid[r0:r1])
        at = (rr + r0 + y) * 256 + x + cc                       # not-address: dots of a line
        bits[at[at < bits.size]] = ink[r0:r1][rr, cc][at < bits.size]
        self.full = np.packbits(bits.reshape(LINES, 256), axis=1)
        own = None if self.patch.stray else self.strayed(ix, m)
        if own and r1 > r0:                                     # the build shows the walker's own first picture
            a, lines = own
            self.c['walkers that lost their type'] += 1
            kind, wide = self.kind(a, m), 2 if lines == 16 else 3                               # not-address: lines, bytes
            form = shape(m[a:a + 2 * wide * lines], wide)
            if lines != h:                                      # the scenery's mask is not made for it
                front = np.zeros((lines, 8 * wide), bool)
            h, w = lines, wide
        if r1 <= r0 or x >= RIGHT:                              # nothing of it in the view
            return kind
        n = len(self.figs) + 1
        self.figs[n] = ((n, kind, '%04X' % a), kind is not None)
        if kind is None:
            return kind
        e = np.array((0,) + self.lib.entries(kind), np.uint8)[form]
        e[np.pad(front, 1, mode='edge')] = 0
        q = self.next[y - 1 + 40:y + h + 41, x - 1 + 8:x + 8 * w + 9]                           # not-address: the margins of self.next
        q[e > 0] = e[e > 0]
        own_q = self.own[y - 1 + 40:y + h + 41, x - 1 + 8:x + 8 * w + 9]                        # not-address: the same place
        own_q[e > 0] = _np().where(form < 3, n, 0)[e > 0]       # its own dots; its line only covers others
        self.c[kind] += 1
        return kind

    def view(self):
        return self.shown[40:40 + LINES, 8 + LEFT:8 + RIGHT]    # not-address: as above


WALK = S('walk')
PLOTS = {S('plot.tall'): 32, S('plot.mid'): 24, S('plot.small'): 16}                            # not-address: lines here
MAP, COPY, CHAR, TURN, LEVEL = (S(n) for n in ('map.draw', 'copy.view', 'char.print', 'turn.picture', 'level.load'))
EVENTS = frozenset(PLOTS) | {MAP, COPY, CHAR, TURN, LEVEL}
REST = {MAP: S('map.rest'), CHAR: S('char.rest'), TURN: S('turn.rest'), LEVEL: S('level.rest')}
NAMES = {MAP: 'map', COPY: 'copy', CHAR: 'letter', TURN: 'turn', LEVEL: 'level'}
EARLY = 2500                                    # and before it: what a pass before was late is won back
LATE = 1750                                     # T a pass may be behind at any hook: figures of a few lines in a row, 1,608 at most in the eight whole recordings


class Pair:
    """The original and the build side by side, and what must be seen."""

    def __init__(self, patch, mem, speed=0, waits=False, seen=None):
        self.patch, self.speed = patch, speed
        self.seen, self.frame = seen or spritecheck.Passes(), 0
        self.o, self.b, self.truth = Machine(None), Machine(patch, speed, waits), Truth(patch)
        self.t = collections.defaultdict(lambda: [0, 0, 0])
        self.gap, self.gaps, self.last = 0, [0, 0], None
        self.letters = 0                                        # T the letters took longer and no hook has made good yet
        self.late = LATE * (2 if waits else 1)
        self.missing = 0
        self.begin(mem)

    def begin(self, mem):
        """The build's lists for a state in the middle of a level: its own level hook, then which pictures lie turned round."""
        b, y, lib = self.b, self.patch.syms, self.patch.lib
        b.load(mem, b.R)
        R = b.R
        R[RSP], R[RPC], R[RIFF] = 0x8040, self.patch.piece('e_level'), 0                        # not-address: the game's stack
        b.run(S('level.rest'), 0x8040, 200000)                  # not-address: as above; an instruction budget
        b.total = 0
        tab = b.nx.pages[PG_HOOK]
        tab[y['v_new'] - ORG] = 1                               # figures before the first map belong to a new picture, as in Truth
        for base in (S('hero.one'), S('hero.two')):
            for i in range(12):                                 # not-address: pictures the game turns
                a = base + 192 * i                              # not-address: a picture's bytes
                raw, at = bytes(mem[a:a + 192]), y['tab'] - ORG + 2 * (a // 16 - 0x700)         # not-address: the table's first place
                key = next((k for p in lib.heroes for k in p[i:i + 1] if tab[at:at + 2] == list(self.patch.place[k])), None)
                if key and key[1] != raw:
                    tab[at] |= 128                              # not-address: a bit

    def event(self, pc, R, mem):
        """One hooked routine from the replay's state -> a list of faults."""
        o, b, tr, why = self.o, self.b, self.truth, []
        kind = NAMES.get(pc, 'figure')
        if pc in PLOTS or pc == COPY:
            tr.sync(mem)
        o.load(mem, R)
        b.load(mem, R)
        if tr.bare is not None:
            b.mem[BUF:BUF + 32 * LINES] = tr.bare.reshape(-1).tolist()
        sp = R[RSP]
        twice = pc == MAP and tr.figures > 0                    # no copy since those figures: the build may run the map itself
        if pc in PLOTS or pc == COPY or twice:
            stop, sp = mem[sp] | mem[sp + 1] << 8, sp + 2
        else:
            stop = REST[pc]
            sp -= 6 * (pc == CHAR)                              # not-address: three registers pushed
        for q in (o, b):
            q.R[RPC] = pc
        if pc in PLOTS:
            tr.figures += 1
            if tr.plot(R, mem, PLOTS[pc]) is None:
                self.missing += 1
        owed = self.debt()
        to, tb = o.run(stop, sp), b.run(stop, sp)
        if to is None or tb is None:
            return ['%s: does not come to its end: %s (at %04X)' % (kind, 'the original' if to is None else 'the build', b.R[RPC])]
        if pc == MAP:
            tr.next[:], tr.own[:], tr.figs = 0, 0, {}
            tr.fresh, tr.new, tr.figures = True, True, 0
        elif pc == COPY and getattr(tr, 'new', True):
            tr.shown[:], tr.seen_own[:], tr.seen_figs = tr.next, tr.own, dict(tr.figs)
            tr.new, tr.figures = False, 0
        elif pc == CHAR:
            y, x = 40 + 8 * R[RB], 8 + 8 * R[RC]                # not-address: the margins of the picture kept here
            tr.shown[y:y + 8, x:x + 8] = 0
            tr.seen_own[y:y + 8, x:x + 8] = 0
        why += self.compare(pc, kind, sp, twice)
        if pc == COPY:                                          # what the original shows, and which of them Layer 2 really holds
            shown = tr.on_show()
            own = tr.seen_own[40:40 + LINES, 8 + LEFT:8 + RIGHT]                                # not-address: as view()
            wrong = set(own[b.view() != tr.view()].tolist())
            self.seen.add(self.frame, shown, [name for name, n in shown.items() if n is not None and n not in wrong])
        s = self.t[kind]
        s[0], s[1], s[2] = s[0] + to, s[1] + tb, s[2] + 1
        if pc not in (CHAR, LEVEL):                             # text over the view and a level's lists: once a level, no part of a pass
            if pc in (TURN, COPY) and self.last != TURN:        # a pass starts at a frame's edge, with the heroes' turning and the copy
                self.gap, self.letters = 0, 0
            else:
                # what a hook waits less to make good the letters' time is not early: the letters' time was never counted
                made = min(self.letters, max(0, self.debt() - owed) * 26)       # not-address: T a round of the wait
                self.letters -= made
                self.gap += made
            self.gap, self.last = self.gap + tb - to, pc
        elif pc == CHAR:
            self.letters += max(0, tb - to)
        self.gaps = [min(self.gaps[0], self.gap), max(self.gaps[1], self.gap)]
        if self.gap > self.late and not self.speed:
            why.append('%s: too slow (%d T behind)' % (kind, self.gap))
        if self.gap < -EARLY and not self.speed:
            why.append('%s: too fast (%d T early)' % (kind, -self.gap))
        return why

    def debt(self):
        """The build's rounds of 26 T to make good, as a number: 0 or below."""
        v = int.from_bytes(bytes(self.b.var('v_debt', 2)), 'little')
        return v - (v >> 15 << 16)                              # not-address: a signed word

    def compare(self, pc, kind, sp, twice=False):
        np = _np()
        o, b, tr = self.o, self.b, self.truth
        regs = KEPT + (22, 23) if pc in PLOTS else KEPT[:8] if pc == COPY else CMP              # the map's rest sets the flags itself
        why = ['%s: a register (%d: %02X, original %02X)' % (kind, r, b.R[r], o.R[r]) for r in regs
               if b.R[r] != o.R[r] and not (pc in (MAP, LEVEL) and r == RF and not twice) and not (pc in (TURN, CHAR) and r in (RA, RF))]
        x, y = (np.array(q.mem[hwaddr.SCREEN:ALL], np.uint8) for q in (o, b))
        d = x != y
        base = hwaddr.SCREEN
        for a, new in b.sites:
            d[a - base:a - base + len(new)] = False
        d[sp - 60 - base:sp - base] = False                     # not-address: bytes below the stack
        d[BUF - base:BUF - base + 32 * LINES] = False
        if pc in PLOTS:                                         # operands and the stack's place, written before every use
            for a in (0x82FF, 0x8ABF, 0x8AEF, 0x8B3E, 0x8B68):  # not-address: words of the two plotters
                d[a - base:a - base + 2] = False
        if twice:
            d[0x82FF - base:0x8301 - base] = False              # not-address: where the map keeps the stack's place
            if (tr.buffer(o.mem)[:, 2:30] != tr.buffer(b.mem)[:, 2:30]).any():                  # not-address: the view's columns
                why.append('%s: another map in the buffer' % kind)
        if pc == COPY:
            d[0x8F62 - base:0x8F64 - base] = False              # not-address: the copy's own LD SP
        rows = view_rows() - base
        if pc == COPY:
            for q, want, what in ((x, tr.full, "original's picture is not its map and figures"), (y, tr.bare, 'screen does not hold the bare map')):
                n = int((q[rows] != want[:, 2:30]).sum())       # not-address: the view's columns
                if n:
                    why.append('%s: the %s (%d bytes)' % (kind, what, n))
            d[rows] = False
        if d.any():
            a = int(np.nonzero(d)[0][0])
            why.append('%s: memory differs (%d places, first %04X: %02X, original %02X)' % (kind, int(d.sum()), a + base, y[a], x[a]))
        if pc in PLOTS:
            n = int((tr.buffer(o.mem)[:, 2:30] != tr.full[:, 2:30]).sum())                      # not-address: the view's columns
            if n:
                why.append('%s: the original\'s plot is not mask, ink and front (%d bytes)' % (kind, n))
            tr.full = tr.buffer(o.mem).copy()
            if (tr.buffer(b.mem)[:, 2:30] != tr.bare[:, 2:30]).any():
                why.append('%s: the build draws into the buffer' % kind)
        if pc in (COPY, CHAR):
            v, w = b.view(), tr.view()
            at = np.argwhere(v != w)
            self.truth.c['figure dots compared'] += int((w > 0).sum())
            if len(at):
                r, c = at[0]
                why.append('%s: Layer 2 differs (%d dots, first line %d x %d: entry %02X for %02X)' % (kind, len(at), r, c + LEFT, v[r, c], w[r, c]))
        if b.nx.nr[hwaddr.NR_TURBO] & 3 != self.speed:
            why.append('%s: speed not restored' % kind)
            b.nx.set_speed(self.speed)
        k = b.mem[S('var.bank')] & 7
        if b.nx.slots != {0: 'rom0', 1: 'rom1', 5: 5, 6: 2 * k, 7: 2 * k + 1}:
            why.append('%s: a slot not given back %s' % (kind, b.nx.slots))
        for q in [q for q in b.nx.c if q.endswith('!')]:
            why.append('%s: %s' % (kind, q))
            del b.nx.c[q]
        return why


@functools.lru_cache(maxsize=1)
def view_rows():
    """The screen addresses of the view, line by line."""
    np = _np()
    return np.array([[hwaddr.SCREEN + ((y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2) + x for x in range(LEFT // 8, RIGHT // 8)]      # not-address: screen layout
                     for y in range(LINES)])


# ---- the recording ---------------------------------------------------------------------------------------------------------
class _Hooks:
    """What simrun.play_rzx calls."""

    def __init__(self, patch, collect=0, progress=None, seen=None):
        self.patch, self.collect, self.progress, self.seen = patch, collect, progress, seen
        self.c, self.ex, self.states = collections.Counter(), collections.defaultdict(list), []
        self.frame, self.pair, self.last = 0, None, 0
        self.inter = {a + k for a, _o, new in patch.game_sites() for k in range(1, len(new))}

    def on_sim(self, sim):
        self.R, self.mem = sim.registers, sim.memory

    def flat(self):
        m = getattr(self.mem, 'memory', None)
        return [b for k in m[:4] for b in k] if m else self.mem

    def fail(self, k, info=()):
        self.c[k + '!'] += 1
        if len(self.ex[k]) < 3:
            self.ex[k].append((self.frame,) + tuple(info))

    def on_desync(self, *a):
        self.fail('the replay lost its track', a[:2])

    def on_frame(self, n):
        self.frame = n
        if self.progress and n % 1000 == 0:
            self.progress(n, self.c)

    def before(self, pc):
        last, self.last = self.last, pc
        if pc in self.inter and not 0 < pc - last < 4 and last not in self.inter and last >= hwaddr.SCREEN and last != S('interrupt.end'):
            self.fail('jump into a patched instruction', (hex(last), hex(pc)))
        if pc not in EVENTS:
            return
        R, c = self.R, self.c
        if pc == CHAR and R[RB] > 15 or pc == TURN and not R[RH] | R[RL]:                       # not-address: rows of the view
            return
        mem = self.flat()
        if self.pair is None:
            self.pair = Pair(self.patch, mem, seen=self.seen)
        c['%s events' % NAMES.get(pc, 'figure')] += 1
        if pc == COPY and len(self.states) < self.collect and c['copy events'] % 61 == 1:       # not-address: a stride
            self.states.append((list(R), bytes(mem[hwaddr.SCREEN:])))
        if pc == MAP:
            c['most figures in a pass'] = max(c['most figures in a pass'], self.pair.truth.c['now'])
            self.pair.truth.c['now'] = 0
        elif pc in PLOTS:
            self.pair.truth.c['now'] += 1
        self.pair.frame = self.frame
        for w in self.pair.event(pc, R, mem):
            self.fail(w.split(' (')[0], (w,))
        if self.pair.missing:
            self.pair.missing = 0
            self.fail('a figure is shown without its picture', ('%04X' % (R[RH] << 8 | R[RL]), 'level %02X' % mem[S('var.level')]))


def hook_times(checker):
    """-> T of the original and of the build in every hooked stretch so far."""
    p = checker.pair
    return (p.o.total, p.b.total) if p else (0, 0)


def verify(patch, rzx_path, stop=None, collect=0, progress=None, seen=None):
    """-> (Counter, examples, states at copies for the unit cases, the Pair)"""
    from .simrun import play_rzx
    h = _Hooks(patch, collect, progress, seen)
    h.c['frames'] = play_rzx(rzx_path, h, stop=stop)
    if h.pair:
        h.c.update({k: v for k, v in h.pair.truth.c.items() if k != 'now'})
    return h.c, dict(h.ex), h.states, h.pair


# ---- unit cases --------------------------------------------------------------------------------------------------------------
class Bench:
    """Views made figure by figure from a state of a recording (the copy begins)."""

    def __init__(self, patch, state, speed=0, waits=False):
        self.regs, ram = state
        self.mem = [0] * hwaddr.SCREEN + list(ram)
        self.patch, self.pair, self.why = patch, Pair(patch, self.mem, speed, waits), []
        self.sp = 0x8040                                        # not-address: the game's stack
        self.mem[:hwaddr.SCREEN] = self.pair.o.mem[:hwaddr.SCREEN]                              # the ROM: some strayed types' pictures lie there

    def step(self, pc, **regs):
        R, m = list(self.regs), self.mem
        R[RSP], R[RIFF] = self.sp, regs.pop('iff', 0)
        m[self.sp:self.sp + 2] = [S('plot.return') & 255, S('plot.return') >> 8]
        for k, v in regs.items():
            if k in ('bc', 'hl', 'ix', 'af'):
                n = {'bc': RB, 'hl': RH, 'ix': RIXH, 'af': RA}[k]
                R[n], R[n + 1] = v >> 8, v & 255
        self.why += self.pair.event(pc, R, m)
        if pc in PLOTS:                                         # the original's own next state: buffer and flag
            m[BUF:BUF + 32 * LINES] = self.pair.o.mem[BUF:BUF + 32 * LINES]
            m[0x7A09] = self.pair.o.mem[0x7A09]                 # not-address: the flags of the object used here

    def begin(self):
        self.step(MAP)
        self.mem[BUF:BUF + 32 * LINES] = [(i * 37 + i // 32) & 255 for i in range(32 * LINES)]      # not-address: any scenery

    def plot(self, a, h, y, x, covered=False, seed=0, stray=None):
        rnd = __import__('random').Random(seed)
        self.mem[0x7A09] = self.mem[0x7A09] & 0xFE | covered    # not-address: an object's flags
        if covered:                                             # any scenery in front, some lines without
            for i in range(0x680C, 0x686C):                     # not-address: the front masks
                self.mem[i] = 0 if (i - 0x680C) // 3 % 5 == seed % 5 else rnd.choice((0, 0xFF, 0x0F, 0xC0, 0x81))               # not-address: as above, bits
        self.mem[0x7A05:0x7A07] = [WALK & 255, WALK >> 8] if stray else [0, 0]                  # not-address: the object's routine
        if stray:
            self.mem[0x7A00], self.mem[0x7A0D] = stray          # not-address: its type, its first type
        self.step({32: S('plot.tall'), 24: S('plot.mid'), 16: S('plot.small')}[h], bc=(y & 255) << 8 | x, hl=a, ix=0x7A00)      # not-address: lines; an object

    def copy(self):
        self.step(COPY)


class Enough(Exception):
    """A broken build has been caught."""


def unit_tests(patch, states, few=False):
    """-> Counter: cases by name, and '... FAIL!' with '  why' lines. few: stop at the first failure (a negative control)."""
    c = collections.Counter()

    def done(name, bench):
        bench.why += ['a figure is shown without its picture'] * bool(bench.pair.missing)
        bench.pair.missing = 0
        if bench.why:
            c[name + ' FAIL!'] += 1
            c['  %s: %s' % (name, bench.why[0])] += 1
            bench.why = []
            if few:
                raise Enough
        else:
            c[name] += 1
    try:
        _cases(patch, states, few, done)
    except Enough:
        pass
    return c


def _here(b):
    """The pictures at hand in a state: [(address, lines)]"""
    lv = b.mem[S('var.level')]
    at = b.patch.lib.levels[5 * (lv >> 4) + (lv & 15)]          # not-address: levels of a world
    lines = lambda key: b.patch.lib.pics[key].shape[0] - 2
    return ([(S('hero.one') + o, h) for o, h in HERO_PIC] + [(a, lines(k)) for a, k in sorted(at.items())]
            + [(a, 16) for a in sorted(b.patch.lib.fixed)])     # not-address: lines here


def _cases(patch, states, few, done):
    st = states[len(states) // 2]
    b = Bench(patch, st)
    spots = _here(b)
    ys = (40, 0, 1, 2, -1, -7, 97, 127, 120, 31, 32, 63, 64, 95, 96, 111, 112, 103, 104)        # not-address: lines here
    xs = (64, 0, 8, 16, 224, 232, 240, 248, 120)                # not-address: columns here
    for k in range(6 if few else 2 * len(spots)):
        b.begin()
        for j in range(4):                                      # figures over each other
            a, h = spots[(k + 7 * j) % len(spots)]
            y = ys[(k + j) % len(ys)]
            b.plot(a, h, max(y, 2 - h), xs[(3 * k + j) % len(xs)], bool((k + j) & 1), k + j)
            b.plot(spots[(k + j) % 20][0], 32, 30 + 9 * j, 64 + 8 * j, bool(j & 1), j)          # not-address: a hero in the middle
        b.copy()
        done('figures, clipped, covered, over each other', b)
        if k % 5 == 0:
            b.copy()
            done('the same view copied again', b)
        if k % 7 == 0:
            for i in range(4):
                b.step(CHAR, bc=(3 + i) << 8 | (9 + i), af=0x3000, iff=i & 1)                   # not-address: a place, a character
            done('letters over figures', b)
    b.begin()
    for j in range(34):                                         # more than the game's 32 objects: the last two go the old way
        if j < 32:                                              # not-address: as above
            b.plot(spots[j % len(spots)][0], spots[j % len(spots)][1], 5 * j % 90, 8 * j % 200, False, j)
    b.copy()
    done('32 figures', b)
    # as many figures as there can be, all tall: plain, cut off at the top, behind a message's letters; the hero each way round
    one = S('hero.one')
    rev = lambda v: int('{:08b}'.format(v)[::-1], 2)
    for y, letters in ((40, 0), (-1, 0), (40, 4)):              # not-address: lines, letters
        for _way in range(2):
            b.step(TURN, hl=one)
            for r in range(one, one + 192, 6):                  # not-address: a picture's bytes
                q = b.mem[r:r + 6]
                b.mem[r:r + 6] = [rev(q[n]) for n in (4, 5, 2, 3, 0, 1)]                        # not-address: ink and mask, last byte first
            b.begin()
            b.copy()
            for k in range(letters):
                b.step(CHAR, bc=(3 + k) << 8 | (9 + k), af=0x3000)                              # not-address: a place, a character
            b.begin()
            for j in range(32):                                 # not-address: all the objects there can be
                b.plot(one, 32, y, 8 * j % 200)                 # not-address: columns here
            b.copy()
            done('32 tall figures, each way round, cut off, behind letters', b)
    b.begin()
    b.plot(spots[0][0], spots[0][1], 40, 64)
    b.pair.gap = -EARLY // 2                                    # its clearing is nobody's time: it happens between games
    b.begin()                                                   # a map drawn anew without a copy: nobody sees that figure
    b.copy()
    done('figures nobody saw', b)
    b.begin()
    for j in range(4):                                          # the most seen in a recording at this place
        b.plot(spots[0][0], 32, 8 + 24 * j, 40 + 40 * j, False, j)                             # not-address: lines here
    b.step(MAP)                                                 # drawn a second time, no copy between
    b.copy()
    done('a map drawn twice', b)
    for fine in range(16):                                      # not-address: lines of a tile
        b.mem[S('var.fine.y')] = b.mem[S('var.fine.y')] & 0xF0 | fine                          # not-address: the tile's line in the low half
        b.begin()
        for j in range(32 if fine & 1 else 1):                  # not-address: all the objects there can be
            b.plot(spots[0][0], 32, 8 + 3 * j % 90, 8 * j % 200, False, j)                     # not-address: lines here
        before = b.pair.gap
        b.step(MAP)
        if abs(b.pair.gap - before) > 600:                      # not-address: T, a hook's own reckoning
            b.why.append('a map drawn twice: %d T beside the original' % (b.pair.gap - before))
        b.copy()
        done('a map drawn twice, at every line of a tile', b)
    b.begin()
    b.plot(spots[0][0], spots[0][1], 40, 64)
    b.copy()
    for k in range(120):                                        # not-address: a message's letters: what they take is owed
        b.step(CHAR, bc=0x0304, af=0x3000)                      # not-address: a place, a character
    b.begin()
    b.pair.gap = 0
    b.copy()
    if b.pair.gap < -LATE:
        b.why.append('copy: too fast behind a message (%d T early)' % -b.pair.gap)
    done('a map and no figures behind a message', b)
    # a hero's picture turned round in place: his bytes and the hook
    for i in (0, 5, 11):                                        # not-address: pictures the game turns
        for base in (S('hero.one'), S('hero.two')):
            for _twice in range(2):
                a = base + 192 * i                              # not-address: a picture's bytes
                b.step(TURN, hl=a)
                rev = lambda v: int('{:08b}'.format(v)[::-1], 2)
                for r in range(a, a + 192, 6):                  # not-address: as above
                    q = b.mem[r:r + 6]
                    b.mem[r:r + 6] = [rev(q[n]) for n in (4, 5, 2, 3, 0, 1)]                    # not-address: ink and mask, last byte first
                b.begin()
                b.plot(a, 32, 40, 64, bool(i & 1), i)
                b.copy()
                done('a hero turned round', b)
    # a walker with a type 13, 33 or 73 too far on, whatever stands there: every size for every size, clipped, covered
    lv, base = b.mem[S('var.level')], S('types')
    here = dict(_here(b)[len(HERO_PIC):])                      # the level's pictures: lines by address
    groups = [q for q in patch.lib.tp.levels[5 * (lv >> 4) + (lv & 15)]['groups'] if q[2]]  # not-address: levels of a world
    for n, (first, _many, _size, _two, _step, _at) in enumerate(groups):
        for i, (past, size, a) in enumerate(((13, 1, 0xA1C0), (13, 2, 0x9B08), (13, 0, 0), (33, 0, 0), (7, 1, 0x9200), (73, 0, 0x8080))):        # not-address: types on, sizes, pictures
            t = first + past
            if past == 7:                                       # its own type: size and picture go together, as the level's loader writes them
                lines = here.get(a)
                size = next((q for q in SIZE if SIZE[q][1] == lines), size)
            if t > 127:                                         # not-address: from here on an object is gone
                continue
            keep = b.mem[base + 5 * t:base + 5 * t + 5]         # not-address: bytes a type
            b.mem[base + 5 * t:base + 5 * t + 5] = [size, a & 255, a >> 8, a & 255, a >> 8]     # not-address: as above
            b.begin()
            for j, (y, x) in enumerate(((40, 64), (0, 120), (-10, 0), (-20, 80), (110, 200), (125, 40), (60, 240), (56, 96))):                   # not-address: places here
                if y > -SIZE[size][1] and (past != 7 or a in here):                              # not-address: places here; its own types
                    b.plot(a, SIZE[size][1], y, x, bool(j + i & 1), j, stray=(t, first))
            b.copy()
            done('walkers that lost their type', b)
            b.mem[base + 5 * t:base + 5 * t + 5] = keep         # not-address: as above
    # every level's list and colours, every hero
    y, lib, was = patch.syms, patch.lib, list(b.mem)
    for n, at in enumerate(lib.levels[:3] if few else lib.levels):
        hero = n % 8                                            # not-address: heroes here
        for base, h in ((S('hero.one'), hero), (S('hero.two'), (hero + 3) % 8)):                # not-address: heroes here
            if base + HERO_LEN <= 0xC000:                       # not-address: the first hero's bytes, all below the banks
                b.mem[base:base + HERO_LEN] = list(lib.tp.heroes[h * HERO_LEN:(h + 1) * HERO_LEN])
        flags = b.pair.b.nx.pages[PG_HOOK]                      # fresh from the tape: nobody is turned round
        for i in range(12):                                     # not-address: pictures the game turns
            flags[y['tab'] - ORG + 2 * ((S('hero.one') + 192 * i) // 16 - 0x700)] &= 127        # not-address: a picture's bytes; the table's first place; a bit
        b.mem[S('var.level')] = n // 5 << 4 | n % 5             # not-address: levels of a world
        b.step(LEVEL, iff=n & 1)
        tab = b.pair.b.nx.pages[PG_HOOK][y['tab'] - ORG:]
        for a in range(0x9200, 0xA500, 16):                     # not-address: a level's pictures
            want = list(patch.place[at[a]]) if a in at else [0, 0]
            if tab[2 * (a // 16 - 0x700):][:2] != want:         # not-address: the table's first place
                b.why.append('level %d: the picture at %04X' % (n, a))
        for i, (o, _h) in enumerate(HERO_PIC):
            q = tab[2 * ((S('hero.one') + o) // 16 - 0x700):][:2]                               # not-address: as above
            if [q[0] & 127, q[1]] != list(patch.place[lib.heroes[hero][i]]):                    # not-address: seven bits
                b.why.append('level %d: hero %d, picture %d' % (n, hero, i))
        if n < 8:                                               # not-address: every hero's every picture on the screen
            b.begin()
            for i, (o, h) in enumerate(HERO_PIC):
                b.plot(S('hero.one') + o, h, 34 * (i // 6) % 96, 32 * (i % 6), False, i)       # not-address: lines, columns
                if i % 6 == 5 or i == 27:                       # not-address: a row of them, the last one
                    b.copy()
                    b.begin()
            if b.pair.missing:
                b.why.append('hero %d without a picture' % hero)
        for k in {k for k, _b in at.values()}:
            if tuple(b.pair.b.nx.colours[e] for e in lib.entries(k)) != patch.three(lib.colour[k]):
                b.why.append('level %d: the colours of %s' % (n, k))
        done('levels and heroes', b)
    b.pair.b.R[RT] = 69888 - 19                                 # not-address: the next interrupt's moment inside the level hook
    b.step(LEVEL, iff=1)
    done('a level loaded at an interrupt\'s moment', b)
    b.mem[:] = was
    # the tape's blocks from memory
    for q in delivery_tests(patch, few):
        b.why.append(q)
    done('all 39 blocks of the tape from memory', b)
    b.why += start_test(patch)
    done('the interrupt table of the game\'s start', b)
    if few:
        return
    for speed in (1, 2, 3):
        b = Bench(patch, st, speed)
        b.begin()
        b.plot(spots[0][0], spots[0][1], 40, 64)
        b.copy()
        done('speed %d' % speed, b)
    b = Bench(patch, st, waits=True)                            # a board whose memory waits at 28 MHz
    for k in range(8):                                          # not-address: views here
        b.begin()
        for j in range(8):                                      # not-address: figures here
            a, h = spots[(k + 5 * j) % len(spots)]
            b.plot(a, h, 10 * j, 24 * j, bool(j & 1), j)
        b.copy()
        done('views with memory that waits', b)


def start_test(patch):
    """The game's start changes its interrupt table with dead code: run on the build's block, the table is whole and the pieces are in place"""
    m, tp, bad = Machine(None), patch.lib.tp, []
    a = tp.to['6']
    m.mem[a:a + len(patch.game_block)] = patch.game_block
    m.R[RSP], m.R[RPC] = 0x6000, S('start.table')               # not-address: any free stack
    m.mem[0x6000:0x6002] = [0x04, 0x40]                         # not-address: that stack; a way back
    if m.run(0x4004, 0x6002) is None:                           # not-address: that way back
        return ['the game\'s start does not come back']
    if m.R[14] != 0x81 or set(m.mem[0x8100:0x8201]) != {0x80}:  # not-address: register I; the table and what it holds
        bad.append('the game\'s start does not set its interrupt table')
    at = S('pieces') + patch.pieces_at
    if bytes(m.mem[at:at + len(patch.pieces)]) != patch.pieces:
        bad.append('the game\'s start does not bring the pieces to their place')
    return bad


def delivery_tests(patch, few=False):
    """Each of the two loaders asks for its blocks: the bytes must be the tape's (the build's own places in the game's block) -> faults"""
    tp, bad = patch.lib.tp, []
    m = Machine(patch)
    front = patch.sites[0]
    for i, c in enumerate(tp.names[:9] if few else tp.names):   # not-address: enough for a broken build
        data = patch.game_block if c == '6' else tp.blocks[c]
        mem = [0xAA] * ALL                                      # not-address: a byte
        mem[S('var.bank')] = 0
        R = [0] * len(m.R)
        R[RSP], R[RPC] = 0x5EF0, front[0] if i < 7 else patch.piece('e_load')                   # not-address: a stack no block covers; blocks of the front end
        if c == '6':
            R[RSP] = 0x94F0                                     # not-address: the front end's own stack
        sp = R[RSP]
        mem[sp:sp + 2] = [0x04, 0x40]                           # not-address: a way back
        mem[S('front.load.name' if i < 7 else 'load.name')] = ord(c)
        m.load(mem, R)
        if i < 7:                                               # not-address: as above
            m.mem[front[0]:front[0] + len(front[2])] = list(front[2])
        if m.run(0x4004, sp + 2, 8000000) is None:              # not-address: that way back; an instruction budget
            return bad + ['block %s: the loader does not come back' % c]
        a, n = tp.to[c], len(data)
        if bytes(m.mem[a:a + n]) != data:
            bad.append('block %s: other bytes' % c)
        after = [q for q in (a - 1, a + n) if hwaddr.SCREEN <= q < ALL and m.mem[q] != 0xAA and q not in (sp - 1, sp + 2)]      # not-address: the byte
        if after:
            bad.append('block %s: bytes beside it changed' % c)
        if m.nx.slots[0] != 'rom0' or m.nx.slots[1] != 'rom1' or m.nx.nr[hwaddr.NR_TURBO]:
            bad.append('block %s: slots or speed not given back' % c)
    return bad


def negative_patches(tape_path):
    """Broken builds the checks must catch."""
    nop = lambda n: bytes(n)
    y = lambda k, v: Patch(tape_path, poke={k: v})
    jr = b'\x18'                                                # not-address: an instruction

    class Lists(Patch):
        """One byte of the lists or pictures changed."""

        def __init__(self, change):
            Patch.__init__(self, tape_path)
            change(self)

    def swap(p):                                                # a level's first two pictures in each other's places
        q = bytearray(p.pages[PG_LV])
        a = q[0] | q[1] << 8
        for i in range(40):                                     # not-address: levels here
            a = q[2 * i] | q[2 * i + 1] << 8
            q[a + 21:a + 23], q[a + 25:a + 27] = q[a + 25:a + 27], q[a + 21:a + 23]             # not-address: behind 18 colours and the count
        p.pages[PG_LV] = bytes(q)

    def gone(p):                                                # a hero's picture is not there
        q = bytearray(p.pages[PG_LV])
        q[80:80 + 448] = bytes(448)                             # not-address: the heroes' list
        p.pages[PG_LV] = bytes(q)

    def block(p):                                               # a byte of a packed block
        at = p.syms['blocks'] - ORG + 3                         # not-address: the first block's first piece
        k, o = p.pages[PG_HOOK][at], int.from_bytes(p.pages[PG_HOOK][at + 1:at + 3], 'little')                 # not-address: its page and place
        q = bytearray(p.pages[k])
        q[o + 9] ^= 0x10                                        # not-address: a bit
        p.pages[k] = bytes(q)
    def deaf(p):                                                # the level hook's EI is gone
        q = bytearray(p.pieces)
        at = p.syms['x_level'] - p.syms['x_base'] + 8           # not-address: behind the page's way back, POP AF, JP PO
        if q[at] != 0xFB:                                       # not-address: EI
            raise ValueError('no EI at the end of the level hook')
        q[at] = 0
        p.pieces = bytes(q)

    def table(p):                                               # a byte where the interrupt table lies before the start
        q = bytearray(p.game_block)
        q[0x7F00 - p.lib.tp.to['6']] = 0x3E                     # not-address: that table; an instruction
        p.game_block = bytes(q)
    return [('the pictures never change places', y('h_copy.neg_flip', jr)),
            ('the hidden picture is not cleared', y('clear.neg_clear', b'\x06\x01')),            # not-address: LD B,1 over INC B and the next byte
            ('figures stay under letters', y('h_char.neg_char', jr)),
            ('a turned hero is not turned', y('h_turn.neg_flag', nop(2))),
            ('nobody is drawn turned round', y('h_fig.neg_turn', nop(3))),
            ('figures stand before the scenery', y('h_fig.neg_cov', b'\xC3')),
            ('a walker that lost its type has another\'s picture', y('h_fig.neg_walk', nop(3))),
            ('the speed is not given back', y('settle.neg_speed', nop(3))),
            ('the speed is not given back behind a late hook', y('settle.neg_late_speed', nop(3))),
            ('the original\'s time is not waited out', y('settle.neg_wait', b'\x18\x05')),       # not-address: JR behind the loop
            ('a map drawn twice is not waited out', y('h_map.neg_late', nop(3))),
            ('a message\'s time is taken from the copy', y('h_copy.neg_owed', nop(2))),
            ('HL\' is not the original\'s', y('h_fig.neg_end', nop(1))),
            ('a level keeps the last one\'s colours', y('level.neg_colour', nop(3))),
            ('a level leaves the interrupts off', Lists(deaf)),
            ('two pictures of a level in each other\'s places', Lists(swap)),
            ('heroes without pictures', Lists(gone)),
            ('a piece of ours in the interrupt table', Lists(table)),
            ('a damaged block of the tape', Lists(block))]


# ---- building ---------------------------------------------------------------------------------------------------------------
STRAY_MENU = 'Original monster flicker'          # the menu line: at most 25 characters
STRAY_WHAT = 'a monster out of view may come back with another picture for a moment, as in the original; the default build shows its own'
TAPE_SETS = [['3d75480d421c7d30ae3dc26ce89aae12']]                 # the tapes this build takes: files of a set by their MD5


def build(z80, tape_path, out, name, say=print):
    from . import figoutline, z80tonex as zt
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    ok, first, files = True, None, {}
    prof = load_profile()
    if Patch(tape_path).facts() != (prof['level_kinds'], prof['small_places']):
        raise ValueError('the profile\'s lists for painting are not this build\'s')
    for suffix, what, kw in (('', 'Sprites   ', {}), ('_nooutline', 'No outline', dict(outline=False)), ('_stray', 'Original flicker', dict(stray=True))):
        p = Patch(tape_path, **kw)
        f = os.path.join(str(out), name + '_sprites%s.nex' % suffix)
        zt.convert(str(z80), f, None, True, quiet=True, patch=p)
        bad = boot_check(f, z80, p)
        ok = ok and not bad
        files[suffix] = os.path.basename(f)
        first = first or p
        say('%s: %s  %s  boot %s' % (what, os.path.basename(f), md5(f), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:300]))
    p = Plain(tape_path)
    f = os.path.join(str(out), name + '.nex')
    zt.convert(str(z80), f, None, True, quiet=True, patch=p)
    bad = boot_check(f, z80, p)
    ok = ok and not bad
    say('%s: %s  %s  boot %s' % ('Plain     ', os.path.basename(f), md5(f), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:300]))
    with open(os.path.join(str(out), name + '_outputs.json'), 'w') as f:
        toggles = dict(figoutline.toggle(files['_nooutline']))
        toggles[STRAY_MENU] = {'logic': False, 'what': STRAY_WHAT, 'default': files['_stray'], 'loading': None, 'colours': {}}
        json.dump({'default': files[''], 'plain': name + '.nex', 'toggles': toggles}, f, indent=1)
    return ok, first


def boot_check(nex, z80, patch):
    """Boot the .nex through its stub and tail, with and without NEXLOAD: paging as in the snapshot, every register and every RAM
    byte 0x4000-0xFFFF the snapshot's own (the patched place included), but for the unused bytes the tail stands in; the pages of
    hooks, pictures and blocks are the build's."""
    import copy
    from . import nextboot, recolour as rc, z80tonex as zt
    bad = []
    have = rc.banks(open(nex, 'rb').read())
    for b, data in patch.extra_banks.items():
        if bytes(have.get(b, b'')) != data:
            bad.append('bank %d is not the build\'s' % b)
    for nexload in (False, True):
        s = zt.Z80Snapshot(str(z80))
        copy.copy(patch).apply(s)
        try:
            st = nextboot.boot(nex, s.pc, nexload=nexload, sysrom=nextboot.system_rom3()[0], after=TAIL)
        except (ValueError, RuntimeError) as e:
            bad.append((nexload, 'boot never reached the game start', str(e)[:120]))
            continue
        for n in range(PG_HOOK, PG_LAST + 1):                   # after the start-up: Layer 2 is empty, the pictures and lists whole
            want, page = patch.pages.get(n, bytes(PAGE)), bytes(st['pages'].get(n, bytes(PAGE)))
            first = patch.syms['h_fig'] - ORG if n == PG_HOOK else 0            # before it: variables of the start-up
            if page[first:] != want[first:]:
                bad.append((nexload, 'Next page %d is not the build\'s after the start-up' % n))
        R, mem = st['R'], st['mem']
        w = lambda h, l: R[h] * 256 + R[l]                      # not-address: a pair
        got = {'BC': w(2, 3), 'DE': w(4, 5), 'HL': w(6, 7), 'AF': w(0, 1), 'IX': w(8, 9), 'IY': w(10, 11), "BC'": w(18, 19),
               "DE'": w(20, 21), "HL'": w(22, 23), "AF'": w(16, 17), 'SP': R[12], 'I': R[14], 'IM': R[27], 'IFF': R[26],
               '7FFD': st['p7ffd'] & 0x3F}                      # not-address: port value
        exp = {'BC': s.bc, 'DE': s.de, 'HL': s.hl, 'AF': s.a * 256 + s.f, 'IX': s.ix, 'IY': s.iy, "BC'": s.bc_, "DE'": s.de_,
               "HL'": s.hl_, "AF'": s.a_ * 256 + s.f_, 'SP': s.sp, 'I': s.i, 'IM': s.im, 'IFF': s.iff1,
               '7FFD': s.port7ffd & 0x3F}                       # not-address: port value
        bad += [(nexload, 'register at the game start', k, got[k], exp[k]) for k in exp if got[k] != exp[k]]
        ram = bytes(hwaddr.BANK_SIZE) + bytes(s.banks[5]) + bytes(s.banks[2]) + bytes(s.banks[0])
        diffs = [a for a in range(hwaddr.SCREEN, len(ram)) if mem[a] != ram[a] and not TAIL <= a < TAIL + TAIL_ROOM]
        if diffs:
            bad.append((nexload, 'RAM at the game start differs', len(diffs), ['%04X' % a for a in diffs[:6]]))
    return bad


# ---- painting -----------------------------------------------------------------------------------------------------------
RECOLOUR = {'game': GAME, 'output': 'sprites', 'colours': os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'docs', 'profiles', GAME + '_colours.json'),
            'clear': False,
            'roles': dict(made='every kind has its own palette entries, set once or with its level', kinds=_KINDS, body=1, inside=2, outline=3,
                          entries={k: tuple(ENTRY[k, p] for p in PARTS) for k in _KINDS}),
            'note': 'A "figures" section colours whole kinds: heroes, hero_shot, arrow, magic, treasure, drink, drink_2, burst, and the '
                    'monsters and things of the levels ("level_kinds" in the profile). Key page:place:line:dot: one dot of one picture'}
# the colours a "figures" section names, 1-15: 1 = the figure's own, 2 and 3 black (inside, outline), then white, dark white, dark red, red,
# orange, yellow, green, dark green, cyan, blue, dark magenta, magenta
PAINTS = (None, BLACK, BLACK, 0xFF, 0xB6, 0xA0, 0xE0, 0xF0, 0xFC, 0x1C, 0x14, 0x1F, 0x03, 0xA2, 0xE7)                # not-address: RRRGGGBB here


def dress_figures(nex, rules):
    """A paint file's "figures" section on a built .nex: body, inside and outline of every kind are palette entries of its own. A
    monster's colours come with its level: they are changed in the lists of the levels it lives in."""
    from . import figpaint, recolour as rc
    bank = bytearray(rc.banks(nex).get(PG_HOOK // 2) or b'')
    prof = load_profile()
    at = int(prof['hooks']['syms']['pal'], 16) - ORG            # not-address: a base of sixteen
    if not bank or bank[at] != TRANS or bank[at + BLACK_AT] != BLACK:
        raise ValueError('not a Gauntlet III build')
    if any(':' in k for k in rules):
        raise ValueError('figures: a whole kind takes a colour here; one picture is painted dot by dot ("entries")')
    lists = (PG_LV % 2) * PAGE                                  # the lists' page is the other half of that bank
    for k in _KINDS + tuple(prof['level_kinds']):
        rule = figpaint.rule_for(rules, k)
        if k in _KINDS:
            places, own = {p: [at + ENTRY[k, p]] for p in PARTS}, COLOUR[k]
        else:
            slot, levels, own = prof['level_kinds'][k]
            heads = [lists + (bank[lists + 2 * n] | bank[lists + 2 * n + 1] << 8) for n in levels]
            places = {p: [h + 3 * slot + j for h in heads] for j, p in enumerate(PARTS)}
        for part, place in (('body', 'body'), ('inside', 'inside'), ('outline', 'line')):
            if part in rule:
                n = rule[part]
                for i in places[place]:
                    bank[i] = TRANS if not n and place == 'line' else BLACK if not n else own if n == 1 else PAINTS[n - 1]
    return rc.splice(nex, {PG_HOOK // 2: bytes(bank)})[0]


COLOURS = RECOLOUR['colours']


def colour_identity(peek):
    """Which game a paint file belongs to: the front end's loader and the level kinds of this build."""
    b = hashlib.md5(json.dumps(load_profile()['level_kinds'], sort_keys=True).encode())
    a = S('front.load.begin')
    b.update(bytes(peek(a + i) for i in range(16)))             # not-address: a length
    return {'schema': 1, 'game': GAME, 'engine': GAME, 'keys': 'gauntlet-iii-dots-1: page:place:line:dot', 'inputs': b.hexdigest(), 'geometry': None}


def recolour(nex, cmap):
    """Built .nex bytes + {"page:place:line:dot": RRRGGGBB, 256 = black} -> (new .nex bytes, info). A picture is named by its Next page and
    its place there (32 bytes each, from 1 dot of margin on); only dots of its body or inside take a colour."""
    from . import recolour as rc
    have = {k: bytearray(v) for k, v in rc.banks(nex).items()}
    if PG_HOOK // 2 not in have or PG_FREE // 2 not in have:
        raise ValueError('not a Gauntlet III build')
    inner = {e for (_k, p), e in ENTRY.items() if p != 'line'}
    edge = {e for (_k, p), e in ENTRY.items() if p == 'line'}
    used, changed = 0, {}
    for key, c in cmap.items():
        if key.count(':') != 3:                                 # not-address: a key has four numbers
            continue
        page, place, line, dot = (int(v) for v in key.split(':'))
        wide = 18 if place in _small(page) else 26              # not-address: dots of a line
        i = (page % 2) * PAGE + 32 * place + wide * (line + 1) + dot + 1                        # not-address: the margin first
        q = have.get(page // 2)
        if q is None or not PG_FREE <= page <= PG_LAST or q[i] == 0 or q[i] in edge - inner:
            continue
        q[i] = BLACK_AT if c > 255 else c - 2 if c == TRANS else c & ~0x01 if c & 0x21 == 0x21 else c               # not-address: colours
        changed[page // 2] = bytes(q)
        used += 1
    out, n = rc.splice(nex, changed) if changed else (nex, 0)
    return out, {'banks changed': n, 'map entries used': used, 'map entries ignored': len(cmap) - used}


def _small(page):
    return set(load_profile()['small_places'].get(str(page), ()))


# ---- auto ---------------------------------------------------------------------------------------------------------------
VIS_METHOD = 'the original\'s order and masks'
VIS_ZERO = 'every dot of every shown picture is compared with its figure\'s own colour'


def auto(a, z80, name, out, say):
    from . import runchecks, tapeset, visiblecheck
    say('Game      : %s' % name)
    say('Engine    : %s (figures on two Layer 2 pictures, all worlds from memory)' % GAME)
    if not getattr(a, 'tape', None):
        raise SystemExit('Gauntlet III needs its tape: --tape FILE')
    tapeset.load([str(t) for t in a.tape], TAPE_SETS)
    tp = str(list(a.tape)[0])
    ok, patch = build(z80, tp, out, name, say)
    bad = plain_tests(Plain(tp))
    missed = [nm for nm, q in negative_plain(tp) if not plain_tests(q)]
    ok = ok and not bad and not missed
    say('Plain     : both loaders and the game\'s start -> %s; negative controls: %d of 2 caught' % (
        'only the loader differs from the tape' if not bad else 'FAILED %s' % str(bad[:3])[:300], 2 - len(missed)))
    seen = spritecheck.Passes()
    for r in list(a.rzx or []):
        quick = getattr(a, 'quick', None)
        c, ex, states, pair = verify(patch, r, stop=quick, collect=4, seen=seen)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['figure dots compared']:
            fails['no figure compared: nothing verified'] = 1
        u = unit_tests(patch, states) if states else {'no state for the unit cases FAIL!': 1}
        fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
        caught = {nm: any(k.endswith('FAIL!') for k in unit_tests(q, states, few=True)) for nm, q in negative_patches(tp)}
        runchecks.negatives(runchecks.RUN, caught)
        missed = [nm for nm, hit in caught.items() if not hit]
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        say('Unit      : %s; negative controls: %d of %d caught' % (
            ', '.join('%s %d' % (k, v) for k, v in sorted(u.items()) if not k.startswith('  ')), len(caught) - len(missed), len(caught)))
        for k in sorted(u):
            if k.startswith('  '):
                say('           %s' % k[:240])
        vc = visiblecheck.report(runchecks.RUN, VIS_METHOD, c['figure dots compared'], 0, 0, VIS_ZERO)
        if vc.get('status') == 'fail':
            fails['visible colour cells: %s' % vc.get('why')] = 1
        say('Visible   : method %s; dots checked %d; still a scenery colour 0; original 0 (%s)' % (VIS_METHOD, c['figure dots compared'], VIS_ZERO))
        say('Pictures  : passes in which a shown figure has no picture: %d' % c['a figure is shown without its picture!'])
        ok = ok and not fails
        say('Verify    : %s  %d frames, %d passes, %d figures (%d behind scenery), %d figure dots -> %s' % (
            os.path.basename(str(r)), c['frames'], c['copy events'], c['figure events'], c['covered'], c['figure dots compared'],
            'IDENTICAL' if not fails else 'FAILED %s' % fails))
        if pair:
            for k, (o, b, n) in sorted(pair.t.items()):
                say('            time of a %s: %d T, original %d (%d of them)' % (k, b / n, o / n, n))
            say('            a pass at any of its hooks: %d T early to %d T late' % (-pair.gaps[0], pair.gaps[1]))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:300]))
    if a.rzx:
        say(spritecheck.report(runchecks.RUN, seen))
        ok = ok and not seen.without
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
