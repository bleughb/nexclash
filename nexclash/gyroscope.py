"""Gyroscope (Melbourne House, 1985, 128K) - engine 'gyroscope': the gyroscope, the tops, the balls and the sparks as hardware
sprites. Facts and design: games/gyroscope.md; hooks: asm/gyroscope_hooks.asm; the game's places: docs/sites/gyroscope.json
(no address stands here).

The game saves the scenery under each figure, plots the figure (mask and ink) and puts the scenery back in the next pass. The
build empties the graphics of frames 0-22 (ink 0, mask 255): save, plot and restore keep their time and leave plain scenery.
Three sprites show the figures: each plot's frame and place are kept and go up behind the next pass's HALT. The 23 pictures are
made here from the game's graphics: the ink black, the body its mask clears in one fixed colour a figure type.

verify() replays the recording twice: the original, then the game with its graphics emptied (no instruction is added, so the
recording's input fits both). At every pass, every scrolled row and behind every box the two games' memory is the same but for
the screen, the graphics, the plotter's own variables and its save buffers, and the build's picture (its own screen with the
sprites over it) is the original's screen, pixel by pixel. At every hook site the patched code runs beside the original's from the
same state, on a model of the Next that knows the video line: no sprite may change while the beam is on it.
"""
import collections
import copy
import hashlib
import json
import os
import zlib

from . import enginekit, figoutline, hooklib, hwaddr, runchecks, scenerypaint, sitetable

ENGINE = RECORD_NAME = 'gyroscope'
T = sitetable.load(ENGINE)
S = T.site
RAM, SCREEN = hwaddr.BANK_SIZE, hwaddr.SCREEN
AREA, TAIL = S('local.hook.area'), S('start.tail')
AREA_END = TAIL + 0x80          # not-address: the tail's room: the game's stack comes down to 26 bytes above
HOOKS, HPAGE = 0xA000, 21       # not-address: the hook page: where it runs, its number (the upper half of the stub's bank)
SLOT5, GPAGE = 0x55, 5          # not-address: that MMU slot's register and the game's own page in it
SETUP_ORG = 0xD000              # not-address: the loader stub's setup origin
STUB = 10                       # not-address: z80tonex.STUB_BANK, which the game never pages in
GFX, NFR = S('gfx.table'), 23   # frames 0-22 are figures; frame 23, the burst, stays on the ULA
SPAN = (GFX, GFX + 64 * NFR)
EMPTY = (bytes(32) + b'\xFF' * 32) * NFR
PLOT, RECS = S('plotter.entry'), S('figure.table')
WAIT, TOP = S('frame.wait'), S('local.pass.top')           # the HALT of a pass, and behind it (a replay steps a HALT many times)
PLAYER, OTHERS = S('local.pass.player'), S('local.pass.others')
FALL, BURST, SCROLL = S('local.fall.draw'), S('local.burst.draw'), S('local.scroll.step')
LEVEL, CLEAR, WIPE, TITLE = S('local.level.scroll'), S('local.others.clear'), S('local.bonus.wipe'), S('local.title.copy')
TEXTS = tuple(S('local.text.' + n) for n in ('bonus', 'over', 'won'))
SITES = {WAIT: ('e_show', 'show'), PLAYER: ('e_player', 'player'), OTHERS: ('e_other', 'other'), FALL: ('e_fall', 'fall'),
         BURST: ('e_burst', 'burst'), SCROLL: ('e_scroll', 'scroll'), LEVEL: ('e_level', 'level'), CLEAR: ('e_clear', 'clear'),
         WIPE: ('hide_sprites', 'wipe'), TITLE: ('e_title', 'title')}
SITES.update({a: ('e_text', 'text') for a in TEXTS})
INTERIORS = tuple(a + k for a in SITES for k in (1, 2))
ENDS = {LEVEL: S('local.scroll.entry'), CLEAR: S('local.others.erase'), WIPE: S('local.rom.clear'), PLAYER: PLOT, OTHERS: PLOT}
LOOKS = {S('local.scroll.look'): 'scroll', S('local.bonus.wait'): 'box', S('local.over.wait'): 'box', S('local.won.wait'): 'box'}
COLOURS_AT = S('local.title.literal') + 0x18      # not-address: the unpacker's other end, behind a run (POP AF)
VARS, BUFFERS = S('local.plot.vars'), S('local.save.buffers')
YTOP, YEND = 16, 191            # not-address: the view: rows 2-23
LINES, T_LINE, INT_LINE = 311, 228, 248         # not-address: 128K timing: lines a frame, T a line, the interrupt's line
PLOT_T = (9843, 12307, 14067, 15827, 17587, 19347, 21107, 22867)      # not-address: the plotter's time by the picture's shift
FALL_T = 6390                   # not-address: what the falling player's hook takes of it by itself
LINE, BODY, RING = 1, 2, 3      # the pattern values

FIGURES = ['GYROSCOPE', 'TOP', 'BALL', 'SPARKS']
KINDS = [0] * 6 + [1] * 4 + [2] * 6 + [3] * 4 + [0] * 3        # a frame's figure type
# The sprite colours (RRRGGGBB), one fixed colour a figure type: change them here. Dark white for the player; the others are
# colours the game's own scenery shows.
WHITE, BLACK, MAGENTA, CYAN, RED = 0xB6, 0x00, 0xE3, 0x1F, 0xE0
INKS = dict(zip(FIGURES, [WHITE, MAGENTA, CYAN, RED]))
PAINTS = [0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0xE0, 0x1C, 0x1F, 0xFC, 0xFF]   # entries 4-15 of every figure, for paint
VISIBLE_METHOD = ('at every pass of the replay, the colour cells under every figure: a cell holds a figure colour when the build\'s '
                  'own screen there is not the scenery the game itself saved under the figure; the composed picture (screen and '
                  'sprites) is compared with the original\'s screen')


def load_profile():
    return enginekit.load_profile(ENGINE)


def flat_of(snap):
    return bytes(snap.banks[5]) + bytes(snap.banks[2]) + bytes(snap.banks[0])


class _View:
    """A 64K view the sites table reads (the converter's snapshot carries no machine field)."""
    machine = '128K'

    def __init__(self, flat):
        self.memory = bytes(SCREEN) + bytes(flat)
        self.banks = [None] * 8
        for i, b in enumerate((5, 2, 0)):
            self.banks[b] = bytes(flat[i * RAM:(i + 1) * RAM])


def is_gyroscope(snap):
    try:
        if getattr(snap, 'machine', None) is None and hasattr(snap, 'banks'):
            snap = _View(flat_of(snap))
        return T.accepts(snap)
    except Exception:           # noqa: BLE001 - any other snapshot kind is not this game
        return False


# ---- the pictures ---------------------------------------------------------------------------------------------------

