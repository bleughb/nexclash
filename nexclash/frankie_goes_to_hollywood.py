"""Frankie Goes to Hollywood (Ocean, 1985, 48K): every figure of the rooms and of the mini-games as Next hardware sprites.

    python -m nexclash.frankie_goes_to_hollywood --start TAPE.z80 START.z80     the start state: the game's first instruction after its tape
    python -m nexclash.frankie_goes_to_hollywood START.z80 OUT.nex [--see-through] [--browser]

The game draws all its figures through one routine (local.figure.setup), into a hidden buffer that is then copied to the screen.
asm/frankie_goes_to_hollywood_hooks.asm says how the hooks take its place, games/frankie_goes_to_hollywood.md what was measured. The check runs the
hooks beside the original at every different pass of a recording: `Checker`."""
import argparse
import collections
import copy
import hashlib
import json
import os
import sys

from . import enginekit, figoutline, figpaint, hooklib, hwaddr, lookcheck, nextboot, runchecks, scenerypaint, sitetable, spritecheck, visiblecheck

RECORD = 'frankie_goes_to_hollywood'
GAME = 'Frankie Goes to Hollywood (48K)'
T = sitetable.load(RECORD)
S = T.site
START, STACK = S('start.entry'), 0x5FFE                  # not-address: the tape loader's stack at its jump into the game
FIGURE, REST, COPY, COPY_REST, ISR = S('plotter.entry'), S('local.plot.rest'), S('local.copy.entry'), S('local.copy.rest'), S('irq.handler')
ENDS = tuple(S('local.plot.end') + n for n in (0x0B, 0x10, 0x15))      # not-address: the three returns of the plotters' common end
HERO, CAT, BOMBER, UPPER, LOWER = S('local.pictures.hero'), S('local.pictures.cat'), S('local.pictures.bomber'), S('local.hero.upper'), S('local.hero.lower')
MISSILE, SHOTS, BURST = S('local.pictures.missile'), S('local.pictures.shots'), S('local.pictures.burst')
TUNE, GO, CHOICE = S('local.start.tune'), S('local.start.go'), S('local.start.choice')
LAST, OPEN, RECT, FRAME = S('local.dirty.last'), S('local.window.open'), S('local.window.rect'), S('local.window.frame')
TAIL_ADDR = 0x5A80                      # not-address: the screen's last colour rows, which the game clears before it reads any of the screen
HOOK_PAGE, HOOK_BANK, STORE_BANKS = 22, 11, (11, 12)     # not-address: the hooks' page and the finished patterns' (23 to 25)
STUB_BANK, STUB_AT = 10, 0x1000         # not-address: where z80tonex puts the set-up code
STORE_PAGES = (23, 24, 25)              # not-address: pages
CMP = (hooklib.SP,)                     # every other register is dead after both places: the whole recording ends the same with all of them scrambled there
VIEW = (0, 216, 16, 160)                # not-address: the game's picture on the screen
scenery_map = scenerypaint.ula_map
# painting (docs/COLOURS.md): the kinds of figure, by the picture table each is drawn from
TABLES = tuple((S('local.pictures.' + n), k) for n, k in (
    ('hero', 'hero'), ('cat', 'cat'), ('bomber', 'bomber'), ('missile', 'bomb'), ('gun', 'gun'), ('shots', 'shots'), ('burst', 'burst'), ('bird', 'bird'),
    ('symbols', 'symbols'), ('cross', 'cross'), ('heads', 'heads'), ('sight', 'sight'), ('talker', 'talkers'), ('second_talker', 'talkers')))
KINDS = tuple(dict.fromkeys(k for _a, k in TABLES))
KIND_OF, EDGED = dict(TABLES), ('hero', 'cat')          # EDGED: these have the dark dots; the others none until a paint file gives them an outline
BODY, INSIDE, OUTLINE = 1, 2, 3         # a paint file's numbers that stand for the game's own colour and for black
PAINTS = (None, 0x00, 0x00, 0xFF, 0xB6, 0xA0, 0xE0, 0xF0, 0xFC, 0x1C, 0x14, 0x1F, 0x03, 0xA2, 0xE7)        # not-address: RRRGGGBB. What 1 to 15 mean:
# the game's own colour for the figure, black, black, white, dark white, dark red, red, orange, yellow, green, dark green, cyan, blue, dark magenta, magenta
OWN_COLOURS = (0x000, 0x005, 0x140, 0x145, 0x028, 0x02D, 0x168, 0x16D)         # not-address: RRRGGGBBB, the ULA's eight without BRIGHT
COLOURS = 'docs/profiles/frankie_goes_to_hollywood_colours.json'        # no figure painted yet: the game's own colours
RECOLOUR = {'game': RECORD, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'roles': dict(made='the hooks turn the game\'s pictures into patterns in play', kinds=KINDS, body=BODY, inside=INSIDE, outline=OUTLINE),
            'note': 'only the "figures" section: the body, the enclosed dark dots and the outline of each kind; body 1 is the colour the game gives the figure '
                    '(the hero\'s goes by the room), inside 2 and outline 3 are black'}
JOBS = max(1, min(3, int(os.environ.get('NEXCLASH_WORKERS') or 3)))
PC, SP, CLOCK, IFF = 24, 12, 25, 26     # not-address: the simulator's registers
ALSO = 10                               # of the recording's different passes, each tenth is run painted too


def load_profile():
    return enginekit.load_profile(RECORD)


def is_frankie_goes_to_hollywood(snap):
    return T.accepts(snap)


def looks(rules=None, edge=True):
    """A paint file's "figures" section -> {kind: (body, inside, outline)}, 0 = see-through. The enclosed dark dots belong to the outline: a figure
    without one has them only where the file gives them a colour of their own. edge False: no figure has either."""
    out = {}
    for k in KINDS:
        v = dict(body=BODY, inside=INSIDE, outline=OUTLINE if k in EDGED else 0)
        v.update(figpaint.rule_for(rules or {}, k))
        dark = edge and (v['outline'] or v['inside'] != INSIDE)
        out[k] = v['body'], v['inside'] if dark else 0, v['outline'] if edge else 0
    return out


def rules_of(look):
    """looks() backwards"""
    return {k: dict(body=b, inside=i or INSIDE, outline=o) for k, (b, i, o) in look.items()}


def needs(b, i, o):
    """What a kind asks of the painted block: bit 0, the enclosed dark dots told from the outline; bit 1, other colours than places 1 and 2"""
    shade = lambda n: None if not n else n if n == BODY else PAINTS[n - 1]                  # noqa: E731
    return int(shade(i) != shade(o)) | 2 * (b != BODY or not {i, o} <= {INSIDE, OUTLINE})


