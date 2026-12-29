"""El Capitan Trueno: the checks. At every patched place the original and the build run from the same recorded state: registers with R, all
of the game's memory. The sprite layer after every copy against what the game's own plotter gives for the same figures (its dots and its
colours); Layer 2 against the game's foreground map; interrupts inside the hooks; planted faults. Used by nexclash/trueno.py."""
import collections

from . import hooklib, hwaddr, lookcheck, spritecheck
from .trueno import (ATTRS, BUFFER, CLEAN, CMP, ENTRY, FLAGS, HOOK_PAGE, L2_PAGE, MAP, MODE, PAGE, PORTRAIT_PAGE, RAM, S, TABLE, Art, word, INSIDE, OUTLINE)

COPY, SCREEN = S('local.copy.task.main'), S('local.screen.new.main')
# place: (addresses it goes on at, None = its caller, routines that return at once in both, what it is)
PLACES = {ENTRY: (S('local.fig.plot_next'), (), 'figure'), COPY: (None, (), 'interrupt task'), SCREEN: (S('local.screen.new_next'), (), 'new screen'),
          S('local.screen.clear.main'): (S('local.screen.clear_next'), (), 'screen clear'), S('local.pause.begin'): (None, (S('local.pause.window'),), 'pause'), S('local.screen.code.main'): (S('local.screen.code_next'), (S('local.screen.shift_out'),), 'code screen'),
          S('local.screen.fade.main'): (S('local.screen.fade_next'), (S('local.screen.fade_attrs'),), 'fade'), S('local.panel.portraits'): (None, (), 'portraits'), S('local.render.ready.main'): (S('local.render.ready_next'), (), 'render ready'),
          S('local.wait.delay'): (None, (), 'delay'), S('local.sound.effect'): (None, (S('local.sound.play'),), 'sound'), S('local.text.glyph.main'): (S('local.text.glyph_next'), (), 'letter'),
          S('local.menu.show'): (S('local.menu.loop'), (S('local.menu.print'),), 'menu'), S('local.game.start.main'): (S('local.game.start_next'), (S('local.game.init'),), 'game start'), S('local.menu.print'): (None, (S('local.menu.first_item'), S('local.menu.next_item')), 'menu lines'),
          S('local.pause.item.main'): (None, (S('local.text.print'),), 'pause item')}
# registers the game sets again before it reads them (tools/deadcheck.py over the recording; by number: A F B C D E H L IX)
# 0x5FFD (menu lines): A, H, L. The one CALL (0x5FCA) goes on with LD A,1, a delay that keeps HL, then 0x6019, which reads no HL
# before it is set again (key read 0xA378, LD HL at 0x603E, 0x5FF0); the other way in is JP 0x5FFD (0x61A0, a tail call). In play
# both builds print through 0xA30C to its CP 0xFF; the build with a state word prints one record more, so only HL can differ
# there. The checker skips the printer, so the hook's own last values show here.
# 0x5FCA (menu): A. The next instruction, 0x5FCD, is LD A,1.
DEAD = {S('local.menu.show'): (0,), S('local.menu.print'): (0, 6, 7), COPY: (0, 1, 2, 3, 4, 5, 6, 7), S('local.panel.portraits'): (0, 1, 2, 3, 4, 5, 6, 7), S('local.sound.effect'): (7,), S('local.game.start.main'): (0, 1), 'plotter': (4, 5, 8, 9)}
PAUSE_ITEM, ATTRS_END = 0xA621, 0x5B00         # not-address: the pause window's item 4; the screen's end
R_REG = 15                                      # R: the game takes it for chance only (three LD A,R); the build's own instructions move it
WINDOW = (8, 16, 248, 128)                      # not-address: the play window on the screen
ALLOWED = ((S('local.plot.row_code.main'), S('local.plot.row_code_end')),)                   # the plotter's row code, made anew before each row: shorter for skipped cells
FAST = 6.75                                     # 28 MHz over 3.5 with the memory's waits, the slower core's


def quick(mem, R, start, stop):
    from skoolkit import CSimulator
    s = CSimulator(bytearray(mem))
    for i, v in enumerate(R):
        s.registers[i] = v
    s.run(start, stop)
    return s.memory, list(s.registers)


