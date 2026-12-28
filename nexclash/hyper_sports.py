"""Hyper Sports (Imagine, 1985, 48K) - engine 'hyper_sports': every moving figure of the six events as hardware sprites from
ready-made pictures; scenery, HUD and text stay on the ULA. Facts and decisions: games/hyper_sports.md; hooks:
asm/hyper_sports_hooks.asm; sites: docs/sites/hyper_sports.json.

Each figure is drawn from one place in the game (SITES): the hook there shows the picture of the graphic the game is about to draw
and goes on to the game's own draw, so memory, registers and R stay the original's. The pictures are cut from the game's own
graphics when the .nex is built: the drawing (body), the gaps it closes (inside), a 1-pixel outline up, down, left and right; open
gaps are see-through. The weightlifter is 13 parts at their own places, as the game puts him together. Every figure has one
palette of 16 (KINDS): colours are data of the .nex, never read from the screen.
"""
import collections
import hashlib
import json
import os

from . import enginekit, figoutline, hooklib, hwaddr, runchecks, scenerypaint, sitetable, tailplace, visiblecheck

GAME = 'hyper_sports'
T = sitetable.load(GAME)
S = T.site
RAM = hwaddr.BANK_SIZE
ROM_ORG = 0x2E00                # not-address: the hooks' start in the alt ROM image (ROM code the game never runs or reads)
ROM_FF = 0x386E                 # not-address: the 48K ROM's 0xFF span starts here
ALT_PAGE = 24                   # not-address: Next page of alt ROM image 1 (0x2000-0x3FFF)
TAB_PAGE, PART_PAGE, LIB_PAGE = 40, 41, 42      # not-address: Next pages: tables, the weightlifter's parts, all other pictures
INTERIORS = ()                  # every hook replaces whole instructions
PAGE, PAT = 0x2000, 128         # not-address: bytes of a page, of a pattern
BODY, INSIDE, OUTLINE = 1, 2, 3
CMP = hooklib.CMP_R             # every register, R included (the game runs LD A,R: the hooks keep R), not T, MEMPTR
RSP, RPC, RT = 12, 24, 25       # not-address: simulator register indexes
DEAD = 64                       # not-address: stack bytes below SP the hooks and the draws use
BLACK, BLUE, RED, GREEN, CYAN, YELLOW, WHITE, GREY = 0x00, 0x03, 0xE0, 0x1C, 0x1F, 0xFC, 0xFF, 0xB6     # not-address: RGB332, the game's bright inks
# kind: body, inside, outline colour; an outline by default (games/hyper_sports.md "Colours")
KINDS = {'swimmer': (WHITE, CYAN, BLUE, False), 'sight': (RED, RED, BLACK, False), 'clay': (BLACK, GREEN, WHITE, False),
         'duck': (BLACK, GREEN, WHITE, False), 'athlete': (WHITE, BLACK, BLACK, True), 'horse': (CYAN, RED, BLACK, False),
         'board': (WHITE, BLUE, BLACK, False), 'judge': (WHITE, BLACK, BLACK, True), 'measurer': (WHITE, BLACK, BLACK, True),
         'target': (WHITE, BLACK, BLACK, False), 'arrow': (BLACK, BLACK, WHITE, True), 'jumper': (WHITE, BLACK, BLACK, True),
         'lifter': (WHITE, BLACK, BLACK, True), 'house': (GREY, GREY, BLACK, False)}
FREE = (0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0xE3, 0xFC, 0x1F, 0x1C, 0xE0)     # not-address: entries 4-15, for painting
ORDER = list(KINDS)
# slots: (kind, first sprite, most sprites, first pattern); events never overlap, so sprites and patterns are shared between them
SLOTS = ([('swimmer', 6 * i, 6, 12 * i) for i in range(4)]
         + [('clay', i, 1, 2 * i) for i in range(4)] + [('duck', 4, 4, 8), ('sight', 8, 4, 16), ('sight', 12, 4, 24)]
         + [('board', 0, 4, 0), ('horse', 4, 12, 8), ('athlete', 16, 12, 32), ('judge', 0, 9, 0), ('measurer', 9, 6, 18),
            ('athlete', 16, 12, 32), ('target', 0, 3, 0), ('arrow', 3, 2, 6), ('jumper', 116, 6, 116), ('house', 16, 4, 32), ('house', 20, 4, 40)])
S_SKEET, S_BOARD, S_HORSE, S_VAULT, S_JUDGE, S_CRAWL, S_JUMP, S_TARG, S_ARROW, S_WALK, S_HOUSE = 4, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20
SKEET_IX = (0x30, 0x3D, 0x4A, 0x57, 0x14, 0x22, 0x29)       # not-address: the skeet objects' IX (0xFF00 +), in slot order
SK_PAGE = S('local.lift.records') & 0xFF00             # not-address: a mask; the page of the skeet objects
NPART, PARTS = 17, 13
LIFT_X, LIFT_Y = 96, 72         # not-address: the weightlifter's buffer on the screen
# hook, bytes patched, kind of draw; the site's name
SITES = {'local.call.swim': ('h_swim', 3), 'local.call.arrow': ('h_arrow', 3), 'local.call.erase_arrow': ('h_arrow_e', 3),
         'local.call.target': ('h_targ', 3), 'local.call.erase_target': ('h_targ_e', 3), 'local.call.walker': ('h_walk', 3),
         'local.call.jump': ('h_jump', 3), 'local.call.vault': ('h_vault', 3), 'local.call.horse': ('h_horse', 3),
         'local.call.board': ('h_board', 3), 'local.call.second_horse': ('h_horse2', 3), 'local.call.judge': ('h_judge', 3),
         'local.call.crawl': ('h_crawl', 3), 'local.skeet.done': ('h_skeet', 4), 'local.attr.shown': ('h_new', 4),
         'local.lift.copy': ('h_lift', 3), 'local.call.landed': ('h_stand', 3), 'local.call.ready': ('h_stand', 3),
         'local.call.setup': ('h_setup', 3), 'local.call.clear_all': ('h_clear', 3), 'local.call.clear_vault': ('h_box', 3),
         'local.call.clear_jump': ('h_box', 3), 'local.call.clear_archery': ('h_wipe', 3), 'local.call.clear_skeet': ('h_box', 3),
         'local.call.gone_vault': ('h_gone_v', 3), 'local.call.gone_jump': ('h_gone_j', 3)}
GONE = {'local.call.gone_vault': (S_VAULT, 'local.jp.wipe'), 'local.call.gone_jump': (S_JUMP, 'local.jp.wipe')}     # slot, routine
CLEARS = ('local.call.clear_all', 'local.call.clear_vault', 'local.call.clear_jump', 'local.call.clear_skeet', 'local.call.clear_archery')
AT = {S(n): n for n in SITES}
SHOW = S('local.attr.show')
INTER = {a + k: a for a, n in AT.items() for k in range(1, SITES[n][1])}


def load_profile():
    return enginekit.load_profile(GAME)


def is_hyper_sports(snap):
    """The unpatched game's bytes at every named site (machine included), in a SkoolKit snapshot or a z80tonex one."""
    if getattr(snap, 'machine', None) is None and hasattr(snap, 'banks'):
        if getattr(snap, 'is128', False):
            return False
        from types import SimpleNamespace
        snap = SimpleNamespace(machine='48K', memory=bytes(RAM) + bytes(snap.banks[5]) + bytes(snap.banks[2]) + bytes(snap.banks[0]))
    return T.accepts(snap)


# ---- the pictures --------------------------------------------------------------------------------------------------------------

def _word(get, a):
    return get(a) | get(a + 1) << 8


def dots(get, at, w, rows):
    """The ink pixels of a graphic: {(x, y)}."""
    return frozenset((8 * c + k, r) for r in range(rows) for c in range(w) for k in range(8) if get((at + r * w + c) & 0xFFFF) & 0x80 >> k)


def house(i):
    """A trap house of the skeet range (0 left, 1 right), 24 x 16, line 120: the clays start behind it. The game prints it in white
    cells whose ink is their paper; here it stands in front of the clays."""
    px = {(x, y) for y in range(16) for x in range(max(0, 19 - 4 * y), 24)}             # not-address: its sloping roof
    return frozenset(px if i == 0 else {(23 - x, y) for x, y in px})


