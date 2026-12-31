"""Quadrax (Ultrasoft, 1994, 48K) - engine 'quadrax': the two explorers as hardware sprites. Facts and decisions:
games/quadrax.md; hooks: asm/quadrax_hooks.asm; places: docs/sites/quadrax.json.

Once a pass the game rubs both explorers out and ORs them in, straight on the screen. In the build the eight stores of that
work are compares (same time, nothing written) and one hook, right after the rubbing out and a fixed time after the
frame interrupt, sets four hardware sprites from the game's records. The 121 pictures (8 x 16) come from the user's file, each with a 1-pixel black
outline; the hook sends the two in use every pass, so it keeps no state. Stones, lifts, levers and doors stay the game's.

verify() runs the whole recording twice in step: the original, and the build (its real hooks and patched bytes on a model of
the Next) fed with the original's port reads. After every pass, at every way out of a level and at every new level the
registers and all game memory must be equal, every pixel the original shows and the build's screen does not must be a
sprite's figure pixel, and every figure pixel of a sprite must be ink in the original.
"""
import collections
import copy
import hashlib
import json
import os

from . import figoutline, hooklib, hwaddr, joystick, runchecks, scenerypaint, seethrough, sitetable, startauto, tailplace
from . import visiblecheck
from . import recolour as rc

NAME = 'quadrax'
T = sitetable.load(NAME)
S = T.site
SHOW, CLEAR, DONE, QUIT = (S('local.' + n) for n in ('figures.show', 'level.clear', 'level.done', 'quit'))
WAIT = S('local.figures.wait')
STORES = tuple(S('local.%s.%s' % (k, n)) for k in ('rub', 'draw') for n in ('two.a', 'two.b', 'one.a', 'one.b'))
RECORDS = (S('local.explorer.one'), S('local.explorer.two'))
SETOPS = (S('local.set.one'), S('local.set.two'))
BLANKS = (S('local.blank.one'), S('local.blank.two'))
DRAWN = S('local.drawn')                             # explorer 2 (address, 32 bytes), explorer 1 the same
SETS = tuple((n, S('local.set.' + n), k) for n, k in (('walk', 8), ('push', 8), ('lever', 17), ('climb', 16), ('door', 14),
                                                      ('spike', 8), ('lift', 14), ('lower', 13), ('teleport', 23)))
FIRST_PIC = {a: (sum(k for _n, _a, k in SETS[:i]), k) for i, (_m, a, k) in enumerate(SETS)}      # set -> first picture, how many
CALLER = S('local.figures.call')
PASS = CALLER + 3
BACK = S('local.level.back')
ROM_ORG = 0x386E                                     # not-address: the alt ROM image's free area
ROM_END = 0x3AFF                                     # not-address: the game's interrupt vector is read here: 0xFF
TAIL = 0x5C00                                        # not-address: the start-up tail: system variables the game never uses
ALT_PAGE, PIC_PAGE = 24, 25                          # not-address: Next pages: the hooks; the pictures (25-27)
PICSIZE, INPAGE = 144, 56                            # not-address: bytes a picture, pictures a page
GFX_MD5 = '44dff9fa9059ec89c406ebde23b968f1'         # all sets, in the file's direction
BODY = (0xB6, 0x1F)                                  # RRRGGGBB: explorer 1 dark white, explorer 2 bright cyan
FIRST_SPRITE = (2, 0)                                # hardware sprites and pattern slot of explorer 1, explorer 2
CMP = hooklib.CMP_R                                  # every register, R included
DEAD = 64                                            # not-address: dead stack below SP at the compare points
INTERIORS = (SHOW + 1, SHOW + 2, SHOW + 3, CLEAR + 1, CLEAR + 2)
SEQUELS = {DONE + 1: DONE, QUIT + 1: QUIT}      # 1-byte instructions inside a site: run as often as its first
VIS_METHOD = ('every attribute byte of the build against the original after every pass; the cells the sprites\' figure pixels '
              'show in')
VIS_ZERO = 'the game never writes a colour for the explorers: they wear the colours of the level\'s cells, in the original too'
COLOURS = os.path.join(rc.HERE, 'docs', 'profiles', NAME + '_colours.json')
RECOLOUR = dict(game=NAME, output='sprites', colours='docs/profiles/%s_colours.json' % NAME, clear=True,
                note='Key picture:row (0-7 walk, 8-15 push, 16-32 lever, 33-48 stand and climb, 49-62 door, 63-70 melt, 71-84 '
                     'lift, 85-97 lower, 98-120 teleport); both explorers share the pictures; nibbles index the 16 colours.')
JOY = 'keys:right=P,left=O,up=Q,down=A,fire=M'
scenery_map = scenerypaint.ula_map


def is_quadrax(snap):
    """The detector: the unpatched game's bytes at every named site (machine included)."""
    return T.accepts(snap)


def load_profile():
    from . import enginekit
    return enginekit.load_profile(NAME)


# ---------------------------------------------------------------------------------------------
# Pictures: from the game's own sets
# ---------------------------------------------------------------------------------------------

def _mirror(b):
    return int('{:08b}'.format(b)[::-1], 2)


