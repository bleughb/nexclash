"""Dragonia (Astros Productions 1988, 128K): hero and companion as hardware sprites over the bare scenery.
asm/dragonia_hooks.asm, facts games/dragonia.md, addresses docs/sites/dragonia.json.

The game has one drawer (0xBE05: background saved, mask and graphic combined, 3 x 40 bytes) and one restore. The build keeps
both; only the drawer's store is a NOP for a picture the build holds (the hook writes the byte), and the hooks show or hide
the sprites. Pictures are made at start-up from the player's own copy (startpics.Recipe); the PC makes the same for the
build's check."""
import collections
import hashlib
import json
import os

from . import figoutline, hooklib, lookcheck, runchecks, scenerypaint, sitetable, spritecheck, startpics, tailplace, visiblecheck

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAME = 'Dragonia (Astros Productions, 128K)'
RECORD = 'dragonia'
T = sitetable.load('dragonia')


def at_(n):
    return T.site(n)

BANK, PAGE = 0x4000, 0x2000                     # not-address: a 128K bank, a Next page
SCREEN = 0x4000                                 # not-address: the screen
PG_HOOK, PG_PAT = 40, 42                        # not-address: Next pages of the worker and of the patterns (10 pictures a page)
CODE_ORG, GAME_P3 = 0x6000, 11                  # not-address: slot 3, the game's own page there
ROM_PAGE = 24                                   # not-address: the Next pages with the 128K's ROM 1 and ROM 0
PICS, PICLEN = 48, 768                          # not-address: pictures, pattern bytes of one
FIRST, STEP = 0xC000, 240                       # not-address: the pictures in bank 0
FALL = 0xCFEB                                   # not-address: the collapse's three, bank 7
PICTURES = [FIRST + STEP * n for n in range(45)] + [FALL + STEP * n for n in range(3)]
KINDS = ('hero', 'mummy', 'guard', 'genie', 'snake', 'jackal', 'monk')
RANGES = (16, 11, 6, 3, 3, 3, 3)
KIND_OF = [k for k, n in enumerate(RANGES) for _ in range(n)] + [0, 0, 0]
BLACK, WHITE = 0x00, 0xB6                       # RGB332: the game's own black, dark white
BODY, INSIDE, OUTLINE = 1, 2, 3                 # palette entries of a kind
LINE_PIC, LINES = 64, 40                        # not-address: the figures' first screen line, their lines
DRAW_END, RST_END = 0xBE67, 0xBEA8              # not-address: the RET of the drawer and of the restore
# the hooks take about 4,290 T a pass (restore + draw, measured); the game waits 256 rounds of 26 T before it draws:
DELAY = 91                                      # not-address: the rounds left, (256 - 91) * 26 = 4,290 T given back
DRAW, STORE, RST = (at_(n) for n in ('local.drawer.entry', 'local.drawer.store', 'local.restore.entry'))
HIDES = [at_(n) for n in ('local.scroll.entry', 'local.window.entry', 'local.marker.entry')]
PIC_AT, MAP_AT, SLOT_AT, COL_AT, MODE_AT, BANKM = (at_('local.var.' + n) for n in ('picture', 'map', 'slot', 'column', 'mode', 'bankm'))
TILE_AT = at_('local.tile.column')
WORDS = (3, 13)                                 # not-address: the word window's and the choice marker's columns


def written(pc, mem):
    """The screen columns the redraw at hide site `pc` writes, first and last"""
    if pc != HIDES[0]:
        return WORDS
    return mem[TILE_AT] + 1, mem[TILE_AT] + 6      # not-address: a tile is six columns wide


def under(col, cols):
    """Does a figure at byte column `col` (three wide) stand under columns first..last?"""
    return col + 2 >= cols[0] and col <= cols[1]
DEPTH = 0x07E0                                  # not-address: the depth bytes in the scene map
HOME = at_('local.scratch.area')
CMP = hooklib.CMP_R             # all but T, MEMPTR; R too


def _np():
    import numpy
    return numpy


def load_profile():
    with open(os.path.join(HERE, 'docs', 'profiles', 'dragonia.json'), encoding='utf-8') as f:
        return json.load(f)


def is_dragonia(snap):
    return T.accepts(snap)


def place(a):
    """A picture's (bank, offset). By the picture, not by a range of addresses: bank 0's pictures 17-19 stand at addresses
    inside the collapse's three of bank 7."""
    return (7 if a in PICTURES[45:] else 0, a - FIRST)


def dots(data, outline=True, paint=None):
    """240 bytes of a picture -> the sprite's box of 48 x 32 palette entries: the picture 2 right, 1 down.
    paint: {(line, byte): eight values} of this picture (painting; 0 = the default; only dots the sprite holds)"""
    np = _np()
    g = np.zeros((48, 32), bool)                # not-address: the box
    f = np.zeros_like(g)
    bits = np.unpackbits(np.frombuffer(bytes(data), np.uint8).reshape(2, LINES, 3), axis=2).astype(bool)
    g[1:41, 2:26], f[1:41, 2:26] = bits[0], ~bits[1]
    out = np.zeros_like(g)
    todo = [(y, x) for y in range(48) for x in range(32) if (y in (0, 47) or x in (0, 31)) and not g[y, x]]
    for y, x in todo:
        out[y, x] = True
    while todo:                                 # the dots with no ink that hang together with the box's edge
        y, x = todo.pop()
        for v, u in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
            if 0 <= v < 48 and 0 <= u < 32 and not out[v, u] and not g[v, u]:
                out[v, u] = True
                todo.append((v, u))
    a = np.zeros((48, 32), np.uint8)
    a[f & ~out] = INSIDE
    a[f & out] = OUTLINE if outline else 0
    a[g] = BODY
    for (line, byte), values in (paint or {}).items():
        for i, v in enumerate(values):
            if v and a[1 + line, 2 + 8 * byte + i]:
                a[1 + line, 2 + 8 * byte + i] = v
    return a