def closed(ink):
    """The gaps an outline drawing closes: pixels that cannot reach the outside up, down, left or right."""
    if not ink:
        return frozenset()
    x0, x1 = min(x for x, _ in ink) - 1, max(x for x, _ in ink) + 1
    y0, y1 = min(y for _, y in ink) - 1, max(y for _, y in ink) + 1
    seen, todo = {(x0, y0)}, [(x0, y0)]
    while todo:
        x, y = todo.pop()
        for q in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
            if x0 <= q[0] <= x1 and y0 <= q[1] <= y1 and q not in seen and q not in ink:
                seen.add(q)
                todo.append(q)
    return frozenset((x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1) if (x, y) not in seen and (x, y) not in ink)


def figure(kind, ink, mask=None):
    """{(x, y): palette entry} of a picture. The sights are hollow squares the sky shows through (the original XORs them).
    mask (the weightlifter's parts): what the game clears under the part, inside where the drawing and its outline are not."""
    gaps = frozenset() if kind == 'sight' else closed(ink)
    px = {p: INSIDE for p in gaps}
    px.update((p, BODY) for p in ink)
    edge = figoutline.outline(px)
    for p in (mask or ()):
        if p not in px and p not in edge:
            px[p] = INSIDE
    if KINDS[kind][3]:
        px.update((p, OUTLINE) for p in edge if p not in px)
    return px


def _shifts(at, w, rows, n):
    return [(at + i * w * rows, w, rows) for i in range(n)]


def catalogue(get):
    """-> [(list name, kind, [(graphic, bytes a row, rows)])] in picture-number order: every graphic of the game's own tables."""
    swim = S('local.swim.table')
    rec = [(_word(get, swim + 4 * i), get(swim + 4 * i + 2), get(swim + 4 * i + 3)) for i in range(30) if not 3 <= i <= 6]
    g = [_word(get, S('local.sight.gfx') + 2 * i) for i in range(11)]
    pair = lambda a, n: [_word(get, a + 2 * i) for i in range(n)]     # noqa: E731
    run, vault, tumble = S('local.gfx.run'), S('local.gfx.vault'), S('local.gfx.tumble')
    ath = [(a, 4, 40) for a in pair(run, 10)] + [(a, 6, 40) for a in pair(S('local.gfx.hop'), 4)]
    for i in range(10):                                 # the vault's frames: address, rows + 128 for 4 bytes a row
        n = get(vault + 4 * i + 2)
        ath.append((_word(get, vault + 4 * i), 4 if n & 0x80 else 6, n & 0x7F))
    ath += [(a, 4, 32) for a in pair(tumble, 8)]
    ath += [(S('local.gfx.step'), 4, 44), (S('local.gfx.leap'), 4, 48), (S('local.gfx.land'), 4, 32), (S('local.gfx.fall'), 6, 30)]
    ath += [(S('local.gfx.ready'), 3, 40), (S('local.gfx.landed'), 3, 40)]
    tgt = S('local.target.graphic')
    return [('SWIM', 'swimmer', rec),
            ('SK', 'clay', [q for i in (1, 2, 3) for q in _shifts(g[i], 2, 8, 4)]),
            ('SK', 'duck', _shifts(g[4], 3, 16, 4)),
            ('SK', 'sight', [(a, 2, 16) for a in (g[0], *g[5:9], g[10])]),
            ('ATH', 'athlete', ath),
            ('HORSE', 'horse', [(a, 6, 32) for a in pair(S('local.gfx.horse'), 4)]),
            ('BOARD', 'board', [(a, 6, 12) for a in pair(S('local.gfx.board'), 4)]),
            ('JUDGE', 'judge', [(a, 4, 40) for a in pair(S('local.gfx.judge'), 4)]),
            ('CRAWL', 'measurer', [(a, 5, 24) for a in pair(S('local.gfx.measure'), 4)]),
            ('ARROW', 'arrow', [(S('local.gfx.arrow') + 48 * i, 3, 8) for i in range(2)]),       # not-address: two graphics 48 apart
            ('WALK', 'jumper', [(S('local.gfx.jumper') + 120 * i, 3, 40) for i in range(2)]),
            ('HOUSE', 'house', [(0, 3, 16), (1, 3, 16)]),
            ('TARG', 'target', [(tgt, 2, 40 - i) for i in range(40)]),
            ('TOP', 'target', [(tgt + 2 * i, 2, 40 - i) for i in range(1, 40)])]


LISTS = ('SK', 'ATH', 'HORSE', 'BOARD', 'JUDGE', 'CRAWL', 'ARROW', 'WALK')      # the order of the hooks' pointers (TP)


def part(get, i):
    """Part i of the weightlifter: (ink, mask) pixels."""
    r = S('local.lift.parts') + 8 * i
    ink, mask, w, rows = _word(get, r), _word(get, r + 2), get(r + 4), get(r + 5)
    clear = dots(get, mask, w, rows)
    ink = dots(get, ink, w, rows)
    return ink, frozenset((x, y) for x in range(8 * w) for y in range(rows) if (x, y) not in clear)


