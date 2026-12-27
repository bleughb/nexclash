"""Wizard's Lair (Bubble Bus, 1985, 48K) - engine 'wizard_s_lair': the six figure slots as hardware sprites over the
game's own pixels (patch.xor-overlay-keep-ula). Facts and decisions: games/wizard_s_lair.md; hooks:
asm/wizard_s_lair_hooks.asm; sites: docs/sites/wizard_s_lair.json.

plotter.entry XORs six slot records (figure.table) off and on with SP on its row table, so it runs unchanged: its four
CALL sites call h_plot, which then sets each slot's four sprites from what the record says is drawn (row-table entry,
image, byte column). The blank graphic's and the burst's pre-shifts show no sprite (the burst is an effect on the ULA).
local.slots.blank hides slots 1-5; local.slots.reset, local.play.clear and screen.clear hide all six. Each figure is
solid: the clear pixels of its 24 x 16 box not 4-connected to the box edge are its inside (black), and a 1-pixel
outline (black) runs round it. The body takes the slot's ink (+9, the game's own record), bright; no screen byte is
read for a colour. Patterns are made by the hook; which palette entry each part takes is data (KTAB), so a paint file
and the outline option change nine bytes. The ULA keeps every byte (the game reads its colour cells for walls).
"""
import collections
import os

from . import enginekit, hooklib, hwaddr, runchecks, scenerypaint, sitetable, tailplace, visiblecheck

GAME = 'wizard_s_lair'
T = sitetable.load(GAME)
S = T.site
PLOT = S('plotter.entry')
CALLS = tuple(S(n) for n in ('local.plot.call.main', 'local.plot.call.flash', 'local.plot.call.burst',
                             'local.plot.call.last'))
RESETS = tuple(S(n) for n in ('local.reset.call.a', 'local.reset.call.b', 'local.reset.call.c'))
BLANK_SITE, RESET_SITE, CLEAR_SITE, CLS_SITE = S('local.slots.blank'), RESETS[0], S('local.play.clear'), S('screen.clear')
REC = S('figure.table')
BLANK_GFX, BURST_GFX = S('local.blank.gfx'), S('local.burst.gfx')
TAIL = S('local.tail.free')
NSLOT = 6                       # not-address: figure slots
RECSZ = 32                      # not-address: bytes a slot record
SHIFTS = 4 * 48                 # not-address: a graphic's four pre-shifted 48-byte images
ROM_ORG = 0x386E                # not-address: the alt ROM image's free span starts here
ALT_PAGE = 24                   # not-address: Next page of alt ROM image 1 (0x2000-0x3FFF)
SPAGE = 25                      # not-address: Next page of the hooks' state (the asm's SPAGE)
NR_SLOT3 = hwaddr.NR_MMU0 + 3   # not-address: the MMU slot a hook maps the state into
GAME_P3 = 11                    # not-address: slot 3's page in 48K mapping (bank 5's upper half)
SLOT3 = 3 * 0x2000              # not-address: the first address of MMU slot 3
COLS_OFF, REV_OFF, TB_OFF, PCODE = 0x30, 0x400, 0x500, 0x900   # not-address: state page offsets (the asm's)
ENT_OFF, NENT = 0x1000, 32      # not-address: cache entries in the state page, entries
KTAB_OFF = 0x80                 # not-address: nine bytes: body, inside, outline entry x 0x11 of each kind
V_MISS, V_EMP, V_EVI = 16, 18, 28   # not-address: state page counters (entries built, cache emptied, evicted)
V_NB, V_DMASK, NBMAX = 30, 32, 1    # not-address: builds this call, slots deferred this call (bits), the asm's cap
PATBYTES = 128 * 128            # not-address: sprite pattern memory (128 4-bit patterns of 128 bytes)
RSP, RPC, RT = 12, 24, 25       # not-address: simulator register indexes
CMP = hooklib.CMP_R             # every register, R included, not T, MEMPTR
DEAD = 10                       # not-address: game stack bytes below SP a hook uses (return, AF, BC, DE, HL)
# Spectrum colour + 8 x BRIGHT -> Next 8-bit colour (the sprite palette the hooks write)
NEXTCOL = (0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0x00, 0x03, 0xE0, 0xE3, 0x1C, 0x1F, 0xFC, 0xFF)
# patched site: (hook symbol, length = the displaced bytes, kind)
HK = {a: ('h_plot', 3, 'plot') for a in CALLS}
HK.update({a: ('h_reset', 3, 'reset') for a in RESETS})
HK.update({BLANK_SITE: ('h_blank', 3, 'blank'), CLEAR_SITE: ('h_clear', 3, 'clear'), CLS_SITE: ('h_cls', 3, 'cls')})
CALLED = CALLS + RESETS         # sites patched with a CALL (the others with a JP)
SITE_NAMES = {CALLS[0]: 'local.plot.call.main', CALLS[1]: 'local.plot.call.flash', CALLS[2]: 'local.plot.call.burst',
              CALLS[3]: 'local.plot.call.last', BLANK_SITE: 'local.slots.blank', RESETS[0]: 'local.reset.call.a',
              RESETS[1]: 'local.reset.call.b', RESETS[2]: 'local.reset.call.c',
              CLEAR_SITE: 'local.play.clear', CLS_SITE: 'screen.clear'}
