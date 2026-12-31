"""Power Drift (Activision 1989, 128K): rivals, the player's vehicle, the driver's head and the smoke as 4-bit hardware sprites over the
game's own view. Facts and design: games/power_drift.md; hooks: asm/power_drift_hooks.asm; the game's places: docs/sites/power_drift.json
(no game address stands in this module). Verify: nexclash/power_drift_check.py.

The drawers leave the vehicles out and note them; what is drawn later is cut out of them; the sprites change at one line of the next frame,
above the view. The pictures are made at start-up from the player's own copy (startpics.Recipe). A picture's dots are roles, not colours: each
driver has sixteen palette entries of his own, 11-15 of them free for painting.
"""
import hashlib
import json
import os

from . import enginekit, figoutline, hooklib, hwaddr, scenerypaint, sitetable, startpics, tailplace

GAME = 'power_drift'
# every register but AF' (games/power_drift.md)
CMP = [i for i in hooklib.CMP if i not in (16, 17)]          # not-address: register numbers
T = sitetable.load(GAME)
S = T.site
PAGE, BANK = 0x2000, hwaddr.BANK_SIZE           # not-address: a Next page, a bank
PAT = 128                                       # not-address: bytes of a 16 x 16 pattern of 4 bits
PG_CODE, PG_RES, PG_CAR, PG_BIKE, PG_HEAD, PG_ROM = 24, 26, 27, 28, 29, 32      # not-address: as in the asm; the 128K's ROM 1
RESIDENT = 57                                   # not-address: patterns, as the asm's N_RES
PIC_BANKS = (13, 14, 15)                        # not-address: the pictures' banks
SWAPPED, SWAP_END = S('local.pictures'), S('local.pictures') + 0x367F           # not-address: bytes that change places with the menu
MENU_BANK = 1                                   # they lie there while the menu runs
OWN_AT = S('local.own.record')

BODY, LIGHT, TYRE, DETAIL, RING, HAIR, BACK, SKIN, SMOKE_DARK, SMOKE = range(1, 11)
ROLES = ('body', 'light', 'tyre', 'detail', 'ring', 'hair', 'back', 'skin', 'smoke_dark', 'smoke')
INKS = (BODY, TYRE, HAIR, SMOKE_DARK)           # set dots in the original; all others are paper
KINDS = ('rival', 'car', 'bike', 'head', 'smoke')
LISTS = dict(rival='rivtab', car='cartab', bike='biketab', head='headtab', smoke='smoketab')
DRAWERS = ('w1', 'w2', 'w3', 'w4', 'w5', 'w6', 'w7', 'w9', 'w8', 'm7', 'm9', 'm8', 'm6', 'm4', 'clip')        # as the asm's `sites`
HOOKS = (('view.clear', 'h_fill', 's_fast'), ('car.rival', 'h_rival', 's_fast'), ('car.own', 'h_own', 's_fast'), ('over.road', 'h_road', 's_fast'), ('over.gear', 'h_gear', 's_fast'),
         ('over.beam', 'h_beam', 's_fast'), ('over.text', 'h_text', 's_text'), ('view.copy', 'h_copy', 's_slow'), ('pass.logic', 'h_logic', 's_slow'), ('pass.end', 'h_end', 's_slow'),
         ('race.over', 'h_over', 's_slow'), ('menu.in', 'h_menu', 's_slow'))


def _np():
    import numpy
    return numpy


def load_profile():
    return enginekit.load_profile(GAME)


def is_power_drift(snap):
    return T.accepts(snap)


# ---- where the game's bytes are ------------------------------------------------------------------------------------------------

class Game:
    """The game's banks; pictures by the address they are drawn from, wherever they lie now"""

    def __init__(self, banks):
        self.banks = banks
        self.swapped = self.at((2, S('local.rival.record') & BANK - 1), 2) != b'\x09\x02'
        if self.at(self.home(S('local.rival.record')), 2) != b'\x09\x02' or self.at(self.home(OWN_AT), 2) != b'\x15\x06':
            raise ValueError('Power Drift: the race\'s pictures are neither in their place nor in the menu\'s bank')

    def at(self, place, n):
        return bytes(self.banks[place[0]][place[1]:place[1] + n])

    def home(self, a):
        """(bank, offset) of a picture's address"""
        if self.swapped and SWAPPED <= a < SWAP_END:
            return MENU_BANK, a - SWAPPED
        return {1: 5, 2: 2, 3: 0}[a >> 14], a & BANK - 1        # not-address: the slots' banks


