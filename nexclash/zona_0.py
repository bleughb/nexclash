"""Zona 0 (Topo Soft 1991, 128K): the car, the enemies, the blasts and the exit's orb as hardware sprites over the bare field.
Facts and design: games/zona_0.md; hooks: asm/zona_0_hooks.asm; the game's places: docs/sites/zona_0.json (no game address stands
in this module). Verify: nexclash/zona_0_check.py.

The game draws the field and then each figure into a back buffer, and its interrupt routine copies that to the screen. The build
leaves the one figure drawer out, notes picture and place, gives time and R back, and shows the noted figures as sprites in the middle
of the copy, when the beam has left the play area: sprites and ground change in the same frame. The pictures are made at start-up from
the player's own copy (startauto): 1 body, 2 the game's black inside a figure as a dark shade, 3 a line added where a lit dot touches
the field, 4 the game's own black edge; 5-15 free for painting. The two boxes the game prints over the figures (READY, OK) are
pictures of their own in front of them.
"""
import hashlib
import json
import os

from . import enginekit, hooklib, hwaddr, scenerypaint, sitetable, startauto, tailplace

GAME = 'zona_0'
T = sitetable.load(GAME)
S = T.site

RAM = hwaddr.BANK_SIZE
PAGE = 0x2000                   # not-address: a Next memory page
ALT_PAGE = 24                   # not-address: Next page of alt ROM image 1's upper half
PAT_PAGE = 26                   # not-address: the asm's PG_PAT
PAT_BANK = PAT_PAGE // 2
PAT = 128                       # not-address: bytes of a 16 x 16 pattern of 4 bits
TAIL = S('local.boot.tail')
CMP = hooklib.CMP_R             # all but T, MEMPTR; R too
INTERIORS = ()

DRAW, DELAY, COUNT, HALFWAY, OFF = (S('local.' + n) for n in ('draw.entry', 'copy.delay', 'copy.count', 'copy.end', 'clear.attrs'))
READY, DONE = S('local.box.ready'), S('local.box.done')
PORT_A, PORT_B = S('local.copy.port_a'), S('local.copy.port_b') + 2          # not-address: behind its LD A,3
PORT_SITES = [(a, b'\xd3\xff', b'\xdb\xff') for a in (PORT_A, PORT_B)]       # not-address: OUT -> IN, both builds
TABLE, SCRATCH = S('local.pictures.table'), S('scratch.area')
LINES, LEFT, WIDE = 144, 16, 224        # not-address: the play area: lines 0-143, dots 16-239
NPIC = 44                       # not-address: the game's picture numbers
JP, CALL = 0xC3, 0xCD           # not-address: opcodes
HOOKS = ((DRAW, 't_draw', 'draws', JP), (DELAY, 't_delay', 'copies', CALL), (HALFWAY, 't_half', 'copies', JP),
         (OFF, 't_off', 'clears', CALL), (READY, 't_box', 'boxes', CALL), (DONE, 't_box', 'boxes', CALL))

