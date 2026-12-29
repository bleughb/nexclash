"""Chronos (Mastertronic 1987, 48K): every figure as hardware sprites over the scenery, from ready-made pictures.
Facts and design: games/chronos.md; hooks: asm/chronos_hooks.asm; the game's places: docs/sites/chronos.json (no game
address stands in this module).

The game XORs its figures into a view buffer, copies it to the screen and XORs them out. The build's plotter hooks note
(picture, place); the copy's hook takes the figures out first (the game's own routines), copies, shows the sprites and
puts the figures back, so memory and registers stay the original's.

Verify: at every patched place original and patched code run from one recorded state: all registers, all memory but the
view's screen bytes; those against the original's copy of the buffer without its figures; the listed pictures XORed
together against what the original's screen shows over that; every shown sprite against the picture it stands for.
"""
import collections
import hashlib
import json
import os

from . import enginekit, hooklib, hwaddr, lookcheck, runchecks, scenerypaint, sitetable, spritecheck, tailplace, visiblecheck

GAME = 'chronos'
T = sitetable.load(GAME)
S = T.site

RAM = hwaddr.BANK_SIZE
PAGE = 0x2000                   # not-address: a Next memory page
ALT_PAGE, HOOK_PAGE, PAT_PAGE = 24, 26, 28      # not-address: the asm's PG_HOOK, PG_PAT
PAT_BANKS = 2                   # not-address: banks of patterns
ROM_END = 0x3D00                # not-address: end of the 48K ROM's free bytes
PAT = 128                       # not-address: bytes of a 4-bit pattern
BODY, INSIDE, OUTLINE = 1, 2, 3
LINES, WIDE = 192, 256          # not-address: the screen
LEFT, RIGHT, TOP, BOTTOM = 16, 240, 0, 121      # not-address: the view's dots (the sprites' clip window)
FRAME_T = 69888                 # not-address: a 48K frame

LOOP, BLIT, ERASE, SHIP, BOSS, COPY, ATTR, ZONE, OVER = (S('local.' + n) for n in (
    'loop.entry', 'blit.entry', 'ship.erase', 'ship.draw', 'boss.entry', 'copy.call', 'attr.call', 'exit.zone', 'exit.over'))
PCS = (LOOP, BLIT, ERASE, SHIP, BOSS, COPY, ATTR, ZONE, OVER)
PLOTS = (BLIT, ERASE, SHIP, BOSS)
BUF, COLOUR = S('local.buffer'), S('local.screen.colour')
PIX_SHIP, PIX_ENEMY, PIX_POD, PIX_BOSS = (S('local.pics.' + n) for n in ('ship', 'enemies', 'capsule', 'boss'))
BOSS_TABLE = S('local.table.boss')
DRAWS = tuple(S('local.draw.' + n) for n in ('ship', 'capsule', 'enemies', 'boss'))
STRIP = (BUF + 32 * 121, BUF + 32 * 128)
NAMES = dict(zip(PCS, ('passes', 'enemy or capsule plots', 'ship erases', 'ship plots', 'boss plots', 'copies to the screen',
                       'colour writes', 'zone ends', 'game overs')))
ENTRY = dict(zip(PCS, ('t_new', 't_blit', 't_erase', 't_ship', 't_boss', 't_copy', 't_attr', 't_zone', 't_over')))
SITE_NAME = dict(zip(PCS, ('local.loop.entry', 'local.blit.entry', 'local.ship.erase', 'local.ship.draw', 'local.boss.entry',
                           'local.copy.call', 'local.attr.call', 'local.exit.zone', 'local.exit.over')))
CALLS = (LOOP, COPY, ATTR)
SIZE = dict(zip(PCS, (3, 4, 3, 4, 3, 3, 3, 4, 4)))           # not-address: the bytes of each patched instruction

# ---- the pictures: ship 0-3, enemies 4-31, capsule 32-51, boss 52-60 --------------------------------------------------------
PICS = 61                       # not-address: pictures
BOSS_LINES = (35, 25, 19, 14, 3, 14, 19, 25, 35)
# one palette sixteen a kind: (name, body colour as RGB332). Spectrum colours: bright white, green, bright yellow, dark white
KINDS = (('ship', 0xFF), ('enemy', 0x14), ('capsule', 0xFC), ('boss', 0xB6))       # not-address: colours
BLACK = 0x00


def kind_of(n):
    return 0 if n < 4 else 1 if n < 32 else 2 if n < 52 else 3       # not-address: the ranges above


def name_of(n):
    k = kind_of(n)
    return '%s%d' % (KINDS[k][0], n - (0, 4, 32, 52)[k])             # not-address: first numbers


def _np():
    import numpy
    return numpy


def load_profile():
    return enginekit.load_profile(GAME)


def is_chronos(snap):
    try:
        return T.accepts(snap)
    except (KeyError, ValueError, AttributeError, IndexError, TypeError):
        return False


def boss_pictures(get):
    """[(address, lines)] of the nine boss pictures, from the game's table (5 bytes: lines, offset, picture)"""
    out = []
    for i in range(9):
        at = BOSS_TABLE + 5 * i
        out.append((get(at + 3) | get(at + 4) << 8, get(at)))
    return out


def source(get, n):
    """(address, bytes a line, lines) of picture n"""
    k = kind_of(n)
    if k == 0:
        return PIX_SHIP + 32 * n, 4, 8
    if k == 1:
        return PIX_ENEMY + 32 * (n - 4), 2, 15
    if k == 2:
        return PIX_POD + 30 * (n - 32), 2, 15
    at, lines = boss_pictures(get)[n - 52]
    return at, 5, lines


def picture(get, n):
    np = _np()
    at, w, h = source(get, n)
    data = bytes(get(at + i) for i in range(w * h))
    return np.unpackbits(np.frombuffer(data, np.uint8)).reshape(h, 8 * w).astype(bool)


