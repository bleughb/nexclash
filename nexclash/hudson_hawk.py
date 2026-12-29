"""Hudson Hawk (Ocean, 1991, 128K) engine 'hudson_hawk': the plot core's figures (Hawk, guards, dogs, items) as hardware
sprites over the game's own double-buffered screen. Facts and design: games/hudson_hawk.md; hooks:
asm/hudson_hawk_hooks.asm; sites: docs/sites/hudson_hawk.json.

Each pass the game flips the shown screen (7FFD bit 3), copies the clean play-area buffer into the screen not on show
and masks every figure into it with one plot core (pre-shifted (AND mask, graphic) pairs, a mirror path through a
byte-reverse table). The build hooks the core where the pair buffer is complete (e_plot: the figure's ready 16 x 16 4-bit
patterns, hudson_hawk_art, into the sprite half no one sees, placed but not shown), turns the core's two screen stores
into reads, and hooks the flip (e_commit: this pass's sprites shown, the last pass's hidden). A room is left and entered by a
wipe: the play area turns grey, then the hidden screen is stretched into the shown one from the middle, a step a time; e_wipe,
e_step1 and e_step2 keep the figures on show until those rows are written over and stretch the hidden screen's with it
(sprites twice as high, their pattern rows chosen by the step); e_quit takes the figures from under the quit prompt's box. Interrupts stay on: the
hooks keep 32 bytes in game RAM nothing else touches and a page of their own, shown in slot 5 only inside a hook, and the pattern page they map in slot 0 is checked after each
copy, so an IM 2 handler's 7FFD write in between only costs that pattern again. The engine brings its own verify and
boot check (the generic ones are 48K only).
"""
import collections
import hashlib
import json
import os

from . import enginekit, hooklib, hudson_hawk_art as art, hwaddr, joystick, runchecks, sitetable, visiblecheck
from .scenerypaint import ula_map as scenery_map

ENGINE = 'hudson_hawk'
T = sitetable.load(ENGINE)
S = T.site
CMP = list(hooklib.CMP_R)               # R included: the game reads R (LD A,R at 0xA1D0)

READY, FLIP = S('local.plot.ready'), S('local.flip.entry')
WIPE, BANKSEL = S('local.wipe.entry'), S('local.bank.select')
STEP, ROWS, ROWS_END = S('local.stretch.step'), S('local.stretch.rows'), S('local.stretch.colours')
COLOURS_END = S('local.stretch.colours_end')
ROWS_1, LOOP_END = 40, ROWS_END - 2     # not-address: pairs of rows before the outer rows' sprites (asm ROWS_1); the loop's DJNZ
CLEAR, ROOM, COPIER = S('local.clear.entry'), S('local.room.copy'), S('copier.entry')
QUIT, QUIT_TEXT = S('local.quit.prompt'), S('local.quit.text')
BOX = range(88, 168), range(48, 80)     # not-address: the quit prompt's box, x and lines (asm BOX_*)
STORE, STORE_M = S('plotter.write'), S('local.plotter.write_mirror')
LOOP, LOOP_M = S('local.plot.loop'), S('local.plot.loop_mirror')
PAIRS, SHOWN = S('local.plot.pairs'), S('local.screen.shown')
STV = S('local.hook.state')
TAIL = S('start.tail')
PBUF = hwaddr.PRINTER_BUFFER            # 0x5B00 only written (0x81D9), 0x5B01 up never touched (whole-recording scan)
NSTATE = 32                             # not-address: hook RAM bytes at STV (asm V_* offsets)
V_N, V_HALF, V_OLD, V_BAD = 3, 4, 5, 6  # not-address: offsets in the hook RAM (asm V_N, V_HALF, V_OLD, V_BAD)
V_A2 = 7                                # not-address: offset in the hook RAM (asm V_A2)
ROM_ORG = 0x2800                        # not-address: the alt ROM image's hook origin (asm ROM_ORG)
ALT_PAGE, ALT_BANK = 24, 12             # not-address: alt ROM image 1's 8K pages, their 16K bank
WORK_BANK, WORK = 26, 52                # not-address: the hooks' own page (asm WORK), its 16K bank
WIN5, W_C = 0xA000, 0x4C0               # not-address: slot 5, where a hook shows its page; the step's stretch in it (asm W_C)
STRETCH = 23                            # not-address: the stretch a leaving wipe ends with (asm CMAX)
BANK_N = hwaddr.BANK_SIZE
MAX_CLEARANCE = 64                      # not-address: stack bytes below SP a hook may leave different
SITES_HOOK = {READY: 4, FLIP: 3, WIPE: 3, STEP: 3, ROWS_END: 3, COLOURS_END: 3, CLEAR: 3, ROOM: 3, QUIT: 3}   # not-address: bytes of game code each hook displaces
INTERIORS = {a + k: a for a, n in SITES_HOOK.items() for k in range(1, n)}
KIND = {READY: 'p', FLIP: 'c', WIPE: 'h', STEP: 's', ROWS_END: 'e', CLEAR: 'd', ROOM: 'r', QUIT: 'q'}
EXITS = {'h': (BANKSEL, 2), 's': (STEP + 3, 0), 't': (ROWS + 2, 0), 'd': (CLEAR + 3, 0), 'r': (COPIER, 2), 'q': (QUIT_TEXT, 2)}   # where a hook goes on, bytes pushed
KIND[LOOP_END] = 't'                    # the original's loop, after ROWS_1 pairs: the build's e_step2 runs there
PCS = set(SITES_HOOK) | set(INTERIORS) | {LOOP_END}
WIN_X, WIN_Y = (32, 224), (0, 128)      # not-address: the play area the core clips to (columns 4-27, rows 0-127)
SCREENS = ((hwaddr.SCREEN, hwaddr.SCREEN + hwaddr.SCREEN_SIZE), (0xC000, 0xD800))   # not-address: banks 5 and 7 pixels


def load_profile():
    return enginekit.load_profile(ENGINE)


class _View:
    """A 64K view the sites table reads (the converter's snapshot carries no machine field)."""
    machine = '128K'

    def __init__(self, flat):
        self.memory = bytes(hwaddr.SCREEN) + bytes(flat)


def _paged(snap):
    return snap.port7ffd & 7 if snap.is128 else 0


def flat_of(snap):
    return bytes(snap.banks[5]) + bytes(snap.banks[2]) + bytes(snap.banks[_paged(snap)])


def is_hudson_hawk(snap):
    if getattr(snap, 'machine', None) is None and hasattr(snap, 'banks'):
        snap = _View(flat_of(snap))
    return T.accepts(snap)


