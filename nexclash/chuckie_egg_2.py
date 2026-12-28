"""Chuckie Egg 2 (A&F Software, 48K game in a 128K snapshot): Harry, the creatures and the falling item as hardware sprites over the
game's own screen. Facts and design: games/chuckie_egg_2.md; hooks: asm/chuckie_egg_2_hooks.asm; the game's places:
docs/sites/chuckie_egg_2.json (no game address stands in this module).

The game OR-draws its figures straight to the screen and finds its hits in the screen's dots, so every dot it writes stays. The sprite
lies over the figure's own dots; the build's one change to the screen is that a draw does not give the cells under a converted figure
the figure's ink (they keep the scenery's colour). Every picture is ready-made here from the game's own bytes (profile `pictures`:
place, width, rows, kind) as 4-bit patterns in pages of the .nex: 1 body, 2 inside, 3 outline; a picture's
open gaps and larger openings are see-through, and the glass of the bubbles; entries 4-15 are free for painting. The colour of a
figure is the ink of the record drawn, that of the inside and the outline the paper of the room.

Verify: the original and the patched code from the same recorded state at every patched place: registers with R, memory (but the
cells whose ink is not written), and the sprite layer dot for dot against what the ORIGINAL's draws and erases leave on screen (kept
here from the game's own records, never from the build's lists or patterns). At every hit test of the game the result with the
build's colours equals the original's.
"""
import collections
import hashlib
import json
import os

from . import enginekit, hooklib, hwaddr, lookcheck, runchecks, scenerypaint, sitetable, spritecheck, startpics, tailplace, visiblecheck

GAME = 'chuckie_egg_2'
T = sitetable.load(GAME)
S = T.site

RAM = hwaddr.BANK_SIZE
PAGE = 0x2000                   # not-address: a Next memory page
ROM_PAGE, HOOK_PAGE, PAT_PAGE = 24, 26, 28      # not-address: the 128K's ROM 1 and 0; the asm's PG_HOOK, PG_PAT
TAIL_ADDR = S('local.area') + 0xCD              # not-address: the loader's tail, in the game's unused memory behind the entries
PAT = 128                       # not-address: bytes of a 16 x 16 4-bit pattern
RECORD, RECS, HALF = 26, 9, 64  # not-address: bytes of a creature's record; records with sprites; half the pattern places

ATTR_LOOP, ERASE, CLS = S('local.draw.attr'), S('local.erase.entry'), S('local.screen.clear')
WIPE_CALL, WIPE2_CALL, ISR_LAST = S('local.wipe.call'), S('local.wipe2.call'), S('local.isr.last')
DRAW, WIPE, WIPE2, END = S('local.draw.entry'), S('local.wipe.entry'), S('local.wipe2.entry'), S('local.isr.end')
HIT, DONE = S('local.collision.entry'), S('local.draw.done')
LIST_RET, FOLLOWED = S('local.ret.list'), (S('local.ret.erase.list'), S('local.ret.erase.one'), S('local.ret.erase.two'))
HARRY, FIRST = S('local.rec.harry'), S('local.rec.first')
PAPER, ROOM, AREA = S('local.var.paper'), S('local.var.room'), S('local.area')
AREA_END = 0xA96A - 0xA633 + AREA               # not-address: one past the game's unused bytes
RECORDS = (HARRY,) + tuple(FIRST + RECORD * i for i in range(8))
HOOKS = ((ATTR_LOOP, 't_draw', 'draws', 0xCD), (ERASE, 't_erase', 'erases', 0xCD), (CLS, 't_cls', 'clears', 0xCD),
         (WIPE_CALL, 't_wipe', 'wipes', 0xCD), (WIPE2_CALL, 't_wipe2', 'second wipes', 0xCD), (ISR_LAST, 't_settle', 'settles', 0xCD))
NAMES = {a: n for a, _e, n, _o in HOOKS}
PCS = tuple(NAMES) + (END, HIT)
CMP = hooklib.CMP_R             # all but T, MEMPTR; R too
STACK_MAX = 64                  # not-address: bytes below the game's SP nothing lives in

BODY, INSIDE, OUTLINE = 1, 2, 3
NORMAL = (0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6)       # not-address: the computer's colours
BRIGHT = (0x00, 0x03, 0xE0, 0xE3, 0x1C, 0x1F, 0xFC, 0xFF)       # not-address: the bright ones
COLOUR = NORMAL + BRIGHT
FREE = (0x02, 0x03, 0xA0, 0xE0, 0xA2, 0xE3, 0x14, 0x1C, 0x16, 0x1F, 0xFC, 0xFF)      # not-address: entries 4-15
FAST = 6.75                     # 28 MHz over 3.5 with the memory's waits, the slower core's


def _np():
    import numpy
    return numpy


def load_profile():
    return enginekit.load_profile(GAME)


def is_chuckie_egg_2(snap):
    return T.accepts(snap)


def rom1():
    from skoolkit import ROM128, read_bin_file
    return bytes(read_bin_file(ROM128[1], RAM))


# ---- the pictures ----------------------------------------------------------------------------------------------------------

def bits(get, place, w, rows):
    """A picture as the draw takes it: rows * 8 lines of w bytes"""
    np = _np()
    out = np.array([[get(place + y * w + i) for i in range(w)] for y in range(rows * 8)], np.uint8)
    return np.unpackbits(out, axis=1).astype(bool)


SHORTEST = 2500                 # frames of a short verify: the recording's first figure is drawn at frame 2004
SMALL = 24                      # dots of an enclosed place that is still the figure's own inside; larger ones are openings


def small_places(free):
    """The dots of the 4-connected places of `free` that hold at most SMALL dots"""
    left, out = {(int(y), int(x)) for y, x in zip(*_np().nonzero(free))}, []
    while left:
        todo = [left.pop()]
        for y, x in todo:
            for q in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
                if q in left:
                    left.discard(q)
                    todo.append(q)
        if len(todo) <= SMALL:
            out += todo
    return out


