"""Batty (Hit-Pak 1987, a 128K snapshot run in 48K memory): bat, ball, capsules, shots, bursts and aliens as hardware sprites over
the bare scenery. Facts and design: games/batty.md; hooks: asm/batty_hooks.asm; the game's places: docs/sites/batty.json (no game
address stands in this module).

The game draws every record into a back buffer each pass, copies the changed rectangles to the screen and puts the background back.
The build leaves a figure's draw out, shows its ready-made picture where the record's rectangle is copied, and waits and counts R for
the time the draw took (worked out from width, lines and shift). Magnets and the panel (type 3) stay the game's.

Verify: the original and the patched code from the same recorded state at every patched place. A draw: memory as before the draw (the
original's differs by the figure alone and the plotter's own operands), IX, IY, SP, I, R and time; the note's sprites laid on the
buffer must give the original's buffer, dot for dot. Elsewhere registers and memory as the original. The sprite layer: the figures of
the pass where their rectangle is copied, none after a clear, none for a record that is gone.
"""
import collections
import hashlib
import json
import os

from . import enginekit, figoutline, hooklib, hwaddr, lookcheck, runchecks, scenerypaint, sitetable, spritecheck, startpics, tailplace, visiblecheck

GAME = 'batty'
T = sitetable.load(GAME)
S = T.site

RAM = hwaddr.BANK_SIZE
PAGE = 0x2000                   # not-address: a Next memory page
PAT_PAGE = 26                   # not-address: the asm's PG_PAT
PAT_BANK = PAT_PAGE // 2
ROM_PAGE = 24                   # not-address: the pages with the 128K's ROM 1 (ROM_PAGE: its upper half, the start-up's registers in it)
SLOT1 = 0x2000                  # not-address: where a page of slot 1 stands
PAT = 128                       # not-address: bytes of a 16 x 16 pattern of 4 bits
WIDE, LINES = 256, 192          # not-address: dots of the screen
CODE, TOP = 0xC270, 0xD000      # not-address: the hooks' free RAM (the asm's CODE_ORG, CODE_TOP)
RECS, RECLEN = 11, 22           # not-address: the game's records

PLOT, COPYREC, LIGHTS = S('local.plot.entry'), S('local.copy.record'), S('local.lights.entry')
PASSES = tuple(S('local.pass.' + n) for n in ('play', 'lost', 'wait', 'over'))
CLR1, CLR2, FULL = S('local.clear.attrs'), S('local.clear.pixels'), S('local.copy.full')
CLEARS = (CLR1, CLR2, FULL)
SPSAVE, LIGHT, TALL = S('local.var.plotter_sp'), S('local.var.light'), S('local.pic.tall')
RECORDS, BUFFER, BUFLEN = S('local.records'), 0xDA00, 6144   # not-address: the back buffer (the design's proof)
BUFEND = BUFFER + BUFLEN
PLOTTER_CODE = (PLOT - 32, PLOT + 0x140)    # not-address: the plotter's own operands lie in its code
HOOKS = ((PLOT, 't_draw', 'draws'), (COPYREC, 't_copy', 'rectangle copies'), (LIGHTS, 't_lights', 'light draws'),
         *((a, 't_pass', 'passes') for a in PASSES), (CLR1, 't_clr1', 'attribute clears'), (CLR2, 't_clr2', 'pixel clears'),
         (FULL, 't_full', 'full copies'))
NAMES = {a: n for a, _e, n in HOOKS}
HALTED = S('local.pass.halt')
FRAME = 69888                   # not-address: T of a frame as the replay counts it
PCS = tuple(NAMES) + (HALTED,)
CMP = hooklib.CMP_R                                             # all but T, MEMPTR; R too
DEAD_AFTER_DRAW = tuple(range(8)) + tuple(range(16, 24))        # the plotter's AF, BC, DE, HL and AF': its caller loads them anew

BODY, INSIDE, OUTLINE = 1, 2, 3
DARK_WHITE, MAGENTA, BLACK = 0xB6, 0xA2, 0x00       # not-address: the computer's colours
FREE = (0x02, 0x03, 0xA0, 0xE0, 0xA2, 0xE3, 0x14, 0x1C, 0x16, 0x1F, 0xFC, 0xFF)      # not-address: entries 4-15
KINDS = ('bat', 'ball', 'bonus', 'shot', 'jets', 'bat burst', 'alien', 'alien burst', 'points')
TYPES = {1: 0, 2: 1, 4: 2, 5: 3, 6: 4, 7: 5, 8: 6, 9: 6, 10: 7, 11: 8}     # record type -> kind
COLOUR = [MAGENTA if k.startswith('alien') else DARK_WHITE for k in KINDS]

# every picture a record can name: (header place, width in bytes, lines); the capsule's header twice (12 lines, and 27: the rocket pack)
PICTURES = None


def _np():
    import numpy
    return numpy


def load_profile():
    return enginekit.load_profile(GAME)


def is_batty(snap):
    return T.accepts(snap)


def pictures():
    """[(name, header place, lines or None = the header's own, tall)] from the profile's list"""
    p = [('%04X' % a, a, False) for a in (int(x, 16) for x in load_profile()['pictures'])]
    return p + [('%04X+tall' % TALL, TALL, True)]


def shape(get, at, tall):
    return get(at), 27 if tall else get(at + 1)          # not-address: the rocket pack's lines


def planes(get, at, w, h):
    """(mask, dark) as h x 8w dots, from the picture's byte pairs behind its header"""
    np = _np()
    b = np.array([get(at + 2 + i) for i in range(w * h * 2)], np.uint8).reshape(h, w, 2)
    return np.unpackbits(b[:, :, 0], axis=1).astype(bool), np.unpackbits(b[:, :, 1], axis=1).astype(bool)


def look(mask, dark):
    """(screen | mask) ^ dark: lit dots = body; black dots beside a lit one = outline; other black dots (shadow, shading) = inside"""
    np = _np()
    lit = mask & ~dark
    near = np.zeros_like(lit)
    near[1:] |= lit[:-1]
    near[:-1] |= lit[1:]
    near[:, 1:] |= lit[:, :-1]
    near[:, :-1] |= lit[:, 1:]
    return np.where(lit, BODY, np.where(dark & near, OUTLINE, np.where(dark, INSIDE, 0))).astype(np.uint8)