class Art:
    """Every frame's pattern values {(x, y): LINE | BODY | RING}, (0, 0) the game's own place, and how many rows higher the
    picture stands in its 16 x 16 pattern (a ball's outline ends one row below its box)."""

    def __init__(self, get, outline=True):
        self.val, self.up, self.lost = [], [], 0
        for f in range(NFR):
            a = GFX + 64 * f
            bit = lambda o: {(x, y) for y in range(16) for x in range(16) if get(a + o + 2 * y + x // 8) >> (7 - x % 8) & 1}
            ink, clear = bit(0), {(x, y) for x in range(16) for y in range(16)} - bit(32)
            v = {q: BODY for q in clear}
            v.update({q: LINE for q in ink})
            up = 0
            if outline:                         # the graphics' own lines close the body nearly everywhere: the few gaps only
                ring = {q for q in figoutline.outline(clear - ink) if q not in v}
                up = int(max(y for x, y in ring | set(v)) == 16 and min(y for x, y in v) > 0)
                fits = {(x, y) for x, y in ring if 0 <= x < 16 and 0 <= y - up < 16}
                self.lost += len(ring) - len(fits)
                v.update({q: RING for q in fits})
            self.val.append(v)
            self.up.append(up)


def key(f, row, byte):
    return '%s:%d:%d,%d' % (FIGURES[KINDS[f]], f, row, byte)


def check(vals):
    """The check byte of a colour map entry: the made values of its 8 pixels, folded."""
    n = 0
    for v in vals:
        n = (n * 5 + v) & 255
    return n


def pattern(f, v, up, cmap=None):
    """Pattern values -> 128 bytes, 4-bit. cmap: a colour map (docs/COLOURS.md): key NAME:frame:line,byte of the 16 x 16
    pattern, 8 values (0: as made), 4th item: a mask of pixels painted see-through."""
    g = [[v.get((x, y + up), 0) for x in range(16)] for y in range(16)]
    for y in range(16) if cmap else ():
        for b in (0, 1):
            e = cmap.get(key(f, y, b))
            if not e or e[0] != check(g[y][8 * b:8 * b + 8]):
                continue
            for k in range(8):
                n = int(e[2][k], 16) if isinstance(e[2], str) else e[2][k]
                if len(e) > 3 and e[3] >> (7 - k) & 1:
                    g[y][8 * b + k] = 0
                elif n:
                    g[y][8 * b + k] = n
    return bytes(r[i] << 4 | r[i + 1] for r in g for i in range(0, 16, 2))


def palette(inks=None):
    """The 4 x 16 sprite palette entries: a figure type's black lines, its body, the black outline, the paint colours."""
    out = bytearray()
    for name in FIGURES:
        out += bytes([0, BLACK, (inks or INKS)[name], BLACK]) + bytes(PAINTS)
    return bytes(out)


# ---- the build ------------------------------------------------------------------------------------------------------

class Patch:
    name = 'Gyroscope: gyroscope, tops, balls and sparks -> hardware sprites (hook page at slot 5)'

    def __init__(self, prof=None, outline=True, cmap=None, inks=None):
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.area = bytes.fromhex(h['area'])
        self.page = bytearray(bytes.fromhex(h['page']))
        setup = bytearray(bytes.fromhex(h['setup']))
        o = self.syms['colours'] - SETUP_ORG
        self.palette = palette(inks)
        setup[o:o + len(self.palette)] = self.palette
        self.stub_extra, self.setup_call = bytes(setup), SETUP_ORG
        self.uses_printer_buffer = False
        self.keep_printer_buffer = True         # the game reads bytes there
        self.tail_addr, self.max_tail = TAIL, AREA_END - TAIL
        self.outline, self.cmap = outline, cmap
        self.sites, self.extra_banks, self.empty = [], {}, True

    def at(self, sym):
        return self.syms[sym] - HOOKS

    def set_art(self, get):
        self.art = Art(get, self.outline)
        self.pats = b''.join(pattern(f, self.art.val[f], self.art.up[f], self.cmap) for f in range(NFR))
        i, j = self.at('tab'), self.at('pats')
        self.page[i:i + NFR] = bytes(KINDS[f] << 4 | self.art.up[f] for f in range(NFR))
        self.page[j:j + len(self.pats)] = self.pats
        i = self.at('plot_t')
        self.page[i:i + 16] = b''.join(((n - FALL_T) // 26).to_bytes(2, 'little') for n in PLOT_T)      # not-address: T a round
        self.raw = bytes(get(a) for a in range(*SPAN))

    @property
    def hook_page_data(self):
        return bytes(self.page) + self.raw      # the game's own graphics behind the hooks: paint reads them there

    def new_sites(self):
        call = lambda op, sym: bytes([op]) + self.syms[sym].to_bytes(2, 'little')
        out = [(AREA, self.area)] + [(a, call(0xCC if a == CLEAR else 0xCD, sym)) for a, (sym, _) in SITES.items()]
        return out + ([(SPAN[0], EMPTY)] if self.empty else [])

    def apply(self, snap):
        if not snap.is128 or snap.port7ffd & 7:
            raise ValueError('Gyroscope patch expects the 128K snapshot with bank 0 at C000')
        ram = bytearray(flat_of(snap))
        bad = T.check(_View(ram))
        if bad:
            raise ValueError('not the Gyroscope dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        mem = bytes(RAM) + bytes(ram)
        self.set_art(mem.__getitem__)
        self.sites = [(a, mem[a:a + len(new)], new) for a, new in self.new_sites()]
        for a, old, new in self.sites:
            ram[a - RAM:a - RAM + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = (bytes(ram[k * RAM:(k + 1) * RAM]) for k in range(3))


def boot_check(nex, z80, patch=None):
    """Boot the .nex through the stub and tail, with and without NEXLOAD: every register and every RAM byte is the snapshot's
    own (the patches included) except the start-up tail's place."""
    from . import z80tonex as zt, nextboot
    bad = []
    for nexload in (False, True):
        s = zt.Z80Snapshot(z80)
        if patch is not None:
            copy.deepcopy(patch).apply(s)
        try:
            st = nextboot.boot(nex, s.pc, nexload=nexload, sysrom=nextboot.system_rom3()[0])
        except (ValueError, RuntimeError) as e:
            bad.append((nexload, 'boot never reached the game start', str(e)[:120]))
            continue
        R, mem = st['R'], st['mem']
        w = lambda h: R[h] * 256 + R[h + 1]
        got = {'BC': w(2), 'DE': w(4), 'HL': w(6), 'AF': w(0), 'IX': w(8), 'IY': w(10), "BC'": w(18), "DE'": w(20), "HL'": w(22),
               "AF'": w(16), 'SP': R[12], 'I': R[14], 'IM': R[27], 'IFF': R[26]}
        exp = {'BC': s.bc, 'DE': s.de, 'HL': s.hl, 'AF': s.a * 256 + s.f, 'IX': s.ix, 'IY': s.iy, "BC'": s.bc_, "DE'": s.de_,
               "HL'": s.hl_, "AF'": s.a_ * 256 + s.f_, 'SP': s.sp, 'I': s.i, 'IM': s.im, 'IFF': s.iff1}
        bad += [(nexload, 'register at the game start', k, got[k], exp[k]) for k in exp if got[k] != exp[k]]
        ram = flat_of(s)
        diffs = [a for a in range(SCREEN, 0x10000) if mem[a] != ram[a - SCREEN] and not TAIL <= a < AREA_END]
        if diffs:
            bad.append((nexload, 'RAM at the game start differs', len(diffs), ['%04X' % a for a in diffs[:6]]))
    return bad


def _convert(z80, path, say, label, patch=None):
    from . import z80tonex as zt
    zt.convert(z80, path, TAIL, True, quiet=True, patch=patch, keep_printer_buffer=True)
    bad = boot_check(path, z80, patch)
    say('%-10s: %s  %s  boot %s' % (label, os.path.basename(path), hashlib.md5(open(path, 'rb').read()).hexdigest(),
                                   'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    return not bad


def colour_map():
    from . import coloursheet, recolour as rc
    p = rc.build_colours_path(COLOURS)
    p = p if os.path.isabs(p) else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), p)
    return coloursheet.load(p) if os.path.exists(p) else {}


RED_PLAYER = 'Red gyroscope'    # the NXC menu line: on the game's grey floors the default player reads by his lines only


def build(z80, out, name, say=print):
    """The plain, the sprite and the options' builds with their boot checks. -> (ok, patch, toggles)"""
    cmap = colour_map()
    f = lambda tail: os.path.join(out, name + tail + '.nex')
    ok = _convert(z80, f(''), say, 'Plain')
    patch = Patch(cmap=cmap)
    ok = _convert(z80, f('_sprites'), say, 'Sprites', patch) and ok
    toggles = {}
    ok = _convert(z80, f('_red'), say, 'Red player', Patch(cmap=cmap, inks=dict(INKS, GYROSCOPE=RED))) and ok
    toggles[RED_PLAYER] = {'logic': False, 'what': 'the gyroscope bright red instead of dark white: it stands out on the grey floors',
                           'default': name + '_red.nex', 'loading': None, 'colours': {}}
    toggles.update(figoutline.toggle(name + '_no_outline.nex'))
    ok = _convert(z80, f('_no_outline'), say, 'No outline', Patch(outline=False, cmap=cmap)) and ok
    return ok, patch, toggles


# ---- paint (docs/COLOURS.md, docs/ENGINE_CONTRACT.md) -----------------------------------------------------------------

COLOURS = 'docs/profiles/gyroscope_colours.json'      # a painted colour map; none yet: the colours above
RECOLOUR = {'game': RECORD_NAME, 'output': 'sprites', 'colours': COLOURS, 'clear': True, 'figures': FIGURES,
            'note': 'key = FIGURE:frame:line,byte of its 16 x 16 pattern; value 1 its lines, 2 its body, 3 the outline, 4-15 the '
                    'paint colours; check = the made values of the 8 pixels'}
scenery_map = scenerypaint.ula_map


def _raw_at(patch):
    return 0x2000 + len(patch.page)     # not-address: the hook page's upper half of the stub bank, behind the hooks


def nex_peek(nex):
    """The game's memory in a .nex of this game; in a sprite build the emptied graphics come from the copy behind the hooks."""
    from .recolour import banks
    have = banks(nex)
    ram = bytearray(have[5] + have[2] + have[0])
    a, b = SPAN[0] - RAM, SPAN[1] - RAM
    if bytes(ram[a:b]) == EMPTY:
        n = _raw_at(Patch())
        ram[a:b] = have[STUB][n:n + b - a]
    return lambda q: ram[q - RAM] if RAM <= q < 0x10000 else 0


def colour_identity(peek):
    """The colour map's keys and the game bytes they follow: the figures' graphics."""
    return {'schema': 1, 'game': RECORD_NAME, 'engine': ENGINE, 'keys': 'gyroscope-1: NAME:frame:line,byte',
            'inputs': hashlib.md5(bytes(peek(a) for a in range(*SPAN))).hexdigest(), 'geometry': None}


def recolour(nex, cmap):
    """This engine's sprite .nex + a colour map -> (new .nex, info): the patterns made again; anything else is refused."""
    from .recolour import banks, splice
    have, peek = banks(nex), nex_peek(nex)
    p = Patch()
    if STUB not in have or bytes(peek(AREA + i) for i in range(len(p.area))) != p.area:
        raise ValueError('not a Gyroscope sprite build of this version')
    bank = bytearray(have[STUB])
    at = 0x2000 + p.at('pats')          # not-address: the hook page is the bank's upper half
    p.outline = any(b >> 4 == RING or b & 15 == RING for b in bank[at:at + 128 * NFR])
    p.cmap = cmap
    p.set_art(peek)
    bank[at:at + len(p.pats)] = p.pats
    out, changed = splice(nex, {STUB: bytes(bank)})
    return out, {'banks changed': changed, 'map entries': len(cmap)}


# ---- the model: what must be on the screen ------------------------------------------------------------------------------

class Model:
    """What the game has drawn (want) and what the sprites show (on): three figures (frame, x, y, cells cut) or None."""

    def __init__(self):
        self.want, self.on = [None] * 3, [None] * 3

    def step(self, kind, R, get, pc):
        if kind in ('player', 'other', 'fall'):
            i = 0 if kind != 'other' else 1 + ((R[8] << 8 | R[9]) != RECS)
            self.want[i] = (R[hooklib.A], R[hooklib.D], R[hooklib.C], frozenset())
            if kind == 'fall':
                self.on[0] = self.want[0]
        elif kind == 'show':
            self.on = list(self.want)
        elif kind in ('burst', 'level'):
            self.want[0] = self.on[0] = None
        elif kind == 'clear':
            self.want[1:] = self.on[1:] = [None] * 2
        elif kind in ('wipe', 'title'):
            self.want, self.on = [None] * 3, [None] * 3
        elif kind == 'scroll':
            # the hook shows its waiting places here: they are the ones on the screen, one row up
            self.want = [f and (f[0], f[1], f[2] - 8, f[3]) for f in self.want]
            self.want = [f if f and f[2] > 0 else None for f in self.want]
            self.on = list(self.want)
        elif kind == 'text':
            cells = frozenset(box_cells(get, pc + 3))
            self.want = [f and (f[0], f[1], f[2], f[3] | (cells if touches(f, cells) else frozenset())) for f in self.want]
            self.on = list(self.want)


def box_cells(get, a):
    """The cells the inline text at a prints: [(column, row)]."""
    out, x, y = [], 0, 0
    while get(a) != 0x80:
        if get(a) == 0x16:
            y, x, a = get(a + 1), get(a + 2), a + 3
            continue
        out.append((x, y))
        x, a = x + 1, a + 1
    return out


def touches(f, cells):
    return any(8 * c - 16 < f[1] < 8 * c + 8 and 8 * r - 16 - 1 < f[2] < 8 * r + 8 for c, r in cells)


def layer(patch, on):
    """The sprite layer of the figures: {(x, y): palette entry} inside the view, later figures in front."""
    out = {}
    for f in on:
        if f:
            pal = 16 * KINDS[f[0]]
            for (u, v), k in patch.art.val[f[0]].items():
                x, y = f[1] + u, f[2] + v
                if x < 256 and YTOP <= y <= YEND and (x >> 3, y >> 3) not in f[3]:
                    out[x, y] = pal + k
    return out


# ---- machines for one hook event --------------------------------------------------------------------------------------

LIMIT = 3000000                 # not-address: instructions of one hooked call


class _O:
    """An overlay over a memory; writes below 0x4000 are dropped, as the ROM does."""

    def __init__(s, get):
        s.get, s.ov = get, {}

    def __getitem__(s, a):
        v = s.ov.get(a)
        return s.get(a) if v is None else v

    def __setitem__(s, a, v):
        if a >= SCREEN:
            s.ov[a] = v

    def __len__(s):
        return 65536


class _P(_O):
    """The patched build: its sites over the memory; the hook page in its slot while the hooks have it there."""

    def __init__(s, get, rig):
        _O.__init__(s, get)
        s.rig = rig

    def __getitem__(s, a):
        r = s.rig
        if HOOKS <= a < HOOKS + 0x2000 and r.nm.nr.get(SLOT5, GPAGE) == HPAGE:         # not-address: 8K
            return r.page[a - HOOKS]
        v = s.ov.get(a)
        if v is None:
            v = r.psite.get(a)
        return s.get(a) if v is None else v

    def __setitem__(s, a, v):
        if HOOKS <= a < HOOKS + 0x2000 and s.rig.nm.nr.get(SLOT5, GPAGE) == HPAGE:     # not-address: 8K
            s.rig.page[a - HOOKS] = v
        else:
            _O.__setitem__(s, a, v)


class _NoPorts:
    def read_port(self, regs, port):
        return 0xFF

    def write_port(self, regs, port, value, *x):
        pass


class _Next(hooklib.NextModel):
    """hooklib.NextModel with the first sprite palette, the clip window's four values and the beam: a sprite whose attributes
    change while the beam is on its old or its new lines is a fault."""

    def __init__(self, *a, **k):
        self.pal, self.pal_i, self.clip, self.torn, self.before = {}, 0, [], [], {}
        hooklib.NextModel.__init__(self, *a, t_line=T_LINE, lines=LINES, **k)

    def nextreg(self, reg, v):
        if reg == 0x40:
            self.pal_i = v
        elif reg == 0x41 and self.nr.get(0x43, 0) & 0x70 == 0x20:
            self.pal[self.pal_i] = v
            self.pal_i = (self.pal_i + 1) & 255
        elif reg == 0x1C and v & 2:
            self.clip = []
        elif reg == 0x19:
            self.clip.append(v)
        hooklib.NextModel.nextreg(self, reg, v)

    def _attr(self, n, k, v):
        if k == 0:
            self.before[n] = (list(self.attrs[n]), self.line())
        hooklib.NextModel._attr(self, n, k, v)
        if k == 4 and n in self.before:
            old, l0 = self.before.pop(n)
            new, l1 = self.attrs[n], self.line()
            if old != new and self.frozen is None:
                for a in (old, new):
                    if a[3] & 0x80 and any(a[1] - 33 <= q <= a[1] - 32 + 15 for q in (l0, l1)):
                        self.torn.append((n, l0, l1, a[1] - 32))


def _bind(nm, sim, line=None):
    from .z80n import install
    nm.real = nm.now() if line is None else float(line * T_LINE)
    nm.sim, nm.R, nm.t_last = sim, sim.registers, sim.registers[25]
    install(sim, nm.nextreg)
    sim.set_tracer(nm)


def _run(sim, stops, sp, at=None):
    """Run to a PC in stops with the stack at sp; at = (nth instruction, callback) for the interrupt tests. -> (returned, lowest SP)"""
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n, low = 0, R[12]
    while R[24] not in stops or R[12] != sp:
        if at and n == at[0]:
            at[1](sim)
            at = None
        ops[mem[R[24]]]()
        low = min(low, R[12])
        n += 1
        if n > LIMIT:
            return False, low
    return True, low


class Rig:
    """The patched side of a verify run: the hook page and the Next persist from event to event."""

    def __init__(self, patch, like=None):
        """like: a fresh rig of the same patch: its set-up is copied, not run again."""
        from skoolkit.simulator import Simulator
        from .sk import rw_simulator
        self.patch, self.RW = patch, rw_simulator()
        self.page = bytearray(patch.hook_page_data) + bytearray(0x2000 - len(patch.hook_page_data))     # not-address: 8K
        self.psite = {}
        self.nm = _Next(Simulator(bytearray(65536), {}), speed=0)
        if like is None:
            m = bytearray(65536)
            m[SETUP_ORG:SETUP_ORG + len(patch.stub_extra)] = patch.stub_extra
            top = SETUP_ORG + 0x1000                    # not-address: the hook page at start-up
            m[top:top + len(patch.hook_page_data)] = patch.hook_page_data
            self.run(m.__getitem__, [0] * 12 + [0xFFF0] + [0] * 17, SETUP_ORG, (0,), 0xFFF2)     # not-address: its own stack
        else:
            for k in ('pal', 'pal_i', 'clip', 'nr', 'pattern', 'attrs'):
                setattr(self.nm, k, copy.deepcopy(getattr(like.nm, k)))
        self.psite = {a + k: b for a, old, new in patch.sites for k, b in enumerate(new)}
        self.psite[patch.syms['e_show']] = 0            # the HALT of the wait: an event starts behind the interrupt
        self.model = Model()

    def run(self, get, regs, pc, stops, sp, speed=None, at=None, line=None):
        from . import simpool
        p = _P(get, self)
        sim = simpool.machine(self.RW, p, list(regs), slot='p')
        if speed is not None:
            self.nm.nr[7] = speed
        _bind(self.nm, sim, line)
        sim.registers[24] = pc
        t0 = self.nm.now()
        ok, low = _run(sim, stops, sp, at)
        self.last_t = self.nm.now() - t0
        return ok, p, sim, low

    def shown(self):
        """The sprite layer the Next shows: {(x, y): palette entry}, the clip window applied, entry 0 see-through."""
        nm, out = self.nm, {}
        if not nm.nr.get(0x15, 0) & 1:
            return out
        x0, x1, y0, y1 = nm.clip if len(nm.clip) == 4 else (0, 255, 0, 191)
        tr = nm.nr.get(0x4B, 0xE3) & 15
        for a in nm.attrs:
            if not a[3] & 0x80:
                continue
            x, y = (a[0] | (a[2] & 1) << 8) - 32, (a[1] | (a[4] & 1) << 8) - 32
            n = ((a[3] & 63) << 1 | a[4] >> 6 & 1) * 128
            for k, b in enumerate(nm.pattern[n:n + 128]):
                for c, v in ((0, b >> 4), (1, b & 15)):
                    q = (x + 2 * (k & 7) + c, y + (k >> 3))
                    if v != tr and x0 <= q[0] <= x1 and y0 <= q[1] <= y1:
                        out[q] = (a[2] & 0xF0) + v
        return out


def _orig(get, regs, pc, stops, sp, at=None):
    from skoolkit.simulator import Simulator
    from . import simpool
    o = _O(get)
    if pc == WAIT:
        o.ov[WAIT] = 0                                  # as the build's: behind the interrupt
    sim = simpool.machine(Simulator, o, list(regs), slot='o')
    sim.set_tracer(_NoPorts())
    sim.registers[24] = pc
    t0 = sim.registers[25]
    ok, low = _run(sim, stops, sp, at)
    sim.last_t = sim.registers[25] - t0
    return ok, o, sim, low


def ends(pc, get, R):
    """Where a hooked event ends, with its stack: a routine's entry (its return address on the stack) or the place behind it."""
    sp = R[12]
    if pc in ENDS:
        return (ENDS[pc],), (sp - 2) & 0xFFFF
    if pc == WAIT:
        return (pc + 11,), sp                           # the wait's RET
    if pc == TITLE:                                     # to the first colour byte: both loops of the unpacker
        return (get(sp) | get(sp + 1) << 8, COLOURS_AT), None
    if pc in TEXTS:
        a = pc + 3
        while get(a) != 0x80:                           # not-address: the text's end mark
            a += 1
        return (a + 1,), sp
    return (pc + 3,), sp


CMP = list(hooklib.CMP)            # every register, but what the plotter loads first (DEAD); R is compared apart
DEAD = {'player': (hooklib.F, hooklib.H, hooklib.L), 'other': (hooklib.F, hooklib.H, hooklib.L),      # the plotter loads them first
        'fall': (hooklib.A, hooklib.F, hooklib.H, hooklib.L, 8, 9)}     # not-address: and leaves these; the fall loads them again
FREE_R = ('title', 'text', 'fall', 'burst', 'scroll', 'level', 'clear', 'wipe', 'show')


def event(rig, pc, get, R, c, speed=None, at=None, line=None):
    """The original's code and the patched one from the same state (the build's own memory: emptied graphics), compared:
    registers, memory, the sprite layer, the beam. -> [faults]"""
    sym, kind = SITES[pc]
    if kind == 'clear' and not R[hooklib.F] & 0x40:
        return []                                       # CALL Z not taken: no others on this screen
    sp = R[12]
    stops, spe = ends(pc, get, R)
    if spe is None:                                     # the title: its own return, or the end behind a run (AF pushed)
        return _title(rig, pc, get, R, c, line)
    rig.nm.torn = []
    came = []
    ok2, p, spm, low = rig.run(get, R, pc, stops, spe, speed, at and (at[0], lambda sim: (came.append(1), at[1](sim))), line)
    if at and not came:
        at = None                                       # the hook is shorter than that: no interrupt in it
    ok1, o, so, low1 = _orig(get, R, pc, stops, spe, at and (0, at[1]))
    if not ok1 or not ok2:
        return ['%s: no return (%s %s)' % (kind, ok1, ok2)]
    fl = ['%s: register %d %02X/%02X' % (kind, i, so.registers[i], spm.registers[i]) for i in CMP
          if so.registers[i] != spm.registers[i] and i not in DEAD.get(kind, ())]
    if not at and speed is None:
        d = (spm.registers[15] - so.registers[15]) & 127
        if d and (kind not in FREE_R):
            fl.append('%s: R is off by %d' % (kind, d))
        c['R off, %s: %d' % (kind, d)] += 1
        more = int(rig.last_t - so.last_t)
        c['T ' + kind] += more
        c['worst T ' + kind] = max(c['worst T ' + kind], more)
        c['deepest stack of %s' % kind] = max(c['deepest stack of %s' % kind], low1 - low)
        c[kind + 's'] += 1
    fl += _after(rig, kind, o, p, sp, speed)
    rig.model.step(kind, R, get, pc)
    return fl + _sprites(rig, kind, c)


def _after(rig, kind, o, p, sp, speed):
    fl = []
    if rig.nm.nr.get(SLOT5, GPAGE) != GPAGE:
        fl.append('%s: the hook page is left in' % kind)
        rig.nm.nr[SLOT5] = GPAGE
    if rig.nm.nr[7] & 3 != (speed or 0):
        fl.append('%s: the speed is not given back' % kind)
    for a in sorted(set(o.ov) | set(p.ov)):
        if p[a] != o[a] and not 0 < (sp - a) & 0xFFFF <= 64 and a not in rig.psite and a != WAIT and not (
                kind == 'fall' and VARS <= a < VARS + 11):   # not-address: the dead stack
            fl.append('%s: memory %04X %02X/%02X' % (kind, a, o[a], p[a]))
            break
    if rig.nm.torn:
        fl.append('%s: a sprite changes under the beam (sprite, lines, its first line) %s' % (kind, rig.nm.torn[:3]))
    if rig.nm.c['upload into a shown pattern!']:
        fl.append('%s: a pattern on the screen is written' % kind)
        rig.nm.c['upload into a shown pattern!'] = 0
    return fl


def _sprites(rig, kind, c):
    want, have, fl = layer(rig.patch, rig.model.on), rig.shown(), []
    c['sprite pixels compared'] += len(want)
    if have != want:
        d = sorted(q for q in set(have) | set(want) if have.get(q) != want.get(q))
        fl.append('%s: %d sprite pixels differ from the model (first %s: %s, model %s; %s)' % (
            kind, len(d), d[0], have.get(d[0]), want.get(d[0]), [f and f[:3] for f in rig.model.on]))
    if any(rig.nm.pal.get(i) != rig.patch.palette[i] for i in set(have.values())) or rig.nm.pal.get(2) != palette()[2]:
        fl.append('%s: a shown colour is not the figure\'s' % kind)
    c['most figures'] = max(c['most figures'], sum(1 for a in rig.nm.attrs if a[3] & 0x80))
    return fl


def _title(rig, pc, get, R, c, line=None):
    """The title's unpacker from the hook to its end: the same screen; a figure goes with the third of the screen it stands in."""
    sp = R[12]
    back = get(sp) | get(sp + 1) << 8
    rig.nm.torn = []

    def go(run):
        for stops, s in (((back,), (sp + 2) & 0xFFFF), ((COLOURS_AT,), (sp - 2) & 0xFFFF)):
            res = run(stops, s)
            if res[0]:
                return res
        return res
    ok1, o, so, _ = go(lambda st, s: _orig(get, R, pc, st, s))
    page, nm = bytes(rig.page), copy.deepcopy((rig.nm.attrs, rig.nm.pattern))

    def patched(st, s):
        rig.page[:] = page
        rig.nm.attrs[:], rig.nm.pattern[:] = copy.deepcopy(nm[0]), nm[1]
        rig.nm._shown = None
        return rig.run(get, R, pc, st, s, None, None, line)
    ok2, p, spm, _ = go(patched)
    if not ok1 or not ok2:
        return ['title: no return (%s %s)' % (ok1, ok2)]
    fl = ['title: register %d %02X/%02X' % (i, so.registers[i], spm.registers[i]) for i in CMP if so.registers[i] != spm.registers[i]]
    more = int(rig.last_t - so.last_t)
    c['titles'] += 1
    c['T title'] += more
    c['worst T title'] = max(c['worst T title'], more)
    fl += _after(rig, 'title', o, p, sp, None)
    rig.model.step('title', R, get, pc)
    return fl + _sprites(rig, 'title', c)


# ---- the two replays -------------------------------------------------------------------------------------------------------

ROWS = [SCREEN | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 for y in range(YTOP, YEND + 1)]


def flat64(M):
    return bytearray(b''.join(bytes(M.memory[i]) for i in range(4)))


def view_of(mem):
    return b''.join(bytes(mem[a:a + 32]) for a in ROWS)


def rest_of(mem, sp):
    """A check of the memory outside the hidden ranges and the dead stack."""
    m = bytearray(mem)
    for a, b in HIDDEN + [(sp - 64, sp)]:       # not-address: bytes
        m[a:b] = bytes(b - a)
    return zlib.crc32(bytes(m[SCREEN:]))


HIDDEN = [SPAN, (VARS, VARS + 11), (BUFFERS, BUFFERS + 144)] + [(a, a + 32) for a in ROWS]    # not-address: 3 buffers of 48 bytes


def pixels(view):
    """{(x, y)} of a view's ink, screen coordinates."""
    s = format(int.from_bytes(view, 'big'), '0%db' % (8 * len(view)))
    out, i = set(), s.find('1')
    while i >= 0:
        out.add((i % 256, YTOP + i // 256))
        i = s.find('1', i + 1)
    return out


def original_run(rzx_path, stop=None):
    """The original's replay: per place looked at (which, memory check, its view packed)."""
    from . import rzx
    out = []

    def on_pc(pc, sim):
        mem = flat64(sim.memory)
        out.append((WAIT if pc == TOP else pc, rest_of(mem, sim.registers[12]), zlib.compress(view_of(mem), 1)))
    n, err = rzx.trace(rzx_path, {TOP} | set(LOOKS), on_pc, stop=stop)
    return out, n, err


def verify(patch, rzx_path, stop=None, collect=0, progress=None, original=None, abort=False):
    """The original's replay, then the build's (graphics emptied) with every hook compared. -> (Counter, examples, states)"""
    from . import rzx
    c, ex, states = collections.Counter(), collections.defaultdict(list), collections.defaultdict(list)
    orig, n0, err0 = original or original_run(rzx_path, stop)
    rig, st = Rig(patch), {'frame': 0, 'look': 0, 'patched': False}
    seen, at = collections.Counter(), (set(SITES) - {WAIT}) | set(LOOKS) | {TOP}

    class Stop(Exception):
        pass

    def fail(k, what):
        c[k + '!'] += 1
        if len(ex[k + '!']) < 5:
            ex[k + '!'].append((st['frame'],) + tuple(what))
        if abort:
            raise Stop

    def on_frame_end(sim):
        st['frame'] += 1
        if progress and st['frame'] % 500 == 0:
            progress(st['frame'])

    def on_pc(pc, sim):
        if not st['patched']:
            st['patched'] = True
            for a, old, new in patch.sites:
                if a == SPAN[0]:
                    for k, v in enumerate(new):
                        sim.memory[a + k] = v
        mem = flat64(sim.memory)
        R = list(sim.registers)
        pc = WAIT if pc == TOP else pc
        if pc in SITES:
            kind = SITES[pc][1]
            seen[kind] += 1
            if collect and len(states[kind]) < collect and (len(states[kind]) < collect // 2 or st['frame'] % 7 == 0):
                states[kind].append((pc, R, bytes(mem), bytes(rig.page), copy.deepcopy(rig.model), copy.deepcopy(rig.nm.attrs),
                                     bytes(rig.nm.pattern)))
            line = INT_LINE + int(R[25]) // T_LINE
            for f in event(rig, pc, mem.__getitem__, R, c, line=line % LINES):
                fail(kind, (f,))
        if pc == WAIT or pc in LOOKS:
            i = st['look']
            st['look'] += 1
            if i >= len(orig):
                return
            if orig[i][0] != pc:
                fail('the two games part', (i,))
                return
            if rest_of(mem, sim.registers[12]) != orig[i][1]:
                fail('memory of the two games differs', (i,))
            for f in look(rig, zlib.decompress(orig[i][2]), mem, c, pc):
                fail('picture', (i, '%04X' % pc, f))
    try:
        n, err = rzx.trace(rzx_path, at, on_pc, stop=stop, on_frame_end=on_frame_end)
        for e in (err0, err):
            if e:
                fail('replay desynchronised', (str(e)[:80],))
        if len(orig) != st['look']:
            fail('passes', (len(orig), st['look']))
    except Stop:
        n = st['frame']
    c['frames'], c['passes'] = n, seen['show']
    for k in {v[1] for v in SITES.values()}:
        c['seen ' + k] = seen[k]
    return c, ex, states


def look(rig, oview, mem, c, pc):
    """A finished picture: the original's view against the build's (mem: the build's memory) with the sprites over it. -> [faults]"""
    o, b, spr = pixels(oview), pixels(view_of(mem)), rig.shown()
    ink = {q for q, v in spr.items() if v & 15 == LINE}
    body = {q for q, v in spr.items() if v & 15 == BODY}
    fl = []

    def bad(q, text):
        if q:
            fl.append('%d %s (first %s, figures %s)' % (len(q), text, min(q), [f and f[:3] for f in rig.model.on]))
    bad(ink - o, 'line pixels of the sprites the original does not show')
    bad(body & o, 'body pixels of the sprites where the original shows ink')
    bad({q for q in b ^ o if q not in spr}, 'pixels beside the sprites are not the original\'s')
    if pc == WAIT:
        left = set()
        for i, f in enumerate(rig.model.on):
            if f:
                a = BUFFERS + 48 * i
                for k in range(48):             # not-address: 16 rows of 3 bytes
                    y, col = f[2] + k // 3, (f[1] >> 3) + k % 3
                    if YTOP <= y <= YEND and col < 32:
                        c['bytes under figures'] += 1
                        if mem[a + k] != mem[ROWS[y - YTOP] + col]:
                            left.add((col, y >> 3))
        bad(left, 'cells of the build\'s own screen hold a figure')
        cells = lambda s: len({(x >> 3, y >> 3) for x, y in s})
        c['visible cells checked'] += cells(spr)
        c['visible cells original'] += cells(ink & o)
        c['visible cells figure'] += len(left)
        c['passes with figures'] += bool(spr)
    c['pictures compared'] += 1
    c['ring pixels over the original\'s ink'] += len({q for q, v in spr.items() if v & 15 == RING} & o)
    return fl


# ---- unit cases ------------------------------------------------------------------------------------------------------------

def _interrupt(sim):
    """The interrupt the game's own mode takes, accepted now, its handler run to the end (skoolkit registers: 14 I, 26 IFF, 27 IM)."""
    R, mem, ops = sim.registers, sim.memory, sim.opcodes
    if not R[26]:
        return
    sp, back = (R[12] - 2) & 0xFFFF, R[24]
    mem[sp], mem[(sp + 1) & 0xFFFF] = back & 255, back >> 8
    v = R[14] << 8 | 255
    R[12], R[24], R[26] = sp, (mem[v] | mem[v + 1] << 8) if R[27] == 2 else 0x38, 0     # not-address: the IM 1 vector
    n = 0
    while R[24] != back or R[12] != (sp + 2) & 0xFFFF:
        ops[mem[R[24]]]()
        n += 1
        if n > LIMIT:
            raise ValueError('the interrupt handler does not return')


PLACES = ([(3, 60, 70), (7, 100, 90), (12, 180, 130)], [(0, 75, 73), (16, 152, 113), (10, 160, 66)],
          [(4, 88, 96), (13, 160, 98), (9, 79, 88)], [(1, 238, 18), (15, 0, 175), (18, 121, 63)], [(20, 64, 112), None, None],
          [(5, 81, 97), (11, 143, 121), (17, 72, 58)], [None, (6, 200, 104), (14, 34, 90)])


def _drawn(mem, figs, rig_patch):
    """The original's picture with figures drawn at these places: its own plotter run on its own graphics. -> memory"""
    m = bytearray(mem)
    m[SPAN[0]:SPAN[1]] = rig_patch.raw
    m[TAIL], m[TAIL + 1] = 0, 0                 # its return address
    for f in figs:
        if f:
            R = [0] * 30
            R[hooklib.A], R[hooklib.D], R[hooklib.C], R[12] = f[0], f[1], f[2], TAIL      # not-address: a stack of its own
            ok, o, _, _ = _orig(m.__getitem__, R, PLOT, (0,), TAIL + 2)
            for a, v in o.ov.items():
                if a < SCREEN + hwaddr.SCREEN_SIZE:
                    m[a] = v
    return m


def unit_tests(patch, states, neg=None):
    """Captured events at every speed, at every place of the beam and with an interrupt inside; the title and the three boxes
    over figures at made-up places, the picture beside the original's own plotter and printer. neg: up to the first fault (a control)."""
    u, fresh = collections.Counter(), Rig(patch)

    class Caught(Exception):
        pass

    def rig_of(st, figs=None):
        pc, R, m0, page, model, attrs, pats = st
        rig = Rig(patch, fresh)
        live = set(range(patch.at('s0'), patch.at('tab') + 32)) | set(range(patch.at('v_spd') - 32, patch.at('code_end')))
        rig.page[:] = bytes(page[i] if i in live and page[i] != patch.page[i] and i < len(patch.page) else b for i, b in enumerate(rig.page))
        rig.model = copy.deepcopy(model)
        rig.nm.attrs[:], rig.nm.pattern[23 * 128:] = copy.deepcopy(attrs), pats[23 * 128:]
        rig.nm._shown = None
        return rig

    def note(label, fl):
        u['%s %s' % (label, 'ok' if not fl else 'FAIL!')] += 1
        for f in fl[:1]:
            u['detail: %s: %s' % (label, f)] += 1
        if fl and neg:
            raise Caught

    def put(rig, st, figs, show=True):
        """The figures at made-up places through the hooks themselves."""
        fl, get = [], st[2].__getitem__
        R = list(st[1])
        rig.model = Model()
        rig.nm.attrs[:3] = [[0] * 5 for _ in range(3)]
        rig.nm._shown = None
        for k in ('s0', 's1', 's2'):                    # nothing waiting, nothing shown
            rig.page[patch.at(k) + 4] = rig.page[patch.at(k) + 6] = 0
        for i, f in enumerate(figs):
            if f:
                q = list(R)
                q[hooklib.A], q[hooklib.D], q[hooklib.C] = f
                rec = RECS + 9 * (i - 1)
                if i:
                    q[8], q[9] = rec >> 8, rec & 255
                fl += event(rig, OTHERS if i else PLAYER, get, q, collections.Counter())
        if show:
            fl += event(rig, WAIT, get, R, collections.Counter(), line=INT_LINE)
        return fl

    def go(label, st, **k):
        rig = rig_of(st)
        note(label, event(rig, st[0], st[2].__getitem__, st[1], collections.Counter(), **k))

    def captured():
        for kind, lst in sorted(states.items()):
            for st in lst[:3]:
                for speed in hooklib.CLOCKS:
                    go('%s, speed %d' % (kind, speed), st, speed=speed, line=INT_LINE)
            for line in range(0, LINES, 23):
                go('%s, every beam place' % kind, lst[-1], line=line)
            if kind not in ('text', 'title'):
                for nth in (3, 9, 30, 200):
                    go('interrupt in %s' % kind, lst[0], at=(nth, _interrupt))

    def made_up():
        base = (states.get('show') or [None])[-1]
        if base:
            for k, figs in enumerate(PLACES):
                for line in (INT_LINE, 0, 60, 110, 190):
                    rig = rig_of(base)
                    fl = put(rig, base, figs, show=False)
                    note('places shown, beam anywhere', fl + event(rig, WAIT, base[2].__getitem__, base[1], collections.Counter(), line=line))
                for pc in TEXTS:
                    rig = rig_of(base)
                    fl = put(rig, base, figs, show=k % 2 == 0)
                    fl += event(rig, pc, base[2].__getitem__, base[1], collections.Counter(), line=40 * k)
                    scene = _drawn(base[2], figs, patch)
                    stops, sp = ends(pc, base[2].__getitem__, base[1])
                    _, o, _, _ = _orig(scene.__getitem__, base[1], pc, stops, sp)
                    _, p, _, _ = _orig(base[2].__getitem__, base[1], pc, stops, sp)
                    get = lambda m: bytearray(m[a] for a in range(65536))
                    fl += look(rig, view_of(get(o)), get(p), collections.Counter(), pc)
                    note('a box over figures', fl)
                for pc, label in ((WIPE, 'wipe'), (LEVEL, 'level'), (CLEAR, 'clear'), (SCROLL, 'scroll'), (BURST, 'burst'), (FALL, 'fall')):
                    rig = rig_of(base)
                    fl = put(rig, base, figs)
                    R = list(base[1])
                    R[hooklib.A], R[hooklib.D], R[hooklib.C], R[hooklib.B], R[hooklib.F] = 23 if pc == BURST else 21, 77, 80, 21, 0x40
                    note('%s with figures' % label, fl + event(rig, pc, base[2].__getitem__, R, collections.Counter(), line=50 * k))
                # the title: from its unpacker's hooked place, with its own loads done
                rig = rig_of(base)
                fl = put(rig, base, figs, show=k % 2 == 0)
                R = list(base[1])
                src = base[2][TITLE - 5] | base[2][TITLE - 4] << 8  # not-address: LD HL,the packed picture / LD DE,the screen, before the hook
                R[hooklib.H], R[hooklib.L], R[hooklib.D], R[hooklib.E] = src >> 8, src & 255, SCREEN >> 8, 0
                note('the title over figures', fl + event(rig, TITLE, base[2].__getitem__, R, collections.Counter(), line=30 * k))
    try:
        made_up()
        captured()
    except Caught:
        pass
    return u


NEGATIVES = ('sprites never shown', 'another figure not kept', 'the fall not shown', 'player left under the burst',
             'others left after a lost life', 'others stay while the picture scrolls', 'figures left on the title', 'box not cut out',
             'the beam not looked at', 'no clip window', 'outline missing', 'wrong figure colour', 'graphics left in the game',
             'speed left up')


def _broken(patch, what):
    q = copy.copy(patch)
    q.page, setup = bytearray(patch.page), bytearray(patch.stub_extra)
    at = patch.at
    one = {'another figure not kept': ('neg_other', 1, 0), 'the fall not shown': ('neg_fall', 1, 0),
           'player left under the burst': ('neg_burst', 3, 1), 'others left after a lost life': ('neg_clear', 3, 1),
           'others stay while the picture scrolls': ('neg_scroll', 1, 0), 'figures left on the title': ('neg_title', 3, 1),
           'box not cut out': ('neg_cut', 0, 0x7E), 'the beam not looked at': ('neg_beam', 0, 0xC9)}
    if what in one:
        sym, k, v = one[what]
        q.page[at(sym) + k] = v
    elif what == 'sprites never shown':
        q.page[at('neg_show'):at('neg_show') + 2] = bytes(2)
    elif what == 'speed left up':                       # NEXTREG 7,A
        i = bytes(q.page).index(b'\xED\x92\x07')
        q.page[i:i + 3] = bytes(3)
    elif what == 'no clip window':
        setup[patch.syms['neg_clip'] - SETUP_ORG + 11] = 0
    elif what == 'wrong figure colour':
        setup[patch.syms['colours'] - SETUP_ORG + 2] ^= 0x02
    elif what == 'outline missing':
        bare = b''.join(pattern(f, {k: v for k, v in patch.art.val[f].items() if v != RING}, patch.art.up[f]) for f in range(NFR))
        q.page[at('pats'):at('pats') + len(bare)] = bare
    q.stub_extra = bytes(setup)
    q.sites = [s for s in patch.sites if what != 'graphics left in the game' or s[0] != SPAN[0]]
    return q


def negative_patches(patch):
    return [(n, _broken(patch, n)) for n in NEGATIVES]


# ---- auto --------------------------------------------------------------------------------------------------------------------

ALWAYS = ('show', 'player')         # what every window that reaches play holds; the rest is counted and unit tested


def _verify_rec(patch, r, quick, say, first):
    orig = original_run(r, quick)
    c, ex, states = verify(patch, r, stop=quick, collect=6, original=orig)
    fails = {k: v for k, v in c.items() if k.endswith('!')}
    for k in ALWAYS:
        if not c['seen ' + k]:
            fails['no %s event in the window' % k] = 1
    u = unit_tests(patch, states)
    fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
    if first:
        from . import visiblecheck
        vc = visiblecheck.report(runchecks.RUN, VISIBLE_METHOD, c['visible cells checked'], c['visible cells figure'], c['visible cells original'])
        if vc.get('status') == 'fail':
            fails['visible colour cells'] = 1
        clean, outcome, short = not fails, {}, min(quick or 3000, 3000)         # not-address: frames of a control's run
        orig3 = original_run(r, short)
        for name, q in negative_patches(patch):
            caught = any(k.endswith('FAIL!') for k in unit_tests(q, states, True))
            if not caught:
                caught = any(k.endswith('!') for k in verify(q, r, stop=short, original=orig3, abort=True)[0])
            outcome[name] = caught
        runchecks.negatives(runchecks.RUN, outcome if clean else {k: None for k in outcome},
                            why='' if clean else 'the build itself fails its verify: the controls do not count')
        missed = [k for k, v in outcome.items() if not v]
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        say('Negative  : %d of %d caught%s' % (len(outcome) - len(missed), len(outcome), '' if clean else ' (not counted: the build fails its own verify)'))
    say('Unit      : %d cases ok, %d fail (%d with an interrupt inside the hooks)' % (
        sum(v for k, v in u.items() if k.endswith(' ok')), sum(v for k, v in u.items() if k.endswith('FAIL!')),
        sum(v for k, v in u.items() if k.startswith('interrupt') and k.endswith(' ok'))))
    for k in sorted(u):
        if k.startswith('detail'):
            say('            %s' % k)
    kinds = sorted({v[1] for v in SITES.values()})
    say('Verify    : %s  %d frames, %d passes: %s -> %s' % (os.path.basename(r), c['frames'], c['passes'], ', '.join(
        '%d %s' % (c['seen ' + k], k) for k in kinds), 'IDENTICAL' if not fails else 'FAILED %s' % fails))
    say('Visible   : %d cells checked, %d hold a figure colour in the build, %d in the original' % (
        c['visible cells checked'], c['visible cells figure'], c['visible cells original']))
    for k in ('passes with figures', 'pictures compared', 'sprite pixels compared', 'most figures', 'bytes under figures',
              'ring pixels over the original\'s ink'):
        say('            %s: %d' % (k, c[k]))
    for k in kinds:
        if c[k + 's']:
            say('Pace      : %s: %.3f calls a frame, %d T more a call (mean), %d (worst), %d bytes of stack more' % (
                k, c[k + 's'] / max(1, c['frames']), c['T ' + k] / c[k + 's'], c['worst T ' + k], c['deepest stack of ' + k]))
    for k, v in ex.items():
        say('            %s %s' % (k, str(v)[:700]))
    return not fails


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : %s (the figures as sprites from the plotter\'s own arguments; scenery, panel, boxes and burst stay on the ULA)' % ENGINE)
    ok, patch, toggles = build(z80, out, name, say)
    outs = {'default': name + '_sprites.nex', 'plain': name + '.nex', 'toggles': toggles}
    json.dump(outs, open(os.path.join(out, name + '_outputs.json'), 'w'), indent=1)
    say('Figure    : %d outline pixels of the sparks fall outside their box and are left out' % patch.art.lost)
    for i, r in enumerate(list(a.rzx or [])):
        ok = _verify_rec(patch, r, getattr(a, 'quick', None), say, i == 0) and ok
    if not a.rzx:
        say('Verify    : no recording: build only (a rebuild; the verify recipe replays the recording)')
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
