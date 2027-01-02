"""Design check step "speed": the pace the design will have, MEASURED before it is built: its own hook code is run on the recording's own passes.

Counting instructions by hand came out up to 8 times too low. Here the recording is replayed with the ULA's waits; at each piece the
design names, the hook's Z80 runs on the machine as it stands there (its registers, its memory, the hooks' own memory kept from call to call),
at the speed the code sets itself. T here are always T of 3.5 MHz. Counted: a wait for each memory read at 28 MHz, the ULA's waits at 3.5 MHz, the
DMA's bytes. T added = the hook's; T removed = what the original took from "at" to "to". The game's own frame wait then says when the pass ends.

design.json: "loop" (passed once a pass; here or in "speed") and
"speed": {"wait": {"at": "0x8000", "to": "0x8010"},          where the work is done, and where play goes on: a HALT
                    + "frames": 6                             a pass ends 6 interrupts after its start, or when its work ends if that is later
                  or [several of them], or "none: why"        the game waits for no frame
          "code": [{"file": "hooks.asm", "at": "0x2800"}],    a source with one SAVEBIN, bytes (tables too), "hex": "C9"; "page": 40: a Next page
          "labels": {"draw": "0x2800"},                       names for code given as bytes
          "own": ["0x5B00-0x5BFF"],                           memory the hooks keep between two calls, beside code, "free", "rom_free", "tail"
          "pieces": [{"at": "0x9000", "to": "0x9040", "entry": "draw"}],
          "patch": {"0x9100": "000000"},                      bytes of the game the build changes, for pieces that run its code
          "start": "init",                                    called before each stretch of passes (empties a cache)
          "not_timed": {"0xA000": "why it costs nothing"}}    a hook of "hooks" that is no piece
A piece: "at" (or a list) and "to": this much of the original is left out ("ret": up to its return; default: the 3 bytes of a CALL; the same as "at":
nothing). "entry": a label or address, run in its place until it is back at "to"; "by": "call" (default) or "jp". Without "entry" the game's own code
runs from "at" to "to", patched, at "mhz". "mhz": the speed it starts at (3.5, 7, 14, 28; default 3.5). While the design is not finished: "t": T of a
stub not written yet, "set": {"hl": "ix + 4", "picp": "hl"} registers, or words at labels, a caller will give, "when": only then.

--steps speed: the recording, or 60 stretches spread over a long one (STRETCHES): EVEN passes in runs of RUN one after another, and the BUSY busiest
(half by hook calls, half by work). A pass over 4 times the usual length is a level being made: not counted. --steps rough: the busiest of 20
stretches, for a design that has only its drawing part. Pace = original T / new T. OK from GOOD, a WARNING from FLOOR, a FAULT under it, by the lower
of the two figures; under 1.00 is always said, and so is a figure over FAST: a game that runs faster than the original is only allowed as an option.

NOT seen: interrupts inside a hook, a wait for a line of the picture, music slowed or hurried, a hook's writes into the game's memory outside "own"
(they last for that call), whether the hook's work is right (tables and patterns may be made up), a board. Measure again on the build.
"""
import os
import re
import sys
import time

from . import bankednext, designsim as sim, dma, hooklib, sk, z80n
from .designfile import expression, num, spans

GOOD, FLOOR, FAST = 0.98, 0.96, 1.02
EVEN, RUN, BUSY, WARM = 2000, 50, 200, 2                 # passes; WARM: run before a stretch, not counted
STRETCHES, LONG = (60, 20), 1000                          # looked at (whole, rough), frames each
OWN = 0x28000                                            # the Next's pages from 16 on, behind the game's banks and ROMs (designsim)
LIMIT = 3000000                                          # instructions of one hook
MHZ = {3.5: 0, 7: 1, 14: 2, 28: 3}
TELL = 30                                                # seconds: a long replay says where it is, on stderr


class Halted(ValueError):
    """A piece starts on a HALT: it would be run at every tick of the wait, hundreds of times a frame"""