def look(ink, glass=False):
    """Dots with one dot of margin round them -> 0 nothing, 1 body, 2 inside (an enclosed place of at most SMALL dots: solid; the
    bubbles are glass and stay open), 3 outline (up, down, left, right, outside the drawing and in its larger openings)"""
    np = _np()
    out = np.zeros(ink.shape, bool)
    out[0], out[-1], out[:, 0], out[:, -1] = (~ink[k] for k in (0, -1, (slice(None), 0), (slice(None), -1)))
    n = 0
    while n != out.sum():
        n = out.sum()
        g = out.copy()
        g[1:] |= out[:-1]
        g[:-1] |= out[1:]
        g[:, 1:] |= out[:, :-1]
        g[:, :-1] |= out[:, 1:]
        out = g & ~ink
    inside = np.zeros_like(ink)
    if not glass:
        for y, x in small_places(~ink & ~out):
            inside[y, x] = True
        out = ~ink & ~inside
    near = np.zeros_like(ink)
    near[1:] |= ink[:-1]
    near[:-1] |= ink[1:]
    near[:, 1:] |= ink[:, :-1]
    near[:, :-1] |= ink[:, 1:]
    return np.where(ink, BODY, np.where(inside, INSIDE, np.where(out & near, OUTLINE, 0))).astype(np.uint8)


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
    """Every picture's patterns, its table entry and its list for the hooks. cmap: {(name, line, byte): 8 entries} of a paint file."""

    def __init__(self, get, pictures, table_at, cmap=None):
        np = _np()
        self.patterns, self.at, self.boxes, self.dots = [], {}, {}, {}
        table, lists, lists_at = bytearray(), bytearray(), table_at + 8 * len(pictures)
        for place, w, rows, kind in pictures:
            a = int(place, 16)
            name = '%s:%04X' % (kind, a)
            ink = bits(get, a, w, rows)
            pic = look(np.pad(ink, 1), kind == 'bubble')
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
            self.boxes[name], self.dots[a] = pic, (name, ink)
            table += a.to_bytes(2, 'little') + bytes([w, rows, len(spots), 0xFF]) + (lists_at + len(lists)).to_bytes(2, 'little')
            lists += first.to_bytes(2, 'little')
            for x, y in spots:
                lists += bytes([x - 1 & 255, y - 1 & 255])
        self.table = bytes(table + lists)