def graphics(peek):
    """The 121 pictures (16 bytes each) in the file's direction: the game mirrors a set in place, its first byte says so."""
    out = []
    for n, a, k in SETS:
        if peek(a + 1) | peek(a + 2) << 8 != 16 * k or peek(a) not in (0, 0x80):
            raise ValueError('picture set %s at %04X is not the expected one' % (n, a))
        raw = [peek(a + 3 + i) for i in range(16 * k)]
        if not peek(a):
            raw = [_mirror(b) for b in raw]
        out += [bytes(raw[16 * i:16 * i + 16]) for i in range(k)]
    return out


def set_of(pic):
    for n, a, k in SETS:
        if pic < k:
            return n, a, pic
        pic -= k


def ink(rows):
    return {(x, y) for y, b in enumerate(rows) for x in range(8) if b >> (7 - x) & 1}


def art(pics, outline=True):
    """-> [(ink pixels, black pixels)]. The figures are lines and solid patches: the gaps in them (between the legs, under an
    arm) are gaps, so the body is the ink. Outline 1 pixel, up / down / left / right; the teleport's sparks have none."""
    out = []
    for i, rows in enumerate(pics):
        px = ink(rows)
        out.append((px, figoutline.outline(px) if outline and set_of(i)[0] != 'teleport' else set()))
    return out


def picture_data(pics, outline=True, cmap=None):
    """Three pages: 56 pictures a page, 144 bytes each: a 16 x 18 4-bit picture, the 8 x 16 figure from column 4, row 1. The
    columns are the same from both sides, so the sprite's mirror flag turns it in place. 1 = the explorer's colour, 2 = black."""
    ent, page, pages = rc.entries(cmap or {}), bytearray(), []
    for i, (px, black) in enumerate(art(pics, outline)):
        val = {(x + 4, y + 1): 2 for x, y in black}
        for x, y in px:
            v, e = 1, ent.get('%d:%d' % (i, y))
            if e and e[0] == pics[i][y]:
                v = e[2][x] or 1
                if len(e) > 3 and e[3] & (0x80 >> x):
                    v = 0
            val[(x + 4, y + 1)] = v
        for y in range(18):
            for x in range(0, 16, 2):
                page.append(val.get((x, y), 0) << 4 | val.get((x + 1, y), 0))
        if i % INPAGE == INPAGE - 1:
            pages.append(bytes(page).ljust(8192, b'\0'))
            page = bytearray()
    pages.append(bytes(page).ljust(8192, b'\0'))
    return b''.join(pages)


