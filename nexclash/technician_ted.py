"""Technician Ted (Hewson 1984, 48K): Ted, the objects of every room and the title figure as hardware sprites over the bare scenery.
Facts and design: games/technician_ted.md; hooks: asm/technician_ted_hooks.asm; the game's places: docs/sites/technician_ted.json
(no game address stands in this module).

The game ORs its figures into a work buffer, finds its hits there and copies the changed rows to the screen; a clean copy of the room
puts the buffer right again. The build changes two operands of that copy (its source: the clean rows and colours), so the screen gets
the scenery alone, and shows each plotted figure as a ready-made picture. Every picture is known: the room data name them all
(`rooms` in the profile, found by running the game's own object code for each of the 49 rooms; tools note in games/technician_ted.md); they are made here from
the game's own bytes at build time as 4-bit patterns in pages of the .nex: 1 body, 2 inside, 3 the outline, 4-15 free for painting.

Verify: the original and the patched code from the same recorded state at every patched place: registers with R, memory, time, the
bare scenery on the screen, and the sprite layer dot for dot against the figures the ORIGINAL plots (from its registers and its
graphics, never from the build's lists or patterns).
"""
import collections
import hashlib
import json
import os

from . import enginekit, hooklib, hwaddr, lookcheck, runchecks, scenerypaint, sitetable, spritecheck, startauto, startpics, tailplace, visiblecheck

GAME = 'technician_ted'
T = sitetable.load(GAME)
S = T.site

RAM = hwaddr.BANK_SIZE
PAGE = 0x2000                   # not-address: a Next memory page
ALT_PAGE = 24                   # not-address: Next page of alt ROM image 1
HOOK_PAGE, ROOM_PAGE, PAT_PAGE = 26, 27, 28     # not-address: the asm's PG_HOOK, PG_ROOM, PG_PAT
SLOT1 = 0x2000                  # not-address: where a page of slot 1 stands
PAT_BANKS = 4                   # not-address: banks of patterns
ROM_END = 0x3D00                # not-address: end of the 48K ROM's free bytes
ISR_AT = 0x38                   # not-address: the interrupt's place
KEY_TABLES, ROM_PART = 0x205, 0x400     # not-address: the ROM's key tables and key scan
PAT = 128                       # not-address: bytes of a 16 x 16 pattern of 4 bits
WIDE, LINES = 256, 128          # not-address: dots of the play area
TITLE, PRIZE, ROOMS = 48, 49, 50        # not-address: the title room, its list with the prize, the lists
TEDS, OBJS = 16, 32             # not-address: Ted's pictures; the objects' most in a room

ROOM, BELTS, COPY, HIDE = S('local.room.entry'), S('local.belts.done'), S('local.copy.source'), S('local.title.clear')
SHOW, TITLE_ST = COPY + 2, HIDE + 2     # the stores behind their LD A,n
PLOT_O = S('local.plot.object')
PLOT_P = (S('local.plot.player_exit'), S('local.plot.player_play'), S('local.plot.player_title'))
PLOTTER, END, ATTRS = S('plotter.entry'), S('local.frame.end'), S('local.attr.source')
WORK, CLEAN, AWORK, ACLEAN = S('buffer.base'), S('local.buffer.clean'), S('local.attrs.work'), S('local.attrs.clean')
OBJECTS, EXTRAS, RECORD = S('local.objects'), S('local.extras'), 33         # not-address: bytes of a record
V_TED = S('local.var.ted')
V_ROOM, V_ROWS, V_WIDTH, V_OFF = S('local.var.room'), S('local.var.rows'), S('local.var.width'), S('local.var.copy_offset')
TED, STEP, SETOBJ, PRIZE_BITS = S('local.pics.player'), S('local.object.step'), S('local.object.setup'), S('local.title.prize')
TITLE_PICS = S('local.pics.title')
HOOKS = ((ROOM, 't_room', 'rooms'), (BELTS, 't_ext', 'updates'), (SHOW, 't_show', 'pictures shown'), (TITLE_ST, 't_hide', 'title pages'),
         (PLOT_O, 't_object', 'objects plotted'), *((a, 't_player', 'Teds plotted') for a in PLOT_P))
NAMES = {a: n for a, _e, n in HOOKS}
OPERANDS = ((COPY + 1, b'\x40', b'\x50'), (ATTRS + 2, b'\x48', b'\x4A'))      # the copy to the screen: from the clean rows, the clean colours
INTERIORS = ()                  # every patched instruction keeps its length
CMP = hooklib.CMP_R             # all but T, MEMPTR; R too

BODY, INSIDE, OUTLINE = 1, 2, 3
NORMAL = (0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6)       # not-address: the computer's colours
BRIGHT = (0x00, 0x03, 0xE0, 0xE3, 0x1C, 0x1F, 0xFC, 0xFF)       # not-address: the bright ones
FREE = (0x02, 0x03, 0xA0, 0xE0, 0xA2, 0xE3, 0x14, 0x1C, 0x16, 0x1F, 0xFC, 0xFF)      # not-address: entries 4-15
WHITE = NORMAL[7]               # Ted: the rooms' own ink (white, not bright, in 48 of 49 rooms)


def _np():
    import numpy
    return numpy


def load_profile():
    return enginekit.load_profile(GAME)


def is_technician_ted(snap):
    return T.accepts(snap)


def ink(attr):
    return (BRIGHT if attr & 64 else NORMAL)[attr & 7]


def ground(attr):
    """The colour of a room's ground for outline and inside: its paper; black where the paper is light."""
    p = attr >> 3 & 7
    return (BRIGHT if attr & 64 else NORMAL)[p] if p < 4 else 0


# ---- the pictures ----------------------------------------------------------------------------------------------------------

def bits(get, de, c, w, rows):
    """The plotter's own picture as it stands from its byte on: rows x (w + 1) * 8 dots"""
    np = _np()
    out = np.zeros((rows, w + 1), np.uint8)
    for y in range(rows):
        g = [get(de + y * w + i) for i in range(w)]
        out[y] = [g[0] & c] + g[1:] + [g[0] & ~c & 255]
    return np.unpackbits(out, axis=1).astype(bool)


