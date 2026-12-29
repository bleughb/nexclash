"""Dan Dare II: the verify of the sprite build (engine nexclash/dan_dare_ii_mekon_s_revenge.py).

At every patched place the original and the patched code run from the same state: registers (R too), memory, and the sprite
layer against a model made from the game's own records, picture bytes and cell map (never from the build's picture maker's
page). At every frame end no dot of a figure may stand outside its sprite. The states come from a recording, from a free run
with keys (the Mekon as player, the end of a game) or are made up (unit cases, planted faults)."""
import collections
import hashlib
import json
import os
import random

from . import dan_dare_ii_mekon_s_revenge as dd
from . import figoutline, hooklib, hwaddr, lookcheck, runchecks, spritecheck, visiblecheck

RAM, PAGE = hwaddr.BANK_SIZE, dd.PAGE
CMP = hooklib.CMP_R
FRAME_T = 69888                         # not-address: T of a 48K frame
SC_W, SC_H = 256, 192
S = dd.S
CELLS_AT = 0x5E00                       # not-address: the game's cell map
RECS = (0x6100, 0x6120, 0x6140)         # not-address: the three figure records
STOPS = {dd.SHOW: dd.SHOW + 3, dd.OFF: dd.OFF + 3, dd.CLEAR: dd.CLEAR + 3, dd.ROOM: dd.ROOM + 3, dd.SLIDE: dd.SLIDE + 3,
         dd.WHITE_: S('local.white.main'), dd.FLASH: S('local.flash.main'), dd.SHOTS: dd.SHOTS + 3}
PCS = frozenset(STOPS)
ISR_JUMP, ISR = S('local.isr.jump'), S('local.isr.main')
VECTOR = 0xFDFD                         # not-address: where the IM 2 vector points
STACK_MAX = 64                          # not-address: bytes of stack below the game's a hook may leave behind
KINDS = tuple(dd.KINDS)


def quick_run(mem, R, start, stop):
    from skoolkit import CSimulator
    s = CSimulator(bytearray(mem))
    for i in range(len(R)):
        s.registers[i] = R[i]
    s.run(start, stop)
    return s.memory, list(s.registers)


def scr_addr(x, y):
    return 0x4000 | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | x      # not-address: the screen


def picture_number(a):
    d = a - dd.PICTURES
    return d // dd.PICLEN if 0 <= d < dd.PICS * dd.PICLEN and not d % dd.PICLEN else None


class Figure:
    """A slot as the original's draw leaves it: from the call's own values and the cell map."""

    def __init__(self, mem, n, x, y, cells):
        self.n, self.x, self.y, self.shot = n, x, y, set()          # shot: {(picture line, byte column)}
        self.bar = set()
        for py in range(24):
            c = mem[(cells + 32 * ((y & 7) + py >> 3)) & 0xFFFF]
            self.bar.update((py, k) for k in range(4) if c >> k & 1)
        get = lambda a: mem[a]
        self.lit = dd.lit(get, n)
        self.box = dd.look(self.lit)

    def ink(self):
        """The screen dots the original's draw sets"""
        return {(8 * self.x + px, self.y + py) for px, py in self.lit
                if (py, px >> 3) not in self.bar and 8 * self.x + px < SC_W and self.y + py < SC_H}

    def sprite(self, outline=True):
        """{(screen x, y): entry} the sprites must show"""
        cut = self.bar | self.shot
        out = {}
        for (bx, by), v in self.box.items():
            if v == dd.OUTLINE and not outline:
                continue
            py = min(23, max(0, by - dd.TOP))
            col = (bx - dd.LEFT) >> 3
            col = 0 if bx == dd.LEFT - 1 else 3 if bx == dd.LEFT + 32 else col
            if (py, col) in cut:
                continue
            x, y = 8 * self.x + bx - dd.LEFT, self.y + by - dd.TOP
            if 0 <= x < SC_W and 0 <= y < SC_H:
                out[x, y] = v
        return out


