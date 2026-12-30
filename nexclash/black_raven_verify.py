"""Black Raven: whole pictures of the build beside the original (nexclash/black_raven.py; games/black_raven.md).

The original plays the recording (designsim.walk). Where it begins a picture of the battle, or a scroll step, two copies go on from that very state with no
interrupt: the original's own code, and the build's on a Next (bankednext) with all its hooks in place. At the end every register with R, all eight
banks, slots and speed are compared, and the picture dot by dot: the build's screen with its sprites laid over it, a line as ink and fill and ring as paper,
must be the original's screen. The lists, patterns and sprites of the build live on from picture to picture, as on the machine.
"""
import collections
import random

import numpy as np

from . import bankednext, designsim, hooklib, hwaddr, lookcheck
from . import black_raven as B

S, PAGE = B.S, B.PAGE
FAST = 6.5                                      # 28 MHz over 3.5 with the memory's waits, the slower core's
LINE_T, LINES, IRQ_LINE = 228, 311, 248         # not-address: a 128K's line and frame, the line of its interrupt
STACK_MAX = 60                                  # not-address: bytes below the game's SP nothing lives in
REGS = 'A F B C D E H L IXh IXl IYh IYl SP SP2 I R xA xF xB xC xD xE xH xL'.split()
SKIPPED = 'R', 'xA', 'xF'                       # the option "Faster big battles" leaves the drawer out: its scratch and what it adds to R
NOT_KEPT = 13                                   # the simulator's own second stack pointer: not a register of the Z80
CMP = B.CMP
ROW = np.array([((y & 0xC0) << 5) | ((y & 7) << 8) | ((y & 0x38) << 2) for y in range(192)])      # not-address: a screen's lines
VIEW, ALL = 192, 256                            # not-address: dots
IRQ_R = 7 + 14                                  # what a frame interrupt adds to R: the seven left of the game's body, 14 on the way to it and back
CODE = 0xA000                                   # not-address: where the hooks' page stands