class Patch(object):
    """The hooks and their places, for z80tonex.convert. edge False: the hero and the cat see-through, as the original's. rules: a paint file's
    "figures" section; only a build that needs it gets the asm's block `paint`."""
    name = RECORD
    uses_printer_buffer, altrom = False, None
    tail_addr, hook_page_data = TAIL_ADDR, b''

    def __init__(self, edge=True, profile=None, rules=None):
        hooks = (profile or load_profile())['hooks']
        self.syms = y = {k: int(v, 16) for k, v in hooks['syms'].items()}
        self.code, self.stub_extra, self.setup_call = bytearray.fromhex(hooks['hooks']), bytes.fromhex(hooks['setup']), y['setup']
        self.looks = looks(figpaint.check_rules(rules or {}), edge)
        self.painted = self.looks not in (looks(), looks(edge=False))
        self.code[y['v_solid'] - y['hooks_org']] = int(self.looks != looks(edge=False))
        if self.painted:
            self.paint(bytes.fromhex(hooks['paint']), bytes.fromhex(hooks['paint_setup']))
        self.slot1 = (HOOK_PAGE, y['regblock'])
        self.sites = [(FIGURE, 3, y['f_fig'], 0xC3), (COPY, 3, y['f_copy'], 0xC3), (ISR, 3, y['i_wrap'], 0xC3), (TUNE, 3, y['f_pad'], 0xCD)]      # JP, or CALL

    def paint(self, block, setup):
        """The painted block, its tables and the places that go to it"""
        y, code, extra = self.syms, self.code, bytearray(self.stub_extra + setup)
        code += bytes(0x2000 - len(code))

        def put(where, at, data):
            where[at:at + len(data)] = data
        at = lambda name: y[name] - y['hooks_org']                              # noqa: E731
        call = lambda name: b'\xcd' + y[name].to_bytes(2, 'little')             # noqa: E731
        put(code, at('paint'), block)
        put(code, at('pt_kind'), call('q_kind') + b'\0')
        put(code, at('pt_room'), call('q_room'))
        put(code, at('pt_pack'), call('q_pack'))
        put(code, at('pt_wide'), call('q_wide'))
        put(code, at('pt_same'), b'\xc3' + call('q_same')[1:])
        rows = [self.looks[k] for k in KINDS] + [(BODY, 0, 0)]                  # the last: a table no kind has, as the game draws it
        put(code, at('QKINDS'), b''.join(bytes(v + (needs(*v),)) for v in rows))
        place = lambda i: y['QKINDS'] + 4 * i & 255                             # noqa: E731
        put(code, at('QTABS'), b''.join(a.to_bytes(2, 'little') + bytes([place(KINDS.index(k))]) for a, k in TABLES) + bytes([place(len(KINDS))]))
        put(extra, y['pt_cols'] - y['setup'], call('q_cols') + b'\0')
        self.stub_extra = bytes(extra)

    @property
    def page(self):
        """What 0x2000-0x3FFF shows in play"""
        return bytes(self.code).ljust(0x2000, b'\0')

    @property
    def extra_banks(self):
        return {HOOK_BANK: bytes(self.code).ljust(hwaddr.BANK_SIZE, b'\0'), STORE_BANKS[1]: bytes(hwaddr.BANK_SIZE)}

    def apply(self, snap):
        if not is_frankie_goes_to_hollywood(snap):
            raise ValueError('not this release of the game')
        for a, n, to, op in self.sites:
            bank = {1: 5, 2: 2, 3: 0}[a // hwaddr.BANK_SIZE]
            page = bytearray(snap.banks[bank])
            page[a % hwaddr.BANK_SIZE:a % hwaddr.BANK_SIZE + n] = bytes([op, to & 255, to >> 8])
            snap.banks[bank] = bytes(page)


# ---- painting: the patterns are made in play, so a paint file gives each kind the colours of its parts (docs/COLOURS.md) ----------------

def figure_rules():
    """The "figures" section of the build's paint file (NEXCLASH_COLOURS, or COLOURS), None without one"""
    from .recolour import build_colours_path
    with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), build_colours_path(COLOURS)), encoding='utf-8') as f:
        return json.load(f).get(figpaint.SECTION)


def _own_build(nex):
    """A sprite build of this version -> (its banks, its looks); ValueError for any other file"""
    from . import recolour as rc
    have, y = rc.banks(nex), Patch().syms
    hook, at = have.get(HOOK_BANK, b''), lambda name: y[name] - y['hooks_org']
    if not hook or STUB_BANK not in have:
        raise ValueError('no hooks in this .nex')
    if hook[at('pt_kind')] == 0xCD:     # not-address: CALL q_kind
        look = {k: tuple(hook[at('QKINDS') + 4 * i:at('QKINDS') + 4 * i + 3]) for i, k in enumerate(KINDS)}
    else:
        look = looks(edge=bool(hook[at('v_solid')]))
    p = Patch(rules=rules_of(look))
    if bytes(hook) != p.extra_banks[HOOK_BANK] or bytes(have[STUB_BANK][STUB_AT:STUB_AT + len(p.stub_extra)]) != p.stub_extra:
        raise ValueError('not a sprite build of Frankie Goes to Hollywood of this version')
    return have, look


def _painted(nex, have, look):
    """The build with these looks -> (.nex bytes, banks changed): the hooks' bank and the set-up code, nothing else"""
    from . import recolour as rc
    p, stub = Patch(rules=rules_of(look)), bytearray(have[STUB_BANK])
    longest = len(Patch(rules={'hero': {'body': 15}}).stub_extra)
    stub[STUB_AT:STUB_AT + longest] = p.stub_extra.ljust(longest, b'\0')
    return rc.splice(nex, {HOOK_BANK: p.extra_banks[HOOK_BANK], STUB_BANK: bytes(stub)})


def dress_figures(nex, rules):
    """A paint file's "figures" section on a built sprite .nex: what it does not name stays as the build has it"""
    if any(':' in k for k in rules):
        raise ValueError('figures: a whole kind takes a colour here, one picture cannot')
    have, look = _own_build(nex)
    now = rules_of(look)
    for k in KINDS:
        now[k].update(figpaint.rule_for(rules, k))
    return _painted(nex, have, looks(now))[0]


def recolour(nex, cmap):
    """The build with no figure painted: the map holds only the "figures" section, which dress_figures then puts on it"""
    have, _look = _own_build(nex)
    if cmap:
        raise ValueError('Frankie Goes to Hollywood: only the "figures" section can be painted')
    out, changed = _painted(nex, have, looks())
    return out, {'banks changed': changed}