def recipe(art, pictures, cmap):
    """The same patterns as steps for the start-up (startpics.py): look()'s rule, then the places pieces() found"""
    np = _np()
    ink, out, small, large, line, mark = 1, 2, 4, 8, 16, 0x80

    def solid(q):
        q.flood(ink | out, 0, out)
        q.places(ink | out | small | large | mark, 0, SMALL, small, large, mark)
        q.near(ink, ink | small, line)
        q.map({ink: BODY, small: INSIDE, out | line: OUTLINE, large | line: OUTLINE}, 0)

    def filled(q):                      # every closed place is small
        q.flood(ink | out, 0, out)
        q.near(ink, ink, line)
        q.map({ink: BODY, out: 0, out | line: OUTLINE}, INSIDE)

    def bare(q):                        # no closed place
        q.near(ink, ink, line)
        q.map({ink: BODY, line: OUTLINE}, 0)

    def glass(q):
        q.flood(ink | out, 0, out)
        q.near(ink, ink, line)
        q.map({ink: BODY, out | line: OUTLINE}, 0)
    r = startpics.Recipe()
    r.dest(PAT_PAGE // 2)
    for place, w, rows, kind in pictures:
        name = '%s:%04X' % (kind, int(place, 16))
        r.size(8 * w + 2, 8 * rows + 2)
        r.read(ink, int(place, 16), w, 8 * rows, x=1, y=1)
        gaps = startpics.closed(np.pad(art.dots[int(place, 16)][1], 1))
        r.piece(*(('bare', bare) if not gaps else ('glass', glass) if kind == 'bubble' else ('filled', filled) if max(gaps) <= SMALL else ('solid', solid)))
        painted = [(8 * b, y, v) for (n, y, b), v in (cmap or {}).items() if n == name and any(v)]
        if painted:
            r.paint(painted)
        r.cut([(x, y) for x, y, _n in art.at[name][1]])
    return r


class Patch:
    name = 'Chuckie Egg 2 figures -> hardware sprites over the game\'s own screen (ready-made pictures; the 128K\'s own two ROMs)'
    hook_page_data = b''
    uses_printer_buffer = False
    keep_printer_buffer = True
    tail_addr = TAIL_ADDR
    max_tail = 0x200                # not-address: bytes

    def __init__(self, prof=None, cmap=None, poke=None, unhook=()):
        """poke: {label or (label, offset): bytes} for a broken build; unhook: places left as the game's."""
        self.prof, self.cmap, self.poke = prof or load_profile(), cmap, dict(poke or {})
        h = self.prof['hooks']
        self.syms = y = {k: int(v, 16) for k, v in h['syms'].items()}
        self.area, self.code, self.setup = (bytes.fromhex(h[k]) for k in ('area', 'code', 'setup'))
        self.stub_extra, self.setup_call = self.setup, y['setup']
        self.unhook = unhook
        self.extra_banks, self.pages, self.art = {}, {}, None
        tailplace.bring_rom128(self, ROM_PAGE)

    def sites_new(self):
        out = []
        for a, e, _n, op in HOOKS:
            if a in self.unhook:
                continue
            new = bytes([op]) + self.syms[e].to_bytes(2, 'little')
            if a == ATTR_LOOP:
                new += b'\xc3' + DONE.to_bytes(2, 'little')
            out.append((a, new))
        return out

    def set_art(self, ram):
        y = self.syms
        self.art = art = Art(lambda a: ram[a - RAM], self.prof['pictures'], y['t_pics'], self.cmap)
        page = bytearray(self.code)
        page += art.table
        page[y['v_count']] = len(self.prof['pictures'])
        for k, v in self.poke.items():
            at = y[k] if isinstance(k, str) else y[k[0]] + k[1]
            page[at:at + len(v)] = v
        if len(page) > PAGE:
            raise ValueError('the lists do not fit: %d bytes' % len(page))
        if len(art.patterns) != PATTERNS:
            raise ValueError('the pictures take %d patterns' % len(art.patterns))
        data = b''.join(art.patterns)
        n = -(-len(data) // RAM)
        self.pages = {HOOK_PAGE: bytes(page).ljust(PAGE, b'\0')}
        for i in range(2 * n):
            self.pages[PAT_PAGE + i] = data[PAGE * i:PAGE * (i + 1)].ljust(PAGE, b'\0')
        self.start_pictures = recipe(art, self.prof['pictures'], self.cmap)
        setup = bytearray(self.setup)
        at = y['entries'] - y['SETUP_ORG']
        setup[at:at + 16] = bytes((0, NORMAL[7], 0, 0)) + bytes(FREE)
        self.stub_extra = bytes(setup)
        self.extra_banks = {ROM_PAGE // 2: self.page + self.altrom_low[1]}
        for p in range(HOOK_PAGE, max(self.pages) + 1, 2):
            self.extra_banks[p // 2] = self.pages.get(p, bytes(PAGE)) + self.pages.get(p + 1, bytes(PAGE))

    def apply(self, snap):
        if not snap.is128 or not snap.port7ffd & 0x10 or snap.port7ffd & 7:
            raise ValueError('Chuckie Egg 2 patch expects its 128K snapshot (ROM 1, bank 0 at the top)')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        for s in T.check(_view(ram)):
            raise ValueError('not the Chuckie Egg 2 dump: site %s holds %s, expected %s' % (s[0], s[2], s[1]))
        if any(ram[AREA - RAM:AREA_END - RAM]):
            raise ValueError('the game\'s unused bytes are not empty in this snapshot')
        self.set_art(ram)
        self.ram = bytes(ram)               # the game as it starts: the unit cases' ground
        for a, new in self.sites_new():
            ram[a - RAM:a - RAM + len(new)] = new
        ram[AREA - RAM:AREA - RAM + len(self.area)] = self.area
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:RAM]), bytes(ram[RAM:2 * RAM]), bytes(ram[2 * RAM:])
        self.sites = self.sites_new()


def _view(ram):
    class View:                     # the converter's snapshot has no machine field: the table reads this
        machine = '128K'
        memory = bytes(RAM) + bytes(ram)
    return View


# ---- painting (docs/COLOURS.md, docs/ENGINE_CONTRACT.md) ---------------------------------------------------------------------

COLOURS = 'docs/profiles/chuckie_egg_2_colours.json'    # a painted colour map; none yet: the colours above


PATTERNS = 362                  # not-address: patterns of the profile's pictures
RECOLOUR = {'game': GAME, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'roles': dict(banks=(14, 15, 16), count=PATTERNS, body=BODY, inside=INSIDE, outline=OUTLINE),
            'note': 'key = KIND:picture:line,byte of the picture\'s box (one dot of margin round it); eight values 1-15, 0 = the default'}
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
    for place, w, rows, kind in load_profile()['pictures']:
        d.update(('%s:%s' % (kind, place)).encode() + bits(peek, int(place, 16), w, rows).tobytes())
    return {'schema': 1, 'game': GAME, 'engine': GAME, 'keys': 'chuckie_egg_2-1: KIND:picture:line,byte', 'inputs': d.hexdigest(), 'geometry': None}


def _build_of(nex, cmap=None):
    from .recolour import banks
    have = banks(nex)
    ram, p = have[5] + have[2] + have[0], Patch(cmap=cmap)
    if have.get(HOOK_PAGE // 2, b'')[:64] != p.code[:64]:
        raise ValueError('not a Chuckie Egg 2 sprite build of this version')
    p.set_art(ram)
    return p


def recolour(nex, cmap):
    """This engine's sprite .nex + a colour map -> (new .nex, info): the patterns made again; anything else is refused."""
    from .recolour import banks
    p = _build_of(nex, {map_key(k) if isinstance(k, str) else k: v for k, v in cmap.items()})
    have = banks(nex)
    new = {b: p.extra_banks[b] for b in range(PAT_PAGE // 2, max(p.extra_banks) + 1)}
    if any(len(have.get(b, b'')) != len(v) for b, v in new.items()):
        raise ValueError('not a Chuckie Egg 2 sprite build of this version')
    out, changed = startpics.repaint(nex, p, new)
    return out, {'banks changed': changed, 'map entries': len(cmap)}


def paint_figures(nex):
    """The pictures of a build as their patterns (figpaint): KIND:picture."""
    return _build_of(nex).art.at


# ---- build -------------------------------------------------------------------------------------------------------------------

def boot_check(nex, z80, patch=None, tail=None, nexload=False):
    """The NEX booted in the Next model to the start: registers, the banks = the (patched) snapshot's, RAM, paging, both of the
    128K's ROMs as the alternate ROM."""
    import copy
    from . import nextboot, z80tonex as zt
    from skoolkit import ROM128, read_bin_file
    s = zt.Z80Snapshot(z80)
    if patch is not None:
        patch = copy.deepcopy(patch)
        patch.apply(s)
    st = nextboot.boot(nex, s.pc, nexload=nexload)
    R, mem = st['R'], st['mem']
    bad = [b for b in st['bad'] if not b[0].startswith('read of ROM')]
    w = lambda h, lo: R[h] * 256 + R[lo]
    got = [w(2, 3), w(4, 5), w(6, 7), w(0, 1), w(8, 9), w(10, 11), w(18, 19), w(20, 21), w(22, 23), w(16, 17), R[12], R[14], R[27], R[26]]
    exp = [s.bc, s.de, s.hl, s.a * 256 + s.f, s.ix, s.iy, s.bc_, s.de_, s.hl_, s.a_ * 256 + s.f_, s.sp, s.i, s.im, s.iff1]
    bad += [('register', i, g, e) for i, (g, e) in enumerate(zip(got, exp)) if g != e]
    banks = nextboot.load_nex(nex)[0]
    bad += [('NEX bank differs from the (patched) snapshot', b) for b in (5, 2, 0) if bytes(banks[b]) != bytes(s.banks[b])]
    ram = s.banks[5] + s.banks[2] + s.banks[0]
    t0, t1 = tail or (TAIL_ADDR, TAIL_ADDR + 0x100)
    diffs = [a for a in range(hwaddr.SCREEN, 0x10000) if mem[a] != ram[a - hwaddr.SCREEN] and not t0 <= a < t1]
    if diffs:
        bad.append(('RAM differs', len(diffs), diffs[:6]))
    if st['p7ffd'] != s.port7ffd or st['p1ffd'] != 4:           # ROM 1 = the Next's ROM 3
        bad.append(('paging', hex(st['p7ffd']), hex(st['p1ffd'])))
    if st['mmu'] != [0xFF, 0xFF, 10, 11, 4, 5, 0, 1]:
        bad.append(('MMU', st['mmu']))
    if st['nr'].get(0x8C, 0) != 0x80:
        bad.append(('$8C', st['nr'].get(0x8C)))
    for k in (0, 1):
        own, regs = read_bin_file(ROM128[k], RAM), range(0x3CA0, 0x3CB4) if k else ()          # not-address: the start-up's registers in ROM 1
        off = [a for a in range(RAM) if st['alt'][k][a] != own[a] and a not in regs]
        if off:
            bad.append(('alternate ROM image %d is not the 128K\'s ROM %d' % (k, k), len(off), off[:4]))
    if patch is not None and (0x15, 0x01) not in st['nrlog']:
        bad.append(('sprites not enabled',))
    return bad


def build(z80, out, name, say=print):
    """The plain build (the 128K's two ROMs as its alt ROM) and the sprite build, with their boot checks. -> (ok, patch applied)"""
    from . import z80tonex as zt
    good, patch = True, None
    cmap = colour_map()
    for label, tail, patch in (('Plain', '', tailplace.Plain128(keep_printer_buffer=True)), ('Sprites', '_sprites', Patch(cmap=cmap))):
        path = os.path.join(out, name + tail + '.nex')
        conv = zt.convert(z80, path, None, True, quiet=True, patch=patch, keep_printer_buffer=True)
        at = (conv[1], conv[1] + len(conv[2]))
        who = None if label == 'Plain' else patch
        bad = boot_check(path, z80, who, at) + boot_check(path, z80, who, at, nexload=True)
        with open(path, 'rb') as f:
            md5 = hashlib.md5(f.read()).hexdigest()
        say('%-10s: %s  %s  tail %04X  boot %s' % (label, os.path.basename(path), md5, conv[1], 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:300]))
        good = good and not bad
        if label == 'Sprites':
            same, told = startpics.line(path)
            say(told)
            good = good and same
    return good, patch


# ---- the verifier -----------------------------------------------------------------------------------------------------------

def quick_run(mem, R, start, stop):
    """Plain Z80 code on SkoolKit's compiled simulator -> (memory, registers)"""
    from skoolkit import CSimulator
    s = CSimulator(bytearray(mem))
    for i in range(len(R)):
        s.registers[i] = R[i]
    s.run(start, stop)
    return s.memory, list(s.registers)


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


LINES, WIDE = 192, 256


def lay(area, pic, x, y):
    """pic's dots that are not 0 into area (192 x 256) at x, y, cut at its edges"""
    h, w = pic.shape
    y0, y1, x0, x1 = max(0, y), min(LINES, y + h), max(0, x), min(WIDE, x + w)
    if y0 < y1 and x0 < x1:
        p = pic[y0 - y:y1 - y, x0 - x:x1 - x]
        area[y0:y1, x0:x1][p != 0] = p[p != 0]


def screen_bits(mem):
    np = _np()
    b = np.frombuffer(bytes(mem[hwaddr.SCREEN:hwaddr.SCREEN + 6144]), np.uint8)        # not-address: the screen's bytes
    y = np.arange(LINES)
    rows = (y >> 6) * 2048 + (y & 7) * 256 + (y >> 3 & 7) * 32          # not-address: how the screen's lines lie
    return np.unpackbits(b[rows[:, None] + np.arange(32)], axis=1).astype(bool)


def xy(a):
    return (a & 31) * 8, ((a >> 8) & 7) | ((a >> 2) & 0x38) | ((a >> 5) & 0xC0)


def word(m, a):
    return m[a] | m[a + 1] << 8


def paper(mem):
    a = mem[PAPER]
    return (BRIGHT if a & 64 else NORMAL)[a >> 3 & 7]


class Checker:
    """Original and build from one state at every patched place, over any source of states: a recording or made-up ones."""

    def __init__(self, patch, collect=0, speed=0):
        from .sk import _rw_simulator
        if patch.art is None:
            raise ValueError('the patch has no pictures yet: apply() it to the snapshot first')
        self.rom = rom1()
        self.patch, self.speed = patch, speed
        self.sim = _rw_simulator()(bytearray(0x10000), {}, config={'int_active': 0})       # not-address: 64K
        self.sim.memory[:RAM] = self.rom
        self.nx = Next(self.sim, patch, self.rom, speed=speed, fast=FAST)
        self.c, self.ex = collections.Counter(), collections.defaultdict(list)
        self.states, self.kept, self.collect, self.frame = [], collections.Counter(), collect, 0
        self.seen, self.own = spritecheck.Passes(), lookcheck.Own()
        self.shows, self.skipped, self.inject = {}, {}, None
        self.looked, self.want = {}, None
        self.room, self.changed = None, True
        self.sizes = {int(p, 16): (w, r) for p, w, r, _k in patch.prof['pictures']}
        self.patch_bytes = patch.sites_new() + [(AREA, patch.area)]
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
        self.nx.hook[:] = self.patch.pages[HOOK_PAGE]
        for a in self.nx.attrs:
            a[3] = 0
        self.shows, self.skipped, self.want = {}, {}, None
        self.room, self.changed = None, True

    def fail(self, k, info=()):
        self.c[k + '!'] += 1
        if len(self.ex[k]) < 5:
            self.ex[k].append((self.frame,) + tuple(info))

    def patched(self, pc, R, mem, stop):
        """-> error or None; the machine is left as the patched code leaves it."""
        sim, nx = self.sim, self.nx
        m, r, ops = sim.memory, sim.registers, sim.opcodes
        m[RAM:] = mem[RAM:]
        for a, new in self.patch_bytes:
            m[a:a + len(new)] = new
        r[:] = R
        nx.t_last = R[25]
        r[24], low, n = pc, R[12], 0
        while n < 200000:                      # not-address: instruction budget
            p = r[24]
            if p == stop and n:
                self.depth = R[12] - low
                return None
            ops[m[p]]()
            n += 1
            if nx.slots[0] == 0xFF:
                low = min(low, r[12])
        return 'the patched code did not come back'

    def figure(self, mem, rec):
        """What the original's draw of this record shows: (name, colour byte, x, y, dots) or None; and the cells it colours"""
        hl, c, b, ink = self.cells
        place = word(mem, rec)
        listed = rec in RECORDS and self.sizes.get(place) == (mem[rec + 7], mem[rec + 6])
        skip, show = [], False
        for row in range(c):
            for i in range(b):
                a = hl + 32 * row + i
                v = mem[a] & 0xF8 | ink
                if listed and (v ^ v >> 3) & 7:
                    skip.append(a)
                    show = True
        if not show:
            return None, skip
        name, dots = self.patch.art.dots[place]
        x, y = xy(word(mem, rec + 4))
        bright = 8 if (mem[PAPER] | ink) & 0x40 else 0
        return (name, COLOUR[(ink & 7) + bright], x, y, dots, place), skip

    def layer(self, mem):
        """What the sprite layer must hold: entry * 256 + colour at every dot, from the original's figures. The room's colour counts
        from the last change of the figures shown: the game sets the next room's a few frames before it takes the old figures off"""
        if self.changed or self.room is None:
            self.room, self.changed = paper(mem), False
        np = _np()
        want = np.zeros((LINES, WIDE), np.uint16)
        for rec in reversed(RECORDS):
            f = self.shows.get(rec)
            if f:
                pic = self.looked.get(f[5])
                if pic is None:
                    pic = self.looked[f[5]] = look(np.pad(f[4], 1), f[0].startswith('bubble:'))
                table = np.array([0, 256 * BODY + f[1], 256 * INSIDE + self.room, 256 * OUTLINE + self.room], np.uint16)
                lay(want, table[pic], f[2] - 1, f[3] - 1)
        return want

    def have(self):
        np, nx = _np(), self.nx
        have = np.zeros((LINES, WIDE), np.uint16)
        for x, y, place, first in nx.sprites():
            d = nx.dots(place)
            table = np.array([0] + [256 * e + nx.colour[first + e] for e in range(1, 16)], np.uint16)
            lay(have, table[d], x, y)
        return have

    def compare(self, mem, name):
        """The sprite layer against the original's figures, at a place where the sprites must be up to date"""
        np, c = _np(), self.c
        want, have = self.layer(mem), self.have()
        c['sprite layers compared'] += 1
        c['sprite dots compared'] += int((want != 0).sum())
        shown = self.nx.sprites()
        c['most sprites'] = max(c['most sprites'], len(shown))
        lines = np.zeros(LINES + 64, np.int32)
        for _x, y, _p, _f in shown:
            lines[max(0, y):y + 16] += 1
        c['most sprites on a line'] = max(c['most sprites on a line'], int(lines.max()))
        c['most patterns on show'] = max(c['most patterns on show'], len({s[2] for s in shown}))
        c['most figures'] = max(c['most figures'], len(self.shows))
        if (want != have).any():
            y, x = [int(v[0]) for v in np.nonzero(want != have)]
            self.fail('the figures are not the original\'s', (name, int((want != have).sum()), 'x %d y %d' % (x, y), hex(want[y, x]), hex(have[y, x]), mem[ROOM]))

    def passes(self, mem):
        """At the interrupt's settle: every figure the original shows has its sprites; every 8th, its body is its picture's dots"""
        np, nx = _np(), self.nx
        bodies = collections.defaultdict(lambda: np.zeros((LINES, WIDE), np.uint8))
        for x, y, place, first in nx.sprites():
            lay(bodies[first >> 4], nx.dots(place), x, y)
        want, got = [], []
        for rec, f in self.shows.items():
            i = RECORDS.index(rec)
            area = np.zeros((LINES, WIDE), np.uint8)
            lay(area, f[4].astype(np.uint8), f[2], f[3])
            if not area.any():
                continue
            name = '%d' % i
            want.append(name)
            if (bodies[i][area == 1] == BODY).all():
                got.append(name)
            if self.c['settles'] % 8 == 0:
                kind = f[0].split(':')[0]
                self.own.add(self.frame, kind, zip(*(v.tolist() for v in np.nonzero(bodies[i] == BODY))),
                             zip(*(v.tolist() for v in np.nonzero(area))))
        self.seen.add(self.frame, want, got)

    def on_screen(self, mem):
        """At the interrupt's end: the dots of every figure the original shows are on its screen (all but what an erase took)"""
        np = _np()
        scr = screen_bits(mem)
        for f in self.shows.values():
            area = np.zeros((LINES, WIDE), np.uint8)
            lay(area, f[4].astype(np.uint8), f[2], f[3])
            n = int(area.sum())
            self.c['figure dots looked for'] += n
            self.c['figure dots an erase took'] += n - int(scr[area == 1].sum())
            if n > 8 and scr[area == 1].mean() < 0.5:
                self.c['figures mostly gone from the original\'s screen'] += 1

    def hit_test(self, R, mem):
        """The game's hit test with the build's colour cells: the same result"""
        theirs = bytearray(mem)
        n = 0
        for a, (mine, wrote) in self.skipped.items():
            if mem[a] == wrote and mine != wrote:
                theirs[a] = mine
                n += 1
        self.c['hit tests'] += 1
        if not n:
            return
        self.c['hit tests with other colours'] += 1
        back = word(mem, R[12])
        (m1, r1), (m2, r2) = quick_run(mem, R, HIT, back), quick_run(theirs, R, HIT, back)
        for a in self.skipped:
            m2[a] = m1[a]
        if r1[:25] != r2[:25] or bytes(m1[RAM:]) != bytes(m2[RAM:]):
            self.fail('the hit test differs with the build\'s colours', (mem[ROOM],))

    def on_pc(self, pc, sim):
        m = sim.memory
        mem = self.rom + bytes(m.memory[1]) + bytes(m.memory[2]) + bytes(m.memory[3])
        self.step(pc, list(sim.registers), mem)

    def step(self, pc, R, mem, speed=None):
        if pc == END:
            return self.on_screen(mem)
        if pc == HIT:
            return self.hit_test(R, mem)
        nx, c, name = self.nx, self.c, NAMES[pc]
        c[name] += 1
        if any(mem[AREA:AREA_END]):
            self.fail('the game wrote its unused bytes', (name,))
            mem = mem[:AREA] + bytes(AREA_END - AREA) + mem[AREA_END:]
        caller = word(mem, R[12])
        if self.collect and self.kept[pc, caller] < self.collect:
            self.kept[pc, caller] += 1
            self.states.append((pc, list(R), mem))
        if speed is not None:
            nx.set_speed(speed)
        was = nx.nr[7] & 3
        iy = R[10] << 8 | R[11]
        stop = {ATTR_LOOP: DONE, WIPE_CALL: WIPE, WIPE2_CALL: WIPE2}.get(pc, pc + 3)
        if pc == ISR_LAST and not R[1] & 0x40:
            stop = DRAW
        nx.real, nx.t_last = nx.now(), R[25]
        nx.R[25] = R[25]
        t0, loads = nx.real, nx.loads
        before = [bytes(a) for a in nx.attrs]
        mo, ro = quick_run(mem, R, pc, stop)
        err = self.patched(pc, R, mem, stop)
        if err:
            return self.fail(err, (name,))
        m, r = self.sim.memory, list(self.sim.registers)
        spent = nx.now() - t0
        c['T original'] += ro[25] - R[25]
        c['T build'] += round(spent)
        c['T of ' + name] += round(spent)
        c['T most ' + name] = max(c['T most ' + name], round(spent))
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
        # what the original shows from here on
        sync = False
        cells = ()
        if pc == ATTR_LOOP:
            self.cells = (R[6] << 8 | R[7], R[3], R[2], mem[iy + 9])
            f, cells = self.figure(mem, iy)
            if f:
                self.shows[iy], self.changed = f, True
                c['draws of a figure'] += 1
                c['colour cells under figures'] += len(cells)
            else:
                self.changed |= bool(self.shows.pop(iy, None))
                if iy in RECORDS:
                    c['draws of an unlisted or hidden figure'] += 1
                    if word(mem, iy) not in self.sizes:
                        self.c['unlisted picture %04X' % word(mem, iy)] += 1
            hl, rows, w, ink = self.cells
            for row in range(rows):
                for i in range(w):
                    a = hl + 32 * row + i
                    if a in cells:
                        old = self.skipped.get(a)
                        mine = old[0] if old and old[1] == mem[a] else mem[a]
                        self.skipped[a] = (mine, mo[a])
                    else:
                        self.skipped.pop(a, None)
            sync = caller != LIST_RET
        elif pc == ERASE:
            sa, rows, w = word(mem, iy + 0x0E), mem[iy + 0x10] + 1, mem[iy + 0x11]
            if hwaddr.ATTR <= sa < hwaddr.PRINTER_BUFFER:
                for row in range(rows):
                    for i in range(w):
                        self.skipped.pop(sa + 32 * row + i, None)
            if iy in RECORDS and caller not in FOLLOWED:
                self.changed |= bool(self.shows.pop(iy, None))
                sync = True
        elif pc in (CLS, WIPE_CALL, WIPE2_CALL):
            self.shows, self.skipped, self.changed, sync = {}, {}, True, True
        else:
            sync = True
        # memory: the original's but for the cells left in the scenery's colour, the entries' own bytes and the dead stack
        a, b = bytearray(mo[RAM:]), bytearray(m[RAM:])
        for x in cells:
            a[x - RAM] = mem[x]
        for x, new in self.patch_bytes:                     # the build's own bytes, the original's again
            b[x - RAM:x - RAM + len(new)] = mem[x:x + len(new)]
        lo, hi = R[12] - STACK_MAX - RAM, R[12] - RAM
        if pc == ISR_LAST and stop == DRAW:
            hi -= 2
        a[lo:hi] = b[lo:hi]
        if a != b:
            where = [i for i in range(len(a)) if a[i] != b[i]]
            self.fail('memory differs', (name, len(where), ['%04X' % (i + RAM) for i in where[:6]]))
        if sync:
            self.compare(mem, name)
            if pc in (CLS, WIPE_CALL, WIPE2_CALL):
                c['sprites left after a clear'] += len(nx.sprites())
        elif [bytes(x) for x in nx.attrs] != before:
            self.fail('sprites moved before the settle', (name,))
        if pc == ISR_LAST:
            self.passes(mem)
        for k, v in list(nx.c.items()):
            if v:
                self.fail(k.rstrip('!'), (name, v))
                nx.c[k] = 0

    def result(self):
        self.c['frames'] = self.frame
        return self.c, dict(self.ex)


def verify(patch, rzx_path, stop=None, collect=0, progress=None, windows=None):
    """Replay the original -> (Counter, examples[, states]); failures end in '!'. windows (period, length): only those frames."""
    from . import rzx as RZ
    chk = Checker(patch, collect)
    state = {'in': True}

    def frame_end(sim):
        chk.frame += 1
        if windows:
            inside = chk.frame % windows[0] < windows[1]
            if inside and not state['in']:
                chk.reset()
            state['in'] = inside
        if progress and not chk.frame % 2000:       # not-address: frames between progress lines
            progress(chk.frame, chk.c)

    def on_pc(pc, sim):
        if state['in']:
            chk.on_pc(pc, sim)
    n, err = RZ.trace(rzx_path, PCS, on_pc if windows else chk.on_pc, stop=stop, on_frame_end=frame_end)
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
CALLER = 0x9189             # not-address: a draw's caller outside the interrupt


class Scene:
    """Made-up draws and erases on the start state: the registers come from the game's own code"""

    def __init__(self, chk, ram, paper_byte=0x00, im1=False):
        self.chk = chk
        self.m = bytearray(chk.rom) + bytearray(ram)
        self.m[PAPER] = paper_byte
        self.m[hwaddr.ATTR:hwaddr.ATTR + 768] = bytes([paper_byte]) * 768        # not-address: the colour cells
        self.sp, self.iff = 0xFFF0, int(im1)    # not-address: a stack for the made-up cases, the game's own place

    def regs(self, sp):
        R = [0x55] * 29
        R[12], R[14], R[15], R[24], R[25] = sp, 0xFE, 0x22, 0, 0                  # not-address: I, R
        R[26], R[27], R[28] = self.iff, 1 if self.iff else 2, 0
        return R

    def record(self, rec, place, x, y, ink, size=None):
        w, rows = size or self.chk.sizes[place]
        m = self.m
        attr = hwaddr.ATTR + (y >> 3) * 32 + (x >> 3)
        scr = hwaddr.SCREEN + ((y & 0xC0) << 5) + ((y & 7) << 8) + ((y & 0x38) << 2) + (x >> 3)
        m[rec:rec + 8] = place.to_bytes(2, 'little') + attr.to_bytes(2, 'little') + scr.to_bytes(2, 'little') + bytes([rows, w])
        m[rec + 9] = ink

    def run(self, rec, entry, at, caller, speed=None):
        """The game's routine from `entry` to the patched place `at`, then the place itself"""
        m = self.m
        m[self.sp - 2:self.sp] = caller.to_bytes(2, 'little')
        R = self.regs(self.sp - 2)
        R[10], R[11] = rec >> 8, rec & 255
        if at != entry:
            got, R = quick_run(m, R, entry, at)
            self.m = m = bytearray(got)
        self.chk.step(at, R, bytes(m), speed)
        stop = DONE if at == ATTR_LOOP else at + 3
        self.m = bytearray(quick_run(m, R, at, stop)[0])

    def draw(self, rec, place, x, y, ink=7, caller=CALLER, speed=None):
        self.record(rec, place, x, y, ink)
        self.run(rec, DRAW, ATTR_LOOP, caller, speed)

    def erase(self, rec, caller, speed=None):
        m = self.m
        for i, k in enumerate((0, 1, 2, 3, 4, 5, 6, 7)):
            m[rec + (0x16, 0x17, 0x0E, 0x0F, 0x18, 0x19, 0x10, 0x11)[i]] = m[rec + k]
        self.run(rec, ERASE, ERASE, caller, speed)

    def plain(self, at, caller=CALLER, z=None, speed=None):
        m = self.m
        m[self.sp - 2:self.sp] = caller.to_bytes(2, 'little')
        R = self.regs(self.sp - 2)
        R[10], R[11] = 0xA4, 0x02               # not-address: the lying item's record
        if z is not None:
            R[1] = 0x40 if z else 0x00
        self.chk.step(at, R, bytes(m), speed)


def unit_tests(patch, states=(), enough=None):
    """Every picture at every edge (the recording's or not), every record, hidden and unlisted ones, the settle, the clears, erases
    of both kinds, colours, interrupts on, four speeds. enough: stop at so many failures (a broken build)."""
    chk = Checker(patch)
    pics = [(int(p, 16), w, r) for p, w, r, _k in patch.prof['pictures']]
    by_kind = {k: int(p, 16) for p, _w, _r, k in patch.prof['pictures']}
    big, man, item = by_kind['giant'], by_kind['harry'], by_kind['item']

    def full():
        return enough and sum(v for k, v in chk.c.items() if k.endswith('!')) >= enough
    try:
        for pc, R, mem in list(states):
            chk.reset()
            chk.step(pc, R, mem)
        chk.reset()
        sc = Scene(chk, patch.ram)
        # the basics, so that a broken build stops early
        sc.draw(HARRY, man, 64, 100, 6)
        sc.draw(FIRST, big, 96, 40, 5, speed=1)
        sc.draw(FIRST + RECORD, man, 68 // 8 * 8, 104, 2, caller=LIST_RET, speed=2)
        sc.plain(ISR_LAST, z=True)
        sc.erase(FIRST, CALLER, speed=3)
        sc.erase(HARRY, FOLLOWED[0])
        sc.draw(HARRY, man, 72, 101, 6, caller=LIST_RET)
        sc.plain(ISR_LAST, z=False)
        sc.plain(CLS)
        sc.draw(HARRY, man, 0, 0, 6)
        sc.plain(WIPE_CALL)
        sc.draw(HARRY, man, 8, 176, 6)
        sc.plain(WIPE2_CALL)
        sc.draw(HARRY, man, 8, 176, 0)              # hidden: black on black
        sc.draw(HARRY, man, 8, 176, 5)
        sc.draw(HARRY, man, 8, 176, 0)              # hidden again: it must go
        for n, (place, w, rows) in enumerate(pics):
            if full():
                break
            rec = RECORDS[n % RECS]
            for x, y in ((0, 0), (256 - 8 * w, 192 - 8 * rows), (256 - 8 * w, 1 + n % 7), (n % (33 - w) * 8, 17 + n * 5 % 120)):
                sc.draw(rec, place, x, y, 1 + n % 7, speed=n % 4)
            sc.plain(ISR_LAST, z=True)
            if n % RECS == RECS - 1:
                sc.plain(CLS)
        # a magenta room: black figures, the outline in the room's paper; a bright room
        for byte, ink in ((0x18, 0), (0x47, 2), (0x0E, 6)):
            sc = Scene(chk, patch.ram, byte)
            sc.plain(CLS)
            for k, rec in enumerate(RECORDS):
                if not full():
                    sc.draw(rec, pics[(k * 17) % len(pics)][0], 8 * (k % 6) * 4 // 2 * 2, 24 + 16 * (k % 3), ink)
        # the pattern memory runs round: large pictures one after another, others on show
        sc = Scene(chk, patch.ram)
        sc.plain(CLS)
        sc.draw(HARRY, man, 8, 16, 6)
        for k, (place, _w, _r) in enumerate(sorted(pics, key=lambda q: -q[1] * q[2])[:24]):
            if not full():
                sc.draw(FIRST + RECORD * (k % 3), place, 64 + 8 * k, 40 + k, 1 + k % 7)
        # unlisted picture and another size: no sprite, the colour written as the game does
        sc.record(FIRST, item + 2, 40, 40, 5, size=(1, 1))
        sc.run(FIRST, DRAW, ATTR_LOOP, CALLER)
        sc.record(FIRST, item, 40, 40, 5, size=(2, 2))
        sc.run(FIRST, DRAW, ATTR_LOOP, CALLER)
        # not a figure's record
        sc.draw(0xA402, item, 40, 40, 5)            # not-address: the lying item
        sc.draw(HARRY, by_kind['dog'], 40, 40, 5)   # another kind's picture in the player's record: the record's colour
        # interrupts on (IM 1): given back
        sc = Scene(chk, patch.ram, 0, im1=True)
        sc.plain(CLS)
        sc.draw(HARRY, man, 64, 100, 6)
        sc.erase(HARRY, CALLER)
        sc.plain(ISR_LAST, z=True)
    except (IndexError, ValueError, KeyError) as e:
        chk.fail('the case could not run', (repr(e),))
    if chk.seen.without:
        chk.fail('a figure without its sprite', (chk.seen.first,))
    UNIT_EX.clear()
    UNIT_EX.update(chk.ex)
    u = collections.Counter({k + ' FAIL!': v for k, v in ((k[:-1], v) for k, v in chk.c.items() if k.endswith('!'))})
    u['unit cases'] = sum(chk.c[k] for k in NAMES.values())
    u['most sprites'], u['most patterns on show'] = chk.c['most sprites'], chk.c['most patterns on show']
    return u


NOP3 = b'\0\0\0'
NEGATIVES = (('the ink of a figure written into the cells', dict(poke={'neg_ink': b'\0\0'})),
             ('a hidden record keeps its sprite', dict(poke={'neg_hide': b'\x3c'})),
             ('a draw does not mark the sprites as changed', dict(poke={'neg_dirty': NOP3})),
             ('a draw outside the interrupt waits', dict(poke={'neg_outside': NOP3})),
             ('an erase leaves the sprite', dict(poke={'neg_erase': NOP3})),
             ('sprites stay on over a screen clear', dict(poke={'neg_cls': NOP3})),
             ('sprites stay on over the wipe', dict(poke={'neg_wipe': NOP3})),
             ('sprites stay on over the second wipe', dict(poke={'neg_wipe2': NOP3})),
             ('no settle at the interrupt\'s end', dict(poke={'neg_settle': NOP3})),
             ('sprites no longer used stay', dict(poke={('neg_off', 3): NOP3 + b'\0'})),
             ('the figure\'s colour is another', dict(poke={'neg_col': NOP3})),
             ('the outline\'s colour is not the room\'s', dict(poke={'neg_line': NOP3})),
             ('the inside\'s colour is not the room\'s', dict(poke={'neg_in': NOP3})),
             ('the sprites one line low', dict(poke={('neg_y', 1): b'\x21'})),
             ('the draws have no sprites', dict(unhook=(ATTR_LOOP,))),
             ('IX is lost', dict(poke={('neg_ix', 1): b'\0'})))


def applied(patch, z80):
    from . import z80tonex as zt
    patch.apply(zt.Z80Snapshot(z80))
    return patch


def negative_patches(z80):
    return [(n, applied(Patch(**dict(k)), z80)) for n, k in NEGATIVES]


# ---- auto ------------------------------------------------------------------------------------------------------------------

VIS_METHOD = 'colour cells under figures at every draw: how many the build gives the figure\'s ink, the original beside it'


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : %s (the game\'s own screen; Harry, the creatures and the falling item as ready-made sprites over their dots)' % GAME)
    ok, patch = build(z80, out, name, say)
    say('Pictures  : %d in %d patterns' % (len(patch.art.at), len(patch.art.patterns)))
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        json.dump({'default': name + '_sprites.nex', 'plain': name + '.nex'}, f, indent=1)
    quick = getattr(a, 'quick', None)
    quick = quick and max(quick, SHORTEST)
    for i, r in enumerate(list(a.rzx or [])):
        c, ex, states = verify(patch, r, stop=quick, collect=2)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['sprite layers compared'] or not c['draws of a figure']:
            fails['nothing checked'] = 1
        if c['sprites left after a clear']:
            fails['sprites left after a clear'] = c['sprites left after a clear']
        text = spritecheck.report(runchecks.RUN, verify.last.seen, declared='')
        if verify.last.seen.without or not verify.last.seen.figures:
            fails['figures without a sprite'] = verify.last.seen.without
        looks = lookcheck.own(runchecks.RUN, verify.last.own)
        if verify.last.own.wrong or not verify.last.own.figures:
            fails['a figure is not drawn as the original draws it'] = 1
        u = unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('!')})
        say('Unit      : %d cases, every picture at the edges -> %s' % (u['unit cases'], 'PASS' if not any(k.endswith('!') for k in u) else 'FAIL %s' % dict(u)))
        say('Verify    : %s  %d frames; %s; %d sprite layers, %d dots; most sprites %d, on a line %d, patterns on show %d; %d hit tests, %d with other colours; %s -> %s' % (
            os.path.basename(str(r)), c['frames'], ', '.join('%d %s' % (c[k], k) for k in NAMES.values()), c['sprite layers compared'],
            c['sprite dots compared'], c['most sprites'], c['most sprites on a line'], c['most patterns on show'], c['hit tests'],
            c['hit tests with other colours'], text, 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        say('            T of the hooks at 28 MHz as 3.5 MHz T: %s; stack %d bytes' % (
            ', '.join('%s at most %d' % (k, c['T most ' + k]) for k in NAMES.values() if c[k]), c['stack, most bytes']))
        say('            figure dots looked for on the original\'s screen %d, taken by an erase %d; figures mostly gone %d' % (
            c['figure dots looked for'], c['figure dots an erase took'], c['figures mostly gone from the original\'s screen']))
        say('            unlisted or hidden draws %d; unlisted pictures: %s' % (
            c['draws of an unlisted or hidden figure'], sorted(k.split()[-1] for k in c if k.startswith('unlisted picture')) or 'none'))
        say('            ' + looks)
        for k, v in list(ex.items()) + list(UNIT_EX.items()):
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
            vis = [c['colour cells under figures'], 0, c['colour cells under figures']]
            ok = visiblecheck.report(runchecks.RUN, VIS_METHOD, *vis).get('status') != 'fail' and ok
            say('Visible   : colour cells under figures %d; given the figure\'s ink by the build %d, by the original %d' % tuple(vis))
        ok = ok and not fails
    if not a.rzx:
        say('Verify    : no recording: build only (a rebuild; the verify recipe replays the recording)')
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