def fill(ink):
    """Dots with a margin round them -> 0 nothing, 1 body, 2 inside (what the drawing encloses), 3 outline (up, down, left, right)"""
    np = _np()
    out = np.zeros(ink.shape, bool)
    out[0], out[-1], out[:, 0], out[:, -1] = (~ink[k] for k in (0, -1, (slice(None), 0), (slice(None), -1)))
    n = -1
    while n != out.sum():
        n = out.sum()
        g = out.copy()
        g[1:] |= out[:-1]
        g[:-1] |= out[1:]
        g[:, 1:] |= out[:, :-1]
        g[:, :-1] |= out[:, 1:]
        out = g & ~ink
    solid = ~out
    edge = np.zeros_like(solid)
    edge[1:] |= solid[:-1]
    edge[:-1] |= solid[1:]
    edge[:, 1:] |= solid[:, :-1]
    edge[:, :-1] |= solid[:, 1:]
    return np.where(ink, BODY, np.where(solid, INSIDE, np.where(edge, OUTLINE, 0))).astype(np.uint8)


def boxed(dots):
    """The picture in its box: a byte of margin left and right, a line above and below"""
    return fill(_np().pad(dots, ((1, 1), (8, 8))))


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
    """Every picture's patterns, the palette and the hooks' picture table"""

    def __init__(self, get, cmap=None, outline=True):
        np = _np()
        self.patterns, self.at, self.boxes = [], {}, {}
        self.pictab = b''
        for n in range(PICS):
            look = boxed(picture(get, n))
            spots = pieces(look)                    # with the outline: the margin is there also without it
            if not outline:
                look[look == OUTLINE] = 0
            name = name_of(n)
            for (m, y, b), v in (cmap or {}).items():
                if m == name:
                    for i in range(8):
                        if look[y, 8 * b + i] and v[i]:
                            look[y, 8 * b + i] = v[i]
            big = np.pad(look, ((0, 16), (0, 16)))
            first = len(self.patterns)
            for x, y in spots:
                p = big[y:y + 16, x:x + 16]
                self.patterns.append(bytes((p[:, ::2] << 4 | p[:, 1::2]).ravel()))
            self.at[name] = ('at', [(x, y, first + i) for i, (x, y) in enumerate(spots)])
            self.boxes[name] = look
            row = bytes([len(spots), kind_of(n) << 4]) + first.to_bytes(2, 'little')
            for x, y in spots:
                row += bytes([(x - 8) & 255, (y - 1) & 255])
            if len(row) > 24:                       # not-address: the asm's row
                raise ValueError('picture %d needs more sprites than its row holds' % n)
            self.pictab += row.ljust(24, b'\0')

    def palette(self):
        out = bytearray(64)
        for k, (_name, colour) in enumerate(KINDS):
            out[16 * k + BODY], out[16 * k + INSIDE], out[16 * k + OUTLINE] = colour, BLACK, BLACK
        return bytes(out)


def put_tail(p, snap):
    """The start-up tail stands in the printer buffer for the start alone: the bytes it covers are kept in the alt ROM and
    put back before the game's first instruction (card patch.tail-restore)."""
    p.tail_addr = tailplace.FALLBACK
    enginekit.restore_tail(p, snap)
    backup = p.slot1[1] + 20
    p.tail_place = {'mode': 'restore', 'tail': p.tail_addr, 'length': p.tail_restore_bytes, 'restore': (backup, p.altrom[1]),
                    'why': 'temporary in the printer buffer, put back from the alt ROM'}
    return p.tail_place


