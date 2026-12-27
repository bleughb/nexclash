"""Ant Attack (Quicksilva, 1983, 48K) - engine 'ant_attack': every figure a hardware sprite over the game's own pixels
(the overlay form: the game's stores keep running, so the back buffer and the screen are the original's), solid
inside the pixels the plotter forces, black (the game's ink) with its white details and a 1-pixel white outline (up,
down, left, right; the shared NXC option `No figure outlines` turns it off), later figures in front, and every pixel a
cube drawn later in the pass forces clipped (figures behind walls). Facts and decisions: games/ant_attack.md; hooks:
asm/ant_attack_hooks.asm; sites: docs/sites/ant_attack.json.

The compose pass draws cubes (local.cube.jump) and figures (local.plotter.call) into the back buffer in map scan order,
then local.copier.call copies the buffer to the screen. The hooks record the cubes' and the figures' cells in the pass
and place the sprites when the pass is copied. The verify's model takes the figure from the call, the buffer place from
the game's own local.cell.address, the cube silhouette from running both cube drawers over an empty and a full buffer,
and cross-checks the clip against the buffer bytes at the copy (a changed figure pixel must be clipped or covered by
a later figure).
"""
import collections
import os

from . import enginekit, figoutline, hooklib, hwaddr, runchecks, scenerypaint, sitetable, tailplace, visiblecheck

GAME = 'ant_attack'
T = sitetable.load(GAME)
S = T.site
CUBE, FIGC, COPYC = S('local.cube.jump'), S('local.plotter.call'), S('local.copier.call')
CUBE_RET = S('local.cube.return')
CELL = S('local.cell.address')
DRAWERS = (S('local.cube.a'), S('local.cube.b'))
BUF0 = S('buffer.base')
GFX = S('gfx.table')
ATTR0 = hwaddr.ATTR
ROM_ORG = 0x386E                # not-address: the alt ROM image's free span starts here
ALT_PAGE = 24                   # not-address: Next page of alt ROM image 1 (0x2000-0x3FFF)
SPAGE, PPAGE = 25, 26           # not-address: Next pages of the hooks' state and of the first cached patterns (the asm's)
NPPAGE = 4                      # not-address: pages of cached patterns (banks 13 and 14)
NR_SLOT6 = hwaddr.NR_MMU0 + 6   # not-address: the MMU slot the hooks map the state into
NR_SLOT7 = hwaddr.NR_MMU0 + 7   # not-address: the MMU slot e_copy maps the stored patterns into
SLOT6, SLOT7 = 6 * 0x2000, 7 * 0x2000  # not-address: first addresses of MMU slots 6 and 7
GPG6, GPG7 = 0, 1               # not-address: the 48K game's pages at slots 6 and 7
PCODE, SILO = 0x0A00, 0x0980    # not-address: offsets of the page's code and of the silhouette in the state page
V_NF, V_NC, V_OVF, V_COVF = 0, 1, 2, 3  # not-address: offsets in the state page
NFIG, NCUBE = 8, 255            # not-address: figures with sprites a pass, cubes recorded a pass (the asm's)
PATBYTES = 128 * 128            # not-address: sprite pattern memory (128 4-bit patterns of 128 bytes)
CLIP = (8, 247, 12, 127)        # not-address: the sprite clip window the setup sets (the copied play area)
RSP, RPC, RT = 12, 24, 25       # not-address: simulator register indexes
CMP = hooklib.CMP_R             # every register, R included (patch.preserve-r: the divergence check compares it)
DEAD = 64                       # not-address: stack bytes below SP the hooks use (calls and pushes)
# patched site: (hook symbol, length, kind)
STACK_BC = 0x2D2B               # not-address: ROM STACK-BC (BASIC's USR return): JP e_bas in the alt ROM image
STACK_BC_RET = 0x2D2F           # not-address: STACK-BC after its LD IY,ERR_NR (e_bas's resume point)
HK = {CUBE: ('e_cube', 3, 'cube'), FIGC: ('e_fig', 3, 'figure'), COPYC: ('e_copy', 3, 'copy'),
      STACK_BC: ('e_bas', 3, 'basic')}
SITE_NAMES = {CUBE: 'local.cube.jump', FIGC: 'local.plotter.call', COPYC: 'local.copier.call'}
OPS = {CUBE: b'\xc3', FIGC: b'\xcd', COPYC: b'\xcd', STACK_BC: b'\xc3'}  # the patched instruction: JP / CALL
INTER_SITE = {a + k: a for a, h in HK.items() for k in range(1, h[1])}
KINDS = ('boy', 'girl', 'ant', 'other')     # the palette offset of a figure, by its graphic number (kind_of)
BODY, INSIDE, EDGE = 1, 2, 3    # pattern indexes: the graphic's data 1, data 0 inside the mask, the outline
PALT, NPAL = 0x0800, 16         # not-address: offset of the four palettes in the state page; entries a kind
BLACK, WHITE = 0x00, 0xB6       # not-address: the play area's ink and paper (black on white, not bright), as RRRGGGBB
# entries 0-3: clear, body, inside, outline; 4-15 are free colours for a paint file
PALETTE = bytes((0, BLACK, WHITE, WHITE, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0x03, 0xE0, 0x1C, 0x1F, 0xFC, 0xFF))
PLAY_ATTR = 0x38                # not-address: the play area's attribute (black ink, white paper)
COLOUR_NOTE = ('every figure: black as the game draws it, its details white, a 1-pixel white outline (the play area is '
               'black on white); fixed colours, nothing read from the screen')


