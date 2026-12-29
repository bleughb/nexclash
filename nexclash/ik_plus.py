"""IK+ (System 3, 48K): the three fighters, the bonus round's balls and the shield as hardware sprites over the game's picture.
Facts and design: games/ik_plus.md; hooks: asm/ik_plus_hooks.asm; the game's places: docs/sites/ik_plus.json (no game address stands
in this module).

The game composes a picture in a back buffer and copies it to the screen. The build leaves out only the two stores that put a
fighter's dots into the buffer while he has a sprite; loops, reflections, balls, referee and texts run as before. Each draw is noted;
at the copy the patterns go into the half of the pattern memory that is not shown, the game's own copy runs at 28 MHz, the sprites'
attributes are written behind it and the rest of the original's time is waited. Every picture is ready-made in the .nex, cut from the
file's own bytes: line, skin, suit (two entries: the grey table's dot lit / unlit), the game's mask rim in the floor's colour, an
outline ring (see-through by default). One set serves the three fighters; the palette block gives the suit. The referee's and the
balloon's rectangles are cut out of a sprite under them.

Verify: the original and the patched code from the same recorded state at every patched place (registers with R, memory), and at
every copy the sprite layer over the screen the build leaves against the ORIGINAL's buffer, dot for dot.
"""
import collections
import hashlib
import json
import os

from . import enginekit, figoutline, hooklib, hwaddr, lookcheck, runchecks, scenerypaint, sitetable, spritecheck, tailplace, visiblecheck

GAME = 'ik_plus'
T = sitetable.load(GAME)
S = T.site

RAM = hwaddr.BANK_SIZE
PAGE = 0x2000                   # not-address: a Next memory page
ALT_PAGE = 24                   # not-address: Next page of alt ROM image 1
HOOK_PAGE, DESC_PAGE, PAT_PAGE = 26, 27, 28     # not-address: the asm's PG_HOOK, PG_DESC, PG_PAT
PAT = 128                       # not-address: bytes of a 16 x 16 pattern of 4 bits
DESCLEN = 64                    # not-address: bytes of a picture's list
HALF = 64                       # not-address: pattern places of one half
TOP, LINES, WIDE = 104, 88, 256     # not-address: the buffer's place on the screen
NPIC, BALLID, SHID = 70, 70, 102    # not-address: the asm's picture numbers
ROWS_BYTES = 32

BUFFER = S('local.buffer')
BUFFER_LEN = LINES * ROWS_BYTES
BUFFER_END = BUFFER + BUFFER_LEN
CLEAR, FIGHT, REF, BALL_E, BALL, SHIELD, COPY = (S('local.%s' % n) for n in (
    'clear.entry', 'fighter.call', 'referee.entry', 'ball.picture', 'ball.place', 'shield.entry', 'copy.entry'))
DRAW, COPY_BODY = S('local.fighter.draw'), S('local.copy.body')
STORE_P, STORE_M = S('local.store.plain'), S('local.store.mirrored')
TEXT = S('local.fighter.text')
NUMBER, MIRROR = S('local.fighter.number'), S('local.mirror')
CELLS, RECORDS, CELL_AT = S('local.pose.cells'), S('local.pose.records'), S('local.pose.address')
PAGES = {S('local.page.white'): 0, S('local.page.grey'): 1, S('local.page.black'): 2}
MASKPAGE, PHASES, BALL_DATA, SHIELD_DATA = S('local.page.mask'), S('local.phases'), S('local.ball.data'), S('local.shield.data')
REF_LAST = S('local.referee.last')
REF_FRAME, REF_COL, BAL_W, BAL_COL = (S('local.referee.frame'), S('local.referee.column'), S('local.balloon.width'),
                                      S('local.balloon.column'))
TAIL = S('local.boot.tail')
BALL_LOOP, SHIELD_DRAW = S('local.ball.loop'), S('local.shield.draw')

# the patched places: (place, the hooks' entry, its kind, CALL or JP)
HOOKS = ((CLEAR, 't_clear', 'picture starts', 0xCD), (FIGHT, 't_fight', 'fighter draws', 0xCD), (REF, 't_ref', 'referee draws', 0xCD),
         (BALL_E, 't_e', 'ball picture reads', 0xCD), (BALL, 't_ball', 'ball draws', 0xCD), (SHIELD, 't_shield', 'shield draws', 0xCD),
         (COPY, 't_copy', 'copies', 0xC3))
NAMES = {a: n for a, _e, n, _o in HOOKS}
CMP = hooklib.CMP_R             # all but T, MEMPTR; R too
INTERIORS = ()

LINE, SKIN, LIT, UNLIT, RIM, OUTLINE = 1, 2, 3, 4, 5, 6      # the patterns' entries
# cells the game changes in play: points and stars written into the first seven of 39, 43, 47; the stars of 40-42 taken out for the draw
# while the fighter's flag says so (the game's own ranges). Those poses keep their stores; the sprite holds the other cells and lies on
# the screen's figure.
CHANGING = {39: range(7), 43: range(7), 47: range(7), 40: (2, 3, 4, 7, 8, 9), 41: range(8), 42: range(11)}
KEPT = tuple(sorted(CHANGING))
NONE_POSES = (50, 51, 52, 63, 64)       # signs, not fighters: left to the screen
# enclosed places that are background, not skin, seen by eye: {pose: (row, column of one of its dots)}
OPEN_PLACES = {38: (63, 31),            # between the crooked arm and the knee
               56: (67, 33),            # the same
               67: (29, 11)}            # between the left arm and the leg (pose 68 has it open)
# the Next's colours
BLACK, FLOOR, WHITE, DKRED, DKBLUE = 0x00, 0xB6, 0xFF, 0xA0, 0x02       # not-address: colours
FREE = (0x14, 0x1C, 0x16, 0x1F, 0xE0, 0xE3, 0xFC, 0x03, 0x02)     # not-address: entries 7-15, free for painting
TEXT_NEW = b'\x06\x04\x05' + b'\x00\x06\x0a' + b'WHITE@RED@BLUE@'
COPY_T = 2440                   # not-address: the asm's c_copy, checked against it
MENU_SUITS = 'Original suits'
MENU_BLINK = 'Heads blink as before'
WHAT_BLINK = 'heads vanish for one picture when the referee changes, as in the original'
WHAT_SUITS = 'white, dotted and black suits and their names, as in the original'


def _np():
    import numpy
    return numpy


def load_profile():
    return enginekit.load_profile(GAME)


def is_ik_plus(snap):
    return T.accepts(snap)


# ---- the pictures ----------------------------------------------------------------------------------------------------------

def cells(get, pose):
    """-> [(row, column offset, cell number)] and the address of the first cell"""
    rec = [get(RECORDS + 12 * pose + i) for i in range(10)]
    a = get(CELLS + 2 * pose) | get(CELLS + 2 * pose + 1) << 8
    out, k = [], 0
    for row, q in enumerate(rec):
        for i in range(q & 15 if q else 0):
            out.append((row, (q >> 4) + i, k))
            k += 1
    return out, a


def table(get, page):
    np = _np()
    return np.array([get(page * 256 + i) for i in range(256)], np.uint8)


def composed(get, pose, page, skip=()):
    """The game's own composing of a fighter alone -> (lit dots, masked dots), 80 x 80, not mirrored"""
    np = _np()
    T_, M = table(get, page), table(get, MASKPAGE)
    ink, body = np.zeros((80, 80), bool), np.zeros((80, 80), bool)
    cs, a = cells(get, pose)
    for row, col, k in cs:
        if k in skip:
            continue
        b = np.array([get(a + 8 * k + i) for i in range(8)], np.uint8)
        c = T_[b]
        mk = M[(b | (b << 1) | (b >> 1)).astype(np.uint8)]
        ink[8 * row:8 * row + 8, 8 * col:8 * col + 8] = np.unpackbits(c[:, None], axis=1)
        body[8 * row:8 * row + 8, 8 * col:8 * col + 8] = np.unpackbits((~mk | c)[:, None], axis=1)
    return ink, body


def nb4(b):
    np = _np()
    e = np.zeros_like(b)
    e[1:] |= b[:-1]
    e[:-1] |= b[1:]
    e[:, 1:] |= b[:, :-1]
    e[:, :-1] |= b[:, 1:]
    return e


def components(a):
    """4-connected areas of a bool array -> lists of (y, x)"""
    seen, out = set(), []
    for y, x in zip(*a.nonzero()):
        if (y, x) in seen:
            continue
        stack, c = [(int(y), int(x))], []
        seen.add((y, x))
        while stack:
            p = stack.pop()
            c.append(p)
            for q in ((p[0] + 1, p[1]), (p[0] - 1, p[1]), (p[0], p[1] + 1), (p[0], p[1] - 1)):
                if 0 <= q[0] < a.shape[0] and 0 <= q[1] < a.shape[1] and a[q] and q not in seen:
                    seen.add(q)
                    stack.append(q)
        out.append(c)
    return out


