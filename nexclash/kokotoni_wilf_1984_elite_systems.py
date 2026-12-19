"""Kokotoni Wilf (Elite Systems, 1984, 48K) - engine 'kokotoni_wilf_1984_elite_systems': every figure a hardware
sprite over the game's own XOR pixels (patch.xor-overlay-keep-ula), the figure colours the game paints kept in a
hidden attribute copy (patch.attribute-shadow). Facts and decisions: games/kokotoni_wilf_1984_elite_systems.md; hooks:
asm/kokotoni_wilf_1984_elite_systems_hooks.asm; sites: docs/sites/kokotoni_wilf_1984_elite_systems.json.

The object loop (local.objloop.entry) copies each 25-byte record of figure.table (Wilf first) to the workspace
local.workspace, processes it (local.objloop.body: erase, appear or move, all XOR) and copies it back. The hook right
after the processing (local.objloop.after) shows the record's committed image at its committed place on sprites
(see-through, the figure's ink, a black 4-neighbour outline from four copies one pixel off) or hides them (state 0).
The other objects' painter sets the ink of every cell they cover and Wilf's collision test reads the cell he touches
(inks 3/5/6 deadly, bright), so the colours are game logic: the painter's store (local.attr.store) and that read
(local.attr.read) go to the shadow, a Next page mapped at slot 6 during the hook; the room draw (local.room.call_a/_b)
hides every sprite and copies the new room's colours into the shadow. The ULA keeps the room's own colours.
"""
import collections
import os

from . import enginekit, hooklib, hwaddr, runchecks, sitetable, tailplace, visiblecheck

GAME = 'kokotoni_wilf_1984_elite_systems'
T = sitetable.load(GAME)
S = T.site
WS = S('local.workspace')
TABLE, SIZE, COUNT = S('figure.table'), S('figure.size'), S('local.obj.count')
F_W, F_H, F_X, F_Y = S('local.img.width'), S('local.img.height'), S('figure.x'), S('figure.y')
F_STATE, F_IMG, F_INK = S('figure.flags'), S('figure.sprite'), S('figure.colour')
AFTER, STORE, READ = S('local.objloop.after'), S('local.attr.store'), S('local.attr.read')
ROOM_A, ROOM_B, ROOM = S('local.room.call_a'), S('local.room.call_b'), S('local.room.draw')
MARK, UNMARK, PLOT = S('local.item.mark'), S('local.item.unmark'), S('local.fx.plot')
FX = tuple(S('local.fx.cell_' + k) for k in 'abcd')
MASK_T, P_FLAG = S('local.sys.mask_t'), S('local.sys.p_flag')
ATTR0, NCELL = hwaddr.ATTR, hwaddr.ATTR_END - hwaddr.ATTR + 1
ROM_ORG = 0x386E                # not-address: the alt ROM image's free span starts here
ALT_PAGE = 24                   # not-address: Next page of alt ROM image 1 (0x2000-0x3FFF)
SHPAGE = 25                     # not-address: Next page of the attribute shadow (the asm's SHPAGE)
NR_SLOT6 = hwaddr.NR_MMU0 + 6   # not-address: the MMU slot a hook maps the shadow into
SHIFT = 0x8000                  # not-address: shadow cell = attribute cell + 0x8000 while mapped
SLOT6 = 6 * 0x2000              # not-address: the first address of MMU slot 6 (8K slots)
NFIG, NBLK, SPF = 6, 4, 20      # not-address: figures with sprites, blocks a figure, sprites a figure (the asm's)
SCRBOT = 175                    # not-address: ROM PIXEL-ADD's bottom line
# patched site: (hook symbol, length, opcode, kind, resume = address both machines run to)
HK = {AFTER: ('e_obj', 3, 0xC3, 'figure', AFTER + 3),
      STORE: ('e_paint', 5, 0xC3, 'paint', STORE + 5),
      READ: ('e_read', 4, 0xC3, 'read', READ + 4),
      ROOM_A: ('e_room', 3, 0xCD, 'room', ROOM_A + 3),
      ROOM_B: ('e_room', 3, 0xCD, 'room', ROOM_B + 3),
      MARK: ('e_mark', 3, 0xC3, 'store', MARK + 3),
      UNMARK: ('e_unmark', 4, 0xC3, 'store', UNMARK + 4),
      FX[0]: ('e_fxa', 4, 0xC3, 'store', FX[0] + 4),
      FX[1]: ('e_fxb', 4, 0xC3, 'store', FX[1] + 4),
      FX[2]: ('e_fxc', 3, 0xC3, 'store', FX[2] + 3),
      FX[3]: ('e_fxd', 3, 0xC3, 'store', FX[3] + 3),
      PLOT: ('e_plot', 3, 0xCD, 'plot', PLOT + 3)}