INTER_SITE = {a + k: a for a, h in HK.items() for k in range(1, h[1])}
HIDES = ('blank', 'reset', 'clear', 'cls')
BODY, INSIDE, EDGE = 1, 2, 3    # not-address: sprite palette entries of the three parts
KINDS = ('wizard', 'monster', 'axe')
COLOURS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'docs', 'profiles', GAME + '_colours.json')
COLOUR_NOTE = ('body = the figure\'s own ink (slot record +9) bright; inside and 1-pixel outline black; entries 4-15 free')
RECOLOUR = dict(game=GAME, output='sprites', colours=COLOURS, clear=False,
                roles=dict(made='sprite patterns are built at run time by the hook', kinds=KINDS, body=BODY,
                           inside=INSIDE, outline=EDGE),
                note='figure parts only (the "figures" section): body, inside, outline of wizard, monster, axe')
scenery_map = scenerypaint.ula_map      # the rooms' colours are the screen's cells


def kind_of(slot):
    return 0 if slot == 0 else 2 if slot == NSLOT - 1 else 1


def _ktab(rows):
    return bytes(n * 0x11 for r in rows for n in r)


def load_profile():
    return enginekit.load_profile(GAME)


def is_wizard_s_lair(snap):
    """The unpatched game's bytes at every named site (machine included), in a SkoolKit snapshot or a z80tonex one."""
    if getattr(snap, 'machine', None) is None and hasattr(snap, 'banks'):
        if getattr(snap, 'is128', False):
            return False
        from types import SimpleNamespace
        snap = SimpleNamespace(machine='48K', memory=bytes(hwaddr.BANK_SIZE) + bytes(snap.banks[5]) + bytes(snap.banks[2])
                               + bytes(snap.banks[0]))
    return T.accepts(snap)


def _tb(j, b):
    return ((b >> (7 - 2 * j) & 1) << 4 | b >> (6 - 2 * j) & 1) * 15