def checkered(g):
    """the dots of every 3 x 3 square of g that is a checker board"""
    np = _np()
    c = np.zeros(g.shape, bool)
    for y in range(g.shape[0] - 2):
        for x in range(g.shape[1] - 2):
            w = g[y:y + 3, x:x + 3]
            if (w[1:] ^ w[:-1]).all() and (w[:, 1:] ^ w[:, :-1]).all():
                c[y:y + 3, x:x + 3] = True
    return c


def fighter_picture(get, pose):
    """-> (roles 82 x 82 with a dot's margin, for each suit the dots not compared 80 x 80) of one pose, or None"""
    np = _np()
    pw, pg, pb = (next(p for p, k in PAGES.items() if k == n) for n in (0, 1, 2))
    skip = CHANGING.get(pose, ())
    line, mask = composed(get, pose, pw, skip)
    fill, _m = composed(get, pose, pb, skip)
    grey, _m = composed(get, pose, pg, skip)
    suit = fill & ~line
    b, ln, su = np.pad(mask, 1), np.pad(line, 1), np.pad(suit, 1)
    for _ in range(2):
        b &= ~(nb4(~b) & ~ln)                   # the mask's rim off, lines kept
    b |= ln
    wall = b | su
    out = np.zeros_like(wall)
    out[0] = out[-1] = out[:, 0] = out[:, -1] = True
    out &= ~wall
    while True:
        n = (out | nb4(out)) & ~wall
        if (n == out).all():
            break
        out = n
    whole = (wall | ~out)[1:-1, 1:-1]           # with faces, hands and bellies the lines and the suit close in
    if pose in OPEN_PLACES:                     # ... but for the background places named above
        place = next(c for c in components(whole & ~line & ~mask) if OPEN_PLACES[pose] in c)
        for p in place:
            whole[p] = False
    if not whole.any():
        return None
    su = suit & ~line & whole
    ck = checkered(grey)
    keep = np.zeros_like(su)
    for c in components(su):
        if len(c) >= 12 or any(ck[p] for p in c):       # not-address: dots of a suit area
            for p in c:
                keep[p] = True
    W, R = np.pad(whole, 1), np.pad(mask, 1)
    role = np.zeros((82, 82), np.uint8)
    B = W | R                                   # the ring lies round the rim too: room for an outline on the finished file
    role[nb4(B) & ~B] = OUTLINE
    role[R & ~W] = RIM
    role[W] = SKIN
    K, G, L = np.pad(keep, 1), np.pad(grey, 1), np.pad(line, 1)
    role[K & G] = LIT
    role[K & ~G] = UNLIT
    role[L] = LINE
    loose = (su & ~keep) | (whole & ~mask)      # dropped specks (black in the original) and filled holes
    if skip:
        cs, _a = cells(get, pose)
        for row, col, k in cs:
            if k in skip:
                loose[8 * row:8 * row + 8, 8 * col:8 * col + 8] = True
    # red and blue suits keep the white table's fold lines where the grey and black tables light them
    speck = grey & ~line & ~fill & ~whole       # the grey table's own dots beyond the figure's outline: dropped specks too
    return role, [loose, loose | (line & ~grey) | speck, loose | (line & ~fill)]


def blit_picture(get, data, rows, width):
    """the masked blit of a ball or the shield -> roles with a dot's margin"""
    np = _np()
    M = table(get, MASKPAGE)
    d = np.array(data, np.uint8).reshape(rows, width)
    ink = np.pad(np.unpackbits(d, axis=1).astype(bool), 1)
    body = np.pad(np.unpackbits((~M[d] | d).astype(np.uint8), axis=1).astype(bool), 1)
    role = np.zeros(ink.shape, np.uint8)
    role[nb4(body) & ~body] = OUTLINE
    role[body] = RIM
    role[ink] = LINE
    return role


def ball_bytes(get, e, phase):
    d = [get(BALL_DATA + e + i) for i in range(30)]
    off = get(PHASES + phase)
    if off < 30:                                # not-address: bytes of a ball
        d[off] = get(PHASES + 16 + phase)
    return d