def slivers(page):
    """The hooks' own instructions where an interrupt leaves R one off (games notes): after the vector is pointed at
    hlib_r_isr and before R is read, and after R is set and before the vector is given back"""
    write = b'\x22' + ISR_JUMP.to_bytes(2, 'little')      # LD (vector),HL
    out, a = set(), page.find(write)
    while a >= 0:
        r = page.rfind(b'\xed\x4f', max(0, a - 16), a)     # not-address: LD R,A a few bytes before: the way out
        if r >= 0:
            out.update(range(r + 2, a + 1))
        else:
            out.update(range(a + 3, page.find(b'\xed\x5f', a) + 1))     # not-address: LD A,R
        a = page.find(write, a + 1)
    return out


def shot_writes(mem, R):
    """[(x byte, y)] the shot lines write from this state"""
    after = quick_run(mem, R, dd.SHOTS, dd.SHOTS + 3)[0]
    return [(x, y) for y in range(SC_H) for x in range(32) if after[scr_addr(x, y)] != mem[scr_addr(x, y)]]


class Next(hooklib.NextModel):
    """hooklib's Next with slots 0 and 1 and the sprites' palette."""

    def __init__(self, sim, patch, rom, **k):
        self.lib, self.rom = patch.pages, rom
        self.hook = bytearray(patch.pages[dd.HOOK_PAGE])
        self.slots, self.colour, self.at = {0: 0xFF, 1: 0xFF}, [0] * 256, 0
        hooklib.NextModel.__init__(self, sim, **k)

    def slot_to(self, s, v):
        old, at, mem = self.slots[s], s * PAGE, self.sim.memory
        if old == v:
            return
        if old == dd.HOOK_PAGE:
            self.hook[:] = bytes(mem[at:at + PAGE])
        elif bytes(mem[at:at + PAGE]) != (self.rom[at:at + PAGE] if old == 0xFF else self.lib[old]):
            self.c['a page of the pictures or the ROM was written!'] += 1
        mem[at:at + PAGE] = self.rom[at:at + PAGE] if v == 0xFF else self.hook if v == dd.HOOK_PAGE else self.lib[v]
        self.slots[s] = v

    def nextreg(self, reg, v):
        hooklib.NextModel.nextreg(self, reg, v)
        if reg in (0x50, 0x51):                 # not-address: slots 0 and 1
            self.slot_to(reg - 0x50, v)         # not-address: NextReg number
        elif reg == 0x40:                       # not-address: NextReg number
            self.at = v
        elif reg == 0x41:                       # not-address: NextReg number
            if self.nr.get(0x43, 0) & 0x70 == 0x20:         # not-address: the sprites' first palette
                self.colour[self.at] = v
            self.at = self.at + 1 & 255

    def layer(self, slot):
        """{(screen x, y): (entry, colour)} of a slot's six sprites"""
        out = {}
        for a in reversed(self.attrs[6 * slot:6 * slot + 6]):
            if not a[3] & 0x80:
                continue
            if a[3] & 0x40 == 0 or a[4] & 0xBF != 0x80 or a[2] & 0x0E:
                raise ValueError('a sprite of another kind: %s' % a)
            x, y = a[0] + 256 * (a[2] & 1) - 32, a[1] - 32
            place, first = (a[3] & 0x3F) * 2 + (a[4] >> 6 & 1), a[2] & 0xF0
            data = bytes(self.pattern[128 * place:128 * place + 128])          # not-address: a 4-bit pattern
            for i, b in enumerate(data):
                r, c = divmod(i, 8)
                for k, v in enumerate((b >> 4, b & 15)):
                    px, py = x + 2 * c + k, y + r
                    if v and 0 <= px < SC_W and 0 <= py < SC_H:
                        out[px, py] = v, self.colour[first + v]
        return out