SITE_NAMES = {AFTER: 'local.objloop.after', STORE: 'local.attr.store', READ: 'local.attr.read',
              ROOM_A: 'local.room.call_a', ROOM_B: 'local.room.call_b', MARK: 'local.item.mark',
              UNMARK: 'local.item.unmark', PLOT: 'local.fx.plot'}
SITE_NAMES.update({a: 'local.fx.cell_' + k for a, k in zip(FX, 'abcd')})


def keep_ink(pc, get):
    """The ink bits a colour store leaves in the shadow (and in the build's ULA cell) from the cell's old value."""
    if pc in (MARK, UNMARK):
        return 7                                # BRIGHT / FLASH set or cleared on the cell read back
    if pc == PLOT:                              # ROM PO-ATTR: MASK_T's ink bits kept, none with INK 9
        return 0 if get(P_FLAG) & 0x10 else get(MASK_T) & 7
    return 0                                    # the effect's constant colour
INTERIORS = tuple(a + k for a, h in HK.items() for k in range(1, h[1]))
INTER_SITE = {a + k: a for a, h in HK.items() for k in range(1, h[1])}
CMP = hooklib.CMP               # every register but R (the game never reads R: survey exec.game_reads_r false), T, MEMPTR
DEAD = 40                       # not-address: stack bytes below SP the hooks use (calls and pushes)
RSP, RPC, RT = 12, 24, 25       # not-address: simulator register indexes
DEFINK = 15                     # not-address: palette offset for ink 0 (Wilf's record; he never paints): bright white
COLOUR_NAMES = {'every figure': "its own ink (workspace figure.colour); ink 0 (Wilf, never paints) -> bright white, "
                                "an agent-chosen default (the owner may change it)",
                'outline': 'black, 1 pixel, 4-neighbour'}


def load_profile():
    return enginekit.load_profile(GAME)


def is_kokotoni_wilf_1984_elite_systems(snap):
    """The unpatched game's bytes at every named site (machine included), in a SkoolKit snapshot or a z80tonex one."""
    if getattr(snap, 'machine', None) is None and hasattr(snap, 'banks'):
        if getattr(snap, 'is128', False):
            return False
        from types import SimpleNamespace
        snap = SimpleNamespace(machine='48K', memory=bytes(hwaddr.BANK_SIZE) + bytes(snap.banks[5]) + bytes(snap.banks[2])
                               + bytes(snap.banks[0]))
    return T.accepts(snap)