def pictures(prof):
    """[{name, kind, at, place or None, wide, lines, wheels, first (its first pattern in its page), page, driver}]: every picture, in the store's order"""
    out, count = [], {}
    page = dict(rival=PG_RES, smoke=PG_RES, car=PG_CAR, bike=PG_BIKE)
    for p in prof['pictures']:
        q = dict(p, at=int(p['at'], 16), page=page[p['kind']], driver=None, place=(3, int(p['bank3'], 16) & BANK - 1) if 'bank3' in p else None)
        q['cols'], q['rows'] = (p['wide'] + 1) // 2, (p['lines'] + 15) // 16
        q['first'] = count.get(q['page'], 0)
        count[q['page']] = q['first'] + q['cols'] * q['rows']
        out.append(q)
    if count[PG_RES] != RESIDENT:
        raise ValueError('rivals and smoke take %d patterns, the hooks load %d' % (count[PG_RES], RESIDENT))
    h = prof['heads']
    size = 2 * h['wide'] * h['lines']
    for d in range(12):
        for f in range(5):
            out.append(dict(name='head:%d-%d' % (d, f), kind='head', at=int(h['at'], 16) + f * size, wide=h['wide'], lines=h['lines'], wheels=[], frame=f,
                            place=(3, (int(h['bank3'], 16) & BANK - 1) + h['of_a_driver'] * d + f * size), page=PG_HEAD + d // 6, cols=2, rows=1,
                            first=d % 6 * 10 + 2 * f, driver=d))
    return out


# ---- the look, in numpy --------------------------------------------------------------------------------------------------------

def planes(game, p):
    """A picture -> (mask, ink) as dots"""
    np = _np()
    w, h = p['wide'], p['lines']
    q = np.frombuffer(game.at(p['place'] or game.home(p['at']), 2 * w * h), np.uint8).reshape(h, w, 2)
    return np.unpackbits(q[:, :, 0], axis=1).astype(bool), np.unpackbits(q[:, :, 1], axis=1).astype(bool)


def _grown(a, eight=False):
    np = _np()
    p = np.pad(a, 1)
    out = p.copy()
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            if eight or not dy or not dx:
                out |= np.roll(np.roll(p, dy, 0), dx, 1)
    return out[1:-1, 1:-1]


def head_boxes(prof, p):
    """(head and face, not shoulders: boxes; the face of a long-haired driver: boxes; long hair) as (x0, y0, wide, high)"""
    h = prof['heads']
    long = p['driver'] in h['long_hair']
    zone = [(0, 0, 24, 9)] + ([(12, 9, 8, 2)] if long else [])
    f = h['face'].get(str(p['frame'])) if long else None
    return zone, [(f[0], 3, f[1] - f[0], 5)] if f else [], long


def look(prof, game, p, outline=True):
    """A picture's roles, a dot each; 0 = the scenery shows"""
    np = _np()
    mask, ink = planes(game, p)
    body = ink | ~mask
    paper = body & ~ink
    if p['kind'] == 'smoke':
        return np.where(ink, SMOKE_DARK, np.where(paper, SMOKE, 0)).astype(np.uint8)
    if p['kind'] == 'head':
        zone, face = (np.zeros(ink.shape, bool) for _ in range(2))
        z, f, long = head_boxes(prof, p)
        for q, boxes in ((zone, z), (face, f)):
            for x, y, w, h in boxes:
                q[y:y + h, x:x + w] = True
        behind = long or not p['frame']
        ring = paper & _grown(np.pad(~body, 1, constant_values=True), True)[1:-1, 1:-1]
        out = np.where(zone, np.where(ink, HAIR, np.where(face, SKIN, BACK if behind else SKIN)), np.where(ink, BODY, LIGHT))
    else:
        wheel = np.zeros(ink.shape, bool)
        for x0, x1, y0, y1 in p['wheels']:
            wheel[y0:y1, x0:x1] = True
        wall, far = np.pad(ink, 1), np.pad(np.zeros(ink.shape, bool), 1, constant_values=True)
        while True:
            more = _grown(far) & ~wall
            if not (more & ~far).any():
                break
            far |= more
        ring = paper & far[1:-1, 1:-1]
        out = np.where(ink, np.where(wheel, TYRE, BODY), np.where(wheel, DETAIL, LIGHT))
    return np.where(ring, RING if outline else 0, np.where(body, out, 0)).astype(np.uint8)