def colour_identity(peek):
    """What a paint file's names mean: the kinds and their picture tables, in the game whose unpatched named bytes these are"""
    hooked, d = {FIGURE, COPY, ISR, TUNE}, hashlib.md5()
    for k in sorted(T.sites):
        if T.expected(k) and S(k) not in hooked:
            d.update(bytes(peek(S(k) + i) for i in range(len(T.expected(k)))))
    d.update(json.dumps(TABLES).encode())
    return {'schema': 1, 'game': RECORD, 'engine': RECORD, 'keys': 'figure kind: body, inside, outline', 'inputs': d.hexdigest(), 'geometry': None}


def start_state(tape_z80, out):
    """The state tap2sna.py leaves (the tape's last block just read) -> the loader's own code run to the game's first instruction."""
    from skoolkit.simulator import Simulator
    from skoolkit.simutils import from_snapshot
    from skoolkit.snapshot import Snapshot, write_snapshot

    class Quiet(object):
        def read_port(self, registers, port):
            return 0xBF if not port & 1 else 0xFF

        def write_port(self, registers, port, value, *_):
            pass
    sim = from_snapshot(Simulator, Snapshot.get(tape_z80), config={'int_active': 0})
    sim.set_tracer(Quiet())
    r, m, ops = sim.registers, sim.memory, sim.opcodes
    for _ in range(2000000):            # not-address: instructions; about 88,000 are run
        if r[PC] == START:
            break
        ops[m[r[PC]]]()
    else:
        raise ValueError('the loader does not reach the game')
    write_snapshot(out, list(m[hwaddr.SCREEN:0x10000]), ['pc=%d' % START, 'sp=%d' % r[SP], 'i=%d' % r[14], 'iy=%d' % (hwaddr.SYSVARS + 0x3A)],
                   ['border=0', 'im=1', 'iff=0'])


# ---- what a figure should look like, from the game's own data ------------------------------------------------------------------------

Figure = collections.namedtuple('Figure', 'x y w h image table colour look lower before cells rect')
OWN_LOOKS = looks()


def figure_at(regs, peek, look=OWN_LOOKS):
    """The figure the registers at the plotters' entry stand for. cells: what the game's map says of each cell it may touch."""
    word = lambda a: peek(a) | peek(a + 1) << 8                               # noqa: E731
    sp = regs[SP]
    rec, back = word(sp) - 2, word(sp + 4)
    x, y, w, h = peek(rec), peek(rec + 1), regs[3], regs[2]
    table, cell = word(rec + 6), regs[20] << 8 | regs[21]
    cells = tuple(tuple(not peek(cell + 2 * c + 56 * r & 0xFFFF) & 0x80 for c in range(-1, 5)) for r in range(-1, (h + 7 >> 3) + 2))
    before = bool(back < FRAME + 3 and peek(OPEN))
    return Figure(x, y, w, h, regs[4] << 8 | regs[5], table, regs[19] & 7, look.get(KIND_OF.get(table), (BODY, 0, 0)), rec == LOWER, before, cells,
                  tuple(peek(RECT + i) for i in range(4)) if before else None)


def dots_of(f, peek):
    """-> {(screen x, line): (colour, is it the figure's own dot)}, cut to what is seen"""
    n = f.w + 7 >> 3
    ink = {(c, r) for r in range(f.h) for c in range(8 * n) if peek(f.image + r * n + (c >> 3)) >> (7 - (c & 7)) & 1}
    body, inside, outline = (n and (OWN_COLOURS[f.colour] if n == BODY else PAINTS[n - 1] << 1 | bool(PAINTS[n - 1] & 3)) for n in f.look)
    look = dict.fromkeys(ink, (body, True))
    if any(f.look[1:]):
        ring = {(c + a, r + b) for c, r in ink for a in (-1, 0, 1) for b in (-1, 0, 1)} - ink
        rim = [(c, r) for c in range(-1, 8 * n + 1) for r in range(-1, f.h + 1) if c in (-1, 8 * n) or r in (-1, f.h)]
        out = set()
        while rim and f.look[1] != f.look[2]:   # from the rim through every dot that is not the figure's
            c, r = rim.pop()
            if (c, r) not in out and (c, r) not in ink and -1 <= c <= 8 * n and -1 <= r <= f.h:
                out.add((c, r))
                rim += (c - 1, r), (c + 1, r), (c, r - 1), (c, r + 1)
        for c, r in ring:
            part = 2 if (c, r) in out else 1
            if f.look[part] and not (f.lower and r < 0):
                look[c, r] = (inside, outline)[part - 1], False
    out = {}
    for (c, r), v in look.items():
        x, y = f.x + c, f.y + r
        cx, cy = x >> 3, y >> 3
        if not (VIEW[0] <= x - 40 < VIEW[1] and VIEW[2] <= y < VIEW[3]) or not f.cells[cy - (f.y >> 3) + 1][cx - (f.x >> 3) + 1]:
            continue
        if f.rect:
            left, right, top, bottom = f.rect[0] - 1, f.rect[1] + 1, f.rect[2] - 1, f.rect[3] + 1
            if left <= cx <= right and top <= cy <= bottom and (cx in (left, right) or cy in (top, bottom)):
                continue
        out[x - 40, y] = v
    return out


def picture_of(figures, peek):
    """The figures of a pass, the first drawn in front -> {(x, y): (colour, own dot)}, and which of them show"""
    out, shown = {}, []
    for i, f in enumerate(figures):
        d = dots_of(f, peek)
        if d:
            shown.append(i)
        for k, v in d.items():
            out.setdefault(k, v)
    return out, shown


# ---- the hooks beside it -------------------------------------------------------------------------------------------------------------