def pieces(pic):
    """[(x, y)] of 16 x 16 sprites that hold every dot and the dots around it: strips from the top, each from its own left edge"""
    np = _np()
    near = pic != 0
    g = near.copy()
    g[1:] |= near[:-1]
    g[:-1] |= near[1:]
    g[:, 1:] |= near[:, :-1]
    g[:, :-1] |= near[:, 1:]
    # the drawing alone where a margin would cost another sprite's worth of patterns
    out = []
    for dots in (g, near):
        out, y = [], 0
        while dots[y:].any():
            y += int(dots[y:].any(1).argmax())
            cols = dots[y:y + 16].any(0).nonzero()[0]
            out += [(x, y) for x in range(int(cols[0]), int(cols[-1]) + 1, 16)]
            y += 16
        if len(out) <= 4:
            break
    return out


def recipe(art, get, cmap=None, outline=True):
    """The same patterns as steps for the start-up (startpics.py): look()'s rule on the pictures' mask and dark bytes"""
    mask, dark, line = 1, 2, 4

    def figure(q):
        q.map({mask | dark: dark})                      # lit: in the mask and not dark
        q.near(mask, mask, line)
        q.map({mask: BODY, dark: INSIDE, dark | line: OUTLINE if outline else 0}, 0)
    r = startpics.Recipe()
    r.dest(PAT_BANK)
    made = 0
    for name, at, tall in pictures():
        w, h = shape(get, at, tall)
        r.size(8 * w + 2, h + 2)
        r.read(mask, at + 2, w, h, byte=2, x=1, y=1)    # not-address: a mask byte and a dark byte behind the header
        r.read(dark, at + 3, w, h, byte=2, x=1, y=1)    # not-address: the same
        r.piece('figure', figure)
        rows = [(8 * b, y, v) for (n, y, b), v in (cmap or {}).items() if n == name and any(v)]
        if rows:
            r.paint(rows)
        cuts = []
        for x, y, n in art.at[name][1]:                 # the patterns this picture is the first to use
            if n == made:
                cuts.append((x, y))
                made += 1
        if cuts:
            r.cut(cuts)
    r.size(1, 1)                                        # the running lights' dot
    r.dot([(0, 0, INSIDE)])
    r.cut([(0, 0)])
    return r


class Art:
    """Every picture's patterns (one 16 x 16 twice only where the dots round it are the same too: each can be painted) and its list for the hooks"""

    def __init__(self, get, cmap=None):
        np = _np()
        self.patterns, self.at, self.boxes, self.lists, self.where = [], {}, {}, bytearray(), {}
        seen = {}
        for name, at, tall in pictures():
            w, h = shape(get, at, tall)
            pic = np.pad(look(*planes(get, at, w, h)), 1)           # a dot of margin round the box
            for (n, y, b), v in (cmap or {}).items():
                if n == name:
                    for i in range(8):
                        if pic[y, 8 * b + i] and v[i]:
                            pic[y, 8 * b + i] = v[i]
            big = np.pad(pic, ((0, 16), (0, 16)))
            wide = np.pad(big, 2)
            spots = []
            for x, y in pieces(pic):
                p = big[y:y + 16, x:x + 16]
                data = bytes((p[:, ::2] << 4 | p[:, 1::2]).ravel())
                key = wide[y:y + 20, x:x + 20].tobytes()
                if key not in seen:
                    seen[key] = len(self.patterns)
                    self.patterns.append(data)
                spots.append((x, y, seen[key]))
            self.at[name], self.boxes[name] = ('at', spots), pic
            self.where[name] = len(self.lists)
            self.lists += bytes([len(spots)])
            for x, y, n in spots:
                self.lists += bytes([x - 1 + 32, y - 1 + 32 & 255, n])
        dot = bytes([INSIDE << 4]) + bytes(PAT - 1)              # the running lights' dot
        self.dot = len(self.patterns)
        self.patterns.append(dot)