class Checker:
    def __init__(self, patch, collect=0, speed=0, outline=True):
        from .build import rom48
        from .sk import _rw_simulator
        if patch.art is None:
            raise ValueError('the patch has no pictures yet: apply() it to the snapshot first')
        rom = bytes(rom48())
        self.patch, self.rom_p, self.speed, self.outline = patch, rom[:PAGE] + patch.page, speed, outline
        self.sim = _rw_simulator()(bytearray(0x10000), {}, config={'int_active': 0})       # not-address: 64K
        self.sim.memory[:RAM] = self.rom_p
        self.nx = Next(self.sim, patch, self.rom_p, speed=speed)
        self.c, self.ex = collections.Counter(), collections.defaultdict(list)
        self.states, self.kept, self.collect, self.frame = [], collections.Counter(), collect, 0
        self.seen, self.own = spritecheck.Passes(), lookcheck.Own()
        self.fig, self.on_show, self.white, self.under, self.inject, self.hit, self.at = {}, {}, False, {}, None, False, (0, 0)
        self.colours = dd.palettes()
        self.sliver = slivers(patch.pages[dd.HOOK_PAGE])
        self.start()

    def start(self):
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

    def patched(self, pc, R, mem, stop):
        sim, nx = self.sim, self.nx
        m, r, ops = sim.memory, sim.registers, sim.opcodes
        m[RAM:] = mem[RAM:]
        for a, _old, new in self.patch.sites:
            m[a:a + len(new)] = new
        r[:] = R
        nx.t_last = R[25]
        r[24], low, n, self.hit, self.inside = pc, R[12], 0, False, 0
        while n < 300000:                       # not-address: instruction budget
            p = r[24]
            if p == stop and nx.slots[0] == 0xFF:
                self.depth = R[12] - low
                return None
            if n == self.inject:                # an interrupt inside the hook, taken as the machine takes it: by the vector
                r[12] = r[12] - 2 & 0xFFFF      # not-address: 16 bits
                m[r[12]], m[r[12] + 1 & 0xFFFF] = p & 255, p >> 8
                r[24], r[15] = VECTOR, r[15] & 0x80 | r[15] + 1 & 0x7F
                self.hit, n = True, n + 1
                self.at = (p, nx.slots[0])
                self.c['interrupts inside a hook'] += nx.slots[0] == dd.HOOK_PAGE
                continue
            ops[m[p]]()
            n += 1
            if nx.slots[0] == 0xFF:
                low = min(low, r[12])
        return 'the patched code did not come back'

    def step(self, pc, R, mem, speed=None):
        nx, c = self.nx, self.c
        name = dd.NAMES[pc]
        c[name] += 1
        if self.kept[pc] < self.collect and (pc != dd.SHOTS or shot_writes(mem, R)):
            self.kept[pc] += 1
            self.states.append((pc, list(R), bytes(mem)))
        if speed is not None:
            nx.set_speed(speed)
        was = nx.nr[7] & 3
        stop = STOPS[pc]
        nx.real, nx.t_last = nx.now(), R[25]
        t0 = nx.real
        err = self.patched(pc, R, mem, stop)
        if not self.hit:
            mo, ro = quick_run(mem, R, pc, stop)
        else:                                   # the original takes the same interrupt at the site
            mi, ri = bytearray(mem), list(R)
            ri[12], ri[15] = ri[12] - 2 & 0xFFFF, ri[15] & 0x80 | ri[15] + 1 & 0x7F
            mi[ri[12]], mi[ri[12] + 1 & 0xFFFF] = pc & 255, pc >> 8
            mi, ri = quick_run(mi, ri, VECTOR, pc)
            mo, ro = quick_run(mi, ri, pc, stop)
        if err:
            return self.fail(err, (name,))
        m, r = self.sim.memory, list(self.sim.registers)
        spent = nx.now() - t0
        c['T original'] += ro[25] - R[25]
        c['T build'] += round(spent)
        c['T most ' + name] = max(c['T most ' + name], round(spent - (ro[25] - R[25])))
        if nx.nr[7] & 3 != was:
            self.fail('speed not given back', (name, nx.nr[7]))
        if nx.slots != {0: 0xFF, 1: 0xFF}:
            self.fail('ROM not back', (name,))
        c['stack, most bytes'] = max(c['stack, most bytes'], self.depth)
        d = [(i, ro[i], r[i]) for i in CMP if ro[i] != r[i]]
        if self.hit and self.at[1] == dd.HOOK_PAGE and self.at[0] in self.sliver:
            c['interrupts in the hand-over, R one off'] += any(i == 15 for i, _x, _y in d)
            d = [(i, x, y) for i, x, y in d if not (i == 15 and (x - y) & 127 in (1, 127))]
        if d:
            self.fail('registers differ', (name, d))
            for i, x, y in d:
                if i == 15:
                    c['R %s %d' % (name, (x - y) & 127)] += 1
        for a, _old, new in self.patch.sites:
            m[a:a + len(new)] = mem[a:a + len(new)]
        a, b = bytearray(mo[RAM:]), bytearray(m[RAM:])
        sp = R[12] or 0x10000
        lo, hi = max(0, sp - STACK_MAX - RAM), sp - RAM
        a[lo:hi] = b[lo:hi]
        if a != b:
            where = [i for i in range(len(a)) if a[i] != b[i]]
            self.fail('memory differs', (name, len(where), ['%04X %02X %02X' % (i + RAM, a[i], b[i]) for i in where[:6]]))
        self.model(pc, R, mem, mo)
        for k, v in list(nx.c.items()):
            if v and k != 'pattern bytes':
                self.fail(k.rstrip('!'), (name, v))
        c['pattern bytes'] += nx.c['pattern bytes']
        nx.c.clear()

    def model(self, pc, R, mem, mo):
        c, slot = self.c, None
        if pc == dd.SHOW:
            slot = R[7] >> 5
            pic = picture_number(R[4] << 8 | R[5])
            if pic is None:
                c['draws of an unknown picture'] += 1
                self.fig.pop(slot, None)
            else:
                self.fig[slot] = Figure(mem, pic, R[2], R[3], R[8] << 8 | R[9])
                c['figures'] += 1
                c['figures: ' + KINDS[dd.KIND_OF[pic]]] += 1
                c['picture %02d' % pic] += 1
                c['figures cut'] += bool(self.fig[slot].bar)
        elif pc == dd.OFF:
            slot = R[7] >> 5
            self.fig.pop(slot, None)
        elif pc in (dd.CLEAR, dd.ROOM, dd.SLIDE):
            self.fig, self.white = {}, False
        elif pc == dd.WHITE_:
            self.white = True
        elif pc == dd.FLASH:
            self.white = False
        elif pc == dd.SHOTS:
            for s, f in self.fig.items():
                for py in range(24):
                    y = f.y + py
                    for k in range(4):
                        if y < SC_H and mo[scr_addr(f.x, y) + k] != mem[scr_addr(f.x, y) + k]:
                            c['bytes a shot writes in a figure\'s box'] += (py, k) not in f.shot
                            f.shot.add((py, k))
        self.look(pc, slot, mo)

    def look(self, pc, slot, mo):
        nx = self.nx
        check = [slot] if pc in (dd.SHOW, dd.OFF) else [0, 1, 2]
        for s in check:
            f = None if self.white else self.fig.get(s)
            have = nx.layer(s)
            want = {} if f is None else {p: (v, self.colours[16 * dd.KIND_OF[f.n] + v]) for p, v in f.sprite(self.outline).items()}
            self.c['sprite dots compared'] += len(want)
            if have != want:
                bad = sorted(set(have.items()) ^ set(want.items()))
                self.fail('sprite differs', (dd.NAMES[pc], s, None if f is None else (f.n, f.x, f.y), len(have), len(want), bad[:3]))
            self.on_show[s] = set(have)
        self.c['most sprites'] = max(self.c['most sprites'], sum(1 for a in nx.attrs if a[3] & 0x80))
        # the figures' dots outside their sprites, by screen byte: looked at every frame end
        self.under = {}
        everywhere = set().union(*self.on_show.values()) if self.on_show else set()
        for s, f in self.fig.items():
            if self.white:
                continue
            for x, y in f.ink() - everywhere:
                if (y - f.y, (x >> 3) - f.x) not in f.shot:
                    a = scr_addr(x >> 3, y)
                    self.under[a] = self.under.get(a, 0) | 0x80 >> (x & 7)
        if pc == dd.SHOW and slot in self.fig:
            f = self.fig[slot]
            have = nx.layer(slot)
            self.seen.add(self.frame, ['slot %d' % slot], ['slot %d' % slot] if have or not f.sprite() else [])
            if self.c['figures'] % 16 == 1 and not self.white:
                body = {p for p, (v, _col) in have.items() if v == dd.BODY}
                self.own.add(self.frame, KINDS[dd.KIND_OF[f.n]], body, f.ink())

    def frame_end(self, mem):
        self.frame += 1
        if not self.frame % 4 or self.under:            # not-address: frames between looks
            for a, mask in self.under.items():
                if mem[a] & mask:
                    self.fail('a dot of a figure stands outside its sprite', ('%04X' % a, mem[a] & mask))
                    break
        self.c['frames with a dot of a figure to cover'] += bool(self.fig)

    def result(self):
        self.c['frames'] = self.frame
        return self.c, dict(self.ex)


