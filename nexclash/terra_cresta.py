"""Terra Cresta (Imagine, 1986, 128K) engine 'terra_cresta': the frame's figures as hardware sprites lying on their own
pixels. Facts and design: games/terra_cresta.md; hooks: asm/terra_cresta_hooks.asm; sites: docs/sites/terra_cresta.json
(card patch.display-atomic-switch).

Each game frame the view (a ring buffer) is copied to the shown screen; the enemies are drawn into the ring buffer (the
ones drawn after the copy show at the next copy), the player's ship, the enemy bullets and the player's shots straight
onto the shown screen, interrupts off. The game's memory and screen stay the original's. The build records each figure
where the game draws it (e_plot: the masked plotter 0xA2FE, the ship; e_orp: the OR plotter, the bullets; e_bplot: the
ring-buffer plotter 0xA07C, the enemies; e_shot: the shot plotter's CALL 0xA788) and shows it as 4-bit 16 x 16 sprites:
the ship, bullets and shots at their own plots, the enemies right after the view copy (e_view), all before the beam can
be back at them when the original's are; e_commit (after the last figure, 0x9342) hides the sprites left over from the
last frame. Every image is built before the first life (prebuild): a build while playing made the frame's later drawing,
the WINGER READY text, late for the beam.
One fixed colour set a figure kind (FIGPAL, the sprite palette offset = the kind), never read from the screen: pixel 1
the graphic's lines, 2 the body (inside the game's own mask; its holes stay see-through), 3 a 1-pixel outline (up, down,
left, right only). No item colours a screen cell. Scenery, HUD and side bar stay on the ULA. The game never writes 0x7FFD
in play and runs no ROM code: the hooks sit in alt ROM image 1 and map their state page at slot 0 while they run. The
engine brings its own verify and boot check (the generic ones are 48K only).
"""
import collections
import hashlib
import json
import os

from . import enginekit, figoutline, hooklib, hwaddr, recolour as rc, runchecks, scenerypaint, sitetable, visiblecheck

ENGINE = 'terra_cresta'
T = sitetable.load(ENGINE)
S = T.site
# R left out (PLAYBOOK 6 exception, games/terra_cresta.md "R"): the game sets R with LD R,A at 0x935F after every hook
# site and before its only R read (LD A,R at 0xA94F); no hook keeps R.
CMP = [i for i in hooklib.CMP_R if i != 15]

PLOT, BODY = S('plotter.entry'), S('local.plot.body')
ORP = S('local.orplot.after_call')
COMMIT, SCROLL, COPY = S('local.frame.commit'), S('local.scroll.entry'), S('local.view.copy')
SHOWN, ORLIST, TEXT_END = S('local.view.shown'), S('local.orplot.list'), S('local.ready.text_end')
TYPES, SHIFTS, NARROW = S('local.plot.types'), S('local.plot.shifts'), S('local.plot.type2_shifts')
OR_STREAM = S('local.orplot.stream')
SHIP_GFX, SHIP_HIT_GFX = S('local.ship.gfx'), S('local.ship.hit_gfx')     # ship type 0's graphic: flying, hit
BPLOT, BTYPES, LATE_END = S('local.bplot.entry'), S('local.bplot.types'), S('local.bplot.late_end')
SHOT, SHOT_ADDR, SHOT_PATS = S('local.shot.call'), S('local.shot.screen_addr'), S('local.shot.patterns')
LIFE, LIFE_SETUP, READY = S('local.life.call'), S('local.life.setup'), S('local.ready.shown')
OVER, OVER_EXIT = S('local.over.jump'), S('local.over.exit')
TAIL = S('start.tail')
ROM_ORG = 0x2800                        # not-address: the alt ROM image's hook origin (asm ROM_ORG)
ALT_PAGE, ALT_BANK = 24, 12             # not-address: alt ROM image 1's 8K pages, their 16K bank
STATE = 21                              # not-address: z80tonex.STUB_PAGE_HI, the hooks' state page (asm STATE)
V_N, V_OLD, V_NEW, V_BAD = 4, 5, 6, 7   # not-address: state page offsets (as in the asm)
V_SEQ, V_NC, V_HOLD, V_RR, REC, CAR = 8, 0x15, 0x17, 0x19, 0x20, 0xA0               # not-address: state page offsets (as in the asm)
META, GRPOF, OWNER, USED, TABLES_END = 0x500, 0x900, 0xA00, 0xA20, 0xA40   # not-address: the image tables there (as in the asm)
CPAGE, SLOT2 = 40, 10                   # not-address: the built images' first Next page, the game's page at 0x4000 (asm)
OR_YMAX, OR_XMIN = 184, 104             # not-address: the OR plotter's clip (asm OR_YMAX, OR_XMIN)
BANK_N = hwaddr.BANK_SIZE
NIMG, IMG_HIT = 172, 28                 # not-address: images, the hit ship's first image number (asm NIMG, IMG_HIT)
# The beam (verify, "late for the beam"): T from the frame's view copy, called as the display starts. SHOW_T later the beam is
# back at the view's top line, LINE_T a line. The enemies (in the view the copy shows) and the ready text may never be late.
# With every winger docked the game draws its last shots as the beam comes: LATE_SHARE is the part of the figures that may
# come one TV frame later than the original's, LATE_T the most T (3.5 MHz) the hooks may add to one frame after its copy.
SHOW_T, LINE_T, TEXT_Y = 70908, 228, 112     # not-address: a 128K TV frame, a line, the ready text's first line
LATE_SHARE, LATE_T = 0.08, 18000             # not-address: a share, T-states
MAX_CLEARANCE = 64                      # not-address: stack bytes below SP a hook may leave different
KINDS = {PLOT: 'p', ORP: 'o', BPLOT: 'b', SHOT: 's', SHOWN: 'v', COMMIT: 'c', LIFE: 'l', READY: 'y', OVER: 'g'}
SITES_HOOK = dict.fromkeys(KINDS, 3)   # not-address: bytes of game code each hook's JP covers
INTERIORS = {a + k: a for a, n in SITES_HOOK.items() for k in range(1, n)}
PCS = set(SITES_HOOK) | set(INTERIORS)
# One fixed colour set a figure kind, RRRGGGBB (index 1 the graphic's lines, 2 the body, 3 the outline); the sprite palette
# offset is the kind. The same bytes as asm figpal (setup); verify fails when they differ. Change both after a board test
# (agent-chosen, provisional; games/terra_cresta.md "Colours").
OUTLINE = 0xB6                          # not-address: dark white, every figure's outline
FIGNAMES = ("the player's ship", 'enemy bullets', 'enemies', "the player's shots")
FIGSET = ((0x00, 0xB6, OUTLINE),        # 0 the ship: black lines, dark white body (the owner's player colour)
          (0x00, 0xFC, OUTLINE),        # 1 bullets: black lines, bright yellow body (their most common paper)
          (0x00, 0xFC, OUTLINE),        # 2 enemies: black lines, bright yellow body (their most common paper)
          (0x00, 0x00, OUTLINE))        # 3 shots: black lines (their most common ink), no body
