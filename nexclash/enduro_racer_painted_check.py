"""Enduro Racer, "Painted scenery": the build with the line on, and its check. Every update of the recording runs twice from the recorded state, as the
game and as patched; the painted view is worked out from the game's memory and the paintings themselves (enduro_racer_painted.scene), its plots and
texts from the original's run, and every dot of it compared; the game's memory, screen and registers have to be the original's."""
import functools
import os
import random
from collections import Counter

from . import enduro_racer as er, enduro_racer_painted as pp, hooklib, nxb, nxbreader, hwaddr
from .dma import SimDMA

S, T = er.S, er.T
# site, the opcode, the hook, bytes of NOP behind it
OWN = (('local.marks.call', 0xCD, 'h_road', 0), ('local.glyph.entry', 0xCD, 'h_glyph', 0), ('local.big.entry', 0xCD, 'h_big', 1),
       ('local.wipe.step', 0xCD, 'h_wipe', 1), ('local.panel.clear', 0xCD, 'h_panel', 0),
       # the pages outside the race
       ('local.wipe.next', 0xC3, 'h_next', 0), ('local.rise.call', 0xCD, 'h_rise', 0), ('local.menu.lines', 0xCD, 'h_menu', 0),
       ('local.box.a', 0xCD, 'h_box', 0), ('local.box.b', 0xCD, 'h_box', 0), ('local.bar.on', 0xCD, 'h_bar', 0),
       ('local.bar.off.a', 0xCD, 'h_unbar', 0), ('local.bar.off.b', 0xCD, 'h_unbar', 0))
JUMPS = ('local.irq.in', 'local.irq.out')  # jumped to, not called: the game's interrupt stack stays the original's below its pointer too
LEFT_OUT = ('local.text.a', 'local.text.b', 'local.over.entry')         # sites of the build without the line
START = S('local.marks.call')           # an update here begins with the marks on the ground: all of the road is worked out
SYMS = ('PACKRUN', 'nxb_crc', 'nxb_path', 'nxb_ids', 'NXB_MAXE')
IRQ_LINE = 248                          # the beam's line at an interrupt (50 Hz)


class Painted(er.Patch):
    """The build with "Painted scenery" on: the painted hooks' page at 0x2000. pack: bank 8 (reader_bank)."""

    def __init__(self, options=(), profile=None, pack=None, music=None, move=False):
        hooks = (profile or er.load_profile())['painted_hooks']
        er.Patch.__init__(self, options, profile, rules={}, pack=pack or pp.reader_bank(hooks), music=music, move=move)
        old, self.syms = self.syms, {k: int(v, 16) for k, v in hooks['syms'].items()}
        self.pack = self.extra_banks[pp.PACK_BANK]
        self.code = bytearray(self.pack[pp.PAGE:])
        self.slot1 = (pp.HOOK, self.syms['regblock'])
        self.page = bytes(self.code)
        hook, sites = {}, []
        for name, op, to in er.SITES:
            if name not in LEFT_OUT:
                hook[S(name)] = bytes([0xC3 if name in JUMPS else op]) + self.syms['h_irq' if to == 'h_isr_in' else to].to_bytes(2, 'little') + b'\0' * er.NOP_AFTER.get(name, 0)
        drop = {S(name) for name in LEFT_OUT}
        for at, was, new in self.sites:
            if at not in drop:
                sites.append((at, was, hook.get(at, new)))
        for name, op, to, n in OWN:
            sites.append((S(name), T.expected(name), bytes([op]) + self.syms[to].to_bytes(2, 'little') + bytes(n)))
        self.sites = sites
        assert old