class Next(hooklib.NextModel):
    """The shared model with the pages of slot 0: the ROM, or the finished patterns'."""

    def __init__(self, sim, **k):
        self.pages, self.low = {p: [0] * 0x2000 for p in STORE_PAGES}, 0xFF
        self.rom = [0] * 0x2000
        self.palette, self.at, self.half = [None] * 256, 0, None                 # nine bits a colour, as the set-up code leaves them
        hooklib.NextModel.__init__(self, sim, **k)

    pad = 0xFF

    def read_port(self, regs, port):
        return self.pad if port & 0xFF == 0x1F else hooklib.NextModel.read_port(self, regs, port)

    def nextreg(self, reg, v):
        if reg == 0x50 and v != self.low:
            m = self.sim.memory
            if self.low != 0xFF:
                self.pages[self.low] = m[0:0x2000]
            m[0:0x2000] = self.pages[v] if v != 0xFF else self.rom
            self.low = v
        if reg == 0x40:
            self.at, self.half = v, None
        elif reg in (0x41, 0x44) and self.nr.get(0x43) == 0x20:                  # not-address: the sprites' first palette
            if reg == 0x44 and self.half is None:
                self.half = v
            else:
                self.palette[self.at] = v << 1 | bool(v & 3) if reg == 0x41 else self.half << 1 | v & 1
                self.at, self.half = self.at + 1 & 255, None
        if 0x75 <= reg <= 0x79:         # an attribute, then the next sprite
            self._attr(self.aidx, reg - 0x75, v)
            self.aidx = self.aidx + 1 & 127
        hooklib.NextModel.nextreg(self, reg, v)

    def picture(self):
        """What the sprites show in their window, the lower number in front -> {(x, y): place in the palette}"""
        out = {}
        for a in self.attrs:
            if not a[3] & 0x80:
                continue
            x0, y0 = a[0] | (a[2] & 1) << 8, a[1]
            at = ((a[3] & 63) * 2 + (a[4] >> 6 & 1)) * 128
            for i in range(128):
                b = self.pattern[at + i]
                if b:
                    y = y0 + (i >> 3) - 32
                    for v, c in ((b >> 4, 0), (b & 15, 1)):
                        x = (x0 + 2 * (i & 7) + c & 0x1FF) - 32
                        if v and VIEW[0] <= x < VIEW[1] and VIEW[2] <= y < VIEW[3]:
                            out.setdefault((x, y), a[2] & 0xF0 | v)
        return out


class Checker(object):
    def __init__(self, patch, speed=0, fast=8.0):
        from .sk import rw_simulator
        self.patch, self.y = patch, patch.syms
        self.sim = rw_simulator()([0] * 65536, {'SP': 0xDAF0})     # not-address: any stack
        self.m, self.R = self.sim.memory, self.sim.registers
        self.nm = Next(self.sim, speed=speed, fast=fast)
        self.org = self.y['hooks_org']
        self.fresh()
        self.m[self.y['setup']:self.y['setup'] + len(patch.stub_extra)] = list(patch.stub_extra)
        self.m[0x8000:0x8002], self.R[SP], self.R[PC] = [0, 0], 0x8000, self.y['setup']        # not-address: any stack, a return to 0
        while self.R[PC]:
            self.sim.opcodes[self.m[self.R[PC]]]()
        self.c, self.ex = collections.Counter(), {}
        self.passes, self.own = spritecheck.Passes(), lookcheck.Own()
        self.frame, self.speed = 0, speed

    def fresh(self):
        self.m[self.org:self.org + 0x2000] = list(bytes(self.patch.code).ljust(0x2000, b'\0'))

    def fail(self, what, info=''):
        self.c[what + '!'] += 1
        self.ex.setdefault(what, (self.frame, info))

    def run(self, at, sp, back, irq=None, limit=400000):
        """From a hook to its return -> its time in T at 3.5 MHz. irq: after so many instructions the game's interrupt comes."""
        r, m, ops, nm, n = self.R, self.m, self.sim.opcodes, self.nm, 0
        r[SP], r[PC], t, left = sp, at, nm.now(), None
        while r[PC] != back:
            if left and r[PC] == left[0] and r[SP] == left[1]:
                if left[2] == 3 and nm.nr[7] != 3:
                    self.fail('28 MHz is not put back after an interrupt', hex(left[0]))
                left = None
            ops[m[r[PC]]]()
            n += 1
            if irq is not None and n >= irq and r[IFF]:
                irq, left = None, (r[PC], r[SP], nm.nr[7])
                s = r[SP] = r[SP] - 2 & 0xFFFF
                m[s], m[s + 1], r[PC], r[IFF] = r[PC] & 255, r[PC] >> 8, ISR, 0
            if n > limit:
                self.fail('a hook does not come back', hex(r[PC]))
                break
        self.n = n
        if nm.nr[7] != self.speed or m[self.y['v_in']] or m[self.y['v_tur']] or nm.low != 0xFF:
            self.fail('the speed or the ROM is not put back')
        for k in [k for k in nm.c if k.endswith('!')]:
            self.fail(k[:-1])
            del nm.c[k]
        return nm.now() - t

    def one(self, regs, stack, before, after, irq=None):
        """One figure: registers and the stack's six bytes at the plotters' entry; LAST before and after the original."""
        m, r, sp = self.m, self.R, regs[SP]
        r[:29] = list(regs[:29])
        r[CLOCK] = self.nm.t_last = 0
        m[sp:sp + 6] = list(stack)
        m[LAST] = before
        rec, back = (stack[0] | stack[1] << 8) - 2, stack[4] | stack[5] << 8
        was = m[hwaddr.SCREEN:]
        t = self.run(self.y['f_fig'], sp, back, irq)
        want = was[:]
        want[rec + 2 - hwaddr.SCREEN], want[rec + 3 - hwaddr.SCREEN], want[LAST - hwaddr.SCREEN] = regs[3], regs[2], after
        if irq is None and m[hwaddr.SCREEN:] != want:
            self.fail('memory differs', [hex(i + hwaddr.SCREEN) for i, (a, b) in enumerate(zip(m[hwaddr.SCREEN:], want)) if a != b][:6])
        if r[SP] != (sp + 6 & 0xFFFF):
            self.fail('the stack is not put back')
        return t

    def copied(self, sp=0xDAFE):                                              # not-address: a stack in the game's own area
        """The copier's hook with nothing to copy: the sprites change over"""
        m, r = self.m, self.R
        m[sp], m[sp + 1] = 0x1F, 0x82   # not-address: any return
        m[LAST], m[LAST + 1] = 0xEE, 0xFF                                       # not-address: no row has changed
        r[CLOCK] = self.nm.t_last = 0
        return self.run(self.y['f_copy'], sp, 0x821F)                           # not-address: the same return

    def one_pass(self, calls, ram, screen=True):
        """calls: [(registers, stack, LAST before, after, T of the original or None)], ram: the game's 48K at the copy. The hooks draw the pass;
        their picture has to be the one the game's own data asks for, and each of its dots lit in the game's buffer."""
        m, peek = self.m, ram.__getitem__
        m[hwaddr.SCREEN:0x10000] = list(ram[hwaddr.SCREEN:])
        for a, n, to, op in self.patch.sites:
            if a != TUNE:                       # in play the buffer is there
                m[a:a + n] = [op, to & 255, to >> 8]
        view = bytearray(ram)
        figs = []
        for regs, stack, *_ in calls:
            view[regs[SP]:regs[SP] + 6] = bytes(stack)
            figs.append(figure_at(regs, view.__getitem__, self.patch.looks))
        have = []
        for i, (regs, stack, before, after, t) in enumerate(calls):
            used = m[self.y['v_next']]
            took = self.one(regs, stack, before, after)
            if m[self.y['v_next']] > used:
                have.append(i)
            if t is not None:
                self.c['T original'] += t
                self.c['T build'] += int(took)
        self.copied()
        dots, shown = picture_of(figs, peek)
        places, want = self.nm.picture(), {k: v for k, (v, _own) in dots.items()}
        got = {k: self.nm.palette[v] if self.nm.palette[v] is not None else -1 for k, v in places.items()}       # -1: a place nobody filled
        self.c['passes'] += 1
        self.c['figures'] += len(calls)
        self.c['dots'] += len(want)
        self.c['cells'] += len({(x >> 3, y >> 3) for x, y in want})
        if got != want:
            bad = sorted(k for k in {**got, **want} if got.get(k) != want.get(k))
            self.fail('the picture differs', (len(bad), bad[0], got.get(bad[0]), want.get(bad[0]), figs[-1]))
        self.passes.add(self.frame, shown, have)
        if screen:
            lit = lambda x, y: ram[0xEC00 + (y >> 3 << 8 | (y & 7) << 5) + (x + 40 >> 3)] >> (7 - (x & 7)) & 1      # noqa: E731  # not-address: the game's buffer
            ink = {k for k, (_v, own) in dots.items() if own}
            dark = [k for k in ink if not lit(*k)]
            if dark:
                self.fail('a dot the original does not light', dark[:3])
            if not self.patch.painted:
                self.own.add(self.frame, 'figures', {k for k, v in places.items() if v & 15 == BODY}, ink - set(dark))
        return got


