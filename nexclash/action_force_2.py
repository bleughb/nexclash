"""Action Force II (48K) - engine 'action_force_2': the five figure records as hardware sprites over a scenery-only
screen. Facts and decisions: games/action_force_2.md; hooks: asm/action_force_2_hooks.asm; the game's places: the sites
table docs/sites/action_force_2.json (no game address stands in this module).

Each frame the game composes, per active record, a window of tiles in a buffer, overlays every record whose box meets
the window (mask AND, data OR; records 4..1, then the foreground pass over flagged cells, then record 0) and copies the
windows to the screen. The build turns both overlay stores into CP (HL) (same length and time): the windows, and so the
screen, keep the scenery. The commit hook after the second window copy shows each active record as four 16 x 16 4-bit
sprites built from its live image bytes (records 1-4 lose the cells the foreground pass draws over them, the game's own
cell rule): the outline in the most common ink of the screen cells under the box, the body (the pixels the original's
mask clears) solid in the paper of its own cell (the owner's look of 2026-12-20, "Solid body"); the clear, fill and scene-redraw hooks
hide every sprite. The verify replays the ORIGINAL: at every overlay the original against the store-patched overlay
(registers, time, memory outside the window buffer), at every hook site the original against the patched code, and at
every commit the sprite layer against the records' image bytes and, pixel by pixel, against the original's screen.
"""
import collections
import copy
import hashlib
import os

from . import enginekit, hooklib, hwaddr, runchecks, sitetable, tailplace, visiblecheck

ENGINE = 'action_force_2'
T = sitetable.load(ENGINE)
S = T.site
STORE_AT = S('plotter.write')                    # AND (HL) / LD (HL),A / LD A,(DE) / OR (HL) / LD (HL),A
STORES = (STORE_AT + 1, STORE_AT + 4)            # the two LD (HL),A: -> CP (HL)
OVERLAY = S('local.figure.overlay')
COM = S('local.commit')
OLD = S('local.compose.old')                      # the CALL of the tile compose for a record's old place
CLEAR, FILL, REDRAW = S('screen.clear'), S('local.fill'), S('local.map.redraw')
TABLE, SIZE, NREC = S('figure.table'), S('figure.size'), S('figure.count')
MAP = S('map.cells')
WINBUF = (S('buffer.base'), S('buffer.base') + S('buffer.size'))     # the windows the game composes in
FLAGS = S('local.flag.map')
FG_BIT, FG_LIMIT = 6, 247                        # the foreground pass's BIT 6,(HL) and CP 247
SITES = {   # addr: (hook symbol, kind, resume)
    COM: ('h_com', 'commit', COM + 4),
    OLD: ('h_old', 'old place', OLD + 3),
    CLEAR: ('h_clr', 'clear', CLEAR + 3),
    FILL: ('h_fill', 'fill', FILL + 3),
    REDRAW: ('h_map', 'redraw', REDRAW + 3),
}
SITE_NAMES = {'local.commit': COM, 'local.compose.old': OLD, 'screen.clear': CLEAR, 'local.fill': FILL, 'local.map.redraw': REDRAW}
HIDES = {CLEAR: 'clear', FILL: 'fill', REDRAW: 'redraw'}
INTERIORS = {COM + 1: COM, COM + 2: COM, COM + 3: COM}
INTERIORS.update({a + k: a for a in (*HIDES, OLD) for k in (1, 2)})
CODE_PAGE, ROM_PAGE = 24, 25
RAM = hwaddr.BANK_SIZE
SCR = hwaddr.SCREEN
CMP = list(hooklib.CMP_R)                        # every register, R too: the game reads R (A1)
FAST = 6.5                                       # 28 MHz's real factor with the read wait states (hooklib.NextModel)
FRAME_T = 69888                                  # not-address: T a 48K frame
WINDOW = 500                                     # frames a pace window
DEAD = 64                                        # stack bytes below SP a hook may leave different
STALE = 50                                       # frames with sprites shown and no commit: a picture left behind
PALETTE = [0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0x00, 0x03, 0xE0, 0xE7, 0x1C, 0x1F, 0xFC, 0xFF]
COLOUR_NOTE = ('per record and commit, the outline (data 1) in the most common ink (with BRIGHT) of the screen colour cells '
               'under its box, the body (mask 0, data 0) solid in its own cell\'s paper (with BRIGHT); the rest transparent')


def load_profile():
    return enginekit.load_profile(ENGINE)


def is_action_force_2(snap):
    return T.accepts(snap)


def _view(ram):
    class View:
        machine = '48K'
        memory = bytes(RAM) + bytes(ram)
    return View