class Patch:
    name = "Wizard's Lair figures -> hardware sprites over the XOR slot plotter (alt ROM, state page)"
    uses_printer_buffer = False
    keep_printer_buffer = True          # the slot records live at 0x5B00-0x5BBF; NEXLOAD overwrites it
    hook_page_data = b''
    setup_call = 0xD000                 # not-address: the loader stub's own setup origin, outside game memory

    def __init__(self, prof=None, rom_code=None, page_code=None):
        from .build import rom48
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code = bytes(rom_code or bytes.fromhex(h['rom']))
        self.page_code = page_code or bytes.fromhex(h['page'])
        self.stub_extra = bytes.fromhex(h['setup'])
        self.tail_addr = TAIL
        self.regblock = ROM_ORG + len(self.rom_code)
        if self.regblock + 20 > 0x3D00:
            raise ValueError('ROM hooks too long')
        if PCODE + len(self.page_code) > ENT_OFF:
            raise ValueError('state page code too long')
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (ROM_ORG, self.regblock + 20)
        rom = rom48()
        if any(b != 0xFF for b in rom[ROM_ORG:self.regblock + 20]):
            raise ValueError('alt ROM hook range is not free ($FF) in the 48K ROM')
        page = bytearray(rom[0x2000:hwaddr.BANK_SIZE])
        page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(self.rom_code)] = self.rom_code
        self.page = bytes(page)
        st = bytearray(0x2000)
        st[PCODE:PCODE + len(self.page_code)] = self.page_code
        st[COLS_OFF:COLS_OFF + 16] = bytes(NEXTCOL)
        st[KTAB_OFF:KTAB_OFF + 9] = _ktab([(BODY, INSIDE, EDGE)] * 3)
        for b in range(256):
            st[REV_OFF + b] = int('{:08b}'.format(b)[::-1], 2)
            for j in range(4):
                st[TB_OFF + 256 * j + b] = _tb(j, b)
        self.state0 = bytes(st)
        self.sites = []
        for a, (sym, n, _k) in HK.items():
            old = T.expected(SITE_NAMES[a])[:n]
            op = b'\xcd' if a in CALLED else b'\xc3'
            self.sites.append((a, old, (op + self.syms[sym].to_bytes(2, 'little')).ljust(n, b'\0')))
        self.extra_banks = {}

    def apply(self, snap):
        if not is_wizard_s_lair(snap):
            raise ValueError("Not the supported Wizard's Lair snapshot")
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        n = hwaddr.BANK_SIZE
        for a, old, new in self.sites:
            cur = bytes(ram[a - n:a - n + len(old)])
            if cur != old:
                raise ValueError('unexpected code at %04X (%s, expected %s)' % (a, cur.hex(), old.hex()))
        for a, old, new in self.sites:
            ram[a - n:a - n + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:n]), bytes(ram[n:2 * n]), bytes(ram[2 * n:])
        self.info = tailplace.place(self, snap, keep_printer_buffer=True)
        self.extra_banks = {ALT_PAGE // 2: self.page + self.state0}    # pages 24 (alt ROM image 1) and 25 (state)


def build(z80, out, name, say=print):
    import hashlib
    import json
    from . import z80tonex as zt
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    plain = os.path.join(out, name + '.nex')
    pp = tailplace.PlainAltrom(keep_printer_buffer=True)
    pp.tail_addr = TAIL
    zt.convert(z80, plain, None, True, quiet=True, patch=pp, keep_printer_buffer=True)
    boots = lambda nex, p: tailplace.boot_check(nex, z80, p) + tailplace.boot_check(nex, z80, p, nexload=True)
    bad = boots(plain, pp)
    say('Boots     : with and without NEXLOAD\'s printer buffer (the stub puts 0x5B00-0x5BFF back)')
    say(tailplace.line(pp.info))
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    patch = Patch()
    spr = os.path.join(out, name + '_sprites.nex')
    zt.convert(z80, spr, None, True, quiet=True, patch=patch, keep_printer_buffer=True)
    bad2 = boots(spr, patch)
    say(tailplace.line(patch.info))
    say('Sprites   : %s  %s  boot %s' % (os.path.basename(spr), md5(spr), 'OK' if not bad2 else 'MISMATCH %s' % str(bad2[:3])[:200]))
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        json.dump(dict(default=os.path.basename(spr), plain=os.path.basename(plain), colours={}, toggles={}, other=[]),
                  f, indent=1)
    return not bad and not bad2, patch


# ---------------------------------------------------------------------------------------------
# The build's Next side, as the verify models it
# ---------------------------------------------------------------------------------------------
class NextState:
    def __init__(self, patch, speed=0):
        self.nr = {hwaddr.NR_TURBO: speed, NR_SLOT3: GAME_P3}
        self.attr = [[0, 0, 0, 0, 0] for _ in range(128)]
        self.pat = bytearray(PATBYTES)
        self.pal = bytearray(256)
        self.pidx = 0
        self.patp = 0
        self.sel = 7                    # the setup leaves NextReg 7 selected; every hook leaves it so
        self.now = 0.0                  # T at 3.5 MHz since the hook's start (each T at 28 MHz is 1/8)
        self.spi = self.spb = 0
        self.ports = []
        self.page = bytearray(patch.state0)
        self.npat = self.natt = 0
        self.t0, self.lastline = 0, -1
        self.orig = 0

    def copy(self, patch):
        n = NextState(patch)
        n.nr, n.attr, n.pat, n.page = dict(self.nr), [list(a) for a in self.attr], bytearray(self.pat), bytearray(self.page)
        n.pal, n.pidx = bytearray(self.pal), self.pidx
        n.patp, n.spi, n.spb, n.sel = self.patp, self.spi, self.spb, self.sel
        return n

    def read_nr(self):
        if self.sel in (0x1E, 0x1F):            # the beam: 224 T a line, 312 lines; t0 = the frame T at the hook's start
            ln = int((self.t0 + self.now) // 224)
            if self.sel == 0x1F:
                if ln == self.lastline:         # polled again in the same line: the wait reaches the next line (fast)
                    ln += 1
                    self.now = ln * 224 - self.t0
                self.lastline = ln
            ln %= 312
            return (ln >> 8) & 1 if self.sel == 0x1E else ln & 0xFF
        return self.nr.get(self.sel, 0)

    def nextreg(self, reg, val):
        self.nr[reg] = val
        if reg == 0x40:
            self.pidx = val
        elif reg == 0x41:
            self.pal[self.pidx] = val
            self.pidx = (self.pidx + 1) & 0xFF
        elif 0x35 <= reg <= 0x39:
            self.attr[self.nr.get(0x34, 0) & 0x7F][reg - 0x35] = val

    def port(self, port, val):
        if port & 0xFF == 0x5B:
            self.pat[self.patp % PATBYTES] = val
            self.patp += 1
            self.npat += 1
        elif port & 0xFF == 0x57:               # sprite attributes: 4 bytes, a 5th when attribute 3 bit 6 is set
            a = self.attr[self.spi & 0x7F]
            a[self.spb] = val
            self.natt += 1
            self.spb += 1
            if self.spb == 4 and not a[3] & 0x40:
                a[4] = 0
                self.spb = 5
            if self.spb == 5:
                self.spi, self.spb = (self.spi + 1) & 0x7F, 0
        elif port == hwaddr.PORT_SPRITE_SLOT:
            self.patp = (val & 0x3F) * 256 + (128 if val & 0x80 else 0)
            self.spi, self.spb = val & 0x7F, 0
        elif port == hwaddr.PORT_NEXT_REG_SELECT:
            self.sel = val
        else:
            self.ports.append((port & 0xFF, val))

    def layer(self):
        """The sprite layer: {(x, y): (Next colour, palette entry)} in ULA coordinates, a higher sprite in front; and the
        shown sprites no slot owns (24 and up)."""
        out = {}
        stray = 0
        for i in range(128):
            a0, a1, a2, a3, a4 = self.attr[i]
            if not a3 & 0x80:
                continue
            if i >= 4 * NSLOT:
                stray += 1
            if not (a3 & 0x40 and a4 & 0x80):
                out[('not 4-bit', i)] = 1
                continue
            x = a0 + (a2 & 1) * 256 - 32
            y = a1 + (a4 & 1) * 256 - 32
            base = (a3 & 0x3F) * 256 + (128 if a4 & 0x40 else 0)
            off = a2 & 0xF0
            for j in range(16):
                for k in range(8):
                    b = self.pat[base + j * 8 + k]
                    if b >> 4:
                        out[(x + 2 * k, y + j)] = (self.pal[off | b >> 4], b >> 4)
                    if b & 15:
                        out[(x + 2 * k + 1, y + j)] = (self.pal[off | b & 15], b & 15)
        return out, stray


def holes(img):
    """48 image bytes (16 rows of 3) -> set of (col, row): clear pixels of the 24 x 16 box not 4-connected through clear
    pixels to its edge (written apart from the hooks: a breadth-first fill)."""
    ink = {(c, r) for r in range(16) for c in range(24) if img[3 * r + c // 8] & 0x80 >> (c & 7)}
    todo = [(c, r) for r in range(16) for c in range(24) if (c in (0, 23) or r in (0, 15)) and (c, r) not in ink]
    seen = set(todo)
    while todo:
        c, r = todo.pop()
        for q in ((c + 1, r), (c - 1, r), (c, r + 1), (c, r - 1)):
            if 0 <= q[0] < 24 and 0 <= q[1] < 16 and q not in seen and q not in ink:
                seen.add(q)
                todo.append(q)
    return {(c, r) for r in range(16) for c in range(24)} - seen - ink


def outline(solid):
    return {(x + dx, y + dy) for x, y in solid for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))} - solid


def _hidden(img):
    return 0 <= img - BLANK_GFX < SHIFTS or 0 <= img - BURST_GFX < SHIFTS


class Model:
    """The figures the build shows, from the slot records after the plotter (independent of the hooks' code)."""

    def __init__(self):
        self.slots = [None] * NSLOT     # (x, y, image bytes, ink colour)
        self.dim = 0                    # figures whose middle cell is not bright (shown bright all the same)
        self.bursts = 0
        self.deferred = 0               # slots the build left to the ULA for one pass (its build cap was spent)

    def copy(self):
        m = Model()
        m.slots = list(self.slots)
        m.bursts = self.bursts
        m.deferred = self.deferred
        m.dim = self.dim
        return m

    def plot(self, get):
        w16 = lambda a: get(a) | get((a + 1) & 0xFFFF) << 8
        for i in range(NSLOT):
            r = REC + RECSZ * i
            img = w16(r + 2)
            if _hidden(img):
                self.bursts += 0 <= img - BURST_GFX < SHIFTS
                self.slots[i] = None
                continue
            e = w16(r)
            lo = (get(e) + get(r + 4)) & 0xFF
            hi = get((e + 1) & 0xFFFF)
            x = (lo & 31) * 8
            y = (hi & 0x18) << 3 | (lo & 0xE0) >> 2 | hi & 7
            a = get(hwaddr.ATTR + (min(y + 8, 191) >> 3) * 32 + min((lo & 31) + 1, 31))
            self.dim += not a & 0x40          # counted for the notes only: the build reads no cell
            data = bytes(get((img + k) & 0xFFFF) for k in range(48))
            self.slots[i] = (x, y, data, NEXTCOL[get(r + 9) & 7 | 8])

    def event(self, kind, get):
        if kind == 'plot':
            self.plot(get)
        elif kind == 'blank':
            self.slots[1:] = [None] * (NSLOT - 1)
        else:
            self.slots = [None] * NSLOT

    def expected(self):
        """{(x, y): (Next colour, palette entry)}: each slot's body, inside and outline, a later slot in front."""
        out = {}
        for s in self.slots:
            if s is None:
                continue
            x, y, data, ink = s
            body = {(c, r) for r in range(16) for c in range(24) if data[3 * r + c // 8] & 0x80 >> (c & 7)}
            inside = holes(data)
            for part, n, col in ((body, BODY, ink), (inside, INSIDE, 0), (outline(body | inside), EDGE, 0)):
                for c, r in part:
                    out[(x + c, y + r)] = (col, n)
        return out


class _Ports:
    def __init__(self, ns=None, ports=None):
        self.ns, self.ports = ns, ports

    def read_port(self, regs, port):
        if self.ns is not None and port == hwaddr.PORT_NEXT_REG_DATA:
            return self.ns.read_nr()
        return 0xFF

    def write_port(self, regs, port, value, *x):
        if self.ns is not None:
            self.ns.port(port, value)
        else:
            self.ports.append((port & 0xFF, value))


class _Ov:
    """64K view of the live memory; writes stay in ov (ROM writes dropped and noted)."""

    def __init__(self, get):
        self.get, self.ov = get, {}
        self.roma = set()

    def __getitem__(self, a):
        v = self.ov.get(a)
        return self.get(a) if v is None else v

    def __setitem__(self, a, v):
        if a >= hwaddr.BANK_SIZE:
            self.ov[a] = v
        else:
            self.roma.add(a)

    def __len__(self):
        return 65536


class _OvP(_Ov):
    """The build: alt ROM below 0x4000, sites patched, slot 3 = the state page while mapped."""

    def __init__(self, get, alt, psite, ns):
        _Ov.__init__(self, get)
        self.alt, self.psite, self.ns = alt, psite, ns

    def _mapped(self, a):
        return SLOT3 <= a < SLOT3 + 0x2000 and self.ns.nr.get(NR_SLOT3) == SPAGE

    def __getitem__(self, a):
        if a < hwaddr.BANK_SIZE:
            return self.alt[a]
        if self._mapped(a):
            return self.ns.page[a - SLOT3]
        v = self.ov.get(a)
        if v is not None:
            return v
        v = self.psite.get(a)
        if v is not None:
            return v
        return self.get(a)

    def __setitem__(self, a, v):
        if a < hwaddr.BANK_SIZE:
            self.roma.add(a)
        elif self._mapped(a):
            self.ns.page[a - SLOT3] = v
        else:
            self.ov[a] = v


def _alt(patch):
    from .build import rom48
    alt = bytearray(rom48())
    alt[0x2000:hwaddr.BANK_SIZE] = patch.page
    return alt


def _rw():
    from .sk import _rw_simulator
    return _rw_simulator()


def _run(sim, stop, ns=None, limit=3000000):
    """Run to stop = (pc, sp); with ns: ns.now = the time since the start at 3.5 MHz (28 MHz T count 1/8)."""
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    pc, sp = stop
    n = 0
    div = (1, 2, 4, 8)
    if ns is not None:
        ns.now = 0.0
    while R[RPC] != pc or R[RSP] != sp:
        t = R[RT]
        ops[mem[R[RPC]]]()
        if ns is not None:
            ns.now += (R[RT] - t) / div[ns.nr.get(hwaddr.NR_TURBO, 0) & 3]
        n += 1
        if n > limit:
            return False
    return True


def _lit(get, x, y):
    if not (0 <= x < 256 and 0 <= y < 192):
        return False
    a = hwaddr.SCREEN | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | x >> 3
    return bool(get(a) & (0x80 >> (x & 7)))


def event(patch, pc, get, R, ns, model, alt, psite):
    """Both machines from the same state to the same resume point (the site's displaced instructions done); the model
    moved; the sprite layer compared. -> (failures, kind, added T at 28 MHz, (cells, uncovered, lit))."""
    from .simpool import machine
    from .z80n import install
    Sim = _rw()
    _sym, n, kind = HK[pc]
    stop = (pc + n, R[RSP])
    fl = []
    ports = []
    o = _Ov(get)
    so = machine(Sim, o, list(R), 'o')
    so.set_tracer(_Ports(ports=ports))
    if not _run(so, stop):
        fl.append('original did not reach the resume point')
    p = _OvP(get, alt, psite, ns)
    sp = machine(Sim, p, list(R), 'p')
    install(sp, ns.nextreg)
    sp.set_tracer(_Ports(ns=ns))
    speed = ns.nr.get(hwaddr.NR_TURBO, 0)
    ns.t0, ns.lastline = R[RT] % 69888, -1
    try:
        reached = _run(sp, stop, ns)
    except Exception as x:                     # a broken hook running away (a negative control)
        return fl + ['hook crashed: %s' % str(x)[:80]], kind, 0, (0, 0, 0)
    if not reached:
        return fl + ['hook did not reach the resume point'], kind, 0, (0, 0, 0)
    for i in CMP:
        if so.registers[i] != sp.registers[i]:
            fl.append('register %d: original %02X, patched %02X' % (i, so.registers[i], sp.registers[i]))
    if p.roma - o.roma:                 # the game's own ROM writes (both machines drop them) are not the hook's
        fl.append('hook wrote the ROM')
    if ns.nr.get(hwaddr.NR_TURBO, 0) != speed:
        fl.append('speed not restored: entered at %d, left at %d' % (speed, ns.nr.get(hwaddr.NR_TURBO, 0)))
    if ns.sel != 7:
        fl.append('NextReg selection left at %02X (not 7)' % ns.sel)
    if ns.nr.get(NR_SLOT3) != GAME_P3:
        fl.append('slot 3 left mapped to page %d' % ns.nr.get(NR_SLOT3))
    if ports != ns.ports:
        fl.append('port writes differ %s %s' % (ports[:3], ns.ports[:3]))
    del ns.ports[:]
    top = sp.registers[RSP]
    for a in set(o.ov) | set(p.ov):
        if top - 128 <= a < top:                # below SP at the resume point: dead stack
            if a not in o.ov and top - a > DEAD:
                fl.append('stack used %d bytes below SP' % (top - a))
            continue
        if o.ov.get(a, get(a)) != p.ov.get(a, get(a)):
            fl.append('memory %04X: original %02X, patched %02X (SP %04X)' % (a, o.ov.get(a, get(a)), p.ov.get(a, get(a)), top))
            break
    after = lambda a: o.ov.get(a, get(a))
    model.event(kind, after)
    dm = ns.page[V_DMASK] if kind == 'plot' else 0
    if dm:                                      # deferred slots: allowed only once the call's builds are spent
        if ns.page[V_NB] < NBMAX:
            fl.append('a slot deferred with a build left (%d of %d)' % (ns.page[V_NB], NBMAX))
        for i in range(NSLOT):
            if dm >> i & 1:
                if model.slots[i] is None:
                    fl.append('slot %d deferred but shows no figure' % i)
                model.slots[i] = None
                model.deferred += 1
    lay, stray = ns.layer()
    exp = model.expected()
    if stray:
        fl.append('%d sprites no slot owns shown' % stray)
    plain = exp
    if lay != plain:
        fl.append('sprite layer differs from the figures (%d extra, %d missing, %d other colour)' % (
            sum(1 for k in lay if k not in plain), sum(1 for k in plain if k not in lay),
            sum(1 for k in plain if k in lay and lay[k] != plain[k])))
    cells, uncov, lit = set(), set(), set()
    for q, (_c, kd) in exp.items():
        if not (0 <= q[0] < 256 and 0 <= q[1] < 192) or kd != BODY:
            continue
        cl = (q[0] >> 3, q[1] >> 3)
        cells.add(cl)
        if _lit(after, *q):
            lit.add(cl)
            if q not in lay:
                uncov.add(cl)
    ns.orig = so.registers[RT] - R[RT]
    added = round(8 * (ns.now - ns.orig))
    return fl, kind, added, (len(cells), len(uncov), len(lit))


def _features(get):
    """Which kinds of figure a plot state shows: holes, a burst (for the unit cases)."""
    f = set()
    for i in range(NSLOT):
        r = REC + RECSZ * i
        img = get(r + 2) | get(r + 3) << 8
        base = get(r + 7) | get(r + 8) << 8
        if base == BURST_GFX or 0 <= img - BURST_GFX < SHIFTS:
            f.add('burst')
        elif not _hidden(img):
            f.add('shown')
    return f


def verify(patch, rzx_path, stop=None, progress=None, collect=0):
    """Replay the RZX on the original; at every hook site run the original and the patched code to the same point
    and compare registers (R included), memory, speed, slot 3 and ports; after each, the sprite layer against the
    figures the model shows. -> (Counter, examples, states)."""
    from .simrun import play_rzx
    c = collections.Counter()
    ex = collections.defaultdict(list)
    states = []
    alt = _alt(patch)
    psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}

    class H:
        def __init__(h):
            h.sim = None
            h.frame = 0
            h.pace = {}
            h.ft = h.fn = 0
            h.worst = (0, 0, 0)
            h.keys = collections.Counter()
            h.orig = h.build = 0.0

        def get(h, a):
            m = h.sim.memory
            a &= 0xFFFF
            return m.m[a] if hasattr(m, 'm') else m[a]

        def on_sim(h, sim):
            h.sim = sim
            c['segments'] += 1
            h.ns = NextState(patch)
            h.model = Model()

        def on_desync(h, *a):
            h.fail('replay desynchronised', a[:2])

        def fail(h, k, info=()):
            c[k + '!'] += 1
            if len(ex[k]) < 5:
                ex[k].append((h.frame,) + tuple(info))

        def on_frame(h, n):
            h.frame = n
            c['frames'] += 1
            if h.ft > h.worst[0]:
                h.worst = (h.ft, n, h.fn)
            h.ft = h.fn = 0
            if progress and n % 1000 == 0:
                progress(n, c)

        def before(h, pc):
            prev, h.prev = getattr(h, 'prev', None), pc
            if pc in INTER_SITE and prev not in (pc - 1, pc - 2, pc - 3):
                h.fail('jump into a patched instruction', (pc,))
            if pc not in HK:
                return
            R = h.sim.registers
            kind = HK[pc][2]
            c[kind] += 1
            if collect:
                feats = _features(h.get) if kind == 'plot' else {'any'}
                if kind == 'plot' and any(h.model.slots):
                    feats.add('cached')
                for ft in feats:
                    key = (kind, ft)
                    if h.keys[key] < collect and (h.frame >= 200 * h.keys[key] or ft != 'cached'):
                        h.keys[key] += 1
                        states.append((kind, pc, list(R), bytearray(h.get(a) for a in range(65536)), h.ns.copy(patch),
                                       h.model.copy()))
                        break
            np0, na0 = h.ns.npat, h.ns.natt
            fl, kind, t, vc = event(patch, pc, h.get, R, h.ns, h.model, alt, psite)
            h.orig += h.ns.orig
            h.build += h.ns.orig + t / 8
            c['pattern bytes uploaded'] += h.ns.npat - np0
            c['sprite attribute bytes'] += h.ns.natt - na0
            c['hook T ' + kind] += t
            c['visible colour cells checked'] += vc[0]
            c['cells with a figure pixel not covered'] += vc[1]
            c['cells with the figure lit on the ULA (original)'] += vc[2]
            c['figures shown (sum over hooks)'] += sum(1 for s in h.model.slots if s)
            c['sprite pixels compared'] += len(h.model.expected())
            pk = h.pace.setdefault(kind, dict(calls=0, t=0, worst=0))
            pk['calls'] += 1
            pk['t'] += t
            pk['worst'] = max(pk['worst'], t)
            h.ft += t
            h.fn += 1
            for k in fl:
                h.fail('%s: %s' % (kind, k))

    hk = H()
    play_rzx(rzx_path, hk, stop=stop)
    ns = getattr(hk, 'ns', None)
    if ns is not None:
        w = lambda o: ns.page[o] | ns.page[o + 1] << 8
        c['cache entries built'] = w(V_MISS)
        c['cache emptied'] = w(V_EMP)
        c['cache entries evicted'] = w(V_EVI)
    c['figure draws over a cell that is not bright'] = getattr(getattr(hk, 'model', None), 'dim', 0)
    c['burst draws (no sprite)'] = getattr(getattr(hk, 'model', None), 'bursts', 0)
    c['slots deferred a pass (build cap)'] = getattr(getattr(hk, 'model', None), 'deferred', 0)
    patch.pace = dict(frames=c['frames'], per=hk.pace, worst=hk.worst)
    if not c['sprite pixels compared']:
        hk.fail('no figure shown: nothing verified')
    return c, ex, states


def hook_times(checker):
    """looppace: T at 3.5 MHz of every hook call so far, the original's code and the build's."""
    return checker.orig, checker.build


def unit_tests(patch, states):
    """Every captured hook state again at all four CPU speeds, from the replay's state and from an empty one; each hide
    hook also from every plot state with figures shown (its PC set to the hide site); every plot state also with each
    slot's new image rewritten in place (a cache hit must compare the bytes). -> Counter, failures end in FAIL!"""
    c = collections.Counter()
    alt = _alt(patch)
    psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}
    shown = [s for s in states if s[0] == 'plot' and any(s[5].slots)]
    cases = []
    for kind, pc, R, mem, ns0, m0 in states:
        cases.append((kind, pc, R, mem, ns0, m0, False))
        cases.append((kind, pc, R, mem, None, None, True))
        if kind == 'plot':
            m2 = bytearray(mem)
            hit = False
            for i in range(NSLOT):
                r = REC + RECSZ * i
                img = ((m2[r + 7] | m2[r + 8] << 8) + (m2[r + 5] & 6) * 24) & 0xFFFF
                if not _hidden(img) and img >= hwaddr.BANK_SIZE:
                    m2[(img + 22) & 0xFFFF] ^= 0x18
                    hit = True
            if hit:
                cases.append(('plot rewritten', pc, R, m2, ns0, m0, False))
    for kind, pc, R, mem, ns0, m0 in shown[:4]:
        for site in (BLANK_SITE, RESET_SITE, CLEAR_SITE, CLS_SITE):
            # the plot first (sprites on), then the hide hook from the state after it
            ns1, m1 = ns0.copy(patch), m0.copy()
            event(patch, pc, mem.__getitem__, R, ns1, m1, alt, psite)
            R2 = list(R)
            R2[RPC] = site
            cases.append((HK[site][2] + ' (figures shown)', site, R2, mem, ns1, m1, False))
    for kind, pc, R, mem, ns0, m0, fresh in cases:
        for speed in hooklib.CLOCKS:
            ns = NextState(patch, speed) if fresh else ns0.copy(patch)
            ns.page[PCODE:ENT_OFF] = patch.state0[PCODE:ENT_OFF]   # this build's code (the cache kept)
            ns.nr[hwaddr.NR_TURBO] = speed
            model = Model() if fresh else m0.copy()
            fl, _k, _t, _v = event(patch, pc, mem.__getitem__, R, ns, model, alt, psite)
            c['%s cases' % kind] += 1
            if fl:
                c['%s: %s FAIL!' % (kind, fl[0])] += 1
    return c


NEGATIVES = (   # (name, hook label, replacement bytes): each must be caught by the verify or the unit cases
    ('R not put back', 'neg_r', b'\0\0'),
    ('speed left at 28 MHz', 'neg_spd', b'\0\0\0'),
    ('slots 1-5 not hidden at the blank reset', 'neg_blank', b'\0\0\0'),
    ('the play-area clear leaves the sprites', 'neg_clr', b'\0\0\0'),
    ('the burst shown as a figure', 'neg_burst', b'\0\0\0'),
    ('a cache hit not compared (image rewritten in place)', 'neg_cmp', b'\xaf\0\0'),
    ('the holes left see-through', 'neg_hole', b'\xaf'),
    ('the outline not drawn', 'neg_out', b'\0\0\0'),
)


def negative_patches(patch):
    out = []
    for name, sym, new in NEGATIVES:
        a = patch.syms[sym]
        rom, page = bytearray(patch.rom_code), bytearray(patch.page_code)
        if a >= SLOT3:
            off = a - SLOT3 - PCODE
            page[off:off + len(new)] = new
        else:
            off = a - ROM_ORG
            rom[off:off + len(new)] = new
        out.append((name, Patch(patch.prof, bytes(rom), bytes(page))))
    return out


def _state(nex):
    """-> (bank number, its bytes) of the hooks' state in a .nex of this build; ValueError for another one."""
    from . import recolour as rc
    banks = rc.banks(nex)
    patch = Patch()
    data = banks.get(ALT_PAGE // 2)
    at = hwaddr.BANK_SIZE // 2
    if data is None or data[:at] != patch.page or data[at + PCODE:at + PCODE + len(patch.page_code)] != patch.page_code:
        raise ValueError("not this version's Wizard's Lair sprite build")
    return ALT_PAGE // 2, data


def dress_figures(nex, rules):
    """A paint file's "figures" section as data: the nine bytes of KTAB (which entry each part of each kind takes)."""
    from . import figpaint, recolour as rc
    bank, data = _state(nex)
    new = bytearray(data)
    at = hwaddr.BANK_SIZE // 2 + KTAB_OFF
    for i, k in enumerate(KINDS):
        rule = figpaint.rule_for(rules, k)
        for j, part in enumerate(figpaint.PARTS):
            if part in rule:
                new[at + 3 * i + j] = rule[part] * 0x11
    return rc.splice(nex, {bank: bytes(new)})[0]


def recolour(nex, cmap):
    """The patterns are built by the hook: the map holds only the "figures" section (dress_figures)."""
    _state(nex)
    if cmap:
        raise ValueError("Wizard's Lair: only the \"figures\" section can be painted")
    return nex, {'banks changed': []}


def colour_identity(peek):
    """What a paint file's keys mean: the three kinds, in the game whose unhooked named bytes these are."""
    import hashlib
    hooked = set(HK)
    d = hashlib.md5()
    for k in sorted(T.sites):
        if S(k) not in hooked:
            d.update(bytes(peek(S(k) + i) for i in range(len(T.expected(k)))))
    return {'schema': 1, 'game': GAME, 'engine': GAME, 'keys': 'figure kind: body, inside, outline',
            'inputs': d.hexdigest(), 'geometry': None}


def pace_lines(patch):
    """The per-hook numbers of the last verify: the build's real time less the original's, in 28 MHz T (8 a 3.5 MHz T)."""
    P = getattr(patch, 'pace', None)
    if not P:
        return []
    n = max(1, P['frames'])
    out = ['%s: %d calls, %.3f a frame, mean %.0f T added a call at 28 MHz (worst %d)' % (
        k, v['calls'], v['calls'] / n, v['t'] / max(1, v['calls']), v['worst']) for k, v in sorted(P['per'].items())]
    tot = sum(v['t'] for v in P['per'].values())
    out.append('mean: %.0f T at 28 MHz added a frame (about %.0f T at 3.5 MHz, pace %.3f)' % (
        tot / n, tot / n / 8, 69888 / (69888 + tot / n / 8)))
    w = P['worst']
    out.append('worst frame (%d): %d T at 28 MHz added by %d hook calls (about %d T at 3.5 MHz of 69888, pace %.3f)' % (
        w[1], w[0], w[2], w[0] // 8, 69888 / (69888 + w[0] / 8)))
    return out


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : %s (plotter call sites: every slot four sprites from its record; resets and clears hide)'
        % GAME)
    ok, patch = build(z80, out, name, say)
    say('Colours   : %s' % COLOUR_NOTE)
    for r in list(a.rzx or []):
        quick = getattr(a, 'quick', None)
        c, ex, states = verify(patch, r, stop=quick, collect=3)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        u = unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
        if not u:
            fails['no unit case captured'] = 1
        outcomes = {}
        for nm, q in negative_patches(patch):
            nc = verify(q, r, stop=min(quick or 1500, 1500))[0]
            nu = unit_tests(q, states)
            outcomes[nm] = any(k.endswith('!') for k in nc) or any(k.endswith('FAIL!') for k in nu)
        runchecks.negatives(runchecks.RUN, outcomes)
        missed = [k for k, v in outcomes.items() if not v]
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        say('Units     : %s; negative controls: %d of %d caught' % (
            ', '.join('%s %d' % (k, v) for k, v in sorted(u.items())), len(outcomes) - len(missed), len(outcomes)))
        ok = ok and not fails
        say('Verify    : %s  %d frames, %d segments, %s, %d figures shown (sum), %d sprite pixels -> %s' % (
            os.path.basename(str(r)), c['frames'], c['segments'],
            ', '.join('%d %s' % (c[k], k) for k in ('plot',) + HIDES),
            c['figures shown (sum over hooks)'], c['sprite pixels compared'], 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        for ln in pace_lines(patch):
            say('Pace      : ' + ln)
        say('Uploads   : %d pattern bytes, %d sprite attribute bytes; cache: %d entries built, emptied %d times, '
            '%d evicted; %d burst draws shown as the original; %d figure draws over a not-bright cell, %d slot passes deferred' % (c['pattern bytes uploaded'], c['sprite attribute bytes'],
                                                       c['cache entries built'], c['cache emptied'], c['cache entries evicted'],
                                                       c['burst draws (no sprite)'],
                                                       c['figure draws over a cell that is not bright'], c['slots deferred a pass (build cap)']))
        method = ('at every hook exit, the colour cells under each shown figure\'s ink pixels: lit on the ULA in the '
                  'original, and lit with no opaque sprite pixel over them in the build')
        say('Colours   : method: %s; %d cells checked, %d with a figure pixel not covered, %d lit in the original' % (
            method, c['visible colour cells checked'], c['cells with a figure pixel not covered'],
            c['cells with the figure lit on the ULA (original)']))
        visiblecheck.report(runchecks.RUN, method, c['visible colour cells checked'],
                            c['cells with a figure pixel not covered'], c['cells with the figure lit on the ULA (original)'])
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:220]))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
