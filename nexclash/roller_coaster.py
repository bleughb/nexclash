"""Roller Coaster (Elite Systems 1986, 128K): every figure the game draws as hardware sprites over a second screen that holds the room
without them. Facts: games/roller_coaster.md; game addresses: docs/sites/roller_coaster.json; hooks: asm/roller_coaster_hooks.asm.
The game XORs its figures into bank 5 and reads dots and colours back from it, so bank 5 stays exactly the game's. Bank 7 is shown: the
room as drawn, a ride taken out of it when it first moves, the game's colours except under a figure's own paint. Pictures are ready-made
sprite pieces cut from the game's picture data, the ROM bytes it reads as pictures included (the build brings the 128K's own ROMs)."""
import collections
import copy
import hashlib
import json
import os

from . import enginekit, hooklib, hwaddr, lookcheck, runchecks, scenerypaint, sitetable, spritecheck, startpics, tailplace, visiblecheck

GAME = 'roller_coaster'
T = sitetable.load(GAME)
S = T.site

BANK = hwaddr.BANK_SIZE
PAGE = 0x2000                   # not-address: a Next memory page
SLOT1 = 0x2000                  # not-address: where the list of held cells starts, at slot 1
HOOK_PAGE, LOOK_PAGE, PAT_PAGE = 26, 27, 28         # not-address: Next pages of the hooks, the table, the patterns
ROM_PAGE, B7_PAGE, WORK_PAGE = 24, 14, 15           # not-address: the alt ROM's page (its low half behind it), the second screen's, the list's
PAT = 128                       # not-address: bytes of a 16 x 16 pattern of 4 bits
BODY, INSIDE, OUTLINE = 1, 2, 3
# not-address: the computer's sixteen inks in the sprite palette's 3-3-2 form
INKS = (0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0x00, 0x03, 0xE0, 0xE3, 0x1C, 0x1F, 0xFC, 0xFF)
FREE = (0x02, 0x03, 0xA0, 0xE0, 0xA2, 0xE3, 0x14, 0x1C, 0x16, 0x1F, 0xFC, 0xFF)      # not-address: entries 4-15, for painting

REC, V_W, V_H = 0xAFC8, S('local.var.width'), S('local.var.lines')                  # not-address: the figure call's record
FIG, PAINT, CPAINT, RECT, BAG, CART = (S('local.' + n) for n in ('fig.entry', 'fig.paint', 'cart.paint', 'rect.paint', 'bag.take', 'cart.plot'))
FLASH_A, FLASH_B, OVER, BLACK, LOOP, SPLASH, STEP, JUMP = (S('local.' + n) for n in ('flash.a', 'flash.b', 'over.fill', 'room.black', 'loop.pass', 'splash.plot', 'step.wait', 'jump.start'))
SPLASH_PICS = (S('local.pics.death.first'), S('local.pics.death.end'))
ROM_BYTES = 0x4000              # not-address: pictures below this are the 128K's ROM 1
HOOKS = ((FIG, 'fig.entry', 's_fig', 'figure calls'), (PAINT, 'fig.paint', 's_paint', 'figure paints'),
         (CPAINT, 'cart.paint', 's_paint', 'cart paints'),
         (RECT, 'rect.paint', 's_paint', 'rectangle paints'), (BAG, 'bag.take', 's_bag', 'bags'), (CART, 'cart.plot', 's_cart', 'cart plots'),
         (FLASH_A, 'flash.a', 's_flash', 'flashes'), (FLASH_B, 'flash.b', 's_flash', 'flashes ended'), (OVER, 'over.fill', 's_over', 'games over'),
         (BLACK, 'room.black', 's_clear', 'rooms cleared'), (LOOP, 'loop.pass', 's_loop', 'passes'), (SPLASH, 'splash.plot', 's_splash', 'splashes'),
         (STEP, 'step.wait', 's_loop', 'steps of a jump or a fall'), (JUMP, 'jump.start', 's_loop', 'loops of a jump begun'))
NAMES = {a: n for a, _s, _e, n in HOOKS}
PCS = tuple(a for a, *_ in HOOKS)
CMP = hooklib.CMP_R             # all but T, MEMPTR; R too
INTERIORS = ()


def _np():
    import numpy as np
    return np


def load_profile():
    return enginekit.load_profile(GAME)


def is_roller_coaster(snap):
    return snap.is128 and not T.check(_view(snap))


def _ram48(snap):
    return snap.banks[5] + snap.banks[2] + snap.banks[snap.port7ffd & 7]


def _view(snap):
    class View:
        machine = '128K'
        banks = snap.banks
        port7ffd = snap.port7ffd
        memory = bytes(BANK) + bytes(_ram48(snap))
    return View


def rom1():
    from skoolkit import ROM128, read_bin_file
    return bytes(read_bin_file(ROM128[1], BANK))


# ---- the pictures ----------------------------------------------------------------------------------------------------------------

def look(ink_dots, filled=True, solid=False):
    """Dots with a margin round them -> 0 nothing, 1 body, 2 inside (what the drawing encloses; filled), 3 outline (up, down, left, right);
    solid: what it encloses is body too"""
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
    whole = ~out if filled else ink_dots
    edge = np.zeros_like(whole)
    edge[1:] |= whole[:-1]
    edge[:-1] |= whole[1:]
    edge[:, 1:] |= whole[:, :-1]
    edge[:, :-1] |= whole[:, 1:]
    return np.where(ink_dots, BODY, np.where(whole, BODY if solid else INSIDE, np.where(edge, OUTLINE, 0))).astype(np.uint8)


def pieces(pic):
    """[(x, y)] of 16 x 16 sprites that hold every dot: strips from the top, each from its own left edge"""
    out, y = [], 0
    while pic[y:].any():
        y += int(pic[y:].any(1).argmax())
        cols = pic[y:y + 16].any(0).nonzero()[0]
        out += [(x, y) for x in range(int(cols[0]), int(cols[-1]) + 1, 16)]
        y += 16
    return out


def reader(ram):
    """get(address) over the game's RAM and the ROM it reads as pictures"""
    low = rom1()
    return lambda a: low[a] if a < ROM_BYTES else ram[a - ROM_BYTES]


def bits(get, at, w, h):
    np = _np()
    return np.unpackbits(np.array([get(at + i) for i in range(w * h)], np.uint8).reshape(h, w), axis=1).astype(bool)


def figure_name(fig):
    at, w, h, _depth, _force, kind = fig
    return '%s:%04X-%dx%d' % (kind.replace(' ', '_'), at, w, h)


class Art:
    """Every picture's look and patterns, and the table page the hooks search"""

    def __init__(self, get, figures, lists_at, cmap=None):
        np = _np()
        self.patterns, self.at, self.boxes, ids = [], {}, {}, {}
        lines = collections.defaultdict(list)
        for fig in figures:
            at, w, h, depth, force, kind = fig
            name = figure_name(fig)
            dots = np.pad(bits(get, at, w, h), 1)
            pic = look(dots, filled=not kind.startswith('moving line'), solid=at == S('local.pics.pig.solid'))
            for (n, y, x), v in (cmap or {}).items():
                if n == name:
                    for i in range(8):
                        if pic[y, x + i] and v[i]:
                            pic[y, x + i] = v[i]
            self.boxes[name] = pic
            big = np.pad(pic, ((0, 16), (0, 16)))
            spots = []
            for x, y in pieces(pic):
                p = big[y:y + 16, x:x + 16]
                data = bytes((p[:, ::2] << 4 | p[:, 1::2]).ravel())
                if data not in ids:
                    ids[data] = len(self.patterns)
                    self.patterns.append(data)
                spots.append((x, y, ids[data]))
            self.at[name] = ('at', spots)
            lines[at >> 8].append((fig, spots))
        head, recs, lists = [0] * 256, bytearray(), bytearray()
        size = sum(7 * len(v) + 2 for v in lines.values())
        for high, group in sorted(lines.items()):
            head[high] = lists_at + 512 + len(recs)
            for (at, w, h, depth, force, _k), spots in group:
                where = lists_at + 512 + size + len(lists)
                recs += bytes((at & 255, w, h, depth, force)) + where.to_bytes(2, 'little')
                lists.append(len(spots))
                for x, y, n in spots:
                    lists += bytes((x - 1 + 8, y - 1 + 8)) + n.to_bytes(2, 'little')
            recs += bytes(2)
        self.table = b''.join(v.to_bytes(2, 'little') for v in head) + bytes(recs) + bytes(lists)
        if len(self.table) > PAGE or len(self.patterns) > 640:      # not-address: the table's page, the hooks' list of places
            raise ValueError('the pictures do not fit: table %d, %d patterns' % (len(self.table), len(self.patterns)))