TRAIL_BANK, TRAIL_PAGE = 7, 14   # not-address: bank 7, whose first page the Next can show a tilemap from
PACK_BANK, PACK = 6, 0x2AF8      # not-address: the map pack that stood there goes to a bank the game never uses; a pack's bytes
PACKS, PACKS_NOW = S('local.pack.bank'), S('local.pack.table')
PIECES, FIRST = 0x32, 2          # not-address: the field's pictures a trail can have; 0 and 1 are the floor
LINE_1 = frozenset((3, 4, 6, 9, 10, 12, 15, 16, 19, 20, 23, 24, 26, 29, 33, 34, 36, 39, 40, 42, 45, 46, 48))   # those over the floor picture 1
MENU_TRAILS, TWIN = 'Plain light trails', '_plain_trails'
WHAT_TRAILS = 'the light trails white as in the original; the default build gives each a faint hue of its vehicle'
VEHICLES = ('car',) + ('enemy',) * 5
TRAILS = {'car': (6, 5, 6), 'enemy': (5, 6, 5)}      # nine bits a colour: the field's white with a very subtle hue of the vehicle
BODY, INSIDE, OUTLINE, EDGE = 1, 2, 3, 4
KINDS = ('car', 'enemy', 'blast', 'orb', 'box')
# (body, inside): the car magenta as in the game's own panel, enemies calm green, blasts soft orange, the orb pale blue; the box: the
# screen's own yellow and blue
LOOKS = {'car': (0xCB, 0x65), 'enemy': (0x75, 0x28), 'blast': (0xF1, 0x88), 'orb': (0x97, 0x4A), 'box': (0xFC, 0x03)}     # not-address: colours
FREE = (0x02, 0x03, 0xA0, 0xE0, 0xA2, 0xE3, 0x14, 0x1C, 0x16, 0x1F, 0xFF)       # not-address: entries 5-15, free for painting
RANGES = (('car', range(0, 8)), ('enemy', range(12, 26)), ('blast', range(30, 34)), ('orb', range(34, 44)))
KIND = {p: k for k, r in RANGES for p in r}     # by picture; 8-11 are empty, 26-29 lie inside the blasts and are never named
SAME = {6: 2, 7: 5}             # the table names these two pictures' dots twice
SOLID = ('car', 'enemy')       # their one closed gap (picture 25, one dot under the roof) is a slip of the mask; a burst's gaps stay open
BOXES = (('box:ready', S('local.text.ready'), 96, 96), ('box:ok', S('local.text.done'), 104, 96))     # not-address: x, y on the screen
SPRITES = 128                   # not-address: the sprites' memory
NOTES = 16                      # not-address: the asm's MOST

# what the original's drawer takes from the hook's place to its RET: by bytes wide and mirrored (T a line, T fixed, R a line, R fixed)
HEAD = 84 - 12, 15 - 2          # not-address: T, R: the test of the edges, less the two instructions before the hook


def cost(wide, mirrored):
    """-> (T a line, T fixed, R a line, R fixed), all lines on the screen; proved over every call by the design and by the verify"""
    if wide == 3:
        t, r = (170, 25) if mirrored else (180, 26)
        line, fix = ((327, 53), (280, 40)) if mirrored else ((201, 28), (256, 34))
    else:
        t, r = (175, 25) if mirrored else (185, 26)
        line = (61 + 112 * wide, 9 + 19 * wide) if mirrored else (63 + 60 * wide, 7 + 9 * wide)
        fix = (280, 40) if mirrored else (244, 31)
    return line[0], t + HEAD[0] + 12 + fix[0], line[1], r + HEAD[1] + fix[1]


HOOK_T, HOOK_R = 750, -25           # what t_draw itself takes, without its two loops
LOOP_T, LOOP_R = 28, 3          # a turn of its line loop


def _np():
    import numpy
    return numpy


def load_profile():
    return enginekit.load_profile(GAME)


def is_zona_0(snap):
    return T.accepts(snap)


# ---- the pictures ----------------------------------------------------------------------------------------------------------

def shape(get, p):
    """picture number -> (lines, bytes wide, address). The game fills the addresses in when it starts: one picture behind the other, but
    where the table names one; so a state from before that reads the same"""
    end = 0
    for i in range(p + 1):
        a = TABLE + 4 * i
        at = get(a + 2) | get(a + 3) << 8 or end
        end = at + 2 * get(a) * get(a + 1)
    return get(TABLE + 4 * p), get(TABLE + 4 * p + 1), at


def planes(get, p):
    """(mask, drawing) as dots: a mask bit keeps the field, a drawing bit is lit"""
    np = _np()
    h, w, at = shape(get, p)
    b = np.array([get(at + i) for i in range(2 * h * w)], np.uint8).reshape(h, w, 2)
    return np.unpackbits(b[:, :, 0], axis=1).astype(bool), np.unpackbits(b[:, :, 1], axis=1).astype(bool)


def beside(q):
    n = _np().zeros_like(q)
    n[1:] |= q[:-1]
    n[:-1] |= q[1:]
    n[:, 1:] |= q[:, :-1]
    n[:, :-1] |= q[:, 1:]
    return n


def open_field(clear):
    """The clear dots the field reaches from outside; the others are closed gaps"""
    np = _np()
    out = np.zeros_like(clear)
    out[0, 0] = True
    while True:
        more = (out | beside(out)) & clear
        if (more == out).all():
            return out
        out = more