def look_pictures(snapshot):
    """For the look check: every picture as the game holds it -> [(name, ink, body, line, mask)], sets of pixels: the ink is the line's
    dots; the game's own mask is wider than the ink by one or two dots, corners too (dark white here)."""
    from skoolkit.snapshot import Snapshot
    snap, out = Snapshot.get(snapshot), []
    pick = lambda m: frozenset((int(x), int(y)) for y, x in zip(*m.nonzero()))       # noqa: E731
    for n, a in enumerate(PICTURES):
        bank, off = place(a)
        box = dots(bytes(snap.ram(bank)[0x8000 + off:0x8000 + off + STEP]))          # not-address: the bank at 0xC000 of a 48K view
        ink = pick(box == BODY)
        out.append(('%s:%d' % (KINDS[KIND_OF[n]], n), ink, pick((box == BODY) | (box == INSIDE)), ink, pick(box != 0)))
    return out


def patterns(box):
    """48 x 32 entries -> six 4-bit patterns"""
    np = _np()
    out = b''
    for y in (0, 16, 32):
        for x in (0, 16):
            p = box[y:y + 16, x:x + 16]
            out += (p[:, 0::2] << 4 | p[:, 1::2]).astype(np.uint8).tobytes()
    return out


def dest(n):
    """A picture's patterns: (bank, offset)"""
    page, at = PG_PAT + n // 10, n % 10 * PICLEN        # not-address: pictures a page
    return page // 2, page % 2 * PAGE + at


def recipe(outline=True, cmap=None):
    r = startpics.Recipe()
    for n, a in enumerate(PICTURES):
        bank, off = place(a)
        at = (lambda k: (bank, off + k)) if bank else (lambda k: a + k)

        def steps(r, at=at, n=n):
            r.size(32, 48)                      # not-address: the box
            r.read(4, at(120), 3, LINES, x=2, y=1, invert=True)
            r.read(1, at(0), 3, LINES, x=2, y=1)
            r.flood(9, 0, 8)
            r.map({0: 0, 8: 0, 1: BODY, 5: BODY, 4: INSIDE, 12: OUTLINE if outline else 0})
            rows = [(2 + 8 * b, 1 + y, v) for (pic, y, b), v in sorted((cmap or {}).items()) if pic == n and any(v)]
            if rows:
                r.paint(rows)
            r.dest(*dest(n))
            r.cut([(x, y) for y in (0, 16, 32) for x in (0, 16)])
        steps(r)
    return r


