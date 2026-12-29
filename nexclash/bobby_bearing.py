"""Bobby Bearing (The Edge 1986, 48K code): the balls and marks as hardware sprites over the game's own room.
Design: games/bobby_bearing.md. The hooks: asm/bobby_bearing_hooks.asm (a second, 4-bit buffer for the figures)."""
import collections
import hashlib
import json
import os

from . import enginekit, hooklib, hwaddr, runchecks, scenerypaint, sitetable, tailplace, visiblecheck

GAME = 'bobby_bearing'
T = sitetable.load(GAME)
S = T.site

ROM_ORG = 0x2100                # not-address: the hooks' place in alt ROM image 1
ALT_PAGE = 24                   # not-address: Next page of alt ROM image 1
BUF_PAGE = 28                   # not-address: three pages of the second buffer (the asm's BUFPG)
SCR_PAGE = 32                   # not-address: three pages of the second screen (the asm's SCRPG)
ST_PAGE = 31                    # not-address: the state page (the asm's STPG)
FIG_PAGE, FIG_PAGES = 35, 5     # not-address: the figures' pages (the asm's FIGPG)
FIG_EACH = 28                   # pictures a page, each 2 x BALL_BYTES (even and odd dot)
BALL_ROWS, BALL_WIDE, MARK_ROWS, MARK_WIDE = 16, 9, 18, 10
BALL_BYTES, MARK_BYTES = BALL_ROWS * BALL_WIDE, MARK_ROWS * MARK_WIDE
FIG_MARKS = 0x1200              # not-address: the marks' place in the last page (the asm's FIGMARK)
FREE_AT, KEEP_AT, MASKS_AT = 0x480, 0x800, 0xC00     # not-address: places in the state page (v_free, KEEPTAB, MASKS)
PICS_AT, ROUND_AT = 0xBA00, 0xC600      # not-address: the game's 16 x 16 pictures, the balls' one mask
MARKS = (0x6B, 0x6D)            # not-address: picture numbers: question mark, arrow
IMAGES = [(n, 0 if n < 32 else 1 if n < 64 else 2) for n in range(96)] + [(n, 0) for n in range(32, 64)]     # picture, kind
TAIL = 0x5E60                   # not-address: free over the whole recording (notes: Memory scan)
KINDS = ('bobby', 'brother', 'enemy', 'mark')
KINDTAB = 0x400                 # not-address: offset in the state page: body, inside, outline a kind
ROLE_ENTRIES = {k: (1 + 3 * i, 2 + 3 * i, 3 + 3 * i) for i, k in enumerate(KINDS)}
BASE_AT = 0x4000                # not-address: where the 48K of game memory begins
PAGE = 0x2000                   # not-address: a Next memory page
VIEW = S('local.view.buffer')
LINES, ACROSS = 192, 32
HOOKS = (('local.pass.begin', 'e_pass', 3), ('local.ball.plot', 'e_ball', 3), ('local.scenery.plot', 'e_scen', 3),
         ('local.copy.done', 'e_end', 4), ('local.copy.rect', 'e_copy', 3), ('local.cell.open', 'e_open', 3), ('local.bobby.entry1', 'e_bob1', 4),
         ('local.bobby.entry2', 'e_bob2', 3), ('local.entry.write', 'e_entry', 3), ('local.end.wipe', 'e_hide', 3))


def load_profile():
    return enginekit.load_profile(GAME)


def keep_table():
    """4 x 256 bytes: what 8 dots of scenery leave of the figures' four bytes (two dots each)."""
    out = bytearray()
    for k in range(4):
        for m in range(256):
            two = m >> (6 - 2 * k) & 3
            out.append((0 if two & 2 else 0xF0) | (0 if two & 1 else 0x0F))
    return bytes(out)


def _figure(ram, picture, row, odd):
    """One figure at an even or odd dot as (picture bytes, mask bytes): row = body, inside, outline. A mark (it has no ring of its
    own) gets its outline round it and a box one dot larger on every side; the mask is 0xF where the figure has no dot."""
    np = _np()
    at = lambda a: np.unpackbits(np.frombuffer(bytes(ram[a - BASE_AT:a - BASE_AT + 32]), np.uint8)).reshape(16, 16) == 1
    ball = picture not in MARKS
    ink = np.pad(at(PICS_AT + 32 * picture), 1)
    solid = ink | np.pad(at(ROUND_AT if ball else PICS_AT + 32 * picture + 32), 1)      # a mark's mask follows its picture
    s = np.pad(solid, 1)
    around = (s[:-2, 1:-1], s[2:, 1:-1], s[1:-1, :-2], s[1:-1, 2:])
    inner = solid & around[0] & around[1] & around[2] & around[3]
    added = ~solid & (around[0] | around[1] | around[2] | around[3]) & (not ball)
    ix = np.zeros(solid.shape, np.uint8)
    ix[solid & ~ink], ix[ink & inner], ix[ink & ~inner | added] = row
    drawn = solid | added
    if ball:
        ix, drawn = ix[1:-1, 1:-1], drawn[1:-1, 1:-1]
    wide = 2 * (BALL_WIDE if ball else MARK_WIDE)
    full, keep = np.zeros((len(ix), wide), np.uint8), np.full((len(ix), wide), 15, np.uint8)
    full[:, odd:odd + ix.shape[1]] = ix
    keep[:, odd:odd + ix.shape[1]][drawn] = 0
    return tuple((a[:, 0::2] << 4 | a[:, 1::2]).tobytes() for a in (full, keep))


def figure_pages(ram, table):
    """The figures' pages and masks from the game's own pictures (ram = 0x4000-0xFFFF) and the kinds table (4 x body, inside,
    outline). -> (FIG_PAGES pages, 6 x 256 bytes of masks)."""
    out, masks = bytearray(FIG_PAGES * PAGE), bytearray(6 * 256)
    for n, (picture, kind) in enumerate(IMAGES):
        for odd in (0, 1):
            d, m = _figure(ram, picture, table[kind], odd)
            at = n // FIG_EACH * PAGE + (2 * (n % FIG_EACH) + odd) * BALL_BYTES
            out[at:at + BALL_BYTES] = d
            masks[256 * odd:256 * odd + BALL_BYTES] = m
    for n, picture in enumerate(MARKS):
        for odd in (0, 1):
            d, m = _figure(ram, picture, table[3], odd)
            k = 2 * n + odd
            at = (FIG_PAGES - 1) * PAGE + FIG_MARKS + k * MARK_BYTES
            out[at:at + MARK_BYTES] = d
            masks[256 * (2 + k):256 * (2 + k) + MARK_BYTES] = m
    return bytes(out), bytes(masks)


def is_bobby_bearing(snap):
    """The unpatched game's bytes at every named site, in a SkoolKit snapshot or a z80tonex one."""
    if getattr(snap, 'machine', None) is None and hasattr(snap, 'banks'):
        from types import SimpleNamespace
        if not getattr(snap, 'is128', False):
            return False
        snap = SimpleNamespace(machine='128K', memory=bytes(hwaddr.BANK_SIZE) + bytes(snap.banks[5])
                               + bytes(snap.banks[2]) + bytes(snap.banks[0]), banks=snap.banks)
    return T.accepts(snap)