def kind_of(g):
    """The kind of graphic g (the asm's kind): an index into KINDS."""
    return 1 if g < 128 else 2 if g >= 248 else 0 if 220 <= g < 240 else 3


def load_profile():
    return enginekit.load_profile(GAME)


def is_ant_attack(snap):
    """The unpatched game's bytes at every named site (machine included), in a SkoolKit snapshot or a z80tonex one."""
    if getattr(snap, 'machine', None) is None and hasattr(snap, 'banks'):
        if getattr(snap, 'is128', False):
            return False
        from types import SimpleNamespace
        snap = SimpleNamespace(machine='48K', memory=bytes(hwaddr.BANK_SIZE) + bytes(snap.banks[5]) + bytes(snap.banks[2])
                               + bytes(snap.banks[0]))
    return T.accepts(snap)


class Patch:
    name = 'Ant Attack figures -> hardware sprites over the game\'s own pixels, clipped behind walls (alt ROM, state page)'
    uses_printer_buffer = False
    keep_printer_buffer = True          # NEXLOAD's printer buffer: the stub puts 0x5B00-0x5BFF back
    hook_page_data = b''
    setup_call = 0xD000                 # not-address: the loader stub's own setup origin, outside game memory

    def __init__(self, prof=None, rom_code=None, page_code=None, outline=True):
        from .build import rom48
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code = bytes(rom_code or bytes.fromhex(h['rom']))
        code = bytearray(page_code or bytes.fromhex(h['page']))
        if not outline:
            at = self.syms['v_outl'] - SLOT6 - PCODE
            code[at:at + len(KINDS)] = bytes(len(KINDS))
        self.page_code = bytes(code)
        self.sil = bytes.fromhex(h['sil'])
        self.stub_extra = bytes.fromhex(h['setup'])
        self.tail_addr = None
        self.regblock = ROM_ORG + len(self.rom_code)
        if self.regblock + 20 > 0x3D00:
            raise ValueError('ROM hooks too long')
        if PCODE + len(self.page_code) > 0x1000:
            raise ValueError('state page code too long (the setup origin follows)')
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (STACK_BC, self.regblock + 20)     # the page from STACK-BC's JP to the register block
        rom = rom48()
        if any(b != 0xFF for b in rom[ROM_ORG:self.regblock + 20]):
            raise ValueError('alt ROM hook range is not free ($FF) in the 48K ROM')
        page = bytearray(rom[0x2000:hwaddr.BANK_SIZE])
        page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(self.rom_code)] = self.rom_code
        page[STACK_BC - 0x2000:STACK_BC - 0x2000 + 3] = OPS[STACK_BC] + self.syms['e_bas'].to_bytes(2, 'little')
        self.page = bytes(page)
        st = bytearray(0x2000)
        st[PCODE:PCODE + len(self.page_code)] = self.page_code
        st[SILO:SILO + len(self.sil)] = self.sil
        st[PALT:PALT + NPAL * len(KINDS)] = PALETTE * len(KINDS)
        self.state0 = bytes(st)
        self.sites = []
        for a, (sym, n, _k) in HK.items():
            if a < hwaddr.BANK_SIZE:
                continue                        # the ROM site is in the alt ROM page
            old = T.expected(SITE_NAMES[a])[:n]
            self.sites.append((a, old, OPS[a] + self.syms[sym].to_bytes(2, 'little')))
        self.extra_banks = {}

    def apply(self, snap):
        if not is_ant_attack(snap):
            raise ValueError('Not the supported Ant Attack snapshot')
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
        # page 25: the state, its code and silhouette; pages 26-29: the cached patterns (zero)
        self.extra_banks = {ALT_PAGE // 2: self.page + self.state0, PPAGE // 2: bytes(hwaddr.BANK_SIZE),
                            PPAGE // 2 + 1: bytes(hwaddr.BANK_SIZE)}


def build(z80, out, name, say=print):
    import hashlib
    import json
    from . import z80tonex as zt
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    plain = os.path.join(out, name + '.nex')
    pp = tailplace.PlainAltrom(keep_printer_buffer=True)
    pp.uses_printer_buffer = True       # the tail restore: the stub keeps 0x5B00-0x5BFF as the snapshot has it
    zt.convert(z80, plain, None, True, quiet=True, patch=pp, keep_printer_buffer=True)
    boots = lambda nex, p: tailplace.boot_check(nex, z80, p) + tailplace.boot_check(nex, z80, p, nexload=True)
    bad = boots(plain, pp)
    say('Boots     : with and without NEXLOAD\'s printer buffer (the stub puts 0x5B00-0x5BFF back)')
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    patch = Patch()
    spr = os.path.join(out, name + '_sprites.nex')
    zt.convert(z80, spr, None, True, quiet=True, patch=patch, keep_printer_buffer=True)
    bad2 = boots(spr, patch)
    say(tailplace.line(patch.info))
    say('Sprites   : %s  %s  boot %s' % (os.path.basename(spr), md5(spr), 'OK' if not bad2 else 'MISMATCH %s' % str(bad2[:3])[:200]))
    offp = Patch(outline=False)
    offf = os.path.join(out, name + '_nooutline.nex')
    zt.convert(z80, offf, None, True, quiet=True, patch=offp, keep_printer_buffer=True)
    bad3 = boots(offf, offp)
    b0, b1 = open(spr, 'rb').read(), open(offf, 'rb').read()
    ndiff = sum(1 for x, y in zip(b0, b1) if x != y) if len(b0) == len(b1) else -1
    say('Toggle    : "%s" %s  %s  %s, boot %s' % (figoutline.MENU, os.path.basename(offf), md5(offf),
                                                'the base with 4 bytes changed (the outline bytes)' if ndiff == 4 else
                                                'NOT four bytes from the base (%d)' % ndiff, 'OK' if not bad3 else 'MISMATCH'))
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        json.dump(dict(default=os.path.basename(spr), plain=os.path.basename(plain), colours={},
                       toggles=figoutline.toggle(os.path.basename(offf)), other=[]), f, indent=1)
    return not bad and not bad2 and not bad3 and ndiff == 4, patch


# ---------------------------------------------------------------------------------------------
# Painting: the patterns are made at run time, so a paint file changes the kinds' palettes and outline bytes
# ---------------------------------------------------------------------------------------------
COLOURS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'docs', 'profiles', GAME + '_colours.json')
RECOLOUR = {'game': GAME, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'roles': dict(made='sprites are put together from the figures at run time', kinds=KINDS, body=BODY,
                          inside=INSIDE, outline=EDGE),
            'note': 'figure parts only (the "figures" section): body, inside, outline of boy, girl, ant, other'}
