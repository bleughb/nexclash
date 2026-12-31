"""Power Drift: the verify of nexclash/power_drift.py. Every pass of a race runs twice from the same recorded state: the original's code and the
build's, both to the end of the pass. Then all memory and the registers are alike but for the vehicles' dots; and what the build shows after
its copy (its own screen, the sprites its Copper list puts up) is the original's screen, dot for dot: a set dot of a vehicle is a dark
entry, a clear one a light entry. Which vehicle should stand where, and what lies over it, is read from the registers the ORIGINAL's drawers
are given, never from the build's lists or masks."""
import collections

from skoolkit import CCMIOSimulator

from .dma import READ_MIN_28
from . import designsim as DS, hooklib, lookcheck, power_drift as G, spritecheck

S, PAGE, BANK, PAT = G.S, G.PAGE, G.BANK, G.PAT
L = lambda n: S('local.' + n)       # noqa: E731
FAST = 8.0                      # 28 MHz over 3.5
FRAME = 70908                   # not-address: T of a frame, 128K
LINES = 128                     # not-address: lines of the view
VIEW_TOP = 64                   # not-address: its first screen line
STACK = 64                      # not-address: bytes below the stack pointer
WORK, END, SHOWN, OPENING = L('pass.work'), L('pass.end') + 3, L('view.shown'), L('stage.opening')
PLAIN = {L('draw.' + n): int(n[1]) for n in G.DRAWERS if n[0] == 'w'}
PLAIN[L('draw.clip')] = 0
TURNED = {L('draw.' + n): int(n[1]) for n in G.DRAWERS if n[0] == 'm'}
EVENTS = {L('car.rival'), L('car.own'), L('rival.back'), L('over.road'), L('over.gear'), L('over.beam'), L('over.text')} | set(PLAIN) | set(TURNED)
KIND_AT = {L('rival.back'): 'rival', L('own.head'): 'own', L('own.smoke'): 'head', L('own.back'): 'smoke'}
CMP = G.CMP
UNIT_EX = {}


def _np():
    import numpy
    return numpy


def view_dots(b):
    """The 4096 bytes of the view -> 128 x 256 bool"""
    np = _np()
    a = np.frombuffer(bytes(b), np.uint8).reshape(16, 256).T.reshape(8, 32, 16).transpose(0, 2, 1).reshape(LINES, 32)       # not-address: its shape
    return np.unpackbits(a, axis=1).astype(bool)


