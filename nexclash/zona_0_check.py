"""The verifier of nexclash/zona_0.py. Original and build run from one recorded state at every patched place: a draw (time, R, memory,
the note), the whole copy (screen, R, time, when the sprites change), the colour clear, the two boxes. The composite the build shows
(the bare field it copied, the sprites over it) is compared dot for dot with the original's screen. The unit cases draw every picture
both ways at every edge, thirteen figures at once, and run the game's own map change on a whole model of the machine."""
import collections

import numpy as np

from . import hooklib, hwaddr, lookcheck, spritecheck, zona_0 as z
from .zona_0 import BODY, CMP, EDGE, INSIDE, KINDS, LEFT, LINES, OUTLINE, PAT, RAM, S, WIDE

FAST = 6.75                     # 28 MHz over 3.5 with the memory's waits, the slower core's
FRAME = 70908                   # not-address: T of a 128K frame
TOP_T, LINE_T = 63 * 228, 228   # not-address: T from the interrupt to the play area's first line, T a line
SINCE = 5000                    # not-address: T from the interrupt to the copy's call, less than any of the recording
STACK_MAX = 64                  # not-address: bytes below the game's SP nothing lives in
COPY, BACK, FIELD, ISR = S('local.copy.entry'), S('local.copy.back'), S('local.figures.start'), S('local.isr.entry')
WAIT, ZONE, BEEPER = S('local.pass.wait'), S('local.var.zone'), S('local.var.beeper')
MAP_CHANGE, MAP_BACK, NEXT_ZONE = S('local.map.change'), S('local.map.back'), S('local.zone.next')
ORIGIN, ROWS, TABLE = S('local.copy.origin'), S('local.lines.table'), S('local.pictures.table')
BUFFER = S('local.buffer.first') - 2 * 32, 0xFD00       # not-address: the back buffer with the lines around it, up to the vector page
OPERANDS = S('local.operands'), S('local.operands') + 0x200       # not-address: the drawers' code
NAMES = {z.DRAW: 'draws', COPY: 'copies', z.OFF: 'clears', z.READY: 'boxes', z.DONE: 'boxes'}
# where the game itself writes a piece of trail: address -> (the player's?): the other way to know whose a piece is
LAYS = {S('local.lay.' + n): n.startswith('player') for n in ('player_1', 'player_2', 'rival_1', 'rival_2', 'rival_3', 'rival_4', 'rival_5', 'rival_6',
                                                              'rival_7', 'rival_8', 'rival_9')}
UNPACKED, FIELD_DRAW, PLACE = S('local.map.unpacked'), S('local.field.draw'), S('local.var.place')
MAP, VIEW_X, VIEW_Y, RIVALS, NUMBERS = (S('local.' + n) for n in ('map.first', 'var.view_x', 'var.view_y', 'var.rivals', 'tiles.numbers'))
PCS = tuple(NAMES) + (FIELD, ISR, UNPACKED) + tuple(LAYS)
# registers the original's routine leaves changed and the game loads anew before it reads them (games/zona_0.md, `Registers`)
DEAD = {'draws': tuple(range(8)) + tuple(range(16, 24)), 'boxes': tuple(range(8)) + (16, 17), 'copies': (0, 1, 17), 'clears': ()}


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


def window(mem):
    """The play area's lit dots on the screen"""
    b = np.frombuffer(bytes(mem[RAM:RAM + hwaddr.SCREEN_SIZE]), np.uint8)               # not-address: the bitmap
    y = np.arange(LINES)
    rows = (y >> 6) * 2048 + (y & 7) * 256 + (y >> 3 & 7) * 32              # not-address: how the screen's lines lie
    return np.unpackbits(b[rows[:, None] + np.arange(2, 30)], axis=1).astype(bool)