class Patch:
    name = 'Kokotoni Wilf figures -> hardware sprites over the XOR figures, attribute shadow (alt ROM, stateless)'
    uses_printer_buffer = False
    hook_page_data = b''
    setup_call = 0xD000                 # not-address: the loader stub's own setup origin, outside game memory

    def __init__(self, prof=None, rom_code=None):
        from .build import rom48
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code = rom_code or bytes.fromhex(h['rom'])
        self.stub_extra = bytes.fromhex(h['setup'])
        self.tail_addr = None
        self.regblock = ROM_ORG + len(self.rom_code)
        if self.regblock + 20 > 0x3D00:
            raise ValueError('ROM hooks too long')
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (ROM_ORG, self.regblock + 20)
        rom = rom48()
        if any(b != 0xFF for b in rom[ROM_ORG:self.regblock + 20]):
            raise ValueError('alt ROM hook range is not free ($FF) in the 48K ROM')
        page = bytearray(rom[0x2000:hwaddr.BANK_SIZE])
        page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(self.rom_code)] = self.rom_code
        self.page = bytes(page)
        self.sites = []
        for a, (sym, n, op, _k, _r) in HK.items():
            old = T.expected(SITE_NAMES[a])[:n]
            self.sites.append((a, old, (bytes([op]) + self.syms[sym].to_bytes(2, 'little')).ljust(n, b'\0')))
        self.extra_banks = {}

    def apply(self, snap):
        if not is_kokotoni_wilf_1984_elite_systems(snap):
            raise ValueError('Not the supported Kokotoni Wilf snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        n = hwaddr.BANK_SIZE
        for a, old, new in self.sites:
            cur = bytes(ram[a - n:a - n + len(old)])
            if cur != old:
                raise ValueError('unexpected code at %04X (%s, expected %s)' % (a, cur.hex(), old.hex()))
        for a, old, new in self.sites:
            ram[a - n:a - n + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:n]), bytes(ram[n:2 * n]), bytes(ram[2 * n:])
        self.info = tailplace.place(self, snap)
        self.extra_banks = {ALT_PAGE // 2: self.page + bytes(8192)}    # page 25 (the shadow) starts empty


def build(z80, out, name, say=print):
    import hashlib
    from . import z80tonex as zt
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    plain = os.path.join(out, name + '.nex')
    pp = tailplace.PlainAltrom()
    zt.convert(z80, plain, None, True, quiet=True, patch=pp)
    bad = tailplace.boot_check(plain, z80, pp)
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    patch = Patch()
    spr = os.path.join(out, name + '_sprites.nex')
    zt.convert(z80, spr, None, True, quiet=True, patch=patch)
    bad2 = tailplace.boot_check(spr, z80, patch)
    say(tailplace.line(patch.info))
    say('Sprites   : %s  %s  boot %s' % (os.path.basename(spr), md5(spr), 'OK' if not bad2 else 'MISMATCH %s' % str(bad2[:3])[:200]))
    return not bad and not bad2, patch


# ---------------------------------------------------------------------------------------------
# The build's Next side, as the verify models it
# ---------------------------------------------------------------------------------------------
class NextState:
    def __init__(self, speed=0):
        self.nr = {hwaddr.NR_TURBO: speed, NR_SLOT6: 0}
        self.attr = [[0, 0, 0, 0, 0] for _ in range(128)]
        self.pat = bytearray(hwaddr.BANK_SIZE)
        self.patp = 0
        self.sel = 0
        self.ports = []

    def nextreg(self, reg, val):
        self.nr[reg] = val
        if 0x35 <= reg <= 0x39:
            self.attr[self.nr.get(0x34, 0) & 0x7F][reg - 0x35] = val

    def port(self, port, val):
        if port & 0xFF == 0x5B:
            self.pat[self.patp % hwaddr.BANK_SIZE] = val
            self.patp += 1
        elif port == hwaddr.PORT_SPRITE_SLOT:
            self.patp = (val & 0x3F) * 256 + (128 if val & 0x80 else 0)
        elif port == hwaddr.PORT_NEXT_REG_SELECT:
            self.sel = val
        else:
            self.ports.append((port & 0xFF, val))

    def visible(self, i):
        return bool(self.attr[i][3] & 0x80)

    def pixels(self, i):
        """Ink pixels of 4-bit sprite i in ULA coordinates (rows inside the screen) and its palette offset."""
        a0, a1, a2, a3, a4 = self.attr[i]
        out = set()
        if not (a3 & 0x40 and a4 & 0x80):
            return None, None
        x = a0 + (a2 & 1) * 256 - 32
        y = a1 + (a4 & 1) * 256 - 32
        base = (a3 & 0x3F) * 256 + (128 if a4 & 0x40 else 0)
        for j in range(16):
            if not 0 <= y + j < 192:
                continue
            for k in range(8):
                b = self.pat[base + j * 8 + k]
                if b >> 4:
                    out.add((x + 2 * k, y + j))
                if b & 15:
                    out.add((x + 2 * k + 1, y + j))
        return out, a2 >> 4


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
    """The build: alt ROM below 0x4000, sites patched, the ULA colours = vis, slot 6 = the shadow when mapped."""

    def __init__(self, get, alt, psite, ns, vis, sh):
        _Ov.__init__(self, get)
        self.alt, self.psite, self.ns, self.vis, self.sh = alt, psite, ns, vis, sh
        self.romw, self.shw = 0, {}

    def _mapped(self, a):
        return SLOT6 <= a < SLOT6 + 0x2000 and self.ns.nr.get(NR_SLOT6) == SHPAGE

    def __getitem__(self, a):
        if a < hwaddr.BANK_SIZE:
            return self.alt[a]
        if self._mapped(a):
            v = self.shw.get(a)
            off = a - SHIFT - ATTR0
            return v if v is not None else (self.sh[off] if 0 <= off < NCELL else 0)
        v = self.ov.get(a)
        if v is not None:
            return v
        v = self.psite.get(a)
        if v is not None:
            return v
        if ATTR0 <= a < ATTR0 + NCELL:
            return self.vis[a - ATTR0]
        return self.get(a)

    def __setitem__(self, a, v):
        if a < hwaddr.BANK_SIZE:
            self.romw += 1
        elif self._mapped(a):
            self.shw[a] = v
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


def _run(sim, stop, limit=3000000):
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while R[RPC] != stop:
        ops[mem[R[RPC]]]()
        n += 1
        if n > limit:
            return False
    return True


def expected_figure(get):
    """-> None (no sprite: state 0 or an image the hooks do not show) or (ink pixel set, ink, blocks) from the
    workspace: the image W bytes x H lines at (x, 175 - y), as the XOR plotters draw it."""
    w, h, x, y = get(WS + F_W), get(WS + F_H), get(WS + F_X), get(WS + F_Y)
    if not get(WS + F_STATE) or y > SCRBOT or not w or not h:
        return None
    bw, bh = (w + 1) // 2, (h + 15) // 16
    if bw * bh > NBLK:
        return None
    g = get(WS + F_IMG) | get(WS + F_IMG + 1) << 8
    top = SCRBOT - y
    px = set()
    for r in range(h):
        if not 0 <= top + r < 192:
            continue
        for c in range(w):
            b = get((g + r * w + c) & 0xFFFF)
            for k in range(8):
                if b & (0x80 >> k):
                    px.add((x + 8 * c + k, top + r))
    return px, get(WS + F_INK) & 7 or DEFINK, bw * bh


def sprite_check(ns, fig, exp):
    """Failures of figure fig's 20 sprites against expected_figure()."""
    first = 1 + fig * SPF
    fl = []
    if exp is None:
        if any(ns.visible(first + i) for i in range(SPF)):
            fl.append('a sprite shown for a figure that has none')
        return fl
    px, ink, nb = exp
    col, outl = set(), [set() for _ in range(4)]
    for b in range(NBLK):
        for j in range(5):
            i = first + 5 * b + j
            if b >= nb:
                if ns.visible(i):
                    fl.append('an unused block sprite shown')
                continue
            if not ns.visible(i):
                fl.append('a block sprite hidden')
                continue
            p, pal = ns.pixels(i)
            if p is None:
                fl.append('not a 4-bit sprite')
                continue
            if pal != (ink if j == 4 else 0):
                fl.append('palette offset %d, expected %d' % (pal, ink if j == 4 else 0))
            (col if j == 4 else outl[j]).update(p)
    if col != px:
        fl.append('sprite pixels differ from the figure image (%d extra, %d missing)' % (len(col - px), len(px - col)))
    for j, (dx, dy) in enumerate(((-1, 0), (1, 0), (0, -1), (0, 1))):
        want = {(a + dx, b + dy) for a, b in px if 0 <= b + dy < 192}
        if outl[j] != want:
            fl.append('outline copy %d differs from the image moved (%d, %d)' % (j, dx, dy))
    return fl


def event(patch, pc, get, R, ns, alt, psite, vis, sh):
    """Both machines from the same state to the same resume point. -> (failures, kind, hook T)."""
    from .simpool import machine
    from .z80n import install
    Sim = _rw()
    sym, n, op, kind, stop = HK[pc]
    ns.vc = (0, 0, 0)
    fl = []
    ports = []
    o = _Ov(get)
    so = machine(Sim, o, list(R), 'o')
    so.set_tracer(_Ports(ports=ports))
    if not _run(so, stop):
        fl.append('original did not reach the resume point')
    p = _OvP(get, alt, psite, ns, vis, sh)
    sp = machine(Sim, p, list(R), 'p')
    install(sp, ns.nextreg)
    sp.set_tracer(_Ports(ns=ns))
    speed = ns.nr.get(hwaddr.NR_TURBO, 0)
    try:
        reached = _run(sp, stop)
    except Exception as x:                     # a broken hook running away (a negative control)
        return fl + ['hook crashed: %s' % str(x)[:80]], kind, 0
    if not reached:
        return fl + ['hook did not reach the resume point'], kind, 0
    for i in CMP:
        if so.registers[i] != sp.registers[i]:
            fl.append('register %d: original %02X, patched %02X' % (i, so.registers[i], sp.registers[i]))
    if p.romw:
        fl.append('hook wrote the ROM')
    if ns.nr.get(hwaddr.NR_TURBO, 0) != speed:
        fl.append('speed not restored: entered at %d, left at %d' % (speed, ns.nr.get(hwaddr.NR_TURBO, 0)))
    if ns.nr.get(NR_SLOT6) != 0:
        fl.append('slot 6 left mapped to page %d' % ns.nr.get(NR_SLOT6))
    if ports != ns.ports:
        fl.append('port writes differ %s %s' % (ports[:3], ns.ports[:3]))
    del ns.ports[:]
    ao = {a - ATTR0: v for a, v in o.ov.items() if ATTR0 <= a < ATTR0 + NCELL}
    ap = {a - ATTR0: v for a, v in p.ov.items() if ATTR0 <= a < ATTR0 + NCELL}
    sw = {a - SHIFT - ATTR0: v for a, v in p.shw.items()}
    if any(not 0 <= k < NCELL for k in sw):
        fl.append('shadow write outside the attribute copy')
    if kind == 'paint':
        if ap:
            fl.append('the painter wrote the ULA colours')
        if sw != ao:
            fl.append('shadow writes differ from the original colour writes')
    elif kind in ('store', 'plot'):
        if ap != ao:
            fl.append('ULA colour writes differ')
        if sw != ao:
            fl.append('shadow writes differ from the original colour writes')
        k = keep_ink(pc, get)                   # the build stored a value computed from its own ULA cell
        ap = {i: (v & ~k) | (vis[i] & k) for i, v in ap.items()}
    elif kind == 'room':
        if ap != ao:
            fl.append('room draw colour writes differ')
    elif ap or sw:
        fl.append('colour writes by a %s hook' % kind)
    top = sp.registers[RSP]
    for a in set(o.ov) | set(p.ov):
        if ATTR0 <= a < ATTR0 + NCELL:
            continue
        if top - 64 <= a < top:                 # below SP at the resume point: dead stack (both machines' calls)
            if a not in o.ov and top - a > DEAD:
                fl.append('stack used %d bytes below SP' % (top - a))
            continue
        if o.ov.get(a, get(a)) != p.ov.get(a, get(a)):
            fl.append('memory %04X: original %02X, patched %02X (SP %04X)' % (a, o.ov.get(a, get(a)), p.ov.get(a, get(a)), top))
            break
    ns.vc = (len(ao), len(ap), sum(1 for i, v in ao.items() if v != vis[i])) if kind == 'paint' else (0, 0, 0)
    for k, v in ap.items():                     # commit the build's state
        vis[k] = v
    for k, v in sw.items():
        if 0 <= k < NCELL:
            sh[k] = v
    if kind == 'room':
        if bytes(sh) != bytes(vis):
            fl.append('shadow not a copy of the new room colours')
        if any(ns.visible(i) for i in range(128)):
            fl.append('a sprite still shown after the room draw')
    return fl, kind, sp.registers[RT] - so.registers[RT]


def verify(patch, rzx_path, stop=None, progress=None, collect=0):
    """Replay the RZX on the original; at every hook site run the original and the patched code to the same point
    and compare registers, memory, colour writes (ULA and shadow) and, after the object hook, the figure's sprites
    against its image; every frame: the shadow equals the original's colours. -> (Counter, examples, states)."""
    from .simrun import play_rzx
    c = collections.Counter()
    ex = collections.defaultdict(list)
    states = []
    alt = _alt(patch)
    psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}
    stops = {h[4] for h in HK.values()}

    class H:
        write_filter = set(range(ATTR0, ATTR0 + NCELL))

        def __init__(h):
            h.sim = None
            h.frame = 0
            h.room_end = None
            h.in_site = None
            h.pace = {}
            h.ft = h.fn = 0
            h.worst = (0, 0, 0)

        def get(h, a):
            m = h.sim.memory
            return m.m[a] if hasattr(m, 'm') else m[a]

        def on_sim(h, sim):
            h.sim = sim
            c['segments'] += 1
            h.ns = NextState()
            h.vis = bytearray(h.get(ATTR0 + i) for i in range(NCELL))
            h.sh = bytearray(h.vis)             # the stub's setup copies the colours into the shadow
            h.stale = set()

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
            if h.sim is None or h.room_end is not None or h.in_site is not None:
                c['frames ending inside a patched span (not compared)'] += h.sim is not None and h.in_site is not None
                return
            a = bytes(h.get(ATTR0 + i) for i in range(NCELL))
            c['frames checked: shadow == original colours'] += 1
            if a != bytes(h.sh):
                diff = {i for i in range(NCELL) if a[i] != h.sh[i]}
                if diff - h.stale:
                    h.fail('shadow differs from the original colours', (len(diff - h.stale),))
                else:                           # a read or a paint of such a cell fails at its hook
                    c['frames with stale shadow cells only (ULA-only writes, no hook read them)'] += 1
            d = sum(1 for x, y in zip(a, h.vis) if x != y)
            if d:
                c['frames the ULA shows other colours than the original (clash removed)'] += 1
                c['cells (all frames) with the clash removed'] += d

        def on_write(h, a, v, pc, mem):
            if h.room_end is not None or h.in_site is not None:
                return                          # inside a patched span: the event did it
            if True:                            # any other writer reaches the
                c['colour writes outside the hooks (ULA only)'] += 1    # ULA only: the cell is stale in the shadow
                if len(ex['colour writes outside the hooks (pc, cell)']) < 5:
                    ex['colour writes outside the hooks (pc, cell)'].append((h.frame, pc, a))
                h.vis[a - ATTR0] = v
                h.stale.add(a - ATTR0)

        def before(h, pc):
            if h.room_end is not None and pc == h.room_end:
                h.room_end = None
            if h.in_site is not None and pc == HK[h.in_site][4]:
                h.in_site = None
            if pc in INTER_SITE and INTER_SITE[pc] != h.in_site:
                h.fail('jump into a patched instruction', (pc,))
            if pc in HK:
                h.in_site = pc
            if pc not in HK or h.room_end is not None:
                return
            R = h.sim.registers
            kind = HK[pc][3]
            c[kind] += 1
            fig = None
            if kind == 'figure':
                sp = R[RSP]
                rec = h.get(sp) | h.get(sp + 1) << 8
                fig, rem = divmod(rec - TABLE, SIZE)
                if rem or not 0 <= fig:
                    h.fail('object hook with no record on the stack', (rec,))
                    fig = None
            fl, kind, t = event(patch, pc, h.get, R, h.ns, alt, psite, h.vis, h.sh)
            c['hook T ' + kind] += t
            c['visible colour cells checked'] += h.ns.vc[0]
            c['cells still holding a figure colour'] += h.ns.vc[1]
            c['cells the original painted other than the room colour'] += h.ns.vc[2]
            pk = h.pace.setdefault(kind, dict(calls=0, t=0, worst=0, bytes=0))
            pk['calls'] += 1
            pk['t'] += t
            pk['worst'] = max(pk['worst'], t)
            pk['bytes'] += hwaddr.ATTR_SIZE if kind == 'room' else 0
            h.ft += t
            h.fn += 1
            if kind == 'figure' and fig is not None and fig < NFIG:
                exp = expected_figure(h.get)
                c['figure checks'] += 1
                if exp:
                    c['figures shown'] += 1
                    c['sprite pixels compared'] += len(exp[0])
                fl += sprite_check(h.ns, fig, exp)
            elif kind == 'figure' and fig is not None:
                c['figures beyond the sprite set (no sprite)'] += 1
            if kind == 'room':
                h.room_end = HK[pc][4]
                h.stale.clear()
            for k in fl:
                h.fail('%s: %s' % (kind, k))
            if collect and sum(1 for s in states if s[0] == kind) < collect:
                states.append((kind, pc, list(R), bytearray(h.get(a) for a in range(65536))))

    hk = H()
    play_rzx(rzx_path, hk, stop=stop)
    patch.pace = dict(frames=c['frames'], per=hk.pace, worst=hk.worst)
    if not c['figure checks']:
        hk.fail('no figure hook reached: nothing verified')
    return c, ex, states


