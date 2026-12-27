"""Barbarian II: The Dungeon of Drax (Palace 1988, 128K): hero, creatures and effects as hardware sprites over the game's own scenery.
Design: games/barbarian_ii_the_dungeon_of_drax.md. The hooks: asm/barbarian_ii_the_dungeon_of_drax_hooks.asm."""
import collections
import hashlib
import json
import os

from . import enginekit, hooklib, hwaddr, runchecks, scenerypaint, sitetable, tailplace, visiblecheck

GAME = 'barbarian_ii_the_dungeon_of_drax'
T = sitetable.load(GAME)
S = T.site

PAGE = 0x2000                   # not-address: a Next memory page
BASE_AT = 0x4000                # not-address: where the 48K of game memory begins
TOP_AT = 0xC000                 # not-address: the paged bank's place
ALT_PAGE = 24                   # not-address: Next page of alt ROM image 1
HOOK_PAGE, HERO_PAGE, FOE_PAGE, LIB_PAGE = 26, 27, 29, 32         # not-address: the asm's PG_HOOK, PG_HERO, PG_FOE, PG_LIB
MOST_PAGE = 95                  # not-address: the last page of a 1 MB Next
TAIL, TAIL_ROOM = S('local.spare.bytes'), 88        # zeros nothing reads or writes over the whole recording
HOOKS = (('local.view.copy', 'e_view', 0xCD), ('local.view.black', 'e_black', 0xC3))      # not-address: CALL and JP
LEVEL_BANK = {1: 0, 2: 1, 3: 3, 4: 4}               # level -> its bank
SWAPS = ((5, S('local.table.heropics'), 0, 0x2167), (6, 0xD700, 0x2167, 0x5F8))    # not-address: menu 5: man's place, bank 7 offset, bytes


def _np():
    import numpy
    return numpy


def load_profile():
    return enginekit.load_profile(GAME)


def is_barbarian_ii_the_dungeon_of_drax(snap):
    """The unpatched game's bytes at every named site, in a SkoolKit snapshot or a z80tonex one."""
    if getattr(snap, 'machine', None) is None and hasattr(snap, 'banks'):
        from types import SimpleNamespace
        if not getattr(snap, 'is128', False):
            return False
        snap = SimpleNamespace(machine='128K', memory=bytes(hwaddr.BANK_SIZE) + bytes(snap.banks[5])
                               + bytes(snap.banks[2]) + bytes(snap.banks[0]), banks=snap.banks)
    return T.accepts(snap)


# ---- the pictures ----------------------------------------------------------------------------------------------------------
# A picture is five pairs of strips (8 lines, w cells); the hero's table stands in bank 2/5, a creature's in the level's bank.
# Thirteen hero strips come with each level; the princess's set lies in bank 7 and changes places with the man's (menu 5).

KINDS = ('man', 'princess', 'dinosaur', 'savage', 'bird', 'ape', 'lizard', 'vulture', 'beast', 'grub', 'mushroom', 'hunchback',
         'scorpion', 'swordsman', 'fat_man', 'pit_monster', 'crawler', 'snake', 'dwarf', 'eye', 'demon', 'drax', 'claw_beast',
         'puff', 'blood', 'fire', 'severed')
K = {k: i for i, k in enumerate(KINDS)}
OWNER = 255                     # an effect in its owner's colour: a head or a hand
FOES = {1: ((3, 7, 'puff'), (10, 24, 'dinosaur'), (25, 38, 'savage'), (39, 44, 'bird'), (45, 49, 'ape'), (50, 55, 'lizard'),
            (56, 58, 'vulture'), (59, 62, 'lizard')),
        2: ((1, 7, 'puff'), (10, 19, 'beast'), (20, 26, 'grub'), (27, 31, 'mushroom'), (32, 39, 'hunchback'), (40, 44, 'scorpion'),
            (45, 58, 'swordsman')),
        3: ((1, 7, 'puff'), (8, 9, 'fat_man'), (10, 22, 'pit_monster'), (23, 32, 'fat_man'), (33, 36, 'crawler'), (37, 41, 'snake'),
            (42, 47, 'dwarf'), (48, 49, 'fat_man'), (50, 57, 'eye')),
        4: ((1, 19, 'demon'), (20, 45, 'drax'), (46, 49, 'claw_beast'), (50, 56, 'drax'), (60, 60, 'claw_beast'))}
OWNERS = {0xF749: 'dinosaur', 0xF852: 'savage', 0xF942: 'bird', 0xFA06: 'ape', 0xFAC4: 'vulture', 0xFB78: 'lizard', 0xF823: 'beast',
          0xF93C: 'swordsman', 0xFA2B: 'hunchback', 0xFAE7: 'grub', 0xFBAE: 'mushroom', 0xFC8C: 'scorpion', 0xF407: 'pit_monster',
          0xF4DC: 'fat_man', 0xF5D3: 'crawler', 0xF698: 'snake', 0xF756: 'eye', 0xF834: 'dwarf', 0xF6DD: 'claw_beast', 0xF7B8: 'demon',
          0xF8DF: 'drax'}      # the creature's data at local.var.owner
# one fixed colour a kind (the computer's 0-15). The hero has none of his own (his fill is the level's ink): dark white. Creatures:
# colours the game shows, other than the ground they walk on (level 1 magenta, 2 yellow and cyan, 3 cyan and yellow, 4 cyan).
COLOURS_OF = {'man': 7, 'princess': 7, 'dinosaur': 6, 'savage': 5, 'bird': 13, 'ape': 14, 'lizard': 5, 'vulture': 6, 'beast': 3, 'grub': 9,
              'mushroom': 11, 'hunchback': 11, 'scorpion': 3, 'swordsman': 11, 'fat_man': 11, 'pit_monster': 3, 'crawler': 9,
              'snake': 3, 'dwarf': 11, 'eye': 15, 'demon': 6, 'drax': 11, 'claw_beast': 14, 'puff': 15, 'blood': 10, 'fire': 14,
              'severed': 7}
ROLES = (1, 2, 3)               # body, inside, outline in every kind's palette row; 4 the shadow's black; 5-15 are free for painting
SHADOW = 4
HERO_PICS, FOE_PICS, EFFECTS, ROW_PICS = 79, 62, 18, 80
SPECK = 10


def foe_kind(level, p):
    for a, z, k in FOES[level]:
        if a <= p <= z:
            return k
    return 'puff'


def flat_of(banks, level, princess=False):
    """The game's memory with a level's bank on top and the hero strips it brings, as its own code at 0x6005 and 0x9FA0 leaves them."""
    np = _np()
    b = {n: np.frombuffer(bytes(banks[n]), np.uint8).copy() for n in (5, 2, 6, 7, LEVEL_BANK[level])}
    v = np.concatenate([np.zeros(BASE_AT, np.uint8), b[5], b[2], b[LEVEL_BANK[level]]])
    six = b[6]
    if princess:
        for where, at, off, n in SWAPS:
            room = v if where == 5 else six
            at = at if where == 5 else at - TOP_AT
            room[at:at + n] = b[7][off:off + n].copy()
    h = S('local.levels') - TOP_AT + 8 * (level - 1)
    w = lambda i: int(six[h + i]) | int(six[h + i + 1]) << 8
    q, dots = six[w(0) - TOP_AT:][:52].copy(), w(6)
    for i in range(13):
        a = (int(q[4 * i]) | int(q[4 * i + 1]) << 8) - dots + S('local.herolevel.dots')
        q[4 * i], q[4 * i + 1] = a & 255, a >> 8 & 255
    v[S('local.herolevel.strips'):][:52] = q
    v[S('local.herolevel.dots'):][:0x2C8] = six[dots - TOP_AT:][:0x2C8]        # not-address: bytes
    return v