class Next(bankednext.BankedNext):
    def __init__(self, patch, fast=FAST):
        pages = {2 * b + h: bytes(d[h * PAGE:(h + 1) * PAGE]).ljust(PAGE, b'\0') for b, d in {**patch.extra_banks, **patch.made}.items() for h in (0, 1)}
        pages[B.PG_SPARE] = pages[B.PG_LATE] = bytes(PAGE)
        rom = bytes(patch.altrom_low[1]) + bytes(patch.page)
        bankednext.BankedNext.__init__(self, pages, (rom, rom), t_line=LINE_T, lines=LINES, fast=fast)
        self.patch, self.y, self.begun, self.sent = patch, patch.syms, None, {}
        self.chosen, self.entry, self.colour = 0, 0, {}                                             # the sprites' colours the hooks write
        for i, (_r, first) in enumerate(B.cells_of(patch.runs)[:1]):                               # the arrow's patterns, as the start leaves them
            for k, c in enumerate(first):
                self.pattern[(125 + k) * 128:(126 + k) * 128] = self.pages[B.PG_PIC + c // 64][c % 64 * 128:c % 64 * 128 + 128]        # not-address: patterns

    def nextreg(self, reg, v):
        if reg == 0x43:
            self.chosen = v >> 4 & 7                                                                # not-address: 2: the sprites' first palette
        elif reg == 0x40:
            self.entry = v
        elif reg == 0x41:
            if self.chosen == 2:                                                                    # not-address: the same
                self.colour[self.entry] = v
            self.entry = self.entry + 1 & 255
        if 0x75 <= reg <= 0x79:                                                                     # the same as 0x35-0x39, then the next sprite
            self._attr(self.aidx, reg - 0x75, v)
            self.aidx = self.aidx + 1 & 127
            return
        bankednext.BankedNext.nextreg(self, reg, v)

    def _store(self, slot):
        if self.slot[slot] == bankednext.ROM:                                                       # the game's music writes there now and then: nothing on the machine
            self.mem[slot * PAGE:(slot + 1) * PAGE] = self._held(slot, bankednext.ROM)
        bankednext.BankedNext._store(self, slot)

    def at(self, pc, p):
        return p == bankednext.ROM

    def write_port(self, regs, port, value, *x):
        if port & 255 == 0x5B and self.begun is not None:                                           # not-address: the pattern port; in the frame interrupt
            self.sent[self.pidx >> 7] = self.now() - self.begun                                     # not-address: bytes of a pattern
            self.pattern[self.pidx] = value
            self.pidx = self.pidx + 1 & 0x3FFF                                                      # not-address: the patterns' memory
            return
        bankednext.BankedNext.write_port(self, regs, port, value, *x)

    def late(self):
        """The interrupt's patterns that were not there when the beam came to their sprites"""
        return sum(1 for a in self.attrs[:127] if a[3] & 0x80 and                                   # not-address: all but the arrow
                   self.sent.get((a[3] & 63) * 2 + (a[4] >> 6 & 1), 0) > (LINES - IRQ_LINE + max(0, a[1] - 32)) * LINE_T)              # not-address: a sprite's place

    def var(self, name, n=1, value=None):
        """A variable of the hooks (their page, wherever it stands)"""
        o = self.y[name] - CODE
        if value is not None:
            self.settle()
            self.pages[B.PG_CODE][o:o + n] = value.to_bytes(n, 'little')
            if B.PG_CODE in self.slot:
                self._show(self.slot.index(B.PG_CODE), B.PG_CODE)
        return int.from_bytes(self.page(B.PG_CODE)[o:o + n], 'little')

    def enter(self, m, gap=0):
        """The original's state with the build's changes in the game's code"""
        self.load(lambda p: m.mem[p * PAGE:(p + 1) * PAGE].tolist(), m.out7ffd, m.R, gap=gap)
        self.R[hooklib.PC], self.R[designsim.IFF] = m.reg('pc'), 1                                  # interrupts on, though none comes by itself
        for a, _old, new in self.patch.sites:
            if a == B.T.site('irq.handler'):
                new = B.jump(self.y['w_isr'])                                                       # as `first` leaves it
            self.mem[a:a + len(new)] = list(new)

    def interrupt(self, back):
        """The build's own part of a frame interrupt: the game's body left out. -> what is wrong"""
        r, sp = self.R, 0x775A                                                                      # not-address: the handler's own stack, its return address on it
        a = B.T.site('irq.handler')
        body, stack, regs = self.mem[a + 3:a + 7], self.mem[sp - 60:sp + 2], [int(v) for v in r[:24]]
        self.mem[a + 3:a + 7] = [0xC1, 0xD1, 0xE1, 0xC9]                                            # POP BC, DE, HL; RET
        self.mem[sp:sp + 2] = [back & 255, back >> 8]
        slots, speed, sel = self.slot[:], self.nr[7], self.sel
        r[hooklib.SP], r[hooklib.PC] = sp, a
        self.begun, self.sent = self.now(), {}
        self.run(back, ok=self.at)
        self.begun, late = None, self.late()
        self.mem[a + 3:a + 7], self.mem[sp - 60:sp + 2] = body, stack
        want = regs[:]
        want[hooklib.SP] = sp + 2
        want[15] = want[15] & 0x80 | want[15] + 7 & 0x7F                                            # not-address: R: the seven of the game's body
        bad = ['interrupt: register %s: %d, not %d' % (REGS[i], int(r[i]), want[i]) for i in range(24) if i != NOT_KEPT and int(r[i]) != want[i]]
        if (slots, speed, sel) != (self.slot, self.nr[7], self.sel):
            bad.append('interrupt: slots, speed or the register chosen: %s' % ((slots, self.slot, speed, self.nr[7], sel, self.sel),))
        if late:
            bad.append('interrupt: patterns behind the beam')
        for i in range(24):
            r[i] = regs[i]
        return bad

    def bits(self):
        return np.unpackbits(np.frombuffer(self.page(14) + self.page(15), np.uint8)[ROW[:, None] + np.arange(32)], axis=1)      # not-address: the game's screen

    def picture(self):
        """-> (the screen's dots with the sprites over them, which sprite's colours lie on each dot: 0 none, else 16 x kind + entry + 1)"""
        out, own = self.bits(), np.zeros((VIEW, ALL), np.uint8)
        for a in self.attrs:
            if not a[3] & 0x80:
                continue
            half = (a[3] & 63) * 2 + (a[4] >> 6 & 1)
            v = np.frombuffer(bytes(self.pattern[half * 128:half * 128 + 128]), np.uint8)            # not-address: bytes of a pattern
            v = np.stack([v >> 4, v & 15], 1).reshape(16, 16)
            x0, y0 = a[0] + 256 * (a[2] & 1) - 32, a[1] - 32                                         # not-address: a sprite's place
            for r in range(max(0, -y0), min(16, VIEW - y0)):                                        # not-address: lines
                for q in range(max(0, -x0), min(16, ALL - x0)):                                     # not-address: dots
                    if v[r, q]:
                        out[y0 + r, x0 + q] = v[r, q] == B.LINE
                        own[y0 + r, x0 + q] = (a[2] & 0xF0) + v[r, q]
        return out, own


class Check:
    def __init__(self, patch, collect=0, first=0, fast=FAST, seen=None, every=10):
        self.other, self.every = Next(patch, fast), every                                           # whole interrupts: each so-many-th, and all while a picture is copied
        self.patch, self.next, self.first, self.seen, self.collect = patch, Next(patch, fast), first, seen, collect
        self.c, self.bad, self.examples, self.states = collections.Counter(), collections.Counter(), {}, collections.defaultdict(list)
        self.per, self.on, self.t = collections.defaultdict(lambda: [0, 0.0, 0.0]), False, [0.0, 0.0]
        self.places = {S('pass'): ('picture', S('ret.pass')), S('go.step'): ('scroll', S('ret.step'))}
        self.own = lookcheck.Own()                                                                  # each kind's dots against the original's screen
        self.rows = []                                                                              # what each picture took
        self.frames = None                                                                          # the frames the original drew in this run, see original()
        self.arrow, self.notes = False, {S('arrow.draw'): True, S('arrow.away'): False, S('ret.pass'): True}             # whether it stands on the screen
        self.hidden = np.zeros((8, 0x4000), bool)                                                   # not-address: banks; what may differ
        for a, _old, new in patch.sites:
            q = 5 if a < 0x8000 else 2                                                              # not-address: the bank that stands there
            self.hidden[q, a & 0x3FFF:(a & 0x3FFF) + len(new)] = True                               # not-address: in the bank
        self.hidden[2, 0x2000:0x3800] = True                                                        # not-address: the view buffer: seen on the screen
        a = S('tune.stack') & 0x3FFF                                                               # not-address: in the bank
        self.hidden[6, a:a + 2] = True                                                              # the music notes its stack: one address deeper here
        self.hidden[7, 0:0x1800] = True                                                             # not-address: the screen: compared as a picture
        a = S('plot.stack') & 0x3FFF                                                                # not-address: in the bank
        self.hidden[5, a:a + 2] = True                                                              # the drawer's note of its stack: the arrow's hook has one address more on it
        a = S('spot.kept') & 0x3FFF                                                                    # not-address: in the bank
        self.hidden[5, a:a + 8] = self.hidden[5, a + 15:a + 23] = True                              # and under the marker of a place
        if patch.faster:
            a = S('plot.shift') & 0x3FFF                                                            # not-address: in the bank
            self.hidden[5, a:a + 8] = True                                                          # the drawer's places and sizes
        a = S('arrow.kept') & 0x3FFF                                                                # not-address: in the bank
        self.hidden[5, a - 16:a + 18] = True                                                        # not-address: what lay under the arrow, from pictures without figures

    def stops(self):
        return set(self.places) | set(self.notes) | {B.T.site('irq.handler')}

    def fail(self, key, frame, what=''):
        self.bad[key + '!'] += 1
        if len(self.examples.setdefault(key + "!", [])) < 3 + 90 * ("LONG" in __import__("os").environ):
            self.examples[key + '!'].append((frame, what))

    def hit(self, frame, m):
        pc = m.reg('pc')
        if pc in self.notes:
            if pc != S('arrow.draw') or m.reg('b') >= 0xC0:                                         # not-address: high byte of the screen; else in the buffer
                self.arrow = self.notes[pc]
            return
        if frame < self.first:
            return
        if pc == B.T.site('irq.handler'):
            self.c['interrupts'] += 1
            if self.c['interrupts'] % self.every == 0 or m.peek(S('arrow.busy')):
                self.whole_interrupt(frame, m)
            return
        name, end = self.places[pc]
        if name == 'scroll' and not self.on:
            return
        self.on = True
        if len(self.states[name]) < self.collect:
            self.states[name].append(m.copy())
        self.compare(frame, m, name, end)

    def whole_interrupt(self, frame, m):
        """The game's handler with all it does (keys, arrow, sound) beside the build's: no figures, the arrow where the original draws it"""
        q, n, end = m.copy(), self.other, m.peekw(m.reg('sp'))
        self.frames = None
        if not q.runT(400000, stop=end):                                                            # not-address: some frames
            self.fail('interrupt: the original does not come to its end', frame)
            return
        n.enter(m)
        n.var('a_on', value=int(self.arrow))
        try:
            n.run(end, ok=n.at, limit=300000)
        except (RuntimeError, ValueError) as e:
            self.fail('interrupt never came back', frame, str(e))
            self.other = Next(self.patch, n.fast)
            return
        self.c['interrupts compared'] += 1
        self.memory(frame, 'interrupt', q, n)

    def compare(self, frame, m, name, end):
        q, n = m.copy(), self.next
        q.poke(S('bars.halt'), 0)                                                                   # a HALT with no interrupt: passed by, in both
        q.R[designsim.IFF], t = 0, designsim.T(q)
        drawn, self.frames = original(q, end)
        if drawn is None:
            self.fail(name + ': the original does not come to its end', frame)
            return
        took = designsim.T(q) - t
        n.enter(m)
        n.mem[S('bars.halt')] = 0
        n.var('a_on', value=int(self.arrow))
        try:
            mine = n.run(end, ok=n.at, limit=3000000)
            r = n.var('v_r')
            for x in n.interrupt(end):
                self.fail(x, frame)
            if n.var('v_r') != r & 0x80 | r + IRQ_R & 0x7F:                                         # not-address: R counts in 7 bits
                self.fail('interrupt: a hook does not get what it adds to R', frame)
        except (RuntimeError, ValueError) as e:
            self.fail(name + ' never came back', frame, str(e))
            raise Lost(str(e))
        self.c[name + 's'] += 1
        p = self.per[name]
        self.rows.append((name, frame, took, mine, n.var('v_units'), n.var('v_effects'), n.var('v_cells'), n.c.pop('pattern bytes', 0) // 128))    # not-address: bytes of a pattern
        p[0], p[1], p[2] = p[0] + 1, p[1] + took, p[2] + mine
        self.t[0], self.t[1] = self.t[0] + took, self.t[1] + mine
        self.memory(frame, name, q, n)
        shown = sum(1 for a in n.attrs[:127] if a[3] & 0x80)                                        # not-address: all but the arrow
        self.c['most sprites'] = max(self.c['most sprites'], shown)
        self.c['figures'] += n.var('v_units') + n.var('v_effects')

        if name == 'picture':
            want, own, other = self.view                                                            # other: a frame, marker, bar or turned dot in the original
            for i in np.unique(own[own > 0] >> 4):
                area = (own >> 4 == i) & (own > 0)
                self.own.add(frame, B.KINDS[i], dots(area & (own & 15 == B.LINE)), dots(area & (want == 1)), covered=dots(area & other))
        if self.seen is not None and name == 'picture':                                             # what the original drew as a figure, by its place in the order
            self.seen.add(frame, range(drawn), range(n.var('v_units') + n.var('v_effects')))

    def memory(self, frame, name, q, n, clear=None):
        """Banks, slots, speed, the picture, registers with R. clear: the part of the view where no figure may be (a box, drawn over them there)"""
        n.settle()
        sp = q.reg('sp')
        for b in range(8):                                                                          # not-address: banks
            if not any(p in n.pages for p in (2 * b, 2 * b + 1)):
                continue
            mine_ = np.array([x for h in (0, 1) for x in (n.pages.get(2 * b + h) or q.mem[(2 * b + h) * PAGE:(2 * b + h + 1) * PAGE].tolist())], np.uint8)
            d = np.nonzero((mine_ != q.mem[b * 0x4000:(b + 1) * 0x4000]) & ~self.hidden[b])[0]       # not-address: bytes of a bank
            if b == 5:
                d = d[(d < (sp & 0x3FFF) - STACK_MAX) | (d >= sp & 0x3FFF)]                         # not-address: in the bank
            if len(d):
                self.fail('%s: bank %d' % (name, b), frame, (len(d), ['%X %02X %02X' % (x, int(q.mem[b * 0x4000 + x]), int(mine_[x])) for x in d[:4]]))                    # not-address: bytes of a bank
        b = 2 * (q.out7ffd & 7)
        if n.slot != [bankednext.ROM, bankednext.ROM, 10, 11, 4, 5, b, b + 1] or n.nr[7] & 3:       # not-address: the game's own pages
            self.fail(name + ': slots or speed', frame, (n.slot[:], n.nr[7]))
        got, own = n.picture()
        want = np.unpackbits(q.mem[7 * 0x4000 + ROW[:, None] + np.arange(32)], axis=1)               # not-address: the screen's bank
        turned = own == 16 * B.KINDS.index('effect') + B.LINE                                       # dots an effect turns over are drawn as lines
        wrong = (got != want) & ~(turned & (want == 0))
        first = got != want
        if q.peek(S('band')):                                                                       # the box drawn with the arrow goes over the figures; here under them
            wrong &= own == 0
        if self.frames is not None:                                                                 # frames round what is chosen: a scroll step leaves them over the figures;
            framed = wrong & (own > 0) & (want == self.frames) & (n.bits() == self.frames)          # here under them. Their own dots alone, black or white as they are drawn
            self.c['dots of a frame behind a figure'] += int(framed.sum())
            wrong &= ~framed
        panel = wrong & (own >= 16 * B.KINDS.index('arrow'))                                        # the panel's bars are drawn over the arrow; here under it
        panel[:, :VIEW] = False
        self.c['dots of the panel behind the arrow'] += int(panel.sum())
        wrong &= ~panel
        if q.peek(S('spot.on')):                                                                  # the marker of a place is drawn over a figure; here under it
            a = q.peekw(S('spot.kept') + 12) & 0x1FFF                                                   # not-address: its first line in the screen
            y, x = (a >> 11 << 6 | a >> 2 & 0x38 | a >> 8 & 7) + np.arange(8), (a & 31) * 8 + np.arange(8)      # not-address: a screen address's line and column
            y = y[y < VIEW]
            behind = wrong[np.ix_(y, x)] & (own[np.ix_(y, x)] > 0)
            self.c['dots of a marker behind a figure'] += int(behind.sum())
            wrong[np.ix_(y, x)] &= ~behind
            if name == 'scroll':                                                                    # LDIR's two undocumented flags come from the last byte kept
                n.R[1] = n.R[1] & 0xD7 | int(q.R[1]) & 0x28                                         # not-address: flags
        self.c['dots compared'] += got.size
        self.c['figure dots'] += int((own > 0).sum())
        if not self.patch.outline:                                                                  # the option: the ring's dots show the scenery
            near = np.lib.stride_tricks.sliding_window_view(np.pad(own > 0, 3), (7, 7)).any((2, 3))         # not-address: three dots round
            wrong &= ~(near & (want == 0))
        if name == 'picture' and self.patch.outline and (own == B.RING).any() | (own == 16 + B.RING).any():     # not-address: colours of a kind
            cells = q.mem[7 * 0x4000 + 0x1800:7 * 0x4000 + 0x1B00].reshape(24, 32)[:, :24]            # not-address: the screen's bank, its cells, the view
            paper = int(np.bincount(cells.reshape(-1) >> 3 & 7).argmax())                           # not-address: bits of an attribute
            field = (0xE0 if paper & 2 else 0) | (0x1C if paper & 4 else 0) | (3 if paper & 1 else 0)     # not-address: RRRGGGBB
            self.c['rings compared with the field'] += 1
            if any(n.colour.get(16 * k + B.RING) != field for k in range(5)):                # not-address: the same; kinds with a ring
                self.fail('the ring has not the colour of the field', frame, (hex(field), {k: hex(v) for k, v in n.colour.items()}))
        self.view = want, own, first & ~wrong
        if clear is not None:
            figure = (own > 0) & (own < 16 * B.KINDS.index('arrow'))                                # not-address: colours of a kind
            if figure[clear].any():
                self.fail(name + ': figures over it', frame, int(figure[clear].sum()))
            wrong[clear] = False
        if wrong.any():
            y, x = np.nonzero(wrong)
            self.fail(name + ': the picture', frame, '%d dots, x %d-%d y %d-%d' % (wrong.sum(), x.min(), x.max(), y.min(), y.max()))
            self.last = got, want, own, wrong
        for i in CMP[:24]:
            if i != NOT_KEPT and not (self.patch.faster and REGS[i] in SKIPPED) and int(q.R[i]) != int(n.R[i]):
                self.fail('%s: register %s' % (name, REGS[i]), frame, (int(q.R[i]), int(n.R[i])))
        for k, v in list(n.c.items()):
            if k.endswith('!'):
                self.fail(k[:-1], frame, v)
                del n.c[k]

    def result(self):
        self.c.update(self.bad)
        return self.c


def dots(a):
    return list(zip(*(v.tolist() for v in np.nonzero(a))))


def view(m):
    """The dots of the original's view buffer"""
    return np.unpackbits(m.mem[2 * 0x4000 + 0x2000 + ROW[:, None] + np.arange(24)], axis=1)         # not-address: a bank, the buffer in it, its columns


def original(q, end):
    """The original from its state to `end` -> (how many figures it drew, None when it does not come there; the dots of the frames round
    units and buildings it drew into the view: 0 or 1 as they are drawn, 2 elsewhere)"""
    drawn, entry, figures = [0], S('plot.entry'), {S('ret.unit'), S('ret.effect'), S('ret.fire'), S('ret.blaze')}
    house, frames = S('building.frame'), np.full((VIEW, ALL), 2, np.uint8)

    def hit(m, pc):
        if pc == entry and m.peekw(m.reg('sp')) in figures:
            drawn[0] += 1
        elif pc == entry or pc == house:                                                            # the frame drawn on black and on white: its dots are the same in both
            on = []
            for ground in (0, 255):
                k = m.copy()
                k.mem[2 * 0x4000 + 0x2000:2 * 0x4000 + 0x3800] = ground                             # not-address: a bank, the buffer in it
                k.runT(400000, stop=m.peekw(m.reg('sp')))                                           # not-address: far more than it takes
                on.append(view(k))
            its = on[0] == on[1]
            frames[:, :VIEW][its] = on[0][its]
        return pc == end
    q.keys_idle()
    try:
        for _ in range(70):                                                                         # not-address: far more than a picture takes
            q.run(60000, {entry, end, house}, hit)                                                         # not-address: a count of instructions
    except designsim._Stop:
        return drawn[0], frames
    return None, None


class Lost(Exception):
    """A hook did not come back: nothing behind it can be compared"""


def play(patch, path, stop=None, **k):
    """-> the Check after the recording, or its first `stop` frames"""
    c = Check(patch, **k)
    try:
        _m, c.c['frames'], why = designsim.walk(path, c.stops(), c.hit, last=stop or 9999999)       # not-address: a count of frames
        if why:
            c.c['ends: %s' % str(why)[:80]] = 1
    except Lost:
        pass
    c.result()
    return c


# ---- what no recording has: made up in the game's own lists -------------------------------------------------------------------------------
UNITS, EFFECTS = 102, 24                        # not-address: places in the lists
ENEMY = 48                                      # not-address: the first place of the other side's units


def unit(m, i, kind, x, y, way=0, state=0, alive=True):
    """Unit i of the lists: kind 0-26, on tile x, y of the view; state: bit 0 the step, 0x80 at rest, 0xA0 strikes"""
    x, y = x + m.peek(S('camera.x')), y + m.peek(S('camera.y'))
    m.poke(S('units') + 16 * i, x if alive else 0, y, way, state, kind, 50, 0, 0, 0, 0, 0, 0, 0, 0, x, y)       # not-address: bytes of a unit
    wx, wy = 16 * x, 16 * y + 16                                                                # not-address: dots of a tile
    m.poke(S('places') + 4 * i, wx & 255, wx >> 8, wy & 255, wy >> 8)


def empty(m):
    m.poke(S('units'), *bytes(16 * UNITS))                                                      # not-address: bytes of a unit
    m.poke(S('effects'), *bytes(12 * EFFECTS))                                                  # not-address: bytes of an effect
    m.poke(S('chosen'), 0)
    m.poke(S('orders'), 0)
    m.poke(S('fires'), 0)


def effect(m, i, kind, x, y, phase, left):
    """Effect i: kind 1-18, dots x, y of the view"""
    x, y = x + 16 * m.peek(S('camera.x')), y + 16 * m.peek(S('camera.y'))                             # not-address: dots of a tile
    m.poke(S('effects') + 12 * i, x & 255, x >> 8, y & 255, y >> 8, kind, 2, 4, 0, phase, left, 0, 0)           # not-address: bytes of an effect


def seen_tiles(m):
    """The view's tiles without fog"""
    at = S('map') + 64 * m.peek(S('camera.y')) + m.peek(S('camera.x'))                                # not-address: tiles of a row
    return [(x, y) for y in range(12) for x in range(12) if not m.peek(at + 64 * y + x) & 0x80]     # not-address: the view, the fog's bit


def battle(m, own, foe, big, seed, effects=0, fires=0):
    """A made-up battle: own and foe units on the view's two halves, `big` of each side of the 24 x 24 types. -> units"""
    rng, n = random.Random(seed), 0
    empty(m)
    tiles = sorted(seen_tiles(m), key=lambda c: c[1] + 3 * rng.random())
    for side, (many, first, mine) in enumerate(((own, 0, [c for c in tiles if c[0] < 6]), (foe, ENEMY, [c for c in tiles if c[0] > 5]))):
        for i in range(min(many, len(mine))):
            t = rng.choice((7, 8)) if i < big else rng.randrange(7)                             # not-address: the types of 24 x 24
            strikes = t > 6 or m.peek(S('strike.pages') + t)
            unit(m, first + i, t + 9 * side, *mine[i], rng.randrange(8), rng.choice((0, 1, 0x80, 0xA0) if strikes else (0, 1)))
            n += 1
    for i in range(effects):
        effect(m, i, rng.choice([k for k in range(1, 19) if k != NO_EFFECT]), rng.randrange(180), rng.randrange(180), rng.randrange(3), 1 + rng.randrange(3))
    burning = [i for i in range(64) if m.peek(S('buildings') + 8 * i)][:fires]
    m.poke(S('fires'), len(burning), *burning)
    return n


NO_EFFECT, LONG_EFFECT = 15, 6                  # not-address: 15: no handler; 6 has eight pictures, others three or four


def after(c, name, q, n, addr, back, clear=None, dark=False, then=None, **regs):
    """A routine of the game called in both machines as they stand. dark: the game has interrupts off; else a frame interrupt
    comes behind it"""
    q.R[designsim.IFF] = 0
    for k, v in regs.items():
        q.reg(k, v)
    words = [w for w in (then, back) if w is not None]                                          # then: an address the routine itself takes off the stack
    sp = q.reg('sp') - 2 * len(words)                                                           # not-address: bytes of an address
    stack = [b for w in words for b in (w & 255, w >> 8)]
    q.poke(sp, *stack)
    q.reg('sp', sp)
    q.reg('pc', addr)
    n.R[:24] = [int(v) for v in q.R[:24]]
    n.mem[sp:sp + len(stack)], n.R[hooklib.PC], n.R[designsim.IFF] = stack, addr, 0 if dark else 1
    if n.port7 != q.out7ffd:
        n.paged(q.out7ffd)
    _drawn, c.frames = original(q, back)
    try:
        n.run(back, ok=n.at, limit=3000000)
    except (RuntimeError, ValueError) as e:
        c.fail(name + ' never came back', name, str(e))
        return False
    if not dark:
        for x in n.interrupt(back):
            c.fail(x, name)
    c.memory(name, name, q, n, clear)
    return True


def unit_tests(patch, states, few=False):
    """What the recordings reach seldom or never -> Counter (keys ending in FAIL! are faults): every type of unit in each direction and state, the fallen,
    every effect, battles up to more figures than there are sprites, the boxes and the cleared screen, scroll steps. few: a sample, for the planted faults"""
    out, c, end = collections.Counter(), Check(patch), S('ret.pass')
    if not states.get('picture') or not states.get('scroll'):
        out['no picture or scroll step to start from FAIL!'] = 1
        return out
    base = states['picture'][0]
    tiles, cells = seen_tiles(base), set()
    c.arrow = True

    def show(what, m):
        try:
            c.compare(what, m, 'picture', end)
        except Lost:
            c.next = Next(patch)
            return
        n, shown = c.next, 0
        page = n.page(B.PG_CODE)
        for name, many in (('units', 'v_units'), ('effects', 'v_effects')):
            o = n.y[name] - CODE
            for i in range(n.var(many)):
                cells.add(page[o + ENTRY * i + 8] | page[o + ENTRY * i + 9] << 8)                 # not-address: its first cell
                shown += 1
        out['figures'] += shown
        out['cases'] += 1

    def picture(m):
        """A picture in both machines -> the original behind it; c.next stands behind the build's"""
        q = m.copy()
        q.poke(S('bars.halt'), 0)
        q.R[designsim.IFF] = 0
        try:
            c.compare('before', m, 'picture', end)
        except Lost:
            c.next = Next(patch)
            return None
        return q if q.runT(4000000, stop=end) else None                                         # not-address: enough
    cases = [(t, w, s) for t in range(27) for w in range(8) for s in (0, 1, 0x80, 0xA0) if s != 0xA0 or t > 17 or t % 9 > 6 or base.peek(S('strike.pages') + t % 9)]
    cases = cases[::37] if few else cases                                                       # not-address: a sample
    for at in range(0, len(cases), 30):                                                         # not-address: so many in a picture
        m = base.copy()
        empty(m)
        for i, (t, w, s) in enumerate(cases[at:at + 30]):                                       # not-address: the same
            unit(m, i, t, *tiles[(i * 7 + at) % len(tiles)], w, s)
        show('units %d' % at, m)
    m = base.copy()
    empty(m)
    for t in range(27):
        unit(m, t, t, *tiles[t * 5 % len(tiles)], alive=False)
    show('the fallen', m)
    for k in range(1, 19, 6 if few else 1):
        if k == NO_EFFECT:
            continue
        for tick in range(1 if few else 3):                                                     # the game's own clocks choose a picture too
            m = base.copy()
            empty(m)
            m.poke(S('ticks'), tick, tick)
            for i in range(8):                                                                  # not-address: phases
                effect(m, i, k, 20 + 20 * i, (30 + 47 * i) % 190, i if k == LONG_EFFECT else i % (4 if k < 3 else 3), 1 + i % 3)
            show('effect %d' % k, m)
    for own, foe, big, fx in ((6, 6, 1, 3), (20, 20, 4, 8)) if few else ((0, 0, 0, 0), (6, 6, 1, 3), (20, 20, 4, 8), (48, 48, 0, 24), (48, 48, 8, 24), (48, 54, 48, 24)):
        for seed in (1, 2):
            m = base.copy()
            battle(m, own, foe, big, seed, fx, 3)
            show('battle %d %d %d' % (own, foe, big), m)
            if own + foe == 0:
                break
    steps = states['scroll'][0]
    for way in (1, 2, 4, 8) if few else (1, 2, 4, 5, 6, 8, 9, 10):                              # right, left, down, up and between
        m, q = steps.copy(), None
        for i, (t, w, st) in enumerate(cases[:12]):                                             # not-address: a few
            unit(m, i, t, *tiles[i * 5 % len(tiles)], w, st)
        m.reg('pc', S('pass'))
        q = picture(m)
        if q is None:
            continue
        for i in range(24):                                                                     # not-address: registers
            q.R[i] = steps.R[i]
        to = q.peekw(S('step.ways') + 2 * way)                                                  # not-address: words
        if after(c, 'scroll', q, c.next, S('go.step'), S('ret.step'), then=to):
            out['scroll steps'] += 1
        else:
            c.next = Next(patch)
    for dark in (False, True):                                                                  # a box, a box over a box, the screen cleared: in a level, in the menu
        m = base.copy()
        battle(m, 20, 20, 3, 5)
        q = picture(m)
        if q is None:
            continue
        clear = np.zeros((VIEW, ALL), bool)
        for what, addr, box, regs in (('box', 'box.draw', (3, 3, 10, 8), {}), ('second box', 'box.draw', (8, 8, 12, 6), {}),
                                      ('cleared', 'screen.clear', (0, 0, 32, 24), dict(de=0xDAFE))):                # not-address: the last byte cleared; the box: line, column, width, lines
            y, x, w, h = box
            clear[8 * y:8 * (y + h), 8 * x:8 * (x + w)] = True                                  # not-address: dots of a field
            if dark:                                                                            # with the shadow
                clear[8 * y:8 * (y + h + 1), 8 * x:8 * (x + w + 1)] = True                      # not-address: the same
            regs = regs or dict(de=y << 8 | x, bc=w << 8 | h)
            if not after(c, what, q, c.next, S(addr), end, clear=clear, dark=dark, **regs):
                c.next = Next(patch)
                break
            out['boxes'] += 1
    out['pictures shown'] = len(cells)
    for k, v in c.bad.items():
        out[k + ' FAIL!'] = v
    unit_tests.examples, unit_tests.cells = c.examples, cells
    return out


ENTRY = 12                                      # not-address: bytes of a figure in the hooks' lists
NEGATIVES = {'the list of figures is never emptied': dict(unhook=('w_list',)),
             'a box is drawn under the figures': dict(unhook=('w_box',)),
             'the figures stay when the screen is cleared': dict(unhook=('w_clear',)),
             'a new picture never brings its figures': dict(unhook=('w_copy',)),
             'a scroll step down leaves the figures': dict(unhook=('w_down',)),
             'a scroll step up leaves the figures': dict(unhook=('w_up',)),
             'a scroll step to the side leaves the figures': dict(unhook=('w_side',)),
             'the end of a scroll step leaves the speed': dict(unhook=('w_end',)),
             'the game goes on at 28 MHz': dict(poke={'slots_speed.neg_speed': bytes(3)}),
             'the ring never gets the colour of the field': dict(poke={'ground.neg_ring': b'\xC9'}),
             'nothing covers a figure': dict(poke={'covered.neg_cover': bytes(1)})}


def negative_patches(make):
    """make(**options) -> an applied Patch; -> [(name, Patch with one fault)]"""
    return [(n, make(**k)) for n, k in NEGATIVES.items()]