scenery_map = scenerypaint.ula_map      # the city is the screen's own cells


def _state_bank(nex):
    """-> (bank number, its bytes, offset of the state page in it); ValueError for another build."""
    from . import recolour as rc
    banks = rc.banks(nex)
    patch = Patch()
    bank, at = ALT_PAGE // 2, ROM_ORG - 0x2000
    data = banks.get(bank)
    if data is None or data[at:at + len(patch.rom_code)] != patch.rom_code:
        raise ValueError('not this version\'s Ant Attack sprite build')
    return bank, data, hwaddr.BANK_SIZE // 2


def dress_figures(nex, rules):
    """A paint file's "figures" section as data: a part's colour is the palette entry it names (1-3: the default
    colour of that part; 4-15: the free colours), outline 0 clears the kind's outline byte."""
    from . import figpaint, recolour as rc
    bank, data, st = _state_bank(nex)
    new = bytearray(data)
    outl = st + Patch().syms['v_outl'] - SLOT6
    for i, k in enumerate(KINDS):
        rule = figpaint.rule_for(rules, k)
        for j, part in enumerate(figpaint.PARTS):
            if part not in rule:
                continue
            if part == 'outline':
                new[outl + i] = 1 if rule[part] else 0
            if rule[part]:
                new[st + PALT + NPAL * i + 1 + j] = PALETTE[rule[part]]
    return rc.splice(nex, {bank: bytes(new)})[0]


def recolour(nex, cmap):
    """The figures are made at run time: the map holds only the "figures" section (dress_figures)."""
    _state_bank(nex)
    if cmap:
        raise ValueError('Ant Attack: only the "figures" section can be painted')
    return nex, {'banks changed': []}


def colour_identity(peek):
    """What a paint file's keys mean: the four kinds, in the game whose unpatched named code bytes these are."""
    import hashlib
    d = hashlib.md5()
    for n in ('local.cube.jump', 'local.plotter.call', 'local.copier.call'):
        want = T.expected(n)
        d.update(bytes(peek(S(n) + i) for i in range(len(want))) if S(n) not in HK else want)
    return d.hexdigest()


# ---------------------------------------------------------------------------------------------
# The build's Next side, as the verify models it
# ---------------------------------------------------------------------------------------------
class NextState:
    def __init__(self, patch, speed=0):
        self.nr = {hwaddr.NR_TURBO: speed, NR_SLOT6: GPG6, NR_SLOT7: GPG7}
        self.attr = [[0, 0, 0, 0, 0] for _ in range(128)]
        self.pat = bytearray(PATBYTES)
        self.patp = 0
        self.sel = 0
        self.spi = self.spb = 0
        self.ports = []
        self.page = bytearray(patch.state0)
        self.ppages = [bytearray(0x2000) for _ in range(NPPAGE)]
        self.npat = self.natt = 0

    def copy(self, patch):
        n = NextState(patch)
        n.nr, n.attr, n.pat = dict(self.nr), [list(a) for a in self.attr], bytearray(self.pat)
        n.page, n.ppages = bytearray(self.page), [bytearray(p) for p in self.ppages]
        n.patp, n.spi, n.spb = self.patp, self.spi, self.spb
        return n

    def nextreg(self, reg, val):
        self.nr[reg] = val
        if 0x35 <= reg <= 0x39:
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
        """The sprite layer inside the clip window: {(x, y): (palette offset, index)} in ULA coordinates, a higher
        sprite in front."""
        out = {}
        for i in range(128):
            a0, a1, a2, a3, a4 = self.attr[i]
            if not a3 & 0x80:
                continue
            if not (a3 & 0x40 and a4 & 0x80):
                out[('not 4-bit', i)] = 1
                continue
            x = a0 + (a2 & 1) * 256 - 32
            y = a1 + (a4 & 1) * 256 - 32
            base = (a3 & 0x3F) * 256 + (128 if a4 & 0x40 else 0)
            for j in range(16):
                if not CLIP[2] <= y + j <= CLIP[3]:
                    continue
                for k in range(8):
                    b = self.pat[base + j * 8 + k]
                    for px, v in ((x + 2 * k, b >> 4), (x + 2 * k + 1, b & 15)):
                        if v and CLIP[0] <= px <= CLIP[1]:
                            out[(px, y + j)] = (a2 >> 4, v)
        return out