# the pictures again, as steps over the game's and the ROM's own bytes (startpics.py): look() above is what they must give
INK, OUT, EDGE, FILLED = 1, 2, 4, 8     # not-address: bits of a canvas dot while a picture is made


def _source(at, size):
    """Where the maker reads a picture: the game's address, or for one of the ROM's the place in the ROM image the build holds"""
    if at >= ROM_BYTES:
        return at
    if at < PAGE < at + size:
        raise ValueError('a ROM picture at %04X over the two halves of the image' % at)
    return ROM_PAGE // 2, at - PAGE if at >= PAGE else at + PAGE


def picture_recipe(get, art, figures):
    """The sprite patterns of `art` (the default colours) made from the memory: a canvas dot is art.boxes' dot."""
    r, made = startpics.Recipe(), set()
    for fig in figures:
        at, w, h, _depth, _force, kind = fig
        spots = art.at[figure_name(fig)][1]
        new = []
        for x, y, n in spots:
            if n not in made:
                made.add(n)
                new.append((x, y, n))
        if not new:
            continue
        line = kind.startswith('moving line')
        # a line is wider than the canvas: made a pattern at a time, from the bytes that reach it (no fill, so none further off matter)
        for group in ([[n] for n in new] if line else [new]):
            b0, b1 = 0, w
            if line:
                x = group[0][0]
                b0, b1 = max(0, (x - 2) // 8), min(w, (x + 17) // 8 + 1)
            r.size(max([8 * (b1 - b0) + 2] + [x - 8 * b0 + 17 for x, _y, _n in group]), max([h + 2] + [y + 17 for _x, y, _n in group]))
            r.read(INK, _source(at + b0, (b1 - b0) + w * (h - 1)), b1 - b0, h, line=w, x=1, y=1)
            if line:
                r.near(INK, INK, EDGE)
                r.map({EDGE: OUTLINE})
            else:
                r.flood(INK | OUT, 0, OUT)      # what hangs together with the canvas's edge: outside the drawing
                r.map({0: FILLED, OUT: 0})
                r.near(INK | FILLED, INK | FILLED, EDGE)
                r.map({INK: BODY, FILLED: BODY if at == S('local.pics.pig.solid') else INSIDE, EDGE: OUTLINE})
            for x, y, n in group:
                r.dest(PAT_PAGE // 2 + n * PAT // BANK, n * PAT % BANK)
                r.cut([(x - 8 * b0, y)])
        r.mark()
    return r


class Patch:
    name = 'Roller Coaster figures -> hardware sprites over a second screen without them (ready-made pictures)'
    uses_printer_buffer = True          # the game reads it: kept
    keep_printer_buffer = True
    hook_page_data = b''
    tail_addr = None
    setup_call = 0xD000                 # not-address: the loader stub's own setup origin

    def __init__(self, prof=None, cmap=None, poke=None, unhook=()):
        """poke: {label or (label, offset): bytes} for a broken build; unhook: places left as the game's."""
        self.prof, self.cmap, self.poke = prof or load_profile(), cmap, dict(poke or {})
        h = self.prof['hooks']
        self.syms = y = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code, self.code, self.setup = (bytes.fromhex(h[k]) for k in ('rom', 'code', 'setup'))
        self.extra_banks = {}
        tailplace.bring_rom128(self, ROM_PAGE, y['REGS_AT'])
        page, low = bytearray(self.page), rom1()
        at, part = y['ROM_ORG'], self.rom_code
        if any(low[at:at + len(part)]):
            raise ValueError('the hooks\' range at %04X is not free in the ROM' % at)
        page[at - PAGE:at - PAGE + len(part)] = part
        self.page = bytes(page)
        self.stub_extra = self.setup
        self.sites = []
        for a, site, entry, _n in HOOKS:
            if a not in unhook:
                old = T.expected('local.' + site)[:4 if a in (OVER, JUMP) else 3]        # the patched instruction alone
                self.sites.append((a, old, b'\xcd' + y[entry].to_bytes(2, 'little') + bytes(len(old) - 3)))
        self.pages, self.art = {}, None

    def set_art(self, ram):
        y = self.syms
        self.get = reader(ram)
        self.art = art = Art(self.get, self.prof['figures'], 0x2000, self.cmap)     # not-address: the page stands at slot 1
        page = bytearray(self.code).ljust(PAGE, b'\0')
        for k, v in self.poke.items():
            at = y[k] if isinstance(k, str) else y[k[0]] + k[1]
            page[at:at + len(v)] = v
        self.pages = {HOOK_PAGE: bytes(page), LOOK_PAGE: art.table.ljust(PAGE, b'\0')}
        data = b''.join(art.patterns)
        data = data.ljust((len(data) + BANK - 1) // BANK * BANK, b'\0')
        for i in range(len(data) // PAGE):
            self.pages[PAT_PAGE + i] = data[PAGE * i:PAGE * (i + 1)]
        setup = bytearray(self.setup)
        at = y['inks'] - y['SETUP_ORG']
        setup[at:at + 28] = bytes(INKS) + bytes(FREE)
        self.stub_extra = bytes(setup)

    def apply(self, snap):
        if not snap.is128 or snap.port7ffd & 0x17 != 0x10:
            raise ValueError('Roller Coaster patch expects the 128K snapshot, ROM 1 and bank 0')
        ram = bytearray(_ram48(snap))
        bad = T.check(_view(snap))
        if bad:
            raise ValueError('not the Roller Coaster dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        self.ram = ram_before = bytes(ram)  # the game as it starts: the unit cases' ground
        self.set_art(ram)
        for a, old, new in self.sites:
            if bytes(ram[a - BANK:a - BANK + len(old)]) != old:
                raise ValueError('unexpected code at %04X' % a)
            ram[a - BANK:a - BANK + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:BANK]), bytes(ram[BANK:2 * BANK]), bytes(ram[2 * BANK:])
        extra = {ROM_PAGE // 2: self.page + self.altrom_low[1]}
        for p in range(HOOK_PAGE, max(self.pages) + 1, 2):
            extra[p // 2] = self.pages[p] + self.pages[p + 1]
        self.extra_banks = extra
        self.start_pictures = self.recipe(snap, ram_before)

    def recipe(self, snap, before):
        """The pictures made at start-up (startpics.py); with a paint file the colours go behind them as dots of our own."""
        r = picture_recipe(reader(before), self.art, self.prof['figures'])
        if self.cmap:
            plain = Patch(prof=self.prof, cmap={})
            plain.set_art(before)
            base = dict(self.extra_banks)
            for b in _BANKS:
                base[b] = plain.pages[2 * b] + plain.pages[2 * b + 1]
            r.whole = True
            maker, page = startpics.layout(r, max({*snap.banks, *base}) + 1)
            wrote = {}
            startpics.run_page(startpics._pages({**snap.banks, **base, **maker}), page, wrote)
            for b in _BANKS:
                if base[b] != self.extra_banks[b]:
                    startpics.changes(r, b, base[b], self.extra_banks[b], wrote)
        return r


# ---- painting (docs/COLOURS.md, docs/ENGINE_CONTRACT.md) ---------------------------------------------------------------------

COLOURS = 'docs/profiles/roller_coaster_colours.json'   # a painted colour map; none yet: the game's own colours


def _banks_of_patterns():
    prof = load_profile()
    n = prof.get('patterns', 0)
    return n, tuple(PAT_PAGE // 2 + i for i in range((n * PAT + BANK - 1) // BANK))


_PATTERNS, _BANKS = _banks_of_patterns()
RECOLOUR = {'game': GAME, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'roles': dict(banks=_BANKS, count=_PATTERNS, body=BODY, inside=INSIDE, outline=OUTLINE),
            'note': 'key = KIND:picture-WxH:line,dot of the picture\'s box (a line above, a dot to the left of it); eight values 1-15, 0 = the default'}
scenery_map = scenerypaint.ula_map


def map_key(k):
    kind, n, at = k.split(':')
    y, x = at.split(',')
    return kind + ':' + n, int(y), int(x)


def colour_map():
    from . import coloursheet, recolour as rc
    p = rc.build_colours_path(COLOURS)
    p = p if os.path.isabs(p) else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), p)
    return {map_key(k) if isinstance(k, str) else k: v for k, v in coloursheet.load(p).items()}


def colour_identity(peek):
    """The colour map's keys and the game bytes they follow: every picture's dots."""
    low, d = rom1(), hashlib.md5()
    for fig in load_profile()['figures']:
        at, w, h = fig[:3]
        d.update(figure_name(fig).encode() + bytes(low[a] if a < ROM_BYTES else peek(a) for a in range(at, at + w * h)))
    return {'schema': 1, 'game': GAME, 'engine': GAME, 'keys': 'roller_coaster-1: KIND:picture-WxH:line,dot', 'inputs': d.hexdigest(), 'geometry': None}


def _build_of(nex, cmap=None):
    from .recolour import banks
    have = banks(nex)
    p = Patch(cmap=cmap)
    if have.get(ROM_PAGE // 2, b'')[:PAGE] != p.page or HOOK_PAGE // 2 not in have:
        raise ValueError('not a Roller Coaster sprite build of this version')
    ram = bytearray(have[5] + have[2] + have[0])
    for a, old, _new in p.sites:
        ram[a - BANK:a - BANK + len(old)] = old
    p.set_art(ram)
    return p


def recolour(nex, cmap):
    """This engine's sprite .nex + a colour map -> (new .nex, info): the patterns made again; anything else is refused."""
    from .recolour import splice
    p = _build_of(nex, {map_key(k) if isinstance(k, str) else k: v for k, v in cmap.items()})
    first = HOOK_PAGE // 2
    out, changed = splice(nex, {b: p.pages[2 * b] + p.pages[2 * b + 1] for b in (first,) + _BANKS})
    return out, {'banks changed': changed, 'map entries': len(cmap)}


def paint_figures(nex):
    """The pictures of a build as their patterns (figpaint)."""
    return _build_of(nex).art.at


# ---- the builds ----------------------------------------------------------------------------------------------------------------

def boot_check(nex, z80, patch=None, tail=None):
    """Boot the NEX in the Next model to the start PC: registers, RAM, MMU, paging, both of the 128K's ROMs as the alternate ROM, and
    for the sprite build the sprites on."""
    from . import nextboot, z80tonex as zt
    s = zt.Z80Snapshot(z80)
    if patch is not None:
        patch = copy.deepcopy(patch)
        patch.apply(s)
    st = nextboot.boot(nex, s.pc, nexload=patch is not None)
    R, mem = st['R'], st['mem']
    bad = [b for b in st['bad'] if not b[0].startswith('read of ROM')]
    w = lambda h, lo: R[h] * 256 + R[lo]
    got = [w(2, 3), w(4, 5), w(6, 7), w(0, 1), w(8, 9), w(10, 11), w(18, 19), w(20, 21), w(22, 23), w(16, 17), R[12], R[14], R[27], R[26]]
    exp = [s.bc, s.de, s.hl, s.a * 256 + s.f, s.ix, s.iy, s.bc_, s.de_, s.hl_, s.a_ * 256 + s.f_, s.sp, s.i, s.im, s.iff1]
    bad += [('register', i, g, e) for i, (g, e) in enumerate(zip(got, exp)) if g != e]
    ram = _ram48(s)
    t0, t1 = tail if tail else (0, 0)
    diffs = [a for a in range(hwaddr.SCREEN, 0x10000) if mem[a] != ram[a - hwaddr.SCREEN] and not t0 <= a < t1]      # not-address: 64K
    if diffs:
        bad.append(('RAM differs', len(diffs), diffs[:6]))
    if st['p7ffd'] != s.port7ffd:
        bad.append(('paging', hex(st['p7ffd']), hex(s.port7ffd)))
    if st['nr'].get(0x8C, 0) != 0x80:
        bad.append(('$8C', st['nr'].get(0x8C)))
    low = rom1()
    regs = patch.syms['REGS_AT'] if patch is not None else 0x3CA0      # not-address: the plain build's register block
    off = [a for a in range(BANK) if st['alt'][1][a] != (patch.page[a - PAGE] if patch is not None and a >= PAGE and a < 0x3D00 else low[a])   # not-address
           and not regs <= a < regs + 20]        # the start-up's registers in ROM 1
    if off:
        bad.append(('alternate ROM image 1 is not the 128K\'s ROM 1', len(off), off[:4]))
    if patch is not None and (0x15, 0x01) not in st['nrlog']:
        bad.append(('sprites not enabled',))
    return bad


def build(z80, out, name, say=print):
    """The plain build (the 128K's ROMs as its alternate ROM) and the sprite build, with their boot checks. -> (ok, patch applied)"""
    from . import z80tonex as zt
    good, patch = True, None
    for label, tail, patch in (('Plain', '', tailplace.Plain128(keep_printer_buffer=True)), ('Sprites', '_sprites', Patch(cmap=colour_map()))):
        path = os.path.join(out, name + tail + '.nex')
        conv = zt.convert(z80, path, None, True, quiet=True, patch=patch, keep_printer_buffer=True)
        bad = boot_check(path, z80, patch if tail else None, (conv[1], conv[1] + len(conv[2])))
        with open(path, 'rb') as f:
            md5 = hashlib.md5(f.read()).hexdigest()
        say('%-10s: %s  %s  tail %04X  boot %s' % (label, os.path.basename(path), md5, conv[1], 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
        good = good and not bad
        if tail:
            good = startpics.told(path, patch, say) and good
    return good, patch


# ---- the verifier --------------------------------------------------------------------------------------------------------------

FAST = 6.75                     # 28 MHz over 3.5 with the memory's waits
STACK_MAX = 64                  # not-address: bytes below the game's SP nothing lives in
LINES = 144                     # not-address: the play area's lines
DENSE = 16                      # not-address: dots of 64 from which a protected cell is stuff (water, bricks), not lines
LAG_MOVES, LAG_FRAMES = 6, 6    # not-address: how long a sprite may stay behind its figure: a slow pass of the game's own moves the player up to 6 times in 5 frames
ROWS = [(y >> 6) * 2048 + (y & 7) * 256 + (y >> 3 & 7) * 32 for y in range(192)]        # not-address: how the screen's lines lie


def xor_dots(np, scr, pic, addr, shift):
    """pic (h x w*8 bools) XORed into scr (6912 bytes) at screen address addr, the plotters' way: the next byte is the next address"""
    a = addr - hwaddr.SCREEN
    for line in pic:
        if a >= 6144:                                   # not-address: the colours begin
            break
        v = np.packbits(np.concatenate((np.zeros(shift, bool), line, np.zeros(8 - shift, bool))))
        for i, b in enumerate(v):
            if b and 0 <= a + i < 6912:                 # not-address: the screen's bytes
                scr[a + i] ^= b
        a += 256
        if not a >> 8 & 7:
            a += 32 - 2048 if (a & 255) + 32 < 256 else 32 - 256      # not-address: the next character row


class Next(hooklib.NextModel):
    """hooklib's Next with slots 0 and 1, the second screen and the sprites' palette."""

    def __init__(self, sim, patch, rom, **k):
        self.rom = rom
        self.hook = bytearray(patch.pages[HOOK_PAGE])
        self.b7, self.work = bytearray(PAGE), bytearray(PAGE)
        low = patch.altrom_low[1]
        self.lib = dict(patch.pages)
        self.lib[ROM_PAGE], self.lib[ROM_PAGE + 1] = patch.page, low
        self.slots, self.colour, self.at = {0: 0xFF, 1: 0xFF}, [0] * 256, 0
        hooklib.NextModel.__init__(self, sim, **k)

    def slot_to(self, s, v):
        old, at, mem = self.slots[s], s * PAGE, self.sim.memory
        if old == v:
            return
        now = bytearray(mem[at:at + PAGE])
        if old == HOOK_PAGE:
            self.hook = now
        elif old == B7_PAGE:
            self.b7 = now
        elif old == WORK_PAGE:
            self.work = now
        elif bytes(now) != bytes(self.rom[at:at + PAGE] if old == 0xFF else self.lib[old]):
            self.c['a page of the pictures or the ROM was written!'] += 1
        mem[at:at + PAGE] = self.rom[at:at + PAGE] if v == 0xFF else self.hook if v == HOOK_PAGE else self.b7 if v == B7_PAGE else self.work if v == WORK_PAGE else self.lib[v]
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


def cell_class(mem, scr, cell):
    """A cell of the play area as scenery: 1 hides a figure whole, 2 by its own dots, 0 not at all. In front is what the game keeps
    from its painter (its two protected colours of the room) and has something drawn in it: a figure XORed into it is seen there only
    as part of that drawing"""
    at = S('local.var.protect')
    if mem[hwaddr.ATTR + cell] not in (mem[at], mem[at + 1]):
        return 0
    base = (cell >> 8 & 3) << 11 | (cell & 255)
    dots = sum(bin(scr[base + 256 * k]).count('1') for k in range(8))
    return 0 if not dots else 1 if dots >= DENSE else 2


def front_dots(np, classes, scr):
    """192 x 256, true where scenery is in front of the figures; scr: the room without them"""
    out = np.zeros((192, 256), bool)
    dots = np.unpackbits(np.frombuffer(bytes(scr[:hwaddr.SCREEN_SIZE]), np.uint8)[[_byte(y) + c for y in range(192) for c in range(32)]]).reshape(192, 256)
    for cell, kind in classes.items():
        y, x = 8 * (cell >> 5), 8 * (cell & 31)
        out[y:y + 8, x:x + 8] = True if kind == 1 else dots[y:y + 8, x:x + 8] != 0
    return out


def _byte(y):
    return (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2          # not-address: a line of the screen


def lay(area, pic, x, y):
    """pic's dots that are not 0 into area (192 x 256) at x, y, cut at its edges"""
    h, w = pic.shape
    y0, y1, x0, x1 = max(0, y), min(area.shape[0], y + h), max(0, x), min(area.shape[1], x + w)
    if y0 < y1 and x0 < x1:
        p = pic[y0 - y:y1 - y, x0 - x:x1 - x]
        area[y0:y1, x0:x1][p != 0] = p[p != 0]


class Checker:
    """Original and build from one state at every patched place, over any source of states: a recording or made-up ones."""

    def __init__(self, patch, collect=0, every=4):
        from .sk import _rw_simulator
        if patch.art is None:
            raise ValueError('the patch has no pictures yet: apply() it to the snapshot first')
        rom = rom1()
        self.patch, self.rom, self.every = patch, rom, every
        self.rom_p = rom[:PAGE] + patch.page
        self.sim = _rw_simulator()(bytearray(0x10000), {}, config={'int_active': 0})       # not-address: 64K
        self.sim.memory[:BANK] = self.rom_p
        self.nx = Next(self.sim, patch, self.rom_p, fast=FAST)
        self.c, self.ex = collections.Counter(), collections.defaultdict(list)
        self.states, self.kept, self.collect, self.frame = [], collections.Counter(), collect, 0
        self.seen, self.own = spritecheck.Passes(), lookcheck.Own()
        self.figs = {(f[0], f[1], f[2]): f for f in patch.prof['figures']}
        self.clean, self.under, self.mine, self.fp = 0, bytearray(hwaddr.ATTR_SIZE), {}, 0     # the model of the second screen's colours
        self.ride = None            # the cart the game last painted: (its bottom right cell, rows)
        self.moved = {}             # {where a figure stands now: (moves, frame of the first)} since the sprites were last put
        self.stands = False         # the game has drawn a figure since it cleared the room: the room is drawn
        self.depth, self.inject = 0, None
        self.front, self.taken = {}, []             # the model of the scenery in front: {cell: class}, cells a bag has left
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

    def fail(self, k, info=()):
        self.c[k + '!'] += 1
        if len(self.ex[k]) < 5:
            self.ex[k].append((self.frame,) + tuple(info))

    def on_pc(self, pc, sim):
        banks = sim.memory.memory                   # the replay's 128K: the four 16K slots (ROM 1, banks 5, 2, 0)
        self.step(pc, list(sim.registers), self.rom + bytes(banks[1]) + bytes(banks[2]) + bytes(banks[3]))

    def sym(self, name, n=1):
        h = self.nx.hook if self.nx.slots[0] != HOOK_PAGE else self.sim.memory
        a = self.patch.syms[name]
        return int.from_bytes(bytes(h[a:a + n]), 'little')

    def patched(self, pc, R, mem, stop):
        sim, nx = self.sim, self.nx
        m, r, ops = sim.memory, sim.registers, sim.opcodes
        m[BANK:] = mem[BANK:]
        for a, _old, new in self.patch.sites:
            m[a:a + len(new)] = new
        r[:] = R
        nx.t_last = R[25]
        r[24], low, n = pc, R[12], 0
        while n < 3000000:                      # not-address: instruction budget
            p = r[24]
            if p == stop:
                self.depth = R[12] - low
                return None
            op = m[p]
            if op == 0xED and m[p + 1] == 0xB0 and p < PAGE and nx.slots[0] == HOOK_PAGE:      # the hooks' LDIR, at once
                bc, de, hl = r[2] * 256 + r[3] or 0x10000, r[4] * 256 + r[5], r[6] * 256 + r[7]     # not-address: 64K
                if (hl < de < hl + bc) or de + bc > 0x10000 or hl + bc > 0x10000:      # not-address: 64K
                    ops[op]()
                else:
                    keep = bc - 1
                    if keep:
                        m[de:de + keep] = m[hl:hl + keep]
                        r[2], r[3], r[4], r[5], r[6], r[7] = 0, 1, de + keep >> 8, de + keep & 255, hl + keep >> 8, hl + keep & 255
                        r[15] = r[15] & 0x80 | r[15] + 2 * keep & 0x7F
                        r[25] += 21 * keep
                    ops[op]()
            else:
                ops[op]()
            n += 1
            if nx.slots[0] == 0xFF:
                low = min(low, r[12])
        return 'the patched code did not come back'

    def step(self, pc, R, mem):
        nx, c = self.nx, self.c
        name = NAMES[pc]
        c[name] += 1
        if self.kept[pc] < self.collect and c[name] % 997 == 1:     # not-address: a spread of states
            self.kept[pc] += 1
            self.states.append((pc, list(R), mem))
        stop = pc + (4 if pc in (OVER, JUMP) else 3)
        was = nx.nr[7] & 3
        nx.real, nx.t_last = nx.now(), R[25]
        t0 = nx.real
        if R[26]:
            self.fail('interrupts on at a hook', (name,))
        state, stamp = self.sym('state'), self.sym('v_stamp')
        new, old = (tuple(mem[REC + k:REC + k + 5]) for k in (2, 9))
        moves = pc == FIG and new != old and not SPLASH_PICS[0] <= new[3] | new[4] << 8 < SPLASH_PICS[1]
        steps, since = self.moved.get(old, (0, self.frame)) if moves else (0, 0)
        if moves and (steps >= LAG_MOVES or self.frame - since > LAG_FRAMES):   # by the original's calls, wherever it makes them, not only where the build looks
            self.fail('a figure moves on and its sprite did not follow', (steps, 'moves', self.frame - since, 'frames', '%04X' % (mem[R[12] + 2] | mem[R[12] + 3] << 8)))
        err = self.patched(pc, R, mem, stop)
        if pc in (BLACK, OVER) or self.sym('v_stamp') != stamp:
            self.moved = {}
        elif moves:
            self.moved.pop(old, None)
            self.moved[new] = steps + 1, since
            c['most moves between two sprite pictures'] = max(c['most moves between two sprite pictures'], steps + 1)
        if moves and not nx.nr.get(0x69, 0) & 0x40 and nx.sprites():        # not-address: NextReg bit 6, the second screen
            self.fail('a figure is seen twice: on the game\'s own screen and as a sprite', (name, len(nx.sprites())))
        mo, ro = _quick(mem, R, pc, stop)
        if err:
            return self.fail(err, (name,))
        m, r = self.sim.memory, list(self.sim.registers)
        c['T original'] += ro[25] - R[25]
        c['T orig of ' + name] += ro[25] - R[25]
        c['T build'] += round(nx.now() - t0)
        c['T of ' + name] += round(nx.now() - t0)
        c['T most ' + name] = max(c['T most ' + name], round(nx.now() - t0))
        fast = pc == FIG and m[R[12]] | m[R[12] + 1] << 8 == self.patch.syms['s_gdone']
        if nx.nr[7] & 3 not in ((self.patch.syms['PLOT_SPEED'], self.patch.syms['CUT_SPEED']) if fast else (was,)):
            self.fail('speed not given back', (name, nx.nr[7]))
        if nx.slots != {0: 0xFF, 1: 0xFF}:
            self.fail('ROM not back', (name,))
        c['stack, most bytes'] = max(c['stack, most bytes'], self.depth)
        if self.depth > STACK_MAX:
            self.fail('too much stack', (name, self.depth))
        d = [(i, ro[i], r[i]) for i in CMP if ro[i] != r[i]]
        if d and d[0][0] == 15:
            c['R off %s %d' % (name, (d[0][2] - d[0][1]) % 128)] += 1
        if d:
            self.fail('registers differ', (name, d))
        if pc == FIG and not err:
            self.returned(mem, R, mo, name)
        for a, _old, new in self.patch.sites:           # the build's own bytes, the original's again
            m[a:a + len(new)] = mem[a:a + len(new)]
        a, b = bytearray(mo[BANK:]), bytearray(m[BANK:])
        lo, hi = R[12] - STACK_MAX - BANK, R[12] - BANK
        a[lo:hi] = b[lo:hi]
        if a != b:
            where = [i for i in range(len(a)) if a[i] != b[i]]
            self.fail('memory differs', (name, len(where), ['%04X' % (i + BANK) for i in where[:6]]))
        self.model(pc, R, mem, state)
        c['most cells held'] = max(c['most cells held'], (self.sym('v_mend', 2) - SLOT1) // 2)
        if self.sym('v_over'):
            self.fail('the held paints overflow their list', (name,))
        if pc in (BLACK, OVER):
            self.ride, self.stands = None, False
        elif pc == FIG:
            if state == 1 and nx.nr.get(0x69, 0):       # its colours are the last room's until the pass copies them
                self.fail('the second screen is shown before the room\'s colours are on it', (name,))
            self.stands = True
        elif pc == RECT and self.stands and mem[R[12]] | mem[R[12] + 1] << 8 == S('local.back.rect'):
            self.ride = R[6] << 8 | R[7], R[3]
        if pc in (BLACK, OVER) and nx.sprites():
            self.fail('sprites on show in a new room or at game over', (name, len(nx.sprites())))
        if pc in (LOOP, STEP) and state == 2:
            if self.every == 1 or c[name] % self.every == 1:
                self.picture(mem)
            self.painted_over(mem)
        for k, v in list(nx.c.items()):
            if v and k.endswith('!'):
                self.fail(k.rstrip('!'), (name, v))
                nx.c[k] = 0

    def returned(self, mem, R, mo, name):
        """The figure routine's return goes through the build (its speed given back): the RET the original makes, then the same state"""
        m, r, sim = self.sim.memory, self.sim.registers, self.sim
        sp, stub = R[12], self.patch.syms['s_gdone']
        if m[sp] | m[sp + 1] << 8 != stub:
            return
        caller = mem[sp] | mem[sp + 1] << 8
        keep, have = list(r), bytearray(m[BANK:])
        r[12], r[24], r[25], r[15] = sp + 2, stub, 0, r[15] & 0x80 | r[15] + 1 & 0x7F       # the RET
        want = list(r)
        want[15] = r[15]
        nx = self.nx
        nx.t_last, n = 0, 0
        while r[24] != caller and n < 2000:               # not-address: instruction budget
            self.sim.opcodes[m[r[24]]]()
            n += 1
        self.c['figure routines returned'] += 1
        d = [(i, want[i], r[i]) for i in CMP if i not in (24,) and want[i] != r[i]]
        if r[24] != caller or d:
            if d and d[0][0] == 15:
                self.c['R off return %d' % ((d[0][2] - d[0][1]) % 128)] += 1
            self.fail('registers differ', ('return', d))
        if nx.slots != {0: 0xFF, 1: 0xFF} or nx.nr[7] & 3:
            self.fail('speed or ROM not given back at the return', (name, nx.nr[7]))
        r[:] = keep
        m[BANK:] = have
        m[sp:sp + 2] = mem[sp:sp + 2]

    def model(self, pc, R, mem, state):
        """The second screen's colours from the game's own paints"""
        a, hl, e = R[0], R[6] << 8 | R[7], R[5]
        if pc == FIG and state == 1:                # the room stands: what is in front of its figures, by the original's screen
            scr = mem[hwaddr.SCREEN:hwaddr.SCREEN + hwaddr.SCREEN_SIZE]
            found = {cell: cell_class(mem, scr, cell) for cell in range(576)}          # not-address: the play area's cells
            self.front, self.taken = {k: v for k, v in found.items() if v}, []
        elif pc == BAG:
            self.taken.append(32 * a + R[3])
        if pc in (BLACK, OVER):
            self.mine, self.front, self.taken = {}, {}, []
        elif pc == FIG:
            new = tuple(mem[REC + 2:REC + 5]) + tuple(mem[REC + 5:REC + 7])
            old = tuple(mem[REC + 9:REC + 12]) + tuple(mem[REC + 12:REC + 14])
            self.fp = 1 if new != old else int(any(k[:5] == new for k in self.listed(self.nx.hook)))
        elif pc == RECT and state == 2 and mem[R[12]] | mem[R[12] + 1] << 8 == S('local.back.rect'):
            # the other painter in a cart's move (the game puts these colours back itself): D wide, C rows, up and left from HL; E
            keep = (mem[S('local.var.protect')], mem[S('local.var.protect') + 1])
            for y in range(R[3]):
                for x in range(R[4]):
                    cell = hl - 32 * y - x
                    if hwaddr.ATTR <= cell < hwaddr.PRINTER_BUFFER and mem[cell] not in keep:
                        i = cell - hwaddr.ATTR
                        if i not in self.mine or self.mine[i] != mem[cell]:
                            self.under[i] = mem[cell]
                        self.mine[i] = e
        elif pc in (PAINT, CPAINT) and state == 2:
            figure = self.fp if pc == PAINT else 0
            w, h = mem[V_W] + (1 if a else 0), (hl >> 8 & 7) + mem[V_H]
            rows = (h >> 3) + bool(h & 7)
            at = 0x5800 | (hl >> 11 & 3) << 8 | hl & 255          # not-address: the colours
            for y in range(rows):
                for x in range(w):
                    cell = at + 32 * y + x
                    if cell >= hwaddr.PRINTER_BUFFER or mem[cell] in (mem[S('local.var.protect')], mem[S('local.var.protect') + 1]):       # not-address
                        continue
                    i = cell - 0x5800                               # not-address: the colours
                    if not figure:
                        self.mine.pop(i, None)
                    else:
                        if i not in self.mine or self.mine[i] != mem[cell]:
                            self.under[i] = mem[cell]
                        self.mine[i] = e

    def painted_over(self, mem):
        """At every pass, compared or not, as the build does it: a cell the game has given another colour since is no figure's any more"""
        for i in [i for i in self.mine if self.mine[i] != mem[0x5800 + i]]:                # not-address: the colours
            del self.mine[i]

    def listed(self, hook):
        """[(address low, high, shift, picture low, high, width, lines, colour, depth, force)] of the build's list"""
        at = self.patch.syms['list']
        return [tuple(hook[at + 12 * i:at + 12 * i + 10]) for i in range(32) if hook[at + 12 * i + 5]]

    def picture(self, mem):
        """Bank 7 and the sprites against the original's screen, at a pass"""
        np, nx, c = _np(), self.nx, self.c
        c['pictures compared'] += 1
        get = get_of(mem)
        scr = self.scr = bytearray(nx.b7[:6912])        # not-address: the screen's bytes
        for cell in self.taken:                         # a bag gone: its cell as it is now
            kind = cell_class(mem, scr, cell)
            self.front.pop(cell, None)
            if kind:
                self.front[cell] = kind
        self.taken = []
        front = front_dots(np, self.front, scr)
        entries = self.listed(nx.hook)
        want = np.zeros((192, 256), np.uint16)
        names, bodies, covers = [], [], []
        for e in sorted(range(len(entries)), key=lambda i: entries[i][8]):
            al, ah, shift, pl, ph, w, h, colour, depth, force = entries[e]
            addr, at = al | ah << 8, pl | ph << 8
            pic = bits(get, at, w, h)
            xor_dots(np, scr, pic, addr, shift)
            if not force and (colour ^ colour >> 3) & 7 == 0:
                c['figures the game hides'] += 1
                continue
            block = force or colour & 7 | colour >> 3 & 8
            fig = self.figs[at, w, h]
            art = self.patch.art.boxes[figure_name(fig)]
            x, y = (al & 31) * 8 + shift, ah & 7 | al >> 2 & 0x38 | (ah & 0x18) << 3
            table = np.array([0] + [256 * j + nx.colour[16 * block + j] for j in range(1, 16)], np.uint16)
            lay(want, table[art], x - 1, y - 1)
            if x + 8 * w > 256:
                lay(want, table[art], x - 257, y + 7)
            body = np.zeros((192, 256), np.uint8)
            lay(body, pic.astype(np.uint8), x, y)
            over = np.zeros((192, 256), np.uint8)
            lay(over, art, x - 1, y - 1)
            covers.append(over != 0)
            names.append(figure_name(fig))
            bodies.append((block, body))
        c['figure dots behind scenery'] += int(((want != 0) & front).sum())
        want[front] = 0                                 # the original shows these dots only as part of the scenery
        have = np.zeros((192, 256), np.uint16)
        shown = nx.sprites()
        for x, y, place, first in shown:
            d = nx.dots(place)
            table = np.array([0] + [256 * j + nx.colour[first + j] for j in range(1, 16)], np.uint16)
            lay(have, table[d], x, y)
        c['most sprites'] = max(c['most sprites'], len(shown))
        lines = np.zeros(192 + 32, np.int32)
        for _x, y, _p, _f in shown:
            lines[max(0, y):y + 16] += 1
        c['most sprites on a line'] = max(c['most sprites on a line'], int(lines.max()))
        c['most figures'] = max(c['most figures'], len(entries))
        c['sprite dots compared'] += int((want != 0).sum())
        if len(shown) >= 128:                           # not-address: the sprites
            self.fail('no sprite left', (len(entries),))
        for label, off in (('a figure in front of the scenery', front & (have != 0)), ('a figure cut where nothing hides it', ~front & (want != 0) & (have == 0)),
                           ('the figures are not the list\'s', want != have)):
            if off.any():
                y, x = [int(v[0]) for v in np.nonzero(off)]
                self.fail(label, (int(off.sum()), 'x %d y %d' % (x, y), hex(want[y, x]), hex(have[y, x])))
                break
        self.seen.add(self.frame, names, [n for n, (_b, body) in zip(names, bodies) if (have[(body == 1) & ~front] != 0).all()])
        if c['pictures compared'] % 8 == 1:
            for k, (n, (_block, body)) in enumerate(zip(names, bodies)):
                drawn = (body == 1) & ~front          # not behind the scenery
                for later in covers[k + 1:]:
                    drawn &= ~later
                if not drawn.any():                     # wholly behind scenery, or under another figure
                    continue
                self.own.add(self.frame, n.split(':')[0], zip(*(v.tolist() for v in np.nonzero(drawn & (have >> 8 == BODY)))),
                             zip(*(v.tolist() for v in np.nonzero(drawn))))
        real = bytes(mem[hwaddr.SCREEN:hwaddr.SCREEN + 6912])          # not-address: the screen
        off = [i for i in range(6144) if scr[i] != real[i] and _line(i) < LINES]     # not-address: the dots
        if off:
            self.fail('dots of the original in neither the second screen nor the list', (len(off), ['%04X' % (hwaddr.SCREEN + i) for i in off[:4]]))
        colours = [(i, self.under[i] if i in self.mine and self.mine[i] == real[hwaddr.SCREEN_SIZE + i] else real[hwaddr.SCREEN_SIZE + i]) for i in range(hwaddr.ATTR_SIZE)]     # not-address
        off = [(i, v, scr[6144 + i]) for i, v in colours if scr[6144 + i] != v]        # not-address: the colours
        if off:
            self.fail('colours of the second screen are wrong', (len(off), off[:3]))
        self.under_the_ride(mem, scr)
        c['visible cells checked'] += 576                                          # not-address: the play area's cells
        c['visible cells with a figure'] += sum(1 for i in self.mine if scr[hwaddr.SCREEN_SIZE + i] == self.mine[i] != self.under[i])      # not-address
        c['visible cells with a figure, original'] += len(self.mine)
        quarter = self.sym('v_quarter')
        for s in (2 * quarter, 2 * quarter + 1):
            at = 0x1000 + 256 * s + 0x40                # not-address: the panel's rows
            if scr[at:at + 192] != real[at:at + 192]:
                self.fail('the panel is not refreshed', (quarter,))

    def under_the_ride(self, mem, scr):
        """Apart from the model above, by the game's own store of the colours under its cart (the game puts them back when the cart
        moves on): the cart's colour may not lie on the second screen where the store holds another one. A painter the build and the
        model both left out fails here"""
        if self.ride is None:
            return
        at, rows = self.ride
        at_store = S('local.under.load') + 1              # the operand of the game's LD DE: its store
        store, colour = mem[at_store] | mem[at_store + 1] << 8, mem[S('local.var.cart.colour')]
        for y in range(rows):
            for x in range(3):
                cell, was = at - 32 * y - x, mem[store + 3 * y + x]
                if not hwaddr.ATTR <= cell < hwaddr.PRINTER_BUFFER or was in (colour, 0x0E):      # not-address: the store's "leave"
                    continue
                self.c['cells under a cart, by the game\'s store'] += 1
                if mem[cell] == colour == scr[hwaddr.SCREEN_SIZE + cell - hwaddr.ATTR]:
                    self.fail('the ride\'s colour lies on the scenery of the second screen', ('%04X' % cell, was, colour))

    def result(self):
        self.c['frames'] = self.frame
        return self.c, dict(self.ex)


def _line(i):
    return (i >> 11) * 64 + (i >> 5 & 7) * 8 + (i >> 8 & 7)


def _quick(mem, R, start, stop):
    """Plain Z80 code on SkoolKit's compiled simulator -> (memory, registers)"""
    from skoolkit import CSimulator
    s = CSimulator(bytearray(mem))
    for i in range(len(R)):
        s.registers[i] = R[i]
    s.run(start, stop)
    return s.memory, list(s.registers)


_ROM = []


def get_of(mem):
    if not _ROM:
        _ROM.append(rom1())
    return lambda a: _ROM[0][a] if a < ROM_BYTES else mem[a]


def verify(patch, rzx_path, stop=None, collect=0, progress=None, every=4):
    """Replay the original -> (Counter, examples[, states]); failures end in '!'."""
    from . import rzx as RZ
    chk = Checker(patch, collect, every=every)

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
    """Made-up states: a screen of the game's own size, the record set by hand, the figure XORed as the game would."""

    def __init__(self, chk, inject=None):
        self.chk = chk
        self.mem = bytearray(chk.rom) + bytearray(chk.patch.ram)
        self.mem[hwaddr.SCREEN:hwaddr.SCREEN + 6144] = bytes((i * 7 + (i >> 5)) & 0x11 for i in range(6144))          # not-address: made-up test bytes
        self.mem[hwaddr.ATTR:hwaddr.PRINTER_BUFFER] = bytes(0x45 if i < 576 else 0x07 for i in range(768))          # not-address: made-up test bytes
        self.mem[S('local.var.protect'):S('local.var.protect') + 2] = bytes((0x78, 0x79))          # not-address: made-up colour bytes

    def regs(self, a=0, c=0, de=0, hl=0):
        R = [0x55] * 13 + [0] + [0x55] * 12 + [1, 1, 0]                     # not-address: registers that would show a change
        R += [0] * (29 - len(R))
        R[0], R[3], R[4], R[5], R[6], R[7] = a, c, de >> 8, de & 255, hl >> 8, hl & 255
        R[8], R[9], R[10], R[11] = REC >> 8, REC & 255, hwaddr.SYSVARS >> 8, 0x3A       # not-address: IX and IY
        R[12], R[25], R[26] = hwaddr.PRINTER_BUFFER + 240, 0, 0             # not-address: a stack
        return R

    def step(self, pc, back=0, **k):
        R = self.regs(**k)
        sp = R[12]
        if pc in (FIG, RECT):
            self.mem[sp:sp + 2] = back.to_bytes(2, 'little')
        self.chk.step(pc, R, bytes(self.mem))
        after = _quick(bytes(self.mem), R, pc, pc + (4 if pc in (OVER, JUMP) else 3))[0]       # what the original's routine does here
        keep = R[12] - STACK_MAX
        if pc != SPLASH:                                # the splash is XORed on and off again
            self.mem[hwaddr.SCREEN:keep] = bytes(after[hwaddr.SCREEN:keep])

    def xor(self, key):
        np = _np()
        addr, shift, at, w, h = key
        scr = bytearray(self.mem[0x4000:0x5B00])                            # not-address: the screen
        xor_dots(np, scr, bits(get_of(self.mem), at, w, h), addr, shift)
        self.mem[0x4000:0x5B00] = scr                                       # not-address: the screen

    def figure(self, new, old=None, colour=0x46, back=0x0000):
        """A figure call that takes `old` off and puts `new` on (old None: the same as new: a paint only)"""
        old = old or new
        for off, k in ((2, new), (9, old)):
            addr, shift, at, w, h = k
            self.mem[REC + off:REC + off + 5] = addr.to_bytes(2, 'little') + bytes([shift]) + at.to_bytes(2, 'little')
        self.mem[REC], self.mem[V_W], self.mem[V_H] = colour, new[3], new[4]
        self.step(FIG, back=back)
        if old != new:
            self.xor(old)
            self.xor(new)
        e = colour if colour != 0x63 else 0x46                              # not-address: a colour byte
        self.step(PAINT, hl=new[0], de=e, a=new[1])

    def loop(self):
        self.step(LOOP)

    def fall(self):
        self.step(STEP)

    def jump(self):
        self.step(JUMP)


def cell_addr(x, y):
    return 0x4000 | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | x >> 3      # not-address: the screen


def cell_colour(col, row):
    return hwaddr.ATTR + 32 * row + col


def depth_cases(chk, figures, key):
    """Figures through scenery of the protected colours: a wall of stuff, lines, an empty cell and a plain one beside it, at every
    shift, row by row, at the play area's edges; the same x at another line; a bag in front of one, then taken"""
    bag = (15, 12)

    def room():
        s = Scene(chk)
        s.step(BLACK)
        keep = s.mem[S('local.var.protect')]

        def stuff(col, row, byte, colour=None):
            s.mem[cell_colour(col, row)] = keep if colour is None else colour
            for k in range(8):
                s.mem[cell_addr(8 * col, 8 * row) + 256 * k] = byte(k)
        for row in range(0, 18):                            # not-address: made-up scenery
            stuff(10, row, lambda k: 0x55)                  # not-address: a waterfall's share of dots
            stuff(11, row, lambda k: 0xAA)                  # not-address
            stuff(14, row, lambda k: 0x01)                  # not-address: a line
            stuff(17, row, lambda k: 0)                     # not-address: protected and empty
            stuff(0, row, lambda k: 0x55)                   # not-address
            stuff(31, row, lambda k: 0x0F)                  # not-address
            stuff(20, row, lambda k: 0x55, 0x45)            # not-address: dots, but no protected colour
        stuff(bag[0], bag[1], lambda k: 0x5A)               # not-address: a bag
        return s
    kinds = ('moving line', 'turning post', 'player', 'whale', 'rider cart', 'big wheel')
    picks = [next((f for f in figures if f[5].startswith(k)), None) for k in kinds]
    picks += [next(f for f in figures if f[1] == 2 and f[2] == 16)]
    for n, fig in enumerate(f for f in picks if f):
        w, h = fig[1], fig[2]
        wide = 8 * w
        y = (13 * n) % (LINES - h)
        stops = [x for x in range(60, 150, 5 if n else 1)] + [0, 1, 7, 256 - wide - 1, 256 - wide, 112 - wide // 2]     # not-address
        s = room()
        last = key(fig, 40, y)
        s.xor(last)
        ys = [(y + i % 9) % (LINES - h + 1) for i in range(len(stops))]
        moves = [(max(0, min(x, 256 - wide)), ys[i]) for i, x in enumerate(stops)]
        moves += [(80, y), (80, min(y + 3, LINES - h)), (80, y)]     # the same x, another line, and back
        for x, at_y in moves:
            at = key(fig, x, at_y)
            if at == last:
                continue
            s.figure(at, last, colour=0x46)                 # not-address: a colour byte
            s.loop()
            last = at
        s.figure(last, colour=0x45)                         # not-address: painted where it stands: the sprites as they are
        s.loop()
    ball = [f for f in figures if f[1] == 2 and f[2] == 16][0]
    s = room()
    at = key(ball, 8 * bag[0] - 4, 8 * bag[1] - 6)
    s.xor(at)
    s.figure(at, colour=0x46)                               # not-address
    s.loop()
    s.step(BAG, a=bag[1], c=bag[0], de=cell_addr(8 * bag[0], 8 * bag[1]) - 256)
    s.figure(key(ball, 8 * bag[0] - 3, 8 * bag[1] - 6), at, colour=0x46)       # not-address
    s.loop()
    s.step(BLACK)
    s.loop()


def unit_tests(patch, states=(), enough=None):
    """Every picture at every shift, at the edges and the rows' seams, moved and taken off; hidden colours; carts, bags, splashes, the
    flash, game over, a new room. enough: stop at so many failures (a broken build)."""
    chk = Checker(patch, every=1)

    def full():
        return enough and sum(v for k, v in chk.c.items() if k.endswith('!')) >= enough

    def key(fig, x, y):
        at, w, h = fig[:3]
        return (cell_addr(x, y), x & 7, at, w, h)
    figures = patch.prof['figures']
    try:
        s = Scene(chk)
        s.step(BLACK)
        for n, fig in enumerate(figures):
            w, h = fig[1], fig[2]
            x = (n * 37 + 3) % max(1, 256 - 8 * w - 8)
            y = (n * 29) % (144 - h)
            a, b = key(fig, x, y), key(fig, x + 3, y + 1)
            s.xor(a)                                    # it stands in the room as drawn
            s.figure(b, a, colour=1 + n % 7 | 0x40, back=0xAA89)               # not-address: a colour byte, a return
            s.loop()
            c2 = key(fig, max(0, x - 1), y)
            s.figure(c2, b, colour=1 + n % 7 | 0x40)
            s.loop()
            s.figure(c2, colour=0x63, back=S('local.back.player'))                             # not-address: the player's colour
            s.loop()
            s.step(BLACK)                               # the next case in a new room
            s = Scene(chk)
            s.step(BLACK)
            if full():
                break
        depth_cases(chk, figures, key)
        for first in (Scene.loop, Scene.fall):              # a jump in a room that stands; a fall into a new one, never at the main loop
            s = Scene(chk)
            s.step(BLACK)
            last = [key(f, 40 + 60 * i, 20) for i, f in enumerate(figures[:3])]
            for k in last:
                s.xor(k)
            if first is Scene.loop:
                s.figure(last[0])
                s.loop()
            for n in range(1, 10):                          # more than LAG_MOVES
                for i, f in enumerate(figures[:3]):
                    k = key(f, 40 + 60 * i + n, 20 + 8 * n)
                    s.figure(k, last[i], colour=0x42 + i)               # not-address: a colour byte
                    last[i] = k
                s.fall()
            s.loop()
        s = Scene(chk)                                      # the rides' step, a jump begun with no pass between, more moves
        s.step(BLACK)
        k = key(figures[0], 40, 20)
        s.xor(k)
        s.figure(k)
        s.loop()
        for n in range(1, 9):                               # more than LAG_MOVES, a jump's loop begun halfway
            new = key(figures[0], 40 + n, 20 + 8 * n)
            s.figure(new, k)
            k = new
            if n == 4:
                s.jump()
        s.loop()
        s = Scene(chk)                                      # a new room flashes before its first pass: no sprite on the game's screen
        s.step(BLACK)
        k = key(figures[0], 40, 20)
        s.xor(k)
        for n, f in enumerate(figures[1:3]):
            s.xor(key(f, 90 + 40 * n, 20))
        s.figure(k)
        s.figure(key(figures[0], 41, 28), k)
        s.step(FLASH_A)
        s.step(FLASH_B)
        s.figure(key(figures[0], 42, 36), key(figures[0], 41, 28))
        s.loop()
        s.step(BLACK)
        ride = [f for f in figures if f[5] == 'rider cart'][0]
        ball = [f for f in figures if f[1] == 2 and f[2] == 16][0]
        walker = [f for f in figures if f[5] == 'player'][0]
        a = key(walker, 100, 56)
        s.figure(a, key(walker, 90, 56), colour=0x63, back=S('local.back.player'))             # not-address
        last = key(ball, 0, 0)
        for y, x in ((0, 0), (0, 241), (56, 244), (128, 240), (30, 8)):
            b = key(ball, x, y)
            s.figure(b, last, colour=0x45)
            s.loop()
            last = b
        for colour in (0x00, 0x12, 0x2D):               # not-address: ink and paper alike: hidden
            b = key(ball, 40 + colour, 40)
            s.figure(b, last, colour=colour)
            s.loop()
            last = b
        pig = key(ball, 60, 80)
        s.figure(pig, last, colour=0x63, back=S('local.back.pig.a'))                          # not-address
        s.loop()
        fx = (cell_addr(120, 64), 3, SPLASH_PICS[0], 2, 16)
        s.figure(fx, pig, colour=0x47)
        s.figure(fx)
        s.loop()
        cart = (cell_addr(64, 96), 0, ride[0], ride[1], ride[2])
        for _turn in range(2):                          # put up, then got into
            s.mem[V_W], s.mem[V_H] = cart[3], cart[4]
            s.step(CART, hl=cart[0], de=cart[2], a=cart[1])
            s.step(CPAINT, hl=cart[0], de=0x46, a=cart[1])                     # not-address
            s.loop()
        s.figure(last, pig, colour=0x46)
        s.loop()
        def rect(col, row, wide, rows, colour):          # the rectangle painter: held colours, what stood there before them
            at = hwaddr.ATTR + 32 * (row + rows - 1) + col + wide - 1
            was = bytes(s.mem[hwaddr.ATTR:hwaddr.PRINTER_BUFFER])
            s.mem[S('local.var.cart.colour')] = colour                   # and the game's store of what stands there
            store = int.from_bytes(s.mem[S('local.under.load') + 1:S('local.under.load') + 3], 'little')
            for y in range(rows):
                for x in range(3):
                    s.mem[store + 3 * y + x] = s.mem[max(hwaddr.ATTR, at - 32 * y - x)]
            s.step(RECT, back=S('local.back.rect'), hl=at, de=wide << 8 | colour, c=rows)
            keep = (s.mem[S('local.var.protect')], s.mem[S('local.var.protect') + 1])
            for y in range(rows):
                for x in range(wide):
                    if s.mem[at - 32 * y - x] not in keep:
                        s.mem[at - 32 * y - x] = colour
            s.loop()
            return was
        s.mem[cell_colour(12, 7)] = s.mem[S('local.var.protect')]     # a cell the painter leaves
        was = rect(10, 6, 3, 2, 0x42)                                  # not-address: a made-up colour byte
        rect(10, 6, 3, 2, 0x42)                                        # not-address: painted again before the game puts them back
        rect(11, 7, 3, 2, 0x43)                                        # not-address: over them, another colour
        s.mem[hwaddr.ATTR:hwaddr.PRINTER_BUFFER] = was                 # the game puts the colours back itself
        s.loop()
        rect(31, 0, 1, 1, 0x42)                                        # not-address: the last column, the first row
        was = bytes(s.mem[hwaddr.ATTR:hwaddr.PRINTER_BUFFER])          # every cell of the play area held at once
        for row in range(0, LINES // 8, 3):
            for col in range(0, 32, 8):                                # not-address: the screen's columns
                rect(col, row, 8, 3, 0x42)                             # not-address: a made-up colour byte
        s.mem[hwaddr.ATTR:hwaddr.PRINTER_BUFFER] = was
        s.loop()
        for row, col in ((3, 4), (10, 30), (17, 0)):
            s.step(BAG, a=row, c=col, de=walker[0] + 4)
            s.loop()
        for _q in range(4):
            for line in range(8):
                s.mem[0x5040 + 256 * line:0x5100 + 256 * line] = bytes((i + _q + line) & 255 for i in range(192))     # not-address: the panel
            s.loop()
        s.step(FLASH_A, de=0x4500, hl=0x0005)                                  # not-address: made-up colour pair
        flashed = bytearray(s.mem[hwaddr.ATTR:hwaddr.PRINTER_BUFFER])
        s.mem[hwaddr.ATTR:hwaddr.PRINTER_BUFFER] = bytes(0x45 if v == 0 else v for v in flashed)    # not-address: the swapped colours
        s.step(FLASH_B, de=0x4500)          # not-address: made-up colour pair
        s.loop()
        s.step(SPLASH, a=0, de=walker[0], hl=hwaddr.SCREEN)                           # not-address
        if chk.nx.nr.get(0x69, 0):
            chk.fail('the death splash is not shown on the game\'s own screen')
        s.loop()
        s.step(OVER)
        s.step(BLACK)
        s.loop()
    except (IndexError, ValueError, KeyError) as e:
        chk.fail('the case could not run', (repr(e),))
    if not chk.c['sprite dots compared']:
        chk.fail('no picture was compared')
    if chk.seen.without:
        chk.fail('a figure without its sprite', (chk.seen.first,))
    UNIT_EX.clear()
    UNIT_EX.update(chk.ex)
    u = collections.Counter({k[:-1] + ' FAIL!': v for k, v in chk.c.items() if k.endswith('!')})
    u['unit cases'] = sum(chk.c[k] for k in set(NAMES.values()))
    u['most sprites'] = chk.c['most sprites']
    return u


def _negatives():
    y = {k: int(v, 16) for k, v in load_profile()['hooks']['syms'].items()}
    nop3 = b'\0\0\0'
    stay = b'\x3a' + y['v_n'].to_bytes(2, 'little') + b'\x32' + y['v_was'].to_bytes(2, 'little') + b'\xc9'
    return (('sprites of before stay', dict(poke={'neg_off': stay})),
            ('a figure the game hides is shown', dict(poke={'neg_hide': b'\0'})),
            ('a figure\'s paint treated as standing', dict(poke={'neg_fp': b'\xaf'})),
            ('the rectangle painter\'s cells are not held', dict(poke={'neg_rect': b'\0'})),
            ('the colours are not copied', dict(poke={'neg_sync': b'\1'})),
            ('the colour under a figure is not restored', dict(poke={'neg_under': b'\0'})),
            ('a taken bag stays on the second screen', dict(poke={'neg_bag': nop3})),
            ('a cart does not change its sprite', dict(poke={'neg_cart': nop3})),
            ('sprites stay in a new room', dict(poke={'neg_clear': nop3})),
            ('nothing follows at a pass', dict(poke={'neg_loop': nop3})),
            ('a new room is shown in the last one\'s colours', dict(poke={'neg_early': b'\x40'})),
            ('nothing follows in a jump or a fall', dict(poke={'neg_step': nop3})),
            ('sprites beside the game\'s own figures', dict(poke={'neg_open': b'\0'})),
            ('the steps of a jump or a fall are not hooked', dict(unhook=(STEP,))),
            ('nothing follows where a jump\'s loop begins', dict(poke={'neg_jump': nop3})),
            ('the start of a jump\'s loop is not hooked', dict(unhook=(JUMP,))),
            ('a flash puts sprites on the game\'s own screen', dict(poke={'neg_flush': b'\0'})),
            ('the panel is not copied', dict(poke={'neg_panel': b'\0\0'})),
            ('sprites a line too high', dict(poke={'neg_y': b'\xc6\x17'})),
            ('a figure is left in front of the waterfall', dict(poke={'neg_front': b'\x18'})),
            ('a figure is cut by scenery the game paints over', dict(poke={'neg_colour': b'\x18'})),
            ('a figure is cut whole by lines it shows through', dict(poke={'neg_dense': b'\x01'})),
            ('the pier\'s planks hide only by their own dots', dict(poke={'neg_dense': b'\xff'})),
            ('a cut copy of another place is used', dict(poke={'neg_cache': b'\x18\x06'})),
            ('the held paints overflow their list', dict(poke={'neg_marks': (SLOT1 + 8).to_bytes(2, 'little')})),
            ('IX is lost in a hook', dict(poke={('exit', 9): b'\xc1\x00'})),
            ('the rectangle painter is not hooked', dict(unhook=(RECT,))),
            ('figure calls have no sprite', dict(unhook=(FIG,))))


def applied(patch, z80):
    from . import z80tonex as zt
    patch.apply(zt.Z80Snapshot(z80))
    return patch


def negative_patches(z80):
    return [(n, applied(Patch(**k), z80)) for n, k in _negatives()]


# ---- auto ------------------------------------------------------------------------------------------------------------------

VIS_METHOD = 'colour cells of the play area at every compared pass: the second screen against the cells the figures\' paints colour'


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : %s (a second screen without the figures; every figure as ready-made sprites)' % GAME)
    ok, patch = build(z80, out, name, say)
    say('Pictures  : %d in %d patterns' % (len(patch.art.at), len(patch.art.patterns)))
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        json.dump({'default': name + '_sprites.nex', 'plain': name + '.nex'}, f, indent=1)
    quick = getattr(a, 'quick', None)
    for i, r in enumerate(list(a.rzx or [])):
        c, ex, states = verify(patch, r, stop=quick, collect=2)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['pictures compared'] or not c['figure calls']:
            fails['nothing checked'] = 1
        text = spritecheck.report(runchecks.RUN, verify.last.seen, declared='')
        if verify.last.seen.without or not verify.last.seen.figures:
            fails['figures without a sprite'] = verify.last.seen.without
        looks = lookcheck.own(runchecks.RUN, verify.last.own)
        if verify.last.own.wrong or not verify.last.own.figures:
            fails['a figure is not drawn as the original draws it'] = 1
        u = unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('!')})
        say('Unit      : %d cases, every picture -> %s' % (u['unit cases'], 'PASS' if not any(k.endswith('!') for k in u) else 'FAIL %s' % dict(u)))
        say('Verify    : %s  %d frames; %s; %d pictures compared, %d sprite dots; most figures %d, sprites %d, on a line %d; %s -> %s' % (
            os.path.basename(str(r)), c['frames'], ', '.join('%d %s' % (c[k], k) for k in dict.fromkeys(NAMES.values())), c['pictures compared'],
            c['sprite dots compared'], c['most figures'], c['most sprites'], c['most sprites on a line'], text, 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        say('            T of the hooks as 3.5 MHz T: %s; stack %d bytes' % (
            ', '.join('%s at most %d' % (k, c['T most ' + k]) for k in dict.fromkeys(NAMES.values()) if c[k]), c['stack, most bytes']))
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
            vis = [c['visible cells ' + k] for k in ('checked', 'with a figure', 'with a figure, original')]
            ok = visiblecheck.report(runchecks.RUN, VIS_METHOD, *vis).get('status') != 'fail' and ok
            say('Visible   : colour cells %d; with a figure\'s colour %d; original %d' % tuple(vis))
        ok = ok and not fails
    if not a.rzx:
        say('Verify    : no recording: build only (a rebuild; the verify recipe replays the recording)')
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
