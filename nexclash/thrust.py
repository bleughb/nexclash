"""Thrust (Firebird, 1986, 48K) - engine 'thrust': ship, pod, shield and shots as hardware sprites over the unchanged
screen. Facts and decisions: games/thrust.md; hooks: asm/thrust_hooks.asm; places: docs/sites/thrust.json.

The game draws line art on the shown screen and tests the same pixels for crashes and hits, so no write and no test is
taken away. Eight hooks read the game's own variables (place, angle, held keys, shot records) and set 49 sprites whose lines
lie exactly on the game's; they write nothing in the game's memory. The pictures come from the user's file: its stroke
shapes, walked at build time.

Our addition: a Kempston joystick, chosen with K on the game's key screen or its high score page (kempston_tests()).

verify() plays the recording on the original. At every hook site the build's hook runs from the original's own state and must
end as the displaced code does (registers, R, all memory). After every redraw the lines of the sprites must be exactly
the pixels the game's own plotters drew, figure by figure.
"""
import collections
import copy
import hashlib
import json
import os

from . import figoutline, hooklib, hwaddr, joystick, runchecks, scenerypaint, seethrough, sitetable, tailplace, visiblecheck
from . import recolour as rc

NAME = 'thrust'
T = sitetable.load(NAME)
S = T.site
PASS, SCROLL, SCROLLED, REDRAWN = S('main.loop'), S('local.land.copy'), S('local.land.moved'), S('local.redrawn')
OWN, FOE, HIT = S('local.own.drawn'), S('local.enemy.drawn'), S('local.own.hit')
PODS, PODDED, WIPE, FREE, LOW = S('local.pod.drawn'), S('local.pod.done'), S('local.wipe'), S('local.free'), S('local.low.free')
SHIPS, POD, RING, RINGS = S('local.ship.pictures'), S('local.pod.shape'), S('local.shield.shape'), S('local.shield.table')
LOST, PODLOST, HELD, MID = S('local.lost'), S('local.pod.lost'), S('local.pod.held'), S('local.mid')
SHIPSWING, PODSWING, ANGLE, KEY = S('local.ship.swing'), S('local.pod.swing'), S('local.angle'), S('local.shield.key')
SHOTS, GUNS, ENEMY, WAY = S('local.shot.records'), S('local.enemy.count'), S('local.enemy.records'), S('local.land.way')
OWNREC = S('local.own.record')
SKY, ROUND, BEGIN = S('local.sky.colour'), S('local.round'), S('local.round.start')
KEYTABLE = S('local.key.table')
SHAPE, PLACE, TURN, SWINGS = S('local.shape.now'), S('local.ship.place'), S('local.shield.turn'), S('local.swings')
KEYCALL, KEYREAD, MENULINE, MENUKEY, PAGEKEY = (S('local.' + n) for n in ('key.call', 'key.read', 'menu.line', 'menu.key', 'page.key'))
KEYS, LASTKEY, LETTERS = S('local.keys.now'), S('local.last.key'), S('local.letters')
PAGE_BANK, PAT_BANK = 16, 17                         # not-address: Next banks: pages 32 (hooks), 33 (start-up), 34-35 (patterns)
REGS = 0x3880                                        # not-address: the start-up's register block, on 0xFF bytes of the ROM's copy
SLOT1 = 0x2000                                       # not-address: where the hook page is seen
LOW_END = 0x5C00                                     # not-address: the system variables
FREE_END = 0xC94A                                    # not-address: first byte of code after the hole of zeros
TAIL = 0x5B0F                                        # not-address: the start-up tail: the byte before it is the game's (level)
ANGLES, BASE = 24, 175                               # not-address: ship pictures; screen y = 175 - the game's
SITES = ((PASS, 'main.loop', 't_pass', 0xCD, PASS + 3), (SCROLL, 'local.land.copy', 't_copy', 0xCD, S('local.copy')),
         (SCROLLED, 'local.land.moved', 't_copied', 0xCD, S('local.guns')), (REDRAWN, 'local.redrawn', 't_drawn', 0xCD, S('local.own.move')),
         (OWN, 'local.own.drawn', 't_own', 0xCD, OWN + 3), (FOE, 'local.enemy.drawn', 't_enemy', 0xCD, FOE + 3),
         (HIT, 'local.own.hit', 't_hit', 0xCD, None), (PODS, 'local.pod.drawn', 't_pod', 0xCD, PODDED + 3),
         (PODDED, 'local.pod.done', 't_podded', 0xCD, PODDED + 3), (WIPE, 'local.wipe', 't_clear', 0xC3, None))
KSITES = ((MENULINE, 'local.menu.line', 't_menu'), (MENUKEY, 'local.menu.key', 't_poll'), (PAGEKEY, 'local.page.key', 't_start'))
#                                                    Kempston, our addition: the key screen and the high score page; the key read
#                                                    itself is patched by the hooks, only while Kempston is chosen
STICK = 'right', 'left', 'down', 'up', 'fire', 'button 2'                 # port 0x1F, bits 0-5
SPANS = {OWN: OWN + 3, FOE: FOE + 3, PODS: PODDED + 3, WIPE: None}       # a routine with hooks before and behind: where it is
#                                                                          over (None: back at its caller)
DOTS = [S('local.shot.pictures') + 96 * r + (96 if r > 2 else 0) + (96 if r > 5 else 0) + 8 * k for r in range(8)
        for k in (0, 1, 2, 4, 5, 6, 8, 9)]           # the 64 pictures of the ship's shot, end marks between them
KINDS = ('ship', 'pod', 'shield', 'own shot', 'enemy shot')      # palette offset = place
BODY = dict(zip(KINDS, (0xB4,) * 4 + (0xE0,)))       # RRRGGGBB at the start: level 1's yellow; enemy shots bright red
INKS = (0, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6)     # ship, pod, shield and own shots: the colour of the level's empty cells
FIGURES = tuple(['SHIP%d' % a for a in range(ANGLES)] + ['POD', 'SHIELD', 'SHOT', 'ENEMY', 'ABOVE', 'BELOW'])
LINE, INSIDE, EDGE = 1, 2, 3                         # not-address: palette entries
CMP = hooklib.CMP_R                                  # every register, R included
DEAD = 48                                            # not-address: dead stack under SP that the hooks use
INTERIORS = tuple(a + k for a, *_r in SITES for k in (1, 2) if a + k != WIPE + 2 and a != HIT)    # WIPE + 2 is its second instruction
PLAY_T = (64 + 24) * 224                             # not-address: T from the interrupt to the play area's first line
JOY = 'keys:left=A,right=S,up=I,down=M,fire=P'       # the keys the file starts with
VIS_METHOD = ('the colour cells under every sprite line pixel, against the cells of the original after each redraw: the hooks '
              'write no colour cell and the memory comparison holds the whole colour area')
VIS_ZERO = 'the game paints no colour for its figures: they wear the land\'s and the sky\'s cells, in the original too'
COLOURS = os.path.join(rc.HERE, 'docs', 'profiles', NAME + '_colours.json')
RECOLOUR = dict(game=NAME, output='sprites', colours='docs/profiles/%s_colours.json' % NAME, clear=True, figures=FIGURES,
                roles=dict(banks=(PAT_BANK,), body=LINE, inside=INSIDE, outline=EDGE),
                note='Key FIGURE:row:byte of its picture (32 x 32 pixels, the shots 16 x 16); nibbles index the figure\'s 16 '
                     'colours: 1 its line, 2 inside, 3 outline, 4-15 the Spectrum\'s; check = the 8 line pixels.')
scenery_map = scenerypaint.ula_map


def is_thrust(snap):
    """The detector: the unpatched game's bytes at every named site (machine included)."""
    return T.accepts(snap)


def load_profile():
    from . import enginekit
    return enginekit.load_profile(NAME)


# ---------------------------------------------------------------------------------------------
# Pictures: the game's own strokes
# ---------------------------------------------------------------------------------------------

def strokes(peek, a):
    """The pixels a stroke shape plots, from its first one: bit 0 down, bit 3 up, bit 1 left, bit 2 no step sideways; every
    step sideways has a length byte; 0xFF ends."""
    x = y = 0
    out = {(0, 0)}
    while True:
        a += 1
        d = peek(a)
        if d == 0xFF:                                # not-address: the end mark
            return out
        if d & 1:
            y += 1
            k = -1 if d & 2 else 0 if d & 4 else 1
        elif d & 8:
            y -= 1
            k = 0 if d == 12 else -1 if d & 2 else 1
        else:
            k = -1 if d & 2 else 1
        if k:
            a += 1
            x += k * peek(a)
        out.add((x, y))
        if len(out) > 400:
            raise ValueError('no end of the shape')


def _word(peek, a):
    return peek(a) | peek(a + 1) << 8


def shape(peek, name):
    """A figure's line pixels from its middle (the place the game keeps)."""
    if name == 'POD':
        return {(x, y - 5) for x, y in strokes(peek, POD)}
    if name == 'SHIELD':
        return {(x, y - 9) for x, y in strokes(peek, RING)}
    if name in ('SHOT', 'ENEMY'):
        return {(0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)}
    if name in ('ABOVE', 'BELOW'):                   # an enemy shot over the edge of the play area: the arm still on it
        return {(0, -1 if name == 'ABOVE' else 1)}
    p = _word(peek, SHIPS + 2 * int(name[4:]))
    dy = -peek(p + 1) if peek(p) == 1 else peek(p + 1)
    dx = peek(p + 3) if peek(p + 2) == 1 else -peek(p + 3)
    return {(x + dx, y + dy) for x, y in strokes(peek, p + 3)}


def closed(ink):
    """The pixels a line shape shuts in."""
    r = range(-17, 18)
    out, todo = set(), [(-17, -17)]
    while todo:
        p = todo.pop()
        if p in out or p in ink or p[0] not in r or p[1] not in r:
            continue
        out.add(p)
        todo += [(p[0] + 1, p[1]), (p[0] - 1, p[1]), (p[0], p[1] + 1), (p[0], p[1] - 1)]
    return {(x, y) for x in r for y in r} - out - set(ink)


def picture(peek, name, outline=True):
    """{(x, y) from the middle: palette entry}: the lines, the ship's and the pod's inside, the 1-pixel outline. The shield is
    a thin ring: open."""
    ink = shape(peek, name)
    body = ink | (closed(ink) if name == 'POD' or name.startswith('SHIP') else set())
    px = {p: INSIDE for p in body}
    px.update((p, LINE) for p in ink)
    if outline:
        px.update((p, EDGE) for p in figoutline.outline(body))
    return px


def grid(name):
    """-> (size, the middle's place in the picture, patterns)."""
    return dict.fromkeys(('SHOT', 'ENEMY', 'ABOVE', 'BELOW'), (16, 2, 1)).get(name, (32, 16, 4))