def look(ink_dots):
    """Dots with a margin round them -> 0 nothing, 1 body, 2 inside (what the drawing encloses), 3 outline (up, down, left, right)"""
    np = _np()
    out = np.zeros(ink_dots.shape, bool)
    out[0], out[-1], out[:, 0], out[:, -1] = (~ink_dots[k] for k in (0, -1, (slice(None), 0), (slice(None), -1)))
    n = 0
    while n != out.sum():
        n = out.sum()
        g = out.copy()
        g[1:] |= out[:-1]
        g[:-1] |= out[1:]
        g[:, 1:] |= out[:, :-1]
        g[:, :-1] |= out[:, 1:]
        out = g & ~ink_dots
    solid = ~out
    edge = np.zeros_like(solid)
    edge[1:] |= solid[:-1]
    edge[:-1] |= solid[1:]
    edge[:, 1:] |= solid[:, :-1]
    edge[:, :-1] |= solid[:, 1:]
    return np.where(ink_dots, BODY, np.where(solid, INSIDE, np.where(edge, OUTLINE, 0))).astype(np.uint8)


def boxed(dots):
    """The picture in its box: a byte of margin left and right, a line above and below"""
    return look(_np().pad(dots, ((1, 1), (8, 8))))


def pieces(pic):
    """[(x, y)] of 16 x 16 sprites that hold every dot: strips from the top, each from its own left edge"""
    out, y = [], 0
    while pic[y:].any():
        y += int(pic[y:].any(1).argmax())
        cols = pic[y:y + 16].any(0).nonzero()[0]
        out += [(x, y) for x in range(int(cols[0]), int(cols[-1]) + 1, 16)]
        y += 16
    return out


def prize_bits(get):
    """The end's prize as the game makes it: 16 bytes, each XORed with the text table behind its routine's own operands"""
    at, tab = get(PRIZE_BITS + 21) | get(PRIZE_BITS + 22) << 8, get(PRIZE_BITS + 18) | get(PRIZE_BITS + 19) << 8
    return bytes(16) + bytes(get(at + i) ^ get(tab + 6 + i) for i in range(16))


def poses(get, rooms):
    """[(name, place of the picture or None, how it is turned, w, rows, its dots)]: Ted 0-15, the title figure, the prize, the objects"""
    out = []
    for i in range(TEDS):
        c = 0xFF >> i if i < 8 else 0xFF >> (i - 8)
        out.append(('ted:%d' % i, TED + 32 * i, c, 2, 16))
    seen = sorted({tuple(p) for r in rooms for p in r if not TITLE_PICS <= p[0] < TITLE_PICS + 256})
    out = [p + (bits(get, *p[1:]),) for p in out + [('object:%d' % n,) + p for n, p in enumerate(seen)]]
    pz = prize_bits(get)
    return out + [('title:0', None, 0xFF, 2, 16, bits(get, TED, 0xFF, 2, 16)), ('prize:0', None, 0xFF, 2, 16, bits(lambda a: pz[a], 0, 0xFF, 2, 16))]


class Art:
    """Every picture's patterns, its list for the hooks, the rooms' lists"""

    def __init__(self, get, rooms, lists_at, cmap=None):
        np = _np()
        self.patterns, self.lists, self.at, self.where, self.boxes = [], bytearray(), {}, {}, {}
        self.get, self.rooms = get, rooms
        for name, de, _c, _w, _rows, dots in poses(get, rooms):
            pic = boxed(dots)
            for (n, y, b), v in (cmap or {}).items():
                if n == name:
                    for i in range(8):
                        if pic[y, 8 * b + i] and v[i]:
                            pic[y, 8 * b + i] = v[i]
            first, spots = len(self.patterns), pieces(pic)
            big = np.pad(pic, ((0, 16), (0, 16)))
            for x, y in spots:
                p = big[y:y + 16, x:x + 16]
                self.patterns.append(bytes((p[:, ::2] << 4 | p[:, 1::2]).ravel()))
            self.at[name] = ('at', [(x, y, first + i) for i, (x, y) in enumerate(spots)])
            self.boxes[name] = pic
            self.put(name, first, spots, 0, lists_at)
            if de is not None:
                self.where[de] = name
        for k in range(1, 8):                       # the title's turns: one picture, one dot further each
            for name in ('title:0', 'prize:0'):
                self.put('%s+%d' % (name, k), self.at[name][1][0][2], [s[:2] for s in self.at[name][1]], k, lists_at)

    def put(self, name, first, spots, turn, lists_at):
        self.where[name] = lists_at + len(self.lists)
        self.lists += first.to_bytes(2, 'little') + bytes([len(spots)])
        for x, y in spots:
            self.lists += bytes([x - 8 + turn + 32, y - 1 & 255])

    def entry(self, de, name, again=False):
        return de.to_bytes(2, 'little') + (self.where[name] | (0x8000 if again else 0)).to_bytes(2, 'little')     # not-address: the flag bit

    def ted_table(self):
        out, slot = b'', 0
        for i in range(TEDS):
            out += self.entry(TED + 32 * i, 'ted:%d' % i) + bytes([slot])
            slot += len(self.at['ted:%d' % i][1])
        return out, slot

    def room_page(self, colours):
        """colours: per list the 18 colours; -> the page: the lists' places, then the lists"""
        lists = b''
        head = []
        for r in range(ROOMS):
            head.append(SLOT1 + 2 * ROOMS + len(lists))
            lists += colours[r]
            fig = 'prize:0' if r == PRIZE else 'title:0'
            if r in (TITLE, PRIZE):
                for k in range(8):
                    lists += self.entry(TITLE_PICS + 32 * k, fig + ('+%d' % k if k else ''), k > 0)
            for p in self.rooms[min(r, TITLE) if r == PRIZE else r]:
                lists += self.entry(p[0], self.where[p[0]])
            lists += b'\0\0'
        return bytes(a & 255 for a in head) + bytes(a >> 8 for a in head) + lists


def quick_run(mem, R, start, stop):
    """Plain Z80 code on SkoolKit's compiled simulator -> (memory, registers)"""
    from skoolkit import CSimulator
    s = CSimulator(bytearray(mem))
    for i in range(len(R)):
        s.registers[i] = R[i]
    s.run(start, stop)
    return s.memory, list(s.registers)


_ROOMS = {}


def set_up(ram, room):
    """The game's own room set-up on a copy of its memory -> the memory after it"""
    from .build import rom48
    key = hashlib.md5(bytes(ram) + bytes([room])).digest()
    if key in _ROOMS:
        return _ROOMS[key]
    if len(_ROOMS) > 200:                               # not-address: rooms kept
        _ROOMS.clear()
    mem = bytearray(rom48()) + bytearray(ram)
    mem[V_ROOM] = room
    sp, back = hwaddr.PRINTER_BUFFER + 240, hwaddr.PRINTER_BUFFER       # not-address: a stack for the run
    mem[sp - 2:sp] = back.to_bytes(2, 'little')
    R = [0] * 29
    R[12], R[24] = sp - 2, ROOM
    _ROOMS[key] = bytes(quick_run(mem, R, ROOM, back)[0])
    return _ROOMS[key]