class Patch:
    name = 'Bobby Bearing balls -> hardware sprites from a second buffer (alt ROM hooks)'
    uses_printer_buffer = False
    keep_printer_buffer = True          # the game keeps its saved backgrounds from 0x5B00
    hook_page_data = b''
    setup_call = 0xD000                 # not-address: the loader stub's own setup origin, outside game memory
    tail_addr = TAIL

    def __init__(self, prof=None, outline=True, rom_code=None, kinds=None):
        from .build import rom48
        self.prof = prof or load_profile()
        self.outline = outline
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code = rom_code or bytes.fromhex(h['rom'])
        self.stub_extra = bytes.fromhex(h['setup'])
        self.regblock = ROM_ORG + len(self.rom_code)
        if self.regblock + 20 > 0x3D00:     # not-address: the ROM's font stays
            raise ValueError('ROM hooks too long')
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (ROM_ORG, self.regblock + 20)
        page = bytearray(rom48()[0x2000:hwaddr.BANK_SIZE])
        page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(self.rom_code)] = self.rom_code
        self.page = bytes(page)
        st = bytearray(0x2000)
        for i, k in enumerate(KINDS):
            body, inside, edge = ROLE_ENTRIES[k]
            st[KINDTAB + 3 * i:KINDTAB + 3 * i + 3] = bytes((body, inside, edge if outline else 0))
        for i, row in (kinds or {}).items():
            st[KINDTAB + 3 * i:KINDTAB + 3 * i + 3] = bytes(row)
        st[FREE_AT:FREE_AT + 128] = bytes(range(128))       # every pattern is free
        st[26] = 128                                        # the asm's v_nfree
        st[KEEP_AT:KEEP_AT + 1024] = keep_table()
        self.state0 = bytes(st)
        self.figures = bytes(FIG_PAGES * PAGE)              # made from the snapshot's own pictures (apply)
        self.sites = []
        for name, sym, n in HOOKS:
            old = T.expected(name)[:n]
            self.sites.append((S(name), old, (b'\xc3' + self.syms[sym].to_bytes(2, 'little')).ljust(n, b'\0')))
        self.extra_banks = {}

    def apply(self, snap):
        if not is_bobby_bearing(snap):
            raise ValueError('Not the supported Bobby Bearing snapshot')
        n = hwaddr.BANK_SIZE
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        kinds = [self.state0[KINDTAB + 3 * i:KINDTAB + 3 * i + 3] for i in range(4)]
        self.figures, masks = figure_pages(ram, kinds)
        self.state0 = self.state0[:MASKS_AT] + masks + self.state0[MASKS_AT + len(masks):]
        for a, old, new in self.sites:
            if bytes(ram[a - n:a - n + len(old)]) != old:
                raise ValueError('unexpected code at %04X' % a)
            ram[a - n:a - n + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:n]), bytes(ram[n:2 * n]), bytes(ram[2 * n:])
        half = bytes(hwaddr.BANK_SIZE // 2)
        self.extra_banks = {ALT_PAGE // 2: self.page + half, BUF_PAGE // 2: half + half,
                            ST_PAGE // 2: half + self.state0, SCR_PAGE // 2: half + half,
                            SCR_PAGE // 2 + 1: half + self.figures[:PAGE],
                            FIG_PAGE // 2 + 1: self.figures[PAGE:3 * PAGE], FIG_PAGE // 2 + 2: self.figures[3 * PAGE:]}


class PlainPatch(tailplace.PlainAltrom):
    """The conversion alone, its start-up tail at the same place as the sprite build's: the usual place lies in memory the
    game writes over."""
    tail_addr = TAIL

    def __init__(self):
        tailplace.PlainAltrom.__init__(self, keep_printer_buffer=True)


def build(z80, out, name, say=print):
    """Plain, sprite and outline-off builds, each boot-checked. -> (ok, {key: path})."""
    from . import z80tonex as zt
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    ok, files = True, {}
    for key, suffix, p in (('plain', '', PlainPatch()), ('sprites', '_sprites', Patch()), ('nooutline', '_nooutline', Patch(outline=False))):
        files[key] = os.path.join(out, name + suffix + '.nex')
        zt.convert(z80, files[key], None, True, quiet=True, patch=p, keep_printer_buffer=True)
        bad = boot_check(files[key], z80, p)
        ok = ok and not bad
        say('%-10s: %s  %s  boot %s' % (key.capitalize(), os.path.basename(files[key]), md5(files[key]), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    return ok, files


def boot_check(nex, z80, patch):
    """Boot the .nex through its stub and tail, with and without NEXLOAD: the 128K lock as in the snapshot, every register and
    every RAM byte 0x4000-0xFFFF the snapshot's own (patched sites included) but for the tail's room."""
    import copy
    from . import nextboot, z80tonex as zt
    bad = []
    for nexload in (False, True):
        s = zt.Z80Snapshot(z80)
        copy.deepcopy(patch).apply(s)
        try:
            st = nextboot.boot(nex, s.pc, nexload=nexload, sysrom=nextboot.system_rom3()[0])
        except (ValueError, RuntimeError) as e:
            bad.append((nexload, 'boot never reached the game start', str(e)[:120]))
            continue
        R, mem = st['R'], st['mem']
        w = lambda h, l: R[h] * 256 + R[l]
        got = {'BC': w(2, 3), 'DE': w(4, 5), 'HL': w(6, 7), 'AF': w(0, 1), 'IX': w(8, 9), 'IY': w(10, 11), "BC'": w(18, 19),
               "DE'": w(20, 21), "HL'": w(22, 23), "AF'": w(16, 17), 'SP': R[12], 'I': R[14], 'IM': R[27], 'IFF': R[26],
               '7FFD': st['p7ffd'] & 0x30}                         # not-address: lock and ROM bits
        exp = {'BC': s.bc, 'DE': s.de, 'HL': s.hl, 'AF': s.a * 256 + s.f, 'IX': s.ix, 'IY': s.iy, "BC'": s.bc_, "DE'": s.de_,
               "HL'": s.hl_, "AF'": s.a_ * 256 + s.f_, 'SP': s.sp, 'I': s.i, 'IM': s.im, 'IFF': s.iff1,
               '7FFD': 0x30}                                       # not-address: locked, 48K ROM
        bad += [(nexload, 'register at the game start', k, got[k], exp[k]) for k in exp if got[k] != exp[k]]
        ram = bytes(s.banks[5]) + bytes(s.banks[2]) + bytes(s.banks[0])
        diffs = [a for a in range(BASE_AT, 0x10000) if mem[a] != ram[a - BASE_AT] and not TAIL <= a < TAIL + 0x200]      # not-address: the tail's room
        if diffs:
            bad.append((nexload, 'RAM at the game start differs', len(diffs), ['%04X' % a for a in diffs[:6]]))
    return bad


# ---- painting ------------------------------------------------------------------------------------------------------------

COLOURS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'docs', 'profiles', GAME + '_colours.json')
RECOLOUR = {'game': GAME, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'roles': dict(made='sprites are put together from the figures at run time', kinds=KINDS, body=1, inside=2, outline=3),
            'note': 'figure parts only (the "figures" section): body, inside, outline of bobby, brother, enemy, mark'}
scenery_map = scenerypaint.ula_map      # the room's colours are the screen's cells
PARTS_AT = PAGE + KINDTAB               # offset of the kinds table in its .nex bank (the state page is an upper half)


def _kinds_bank(nex):
    """-> (bank number, its bytes) of this engine's kinds table; ValueError for another build."""
    from . import recolour as rc
    banks = rc.banks(nex)
    patch = Patch()
    at, code = ROM_ORG - 0x2000, patch.rom_code           # not-address: the alt ROM image's upper half
    hooks = banks.get(ALT_PAGE // 2)
    if hooks is None or hooks[at:at + len(code)] != code or ST_PAGE // 2 not in banks:
        raise ValueError('not this version\'s Bobby Bearing sprite build')
    return ST_PAGE // 2, banks[ST_PAGE // 2]


def dress_figures(nex, rules):
    """A paint file's "figures" section as data: the kinds table (body, inside, outline entries), and the figures made anew
    from the game's own pictures with it."""
    from . import figpaint, recolour as rc
    bank, data = _kinds_bank(nex)
    banks = rc.banks(nex)
    new = bytearray(data)
    for i, k in enumerate(KINDS):
        rule = figpaint.rule_for(rules, k)
        for j, part in enumerate(figpaint.PARTS):
            if part in rule:
                new[PARTS_AT + 3 * i + j] = rule[part]
    table = [new[PARTS_AT + 3 * i:PARTS_AT + 3 * i + 3] for i in range(4)]
    figures = figure_pages(banks[5] + banks[2] + banks[0], table)[0]
    first = SCR_PAGE // 2 + 1
    return rc.splice(nex, {bank: bytes(new), first: banks[first][:PAGE] + figures[:PAGE], first + 1: figures[PAGE:3 * PAGE],
                           first + 2: figures[3 * PAGE:]})[0]


def recolour(nex, cmap):
    """The figures in the .nex are made from the kinds table: the map holds only the "figures" section (dress_figures)."""
    _kinds_bank(nex)
    if cmap:
        raise ValueError('Bobby Bearing: only the "figures" section can be painted')
    return nex, {'banks changed': []}


def colour_identity(peek):
    """What a paint file's keys mean: the four kinds, in the game whose unpatched named code bytes these are."""
    hooked = {S(n) for n, _, _ in HOOKS}
    d = hashlib.md5()
    for k in sorted(T.sites):
        if S(k) not in hooked:
            d.update(bytes(peek(S(k) + i) for i in range(len(T.expected(k)))))
    return {'schema': 1, 'game': GAME, 'engine': GAME, 'keys': 'figure kind: body, inside, outline', 'inputs': d.hexdigest(),
            'geometry': None}


# ---- the verifier ------------------------------------------------------------------------------------------------------
# Differential: at every hooked place the original and the patched code run from one state to the same join; registers and
# memory must be the same (a figure ball: but for the buffer bytes its own left-out plot writes). Picture: a model of the
# game's buffer (room and scenery apart from the balls) follows every plot and every rectangle copied to the screen; after
# every pass the original's screen must be the model's, and the build's sprite layer must be the model's balls dot for dot.

JOIN = {'pass': 3, 'scen': 3, 'end': 4, 'copy': 0x2C, 'open': 0x11, 'bob1': 4, 'bob2': 3, 'mark': 3, 'hide': 3}     # not-address: bytes on to the join (copy, open: the whole rectangle or cell, which the hook may copy itself)
HOOKPC = {S(n): k for k, (n, _, _) in zip(('pass', 'ball', 'scen', 'end', 'copy', 'open', 'bob1', 'bob2', 'mark', 'hide'), HOOKS)}
PLOTTER = 0x809D                # not-address: the game's ball plotter (unit cases)
PLOT_LOOP = S('local.ball.plot') + 3
PICTURES, SHIFT_AT, MASK_AT = S('local.entry.picture'), S('local.shift.buffer'), S('local.mask.buffer')
OBS = {0x7582: 'bobby', 0x763F: 'bobby', 0x75E0: 'other', 0x7AD6: 'other', 0x82D5: 'entry', 0x92D4: 'begin',     # not-address: places the model watches, nothing patched
       0x9328: 'kept', 0x808C: 'built', 0x7D08: 'built', 0xF57F: 'built', 0x7FFA: 'type', 0x806F: 'scenery',     # not-address: places the model watches, nothing patched
       PLOT_LOOP: 'plot', 0x91FB: 'copyfrom', 0x9450: 'cell', 0x923D: 'copied', 0x93BD: 'opencell',     # not-address: places the model watches, nothing patched
       0x93A7: 'opened', 0x7473: 'digits', 0x728E: 'tag'}     # not-address: places the model watches, nothing patched
PCS = sorted(set(OBS) | set(HOOKPC))
PANEL = {(0xA8, 0x05, 2), (0xA8, 0x00, 6), (0xB0, 0x03, 0), (0xAD, 0x04, 5), (0xAD, 0x01, 3)}   # line, column byte, shift
OWE_AT = 40                     # the asm's v_owe: what the hooks owe the game, 8 T each
COPY_STEPS = (0x9459, 0x9461)    # not-address: operands of the game's copy: back to the line's start on the screen, on in the buffer
STACK_MAX = 48                  # bytes of stack a hook may use below the game's SP


def _np():
    import numpy
    return numpy


def _flat(banks):
    return bytearray(banks[5]) + banks[2] + banks[0]


def _peek(mem, a, n=1):
    """n bytes at a (48K mode: banks 5, 2, 0) of a replay's memory."""
    bank = mem.banks[(5, 2, 0)[(a - BASE_AT) >> 14]]
    return bank[a & 0x3FFF:(a & 0x3FFF) + n]


def _word(mem, a):
    d = _peek(mem, a, 2)
    return d[0] + 256 * d[1]


CMP = hooklib.CMP                                # what every compare of the registers looks at


class Next(hooklib.NextModel):
    """hooklib's Next with the memory slots the hooks page: 0 (a page of the second buffer or screen), 2 (the state page) and 5 (figures, second screen)."""

    HOME = {0: 0xFF, 2: 10, 5: 5}               # not-address: slot: page, as the game has them

    def __init__(self, sim, patch, **k):
        half = bytes(PAGE)
        self.pages = {BUF_PAGE + i: bytearray(half) for i in range(3)}
        self.pages.update({SCR_PAGE + i: bytearray(half) for i in range(3)})
        self.pages[ST_PAGE] = bytearray(patch.state0)
        self.pages.update({FIG_PAGE + i: bytearray(patch.figures[i * PAGE:(i + 1) * PAGE]) for i in range(FIG_PAGES)})
        self.slots = dict(self.HOME)
        self.kept = {}
        hooklib.NextModel.__init__(self, sim, **k)
        self.frozen = 0                             # no interrupt falls into an event: the line stands, so no hook finds one held off

    def fresh(self, flat):
        """Another event: the machine's 64K are replaced; what the hooks keep stays."""
        self.sim.memory[:] = flat
        self.slots = dict(self.HOME)
        self.kept = {}
        self.events.clear()

    def nextreg(self, reg, v):
        hooklib.NextModel.nextreg(self, reg, v)
        if reg not in (0x50, 0x52, 0x55):       # not-address: NextReg numbers
            return
        s = reg - 0x50                          # not-address: NextReg number
        at, old = s * PAGE, self.slots[s]
        if old == v:
            return
        now = self.sim.memory[at:at + PAGE]
        if old in self.pages:
            self.pages[old][:] = now
        else:
            self.kept[(s, old)] = now
        self.sim.memory[at:at + PAGE] = self.pages[v] if v in self.pages else self.kept.pop((s, v))
        self.slots[s] = v

    def load(self, other):
        """A copy of another Next's state (unit cases)."""
        for k, v in other['pages'].items():
            self.pages[k][:] = v
        self.attrs[:] = [list(a) for a in other['attrs']]
        self.pattern[:] = other['pattern']
        self.nr = dict(other['nr'])
        self._shown = None

    def save(self):
        return dict(pages={k: bytes(v) for k, v in self.pages.items()}, attrs=[list(a) for a in self.attrs],
                    pattern=bytes(self.pattern), nr=dict(self.nr))


class Pair:
    """The two machines of the differential test."""

    def __init__(self, patch, speed=0):
        from .build import rom48
        from .sk import _rw_simulator
        Sim = _rw_simulator()
        rom = bytes(rom48())
        self.patch = patch
        self.rom_o = rom
        self.rom_p = rom[:PAGE] + patch.page
        # No interrupt falls into an event, so the interrupt line is never down: with SkoolKit's own window (the first 32 T
        # of a frame) every LD A,I in it would read "off", also the second one, which no machine does. An interrupt accepted
        # at the first read is a unit case of its own (run: accept).
        self.so = Sim(bytearray(0x10000), {}, config={'int_active': 0})     # not-address: 64K
        self.sp_ = Sim(bytearray(0x10000), {}, config={'int_active': 0})    # not-address: 64K
        self.nx = Next(self.sp_, patch, speed=speed)

    def run(self, sim, exits, limit=2000000, accept=False):     # not-address: instruction budget
        """accept: an interrupt is taken at the end of the first LD A,I: it reads "off" though interrupts are on."""
        R, ops, mem = sim.registers, sim.opcodes, sim.memory
        sp = low = R[12]
        for _ in range(limit):
            if accept and mem[R[24]] == 0xED and mem[R[24] + 1] == 0x57:    # not-address: LD A,I
                accept = False
                ops[0xED]()                     # not-address: opcode
                R[1] &= 0xFB                    # not-address: P/V
                continue
            ops[mem[R[24]]]()
            if R[12] < low:
                low = R[12]
            if (R[24], R[12]) in exits:
                return sp - low
        return None

    def event(self, kind, R, ram, speed=None, accept=False):
        """One hooked place from one state. -> (faults, the original's 48K after, took a figure ball)."""
        np = _np()
        f = []
        pc, sp = R[24], R[12]
        flat = bytearray(self.rom_o) + ram
        pat = bytearray(self.rom_p) + ram
        for a, old, new in self.patch.sites:
            pat[a:a + len(new)] = new
        nx = self.nx
        nx.fresh(pat)
        if speed is not None:
            nx.nr[7] = speed
        was = nx.nr[7] & 3
        so, sm = self.so, self.sp_
        so.memory[:] = flat
        so.registers[:] = R
        sm.registers[:] = R
        nx.t_last = sm.registers[25]
        figure = False
        if kind == 'ball':
            ret = flat[sp] + 256 * flat[sp + 1]
            exits = {(ret, sp + 2), (PLOT_LOOP, sp)}
        else:
            join = pc + JOIN[kind]
            exits = {(join, {'open': sp - 4, 'copy': sp + 2}.get(kind, sp))}
        try:
            depth = self.run(sm, exits, accept=accept)
        except Exception as e:                  # a model failure is a failure of the case
            return ['patched code raised %s %s' % (type(e).__name__, str(e)[:80])], None, False
        if depth is None:
            return ['patched code did not come back (PC %04X)' % sm.registers[24]], None, False
        at = (sm.registers[24], sm.registers[12])
        if self.run(so, {at}) is None:
            return ['original did not reach the join %04X' % at[0]], None, False
        figure = kind == 'ball' and at[1] == sp + 2
        ro, rp = so.registers, sm.registers
        diff = [i for i in CMP if ro[i] != rp[i]]
        if diff:
            f.append(('registers differ', tuple(diff), [ro[i] for i in diff], [rp[i] for i in diff]))
        if nx.slots != nx.HOME:
            f.append(('memory slots not put back', dict(nx.slots)))
        if nx.nr[7] & 3 != was:
            f.append(('speed not restored', nx.nr[7] & 3, was))
        if depth > STACK_MAX:
            f.append(('stack deeper than allowed', depth))
        self.depth = max(getattr(self, 'depth', 0), depth)
        om = np.frombuffer(bytes(so.memory), np.uint8)
        pm = np.frombuffer(bytes(sm.memory), np.uint8)
        d = om != pm
        d[:BASE_AT] = False
        for a, old, new in self.patch.sites:
            d[a:a + len(new)] = False
        d[at[1] - STACK_MAX:at[1]] = False      # below the game's SP at the join: nothing lives there
        if figure:                              # the plot the hook leaves out
            h, w = int(om[PLOT_LOOP + 1]), int(om[PLOT_LOOP + 2])
            place = S('local.entry.place')
            hl = VIEW + ACROSS * int(om[place]) + int(om[place + 1])
            for r in range(h):
                d[hl + 32 * r:hl + 32 * r + w] = False
        if d.any():
            q = np.nonzero(d)[0]
            f.append(('memory differs', len(q), ['%04X' % a for a in q[:6]]))
        return f, bytearray(om[BASE_AT:].tobytes()), figure


def layer(nx):
    """The sprites on show: palette index a dot of the 256 x 192 paper."""
    np = _np()
    out = np.zeros((LINES, 256), np.uint8)
    for a in nx.attrs:
        if not a[3] & 0x80:
            continue
        x, y, slot = (a[0] | (a[2] & 1) << 8) - 32, a[1] - 32, a[3] & 63
        if not (a[3] & 0x40 and a[4] & 0x80):
            raise ValueError('a sprite that is not 4-bit')
        at = slot * 256 + 128 * (a[4] >> 6 & 1)
        d = np.frombuffer(bytes(nx.pattern[at:at + 128]), np.uint8).reshape(16, 8)
        px = np.empty((16, 16), np.uint8)
        px[:, 0::2], px[:, 1::2] = d >> 4, d & 15
        x0, x1, y0, y1 = max(x, 0), min(x + 16, 256), max(y, 0), min(y + 16, LINES)
        if x0 < x1 and y0 < y1:
            part = px[y0 - y:y1 - y, x0 - x:x1 - x]
            np.copyto(out[y0:y1, x0:x1], part, where=part != 0)
    return out


class Screen:
    """The game's buffer and screen with the balls apart. CL = buffer without figures; IN/OW = the balls' ink and owner as
    the original plots them; IX = the palette index the sprites must show. SC, SI, SO, SX: the same on the screen."""

    def __init__(self, table):
        np = _np()
        self.table = table                      # 4 kinds x (body, inside, outline)
        n = LINES * 256
        self.cl = np.zeros(LINES * ACROSS, np.uint8)
        self.base = self.cl.copy()
        self.ni = np.zeros(n, np.uint8)
        self.ow, self.ix = self.ni.copy(), self.ni.copy()
        self.sc = np.zeros((LINES, 256), np.uint8)
        self.si, self.so, self.sx = self.sc.copy(), self.sc.copy(), self.sc.copy()
        a = np.arange(LINES)
        self.row = ((a & 0xC0) << 5 | (a & 7) << 8 | (a & 0x38) << 2)     # not-address: screen address bits
        self.kept = []
        self.type, self.place, self.who = 0, 0, ''
        self.bobby, self.others = None, []
        self.built, self.inpass, self.opening = 1, 0, 0
        self.stat = collections.Counter()

    def screen(self, mem):
        np = _np()
        b = np.frombuffer(bytes(mem.banks[5][:0x1800]), np.uint8)      # not-address: the pixels
        return np.unpackbits(b[self.row[:, None] + np.arange(ACROSS)], axis=1)

    def buffer(self, mem):
        return _np().frombuffer(bytes(_peek(mem, VIEW, LINES * ACROSS)), _np().uint8)

    def dots(self, hl, mask):
        """-> linear dot numbers of a rows x bytes x 8 mask placed at buffer address hl, and where they are inside."""
        np = _np()
        h, w, _ = mask.shape
        byte = (hl - VIEW) + np.arange(h)[:, None] * ACROSS + np.arange(w)[None, :]
        dot = byte[:, :, None] * 8 + np.arange(8)
        return dot, (dot >= 0) & (dot < LINES * 256)

    def scenery(self, hl, ink, mask):
        np = _np()
        h, w = ink.shape
        byte = (hl - VIEW) + np.arange(h)[:, None] * ACROSS + np.arange(w)[None, :]
        ok = (byte >= 0) & (byte < LINES * ACROSS)
        if ((hl - VIEW) % ACROSS) + w > ACROSS:
            self.stat['scenery over the right edge'] += 1
        self.cl[byte[ok]] = self.cl[byte[ok]] & ~mask[ok] | ink[ok]
        s = np.unpackbits((ink | mask)[:, :, None], axis=2) == 1
        dot, ok = self.dots(hl, s)
        self.ow[dot[s & ok]] = 0
        self.ix[dot[s & ok]] = 0

    def ball(self, hl, ink, mask, kind):
        """A ball or mark of kind 0-3 plotted at hl (rows x bytes of the shifted ink and mask)."""
        np = _np()
        h, w = ink.shape
        solid = np.zeros((h + 2, w * 8 + 2), bool)
        inky = solid.copy()
        solid[1:-1, 1:-1] = np.unpackbits((ink | mask)[:, :, None], axis=2).reshape(h, -1)
        inky[1:-1, 1:-1] = np.unpackbits(ink[:, :, None], axis=2).reshape(h, -1)
        up, down, left, right = (np.roll(solid, d, a) for d, a in ((1, 0), (-1, 0), (1, 1), (-1, 1)))
        inner = solid & up & down & left & right
        added = ~solid & (up | down | left | right) if kind == 3 else solid & False
        body, inside, edge = self.table[kind]
        ix = np.zeros(solid.shape, np.uint8)
        ix[solid & ~inky] = body
        ix[inky & inner] = inside
        ix[(inky & ~inner) | added] = edge
        x0 = (hl - VIEW) % ACROSS * 8
        y0 = (hl - VIEW) // ACROSS
        ys, xs = np.nonzero(solid | added)
        for y, x, v, own in zip(y0 + ys - 1, x0 + xs - 1, ix[ys, xs], solid[ys, xs]):
            linear = y * 256 + x
            if 0 <= x < 256:
                pass
            elif not own:
                continue                        # the added outline does not go round to the next line
            if not 0 <= linear < LINES * 256:
                self.stat['dots of a figure outside the buffer'] += 1
                continue
            if x >= 256 or x < 0:
                self.stat['dots of a figure over a side edge'] += 1
            if own:
                self.ow[linear] = kind + 1
                self.ni[linear] = inky[y - y0 + 1, x - x0 + 1]
            self.ix[linear] = v

    def see(self, what, mem, R):
        """An observed place of the original."""
        np = _np()
        hl = R[7] + 256 * R[6]
        if what == 'begin':
            v = self.buffer(mem)
            if not self.built and (v != self.base).any():
                self.stat['buffer not clean at a pass'] += 1
                self.stat['bytes not clean'] += int((v != self.base).sum())
            self.base[:] = v
            self.cl[:] = v
            self.ow[:] = 0
            self.ix[:] = 0
            self.kept = []
            self.built, self.inpass = 0, 1
        elif what == 'kept':
            self.kept.append((R[5] + 256 * R[4] - VIEW, R[2], R[3]))
        elif what == 'built':
            self.built = 1
            self.ow[:] = 0                      # the game's buffer is wiped: its figures with it
            self.ix[:] = 0
        elif what in ('bobby', 'other'):
            self.who = what
            if what == 'bobby':
                self.bobby, self.others = None, []
        elif what == 'entry':
            de = R[5] + 256 * R[4]
            if _peek(mem, 0xFE2F)[0] != 0x6B:   # not-address: the question mark's own entry
                if self.who == 'bobby':
                    self.bobby = de
                else:
                    self.others.append(de)
        elif what == 'type':
            self.type, self.place = R[0], R[5] + 256 * R[4]
        elif what == 'scenery' and self.inpass:
            de = R[5] + 256 * R[4]
            d = np.frombuffer(bytes(_peek(mem, de, 256)), np.uint8)
            self.scenery(hl, d[:128].reshape(32, 4), d[128:].reshape(32, 4))
            self.stat['scenery pictures'] += 1
        elif what == 'plot' and self.inpass:
            self.plot(mem, hl)
        elif what == 'copyfrom':
            e, q = self.cl.copy(), self.base
            for a, h, w in self.kept:
                for k in range(h):
                    g = slice(max(a + ACROSS * k, 0), max(a + ACROSS * k + w, 0))
                    e[g] = q[g]
            self.base = e
            self.inpass = 0
        elif what == 'cell':
            a = hl - VIEW
            d, w = R[5] + 256 * R[4], _peek(mem, 0x9454)[0]      # not-address: the width the copier was given
            y = self.line_of(d & 0xFFE0)     # not-address: a mask / the model's own address
            x = d & 31
            sy, sx = divmod(a, ACROSS)
            if y is None or sx < 0 or sx + w > ACROSS or x + w > ACROSS or not 0 <= sy <= LINES - 8 or y > LINES - 8:
                self.stat['odd copy'] += 1
                return
            if (sy, sx) != (y, x):
                self.stat['shifted copy'] += 1
            self.stat['rectangle lines copied'] += 8
            self.copyrect(y, x, sy, sx, 8, w)
        elif what == 'opencell':
            a = R[5] + 256 * R[4] - VIEW
            y = self.line_of(hl & 0xFFE0)     # not-address: a mask / the model's own address
            x = hl & 31
            sy, sx = divmod(a, ACROSS)
            if (sy, sx) != (y, x):
                self.stat['shifted cell'] += 1
            col = np.frombuffer(bytes(_peek(mem, VIEW + a + ACROSS * i)[0] for i in range(8)), np.uint8)
            self.sc[y:y + 8, x * 8:x * 8 + 8] = np.unpackbits(col[:, None], axis=1)
            if not self.opening:
                self.opening = 1
                self.stat['rooms opened'] += 1
                self.stat['rooms opened over figures'] += bool(self.so.any())
                self.stat['rooms opened inside a pass'] += self.inpass
            self.so[y:y + 8, x * 8:x * 8 + 8] = 0
            self.sx[y:y + 8, x * 8:x * 8 + 8] = 0
            return y, x
        elif what == 'opened':
            self.opening = 0
            self.so[:] = 0
            self.sx[:] = 0
        elif what in ('digits', 'tag'):
            b = self.screen(mem)
            r = slice(160, LINES) if what == 'digits' else slice(0, 72)
            self.sc[r] = np.where(self.so[r] > 0, self.sc[r], b[r])

    def copyrect(self, y, x, sy, sx, rows, w):
        """A rectangle of the buffer (sy, byte sx) goes to the screen (y, byte x)."""
        np = _np()
        self.sc[y:y + rows, x * 8:(x + w) * 8] = np.unpackbits(
            self.cl.reshape(LINES, ACROSS)[sy:sy + rows, sx:sx + w], axis=1)
        for dst, src in ((self.si, self.ni), (self.so, self.ow), (self.sx, self.ix)):
            dst[y:y + rows, x * 8:(x + w) * 8] = src.reshape(LINES, 256)[sy:sy + rows, sx * 8:(sx + w) * 8]

    def line_of(self, addr):
        a = addr - BASE_AT
        y = (a >> 5 & 0xC0) | (a >> 8 & 7) | (a >> 2 & 0x38)    # not-address: screen address bits
        return y if 0 <= a < 0x1800 else None                   # not-address: the pixels

    def kind(self):
        """The kind of the ball being plotted (design: kinds.py), None for one of the panel's."""
        typ, pic = self.type, self._pic
        if typ == 0 and self._panel:
            return None
        if typ & 63 == 10 and pic != 0xFF:
            return -1
        if pic < 0x20:
            return 0
        if pic < 0x40 or pic == 0xFF:           # a brother's pictures, worn by a stunned Bobby too; crushed: anybody
            mine = self.place == self.bobby
            self.stat['stunned Bobby'] += mine and pic != 0xFF
            self.stat['crushed Bobby' if mine else 'crushed brother'] += pic == 0xFF
            self.stat['crushed at no known place'] += pic == 0xFF and not mine and self.place not in self.others
            return 0 if mine else 1
        if pic < 0x60:
            return 2
        return 3 if pic in (0x6B, 0x6D) else -1

    def plot(self, mem, hl):
        np = _np()
        h, w = _peek(mem, PLOT_LOOP + 1, 2)
        place = _peek(mem, S('local.entry.place'), 2)
        self._pic = _peek(mem, S('local.entry.picture'))[0]
        self._panel = (place[0], place[1], _peek(mem, S('local.entry.shift'))[0]) in PANEL
        k = self.kind()
        self.figure = k is not None
        ink = np.frombuffer(bytes(_peek(mem, S('local.shift.buffer'), w * h)), np.uint8).reshape(h, w)
        mask = np.frombuffer(bytes(_peek(mem, S('local.mask.buffer'), w * h)), np.uint8).reshape(h, w)
        if k is None:
            self.stat['panel balls'] += 1
            self.scenery(hl, ink, mask)
            return
        if k < 0:
            self.stat['unknown picture %02X type %02X' % (self._pic, self.type)] += 1
            k = 3
        self.stat['figure ' + KINDS[k]] += 1
        self.stat['highest column byte'] = max(self.stat['highest column byte'], (hl - VIEW) % ACROSS)
        self.stat['highest line'] = max(self.stat['highest line'], (hl - VIEW) // ACROSS)
        col = (hl - VIEW) % ACROSS
        self.stat['figures at column byte 0'] += col == 0
        self.stat['figures past the right edge'] += col + w > ACROSS
        self.ball(hl, ink, mask, k)

    def faults(self, mem, nx):
        """After a pass: the original's screen against the model, the sprites against the model's balls."""
        np = _np()
        f = []
        s = self.screen(mem)
        want = np.where(self.so > 0, self.si, self.sc)
        d = s != want
        if d.any():
            ys, xs = np.nonzero(d)
            f.append(('the screen is not the scenery plus the balls', int(d.sum()), (int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max()))))
            self.sc[d] = s[d]
            self.so[d] = 0
        lay = layer(nx)
        d = lay != self.sx
        if d.any():
            ys, xs = np.nonzero(d)
            f.append(('the sprites are not the balls', int(d.sum()), (int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())),
                      'want %s got %s' % (sorted(set(self.sx[d].tolist())), sorted(set(lay[d].tolist())))))
        return f, lay


def _table(patch):
    """The colours the build must show, from the design (never from the build's own table)."""
    return [(b, i, e if patch.outline else 0) for b, i, e in (ROLE_ENTRIES[k] for k in KINDS)]


class Checker:
    """The verifier over any source of (pc, simulator) events: a recording or a forced free run."""

    def __init__(self, patch, collect=0, speed=0):
        self.pair = Pair(patch, speed)
        self.model = Screen(_table(patch))
        self.c = collections.Counter()
        self.ex = collections.defaultdict(list)
        self.states, self.collect = [], collect
        self.first = True
        self.frame = 0

    def fail(self, k, info=()):
        self.c[k + '!'] += 1
        if len(self.ex[k]) < 6:
            self.ex[k].append((self.frame,) + tuple(info))

    def on_pc(self, pc, sim):
        np = _np()
        mem, m, pair = sim.memory, self.model, self.pair
        if self.first:
            self.first = False
            m.sc[:] = m.screen(mem)
        what, kind = OBS.get(pc), HOOKPC.get(pc)
        cell = None
        if what and what != 'copied':
            cell = m.see(what, mem, sim.registers)
        if what == 'plot' and m.inpass and m.figure != self.taken:
            self.fail('ball: %s' % ('a figure was left to the game' if m.figure else 'a panel ball was taken'), (m.type, m._pic))
        if kind:
            R = list(sim.registers)
            ram = _flat(mem.banks)
            if kind == 'ball' and self.collect and m.inpass and self.c['states ' + str(m.type)] < self.collect:
                self.c['states ' + str(m.type)] += 1
                self.states.append((kind, R, bytes(ram), pair.nx.save()))
            elif self.collect and kind != 'ball' and self.c['states ' + kind] < self.collect and (kind != 'open' or layer(pair.nx).any()):
                self.c['states ' + kind] += 1
                self.states.append((kind, R, bytes(ram), pair.nx.save()))
            nboxes = pair.nx.pages[ST_PAGE][1]
            shown = pair.nx.c['upload into a shown pattern!']
            fl, after, figure = pair.event(kind, R, ram)
            self.c['event ' + kind] += 1
            self.c['figure balls taken'] += figure
            self.taken = figure
            for x in fl:
                self.fail('%s: %s' % (kind, x[0] if isinstance(x, tuple) else x), x[1:] if isinstance(x, tuple) else ())
            if pair.nx.c['upload into a shown pattern!'] > shown:
                self.fail('%s: a pattern on show was written' % kind)
            if kind == 'end':
                lay = None
                fl, lay = m.faults(mem, pair.nx)
                for x in fl:
                    self.fail(x[0], x[1:])
                self.c['passes compared'] += 1
                self.c['passes with sprites'] += bool(lay.any())
                self.c['figure dots compared'] += int((m.sx > 0).sum())
                self.c['visible cells checked'] += int(m.sx.reshape(24, 8, 32, 8).any(axis=(1, 3)).sum())     # not-address: cells
                self.c['most sprites'] = max(self.c['most sprites'], sum(1 for a in pair.nx.attrs if a[3] & 0x80))
                self.c['most boxes'] = max(self.c['most boxes'], pair.nx.pages[ST_PAGE][2])     # the asm's v_nold
                for i in np.unique(lay[lay > 0]).tolist():
                    self.c['dots of palette entry %d' % i] += 1
            elif kind == 'open':
                if cell:
                    y, x = cell
                    if any(a[3] & 0x80 for a in pair.nx.attrs):
                        left = layer(pair.nx)[y:y + 8, x * 8:x * 8 + 8]
                        self.c['cells opened with sprites on'] += 1
                        if left.any():
                            self.fail('open: a figure stays on an opened cell', (x, y, int((left > 0).sum()), 'boxes %d' % nboxes))
            elif kind == 'hide':
                lay = layer(pair.nx)
                if (lay != m.sx).any():
                    self.fail('hide: the sprites are not what the screen shows', (int((lay != m.sx).sum()), int((m.sx > 0).sum())))
                self.c['hides'] += 1
                self.c['hides over figures'] += bool((m.sx > 0).any())
        if what == 'opened':
            if layer(pair.nx).any():
                self.fail('open: figures left after the whole room', (int((layer(pair.nx) > 0).sum()),))

    def on_frame(self, sim=None):
        self.frame += 1

    def result(self):
        c = self.c
        c['frames'] = self.frame
        c['deepest stack'] = getattr(self.pair, 'depth', 0)
        for k, v in self.model.stat.items():
            c[k] = v
        for k in ('buffer not clean at a pass', 'odd copy', 'shifted copy', 'shifted cell'):
            if c[k]:
                c[k + '!'] = c[k]
        for k in list(c):
            if k.startswith(('unknown picture', 'crushed at no known')) and c[k]:
                c[k + '!'] = c[k]
        return c, dict(self.ex)


def verify(patch, rzx_path, stop=None, collect=0, progress=None, windows=None):
    """Replay the original; see the head of this part. -> (Counter, examples[, states]); failures end in '!'.
    windows: [(first frame, last frame)]: compare only there. A window begins when the first room after its first frame has
    opened: no figure is on the screen then, so the hooks may start from nothing."""
    from . import rzx as RZ
    if windows:
        return _verify_windows(patch, rzx_path, windows, collect)
    chk = Checker(patch, collect)

    def frame_end(sim):
        chk.on_frame()
        if progress and not chk.frame % 2000:       # not-address: frames between progress lines
            progress(chk.frame, chk.c)
    n, err = RZ.trace(rzx_path, PCS, chk.on_pc, stop=stop, on_frame_end=frame_end)
    chk.frame = n
    if err:
        chk.fail('replay stopped', (err,))
    c, ex = chk.result()
    return (c, ex, chk.states) if collect else (c, ex)


def _verify_windows(patch, rzx_path, windows, collect):
    from . import rzx as RZ
    left, frame, chk, live = sorted(windows), [0], [None], [False]
    total, examples, states = collections.Counter(), collections.defaultdict(list), []

    def close():
        if chk[0]:
            c, ex = chk[0].result()
            c['windows never begun!'] += not live[0]
            high = {k: max(total[k], v) for k, v in c.items() if k.startswith(('deepest', 'most', 'highest'))}
            total.update(+c)
            total.update({k: v - total[k] for k, v in high.items()})
            total['frames'] -= c['frames']          # the frame number, not a count
            for k, v in ex.items():
                examples[k] += v
            states.extend(chk[0].states)
        chk[0], live[0] = None, False

    def on_pc(pc, sim):
        if chk[0] is None:
            if not left or frame[0] < left[0][0]:
                return
            chk[0] = Checker(patch, collect)
        k = chk[0]
        if live[0]:
            return k.on_pc(pc, sim)
        what = OBS.get(pc)
        if what and what != 'copied':
            if k.first:
                k.first = False
                k.model.sc[:] = k.model.screen(sim.memory)
            k.model.see(what, sim.memory, sim.registers)
        if what == 'opened':
            k.model.sc[:] = k.model.screen(sim.memory)
            live[0] = True
            examples['windows begin at frame'].append(frame[0])

    def frame_end(sim):
        frame[0] += 1
        if chk[0]:
            chk[0].frame = frame[0]
            total['frames in windows'] += live[0]
            if frame[0] >= left[0][1]:
                left.pop(0)
                close()
    n, err = RZ.trace(rzx_path, PCS, on_pc, stop=max(b for a, b in windows) + 1, on_frame_end=frame_end)
    close()
    if err:
        total['replay stopped!'] += 1
        examples['replay stopped'].append((err,))
    return (total, dict(examples), states) if collect else (total, dict(examples))


# ---- unit cases and broken builds --------------------------------------------------------------------------------------

UNIT_PICTURES = (0x00, 0x20, 0x40, 0x6B)     # not-address: Bobby, a brother, an evil bearing, the question mark
UNIT_LINES = (0, 80, 160, 176, 182, 191)
UNIT_COLS = (0, 1, 12, 28, 29, 30, 31)
PANEL_LIST = sorted(PANEL)


class Case:
    """One unit case: a machine of its own, started from a game state inside a pass, and the model beside it."""

    def __init__(self, patch, state, speed=0, pair=None):
        _, self.R0, ram, _ = state
        self.pair = pair or Pair(patch)
        nx = self.pair.nx
        for k, v in nx.pages.items():
            if k < FIG_PAGE:
                v[:] = patch.state0 if k == ST_PAGE else bytes(PAGE)
        nx.attrs[:] = [[0] * 5 for _ in range(128)]
        nx.pattern[:] = bytes(16384)                # not-address: the size of the pattern memory
        nx._shown = None
        nx.nr = {7: speed}
        nx.pages[ST_PAGE][0] = 1                    # inside a pass (the asm's v_inpass)
        self.ram = bytearray(ram)
        self.model = Screen(_table(patch))
        self.speed = speed
        self.faults = []
        self.copies = 0

    def poke(self, a, *values):
        self.ram[a - BASE_AT:a - BASE_AT + len(values)] = bytes(values)

    def peek(self, a, n=1):
        return self.ram[a - BASE_AT:a - BASE_AT + n]

    def regs(self, pc, sp, push=(), **r):
        R = list(self.R0)
        for w in push:
            sp -= 2
            self.poke(sp, w & 255, w >> 8)
        R[12], R[24] = sp, pc
        for k, v in r.items():
            h, l = {'bc': (2, 3), 'de': (4, 5), 'hl': (6, 7)}[k]
            R[h], R[l] = v >> 8, v & 255
        R[26] = 0                                   # interrupts off: none falls into a case
        return R

    def event(self, kind, R, what=''):
        fl, after, figure = self.pair.event(kind, R, bytes(self.ram), speed=self.speed)
        for x in fl:
            self.faults.append('%s %s: %s' % (kind, what, x[0] if isinstance(x, tuple) else x))
        if after is not None:
            self.ram = after
        return figure

    def ball(self, pic, line, col, shift, bob=None, what=''):
        """The game's own plotter, from its entry, called as the draw list calls it. -> figure taken, kind."""
        place = S('local.entry.place')
        self.poke(place, line, col)
        self.poke(S('local.entry.shift'), shift)
        self.poke(PICTURES, pic)
        if bob is not None:
            st = self.pair.nx.pages[ST_PAGE]
            st[4], st[5] = bob                      # the asm's v_bob: line, column in dots
        sp = self.R0[12]
        R = self.regs(PLOTTER, sp, push=(S('local.plot.return'),))
        figure = self.event('ball', R, what)
        h, w = self.peek(PLOT_LOOP + 1, 2)
        ink = _np().frombuffer(bytes(self.peek(SHIFT_AT, w * h)), _np().uint8).reshape(h, w)
        mask = _np().frombuffer(bytes(self.peek(MASK_AT, w * h)), _np().uint8).reshape(h, w)
        return figure, h, w, ink, mask

    def crushed(self, pic, line, x, bob, what=''):
        """A crushed ball, plotted by the game's own walk over a draw list of one entry of type 10: other caller, 4 bytes
        wide, up to 2 lines lower than its entry. pic 10-14: the stages. -> figure taken, buffer address, ink, mask."""
        self.poke(S('local.draw.list'), 1, 0x60, pic, line, x, 10)
        self.pair.nx.pages[ST_PAGE][4:6] = bytes(bob)           # the asm's v_bob
        so, sp = self.pair.so, self.R0[12]
        stop = S('local.plot.return')                           # any address the walk does not reach
        so.memory[:] = bytearray(self.pair.rom_o) + self.ram
        so.registers[:] = self.regs(S('local.list.walk'), sp, push=(stop,))
        so.memory[sp - 2:sp] = stop.to_bytes(2, 'little')
        q = sp - 10                                             # list pointer, count, two returns, the caller's
        if self.pair.run(so, {(S('local.ball.plot'), q)}) is None:
            raise ValueError('the walk does not plot the crushed ball')
        self.ram = bytearray(so.memory[BASE_AT:])
        figure = self.event('ball', list(so.registers), what)
        h, w = self.peek(PLOT_LOOP + 1, 2)
        ink = _np().frombuffer(bytes(self.peek(SHIFT_AT, w * h)), _np().uint8).reshape(h, w)
        mask = _np().frombuffer(bytes(self.peek(MASK_AT, w * h)), _np().uint8).reshape(h, w)
        y, col = self.peek(S('local.entry.place'), 2)
        if self.pair.run(so, {(stop, sp)}) is None:             # the game puts its plotter back
            raise ValueError('the walk does not end')
        self.ram = bytearray(so.memory[BASE_AT:])
        return figure, VIEW + y * ACROSS + col, ink, mask

    def copy(self, line, col, rows=3, w=3):
        """One rectangle to the screen, as the copier starts it. The game clips: it never passes the line's end."""
        line = min(line, LINES - 8 * rows)
        w = min(w, ACROSS - col)
        self.poke(S('local.copy.rows'), rows)
        self.poke(S('local.copy.width'), w)
        self.poke(COPY_STEPS[0], 256 - w)           # the two steps the game makes from the width before it copies
        self.poke(COPY_STEPS[1], ACROSS - w)
        self.copies += 1                            # nothing, a part or all of the copy is the hook's
        self.pair.nx.pages[ST_PAGE][OWE_AT:OWE_AT + 2] = (0, 300, 3000)[(self.copies + line // 8 + col) % 3].to_bytes(2, 'little')
        off = line * ACROSS + col
        scr = BASE_AT + ((line & 0xC0) << 5 | (line & 7) << 8 | (line & 0x38) << 2 | col)     # not-address: screen address bits
        R = self.regs(S('local.copy.rect'), self.R0[12], push=(scr,), hl=VIEW, de=off)
        self.event('copy', R, 'line %d col %d' % (line, col))
        self.model.copyrect(line, col, line, col, 8 * rows, w)

    def end(self):
        self.event('end', self.regs(S('local.copy.done'), self.R0[12]))

    def compare(self, what):
        np = _np()
        lay = layer(self.pair.nx)
        d = lay != self.model.sx
        if d.any():
            ys, xs = np.nonzero(d)
            self.faults.append('sprites %s: %d dots differ, x %d-%d y %d-%d, want %s got %s' % (
                what, d.sum(), xs.min(), xs.max(), ys.min(), ys.max(),
                sorted(set(self.model.sx[d].tolist())), sorted(set(lay[d].tolist()))))
        if self.pair.nx.c['upload into a shown pattern!']:
            self.faults.append('%s: a pattern on show was written' % what)
            self.pair.nx.c['upload into a shown pattern!'] = 0


class Enough(Exception):
    """A broken build has shown itself."""


def unit_tests(patch, states, enough=None):
    """Cases through the game's own ball plotter (every shift, all four edges), the kinds by picture and place, the panel,
    scenery over a ball, an opened room, the ending, every speed; and each collected state again at every speed.
    -> Counter, failures end in '!'."""
    c = collections.Counter()
    try:
        _unit_cases(patch, states, enough, c)
    except Enough:
        c['cut short: enough failures'] += 1
    return c


def _unit_cases(patch, states, enough, c):
    pair = Pair(patch)
    state = next(s for s in states if s[0] == 'ball')
    np = _np()

    def done(name, case):
        c['cases'] += 1
        c['cases ' + name] += 1
        for f in case.faults:
            key = '%s: %s!' % (name, f.split(':')[0])
            c[key] += 1
            EXAMPLES.setdefault(key, '%s' % f)
        if enough and sum(v for k, v in c.items() if k.endswith('!')) >= enough:
            raise Enough

    def plot_and_show(case, pic, line, col, shift, kind, bob=None, what=''):
        if pic == 0xFF:
            figure, hl, ink, mask = case.crushed(12, line, col * 8 + shift, bob, what)
            if not figure:
                case.faults.append('crushed %s: the game plotted a figure itself' % what)
            case.model.ball(hl, ink, mask, kind)
            return
        figure, h, w, ink, mask = case.ball(pic, line, col, shift, bob=bob, what=what)
        if not figure:
            case.faults.append('ball %s: the game plotted a figure itself' % what)
        case.model.ball(VIEW + line * ACROSS + col, ink, mask, kind)

    for pic, kind in zip(UNIT_PICTURES, range(4)):
        for shift in range(8):
            for line, col in [(80, 12)] + [(a, 12) for a in UNIT_LINES if a != 80] + [(80, b) for b in UNIT_COLS if b != 12]:
                if pic != UNIT_PICTURES[0] and shift not in (0, 3, 7):
                    continue
                k = Case(patch, state, speed=(shift + line + col) % 4, pair=pair)
                k.pair.nx.pages[ST_PAGE][0] = 1
                bob = (0, 0)
                plot_and_show(k, pic, line, col, shift, kind, bob=bob, what='pic %02X shift %d at %d,%d' % (pic, shift, line, col))
                k.copy(line, col)
                k.end()
                k.compare('pic %02X shift %d at %d,%d' % (pic, shift, line, col))
                done('plotter', k)
    # the panel's five places stay on the ULA; a line away is a figure
    for line, col, shift in PANEL_LIST:
        k = Case(patch, state, pair=pair)
        figure, h, w, ink, mask = k.ball(0x00, line, col, shift)
        if figure:
            k.faults.append('panel: a panel ball was taken as a figure')
        k.copy(line, col)
        k.end()
        k.compare('panel %d,%d' % (line, col))
        done('panel', k)
        k = Case(patch, state, pair=pair)
        plot_and_show(k, 0x00, line - 1, col, shift, 0, what='beside the panel')
        k.copy(line - 1, col)
        k.end()
        k.compare('beside the panel')
        done('panel', k)
    # a crushed ball, every stage and shift, Bobby or a brother, by the game's own walk
    for pic in range(10, 15):
        for shift in range(8):
            for dy, dx, kind in ((0, 0, 0), (1, 0, 1), (0, 4, 1)):
                line, x = 80, 96 + shift
                k = Case(patch, state, speed=shift % 4, pair=pair)
                what = 'stage %d shift %d, Bobby\'s entry %d,%d on' % (pic, shift, dy, dx)
                figure, hl, ink, mask = k.crushed(pic, line, x, (line + dy, x + dx), what)
                if not figure:
                    k.faults.append('crushed %s: the game plotted a figure itself' % what)
                k.model.ball(hl, ink, mask, kind)
                k.copy(line - 8, 10, rows=5, w=7)
                k.end()
                k.compare('crushed %s' % what)
                done('crushed', k)
    # the pictures a stunned Bobby shares with his brothers: told by the place of his own entry
    for pic, typ4, dx, kind in ((0x25, 0, 0, 0), (0x25, 0, 1, 1)):
        line, col, shift = 80, 12, 3
        x = col * 8 + shift
        k = Case(patch, state, pair=pair)
        plot_and_show(k, pic, line, col, shift, kind, bob=(line, x + dx), what='pic %02X by place %d' % (pic, dx))
        k.copy(line, col)
        k.end()
        k.compare('pic %02X, Bobby\'s entry %d dots on' % (pic, dx))
        done('by place', k)
    # scenery plotted after a ball cuts it; a ball plotted after scenery lies on it
    for dy, dx, first in [(a, b, f) for a in (-20, -8, 0, 8) for b in (-2, 0, 1) for f in ('ball', 'scenery')]:
        for n in (0, 3, 23):                    # not-address: picture numbers
            line, col = 80, 12
            k = Case(patch, state, pair=pair)
            k.pair.nx.pages[ST_PAGE][1] = 0
            pic_at = 0x9A00 + 256 * n           # not-address: the 32 x 32 pictures, ink then mask
            d = np.frombuffer(bytes(k.peek(pic_at, 256)), np.uint8)
            where = VIEW + (line + dy) * ACROSS + col + dx
            if first == 'ball':
                plot_and_show(k, 0x00, line, col, 3, 0, what='under scenery')
            if first == 'scenery':              # a ball of this pass is there already, so the hook looks
                plot_and_show(k, 0x00, 8, 2, 0, 0, what='another ball')
            k.event('scen', k.regs(S('local.scenery.plot'), k.R0[12], hl=where, de=pic_at), 'picture %d' % n)
            k.model.scenery(where, d[:128].reshape(32, 4), d[128:].reshape(32, 4))
            if first == 'scenery':
                plot_and_show(k, 0x00, line, col, 3, 0, what='over scenery')
                k.copy(8, 2)
            k.copy(line - 8, col - 1, rows=4, w=5)
            k.end()
            k.compare('%s first, picture %d at %d,%d' % (first, n, dy, dx))
            done('scenery', k)
    # two figures of a pass one over the other, also across two pages of the buffer (lines 64 and 128), a crushed one among them,
    # then scenery over both
    for line in (57, 80, 119):
        for under, over in ((0x00, 0x25), (0x45, 0x6B), (0xFF, 0x03), (0x6D, 0xFF)):
            for dy, dx, shift in ((0, 0, 6), (5, 1, 1), (-7, -1, 4), (12, 0, 7)):
                k = Case(patch, state, pair=pair)
                for pic, y, x, s in ((under, line, 12, 2), (over, line + dy, 12 + dx, shift)):
                    kind = 1 if pic in (0x25, 0xFF) else 3 if pic in MARKS else pic // 32
                    plot_and_show(k, pic, y, x, s, kind, bob=(0, 0), what='%02X over %02X' % (over, under))
                if dy == 5:
                    pic_at = 0x9A00                 # not-address: the first 32 x 32 picture, ink then mask
                    d = np.frombuffer(bytes(k.peek(pic_at, 256)), np.uint8)
                    where = VIEW + (line - 20) * ACROSS + 13
                    k.event('scen', k.regs(S('local.scenery.plot'), k.R0[12], hl=where, de=pic_at), 'over two')
                    k.model.scenery(where, d[:128].reshape(32, 4), d[128:].reshape(32, 4))
                k.copy(line - line % 8 - 8, 10, rows=6, w=8)
                k.end()
                k.compare('%02X over %02X by %d,%d at line %d' % (over, under, dy, dx, line))
                done('two figures', k)
    # a new room opens cell by cell over figures: each cell takes its own dots off
    for line, col in ((80, 12), (17, 0), (176, 29)):
        k = Case(patch, state, pair=pair)
        plot_and_show(k, 0x00, line, col, 5, 0, what='before the room')
        k.copy(line, col)
        k.end()
        for row in range(min(line, 168) // 8, min(line, 168) // 8 + 3):
            for x in range(col, min(col + 3, ACROSS)):
                off = row * 8 * ACROSS + x
                scr = BASE_AT + ((row & 0x18) << 8 | (row & 7) << 5 | x)       # not-address: screen address bits
                k.event('open', k.regs(S('local.cell.open'), k.R0[12], hl=scr, de=VIEW + off), 'cell %d,%d' % (x, row))
                k.model.sx[row * 8:row * 8 + 8, x * 8:x * 8 + 8] = 0
                k.compare('cell %d,%d opened' % (x, row))
        done('opened room', k)
    # the ending wipes the game's buffer: what is on the screen stays until the cells are taken
    k = Case(patch, state, pair=pair)
    plot_and_show(k, 0x00, 80, 12, 0, 0)
    k.copy(80, 12)
    k.end()
    k.event('hide', k.regs(S('local.end.wipe'), k.R0[12]))
    k.compare('after the wipe')
    k.copy(80, 12)                              # a copy from the wiped buffer takes the figure off
    k.model.sx[:] = 0
    k.end()
    k.compare('copy after the wipe')
    done('ending', k)
    # a figure not in the list this pass keeps its sprite; one whose rectangle is restored loses it
    k = Case(patch, state, pair=pair)
    plot_and_show(k, 0x00, 80, 12, 0, 0)
    k.copy(80, 12)
    k.end()
    k.event('pass', k.regs(S('local.pass.begin'), k.R0[12]))
    k.model.ix[:] = 0
    k.end()
    k.compare('a pass that copies nothing')
    k.event('pass', k.regs(S('local.pass.begin'), k.R0[12]))
    k.copy(80, 12)
    k.end()
    k.compare('a pass that restores the place')
    done('kept figures', k)
    # the figures of the pass before are out of the buffer: two that overlap where a third one was
    k = Case(patch, state, pair=pair)
    plot_and_show(k, 0x00, 80, 12, 0, 0)
    k.copy(80, 12)
    k.end()
    k.event('pass', k.regs(S('local.pass.begin'), k.R0[12]))
    k.model.ix[:] = 0
    k.pair.nx.pages[ST_PAGE][0] = 1
    plot_and_show(k, 0x00, 64, 11, 0, 0)
    plot_and_show(k, 0x45, 72, 12, 4, 2)
    k.copy(64, 10, rows=5, w=6)
    k.end()
    k.compare('two figures where one was a pass before')
    done('kept figures', k)
    # Bobby's place: his own entry, not the question mark's
    k = Case(patch, state, pair=pair)
    for flag, place in ((0x20, 0x3B52), (0x6B, 0x3B3E)):
        k.poke(S('local.mark.flag'), flag)
        R = k.regs(S('local.entry.write'), k.R0[12], hl=0xC9B0, de=place)      # not-address: an entry of the list
        k.event('mark', R, 'entry')
    k.event('bob1', k.regs(S('local.bobby.entry1'), k.R0[12]), 'place')
    st = k.pair.nx.pages[ST_PAGE]
    if (st[4], st[5]) != (0x52, 0x3B):
        k.faults.append('place: Bobby\'s place is %02X,%02X' % (st[4], st[5]))
    done('his place', k)
    # every collected state at every speed
    for st in states:
        kind, R, ram, saved = st
        for speed in hooklib.CLOCKS:
            pair.nx.load(saved)
            fl, _, figure = pair.event(kind, R, ram, speed=speed)
            at = [ram[S(n) - BASE_AT + i] for n, i in (('local.entry.place', 0), ('local.entry.place', 1), ('local.entry.shift', 0))]
            if kind == 'ball' and figure == (tuple(at) in PANEL):
                fl.append(('a figure was left to the game or a panel ball taken',))
            c['cases'] += 1
            c['cases collected'] += 1
            for x in fl:
                c['collected %s at speed %d: %s!' % (kind, speed, x[0])] += 1
    # an interrupt accepted at the hook's first LD A,I: interrupts are on again afterwards; and off stays off
    for kind, R, ram, saved in {s[0]: s for s in states}.values():
        for iff in (0, 1):
            pair.nx.load(saved)
            R = list(R)
            R[26] = iff
            fl, _, _ = pair.event(kind, R, ram, speed=0, accept=bool(iff))
            c['cases'] += 1
            c['cases interrupts'] += 1
            for x in fl:
                c['interrupts %s at %s: %s!' % ('on' if iff else 'off', kind, x[0])] += 1
    c['deepest stack'] = pair.depth


EXAMPLES = {}


def _rom_with(old, new):
    code = bytes(Patch().rom_code)
    n = code.count(old)
    if n != 1:
        raise ValueError('negative control: %s found %d times in the hooks' % (old.hex(), n))
    return code.replace(old, new)


NEGATIVES = (       # rule -> (bytes of the hooks, bytes of the broken build), or a wrong row of the kinds table
    ('brothers in the evil bearings\' colour', {1: ROLE_ENTRIES['enemy']}),
    ('Bobby without his ring', {0: ROLE_ENTRIES['bobby'][:2] + (0,)}),
    ('a stunned Bobby in his brothers\' colour', ('ed52d1060120', 'ed52d1060118')),
    ('a crushed ball\'s four dots forgotten', ('7ac60457', '7ac60057')),
    ('a crushed ball left to the game', ('11f3f3b7ed52', '11f2f3b7ed52')),
    ('a crushed ball\'s line taken from the plotter', ('562b5e7ac604', '562b007ac604')),
    ('interrupts left off after one taken at the first read', ('ed57f3', '0000f3')),
    ('the panel\'s balls taken as figures', ('a80502a80006', '000000000000')),
    ('scenery does not cut a ball', ('0aa67723', '0a7e7723')),
    ('an opened cell keeps its figure', ('c60432cb403e20', 'c60032cb403e20')),
    ('a copied rectangle not looked at', ('347d121c', '347d1200')),
    ('old figures left in the buffer', ('3e1ccd', '3e20cd')),
    ('old figures left on the second screen', ('3e20cd', '3e1ccd')),
    ('a ball over another without its mask', ('0aa6ebb6', '0a7eebb6')),
    ('a ball across two pages of the buffer', ('cb6a20', 'cb7a20')),
    ('the rectangle\'s copy a line short', ('3e08d5012000', '3e07d5012000')),
    ('an opened cell copied a line short', ('06081a7724', '06071a7724')),
    ('the plotter\'s flags not handed back', ('dd360c42', 'dd360c00')),
    ('the speed not handed back', ('e603f5d5', 'f603f5d5')),              # AND 3 -> OR 3 on the speed that is kept
    ('the question mark\'s place taken for Bobby\'s', ('3a2ffefe6b28', '3a2ffefe0028')),
    ('no ring of outline', ('2fa06f', 'af006f')),
    ('the question mark without its outline', ('fe033e0020', 'fe073e0020')),
    ('patterns written while on show', ('353dc680', '003dc680')),
    ('IX not handed back', ('dde1e1d138', 'e100e1d138')),
)


def negative_patches(patch=None):
    out = []
    code = bytes(Patch().rom_code)
    for name, rule in NEGATIVES:
        if isinstance(rule, dict):
            out.append((name, Patch(kinds=rule)))
            continue
        old, new = rule
        old, new = bytes.fromhex(old), bytes.fromhex(new)
        if old not in code:
            raise ValueError('negative control %s: its bytes are not in the hooks' % name)
        p = Patch(rom_code=code.replace(old, new))
        out.append((name, p))
    return out


# ---- auto ----------------------------------------------------------------------------------------------------------------

VIS_METHOD = ('at the end of every pass, the screen of the build against the model of the room without figures, byte for byte; '
              'cells checked = the colour cells under the sprite figures')
VIS_ZERO = 'the game colours no cell for a figure: a figure\'s dots are ink of the room\'s colour'
NEG_WINDOW = 1500               # frames: the replay a broken build must fail in when no unit case catches it


def applied(patch, z80):
    from . import z80tonex as zt
    patch.apply(zt.Z80Snapshot(z80))
    return patch


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : %s (balls and marks -> sprites over the room, from the game\'s own composed passes)' % GAME)
    ok, files = build(z80, out, name, say)
    say('Colours   : Bobby dark white, brothers bright cyan, evil bearings black with bright red, marks bright yellow')
    with open(files['sprites'], 'rb') as f, open(files['nooutline'], 'rb') as g:
        same = dress_figures(f.read(), {'*': {'outline': 0}}) == g.read()
    ok = ok and same
    say('Outline   : taken off the finished build as paint, no assembling: %s' % ('the same file' if same else 'ANOTHER FILE'))
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        json.dump({'default': os.path.basename(files['sprites']), 'plain': os.path.basename(files['plain'])}, f, indent=1)
    patch, plainer = applied(Patch(), z80), applied(Patch(outline=False), z80)
    outcomes = {}
    quick = getattr(a, 'quick', None)
    for r in list(a.rzx or []):
        EXAMPLES.clear()
        c, ex, states = verify(patch, r, stop=quick, collect=3)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        ok = ok and not fails and c['passes compared'] > 0
        say('Verify    : %s  %d frames; %d passes compared (registers, memory, screen, sprite layer); %d figure dots; most '
            'sprites %d -> %s' % (os.path.basename(str(r)), c['frames'], c['passes compared'], c['figure dots compared'],
                                  c['most sprites'], 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:200]))
        say('            figures bobby %d, brother %d, enemy %d, mark %d; panel balls left on the screen %d; stunned %d, crushed %d; '
            'rooms opened %d' % (c['figure bobby'], c['figure brother'], c['figure enemy'], c['figure mark'], c['panel balls'],
                                 c['stunned Bobby'], c['crushed Bobby'], c['rooms opened']))
        vc = visiblecheck.report(runchecks.RUN, VIS_METHOD, c['visible cells checked'], 0, 0, VIS_ZERO)
        ok = ok and vc.get('status') != 'fail'
        say('Visible   : cells checked %d; still a figure colour 0; original 0 (%s)' % (c['visible cells checked'], VIS_ZERO))
        for label, p in (('outlines', patch), ('no outlines', plainer)):
            u = unit_tests(p, states)
            uf = {k: v for k, v in u.items() if k.endswith('!')}
            ok = ok and not uf and u['cases'] > 0
            say('Unit      : %s: %d cases (the game\'s plotter at every shift and edge; collected states x 4 speeds) -> %s' % (
                label, u['cases'], 'PASS' if not uf else 'FAIL %s' % uf))
        for n, p in negative_patches():
            applied(p, z80)
            u = unit_tests(p, states, enough=5)
            k, got = sum(v for kk, v in u.items() if kk.endswith('!')), 'unit cases'
            if not k:
                nc = verify(p, r, stop=min(quick or NEG_WINDOW, NEG_WINDOW))[0]
                k, got = sum(v for kk, v in nc.items() if kk.endswith('!')), 'replay'
            outcomes[n] = outcomes.get(n) or bool(k)
            say('Negative  : %s: %d failures (%s) -> %s' % (n, k, got, 'caught' if k else 'MISSED'))
    if a.rzx:
        runchecks.negatives(runchecks.RUN, outcomes)
    else:
        say('Verify    : no recording: build only (a rebuild; the verify recipe replays the recording)')
    ok = ok and all(outcomes.values())
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