class _Ov:
    """64K view of the live memory; writes stay in ov."""

    def __init__(self, get):
        self.get, self.ov = get, {}

    def __getitem__(self, a):
        v = self.ov.get(a)
        return self.get(a) if v is None else v

    def __setitem__(self, a, v):
        if a >= hwaddr.BANK_SIZE:
            self.ov[a] = v

    def __len__(self):
        return 65536


class _OvP(_Ov):
    """The build: alt ROM below 0x4000, sites patched, slot 6 = the state page and slot 7 = the stored patterns while
    mapped."""

    def __init__(self, get, alt, psite, ns):
        _Ov.__init__(self, get)
        self.alt, self.psite, self.ns = alt, psite, ns
        self.romw = 0

    def _where(self, a):
        if SLOT6 <= a < SLOT7 and self.ns.nr.get(NR_SLOT6) == SPAGE:
            return self.ns.page, a - SLOT6
        if a >= SLOT7 and PPAGE <= self.ns.nr.get(NR_SLOT7) < PPAGE + NPPAGE:
            return self.ns.ppages[self.ns.nr[NR_SLOT7] - PPAGE], a - SLOT7
        return None, 0

    def __getitem__(self, a):
        if a < hwaddr.BANK_SIZE:
            return self.alt[a]
        pg, off = self._where(a)
        if pg is not None:
            return pg[off]
        v = self.ov.get(a)
        if v is not None:
            return v
        v = self.psite.get(a)
        if v is not None:
            return v
        return self.get(a)

    def __setitem__(self, a, v):
        if a < hwaddr.BANK_SIZE:
            self.romw += 1
            return
        pg, off = self._where(a)
        if pg is not None:
            pg[off] = v
        else:
            self.ov[a] = v


class _Ports:
    def __init__(self, ns=None, ports=None):
        self.ns, self.ports = ns, ports

    def read_port(self, regs, port):
        if self.ns is not None and port == hwaddr.PORT_NEXT_REG_DATA:
            return self.ns.nr.get(self.ns.sel, 0)
        return 0xFF

    def write_port(self, regs, port, value, *x):
        if self.ns is not None:
            self.ns.port(port, value)
        else:
            self.ports.append((port & 0xFF, value))


def _rw():
    from .sk import _rw_simulator
    return _rw_simulator()


def _run(sim, stop, limit=3000000):
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    pc, sp = stop
    n = 0
    while R[RPC] != pc or (sp is not None and R[RSP] != sp):
        ops[mem[R[RPC]]]()
        n += 1
        if n > limit:
            return False
    return True


def _alt(patch):
    from .build import rom48
    alt = bytearray(rom48())
    alt[0x2000:hwaddr.BANK_SIZE] = patch.page
    return alt


# ---------------------------------------------------------------------------------------------
# The model: the figures the build shows, from the calls (independent of the hooks' tables)
# ---------------------------------------------------------------------------------------------
_STOP = 0xFFF0                  # not-address: the return address pushed for a model call of the game's routines
_MSP = 0x7F00                   # not-address: a scratch stack inside the game's own stack page for model calls
SIGN = 0x8000                   # not-address: the sign bit of a 16-bit offset
CHH = (SLOT6 + 0x300) >> 8      # not-address: the asm's CHH (cube cells, high bytes)


def _row(b):
    """Buffer address -> its buffer row (signed, as the hooks' SRA)."""
    off = (b - BUF0) & 0xFFFF
    return ((off ^ SIGN) - SIGN) >> 5


def _call(get, pc, regs, stop=_STOP, limit=200000):
    """Run the game's routine at pc on a copy-on-write view of memory -> (registers, memory view)."""
    from .simpool import machine
    o = _Ov(get)
    R = list(regs)
    R[RSP] = _MSP
    o[_MSP], o[_MSP + 1] = stop & 0xFF, stop >> 8
    R[RPC] = pc
    sim = machine(_rw(), o, R, 'm')
    if not _run(sim, (stop, None), limit):
        raise RuntimeError('model call of %04X did not return' % pc)
    return sim.registers, o


def silhouette(get):
    """{offset from the cube's buffer address: forced bits} of both cube drawers, run over an empty and a full buffer;
    -> (silhouette, both drawers equal); a bit set over the empty buffer and clear over the full one (a drawer
    that inverts) makes the silhouette None: such a bit changes pixels without being forced."""
    cell = 0xB5C0               # not-address: a map cell whose cube lies inside the buffer
    regs = [0] * 28
    regs[6], regs[7] = cell >> 8, cell & 0xFF
    base = _cell(get, cell)
    out = []
    for d in DRAWERS:
        res = []
        for fill in (0x00, 0xFF):
            buf = {BUF0 + i: fill for i in range(0x1000)}
            g2 = lambda a, buf=buf: buf.get(a, get(a))
            r = list(regs)
            r[4], r[5] = 0, 31
            _r, o = _call(g2, d, r, stop=CUBE_RET)
            res.append({a: o[a] for a in range(BUF0, BUF0 + 0x1000)})
        sil = {}
        for a in range(BUF0, BUF0 + 0x1000):
            if res[0][a] & ~res[1][a]:
                return None, False
            f = ~(res[0][a] ^ res[1][a]) & 0xFF
            if f:
                sil[a - base] = f
        out.append(sil)
    return out[0], out[0] == out[1]