_ROWS = [(y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 for y in range(VIEW_TOP, VIEW_TOP + LINES)]


def screen_dots(block):
    """The view's lines of the screen in bank 5"""
    np = _np()
    q = np.frombuffer(block, np.uint8, 6144, 5 * BANK)          # not-address: a screen's picture
    return np.unpackbits(np.stack([q[o:o + 32] for o in _ROWS]), axis=1).astype(bool)


class Machine(DS.M):
    """designsim's 128K with the ports answered from a list, the ULA's waits, and a hit() at some addresses"""

    def __init__(self, block, regs, out7ffd, ports=None):
        was, DS.CSimulator = DS.CSimulator, CCMIOSimulator
        try:
            DS.M.__init__(self, block, regs, out7ffd, True)
        finally:
            DS.CSimulator = was
        self.ports, self.next = ports or [], 0
        self.keys_idle()

    def read_port(self, registers, port):
        if self.next < len(self.ports):
            self.next += 1
            return self.ports[self.next - 1]
        return 0xFF

    def go(self, end, hits, budget=4000000):            # not-address: T: a pass is at most a tenth of it
        """Run to `end` (an address); hits: {address: f(machine)} before the instruction there"""
        done = [False]
        limit = int(self.R[DS.CLOCK]) + budget

        def hit(m, pc):
            while True:
                if pc == end and m.moved:
                    done[0] = True
                    return True
                m.moved = True
                f = hits.get(pc)
                if f:
                    f(m)
                was, pc = pc, m.reg('pc')
                if pc == was:                   # a hook moves the program on: the place it goes to may be one of ours too
                    return False
        self.moved = self.reg('pc') != end      # a pass begins where the last one ended
        stops = set(hits) | {end}
        try:
            while int(self.R[DS.CLOCK]) < limit:
                self.run(60000, stops, hit)             # not-address: instructions at a time
        except DS._Stop:
            pass
        return done[0]


NOT_TAKEN = {0x10, 0x20, 0x28, 0x30, 0x38}      # not-address: DJNZ and JR cc


class Memory(bytearray):
    """64K that counts its reads: at 28 MHz each costs one clock more on core 3.02 and on JNext, none on core 3.03"""
    reads = 0

    def __getitem__(self, a):
        if a.__class__ is int:
            self.reads += 1
        return bytearray.__getitem__(self, a)


class Next(hooklib.NextModel):
    """hooklib's Next with slots 0 to 2, the Copper, the sprites' palette and clip window"""

    def __init__(self, sim, patch, **k):
        self.lib = {n: bytearray(p) for n, p in patch.pages.items()}
        self.slots, self.held = {0: 255, 1: 255, 2: 10}, {}         # not-address: the ROM's pages and bank 5's
        self.colour, self.at, self.half, self.clip, self.clip_i = [0] * 256, 0, None, [0, 255, 0, 191], 0
        self.copper, self.cop_at, self.loads, self.runs = bytearray(2048), 0, 0, 0
        hooklib.NextModel.__init__(self, sim, **k)

    def slot_to(self, s, v):
        old, at, mem = self.slots[s], s * PAGE, self.sim.memory
        if old == v:
            return
        now = bytes(mem[at:at + PAGE])
        if old in (255, 10):                    # not-address: page numbers
            self.held[s] = now
        elif old in (G.PG_CODE, G.PG_CODE + 1):
            self.lib[old][:] = now
        elif now != self.lib[old]:
            self.c['a page of the pictures was written!'] += 1
        mem[at:at + PAGE] = self.held[s] if v in (255, 10) else self.lib[v]     # not-address: page numbers
        self.slots[s] = self.sim.mmu[s] = v

    def nextreg(self, reg, v):
        hooklib.NextModel.nextreg(self, reg, v)
        if reg in (0x50, 0x51, 0x52):           # not-address: slots 0 to 2
            self.slot_to(reg - 0x50, v)         # not-address: NextReg number
        elif reg == 0x40:                       # not-address: NextReg number
            self.at, self.half = v, None
        elif reg == 0x44:                       # not-address: NextReg number
            if self.half is None:
                self.half = v
            else:
                if self.nr.get(0x43, 0) & 0x70 == 0x20:         # not-address: the sprites' first palette
                    self.colour[self.at] = self.half << 1 | v & 1
                self.at, self.half = self.at + 1 & 255, None
        elif reg == 0x1C and v & 2:             # not-address: NextReg number
            self.clip_i = 0
        elif reg == 0x19:                       # not-address: NextReg number
            self.clip[self.clip_i] = v
            self.clip_i = self.clip_i + 1 & 3
        elif reg == 0x61:                       # not-address: NextReg number
            self.cop_at = self.cop_at & 0x700 | v
        elif reg == 0x62:                       # not-address: NextReg number
            self.cop_at = (v & 7) << 8 | self.cop_at & 255
            if v & 0xC0:
                self.run_copper()
        elif reg == 0x63:                       # not-address: NextReg number
            self.copper[self.cop_at] = v
            self.cop_at += 1
            if self.cop_at >= len(self.copper):
                self.c['the Copper list is too long!'] += 1
                self.cop_at = 0

    def run_copper(self):
        """The list, as it runs in the next frame: one WAIT above the view, moves to the sprites, the end"""
        q = self.copper
        if q[0] != 0x80 or not q[1] < VIEW_TOP - 16:            # not-address: WAIT, a line above 255 has bit 0
            self.c['the Copper does not wait above the view!'] += 1
        i = 2
        while not (q[i] == 255 and q[i + 1] == 255):
            if not 0x34 <= q[i] <= 0x39:                        # not-address: the sprites' registers
                self.c['the Copper writes something else!'] += 1
            hooklib.NextModel.nextreg(self, q[i], q[i + 1])
            i += 2
            if i >= len(q) - 1:
                self.c['the Copper list has no end!'] += 1
                break
        self.runs += 1

    def write_port(self, regs, port, value, *x):
        if port & 255 == 0x5B:                  # not-address: sprite patterns
            self.loads += self.pidx % PAT == 0
        moved = self.dma.stats['bytes visited'] if port & 255 == 0x6B else 0            # not-address: the DMA's port
        reads = self.sim.memory.reads
        hooklib.NextModel.write_port(self, regs, port, value, *x)
        self.sim.memory.reads = reads           # the DMA's own time holds its reads
        if port & 255 == 0x6B:                  # not-address: the DMA's port
            self.real += (self.dma.stats['bytes visited'] - moved) * (READ_MIN_28 + 3) / self._mult()           # the machine stands still meanwhile

    def layer(self):
        """The sprites on show -> (128 x 256: colours' first entry + role, 0 none; sprites; most on a line)"""
        np = _np()
        out, lines, n = np.zeros((LINES + 96, 256 + 96), np.uint8), np.zeros(512, np.int32), 0
        for a in self.attrs:
            if a[3] & 0x80:
                if a[3] & 0x40 == 0 or a[4] & 0xBF != 0x80 or a[2] & 0x06:
                    raise ValueError('a sprite of another kind: %s' % a)
                x, y, place = a[0] + 256 * (a[2] & 1), a[1] - 32 - VIEW_TOP, (a[3] & 0x3F) * 2 + (a[4] >> 6 & 1)
                x = (x - 512 if x > 400 else x) - 32            # not-address: left of the picture
                b = np.frombuffer(bytes(self.pattern[PAT * place:PAT * place + PAT]), np.uint8).reshape(16, 8)
                d = np.stack((b >> 4, b & 15), 2).reshape(16, 16)
                d = d[:, ::-1] if a[2] & 8 else d
                n += 1
                lines[y + 100:y + 116] += 1
                if -48 < x < 256 + 32 and -48 < y < LINES:
                    q = out[y + 48:y + 64, x + 48:x + 64]
                    q[d != 0] = (d | a[2] & 0xF0)[d != 0]
        out = out[48:48 + LINES, 48:48 + 256].copy()
        x0, x1, y0, y1 = self.clip
        keep = np.zeros(out.shape, bool)
        keep[max(0, y0 - VIEW_TOP):y1 - VIEW_TOP + 1, x0:x1 + 1] = True
        out[~keep] = 0
        return out, n, int(lines.max())


# ---- what the original's drawers are given -------------------------------------------------------------------------------------------

def _spot(de):
    return de & 31, (de & 0xE0) >> 1 | de >> 8 & 15


def drawer(m, pc):
    """The column drawer about to run -> (x byte, y, (lines, dots) forced, ink), from its registers and the picture"""
    np = _np()
    hl, h, turned = m.reg('hl'), m.reg('b') or 256, pc in TURNED
    x, y = _spot(m.reg('de'))
    w = TURNED[pc] if turned else PLAIN[pc] or m.peek(L('clip.width'))
    stride = 2 * w + (m.peekw(L('clip.skip')) if pc == L('draw.clip') else 0)
    q = np.frombuffer(b''.join(bytes(m.peek(hl + stride * j + i) for i in range(2 * w)) for j in range(h)), np.uint8).reshape(h, 2 * w)
    mask, ink = np.unpackbits(q[:, 0::2], axis=1).astype(bool), np.unpackbits(q[:, 1::2], axis=1).astype(bool)
    if turned:
        mask, ink = mask[:, ::-1], ink[:, ::-1]
    return x, y, ink | ~mask, ink


def placed(x, y, forced):
    np = _np()
    f = np.zeros((LINES, 256), bool)
    h, w = max(0, min(forced.shape[0], LINES - y)), max(0, min(forced.shape[1], 256 - 8 * x))
    f[y:y + h, 8 * x:8 * x + w] = forced[:h, :w]
    return f


def road_line(m):
    """One line of the road: whole bytes between two edge pictures"""
    np = _np()
    f, (_x, y), b, c, edge = np.zeros((LINES, 256), bool), _spot(m.reg('^de')), m.reg('b'), m.reg('c'), L('road.edge')
    if y >= LINES:
        return f
    row = np.zeros(34, np.uint8)

    def put(col, at):
        row[min(col, 33)] |= ~m.peek(at) & 255 | m.peek(at + 1)
    r, le = 2 * (b >> 4), 2 * (c >> 4)
    t = edge + 64 + 4 * (b & 15)                # not-address: the right edges lie behind the left ones
    put(r + 1, t)
    put(r, t + 2)
    if r != le:
        u = edge + 4 * (c & 15)
        put(le, u)
        put(le + 1, u + 2)
        row[le + 2:max(le + 2, r)] = 255
    f[y] = np.unpackbits(row[:32]).astype(bool)
    return f


def beam(m):
    np = _np()
    f, (x, y), h, lo = np.zeros((LINES, 256), bool), _spot(m.reg('de')), m.reg('h'), m.reg('l')
    n, row = ((62 - m.peek(L('beam.jump'))) & 255) // 2, np.zeros(64, np.uint8)         # not-address: its longest jump
    if n:
        row[x], row[x + n] = ~h & 255, ~lo & 255
        row[x + 1:x + n] = 255
    else:
        row[x] = ~h & ~lo & 255
    f[y:y + (m.reg('b') or 256)] = np.unpackbits(row[:32]).astype(bool)
    return f


class Drawn:
    """The vehicles of one pass of the original, with what is drawn over them later"""

    def __init__(self, patch):
        self.patch, self.cars, self.who, self.any, self.beams = patch, [], 0, False, []

    def hit(self, m):
        np, pc = _np(), m.reg('pc')
        if pc == L('car.rival'):
            self.who = m.peek(L('drivers') + 1 + m.peek(m.reg('ix') + 2))
        elif pc == L('car.own'):
            self.who, self.any = m.peek(L('drivers')), True
        elif pc in (L('over.road'), L('over.beam')):
            if pc == L('over.beam'):
                self.beams.append(_spot(m.reg('de')))
            if self.cars:
                self.over(road_line(m) if pc == L('over.road') else beam(m), 'the road' if pc == L('over.road') else 'a beam')
        elif pc == L('over.text'):
            at = m.peekw(L('text.place'))
            if at >= L('buffer') and self.cars:
                f, (x, y) = np.zeros((LINES, 256), bool), _spot(at)
                f[y:y + 16, 8 * x:8 * x + 8] = True             # not-address: a letter's lines and dots
                self.over(f, 'a text')
        elif pc == L('over.gear'):
            f = np.zeros((LINES, 256), bool)
            f[96:120, 16:32] = True                             # not-address: lines and dots of the gear box
            self.over(f, 'the gear box')
        elif pc in PLAIN or pc in TURNED:
            kind = KIND_AT.get(m.peekw(m.reg('sp')))
            if kind == 'own' and m.peek(G.OWN_AT) not in (21, 40):       # not-address: lines: the aeroplane stays the game's own drawing
                kind = None
            x, y, forced, ink = drawer(m, pc)
            if kind is None:
                if self.cars:
                    self.over(placed(x, y, forced), 'something drawn')
                return
            if kind == 'own':
                kind = 'car' if m.peek(G.OWN_AT) == 21 else 'bike'
            self.cars.append(self.car(kind, m.reg('hl'), x, y, pc in TURNED, placed(x, y, forced), placed(x, y, ink)))

    def over(self, f, why):
        for c in self.cars:
            hit = c['body'] & f & ~c['cut']
            if hit.any():
                c['cut'] |= f
                c['by'].add(why)

    def car(self, kind, hl, x, y, turned, body, ink):
        np = _np()
        p = next((p for p in self.patch.art.pictures if p['kind'] == kind and p['driver'] in (None, self.who) and
                  0 <= hl - p['at'] < 2 * p['wide']), None)
        if p is None:
            raise ValueError('no picture for a %s at %04X' % (kind, hl))
        pic = self.patch.art.boxes[p['name']]
        pic = pic[:, ::-1] if turned else pic
        big, x0 = np.zeros((LINES + 128, 512), np.uint8), 8 * (x - (hl - p['at']) // 2) + 128           # not-address: room round the view
        big[y:y + pic.shape[0], x0:x0 + pic.shape[1]] = pic
        roles = big[:LINES, 128:384]                            # not-address: the view in it
        return dict(kind=kind, name=p['name'], who=self.who, body=body, ink=ink, roles=roles, cut=np.zeros(body.shape, bool), by=set(), turned=turned, x=x, y=y)

    def wanted(self):
        """-> (entries, the car's number + 1 of every dot) as the sprites should show them"""
        np = _np()
        want, own = np.zeros((LINES, 256), np.uint8), np.zeros((LINES, 256), np.uint8)
        for k, c in enumerate(self.cars):
            on = c['body'] & ~c['cut']
            on[:, :8] = on[:, 248:] = False                     # not-address: the dark columns
            own[on] = k + 1
            put = on & (c['roles'] > 0)
            want[put] = c['who'] << 4 | c['roles'][put]
            if not self.patch.outline:                          # a ring left out: the scenery shows, or the car behind
                own[on & ~put] = 0
        return want, own


class Checker:
    def __init__(self, patch, speed=0, wait=False):
        """wait: the machine whose memory waits on a read at 28 MHz"""
        from .sk import contended_simulator
        if patch.art is None:
            raise ValueError('the patch has no pictures yet: apply() it to the snapshot first')
        self.patch, self.speed, self.wait = patch, speed, wait
        self.sim = contended_simulator(rw=True)(Memory(0x10000), config={'int_active': 0})       # not-address: 64K
        self.sim.mmu = [255, 255, 10, 11, 4, 5, 0, 1]           # not-address: the 128K's pages, bank 0 at the top as in a race
        self.nx = Next(self.sim, patch, speed=speed, fast=FAST, t_line=228, lines=311)       # not-address: the 128K's video
        self.c, self.ex, self.frame = collections.Counter(), collections.defaultdict(list), 0
        self.seen, self.own, self.passes, self.kinds, self.moments = spritecheck.Passes(), lookcheck.Own(), [], collections.Counter(), {}
        self.keep, self.slow = lambda n: False, None                    # slow: the same passes on the machine that waits
        self.view, self.shown, self.pending, self.states, self.beams, self.full, self.held = None, None, None, [], [], False, 0
        self.dirt = _np().zeros(256, bool)
        stub = patch.syms['STUB_ORG']
        self.changed = [(patch.bank_of(a) * BANK + (a & BANK - 1), new) for a, _old, new in patch.sites] + [
            (5 * BANK + (stub & BANK - 1), bytes(patch.stub).ljust(64, b'\0'))]       # not-address: the free bytes there
        self.entries = {stub + (patch.syms[n] - stub): self.hook for n in ('s_fast', 's_slow')}
        self.start()

    def start(self):
        """The loader stub's set-up, as the Next runs it"""
        p, m, r = self.patch, self.sim.memory, self.sim.registers
        at = p.syms['SETUP_ORG']
        m[at:at + len(p.stub_extra)] = p.stub_extra
        m[0x8000:0x8002] = b'\x02\x80'                          # not-address: a made-up caller
        r[12], r[24] = 0x8000, at          # not-address: the made-up caller's stack
        while r[24] != 0x8002:                                  # not-address: as above
            self.sim.opcodes[m[r[24]]]()
        self.nx.set_speed(self.speed)
        if self.nx.clip != [8, 247, 64, 191]:                   # not-address: the view
            self.fail('the clip window', (self.nx.clip,))
        want = [int.from_bytes(self.patch.pal[2 * i:2 * i + 1], 'big') << 1 | self.patch.pal[2 * i + 1] for i in range(256)]
        rule = G.palette(self.patch.prof)
        if self.nx.colour != want or want != [rule[2 * i] << 1 | rule[2 * i + 1] for i in range(256)]:
            self.fail('the colours are not the drivers\'')

    def fail(self, k, info=()):
        self.c[k + '!'] += 1
        if len(self.ex[k]) < 5:
            self.ex[k].append((self.frame,) + tuple(info))

    # ---- the build's hooks, in the Next's model
    def hook(self, m):
        nx, r, mem = self.nx, self.sim.registers, self.sim.memory
        entry = m.reg('pc')
        for s in (1, 2, 3):
            mem[s * BANK:(s + 1) * BANK] = m.block[m.slots[s]:m.slots[s] + BANK]
        nx.real = nx.now()
        for i in range(29):
            r[i] = m.R[i]
        if m.R[DS.IFF]:
            self.fail('a hook with interrupts on')
        nx.t_last = r[25]
        t0 = nx.now()
        ops, n, stub = self.sim.opcodes, 0, self.patch.syms['STUB_ORG']
        sp = r[12]
        back = mem[sp] | mem[sp + 1] << 8
        speed = nx.nr[7]
        sim, wait, began = self.sim, self.wait, int(m.R[25]) - t0        # not-address: the clock's place
        while n < 200000:                       # not-address: instruction budget
            fast, mem.reads = nx.nr[7], 0
            sim.clock = 0 if fast else int(began + nx.now()) % FRAME
            pc = r[24]
            if 14312 <= sim.clock < 58000 and mem[pc] == 0xED and mem[pc + 1] == 0x91:            # not-address: NEXTREG n,n, which SkoolKit does not know: its bytes wait too
                sim.contend_48k(sim.clock, ((pc, 4), (pc + 1, 4), (pc + 2, 3), (pc + 3, 9)))
            op = mem[pc]
            ops[op]()
            if fast == 3:
                if op in NOT_TAKEN and r[24] == pc + 2:
                    mem.reads += 1              # SkoolKit leaves out the byte of a jump it does not take
                if wait:
                    if nx.nr[7] == 3:
                        r[25] += mem.reads      # not-address: the clock's place
                    else:
                        nx.real += mem.reads / FAST             # the switch back itself ran at 28 MHz
            nx.real += sim.waits                # at 3.5 MHz only, whatever the speed is now
            sim.waits = 0
            n += 1
            if nx.slots[0] == 255:              # not-address: the ROM's page
                pc = r[24]
                if pc >= BANK and not stub <= pc < stub + 64:
                    break
        else:
            self.fail('a hook does not come back', (hex(back),))
        if nx.slots != {0: 255, 1: 255, 2: 10}:                 # not-address: page numbers
            self.fail('the game\'s pages not back', (dict(nx.slots),))
        if nx.nr[7] != speed:
            self.fail('speed not given back', (hex(back), nx.nr[7]))
            nx.set_speed(speed)
        spent = nx.now() - t0
        if back == END:                         # how long this pass was held, in turns of the hook's loop
            at = self.patch.syms['v_turns']
            self.held = int.from_bytes(nx.lib[G.PG_CODE][at:at + 2], 'little')
        self.cost[back - 3 & 0xFFFF] += spent
        self.count[back - 3 & 0xFFFF] += 1
        for s in (1, 2, 3):
            m.block[m.slots[s]:m.slots[s] + BANK] = mem[s * BANK:(s + 1) * BANK]
        for i in range(29):
            if i != 25:                         # not-address: the clock's place
                m.R[i] = r[i]
        m.R[25] += round(spent)                 # not-address: the clock's place
        for k, v in list(nx.c.items()):
            if v and k.endswith('!'):
                self.fail(k[:-1], (hex(back),))
                nx.c[k] = 0

    # ---- one stretch of the game, both ways
    def both(self, block, regs, out7ffd, ports, end, tweak=None):
        """From one state to `end`. tweak: {address: f(machine)} in both (unit cases)."""
        c, drawn = self.c, Drawn(self.patch)
        tweak = tweak or {}
        self.cost, self.count = collections.Counter(), collections.Counter()
        o = Machine(bytearray(block), regs, out7ffd, ports)
        got = {}

        def seen(m):
            got['screen'] = screen_dots(m.block)

        def two(f, g):
            return (lambda m: (f(m), g(m))) if f and g else f or g
        hits = {a: drawn.hit for a in EVENTS}
        hits[SHOWN] = seen
        for a, f in tweak.items():
            hits[a] = two(f, hits.get(a))
        if not o.go(end, hits):
            return self.fail('the original does not reach the end', (hex(end),))
        b = Machine(bytearray(block), regs, out7ffd, ports)
        for at, new in self.changed:
            b.block[at:at + len(new)] = new
        fresh = self.view is None
        if not fresh:
            b.block[BANK - 4096:BANK] = self.view               # not-address: the view's bytes, the end of bank 0
        mine = {}

        def show(m):
            mine['screen'] = screen_dots(m.block)
            mine['runs'] = self.nx.runs
        hits = dict(self.entries)
        hits[SHOWN] = show
        for a, f in tweak.items():
            hits[a] = two(f, hits.get(a))
        if not b.go(end, hits):
            self.view = None
            return self.fail('the build does not reach the end', (hex(end), hex(b.reg('pc'))))
        t0 = regs[25]                           # not-address: the clock's place
        self.times = int(o.R[25]) - t0, int(b.R[25]) - t0               # not-address: the clock's place
        self.compare_state(o, b, got, mine)
        if 'screen' in got:
            self.compare_view(got['screen'], mine['screen'], fresh)
        self.view = bytes(b.block[BANK - 4096:BANK])            # not-address: the view's bytes
        self.beams = drawn.beams or self.beams
        if drawn.any:
            self.pending = drawn
        self.full = self.nx.lib[G.PG_CODE][self.patch.syms['v_cuts']] >= 16         # not-address: copies there are
        return o, b, drawn

    def compare_state(self, o, b, got, mine):
        np = _np()
        x, y = np.frombuffer(o.block, np.uint8, 8 * BANK).copy(), np.frombuffer(b.block, np.uint8, 8 * BANK).copy()
        dots = screen_dots(o.block) ^ screen_dots(b.block)
        if 'screen' in got and (dots != got['screen'] ^ mine['screen']).any():
            self.fail('something else was drawn on the screen')
        for at, new in self.changed:
            if bytes(y[at:at + len(new)]) != new:
                was = bytearray(new)
                if len(new) == 64:                              # not-address: the stub's bytes; the speed it gives back
                    was[self.patch.syms['s_spd2'] + 3 - self.patch.syms['STUB_ORG']] = self.nx.nr[7] & 3
                if bytes(y[at:at + len(new)]) != bytes(was):
                    self.fail('a patched place was written', (hex(at),))
            y[at:at + len(new)] = x[at:at + len(new)]
        x[BANK - 4096:BANK] = y[BANK - 4096:BANK] = 0           # not-address: the view: shown with the next copy
        for r in _ROWS:
            x[5 * BANK + r:5 * BANK + r + 32] = y[5 * BANK + r:5 * BANK + r + 32] = 0
        sp = 2 * BANK + (L('view.stack') & BANK - 1)
        x[sp:sp + 2] = y[sp:sp + 2] = 0                         # not-address: two bytes the filler keeps its own return in
        sp = o.ph(o.reg('sp'))
        x[sp - STACK:sp] = y[sp - STACK:sp] = 0
        if (x != y).any():
            w = np.nonzero(x != y)[0]
            self.fail('memory differs', (len(w), ['%d:%04X' % (i >> 14, i & BANK - 1) for i in w[:6]]))
        d = [(i, int(o.R[i]), int(b.R[i])) for i in CMP if o.R[i] != b.R[i]]
        if d:
            self.fail('registers differ', (d,))
        self.c['memory and registers compared'] += 1

    def compare_view(self, theirs, ula, fresh):
        """After the copy: the build's screen and sprites against the original's screen"""
        np, c, nx = _np(), self.c, self.nx
        layer, sprites, line = nx.layer()
        if self.pending is not None:
            self.shown, self.pending = self.pending, None
        if fresh or self.shown is None:
            c['copies not compared: what they show began before'] += 1
            self.dirt = theirs[LINES - 1] & ~ula[LINES - 1] if not fresh else theirs[LINES - 1].copy()
            return
        if self.full:                           # the cut copies of the pass now shown ran out: the design's limit
            c['passes with more cut sprites than copies: not compared'] += 1
            return
        want, own = self.shown.wanted()
        c['views compared'] += 1
        c['vehicle dots compared'] += int((want > 0).sum())
        for k, v in (('most sprites', sprites), ('most sprites on a line', line), ('most vehicle pictures', len(self.shown.cars))):
            c[k] = max(c[k], v)
        if (want != layer).any():
            y, x = [int(v[0]) for v in np.nonzero(want != layer)]
            k = int(own[y, x])
            self.fail('the vehicles are not the original\'s', (int((want != layer).sum()), 'x %d line %d' % (x, y + VIEW_TOP), int(want[y, x]), int(layer[y, x]),
                                                              self.shown.cars[k - 1]['name'] if k else '-', [q['name'] for q in self.shown.cars]))
        dark = np.isin(layer & 15, G.INKS)
        both = np.where(layer > 0, dark, ula)
        gap = both != theirs
        gap[:, :8] = gap[:, 248:] = False                       # not-address: the dark columns
        self.dirt &= gap[LINES - 1]             # the original's clear does not reach the last line: a car that stood there leaves its
        left = gap[LINES - 1] & self.dirt       # dots, set and cleared, until the road is drawn over them; the build has none of it
        c['dots a gone car leaves on the last line, in the original only'] += int(left.sum())
        gap[LINES - 1] &= ~left
        for q in self.shown.cars:
            self.dirt |= q['body'][LINES - 1]
        if not self.patch.outline:
            for q in self.shown.cars:
                gap &= ~(q['body'] & (q['roles'] == 0))
        if gap.any():
            y, x = [int(v[0]) for v in np.nonzero(gap)]
            self.fail('the picture is not the original\'s', (int(gap.sum()), 'x %d line %d' % (x, y + VIEW_TOP), [(q['name'], q['x'], q['y']) for q in self.shown.cars]))
        need, have = [], []
        for k, q in enumerate(self.shown.cars):
            self.kinds[q['name']] += 1
            for why in q['by']:
                c['cut by ' + why] += 1
            mine = own == k + 1
            if mine.any():
                need.append(k)
                if (mine & (layer > 0)).any():
                    have.append(k)
                if c['views compared'] % 16 == 1:
                    sets = [list(zip(*(v.tolist() for v in np.nonzero(a)))) for a in (mine & dark, mine & theirs)]
                    self.own.add(self.frame, q['kind'], *sets)
            c['vehicle dots left on the game\'s screen'] += int((mine & ula & theirs & (layer == 0)).sum())
        self.seen.add(self.frame, need, have)
        if self.keep(self.frame):
            self.moments[self.frame] = (theirs, ula, layer, self.shown)

    def both_machines(self):
        self.slow = self.slow or Checker(self.patch, wait=True)
        return self

    def off(self, what):
        if self.slow:
            self.slow.off(what)
        n = self.nx.layer()[1]
        self.c['sprites left after a clear'] += n
        self.c['clears'] += 1
        if n:
            self.fail('sprites left after a clear', (what, n))
        self.view = self.pending = self.shown = None

    def result(self):
        self.c['frames'] = self.frame
        if self.slow:
            for k in [k for k in self.slow.c if k.endswith('!')]:
                self.c[k[:-1] + ', where reads wait!'] = self.slow.c[k]
                self.ex[k[:-1] + ', where reads wait'] = self.slow.ex[k[:-1]]
        return self.c, dict(self.ex)


class Recorded(DS.M):
    """The recording's machine, its port values kept"""

    def read_port(self, registers, port):
        v = DS.M.read_port(self, registers, port)
        self.log.append(v)
        return v


SEGMENTS = {WORK: (END,), OPENING: (WORK - 2,), L('race.over'): (L('race.over') + 3,), L('menu.in'): (L('menu.in') + 3,)}


STOPS = set(SEGMENTS) | {e for v in SEGMENTS.values() for e in v}


def follower(chk, collect=0):
    """The hit() that hands every stretch of a run of the original (a recording, or play in the simulator) to the checker"""
    open_ = {}

    def hit(n, m):
        if type(m) is not Recorded:
            m.__class__, m.log = Recorded, []
            m.sim.set_tracer(m)
        pc = m.reg('pc')
        chk.frame = n
        if open_ and pc in open_['end']:
            q = dict(open_)
            open_.clear()
            segment(chk, q, list(m.log), pc, n)
        if pc in SEGMENTS:
            m.log.clear()
            open_.update(at=pc, end=SEGMENTS[pc], block=bytes(m.block), regs=[int(v) for v in m.R], out=m.out7ffd, n=n)
            if collect and len(chk.states) < collect and pc == WORK and chk.c['passes'] % 97 == 60:         # not-address: passes apart
                chk.states.append((bytes(m.block), open_['regs'], m.out7ffd))
        return False
    return hit


def verify(patch, rzx_path, stop=None, collect=0, progress=None, chk=None):
    chk = chk or Checker(patch).both_machines()

    def each(n, _m):
        if progress and not n % 1000:           # not-address: frames between progress lines
            progress(n, chk.c)
    _m, n, err = DS.walk(rzx_path, STOPS, follower(chk, collect), each=each, last=stop)
    chk.frame = n
    if err:
        chk.fail('replay stopped', (err,))
    verify.last = G.verify.last = chk
    c, ex = chk.result()
    return (c, ex, chk.states) if collect else (c, ex)


def driven(patch, state, frames=1200):
    """A race the original drives on from `state`, steered to both sides: hills, posts and rivals that a car standing still never meets"""
    chk = Checker(patch).both_machines()
    m = DS.M(bytearray(state[0]), state[1], state[2], True)
    m.keys_idle()
    follow = follower(chk)

    def hit(f, q):
        follow(f, q)
        return q.reg('pc') == L('race.over') + 3
    DS.play(m, frames, STOPS, hit, keys=lambda f: ('9',) + ((), ('6',), ('7',))[f // 40 % 3])            # not-address: accelerate, left, right
    return chk


def segment(chk, q, log, end, n):
    if chk.slow:
        chk.slow.frame = n
        segment(chk.slow, q, log, end, n)
    if q['at'] == OPENING:
        chk.view = None
    got = chk.both(q['block'], q['regs'], q['out'], log, end)
    if got is None:
        return
    if q['at'] == WORK:
        chk.c['passes'] += 1
        t, b = chk.times
        chk.c['T original'] += t
        chk.c['T build'] += b
        chk.passes.append((q['n'], n, q['regs'][25], t, b, dict(chk.cost), dict(chk.count), len(got[2].cars), chk.held))     # not-address: the clock's place
    elif q['at'] in (L('race.over'), L('menu.in')):
        chk.off(hex(q['at']))


# ---- unit cases and broken builds ------------------------------------------------------------------------------------------------------

class Scene:
    """A race's state, passes run on from it one after the other, with vehicles of our own put in"""

    def __init__(self, chk, state):
        self.chk = chk
        self.block, self.regs, self.out = bytearray(state[0]), list(state[1]), state[2]
        self.phase = self.regs[25]                              # not-address: the clock's place
        self.home = bytes(self.block)
        chk.view = chk.pending = chk.shown = None

    def poke(self, a, *v):
        at = self.chk.patch.bank_of(a) * BANK + (a & BANK - 1)
        self.block[at:at + len(v)] = bytes(v)

    def bank(self, b, off, n):
        return self.home[b * BANK + off:b * BANK + off + n]

    def go(self, heading=None, cars=(), at='car.own'):
        """One pass. cars: [(picture, column, line, rival)] drawn as rivals before `at` goes on"""
        todo, state = {}, {}

        def begin(m):
            todo.setdefault(id(m), list(cars))
            step(m)

        def step(m):
            q = todo[id(m)]
            if not q:
                if id(m) in state:
                    regs, _w = state.pop(id(m))
                    for i, v in enumerate(regs):
                        if i != 25:                             # not-address: the clock's place
                            m.R[i] = v
                    todo[id(m)] = None
                return
            if id(m) not in state:
                state[id(m)] = [int(v) for v in m.R], None
            regs = state[id(m)][0]
            car = q.pop(0)
            state[id(m)] = regs, car
            sp = regs[12]
            m.poke(sp - 38, car[3])                             # not-address: under the stack: which rival
            m.reg('ix', sp - 40)                                # not-address: as above
            m.reg('sp', sp - 2)
            back = L('rival.back')
            m.poke(sp - 2, back & 255, back >> 8)
            m.reg('pc', L('car.rival'))

        def named(m):                                           # behind the place that says whose it is: straight to the drawer
            if id(m) not in state or not state[id(m)][1]:
                return
            p, x, y, _r = state[id(m)][1]
            w, h = p['wide'], min(p['lines'], LINES - y)
            left, right = max(0, -x), max(0, x + w - 32)
            m.reg('hl', p['at'] + 2 * left)
            m.reg('de', L('buffer') + (y & 15) * 256 + (y >> 4) * 32 + max(x, 0))
            m.reg('b', h)
            if left or right:
                m.poke(L('clip.width'), w - left - right)
                m.poke(L('clip.skip'), 2 * (left + right))
                m.reg('pc', L('clip.set'))
            else:
                m.reg('pc', L('draw.w%d' % w))

        first = L(at)
        tweak = {}
        if cars:
            def enter(m):
                if todo.get(id(m), 0) is None:
                    return
                if id(m) not in todo:
                    begin(m)

            def again(m):
                if id(m) in state:
                    step(m)
            tweak = {first: enter, L('car.rival') + 3: named, L('rival.back'): again}
        if heading is not None:
            tweak[L('own.pose')] = lambda m: m.reg('a', heading)
        got = self.chk.both(bytes(self.block), self.regs, self.out, [], END, tweak)
        self.chk.frame += 1
        if got is None:
            raise ValueError('the pass does not end')
        o = got[0]
        self.block, self.out = bytearray(o.block), o.out7ffd
        self.regs = [int(v) for v in o.R]
        self.regs[24], self.regs[25] = WORK, self.phase         # not-address: PC and the clock's place
        self.chk.c['unit passes'] += 1
        return got

    def vehicle(self, which):
        """The extra stage's change of vehicle: 1 the aeroplane, 2 the motorbike (bank 3)"""
        off, n = {1: (0x2B1C, 0x0AD8), 2: (0x2526, 0x05F6)}[which]              # not-address: places in bank 3
        a = L('own.pictures')
        self.poke(a, *self.bank(3, off, n))
        self.poke(L('extra.stage'), which)

    def driver(self, d):
        self.poke(L('drivers'), d)
        h = self.chk.patch.prof['heads']
        n = h['of_a_driver']
        self.poke(L('own.heads'), *self.bank(3, (int(h['bank3'], 16) & BANK - 1) + n * d, n))

    def over(self, name):
        """The hooked ways out of a race: the original and the build from their own first instruction"""
        a = L(name)
        regs = list(self.regs)
        regs[24] = a                            # not-address: PC
        got = self.chk.both(bytes(self.block), regs, self.out, [], a + 3)
        if got is None:
            raise ValueError('a way out does not come back')
        self.chk.off(name)


_HILLS = {}


def hilly(state):
    """The first pass between deep hills of a race driven on from `state`: the horizon's sixth height is under 100, level is 144"""
    key = state[0], state[2]
    if key not in _HILLS:
        m = DS.M(bytearray(state[0]), state[1], state[2], True)
        m.keys_idle()
        _HILLS[key] = None

        def hit(f, q):
            if q.peek(L('horizon') + 5) < 100:                  # not-address: a height
                _HILLS[key] = bytes(q.block), [int(v) for v in q.R], q.out7ffd
                return True
        DS.play(m, 3000, {WORK}, hit, keys=lambda f: ('9',))    # not-address: frames
    return _HILLS[key]


UNIT_STATES, UNIT_OVER = 3, 2500        # not-address: states looked at; T a pass may be off, under a twenty-eighth of a frame


def unit_tests(patch, states=(), enough=None):
    """Every heading of every vehicle with and without smoke, every driver's head and colours, every rival at every edge and under road, posts,
    beams and the gear box, both ways out, four speeds. enough: stop at so many failures (a broken build)."""
    chk = Checker(patch)

    def full():
        return enough and sum(v for k, v in chk.c.items() if k.endswith('!')) >= enough
    try:
        if not states:
            raise ValueError('unit cases need a state of a race')
        rivals = [p for p in patch.art.pictures if p['kind'] == 'rival']
        sc = Scene(chk, states[0])
        for s in range(4):
            chk.nx.set_speed(s)
            sc.go()
            sc.go()
        chk.nx.set_speed(0)
        for wait in (False, True):              # a pass takes the original's time, on both kinds of machine
            k, over = Checker(patch, wait=wait), []
            for st in list(states[:UNIT_STATES]) + [hilly(states[0])]:
                if st is None:
                    chk.fail('no hills met')
                    continue
                sc = Scene(k, st)
                sc.go()
                sc.go()
                over.append(k.times[1] - k.times[0])
            for w in [w for w in k.c if w.endswith('!')]:
                chk.fail(w[:-1], k.ex[w[:-1]][:1])
            for v in over:
                if abs(v) > UNIT_OVER:
                    chk.fail('a pass does not take the original\'s time', (wait, over))
        sc = Scene(chk, states[0])
        for smoke in (0, 0x70):                 # not-address: smoke for some passes
            for h in range(16):
                for _i in range(2 if smoke else 1):
                    if not full():
                        sc.poke(L('smoke.time'), smoke)
                        sc.go(h)
        for i in range(12):                     # the places at the end of a race and the stage's name, in front of the vehicles
            if not full():
                sc = Scene(chk, states[0])
                if i & 1:
                    sc.poke(L('text.kind'), 2 + (i & 2) // 2)
                else:
                    sc.poke(L('text.places'), 1 + i % 3)
                sc.go(None, [(rivals[(i + j) % 7], (3, 8, 13, 18)[j] + i % 3, (4, 24, 44, 78)[(i + j) % 4], j) for j in range(4)], 'pass.draw')  # not-address: lines
                sc.go()
        sc = Scene(chk, states[0])
        sc.go()                                 # interrupts are off from here on, as behind every race
        for d in range(12):
            for h in (d, d + 5, d + 10):
                if not full():
                    if h == d:                  # another driver is chosen in the menu only
                        sc.over('menu.in')
                    sc.driver(d)
                    sc.go(h % 16)
        sc.poke(L('smoke.time'), 0)
        sc.go()
        sc.over('race.over')
        sc.go()
        sc.go()
        sc.over('menu.in')
        for i, st in enumerate(states):
            if full():
                break
            sc = Scene(chk, st)
            _o, _b, drawn = sc.go()
            for j in range(0, 200, 5):          # not-address: places
                if full():
                    break
                cars = []
                for k in range(5):
                    p = rivals[(j + k * 2 + i) % len(rivals)]
                    w, n = p['wide'], j + k
                    x = (-(1 + n % (w - 1)) if n % 4 == 0 else 32 - w + 1 + n // 4 % (w - 1) if n % 4 == 1 else n * 7 % (32 - w))
                    cars.append((p, x, (4, 20, 60, 92, 118, 75, 101)[(n + i) % 7], n % 11))       # not-address: lines
                sc.go(j // 5 % 16, cars)
            for j in range(24):                 # one vehicle under all that a pass draws
                if full():
                    break
                p = rivals[(j + i) % len(rivals)]
                sc.go(None, [(p, 1 + (j * 5 + i) % (31 - p['wide']), (30, 40, 48, 56, 64, 72)[j % 6], j % 11)], 'pass.draw')          # not-address: lines
            for x, y in chk.beams[:6]:          # under a beam
                sc.go(None, [(rivals[(i + x) % 7], min(max(x, 0), 24), max(0, y - 3), 3)], 'pass.draw')          # not-address: columns
            sc.go()
        for which in (2, 1):
            sc = Scene(chk, states[0])
            sc.vehicle(which)
            for h in range(17):
                if not full():
                    sc.go(h % 16)
    except (IndexError, ValueError, KeyError, TypeError) as e:
        chk.fail('the case could not run', (repr(e),))
    if chk.seen.without:
        chk.fail('a figure without its sprite', (chk.seen.first,))
    UNIT_EX.clear()
    UNIT_EX.update(chk.ex)
    unit_tests.last = chk
    u = collections.Counter({k[:-1] + ' FAIL!': v for k, v in chk.c.items() if k.endswith('!')})
    u['unit cases'], u['views'] = chk.c['unit passes'], chk.c['views compared']
    return u


NOP3 = b'\0\0\0'
NEGATIVES = (('a vehicle has another driver\'s colours', dict(poke={('h_rival.neg_who', -1): b'\x01'})),
             ('posts and signs do not cut the vehicles', dict(poke={'h_scen.neg_scen': 'exit'})),
             ('the road does not cut them', dict(poke={'h_road.neg_road': NOP3})),
             ('the gear box does not cut them', dict(poke={'h_gear.neg_gear': NOP3})),
             ('beams do not cut them', dict(poke={'h_beam.neg_beam': NOP3})),
             ('texts do not cut them', dict(poke={'h_text.neg_text': NOP3})),
             ('no cut copies are made', dict(poke={'emit.neg_cut': NOP3})),
             ('a rival at the left edge stands wrong', dict(poke={'note.neg_left': b'\0'})),
             ('the player\'s next picture is not loaded', dict(poke={'emit.neg_pose': NOP3})),
             ('sprites no longer used stay', dict(poke={('prepare.neg_hide', 3): b'\x35'})),
             ('sprites stay when the race ends', dict(poke={('off.neg_off', 1): b'\x01'})),
             ('IY is lost', dict(poke={'hk_in.neg_iy': b'\xdd'})),
             ('IXL is not counted down', dict(poke={('note.neg_ixl', 1): b'\x01'})),
             ('a colour is another', dict(poke={'palette': {33: b'\x1c\0'}})),
             ('the pass is not held', dict(unhook=('pass.logic', 'pass.end'))),
             ('the read wait at 28 MHz is not seen', dict(poke={('waits.neg_wait', 1): b'\xff'})),
             ('the hills do not count', dict(poke={('h_fill.neg_hills', 1): b'\0\0'})),
             ('the view is not cleared faster', dict(unhook=('view.clear',))),
             ('one drawer has no hook', dict(unhook=('draw.w5',))),
             ('the cut drawer has no hook', dict(unhook=('draw.clip',))),
             ('the printer has no hook', dict(unhook=('over.text',))),
             ('a rival\'s begin has no hook', dict(unhook=('car.rival',))),
             ('the player\'s begin has no hook', dict(unhook=('car.own',))),
             ('the copy has no hook', dict(unhook=('view.copy',))),
             ('the end of the race has no hook', dict(unhook=('race.over',))),
             ('the menu\'s begin has no hook', dict(unhook=('menu.in',))))


def applied(patch, z80):
    from . import z80tonex as zt
    patch.apply(zt.Z80Snapshot(z80))
    return patch


BROKEN = ('the case could not run', 'the build does not reach the end', 'the original does not reach the end')


def caught(u):
    """What the checks said of a broken build; a case that broke off is no proof that a check sees the fault"""
    return sorted(k for k in u if k.endswith('!') and not k.startswith(BROKEN))


def negative_patches(z80):
    out = []
    for n, k in NEGATIVES:
        if 'exit' in k.get('poke', {}).values():
            k = dict(poke={a: b'\xC3' + int(G.load_profile()['hooks']['syms']['hk_exit'], 16).to_bytes(2, 'little') for a in k['poke']})
        out.append((n, applied(G.Patch(**k), z80)))
    return out


# ---- auto --------------------------------------------------------------------------------------------------------------------------------

SHORTEST = 1500                 # not-address: frames: the race begins at 914
VIS_METHOD = 'set dots of a vehicle that stay on the game\'s own screen though no sprite covers them, the original beside it, at every copy'


def frames_of(passes):
    """The frames the passes take, the original's and the build's: a pass ends at the first interrupt after its work"""
    np = _np()
    o, b = (np.array([(q[2] + q[i]) // FRAME + 1 for q in passes]) for i in (3, 4))
    return o, b


def pace(passes):
    """-> (even, the tenth of the passes with most vehicles, the lowest and the highest STRETCH in a row, passes late, early, T over: mean, most)"""
    np = _np()
    o, b = frames_of(passes)
    busy = np.argsort([-q[7] for q in passes], kind='stable')[:max(1, len(passes) // 10)]
    w, over = min(STRETCH, len(passes)), np.array([q[4] - q[3] for q in passes])
    runs = [o[i:i + w].sum() / b[i:i + w].sum() for i in range(len(passes) - w + 1)]
    return o.sum() / b.sum(), o[busy].sum() / b[busy].sum(), min(runs), max(runs), int((b > o).sum()), int((b < o).sum()), int(over.mean()), int(abs(over).max())


MACHINES = 'no read wait (core 3.03)', 'reads wait at 28 MHz (core 3.02, JNext)'
STRETCH, EVEN, WORST, MEAN = 40, (0.98, 1.02), (0.96, 1.02), 1500       # not-address: passes; bounds of the pace; T a pass may be off on the average


def paces(chk):
    """Both machines of a run -> [(words, good)]"""
    out = []
    for name, k in zip(MACHINES, (chk, chk.slow)):
        even, busy, low, high, late, early, mean, most = pace(k.passes)
        good = EVEN[0] <= even <= EVEN[1] and busy >= EVEN[0] and WORST[0] <= low and high <= WORST[1] and abs(mean) <= MEAN
        out.append(('pace, %s: %d passes, even %.4f, busiest %.4f, %d in a row %.3f to %.3f, %d late, %d early; T over %d, most %d' % (
            name, len(k.passes), even, busy, STRETCH, low, high, late, early, mean, most), good))
    return out