def patterns(peek, outline=True, cmap=None):
    """108 4-bit patterns of 128 bytes: four a figure (top left, top right, bottom left, bottom right), one a shot."""
    ent = rc.entries(cmap or {})
    data = bytearray()
    for name in FIGURES:
        size, mid, _n = grid(name)
        px = {(x + mid, y + mid): v for (x, y), v in picture(peek, name, outline).items()}
        if any(not (0 <= x < size and 0 <= y < size) for x, y in px):
            raise ValueError('%s does not fit its picture' % name)
        for y in range(size):
            for b in range(size // 8):
                e = ent.get('%s:%d:%d' % (name, y, b))
                if e and e[0] == sum(0x80 >> k for k in range(8) if px.get((8 * b + k, y)) == LINE):
                    for k in range(8):
                        if len(e) > 3 and e[3] & (0x80 >> k):
                            px.pop((8 * b + k, y), None)
                        elif e[2][k]:
                            px[8 * b + k, y] = e[2][k]
        for cy in range(0, size, 16):
            for cx in range(0, size, 16):
                for y in range(16):
                    for x in range(0, 16, 2):
                        data.append(px.get((cx + x, cy + y), 0) << 4 | px.get((cx + x + 1, cy + y), 0))
    return bytes(data)


def paint_figures(nex):
    """The pictures of a build as their patterns (figpaint), laid out as patterns() lays them."""
    out, n = {}, 0
    for name in FIGURES:
        size = grid(name)[0]
        count = (size // 16) ** 2
        out[name] = (size // 16, list(range(n, n + count)))
        n += count
    return out


def figure_blocks(nex):
    """The 16-colour block of each picture (nxcrassets): the kind it is, in KINDS' order."""
    kinds = dict(POD=1, SHIELD=2, SHOT=3, ENEMY=4, ABOVE=4, BELOW=4)
    return {name: kinds.get(name, 0) for name in FIGURES}


def graphics(peek):
    """The bytes the pictures come from, for the identity of a colour map."""
    out = bytearray(peek(SHIPS + k) for k in range(2 * ANGLES))
    for a in [POD, RING] + [_word(peek, SHIPS + 2 * k) for k in range(ANGLES)]:
        while len(out) < 4096:                       # not-address: a bound
            out.append(peek(a))
            a += 1
            if out[-1] == 0xFF and peek(a - 2) != 0xFF and len(out) > 4:     # not-address: a sign or the end mark
                break
    return bytes(out)


# ---------------------------------------------------------------------------------------------
# The build
# ---------------------------------------------------------------------------------------------

class Patch:
    name = 'Thrust ship, pod, shield and shots -> hardware sprites over the unchanged screen (hook page at slot 1)'
    hook_page_data = b''
    uses_printer_buffer = False
    keep_printer_buffer = True                       # NEXLOAD leaves its own bytes at 0x5B00-0x5BFF: the snapshot's go back
    ram_slot1_after_alt = True                       # the register block is read from a RAM copy of the ROM's upper half ...
    altrom = (SLOT1, SLOT1)                          # ... and alt ROM image 1 is Sinclair's with no byte of the build's; the
    slot1 = (2 * PAGE_BANK + 1, REGS)                # first hook's way out (the first wipe, before play) puts the ROM back
    tail_addr = TAIL

    def __init__(self, prof=None, outline=True, cmap=None, original=False):
        h = (prof or load_profile())['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.tramp, self.low, self.code = bytes.fromhex(h['tramp']), bytes.fromhex(h['low']), bytes.fromhex(h['page'])
        from .build import rom48
        self.page = bytes(rom48()[SLOT1:2 * SLOT1])  # what the start-up's page holds beside the register block
        if any(b != 0xFF for b in self.page[REGS - SLOT1:REGS - SLOT1 + 20]):
            raise ValueError('the register block would not sit on free bytes of the ROM')
        self.stub_extra, self.setup_call = bytes.fromhex(h['setup']), self.syms['setup']
        self.outline = outline
        if original:                                 # the option: no sprite shown, the game's own lines
            k = self.syms['original'] - SLOT1
            self.code = self.code[:k] + b'\x01' + self.code[k + 1:]
        self.cmap = cmap if cmap is not None else _load_map(rc.build_colours_path(COLOURS))
        if FREE + len(self.tramp) > FREE_END or LOW + len(self.low) > LOW_END:
            raise ValueError('trampolines too long')
        self.sites = [(a, T.expected(n)[:3], bytes((op,)) + self.syms[e].to_bytes(2, 'little')) for a, n, e, op, _b in SITES]
        self.sites += [(a, T.expected(n)[:3], b'\xCD' + self.syms[e].to_bytes(2, 'little')) for a, n, e in KSITES]
        self.sites += [(FREE, bytes(len(self.tramp)), self.tramp), (LOW, bytes(len(self.low)), self.low)]
        self.extra_banks = {}

    def menu_line(self):
        """{screen address: byte} of the line t_menu prints on the key screen (AT line, column, words, end), in the ROM's letters."""
        from .build import rom48
        k = self.syms['menu_line'] - LOW
        row, col = self.low[k + 1:k + 3]
        words = self.low[k + 3:self.low.index(0xFF, k)]                  # not-address: the end mark
        rom, at = rom48(), hwaddr.SCREEN + (row & 24) * 256 + (row & 7) * 32 + col
        return {at + x + 256 * y: rom[0x3C00 + 8 * ch + y] for x, ch in enumerate(words) for y in range(8)}   # not-address: ROM

    def live(self, mem):
        """[(address, the build's bytes)] in a state of the original: the key screen's code is the game's own data in play."""
        return [(a, new) for a, old, new in self.sites if a not in (MENULINE, MENUKEY) or bytes(mem[a:a + 3]) == old]

    def lines(self, m, waits=True):
        """The lines the build gives the scroll of a state (the hooks' own tables, and what pod and shield add), on a machine
        whose screen memory makes the CPU wait, as a 48K's does, or on one without waits."""
        a = self.syms['times' if waits else 'times_free'] - SLOT1 + m[WAY]
        return (self.code[a] | self.code[a + 1] << 8) + (130 if m[HELD] else 0) + (0 if m[KEY] else 60)

    def apply(self, snap):
        if snap.is128:
            raise ValueError('Thrust patch expects the 48K snapshot')
        n = hwaddr.BANK_SIZE
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])

        class View:                                  # the converter's snapshot has no machine field: a 48K view
            machine = '48K'
            memory = bytes(n) + bytes(ram)
        bad = T.check(View)
        if bad:
            raise ValueError('not the Thrust dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        self.pats = patterns(View.memory.__getitem__, self.outline, self.cmap)
        self.extra_banks = {PAGE_BANK: self.code.ljust(SLOT1, b'\0') + self.page, PAT_BANK: self.pats.ljust(n, b'\0')}
        for a, old, new in self.sites:
            cur = bytes(ram[a - n:a - n + len(old)])
            if cur != old:
                raise ValueError('unexpected code at %04X (%s, expected %s)' % (a, cur.hex(), old.hex()))
            ram[a - n:a - n + len(new)] = new
        for a, v in self.menu_line().items():        # the file starts with the key screen already drawn: our line on it too
            if ram[a - n]:
                raise ValueError('the key screen is not as expected at %04X' % a)
            ram[a - n] = v
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:n]), bytes(ram[n:2 * n]), bytes(ram[2 * n:])
        self.tail_place = None
        tailplace.place(self, snap)


def _load_map(path):
    from . import coloursheet as cs
    return cs.load(path) if os.path.exists(path) else {}


def colour_identity(peek):
    """What a colour map's keys mean and which stroke shapes they belong to."""
    return dict(schema=1, game=NAME, engine=NAME, keys='FIGURE:row:byte v1', geometry=None,
                inputs={'graphics': hashlib.md5(graphics(peek)).hexdigest()})


def recolour(nex, cmap):
    """A build of this engine with the colour map cmap: only the pattern bank changes."""
    banks = rc.banks(nex)
    p = Patch(cmap={})
    k = p.syms['original'] - SLOT1                   # the one byte an option changes
    if PAGE_BANK not in banks or PAT_BANK not in banks or bytes(banks[PAGE_BANK][:k]) != p.code[:k]:
        raise ValueError('not a Thrust sprite build of this version')
    ram = bytes(hwaddr.BANK_SIZE) + bytes(banks[5]) + bytes(banks[2]) + bytes(banks[0])
    outline = bytes(banks[PAT_BANK]).rstrip(b'\0') != patterns(ram.__getitem__, False, {}).rstrip(b'\0')
    out, changed = rc.splice(nex, {PAT_BANK: patterns(ram.__getitem__, outline, cmap).ljust(hwaddr.BANK_SIZE, b'\0')})
    return out, {'banks changed': changed}


# ---------------------------------------------------------------------------------------------
# What must be shown, from the game's variables (written apart from the hooks)
# ---------------------------------------------------------------------------------------------

def _signed(v):
    return -(v & 127) if v & 128 else v


def places(m, shots=True):
    """[(kind, figure name, x, y)] of every figure the game shows, back to front."""
    out = []
    x0, y0 = m[MID + 1], m[MID]
    sx, sy = x0, y0
    if m[HELD] == 1:
        p = _word(m.__getitem__, SHIPSWING)
        sx, sy = sx + _signed(m[p]), sy + _signed(m[p + 1])
    if not m[LOST] and not m[KEY] and m[TURN]:       # drawn every second pass: it blinks
        a = RINGS + 4 * m[ANGLE]
        up = -m[a + 1] if m[a] == 0xFF else m[a + 1]                         # not-address: the minus sign
        right = -m[a + 3] if m[a + 2] == 0xFF else m[a + 3]                  # not-address: the minus sign
        out.append(('shield', 'SHIELD', sx + right, BASE - (sy + up) + 9))
    if m[HELD] and not m[PODLOST]:
        p = _word(m.__getitem__, PODSWING)
        out.append(('pod', 'POD', x0 + _signed(m[p]), BASE - y0 - _signed(m[p + 1])))
    if not m[LOST]:
        out.append(('ship', 'SHIP%d' % m[ANGLE], sx, BASE - sy))
    out = [(k, n, x & 255, y & 255) for k, n, x, y in out]                   # not-address: byte sums
    return out + [p[:4] for p in shot_places(m)] if shots else out


def shot_places(m):
    """[(kind, figure name, x, y, record)] of the shots shown."""
    out = []
    for i in range(m[GUNS]):
        r = ENEMY + 18 * i
        if m[r + 4] and not m[r + 1] and not m[r + 3] and 1 <= m[r] < 254 and 3 <= m[r + 2] < 149:
            out.append(('enemy shot', 'ENEMY', m[r], 177 - m[r + 2], r))
    for i in range(4):
        r = SHOTS + 14 * i
        if m[r] and m[r + 1] and m[r + 12] < 32 and m[r + 13] < 19:
            g, a = _word(m.__getitem__, r + 6), _word(m.__getitem__, r + 8)
            rows = {k: m[g + k] for k in range(8) if m[g + k]}               # a cross cut at the cell's edges
            row = max(rows, key=lambda k: bin(rows[k]).count('1'))
            bit = next(8 - v.bit_length() for v in rows.values() if bin(v).count('1') == 1)
            out.append(('own shot', 'SHOT', (a & 31) * 8 + bit, (a >> 5 & 0xC0) | (a >> 2 & 0x38) | row, r))
    return out


def colours_ok(m, pal):
    """The palette's lines against the game's byte for this level's empty cells. -> what is wrong, or ''"""
    want = [INKS[m[SKY] & 7]] * 4 + [BODY['enemy shot']]
    got = [pal.get(16 * k + LINE) for k in range(5)]
    return '' if got == want else 'the level\'s colour not followed: %s, not %s' % (got, want)


def lit(m, x, y):
    """Does the colour cell at x, y show ink at all."""
    if not (0 <= x < 256 and 0 <= y < 192):
        return False
    a = m[hwaddr.ATTR + (y >> 3) * 32 + (x >> 3)]
    return a & 7 != a >> 3 & 7


def wanted(m, art, shots=True):
    """{kind: {(x, y): palette entry}} of the sprites: a figure's quarter is left out when the cell at its middle shows no
    ink."""
    out = collections.defaultdict(dict)
    for kind, name, x, y in places(m, shots):
        size, mid, n = grid(name)
        for (dx, dy), v in art[name].items():
            t = (x, y) if n == 1 else (x + (3 if dx >= 0 else -4), y + (3 if dy >= 0 else -4))
            if lit(m, *t) and 0 <= x + dx < 256 and 24 <= y + dy < 176:       # not-address: the play area
                out[kind][x + dx, y + dy] = v
    return out


# ---------------------------------------------------------------------------------------------
# The build as a machine
# ---------------------------------------------------------------------------------------------

class Model(hooklib.NextModel):
    """The Next as the hooks see it, with a RAM page at memory slot 1 while a hook has it there."""

    def __init__(self, sim, page):
        self.page, self.rom, self.paged = list(page), None, False
        self.clip, self.clipi, self.pal = [0, 255, 0, 191], 0, {}
        hooklib.NextModel.__init__(self, sim)

    def nextreg(self, reg, v):
        m = self.sim.memory
        if reg == 0x51:
            if v == 2 * PAGE_BANK and not self.paged:
                self.rom, m[SLOT1:2 * SLOT1] = m[SLOT1:2 * SLOT1], self.page
                self.paged = True
            elif v == 0xFF and self.paged:           # not-address: the ROM back
                self.page, m[SLOT1:2 * SLOT1] = m[SLOT1:2 * SLOT1], self.rom
                self.paged = False
            else:
                self.c['slot 1 set wrongly!'] += 1
        elif reg == 0x1C and v & 2:
            self.clipi = 0
        elif reg == 0x19:
            self.clip[self.clipi & 3] = v
            self.clipi += 1
        elif reg == 0x41:
            self.pal[self.nr.get(0x40, 0)] = v
        hooklib.NextModel.nextreg(self, reg, v)

    def shown_pixels(self):
        """{kind: {(x, y): palette entry}} of every visible sprite inside the clip window (the kind is the palette offset).
        ink: {kind: its line pixels}, also those under the outline of another sprite of the kind."""
        out, self.ink = collections.defaultdict(dict), collections.defaultdict(set)
        for a in self.attrs:
            if not a[3] & 0x80:
                continue
            x, y = a[0] + (a[2] & 1) * 256 - 32, a[1] - 32
            k = KINDS[a[2] >> 4] if a[3] & 0x40 and a[4] & 0x80 and a[2] >> 4 < 5 else 'no 4-bit sprite'
            for px, py, v in self._cells((a[3] & 63) * 256 + (128 if a[4] & 0x40 else 0)):
                if self.clip[0] <= x + px <= self.clip[1] and self.clip[2] <= y + py <= self.clip[3]:
                    if v == LINE:
                        self.ink[k].add((x + px, y + py))
                    out[k][x + px, y + py] = v
        return out

    def _cells(self, base):
        cache = self.__dict__.setdefault('cache', {})
        if base not in cache:                        # the patterns never change after the start-up
            cache[base] = [(2 * k + h, j, v) for j in range(16) for k in range(8) for h in (0, 1)
                           for v in [self.pattern[base + 8 * j + k] >> (0 if h else 4) & 15] if v]
        return cache[base]


class Twin:
    """The build's machine: the hooks run on it from a state of the original."""

    def __init__(self, patch, mem, regs):
        from .sk import _rw_simulator
        self.patch = patch
        self.mem = list(mem)
        self.sim = _rw_simulator()(self.mem, dict())
        self.R = self.sim.registers
        self.R[:] = list(regs)[:len(self.R)]
        self.nx = Model(self.sim, patch.code.ljust(SLOT1, b'\0'))
        self.setup(patterns(self.mem.__getitem__, patch.outline, patch.cmap))

    def setup(self, pats):
        """The start-up routine itself, its pattern page switches played by a memory swap."""
        m, R, nx = self.mem, self.R, self.nx
        keep, save = m[:], list(R)
        code, org = self.patch.stub_extra, self.patch.setup_call
        m[org:org + len(code)] = list(code)
        bank = pats.ljust(hwaddr.BANK_SIZE, b'\0')
        old = nx.nextreg

        def nextreg(reg, v):
            if reg == 0x53 and v in (2 * PAT_BANK, 2 * PAT_BANK + 1):
                m[0x6000:0x8000] = list(bank[(v & 1) * 8192:(v & 1) * 8192 + 8192])          # not-address: slot 3 in set-up
            else:
                old(reg, v)
        from . import z80n
        z80n.install(self.sim, nextreg)
        R[12] = 0xBFF0                               # not-address: any stack outside the code
        hooklib.call(self.sim, org)
        z80n.install(self.sim, old)
        m[:] = keep
        t = R[25]
        R[:] = save
        R[25] = nx.t_last = t

    def waits(self, v=None):
        """What the hooks measured about the screen's memory (1 waits, 2 none, 0 not yet); v: set it."""
        a = self.patch.syms['V_WAITS'] - SLOT1
        if v is not None:
            self.nx.page[a] = v
        return self.nx.page[a]

    def load(self, mem, regs, line=None):
        """The original's state, the build's own bytes on top."""
        m, R, nx = self.mem, self.R, self.nx
        m[hwaddr.SCREEN:] = mem[hwaddr.SCREEN:]
        for a, new in self.patch.live(mem):
            m[a:a + len(new)] = new
        t = R[25]
        R[:] = regs
        R[25] = nx.t_last = t
        if line is not None:
            nx.real = float(line * nx.t_line)

    def run(self, ends, limit=400000, interrupt=None):
        """From PC to one of ends. interrupt: the ROM's handler is entered after that many instructions. -> reached"""
        R, m, ops = self.R, self.mem, self.sim.opcodes
        n = 0
        while True:
            ops[m[R[24]]]()
            n += 1
            if n == interrupt and R[26]:
                sp = (R[12] - 2) & 0xFFFF            # not-address: a push
                m[sp], m[sp + 1] = R[24] & 255, R[24] >> 8
                back, R[12], R[24], R[26] = R[24], sp, 0x38, 0     # not-address: the IM 1 vector
                while not (R[24] == back and R[12] == sp + 2):
                    ops[m[R[24]]]()
            if R[24] in ends:
                return True
            if n > limit:
                return False


def displaced(a, back, mem, regs):
    """The original's state after the instructions a hook displaces: (memory writes {address: byte}, registers)."""
    r = list(regs)
    sp, w = r[12], {}
    m1 = 1
    if a in (PASS, PODDED):
        r[0] = mem[LOST if a == PASS else S('local.frames.low')]
    else:
        w = {sp - 2: (a + 3) & 255, sp - 1: (a + 3) >> 8}
        r[12] = sp - 2
    r[24] = back
    r[15] = r[15] & 0x80 | (r[15] + m1) & 0x7F
    return w, r


def compare(tw, a, back, mem, regs):
    """The build's state after a hook against displaced(): [problems]."""
    return same(tw, mem, *displaced(a, back, mem, regs))


def beside(tw, a, mem, regs):
    """One of SPANS from the same state: the original's code, run here, against the build's. -> [problems]"""
    from .simpool import machine
    from .sk import _rw_simulator
    sim = machine(_rw_simulator(), list(mem), regs, slot='thrust beside')
    m, R = sim.memory, sim.registers
    end = SPANS[a] or mem[regs[12]] | mem[regs[12] + 1] << 8
    n = 0
    while R[24] != end or n == 0:
        sim.opcodes[m[R[24]]]()
        n += 1
        if n > 400000:
            return ['the original does not come back']
    if not tw.run((end,)):
        return ['no way back']
    return same(tw, list(m), {}, list(R))


def same(tw, mem, w, r):
    """The build's state against the original's memory mem with the writes w, and registers r: [problems]."""
    m, R = tw.mem, tw.R
    bad = ['register %d is %02X, the original has %02X' % (i, R[i], r[i]) for i in tuple(CMP) + (24, 26) if R[i] != r[i]]
    want = mem[hwaddr.SCREEN:]
    for p, new in tw.patch.live(mem):
        want[p - hwaddr.SCREEN:p - hwaddr.SCREEN + len(new)] = new
    for p, v in w.items():
        want[p - hwaddr.SCREEN] = v
    sp = r[12] - hwaddr.SCREEN
    want[sp - DEAD:sp] = m[r[12] - DEAD:r[12]]
    if m[hwaddr.SCREEN:] != want:
        k = next(i for i in range(len(want)) if m[hwaddr.SCREEN + i] != want[i])
        bad.append('memory %04X is %02X, the original has %02X' % (k + hwaddr.SCREEN, m[k + hwaddr.SCREEN], want[k]))
    if tw.nx.paged:
        bad.append('the hook page is still at slot 1')
    return bad


# ---------------------------------------------------------------------------------------------
# The replay
# ---------------------------------------------------------------------------------------------

# where the game's plotters write a figure's pixel, and where one of them starts or gives up: the picture the original shows
DRAWS = {S('local.draw.' + n): k for n, k in (('ship', 'ship'), ('shield', 'shield'), ('pod', 'pod'), ('shot', 'own shot'),
                                               ('enemy.top', 'enemy shot'), ('enemy.row', 'enemy shot'), ('enemy.low', 'enemy shot'))}
MASK_B = S('local.draw.enemy.row')                   # the one store whose mask is in B, not C
STARTS = {S('local.start.' + n): k for n, k in (('ship', 'ship'), ('shield', 'shield'), ('pod', 'pod'), ('walk', 'own shot'),
                                                 ('none', 'own shot'), ('enemy', 'enemy shot'))}
SHOT_NEW = {S('local.start.one.shot'), S('local.start.one.enemy')}
SHOT_FAIL = {S('local.hit.enemy'): 'enemy shot', S('local.hit.shot'): 'own shot'}
UNSEEN = S('local.unseen.enemy')
DRAWN = S('local.drawn')


def _pixels(R, lit_mask):
    a = R[6] << 8 | R[7]
    return {((a & 31) * 8 + k, (a >> 5 & 0xC0) | (a >> 8 & 7) | (a >> 2 & 0x38)) for k in range(8) if lit_mask & (0x80 >> k)}


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """The recording on the original; at every site the hook beside the displaced code; after every redraw the sprites' lines
    against the pixels the game's plotters drew. -> (Counter, examples[, states])."""
    from .simrun import play_rzx
    c = collections.Counter()
    ex = collections.defaultdict(list)
    sites = {a: (e, back) for a, _n, e, _op, back in SITES}
    names = {a: n for a, n, *_r in SITES}
    inter = set(INTERIORS)
    watch = {WIPE + 2, MENUKEY, PAGEKEY} | set(sites) | set(DRAWS) | set(STARTS) | SHOT_NEW | set(SHOT_FAIL) | {DRAWN, UNSEEN} | inter
    states = []

    class H:
        def __init__(h):
            h.R = h.mem = h.tw = None
            h.frame, h.t0, h.t_scroll, h.fresh = 0, 0, None, None
            h.drawn = {k: set() for k in KINDS}
            h.shot, h.unseen, h.wait, h.end = set(), [], None, None

        def on_sim(h, sim):
            c['segments'] += 1
            m = sim.memory
            h.R, h.mem = sim.registers, m.m if hasattr(m, 'm') else m
            h.tw = Twin(patch, h.mem, h.R)

        def on_desync(h, *a):
            h.fail('replay desynchronised', a[:2])

        def on_frame(h, n):
            h.frame = n
            if h.R is not None:
                h.t0 = h.R[25]
            if progress and n % 1000 == 0:
                progress(n, c)

        def fail(h, k, info=()):
            c[k + '!'] += 1
            if len(ex[k]) < 5:
                ex[k].append((h.frame,) + tuple(info))

        def before(h, pc):
            if h.wait and (pc == 0x38 or pc == h.end):                           # not-address: the interrupt handler
                h.span_done(pc)
            if pc not in watch:
                return
            if pc in (MENUKEY, PAGEKEY):             # for kempston_tests: the two screens where it is chosen, as they are
                if collect and not any(s[0] == pc for s in states):
                    states.append((pc, h.mem[:], list(h.R)))
                return
            if pc == WIPE + 2:                       # met only right after the first instruction: no jump to it
                c['second instruction of the wipe'] += 1
                if c['second instruction of the wipe'] != c['local.wipe'] + 1:
                    h.fail('jump into a patched instruction', (hex(pc),))
            elif pc in inter:
                h.fail('jump into a patched instruction', (hex(pc),))
            elif pc in DRAWS:
                k = DRAWS[pc]
                px = _pixels(h.R, h.R[2 if pc == MASK_B else 3])
                if k in KINDS[3:]:
                    h.shot |= px
                h.drawn[k] |= px
            elif pc in STARTS:
                h.drawn[STARTS[pc]] = set()
                if STARTS[pc] == 'enemy shot':
                    h.unseen = []
            elif pc == UNSEEN:
                h.unseen.append(h.R[8] << 8 | h.R[9])
            elif pc in SHOT_NEW:
                h.shot = set()
            elif pc in SHOT_FAIL:                    # a shot that hits is taken off again
                h.drawn[SHOT_FAIL[pc]] -= h.shot
            elif pc == DRAWN:
                h.check()
            else:
                h.site(pc)

        def span(h, pc):
            """A routine with its two hooks, run on the twin to its end; the original gets there by itself."""
            tw, t = h.tw, h.R[25] - h.t0
            tw.load(h.mem, h.R, (248 + t // 224) % 312)                  # not-address: the beam's line, as in site()
            tw.nx.nr[7] = 0
            tw.waits(1)
            end = SPANS[pc] or h.mem[h.R[12]] | h.mem[h.R[12] + 1] << 8
            r0 = tw.nx.now()
            if not tw.run((end,)):
                h.fail('the hook does not come back', (names[pc],))
                return
            cost = tw.nx.now() - r0
            r = h.R[8] << 8 | h.R[9]                 # an enemy shot outside the play area is moved and not drawn
            h.seen = pc != FOE or not h.mem[r + 1] and not h.mem[r + 3] and 3 <= h.mem[r + 2] < 0x98                # not-address
            h.wait, h.end, h.cost, h.t_span, h.irq = pc, end, cost, h.frame * 69888 + h.R[25], False
            if pc != WIPE:
                h.fresh = pc
            if tw.nx.nr[7] & 3:
                h.fail('speed after %s' % names[pc])
            if pc == WIPE:
                if tw.nx.visible():
                    h.fail('sprites left shown on a wiped screen')
                h.drawn = {k: set() for k in KINDS}
                h.fresh = None

        def span_done(h, pc):
            if pc == 0x38 and h.end != pc:           # not-address: the interrupt handler
                h.irq = True
                return
            tw, at, h.wait = h.tw, h.wait, None
            c[names[at]] += 1
            n = names[at]
            c['T of %s, original (report)' % n] += h.frame * 69888 + h.R[25] - h.t_span          # not-address: T a frame
            c['T of %s, build (report)' % n] += int(h.cost)
            c['worst T of %s, build (report)' % n] = max(int(h.cost), c['worst T of %s, build (report)' % n])
            mem, regs = h.mem, list(h.R)
            if h.irq:                                # the ROM's handler ran in the original: its variables and R are its own
                c['routines with an interrupt in them: system variables and R not compared (report)'] += 1
                mem = mem[:]
                mem[hwaddr.SYSVARS:hwaddr.SYSVARS + 0xB6] = tw.mem[hwaddr.SYSVARS:hwaddr.SYSVARS + 0xB6]       # not-address
                regs[15] = tw.R[15]
                if at == PODS:                       # A is the frame counter itself
                    regs[0] = tw.R[0]
            for b in same(tw, mem, {}, regs)[:3]:
                h.fail('after %s: %s' % (n, b.split(' is ')[0]), (b,))
            if at in (OWN, FOE) and h.seen:          # that shot's sprite is where the game has it
                r = h.R[8] << 8 | h.R[9] if at == FOE else _word(h.mem.__getitem__, OWNREC)
                want = [(x, y) for k, _n, x, y, q in shot_places(h.mem) if q == r and lit(h.mem, x, y)]
                n = 12 + (r - ENEMY) // 18 if at == FOE else 45 + (r - SHOTS) // 14              # not-address: sprite numbers
                a = tw.nx.attrs[n]
                got = [(a[0] + 256 * (a[2] & 1) - 30, a[1] - 30)] if a[3] & 0x80 else []        # not-address: 9 bits
                if want != got:
                    h.fail('a shot\'s sprite after %s' % names[at], (hex(r), want, got))

        def site(h, pc):
            if pc in SPANS:
                return h.span(pc)
            if h.wait or pc == HIT:                  # inside such a routine: its own twin ran it
                return
            e, back = sites[pc]
            tw, nx = h.tw, h.tw.nx
            t = h.R[25] - h.t0
            now = h.frame * 69888 + t                # not-address: T a frame
            line = (248 + t // 224) % 312            # not-address: the beam's line, from the interrupt at line 248
            tw.load(h.mem, h.R, line)
            if pc == REDRAWN and h.t_scroll:         # the game's own work since the copy's hook ran at 28 MHz
                nx.nr[7] = 3
                nx.real = h.t_scroll[1] + (now - h.t_scroll[0]) / nx.fast
            elif pc == SCROLLED:
                nx.nr[7] = 3
            else:
                nx.nr[7] = 0
            if collect and len([s for s in states if s[0] in sites]) < collect and c[names[pc]] % 400 == 5:
                states.append((pc, h.mem[:], list(h.R)))
            tw.waits(1)                              # the recording's times are those of a real 48K: its memory waits
            r0 = nx.now()
            if not tw.run((back,)):
                h.fail('the hook does not come back', (names[pc],))
                return
            cost = nx.now() - r0
            c[names[pc]] += 1
            for b in compare(tw, pc, back, h.mem, h.R)[:3]:
                h.fail('after %s: %s' % (names[pc], b.split(' is ')[0]), (b,))
            speed = nx.nr[7] & 3
            if speed != (3 if pc in (SCROLL, SCROLLED) else 0):
                h.fail('speed after %s' % names[pc], (speed,))
            if nx.c['slot 1 set wrongly!']:
                h.fail('slot 1 set wrongly')
            end = nx.line()
            if pc == PASS:
                c['T of %s (report)' % names[pc]] += int(cost)
                c['worst T of %s (report)' % names[pc]] = max(int(cost), c['worst T of %s (report)' % names[pc]])
            if pc == PASS and t + cost > PLAY_T:
                c['passes that set the sprites after the beam came to the play area (report)'] += 1
            if pc == SCROLL:
                h.t_scroll = (now, nx.now(), r0)
                if h.mem[WAY + 1] and not 176 <= end <= 209:             # not-address: lines
                    h.fail('the copy starts with the beam on the play area', (end,))
            elif pc == SCROLLED:
                back_t = h.t_scroll[1] + (now - h.t_scroll[0]) / nx.fast if h.t_scroll else 0
                if not (176 <= int(back_t // 224) % 312 or int(back_t // 224) % 312 < 24):       # not-address: lines
                    c['scrolls not over before the beam is back (report)'] += 1
            elif pc == REDRAWN and h.t_scroll:
                mine, its = nx.now() - h.t_scroll[2], now - h.t_scroll[0]
                c['scrolls timed'] += 1
                c['T of the scrolls, build (report)'] += int(mine)
                c['T of the scrolls, original (report)'] += int(its)
                c['way %d: T of the original (report)' % h.mem[WAY]] += int(its)
                c['way %d: scrolls (report)' % h.mem[WAY]] += 1
                h.t_scroll = None
                if not 0.85 < mine / its < 1.35:
                    c['scrolls more than a sixth off the original\'s time (report)'] += 1
            h.fresh = pc

        def check(h):
            if h.fresh is None:
                return
            m, nx = h.mem, h.tw.nx
            c['redraws compared'] += 1
            nx.shown_pixels()
            why = colours_ok(m, nx.pal)
            if why:
                h.fail('colour', (why,))
            c['redraws in colour %d (report)' % (m[SKY] & 7)] += 1
            for k in KINDS:
                mine = nx.ink[k]
                its = h.drawn[k]
                if k == 'ship' and m[LOST]:          # a lost ship: erased by the game before its next picture
                    its = set()
                if k == 'pod' and (m[PODLOST] or not m[HELD]):
                    its = set()
                if k == 'shield' and (m[LOST] or m[KEY]):
                    its = set()
                its = {p for p in its if lit(m, *p) and 24 <= p[1] < 176}        # not-address: the play area
                if k in KINDS[3:]:                   # the game cuts a shot at the edges of its cell (an enemy's at the sides
                    cut = {(x, y) for x, y in mine - its         # only); the sprite is whole
                           if (x - 1, y) in its and x & 7 == 0 or (x + 1, y) in its and x & 7 == 7
                           or k == 'own shot' and ((x, y - 1) in its and y & 7 == 0 or (x, y + 1) in its and y & 7 == 7)}
                    c['shot pixels the original cuts off (report)'] += len(cut)
                    its |= cut
                    if its - mine:                   # taken off the screen since (its gun destroyed): the screen says so
                        a = m[hwaddr.SCREEN:hwaddr.ATTR]
                        its -= {(x, y) for x, y in its - mine
                                if not a[(y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | x >> 3] & (0x80 >> (x & 7))}
                if k == 'enemy shot' and mine - its:     # one the land has taken over the edge: the game does not erase it, its
                    a = m[hwaddr.SCREEN:hwaddr.ATTR]                                    # sprite stays on what is left
                    left = {(x, y) for x, y in mine - its if a[(y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | x >> 3] & (0x80 >> (x & 7))}
                    c['enemy shot pixels left on the edge by the game (report)'] += len(left)
                    its |= left
                if mine != its:
                    d = sorted(mine ^ its)
                    h.fail('%s: the sprite\'s lines are not the game\'s' % k, (len(mine), len(its), d[:3], hex(h.fresh)))
                c['line pixels compared'] += len(its)
                c['%s: pixels' % k] += len(its)
                c['visible colour cells checked'] += len({(x >> 3, y >> 3) for x, y in mine})
            c['redraws with %d sprites (report)' % len(nx.visible())] += 1

    h = H()
    c['frames'] = play_rzx(rzx_path, h, stop=stop)
    return (c, dict(ex), states) if collect else (c, dict(ex))


# ---------------------------------------------------------------------------------------------
# The raster: what the beam meets, line by line, in the build playing by itself
# ---------------------------------------------------------------------------------------------

def raster(patch, state, keys='', frames=100, phase=270, ways=None):
    """The build plays on from a state of the recording (memory, registers at the main loop) with keys held. Each line of the
    play area is looked at when the beam comes to it: a sprite's line pixel with none of the game's under it, or a pixel of
    ship, pod or shot the game has drawn with no sprite over it, is a figure seen in two places or in the land's colour.
    phase: the video line the run starts at. -> Counter ({(what, kind): frames}, 'frames', and the first ones in .first)"""
    from .machine import KEYPOS
    mem, regs = state
    tw = Twin(patch, mem, regs)
    tw.load(mem, regs, phase)
    tw.waits(2)                                      # this model's memory makes no waits
    m, R, nx, ops = tw.mem, tw.R, tw.nx, tw.sim.opcodes
    raster.mem, raster.pal = m, nx.pal               # for a look after a run
    held = {}
    for k in keys:
        row, col = KEYPOS[k][:2]                     # the port's high byte, the bit
        held[row] = held.get(row, 0) | 1 << col
    plain = nx.read_port

    def read(regs_, port):
        if port & 1:
            return plain(regs_, port)
        v = 0xFF                                     # not-address: no key
        for row, bits in held.items():
            if not port >> 8 & ~row & 0xFF:          # not-address: the half rows asked for
                v &= ~bits
        return v
    nx.read_port = read
    tw.sim.set_tracer(nx)
    out = collections.Counter()
    out.first = []
    figs, rows, version = {}, {}, [None]
    watch = set(DRAWS) | set(STARTS) | SHOT_NEW | {SCROLLED, WIPE}
    wiped = None

    def who(pc, k):
        return (k, R[8] << 8 | R[9]) if k == 'enemy shot' else (k, _word(m.__getitem__, OWNREC)) if k == 'own shot' else (k, 0)

    def sprites():
        v = bytes(b for a in nx.attrs[:49] for b in a)                   # not-address: the build's sprites
        if v != version[0]:
            version[0] = v
            rows.clear()
            for a in nx.attrs[:49]:                  # not-address: as above
                if a[3] & 0x80:
                    x, y = a[0] + (a[2] & 1) * 256 - 32, a[1] - 32
                    for px, py, c in nx._cells((a[3] & 63) * 256 + (128 if a[4] & 0x40 else 0)):
                        rows.setdefault(y + py, []).append((KINDS[a[2] >> 4], x + px, c, y))

    def look(y):
        sprites()
        base = hwaddr.SCREEN + ((y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2)
        ink = lambda x: 0 <= x < 256 and m[base + (x >> 3)] >> (7 - (x & 7)) & 1
        here = rows.get(y, ())
        cover = {x for _k, x, _c, _y in here}
        for k, x, c, top in here:
            if c != LINE or not 0 <= x < 256 or ink(x):
                continue
            if k in KINDS[3:] and (x & 7 in (0, 7) or y & 7 in (0, 7) or ink(x - 1) or ink(x + 1)):
                continue                             # an arm the game cuts at its cell's edge
            note('a sprite beside its picture', k, y, x)
        for (k, r), px in figs.items():
            if k in KINDS[3:] and not (m[r + 4] and not m[r + 1] and not m[r + 3] if k == 'enemy shot' else m[r]):
                continue                             # over: what the game leaves of it on the screen is the land's
            for x, yy in px:
                if yy == y and x not in cover and ink(x) and lit(m, x, y):
                    note('the game\'s own picture bare', k, y, x)

    few = collections.defaultdict(list)

    def note(what, k, y, x):
        few[what, k].append((y, x))

    def settle():
        """A frame is over. The tether takes a pixel or two out of the pod's and the ship's lines where they meet, in the
        original too: from 5 pixels on it is the figure."""
        for (what, k), at in few.items():
            if out['frames'] > 1 and len(at) >= (1 if k in KINDS[3:] else 5):          # the first two: a made-up pod is not drawn yet
                out[what, k] += 1
                if out[what, k] < 5:
                    out.first.append((out['frames'], what, k, len(at), at[0]))
        few.clear()
    line = int(nx.now() // 224)
    irq = (line - 248) // 312                        # not-address: the interrupt at line 248 of 312
    while out['frames'] < frames:
        pc = R[24]
        if pc in watch:
            if pc in DRAWS:
                figs.setdefault(who(pc, DRAWS[pc]), set()).update(_pixels(R, R[2 if pc == MASK_B else 3]))
            elif pc == WIPE:                         # looked at for two frames more; then other things stand there
                wiped = out['frames'] + 2
            elif pc == SCROLLED:                     # the land has moved, and with it all that is drawn on it
                way = m[WAY]
                dx, dy = 8 * ((way >> 1 & 1) - (way >> 4 & 1)), 8 * ((way >> 2 & 1) - (way >> 3 & 1))
                for k in figs:
                    figs[k] = {(x + dx, y + dy) for x, y in figs[k]}
                if ways is not None:
                    ways[way] += 1
            elif pc in SHOT_NEW:
                figs[who(pc, 'own shot' if pc == S('local.start.one.shot') else 'enemy shot')] = set()
            elif STARTS[pc] in KINDS[:3]:
                figs[STARTS[pc], 0] = set()
        if m[pc] == 0x76:                            # not-address: HALT: on to the interrupt, the lines between looked at
            now = int(nx.now() // 224)
            nx.real += ((irq + 1) * 312 + 248 - now) * 224               # not-address: as above
            R[24] = pc + 1
        else:
            ops[m[pc]]()
        t = int(nx.now() // 224)
        while line < t:
            line += 1
            y = line % 312
            if 24 <= y < 176:                        # not-address: the play area
                look(y)
            if (line - 248) // 312 > irq:            # not-address: as above
                irq += 1
                settle()
                out['frames'] += 1
                if wiped == out['frames']:
                    figs.clear()
                if R[26]:                            # lost with interrupts off, as on the machine
                    sp = R[12] - 2
                    m[sp], m[sp + 1] = R[24] & 255, R[24] >> 8
                    R[12], R[24], R[26] = sp, 0x38, 0                    # not-address: the IM 1 vector
    return out


def rasters(patch, states, frames=90):
    """raster() from every state of play collected, with the keys held that the state's own key table names: fire alone, thrust
    and fire, a turn with both; the same with the pod on its line."""
    from .machine import KEYPOS
    all_ = collections.Counter()
    all_.first = []
    for n, (_pc, mem, regs) in enumerate([s for s in states if s[0] == PASS][:3]):
        for held in (0, 1):
            m = list(mem)
            m[HELD] = m[HELD] or held
            names = {}
            for i, key in enumerate(('thrust', 'left', 'right', 'shield', 'fire')):
                row, turns = m[KEYTABLE + 2 * i], m[KEYTABLE + 2 * i + 1]
                names[key] = next((k for k, v in KEYPOS.items() if v[:2] == (row, turns - 1)), None)
            for keys in (('fire',), ('thrust', 'fire'), ('left', 'thrust', 'fire')):
                got = raster(patch, (m, regs), [names[k] for k in keys if names[k]], frames, 270 + n)             # not-address
                all_.update(got)
                all_.first += got.first
    return all_


def rounds(patch, states, which=(1, 2, 3, 4, 5, 6, 13)):
    """The build begins each round by itself (six levels, six colours; 13: unlit land): the lines' colour must be the ink the
    screen has under the ship, and the game's byte. -> [(round, colour, what is wrong)]"""
    _pc, mem, regs = next(s for s in states if s[0] == PASS)
    out = []
    for n in which:
        m, r = list(mem), list(regs)
        m[ROUND], r[24] = n, BEGIN
        raster(patch, (m, r), (), ROUND_FRAMES)
        m = raster.mem
        ship = [p for p in places(m) if p[0] == 'ship']
        cell = m[hwaddr.ATTR + (ship[0][3] >> 3) * 32 + (ship[0][2] >> 3)] if ship and m[ROUND] == n else 0
        why = colours_ok(m, raster.pal) or ('' if cell and INKS[cell & 7] == raster.pal[LINE] and not cell & 0x40 else 'the ship\'s cell is %02X' % cell)
        out.append((n, cell & 7, why))
    return out


# ---------------------------------------------------------------------------------------------
# Unit tests: what a recording need not reach
# ---------------------------------------------------------------------------------------------

def _plotted(mem, regs, entry, a):
    """The pixels one of the original's plotters puts on an empty screen."""
    from .simpool import machine
    from .sk import _rw_simulator
    m = list(mem)
    m[hwaddr.SCREEN:hwaddr.ATTR] = [0] * hwaddr.SCREEN_SIZE
    sim = machine(_rw_simulator(), m, regs, slot='thrust plot')
    sim.registers[0] = sim.registers[2] = a          # the pod's plotter copies A to B itself
    sim.registers[12] = 0xBFF0                       # not-address: any stack outside the code
    hooklib.call(sim, entry)
    out = set()
    for i in range(hwaddr.SCREEN_SIZE):
        v = sim.memory[hwaddr.SCREEN + i]
        if v:
            out |= {((i & 31) * 8 + k, (i >> 5 & 0xC0) | (i >> 8 & 7) | (i >> 2 & 0x38)) for k in range(8) if v & (0x80 >> k)}
    return out


def _made_up(mem, n, rnd):
    """A state of play the recording need not hold: every angle, place, swing, shot table and colour field."""
    m = list(mem)
    m[ANGLE] = n % ANGLES
    m[MID], m[MID + 1] = rnd.randrange(24, 134), rnd.randrange(34, 222)
    m[HELD], m[PODLOST], m[LOST] = int(n % 3 > 0), int(n % 11 == 5), int(n % 7 == 6)
    for p in (SHIPSWING, PODSWING):
        a = SWINGS + 2 * rnd.randrange(140)          # the game's own swing table
        m[p], m[p + 1] = a & 255, a >> 8
    m[KEY], m[TURN], m[SKY] = int(n % 4 > 1), int(n % 5 != 3), 1 + n % 7
    m[GUNS] = (3, 6, 15, 21, 27, 33)[n % 6]
    alive = 0
    for i in range(m[GUNS]):
        r = ENEMY + 18 * i
        on = alive < 8 and rnd.random() < 0.4
        alive += on
        m[r:r + 10] = [rnd.choice((0, 1, 253, 254, rnd.randrange(256))), int(rnd.random() < 0.1),
                       rnd.choice((2, 3, 148, 149, rnd.randrange(152))), 0xFF * int(rnd.random() < 0.1), int(on)] + m[r + 5:r + 10]
        m[r + 14:r + 18] = m[r:r + 4] if rnd.random() < 0.2 else [m[r], 0, (m[r + 2] + 3) & 0xFF, 0]     # not-address
    for i in range(4):
        r = SHOTS + 14 * i
        g, col, row = rnd.choice(DOTS), rnd.randrange(32), rnd.randrange(19)
        a = hwaddr.SCREEN + ((row + 3 & 24) << 8) + ((row + 3 & 7) << 5) + col
        m[r], m[r + 1] = int(rnd.random() < 0.8), rnd.randrange(3)
        m[r + 6:r + 10] = [g & 255, g >> 8, a & 255, a >> 8]
        m[r + 12], m[r + 13] = rnd.choice((col, col, 32, 255)), rnd.choice((row, row, 19, 254))
    kind = n % 5
    for i in range(hwaddr.ATTR_SIZE):                # one colour, mixed cells, unlit land in patches or everywhere
        m[hwaddr.ATTR + i] = (6, rnd.choice((2, 0x44, 7, 0x73)), rnd.choice((5, 0x40)), 0x40 if (i >> 2) % 3 else 6,
                              rnd.choice((0, 0x40, 0x3F, 0x12)))[kind]
    return m


def unit_tests(patch, states, neg=True, cases=120):
    """Made-up states on every hook at every speed; the original's own plotters beside the sprites at all 24 angles; an
    interrupt at every place in the hooks; every line the copy can be asked at; a machine with no line counter."""
    import random
    c = collections.Counter()
    if not states:
        return c

    def said(label, why):
        c[label + (' FAIL!' if why else ' ok')] += 1
        if why and c['  example'] < 4:
            c['  example'] += 1
            c['  %s: %s' % (label, why)] += 1
    rnd = random.Random(1986)
    _pc, mem, regs = next((s for s in states if s[0] == PASS), states[0])
    regs = list(regs)
    tw = Twin(patch, mem, regs)
    nx = tw.nx
    art = {n: picture(mem.__getitem__, n, patch.outline) for n in FIGURES}

    def go(site, m, speed=0, line=0, interrupt=None, frozen=None):
        e, back = next((e, b) for a, _n, e, _o, b in SITES if a == site)
        r = list(regs)
        r[24], r[15] = site, rnd.randrange(256)      # not-address: any R
        r[1], r[2], r[3] = rnd.randrange(256), rnd.randrange(256), rnd.randrange(256)          # not-address: any value
        if site == WIPE:                             # its caller
            m[r[12]], m[r[12] + 1] = PASS & 255, PASS >> 8
        tw.load(m, r, line)
        nx.nr[7], nx.frozen = speed, frozen
        if site in SPANS and interrupt is None:
            return beside(tw, site, m, r)
        if site == PASS:                             # the pod has been drawn before
            nx.page[patch.syms['V_PODON'] - SLOT1] = 1
        back = back or PASS
        if not tw.run((back,), limit=30000000 if frozen is not None else 400000, interrupt=interrupt):
            return ['no way back']
        return compare(tw, site, back, m, r) if interrupt is None else []

    def pictures_ok(m, shots=True):
        why = colours_ok(m, nx.pal)
        if why:
            return why
        want, got = wanted(m, art, shots), nx.shown_pixels()
        for k in KINDS if shots else KINDS[:3]:
            if dict(want.get(k, {})) != dict(got.get(k, {})):
                d = sorted(set(want.get(k, {}).items()) ^ set(got.get(k, {}).items()))
                return '%s: %d pixels differ, %s' % (k, len(d), d[:2])
        return ''
    for n in range(cases):
        m = _made_up(mem, n, rnd)
        sp = n % 4
        why = '; '.join(go(PASS, m, sp)) or pictures_ok(m, False) or ('speed' if nx.nr[7] & 3 != sp else '')
        said('all sprites', why)
        m = _made_up(mem, n + 7, rnd)
        nx.nr[7] = 3
        said('sprites after the copy', '; '.join(go(SCROLLED, m, 3)) or pictures_ok(m, False) or ('speed' if nx.nr[7] & 3 != 3 else ''))
        if n % 10 == 0:
            said('all off', '; '.join(go(WIPE, m, sp)) or ('sprites left' if nx.visible() else '') or ('speed' if nx.nr[7] & 3 != sp else ''))
    for a in range(ANGLES):                          # the game's plotters, the one judge the hooks share nothing with
        for held in (0, 1):
            m = list(mem)
            m[LOST], m[PODLOST], m[KEY], m[HELD], m[ANGLE] = 0, 0, 0, held, a
            m[MID], m[MID + 1] = 70 + a, 90 + 3 * a
            for p, q in ((SHIPSWING, SWINGS + 4 * a), (PODSWING, SWINGS + 152 + 4 * a)):
                m[p], m[p + 1] = q & 255, q >> 8
            q = SHIPS + 2 * a
            m[SHAPE], m[SHAPE + 1] = m[q], m[q + 1]  # the shape's address, as the game sets it with the angle
            m[TURN] = 1                              # this is the pass that draws the shield
            m[hwaddr.ATTR:hwaddr.ATTR + hwaddr.ATTR_SIZE] = [7] * hwaddr.ATTR_SIZE
            ship = _plotted(m, regs, S('plotter.entry'), 3)
            place = list(m)
            place[PLACE], place[PLACE + 1] = m[MID], m[MID + 1]          # the place the ship's plotter leaves
            if held:
                x, y = next((x, y) for k, _n, x, y in places(m) if k == 'ship')
                place[PLACE], place[PLACE + 1] = BASE - y & 255, x
            its = {'ship': ship, 'shield': _plotted(place, regs, S('local.shield.plotter'), 3),
                   'pod': _plotted(m, regs, S('local.pod.plotter'), 3) if held else set()}
            why = '; '.join(go(PASS, m))
            got = nx.shown_pixels()
            for k in KINDS[:3]:
                mine = {p for p, v in got.get(k, {}).items() if v == LINE}
                if mine != its[k]:
                    why = why or '%s: %d and %d pixels' % (k, len(mine), len(its[k]))
            said('the game\'s own plotters', why)
    m = _made_up(mem, 4, rnd)
    m[hwaddr.ATTR:hwaddr.ATTR + hwaddr.ATTR_SIZE] = [6] * hwaddr.ATTR_SIZE
    for site in (PASS, SCROLLED, WIPE):       # an interrupt anywhere in a hook: the same sprites, the page away again
        for k in range(1, 900, 97 if neg else 300):
            why = '; '.join(go(site, m, 3 if site == SCROLLED else 0, interrupt=k))
            if not why and nx.paged:
                why = 'the hook page is still there'
            if not why and site == PASS:
                why = pictures_ok(m, False)
            said('interrupt inside a hook', why)
    for t_line, want in ((224, 2), (190, 1)):        # no waits; a line that is over sooner, as with waits: the hooks' own test
        tw.waits(0)
        nx.t_line = t_line
        why = '; '.join(go(WIPE, _made_up(mem, 5, rnd), 0, 100))
        nx.t_line = 224
        said('waits of the screen memory', why or ('' if tw.waits() == want else 'found %d' % tw.waits()))
    tw.waits(0)
    said('waits of the screen memory', '; '.join(go(WIPE, _made_up(mem, 5, rnd), 1, 100)) or ('' if tw.waits() == 2 else 'fast clock'))
    for way, waits in [(w, v) for v in (1, 2) for w in (2, 4, 6, 8, 10, 16, 20, 24)]:
        for line in range(7 * waits, 312, 39 if neg else 156):           # not-address: lines
            tw.waits(waits)
            m = _made_up(mem, 2 * way, rnd)
            m[WAY], m[WAY + 1] = way, 1
            why = '; '.join(go(SCROLL, m, 0, line))
            t0, l0 = nx.now(), nx.line()
            if not why and not 176 <= l0 <= 209:     # not-address: lines
                why = 'starts at line %d' % l0
            nx.real += 95 * 224                      # not-address: the copy and the redraw at 28 MHz, about 95 lines
            keep = nx.now()
            waited = (l0 - line) % 312
            if not why:
                e, back = next((e, b) for a, _n, e, _o, b in SITES if a == REDRAWN)
                r = list(regs)
                r[24] = REDRAWN
                tw.load(m, r)
                nx.real = keep
                nx.nr[7] = 3
                if not tw.run((back,)):
                    why = 'no way back'
                else:
                    why = '; '.join(compare(tw, REDRAWN, back, m, r))
                    total = waited + (nx.now() - t0) / 224
                    want = patch.lines(m, waits == 1)
                    if not why and abs(total - want) > 4:
                        why = 'the scroll takes %d lines, the original %d' % (total, want)
                    if not why and nx.nr[7] & 3:
                        why = 'speed'
            said('scroll\'s time', why)
    for site, first in ((OWN, S('local.own.one')), (FOE, S('local.enemy.plotter')), (PODS, S('local.pod.plotter'))):
        for r0 in (0, 3, 0x7F, 0x80, 0x85, 0xFF):    # not-address: R before the CALL; the routine starts as the original's
            r = list(regs)
            r[24], r[15], r[6], r[7] = site, r0, 0x12, 0x34              # not-address: any HL
            r[8], r[9] = ENEMY >> 8, ENEMY & 255
            tw.load(mem, r, 200)                     # not-address: a line under the play area
            ok = tw.run((first,)) and tw.R[15] == (r0 & 0x80 | r0 + 1 & 0x7F) and tw.R[:8] == r[:8] and tw.R[12] == r[12] - 2
            said('a routine entered as before', '' if ok else '%04X: R %02X from %02X' % (site, tw.R[15], r0))
            tw.nx.nr[7] = 0
    for n in range(0, cases, 2):                     # every shot and the pod, at every place of the beam, beside the original
        m = _made_up(mem, n, rnd)
        m[WAY + 1] = 0
        for site in (OWN, FOE, PODS):
            rec = SHOTS + 14 * (n // 2 % 4) if site == OWN else ENEMY + 18 * rnd.randrange(m[GUNS])
            m[OWNREC], m[OWNREC + 1] = SHOTS + 14 * (n // 2 % 4) & 255, SHOTS >> 8
            regs[8], regs[9] = rec >> 8, rec & 255
            said('shots and pod beside the original', '; '.join(go(site, list(m), 0, rnd.randrange(312))) or ('speed' if nx.nr[7] & 3 else ''))
    code = tw.nx.page[patch.syms['original'] - SLOT1]
    tw.nx.page[patch.syms['original'] - SLOT1] = 1
    go(WIPE, _made_up(mem, 1, rnd))
    said('option: the original\'s look', '; '.join(go(PASS, _made_up(mem, 1, rnd))) or ('sprites shown' if nx.visible() else ''))
    tw.nx.page[patch.syms['original'] - SLOT1] = code
    if neg:
        m = _made_up(mem, 8, rnd)
        m[WAY], m[WAY + 1] = 2, 1
        said('no line counter', '; '.join(go(SCROLL, m, 0, 0, frozen=0)))
        nx.frozen = None
    return c


# ---------------------------------------------------------------------------------------------
# Kempston: our addition, against the original's own keyboard
# ---------------------------------------------------------------------------------------------

def stick_keys(v):
    """What a joystick byte holds down: places in the game's five flags (thrust, left, right, shield, fire). Left and right at
    once cannot be: no joystick is there. Written apart from the hook."""
    on = {n for i, n in enumerate(STICK) if v >> i & 1}
    if {'left', 'right'} <= on:
        return set()
    return ({0} if on & {'up', 'button 2'} else set()) | {i for i, n in ((1, 'left'), (2, 'right'), (3, 'down'), (4, 'fire')) if n in on}


def stick_modes(v):
    """NR 0x05 while Kempston is chosen, from what it was: each connector to a mode that answers on port 0x1F."""
    pick = lambda mode: joystick.MODES['md1'] if mode in (joystick.MODES['md1'], joystick.MODES['md2']) else joystick.MODES['kempston1']
    a, b = pick(joystick.joy1_mode(v)), pick(joystick.joy2_mode(v))
    return v & 5 | (a & 3) << 6 | (a >> 2) << 3 | (b & 3) << 4 | (b >> 2) << 1               # not-address: bits


class Ports:
    """Keyboard and joystick behind a model's own ports; counts the reads of port 0x1F."""

    def __init__(self, inner):
        self.inner, self.keys, self.stick, self.reads = inner, {}, 0, 0

    def read(self, regs, port):
        if not port & 1:
            v = 0xFF                                 # not-address: no key
            for row, bits in self.keys.items():
                if not port >> 8 & ~row & 0xFF:      # not-address: the half rows asked for
                    v &= ~bits
            return v
        if port & 0xFF == 0x1F:                      # not-address: the Kempston port
            self.reads += 1
            return self.stick
        return self.inner(regs, port)


def _original(mem, regs, stop, keys):
    """The original's code from its PC to stop. -> (memory, registers)"""
    from .simpool import machine
    from .sk import _rw_simulator
    sim = machine(_rw_simulator(), list(mem), regs, slot='thrust keys')
    p = Ports(lambda r, port: 0xFF)                  # not-address: nothing there
    p.keys = keys

    class Tracer:
        read_port = staticmethod(p.read)
        write_port = staticmethod(lambda *a: None)
    sim.set_tracer(Tracer())
    for _n in range(20000):      # not-address: a count of steps
        sim.opcodes[sim.memory[sim.registers[24]]]()
        if sim.registers[24] == stop:
            return list(sim.memory), list(sim.registers)
    raise RuntimeError('the original does not come to %04X' % stop)


def kempston_tests(patch, states):
    """Every joystick byte and every set of the game's keys, chosen and not, beside the original's own key read; the two
    screens where it is chosen; the connectors' modes. The keyboard's side must be the original's to the last register."""
    c = collections.Counter()

    def said(label, why):
        c['Kempston: ' + label + (' FAIL!' if why else ' ok')] += 1
        if why and c['  Kempston example'] < 4:
            c['  Kempston example'] += 1
            c['  Kempston: %s: %s' % (label, why)] += 1
    at = {}
    for pc, *state in states:
        at.setdefault(pc, state)
    if not {PASS, MENUKEY, PAGEKEY} <= set(at):
        said('a state of the key screen, the high score page and play', 'missing')
        return c
    mem, regs = at[PASS]
    tw = Twin(patch, mem, regs)
    nx = tw.nx
    ports = Ports(nx.read_port)
    nx.read_port = ports.read
    tw.sim.set_tracer(nx)
    call = [0xCD, KEYREAD & 255, KEYREAD >> 8]       # not-address: CALL

    def go(m, r, stop):
        """The build from this state to stop: the game's memory as in play, the key read's CALL as the hooks left it."""
        site = tw.mem[KEYCALL:KEYCALL + 3]
        tw.load(m, r)
        tw.mem[KEYCALL:KEYCALL + 3] = site
        if not tw.run((stop,)):
            raise RuntimeError('the build does not come to %04X' % stop)

    def differs(want, r, skip=()):
        """The build against the original's end state."""
        want = list(want)
        for a, new in patch.live(want):
            want[a:a + len(new)] = new
        want[KEYCALL:KEYCALL + 3] = tw.mem[KEYCALL:KEYCALL + 3]
        want[r[12] - DEAD:r[12]] = tw.mem[r[12] - DEAD:r[12]]
        bad = [i for i in CMP if tw.R[i] != r[i]]
        if bad:
            return 'register %d is %02X, not %02X' % (bad[0], tw.R[bad[0]], r[bad[0]])
        bad = [a for a in range(hwaddr.SCREEN, len(want)) if want[a] != tw.mem[a] and a not in skip]
        return 'memory %04X is %02X, not %02X' % (bad[0], tw.mem[bad[0]], want[bad[0]]) if bad else ''

    def press(pc, key, held=False):
        """One look of the waiting screen with this last key. -> what it takes for the key"""
        m, r = list(at[pc][0]), list(at[pc][1])
        m[LASTKEY] = key
        ports.keys = {0xBF: 4} if held else {}       # not-address: the K key, down
        want, w = _original(m, r, pc + 3, ports.keys)
        go(m, r, pc + 3)
        return want, w

    def rows(n, m):
        """The game's own keys of a set of the five flags, from the table in its memory."""
        out = {}
        for i in range(5):
            if n >> i & 1:
                row, turns = m[KEYTABLE + 2 * i], m[KEYTABLE + 2 * i + 1]
                out[row] = out.get(row, 0) | 1 << turns - 1
        return out
    m = list(mem)
    tables = [m[KEYTABLE:KEYTABLE + 10], [0xDF, 1, 0xDF, 2, 0xFE, 5, 0xFB, 3, 0x7F, 1]]           # not-address: the file's keys; others
    state = lambda: tw.mem[KEYCALL:KEYCALL + 3] != call
    tw.load(mem, regs)
    want, w = press(MENUKEY, ord('n'))               # the file as it is built, N at once
    said('N as before', differs(want, w) or ('the key read goes to the joystick' if state() else ''))
    for modes in (0x40, 0x01, 0x4D, 0x9A, 0xC8, 0xFB):                                            # not-address: NR 0x05 values
        nx.nr[5] = modes
        for chosen in (1, 0):
            want, w = press(MENUKEY, ord('k' if chosen else 'n'))
            ok = tw.R[0] == ord('n') and state() == bool(chosen) and nx.nr[5] == (stick_modes(modes) if chosen else modes)
            said('the key screen', '' if ok else 'key %d: A %02X, NR 5 %02X from %02X' % (chosen, tw.R[0], nx.nr[5], modes))
            if not chosen:
                said('N as before', differs(want, w))
    m, r = list(at[MENUKEY][0]), list(at[MENUKEY][1])                    # the line after a new choice of keys is the one of the start
    line = patch.menu_line()
    r[24] = MENULINE
    go(m, r, MENULINE + 3)
    drawn = {a: v for a, v in enumerate(tw.mem[hwaddr.SCREEN:hwaddr.ATTR], hwaddr.SCREEN) if v != m[a]}
    said('its line on the key screen', '' if drawn == {a: v for a, v in line.items() if v} else '%d bytes, not %d' % (len(drawn), len(line)))
    for key in (0, ord('y'), 13, ord('a')):          # any other key redefines, as before
        want, w = press(MENUKEY, key)
        said('other keys as before', differs(want, w) or ('Kempston chosen' if state() else ''))
    for chosen in (0, 1):
        press(MENUKEY, ord('k' if chosen else 'n'))
        ports.reads = 0
        for n, table in enumerate(tables):
            for keys in range(32):
                m = list(mem)
                m[KEYTABLE:KEYTABLE + 10] = table
                for v in range(256) if keys in (0, 9, 22) and not n else ((0, 0xFF, 0x1F, keys * 7 & 255)):              # not-address: joystick bytes
                    r = list(regs)
                    r[24], ports.stick = KEYCALL, v
                    ports.keys = rows(keys, m)
                    want, w = _original(m, r, KEYCALL + 3, ports.keys)
                    held = {i for i in range(5) if not want[KEYS + i]}
                    if held != {i for i in range(5) if keys >> i & 1}:
                        raise RuntimeError('the original does not see its own keys: %s' % held)
                    for i in stick_keys(v) if chosen else ():
                        want[KEYS + i] = 0
                    go(m, r, KEYCALL + 3)
                    said('every joystick byte' if chosen else 'the keyboard alone, joystick not chosen', differs(want, w))
        said('port 0x1F read only when chosen', '' if bool(ports.reads) == bool(chosen) else '%d reads' % ports.reads)
    ports.keys = {}
    # the high score page: keys as before, K switches, fire starts when pressed anew
    line = set(range(hwaddr.ATTR + 19 * 32 + 10, hwaddr.ATTR + 19 * 32 + 24)) | {
        hwaddr.SCREEN + 0x1000 + 256 * k + 3 * 32 + x for k in range(8) for x in range(10, 24)}

    def shown():
        """The words on the page's line."""
        cells = {tuple(mem[LETTERS + 8 * ch + k] for k in range(8)): chr(ch) for ch in (*range(ord('a'), ord('z') + 1), ord('`'))}
        a = hwaddr.SCREEN + 0x1000 + 3 * 32 + 10     # not-address: line 19, column 10
        return ''.join(cells.get(tuple(tw.mem[a + x + 256 * k] for k in range(8)), '?') for x in range(14)).replace('`', ' ').strip()
    press(MENUKEY, ord('n'))
    ports.reads, ports.stick = 0, 0x10               # not-address: fire
    for key in (0, 0, 32, ord('p'), 13, 0):
        want, w = press(PAGEKEY, key)
        said('the high score page\'s keys as before', differs(want, w, line) or ('' if key or shown() == 'k kempston off' else shown()))
    said('port 0x1F read only when chosen', '%d reads' % ports.reads if ports.reads else '')
    steps = [(0x10, 'k', 1, 0, 'on'), (0x10, 'k', 1, 0, 'on'), (0x10, '', 0, 0, 'on'), (0, '', 0, 0, 'on'), (0x0F, '', 0, 0, 'on'), (0xFF, '', 0, 0, 'on'),
             (0x10, '', 0, 32, None), (0x10, '', 0, 0, 'on'), (0, 'x', 0, ord('x'), None), (0, 'K', 1, 0, 'off'), (0x10, '', 0, 0, 'off'), (0x10, 'k', 1, 0, 'on')]
    for i, (v, key, held, take, words) in enumerate(steps):              # not-address: joystick, last key, K down, what the page takes, says
        ports.stick = v
        press(PAGEKEY, ord(key) if key else 0, held)
        ok = tw.R[0] == take and (words is None or shown() == 'k kempston ' + words and state() == (words == 'on'))
        said('the high score page with a joystick', '' if ok else 'step %d: takes %02X, says %s' % (i, tw.R[0], shown()))
    press(MENUKEY, ord('n'))
    return c


def _broken(patch, sym, new, off=0):
    q = copy.copy(patch)
    a = patch.syms[sym] + off - SLOT1
    code = bytearray(patch.code)
    code[a:a + len(new)] = new
    q.code = bytes(code)
    return q


def swapped(patch):
    """Broken: the joystick's left turns right."""
    q = copy.copy(patch)
    a = patch.syms['neg_left'] - SLOT1
    code = bytearray(patch.code)
    k = code.index(b'\xCB\x41', a)                   # BIT 1,C there, BIT 0,C behind it
    code[a:a + 2], code[k:k + 2] = code[k:k + 2], code[a:a + 2]
    q.code = bytes(code)
    return q


def always(patch):
    """Broken: the key read goes to the joystick's code from the start."""
    q = copy.copy(patch)
    q.sites = patch.sites + [(KEYCALL, T.expected('local.key.call')[:3], b'\xCD' + patch.syms['t_keys'].to_bytes(2, 'little'))]
    return q


def negative_patches(patch):
    """Broken builds the checks must catch: (what, build)."""
    delta = patch.code[patch.syms['neg_r'] - SLOT1:].index(bytes((0xC6, 0x74))) + 1
    late = copy.copy(patch)
    late.sites = [x if x[0] not in (OWN, FOE) else (x[0], x[1], x[1]) for x in patch.sites]
    unlit = _broken(patch, 'lit.neglit', b'\xF6\x07')                    # OR 7: every cell counts as lit
    return [('R not handed back', _broken(patch, 'neg_r', b'\x00', delta)),
            ('sprites left on the wiped screen', _broken(patch, 'neg_cl', b'\0\0\0')),
            ('no waiting after the scroll', _broken(patch, 'wait_out.negpad', b'\0\0')),
            ('sprites shown over unlit land', unlit),
            ('figures\' quarters in the wrong place', _broken(patch, 'parts', b'\x11')),
            ('shots without their hooks', late),
            ('no waiting for the beam before a shot or the pod', _broken(patch, 'clear.between', b'\xC9')),
            ('shots not moved with the land', _broken(patch, 'shots', b'\xC9')),
            ('the level\'s colour not followed', _broken(patch, 'ink', b'\xC9')),
            ('the shield does not blink', _broken(patch, 'figures.negturn', b'\0\0')),
            ('Kempston: left and right swapped', swapped(patch)),
            ('Kempston: the port read though not chosen', _broken(patch, 'h_start.negport', b'\0\0')),
            ('Kempston: every key read goes through the joystick', always(patch)),
            ('Kempston: phantom input without a joystick', _broken(patch, 'stick.negboth', b'\0')),
            ('ship drawn as another angle', _broken(patch, 'quad', b'\x14\xC9'))]


# ---------------------------------------------------------------------------------------------
# auto
# ---------------------------------------------------------------------------------------------

def _pc(z80):
    from . import z80tonex as zt
    return zt.Z80Snapshot(z80).pc


def build(z80, out, name, say=print):
    """The plain, the sprite and the options' builds with their boot checks. -> (ok, patch)"""
    from . import z80tonex as zt
    from .build import rom48
    from .nextboot import check
    z80, md5 = str(z80), lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    path = lambda end: os.path.join(str(out), name + end)
    conv = zt.convert(z80, path('.nex'), TAIL, True, quiet=True, keep_printer_buffer=True)
    bad = [x for n in (False, True) for x in check(path('.nex'), z80, None, (conv[1], conv[1] + len(conv[2])), nexload=n)]
    say('Plain     : %s  %s  boot %s' % (name + '.nex', md5(path('.nex')), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    ok = not bad

    def one(label, end, patch, note=''):
        zt.convert(z80, path(end), None, True, quiet=True, patch=patch)
        tail = (patch.tail_place['tail'], patch.tail_place['tail'] + patch.tail_place['length'])
        other = bytes(b ^ 0xFF for b in rom48())     # not-address: a system ROM that differs in every byte
        b = check(path(end), z80, patch, tail) + check(path(end), z80, patch, tail, nexload=True, sysrom=other)
        say('%-10s: %s  %s  boot %s%s' % (label, name + end, md5(path(end)), 'OK' if not b else 'MISMATCH %s' % str(b[:3])[:200], note))
        return not b
    first = Patch()
    ok = one('Sprites', '_sprites.nex', first) and ok
    say(tailplace.line(first.tail_place))
    ok = one('Original', '_original.nex', Patch(original=True), ' (NXC option: %s)' % seethrough.MENU) and ok
    opt = joystick.parse(JOY)
    with joystick.building(opt):
        ok = one('Joystick', '_joystick.nex', Patch(), ' (NXC option: %s)' % opt.menu()) and ok
    bad = joystick.nex_check(path('_joystick.nex'), _pc(z80), opt)
    if bad:
        say('Joystick  : %s' % bad)
        ok = False
    toggles = dict(seethrough.toggle(name + '_original.nex'))            # the game's own drawing; the outline option: figpaint
    toggles.update(joystick.toggle(name + '_joystick.nex', opt))
    with open(path('_outputs.json'), 'w') as f:
        json.dump({'default': name + '_sprites.nex', 'plain': name + '.nex', 'toggles': toggles}, f, indent=1)
    return ok, first


ROUND_FRAMES = 200                                   # not-address: until the ship of a new round is on the screen
NEG_FRAMES = 3000                                    # not-address: frames of a negative control's replay


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : %s (sprites over the unchanged screen, from the game\'s own variables; scrolls between two pictures)' % NAME)
    ok, patch = build(z80, out, name, say)
    say('Colours   : ship, pod, shield, own shots: the level\'s own (%s); enemy shot 0x%02X; inside and outline black' % (
        ' '.join('%d: 0x%02X' % (k, v) for k, v in enumerate(INKS) if k), BODY['enemy shot']))
    for r in list(a.rzx or []):
        quick = getattr(a, 'quick', None)
        c, ex, states = verify(patch, r, stop=quick, collect=6)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['redraws compared'] or not c['line pixels compared']:
            fails['no figure compared: nothing verified'] = 1
        u = unit_tests(patch, states)
        if not u:
            fails['no unit case ran'] = 1
        u.update(kempston_tests(patch, states))
        fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
        seen = rasters(patch, states)
        fails.update({'%s: %s!' % k: v for k, v in seen.items() if isinstance(k, tuple)})
        if not seen['frames']:
            fails['no raster frame ran'] = 1
        say('Raster    : %d frames played by the build itself, every line as the beam meets it: %s' % (
            seen['frames'], 'each figure and its sprite in one place' if not seen.first else str(seen.first)[:300]))
        lv = rounds(patch, states)
        fails.update({'round %d: %s!' % (n, why): 1 for n, _k, why in lv if why})
        if {k for _n, k, _w in lv} != {2, 3, 4, 5, 6, 7}:                # not-address: the six levels' inks
            fails['not all six colours seen'] = 1
        say('Rounds    : begun by the build itself, the ship\'s ink on the screen and its sprite\'s: %s' % ', '.join('%d: ink %d %s' % (n, k, w or 'the same') for n, k, w in lv))
        caught = {}
        for nm, q in negative_patches(patch):
            hit = any(k.endswith('FAIL!') for k in kempston_tests(q, states)) if nm.startswith('Kempston') else (
                any(k.endswith('FAIL!') for k in unit_tests(q, states, neg=False, cases=30)) or bool(rasters(q, states).first))
            if not hit:
                hit = any(k.endswith('!') for k in verify(q, r, stop=min(quick or NEG_FRAMES, NEG_FRAMES))[0])
            caught[nm] = hit
        runchecks.negatives(runchecks.RUN, caught)
        missed = [nm for nm, hit in caught.items() if not hit]
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        say('Unit      : %s; negative controls: %d of %d caught' % (
            ', '.join('%s %d' % (k, v) for k, v in sorted(u.items()) if not k.startswith(('  ', 'Kempston'))), len(caught) - len(missed), len(caught)))
        for k in sorted(u):
            if k.startswith('  ') and k != '  example':
                say('           %s' % k[:200])
        vc = visiblecheck.report(runchecks.RUN, VIS_METHOD, c['visible colour cells checked'], 0, 0, VIS_ZERO)
        if vc.get('status') == 'fail':
            fails['visible colour cells: %s' % vc.get('why')] = 1
        say('Visible   : method %s; cells checked %d; still a figure colour 0; original 0 (%s)' % (
            VIS_METHOD, c['visible colour cells checked'], VIS_ZERO))
        ok = ok and not fails
        say('Kempston  : %s' % ', '.join('%s %d' % (k[10:], v) for k, v in sorted(u.items()) if k.startswith('Kempston')))
        say('Verify    : %s  %d frames; hooks beside the original: %s; %d redraws, %d line pixels (%s) -> %s' % (
            os.path.basename(str(r)), c['frames'], ', '.join('%s %d' % (n, c[n]) for _a, n, *_r in SITES), c['redraws compared'],
            c['line pixels compared'], ', '.join('%s %d' % (k, c['%s: pixels' % k]) for k in KINDS),
            'IDENTICAL' if not fails else 'FAILED %s' % fails))
        n = max(c['main.loop'], 1)
        k = max(c['scrolls timed'], 1)
        say('Cost      : %d T a pass at 3.5 MHz (worst %d); %d passes with the sprites set after the beam came; %d scrolls, %d T each, '
            'the original %d T; %d not over before the beam is back' % (
                c['T of main.loop (report)'] // n, c['worst T of main.loop (report)'],
                c['passes that set the sprites after the beam came to the play area (report)'], c['scrolls timed'],
                c['T of the scrolls, build (report)'] // k, c['T of the scrolls, original (report)'] // k,
                c['scrolls not over before the beam is back (report)']))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:220]))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