def walk(patch, rzx, stop=None, part=(0, 1), collect=0, progress=None, also=None):
    """The recording replayed; every pass that is not like one before is run through the hooks. part (i, n): only every n-th of them.
    also: a painted patch, run at every ALSO-th of those."""
    from . import designsim
    chk, seen, calls, state = Checker(patch), set(), [], {'t': None}
    chk.states, two = [], also and Checker(also)

    def hit(n, q):
        pc = q.reg('pc')
        r = [int(v) for v in q.R]
        ram = q.mem
        at = lambda a: int(ram[{1: 0x14000, 2: 0x8000, 3: 0}[a >> 14] + (a & 0x3FFF)])     # noqa: E731  # not-address: the banks in the machine's block
        if pc == FIGURE:
            sp = r[SP]
            calls.append([r, bytes(at(sp + i) for i in range(6)), at(LAST), None, None, figure_at(r, at)])
            state['t'] = (n, r[CLOCK])
        elif pc in ENDS:
            if calls:
                calls[-1][3] = at(LAST)
                calls[-1][4] = r[CLOCK] - state['t'][1] + (11 if pc == ENDS[1] else 10) if state['t'][0] == n else None      # not-address: T of the RET
        elif calls:
            key = tuple(c[5] for c in calls) + tuple((c[2], c[3]) for c in calls)
            chk.c['all passes'] += 1
            chk.c['all figures'] += len(calls)
            if key not in seen:
                seen.add(key)
                chk.c['different passes'] += 1
                if (len(seen) - 1) % part[1] == part[0]:
                    chk.frame = n
                    whole = b'\0' * 0x4000 + bytes(ram[0x14000:0x18000]) + bytes(ram[0x8000:0xC000]) + bytes(ram[0:0x4000])     # not-address: the same
                    chk.one_pass([c[:5] for c in calls], whole)
                    if two and (len(seen) - 1) // part[1] % ALSO == 0:
                        two.frame = n
                        two.one_pass([c[:5] for c in calls], whole)
                    if len(chk.states) < collect:
                        chk.states.append(([c[:5] for c in calls], whole))
            del calls[:]
        return False

    def each(n, _m):
        chk.c['frames'] = n
        if progress and not n % 10000:          # not-address: frames
            progress(n, chk.c)
    _m, _n, err = designsim.walk(rzx, [FIGURE, COPY] + list(ENDS), hit, each=each, last=stop)
    if err:
        chk.fail('the replay stopped', err)
    if two:
        chk.c.update({'painted: ' + k: v for k, v in two.c.items() if k in ('passes', 'figures', 'dots') or k.endswith('!')})
        chk.ex.update({'painted: ' + k: v for k, v in two.ex.items()})
    chk.sim = chk.nm = chk.m = chk.R = None
    return chk


def _walk(work):
    chk = walk(*work)
    return chk.c, chk.ex, chk.states, chk.passes, chk.own


def verify(patch, rzx, stop=None, collect=0, progress=None, also=None):
    """-> (counts, examples) or with `collect` the states too. JOBS processes, each with its share of the different passes."""
    import multiprocessing
    jobs = JOBS if stop is None or stop > 3000 else 1                            # not-address: frames
    work = [(patch, str(rzx), stop, (i, jobs), collect, None, also) for i in range(jobs)]
    if jobs == 1:
        parts = [_walk(work[0])]
    else:
        with multiprocessing.get_context('fork' if 'fork' in multiprocessing.get_all_start_methods() else 'spawn').Pool(jobs) as pool:
            parts = pool.map(_walk, work, 1)
    c, ex, states, passes, own = parts[0]
    alike = {k: c[k] for k in ('all passes', 'all figures', 'different passes', 'frames')}
    for d, e, s, p, o in parts[1:]:
        c.update(d)
        for k, v in e.items():
            ex.setdefault(k, v)
        states += s
        passes.passes, passes.figures, passes.without, passes.lost = (getattr(passes, k) + getattr(p, k) for k in ('passes', 'figures', 'without', 'lost'))
        passes.first = passes.first or p.first
        own.figures += o.figures
        own.first = own.first or o.first
        for k, v in o.wrong.items():
            own.wrong[k] = own.wrong.get(k, 0) + v
    c.update({k: v - c[k] for k, v in alike.items()})                           # every part counts all of these
    verify.passes, verify.own = passes, own
    return (c, ex, states) if collect else (c, ex)


def hook_times(c):
    """(T of the original's plotters, T of the build's hook) over the passes compared"""
    return c['T original'], c['T build']


# ---- what the recording does not reach -----------------------------------------------------------------------------------------------