class Patch:
    name = 'Dragonia figures -> hardware sprites (pictures made at start-up; the screen keeps the bare scenery)'
    uses_printer_buffer = False
    keep_printer_buffer = True
    hook_page_data = b''
    tail_addr = None
    setup_call = 0xD000                         # not-address: the stub bank's setup

    def __init__(self, prof=None, poke=None, outline=True, cmap=None):
        """poke: {label: bytes} for a broken build (negative controls)"""
        self.prof, self.poke, self.outline = prof or load_profile(), dict(poke or {}), outline
        self.cmap = dict(cmap or {})      # painting: {(picture number, line, byte): eight values}
        h = self.prof['hooks']
        self.syms = y = {k: int(v, 16) for k, v in h['syms'].items()}
        res, code, setup = (bytearray.fromhex(h[k]) for k in ('res', 'code', 'setup'))
        for k, v in self.poke.items():
            label, off = k if isinstance(k, tuple) else (k, 0)
            at = y[label] + off
            for buf, org in ((res, HOME), (code, CODE_ORG), (setup, y['SETUP_ORG'])):
                if org <= at < org + len(buf):
                    buf[at - org:at - org + len(v)] = v
        setup[y['colours'] - y['SETUP_ORG']:y['colours'] - y['SETUP_ORG'] + 21] = bytes((BLACK, WHITE, WHITE)) * len(KINDS)
        code[y['v_pics'] - CODE_ORG:y['v_pics'] - CODE_ORG + 2 * PICS] = b''.join(a.to_bytes(2, 'little') for a in PICTURES)
        code[y['v_kind'] - CODE_ORG:y['v_kind'] - CODE_ORG + PICS] = bytes(16 * k for k in KIND_OF)
        self.res, self.code, self.stub_extra = bytes(res), bytes(code), bytes(setup)
        jp = lambda a: b'\xc3' + a.to_bytes(2, 'little')         # noqa: E731
        call = lambda a: b'\xcd' + a.to_bytes(2, 'little')       # noqa: E731
        new = [(DRAW, jp(y['r_drw'])), (RST, jp(y['r_rst']))] + [(a, call(y[e])) for a, e in zip(HIDES, ('r_scr', 'r_win', 'r_mrk'))]
        old = {at_(n): T.expected(n) for n in ('local.drawer.entry', 'local.restore.entry', 'local.scroll.entry',
                                                   'local.window.entry', 'local.marker.entry')}
        self.sites = [(a, old[a], b) for a, b in new] + [(HOME, bytes(len(self.res)), self.res)]
        wait = at_('local.delay.count')
        self.sites.append((wait, T.expected('local.delay.count'), b'\x21' + DELAY.to_bytes(2, 'little')))
        self.start_pictures = recipe(outline, self.cmap)
        self.extra_banks, self.boxes, self.ram = {}, [], None
        # the game calls ROM routines where NextZXOS's 48K ROM differs from the 128K's ROM 1: the build brings the 128K's own
        tailplace.bring_rom128(self, ROM_PAGE)

    def apply(self, snap):
        if not snap.is128:
            raise ValueError('Dragonia patch expects the 128K snapshot')
        banks = {b: bytearray(snap.banks[b]) for b in snap.banks}
        at = lambda a: (banks[5 if a < 0x8000 else 2], a & 0x3FFF)       # noqa: E731  # not-address: banks of slots 1 and 2
        for a, old, new in self.sites:
            mem, off = at(a)
            if bytes(mem[off:off + len(old)]) != bytes(old):
                raise ValueError('not the Dragonia dump: unexpected bytes at %04X' % a)
            mem[off:off + len(new)] = new
        self.ram = {b: bytes(v) for b, v in snap.banks.items()}
        # the snapshot's hero stands baked into the screen: the drawer's own save goes back, the setup shows the sprite
        buf = banks[2][0xBF0E - 0x8000:0xBF0E - 0x8000 + 120]          # not-address: the hero's save buffer
        col = banks[2][COL_AT - 0x8000]                                 # not-address: bank 2's place
        if banks[2][SLOT_AT - 0x8000] == 0x0E:                          # not-address: the hero was drawn last
            for line in range(LINES):
                y = LINE_PIC + line
                o = ((y & 0xC0) << 5) + ((y & 7) << 8) + ((y & 0x38) << 2) + col     # not-address: the screen's lines
                banks[5][o:o + 3] = buf[3 * line:3 * line + 3]
        for b, v in banks.items():
            snap.banks[b] = bytes(v)
        pats = {}
        self.boxes = []
        for n, a in enumerate(PICTURES):
            bank, off = place(a)
            data = snap.banks[bank][off:off + STEP]
            box = dots(data, self.outline, {(y, b): v for (pic, y, b), v in self.cmap.items() if pic == n})
            self.boxes.append(box)
            b, o = dest(n)
            pats.setdefault(b, bytearray(BANK))[o:o + PICLEN] = patterns(box)
        self.extra_banks = {PG_HOOK // 2: self.code.ljust(BANK, b'\0'), ROM_PAGE // 2: self.page + self.altrom_low[1]}
        self.extra_banks.update({b: bytes(v) for b, v in pats.items()})

    def plant_wrong_bank(self):
        """Negative control: pictures 17-19 made from bank 7 at their addresses, patterns and wanted boxes alike"""
        for n in (17, 18, 19):
            off = PICTURES[n] - FIRST
            self.boxes[n] = dots(self.ram[7][off:off + STEP], self.outline)
            b, o = dest(n)
            have = bytearray(self.extra_banks[b])
            have[o:o + PICLEN] = patterns(self.boxes[n])
            self.extra_banks[b] = bytes(have)


# ---- painting (docs/COLOURS.md, docs/ENGINE_CONTRACT.md) -----------------------------------------------------------------

COLOURS = 'docs/profiles/dragonia_colours.json'     # a painted colour map; none yet: the colours above
PAT_BANKS = tuple(range(PG_PAT // 2, PG_PAT // 2 + 3))  # not-address: the patterns' banks (5 pages of 10 pictures)
NAMES = ['%s:%d' % (KINDS[k], n) for n, k in enumerate(KIND_OF)]     # kind:picture, the picture's number among the 48
RECOLOUR = {'game': GAME, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'roles': dict(banks=PAT_BANKS, count=64 * 5, body=BODY, inside=INSIDE, outline=OUTLINE),     # not-address: patterns
            'note': 'key = KIND:picture:line,byte of the picture (3 bytes, 40 lines); eight values 1-15, 0 = the default'}
scenery_map = scenerypaint.ula_map


def map_key(k):
    _kind, n, at = k.split(':')
    y, b = at.split(',')
    return int(n), int(y), int(b)


def colour_map():
    from . import coloursheet, recolour as rc
    p = rc.build_colours_path(COLOURS)
    p = p if os.path.isabs(p) else os.path.join(HERE, p)
    if not os.path.exists(p):
        return {}
    return {map_key(k) if isinstance(k, str) else k: v for k, v in coloursheet.load(p).items()}


def nex_peek(nex):
    """peek(address, bank=0) of the pictures' memory in a .nex of this game"""
    from .recolour import banks
    have = banks(nex)
    return lambda a, bank=0: have[bank][a - 0xC000]     # not-address: the paged bank's window


def colour_identity(peek):
    """The colour map's keys and the game bytes they follow: every picture."""
    d = hashlib.md5()
    for a in PICTURES:
        bank = place(a)[0]
        d.update(bytes(peek(a + i, bank) if bank else peek(a + i) for i in range(STEP)))
    return {'schema': 1, 'game': GAME, 'engine': GAME, 'keys': 'dragonia-1: KIND:picture:line,byte', 'inputs': d.hexdigest(), 'geometry': None}


def _build_of(nex, cmap=None, outline=True):
    """The patch of this engine's sprite .nex, its pictures made again from the banks the .nex holds"""
    import types
    from .recolour import banks
    have = banks(nex)
    p = Patch(cmap=cmap, outline=outline)
    if have.get(PG_HOOK // 2, b'')[:len(p.code)] != p.code:
        raise ValueError('not a Dragonia sprite build of this version')
    ram = {b: bytearray(v) for b, v in have.items() if b < 8}     # not-address: the game's banks
    for a, old, _new in p.sites:
        ram[5 if a < 0x8000 else 2][a & 0x3FFF:(a & 0x3FFF) + len(old)] = old   # not-address: slots 1 and 2
    p.apply(types.SimpleNamespace(is128=True, banks={b: bytes(v) for b, v in ram.items()}))
    return p


def recolour(nex, cmap):
    """This engine's sprite .nex + a colour map -> (new .nex, info): the start-up recipe made again with the colours"""
    p = _build_of(nex, {map_key(k) if isinstance(k, str) else k: v for k, v in cmap.items()})
    out, changed = startpics.repaint(nex, p, {b: p.extra_banks[b] for b in PAT_BANKS})
    return out, {'banks changed': changed, 'map entries': len(cmap)}


def paint_figures(nex):
    """The pictures of a build as their patterns (figpaint), by kind and picture number"""
    spots = [(x, y) for y in (0, 16, 32) for x in (0, 16)]
    return {name: ('at', [(x, y, 64 * (n // 10) + 6 * (n % 10) + i) for i, (x, y) in enumerate(spots)])     # not-address: patterns
            for n, name in enumerate(NAMES)}


# ---- the verifier ---------------------------------------------------------------------------------------------------------

def screen_at(line, col):
    return ((line & 0xC0) << 5) + ((line & 7) << 8) + ((line & 0x38) << 2) + col        # not-address: the screen's lines


class Next(hooklib.NextModel):
    """hooklib's Next with slots 3 and 7 (8K pages) and the sprites' palette."""

    def __init__(self, sim, patch, **k):
        self.pages = {PG_HOOK: bytearray(patch.extra_banks[PG_HOOK // 2][:PAGE])}
        for n in range((PICS + 9) // 10):       # not-address: pictures a page
            p = PG_PAT + n
            self.pages[p] = bytearray(patch.extra_banks[p // 2][p % 2 * PAGE:p % 2 * PAGE + PAGE])
        self.slots, self.colour, self.at = {3: GAME_P3, 7: 1}, [0] * 256, 0
        hooklib.NextModel.__init__(self, sim, **k)

    def slot_to(self, s, v):
        old, at, mem = self.slots[s], s * PAGE, self.sim.memory
        if old == v:
            return
        keep = self.kept if s == 3 else self.kept7
        if old in self.pages:
            self.pages[old][:] = bytes(mem[at:at + PAGE])
        else:
            keep[:] = bytes(mem[at:at + PAGE])
        if v not in self.pages and v != (GAME_P3 if s == 3 else 2 * (mem[BANKM] & 7) + 1):
            self.c['a slot got a page that is not the game\'s!'] += 1
        mem[at:at + PAGE] = bytes(self.pages[v]) if v in self.pages else bytes(keep)
        self.slots[s] = v

    kept, kept7 = bytearray(PAGE), bytearray(PAGE)

    def nextreg(self, reg, v):
        hooklib.NextModel.nextreg(self, reg, v)
        if reg in (0x53, 0x57):                 # not-address: NextReg number
            self.slot_to(reg - 0x50, v)         # not-address: NextReg number
        elif reg == 0x40:                       # not-address: NextReg number
            self.at = v
        elif reg == 0x41:                       # not-address: NextReg number
            self.colour[self.at] = v
            self.at = self.at + 1 & 255

    def sprites(self):
        """[(number, x, y, pattern place, first colour)] of those on show"""
        return [(i, a[0] + 256 * (a[2] & 1) - 32, a[1] - 32, (a[3] & 0x3F) * 2 + (a[4] >> 6 & 1), a[2] & 0xF0)
                for i, a in enumerate(self.attrs) if a[3] & 0x80]

    def layer(self, area_of=None):
        """The sprites over the screen: {(x, y): (entry, sprite)} - later numbers in front"""
        np = _np()
        out = np.zeros((192, 256), np.int16)
        for _i, x, y, p, first in self.sprites():
            b = np.frombuffer(bytes(self.pattern[128 * p:128 * p + 128]), np.uint8).reshape(16, 8)
            d = np.stack((b >> 4, b & 15), 2).reshape(16, 16).astype(np.int16)
            y0, y1, x0, x1 = max(y, 0), min(y + 16, 192), max(x, 0), min(x + 16, 256)
            if y0 < y1 and x0 < x1:
                part = d[y0 - y:y1 - y, x0 - x:x1 - x]
                out[y0:y1, x0:x1] = np.where(part > 0, part + first, out[y0:y1, x0:x1])
        return out


class Checker:
    """Original and build from one state at every patched place."""

    def __init__(self, patch, speed=0, collect=0):
        from .sk import _rw_simulator
        if patch.ram is None:
            raise ValueError('apply() the patch to the snapshot first')
        self.patch = patch
        self.sim = _rw_simulator()(bytearray(0x10000), {}, config={'int_active': 0})     # not-address: the whole memory
        self.nx = Next(self.sim, patch, speed=speed, fast=6.75)    # not-address: 28 MHz with its waits
        self.c, self.ex = collections.Counter(), collections.defaultdict(list)
        self.seen, self.own = spritecheck.Passes(), lookcheck.Own()
        self.frame, self.away, self.shown, self.states, self.collect = 0, 0, {}, [], collect
        m, r = self.sim.memory, self.sim.registers
        at = patch.syms['SETUP_ORG']
        m[at:at + len(patch.stub_extra)] = patch.stub_extra
        m[SCREEN:0xC000] = patch.ram[5] + patch.ram[2]    # not-address: the whole memory
        sp, back = 0x5E00, 0x3000               # not-address: a stack and a way back for the set-up
        m[sp:sp + 2] = back.to_bytes(2, 'little')
        r[12], r[24] = sp, at
        self.run(back)
        self.nx.slots.update({3: GAME_P3, 7: 1})
        m[0xC000:0x10000] = patch.ram[0]          # not-address: the paged bank
        self.c.clear()

    def run(self, stop, limit=2_000_000):
        sim, m, r = self.sim, self.sim.memory, self.sim.registers
        ops, n = sim.opcodes, 0
        while r[24] != stop or not n:
            ops[m[r[24]]]()
            n += 1
            if n > limit:
                return False
        return True

    def fail(self, k, info=()):
        self.c[k + '!'] += 1
        if len(self.ex[k]) < 4:
            self.ex[k].append((self.frame,) + tuple(info))

    def pair(self, pc, R, mem, stop, bank):
        """Run the original and the build from R, mem to `stop` -> (orig memory, orig regs, build memory, build regs, T, T)"""
        m, r = self.sim.memory, self.sim.registers
        out = []
        for patched in (False, True):
            m[SCREEN:0x10000] = mem[SCREEN:0x10000]    # not-address: the whole memory
            self.nx.slots.update({3: GAME_P3, 7: 2 * bank + 1})
            if patched:
                for a, _old, new in self.patch.sites:
                    if a != HOME:
                        m[a:a + len(new)] = new
                m[HOME:HOME + len(self.patch.res)] = self.patch.res
            r[:] = R
            r[24] = pc
            self.nx.t_last = R[25]
            real = self.nx.now()
            ok = self.run(stop)
            if not ok:
                self.fail('a run does not come back', (pc, patched))
            t = self.nx.now() - real if patched else r[25] - R[25]
            out.append((bytes(m[0:0x10000]), list(r), t))       # not-address: the whole memory
        return out

    def on_pc(self, pc, sim, memory=None, regs=None, bank=None):
        mem = paged(sim) if memory is None else memory
        R = list(sim.registers) if regs is None else regs
        bank = mem[BANKM] & 7 if bank is None else bank
        if pc == DRAW:
            self.draw(R, mem, bank)
        elif pc == RST:
            self.restore(R, mem, bank)
        else:
            self.hide(pc, R, mem, bank)

    def compare(self, o, p, R, what, skip=()):
        """Memory and registers of the two runs; -> nothing"""
        (om, orr, _), (pm, pr, _) = o, p
        a, b = bytearray(om[SCREEN:0x10000]), bytearray(pm[SCREEN:0x10000])       # not-address: the whole memory
        gone = [(HOME, HOME + len(self.patch.res)), (R[12] - 40, R[12])] + [(s, s + len(n)) for s, _o, n in self.patch.sites] + list(skip)
        for lo, hi in gone:
            b[lo - SCREEN:hi - SCREEN] = a[lo - SCREEN:hi - SCREEN]
        if a != b:
            np = _np()
            d = np.flatnonzero(np.frombuffer(bytes(a), np.uint8) != np.frombuffer(bytes(b), np.uint8))
            self.fail(what + ': memory', (len(d), ['%04X' % (SCREEN + i) for i in d[:4]]))
        for i in CMP:
            if orr[i] != pr[i]:
                self.fail(what + ': register %d' % i, (orr[i], pr[i]))

    def draw(self, R, mem, bank):
        a = mem[PIC_AT] | mem[PIC_AT + 1] << 8
        col = mem[COL_AT]
        o, p = self.pair(DRAW, R, mem, DRAW_END, bank)
        slot = int(mem[SLOT_AT] == 0x86)                 # not-address: the companion's buffer
        known = a in PICTURES
        screen = [screen_at(LINE_PIC + y, col + k) + SCREEN for y in range(LINES) for k in range(3)]
        skip = [(s, s + 1) for s in screen] + [(STORE, STORE + 1)] if known else [(STORE, STORE + 1)]
        self.compare(o, p, R, 'draw', skip)
        self.c['draws'] += 1
        self.c['T original'] += o[2]
        self.c['T build'] += int(p[2])
        self.c['T most added'] = max(self.c['T most added'], int(p[2] - o[2]))
        if not known:
            self.c['draws of an unlisted picture'] += 1
            self.fail('an unlisted picture', (hex(a),))
            return
        if any(p[0][s] != mem[s] for s in screen):
            self.fail('the build writes the figure to the screen', (hex(a),))
        if self.collect and len(self.states) < self.collect:
            self.states.append((R, mem, bank))
        self.look(a, col, slot, mem, o[0], bank)

    def look(self, a, col, slot, mem, after, bank):
        """The sprites against the original's own screen after its draw"""
        np = _np()
        n = PICTURES.index(a)
        at = (mem[MAP_AT] | mem[MAP_AT + 1] << 8) + DEPTH
        shut = [mem[at + k] == 1 for k in range(3)]
        if any(shut):
            self.c['draws behind a tree'] += 1
        layer = self.nx.layer()
        first = KIND_OF[n] * 16                          # not-address: entries a kind
        box = self.patch.boxes[n].astype(np.int16)
        want = np.where(box > 0, box + first, 0)
        for k in range(3):
            if shut[k]:
                x0, x1 = (0 if not k else 2 + 8 * k), (28 if k == 2 else 10 + 8 * k)
                want[:, x0:x1] = 0
        x = col * 8 - 2
        have = np.zeros((48, 32), np.int16)
        x0, x1 = max(x, 0), min(x + 32, 256)
        have[:, x0 - x:x1 - x] = layer[LINE_PIC - 1:LINE_PIC + 47, x0:x1]
        want[:, :x0 - x] = 0
        want[:, x1 - x:] = 0
        others = self.shown.get(1 - slot) is not None
        wrong = (have != want) & ((want > 0) | (not others))
        self.c['sprite dots compared'] += int((want > 0).sum())
        if wrong.any():
            y, xx = np.argwhere(wrong)[0]
            self.fail('the sprite is not the picture', (hex(a), col, int(wrong.sum()), int(y), int(xx), int(have[y, xx]), int(want[y, xx])))
        # the figure's own dots from the ORIGINAL's screen: every ink dot of the picture inside an open column
        scr = after[SCREEN:SCREEN + 6912]               # not-address: the screen
        bits = np.unpackbits(np.frombuffer(bytes(scr[screen_at(LINE_PIC + y, col + k)] for y in range(LINES) for k in range(3)),
                                           np.uint8).reshape(LINES, 3), axis=1).astype(bool)
        # the picture is read where the original's drawer reads it (the paged memory of this draw), never through place()
        data = bytes(mem[a:a + STEP // 2])
        ink = np.unpackbits(np.frombuffer(data, np.uint8).reshape(LINES, 3), axis=1).astype(bool)
        for k in range(3):
            if shut[k]:
                ink[:, 8 * k:8 * k + 8] = False
        ink = ink & bits
        body = have[1:41, 2:26] == first + BODY
        spot = lambda d: {(int(xx) + col * 8, int(yy) + LINE_PIC) for yy, xx in np.argwhere(d)}      # noqa: E731
        lost, added = self.own.add(self.frame, KINDS[KIND_OF[n]], spot(body), spot(ink),
                                   screen=bytes(scr) if self.c['draws'] % 200 == 1 else None)
        if lost or added:
            self.fail('the figure is not the original\'s dots', (hex(a), col, len(lost), len(added)))
        self.shown[slot] = (col, np.argwhere(ink))
        self.seen.add(self.frame, {slot}, {slot} if body.any() or not ink.any() else set())

    def restore(self, R, mem, bank):
        o, p = self.pair(RST, R, mem, RST_END, bank)
        self.compare(o, p, R, 'restore')
        self.c['restores'] += 1
        self.c['T original'] += o[2]
        self.c['T build'] += int(p[2])
        if not mem[MODE_AT]:
            self.c['restores with the figure leaving'] += 1
            self.shown.pop(int(mem[SLOT_AT] == 0x86), None)      # not-address: the companion's buffer

    def hide(self, pc, R, mem, bank):
        o, p = self.pair(pc, R, mem, pc + 3, bank)
        self.compare(o, p, R, 'hide at %04X' % pc)
        self.c['sprites off %04X' % pc] += 1
        cols = written(pc, mem)
        for slot in [k for k, v in self.shown.items() if under(v[0], cols)]:
            del self.shown[slot]
        stay = {8 * v[0] + dx for v in self.shown.values() for dx in (-2, 14)}      # not-address: the box's two halves
        for s in self.nx.sprites():
            if s[1] not in stay:
                self.fail('a sprite stays where the screen is written over', (hex(pc), s[1], cols))
        if len(self.nx.sprites()) != 6 * len(self.shown):   # not-address: six sprites a figure
            self.fail('a figure the redraw does not touch loses its sprite', (hex(pc), cols, len(self.nx.sprites()), len(self.shown)))

    def frame_end(self, sim):
        """A figure on show must stand where the original's screen still shows it (kept here as the original's own screen)"""
        self.frame += 1
        if self.frame % 25 or not self.shown:           # not-address: twice a second
            return
        np = _np()
        scr = bytes(sim.memory.memory[1][:6144])         # not-address: the dots (bank 5)
        gone = 0
        for col, ink in self.shown.values():
            if len(ink):
                on = sum(scr[screen_at(LINE_PIC + y, col + x // 8)] >> (7 - x % 8) & 1 for y, x in ink)
                gone += on < 0.6 * len(ink)
        self.c['looks at the original\'s screen'] += 1
        self.away = self.away + 1 if gone else 0
        if self.away == 4:
            self.fail('a sprite stands where the original no longer shows the figure')
        del np


PCS = [DRAW, RST] + HIDES


def paged(sim):
    """The 64K the Z80 sees (the 128K replay's memory holds four 16K blocks)"""
    m = sim.memory
    if hasattr(m, 'memory'):
        return bytes(BANK) + bytes(m.memory[1]) + bytes(m.memory[2]) + bytes(m.memory[3])
    return bytes(m[0:0x10000])                  # not-address: the whole memory


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    from . import rzx as RZ
    chk = Checker(patch, collect=collect)

    def frame_end(sim):
        chk.frame_end(sim)
        if progress and not chk.frame % 2000:       # not-address: frames between progress lines
            progress(chk.frame, chk.c)
    n, err = RZ.trace(rzx_path, PCS, chk.on_pc, stop=stop, on_frame_end=frame_end)
    chk.c['frames'] = n
    if err:
        chk.fail('replay stopped', (err,))
    verify.last = chk
    c, ex = chk.c, dict(chk.ex)
    return (c, ex, chk.states) if collect else (c, ex)


def hook_times(checker):
    """The patched places' 3.5 MHz T: (the original's, the build's)"""
    return checker.c['T original'], checker.c['T build']


# ---- unit cases and broken builds ----------------------------------------------------------------------------------------

def forget(chk):
    """No figure on show: the checker's records and the build's (in the worker's page) before the next unit case"""
    chk.shown.clear()
    at = chk.patch.syms['v_fig'] - CODE_ORG
    size = chk.patch.syms['v_last'] - chk.patch.syms['v_fig']
    chk.nx.pages[PG_HOOK][at:at + size] = bytes(size)
    for a in chk.nx.attrs:
        a[3] &= 0x7F                            # not-address: the visible bit


def unit_tests(patch, states, enough=None, full=True):
    """Every picture at columns 0 and 29 and every cut, both slots, from a recorded state of the drawer -> Counter"""
    chk = Checker(patch)
    if not states:
        chk.c['no state!'] += 1
        return chk.c
    R, base, bank = states[0]
    cases = [(n, (0, 29, 13)[n % 3], n % 8, n & 1) for n in range(PICS)] + [(0, c, s, k) for c in (0, 29) for s in range(8) for k in (0, 1)]
    cases += [(n, 14, 0, 0) for n in (45, 46, 47)]
    for n, col, shut, slot in cases:
        mem = bytearray(base)
        a, b = PICTURES[n], 7 if n >= 45 else 0         # not-address: the collapse's bank
        mem[0xC000:0x10000] = patch.ram[b]              # not-address: the paged bank
        mem[BANKM] = mem[BANKM] & 0xF8 | b
        mem[PIC_AT:PIC_AT + 2] = a.to_bytes(2, 'little')
        mem[COL_AT] = col
        buf = 0xBF86 if slot else 0xBF0E                # not-address: the save buffers
        mem[SLOT_AT:SLOT_AT + 2] = buf.to_bytes(2, 'little')
        at = (mem[MAP_AT] | mem[MAP_AT + 1] << 8) + DEPTH
        for k in range(3):
            mem[at + k] = 1 if shut >> (2 - k) & 1 else 0
        forget(chk)
        chk.draw(R, bytes(mem), b)
        mem[MODE_AT] = 0
        chk.restore(R, bytes(mem), b)
        if any(s[0] >= 0 for s in chk.nx.sprites()):
            chk.fail('the sprite stays when the figure leaves', (n,))
        chk.c['unit cases'] += 1
        if enough and sum(v for k, v in chk.c.items() if k.endswith('!')) >= enough:
            break
    # every place that redraws the view without the drawer (a room tile: a new room, also after a death, a new or loaded
    # game; the word window; the choice marker), with both figures on show: those under it go off, the others stay
    for pc, tile in ((HIDES[0], 4), (HIDES[0], 19), (HIDES[0], 9), (HIDES[0], 11), (HIDES[0], 23), (HIDES[1], 0), (HIDES[2], 0)):
        for slot, col in ((0, 5), (1, 20)):
            mem = bytearray(base)
            mem[0xC000:0x10000] = patch.ram[0]          # not-address: the paged bank
            mem[BANKM] &= 0xF8
            mem[PIC_AT:PIC_AT + 2] = PICTURES[16 * slot].to_bytes(2, 'little')
            mem[COL_AT] = col
            mem[SLOT_AT:SLOT_AT + 2] = (0xBF86 if slot else 0xBF0E).to_bytes(2, 'little')    # not-address: the save buffers
            if not slot:
                forget(chk)
            chk.draw(R, bytes(mem), 0)
        if len(chk.nx.sprites()) != 12:                 # not-address: two figures of six
            chk.fail('two figures are not on show', (hex(pc), len(chk.nx.sprites())))
        mem[TILE_AT] = tile
        chk.hide(pc, R, bytes(mem), 0)
        chk.c['unit cases'] += 1
    unit_tests.ex = dict(chk.ex)
    return chk.c


def negative_patches():
    """name -> a build with one fault planted"""
    return [('no column cut', Patch(poke={'h_cut': b'\xc9'})), ('a leaving figure stays', Patch(poke={'h_restore': b'\xc9'})),
            ('no sprites off at a clear', Patch(poke={'h_over': b'\xc9'})), ('a far redraw takes a figure off', Patch(poke={'neg_far': b'\x00'})), ('no sprite', Patch(poke={'h_draw': b'\xc9'})),
            ('the figure also goes to the screen', Patch(poke={'neg_store': b'\x3e\x12'})),
            ('IX lost', Patch(poke={'neg_ix': b'\x33\x33'})), ('pictures from the wrong bank', Patch())]


def build(z80, out, name, say=print):
    import copy
    from . import z80tonex as zt
    from .nextboot import check
    good, patch = True, None
    cmap = colour_map()
    for label, tail, patch in (('Plain', '', tailplace.Plain128(keep_printer_buffer=True)), ('Outline', '_nooutline', Patch(outline=False, cmap=cmap)), ('Sprites', '_sprites', Patch(cmap=cmap))):
        path = os.path.join(out, name + tail + '.nex')
        conv = zt.convert(z80, path, None, True, quiet=True, patch=patch, keep_printer_buffer=True)
        at = (conv[1], conv[1] + len(conv[2]))
        boot = tailplace.boot_check if patch.tail_addr is None and getattr(patch, 'tail_place', None) else None
        bad = (boot(path, z80, copy.deepcopy(patch)) + boot(path, z80, copy.deepcopy(patch), nexload=True) if boot else
               check(path, z80, copy.deepcopy(patch), at) + check(path, z80, copy.deepcopy(patch), at, nexload=True))
        with open(path, 'rb') as f:
            md5 = hashlib.md5(f.read()).hexdigest()
        say('%-10s: %s  %s  tail %04X  boot %s' % (label, os.path.basename(path), md5, conv[1], 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:300]))
        good = good and not bad
    return good, patch


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : %s (hero and companion as sprites over the bare scenery, pictures made at start-up)' % GAME)
    ok, patch = build(z80, out, name, say)
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        json.dump({'default': name + '_sprites.nex', 'plain': name + '.nex',
                   'toggles': figoutline.toggle(name + '_nooutline.nex'), 'other': []}, f, indent=1)
    quick = getattr(a, 'quick', None)
    for i, r in enumerate(list(a.rzx or [])):
        c, ex, states = verify(patch, r, stop=quick, collect=2)
        chk = verify.last
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['draws'] or not c['restores']:
            fails['nothing checked'] = 1
        text = spritecheck.report(runchecks.RUN, chk.seen, declared='')
        if chk.seen.without or not chk.seen.figures:
            fails['figures without a sprite'] = chk.seen.without
        # the dots wanted: lit on the ORIGINAL's screen after its draw, inside the picture's graphic as the drawer read it
        looks = lookcheck.own(runchecks.RUN, chk.own, source='screen')
        if chk.own.wrong or not chk.own.figures:
            fails['a figure is not drawn as the original draws it'] = 1
        u = unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('!')})
        say('Unit      : %d cases, all %d pictures, all cuts, both edges -> %s' % (u['unit cases'], PICS,
            'PASS' if not any(k.endswith('!') for k in u) else 'FAIL %s %s' % (dict(u), str(unit_tests.ex)[:400])))
        say('Verify    : %s  %d frames; %d draws, %d restores, %d sprite dots, %d behind a tree; %s -> %s' % (
            os.path.basename(str(r)), c['frames'], c['draws'], c['restores'], c['sprite dots compared'], c['draws behind a tree'], text,
            'IDENTICAL' if not fails else 'FAILED %s' % fails))
        say('            hooks T original %d, build %d, most added in a draw %d; given back by the shorter wait %d; off %s' % (
            c['T original'], c['T build'], c['T most added'], c['restores'] * (256 - DELAY) * 26,   # not-address: 26 T a round
            {k[-4:]: v for k, v in c.items() if k.startswith('sprites off')}))
        say('            ' + looks)
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:220]))
        if not i:
            outcomes = {}
            for n, p in negative_patches():
                copy_of = __import__('copy').deepcopy(chk.patch.__dict__)
                p.ram, p.boxes, p.extra_banks = copy_of['ram'], copy_of['boxes'], dict(copy_of['extra_banks'], **{})
                p.extra_banks[PG_HOOK // 2] = p.code.ljust(BANK, b'\0')
                if n == 'pictures from the wrong bank':
                    p.plant_wrong_bank()
                bad = sorted(k for k in unit_tests(p, states, enough=3) if k.endswith('!'))
                outcomes[n] = bool(bad)
                say('Negative  : %s -> %s' % (n, 'caught (%s)' % bad[0][:-1] if bad else 'MISSED'))
            runchecks.negatives(runchecks.RUN, outcomes)
            say('Negative  : %d of %d caught' % (sum(outcomes.values()), len(outcomes)))
            ok = ok and all(outcomes.values())
            vis = [c['draws'] * 15, 0, c['draws']]       # not-address: cells under a figure
            ok = visiblecheck.report(runchecks.RUN, 'the screen bytes under each draw: the build writes none of the figure', *vis).get('status') != 'fail' and ok
            say('Visible   : colour cells %d; with a figure\'s dots %d; original %d' % tuple(vis))
        ok = ok and not fails
    if not a.rzx:
        say('Verify    : no recording: build only')
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