def look(mask, ink, whole=False):
    """The figure with a dot of margin: lit = body; the game's black beside the field = its own edge, elsewhere = inside; the field's
    dots beside a lit one = the added line (none where the figure has its own edge). whole: a closed gap counts as black"""
    np = _np()
    ink, clear = np.pad(ink, 1), np.pad(mask & ~ink, 1, constant_values=True)
    if whole:
        clear = open_field(clear)
    black = ~ink & ~clear
    return np.where(ink, BODY, np.where(black, np.where(beside(clear), EDGE, INSIDE), np.where(beside(ink), OUTLINE, 0))).astype(np.uint8)


def box(get, at):
    """A box as the game prints it: lines of x, y, colour and signs, the last with bit 7. Paper = body, ink = inside"""
    np = _np()
    rows = []
    while get(at) != 0xFF:              # not-address: the end mark
        at += 3
        signs, last = [], False
        while not last:
            c = get(at)
            last, c, at = bool(c & 128), c & 127, at + 1
            font = S('local.font.space') if c == 32 else S('local.font.letters')
            signs.append(np.array([get(font + 8 * c + i) for i in range(8)], np.uint8))
        rows.append(np.unpackbits(np.stack(signs, 1), axis=1))
    return np.pad(np.where(np.concatenate(rows), INSIDE, BODY), 1).astype(np.uint8)


def pictures(get):
    """[(name, number, dots with a margin)], the boxes last"""
    out = [('%s:%d' % (KIND[p], p), p, look(*planes(get, p), KIND[p] in SOLID)) for p in sorted(KIND)]
    return out + [(n, NPIC + i, box(get, at)) for i, (n, at, _x, _y) in enumerate(BOXES)]


def look_pictures(snapshot):
    """For the look check: every picture as the game holds it -> [(name, ink, body, line, mask)], sets of pixels. The mask is the game's
    own: its black edge, corners too."""
    from skoolkit.snapshot import Snapshot
    ram, out = Snapshot.get(snapshot).ram(0), []
    pick = lambda m: frozenset((int(x), int(y)) for y, x in zip(*m.nonzero()))       # noqa: E731
    for name, _p, d in pictures(lambda a: ram[a - RAM])[:len(KIND)]:
        ink = pick(d == BODY)
        out.append((name, ink, pick((d == BODY) | (d == INSIDE)), ink, pick((d != 0) & (d != OUTLINE))))
    return out


def pieces(pic):
    """[(x, y)] of 16 x 16 sprites that hold every dot and one dot round the figure's own (room to paint an outline): strips from the
    top, or from the left when that takes fewer"""
    own = (pic != 0) & (pic != OUTLINE)
    pic = (pic != 0) | beside(own)
    def strips(q):
        out, y = [], 0
        while q[y:].any():
            y += int(q[y:].any(1).argmax())
            cols = q[y:y + 16].any(0).nonzero()[0]
            x = int(cols[0])
            while x <= cols[-1]:
                out.append((x, y))
                rest = cols[cols >= x + 16]
                if not len(rest):
                    break
                x = int(rest[0])
            y += 16
        return out
    a, b = strips(pic), [(x, y) for y, x in strips(pic.T)]
    return a if len(a) <= len(b) else b


def tiles(pic):
    """A box of 24 lines: the upper 16 with the signs, then eight lines of paper, one pattern again and again"""
    wide = pic.shape[1] - 2
    xs = sorted({min(x, wide - 16) for x in range(0, wide, 16)})
    return [(x + 1, 1) for x in xs], [(x + 1, 17) for x in xs]