def _state(ram, x, y, table, picture=0, frame=0, colour=5, hidden=(), rect=None, record=None, back=None, tall=None):
    """A figure put anywhere: -> (call, the 48K). hidden: cells (column, row) the map says are not seen."""
    ram, record = bytearray(ram), UPPER if record is None else record
    word = lambda a: ram[a] | ram[a + 1] << 8                                   # noqa: E731
    p = word(table + 2 * picture)
    w, h, image = ram[p + 2], tall or ram[p + 3], word(p + 4 + 2 * frame)
    for i, v in enumerate((x, y, w, h, picture, frame, table & 255, table >> 8)):
        ram[record + i] = v
    cells = 0x7000                      # not-address: any free 28 x 32 map for the case
    ram[cells - 0x200:cells + 56 * 40] = bytes(0x200 + 56 * 40)
    for cx, cy in hidden:
        ram[cells + 2 * cx + 56 * cy] = 0x80
    ram[OPEN] = int(rect is not None)
    if rect:
        ram[RECT:RECT + 4] = bytes(rect)
    back = back or FRAME - 9            # not-address: a call before the window's frame
    stack = bytes([record + 2 & 255, record + 2 >> 8, y * 32 & 255, 0xEB + (y >> 3), back & 255, back >> 8])     # not-address: the buffer's place
    cell = cells + 2 * (x >> 3) + 56 * (y >> 3)
    regs = [0] * 29
    regs[2], regs[3], regs[4], regs[5], regs[SP], regs[16], regs[19], regs[20], regs[21], regs[IFF] = h, w, image >> 8, image & 255, 0xDAF6, x & 7, colour, cell >> 8, cell & 255, 1     # not-address: a stack in the game's own area
    regs[14], regs[27] = 0xDF, 2        # not-address: I, IM
    last = 0xEC + (y + h - 1 >> 3)      # not-address: the buffer's first row
    last = 0xFF if last > 0xFF else last
    return (regs, stack, 0xEE, max(0xEE, last), None), bytes(ram)