_CELLS = {}


def _cell(get, cell):
    v = _CELLS.get(cell)
    if v is None:
        regs = [0] * 28
        regs[6], regs[7] = cell >> 8, cell & 0xFF
        R, _o = _call(get, CELL, regs)
        v = _CELLS[cell] = R[6] << 8 | R[7]
    return v


def _attr(get, cx, cy):
    return get(ATTR0 + cy * 32 + cx) if 0 <= cx < 32 and 0 <= cy < 24 else 0


class Model:
    """The figures of the pass (graphic, cell, cubes before it, the bytes it left) and the cubes; at the copy the
    expected sprite layer."""

    def __init__(self, sil):
        self.sil = sil
        self.figs, self.cubes = [], []
        self.shown = {}
        self.overflow = self.covf = 0
        self.cross = 0
        self.odd = 0        # cells under a figure that are not black on white

    def copy(self):
        m = Model(self.sil)
        m.figs, m.cubes, m.shown = [list(f) for f in self.figs], list(self.cubes), dict(self.shown)
        m.overflow, m.covf, m.cross = self.overflow, self.covf, self.cross
        return m

    def cube(self, R):
        if len(self.cubes) >= NCUBE:
            self.covf += 1
            return 'cube overflow'
        self.cubes.append(R[6] << 8 | R[7])
        return 'cube'

    def figure(self, get, R, after):
        if len(self.figs) >= NFIG:
            self.overflow += 1
            return 'figure overflow'
        ix = R[8] << 8 | R[9]
        g = get(ix)
        cell = R[6] << 8 | R[7]
        b = _cell(get, cell)
        left = {}
        for r in range(16):
            for k in range(2):
                a = (b + 32 * r + k) & 0xFFFF
                left[a] = after(a)
        self.figs.append([g, cell, len(self.cubes), b, left])
        return 'figure'

    def pixels(self, get, f, outline=True):
        """-> ({(x, y): (palette offset, index)} visible, {(x, y)} forced pixels clipped, ink pixels)."""
        g, cell, ci, b, _left = f
        ga = GFX + (g * 64 & 0x3FFF)
        y0 = _row(b)
        xb = b & 31
        x0 = 8 * xb
        region, ink = set(), set()
        for r in range(16):
            for k in range(2):
                m, d = get(ga + 4 * r + 2 * k), get(ga + 4 * r + 2 * k + 1)
                for bit in range(8):
                    q = (x0 + 8 * k + bit, y0 + r)
                    if (~m | d) & (0x80 >> bit):
                        region.add(q)
                        if d & (0x80 >> bit):
                            ink.add(q)
        clipped = collections.Counter()
        win = {(b + 32 * r + k) & 0xFFFF: (r, k) for r in range(-1, 17) for k in range(-1, 3)}
        for c in self.cubes[ci:]:
            cb = _cell(get, c)
            for o, bits in self.sil.items():
                w = (cb + o) & 0xFFFF
                if w in win:
                    clipped[win[w]] |= bits
        shows = {q for q in region if not clipped[(q[1] - y0, (q[0] - x0) >> 3)] & (0x80 >> ((q[0] - x0) & 7))}
        ring = figoutline.outline(shows) - region if outline else set()     # no outline beside a hidden pixel only
        pal = kind_of(g)
        out, hid = {}, set()
        for q in region | ring:
            x, y = q
            r, k = y - y0, ((x - x0) >> 3)
            if clipped[(r, k)] & (0x80 >> ((x - x0) & 7)):
                if q in region:
                    hid.add(q)
                continue
            if not (CLIP[0] <= x <= CLIP[1] and CLIP[2] <= y <= CLIP[3]):
                continue
            out[q] = (pal, BODY if q in ink else INSIDE if q in region else EDGE)
        return out, hid, ink

    def copy_pass(self, get, outline=True):
        """At the copy (the buffer final): the expected layer of the pass, the clip cross-check; the pass emptied."""
        shown = {}
        per = []
        for f in self.figs:
            out, hid, ink = self.pixels(get, f, outline)
            per.append((f, hid))
            shown.update(out)
        bad = 0
        regions = [self._region(get, f) for f in self.figs]
        for i, (f, hid) in enumerate(per):
            g, cell, ci, b, left = f
            for a, v in left.items():
                ch = v ^ get(a)
                if not ch:
                    continue
                rk = (a - b) & 0xFFFF
                r, k = rk >> 5, rk & 31
                y0 = _row(b)
                for bit in range(8):
                    if ch & (0x80 >> bit):
                        q = (8 * (b & 31) + 8 * k + bit, y0 + r)
                        if q not in regions[i]:
                            continue            # a pixel the figure left as it was (mask 1): not the figure's
                        if not (CLIP[0] <= q[0] <= CLIP[1] and CLIP[2] <= q[1] <= CLIP[3]):
                            continue            # never copied to the screen; a cube near the buffer's top writes
                                                # bytes outside its silhouette there (rows 0-4)
                        later = any(q in rg for rg in regions[i + 1:])
                        if q not in hid and not later:
                            bad += 1
        self.cross += bad
        self.odd = sum(1 for cx, cy in {(x >> 3, y >> 3) for x, y in shown} if _attr(get, cx, cy) != PLAY_ATTR)
        self.shown = shown
        self.figs, self.cubes = [], []
        return bad

    @staticmethod
    def _region(get, f):
        g, cell, ci, b, _left = f
        ga = GFX + (g * 64 & 0x3FFF)
        y0 = _row(b)
        x0 = 8 * (b & 31)
        out = set()
        for r in range(16):
            for k in range(2):
                m, d = get(ga + 4 * r + 2 * k), get(ga + 4 * r + 2 * k + 1)
                for bit in range(8):
                    if (~m | d) & (0x80 >> bit):
                        out.add((x0 + 8 * k + bit, y0 + r))
        return out


