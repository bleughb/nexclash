"""Eugene - Lord of the Bathroom (Miner Tech, a Manic Miner hack, 48K game on a 128K snapshot) engine
'eugene_lord_of_the_bathroom'. Additive module: reachable only through is_eugene_lord_of_the_bathroom(). Facts, design and
results: games/eugene_lord_of_the_bathroom.md; hooks: asm/eugene_lord_of_the_bathroom_hooks.asm; sites:
docs/sites/eugene_lord_of_the_bathroom.json.

Back-buffer composer with interrupts off for the whole game. Every pass the game copies the clean buffers (pixels ->
dirty pixels, attributes -> dirty attributes), plots the figures into the dirty pixels and paints the dirty attributes,
then LDIRs both to the ULA. Collisions read only the buffers, never the ULA. So the buffers stay as they are and only the
two LDIRs' sources change; each plot call sets one hardware sprite.

The game has no 128K code: 7FFD is 0x10 for the whole recording, no AY, no ROM code runs, bank 0 at 0xC000 is plain extra
RAM. So this engine brings its own verify (the shared 128K-unaware paths are not used).

Verify: at every hook site run original and patched code from the same state and compare registers and memory; at every
pixel blit rebuild the picture from the patched ULA (the clean pixels) plus the sprites and compare it with the bytes the
original shows, bit for bit; at every attribute blit compare the ULA attributes with the layer the hook should show; replay
the whole patched game against the original on the recording's IN values (lockstep); unit cases for what the recording
does not reach; negative controls.
"""
import collections
import copy
import hashlib
import os

from . import enginekit, hooklib, hwaddr, runchecks, sitetable
from .detectors import is_eugene_lord_of_the_bathroom   # noqa: F401  (the engine's detector lives with the others)

ENGINE = 'eugene_lord_of_the_bathroom'
T = sitetable.load(ENGINE)
S = T.site

ROM_ORG = 0x386E
ALT_PAGE = 24
TAIL_ADDR = hwaddr.PRINTER_BUFFER
CNT = S('local.hook.counter')
NSPR = 24                       # not-address: sprite slots used (18 figures a pass at most in the recording)
ROOM_ANIM = 15                  # not-address: the cavern with the attribute animation
PAT_ITEM, PAT_PORT, PAT_FLASH = 18, 19, 20  # not-address: pattern numbers
SPECCY = [0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0x00, 0x03, 0xE0, 0xE7, 0x1C, 0x1F, 0xFC, 0xFF]
STACK_TOP = 0xFFFC              # not-address: the unit tests' own stack in an empty 64K
RET_AT = 0xE000                 # not-address: a return address the unit tests stop on

SETUP = S('local.setup_call')
PIX_CLEAN, PIX_DIRTY = S('local.buf.pix_clean'), S('local.buf.pix_dirty')
ATTR_CLEAN, ATTR_DIRTY = S('local.buf.attr_clean'), S('local.buf.attr_dirty')
V_CAVERN, V_BG, V_ITEMS = S('local.var.cavern'), S('local.var.bg_attr'), S('local.var.items_left')
V_ITEM_PAPER, V_PORTAL, V_PORTAL_POS = S('local.var.item_paper'), S('local.var.portal_attr'), S('local.var.portal_pos')
V_FRAME = S('local.var.frame_ctr')
V_PHASE, V_COUNT = S('local.var.anim_phase'), S('local.var.anim_count')
SETS = (S('local.anim.set_a'), S('local.anim.set_b'), S('local.anim.set_c'))
ROOM_ANIM_ROUTINE = S('local.hack.room_anim')
WIL = S('local.willy.record')
W_FRAME, W_DIR, W_COLL, W_CELL = WIL + 1, WIL + 2, WIL + 3, WIL + 4   # not-address: offsets in Willy's record
G_WILLY, G_GUARD, G_KONG = S('local.gfx.willy'), S('local.gfx.guardian'), S('local.gfx.kong')
G_ITEM, G_PORTAL, G_EUGENE = S('local.gfx.item'), S('local.gfx.portal'), S('local.gfx.eugene')
PLOT, ITEM_ROWS = S('plotter.entry'), S('local.plot.item_rows')
LOOP_COPIED = S('local.loop.copied')
BLIT_PIX, BLIT_ATTR = S('local.blit.pixels'), S('local.blit.attrs')
SCREEN, SCREEN_ATTR = hwaddr.SCREEN, hwaddr.ATTR

# table name, hook entry symbol, kind
SITE_DEFS = (
    ('local.call.cavern_load', 'e_cav', 'cav'),
    ('local.call.plot.guardian_h', 'e_hg', 'hg'),
    ('local.call.plot.eugene', 'e_eug', 'eug'),
    ('local.call.plot.skylab', 'e_sky', 'sky'),
    ('local.call.plot.guardian_v', 'e_sky', 'vg'),
    ('local.call.plot.kong_fall', 'e_kfl', 'kfl'),
    ('local.call.plot.item', 'e_item', 'item'),
    ('local.load.portal', 'e_port', 'port'),
    ('local.load.willy', 'e_wil', 'wil'),
    ('local.blit.pixels', 'e_blit', 'blit'),
    ('local.blit.attrs', 'e_attr', 'attr'),
    ('local.hide.title', 'e_hl40', 'title'),
    ('local.hide.gameover', 'e_hl40', 'over'),
    ('local.hide.ending', 'e_de82', 'sword'),
)
SITES = {S(n): (sym, kind) for n, sym, kind in SITE_DEFS}
SITE_KIND = {a: v[1] for a, v in SITES.items()}
KIND_PC = {v[1]: a for a, v in SITES.items()}
INTERIORS = {a + k for a in SITES for k in (1, 2)}
# where the pair run of a site ends (default: site + 3)
STOP = {BLIT_PIX: S('local.stop.pixels'),       # past the pixel LDIR and the extra-life test
        BLIT_ATTR: S('local.stop.attrs')}       # past the attribute LDIR, into the HUD print
STOP_SP = {BLIT_ATTR: 4}                        # not-address: bytes of stack the HUD print call holds there
HL_DEAD = {BLIT_PIX}                            # HL differs on arrival at the stop; both paths reload it
FIGS = ('wil', 'hg', 'eug', 'sky', 'vg', 'kfl', 'item', 'port')
FIGURE_KINDS = set(FIGS)
HIDES = {KIND_PC['title']: 'title', KIND_PC['over']: 'game over', KIND_PC['sword']: 'ending'}
ALLOWED_NR = (0x07, 0x34, 0x35, 0x36, 0x37, 0x38, 0x39, 0x40, 0x41)   # not-address: NextRegs a hook may write
CMP = list(range(0, 13)) + [14] + list(range(16, 25)) + [26, 27]      # all but R, T, MEMPTR (the game never reads R)
HL = (6, 7)                     # not-address: register indexes

_HERE = os.path.dirname(os.path.abspath(__file__))


def load_profile():
    return enginekit.load_profile(ENGINE)


def ldhl(addr):
    """LD HL,addr as bytes (for the negative controls)."""
    return bytes([0x21, addr & 255, addr >> 8])


# ---------------------------------------------------------------------------------------------
# The patch
# ---------------------------------------------------------------------------------------------