FIGPAL = bytes(b for k in FIGSET for b in (0,) + k + (0,) * 12)
# Painting (docs/COLOURS.md): a colour map gives a figure kind another fixed colour (RRRGGGBB, 1-255, for its body; the
# shots' lines). Only the sprite palette in the loader stub's bank changes, never a byte the game reads.
COLOURS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'docs', 'profiles', ENGINE + '_colours.json')
RECOLOUR = {'game': ENGINE, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'note': 'one fixed colour a figure kind (RRRGGGBB for all eight pixels): ship, bullets, enemies, shots'}
PAINT_KEYS = {'ship': 2, 'bullets': 16 + 2, 'enemies': 32 + 2, 'shots': 48 + 1}      # not-address: places in FIGPAL
STUB_BANK, SETUP_AT = 10, 0x1000        # not-address: the loader stub's bank, the setup code's place in it
scenery_map = scenerypaint.ula_map      # the view is copied to the screen every game frame: the screen's cells are its map
HDIL = 1                                # not-address: outline pixels left and right (asm hd_n)


def figpal(cmap=None):
    """FIGPAL with a colour map's figure kinds changed."""
    pal = bytearray(FIGPAL)
    for k, e in (cmap or {}).items():
        if k not in PAINT_KEYS:
            raise ValueError('no figure kind %r (kinds: %s)' % (k, ', '.join(PAINT_KEYS)))
        c = set(e[2])
        if len(c) != 1 or not 0 <= min(c) <= 255:
            raise ValueError('%s: one colour (0-255) for the whole figure, got %s' % (k, sorted(c)))
        if min(c):                      # 0: the default
            pal[PAINT_KEYS[k]] = min(c)
    return bytes(pal)


def load_colours():
    """The build's colour map ({} = FIGPAL)."""
    from . import coloursheet
    return coloursheet.load(rc.build_colours_path(COLOURS))


def colour_identity(peek):
    """What a paint file's keys mean: the figure kinds of the plotters whose unpatched code and tables these bytes are."""
    d = hashlib.md5()
    for k in sorted(T.sites):
        if T.expected(k) and S(k) not in SITES_HOOK:
            d.update(bytes(peek(S(k) + i) for i in range(len(T.expected(k)))))
    return {'schema': 1, 'game': ENGINE, 'engine': ENGINE, 'keys': 'figure kind, one RRRGGGBB colour (1)',
            'inputs': d.hexdigest(), 'geometry': None}


def recolour(nex, cmap):
    """A sprite build (outline on or off) with the figure kinds' colours of cmap ({}: the defaults)."""
    b = rc.banks(nex)
    p = Patch(cmap={})
    at = SETUP_AT + p.syms['figpal'] - p.syms['setup']
    if STUB_BANK not in b or ALT_BANK not in b:
        raise ValueError('not a Terra Cresta sprite build (banks %d and %d)' % (STUB_BANK, ALT_BANK))
    new, code = bytearray(b[STUB_BANK]), bytearray(b[ALT_BANK][ROM_ORG - 0x2000:][:len(p.rom_code)])   # not-address
    o = p.syms['v_outl'] - ROM_ORG + 1
    if code[o] == 0:
        code[o] = p.rom_code[o]
    setup = bytearray(new[SETUP_AT:SETUP_AT + len(p.stub_extra)])
    k = at - SETUP_AT
    setup[k:k + len(FIGPAL)] = FIGPAL
    if bytes(code) != p.rom_code or bytes(setup) != p.stub_extra:
        raise ValueError('not this version\'s Terra Cresta sprite build (its hooks differ)')
    new[at:at + len(FIGPAL)] = figpal(cmap)
    out, changed = rc.splice(nex, {STUB_BANK: bytes(new)})
    return out, {'banks changed': changed}


def load_profile():
    return enginekit.load_profile(ENGINE)


class _View:
    """A 64K view the sites table reads (the converter's snapshot carries no machine field)."""
    machine = '128K'

    def __init__(self, flat):
        self.memory = bytes(hwaddr.SCREEN) + bytes(flat)


def flat_of(snap):
    return bytes(snap.banks[5]) + bytes(snap.banks[2]) + bytes(snap.banks[0])


def is_terra_cresta(snap):
    if getattr(snap, 'machine', None) is None and hasattr(snap, 'banks'):
        if getattr(snap, 'port7ffd', 0) & 7:
            return False
        snap = _View(flat_of(snap))
    return T.accepts(snap)


def page_data():
    """The state page at the start: no image built or in the sprite memory, no group owned, commit count 1."""
    d = bytearray(TABLES_END)
    d[V_SEQ] = 1
    d[OWNER:OWNER + 32] = b'\xff' * 32
    return bytes(d)


