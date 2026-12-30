"""Enduro Racer, "Painted scenery": the build with the line on, and its check. Every update of the recording runs twice from the recorded state, as the
game and as patched; the painted view is worked out from the game's memory and the paintings themselves (enduro_racer_painted.scene), its plots and
texts from the original's run, and every dot of it compared; the game's memory, screen and registers have to be the original's."""
import functools
from collections import Counter

from . import enduro_racer as er, enduro_racer_painted as pp, hooklib
from .dma import SimDMA

S, T = er.S, er.T
# site, the opcode, the hook, bytes of NOP behind it
OWN = (('local.marks.call', 0xCD, 'h_road', 0), ('local.glyph.entry', 0xCD, 'h_glyph', 0), ('local.big.entry', 0xCD, 'h_big', 1),
       ('local.wipe.step', 0xCD, 'h_wipe', 1), ('local.panel.clear', 0xCD, 'h_panel', 0))
LEFT_OUT = ('local.text.a', 'local.text.b', 'local.over.entry')         # sites of the build without the line
START = S('local.marks.call')           # an update here begins with the marks on the ground: all of the road is worked out
SYMS = ('PACKRUN', 'nxb_crc', 'nxb_path', 'nxb_ids', 'NXB_MAXE')


class Painted(er.Patch):
    """The build with "Painted scenery" on: the painted hooks' page at 0x2000. pack: bank 8 (reader_bank)."""

    def __init__(self, options=(), profile=None, pack=None):
        er.Patch.__init__(self, options, profile, rules={}, pack=pack)
        hooks = (profile or er.load_profile())['painted_hooks']
        old, self.syms = self.syms, {k: int(v, 16) for k, v in hooks['syms'].items()}
        self.pack = pack or pp.reader_bank(hooks)
        self.code = bytearray(self.pack[pp.PAGE:])
        self.slot1 = (pp.HOOK, self.syms['regblock'])
        self.page, self.extra_banks[pp.PACK_BANK] = bytes(self.code), self.pack
        hook, sites = {}, []
        for name, op, to in er.SITES:
            if name not in LEFT_OUT:
                hook[S(name)] = bytes([op]) + self.syms['h_irq' if to == 'h_isr_in' else to].to_bytes(2, 'little') + b'\0' * er.NOP_AFTER.get(name, 0)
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

    def __init__(self, sim, pages, speed=0):
        self.pages, self.slots, self.taken = pages, {1: pp.HOOK, 4: 4, 6: 0, 7: 1}, Counter()
        self.pal, self.pal_at, self.pal_half, self.l2, self.clip, self.clip_at = [[0] * 256 for _ in range(8)], 0, None, 0, [0, 255, 0, 191], 0
        hooklib.NextModel.__init__(self, sim, speed=speed)
        self.copier = SimDMA(sim, {'nr': self.nr})      # its time too: five clocks a byte at 28 MHz
        er.low_z80n().install(sim, self.nextreg)

    def nextreg(self, reg, v):
        if 0x50 <= reg <= 0x57:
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
        if port == 0x123B:
            self.l2 = value >> 1 & 1
        elif port & 255 == 0x6B:
            jobs, was = self.copier.jobs, self.now()
            self.copier.write(port, value)
            if self.copier.jobs != jobs:
                if self.nr[7] & 3 != 3:
                    self.taken['a transfer at another speed!'] += 1
                frame, irq = self.lines * self.t_line, 248 * self.t_line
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
        b = np.roll(b, -self.nr.get(0x16, 0), 1)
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
            a = 0x4000 | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2
            bits = np.unpackbits(np.array(m[a:a + 32], np.uint8))
            at = np.array(m[0x5800 + (y >> 3) * 32:0x5820 + (y >> 3) * 32]).repeat(8)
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
        self.panel, self.turn = {}, None
        self.at = {S('local.riders.bytes'): lambda: self.plot('r'), S('local.riders.dots'): lambda: self.plot('r'),
                   S('local.player.bytes'): lambda: self.sim.registers[1] & 0x40 or self.plot('p'), S('local.player.dots'): lambda: self.plot('p'),
                   S('local.extras.dots'): lambda: self.plot('x'), S('local.scenery.call'): self.noted, S('local.scenery.plot'): lambda: self.plot('s'),
                   S('local.glyph.entry'): self.glyph, S('local.big.entry'): self.big, S('local.stage.call'): self.stage,
                   START + 3: self.ground, S('local.marks.dot'): self.dot, S('local.marks.dash'): self.dash}

    def noted(self):
        self.dist = self.sim.registers[0]

    def stage(self):
        self.objects, self.texts = [], []

    def ground(self):
        m = self.sim.memory
        self.rows = pp.road_rows(m, S)

    def row(self):                                  # IY: the row's place in the table of the rows
        r = self.sim.registers
        return ((r[10] << 8 | r[11]) - er.ROWS) // 2

    def dot(self):                                  # the game's table has nothing for the first dot of a byte, and the others one to the left
        x = self.sim.registers[3]
        self.marks += [(self.row(), x - 1)] if x & 7 else []

    def dash(self):
        self.marks += [(self.row(), x) for x in range(self.sim.registers[3], 256)][:8]

    def plot(self, who):
        r, m = self.sim.registers, self.sim.memory
        ix, iy, de = r[8] << 8 | r[9], r[10] << 8 | r[11], r[4] << 8 | r[5]
        turned = r[4] == 0x80                   # not-address: where a turned picture is put
        a = m[ix + 3] | m[ix + 4] << 8 if turned else de
        kind = {'p': 0, 'x': 3, 's': 4}.get(who, 1 + (m[iy] & 1))
        dist = m[iy + 4] if who == 'r' else self.dist if who == 's' else m[S('local.var.player.distance')]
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





def machine(patch, pages, memory, registers=None, hooks=None):
    """The patched machine with this memory. pages: the paintings in memory (picture_pack), None: only the reader's bank."""
    sim = er.machine(er.image(patch, memory, hooks or patch.code), registers, patched=True)
    rest = {p: [0xA5] * pp.PAGE for p in range(pp.L2A, pp.LAST + 1)}
    rest.update({pp.SKY + i: list(b) for i, b in enumerate(pages or ())})
    rest[pp.READ] = list(patch.pack[:pp.PAGE])
    return sim, Machine(sim, rest)


def ready(patch, pages, memory, registers, turn, stage=None):
    """The painted machine in the middle of a race: everything loaded, the last picture on show"""
    sim, n = machine(patch, pages, memory, registers)
    y, m = patch.syms, sim.memory
    for k, v in dict(v_ready=1, v_on=1, v_l2=1, v_fresh=1, v_turn=turn).items():
        m[y[k]] = v
    n.l2, n.nr[0x12], n.nr[0x15] = 1, pp.L2A // 2, 1
    return sim, n