class Art:
    """The pictures' pages. cmap: {(name, line, byte): 8 entries}"""

    def __init__(self, prof, game, cmap=None, outline=True):
        np = _np()
        self.pictures, self.boxes, self.at, self.pages = pictures(prof), {}, {}, {}
        for p in self.pictures:
            place = p['place'] or game.home(p['at'])
            if p['kind'] != 'head' and game.at((place[0], place[1] - 2), 2) != bytes((p['lines'], p['wide'])):         # not-address: its record
                raise ValueError('Power Drift: %s is not %d lines of %d bytes in the game' % (p['name'], p['lines'], p['wide']))
            pic = look(prof, game, p, outline)
            for (name, y, b), v in (cmap or {}).items():
                if name == p['name'] and y < p['lines'] and b < p['wide']:
                    for i in range(8):
                        if pic[y, 8 * b + i] and v[i]:
                            pic[y, 8 * b + i] = v[i]
            self.boxes[p['name']] = pic
            page = self.pages.setdefault(p['page'], bytearray(PAGE))
            big = np.pad(pic, ((0, 16 * p['rows'] - p['lines']), (0, 16 * p['cols'] - 8 * p['wide'])))
            spots = []
            for n in range(p['cols'] * p['rows']):
                x, y, k = n % p['cols'] * 16, n // p['cols'] * 16, p['first'] + n
                d = big[y:y + 16, x:x + 16]
                page[PAT * k:PAT * k + PAT] = bytes((d[:, ::2] << 4 | d[:, 1::2]).ravel())
                spots.append((x, y, (p['page'] - PG_RES) * PAGE // PAT + k))
            self.at[p['name']] = ('at', spots)


def recipe(prof, game, cmap=None, outline=True):
    """The same as steps for the start-up (startpics.py)"""
    r = startpics.Recipe()
    ring, ink, paper, out, wheel = (RING if outline else 0), 1, 2, 4, 8

    def paints(name):
        rows = [(8 * b + 1, y + 1, v) for (nm, y, b), v in (cmap or {}).items() if nm == name and any(v)]
        if rows:
            r.paint(rows)

    def vehicle(q):
        q.flood(ink | out, 0, out)
        t = {}
        for v in range(1, 16):
            if v & 3:
                t[v] = (TYRE if v & wheel else BODY) if v & ink else ring if v & out else DETAIL if v & wheel else LIGHT
        q.map({k: v for k, v in t.items() if v}, 0)

    def head(behind):
        def steps(q):                                   # 16 head and face, 32 the face of a long-haired driver
            q.map({v: out | v for v in (0, 16, 32, 48)})            # not-address: bits
            q.beside(out, startpics.AROUND, 1, ink | out, wheel)
            t = {}
            for v in range(64):                         # not-address: bits
                if v & 3 and not v & out:
                    c = ring if v & wheel else SKIN if v & 32 or (v & 16 and not behind) else BACK if v & 16 else LIGHT      # not-address: bits
                    t[v] = (HAIR if v & 16 else BODY) if v & ink else c
            q.map({k: v for k, v in t.items() if v}, 0)
        return steps
    for p in pictures(prof):
        w, h, src = p['wide'], p['lines'], p['place'] or game.home(p['at'])
        r.mark()
        r.size(8 * w + 2, h + 2)
        r.read(ink, (src[0], src[1] + 1), w, h, byte=2, x=1, y=1)
        r.read(paper, src, w, h, byte=2, x=1, y=1, invert=True)
        if p['kind'] == 'smoke':
            r.piece('smoke', lambda q: q.map({1: SMOKE_DARK, 2: SMOKE, 3: SMOKE_DARK}, 0))
        elif p['kind'] == 'head':
            z, f, long = head_boxes(prof, p)
            behind = long or not p['frame']
            for bit, boxes in ((16, z), (32, f)):
                for x, y, bw, bh in boxes:
                    r.box(x + 1, y + 1, bw, bh, bit)
            r.piece('head %d' % behind, head(behind))
        else:
            for x0, x1, y0, y1 in p['wheels']:
                r.box(x0 + 1, y0 + 1, x1 - x0, y1 - y0, wheel)
            r.piece('vehicle', vehicle)
        paints(p['name'])
        r.dest(p['page'] // 2, p['page'] % 2 * PAGE + PAT * p['first'])
        r.cut([(1 + 16 * c, 1 + 16 * y) for y in range(p['rows']) for c in range(p['cols'])])
    return r


def nine(rgb):
    """'RRGGBB' -> the Next's nine bits, two bytes"""
    r, g, b = (round(int(rgb[i:i + 2], 16) * 7 / 255) for i in (0, 2, 4))
    return bytes((r << 5 | g << 2 | b >> 1, b & 1))


def driver_colours(prof, d):
    """{role: 'RRGGBB'} of one driver"""
    q, c = prof['drivers'][d], prof['colours']
    return {n: q.get({'body': 'colour'}.get(n, n)) or c[n] for n in ROLES}


def palette(prof):
    free = ('FFFFFF', 'FF0000', '00FF00', 'FFFF00', '0000FF')             # 11-15: for painting
    out = bytearray()
    for d in range(16):
        c = driver_colours(prof, d % 12)
        out += bytes(2) + b''.join(nine(c[n]) for n in ROLES) + b''.join(nine(f) for f in free)
    return bytes(out)


class Patch:
    name = 'Power Drift vehicles, driver and smoke -> hardware sprites over the game\'s own view (pictures made at start-up)'
    uses_printer_buffer = False
    keep_printer_buffer = True
    hook_page_data = b''
    tail_addr = 0x8119              # not-address: the start-up's tail: see dead_stack
    setup_call = 0xD000                 # not-address: the loader stub's own setup origin

    def __init__(self, prof=None, cmap=None, poke=None, unhook=(), outline=True):
        """poke: {label or (label, offset) or 'palette': bytes} for a broken build; unhook: places left as the game's; outline False: the
        artist's ring of paper round every vehicle is left out (an option)"""
        self.prof, self.cmap, self.poke, self.outline = prof or load_profile(), cmap, dict(poke or {}), outline
        h = self.prof['hooks']
        self.syms = y = {k: int(v, 16) for k, v in h['syms'].items()}
        self.stub, self.code, setup = (bytearray.fromhex(h[k]) for k in ('stub', 'code', 'setup'))
        self.sites, word = [], lambda v: v.to_bytes(2, 'little')
        vec = y['vec']

        def place(name, to, entry, size=3):
            a, was = S('local.' + name), T.expected('local.' + name)[:size]
            low = a + 3 & 255
            if self.code[vec + low] or self.code[vec + 256 + low]:
                raise ValueError('two places with one low byte: %s' % name)
            self.code[vec + low], self.code[vec + 256 + low] = to & 255, to >> 8
            if name not in unhook:
                self.sites.append((a, was, b'\xCD' + word(y[entry]) + bytes(size - 3)))
        for name, to, entry in HOOKS:
            place(name, y[to], entry)
        for i, n in enumerate(DRAWERS):
            place('draw.' + n, y['thunks'] + 7 * i, 's_fast', 4)        # not-address: bytes of LD IX,nn : JP nn
            self.code[y['sites'] + 8 * i:y['sites'] + 8 * i + 2] = T.expected('local.draw.' + n)[2:4]
        fill = {}
        for p in pictures(self.prof):
            if p['driver'] in (None, 0):
                row = word(p['at']) + bytes((2 * p['wide'], p['cols'], p['rows'], p['first'], p['wide'], 0))
                at = y[LISTS[p['kind']]] + fill.get(p['kind'], 0)
                if p['kind'] == 'head':
                    row = row[:5] + bytes((2 * p['frame'],)) + row[6:]
                self.code[at:at + 8] = row
                fill[p['kind']] = fill.get(p['kind'], 0) + 8
        self.setup, self.pal = setup, bytearray(palette(self.prof))
        for k, v in self.poke.items():
            if k == 'palette':
                for i, c in v.items():
                    self.pal[2 * i:2 * i + 2] = c
                continue
            at = y[k] if isinstance(k, str) else y[k[0]] + k[1]
            part, org = (self.stub, y['STUB_ORG']) if at >= y['STUB_ORG'] else (self.code, y['CODE_ORG'])
            part[at - org:at - org + len(v)] = v
        self.stub_extra = bytes(self.setup) + bytes(self.pal)
        self.extra_banks, self.art, self.game = {}, None, None
        # the tape's loader runs both ROMs of the 128K when the file was saved there: the build brings them
        tailplace.bring_rom128(self, PG_ROM)

    def bank_of(self, a):
        return {1: 5, 2: 2, 3: 0}[a >> 14]      # not-address: the slots' banks

    def apply(self, snap):
        if not snap.is128:
            raise ValueError('Power Drift patch expects a 128K snapshot')
        bad = T.check(snap)
        if bad:
            raise ValueError('not the Power Drift program this was made from: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        self.game = Game({b: bytes(v) for b, v in snap.banks.items()})
        banks = {b: bytearray(v) for b, v in snap.banks.items()}
        for a, old, new in self.sites:
            at = a & BANK - 1
            banks[self.bank_of(a)][at:at + len(new)] = new
        a = self.syms['STUB_ORG'] & BANK - 1
        banks[5][a:a + 64] = bytes(self.stub).ljust(64, b'\0')          # not-address: the free bytes there
        for b, v in banks.items():
            snap.banks[b] = bytes(v)
        self.art = art = Art(self.prof, self.game, self.cmap, self.outline)
        self.start_pictures = recipe(self.prof, self.game, self.cmap, self.outline)
        self.pages = {PG_CODE: bytes(self.code).ljust(PAGE, b'\0'), PG_CODE + 1: bytes(PAGE), **{n: bytes(v) for n, v in art.pages.items()}}
        self.extra_banks = {PG_ROM // 2: self.page + self.altrom_low[1]}
        for n in range(PG_CODE, PG_HEAD + 2, 2):
            self.extra_banks[n // 2] = self.pages.get(n, bytes(PAGE)) + self.pages.get(n + 1, bytes(PAGE))


# ---- painting (docs/COLOURS.md, docs/ENGINE_CONTRACT.md) -------------------------------------------------------------------------

COLOURS = 'docs/profiles/power_drift_colours.json'      # a painted colour map; none yet
# The pictures with a dot of margin round them (docs/ENGINE_CONTRACT.md: room for an outline). Every other one reaches the edge of its sprites
# where the artist drew no ring: a margin there takes more than the 128 pattern places (games/power_drift.md, Figure outline).
ROOMY = {'bike:2', 'bike:3', 'car:1', 'car:2', 'car:6', 'car:7', *('rival:%d' % n for n in range(1, 8)),     # not-address: picture numbers
         *('head:%d-%d' % (d, f) for d in (0, 7, 9, 11) for f in range(3))}                                  # not-address: drivers and frames
EDGE_REASON = 'the artist\'s picture reaches the edge of its sprites: no pattern places for a margin'
RECOLOUR = {'game': GAME, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'roles': dict(banks=PIC_BANKS, body=BODY, inside=LIGHT, outline=RING,
                           open={p['name']: EDGE_REASON for p in pictures(load_profile()) if p['name'] not in ROOMY}),
            'note': 'key = NAME:line,byte of the picture (rival:N, car:N, bike:N, smoke:N, head:DRIVER-FRAME); eight values 1-15, 0 = the default. Entries of '
                    'each driver: 1 body, 2 light parts, 3 tyres, 4 their detail, 5 the ring round it, 6 hair, 7 back of the head, 8 skin, '
                    '9 and 10 smoke; 11-15 free'}
scenery_map = scenerypaint.ula_map


def map_key(k):
    name, at = k.rsplit(':', 1)
    y, b = at.split(',')
    return name, int(y), int(b)


def colour_map():
    from . import coloursheet, recolour as rc
    p = rc.build_colours_path(COLOURS)
    p = p if os.path.isabs(p) else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), p)
    return {map_key(k) if isinstance(k, str) else k: v for k, v in coloursheet.load(p).items()}


def _build_of(nex, cmap=None):
    from .recolour import banks
    have = banks(nex)
    game = {b: bytearray(v) for b, v in have.items() if b < 8}         # not-address: the game's banks
    for outline in (True, False):
        p = Patch(cmap=cmap, outline=outline)
        if have.get(PG_CODE // 2, b'')[:p.syms['v_speed']] != bytes(p.code[:p.syms['v_speed']]):
            raise ValueError('not a Power Drift sprite build of this version')
        p.game = Game(game)
        p.art = Art(p.prof, p.game, cmap, outline)
        if startpics.opened(have).get(PG_RES // 2, b'')[:PAT] == bytes(Art(p.prof, p.game, None, outline).pages[PG_RES][:PAT]):
            break
    p.start_pictures = recipe(p.prof, p.game, cmap, p.outline)
    return p


def recolour(nex, cmap):
    p = _build_of(nex, {map_key(k) if isinstance(k, str) else k: v for k, v in cmap.items()})
    pages = {n: bytes(v) for n, v in p.art.pages.items()}
    new = {b: pages.get(2 * b, bytes(PAGE)) + pages.get(2 * b + 1, bytes(PAGE)) for b in PIC_BANKS}
    out, changed = startpics.repaint(nex, p, new)
    return out, {'banks changed': changed, 'map entries': len(cmap)}


def paint_figures(nex):
    return _build_of(nex).art.at


def colour_identity(peek):
    raise ValueError('Power Drift has its pictures in four banks: give the .nex')


def _state(snapshot):
    from . import z80tonex as zt
    return Game(zt.Z80Snapshot(snapshot).banks)


def look_pictures(snapshot):
    """For the look check: [(name, ink, body, line, mask)] of every figure as sets of dots: the original's set dots, what the build fills, the
    artist's own ring round it, all the original's picture covers"""
    np, prof, game, out = _np(), load_profile(), _state(snapshot), []

    def dots(a):
        return {(int(x), int(y)) for y, x in zip(*np.nonzero(a))}
    for p in pictures(prof):
        mask, ink = planes(game, p)
        pic = look(prof, game, p)
        out.append((p['name'], dots(ink), dots((pic > 0) & (pic != RING)), dots(pic == RING), dots(ink | ~mask)))
    return out


# ---- build -------------------------------------------------------------------------------------------------------------------------

def dead_stack(snap, tail, length):
    """The tail lies where the game's own stack grows down to (SP is set to 0x8181 at 0x8108): nothing there is read before the game
    writes it. The converter's own place, under the saved stack, holds other bytes (letters the tape's loader left) in a file saved in that loader."""
    end = 0x8181                                            # not-address: as above
    if snap.sp > tail and snap.sp <= end:
        end = snap.sp - 16                                  # not-address: the bytes the converter leaves under a stack
    if tail + length > end or any(snap.read(a) for a in range(tail, tail + length)):
        raise ValueError('Power Drift: no free place for the start-up: 0x%04X-0x%04X is in use in this file' % (tail, tail + length - 1))


def build(z80, out, name, say=print):
    import copy
    from . import z80tonex as zt
    from .nextboot import check
    good, built = True, None
    cmap = colour_map()
    for label, tail, patch in (('Plain', '', tailplace.Plain128(keep_printer_buffer=True)), ('Sprites', '_sprites', Patch(cmap=cmap)),
                               (figoutline.MENU, '_nooutline', Patch(cmap=cmap, outline=False))):
        path = os.path.join(out, name + tail + '.nex')
        patch.tail_addr = Patch.tail_addr
        conv = zt.convert(z80, path, None, True, quiet=True, patch=patch, keep_printer_buffer=True)
        at = (conv[1], conv[1] + len(conv[2]))
        dead_stack(zt.Z80Snapshot(z80), conv[1], len(conv[2]))
        bad = check(path, z80, copy.deepcopy(patch), at) + check(path, z80, copy.deepcopy(patch), at, nexload=True)
        with open(path, 'rb') as f:
            md5 = hashlib.md5(f.read()).hexdigest()
        say('%-10s: %s  %s  tail %04X-%04X  boot %s' % (label, os.path.basename(path), md5, conv[1], at[1] - 1, 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:300]))
        good = good and not bad
        if label != 'Plain':
            same, told = startpics.line(path)
            say(told)
            good = good and same
        if label == 'Sprites':
            built = patch
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        json.dump({'default': name + '_sprites.nex', 'plain': name + '.nex', 'toggles': figoutline.toggle(name + '_nooutline.nex')}, f, indent=1)
    return good, built


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """Replay the original -> (Counter, examples[, states]); failures end in '!'."""
    from . import power_drift_check
    return power_drift_check.verify(patch, rzx_path, stop, collect, progress)


def unit_tests(patch, states=(), enough=None):
    from . import power_drift_check
    return power_drift_check.unit_tests(patch, states, enough)


def hook_times(checker):
    """The passes' total 3.5 MHz T: (the original's, the build's)."""
    c = checker.chk.c                       # the replay's function follower() keeps the checker under this name
    return c['T original'], c['T build']


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : %s (the road stays the game\'s own view; vehicles, driver and smoke are sprites, their pictures made at start-up)' % GAME)
    from . import lookcheck, runchecks, spritecheck, visiblecheck
    from . import power_drift_check as K
    ok, patch = build(z80, out, name, say)
    say('Pictures  : %d' % len(patch.art.at))
    quick = getattr(a, 'quick', None)
    quick = quick and max(quick, K.SHORTEST)
    for i, r in enumerate(list(a.rzx or [])):
        c, ex, states = verify(patch, r, stop=quick, collect=6)
        last = verify.last
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['views compared'] or not c['vehicle dots compared']:
            fails['nothing checked'] = 1
        text = spritecheck.report(runchecks.RUN, last.seen, declared='')
        if last.seen.without or not last.seen.figures:
            fails['figures without a sprite'] = last.seen.without
        looks = lookcheck.own(runchecks.RUN, last.own, source='screen')
        if last.own.wrong or not last.own.figures:
            fails['a figure is not drawn as the original draws it'] = 1
        paces = [('recording', w, good) for w, good in K.paces(last)]
        if states:                              # the recording's car may stand still for long: a race is driven on from it
            race = K.driven(patch, states[0])
            fails.update({'driven: ' + k: v for k, v in race.result()[0].items() if k.endswith('!')})
            paces += [('driven race', w, good) for w, good in K.paces(race)]
        if not all(good for _, _, good in paces):
            fails['pace'] = 1
        u = unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('!')})
        say('Unit      : %d passes, %d views: every heading, driver, vehicle, rival at every edge and under all that is drawn later -> %s' % (
            u['unit cases'], u['views'], 'PASS' if not any(k.endswith('!') for k in u) else 'FAIL %s' % dict(u)))
        say('Verify    : %s  %d frames; %d passes, %d views, %d vehicle dots; most pictures %d, sprites %d, on a line %d; %s -> %s' % (
            os.path.basename(str(r)), c['frames'], c['passes'], c['views compared'], c['vehicle dots compared'], c['most vehicle pictures'], c['most sprites'],
            c['most sprites on a line'], text, 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        for what, w, good in paces:
            say('            %s: %s -> %s' % (what, w, 'PASS' if good else 'FAIL'))
        say('            ' + looks)
        for k, v in list(ex.items()) + list(K.UNIT_EX.items()):
            say('            %s: %s' % (k, str(v)[:300]))
        if not i:
            outcomes = {}
            for n, p in K.negative_patches(z80):
                bad = K.caught(unit_tests(p, states, enough=3))
                outcomes[n] = bool(bad)
                say('Negative  : %s -> %s' % (n, 'caught (%s)' % bad[0][:-6] if bad else 'MISSED'))
            runchecks.negatives(runchecks.RUN, outcomes)
            say('Negative  : %d of %d caught' % (sum(outcomes.values()), len(outcomes)))
            ok = ok and all(outcomes.values())
            left = c['vehicle dots left on the game\'s screen']
            ok = visiblecheck.report(runchecks.RUN, K.VIS_METHOD, c['vehicle dots compared'], left, c['vehicle dots compared']).get('status') != 'fail' and ok
            u = unit_tests(K.applied(Patch(cmap=colour_map(), outline=False), z80), states)
            wrong = {k: v for k, v in u.items() if k.endswith('!')}
            say('Option    : %s: %d passes, %d views -> %s' % (figoutline.MENU, u['unit cases'], u['views'], wrong or 'PASS'))
            ok = ok and not wrong
        ok = ok and not fails
    if not a.rzx:
        say('Verify    : no recording: build only')
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