def rects():
    """Where each picture lies in the build's banks, for the start-up maker (startauto.py): 16 x 18 dots of 4 bits, 8 bytes a line."""
    out = {}
    for i in range(sum(k for _n, _a, k in SETS)):
        name, _a, k = set_of(i)
        page = PIC_PAGE + i // INPAGE
        out['%s:%d' % (name, k)] = [(0, 0, 16, 18, page // 2, (page & 1) * 8192 + i % INPAGE * PICSIZE, 4, 8)]
    return out


# ---------------------------------------------------------------------------------------------
# The build
# ---------------------------------------------------------------------------------------------

class Patch:
    name = 'Quadrax explorers -> hardware sprites (altrom, stateless; eight stores as compares)'
    hook_page_data = b''
    uses_printer_buffer = True                       # the game's bit-mirror table

    def __init__(self, prof=None, outline=True, cmap=None):
        from .build import rom48
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code = bytes.fromhex(h['rom'])
        self.stub_extra = bytes.fromhex(h['setup'])
        self.setup_call = self.syms['setup']
        self.outline = outline
        self.cmap = cmap if cmap is not None else _load_map(rc.build_colours_path(COLOURS))
        self.tail_addr = TAIL
        self.regblock = ROM_ORG + len(self.rom_code)
        if self.regblock + 20 > ROM_END:
            raise ValueError('ROM hooks too long')
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (ROM_ORG, self.regblock + 20)
        rom = rom48()
        if any(b != 0xFF for b in rom[ROM_ORG:ROM_END + 2]):
            raise ValueError('alt ROM hook range is not free ($FF) in the 48K ROM')
        page = bytearray(rom[0x2000:hwaddr.BANK_SIZE])
        page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(self.rom_code)] = self.rom_code
        self.page = bytes(page)
        to = lambda op, e: bytes((op,)) + self.syms[e].to_bytes(2, 'little')
        self.sites = [(SHOW, T.expected('local.figures.show')[:3], to(0xC3, 'e_fig')),
                      (CLEAR, T.expected('local.level.clear')[:3], to(0xC3, 'e_new')),
                      (DONE, T.expected('local.level.done')[:3], to(0xC3, 'e_done')),
                      (QUIT, T.expected('local.quit')[:3], to(0xC3, 'e_quit'))]
        self.sites += [(a, b'\x77', b'\xBE') for a in STORES]
        self.extra_banks = {}

    def pages(self, pics):
        return picture_data(pics, self.outline, self.cmap)

    def apply(self, snap):
        if snap.is128:
            raise ValueError('Quadrax patch expects the 48K snapshot')
        n = hwaddr.BANK_SIZE
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])

        class View:                                  # the converter's snapshot has no machine field: a 48K view
            machine = '48K'
            memory = bytes(n) + bytes(ram)
        bad = T.check(View)
        if bad:
            raise ValueError('not the Quadrax dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        pics = _checked(View.memory.__getitem__)
        for a, old, new in self.sites:
            cur = bytes(ram[a - n:a - n + len(old)])
            if cur != old:
                raise ValueError('unexpected code at %04X (%s, expected %s)' % (a, cur.hex(), old.hex()))
            ram[a - n:a - n + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:n]), bytes(ram[n:2 * n]), bytes(ram[2 * n:])
        self.tail_place = None
        tailplace.place(self, snap)
        data = self.pages(pics)
        self.extra_banks = {ALT_PAGE // 2: self.page + data[:8192], ALT_PAGE // 2 + 1: data[8192:]}
        # the pictures are made at start-up from the player's own copy; painted colours go behind the recipe
        self.start_pictures = startauto.auto(rects=rects(), plain=self.cmap and (lambda: self.unpainted(pics)), keep=NAME)

    def unpainted(self, pics):
        """{bank: bytes} of the picture banks without the colour map (startauto.py)"""
        data = picture_data(pics, self.outline, {})
        return {ALT_PAGE // 2: self.page + data[:8192], ALT_PAGE // 2 + 1: data[8192:].ljust(hwaddr.BANK_SIZE, b'\0')}


def _checked(peek):
    pics = graphics(peek)
    got = hashlib.md5(b''.join(pics)).hexdigest()
    if got != GFX_MD5:
        raise ValueError('the explorers\' pictures are not the expected ones: %s' % got)
    return pics


def _load_map(path):
    from . import coloursheet as cs
    return cs.load(path) if os.path.exists(path) else {}


def colour_identity(peek):
    """What a colour map's keys mean and which graphics they belong to."""
    return dict(schema=1, game=NAME, engine=NAME, keys='picture:row v1', geometry=None,
                inputs={'graphics': hashlib.md5(b''.join(graphics(peek))).hexdigest()})


def recolour(nex, cmap):
    """A build of this engine with the colour map cmap: only the picture pages change (the game keeps its own pictures)."""
    banks = rc.banks(nex)
    k = ALT_PAGE // 2
    if k not in banks or k + 1 not in banks:
        raise ValueError('not a Quadrax sprite build')
    p = Patch(cmap={})
    if banks[k][ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(p.rom_code)] != p.rom_code:
        raise ValueError('unrecognised hooks')
    pics = _checked(rc.nex_peek(nex))
    old = banks[k][8192:] + banks[k + 1]
    outline = next((o for o in (True, False) if any(old[i:i + PICSIZE] == picture_data(pics, o)[i:i + PICSIZE] for i in
                                                    range(0, 8 * PICSIZE, PICSIZE))), None)
    if outline is None:                              # a painted build: the outline's own pixels tell
        outline = any(b & 15 == 2 or b >> 4 == 2 for b in old[:8 * PICSIZE])
    new = picture_data(pics, outline, cmap)
    out, changed = rc.splice(nex, {k: banks[k][:8192] + new[:8192], k + 1: new[8192:]})
    return out, {'banks changed': changed}


# ---------------------------------------------------------------------------------------------
# The build as a machine: alt ROM, patched memory, the Next's sprites
# ---------------------------------------------------------------------------------------------

class Model(hooklib.NextModel):
    """The Next as the hooks see it, plus the game's port reads from a queue and the picture pages in slot 5."""

    def __init__(self, sim, **kw):
        self.feed, self.outs, self.short, self.data, self.held, self.last_t = collections.deque(), [], 0, b'', None, 0
        self.pal = {}
        hooklib.NextModel.__init__(self, sim, **kw)

    def nextreg(self, reg, v):
        m = self.sim.memory
        if reg == 0x55:
            lo, hi = 0xA000, 0xC000                  # not-address: memory slot 5
            if self.held is None and v != 5:
                self.held = m[lo:hi]
            if v == 5:
                if self.held is not None:
                    m[lo:hi], self.held = self.held, None
            else:
                k = (v - PIC_PAGE) * 8192
                m[lo:hi] = list(self.data[k:k + 8192])
        elif reg == 0x41:
            self.pal[self.nr.get(0x40, 0)] = v
        elif reg == 0x39:
            self.last_t = self.now()
        hooklib.NextModel.nextreg(self, reg, v)

    def read_port(self, regs, port):
        if port in (hwaddr.PORT_NEXT_REG_SELECT, hwaddr.PORT_NEXT_REG_DATA):
            return hooklib.NextModel.read_port(self, regs, port)
        if self.feed:
            return self.feed.popleft()
        self.short += 1
        return 0xFF

    def write_port(self, regs, port, value, *x):
        if port & 1:
            hooklib.NextModel.write_port(self, regs, port, value, *x)
        else:
            self.outs.append((port & 0xFF, value))

    def pixels(self):
        """{(x, y): (sprite number, palette offset, pattern value)} of every visible sprite, the higher number in front."""
        out = {}
        for n, a in enumerate(self.attrs[:8]):
            if not a[3] & 0x80:
                continue
            if not (a[3] & 0x40 and a[4] & 0x80) or a[2] & 6 or a[4] & 0x3F:
                raise ValueError('not a plain 4-bit sprite: %s' % a)
            x0, y0, base = a[0] + (a[2] & 1) * 256 - 32, a[1] - 32, (a[3] & 63) * 256 + (128 if a[4] & 0x40 else 0)
            for y in range(16):
                for x in range(16):
                    b = self.pattern[base + 8 * y + (x >> 1)]
                    v = b & 15 if x & 1 else b >> 4
                    if v:
                        px, py = x0 + (15 - x if a[2] & 8 else x), y0 + y
                        if 0 <= px < 256 and 0 <= py < 192:
                            out[(px, py)] = (n, a[2] >> 4, v)
        return out


class Twin:
    """The build's machine from the original's memory and registers."""

    def __init__(self, patch, mem, regs, pics, patched=True):
        from .build import rom48
        from .simpool import machine  # noqa: F401  (one simulator class for every engine)
        from .sk import _rw_simulator
        rom = rom48()
        m = list(rom[:0x2000]) + list(patch.page if patched else rom[0x2000:hwaddr.BANK_SIZE]) + list(mem[hwaddr.SCREEN:0x10000])
        if patched:
            for a, _old, new in patch.sites:
                m[a:a + len(new)] = list(new)
        self.sim = _rw_simulator()(m, dict())
        self.mem, self.R = self.sim.memory, self.sim.registers
        self.R[:] = list(regs)[:len(self.R)]
        self.nx = Model(self.sim)
        self.waits, self.r_wait = 0, None            # r_wait: the R the original left its last wait with
        if patched:
            self.nx.data = patch.pages(pics)
            self.setup(patch)
        self.nx.outs.clear()

    def setup(self, patch):
        m, R = self.mem, self.R
        keep, save, org, code = m[:], list(R), patch.setup_call, patch.stub_extra
        m[org:org + len(code)] = list(code)
        R[12], R[24] = 0xBFF0, org                       # not-address: any stack outside the code
        m[0xBFF0], m[0xBFF1] = 0, 0                      # not-address: the return address, 0
        n = 0
        while R[24] != 0 and n < 400000:                 # not-address: the end marker
            self.sim.opcodes[m[R[24]]]()
            n += 1
        t = R[25]
        m[:] = keep
        R[:] = save
        R[25] = self.nx.t_last = t

    def run(self, stops, limit=60000000):
        """On to the next stop -> its address (None: not reached). A HALT is one interrupt (the handler is a bare RET)."""
        R, ops, m, n = self.R, self.sim.opcodes, self.mem, 0
        while True:
            pc = R[24]
            if m[pc] == 0x76:
                R[24], R[26] = (pc + 1) & 0xFFFF, 0
                R[15] = R[15] & 0x80 | (R[15] + 1) & 0x7F if self.r_wait is None else self.r_wait
                self.nx.real, self.nx.t_last = 0.0, R[25]    # the frame starts
                self.waits += 1
            else:
                ops[m[pc]]()
            n += 1
            if R[24] in stops:
                return R[24]
            if n > limit or R[24] == 0:
                return None


class _Rec:
    """The original's tracer, its port reads copied to the twin's queue."""

    def __init__(self, tr, h):
        self._tr, self._h = tr, h

    def __getattr__(self, k):
        return getattr(self._tr, k)

    def read_port(self, regs, port):
        v = self._tr.read_port(regs, port)
        if self._h.tw is not None:
            self._h.tw.nx.feed.append(v)
        return v


def _bits(a, b):
    """Pixels set in screen a and not in b."""
    out = set()
    for i in range(hwaddr.SCREEN_SIZE):
        d = a[i] & ~b[i]
        if d:
            y = (i >> 5 & 0xC0) | (i >> 8 & 7) | (i >> 2 & 0x38)
            out.update(((i & 31) * 8 + k, y) for k in range(8) if d >> (7 - k) & 1)
    return out


def _on(a, x, y):
    return a[(y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | x >> 3] >> (7 - (x & 7)) & 1


def _screen_diff(o, t, nx, rubbed):
    """Original screen against the build's with its sprites -> ([problems], figure ink pixels, cells, scenery kept). rubbed:
    every place an explorer has been since the level was drawn: there the original may have rubbed scenery out."""
    a, b = o[hwaddr.SCREEN:hwaddr.ATTR], t[hwaddr.SCREEN:hwaddr.ATTR]
    shown = nx.pixels()
    got, black = {p for p, v in shown.items() if v[2] != 2}, {p for p, v in shown.items() if v[2] == 2}
    rubbed |= got | black                                # black: the other explorer's ink may be under it
    want, kept, bad = set(), set(), []
    if a != b:
        want, kept = _bits(a, b), _bits(b, a)
    lost = want - got - black                            # under the other explorer's outline: hidden by design
    if lost:
        bad.append(('a figure pixel of the original has no sprite pixel', len(lost), sorted(lost)[:3]))
    over = [p for p in got if not _on(a, *p)]
    if over:
        bad.append(('a sprite pixel where the original shows none', len(over), sorted(over)[:3]))
    if kept - rubbed:
        bad.append(('scenery the original does not show', len(kept - rubbed), sorted(kept - rubbed)[:3]))
    return bad, len(want), {(x >> 3, y >> 3) for x, y in got}, len(kept)


def _state_diff(o, oR, t, tR, sites):
    """Registers and memory outside the screen's pixels and the patched bytes."""
    bad = ['register %d: original %02X, build %02X' % (i, oR[i], tR[i]) for i in CMP if oR[i] != tR[i]]
    sp = oR[12]
    pos = hwaddr.ATTR
    for a, b in sorted([(a, a + len(n)) for a, _o, n in sites] + [(sp - DEAD, sp)]) + [(0x10000, 0x10000)]:   # not-address: the end
        if o[pos:a] != t[pos:a]:
            k = next(i for i in range(pos, a) if o[i] != t[i])
            bad.append('memory %04X: original %02X, build %02X' % (k, o[k], t[k]))
            break
        pos = max(pos, b)
    return bad


# ---------------------------------------------------------------------------------------------
# The replay
# ---------------------------------------------------------------------------------------------

def verify(patch, rzx_path, stop=None, collect=0, progress=None, pics=None):
    """The recording on the original with the build in step. -> (Counter, examples[, states])."""
    from .simrun import play_rzx
    c = collections.Counter()
    ex = collections.defaultdict(list)
    STOPS = {PASS, BACK, CLEAR + 3}
    INTER, FIRSTS = set(INTERIORS), set(SEQUELS) | set(SEQUELS.values())
    WATCH = STOPS | INTER | FIRSTS | {CLEAR, WAIT + 2}
    ran = collections.Counter()
    states, seen = [], set()

    class H:
        def __init__(h):
            h.R = h.mem = h.tw = None
            h.frame, h.rubbed = 0, set()

        def on_sim(h, sim):
            c['segments'] += 1
            m = sim.memory
            h.R, h.mem, h.tw = sim.registers, m.m if hasattr(m, 'm') else m, None
            real = sim.set_tracer
            sim.set_tracer = lambda tr, *a, **k: real(_Rec(tr, h), *a, **k)

        def on_desync(h, *a):
            h.fail('replay desynchronised', a[:2])

        def on_frame(h, n):
            h.frame = n
            if progress and n % 1000 == 0:
                progress(n, c)

        def fail(h, k, info=()):
            c[k + '!'] += 1
            if len(ex[k]) < 5:
                ex[k].append((h.frame,) + tuple(info))

        def before(h, pc):
            if pc not in WATCH:
                return
            if pc == WAIT + 2 and h.tw is not None:
                h.tw.r_wait = h.R[15]                    # HALT counts R up as long as it waits
            if pc in FIRSTS:
                ran[pc] += 1
            if pc in INTER:
                h.fail('jump into a patched instruction', (hex(pc),))
            if pc == CLEAR and h.tw is None:             # the first level drawn: the build starts here, equal to the original
                h.tw = Twin(patch, h.mem, h.R, pics if pics is not None else graphics(h.mem.__getitem__))
            if pc == PASS and h.tw is None:
                h.join()
            elif pc in STOPS and h.tw is not None:
                h.step(pc)

        def join(h):
            """A recording that starts inside a level: the build from here, the explorers taken off its screen as the original
            would do it before the next picture."""
            h.tw = Twin(patch, h.mem, h.R, pics if pics is not None else graphics(h.mem.__getitem__))
            m, h.rubbed = h.tw.mem, set()
            for d in (DRAWN, DRAWN + 34):
                a = m[d] | m[d + 1] << 8
                for i in range(16):
                    for k in (0, 1):
                        m[a + k] &= ~m[d + 2 + 2 * i + k] & 0xFF
                    y = ((a >> 5 & 0xC0) | (a >> 8 & 7) | (a >> 2 & 0x38)) + 1
                    h.rubbed |= {((a & 31) * 8 + x, y - 1) for x in range(16)}
                    a = hwaddr.SCREEN | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | a & 31
            c['joined inside a level'] += 1

        def step(h, pc):
            tw, nx = h.tw, h.tw.nx
            waits = tw.waits
            got = tw.run(STOPS)
            if got != pc:
                h.fail('the build is at another point', (hex(pc), str(got)))
                h.tw = None                               # no step after this can be compared until the next level
                return
            if pc == PASS:
                if tw.waits != waits + 1:
                    h.fail('waits in a pass', (tw.waits - waits,))
                if nx.last_t > BEAM:
                    h.fail('a sprite set after the beam reached the picture', (int(nx.last_t),))
                c['worst T from the frame interrupt to the last sprite (report)'] = max(
                    c['worst T from the frame interrupt to the last sprite (report)'], int(nx.last_t))
            for k in _state_diff(h.mem, h.R, tw.mem, tw.R, patch.sites)[:3]:
                h.fail(k.split(':')[0].split(' ')[0] + ' differs', (hex(pc), k))
            if nx.feed or nx.short:
                h.fail('port reads differ', (len(nx.feed), nx.short))
                nx.feed.clear()
                nx.short = 0
            if nx.nr.get(7, 0) & 3:
                h.fail('speed not restored')
            if nx.held is not None:
                h.fail('the picture page is still in slot 5')
            if pc == CLEAR + 3:
                c['levels drawn'] += 1
                h.rubbed.clear()
                if nx.visible():
                    h.fail('sprites left shown on a new level')
                return
            bad, n, cells, kept = _screen_diff(h.mem, tw.mem, nx, h.rubbed)
            for k in bad:
                h.fail(k[0], k[1:])
            c['scenery pixels the original rubbed out, kept (report)'] = max(c['scenery pixels the original rubbed out, kept (report)'], kept)
            if pc == PASS:
                c['passes'] += 1
                c['figure pixels compared'] += n
                c['visible colour cells checked'] += len(cells)
                c['passes with %d explorers shown (report)' % (len(nx.visible()) // 2)] += 1
                for k in (0, 1):
                    if h.mem[BLANKS[k]]:
                        c['blanked by the game: explorer %d' % (k + 1)] += 1
                    adr = h.mem[SETOPS[k]] | h.mem[SETOPS[k] + 1] << 8
                    if adr in FIRST_PIC and h.mem[RECORDS[k] + 2] & 127 < FIRST_PIC[adr][1]:
                        seen.add(FIRST_PIC[adr][0] + (h.mem[RECORDS[k] + 2] & 127))
                    else:
                        h.fail('a picture outside the sets', (hex(adr), h.mem[RECORDS[k] + 2]))
                c['pictures of the 121 shown'] = len(seen)
                if collect and len(states) < collect and c['passes'] % 60 == 30:
                    states.append((list(h.R), list(h.mem)))
            else:
                a = h.R[0]
                c['level left, code %d' % a] += 1
                if a in (0, 4) and nx.visible():
                    h.fail('sprites left shown after the level', (a,))

    c['frames'] = play_rzx(rzx_path, H(), stop=stop)
    for a, first in SEQUELS.items():
        if abs(ran[first] - ran[a]) > 1:              # the replay may start or stop inside a site
            c['jump into a patched instruction!'] += 1
            ex['jump into a patched instruction'].append((hex(a), ran[a], ran[first]))
    ex['pictures'] = sorted(seen)
    return (c, dict(ex), states) if collect else (c, dict(ex))


# ---------------------------------------------------------------------------------------------
# Unit tests: every picture, both directions, against the original's own drawing
# ---------------------------------------------------------------------------------------------

def _load(tw, mem, regs, patch, patched):
    """A captured state into a machine, its screen empty and nothing drawn yet."""
    t = tw.R[25]
    tw.mem[hwaddr.SCREEN:] = mem[hwaddr.SCREEN:]
    tw.mem[hwaddr.SCREEN:hwaddr.ATTR] = [0] * hwaddr.SCREEN_SIZE
    if patched:
        for a, _o, new in patch.sites:
            tw.mem[a:a + len(new)] = list(new)
    for a in (DRAWN, DRAWN + 34):
        tw.mem[a:a + 34] = [0, 0x40] + [0] * 32          # the last pictures: none, at the first screen byte
    for k in (0, 1):
        tw.mem[BLANKS[k]] = 0
    for a in STONES:
        tw.mem[a] = 0
    tw.R[:] = regs
    tw.R[25] = tw.nx.t_last = t


STONES = (S('local.stone.one'), S('local.stone.two'))


def unit_tests(patch, states, neg=True, pics=None):
    """Every picture in both directions for each explorer, at places all over the screen, drawn by the original's own routine
    and shown by the build; the blinking; every speed; the ways out of a level with both explorers shown."""
    c = collections.Counter()

    def result(label, why):
        c[label + (' FAIL!' if why else ' ok')] += 1
        if why and c['  example'] < 4:
            c['  example'] += 1
            c['  %s: %s' % (label, why)] += 1
    if not states:
        return c
    regs, mem = states[0]
    pics = pics or graphics(mem.__getitem__)
    o, t = Twin(patch, mem, regs, pics, patched=False), Twin(patch, mem, regs, pics)
    total = len(pics)

    def put(tw, a, b, flash=(0, 0), speed=0):
        _load(tw, mem, regs, patch, tw is t)
        tw.R[24] = CALLER
        for k, (pic, d, x, y) in enumerate((a, b)):
            _n, adr, f = set_of(pic)
            r = RECORDS[k]
            tw.mem[r], tw.mem[r + 1], tw.mem[r + 2] = x, y, f | d
            tw.mem[SETOPS[k]], tw.mem[SETOPS[k] + 1] = adr & 255, adr >> 8
            tw.mem[BLANKS[k]] = flash[k]
        tw.nx.set_speed(speed)
        tw.nx.events.clear()
    ink_of = lambda nx, first: {p for p, v in nx.items() if v[0] in (first, first + 1) and v[2] != 2}
    for case in range(2 * total + 24):
        p1, p2 = case % total, (case * 7 + 3) % total
        a = (p1, 0x80 * (case // total & 1), (case * 13 + case // 8) % 241, (case * 29) % 161)
        b = (p2, 0x80 * (case % 3 == 0), (case * 31 + 120) % 241, (case * 17 + 80) % 161)
        flash = ((0, 0), (0xAF, 0), (0, 0xAF))[case % 3 if case >= 2 * total else 0]
        speed = case % 4
        put(o, a, b, flash)
        put(t, a, b, flash, speed)
        why = ''
        if o.run({PASS}, 200000) != PASS or t.run({PASS}, 200000) != PASS:
            why = 'did not return'
        else:
            nx = t.nx.pixels()
            shown = {p for p, v in nx.items() if v[2] != 2}
            black = {p for p, v in nx.items() if v[2] == 2}
            screen = _bits(o.mem[hwaddr.SCREEN:hwaddr.ATTR], [0] * hwaddr.SCREEN_SIZE)
            want2 = 0 if flash[1] else 2
            if shown | (screen & black) != screen | shown or not shown <= screen or not screen - shown <= black:
                why = 'pixels: pictures %d and %d, %s' % (p1, p2, sorted(shown ^ screen)[:3])
            elif len(t.nx.visible()) != (0 if flash[0] else 2) + want2:
                why = 'sprites shown'
            elif any(v[1] != (0 if v[0] >= 2 else 1) for v in nx.values()):
                why = 'colour'
            elif [i for i in CMP if o.R[i] != t.R[i]]:
                why = 'registers %s' % [i for i in CMP if o.R[i] != t.R[i]]
            elif t.nx.nr[7] & 3 != speed:
                why = 'speed'
            elif any(t.mem[hwaddr.SCREEN:hwaddr.ATTR]):
                why = 'the build draws on the screen'
        result('explorers', why)
        if case % 20:
            continue
        put(t, a, b, flash, speed)
        t.mem[hwaddr.SCREEN:hwaddr.ATTR] = [0xFF] * hwaddr.SCREEN_SIZE
        for d in (DRAWN, DRAWN + 34):
            t.mem[d + 2:d + 34] = [0xFF] * 32
        done = t.run({PASS}, 200000) == PASS
        result('scenery under the explorers kept', '' if done and set(t.mem[hwaddr.SCREEN:hwaddr.ATTR]) == {0xFF} else 'rubbed out')
        put(t, a, b, flash, speed)
        t.run({PASS}, 200000)
        for label, at, end in (('new level', CLEAR, CLEAR + 3), ('level done', DONE, None), ('to the menu', QUIT, None)):
            save = [(tw, tw.mem[:], list(tw.R)) for tw in (o, t)]
            t.nx.set_speed(speed)
            why = ''
            for tw in (o, t):
                sp = tw.R[12] - 6
                tw.mem[sp:sp + 6] = [0x34, 0x12] * 3     # not-address: return address of the test
                tw.R[12], tw.R[24] = sp, at
                tw.R[15] = 0x85
                if tw.run({end or 0x1234}, 20000) is None:  # not-address: the test's return address
                    why = 'did not return'
            if why:
                pass
            elif t.nx.visible():
                why = 'sprites left'
            elif [i for i in CMP if o.R[i] != t.R[i]]:
                why = 'registers %s' % [(i, o.R[i], t.R[i]) for i in CMP if o.R[i] != t.R[i]]
            elif t.nx.nr[7] & 3 != speed:
                why = 'speed'
            elif end is None and o.mem[hwaddr.SCREEN:hwaddr.ATTR] != t.mem[hwaddr.SCREEN:hwaddr.ATTR]:
                why = 'the pictures left on the screen differ'
            result(label, why)
            for (tw, m, r), attrs in zip(save, (None, True)):
                tt = tw.R[25]
                tw.mem[:] = m
                tw.R[:] = r
                tw.R[25] = tw.nx.t_last = tt
            put(t, a, b, flash, speed)
            t.run({PASS}, 200000)
    return c


def _broken(patch, sym, new, off=0):
    q = copy.copy(patch)
    a = patch.syms[sym] + off - 0x2000
    page = bytearray(patch.page)
    page[a:a + len(new)] = new
    q.page = bytes(page)
    return q


def _without(patch, addrs):
    q = copy.copy(patch)
    q.sites = [s if s[0] not in addrs else (s[0], s[1], s[1]) for s in patch.sites]
    return q


def negative_patches(patch):
    mirrored = copy.copy(patch)
    mirrored.pages = lambda pics: picture_data([bytes(_mirror(b) for b in p) for p in pics], patch.outline, patch.cmap)
    return [('the game still draws the explorers', _without(patch, STORES[4:])),
            ('the game still rubs them out', _without(patch, STORES[:4])),
            ('a blanked explorer still shown', _broken(patch, 'neg_bl', b'\0\0')),
            ('explorer 1 from explorer 2\'s record', _broken(patch, 'neg_e1', RECORDS[1].to_bytes(2, 'little'), 1)),
            ('pictures the wrong way round', mirrored),
            ('one picture on in the second set', _broken(patch, 'sets', b'\x09', 5)),
            ('R not handed back in play', _broken(patch, 'neg_r', b'\xF1\x18\x0C')),
            ('R not handed back at the level\'s end', _broken(patch, 'neg_lv', b'\x3E\x01\xED\x4F')),
            ('sprites not hidden on a new level', _without(patch, (CLEAR,))),
            ('pictures not left on the screen at the end', _broken(patch, 'paint', b'\xC9'))]


# ---------------------------------------------------------------------------------------------
# auto
# ---------------------------------------------------------------------------------------------

def build(z80, out, name, say=print):
    """The plain, the sprite and the options' builds with their boot checks. -> (ok, patch, toggles)"""
    from . import z80tonex as zt
    from .nextboot import check
    from skoolkit.snapshot import Snapshot
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    path = lambda end: os.path.join(str(out), name + end)
    plain = path('.nex')
    conv = zt.convert(str(z80), plain, TAIL, True, quiet=True, keep_printer_buffer=True)
    bad = check(plain, str(z80), None, (conv[1], conv[1] + len(conv[2])))
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    state = {'ok': not bad}

    def sprites(label, end, patch):
        zt.convert(str(z80), path(end), None, True, quiet=True, patch=patch)
        b = tailplace.boot_check(path(end), str(z80), patch)
        say('%-10s: %s  %s  boot %s' % (label, os.path.basename(path(end)), md5(path(end)), 'OK' if not b else 'MISMATCH %s' % str(b[:3])[:200]))
        state['ok'] = state['ok'] and not b
        return patch
    first = sprites('Sprites', '_sprites.nex', Patch())
    say(tailplace.line(first.tail_place))
    sprites('No outline', '_nooutline.nex', Patch(outline=False))
    toggles = dict(figoutline.toggle(name + '_nooutline.nex'))
    toggles.update(seethrough.toggle(name + '.nex'))            # the original's own drawing: the plain build
    opt = joystick.parse(JOY)
    with joystick.building(opt):
        sprites('Joystick', '_joystick.nex', Patch())
    bad = joystick.nex_check(path('_joystick.nex'), Snapshot.get(str(z80)).pc, opt)
    if bad:
        say('Joystick  : %s' % bad)
        state['ok'] = False
    toggles.update(joystick.toggle(name + '_joystick.nex', opt))
    with open(path('_outputs.json'), 'w') as f:
        json.dump({'default': name + '_sprites.nex', 'plain': name + '.nex', 'toggles': toggles}, f, indent=1)
    return state['ok'], first, toggles


def auto(a, z80, name, out, say):
    from skoolkit.snapshot import Snapshot
    say('Game      : %s' % name)
    say('Engine    : %s (the explorers\' stores as compares, sprites set after the game\'s own wait)' % NAME)
    ok, patch, _toggles = build(z80, out, name, say)
    say('Colours   : explorer 1 0x%02X, explorer 2 0x%02X; outline black' % BODY)
    start = [0] * hwaddr.SCREEN + list(Snapshot.get(str(z80)).ram(-1))
    pics = _checked(start.__getitem__)
    for r in list(a.rzx or []):
        quick = getattr(a, 'quick', None)
        c, ex, states = verify(patch, r, stop=quick, collect=2, pics=pics)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['passes'] or not c['figure pixels compared']:
            fails['no figure compared: nothing verified'] = 1
        u = unit_tests(patch, states, pics=pics)
        if not states or not u:
            fails['no unit case ran'] = 1
        fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
        caught = {}
        for nm, q in negative_patches(patch):
            hit = any(k.endswith('FAIL!') for k in unit_tests(q, states, neg=False, pics=pics))
            if not hit:
                hit = any(k.endswith('!') for k in verify(q, r, stop=min(quick or NEG_FRAMES, NEG_FRAMES), pics=pics)[0])
            caught[nm] = hit
        runchecks.negatives(runchecks.RUN, caught)
        missed = [nm for nm, hit in caught.items() if not hit]
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        say('Unit      : %s; negative controls: %d of %d caught' % (
            ', '.join('%s %d' % (k, v) for k, v in sorted(u.items()) if not k.startswith('  ')), len(caught) - len(missed), len(caught)))
        for k in sorted(u):
            if k.startswith('  ') and k != '  example':
                say('           %s' % k[:200])
        vc = visiblecheck.report(runchecks.RUN, VIS_METHOD, c['visible colour cells checked'], 0, 0, VIS_ZERO)
        if vc.get('status') == 'fail':
            fails['visible colour cells: %s' % vc.get('why')] = 1
        say('Visible   : method %s; cells checked %d; still a figure colour 0; original 0 (%s)' % (
            VIS_METHOD, c['visible colour cells checked'], VIS_ZERO))
        ok = ok and not fails
        say('Verify    : %s  %d frames, %d passes, %d figure pixels, %d levels drawn -> %s' % (
            os.path.basename(str(r)), c['frames'], c['passes'], c['figure pixels compared'], c['levels drawn'],
            'IDENTICAL' if not fails else 'FAILED %s' % fails))
        for k in sorted(c):
            if not k.endswith('!') and k not in ('frames', 'passes', 'figure pixels compared', 'levels drawn'):
                say('            %s: %d' % (k, c[k]))
        for k, v in ex.items():
            if k != 'pictures':
                say('            %s: %s' % (k, str(v)[:300]))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok


BEAM = 64 * 224                                      # not-address: T from the frame interrupt to the picture's first line
NEG_FRAMES = 3000                                    # not-address: frames of a negative control's replay