class Art:
    """Every picture's patterns (shared by none, but that two of the game's pictures are the same dots: SAME) and the hooks' tables"""

    def __init__(self, get, cmap=None, outline=True):
        np = _np()
        self.patterns, self.at, self.boxes, self.filled = [], {}, {}, {}
        self.rows, self.lists = bytearray(4 * (NPIC + 2)), bytearray()
        for name, p, pic in pictures(get):
            if KIND.get(p) in SOLID:
                mask, ink = planes(get, p)
                clear = np.pad(mask & ~ink, 1, constant_values=True)
                gap = clear & ~open_field(clear)
                if gap.any():
                    self.filled[name] = gap.astype(np.uint8)
            pic = pic.copy()
            for (n, y, b), v in (cmap or {}).items():
                if n == name:
                    for i in range(8):
                        if y < pic.shape[0] and 8 * b + i < pic.shape[1] and pic[y, 8 * b + i] and v[i]:
                            pic[y, 8 * b + i] = v[i]
            if p in SAME:
                self.rows[4 * p:4 * p + 4] = self.rows[4 * SAME[p]:4 * SAME[p] + 4]
                if not cmap and pic.tobytes() != self.boxes['%s:%d' % (KIND[p], SAME[p])].tobytes():
                    raise ValueError('picture %d is not picture %d' % (p, SAME[p]))
                continue
            spots, again = (pieces(pic), []) if p < NPIC else tiles(pic)
            big = np.pad(pic if outline else np.where(pic == OUTLINE, 0, pic), ((0, 16), (0, 16))).astype(np.uint8)
            first, entry = len(self.patterns), []
            for i, (x, y) in enumerate(spots + again):
                if i <= len(spots):
                    q = big[y:y + 16, x:x + 16]
                    self.patterns.append(bytes((q[:, ::2] << 4 | q[:, 1::2]).ravel()))
                entry.append((x, y, len(self.patterns) - 1))
            self.rows[4 * p:4 * p + 4] = len(self.lists).to_bytes(2, 'little') + bytes([first, KINDS.index(name.split(':')[0]) << 4 | len(entry)])
            self.lists += bytes(v for i, (x, y, _n) in enumerate(entry) for v in (x, y | 128 * (i > len(spots))))
            self.at[name], self.boxes[name] = ('at', entry), pic
        if len(self.patterns) > SPRITES:
            raise ValueError('%d patterns' % len(self.patterns))

    def tables(self, at):
        """the rows with the lists' addresses, the lists standing at `at`"""
        rows = bytearray(self.rows)
        for i in range(0, len(rows), 4):
            rows[i:i + 2] = (at + (rows[i] | rows[i + 1] << 8)).to_bytes(2, 'little')
        return bytes(rows), bytes(self.lists)


def classes():
    """t_class: eight bytes by 2 * bytes wide + mirrored"""
    out = bytearray()
    for wide in (2, 3, 4, 5):
        for mirrored in (0, 1):
            tl, tf, rl, rf = cost(wide, mirrored)
            out += (tl - LOOP_T).to_bytes(2, 'little') + (tf - HOOK_T & 0xFFFF).to_bytes(2, 'little')
            out += bytes([rl - LOOP_R & 127, rf - HOOK_R & 127, TOP_R + 10 * wide & 127, ABOVE_R - mirrored & 127])
    return bytes(out)


TOP_R, ABOVE_R = 0, 86           # the top edge's way: R of the lines left out; a figure wholly over it


def tile(get, n):
    """A picture of the field: 16 x 8 dots"""
    np, at = _np(), S('local.tiles.first') + 16 * n
    return np.unpackbits(np.array([get(at + i) for i in range(16)], np.uint8)).reshape(8, 16).astype(bool)


def floor_of(get, n):
    """The dots of a wall's picture that are the floor's grid: the floor's line from the top on, as far as the wall leaves it whole or
    its outer half, and the thin line under it"""
    np = _np()
    q, out, on = tile(get, n), np.zeros((8, 16), bool), True
    q = q if n in LINE_1 else q[:, ::-1]                # as the line that falls to the right
    for y in range(8):
        a = 2 * y
        on = on and q[y, a] and q[y, a + 1]
        if on:
            out[y, a:a + (4 if q[y, a + 2:a + 4].all() else 2)] = True
            if a >= 3 and q[y, a - 3] and not q[y, a - 4:a - 3].any() and not q[y, a - 2]:
                out[y, a - 3] = True
    return out if n in LINE_1 else out[:, ::-1]


def walls(get):
    """The masks the start-up lays over the game's pictures: 1 = not the floor's"""
    return b''.join(_np().packbits(~floor_of(get, n)).tobytes() for n in range(FIRST, PIECES))


def hues():
    """The trails' colours, nine bits each: sixteen entries a vehicle, 1 = the trail, 2-15 free"""
    out = bytearray()
    for kind in VEHICLES:
        r, g, b = TRAILS[kind]
        out += bytes(2) + bytes((r << 5 | g << 2 | b >> 1, b & 1)) + bytes(28)
    return bytes(out)


