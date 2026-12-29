"""Motos (Mastertronic Added Dimension, 128K tape in 48K mode): every figure a hardware sprite over the game's own screen, its
pictures made at start-up from the player's own copy (nexclash/startpics.py). Facts: games/motos.md, docs/sites/motos.json,
asm/motos_hooks.asm. GPL-3.0-or-later.

The game ORs its figures into a ring buffer (24 bytes x 192 lines), copies it to the screen and writes back what each figure
covered. The build's drawers leave out their stores only: registers, flags and timing as the original's (3 T a byte less).
"""
import collections
import hashlib
import json
import os

from . import enginekit, figoutline, hooklib, hwaddr, lookcheck, runchecks, scenerypaint, sitetable, spritecheck, startpics, tailplace, visiblecheck

GAME = 'motos'
T = sitetable.load(GAME)
S = T.site

RAM = hwaddr.BANK_SIZE
PAGE = 0x2000                   # not-address: a Next memory page
ALT_PAGE, HOOK_PAGE, TAB_PAGE, PAT_PAGE = 24, 26, 27, 28        # not-address: alt ROM image 1; the asm's PG_HOOK, PG_TAB, PG_PAT
ROM_END = 0x3D00                # not-address: end of the 48K ROM's free bytes
PAT = 128                       # not-address: bytes of a 16 x 16 4-bit pattern
ENTRY_BYTES, ITEM, MOST, PLACES = 9, 6, 42, 112          # not-address: as in the asm
COVERS, COVER = 16, 8                           # printed cells' places; the palette block of the screen's colours
# the screen's sixteen colours as the Next's bytes (place 0 of a sprite's block is see-through: black is place 8)
ULA = (0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0x00, 0x03, 0xE0, 0xE7, 0x1C, 0x1F, 0xFC, 0xFF)      # not-address: colours
VIEW = 192                      # not-address: the view is 192 x 192 dots at the top left
BUFFER, BUFLEN, STRIDE = S('local.buffer'), 4608, 24           # not-address: the ring buffer
SET, SET_END, VAR_ENEMY = S('local.enemy.set'), S('local.enemy.end'), S('local.var.enemy')
LINES, STEP, COLUMN, ROW = S('local.var.lines'), S('local.var.step'), S('local.var.column'), S('local.var.row')
SPIKES, SPIKE_LIST, SPIKE_ART, TICKS = S('local.spikes'), S('local.spike.list'), S('local.spike.art'), S('local.var.ticks')
CLEAR, CLS, PRINT = S('local.clear'), S('local.cls'), S('local.print')
BUFCOLOURS = S('local.bufcolours')
COPY_FIRST, COPY_LOOP, COPY_PARTS = S('local.copy.first'), S('local.copy.loop'), S('local.copy.parts')
BODY_COPY, BODY_PART = S('local.copy.body'), S('local.copy.rows')

# patched places: place, site, entry in the alt ROM, name, bytes replaced, opcode of the patch
DRAWS = tuple((S('local.' + site), 'local.' + site, 't_' + n, 'drawer %s' % n, size, wide, mir) for n, site, size, wide, mir in (
    ('d2', 'draw.two', 4, 2, 0), ('d2m', 'mirrored.two', 5, 2, 1), ('d3', 'draw.three', 4, 3, 0), ('d3m', 'mirrored.three', 6, 3, 1),
    ('d4', 'draw.four', 4, 4, 0), ('d4m', 'mirrored.four', 7, 4, 1)))       # not-address: sizes
RESTORES = tuple((S('local.restore.' + site), 'local.restore.' + site, 't_r%d' % w, 'restore %d' % w, 3, w)
                 for w, site in ((2, 'two'), (3, 'three'), (4, 'four')))
CALLS = ((COPY_FIRST, 'local.copy.first', 't_copy', 'copies at the start'), (COPY_LOOP, 'local.copy.loop', 't_copy', 'copies'),
         (COPY_PARTS, 'local.copy.parts', 't_copy2', 'copies of the parts screen'), (PRINT, 'local.print', 't_print', 'printed cells'))
JUMPS = tuple((d[0], d[1], d[2], d[3], d[4]) for d in DRAWS) + tuple(r[:5] for r in RESTORES) + (
    (SPIKES, 'local.spikes', 't_spike', 'spike blocks', 4), (CLEAR, 'local.clear', 't_clear', 'buffer clears', 3),
    (CLS, 'local.cls', 't_cls', 'screen clears', 3))
NAMES = dict([(j[0], j[3]) for j in JUMPS] + [(c[0], c[3]) for c in CALLS])
PCS = tuple(NAMES)
DRAW_AT = {d[0]: (d[5], d[6]) for d in DRAWS}
RESTORE_AT = {r[0]: r[5] for r in RESTORES}
COPIES = (COPY_FIRST, COPY_LOOP, COPY_PARTS)
D_NAMES = dict(zip((d[0] for d in DRAWS), ('D_D2', 'D_D2M', 'D_D3', 'D_D3M', 'D_D4', 'D_D4M')))
D_NAMES.update(zip((r[0] for r in RESTORES), ('D_R2', 'D_R3', 'D_R4')))
D_NAMES.update({SPIKES: 'D_SPIKE', CLEAR: 'D_CLEAR', CLS: 'D_CLS', COPY_FIRST: 'D_COPY', COPY_LOOP: 'D_COPY', COPY_PARTS: 'D_COPY2',
                PRINT: 'D_PRINT'})
CMP = hooklib.CMP_R             # all but T, MEMPTR; R too
STACK_MAX = 64                  # not-address: bytes below the game's SP nothing lives in
OVER = 3                        # not-address: bytes behind the ring a line's end may run into
FAST = 6.75                     # 28 MHz over 3.5 with the memory's waits, the slower core's

# a picture's values. OUTLINE lies round every solid figure: over black space it shows as RING, over floor not at all, or as
# the option's black. LIGHT: the clear dots of a figure that is mostly one black mass (its inner black dots are INSIDE)
BODY, INSIDE, OUTLINE, RING, LIGHT = 1, 2, 3, 4, 5
KINDS = ('player', 'enemy', 'ball', 'big', 'part', 'spike', 'effect')
# the Next's bytes: player dark white, enemies red, parts steel blue (cyan is a floor's colour); black lines as the original's
BLACK, DWHITE, RED, STEEL = 0x00, 0xB6, 0xA0, 0x4E      # not-address: colour bytes
INSIDE_OF = dict(player=DWHITE, enemy=RED, ball=RED, big=RED, part=STEEL, spike=DWHITE, effect=BLACK)
FREE = (0xA2, 0xE3, 0x14, 0x1C, 0x16, 0x1F, 0xFC, 0xFF, 0x49, 0x92)      # not-address: entries 6-15

MENU_TURBO = 'Busy-screen slowdown fix'
WHAT_TURBO = ('No slowdown in busy scenes, which gets harder: each figure\'s drawing and clearing run at 28 MHz, so a full screen plays '
              'at about the usual speed.')


def _np():
    import numpy
    return numpy


def load_profile():
    return enginekit.load_profile(GAME)


def is_motos(snap):
    return T.accepts(snap)


def word(m, a):
    return m[a] | m[a + 1] << 8


# ---- the pictures ----------------------------------------------------------------------------------------------------------

def picture(get, p):
    """The figure's dots (lines x 8w, bool): the game's bytes, an enemy's shifted as the game shifts it; a spike block as
    (dots set black, dots the mask clears)"""
    np = _np()
    _key, src, w, sw, lines, shift, kind, _how = p
    a = int(src, 16)
    if kind == 'spike':
        both = np.array([[get(a + i) for i in range(y * 8, y * 8 + 8)] for y in range(lines)], np.uint8)     # not-address: mask, dots a byte
        return np.unpackbits(both[:, 1::2], axis=1).astype(bool), ~np.unpackbits(both[:, 0::2], axis=1).astype(bool)
    raw = np.array([[get(a + y * sw + i) for i in range(sw)] for y in range(lines)], np.uint8)
    out = np.zeros((lines, 8 * w), bool)
    out[:, 2 * shift:2 * shift + 8 * sw] = np.unpackbits(raw, axis=1)
    return out


def _near(ink):
    np = _np()
    near = np.zeros_like(ink)
    near[1:] |= ink[:-1]
    near[:-1] |= ink[1:]
    near[:, 1:] |= ink[:, :-1]
    near[:, :-1] |= ink[:, 1:]
    return near


def _holes(ink):
    """The enclosed places of a picture with its margin: [(x, y)] one dot of each, and the dots"""
    np = _np()
    at = [a for _n, a in startpics.closed(ink)]
    out = np.zeros_like(ink)
    for x, y in at:
        todo = [(y, x)]
        out[y, x] = True
        for y, x in todo:
            for q in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
                if 0 <= q[0] < ink.shape[0] and 0 <= q[1] < ink.shape[1] and not ink[q] and not out[q]:
                    out[q] = True
                    todo.append(q)
    return at, out


CENTRE = (8, 24)                # a spike block's coloured cells: dots 8-23 both ways (the game writes their attribute)


def look(dots, how):
    """A picture -> with a margin of one dot: 0 nothing, 1 body (the game's own lines), 2 inside, 3 outline; 'mass': a figure that
    is mostly one black mass: its edge 1, its inner black dots 2, its clear dots 5"""
    np = _np()
    if how == 'spike':
        ink, clear = (np.pad(d, 1) for d in dots)
        inner = np.zeros_like(ink)
        inner[CENTRE[0] + 1:CENTRE[1] + 1, CENTRE[0] + 1:CENTRE[1] + 1] = True
        return np.where(ink, BODY, np.where(clear & inner, INSIDE, 0)).astype(np.uint8)
    ink = np.pad(dots, 1)
    out = np.where(ink, BODY, 0).astype(np.uint8)
    if how != 'lines':
        hole = _holes(ink)[1]
        out[hole] = LIGHT if how == 'mass' else INSIDE
        if how == 'mass':
            out[ink & ~_near(~ink & ~hole)] = INSIDE
        out[(out == 0) & _near(ink)] = OUTLINE
    return out