class Patch:
    name = 'Batty figures -> hardware sprites (the screen gets the bare scenery; ready-made pictures)'
    uses_printer_buffer = True
    keep_printer_buffer = True
    hook_page_data = b''
    tail_addr = None
    setup_call = 0xD000                 # not-address: the loader stub's own setup origin, outside the game's memory

    def __init__(self, prof=None, cmap=None, poke=None, unhook=()):
        """poke: {label or (label, offset): bytes} for a broken build; unhook: places left as the game's."""
        self.prof, self.cmap, self.poke = prof or load_profile(), cmap, dict(poke or {})
        h = self.prof['hooks']
        self.syms = y = {k: int(v, 16) for k, v in h['syms'].items()}
        self.code, self.setup = (bytes.fromhex(h[k]) for k in ('code', 'setup'))
        self.stub_extra = self.setup
        self.sites = [(a, T.expected(n), b'\xcd' + y[e].to_bytes(2, 'little')) for a, e, n in self._places() if a not in unhook]
        self.extra_banks, self.art, self.area = {}, None, b''
        # the 128K's own two ROMs: the game's interrupt goes on in ROM 1, and the snapshot's FLAGS bit 4 sends NextZXOS's ROM into the disk's
        # motor timer, which pages bank 7 and counts down a byte of the game's buffer
        tailplace.bring_rom128(self, ROM_PAGE)

    @staticmethod
    def _places():
        names = {PLOT: 'local.plot.entry', COPYREC: 'local.copy.record', LIGHTS: 'local.lights.entry', CLR1: 'local.clear.attrs',
                 CLR2: 'local.clear.pixels', FULL: 'local.copy.full'}
        names.update({a: 'local.pass.' + n for a, n in zip(PASSES, ('play', 'lost', 'wait', 'over'))})
        return [(a, e, names[a]) for a, e, _n in HOOKS]

    def set_art(self, ram):
        y = self.syms
        get = lambda a: ram[a - RAM]
        self.art = art = Art(get, self.cmap)
        if len(art.patterns) > 128:                     # not-address: the pattern memory
            raise ValueError('%d patterns' % len(art.patterns))
        page = bytearray(self.code)
        lists_at = y['t_pics'] + 4 * len(art.at) + 2
        table = b''
        for name, at, tall in pictures():
            to = lists_at + art.where[name]
            if tall:
                page[y['v_tall'] - CODE:y['v_tall'] - CODE + 2] = to.to_bytes(2, 'little')
                table += b''
            else:
                table += at.to_bytes(2, 'little') + to.to_bytes(2, 'little')
        table = table.ljust(4 * len(art.at), b'\0')
        kinds = bytearray(16)
        for t, k in TYPES.items():
            kinds[t] = 16 * k
        page[y['kinds'] - CODE:y['kinds'] - CODE + 16] = kinds
        page[y['v_dot'] - CODE] = art.dot
        for k, v in self.poke.items():
            at = y[k] if isinstance(k, str) else y[k[0]] + k[1]
            page[at - CODE:at - CODE + len(v)] = v
        page = bytes(page[:y['t_pics'] - CODE]) + table + b'\0\0' + bytes(art.lists)
        if CODE + len(page) > TOP:
            raise ValueError('the lists do not fit: ends at %04X' % (CODE + len(page)))
        self.area = page.ljust(TOP - CODE, b'\0')
        data = b''.join(art.patterns).ljust(RAM, b'\0')
        self.extra_banks = {**self.extra_banks, PAT_BANK: data}
        self.start_pictures = recipe(art, get, self.cmap)
        setup = bytearray(self.setup)
        cols = bytearray(256)
        for k, c in enumerate(COLOUR):
            cols[16 * k:16 * k + 16] = bytes((0, c, BLACK, BLACK)) + bytes(FREE)
        at = y['colours'] - y['SETUP_ORG']
        setup[at:at + 256] = cols
        self.stub_extra = bytes(setup)

    def apply(self, snap):
        if not snap.is128:
            raise ValueError('Batty patch expects the 128K snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])

        class View:
            machine = '128K'
            memory = bytes(RAM) + bytes(ram)
        bad = T.check(View)
        if bad:
            raise ValueError('not the Batty dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        self.set_art(ram)
        self.ram = bytes(ram)
        for a, old, new in self.sites:
            if bytes(ram[a - RAM:a - RAM + len(old)]) != old:
                raise ValueError('unexpected code at %04X' % a)
            ram[a - RAM:a - RAM + len(new)] = new
        ram[CODE - RAM:TOP - RAM] = self.area
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:RAM]), bytes(ram[RAM:2 * RAM]), bytes(ram[2 * RAM:])


# ---- painting (docs/COLOURS.md, docs/ENGINE_CONTRACT.md) ---------------------------------------------------------------------

COLOURS = 'docs/profiles/batty_colours.json'        # a painted colour map; none yet: the colours above
RECOLOUR = {'game': GAME, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'roles': dict(banks=(PAT_BANK,), count=128, body=BODY, inside=INSIDE, outline=OUTLINE,     # not-address: patterns
                          bare={'light': 'one dot on the bat'}),
            'note': 'key = KIND:picture:line,byte of the picture\'s box (a dot of margin round it); eight values 1-15, 0 = the default'}
scenery_map = scenerypaint.ula_map


def map_key(k):
    _kind, n, at = k.split(':')
    y, b = at.split(',')
    return n, int(y), int(b)


def colour_map():
    from . import coloursheet, recolour as rc
    p = rc.build_colours_path(COLOURS)
    p = p if os.path.isabs(p) else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), p)
    return {map_key(k) if isinstance(k, str) else k: v for k, v in coloursheet.load(p).items()}


def colour_identity(peek):
    """The colour map's keys and the game bytes they follow: every picture's planes."""
    d = hashlib.md5()
    for name, at, tall in pictures():
        w, h = shape(peek, at, tall)
        d.update(name.encode() + bytes(peek(at + 2 + i) for i in range(2 * w * h)))
    return {'schema': 1, 'game': GAME, 'engine': GAME, 'keys': 'batty-1: KIND:picture:line,byte', 'inputs': d.hexdigest(), 'geometry': None}


def _build_of(nex, cmap=None):
    from .recolour import banks
    have = banks(nex)
    ram = bytearray(have[5] + have[2] + have[0])
    p = Patch(cmap=cmap)
    if PAT_BANK not in have or bytes(ram[CODE - RAM:CODE - RAM + 16]) != p.code[:16]:
        raise ValueError('not a Batty sprite build of this version')
    for a, old, new in p.sites:
        ram[a - RAM:a - RAM + len(new)] = old
    p.set_art(ram)
    return p


def recolour(nex, cmap):
    """This engine's sprite .nex + a colour map -> (new .nex, info): the patterns made again; anything else is refused."""
    p = _build_of(nex, {map_key(k) if isinstance(k, str) else k: v for k, v in cmap.items()})
    out, changed = startpics.repaint(nex, p, {PAT_BANK: p.extra_banks[PAT_BANK]})
    return out, {'banks changed': changed, 'map entries': len(cmap)}


def paint_figures(nex):
    """The pictures of a build as their patterns (figpaint), by the picture's place in the game."""
    art = _build_of(nex).art
    return {**art.at, 'light': ('at', [(0, 0, art.dot)])}