class Patch:
    name = 'Terra Cresta: plotter figures -> hardware sprites on their own pixels (alt ROM hooks, state page at slot 0)'

    def __init__(self, hooks=True, rom_code=None, outline=True, cmap=None):
        self.hooks = hooks
        self.prof = load_profile() if hooks else None
        self.rom_code = (rom_code or bytes.fromhex(self.prof['hooks']['rom'])) if hooks else b''
        self.syms = {k: int(v, 16) for k, v in self.prof['hooks']['syms'].items()} if hooks else {}
        self.stub_extra = bytes.fromhex(self.prof['hooks']['setup']) if hooks else b''
        self.setup_call = self.syms['setup'] if hooks else None
        self.outline, self.pal = outline, FIGPAL
        if hooks:
            o = self.syms['v_outl'] - ROM_ORG
            if self.rom_code[o:o + 2] != b'\xe6\xff':
                raise ValueError('the outline option byte is not where the profile says')
            if not outline:
                self.rom_code = self.rom_code[:o + 1] + b'\0' + self.rom_code[o + 2:]
            self.pal = figpal(load_colours() if cmap is None else cmap)
            o = self.syms['figpal'] - self.syms['setup']
            if self.stub_extra[o:o + len(FIGPAL)] != FIGPAL:
                raise ValueError('asm figpal differs from FIGPAL (the fixed colours)')
            self.stub_extra = self.stub_extra[:o] + self.pal + self.stub_extra[o + len(FIGPAL):]
        self.hook_page_data = page_data() if hooks else b''
        self.uses_printer_buffer = False
        self.keep_printer_buffer = True         # the game reads 125 bytes of 0x5B00-0x5BFF (survey)
        self.tail_addr = TAIL
        self.max_tail = 0x80                    # not-address: the tail place's size (survey: 128 bytes unused)
        if ROM_ORG + len(self.rom_code) > 0x3D00:
            raise ValueError('ROM hooks too long')
        self.altrom = (0x2000, 0x4000)          # not-address: size, mask or offset
        from skoolkit import ROM128
        rom = open(ROM128[1], 'rb').read()
        page = bytearray(rom[0x2000:0x4000])    # not-address: size, mask or offset
        page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(self.rom_code)] = self.rom_code
        self.page = bytes(page)
        self.altrom_low = (ALT_PAGE + 1, rom[:8192])
        self.slot1 = (ALT_PAGE, ROM_ORG + len(self.rom_code))
        self.sites = []
        self.extra_banks = {}

    def hook_sites(self, ram):
        s = self.syms
        j = lambda op, t: bytes([op]) + t.to_bytes(2, 'little')
        want = [(PLOT, j(0xC3, s['e_plot'])), (ORP, j(0xC3, s['e_orp'])), (BPLOT, j(0xC3, s['e_bplot'])),
                (SHOT, j(0xC3, s['e_shot'])), (SHOWN, j(0xCD, s['e_view'])), (COMMIT, j(0xCD, s['e_commit'])),
                (LIFE, j(0xCD, s['e_life'])), (READY, j(0xC3, s['e_ready'])), (OVER, j(0xC3, s['e_over']))]
        return [(a, bytes(ram[a - BANK_N:a - BANK_N + len(n)]), n) for a, n in want]

    def apply(self, snap):
        if snap.is128 and snap.port7ffd & 7:
            raise ValueError('Terra Cresta entry must have bank 0 paged at C000')
        ram = bytearray(flat_of(snap))
        bad = T.check(_View(ram))
        if bad:
            raise ValueError('not the Terra Cresta dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        if self.hooks:
            self.sites = self.hook_sites(ram)
            for a, old, new in self.sites:
                ram[a - BANK_N:a - BANK_N + len(new)] = new
            snap.banks[5] = bytes(ram[:BANK_N])
            snap.banks[2] = bytes(ram[BANK_N:2 * BANK_N])
            snap.banks[0] = bytes(ram[2 * BANK_N:])
        # both builds: the alt ROM image is Sinclair's ROM 1 (+ the hooks): the start JR at 0xFFFF reads its offset from
        # 0x0000, so a plain build with the alt ROM on and its pages left empty jumped into zeros (B2 look)
        self.extra_banks[ALT_BANK] = self.page + self.altrom_low[1]


class PlainPatch(Patch):
    name = 'Terra Cresta plain conversion'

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
    """The Next side that lasts from event to event: sprite attributes, pattern RAM, NextReg 7, the state page."""

    def __init__(self, patch):
        self.attrs = [[0] * 5 for _ in range(128)]
        self.pattern = bytearray(16384)         # not-address: size, mask or offset
        self.nr = {7: 0}
        self.state = bytearray(8192)
        self.state[:len(patch.hook_page_data)] = patch.hook_page_data
        self.pace = collections.Counter()
        self.images = {}                        # Next page -> its bytes (the images the hooks built)

    def copy(self):
        q = Ns.__new__(Ns)
        q.attrs = [list(a) for a in self.attrs]
        q.pattern, q.nr, q.state = bytearray(self.pattern), dict(self.nr), bytearray(self.state)
        q.pace = collections.Counter()
        q.images = {k: bytearray(v) for k, v in self.images.items()}
        return q


class _Nm(hooklib.NextModel):
    """NextModel plus MMU 0 and 2: NextReg 0x50 = STATE maps the state page over 0x0000-0x1FFF, 0xFF gives the alt ROM
    back; NextReg 0x52 maps a page of built images over 0x4000-0x5FFF, SLOT2 gives the screen back."""

    def __init__(self, sim, ns, alt, **kw):
        self.ns, self.alt, self.mapped, self.badmap, self.palw = ns, alt, False, 0, 0
        self.img, self.screen = None, None
        hooklib.NextModel.__init__(self, sim, **kw)

    def nextreg(self, reg, v):
        m = self.sim.memory
        if reg in (0x40, 0x41, 0x43, 0x44):
            self.palw += 1                      # the colours are set once at start-up (setup), never while playing
        if reg == 0x50:
            if v == STATE and not self.mapped:
                m[0:0x2000] = self.ns.state
                self.mapped = True
            elif v == 0xFF and self.mapped:
                self.ns.state[:] = m[0:0x2000]
                m[0:0x2000] = self.alt[:0x2000]
                self.mapped = False
            else:
                self.badmap += 1
        if reg == 0x52:
            lo, hi = hwaddr.SCREEN, hwaddr.SCREEN + 0x2000      # not-address: MMU slot 2
            if v == SLOT2 and self.img is not None:
                self.ns.images[self.img] = bytearray(m[lo:hi])
                m[lo:hi] = self.screen
                self.img = None
            elif CPAGE <= v < CPAGE + 11 and self.img is None:  # not-address: 172 images, 16 a page
                self.screen, self.img = bytes(m[lo:hi]), v
                m[lo:hi] = self.ns.images.get(v) or bytes(0x2000)
            else:
                self.badmap += 1
        hooklib.NextModel.nextreg(self, reg, v)


def flat64(M):
    """The 64K address space of the replay's paging memory (4 slots)."""
    return bytearray(b''.join(bytes(M.memory[i]) for i in range(4)))


def patched_mem(patch, mem, alt):
    p = bytearray(mem)
    p[0:hwaddr.SCREEN] = alt
    for a, old, new in patch.sites:
        p[a:a + len(new)] = new
    return p


def _run(sim, stop, limit=4000000):   # not-address: instruction budget
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while not stop(R):
        ops[mem[R[24]]]()
        n += 1
        if n > limit:
            return False
    return True


def return_point(kind, mem, R):
    """(PC, SP) where the original meets the patched build again: the plotter's caller, or a CALL site's routine."""
    sp0 = R[12]
    if kind == 'c':
        return SCROLL, (sp0 - 2) & 0xFFFF
    if kind == 'v':
        return ORLIST, (sp0 - 2) & 0xFFFF
    if kind == 's':
        return SHOT + 3, sp0
    if kind == 'l':
        return LIFE_SETUP, (sp0 - 2) & 0xFFFF
    if kind == 'y':
        return READY + 3, sp0
    if kind == 'g':
        return OVER_EXIT, sp0
    deep = 4 if kind == 'o' else 0             # the OR plotter pushed BC and HL before its CALL 0xA020
    a = (sp0 + deep) & 0xFFFF
    return mem[a] | mem[(a + 1) & 0xFFFF] << 8, (a + 2) & 0xFFFF


def hook_event(patch, kind, mem, R, ns, alt, Sim, speed=0):
    """Run the original and the patched game from one state to the return point. kind 'p' masked plot, 'o' OR plot,
    'b' ring-buffer plot, 's' shot, 'v' the view copied, 'c' the last figure drawn, 'l' new life, 'y' its ready screen, 'g' game over. -> (failures, original memory after, patched memory after, NextModel)."""
    from .simpool import machine
    f = []
    sp0 = R[12]
    ret, sp_ret = return_point(kind, mem, R)

    def stop(r):
        return r[24] == ret and r[12] == sp_ret
    o = bytearray(mem)
    so = machine(Sim, o, list(R), 'o', copy=True)
    if not _run(so, stop):
        return ['original did not return'], None, None, None
    oa = bytes(so.memory)
    t_orig = so.registers[25] - R[25]
    pb = patched_mem(patch, mem, alt)
    sp = machine(Sim, pb, list(R), 'p', copy=True)
    ns.nr[7] = speed
    nm = _Nm(sp, ns, alt, speed=speed, t_line=228, lines=311)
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
            if n > 4000000:                                    # not-address: instruction budget
                return ['patched did not return'], None, None, None
    except Exception as e:                                     # a model failure is a failure of the case
        return ['patched code raised %s' % str(e)[:80]], None, None, None
    ns.pace[kind] += nm.now() - t0
    ns.pace[kind + '#'] += 1
    ns.pace[kind + 'o'] += t_orig
    ro, rp = so.registers, sp.registers
    diff = [k for k in CMP if ro[k] != rp[k]]
    if diff:
        f.append(('registers differ', diff, [ro[k] for k in diff], [rp[k] for k in diff]))
    if nm.palw:
        f.append(('a palette write while playing (colours must be fixed)', nm.palw))
    if nm.mapped or nm.badmap or nm.img is not None:
        f.append(('state page left mapped or a stray MMU 0 write', nm.mapped, nm.badmap))
    if sp0 - low[0] > MAX_CLEARANCE:
        f.append(('hook stack too deep', sp0 - low[0]))
    if ns.nr[7] != speed:
        f.append(('speed not restored', ns.nr[7], speed))
    if nm.c.get('upload into a shown pattern!'):
        f.append(('upload into a shown pattern', nm.c['upload into a shown pattern!']))
    pa = bytes(sp.memory)
    md = [a for a in _diffs(oa, pa, hwaddr.SCREEN)
          if not 0 < (sp0 - a) & 0xFFFF <= MAX_CLEARANCE and a not in SITE_BYTES]
    if md:
        f.append(('memory differs', len(md), ['%04X' % a for a in md[:4]]))
    if ns.state[V_BAD]:
        f.append(('records or tiles dropped', ns.state[V_BAD]))
    return f, oa, pa, nm


SITE_BYTES = set()


def _diffs(x, y, lo, step=256):
    out = []
    for b in range(lo, 0x10000, step):
        e = min(b + step, 0x10000)
        if x[b:e] != y[b:e]:
            out += [a for a in range(b, e) if x[a] != y[a]]
    return out


# ---- the figures the original draws, from its own tables ------------------------------------------------------------

def _inpage(a, d):
    """a + d inside a's 256-byte page (the plotter steps with INC L / ADD A,n into L)."""
    return (a & 0xFF00) | ((a + d) & 0xFF)       # not-address: page mask


def plot_record(kind, mem, R):
    """At a plotter site: (kind, x, y, stream) of the figure the game draws there, or None. Kinds: 0 the ship (masked
    plotter), 1 bullets (OR plotter), 2 enemies (ring-buffer plotter), 3 shots (stream = the shot's byte pair)."""
    w = lambda a: mem[a] | mem[_inpage(a, 1)] << 8
    hl = R[6] << 8 | R[7]
    if kind == 'p':
        t = mem[hl]
        if t & 0x80:
            return None
        t &= 63
        x, y = mem[_inpage(hl, 1)], mem[_inpage(hl, 2)]
        sh = SHIFTS
        if t == 2:
            x, sh = (x - 4) & 0xFF, NARROW
        off = w(_inpage(TYPES, 2 * t))
        base = w(_inpage(sh, x & 6))
        return 0, x, y, (base + off) & 0xFFFF | (WIDE if t == 2 else 0)
    if kind == 'b':
        t = mem[hl]
        if t & 0x80:
            return None
        t &= 63
        x, y = mem[_inpage(hl, 1)], mem[_inpage(hl, 2)]
        if not 96 <= x < 240 or 184 <= y < 242:     # the game hides it (0xA0A5) or leaves it out (0xA054)
            return None
        return 2, x, y, (w(_inpage(SHIFTS, x & 6)) + w(_inpage(BTYPES, 2 * t))) & 0xFFFF
    if kind == 's':
        x, y = R[5], R[4]
        return 3, x, y, _inpage(SHOT_PATS, x & 7)
    y, x = R[4] & 0xFE, R[5]
    if y >= OR_YMAX or x < OR_XMIN:
        return None
    return 1, x, y, OR_STREAM + 8 * (x & 6)


def drawn_wrong(mem, oa, rec):
    """Screen bytes the original's masked plotter left other than figure_rows says (None: a line off the screen): the
    figure's shape is checked against the game's own drawing, not only against the hook's reading of the same tables."""
    kind, x, y, s = rec
    if y + 16 > 192:
        return None
    n = 0
    for j, row in enumerate(figure_rows(mem, kind, s)):
        ln = y + j
        a = hwaddr.SCREEN | (ln & 0xC0) << 5 | (ln & 7) << 8 | (ln & 0x38) << 2 | x >> 3
        want = {a + k: mem[a + k] & m | g for k, (m, g) in enumerate(row)}
        n += sum(1 for k in range(-1, 5) if oa[a + k] != want.get(a + k, mem[a + k]))
    return n


def is_late(kind, hl):
    """An enemy record the game draws after the view copy (records 0x9200, 0x9214): it shows with the next copy."""
    return kind == 'b' and (hl & 0xFF) < (LATE_END & 0xFF)


WIDE = 0x10000             # not-address: in a record's stream: ship type 2, the docked wings, 4 bytes wide (0xA36C)
VIEW = (14, 29, 22)        # not-address: the view's first and last character column, last row (the sprite clip window)


def _in_view(px, py):
    """The sprite clip window: the view only (its margins and the bottom row are black on black)."""
    return VIEW[0] * 8 <= px < (VIEW[1] + 1) * 8 and 0 <= py < (VIEW[2] + 1) * 8


def figure_rows(mem, kind, s):
    """The figure's 16 rows of 3 (the wide ship type: 4) (mask, graphic) byte pairs, as hook build leaves them in FIG."""
    if s & WIDE:
        s &= 0xFFFF
        return [[(mem[(s + 2 * p) & 0xFFFF], mem[(s + 2 * p + 1) & 0xFFFF])
                 for p in ((j >> 1) * 8 + (7 - k if j & 1 else k) for k in range(4))] for j in range(16)]
    rows = [[(255, 0)] * 3 for _ in range(16)]
    if kind in (0, 2):
        for j in range(16):
            i, odd = j >> 1, j & 1
            rows[j] = [(mem[(s + 2 * p) & 0xFFFF], mem[(s + 2 * p + 1) & 0xFFFF])
                       for p in (i * 6 + (3 + 2 - k if odd else k) for k in range(3))]
    elif kind == 1:
        for j in range(6):
            i = j >> 1
            if j & 1:
                g0, g1 = mem[(s + 4 * i + 3) & 0xFFFF], mem[(s + 4 * i + 2) & 0xFFFF]
            else:
                g0, g1 = mem[(s + 4 * i) & 0xFFFF], mem[(s + 4 * i + 1) & 0xFFFF]
            v = g0 << 8 | g1
            hull = 0
            if v:
                hi = v.bit_length() - 1
                lo = (v & -v).bit_length() - 1
                hull = ((1 << (hi + 1)) - 1) & ~((1 << lo) - 1)
            m = ~hull & 0xFFFF
            rows[j] = [(m >> 8, g0), (m & 255, g1), (255, 0)]
    else:
        e, d = mem[s], mem[_inpage(s, 1)]
        for j in range(3):
            rows[j] = [(~e & 255, e), (~d & 255, d), (255, 0)]
    return rows


W48 = (1 << 48) - 1


def figure_planes(rows, hdil=HDIL, diag=False, outline=True):
    """{(col, row): 1 line / 2 body / 3 outline} on the hook's 48 x 18 plane (figure row j at row j + 1, its pixel c at
    column 8 + c). Shape = graphic or inside the mask; outline = shape grown 1 pixel up, down, left and right (never
    diagonally), less the shape."""
    S, G = [0] * 18, [0] * 18
    for j, row in enumerate(rows):
        sv = gv = 0
        for mk, g in row:
            sv, gv = sv << 8 | ((g | ~mk) & 255), gv << 8 | g
        S[j + 1], G[j + 1] = sv << 40 - 8 * len(row), gv << 40 - 8 * len(row)
    H = list(S)
    for _ in range(hdil):
        H = [(h | h << 1 | h >> 1) & W48 for h in H]
    V = H if diag else S
    out = {}
    for r in range(18):
        up = V[r - 1] if r else 0
        dn = V[r + 1] if r < 17 else 0
        o = (H[r] | up | dn) & ~S[r] & W48
        for c in range(48):
            bit = 1 << (47 - c)
            if outline and o & bit:
                out[(c, r)] = 3
            elif G[r] & bit:
                out[(c, r)] = 1
            elif S[r] & bit:
                out[(c, r)] = 2
    return out


def figure_top(kind, y):
    """The figure's first screen line: an enemy at y 242-255 is entering at the top (y - 256)."""
    return y - 256 if kind == 2 and y >= 192 else y


def figure_pixels(mem, recs, pal=FIGPAL, outline=True):
    """{(x, line): RRRGGGBB} of the figures with their fixed kind colours, later records over earlier ones (the plot
    order)."""
    out = {}
    for kind, x, y, s in recs:
        top = figure_top(kind, y)
        for (c, r), v in figure_planes(figure_rows(mem, kind, s), outline=outline).items():
            px, py = (x & 0xF8) + c - 8, top + r - 1
            if _in_view(px, py):
                out[(px, py)] = pal[16 * kind + v]
    return out


def sprite_pixels(ns, pal=FIGPAL):
    """{(x, line): RRRGGGBB} the visible 4-bit sprites show on the 256 x 192 screen through the sprite palette (palette
    offset = attribute 2 bits 7-4), higher sprite numbers on top. An 8-bit sprite shows as colour -1 (never built)."""
    out = {}
    for a in ns.attrs:
        if not a[3] & 0x80:
            continue
        X, Y = a[0] | (a[2] & 1) << 8, a[1] | (a[4] & 1) << 8
        four = a[3] & 0x40 and a[4] & 0x80
        pn = (a[3] & 63) << 1 | (a[4] >> 6 & 1)
        off = a[2] >> 4
        for j in range(16):
            for i in range(16):
                px, py = X - 32 + i, Y - 32 + j
                if not four:
                    out[(px, py)] = -1
                    continue
                b = ns.pattern[(pn * 128 + j * 8 + (i >> 1)) & 0x3FFF]
                v = b >> 4 if not i & 1 else b & 15
                if v and _in_view(px, py):
                    out[(px, py)] = pal[(16 * off + v) & 255] if 16 * off + v < len(pal) else -2
    return out


def sprite_offsets(ns):
    """{palette offset} of the visible sprites."""
    return {a[2] >> 4 for a in ns.attrs if a[3] & 0x80}


def _pix_diff(want, got):
    keys = set(want) | set(got)
    return sum(1 for k in keys if want.get(k) != got.get(k)), len(keys)


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """Replay the original (C simulator); at every hook site run original and patched from the same state and compare
    registers (R left out, see CMP), memory and, at each commit, the sprite pixels and colours against the figures the
    original plotted since the last commit. -> (Counter, examples[, states]); failures end in '!'."""
    from . import rzx as RZ
    c = collections.Counter()
    ex = collections.defaultdict(list)
    alt = alt_of(patch)
    Sim = _rw()
    ns = Ns(patch)
    SITE_BYTES.clear()
    for a, old, new in patch.sites:
        SITE_BYTES.update(range(a, a + len(new)))
    states, recs = [], []
    vis_cells = collections.Counter()
    hits = collections.Counter()
    st = {'frame': 0}
    copied = []                             # (TV frame, T) of the last view copy
    making = [False]                       # between a life's setup and its ready screen
    car, shown_e = [], []                  # enemies drawn after the last copy; those shown with this one
    kind_cols = collections.defaultdict(set)

    def fail(k, info=()):
        c[k + '!'] += 1
        if len(ex[k]) < 5:
            ex[k].append((st['frame'],) + tuple(info))

    def on_pc(pc, sim):
        hits[pc] += 1
        if pc in INTERIORS:
            return
        rel = (st['frame'] - copied[0]) * SHOW_T + sim.registers[25] - copied[1] if copied else 0
        if pc == COPY:
            copied[:] = [st['frame'], sim.registers[25]]
            late.append(late[0])
            if late[0] > LATE_T:
                fail('late for the beam: the hooks add too much to one frame after its view copy', (int(late[0]),))
            late[0] = 0
            return
        if pc == TEXT_END:
            c['ready texts'] += 1
            if rel <= SHOW_T + LINE_T * TEXT_Y < rel + late[0]:
                fail('late for the beam: the ready text', (rel, int(late[0])))
            return
        R = list(sim.registers)
        mem = flat64(sim.memory)
        kind = KINDS[pc]
        if collect and c['collected ' + kind] < collect:
            c['collected ' + kind] += 1
            states.append((kind, R, bytes(mem), ns.copy(), list(car if kind == 'v' else shown_e) + list(recs)))
        elif collect and kind == 'v' and _images(ns) and c['collected other images'] < 2 and (
                not c['collected other images'] or any(k == 'v' and _images(n) - _images(ns) and _images(ns) - _images(n)
                                                       for k, _r, _m, n, _x in states)):
            c['collected other images'] += 1        # for the eviction case: another set of figures
            states.append((kind, R, bytes(mem), ns.copy(), list(car if kind == 'v' else shown_e) + list(recs)))
        r = None
        if kind in 'pobs':
            r = plot_record(kind, mem, R)
            if r:
                (car if is_late(kind, R[6] << 8 | R[7]) else recs).append(r)
                c['plots'] += 1
                c['plots %s' % FIGNAMES[r[0]]] += 1
        t_b, t_o = ns.pace[kind] - ns.pace[kind + 'o'], ns.pace[kind + 'o']
        fl, oa, pa, nm = hook_event(patch, kind, mem, R, ns, alt, Sim)
        if kind == 'p' and r and oa is not None:
            wrong = drawn_wrong(mem, oa, r)
            c['ship plots checked against the screen'] += wrong is not None
            if wrong:
                fl.append(("the figure read from the tables is not what the game drew", wrong))
        fr['T'] += ns.pace[kind] - ns.pace[kind + 'o'] - t_b
        if kind in 'posvc' or is_late(kind, R[6] << 8 | R[7]):      # after the view copy
            t_o = ns.pace[kind + 'o'] - t_o
            late[0] += ns.pace[kind] - ns.pace[kind + 'o'] - t_b
            if copied and (r and kind in 'pos' or kind == 'v' and car + recs):
                beam = SHOW_T + LINE_T * (max(0, r[2]) if r else 0)
                c['shown before the beam'] += 1
                if (rel + t_o if r else 0) <= beam < rel + t_o + late[0]:
                    c['later than the beam: %s' % FIGNAMES[r[0] if r else 2]] += 1
                    if kind == 'v':
                        fl.append(('late for the beam: the enemies', rel, int(late[0])))
        if kind == 'v':
            shown_e[:] = car + recs
            del car[:], recs[:]
        if kind in 'lyg':
            del copied[:]
            making[:] = [kind != 'y']
        if making[0] and any(a[3] & 0x80 for a in ns.attrs):
            fl.append('a figure on show before its screen is made')
        fr[kind] += 1
        if oa is not None:
            A = hwaddr.ATTR
            c['visible colour cells the original plot wrote'] += sum(1 for k in range(hwaddr.ATTR_SIZE) if oa[A + k] != mem[A + k]) if kind in 'pobs' else 0
            sq = sum(1 for k in range(hwaddr.ATTR_SIZE) if pa[A + k] != oa[A + k])
            c['visible colour cells a converted hook wrote (figure colour)'] += sq
            if sq:
                fl.append(('an attribute square on or behind an item', sq))
        if kind in 'cylg':
            c['commits' if kind == 'c' else 'shows outside the play loop'] += 1
            shown = shown_e + recs if kind == 'c' else list(recs) if kind == 'y' else []
            if not fl:
                want, got = figure_pixels(oa, shown, patch.pal, patch.outline), sprite_pixels(ns, patch.pal)
                bad, n = _pix_diff(want, got)
                cbad = sum(1 for k in want if k in got and want[k] != got[k])
                c['sprite pixels compared'] += n
                c['most sprites'] = max(c['most sprites'], sum(1 for a in ns.attrs if a[3] & 0x80))
                if cbad:
                    fl.append(("a figure's colour is not its kind's fixed colour (it changes between moments)", cbad, n))
                if bad - cbad:
                    fl.append(('sprite pixels differ from the figures (shape, outline or place)', bad - cbad, n))
                if not sprite_offsets(ns) <= {r[0] for r in shown}:
                    fl.append(('a sprite with a palette offset no shown figure kind has', sorted(sprite_offsets(ns))))
                owner = {}
                for r in shown:
                    px = figure_pixels(oa, [r], patch.pal, patch.outline)
                    owner.update(dict.fromkeys(px, r[0]))
                    vis_cells.update(set(((L >> 3) * 32 + (X >> 3)) for X, L in px))
                for k, kd in owner.items():
                    if k in got:
                        kind_cols[kd].add(got[k])     # the colours the shown sprites give each kind, every moment
            fr['bytes'] += 128 * sum(1 for a in ns.attrs if a[3] & 0x80)
            del recs[:], shown_e[:], car[:]
        for k in fl:
            fail('%s: %s' % (kind, k[0] if isinstance(k, tuple) else k), k[1:] if isinstance(k, tuple) else ())

    fr = collections.Counter()
    late = [0]                              # T the hooks added since the last commit, then every commit's sum
    pace = collections.defaultdict(list)

    def frame_end(sim):
        st['frame'] += 1
        for k in ('T', 'p', 'o', 'b', 's', 'v', 'c', 'bytes'):
            pace[k].append(fr[k])
        fr.clear()
    fc, err = RZ.trace(rzx_path, PCS | {COPY, TEXT_END}, on_pc, stop=stop, on_frame_end=frame_end)
    if err:
        c['replay stopped: %s!' % err] += 1
    for a, b in INTERIORS.items():
        if hits[a] > hits[b] + 1:
            c['jump into a patched instruction (%X)!' % a] += 1
    c['frames'] = fc
    n = sum(v for k, v in c.items() if k.startswith('later than the beam: '))
    if n > LATE_SHARE * c['shown before the beam']:
        c['late for the beam: %d of %d figures!' % (n, c['shown before the beam'])] += 1
    c['visible colour cells checked'] = sum(vis_cells.values())
    c['hooks never run'] = sum(1 for a in SITES_HOOK if not hits[a] and a != OVER)   # the game's end: a unit case
    for k, cols in kind_cols.items():
        c['colours of %s' % FIGNAMES[k]] = ' '.join('%02X' % v for v in sorted(cols))
        if not cols <= set(patch.pal[16 * k + 1:16 * k + 4]):
            c["a figure kind's colour changes between moments (%s)!" % FIGNAMES[k]] += 1
    for k in 'pobsvc':
        if ns.pace[k + '#']:
            c['hook T/call %s' % k] = int(ns.pace[k] / ns.pace[k + '#'])
            c['extra T/call %s' % k] = int((ns.pace[k] - ns.pace[k + 'o']) / ns.pace[k + '#'])
            c['calls a frame worst %s' % k] = max(pace[k])
    if pace['T']:
        n = len(pace['T'])
        c['extra T a frame mean'] = int(sum(pace['T']) / n)
        c['extra T a frame worst'] = max(pace['T'])
        c['pattern bytes a frame mean'] = int(sum(pace['bytes']) / n)
        c['pattern bytes a frame worst'] = max(pace['bytes'])
    c['extra T after the view copy, worst game frame'] = int(max(late[1:] or [0]))
    c['hook T total'] = int(sum(v for k, v in ns.pace.items() if not k.endswith('#') and not k.endswith('o')))
    if progress:
        progress(fc, c)
    return (c, dict(ex), states) if collect else (c, dict(ex))


# ---- unit cases and broken builds ------------------------------------------------------------------------------------------

def _images(ns):
    """The image numbers of the enemy records the next view copy shows."""
    st = ns.state
    return {st[a + 6 * i + 5] for a, n in ((REC, st[V_N]), (CAR, st[V_NC])) for i in range(n)}


def evict_case(patch, states, alt, Sim):
    """Made up: figures A shown, then figures B with A's groups the oldest (B's images take one of A's groups), then A
    again: the sprites are A's each time. -> failures, or None when the replay gave no two states with other images."""
    cs = [s for s in states if s[0] == 'v' and _images(s[3])]
    ab = next(((a, b) for a in cs for b in cs if _images(a[3]) - _images(b[3]) and _images(b[3]) - _images(a[3])), None)
    if ab is None:
        return None
    a, b = ab
    prev, bad = None, []
    for step, (_k, R, mem, ns0, recs) in enumerate((a, b, a)):
        ns = ns0.copy()
        if prev is not None:
            ns.state[META:TABLES_END], ns.images, ns.pattern = prev.state[META:TABLES_END], prev.images, prev.pattern
            ns.state[USED:USED + 32] = bytes([(ns.state[V_SEQ] - 9) & 0xFF]) * 32
            ns.state[V_OLD] = 0                     # no sprite on show: every group may go
            for t in ns.attrs:
                t[3] = 0
        if step == 1:                               # B's images out of the sprite memory; A's group first in turn
            gone = min(_images(a[3]) - _images(b[3]))
            for i in _images(b[3]):
                g = ns.state[GRPOF + i]
                if g:
                    ns.state[GRPOF + i], ns.state[OWNER + g - 1] = 0, 0xFF
            ns.state[V_RR] = ns.state[GRPOF + gone] - 1
        ns.state[V_NEW] = 0
        fl, oa, _pa, _nm = hook_event(patch, 'v', bytearray(mem), R, ns, alt, Sim)
        Rc = list(R)
        Rc[24] = COMMIT
        fl = fl + hook_event(patch, 'c', bytearray(mem), Rc, ns, alt, Sim)[0]
        bad += ['eviction step %d: %s' % (step, k[0] if isinstance(k, tuple) else k) for k in fl]
        if not fl and _pix_diff(figure_pixels(oa, recs, patch.pal, patch.outline), sprite_pixels(ns, patch.pal))[0]:
            bad.append('eviction step %d: sprite pixels differ from the figures' % step)
        prev = ns
    return bad


def _forget_ships(ns):
    """The ship's images, all types, as if never built."""
    for i in range(IMG_HIT + 4):
        ns.state[META + 4 * i] = 0
        g = ns.state[GRPOF + i]
        if g:
            ns.state[GRPOF + i], ns.state[OWNER + g - 1] = 0, 0xFF


def hit_ship_case(patch, states, alt, Sim):
    """Made up: the flying ship shown, the ship hit (the game changes type 0's graphic, 0x9553), then the next life's
    flying ship at the same place: the sprites are the graphic of the moment each time, also when no image was built before
    the first life. -> failures, or None when the replay gave no flying ship."""
    st = next((s for s in states if s[0] == 'p' and s[2][s[1][6] << 8 | s[1][7]] == 0), None)
    if st is None:
        return None
    _k, R, mem, ns0, _r = st
    bad = []
    for order in ((SHIP_GFX, SHIP_HIT_GFX, SHIP_GFX), (SHIP_HIT_GFX, SHIP_GFX)):
        ns = ns0.copy()
        ns.state[V_N] = ns.state[V_NC] = ns.state[V_NEW] = ns.state[V_HOLD] = 0
        ns.state[V_OLD] = 64                        # not-address: hide every sprite on show but the ship's
        _forget_ships(ns)
        for gfx in order:
            m = bytearray(mem)
            m[TYPES], m[TYPES + 1] = gfx & 0xFF, gfx >> 8
            rec = plot_record('p', m, R)
            Rc = list(R)
            Rc[24] = COMMIT
            fl = hook_event(patch, 'p', m, R, ns, alt, Sim)[0] + hook_event(patch, 'c', m, Rc, ns, alt, Sim)[0]
            bad += ['ship graphic %04X: %s' % (gfx, k[0] if isinstance(k, tuple) else k) for k in fl]
            if not fl and _pix_diff(figure_pixels(m, [rec], patch.pal, patch.outline), sprite_pixels(ns, patch.pal))[0]:
                bad.append("the ship's sprite is not the graphic of the moment (flying or hit)")
    return bad


def ship_types_case(patch, states, alt, Sim):
    """Made up: the ship's record as each of its graphic types (0-4: the ship and what docks to it) at the four pre-shifts:
    the shape against the game's own drawing on the screen, the sprites against the shape. A quick run meets type 0 only.
    -> (cases, failures)."""
    st = next((s for s in states if s[0] == 'p' and s[2][s[1][6] << 8 | s[1][7]] == 0), None)
    if st is None:
        return 0, ['no ship for the ship type cases']
    _k, R, mem, ns0, _r = st
    bad, n, hl = [], 0, R[6] << 8 | R[7]
    ns = ns0.copy()
    ns.state[V_N] = ns.state[V_NC] = ns.state[V_NEW] = ns.state[V_HOLD] = 0
    ns.state[V_OLD] = 64                            # not-address: hide every sprite on show but the case's
    _forget_ships(ns)
    for t in range(5):
        for dx in (0, 2, 4, 6):
            m = bytearray(mem)
            m[hl], m[_inpage(hl, 1)] = t, (mem[_inpage(hl, 1)] & 0xF8) + dx
            rec = plot_record('p', m, R)
            Rc = list(R)
            Rc[24] = COMMIT
            fl, oa, _p, _n = hook_event(patch, 'p', m, R, ns, alt, Sim)
            fl = fl + hook_event(patch, 'c', m, Rc, ns, alt, Sim)[0]
            n += 1
            bad += ['ship type %d: %s' % (t, k[0] if isinstance(k, tuple) else k) for k in fl]
            if oa is not None and drawn_wrong(m, oa, rec) != 0:
                bad.append('ship type %d: the figure read from the tables is not what the game drew' % t)
            if not fl and _pix_diff(figure_pixels(m, [rec], patch.pal, patch.outline), sprite_pixels(ns, patch.pal))[0]:
                bad.append('ship type %d: sprite pixels differ from the figure' % t)
    return n, bad


def unit_tests(patch, states, neg=None):
    """Every collected state again at the four speeds (speed given back, registers, memory, pixels at commits)."""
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
            if kind == 'c' and not fl and _pix_diff(figure_pixels(oa, recs, patch.pal, patch.outline), sprite_pixels(ns, patch.pal))[0]:
                fl.append('sprite pixels differ from the figures')
            for k in fl:
                c['%s at speed %d: %s!' % (kind, speed, k[0] if isinstance(k, tuple) else k)] += 1
    for kind, R, mem, ns0, recs in [s for s in states if s[0] == 'c' and s[4]][:1]:     # made up: a life lost and the
        for k2, pc in (('l', LIFE), ('g', OVER)):                                       # game over, figures on show
            for first in (False, True):
                ns, R2 = ns0.copy(), list(R)
                if first:                                                               # the figures committed before it
                    hook_event(patch, 'c', bytearray(mem), R, ns, alt, Sim)
                R2[24] = pc
                fl, _o, _p, _n = hook_event(patch, k2, bytearray(mem), R2, ns, alt, Sim)
                c['cases off the play loop'] += 1
                if any(a[3] & 0x80 for a in ns.attrs) or ns.state[V_N] or ns.state[V_NC]:
                    fl.append('a sprite or a record left')
                for k in fl:
                    c['%s: %s!' % (k2, k[0] if isinstance(k, tuple) else k)] += 1
    hs = hit_ship_case(patch, states, alt, Sim)
    c['hit ship cases'] = int(hs is not None)
    for k in ['no flying ship for the hit ship case'] if hs is None else hs:
        c[k + '!'] += 1
    c['ship type cases'], ty = ship_types_case(patch, states, alt, Sim)
    for k in ty:
        c[k + '!'] += 1
    ev = evict_case(patch, states, alt, Sim)
    c['eviction cases'] = int(ev is not None)
    for k in ['no two states with other images for the eviction case'] if ev is None else ev:
        c[k + '!'] += 1
    return c


NEGATIVES = ('sprites never shown', 'mask hole filled', 'speed left at 28 MHz', 'colour changes between moments',
             'attribute square left on an item', 'shots left on the attribute squares', 'diagonal outline pixel',
             '2-px outline', 'evicted image still marked in its group',
             'sprites left on show when a life ends', 'images built while playing (the text late for the beam)',
             "the hit ship's image shown for the flying ship", 'the docked wings read 3 bytes wide')


def _rom_with(patch, old, new, count=1):
    code = patch.rom_code
    if code.count(old) != count:
        raise ValueError('negative control: %s found %d times, expected %d' % (old.hex(), code.count(old), count))
    return code.replace(old, new)


def _rom_at(patch, sym, old, new):
    """The hook code with the instruction at sym changed (its bytes checked first)."""
    o = patch.syms[sym] - ROM_ORG
    code = bytearray(patch.rom_code)
    if bytes(code[o:o + len(old)]) != old:
        raise ValueError('negative control: %s holds %s, expected %s' % (sym, code[o:o + len(old)].hex(), old.hex()))
    code[o:o + len(new)] = new
    return bytes(code)


def negative_patches(patch):
    out = []
    for n in NEGATIVES:
        if n == 'sprites never shown':
            code = _rom_with(patch, b'\xF6\xC0', b'\xF6\x40')
        elif n == 'mask hole filled':                   # shape = graphic or mask: the game's own holes go solid
            code = _rom_with(patch, b'\x7E\x2F\x2C\xB6\x12', b'\x7E\x00\x2C\xB6\x12', 4)
        elif n == 'speed left at 28 MHz':
            code = _rom_with(patch, b'\xED\x92\x07', b'\x00\x00\x00', patch.rom_code.count(b'\xED\x92\x07'))
        elif n == 'colour changes between moments':     # the palette offset flips every commit
            code = _rom_at(patch, 'colmix', b'\xE6\x00', b'\xE6\x01')
        elif n == 'attribute square left on an item':   # the figure's cell takes a colour
            code = _rom_at(patch, 'negattr', b'\x3E\x00', b'\x3E\x01')
        elif n == 'shots left on the attribute squares':   # the shots are not recorded: they stay ULA pixels only
            code = _rom_at(patch, 'shot_rec', b'\xCD', b'\x00\x00\x00')
        elif n == 'diagonal outline pixel':             # rows above and below from the widened shape
            code = _rom_at(patch, 'vs_pg', b'\x16\x02', b'\x16\x03')
        elif n == 'evicted image still marked in its group':
            code = _rom_at(patch, 'evict', b'\x36\x00', b'\x00\x00')
        elif n == 'sprites left on show when a life ends':
            code = _rom_at(patch, 'sprites_off', b'\xAF', b'\xC9')
        elif n.startswith('images built while'):        # no image before the first life, as beta 1.1: built at first use
            code = _rom_at(patch, 'pre_c', b'\xCD', b'\x00\x00\x00')
        elif n.startswith('the hit ship'):              # one image number for both graphics of ship type 0, as beta 1.1
            code = _rom_with(patch, b'\xC6\x1C\x32\x1B\x00', b'\xC6\x00\x32\x1B\x00')
        elif n.startswith('the docked wings'):          # ship type 2 as the other types, as beta 1.1
            code = _rom_at(patch, 'iswide', b'\xDD\x7E\x00', b'\xAF\xC9\x00')
        else:                                           # 2 pixels left and right
            code = _rom_at(patch, 'hd_n', b'\x06\x01', b'\x06\x02')
        out.append((n, Patch(rom_code=code)))
    return out


def _applied(p, z80):
    from . import z80tonex as zt
    p.apply(zt.Z80Snapshot(z80))
    return p


def boot_check(nex, z80, patch=None):
    """Boot the .nex through the stub and tail, with and without NEXLOAD: every register and every RAM byte 0x4000-0xFFFF is the
    snapshot's own (patched sites included) except the start-up tail's bytes."""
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
        ram = s.banks[5] + s.banks[2] + s.banks[0]
        diffs = [a for a in range(hwaddr.SCREEN, 0x10000) if mem[a] != ram[a - hwaddr.SCREEN] and not TAIL <= a < TAIL + patch.max_tail]
        if diffs:
            bad.append((nexload, 'RAM at the game start differs', len(diffs), ['%04X' % a for a in diffs[:6]]))
    return bad


VIS_METHOD = ('attribute bytes each plot and commit event writes, original and hook build, at every event of the replay; '
              'cells checked = the screen cells each committed figure\'s pixels show in')
VIS_ZERO = ('the plotters 0xA2FE, 0x9FC5, 0xA07C and the shot plotter 0xA788 write pixels only and no figure routine writes '
            'an attribute: the cells keep the view section colours (0x9BD4); every item is a sprite in its kind\'s fixed '
            'colour, so no cell ever holds a figure colour')


def auto(a, z80, name, out, say):
    from . import z80tonex as zt
    say('Game      : %s' % name)
    say('Engine    : %s (ship, bullets, enemies and shots -> 4-bit sprites in fixed kind colours with a 1-pixel outline; scenery, HUD and side bar stay on the ULA)' % ENGINE)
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
    off = os.path.join(out, name + '_nooutline.nex')
    zt.convert(z80, off, TAIL, True, quiet=True, patch=Patch(outline=False))
    b0, b1 = open(spr, 'rb').read(), open(off, 'rb').read()
    ndiff = sum(1 for x, y in zip(b0, b1) if x != y) if len(b0) == len(b1) else -1
    say('Toggle    : "%s" %s  %s  %s' % (figoutline.MENU, os.path.basename(off), md5(off),
                                         'the base with 1 byte changed (the option byte)' if ndiff == 1 else
                                         'NOT one byte from the base (%d)' % ndiff))
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        json.dump(dict(default=os.path.basename(spr), plain=os.path.basename(plain), colours={},
                       toggles=figoutline.toggle(os.path.basename(off)), other=[]), f, indent=1)
    ok = not bad and not bad2 and ndiff == 1
    outcomes = {}
    quick = getattr(a, 'quick', None)
    for r in list(a.rzx or []):
        cc, ex, states = verify(patch, r, stop=quick, collect=3)
        fails = {k: v for k, v in cc.items() if k.endswith('!')}
        ok = ok and not fails and cc['commits'] > 0
        say('Verify    : %s  %d frames; plots %d, commits %d; %d sprite pixels compared; most sprites %d; hook T total %d -> %s' % (
            os.path.basename(r), cc['frames'], cc['plots'], cc['commits'], cc['sprite pixels compared'], cc['most sprites'],
            cc['hook T total'], 'IDENTICAL' if not fails and cc['commits'] else 'FAILED %s' % (fails or 'no commit reached')))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:200]))
        say('            hook T per call: %s; extra over the original: %s; worst calls a frame: %s' % (
            {k[-1]: v for k, v in cc.items() if k.startswith('hook T/call')},
            {k[-1]: v for k, v in cc.items() if k.startswith('extra T/call')},
            {k[-1]: v for k, v in cc.items() if k.startswith('calls a frame worst')}))
        say('            extra T a frame: mean %d, worst %d (of %d T a 128K frame); pattern bytes a frame: mean %d, worst %d' % (
            cc['extra T a frame mean'], cc['extra T a frame worst'], 70908, cc['pattern bytes a frame mean'],
            cc['pattern bytes a frame worst']))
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
        co, _ = verify(_applied(Patch(outline=False), z80), r, stop=min(quick or 1500, 1500))
        cf = {k: v for k, v in co.items() if k.endswith('!')}
        ok = ok and not cf and co['commits'] > 0
        say('No outline: %d frames, %d commits, %d sprite pixels -> %s' % (
            co['frames'], co['commits'], co['sprite pixels compared'], 'IDENTICAL' if not cf else 'FAILED %s' % cf))
        for n, p in negative_patches(patch):
            _applied(p, z80)
            nc, _ = verify(p, r, stop=min(quick or 2000, 2000))
            k = sum(v for kk, v in nc.items() if kk.endswith('!'))
            k += sum(v for kk, v in unit_tests(p, states).items() if kk.endswith('!'))
            got = bool(k) if nc['commits'] or nc['plots'] else None
            outcomes[n] = True if outcomes.get(n) or got else got if outcomes.get(n) is None else outcomes[n]
            say('Negative  : %s: %d failures -> %s' % (n, k, 'caught' if k else 'MISSED' if outcomes[n] is not None else 'never reached'))
    if a.rzx:
        runchecks.negatives(runchecks.RUN, outcomes)
    else:
        say('Verify    : no recording: build only (a rebuild; the verify recipe replays the recording)')
    ok = ok and all(outcomes.values())
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