def look_pictures(snapshot):
    """For the look check: every figure's picture -> [(name, ink, body, line, mask)], sets of pixels: the game's ink; the body without the
    ring; the dots the build shows in one colour (a black mass: its inside); all the game draws there (a mass's black edge with its corners)."""
    from skoolkit.snapshot import Snapshot
    ram, out = Snapshot.get(snapshot).ram(0), []          # the 48K mode's view: banks 5, 2, 0
    get = lambda a: ram[a - 0x4000]       # noqa: E731
    dots = lambda m: frozenset((int(x), int(y)) for y, x in zip(*m.nonzero()))       # noqa: E731
    for p in load_profile()['pictures']:
        key, kind, how = p[0], p[6], p[7]
        if how == 'spike':
            continue
        ink = picture(get, p)
        role, ink = look(ink, how), dots(_np().pad(ink, 1))
        line = dots(role == (INSIDE if how == 'mass' else BODY))
        out.append(('%s:%s' % (kind, key), ink, dots((role != 0) & (role != OUTLINE)), line, ink))
    return out


def table(change):
    """A pattern byte (two dots) -> the byte with {value: value} done to both"""
    one = [change.get(v, v) for v in range(16)]
    return bytes(one[b >> 4] << 4 | one[b & 15] for b in range(256))


def pieces(pic):
    """[(x, y)] of 16 x 16 sprites that hold every dot: strips from the top, each from its own left edge"""
    out, y = [], 0
    while pic[y:].any():
        y += int(pic[y:].any(1).argmax())
        cols = pic[y:y + 16].any(0).nonzero()[0]
        out += [(x, y) for x in range(int(cols[0]), int(cols[-1]) + 1, 16)]
        y += 16
    return out


class Art:
    """Every picture's patterns and the tables the hooks read: keys, entries, piece lists. cmap: {(name, line, byte): 8}"""

    def __init__(self, get, pictures, syms, cmap=None):
        np = _np()
        self.patterns, self.at, self.byidx, self.spots, self.looked = [], {}, {}, {}, {}
        keys = sorted((int(p[0], 16), n) for n, p in enumerate(pictures))
        entries_at = syms['t_keys'] + 4 * len(keys)
        lists_at = entries_at + ENTRY_BYTES * len(keys)
        table, lists, seen, key_block = bytearray(), bytearray(), {}, bytearray()
        for n, p in enumerate(pictures):
            key, _src, w, _sw, lines, _shift, kind, how = p
            name = '%s:%s' % (kind, key)
            pic = look(picture(get, p), how)
            for (nm, y, b), v in (cmap or {}).items():
                if nm == name:
                    for i in range(8):
                        if 8 * b + i < pic.shape[1] and pic[y, 8 * b + i] and v[i]:
                            pic[y, 8 * b + i] = v[i]
            core = (pic > 0) & (pic != OUTLINE)
            room = core | _near(core)                  # room for an outline, shown or not: the same pieces either way
            first, spots = len(self.patterns), pieces(room)
            big = np.pad(pic, ((0, 16), (0, 16)))
            for x, y in spots:
                c = big[y:y + 16, x:x + 16]
                self.patterns.append(bytes((c[:, ::2] << 4 | c[:, 1::2]).ravel()))
            self.at[name] = ('at', [(x, y, first + i) for i, (x, y) in enumerate(spots)])
            self.byidx[int(key, 16)] = (name, kind, w, lines, how)
            self.spots[name], self.looked[name] = spots, pic
            offs = bytes(v for x, y in spots for v in (x - 1 & 255, y - 1 & 255))
            if offs not in seen:
                seen[offs] = lists_at + len(lists)
                lists += offs
            over = syms['t_space' if how in ('solid', 'mass') else 't_lines'] >> 8
            table += bytes([len(spots), KINDS.index(kind) << 4, 8 * w, over]) + first.to_bytes(2, 'little') + \
                seen[offs].to_bytes(2, 'little') + bytes([lines])
        for key, n in keys:
            key_block += key.to_bytes(2, 'little') + (entries_at + ENTRY_BYTES * n).to_bytes(2, 'little')
        self.table = bytes(key_block + table + lists)
        if len(self.table) > syms['t_places'] - syms['t_keys']:
            raise ValueError('the lists do not fit: %d bytes' % len(self.table))
        self.table = self.table.ljust(syms['t_places'] - syms['t_keys'], b'\0') + bytes(2 * len(self.patterns))