def boot_check(nex, z80, patch=None, tail=None):
    """The built .nex booted by the Next model against the patched snapshot: registers, banks, RAM outside the tail, both of the 128K's
    ROMs as the alternate ROM, paging, MMU and the sprite enable -> what differs. patch None: the plain build. (bootcheck.boot_check
    lays an image over Sinclair's ROM's upper half alone, so it does not fit a build with the 128K's two ROMs.)"""
    import copy
    from skoolkit import ROM128, read_bin_file
    from . import nextboot, z80tonex as zt
    s = zt.Z80Snapshot(z80)
    sprites = patch is not None
    patch = copy.deepcopy(patch) if sprites else tailplace.Plain128(True)
    patch.apply(s)
    probe = zt.build_tail(s, 0x8000, patch.slot1, True)[0]          # not-address: any place, for its length
    t0, t1 = tail or (zt.choose_tail_addr(s, len(probe), None, True)[0], None)
    t1 = t1 or t0 + len(probe)
    st = nextboot.boot(nex, s.pc)
    R, mem = st['R'], st['mem']
    bad = [b for b in st['bad'] if not b[0].startswith('read of ROM')]
    w = lambda h, l: R[h] * 256 + R[l]
    got = [w(2, 3), w(4, 5), w(6, 7), w(0, 1), w(8, 9), w(10, 11), w(18, 19), w(20, 21), w(22, 23), w(16, 17), R[12], R[14], R[27], R[26]]
    exp = [s.bc, s.de, s.hl, s.a * 256 + s.f, s.ix, s.iy, s.bc_, s.de_, s.hl_, s.a_ * 256 + s.f_, s.sp, s.i, s.im, s.iff1]
    bad += [('register', i, g, e) for i, (g, e) in enumerate(zip(got, exp)) if g != e]
    banks = nextboot.load_nex(nex)[0]
    bad += [('NEX bank differs from the (patched) snapshot', b) for b in range(8) if bytes(banks[b]) != bytes(s.banks[b])]
    top = s.port7ffd & 7
    ram = s.banks[5] + s.banks[2] + s.banks[top]
    diffs = [a for a in range(RAM, 0x10000) if mem[a] != ram[a - RAM] and not t0 <= a < t1]      # not-address: 64K
    if diffs:
        bad.append(('RAM differs', len(diffs), diffs[:6]))
    regs = range(patch.slot1[1], patch.slot1[1] + 20)               # not-address: the start-up's registers in ROM 1
    for k in (0, 1):
        own = read_bin_file(ROM128[k], RAM)
        off = [a for a in range(RAM) if st['alt'][k][a] != own[a] and not (k and a in regs)]
        if off:
            bad.append(('alternate ROM image %d is not the 128K\'s ROM %d' % (k, k), len(off), off[:4]))
    own = read_bin_file(ROM128[1], RAM)
    off = [a for a in range(RAM) if mem[a] != own[a] and a not in regs]
    if off:
        bad.append(('slots 0/1 differ from the 128K\'s ROM 1', len(off), off[:4]))
    if st['nr'].get(0x8C) != 0x80:
        bad.append(('$8C', st['nr'].get(0x8C)))
    if st['p7ffd'] != s.port7ffd or not st['p1ffd'] & 4:
        bad.append(('paging', hex(st['p7ffd']), hex(st['p1ffd'])))
    if st['mmu'] != [0xFF, 0xFF, 10, 11, 4, 5, 2 * top, 2 * top + 1]:       # not-address: the 128K layout's pages
        bad.append(('MMU', st['mmu']))
    if sprites and st['nr'].get(0x15) != 1:
        bad.append(('sprites not enabled by setup', st['nr'].get(0x15)))
    return bad


def no_outline(out, name, path, plain, say):
    """The NXC option without outlines, by a recipe too (figpaint's own route would put the pictures into the file)"""
    with open(path, 'rb') as f:
        nex = f.read()
    off = name + '_nooutline.nex'
    with open(os.path.join(out, off), 'wb') as f:
        f.write(startpics.respell(nex, plain))
    same, told = startpics.line(os.path.join(out, off))
    say(told)
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        json.dump({'default': name + '_sprites.nex', 'loading': None, 'plain': name + '.nex', 'toggles': figoutline.toggle(off)}, f, indent=1)
    if not same:
        raise ValueError('%s: the recipe on the Next differs' % off)