def pictures(get):
    """{picture number: (name, roles with margin, loose or None, pose cell count)}"""
    out = {}
    for pose in range(NPIC):
        if pose in NONE_POSES:
            continue
        cs, a = cells(get, pose)
        if not cs or not S('local.pose.records') < a <= SHIELD_DATA - 8 * len(cs):
            continue
        f = fighter_picture(get, pose)
        if f:
            out[pose] = ('fighter:%d' % pose, f[0], f[1], len(cs))
    for e in (0, 30):
        for ph in range(16):
            out[BALLID + 16 * (e // 30) + ph] = ('ball:%d:%d' % (e, ph), blit_picture(get, ball_bytes(get, e, ph), 10, 3), None, 0)
    for n, (off, w) in enumerate(((0, 1), (21, 1), (42, 3))):
        out[SHID + n] = ('shield:%d' % off, blit_picture(get, [get(SHIELD_DATA + off + i) for i in range(21 * w)], 21, w), None, 0)
    return out


def look_pictures(snapshot):
    """For the look check: every fighter's pose as the game puts it together from cells, in each of its three suits -> [(name, ink, body, line, mask)],
    sets of pixels. Ink and mask: the game's; body: what the build's picture covers without its rim; line: the build's line dots."""
    from skoolkit.snapshot import Snapshot
    np, ram, out = _np(), Snapshot.get(snapshot).ram(-1), []
    get = lambda a: ram[a - 0x4000]       # noqa: E731
    dots = lambda m: frozenset((int(x), int(y)) for y, x in zip(*m.nonzero()))       # noqa: E731
    for pose, (name, role, _, _) in sorted(pictures(get).items()):
        if name.startswith('fighter'):
            body, line = dots((role != 0) & (role != OUTLINE)), dots(role == LINE)
            for page in PAGES:
                ink, mask = composed(get, pose, page, CHANGING.get(pose, ()))
                out.append((name, dots(np.pad(ink, 1)), body, line, dots(np.pad(mask, 1))))
    return out


def pieces(pic):
    """[(x, y)] of 16 x 16 sprites that hold every dot: strips from the top, each from its own left edge"""
    out, y = [], 0
    while pic[y:].any():
        y += int(pic[y:].any(1).argmax())
        cols = pic[y:y + 16].any(0).nonzero()[0]
        x = int(cols[0])
        while x <= cols[-1]:
            out.append((x, y))
            rest = cols[cols >= x + 16]
            if not len(rest):
                break
            x = int(rest[0])
        y += 16
    return out


class Art:
    """Every picture's patterns and list for the hooks"""

    def __init__(self, get, cmap=None, outline=False, lose=False):
        np = _np()
        self.patterns, self.at, self.boxes, self.roles, self.loose = [], {}, {}, {}, {}
        self.desc, self.has = bytearray(PAGE), bytearray(NPIC)
        self.most = 0
        for number, (name, role, loose, ncells) in sorted(pictures(get).items()):
            pic = role.copy()
            for (n, y, byte), v in (cmap or {}).items():
                if n == name:
                    for i in range(8):
                        if y < pic.shape[0] and 8 * byte + i < pic.shape[1] and pic[y, 8 * byte + i] and v[i]:
                            pic[y, 8 * byte + i] = v[i]
            if lose and number == (BALLID if lose == 'ball' else 0):     # a planted fault: one line dot of one picture left out
                y, x = next(zip(*(pic == LINE).nonzero()))
                pic[y, x] = SKIN
            spots = pieces(pic)
            big = np.pad(pic if outline else np.where(pic == OUTLINE, 0, pic), ((0, 16), (0, 16))).astype(np.uint8)
            entry = []                   # no pattern is shared: each sprite is painted with the outline round its own dots
            for x, y in spots:
                p = big[y:y + 16, x:x + 16]
                data = bytes((p[:, ::2] << 4 | p[:, 1::2]).ravel())
                entry.append((x - 1, y - 1, len(self.patterns)))
                self.patterns.append(data)
            if len(entry) > (DESCLEN - 1) // 4:
                raise ValueError('picture %s: %d sprites' % (name, len(entry)))
            d = bytearray([len(entry)])
            for x, y, n in entry:
                d += bytes([x & 255, y & 255]) + n.to_bytes(2, 'little')
            self.desc[number * DESCLEN:number * DESCLEN + len(d)] = d
            if number < NPIC:
                self.has[number] = ncells | (0x80 if number in KEPT else 0)
                self.most = max(self.most, len(entry))
                if ncells > 127:                # not-address: bit 7 is taken
                    raise ValueError('pose %d: %d cells' % (number, ncells))
            self.at[name] = ('at', [(x + 1, y + 1, n) for x, y, n in entry])
            self.boxes[name] = pic
            self.roles[number] = np.where(pic == OUTLINE, 0, pic).astype(np.uint8) if not outline else pic
            if loose is not None:
                self.loose[number] = loose
        self.count = len(self.at)
        if 3 * self.most > HALF:
            raise ValueError('three fighters do not fit a half: %d sprites each' % self.most)


def palette(original=False, outline=False):
    """256 entries: blocks 0-2 the fighters (white, red, blue suit), 3 balls and shield; the rest as block 3"""
    suits = ((FLOOR, FLOOR), (BLACK, FLOOR), (BLACK, BLACK)) if original else ((WHITE, WHITE), (DKRED, DKRED), (DKBLUE, DKBLUE))
    out = bytearray()
    for k in range(16):
        lit, unlit = suits[k] if k < 3 else (BLACK, BLACK)
        rim = BLACK if outline else FLOOR
        out += bytes((0, BLACK, FLOOR, lit, unlit, rim, BLACK)) + bytes(FREE)
    return bytes(out)


class Plain(tailplace.PlainAltrom):
    """the plain conversion with the Sinclair ROM the game reads (the noise sound, the interrupt's JR)"""

    def apply(self, snap):
        self.tail_addr = TAIL
        super().apply(snap)


class Patch:
    name = 'IK+ fighters, balls and shield -> hardware sprites (ready-made pictures; only the fighters\' two stores left out)'
    uses_printer_buffer = True
    keep_printer_buffer = True
    hook_page_data = b''
    tail_addr = S('local.boot.tail')
    setup_call = 0xD000                 # not-address: the loader stub's own setup origin, outside the game's memory

    def __init__(self, prof=None, cmap=None, poke=None, unhook=(), outline=False, original=False, blink=False, lose=False):
        """poke: {label or (label, offset): bytes} for a broken build; unhook: places left as the game's."""
        from .build import rom48
        self.prof, self.cmap, self.poke = prof or load_profile(), cmap, dict(poke or {})
        self.outline, self.original, self.unhook, self.blink = outline, original, unhook, blink
        self.lose = lose
        h = self.prof['hooks']
        self.syms = y = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code, self.code, self.setup = (bytes.fromhex(h[k]) for k in ('rom', 'code', 'setup'))
        self.stub_extra = self.setup
        regs = y['ROM_ORG'] + len(self.rom_code)
        self.slot1, self.altrom, self.sinclair_rom = (ALT_PAGE, regs), (y['ROM_ORG'], regs + 20), True
        rom = rom48()
        if any(b != 0xFF for b in rom[y['ROM_ORG']:regs + 20]):
            raise ValueError('the hooks\' range is not free (0xFF) in the 48K ROM')
        page = bytearray(rom[PAGE:RAM])
        page[y['ROM_ORG'] - PAGE:regs - PAGE] = self.rom_code
        self.page = bytes(page)
        self.sites = []
        for a, e, _n, op in HOOKS:
            if a in unhook:
                continue
            old = self._old(a)
            if a == FIGHT and old[0] != 0xCD:
                raise ValueError('the fighter drawer is not CALLed at %04X' % a)
            self.sites.append((a, old[:3], bytes([op]) + y[e].to_bytes(2, 'little')))
        if not original and TEXT not in unhook:
            self.sites.append((TEXT, self._old(TEXT)[:len(TEXT_NEW)], TEXT_NEW))
        self.extra_banks, self.pages, self.art = {ALT_PAGE // 2: self.page + bytes(PAGE)}, {}, None

    @staticmethod
    def _old(addr):
        d = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'docs', 'sites', GAME + '.json')
        with open(d, encoding='utf-8') as f:
            for s in json.load(f)['sites']:
                if 'addr' in s and int(s['addr'], 16) == addr:
                    return bytes.fromhex(s['bytes'])
        raise KeyError(addr)

    def set_art(self, ram):
        y = self.syms
        self.art = art = Art(lambda a: ram[a - RAM], self.cmap, self.outline, self.lose)
        page = bytearray(self.code)
        page[y['t_has']:y['t_has'] + NPIC] = art.has
        if int.from_bytes(page[y['c_copy']:y['c_copy'] + 2], 'little') != COPY_T:
            raise ValueError('the hooks\' copy time is not the engine\'s')
        page[y['v_blink']] = int(self.blink)
        for k, v in self.poke.items():
            at = y[k] if isinstance(k, str) else y[k[0]] + k[1]
            page[at:at + len(v)] = v
        if len(page) > PAGE:
            raise ValueError('the hooks do not fit: %d bytes' % len(page))
        self.pages = {HOOK_PAGE: bytes(page).ljust(PAGE, b'\0'), DESC_PAGE: bytes(art.desc)}
        data = b''.join(art.patterns)
        n = (len(data) + PAGE - 1) // PAGE
        for i in range(n):
            self.pages[PAT_PAGE + i] = data[PAGE * i:PAGE * (i + 1)].ljust(PAGE, b'\0')
        if (PAT_PAGE + n) % 2:
            self.pages[PAT_PAGE + n] = bytes(PAGE)
        self.pattern_pages = n
        setup = bytearray(self.setup)
        at = y['colours'] - y['SETUP_ORG']
        setup[at:at + 256] = palette(self.original, self.outline)
        self.stub_extra = bytes(setup)

    def apply(self, snap):
        if snap.is128:
            raise ValueError('the IK+ patch expects the 48K snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])

        class View:
            machine = '48K'
            memory = bytes(RAM) + bytes(ram)
        bad = T.check(View)
        if bad:
            raise ValueError('not the IK+ dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        self.set_art(ram)
        self.ram = bytes(ram)               # the game as it starts: the unit cases' ground
        for a, old, new in self.sites:
            if bytes(ram[a - RAM:a - RAM + len(old)]) != old:
                raise ValueError('unexpected code at %04X' % a)
            ram[a - RAM:a - RAM + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:RAM]), bytes(ram[RAM:2 * RAM]), bytes(ram[2 * RAM:])
        self.extra_banks = {ALT_PAGE // 2: self.page + bytes(PAGE)}
        for p in range(HOOK_PAGE, max(self.pages), 2):
            self.extra_banks[p // 2] = self.pages[p] + self.pages[p + 1]


# ---- painting (docs/COLOURS.md, docs/ENGINE_CONTRACT.md) ---------------------------------------------------------------------

COLOURS = 'docs/profiles/ik_plus_colours.json'      # a painted colour map; none yet: the colours above
PATTERNS = 0                                        # set from the art below
RECOLOUR = {'game': GAME, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'roles': dict(banks=tuple(range(PAT_PAGE // 2, PAT_PAGE // 2 + 6)), body=LIT, inside=SKIN, outline=OUTLINE,
                          bare={'ball': 'a ball has its own halo from the game', 'shield': 'as the ball'}),
            'note': 'key = KIND:picture:line,byte of the picture\'s box (a line above, a dot to the left of it); eight values 1-15, 0 = the default'}
scenery_map = scenerypaint.ula_map


def map_key(k):
    parts = k.split(':')
    y, b = parts[-1].split(',')
    return ':'.join(parts[:-1]), int(y), int(b)


def colour_map():
    from . import coloursheet, recolour as rc
    p = rc.build_colours_path(COLOURS)
    p = p if os.path.isabs(p) else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), p)
    return {map_key(k) if isinstance(k, str) else k: v for k, v in coloursheet.load(p).items()}


def colour_identity(peek):
    """The colour map's keys and the game bytes they follow: every picture's dots."""
    d = hashlib.md5()
    for _n, (name, role, _l, _c) in sorted(pictures(peek).items()):
        d.update(name.encode() + role.tobytes())
    return {'schema': 1, 'game': GAME, 'engine': GAME, 'keys': 'ik_plus-1: KIND:picture:line,byte', 'inputs': d.hexdigest(), 'geometry': None}


def _build_of(nex, cmap=None):
    from .recolour import banks
    have = banks(nex)
    ram = bytearray(have[5] + have[2] + have[0])
    base = Patch()
    if have.get(ALT_PAGE // 2, b'')[:PAGE] != base.page or HOOK_PAGE // 2 not in have:
        raise ValueError('not an IK+ sprite build of this version')
    original = ram[TEXT - RAM:TEXT - RAM + len(TEXT_NEW)] != TEXT_NEW
    blink = bool(have[HOOK_PAGE // 2][base.syms['v_blink']])
    for p in (Patch(cmap=cmap, original=original, blink=blink), Patch(cmap=cmap, original=original, outline=True, blink=blink)):
        r = bytearray(ram)
        for a, old, new in p.sites:
            if r[a - RAM:a - RAM + len(new)] != new:
                raise ValueError('not an IK+ sprite build of this version')
            r[a - RAM:a - RAM + len(old)] = old
        p.set_art(r)
        plain = Patch(original=original, outline=p.outline)
        plain.set_art(r)
        if have[PAT_PAGE // 2] == plain.pages[PAT_PAGE] + plain.pages[PAT_PAGE + 1]:
            return p
    raise ValueError('not an IK+ sprite build of this version')


def recolour(nex, cmap):
    """This engine's sprite .nex + a colour map -> (new .nex, info): the patterns made again; anything else is refused."""
    from .recolour import splice
    p = _build_of(nex, {map_key(k) if isinstance(k, str) else k: v for k, v in cmap.items()})
    want = sorted({q // 2 for q in p.pages if q >= DESC_PAGE})
    out, changed = splice(nex, {b: p.pages[2 * b] + p.pages[2 * b + 1] for b in want})
    return out, {'banks changed': changed, 'map entries': len(cmap)}


def paint_figures(nex):
    """The pictures of a build as their patterns (figpaint)."""
    return _build_of(nex).art.at


def build(z80, out, name, say=print):
    """The plain build and the sprite build with its two options, with their boot checks. -> (ok, patch of the default)"""
    import copy
    from . import z80tonex as zt
    from .nextboot import check
    good, cmap, patch = True, colour_map(), None
    jobs = (('Plain', '', Plain(keep_printer_buffer=True)), ('Sprites', '_sprites', Patch(cmap=cmap)),
            (figoutline.MENU_ON, '_outline', Patch(cmap=cmap, outline=True)), (MENU_SUITS, '_suits', Patch(cmap=cmap, original=True)),
            (MENU_BLINK, '_blink', Patch(cmap=cmap, blink=True)))
    for label, tail, p in jobs:
        path = os.path.join(out, name + tail + '.nex')
        conv = zt.convert(z80, path, None, True, quiet=True, patch=p, keep_printer_buffer=True)
        at = (conv[1], conv[1] + len(conv[2]))
        bad = check(path, z80, copy.deepcopy(p), at) + check(path, z80, copy.deepcopy(p), at, nexload=True)
        with open(path, 'rb') as f:
            md5 = hashlib.md5(f.read()).hexdigest()
        say('%-10s: %s  %s  tail %04X  boot %s' % (label, os.path.basename(path), md5, conv[1], 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
        good = good and not bad
        if tail == '_sprites':
            patch = p
    return good, patch


# ---- the Next as the hooks see it -----------------------------------------------------------------------------------------------

FAST = 6.75                     # 28 MHz over 3.5 with the memory's waits, the slower core's


class Next(hooklib.NextModel):
    """hooklib's Next with slots 0 and 1 and the sprites' palette."""

    def __init__(self, sim, patch, rom, **k):
        self.lib, self.rom = patch.pages, rom
        self.hook = bytearray(patch.pages[HOOK_PAGE])
        self.slots, self.colour, self.at = {0: 0xFF, 1: 0xFF}, [0] * 256, 0
        hooklib.NextModel.__init__(self, sim, **k)

    def slot_to(self, s, v):
        old, at, mem = self.slots[s], s * PAGE, self.sim.memory
        if old == v:
            return
        now = bytes(mem[at:at + PAGE])
        if old == HOOK_PAGE:
            self.hook[:] = now
        elif now != (self.rom[at:at + PAGE] if old == 0xFF else self.lib[old]):
            self.c['a page of the pictures or the ROM was written!'] += 1
        mem[at:at + PAGE] = self.rom[at:at + PAGE] if v == 0xFF else self.hook if v == HOOK_PAGE else self.lib[v]
        self.slots[s] = v

    def nextreg(self, reg, v):
        hooklib.NextModel.nextreg(self, reg, v)
        if reg in (0x50, 0x51):                 # not-address: slots 0 and 1
            self.slot_to(reg - 0x50, v)         # not-address: NextReg number
        elif reg == 0x40:                       # not-address: NextReg number
            self.at = v
        elif reg == 0x41:                       # not-address: NextReg number
            if self.nr.get(0x43, 0) & 0x70 == 0x20:         # not-address: the sprites' first palette
                self.colour[self.at] = v
            self.at = self.at + 1 & 255

    def on(self):
        return bool(self.nr.get(0x15, 0) & 1)

    def sprites(self):
        """[(screen x, screen y, pattern place, first colour, mirrored)] of those on show, later in front"""
        out = []
        if not self.on():
            return out
        for a in self.attrs:
            if a[3] & 0x80:
                if a[3] & 0x40 == 0 or a[4] & 0xBF != 0x80 or a[2] & 0x06:
                    raise ValueError('a sprite of another kind: %s' % a)
                x = a[0] + 256 * (a[2] & 1)
                out.append(((x - 512 if x > 448 else x) - 32, a[1] - 32, (a[3] & 0x3F) * 2 + (a[4] >> 6 & 1), a[2] >> 4, bool(a[2] & 8)))
        return out

    def dots(self, place, mirrored):
        np = _np()
        at = PAT * (place & 1) + 256 * (place >> 1)
        b = np.frombuffer(bytes(self.pattern[at:at + PAT]), np.uint8).reshape(16, 8)
        d = np.stack((b >> 4, b & 15), 2).reshape(16, 16)
        return d[:, ::-1] if mirrored else d


def quick_run(mem, R, start, stop):
    """Plain Z80 code on SkoolKit's compiled simulator -> (memory, registers)"""
    from skoolkit import CSimulator
    s = CSimulator(bytearray(mem))
    for i in range(len(R)):
        s.registers[i] = R[i]
    s.run(start, stop)
    return s.memory, list(s.registers)


STACK_MAX = 64                  # not-address: bytes below the game's SP nothing lives in
LENGTH = 3                      # a patched instruction
REG = 'A F B C D E H L IXh IXl IYh IYl SP . I R A\' F\' B\' C\' D\' E\' H\' L\' . . IFF IM'.split()


def buffer_dots(data):
    np = _np()
    return np.unpackbits(np.frombuffer(bytes(data), np.uint8).reshape(LINES, ROWS_BYTES), axis=1)


def screen_box(area, dots, x, y):
    """dots that are not 0 into area (LINES x WIDE, the buffer's lines) at screen x, y, cut at its edges"""
    y -= TOP
    h, w = dots.shape
    y0, y1, x0, x1 = max(0, y), min(LINES, y + h), max(0, x), min(WIDE, x + w)
    if y0 < y1 and x0 < x1:
        p = dots[y0 - y:y1 - y, x0 - x:x1 - x]
        area[y0:y1, x0:x1][p != 0] = p[p != 0]


def halo_layers(o, r, mask, data, role, x, y):
    """One ball into two layers (0 untouched, 1 floor, 2 ink): o as the game blits it (its data shifted to x, the mask taken of each
    shifted screen byte, so the halo moves with the shift), r as the ready picture shows it. y: the buffer's line."""
    for row in range(10):                       # not-address: a ball is 10 rows of 3 bytes
        v = int.from_bytes(bytes(data[3 * row:3 * row + 3]), 'big') >> (x & 7)
        for i, byte in enumerate(v.to_bytes(3, 'big')):
            body, ink = (~mask[byte] | byte) & 255, byte
            for j in range(8):
                if body >> (7 - j) & 1:
                    at = (x & ~7) + 8 * i + j
                    q, col = y + row + at // WIDE, at % WIDE
                    if 0 <= q < LINES:
                        o[q, col] = 2 if ink >> (7 - j) & 1 else 1
    for dy, dx in zip(*role.nonzero()):         # the role has a dot's margin
        at = x - 1 + int(dx)
        q, col = y - 1 + int(dy) + (at >= WIDE), at % WIDE
        if 0 <= q < LINES and role[dy, dx] != OUTLINE:
            r[q, col] = 2 if role[dy, dx] == LINE else 1


def ball_picture_fault(get, data, role, x):
    """-> why the layers above could hide a real fault, or None: the ready picture must be the one of the game's own bytes, and the
    shift may push no ink off the blit's three bytes"""
    np = _np()
    own = blit_picture(get, data, 10, 3)
    if (np.where(role == OUTLINE, 0, role) != np.where(own == OUTLINE, 0, own)).any():
        return 'a ball\'s ready picture is not the game\'s ball'
    if any(int.from_bytes(bytes(data[3 * row:3 * row + 3]), 'big') & ((1 << (x & 7)) - 1) for row in range(10)):
        return 'a ball loses ink in the shift'
    return None


def halo_explains(o, r, orig, shown):
    """The dots at which the original and the build may differ: the two layers differ there and each picture holds what its own
    layer puts there (an untouched layer leaves the dot to whatever lies below)."""
    return (o != r) & ((o == 0) | (orig == (o == 2))) & ((r == 0) | (shown == (r == 2)))


class Checker:
    """Original and build from one state at every patched place, over any source of states: a recording or made-up ones."""

    def __init__(self, patch, speed=0, collect=0):
        from .build import rom48
        from .sk import _rw_simulator
        if patch.art is None:
            raise ValueError('the patch has no pictures yet: apply() it to the snapshot first')
        rom = bytes(rom48())
        self.patch, self.rom, self.speed = patch, rom, speed
        romb = bytearray(rom)
        y = patch.syms
        romb[y['ROM_ORG']:y['ROM_ORG'] + len(patch.rom_code)] = patch.rom_code
        self.build_rom = bytes(romb)
        self.sim = _rw_simulator()(bytearray(0x10000), {}, config={'int_active': 0})       # not-address: 64K
        self.sim.memory[:RAM] = self.build_rom
        self.nx = Next(self.sim, patch, self.build_rom, speed=speed, fast=FAST)
        self.c, self.ex = collections.Counter(), collections.defaultdict(list)
        self.frame, self.states, self.kept, self.collect = 0, [], collections.Counter(), collect
        self.seen, self.own = spritecheck.Passes(), lookcheck.Own()
        self.sum_o, self.sum_b, self.pairs = 0, 0, []
        self.before = None              # the registers' R difference, per place
        self.reset_picture()
        self.start()

    def wipe(self, mem):
        """The game is about to clear the buffer's lines 0-23 (a changed referee picture): all they hold now, the figures', the
        balls' and the shield's dots, is what the sprites may still show there"""
        self.wiped_dots |= buffer_dots(mem[BUFFER:BUFFER_END])[0:24].astype(_np().uint8)       # not-address: the cleared lines
        self.lost[0:24] = 0

    def reset_picture(self):
        np = _np()
        self.ball_e = None
        self.ball_o = np.zeros((LINES, WIDE), np.uint8)     # the balls as the game blits them, and as the ready pictures show them
        self.ball_r = np.zeros((LINES, WIDE), np.uint8)
        self.wiped_dots = np.zeros((24, WIDE), np.uint8)    # not-address: the figures' dots the game cleared under them
        self.items = []                 # this picture's (kind, x, y, block, roles, loose)
        self.lost = np.zeros((LINES, WIDE), np.uint8)       # dots the build's buffer lacks
        self.loose = np.zeros((LINES, WIDE), np.uint8)      # dots not compared
        self.front = False
        self.wiped = False              # the game cleared the buffer's lines 0-23 under the fighters

    def start(self):
        """The loader stub's set-up, as the Next runs it"""
        p, m, r = self.patch, self.sim.memory, self.sim.registers
        at = p.syms['SETUP_ORG']
        m[at:at + len(p.stub_extra)] = p.stub_extra
        sp, back = hwaddr.PRINTER_BUFFER + 64, hwaddr.PRINTER_BUFFER        # not-address: a stack for the set-up
        m[sp:sp + 2] = back.to_bytes(2, 'little')
        r[12], r[24] = sp, at
        while r[24] != back:
            self.sim.opcodes[m[r[24]]]()
        self.nx.set_speed(self.speed)

    def fail(self, k, info=()):
        self.c[k + '!'] += 1
        if len(self.ex[k]) < 5:
            self.ex[k].append((self.frame,) + tuple(info))

    def frame_end(self, sim):
        self.frame += 1

    def on_pc(self, pc, sim):
        self.step(pc, list(sim.registers), bytes(sim.memory[i] for i in range(0x10000)))      # not-address: 64K

    def built(self, mem):
        """the memory as the build's: its patches in"""
        m = bytearray(mem)
        for a, _old, new in self.patch.sites:
            m[a:a + len(new)] = new
        return m

    def patched(self, R, mem, stop):
        """-> error or None; the machine is left as the patched code leaves it."""
        sim, nx = self.sim, self.nx
        m, r, ops = sim.memory, sim.registers, sim.opcodes
        m[RAM:] = mem[RAM:]
        r[:] = R
        nx.t_last = R[25]
        low, n, self.depth = R[12], 0, 0
        pay = self.patch.syms['neg_pay']
        while n < 200000:                       # not-address: instruction budget
            p = r[24]
            if p == stop and nx.slots[0] == 0xFF:
                return None
            if nx.slots[0] == HOOK_PAGE:
                op = m[p]
                if p == pay:                    # the wait, all turns at once
                    k = r[3] | r[2] << 8 or 0x10000                         # not-address: BC
                    r[25] += 26 * k - 5
                    r[15] = r[15] & 0x80 | r[15] + 4 * k & 0x7F
                    r[0], r[1], r[2], r[3], r[24] = 0, r[1] & 1 | 0x44, 0, 0, p + 5        # not-address: flags after OR 0
                    n += 1
                    continue
            else:
                op = m[p]
            if op == 0xED and m[p + 1] == 0xB0 and (r[3] | r[2] << 8) > 1:      # LDIR
                k = (r[3] | r[2] << 8) - 1
                s, d = r[7] | r[6] << 8, r[5] | r[4] << 8
                if s + k < 0x10000 and d + k < 0x10000 and d >= RAM and not s < d <= s + k:
                    m[d:d + k] = m[s:s + k]
                    for i, v in ((7, s + k), (5, d + k)):
                        r[i], r[i - 1] = v & 255, v >> 8 & 255
                    r[3], r[2] = 1, 0
                    r[25] += 21 * k
                    r[15] = r[15] & 0x80 | r[15] + 2 * k & 0x7F
            ops[op]()
            n += 1
            if nx.slots[0] == 0xFF and low - 200 < r[12] < low:        # not-address: the game's stack, not the hooks' own
                low = r[12]
                self.depth = R[12] - low
        return 'the patched code did not come back'

    def step(self, pc, R, mem, speed=None):
        nx, c = self.nx, self.c
        if speed is not None:
            nx.set_speed(speed)
        name = NAMES[pc]
        c[name] += 1
        if self.collect and self.kept[pc] < self.collect:
            self.kept[pc] += 1
            self.states.append((pc, list(R), mem))
        if pc == COPY:
            sp = R[12]
            stop = mem[sp] | mem[sp + 1] << 8
        else:
            stop = pc + LENGTH
        nx.real, nx.t_last = nx.now(), R[25]
        t0, was = nx.real, nx.nr[7] & 3
        build = self.built(mem)
        err = self.patched(R, build, stop)
        spent = nx.now() - t0
        if err:
            return self.fail(err, (name,))
        r = list(self.sim.registers)
        m = self.sim.memory
        mo, ro = quick_run(mem, R, pc, stop)
        t_o = ro[25] - R[25]
        c['T original'] += t_o
        c['T build'] += round(spent)
        c['T of ' + name] += round(spent) - t_o
        self.sum_o += t_o
        self.sum_b += round(spent)
        if nx.nr[7] & 3 != was:
            self.fail('speed not given back', (name, nx.nr[7]))
        if nx.slots != {0: 0xFF, 1: 0xFF}:
            self.fail('ROM not back', (name,))
        c['stack, most bytes'] = max(c['stack, most bytes'], self.depth)
        if self.depth > STACK_MAX:
            self.fail('too much stack', (name, self.depth))
        d = [(REG[i], ro[i], r[i]) for i in CMP if ro[i] != r[i]]                    # ALL registers
        if d:
            self.fail('registers differ', (name, d))
        a, b = bytearray(mo[i] for i in range(RAM, 0x10000)), bytearray(m[RAM:])         # not-address: 64K
        for x, old, new in self.patch.sites:
            a[x - RAM:x - RAM + len(new)] = b[x - RAM:x - RAM + len(new)]
        lo, hi = R[12] - STACK_MAX - RAM, R[12] - RAM
        a[lo:hi] = b[lo:hi]
        if pc == FIGHT:
            self.fighter(R, mem, mo, m, a, b)
        if a != b:
            where = [i for i in range(len(a)) if a[i] != b[i]]
            self.fail('memory differs', (name, len(where), ['%04X' % (i + RAM) for i in where[:6]], [(a[i], b[i]) for i in where[:3]]))
        self.note(pc, R, mem)
        for k, v in list(nx.c.items()):
            if v and k.endswith('!'):
                self.fail(k.rstrip('!'), (name, v))
                nx.c[k] = 0

    def fighter(self, R, mem, mo, m, a, b):
        """A fighter's draw: the buffer may lack his own dots where he has a sprite, nothing else may differ"""
        np = _np()
        pose, block = R[0], PAGES.get(R[4])
        art = self.patch.art
        has = pose < NPIC and art.has[pose]
        orig = buffer_dots(mo[BUFFER + i] for i in range(BUFFER_LEN)).astype(np.uint8)
        mine = buffer_dots(m[BUFFER:BUFFER_END]).astype(np.uint8)
        lost, added = orig & ~mine & 1, mine & ~orig & 1
        keep = pose in KEPT or not has
        stores = (m[STORE_P], m[STORE_M])
        if stores != ((0x77, 0x77) if keep else (0, 0)):            # not-address: LD (HL),A or NOP
            self.fail('the stores are not as the pose asks', (pose, stores))
        if keep and (lost | added).any():
            self.fail('a figure left to the screen differs', (pose,))
        if not has:
            self.c['draws of an unknown picture'] += 1
        for off in range(80 * ROWS_BYTES, BUFFER_LEN, ROWS_BYTES):  # a turned reflection reads the byte before its column: at
            i = BUFFER - RAM + off                                  # column 0 that is the line above, where the build has no body
            if a[i] != b[i] and mem[MIRROR]:
                self.c['reflection bytes at the left edge that differ'] += 1
                a[i] = b[i]
        start, end = BUFFER - RAM, BUFFER - RAM + 80 * ROWS_BYTES
        a[start:end] = b[start:end]
        for x in (STORE_P, STORE_M):
            a[x - RAM] = b[x - RAM]
        self.lost |= lost
        self.lost &= ~added
        self.lost[80:] = 0                  # the reflections' lines: the screen's own, compared as memory above
        if has:
            x = (R[7] & 31) * 8             # not-address: column of HL
            role = art.roles[pose]
            loose = art.loose[pose][block]
            if mem[MIRROR]:
                role, loose = role[:, ::-1], loose[:, ::-1]
            self.items.append(('fighter', x, TOP, block, role, pose))
            for dx in (0, -WIDE):
                screen_box(self.loose, loose.astype(np.uint8), x + dx, TOP)

    def note(self, pc, R, mem):
        art = self.patch.art
        if pc == CLEAR:
            self.reset_picture()
        elif pc == REF:
            self.front = True
            if mem[REF_FRAME] != mem[REF_LAST]:
                self.wiped = True
                if not self.patch.blink:
                    self.wipe(mem)
        elif pc == BALL_E:          # the game turns the byte over between this read and the ball's place
            self.ball_e = mem[(R[10] << 8 | R[11]) + 0x58]     # not-address: IY + the picture byte
        elif pc == BALL:
            hl = R[6] * 256 + R[7]
            e, ph = self.ball_e, R[9] - (PHASES & 255)     # not-address: the byte as the game read it; IXl
            if e in (0, 30) and 0 <= ph < 16:
                n = BALLID + 16 * (e // 30) + ph
                x = mem[R[12] + 1]
                self.items.append(('ball', x, TOP + (hl >> 5), 3, art.roles[n], n))
                get = mem.__getitem__
                data = ball_bytes(get, e, ph)
                halo_layers(self.ball_o, self.ball_r, table(get, MASKPAGE), data, art.roles[n], x, hl >> 5)
                why = ball_picture_fault(get, data, art.roles[n], x)
                if why:
                    self.fail(why, (n, x & 7))
            else:
                self.c['draws of an unknown picture'] += 1
        elif pc == SHIELD:
            hl = R[6] * 256 + R[7]
            if R[0] in (0, 21, 42):         # not-address: bytes of a picture
                n = SHID + R[0] // 21
                self.items.append(('shield', (hl & 31) * 8, TOP + (hl - BUFFER >> 5), 3, art.roles[n], n))
            else:
                self.c['draws of an unknown picture'] += 1
        elif pc == COPY:
            self.picture(mem)

    def boxes(self, mem):
        """the referee's and the balloon's rectangles of this picture: (x0, x1, y0, y1) in the buffer's lines"""
        wipe = [(0, WIDE, 0, 24)] if self.wiped and self.patch.blink else []
        if not self.front or mem[REF_FRAME] == 0xFF:             # not-address: he is away
            return wipe
        x = (mem[REF_COL] + 2 & 255) * 8
        out = wipe + [(x, x + 32, 24, 88)]
        if 3 <= mem[BAL_W] < 33:        # not-address: cells
            out.append((mem[BAL_COL] * 8, mem[BAL_COL] * 8 + 8 * mem[BAL_W], 0, 24))
        return out

    def picture(self, mem):
        """The sprite layer over the screen the build leaves, against the original's buffer"""
        np, nx, c = _np(), self.nx, self.c
        orig = buffer_dots(mem[BUFFER:BUFFER_END]).astype(np.uint8)
        screen = orig & ~self.lost & 1
        have = np.zeros((LINES, WIDE), np.uint8)        # entry + 16 * block of the sprite dot in front
        shown = nx.sprites()
        for x, y, place, block, mirrored in shown:
            d = nx.dots(place, mirrored)
            v = np.where(d > 0, d + 16 * block, 0).astype(np.uint8)
            screen_box(have, v, x, y)
        have[80:] = 0                                   # the sprites' window ends above the reflections
        entry, block = have & 15, have >> 4
        orig_suit = ((entry == LIT) & (block >= 1) & (block < 3)) | ((entry == UNLIT) & (block == 2))
        lit = (entry == LINE) | orig_suit                       # the original's colouring of the suits
        comp = np.where(have > 0, lit.astype(np.uint8), screen)
        inbox = np.zeros((LINES, WIDE), bool)
        boxes = self.boxes(mem)
        for x0, x1, y0, y1 in boxes:
            inbox[y0:y1, x0:x1] = True
            comp[y0:y1, x0:x1] = np.where(have[y0:y1, x0:x1] > 0, comp[y0:y1, x0:x1], orig[y0:y1, x0:x1])      # opaque, on top
            c['dots under the referee'] += int((self.lost[y0:y1, x0:x1] > 0).sum())
        if boxes:
            c['pictures with the referee'] += 1
        if (have[inbox] > 0).any():
            self.fail('a sprite over the referee or his balloon', (int((have[inbox] > 0).sum()),))
        loose = (self.loose > 0) & ~inbox
        # a head or a shield the game cleared with the balloon's lines, shown by its sprite: the buffer held it. What is drawn after the
        # clear may hide the same dot, so where a sprite hides it the screen's own answer is as good
        had = orig.copy()
        if self.wiped and not self.patch.blink:
            had[0:24] |= self.wiped_dots & (have[0:24] > 0)
        halo = halo_explains(self.ball_o, self.ball_r, had, comp) & ~inbox
        c['ball halo dots that differ'] += int((halo & (comp != had)).sum())
        diff = (comp != orig) & (comp != had) & ~loose & ~halo      # the screen, or what the game cleared
        want = np.zeros((LINES, WIDE), np.uint8)
        names, got = [], []
        blocks = {int(b) for b in np.unique(block[have > 0])}
        owner = np.zeros((LINES, WIDE), np.uint8)       # the last figure drawn at each dot
        for k, (kind, x, y, blk, role, n) in enumerate(self.items):
            box = np.zeros((LINES, WIDE), np.uint8)
            for dx, dy in ((0, 0), (-WIDE, 0 if kind == 'fighter' else 1)):
                screen_box(box, role, x + dx - 1, y + dy - 1)
                screen_box(want, role + 16 * blk * (role > 0), x + dx - 1, y + dy - 1)
            owner[box > 0] = k + 1
        owner[inbox] = 0
        owner[80:] = 0
        for k, (kind, x, y, blk, _role, _n) in enumerate(self.items):
            mine = owner == k + 1               # none: the later ones hide all of it in the original too
            if mine.any():
                names.append((kind, x, y, k))
                if (mine & (have > 0) & (block == blk)).any():
                    got.append((kind, x, y, k))
        want[inbox] = 0
        want[80:] = 0
        c['sprite dots compared'] += int((want != 0).sum())
        c['most sprites'] = max(c['most sprites'], len(shown))
        c['most figures'] = max(c['most figures'], len(names))
        per = np.zeros(LINES + 16, np.int32)
        for _x, y, _p, _b, _m in shown:
            per[max(0, y - TOP):max(0, y - TOP + 16)] += 1
        c['most sprites on a line'] = max(c['most sprites on a line'], int(per.max()))
        self.seen.add(self.frame, names, got)
        if (have != want).any():
            yy, xx = [int(v[0]) for v in np.nonzero(have != want)]
            self.fail('the sprites are not the noted pictures', (int((have != want).sum()), xx, yy + TOP, int(have[yy, xx]), int(want[yy, xx]),
                                                              [(q[0], q[1], q[2], q[5]) for q in self.items][:4]))
        if blocks - {q[3] for q in self.items}:
            self.fail('a sprite in a colour no listed figure has', (sorted(blocks),))
        if diff.any():
            yy, xx = [int(v[0]) for v in np.nonzero(diff)]
            self.fail('the picture is not the original\'s', (int(diff.sum()), 'x %d y %d' % (xx, yy + TOP),
                                                          [(q[0], q[1], q[2], q[5]) for q in self.items][:4]))
        screen_cells = lambda q: q.reshape(LINES // 8, 8, ROWS_BYTES, 8).any((1, 3))
        drawn = screen_cells(self.lost)
        c['visible cells checked'] += int(drawn.sum())
        c['visible cells held'] += 0
        if names:                               # every copy: the sprites' line dots against the original's own
            body = lambda q: set(zip(*(v.tolist() for v in np.nonzero(q))))
            mine = ((have & 15) == LINE) & ~loose & ~halo
            self.own.add(self.frame, 'figures', body(mine), body(mine & (had == 1)))
        c['unknown pictures (build)'] = int.from_bytes(bytes(nx.hook[self.patch.syms['v_unknown']:self.patch.syms['v_unknown'] + 2]), 'little')
        dropped = int.from_bytes(bytes(nx.hook[self.patch.syms['v_dropped']:self.patch.syms['v_dropped'] + 2]), 'little')
        if dropped:
            self.fail('sprites dropped: no pattern place', (dropped,))
        if self.sum_o or self.sum_b:
            self.pairs.append((self.frame, self.sum_o, self.sum_b))
            self.sum_o = self.sum_b = 0

    def result(self):
        self.c['frames'] = self.frame
        return self.c, dict(self.ex)


PCS = tuple(a for a, _e, _n, _o in HOOKS)


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """Replay the original -> (Counter, examples[, states]); failures end in '!'."""
    from . import rzx as RZ
    chk = Checker(patch, collect=collect)

    def frame_end(sim):
        chk.frame_end(sim)
        if progress and not chk.frame % 2000:       # not-address: frames between progress lines
            progress(chk.frame, chk.c)
    n, err = RZ.trace(rzx_path, PCS, chk.on_pc, stop=stop, on_frame_end=frame_end)
    chk.frame = n
    if err:
        chk.fail('replay stopped', (err,))
    verify.last = chk
    c, ex = chk.result()
    return (c, ex, chk.states) if collect else (c, ex)


def hook_times(checker):
    """The patched places' total 3.5 MHz T: (the original's, the build's)."""
    return checker.c['T original'], checker.c['T build']


def pace_figures(pairs):
    """[(frame, T original, T build)] of the copies and the frames each ended at -> text: the pass's time original / build"""
    if len(pairs) < 3:
        return 'pace: not measured'
    span = (pairs[-1][0] - pairs[0][0]) * 69888         # not-address: T of a frame
    body = pairs[1:]
    total = sum(o for _f, o, _b in body), sum(b for _f, _o, b in body)
    k = max(1, len(pairs) // 3)
    thirds = []
    for part in (pairs[:k + 1], pairs[k:2 * k + 1], pairs[2 * k:]):
        s = (part[-1][0] - part[0][0]) * 69888          # not-address: T of a frame
        thirds.append(s / (s - sum(o for _f, o, _b in part[1:]) + sum(b for _f, _o, b in part[1:])) if s else 0)
    return ('pace of the hooks\' places over %d passes: original/build time whole %.4f, thirds %s; spent less freed %d T a pass'
            % (len(body), span / (span - total[0] + total[1]), ' '.join('%.4f' % t for t in thirds), (total[1] - total[0]) // len(body)))


# ---- made-up runs and broken builds ------------------------------------------------------------------------------------------

UNIT_EX = {}
RET_AT = S('local.made.return')         # where a made-up call comes back to (not the printer buffer: the game's reversing table)
STACK_AT = S('local.made.stack')        # a made-up call's stack


def base_regs():
    R = [0x55] * 8 + [0] * 21
    R[10], R[11] = hwaddr.SYSVARS >> 8, 0x3A            # not-address: IY
    R[12] = STACK_AT
    R[26] = 1
    return R


def walk(chk, mem, pc, regs, stop=RET_AT, limit=300000):
    """The original from pc to stop with every patched place on the way checked -> its memory afterwards"""
    from skoolkit.simulator import Simulator
    m = bytearray(mem)
    sim = Simulator(m, config={'int_active': 0})
    r = sim.registers
    for i, v in enumerate(regs):
        r[i] = v
    r[24] = pc
    for _ in range(limit):
        p = r[24]
        if p == stop:
            return m
        if p in NAMES:
            chk.step(p, list(r), bytes(m))
        sim.opcodes[m[p]]()
    raise ValueError('%04X: the original did not come back' % pc)


def call(chk, mem, addr, **regs):
    R = base_regs()
    at = dict(a=0, f=1, b=2, c=3, d=4, e=5, h=6, l=7, iyh=10, iyl=11, ixh=8, ixl=9)
    for k, v in regs.items():
        R[at[k]] = v & 255
    m = bytearray(mem)
    m[R[12] - 2:R[12]] = RET_AT.to_bytes(2, 'little')
    R[12] -= 2
    return walk(chk, m, addr, R)


def fighter_call(chk, m, pose, page, col, mirrored, number):
    """A draw as the game's caller makes it: through the patched CALL"""
    m = bytearray(m)
    m[NUMBER], m[MIRROR] = number, mirrored
    a = m[CELLS + 2 * pose] | m[CELLS + 2 * pose + 1] << 8
    m[CELL_AT], m[CELL_AT + 1] = a & 255, a >> 8
    R = base_regs()
    R[0], R[4] = pose, page
    R[6], R[7] = (BUFFER + col) >> 8, (BUFFER + col) & 255
    return walk(chk, m, FIGHT, R, stop=FIGHT + LENGTH)


def start_picture(chk, mem):
    return walk(chk, mem, CLEAR, base_regs(), stop=CLEAR + 9)        # not-address: LD HL, LD DE, LD (HL),n


def cleared(chk, mem):
    m = walk(chk, mem, CLEAR, base_regs(), stop=CLEAR + LENGTH)
    m[BUFFER:BUFFER_END] = bytes(BUFFER_LEN)
    return m


def unit_tests(patch, states=(), enough=None):
    """Every picture for every suit, both ways, at the edges and over the right edge; balls, shield, referee and balloon; an unknown
    picture; an empty picture at the end. enough: stop at so many failures (a broken build)."""
    chk = Checker(patch)
    mem = None
    for pc, _R, m in states:
        if pc == COPY:
            mem = m
            break
    if mem is None:
        from .build import rom48
        mem = bytes(rom48()) + patch.ram
    mem = bytearray(mem)
    mem[REF_FRAME] = 0xFF                      # not-address: no referee
    pages = sorted(PAGES)

    def full():
        return enough and sum(v for k, v in chk.c.items() if k.endswith('!')) >= enough

    def draw_scene(draws, extra=None):
        m = cleared(chk, mem)
        for d in draws:
            m = fighter_call(chk, m, *d)
        if extra:
            m = extra(m)
        return call(chk, m, COPY)
    n = 0
    poses = [p for p in range(NPIC) if patch.art.has[p]]
    cols = (0, 1, 14, 22, 24, 29, 31)
    try:
        for i, pose in enumerate(poses):
            for mir in (0, 1):
                a, b = cols[(i + mir) % 7], cols[(i + mir + 3) % 7]
                draw_scene([(pose, pages[i % 3], a, mir, i % 3), (poses[(i + 5) % len(poses)], pages[(i + 1) % 3], (a + 10) % 32, 1 - mir, 0),
                            (poses[(i + 11) % len(poses)], pages[(i + 2) % 3], b, mir, 1)])
                chk.frame = n = n + 1
                if full():
                    break
            if full():
                break
        for col in cols:                                # every column, every suit, one picture both ways
            for pg in pages:
                if full():
                    break
                draw_scene([(poses[col % len(poses)], pg, col, col & 1, 0)])
                chk.frame = n = n + 1
        for k, pose in enumerate(poses):                # every picture alone in each table: no other figure hides a dot
            for b, pg in enumerate(pages):
                if full():
                    break
                draw_scene([(pose, pg, 14, (k + b) & 1, 0)])
                chk.frame = n = n + 1
        draw_scene([(70, pages[0], 3, 0, 0), (50, pages[1], 12, 0, 1)])      # no picture: the screen keeps it
        n += 1

        def balls(m, k, y):
            for i in range(6):
                x = 3 + 41 * i + k if i < 5 else 233 + k % 22
                base = BALL_STATE + i
                m[base + 0x08] = (y + 9 * i) % 70 + 16
                m[base + 0x28], m[base + 0x20] = x >> 1, (x & 1) << 7
                m[base + 0x58] = 30 * ((i + k) & 1)
            return call(chk, m, BALL_LOOP)
        for k in range(0, 24, 2):
            if full():
                break
            draw_scene([(poses[k % len(poses)], pages[k % 3], k, k & 1, 0)], lambda m, k=k: balls(m, k, 5 * k))
            chk.frame = n = n + 1
        for shift in range(8):                          # balls over one another and over a figure, at every shift of the blit
            if full():
                break

            def pile(m, shift=shift):
                for i in range(6):
                    x = 96 + shift + 7 * (i // 2) + 3 * (i % 2)
                    base = BALL_STATE + i
                    m[base + 0x08] = 66 + 4 * (i % 3)
                    m[base + 0x28], m[base + 0x20] = x >> 1, (x & 1) << 7
                    m[base + 0x58] = 30 * ((i + shift) & 1)
                return call(chk, m, BALL_LOOP)
            draw_scene([(poses[0], pages[shift % 3], 12, 0, 0), (poses[shift + 1], pages[(shift + 1) % 3], 14, 1, 1)], pile)
            chk.frame = n = n + 1
        for col in (0, 9, 22):                          # one figure wholly behind another of the same picture, and one a column off
            if full():
                break
            draw_scene([(poses[0], pages[2], col, 0, 2), (poses[0], pages[1], col, 0, 1), (poses[9], pages[0], col + 1, 0, 0)])
            chk.frame = n = n + 1
            draw_scene([(poses[0], pages[2], col, 0, 2), (poses[0], pages[1], col + 1, 0, 1)])
            chk.frame = n = n + 1
        for col in (3, 12, 17):          # the balloon's lines cleared under the figures after they were drawn (a changed picture)
            if full():
                break

            def wiped(m, col=col):
                if col == 17:                           # the shield as well, reaching into the cleared lines
                    m[SHIELD_STATE], m[SHIELD_STATE + 1], m[SHIELD_STATE + 2] = SHIELD_AT
                    m = call(chk, m, SHIELD_DRAW)
                chk.wiped = True
                chk.wipe(m)
                m = bytearray(m)
                m[BUFFER:BUFFER + 24 * ROWS_BYTES] = bytes(24 * ROWS_BYTES)     # not-address: the game's cleared lines
                return m
            draw_scene([(poses[2], pages[0], col, 0, 0), (poses[9], pages[1], col + 8, 1, 1)], wiped)
            chk.frame = n = n + 1
        for off in (0, 21, 42):
            for col in (0, 9, 30, 31):
                if full():
                    break

                def shield(m, off=off, col=col):
                    m[SHIELD_STATE], m[SHIELD_STATE + 1], m[SHIELD_STATE + 2] = 1 + col % 3, 16 + 4 * col, off
                    return call(chk, m, SHIELD_DRAW)
                draw_scene([(poses[col % len(poses)], pages[col % 3], col, 0, 0)], shield)
                chk.frame = n = n + 1
        for frame, bal, bw, rcol in ((1, 4, 9, 12), (3, 0, 14, 2), (7, 20, 12, 24), (2, 10, 2, 8), (5, 6, 10, 16)):
            if full():
                break

            def referee(m, frame=frame, bal=bal, bw=bw, rcol=rcol):
                m[REF_COL], m[BAL_W], m[BAL_COL] = rcol, bw, bal
                m[REF_FRAME], m[REF_LAST] = frame, frame           # unchanged since the last picture: balloon and referee alone
                return call(chk, m, REF)
            draw_scene([(poses[frame], pages[0], rcol - 1 if rcol else 0, 0, 0), (poses[frame + 9], pages[1], rcol + 3, 1, 1),
                        (poses[frame + 20], pages[2], bal + 2, 0, 2)], referee)
            chk.frame = n = n + 1
        for _ in range(3):                  # nothing drawn: no sprite may stay
            if full():
                break
            draw_scene([])
            chk.frame = n = n + 1
            if chk.nx.sprites():
                chk.fail('sprites stay in an empty picture', (len(chk.nx.sprites()),))
        for k, (pc, R, m) in enumerate(states):
            chk.reset_picture()
            if pc != COPY and not full():
                chk.step(pc, R, m, speed=k % 4)
    except (IndexError, ValueError, KeyError) as e:
        chk.fail('the case could not run', (repr(e), n))
    if chk.seen.without:
        chk.fail('a figure without its sprite', (chk.seen.first,))
    UNIT_EX.clear()
    UNIT_EX.update(chk.ex)
    u = collections.Counter({k[:-1] + ' FAIL!': v for k, v in chk.c.items() if k.endswith('!')})
    u['unit cases'] = n
    u['unit copies'] = chk.c['copies']
    u['most sprites'] = chk.c['most sprites']
    return u


BALL_STATE = S('local.ball.state')
SHIELD_AT = 18, 88, 0             # a made-up shield whose blade reaches into the lines the balloon clears
SHIELD_STATE = S('local.shield.state')
NOP = b'\0'
NEGATIVES = (('the fighters are not noted', dict(poke={'neg_fight': NOP * 3})),
             ('the balls are not noted', dict(poke={'neg_ball': NOP * 3})),
             ('the shield is not noted', dict(poke={'neg_shield': NOP * 3})),
             ('the notes are not emptied', dict(poke={'neg_clear': NOP * 3})),
             ('the referee is not noted', dict(poke={'neg_ref': NOP * 3})),
             ('the referee is not cut out', dict(poke={'neg_cut': NOP * 3})),
             ('sprites of the picture before stay', dict(poke={'neg_off': NOP * 8})),
             ('patterns go into the half on show', dict(poke={'neg_bank': NOP * 3})),
             ('the attributes are not written', dict(poke={'neg_show': NOP * 10})),
             ('the fighters are still drawn to the screen', dict(poke={'neg_store': NOP * 3, 'neg_store2': NOP * 3})),
             ('the black suit takes the white suit\'s colours', dict(poke={('neg_block', 1): NOP})),
             ('a turned fighter is not turned', dict(poke={'neg_mirr': b'\x18'})),
             ('no second sprite over the right edge', dict(poke={'neg_wrap': b'\xc9\x00\x00'})),
             ('a hook loses IX', dict(poke={'neg_ix': b'\xdd\x21\x00\x00'})),
             ('one dot of one picture is left out', dict(lose=True)),
             ('a ball\'s ready picture loses a dot', dict(lose='ball')),
             ('the ball\'s picture byte is not noted where the game reads it', dict(poke={'neg_e': NOP * 3})))


def applied(patch, z80):
    from . import z80tonex as zt
    patch.apply(zt.Z80Snapshot(z80))
    return patch


def negative_patches(z80):
    return [(n, applied(Patch(**k), z80)) for n, k in NEGATIVES]


VIS_METHOD = 'every copy: the cells the build no longer draws, under one ink and one paper: the floor\'s own'


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : %s (fighters, balls and shield as ready-made sprites; only the fighters\' two stores left out)' % GAME)
    ok, patch = build(z80, out, name, say)
    say('Pictures  : %d in %d patterns, at most %d sprites a fighter' % (patch.art.count, len(patch.art.patterns), patch.art.most))
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        toggles = figoutline.toggle_on(name + '_outline.nex')
        toggles[MENU_SUITS] = {'logic': False, 'what': WHAT_SUITS, 'default': name + '_suits.nex', 'loading': None, 'colours': {}}
        toggles[MENU_BLINK] = {'logic': False, 'what': WHAT_BLINK, 'default': name + '_blink.nex', 'loading': None, 'colours': {}}
        json.dump({'default': name + '_sprites.nex', 'plain': name + '.nex', 'colours': {}, 'toggles': toggles, 'other': []}, f, indent=1)
    quick = getattr(a, 'quick', None)
    for i, r in enumerate(list(a.rzx or [])):
        c, ex, states = verify(patch, r, stop=quick, collect=2)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['copies'] or not c['fighter draws']:
            fails['nothing checked'] = 1
        text = spritecheck.report(runchecks.RUN, verify.last.seen, declared='')
        if verify.last.seen.without or not verify.last.seen.figures:
            fails['figures without a sprite'] = verify.last.seen.without
        looks = lookcheck.own(runchecks.RUN, verify.last.own)
        visiblecheck.report(runchecks.RUN, VIS_METHOD, c['visible cells checked'], 0, 0,
                            'one ink and one paper in the whole play area: the sprites\' colours are fixed ones, not the cells\'')
        if verify.last.own.wrong or not verify.last.own.figures:
            fails['a figure is not drawn as the original draws it'] = 1
        u = unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('!')})
        say('Unit      : %d cases, every picture -> %s' % (u['unit cases'], 'PASS' if not any(k.endswith('!') for k in u) else 'FAIL %s' % dict(u)))
        say('Verify    : %s  %d frames; %s; %d sprite dots; most sprites %d, on a line %d; unknown pictures %d; %s -> %s' % (
            os.path.basename(str(r)), c['frames'], ', '.join('%d %s' % (c[k], k) for k in dict.fromkeys(NAMES.values()) if c[k]),
            c['sprite dots compared'], c['most sprites'], c['most sprites on a line'], c['draws of an unknown picture'], text,
            'IDENTICAL' if not fails else 'FAILED %s' % fails))
        say('            ' + pace_figures(verify.last.pairs))
        say('            ' + looks)
        for k, v in list(ex.items()) + list(UNIT_EX.items()):
            say('            %s: %s' % (k, str(v)[:300]))
        if not i:
            outcomes = {}
            for n, p in negative_patches(z80):
                bad = sorted(k for k in unit_tests(p, states, enough=3) if k.endswith('!'))
                outcomes[n] = bool(bad)
                say('Negative  : %s -> %s' % (n, 'caught (%s)' % bad[0][:-6] if bad else 'MISSED'))
            runchecks.negatives(runchecks.RUN, outcomes)
            say('Negative  : %d of %d caught' % (sum(outcomes.values()), len(outcomes)))
            ok = ok and all(outcomes.values())
        ok = ok and not fails
    if not a.rzx:
        say('Verify    : no recording: build only (a rebuild; the verify recipe replays the recording)')
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