def _lit(get, x, y):
    if not (0 <= x < 256 and 0 <= y < 192):
        return False
    a = hwaddr.SCREEN | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | x >> 3
    return bool(get(a) & (0x80 >> (x & 7)))


def event(patch, pc, get, R, ns, model, alt, psite, outline=True):
    """Both machines from the same state to the same resume point; the model updated; the sprite layer compared.
    -> (failures, kind, added T, (cells checked, cells with an uncovered figure pixel, original cells lit), what)."""
    from .simpool import machine
    from .z80n import install
    Sim = _rw()
    sym, n, kind = HK[pc]
    sp0 = R[RSP]
    stop = (CUBE_RET, sp0) if kind == 'cube' else (STACK_BC_RET, sp0) if kind == 'basic' else (pc + 3, sp0)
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
    try:
        reached = _run(sp, stop)
    except Exception as x:                     # a broken hook running away (a negative control)
        return fl + ['hook crashed: %s' % str(x)[:80]], kind, 0, (0, 0, 0), None
    if not reached:
        return fl + ['hook did not reach the resume point'], kind, 0, (0, 0, 0), None
    for i in CMP:
        if so.registers[i] != sp.registers[i]:
            fl.append('register %d: original %02X, patched %02X' % (i, so.registers[i], sp.registers[i]))
    if p.romw:
        fl.append('hook wrote the ROM')
    if ns.nr.get(hwaddr.NR_TURBO, 0) != speed:
        fl.append('speed not restored: entered at %d, left at %d' % (speed, ns.nr.get(hwaddr.NR_TURBO, 0)))
    if ns.nr.get(NR_SLOT6) != GPG6 or ns.nr.get(NR_SLOT7) != GPG7:
        fl.append('slots 6/7 left mapped to pages %s/%s' % (ns.nr.get(NR_SLOT6), ns.nr.get(NR_SLOT7)))
    if ports != ns.ports:
        fl.append('port writes differ %s %s' % (ports[:3], ns.ports[:3]))
    del ns.ports[:]
    top = sp.registers[RSP]
    for a in set(o.ov) | set(p.ov):
        if top - 128 <= a < top:                # below SP at the resume point: dead stack (both machines' calls)
            if a not in o.ov and top - a > DEAD:
                fl.append('stack used %d bytes below SP' % (top - a))
            continue
        if o.ov.get(a, get(a)) != p.ov.get(a, get(a)):
            fl.append('memory %04X: original %02X, patched %02X (SP %04X)' % (a, o.ov.get(a, get(a)), p.ov.get(a, get(a)), top))
            break
    after = lambda a: o.ov.get(a, get(a))
    cells, uncov, lit = set(), set(), set()
    if kind == 'cube':
        what = model.cube(R)
    elif kind == 'figure':
        what = model.figure(get, R, after)
    elif kind == 'basic':
        what = 'basic'
        model.figs, model.cubes, model.shown = [], [], {}
        if ns.layer():
            fl.append('sprites left shown at a BASIC return (Default 5)')
        if ns.page[V_NF] or ns.page[V_NC]:
            fl.append('the pass\'s lists not emptied at a BASIC return')
    else:
        bad = model.copy_pass(get, outline)
        what = 'copy'
        if model.odd:
            fl.append('play area not black on white under a figure (%d cells): the fixed colours are wrong there' % model.odd)
        if bad:
            fl.append('clip cross-check: %d changed figure pixels neither clipped nor under a later figure' % bad)
        lay = ns.layer()
        exp = model.shown
        if lay != exp:
            extra = sum(1 for k in lay if k not in exp)
            miss = sum(1 for k in exp if k not in lay)
            fl.append('sprite layer differs from the figures (%d extra, %d missing, %d other colour)' % (
                extra, miss, sum(1 for k in exp if k in lay and lay[k] != exp[k])))
        for q, v in exp.items():
            if v[1] != 1:
                continue
            cl = (q[0] >> 3, q[1] >> 3)
            cells.add(cl)
            if _lit(after, *q):
                lit.add(cl)
                if q not in lay:
                    uncov.add(cl)
    return fl, kind, sp.registers[RT] - so.registers[RT], (len(cells), len(uncov), len(lit)), what