def build(z80, out, name, say=print):
    """The plain build and the sprite build with their boot checks. -> (ok, patch applied)"""
    import copy
    from . import z80tonex as zt
    good, patch = True, None
    for label, tail, patch in (('Plain', '', None), ('Sprites', '_sprites', Patch(cmap=colour_map()))):
        path = os.path.join(out, name + tail + '.nex')
        # the plain build carries the same ROMs (the record's "plain_rom": "128")
        conv = zt.convert(z80, path, None, True, quiet=True, patch=patch or tailplace.Plain128(True), keep_printer_buffer=True)
        bad = boot_check(path, z80, copy.deepcopy(patch), (conv[1], conv[1] + len(conv[2])))
        with open(path, 'rb') as f:
            md5 = hashlib.md5(f.read()).hexdigest()
        say('%-10s: %s  %s  tail %04X  boot %s' % (label, os.path.basename(path), md5, conv[1], 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
        good = good and not bad
        if label == 'Sprites':
            same, told = startpics.line(path)
            say(told)
            good = good and same
            no_outline(out, name, path, recipe(patch.art, lambda a: patch.ram[a - 0x4000], patch.cmap, False), say)
    return good, patch


# ---- the verifier ------------------------------------------------------------------------------------------------------------

FAST = 6.75                     # 28 MHz over 3.5 with the memory's waits, the slower core's
STACK_MAX = 64                  # not-address: bytes below the game's SP nothing lives in


def quick_run(mem, R, start, stop):
    """Plain Z80 code on SkoolKit's compiled simulator -> (memory, registers)"""
    from skoolkit import CSimulator
    s = CSimulator(bytearray(mem))
    for i in range(len(R)):
        s.registers[i] = R[i]
    s.run(start, stop)
    return s.memory, list(s.registers)


def flat(m):
    """The 64K a replay's machine sees (a 128K one holds four 16K slots)."""
    return b''.join(bytes(b) for b in m.memory) if hasattr(m, 'memory') else bytes(m[0:0x10000])     # not-address: 64K


def buf_bits(mem):
    np = _np()
    return np.unpackbits(np.frombuffer(bytes(mem[BUFFER:BUFEND]), np.uint8).reshape(LINES, 32), axis=1)


class Next(hooklib.NextModel):
    """hooklib's Next with slot 1 (the setup's pattern upload) and the sprites' palette."""

    def __init__(self, sim, patch, **k):
        self.lib = {PAT_PAGE + i: patch.extra_banks[PAT_BANK][PAGE * i:PAGE * (i + 1)] for i in (0, 1)}
        self.slot, self.colour, self.at, self.under = 0xFF, [0] * 256, 0, None
        hooklib.NextModel.__init__(self, sim, **k)

    def nextreg(self, reg, v):
        hooklib.NextModel.nextreg(self, reg, v)
        if reg == 0x51:                         # not-address: slot 1
            mem = self.sim.memory
            if self.slot == 0xFF:
                self.under = bytes(mem[SLOT1:SLOT1 + PAGE])
            mem[SLOT1:SLOT1 + PAGE] = self.under if v == 0xFF else self.lib[v]
            self.slot = v
        elif reg == 0x40:                       # not-address: NextReg number
            self.at = v
        elif reg == 0x41:                       # not-address: NextReg number
            if self.nr.get(0x43, 0) & 0x70 == 0x20:         # not-address: the sprites' first palette
                self.colour[self.at] = v
            self.at = self.at + 1 & 255

    def write_port(self, regs, port, value, *x):
        if port & 255 == 0x5B:                  # not-address: sprite patterns
            self.pattern[self.pidx] = value
            self.pidx = (self.pidx + 1) & 0x3FFF        # not-address: the size of the pattern memory
        else:
            hooklib.NextModel.write_port(self, regs, port, value, *x)

    def sprites(self):
        """{slot: (x, y, pattern place, first colour)} of those on show"""
        out = {}
        for i, a in enumerate(self.attrs):
            if a[3] & 0x80:
                if a[3] & 0x40 == 0 or a[4] & 0xBF != 0x80 or a[2] & 0x0E:
                    raise ValueError('a sprite of another kind: %s' % a)
                out[i] = (a[0] + 256 * (a[2] & 1) - 32, a[1] - 32, (a[3] & 0x3F) * 2 + (a[4] >> 6 & 1), a[2] & 0xF0)
        return out

    def dots(self, place):
        np = _np()
        b = np.frombuffer(bytes(self.pattern[PAT * place:PAT * place + PAT]), np.uint8).reshape(16, 8)
        return np.stack((b >> 4, b & 15), 2).reshape(16, 16)


def lay(area, pic, x, y):
    """pic's dots that are not 0 into area at x, y, cut at its edges"""
    h, w = pic.shape
    y0, y1, x0, x1 = max(0, y), min(area.shape[0], y + h), max(0, x), min(area.shape[1], x + w)
    if y0 < y1 and x0 < x1:
        p = pic[y0 - y:y1 - y, x0 - x:x1 - x]
        area[y0:y1, x0:x1][p != 0] = p[p != 0]


class Checker:
    """Original and build from one state at every patched place."""

    def __init__(self, patch, collect=0, speed=0):
        from .build import rom48
        from .sk import _rw_simulator
        if patch.art is None:
            raise ValueError('the patch has no pictures yet: apply() it to the snapshot first')
        self.patch, self.rom, self.speed = patch, bytes(rom48()), speed
        self.sim = _rw_simulator()(bytearray(0x10000), {}, config={'int_active': 0})       # not-address: 64K
        self.sim.memory[:RAM] = self.rom
        self.nx = Next(self.sim, patch, speed=speed, fast=FAST)
        self.area = bytearray(patch.area)
        self.c, self.ex = collections.Counter(), collections.defaultdict(list)
        self.collect, self.states, self.kept, self.frame = collect, [], collections.Counter(), 0
        self.seen, self.own = spritecheck.Passes(), lookcheck.Own()
        self.plots, self.shown, self.away, self.lit = {}, {}, {}, {}
        self.passes, self.now_pass, self.at_pass, self.halted, self.t_here = [], [0, 0, 0], None, False, 0
        self.start()

    def start(self):
        """The loader stub's set-up, as the Next runs it"""
        p, m, r = self.patch, self.sim.memory, self.sim.registers
        at = p.syms['SETUP_ORG']
        m[at:at + len(p.stub_extra)] = p.stub_extra
        sp, back = hwaddr.PRINTER_BUFFER + 64, hwaddr.PRINTER_BUFFER        # not-address: a stack for the set-up
        m[sp:sp + 2] = back.to_bytes(2, 'little')
        r[12], r[24] = sp, at
        while r[24] != back:
            self.sim.opcodes[m[r[24]]]()
        self.nx.set_speed(self.speed)

    def fail(self, k, info=()):
        self.c[k + '!'] += 1
        if len(self.ex[k]) < 5:
            self.ex[k].append((self.frame,) + tuple(info))

    def frame_end(self, sim):
        """A figure on show must stand where the original's screen still shows it."""
        self.frame += 1
        if self.frame % 4 or not self.shown:
            return
        np = _np()
        b = np.frombuffer(flat(sim.memory)[hwaddr.SCREEN:hwaddr.SCREEN + BUFLEN], np.uint8)
        y = np.arange(LINES)
        rows = (y >> 6) * 2048 + (y & 7) * 256 + (y >> 3 & 7) * 32          # not-address: how the screen's lines lie
        scr = np.unpackbits(b[rows[:, None] + np.arange(32)], axis=1).astype(bool)
        self.c['looks at the original\'s screen'] += 1
        for k, area in self.shown.items():
            gone = area.any() and scr[area].mean() < 0.5
            self.away[k] = self.away.get(k, 0) + 1 if gone else 0
            if self.away[k] == 5:             # a brick's glint, drawn over a figure, wipes it for three looks (frame 8180): the build keeps it whole
                self.fail('a figure stands where the original no longer shows it', (k,))

    def on_pc(self, pc, sim):
        if pc == HALTED:
            self.halted = True
            return
        self.t_here = sim.registers[25] % FRAME
        self.step(pc, list(sim.registers), flat(sim.memory))

    def patched(self, pc, R, mem, stop):
        sim, nx = self.sim, self.nx
        m, r, ops = sim.memory, sim.registers, sim.opcodes
        m[RAM:] = mem[RAM:]
        m[CODE:TOP] = self.area
        for a, _old, new in self.patch.sites:
            m[a:a + len(new)] = new
        r[:] = R
        nx.t_last = R[25]
        r[24], low, n = pc, R[12], 0
        while n < 200000:                       # not-address: instruction budget
            p = r[24]
            if p == stop:
                self.area[:] = m[CODE:TOP]
                return None
            ops[m[p]]()
            n += 1
        return 'the patched code did not come back'

    def step(self, pc, R, mem, speed=None):
        np = _np()
        nx, c = self.nx, self.c
        name = NAMES[pc]
        c[name] += 1
        if speed is not None:
            nx.set_speed(speed)
        was = nx.nr[7] & 3
        figure = pc == PLOT and mem[R[8] << 8 | R[9]] & 0x7F != 3
        stop = mem[R[12]] | mem[R[12] + 1] << 8 if pc == PLOT else pc + 3
        if figure and self.kept['d'] < self.collect:
            self.kept['d'] += 1
            self.states.append((pc, list(R), mem))
        nx.real, nx.t_last = nx.now(), R[25]
        nx.R[25] = R[25]
        t0 = nx.real
        err = self.patched(pc, R, mem, stop)
        mo, ro = quick_run(mem, R, pc, stop)
        if err:
            return self.fail(err, (name,))
        m, r = self.sim.memory, list(self.sim.registers)
        spent = nx.now() - t0
        orig = ro[25] - R[25]
        self.now_pass[0] += orig
        self.now_pass[1] += spent
        c['T original'] += orig
        c['T build'] += round(spent)
        c['T of ' + name] += round(spent - orig)
        if nx.nr[7] & 3 != was:
            self.fail('speed not given back', (name, nx.nr[7]))
        skip = DEAD_AFTER_DRAW if figure else ()
        d = [(i, ro[i], r[i]) for i in CMP if i not in skip and ro[i] != r[i]]
        if d:
            self.fail('registers differ', (name, d, figure and (mem[(R[8] << 8 | R[9]) + 4], R[4] << 8 | R[5], R[0] & 7)))
        for a, _old, new in self.patch.sites:
            m[a:a + len(new)] = mem[a:a + len(new)]
        a, b = bytearray(mo[RAM:]), bytearray(m[RAM:])
        sp = R[12]
        for lo, hi in ((CODE, TOP), (sp - STACK_MAX, sp)):
            a[lo - RAM:hi - RAM] = b[lo - RAM:hi - RAM]
        if figure:
            lo, hi = PLOTTER_CODE
            a[lo - RAM:hi - RAM] = b[lo - RAM:hi - RAM]
            if b[BUFFER - RAM:BUFEND - RAM] != mem[BUFFER:BUFEND]:
                self.fail('the buffer was written', (name,))
            a[BUFFER - RAM:BUFEND - RAM] = b[BUFFER - RAM:BUFEND - RAM]
        if a != b:
            where = [i for i in range(len(a)) if a[i] != b[i]]
            self.fail('memory differs', (name, len(where), ['%04X' % (i + RAM) for i in where[:6]]))
        if figure:
            self.plot(R, mem, mo)
        elif pc == COPYREC:
            self.copied(R, mem)
        elif pc in PASSES:
            self.passed(mem, pc)
        elif pc in CLEARS:
            self.plots, self.shown, self.away, self.lit = {}, {}, {}, {}
            if nx.sprites():
                self.fail('sprites on show after a clear', (name, len(nx.sprites())))
        elif pc == LIGHTS:
            self.lights(R, mem, mo)
        if self.area[self.patch.syms['v_miss'] - CODE]:
            self.fail('a picture that is not listed', ('%04X' % (R[4] << 8 | R[5]),))
            self.area[self.patch.syms['v_miss'] - CODE] = 0
        for k, v in list(nx.c.items()):
            if v and k.endswith('!'):
                self.fail(k.rstrip('!'), (name, v))
                nx.c[k] = 0

    def note(self, k):
        """The note's sprites of record k as the hooks would show them"""
        at = self.patch.syms['v_pend'] - CODE + 21 * k          # not-address: a note's bytes
        a = self.area
        out = []
        for i in range(a[at]):
            x, y, a2, a4, a3 = a[at + 1 + 5 * i:at + 6 + 5 * i]
            out.append((x + 256 * (a2 & 1) - 32, y - 32, (a3 & 0x3F) * 2 + (a4 >> 6 & 1), a2 & 0xF0))
        return out

    def plot(self, R, mem, mo):
        """What the original's draw did to the buffer, against the note's sprites laid on the buffer as it was"""
        np = _np()
        ix, de = R[8] << 8 | R[9], R[4] << 8 | R[5]
        k = (ix - RECORDS) // RECLEN
        before, after = buf_bits(mem), buf_bits(mo)
        sprites = self.note(k)
        layer = np.zeros((LINES, WIDE), np.uint8)
        for x, y, place, _first in sprites:
            lay(layer, self.nx.dots(place), x, y)
        got = before.copy()
        got[layer == BODY] = 1
        got[(layer == INSIDE) | (layer == OUTLINE)] = 0
        diff = got != after
        w = mem[de]
        tall = de == TALL and mem[TALL + 1] > 12            # not-address: the capsule's own lines
        h = mem[de + 1]
        x = (mem[ix + 2] & 0xF8) + (R[0] & 7)
        y = mem[ix + 4]
        name = '%04X' % de + ('+tall' if tall else '')
        mask, dark = planes(mem.__getitem__, de, w, h)
        inv = np.zeros((LINES, WIDE), np.uint8)
        lay(inv, (~mask & dark).astype(np.uint8), x, y)
        diff &= inv == 0                                      # the one inverting dot is drawn black
        if (x >> 3) + w + bool(x & 7) > WIDE // 8:          # bytes past the line's end: the original wraps into other lines (and
            diff[:] = False                                 # loses its page carry): no figure of its own to compare with
            self.c['draws past the right edge, not compared'] += 1
        if diff.any():
            yy, xx = [int(v[0]) for v in np.nonzero(diff)]
            self.fail('the sprites are not the original\'s figure', (name, int(diff.sum()), 'x %d y %d, figure at %d,%d' % (xx, yy, x, y)))
        self.c['figure dots compared'] += int((layer != 0).sum())
        kind = TYPES.get(mem[ix] & 0x7F)
        if kind is None or any(f != 16 * kind for _x, _y, _p, f in sprites):
            self.fail('a sprite in the wrong colours', (name, mem[ix] & 0x7F))
        body = layer == BODY
        self.plots[k] = (name, KINDS[kind or 0], body, layer)

    def lights(self, R, mem, mo):
        np = _np()
        k = ((R[8] << 8 | R[9]) - RECORDS) // RECLEN
        diff = buf_bits(mem).astype(bool) & ~buf_bits(mo).astype(bool)
        j = 1 if k == 5 else 0                               # not-address: the second bat's record
        at = self.patch.syms['v_light'] - CODE + 11 * j          # not-address: a lights' note
        a = self.area
        have = {(a[at + 2 + 5 * i] - 32, a[at + 1 + 5 * i] + 256 * (a[at + 3 + 5 * i] & 1) - 32) for i in range(a[at])}
        want = {(int(y), int(x)) for y, x in zip(*np.nonzero(diff))}
        self.lit[k] = have
        if not want <= have or len(have) != 2:
            self.fail('the running lights are not the original\'s', (sorted(want), sorted(have)))
        self.c['light dots'] += len(have)

    def copied(self, R, mem):
        """The record's rectangle goes to the screen: its sprites must be its figure of this pass, or none"""
        np = _np()
        k = ((R[8] << 8 | R[9]) - RECORDS) // RECLEN
        shown = self.nx.sprites()
        have = np.zeros((LINES, WIDE), np.uint8)
        mine = [s for i, s in shown.items() if 4 * k <= i < 4 * k + 4]
        for x, y, place, _f in mine:
            lay(have, self.nx.dots(place), x, y)
        plot = self.plots.pop(k, None)
        figures, withs = [], []
        if plot is None:
            if mine:
                self.fail('sprites of a record that was not drawn', (k,))
            self.shown.pop(k, None)
        else:
            name, kind, body, layer = plot
            figures = [name]
            if (have != layer).any():
                self.fail('the record\'s sprites are not its figure', (name, int((have != layer).sum())))
            else:
                withs = [name]
            self.shown[k] = body
            if self.c['rectangle copies'] % 8 == 1 and body.any():       # not-address: every eighth copy
                self.own.add(self.frame, kind, zip(*(v.tolist() for v in np.nonzero(have == BODY))),
                             zip(*(v.tolist() for v in np.nonzero(body))))
        if figures:
            self.seen.add(self.frame, figures, withs)
        lines = np.zeros(LINES + 32, np.int32)
        for _x, y, _p, _f in shown.values():
            lines[max(0, y):y + 16] += 1
        self.c['most sprites'] = max(self.c['most sprites'], len(shown))
        self.c['most sprites on a line'] = max(self.c['most sprites on a line'], int(lines.max()))
        if k in (5, 6):                                      # not-address: the bats' records
            lit = {(y, x) for i, (x, y, _p, _f) in shown.items() if i >= 44 and (i - 44) // 2 == (0 if k == 6 else 1)}    # not-address: the lights' sprites
            want = self.lit.pop(k, set())
            if lit != want:
                self.fail('the running lights are not on show', (sorted(want), sorted(lit)))

    def passed(self, mem, pc):
        if pc == PASSES[0]:
            t = self.frame * FRAME + self.t_here
            if self.at_pass is not None:
                self.passes.append((t - self.at_pass, self.now_pass[1] - self.now_pass[0], self.halted))
            self.at_pass, self.now_pass, self.halted = t, [0, 0, 0], False
        shown = self.nx.sprites()
        for k in range(RECS):
            if not mem[RECORDS + RECLEN * k] & 0x7F:
                self.shown.pop(k, None)
                self.plots.pop(k, None)
                if any(4 * k <= i < 4 * k + 4 for i in shown):
                    self.fail('sprites of a record that is gone', (k,))

    def result(self):
        self.c['frames'] = self.frame
        return self.c, dict(self.ex)


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """Replay the original -> (Counter, examples[, states]); failures end in '!'."""
    from . import rzx as RZ
    chk = Checker(patch, collect)

    def frame_end(sim):
        chk.frame_end(sim)
        if progress and not chk.frame % 2000:       # not-address: frames between progress lines
            progress(chk.frame, chk.c)
    n, err = RZ.trace(rzx_path, PCS, chk.on_pc, stop=stop, on_frame_end=frame_end)
    chk.frame = n
    if err:
        chk.fail('replay stopped', (err,))
    verify.last = chk
    c, ex = chk.result()
    return (c, ex, chk.states) if collect else (c, ex)


def hook_times(checker):
    """The patched places' total 3.5 MHz T: (the original's, the build's)."""
    return checker.c['T original'], checker.c['T build']


# ---- unit cases and broken builds ----------------------------------------------------------------------------------------

UNIT_EX = {}


def unit_tests(patch, states=(), enough=None):
    """Every picture at every shift and every edge, the tall pack, each kind, at the four speeds, on a recorded state; then its
    rectangle copy, a pass with the record gone, the lights and the clears."""
    chk = Checker(patch)
    get = lambda a: patch.ram[a - RAM]
    if not states:
        chk.fail('the case could not run', ('no recorded state',))
    pc, R0, mem0 = states[0] if states else (PLOT, [0] * 29, bytes(0x10000))        # not-address: 64K
    ix = R0[8] << 8 | R0[9]
    k = (ix - RECORDS) // RECLEN

    def full():
        return enough and sum(v for n, v in chk.c.items() if n.endswith('!')) >= enough

    def case(at, tall, x, y, typ, fixed=False, speed=0, gone=False):
        mem = bytearray(mem0)
        mem[TALL + 1] = 27 if tall else 12                   # not-address: the game's two heights
        mem[ix] = typ
        mem[ix + 2], mem[ix + 4] = x, y
        mem[ix + 10], mem[ix + 11] = (BUFFER + 32 * y + (x >> 3)) >> 8, (32 * y + (x >> 3)) & 255
        mem[ix + 21] = 128 if fixed else 0
        R = list(R0)
        R[0] = 0 if fixed else x
        R[4], R[5] = at >> 8, at & 255
        R[8], R[9] = ix >> 8, ix & 255
        chk.step(PLOT, R, bytes(mem), speed)
        S_ = list(R)
        S_[12] = (S_[12] - 16) & 0xFFFF                      # not-address: a stack below the plotter's
        chk.step(COPYREC, list(S_), bytes(mem), speed)
        if gone:
            mem[ix] = 0
            chk.step(PASSES[0], list(S_), bytes(mem), speed)
        return S_, bytes(mem)

    try:
        types = dict((v, t) for t, v in TYPES.items())
        for n, (name, at, tall) in enumerate(pictures()):
            w, h = shape(get, at, tall)
            typ = types[n % len(KINDS)]
            for x, y, fixed in ((0, 0, False), (1, 40, False), (7, 100, False), (103, 192 - h, False), (96, 191, False),
                                (231, 60, False), (239, 192 - h + 1, False), (200, 185, True), (240, 8, True),
                                (247, 30, False)):
                case(at, tall, x, y, typ, fixed, speed=(n + x) % 4)
                if full():
                    break
            if full():
                break
        first = pictures()[0]
        case(first[1], False, 40, 40, 1, gone=True)
        S_, mem = case(first[1], False, 80, 80, 1)
        for p in CLEARS:
            case(first[1], False, 80, 80, 1)
            chk.step(p, list(S_), mem)
        for v in (0, 3, 20, 130, 200):                       # the lights at both ends of their travel
            m = bytearray(mem)
            m[LIGHT] = v
            m[ix + 2], m[ix + 12] = 60, 32
            chk.step(LIGHTS, list(S_), bytes(m))
            chk.step(COPYREC, list(S_), bytes(m))
    except (IndexError, ValueError, KeyError) as e:
        chk.fail('the case could not run', (repr(e),))
    UNIT_EX.clear()
    UNIT_EX.update(chk.ex)
    u = collections.Counter({k_[:-1] + ' FAIL!': v for k_, v in chk.c.items() if k_.endswith('!')})
    u['unit cases'] = sum(chk.c[n] for n in set(NAMES.values()))
    return u


NEGATIVES = (('a picture drawn by the game and no sprite', dict(unhook=(PLOT,))),
             ('the margin above a picture forgotten', dict(poke={'neg_y': b'\x00'})),
             ('the draw\'s time not given back', dict(poke={'neg_wait': b'\xc9'})),
             ('sprites do not change at the copy', dict(poke={'neg_copy': b'\0\0\0'})),
             ('sprites of a longer picture stay', dict(poke={'neg_off': b'\xc9'})),
             ('a record gone keeps its sprites', dict(poke={'neg_gone': b'\0\0\0'})),
             ('sprites stay on over a clear', dict(poke={('neg_hide', 6): b'\x80'})),
             ('the running lights are hidden by the bat', dict(poke={('neg_light', 1): b'\0'})),
             ('the running lights have no sprites', dict(unhook=(LIGHTS,))),
             ('the attribute clear keeps the sprites', dict(unhook=(CLR1,))),
             ('the pixel clear keeps the sprites', dict(unhook=(CLR2,))),
             ('the full copy keeps the sprites', dict(unhook=(FULL,))))


def applied(patch, z80):
    from . import z80tonex as zt
    patch.apply(zt.Z80Snapshot(z80))
    return patch


def negative_patches(z80):
    return [(n, applied(Patch(**k), z80)) for n, k in NEGATIVES]


# ---- auto ------------------------------------------------------------------------------------------------------------------

VIS_METHOD = 'every figure draw of the recording: the back buffer after the build\'s hook against the buffer before it'


def pace(passes):
    """Main-loop passes of at most 3 frames: the original's time over the build's (the original's + what the hooks add or save)
    -> {kind: (passes, mean ratio, the worst third's)}; 'free' = the passes that did not wait at the HALT"""
    out = {}
    for kind, pick in (('all', lambda h: True), ('free', lambda h: not h)):
        q = [(o, o + d) for o, d, h in passes if pick(h) and o < 3 * FRAME and o + d > 0]
        if q:
            r = sorted(o / b for o, b in q)
            out[kind] = (len(q), round(sum(o for o, _b in q) / sum(b for _o, b in q), 4), round(r[len(r) // 3], 4))
    return out


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : %s (the screen gets the bare scenery; the figures as ready-made sprites)' % GAME)
    ok, patch = build(z80, out, name, say)
    say('Pictures  : %d in %d patterns' % (len(patch.art.at), len(patch.art.patterns)))
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        json.dump({'default': name + '_sprites.nex', 'plain': name + '.nex'}, f, indent=1)
    quick = getattr(a, 'quick', None)
    for i, r in enumerate(list(a.rzx or [])):
        c, ex, states = verify(patch, r, stop=quick, collect=1)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['rectangle copies'] or not c['figure dots compared']:
            fails['nothing checked'] = 1
        text = spritecheck.report(runchecks.RUN, verify.last.seen, declared='')
        if verify.last.seen.without or not verify.last.seen.figures:
            fails['figures without a sprite'] = verify.last.seen.without
        looks = lookcheck.own(runchecks.RUN, verify.last.own)
        if verify.last.own.wrong or not verify.last.own.figures:
            fails['a figure is not drawn as the original draws it'] = 1
        u = unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('!')})
        say('Unit      : %d cases, every picture at every edge -> %s' % (u['unit cases'], 'PASS' if not any(k.endswith('!') for k in u) else 'FAIL %s' % dict(u)))
        say('Verify    : %s  %d frames; %s; %d figure dots; most sprites %d, on a line %d; %s -> %s' % (
            os.path.basename(str(r)), c['frames'], ', '.join('%d %s' % (c[k], k) for k in dict.fromkeys(NAMES.values())), c['figure dots compared'],
            c['most sprites'], c['most sprites on a line'], text, 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        for kind, (n, mean, third) in pace(verify.last.passes).items():
            say('            pace, %s main-loop passes (original over build): %d, mean %.4f, worst third %.4f' % (kind, n, mean, third))
            if third < 0.96:            # not-address: the floor
                fails['pace'] = third
        say('            ' + looks)
        for k, v in list(ex.items()) + (list(UNIT_EX.items()) if u else []):
            say('            %s: %s' % (k, str(v)[:220]))
        if not i:
            outcomes = {}
            for n, p in negative_patches(z80):
                bad = sorted(k for k in unit_tests(p, states, enough=3) if k.endswith('!'))
                outcomes[n] = bool(bad)
                say('Negative  : %s -> %s' % (n, 'caught (%s)' % bad[0][:-6] if bad else 'MISSED'))
            runchecks.negatives(runchecks.RUN, outcomes)
            say('Negative  : %d of %d caught' % (sum(outcomes.values()), len(outcomes)))
            ok = ok and all(outcomes.values())
            vis = c['draws'], c['the buffer was written!'], c['draws']
            ok = visiblecheck.report(runchecks.RUN, VIS_METHOD, *vis).get('status') != 'fail' and ok
        ok = ok and not fails
    if not a.rzx:
        say('Verify    : no recording: build only (a rebuild; the verify recipe replays the recording)')
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