def palette():
    """256 entries: a block of sixteen a kind"""
    out = bytearray()
    for i in range(16):
        body, inside = LOOKS[KINDS[min(i, len(KINDS) - 1)]]
        out += bytes((0, body, inside, 0, 0)) + bytes(FREE)
    return bytes(out)


class Plain(tailplace.PlainAltrom):
    """the plain conversion with the Sinclair ROM the game's random numbers read, and without the two writes to port 0xFF, which
    switch the Next to a Timex screen mode: the play area was stripes on an emulator (2026-12-30)"""

    def apply(self, snap):
        self.tail_addr = TAIL
        bank = bytearray(snap.banks[2])
        for a, old, new in PORT_SITES:                  # both in bank 2; a plain build's own list of places is not read
            at = a - 0x8000                             # not-address: where bank 2 stands
            if bytes(bank[at:at + 2]) != old:
                raise ValueError('not the Zona 0 dump: %04X' % a)
            bank[at:at + 2] = new
        snap.banks[2] = bytes(bank)
        super().apply(snap)


class Patch:
    name = 'Zona 0 figures -> hardware sprites (the buffer holds the bare field; pictures made at start-up)'
    uses_printer_buffer = True
    keep_printer_buffer = True
    hook_page_data = b''
    tail_addr = TAIL
    setup_call = 0xD000                 # not-address: the loader stub's own setup origin, outside the game's memory

    def __init__(self, prof=None, cmap=None, poke=None, unhook=(), outline=True, trails=True, swap=None):
        """poke: {label or (label, offset): bytes} for a broken build; unhook: places left as the game's;
        trails: the light trails in their vehicle's hue (False: the option's white ones); swap: (bytes, bytes) in the trails' code, broken"""
        self.prof, self.cmap, self.poke = prof or load_profile(), cmap, dict(poke or {})
        self.outline, self.unhook, self.trails, self.swap = outline, unhook, trails, swap
        h = self.prof['hooks']
        self.syms = y = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code, self.setup, self.trail_code = (bytes.fromhex(h[k]) for k in ('rom', 'setup', 'trail'))
        self.stub_extra = self.setup
        self.art, self.extra_banks, self.start_pictures, self.page = None, {}, None, b''
        regs = y['rom_end']
        self.slot1, self.altrom, self.sinclair_rom = (ALT_PAGE, regs), (y['ROM_ORG'], regs + 20), True      # not-address: the start-up's registers
        self.sites = []
        for a, e, _n, op in HOOKS:
            if a not in unhook:
                old = self._old(a)
                self.sites.append((a, old[:3], bytes([op]) + y[e].to_bytes(2, 'little')))
        if COUNT not in unhook and HALFWAY not in unhook:
            self.sites.append((COUNT, self._old(COUNT)[:2], b'\x3e\x48'))           # not-address: 72 lines
        self.sites += [s for s in PORT_SITES if s[0] not in unhook]

    @staticmethod
    def _old(addr):
        return next(T.expected(n) for n in T.sites if T.sites[n].get('addr') and T.site(n) == addr)

    def rom_page(self, ram):
        """the hooks and their tables in the free bytes of the 48K ROM"""
        from .build import rom48
        y, rom = self.syms, rom48()
        code = bytearray(self.rom_code)
        rows, lists = self.art.tables(y['t_list'])
        for k, data in (('t_class', classes()), ('t_rows', rows), ('t_list', lists)):
            at = y[k] - y['ROM_ORG']
            code[at:at + len(data)] = data
        for k, v in self.poke.items():
            if self.in_trail(k):
                continue
            at = (y[k] if isinstance(k, str) else y[k[0]] + k[1]) - y['ROM_ORG']
            code[at:at + len(v)] = v
        lo, hi = y['ROM_ORG'], y['rom_end'] + 20            # not-address: the start-up's registers
        if len(code) != y['rom_end'] - lo or any(b != 0xFF for b in rom[lo:hi]):
            raise ValueError('the hooks do not lie in free bytes of the 48K ROM')
        page = bytearray(rom[PAGE:RAM])
        page[lo - PAGE:lo - PAGE + len(code)] = code
        return bytes(page)

    def unpainted(self):
        """the pictures without the painted map, for the start-up's recipe"""
        return {PAT_BANK: b''.join(Art(self.get, None, self.outline).patterns).ljust(RAM, b'\0')}

    def set_art(self, ram):
        self.get = get = lambda a: ram[a - RAM]
        self.art = art = Art(get, self.cmap, self.outline)
        self.page = self.rom_page(ram)
        self.extra_banks = {ALT_PAGE // 2: self.page + bytes(PAGE), PAT_BANK: b''.join(art.patterns).ljust(RAM, b'\0')}
        self.start_pictures = startauto.auto(art.at, RECOLOUR['roles'], keep=GAME, plain=self.cmap and self.unpainted)
        setup, at = bytearray(self.setup), self.syms['colours'] - self.syms['SETUP_ORG']
        setup[at:at + 256] = palette()
        for k, data in (('walls', walls(get)), ('hues', hues())):
            at = self.syms[k] - self.syms['SETUP_ORG']
            setup[at:at + len(data)] = data
        self.stub_extra = bytes(setup)

    def trail_page(self):
        """The trails' page as it starts: their code; the start-up clears the maps and makes the pictures"""
        code, org = bytearray(self.trail_code), self.syms['TRAIL_ORG']
        if not self.trails:
            code[self.syms['neg_tiles'] + 3 - org] = 0
        for k, v in self.poke.items():
            if self.in_trail(k):
                at = (self.syms[k] if isinstance(k, str) else self.syms[k[0]] + k[1]) - org
                code[at:at + len(v)] = v
        if self.swap:
            code = code.replace(*self.swap)
        return bytes(org) + bytes(code).ljust(PAGE - org, b'\0')

    def in_trail(self, k):
        return self.syms[k if isinstance(k, str) else k[0]] < self.syms['ROM_ORG']

    def apply(self, snap):
        if not snap.is128 or snap.port7ffd & 0x17 != 0x10:
            raise ValueError('Zona 0 patch expects the 128K game with bank 0 and the 48K ROM paged in')
        bad = T.check(snap)
        if bad:
            raise ValueError('not the Zona 0 dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        self.set_art(bytes(ram))
        self.ram = bytes(ram)               # the game as it starts: the unit cases' ground
        for a, old, new in self.sites:
            if bytes(ram[a - RAM:a - RAM + len(old)]) != old:
                raise ValueError('unexpected code at %04X' % a)
            ram[a - RAM:a - RAM + len(new)] = new
        pack = bytes(ram[PACKS - RAM:PACKS - RAM + 6])
        for at in (PACKS, PACKS_NOW):                       # the start-up copies the table; a state may hold the copy already
            if bytes(ram[at - RAM:at - RAM + 6]) == pack:
                ram[at - RAM] = 0x10 | PACK_BANK            # not-address: the paging port's byte
        snap.banks[PACK_BANK] = bytes(snap.banks[TRAIL_BANK][:PACK]) + bytes(snap.banks[PACK_BANK][PACK:])
        snap.banks[TRAIL_BANK] = self.trail_page() + bytes(snap.banks[TRAIL_BANK][PAGE:])
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:RAM]), bytes(ram[RAM:2 * RAM]), bytes(ram[2 * RAM:])
        self.banks = {i: bytes(snap.banks[i]) for i in range(8)}        # the build's own