class Patch:
    name = 'Hudson Hawk: plot core figures -> hardware sprites (alt ROM hooks, hook RAM in the printer buffer, stores read)'

    def __init__(self, hooks=True, rom_code=None, keep_stores=False, keep_shown=False, ring=True, cmap=None, recs=None):
        self.hooks = hooks
        self.ring = ring                        # the 1-pixel outline (the default); off: the NXC option's build
        self.cmap, self.recs = cmap, recs       # a paint map (None: the build's), a change to the image records (a negative)
        self.prof = load_profile() if hooks else None
        self.rom_code = (rom_code or bytes.fromhex(self.prof['hooks']['rom'])) if hooks else b''
        self.syms = {k: int(v, 16) for k, v in self.prof['hooks']['syms'].items()} if hooks else {}
        self.stub_extra = bytes.fromhex(self.prof['hooks']['setup']) if hooks else b''
        self.setup_call = self.syms['setup'] if hooks else None
        self.hook_page_data = b''
        self.uses_printer_buffer = False
        self.keep_stores = keep_stores
        self.keep_shown = keep_shown
        self.tail_addr = TAIL
        self.max_tail = STV - TAIL              # the printer buffer: the tail stays below the hook RAM
        self.regblock = ROM_ORG + len(self.rom_code)
        if self.regblock + 120 > 0x3D00:
            raise ValueError('ROM hooks too long')
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (0x2000, 0x4000)          # not-address: size, mask or offset
        from skoolkit import ROM128
        rom = open(ROM128[1], 'rb').read()
        page = bytearray(rom[0x2000:0x4000])    # not-address: size, mask or offset
        page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(self.rom_code)] = self.rom_code
        self.page = bytes(page)
        self.altrom_low = (ALT_PAGE + 1, rom[:8192])
        self.sites = []
        self.extra_banks = {}

    def art(self, flat, banks):
        """The image records into the alt ROM page, the patterns into banks of their own."""
        cmap = art.load_colours() if self.cmap is None else self.cmap
        low, recs, pages = art.compile_art(art.images(flat, banks), cmap, self.ring)
        page = bytearray(self.page)
        at = self.syms['t_low'] - 0x2000        # not-address: size, mask or offset
        page[at:at + len(low) + len(recs)] = low + (self.recs(recs) if self.recs else recs)
        self.page = bytes(page)
        self.extra_banks.update(pages)

    def hook_sites(self, ram):
        s = self.syms
        j = lambda t: b'\xC3' + t.to_bytes(2, 'little')
        want = [(READY, j(s['e_plot'])), (FLIP, j(s['e_commit']))]
        want += [(CLEAR, j(s['e_drop'])), (ROOM, j(s['e_room'])), (QUIT, j(s['e_quit']))]
        if not self.keep_shown:
            want += [(WIPE, j(s['e_wipe'])), (STEP, j(s['e_step1'])), (ROWS + 1, bytes([ROWS_1])), (ROWS_END, j(s['e_step2'])), (COLOURS_END, j(s['e_colours']))]
        if not self.keep_stores:
            want += [(STORE, b'\x1A'), (STORE_M, b'\x1A')]          # LD (DE),A -> LD A,(DE)
            want += [(LOOP, j(s['e_skip'])), (LOOP_M, j(s['e_skipm']))]    # the loops of reads skipped (their end state set)
        return [(a, bytes(ram[a - BANK_N:a - BANK_N + len(n)]), n) for a, n in want]

    def apply(self, snap):
        ram = bytearray(flat_of(snap))
        bad = T.check(_View(ram))
        if bad:
            raise ValueError('not the Hudson Hawk dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        if self.hooks:
            self.art(bytes(ram), {b: bytes(snap.banks[b]) for b in art.GRAPHICS})
            self.extra_banks[WORK_BANK] = bytes(BANK_N)
            self.sites = self.hook_sites(ram)
            for a, old, new in self.sites:
                ram[a - BANK_N:a - BANK_N + len(new)] = new
            ram[STV - BANK_N:STV - BANK_N + NSTATE] = bytes(NSTATE)     # the hook RAM starts zero
            snap.banks[5] = bytes(ram[:BANK_N])
            snap.banks[2] = bytes(ram[BANK_N:2 * BANK_N])
        self.extra_banks[ALT_BANK] = self.page + self.altrom_low[1]


class PlainPatch(Patch):
    name = 'Hudson Hawk plain conversion (alt ROM = Sinclair ROM 1)'

    def __init__(self):
        Patch.__init__(self, hooks=False)


# ---- machines for one hook event ---------------------------------------------------------------------------------------

def _rw():
    from .sk import _rw_simulator
    return _rw_simulator()


def alt_of(patch):
    alt = bytearray(0x4000)                     # not-address: size, mask or offset
    alt[:0x2000] = patch.altrom_low[1]
    alt[0x2000:0x4000] = patch.page             # not-address: size, mask or offset
    return alt


class Ns:
    """The Next side that lasts from event to event: sprite attributes, pattern RAM, NextReg 7, the hook RAM."""

    def __init__(self, patch):
        self.attrs = [[0] * 5 for _ in range(128)]
        self.pattern = bytearray(16384)         # not-address: size, mask or offset
        self.nr = {7: 0}
        self.state = bytearray(NSTATE)
        self.work = bytearray(0x2000)           # not-address: the hooks' page
        self.pace = collections.Counter()
        self.c = collections.Counter()

    def copy(self):
        q = Ns.__new__(Ns)
        q.attrs = [list(a) for a in self.attrs]
        q.pattern, q.nr, q.state = bytearray(self.pattern), dict(self.nr), bytearray(self.state)
        q.work = bytearray(self.work)
        q.pace, q.c = collections.Counter(), collections.Counter()
        return q


def flat64(M):
    """The 64K address space of the replay's paging memory (4 slots)."""
    return bytearray(b''.join(bytes(M.memory[i]) for i in range(4)))


class HookModel(hooklib.NextModel):
    """hooklib's Next with slot 0's page: NextReg 0x50 shows a pattern page there, 0xFF the alt ROM; and slot 5's: NextReg 0x55
    shows the hooks' page (work) or the game's own (5). steal: after that many pattern bytes the game's interrupt comes (its
    7FFD write maps the ROM back), as it may at any instruction."""
    pages = rom0 = work = own = None
    steal, slot5 = 0, 5

    def nextreg(self, reg, v):
        hooklib.NextModel.nextreg(self, reg, v)
        if reg == 0x50:                         # not-address: NextReg number
            self.sim.memory[:0x2000] = self.rom0 if v == 0xFF else self.pages[v]    # not-address: slot 0
        elif reg == 0x55 and v != self.slot5:   # not-address: NextReg number
            m, end = self.sim.memory, WIN5 + 0x2000                                 # not-address: slot 5
            if v == WORK:
                self.own, m[WIN5:end] = bytes(m[WIN5:end]), self.work
            elif v == 5 and self.slot5 == WORK:
                self.work[:], m[WIN5:end] = m[WIN5:end], self.own
            else:
                raise ValueError('page %d in slot 5' % v)
            self.slot5 = v

    def write_port(self, regs, port, value, *x):
        hooklib.NextModel.write_port(self, regs, port, value, *x)
        if self.steal and self.c['pattern bytes'] == self.steal:
            self.steal = 0
            self.nextreg(0x50, 0xFF)            # not-address: NextReg number


def pages_of(patch):
    """{8K page: bytes} of the patterns."""
    return {2 * b + k: patch.extra_banks[b][k * 0x2000:(k + 1) * 0x2000]        # not-address: size
            for b in range(art.FIRST_BANK, art.FIRST_BANK + art.BANKS) for k in (0, 1)}


def patched_mem(patch, mem, alt, ns):
    p = bytearray(mem)
    p[0:hwaddr.SCREEN] = alt
    for a, old, new in patch.sites:
        p[a:a + len(new)] = new
    p[STV:STV + NSTATE] = ns.state
    return p


def _run(sim, stop, limit=2000000):   # not-address: instruction budget
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while not stop(R):
        ops[mem[R[24]]]()
        n += 1
        if n > limit:
            return False
    return True


def _in_screen(a):
    return any(lo <= a < hi for lo, hi in SCREENS)


def hook_event(patch, kind, mem, R, ns, alt, Sim, speed=0, steal=0):
    """Run the original and the patched game from one state to the caller's return. kind 'p' plot (from the hook site
    to the plot core's return), 'c' commit (the flip to its return). -> (failures, original memory after, patched memory
    after, NextModel)."""
    from .simpool import machine
    f = []
    sp0 = R[12]
    up = {'p': 4, 'e': 2}.get(kind, 0)          # above its return address lie the core's AF and DE; the step's BC (to the step's end)
    ret = mem[(sp0 + up) & 0xFFFF] | mem[(sp0 + up + 1) & 0xFFFF] << 8

    def stop(r):
        if kind in EXITS:                       # the game goes on in line, its own CALL's return or PUSH on the stack
            return r[24] == EXITS[kind][0] and r[12] == (sp0 - EXITS[kind][1]) & 0xFFFF
        return r[24] == ret and r[12] == (sp0 + up + 2) & 0xFFFF
    o = bytearray(mem)
    o[0:hwaddr.SCREEN] = alt                    # the same ROM bytes both sides (the original never reads them)
    so = machine(Sim, o, list(R), 'o', copy=True)
    if not _run(so, stop):
        return ['original did not return'], None, None, None
    oa = bytes(so.memory)
    t_orig = so.registers[25] - R[25]
    pb = patched_mem(patch, mem, alt, ns)
    sp = machine(Sim, pb, list(R), 'p', copy=True)
    if kind == 't':
        sp.registers[2] = 1                     # the build's loop count is ROWS_1: its last pair here
    ns.nr[7] = speed
    nm = HookModel(sp, speed=speed, t_line=228, lines=311)
    nm.pages, nm.rom0, nm.steal, nm.work = pages_of(patch), patch.altrom_low[1], steal, ns.work
    nm.attrs, nm.pattern, nm.nr = ns.attrs, ns.pattern, ns.nr
    low = [sp0]
    t0 = nm.now()
    try:
        n, ops, m, Rr = 0, sp.opcodes, sp.memory, sp.registers
        while not stop(Rr):
            ops[m[Rr[24]]]()
            if Rr[12] < low[0] and sp0 - Rr[12] < 0x8000:      # not-address: size, mask or offset
                low[0] = Rr[12]
            n += 1
            if n > 2000000:                                    # not-address: instruction budget
                return ['patched did not return'], None, None, None
    except Exception as e:                                     # a model failure is a failure of the case
        return ['patched code raised %s' % str(e)[:80]], None, None, None
    ns.pace[kind] += nm.now() - t0
    ns.pace[kind + '#'] += 1
    ns.pace[kind + 'o'] += t_orig                # not a hook cost: the original's own T over the same span
    pa = bytes(sp.memory)
    ns.state[:] = pa[STV:STV + NSTATE]
    ro, rp = so.registers, sp.registers
    diff = [k for k in CMP if ro[k] != rp[k]]
    if diff:
        f.append(('registers differ', diff, [ro[k] for k in diff], [rp[k] for k in diff]))
    if sp0 - low[0] > MAX_CLEARANCE:
        f.append(('hook stack too deep', sp0 - low[0]))
    if ns.nr[7] != speed:
        f.append(('speed not restored', ns.nr[7], speed))
    if nm.nr.get(0x50, 0xFF) != 0xFF:           # not-address: NextReg number
        f.append(('slot 0 not the ROM after the hook', nm.nr[0x50]))    # not-address: NextReg number
    if nm.slot5 != 5:
        f.append(('slot 5 not the game\'s after the hook', nm.slot5))
    if nm.c['upload into a shown pattern!']:
        f.append(('upload into a shown pattern', nm.c['upload into a shown pattern!']))
    md, kept = [], []
    for a in _diffs(oa, pa, hwaddr.SCREEN):
        if 0 < (sp0 - a) & 0xFFFF <= MAX_CLEARANCE:
            continue
        if a in SITE_BYTES or STV <= a < STV + NSTATE:
            continue
        if kind == 'p' and _in_screen(a) and pa[a] == mem[a]:
            kept.append(a)                       # a figure byte the original masked into the screen: the patched leaves it
            continue
        md.append(a)
    if md:
        f.append(('memory differs', len(md), ['%04X' % a for a in md[:4]]))
    if kind == 'p':
        ns.c_kept = len(kept)
        wrote = [a for a in _diffs(pa, mem, hwaddr.SCREEN) if _in_screen(a)]
        if wrote:
            f.append(('patched plot wrote the screen', len(wrote), '%04X' % wrote[0]))
    if ns.state[V_BAD]:
        f.append(('tiles dropped', ns.state[V_BAD]))
    return f, oa, pa, nm


SITE_BYTES = set()


def _diffs(x, y, lo, step=256):
    """Addresses lo..0xFFFF where x and y differ (compared a block at a time)."""
    out = []
    for b in range(lo, 0x10000, step):
        e = min(b + step, 0x10000)
        if x[b:e] != y[b:e]:
            out += [a for a in range(b, e) if x[a] != y[a]]
    return out


def _s8(v):
    return v - 256 if v & 0x80 else v


def plot_record(mem, R, ims):
    """The original's figure at the hook site: (mirror, x pixel, top row, pairs a row, rows, pair bytes, image). The shift is
    in the pairs already; the image (its type and colour) is the graphic the core has just read: HL past it, its rows."""
    sp = R[12]
    mirror = mem[sp] & 1                        # the core's F (carry)
    x, y = mem[(sp + 2) & 0xFFFF], _s8(mem[(sp + 3) & 0xFFFF])
    w, rows = mem[PAIRS] + 1, mem[PAIRS + 1]
    pairs = bytes(mem[PAIRS + 2:PAIRS + 2 + 2 * w * rows])
    return mirror, x, y, w, rows, pairs, ims.get((R[6] << 8 | R[7], rows))


def images_of(z80):
    """{(end address, rows): art.Image} of a snapshot, as the hook names an image."""
    from . import z80tonex as zt
    snap = zt.Z80Snapshot(z80) if isinstance(z80, (str, os.PathLike)) else z80
    ims = art.images(flat_of(snap), snap.banks)
    out = {(im.end & 0xFFFF, im.rows): im for im in ims}
    if len(out) != len(ims):
        raise ValueError('two images end at one address with the same rows: the hook cannot tell them apart')
    return out


_pictures = {}


def picture(w, rows, pairs, ring=True):
    """{(pixel in the buffer row, row): pixel value} of a pair buffer (the core's own shifted data, not the build's tables): the
    lines, the body, the 1-pixel outline."""
    key = (w, rows, pairs, ring)
    if key not in _pictures:
        bit = lambda o, inv: {(8 * k + b, r) for r in range(rows) for k in range(w) for b in range(8)
                              if (pairs[2 * (r * w + k) + o] ^ inv) >> (7 - b) & 1}
        ink = bit(1, 0)
        _pictures[key] = art.picture(ink, bit(0, 0xFF), ring)
    return _pictures[key]


def figure_pixels(recs, ring=True):
    """{(x, line): (palette offset, pixel value)} the figures put in the play area, later in front."""
    out = {}
    for mirror, x, y, w, rows, pairs, im in recs:
        col0 = x >> 3
        for (u, r), v in picture(w, rows, pairs, ring).items():
            px, py = col0 * 8 + (7 - u if mirror else u), y + r
            if WIN_X[0] <= px < WIN_X[1] and WIN_Y[0] <= py < WIN_Y[1]:
                out[(px, py)] = (im.colour, v)
    return out


def stretched(px, c):
    """The figures' pixels as a wipe's step c puts them on show: each row of the hidden screen, from the middle outwards, on
    c rows of the shown one (0x8A9E). Two rows at a time, as the sprites are twice as high: the row nearer the middle says
    which (the other of a pair may be one row of the picture on, at an odd c)."""
    if c == 1:
        return dict(px)
    rows, out = collections.defaultdict(list), {}
    for (x, y), v in px.items():
        rows[y].append((x, v))
    for line in range(*WIN_Y):
        near = line & ~1 if line >= 64 else line | 1            # not-address: the middle of the play area
        for x, v in rows[64 + (near - 64) // c if line >= 64 else 63 - (63 - near) // c]:     # not-address: the same
            out[(x, line)] = v
    return out


def boxed(px):
    """The figures' pixels without those the quit prompt's box covers."""
    return {k: v for k, v in px.items() if k[0] not in BOX[0] or k[1] not in BOX[1]}


MIDDLE = range(53, 83)                          # not-address: the rows a step's first half settles, whatever stands there


def middle(px):
    return {k: v for k, v in px.items() if k[1] in MIDDLE}


def sprite_pixels(ns):
    """{(x, line): (palette offset, pixel value)} of the shown sprites in the play area, higher numbers in front."""
    out = {}
    for a in ns.attrs:
        if not a[3] & 0x80:
            continue
        X, Y = a[0] | (a[2] & 1) << 8, a[1] | (a[4] & 1) << 8
        base = (a[3] & 63) * 256 + (128 if a[4] & 0x40 else 0)
        xm = a[2] & 8
        high = 1 << (a[4] >> 1 & 3)
        for j in range(16 * high):
            for i in range(16):
                b = ns.pattern[(base + j // high * 8 + i // 2) & 0x3FFF]
                v = (b >> 4 if not i & 1 else b) & 15
                px, py = ((X + (15 - i if xm else i)) & 511) - 32, ((Y + j) & 511) - 32
                if v and WIN_X[0] <= px < WIN_X[1] and WIN_Y[0] <= py < WIN_Y[1]:
                    out[(px, py)] = (a[2] >> 4, v)
    return out


def shown_sprites(ns):
    return sum(1 for a in ns.attrs if a[3] & 0x80)


def wrapped(recs):
    """Pair columns past the screen edge the core would wrap onto the next character row (the sprites clip them)."""
    n = 0
    for mirror, x, y, w, rows, pairs, im in recs:
        cs = [(x >> 3) - k if mirror else (x >> 3) + k for k in range(w)]
        n += sum(1 for c in cs if not 4 <= c <= 27 and 4 <= (c & 31) <= 27)
    return n


def cell_colour_misses(mem, recs):
    """Body pixels whose own screen cell (hidden screen at the plot) has another paper than the figure's fixed colour: how
    often a figure stands on another colour (a report, not a failure; the owner wants one colour a figure)."""
    n = 0
    base = hwaddr.ATTR if mem[SHOWN] & 1 else 0xD800       # not-address: bank 7's attributes at 0xC000 + 0x1800
    for r in recs:
        for (px, py), (c, v) in figure_pixels([r]).items():
            a = mem[base + (py >> 3) * 32 + (px >> 3)]
            n += v == art.BODY and (a >> 3 & 7 | a >> 3 & 8) != c
    return n


def verify(patch, rzx_path, stop=None, collect=0, progress=None, ims=None):
    """Replay the original (C simulator); at every hook site run original and patched from the same state and compare
    registers (R included), memory and, at each flip, the shown sprites' pixels and colours against the figures plotted
    since the last flip (their body and outline worked out from the original's own pair buffer); at a wipe's start, at both
    halves of each of its steps and when the hidden screen is cleared, against the figures the original has on show then. ims: images_of() the game
    (default: the patch's). -> (Counter, examples[, states]); failures end in '!'."""
    from . import rzx as RZ
    c = collections.Counter()
    ex = collections.defaultdict(list)
    alt = alt_of(patch)
    ims = ims or patch.ims
    Sim = _rw()
    ns = Ns(patch)
    SITE_BYTES.clear()
    for a, old, new in patch.sites:
        SITE_BYTES.update(range(a, a + len(new)))
    states, recs = [], []
    vis_cells = collections.Counter()
    hits = collections.Counter()
    st = {'frame': 0}
    type_colour = {}                            # figure type -> the hook's palette offset at its first plot
    show = {'px': {}, 'leave': None}            # the figures on show in the original (as sprites draw them); the wipe's direction

    def fail(k, info=()):
        c[k + '!'] += 1
        if len(ex[k]) < 5:
            ex[k].append((st['frame'],) + tuple(info))

    def on_pc(pc, sim):
        hits[pc] += 1
        if pc in INTERIORS or pc not in KIND:
            return
        R = list(sim.registers)
        if pc == LOOP_END and R[2] != 64 - ROWS_1 + 1:      # not-address: B of the original's 64 pairs
            return
        mem = flat64(sim.memory)
        kind = KIND[pc]
        if collect and c['collected ' + kind] < collect and (recs or kind not in 'st'):
            c['collected ' + kind] += 1
            states.append((kind, R, bytes(mem), ns.copy(), list(recs)))
        if kind == 'p':
            recs.append(plot_record(mem, R, ims))
            if recs[-1][6] is None:
                return fail('p: a graphic the build has no image of', ('%04X' % (R[6] << 8 | R[7]),))
            c['plots'] += 1
        t_b = ns.pace[kind] - ns.pace[kind + 'o']
        fl, oa, pa, nm = hook_event(patch, kind, mem, R, ns, alt, Sim)
        fr['T'] += ns.pace[kind] - ns.pace[kind + 'o'] - t_b
        fr[kind] += 1
        if oa is not None:
            A = 0xD800 if kind == 'p' and not mem[SHOWN] & 1 else hwaddr.ATTR   # not-address: bank 7's attributes
            c['visible colour cells the original plot wrote'] += sum(1 for k in range(hwaddr.ATTR_SIZE) if oa[A + k] != mem[A + k]) if kind == 'p' else 0
            was = mem if kind == 'p' else oa     # past a plot the span runs the game's own colour copies too: what the original leaves there
            c['visible colour cells a converted hook wrote (figure colour)'] += sum(1 for k in range(hwaddr.ATTR_SIZE) if pa[A + k] != was[A + k])
        if kind == 'p' and not fl:
            c['screen bytes kept out'] += getattr(ns, 'c_kept', 0)
            im, got = recs[-1][6], ns.state[V_A2] >> 4
            want = type_colour.setdefault(im.type, got)
            c['figure colours checked (one colour a figure type)'] += 1
            if got != want:
                fl.append(('a figure type\'s colour changes between moments', im.type, want, got))
            elif got != im.colour:
                fl.append(('figure colour is not its type\'s fixed colour', im.type, im.colour, got))
        if kind == 'h':
            c['wipes'] += 1
            c['wipes with figures on show'] += bool(show['px'])
            show['leave'] = None
        if kind in 'st':                         # a step of the stretch: C, from the caller's register, then the hooks' own copy
            step = R[3] if kind == 's' else st['step']
            st['step'] = step
            if show['leave'] is None:
                show['leave'] = step == 1
            new = stretched(figure_pixels(recs, patch.ring), step)
            if kind == 't':
                show['px'] = new
                c['wipe steps with figures'] += bool(new)
                c['wipe steps'] += 1
                if show['leave'] and step == STRETCH:
                    del recs[:]                  # the room is left: its hidden screen is never shown
            if not fl and (sprite_pixels(ns) != new if kind == 't' else middle(sprite_pixels(ns)) != middle(new)):
                fl.append(('figures differ from the picture the wipe has put on show', step, len(new), len(sprite_pixels(ns))))
        if kind == 'q':
            show['px'] = boxed(show['px'])
        if kind in 'hedrq' and not fl and sprite_pixels(ns) != show['px']:
            fl.append(('figures go before, or stay after, the original\'s', len(show['px']), len(sprite_pixels(ns))))
        if kind in 'dr':
            del recs[:]                          # the hidden screen is cleared or built anew
        if kind == 'c':
            c['commits'] += 1
            if not fl:
                want, got = figure_pixels(recs, patch.ring), sprite_pixels(ns)
                c['columns past the screen edge the core would wrap onto the next row'] += wrapped(recs)
                c['sprite pixels compared'] += len(set(want) | set(got))
                c['most sprites'] = max(c['most sprites'], shown_sprites(ns))
                if set(want) != set(got):
                    fl.append(('sprite pixels differ from the figures', len(set(want) - set(got)), len(set(got) - set(want))))
                else:
                    show['px'] = want
                    if c['collected q'] < collect and len(boxed(want)) < len(want) and not fl:
                        c['collected q'] += 1    # the quit key now: figures on show under the prompt's box
                        states.append(('q', R[:24] + [QUIT] + R[25:], bytes(mem), ns.copy(), list(recs)))
                    bad = sum(1 for k in want if want[k] != got[k])
                    c['figure pixel colours checked'] += len(want)
                    if bad:
                        fl.append(('sprite pixel colours differ from the figures', bad))
                c['body pixels over another cell colour (one colour a figure)'] += cell_colour_misses(mem, recs)
                for r in recs:
                    vis_cells.update(set(((L >> 3) * 32 + (X >> 3)) for X, L in figure_pixels([r])))
            del recs[:]
        for k in fl:
            fail('%s: %s' % (kind, k[0] if isinstance(k, tuple) else k), k[1:] if isinstance(k, tuple) else ())

    fr = collections.Counter()
    pace = collections.defaultdict(list)

    def frame_end(sim):
        st['frame'] += 1
        for k in 'T' + ''.join(KIND.values()):
            pace[k].append(fr[k])
        fr.clear()
    fc, err = RZ.trace(rzx_path, PCS, on_pc, stop=stop, on_frame_end=frame_end)
    if err:
        c['replay stopped: %s!' % err] += 1
    for a, b in INTERIORS.items():
        if hits[a] > hits[b] + 1:
            c['jump into a patched instruction (%X)!' % a] += 1
    c['frames'] = fc
    c['visible colour cells checked'] = sum(vis_cells.values())
    c['hooks never run'] = sum(1 for a in SITES_HOOK if not hits[a])
    for k in KIND.values():
        if ns.pace[k + '#']:
            c['hook T/call %s' % k] = int(ns.pace[k] / ns.pace[k + '#'])
            c['extra T/call %s' % k] = int((ns.pace[k] - ns.pace[k + 'o']) / ns.pace[k + '#'])
            c['calls a frame worst %s' % k] = max(pace[k])
    if pace['T']:
        n = len(pace['T'])
        c['extra T a frame mean'] = int(sum(pace['T']) / n)
        c['extra T a frame worst'] = max(pace['T'])
        c['original T total'] = int(sum(v for k, v in ns.pace.items() if k.endswith('o')))
    c['hook T total'] = int(sum(v for k, v in ns.pace.items() if not k.endswith('#') and not k.endswith('o')))
    if progress:
        progress(fc, c)
    return (c, dict(ex), states) if collect else (c, dict(ex))


# ---- unit cases and broken builds ------------------------------------------------------------------------------------------

def unit_tests(patch, states, neg=None):
    """Every collected state again at the four speeds (speed given back, registers, memory, pixels at flips)."""
    c = collections.Counter()
    alt = alt_of(patch)
    Sim = _rw()
    SITE_BYTES.clear()
    for a, old, new in patch.sites:
        SITE_BYTES.update(range(a, a + len(new)))
    for kind, R, mem, ns0, recs in states:
        for speed in hooklib.CLOCKS:
            ns = ns0.copy()
            fl, oa, pa, nm = hook_event(patch, kind, bytearray(mem), R, ns, alt, Sim, speed=speed)
            c['cases'] += 1
            if kind == 'c' and not fl:
                if figure_pixels(recs, patch.ring) != sprite_pixels(ns):
                    fl.append('sprite pixels differ from the figures')
            if kind == 'q' and not fl:           # the state's sprites are the outline build's: another build only sends those it cuts
                got = sprite_pixels(ns)
                if got != boxed(figure_pixels(recs) if patch.ring else got):
                    fl.append('figures differ from the original\'s round the quit prompt')
            if kind in 'st' and not fl:
                want, got = stretched(figure_pixels(recs, patch.ring), ns.work[W_C]), sprite_pixels(ns)
                if want != got if kind == 't' else middle(want) != middle(got):
                    fl.append('figures differ from the picture the wipe has put on show')
            for k in fl:
                c['%s at speed %d: %s!' % (kind, speed, k[0] if isinstance(k, tuple) else k)] += 1
        # the game's interrupt takes the pattern page away while it is copied (its handler writes 7FFD): the same sprites
        for steal in STEALS if kind in 'pstq' else ():
            ns, one = ns0.copy(), ns0.copy()
            fl = hook_event(patch, kind, bytearray(mem), R, ns, alt, Sim, steal=steal)[0]
            hook_event(patch, kind, bytearray(mem), R, one, alt, Sim)
            c['cases'] += 1
            if fl or ns.pattern != one.pattern or ns.attrs != one.attrs:
                c['an interrupt during the copy changes the sprites!'] += 1
    return c


STEALS = (1, 60, 127, 128, 200)         # not-address: pattern bytes copied when the interrupt comes


def _rom_with(patch, old, new, every=False):
    code = bytearray(patch.rom_code)
    if every:
        return bytes(code.replace(old, new))
    if code.count(old) != 1:
        raise ValueError('negative control: %s found %d times in the hooks' % (old.hex(), code.count(old)))
    i = code.find(old)
    code[i:i + len(old)] = new
    return bytes(code)


WIPE_NEG_FRAMES = 6400                  # not-address: frames: the recording's first wipe with sprites shown is at 6251
WIPE_NEGS = ('sprites kept at a wipe', 'sprites hidden before the wipe')
UNIT_NEG = 'page not checked after the copy'
NEGATIVES = ('sprites never shown', 'figures left on the screen', 'R not handed back', 'body colour off by one',
             'mirror ignored') + WIPE_NEGS + ('colour changes between moments',)


def _hidden_early():
    """The fault of the second beta build: every sprite off at the wipe's first step, before the original has written over a
    figure. The loop runs before e_wipe and gives R back."""
    p = Patch()
    at = p.regblock
    code = bytes.fromhex('F5ED5F320000C50680' '78ED9234ED913800' '10F6C13A0000' 'C600E67FED4FF1C3') + p.syms['e_wipe'].to_bytes(2, 'little')
    code = bytearray(code)
    keep = STV + NSTATE - 1                     # a byte of hook RAM the hooks do not use
    for i in (4, 21):
        code[i:i + 2] = keep.to_bytes(2, 'little')
    code[24] = R_EARLY
    q = Patch(rom_code=p.rom_code + bytes(code))
    q.syms['e_wipe'] = at
    return q


R_EARLY = 0x7B                                  # not-address: R as it was at the loop's start, less what still runs


def negative_patches(patch):
    out = []
    for n in NEGATIVES + (UNIT_NEG,):
        if n == 'sprites never shown':
            p = Patch(rom_code=_rom_with(patch, b'\xF6\xC0', b'\xF6\x40', every=True))    # e_commit, show: OR 0xC0 -> OR 0x40
        elif n == 'figures left on the screen':
            p = Patch(keep_stores=True)
        elif n == 'body colour off by one':                                     # Hawk's images one palette offset on
            p = Patch(recs=lambda r: bytes(v + 16 if i % art.RECLEN == art.RECLEN - 1 and v == art.WHITE << 4 else v for i, v in enumerate(r)))
        elif n == UNIT_NEG:
            p = Patch(rom_code=_rom_with(patch, b'\xFE\x5A\x20', b'\xFE\x5A\x06', every=True))  # tile, band: JR NZ,again -> LD B,n
        elif n == 'sprites kept at a wipe':
            p = Patch(keep_shown=True)
        elif n == 'sprites hidden before the wipe':
            p = _hidden_early()
        elif n == 'colour changes between moments':
            p = Patch(rom_code=_rom_with(patch, b'\x3A\x07\x5C\xB0', b'\xED\x5F\x00\xB0'))  # tile: LD A,(V_A2) -> LD A,R
        elif n == 'mirror ignored':
            p = Patch(rom_code=_rom_with(patch, b'\xF6\x08', b'\xF6\x00'))          # e_plot: OR 8 -> OR 0
        else:
            p = Patch(rom_code=_rom_with(patch, b'\x3E\x7A\xCD', b'\x3E\x70\xCD', every=True))  # both R corrections
        out.append((n, p))
    return out


def _applied(p, z80):
    from . import z80tonex as zt
    snap = zt.Z80Snapshot(z80)
    p.ims = images_of(snap)
    p.apply(snap)
    return p


# ---- paint (docs/COLOURS.md) -----------------------------------------------------------------------------------------------

COLOURS = art.COLOURS
RECOLOUR = {'game': 'hudson_hawk', 'output': 'sprites', 'colours': COLOURS, 'clear': True,
            # body: the figure's black lines; inside: its fill
            'roles': dict(banks=tuple(range(art.FIRST_BANK, art.FIRST_BANK + art.BANKS)), body=art.LINE, inside=art.BODY,
                          outline=art.RING, bare={'page mark': 'the byte the hook finds its page by, no figure'}),
            'types': {t[0]: t[2] for t in art.TYPES},       # each figure type's one fixed colour (paper + 8 * bright)
            'note': 'Keys: bank:address:row:byte of an unshifted image, one pixel row and one byte round its box'}


def nex_peek(nex):
    """A build's memory to colour_identity: bank * 0x10000 + address of the graphic banks (art.GRAPHICS), else the 64K view."""
    from . import recolour
    b = recolour.banks(nex)
    flat = b[5] + b[2] + b[0]
    return lambda a: b[a >> 16][a & 0x3FFF] if a >> 16 else flat[a - hwaddr.SCREEN] if a >= hwaddr.SCREEN else 0     # not-address: a bank's bytes


def colour_identity(peek):
    return art.identity({b: bytes(peek(b << 16 | a) for a in range(BANK_N)) for b in art.GRAPHICS})


def paint_figures(nex):
    """The pictures of a build as their patterns (figpaint), from the build's own image records; and the first pattern of
    every page, which holds the hook's mark and no figure."""
    from . import recolour as rc
    b, patch, out, seen = rc.banks(nex), Patch(), {}, {}
    rec = ROM_ORG - 0x2000 + patch.syms['t_low'] - ROM_ORG + art.NIMG       # not-address: size, mask or offset
    for n, im in enumerate(art.images(b[5] + b[2] + b[0], b)):
        r = b[ALT_BANK][rec + n * art.RECLEN:rec + (n + 1) * art.RECLEN]
        first = ((r[2] - 2 * art.FIRST_BANK) * art.PAGE + (r[3] | r[4] << 8)) // art.PATLEN
        cols, rows = r[7] & 15, r[7] >> 4
        k = seen[im.type] = seen.get(im.type, -1) + 1
        out['%s:%d' % (im.type, k)] = (cols, list(range(first, first + cols * rows)))
    for p in range(2 * art.BANKS):
        out['page mark:%d' % p] = (1, [p * art.PAGE // art.PATLEN])
    return out


def figure_blocks(nex):
    """The 16-colour block of each picture (nxcrassets): its figure type's one colour."""
    from . import recolour as rc
    b, out, seen = rc.banks(nex), {}, {}
    for im in art.images(b[5] + b[2] + b[0], b):
        k = seen[im.type] = seen.get(im.type, -1) + 1
        out['%s:%d' % (im.type, k)] = im.colour
    return out


def recolour(nex, cmap):
    """A sprite build with another paint map: only the pattern banks and the image records (alt ROM source) change; the game
    never reads either."""
    from . import recolour as rc
    b = rc.banks(nex)
    want = {k: hashlib.md5(b[k]).hexdigest()[:8] if k in b else None for k in art.GRAPHICS}
    if want != art.GRAPHICS or not set(range(art.FIRST_BANK, art.FIRST_BANK + art.BANKS)) <= set(b):
        raise ValueError('not a Hudson Hawk sprite build (its graphic or pattern banks differ)')
    patch = Patch()
    at = ROM_ORG - 0x2000                       # not-address: size, mask or offset
    tab = patch.syms['t_low'] - ROM_ORG
    if b[ALT_BANK][at:at + tab] != patch.rom_code[:tab]:
        raise ValueError('not this version of the Hudson Hawk hooks')
    ims = art.images(b[5] + b[2] + b[0], b)
    low, recs, pages = art.compile_art(ims, cmap)
    alt = bytearray(b[ALT_BANK])
    alt[at + tab:at + tab + len(low) + len(recs)] = low + recs
    out, changed = rc.splice(nex, {**pages, ALT_BANK: bytes(alt)})
    return out, {'banks changed': changed, 'map entries used': len(cmap or {})}


def boot_check(nex, z80, patch=None):
    """Boot the .nex through the stub and tail, with and without NEXLOAD: every register and every RAM byte 0x4000-0xFFFF is the
    snapshot's own (patched sites and the zeroed hook RAM included) except the printer buffer (the tail's room; NEXLOAD
    loses it; the game only writes its first byte and never touches the rest over the whole recording)."""
    import copy
    from . import z80tonex as zt, nextboot
    bad = []
    for nexload in (False, True):
        s = zt.Z80Snapshot(z80)
        p = copy.deepcopy(patch)
        p.apply(s)
        try:
            st = nextboot.boot(nex, s.pc, nexload=nexload, sysrom=nextboot.system_rom3()[0])
        except (ValueError, RuntimeError) as e:
            bad.append((nexload, 'boot never reached the game start', str(e)[:120]))
            continue
        R, mem = st['R'], st['mem']
        w = lambda h, l: R[h] * 256 + R[l]
        got = {'BC': w(2, 3), 'DE': w(4, 5), 'HL': w(6, 7), 'AF': w(0, 1), 'IX': w(8, 9), 'IY': w(10, 11), "BC'": w(18, 19),
               "DE'": w(20, 21), "HL'": w(22, 23), "AF'": w(16, 17), 'SP': R[12], 'I': R[14], 'IM': R[27], 'IFF': R[26]}
        exp = {'BC': s.bc, 'DE': s.de, 'HL': s.hl, 'AF': s.a * 256 + s.f, 'IX': s.ix, 'IY': s.iy, "BC'": s.bc_, "DE'": s.de_,
               "HL'": s.hl_, "AF'": s.a_ * 256 + s.f_, 'SP': s.sp, 'I': s.i, 'IM': s.im, 'IFF': s.iff1}
        bad += [(nexload, 'register at the game start', k, got[k], exp[k]) for k in exp if got[k] != exp[k]]
        ram = flat_of(s)
        diffs = [a for a in range(hwaddr.SCREEN, 0x10000) if mem[a] != ram[a - hwaddr.SCREEN] and not PBUF <= a < STV]
        if diffs:
            bad.append((nexload, 'RAM at the game start differs', len(diffs), ['%04X' % a for a in diffs[:6]]))
    return bad


def joystick_problems(z80, opt):
    """The game's own JOYSTICK key table (half-row, bit pairs: right, left, up, down, fire) against the keys the option's
    mode presses -> [problem]."""
    from . import z80tonex as zt
    flat = flat_of(zt.Z80Snapshot(z80))
    at = S('local.keys.joystick') - hwaddr.SCREEN
    out = []
    for i, d in enumerate(('right', 'left', 'up', 'down', 'fire')):
        row, bit = joystick.KEYPOS[opt.keymap[d]]
        if (flat[at + 2 * i], flat[at + 2 * i + 1]) != (row, 1 << bit):
            out.append('%s: the game reads row %02X mask %02X, the mode presses %s' % (d, flat[at + 2 * i], flat[at + 2 * i + 1], opt.keymap[d]))
    return out


VIS_METHOD = ('attribute bytes each plot and flip event writes, original and hook build, at every event of the replay; '
              'cells checked = the screen cells each shown figure\'s pixels fall in')
VIS_ZERO = ('the plot core 0xA585 masks pixels into the hidden screen only and no figure routine writes an attribute: a '
            'figure takes the ink and paper of the play-area cell it is in, so no cell ever holds a figure colour')


def auto(a, z80, name, out, say):
    from . import z80tonex as zt
    say('Game      : %s' % name)
    say('Engine    : %s (plot core figures -> sprites over the double-buffered screen; scenery, HUD and text stay on the ULA)' % ENGINE)
    say('Colours   : %s; outlines 1 pixel, dark white' % ', '.join('%s %d' % (t[0], t[2]) for t in art.TYPES))
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    plain = os.path.join(out, name + '.nex')
    pp = PlainPatch()
    zt.convert(z80, plain, TAIL, True, quiet=True, patch=pp)
    bad = boot_check(plain, z80, pp)
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    patch = Patch()
    spr = os.path.join(out, name + '_sprites.nex')
    zt.convert(z80, spr, TAIL, True, quiet=True, patch=patch)
    bad2 = boot_check(spr, z80, patch)
    say('Sprites   : %s  %s  boot %s' % (os.path.basename(spr), md5(spr), 'OK' if not bad2 else 'MISMATCH %s' % str(bad2[:3])[:200]))
    plainer = Patch(ring=False)             # for the unit tests; the NXC's outline option is made from the patterns (figpaint)
    # the NXC option 'Joystick: Sinclair 1' (nexclash/joystick, route 1: a mode, no patch): the game's own menu line 2
    # (JOYSTICK) reads the Sinclair keys, so joystick 1 in that mode plays it
    stick, joyfile = joystick.parse('sinclair1'), os.path.join(out, name + '_joystick.nex')
    with joystick.building(stick):
        zt.convert(z80, joyfile, TAIL, True, quiet=True, patch=Patch())
    pc, jb = zt.Z80Snapshot(z80).pc, joystick_problems(z80, stick)
    jb += boot_check(joyfile, z80, Patch()) + joystick.nex_check(joyfile, pc, stick) + joystick.nex_check(spr, pc, None)
    say('Joystick  : %s  %s  %s (NXC option: %s)' % (os.path.basename(joyfile), md5(joyfile),
                                                      'mode, keys and boot OK' if not jb else 'FAILED %s' % str(jb[:3])[:200], stick.menu()))
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        json.dump({'default': os.path.basename(spr), 'plain': os.path.basename(plain),
                   'toggles': joystick.toggle(os.path.basename(joyfile), stick)}, f, indent=1)
    patch.ims = plainer.ims = images_of(z80)
    ok = not bad and not bad2 and not jb
    outcomes = {}
    quick = getattr(a, 'quick', None)
    for r in list(a.rzx or []):
        cc, ex, states = verify(patch, r, stop=quick, collect=3)
        fails = {k: v for k, v in cc.items() if k.endswith('!')}
        ok = ok and not fails and cc['commits'] > 0
        say('Verify    : %s  %d frames; plots %d, flips %d; %d screen bytes kept out; %d sprite pixels compared; most sprites %d; '
            'hook T total %d -> %s' % (os.path.basename(r), cc['frames'], cc['plots'], cc['commits'], cc['screen bytes kept out'],
                                        cc['sprite pixels compared'], cc['most sprites'], cc['hook T total'],
                                        'IDENTICAL' if not fails else 'FAILED %s' % fails))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:200]))
        say('            hook T per call: %s; extra over the original: %s; worst calls a frame: %s' % (
            {k[-1]: v for k, v in cc.items() if k.startswith('hook T/call')},
            {k[-1]: v for k, v in cc.items() if k.startswith('extra T/call')},
            {k[-1]: v for k, v in cc.items() if k.startswith('calls a frame worst')}))
        say('            extra T a frame: mean %d, worst %d (of %d T a 128K frame)' % (
            cc['extra T a frame mean'], cc['extra T a frame worst'], 70908))
        say('            wipes: %d, %d with figures on show; %d steps, %d with figures: the same on show as the original\'s' % (
            cc['wipes'], cc['wipes with figures on show'], cc['wipe steps'], cc['wipe steps with figures']))
        say('            colours: %d figure pixel colours checked; %d plots each its type\'s one fixed colour; %d body pixels '
            'over a cell of another colour (one colour a figure); %d wrapped columns' % (
                cc['figure pixel colours checked'], cc['figure colours checked (one colour a figure type)'],
                                               cc['body pixels over another cell colour (one colour a figure)'],
                                               cc['columns past the screen edge the core would wrap onto the next row']))
        vis = (cc['visible colour cells checked'], cc['visible colour cells a converted hook wrote (figure colour)'],
               cc['visible colour cells the original plot wrote'])
        vc = visiblecheck.report(runchecks.RUN, VIS_METHOD, vis[0], vis[1], vis[2], '' if vis[2] else VIS_ZERO)
        ok = ok and vc.get('status') != 'fail'
        say('Visible   : method %s; cells checked %d; still a figure colour %d; original %d (%s)' % (
            VIS_METHOD, vis[0], vis[1], vis[2], VIS_ZERO if not vis[2] else 'figure-coloured cells'))
        u = unit_tests(patch, states)
        uf = {k: v for k, v in u.items() if k.endswith('!')}
        ok = ok and not uf and u['cases'] > 0
        say('Unit      : %d cases (collected states x 4 speeds) -> %s' % (u['cases'], 'PASS' if not uf else 'FAIL %s' % uf))
        _applied(plainer, z80)
        uo = unit_tests(plainer, states)
        uf = {k: v for k, v in uo.items() if k.endswith('!')}
        ok = ok and not uf and uo['cases'] > 0
        say('Unit      : no outlines: %d cases -> %s' % (uo['cases'], 'PASS' if not uf else 'FAIL %s' % uf))
        for n, p in negative_patches(patch):
            _applied(p, z80)
            if n == UNIT_NEG:
                k = sum(v for kk, v in unit_tests(p, states).items() if kk.endswith('!'))
                outcomes[n] = outcomes.get(n) or bool(k)
                say('Negative  : %s: %d failures -> %s' % (n, k, 'caught' if k else 'MISSED'))
                continue
            nc, _ = verify(p, r, stop=WIPE_NEG_FRAMES if n in WIPE_NEGS else min(quick or 3000, 3000))
            k = sum(v for kk, v in nc.items() if kk.endswith('!'))
            got = bool(k) if nc['commits'] or nc['plots'] else None
            outcomes[n] = True if outcomes.get(n) or got else got if outcomes.get(n) is None else outcomes[n]   # caught by any recording
            say('Negative  : %s: %d failures -> %s' % (n, k, 'caught' if k else 'MISSED' if outcomes[n] is not None else 'never reached'))
    if a.rzx:
        runchecks.negatives(runchecks.RUN, outcomes)
    else:
        say('Verify    : no recording: build only (a rebuild; the verify recipe replays the recording)')
    ok = ok and all(outcomes.values())
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