def recipe(art, pictures, cmap):
    """The same patterns as steps for the start-up (startpics.py)"""
    np = _np()
    ink, clear, line, closed, edge = 1, 2, 4, 8, 16

    def solid(q):
        q.flood(ink | closed, 0, closed)                        # the outside, from the canvas's edge: what is left unmarked is enclosed
        q.near(ink, ink, line)
        q.map({ink: BODY, 0: INSIDE, line: INSIDE, closed | line: OUTLINE}, 0)

    def mass(q):
        q.flood(ink | closed, 0, closed)
        q.near(ink, ink, line)
        q.near(closed, closed, edge)
        q.map({ink | edge: BODY, ink: INSIDE, 0: LIGHT, line: LIGHT, closed | line: OUTLINE}, 0)

    def lines_only(q):
        q.map({ink: BODY}, 0)
    r = startpics.Recipe()
    r.dest(PAT_PAGE // 2)
    for p in pictures:
        key, src, w, sw, lines, shift, kind, how = p
        name, a = '%s:%s' % (kind, key), int(src, 16)
        r.size(8 * w + 2, lines + 2)
        if how == 'spike':
            r.read(clear, a, 4, lines, byte=2, line=8, x=1, y=1, invert=True)     # not-address: the mask bytes
            r.read(ink, a + 1, 4, lines, byte=2, line=8, x=1, y=1)                # not-address: the dots
            lo, hi = CENTRE[0] + 1, CENTRE[1] + 1
            for box in ((0, 0, 8 * w + 2, lo), (0, hi, 8 * w + 2, lines + 2 - hi), (0, lo, lo, hi - lo), (hi, lo, 8 * w + 2 - hi, hi - lo)):
                r.keep(*box, bits=ink)
            r.map({ink: BODY, ink | clear: BODY, clear: INSIDE}, 0)
        else:
            r.read(ink, a, sw, lines, x=1 + 2 * shift, y=1)
            r.piece(how, dict(solid=solid, mass=mass, lines=lines_only)[how])
        painted = [(8 * b, y, v) for (n, y, b), v in (cmap or {}).items() if n == name and any(v)]
        if painted:
            r.paint(painted)
        r.cut([(x, y) for x, y in art.spots[name]])
    return r


def palette():
    out = bytearray()
    for k in KINDS:
        out += bytes((0, BLACK, INSIDE_OF[k], BLACK, DWHITE, DWHITE)) + bytes(FREE)
    out = out.ljust(COVER << 4, b'\0') + bytes(ULA)
    return bytes(out) + bytes(256 - len(out))


class Patch:
    name = 'Motos figures -> hardware sprites over the game\'s own screen (pictures made at start-up)'
    hook_page_data = b''
    tail_addr = None            # not-address: chosen by the converter from the game's free bytes
    uses_printer_buffer = False
    keep_printer_buffer = True  # the program keeps bytes of the 128K's there: the stub puts them back
    setup_call = 0xD000         # not-address: the loader stub's own setup origin

    def __init__(self, prof=None, cmap=None, poke=None, unhook=(), ring=False, turbo=False):
        """poke: {label or (label, offset) or 'palette' or 'how' ({source: how}): what} for a broken build; unhook: places left as the game's
        ('stores': the drawers' stores); ring: the option Figure outlines; turbo: the option Busy-screen slowdown fix."""
        from .build import rom48
        self.prof, self.cmap, self.poke = prof or load_profile(), cmap, dict(poke or {})
        self.ring, self.turbo, self.unhook = ring, turbo, tuple(unhook)
        h = self.prof['hooks']
        self.syms = y = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code, self.code, setup = (bytes.fromhex(h[k]) for k in ('rom', 'code', 'setup'))
        if 'neg_ix' in self.poke:
            at = y['neg_ix'] - y['ROM_ORG']
            self.rom_code = self.rom_code[:at] + self.poke['neg_ix'] + self.rom_code[at + 2:]
        regs = y['ROM_ORG'] + len(self.rom_code)
        self.slot1, self.altrom, self.sinclair_rom = (ALT_PAGE, regs), (y['ROM_ORG'], regs + 20), True
        rom = rom48()
        if regs + 20 > ROM_END or any(b != 0xFF for b in rom[y['ROM_ORG']:regs + 20]):
            raise ValueError('the hooks\' range is not free (0xFF) in the 48K ROM')
        page = bytearray(rom[PAGE:RAM])
        page[y['ROM_ORG'] - PAGE:regs - PAGE] = self.rom_code
        self.page = bytes(page)
        pal = bytearray(palette())
        for i, v in self.poke.get('palette', {}).items():
            pal[i] = v
        self.stub_extra = bytes(setup) + bytes(pal)
        self.sites = []
        for a, name, entry, _n, size in JUMPS:
            if a not in unhook:
                self.sites.append((a, T.expected(name)[:size], (b'\xc3' + y[entry].to_bytes(2, 'little')).ljust(size, b'\0')))
        for a, name, entry, _n in CALLS:
            if a not in unhook:
                self.sites.append((a, T.expected(name)[:3], b'\xcd' + y[entry].to_bytes(2, 'little')))
        if 'stores' not in unhook:
            self.sites += [(int(a, 16), b'\x77', b'\0') for a in self.prof['stores']]
        self.extra_banks, self.pages, self.art = {}, {}, None

    def set_art(self, ram):
        y = self.syms
        pictures = [list(p[:7]) + [self.poke.get('how', {}).get(p[1], p[7])] for p in self.prof['pictures']]
        self.art = art = Art(lambda a: ram[a - RAM], pictures, y, self.cmap)
        page = bytearray(self.code.ljust(PAGE, b'\0'))
        page[y['v_count']] = len(pictures)
        for at, change in (('t_floor', {} if self.ring else {OUTLINE: 0}), ('t_space', {OUTLINE: RING}), ('t_lines', {BODY: RING})):
            page[y[at]:y[at] + 256] = table(change)
        page[y['v_turbo']] = int(self.turbo)
        for k, v in self.poke.items():
            if k in ('palette', 'neg_ix', 'how'):
                continue
            at = y[k] if isinstance(k, str) else y[k[0]] + k[1]
            page[at:at + len(v)] = v
        data = b''.join(art.patterns)
        n = -(-len(data) // RAM)
        tab = bytearray(art.table.ljust(PAGE, b'\0'))
        if len(art.table) > y['t_area'] - y['t_keys']:
            raise ValueError('the places of %d patterns do not fit' % len(art.patterns))
        tab[y['t_slot'] - y['t_keys']:y['t_stamp'] - y['t_keys']] = b'\xff' * (y['t_stamp'] - y['t_slot'])
        self.pages = {HOOK_PAGE: bytes(page), TAB_PAGE: bytes(tab)}
        for i in range(2 * n):
            self.pages[PAT_PAGE + i] = data[PAGE * i:PAGE * (i + 1)].ljust(PAGE, b'\0')
        self.start_pictures = recipe(art, pictures, self.cmap)
        self.extra_banks = {ALT_PAGE // 2: self.page + bytes(PAGE)}
        for p in range(HOOK_PAGE, max(self.pages) + 1, 2):
            self.extra_banks[p // 2] = self.pages.get(p, bytes(PAGE)) + self.pages.get(p + 1, bytes(PAGE))

    def apply(self, snap):
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        for s in T.check(_view(ram)):
            raise ValueError('not the Motos program this was made from: site %s holds %s, expected %s' % (s[0], s[2], s[1]))
        for a in self.prof['stores']:
            if ram[int(a, 16) - RAM] != 0x77:           # not-address: LD (HL),A
                raise ValueError('not the Motos program this was made from: the drawers differ at %s' % a)
        self.set_art(ram)
        self.ram = bytes(ram)
        for a, _old, new in self.sites:
            ram[a - RAM:a - RAM + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:RAM]), bytes(ram[RAM:2 * RAM]), bytes(ram[2 * RAM:])


def _view(ram):
    class View:
        machine = '128K'
        memory = bytes(RAM) + bytes(ram)
    return View


# ---- painting (docs/COLOURS.md, docs/ENGINE_CONTRACT.md) ---------------------------------------------------------------------

COLOURS = 'docs/profiles/motos_colours.json'    # a painted colour map; none yet

RECOLOUR = {'game': GAME, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'roles': dict(banks=tuple(range(PAT_PAGE // 2, PAT_PAGE // 2 + 5)), count=590, body=BODY, inside=INSIDE, outline=OUTLINE),
            'note': 'key = KIND:0xPICTURE:line,byte of the picture\'s box (one dot of margin round it); eight values 1-15, 0 = the default; value 3 '
                    'is the ring that shows over black space only'}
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
    np = _np()
    d = hashlib.md5()
    for p in load_profile()['pictures']:
        dots = picture(peek, p)
        d.update(p[0].encode() + np.packbits(np.asarray(dots)).tobytes())
    return {'schema': 1, 'game': GAME, 'engine': GAME, 'keys': 'motos-1: KIND:0xPICTURE:line,byte', 'inputs': d.hexdigest(), 'geometry': None}


def _build_of(nex, cmap=None):
    from .recolour import banks
    have = banks(nex)
    ram = have[5] + have[2] + have[0]
    hook = have.get(HOOK_PAGE // 2, b'')
    for ring in (False, True):
        for turbo in (False, True):
            p = Patch(cmap=cmap, ring=ring, turbo=turbo)
            if hook[:PAGE] and hook[p.syms['v_turbo']] == int(turbo):
                p.set_art(ram)
                if hook[p.syms['t_floor']:] == (p.pages[HOOK_PAGE] + p.pages[TAB_PAGE])[p.syms['t_floor']:]:
                    return p
    raise ValueError('not a Motos sprite build of this version')


def recolour(nex, cmap):
    from .recolour import banks
    base = _build_of(nex)
    p = Patch(cmap={map_key(k) if isinstance(k, str) else k: v for k, v in cmap.items()}, ring=base.ring, turbo=base.turbo)
    have = banks(nex)
    p.set_art(have[5] + have[2] + have[0])
    new = {b: p.extra_banks[b] for b in range(PAT_PAGE // 2, max(p.extra_banks) + 1)}
    if any(len(have.get(b, b'')) != len(v) for b, v in new.items()):
        raise ValueError('not a Motos sprite build of this version')
    out, changed = startpics.repaint(nex, p, new)
    return out, {'banks changed': changed, 'map entries': len(cmap)}


def paint_figures(nex):
    return _build_of(nex).art.at


# ---- build -------------------------------------------------------------------------------------------------------------------

# name ending, label, the patch's arguments
VARIANTS = (('_sprites', 'Sprites', {}), ('_outlines', 'Outlines', dict(ring=True)), ('_steady', 'No slowdown', dict(turbo=True)))


def build(z80, out, name, say=print):
    import copy
    from . import z80tonex as zt
    from .nextboot import check
    good, patch, main = True, None, None
    cmap = colour_map()
    for tail, label, kw in (('', 'Plain', None),) + VARIANTS:
        if kw is None:
            p = tailplace.PlainAltrom(keep_printer_buffer=True)
        else:
            p = Patch(cmap=cmap, **kw)
        path = os.path.join(out, name + tail + '.nex')
        conv = zt.convert(z80, path, None, True, quiet=True, patch=p)
        at = (conv[1], conv[1] + len(conv[2]))
        bad = check(path, z80, copy.deepcopy(p), at) + check(path, z80, copy.deepcopy(p), at, nexload=True)
        with open(path, 'rb') as f:
            md5 = hashlib.md5(f.read()).hexdigest()
        say('%-11s: %s  %s  tail %04X  boot %s' % (label, os.path.basename(path), md5, conv[1], 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:300]))
        good = good and not bad
        if kw is not None:
            same, told = startpics.line(path)
            say(told)
            good = good and same
        if tail == '_sprites':
            patch = p
    d = {'default': name + '_sprites.nex', 'plain': name + '.nex', 'toggles': {}}
    d['toggles'].update(figoutline.toggle_on(name + '_outlines.nex'))
    d['toggles'][MENU_TURBO] = {'logic': False, 'what': WHAT_TURBO, 'default': name + '_steady.nex', 'loading': None, 'colours': {}}
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        json.dump(d, f, indent=1)
    return good, patch


# ---- the verifier -----------------------------------------------------------------------------------------------------------

RUN_MOST = 2000000            # not-address: instructions of one run of the game's code; a broken return address never comes back
_SIM = []


class _Deaf:
    border = 7


def quick_run(mem, R, start, stop):
    """The game's code on the fast simulator, one for the whole run (building one costs far more than most runs). PC (registers[24])
    is not `stop` when the code ran away."""
    if not _SIM:
        from skoolkit import CSimulator
        _SIM.append(CSimulator(bytearray(65536)))       # not-address: 64K
        _SIM[0].set_tracer(_Deaf())                     # trace() wants one; with no port methods it hears none
    s = _SIM[0]
    s.memory[:] = mem
    for i in range(len(R)):
        s.registers[i] = R[i]
    s.trace(start, stop, RUN_MOST, 0, False, None, None, [0] * 8, None, None)
    return bytearray(s.memory), list(s.registers)


class Next(hooklib.NextModel):
    """hooklib's Next with slots 0 and 1, the sprites' palette and the clip window."""

    def __init__(self, sim, patch, rom, **k):
        self.lib, self.rom = patch.pages, rom
        self.own = {HOOK_PAGE: bytearray(patch.pages[HOOK_PAGE]), TAB_PAGE: bytearray(patch.pages[TAB_PAGE])}   # pages the hooks write
        self.hook, self.tab = self.own[HOOK_PAGE], self.own[TAB_PAGE]
        self.slots, self.colour, self.at, self.loads = {0: 0xFF, 1: 0xFF}, [0] * 256, 0, 0
        self.clip, self.clip_i = [0, 255, 0, 191], 0
        hooklib.NextModel.__init__(self, sim, **k)

    def slot_to(self, s, v):
        old, at, mem = self.slots[s], s * PAGE, self.sim.memory
        if old == v:
            return
        now = bytes(mem[at:at + PAGE])
        if old in self.own:
            self.own[old][:] = now
        elif now != (self.rom[at:at + PAGE] if old == 0xFF else self.lib[old]):
            self.c['a page of the pictures or the ROM was written!'] += 1
        mem[at:at + PAGE] = self.rom[at:at + PAGE] if v == 0xFF else self.own.get(v) or self.lib[v]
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
        elif reg == 0x1C and v & 2:             # not-address: NextReg number
            self.clip_i = 0
        elif reg == 0x19:                       # not-address: NextReg number
            self.clip[self.clip_i] = v
            self.clip_i = self.clip_i + 1 & 3

    def write_port(self, regs, port, value, *x):
        if port & 255 == 0x5B:                  # not-address: sprite patterns
            if self.pidx % PAT == 0:
                self.loads += 1
                n = self.pidx // PAT
                if n < PLACES and any(a[3] & 0x80 and (a[3] & 0x3F) * 2 + (a[4] >> 6 & 1) == n for a in self.attrs):
                    self.c['a pattern on show is overwritten!'] += 1
            self.pattern[self.pidx] = value
            self.pidx = (self.pidx + 1) & 0x3FFF        # not-address: the size of the pattern memory
        else:
            hooklib.NextModel.write_port(self, regs, port, value, *x)

    def sprites(self):
        """[(x, y, pattern place, first colour, flips)] of those on show, later in front; flips: 1 in x, 2 in y"""
        out = []
        for a in self.attrs:
            if a[3] & 0x80:
                if a[3] & 0x40 == 0 or a[4] & 0xBE != 0x80 or a[2] & 0x02:
                    raise ValueError('a sprite of another kind: %s' % a)
                y = a[1] + 256 * (a[4] & 1)
                if y >= 400:            # not-address: the nine bits' negative places
                    y -= 512
                x = a[0] + 256 * (a[2] & 1)
                if x >= 300:            # not-address: as above
                    x -= 512
                out.append((x - 32, y - 32, (a[3] & 0x3F) * 2 + (a[4] >> 6 & 1), a[2] & 0xF0, (a[2] >> 3 & 1) | (a[2] >> 1 & 2)))
        return out

    def dots(self, place, flips=0):
        np = _np()
        b = np.frombuffer(bytes(self.pattern[PAT * place:PAT * place + PAT]), np.uint8).reshape(16, 8)
        d = np.stack((b >> 4, b & 15), 2).reshape(16, 16)
        if flips & 1:
            d = d[:, ::-1]
        return d[::-1] if flips & 2 else d


def lay(area, pic, x, y):
    """pic's dots that are not 0 into area (192 x 192) at x, y, cut at the view"""
    h, w = pic.shape
    y0, y1, x0, x1 = max(0, y), min(VIEW, y + h), max(0, x), min(VIEW, x + w)
    if y0 < y1 and x0 < x1:
        p = pic[y0 - y:y1 - y, x0 - x:x1 - x]
        area[y0:y1, x0:x1][p != 0] = p[p != 0]


def places(off, w8, lines):
    """Where a figure at buffer place off shows: the place itself, and where the ring takes it on"""
    y, x = divmod(off, STRIDE)
    x *= 8
    out = [(x, y)]
    if x + w8 > VIEW:
        out.append((x - VIEW, y + 1))
    if y + lines > VIEW:
        out.append((x, y - VIEW))
        if x + w8 > VIEW:
            out.append((x - VIEW, y - VIEW + 1))
    return out


def in_ring(off, y, x):
    """The buffer bits of a figure's dots (rows y, columns x): a line's start goes round the ring, its bytes run straight on
    and past the ring's end are lost"""
    at = (off + y * STRIDE) % BUFLEN * 8 + x
    return at[at < BUFLEN * 8]


# ---- the rules of the look, told here once more on their own (no word of look(), of the tables or of the hooks) ----

MASSES = ((0xD4C0, 0xD520), (0xD700, 0xD760))   # not-address: the two creatures that are mostly black, all frames
LINE, COLOUR, WHITE, ROUND = 1, 2, 3, 4         # a dot: black line, the kind's colour, white, the ring's place


def rule(get, p):
    """What each dot of a picture is, with its margin, from the game's own dots: a wave from outside finds what is enclosed"""
    np = _np()
    ink = picture(get, p)
    kind, src = p[6], int(p[1], 16)
    if kind == 'spike':
        ink, cleared = (np.pad(v, 1) for v in ink)
        row, col = np.indices(ink.shape)
        middle = (row > 8) & (row < 25) & (col > 8) & (col < 25)        # not-address: the coloured cells, with the margin
        return np.where(ink, LINE, np.where(cleared & middle, COLOUR, 0)).astype(np.uint8)
    ink = np.pad(ink, 1)
    if kind == 'effect':
        return np.where(ink, LINE, 0).astype(np.uint8)
    out = np.zeros((ink.shape[0] + 2, ink.shape[1] + 2), bool)
    out[0], out[-1], out[:, 0], out[:, -1] = True, True, True, True
    free, old = np.pad(~ink, 1), 0
    while out.sum() != old:
        old = out.sum()
        out[1:-1, 1:-1] |= free[1:-1, 1:-1] & (out[:-2, 1:-1] | out[2:, 1:-1] | out[1:-1, :-2] | out[1:-1, 2:])
    beside = (out[:-2, 1:-1] | out[2:, 1:-1] | out[1:-1, :-2] | out[1:-1, 2:])
    out = out[1:-1, 1:-1]
    filled = np.pad(~out, 1)
    ring = out & (filled[:-2, 1:-1] | filled[2:, 1:-1] | filled[1:-1, :-2] | filled[1:-1, 2:])
    if kind in ('ball', 'big') or kind == 'enemy' and any(a <= src < b for a, b in MASSES):
        got = np.where(ink, np.where(beside, LINE, COLOUR), WHITE)
    else:
        got = np.where(ink, LINE, COLOUR)
    return np.where(out, np.where(ring, ROUND, 0), got).astype(np.uint8)


def shown_as(kind, outlines):
    """-> (over floor, over black space): for each dot of rule() the palette entry it must show in, 0 = nothing"""
    if kind in ('effect', 'spike'):
        return (0, BODY, INSIDE, 0, 0), (0, RING, INSIDE, 0, 0)
    return (0, BODY, INSIDE, LIGHT, OUTLINE if outlines else 0), (0, BODY, INSIDE, LIGHT, RING)


Item = collections.namedtuple('Item', 'name off turns spike w lines')


class Checker:
    """Original and build from one state at every patched place, over any source of states: a recording or made-up ones."""

    def __init__(self, patch, collect=0, speed=0):
        from .build import rom48
        from .sk import _rw_simulator
        if patch.art is None:
            raise ValueError('the patch has no pictures yet: apply() it to the snapshot first')
        self.rom = bytes(rom48())
        rom = bytearray(self.rom)
        rom[patch.syms['ROM_ORG']:patch.syms['ROM_ORG'] + len(patch.rom_code)] = patch.rom_code
        self.build_rom = bytes(rom)
        self.patch, self.speed = patch, speed
        self.sim = _rw_simulator()(bytearray(0x10000), {}, config={'int_active': 0})       # not-address: 64K
        self.sim.memory[:RAM] = self.build_rom
        self.nx = Next(self.sim, patch, self.build_rom, speed=speed, fast=FAST)
        self.byaddr = {a for a, _o, _n in patch.sites}
        self.c, self.ex = collections.Counter(), collections.defaultdict(list)
        self.states, self.kept, self.collect, self.frame = [], collections.Counter(), collect, 0
        self.rules = {}                             # name: rule() of the picture
        for p in patch.prof['pictures']:
            self.rules['%s:%s' % (p[6], p[0])] = rule(lambda a: patch.ram[a - RAM], p)
        for (name, y, b), v in (patch.cmap or {}).items():          # a painted dot shows its entry on any ground
            d = self.rules[name][y, 8 * b:8 * b + 8]
            d[:] = [16 + e if e and o else o for e, o in zip(v, d)]
        self.seen, self.own = spritecheck.Passes(), lookcheck.Own()
        self.items, self.rdiff = [], collections.defaultdict(collections.Counter)
        self.printed = set()                        # cells of the view the printer wrote since the buffer was copied over them
        self.full = 0                               # every dot of every drawer compared (else every 8th draw)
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

    def reset(self):
        """A window's start: both sides know no figure"""
        for page, now in self.nx.own.items():
            now[:] = self.patch.pages[page]
        for a in self.nx.attrs:
            a[3] = 0
        self.items, self.printed = [], set()

    def fail(self, k, info=()):
        self.c[k + '!'] += 1
        if len(self.ex[k]) < 5:
            self.ex[k].append((self.frame,) + tuple(info))

    def stop_of(self, pc, R, mem):
        """Where the original is when the patched place is behind it"""
        if pc in COPIES or pc == PRINT:
            return pc + 3
        return word(mem, R[12])

    def patched(self, pc, R, mem, stop, interrupt=None):
        """-> error or None; the machine is left as the patched code leaves it. interrupt: inject one after so many instructions"""
        sim, nx = self.sim, self.nx
        m, r, ops = sim.memory, sim.registers, sim.opcodes
        m[RAM:] = mem[RAM:]
        for a, _old, new in self.patch.sites:
            m[a:a + len(new)] = new
        r[:] = R
        nx.t_last = R[25]
        r[24], low, n = pc, R[12], 0
        while n < 200000:                      # not-address: instruction budget
            p = r[24]
            if n and p == stop and r[12] == (R[12] if pc in COPIES or pc == PRINT else R[12] + 2):
                self.depth, self.steps = R[12] - low, n
                return None
            if p >= RAM and nx.slots == {0: 0xFF, 1: 0xFF} and n:     # the game's own code: on the fast simulator
                back = word(m, r[12])
                if back != p:
                    m2, r2 = quick_run(m, list(r), p, back)
                    if r2[24] != back:
                        break
                    m[RAM:] = m2[RAM:]
                    r[:] = r2
                    n += 1
                    continue
            ops[m[p]]()
            n += 1
            if interrupt is not None and n >= interrupt and r[26]:
                self.interrupt(sim)
                interrupt = None
            if nx.slots[0] == 0xFF:
                low = min(low, r[12])
        return 'the patched code did not come back'

    def plain(self, pc, R, mem, stop):
        """The original with an interrupt taken first, on the same machine -> (registers, RAM)"""
        m, r, ops = self.sim.memory, self.sim.registers, self.sim.opcodes
        self.nx.slot_to(0, 0xFF)
        m[RAM:] = mem[RAM:]
        r[:] = R
        r[24] = pc
        self.interrupt(self.sim)
        for n in range(400000):                 # not-address: instruction budget
            if n and r[24] == pc and r[12] == R[12]:
                break
            ops[m[r[24]]]()
        r[26] = R[26]
        m2, r2 = quick_run(m, list(r), pc, stop)
        return r2, bytearray(m2[RAM:])

    def interrupt(self, sim):
        """An IM 2 interrupt taken now"""
        m, r = sim.memory, sim.registers
        r[12] = r[12] - 2 & 0xFFFF
        m[r[12]], m[r[12] + 1] = r[24] & 255, r[24] >> 8
        r[24] = word(m, (r[14] << 8 | 0xFF) & 0xFFFF)
        r[15] = r[15] & 0x80 | (r[15] + 1) & 0x7F
        r[26] = 0

    # ---- the model: what the list must hold ------------------------------------------------------------------------------
    def pick(self, mem, de, w):
        """-> (key, turns in y) of the picture a drawer is given"""
        lines, step = mem[LINES], word(mem, STEP)
        flip = 0
        if step != 1:
            de, flip = de - (lines - 1) * w & 0xFFFF, 2
        if SET >> 8 <= de >> 8 < SET_END >> 8:
            frame_len, src_len, one = (0xC0, 0x20, 0x30) if w != 4 else (0x180, 0x48, 0x60)          # not-address: the set's layout
            f, rest = divmod(de - SET, frame_len)
            de = word(mem, VAR_ENEMY) + f * src_len + rest // one & 0xFFFF
        return de, flip, lines

    def draw(self, pc, R, mem):
        """A drawer of the original is about to run"""
        w, mir = DRAW_AT[pc]
        hl, de = R[6] << 8 | R[7], R[4] << 8 | R[5]
        key, flip, lines = self.pick(mem, de, w)
        have = self.patch.art.byidx.get(key)
        self.c['draws'] += 1
        if have is None or have[2] != w or have[3] != lines:
            self.c['unlisted picture %04X w%d l%d' % (key, w, lines)] += 1
            return self.fail('an unlisted picture', ('%04X' % key, w, lines))
        name, kind = have[0], have[1]
        item = Item(name, (hl - BUFFER) & 0xFFFF, mir | flip, 0, w, lines)
        self.items.append(item)
        self.c['most figures'] = max(self.c['most figures'], len(self.items))
        if self.full or self.c['draws'] % 8 == 1:
            self.check_dots(item, kind, pc, R, mem)

    def ink(self, name):
        """The dots of the build's picture that are the original's black ones"""
        pic, how = self.patch.art.looked[name][1:-1, 1:-1], self.patch.art.byidx[int(name.split(':')[1], 16)][4]
        return (pic == BODY) | (pic == INSIDE) if how == 'mass' else pic == BODY

    def check_dots(self, item, kind, pc, R, mem):
        """The original's drawer on an empty buffer sets exactly the body's dots at the item's place"""
        np = _np()
        clean = bytearray(mem)
        clean[BUFFER:BUFFER + BUFLEN] = bytes(BUFLEN)
        m2, _r = quick_run(clean, R, pc, word(mem, R[12]))
        theirs = np.unpackbits(np.frombuffer(bytes(m2[BUFFER:BUFFER + BUFLEN]), np.uint8))
        body = self.ink(item.name)
        if item.turns & 1:
            body = body[:, ::-1]
        if item.turns & 2:
            body = body[::-1]
        y, x = np.nonzero(body)
        mine = np.zeros(BUFLEN * 8, np.uint8)
        mine[in_ring(item.off, y, x)] = 1
        self.c['pictures checked dot by dot'] += 1
        self.own.add(self.frame, kind, zip(*(v.tolist() for v in np.nonzero(mine.reshape(1, -1)))),
                     zip(*(v.tolist() for v in np.nonzero(theirs.reshape(1, -1)))))
        if (mine != theirs).any():
            self.fail('a figure is not the original\'s', (item.name, item.turns, int((mine != theirs).sum())))

    def forget(self, pc, R):
        w, de = RESTORE_AT[pc], R[4] << 8 | R[5]
        off = (de - BUFFER) & 0xFFFF
        for i in range(len(self.items) - 1, -1, -1):
            it = self.items[i]
            if it.off == off and it.w == w and not it.spike:
                del self.items[i]
                return
        self.c['restores of nothing noted'] += 1

    def spikes(self, mem):
        self.items = [i for i in self.items if not i.spike]
        for k in range(5):
            a = word(mem, SPIKE_LIST + 8 * k)
            if not a:
                break
            name, _kind, w, lines, _how = self.patch.art.byidx[SPIKE_ART]
            self.items.append(Item(name, (a - BUFFER) & 0xFFFF, 0, 1, w, lines))

    def want(self, after):
        """The figures as they must stand on the view, each dot by the ground its cell of the screen shows (after: the original's
        memory behind its copy)"""
        np, c = _np(), self.c
        want = np.zeros((VIEW, VIEW), np.uint16)
        paper = np.frombuffer(bytes(after[0x5800:0x5B00]), np.uint8).reshape(24, 32)[:, :24] & 0x38       # not-address: the screen's colours
        space = np.kron(paper == 0, np.ones((8, 8), bool))
        for it in self.items:
            kind = it.name.split(':')[0]
            d = self.rules[it.name]
            d = d[:, ::-1] if it.turns & 1 else d
            d = d[::-1] if it.turns & 2 else d
            first = KINDS.index(kind) << 4
            floor, black = (np.array([e and 256 * e + self.pal[first + e] for e in t + (0,) * 11 + tuple(range(16))], np.uint16)
                            for t in shown_as(kind, self.patch.ring))
            for x, y in places(it.off, 8 * it.w, it.lines):
                y0, y1, x0, x1 = max(0, y - 1), min(VIEW, y - 1 + d.shape[0]), max(0, x - 1), min(VIEW, x - 1 + d.shape[1])
                if y0 >= y1 or x0 >= x1:
                    continue
                part, over = d[y0 - y + 1:y1 - y + 1, x0 - x + 1:x1 - x + 1], space[y0:y1, x0:x1]
                dots = np.where(over, black[part], floor[part])
                want[y0:y1, x0:x1][dots != 0] = dots[dots != 0]
                own = over[part != 0]
                if own.size:
                    c['%s: %s' % ('lines alone' if kind in ('effect', 'spike') else 'solid figures',
                                  'over floor' if not own.any() else 'over space' if own.all() else 'over both')] += 1
        return want

    def covered(self, mem, want):
        """The printed cells that lie over a figure's sprite show the screen's own cell, in front"""
        np = _np()
        boxes = [s for s in self.nx.sprites() if s[3] != COVER << 4]
        used = 0
        for row in range(24):                       # not-address: rows
            for col in range(0, 24, 2):             # not-address: columns, two a sprite
                two = [c for c in (col, col + 1) if (c, row) in self.printed]
                if not two or used >= COVERS or not any(-16 < s[0] - 8 * col < 16 and -16 < s[1] - 8 * row < 8 for s in boxes):
                    continue
                used += 1
                for c in two:
                    at = mem[0x5800 + 32 * row + c]         # not-address: the screen's colours
                    ink, paper = (at & 7) | (at >> 3 & 8), (at >> 3 & 7) | (at >> 3 & 8)
                    for j in range(8):
                        line = mem[0x4000 | (row & 0x18) << 8 | j << 8 | (row & 7) << 5 | c]          # not-address: the screen
                        for i in range(8):
                            e = (ink if line & 0x80 >> i else paper) or 8
                            want[8 * row + j, 8 * c + i] = 256 * e + self.pal[(COVER << 4) + e]
        self.c['cells covered'] = max(self.c['cells covered'], used)

    def have(self, shown):
        np, nx = _np(), self.nx
        have = np.zeros((VIEW, VIEW), np.uint16)
        for x, y, place, first, flips in shown:
            d = nx.dots(place, flips)
            table = np.array([0] + [256 * e + nx.colour[first + e] for e in range(1, 16)], np.uint16)
            lay(have, table[d], x, y)
        return have

    def compare(self, mem, name):
        np, c, nx = _np(), self.c, self.nx
        shown = nx.sprites()
        after = self.after or quick_run(mem, self.R, self.pc, self.stop_of(self.pc, self.R, mem))[0]
        want = self.want(after)
        if self.printed:
            self.covered(after, want)
        have = self.have(shown)
        c['sprite layers compared'] += 1
        c['sprite dots compared'] += int((want != 0).sum())
        c['most sprites'] = max(c['most sprites'], len(shown))
        lines = np.zeros(512, np.int32)
        for _x, y, *_r in shown:
            lines[y + 64:y + 80] += 1
        c['most sprites on a line'] = max(c['most sprites on a line'], int(lines.max()))
        c['most patterns on show'] = max(c['most patterns on show'], len({s[2] for s in shown}))
        if nx.clip != [0, VIEW - 1, 0, VIEW - 1]:
            self.fail('the clip window is not the view', (nx.clip,))
        if (want != have).any():
            y, x = [int(v[0]) for v in np.nonzero(want != have)]
            self.fail('the figures are not the original\'s', (name, int((want != have).sum()), 'x %d y %d' % (x, y), hex(want[y, x]), hex(have[y, x])))
        if nx.hook[self.patch.syms['v_bad']]:
            self.fail('the build found no room or no picture', (name,))
        # every figure has its pieces (counted from its own entry, not from the sprites)
        n = [len(self.patch.art.spots[it.name]) for it in self.items]
        need = sum(k * len(places(it.off, 8 * it.w, it.lines)) for k, it in zip(n, self.items))
        figs = ['%d' % i for i in range(len(self.items))]
        self.seen.add(self.frame, figs, figs if need == sum(s[3] != COVER << 4 for s in shown) else [])
        # no figure stays noted that the original's buffer no longer holds (spikes aside, they cut into what lies under)
        buf = np.unpackbits(np.frombuffer(bytes(mem[BUFFER:BUFFER + BUFLEN]), np.uint8))
        under = np.zeros(BUFLEN * 8, bool)
        for it in self.items:
            if it.spike:
                y, x = np.mgrid[0:32, 0:32]
                under[((it.off + y * STRIDE) * 8 + x) % (BUFLEN * 8)] = True
        for it in self.items:
            if it.spike:
                continue
            body = self.ink(it.name)
            body = body[:, ::-1] if it.turns & 1 else body
            body = body[::-1] if it.turns & 2 else body
            y, x = np.nonzero(body)
            at = in_ring(it.off, y, x)
            c['noted figures looked for in the buffer'] += 1
            if not (buf[at] | under[at]).all():
                self.fail('a noted figure the original no longer holds', (name, it.name, it.off))

    def on_pc(self, pc, sim):
        m = sim.memory
        mem = self.rom + bytes(m[RAM:]) if isinstance(m, bytearray) else self.rom + bytes(m.memory[1]) + bytes(m.memory[2]) + bytes(m.memory[3])
        self.step(pc, list(sim.registers), mem)

    def step(self, pc, R, mem, speed=None):
        nx, c, name = self.nx, self.c, NAMES[pc]
        if pc in (BODY_COPY,):
            return None
        c[name] += 1
        self.pc, self.R, self.after = pc, R, None
        if pc in (COPY_FIRST, COPY_LOOP, CLS):
            self.printed = set()
        elif pc == COPY_PARTS:
            self.printed = {(x, y) for x, y in self.printed if not 18 <= y <= 21}       # not-address: the rows this copy brings
        elif pc == PRINT and mem[COLUMN] & 31 < 24 and mem[ROW] < 24:                   # not-address: the view
            self.printed.add((mem[COLUMN] & 31, mem[ROW]))
        if pc in DRAW_AT:
            self.draw(pc, R, mem)
        elif pc in RESTORE_AT:
            self.forget(pc, R)
        elif pc == SPIKES:
            self.spikes(mem)
        elif pc == CLEAR:
            self.items = []
        if self.collect and self.kept[pc] < self.collect:
            self.kept[pc] += 1
            self.states.append((pc, list(R), mem, list(self.items)))
        if pc not in self.byaddr:               # a place left unhooked (a planted fault): what the screen shows there
            return self.shown(pc, mem, name)
        if speed is not None:
            nx.set_speed(speed)
        was = nx.nr[7] & 3
        stop = self.stop_of(pc, R, mem)
        nx.real, nx.t_last = nx.now(), R[25]
        nx.R[25] = R[25]
        t0, loads = nx.real, nx.loads
        mo, ro = quick_run(mem, R, pc, stop)
        self.after = mo
        err = self.patched(pc, R, mem, stop)
        if err:
            return self.fail(err, (name,))
        m, r = self.sim.memory, list(self.sim.registers)
        spent = nx.now() - t0
        c['T original'] += ro[25] - R[25]
        c['T build'] += round(spent)
        c['T of ' + name] += round(spent - (ro[25] - R[25]))
        c['T most ' + name] = max(c['T most ' + name], round(spent - (ro[25] - R[25])))
        c['most patterns loaded at once'] = max(c['most patterns loaded at once'], nx.loads - loads)
        c['patterns loaded'] += nx.loads - loads
        if nx.nr[7] & 3 != was:
            self.fail('speed not given back', (name, nx.nr[7]))
        if nx.slots != {0: 0xFF, 1: 0xFF}:
            self.fail('ROM not back', (name,))
        c['stack, most bytes'] = max(c['stack, most bytes'], self.depth)
        if self.depth > STACK_MAX:
            self.fail('too much stack', (name, self.depth))
        d = [(i, ro[i], r[i]) for i in CMP if ro[i] != r[i]]
        if d:
            self.fail('registers differ', (name, d))
            for i, a, b in d:
                if i == 15:                     # not-address: R
                    self.rdiff[D_NAMES[pc]][(a - b) & 0x7F] += 1
        a, b = bytearray(mo[RAM:]), bytearray(m[RAM:])
        for x, old, new in self.patch.sites:
            b[x - RAM:x - RAM + len(new)] = mem[x:x + len(new)]
        lo, hi = R[12] - STACK_MAX - RAM, R[12] - RAM
        a[lo:hi] = b[lo:hi]
        if pc in DRAW_AT:                       # the build's drawer leaves the buffer as it was
            b0, b1 = BUFFER - RAM, BUFFER + BUFLEN + OVER - RAM
            if bytes(b[b0:b1]) != bytes(mem[BUFFER:BUFFER + BUFLEN + OVER]):
                self.fail('the drawer writes the buffer', (name,))
            a[b0:b1] = b[b0:b1]
        if a != b:
            where = [i for i in range(len(a)) if a[i] != b[i]]
            self.fail('memory differs', (name, len(where), ['%04X' % (i + RAM) for i in where[:6]]))
        self.shown(pc, mem, name)
        for k, v in list(nx.c.items()):
            if v:
                self.fail(k.rstrip('!'), (name, v))
                nx.c[k] = 0

    def shown(self, pc, mem, name):
        """Behind a patched place: the sprites the Next then shows"""
        nx, c = self.nx, self.c
        if pc in COPIES:
            self.compare(mem, name)
        elif pc == CLS:
            c['sprites left after a clear'] += len(nx.sprites())
            if nx.sprites():
                self.fail('sprites left after a clear', (name, len(nx.sprites())))
        elif pc == PRINT:
            col, row = mem[COLUMN] & 31, mem[ROW]
            if col < 24:                        # not-address: the view's columns
                over = [s for s in nx.sprites() if -16 < s[0] - 8 * col < 8 and -16 < s[1] - 8 * row < 8]
                c['printed cells over the view'] += 1
                if over:
                    self.fail('a sprite over a printed cell', (col, row, len(over)))

    @property
    def pal(self):
        return getattr(self.patch, 'want_pal', None) or self.patch.stub_extra[-256:]

    def result(self):
        self.c['frames'] = self.frame
        return self.c, dict(self.ex)


def verify(patch, rzx_path, stop=None, collect=0, progress=None, windows=None):
    """Replay the original -> (Counter, examples[, states]); failures end in '!'."""
    from . import rzx as RZ
    chk = Checker(patch, collect)

    def frame_end(sim):
        chk.frame += 1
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


# ---- unit cases and broken builds ----------------------------------------------------------------------------------------

UNIT_EX = {}


class Scene:
    """Made-up figures on the start state: the game's own drawer, restore, copy and clear from made-up registers"""

    def __init__(self, chk, ram):
        self.chk = chk
        self.m = bytearray(chk.rom) + bytearray(ram)
        self.m[BUFFER:BUFFER + BUFLEN] = bytes(BUFLEN)
        self.sp = 0x6000            # not-address: a stack where the game has its own
        self.save = 0x6E00          # not-address: a save area of the game's
        self.drawn = []

    def regs(self, sp):
        R = [0x55] * 29
        R[12], R[14], R[15], R[24], R[25] = sp, 0xBE, 0x22, 0, 0                  # not-address: I, R
        R[26], R[27], R[28] = 1, 2, 0
        return R

    def go(self, pc, R, speed=None):
        """The original runs on: the made machine follows it"""
        m = self.m
        self.chk.step(pc, R, bytes(m), speed)
        stop = self.chk.stop_of(pc, R, m)
        m2, _r = quick_run(m, R, pc, stop)
        self.m = bytearray(m2)

    def ground(self, space):
        """The buffer's colours, as the game sets them: by tiles of 2 x 2 cells from the second row and column on; black space
        where space(tile's column, row), the rim space too"""
        def dark(c, r):
            return c in (0, 23) or r in (0, 23) or space((c - 1) // 2, (r - 1) // 2)         # not-address: the rim's cells
        self.m[BUFCOLOURS:BUFCOLOURS + 576] = bytes(7 if dark(i % 24, i // 24) else 0x38 for i in range(576))      # not-address: colours

    def call(self, ret=0x8000):     # not-address: a made-up caller of the case
        self.m[self.sp - 2:self.sp] = ret.to_bytes(2, 'little')
        return self.regs(self.sp - 2)

    def figure(self, p, off, mirrored=0, flip=0, speed=None, save=None):
        """Draw picture p (a profile row) at buffer place off"""
        key, src, w, sw, lines, shift, kind, _how = p
        key, m = int(key, 16), self.m
        if kind == 'spike':
            return self.spikes([off])
        pc = next(d[0] for d in DRAWS if d[5] == w and d[6] == mirrored)
        base = key
        if kind in ('enemy', 'big') and w - sw == 1:
            one = 0x30 if w != 4 else 0x60          # not-address: a shift of the set
            sh = shift
            base = SET + sh * one
            m[VAR_ENEMY:VAR_ENEMY + 2] = int(src, 16).to_bytes(2, 'little')
            for y in range(lines):              # the set's picture as the game would have made it
                row = int.from_bytes(bytes(m[int(src, 16) + y * sw:int(src, 16) + y * sw + sw]) + b'\0', 'big') >> 2 * sh
                m[base + y * w:base + y * w + w] = row.to_bytes(w, 'big')
        m[LINES] = lines
        m[STEP:STEP + 2] = (1 if not flip else (1 - 2 * w) & 0xFFFF).to_bytes(2, 'little')
        de = base + (flip and (lines - 1) * w)
        area = self.save if save is None else save
        self.save = area + lines * w if save is None else self.save
        if self.save > 0x6F00:                  # not-address: the area's end
            self.save = 0x6E00                  # not-address: the made area again
        R = self.call()
        hl = BUFFER + off % BUFLEN
        R[0], R[2], R[3], R[4], R[5], R[6], R[7] = 0, lines, 0xC0, de >> 8, de & 255, hl >> 8, hl & 255       # not-address: the mirror table's page
        R[10], R[11] = area >> 8, area & 255
        self.go(pc, R, speed)
        self.drawn.append((w, area, BUFFER + off % BUFLEN, lines))

    def restore(self, i=-1, speed=None):
        w, area, at, lines = self.drawn.pop(i)
        pc = next(r[0] for r in RESTORES if r[5] == w)
        self.m[LINES] = lines
        R = self.call()
        R[4], R[5], R[6], R[7] = at >> 8, at & 255, area >> 8, area & 255
        self.go(pc, R, speed)

    def spikes(self, offs):
        m = self.m
        for k in range(5):
            a = BUFFER + offs[k] if k < len(offs) else 0
            m[SPIKE_LIST + 8 * k:SPIKE_LIST + 8 * k + 2] = a.to_bytes(2, 'little')
            m[SPIKE_LIST + 8 * k + 2:SPIKE_LIST + 8 * k + 4] = (0xBB08 + 25).to_bytes(2, 'little')        # not-address: the buffer's colours
        self.go(SPIKES, self.call())

    def copy(self, pc=COPY_LOOP, speed=None, left=6):
        m = self.m
        m[0xA3B0:0xA3B2] = (0xEE00).to_bytes(2, 'little')                  # not-address: the copy's border list
        R = self.regs(self.sp)
        if pc == COPY_PARTS:
            R[0], R[2], R[3], R[4], R[5], R[6], R[7] = 0, 4, 0xFF, 0x50, 0x40, 0xB6, 0x80                  # not-address: the parts screen's own
            R[2], R[3] = 4, 0xFF
            R[8], R[9] = 0xEE, 0x00
            m[self.sp:self.sp + 2] = bytes((0, left))                      # the game's loop count
        self.go(pc, R, speed)

    def clear(self, speed=None):
        self.go(CLEAR, self.call(), speed)
        self.drawn = []

    def cls(self, speed=None):
        self.go(CLS, self.call(), speed)

    def print_at(self, col, row, speed=None):
        self.m[COLUMN], self.m[ROW] = col, row
        R = self.regs(self.sp)
        R[4], R[5] = 0x58, col                  # not-address: the attribute's place
        R[6], R[7] = 0x3D, 0                    # not-address: a font place
        self.go(PRINT, R, speed)


def interrupts(chk, states, every=1, enough=None):
    """An interrupt taken inside a hook, at every `every`th instruction of it, against the same interrupt taken in the original
    before the place: the same registers with R and memory, the game's counter one up in both. -> cases"""
    n = 0
    for pc, R, mem, items in states:
        if not R[26]:                           # the game has interrupts off here (the screen clear, between its DI and EI)
            continue
        stop = chk.stop_of(pc, R, mem)

        def fresh():
            chk.reset()
            _load(chk, items)
        fresh()
        if chk.patched(pc, R, mem, stop):
            continue
        total = chk.steps
        ro, mo = chk.plain(pc, R, mem, stop)
        for k in range(1, total, every):          # (the last step may be the game's own, run fast: nothing of a hook)
            fresh()
            err = chk.patched(pc, R, mem, stop, interrupt=k)
            n += 1
            r = list(chk.sim.registers)
            if err:
                chk.fail('interrupt: ' + err, (k,))
                continue
            d = [(i, ro[i], r[i]) for i in CMP if ro[i] != r[i] and i != 26]
            a, b = bytearray(mo), bytearray(chk.sim.memory[RAM:])
            for x, _old, new in chk.patch.sites:
                b[x - RAM:x - RAM + len(new)] = mem[x:x + len(new)]
            a[R[12] - STACK_MAX - RAM:R[12] - RAM] = b[R[12] - STACK_MAX - RAM:R[12] - RAM]
            if pc in DRAW_AT:
                a[BUFFER - RAM:BUFFER + BUFLEN + OVER - RAM] = b[BUFFER - RAM:BUFFER + BUFLEN + OVER - RAM]
            if d:
                chk.fail('interrupt: registers differ', (NAMES[pc], k, d))
            if a != b:
                chk.fail('interrupt: memory differs', (NAMES[pc], k, ['%04X' % (i + RAM) for i in range(len(a)) if a[i] != b[i]][:6]))
            if chk.sim.memory[TICKS] not in (mem[TICKS] + 1 & 255, 0):              # counted (and started again at its full)
                chk.fail('interrupt: not counted once', (NAMES[pc], k))
            if enough and sum(v for q, v in chk.c.items() if q.endswith('!')) >= enough:
                return n
    return n


def _load(chk, items):
    """The build's list as the model has it (for a state taken out of a replay)"""
    y, hook, tab = chk.patch.syms, chk.nx.hook, chk.nx.tab
    art = chk.patch.art
    addr = {}
    for i in range(hook[y['v_count']]):
        addr[art.byidx[word(tab, 4 * i)][0]] = word(tab, 4 * i + 2)
    for i, it in enumerate(items[:MOST]):
        at = y['list'] + ITEM * i
        hook[at:at + ITEM] = addr[it.name].to_bytes(2, 'little') + it.off.to_bytes(2, 'little') + bytes([it.turns, it.spike])
    hook[y['v_cnt']] = min(len(items), MOST)
    chk.items = list(items)


def unit_tests(patch, states=(), enough=None, irq_every=7):
    """Every picture at every edge, mirrored and upside down; restores, spikes, the three copies, the clears, the printer, four
    speeds; an interrupt inside the hooks. enough: stop at so many failures (a broken build)."""
    chk = Checker(patch)
    chk.full = 1

    def full():
        return enough and sum(v for k, v in chk.c.items() if k.endswith('!')) >= enough
    pics = patch.prof['pictures']
    by = {p[0]: p for p in pics}
    player, ball = by['0xC740'], by['0xD400']
    irqs = 0
    try:
        sc = Scene(chk, patch.ram)
        sc.cls()
        burst = next(p for p in pics if p[6] == 'effect' and p[4] >= 16)
        sc.ground(GROUNDS[1])
        sc.figure(burst, 24 * 40 + 3)
        sc.copy()
        sc.ground(GROUNDS[0])
        sc.copy()
        sc.restore()
        sc.figure(ball, 24 * 140 + 6)
        sc.copy()
        for col in range(4, 12):
            sc.print_at(col, 18)
            sc.print_at(col, 17)
        sc.copy(COPY_PARTS)
        sc.copy(COPY_PARTS, left=5)
        sc.copy()
        sc.restore()
        sc.figure(player, 24 * 40 + 3)
        sc.figure(ball, 24 * 90 + 9, 1, speed=1)
        sc.spikes([24 * 100 + 6, 24 * 20 + 12])
        sc.copy()
        sc.print_at(3, 5)
        sc.print_at(30, 5)
        sc.copy(COPY_PARTS, speed=2)
        sc.restore(speed=3)
        sc.copy(COPY_FIRST)
        sc.restore()
        sc.copy()
        sc.cls()
        sc.copy()
        sc.clear()
        sc.copy()
        sc.figure(player, 24 * 8 + 1)
        sc.copy()
        sc.figure(player, 24 * 60 + 9)                  # a figure of this pass, shown at its copy
        sc.copy()
        sc.restore()
        sc.restore()
        sc.copy()
        # one of each kind and each way it is made, over every ground, turned every way, across the cells' edges; then it stays
        # and the ground changes under it, and it moves on by a line
        some = {}
        for p in pics:
            some.setdefault((p[6], p[7], p[2]), p)
        for n, p in enumerate(some.values()):
            for g, ground in enumerate(GROUNDS):
                if full():
                    break
                for k in range(2 if p[6] != 'spike' else 1):
                    turn, off = g + n + 2 * k & 3, 24 * (61 + (3 * g + n + 5 * k) % 8) + 8 + k
                    sc.ground(ground)
                    if p[6] == 'spike':
                        sc.spikes([off, 24 * 20 + 2])
                    else:
                        sc.figure(p, off, turn & 1, turn >> 1)
                    sc.copy()
                    sc.ground(GROUNDS[(g + 1 + n % 3) % len(GROUNDS)])
                    sc.copy()
                    if p[6] != 'spike':
                        sc.figure(p, off + 24, turn & 1, turn >> 1)
                    sc.copy()
                    sc.clear()
        # two figures over each other over space and floor: the later in front, its ring too
        sc.ground(GROUNDS[6])
        sc.figure(player, 24 * 60 + 8)
        sc.figure(ball, 24 * 66 + 9)
        sc.figure(burst, 24 * 64 + 9)
        sc.copy()
        sc.clear()
        # a figure that stays while another goes on over both grounds: more pictures than there are places, none on show is taken
        sc.ground(GROUNDS[2])
        cars = [p for p in pics if p[6] == 'player']
        for k in range(48):
            sc.figure(cars[k % len(cars)], 24 * (20 + 2 * k) + 3 + k % 5)
            sc.figure(ball, 24 * 150 + 18)                  # noted last: its pictures are the last one's while the player's load
            sc.copy()
            sc.restore()
            sc.restore()
        sc.clear()
        # every picture: the four corners of the ring, mirrored and upside down in turn
        for n, p in enumerate(pics):
            if full():
                break
            w, lines = p[2], p[4]
            sc.ground(GROUNDS[n % len(GROUNDS)])
            for k, off in enumerate((24 * (n % 8), 24 - w + 24 * (30 + n % 5), 23 + 24 * (60 + n % 7), 24 * 180 + 20 + n % 4)):
                if p[6] != 'spike':
                    sc.figure(p, off, (n + k) & 1, (n + k) >> 1 & 1, speed=n % 4)
                else:
                    sc.spikes([off])
            sc.copy()
            sc.clear()
        # many figures: the pattern memory runs round
        big = sorted(pics, key=lambda q: -q[2] * q[4])
        for j in range(0, len(big), 9):
            if full():
                break
            sc.ground(GROUNDS[(j // 9) % len(GROUNDS)])
            for k, p in enumerate(big[j:j + 9]):
                sc.figure(p, (k * 5) % 19 + 24 * (12 * k), k & 1, k >> 1 & 1)
            sc.copy()
            sc.clear()
        if states:
            picked = []
            for kind in tuple(DRAW_AT) + tuple(RESTORE_AT) + (SPIKES, CLEAR, CLS, COPY_LOOP, COPY_PARTS, PRINT):
                picked += [s for s in states if s[0] == kind][:1]
            irqs = interrupts(chk, picked, irq_every, enough)
    except (IndexError, ValueError, KeyError, StopIteration) as e:
        chk.fail('the case could not run', (repr(e),))
    if chk.seen.without:
        chk.fail('a figure without its sprite', (chk.seen.first,))
    UNIT_EX.clear()
    UNIT_EX.update(chk.ex)
    u = collections.Counter({k + ' FAIL!': v for k, v in ((k[:-1], v) for k, v in chk.c.items() if k.endswith('!'))})
    u['unit cases'] = sum(chk.c[k] for k in NAMES.values())
    u['interrupts inside a hook'] = irqs
    u['most sprites'], u['most patterns on show'] = chk.c['most sprites'], chk.c['most patterns on show']
    unit_tests.last = chk
    return u


# grounds of a unit case: which tiles are black space
GROUNDS = (lambda c, r: False, lambda c, r: True, lambda c, r: (c + r) & 1, lambda c, r: c % 3 == 1, lambda c, r: r % 3 == 1,
           lambda c, r: (c * 7 + r * 11 + c * r) % 5 < 2, lambda c, r: c >= 5, lambda c, r: r < 4)          # not-address: tiles

NOP3 = b'\0\0\0'
# the routine `turbo` as it was: the words written below the game's SP, the room taken only behind them
TURBO_OLD = bytes.fromhex('4f3a0d00b779c82a07002b2b3a000036005723722b2b36392b3658220700')
NEGATIVES = (('a drawer is not noted', dict(poke={'neg_d3': NOP3})),
             ('the mirrored drawer has no hook', dict(unhook=(DRAWS[3][0],))),
             ('a restore forgets nothing: the picture before stays', dict(poke={'neg_r3': NOP3})),
             ('the spike blocks are not noted', dict(poke={'neg_spike': NOP3})),
             ('the list is not emptied with the buffer', dict(poke={'neg_clear': NOP3 + b'\0'})),
             ('sprites stay on over the screen clear', dict(poke={'neg_cls': NOP3})),
             ('no sprites behind the copy', dict(poke={'neg_copy': NOP3})),
             ('the main loop\'s copy has no hook: sprites late', dict(unhook=(COPY_LOOP,))),
             ('the second copy is not hooked', dict(unhook=(COPY_PARTS,))),
             ('the printer is not hooked', dict(unhook=(PRINT,))),
             ('printed cells are not marked: figures over the text', dict(poke={'neg_mark': NOP3})),
             ('lines alone stay black over black space', dict(poke={'t_lines': table({OUTLINE: 0})})),
             ('lines alone are white over floor', dict(poke={'t_floor': table({OUTLINE: 0, BODY: RING})})),
             ('the ring shows over floor', dict(poke={'t_floor': table({OUTLINE: RING})})),
             ('a black ring over floor without the option', dict(poke={'t_floor': table({})})),
             ('no ring over black space', dict(poke={'t_space': table({OUTLINE: 0})})),
             ('the ring over black space is black', dict(poke={'t_space': table({})})),
             ('the cell to the left is asked', dict(poke={('neg_cell', 1): b'\x09'})),
             ('the cell below is asked', dict(poke={('neg_row', 1): b'\x07'})),
             ('a piece over both grounds shows as over space', dict(poke={'neg_mix': NOP3})),
             ('a piece over both grounds shows as over floor', dict(poke={'neg_mix': NOP3, ('neg_one', 1): b'\0'})),
             ('a piece over both grounds keeps the cells of the piece before', dict(poke={'neg_masks': NOP3})),
             ('a piece made for two grounds stays when they change', dict(poke={'neg_memo': b'\xaf', 'neg_hash': b'\0'})),
             ('a figure keeps its sprites though the ground changed', dict(poke={('neg_moved', 1): b'\0'})),
             ('a picture on show is overwritten', dict(poke={'neg_room': b'\x18'})),
             ('a mirrored piece takes the cells unmirrored', dict(poke={'neg_mmir': b'\0\0'})),
             ('an upside-down piece takes the cells as they stand', dict(poke={'neg_mflip': b'\0\0'})),
             ('a ball stays one black mass', dict(poke={'how': {'0xD400': 'solid'}})),
             ('a black creature stays a black mass', dict(poke={'how': {'0xD720': 'solid'}})),
             ('a creature of lines is filled as a ball', dict(poke={'how': {'0xD5E0': 'mass'}})),
             ('a car is filled as a ball', dict(poke={'how': {'0xC740': 'mass'}})),
             ('sprites no longer used stay', dict(poke={('neg_off', 3): NOP3 + b'\0'})),
             ('a picture one line off', dict(poke={('neg_y', -2): b'\x21'})),
             ('nothing over the right edge', dict(poke={'neg_wrap': NOP3})),
             ('nothing past the last line', dict(poke={'neg_under': NOP3})),
             ('a mirrored picture stands wrong', dict(poke={'neg_mirx': b'\x19\0'})),
             ('an upside-down picture stands wrong', dict(poke={'neg_flip': b'\x19\0'})),
             ('the player\'s colour is another', dict(poke={'palette': {INSIDE: 0x1C}})),
             ('the drawers still store into the buffer', dict(unhook=('stores',))),
             ('IX is lost', dict(poke={'neg_ix': b'\xdd\x23'})),
             ('an interrupt while the slowdown option puts its words on the stack', dict(turbo=True, poke={'turbo': TURBO_OLD})))


def applied(patch, z80):
    from . import z80tonex as zt
    patch.apply(zt.Z80Snapshot(z80))
    return patch


def negative_patches(z80):
    out = []
    for n, k in NEGATIVES:
        p = Patch(**dict(k))
        if 'palette' in k.get('poke', {}):               # the checker's own colours must not move with the build's
            p.want_pal = palette()
        out.append((n, applied(p, z80)))
    return out


# ---- auto ------------------------------------------------------------------------------------------------------------------

SHORTEST = 2500
VIS_METHOD = 'every drawer on an empty buffer against the picture the build shows; the build\'s buffer unchanged at every draw'


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : %s (the game\'s own screen; every figure a sprite, its pictures made at start-up)' % GAME)
    ok, patch = build(z80, out, name, say)
    say('Pictures  : %d in %d patterns' % (len(patch.art.at), len(patch.art.patterns)))
    quick = getattr(a, 'quick', None)
    quick = quick and max(quick, SHORTEST)
    for i, r in enumerate(list(a.rzx or [])):
        c, ex, states = verify(patch, r, stop=quick, collect=2)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['sprite layers compared'] or not c['draws']:
            fails['nothing checked'] = 1
        text = spritecheck.report(runchecks.RUN, verify.last.seen, declared='')
        if verify.last.seen.without or not verify.last.seen.figures:
            fails['figures without a sprite'] = verify.last.seen.without
        looks = lookcheck.own(runchecks.RUN, verify.last.own, source='screen')
        if verify.last.own.wrong or not verify.last.own.figures:
            fails['a figure is not drawn as the original draws it'] = 1
        u = unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('!')})
        say('Unit      : %d cases, %d with an interrupt inside a hook, every picture at the edges -> %s' % (
            u['unit cases'], u['interrupts inside a hook'], 'PASS' if not any(k.endswith('!') for k in u) else 'FAIL %s' % dict(u)))
        say('Verify    : %s  %d frames; %d draws, %d copies of %d kinds; %d sprite layers, %d dots; %d pictures dot by dot; most figures %d, '
            'sprites %d, on a line %d, patterns on show %d, loaded at once %d; %s -> %s' % (
                os.path.basename(str(r)), c['frames'], c['draws'], sum(c[NAMES[p]] for p in COPIES), sum(bool(c[NAMES[p]]) for p in COPIES),
                c['sprite layers compared'], c['sprite dots compared'], c['pictures checked dot by dot'], c['most figures'], c['most sprites'],
                c['most sprites on a line'], c['most patterns on show'], c['most patterns loaded at once'], text,
                'IDENTICAL' if not fails else 'FAILED %s' % fails))
        say('            T added (+) or saved by a hook at 28 MHz as 3.5 MHz T, most: %s; stack %d bytes' % (
            ', '.join('%s %d' % (k, c['T most ' + k]) for k in NAMES.values() if c[k]), c['stack, most bytes']))
        say('            ' + ', '.join('%d %s' % (c[k], k) for k in NAMES.values() if c[k]) + '; restores of nothing noted %d; printed cells over the view %d' % (
            c['restores of nothing noted'], c['printed cells over the view']))
        say('            as drawn: ' + ', '.join('%s %d' % (k, c[k]) for k in sorted(c) if k.startswith(('lines alone:', 'solid figures:'))))
        say('            ' + looks)
        for k, v in list(ex.items()) + list(UNIT_EX.items()):
            say('            %s: %s' % (k, str(v)[:220]))
        if not i:
            for tail, label, kw in VARIANTS[1:]:
                o = unit_tests(applied(Patch(cmap=patch.cmap, **kw), z80), states)
                fails.update({'%s: %s' % (label, k): v for k, v in o.items() if k.endswith('!')})
                say('Unit      : the option %s: %d cases, %d with an interrupt inside a hook -> %s' % (
                    label, o['unit cases'], o['interrupts inside a hook'], 'PASS' if not any(k.endswith('!') for k in o) else 'FAIL %s' % dict(o)))
            outcomes = {}
            for n, p in negative_patches(z80):
                bad = sorted(k for k in unit_tests(p, states, enough=3) if k.endswith('!'))
                outcomes[n] = bool(bad)
                say('Negative  : %s -> %s' % (n, 'caught (%s)' % bad[0][:-6] if bad else 'MISSED'))
            runchecks.negatives(runchecks.RUN, outcomes)
            say('Negative  : %d of %d caught' % (sum(outcomes.values()), len(outcomes)))
            ok = ok and all(outcomes.values())
            vis = [c['draws'], 0, c['draws']]
            ok = visiblecheck.report(runchecks.RUN, VIS_METHOD, *vis).get('status') != 'fail' and ok
        ok = ok and not fails
    if not a.rzx:
        say('Verify    : no recording: build only')
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