# ---- painting (docs/COLOURS.md, docs/ENGINE_CONTRACT.md) ---------------------------------------------------------------------

COLOURS = 'docs/profiles/zona_0_colours.json'       # a painted colour map; none yet: the colours above
RECOLOUR = {'game': GAME, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'roles': dict(banks=(PAT_BANK,), count=SPRITES, body=BODY, inside=INSIDE, outline=OUTLINE,
                          bare={'box': 'the game\'s message box: paper and letters, no figure'}),
            'note': 'key = KIND:picture:line,byte of the picture\'s box (a dot of margin round it); eight values 1-15, 0 = the default'}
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
    for name, _p, pic in pictures(peek):
        d.update(name.encode() + pic.tobytes())
    return {'schema': 1, 'game': GAME, 'engine': GAME, 'keys': 'zona_0-1: KIND:picture:line,byte', 'inputs': d.hexdigest(), 'geometry': None}


def _build_of(nex, cmap=None):
    from . import startpics
    from .recolour import banks
    have = startpics.opened(banks(nex))
    ram = bytearray(have[5] + have[2] + have[0])

    def held(data):                 # a painted file's dots stand where the build's stand, in other colours
        q = _np().frombuffer(bytes(data), _np().uint8)
        return bytes((q > 15) * 2 + (q % 16 > 0))
    for p in (Patch(cmap=cmap), Patch(cmap=cmap, outline=False)):
        r = bytearray(ram)
        for a, old, new in p.sites:
            if r[a - RAM:a - RAM + len(new)] != new:
                raise ValueError('not a Zona 0 sprite build of this version')
            r[a - RAM:a - RAM + len(old)] = old
        p.set_art(bytes(r))
        if have.get(ALT_PAGE // 2, b'')[:PAGE] == p.page and held(have.get(PAT_BANK, b'')) == held(p.unpainted()[PAT_BANK]):
            return p
    raise ValueError('not a Zona 0 sprite build of this version')


def recolour(nex, cmap):
    """This engine's sprite .nex + a colour map -> (new .nex, info): the patterns made again; anything else is refused."""
    from . import startpics
    p = _build_of(nex, {map_key(k) if isinstance(k, str) else k: v for k, v in cmap.items()})
    out, changed = startpics.repaint(nex, p, {PAT_BANK: p.extra_banks[PAT_BANK]})
    return out, {'banks changed': changed, 'map entries': len(cmap)}


def paint_figures(nex):
    """The pictures of a build as their patterns (figpaint)."""
    return _build_of(nex).art.at


def build(z80, out, name, say=print):
    """The plain build and the sprite build with its no-outline twin, with their boot checks. -> (ok, patch of the default)"""
    import copy
    from . import startpics, z80tonex as zt
    from .nextboot import check
    good, patch, cmap = True, None, colour_map()
    for label, tail, p in (('Plain', '', Plain(keep_printer_buffer=True)), ('Sprites', '_sprites', Patch(cmap=cmap)),
                           ('Trails', TWIN, Patch(cmap=cmap, trails=False))):
        path = os.path.join(out, name + tail + '.nex')
        conv = zt.convert(z80, path, None, True, quiet=True, patch=p, keep_printer_buffer=True)
        at = (conv[1], conv[1] + len(conv[2]))
        bad = check(path, z80, copy.deepcopy(p), at) + check(path, z80, copy.deepcopy(p), at, nexload=True)
        with open(path, 'rb') as f:
            md5 = hashlib.md5(f.read()).hexdigest()
        say('%-10s: %s  %s  tail %04X  boot %s' % (label, os.path.basename(path), md5, conv[1], 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
        good = good and not bad
        if tail:
            patch = patch or p
            same, told = startpics.line(path)
            say(told)
            say(p.start_pictures.line())
            good = good and same and not p.start_pictures.unsolved
    return good, patch


# ---- the verifier's front (nexclash/zona_0_check.py) ----------------------------------------------------------------------------

def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """Replay the original -> (Counter, examples[, states]); failures end in '!'."""
    from . import zona_0_check as ck
    return ck.verify(patch, rzx_path, stop, collect, progress)


def unit_tests(patch, states=(), enough=None):
    from . import zona_0_check as ck
    return ck.unit_tests(patch, states, enough)


def hook_times(checker):
    """The patched places' total 3.5 MHz T: (the original's, the build's)."""
    return checker.c['T original'], checker.c['T build']


def negative_patches(z80):
    from . import zona_0_check as ck
    return ck.negative_patches(z80)


def auto(a, z80, name, out, say):
    from . import lookcheck, runchecks, spritecheck, visiblecheck, z80tonex as zt, zona_0_check as ck
    say('Game      : %s' % name)
    say('Engine    : %s (the buffer holds the bare field; every figure a sprite, its picture made at start-up)' % GAME)
    ok, patch = build(z80, out, name, say)
    say('Pictures  : %d in %d patterns' % (len(patch.art.at), len(patch.art.patterns)))
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        json.dump({'default': name + '_sprites.nex', 'plain': name + '.nex', 'colours': {}, 'other': [], 'toggles': {
            MENU_TRAILS: {'logic': False, 'what': WHAT_TRAILS, 'default': name + TWIN + '.nex', 'loading': None, 'colours': {}}}}, f, indent=1)
    quick = getattr(a, 'quick', None)
    for i, r in enumerate(list(a.rzx or [])):
        c, ex, states = ck.verify(patch, r, stop=quick, collect=1)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['copies'] or not c['figure dots compared']:
            fails['nothing checked'] = 1
        text = spritecheck.report(runchecks.RUN, ck.verify.last.seen, declared='')
        if ck.verify.last.seen.without or not ck.verify.last.seen.figures:
            fails['figures without a sprite'] = ck.verify.last.seen.without
        looks = lookcheck.own(runchecks.RUN, ck.verify.last.own, source='screen')
        if ck.verify.last.own.wrong or not ck.verify.last.own.figures:
            fails['a figure is not drawn as the original draws it'] = 1
        u = ck.unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('!')})
        say('Unit      : %d cases, every picture both ways at every edge, 13 figures at once, boxes, clear -> %s' % (
            u['unit cases'], 'PASS' if not any(k.endswith('!') for k in u) else 'FAIL %s' % dict(u)))
        say('Trails    : %d dots of light trails on their dots of the original, each in its vehicle\'s hue; at most %d in a picture; copies with the player\'s %d, with rivals\' %s -> %s' % (
            c['trail dots compared'], c['most trail dots'], c['copies with a trail of vehicle 0'],
            [c['copies with a trail of vehicle %d' % n_] for n_ in range(1, 6)], 'PASS' if c['trail dots compared'] else 'FAIL'))
        if not c['trail dots compared']:
            fails['no trail compared'] = 1
        say('Verify    : %s  %d frames; %s; %d figure dots; most figures %d, sprites %d, on a line %d; sprites change %d-%d T after the interrupt; %s -> %s' % (
            os.path.basename(str(r)), c['frames'], ', '.join('%d %s' % (c[k], k) for k in dict.fromkeys(ck.NAMES.values())), c['figure dots compared'],
            c['most figures'], c['most sprites'], c['most sprites on a line'], c['first change, T after the interrupt'],
            c['last change, T after the interrupt'], text, 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        n, mean, thirds = ck.pace(ck.verify.last.passes)
        say('            pace, original over build from copy to copy: %d passes, %.4f, thirds %s' % (n, mean, thirds))
        if n and min(thirds) < 0.96:            # not-address: the floor
            fails['pace'] = min(thirds)
        say('            ' + looks)
        for k, v in list(ex.items()) + list(ck.UNIT_EX.items()):
            say('            %s: %s' % (k, str(v)[:220]))
        if not i:
            white = Patch(trails=False)
            white.apply(zt.Z80Snapshot(z80))
            u = ck.unit_tests(white, states)
            fails.update({'option, ' + k: v for k, v in u.items() if k.endswith('!')})
            say('Option    : %s: %d unit cases -> %s' % (MENU_TRAILS, u['unit cases'], 'PASS' if not any(k.endswith('!') for k in u) else 'FAIL'))
            bad, _places, (o, b) = ck.tour(patch, zt.Z80Snapshot(z80))
            say('Map change: all zones by keys: into zones %s at frames %s (original), %s (build), zones seen %d, passes %d / %d, hooks whole -> %s' % (
                [q[1] for q in b.maps], [q[0] for q in o.maps], [q[0] for q in b.maps], len(b.zones), len(o.passes), len(b.passes), bad or 'PASS'))
            if bad or len(b.zones) != 15:       # not-address: the game's zones
                fails['the map change'] = bad or len(b.zones)
            outcomes = {}
            for n_, p in ck.negative_patches(z80):
                bad = sorted(k for k in ck.unit_tests(p, states, enough=3) if k.endswith('!'))
                outcomes[n_] = bool(bad)
                say('Negative  : %s -> %s' % (n_, 'caught (%s)' % bad[0][:-6] if bad else 'MISSED'))
            runchecks.negatives(runchecks.RUN, outcomes)
            say('Negative  : %d of %d caught' % (sum(outcomes.values()), len(outcomes)))
            ok = ok and all(outcomes.values())
            vis = c['draws'], c['the buffer was written!'], c['draws']
            ok = visiblecheck.report(runchecks.RUN, ck.VIS_METHOD, *vis).get('status') != 'fail' and ok
        ok = ok and not fails
        if fails:
            say('Failed    : %s' % fails)
    if not a.rzx:
        say('Verify    : no recording: build only (a rebuild; the verify recipe replays the recording)')
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