class Next(hooklib.NextModel):
    """hooklib's Next with slot 1 for the set-up's patterns, the sprites' palette and window, and when the sprites were switched on"""

    def __init__(self, sim, patch, **k):
        self.lib = {z.PAT_PAGE + i: patch.extra_banks[z.PAT_BANK][z.PAGE * i:z.PAGE * (i + 1)] for i in (0, 1)}
        self.lib[z.TRAIL_PAGE] = patch.trail_page()
        self.slot, self.colour, self.at, self.under, self.clip, self.on_at = 0xFF, [0] * 256, 0, None, [], None
        self.trail_state()
        hooklib.NextModel.__init__(self, sim, **k)

    def trail_state(self):
        self.low, self.rom_low, self.hue, self.nine, self.trail_clip, self.trail_at = 0xFF, None, [None] * 256, None, [], None

    def nextreg(self, reg, v):
        hooklib.NextModel.nextreg(self, reg, v)
        if reg == 0x50:                         # not-address: slot 0: the trails' page or the ROM
            mem = self.sim.memory
            mem = getattr(mem, 'memory', [mem])[0]          # a 128K machine's slots
            if self.low == 0xFF:
                self.rom_low = bytes(mem[:z.PAGE])
            else:
                self.lib[self.low] = bytes(mem[:z.PAGE])
            mem[:z.PAGE] = self.rom_low if v == 0xFF else self.lib[v]
            self.low = v
        elif reg == 0x44 and self.nr.get(0x43, 0) & 0x70 == 0x30:        # not-address: the tilemap's first palette, nine bits
            if self.nine is None:
                self.nine = v
            else:
                self.hue[self.at] = (self.nine >> 5, self.nine >> 2 & 7, (self.nine & 3) << 1 | v & 1)
                self.nine, self.at = None, self.at + 1 & 255
        elif reg == 0x1B:                       # not-address: the tilemap's window
            self.trail_clip = (self.trail_clip + [v])[-4:]
        elif reg == 0x6B and v & 0x80:          # not-address: the tilemap on
            self.trail_at = self.now()
        elif reg == 0x51:                       # not-address: slot 1
            mem = self.sim.memory
            if self.slot == 0xFF:
                self.under = bytes(mem[z.PAGE:2 * z.PAGE])
            mem[z.PAGE:2 * z.PAGE] = self.under if v == 0xFF else self.lib[v]
            self.slot = v
        elif reg == 0x40:                       # not-address: NextReg number
            self.at = v
        elif reg == 0x41:                       # not-address: NextReg number
            if self.nr.get(0x43, 0) & 0x70 == 0x20:         # not-address: the sprites' first palette
                self.colour[self.at] = v
            self.at = self.at + 1 & 255
        elif reg == 0x19:                       # not-address: NextReg number
            self.clip = (self.clip + [v])[-4:]
        elif reg == 0x15 and v & 1:             # not-address: NextReg number
            self.on_at = self.now()

    def write_port(self, regs, port, value, *x):
        if port & 255 == 0x5B:                  # not-address: sprite patterns
            self.pattern[self.pidx] = value
            self.pidx = (self.pidx + 1) & 0x3FFF        # not-address: the size of the pattern memory
        elif port & 255 == 0xFF:                # not-address: the Next's Timex port: another screen mode
            self.c['the Timex port was written!'] += 1
        else:
            hooklib.NextModel.write_port(self, regs, port, value, *x)

    def sprites(self):
        """[(x, y, pattern place, colours, mirrored)] on show, later in front"""
        out = []
        if self.nr.get(0x15, 0) & 1:
            for a in self.attrs:
                if a[3] & 0x80:
                    if a[3] & 0x40 == 0 or a[4] & 0xBF != 0x80 or a[2] & 0x06:
                        raise ValueError('a sprite of another kind: %s' % a)
                    x = a[0] + 256 * (a[2] & 1)
                    out.append(((x - 512 if x > 448 else x) - 32, (a[1] - 256 if a[1] > 224 else a[1]) - 32,
                                (a[3] & 0x3F) * 2 + (a[4] >> 6 & 1), a[2] >> 4, bool(a[2] & 8)))
        return out

    def trails(self):
        """The tilemap's dots over the play area: 0 = none, else 1 + the palette's entry"""
        nr, out = self.nr, np.zeros((LINES, WIDE), np.int32)
        if not nr.get(0x6B, 0) & 0x80:          # not-address: off
            return out
        if nr[0x6B] != 0x81 or nr[0x6E] & 0x80 == 0 or nr[0x6F] & 0x80 == 0 or nr.get(0x4C) != 0:       # not-address: 40 x 32, two bytes, bank 7
            raise ValueError('a tilemap of another kind')
        page = np.frombuffer(bytes(self.lib[z.TRAIL_PAGE]), np.uint8)
        x = (np.arange(WIDE) + LEFT + 32 + (nr[0x2F] & 3) * 256 + nr[0x30]) % 320        # not-address: a tilemap is 320 x 256 dots
        y = (np.arange(LINES) + 32 + nr[0x31]) % 256                                     # not-address
        at = (nr[0x6E] & 0x3F) * 256 + (y[:, None] // 8 * 40 + x[None, :] // 8) * 2      # not-address
        n, a = page[at % z.PAGE].astype(np.int32), page[(at + 1) % z.PAGE]
        if (a & 0x0E).any():                    # not-address: mirrored or turned
            raise ValueError('a tile of another kind')
        d = page[((nr[0x6F] & 0x3F) * 256 + 32 * n + y[:, None] % 8 * 4 + x[None, :] % 8 // 2) % z.PAGE]                # not-address
        d = np.where(x[None, :] % 2 == 0, d >> 4, d & 15)
        out[:] = np.where(d != 0, 1 + (a >> 4) * 16 + d, 0)
        x0, x1, y0, y1 = self.trail_clip
        sx, sy = np.arange(WIDE) + LEFT + 32, np.arange(LINES) + 32                      # not-address: the borders
        out[:, (sx < 2 * x0) | (sx > 2 * x1 + 1)] = 0
        out[(sy < y0) | (sy > y1)] = 0
        return out

    def trails_in_front(self):
        """Do they cover the sprites (the order of the layers)?"""
        return self.nr.get(0x15, 0) >> 2 & 7 in (3, 4, 5)

    def dots(self, place, mirrored):
        b = np.frombuffer(bytes(self.pattern[PAT * place:PAT * place + PAT]), np.uint8).reshape(16, 8)
        d = np.stack((b >> 4, b & 15), 2).reshape(16, 16)
        return d[:, ::-1] if mirrored else d

    def layer(self):
        """The play area's sprite dots as (entry, colours, sprite number + 1), 0 = see-through"""
        x0, x1, y0, y1 = self.clip
        edge = 64                                           # not-address: room for what lies outside
        full = np.zeros((3, 256 + 2 * edge, 512 + 2 * edge), np.uint8)
        for n, (x, y, place, block, mirrored) in enumerate(self.sprites()):
            d = self.dots(place, mirrored)
            at = full[:, y + edge:y + edge + 16, x + edge:x + edge + 16]
            at[0][d != 0], at[1][d != 0], at[2][d != 0] = d[d != 0], block, n + 1
        full[:, :y0 + edge] = 0                             # the sprite window
        full[:, y1 + edge + 1:] = 0
        full[:, :, :x0 + edge] = 0
        full[:, :, x1 + edge + 1:] = 0
        return full[:, edge:edge + LINES, edge + LEFT:edge + LEFT + WIDE]


def place(get, p, e, d):
    """Where the original's drawer puts picture p (bit 7 mirrored) -> [(x, y)] of its left top dot in the play area; a row of the buffer
    that runs over the right edge goes on at the left, a line down"""
    wide = get(TABLE + 4 * (p & 127) + 1)
    y = d - 256 if d >= 152 else d              # not-address: a line above the area
    if p & 128:
        x = ((e & 0xF8) + 8 * wide & 255) - 8 * wide
        return [(x + 16 - LEFT, y)]
    x = (e & 0xF8) + 8 - LEFT
    return [(x - 256, y + 1)] if e >= 0xE8 else [(x, y)]


def picture_layer(pic, spots, mirrored):
    out = np.zeros((LINES, WIDE), np.uint8)
    q = pic[:, ::-1] if mirrored else pic
    for x, y in spots:
        x, y = x - 1, y - 1                     # the margin
        y0, y1, x0, x1 = max(0, y), min(LINES, y + q.shape[0]), max(0, x), min(WIDE, x + q.shape[1])
        if y0 < y1 and x0 < x1:
            out[y0:y1, x0:x1] = q[y0 - y:y1 - y, x0 - x:x1 - x]
    return out


class Checker:
    """Original and build from one state at every patched place."""

    def __init__(self, patch, collect=0, speed=0):
        from .build import rom48
        from .sk import _rw_simulator
        if patch.art is None:
            raise ValueError('the patch has no pictures yet: apply() it to the snapshot first')
        self.patch, self.rom48 = patch, bytes(rom48())
        self.rom = self.rom48[:z.PAGE] + patch.page
        self.sim = _rw_simulator()(bytearray(0x10000), {}, config={'int_active': 0})       # not-address: 64K
        self.sim.memory[:RAM] = self.rom
        self.nx = Next(self.sim, patch, speed=speed, fast=FAST, t_line=LINE_T, lines=311)       # not-address: lines of a frame
        self.v0, self.v1 = patch.syms['CODE_ORG'], patch.syms['code_end']
        self.vars = bytearray(self.v1 - self.v0)
        self.c, self.ex = collections.Counter(), collections.defaultdict(list)
        self.collect, self.states, self.frame = collect, [], 0
        self.seen, self.own = spritecheck.Passes(), lookcheck.Own()
        self.notes, self.field, self.isr, self.at_pass, self.delta, self.passes = [], None, None, None, 0, []
        self.moments, self.shots, self.laid = {}, {}, {}
        self.replayed = False
        self.start()

    def start(self):
        """The loader stub's set-up, as the Next runs it"""
        p, m, r = self.patch, self.sim.memory, self.sim.registers
        at = p.syms['SETUP_ORG']
        m[RAM:0x10000] = p.ram              # not-address: the game as the loader left it
        m[at:at + len(p.stub_extra)] = p.stub_extra
        sp, back = hwaddr.PRINTER_BUFFER + 64, hwaddr.PRINTER_BUFFER        # not-address: a stack for the set-up
        m[sp:sp + 2] = back.to_bytes(2, 'little')
        r[12], r[24] = sp, at
        while r[24] != back:
            self.sim.opcodes[m[r[24]]]()

    def fail(self, k, info=()):
        self.c[k + '!'] += 1
        if len(self.ex[k]) < 5:
            self.ex[k].append((self.frame,) + tuple(info))

    def on_pc(self, pc, sim):
        t = sim.registers[25]
        if pc == ISR:
            self.isr = t
        elif pc in LAYS:
            hl, ix = (sim.registers[i] << 8 | sim.registers[i + 1] for i in (6, 8))
            self.laid[hl] = 0 if LAYS[pc] else flat(sim.memory)[ix + 7]          # not-address: a rival's number in its record
        elif pc == UNPACKED:
            self.laid = {}                      # a zone begins: no trail yet
        elif pc == FIELD:
            self.field = flat(sim.memory)[BUFFER[0]:BUFFER[1]]
        else:
            if pc == COPY:
                now = self.frame * FRAME + t
                if self.at_pass is not None:
                    self.passes.append((now - self.at_pass, self.delta))
                self.at_pass, self.delta = now, 0
            self.step(pc, list(sim.registers), flat(sim.memory), t - self.isr if self.isr is not None and t >= self.isr else None)

    def patched(self, pc, R, mem, stop):
        """The build's code from the original's state, its buffer the bare field, its own variables -> what went wrong or None"""
        m, r, ops = self.sim.memory, self.sim.registers, self.sim.opcodes
        m[RAM:] = mem[RAM:]
        if self.field is not None:
            m[BUFFER[0]:BUFFER[1]] = self.field
        m[self.v0:self.v1] = self.vars
        for a, _old, new in self.patch.sites:
            m[a:a + len(new)] = new
        r[:] = R
        self.nx.t_last = R[25]
        r[24] = pc
        for _ in range(60000):                  # not-address: instruction budget
            p = r[24]
            if p == stop:
                self.vars[:] = m[self.v0:self.v1]
                return None
            ops[m[p]]()
        return 'the patched code did not come back'

    def step(self, pc, R, mem, since=None):
        nx, c, name = self.nx, self.c, NAMES[pc]
        c[name] += 1
        mem = self.rom48 + bytes(mem[RAM:])
        stop = mem[R[12]] | mem[R[12] + 1] << 8 if pc == z.DRAW else BACK if pc == COPY else pc + 3
        if pc == COPY and len(self.states) < self.collect and self.notes:
            self.states.append((list(R), mem, self.field, dict(self.moments)))
        if pc == z.DRAW:
            self.moments['draw'] = list(R)
        nx.real, nx.t_last, nx.on_at, nx.trail_at = nx.now(), R[25], None, None
        t0, was = nx.real, nx.nr[7] & 3
        self.began = t0
        err = self.patched(pc, R, mem, stop)
        mo, ro = quick_run(mem, R, pc, stop)
        if err:
            return self.fail(err, (name,))
        m, r = self.sim.memory, list(self.sim.registers)
        orig, spent = ro[25] - R[25], nx.now() - t0
        c['T original'] += orig
        c['T build'] += round(spent)
        self.delta += spent - orig
        c['T of ' + name] += round(spent - orig)
        c['most T over, ' + name] = max(c['most T over, ' + name], round(spent - orig))
        c['most T under, ' + name] = max(c['most T under, ' + name], round(orig - spent))
        if not was and (pc == z.DRAW and orig > 1500 or pc == COPY and not mem[BEEPER]) and abs(spent - orig) > 700:        # not-address: T
            self.fail('the time is not the original\'s', (name, round(spent), orig))
        if nx.nr[7] & 3 != was:
            self.fail('speed not given back', (name, nx.nr[7]))
        d = [(i, ro[i], r[i]) for i in CMP if i not in DEAD[name] and ro[i] != r[i]]
        if d:
            self.fail('registers differ', (name, d) + ((R[0], R[4], R[5]) if pc == z.DRAW else (mem[BEEPER],)))
        for a, _old, new in self.patch.sites:
            m[a:a + len(new)] = mem[a:a + len(new)]
        if bytes(m[:RAM]) != self.rom:
            self.fail('the ROM was written', (name,))
            m[:RAM] = self.rom
        a, b = bytearray(mo), bytearray(m)
        areas = [(0, RAM), (self.v0, self.v1), (R[12] - STACK_MAX, R[12]), BUFFER, (RAM, RAM + hwaddr.SCREEN_SIZE)]       # the buffer and the bitmap are compared as pictures
        if pc == z.DRAW:
            areas.append(OPERANDS)
            if self.field is not None and b[BUFFER[0]:BUFFER[1]] != self.field:
                self.fail('the buffer was written', (name,))
        for lo, hi in areas:
            a[lo:hi] = b[lo:hi] = bytes(hi - lo)
        if a != b:
            where = [i for i in range(RAM, len(a)) if a[i] != b[i]]
            self.fail('memory differs', (name, len(where), ['%04X' % i for i in where[:6]]))
        if pc == z.DRAW:
            self.drawn(R, mem, mo)
        elif pc == COPY:
            self.copied(R, mem, mo, m, since)
        elif pc == z.OFF:
            self.notes = []
            if nx.trails().any():
                self.fail('trails on show after a clear', (int((nx.trails() != 0).sum()),))
            if nx.sprites():
                self.fail('sprites on show after a clear', (len(nx.sprites()),))
        else:
            self.boxed(pc, mo, m)
        for k, v in list(nx.c.items()):
            if v and k.endswith('!'):
                self.fail(k.rstrip('!'), (name, v))
                nx.c[k] = 0

    def drawn(self, R, mem, mo):
        """The note against the call, and the picture the build has against what the original's drawer did to the buffer"""
        p, d, e = R[0], R[4], R[5]
        self.notes.append((p, e, d))
        at, n = self.patch.syms['v_notes'] - self.v0, self.vars[self.patch.syms['v_n'] - self.v0]
        if n != len(self.notes) or tuple(self.vars[at + 3 * n - 3:at + 3 * n]) != (p, e, d):
            self.fail('the note is not the call', ((p, e, d), n, len(self.notes)))
        name = self.name(p)
        if name is None:
            return self.fail('a picture the build does not have', (p,))
        before, after = self.view(mem), self.view(mo)
        lay = picture_layer(self.patch.art.boxes[name], place(mem.__getitem__, p, e, d), p & 128)
        got = np.where(lay == BODY, True, np.where((lay == INSIDE) | (lay == EDGE), False, before))
        differ = (got != after) & (lay != OUTLINE) & (self.filled(mem, (p, e, d)) == 0)
        if differ.any() and not (e >= 0xE8 and d >= 152):   # not-address: a figure over the top edge that runs over the right one: the row above the
            yy, xx = [int(v[0]) for v in np.nonzero(differ)]            # area shows as line 0 at the left edge here, the original leaves it out
            self.fail('the picture is not the original\'s figure', (name, p >> 7, 'x %d y %d' % (e, d), int(differ.sum()), (xx, yy)))
        self.c['figure dots compared'] += int((lay != 0).sum())

    def filled(self, mem, note):
        """The dots of a figure's closed gap, black here and field in the original (zona_0.SOLID)"""
        p, e, d = note
        dots = self.patch.art.filled.get(self.name(p))
        return 0 if dots is None else picture_layer(dots, place(mem.__getitem__, p, e, d), p & 128)

    @staticmethod
    def name(p):
        p = z.SAME.get(p & 127, p & 127)
        k = z.KIND.get(p)
        return k and '%s:%d' % (k, p)

    @staticmethod
    def view(mem):
        """The part of the back buffer the copy shows"""
        at = mem[ORIGIN] | mem[ORIGIN + 1] << 8
        b = np.frombuffer(bytes(mem[at:at + 32 * LINES]), np.uint8).reshape(LINES, 32)
        return np.unpackbits(b[:, :WIDE // 8], axis=1).astype(bool)

    def composite(self, mem):
        """-> (lit dots of the build's play area as the original's one ink would show them, the sprite layer)"""
        lay, trail = self.nx.layer(), self.nx.trails() != 0
        boxes = lay[1] == KINDS.index('box')
        lit = np.where(boxes, lay[0] == INSIDE, lay[0] == BODY)
        got = np.where(lay[0] != 0, lit, window(mem) | trail)
        return (got | trail if self.nx.trails_in_front() else got), lay

    def trailed(self, mem):
        """The trails on show against the original: each dot is lit in its bare field, has the hue of the vehicle that laid the piece (as
        the game's own writes told, `laid`; without them the piece's number), and what stays white in such a piece is the floor's line"""
        nx, c = self.nx, self.c
        got = nx.trails()
        if not self.patch.trails:
            if got.any():
                self.fail('trails shown in the plain build')
            return
        word = lambda a: mem[a] | mem[a + 1] << 8       # noqa: E731
        x0, y0 = word(VIEW_X), word(VIEW_Y)
        gy, gx = np.mgrid[0:LINES, 0:WIDE]
        gx, gy = gx + 8 + x0 % 16, gy + y0 % 8          # not-address: dots into the first cell shown
        cell = MAP + (y0 // 8 + gy // 8) * 72 + x0 // 16 + gx // 16      # not-address: 72 cells a row
        m = np.frombuffer(bytes(mem), np.uint8)
        v = m[cell]
        piece = (v >= 2) & (v < 0xC0)           # not-address: not floor, not the arena
        who = np.full(v.shape, -1)
        for a in np.unique(cell[piece]).tolist():
            n = self.laid.get(a, -1) if self.laid or self.replayed else mem[a] >> 5 if mem[a] < 0xA0 or mem[RIVALS] >= 5 else -1       # not-address: arena walls
            if n >= 0:
                who[cell == a] = n
        want = [nx.hue[16 * n + 1] for n in range(6)]
        lit = self.view(self.shown_field(mem))
        shape = m[S('local.tiles.first') + 16 * m[NUMBERS + v.astype(np.int64)].astype(np.int64) + gy % 8 * 2 + gx % 16 // 8] >> (7 - gx % 8) & 1     # not-address
        ground = (m[S('local.tiles.first') + gy % 8 * 2 + gx % 16 // 8] | m[S('local.tiles.first') + 16 + gy % 8 * 2 + gx % 16 // 8]) >> (7 - gx % 8) & 1    # not-address
        if (lit != (shape != 0)).any() and self.field is not None:
            self.fail('the cells are not where the field is', (int((lit != (shape != 0)).sum()),))
        shown = got != 0
        if (shown & ~lit).any():
            self.fail('a trail\'s dot the original does not have', (int((shown & ~lit).sum()),))
        if (shown & (who < 0)).any():
            self.fail('a hue on what no vehicle laid', (int((shown & (who < 0)).sum()),))
        owner = np.where(shown, (got - 1) // 16, -1)
        entry = np.where(shown, (got - 1) % 16, 1)
        if (shown & (who >= 0) & (owner != who)).any() or (entry != 1).any():
            self.fail('the hue is another vehicle\'s', (int((shown & (owner != who)).sum()),))
        for n in range(6):
            kind = z.VEHICLES[n]
            if want[n] != z.TRAILS[kind]:
                self.fail('the hue is not its vehicle\'s kind\'s', (n, want[n]))
        left = (who >= 0) & lit & ~shown
        if (left & (ground == 0)).any():
            self.fail('a trail\'s dot without its hue', (int((left & (ground == 0)).sum()),))
        c['trail dots compared'] += int(shown.sum())
        c['trail dots left to the floor'] += int(left.sum())
        for n in np.unique(who[shown]).tolist():
            c['copies with a trail of vehicle %d' % n] += 1
        c['most trail dots'] = max(c['most trail dots'], int(shown.sum()))

    def shown_field(self, mem):
        """The memory with the bare field in the buffer"""
        if self.field is None:
            return mem
        return bytes(mem[:BUFFER[0]]) + self.field + bytes(mem[BUFFER[1]:])

    def copied(self, R, mem, mo, m, since):
        """The frame after the copy: field and sprites against the original's screen, and when the sprites changed"""
        nx = self.nx
        shown, lay = self.composite(m)
        orig = window(mo)
        self.trailed(mem)
        want, slip = np.zeros((LINES, WIDE), np.uint8), np.zeros((LINES, WIDE), bool)
        own, kinds = np.zeros((LINES, WIDE), np.uint8), np.zeros((LINES, WIDE), np.uint8)
        for i, (p, e, d) in enumerate(self.notes):
            name = self.name(p)
            if name is None:
                continue
            q = picture_layer(self.patch.art.boxes[name], place(mem.__getitem__, p, e, d), p & 128)
            slip |= self.filled(mem, (p, e, d)) != 0
            want[q != 0], own[q != 0], kinds[q != 0] = q[q != 0], i + 1, KINDS.index(name.split(':')[0])
        if (want != lay[0]).any() or (kinds != lay[1]).any():
            yy, xx = [int(v[0]) for v in np.nonzero((want != lay[0]) | (kinds != lay[1]))]
            self.fail('the sprites are not the figures drawn', (self.notes, (xx, yy)))
        differ = (shown != orig) & (lay[0] != OUTLINE) & ~slip
        wrapped = any(e >= 0xE8 and d >= 152 for _p, e, d in self.notes)       # not-address: see drawn()
        if differ.any() and not wrapped:
            yy, xx = [int(v[0]) for v in np.nonzero(differ)]
            self.fail('the picture is not the original\'s screen', (self.notes, int(differ.sum()), (xx, yy)))
        if bytes(mo[S('local.attrs'):S('local.attrs') + 768]) != bytes(m[S('local.attrs'):S('local.attrs') + 768]):       # not-address: the colour file
            self.fail('colours differ')
        for i, (p, _e, _d) in enumerate(self.notes):
            name = self.name(p)
            mine = own == i + 1
            if name is None or not mine.any():
                continue
            have = mine & (lay[0] != 0)
            self.seen.add(self.frame, [name], [name] if have.any() else [])
            if self.c['copies'] % 8 == 1:       # not-address: every eighth copy
                box = mine & (lay[0] != OUTLINE)
                self.own.add(self.frame, name.split(':')[0], zip(*(v.tolist() for v in np.nonzero(have & (lay[0] == BODY)))),
                             zip(*(v.tolist() for v in np.nonzero(box & orig))))
        # the old picture is on show until the beam has passed the play area, the new one from its next first line on
        if nx.on_at is None:
            self.fail('the copy did not show the sprites', ())
        elif since is not None:
            self.c['earliest copy, T after the interrupt'] = min(self.c['earliest copy, T after the interrupt'] or 10 ** 6, round(since))
            begun = since + max(nx.on_at, nx.trail_at or 0) - self.began
            self.c['changes timed'] += 1
            self.c['first change, T after the interrupt'] = min(self.c['first change, T after the interrupt'] or 10 ** 6, round(begun))
            self.c['last change, T after the interrupt'] = max(self.c['last change, T after the interrupt'], round(begun))
            if not TOP_T + LINES * LINE_T <= since + nx.on_at - self.began <= begun < FRAME + TOP_T - LINE_T:
                self.fail('the sprites change while the beam draws the play area', (round(begun),))
        self.c['most figures'] = max(self.c['most figures'], len(self.notes))
        self.c['most sprites'] = max(self.c['most sprites'], len(nx.sprites()))
        lines = np.zeros(256 + 32, np.int32)
        for _x, y, *_ in nx.sprites():
            lines[max(0, y):max(0, y + 16)] += 1
        self.c['most sprites on a line'] = max(self.c['most sprites on a line'], int(lines.max()))
        self.last = (shown, lay, orig)
        self.notes = []

    def boxed(self, pc, mo, m):
        """The box in front of whatever stands there, all else as before it"""
        shown, lay = self.composite(m)
        x, y = z.BOXES[pc == z.DONE][2:]
        w = 56 if pc == z.READY else 48         # not-address: dots
        at = (slice(y, y + 24), slice(x - LEFT, x - LEFT + w))        # not-address: its lines
        if (lay[1][at] != KINDS.index('box')).any() or (shown[at] != window(mo)[at]).any():
            self.fail('the box is not in front of the figures', ('%04X' % pc,))
        inside = np.zeros((LINES, WIDE), bool)
        inside[at] = True
        if ((lay[1] == KINDS.index('box')) & (lay[0] != 0) & ~inside).any():
            self.fail('the box is too large', ('%04X' % pc,))
        self.c['figure dots under a box'] += int(((self.last[1][0] != 0) & inside).sum()) if hasattr(self, 'last') else 0

    def result(self):
        self.c['frames'] = self.frame
        return self.c, dict(self.ex)


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """Replay the original -> (Counter, examples[, states]); failures end in '!'."""
    from . import rzx as RZ
    chk = Checker(patch, collect)
    chk.replayed = True

    def frame_end(_sim):
        chk.frame += 1
        chk.isr = None
        if progress and not chk.frame % 2000:       # not-address: frames between progress lines
            progress(chk.frame, chk.c)
    n, err = RZ.trace(rzx_path, PCS, chk.on_pc, stop=stop, on_frame_end=frame_end)
    chk.frame = n
    if err:
        chk.fail('replay stopped', (err,))
    verify.last = chk
    c, ex = chk.result()
    return (c, ex, chk.states) if collect else (c, ex)


# ---- a whole machine: free runs of the original and of the build --------------------------------------------------------------

KEYS = {'SPACE': (0x7F, 1), 'O': (0xDF, 2), 'P': (0xDF, 1), 'Q': (0xFB, 1), 'A': (0xFD, 1), 'F': (0xFD, 8), 'ENTER': (0xBF, 1), 'L': (0xBF, 2),
        'K': (0xBF, 4), 'I': (0xDF, 4)}     # not-address: half row, bit


class Machine(Next):
    """A 128K with its banks, keys and interrupts; patch None: the original on the 48K ROM"""

    def __init__(self, banks, regs, patch=None):
        from . import designsim
        from .sk import _rw_simulator
        from .build import rom48
        block = bytearray(0x28000)              # not-address: eight banks and two ROMs
        for i, b in banks.items():
            block[RAM * i:RAM * i + RAM] = b
        block[0x20000:0x24000] = bytes(rom48())[:z.PAGE] + patch.page if patch else bytes(rom48())       # not-address: the ROM the game runs
        self.block, self.keys, self.stops, self.frames = block, (), {}, 0
        self.game = designsim._Memory(block, 0x10)          # not-address: the paging the game keeps
        sim = _rw_simulator()(self.game, config={'int_active': 0})
        if patch:
            made = Checker(patch).nx
            Next.__init__(self, sim, patch, fast=FAST, t_line=LINE_T, lines=311)       # not-address: lines of a frame
            self.pattern, self.colour, self.clip, self.nr = made.pattern, made.colour, made.clip, dict(made.nr)
            self.lib, self.hue, self.trail_clip = made.lib, made.hue, made.trail_clip
        else:
            self.slot, self.colour, self.at, self.under, self.clip, self.on_at, self.lib = 0xFF, [0] * 256, 0, None, [0, 255, 0, 191], None, {}
            self.trail_state()
            hooklib.NextModel.__init__(self, sim, fast=FAST)
        sim.registers[:] = regs
        sim.registers[25] = 0
        self.t_last = 0

    def read_port(self, regs, port):
        if port & 1 == 0:
            v = 0xFF
            for k in self.keys:
                row, bit = KEYS[k]
                if (port >> 8) & (row ^ 0xFF) == 0:
                    v &= ~bit
            return v
        return Next.read_port(self, regs, port)

    def write_port(self, regs, port, value, *x):
        if port & 0x8002 == 0:                  # not-address: the 128K's paging port
            self.game.out7ffd(value)
        else:
            Next.write_port(self, regs, port, value, *x)

    def run(self, frames, keys=None, until=None):
        """Frames with an interrupt before each; stops = {address: f()}; f() true ends the run"""
        r, ops, m = self.sim.registers, self.sim.opcodes, self.sim.memory
        for _ in range(frames):
            self.keys = keys(self.frames) if keys else ()
            if r[26]:
                if m[r[24]] == 0x76:                    # not-address: HALT
                    r[24] = r[24] + 1 & 0xFFFF
                self.sim.accept_interrupt(r, m, 0)
            self.start_t = self.now()
            end = (self.frames + 1) * FRAME
            stops = self.stops
            while self.now() < end:
                for _i in range(64):                    # not-address: instructions between looks at the clock
                    p = r[24]
                    if p in stops and stops[p]():
                        return True
                    if m[p] == 0x76 and r[26]:          # not-address: HALT: the rest of the frame
                        self.real = float(end)
                        self.t_last = r[25]
                        break
                    ops[m[p]]()
            self.frames += 1
        return False


STATE = S('local.var.state')                    # the game's variables
SKIP = ('F', 'ENTER', 'L', 'K', 'P', 'O', 'I')   # held together the game itself ends the zone as done (the test behind its pass)


def tour_keys(f):
    """Fire now and then (it starts the game and ends every wait), the game's own zone-end keys between"""
    f %= 60                                     # not-address: frames
    return ('SPACE',) if f < 12 else SKIP if 24 <= f < 48 else ()


def tour(patch, snap, changes=3, most=6000, look=None):
    """The game's own map change, run: original and build side by side from the start through all fifteen zones by keys alone (nothing
    poked), so through each swap of the packs with a bank over the patched places -> (faults, [(frame, zone)] of each, runs)"""
    out, seen = [], []
    for p in (None, patch):
        banks = {i: bytearray((p.banks if p else snap.banks)[i]) for i in range(8)}
        k = Machine(banks, start_registers(snap), p)
        k.maps, k.passes, k.zones = [], [], set()

        def at_wait(k=k):
            m = k.sim.memory
            k.zones.add(m[ZONE])
            k.passes.append((m[ZONE], bytes(m[a] for a in range(STATE, STATE + 0x60)), len(k.sprites()), int((k.trails() != 0).sum()) if p else 0))     # not-address: the variables' bytes
            return look(k) if look else False

        def at_map(k=k, p=p):
            m = k.sim.memory
            now = {b: bytes(k.block[RAM * b:RAM * b + RAM]) for b in (0, 2, 3, 4, 7)}      # not-address: the packs' banks
            whole = all(bytes(m[a + i] for i in range(len(new))) == new for a, _o, new in (p.sites if p else ()))
            if p:                               # the pack that stood in bank 7
                now[7] = bytes(k.block[RAM * z.PACK_BANK:RAM * z.PACK_BANK + z.PACK]) + now[7][z.PACK:]
            k.maps.append((k.frames, m[ZONE], now, whole, len(k.sprites()) + int(k.trails().any())))
            return len(k.maps) == changes
        k.stops = {WAIT: at_wait, MAP_BACK: at_map}
        k.run(most, tour_keys)
        k.stops.pop(MAP_BACK)
        k.run(200, lambda f: ('SPACE',) if f % 40 < 12 else ())         # not-address: frames: the next zone comes up
        seen.append(k)
    o, b = seen
    if len(o.maps) != changes or len(b.maps) != changes:
        out.append('map changes seen: %d / %d of %d' % (len(o.maps), len(b.maps), changes))
    places = [(a, len(new)) for a, _old, new in patch.sites]
    for (fo, zo, now, _w, _s), (fb, zb, got, whole, sprites) in zip(o.maps, b.maps):
        if zo != zb:
            out.append('another zone: %d / %d' % (zo, zb))
        if not whole:
            out.append('the hooks are not whole after the map change to zone %d' % zb)
        if sprites:
            out.append('sprites or trails on show in the map change to zone %d' % zb)
        for n in now:
            x, y = bytearray(now[n]), bytearray(got[n])
            if n == 2:                          # not-address: the patched places aside; the packs start in this bank
                x, y = x[0x2A42:], y[0x2A42:]
            elif n == 0:                        # not-address: the packs' end
                x, y = x[:0x1539], y[:0x1539]
            if x != y:
                out.append('bank %d differs in %d bytes after the map change to zone %d' % (n, sum(q != r for q, r in zip(x, y)), zb))
    return out, places, (o, b)


def start_registers(snap):
    """The snapshot's registers in the simulator's order"""
    w = lambda v: (v >> 8, v & 255)       # noqa: E731
    r = [0] * 29
    r[0], r[1] = snap.a, snap.f
    for i, v in ((2, snap.bc), (4, snap.de), (6, snap.hl), (8, snap.ix), (10, snap.iy), (18, snap.bc_), (20, snap.de_), (22, snap.hl_)):
        r[i:i + 2] = w(v)
    r[16], r[17] = snap.a_, snap.f_
    r[12], r[14], r[15], r[24], r[26], r[27] = snap.sp, snap.i, snap.r, snap.pc, snap.iff1, snap.im
    return r


# ---- unit cases and broken builds ----------------------------------------------------------------------------------------

UNIT_EX = {}


def unit_tests(patch, states=(), enough=None):
    """On a recorded state: every picture both ways, inside and at every edge, at the four speeds, each with its copy, for the tune and
    for the beeper; thirteen figures at once and a short list after a long one; the boxes over figures; the clear."""
    chk = Checker(patch)
    if not states:
        chk.fail('the case could not run', ('no recorded state',))
        states = [([0] * 29, bytes(0x10000), None, {})]     # not-address: 64K
    R0, mem0, field, moments = states[0]
    mem0 = bytearray(mem0)
    chk.field = field
    if field is not None:
        mem0[BUFFER[0]:BUFFER[1]] = field
    draw = list(moments.get('draw', R0))
    back = 0x5F00                               # not-address: a made call's stack and return address, in the game's stack

    def full():
        return enough and sum(v for n, v in chk.c.items() if n.endswith('!')) >= enough

    def figures(todo, beeper=0, speed=0, base=None):
        """The draws one after another into the original's buffer, then the copy"""
        chk.nx.set_speed(speed)
        mem = bytearray(base or mem0)
        mem[BEEPER] = beeper
        for p, e, d in todo:
            R = list(draw)
            R[0], R[4], R[5], R[12] = p, d, e, back
            mem[back:back + 2] = BACK.to_bytes(2, 'little')
            chk.step(z.DRAW, R, bytes(mem))
            mem = bytearray(quick_run(mem, R, z.DRAW, BACK)[0])
        chk.step(COPY, list(R0), bytes(mem), None if speed else SINCE)
        return mem

    def trails():
        """Every piece of every vehicle, whole screens of them, at each place in a cell, with three rivals and with five, for the tune
        and the beeper; the field drawn by the game's own code"""
        n = 0
        for five in (0, 1):
            for x in (152, 160, 168, 432):              # not-address: the player's places: the cell's left and right half, the arena's side
                for y in (96, 100, 104, 300):           # not-address
                    for full_ in (0, 1, 2):
                        n += 1
                        mem = bytearray(mem0)
                        mem[MAP:MAP + 5184] = bytes((i // 72 + i % 72) & 1 for i in range(5184))         # not-address: 72 x 72 cells of floor
                        for i in range(5184) if full_ else ():                                           # not-address
                            v = i * 7 + i // 72 * 11 + n
                            if full_ == 2 or v % 5 == 0:
                                mem[MAP + i] = (v % 6) << 5 | (v // 6 % 0x18 if v % 6 else 2 + v // 6 % 6)          # not-address: a vehicle, a piece
                        mem[RIVALS] = 5 if five else 3
                        mem[PLACE:PLACE + 4] = x.to_bytes(2, 'little') + y.to_bytes(2, 'little')
                        R = list(draw)
                        R[12] = back
                        mem[back:back + 2] = BACK.to_bytes(2, 'little')
                        mem = bytearray(quick_run(mem, R, FIELD_DRAW, BACK)[0])
                        chk.field = bytes(mem[BUFFER[0]:BUFFER[1]])
                        m = figures([(1, 104, 70), (12, 90, 40), (32, 120, 100), (38, 96, 96)] if n % 3 == 0 else [], n % 4 == 0, base=mem)
                        if n % 4 == 3:          # not-address: the texts and the clear over whole screens of trails
                            shown = quick_run(m, list(R0), COPY, BACK)[0]
                            pc = z.READY if n % 8 == 3 else z.DONE           # not-address
                            R = list(R0)
                            R[8], R[9] = S('local.text.ready' if pc == z.READY else 'local.text.done').to_bytes(2, 'big')
                            chk.step(pc, R, bytes(shown))
                            chk.step(z.OFF, list(R0), bytes(m))
                        if full():
                            break
        chk.field = field

    try:
        n = 0
        for p in sorted(z.KIND):
            h, w, _at = z.shape(mem0.__getitem__, p)
            for mirrored in (0, 128) if z.KIND[p] in z.SOLID else (0,):        # not-address: the game mirrors cars alone
                for e, d in ((104, 60), (0, 0), (8, 256 - h + 1), (16, 256 - 5), (239, 144 - h), (223, 144 - h + 1), (232, 40), (240, 143),
                             (255, 70), (200, 256 - h), (96, 144), (47, 215)):
                    n += 1
                    figures([(p | mirrored, e, d & 255)], beeper=n % 5 == 0, speed=n % 4)
                    if full():
                        break
                if full():
                    break
            if full():
                break
        many = [(p | (i % 2) << 7, 24 + 13 * i, 8 + 10 * i) for i, p in enumerate((12, 13, 16, 17, 25, 1, 38, 32, 33, 32, 33, 32, 33))]
        many = [(p & 127 if z.KIND[p & 127] not in z.SOLID else p, e, d) for p, e, d in many]
        trails()
        for beeper in (0, 1):
            m = figures(many, beeper)
            R = list(R0)
            mo, ro = quick_run(m, R, COPY, BACK)
            for pc in (z.READY, z.DONE):
                R = list(R0)
                R[8], R[9] = [v for v in S('local.text.ready' if pc == z.READY else 'local.text.done').to_bytes(2, 'big')]
                figures(many, beeper)
                chk.step(pc, R, bytes(mo))
            figures(many[:1], beeper)
            figures([], beeper)
            figures(many[3:6], beeper)
            chk.step(z.OFF, list(R0), bytes(m))
            figures(many[2:4], beeper)
    except (IndexError, ValueError, KeyError) as e:
        chk.fail('the case could not run', (repr(e),))
    UNIT_EX.clear()
    UNIT_EX.update(chk.ex)
    unit_tests.last = chk
    u = collections.Counter({k_[:-1] + ' FAIL!': v for k_, v in chk.c.items() if k_.endswith('!')})
    u['unit cases'] = sum(chk.c[n] for n in set(NAMES.values()))
    return u


NOP = b'\0'
NEGATIVES = (('a figure drawn by the game and no sprite', dict(unhook=(z.DRAW,))),
             ('the place not noted', dict(poke={'neg_note': NOP})),
             ('the draw\'s time not given back', dict(poke={('neg_wait', 3): NOP * 2})),
             ('IX lost', dict(poke={'neg_wait': b'\xdd\x23'})),
             ('the port that sets a screen mode on the Next is written', dict(unhook=(z.PORT_A,))),
             ('the sprites never change', dict(poke={'neg_show': NOP * 3})),
             ('the list is not emptied by the copy', dict(poke={'neg_n': NOP * 3})),
             ('sprites of a longer list stay', dict(poke={'neg_off': NOP * 8})),
             ('sprites stay on over a clear', dict(poke={('neg_hide', 3): b'\1'})),
             ('trails stay on over a clear, so into the next zone', dict(poke={('neg_dark', 3): b'\x81'})),
             ('a trail in another vehicle\'s hue', dict(swap=(b'\xe6\xe0\x0f', b'\xe6\x00\x0f'))),
             ('the arena\'s own walls in a hue', dict(poke={('neg_five', 1): b'\0'})),
             ('the trails of the picture before', dict(poke={'neg_flip': NOP})),
             ('the trails a place beside the field', dict(poke={('neg_x', -1): b'\x19'})),
             ('the trails never change', dict(poke={'neg_trail': NOP * 3})),
             ('the layers\' order: trails over a text and the figures', dict(poke={('neg_on', 3): b'\x11'})),
             ('the clear is not hooked', dict(unhook=(z.OFF,))),
             ('a box behind the figures', dict(poke={'neg_box': NOP * 3})),
             ('the READY box is not hooked', dict(unhook=(z.READY,))),
             ('the OK box is not hooked', dict(unhook=(z.DONE,))),
             ('the sprites change before the copy', dict(poke={'t_half': NOP})),
             ('the copy\'s wait is not shortened', dict(unhook=(z.DELAY,))))


def applied(patch, z80):
    from . import z80tonex as zt
    patch.apply(zt.Z80Snapshot(z80))
    return patch


def negative_patches(z80):
    return [(n, applied(z.Patch(**k), z80)) for n, k in NEGATIVES]


# ---- the judgement ----------------------------------------------------------------------------------------------------------

VIS_METHOD = 'every figure draw of the recording: the back buffer after the build\'s hook against the bare field before it'


def pace(passes):
    """From copy to copy, at most 12 frames: the original's time over the build's -> (passes, mean, [each third's])"""
    q = [(o, o + d) for o, d in passes if 0 < o < 12 * FRAME and o + d > 0]
    ratio = lambda v: round(sum(o for o, _b in v) / sum(b for _o, b in v), 4) if v else 0       # noqa: E731
    k = len(q) // 3 or 1
    return len(q), ratio(q), [ratio(q[k * i:k * (i + 1)]) for i in range(3)]