def strips_of(v, who, p):
    """[(row, offset in cells, width, address, rows)] of a picture"""
    word = lambda a: int(v[a]) | int(v[a + 1]) << 8
    if who == 'effect':
        g = word(S('local.table.effects') + 2 * (p - 1))
        first = [word(S('local.table.effects') + 2 * i) for i in range(p - 1)]
        return [] if g < TOP_AT or g in first else [(0, 0, 2, g, 2)]
    hero, out = who == 'hero', []
    at = S('local.table.heropics') if hero else word(S('local.foepics'))
    tab = S('local.table.herostrips') if hero else S('local.table.foestrips')
    for k in range(5):
        i = int(v[at + p * 5 + k])
        if not i:
            continue
        g, b, c = word(tab + 4 * i), int(v[tab + 4 * i + 2]), int(v[tab + 4 * i + 3])
        two = ((b & 15, (b >> 4) - 3), (c & 15, (c >> 4) - 3)) if hero else ((b & 15, (c & 15) - 6), (b >> 4, (c >> 4) - 6))
        for j, (w, o) in enumerate(two):
            if w:
                out.append((2 * k + j, o, w, g + 8 * (b & 15) * j, 1))
    return out


def dots_of(v, strip):
    """A strip's dots, 8 lines a row, as it stands in memory"""
    np = _np()
    _, _, w, g, rows = strip
    q = v[g:g + 8 * w * rows].reshape(rows, w, 8).transpose(0, 2, 1).reshape(rows * 8, w)
    return np.unpackbits(q, axis=1)


def canvas(v, strips):
    """-> (dots, x of the left edge from the picture's own zero), row 0 on top"""
    np = _np()
    x0, x1, h = min(s[1] for s in strips), max(s[1] + s[2] for s in strips), max(s[0] + s[4] for s in strips)
    B = np.zeros((8 * h, 8 * (x1 - x0)), np.uint8)
    for s in strips:
        B[8 * s[0]:8 * (s[0] + s[4]), 8 * (s[1] - x0):8 * (s[1] - x0 + s[2])] |= dots_of(v, s)
    return B, 8 * x0


def _spots(b, eight):
    """Connected spots -> (label of each dot, sizes)"""
    np = _np()
    L, sizes = np.zeros(b.shape, np.int32), [0]
    todo, n = {(int(y), int(x)) for y, x in zip(*b.nonzero())}, 0
    near = [(1, 0), (-1, 0), (0, 1), (0, -1)] + ([(1, 1), (1, -1), (-1, 1), (-1, -1)] if eight else [])
    while todo:
        n += 1
        st, k = [todo.pop()], 0
        while st:
            y, x = st.pop()
            L[y, x] = n
            k += 1
            for u, w in near:
                q = (y + u, x + w)
                if q in todo:
                    todo.discard(q)
                    st.append(q)
        sizes.append(k)
    return L, sizes


def _ring(b, eight):
    np = _np()
    o, n = np.zeros_like(b), np.pad(b, 1)
    for u in (-1, 0, 1):
        for w in (-1, 0, 1):
            if (u or w) and (eight or not (u and w)):
                o |= n[1 + u:n.shape[0] - 1 + u, 1 + w:n.shape[1] - 1 + w]
    return o & (1 - b)


_LOOKS = {}


def look(B, shadow):
    """A picture's lit dots -> its parts, one dot larger on every side: 0 nothing, 1 body (the lit dots), 2 the black lines inside,
    3 the outline (black dots that touch what is not the figure), 4 the black of the dotted shadow at the feet."""
    np = _np()
    key = (shadow, B.shape, B.tobytes())
    if key in _LOOKS:
        return _LOOKS[key]
    b = np.pad(B, 1)
    sh = np.zeros_like(b)
    if shadow:
        low = max(0, b.shape[0] - 9)                    # the last 8 lines
        L, size = _spots(b, False)
        size = np.array(size)
        sh[low:] = (b[low:] == 1) & (size[L[low:]] <= 3)
        n = np.pad(sh, ((1, 1), (4, 4)))
        crowd = sum(n[1 + u:1 + u + sh.shape[0], 4 + w:4 + w + sh.shape[1]].astype(int) for u in (-1, 0, 1) for w in range(-4, 5))
        sh = sh & (crowd >= 4)                          # all at once: a turned picture has the turned look
    f = b & (1 - sh)
    near, out = _ring(f, False), np.zeros_like(b)
    L, _ = _spots(np.pad(1 - (f | near), 1, constant_values=1), False)
    outside = L == L[0, 0]
    beside = outside.copy()                             # with the eight dots round it
    for u in (-1, 0, 1):
        for w in (-1, 0, 1):
            beside |= np.roll(np.roll(outside, u, 0), w, 1)
    outside, beside = outside[1:-1, 1:-1], beside[1:-1, 1:-1]
    rest = (~outside & (f == 0) & (near == 0)).astype(np.uint8)
    corner = _ring(f, True)
    out[(rest == 1) & (corner == 1)] = 2
    rest[corner == 1] = 0
    L, size = _spots(rest, True)
    out[(rest == 1) & (np.array(size)[L] <= SPECK)] = 2
    out[near == 1] = 2
    out[(near == 1) & beside] = 3
    under = _ring(sh, False)
    out[(under == 1) & (out == 0) & (sh == 0)] = SHADOW
    out[f == 1] = 1
    out[(sh == 1) & (out != 1)] = 0
    _LOOKS[key] = out
    return out


def has_shadow(who, level, p):
    return not (who == 'effect' or who == 'foe' and (level == 4 or level == 3 and 37 <= p <= 41))


def pictures(banks):
    """(set, level, place in the page's index, kind, colour of, strips, memory) of every picture; set 0 man, 1 princess, 2 the level's own"""
    for princess in (0, 1):
        for level in LEVEL_BANK:
            v = flat_of(banks, level, princess)
            for p in range(HERO_PICS):
                yield princess, level, p, princess, princess, 'hero', strips_of(v, 'hero', p), v
    for level in LEVEL_BANK:
        v = flat_of(banks, level)
        for p in range(FOE_PICS):
            k = K[foe_kind(level, p)]
            yield 2, level, p, k, k, 'foe', strips_of(v, 'foe', p), v
        for c in range(1, EFFECTS + 1):
            k = K['blood'] if c <= 5 else K['fire'] if level == 4 and c < 14 else OWNER
            yield 2, level, FOE_PICS + c - 1, K['severed'] if k == OWNER else k, k, 'effect', strips_of(v, 'effect', c), v


def cut(F):
    """The 16 x 16 grid that needs the fewest tiles -> [(x, y, tile's 256 dots)]"""
    np = _np()
    h, w = F.shape
    best = None
    ink = F != 0
    for oy in range(16):
        rows = np.add.reduceat(np.pad(ink, ((oy, 0), (0, 0))), np.arange(0, h + oy, 16), 0) > 0
        for ox in range(16):
            n = int((np.add.reduceat(np.pad(rows, ((0, 0), (ox, 0))), np.arange(0, w + ox, 16), 1) > 0).sum())
            if best is None or n < best[0]:
                best = n, oy, ox
    _, oy, ox = best
    G = np.pad(F, ((oy, -(h + oy) % 16), (ox, -(w + ox) % 16)))
    return [(x - ox, y - oy, G[y:y + 16, x:x + 16]) for y in range(0, G.shape[0], 16) for x in range(0, G.shape[1], 16)
            if G[y:y + 16, x:x + 16].any()]


_LIBRARY = {}