class Next(hooklib.NextModel):
    """hooklib's Next with the pages in slots 0 to 3 and the sprites' palette"""

    def __init__(self, sim, patch, rom, **k):
        self.lib = {p: bytearray(d) for p, d in patch.pages.items()}
        for p in range(L2_PAGE, L2_PAGE + 6):
            self.lib[p] = bytearray(b'\xE3') * PAGE
        self.home = {0: 0xFF, 1: 0xFF, 2: 10, 3: 11}           # not-address: the slots in play
        self.slots, self.rom, self.colour, self.at = dict(self.home), rom, [0] * 256, 0
        hooklib.NextModel.__init__(self, sim, **k)
        self.nr[0x43] = 0

    def flush(self):
        for s in range(4):
            if self.slots[s] != self.home[s]:
                self.c['a slot was left on another page!'] += 1
                self.slot_to(s, self.home[s])

    def slot_to(self, s, v):
        at, mem, old = s * PAGE, self.sim.memory, self.slots[s]
        if old == v:
            return
        now = bytes(mem[at:at + PAGE])
        if old == 0xFF:
            if now != self.rom[at:at + PAGE]:
                self.c['the ROM was written!'] += 1
        elif old in (10, 11):                                  # not-address: the game's own pages
            self.lib[old] = bytearray(now)
        else:
            self.lib[old][:] = now
        mem[at:at + PAGE] = self.rom[at:at + PAGE] if v == 0xFF else self.lib.setdefault(v, bytearray(PAGE))
        self.slots[s] = v

    def nextreg(self, reg, v):
        hooklib.NextModel.nextreg(self, reg, v)
        if 0x50 <= reg <= 0x53:                                # not-address: slots 0 to 3
            self.slot_to(reg - 0x50, v)                        # not-address: NextReg number
        elif reg == 0x40:                                      # not-address: NextReg number
            self.at = v
        elif reg == 0x41:                                      # not-address: NextReg number
            if self.nr[0x43] & 0x70 == 0x20:                   # not-address: the sprites' first palette
                self.colour[self.at] = v
            self.at = self.at + 1 & 255

    def read_port(self, regs, port):
        if port == 0x253B and 0x50 <= self.sel <= 0x53:        # not-address: ports, slots
            return self.slots[self.sel - 0x50]                 # not-address: NextReg number
        return hooklib.NextModel.read_port(self, regs, port)

    def layer(self):
        """{(x, y): palette entry} of the sprites inside the window"""
        out, x0, y0, x1, y1 = {}, *WINDOW
        for a in self.attrs:
            if not a[3] & 0x80:
                continue
            n = (a[3] & 63) * 2 + (a[4] >> 6 & 1)
            data = self.pattern[128 * n:128 * n + 128]         # not-address: bytes of a pattern
            left, top = (a[0] | (a[2] & 1) << 8) - 32, a[1] - 32
            for i, b in enumerate(data):
                if b:
                    y, x = i >> 3, 2 * (i & 7)
                    for k, v in ((0, b >> 4), (1, b & 15)):
                        if v:
                            px = left + (15 - x - k if a[2] & 8 else x + k)
                            py = top + (15 - y if a[2] & 4 else y)
                            if x0 <= px < x1 and y0 <= py < y1:
                                out[px, py] = v
        return out