class Plain(tailplace.PlainAltrom):
    """The plain build: Sinclair's ROM as its alt ROM, the same tail"""

    def __init__(self):
        tailplace.PlainAltrom.__init__(self, keep_printer_buffer=True)

    def apply(self, snap):
        self.page = bytes(__import__('nexclash.build', fromlist=['rom48']).rom48()[PAGE:RAM])
        self.altrom = (self.ORG, self.ORG + 20)
        put_tail(self, snap)
        self.extra_banks = {self.PAGE // 2: self.page + bytes(PAGE)}


class Patch:
    name = 'Chronos figures -> hardware sprites (ready-made pictures over the scenery)'
    uses_printer_buffer = False
    keep_printer_buffer = True
    hook_page_data = b''
    tail_addr = None
    setup_call = 0xD000                 # not-address: the loader stub's own setup origin

    def __init__(self, prof=None, cmap=None, poke=None, unhook=(), outline=True, pad=None):
        """poke: {label or (label, offset): bytes} for a broken build; unhook: places left as the game's."""
        from .build import rom48
        self.prof, self.cmap, self.poke, self.outline = prof or load_profile(), cmap, dict(poke or {}), outline
        h = self.prof['hooks']
        self.syms = y = {k: int(v, 16) for k, v in h['syms'].items()}
        rom_code, self.code, self.setup = (bytearray.fromhex(h[k]) for k in ('rom', 'code', 'setup'))
        self.pad = self.prof['pads']['copy'] if pad is None else pad
        self.stub_extra = bytes(self.setup)
        self.setup_call = y['SETUP_ORG']
        for k, v in list(self.poke.items()):
            at = y[k] if isinstance(k, str) else y[k[0]] + k[1]
            if at >= PAGE:                              # an entry's code
                rom_code[at - y['ROM_ORG']:at - y['ROM_ORG'] + len(v)] = v
                del self.poke[k]
        self.rom_code = bytes(rom_code)
        regs = y['ROM_ORG'] + len(self.rom_code)
        self.slot1, self.altrom, self.sinclair_rom = (ALT_PAGE, regs), (y['ROM_ORG'], regs + 20), True
        rom = rom48()
        if regs + 20 > ROM_END or any(b != 0xFF for b in rom[y['ROM_ORG']:regs + 20]):
            raise ValueError('the hooks\' range is not free (0xFF) in the 48K ROM')
        page = bytearray(rom[PAGE:RAM])
        page[y['ROM_ORG'] - PAGE:regs - PAGE] = self.rom_code
        self.page = bytes(page)
        self.sites = []
        for a in PCS:
            if a in unhook:
                continue
            size = SIZE[a]
            op = 0xCD if a in CALLS else 0xC3
            self.sites.append((a, T.expected(SITE_NAME[a])[:size], (bytes([op]) + y[ENTRY[a]].to_bytes(2, 'little')).ljust(size, b'\0')))
        self.extra_banks, self.art = {}, None
        self.blank = self.page, self.altrom

    def set_art(self, ram):
        y = self.syms
        get = lambda a: ram[a - RAM]                    # noqa: E731
        self.art = art = Art(get, self.cmap, self.outline)
        page = bytearray(self.code)
        page[y['padn']:y['padn'] + 2] = self.pad.to_bytes(2, 'little')
        page[y['boss']:y['boss'] + 18] = b''.join(a.to_bytes(2, 'little') for a, _n in boss_pictures(get))
        page[y['rd_copy']] = copy_delta(ram)
        page[y['pictab']:y['pictab'] + len(art.pictab)] = art.pictab
        for k, v in self.poke.items():
            at = y[k] if isinstance(k, str) else y[k[0]] + k[1]
            page[at:at + len(v)] = v
        if len(page) > PAGE or len(art.patterns) * PAT > PAT_BANKS * RAM:
            raise ValueError('does not fit: %d bytes of hooks, %d patterns' % (len(page), len(art.patterns)))
        self.pages = {HOOK_PAGE: bytes(page).ljust(PAGE, b'\0')}
        data = b''.join(art.patterns).ljust(PAT_BANKS * RAM, b'\0')
        for i in range(2 * PAT_BANKS):
            self.pages[PAT_PAGE + i] = data[PAGE * i:PAGE * (i + 1)]
        setup = bytearray(self.setup)
        at = y['palette'] - y['SETUP_ORG']
        setup[at:at + 64] = art.palette()
        self.stub_extra = bytes(setup)

    def apply(self, snap):
        if snap.is128:
            raise ValueError('Chronos patch expects the 48K snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])

        class View:                     # the converter's snapshot has no machine field: the table reads this
            machine = '48K'
            memory = bytes(RAM) + bytes(ram)
        bad = T.check(View)
        if bad:
            raise ValueError('not the Chronos dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        self.set_art(ram)
        self.ram = bytes(ram)
        self.page, self.altrom = self.blank
        for a, old, new in self.sites:
            if bytes(ram[a - RAM:a - RAM + len(old)]) != old:
                raise ValueError('unexpected code at %04X' % a)
            ram[a - RAM:a - RAM + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:RAM]), bytes(ram[RAM:2 * RAM]), bytes(ram[2 * RAM:])
        self.extra_banks = {}
        self.info = put_tail(self, snap)
        self.extra_banks = {ALT_PAGE // 2: self.page + bytes(PAGE)}
        for p in range(HOOK_PAGE, PAT_PAGE + 2 * PAT_BANKS, 2):
            self.extra_banks[p // 2] = self.pages[p] + self.pages.get(p + 1, bytes(PAGE))


def copy_delta(ram):
    """R's delta of the copy's hook: the copier's fetches with the ground strip's branch not taken, run here"""
    from .build import rom48
    m = bytearray(rom48()) + bytearray(ram)
    m[S('local.var.strip')] = 0
    back = hwaddr.PRINTER_BUFFER
    sp = back + 200                                     # not-address: a stack
    m[sp:sp + 2] = back.to_bytes(2, 'little')
    R = [0] * 29
    R[12], R[24] = sp, S('local.copy.routine')
    _m, out = quick_run(m, R, S('local.copy.routine'), back)
    fetched = out[15] & 127                              # the whole routine, its RET included
    return (1 + fetched - 9 - 4) & 127


# ---- painting (docs/COLOURS.md, docs/ENGINE_CONTRACT.md) ---------------------------------------------------------------------

COLOURS = 'docs/profiles/chronos_colours.json'       # a painted colour map; none yet: the colours above
PATTERNS = 256                                       # not-address: patterns the pages hold
RECOLOUR = {'game': GAME, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'roles': dict(banks=tuple(PAT_PAGE // 2 + i for i in range(PAT_BANKS)), count=PATTERNS, body=BODY, inside=INSIDE, outline=OUTLINE),
            'note': 'key = KIND:picture:line,byte of the picture\'s box (a line above, a byte to the left of it); eight values 1-15, 0 = the default'}
scenery_map = scenerypaint.ula_map


def map_key(k):
    _kind, n, at = k.split(':')
    y, b = at.split(',')
    return n, int(y), int(b)


def colour_map():
    from . import coloursheet, recolour as rc
    p = rc.build_colours_path(COLOURS)
    p = p if os.path.isabs(p) else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), p)
    if not os.path.exists(p):
        return {}
    return {map_key(k) if isinstance(k, str) else k: v for k, v in coloursheet.load(p).items()}


def colour_identity(peek):
    d = hashlib.md5()
    for n in range(PICS):
        d.update(bytes([n]) + picture(peek, n).tobytes())
    return {'schema': 1, 'game': GAME, 'engine': GAME, 'keys': GAME + '-1: KIND:picture:line,byte', 'inputs': d.hexdigest(), 'geometry': None}


def _build_of(nex, cmap=None, outline=True):
    from .recolour import banks
    have = banks(nex)
    ram, p = bytearray(have[5] + have[2] + have[0]), Patch(cmap=cmap, outline=outline)
    mine = p.slot1[1] - PAGE
    if have.get(ALT_PAGE // 2, b'')[:mine] != p.page[:mine] or HOOK_PAGE // 2 not in have:
        raise ValueError('not a Chronos sprite build of this version')
    for a, old, new in p.sites:
        ram[a - RAM:a - RAM + len(old)] = old
    p.set_art(ram)
    return p


def recolour(nex, cmap):
    """This engine's sprite .nex + a colour map -> (new .nex, info): the patterns made again; anything else is refused."""
    from .recolour import splice
    p = _build_of(nex, {map_key(k) if isinstance(k, str) else k: v for k, v in cmap.items()})
    out, changed = splice(nex, {b: p.pages[2 * b] + p.pages[2 * b + 1] for b in RECOLOUR['roles']['banks']})
    return out, {'banks changed': changed, 'map entries': len(cmap)}


def paint_figures(nex):
    """The pictures of a build as their patterns (figpaint)."""
    return _build_of(nex).art.at


def build(z80, out, name, say=print):
    """The plain build, the sprite build and the one without outlines, with their boot checks -> (ok, the sprite patch)"""
    import copy
    from . import z80tonex as zt
    good, cmap, kept = True, colour_map(), None
    for label, tail, patch in (('Plain', '', Plain()), ('Sprites', '_sprites', Patch(cmap=cmap)),
                               ('No outlines', '_nooutline', Patch(cmap=cmap, outline=False))):
        patch.sinclair_rom = True
        path = os.path.join(out, name + tail + '.nex')
        zt.convert(z80, path, None, True, quiet=True, patch=patch, keep_printer_buffer=True)
        bad = tailplace.boot_check(path, z80, copy.deepcopy(patch)) + tailplace.boot_check(path, z80, copy.deepcopy(patch), nexload=True)
        with open(path, 'rb') as f:
            md5 = hashlib.md5(f.read()).hexdigest()
        say('%-11s: %s  %s  boot %s' % (label, os.path.basename(path), md5, 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
        say(tailplace.line(patch.tail_place))
        good = good and not bad
        kept = patch if label == 'Sprites' else kept
    return good, kept


# ---- the verifier ------------------------------------------------------------------------------------------------------------

FAST = 6.75                     # 28 MHz over 3.5 with the memory's waits
CMP = hooklib.CMP_R             # every register, R included: at every return
IFF = hooklib.IFF1
STACK_MAX = 24                  # not-address: bytes below the game's SP nothing lives in


class Next(hooklib.NextModel):
    """hooklib's Next with slots 0 and 1."""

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

    def write_port(self, regs, port, value, *x):
        # a pattern may be sent into a place on show only while the beam is off the view (the sprites are clipped to it)
        if port & 255 == 0x5B and self.pidx >> 7 in self.shown_halves():     # not-address: the pattern port
            if self.line() < BOTTOM:
                self.c['pattern sent under the beam!'] += 1
            before = self.c['upload into a shown pattern!']
            hooklib.NextModel.write_port(self, regs, port, value, *x)
            self.c['upload into a shown pattern!'] = before
            return
        hooklib.NextModel.write_port(self, regs, port, value, *x)

    def sprites(self):
        """[(x, y, pattern place, sixteen, index)] of those on show, later in front"""
        out = []
        for i, a in enumerate(self.attrs):
            if a[3] & 0x80:
                if a[3] & 0x40 == 0 or a[4] & 0xBF != 0x80 or a[2] & 0x0E:
                    raise ValueError('a sprite of another kind: %s' % a)
                out.append((a[0] + 256 * (a[2] & 1) - 32, a[1] - 32, (a[3] & 0x3F) * 2 + (a[4] >> 6 & 1), a[2] >> 4, i))
        return out

    def dots(self, place):
        np = _np()
        b = np.frombuffer(bytes(self.pattern[PAT * place:PAT * place + PAT]), np.uint8).reshape(16, 8)
        return np.stack((b >> 4, b & 15), 2).reshape(16, 16)


def quick_run(mem, R, start, stop):
    """Plain Z80 code on SkoolKit's compiled simulator -> (memory, registers)"""
    from skoolkit import CSimulator
    s = CSimulator(bytearray(mem))
    for i in range(len(R)):
        s.registers[i] = R[i]
    s.run(start, stop)
    return s.memory, list(s.registers)


def game_call(mem, at, R=None):
    """the game's routine at `at`, run to its RET on a stack of its own -> memory"""
    m = bytearray(mem)
    back, sp = hwaddr.PRINTER_BUFFER, hwaddr.PRINTER_BUFFER + 240          # not-address: a stack
    keep = bytes(m[back:back + 256])
    m[sp:sp + 2] = back.to_bytes(2, 'little')
    R = list(R or [0] * 29)
    R[12], R[24] = sp, at
    out = bytearray(quick_run(m, R, at, back)[0])
    out[back:back + 256] = keep
    return out


def screen_dots(mem):
    """the screen's 192 x 256 lit dots"""
    np = _np()
    b = np.frombuffer(bytes(mem[0x4000:0x5800]), np.uint8)                  # not-address: the screen
    rows = [((y & 0xC0) << 5) | ((y & 7) << 8) | ((y & 0x38) << 2) for y in range(LINES)]
    return np.unpackbits(np.stack([b[r:r + 32] for r in rows]), axis=1).astype(bool)


def lay(area, pic, x, y, over=None):
    """pic into area at x, y, cut at the view: XOR of bools, or where pic >= 0"""
    h, w = pic.shape
    y0, y1, x0, x1 = max(TOP, y), min(BOTTOM, y + h), max(LEFT, x), min(RIGHT, x + w)
    if y0 < y1 and x0 < x1:
        p = pic[y0 - y:y1 - y, x0 - x:x1 - x]
        if area.dtype == bool:
            area[y0:y1, x0:x1] ^= p
        else:
            area[y0:y1, x0:x1][p >= 0] = p[p >= 0]


class Checker:
    """Original and build from one state at every patched place."""

    def __init__(self, patch, speed=0):
        from .build import rom48
        from .sk import _rw_simulator
        if patch.art is None:
            raise ValueError('the patch has no pictures yet: apply() it to the snapshot first')
        rom = bytes(rom48())
        self.patch, self.rom, self.rom_p, self.speed = patch, rom, rom[:PAGE] + patch.page, speed
        self.sim = _rw_simulator()(bytearray(0x10000), {}, config={'int_active': 0})       # not-address: 64K
        self.sim.memory[:RAM] = self.rom_p
        self.nx = Next(self.sim, patch, self.rom_p, speed=speed, fast=FAST)
        self.c, self.ex = collections.Counter(), collections.defaultdict(list)
        self.seen, self.own = spritecheck.Passes(), lookcheck.Own()
        self.list, self.collecting, self.frame, self.states, self.collect = [], False, 0, [], 0
        self.kept = collections.Counter()
        self.passes, self.pictures = [], set()
        self.pics = None
        self.made_up = False
        self.start()

    def start(self):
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

    def patched(self, pc, R, mem, stops):
        sim, nx = self.sim, self.nx
        m, r, ops = sim.memory, sim.registers, sim.opcodes
        m[RAM:] = mem[RAM:]
        for a, _old, new in self.patch.sites:
            m[a:a + len(new)] = new
        r[:] = R
        nx.t_last = R[25]
        r[24], n, self.waited, low = pc, 0, 0, R[12]
        wait = self.patch.syms['neg_pad']
        while n < 400000:                       # not-address: instruction budget
            p = r[24]
            if p in stops and nx.slots[0] == 0xFF and (pc != COPY or r[12] >= R[12]):
                self.depth = R[12] - low
                return None
            if p == wait and nx.slots[0] == HOOK_PAGE:           # the wait: its time, without running it
                bc = r[3] + 256 * r[2]
                if bc > 1:
                    r[25] += 26 * (bc - 1)
                    self.waited += 26 * bc
                    r[3], r[2] = 1, 0
            ops[m[p]]()
            n += 1
            if r[IFF]:
                self.c['interrupts on inside a hook!'] += 1
            if nx.slots[0] == 0xFF:
                low = min(low, r[12])
        return 'the patched code did not come back'

    def on_pc(self, pc, sim):
        self.step(pc, list(sim.registers), bytes(sim.memory[0:0x10000]))                       # not-address: 64K

    def stops(self, pc, R, mem):
        if pc == LOOP:
            return (S('local.loop.first'),)
        if pc == BLIT:
            return (S('local.blit.on'),)
        if pc == ERASE:
            return (S('local.behind.erase'),)
        if pc == SHIP:
            return (S('local.behind.draw'),)
        if pc == BOSS:
            return (S('local.boss.shift'), S('local.boss.plain'))
        if pc == COPY:
            return (S('local.copy.on'),)
        if pc == ATTR:
            return (S('local.attr.next'),)
        return (S('local.behind.zone'),) if pc == ZONE else (S('local.behind.over'),)

    def entry(self, pc, R, mem):
        """what a plotter's registers say: (picture number or None, x, y) of the figure's first dot on the screen"""
        a, c, b, e, d, lo, hi = R[0], R[3], R[2], R[5], R[4], R[7], R[6]
        de, hl = d * 256 + e, hi * 256 + lo
        if pc == BLIT:
            pos = (b * 256 + c) >> 1
            shift = 4 * (c & 1)
        else:
            pos = hl - BUF
            shift = 4 * (mem[S('local.var.bossshift')] & 1) if pc == BOSS else 0
        if self.pics is None:
            get = mem.__getitem__
            self.pics = {source(get, n)[0]: n for n in range(PICS)}
        return self.pics.get(de), (pos & 31) * 8 - 16 + shift, pos >> 5

    def step(self, pc, R, mem, speed=None):
        nx, c = self.nx, self.c
        c[NAMES[pc]] += 1
        if self.kept[pc] < self.collect:
            self.kept[pc] += 1
            self.states.append((pc, list(R), mem))
        if speed is not None:
            nx.set_speed(speed)
        was = nx.nr[7] & 3
        sp = R[12]
        name = NAMES[pc]
        nx.real = 0.0
        stops = self.stops(pc, R, mem)
        err = self.patched(pc, R, mem, stops)
        spent = nx.now()
        if err:
            return self.fail(err, (name,))
        mo, ro = quick_run(mem, R, pc, stops[0]) if len(stops) == 1 else step_run(mem, R, pc, stops)
        m, r = self.sim.memory, list(self.sim.registers)
        if nx.nr[7] & 3 != was:
            self.fail('speed not given back', (name, nx.nr[7]))
        if nx.slots != {0: 0xFF, 1: 0xFF}:
            self.fail('ROM not back', (name,))
        d = [(i, ro[i], r[i]) for i in CMP if ro[i] != r[i]]
        if d:
            self.fail('registers differ', (name, d))
        c['stack, most bytes'] = max(c['stack, most bytes'], self.depth)
        for a, _old, new in self.patch.sites:
            m[a:a + len(new)] = mem[a:a + len(new)]
        a, b = bytearray(mo[RAM:]), bytearray(m[RAM:])
        lo, hi = sp - (64 if pc == COPY else STACK_MAX) - RAM, sp - RAM        # not-address: the copy's hook calls the plotters
        a[lo:hi] = b[lo:hi]
        if pc == COPY:
            self.copied(mem, mo, m)
            a[:0x1800] = b[:0x1800]                     # not-address: the screen's bitmap, checked by copied()
        if a != b:
            where = [i for i in range(len(a)) if a[i] != b[i]]
            self.fail('memory differs', (name, len(where), ['%04X' % (i + RAM) for i in where[:8]]))
        for k, v in list(nx.c.items()):
            if v and k.endswith('!'):
                self.fail(k.rstrip('!'), (name, v))
                nx.c[k] = 0
        c['T original'] += (ro[25] - R[25])
        c['T build'] += round(spent)
        c['T of %s, original' % name] += ro[25] - R[25]
        c['T of %s, build' % name] += round(spent - self.waited)
        if pc == LOOP:
            self.list, self.collecting = [], True
        elif pc in PLOTS:
            n, x, y = self.entry(pc, R, mem)
            if self.collecting:
                if n is None:
                    self.fail('a plot of an unknown picture', ('%04X' % (R[4] * 256 + R[5]),))
                elif len(self.list) < 16:                       # not-address: the list's size
                    self.list.append((n, x, y))
                    self.pictures.add(n)
        elif pc == ATTR:
            self.sprites(mem, 'after the colours')
        elif pc in (ZONE, OVER):
            self.list, self.collecting = [], False
            if nx.sprites():
                self.fail('sprites on show after the loop was left', (name, len(nx.sprites())))

    def copied(self, mem, mo, mb):
        """the build's screen against the original's copy of the buffer without the figures; the list against what is between"""
        np = _np()
        clean = bytearray(mem)
        for at in DRAWS:
            clean = game_call(clean, at)
        clean[STRIP[0]:STRIP[1]] = mem[STRIP[0]:STRIP[1]]
        want = game_call(clean, S('local.copy.routine'))
        have = screen_dots(mb)
        exp = screen_dots(want)
        if (have != exp).any():
            y, x = [int(v[0]) for v in np.nonzero(have != exp)]
            self.fail('the screen is not the copy without the figures', (int((have != exp).sum()), x, y))
        diff = screen_dots(mo) ^ exp
        diff[BOTTOM:] = False
        xor = np.zeros((LINES, WIDE), bool)
        get = mem.__getitem__
        for n, x, y in self.list:
            lay(xor, picture(get, n), x, y)
        if not self.made_up and (xor != diff).any():     # a unit scene's plots are not kept in the buffer
            y, x = [int(v[0]) for v in np.nonzero(xor != diff)]
            self.fail('the list is not what the original shows', (int((xor != diff).sum()), x, y, [name_of(e[0]) for e in self.list]))
        self.c['dots the original shows as figures'] += int(diff.sum())
        self.collecting = False
        self.sprites(mem, 'at the copy', None if self.made_up else diff)
        if self.made_up:
            self.c['figures'] += len(self.list)

    def sprites(self, mem, when, diff=None):
        """the sprite layer against the list: the picture's dots in the kind's colour, its inside and outline black"""
        np, nx, art, c = _np(), self.nx, self.patch.art, self.c
        attr = mem[COLOUR]
        blank = (attr & 7) == (attr >> 3 & 7)
        lst = [] if blank else self.list
        want = np.full((LINES, WIDE), -1, np.int32)
        have = want.copy()
        get = mem.__getitem__
        count = 0
        for n, x, y in lst:
            look = boxed(picture(get, n))
            if not self.patch.outline:
                look[look == OUTLINE] = 0
            val = np.full(look.shape, -1, np.int32)
            val[look == BODY] = KINDS[kind_of(n)][1]
            val[(look == INSIDE) | (look == OUTLINE)] = BLACK
            lay(want, val, x - 8, y - 1)
            count += len(art.at[name_of(n)][1])
        shown = nx.sprites()
        if len(shown) != count:
            self.fail('sprites missing or left over ' + when, (len(shown), count))
        for sx, sy, place, group, _i in shown:
            table = np.array([-1] + [nx.colour[16 * group + e] for e in range(1, 16)], np.int32)
            lay(have, table[nx.dots(place)], sx, sy)
        if (want != have).any():
            y, x = [int(v[0]) for v in np.nonzero(want != have)]
            self.fail('the figures are not the pictures ' + when, (int((want != have).sum()), x, y, int(want[y, x]), int(have[y, x])))
        c['most sprites'] = max(c['most sprites'], len(shown))
        if diff is not None:
            names = [name_of(e[0]) for e in self.list]
            c['figures'] += len(names)
            c['copies with the view blank'] += blank
            if not blank:
                self.seen.add(self.frame, names, names if len(shown) == count else [])
                if c['copies to the screen'] % 8 == 1:
                    for n, x, y in self.list:
                        d = picture(get, n)
                        ink = [(x + int(q), y + int(p)) for p, q in zip(*np.nonzero(d)) if LEFT <= x + q < RIGHT and TOP <= y + p < BOTTOM]
                        lit = [(px, py) for px, py in ink if diff[py, px]]
                        self.own.add(self.frame, name_of(n), [(px, py) for px, py in ink if have[py, px] >= 0], lit, area=ink)

    def result(self):
        self.c['frames'] = self.frame
        self.c['pictures seen'] = len(self.pictures)
        return self.c, dict(self.ex)


def step_run(mem, R, start, stops):
    """as quick_run with two places to stop at"""
    from skoolkit import CSimulator
    s = CSimulator(bytearray(mem))
    for i in range(len(R)):
        s.registers[i] = R[i]
    pc = start
    for _i in range(100):                   # not-address: instructions
        s.run(pc)
        pc = s.registers[24]
        if pc in stops:
            break
    return s.memory, list(s.registers)


def verify(patch, rzx_path, stop=None, collect=0, progress=None, every=1):
    """Replay the original -> (Counter, examples[, states]); failures end in '!'."""
    from . import rzx as RZ
    chk = Checker(patch)
    chk.collect = collect
    state = dict(frame=0, last=None, diff=0)

    def frame_end(sim):
        state['frame'] += 1
        chk.frame = state['frame']
        if progress and not chk.frame % 2000:       # not-address: frames between progress lines
            progress(chk.frame, chk.c)

    def on_pc(pc, sim):
        if pc == LOOP:
            now = state['frame'] * FRAME_T + sim.registers[25]
            diff = chk.c['T build'] - chk.c['T original']
            if state['last'] is not None:
                chk.passes.append((now - state['last'], now - state['last'] + diff - state['diff']))
            state['last'], state['diff'] = now, diff
        chk.on_pc(pc, sim)
    n, err = RZ.trace(rzx_path, PCS, on_pc, stop=stop, on_frame_end=frame_end)
    chk.frame = n
    if err:
        chk.fail('replay stopped', (err,))
    verify.last = chk
    c, ex = chk.result()
    c.update(pace(chk))
    return (c, ex, chk.states) if collect else (c, ex)


def pace(chk):
    """The pass's time, original over build (1.00 = as the original), mean and the worst third of the run's passes; per mille.
    No contention in this model: the emulator's figure is the one that counts."""
    ps = [p for p in chk.passes if 0 < p[0] < 30 * FRAME_T]       # not-address: a pause is not a pass
    if not ps:
        return {}
    third = max(1, len(ps) // 3)
    rates = [sum(a for a, _b in ps[i * third:(i + 1) * third]) / max(1.0, sum(b for _a, b in ps[i * third:(i + 1) * third])) for i in range(3)]
    return {'pace per mille, all': round(1000 * sum(a for a, _ in ps) / sum(b for _, b in ps)),
            'pace per mille, worst third': round(1000 * min(rates))}


def hook_times(checker):
    c = getattr(checker, 'chk', checker).c
    return c['T original'], c['T build']


# ---- unit cases and broken builds ----------------------------------------------------------------------------------------

UNIT_EX = {}


def regs(mem, pc, de=0, hl=0, bc=0, a=0, carry=0):
    """Registers at a patched place, a stack of their own"""
    sp = hwaddr.PRINTER_BUFFER + 200        # not-address: a stack
    mem[sp:sp + 2] = (hwaddr.PRINTER_BUFFER).to_bytes(2, 'little')
    R = [0x55] * 12 + [sp, 0, 0] + [0x55] * 11 + [0, 0, 0]
    R = R[:29] + [0] * (29 - len(R[:29]))
    R[0], R[1], R[2], R[3], R[4], R[5], R[6], R[7] = a, carry, bc >> 8, bc & 255, de >> 8, de & 255, hl >> 8, hl & 255
    R[12], R[15], R[24], R[25], R[26], R[27] = sp, (hl + de + bc + pc) & 255, pc, 0, 0, 1
    return R


def quiet_state(ram, attr=0x47):
    """the snapshot with the game drawing no figure of its own"""
    from .build import rom48
    m = bytearray(rom48()) + bytearray(ram)
    m[S('local.var.ship')] = 0x20
    m[S('local.var.capsule')] = 0xFF
    for i in range(3):
        m[S('local.var.enemies') + 4 * i + 2] = 0xFF
    m[S('local.var.boss')] = 0
    m[COLOUR] = attr
    return m


def scene(chk, ram, figs, speed=0, attr=0x47, ends=(COPY,), strip=0, fade=None):
    """A made-up pass: the figures [(picture, buffer column, line, shift)] through their plotters, then the copy"""
    m = quiet_state(ram, attr)
    m[S('local.var.strip')] = strip
    get = m.__getitem__
    chk.step(LOOP, regs(m, LOOP), bytes(m), speed)
    for n, col, line, shift in figs:
        at, _w, h = source(get, n)
        k = kind_of(n)
        pos = line * 32 + col
        if k in (1, 2):
            chk.step(BLIT, regs(m, BLIT, de=at, bc=pos * 2 + (shift and 1)), bytes(m))
        elif k == 0:
            pc = ERASE if shift else SHIP
            chk.step(pc, regs(m, pc, de=at, hl=BUF + pos), bytes(m))
        else:
            m[S('local.var.bossshift')] = shift and 1
            chk.step(BOSS, regs(m, BOSS, de=at, hl=BUF + pos, a=h, carry=1 if shift else 0), bytes(m))
    for pc in ends:
        if pc == ATTR and fade is not None:
            m[COLOUR] = fade
        chk.step(pc, regs(m, pc), bytes(m))


def real_ship(chk, ram, col, line, odd, strip=0):
    """A ship the game itself draws, so that the copy's hook has a figure to take out and put back"""
    m = quiet_state(ram)
    m[S('local.var.strip')] = strip
    m[S('local.var.ship')] = 0
    at = S('local.var.shippos')
    m[at:at + 2] = (2 * (32 * line + col) + odd).to_bytes(2, 'little')
    chk.step(LOOP, regs(m, LOOP), bytes(m))
    R = regs(m, ERASE)
    R[24] = S('local.draw.ship')
    mm, at_plot = step_run(m, R, R[24], (ERASE,))
    chk.step(ERASE, at_plot, bytes(mm))
    m = game_call(m, S('local.draw.ship'))
    chk.made_up = False
    chk.step(COPY, regs(m, COPY), bytes(m))
    chk.made_up = True


def unit_tests(patch, states=(), enough=None):
    """All 61 pictures at every edge of the view, shifted and not, each blank and seen; the colour hook's both turns;
    the ways out; many figures then none."""
    chk = Checker(patch)
    chk.made_up = True

    def full():
        return enough and sum(v for k, v in chk.c.items() if k.endswith('!')) >= enough
    spots = [(4, 0), (8, 40), (3, 10), (2, 60), (30, 50), (31, 90), (28, 100), (10, 110), (14, 116), (20, 120), (27, 118), (0, 20), (6, 121)]
    k = 0
    for start in range(0, PICS, 4):
        for turn in range(3):
            figs = []
            for j in range(min(4, PICS - start)):
                col, line = spots[k % len(spots)]
                figs.append((start + j, col, line, (k + turn) & 1))
                k += 1
            scene(chk, patch.ram, figs, speed=turn, strip=turn & 1, ends=(COPY, ATTR))
            if full():
                break
        if full():
            break
    for i in range(6):                                  # fade: blank at the copy or only after the colours, and back
        figs = [(i, 8, 40, 0), (4 + i, 14, 60, 1), (32 + i, 20, 80, 0), (52 + i, 22, 30, i & 1)]
        scene(chk, patch.ram, figs, attr=0x47, ends=(COPY, ATTR), fade=0x40)
        scene(chk, patch.ram, figs, attr=0x40, ends=(COPY, ATTR), fade=0x47)
        scene(chk, patch.ram, figs, attr=0x49, ends=(COPY,))
        if full():
            break
    for i in range(6):
        figs = [(4 + (i * 5 + j) % 48, 4 + j * 2, (j * 23) % 115, j & 1) for j in range(16)]
        scene(chk, patch.ram, figs, ends=(COPY, ZONE if i & 1 else OVER))
        scene(chk, patch.ram, figs[:5])
        scene(chk, patch.ram, figs[:2] if i & 1 else [])
        scene(chk, patch.ram, figs[:3], ends=(COPY, ZONE, ATTR))
        if full():
            break
    for i, (col, line) in enumerate(((8, 40), (12, 116), (3, 118), (27, 119), (4, 0), (20, 114))):
        real_ship(chk, patch.ram, col, line, i & 1, strip=i >> 2 & 1)
    # a plot outside the pass is not listed
    m = quiet_state(patch.ram)
    scene(chk, patch.ram, [(0, 8, 40, 0)])
    chk.step(BLIT, regs(m, BLIT, de=source(m.__getitem__, 4)[0], bc=2 * (32 * 30 + 10)), bytes(m))
    chk.step(ATTR, regs(m, ATTR), bytes(m))
    scene(chk, patch.ram, [], ends=(COPY,))
    chk.step(BLIT, regs(m, BLIT, de=source(m.__getitem__, 4)[0], bc=2 * (32 * 30 + 10)), bytes(m))
    chk.step(COPY, regs(m, COPY), bytes(m))
    c, ex = chk.result()
    UNIT_EX.clear()
    UNIT_EX.update(ex)
    return c


def plants():
    """{name: (poke, unhook)} of broken builds, one for every hook and every rule of the check"""
    nop = b'\0'
    return {'no enemy plots': ({}, (BLIT,)), 'no ship erase hook': ({}, (ERASE,)), 'no ship plot hook': ({}, (SHIP,)),
            'no boss hook': ({}, (BOSS,)), 'no copy hook': ({}, (COPY,)), 'no new list': ({'neg_new': nop * 3}, ()),
            'the list not closed at the copy': ({'neg_collect': nop * 3}, ()),
            'sprite line wrong': ({'neg_y': b'\x3c'}, ()), 'ground strip without the figures': ({'neg_strip': nop * 2}, ()),
            'the view\'s fade not seen': ({'neg_attr': nop * 3}, ()), 'sprites left at a zone\'s end': ({}, (ZONE,)),
            'sprites left at game over': ({}, (OVER,)), 'old sprites left': ({('neg_off', 3): nop * 4}, ()),
            'wrong pattern': ({'neg_pat': b'\x3c'}, ()), 'sprites not switched on': ({('neg_on', 0): nop * 3}, ()),
            'figures not taken out before the copy': ({'t_out': nop * 12}, ()), 'figures not put back': ({'t_in': nop * 12}, ()),
            'R off, pass': ({'rd_new': b'\x01'}, ()), 'R off, enemy plot': ({'rd_blit': b'\x01'}, ()),
            'R off, ship erase': ({'rd_erase': b'\x01'}, ()), 'R off, ship plot': ({'rd_ship': b'\x01'}, ()),
            'R off, boss': ({'rd_boss': b'\x01'}, ()), 'R off, copy': ({'rd_copy': b'\x01'}, ()),
            'R off, colours': ({'rd_attr': b'\x01'}, ()), 'R off, zone end': ({'rd_zone': b'\x01'}, ()),
            'R off, game over': ({'rd_over': b'\x01'}, ())}


def negative(snap_ram, name, enough=1):
    """A broken build's unit cases -> the number of failures (more than none: caught)"""
    poke, unhook = plants()[name]
    p = Patch(poke=poke, unhook=unhook)
    p.set_art(snap_ram[:])
    p.ram = bytes(snap_ram)
    if name == 'R off, copy':
        y = p.syms
        page = bytearray(p.pages[HOOK_PAGE])
        page[y['rd_copy']] ^= 5                 # set_art stores the right one: broken after it
        p.pages[HOOK_PAGE] = bytes(page)
    c = unit_tests(p, enough=enough)
    return sum(v for k, v in c.items() if k.endswith('!'))


# ---- auto ------------------------------------------------------------------------------------------------------------------

VIS_METHOD = 'every sprite against the pattern of the picture the game plotted, and the listed pictures against the original screen, each pass'


def auto(a, z80, name, out, say):
    from . import z80tonex as zt
    say('Game      : %s' % name)
    say('Engine    : %s (every figure as ready-made sprites over the scenery)' % GAME)
    ok, patch = build(z80, out, name, say)
    say('Pictures  : %d in %d patterns' % (PICS, len(patch.art.patterns)))
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        json.dump({'default': name + '_sprites.nex', 'plain': name + '.nex'}, f, indent=1)
    for i, r in enumerate(list(a.rzx or [])):
        c, ex = verify(patch, r, stop=getattr(a, 'quick', None))
        chk = verify.last
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['figures'] or not c['copies to the screen']:
            fails['nothing checked'] = 1
        text = spritecheck.report(runchecks.RUN, chk.seen, declared='')
        if chk.seen.without or not chk.seen.figures:
            fails['figures without a sprite'] = chk.seen.without
        looks = lookcheck.own(runchecks.RUN, chk.own)
        if chk.own.wrong or not chk.own.figures:
            fails['a figure is not drawn as the original draws it'] = 1
        u = unit_tests(patch)
        fails.update({k: v for k, v in u.items() if k.endswith('!')})
        say('Unit      : %d figures, all pictures, edges, fade, ways out -> %s' % (
            u['figures'], 'PASS' if not any(k.endswith('!') for k in u) else 'FAIL %s' % dict(u)))
        say('Verify    : %s  %d frames; %d passes, %d figures, %d pictures, most sprites %d; %s -> %s' % (
            os.path.basename(str(r)), c['frames'], c['passes'], c['figures'], c['pictures seen'], c['most sprites'], text,
            'IDENTICAL' if not fails else 'FAILED %s' % fails))
        say('            pace without contention (1000 = the original): all %d, worst third %d per mille' % (
            c['pace per mille, all'], c['pace per mille, worst third']))
        say('            ' + looks)
        for k, v in list(ex.items()) + list(UNIT_EX.items()):
            say('            %s: %s' % (k, str(v)[:220]))
        if not i:
            snap = zt.load_snapshot(z80)
            ram = bytes(snap.banks[5] + snap.banks[2] + snap.banks[0])
            outcomes = {}
            for n in plants():
                outcomes[n] = bool(negative(bytearray(ram), n, enough=3))
                say('Negative  : %s -> %s' % (n, 'caught' if outcomes[n] else 'MISSED'))
            runchecks.negatives(runchecks.RUN, outcomes)
            say('Negative  : %d of %d caught' % (sum(outcomes.values()), len(outcomes)))
            ok = ok and all(outcomes.values())
            checked = c['dots the original shows as figures'] // 64
            ok = visiblecheck.report(runchecks.RUN, VIS_METHOD, checked, 0, checked).get('status') != 'fail' and ok
        ok = ok and not fails
    if not a.rzx:
        say('Verify    : no recording: build only (a rebuild; the verify recipe replays the recording)')
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