class Memory:
    """What a hook sees: the game's memory as the replay has it now, over it what is the hooks' own; 8K slots as MMU registers map them."""

    def __init__(self):
        self.own, self.mine = bytearray(OWN + 208 * 0x2000), bytearray(OWN) + b'\1' * (208 * 0x2000)
        self.base, self.game, self.reads, self.lent = [0] * 8, None, 0, []

    def __len__(self):
        return 0x10000

    def __getitem__(self, a):
        p = self.base[a >> 13] + (a & 0x1FFF)
        self.reads += 1
        return self.own[p] if self.mine[p] else self.game[p]

    def __setitem__(self, a, v):
        p = self.base[a >> 13] + (a & 0x1FFF)
        if not self.mine[p]:
            if 0x20000 <= p < OWN:
                return                                   # the ROM
            self.mine[p] = 1
            self.lent.append(p)
        self.own[p] = v

    def give(self):
        """The game's own bytes a hook wrote are the replay's again"""
        for p in self.lent:
            self.mine[p] = 0
        self.lent.clear()

    def keep(self, p, data=None, n=0):
        n = n or len(data)
        self.mine[p:p + n] = b'\1' * n
        if data is not None:
            self.own[p:p + n] = data


class Next(hooklib.NextModel):
    """The Next that runs the hooks: SkoolKit's machine with the ULA's waits, NextRegs, the DMA and its time."""

    def __init__(self, times):
        self.mem, self.frame = Memory(), times[1]
        s = sk.contended_simulator(rw=True)(self.mem, config={'int_active': 0})
        self.mem.game, s.mmu = bytearray(OWN), [255] * 8
        super().__init__(s, t_line=times[0], lines=times[1] // times[0])
        bankednext._writable(z80n).install(s, self.nextreg)
        self.dma.feed = self.feed
        self.block = dma.SimDMA(s, {'nr': self.nr})

    def feed(self, value):
        was = self.mem.reads
        self.block.write(0x6B, value)
        self.mem.reads = was                             # its time holds the reads

    def nextreg(self, reg, v):
        if 0x50 <= reg <= 0x57:
            self.mem.base[reg - 0x50] = self.rom + (reg & 1) * 0x2000 if v == 255 else v * 0x2000 if v < 16 else OWN + (v - 16) * 0x2000
            self.sim.mmu[reg - 0x50] = v
        super().nextreg(reg, v)

    def shown_halves(self):
        return ()                                        # an upload into a shown pattern is not asked here, and the question is dear

    def load(self, m, speed):
        """The replayed machine as it stands"""
        self.mem.game, self.rom = m.block, m.slots[0]
        self.mem.base[:] = [m.slots[k >> 1] + (k & 1) * 0x2000 for k in range(8)]
        self.sim.mmu[:] = [255 if b >= 0x20000 else b >> 13 for b in self.mem.base]
        self.R[:24] = [int(v) for v in m.R[:24]]
        self.R[25], self.t_last, self.real, self.nr[7] = 0, 0, float(sim.T(m) - m.t0), speed
        self.events.clear()

    def run(self, pc, stop):
        """-> T from pc until the machine is at stop"""
        s, R, mem, ops, nr = self.sim, self.R, self.mem, self.sim.opcodes, self.nr
        R[24], t0, s.waits, n = pc, self.now(), 0, 0
        while True:
            speed, mem.reads = nr[7], 0
            s.clock = 0 if speed else int(self.now()) % self.frame
            ops[mem[R[24]]]()
            if speed == 3 and nr[7] != 3:                # the switch back itself ran at 28 MHz
                self.real += mem.reads / self.fast
            elif speed == 3:
                R[25] += mem.reads
            elif s.waits:
                R[25] += s.waits
                s.waits = 0
            if R[24] == stop:
                return self.now() - t0
            n += 1
            if n > LIMIT:
                raise RuntimeError('the code from %04X never came to %04X (it is at %04X)' % (pc, stop, R[24]))


class Piece:
    def __init__(self, q, at, label):
        self.at, self.entry, self.call = at, label(q['entry']) if 'entry' in q else None, q.get('by', 'call') == 'call'
        to = q.get('to', int(at) + 3)
        self.to, self.speed, self.t = to if to == 'ret' else num(to), MHZ[q.get('mhz', 3.5)], q.get('t', 0)
        self.when = expression(q['when']) if 'when' in q else None
        self.set = [(k.lower() if k.lower() in sim.NAMES or k.lower() in sim.PAIRS else label(k), expression(v)) for k, v in q.get('set', {}).items()]


class Plan:
    """The "speed" of a design, ready to run."""

    def __init__(self, d):
        q = d.conf.data['speed']
        self.labels, self.code, self.game = {}, [], []
        for c in q.get('code', []):
            path = os.path.join(d.conf.folder, c.get('file', ''))
            if 'hex' in c:
                data = bytes.fromhex(c['hex'])
            elif path.endswith('.asm'):
                data, names = hooklib.assemble(os.path.abspath(path))
                self.labels.update(names)
            else:
                with open(path, 'rb') as f:
                    data = f.read()
            self.code.append((num(c['at']), c.get('page'), data))
        self.labels.update({k: num(v) for k, v in q.get('labels', {}).items()})
        self.pieces = {}
        for p in q['pieces']:
            for at in p['at'] if isinstance(p['at'], list) else [p['at']]:
                self.pieces.setdefault(num(at), []).append(Piece(p, num(at), self.label))
        w = q['wait']
        self.waits = [(num(x['at']), num(x['to']), x.get('frames')) for x in (w if isinstance(w, list) else [w] if isinstance(w, dict) else [])]
        self.own = q.get('own', []) + d.conf.FREE + d.conf.ROMFREE + ([d.conf.TAIL] if d.conf.TAIL else [])
        self.patch = [(num(a), bytes.fromhex(b)) for a, b in q.get('patch', {}).items()]
        self.start = self.label(q['start']) if 'start' in q else None
        self.loop = num(q.get('loop', d.conf.data.get('loop')))
        self.fixed = {self.loop} | set(self.pieces) | {a for w in self.waits for a in w[:2]}
        self.stops = self.fixed | {p.to for ps in self.pieces.values() for p in ps if p.to != 'ret'}

    def label(self, v):
        return self.labels[v] if v in self.labels else num(v)

    def machine(self, m):
        x = Next(m.times)

        def phys(a):
            return (a.bank if hasattr(a, 'bank') else 8 if a < 0x4000 else m.slots[a >> 14] >> 14) * 0x4000 + (a & 0x3FFF)
        for r in self.own:
            lo, hi, p = spans(r)
            x.mem.keep(p, n=hi - lo + 1)
        for a, page, data in self.code:
            for k in range(0, len(data), 0x100):         # a table may go over the end of a bank
                x.mem.keep(phys(a + k) if page is None else OWN + (page - 16) * 0x2000 + (a & 0x1FFF) + k, data[k:k + 0x100])
        for a, data in self.patch:
            x.mem.keep(phys(a), data)
        return x


class Pass:
    def __init__(self, n, t, cold):
        self.n, self.t, self.cold, self.calls, self.waited = n, t, cold, 0, 0         # cold: no pass was run just before it
        self.added = self.removed = self.old = self.new = 0


class Replay:
    """One replay of a recording. pick None: the passes are only counted; else {T a pass starts at: ..}, those the hooks are run in"""

    def __init__(self, plan, rec, pick=None, frames=None, plant=0):
        self.plan, self.pick, self.plant, self.passes = plan, pick, plant, []
        self.cur, self.live, self.arrived, self.shift, self.next, self.irq, self.lost = None, None, None, 0.0, None, None, 0
        self.late = {}                                   # a wait's address: T from the interrupt (or the work's end) until play goes on
        self.on, self.m, final = None, None, max(frames) if frames else None
        told, last = [time.time()], final or len(sim.recframes(rec))

        def each(n, m):
            if time.time() - told[0] >= TELL:
                told[0] = time.time()
                print('speed: %s, frame %d of %d, %d passes' % ('counting the passes' if pick is None else 'running the hooks', n, last, len(self.passes)),
                      file=sys.stderr, flush=True)
            want = frames is None or n + 1 in frames
            if want != self.on or m is not self.m:           # a later snapshot of the recording is another machine
                self.on, self.m, self.cur, self.live, self.arrived = want, m, None, None, None
                m.contended(want)
                for a in plan.stops:
                    sim.stop_at(a, want)
            elif self.live:                              # an interrupt inside the original's code: its time stays
                sp, table = m.reg('sp'), m.reg('i') << 8 | 255
                if m.reg('pc') == (m.peekw(table) if m.R[27] == 2 else 0x38):
                    self.irq = m.peekw(sp), sp + 2 & 0xFFFF
                    sim.stop_at(self.irq[0])
            return n == final
        self.error = sim.walk(rec, plan.stops, self.hit, each=each)[2]

    def hit(self, n, m):
        plan, pc, t = self.plan, m.reg('pc'), m.frame * m.times[1] + sim.T(m) - m.t0
        if self.irq and (pc, m.reg('sp')) == self.irq:
            self.lost, self.irq = self.lost + sim.T(m) - m.t0, None
            if pc not in plan.stops and not (self.live and pc == self.live[0]):
                sim.stop_at(pc, False)
        if self.live and (pc, m.reg('sp')) == self.live[:2]:
            self.out(t)
        elif self.live and pc != plan.loop:
            return
        for at, to, frames in plan.waits:
            if pc == to and self.arrived and self.arrived[0] == at:
                self.waited(m.times[1], at, t, frames)
        if pc == plan.loop:
            self.turn(n, m, t)
        if self.cur is None:
            return
        for at, *_ in plan.waits:
            if pc == at and not self.arrived:
                self.arrived = at, t
        for p in plan.pieces.get(pc, ()):
            if not self.live and (p.when is None or p.when(m)):
                self.piece(p, m, t)

    def turn(self, n, m, t):
        """The main loop's address: one pass ends, the next begins"""
        c, new = self.cur, t + self.shift
        if c:
            c.old, c.new, c.last = t - c.t, new - c.start, n
            self.passes.append(c)
        self.live = self.irq = self.arrived = self.cur = None
        if self.pick is None or t in self.pick:
            self.cur = Pass(n, t, c is None)
            if self.pick is not None and (c is None or not self.pick[c.t]):
                self.shift, new = 0.0, t                 # a stretch is counted from here: what the warm-up lost is not won back in it
            if self.pick is not None and c is None:
                if self.next is None:
                    self.next = self.plan.machine(m)
                if self.plan.start is not None:
                    self.call(m, Piece({'entry': self.plan.start, 'mhz': 28}, 0, int))
            self.cur.start = new

    def waited(self, frame, at, t, frames):
        came, c = self.arrived[1], self.cur
        self.arrived = None
        if c is None:
            return
        c.waited += t - came
        due = came // frame < t // frame                 # the original stood here until an interrupt
        self.late[at, due] = t % frame if due else t - came
        a = came + self.shift
        if due and frames and came // frame >= c.t // frame + frames:
            frames = None                                # its time was up, and still it stood until the next interrupt
        end = ((c.start if frames else a) // frame + (frames or 1)) * frame
        new = end + self.late.get((at, True), 0) if a < end else a + self.late.get((at, False), 0)
        self.shift = new - t

    def piece(self, p, m, t):
        if m.peek(p.at) == 0x76:
            raise Halted('the "speed" piece "at" 0x%04X is a HALT, reached at every tick of the wait: name the instruction before the HALT, or its '
                         'callers (the CALLs to this routine)' % p.at)
        c = self.cur
        c.calls += 1
        if self.pick is None:
            return
        add = self.call(m, p) + (self.plant if c.calls == 1 else 0)
        c.added += add
        self.shift += add
        if p.to == p.at:
            return
        sp = m.reg('sp')
        self.live, self.lost = (m.peekw(sp), sp + 2 & 0xFFFF, t) if p.to == 'ret' else (p.to, sp, t), 0
        sim.stop_at(self.live[0])

    def out(self, t):
        to, _, t0 = self.live
        self.live, gone = None, t - t0 - self.lost
        if to not in self.plan.stops:
            sim.stop_at(to, False)
        if self.cur:
            self.cur.removed += gone
            self.shift -= gone

    def call(self, m, p):
        x = self.next
        x.load(m, p.speed)
        sp = m.reg('sp')
        to = m.peekw(sp) if p.to == 'ret' else int(p.to)
        try:
            for k, f in p.set:
                v = f(m)
                if isinstance(k, int):
                    x.mem[k], x.mem[k + 1] = v & 255, v >> 8 & 255
                elif k in sim.PAIRS and k[-2:] != 'sp':
                    for r, b in zip(sim.PAIRS[k], (v >> 8 & 255, v & 255)):
                        x.R[sim.NAMES[r]] = b
                else:
                    x.R[sim.NAMES[k]] = v
            if p.entry is None:
                return p.t + x.run(int(p.at), to)
            if p.call:
                x.R[12] = sp - 2 & 0xFFFF
                x.mem[sp - 2 & 0xFFFF], x.mem[sp - 1 & 0xFFFF] = to & 255, to >> 8
            return p.t + (17 if p.call else 10) + x.run(p.entry, to)
        finally:
            x.mem.give()


def lacks(data, hooks, rough=False):
    """-> what the field "speed" does not say, in words, or None"""
    q = data.get('speed')
    if not isinstance(q, dict) or not q.get('pieces'):
        return 'the design has no "speed": the hooks\' Z80, what it leaves out and where the game waits for its frame'
    if 'loop' not in data and 'loop' not in q:
        return 'no "loop": the address every pass of the main loop reaches once'
    w = q.get('wait')
    if not (isinstance(w, (dict, list)) and w or isinstance(w, str) and re.match(r'none: *\S+ +\S+', w)):
        return '"speed" does not say where the game waits for its frame: "wait": {"at": , "to": }, or "none: why"'
    timed = {int(num(a)) for p in q['pieces'] for a in (p['at'] if isinstance(p['at'], list) else [p['at']])}
    timed |= {int(num(a)) + k for a, b in q.get('patch', {}).items() for k in range(len(b) // 2)}
    timed |= {int(num(a)) for a, why in q.get('not_timed', {}).items() if len(str(why).split()) > 2}
    left = [h for h in hooks if int(h) not in timed]
    return None if rough or not left else 'hooks that are in no piece of "speed": %s' % ' '.join('0x%04X' % h for h in left)


def chosen(rows, rough):
    """rows: Pass, in order -> ({index: 'even', 'busy' or 'warm'}, how long a usual pass is)"""
    usual = sorted(p.old for p in rows)[len(rows) // 2]
    short, out = [i for i, p in enumerate(rows) if p.old <= 4 * usual], {}
    if not rough:
        runs = max(1, min(EVEN, len(rows)) // RUN)
        for k in range(runs):
            a = k * max(0, len(rows) - RUN) // max(1, runs - 1)
            out.update(dict.fromkeys(range(a, min(a + RUN, len(rows))), {'even'}))
    by = [sorted(short, key=f) for f in (lambda i: (-rows[i].calls, i), lambda i: (rows[i].waited - rows[i].old, i))]
    busy = list(dict.fromkeys(i for pair in zip(*by) for i in pair))[:BUSY]
    for i in busy:
        out[i] = out.get(i, set()) | {'busy'}
    for i in list(out):
        for k in range(1, WARM + 1):
            if i >= k:
                out.setdefault(i - k, set())
    return {i: k if rows[i].old <= 4 * usual else set() for i, k in out.items()}


def measure(d, plan, rough=False, plant=0):
    """-> [(kinds, Pass)] of the passes run, in order; words on what broke off"""
    got, broke = [], ''
    for rec in d.recs:
        n, w = len(sim.recframes(rec)), STRETCHES[rough]
        frames = None if n <= w * LONG else {i * (n - LONG) // (w - 1) + k for i in range(w) for k in range(LONG)}
        r = Replay(plan, rec, frames=frames)
        broke = broke or r.error or ''
        if len(r.passes) < 3:
            continue
        pick = chosen(r.passes, rough)
        at = {r.passes[i].t: kinds for i, kinds in pick.items()}
        frames = {n for i in pick for n in range(r.passes[i].n - 1, r.passes[i].last + 2)}
        r = Replay(plan, rec, at, frames, plant)
        broke = broke or r.next and r.next.block.problem or ''
        got += [(set() if p.cold else at[p.t], p) for p in r.passes]
    return got, broke


def pace(rows):
    return sum(p.old for p in rows) / max(1, sum(p.new for p in rows))


def spread(v):
    v = sorted(v)
    return '%d / %d / %d' % (v[len(v) // 2], v[int(len(v) * .95)], v[-1])


def judge(got, frame):
    """-> (True / False, pace, words)"""
    even, busy = ([p for k, p in got if name in k] for name in ('even', 'busy'))
    rows = [p for k, p in got if k]
    low = min(pace(x) for x in (even, busy) if x)
    text = []
    if even:
        runs = [even[i:i + RUN] for i in range(0, len(even), RUN)]
        worst = min(runs, key=pace)
        text.append('even %.3f (%d passes, worst %d in a row %.3f at frame %d)' % (pace(even), len(even), len(worst), pace(worst), worst[0].n))
    late, early = (sum(1 for p in rows if s * (p.new - p.old) > frame / 2) for s in (1, -1))
    worst = min(busy, key=lambda p: p.old / max(1, p.new))
    text.append('busiest %.3f (%d passes, worst %.3f at frame %d)' % (pace(busy), len(busy), pace([worst]), worst.n))
    text.append('T a pass (median / 95 %% / most): removed %s, added %s; a pass is %s' % tuple(
        spread([getattr(p, k) for p in rows]) for k in ('removed', 'added', 'old')))
    text.append('of %d passes %d end a frame late, %d early' % (len(rows), late, early))
    head = 'FAULT, under the floor of %.2f' % FLOOR if low < FLOOR else 'WARNING, under %.2f' % GOOD if low < GOOD else \
        'under 1.00' if low < 0.9995 else 'at least the original\'s'
    if max(pace(x) for x in (even, busy) if x) > FAST:
        head += ', and WARNING, FASTER than the original: hold its pace (faster only as an option)'
    return low >= FLOOR, low, 'pace %.3f: %s; %s' % (low, head, '; '.join(text))


def run(d, plant, rough=False):
    try:
        return _run(d, plant, rough)
    except Halted as e:
        return d.say(False, 'rough' if rough else 'speed', str(e))


def _run(d, plant, rough):
    name = 'rough' if rough else 'speed'
    if not d.conf.HOOKS and 'speed' not in d.conf.data:
        return d.say(True, name, 'the design has no hooks')
    why = lacks(d.conf.data, d.conf.HOOKS, rough)
    if why:
        return d.say(False, name, 'NOT READY: ' + why)
    if not d.recs:
        return d.say(None, name, 'no recording')
    plan = Plan(d)
    frame = d.openstart(d.recs[0]).times[1]
    if plant:
        got, broke = measure(d, plan, True)
        long = max((p.old for _, p in got), default=0)
        got = measure(d, plan, True, max(frame, long / 5))[0]
        ok = bool(got) and judge(got, frame)[0] is False
        return d.say(ok, name, 'planted fault %s: a delay in the first hook of each pass: %s' % (
            'CAUGHT' if ok else 'MISSED', judge(got, frame)[2] if got else 'no pass was measured'))
    got, broke = measure(d, plan, rough)
    if not any(k for k, _ in got):
        return d.say(None, name, 'no pass was measured: "loop" was never passed twice%s' % (', ' + broke if broke else ''))
    for k, p in got:
        d.detail(name, 'frame %d %s: %d T, new %d, removed %d, added %d, %d pieces' % (
            p.n, '+'.join(sorted(k)) or 'warm', p.old, p.new, p.removed, p.added, p.calls))
    if not any(p.calls for _, p in got):
        return d.say(None, name, 'no piece of "speed" was reached in the passes looked at')
    ok, _, words = judge(got, frame)
    d.say(None if broke and ok else ok, name, words + ('; BROKE OFF: ' + broke if broke else ''))


def selfcheck(ask):
    """On designcheck's made-up program. ask(steps, change, plant) -> its check(). -> failures"""
    bad, x = [], Next((224, 69888, 64))
    x.rom, x.sim.mmu[2:4] = 0x20000, [10, 11]

    def cost(code, speed=0, at=0x8000, high=0x90):
        x.mem.base[:] = [k * 0x2000 for k in range(8)]
        x.mem.keep(at, bytes(code) + b'\0')
        x.R[25], x.t_last, x.real, x.nr[7], x.R[6] = 0, 0, 20000.0, speed, high
        return x.run(at, at + len(code))
    copy = [0x21, 0, 0x90, 0x11, 0, 0xA0, 1, 64, 0, 0xED, 0xB0]                            # 64 bytes: 30 + 63 * 21 + 16 T, 9 + 64 * 3 + 0 reads
    block = [0xC3, 0x7D, 0, 0x90, 128, 0, 0x54, 2, 0x68, 2, 0xAD, 0x5B, 0, 0x82, 0xCF, 0x87]      # memory to the sprite port: 3 + 2 clocks a byte
    send = [0x21, 0, 0xB0, 1, 0x6B, len(block), 0xED, 0xB3]
    x.mem.keep(0xB000, bytes(block))
    there = [0xED, 0x91, 7, 3] + [0] * 8 + [0xED, 0x91, 7, 0]
    for what, got, want in (('10 NOPs at 3.5 MHz', cost([0] * 10), 40), ('10 NOPs at 28 MHz', cost([0] * 10, 3), 50 / 8),
                            ('a copy at 3.5', cost(copy), 1369), ('a copy at 28', cost(copy, 3), (1369 + 9 + 64 * 3) / 8),
                            ('the switch to 28 and back', cost(there), 20 + 40 / 8 + 24 / 8),
                            ('the DMA', cost(send, 3), (20 + 15 * 21 + 16 + 8 + 16 * 3 + 5 * 128) / 8)):
        if abs(got - want) > 2:
            bad.append('designstep_speed: %s: %.1f T, wanted %.1f' % (what, got, want))
    waits = cost([0x7E] * 100, high=0x40) - cost([0x7E] * 100)                             # LD A,(HL), HL in the screen and not
    if not 40 < waits < 600:
        bad.append('designstep_speed: 100 reads of the screen wait %.0f T' % waits)
    f, r = 69888, object.__new__(Replay)                 # the wait: work done at, play goes on at, T owed before, its frames -> T owed after
    for came, goes, owed, frames, want in (
            (.7 * f, f + 100, .2 * f, None, 0), (.7 * f, f + 100, .4 * f, None, f), (1.5 * f, 2 * f + 100, -.8 * f, None, -f),
            (5 * f, 6 * f + 100, .5 * f, 6, 0), (5.9 * f, 6 * f + 100, .2 * f, 6, .1 * f),
            (6.2 * f, 6.2 * f + 20, 500, 6, 500), (6.2 * f, 7 * f + 100, 500, 6, 0)):
        r.cur, r.late, r.shift, r.arrived = Pass(1, 0, False), {}, owed, (0, came)
        r.cur.start = 0
        r.waited(f, 0, goes, frames)
        if abs(r.shift - want) > 101:
            bad.append('designstep_speed: the wait (%d, %d, owed %d, frames %s) leaves %d T owed, wanted %d' % (
                came, goes, owed, frames, r.shift, want))

    def passes(old, new):
        q = Pass(1, 0, False)
        q.old, q.new = old, new
        return q
    for what, even, busy, fast in (('even passes too fast', 900, 990, True), ('busy ones too fast', 1000, 900, True), ('the original\'s pace', 1000, 995, False)):
        got = judge([({'even'}, passes(1000, even)), ({'busy'}, passes(1000, busy))], f)
        if not got[0] or ('FASTER' in got[2]) != fast:
            bad.append('designstep_speed: %s: %s' % (what, got[2]))

    def slow(q):                                         # both hooks take over 20,000 T each: the pass ends a frame late
        q['speed']['code'][0]['hex'] = '0100080B78B120FBC9'                               # LD BC,2048; DEC BC, LD A,B, OR C, JR NZ
    for what, change, plant, word, text in (
            ('the drawing left out', None, False, 'OK', 'at least'), ('a planted delay', None, True, 'OK', 'CAUGHT'),
            ('two slow hooks', slow, False, 'FAULT', 'under the floor'), ('no field', lambda q: q.pop('speed'), False, 'NOT READY', 'NOT READY'),
            ('a hook not timed', lambda q: q['speed']['pieces'][0]['at'].pop(), False, 'NOT READY', 'in no piece'),
            ('no word on the wait', lambda q: q['speed'].pop('wait'), False, 'NOT READY', 'where the game waits'),
            ('a hook that never comes back', lambda q: q['speed']['code'][0].update(hex='18FE'), False, 'CANNOT SAY', 'never came'),
            ('a piece on a HALT', lambda q: q['speed']['pieces'].append({'at': q['speed']['wait']['at'], 'entry': '0xB000'}), False, 'FAULT', 'is a HALT')):
        for step in ('speed', 'rough') if change is None else ('speed',):
            got = ask(step, change, plant)
            if got[0] != word or text not in got[1][-1][2]:
                bad.append('designstep_speed: %s (%s): %s %s' % (what, step, got[0], got[1][-1][2][:300]))
    return bad