def verify(patch, rzx_path, stop=None, collect=0, progress=None, every=1):
    """Replay the original -> (Counter, examples[, states]); failures end in '!'."""
    from . import rzx as RZ
    chk = Checker(patch, collect, outline=patch.outline)

    def on_pc(pc, sim):
        chk.step(pc, list(sim.registers), bytes(sim.memory[0:0x10000]))       # not-address: 64K

    def frame_end(sim):
        chk.frame_end(sim.memory)
        if progress and not chk.frame % 2000:       # not-address: frames between progress lines
            progress(chk.frame, chk.c)
    n, err = RZ.trace(rzx_path, PCS, on_pc, stop=stop, on_frame_end=frame_end)
    chk.frame = n
    if err:
        chk.fail('replay stopped', (err,))
    verify.last = chk
    c, ex = chk.result()
    return (c, ex, chk.states) if collect else (c, ex)


# ---- unit cases and broken builds ----------------------------------------------------------------------------------------

UNIT_EX = {}


def unit_tests(patch, states=(), enough=None):
    """Every picture at every edge with cells barred, each through the draw's own call; the other patched places; interrupts
    inside the hooks"""
    from .build import rom48
    chk = Checker(patch, outline=patch.outline)
    mem = bytearray(rom48()) + bytearray(patch.ram)
    rnd = random.Random(29)
    R = [0x55] * 16 + [0x55] * 8 + [0, 0, 1, 2, 0]                  # not-address: registers that would show a change
    R = (R + [0] * 29)[:29]
    R[12], R[13], R[14], R[15], R[24], R[25], R[26], R[27] = 0xFFF0, 0, 0xFE, 0x23, 0, 0, 1, 2   # not-address: a stack, I, R
    cells = CELLS_AT + 200                                          # not-address: a place in the cell map
    xs, ys = (0, 1, 14, 28, 29), (0, 1, 7, 8, 100, 167)

    def full():
        return enough and sum(v for k, v in chk.c.items() if k.endswith('!')) >= enough

    def draw(slot, pic, x, y, bars=(0, 0, 0, 0), shot=False):
        for k, v in enumerate(bars):
            mem[cells + 32 * k] = v
        rec = RECS[slot] + 5
        a = dd.PICTURES + dd.PICLEN * pic
        reg = list(R)
        reg[2], reg[3], reg[4], reg[5], reg[6], reg[7], reg[8], reg[9] = x, y, a >> 8, a & 255, rec >> 8, rec & 255, cells >> 8, cells & 255
        chk.frame += 1
        chk.step(dd.SHOW, reg, bytes(mem))

    def at(pc, **kw):
        reg = list(R)
        for k, v in kw.items():
            reg[{'l': 7, 'h': 6}[k]] = v
        chk.step(pc, reg, bytes(mem))

    for i, pic in enumerate(range(dd.PICS)):
        if full():
            break
        x, y = xs[i % len(xs)], ys[i % len(ys)]
        draw(i % 3, pic, x, y)
        draw(i % 3, pic, x, y, (1 << i % 4, 0, 15 * (i % 2), 5))
        draw(i % 3, (pic + 1) % dd.PICS, xs[(i + 2) % len(xs)], ys[(i + 3) % len(ys)], tuple(rnd.randrange(16) for _ in range(4)))
        chk.c['pictures'] += 1
        chk.c['unit cases'] += 3
    for x in xs:
        for y in ys:
            if full():
                break
            draw((x + y) % 3, 15, x, y, tuple(rnd.randrange(16) if (x + y) % 2 else 0 for _ in range(4)))
            chk.c['unit cases'] += 1
    # the other places, each with figures on show
    for pc in (dd.OFF, dd.CLEAR, dd.ROOM, dd.SLIDE, dd.WHITE_):
        for s in range(3):
            draw(s, 3 + s, 4 + 8 * s, 40)
        at(pc, h=RECS[1] >> 8, l=RECS[1] & 255)
        if pc == dd.WHITE_:
            draw(1, 20, 12, 40)
            at(dd.FLASH)
        chk.c['unit cases'] += 1
    # shot lines over a figure: the game's own routine writes the screen, a figure drawn where it will
    for pc, reg, m2 in states:
        if pc == dd.SHOTS and not full():
            at_x, at_y = shot_writes(m2, reg)[0]
            chk.step(dd.CLEAR, list(R), bytes(mem))
            saved, mem[0x4000:] = bytes(mem[0x4000:]), m2[0x4000:]        # not-address: the whole RAM
            for k in range(3):
                draw(k, 15 + k, min(28, max(0, at_x - k)), min(167, max(0, at_y - 8 - k)))
            mem[0x4000:] = saved                                          # not-address: RAM
            chk.step(pc, reg, bytes(m2))
            chk.c['unit cases'] += 1
    # an interrupt at every place inside each hook
    states_by = {pc: (reg, m2) for pc, reg, m2 in states}
    for k in range(0, 420, 7 if enough is None else 60):
        chk.inject = k
        draw(k % 3, k % dd.PICS, k % 29, k % 160, (0, k % 16, 0, 0))
        for pc in (dd.OFF, dd.CLEAR, dd.ROOM, dd.SLIDE, dd.WHITE_, dd.FLASH):
            at(pc, h=RECS[1] >> 8, l=RECS[1] & 255)
        if dd.SHOTS in states_by:
            chk.step(dd.SHOTS, states_by[dd.SHOTS][0], states_by[dd.SHOTS][1])
        chk.inject = None
        if full():
            break
    chk.c.update({'interrupts inside a hook': 0})
    UNIT_EX.clear()
    UNIT_EX.update(chk.ex)
    return chk.c