def unit_tests(patch, states, neg=False):
    """Every captured hook state again at all four CPU speeds, with every ULA colour cell different from the shadow:
    registers, memory and the speed restored, the figure's sprites (a hidden-state case too: state 0 hides).
    -> Counter, failures end in FAIL!"""
    c = collections.Counter()
    alt = _alt(patch)
    psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}
    for kind, pc, R, mem in states:
        if kind == 'room':
            continue                            # 770,000 T a draw: the replay covers it
        for speed in hooklib.CLOCKS:
            for hide in ((False, True) if kind == 'figure' else (False,)):
                m = bytearray(mem)
                if hide:
                    m[WS + F_STATE] = 0
                get = m.__getitem__
                ns = NextState(speed)
                sh = bytearray(get(ATTR0 + i) for i in range(NCELL))
                vis = bytearray(x ^ 0x3F for x in sh)  # every ULA cell differs from the shadow (ink and paper)
                if kind == 'figure':                # every sprite of the figure shown first: a hide must clear them
                    for i in range(128):
                        ns.attr[i] = [40, 40, 0, 0xC0, 0x80]
                fl, _k, _t = event(patch, pc, get, R, ns, alt, psite, vis, sh)
                if kind == 'figure':
                    sp = R[RSP]
                    fig = ((get(sp) | get(sp + 1) << 8) - TABLE) // SIZE
                    if fig < NFIG:
                        fl += sprite_check(ns, fig, expected_figure(get))
                c['%s cases' % kind] += 1
                if fl:
                    c['%s: %s FAIL!' % (kind, fl[0])] += 1
    return c