class Patch:
    name = 'Eugene - Lord of the Bathroom figures -> hardware sprites (altrom, blit sources redirected)'

    def __init__(self, prof=None):
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.rom_code = bytes.fromhex(h['rom'])
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.stub_extra = bytes.fromhex(h['setup'])
        self.setup_call = SETUP
        self.hook_page_data = b''
        self.uses_printer_buffer = False
        self.keep_printer_buffer = True         # NEXLOAD writes 0x5B00-0x5BFF; the game reads 0x5BFF (a Willy cell test)
        self.tail_addr = TAIL_ADDR              # the tail lives in the printer buffer the game never touches (measured)
        self.max_tail = CNT - TAIL_ADDR         # ...and ends before the hook counter byte
        self.regblock = ROM_ORG + len(self.rom_code)
        if self.regblock + 20 > 0x3D00:
            raise ValueError('ROM hooks too long')
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (ROM_ORG, self.regblock + 20)
        from .build import rom48
        rom = rom48()
        if any(b != 0xFF for b in rom[ROM_ORG:self.regblock + 20]):
            raise ValueError('alt ROM hook range is not free ($FF) in the 48K ROM')
        page = bytearray(rom[0x2000:0x4000])      # not-address: the upper 8K of ROM 0, the alt ROM page
        page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(self.rom_code)] = self.rom_code
        self.page = bytes(page)
        self.sites = [(a, b'', b'\xCD' + self.syms[sym].to_bytes(2, 'little')) for a, (sym, _k) in SITES.items()]
        self.extra_banks = {}

    def apply(self, snap):
        if not snap.is128 or snap.port7ffd != 0x10:
            raise ValueError('Eugene patch expects the 128K snapshot with ROM 1 and bank 0 selected (7FFD 0x10)')
        bad = [m for m in T.check(snap) if m[0] != 'machine']
        if bad:
            raise ValueError('sites table mismatch at %s' % ', '.join(m[0] for m in bad[:4]))
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        self.sites = []
        for a, (sym, _k) in SITES.items():
            old = bytes(ram[a - SCREEN:a - SCREEN + 3])
            self.sites.append((a, old, b'\xCD' + self.syms[sym].to_bytes(2, 'little')))
        for a, old, new in self.sites:
            ram[a - SCREEN:a - SCREEN + 3] = new
        ram[CNT - SCREEN] = 0                       # the hook counter starts at 0 (the snapshot holds junk there)
        snap.banks[5] = bytes(ram[0:16384])         # not-address: size, mask or offset
        snap.banks[2] = bytes(ram[16384:32768])     # not-address: size, mask or offset
        snap.banks[0] = bytes(ram[32768:49152])     # not-address: size, mask or offset
        self.extra_banks = {ALT_PAGE // 2: self.page + bytes(8192)}   # not-address: the alt ROM page's 16K bank


# ---------------------------------------------------------------------------------------------
# Next-side model and event runner
# ---------------------------------------------------------------------------------------------

class NextState:
    def __init__(self):
        self.nr = {7: 0}
        self.attr = [[0, 0, 0, 0, 0] for _ in range(128)]
        self.pat = bytearray(16384)     # not-address: size, mask or offset
        self.pat_at = 0
        self.pal = {}
        self.pal_i = 0
        self.events = []
        self.cnt = 0              # the hook counter byte as the patched code leaves it

    def nextreg(self, reg, val):
        self.nr[reg] = val
        if 0x35 <= reg <= 0x39:
            self.attr[self.nr.get(0x34, 0) & 0x7F][reg - 0x35] = val
        elif reg == 0x40:
            self.pal_i = val
        elif reg == 0x41:
            self.pal[self.pal_i] = val
            self.pal_i = (self.pal_i + 1) & 255
        self.events.append(('nr', reg, val))

    def port_out(self, port, val):
        if port == hwaddr.PORT_SPRITE_SLOT:
            self.pat_at = (val & 0x3F) * 256 + (128 if val & 0x80 else 0)
        elif port & 0xFF == 0x5B:
            self.pat[self.pat_at % 16384] = val     # not-address: size, mask or offset
            self.pat_at += 1
        else:
            self.events.append(('out', port, val))

    def clone(self):
        q = copy.copy(self)
        q.nr, q.pal = dict(self.nr), dict(self.pal)
        q.attr = [list(a) for a in self.attr]
        q.pat = bytearray(self.pat)
        q.events = []
        return q


def sprite_nibbles(attr, pat):
    """Visible 4-bit anchor sprite -> (x, y, pattern number, 16 x 16 nibbles) or None."""
    a0, a1, a2, a3, a4 = attr
    if not a3 & 0x80:
        return None
    x = a0 + (a2 & 1) * 256 - 32
    y = a1 - 32
    n = (a3 & 0x3F) * 2 + (1 if a4 & 0x40 else 0)
    base = n * 128
    nib = [[(pat[base + j * 8 + k // 2] >> (0 if k % 2 else 4)) & 15 for k in range(16)] for j in range(16)]
    return x, y, n, nib


def _ink(n, v):
    """Pattern n, nibble v (not 0) -> pixel bit the ULA would show: FLASH phase swaps the two."""
    return v == 3 if n == PAT_FLASH else v == 1


def composite(clean, attrs, pat, wrap=False):
    """The picture of the patched build: clean 4K pixels, sprites in slot order (higher on top). wrap: also lay down the
    part of a figure past the right edge where the original's plotter puts it (the next byte of the buffer: column 0 of the
    row below); a sprite is clipped there, so this is the one thing the sprite layer cannot show."""
    buf = bytearray(clean)
    for at in attrs:
        s = sprite_nibbles(at, pat)
        if s is None:
            continue
        x, y, n, nib = s
        for j in range(16):
            yy = y + j
            if yy >= 128:
                continue
            base = ((yy & 0xC0) << 5) | ((yy & 7) << 8) | ((yy & 0x38) << 2)
            for k in range(16):
                v = nib[j][k]
                if v:
                    xx = x + k
                    if xx >= 256 and not wrap:
                        continue
                    a = base + (xx >> 3)
                    if a >= 4096:               # not-address: size
                        continue
                    m = 0x80 >> (xx & 7)
                    if _ink(n, v):
                        buf[a] |= m
                    else:
                        buf[a] &= ~m & 255
    return buf


def shown_set(get):
    """The room-15 attribute set the game's own animation call leaves in the dirty buffer, from its phase and counter:
    the phase has already advanced when the counter reads 1 (derived from the game's code, read by the unit tests)."""
    phase, count = get(V_PHASE), get(V_COUNT)
    shown = phase if count != 1 else (4 if phase == 1 else phase - 1)
    return SETS[{1: 0, 2: 1, 3: 2, 4: 1}[shown]]


def _overlays(get, alt, psite, cnt=0):
    class O:
        def __init__(s):
            s.ov = {}

        def __getitem__(s, a):
            v = s.ov.get(a)
            return v if v is not None else get(a)

        def __setitem__(s, a, v):
            if a >= SCREEN:
                s.ov[a] = v

        def __len__(s):
            return 65536

    class P(O):
        def __init__(s):
            s.ov = {CNT: cnt}
            s.romw = 0

        def __getitem__(s, a):
            if a < SCREEN:
                return alt[a]
            v = psite.get(a)
            if v is not None:
                return v
            v = s.ov.get(a)
            return v if v is not None else get(a)

        def __setitem__(s, a, v):
            if a < SCREEN:
                s.romw += 1
            else:
                s.ov[a] = v
    return O, P


def _machine(Sim, mem, regs, ns, slot='o'):
    """A simulator on `mem` with the Next as a hook sees it: NextReg 7 and its read port (hooklib.NextModel), the sprite
    registers and the pattern port into `ns`."""
    from .simpool import machine
    from . import z80n
    sim = machine(Sim, mem, regs, slot)
    clock = hooklib.NextModel(sim, speed=ns.nr.get(7, 0))

    class Tr:
        def read_port(self, regs_, port):
            if port in (hwaddr.PORT_NEXT_REG_SELECT, hwaddr.PORT_NEXT_REG_DATA):
                return clock.read_port(regs_, port)
            ns.events.append(('in', port))
            return 0xFF

        def write_port(self, regs_, port, value, *x):
            if port in (hwaddr.PORT_NEXT_REG_SELECT, hwaddr.PORT_NEXT_REG_DATA):
                clock.write_port(regs_, port, value)
            else:
                ns.port_out(port, value)

    def nr(reg, value):
        clock.nextreg(reg, value)
        ns.nextreg(reg, value)
    sim.set_tracer(Tr())
    z80n.install(sim, nr)
    sim.hook_clock = clock
    return sim


def _run(sim, stop, limit=400000):
    from .z80n import Z80NError
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    try:
        while not stop(R):
            ops[mem[R[24]]]()
            n += 1
            if n > limit:
                return False
    except Z80NError:           # ran off into data: only a broken hook gets here
        return False
    return True


def _rows(get, a):
    return [get(a + r) << 8 | get(a + r + 1) for r in range(0, 32, 2)]


def _wanted_patterns(get):
    """[(pattern number, graphic address or None for the item, ink nibble, paper nibble)] as the hook builds them."""
    want = [(G_WILLY + 32 * i, 1, 0) for i in range(8)] + [(G_GUARD + 32 * i, 1, 0) for i in range(8)]
    want += [(G_KONG, 1, 4), (G_KONG + 32, 1, 4), None, (G_PORTAL, 1, 3), (G_PORTAL, 3, 1), (G_EUGENE, 1, 0)]
    return want


def check_patterns(get, ns):
    """Patterns and the three paper palette entries against the graphics the game holds NOW (after its cavern load)."""
    bad = []
    for n, w in enumerate(_wanted_patterns(get)):
        base = n * 128
        nib = [[(ns.pat[base + j * 8 + k // 2] >> (0 if k % 2 else 4)) & 15 for k in range(16)] for j in range(16)]
        if w is None:
            exp = [[((1 if get(G_ITEM + j) >> (7 - k) & 1 else 2) if j < 8 and k < 8 else 0)
                    for k in range(16)] for j in range(16)]
        else:
            r = _rows(get, w[0])
            exp = [[(w[1] if r[j] >> (15 - k) & 1 else w[2]) for k in range(16)] for j in range(16)]
        if nib != exp:
            bad.append(n)
    out = []
    if bad:
        out.append(('patterns differ from the game graphics', bad[:8]))
    for nibble, attr in ((2, get(V_ITEM_PAPER)), (3, get(V_PORTAL)), (4, get(V_BG))):
        exp = SPECCY[(attr >> 3 & 7) | (8 if attr & 0x40 else 0)]
        if not all(ns.pal.get(o << 4 | nibble) == exp for o in range(16)):
            out.append(('paper palette entry %d' % nibble, exp))
    return out


def event(patch, pc, get, R, ns, alt, Sim, clean0=None):
    """One hook site from one state. Returns (failures, info). ns is updated in place. clean0: the 4K the game copied
    to the dirty pixels this pass; it may change in the clean layer after that copy (conveyor, crumbling floor, Kong's
    wall): the original shows such a change a pass later than the patched ULA, which copies the clean layer at the blit."""
    f = []
    kind = SITE_KIND[pc]
    sp0 = R[12]
    end = STOP.get(pc, pc + 3)
    sp_end = sp0 - STOP_SP.get(pc, 0)
    speed_in = ns.nr.get(7, 0) & 3
    cnt_in = ns.cnt

    def stop(r):
        return r[24] == end and r[12] == sp_end
    O, P = _overlays(get, alt, patch._psite, cnt=ns.cnt)
    o, p = O(), P()
    so = _machine(Sim, o, list(R), NextState())
    so_ok = _run(so, stop)
    Ro = list(so.registers)
    ns.events = []
    sp_ = _machine(Sim, p, list(R), ns, 'p')
    sp_ok = _run(sp_, stop)
    Rp = list(sp_.registers)
    ns.cnt = p.ov.get(CNT, ns.cnt)
    info = {'t_o': Ro[25] - R[25], 't_p': round(sp_.hook_clock.now())}
    if not (so_ok and sp_ok):
        info['cnt'] = ns.cnt
        return [('did not return', so_ok, sp_ok)], info
    regs = [i for i in CMP if not (pc in HL_DEAD and i in HL)]
    diff = [i for i in regs if Ro[i] != Rp[i]]
    if diff:
        f.append(('registers differ', diff, [Ro[i] for i in diff], [Rp[i] for i in diff]))
    if p.romw:
        f.append(('patched code wrote ROM',))
    bad = [e for e in ns.events if e[0] in ('in', 'out') or e[1] not in ALLOWED_NR]
    if bad:
        f.append(('port or NEXTREG outside the sprite registers', bad[:3]))
    if ns.nr.get(7, 0) & 3 != speed_in:
        f.append(('hook did not give the caller\'s CPU speed back', speed_in, ns.nr.get(7, 0)))
    dead = range(Ro[12] - 64, Ro[12])
    cavern = get(V_CAVERN)
    ula = (SCREEN, SCREEN_ATTR + hwaddr.ATTR_SIZE) if pc in (BLIT_PIX, BLIT_ATTR) else (0, 0)
    keys = (set(o.ov) | set(p.ov)) - {CNT}
    md = []
    for a in keys:
        if a in dead or ula[0] <= a < ula[1]:
            continue
        if o[a] != p[a]:
            md.append(a)
    if md:
        f.append(('memory differs', len(md), sorted(md)[:4]))
    if kind in FIGURE_KINDS and cnt_in >= NSPR:
        f.append(('sprite slots full: a figure was dropped',))
    info['cnt'] = ns.cnt
    if kind == 'cav':
        for m in check_patterns(o.__getitem__, ns):
            f.append(m)
        info['cavern'] = o[V_CAVERN]
    if pc == BLIT_PIX:
        if any(p.ov.get(SCREEN + i, -1) != get(PIX_CLEAN + i) for i in range(4096)):     # not-address: size
            f.append(('ULA pixels are not the clean buffer',))
        if clean0 is not None:
            now = bytes(get(PIX_CLEAN + i) for i in range(4096))                          # not-address: size
            info['ahead'] = sum(1 for i in range(4096) if now[i] != clean0[i])             # not-address: size
            pic = composite(clean0, ns.attr[:NSPR], ns.pat)
            truth = bytes(get(PIX_DIRTY + i) for i in range(4096))                        # not-address: size
            info['blit'] = 1
            picw = composite(clean0, ns.attr[:NSPR], ns.pat, True)
            info['wrapped'] = sum(1 for i in range(4096) if pic[i] != picw[i])      # not-address: size
            pic = picw
            if bytes(pic) != truth:
                bytes_diff = [i for i in range(4096) if pic[i] != truth[i]]                # not-address: size
                missing = [i for i in bytes_diff if truth[i] & ~pic[i]]
                if get(WIL + 3) == 0xFF and not missing:
                    # the pass a collision cut short: the original's figure stopped in mid-plot,
                    # the sprite is whole (the picture holds every pixel the original shows)
                    info['cut'] = 1
                else:
                    f.append(('picture differs (ULA + sprites vs the original)', len(bytes_diff),
                              ['0x%04X' % (PIX_DIRTY + i) for i in bytes_diff[:4]]))
            info['visible'] = sum(1 for a in ns.attr[:NSPR] if a[3] & 0x80)
            same = differ = 0
            for a in ns.attr[:NSPR]:
                if a[3] & 0x80:
                    x, y = a[0] + (a[2] & 1) * 256 - 32, a[1] - 32
                    cell = get(ATTR_DIRTY + (y >> 3) * 32 + (x >> 3))
                    if (a[2] >> 4) == ((cell & 7) | (8 if cell & 0x40 else 0)):
                        same += 1
                    else:
                        differ += 1
            info['ink same'], info['ink differs'] = same, differ
    elif pc == BLIT_ATTR:
        fill = R[6] == (ATTR_DIRTY >> 8) + 1
        wrong = 0
        for i in range(512):                        # not-address: size
            v = p.ov.get(SCREEN_ATTR + i, -1)
            if fill:
                exp = o.ov.get(SCREEN_ATTR + i, -1)             # the effect's colour, as the original
            elif cavern == ROOM_ANIM:
                exp = get(shown_set(get) + i)                    # the set the game's animation call shows
            else:
                exp = get(ATTR_CLEAN + i)
            if v != exp:
                wrong += 1
        if wrong:
            f.append(('ULA attributes are not the layer the hook shows', wrong))
        info['attr'] = 1
        if cavern == ROOM_ANIM and not fill:
            cells = sum(1 for i in range(512) if p.ov.get(SCREEN_ATTR + i) != o.ov.get(SCREEN_ATTR + i))   # not-address: size
            info['room15 cells'] = cells
            if cells > 4:                           # the portal's 2 x 2 paint is the only thing the original adds
                f.append(('room 15: more than the portal cells differ from the original', cells))
    return f, info


def _alt(patch):
    from .build import rom48
    alt = bytearray(rom48())
    alt[0x2000:0x4000] = patch.page      # not-address: the upper 8K of ROM 0
    return alt


_SIM = []


def _rw():
    if not _SIM:
        from .sk import _rw_simulator
        _SIM.append(_rw_simulator())
    return _SIM[0]


def _prepare(patch):
    patch._psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """Replay the RZX (original game); at every hook site run original and patched code from the same state and
    compare. Returns (Counter, examples[, states]). states: (site, registers, 64K memory, NextState) - up to `collect`
    per kind, every cavern load, and the first room-15 attribute blits."""
    from . import rzx as RZ
    _prepare(patch)
    c = collections.Counter()
    ex = collections.defaultdict(list)
    alt = _alt(patch)
    Rw = _rw()
    ns = NextState()
    st = {'clean0': None}
    states = []
    pcs = set(SITE_KIND) | INTERIORS | {LOOP_COPIED}
    hits = collections.Counter()

    def fail(k, info=()):
        c[k + '!'] += 1
        if len(ex[k]) < 5:
            ex[k].append((c['blit'],) + tuple(info))

    def on_pc(pc, sim):
        R, M = sim.registers, sim.memory
        hits[pc] += 1
        if not st.get('init'):           # the build starts from the stub's set-up routine, in the cavern the snapshot is in
            st['init'] = True
            if not run_setup(patch, bytes(M), ns, Rw):
                fail('set-up routine did not return')
            for m in check_patterns(M.__getitem__, ns):
                fail('set-up: ' + m[0], m[1:])
            ns.events = []
        if pc == LOOP_COPIED:            # the game has just copied the clean pixels to the dirty buffer
            st["clean0"] = bytes(M)[PIX_CLEAN:PIX_CLEAN + 4096]      # not-address: size
            return
        kind = SITE_KIND.get(pc)
        if not kind:
            return
        get = M.__getitem__
        cav = get(V_CAVERN)
        want = (collect and c['collected ' + kind] < collect) or (kind == 'cav' and c['collected cav %d' % cav] < 1) \
            or (kind == 'attr' and cav == ROOM_ANIM and c['collected room15'] < 2)
        if want:
            c['collected ' + kind] += 1
            c['collected cav %d' % cav] += kind == 'cav'
            c['collected room15'] += kind == 'attr' and cav == ROOM_ANIM
            states.append((pc, list(R), bytes(M), ns.clone()))
        fl, info = event(patch, pc, get, list(R), ns, alt, Rw, st['clean0'])
        c[kind] += 1
        c['T orig'] += info['t_o']
        c['T hook'] += info['t_p']
        if kind == 'blit':
            c['cavern %d' % cav] += 1
        if kind == 'wil':
            c['willy cavern %d' % cav] += 1
        c['most slots'] = max(c['most slots'], info['cnt'])
        for key in ('blit', 'cut', 'attr'):
            c['picture ' + key] += info.get(key, 0)
        if 'visible' in info:
            c['sprites shown'] += info['visible']
        c['ULA bytes a pass ahead'] += info.get('ahead', 0)
        c['wrapped bytes (past the right edge)'] += info.get('wrapped', 0)
        c['ink same'] += info.get('ink same', 0)
        c['ink differs'] += info.get('ink differs', 0)
        if 'room15 cells' in info:
            c['room 15 blits'] += 1
            c['room 15 cells the original adds'] += info['room15 cells']
        for k in fl:
            fail('%s: %s' % (kind, k[0]), k[1:])
        if progress and kind == 'blit' and c['blit'] % 500 == 0:
            progress(c['blit'], c)

    fc, err = RZ.trace(rzx_path, pcs, on_pc, stop=stop)
    if err:
        c['replay stopped: %s!' % err] += 1
    for a in INTERIORS:
        if hits[a] > 0:
            c['jump into a patched instruction (0x%04X)!' % a] += 1
    c['frames'] = fc
    return (c, dict(ex), states) if collect else (c, dict(ex))


# ---------------------------------------------------------------------------------------------
# Lockstep: the whole patched game against the original, same inputs (no RZX timing needed: the
# game never enables interrupts, so its logic depends only on the sequence of IN values)
# ---------------------------------------------------------------------------------------------

def inputs_of(rzx_path, stop=None):
    """The IN values of the recording, in order."""
    from skoolkit.rzxplay import parse_rzx
    vals = []
    n = 0
    for b in parse_rzx(rzx_path):
        o = b.obj
        fr = getattr(o, 'frames', None)
        if fr is None:
            continue
        for f in fr:
            vals.extend(o.data[f.start:f.end])
            n += 1
            if stop and n >= stop:
                return vals
    return vals


def lockstep(patch, z80, rzx_path, stop=None, progress=None):
    """Run the original and the patched game side by side on the same IN values; at each pass through the pixel blit
    compare registers and all RAM outside the ULA, the hook byte, the sites. -> Counter (failure keys end in !), examples."""
    from . import z80n
    from .machine import Machine
    _prepare(patch)
    c, ex = collections.Counter(), {}
    vals = inputs_of(rzx_path, stop)
    Rw = _rw()
    mo = Machine(z80)
    regs0 = list(mo.sim.registers)
    ram0 = bytes(mo.sim.memory)

    class Feed:
        def __init__(s):
            s.i = 0
            s.over = False

        def read_port(s, r, port):
            if s.i >= len(vals):
                s.over = True
                return 0xFF
            v = vals[s.i]
            s.i += 1
            return v

        def write_port(s, r, port, value, *x):
            pass

    alt = _alt(patch)
    mo_ = bytearray(ram0)
    mp_ = bytearray(alt[:SCREEN]) + bytearray(ram0[SCREEN:])
    for a, old, new in patch.sites:
        mp_[a:a + len(new)] = new
    mp_[CNT] = 0
    so = Rw(mo_, {})
    sp = Rw(mp_, {})
    so.registers[:] = regs0
    sp.registers[:] = regs0
    fo, fp = Feed(), Feed()
    so.set_tracer(fo)
    ns = NextState()
    clock = hooklib.NextModel(sp, speed=0)

    class TrP:
        def read_port(s, r, port):
            if port in (hwaddr.PORT_NEXT_REG_SELECT, hwaddr.PORT_NEXT_REG_DATA):
                return clock.read_port(r, port)
            return fp.read_port(r, port)

        def write_port(s, r, port, v, *x):
            if port in (hwaddr.PORT_NEXT_REG_SELECT, hwaddr.PORT_NEXT_REG_DATA):
                clock.write_port(r, port, v)
            else:
                ns.port_out(port, v)

    def nr(reg, value):
        clock.nextreg(reg, value)
        ns.nextreg(reg, value)
    sp.set_tracer(TrP())
    z80n.install(sp, nr)
    if not run_setup(patch, ram0, ns, Rw):
        c['set-up routine did not return!'] += 1
    site_bytes = {a + k for a, old, new in patch.sites for k in range(len(new))}
    expect = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}
    Ro, Rp = so.registers, sp.registers
    opso, opsp = so.opcodes, sp.opcodes
    n = 0
    clean0 = None
    while fo.i < len(vals):
        while Ro[24] != BLIT_PIX and not fo.over:
            opso[mo_[Ro[24]]]()
        while Rp[24] != BLIT_PIX and not fp.over:
            if Rp[24] == LOOP_COPIED:
                clean0 = bytes(mp_[PIX_CLEAN:PIX_CLEAN + 4096])      # not-address: size
            opsp[mp_[Rp[24]]]()
        if fo.over or fp.over:
            break
        n += 1
        c['blits compared'] += 1
        c['cavern %d' % mo_[V_CAVERN]] += 1
        rd = [i for i in CMP if Ro[i] != Rp[i]]
        # (HL has no value here: the site loads it. Dead stack below SP may differ.)
        if rd and rd != [6, 7]:
            c['registers differ!'] += 1
            ex.setdefault('registers', (n, rd))
        sp_ = Ro[12]
        if fo.i != fp.i:
            c['input position differs!'] += 1
            ex.setdefault('input', (n, fo.i, fp.i))
        if any(mp_[a] != v for a, v in expect.items()):
            c['game wrote a patch site!'] += 1
            ex.setdefault('site', (n,))
        lo = hwaddr.ATTR + hwaddr.ATTR_SIZE        # the ULA and the printer buffer are out; the rest must be equal
        a = bytes(mo_[lo:sp_ - 64]) + bytes(mo_[sp_:65536])
        b = bytes(mp_[lo:sp_ - 64]) + bytes(mp_[sp_:65536])
        if a != b:
            d = [i for i in range(lo, 65536) if not sp_ - 64 <= i < sp_ and mo_[i] != mp_[i]
                 and i != CNT and i not in site_bytes and not hwaddr.PRINTER_BUFFER <= i < hwaddr.SYSVARS]
            if d:
                c['memory differs!'] += 1
                ex.setdefault('memory', (n, len(d), ['0x%04X' % x for x in d[:6]]))
        if progress and n % 500 == 0:
            progress(n, c)
        opso[mo_[Ro[24]]]()
        opsp[mp_[Rp[24]]]()
        while Rp[24] != BLIT_PIX + 3:       # e_blit: hides the slots this pass did not use
            opsp[mp_[Rp[24]]]()
        if clean0 is not None:
            pic = composite(clean0, ns.attr[:NSPR], ns.pat, True)
            truth = bytes(mo_[PIX_DIRTY:PIX_DIRTY + 4096])        # not-address: size
            if bytes(pic) == truth:
                c['pictures identical'] += 1
            elif mo_[WIL + 3] == 0xFF and not any(truth[i] & ~pic[i] for i in range(4096)):    # not-address: size
                c['pictures cut short by a collision'] += 1
            else:
                c['picture differs!'] += 1
                ex.setdefault('picture', (n, mo_[V_CAVERN], sum(1 for i in range(4096) if pic[i] != truth[i])))   # not-address: size
    c['inputs used'] = fo.i
    c['inputs total'] = len(vals)
    return c, ex


# ---------------------------------------------------------------------------------------------
# Unit tests: what the recording may not reach
# ---------------------------------------------------------------------------------------------

def _original_plot(mem, R, pc, alt, Sim):
    """Run the original from pc to the end of the site on an empty dirty buffer -> its 4K."""
    O, _ = _overlays(mem.__getitem__, alt, {})
    o = O()
    so = _machine(Sim, o, list(R), NextState())
    end, sp0 = STOP.get(pc, pc + 3), R[12]
    _run(so, lambda r: r[24] == end and r[12] == sp0)
    truth = bytearray(4096)                                 # not-address: size
    for a, v in o.ov.items():
        if PIX_DIRTY <= a < PIX_DIRTY + 4096:               # not-address: size
            truth[a - PIX_DIRTY] = v
    return truth


def _canvas_case(patch, pc, R, mem, alt, Sim, ns0):
    """Original plot on an empty buffer -> its bits; patched -> the sprite. They must agree."""
    m2 = bytearray(mem)
    m2[PIX_DIRTY:PIX_DIRTY + 4096] = bytes(4096)            # not-address: size
    ns = ns0.clone()
    ns.cnt = 0
    fl, info = event(patch, pc, m2.__getitem__, R, ns, alt, Sim)
    truth = _original_plot(m2, R, pc, alt, Sim)
    pic = composite(bytes(4096), [ns.attr[0]], ns.pat)      # not-address: size
    if bytes(pic) != bytes(truth):
        fl = list(fl) + [('sprite differs from the plot', sum(1 for i in range(4096) if pic[i] != truth[i]))]   # not-address: size
    return fl, ns


def _call(Sim, mem, R, addr, limit=2000000):
    """Run a game routine from `addr` on a copy of the state to its RET; -> the memory after."""
    m = bytearray(mem)
    r = list(R)
    r[12] = STACK_TOP
    m[STACK_TOP], m[STACK_TOP + 1] = RET_AT & 255, RET_AT >> 8
    r[24] = addr
    sim = _machine(Sim, m, r, NextState())
    ok = _run(sim, lambda q: q[24] == RET_AT and q[12] == STACK_TOP + 2, limit)
    return m, ok


def run_setup(patch, mem, ns, Sim):
    """The stub's set-up routine on a copy of the 64K `mem` (the game's graphics are read from it) -> True when it returned."""
    m = bytearray(mem)
    m[SETUP:SETUP + len(patch.stub_extra)] = patch.stub_extra
    m[STACK_TOP], m[STACK_TOP + 1] = RET_AT & 255, RET_AT >> 8
    r0 = list(Sim(bytearray(65536), {}).registers)          # not-address: size
    r0[12], r0[24] = STACK_TOP, SETUP
    sim = _machine(Sim, m, r0, ns)
    return _run(sim, lambda q: q[24] == RET_AT)


def unit_tests(patch, states, neg=None, quick=False):
    """states from verify(collect=n): (site, registers, 64K memory, NextState). -> Counter; failures end in '!'."""
    c = collections.Counter()
    alt = _alt(patch)
    Sim = _rw()
    _prepare(patch)
    by = collections.defaultdict(list)
    for pc, R, mem, ns in states:
        by[pc].append((R, mem, ns))
    anyst = states[0] if states else None

    def one(pc, R, mem, ns, clean0=None):
        return event(patch, pc, mem.__getitem__, list(R), ns, alt, Sim, clean0)

    def put(key, ok, example=''):
        c['%s %s' % (key, 'ok' if ok else 'FAIL!')] += 1
        if not ok and example and c['  ' + key] < 3:
            c['  ' + key] += 1
            c['  %s: %s' % (key, str(example)[:110])] += 1

    # setup routine: palette index o << 4 + 1 = Spectrum colour o; this snapshot's patterns; all sprites hidden; on
    if anyst:
        ns = NextState()
        done = run_setup(patch, anyst[2], ns, Sim)
        put('setup', done and all(ns.pal.get(o << 4 | 1) == SPECCY[o] for o in range(16)) and ns.nr.get(0x15) == 1 and
            ns.nr.get(0x4B) == 0 and ns.nr.get(0x43) == 0x20 and not any(a[3] & 0x80 for a in ns.attr) and
            not check_patterns(anyst[2].__getitem__, ns), check_patterns(anyst[2].__getitem__, ns))
    if NSPR < 18:                                           # not-address: the peak figures a pass in the recording
        put('slots hold the peak of 18 figures', False)

    # (a) every cavern load seen in the recording: patterns and palette from the graphics the load leaves
    for R, mem, ns0 in by.get(KIND_PC['cav'], []):
        ns = ns0.clone()
        fl, info = one(KIND_PC['cav'], R, mem, ns)
        put('cavern load', not fl, fl[:1])
    # the same, from every speed the caller may have set
    if by.get(KIND_PC['cav']):
        R, mem, ns0 = by[KIND_PC['cav']][0]
        for sp in range(4):
            ns = ns0.clone()
            ns.nr[7] = sp
            fl, _ = one(KIND_PC['cav'], R, mem, ns)
            put('cavern load at speed', not fl, fl[:1])

    # (b) each plot kind on an empty buffer at edge positions, every frame the game can select (E = frame * 32;
    # frames 4-7 are the ones the game selects with bit 7 in the later rooms)
    def frames(kind):
        if kind in ('hg', 'sky', 'vg'):
            return [(G_GUARD >> 8, fr * 32) for fr in range(8)]
        if kind == 'kfl':
            return [(G_KONG >> 8, G_KONG & 255), (G_KONG >> 8, (G_KONG & 255) + 32)]
        return [(G_EUGENE >> 8, G_EUGENE & 255)]

    for kind in ('hg', 'sky', 'vg', 'eug', 'kfl'):
        pc = KIND_PC[kind]
        base = by.get(pc) or by.get(KIND_PC['hg'])
        if not base:
            continue
        for R, mem, ns0 in base[:(1 if quick else 2)]:
            for d, e in frames(kind):
                for row in (0, 8, 24, 56):
                    for col in (0, 1, 15, 30):
                        for pix in (0, 3, 7):
                            y = row * 2 + pix
                            if y > 112:                         # not-address: the last row a 16-high figure fits
                                continue
                            r = list(R)
                            r[24], r[4], r[5], r[3] = pc, d, e, 1
                            r[6] = (PIX_DIRTY >> 8) | (y & 7) | ((y & 0xC0) >> 3)
                            r[7] = col | ((y & 0x38) << 2)
                            fl, _ = _canvas_case(patch, pc, r, mem, alt, Sim, ns0)
                            put('plot cases', not fl, '%s e %d row %d col %d %s' % (kind, e, y, col, str(fl[:1])[:60]))

    # (c) Willy: every frame and facing, column edges, row edges
    for R, mem, ns0 in by.get(KIND_PC['wil'], [])[:1]:
        for facing in (0, 1):
            for fr in range(4):
                for col in (0, 15, 30):
                    for y in (0, 1, 7, 8, 63, 64, 100, 112):
                        m2 = bytearray(mem)
                        m2[PIX_DIRTY:PIX_DIRTY + 4096] = bytes(4096)        # not-address: size
                        m2[W_DIR], m2[W_FRAME] = facing, fr
                        m2[W_CELL] = (m2[W_CELL] & 0xE0) | col
                        m2[WIL] = y * 2
                        ns = ns0.clone()
                        ns.cnt = 0
                        r = list(R)
                        fl, _ = event(patch, KIND_PC['wil'], m2.__getitem__, r, ns, alt, Sim)
                        O, _ = _overlays(m2.__getitem__, alt, {})
                        o = O()
                        so = _machine(Sim, o, list(r), NextState())
                        sp0 = r[12]
                        ret = m2[sp0] | m2[sp0 + 1] << 8
                        _run(so, lambda q: q[24] == ret and q[12] == sp0 + 2)
                        truth = bytearray(4096)                             # not-address: size
                        for a, v in o.ov.items():
                            if PIX_DIRTY <= a < PIX_DIRTY + 4096:           # not-address: size
                                truth[a - PIX_DIRTY] = v
                        pic = composite(bytes(4096), [ns.attr[0]], ns.pat)  # not-address: size
                        if bytes(pic) != bytes(truth):
                            fl = list(fl) + [('sprite differs from Willy', 1)]
                        put('Willy cases', not fl, 'facing %d fr %d col %d y %d %s' % (facing, fr, col, y, str(fl[:1])[:60]))

    # (d) slot guard: figures past the last slot leave the sprites alone; the peak of 18 all fit
    hg = by.get(KIND_PC['hg'])
    if hg:
        R, mem, ns0 = hg[0]
        ns = ns0.clone()
        ns.cnt = 0
        ok = True
        for i in range(18):                                 # not-address: the peak figures a pass in the recording
            fl, _ = one(KIND_PC['hg'], R, mem, ns)
            ok = ok and not fl
        shown = sum(1 for a in ns.attr[:NSPR] if a[3] & 0x80)
        put('18 figures all get a slot', ok and ns.cnt == 18 and shown >= 18, (ns.cnt, shown))
        ns = ns0.clone()
        ns.cnt = NSPR
        before = [list(a) for a in ns.attr]
        fl, _ = one(KIND_PC['hg'], R, mem, ns)
        put('slot guard', ns.attr == before and ns.cnt == NSPR and fl == [('sprite slots full: a figure was dropped',)], fl)

    # (e) screens without figures: title, game over, ending hide every slot, at every CPU speed
    pool = [(KIND_PC['cav'], R, mem, n) for pc in (KIND_PC['blit'], KIND_PC['wil']) for R, mem, n in by.get(pc, [])[:1]]

    def hide_run(pc, st, speed):
        _pc, R, mem, ns0 = st
        ns = ns0.clone()
        for i in range(NSPR):
            ns.attr[i][3] |= 0x80
        ns.cnt = 5                                          # not-address: a counter value
        ns.nr[7] = speed
        r = list(R)
        r[24] = pc
        fl, _ = event(patch, pc, mem.__getitem__, r, ns, alt, Sim)
        return fl, [i for i in range(NSPR) if ns.attr[i][3] & 0x80] + ([-1] if ns.cnt else [])
    if pool:
        hc = hooklib.hide_cases(pool, HIDES, hide_run, per_site=2)
        for k, v in hc.items():
            if k.startswith('  '):
                c[k] += v
            else:
                c['hide ' + k] += v

    # (f) the attribute blit: the extra-life fill keeps the effect; room 15 shows the game's own animation set
    for R, mem, ns0 in by.get(KIND_PC['attr'], [])[:1]:
        m2 = bytearray(mem)
        r = list(R)
        r[6], r[7] = (ATTR_DIRTY >> 8) + 1, 0xFF            # HL after the fill
        m2[ATTR_DIRTY:ATTR_DIRTY + 512] = bytes([0x28]) * 512   # not-address: size
        fl, _ = one(KIND_PC['attr'], r, m2, ns0.clone())
        put('extra-life fill', not fl, fl[:1])
        for cavern in (0, 7, 12):
            m2 = bytearray(mem)
            m2[V_CAVERN] = cavern
            fl, _ = one(KIND_PC['attr'], R, m2, ns0.clone())
            put('clean attributes', not fl, fl[:1])
        # room 15: every phase and counter, with the game's own animation routine laid down first
        for phase in (1, 2, 3, 4):
            for count in (1, 2, 3, 4):
                m2 = bytearray(mem)
                m2[V_CAVERN], m2[V_PHASE], m2[V_COUNT] = ROOM_ANIM, phase, count
                m3, ok = _call(Sim, m2, R, ROOM_ANIM_ROUTINE)
                m3[ATTR_DIRTY + 5], m3[ATTR_DIRTY + 6] = 0x45, 0x45     # not-address: two portal-like paint cells
                r = list(R)
                fl, info = one(KIND_PC['attr'], r, m3, ns0.clone())
                put('room 15 animation sets', ok and not fl, fl[:1])

    # (g) the speed matrix: every hook entered at each of the four CPU speeds leaves the caller's speed, same result
    sites = []
    run_state = {}
    for kind, pc in KIND_PC.items():
        st = (by.get(pc) or by.get(KIND_PC['hg']) or [None])[0]
        if st:
            sites.append(pc)
            run_state[pc] = st

    def matrix(pc, speed):
        R, mem, ns0 = run_state[pc]
        ns = ns0.clone()
        ns.nr[7] = speed
        r = list(R)
        r[24] = pc
        fl, _ = event(patch, pc, mem.__getitem__, r, ns, alt, Sim)
        return ns.nr.get(7, 0) & 3, (tuple(map(tuple, ns.attr)), ns.cnt, tuple(sorted(ns.pal.items())), bytes(ns.pat), len(fl))
    if sites:
        mc, rows = hooklib.every_site(sites, matrix)
        for k, v in mc.items():
            c['speed matrix ' + k + ('' if k.endswith('!') else ' ok' if k == 'cases' else '')] += v
    return c


def _edit(patch, name, sym, old, new, window=120):
    q = copy.copy(patch)
    off = patch.syms[sym] - 0x2000
    page = bytearray(patch.page)
    i = bytes(page).index(old, off)
    if i - off > window:
        raise ValueError('negative control %s: bytes not found near %s' % (name, sym))
    page[i:i + len(new)] = new
    q.page = bytes(page)
    return name, q


def negative_patches(patch):
    """Broken builds, each of which the verify must fail: (name, patch)."""
    out = []
    w = lambda a: bytes([a & 255, a >> 8])      # noqa: E731
    out.append(_edit(patch, 'pixel blit keeps the figures', 'e_blit', ldhl(PIX_CLEAN), ldhl(PIX_DIRTY)))
    out.append(_edit(patch, 'attr blit keeps the figure paint', 'e_attr', ldhl(ATTR_CLEAN), ldhl(ATTR_DIRTY)))
    # sprite Y off by one: ADD A,32 -> ADD A,33 in putxy (shared by every figure)
    q = copy.copy(patch)
    page = bytearray(patch.page)
    off = patch.page.index(bytes.fromhex('c620ed9236'))
    page[off + 1] = 33
    q.page = bytes(page)
    out.append(('sprites one row low', q))
    out.append(_edit(patch, 'patterns inverted', 'e_cav', bytes.fromhex('110001'), bytes.fromhex('110100'), 400))
    # a hook that loses a register: POP BC -> NOP before the plot jump
    q = copy.copy(patch)
    page = bytearray(patch.page)
    i = bytes(page).index(bytes.fromhex('c1f1c3') + w(PLOT))
    page[i] = 0x00
    q.page = bytes(page)
    out.append(('plot hook loses a register', q))
    # a site that never runs: the plain CALL stays in the game (no sprite for the guardians)
    q = copy.copy(patch)
    q.sites = [(a, old, old if a == KIND_PC['hg'] else new) for a, old, new in patch.sites]
    out.append(('guardian hook never runs', q))
    # the cavern hook as the Manic Miner build orders it: patterns built first, the load last (stale patterns)
    q = copy.copy(patch)
    page = bytearray(patch.page)
    off = patch.syms['e_cav'] - 0x2000
    if bytes(page[off:off + 3]) != b'\xCD' + w(S('local.cavern.load')):
        raise ValueError('negative control: e_cav does not start with the load call')
    page[off:off + 3] = b'\x00\x00\x00'
    k = bytes(page).index(bytes.fromhex('c1f1c9'), off)
    extra = patch.regblock + 20 - 0x2000                    # not-address: free bytes after the register block
    page[extra:extra + 5] = bytes.fromhex('c1f1c3') + w(S('local.cavern.load'))
    page[k:k + 3] = b'\xC3' + w(patch.regblock + 20)
    q.page = bytes(page)
    out.append(('cavern hook builds before the load', q))
    # room 15 shows the clean layer
    out.append(_edit(patch, 'room 15 source is the clean layer', 'e_attr', b'\xFE' + bytes([ROOM_ANIM]), b'\xFE\x63', 40))
    # room 15 takes the raw phase (no counter-1 correction): DEC H -> NOP
    out.append(_edit(patch, 'room 15 takes the raw phase', 'e_attr', bytes.fromhex('3a') + w(V_COUNT) + b'\x67\x3a' + w(V_PHASE) + b'\x25',
                     bytes.fromhex('3a') + w(V_COUNT) + b'\x67\x3a' + w(V_PHASE) + b'\x00', 60))
    # only 16 slots (Manic Miner's number): CP 24 -> CP 16 in putxy
    q = copy.copy(patch)
    page = bytearray(patch.page)
    pat = b'\x3a' + w(CNT) + b'\xFE' + bytes([NSPR]) + b'\xD0'
    off = bytes(page).index(pat)
    page[off + 4] = 16                                      # not-address: Manic Miner's slot count
    q.page = bytes(page)
    out.append(('16 sprite slots', q))
    # the hook counter on the byte the game reads (one above)
    q = copy.copy(patch)
    page = bytearray(patch.page)
    old = w(CNT)
    new = w(CNT + 1)
    n = 0
    i = bytes(page).find(old)
    while i >= 0:
        if i > 0 and page[i - 1] in (0x3A, 0x32):
            page[i:i + 2] = new
            n += 1
        i = bytes(page).find(old, i + 1)
    if not n:
        raise ValueError('negative control: counter references not found')
    q.page = bytes(page)
    out.append(('hook counter one byte up', q))
    return out


def negative_run(patch, rzx, frames=2000):
    """Each broken build on the start of the real recording. -> {name: failures found}."""
    res = {}
    for name, q in negative_patches(patch):
        c, ex = verify(q, rzx, stop=frames)
        res[name] = {k: v for k, v in c.items() if k.endswith('!')}
    return res


# ---------------------------------------------------------------------------------------------
# The whole run
# ---------------------------------------------------------------------------------------------

def auto(a, z80, name, out, say):
    from . import z80tonex as zt
    from .nextboot import check
    say('Game      : %s' % name)
    say('Engine    : eugene_lord_of_the_bathroom (back buffer: blit sources redirected, every plot -> a sprite; 128K snapshot, 48K game)')
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()      # noqa: E731
    plain = os.path.join(str(out), name + '.nex')
    conv = zt.convert(str(z80), plain, TAIL_ADDR, True, quiet=True, keep_printer_buffer=True)
    bad = check(plain, str(z80), None, (conv[1], conv[1] + len(conv[2])))
    say('Plain     : %s  %s  boot %s  (tail 0x%04X = printer buffer, snapshot bytes put back)' % (
        os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200], TAIL_ADDR))
    patch = Patch()
    spr = os.path.join(str(out), name + '_sprites.nex')
    conv = zt.convert(str(z80), spr, None, True, quiet=True, patch=patch)
    bad2 = check(spr, str(z80), patch, (conv[1], conv[1] + len(conv[2])))
    say('Sprites   : %s  %s  boot %s  (tail %d bytes at 0x%04X, below the hook counter at 0x%04X)' % (
        os.path.basename(spr), md5(spr), 'OK' if not bad2 else 'MISMATCH %s' % str(bad2[:3])[:200], len(conv[2]), conv[1], CNT))
    ok = not bad and not bad2 and conv[1] + len(conv[2]) <= CNT
    states = []
    first = None
    for r in list(a.rzx or []):
        first = first or r
        quick = getattr(a, 'quick', None)
        c, ex, st = verify(patch, r, stop=quick, collect=3)
        states += st
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        ok = ok and not fails and c['picture blit'] > 0     # a replay that shows no frame proves nothing
        runchecks.measured(runchecks.RUN, 'sprite pictures compared with the original frame', c['picture blit'],
                           sum(v for k, v in c.items() if k.endswith('!')))
        say('Verify    : %s  %d frames, %s -> %s' % (
            os.path.basename(str(r)), c['frames'],
            ', '.join('%s %d' % (k, c[k]) for k in ('blit', 'attr', 'cav', 'title', 'over', 'sword') + FIGS),
            ('IDENTICAL' if c['picture blit'] else 'NO GAME FRAME REACHED') if not fails else 'FAILED %s' % fails))
        say('            pictures compared %d (cut short by a collision %d), attribute copies %d (room 15: %d, cells the original '
            'adds there %d), most slots used %d of %d, sprites shown %d, ULA bytes a pass ahead %d, bytes the original wraps past the right edge (a sprite is clipped) %d; sprite ink = the original '
            'cell ink at its top left: %d, not: %d' % (
                c['picture blit'], c['picture cut'], c['picture attr'], c['room 15 blits'], c['room 15 cells the original adds'],
                c['most slots'], NSPR, c['sprites shown'], c['ULA bytes a pass ahead'], c['wrapped bytes (past the right edge)'], c['ink same'], c['ink differs']))
        extra = c['T hook'] - c['T orig']
        say('Pace      : hooks add %d T at the 3.5 MHz clock (28 MHz inside the hooks, factor 8) = %.2f%% of %d frames of %d T; '
            '%d hook calls, %.0f T each' % (extra, 100.0 * extra / max(1, c['frames'] * 69888), c['frames'], 69888,
                                            sum(c[k] for k in KIND_PC), extra / max(1, sum(c[k] for k in KIND_PC))))
        say('            caverns reached: %s' % ' '.join('%d:%d' % (i, c['cavern %d' % i]) for i in range(20) if c['cavern %d' % i]))
        say('            Willy plotted in caverns: %s' % ' '.join(str(i) for i in range(20) if c['willy cavern %d' % i]))
        unrun = [k for k in FIGS + ('blit', 'attr', 'cav', 'title', 'over', 'sword') if not c[k]]
        say('            hooks that never ran in this recording: %s' % (' '.join(unrun) or 'none'))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:220]))
        lc, lx = lockstep(patch, str(z80), r, stop=quick)
        lf = {k: v for k, v in lc.items() if k.endswith('!')}
        ok = ok and not lf and lc['blits compared'] > 0
        runchecks.measured(runchecks.RUN, 'lockstep passes compared (original vs patched game)', lc['blits compared'],
                           sum(v for k, v in lc.items() if k.endswith('!')))
        say('Lockstep  : %s  whole patched game vs original, %d blits compared (pictures identical %d, cut short %d), '
            '%d/%d inputs -> %s' % (
                os.path.basename(str(r)), lc['blits compared'], lc['pictures identical'], lc['pictures cut short by a collision'],
                lc['inputs used'], lc['inputs total'],
                'IDENTICAL' if not lf else 'FAILED %s %s' % (lf, str(lx)[:300])))
    if states:
        u = unit_tests(patch, states)
        uf = {k: v for k, v in u.items() if k.endswith('FAIL!')}
        ok = ok and not uf
        runchecks.measured(runchecks.RUN, 'unit cases', sum(v for k, v in u.items() if k.endswith(' ok')),
                           sum(v for k, v in u.items() if k.endswith('FAIL!')))
        say('Unit      : %s -> %s' % (', '.join('%s %d' % (k, v) for k, v in sorted(u.items()) if k.endswith(' ok')),
                                      'PASS' if not uf else 'FAIL %s' % uf))
        for k, v in u.items():
            if k.startswith('  '):
                say('            %s' % k)
        negs = negative_patches(patch)
        outcome = {}
        for nm, q in negs:
            # the cavern hook first runs at the first cavern change (about frame 4000); the others show at once
            late = nm in ('patterns inverted', 'cavern hook builds before the load')
            c, ex = verify(q, first, stop=4500 if late else min(getattr(a, 'quick', None) or 2000, 2000))
            seen = sum(v for k, v in c.items() if k.endswith('!'))
            un = unit_tests(q, states, quick=True)
            hit = sum(v for k, v in un.items() if k.endswith('FAIL!'))
            outcome[nm] = bool(seen or hit)
            say('Negative  : %s -> %s' % (nm, ('DETECTED (replay %d, unit cases %d)' % (seen, hit)) if seen or hit else 'NOT DETECTED!'))
        runchecks.negatives(runchecks.RUN, outcome)
        ok = ok and all(outcome.values())
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