def negatives(y):
    """{name: poke}: one planted fault for every hook"""
    done, commit, hide = y['done'], y['commit'], y['hide_slot'] if 'hide_slot' in y else 0
    w = lambda a: a.to_bytes(2, 'little')
    nop = b'\0\0\0'
    return {'sprite one line off': {('p_y', 1): b'\x20'},
            'sprite one pass late': {'p_commit': b'\xcd' + w(done), 'p_late': b'\xc3' + w(commit)},
            'picture of the pattern before': {'p_pic': nop},
            'cells in front not cut': {'neg_cut': b'\x18'},
            'empty record keeps its sprite': {'p_off': b'\xc9'},
            'clear keeps the sprites': {'p_clear': nop},
            'room redraw keeps the sprites': {'p_room': nop},
            'slide keeps the sprites': {'p_slide': nop},
            'white-out keeps the sprites': {'p_white': nop},
            'flashing without the sprites': {'p_flash': nop},
            'shot lines not cut': {'p_post': nop},
            'interrupt handler R not kept': {'hlib_r_isr': b'\xc3' + w(y['isr_game'])}}


def negative_patches(z80):
    from . import z80tonex as zt
    prof = dd.load_profile()
    for name, poke in negatives({k: int(v, 16) for k, v in prof['hooks']['syms'].items()}).items():
        p = dd.Patch(prof, poke=poke)
        p.apply(zt.load_snapshot(z80))
        yield name, p