def lut():
    """byte2's four 256-byte tables: byte -> the 4-bit pixel pair (bits 7-2k, 6-2k) as 0xF nibbles (ANDed with a colour
    pair in the hook)."""
    out = bytearray()
    for k in range(4):
        for b in range(256):
            out.append((b >> (7 - 2 * k) & 1) * 0xF0 | (b >> (6 - 2 * k) & 1) * 0x0F)
    return bytes(out)


def nib(colour):
    """A colour (0-7 + 8 x BRIGHT) -> its 4-bit pixel (palette offset 0): the colour itself, black is 8 (0 is
    transparent)."""
    return colour if colour & 7 else 8


class Patch:
    name = 'Action Force II: the five figure records as hardware sprites over a scenery-only screen (alt ROM veneers)'
    hook_page_data = b''
    uses_printer_buffer = True          # the tile map lives in the printer buffer (map.cells)
    setup_call = 0xD000                 # not-address: the loader stub's own setup origin, outside game memory

    def __init__(self, prof=None):
        from .z80tonex import rom48
        h = (prof or load_profile())['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.ven = bytes.fromhex(h['ven'])
        self.stub_extra = bytes.fromhex(h['setup'])
        if self.stub_extra[self.syms['pal'] - self.setup_call:][:16] != bytes(PALETTE):
            raise ValueError('the setup\'s palette is not PALETTE')
        lo, hi = self.syms['ven'], self.syms['ven_end']
        rom = rom48()
        if set(rom[lo:hi + 100]) != {0xFF}:
            raise ValueError('the veneers (and the tail restore after them) would overwrite ROM code')
        self.tail_addr = None
        self.slot1 = (ROM_PAGE, self.syms['regblock'])
        self.altrom = (lo, hi)
        self.ram = bytearray(8192)
        code = bytes.fromhex(h['page'])
        self.ram[:len(code)] = code
        self.ram[self.syms['LUT'] - 0x2000:self.syms['LUT'] - 0x2000 + 1024] = lut()
        self.ram[lo - 0x2000:hi - 0x2000] = self.ven
        page = bytearray(rom[0x2000:RAM])
        page[lo - 0x2000:hi - 0x2000] = self.ven
        self.page = bytes(page)
        jp = lambda a, t: (b'\xCD' if a == OLD else b'\xC3') + t.to_bytes(2, 'little')      # OLD is a CALL
        self.sites = [(a, T.expected(n)[:3], jp(a, self.syms[SITES[a][0]])) for n, a in SITE_NAMES.items()]
        self.sites += [(a, b'\x77', b'\xBE') for a in STORES]
        self.extra_banks = {}

    def apply(self, snap):
        if snap.is128:
            raise ValueError('Action Force II patch expects the 48K snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        bad = T.check(_view(ram))
        if bad:
            raise ValueError('not the Action Force II dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        for a, old, new in self.sites:
            if bytes(ram[a - RAM:a - RAM + len(old)]) != old:
                raise ValueError('Original bytes differ at %04X' % a)
        for a, old, new in self.sites:
            ram[a - RAM:a - RAM + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:RAM]), bytes(ram[RAM:2 * RAM]), bytes(ram[2 * RAM:])
        self.info = tailplace.place(self, snap)
        self.extra_banks = {CODE_PAGE // 2: bytes(self.ram) + bytes(self.page)}


def build(source, destination):
    from . import z80tonex as zt
    p = Patch()
    zt.convert(str(source), str(destination), patch=p, quiet=True, keep_printer_buffer=True)
    return p


# ---- the machine a hook runs on ------------------------------------------------------------------------------------
class State:
    """What persists between hooks: the code page, the Next's registers, sprite attributes and patterns."""
    def __init__(self, patch):
        self.code = bytearray(patch.ram)
        self.nr = {7: 0, 0x50: 255, 0x51: 255, 0x15: 1}
        self.attr = [[0] * 5 for _ in range(128)]
        self.pat = bytearray(16384)               # not-address: the Next's sprite pattern memory
        self.slot = self.bi = self.pi = 0
        self.sel = 0
        self.ports = []
        self.real = 0.0
        self.pbytes = 0                           # pattern bytes uploaded (port 0x5B), for the blitter numbers

    def nextreg(self, reg, val):
        self.nr[reg] = val
        if reg == 0x34:
            self.slot, self.bi = val & 0x7F, 0
        elif 0x35 <= reg <= 0x39:
            self.attr[self.nr.get(0x34, 0) & 0x7F][reg - 0x35] = val

    def sprite_byte(self, val):
        a = self.attr[self.slot]
        a[self.bi] = val
        self.bi += 1
        if self.bi == 5 or (self.bi == 4 and not a[3] & 0x40):
            self.slot, self.bi = (self.slot + 1) & 0x7F, 0

    def port(self, port, val):
        if port & 0xFF == 0x57:
            self.sprite_byte(val)
        elif port & 0xFF == 0x5B:
            self.pat[self.pi & 0x3FFF] = val
            self.pi += 1
            self.pbytes += 1
        elif port == hwaddr.PORT_SPRITE_SLOT:
            self.slot, self.bi = val & 0x7F, 0
            self.pi = (val & 0x3F) * 256 + (128 if val & 0x80 else 0)
        elif port == hwaddr.PORT_NEXT_REG_SELECT:
            self.sel = val
        elif port != hwaddr.PORT_NEXT_REG_DATA:
            self.ports.append((port & 0xFF, val))

    def shown(self):
        return [s for s in range(128) if self.attr[s][3] & 0x80]

    def layer(self, problems=None):
        """{(x, y): pixel value (palette offset x 16 + nibble)} the sprites show on the screen; later slots on top."""
        out = {}
        if not self.nr.get(0x15, 0) & 1:
            return out
        for a0, a1, a2, a3, a4 in self.attr:
            if not a3 & 0x80:
                continue
            if not (a3 & 0x40 and a4 & 0x80) or a2 & 0x0E or a4 & 0x3F:
                if problems is not None:
                    problems.append('not a plain 4-bit sprite')
                continue
            x, y = a0 + (a2 & 1) * 256 - 32, a1 - 32
            base = (a3 & 0x3F) * 256 + (128 if a4 & 0x40 else 0)
            for j in range(16):
                for k in range(16):
                    v = self.pat[base + j * 8 + k // 2]
                    v = v >> 4 if k % 2 == 0 else v & 15
                    if v and 0 <= y + j < 192 and 0 <= x + k < 256:
                        out[(x + k, y + j)] = (a2 >> 4) * 16 + v
        return out


class _Ov:
    """64K view of the live memory; writes stay in ov. psite: patched bytes."""
    def __init__(self, get, psite=None):
        self.get, self.ov, self.psite, self.romw = get, {}, psite or {}, 0

    def __getitem__(self, a):
        v = self.ov.get(a)
        if v is not None:
            return v
        v = self.psite.get(a)
        return self.get(a) if v is None else v

    def __setitem__(self, a, v):
        if a >= RAM:
            self.ov[a] = v
        else:
            self.romw += 1

    def __len__(self):
        return 65536


class _OvP(_Ov):
    """The patched machine: the alt ROM image (or the code page at slot 1, as NR 0x51 maps it), the sites patched."""
    def __init__(self, get, patch, st):
        _Ov.__init__(self, get, patch.psite)
        self.patch, self.st = patch, st

    def __getitem__(self, a):
        if a < RAM:
            if a >= 0x2000:
                return self.st.code[a - 0x2000] if self.st.nr.get(0x51, 255) == CODE_PAGE else self.patch.page[a - 0x2000]
            return self.patch.rom0[a]
        return _Ov.__getitem__(self, a)

    def __setitem__(self, a, v):
        if a >= RAM:
            self.ov[a] = v
        elif a >= 0x2000 and self.st.nr.get(0x51, 255) == CODE_PAGE:
            self.st.code[a - 0x2000] = v
        else:
            self.romw += 1


class _Ports:
    def __init__(self, st=None):
        self.st, self.ports = st, []

    def read_port(self, regs, port):
        if self.st is not None and port == hwaddr.PORT_NEXT_REG_DATA:
            return self.st.nr.get(self.st.sel, 0) & (3 if self.st.sel == 7 else 0xFF)
        return 0xFF

    def write_port(self, regs, port, value, *x):
        if self.st is not None:
            self.st.port(port, value)
        else:
            self.ports.append((port & 0xFF, value))


def _rw():
    from .sk import rw_simulator
    return rw_simulator()


def _run(sim, stop, stop_sp, limit=3000000, st=None):
    """Run to (stop, stop_sp). st: the Next's state, whose NR 7 the real time follows (st.real, 3.5 MHz T)."""
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    real = 0.0
    while n == 0 or R[24] != stop or R[12] != stop_sp:
        t = R[25]
        fast = st is not None and st.nr.get(7, 0) == 3
        ops[mem[R[24]]]()
        real += (R[25] - t) / FAST if fast else R[25] - t
        n += 1
        if n > limit:
            return False
    if st is not None:
        st.real = real
    return True


def event(patch, pc, get, R, st):
    """The original's and the patched code from this state to the site's resume point. -> (failures, hook real T at
    3.5 MHz minus the original's)."""
    from .simpool import machine
    from .z80n import install
    Sim = _rw()
    stop, stop_sp = SITES[pc][2], R[12]
    fl = []
    o = _Ov(get)
    so = machine(Sim, o, list(R), 'af2-o')
    po = _Ports()
    so.set_tracer(po)
    if not _run(so, stop, stop_sp):
        fl.append('original did not reach the end of the site')
    p = _OvP(get, patch, st)
    sp = machine(Sim, p, list(R), 'af2-p')
    install(sp, st.nextreg)
    sp.set_tracer(_Ports(st))
    n0 = len(st.ports)
    speed = st.nr.get(7, 0)
    try:
        reached = _run(sp, stop, stop_sp, st=st)
    except Exception as x:                     # a broken hook running away (a negative control)
        return ['hook crashed: %s' % str(x)[:80]], 0
    if not reached:
        return fl + ['hook did not reach the end of the site'], 0
    for i in CMP:
        if so.registers[i] != sp.registers[i]:
            k = hooklib.r_check(so.registers[i], sp.registers[i]) if i == 15 else None
            fl.append('register %d: original %04X, patched %04X%s' % (i, so.registers[i], sp.registers[i],
                                                                     '' if k is None else ' (R delta + %s)' % k))
    if p.romw:
        fl.append('hook wrote the ROM')
    if st.nr.get(7, 0) != speed:
        fl.append('speed not restored: entered at %d, left at %d' % (speed, st.nr.get(7, 0)))
    if st.nr.get(0x50, 255) != 255 or st.nr.get(0x51, 255) != 255:
        fl.append('MMU not restored')
    if po.ports != st.ports[n0:]:
        fl.append('port writes differ %s %s' % (po.ports[:3], st.ports[n0:][:3]))
    del st.ports[n0:]
    top = sp.registers[12]
    for a in set(o.ov) | set(p.ov):
        if top - DEAD <= a < top:
            continue
        if o.ov.get(a, get(a)) != p.ov.get(a, get(a)):
            fl.append('memory %04X: original %02X, patched %02X' % (a, o.ov.get(a, get(a)), p.ov.get(a, get(a))))
            break
    st.t_orig = so.registers[25] - R[25]
    return fl, st.real - st.t_orig


def overlay_model(patch, get, R):
    """The overlay from its entry to its return, original and with the stores patched. -> (failures, window address,
    the window's 128 bytes before, after the original, after the patched overlay)."""
    from .simpool import machine
    Sim = _rw()
    stop, sp0 = get(R[12]) | get(R[12] + 1) << 8, R[12] + 2
    win = R[6] << 8 | R[7]
    o, m = _Ov(get), _Ov(get, {a: 0xBE for a in STORES if a in patch.psite})
    so, sm = machine(Sim, o, list(R), 'af2-ovo'), machine(Sim, m, list(R), 'af2-ovm')
    so.set_tracer(_Ports())
    sm.set_tracer(_Ports())
    if not (_run(so, stop, sp0) and _run(sm, stop, sp0)):
        return ['overlay did not return'], win, b'', b'', b''
    fl = []
    for i in CMP + [25]:
        if so.registers[i] != sm.registers[i]:
            fl.append('store-patched overlay register %d differs' % i)
            break
    lo, hi = WINBUF
    for a in set(o.ov) | set(m.ov):
        if o.ov.get(a, get(a)) != m.ov.get(a, get(a)) and not lo <= a < hi:
            fl.append('store-patched overlay differs outside the window buffer at %04X' % a)
            break
    pre = bytes(get(win + i) for i in range(128))
    return (fl, win, pre, bytes(o.ov.get(win + i, get(win + i)) for i in range(128)),
            bytes(m.ov.get(win + i, get(win + i)) for i in range(128)))


# ---- the truth, read from the records, the maps and the game's image bytes ------------------------------------------
def _cell_cut(get, r, mo, cr, cc):
    if r == 0:
        return False
    a = mo + 32 * cr + cc
    return get(MAP + a) < FG_LIMIT and get(FLAGS + a) >> FG_BIT & 1


def records(get):
    """-> [(r, x, y, map offset, image address)] of the active records."""
    out = []
    for r in range(NREC):
        b = TABLE + SIZE * r
        x = get(b)
        if x != 0xFF:
            out.append((r, x, get(b + 1), get(b + 2) | get(b + 3) << 8, get(b + 4) | get(b + 5) << 8))
    return out


def colour_of(get, r, x, y, mo):
    """The record's colour index: the most common ink (+ 8 x BRIGHT) of the uncut colour cells under its box."""
    cnt = [0] * 16
    for cr in range((y % 8 + 31) // 8 + 1):
        for cc in range(4):
            if not _cell_cut(get, r, mo, cr, cc):
                at = get(hwaddr.ATTR + mo + 32 * cr + cc)
                cnt[(at & 7) | (8 if at & 0x40 else 0)] += 1
    best = max(cnt)
    return cnt.index(best) if best else 0


def paper_of(get, px, py):
    """The 4-bit pixel of the paper (with BRIGHT) of the screen cell holding (px, py)."""
    at = get(hwaddr.ATTR + (py >> 3) * 32 + (px >> 3))
    return nib((at >> 3 & 7) | (8 if at & 0x40 else 0))


def figure(get, r, x, y, mo, img):
    """-> (ink pixels, body pixels): the record's data-1 pixels and its mask-0 data-0 pixels, cells cut."""
    ink, hole = set(), set()
    for j in range(32):
        cr = (y % 8 + j) // 8
        for b in range(4):
            if _cell_cut(get, r, mo, cr, b):
                continue
            d, m = get(img + 4 * j + b), get(img + 0x80 + 4 * j + b)
            for k in range(8):
                p = (8 * (x + b) + k, y + j)
                if d >> (7 - k) & 1:
                    ink.add(p)
                elif not m >> (7 - k) & 1:
                    hole.add(p)
    return ink, hole


def _addr(x, y):
    return SCR | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | x


def _bit(get, px, py):
    return get(_addr(px >> 3, py)) >> (7 - (px & 7)) & 1


def _prep(patch):
    from .z80tonex import rom48
    patch.rom0 = bytes(rom48())
    patch.psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}
    return patch


def commit_check(get, st, wins, c, fail):
    """The sprite layer against the records (each pixel the top record's: its outline in its colour, its body in the
    paper of the pixel's cell), and the original's screen pixel by pixel in every box: a sprite outline pixel is ink
    there, a sprite body pixel is paper there (the original's mask cleared it), a pixel with no sprite is the
    store-patched window's (the scenery). Also the visible colour cell counts."""
    recs = records(get)
    want, body, owner = {}, set(), {}
    for r, x, y, mo, img in sorted(recs, reverse=True):          # record 4 first: record 0 on top
        if mo != (y >> 3) * 32 + x:
            fail('record map offset is not its screen cell', (r, x, y, mo))
        if x > 28 or y > 160:
            fail('record box past the screen', (r, x, y))
            continue
        ink, hole = figure(get, r, x, y, mo, img)
        c['foreground cells cut'] += sum(1 for cr in range((y % 8 + 31) // 8 + 1) for b in range(4)
                                         if _cell_cut(get, r, mo, cr, b))
        col = nib(colour_of(get, r, x, y, mo))
        for p in hole:
            want[p] = paper_of(get, *p)     # solid body: a lower record and the scenery are hidden, as the original
            owner[p] = r
            body.add(p)
        for p in ink:
            want[p] = col
            owner[p] = r
            body.discard(p)
    problems = []
    layer = st.layer(problems)
    bad = {q for q in set(layer) | set(want) if layer.get(q) != want.get(q)}
    if bad or problems:
        fail('sprite layer differs from the records', (len(bad), [(q, layer.get(q), want.get(q)) for q in sorted(bad)[:3]], problems[:2]))
    c['sprite pixels compared'] += len(layer)
    c['layer checks'] += 1
    c['most sprites on show'] = max(c['most sprites on show'], len(st.shown()))
    # the screen, in every copied box: the scenery (store-patched window) under the sprites
    scen = {}
    for r, x, y, mo, img in sorted(recs):
        w = wins.get(r)
        if w is None:
            continue
        win, pre, post_o, post_m, scr = w
        if scr != _addr(x, y):
            fail('window screen address is not the record\'s box', (r, hex(scr)))
            continue
        for j in range(32):
            for b in range(4):
                for k in range(8):
                    scen[(8 * (x + b) + k, y + j)] = post_m[4 * j + b] >> (7 - k) & 1
        cells = set()
        for j in range(32):
            for b in range(4):
                if pre[4 * j + b] != post_m[4 * j + b]:
                    cells.add(((y + j) >> 3, x + b))
        c['visible: cells checked'] += len({((y + j) >> 3, x + b) for j in range(32) for b in range(4)})
        c['visible: cells holding figure pixels (patched)'] += len(cells)
        if cells:
            fail('figure pixels left in the ULA (the store-patched window differs from the scenery)', (r, len(cells)))
    orig_cells = set()
    for p, s in scen.items():
        o = _bit(get, *p)
        if o and not s:
            orig_cells.add((p[1] >> 3, p[0] >> 3))
        if p in layer:
            if p in body:
                if o:
                    fail('sprite body pixel not paper on the original screen', (p, owner.get(p)))
                else:
                    c['sprite body pixels on original paper'] += 1
            elif o:
                c['sprite pixels on original ink'] += 1
            else:
                fail('sprite pixel not ink on the original screen', (p, owner.get(p)))
        elif o != s:
            fail('screen pixel differs from the scenery with no sprite over it', (p, o, s))
        else:
            c['box pixels matching the scenery'] += 1
    c['visible: cells holding figure pixels (original)'] += len(orig_cells)


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """Replay the recording (the original). At every overlay: the original against the store-patched overlay. At every
    hook site: the patched code against the original's (registers incl. R, all RAM but dead stack, clock, MMU, ports,
    ROM writes). At every commit: commit_check. After every clear, fill and redraw: no sprite. -> (Counter, examples[,
    states])."""
    from . import rzx as RZ
    _prep(patch)
    c = collections.Counter()
    ex = collections.defaultdict(list)
    states = []
    win = collections.Counter()
    cnt = collections.Counter()
    v = {'frame': 0, 'st': State(patch), 'wins': {}, 'last_commit': 0}
    per = collections.defaultdict(lambda: collections.defaultdict(lambda: [0, 0.0, 0]))   # frame -> kind -> calls, T, bytes

    def fail(k, info=()):
        c[k + '!'] += 1
        if len(ex[k]) < 4:
            ex[k].append((v['frame'],) + tuple(info))

    def on_frame_end(sim):
        v['frame'] += 1
        if v['st'].shown() and v['frame'] - v['last_commit'] > STALE:
            c['frames with sprites shown and no commit for %d frames' % STALE] += 1
            if v['frame'] - v['last_commit'] == STALE + 1:
                ex['sprites left shown without a commit'].append(v['frame']) if len(ex['sprites left shown without a commit']) < 4 else None
        if progress and v['frame'] % 2000 == 0:
            progress(v['frame'], c)

    def on_pc(pc, sim):
        m = sim.memory
        get = m.__getitem__
        R = list(sim.registers)
        if pc in INTERIORS:
            cnt[pc] += 1
            return
        if pc == OVERLAY:
            c['overlay'] += 1
            fl, wa, pre, po, pm = overlay_model(patch, get, R)
            for k in fl:
                fail(k)
            if pre:
                r = ((R[8] << 8 | R[9]) - TABLE) // SIZE
                iy = R[10] << 8 | R[11]
                v['wins'][r] = (wa, pre, po, pm, get(iy + 22) | get(iy + 23) << 8)
                if po != pm:
                    c['overlays the stores change'] += 1
            return
        kind = SITES[pc][1]
        c[kind] += 1
        st = v['st']
        if collect and sum(1 for x in states if x[0] == pc) < collect and c[kind] % 5 == 1:
            states.append((pc, R, bytes(m[0:65536]), bytes(st.code)))
        pb = st.pbytes
        fl, t = event(patch, pc, get, R, st)
        e = per[v['frame']][kind]
        e[0] += 1
        e[1] += st.real
        e[2] += st.pbytes - pb
        c['real T the hooks add (3.5 MHz), ' + kind] += t
        c['original T, ' + kind] += getattr(st, 't_orig', 0)
        win[v['frame'] // WINDOW] += t
        for k in fl:
            fail('%s: %s' % (kind, k.split(':')[0] if k.startswith(('memory', 'register')) else k), (k,))
        if pc == COM:
            v['last_commit'] = v['frame']
            commit_check(get, st, v['wins'], c, fail)
            v['wins'] = {}
        elif pc != OLD:
            if st.shown():
                fail('sprites left shown after the ' + kind, (len(st.shown()),))
            c['hides checked'] += 1
        if fl:
            v['st'] = State(patch)              # on from a clean state: one fault is not counted at every later check
            v['st'].nr = st.nr
        c['hook counts bad'] = st.code[patch.syms['v_bad'] - 0x2000]

    pcs = set(SITES) | {OVERLAY} | set(INTERIORS)
    n, err = RZ.trace(rzx_path, pcs, on_pc, stop=stop, on_frame_end=on_frame_end)
    c['frames'] = n
    if err:
        fail('replay desynchronised', (err[:80],))
    if win:
        ex['pace: real time the hooks add, % of a 500-frame window (model at 6.5 x for 28 MHz)'] = [
            {'whole recording': round(100.0 * sum(win.values()) / (FRAME_T * max(1, n)), 2),
             'worst window': round(100.0 * max(win.values()) / (FRAME_T * WINDOW), 2),
             'best window': round(100.0 * min(win.values()) / (FRAME_T * WINDOW), 2)}]
    frames = max(1, n)
    cost = {}
    for kind in ('commit', 'old place', 'clear', 'fill', 'redraw'):
        calls = [per[f][kind][0] for f in per if kind in per[f]]
        tot = sum(calls)
        if tot:
            cost[kind] = {'calls a frame mean': round(tot / frames, 3), 'worst': max(calls),
                          'real T per call (3.5 MHz)': round(sum(per[f][kind][1] for f in per if kind in per[f]) / tot),
                          'pattern bytes per call': round(sum(per[f][kind][2] for f in per if kind in per[f]) / tot, 1)}
    worst = max(per.items(), key=lambda kv: sum(e[1] for e in kv[1].values()), default=None)
    if worst:
        cost['worst frame'] = {'frame': worst[0], 'real T': round(sum(e[1] for e in worst[1].values())),
                               'pattern bytes': sum(e[2] for e in worst[1].values())}
        cost['pattern bytes a frame, worst'] = max(sum(e[2] for e in d.values()) for d in per.values())
    for k, val in cost.items():
        ex['hook cost (replay), ' + k] = [val]
    for a in INTERIORS:
        if cnt[a]:
            c['jump into a patched instruction (%04X)!' % a] += 1
    if c['hook counts bad']:
        c['record box past the right edge in the hook!'] += 1
    return (c, dict(ex), states) if collect else (c, dict(ex))

# ---- cases the recording may not reach, the broken builds ------------------------------------------------------------
def _site_run(patch, pc, R, mem, code, speed, shown=False):
    st = State(patch)
    st.code[:] = code
    for a, b in ((0, patch.syms['code_end'] - 0x2000), (patch.syms['ven'] - 0x2000, patch.syms['ven_end'] - 0x2000)):
        st.code[a:b] = patch.ram[a:b]           # the hook code is the patch's own (a negative control's), data the state's
    st.nr[7] = speed
    if shown:
        for k in range(4 * NREC):               # every sprite the hooks use, shown
            st.attr[k] = [40, 40, 0, 0xC0 | k >> 1, 0x80 | (k & 1) << 6]
    R2 = list(R)
    R2[24] = pc
    fl, t = event(patch, pc, mem.__getitem__, R2, st)
    return fl, st


def unit_tests(patch, states):
    """Every hook site entered at each CPU speed from captured states (exit speed, same result); each hide hook from
    captured states with every sprite shown (hooklib.hide_cases)."""
    _prep(patch)
    c = collections.Counter()
    by = collections.defaultdict(list)
    for pc, R, mem, code in states:
        by[pc].append((R, mem, code))
    for pc, lst in by.items():
        R, mem, code = lst[0]

        def run(site, clock):
            fl, st = _site_run(patch, site, R, mem, code, clock)
            for k in fl:
                c['%s at clock %d: %s FAIL!' % (SITES[site][1], clock, k[:60])] += 1
            return st.nr.get(7, 0), (sorted(st.layer().items()), [tuple(a) for a in st.attr])
        k, rows = hooklib.every_site([pc], run)
        c.update(k)
    if states:
        cases = [(R, mem, code) for pc, R, mem, code in states]

        def run_hide(pc, case, speed):
            R, mem, code = case
            fl, st = _site_run(patch, pc, R, mem, code, speed, shown=True)
            return fl, st.shown()
        c.update(hooklib.hide_cases(cases, HIDES, run_hide))
    return c


def _broken(patch, sym, new, skip=0):
    q = copy.copy(patch)
    a = patch.syms[sym] - 0x2000 + skip
    ram = bytearray(patch.ram)
    ram[a:a + len(new)] = new
    q.ram = ram
    return q


NEG_PATH = {'foreground cells not cut': 'foreground cells cut'}   # control -> the verify counter of its path


def negative_patches(patch):
    no_store = copy.copy(patch)
    no_store.sites = [s for s in patch.sites if s[0] not in STORES]
    no_com = copy.copy(patch)
    no_com.sites = [s for s in patch.sites if s[0] != COM]
    return [('sprites never committed', no_com),
            ('overlay stores not patched (figures stay in the ULA)', no_store),
            ('sprites one pixel right', _broken(patch, 'attrs.neg_x', b'\x11\x21\x00')),
            ('colour not the record\'s', _broken(patch, 'cells.neg_col', b'\x3E\x01\x00')),
            ('body see-through, not the cell paper', _broken(patch, 'cells.neg_pap', b'\xAF\x00\x00')),
            ('foreground cells not cut', _broken(patch, 'cells.neg_fg', b'\xBF\x00')),
            ('hook leaves the CPU at 28 MHz', _broken(patch, 'com.neg_spd', bytes(3), 1)),
            ('the old place\'s compose leaves the CPU at 28 MHz', _broken(patch, 'pay_out.neg_spd', bytes(3))),
            ('clear leaves the sprites', _broken(patch, 'clr', b'\xC9'))]


def _visible(c):
    checked = c['visible: cells checked']
    figure = c['visible: cells holding figure pixels (patched)']
    original = c['visible: cells holding figure pixels (original)']
    return checked, figure, original


def auto(a, z80, name, out, say):
    from . import z80tonex as zt
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    say('Game      : %s' % name)
    say('Engine    : action_force_2 (the five figure records as sprites, overlay stores CP (HL), scenery-only screen)')
    plain = os.path.join(str(out), name + '.nex')
    pp = tailplace.PlainAltrom(keep_printer_buffer=True)
    zt.convert(str(z80), plain, None, True, quiet=True, patch=pp, keep_printer_buffer=True)
    bad = tailplace.boot_check(plain, str(z80), pp)
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    patch = Patch()
    spr = os.path.join(str(out), name + '_sprites.nex')
    zt.convert(str(z80), spr, None, True, quiet=True, patch=patch, keep_printer_buffer=True)
    bad2 = tailplace.boot_check(spr, str(z80), patch)
    say('Sprites   : %s  %s  boot %s' % (os.path.basename(spr), md5(spr), 'OK' if not bad2 else 'MISMATCH %s' % str(bad2[:3])[:200]))
    say(tailplace.line(patch.tail_place))
    ok = not bad and not bad2
    say('Colours   : %s' % COLOUR_NOTE)
    neg_out = {}        # control -> True caught / False missed / None never reached, over every recording given
    for r in list(a.rzx or []):
        quick = getattr(a, 'quick', None)
        c, ex, states = verify(patch, r, stop=quick, collect=3)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['layer checks'] or not c['sprite pixels compared']:
            fails['no record committed: nothing verified'] = 1
        checked, figure, original = _visible(c)
        visiblecheck.report(runchecks.RUN, 'the original\'s screen and the store-patched windows read in every record box '
                            'at every commit; a cell holds a figure colour when a figure pixel is in the ULA there',
                            checked, figure, original)
        u = unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('!')})
        negs = negative_patches(patch)
        span = min(quick or 3000, 3000)
        reach = verify(patch, r, stop=span)[0] if span < c['frames'] else c
        for nm, q in negs:                      # every control runs the replay, then the unit cases on its own code
            nc = verify(q, r, stop=span)[0]
            if any(k.endswith('!') for k in nc) or any(k.endswith('!') for k in unit_tests(q, states[:4])):
                neg_out[nm] = True
            elif nm in NEG_PATH and not reach[NEG_PATH[nm]]:
                neg_out.setdefault(nm, None)    # this recording's span never reaches the broken path
            elif neg_out.get(nm) is not True:
                neg_out[nm] = False
        say('Units     : %d cases%s; negative controls: %d of %d caught so far, %d not reached by this recording' % (
            sum(v for k, v in u.items() if not k.startswith('  ')), '' if not any(k.endswith('!') for k in u) else ' (failures)',
            sum(1 for nm, _q in negs if neg_out.get(nm) is True), len(negs),
            sum(1 for nm, _q in negs if nm in NEG_PATH and not reach[NEG_PATH[nm]])))
        say('Visible   : %d colour cells checked, %d hold a figure colour (patched), %d in the original' % (checked, figure, original))
        ok = ok and not fails
        say('Verify    : %s  %d frames, %d overlays, %d commits, %d clears, %d fills, %d redraws, %d layer checks, '
            '%d sprite pixels, most sprites %d -> %s' % (
                os.path.basename(str(r)), c['frames'], c['overlay'], c['commit'], c['clear'], c['fill'], c['redraw'],
                c['layer checks'], c['sprite pixels compared'], c['most sprites on show'],
                'IDENTICAL' if not fails else 'FAILED %s' % fails))
        for k in sorted(c):
            if not k.endswith('!') and k not in ('frames',):
                say('            %s: %s' % (k, c[k]))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:240]))
    if neg_out:         # one entry over all recordings (a finish proof gives several short ones)
        runchecks.negatives(runchecks.RUN, neg_out)
        missed = sorted(nm for nm, v in neg_out.items() if v is not True)
        say('Negatives : %d of %d caught over %d recording(s)%s' % (
            len(neg_out) - len(missed), len(neg_out), len(list(a.rzx or [])),
            '; not caught or never reached: %s' % ', '.join(missed) if missed else ''))
        ok = ok and not missed
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