def unit_tests(patch, ram, enough=None):
    """ram: a 48K of the game in play. -> counts; a key ending in '!' is a failure."""
    chk = Checker(patch)
    word = lambda a: ram[a] | ram[a + 1] << 8                                   # noqa: E731

    def case(*a, **k):
        call, mem = _state(ram, *a, **k)
        chk.one_pass([call], mem, screen=False)
        chk.c['unit cases'] += 1
        return enough and sum(v for q, v in chk.c.items() if q.endswith('!')) >= enough
    ends = [word(HERO + 2 * i) for i in range(11)] + [HERO + 0x6A]              # not-address: the hero's pictures, and where they end
    pictures = [(HERO, i, f) for i in range(11) for f in range((ends[i + 1] - ends[i] - 4) // 2)] + [(CAT, 0, f) for f in range(4)]
    chk.c['pictures with an edge'] = len(pictures)
    plain = [t for t, k in TABLES if k not in EDGED]
    heads = S('local.pictures.heads')
    for i, (t, p, f) in enumerate(pictures):    # every edged picture: all seen, cut in cells, at the picture's rim
        lower = t == HERO and p == 4
        for x, y, hide in ((100 + i % 8, 60 + i % 5, ()), (97 + i % 8, 57 + i % 8, ((13, 8), (14, 9), (12, 10), (15, 7))),
                           (33 + i % 11, 10 + i % 7, ()), (248 - i % 5, 130 + i % 9, ((31, 17),))):
            if case(x, y, t, p, f, colour=i % 8, hidden=hide, record=LOWER if lower else UPPER):
                return chk.c, chk.ex
    for t in plain:
        for x in range(8):
            tall = 2 + 3 * x if t == heads else None        # the rising heads: any height
            if case(96 + x, 64 + x, t, colour=7 - x, hidden=((12, 9), (14, 8)), tall=tall) or case(38 + x, 12 + x, t, tall=tall) or case(250 - x, 150 + x, t, tall=tall):
                return chk.c, chk.ex
    for back in (FRAME - 9, FRAME + 0x18):      # not-address: a window's frame over the figure, drawn after it and before it
        for x, y in ((100, 60), (83, 90), (120, 44)):
            for t in (HERO, BOMBER):
                if case(x, y, t, rect=(13, 18, 8, 12), back=back):
                    return chk.c, chk.ex
    # three kinds draw the blasts from the same pictures; and a dot of the burst lies beyond its width, beside a covered cell
    for t in (MISSILE, SHOTS, BURST, SHOTS, MISSILE, BURST):
        if case(100, 60, t, 1):
            return chk.c, chk.ex
    # (unpainted, at x & 7 = 5 or 6 that dot shows over the cell: games/frankie_goes_to_hollywood.md; the recording has 2 and 4 alone)
    for x in range(200, 208) if patch.painted else (202, 204):      # not-address: places across
        if case(x, 56, BURST, 0, 1, hidden=[((x + 12) // 8, r) for r in range(6, 10)]):
            return chk.c, chk.ex
    # a pass of many figures, in the order they are drawn: the first in front; then none
    calls, mem, r = [], ram, 0x7C00             # not-address: records for the case
    for i in range(9):
        call, mem = _state(mem, 90 + 5 * i, 50 + 3 * i, HERO if i % 3 else BOMBER, 1 if i % 3 else 0, 0, colour=i % 8, record=r + 16 * i)
        calls.append(call)
    chk.one_pass(calls, mem, screen=False)
    chk.copied()
    if chk.nm.visible():
        chk.fail('sprites of the pass before stay')
    chk.c['unit cases'] += 2
    # no room for one more: the game draws it, with its registers and stack as they were
    m, y_ = chk.m, chk.y
    (regs, stack, _b, _a, _t), mem = _state(ram, 100, 60, HERO)
    for at, v in ((y_['v_next'], 57), (None, 61), (None, 0)):   # not-address: sprites in use, heights the buffers do not hold
        chk.fresh()
        r = list(regs)
        if at:
            m[at] = v
        else:
            r[2] = v
        sp = r[SP]
        m[hwaddr.SCREEN:0x10000] = list(mem[hwaddr.SCREEN:])
        m[sp:sp + 6] = list(stack)
        chk.R[:29] = r
        chk.run(y_['f_fig'], sp, REST)
        rec = stack[0] | stack[1] << 8
        if [chk.R[i] for i in (2, 3, 4, 5, 16, 18, 19, 20, 21, 22, 23)] != [r[i] for i in (2, 3, 4, 5, 16, 18, 19, 20, 21, 22, 23)] or chk.R[SP] != sp + 2 \
                or (chk.R[6] << 8 | chk.R[7]) != rec + 1 or m[rec] != r[3]:
            chk.fail('the game cannot draw it itself')
        chk.c['unit cases'] += 1
    # the start menu: the pad's FIRE alone starts with Kempston, anything else goes on round the loop
    m[S('local.title.tune')], sp = 0xC9, 0xDAF0  # not-address: RET in the tune's place, any stack
    for pad in (0xFF, 0, 1, 2, 4, 8, 0x11, 0x18, 0x20, 0x10):                   # not-address: what the port gives
        m[CHOICE], m[sp], m[sp + 1], chk.nm.pad = 0, (TUNE + 3) & 255, (TUNE + 3) >> 8, pad
        chk.run(y_['f_pad'], sp, GO if pad == 0x10 else TUNE + 3)
        if m[CHOICE] != (2 if pad == 0x10 else 0) or chk.R[SP] != sp + 2:
            chk.fail('the pad at the start menu', pad)
        chk.c['unit cases'] += 1
    # no place left for finished patterns: the last one is used again, and what it held is made again when it is wanted; interrupts off all through
    chk.fresh()
    chk.copied()
    m[y_['v_many']] = 30                        # not-address: all the places
    for i in (1, 2, 1, 2, 2):
        call, mem = _state(ram, 100, 60, HERO, i)
        call[0][IFF] = 0
        chk.one_pass([call], mem, screen=False)
        if chk.R[IFF]:
            chk.fail('interrupts come on')
        chk.c['unit cases'] += 1
    # the interrupt at any instruction of a hook: the game's own handler at the game's own speed, once, and the same picture
    for speed in (0, 1):
        c2 = Checker(patch, speed)
        call, mem = _state(ram, 101, 61, HERO, 1, hidden=((13, 8),))
        c2.one_pass([call], mem, screen=False)
        anew = lambda: c2.m.__setitem__(slice(y_['keys'], y_['keys'] + 90), [0] * 90)          # noqa: B023,E731  # not-address: thirty kept pictures forgotten
        anew()
        total = c2.one(list(call[0]), call[1], call[2], call[3]) and c2.n
        c2.copied()
        base = c2.nm.picture()
        for k in list(range(0, 2400, 37)) + list(range(2400, total, 997)) * patch.painted:     # not-address: instructions
            if patch.painted:                   # its patterns made anew each time, in a painted build the longest part of a hook
                anew()
            mm = bytearray(mem)
            c2.m[hwaddr.SCREEN:0x10000] = list(mm[hwaddr.SCREEN:])
            m2, R2, ops, seen = c2.m, c2.R, c2.sim.opcodes, []
            old = c2.nm.nextreg
            real = ops[0xE5]                    # not-address: PUSH HL, the handler's fourth instruction and the first behind the hook's place

            def push(real=real, R2=R2, c2=c2, seen=seen):
                if R2[PC] == ISR + 3:
                    seen.append(c2.nm.nr[7])
                real()
            ops[0xE5] = push
            r = list(call[0])
            m2[ISR:ISR + 3] = [0xC3, y_['i_wrap'] & 255, y_['i_wrap'] >> 8]
            c2.one(r, call[1], call[2], call[3], irq=k)
            ops[0xE5] = real
            c2.copied()
            if seen != [speed]:
                c2.fail('the interrupt does not run once at the game\'s speed', (k, seen))
            if c2.nm.picture() != base:
                c2.fail('an interrupt changes the picture', k)
            c2.c['interrupts in a hook'] += 1
            assert old == c2.nm.nextreg
        chk.c.update({k: v for k, v in c2.c.items() if k.endswith('!') or k == 'interrupts in a hook'})
        for k, v in c2.ex.items():
            chk.ex.setdefault(k, v)
        assert total
    return chk.c, chk.ex


FAULTS = (('the map is not looked at', 'neg_map', '3eff'), ('the window\'s frame is not looked at', 'neg_frame', '000000'), ('no dark dots', 'neg_dark', '00'),
          ('an edge across the waist', 'neg_waist', '000000'), ('a plain figure is not cut', 'neg_clip', '00'), ('a kept picture is not cut', 'neg_cut', '7e'),
          ('any kept picture will do', 'k_same', 'afc9'), ('the new sprites are not shown', 'neg_show', '00000000'),
          ('28 MHz is not put back after an interrupt', 'neg_isr', '00000000'), ('no wait', 'neg_wait', '000000'))


PAINTED = {k: dict(body=4 + i % 12, inside=4 + (i + 5) % 12, outline=4 + (i + 9) % 12) for i, k in enumerate(KINDS)}      # each kind in colours of its own
TRIALS = (('each kind in three colours of its own', PAINTED), ('every figure with a black outline', {'*': {'outline': OUTLINE}}),
          ('the inside alone', {'*': {'outline': 0, 'inside': 9}, 'hero': {'body': 12}, 'cat': {'inside': INSIDE}}))
PAINT_FAULTS = (('the inside is not told from the outline', 'q_row', 'c9'), ('one kind for all', 'QTABS', ''), ('a kept picture serves another kind', 'q_same', '7eb9c9'), ('the cell beside a wide dot is not looked at', 'q_wide', 'v_bw'), ('the colours are not put in', 'neg_q_map', '7b'),
                ('the palette is not filled', 'q_cols', 'c9'))


def negative_patches():
    for name, at, new in PAINT_FAULTS:
        p = Patch(rules=PAINTED)
        if at == 'q_cols':
            extra = bytearray(p.stub_extra)
            extra[p.syms[at] - p.syms['setup']] = int(new, 16)
            p.stub_extra = bytes(extra)
        elif not new:
            a = p.syms[at] - p.syms['hooks_org']
            p.code[a + 2:a + 3 * len(TABLES):3] = p.code[a + 2:a + 3] * len(TABLES)
        else:
            a, new = p.syms[at] - p.syms['hooks_org'], b'\x3a' + p.syms[new].to_bytes(2, 'little') + b'\xc9' if new == 'v_bw' else bytes.fromhex(new)     # LD A,(v_bw) / RET
            p.code[a:a + len(new)] = new
        yield 'painted: ' + name, p
    for name, at, new in FAULTS:
        p = Patch()
        a = p.syms[at] - p.syms['hooks_org']
        p.code[a:a + len(new) // 2] = bytes.fromhex(new)
        yield name, p


def paced(patch, state):
    """A pass of the recording again and again: the hooks' time against the original's -> the ratio"""
    chk = Checker(patch)
    calls, ram = state
    for _ in range(12):
        chk.one_pass(calls, ram)
    return chk.c['T build'] / max(1, chk.c['T original'])


# ---- the build -----------------------------------------------------------------------------------------------------------------------

def build(z80, out, patch, browser=False):
    """The .nex. browser: it can be started from the Next's Browser too, whose NEXLOAD writes over 0x5B00-0x5BFF, where the game has data."""
    from . import z80tonex
    made = z80tonex.convert(z80, out, None if patch else TAIL_ADDR, patch=copy.deepcopy(patch), quiet=True, keep_printer_buffer=browser)      # the plain build's own choice of place is used by the game at frame 24,131
    with open(out, 'rb') as f:
        nex = z80tonex.automap_off(f.read())
    with open(out, 'wb') as f:
        f.write(nex)
    tail = (made[1], made[1] + len(made[2]))
    for way in (False, True) if browser else (False,):                          # from the command line, and as NEXLOAD leaves the printer buffer
        bad = nextboot.check(out, z80, patch, tail, nexload=way)
        if bad:
            raise ValueError('the start-up of %s is wrong: %s' % (out, bad[:3]))
    return hashlib.md5(nex).hexdigest()


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : %s (every figure as sprites)' % GAME)
    rules = figure_rules()
    for label, tail, patch in (('Plain', '', None), ('Outline', '_seethrough', Patch(False, rules=rules)), ('Sprites', '_sprites', Patch(rules=rules))):
        say('%-10s: %s%s.nex  %s  boot OK (both ways in)' % (label, name, tail, build(z80, os.path.join(out, name + tail + '.nex'), patch, True)))
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        json.dump({'default': name + '_sprites.nex', 'plain': name + '.nex', 'toggles': figoutline.toggle(name + '_seethrough.nex')}, f, indent=1)
    ok, patch = paint_check(z80, name, out, say), Patch(rules=rules)
    for r in list(a.rzx or []):
        ok = prove(patch, r, say, getattr(a, 'quick', None)) and ok
    if not a.rzx:
        say('Verify    : no recording: build only')
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok


def paint_check(z80, name, out, say):
    """The finished files painted as data: the same bytes as a build with that paint file, and back again"""
    def nex(end):
        with open(os.path.join(out, name + end + '.nex'), 'rb') as f:
            return f.read()
    bad, trial, first = [], os.path.join(out, 'painted_test.nex'), recolour(nex('_sprites'), {})[0]
    for what, rules in TRIALS:
        build(z80, trial, Patch(rules=rules), True)
        with open(trial, 'rb') as f:
            made = f.read()
        done = dress_figures(first, rules)
        if done != made or recolour(done, {})[0] != first:
            bad.append(what)
    os.remove(trial)
    if dress_figures(first, {'*': {'outline': 0}}) != recolour_none(z80, trial):
        bad.append('the see-through build')
    say('Paint     : %d kinds; %d paint files put on the .nex and taken off, byte for byte the builds made with them -> %s' % (
        len(KINDS), len(TRIALS), 'PASS' if not bad else 'FAIL %s' % bad))
    return not bad


def recolour_none(z80, trial):
    """The see-through build with nothing painted"""
    build(z80, trial, Patch(False), True)
    with open(trial, 'rb') as f:
        nex = f.read()
    os.remove(trial)
    return nex


def prove(patch, r, say, quick=None):
    c, ex, states = verify(patch, r, stop=quick, collect=3, also=Patch(rules=PAINTED))
    ram = states[0][1]
    fails = {k: v for k, v in c.items() if k.endswith('!')}
    orig, ours = hook_times(c)
    say('Verify    : %s  %d frames, %d passes with %d figures, %d of them different, each run; %d dots -> %s' % (
        os.path.basename(str(r)), c['frames'], c['all passes'], c['all figures'], c['different passes'], c['dots'], 'IDENTICAL' if not fails else 'FAILED %s' % fails))
    say('            T of the plotters %d, of the hook %d, %.3f' % (orig, ours, ours / max(1, orig)))
    say('            ' + spritecheck.report(runchecks.RUN, verify.passes))
    say('            ' + lookcheck.own(runchecks.RUN, verify.own, source='screen'))
    visiblecheck.report(runchecks.RUN, 'memory after every figure: the hook writes the game\'s own notes and no dot', c['cells'], 0, c['cells'])
    u, uex = unit_tests(patch, ram)
    bad = {k: v for k, v in u.items() if k.endswith('!')}
    say('Unit      : %d cases, all %d pictures with an edge, %d interrupts in a hook -> %s' % (u['unit cases'], u['pictures with an edge'], u['interrupts in a hook'], 'PASS' if not bad else 'FAILED %s' % bad))
    say('Painted   : %d passes of the recording with %d figures, %d dots, each kind in colours of its own' % (c['painted: passes'], c['painted: figures'], c['painted: dots']))
    for what, rules in TRIALS:
        q, qex = unit_tests(Patch(rules=rules), ram)
        wrong = {k: v for k, v in q.items() if k.endswith('!')}
        say('            %s: %d cases, %d interrupts in a hook -> %s' % (what, q['unit cases'], q['interrupts in a hook'], 'PASS' if not wrong else 'FAILED %s' % wrong))
        bad.update({'painted: ' + k: v for k, v in wrong.items()})
        uex.update({'painted: ' + k: v for k, v in qex.items()})
    for k, v in list(ex.items()) + list(uex.items()):
        say('            %s: %s' % (k, str(v)[:300]))
    big = max(states, key=lambda s: sum(q[4] or 0 for q in s[0]))
    outcomes = {}
    for name, p in negative_patches():
        found = sorted(k for k in unit_tests(p, ram, enough=1)[0] if k.endswith('!')) or (['the pace!'] if paced(p, big) < 0.9 else [])
        outcomes[name] = bool(found)
        say('Negative  : %s -> %s' % (name, 'caught (%s)' % found[0][:-1] if found else 'MISSED'))
    runchecks.negatives(runchecks.RUN, outcomes)
    return not fails and not bad and all(outcomes.values()) and not verify.own.wrong and not verify.passes.without


def main(argv=None):
    p = argparse.ArgumentParser(description=GAME)
    p.add_argument('z80')
    p.add_argument('out', nargs='?')
    p.add_argument('--start', action='store_true')
    p.add_argument('--check', action='store_true', help='z80 is a recording')
    p.add_argument('--stop', type=int)
    p.add_argument('--see-through', action='store_true')
    p.add_argument('--browser', action='store_true')
    a = p.parse_args(argv)
    if a.start:
        start_state(a.z80, a.out)
    elif a.check:
        return 0 if prove(Patch(not a.see_through), a.z80, print, a.stop) else 1
    else:
        print(build(a.z80, a.out, Patch(not a.see_through), a.browser))
    return 0


if __name__ == '__main__':
    sys.exit(main())