def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : %s (the game\'s own dots stay; every figure a sprite over them, pictures made at start-up)' % dd.GAME)
    ok, patch = dd.build(z80, out, name, say)
    say('Pictures  : %d pictures, %d patterns, made at start-up' % (dd.PICS, 6 * dd.PICS))
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        json.dump({'default': name + '_sprites.nex', 'plain': name + '.nex', 'toggles': figoutline.toggle(name + '_nooutline.nex')}, f, indent=1)
    quick = getattr(a, 'quick', None)
    for i, r in enumerate(list(a.rzx or [])):
        c, ex, states = verify(patch, r, stop=quick, collect=2)
        chk = verify.last
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['draws'] or not c['figures']:
            fails['nothing checked'] = 1
        text = spritecheck.report(runchecks.RUN, chk.seen, declared='')
        if chk.seen.without or not chk.seen.figures:
            fails['figures without a sprite'] = chk.seen.without
        looks = lookcheck.own(runchecks.RUN, chk.own, source='data')
        if chk.own.wrong or not chk.own.figures:
            fails['a figure is not drawn as the original draws it'] = 1
        u = unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('!')})
        say('Unit      : %d cases, %d pictures at the edges, %d interrupts inside a hook -> %s' % (
            u['unit cases'], u['pictures'], u['interrupts inside a hook'],
            'PASS' if not any(k.endswith('!') for k in u) else 'FAIL %s' % dict((k, v) for k, v in u.items() if k.endswith('!'))))
        say('Verify    : %s  %d frames; %s; %d figures (%s), %d cut; %d sprite dots; most sprites %d; %s -> %s' % (
            os.path.basename(str(r)), c['frames'], ', '.join('%d %s' % (c[v], v) for v in dd.NAMES.values()), c['figures'],
            ', '.join('%s %d' % (k[9:], c[k]) for k in sorted(c) if k.startswith('figures: ')), c['figures cut'],
            c['sprite dots compared'], c['most sprites'], text, 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        say('            T added by the hooks (28 MHz, as 3.5 MHz T), most: %s; stack %d bytes' % (
            ', '.join('%s %d' % (v, c['T most ' + v]) for v in dd.NAMES.values() if c[v]), c['stack, most bytes']))
        say('            ' + looks)
        for k, v in list(ex.items()) + list(UNIT_EX.items()):
            say('            %s: %s' % (k, str(v)[:300]))
        if not i:
            outcomes = {}
            for n, p in negative_patches(z80):
                bad = sorted(k for k in unit_tests(p, states, enough=3) if k.endswith('!'))
                outcomes[n] = bool(bad)
                say('Negative  : %s -> %s' % (n, 'caught (%s)' % bad[0][:-1] if bad else 'MISSED'))
            runchecks.negatives(runchecks.RUN, outcomes)
            say('Negative  : %d of %d caught' % (sum(outcomes.values()), len(outcomes)))
            ok = ok and all(outcomes.values())
            n = sum(c[v] for v in dd.NAMES.values()) * 768          # not-address: colour cells
            ok = visiblecheck.report(runchecks.RUN, 'colour bytes at every patched place: the build writes none', n, 0, 0,
                                     original_zero_reason='the figure routine writes no colour byte: the game paints no cells for a figure'
                                     ).get('status') != 'fail' and ok
        ok = ok and not fails
    if not a.rzx:
        say('Verify    : no recording: build only')
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