def verify(patch, rzx_path, stop=None, progress=None, collect=0, outline=True):
    """Replay the RZX on the original; at every hook site run the original and the patched code to the same point
    and compare registers, memory, speed, slots 6 and 7 and ports; at each copy, the sprite layer against the figures
    of the pass (the model). -> (Counter, examples, states)."""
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
            h.fpat = h.wpat = 0
            h.prev = None
            h.sil = None

        def get(h, a):
            m = h.sim.memory
            a &= 0xFFFF
            return m.m[a] if hasattr(m, 'm') else m[a]

        def on_sim(h, sim):
            h.sim = sim
            c['segments'] += 1
            h.ns = NextState(patch)
            if h.sil is None:
                h.sil, same = silhouette(h.get)
                if h.sil is None:
                    h.fail('a cube drawer inverts buffer bits (no silhouette)')
                    h.sil = {}
                elif not same:
                    h.fail('the two cube drawers force different bits')
                c['silhouette bytes'] = len(h.sil)
                if bytes(f for _o, f in sorted(h.sil.items())) != bytes(x for x in patch.sil if x):
                    h.fail('the hooks\' silhouette is not the drawers\' (model)')
            h.model = Model(h.sil)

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
            h.ft = h.fn = h.fpat = 0
            if progress and n % 1000 == 0:
                progress(n, c)

        def before(h, pc):
            prev, h.prev = h.prev, pc
            if pc in INTER_SITE and prev not in (pc - 1, pc - 2):
                h.fail('jump into a patched instruction', (pc,))
            if pc not in HK:
                return
            R = h.sim.registers
            kind = HK[pc][2]
            c[kind] += 1
            want = collect and (kind != 'copy' or h.model.figs)
            snap = (list(R), bytearray(h.get(a) for a in range(65536)), h.ns.copy(patch), h.model.copy()) if want else None
            np0, na0 = h.ns.npat, h.ns.natt
            fl, kind, t, vc, what = event(patch, pc, h.get, R, h.ns, h.model, alt, psite, outline)
            if snap and what and sum(1 for s in states if s[0] == what) < collect:
                states.append((what, pc) + snap)
            c['calls: ' + str(what)] += 1
            c['pattern bytes uploaded'] += h.ns.npat - np0
            c['sprite attribute bytes'] += h.ns.natt - na0
            c['copies uploading patterns'] += h.ns.npat > np0
            h.fpat += h.ns.npat - np0
            h.wpat = max(h.wpat, h.fpat)
            c['hook T ' + kind] += t
            c['visible colour cells checked'] += vc[0]
            c['cells with a figure pixel not covered'] += vc[1]
            c['cells with the figure lit on the ULA (original)'] += vc[2]
            if kind == 'copy':
                c['sprite pixels compared'] += len(h.model.shown)
            # T added at the hook's clock: the copy's work runs at 28 MHz (about 1/8 in 3.5 MHz time)
            t35 = t / 8.0 if kind == 'copy' else t
            pk = h.pace.setdefault(kind, dict(calls=0, t=0, worst=0))
            pk['calls'] += 1
            pk['t'] += t35
            pk['worst'] = max(pk['worst'], t35)
            h.ft += t35
            h.fn += 1
            for k in fl:
                h.fail('%s: %s' % (kind, k))

    hk = H()
    play_rzx(rzx_path, hk, stop=stop)
    m = getattr(hk, 'model', None)
    c['figures beyond the sprite set'] = getattr(m, 'overflow', 0)
    c['cubes beyond the list'] = getattr(m, 'covf', 0)
    patch.pace = dict(frames=c['frames'], per=hk.pace, worst=hk.worst)
    c['most pattern bytes in a frame'] = hk.wpat
    if not c['sprite pixels compared']:
        hk.fail('no figure shown: nothing verified')
    return c, ex, states


def unit_tests(patch, states, outline=True):
    """Every captured hook state again at all four CPU speeds, from the replay's state (its sprites, patterns and
    lists, with this build's page code and silhouette) and, for the record hooks, from an empty one. -> Counter,
    failures end in FAIL!"""
    c = collections.Counter()
    alt = _alt(patch)
    psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}
    for what, pc, R, mem, ns0, m0 in states:
        for speed in hooklib.CLOCKS:
            for fresh in (False, True):
                if fresh and what == 'copy':
                    continue                    # a copy needs the pass's figures
                get = mem.__getitem__
                ns = NextState(patch, speed) if fresh else ns0.copy(patch)
                ns.page[SILO:] = patch.state0[SILO:]  # this build's page code and silhouette (lesson: units run this build)
                ns.nr[hwaddr.NR_TURBO] = speed
                model = Model(m0.sil) if fresh else m0.copy()
                if fresh:
                    ns.page[V_NF] = ns.page[V_NC] = 0
                fl, _k, _t, _v, _w = event(patch, pc, get, R, ns, model, alt, psite, outline)
                c['%s cases' % what] += 1
                if fl:
                    c['%s: %s FAIL!' % (what, fl[0])] += 1
    return c