class Machine(hooklib.NextModel):
    """The Next with the painted build's pages, Layer 2 and the DMA. The simulator's 64K are what is mapped."""

    def __init__(self, sim, pages, speed=0, line=0):
        self.pages, self.slots, self.taken = pages, {1: pp.HOOK, 4: 4, 6: 0, 7: 1}, Counter()
        self.pal, self.pal_at, self.pal_half, self.l2, self.clip, self.clip_at = [[0] * 256 for _ in range(8)], 0, None, 0, [0, 255, 0, 191], 0
        hooklib.NextModel.__init__(self, sim, speed=speed, line=line)
        self.line_ = line
        self.copier = SimDMA(sim, {'nr': self.nr})      # its time too: five clocks a byte at 28 MHz
        er.low_z80n().install(sim, self.nextreg)

    def nextreg(self, reg, v):
        if er.low_slots(self, reg, v, pp.HOOK):
            pass
        elif 0x50 <= reg <= 0x57:
            slot = reg - 0x50
            if slot not in self.slots or slot == 1:
                raise ValueError('page %d put at slot %d' % (v, slot))
            old, at, m = self.slots[slot], slot * 8192, self.sim.memory
            if v != old:
                if v in self.slots.values():
                    raise ValueError('page %d put at slot %d while it is in another' % (v, slot))
                self.pages[old] = m[at:at + 8192]
                m[at:at + 8192] = self.pages.pop(v)
                self.slots[slot] = v
        elif reg == 0x40:
            self.pal_at, self.pal_half = v, None
        elif reg == 0x43:
            self.pal_half = None
        elif reg == 0x44:
            if self.pal_half is None:
                self.pal_half = v
            else:
                self.pal[self.nr.get(0x43, 0) >> 4 & 7][self.pal_at] = self.pal_half << 1 | v & 1
                self.pal_at, self.pal_half = (self.pal_at + 1) & 255, None
        elif reg == 0x1C and v & 1:
            self.clip_at = 0
        elif reg == 0x18:
            self.clip[self.clip_at], self.clip_at = v, (self.clip_at + 1) & 3
        hooklib.NextModel.nextreg(self, reg, v)

    def read_port(self, regs, port, *_):
        return 0 if port & 255 == 0x1F else hooklib.NextModel.read_port(self, regs, port)

    def write_port(self, regs, port, value, *x):
        if port == hwaddr.PORT_LAYER2:
            self.l2 = value >> 1 & 1
        elif port & 255 == 0x6B:
            jobs, was = self.copier.jobs, self.now()
            self.copier.write(port, value)
            if self.copier.jobs != jobs:
                if self.nr[7] & 3 != 3:
                    self.taken['a transfer at another speed!'] += 1
                frame, irq = self.lines * self.t_line, IRQ_LINE * self.t_line
                if (was - irq) // frame != (self.now() - irq) // frame:
                    self.taken['an interrupt lost in a transfer!'] += 1
            if self.copier.problem:
                raise ValueError('DMA: %s' % self.copier.problem)
        else:
            hooklib.NextModel.write_port(self, regs, port, value)

    def page(self, p):
        for slot, q in self.slots.items():
            if q == p:
                return self.sim.memory[slot * 8192:slot * 8192 + 8192]
        return self.pages[p]

    def view(self):
        """Layer 2 as the display has it: 192 x 256 numbers, -1 where it does not show; None: it is off"""
        import numpy as np
        if not self.l2:
            return None
        b = np.concatenate([np.array(self.page(2 * self.nr[0x12] + i), np.int16) for i in range(6)]).reshape(192, 256)
        b = np.roll(np.roll(b, -self.nr.get(0x16, 0), 1), -self.nr.get(0x17, 0), 0)
        x1, x2, y1, y2 = self.clip
        out = np.full((192, 256), -1, np.int16)
        out[y1:y2 + 1, x1:x2 + 1] = b[y1:y2 + 1, x1:x2 + 1]
        return out

    def colours(self):
        return self.pal[5 if self.nr.get(0x43, 0) & 4 else 1]

    def panel(self):
        """What the sprites show: 192 x 256 numbers, 0 nothing"""
        import numpy as np
        out = np.zeros((192, 256), np.uint8)
        if self.nr.get(0x15, 0) & 1:
            for x, y, a2, a3, a4 in self.attrs:
                if a3 & 0x80:
                    p = np.frombuffer(bytes(self.pattern[(a3 & 63) * 256:(a3 & 63) * 256 + 256]), np.uint8).reshape(16, 16)
                    pp.put(np, out, p, x + (a2 & 1) * 256 - 32, y - 32)
        return out

    def rgb(self):
        """The whole display, for the eye"""
        import numpy as np
        m, out = self.sim.memory, np.zeros((192, 256, 3), np.uint8)
        for y in range(192):
            a = hwaddr.SCREEN | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2
            bits = np.unpackbits(np.array(m[a:a + 32], np.uint8))
            at = np.array(m[hwaddr.ATTR + (y >> 3) * 32:hwaddr.ATTR + 32 + (y >> 3) * 32]).repeat(8)
            c = np.where(bits > 0, at & 7, at >> 3 & 7)
            v = np.where(at & 64, 255, 215)
            out[y] = np.stack([(c >> 1 & 1) * v, (c >> 2 & 1) * v, (c & 1) * v], 1)
        level = lambda c: np.array([[(v >> 6 & 7) * 255 // 7, (v >> 3 & 7) * 255 // 7, (v & 7) * 255 // 7] for v in c], np.uint8)
        l2 = self.view()
        if l2 is not None:
            out = np.where(l2[..., None] >= 0, level(self.colours())[np.maximum(l2, 0)], out)
        s = self.panel()
        return np.where(s[..., None] > 0, level(self.pal[2])[s], out).astype(np.uint8)


class Plots(object):
    """An update of the original: its plots, marks and texts in the terms of enduro_racer_painted.scene"""

    def __init__(self, sim):
        self.sim, self.objects, self.texts, self.marks, self.rows, self.dist = sim, [], [], [], None, 0
        self.panel, self.turn, self.who, self.from_, self.dashes = {}, None, [], 0, []
        self.at = {S('local.riders.bytes'): lambda: self.plot('r'), S('local.riders.dots'): lambda: self.plot('r'),
                   S('local.player.bytes'): lambda: self.sim.registers[1] & 0x40 or self.plot('p'), S('local.player.dots'): lambda: self.plot('p'),
                   S('local.extras.dots'): lambda: self.plot('x'), S('local.scenery.call'): self.noted, S('local.scenery.plot'): lambda: self.plot('s'),
                   S('local.glyph.entry'): self.glyph, S('local.big.entry'): self.big, S('local.stage.call'): self.stage,
                   START + 3: self.ground, S('local.marks.dot'): self.dot, S('local.marks.dash'): self.dash}

    def noted(self):
        r, m = self.sim.registers, self.sim.memory
        self.dist, self.from_ = r[0], m[(r[12] + 2) & 0xFFFF] | m[(r[12] + 3) & 0xFFFF] << 8   # and its place in the stage's list

    def stage(self):
        self.objects, self.texts, self.who = [], [], []

    def ground(self):
        m = self.sim.memory
        self.rows = pp.road_rows(m, S)

    def row(self):                                  # IY: the row's place in the table of the rows
        r = self.sim.registers
        return ((r[10] << 8 | r[11]) - er.ROWS) // 2

    def dot(self):                                  # the game's table has nothing for the first dot of a byte, and the others one to the left
        x = self.sim.registers[3]
        self.dashes += [(self.row(), x - 1, 1)] if x & 7 else []
        self.marks += [(self.row(), x - 1)] if x & 7 else []

    def dash(self):
        self.dashes.append((self.row(), self.sim.registers[3], 8))
        self.marks += [(self.row(), x) for x in range(self.sim.registers[3], 256)][:8]

    def plot(self, who):
        r, m = self.sim.registers, self.sim.memory
        ix, iy, de = r[8] << 8 | r[9], r[10] << 8 | r[11], r[4] << 8 | r[5]
        turned = r[4] == 0x80                   # not-address: where a turned picture is put
        a = m[ix + 3] | m[ix + 4] << 8 if turned else de
        kind = {'p': 0, 'x': 3, 's': 4}.get(who, 1 + (m[iy] & 1))
        dist = m[iy + 4] if who == 'r' else self.dist if who == 's' else 0         # the player's own things: nothing is nearer
        self.who.append({'s': ('scenery', self.from_), 'x': ('dust', sum(w[0] == 'dust' for w in self.who))}.get(who, (kind, iy)))
        self.objects.append((dist, kind, ((iy & 255) + 5 >> 4) & 7 if who == 'r' else 0, a, turned, r[6] - 256 * (r[1] & 1), r[7], r[2]))

    def glyph(self):
        r, m = self.sim.registers, self.sim.memory
        g, c, y = pp.CODES.get(r[0]), r[2], r[3]
        if y < 40:
            if y == 8 and (5 <= c < 12 or 25 <= c < 32) or y == 24 and 25 <= c < 28:
                self.panel[c, y >> 3] = g if g is None or not (y == 8 and c >= 25) else g + pp.ICE
            elif y in (24, 32) and g is None and (7 <= c < 9 or 13 <= c < 17):
                self.panel[c, y >> 3] = None
        elif m[er.ROWS + 1 + 2 * y] >= er.BUFFER >> 8:
            self.texts.append((c, y, g))

    def big(self):
        r = self.sim.registers
        if r[5] == 24 and r[0] < 10:
            for q in range(4):
                self.panel[r[4] + q % 2, 3 + q // 2] = pp.BIG + 4 * r[0] + q


class Card(Machine):
    """And the card, for the pack's reader (nxbreader's model of the calls). A page may be in two slots, as the reader has its buffer's."""

    def __init__(self, sim, pages, card, **k):
        Machine.__init__(self, sim, pages, **k)
        self.R, self.m, self.card, self.files, self.calls, self.bad = sim.registers, sim.memory, card, {}, [], []
        self.slots.update({5: 5})
        self.nr.update({0x50: 0xFF, 0x51: pp.HOOK, 0x8C: 0x80, 0x0A: 1, 0x54: 4, 0x55: 5, 0x56: 0, 0x57: 1})

    esx = nxbreader.Machine.esx

    def nextreg(self, reg, v):
        if reg in (0x51, 0x54, 0x55, 0x56, 0x57):
            slot, m = reg - 0x50, self.sim.memory
            for q in [slot] + [q for q, w in self.slots.items() if w == v and q != slot]:
                if q != 5 or self.slots[q] == 5:        # the reader only reads its buffer there
                    self.pages[self.slots[q]] = m[q * 8192:q * 8192 + 8192]
            m[slot * 8192:slot * 8192 + 8192] = self.pages.get(v, [0xFF] * 8192)
            self.slots[slot] = v
            hooklib.NextModel.nextreg(self, reg, v)
        elif reg == 0x50:                       # the ROM, for the card's calls
            hooklib.NextModel.nextreg(self, reg, v)
        else:
            Machine.nextreg(self, reg, v)


def rest(patch, pages=None):
    """Every page but those of the game. pages: the paintings in memory (picture_pack), None: only the reader's bank."""
    out = {p: [0xA5] * pp.PAGE for p in list(range(er.HOOK_PAGE, er.HOOK_PAGE + 6)) + list(range(pp.L2A, pp.LAST + 1))}
    out.update({pp.SKY + i: list(b) for i, b in enumerate(pages or ())})
    out[pp.READ] = list(patch.pack[:pp.PAGE])
    out.update({2 * b + i: list(patch.extra_banks[b][pp.PAGE * i:pp.PAGE * (i + 1)]) for b in pp.MOVED_BANKS if not pages for i in (0, 1)})
    out.update(er.music_pages(patch))
    return out


@functools.lru_cache(maxsize=1)
def paintings():
    """(the pack's bytes, its entries, the Art, its pages) from $NEXCLASH_PAINTINGS"""
    return pp.picture_pack(pp.folder())


def boot(patch, first, card=None, line=0, start=None, make=None):
    """The game's first clear of the screen on a machine with this card: the pack read, everything set up. start: another stack and place that lead
    there. -> the simulator, the machine"""
    sim = er.machine(er.image(patch, first, patch.code), patched=True)
    n = (make or Card)(sim, rest(patch), {NXB: paintings()[0]} if card is None else card, line=line)
    r, m = sim.registers, sim.memory
    r[12], r[14], r[24], r[27], ops, k = 0xFFF0, 0xB2, S('screen.clear'), 2, sim.opcodes, 0      # not-address: I; IM 2, as the game has them
    if start:
        r[12], r[24] = start
    while r[24] != S('local.clear.go'):
        if r[24] == 8 and n.nr[0x0A] & 0x10:
            n.esx()
            continue
        ops[m[r[24]]]()
        k += 1
        if k > 200000000:
            raise ValueError('the set-up does not end: at %04X' % r[24])
    return sim, n


class Template(object):
    """The painted machine as the game's first clear and the start of a race leave it, for every test to go on from"""

    def __init__(self, patch, first):
        self.patch, self.first, self.art = patch, bytes(first), paintings()[2]
        go = S('local.race.begin')
        sim, n = boot(patch, first, start=(0xFFF0, go))  # not-address: a stack for the test
        self.on, self.bad, self.booted = sim.memory[patch.syms['v_on']], list(n.bad), {p: bytes(n.page(p)) for p in range(pp.SKY, pp.LAST + 1)}
        self.files = list(n.files)
        self.cleared = not any(sim.memory[S('start.tail'):S('start.tail') + 168])
        n.slots.pop(5)
        n.__class__ = Machine
        er.low_z80n().install(sim, n.nextreg)
        er.go(sim, (go + 3,), limit=20000000)               # what was on show slides out
        sim.registers[24] = S('local.panel.clear')
        er.go(sim, (S('local.panel.clear') + 3,), limit=9000000)
        interrupt(sim)
        self.start = sim, n
        self.hooks, self.pages = bytes(sim.memory[0x2000:hwaddr.SCREEN]), {k: bytes(v) for k, v in n.pages.items()}
        self.state = {k: getattr(n, k) for k in ('l2', 'pal', 'pattern', 'attrs', 'nr', 'clip', 'slots')}

    def next(self, memory, registers, rng=None, line=None):
        """The machine in the recorded state, the last picture on show, the beam anywhere"""
        import copy
        sim = er.machine(er.image(self.patch, memory, self.hooks), registers, patched=True)
        n = Machine(sim, {k: list(v) for k, v in self.pages.items()}, line=line if line is not None else rng.randrange(312) if rng else 0)
        for k, v in self.state.items():
            setattr(n, k, copy.deepcopy(v))
        n.copier.st['nr'] = n.nr
        sim.memory[self.patch.syms['v_turn']] = memory[S('local.var.turn')]
        regs = list(sim.registers)              # the panel with the numbers it has by now, as in play
        sim.registers[12], sim.registers[24], sim.registers[26] = 0xFFF0, self.patch.syms['refresh'], 0  # not-address: a stack for the test
        sim.memory[0xFFF0], sim.memory[0xFFF1], under = er.SHOWN & 255, er.SHOWN >> 8, sim.memory[0xFFF0:0xFFF2]  # not-address: a stack for the test
        er.go(sim, (er.SHOWN,), limit=9000000)
        sim.memory[0xFFF0:0xFFF2], sim.registers[:] = under, regs  # not-address: a stack for the test
        n.t_last, n.real = regs[25], float(n.line_ * n.t_line)
        er.Looks(sim, n.now, self.patch)
        return sim, n


def interrupt(sim):
    """One interrupt, and back"""
    r = sim.registers
    pc, was = r[24], r[26]
    r[26] = 1
    if not sim.accept_interrupt(r, sim.memory, pc):
        raise ValueError('no interrupt')
    er.go(sim, (pc,))
    r[26] = was


# ---- the panel ----------------------------------------------------------------------------------------------------------------
THIN = [(1, c) for c in list(range(5, 12)) + list(range(25, 32))] + [(3, c) for c in range(25, 28)]      # its digits' cells: row, column
LARGE = (7, 13, 15)                     # the columns of the stage and of the two digits of the time, at line 24


def game_panel(m):
    """The panel's digits as the game has them on its own screen, by its own two fonts, dot by dot: {(column, row): the painting's glyph}, blanks left out"""
    thin, large, out = S('local.font.thin') + 0x180, S('local.font.large'), {}
    line = lambda y, c: m[hwaddr.SCREEN | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | c]
    small = {bytes(m[thin + 8 * k:thin + 8 * k + 8]): k for k in range(10)}
    big = {bytes(m[large + 30 * k:large + 30 * k + 30]): k for k in range(10)}
    for r, c in THIN:
        b = bytes(line(8 * r + k, c) for k in range(8))
        if any(b):
            out[c, r] = small[b] + (pp.ICE if r == 1 and c >= 25 else 0)
    for c in LARGE:
        b = bytes(line(24 + k // 2, c + k % 2) for k in range(30))
        if any(b):
            out.update({(c + q % 2, 3 + q // 2): pp.BIG + 4 * big[b] + q for q in range(4)})
    return out


def panel(art, digits):
    import numpy as np
    out = np.zeros((192, 256), np.uint8)
    out[:48] = art.panel
    for (c, r), g in digits.items():
        pp.put(np, out, art.glyphs[g], 8 * c, 8 * r)
    return out


def check_panel(c, tag, art, n, m):
    """The sprites against the panel's painting with the digits the game has on its own screen"""
    digits = game_panel(m)
    c['digits in the panel'] += len(digits)
    if (n.panel() != panel(art, digits)).any():
        c['%s: the panel!' % tag] += 1


# ---- the road against the game's own dots ----------------------------------------------------------------------------------------
def road(c, memory):
    """The rows of the painted road against the dots the original has in its buffer when its road is done: each row the same, but for what the game's own
    sums of one byte make of a few; those are named, and have to be just so."""
    import numpy as np
    m, stage, rows = memory, min(memory[S('local.var.stage')], 4), pp.road_rows(memory, S)
    k, at, curve, off, beep = m[S('local.road.first')], S('local.road.list'), S('local.road.curve'), S('local.road.offset'), m[S('local.var.countdown')] in (13, 9, 5)
    while k < 80 and m[at] != 0xFF:
        d, run = m[at], m[at + 1] == m[at] or at > S('local.road.list') and m[at - 1] == m[at]
        a = m[er.ROWS + 2 * (pp.HORIZON + k)] | m[er.ROWS + 1 + 2 * (pp.HORIZON + k)] << 8
        got, want = np.unpackbits(np.array(m[a:a + 32], np.uint8)), np.zeros(256, np.uint8)
        band, wide, left, right = (rows[k] + (0, 0))[:4]
        if stage < 4 and d != 0xFE and m[curve + d] != 0xFF:
            c['rows of the road'] += 1
            sum_, middle, why = m[curve + d] + (m[off + 1] if m[off] == 0xC6 else -m[off + 1]), (left + right) // 2, None      # not-address: ADD A,n
            move = 0
            if 256 <= sum_ < 384:
                why = 'left out by the game, its sum of one byte runs over'
            elif not run and not 0 <= middle < 256:
                move, why = (middle & 255) - middle, 'the road\'s middle outside the screen, the game\'s kerb on the other side'
            for x, side in ((left, 0), (right, 1)):
                if run and side and x < 128:
                    why = 'no right kerb left of the middle in a row of a run'
                    continue
                for j in range(wide):
                    if (band or j in (0, wide - 1)) and 0 <= x + j + move < 256 and not 256 <= sum_ < 384:
                        want[x + j + move] = 1
            if why:
                c['a row %s' % why] += 1
        if beep:                        # the game beeps and does not clear its buffer: the last picture's figures are still in it
            got &= want
            c['rows on a picture not cleared'] += 1
        if (got != want).any():
            c['the road at row %d!' % (pp.HORIZON + k)] += 1
        k, at = k + 1, at + 1


# ---- who is in front of whom, by the ground ------------------------------------------------------------------------------------------
KINDS = ('player', 'rider', 'vehicle', 'dust', 'scenery')
NEAR = 3                                # rows: the game's sums of one byte


def depth(c, art, m, objects):
    """The order things are drawn in, against the picture alone: of two whose dots meet, the one with the lower feet has to be in front. m: the memory when
    the road is done; its list says which distance a row of the screen shows, and a thing on the ground stands on the row of its distance: a wrong idea of
    somebody's distance shows here, whoever believes it. What is left over is named: in the air, or a few rows apart far away."""
    rows, at, n = [], S('local.road.list'), m[S('local.road.first')]
    while m[at] != 0xFF and n < 80:
        rows += [(pp.HORIZON + n, m[at])] if m[at] != 0xFE else []
        n, at = n + 1, at + 1
    things = []
    for k, (dist, kind, _, a, turned, x, y, h) in enumerate(objects):
        found = art.find(a)
        if found is None:
            continue
        p = art.sets[found[0]][0]
        q = p[found[1]:found[1] + h]
        feet = y - found[1] + p.shape[0] - 1
        off = min(feet, 191) - next((r for r, d in rows if d <= dist), 191)       # (a picture may go on below the screen)
        things.append(((-2 * min(dist, 126) - (kind == 4), k), kind, x, y, q[:, ::-1] if turned else q, feet, off))
        c['feet: %s' % KINDS[kind]] += 1
        c['feet on the row of its distance: %s' % KINDS[kind]] += abs(off) <= NEAR
    for i, a in enumerate(things):
        for b in things[i + 1:]:
            back, front = (a, b) if a[0] < b[0] else (b, a)
            x1, x2 = max(a[2], b[2], 0), min(a[2] + a[4].shape[1], b[2] + b[4].shape[1], 256)
            y1, y2 = max(a[3], b[3], 40), min(a[3] + a[4].shape[0], b[3] + b[4].shape[0], 192)
            if x1 >= x2 or y1 >= y2 or not ((a[4][y1 - a[3]:y2 - a[3], x1 - a[2]:x2 - a[2]] > 0) & (b[4][y1 - b[3]:y2 - b[3], x1 - b[2]:x2 - b[2]] > 0)).any():
                continue
            c['two things that meet'] += 1
            if front[5] >= back[5]:
                c['the front one has the lower feet'] += 1
            elif back[1] == 0 and front[1] == 3:
                c["the player's dust over the player's wheels"] += 1
            elif front[6] < -NEAR:
                c['the front one is in the air, or on a slope: %s' % KINDS[front[1]]] += 1
            elif back[5] - front[5] <= NEAR and abs(back[6]) <= NEAR:
                c['far away, feet 1 to %d rows apart' % NEAR] += 1
            else:
                c['in front with higher feet: %s before %s!' % (KINDS[front[1]], KINDS[back[1]])] += 1
            if back[1] == 0 and front[1] != 3:
                c['something covers the player: %s!' % KINDS[front[1]]] += 1


# ---- an update -------------------------------------------------------------------------------------------------------------------
WAITS = 7400                            # T the copy waits for the screen's memory on the machine, in the build's sum; the simulator has no such waits
LATE = 20000                            # an update by itself; one with many letters is later once, and the next ones make up for it  # not-address: a time in T states


def update(tpl, memory, registers, seed=0, irq=None, original=None, line=None):
    """One update, from the marks on the ground to behind the copy, in both, then the interrupt that shows it. -> Counter; keys ending in ! are failures."""
    import numpy as np
    c, rng, y = Counter(updates=1), random.Random(seed), tpl.patch.syms
    o = er.machine(original or memory, registers)
    plots, chance = Plots(o), []
    plots.at[S('local.chance')] = lambda: chance.append(o.registers[15])
    t0 = o.registers[25]
    ground = None if irq else o.memory[:]
    er.go(o, (er.SHOWN,), plots.at)
    if ground:
        road(c, ground)
        depth(c, tpl.art, ground, plots.objects)
        wrong, speed = Counter(), ground[S('local.var.player.speed')]       # the rule itself: this build once took the player's speed for a distance
        depth(wrong, tpl.art, ground, [(speed,) + p[1:] if p[1] in (0, 3) else p for p in plots.objects])
        c['updates in which the player at the distance of the speed is found out'] += any(k.endswith('!') for k in wrong)
    p, n = tpl.next(memory, registers, rng, line)
    start, draw, speeds = n.now(), iter(chance), Counter()
    er.go(p, (er.SHOWN,), {S('local.chance'): lambda: p.registers.__setitem__(15, next(draw, 0)), er.SOUND: lambda: speeds.update([n.nr[7] & 3])},
          irq=irq if line is None else None, clock=None if line is None else lambda: n.now() + (312 - IRQ_LINE) * n.t_line, limit=9000000)
    if set(speeds) - {0}:
        c['the sound loop at another speed!'] += 1
    c['rounds of the sound loop'] += speeds[0]
    same(c, 'update', tpl, o, p, n, bool(irq))
    if not irq:
        c['T original'] += o.registers[25] - t0
        c.late = round(n.now() - start) - (o.registers[25] - t0) - WAITS
        c['T patched'] += round(n.now() - start) - WAITS
        if not -LATE < c.late < (LATE if len(plots.texts) + len(plots.panel) < 20 else 200000):
            c['%d T late!' % c.late] += 1
    else:
        c['with interrupts'] += 1
    interrupt(p)
    shown(c, 'update', tpl, n, o.memory, plots, memory)
    for k, v in n.taken.items():
        c[k] += v
    c['pictures'] += len(plots.objects)
    c['letters over the view'] += len(plots.texts)
    c['pictures turned'] += sum(o[4] for o in plots.objects)
    c['marks'] += len(plots.marks)
    return c


def same(c, tag, tpl, o, p, n, irq=False, skip=()):
    """The game's memory, screen and registers"""
    a, b, sp = o.memory, p.memory, o.registers[12]
    for i in er.CMP:
        if o.registers[i] != p.registers[i]:
            c['%s: register %d!' % (tag, i)] += 1
    if n.slots != {1: pp.HOOK, 4: 4, 6: 0, 7: 1}:
        raise ValueError('%s: pages left %s' % (tag, n.slots))
    if n.nr[7] & 3:
        c['%s: speed left!' % tag] += 1
    if a[hwaddr.SCREEN:0x10000] != b[hwaddr.SCREEN:0x10000]:
        skip = set(skip) | set(er.SCRATCH) | set(er.IRQ_VARS if irq else ()) | {at + i for at, _, new in tpl.patch.sites for i in range(len(new))}
        bad = [i for i in range(hwaddr.SCREEN, 0x10000) if a[i] != b[i] and i not in skip and not sp - 120 <= i < sp]
        if bad:
            c['%s: memory %04X!' % (tag, bad[0])] += 1


def shown(c, tag, tpl, n, m, plots, before):
    """What is on show: Layer 2 against the picture worked out from the paintings, its colours, the panel. before: the memory the update began with"""
    art, stage = tpl.art, min(before[S('local.var.stage')], 4)
    got = n.view()
    if got is None:
        c['%s: Layer 2 is off!' % tag] += 1
        return
    want = pp.scene(art, stage, before[S('local.var.turn')], plots.rows, plots.marks, plots.objects, plots.texts, before[S('local.var.countdown')])
    c['dots'] += 192 * 256
    bad = int((got != want).sum())
    if bad:
        c['%s: dots of the view!' % tag] += 1
        c['dots off'] += bad
    if pairs(n.colours()) != art.palettes[stage]:
        c['%s: colours!' % tag] += 1
    if pairs(n.pal[2]) != art.sprites:
        c['%s: the panel\'s colours!' % tag] += 1
    if n.nr.get(0x16, 0) or n.clip != [0, 255, 0, 191] or not n.nr.get(0x15, 0) & 1:
        c['%s: the display\'s registers!' % tag] += 1
    check_panel(c, tag, art, n, m)


def pairs(c):
    return b''.join(bytes((v >> 1, v & 1)) for v in c)


LOST = 'an interrupt lost in a transfer!'


def beeper_test(tpl, memory, registers, seed, original=None):
    """Interrupts at any instruction, far more often than they come: the picture the same, the game's sound loop at the game's speed. Whether a transfer
    covers the beam's place for an interrupt says nothing here: one of these can come between the look at the beam and the transfer, which none of a
    real frame can; beam_test has them where they are."""
    rng, r = random.Random(seed), list(registers)
    r[26] = 1
    c = update(tpl, memory, r, seed, irq=lambda: rng.randrange(20, 900), original=original)
    c.pop(LOST, None)
    return c


def beam_test(tpl, memory, registers, line):
    """The update begun with the beam on this line, the interrupts where a frame has them: none may come while a transfer holds the processor."""
    r = list(registers)
    r[26] = 1
    return update(tpl, memory, r, irq=True, line=line)


def in_a_row(tpl, memory, registers, updates=12, timed=False):
    """This many updates one after the other from a recorded state, nothing pressed, an interrupt in both after each. timed: with the interrupts of a 48K
    instead, the time alone. -> Counter, T original, T patched"""
    c, r = Counter(), list(registers)
    r[25], r[26] = 0, 1 if timed else 0
    o = er.machine(memory, r)
    p, n = tpl.next(memory, r)
    t0, clocks, carried = n.now(), ((lambda: o.registers[25]), n.now) if timed else (None, None), []
    for k in range(updates):
        before = bytes(o.memory)
        plots, chance = Plots(o), []
        plots.texts = carried
        plots.at[S('local.chance')] = lambda: chance.append(o.registers[15])
        er.go(o, (er.SHOWN,), plots.at, clock=clocks[0])
        draw = iter(chance)
        er.go(p, (er.SHOWN,), {S('local.chance'): lambda: p.registers.__setitem__(15, next(draw, 0))}, clock=clocks[1], limit=9000000)
        if timed:
            c['pace waits'] += WAITS
        else:
            same(c, 'in a row', tpl, o, p, n)
            interrupt(o), interrupt(p)
            shown(c, 'in a row', tpl, n, o.memory, plots, before)
        c['updates in a row'] += 1
        later, chance = Plots(o), []
        later.at = {S('local.glyph.entry'): later.glyph, S('local.chance'): lambda: chance.append(o.registers[15])}
        ends = (START, S('local.over.entry'))
        er.go(o, ends, later.at, clock=clocks[0])
        draw, carried = iter(chance), later.texts
        er.go(p, ends, {S('local.chance'): lambda: p.registers.__setitem__(15, next(draw, 0))}, clock=clocks[1])
        if o.registers[24] != START or p.registers[24] != START:
            break
    for k, v in n.taken.items():
        c[k] += v
    return c, o.registers[25], n.now() - t0 - c.pop('pace waits', 0)


# ---- what the recording does not reach ---------------------------------------------------------------------------------------------
NXB = 'c:/nxc/Game/Game.nxb'


def start_test(tpl):
    """The game's first clear: the whole pack in memory as the paintings give it; a race begins: the painted place and the panel, without a number."""
    c, (sim, n) = Counter({'races begun': 1}), tpl.start
    m = sim.memory
    if not tpl.on:
        c['start: the pack was not taken!'] += 1
        return c
    for i, b in enumerate(paintings()[3]):
        c['pages of the pack'] += 1
        if tpl.booted[pp.SKY + i] != bytes(b):
            c['start: page %d!' % (pp.SKY + i)] += 1
    if tpl.bad:
        c['card: %s!' % tpl.bad[0]] += 1
    if tpl.files:
        c['card: the pack left open!'] += 1
    if not tpl.cleared:
        c['start: the start-up code is still there!'] += 1
    if (n.panel() != panel(tpl.art, {})).any():
        c['start: the panel!'] += 1
    if n.nr[7] & 3 or n.slots != {1: pp.HOOK, 4: 4, 6: 0, 7: 1}:
        c['start: speed or pages left!'] += 1
    view, stage = n.view(), min(tpl.first[S('local.var.stage')], 4)
    if view is None or (view[:pp.HORIZON] != pp.scene(tpl.art, stage, m[S('local.var.turn')], [(0, None, 128)] * 80, [], [], [], 0)[:pp.HORIZON]).any():
        c['start: the sky!'] += 1
    return c


def card_test(patch, first, memory, registers):
    """No pack, another game's, a damaged one, one cut short: nothing is painted, the game shows its own picture, all of it the original's."""
    c, good = Counter(), paintings()[0]
    hurt, at = bytearray(good), {k: off for k, off, _, _ in nxb.table(good)}
    last = at[max(k for k in at if k >> 16 == 1)]                   # the last of the race's; what comes behind it are the pages (pages_check.pack_test) and the sizes
    hurt[last + 60] ^= 1
    head = bytearray(good)
    head[40] ^= 1
    for what, card in (('no pack', {}), ('a damaged entry', {NXB: bytes(hurt)}), ('a damaged header', {NXB: bytes(head)}), ('a pack cut short', {NXB: good[:last + 60]}),
                       ('an empty file', {NXB: b''})):
        sim, n = boot(patch, first, card)
        c['cards'] += 1
        if sim.memory[patch.syms['v_on']] or n.bad or n.nr[7] & 3 or {k: n.slots[k] for k in (1, 4, 5, 6, 7)} != {1: pp.HOOK, 4: 4, 5: 5, 6: 0, 7: 1}:
            c['card, %s: not left alone!' % what] += 1
        if n.files:
            c['card, %s: a file left open!' % what] += 1
        n.slots.pop(5)
        n.__class__ = Machine
        er.low_z80n().install(sim, n.nextreg)
        hooks, o = bytes(sim.memory[0x2000:hwaddr.SCREEN]), er.machine(memory, registers)
        p = er.machine(er.image(patch, memory, hooks), registers, patched=True)
        q = Machine(p, {k: list(v) for k, v in n.pages.items()})
        chance = []
        er.go(o, (er.SHOWN,), {S('local.chance'): lambda: chance.append(o.registers[15])})
        draw = iter(chance)
        er.go(p, (er.SHOWN,), {S('local.chance'): lambda: p.registers.__setitem__(15, next(draw, 0))}, limit=9000000)
        tpl = Counter()
        tpl.patch = patch
        same(c, 'card, %s' % what, tpl, o, p, q)
        interrupt(p)
        if q.l2 or q.panel().any():
            c['card, %s: something painted is on show!' % what] += 1
    return c


def wipe_test(tpl, memory, registers):
    """After a race the screen is pushed out to the left: the picture goes along one step behind, the panel too, nothing of the game's own beside it; then it is off."""
    import numpy as np
    c, r = Counter({'slides out': 1}), list(registers)
    c.update(update(tpl, memory, registers))
    p, n = tpl.next(memory, r)
    er.go(p, (er.SHOWN,), limit=9000000)
    interrupt(p)
    view, flat, y = n.view(), n.panel(), tpl.patch.syms
    o = er.machine(p.memory, p.registers)
    for a, was, new in tpl.patch.sites:         # only the bytes the patch has there: behind some the game keeps a value of its own
        o.memory[a:a + len(new)] = was[:len(new)]
    for s in (o, p):
        s.registers[12] -= 2
        s.memory[s.registers[12]:s.registers[12] + 2] = [er.SHOWN & 255, er.SHOWN >> 8]
        s.registers[24] = S('screen.clear')
    step, k = S('local.wipe.step'), 0
    er.go(o, (er.SHOWN,))
    er.go(p, (step,))
    while p.registers[24] == step:
        er.go(p, (step + 4,))
        gone = 8 * k
        want = np.full((192, 256), -1, np.int16)
        want[:, :256 - gone] = view[:, gone:]
        side = np.zeros((192, 256), np.uint8)
        side[:, :256 - gone] = flat[:, gone:]
        if (n.view() != want).any():
            c['slide out: the view at step %d!' % k] += 1
        if (n.panel() != side).any():
            c['slide out: the panel at step %d!' % k] += 1
        k += 1
        er.go(p, (step, er.SHOWN))
    if k != 32:
        c['slide out: %d steps!' % k] += 1
    same(c, 'slide out', tpl, o, p, n)
    for _ in range(4):
        interrupt(p)
    if n.l2 or n.panel().any() or n.nr.get(0x16, 0) or n.clip != [0, 255, 0, 191]:
        c['slide out: not off at the end!'] += 1
    return c


def _units(work):
    """A part of the unit tests: 'once', or the number of one of the updates"""
    what, patch, first, states = work
    out = Counter()
    tpl = Template(patch, first)
    if what != 'once':
        i, (memory, registers) = what, states[what]
        out.update({k: v for k, v in beeper_test(tpl, memory, registers, i).items() if k.endswith('!') or k in ('with interrupts', 'rounds of the sound loop')})
        for line in range(i % 39, 312, 39):
            out.update({k: v for k, v in beam_test(tpl, memory, registers, line).items() if k.endswith('!')})
            out['with the interrupts where the beam has them'] += 1
        out.update({k: v for k, v in in_a_row(tpl, memory, registers, 6)[0].items() if k.endswith('!') or k == 'updates in a row'})
        if i < 3:
            out.update({k: v for k, v in wipe_test(tpl, memory, registers).items() if k.endswith('!') or k == 'slides out'})
        return out
    out.update(start_test(tpl))
    out.update(card_test(patch, first, *states[0]))
    out.update(er.keys_test(tpl, *states[0]))
    out.update(er.sound_test(patch, first, *states[0], template=lambda o: Template(Painted(o, pack=patch.pack), first), beeper=beeper_test))
    return out


def unit_tests(patch, first, states):
    """What the recording does not reach, on updates of it"""
    out = Counter()
    for c in er.each_of(_units, [(what, patch, first, states) for what in ('once', *range(len(states)))]):
        out.update(c)
    return out


# ---- the recording --------------------------------------------------------------------------------------------------------------------
def _slice(work):
    patch, first, states = work
    tpl, out, lates, where, letters = Template(patch, first), Counter(), [], [], []
    for frame, memory, registers in states:
        try:
            c = update(tpl, memory, registers, seed=frame)
            lates.append(c.late)
        except Exception as e:
            c = Counter({'%s!' % er.machine_error(e): 1})
        out.update(c)
        letters.append((c['letters over the view'], c['pictures turned']))
        where += [(frame, k) for k in c if k.endswith('!')]
    return out, lates, where, letters


def verify(patch, rzx_path, stop=None, collect=0, each=1, part=(0, 1)):
    """Every update of the recording (of its first `stop` frames) -> (Counter, examples, first memory, some states)"""
    first, states, frames, lost = er.recorded(rzx_path, stop, each, part, where=START)
    count, lates, examples, seen = Counter(frames=frames), [], {}, []
    if lost:
        count['the recording lost its way: %s!' % lost] += 1
    for c, late, where, letters in er.each_of(_slice, [(patch, first, states[i:i + 60]) for i in range(0, len(states), 60)]):
        count.update(c)
        lates += late
        seen += letters
        for frame, k in where:
            examples.setdefault(k, []).append(frame)
    lates.sort()
    if lates:
        count['late, median'], count['late, least'], count['late, most'] = lates[len(lates) // 2], lates[0], lates[-1]
    # for the unit tests and the planted faults: some of all, the two with the most letters over the view and with the most turned pictures
    order = [i * (len(states) - 1) // max(1, collect - 1) for i in range(collect)] + [i for k in (0, 1) for i in sorted(range(len(seen)), key=lambda i: -seen[i][k])[:2]]
    return count, examples, first, [states[i][1:] for i in dict.fromkeys(order)] if states else []


def negative_patches(pack):
    """{fault: patch with it}: what the check must not pass."""
    out = {}

    def fault(name, at, was, now):
        q = Painted(pack=pack)
        a = q.code.index(bytes(was), q.syms[at] - 0x2000)
        if a - (q.syms[at] - 0x2000) > 400:
            raise ValueError('planted fault "%s": its place is not there' % name)
        q.code[a:a + len(was)] = bytes(now)
        out[name] = q
    fault('the sky turned the wrong way', 'sky', [0xED, 0x44], [0, 0])
    fault('the kerbs a dot to the right', 'kerb', [0x12, 0x1C, 0x10], [0x1C, 0x12, 0x10])
    fault('no marks on the ground', 'marks', [0xFE, 2], [0xFE, 9])
    fault('the nearest first', 'objects', [0xB9, 0x38], [0xB9, 0x30])
    fault('turned pictures not turned', 'chainm', [0xED, 0xAC] * 32, [0xED, 0xA4] * 32)
    fault('no letters over the view', 'texts', [0xB7, 0xC8], [0xB7, 0xC9])
    fault('the panel not read back from the game', 'refresh', [0xB7, 0xC8], [0xB7, 0xC9])
    fault('a digit of the panel wrong', 'refresh', [0x5E, 0x40, 0x3B], [0x40, 0x5E, 0x3B])
    flip = list(Painted(pack=pack).syms['v_flip'].to_bytes(2, 'little'))
    fault('the new picture not shown', 'h_show', [0x32] + flip, [0x3A] + flip)
    fault('a register lost', 'h_show', [0xF5, 0xC5, 0xD5, 0xE5, 0xDD, 0xE5], [0xF5, 0xC5, 0xD5, 0xE5, 0xFD, 0xE5])
    fault('no look at the beam before a row of the sky', 'guard_a', [0xFE, 3, 0x38], [0xFE, 0, 0x38])
    fault('no look at the beam before a row of the ground', 'guard_b', [0xFE, 5, 0x38], [0xFE, 0, 0x38])
    fault("the time of the game's copy not owed", 'h_show', [0xEB, 0xCD], [0xEB, 0x21])
    return out


def _fault(work):
    """One planted fault -> what caught it, or None"""
    name, q, first, states = work
    try:
        tpl = Template(q, first)
        for i, (memory, registers) in enumerate(states):
            c = update(tpl, memory, registers, i)
            if 'beam' in name:
                for line in range(i % 13, 312, 13):
                    c.update(beam_test(tpl, memory, registers, line))
            hit = next((k for k in c if k.endswith('!')), None)
            if hit:
                return hit
    except Exception as e:
        return er.machine_error(e)
    return None


def negatives(pack, first, states):
    """-> {fault: what caught it, or None}"""
    faults = negative_patches(pack)
    return dict(zip(faults, er.each_of(_fault, [(k, q, first, states) for k, q in faults.items()], planted=True)))


def prove(rzx_path, say, quick=None, each=1, part=(0, 1)):
    """"Painted scenery": the recording, the unit tests, the planted faults. -> True: all as they have to be"""
    pack = pp.reader_bank(er.load_profile()['painted_hooks'], NXB)
    patch = Painted(('Original colours',), pack=pack)       # as the patch has it: "Enhanced colours" is a line of its own, off at the start
    count, examples, first, states = verify(patch, rzx_path, quick, 14, each, part)
    found = er.recorded(rzx_path, None, 1, (0, 1), where=START)[1]
    if each > 1:                                            # the letters over the view stand there for a few updates only: a thinned run can go by them
        states += [q[1:] for q in found if q[1][S('local.var.lap.text')] > 1][:2]
    bad = [k for k in count if k.endswith('!')]
    say('Painted   : %s (%d updates, %d pictures, %d marks, %d letters over the view, %d digits in the panel: every dot, the game\'s memory and registers)' % (
        'OK' if not bad else 'FAILED', count['updates'], count['pictures'], count['marks'], count['letters over the view'], count['digits in the panel']))
    for k in bad[:12]:
        say('  %s %d: frames %s' % (k, count[k], examples.get(k, [])[:8]))
    say('Road      : %d rows against the game\'s own dots; %s' % (count['rows of the road'], '; '.join('%d %s' % (v, k) for k, v in sorted(count.items()) if k.startswith(('a row', 'rows on')))))
    say('Depth     : %d pairs of things that meet: %s' % (count['two things that meet'], '; '.join('%d %s' % (v, k) for k, v in sorted(count.items()) if k.startswith(('the front', 'far', "the player's")))))
    feet = {k: count['feet on the row of its distance: ' + k] / max(1, count['feet: ' + k]) for k in KINDS if k != 'dust'}
    say('Feet      : within %d rows of where the road list has their distance: %s' % (NEAR, ', '.join('%s %.0f %%' % (k, 100 * v) for k, v in feet.items())))
    known = count['updates in which the player at the distance of the speed is found out']
    say('Rule      : with the player at the distance of the speed, the fault this build once had, %d updates are found out' % known)
    if min(v for k, v in feet.items() if k != 'player') < 0.6 or feet['player'] < 0.3 or not known:      # (the player is in the air more than half of the time)
        bad.append("somebody's feet are not where the distance is!")
    say('Pace      : %+.2f %% over the recording; an update by itself %+d T (median), %+d to %+d' % (
        100.0 * (count['T patched'] - count['T original']) / max(1, count['T original']), count['late, median'], count['late, least'], count['late, most']))
    units = unit_tests(patch, first, states)
    worse = [k for k in units if k.endswith('!')]
    say('Units     : %s (%s)' % ('OK' if not worse else 'FAILED', ', '.join('%s %d' % (k, v) for k, v in sorted(units.items()))))
    outside = {}
    if getattr(paintings()[2], 'outside', None):
        from . import enduro_racer_pages_check as pc
        fall = S('local.var.crash')
        up = [k for k in range(3, len(found)) if found[k - 1][1][fall] and not found[k][1][fall]]
        last = (found[-1][1:], found[len(found) // 3][1:], *(found[k - 3][1:] for k in up))
        c, _, numbers = pc.verify(patch, first, last)
        wrong = [k for k in c if k.endswith('!')]
        say('Pages     : %s (%d pictures, %d slides, %d packs with something missing; every dot, the game\'s memory; %s)' % ('OK' if not wrong else 'FAILED',
            c['pages: pictures compared'], c['pages: slides'], c['pages: packs'], ', '.join('%s %s' % (k, v) for n in numbers.values() for k, v in n.items() if 'stack' not in k)))
        for k in wrong[:12]:
            say('  %s' % k)
        worse += wrong
        outside = pc.negatives(pack, first, last)
    caught = dict(negatives(pack, first, states), **outside)
    missed = [k for k, v in caught.items() if not v]
    from . import runchecks
    runchecks.negatives(runchecks.RUN, {'painted: ' + k: 'caught' if v else 'missed' for k, v in caught.items()})
    say('Negatives : %s (%d of %d planted faults caught%s)' % ('OK' if not missed else 'FAILED', len(caught) - len(missed), len(caught), '; not: ' + ', '.join(missed) if missed else ''))
    return not (bad or worse or missed) and count['updates'] > 0