class Checker:
    def __init__(self, patch, collect=0):
        from .build import rom48
        from .sk import _rw_simulator
        self.patch, self.collect = patch, collect
        self.rom = bytes(rom48())
        self.build_rom = self.rom[:PAGE] + patch.page
        self.sim = _rw_simulator()(bytearray(0x10000), {}, config={'int_active': 0})       # not-address: 64K
        self.sim.memory[:RAM] = self.build_rom
        self.nx = Next(self.sim, patch, self.build_rom, speed=3, fast=FAST)
        for i, v in enumerate(patch.stub_extra[len(patch.setup):len(patch.setup) + 16]):
            self.nx.colour[i] = v
        self.c, self.ex = collections.Counter(), collections.defaultdict(list)
        self.states, self.kept, self.frame, self.figs, self.shapes = [], collections.Counter(), 0, [], {}
        self.seen, self.own = spritecheck.Passes(), lookcheck.Own()
        self.dead, self.shaken = {}, 0

    def fail(self, k, info=()):
        self.c[k + '!'] += 1
        if len(self.ex[k]) < 4:
            self.ex[k].append((self.frame,) + tuple(info))

    def interrupt(self, m, r):
        r[12] = r[12] - 2 & 0xFFFF
        m[r[12]], m[r[12] + 1] = r[24] & 255, r[24] >> 8
        r[24] = word(m, r[14] << 8 | 0xFF)
        r[26] = 0

    def run(self, pc, R, mem, sites, inject=None):
        """The place from this state, sites patched or not -> (memory, registers) where it goes on; None: it did not"""
        sim, nx = self.sim, self.nx
        m, r, ops = sim.memory, sim.registers, sim.opcodes
        stop, skip, _name = PLACES[pc]
        if pc == PAUSE_ITEM and self.patch.files:              # the build shows the sword as a sprite and prints the price only:
            skip = ()                                          # the printer runs in both, so both end in its own registers
        m[RAM:] = mem[RAM:]
        m[:RAM] = self.build_rom
        for a, _old, new in self.patch.sites if sites else ():
            m[a:a + len(new)] = new
        r[:] = R
        nx.t_last, r[24] = r[25], pc
        back, sp, n, self.taken = word(mem, R[12]), R[12], 0, inject is None
        while n < 3000000:                                     # not-address: instruction budget
            p = r[24]
            if n and ((stop is None and p == back and r[12] == sp + 2) or (p == stop and r[12] == sp)):
                nx.flush()
                return bytes(m), list(r)
            if p in skip:
                r[24], r[12] = word(m, r[12]), r[12] + 2
            elif inject is not None and n >= inject and r[26]:
                self.interrupt(m, r)
                inject, self.taken = None, True
            else:
                ops[m[p]]()
            n += 1
        nx.flush()
        return None

    def step(self, pc, R, mem, inject=None):
        name, c, hook = PLACES[pc][2], self.c, self.nx.lib[HOOK_PAGE]
        y = self.patch.syms
        c[name] += 1
        if pc == 0xA18F and c[name] > 60 and c[name] % 5000:   # not-address: the menu's wait calls it all the time: one call in 5000
            return None
        if self.kept[pc] < self.collect or (pc == COPY and mem[FLAGS] & 1 and self.kept['copy'] < self.collect):
            self.kept[pc if not (pc == COPY and mem[FLAGS] & 1) else 'copy'] += 1
            self.states.append((pc, list(R), mem, bytes(hook), list(self.figs)))
        if pc == S('local.wait.delay'):
            R = list(R)
            R[4] = 0                                           # not-address: D: the delay's loop, shortened alike in both
        if pc == S('local.render.ready.main'):
            hook[y['V_LAST']] = hook[y['V_FRM']] - 4 & 255     # the wait itself: unit case
        if pc == ENTRY and mem[(R[8] << 8 | R[9]) + 3 & 0xFFFF] & 1:
            self.figure(R, mem)
        if pc == S('local.pause.begin') and mem[FLAGS] & 1:
            self.fail('a render waits when the pause begins')
        if pc == COPY and mem[FLAGS] & 1:
            o = quick(self.rom + mem[RAM:], R, pc, word(mem, R[12]))
            c['copies'] += 1
        else:
            o = self.run(pc, R, mem, False) if inject is None else self.run(pc, R, mem, False, 0)
        b = self.run(pc, R, mem, True, inject)
        if not self.taken:                                     # the hook was over before the interrupt
            c['unit cases'] -= 1
            return None
        if o is None or b is None:
            return self.fail('%s: did not come back' % name)
        self.same(pc, name, R, mem, o, b)
        if pc == COPY and mem[FLAGS] & 1:
            self.shown(mem)
        if pc == SCREEN:
            self.figs = []

    def same(self, pc, name, R, mem, o, b):
        bad = [i for i in CMP if o[1][i] != b[1][i] and i != R_REG and i not in DEAD.get(pc, ())]
        if bad:
            self.fail(name + ': registers', ([(i, o[1][i], b[1][i]) for i in bad],))
        m1, m2 = bytearray(o[0][RAM:]), bytearray(b[0][RAM:])
        for a, old, new in self.patch.sites:                   # the patched bytes themselves
            if m2[a - RAM:a - RAM + len(new)] == new:
                m2[a - RAM:a - RAM + len(new)] = m1[a - RAM:a - RAM + len(new)]
        if pc == PAUSE_ITEM and self.patch.files:              # the screen differs by design: no glyphs of the sword
            m1[:ATTRS_END - RAM] = m2[:ATTRS_END - RAM]
        sp = o[1][12]
        m1[sp - 80 - RAM:sp - RAM] = m2[sp - 80 - RAM:sp - RAM]                      # not-address: dead stack
        if pc == COPY and mem[FLAGS] & 1:
            clean = mem[ATTRS:ATTRS + 420] if mem[MODE] == 34 else mem[CLEAN:CLEAN + 420]            # not-address: 30 x 14 cells
            down = 1 if self.nx.lib[HOOK_PAGE][self.patch.syms['V_SHK']] else 0
            for row in range(14):
                at = S('local.screen.window_attrs') - RAM + 32 * row
                m1[at:at + 30] = m2[at:at + 30]
                if row + down < 14 and bytes(m2[at + 32 * down:at + 32 * down + 30]) != clean[30 * row:30 * row + 30]:
                    self.fail('the window\'s colours are not the scenery\'s', (row,))
            m1[0x5841 - RAM + 448:0x5841 - RAM + 478] = m2[0x5841 - RAM + 448:0x5841 - RAM + 478]     # not-address: the shaken copy's last row
        if m1 != m2:
            d = [i + RAM for i in range(len(m1)) if m1[i] != m2[i]]
            self.fail(name + ': memory', (len(d), ['%04X' % a for a in d[:6]]))

    # ---- the figures
    def shape(self, mem, f, flags):
        """What the game's plotter draws for a frame: ({(x, y): colour}, its mask), from the place it is given"""
        t = TABLE + 4 * f
        w, lines, at = mem[t] & 31, mem[t + 1], word(mem, t + 2)
        key = (f, flags & 0xC0, mem[t], bytes(mem[at:at + (w + 1) * lines + 16]))
        if key not in self.shapes:
            m = bytearray(self.rom + mem[RAM:])
            m[0xE600:0xE604] = bytes([f, 40, 76, flags & 0xC5 | 5])                  # not-address: a figure in the window's middle
            m[S('local.fig.spare_place'):S('local.fig.spare_end')], m[MODE], m[S('local.plot.map_operand.main'):S('local.plot.map_operand_end')] = b'\xC9\xA6', 1, b'\x60\xEF'
            m[MAP:MAP + 56], m[ATTRS:ATTRS + 420], sp = bytes(56), bytes(420), 0xEEC0                 # not-address: 14 x 4, 14 x 30, a free stack
            m[sp:sp + 2] = b'\x00\x50'
            R = [0] * 29
            R[8], R[12], R[15] = 0xE6, sp, 0
            got = []
            for fill in (0, 0xFF):
                m[BUFFER:0x10000] = bytes([fill]) * 3360       # not-address: the window's bytes
                b, _r = quick(m, R, ENTRY, 0x5000)             # not-address: the made-up return address
                got.append({(8 * c + k - 32, y - 8) for y in range(112) for c in range(30) for v in [b[BUFFER + 30 * y + c]] if v != fill
                            for k in range(8) if (v ^ fill) >> 7 - k & 1})
                attrs = b[ATTRS:ATTRS + 420]                   # not-address: 30 x 14 cells
            ink = {(x, y): attrs[30 * ((y + 8) // 8) + (x + 32) // 8] for x, y in got[0]}
            self.shapes[key] = ink, got[1] | got[0]
        return self.shapes[key]

    def figure(self, R, mem):
        ix = R[8] << 8 | R[9]
        f, x, y, fl = mem[ix:ix + 4]
        ink, mask = self.shape(mem, f, fl)
        self.figs.append((f, 4 * x - 120, y - 52, fl, ink, mask))                    # not-address: the plotter's place on the screen
        self.c['frame %d' % f] += 1
        if fl & 2:
            self.c['hits'] += 1

    def shown(self, mem):
        nx, c = self.nx, self.c
        down = 8 if nx.lib[HOOK_PAGE][self.patch.syms['V_SHK']] else 0
        layer = nx.layer()
        x0, y0, x1, y1 = WINDOW
        c['shaken copies'] += bool(down)
        c['most figures'] = max(c['most figures'], len(self.figs))
        c['most sprites'] = max(c['most sprites'], sum(1 for a in nx.attrs if a[3] & 0x80))
        inks, over, want, have = set(), set(), set(), set()
        drawn = self.patch.files is not None
        for f, x, y, fl, ink, mask in reversed(self.figs):
            dots = {(x + a, y + b + down): v for (a, b), v in ink.items() if x0 <= x + a < x1 and y0 <= y + b + down < y1}
            free = [p for p in dots if p not in over]
            miss = [p for p in free if p not in layer]
            bad = [] if drawn else [p for p in free if p in layer and layer[p] != Art.ink(dots[p])[1 if fl & 2 else 0]]
            c['dots compared'] += len(free)
            c['dots without a sprite'] += len(miss)
            if dots:
                c['figures shown'] += 1
                want.add((f, x, y))
                if len(miss) < len(free) or not free:
                    have.add((f, x, y))
                if len(miss) * (4 if drawn else 1) > (len(dots) if drawn else 0):
                    self.fail('figure %d has no sprite where the game draws it' % f, (len(miss), len(free), fl, x, y))
                if not drawn:
                    self.own.add(self.frame, 'figure %d' % f, [p for p in dots if p in layer and layer[p] == Art.ink(dots[p])[1 if fl & 2 else 0]],
                                 list(dots), covered=over)
                    if bad:
                        self.fail('figure %d in another colour' % f, (len(bad), [(p, layer[p], dots[p]) for p in bad[:2]]))
            inks.update(dots)
            over |= {(x + a, y + b + down) for a, b in mask} | {(x + a + i, y + b + down + j) for a, b in ink for i, j in ((0, 1), (1, 0), (0, -1), (-1, 0))}
        if not drawn:
            extra = [p for p, v in layer.items() if v not in (OUTLINE, INSIDE) and p not in inks]
            if extra:
                self.fail('sprite dots the game does not draw', (len(extra), extra[:3], [g[:4] for g in self.figs]))
        self.foreground(mem, drawn)
        self.seen.add(self.frame, want, have)
        c['sprite layers compared'] += 1
        self.figs = []

    def foreground(self, mem, drawn=False):
        """drawn: redrawn scenery from files, so only the cells off the map are compared (no priority there)"""
        """Layer 2: the game's foreground cells over the sprites, whole, bushes by their ink; nothing else has priority"""
        now = bytes(mem[MAP:MAP + 56])
        if mem[MODE] == 34 or (now, mem[MODE]) == getattr(self, 'map_seen', None):   # not-address: the dragon's screen
            return
        self.map_seen = (now, mem[MODE])
        self.c['foregrounds compared'] += 1
        wrong = 0
        for r in range(14):
            for col in range(30):
                y = 16 + 8 * r
                page = self.nx.lib[L2_PAGE + y // 32]
                on = now[4 * r + col // 8] >> 7 - (col & 7) & 1
                a = mem[CLEAN + 30 * r + col]
                for k in range(8):
                    row = page[256 * ((y + k) % 32) + 8 * col + 8:][:8]
                    bits = mem[BUFFER + 30 * (8 * r + k) + col]
                    for i in range(8):
                        v = row[i]
                        if drawn and on:
                            continue
                        if not on:
                            wrong += 16 <= v < 32              # not-address: the entries with priority
                        elif bits >> 7 - i & 1:
                            wrong += v != 16 + (a & 7) + (8 if a & 64 else 0)        # not-address: palette entries
                        elif a & 0x47 != 0x44:                 # not-address: not a bush
                            wrong += v != 16 + (a >> 3 & 7) + (8 if a & 64 else 0)   # not-address: palette entries
        if wrong:
            self.fail('foreground dots wrong on Layer 2', (mem[MODE], wrong))

    # ---- the plotter with its map patched
    def plotter(self, R, mem):
        """The game's plotter, original and with the all-ones map: the same registers, no dot drawn, memory the same but what it saves"""
        back, two = word(mem, R[12]), bytearray(self.build_rom + mem[RAM:])
        for a, _o, new in self.patch.sites:
            if a == S('local.plot.map_operand.main'):
                two[a:a + 2] = new
        (m1, r1), (m2, r2) = quick(self.rom + mem[RAM:], R, ENTRY, back), quick(two, R, ENTRY, back)
        self.c['plots compared'] += 1
        keep = [i for i in CMP if i != R_REG and i not in DEAD['plotter']]
        if [r1[i] for i in keep] != [r2[i] for i in keep]:
            self.fail('the plotter leaves other registers', ([(i, r1[i], r2[i]) for i in keep if r1[i] != r2[i]],))
        if bytes(m2[ATTRS:0x10000]) != bytes(mem[ATTRS:0x10000]):
            self.fail('the plotter still draws')
        d = [a for a in range(RAM, ATTRS) if m1[a] != m2[a] and not (S('local.plot.map_operand.main') <= a < S('local.plot.map_operand_end') or R[12] - 80 <= a < R[12]
             or any(lo <= a < hi for lo, hi in ALLOWED))]
        if d:
            self.fail('the plotter leaves other memory', (len(d), ['%04X' % a for a in d[:4]]))

    def on_pc(self, pc, sim):
        m = sim.memory
        mem = self.rom + (bytes(m[RAM:]) if isinstance(m, bytearray) else bytes(m.memory[1]) + bytes(m.memory[2]) + bytes(m.memory[3]))
        R = list(sim.registers)
        self.step(pc, R, mem)
        if pc == ENTRY and self.c['figure'] % 40 == 1:         # not-address: one call in forty
            self.plotter(R, mem)

    def result(self):
        for k, v in self.nx.c.items():
            if k.endswith('!') and k != 'upload into a shown pattern!':
                self.c[k] += v
        self.c['uploads over a shown pattern'] = self.nx.c['upload into a shown pattern!']
        return self.c, dict(self.ex)


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    from . import rzx as RZ
    chk = Checker(patch, collect)

    def frame_end(sim):
        chk.frame += 1
        if progress and not chk.frame % 2000:                  # not-address: frames between progress lines
            progress(chk.frame, chk.c)
    n, err = RZ.trace(rzx_path, tuple(PLACES), chk.on_pc, stop=stop, on_frame_end=frame_end)
    chk.frame = n
    if err:
        chk.fail('replay stopped', (err,))
    verify.last = chk
    c, ex = chk.result()
    c['frames'] = n
    return (c, ex, chk.states) if collect else (c, ex)


# ---- unit cases: an interrupt inside every hook of the main code, the wait of the frame limiter, planted faults --------------------

def replay(patch, states, inject=None):
    chk = Checker(patch)
    for pc, R, mem, hook, figs in states:
        if inject is not None and (pc == COPY or not R[26] or pc in (S('local.wait.delay'), S('local.screen.code.main'), S('local.game.start.main'))):
            continue
        page = bytearray(hook)                                 # the state's variables with this patch's code and tables
        for lo, hi in ((0x100, 0xF00), (0x1200, 0x1900), (0x1A00, 0x1D00)):          # not-address: code; sizes; hit pictures
            page[lo:hi] = patch.pages[HOOK_PAGE][lo:hi]
        chk.nx.lib[HOOK_PAGE][:] = page
        chk.figs, chk.map_seen = list(figs), None
        chk.step(pc, R, mem, inject)
        chk.c['unit cases'] += 1
    return chk


def limiter(patch, states):
    """e_lim waits until the interrupts since the last render are four, or three for a render whose figures' heights
    add up to under FASTH (s_lim), and never waits with interrupts off"""
    chk, y = Checker(patch), patch.syms
    c = chk.c
    for pc, R, mem, hook, _figs in states:
        if pc != S('local.render.ready.main'):
            continue
        page = chk.nx.lib[HOOK_PAGE]
        page[:] = hook
        low = next(n for n in range(212) if 1 <= mem[TABLE + 4 * n + 1] < 12)              # not-address: frame numbers
        tall = next(n for n in range(212) if 24 <= mem[TABLE + 4 * n + 1] <= 64)           # not-address: frame numbers
        cases = [([], 3), ([low] * 3, 3), ([tall] * 4, 4), ([tall] * 8, 4)]
        for figs, want, iff in [(f, w, i) for f, w in cases for i in (1, 0)]:
            page[y['V_N']] = len(figs)
            for i, n in enumerate(figs):
                page[y['FIGS'] + 4 * i] = n
            page[y['V_LAST']] = page[y['V_FRM']]
            r2 = list(R)
            r2[26] = iff
            sim, m, r = chk.sim, chk.sim.memory, chk.sim.registers
            m[RAM:], r[:] = mem[RAM:], r2
            for a, _o, new in patch.sites:
                m[a:a + len(new)] = new
            r[24], count, ints = pc, 0, 0
            while r[24] != 0x89FD and count < 20000:           # not-address: instruction budget
                sim.opcodes[m[r[24]]]()
                count += 1
                if iff and not count % 400 and chk.nx.slots[0] == HOOK_PAGE:         # not-address: instructions between two interrupts
                    m[y['V_FRM']] = m[y['V_FRM']] + 1 & 255
                    ints += 1
            chk.nx.flush()
            c['limiter cases'] += 1
            if r[24] != 0x89FD or iff and ints != want or not iff and count > 40:          # not-address: a wait, a straight way
                chk.fail('the frame limiter', (len(figs), want, iff, ints, count))
        break
    return c


def unit_tests(patch, states, neg=None, enough=None):
    c, ex = collections.Counter(), {}
    states = made_up(states)
    for inject in (None, 1, 2, 3, 5, 8, 13, 21, 34, 55):       # not-address: instructions before the interrupt
        chk = replay(patch, states, inject)
        d, e = chk.result()
        for k, v in d.items():
            if k.endswith('!') or k == 'unit cases':
                c[k] += v
        c['interrupts inside a hook'] += d['unit cases'] if inject else 0
        ex.update({k: (inject, v) for k, v in e.items()})
        if enough and sum(v for k, v in c.items() if k.endswith('!')) >= enough:
            break
    if not enough:
        c.update({k: v for k, v in limiter(patch, states).items()})
    unit_tests.ex = ex
    return c


def made_up(states):
    """The pause, its item, the code screen, the fade and a letter from states of play, the dragon's record over the pause window's list"""
    out = list(states)
    for pc, R, mem, hook, figs in [s for s in states if s[0] == S('local.render.ready.main')][:1]:
        for at in (S('local.pause.begin'), S('local.pause.item.main'), S('local.screen.code.main'), S('local.screen.fade.main'), S('local.text.glyph.main'), SCREEN, S('local.screen.clear.main')):
            m = bytearray(mem)
            m[0xE8B2:0xE8CA] = bytes(range(1, 25))             # not-address: 24 bytes of the record
            out.append((at, list(R), bytes(m), hook, []))
    return out


def negatives(make):
    """[(what is planted, the patch)]; make(**options) gives an applied patch"""
    y, moved = make().syms, make()
    shift = 16 if moved.files else 1        # redrawn pictures have no dot-exact place to check: only a sprite beside its figure
    page = bytearray(moved.pages[HOOK_PAGE])
    for f in range(220):                                       # not-address: frames of the table
        page[0x1204 + 8 * f] = page[0x1204 + 8 * f] + shift & 255  # not-address: the box's x in the table
    moved.pages[HOOK_PAGE] = bytes(page)
    return [
        ('the figure hook loses the flags', make(poke={('x_fig', 4): b'\xB7\0\0\0'})),
        ('the plotter still draws', make(leave=(S('local.plot.map_operand.main'),))),
        ('the copy takes the figures\' colours', make(leave=(S('local.copy.attr_source'),))),
        ('sprites one dot to the right' if shift == 1 else 'sprites %d dots to the right' % shift, moved),
        ('a figure is not noted', make(leave=(ENTRY,))),
        ('a new screen keeps the old foreground', make(leave=(SCREEN,))),
        ('the pause window\'s list is not put back', make(poke={('s_swx', 0): b'\xF5\xF1\xC3' + y['x_mprt'].to_bytes(2, 'little')})),
    ]