def room_colours(ram):
    """Per list: (body, inside, outline) of Ted and of five objects, from the game's own colours of the room"""
    out = []
    for r in range(ROOMS):
        m = set_up(ram, min(r, TITLE) if r == PRIZE else r)
        common = collections.Counter(m[ACLEAN:ACLEAN + 512]).most_common(1)[0][0]       # not-address: the colour cells
        g, row = ground(common), []
        for i in range(-1, 5):
            at = OBJECTS + RECORD * i
            row += [WHITE if i < 0 else ink(m[at + 9]), g, g]
        out.append(bytes(row))
    return out


class Patch:
    name = 'Technician Ted figures -> hardware sprites (the screen gets the bare scenery; ready-made pictures)'
    uses_printer_buffer = True          # the stack lives there
    keep_printer_buffer = True
    hook_page_data = b''
    tail_addr = None
    setup_call = 0xD000                 # not-address: the loader stub's own setup origin, outside the game's memory

    def __init__(self, prof=None, cmap=None, poke=None, unhook=(), operands=OPERANDS):
        """poke: {label or (label, offset) or place: bytes} for a broken build; unhook: places left as the game's."""
        from .build import rom48
        self.prof, self.cmap, self.poke = prof or load_profile(), cmap, dict(poke or {})
        h = self.prof['hooks']
        self.syms = y = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code, self.code, self.setup = (bytes.fromhex(h[k]) for k in ('rom', 'code', 'setup'))
        self.stub_extra = self.setup
        regs = y['ROM_ORG'] + len(self.rom_code)
        self.slot1, self.altrom, self.sinclair_rom = (ALT_PAGE, regs), (y['ROM_ORG'], regs + 20), True
        rom = rom48()
        if regs + 20 > ROM_END or any(b != 0xFF for b in rom[y['ROM_ORG']:regs + 20]):
            raise ValueError('the hooks\' range is not free (0xFF) in the 48K ROM')
        page = bytearray(rom[PAGE:RAM])
        page[y['ROM_ORG'] - PAGE:regs - PAGE] = self.rom_code
        self.page = bytes(page)
        self.sites = [(a, bytes([T.expected(n)[o]]) + T.expected(n)[o + 1:o + 3], (b'\xcd') + y[e].to_bytes(2, 'little'))
                      for a, e, n, o in self._places() if a not in unhook] + list(operands)
        self.extra_banks, self.pages, self.art = {}, {}, None

    @staticmethod
    def _places():
        names = {ROOM: ('local.room.entry', 0), BELTS: ('local.belts.done', 0), SHOW: ('local.copy.source', 2), TITLE_ST: ('local.title.clear', 2),
                 PLOT_O: ('local.plot.object', 0), PLOT_P[0]: ('local.plot.player_exit', 0), PLOT_P[1]: ('local.plot.player_play', 0),
                 PLOT_P[2]: ('local.plot.player_title', 0)}
        return [(a, e) + names[a] for a, e, _n in HOOKS]

    def set_art(self, ram):
        from .build import rom48
        y, self.game = self.syms, bytes(ram)
        self.art = art = Art(lambda a: ram[a - RAM], self.prof['rooms'], y['t_pics'], self.cmap)
        page = bytearray(self.code)
        if y['rom_keys'] > KEY_TABLES:
            raise ValueError('the ROM\'s key tables are overwritten')
        page[KEY_TABLES:ROM_PART] = rom48()[KEY_TABLES:ROM_PART]
        table, slots = art.ted_table()
        page[y['v_tab']:y['v_tab'] + len(table)] = table
        page[y['v_first']] = slots
        for k, v in self.poke.items():
            at = k if isinstance(k, int) else y[k] if isinstance(k, str) else y[k[0]] + k[1]
            page[at:at + len(v)] = v
        page += art.lists
        rooms = art.room_page(room_colours(ram))
        if len(page) > PAGE or len(rooms) > PAGE or len(art.patterns) * PAT > PAT_BANKS * RAM:
            raise ValueError('the lists do not fit: %d, %d bytes, %d patterns' % (len(page), len(rooms), len(art.patterns)))
        for r in range(ROOMS):
            most = slots + sum(len(art.at[art.where[p[0]]][1]) for p in art.rooms[min(r, TITLE)]) + (3 if r in (TITLE, PRIZE) else 0)
            if most > 128 or len(art.rooms[min(r, TITLE)]) > OBJS:       # not-address: pattern places
                raise ValueError('room %d needs %d pattern places' % (r, most))
        self.pages = {HOOK_PAGE: bytes(page).ljust(PAGE, b'\0'), ROOM_PAGE: rooms.ljust(PAGE, b'\0')}
        data = b''.join(art.patterns).ljust(PAT_BANKS * RAM, b'\0')
        for i in range(2 * PAT_BANKS):
            self.pages[PAT_PAGE + i] = data[PAGE * i:PAGE * (i + 1)]
        setup = bytearray(self.setup)
        setup[y['players'] - y['SETUP_ORG']] = slots
        at = y['colours'] - y['SETUP_ORG']
        setup[at:at + 16] = bytes((0, WHITE, 0, 0)) + bytes(FREE)
        self.stub_extra = bytes(setup)
        self.start_pictures = startauto.auto(art.at, RECOLOUR['roles'], keep=GAME, plain=self.cmap and self.unpainted)

    def unpainted(self):
        """{bank: bytes} of the pictures without the colour map (startauto.py)"""
        p = Patch(self.prof)
        p.set_art(self.game)
        return {b: p.pages[2 * b] + p.pages[2 * b + 1] for b in RECOLOUR['roles']['banks']}

    def apply(self, snap):
        if snap.is128:
            raise ValueError('Technician Ted patch expects the 48K snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])

        class View:                     # the converter's snapshot has no machine field: the table reads this
            machine = '48K'
            memory = bytes(RAM) + bytes(ram)
        bad = T.check(View)
        if bad:
            raise ValueError('not the Technician Ted dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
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

COLOURS = 'docs/profiles/technician_ted_colours.json'   # a painted colour map; none yet: the colours above
PATTERNS = 486                                          # not-address: patterns in the pages
RECOLOUR = {'game': GAME, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'roles': dict(banks=tuple(PAT_PAGE // 2 + i for i in range(PAT_BANKS)), count=PATTERNS, body=BODY, inside=INSIDE, outline=OUTLINE),
            'note': 'key = KIND:picture:line,byte of the picture\'s box (a line above, a byte to the left of it); eight values 1-15, 0 = the default'}
scenery_map = scenerypaint.ula_map


def map_key(k):
    kind, n, at = k.split(':')
    y, b = at.split(',')
    return kind + ':' + n, int(y), int(b)


def colour_map():
    from . import coloursheet, recolour as rc
    p = rc.build_colours_path(COLOURS)
    p = p if os.path.isabs(p) else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), p)
    return {map_key(k) if isinstance(k, str) else k: v for k, v in coloursheet.load(p).items()}


def colour_identity(peek):
    """The colour map's keys and the game bytes they follow: every picture's dots."""
    d = hashlib.md5()
    for name, *_x, dots in poses(peek, load_profile()['rooms']):
        d.update(name.encode() + dots.tobytes())
    return {'schema': 1, 'game': GAME, 'engine': GAME, 'keys': 'technician_ted-1: KIND:picture:line,byte', 'inputs': d.hexdigest(), 'geometry': None}


def _build_of(nex, cmap=None):
    from .recolour import banks
    have = banks(nex)
    ram, p = have[5] + have[2] + have[0], Patch(cmap=cmap)
    if have.get(ALT_PAGE // 2, b'')[:PAGE] != p.page or HOOK_PAGE // 2 not in have:
        raise ValueError('not a Technician Ted sprite build of this version')
    ram = bytearray(ram)
    for a, old, new in p.sites:
        ram[a - RAM:a - RAM + len(new)] = old           # the game's own code again: its set-up is run for the colours
    p.set_art(ram)
    return p


def recolour(nex, cmap):
    """This engine's sprite .nex + a colour map -> (new .nex, info): the patterns made again; anything else is refused."""
    from .recolour import splice
    p = _build_of(nex, {map_key(k) if isinstance(k, str) else k: v for k, v in cmap.items()})
    out, changed = splice(nex, {b: p.pages[2 * b] + p.pages[2 * b + 1] for b in RECOLOUR['roles']['banks']})
    return out, {'banks changed': changed, 'map entries': len(cmap)}


def paint_figures(nex):
    """The pictures of a build as their patterns (figpaint): ted:n, object:n, title:0, prize:0."""
    return _build_of(nex).art.at


def build(z80, out, name, say=print):
    """The plain build (Sinclair's ROM as its alt ROM: two bytes of the key scan differ in the Next's own) and the sprite build, with
    their boot checks. -> (ok, patch applied)"""
    import copy
    from . import z80tonex as zt
    from .nextboot import check
    good, cmap, patch = True, colour_map(), None
    for label, tail, patch in (('Plain', '', tailplace.PlainAltrom(keep_printer_buffer=True)), ('Sprites', '_sprites', Patch(cmap=cmap))):
        path = os.path.join(out, name + tail + '.nex')
        conv = zt.convert(z80, path, None, True, quiet=True, patch=patch, keep_printer_buffer=True)
        at = (conv[1], conv[1] + len(conv[2]))
        bad = check(path, z80, copy.deepcopy(patch), at) + check(path, z80, copy.deepcopy(patch), at, nexload=True)
        with open(path, 'rb') as f:
            md5 = hashlib.md5(f.read()).hexdigest()
        say('%-10s: %s  %s  tail %04X  boot %s' % (label, os.path.basename(path), md5, conv[1], 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
        good = good and not bad
    good = startpics.told(path, patch, say) and good
    return good, patch


# ---- the verifier: what the screen must show, from the original's own plots ----------------------------------------------------

FAST = 6.75                     # 28 MHz over 3.5 with the memory's waits, the slower core's
STACK_MAX = 64                  # not-address: bytes below the game's SP nothing lives in
CELLS = 512                     # not-address: its colour cells


def dots_of(mem):
    """The play area's dots of 4096 screen bytes: 128 x 256"""
    np = _np()
    b = np.frombuffer(bytes(mem), np.uint8)
    y = np.arange(LINES)
    rows = (y >> 6) * 2048 + (y & 7) * 256 + (y >> 3 & 7) * 32          # not-address: how the screen's lines lie
    return np.unpackbits(b[rows[:, None] + np.arange(32)], axis=1).astype(bool)


class Next(hooklib.NextModel):
    """hooklib's Next with slots 0 and 1 and the sprites' palette."""

    def __init__(self, sim, patch, rom, **k):
        self.lib, self.rom = patch.pages, rom
        self.hook = bytearray(patch.pages[HOOK_PAGE])
        self.slots, self.colour, self.at, self.loads = {0: 0xFF, 1: 0xFF}, [0] * 256, 0, 0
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

    def write_port(self, regs, port, value, *x):
        if port & 255 == 0x5B:                  # not-address: sprite patterns
            if self.pidx % PAT == 0:
                self.loads += 1
                if self.pidx // PAT in {s[2] for s in self.sprites()}:
                    self.c['upload into a shown pattern!'] += 1
            self.pattern[self.pidx] = value
            self.pidx = (self.pidx + 1) & 0x3FFF        # not-address: the size of the pattern memory
        else:
            hooklib.NextModel.write_port(self, regs, port, value, *x)

    def sprites(self):
        """[(x, y, pattern place, first colour)] of those on show, later in front"""
        out = []
        for a in self.attrs:
            if a[3] & 0x80:
                if a[3] & 0x40 == 0 or a[4] & 0xBF != 0x80 or a[2] & 0x0E:
                    raise ValueError('a sprite of another kind: %s' % a)
                out.append((a[0] + 256 * (a[2] & 1) - 32, a[1] - 32, (a[3] & 0x3F) * 2 + (a[4] >> 6 & 1), a[2] & 0xF0))
        return out

    def dots(self, place):
        np = _np()
        b = np.frombuffer(bytes(self.pattern[PAT * place:PAT * place + PAT]), np.uint8).reshape(16, 8)
        return np.stack((b >> 4, b & 15), 2).reshape(16, 16)


def lay(area, pic, x, y):
    """pic's dots that are not 0 into area (128 x 256) at x, y, cut at its edges"""
    h, w = pic.shape
    y0, y1, x0, x1 = max(0, y), min(LINES, y + h), max(0, x), min(WIDE, x + w)
    if y0 < y1 and x0 < x1:
        p = pic[y0 - y:y1 - y, x0 - x:x1 - x]
        area[y0:y1, x0:x1][p != 0] = p[p != 0]


class Checker:
    """Original and build from one state at every patched place, over any source of states: a recording or made-up ones."""

    def __init__(self, patch, collect=0, speed=0, every=1):
        from .build import rom48
        from .sk import _rw_simulator
        if patch.art is None:
            raise ValueError('the patch has no pictures yet: apply() it to the snapshot first')
        rom = bytes(rom48())
        self.patch, self.rom, self.rom_p, self.every, self.speed = patch, rom, rom[:PAGE] + patch.page, every, speed
        self.sim = _rw_simulator()(bytearray(0x10000), {}, config={'int_active': 0})       # not-address: 64K
        self.sim.memory[:RAM] = self.rom_p
        self.nx = Next(self.sim, patch, self.rom_p, speed=speed, fast=FAST)
        self.c, self.ex = collections.Counter(), collections.defaultdict(list)
        self.states, self.kept, self.collect, self.frame = [], collections.Counter(), collect, 0
        self.seen, self.own = spritecheck.Passes(), lookcheck.Own()
        self.belts, self.plots, self.white = {}, [], None
        self.shown, self.away, self.busy, self.inject, self.hit = [], 0, False, None, False
        self.start()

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
        """Figures on show must stand where the original's screen still shows them."""
        self.frame += 1
        if self.busy or self.frame % 4 or not self.shown:
            return
        now, gone = dots_of(sim.memory[hwaddr.SCREEN:hwaddr.SCREEN + 4096]), 0          # not-address: the play area's bytes
        self.c['looks at the original\'s screen'] += 1
        for _n, area in self.shown:
            gone += area.any() and now[area].mean() < 0.5
        self.away = self.away + 1 if gone else 0
        if self.away == 3:
            self.fail('a figure stands where the original no longer shows it')

    def on_pc(self, pc, sim):
        if pc == END:
            self.busy = False
            return
        self.step(pc, list(sim.registers), bytes(sim.memory[0:0x10000]))                       # not-address: 64K
        self.busy = pc == COPY

    def patched(self, pc, R, mem, stop):
        """-> error or None; the machine is left as the patched code leaves it."""
        sim, nx = self.sim, self.nx
        m, r, ops = sim.memory, sim.registers, sim.opcodes
        m[RAM:] = mem[RAM:]
        for a, v in self.belts.items():
            m[a] = v
        for a, _old, new in self.patch.sites:
            m[a:a + len(new)] = new
        r[:] = R
        nx.t_last = R[25]
        r[24], low, n, self.hit = pc, R[12], 0, False
        while n < 3000000:                      # not-address: instruction budget
            p = r[24]
            if p == stop:
                self.depth = R[12] - low
                return None
            if pc == COPY and p == SHOW + 3 and nx.slots[0] == 0xFF:        # the game's own copy, plain Z80 code
                m2, r2 = quick_run(m, r, p, stop)
                m[:], r[:] = m2, r2
                continue
            if n == self.inject:                # an interrupt inside the hook
                r[12] = r[12] - 2 & 0xFFFF      # not-address: 16 bits
                m[r[12]], m[r[12] + 1] = p & 255, p >> 8
                r[24], r[15] = ISR_AT, r[15] & 0x80 | r[15] + 1 & 0x7F
                self.hit, n = True, n + 1
                self.c['interrupts inside a hook'] += nx.slots[0] == HOOK_PAGE
                continue
            ops[m[p]]()
            n += 1
            if nx.slots[0] == 0xFF:
                low = min(low, r[12])
        return 'the patched code did not come back'

    def figure(self, pc, R, mem):
        """What the original plots here: (its name, its colours, its dots 0-3 in the play area, its body)"""
        np = _np()
        rows, w = mem[V_ROWS], mem[V_WIDTH]
        hl, de = R[6] << 8 | R[7], R[4] << 8 | R[5]
        get = mem.__getitem__
        pic = look(np.pad(bits(get, de, R[3], w, rows), 1))
        at = hl - WORK
        area = np.zeros((LINES, WIDE), np.uint8)
        lay(area, pic, (at & 31) * 8 - 1, (at >> 11) * 64 + (at >> 5 & 7) * 8 + (at >> 8 & 7) - 1)
        paper = ground(self.common(mem))
        own = WHITE if pc in PLOT_P else mem[(R[8] << 8 | R[9]) + 9]
        first = WHITE if pc in PLOT_P else ink(own)
        if pc not in PLOT_P and (own ^ own >> 3) & 7 == 0:       # ink and paper alike: the game hides it (black on black at the end)
            area[:] = 0
            self.c['objects the game hides'] += 1
        self.c['Ted' if pc in PLOT_P else 'an object'] += 1
        return ('Ted' if pc in PLOT_P else R[9], '%04X' % de), (first, paper, paper), area

    def common(self, mem):
        """The room's colours: those of most cells, taken when the room was set up"""
        if self.white is None or self.white[0] != mem[V_ROOM]:
            m = set_up(self.patch.ram, mem[V_ROOM])
            self.white = mem[V_ROOM], collections.Counter(m[ACLEAN:ACLEAN + CELLS]).most_common(1)[0][0]
        return self.white[1]

    def step(self, pc, R, mem, speed=None):
        np = _np()
        nx, c = self.nx, self.c
        c[NAMES.get(pc, NAMES[SHOW])] += 1
        if self.kept[pc] < self.collect and mem[V_ROOM] not in [m[V_ROOM] for p, _r, m in self.states if p == pc]:
            self.kept[pc] += 1
            self.states.append((pc, list(R), mem))
        if speed is not None:
            nx.set_speed(speed)
        was, plot = nx.nr[7] & 3, pc == PLOT_O or pc in PLOT_P
        stop = PLOTTER if plot else END if pc == COPY else pc + 3
        nx.real, nx.t_last, loads = nx.now(), R[25], nx.loads
        nx.R[25] = R[25]
        t0 = nx.real
        err = self.patched(pc, R, mem, stop)
        name = NAMES.get(pc, NAMES[SHOW])
        if not self.hit:
            mo, ro = quick_run(mem, R, pc, stop)
        else:                                   # an interrupt came inside: the original takes the same interrupt at the site
            mi, ri = bytearray(mem), list(R)
            ri[12], ri[15] = ri[12] - 2, ri[15] & 0x80 | ri[15] + 1 & 0x7F
            mi[ri[12]:ri[12] + 2] = pc.to_bytes(2, 'little')
            mi, ri = quick_run(mi, ri, ISR_AT, pc)
            mo, ro = quick_run(mi, ri, pc, stop)
        if err:
            return self.fail(err, (name,))
        m, r = self.sim.memory, list(self.sim.registers)
        spent = nx.now() - t0
        if pc != ROOM:
            c['T original'] += ro[25] - R[25]
            c['T build'] += round(spent)
        c['T of ' + name] += round(spent)
        c['T most ' + name] = max(c['T most ' + name], round(spent))
        if nx.nr[7] & 3 != was:
            self.fail('speed not given back', (name, nx.nr[7]))
        if nx.slots != {0: 0xFF, 1: 0xFF}:
            self.fail('ROM not back', (name,))
        c['stack, most bytes'] = max(c['stack, most bytes'], self.depth)
        if self.depth > STACK_MAX:
            self.fail('too much stack', (name, self.depth))
        d = [(i, ro[i], r[i]) for i in CMP if ro[i] != r[i] and not (pc == COPY and i == 4 and r[4] == ro[4] + 2)]     # D: the colours' source
        # behind the copy; the game loads DE before it reads it again
        if d:
            self.fail('registers differ', (name, d))
        if plot:
            self.plots.append(self.figure(pc, R, mem))
        mine = dict(self.belts)
        if pc == BELTS:
            mine = self.wanted_belts(mem)
            self.plots = []
        elif pc in (ROOM, TITLE_ST):
            mine, self.plots, self.shown, self.away = {}, [], [], 0
        for a, _old, new in self.patch.sites:           # the build's own bytes, the original's again
            m[a:a + len(new)] = mem[a:a + len(new)]
        a, b = bytearray(mo[RAM:]), bytearray(m[RAM:])
        for x, v in (mine if pc not in (ROOM, TITLE_ST) else self.belts).items():
            a[x - RAM] = v
        if pc == COPY:
            self.screen(mem, a, b)
            b[V_OFF - RAM] = a[V_OFF - RAM]             # the copy's source: the build's own, set again right behind it
        lo, hi = R[12] - STACK_MAX - RAM, R[12] - RAM
        if plot:
            hi -= 2
        a[lo:hi] = b[lo:hi]
        if a != b:
            where = [i for i in range(len(a)) if a[i] != b[i]]
            self.fail('memory differs', (name, len(where), ['%04X' % (i + RAM) for i in where[:6]]))
        self.belts = mine
        if pc == COPY:
            self.sprites(mem)
        elif pc in (ROOM, TITLE_ST) and nx.sprites():
            self.fail('sprites on show in a new room or on the title page', (name, len(nx.sprites())))
        if pc == ROOM:
            c['most patterns a room'] = max(c['most patterns a room'], nx.loads - loads)
        for k, v in list(nx.c.items()):
            if v:
                self.fail(k.rstrip('!'), (name, v))
                nx.c[k] = 0

    def wanted_belts(self, mem):
        """{place: byte} of the clean copy where the original's belts stand in the work buffer"""
        out, p = {}, EXTRAS
        for _set in range(2):
            while mem[p]:
                a = mem[p + 2] | mem[p + 3] << 8
                for i in range(mem[p]):
                    at = a - (a & 255) + (a + i & 255)
                    for y in range(8):
                        out[at + 256 * y - WORK + CLEAN] = mem[at + 256 * y]
                    cell = (at >> 11 & 1) * 256 + (at & 255)
                    out[ACLEAN + cell] = mem[AWORK + cell]
                    self.c['belt cells'] += 1
                p += 4
            p += 1
        return out

    def screen(self, mem, a, b):
        """The copy brought the bare room to the screen and no dot more: every byte it wrote, and the original's bytes elsewhere"""
        s, at = hwaddr.SCREEN - RAM, hwaddr.ATTR - RAM
        want = bytearray(mem[CLEAN:CLEAN + 4096])               # not-address: the play area's bytes
        cols = bytearray(mem[ACLEAN:ACLEAN + CELLS])
        for x, v in self.belts.items():
            if x < AWORK:
                want[x - CLEAN] = v
            else:
                cols[x - ACLEAN] = v
        n = m = figures = 0
        for base, wanted in ((s, want), (at, cols)):
            size, np = len(wanted), _np()
            orig, new, was, w = (np.frombuffer(bytes(v), np.uint8) for v in (a[base:base + size], b[base:base + size], mem[base + RAM:base + RAM + size], wanted))
            n += int(((new != was) & (new != w)).sum())
            m += int(((orig != was) & (new != w)).sum())            # the original copied here: the build must have too
            if base == at:
                figures = int((orig != w).sum())
                self.c['visible cells with a figure'] += int(((new != w) & (new != was)).sum())
            a[base:base + size] = b[base:base + size]
        self.c['visible cells checked'] += CELLS
        self.c['visible cells with a figure, original'] += figures
        if n or m:
            self.fail('the screen is not the bare room', (n, m))

    def sprites(self, mem):
        """The sprite layer against the original's plots of this update"""
        np, nx, c = _np(), self.nx, self.c
        want, have = np.zeros((LINES, WIDE), np.uint16), np.zeros((LINES, WIDE), np.uint16)
        for _n, cols, area in self.plots:
            for role in (BODY, INSIDE, OUTLINE):
                want[area == role] = 256 * role + cols[role - 1]
        bodies = collections.defaultdict(lambda: np.zeros((LINES, WIDE), np.uint8))
        shown = nx.sprites()
        for x, y, place, first in shown:
            d = nx.dots(place)
            table = np.array([0] + [256 * e + nx.colour[first + e] for e in range(1, 16)], np.uint16)
            lay(have, table[d], x, y)
            lay(bodies[first], d, x, y)
        body = dots_of(mem[WORK:WORK + 4096])                   # not-address: the play area's bytes
        for n, _cols, area in self.plots:
            if not body[area == BODY].all():
                self.fail('the figure is not the one the game drew', n)
        self.seen.add(self.frame, [n for n, _c, _a in self.plots],
                      [n for n, _c, area in self.plots if any((b[area == BODY] == BODY).all() for b in bodies.values())])
        if c['pictures shown'] % 8 == 1:            # every eighth update, dot by dot: the sprites of a figure's own colours against its picture data
            for (n, de), _c, area in self.plots:
                if not area.any():
                    continue
                block = 0 if n == 'Ted' else 16 * ((n - (OBJECTS & 255)) // RECORD + 1)         # not-address: a figure's sixteen colours
                self.own.add(self.frame, 'Ted' if n == 'Ted' else 'an object', zip(*(v.tolist() for v in np.nonzero(bodies[block] == BODY))),
                             zip(*(v.tolist() for v in np.nonzero(area == BODY))))
        c['sprite dots compared'] += int((want != 0).sum())
        c['most sprites'] = max(c['most sprites'], len(shown))
        lines = np.zeros(LINES + 32, np.int32)
        for _x, y, _p, _f in shown:
            lines[max(0, y):y + 16] += 1
        c['most sprites on a line'] = max(c['most sprites on a line'], int(lines.max()))
        if (want != have).any():
            y, x = [int(v[0]) for v in np.nonzero(want != have)]
            self.fail('the figures are not the original\'s', (int((want != have).sum()), 'x %d y %d' % (x, y), hex(want[y, x]), hex(have[y, x]), mem[V_ROOM]))
        self.shown = [(n, area == BODY) for n, _c, area in self.plots]

    def result(self):
        self.c['frames'] = self.frame
        return self.c, dict(self.ex)


PCS = (ROOM, BELTS, COPY, TITLE_ST, PLOT_O, END) + PLOT_P


def verify(patch, rzx_path, stop=None, collect=0, progress=None, every=1):
    """Replay the original -> (Counter, examples[, states]); failures end in '!'."""
    from . import rzx as RZ
    chk = Checker(patch, collect, every=every)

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
    """The patched places' total 3.5 MHz T: (the original's, the build's); a room's set-up apart (its pictures: `T of rooms`)."""
    return checker.c['T original'], checker.c['T build']


# ---- unit cases and broken builds ----------------------------------------------------------------------------------------

UNIT_EX = {}


def scene(chk, ram, room, picks, prize=False, inject=None, speed=0, own=None):
    """A made-up update: the room set up, then the pictures `picks` [(object 0-4 or -1 for Ted, place in the buffer, picture)] plotted by
    the game's own plotter, then its copy to the screen; at every patched place the original against the build.
    own: a colour byte for every object."""
    from .build import rom48
    ram = bytearray(ram)
    ram[V_ROOM - RAM] = room
    if room == TITLE:
        fig = prize_bits(lambda a: ram[a - RAM]) if prize else bytes(ram[TED - RAM:TED - RAM + 32])
        for k in range(8):                              # its eight turns, one dot further each
            for y in range(16):
                v = int.from_bytes(fig[2 * y:2 * y + 2], 'big')
                v = (v >> k | v << 16 - k) & 0xFFFF     # not-address: 16 bits
                at = TITLE_PICS - RAM + 32 * k + 2 * y
                ram[at:at + 2] = v.to_bytes(2, 'big')
    sp = hwaddr.PRINTER_BUFFER + 240                    # not-address: a stack
    R = [0x55] * 13 + [0] + [0x55] * 12 + [1, 1, 0]                         # not-address: registers that would show a change
    R += [0] * (29 - len(R))
    R[12], R[25], R[10], R[11] = sp, 0, hwaddr.SYSVARS >> 8, 0x3A       # not-address: IY as the ROM's interrupt needs it
    mem = bytes(rom48()) + bytes(ram)
    chk.inject = inject
    chk.step(ROOM, list(R), mem, speed)
    m = bytearray(set_up(ram, room))
    m[V_ROOM] = room
    for i in range(5 if own is not None else 0):
        m[OBJECTS + RECORD * i + 9] = own
    m[AWORK:AWORK + CELLS] = bytes([m[OBJECTS + 9] ^ 1]) * CELLS        # the objects' colours lie in the work colours
    for x, _v in chk.wanted_belts(m).items():           # the belts as the game draws them: into the work buffer alone
        if x < AWORK:
            m[x - CLEAN + WORK] = x * 37 & 255
    chk.step(BELTS, list(R), bytes(m))
    m[V_TED:V_TED + 2] = next((at for i, at, _p in picks if i < 0), WORK + 64).to_bytes(2, 'little')       # not-address: a place in the buffer
    for i, at, (de, c, w, rows) in picks:
        m[V_ROWS], m[V_WIDTH] = rows, w
        q, pc = list(R), PLOT_O if i >= 0 else PLOT_P[1] if room != TITLE else PLOT_P[2]
        q[3], q[4], q[5], q[6], q[7] = c, de >> 8, de & 255, at >> 8, at & 255
        ix = OBJECTS + RECORD * max(i, 0)
        q[8], q[9] = ix >> 8, ix & 255
        chk.step(pc, q, bytes(m))
        m = bytearray(quick_run(m, q, pc, pc + 3)[0])
    chk.step(COPY, list(R), bytes(m))
    chk.inject = None


def unit_tests(patch, states=(), enough=None):
    """Every room with every picture its data can show (the recording's or not), every place's hook at the four speeds, with an interrupt
    at many points inside, over the edges, and the title page. enough: stop at so many failures (a broken build)."""
    chk = Checker(patch)
    get = lambda a: patch.ram[a - RAM]
    rooms = patch.prof['rooms']
    teds = [p[1:5] for p in poses(get, rooms)[:TEDS]]

    def full():
        return enough and sum(v for k, v in chk.c.items() if k.endswith('!')) >= enough

    def place(n):
        return WORK + (n * 37 % 28) + 32 * (n * 5 % 6) + 2048 * (n % 2) + 256 * (n % 8)         # not-address: anywhere in the play area
    try:
        for r in range(TITLE + 1):
            todo = [tuple(p) for p in rooms[r]]
            n = 0
            m, objs = set_up(patch.ram, r), 0
            while any(m[OBJECTS + RECORD * objs:][:2]):
                objs += 1
            while todo or not n:
                picks = [(i, place(n + 3 * i), todo.pop()) for i in range(min(objs, len(todo)))]
                if r != TITLE:
                    picks.append((-1, place(n + 11), teds[(n + r) % TEDS]))
                scene(chk, patch.ram, r, picks, speed=(r + n) % 4)
                n += 1
                if full():
                    break
            if full():
                break
        for prize in (False, True):
            for k in range(8):
                scene(chk, patch.ram, TITLE, [(-1, place(k), (TITLE_PICS + 32 * k, 0xFF >> k, 2, 16))], prize=prize)
        for at in (WORK, WORK + 29, WORK + 2048 + 192 + 1024, WORK + 2048 + 192 + 28):          # not-address: the play area's corners
            scene(chk, patch.ram, 0, [(-1, at, teds[0]), (0, at, tuple(rooms[0][0]))])
        for k, own in enumerate((0x00, 0x40, 0x12)):    # not-address: colour bytes: the game hides an object, and Ted stays
            scene(chk, patch.ram, 1, [(-1, place(k), teds[k]), (0, place(k + 9), tuple(rooms[1][0]))], own=own)
        for k in range(0, 1500, 23):                    # an interrupt at the k-th instruction of every hook
            if not full():
                scene(chk, patch.ram, 1, [(-1, place(k), teds[k % TEDS]), (0, place(k + 1), tuple(rooms[1][0]))], inject=k)
        for pc, R, mem in list(states):
            if pc == TITLE_ST:
                chk.step(pc, R, mem)
        scene(chk, patch.ram, 1, [(-1, place(5), teds[2])])
        mem, R = bytearray(chk.rom) + bytearray(patch.ram), [0x55] * 13 + [0] + [0x55] * 12 + [1, 1, 0]             # not-address: registers that would show a change
        R[12], R[25] = hwaddr.PRINTER_BUFFER + 240, 0               # not-address: a stack
        chk.step(TITLE_ST, R, bytes(mem))
    except (IndexError, ValueError, KeyError) as e:
        chk.fail('the case could not run', (repr(e),))
    if chk.seen.without:
        chk.fail('a figure without its sprite', (chk.seen.first,))
    UNIT_EX.clear()
    UNIT_EX.update(chk.ex)
    u = collections.Counter({k + ' FAIL!': v for k, v in ((k[:-1], v) for k, v in chk.c.items() if k.endswith('!'))})
    u['unit cases'] = sum(chk.c[k] for k in set(NAMES.values()))
    u['interrupts inside a hook'] = chk.c['interrupts inside a hook']
    u['most sprites'], u['most patterns a room'] = chk.c['most sprites'], chk.c['most patterns a room']
    return u


NEGATIVES = (('sprites stay on in a new room', dict(poke={'neg_room': b'\0\0\0'})),
             ('sprites stay on on the title page', dict(poke={'neg_title': b'\0\0\0'})),
             ('the belts are not in the clean copy', dict(poke={'neg_ext': b'\0'})),
             ('the belts\' colours are not in the clean copy', dict(poke={'neg_exc': b'\0'})),
             ('an object the game hides is shown', dict(poke={'neg_dark': b'\0\0\0'})),
             ('the margin above a picture forgotten', dict(poke={'neg_y': b'\x78'})),
             ('sprites of the update before stay', dict(poke={('neg_off', 3): b'\0\0\0\0'})),
             ('the room\'s pictures over Ted\'s', dict(poke={'v_first': b'\0'})),
             ('an interrupt in a hook loses its R', dict(poke={ISR_AT: 'isr'})),
             ('Ted has no sprite', dict(unhook=(PLOT_P[1],))),
             ('the objects have no sprites', dict(unhook=(PLOT_O,))),
             ('the figures\' dots still go to the screen', dict(operands=OPERANDS[1:])),
             ('the figures\' colours still go to the screen', dict(operands=OPERANDS[:1])))


def applied(patch, z80):
    from . import z80tonex as zt
    patch.apply(zt.Z80Snapshot(z80))
    return patch


def negative_patches(z80):
    out = []
    for n, k in NEGATIVES:
        k = dict(k)
        if k.get('poke', {}).get(ISR_AT) == 'isr':
            at = int(load_profile()['hooks']['syms']['isr'], 16)
            k['poke'] = {ISR_AT: b'\xc3' + at.to_bytes(2, 'little')}
        out.append((n, applied(Patch(**k), z80)))
    return out


# ---- auto ------------------------------------------------------------------------------------------------------------------

VIS_METHOD = 'colour cells of the play area at every update: the screen memory of the build against the bare room, the original beside it'


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : %s (the screen gets the bare scenery; Ted, the objects and the title figure as ready-made sprites)' % GAME)
    ok, patch = build(z80, out, name, say)
    say('Pictures  : %d in %d patterns' % (len(patch.art.at), len(patch.art.patterns)))
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        json.dump({'default': name + '_sprites.nex', 'plain': name + '.nex'}, f, indent=1)
    quick = getattr(a, 'quick', None)
    for i, r in enumerate(list(a.rzx or [])):
        c, ex, states = verify(patch, r, stop=quick, collect=2)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['pictures shown'] or not c['objects plotted'] or not c['Teds plotted']:
            fails['nothing checked'] = 1
        text = spritecheck.report(runchecks.RUN, verify.last.seen, declared='')
        if verify.last.seen.without or not verify.last.seen.figures:
            fails['figures without a sprite'] = verify.last.seen.without
        looks = lookcheck.own(runchecks.RUN, verify.last.own)
        if verify.last.own.wrong or not verify.last.own.figures:
            fails['a figure is not drawn as the original draws it'] = 1
        u = unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('!')})
        say('Unit      : %d cases, every picture of every room -> %s' % (u['unit cases'], 'PASS' if not any(k.endswith('!') for k in u) else 'FAIL %s' % dict(u)))
        say('Verify    : %s  %d frames; %s; %d sprite dots; most sprites %d, on a line %d; most patterns a room %d; %s -> %s' % (
            os.path.basename(str(r)), c['frames'], ', '.join('%d %s' % (c[k], k) for k in dict.fromkeys(NAMES.values())), c['sprite dots compared'],
            c['most sprites'], c['most sprites on a line'], c['most patterns a room'], text, 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        say('            T of the hooks at 28 MHz as 3.5 MHz T: %s; stack %d bytes' % (
            ', '.join('%s at most %d' % (k, c['T most ' + k]) for k in dict.fromkeys(NAMES.values()) if c[k]), c['stack, most bytes']))
        say('            ' + looks)
        for k, v in list(ex.items()) + (list(UNIT_EX.items()) if u else []):
            say('            %s: %s' % (k, str(v)[:220]))
        if not i:
            outcomes = {}
            for n, p in negative_patches(z80):
                bad = sorted(k for k in unit_tests(p, states, enough=3) if k.endswith('!'))
                outcomes[n] = bool(bad)
                say('Negative  : %s -> %s' % (n, 'caught (%s)' % bad[0][:-6] if bad else 'MISSED'))
            runchecks.negatives(runchecks.RUN, outcomes)
            say('Negative  : %d of %d caught' % (sum(outcomes.values()), len(outcomes)))
            ok = ok and all(outcomes.values())
            vis = [c['visible cells ' + k] for k in ('checked', 'with a figure', 'with a figure, original')]
            ok = visiblecheck.report(runchecks.RUN, VIS_METHOD, *vis).get('status') != 'fail' and ok
            say('Visible   : colour cells %d; with a figure\'s colour %d; original %d' % tuple(vis))
        ok = ok and not fails
    if not a.rzx:
        say('Verify    : no recording: build only (a rebuild; the verify recipe replays the recording)')
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