NEGATIVES = (   # (name, hook label, replacement bytes): each must be caught by the verify or the unit cases
    ('the clip ignored (figures in front of walls)', 'neg_clip', b'\0\0\0'),
    ('the outline missing', 'v_outl', b'\0' * 4),
    ('the pass\'s figures not emptied after the copy', 'neg_rst', b'\0\0\0'),
    ('speed left at the copier\'s', 'neg_spd', b'\0' * 3),
    ('R put back one M1 off (cube hook)', 'neg_rc', b'\xd6\x14'),
    ('sprites kept at a BASIC return (Default 5)', 'neg_bas', b'\0' * 2),
    ('the figure\'s kind not stored (wrong palette)', 'neg_ink', b'\0' * 3),
    ('the ink of each first pixel of a pair lost', 'neg_pix', b'\x87'),
    ('the graphic read from the wrong record byte', 'neg_g', b'\xdd\x7e\x01'),
    ('patterns of another graphic kept in a slot (the key ignores the graphic)', 'neg_gk', b'\0' * 2),
    ('outline left beside pixels a wall hides', 'neg_trim', b'\0' * 3),
    ('a clipped figure\'s patterns left unmasked in one byte of four', 'neg_msk', b'\0'),
    ('a cube recorded into the wrong list (clip from a wrong cell)', 'neg_cub', b'\x26' + bytes([CHH])),
)


def negative_patches(patch):
    out = []
    for name, sym, new in NEGATIVES:
        a = patch.syms[sym]
        rom, page = bytearray(patch.rom_code), bytearray(patch.page_code)
        if a >= SLOT6:
            off = a - SLOT6 - PCODE
            page[off:off + len(new)] = new
        else:
            off = a - ROM_ORG
            rom[off:off + len(new)] = new
        out.append((name, Patch(patch.prof, bytes(rom), bytes(page))))
    return out


def pace_lines(patch):
    """The per-hook numbers of the last verify (T in 3.5 MHz time: the record hooks run at the caller's speed, the
    copy's work at 28 MHz). Hook time only: the copier the copy hook runs faster to repay it is not credited here (the
    pace report and the divergence check measure the passes)."""
    P = getattr(patch, 'pace', None)
    if not P:
        return []
    n = max(1, P['frames'])
    out = ['%s: %d calls, %.3f a frame, mean %.0f T added a call (worst %d)' % (
        k, v['calls'], v['calls'] / n, v['t'] / max(1, v['calls']), v['worst']) for k, v in sorted(P['per'].items())]
    tot = sum(v['t'] for v in P['per'].values())
    out.append('mean: %.0f T added a frame (pace %.3f)' % (tot / n, 69888 / (69888 + tot / n)))
    w = P['worst']
    out.append('worst frame (%d): %d T added by %d hook calls (of 69888, pace %.3f)' % (
        w[1], w[0], w[2], 69888 / (69888 + w[0])))
    return out


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : %s (cube, figure and copy hooks: each figure a sprite over the pixels, clipped behind walls)' % GAME)
    ok, patch = build(z80, out, name, say)
    say('Colours   : %s' % COLOUR_NOTE)
    for r in list(a.rzx or []):
        quick = getattr(a, 'quick', None)
        c, ex, states = verify(patch, r, stop=quick, collect=4)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        u = unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
        if not u:
            fails['no unit case captured'] = 1
        offp = Patch(outline=False)
        nq = min(quick or 3000, 3000)
        co = verify(offp, r, stop=nq, outline=False)[0]
        fails.update({'no outline: ' + k: v for k, v in co.items() if k.endswith('!')})
        outcomes = {}
        for nm, q in negative_patches(patch):
            nc = verify(q, r, stop=nq)[0]
            nu = unit_tests(q, states)
            outcomes[nm] = any(k.endswith('!') for k in nc) or any(k.endswith('FAIL!') for k in nu)
        runchecks.negatives(runchecks.RUN, outcomes)
        missed = [k for k, v in outcomes.items() if not v]
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        say('Units     : %s; negative controls: %d of %d caught' % (
            ', '.join('%s %d' % (k, v) for k, v in sorted(u.items())), len(outcomes) - len(missed), len(outcomes)))
        ok = ok and not fails
        say('Verify    : %s  %d frames, %d segments, %d cube hooks, %d figure hooks, %d copies, %d sprite pixels, '
            'silhouette %d bytes, no-outline build %d frames -> %s' % (
                os.path.basename(str(r)), c['frames'], c['segments'], c['cube'], c['figure'], c['copy'],
                c['sprite pixels compared'], c['silhouette bytes'], co['frames'],
                'IDENTICAL' if not fails else 'FAILED %s' % fails))
        say('Calls     : %s' % ', '.join('%s %d' % (k[7:], v) for k, v in sorted(c.items()) if k.startswith('calls: ')))
        for ln in pace_lines(patch):
            say('Pace      : ' + ln)
        say('Uploads   : %d pattern bytes (%d copies uploaded patterns, worst frame %d bytes), %d sprite attribute bytes' % (
            c['pattern bytes uploaded'], c['copies uploading patterns'], c['most pattern bytes in a frame'],
            c['sprite attribute bytes']))
        say('Figures   : beyond the sprite set %d, cubes beyond the list %d' % (
            c['figures beyond the sprite set'], c['cubes beyond the list']))
        method = ('at every copy, the colour cells under each shown figure\'s ink pixels in the play area: lit on the '
                  'ULA in the original, and lit with no opaque sprite pixel over them in the build')
        say('Colours   : method: %s; %d cells checked, %d with a figure pixel not covered, %d lit in the original' % (
            method, c['visible colour cells checked'], c['cells with a figure pixel not covered'],
            c['cells with the figure lit on the ULA (original)']))
        visiblecheck.report(runchecks.RUN, method, c['visible colour cells checked'],
                            c['cells with a figure pixel not covered'], c['cells with the figure lit on the ULA (original)'])
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:220]))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