NEGATIVES = (   # (name, hook label, replacement bytes): each must be caught by the verify or the unit cases
    ('state test skipped (hidden figures shown)', 'neg_state', b'\0\0'),
    ('painter store reaches nothing (shadow not painted)', 'neg_paint', b'\0'),
    ('read of the ULA instead of the shadow', 'neg_read', b'\0\0'),
    ('room draw leaves the sprites', 'neg_room', b'\0\0\0'),
    ('shadow not copied after the room draw', 'neg_copy', b'\0\0'),
    ('left pixel of each pair lost', 'neg_pix', b'\x3e\x00'),
    ('effect colour store skips the shadow', 'neg_fx', b'\0\0\0'),
)


def negative_patches(patch):
    out = []
    for name, sym, new in NEGATIVES:
        q = Patch(patch.prof)
        off = q.syms[sym] - ROM_ORG
        code = bytearray(q.rom_code)
        code[off:off + len(new)] = new
        q = Patch(patch.prof, bytes(code))
        out.append((name, q))
    return out


def pace_lines(patch):
    """The per-hook numbers of the last verify (T of the clock the hook ran at, the hooks' added cost over the original)."""
    P = getattr(patch, 'pace', None)
    if not P:
        return []
    n = max(1, P['frames'])
    out = ['%s: %d calls, %.3f a frame, mean %.0f T added a call (worst %d), %d bytes moved in block operations a call' % (
        k, v['calls'], v['calls'] / n, v['t'] / max(1, v['calls']), v['worst'], v['bytes'] / max(1, v['calls']))
        for k, v in sorted(P['per'].items())]
    w = P['worst']
    out.append('worst frame (%d): %d T added by %d hook calls, frame length 69888 T' % (w[1], w[0], w[2]))
    return out


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : %s (object loop hook, XOR figures as sprites over the pixels, colours shadowed)' % GAME)
    ok, patch = build(z80, out, name, say)
    say('Colours   : %s' % '; '.join('%s %s' % (k, v) for k, v in COLOUR_NAMES.items()))
    for r in list(a.rzx or []):
        quick = getattr(a, 'quick', None)
        c, ex, states = verify(patch, r, stop=quick, collect=6)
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
        say('Verify    : %s  %d frames, %d segments, %d figure hooks, %d paint, %d read, %d room, %d store, %d plot, '
            '%d figure checks, %d figures shown, %d sprite pixels -> %s' % (
                os.path.basename(str(r)), c['frames'], c['segments'], c['figure'], c['paint'], c['read'], c['room'],
                c['store'], c['plot'],
                c['figure checks'], c['figures shown'], c['sprite pixels compared'],
                'IDENTICAL' if not fails else 'FAILED %s' % fails))
        for ln in pace_lines(patch):
            say('Pace      : ' + ln)
        say('Colours   : method: at each figure attribute paint (0x7239) the cells the original wrote are compared with the ULA cells after the hook; '
            '%d visible colour cells checked, %d still holding a figure colour, the original painted %d' % (
                c['visible colour cells checked'], c['cells still holding a figure colour'],
                c['cells the original painted other than the room colour']))
        visiblecheck.report(runchecks.RUN, 'ULA cells compared before and after the figure attribute paint hook (0x7239)',
                            c['visible colour cells checked'], c['cells still holding a figure colour'],
                            c['cells the original painted other than the room colour'])
        say('Colour map: %s' % '; '.join('%s %d' % (k, v) for k, v in sorted(c.items()) if k.startswith(('frames', 'cells'))))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:220]))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