def cover(ink):
    """The 16 x 16 tiles that hold a figure and one pixel round it: [(x, y)]."""
    if not ink:
        return []
    room = set(ink) | closed(ink)
    room |= figoutline.outline(room)
    x0, y0 = min(x for x, _ in room), min(y for _, y in room)
    return sorted({(x0 + (x - x0) // 16 * 16, y0 + (y - y0) // 16 * 16) for x, y in room}, key=lambda p: (p[1], p[0]))


def tile(px, x0, y0):
    dot = lambda x, y: px.get((x0 + x, y0 + y), 0)     # noqa: E731
    return bytes(dot(x, y) << 4 | dot(x + 1, y) for y in range(16) for x in range(0, 16, 2))


class Art:
    """Every picture as tiles, and the hooks' table page."""

    def __init__(self, get, cmap=None):
        self.at, self.pages, self.num, self.pics = {}, {}, {}, []
        tab, cmap = bytearray(PAGE), dict(cmap or {})
        for i, (kind, first, most, pat) in enumerate(SLOTS):
            tab[8 * i:8 * i + 8] = bytes((first, most, pat, ORDER.index(kind) << 4, 0xFF, 0, 0, 0))
        page, used = LIB_PAGE, 0
        self.pages[PART_PAGE], self.pages[page] = bytearray(PAGE), bytearray(PAGE)
        most = {k: min(m for q, _f, m, _p in SLOTS if q == k) for k in KINDS if k != 'lifter'}
        recs, lists = [], collections.OrderedDict()

        def painted(name, kind, ink, mask=None):
            px = figure(kind, ink, mask)
            for (n, x, y), v in cmap.items():
                if n == name:
                    if (x, y) not in px:
                        raise ValueError('colour map: %s has no pixel %d,%d' % (name, x, y))
                    px[(x, y)] = v
            return px
        for lst, kind, entries in catalogue(get):
            for a, w, rows in entries:
                ink = dots(get, a, w, rows) if a > 1 else house(a)
                where = cover(ink)
                n = len(self.pics)
                name = '%s:%d' % (kind, sum(1 for k in self.at if k.split(':')[0] == kind))
                if len(where) > most[kind]:
                    raise ValueError('%s needs %d sprites' % (name, len(where)))
                if used + len(where) * PAT > PAGE:
                    page, used = page + 1, 0
                    self.pages[page] = bytearray(PAGE)
                px = painted(name, kind, ink)
                for i, (x, y) in enumerate(where):
                    self.pages[page][used + i * PAT:used + (i + 1) * PAT] = tile(px, x, y)
                first = ((page - PART_PAGE) * PAGE + used) // PAT
                if where:
                    self.at[name] = ('at', [(x, y, first + i) for i, (x, y) in enumerate(where)])
                recs.append(bytes((len(where), page, used & 0xFF, used >> 8)) + b''.join(bytes((x & 0xFF, y & 0xFF)) for x, y in where))
                self.pics.append((name, kind, a, w, rows))
                lists.setdefault(lst, []).append((n, a))
                used += len(where) * PAT
        self.tiles_of = max(len(r) for r in recs)
        pos = 0x300 + 16 * NPART                        # not-address: behind the parts' records
        for i, lst in enumerate(LISTS):
            tab[0xC0 + 2 * i:0xC2 + 2 * i] = pos.to_bytes(2, 'little')          # not-address: TP of the hooks
            body = bytes((lists[lst][0][0],)) + b''.join(a.to_bytes(2, 'little') for _n, a in lists[lst]) + b'\0\0'
            tab[pos:pos + len(body)] = body
            pos += len(body)
        tab[0xD0], tab[0xD1] = lists['TARG'][0][0], lists['TOP'][0][0] - 1       # not-address: C_TARG, C_TOP
        for n, r in enumerate(recs):
            tab[0x100 + n], tab[0x200 + n] = pos & 0xFF, pos >> 8        # not-address: T_PICL of the hooks
            tab[pos:pos + len(r)] = r
            pos += len(r)
        if pos > PAGE or len(recs) > 255:
            raise ValueError('the table page is full')
        tab[0xD6] = lists['HOUSE'][0][0]                # not-address: C_HOUSE of the hooks
        n = 0
        for i in range(NPART):
            ink, mask = part(get, i)
            where, px = cover(ink), painted('lifter:%d' % i, 'lifter', ink, mask)
            for k, (x, y) in enumerate(where):
                self.pages[PART_PAGE][(n + k) * PAT:(n + k + 1) * PAT] = tile(px, x, y)
            r = bytes((len(where), n)) + b''.join(bytes((x & 0xFF, y & 0xFF)) for x, y in where)
            tab[0x300 + 16 * i:0x300 + 16 * i + len(r)] = r             # not-address: T_PART of the hooks
            self.at['lifter:%d' % i] = ('at', [(x, y, n + k) for k, (x, y) in enumerate(where)])
            n += len(where)
        self.parts = n
        tab[0xD2:0xD6] = bytes((0, 0, n, ORDER.index('lifter') << 4))    # not-address: C_LIFT of the hooks
        if n > 64:                                      # not-address: patterns of a page
            raise ValueError('the weightlifter needs %d patterns' % n)
        self.table = bytes(tab)


def palette():
    """16 entries a kind: transparent, body, inside, outline, then the game's other colours for painting."""
    out = b''.join(bytes((0, *KINDS[k][:3], *FREE)) for k in ORDER)
    return out.ljust(256, b'\0')


class Patch:
    name = 'Hyper Sports figures -> hardware sprites from ready-made pictures (alt ROM hooks; all six events)'
    uses_printer_buffer = False
    keep_printer_buffer = True          # the game's stack and data in 0x5B00-0x5BFF (lowest SP 0x5BA5)
    hook_page_data = b''
    setup_call = 0xD000                 # not-address: the loader stub's own setup origin, outside game memory

    def __init__(self, prof=None, cmap=None, poke=None, look=None):
        """poke: {label or (label, offset): bytes} for a broken build; look(art): spoil the pictures."""
        from .build import rom48
        self.prof, self.cmap, self.look = prof or load_profile(), cmap, look
        h = self.prof['hooks']
        self.syms = y = {k: int(v, 16) for k, v in h['syms'].items()}
        code, setup = bytearray.fromhex(h['rom']), bytearray.fromhex(h['setup'])
        for k, v in {'colours': palette(), **(poke or {})}.items():
            at = y[k] if isinstance(k, str) else y[k[0]] + k[1]
            b, org = (setup, self.setup_call) if at >= self.setup_call else (code, ROM_ORG)
            b[at - org:at - org + len(v)] = v
        self.rom_code, self.stub_extra, self.tail_addr = bytes(code), bytes(setup), None
        self.regblock = ROM_ORG + len(self.rom_code)
        if self.regblock + 20 > 0x3D00:                 # not-address: the ROM's character set
            raise ValueError('ROM hooks too long')
        self.slot1, self.altrom = (ALT_PAGE, self.regblock), (ROM_ORG, self.regblock + 20)
        rom = rom48()
        if any(b != 0xFF for b in rom[ROM_FF:self.regblock + 20]):     # below ROM_FF: the whole-recording scan
            raise ValueError('alt ROM hook range is not free ($FF) in the 48K ROM')
        page = bytearray(rom[0x2000:RAM])
        page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(self.rom_code)] = self.rom_code
        self.page = bytes(page)
        self.sites = []
        for n, (sym, size) in SITES.items():
            old = T.expected(n)[:size]
            op = b'\xCD' if old[0] == 0xCD else b'\xC3'
            self.sites.append((S(n), old, (op + y[sym].to_bytes(2, 'little')).ljust(size, b'\0')))
        self.extra_banks, self.art, self.pages = {}, None, {}

    def set_art(self, get):
        self.art = art = Art(get, self.cmap)
        if self.look:
            self.look(art)
        self.pages = {TAB_PAGE: art.table, **{p: bytes(b) for p, b in art.pages.items()}}

    def apply(self, snap):
        if not is_hyper_sports(snap):
            raise ValueError('Not the supported Hyper Sports snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        self.set_art(lambda a: ram[a - RAM])
        for a, old, new in self.sites:
            cur = bytes(ram[a - RAM:a - RAM + len(old)])
            if cur != old:
                raise ValueError('unexpected code at %04X (%s, expected %s)' % (a, cur.hex(), old.hex()))
        for a, old, new in self.sites:
            ram[a - RAM:a - RAM + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:RAM]), bytes(ram[RAM:2 * RAM]), bytes(ram[2 * RAM:])
        self.info = tailplace.place(self, snap, keep_printer_buffer=True)
        self.extra_banks = {ALT_PAGE // 2: self.page + bytes(PAGE)}
        for p in range(TAB_PAGE, max(self.pages) + 1, 2):
            self.extra_banks[p // 2] = self.pages[p] + self.pages.get(p + 1, bytes(PAGE))


# ---- painting (docs/COLOURS.md, docs/ENGINE_CONTRACT.md) ----------------------------------------------------------------------

COLOURS = 'docs/profiles/hyper_sports_colours.json'     # a painted colour map; none yet: the colours of KINDS
BANKS = tuple(range(TAB_PAGE // 2, TAB_PAGE // 2 + 6))  # not-address: 16K banks, pages 40-51: the tables' page first
RECOLOUR = {'game': GAME, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'roles': dict(banks=BANKS, at=PAGE, body=BODY, inside=INSIDE, outline=OUTLINE),
            'note': 'key = KIND:picture:x,y in dots of the graphic as the game stores it; one value 1-15'}
scenery_map = scenerypaint.ula_map


def map_key(k):
    kind, n, at = k.split(':')
    x, y = at.split(',')
    return '%s:%s' % (kind, n), int(x), int(y)


def colour_map():
    from . import coloursheet, recolour as rc
    p = rc.build_colours_path(COLOURS)
    p = p if os.path.isabs(p) else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), p)
    return {map_key(k) if isinstance(k, str) else k: v for k, v in coloursheet.load(p).items()}


def colour_identity(peek):
    """The colour map's keys and the game bytes they follow."""
    got = [(k, sorted(dots(peek, a, w, r) if a > 1 else house(a))) for _l, k, e in catalogue(peek) for a, w, r in e] + [
        tuple(map(sorted, part(peek, i))) for i in range(NPART)]
    return {'schema': 1, 'game': GAME, 'engine': GAME, 'keys': 'hyper_sports-1: KIND:picture:x,y',
            'inputs': hashlib.md5(repr(got).encode()).hexdigest(), 'geometry': None}


def _build_of(nex, cmap=None):
    from .recolour import banks
    have = banks(nex)
    ram, p = have[5] + have[2] + have[0], Patch(cmap=cmap)
    if have.get(ALT_PAGE // 2, b'')[:PAGE] != p.page:
        raise ValueError('not a Hyper Sports sprite build of this version')
    p.set_art(lambda a: ram[a - RAM])
    return p


def recolour(nex, cmap):
    """This engine's sprite .nex + a colour map -> (new .nex, info): the tiles made again; anything else is refused."""
    from .recolour import splice
    p = _build_of(nex, {map_key(k) if isinstance(k, str) else k: v for k, v in cmap.items()})
    out, changed = splice(nex, {b: p.pages.get(2 * b, bytes(PAGE)) + p.pages.get(2 * b + 1, bytes(PAGE)) for b in BANKS})
    return out, {'banks changed': changed, 'map entries': len(cmap)}


def paint_figures(nex):
    """The pictures of a build as their tiles (figpaint): KIND:picture."""
    return _build_of(nex).art.at


def build(z80, out, name, say=print):
    from . import z80tonex as zt
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    boots = lambda nex, p: tailplace.boot_check(nex, z80, p) + tailplace.boot_check(nex, z80, p, nexload=True)
    plain = os.path.join(out, name + '.nex')
    pp = tailplace.PlainAltrom(keep_printer_buffer=True)
    zt.convert(z80, plain, None, True, quiet=True, patch=pp, keep_printer_buffer=True)
    bad = boots(plain, pp)
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    patch = Patch(cmap=colour_map())
    spr = os.path.join(out, name + '_sprites.nex')
    zt.convert(z80, spr, None, True, quiet=True, patch=patch, keep_printer_buffer=True)
    bad2 = boots(spr, patch)
    say(tailplace.line(patch.info))
    say('Sprites   : %s  %s  boot %s' % (os.path.basename(spr), md5(spr), 'OK' if not bad2 else 'MISMATCH %s' % str(bad2[:3])[:200]))
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        json.dump(dict(default=os.path.basename(spr), plain=os.path.basename(plain), colours={}, toggles={}, other=[]),
                  f, indent=1)
    return not bad and not bad2, patch


# ---- the build's Next side, as the verifier models it --------------------------------------------------------------------------

SCREEN_X, SCREEN_Y = range(256), range(192)
_SEEN = {}


def _pattern(data):
    """The pixels of a 16 x 16 4-bit pattern: [(x, y, entry)]."""
    if data not in _SEEN:
        _SEEN[data] = [(2 * k + h, j, v) for j in range(16) for k in range(8) for h in (0, 1)
                       for v in [data[j * 8 + k] >> 4 if not h else data[j * 8 + k] & 15] if v]
    return _SEEN[data]


class NextState:
    """Sprites, patterns, NextRegs and the engine's pages between two hooks; real time by the CPU speed."""

    def __init__(self, patch, speed=0):
        self.nr = {hwaddr.NR_TURBO: speed, 0x50: 0xFF, 0x15: 1}  # not-address: NextReg numbers
        self.attr = [[0] * 5 for _ in range(128)]
        self.pat = bytearray(128 * PAT)
        self.patp = self.sel = self.at = self.byte = 0
        self.pages = dict(patch.pages)
        self.pages[TAB_PAGE] = bytearray(self.pages[TAB_PAGE])
        self.ports, self.sim, self.real, self.last, self.faults = [], None, 0.0, 0, collections.Counter()

    def copy(self):
        n = object.__new__(NextState)
        n.__dict__.update(self.__dict__)
        n.nr, n.attr, n.pat, n.pages = dict(self.nr), [list(a) for a in self.attr], bytearray(self.pat), dict(self.pages)
        n.pages[TAB_PAGE], n.ports, n.faults = bytearray(self.pages[TAB_PAGE]), [], collections.Counter()
        return n

    def clock(self):
        """Real time up to now, in 3.5 MHz T."""
        t = self.sim.registers[RT] if self.sim else 0
        self.real += (t - self.last) / (1, 2, 4, 8)[self.nr[hwaddr.NR_TURBO] & 3]
        self.last = t
        return self.real

    def nextreg(self, reg, val):
        if reg == hwaddr.NR_TURBO:
            self.clock()
        self.nr[reg] = val

    def read_port(self, regs, port):
        if port == hwaddr.PORT_NEXT_REG_DATA:
            return self.nr.get(self.sel, 0)
        return self.sel if port == hwaddr.PORT_NEXT_REG_SELECT else 0xFF

    def write_port(self, regs, port, value, *x):
        if port & 0xFF == 0x5B:                         # not-address: sprite patterns
            n = self.patp // PAT
            if any(a[3] & 0x80 and ((a[3] & 63) << 1 | a[4] >> 6 & 1) == n for a in self.attr):
                self.faults['upload into a shown pattern'] += 1
            self.pat[self.patp] = value
            self.patp = (self.patp + 1) % len(self.pat)
        elif port & 0xFF == 0x57:                       # not-address: sprite attributes
            self.attr[self.at][self.byte] = value
            self.byte += 1
            if self.byte == 5 or self.byte == 4 and not value & 0x40:
                self.at, self.byte = (self.at + 1) & 127, 0
        elif port == hwaddr.PORT_SPRITE_SLOT:
            self.patp, self.at, self.byte = (value & 0x3F) * 256 + (value & 0x80), value & 127, 0
        elif port == hwaddr.PORT_NEXT_REG_SELECT:
            self.sel = value
        else:
            self.ports.append((port & 0xFF, value))

    def layer(self):
        """The sprite layer on the 256 x 192 screen: {(x, y): (palette, entry)}, a higher sprite in front."""
        out = {}
        for a0, a1, a2, a3, a4 in self.attr if self.nr[0x15] & 1 else ():       # not-address: NextReg number
            if a3 & 0x80:
                if a3 & 0x40 == 0 or a4 & 0x80 == 0:
                    out[('not 4-bit', a0)] = (0, 0)
                    continue
                x, y, b = a0 + (a2 & 1) * 256 - 32, a1 - 32, ((a3 & 63) << 1 | a4 >> 6 & 1) * PAT
                pal = a2 >> 4
                out.update(((x + i, y + j), (pal, v)) for i, j, v in _pattern(bytes(self.pat[b:b + PAT]))
                           if x + i in SCREEN_X and y + j in SCREEN_Y)
        return out


class Model:
    """The figures that must be on show: slot -> (kind, x, y, ink, mask), from the game's own registers and graphics."""

    def __init__(self):
        self.figs, self.dark = {}, 0          # dark 1: sprites off until the new screen; 2: on again for the first sights

    def copy(self):
        m = Model()
        m.figs, m.dark = dict(self.figs), self.dark
        return m

    def expected(self):
        out = {}
        for s in sorted(self.figs) if self.dark != 1 else ():
            for kind, x0, y0, ink, mask in self.figs[s]:
                pal = ORDER.index(kind)
                out.update(((x0 + x, y0 + y), (pal, v)) for (x, y), v in _figure(kind, ink, mask).items()
                           if x0 + x in SCREEN_X and y0 + y in SCREEN_Y)
        return out

    def ink(self, s):
        return {(x0 + x, y0 + y) for _k, x0, y0, ink, _m in self.figs.get(s, ()) for x, y in ink
                if x0 + x in SCREEN_X and y0 + y in SCREEN_Y}

    def step(self, name, get, R):
        """The figure a site draws (or takes away) -> its slot or None."""
        A, B, C, D, E, HL = R[0], R[2], R[3], R[4], R[5], R[6] << 8 | R[7]
        at = lambda a: ((a & 31) << 3, (a >> 8 & 7) | (a >> 2 & 0x38) | (a >> 5 & 0xC0))     # noqa: E731
        if name in GONE:
            self.figs.pop(GONE[name][0], None)
            return None
        clears, dark, name = name in CLEARS, name != 'local.call.clear_archery', name.split('.', 1)[1]
        figs, draw = self.figs, lambda g, w, r: dots(get, g, w, r)     # noqa: E731
        if clears or name == 'attr.shown':
            if clears or not self.dark:
                figs.clear()
            self.dark = int(clears and dark)                 # what is drawn now shows with the new screen's colours
            return None
        if name == 'lift.copy':
            figs[len(SLOTS)] = lifter(get)
            return len(SLOTS)
        if name == 'skeet.done':
            ix = R[8] << 8 | R[9]
            if ix >> 8 != 0xFF or ix & 0xFF not in SKEET_IX:
                return None
            s = S_SKEET + SKEET_IX.index(ix & 0xFF)
            figs.pop(s, None)
            if self.dark:
                self.dark = 2
            else:
                figs.update({S_HOUSE + i: [('house', 232 * i, 120, house(i), None)] for i in (0, 1)})
            if get(ix + 2) & 0x20:
                return None
            x, y = at(_word(get, S('local.skeet.screen') + 1))
            i, sh = get(ix + 3), get(ix) & 7
            w, r = (3, 16) if i == 4 else (2, 8) if i in (1, 2, 3) else (2, 16)
            g = _word(get, S('local.skeet.graphic') + 1)
            kind = 'duck' if i == 4 else 'clay' if i in (1, 2, 3) else 'sight'
            figs[s] = [(kind, x, y, draw(g, w, r), None)]
            return s if sh >= 0 else None
        name = name.split('.', 1)[1]
        if name == 'swim':
            if D not in (64, 96, 128, 160) or 3 <= A <= 6:              # not-address: the lanes' lines
                return None
            r = S('local.swim.table') + 4 * A
            figs[(D - 64) // 32] = [('swimmer', E & 0xF8, D, draw(_word(get, r), get(r + 2), get(r + 3)), None)]
            return (D - 64) // 32
        if name == 'setup':
            if A != 4 or HL != S('local.setup.table'):                  # not-address: the standing athlete's number
                return None
            figs[S_JUMP] = [('athlete', E & 0xF8, D, draw(S('local.gfx.ready'), 3, 40), None)]
            return S_JUMP
        if name in ('ready', 'landed'):
            figs[S_VAULT] = [('athlete', E & 0xF8, D, draw(HL, C, B), None)]
            return S_VAULT
        if name.startswith('erase_'):
            figs.pop(S_ARROW if name == 'erase_arrow' else S_TARG, None)
            return None
        if name in ('arrow', 'target', 'walker', 'crawl'):
            s, kind = {'arrow': (S_ARROW, 'arrow'), 'target': (S_TARG, 'target'), 'walker': (S_WALK, 'jumper'), 'crawl': (S_CRAWL, 'measurer')}[name]
            w, r = (C, B) if name == 'crawl' else (B, C)
            figs[s] = [(kind, E & 0xF8, D, draw(HL, w, r), None)]
            return s
        if name in ('second_horse', 'judge'):
            s, kind, w, r = (S_HORSE, 'horse', 6, 32) if name == 'second_horse' else (S_JUDGE, 'judge', 4, 40)
            g = _word(get, S('local.%s.copy' % name) + 1)
            x, y = at(HL)
            if x == 0:
                g, x = g - (w - A), 8 * (A - w)
            ink = draw(g, w, r)
            figs[s] = [(kind, x, y, ink, None)]
            if A == 1 and not any(x + i >= 0 for i, _j in ink):         # its last column is empty: gone
                del figs[s]
            return s
        s, kind = {'jump': (S_JUMP, 'athlete'), 'vault': (S_VAULT, 'athlete'), 'horse': (S_HORSE, 'horse'), 'board': (S_BOARD, 'board')}[name]
        x, y = at(D << 8 | E)
        if name in ('horse', 'board') and y < (132 if name == 'horse' else 152):        # not-address: their lines
            x, y = x - 256, y + 8                       # not-address: leaving on the left: the game's row starts at the right edge
        figs[s] = [(kind, x, y, draw(HL, 4 if R[hooklib.R] & 0x80 else 6, B), None)]
        return s


_FIGS = {}


def _figure(kind, ink, mask):
    k = (kind, ink, mask)
    if k not in _FIGS:
        _FIGS[k] = figure(kind, ink, mask)
    return _FIGS[k]


_PART = {}


def lifter(get):
    """The parts of the weightlifter as the game's records place them."""
    out, r = [], S('local.lift.records')
    for i in range(PARTS):
        x, y, n = get(r + 3 * i), get(r + 3 * i + 1), get(r + 3 * i + 2) >> 3
        if y < 96 and n < NPART:
            if n not in _PART:
                _PART[n] = part(get, n)
            out.append(('lifter', LIFT_X + x, LIFT_Y + y, *_PART[n]))
    return out


class _Ov:
    """64K view of the live memory; writes stay in ov."""

    def __init__(self, get):
        self.get, self.ov, self.romw = get, {}, 0

    def __getitem__(self, a):
        v = self.ov.get(a)
        return self.get(a) if v is None else v

    def __setitem__(self, a, v):
        if a >= RAM:
            self.ov[a] = v
        else:
            self.romw += 1

    def __len__(self):
        return 65536


class _OvP(_Ov):
    """The build: slot 0's page, the alt ROM below 0x4000, the sites patched."""

    def __init__(self, get, alt, psite, ns):
        _Ov.__init__(self, get)
        self.alt, self.psite, self.ns, self.romw = alt, psite, ns, 0

    def __getitem__(self, a):
        if a < PAGE:
            p = self.ns.nr.get(0x50, 0xFF)              # not-address: NextReg number
            return self.alt[a] if p == 0xFF else self.ns.pages[p][a]
        if a < RAM:
            return self.alt[a]
        v = self.ov.get(a)
        if v is None:
            v = self.psite.get(a)
        return self.get(a) if v is None else v

    def __setitem__(self, a, v):
        if a >= RAM:
            self.ov[a] = v
        elif a < PAGE and self.ns.nr.get(0x50, 0xFF) == TAB_PAGE:       # not-address: NextReg number
            if self.ns.pages[TAB_PAGE][a] != v:
                self.ns.pages[TAB_PAGE][a] = v
        else:
            self.romw += 1


def _alt(patch):
    from .build import rom48
    alt = bytearray(rom48())
    alt[PAGE:RAM] = patch.page
    return alt


def _rw():
    from .sk import _rw_simulator
    return _rw_simulator()


def _run(sim, stop, limit=3000000):
    """Run to stop = (pc, sp)."""
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    pc, sp = stop
    n = 0
    while R[RPC] != pc or R[RSP] != sp:
        ops[mem[R[RPC]]]()
        n += 1
        if n > limit:
            return False
    return True


def _lit(get, x, y):
    if not (0 <= x < 256 and 0 <= y < 192):
        return False
    a = hwaddr.SCREEN | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | x >> 3
    return bool(get(a) & (0x80 >> (x & 7)))


def _lit(get, x, y):
    a = hwaddr.SCREEN | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | x >> 3
    return bool(get(a) & (0x80 >> (x & 7)))


def _seen(get, x, y):
    """Lit on the ULA in an ink that shows on its paper."""
    a = get(hwaddr.ATTR + (y >> 3) * 32 + (x >> 3))
    return _lit(get, x, y) and a & 7 != a >> 3 & 7


class _Ports:
    def __init__(self, ports):
        self.ports = ports

    def read_port(self, regs, port):
        return 0xFF

    def write_port(self, regs, port, value, *x):
        self.ports.append((port & 0xFF, value))


def event(patch, pc, get, R, ns, model, alt, psite):
    """Both machines from the same state to the end of the site's draw; then the sprite layer against the figures the game's own
    registers and graphics name. -> (failures, (T original, T build), (cells, cells uncovered, cells lit))."""
    from .simpool import machine
    from .z80n import install
    Sim, name, fl, ports = _rw(), AT[pc], [], []
    stop = ((pc + 3) & 0xFFFF, R[RSP])
    if get(pc) != 0xCD:
        stop = (get(R[RSP]) | get((R[RSP] + 1) & 0xFFFF) << 8, (R[RSP] + 2) & 0xFFFF)
    if name in CLEARS[:-1]:                             # up to the game's own routine, which may wait for a frame
        stop = (S('local.jp.wipe') if name != 'local.call.clear_all' else S('local.box.wipe'), (R[RSP] - 2 * (get(pc) == 0xCD)) & 0xFFFF)
    if name in GONE:
        stop = S(GONE[name][1]), (R[RSP] - 2) & 0xFFFF
    o, p = _Ov(get), _OvP(get, alt, psite, ns)
    so = machine(Sim, o, list(R), 'o')
    so.set_tracer(_Ports(ports))
    if not _run(so, stop):
        fl.append('original did not reach the resume point')
    sp = machine(Sim, p, list(R), 'p')
    install(sp, ns.nextreg)
    sp.set_tracer(ns)
    ns.sim, ns.last, ns.real = sp, sp.registers[RT], 0.0
    speed, sel, t0 = ns.nr[hwaddr.NR_TURBO], ns.sel, so.registers[RT]
    try:
        reached = _run(sp, stop)
    except Exception as x:                              # a broken hook running away (a planted fault)
        return ['hook crashed: %s' % str(x)[:80]], (0, 0), (0, 0, 0)
    if not reached:
        return fl + ['hook did not reach the resume point'], (0, 0), (0, 0, 0)
    times = (so.registers[RT] - R[RT], ns.clock())
    for i in CMP:
        if so.registers[i] != sp.registers[i]:
            fl.append('register %d: original %02X, patched %02X%s' % (i, so.registers[i], sp.registers[i], '' if i != hooklib.R else ': add %s' % (
                hooklib.r_check(so.registers[i], sp.registers[i]),)))
    if p.romw != o.romw:                                # the game's own writes there change nothing
        fl.append('hook wrote the ROM')
    if ns.nr[hwaddr.NR_TURBO] != speed:
        fl.append('speed not restored: entered at %d, left at %d' % (speed, ns.nr[hwaddr.NR_TURBO]))
    if ns.nr[0x50] != 0xFF:                             # not-address: NextReg number
        fl.append('slot 0 not back on the ROM')
    if name == 'local.call.walker' and ns.sel != sel:
        fl.append('the interrupt hook changed the selected NextReg')
    fl += list(ns.faults)
    ns.faults.clear()
    if ports != ns.ports:
        fl.append('port writes differ %s %s' % (ports[:3], ns.ports[:3]))
    del ns.ports[:]
    top = sp.registers[RSP]
    for a in set(o.ov) | set(p.ov):
        if top - 128 <= a < top:                        # below SP at the resume point: dead stack (both machines' calls)
            if a not in o.ov and top - a > DEAD:
                fl.append('stack used %d bytes below SP' % (top - a))
        elif o.ov.get(a, get(a)) != p.ov.get(a, get(a)):
            fl.append('memory %04X: original %02X, patched %02X (SP %04X)' % (a, o.ov.get(a, get(a)), p.ov.get(a, get(a)), top))
            break
    slot = model.step(name, get, R)
    lay, exp = ns.layer(), model.expected()
    if lay != exp:
        fl.append('sprite layer differs from the figures (%d extra, %d missing, %d other)' % (
            sum(1 for k in lay if k not in exp), sum(1 for k in exp if k not in lay), sum(1 for k in exp if k in lay and lay[k] != exp[k])))
    after, cells, uncov, lit = lambda a: o.ov.get(a, get(a)), set(), set(), set()
    for q in (model.ink(slot) if slot is not None else ()):
        cl = (q[0] >> 3, q[1] >> 3)
        cells.add(cl)
        if _lit(after, *q):
            lit.add(cl)
            if q not in lay and _seen(after, *q):
                uncov.add(cl)
    return fl, times, (len(cells), len(uncov), len(lit))


PERSON = (S_VAULT, S_JUMP, S_WALK)                      # the athlete: the game never draws him twice


def screen_of(get):
    return bytes(get(a) for a in range(hwaddr.SCREEN, hwaddr.ATTR))


def _bit(scr, x, y):
    return scr[(y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | x >> 3] >> (7 - (x & 7)) & 1


def range_clean(get, model):
    """The skeet range without its objects: the game draws them by XOR, so the objects on show taken off again."""
    scr = bytearray(screen_of(get))
    for s in range(S_SKEET, S_BOARD):
        for x, y in model.ink(s):
            scr[(y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | x >> 3] ^= 0x80 >> (x & 7)
    return bytes(scr)


def amid(pc):
    """The interrupt fell into the copy of a new screen's colours or of the weightlifter, or into the blacking of a box: half of it is
    not there yet, or already gone."""
    return any(S(n) <= pc < S(n) + k for n, k in (('local.attr.show', 12), ('local.lift.copy', 0x3B), ('local.box.colour', 0x20), ('local.box.wipe', 0x24)))      # not-address: the routines' lengths


def stale(get, model, ns, clean=None):
    """Old copies: sprites where the original's screen shows no such figure -> [what]. Every kind: at least half of the ink must be on
    the screen in an ink that shows. Skeet objects: half of it must differ from the range without them (clean: range_clean at their
    first look); the weightlifter: his parts as they cover each other; a trap house: still printed. And the athlete's sprite groups
    that stand at once in the build: never two."""
    out = []
    if model.dark:
        return out
    shown = [s for s in PERSON if ns.pages[TAB_PAGE][8 * s + 6]]        # not-address: the slot's sprites on show
    if len(shown) > 1:
        out.append('the athlete twice: slots %s' % shown)
    for s in model.figs:
        if s == len(SLOTS):
            over = {}
            for _k, x0, y0, ink, mask in model.figs[s]:
                over.update({(x0 + x, y0 + y): 0 for x, y in mask})
                over.update({(x0 + x, y0 + y): 1 for x, y in ink})
            ink = [p for p, v in over.items() if v]
            n = sum(_seen(get, *q) for q in ink)
        else:
            ink = model.ink(s)
            if s >= S_HOUSE:
                n = sum(_lit(get, *q) for q in ink)
            elif S_SKEET <= s < S_BOARD:
                alone = [q for q in ink if not any(q in model.ink(t) for t in range(S_SKEET, S_BOARD) if t != s)] if clean else []
                ink, n = alone, sum(_lit(get, *q) != _bit(clean, *q) for q in alone)
            else:
                n = sum(_seen(get, *q) for q in ink)
        if 2 * n < len(ink):
            out.append('figure %d: %d of %d dots' % (s, n, len(ink)))
    return out


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """Replay the RZX on the original; at every site run the original's and the patched draw and compare registers (R included),
    memory, speed, ports and the sprite layer; at every frame's interrupt look for sprites the original does not show.
    -> (Counter, examples, states)."""
    from .simrun import play_rzx
    c, ex, states = collections.Counter(), collections.defaultdict(list), []
    psite = {a + k: v for a, _old, new in patch.sites for k, v in enumerate(new)}

    class H:
        sim, frame, prev, clean = None, 0, None, None

        def get(h, a):
            m = h.sim.memory
            return (m.m if hasattr(m, 'm') else m)[a & 0xFFFF]

        def on_sim(h, sim):
            h.sim = sim
            c['segments'] += 1
            if patch.art is None:
                patch.set_art(h.get)
            h.alt, h.ns, h.model = _alt(patch), NextState(patch), Model()

        def on_desync(h, *a):
            h.fail('replay desynchronised', a[:2])

        def fail(h, k, info=()):
            c[k + '!'] += 1
            if len(ex[k]) < 5:
                ex[k].append((h.frame, *info))

        def on_frame(h, n):
            h.frame = n
            c['frames'] += 1
            if progress and n % 1000 == 0:
                progress(n, c)

        def on_write(h, a, v, pc, mem):
            if a in psite:
                h.fail('game wrote a patch site', (a, pc))

        def before(h, pc):
            prev, h.prev = h.prev, pc
            if pc in INTER and prev not in (pc - 1, pc - 2, pc - 3):
                h.fail('jump into a patched instruction', (pc,))
            sp = h.sim.registers[RSP]
            if pc == S('local.im2.handler') and h.model.figs and not amid(_word(h.get, sp)):      # every frame
                c['screens looked at for old copies'] += 1
                skeet = any(S_SKEET <= s < S_BOARD for s in h.model.figs)
                if S_HOUSE not in h.model.figs:
                    h.clean = None
                elif h.clean is None and skeet and not h.model.dark:
                    h.clean = range_clean(h.get, h.model)
                for what in stale(h.get, h.model, h.ns, h.clean):
                    h.fail('an old copy of a figure', (what,))
            if pc not in AT:
                return
            name = AT[pc]
            c['at ' + name] += 1
            if collect and c['at ' + name] % 37 == 1 and sum(1 for s in states if s[0] == name) < collect:
                states.append((name, pc, list(h.sim.registers), bytes(h.get(a) for a in range(65536)), h.ns.copy(), h.model.copy()))
            fl, t, vc = event(patch, pc, h.get, h.sim.registers, h.ns, h.model, h.alt, psite)
            c['draws'] += 1
            c['T original'] += t[0]
            c['T build'] += t[1]
            c['T added ' + name] += t[1] - t[0]
            c['visible colour cells checked'] += vc[0]
            c['cells with a figure pixel not covered'] += vc[1]
            c['cells with the figure lit on the ULA (original)'] += vc[2]
            if vc[1]:
                h.fail('a figure shown without its sprite', (name,))
            for k in fl:
                h.fail('%s: %s' % (name, k))

    h = H()
    h.c = c                                              # hook_times reads the times here
    play_rzx(rzx_path, h, stop=stop)
    return c, ex, states


def hook_times(checker):
    """The draws' total 3.5 MHz T, hooks included: (the original's, the build's)."""
    c = checker if isinstance(checker, dict) else checker.c
    return c['T original'], c['T build']


# ---- unit cases and planted faults ---------------------------------------------------------------------------------------------

def cases(get):
    """Every picture of the game's tables at every place its hook meets: [(name, site, registers' changes, bytes to poke)], the
    figures no recording may reach included. The sites run in the order of a real event: a new screen first."""
    cat = collections.OrderedDict()
    for lst, kind, e in catalogue(get):
        cat.setdefault(lst, []).extend((kind, *q) for q in e)
    word = lambda a, v: {a: v & 0xFF, a + 1: v >> 8}     # noqa: E731
    scr = lambda x, y: hwaddr.SCREEN | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | x     # noqa: E731
    regs = lambda a=0, bc=0, de=0, hl=0, ix=0, r=0: {0: a, 2: bc >> 8, 3: bc & 255, 4: de >> 8, 5: de & 255, 6: hl >> 8, 7: hl & 255,     # noqa: E731
                                                     8: ix >> 8, 9: ix & 255, 15: r}
    out, new = [], ('new screen', 'local.attr.shown', regs(), {})
    out.append(new)
    for i in range(30):                                 # not-address: frames of the swimmers' table
        out.append(('swim %d' % i, 'local.call.swim', regs(i, 0, (64 + 32 * (i % 4)) << 8 | 96 + 8 * (i % 5), S('local.swim.table')), {}))
    out.append(new)
    num = {a: i for i, a in enumerate([_word(get, S('local.sight.gfx') + 2 * i) for i in range(11)])}
    for i, (kind, a, w, r) in enumerate(cat['SK']):
        n = max((v for g, v in num.items() if g <= a and kind != 'sight' and v in (1, 2, 3, 4)), default=num.get(a, 0), key=lambda v: _word(get, S('local.sight.gfx') + 2 * v))
        for ix in SKEET_IX[:4] if kind == 'clay' else SKEET_IX[4:5] if kind == 'duck' else SKEET_IX[5:]:
            for bit in (0, 0x20):
                poke = {SK_PAGE + ix: 0, SK_PAGE + ix + 2: bit, SK_PAGE + ix + 3: n, **word(S('local.skeet.graphic') + 1, a),
                        **word(S('local.skeet.screen') + 1, scr(3 + i, 75 + 2 * i))}
                out.append(('skeet %s %d object %02X%s' % (kind, i, ix, ' gone' if bit else ''), 'local.skeet.done', regs(ix=SK_PAGE + ix), poke))
    out.append(new)
    for site in ('vault', 'jump'):
        for i, (_k, a, w, r) in enumerate(cat['ATH'][:-2]):
            out.append(('%s %d' % (site, i), 'local.call.' + site, regs(0, r << 8, scr(6 + i % 11, 74 + i), a, r=0x80 if w == 4 else 0), {}))
            if i % 5 == 0:                              # the same picture at another place: nothing sent
                out.append(('%s %d again' % (site, i), 'local.call.' + site, regs(0, r << 8, scr(8, 90), a, r=0x80 if w == 4 else 0), {}))
        out.append(new)
        for i, (_k, a, w, r) in enumerate(cat['ATH'][-2:]):
            q = regs(4, r << 8 | w, 120 << 8 | 56 + 32 * i, a if site == 'vault' else S('local.setup.table'))
            out.append(('standing %s %d' % (site, i), 'local.call.' + ('setup' if site == 'jump' else ('ready', 'landed')[i]), q, {}))
            out.append(('clear before him', 'local.call.clear_jump', regs(), {}))
            out.append(('standing %s %d dark' % (site, i), *out[-2][1:]))
            out.append(('new screen with him', *new[1:]))
        out.append(new)
    for site, y, r in (('horse', 132, 32), ('board', 152, 12)):
        for i, (_k, a, _w, _r) in enumerate(cat[site.upper()]):
            for x, up in [(x, 0) for x in (0, 5, 14, 20, 26, 27, 29, 31)] + [(x, 8) for x in (27, 28, 29, 30, 31)]:
                out.append(('%s %d at %d%s' % (site, i, x, ' leaving' if up else ''), 'local.call.' + site, regs(0, r << 8, scr(x, y - up), a), {}))
    out.append(new)
    for site, lst, w, r, y in (('second_horse', 'HORSE', 6, 32, 132), ('judge', 'JUDGE', 4, 40, 112)):
        for i, (_k, a, _w, _r) in enumerate(cat[lst]):
            at = S('local.%s.copy' % site) + 1
            for n in range(w, 0, -1):                   # leaving on the left; coming in on the right
                out.append(('%s %d, %d columns' % (site, i, n), 'local.call.' + site, regs(n, r, 0, scr(0, y)), word(at, a + w - n)))
                out.append(('%s %d, %d columns on the right' % (site, i, n), 'local.call.' + site, regs(n, r, 0, scr(32 - n, y)), word(at, a)))
            out.append(('%s %d' % (site, i), 'local.call.' + site, regs(w, r, 0, scr(12, y)), word(at, a)))
        out.append(new)
    for i, (_k, a, w, r) in enumerate(cat['CRAWL']):
        out.append(('measurer %d' % i, 'local.call.crawl', regs(0, r << 8 | w, 136 << 8 | 40 + 40 * i, a), {}))
    out.append(new)
    for i, (_k, a, w, r) in enumerate(cat['TARG'] + cat['TOP']):
        d = 192 - r if i < 40 else 48
        out.append(('target %d' % i, 'local.call.target', regs(0, w << 8 | r, d << 8 | 232, a), {}))
        if i % 3 == 0:
            out.append(('target %d gone' % i, 'local.call.erase_target', regs(0, w << 8 | r, d << 8 | 232, a), {}))
    for i, (_k, a, w, r) in enumerate(cat['ARROW'] * 4):
        q = regs(0, w << 8 | r, 110 + 10 * i << 8 | 32 + 28 * i, a)
        out.append(('arrow %d' % i, 'local.call.arrow', q, {}))
        if i % 2:
            out.append(('arrow %d gone' % i, 'local.call.erase_arrow', q, {}))
    for i, (_k, a, w, r) in enumerate(cat['WALK'] * 4):
        out.append(('jumper %d' % i, 'local.call.walker', regs(0, w << 8 | r, 86 + 4 * i << 8 | 56 + 18 * i, a), {}))
    out.append(new)
    rec = S('local.lift.records')
    for i in range(NPART + 2):
        poke = {}
        for k in range(PARTS):
            poke.update({rec + 3 * k: (3 * k + i) % 40, rec + 3 * k + 1: 96 if k == 5 and i % 3 == 0 else (6 * k + i) % 79, rec + 3 * k + 2: 8 * ((k + i) % NPART)})
        out.append(('weightlifter %d' % i, 'local.lift.copy', regs(), poke))
    out.append(new)
    for site, who in (('gone_vault', 'vault'), ('gone_jump', 'jump')):
        out += [('%s 1 before he is wiped' % who, 'local.call.' + who, regs(0, 40 << 8, scr(8, 90), cat['ATH'][1][1], r=0x80), {}),
                ('wiped by ' + site, 'local.call.' + site, regs(), {}), new]
    for site in CLEARS:                                 # an athlete, then the clear that must take him away
        out += [('jump 0 before a clear', 'local.call.jump', regs(0, 40 << 8, scr(8, 90), cat['ATH'][0][1], r=0x80), {}),
                ('clear by ' + site, site, regs(), {})]
    return out


def unit_tests(patch, states=(), speeds=hooklib.CLOCKS, get=None, enough=None):
    """cases() as one run at each CPU speed, then the states of a replay again, and the interrupt hook over another hook's page.
    -> Counter, failures end in FAIL!"""
    c, alt = collections.Counter(), _alt(patch)
    psite = {a + k: v for a, _old, new in patch.sites for k, v in enumerate(new)}

    def note(name, fl):
        c[name.split(' ')[0] + ' cases'] += 1
        for f in fl[:1]:
            c['%s: %s FAIL!' % (name, f)] += 1
        return bool(fl) and enough is not None and sum(v for k, v in c.items() if k.endswith('FAIL!')) >= enough
    mem0 = bytes(get(a) for a in range(65536)) if get else states[0][3] if states else None
    if mem0 and patch.art is None:
        patch.set_art(mem0.__getitem__)
    ret = 0x7F00                                        # not-address: a return address nothing runs
    for n, speed in enumerate(speeds if mem0 else ()):
        ns, model = NextState(patch, speed), Model()
        ns.sel = 0x12                                   # not-address: a selection the interrupt hook must keep
        for name, site, regs, poke in cases(mem0.__getitem__):
            if n and site != 'local.attr.shown' and hash_of(name) % 7 != n:
                continue                                # every case at 3.5 MHz, each seventh at the other speeds
            mem, R = bytearray(mem0), [0] * 29          # not-address: the simulator's registers
            R[RSP], R[RPC], R[8], R[9], R[14] = 0x5BE0, S(site), 0xFE, 0x10, 0xFD       # not-address: values of SP, IX and I
            for k, v in regs.items():
                R[k] = v
            for a, v in {R[RSP]: ret & 0xFF, R[RSP] + 1: ret >> 8, **poke}.items():
                mem[a] = v
            if note(name, event(patch, S(site), mem.__getitem__, R, ns, model, alt, psite)[0]):
                return c
    for name, pc, R, mem, ns, model in states:
        for speed in speeds:
            q = ns.copy()
            q.nr[hwaddr.NR_TURBO] = speed
            if note('replayed ' + name, event(patch, pc, mem.__getitem__, list(R), q, model.copy(), alt, psite)[0]):
                return c
    return c


def hash_of(name):
    return hashlib.md5(name.encode()).digest()[0]


def _shift(art):
    for p in art.pages.values():
        p[:] = bytes(p[1:]) + b'\0'


NEGATIVES = (   # (name, arguments of the broken Patch): each must be caught by the unit cases
    ('R not kept at the interrupt hook\'s exit', dict(poke={'neg_r': b'\0\0'})),
    ('the arrow not shown', dict(poke={'neg_show': b'\0\0\0'})),
    ('the arrow\'s erase leaves it shown', dict(poke={'neg_hide': b'\0\0\0'})),
    ('the swimmers not shown', dict(poke={'neg_sw': b'\0\0\0'})),
    ('the skeet objects not shown', dict(poke={'neg_sk': b'\0\0\0'})),
    ('a skeet object gone but its sprite left', dict(poke={'neg_skh': b'\0\0\0'})),
    ('the vaulter not shown', dict(poke={'neg_at': b'\0\0\0'})),
    ('the board leaving on the left shown on the right', dict(poke={'neg_wr': b'\0'})),
    ('the judge left at the screen\'s edge', dict(poke={'neg_ju': b'\0\0\0'})),
    ('the sand measurer not shown', dict(poke={'neg_cr': b'\0\0\0'})),
    ('the jumping athlete not shown', dict(poke={'neg_wa': b'\0\0\0'})),
    ('a new screen leaves the sprites shown', dict(poke={'neg_ha': b'\0\0\0'})),
    ('the vaulter left behind the jumping athlete', dict(poke={'neg_go': b'\0\0\0'})),
    ('a cleared play area keeps its sprites', dict(poke={'neg_cl': b'\0\0\0'})),
    ('the standing athlete not shown', dict(poke={'neg_st': b'\0\0\0'})),
    ('a new screen stays without sprites', dict(poke={('neg_on', 3): b'\0'})),
    ('the trap houses not in front', dict(poke={'neg_ho': b'\0\0\0'})),
    ('the weightlifter not shown', dict(poke={'neg_lf': b'\0\0\0'})),
    ('new pictures not sent', dict(poke={'neg_up': b'\0\0\0'})),
    ('sprites one line off', dict(poke={'neg_y': b'\xC6\x21'})),
    ('pictures two dots off', dict(look=_shift)),
)


def negative_patches(patch=None):
    return [(n, Patch(**k)) for n, k in NEGATIVES]



def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : %s (swimmers, sights, clays, duck, athletes, horse, board, judge, measurer, target, arrow, weightlifter: ready-made pictures)' % GAME)
    ok, patch = build(z80, out, name, say)
    say('Colours   : one palette of 16 a kind of figure, fixed: %s' % ', '.join(ORDER))
    from . import z80tonex as zt
    snap = zt.load_snapshot(z80)
    ram = bytes(RAM) + bytes(snap.banks[5]) + bytes(snap.banks[2]) + bytes(snap.banks[0])
    if patch.art is None:
        patch.set_art(ram.__getitem__)
    rzx = list(a.rzx or [])
    if not rzx:
        say('Verify    : no recording: the unit cases only')
    states, fails = [], collections.Counter()
    for r in rzx:
        clean = Patch()
        clean.set_art(ram.__getitem__)
        c, ex, st = verify(clean, r, stop=getattr(a, 'quick', None), collect=3)
        states += st
        bad = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['visible colour cells checked']:
            bad['no figure shown: nothing verified!'] = 1
        fails.update(bad)
        say('Verify    : %s  %d frames, %d segments, %d draws (%s), %d screens looked at for old copies -> %s' % (
            os.path.basename(str(r)), c['frames'], c['segments'], c['draws'], ', '.join('%s %d' % (k[3:].split('.', 1)[1], v) for k, v in sorted(c.items()) if k.startswith('at ')),
            c['screens looked at for old copies'], 'IDENTICAL' if not bad else 'FAILED %s' % bad))
        say('Pace      : the draws with their hooks: %d T of the original, %d T of the build at 3.5 MHz; %.0f T a frame more' % (
            *hook_times(c), (c['T build'] - c['T original']) / max(1, c['frames'])))
        method = ('after every draw, the colour cells under the figure\'s own ink: lit on the ULA in the original, and lit with no opaque sprite '
                  'pixel over them in the build')
        say('Colours   : method: %s; %d cells checked, %d with a figure pixel not covered, %d lit in the original' % (
            method, c['visible colour cells checked'], c['cells with a figure pixel not covered'], c['cells with the figure lit on the ULA (original)']))
        visiblecheck.report(runchecks.RUN, method, c['visible colour cells checked'], c['cells with a figure pixel not covered'],
                            c['cells with the figure lit on the ULA (original)'])
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:220]))
    u = unit_tests(patch, states, get=ram.__getitem__)
    fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
    got = {n: any(k.endswith('FAIL!') for k in unit_tests(q, (), speeds=(0,), get=ram.__getitem__, enough=1)) for n, q in negative_patches()}
    runchecks.negatives(runchecks.RUN, got)
    missed = [k for k, v in got.items() if not v]
    if missed:
        fails['planted faults not caught: %s' % ', '.join(missed)] = len(missed)
    say('Unit      : %s; planted faults: %d of %d caught' % (
        ', '.join('%s %d' % (k, v) for k, v in sorted(u.items())), len(got) - len(missed), len(got)))
    ok = ok and not fails
    say('Result    : %s' % ('PASSED' if ok else 'FAILED %s' % dict(list(fails.items())[:4])))
    return ok