def library(banks):
    """-> (the four pages of lists, the tiles as 128 bytes each, the kind of each tile). Banks 2 and 5 may hold the build's own code."""
    np = _np()
    key = hashlib.md5(b''.join(bytes(banks[n]) for n in (0, 1, 3, 4, 6, 7)) + bytes(banks[5])[S('local.table.heropics') - BASE_AT:]).hexdigest()
    if key in _LIBRARY:
        return _LIBRARY[key]
    pages, seen, lists, tiles, kinds = [bytearray(4 * 2 * ROW_PICS), bytearray(4 * 2 * ROW_PICS), bytearray(2 * 2 * ROW_PICS),
                                        bytearray(2 * 2 * ROW_PICS)], {}, {}, [], []
    for sett, level, place, kind, colour, who, strips, v in pictures(banks):
        if not strips:
            continue
        B, x0 = canvas(v, strips)
        if not B.any():
            continue
        F = look(B, has_shadow(who, level, place))
        page, row = (sett, level - 1) if sett < 2 else (2 + (level - 1) // 2, (level - 1) % 2)
        s = strips[0]
        k = (page, tuple(s[:3]), colour, x0, F.shape, F.tobytes(), kind)
        if k not in lists:
            body = b''
            cuts = cut(F)
            d = (min(t[0] for t in cuts) + x0 - 1 + 64) // 8      # cells: a wide picture's own zero moves, so that every x fits a byte
            head = bytes((20 * s[0], s[0], s[1] - d & 255, s[1] - d + s[2] & 255, colour))
            for x, y, t in cuts:
                tk = (kind, t.tobytes())
                if tk not in seen:
                    seen[tk] = len(tiles)
                    tiles.append((t[:, 0::2] << 4 | t[:, 1::2]).tobytes())
                    kinds.append(kind)
                tx, ty = x + x0 - 1 + 64 - 8 * d, y - 1 + 16               # not-address: the lists' bias, as the asm's
                if not (0 <= tx < 256 and 0 <= ty < 128):
                    raise ValueError('a tile out of its list\'s reach')
                body += bytes((tx, ty)) + seen[tk].to_bytes(2, 'little')
            if len(cuts) > 32:
                raise ValueError('a picture of %d tiles' % len(cuts))
            lists[k] = len(pages[page])
            pages[page] += bytes((len(cuts),)) + head + body
        at = 2 * (row * ROW_PICS + place)
        pages[page][at:at + 2] = lists[k].to_bytes(2, 'little')
    if max(map(len, pages)) > PAGE or len(tiles) > 64 * (MOST_PAGE + 1 - LIB_PAGE):
        raise ValueError('the pictures do not fit: %s, %d tiles' % ([len(p) for p in pages], len(tiles)))
    _LIBRARY[key] = [bytes(p.ljust(PAGE, b'\0')) for p in pages], b''.join(tiles), np.array(kinds, np.uint8)
    return _LIBRARY[key]


def lib_pages(tiles):
    return (len(tiles) + PAGE - 1) // PAGE


def without_outline(tiles):
    """Outline dots -> transparent: data, no other code"""
    np = _np()
    t = np.frombuffer(tiles, np.uint8)
    t = np.where(t >> 4 == ROLES[2], t & 15, t)
    return np.where(t & 15 == ROLES[2], t & 0xF0, t).astype(np.uint8).tobytes()


LEVEL = (0, 6, 7)               # a colour gun of the Next's palette: off, on, bright


def rgb9(c):
    """The computer's colour 0-15 as the Next's two palette bytes."""
    v = [LEVEL[(2 if c & 8 else 1) if c >> s & 1 else 0] for s in (1, 2, 0)]        # red, green, blue
    return bytes((v[0] << 5 | v[1] << 2 | v[2] >> 1, v[2] & 1))


def palette():
    """32 rows of 16 colours: a row a kind: nothing, body, inside, outline, shadow, then 11 free for painting."""
    free = (0, 7, 15, 2, 10, 4, 12, 6, 14, 5, 9)
    out = b''
    for row in range(32):
        cols = [0, COLOURS_OF[KINDS[row]], 0, 0, 0] if row < len(KINDS) else [0] * 5
        out += b''.join(rgb9(c) for c in (*cols, *free))
    return out


class Patch:
    name = 'Barbarian II figures -> hardware sprites (stubs in spare bytes, the game\'s own copier on its own clean table)'
    uses_printer_buffer = False
    keep_printer_buffer = True
    hook_page_data = b''
    setup_call = 0xD000                 # not-address: the loader stub's own setup origin, outside game memory
    tail_addr = TAIL

    def __init__(self, prof=None, outline=True, poke=None):
        """poke: {label or (label, offset): bytes} for a broken build."""
        from .build import rom48
        self.prof = prof or load_profile()
        self.outline = outline
        h = self.prof['hooks']
        self.syms = y = {k: int(v, 16) for k, v in h['syms'].items()}
        code, stub = bytearray.fromhex(h['code']), bytearray.fromhex(h['stub'])
        put = lambda name, data: code.__setitem__(slice(y[name] - y['code'], y[name] - y['code'] + len(data)), data)
        put('colours', palette())
        put('puffkind', bytes((K['puff'],)))
        put('owners', b''.join(a.to_bytes(2, 'little') + bytes((K[k],)) for a, k in OWNERS.items()).ljust(72, b'\0'))
        for k, v in (poke or {}).items():
            at = y[k] if isinstance(k, str) else y[k[0]] + k[1]
            to, org = (stub, y['STUBS']) if at >= BASE_AT else (code, y['code'])
            to[at - org:at - org + len(v)] = v
        self.page = bytes(rom48()[PAGE:hwaddr.BANK_SIZE])       # alt ROM: Sinclair's own, its spare bytes hold the start-up registers
        plain = tailplace.PlainAltrom
        self.slot1, self.altrom = (ALT_PAGE, plain.ORG), (plain.ORG, plain.ORG + 20)
        self.stub_extra = bytes.fromhex(h['setup'])
        self.code = bytes(code)
        self.sites = [(S(name), T.expected(name)[:3], bytes((op,)) + y[sym].to_bytes(2, 'little')) for name, sym, op in HOOKS]
        self.sites.append((y['STUBS'], T.expected('local.spare.bytes')[y['STUBS'] - TAIL:][:len(stub)], bytes(stub)))
        self.extra_banks, self.pages = {}, {}

    def apply(self, snap):
        if not is_barbarian_ii_the_dungeon_of_drax(snap):
            raise ValueError('Not the supported Barbarian II snapshot')
        n = hwaddr.BANK_SIZE
        banks = {b: bytes(snap.banks[b]) for b in range(8)}
        ram = bytearray(banks[5] + banks[2])
        for a, old, new in self.sites:
            if bytes(ram[a - n:a - n + len(old)]) != old:
                raise ValueError('unexpected code at %04X' % a)
            ram[a - n:a - n + len(new)] = new
        snap.banks[5], snap.banks[2] = bytes(ram[:n]), bytes(ram[n:])
        self.original = banks
        lists, tiles, _ = library(banks)
        tiles = tiles if self.outline else without_outline(tiles)
        self.pages = {HOOK_PAGE: self.code.ljust(PAGE, b'\0'), HERO_PAGE: lists[0], HERO_PAGE + 1: lists[1], FOE_PAGE: lists[2], FOE_PAGE + 1: lists[3]}
        for i in range(lib_pages(tiles)):
            self.pages[LIB_PAGE + i] = tiles[PAGE * i:PAGE * (i + 1)].ljust(PAGE, b'\0')
        self.extra_banks = {ALT_PAGE // 2: self.page + bytes(PAGE)}
        for b in range(HOOK_PAGE // 2, max(self.pages) // 2 + 1):
            self.extra_banks[b] = b''.join(bytes(self.pages.get(2 * b + i, bytes(PAGE))) for i in (0, 1))


class PlainPatch(tailplace.PlainAltrom):
    """The conversion alone, its start-up tail at the same place as the sprite build's."""
    tail_addr = TAIL

    def __init__(self):
        tailplace.PlainAltrom.__init__(self, keep_printer_buffer=True)

def build(z80, out, name, say=print):
    """Plain, sprite and outline-off builds, each boot-checked. -> (ok, {key: path})."""
    from . import z80tonex as zt
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    ok, files = True, {}
    for key, suffix, p in (('plain', '', PlainPatch()), ('sprites', '_sprites', Patch()), ('nooutline', '_nooutline', Patch(outline=False))):
        files[key] = os.path.join(out, name + suffix + '.nex')
        zt.convert(z80, files[key], None, True, quiet=True, patch=p, keep_printer_buffer=True)
        bad = boot_check(files[key], z80, p)
        ok = ok and not bad
        say('%-10s: %s  %s  boot %s' % (key.capitalize(), os.path.basename(files[key]), md5(files[key]), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    return ok, files


def boot_check(nex, z80, patch):
    """Boot the .nex through its stub and tail, with and without NEXLOAD: paging as in the snapshot, every register and every RAM
    byte 0x4000-0xFFFF the snapshot's own (patched sites included) but for the tail's room."""
    import copy
    from . import nextboot, z80tonex as zt
    bad = []
    for nexload in (False, True):
        s = zt.Z80Snapshot(z80)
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
        ram = bytes(s.banks[5]) + bytes(s.banks[2]) + bytes(s.banks[0])
        diffs = [a for a in range(BASE_AT, 0x10000) if mem[a] != ram[a - BASE_AT] and not TAIL <= a < TAIL + TAIL_ROOM]      # not-address: 64K
        if diffs:
            bad.append((nexload, 'RAM at the game start differs', len(diffs), ['%04X' % a for a in diffs[:6]]))
    return bad


# ---- the verifier ----------------------------------------------------------------------------------------------------------
# Differential: at every hooked place (and where the sign and the energy box are drawn) the original and the patched code run from


# ---- the verifier ----------------------------------------------------------------------------------------------------------
# Differential: at every copy of the view (0x9E47) and every blackening (0x6368) the original and the patched code run from one state to
# the same join; registers and memory must be the same, but for the view on the screen: there the build must hold the scenery alone
# (the game's own table with every kept pointer put back) and its sprite layer the figures, taken from the 21 records' strips, never
# from the build's lists or tiles: dot for dot, colour for colour. Two interrupts fall into both runs at any place: the handler's
# paging takes the hook's pages away. The original's own view must be the clean one with the figures' dots on it.

COPY, BLACK = S('local.view.copy'), S('local.view.black')
JOIN = COPY + 3                 # behind the CALL
CLEANED = COPY + 12             # behind the original's own CALL of 0xA9E7
PCS = [COPY, BLACK]
T_LINE, LINES, TOP = 228, 311, 63       # not-address: a 128K frame
FAST = 6.5                      # 28 MHz over 3.5 with the memory's waits, the slower core's
STACK_MAX = 64                  # bytes below the game's SP (0xC000 at the copy): zeros from 0xBF01 to 0xBFCB on every level
SPAN = (659, 664)               # not-address: lines the hook takes: the original's copy takes 151,099 T at least
CMP = hooklib.CMP               # R is left out: no code that runs in the game reads it (one LD A,R, never reached)
HERO, FOE, EFFECT = (0, 10), (10, 20), (20, 21)
VIEW, VTABLE = (40, 160), 0xB900        # lines of the view; its table: 15 x 32 pointers
UPLOAD_SHOWN = 'upload into a shown pattern!'


class Next(hooklib.NextModel):
    """hooklib's Next with slots 0 and 1, the 128K's paging port, the sprites' palette and clip window."""

    def __init__(self, sim, patch, rom, **k):
        self.lib, self.rom = patch.pages, rom
        self.pages = {n: bytearray(v) for n, v in patch.pages.items() if n == HOOK_PAGE}
        self.slots, self.pal, self.palat, self.clipwin, self.halves = {0: 0xFF, 1: 0xFF}, {}, 0, [0, 255, 40, 159], None
        self.banks, self.top, self.flips = {}, 0, []
        hooklib.NextModel.__init__(self, sim, **k)

    def slot_to(self, s, v):
        old, at, mem = self.slots[s], s * PAGE, self.sim.memory
        if old == v:
            return
        if old in self.pages:
            self.pages[old][:] = mem[at:at + PAGE]
        elif old != 0xFF and bytes(mem[at:at + PAGE]) != self.lib[old]:
            self.c['a page of the library was written!'] += 1
        mem[at:at + PAGE] = self.rom[at:at + PAGE] if v == 0xFF else self.pages[v] if v in self.pages else self.lib[v]
        self.slots[s] = v

    def nextreg(self, reg, v):
        hooklib.NextModel.nextreg(self, reg, v)
        if reg == 0x40:                         # not-address: palette index
            self.palat = 2 * v
        elif reg == 0x44:                       # not-address: palette bytes
            if self.nr.get(0x43) == 0x20:       # not-address: palette register: the sprites' first palette
                self.pal[self.palat] = v
            self.palat += 1
        elif reg in (0x50, 0x51):               # not-address: slots 0 and 1
            self.slot_to(reg - 0x50, v)         # not-address: NextReg number

    def write_port(self, regs, port, value, *x):
        if not port & 0x8002:                   # not-address: the 128K's paging port
            page_in(self, value)
            for s in (0, 1):                    # the machine puts the ROM back into both
                self.slot_to(s, 0xFF)
        elif port & 255 == 0x5B:                # not-address: sprite patterns
            if self.halves is None:
                self.halves = self.shown_halves()
            if self.pidx >> 7 in self.halves:
                self.c[UPLOAD_SHOWN] += 1
            self.pattern[self.pidx] = value
            self.pidx = (self.pidx + 1) & 0x3FFF        # not-address: the size of the pattern memory
        else:
            hooklib.NextModel.write_port(self, regs, port, value, *x)

    def _attr(self, n, k, v):
        self.halves = self._shown = None
        self.attrs[n][k] = v


def page_in(m, value):
    """The bank of a write to the 128K's paging port into the top slot."""
    b = value & 7
    if b != m.top:
        m.banks[m.top][:] = m.sim.memory[TOP_AT:]
        m.sim.memory[TOP_AT:] = m.banks[b]
        m.top = b


class Old:
    """The original's machine: the paging port."""

    def __init__(self, sim):
        self.sim, self.banks, self.top = sim, {}, 0
        sim.set_tracer(self)

    def read_port(self, regs, port):
        return 0xFF

    def write_port(self, regs, port, value, *x):
        if not port & 0x8002:                   # not-address: the 128K's paging port
            page_in(self, value)


def layer(nx):
    """What the sprites show: 192 x 256: 0 nothing, else 1 + the 9-bit colour."""
    np = _np()
    out = np.zeros((192 + 96, 256 + 96), np.uint16)
    if not nx.nr.get(0x15, 0) & 1:              # not-address: sprites on
        return out[32:224, 32:288]
    pal = np.array([1 + (nx.pal.get(2 * i, 0) << 1 | nx.pal.get(2 * i + 1, 0) & 1) for i in range(256)], np.uint16)
    pat = np.frombuffer(bytes(nx.pattern), np.uint8)
    for a in nx.attrs:
        if not a[3] & 0x80:
            continue
        n = (a[3] & 63) << 1 | a[4] >> 6 & 1
        q = pat[128 * n:128 * n + 128].reshape(16, 8)
        t = np.empty((16, 16), np.uint8)
        t[:, 0::2], t[:, 1::2] = q >> 4, q & 15
        if a[2] & 8:
            t = t[:, ::-1]
        x, y = a[0] | (a[2] & 1) << 8, a[1] | (a[4] & 1) << 8
        if x > 335 or y > 271:                  # not-address: outside the canvas
            continue
        z = out[y:y + 16, x:x + 16]
        z[t != 0] = pal[(a[2] & 0xF0) + t[t != 0]]
    x0, x1, y0, y1 = nx.clipwin
    out = out[32:224, 32:288]
    out[:y0] = out[y1 + 1:] = 0
    out[:, :x0] = out[:, x1 + 1:] = 0
    return out


def colour_of(kind, part):
    b = rgb9(COLOURS_OF[KINDS[kind]] if part == 1 else 0)
    return 1 + (b[0] << 1 | b[1])


def figures_of(v):
    """The figures as the game's records say, back to front: (who, picture number, kind, [(column, row, width, rows, address, turned, dropped)])"""
    out, x0, level = [], int(v[S('local.var.world')]), int(v[S('local.var.level')])
    for who, (a, z) in (('hero', HERO), ('foe', FOE), ('effect', EFFECT)):
        q = []
        for i in range(a, z):
            r = v[S('local.var.records') + 20 * i:][:20].astype(int)
            if r[0] & 1:
                x = r[5] + 256 * r[6] - x0 & 0xFFFF
                s = x - 0x10000 if x & 0x8000 else x
                c = (x & 255) - (x & 128) * 2
                q.append((c, int(r[2]), int(r[7]), 2 if who == 'effect' else 1, int(r[12] + 256 * r[13]), int(r[0] >> 1 & 1), c != s))
        if not q:
            continue
        if who == 'hero':
            p, k = int(v[S('local.var.hero')]), K['princess' if v[S('local.hero.which')] == 53 else 'man']
        elif who == 'foe':
            p = int(v[S('local.var.foe')])
            k = K[foe_kind(level, p)]
        else:
            word = lambda at: int(v[at]) | int(v[at + 1]) << 8
            p = next((i + 1 for i in range(EFFECTS) if word(S('local.table.effects') + 2 * i) == q[0][4]), 0)
            if not p:
                continue
            k = K['blood' if p <= 5 else 'fire' if level == 4 and p < 14 else OWNERS.get(word(S('local.var.owner')), 'puff')]
        out.append((who, p, k, level, q))
    return out


def wanted(v, outline=True):
    """-> (the sprite layer as `layer` gives it, the original's ink and clear masks over the view)"""
    np = _np()
    out = np.zeros((192 + 256, 256 + 512), np.uint16)
    ink, clear = np.zeros((192 + 256, 256 + 512), bool), np.zeros((192 + 256, 256 + 512), bool)
    for who, p, k, level, q in figures_of(v):
        x0, y0 = min(s[0] for s in q), min(s[1] for s in q)
        B = np.zeros((8 * max(s[1] + s[3] - y0 for s in q), 8 * max(s[0] + s[2] - x0 for s in q)), np.uint8)
        keep = np.zeros(B.shape[0] + 2, bool)
        for c, y, w, n, g, turned, dropped in q:
            b = dots_of(v, (0, 0, w, g, n))
            b = b[:, ::-1] if turned else b
            yy, xx = 8 * (y - y0), 8 * (c - x0)
            B[yy:yy + 8 * n, xx:xx + 8 * w] |= b
            if dropped:
                continue
            up, down = any(s[1] == y - 1 for s in q), any(s[1] == y + n for s in q)
            keep[yy + 1 - (not up):yy + 1 + 8 * n + (not down)] = True
            m = np.pad(b, 1)
            cell = np.zeros_like(b)
            for cy in range(n):
                for cx in range(w):
                    t = np.pad(b[8 * cy:8 * cy + 8, 8 * cx:8 * cx + 8], 1)
                    for u in range(3):
                        for z in range(3):
                            cell[8 * cy:8 * cy + 8, 8 * cx:8 * cx + 8] |= t[u:u + 8, z:z + 8]
            at = slice(128 + 40 + 8 * y, 128 + 40 + 8 * y + 8 * n), slice(256 + 8 * c, 256 + 8 * c + 8 * w)
            if at[0].stop <= 128 + 40 + 120 and at[0].start >= 0 and at[1].start >= 0:
                clear[at] |= cell == 1
                ink[at] = ink[at] & (cell == 0) | (b == 1)
        # (a turned picture is the turned look: the shadow and spot rules see the same neighbours)
        F = look(B, has_shadow(who, level, p)).copy()
        F[~keep] = 0
        if not outline:
            F[F == ROLES[2]] = 0
        y, x = 128 + 40 + 8 * y0 - 1, 256 + 8 * x0 - 1
        if y < 0 or x < 0 or y + F.shape[0] > out.shape[0] or x + F.shape[1] > out.shape[1]:
            continue
        z = out[y:y + F.shape[0], x:x + F.shape[1]]
        z[F != 0] = np.where(F == 1, colour_of(k, 1), colour_of(k, 2))[F != 0]
    cutout = lambda a: a[128:320, 256:512]
    out, ink, clear = (cutout(a).copy() for a in (out, ink, clear))
    for a in (out, ink, clear):
        a[:VIEW[0]] = 0
        a[VIEW[1]:] = 0
    return out, ink, clear


def scenery(v):
    """The view's cells with the figures out of the table: 15 x 32 x 9 bytes, and the last cell's address"""
    np = _np()
    p = v[VTABLE:VTABLE + 960].copy()
    for i in range(20, -1, -1):
        r = v[S('local.var.records') + 20 * i:][:20].astype(int)
        if r[0] & 5 == 5:
            s, d = r[16] + 256 * r[17], r[10] + 256 * r[11] - VTABLE
            for _ in range(r[3]):
                p[d:d + 2 * r[4]] = v[s:s + 2 * r[4]]
                s += 2 * r[4]
                d += 64
    at = p[0::2].astype(int) | p[1::2].astype(int) << 8
    return v[(at[:, None] + np.arange(9)) & 0xFFFF].reshape(15, 32, 9), int(at[-1])        # not-address: 64K


def _screen_rows():
    np = _np()
    return np.array([BASE_AT + ((y & 0xC0) << 5) + ((y & 7) << 8) + ((y & 0x38) << 2) for y in range(*VIEW)])        # not-address: the ULA's bits


class Pair:
    """The two machines of the differential test."""

    def __init__(self, patch, speed=0):
        from .build import rom48
        from .sk import _rw_simulator
        Sim = _rw_simulator()
        rom = bytes(rom48())
        self.patch, self.rom_o, self.rom_p = patch, rom, rom[:PAGE] + patch.page
        self.so = Sim(bytearray(0x10000), {}, config={'int_active': 0})     # not-address: 64K; interrupts come from run()
        self.sp_ = Sim(bytearray(0x10000), {}, config={'int_active': 0})    # not-address: 64K
        self.old = Old(self.so)
        self.nx = Next(self.sp_, patch, self.rom_p, speed=speed, t_line=T_LINE, lines=LINES, fast=FAST)
        self.depth = 0

    def run(self, sim, stop, ints=(), watch=None, at=None, limit=6000000):     # not-address: instruction budget
        R, ops, mem = sim.registers, sim.opcodes, sim.memory
        sp = low = R[12]
        ints = sorted(ints, reverse=True)
        due = ints.pop() if ints else -1
        for n in range(limit):
            pc = R[24]
            if pc == at or n >= due >= 0:                   # an interrupt, as the machine takes one (not inside another)
                if R[26]:
                    R[12] -= 2
                    mem[R[12]], mem[R[12] + 1] = pc & 255, pc >> 8
                    R[24], R[26] = S('local.isr.vector'), 0
                    due, at = (ints.pop() if ints else -1), None
                    continue
            if watch and pc in watch:
                watch[pc]()
            ops[mem[pc]]()
            low = min(low, R[12])
            if R[24] == stop and R[12] >= sp:
                return sp - low
        return None

    def event(self, pc, R, ram, banks, top, line=100, speed=None, ints=(), at=None):
        """One place from one state (ram: the original's 48K, bank `top` on top). -> faults"""
        np = _np()
        f, nx, so, sm, old = [], self.nx, self.so, self.sp_, self.old
        flat, pat = bytearray(self.rom_o) + ram, bytearray(self.rom_p) + ram
        for a, _, new in self.patch.sites:
            pat[a:a + len(new)] = new
        for m in (nx, old):
            m.banks, m.top = {b: bytearray(v) for b, v in banks.items()}, top
        so.memory[:], sm.memory[:] = flat, pat
        so.registers[:], sm.registers[:] = R, R
        nx.slots, nx.real, nx.t_last = {0: 0xFF, 1: 0xFF}, float((line + LINES * T_LINE) * T_LINE), R[25]
        if speed is not None:
            nx.nr[7] = speed
        was, n0, t0 = nx.nr[7] & 3, nx.now(), R[25]
        self.lines = {}
        gone = lambda k: self.lines.setdefault(k, int((nx.now()) // T_LINE))
        y = self.patch.syms
        stop = JOIN if pc == COPY else None
        if stop is None:
            sp = R[12] - BASE_AT
            stop = ram[sp] | ram[sp + 1] << 8
        try:
            depth = self.run(sm, stop, ints, {y['flip']: lambda: gone('flip'), y['rest']: lambda: gone('copied')}, at)
        except Exception as e:                  # a model failure is a failure of the case
            return [('patched code raised', type(e).__name__, str(e)[:80], '%04X' % sm.registers[24])]
        if depth is None:
            return [('patched code did not come back', '%04X' % sm.registers[24])]
        own = self.run(so, stop, (*ints, 100) if at else ints)
        self.took, self.t = (nx.now() - n0) / T_LINE, so.registers[25] - t0
        if nx.slots != {0: 0xFF, 1: 0xFF}:
            f.append(('memory slots not put back', str(nx.slots)))
        if nx.nr[7] & 3 != was:
            f.append(('speed not restored', nx.nr[7] & 3, was))
        self.depth = max(self.depth, depth)
        if depth > max(STACK_MAX, own):
            f.append(('stack deeper than allowed', depth))
        ro, rp = list(so.registers), list(sm.registers)
        diff = [i for i in CMP if ro[i] != rp[i]]
        if pc == COPY:
            v = np.frombuffer(bytes(flat), np.uint8)
            self.clean, last = scenery(v)
            if rp[20] << 8 | rp[21] == last + 8 & 0xFFFF:        # not-address: DE' = behind the last cell copied: the clean one
                diff = [i for i in diff if i not in (20, 21)]
        if diff:
            f.append(('registers differ', tuple(diff), [ro[i] for i in diff], [rp[i] for i in diff]))
        self.shot = np.frombuffer(bytes(so.memory), np.uint8)
        if pc == COPY:                          # on to behind the game's own 0xA9E7: then both tables are clean
            for s in (so, sm):
                if self.run(s, CLEANED) is None:
                    f.append(('the join behind 0xA9E7 not reached',))
        om, pm = np.frombuffer(bytes(so.memory), np.uint8), np.frombuffer(bytes(sm.memory), np.uint8)
        d = om != pm
        d[:BASE_AT] = False
        for a, _, new in self.patch.sites:
            d[a:a + len(new)] = False
        d[ro[12] - STACK_MAX:ro[12] ] = False    # below the game's SP: nothing lives there
        if pc == COPY:
            rows, at = _screen_rows(), S('local.view.black')
            s = np.stack([pm[a:a + 32] for a in rows])
            want = self.clean[:, :, :8].transpose(0, 2, 1).reshape(120, 32)
            if (s != want).any():
                f.append(('the screen is not the bare scenery', int((s != want).sum())))
            colours = 0x58A0                    # not-address: the view's colour cells
            if (pm[colours:colours + 480].reshape(15, 32) != self.clean[:, :, 8]).any():
                f.append(('the colour cells are not the scenery\'s',))
            for a in rows:
                d[a:a + 32] = False
            d[colours:colours + 480] = False
        for b in banks:
            if b != old.top and bytes(old.banks[b]) != bytes(nx.banks[b]):
                f.append(('bank differs', b))
        if old.top != nx.top:
            f.append(('another bank on top', old.top, nx.top))
        if d.any():
            q = np.nonzero(d)[0]
            f.append(('memory differs', len(q), ['%04X' % a for a in q[:6]]))
        return f


class Checker:
    """The verifier over any source of states: a recording or made-up ones."""

    def __init__(self, patch, collect=0, speed=0):
        import random
        self.pair, self.outline = Pair(patch, speed), patch.outline
        self.c, self.ex = collections.Counter(), collections.defaultdict(list)
        self.states, self.collect, self.frame = [], collect, 0
        self.rnd, self.want = random.Random(2), None

    def fail(self, k, info=()):
        self.c[k + '!'] += 1
        if len(self.ex[k]) < 6:
            self.ex[k].append((self.frame,) + tuple(info))

    def on_pc(self, pc, sim):
        b = sim.memory.banks
        flat = sim.memory
        top = flat[0x9D99] & 7                  # not-address: the game's own copy of the paging port
        ram = bytearray(b[5]) + b[2] + b[top]
        self.step(pc, list(sim.registers), ram, {n: b[n] for n in (0, 1, 3, 4, 6, 7)}, top, int(sim.registers[25] // T_LINE) - TOP)

    def step(self, pc, R, ram, banks, top, line, speed=None, ints=True, place=None):
        np = _np()
        c, p = self.c, self.pair
        c['copies' if pc == COPY else 'blackenings'] += 1
        v = np.frombuffer(bytes(BASE_AT) + bytes(ram), np.uint8)
        key = (pc, int(v[S('local.var.level')]), int(v[S('local.var.records') + 200] & 1), int(v[S('local.var.records') + 400] & 1))
        if self.collect and c['states', key] < self.collect:
            c['states', key] += 1
            self.states.append((pc, list(R), bytes(ram), {k: bytes(x) for k, x in banks.items()}, top, line))
        at = () if place else (self.rnd.randrange(60, 9000), self.rnd.randrange(9000, 16000)) if ints and pc == COPY else (self.rnd.randrange(400),) if ints else ()
        for why in p.event(pc, R, ram, banks, top, line, speed, at, place):
            self.fail(why[0], why[1:])
            if why[0].startswith('patched code'):
                return
        nx = p.nx
        for k in [k for k in nx.c if k.endswith('!')]:
            self.fail(k[:-1], (nx.c.pop(k),))
        have = layer(nx)
        if pc == BLACK:
            if have.any():
                self.fail('sprites on the blackened view')
            return
        want, ink, clear = wanted(v, self.outline)
        c['sprite dots compared'] += int((want != 0).sum())
        if (have != want).any():
            y, x = (int(a[0]) for a in np.nonzero(have != want))
            self.fail('the sprite layer is not the records\' figures', (int((have != want).sum()), 'first', x, y, int(have[y, x]), int(want[y, x])))
        n = sum(1 for a in nx.attrs if a[3] & 0x80)
        c['most sprites'] = max(c['most sprites'], n)
        shot = np.unpackbits(np.stack([p.shot[a:a + 32] for a in _screen_rows()]), axis=1).astype(bool)
        bare = np.unpackbits(p.clean[:, :, :8].transpose(0, 2, 1).reshape(120, 32), axis=1).astype(bool)
        z = slice(*VIEW)
        if (shot != (bare & ~clear[z] | ink[z])).any() and any(r & 4 for r in v[S('local.var.records'):][:420:20]):
            self.fail('the original\'s picture is not the model\'s', (int((shot != (bare & ~clear[z] | ink[z])).sum()),))
        # cells a figure stands in: build and original
        cell = lambda a: a.reshape(15, 8, 32, 8).any((1, 3))
        fig = cell(want[z] != 0)
        c['visible cells checked'] += int(fig.sum())
        c['visible cells with a figure, original'] += int((cell(shot != bare) & fig).sum())
        s = np.unpackbits(np.stack([np.frombuffer(bytes(p.sp_.memory[a:a + 32]), np.uint8) for a in _screen_rows()]), axis=1).astype(bool)
        c['visible cells with a figure'] += int((cell(s != bare) & fig).sum())
        for who, pic, k, level, q in figures_of(v):
            c['kind ' + KINDS[k]] += 1
            c['cut pictures'] += any(x[6] for x in q)
        flip, copied = p.lines['flip'], p.lines['copied']
        if not 160 <= flip % LINES <= 239:
            self.fail('the sprites change while the beam is in the view', (flip % LINES,))
        if copied - flip + flip % LINES > LINES + VIEW[0]:
            self.fail('the copy is not done when the beam comes back', (flip % LINES, copied - flip))
        c['slowest copy, lines'] = max(c['slowest copy, lines'], copied - flip)
        c['longest until the change, lines'] = max(c['longest until the change, lines'], int(flip - (line + LINES * T_LINE)))
        if not SPAN[0] <= p.took <= SPAN[1] + (25 if place else 0):      # an interrupt at the game's clock beside the hook's own work
            self.fail('the hook does not take the original\'s time', (round(p.took, 1),))
        c['T of the copies'] += p.t
        c['T of the copies, build'] += int(p.took * T_LINE)

    def result(self):
        self.c['frames'] = self.frame
        for k in [k for k in self.c if isinstance(k, tuple)]:
            del self.c[k]
        return self.c, {k: v for k, v in self.ex.items()}


def verify(patch, rzx_path, stop=None, collect=0, progress=None, **k):
    """Replay the original; see the head of this part. -> (Counter, examples[, states]); failures end in '!'."""
    from . import rzx as RZ
    chk = Checker(patch, collect, **k)

    def frame_end(sim):
        chk.frame += 1
        if progress and not chk.frame % 2000:       # not-address: frames between progress lines
            progress(chk.frame, chk.c)
    n, err = RZ.trace(rzx_path, PCS, chk.on_pc, stop=stop, on_frame_end=frame_end)
    chk.frame = n
    if err:
        chk.fail('replay stopped', (err,))
    c, ex = chk.result()
    return (c, ex, chk.states) if collect else (c, ex)


# ---- painting ------------------------------------------------------------------------------------------------------------

COLOURS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'docs', 'profiles', GAME + '_colours.json')
RECOLOUR = {'game': GAME, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'roles': dict(made='a picture is cut into tiles at its own place in the grid', kinds=KINDS, body=1, inside=2, outline=3),
            'note': 'figure parts only (the "figures" section): body, inside, outline of the 27 kinds, a palette row of 16 each'}
scenery_map = scenerypaint.ula_map      # the scenery's colours are the screen's cells


def _build_of(nex):
    """-> (the .nex's banks, tiles as part codes, the kind of each, the tiles as they are now); ValueError for another build."""
    from . import recolour as rc
    np = _np()
    b = rc.banks(nex)
    hook = b.get(HOOK_PAGE // 2)
    patch = Patch()
    if hook is None or hook[:len(patch.code)] != patch.code:
        raise ValueError('not this version\'s Barbarian II sprite build')
    _, tiles, kind = library(b)
    now = b''.join(b[LIB_PAGE // 2 + i] for i in range((lib_pages(tiles) + 1) // 2))
    code = np.frombuffer(tiles, np.uint8).reshape(-1, 128)
    return b, code, kind, np.frombuffer(now[:code.size], np.uint8).reshape(code.shape)


def dress_figures(nex, rules):
    """A paint file's "figures" section as data: the tiles with other palette entries for a kind's body, inside or outline."""
    from . import figpaint, recolour as rc
    np = _np()
    b, code, kind, now = _build_of(nex)
    out = now.copy()
    for k, name in enumerate(KINDS):
        rule = figpaint.rule_for(rules, name)
        mine = np.nonzero(kind == k)[0]
        for role, part in zip(ROLES, figpaint.PARTS):
            if part not in rule or not len(mine):
                continue
            c, o = code[mine], out[mine]
            o = np.where(c >> 4 == role, o & 0x0F | rule[part] << 4, o)
            out[mine] = np.where(c & 15 == role, o & 0xF0 | rule[part], o).astype(np.uint8)
    data, new, n = out.tobytes(), {}, hwaddr.BANK_SIZE
    for i in range((len(data) + n - 1) // n):
        part = data[i * n:(i + 1) * n]
        new[LIB_PAGE // 2 + i] = part + b[LIB_PAGE // 2 + i][len(part):]
    return rc.splice(nex, new)[0]


def recolour(nex, cmap):
    """Tiles are cut picture by picture: the map holds only the "figures" section (dress_figures)."""
    _build_of(nex)
    if cmap:
        raise ValueError('Barbarian II: only the "figures" section can be painted')
    return nex, {'banks changed': []}


def colour_identity(peek):
    """What a paint file's keys mean: the 27 kinds, in the game whose unpatched named code bytes these are."""
    d = hashlib.md5()
    for k in ('local.isr', 'local.copier', 'local.clean', 'local.compose'):
        d.update(bytes(peek(S(k) + i) for i in range(len(T.expected(k)))))
    return {'schema': 1, 'game': GAME, 'engine': GAME, 'keys': 'figure kind: body, inside, outline', 'inputs': d.hexdigest(),
            'geometry': None}


# ---- unit cases and broken builds ----------------------------------------------------------------------------------------

class Enough(Exception):
    pass


UNIT_EX = {}
AT_LINES = (-40, 0, 100, 159, 200, 234, 246)    # not-address: lines of the view's frame at which a copy begins


def put_figure(v, who, strips, column, row, turned, drop):
    """A figure's strips into the game's records, as the game writes them"""
    np = _np()
    x0, first = int(v[S('local.var.world')]), {'hero': HERO, 'foe': FOE, 'effect': EFFECT}[who][0]
    for r, o, w, g, rows in strips:
        x = column - o - w if turned else column + o
        far = x + x0 if not drop else x0 + (x & 255)            # drop: a byte's worth, the form the original leaves out
        rec = bytes((1 | turned << 1, 0, row + r, rows, w, far & 255, far >> 8 & 255, w, 0, 0, 0, 0, g & 255, g >> 8, 0, 0, 0, 0, 0, 0))
        v[S('local.var.records') + 20 * (first + r):][:20] = np.frombuffer(rec, np.uint8)


def unit_tests(patch, states, enough=None):
    """Every picture of the man, the princess and the four levels' creatures and effects, both ways round, at the middle and over every
    edge of the view, with strips the original drops, two interrupts each, seven lines to begin at; an interrupt at every instruction
    of the way in and out; each collected state at four
    speeds and at every line. -> Counter, failures end in '!'."""
    chk = Checker(patch)
    try:
        _unit_cases(chk, states, enough)
    except Enough:
        chk.c['cut short: enough failures'] += 1
    UNIT_EX.clear()
    UNIT_EX.update(chk.ex)
    return chk.result()[0]


def _unit_cases(chk, states, enough):
    np = _np()

    def run(*a, **k):
        chk.c['cases'] += 1
        chk.step(*a, **k)
        if enough and sum(n for key, n in chk.c.items() if isinstance(key, str) and key.endswith('!')) >= enough:
            raise Enough
    for i, (pc, R, ram, banks, top, line) in enumerate(states):
        for speed in range(4):
            run(pc, R, ram, banks, top, AT_LINES[(i + speed) % len(AT_LINES)], speed=speed)
    chk.pair.nx.nr[7] = 0
    y = chk.pair.patch.syms                     # an interrupt at every instruction of the way in and out
    ways = [y['e_view'] + i for i in (0, 1, 2, 5, 8, 12)] + [y['x_view'] + i for i in (0, 1, 4, 7, 8, 12, 16)] + [y['h_view'], y['h_view'] + 3]
    for pc, R, ram, banks, top, line in [s for s in states if s[0] == COPY][-1:]:
        for at in ways:
            run(pc, R, ram, banks, top, 0, place=at)
    copies = [s for s in states if s[0] == COPY]
    if not copies:
        return
    pc, R, ram0, banks, _, _ = copies[0]
    owners, n = list(OWNERS), 0
    for level, bank in LEVEL_BANK.items():
        for princess in (0, 1):
            v = flat_of(patch_banks(chk), level, princess)
            base = np.frombuffer(bytes(BASE_AT) + bytes(ram0), np.uint8).copy()
            for a, size in ((S('local.table.heropics'), 0x2167), (S('local.herolevel.dots'), 0x2C8), (TOP_AT, hwaddr.BANK_SIZE)):     # not-address: bytes
                base[a:a + size] = v[a:a + size]
            base[0x9D99] = 0x10 | bank          # not-address: the paging port's copy
            for i in range(21):
                base[S('local.var.records') + 20 * i] = 0
            pics = [p for p in range(HERO_PICS) if level == 1 or 51 <= p]
            pics += [p for p in range(FOE_PICS - len(pics))]    # as many as the creatures need
            for j, p in enumerate(pics):
                for turned in (0, 1):
                    n += 1
                    m = base.copy()
                    m[S('local.var.hero')], m[S('local.var.foe')] = p, j % FOE_PICS
                    o = owners[n % len(owners)]
                    m[S('local.var.owner')], m[S('local.var.owner') + 1] = o & 255, o >> 8
                    m[S('local.var.world')] = (0, 40, 255)[n % 3]
                    put_figure(m, 'hero', strips_of(v, 'hero', p), (14, 3, 29, 1)[n % 4], (4, 5)[n % 2], turned, n % 8 == 3)
                    put_figure(m, 'foe', strips_of(v, 'foe', j % FOE_PICS), (16, 28, 2, 9, 30)[n % 5], 4, turned ^ (n >> 1 & 1), n % 15 == 7)
                    put_figure(m, 'effect', strips_of(v, 'effect', 1 + n % EFFECTS), (n * 5) % 33 - 1, 3 + n % 13, n >> 2 & 1, n % 11 == 0)
                    run(pc, R, bytes(m[BASE_AT:]), banks, bank, AT_LINES[n % len(AT_LINES)])


def patch_banks(chk):
    return chk.pair.patch.original


NEGATIVES = (       # rule -> {label or (label, offset): bytes} written over the hooks
    ('the interrupt handler takes the hook\'s page away', {'isr_out': b'\0' * 4}),
    ('the interrupt handler takes the library\'s page away', {'i_slot0': b'\0' * 4}),
    ('the figures left in the view\'s table', {'neg_clean': b'\0' * 3}),
    ('the change before the beam has left the view', {'neg_beam': b'\0\0'}),
    ('the copier\'s time not waited out', {'neg_time': b'\0\0'}),
    ('patterns sent into the half on show', {('neg_half', 1): b'\0'}),
    ('the man\'s pictures for the princess', {('neg_her', 1): b'\xff'}),
    ('old sprites left on show', {'neg_off': b'\xaf\0\0'}),
    ('no picture turned', {'neg_turn': b'\0\0'}),
    ('strips shown that the original drops', {'neg_cut': b'\0' * 3}),
    ('a severed head not in its owner\'s colour', {'neg_owner': b'\0' * 3}),
    ('a line too low', {('neg_y', 1): b'\x39'}),
    ('the colour of the figure before', {'neg_kind': b'\0'}),
    ('sprites stay on the blackened view', {('e_black', 3): b'\x01'}),
    ('the memory slot not put back', {('x_view', 15): bytes((HOOK_PAGE,))}),
)


def negative_patches():
    return [(name, Patch(poke=rule)) for name, rule in NEGATIVES]


# ---- auto ----------------------------------------------------------------------------------------------------------------

VIS_METHOD = ('at every copy, the colour cells of the view a figure stands in, build and original: cells whose dots differ from the '
              'clean scenery show the figure in the cell\'s own colour')
NEG_WINDOW = 1500               # frames: the replay that gives the states and that a broken build must fail in when no unit case catches it


def applied(patch, z80):
    from . import z80tonex as zt
    patch.apply(zt.Z80Snapshot(z80))
    return patch


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : %s (hero, creatures and effects -> sprites over the game\'s own clean scenery)' % GAME)
    ok, files = build(z80, out, name, say)
    say('Colours   : %s; lines, outlines and shadows black' % ', '.join('%s %d' % (k, v) for k, v in COLOURS_OF.items()))
    with open(files['sprites'], 'rb') as f, open(files['nooutline'], 'rb') as g:
        same = dress_figures(f.read(), {'*': {'outline': 0}}) == g.read()
    ok = ok and same
    say('Outline   : taken off the finished build as paint, no assembling: %s' % ('the same file' if same else 'ANOTHER FILE'))
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        json.dump({'default': os.path.basename(files['sprites']), 'plain': os.path.basename(files['plain'])}, f, indent=1)
    patch, plainer = applied(Patch(), z80), applied(Patch(outline=False), z80)
    outcomes = {}
    quick = getattr(a, 'quick', None)
    for r in list(a.rzx or []):
        c, ex = verify(patch, r, stop=quick)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        ok = ok and not fails and c['copies'] > 0
        say('Verify    : %s  %d frames; %d views, %d blackenings compared (registers, memory, screen, sprite layer, time, two interrupts '
            'in each); %d sprite dots; most sprites %d -> %s' % (os.path.basename(str(r)), c['frames'], c['copies'], c['blackenings'],
                                                                c['sprite dots compared'], c['most sprites'], 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:200]))
        say('            copies: %.4f of the original\'s time without its memory waits; slowest copy of the scenery %d lines; %d pictures with '
            'dropped strips; figures %s' % (c['T of the copies, build'] / max(1, c['T of the copies']), c['slowest copy, lines'],
                                            c['cut pictures'], ', '.join('%s %d' % (k, c['kind ' + k]) for k in KINDS)))
        vis = [c['visible cells ' + k] for k in ('checked', 'with a figure', 'with a figure, original')]
        vc = visiblecheck.report(runchecks.RUN, VIS_METHOD, *vis)
        ok = ok and vc.get('status') != 'fail'
        say('Visible   : cells a figure stands in %d; with the figure in the cell\'s colour %d; original %d' % tuple(vis))
        states = verify(patch, r, stop=NEG_WINDOW, collect=3)[2]
        for label, p in (('outlines', patch), ('no outlines', plainer)):
            u = unit_tests(p, states)
            uf = {k: v for k, v in u.items() if k.endswith('!')}
            ok = ok and not uf and u['cases'] > 0
            say('Unit      : %s: %d cases (every picture of man, princess and four levels, both ways, at every edge; collected states x 4 '
                'speeds) -> %s' % (label, u['cases'], 'PASS' if not uf else 'FAIL %s' % uf))
            for k, v in list(UNIT_EX.items())[:6] if uf else ():
                say('            %s: %s' % (k, str(v)[:200]))
        for n, p in negative_patches():
            applied(p, z80)
            u = unit_tests(p, states, enough=3)
            k = sum(v for kk, v in u.items() if kk.endswith('!'))
            outcomes[n] = outcomes.get(n) or bool(k)
            say('Negative  : %s: %d failures -> %s' % (n, k, 'caught' if k else 'MISSED'))
    if a.rzx:
        runchecks.negatives(runchecks.RUN, outcomes)
    else:
        say('Verify    : no recording: build only (a rebuild; the verify recipe replays the recording)')
    ok = ok and all(outcomes.values())
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
