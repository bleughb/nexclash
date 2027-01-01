"""Stage 0 (PLAYBOOK): one command that does the mechanical part of a new game before any design work.

    python -m nexclash.survey GAME.z80 [--rzx R ...] [--stop N] [--frames N --keys K] [--full] [--whole-recording] [--no-plain] [--no-preview] [-o DIR]

Known engines return survey.md/json with recognition only; --full opts into all steps below.
A recording above LONG frames without --stop is replayed for its first FIRST_LOOK frames only (one line says so, with the
command for the whole recording: --whole-recording). An explicit --stop is never changed.
Writes DIR (default <game>_survey/ next to the snapshot): survey.md (one page: read it first),
survey.json (the raw numbers), preview.png (what each plot routine draws, per caller; tinted, not game colours), screens.png
(4 moments of play in the game's colours, from the analysis pass's own screens), screens2.png (nine further moments), <game>.nex
(the plain conversion). Steps:
  1. snapshot check (`inspect`), engine identification (engines.py detectors + identify),
  2. plain conversion with the tail placement of `convert` (48K: proven by the access analysis) and
     the simulated boot (nextboot.check),
  3. ONE pass over the recording(s) with three trackers: memory access + screen writers (`scan`),
     the interrupt handler (`isr`), and the plot routines (below),
  4. a preview pass for the top plot routines (`preview --plot`).
--no-plain / --no-preview (mass runs) skip step 2 and its replay / step 4 and both pictures; the default runs everything.
Runs under CPython or PyPy (same result); with no imaging library the pictures are skipped with a line saying so.
Plot routines: every screen write is put on the innermost CALL (or interrupt) that is running - a
shadow call stack, so a game that drops return addresses can blur it. While SP is a data pointer (an LD SP away from
the stack: POP / PUSH plotters) the routine that loaded it keeps the writes (at top level: the LD SP site).
Back buffer writers are named by the routine whose code makes the stores; a tile-code map read by a compositor is a lead line.
Per routine: screen bytes written, calls, callers seen, T-states per call (interrupts included),
the routines that call it, block-copy writes (LDIR / LDI / PUSH: a back buffer copy).
Coverage gate: every CALL to a top plot routine found in the 64K view (byte pattern CD/C4/.. nn,
so some can be data) against the callers the recording reached. A site in code that ran but not
reached = a path the recording missed: reported as an open call (tools/runner.py), not a stop.

Game-independent. Reuses memscan.Scanner / isrinfo.IsrTracker and their report() unchanged; this
module is no game's dependency (docs/records), so changing it re-verifies nothing.
"""
import argparse
import collections
import json
import os
import statistics
import sys

LONG, FIRST_LOOK = 20000, 15000        # frames: above LONG a recording without --stop gets the first FIRST_LOOK frames

CALLS = {0xCD} | {0xC4, 0xCC, 0xD4, 0xDC, 0xE4, 0xEC, 0xF4, 0xFC}
JPS = {0xC3} | {0xC2, 0xCA, 0xD2, 0xDA, 0xE2, 0xEA, 0xF2, 0xFA}
BLOCK = {(0xED, 0xB0): 'LDIR', (0xED, 0xB8): 'LDDR', (0xED, 0xA0): 'LDI', (0xED, 0xA8): 'LDD'}
PUSHES = {0xC5, 0xD5, 0xE5, 0xF5}
LDSP_FIRST = frozenset((0x31, 0xF9, 0xDD, 0xFD, 0xED))
MAX_FRAMES = 1024       # shadow stack: more CALLs open than this are return addresses the game dropped, the oldest go
CHAIN = 64              # the innermost routines kept with each RAM write (a longer chain is such a pile of dropped returns)
SP_SLACK = 64           # bytes: an LD SP that lands this near the stack in use (or above its oldest frame) is a stack move


def _loads_sp(m, pc):
    """LD SP,nn / LD SP,HL / LD SP,IX / LD SP,IY / LD SP,(nn) at pc."""
    op = m[pc]
    return op in (0x31, 0xF9) or (op in (0xDD, 0xFD) and m[(pc + 1) & 0xFFFF] == 0xF9) or (op == 0xED and m[(pc + 1) & 0xFFFF] == 0x7B)


def near_stack(sp, base, up):
    """Is sp the stack in use: up to SP_SLACK below base (pushes), or up to `up` above it (the frames' own SPs), modulo 64K?"""
    d = (sp - base) & 0xFFFF
    return d <= up or d >= 0x10000 - SP_SLACK


class PlotTracker:
    """Shadow call stack; screen writes per innermost routine; calls, callers, T per call."""

    def __init__(self):
        self.normal_shown = False                          # the normal screen (bank 5) has been the displayed one
        self.sim = None
        self.stack = []                       # [target, ret, sp, caller_pc, t0]
        self.pending = None                   # (pc, target, sp) of a CALL about to run
        self.pix = collections.Counter()      # routine -> pixel bytes written (bitmap 0x4000-0x57FF)
        self.attr = collections.Counter()     # routine -> attribute bytes written
        self.stores = collections.defaultdict(collections.Counter)   # routine -> instruction -> screen bytes it wrote
        self.block = collections.Counter()    # routine -> screen bytes written by LDIR/LDI/PUSH...
        self.blockpix = collections.Counter() # the same, pixel bytes only (the share of pixel_bytes: attributes never count)
        self.scrollpix = collections.Counter()  # block-moved pixel bytes whose source is the screen too: an in-place scroll (A179)
        self.calls = collections.defaultdict(collections.Counter)    # target -> caller pc -> calls
        self.parents = collections.defaultdict(collections.Counter)  # target -> enclosing routine -> calls
        self.tcost = collections.defaultdict(list)                   # target -> T per call (sampled)
        self.frames_active = collections.defaultdict(set)
        self.src = collections.defaultdict(collections.Counter)      # screen-writing routine -> 64-byte granule -> data reads
        self.ram = collections.defaultdict(collections.Counter)      # 64-byte RAM granule -> (chain, store pc) -> bytes (back buffers)
        self.frame = 0
        self.pixframe = collections.Counter()  # frame -> pixel bytes written (figure_activity)
        self.rompix = 0                       # pixel bytes written by ROM code (PRINT, PLOT, DRAW)
        self.T = 0                            # own T-state count (the replay resets its counter per frame)
        self.ldsp = None                      # (pc, SP before) of an LD SP about to run
        self.saved = {}                       # address -> the last SPs that LD (address),SP put there (often the operand of a
        # later LD SP,nn); several: an interrupt that draws too saves its own there and puts the first one back by LD (address),HL
        self.borrow = None                    # (frames kept, SP before, reach): SP is a data pointer; the frames are kept
        self.chain = ('top',)                 # the routines on the shadow stack, outermost first (back buffer writers' owner)
        self.moved = False                    # the shadow stack changed in this step
        self.sp_sites = set()                 # LD SP sites at top level that stand for a routine (no CALL was running)
        self.banks = collections.defaultdict(set)   # 128K: routine entry at 0xC000+ -> banks it was entered in
        self.cbanks = collections.defaultdict(set)  # ... CALL site -> banks (kept apart: the same address is other code there)
        self.sbanks = collections.defaultdict(set)  # ... store instruction -> banks
        self.batch = {}                       # 64-byte RAM granule -> [Counter of its writes since it was last read, its readers]
        self.fed = collections.defaultdict(dict)    # screen writer -> granule -> [Counter of the writes it read, frames (a few)]
        self.ret = None                       # a RET that ran while SP was a data pointer: (its pc, frames on the shadow stack)
        self.disp = None                      # the routine such a RET jumped to: it owns the writes until the next one
        self.dispatched = collections.Counter()     # RET pc -> jumps
        self.shadow_shown = False             # 128K: bank 7 has been the displayed one (surveyclash reads it)
        self.unshown = {}                     # 128K: stores at 0xC000-0xDAFF into bank 7 since it was last on show (_hidden)
        self.unshown_writers = collections.Counter()    # routine -> such bytes that never reached the display

    def on_sim(self, sim):
        self.sim = sim
        self.stack, self.pending, self.ldsp, self.borrow, self.chain, self.moved = [], None, None, None, ('top',), False

    def on_frame(self, n):
        self.frame = n
        if self.unshown or not self.shadow_shown:
            if self.sim is not None and getattr(self.sim.memory, 'o7ffd', 0) & 8:
                self.shadow_shown = True
                self._showed()

    def on_out(self, pc, port, value, mem):
        if value & 8 and port & 0x8002 == 0 and not getattr(mem, 'o7ffd', 32) & 32:      # 7FFD: bank 7 goes on show now
            self.shadow_shown = True
            self._showed()

    def _hidden(self, a, r, pc, mem):
        """A store into bank 7 while bank 5 is on show: a picture only if the game shows bank 7 later. Until then it may be anything a
        128K game keeps there (a sound driver's channels: The Untouchables' came out as its busiest plotter)."""
        op = mem[pc]
        kind = 0
        if op in PUSHES or (op == 0xED and (0xED, mem[(pc + 1) & 0xFFFF]) in BLOCK):
            R = self.sim.registers if op == 0xED and self.sim is not None else None
            kind = 2 if R is not None and 0x4000 <= (R[6] << 8 | R[7]) < 0x5800 else 1
        k = (r, pc, a < 0x5800, kind, self.frame, a >> 6, self.chain)
        self.unshown[k] = self.unshown.get(k, 0) + 1

    def _showed(self):
        """Bank 7 is on show now: what was stored there since the last time was drawing."""
        for (r, pc, pixel, kind, frame, g, chain), n in self.unshown.items():
            (self.pix if pixel else self.attr)[r] += n
            self.stores[r][pc] += n
            self.frames_active[r].add(frame)
            if pixel:
                self.pixframe[frame] += n
                self.rompix += n * (pc < 0x4000)
            if kind:
                self.block[r] += n
                if pixel:
                    (self.scrollpix if kind == 2 else self.blockpix)[r] += n
        self.unshown.clear()

    def finish(self):
        """The end of the run: bank 7 stores that were never on show are writes to the game's own memory."""
        if self.sim is not None and getattr(self.sim.memory, 'o7ffd', 0) & 8:
            self._showed()
        for (r, pc, pixel, kind, frame, g, chain), n in self.unshown.items():
            self.unshown_writers[r] += n
            self.ram[(0x8000 >> 6) + g][chain, pc] += n
        self.unshown.clear()

    def on_interrupt(self, sim, prev_pc):
        R = sim.registers                     # R[24] = where it returns (as isrinfo / drawcost)
        self._push(['ISR', R[24], R[12], R[24], self.T])
        self.chain = tuple(f[0] for f in self.stack[-CHAIN:])

    def _push(self, frame):
        """A game that POPs its return address and jumps on (a table after the CALL) leaves one frame for ever at each such CALL.
        The pile grew without limit, and every RAM write kept a copy of it."""
        st = self.stack
        st.append(frame)
        if len(st) > MAX_FRAMES:
            n = MAX_FRAMES // 2
            del st[:n]
            if self.borrow is not None:
                self.borrow = (max(0, self.borrow[0] - n),) + self.borrow[1:]

    def _sp_loaded(self, pc, old, sp):
        """An LD SP ran (old -> sp). Away from the stack in use, SP is a data pointer (a plotter that POPs its graphic or
        PUSHes rows): the routine running keeps the writes until SP comes back, instead of every frame being dropped as
        unwound and the stores landing on 'top'. With no routine running, the LD SP site stands for one. Back near the
        stack: the borrow ends."""
        st = self.stack
        if self.saved and (len(st) == 1 and st[0][1] is None or not st and self.borrow is None) and self._restores(pc, sp):
            # SP comes back from where the game had saved it: the exit of a drawer that fed itself through SP, reached by a jump.
            # Never a drawer itself, also when the run began inside the drawer and no borrow is open. (With routines on the shadow
            # stack the borrow's own end decides: an interrupt handler with a stack of its own restores SP in the middle of a drawer.)
            self.borrow = None
            if st:
                del st[:]
                self.moved = True
            return
        if self.borrow is not None:
            keep, base, up = self.borrow
            if near_stack(sp, base, up):
                self.borrow = None
                if keep and st and st[0][1] is None:      # the stand-in frame of an LD SP at top level
                    del st[:]
                    self.moved = True
            return
        up = max([(f[2] - old) & 0xFFFF for f in st] + [0]) + SP_SLACK
        if near_stack(sp, old, up):
            return                                         # a stack move (a reset or a switch): the frames unwind as before
        if not st:
            st.append([pc, None, sp, pc, self.T])
            self.sp_sites.add(pc)
            self.moved = True
        self.borrow = (len(st), old, up)

    def _restores(self, pc, sp):
        """Did the LD SP at pc load what an LD (nn),SP saved, from the place it was saved in?"""
        m = self.sim.memory
        op, nn = m[pc], (pc + 1) & 0xFFFF
        if op == 0xED:                                     # LD SP,(nn)
            nn = m[(pc + 2) & 0xFFFF] | m[(pc + 3) & 0xFFFF] << 8
        return op in (0x31, 0xED) and sp in self.saved.get(nn, ())

    def _pop(self, pc, sp, R):
        st = self.stack
        keep = self.borrow[0] if self.borrow is not None else 0
        while len(st) > keep and sp > st[-1][2]:          # unwound some other way: drop the frame
            st.pop()
        if len(st) > keep and sp == st[-1][2] and (pc == st[-1][1] or (st[-1][0] == 'ISR' and pc == (st[-1][1] + 1) & 0xFFFF)):
            # an interrupt taken at a HALT returns to the instruction after it
            f = st.pop()
            self.moved = True
            if f[0] != 'ISR':
                c = self.tcost[f[0]]
                if len(c) < 4000:
                    c.append(self.T - f[4])

    def before(self, pc):
        R = self.sim.registers
        sp = R[12]
        depth = len(self.stack)
        if self.ldsp is not None:
            self._sp_loaded(self.ldsp[0], self.ldsp[1], sp)
            self.ldsp = None
        p = self.pending
        if p is not None:
            self.pending = None
            if pc == p[1] and sp == (p[2] - 2) & 0xFFFF:
                st = self.stack
                if self.borrow is not None and len(st) == 1 and st[0][1] is None:
                    # A CALL through the SP an LD SP at top level loaded: a return address went where "the data" would
                    # be, so that LD SP set up the game's stack (its start-up code) and reads no graphic. Without this the
                    # stand-in frame stayed for the whole run and owned every write made outside a CALL.
                    del st[:]                              # (it stays in sp_sites: what it drew before this is a row)
                    self.borrow = None
                if pc >= 0xC000 or p[0] >= 0xC000:
                    b = getattr(self.sim.memory, 'o7ffd', None)
                    if b is not None:
                        if pc >= 0xC000:
                            self.banks[pc].add(b & 7)
                        if p[0] >= 0xC000:
                            self.cbanks[p[0]].add(b & 7)
                parent = self.stack[-1][0] if self.stack else 'top'
                self.calls[p[1]][p[0]] += 1
                self.parents[p[1]][parent] += 1
                self._push([p[1], (p[0] + 3) & 0xFFFF, p[2], p[0], self.T])
                self.moved = True
                # The entry instruction can itself CALL (R-Type: 8979 -> 8842).
                # Track it too, or its writes get charged to the outer routine.
        if self.stack:
            self._pop(pc, sp, R)
        m = self.sim.memory
        op = m[pc]
        if self.ret is not None:
            at, frames, was = self.ret
            self.ret = None
            if self.borrow is not None and sp == (was + 2) & 0xFFFF and len(self.stack) >= frames:
                # A RET taken with SP in data and no frame to return from: the "return address" is an entry of a list
                # (a display list: each entry the address of a drawing routine, its operands behind it). No CALL runs, so
                # without this every such routine's stores went to the one CALL around the loop.
                self.disp = pc
                self.dispatched[at] += 1
                self.calls[pc][at] += 1
                self.parents[pc][self.stack[-1][0] if self.stack else 'top'] += 1
                b = getattr(m, 'o7ffd', None)
                if b is not None and pc >= 0xC000:
                    self.banks[pc].add(b & 7)
        if self.borrow is None:
            self.disp = None
        elif op in RETS:
            self.ret = (pc, len(self.stack), sp)
        if op in CALLS:
            self.pending = (pc, m[(pc + 1) & 0xFFFF] | m[(pc + 2) & 0xFFFF] << 8, sp)
        elif op in LDSP_FIRST and _loads_sp(m, pc):
            self.ldsp = (pc, sp)
        elif op == 0xED and m[(pc + 1) & 0xFFFF] == 0x73:   # LD (nn),SP
            nn = m[(pc + 2) & 0xFFFF] | m[(pc + 3) & 0xFFFF] << 8
            old = self.saved.get(nn, ())
            if sp not in old:
                self.saved[nn] = (sp,) + old[:7]
        if len(self.stack) != depth or self.moved:      # a frame came or went (one pop and one push leave the depth)
            self.chain, self.moved = tuple(f[0] for f in self.stack[-CHAIN:]) or ('top',), False

    def after(self, pc, dt):
        self.T += dt

    def on_read(self, a, pc, mem):
        if a < 0x5B00 or pc <= a <= pc + 3 or not self.stack:      # ROM, the screen, the instruction's own bytes
            return
        r = self.stack[-1][0]
        if self.disp is not None and self.borrow is not None and r != 'ISR':
            r = self.disp
        if r in self.frames_active and not -64 < a - self.sim.registers[12] < 64:   # screen writers; not the stack
            g = a >> 6
            self.src[r][g] += 1
            b = self.batch.get(g)
            if b is not None and r not in b[1]:                # it reads what was written there since the last time
                b[1].add(r)
                x = self.fed[r].setdefault(g, [collections.Counter(), set()])
                x[0].update(b[0])
                if len(x[1]) < BUFFER_FRAMES:
                    x[1].add(self.frame)

    def on_write(self, a, v, pc, mem):
        o = getattr(mem, 'o7ffd', 0)
        if not o & 8:
            self.normal_shown = True
        if 0x4000 <= a < 0x5B00:
            if not self.normal_shown:                      # 7FFD bit 3 set from the start: the game shows bank 7 and has
                return                                     # never shown bank 5, so this is its own RAM (La Abadia del Crimen)
        elif a >= 0xC000 and o & 7 == 7 and a < 0xDB00:
            a -= 0x8000                                    # shadow screen (bank 7) seen at 0xC000
            if not o & 8:
                r = self.stack[-1][0] if self.stack else 'top'
                self._hidden(a, self.disp if self.disp is not None and self.borrow is not None and r != 'ISR' else r, pc, mem)
                return
            self.shadow_shown = True
            if self.unshown:
                self._showed()
        else:
            if a >= 0x5B00:                                # RAM: who writes what a copier later copies (back_buffer_writers),
                self.ram[a >> 6][self.chain, pc] += 1      # with the store's address: the code that owns it (buffer_owners)
                if pc >= 0xC000 and hasattr(mem, 'o7ffd'):
                    self.sbanks[pc].add(o & 7)
                b = self.batch.get(a >> 6)
                if b is None or b[1]:                          # the first write after a read opens a new batch
                    b = self.batch[a >> 6] = [collections.Counter(), set()]
                b[0][self.chain, pc] += 1
            return
        r = self.stack[-1][0] if self.stack else 'top'
        if self.disp is not None and self.borrow is not None and r != 'ISR':
            r = self.disp                                  # reached by RET through a list: it draws, not the CALL around it
        (self.pix if a < 0x5800 else self.attr)[r] += 1
        self.stores[r][pc] += 1
        if a < 0x5800:
            self.pixframe[self.frame] += 1
            self.rompix += pc < 0x4000
        self.frames_active[r].add(self.frame)
        op = mem[pc]
        if op in PUSHES or (op == 0xED and (0xED, mem[(pc + 1) & 0xFFFF]) in BLOCK):
            self.block[r] += 1
            if a < 0x5800:
                R = self.sim.registers if op == 0xED and self.sim is not None else None
                if R is not None and 0x4000 <= (R[6] << 8 | R[7]) < 0x5800:
                    self.scrollpix[r] += 1     # LDIR / LDI from the screen to the screen (DE = HL-1 ...): a scroll, no buffer
                else:
                    self.blockpix[r] += 1


BUFFER_FRAMES = 4        # frames in which a copier must find new content in a RAM block before that is a back buffer
RETS = frozenset([0xC9] + [0xC0 + 8 * k for k in range(8)])
ELSEWHERE = 0.9          # share of a row's stores outside its own code from which the code's role says nothing about them


def judge_stores(mem, info, stores, entries, is128=False):
    """A row of the writers table is the CALL running at the write, which need not be the code that draws (frames left by
    dropped return addresses, computed jumps). -> info['store_pcs'] (the busiest store instructions); when nearly all the
    stores are outside the routine's own code, its role is 'unknown' and the basis says where they are."""
    from . import codescan
    a = info['routine']
    info['store_pcs'] = [[pc, n] for pc, n in sorted(stores.items(), key=lambda kv: (-kv[1], kv[0]))[:4]]
    if not isinstance(a, int) or a < 0x4000 or not stores:
        return info
    own = {x for x, _ in codescan.walk(mem, a, limit=4000, span=0x2000)}
    top = 0xC000 if is128 else 0x10000                  # 128K: banked code is not in the 64K view judged here
    out = {pc: n for pc, n in stores.items() if 0x4000 <= pc < top and pc not in own}
    if a < top and sum(out.values()) > ELSEWHERE * sum(stores.values()):
        pc = max(sorted(out), key=out.get)
        by = code_owner(pc, (a,), sorted(e for e in entries if isinstance(e, int)))
        info['stores_elsewhere'] = True
        info['role'] = 'unknown'
        info['role_basis'] = ('its own code (branches followed, not computed jumps) holds none of the stores counted here: '
                              'the busiest is at 0x%04X%s, so this row is the CALL running, not the drawer; read there' % (
                                  pc, ' (in the code from 0x%04X)' % by if by != a else ''))
    return info


def stores_line(routines):
    """survey.md: the store instructions of each row of the writers table (where to read)."""
    rows = ['%s: %s' % (_h(r['routine']), ', '.join('0x%04X x%d' % tuple(x) for x in r['store_pcs']))
            for r in routines if r.get('store_pcs')]
    return ['Store instructions by row (the code that writes the screen; a row\'s routine is only the CALL running): %s.'
            % '; '.join(rows)] if rows else []


class Multi:
    """Fan the simrun hooks out to several trackers (one pass instead of one per command)."""

    def __init__(self, *ts):
        # Fixed-arity fan-out: a generated function that calls each tracker directly (no *args tuple and no list per call;
        # these run for every instruction and memory access). Same calls, same order, results unused.
        arity = {'on_sim': 1, 'before': 1, 'after': 2, 'on_read': 3, 'on_write': 4, 'on_interrupt': 2, 'on_frame': 1, 'on_out': 4}
        for name, k in arity.items():
            fs = [getattr(t, name) for t in ts if hasattr(t, name)]
            if fs:
                args = ','.join('a%d' % i for i in range(k))
                src = 'def f(%s):' % args + chr(10) + ''.join('    f%d(%s)' % (j, args) + chr(10) for j in range(len(fs)))
                ns = {'f%d' % j: f for j, f in enumerate(fs)}
                exec(src, ns)
                setattr(self, name, ns['f'])


class FrameLine:
    """Progress only (no result reads it): `survey: frame N of M` every 1,000 frames of a replay of 3,000 or more, for tools/run_logged.py."""

    def __init__(self, total, log):
        self.total, self.log = total, log

    def on_frame(self, n):
        if self.total >= 3000 and n and n % 1000 == 0:
            self.log('survey: frame %d of %d' % (n, self.total))


def _code_ran_near(flags, addr, is128):
    from .memscan import EXEC
    # 48K has one flat address space. On 128K only the fixed memory is unambiguous here.
    limit = 0xC000 if is128 else 0x10000
    return any(f & EXEC for f in flags[max(0, addr - 24):min(limit, addr + 24)])


def static_sites(mem, target, ran):
    """CALL / JP byte patterns to `target` in the 64K view; ran(addr) = code ran near it."""
    lo, hi = target & 0xFF, target >> 8
    out = []
    for a in range(0x4000, 0xFFFE):
        if mem[a + 1] == lo and mem[a + 2] == hi:
            op = mem[a]
            if op in CALLS or op in JPS:
                out.append((a, 'CALL' if op in CALLS else 'JP', ran(a)))
    return out


def _spans(counter, top=3):
    """64-byte granules -> the largest contiguous spans [(lo, hi, reads)]."""
    out, cur = [], None
    floor = max(counter.values(), default=0) / 20          # a routine left on the shadow stack reads everything a little
    for g in sorted(g for g in counter if counter[g] >= floor):
        if cur and g == cur[1] + 1:
            cur[1], cur[2] = g, cur[2] + counter[g]
        else:
            cur = [g, g, counter[g]]
            out.append(cur)
    return [(lo << 6, (hi << 6) + 63, n) for lo, hi, n in sorted(out, key=lambda c: -c[2])[:top]]


def figure_activity(pixframe, n, window=50, busy=24, need=4):
    """Does the run show moving figures? -> {'verdict': 'likely' | 'unclear' | 'none seen', 'live': share of seconds,
    'still': longest still stretch in seconds, 'seconds': seconds judged}.
    A figure that moves is erased and redrawn again and again: pixel memory is rewritten in several frames of every
    second, for long stretches. A text adventure or a game of still pictures writes in bursts (a picture, a page of
    text) with long still periods between, and a typed letter or a cursor is only 8 bytes. So a second is LIVE when
    `need` of its `window` frames each write `busy` pixel bytes or more. Deliberately cautious: 'none seen' needs 20
    seconds of recording and under 15% live; anything between that and 50% is 'unclear' - a recording that waits at
    a menu looks the same, and a wrong 'not suitable' costs more than a look at the game."""
    secs = n // window
    live = still = run = 0
    for w in range(secs):
        k = sum(1 for f in range(w * window, (w + 1) * window) if pixframe.get(f, 0) >= busy)
        if k >= need:
            live, run = live + 1, 0
        else:
            run += 1
            still = max(still, run)
    share = live / secs if secs else 0.0
    verdict = 'likely' if secs and share >= 0.5 else 'none seen' if secs >= 20 and share < 0.15 else 'unclear'
    return {'verdict': verdict, 'live': round(share, 3), 'still': still, 'seconds': secs}


COPIER_SHARE = 0.6       # one copier writes this share of the pixel bytes or more: the redraw rate is the copied view


def lead_copier(routines):
    """-> (routine, share of the pixel bytes) of the top pixel writer when it is a copier (its role) writing COPIER_SHARE or
    more of them, else None."""
    ints = [r for r in routines if isinstance(r['routine'], int)]
    tot = sum(r['pixel_bytes'] for r in ints) or 1
    lead = max(ints, key=lambda r: r['pixel_bytes'], default=None)
    if lead and 'copier' in (lead.get('role') or '') and lead['pixel_bytes'] >= COPIER_SHARE * tot:
        return lead['routine'], lead['pixel_bytes'] / tot
    return None


def figure_line(fa, rom_share, recorded, copier=None):
    """The survey's "Moving figures" finding from figure_activity()'s result: a WARNING, never a decision. copier: lead_copier()'s
    (routine, share): the redraw rate then counts the copied view, moving figures or not, so 'likely' says so."""
    basis = ('pixel memory was redrawn through %d%% of the %d seconds analysed (4+ frames a second with 24+ pixel '
             'bytes each), longest still stretch %d s' % (100 * fa['live'], fa['seconds'], fa['still']))
    if rom_share >= 0.25:
        basis += '; %d%% of the pixel bytes were written by ROM code (PRINT / PLOT)' % (100 * rom_share)
    if copier and fa['verdict'] == 'likely':
        basis += ('; the redraw rate alone: %s copies %d%% of the pixel bytes, so it counts the view being copied whether or '
                  'not figures move in it (a wireframe or scrolling view reads the same): find the figures in preview.png' % (
                      _h(copier[0]), 100 * copier[1]))
    look = ('Look at preview.png and at the game itself BEFORE any design work. No figure moves in play (a text '
            'adventure, still pictures): there is nothing to turn into sprites, which alone is no reason to drop the game - '
            'take the smoothness route (docs/stages/A0.md step 3), say so with this line in games/<game>.md and tell the '
            'user. The same numbers come from a recording that waits at a menu or title, and from short recordings: then '
            'ask for a recording of play.')
    if fa['verdict'] == 'likely':
        return '- Moving figures: likely. Basis: %s.' % basis
    if fa['verdict'] == 'none seen' and recorded:
        return '- Moving figures: WARNING - none seen in this recording. Basis: %s. %s' % (basis, look)
    return '- Moving figures: unclear%s. Basis: %s. %s' % ('' if recorded else ' (a free run, not a recording of play)',
                                                             basis, look)


WALKS = 0.12            # share of the seconds in which something small walks: figures move (18 of 19 sprite games: 0.14 and more)
FEW = 0.1               # at most this share, and a view that seldom moves: text, menus, still pictures, one pointer


def walk_verdict(fa, w):
    """figure_activity()'s verdict checked against the pictures (nexclash.walkers): the redraw rate alone takes typed text and still
    pictures for figures, and misses a figure that walks now and then. fa changes: 'verdict', 'walks', and 'redraw_verdict' when they differ.
    -> what to add to the line."""
    fa['walks'] = w
    share, was = w['walk_seconds'] / max(1, w['seconds']), fa['verdict']
    seen = 'the pictures: something small walks in %d of %d seconds' % (w['walk_seconds'], w['seconds'])
    if w['seconds'] < 20:
        return ''
    if was != 'likely' and share >= WALKS:
        fa['verdict'] = 'likely'
    elif was == 'likely' and share <= FEW and w['view_share'] < .1:
        fa['verdict'] = 'unclear'
        seen += ' and the view as a whole seldom changes: typed text, a menu, still pictures or one pointer redraw as often as figures do'
    elif was == 'none seen' and w['walks']:
        fa['verdict'] = 'unclear'
    if fa['verdict'] != was:
        fa['redraw_verdict'] = was
    return seen


def masked_draws(see):
    """A copy of the `see` counts in which the second half of a masked draw is no see-through figure: a drawer that clears ink with a mask
    and XORs or ORs the picture in with the next store shows a solid figure, though that store alone 'inverts' what lies there."""
    out = {k: dict(v) for k, v in (see or {}).items()}
    masks = [(int(k), v['draws']) for k, v in out.items() if v.get('kind') == 'orand' and v.get('clears', 0) * 100 >= 15 * v.get('draws', 0) > 0]
    for k, v in out.items():
        if any(0 < int(k) - a <= 32 and abs(n - v.get('draws', 0)) * 10 <= n or          # ... or a rare special case beside it
               abs(int(k) - a) <= 96 and v.get('draws', 0) * 20 <= n for a, n in masks):
            v.update(inverts=0, keeps=0)
    return out


MOSTLY_ON = 0.5          # interrupts accepted in fewer than half the frames: they are mostly off


def interrupts_off_line(count, n):
    """The survey's WARNING when interrupts were accepted in fewer than half the frames (none at all has its own Pacing line)."""
    return ('- WARNING: interrupts mostly off: %d accepted in %d frames (%.1f%%). The frame interrupt does not pace this game, so '
            'its speed is its own code\'s run time: hook time slows it directly, and no interrupt count can measure its pace. B2 '
            'measures pace per game pass: `- Pace pass: 0xADDR` in the notes names code it runs once a pass (card '
            'detect.pacing-structure); A1 names the risk.' % (count, n, 100.0 * count / max(1, n)))


SIZE_CLASSES = ((8, 'one cell or glyph a call (a printer or a cell plotter?)'), (256, 'figure-sized writes (a plotter?)'),
                (2048, 'a strip or panel a call (a scroller, a panel or a large figure?)'),
                (1 << 30, 'screen-sized writes a call (a copier or a clear?)'))


def unknown_lead(r, spans=()):
    """The role basis of a pixel writer no code signature matched: still no role, but a lead from its own counts, the
    pixel bytes it writes a call (sized as a cell, a figure, a strip or the screen) and the data it reads most."""
    per = r['pixel_bytes'] / max(1, r.get('calls') or 0)
    size = next(t for lim, t in SIZE_CLASSES if per <= lim)
    lead = 'no role signature matched (read the code); lead from the counts: %d pixel bytes a call, %s' % (per, size)
    if spans:
        lead += ', reads most from 0x%04X-0x%04X' % spans[0][:2]
    return lead


def block_pixel_bytes(r):
    """Pixel bytes a routine wrote by block copy (LDIR / LDI / PUSH): at most its pixel_bytes. Older survey.json files count
    attribute bytes too (a copier of pixels and attributes read over 100%%), so their figure is capped."""
    return min(r.get('block_copy_pixel_bytes', r.get('block_copy_bytes', 0)), r['pixel_bytes'])


def findings(pt, it, n, routines):
    """Derived from the counts (no disassembly): rendering model, pacing, roles. -> (lines, dict).
    Heuristics: each line says what it rests on; check before relying on it (PLAYBOOK 2)."""
    out, js = [], {}
    ints = [r for r in routines if isinstance(r['routine'], int)]
    tot = sum(pt.pix.values()) or 1
    lead = max(ints, key=lambda r: r['pixel_bytes'], default=None)
    if lead and lead['pixel_bytes']:
        share, per = lead['pixel_bytes'] / tot, lead['pixel_bytes'] / max(1, lead['calls'])
        blk = block_pixel_bytes(lead)
        if share >= 0.6 and blk >= 0.6 * lead['pixel_bytes']:
            js['model'] = 'back buffer, block copy to the screen'
        elif share >= 0.6 and lead.get('scroll_pixel_bytes', 0) >= 0.6 * lead['pixel_bytes']:
            js['model'] = 'in-place scroll: the screen moved by block copies within the screen (no back buffer)'
        elif share >= 0.6 and 7.5 <= per <= 8.5:
            js['model'] = 'cell copier (8 pixel bytes per call): figures are composed off screen, as cells or in a buffer'
        elif share >= 0.6:
            js['model'] = 'one routine draws most pixels (%d bytes per call): a copier, or the only plotter' % per
        else:
            js['model'] = 'several routines draw to the screen directly'
        out.append('- Rendering model: %s. Basis: %s writes %d%% of the pixel bytes, %d%% of them by block copy.'
                   % (js['model'], _h(lead['routine']), 100 * share, 100 * blk / lead['pixel_bytes']))
        if share >= 0.6:
            if lead.get('role') in (None, 'unknown') and not lead.get('stores_elsewhere') and blk >= 0.6 * lead['pixel_bytes']:
                lead['role'], lead['role_basis'] = 'screen copier', 'most pixel bytes, by block copy'
            js['sources'] = {}
            for r in [lead['routine']] + [int(k) for k in lead['called_from_routines'] if k.isdigit()]:
                sp = _spans(pt.src.get(r, {}))
                if sp:
                    js['sources'][str(r)] = [[lo, hi, c] for lo, hi, c in sp]
                    out.append('  - %s reads its data from %s: the buffer / cell map / graphics it copies. Next: '
                               '`scan --range LO-HI --writers` on the largest (who composes it), not the preview below.'
                               % (_h(r), ', '.join('0x%04X-0x%04X (x%d)' % x for x in sp)))
    out += back_buffer_writers(pt, routines, js)
    for r in ints:
        if 'role' not in r:                           # no code signature was read (codescan.classify): never a guess
            r['role'] = 'attribute writer' if not r['pixel_bytes'] and r['attr_bytes'] else 'unknown'
        if r['role'] == 'unknown' and r['pixel_bytes'] and not r.get('stores_elsewhere'):
            r['role_basis'] = unknown_lead(r, _spans(pt.src.get(r['routine'], {}), top=1))
        if r['T_max'] and r['T_max'] > 20 * 69888:
            if r.get('beeper'):                       # it plays a sound while it draws: long calls, no main loop
                r['role'], r['role_basis'] = 'unknown', 'beeper: toggles the speaker; a blocking sound effect, not the main loop'
                out.append('- %s: T max %d is over 20 frames and its code toggles the speaker: a blocking sound effect (with '
                           'whatever it draws), not the main loop.' % (_h(r['routine']), r['T_max']))
                continue
            r['role'], r['role_basis'] = 'main loop (attribution blurred)', 'T max over 20 frames'
            out.append('- %s: T max %d is over 20 frames - the main loop or a wait inside it; its row is the '
                       'shadow call stack blurring (check with `cost --at`), not a plotter.' % (_h(r['routine']), r['T_max']))
    named = [r for r in ints if r['routine'] >= 0x4000]
    if named:
        out.append('- Roles from code signatures (nexclash.codescan; leads for the A1 `Routine` lines, which cite the instruction '
                   'that shows the role; "unknown" = no signature matched, read the code): %s.' % '; '.join(
                       '%s %s (%s)' % (_h(r['routine']), r['role'], r.get('role_basis', 'from the counts')) for r in named))
    js['interrupts_accepted'] = it.count
    js['interrupts_mostly_off'] = it.count < MOSTLY_ON * n
    if 0 < it.count < MOSTLY_ON * n:
        out.append(interrupts_off_line(it.count, n))
    if it.count == 0:
        js['pacing'] = 'no interrupts'
        out.append('- Pacing: no interrupt was accepted in %d frames: the game runs with interrupts off, so nothing '
                   'syncs it to the frame and hook time changes game speed (PLAYBOOK 4 "no frame sync"; card '
                   'detect.pacing-structure).' % n)
    else:
        js['pacing'] = 'interrupts on'
        out.append('- Pacing: %d interrupts accepted in %d frames (handler below). Whether the game waits for '
                   'them (HALT / flag) is card detect.pacing-structure.' % (it.count, n))
    return out, js


def code_findings(mem, sc, smc, is128, js):
    """Lines from the code the recording ran (nexclash.codescan): R register use, stack unwinding, beam-chase delays and
    self-modifying writes. js gets 'code' with the same facts. Each line says what a hook must do about it."""
    from . import codescan
    from .memscan import EXEC
    from . import memscan
    top = 0xC000 if is128 else 0x10000
    gone = {i for lo, hi in js.get('replaced_code') or [] for i in range(lo, hi + 1)}   # no longer the code that ran
    ran = lambda a: 0x4000 <= a < top and bool(sc.flags[a] & EXEC) and a not in gone
    code = [a for a in range(0x4000, top) if sc.flags[a] & EXEC and a not in gone]
    out, c = [], {}
    lab = lambda s: '%s-%s' % (memscan._label(s[0], is128), memscan._label(s[1], is128))
    over = js.get('overlaid_code') or []
    alone = [s for s in js.get('replaced_code') or [] if not any(lo <= s[0] and s[1] <= hi for lo, hi in over)]
    if alone:                                               # (inside an overlay: the other program's code, said below)
        out.append('- Replaced code: %d byte(s) of code that ran were overwritten later and never ran again (%s): start-up '
                   'code under a table the game builds later, a loader, an unpacker. The memory there is not that code any '
                   'more: the static readers of this survey (coverage, self-modifying code, R, delays) leave these bytes out, '
                   'and a routine or LD SP site named there ran once at the start.' % (
                       sum(hi - lo + 1 for lo, hi in alone), ', '.join(lab(s) for s in alone[:6])))
    if js.get('overlaid_code'):
        inside = [r['routine'] for r in js.get('routines') or [] if isinstance(r.get('routine'), int)
                  and any(lo <= r['routine'] <= hi for lo, hi in js['overlaid_code'])]
        out.append('- Code overlay: %s was overwritten in a block and ran again afterwards: code is copied in there when it is '
                   'needed, and at other times these addresses hold something else (another program\'s code, or data). An address '
                   'there names a routine only together with the part of the game: %s. A hook there is erased by the '
                   'copy unless it is planted in the copy\'s source too; read the code at the frame the row drew in.' % (
                       ', '.join(lab(s) for s in js['overlaid_code'][:6]),
                       'the rows %s below can each be more than one routine' % ', '.join(_h(r) for r in inside[:8]) if inside
                       else 'no row of the table lies there'))
    ldar = [a for a in code if mem[a] == 0xED and mem[(a + 1) & 0xFFFF] == 0x5F]
    ldra = [a for a in code if mem[a] == 0xED and mem[(a + 1) & 0xFFFF] == 0x4F]
    uses = {a: codescan.r_use(mem, a) for a in ldar}
    c['r'] = {'reads': {str(a): k for a, k in uses.items()}, 'writes': ldra}
    if ldar or ldra:
        flags = [a for a, k in uses.items() if k == 'flag']
        line = '- R register: LD A,R ran at %s; LD R,A at %s.' % (
            ', '.join('%s %s' % (_h(a), k) for a, k in sorted(uses.items())[:8]) or 'no site', ', '.join(_h(a) for a in ldra[:6]) or 'no site')
        if flags:
            line += (' WARNING: a sign / bit-7 test follows LD A,R: R bit 7 is a flag the game (or its interrupt handler, by LD R,A) sets, '
                     'so it decides when the game moves on: hooks must keep R exactly (card patch.preserve-r) and never run LD R,A.')
        elif any(k == 'random' for k in uses.values()):
            line += ' AND n follows LD A,R: a random number; keep R where the replay must match (card patch.preserve-r).'
        elif uses and all(k == 'dead' for k in uses.values()) and not ldra:
            line += ' A is replaced before anything reads it after each LD A,R (dead): R does not steer play.'
        out.append(line)
    uw = codescan.unwinds(mem, code)
    c['unwinds'] = uw
    if uw:
        out.append('- Stack unwinding at %s: a loop drops return addresses until a compare passes, so the routines it leaves never '
                   'return. A hook inside them must jump in and jump out (JP, no CALL frame of its own), and a caller found by return '
                   'address can be wrong there (lesson stack-unwind-needs-jump-hooks).' % ', '.join(_h(a) for a in uw[:6]))
    dl = codescan.delays(mem, code)
    c['beam_delays'] = [[a, what, at] for a, what, at in dl]
    if dl:
        out.append('- Beam-chase delay: %s. A fixed wait placed before a screen fill or copy times the drawing against the beam: hook '
                   'time added before it moves the picture (tearing, flicker); measure with the pace tools and keep the wait the '
                   'original length (lesson beam-chase-delay-before-screen-copy).' % '; '.join(
                       'wait at %s, then %s at %s' % (_h(a), what, _h(at)) for a, what, at in dl[:4]))
    zp = codescan.printer_sites(mem, code)
    c['printer_port'] = zp
    if zp:
        out.append('- ZX Printer: port 0xFB is read or written at %s (a printer copy routine, or other hardware on that port). '
                   'The Next has no ZX Printer: see what the game offers there before the design keeps or drops it.'
                   % ', '.join(_h(a) for a in zp[:6]))
    sm = smc.census(mem, ran, top=0x10000) if smc is not None else []
    if is128:
        sm = [x for x in sm if x[0] < 0xC000]
    turns = {i for lo, hi in js.get('overlaid_code') or [] for i in range(lo, hi + 1)}
    both = sum(1 for x in sm if x[0] in turns)              # a block copied over code is an overlay, said above: not 700 switches
    sm = [x for x in sm if x[0] not in gone and x[0] not in turns
          and sc.late[x[0] + x[1]]]                         # written only before it ever ran: loaded or unpacked, not modified
    c['self_modifying'] = [list(x) for x in sm]
    if sm:
        nop = sum(1 for x in sm if x[3] == 'opcode')
        out.append('- Self-modifying code: %d byte(s) of instructions that ran were written during play, %d opcode (which '
                   'instruction runs: a switch planted over code) and %d operand (instruction+byte, opcode or operand, last writer): '
                   '%s. Callers that set a shared routine\'s operand (a graphic pointer, a height) before calling it '
                   'are part of what that routine draws: list them with the callers; a patch site there is rewritten by the game '
                   '(lesson check-patch-sites-for-self-modification).' % (len(sm), nop, len(sm) - nop, ', '.join(
                       '0x%04X+%d %s by 0x%04X' % (x[0], x[1], x[3], x[2]) for x in sm[:10]) + (
                       ', ... (all in survey.json `code`)' if len(sm) > 10 else '')))
    js['code'] = c
    return out


def bank_findings(pg, sc, snap, mem, js):
    """128K lines (nexclash.bank128): the screen banks (a 7FFD bit 3 double buffer, the shadow screen), 0xC000+ addresses
    where code ran in more than one bank (name them bankN:0xADDR), a snapshot saved mid bank swap. js gets 'banks'."""
    from . import bank128
    from .memscan import EXEC
    kind = bank128.screen_kind(pg)
    banks = getattr(mem, 'banks', None) or [snap.ram(-1)[k:k + 0x4000] for k in range(0, 0x20000, 0x4000)]
    multi = bank128.banked_code(sc.flags, banks, EXEC)
    sw = bank128.swap_state(snap)
    js['banks'] = {'screen': kind, 'banked_code': [[a, b] for a, b in multi[:200]], 'banked_code_count': len(multi),
                   'swap': {k: v for k, v in (sw or {}).items() if k != 'stack'}}
    out = [bank128.screen_line(kind)]
    if multi:
        out.append('- Banked code: %d address(es) at 0xC000+ ran different code in more than one bank (%s): a site, hook or '
                   'pace pass there names its bank (bankN:0xADDR), never the address alone.' % (len(multi), ', '.join(
                       '0x%04X in banks %s' % (a, '/'.join(map(str, b))) for a, b in multi[:4])))
    if sw and sw['why']:
        out.append('- Snapshot banks: %s (bank128.view(snap, BANK) is the normalised view).' % '; '.join(sw['why']))
    return [x for x in out if x]


def tail_hint(err, is128):
    """The plain step's addition when the converter found no place for the start-up tail: plain conversions stay
    without an alt ROM, a 48K engine build can use the tail restore. '' for any other failure."""
    if is128 or 'place for the start-up tail' not in str(err):
        return ''
    return ('. An engine build with an alt ROM can start it anyway: the tail restore (card patch.tail-restore, '
            'nexclash.tailplace.place) puts the tail\'s bytes back before the game starts')


TAIL_TRIES = 8               # places for the start-up tail tried against the whole recording


def tail_over_recording(rz, is128, mem, an, built, again, log=lambda s: None, scan=None):
    """The analysis saw the first frames of a longer recording, and the plain build's start-up tail lies where they left memory alone. Over every
    recording whole (wholescan): does the game use the bytes the tail overwrites (with the tail's own bytes there), or what it keeps in the
    printer buffer page, which NEXLOAD empties, before it writes them? A place that is used is marked as read in the access scan `an`
    and the build is made again. built: () -> convert()'s result; again: () -> plain()'s words. -> (words for the
    `Plain` line, plain()'s new words or None, [dict for survey.json])"""
    from . import wholescan as W
    scan, where, rows = scan or W.scan, None, []
    for k in range(TAIL_TRIES):
        at, tail = built()[1:3]
        page = bytearray(0x100)
        for i, v in enumerate(tail):
            if 0x5B00 <= at + i < 0x5C00:
                page[at + i - 0x5B00] = v
        places = [('the start-up tail', at, bytes(tail))]
        if not (an.get('plain_facts') or {}).get('pb_page_kept') and any(mem[0x5B00:0x5C00]):
            places.append(('the printer buffer page, which NEXLOAD empties:', 0x5B00, bytes(page)))
        used = []
        for r in rz:
            bs = [W.block(a, a + len(v) - 1, is128, values=v, name='%s 0x%04X-0x%04X' % (what, a, a + len(v) - 1)) for what, a, v in places]
            res = scan(r, bs, first=True, log=log)
            rows += [W.row(b, r, res) for b in bs]
            used += [(b, a) for b, (_, a, _) in zip(bs, places) if b.state == W.USED]
        if not used:
            seen = [x for x in rows if x['what'] == bs[0].name]
            return '; over the whole recording%s (%s frames): never read before it is written' % (
                's' * (len(rz) > 1), ', '.join('%d of %d' % (x['frames'], x['of']) for x in seen)), where, rows
        if k == TAIL_TRIES - 1:
            break
        log('survey: %s: another place for the start-up tail' % used[0][0])
        if an.get('rbw') is None:
            an['rbw'] = bytearray(0x10000)
        for b, a in used:
            for x in range(a, min(0xC000, a + max(len(b.cells), 128 << k if a == at else 0))):       # a wider step each time: tables and fonts are long
                an['rd'][x] = an['rbw'][x] = 1
        where = again()
    return '; WARNING: the game uses this place later in the recording (%s): give another with `--tail ADDR`' % used[0][0], where, rows


PARTS, PARTS_FRAMES = 16, 200_000      # a listed span the recording uses is looked at again in this many parts, on recordings up to so many frames


def spans_over_recording(rz, sc, is128, log=lambda s: None, scan=None):
    """The untouched spans the memory report lists as free, over every recording whole. One that is used or written later is not free; which of its
    parts still are is looked for once more. -> ({span: words for its line}, [dict for survey.json])"""
    from . import memscan, wholescan as W
    scan, words, rows = scan or W.scan, {}, []
    listed = [ab for r in memscan.default_ranges(is128) for ab in memscan.listed_spans(sc, r, is128)]

    def as_block(a, b):
        bank, lo = (None, a) if a < 0xC000 or not is128 else ((a - 0xC000) // 0x4000, 0xC000 + (a - 0xC000) % 0x4000)
        return W.block(lo, lo + b - a, is128, bank)

    def look(spans):
        """-> ({span: the first Block that is not free, or None}, how much was looked at)"""
        got, seen = dict.fromkeys(spans), []
        for r in rz if spans else ():
            bs = [as_block(*ab) for ab in spans]
            res = scan(r, bs, log=log)
            rows.extend(W.row(b, r, res) for b in bs)
            seen.append(W.said(res))
            for ab, b in zip(spans, bs):
                if b.state != W.FREE and (got[ab] is None or b.state == W.USED != got[ab].state):
                    got[ab] = b
        return got, ', '.join(seen)
    got, seen = look(listed)
    parts = {}
    for (a, b), x in got.items():
        if x is not None and b - a >= 31 and max(r['of'] for r in rows) <= PARTS_FRAMES:
            step = max(16, -(-(b - a + 1) // PARTS))
            parts[a, b] = [(k, min(b, k + step - 1)) for k in range(a, b + 1, step)]
    left = look([p for ps in parts.values() for p in ps])[0]
    for ab, x in got.items():
        if x is None:
            words[ab] = ' free in %s' % seen
            continue
        words[ab] = ' NOT FREE after the frames analysed: ' + str(x).split(': ', 1)[1]
        if ab in parts:
            free = []
            for p in parts[ab]:
                if left[p] is None:
                    if free and free[-1][1] == p[0] - 1:
                        free[-1] = free[-1][0], p[1]
                    else:
                        free.append(p)
            words[ab] += '; free in %s: %s' % (seen, ', '.join('%s-%s' % (memscan._label(a, is128), memscan._label(b, is128)) for a, b in free) or 'no part of it')
    return words, rows


def memory_notes(sc, n, stop, recorded, js):
    """What the scan's "untouched" list does and does not prove, and the printer buffer's own line. The scan counts
    reads, writes and execution alike, but only in the frames replayed; and 0x5B00-0x5BFF is special: NEXLOAD
    overwrites it before the game starts, so a game that reads it there needs keep_printer_buffer, which also takes
    0x5B00 away from the start-up tail (one blind add-a-game run found that by hand, 2026-12)."""
    from .memscan import READ, WRITE, EXEC
    out = ['- "untouched" below = never read, written or executed in the %d frames replayed%s. Zero bytes in the '
           'snapshot prove nothing; a path the recording does not reach can still use them.'
           % (n, (' (--stop %d: the FIRST frames only - run the survey or `scan` without --stop before giving any of '
                  'it to hooks or the tail)' % stop) if stop else '' if recorded else ' (a free run, no recording)')]
    pb = range(0x5B00, 0x5C00)
    cnt = {k: sum(1 for i in pb if sc.flags[i] & k) for k in (READ, WRITE, EXEC)}
    first = [i for i in pb if sc.first.get(i, (0,))[0] in (READ, EXEC)]         # the snapshot's bytes are relied on
    js['printer_buffer'] = {'read': cnt[READ], 'written': cnt[WRITE], 'executed': cnt[EXEC],
                            'read_before_write': len(first), 'first': first[0] if first else None}
    if not any(cnt.values()):
        out.append('- Printer buffer 0x5B00-0x5BFF: not touched in these frames.')
    else:
        line = '- Printer buffer 0x5B00-0x5BFF: %d bytes read, %d written, %d executed.' % (cnt[READ], cnt[WRITE], cnt[EXEC])
        if first:
            line += (' WARNING: %d of them are read or run before the game writes them (first 0x%04X, PC %d). NEXLOAD '
                     'overwrites this page before the game starts (BRIEFING C2 #36), so the build needs '
                     '`keep_printer_buffer`, and with it the start-up tail cannot go at 0x5B00 whatever the plain '
                     'conversion above chose: pick another proven-untouched span (`--tail ADDR`), or in an engine '
                     'build restore the tail (card patch.tail-restore). None of '
                     '0x5B00-0x5BFF is free for hook state.' % (len(first), first[0], sc.first[first[0]][1]))
        out.append(line)
    return out


def lessons(js, top=10):
    """Lines for survey.md: the shared lessons (docs/kb/lessons) that fit what this survey measured, ranked (knowledge.rank).
    [] when this copy has no tools/knowledge.py or no lessons (the survey stands without them)."""
    import importlib.util
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools', 'knowledge.py')
    try:
        spec = importlib.util.spec_from_file_location('nexclash_knowledge', path)
        K = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(K)
        facts = K.game_facts(js)
        got, n = K.rank(facts, K.shared(), K.tagged(), K.rarity(K.kb_facts()), (), K.lesson_uses(), None, top)
        got = [x for _, _, x in got]
    except Exception:                                       # noqa: BLE001 - never fail a survey for its reading list
        return []
    if not got:
        return []
    return (['## Shared lessons that fit (%s)' % (', '.join('%s %s' % kv for kv in sorted(facts.items())) or 'no facts measured'),
             'What other games learned, ranked (facts matched, games met, level, review, lesson use): leads to check, '
             'not facts about this game. The first %d of %d that fit; scores and more: `python tools/knowledge.py lessons '
             '--facts %s -n 25` (or `lessons WORD`); evidence: `lessons --show ID`. Record the ones you read in '
             '"## Lesson use" (docs/LEARNING.md 5).' % (len(got), n, 'SURVEY_DIR/survey.json')]
            + ['- %s: %s' % (x['id'], x['claim']) for x in got] + [''])


def _md5(path):
    import hashlib
    return hashlib.md5(open(path, 'rb').read()).hexdigest() if os.path.exists(path) else None


def _h(a):
    return '%d (0x%04X)' % (a, a) if isinstance(a, int) else str(a)


class BeamTracker:
    """Does the game change the picture's colours or its screen WHILE the beam draws it? Per frame: how often the screen on show
    changed (7FFD bit 3), and in how many cells the attribute took 3 or more values one after the other. A plain double buffer flips
    once a frame at most, and a game that erases and redraws a cell sets two; more is a picture timed to the beam (rainbow
    colours, 8x2 or 8x1 cells), which every other reading here takes for ordinary drawing."""
    FLIPS, CELLS, SHARE = 8, 32, 0.2

    def __init__(self):
        self.shown, self.flips, self.n = None, 0, 0
        self.val, self.chg = {}, collections.Counter()
        self.by_flip = self.by_cell = 0
        self.pcs = collections.Counter()

    def on_out(self, pc, port, value, mem):
        if not port & 0x8002 and hasattr(mem, 'o7ffd') and not mem.o7ffd & 32:
            if self.shown is not None and self.shown != value & 8:
                self.flips += 1
                self.pcs[pc] += 1
            self.shown = value & 8

    def on_write(self, a, v, pc, mem):
        if 0x5800 <= a < 0x5B00:
            pass
        elif 0xD800 <= a < 0xDB00 and getattr(mem, 'o7ffd', 0) & 7 == 7:
            a += 0x10000
        else:
            return
        if self.val.get(a) != v:
            self.val[a] = v
            self.chg[a] += 1

    def on_frame(self, n):
        self.n += 1
        self.by_flip += self.flips >= self.FLIPS
        self.by_cell += len(self.chg) >= self.CELLS and sum(1 for c in self.chg.values() if c >= 3) >= self.CELLS
        self.flips = 0
        self.chg.clear()

    def lines(self, js):
        js['beam'] = {'frames': self.n, 'flip_frames': self.by_flip, 'cell_frames': self.by_cell}
        if not self.n or max(self.by_flip, self.by_cell) < self.SHARE * self.n:
            return []
        return ['- PICTURE TIMED TO THE BEAM: in %d of %d frames the screen on show changed %d or more times%s, and in %d frames %d or more '
                'cells took 3 or more colours one after the other. The colours are finer than 8x8 cells and exist only in time with the '
                'beam: a preview or a screenshot of memory does not show the picture, the clash number and the writers table below '
                'count these colour writes as drawing, and any added hook time, another CPU speed or missing contention breaks it. '
                'Find the timed loop first (`nexclash.py beam`), and leave its timing alone or replace the whole picture (Layer 2, a copper list).' % (
                    self.by_flip, self.n, self.FLIPS, ' (OUT at %s)' % ', '.join('0x%04X' % p for p, _ in self.pcs.most_common(2))
                    if self.pcs and self.by_flip else '', self.by_cell, self.CELLS)]


def timing_lines(p):
    """The finding from contended.timing_probe."""
    if not p['branches']:
        return []
    return ['- THE PROGRAM MEASURES THE MACHINE: with the ULA\'s memory delays it runs other code than without them (%d%% of its '
            'late instructions at %s ..., against %d%% at %s ... in this run). This survey\'s free run has no such delays, so it shows what the '
            'program does on a clone or a simple emulator, NOT on a real Spectrum. Run it again with --contended before any design; '
            'a snapshot or tape start made without the delays can hold the wrong branch already.' % (
                100 * p['share_contended'], ', '.join(p['only_contended'][:3]), 100 * p['share_plain'], ', '.join(p['only_plain'][:3]))]


def dispatch_lines(pt, js):
    """The finding for routines reached by RET through a list (PlotTracker.dispatched)."""
    n = sum(pt.dispatched.values())
    js['ret_dispatch'] = {str(k): v for k, v in pt.dispatched.most_common()}
    if n < 100:
        return []
    who = collections.Counter({t: sum(c for at, c in cs.items() if at in pt.dispatched) for t, cs in pt.calls.items()})
    who = [t for t, c in who.most_common() if c]
    return ['- Routines reached by RET, not CALL: %d jumps from %d RET(s), to %d routines (%s). SP walks a list whose entries are '
            'routine addresses with their operands behind them (a display list), so a search for CALLs finds none of them. Their '
            'stores are listed under their own address below. Hook such a routine at its entry (keep SP and take no stack there: SP '
            'is in the list), or change its address in the list where the game builds it.' % (
                n, len(pt.dispatched), len(who), ', '.join('0x%04X%s' % (t, bank_word(pt, t)) for t in who[:6]) + (', ...' if len(who) > 6 else ''))]


def bank_word(pt, a, role='banks'):
    """' in bank 0' / ' in banks 0/6' for an address at 0xC000+ of a 128K game, from the bank paged each time it ran in that
    role: 'banks' routine entry, 'cbanks' CALL site, 'sbanks' store ('' below 0xC000, on 48K, or never seen so). The address alone
    names different code in each bank; the roles are kept apart because the same address can be an entry in one bank and a store
    in the middle of other code in the next."""
    b = sorted(getattr(pt, role, {}).get(a, ())) if isinstance(a, int) and a >= 0xC000 else []
    return ' in bank%s %s' % ('s' if len(b) > 1 else '', '/'.join(map(str, b))) if b else ''

# Z80 header byte 34 (version 2 / 3): the hardware the snapshot was taken on
Z80_HW_V3 = {0: '48K', 1: '48K + Interface 1', 2: 'SamRam', 3: '48K + MGT', 4: '128K', 5: '128K + Interface 1',
             6: '128K + MGT', 7: '+3', 8: '+3', 9: 'Pentagon 128', 10: 'Scorpion ZS 256', 11: 'Didaktik Kompakt',
             12: '+2', 13: '+2A', 14: 'TC2048', 15: 'TC2068', 128: 'TS2068'}
Z80_HW_V2 = {0: '48K', 1: '48K + Interface 1', 2: 'SamRam', 3: '128K', 4: '128K + Interface 1'}


def hardware_name(snap):
    """-> the hardware a SkoolKit Snapshot says it came from, for a machine the toolkit does not model (snap.machine
    is None: SkoolKit knows only 48K, 128K and +2). Z80 files carry an id; other formats give a generic name."""
    h = getattr(snap, 'header', None)
    if getattr(snap, 'type', None) == 'Z80' and h and len(h) > 34 and h[6] + h[7] == 0:
        v3 = len(h) > 55
        hid = h[34]
        name = Z80_HW_V3.get(hid) if v3 or hid > 4 else Z80_HW_V2.get(hid)       # ids above 4 mean the same in v2 headers
        return '%s (Z80 hardware id %d)' % (name or 'unknown hardware', hid)
    return 'unknown hardware (%s snapshot)' % getattr(snap, 'type', '?')


LOAD_HINT = '; or `python nexclash.py load FILE` tests whether it runs as a plain 128K state and writes that one'


def tape_advice(path):
    """-> the one line for a tape, a disk, an archive or any other file given where a snapshot belongs, else None (nexclash/formats.py,
    by content). Stage A0 and tools/runner.py init both use it: only a .z80 / .sna / .szx is surveyed."""
    from .formats import advice
    return advice(path)


def played_by(rzx):
    """'machine' when the note a machine player leaves beside its recording (OUT.record.json) says so, else 'person'."""
    try:
        with open(os.path.splitext(rzx)[0] + '.record.json', encoding='utf-8') as f:
            return 'machine' if json.load(f).get('played_by') == 'machine' else 'person'
    except (OSError, ValueError, AttributeError):
        return 'person'


def play_line(rzx, frames, recorded):
    """The top of survey.md: which kind of play the numbers come from, and how many frames."""
    if not rzx:
        return ('- Play seen: FREE RUN (no recording: no one played), %d frames. Little of the game may have run: with a '
                'recording (a person\'s, or `python -m nexclash.discover record`) pass it with --rzx.' % frames)
    kinds = [played_by(r) for r in rzx]
    who = ' + '.join({'person': "a PERSON'S recording", 'machine': "a MACHINE'S recording"}[k]
                     for k in ('person', 'machine') if k in kinds)
    return '- Play seen: %s, %d frames analysed of %d recorded.' % (who, min(frames, recorded), recorded)


def refusal(name, out, inputs, mode, message, log):
    """A snapshot the survey cannot analyse: write survey.md / survey.json with the one-line result and return them
    (main exits 2) instead of a traceback."""
    log('survey: ' + message)
    text = '# Survey: %s\n\nResult: %s\n' % (name, message)
    js = {'game': name, 'inputs': inputs, 'mode': mode, 'outcome': message}
    open(os.path.join(out, 'survey.md'), 'w').write(text)
    json.dump(js, open(os.path.join(out, 'survey.json'), 'w'), indent=1)
    return text, js


def fanout_check():
    """Self-test: Multi calls every tracker's hook with the same arguments, in tracker order -> [problems]."""
    log, bad = [], []

    class T:
        def __init__(self, n, hooks):
            for h in hooks:
                setattr(self, h, lambda *a, _h=h: log.append((n, _h, a)))
    m = Multi(T(1, ('on_sim', 'before', 'after', 'on_read', 'on_write', 'on_interrupt', 'on_frame')),
              T(2, ('before', 'on_read', 'on_frame')))
    m.on_sim('s')
    m.before(1)
    m.after(2, 3)
    m.on_read(4, 5, 6)
    m.on_write(7, 8, 9, 10)
    m.on_interrupt(11, 12)
    m.on_frame(13)
    want = [(1, 'on_sim', ('s',)), (1, 'before', (1,)), (2, 'before', (1,)), (1, 'after', (2, 3)), (1, 'on_read', (4, 5, 6)),
            (2, 'on_read', (4, 5, 6)), (1, 'on_write', (7, 8, 9, 10)), (1, 'on_interrupt', (11, 12)), (1, 'on_frame', (13,)),
            (2, 'on_frame', (13,))]
    if log != want:
        bad.append('Multi fan-out: %s' % log[:3])
    return bad


def selfcheck():
    """Made-up Z80 headers: an unmodelled machine (Pentagon, +3) or a cut-short snapshot is a one-line refusal, a
    48K / 128K snapshot is read as before. -> failures."""
    from skoolkit.snapshot import Snapshot
    from . import leftovers
    bad, t = [], leftovers.folder('nexclash_survey_hw_')


    def z80(hw, banks, v3=True):
        h = bytearray(32 + (54 if v3 else 23))
        h[30:32] = (54 if v3 else 23).to_bytes(2, 'little')
        h[32:34] = (0x8000).to_bytes(2, 'little')
        h[34] = hw
        body = b''.join(b'\xff\xff' + bytes([3 + b]) + bytes(16384) for b in banks)
        return bytes(h) + body
    cases = [('pent', z80(9, range(8)), 'Pentagon 128 (Z80 hardware id 9)'), ('plus3', z80(7, range(8)), '+3 (Z80 hardware id 7)')]
    for fn, data, want in cases:
        path = os.path.join(t, fn + '.z80')
        open(path, 'wb').write(data)
        s = Snapshot.get(path)
        text, js = survey(path, None, os.path.join(t, fn), log=lambda m: None, full=True)
        if (s.machine is not None or hardware_name(s) != want or js.get('mode') != 'unsupported-hardware' or
                not js['outcome'].startswith('not supported: ' + want) or 'Traceback' in text or
                not os.path.exists(os.path.join(t, fn, 'survey.json'))):
            bad.append('%s: %s %s' % (fn, hardware_name(s), js.get('outcome')))
    path = os.path.join(t, 'cut.z80')
    open(path, 'wb').write(z80(0, [], False)[:32 + 23] + bytes(100))
    text, js = survey(path, None, os.path.join(t, 'cut'), log=lambda m: None, full=True)
    if js.get('mode') != 'unreadable-snapshot' or not js['outcome'].startswith('not supported: unreadable snapshot'):
        bad.append('cut: %s' % js.get('outcome'))
    class FakePt:                                          # a copier at 0x9000 reads 0xC000-0xC03F; 0xB000 drew there
        src = {0x9000: collections.Counter({0xC000 >> 6: 50, 0xC040 >> 6: 50})}
        ram = {0xC000 >> 6: collections.Counter({0xB000: 64, 0x9000: 64}), 0x8000 >> 6: collections.Counter({0xA000: 99})}
    js_ = {}
    got = back_buffer_writers(FakePt, [{'routine': 0x9000, 'pixel_bytes': 100, 'block_copy_bytes': 90}], js_)
    if [x['routine'] for x in js_['back_buffer_writers']] != [0xB000] or not got or '(0xB000) 64 bytes into 0xC000-0xC07F' not in got[0] \
            or 'plotter row may be a glyph' not in got[0]:
        bad.append('back buffer writers: %r %r' % (js_, got))
    if back_buffer_writers(FakePt, [{'routine': 0x9000, 'pixel_bytes': 100, 'block_copy_bytes': 10}], {}):
        bad.append('back buffer writers: a plotter (no block copy) was taken for a copier')
    class TwoCopiers:                                      # field test: 3 spans x 2 writers filled the 6 shown, the 2nd copier was cut
        src = {0x9000: collections.Counter({g >> 6: 9 for g in (0xC000, 0xC040, 0xC100, 0xC140, 0xC200, 0xC240)}),
               0x9100: collections.Counter({0xC300 >> 6: 9, 0xC340 >> 6: 9})}
        ram = {g >> 6: collections.Counter({0xB000: 64, 'top': 10}) for g in (0xC000, 0xC100, 0xC200, 0xC300)}
    got = back_buffer_writers(TwoCopiers, [{'routine': r, 'pixel_bytes': 100, 'block_copy_bytes': 90} for r in (0x9000, 0x9100)], {})
    if not got or got[0].count('copied by') != 2 or '(0xB000) 192 bytes into 0xC000-0xC27F' not in got[0] or 'outside any CALL' not in got[0]:
        bad.append('back buffer writers: per copier %r' % got)
    bad += selfcheck_128k_shapes()
    from . import borders, contended, ulacheck
    bad += contended.selfcheck() + borders.selfcheck() + ulacheck.selfcheck()
    bad += selfcheck_batch(t)
    bad += selfcheck_whole(t)
    bad += selfcheck_a1()
    bad += selfcheck_leads()
    bad += selfcheck_pictures(t)
    bad += selfcheck_sources(t)
    bad += selfcheck_walkers()
    for args, want in (((LONG + 1, None, False), True), ((LONG + 1, 5000, False), False), ((LONG + 1, None, True), False),
                       ((LONG, None, False), False)):
        if first_look(*args) is not want:
            bad.append('first_look%r is not %r' % (args, want))
    fl = bytearray(0x10)
    for a in (2, 3, 5, 12):
        fl[a] = 4
    if exec_ranges(fl, 4) != [[2, 5], [12, 12]] or exec_ranges(bytearray(4), 4) != []:
        bad.append('exec_ranges: %r' % exec_ranges(fl, 4))
    none = figure_line({'verdict': 'none seen', 'live': 0.0, 'seconds': 60, 'still': 60}, 0.0, True)
    if 'smoothness route' not in none or 'not suitable' in none:
        bad.append('figure_line: no moving figure reads as a reason to drop: %s' % none)
    return bad


def selfcheck_pictures(t):
    """The pictures and the top of survey.md: a made-up game that keeps changing one cell, played by a recording with and
    without a machine player's note, and by no recording. -> failures"""
    import importlib.util
    from types import SimpleNamespace
    from skoolkit.snapshot import write_snapshot
    from .rzx import write_rzx
    from . import preview as P
    bad = []
    m = [0] * 0x10000                                  # DI : loop: CALL 0x8100 : JR loop; 0x8100: LD HL,0x4000 : INC (HL) : RET
    m[0x8000:0x8006] = [0xF3, 0xCD, 0x00, 0x81, 0x18, 0xFB]
    m[0x8100:0x8105] = [0x21, 0x00, 0x40, 0x34, 0xC9]
    m[0x5800:0x5B00] = [0x46] * 768                    # BRIGHT yellow ink on black
    m[0x4800:0x5000] = [0x55] * 0x800
    z80, rec = os.path.join(t, 'pic.z80'), os.path.join(t, 'pic.rzx')
    write_snapshot(z80, m[0x4000:], ['PC=32768', 'SP=65000'], ['iff=0'])
    with open(z80, 'rb') as f:
        write_rzx(rec, [(f.read(), [(2000, [])] * 300)])
    imaging = importlib.util.find_spec('PIL') is not None
    for name, rzx, note, want in (('person', [rec], None, "a PERSON'S recording, 300 frames"), ('machine', [rec], 'machine', "a MACHINE'S recording, 300 frames"),
                                  ('free', [], None, 'FREE RUN (no recording: no one played), 40 frames')):
        if note:
            with open(os.path.join(t, 'pic.record.json'), 'w') as f:
                json.dump({'played_by': note}, f)
        out = os.path.join(t, 'pic_' + name)
        text, js = survey(z80, rzx, out, frames=None if rzx else 40, log=lambda m: None, full=True, plain=False)
        head = '\n'.join(text.split('\n')[:10])
        if want not in head or (imaging and ('screens.png' not in head or 'screens2.png' not in head or 'preview.png' not in head or 'NOT game colours' not in head)):
            bad.append('the top of survey.md, %s: %r' % (name, head[:400]))
        if imaging and name == 'person':
            from PIL import Image
            if not os.path.exists(os.path.join(out, 'screens.png')):
                bad.append('no screens.png')
                continue
            im = Image.open(os.path.join(out, 'screens.png')).convert('RGB')
            top = 24                                   # under the first moment's caption: big view at x 0, small view at x 516
            if not {(255, 255, 0), (0, 0, 0)} <= {c for _, c in im.crop((0, top, 512, top + 384)).getcolors(1 << 16)}:
                bad.append('screens.png is not in the game\'s BRIGHT colours')
            moved, still = im.crop((516, top, 516 + 8, top + 8)), im.crop((516 + 80, top + 64, 516 + 88, top + 72))
            if still.getcolors() != [(64, (70, 70, 70))] or (70, 70, 70) in [c for _, c in moved.getcolors(64)]:
                bad.append('screens.png, the small view: changed cell %r, still cell %r' % (moved.getcolors(64), still.getcolors(64)))
            more = os.path.join(out, 'screens2.png')
            if not os.path.exists(more) or Image.open(more).size != (3 * 516 - 4, 3 * 410):
                bad.append('screens2.png: nine further moments, 3 across')
            pre = Image.open(os.path.join(out, 'preview.png')).convert('RGB')
            if max(min(c) for _, c in pre.crop((0, 0, 600, 24)).getcolors(1 << 16)) < 200:          # the line's light text
                bad.append('preview.png does not say on itself that its colours are not the game\'s')
    os.remove(os.path.join(t, 'pic.record.json'))
    text, js = survey(z80, [rec], os.path.join(t, 'pic_none'), log=lambda m: None, full=True, plain=False, preview=False)
    if os.path.exists(os.path.join(t, 'pic_none', 'screens.png')) or 'skipped (--no-preview)' not in '\n'.join(text.split('\n')[:10]):
        bad.append('--no-preview and screens.png')
    memory = SimpleNamespace(o7ffd=8, banks={7: bytearray([7]) * 0x4000})      # 128K with the shadow screen shown
    mo = P.Moments()
    mo.on_sim(SimpleNamespace(memory=memory))
    for n in range(1, 3001):
        mo.on_frame(n)
    if not (60 <= len(mo.kept) < P.KEEP and set(mo.kept[0][1]) == {7} and mo.kept[-1][0] > 2900):
        bad.append('moments: %d kept, last %r' % (len(mo.kept), mo.kept[-1:] and mo.kept[-1][0]))
    strip = [0x3C if x % 7 == 0 else 0 for x in range(0x1810)]
    # a picture drawn cell by cell over 700 frames is shown again 100 frames later; a scroll of a full screen is not
    from types import SimpleNamespace
    for scrolls, want in ((False, True), (True, False)):
        mo = P.Moments()
        mem = [0] * 0x10000
        mo.on_sim(SimpleNamespace(memory=mem))
        for f in range(1, 700):
            if scrolls:
                mem[0x4000:0x5800] = strip[f % 7:f % 7 + 0x1800]
            else:
                c = f * 768 // 700
                for line in range(8):
                    mem[0x4000 + (c >> 8 << 11) + (line << 8) + (c & 255)] = 0x18 + line
            mo.on_frame(f)
        shown = [q[0] for q in P.pick_moments(mo.kept)]
        got = P.later_sheet(mo, os.path.join(t, 'later.png'), shown)
        if bool(got) != want or got and got != [f + P.LATER for f in shown if f in mo.later]:
            bad.append('screens_later, scroll %s: %r of %r' % (scrolls, got, shown))
    return bad


def selfcheck_128k_shapes():
    """Four shapes a 128K game with source showed the survey misreading (each built here from bytes, no game needed):
    a stack set up at top level taken for a data pointer, replaced code and an overlay, an address at 0xC000+ printed
    without its bank, and (isrinfo) the gap to a handler's own stack counted as stack use."""
    from . import memscan, isrinfo
    bad = []

    class Mem(bytearray):
        o7ffd = 0

    class Sim:
        def __init__(self):
            self.memory, self.registers = Mem(0x10000), [0] * 32
    # 1. LD SP,0xBFFE at 0x7001 with nothing running, then a CALL through it: the game's stack, no stand-in routine.
    #    The same LD SP followed by screen stores and no CALL stays a plotter's site.
    for call in (True, False):
        pt, sim = PlotTracker(), Sim()
        pt.on_sim(sim)
        m, R = sim.memory, sim.registers
        m[0x7001:0x7004] = bytes([0x31, 0xFE, 0xBF])
        m[0x7004:0x7007] = bytes([0xCD, 0x00, 0x80]) if call else bytes(3)
        R[12] = 0x5D58
        pt.before(0x7001)
        R[12] = 0xBFFE
        pt.before(0x7004)
        if call:
            m[0x8000:0x8003] = bytes([0xCD, 0x00, 0xD0])
            R[12] = 0xBFFC
            pt.before(0x8000)
            m.o7ffd = 6
            R[12] = 0xBFFA
            pt.before(0xD000)
            pt.on_write(0x4000, 1, 0xD000, m)
            if [f[0] for f in pt.stack] != [0x8000, 0xD000] or pt.borrow is not None or pt.pix[0x7001] or pt.pix[0xD000] != 1:
                bad.append('128K shapes: a stack set up at top level left a stand-in frame: %r' % [f[0] for f in pt.stack])
            if bank_word(pt, 0xD000) != ' in bank 6' or bank_word(pt, 0x8000) or bank_word(pt, 0xD001):
                bad.append('128K shapes: bank of a routine at 0xC000+: %r' % dict(pt.banks))
            pt.banks[0xD000].add(0)
            if bank_word(pt, 0xD000) != ' in banks 0/6':
                bad.append('128K shapes: two banks at one address: %r' % bank_word(pt, 0xD000))
        else:
            pt.on_write(0x4000, 1, 0x7004, m)
            if pt.pix[0x7001] != 1 or pt.sp_sites != {0x7001}:
                bad.append('128K shapes: a plotter at top level lost its stores: %r %r' % (dict(pt.pix), pt.sp_sites))
    # 2. code at 0x7000-0x701F runs and is then filled with data; code at 0x8000-0x807F is overwritten and runs again
    sc = memscan.Scanner()
    for a in list(range(0x7000, 0x7020)) + list(range(0x8000, 0x8080)):
        sc.on_read(a, a, None)
    for a in list(range(0x7000, 0x7020)) + list(range(0x8000, 0x8080)):
        sc.on_write(a, 0, 0x9000, None)
    for a in range(0x8000, 0x8080):
        sc.on_read(a, a, None)
    sc.on_write(0x9100, 0, 0x9000, None)                   # (an operand rewritten: neither)
    if memscan.replaced_spans(sc) != [[0x7000, 0x701F]] or memscan.overlaid_spans(sc) != [[0x8000, 0x807F]]:
        bad.append('128K shapes: replaced %r, overlaid %r' % (memscan.replaced_spans(sc), memscan.overlaid_spans(sc)))
    lines = code_findings(bytearray(0x10000), sc, None, False, {'replaced_code': memscan.replaced_spans(sc),
                                                                'overlaid_code': memscan.overlaid_spans(sc),
                                                                'routines': [{'routine': 0x8010}]})
    if not any('Replaced code: 32 byte' in x and '0x7000-0x701F' in x for x in lines) or \
            not any('Code overlay: 0x8000-0x807F' in x and '(0x8010)' in x for x in lines):
        bad.append('128K shapes: findings %r' % lines)
    # 2b. CALL 0xC400 from fixed memory. It ran with bank 4 paged; the view's bank 0 holds a table there whose bytes read
    #     as LD HL,0x4000. Not unrun code of bank 0: no finding. Ran in no bank at all: the lead stays.
    from . import loopcheck
    view = bytearray(0x10000)
    view[0x8000:0x8004] = bytes([0xCD, 0x00, 0xC4, 0xC9])
    view[0xC400:0xC404] = bytes([0x21, 0x00, 0x40, 0xC9])
    for ex, want in (([[0x8000, 0x8003], [0xC000 + 4 * 0x4000 + 0x400, 0xC000 + 4 * 0x4000 + 0x410]], 0), ([[0x8000, 0x8003]], 1)):
        got = loopcheck.coverage(bytes(view), [ex], True, 0, starts=[0x8000, 0x8003])['unproven']
        if len(got) != want:
            bad.append('128K shapes: a CALL into another bank\'s run code: %d finding(s), wanted %d: %r' % (len(got), want, got))
    # 2c. written by an unpacker before it first ran: no self-modification. An operand written after it ran: one.
    sc = memscan.Scanner()
    for a in range(0x8000, 0x8004):
        sc.on_write(a, 0, 0x9000, None)
    sc.on_read(0x8000, 0x8000, None)
    sc.on_write(0x8001, 5, 0x9010, None)
    if [sc.late[a] for a in range(0x8000, 0x8004)] != [0, 1, 0, 0]:
        bad.append('128K shapes: late writes %r' % [sc.late[a] for a in range(0x8000, 0x8004)])
    # 2d. a path into bytes the runs used as data ends there and is counted; the same bytes not known as data are followed
    view = bytearray(0x10000)
    view[0x8000:0x8004] = bytes([0xCA, 0x00, 0x90, 0xC9])                   # JP Z,0x9000: a table that reads as LD HL,0x4000
    view[0x9000:0x9004] = bytes([0x21, 0x00, 0x40, 0xC9])
    for data, want in ((None, 1), (lambda b, a: a >= 0x9000, 0)):
        got = loopcheck.coverage(bytes(view), [[[0x8000, 0x8003]]], starts=[0x8000, 0x8003], data=data)
        if len(got['unproven']) != want or ('used as data' in got['status']) != (want == 0):
            bad.append('128K shapes: reach into data: %r' % got)
    # 2e. a display list: LD SP,HL / RET inside a CALL jumps to 0xA000, whose stores are its own; a CALLed routine that
    #     returns normally while SP is data is not taken for one
    pt, sim = PlotTracker(), Sim()
    pt.on_sim(sim)
    m, R = sim.memory, sim.registers
    m[0x8000:0x8003], m[0x9000], m[0x9001] = bytes([0xCD, 0x00, 0x90]), 0xF9, 0xC9
    for pc, sp in ((0x8000, 0xBFFE), (0x9000, 0xBFFC), (0x9001, 0x8100), (0xA000, 0x8102)):
        R[12] = sp
        pt.before(pc)
    pt.on_write(0x4000, 1, 0xA000, m)
    if dict(pt.pix) != {0xA000: 1} or pt.dispatched != {0x9001: 1} or dict(pt.parents[0xA000]) != {0x9000: 1}:
        bad.append('128K shapes: RET dispatch: %r %r' % (dict(pt.pix), pt.dispatched))
    # 2f. a buffer is what a copier finds new content in, frame after frame, by who wrote it since the last read
    pt = PlotTracker()
    pt.on_sim(Sim())
    m = pt.sim.memory
    pt.stack = [[0x9000, 0, 0xBFFE, 0, 0]]
    pt.on_write(0x4000, 1, 0x9001, m)
    pt.chain = (0xB000,)
    pt.on_write(0xA000, 1, 0xB001, m)                      # another part of the game used this memory once
    for f in range(6):
        pt.on_frame(f)
        pt.chain = (0xB100,)
        pt.on_write(0xA100, 1, 0xB101, m)
        for a in (0xA000, 0xA100):
            pt.on_read(a, 0x9002, m)
    fed = {g << 6: (sum(x[0].values()), len(x[1])) for g, x in pt.fed[0x9000].items()}
    if fed != {0xA000: (1, 1), 0xA100: (6, BUFFER_FRAMES)}:
        bad.append('128K shapes: what a copier read: %r' % fed)
    # 2g. 96 screen changes a frame: a picture timed to the beam; one a frame: a double buffer
    for per, want in ((96, 1), (1, 0)):
        bt = BeamTracker()
        for f in range(10):
            for k in range(per):
                bt.on_out(0x8000, 0x7FFD, 8 * ((f * per + k) & 1), Mem(1))
            bt.on_frame(f + 1)
        if len(bt.lines({})) != want:
            bad.append('128K shapes: beam finding at %d screen changes a frame' % per)
    # 3a. PUSH IX (saved) ... PUSH HL / POP IX, LD A,(IX+0) ... POP IX: the handler keeps IX and never reads the game's.
    #     Then a handler that reads (IX+0) at once: it does.
    for prog, want in (((('PUSH IX', -2), ('PUSH HL', -2), ('POP IX', 2), ('LD A,(IX+0)', 0), ('POP IX', 2), ('EI', 0)), False),
                       ((('PUSH IX', -2), ('LD A,(IX+0)', 0), ('POP IX', 2)), True)):
        it, sim = isrinfo.IsrTracker(), Sim()
        it.on_sim(sim)
        sim.registers[24], sim.registers[12] = 0x9000, 0xBFFE
        it.on_interrupt(sim, 0x9000)
        for k, (text, d) in enumerate(prog):
            it.ins[0x38 + k] = text
            it.before(0x38 + k)
            sim.registers[12] += d
            it.after(0x38 + k, 4)
        if bool(it.dep['IX']) != want:
            bad.append('128K shapes: IX of the interrupted code: %r, wanted %s' % (it.dep['IX'], want))
    # 3b. POP HL / PUSH BC puts the 2 bytes back; the CPU's own push of the return address is no repair
    for back in (True, False):
        it, sim = isrinfo.IsrTracker(), Sim()
        it.on_sim(sim)
        for _ in range(3):
            sim.registers[24], sim.registers[12] = 0x9000, 0xBFFE
            it.on_interrupt(sim, 0x9000)
            it.on_write(0xBFFD, 0x90, 0x9000, sim.memory)
            it.ins[0x38] = 'PUSH BC'
            it.before(0x38)
            if back:
                it.on_write(0xBFFC, 1, 0x38, sim.memory)
            it.before(0x9000)
        if dict(it.repair) != ({0x38: 3} if back else {}):
            bad.append('128K shapes: repairs %r (handler writes back: %s)' % (dict(it.repair), back))
    # 3. a handler that pushes 2 bytes, moves to its own stack 0x200 below and uses 6 there: 2 and 6, never 0x200
    it, sim = isrinfo.IsrTracker(), Sim()
    it.on_sim(sim)
    R = sim.registers
    R[24], R[12] = 0x9000, 0xC000
    it.on_interrupt(sim, 0x9000)
    for pc, text, sp in ((0x38, 'PUSH HL', 0xBFFE), (0x39, 'LD SP,48640', 0xBE00), (0x3C, 'PUSH AF', 0xBDFA),
                         (0x3D, 'LD SP,(1)', 0xBFFE), (0x40, 'POP HL', 0xC000)):
        it.ins[pc] = text
        it.before(pc)
        R[12] = sp
        it.after(pc, 4)
    if it.depth != 2 or it.own != {0xBE00: 6} or 'up to 2 bytes below the interrupted SP' not in isrinfo.report(it, 1, None, ['x'], None)[0] \
            or '>= 4 free bytes' not in isrinfo.report(it, 1, None, ['x'], None)[0]:
        bad.append('128K shapes: handler on its own stack: depth %r, own %r' % (it.depth, it.own))
    return bad


def selfcheck_leads():
    """Planted cases of the survey's false leads (fast: no replay) -> failures."""
    import types
    bad = []

    class Pt_none:
        pix, src, ram = collections.Counter(), {}, {}
    # a routine of long calls that toggles the speaker is a sound effect, not the main loop; one that does not still is
    _, _js = findings(Pt_none, types.SimpleNamespace(count=100), 100, _rows := [
        {'routine': r, 'pixel_bytes': 0, 'attr_bytes': 100, 'block_copy_bytes': 0, 'calls': 1, 'called_from_routines': {},
         'T_max': 30 * 69888, 'role': 'unknown', 'beeper': b} for r, b in ((0x9000, True), (0x9100, False))])
    if _rows[0]['role'] != 'unknown' or 'beeper' not in _rows[0]['role_basis'] or not _rows[1]['role'].startswith('main loop'):
        bad.append('beeper routine called the main loop: %r' % [r['role'] for r in _rows])
    mm = [0] * 0x10000
    mm[0x8000:0x8005] = [0xDB, 0xFB, 0xD3, 0xFB, 0xC9]

    class _Sc:
        flags = bytearray(0x10000)
    from .memscan import EXEC as _X
    for a in (0x8000, 0x8002, 0x8004):
        _Sc.flags[a] = _X
    if not any('ZX Printer' in x and '0x8002' in x for x in code_findings(mm, _Sc, None, False, {})):
        bad.append('ZX Printer port not surveyed')
    # a row whose stores are all in other code is no drawer; a drawer reached by JP, or printing by the ROM, keeps its role
    mm = [0] * 0x10000
    mm[0x8000:0x8004] = [0xED, 0x5F, 0x77 - 0x77, 0xC9]                 # LD A,R; NOP; RET
    mm[0x8100:0x8103] = [0xC3, 0x00, 0x90]                              # JP 0x9000
    mm[0x9000:0x9002] = [0x77, 0xC9]                                    # LD (HL),A; RET
    for at, stores, moved in ((0x8000, {0x9000: 100, 0x8000: 1}, True), (0x8100, {0x9000: 100}, False),
                              (0x9000, {0x9000: 100}, False), (0x8000, {0x09F4: 100}, False)):
        info = judge_stores(mm, {'routine': at, 'role': 'figure plotter', 'role_basis': 'x'}, collections.Counter(stores),
                            {0x8000: 1, 0x9000: 1})
        if (info['role'] == 'unknown') is not moved or (moved and '0x9000' not in info['role_basis']) or not info['store_pcs']:
            bad.append('stores of 0x%04X at %r: %r' % (at, stores, info))
    if '0x9000 x100' not in ''.join(stores_line([info | {'store_pcs': [[0x9000, 100]]}])):
        bad.append('stores line')
    pt = PlotTracker()
    pt.stack = [[0x8000, 0x8003, 0xFF00, 0x7000, 0]]
    pt.on_write(0x4000, 1, 0x9000, mm)
    if pt.stores[0x8000] != {0x9000: 1}:
        bad.append('the store instruction of a screen write is not kept: %r' % dict(pt.stores))

    class Vars:                                            # a PUSH drawer that reads 64 bytes of variables is no buffer copier;
        src = {0x9000: collections.Counter({0xFD00 >> 6: 500}), 0x9100: collections.Counter({0xC000 >> 6: 50, 0xC040 >> 6: 50})}
        ram = {g >> 6: collections.Counter({0xB000: 64}) for g in (0xFD00, 0xC000, 0xC040)}   # a 128-byte buffer still is one
    for who, buf in ((0x9000, False), (0x9100, True)):
        _js = {}
        got = back_buffer_writers(Vars, [{'routine': who, 'pixel_bytes': 100, 'block_copy_bytes': 90}], _js)
        if bool(_js['back_buffer_writers']) is not buf or not got or ('Not taken as back buffers' in got[-1]) is buf:
            bad.append('a buffer of %d bytes: %r %r' % (128 if buf else 64, _js, got))
    two = ['0x4000-0x5AFF', 'bank7:0xC000-0xDAFF']
    for shown, want in ((None, two[:1]), ({5: 100, 7: 0}, two[:1]), ({5: 0, 7: 100}, two[1:]), ({5: 50, 7: 50}, two)):
        if shown_screens(two, shown) != want:
            bad.append('writers section of a screen shown %r: %r' % (shown, shown_screens(two, shown)))
    return bad


def selfcheck_whole(t):
    """A recording of 14 frames of which the survey looks at 3: the start-up tail and the free memory it proposes hold for all 14. In the
    game a routine that comes at frame 9 reads the printer buffer (the converter's place for the tail) and a byte of the longest free span. -> failures"""
    from skoolkit.snapshot import write_snapshot
    from .rzx import write_rzx
    from . import nextboot
    bad = []
    for late, name in ((True, 'late'), (False, 'never')):
        m = [0] * 0x10000              # DI : LD HL,2500 : loop: LD A,(0x9000) : LD (0x4000),A : DEC HL : LD A,H : OR L : JR NZ,loop : CALL 0x8100 : JR $
        m[0x8000:0x8014] = [0xF3, 0x21, 0xC4, 0x09, 0x3A, 0x00, 0x90, 0x32, 0x00, 0x40, 0x2B, 0x7C, 0xB5, 0x20, 0xF5, 0xCD, 0x00, 0x81, 0x18, 0xFE]
        m[0x8100:0x810D] = [0x3A, 0x05, 0x5B, 0x32, 0x01, 0x40, 0x3A, 0x40, 0xA0, 0x32, 0x02, 0x40, 0xC9] if late else [0xC9] * 13     # LD A,(0x5B05) ... LD A,(0xA040)
        z80, rec = os.path.join(t, 'whole_%s.z80' % name), os.path.join(t, 'whole_%s.rzx' % name)
        write_snapshot(z80, m[0x4000:], ['PC=32768', 'SP=65000'], ['iff=0'])
        with open(z80, 'rb') as f:
            write_rzx(rec, [(f.read(), [(2000, [])] * 14)])
        text, js = survey(z80, [rec], os.path.join(t, 'whole_' + name), stop=3, log=lambda m: None, full=True, preview=False)
        at = int(js['plain']['tail'].split('0x')[1][:4], 16)
        span = next((x for x in text.splitlines() if 'untouched   0x9001' in x), '')
        want = (at != 0x5B00 and 'over the whole recording (14 of 14 frames): never read before it is written' in js['plain']['tail'] and js['plain']['boot'].startswith('OK')
                and 'NOT FREE after the frames analysed: USED at frame' in span and 'the code at 0x8106 reads 0xA040' in span and '0xA201-0xBFFF' in span
                ) if late else at == 0x5B00 and 'free in all 14 frames of the recording' in span and 'the code at 0x800F reads 0x800F' in text
        if not want or [x['state'] for x in js['tail_scan'][:1]] != ['used' if late else 'untouched']:
            bad.append('the whole recording, %s: %s | %s' % (name, js['plain'], [x for x in text.splitlines() if 'untouched   ' in x]))
        text, js = survey(z80, [rec], os.path.join(t, 'whole_%s_all' % name), log=lambda m: None, full=True, preview=False)       # all of it analysed: nothing to look for again
        if 'tail_scan' in js or 'free_scan' in js:
            bad.append('the whole recording analysed, and scanned again: %s' % js['plain'])
        nex, kept = os.path.join(t, 'whole_%s.nex' % name), os.environ.get('NEXCLASH_ROM_PATHS_CACHE')
        from . import z80tonex as zt
        zt.convert(z80, nex, 0x5B00, quiet=True)                        # rom_paths on a quick run: the tail is looked for to the recording's end
        os.environ['NEXCLASH_ROM_PATHS_CACHE'] = os.path.join(t, 'cache')
        try:
            for again in (0, 1):
                _, lines, faults, _ = nextboot.rom_paths([nex], [rec], stop=3, z80=z80)[nex]
                said = ' '.join(lines)
                if late != bool(faults) or ('uses the start-up tail\'s bytes later in the recording' if late else 'never used before written, looked at over 14 of 14 frames') not in said:
                    bad.append('rom_paths, a quick run, %s: %s %s' % (name, faults, said))
        finally:
            if kept is None:
                del os.environ['NEXCLASH_ROM_PATHS_CACHE']
            else:
                os.environ['NEXCLASH_ROM_PATHS_CACHE'] = kept
    # a place that never holds: said, no endless search
    class No:
        """scan() that finds every tail used."""
        def __init__(self):
            self.n = 0

        def __call__(self, r, bs, **k):
            self.n += 1
            bs[0].state, bs[0].frame = 'used', 7
            return {'frames': 14, 'of': 14, 'desync': None}
    # a start in BASIC's PAUSE that returns into code NextZXOS's ROM does not have: the survey says so before a builder decides
    for name, sp in (('basic', 0x9100), ('game', 0x9200)):
        m = [0] * 0x10000
        m[0x9100:0x9104], m[0x9200:0x9202] = [0x76, 0x1B, 0x03, 0x13], [0x00, 0x80]
        z80 = os.path.join(t, 'rom_%s.z80' % name)
        write_snapshot(z80, m[0x4000:], ['PC=7997', 'SP=%d' % sp], ['iff=1'])
        text, js = survey(z80, [], os.path.join(t, 'rom_' + name), frames=3, log=lambda m: None, full=True, preview=False)
        if ('must bring Sinclair' in text and 'must bring' in js['plain'].get('rom', '')) != (name == 'basic') or not js['plain']['boot'].startswith('OK'):
            bad.append('the ROM under the start, %s: %s' % (name, js['plain']))
    no, an = No(), {'rd': bytearray(0x10000), 'rbw': None}
    words, where, rows = tail_over_recording(['r'], False, [0] * 0x10000, an, lambda: (None, 0x6000, bytes(54)), lambda: 'tail at 0x6000', scan=no)
    if no.n != TAIL_TRIES or 'WARNING' not in words or not all(an['rd'][0x6000:0x7FFF]) or an['rd'][0x5FFF] or not an['rbw'][0x6000]:
        bad.append('a tail with no place: %d tries, %s' % (no.n, words))
    return bad


def selfcheck_batch(t):
    """Made-up inputs for the bulk-batch faults -> failures: a tape is refused in one line; the block-copy share
    never passes 100%; interrupts mostly off are flagged; a copier's redraw rate is named as such; an unknown writer gets a
    lead from its counts; the snapshot inspection reads the ROM under an IM 2 table and warns the same for the same loader state."""
    from types import SimpleNamespace
    from skoolkit.snapshot import write_snapshot
    from . import snapinfo
    bad = []
    for fn, data in (('Game.tzx', b'ZXTape!\x1a\x01\x14'), ('Game.tap', bytes(24)), ('tape.z80', b'ZXTape!\x1a\x01\x14')):
        path = os.path.join(t, fn)
        open(path, 'wb').write(data)
        text, js = survey(path, None, os.path.join(t, 'tape_' + fn), log=lambda m: None, full=True)
        if js.get('mode') != 'not-a-snapshot' or 'is a tape, not a snapshot' not in js['outcome'] or 'tape2snap' not in text:
            bad.append('tape %s: %s' % (fn, js.get('outcome')))
    if tape_advice(os.path.join(t, 'cut.z80')) is not None:
        bad.append('tape_advice: a snapshot read as a tape')

    class Pt:                                              # a copier of 6144 pixel and 768 attribute bytes, all by LDIR
        pix, src, ram = collections.Counter({0x9000: 6144, 0x9100: 300}), {}, {}
    rows = [{'routine': 0x9000, 'pixel_bytes': 6144, 'attr_bytes': 768, 'block_copy_bytes': 6912, 'block_copy_pixel_bytes': 6144,
             'calls': 1, 'called_from_routines': {}, 'T_max': 0, 'role': 'unknown'},
            {'routine': 0x9100, 'pixel_bytes': 300, 'attr_bytes': 0, 'block_copy_bytes': 0, 'calls': 10,
             'called_from_routines': {}, 'T_max': 0, 'role': 'unknown'}]
    old = [dict(rows[0]), rows[1]]
    del old[0]['block_copy_pixel_bytes']                   # a survey.json from before the pixel-only count
    for rs in (rows, old):
        lines, js = findings(Pt, SimpleNamespace(count=110), 15591, [dict(r) for r in rs])
        text = '\n'.join(lines)
        if '100% of them by block copy' not in text or js.get('model') != 'back buffer, block copy to the screen':
            bad.append('block copy share: %s' % text[:200])
        if 'WARNING: interrupts mostly off: 110 accepted in 15591 frames (0.7%)' not in text or not js['interrupts_mostly_off']:
            bad.append('interrupts mostly off not flagged: %s' % text[-400:])
        if '30 pixel bytes a call, figure-sized writes' not in text:
            bad.append('unknown writer without a lead: %s' % text[-600:])
    scr = [dict(rows[0], block_copy_bytes=0, block_copy_pixel_bytes=0, scroll_pixel_bytes=6144), dict(rows[1])]
    _, js = findings(Pt, SimpleNamespace(count=110), 15591, scr)      # A179: LDIR screen to screen (DE = HL-1) is a scroll
    if not js.get('model', '').startswith('in-place scroll'):
        bad.append('in-place scroll read as %r' % js.get('model'))
    for count, flag in ((15000, False), (0, True)):
        lines, js = findings(Pt, SimpleNamespace(count=count), 15591, [dict(r) for r in rows])
        if js['interrupts_mostly_off'] is not flag or any('mostly off' in l for l in lines):
            bad.append('interrupts at %d: flagged %r' % (count, js['interrupts_mostly_off']))
    rs = [dict(r) for r in rows]
    findings(Pt, SimpleNamespace(count=15000), 15591, rs)
    fa = {'verdict': 'likely', 'live': 0.9, 'still': 1, 'seconds': 300}
    cp = lead_copier(rs)
    line = figure_line(fa, 0.0, True, cp)
    if not cp or cp[0] != 0x9000 or 'counts the view being copied' not in line or 'copies 95% of the pixel bytes' not in line:
        bad.append('a copier\'s redraw rate not named: %r %s' % (cp, line))
    if lead_copier([dict(rs[1], pixel_bytes=9000), rs[0]]) is not None or 'copied' in figure_line(fa, 0.0, True, None):
        bad.append('a plotter-led survey called a copier view')
    for per, word in ((8, 'one cell'), (100, 'figure-sized'), (900, 'a strip'), (6144, 'screen-sized')):
        if word not in unknown_lead({'pixel_bytes': per * 3, 'calls': 3}):
            bad.append('unknown_lead %d: %s' % (per, unknown_lead({'pixel_bytes': per * 3, 'calls': 3})))

    # a recording whose second snapshot is a new start (a tape loaded in between) is said, not surveyed as its short intro;
    # one whose second snapshot is an autosave gives no warning
    from . import rzx as RZ
    starts = []
    for k, seed in enumerate((3, 200)):
        ram = [(a * seed + (a >> 7)) & 0xFF for a in range(0xC000)]
        ram[0x4000:0x4002] = [0x18, 0xFE]
        write_snapshot(os.path.join(t, 'start%d.z80' % k), ram, ['pc=32768', 'sp=65000'], ['iff=0'])
        starts.append(open(os.path.join(t, 'start%d.z80' % k), 'rb').read())
    for second, want in ((1, True), (0, False)):
        rec = os.path.join(t, 'parts%d.rzx' % second)
        RZ.write_rzx(rec, [(starts[0], [(100, [])] * 30), (starts[second], [(100, [])] * 400)], creator='Fuse')
        text, js = survey(os.path.join(t, 'start0.z80'), [rec], os.path.join(t, 'parts%d' % second), log=lambda m: None, full=True, plain=False, preview=False)
        said = 'new starts, not autosaves: parts of 30, 400 frames' in text, 'recording_parts' in js
        if said != (want, want):
            bad.append('a recording of several parts: warned %r, wanted %r' % (said, want))

    def snap(fn, pc, sp, state, poke=()):
        ram = [0] * 0xC000
        for a, v in poke:
            ram[a - 0x4000] = v
        path = os.path.join(t, fn)
        write_snapshot(path, ram, ['pc=%d' % pc, 'sp=%d' % sp] + [x for x in state if x.startswith('i=')],
                       [x for x in state if not x.startswith('i=')])
        return snapinfo.inspect(path)
    # IM 2, I = 0x39: the table is the ROM's 0xFF bytes, so the vector is 0xFFFF; its JR takes the ROM's first byte (JR -13)
    facts, warn = snap('im2.z80', 0x8000, 0x7000, ['i=57', 'im=2'], [(0xFFFF, 0x18), (0xFFF4, 0xC3), (0xFFF5, 0x00), (0xFFF6, 0x90)])
    im2 = dict(facts).get('IM 2', '')
    if '65535 (0xFFFF) -> 65524 (0xFFF4) -> 36864 (0x9000)' not in im2 or 'equal bytes' not in im2 or any('ROM' in w for w in warn):
        bad.append('IM 2 table in ROM read as zeros: %s %s' % (im2, warn))
    # the same ROM PAUSE with BASIC's statement returns on the stack warns whether or not the BASIC program is still there
    ret = [(0x7000, 0x76), (0x7001, 0x1B), (0x7002, 0x03), (0x7003, 0x13)]
    prog = [(23635, 23755 & 255), (23636, 23755 >> 8), (23627, 23761 & 255), (23628, 23761 >> 8), (23755, 0), (23756, 10),
            (23757, 2), (23758, 0), (23759, 234), (23760, 13)]
    for fn, pokes, want in (('wiped.z80', ret, True), ('kept.z80', ret + prog, True), ('call.z80', [(0x7000, 0x93), (0x7001, 0xA2)], False)):
        _, warn = snap(fn, 0x1F3D, 0x7000, ['im=1'], pokes)
        if any('loader snapshot' in w for w in warn) is not want:
            bad.append('loader warning for %s: %s' % (fn, warn))
    return bad


def selfcheck_sources(t):
    """What a screen write is, on made-up programs -> failures: bank 7 that is never shown is no screen and one shown later is; a jump to
    the patched "restore SP" is no routine; the survey takes a recording's part with moving figures; another program's file is said."""
    from skoolkit.snapshot import write_snapshot
    from .simrun import run
    from . import rzx as RZ, recproof
    bad = []

    def tracked(code, frames, state=('iff=0',), is128=False, regs=('pc=32768', 'sp=65000'), cls=PlotTracker):
        path = os.path.join(t, 'src.z80')
        low = [0] * 0xC000
        low[0x4000:0x4000 + len(code)] = code
        data = low
        if is128:
            data = [low[0x4000:0x8000] if b == 2 else [0] * 0x4000 for b in range(8)]
        write_snapshot(path, data, list(regs), list(state) + (['7ffd=16'] if is128 else []), '128K' if is128 else '48K')
        pt = cls()
        run(path, None, pt, frames=frames)
        pt.finish()
        return pt

    page = lambda v: [0x01, 0xFD, 0x7F, 0x3E, v, 0xED, 0x79]                 # OUT (7FFD),v
    sound = [0xCD, 0x20, 0x80] + [0x18, 0xFB]                                # loop: CALL 0x8020
    body = [0x21, 0x00, 0xC0, 0x34, 0x23, 0x34, 0xC9]                        # two channel bytes in bank 7
    for shows, want in ((False, False), (True, True)):
        code = page(0x17) + (sound[:3] + page(0x1F) + page(0x17) + [0x18, 0xED] if shows else sound)
        code += [0] * (0x20 - len(code)) + body
        pt = tracked(code, 5, is128=True)
        if (pt.pix[0x8020] > 900) != want or (sum(pt.unshown_writers.values()) > 900) == want:
            bad.append('bank 7 shown %s: %d screen bytes, unshown %r' % (shows, pt.pix[0x8020], pt.unshown_writers))

    class All7(PlotTracker):                               # planted: every store into bank 7 is drawing, as before
        def _hidden(self, a, r, pc, mem):
            self.pix[r] += 1
    if not tracked(page(0x17) + sound + [0] * 0x14 + body, 5, is128=True, cls=All7).pix[0x8020]:
        bad.append('bank 7: the planted old rule passes too')

    class Old(PlotTracker):                                # planted: without the rule that knows a saved SP
        def _restores(self, pc, sp):
            return False
    # the run begins inside the drawer (SP in data): POP HL, store, JP to the patched LD SP,nn, back into the loop that draws again
    code = [0xE1, 0x22, 0x00, 0x40, 0xC3, 0x40, 0x80] + [0] * 9
    code += [0xED, 0x73, 0x41, 0x80, 0x31, 0x00, 0x91, 0xE1, 0x22, 0x00, 0x40, 0xC3, 0x40, 0x80]          # 0x8010: the drawer from its start
    code += [0] * (0x40 - len(code)) + [0x31, 0xE8, 0xFD, 0xC3, 0x10, 0x80]                               # 0x8040: LD SP,65000; JP 0x8010
    for cls, clean in ((PlotTracker, True), (Old, False)):
        pt = tracked(code, 5, regs=('pc=32768', 'sp=36880'), cls=cls)
        if (pt.pix[0x8040] <= 4 and pt.pix[0x8014] > 100) != clean:
            bad.append('restore SP, planted %s: %r' % (not clean, dict(pt.pix)))

    # a recording: a still menu, then (from another start state) a block that walks; then the menu again
    walk = [0x76, 0x36, 0x00, 0x23, 0x7C, 0xE6, 0x07, 0xF6, 0x48, 0x67, 0x36, 0xFF, 0x23, 0x36, 0xFF, 0x23, 0x36, 0xFF, 0x2B, 0x2B, 0xC3, 0x04, 0x80]
    blobs = []
    for k, code in enumerate(([0xFB, 0x76, 0x18, 0xFD], [0xFB, 0x21, 0x00, 0x48] + walk)):
        ram = [(a * (3 + 90 * k) + (a >> 7)) & 0xFF for a in range(0xC000)]
        ram[:0x1B00] = [0] * 0x1B00
        ram[0x4000:0x4000 + len(code)] = code
        path = os.path.join(t, 'piece%d.z80' % k)
        write_snapshot(path, ram, ['pc=32768', 'sp=65000', 'i=63'], ['iff=1', 'im=1'])
        blobs.append(open(path, 'rb').read())
    from .machine import Machine
    segs = []
    for k, n in ((0, 30), (1, 160), (0, 30)):
        m = Machine(os.path.join(t, 'piece%d.z80' % k))
        segs.append((blobs[k], [m.frame() for _ in range(n)]))
    rec = os.path.join(t, 'levels.rzx')
    RZ.write_rzx(rec, segs, creator='Fuse')
    keep, recproof.LEAST = recproof.LEAST, 100              # (the made-up play is short)
    m = recproof.play_parts(rec)
    if [p['frames'] for p in m] != [30, 160, 30] or recproof.best_part(m) != 1 or m[0]['play'] or m[2]['play']:
        bad.append('play_parts: %r' % m)
    if recproof.best_part([dict(p, play=q) for p, q in zip(m, (900, 1000, 300))]) != 0:
        bad.append('best_part: left a first part that holds play')
    text, js = survey(os.path.join(t, 'piece0.z80'), [rec], os.path.join(t, 'levels'), log=lambda m: None, full=True, plain=False, preview=False)
    if (js.get('parts') or [{}])[0].get('surveyed') != 1 or js['frames'] < 150 or 'Surveyed: the one at segment 1, 160 frames' not in text \
            or 'HOLDS ONLY' in text or 'was not compared' not in text:
        bad.append('the part with play was not surveyed: %r, %d frames' % (js.get('parts'), js['frames']))
    text, js = survey(os.path.join(t, 'piece0.z80'), [rec], os.path.join(t, 'levels0'), log=lambda m: None, full=True, plain=False, preview=False, part=0)
    recproof.LEAST = keep
    if recproof.best_part(m) != 0:
        bad.append('best_part: took a part of a few seconds')
    if js['frames'] > 40 or js['parts'][0]['surveyed']:
        bad.append('--part 0: %d frames' % js['frames'])

    # a picture list: only what the run read counts; the search itself goes past the trackers (it once marked every byte as read)
    from . import pictables
    from .memscan import READ
    data, at = [0] * 0x10000, 0x8000
    for i in range(40):
        data[at:at + 34 + 16 * (i % 3)] = [2, 16 + 8 * (i % 3)] + [(i * 37 + j * j * 11 + (j * at >> 3)) & 0xFF for j in range(32 + 16 * (i % 3))]
        at += 34 + 16 * (i % 3)

    class Hooked:
        def __getitem__(self, a):
            raise AssertionError('the search read through the trackers')
    for lo, hi, want in ((0x8000, 0x8020, 1), (0x6000, 0x7000, 0), (0x8000, at, 40)):
        flags = bytearray(0x10000)
        flags[lo:hi] = bytes([READ]) * (hi - lo)
        found = picture_tables(Hooked(), data.__getitem__, bytes(flags), False, 0, pictables)[0]
        if [t['read'] for t in found][:1] != ([want] if want else []) and not (want == 40 and found and found[0]['read'] >= 40):
            bad.append('picture lists read by the run: %r, wanted %d' % ([(hex(t['lo']), len(t['pictures']), t['read']) for t in found], want))

    # the file holds the code a recording ran, or not: 600 bytes of code
    class Sc:
        flags = bytearray(0x10000)
    from .memscan import EXEC
    mem = [(a * 7 + (a >> 8) * 31) & 0xFF for a in range(0x10000)]
    for a in range(0x9000, 0x9258):
        Sc.flags[a] = EXEC
    for shift, word in ((0, 'holds the code'), (0x100, 'at other addresses'), (None, 'Another program')):
        ram = [(a * 11 + 5) & 0xFF for a in range(0xC000)] if shift is None else mem[0x4000:]
        if shift:
            ram[0x5000 + shift:0x5258 + shift] = mem[0x9000:0x9258]
            ram[0x5000:0x5000 + shift] = [0] * shift
        path = os.path.join(t, 'held.z80')
        write_snapshot(path, ram, ['pc=32768', 'sp=65000'], ['iff=0'])
        got = code_of_file(path, mem, Sc, False, {})
        if len(got) != 1 or word not in got[0]:
            bad.append('code_of_file shift %r: %r' % (shift, got))
    return bad


def selfcheck_walkers():
    """Made-up screens -> failures: a man who walks is a walker; typed text, a clock and a scrolling line are none."""
    from . import walkers
    bad = []

    def screen(cells):
        s = bytearray(6144)
        for r, c, v in cells:
            for k in range(8):
                s[(r >> 3 << 11) + (k << 8) + ((r & 7) << 5) + c] = v
        return bytes(s)

    def run(at):
        t = walkers.Tracker()
        for k in range(300):
            t.look(screen(at(k)))
        return t.numbers()
    text = [(r, c, 0x3C + (r * c) % 7) for r in range(4, 20) for c in range(32)]
    clock = lambda k: [(0, 20, k % 250 + 1), (1, 20, k % 250 + 1)]
    cases = {'man': (lambda k: [(r, k // 2 % 28 + c, 0x18 + k % 3) for r in (10, 11, 12) for c in (0, 1)], True),
             'typed': (lambda k: text[:k], False), 'clock': (clock, False),
             'line': (lambda k: [(23, c, (c + k) * 37 % 250 + 1) for c in range(32)], False)}
    for name, (at, want) in cases.items():
        w = run(at)
        fa = {'verdict': 'none seen' if want else 'likely'}
        walk_verdict(fa, w)
        if (w['walk_seconds'] * 2 > w['seconds']) != want or fa['verdict'] != ('likely' if want else 'unclear'):
            bad.append('walkers, %s: %r -> %s' % (name, w, fa['verdict']))
    hop = lambda k: [(5 + k % 2, 20, 9 + k % 3), (6 + k % 2, 20, 9 + k % 3)]
    keep = walkers.TRAVEL
    if run(hop)['walks']:
        bad.append('walkers: a figure that jumps on the spot walked')
    walkers.TRAVEL, walkers.STEPS, steps = 0, 0, walkers.STEPS      # planted: a tracker that asks for no way
    if not run(hop)['walks']:
        bad.append('walkers: the way walked decides nothing')
    walkers.TRAVEL, walkers.STEPS = keep, steps
    see = {'1000': {'kind': 'orand', 'draws': 900, 'keeps': 500, 'clears': 200}, '1015': {'kind': 'xor', 'draws': 890, 'inverts': 700},
           '1070': {'kind': 'orand', 'draws': 40, 'keeps': 40, 'clears': 0}, '3000': {'kind': 'xor', 'draws': 890, 'inverts': 700}}
    got = masked_draws(see)
    if got['1015']['inverts'] or got['1070']['keeps'] or got['3000']['inverts'] != 700 or see['1015']['inverts'] != 700:
        bad.append('masked_draws: %r' % got)
    return bad


def selfcheck_a1():
    """Made-up machine states for the A1 design faults -> failures: stores made while a routine uses SP as a data pointer stay
    that routine's (a CALLed one, and an LD SP at top level), a stack reset is not taken for one; a back buffer writer is
    named by the drawer that owns its helper's writes; a tile-code map read by a compositor is flagged, a plain buffer is not."""
    from types import SimpleNamespace
    bad = []

    def machine(code):
        mem = bytearray(0x10000)
        for a, bs in code.items():
            mem[a:a + len(bs)] = bytes(bs)
        R = [0] * 32
        t = PlotTracker()
        t.on_sim(SimpleNamespace(registers=R, memory=mem))

        def step(pc, sp, writes=()):
            R[12] = sp
            t.before(pc)
            for a in writes:
                t.on_write(a, 0xFF, pc, mem)
            t.after(pc, 4)
        return t, step
    # a CALLed plotter with a stack low in memory loads SP with its graphic above it (POP runs), stores, then restores SP
    t, step = machine({0x8000: [0xCD, 0x00, 0x90], 0x9000: [0x31, 0x00, 0xC0], 0x9003: [0xE1], 0x9004: [0x00],
                       0x9007: [0xED, 0x7B, 0x00, 0x91], 0x900B: [0xC9], 0x8003: [0x00]})
    for pc, sp, w in ((0x8000, 0x6000, ()), (0x9000, 0x5FFE, ()), (0x9003, 0xC000, (0x4000,)), (0x9004, 0xC002, (0x4001, 0x7000)),
                      (0x9007, 0xC002, ()), (0x900B, 0x5FFE, ()), (0x8003, 0x6000, (0x4002,))):
        step(pc, sp, w)
    if (t.pix[0x9000], t.pix['top'], t.stack, t.borrow) != (2, 1, [], None) or ((0x9000,), 0x9004) not in t.ram[0x7000 >> 6]:
        bad.append('SP as a data pointer: stores %r, stack %r, borrow %r, RAM writers %r' % (dict(t.pix), t.stack, t.borrow,
                                                                                            dict(t.ram[0x7000 >> 6])))
    # a CALL whose routine POPs its return address and jumps back, 5,000 times: the pile and the chain kept with a write stay
    # short; 40 real nested CALLs (under both limits) are kept whole and unwind one by one
    t, step = machine({0x8000: [0xCD, 0x00, 0x90], 0x9000: [0xE1], 0x9001: [0xC3, 0x00, 0x80]})
    for k in range(5000):
        for pc, sp, w in ((0x8000, 0x6000, ()), (0x9000, 0x5FFE, ()), (0x9001, 0x6000, (0x7000,))):
            step(pc, sp, w)
    chains = [k[0] for c in t.ram.values() for k in c]
    if len(t.stack) > 2000 or max(map(len, chains)) > 200 or len(chains) > 200 or t.calls[0x9000][0x8000] != 5000:
        bad.append('dropped return addresses: %d frames, %d chains, the longest %d' % (len(t.stack), len(chains), max(map(len, chains))))
    t, step = machine({**{0x8000 + 16 * k: [0xCD, (16 * k + 16) & 0xFF, 0x80 + (16 * k + 16 >> 8)] for k in range(40)}, 0x8280: [0x00, 0xC9]})
    for k in range(40):
        step(0x8000 + 16 * k, 0x6000 - 2 * k)
    step(0x8280, 0x6000 - 80, (0x7000,))
    whole = tuple(0x8010 + 16 * k for k in range(40))
    if t.chain != whole or list(t.ram[0x7000 >> 6]) != [(whole, 0x8280)]:
        bad.append('40 nested CALLs: a chain of %d' % len(t.chain))
    for k in reversed(range(40)):
        step(0x8003 + 16 * k, 0x6000 - 2 * k)
    if t.stack or t.chain != ('top',):
        bad.append('40 nested CALLs did not unwind: %r' % t.stack)
    # the same at top level: the LD SP site stands for the routine; SP back near the stack ends it
    t, step = machine({0x8100: [0x31, 0x00, 0xC0], 0x8103: [0xE5], 0x8104: [0xF9], 0x8105: [0x00]})
    for pc, sp, w in ((0x8100, 0x6000, ()), (0x8103, 0xC000, (0x4000,)), (0x8104, 0xBFFE, (0x4001,)), (0x8105, 0x6000, (0x4002,))):
        step(pc, sp, w)
    if (t.pix[0x8100], t.pix['top'], t.sp_sites, t.stack) != (2, 1, {0x8100}, []):
        bad.append('LD SP at top level: stores %r, sites %r, stack %r' % (dict(t.pix), t.sp_sites, t.stack))
    # a stack reset inside a routine (LD SP back to the stack top) is a stack move, not a data pointer: the frames unwind
    t, step = machine({0x8000: [0xCD, 0x00, 0x90], 0x9000: [0x31, 0x00, 0x60], 0x9003: [0x00]})
    for pc, sp, w in ((0x8000, 0x6000, ()), (0x9000, 0x5FFE, ()), (0x9003, 0x6002, (0x4000,))):
        step(pc, sp, w)
    if t.borrow is not None or t.stack or t.pix['top'] != 1:
        bad.append('stack reset taken for a data pointer: borrow %r, stack %r, %r' % (t.borrow, t.stack, dict(t.pix)))
    # back buffer owners by the code that stores: a drawer at 0xAFFD reached by JP under main loop frame 0x87C9 is named, not
    # 0x87C9; a scroller 0x8138 CALLed from it keeps its name and says what it ran under; a main-loop store stays 0x87C9's
    ents = {0x87C9, 0x8138, 0xAFFD, 0x9000}
    own, under = buffer_owners({((0x87C9,), 0xB0D0): 300, ((0x87C9, 0x8138), 0x8170): 500, ((0x87C9,), 0x87D0): 20,
                                (('top',), 0xB0D0): 7, 0xA000: 5}, ents)
    if dict(own) != {0xAFFD: 300, 0x8138: 500, 0x87C9: 20, 'top': 7, 0xA000: 5} or dict(under[0xAFFD]) != {0x87C9: 300} \
            or dict(under[0x8138]) != {0x87C9: 500}:
        bad.append('back buffer owners: %r %r' % (dict(own), dict(under)))

    class Bb:                                              # copier 0x9000 shows 0xC000-0xC07F
        src = {0x9000: collections.Counter({0xC000 >> 6: 50, 0xC040 >> 6: 50})}
        ram = {0xC000 >> 6: collections.Counter({((0x87C9,), 0xB0D0): 300, ((0x87C9, 0x8138), 0x8170): 50, ((0x9000,), 0x9004): 9})}
        calls = {e: {} for e in ents}
    got = back_buffer_writers(Bb, [{'routine': 0x9000, 'pixel_bytes': 100, 'block_copy_bytes': 90}], {})
    if not got or '(0xAFFD) 300 bytes into 0xC000-0xC07F (run under 0x87C9)' not in got[0] or '(0x87C9) 300' in got[0] \
            or '(0x9000) 9' in got[0]:
        bad.append('back buffer writers: the drawer is not named over the frame that was running: %r' % got)
    # tile-layer map: compositor 0x9000 reads a 512-byte code map (0xFF = empty, codes 0-9) and 1K of tile graphics
    mem = bytearray(0x10000)
    for i in range(512):
        mem[0x6000 + i] = 0xFF if i % 5 else i % 7
    import random
    rnd = random.Random(7)
    mem[0xE000:0xE400] = bytes(rnd.randrange(256) for _ in range(1024))
    mem[0x7000:0x7200] = bytes(rnd.randrange(256) for _ in range(512))      # a plain pixel buffer: many values

    class Tl:
        src = {0x9000: collections.Counter({g: 40 for g in list(range(0x6000 >> 6, 0x6200 >> 6)) + list(range(0xE000 >> 6, 0xE400 >> 6))}),
               0x9100: collections.Counter({g: 40 for g in list(range(0x7000 >> 6, 0x7200 >> 6)) + list(range(0xE000 >> 6, 0xE400 >> 6))})}
        ram = {g: collections.Counter({((0x7400, 0xA6FF), 0xA719) if g < 0x7000 >> 6 else ((0x7400, 0xB000), 0xB010): 6})
               for g in list(range(0x6000 >> 6, 0x6200 >> 6)) + list(range(0x7000 >> 6, 0x7200 >> 6))}
        calls = {0x7400: {}, 0xA6FF: {}, 0xB000: {}}
    rows = [{'routine': 0x9000, 'pixel_bytes': 6000, 'block_copy_bytes': 0}, {'routine': 0x9100, 'pixel_bytes': 6000, 'block_copy_bytes': 0},
            {'routine': 0x9200, 'pixel_bytes': 6000, 'block_copy_bytes': 6000}]
    js = {}
    got = tile_layer_maps(Tl, rows, mem, js)
    if len(got) != 1 or 'reads 0x6000-0x61FF' not in got[0] or 'most often 0xFF' not in got[0] or '0xA6FF 48 bytes' not in got[0] \
            or [x['routine'] for x in js['tile_layer_maps']] != [0x9000]:
        bad.append('tile-layer map: %r' % got)
    return bad


def exec_ranges(flags, bit, gap=3):
    """[[lo, hi]] of the flat indexes whose flag has `bit` (memscan EXEC: an instruction started there), runs joined over
    gaps of up to `gap` bytes (the operands of one instruction). survey.json `executed`: did a routine ever run."""
    out = []
    for i, f in enumerate(flags):
        if f & bit:
            if out and i - out[-1][1] <= gap + 1:
                out[-1][1] = i
            else:
                out.append([i, i])
    return out


def shown_screens(screens, shown):
    """screens: [bank 5's range, bank 7's]; shown: {5: frames, 7: frames} on show (None: 48K) -> the ranges that were the
    picture (a game that shows bank 7 throughout keeps its own RAM in bank 5)."""
    if not shown or not shown[7]:
        return screens[:1]
    return screens if shown[5] else screens[1:]


def _idle_frames(blocks, stop):
    """Frames among the first `stop` of a recording that carry no fetched instructions: SkoolKit's replay steps over them
    without a frame of its own, so a run to --stop N reports N minus these."""
    from skoolkit.rzxplay import InputRecording
    n = 0
    for b in blocks:
        if isinstance(b.obj, InputRecording):
            n += sum(1 for f in b.obj.frames[:stop or None] if f.fetch_counter <= 0)
    return n


def rank_routines(pix, attr):
    """Routines that wrote screen bytes, most bytes first; equal totals by address (ascending; 'top' / 'ISR' after the
    addresses), so the order does not depend on set order, which differs between interpreters."""
    return sorted(set(pix) | set(attr), key=lambda r: (-(pix[r] + attr[r]), not isinstance(r, int), r if isinstance(r, int) else str(r)))


def first_look(nfr, stop, whole):
    """True when a recording of nfr frames gets only the first look: long, no --stop given, whole recording not asked for."""
    return nfr > LONG and not stop and not whole


OWN_REACH = 0x800       # bytes: a store belongs to the nearest routine entry at most this far below it


def ram_key(k):
    """A PlotTracker.ram key -> (chain, store pc or None). Keys: (chain, pc); older or made-up ones: a chain, or a routine."""
    if isinstance(k, tuple) and len(k) == 2 and isinstance(k[0], tuple):
        return k
    return (k if isinstance(k, tuple) else (k,)), None


def code_owner(pc, chain, entries):
    """The routine whose code holds the store at pc: the nearest routine entry (sorted list) at or below it, within OWN_REACH.
    The shadow stack's innermost frame says less: a drawer reached by JP, or a frame left by code that drops return addresses,
    charges its stores to a main loop. No pc, no entry near, or no frame running ('top', the handler): the innermost frame."""
    import bisect
    r = chain[-1]
    if pc is None or not isinstance(r, int):
        return r                                           # outside any CALL or in the handler: no frame to correct
    i = bisect.bisect_right(entries, pc)
    return entries[i - 1] if i and entries[i - 1] != r and pc - entries[i - 1] <= OWN_REACH else r


def buffer_owners(writes, entries=()):
    """{ram key: bytes} of the writes into one buffer (ram_key) and the routine entries seen (CALL targets) ->
    (Counter owner -> bytes, {owner: Counter routine it ran under -> bytes}). The owner is the routine whose code makes
    the stores (code_owner), so the figure drawer is named, not the main loop or the innermost CALL that was running."""
    entries = sorted(e for e in entries if isinstance(e, int))
    own, under = collections.Counter(), collections.defaultdict(collections.Counter)
    for k, n in writes.items():
        chain, pc = ram_key(k)
        w = code_owner(pc, chain, entries)
        own[w] += n
        i = chain.index(w) if w in chain else len(chain)
        if i > 0 and chain[i - 1] != 'top':
            under[w][chain[i - 1]] += n
    return own, under


MIN_BUFFER = 128        # bytes of a copier's source span below which it is a variable block (or one tiny figure), not a buffer


def back_buffer_writers(pt, routines, js, top=6):
    """Routines that write the RAM a block copier reads: the figure and scenery drawers of a back-buffer game, which never
    write the screen and so are missing from the screen-writer table. A copier: a screen writer whose pixel bytes are at least
    half block copies (LDIR / LDI / PUSH). Each is named by the routine whose code makes the stores (buffer_owners), with the
    routine it ran under. -> lines; js['back_buffer_writers'] = [{routine, bytes, copier, span, called_from}]."""
    ram, got, small, once = getattr(pt, 'ram', {}), [], [], []
    entries = set(getattr(pt, 'calls', {})) | set(getattr(pt, 'sp_sites', ()))
    for r in routines:
        if not isinstance(r['routine'], int) or not r['pixel_bytes'] or r['block_copy_bytes'] * 2 < r['pixel_bytes']:
            continue
        for lo, hi, _ in _spans(pt.src.get(r['routine'], {})):
            chains = collections.Counter()
            fed = getattr(pt, 'fed', None)
            written = [g for g in range(lo >> 6, (hi >> 6) + 1) if ram.get(g)]
            if fed is None:
                for g in written:
                    chains.update(ram[g])
            else:
                # what this copier read there, by who wrote it between two of its reads: memory that another part of the game uses
                # for something else at another time, or that was unpacked once, is not its buffer
                got_ = {g: fed[r['routine']][g] for g in written if g in fed.get(r['routine'], {})}
                live = [x for x in got_.values() if len(x[1]) >= BUFFER_FRAMES]
                if got_ and not live:
                    once.append('0x%04X-0x%04X (read by %s)' % (lo, hi, _h(r['routine'])))
                    continue
                for x in live:
                    chains.update(x[0])
            who, callers = buffer_owners(chains, entries)
            who.pop(r['routine'], None)                    # the copier's own writes (a clear of its buffer) are not drawing
            if who and hi - lo + 1 < MIN_BUFFER:           # said, not named a buffer: variables read while drawing look alike
                small.append('0x%04X-0x%04X (read by %s, written by %s)' % (lo, hi, _h(r['routine']), ', '.join(
                    '0x%04X' % w for w, _ in who.most_common(3) if isinstance(w, int)) or 'no routine'))
                continue
            got += [{'routine': w, 'bytes': c, 'copier': r['routine'], 'span': [lo, hi],
                     'called_from': [k for k, _ in callers[w].most_common(2)]} for w, c in who.most_common(top)]
    js['back_buffer_writers'] = got
    note = ['- Not taken as back buffers (under %d bytes: variables, or at most one tiny figure composed off screen): %s.'
            % (MIN_BUFFER, '; '.join(small[:4]))] if small else []
    if once:
        note.append('- Not taken as back buffers (new content read there in fewer than %d frames: unpacked or copied there once, then shown): %s.'
                    % (BUFFER_FRAMES, '; '.join(once[:4])))
    if not got:
        return note
    by = collections.OrderedDict()                         # one clause per copier, its writers summed over its source spans
    for x in got:
        w = by.setdefault(x['copier'], collections.OrderedDict()).setdefault(x['routine'], [0, x['span'][0], x['span'][1], []])
        w[0], w[1], w[2] = w[0] + x['bytes'], min(w[1], x['span'][0]), max(w[2], x['span'][1])
        w[3] += [k for k in x['called_from'] if k not in w[3]]
    name = lambda r: _h(r) + bank_word(pt, r) if isinstance(r, int) else ('code outside any CALL' if r == 'top' else 'the interrupt handler')
    hex_ = lambda r: '0x%04X' % r + bank_word(pt, r) if isinstance(r, int) else name(r)
    more = lambda cf: ' (run under %s)' % ', '.join(map(hex_, cf[:2])) if cf else ''
    return ['- Back buffer writers (they write the RAM a block copier shows, never the screen, so the screen-writer table '
            'below cannot list them, and its plotter row may be a glyph or score printer; each named by the routine whose code makes '
            'the stores, not the CALL that was running; guesses from counts: read each with `dis` '
            'before the design names it): %s.' % '; '.join(
                'copied by %s: %s' % (_h(c), ', '.join('%s %d bytes into 0x%04X-0x%04X%s' % (name(r), b, lo, hi, more(cf))
                                                       for r, (b, lo, hi, cf) in sorted(ws.items(), key=lambda kv: -kv[1][0])[:4]))
                for c, ws in by.items())] + note


MAP_MIN, MAP_GRANULE_CODES, TILE_VALUES = 256, 16, 128   # map span bytes; codes in a 64-byte map granule; tile data values
MAP_READS = 32          # reads of a 64-byte granule for it to count in tile_layer_maps (a map is read once per cell drawn)


def _runs(gs):
    """Sorted granules -> [[first, last]] of contiguous runs."""
    out = []
    for g in gs:
        if out and g == out[-1][1] + 1:
            out[-1][1] = g
        else:
            out.append([g, g])
    return out


def tile_layer_maps(pt, routines, mem, js, top=2):
    """A tile-layer compositor: a screen writer (not a block copier) that reads (1) a map: RAM other routines write during the
    run whose bytes are few small codes (at most MAP_GRANULE_CODES values per 64 bytes: a layer cleared to one value and written
    sparsely), and (2) tile graphics: RAM nothing writes, of many values (the tiles the codes index). The figures of such a game
    can exist only as codes in a map, so the pixel tools never see them and the screen writer looks like the copier of a back
    buffer. Granules are judged one by one, so a pointer area read a million times beside the map neither hides nor joins it.
    -> lead lines; js['tile_layer_maps'] = [{routine, map, codes, common, tiles, writers}]."""
    got, ram = [], getattr(pt, 'ram', {})
    entries = set(getattr(pt, 'calls', {})) | set(getattr(pt, 'sp_sites', ()))
    for r in routines:
        a = r['routine']
        if not isinstance(a, int) or not r['pixel_bytes'] or block_pixel_bytes(r) * 2 >= r['pixel_bytes']:
            continue
        read = [g for g, n in pt.src.get(a, {}).items() if n >= MAP_READS and g >= 0x5B00 >> 6]
        written = lambda g: any(ram_key(k)[0][-1] != a for k in ram.get(g, {}))
        maps = [g for g in read if written(g) and len(set(mem[g << 6:(g << 6) + 64])) <= MAP_GRANULE_CODES]
        tiles = [(lo, hi) for lo, hi in _runs(sorted(g for g in read if not ram.get(g)))
                 if len(set(mem[lo << 6:(hi << 6) + 64])) >= TILE_VALUES]
        if not tiles:
            continue
        spans = sorted(((lo, hi) for lo, hi in _runs(sorted(maps)) if (hi - lo + 1) * 64 >= MAP_MIN), key=lambda x: x[0] - x[1])
        for lo, hi in spans[:top]:
            vals = collections.Counter(mem[lo << 6:(hi << 6) + 64])
            writes = collections.Counter()
            for g in range(lo, hi + 1):
                writes.update(ram.get(g, {}))
            who = buffer_owners(writes, entries)[0]
            who.pop(a, None)
            got.append({'routine': a, 'map': [lo << 6, (hi << 6) + 63], 'codes': len(vals), 'common': vals.most_common(1)[0][0],
                        'tiles': [[t[0] << 6, (t[1] << 6) + 63] for t in sorted(tiles, key=lambda t: t[0] - t[1])[:2]],
                        'writers': [[w, k] for w, k in who.most_common(4)]})
    js['tile_layer_maps'] = got
    hex_ = lambda r: '0x%04X' % r if isinstance(r, int) else ('code outside any CALL' if r == 'top' else 'the interrupt handler')
    return ['- Tile-layer map (lead, from read patterns): screen writer %s reads 0x%04X-0x%04X, %d distinct byte values (small '
            'codes, most often 0x%02X) that other code writes, and tile data nothing writes at %s: it may compose the screen '
            'from tile codes, so figures can exist only as codes in this map (no pixel tool sees them) and a back buffer / copier '
            'reading above may be wrong. The map\'s writers: %s; `scan --range 0x%04X-0x%04X --writers` lists their stores.' % (
                _h(x['routine']), x['map'][0], x['map'][1], x['codes'], x['common'],
                ', '.join('0x%04X-0x%04X' % tuple(t) for t in x['tiles']),
                ', '.join('%s %d bytes' % (hex_(w), k) for w, k in x['writers']) or 'none named', x['map'][0], x['map'][1])
            for x in got]


def joystick_section(z80, out, js, executed=None):
    """The survey's "## Joystick" lines (nexclash/joyauto): what the game has and the route; js['joystick'] the facts.
    The keys come from the machine player's report beside the survey folder, where there is one."""
    from . import controls, joyauto, z80tonex as zt
    try:
        snap = zt.load_snapshot(z80)
        rep = controls.discover_report(os.path.dirname(os.path.abspath(out)))
        record = controls.from_discover(rep) if rep else None
        found = joyauto.look(snap.banks, snap.is128, record, executed=executed)
        js['joystick'] = dict(found, route=joyauto.plan(found, record)[0])
        from . import mouse
        seen = mouse.look(snap.banks)
        js['mouse'] = seen
        return joyauto.report(found, record) + mouse.report(seen)
    except (ValueError, OSError, KeyError) as e:
        return ['## Joystick', '- not looked at: %s' % e]


START_FRAMES = 300      # a free run shorter than this does not look for start keys


def recognised(z80):
    """Does a detector or profile know this snapshot? (The survey then stops at the name, unless --full.)"""
    from skoolkit.snapshot import Snapshot
    from .engines import find
    from .identify import identify
    try:
        s = Snapshot.get(z80)
        return bool(find(s, argparse.Namespace(engine=None))) or \
            len(s.ram(-1)) != 0x20000 and identify(s.memory[0:65536]).get('engine') not in (None, 'unknown')
    except Exception:                                       # noqa: BLE001 - the survey itself says what is wrong with it
        return True


def choose_parts(z80, rzx, out, stop, part, js, log):
    """A recording made of several parts (a tape or a level loaded in between; the first is often only a menu): the part that holds play is
    cut out and surveyed from its own start state. -> (snapshot, recordings, {recording: its parts, or the recording it was cut from: the
    cut file}, lines). A recording of one part, or whose first part holds the play, stays as it is."""
    from . import recproof, rzx as RZ
    keep, parted, lines, files = z80, {}, [], []
    for i, r in enumerate(rzx):
        try:
            measured = recproof.play_parts(r, stop) if RZ.autosave_snapshots(r) else []
        except Exception as e:                              # noqa: BLE001 - as before: the first part
            log('survey: the parts of %s could not be measured (%s)' % (os.path.basename(r), e))
            measured = []
        files.append(r)
        if len(measured) < 2:
            continue
        parted[r] = measured
        k = recproof.best_part(measured)
        if part is not None:
            at = [j for j, p in enumerate(measured) if p['segment'] == part]
            if not at:
                raise ValueError('%s has no part at segment %d (parts at %s)' % (os.path.basename(r), part, ', '.join(str(p['segment']) for p in measured)))
            k = at[0]
        js.setdefault('recording_parts', []).append([os.path.basename(r)] + [p['frames'] for p in measured])
        js.setdefault('parts', []).append({'recording': os.path.basename(r), 'surveyed': measured[k]['segment'], 'parts': measured})
        if not k:
            continue
        seg = measured[k]['segment']
        files[-1] = recproof.part(r, os.path.join(out, '%s_part%d.rzx' % (os.path.splitext(os.path.basename(r))[0], seg)), seg)
        parted[r] = files[-1]
        if not i:                                          # the snapshot of the survey is the start of what it replays
            keep = os.path.join(out, '%s_part%d.z80' % (os.path.splitext(os.path.basename(z80))[0], seg))
            recproof.start_z80(files[-1], keep)
        msg = ('%s holds %d parts, each from its own start state (a tape or a level loaded in between). Surveyed: the one at segment %d, %d '
               'frames (%s), from its own start state%s. The others: %s. Another one: --part SEGMENT.' % (
                   os.path.basename(r), len(measured), seg, measured[k]['frames'], 'asked for' if part is not None else 'the first that holds long play',
                   ' (%s)' % os.path.basename(keep) if not i else '',
                   '; '.join('%d: %d frames, figures moving in %d' % (p['segment'], p['frames'], p['play']) for j, p in enumerate(measured) if j != k)))
        log('survey: ' + msg)
        lines.append('- PARTS ' + msg)
    return keep, files, parted, lines


def picture_tables(mem, raw, flags, is128, out7ffd, pictables):
    """(survey.json rows, lines): the game's lists of pictures (nexclash.pictables) of which this run read some."""
    from .memscan import EXEC, READ
    top = getattr(mem, 'o7ffd', out7ffd) & 7 if is128 else 0
    banks = getattr(mem, 'banks', None) if is128 else None
    low = [raw(a) for a in range(0xC000)]                  # past the trackers: a search is not a read by the game
    found = []
    for b in ([top] + [b for b in range(8) if b not in (top, 2, 5)] if banks else [None]):
        view = low + (list(banks[b]) if b is not None else [raw(a) for a in range(0xC000, 0x10000)])
        off = (b or 0) * 0x4000
        flag = lambda a, bit: a < 0x10000 and flags[a if a < 0xC000 else a + off] & bit
        for t in pictables.find(view, lambda a: flag(a, READ), lambda a: flag(a, EXEC), ((pictables.LOW if b in (None, top) else 0xC000, 0x10000),)):
            found.append(dict(t, bank=b) if b is not None and t['lo'] >= 0xC000 else t)
    found.sort(key=lambda t: (-t['read'], -len(t['pictures'])))
    return found[:12], pictables.lines(found[:6])


HOLDS = 0.9                 # share of the code the recording ran that the given file holds: under it, said
PIECE = 8                   # bytes of code looked for anywhere in the file when it is not at its own address


def code_of_file(path, mem, sc, is128, js):
    """One line when the file given to the survey does not hold the code the recording ran: a recording filed under a title can be another
    program (a remake, another version), or the file is a state from before the game was unpacked."""
    from skoolkit.snapshot import Snapshot
    from .memscan import EXEC, WRITE
    ram = Snapshot.get(path).ram(-1)                       # 48K, or banks 0-7
    big = len(ram) == 0x20000
    lay = {5: 0x4000, 2: 0x8000}
    get = (lambda b, o: ram[b * 0x4000 + o]) if big else (lambda b, o: ram[{5: 0, 2: 0x4000, 0: 0x8000}[b] + o] if b in (5, 2, 0) else None)
    banks = getattr(mem, 'banks', None) if is128 else None
    same, runs, last = 0, [], None
    for i, f in enumerate(sc.flags):
        if i < 0x5B00 or f & (EXEC | WRITE) != EXEC:       # code the game never wrote over: it is what the recording began with
            continue
        b, o = (5, i - 0x4000) if i < 0x8000 else (2, i - 0x8000) if i < 0xC000 else divmod(i - 0xC000, 0x4000)
        v = banks[b][o] if banks else mem[i]
        same += get(b, o) == v
        if last == i - 1:
            runs[-1].append(v)
        else:
            runs.append([v])
        last = i
    total = sum(map(len, runs))
    if total < 256:
        return []
    out = {'code_bytes': total, 'same': same}
    js['file_holds_code'] = out
    if same >= HOLDS * total:
        return ['- The file given holds the code this recording ran: %d of %d bytes.' % (same, total)]
    whole = bytes(ram)
    pieces = [bytes(r[k:k + PIECE]) for r in runs for k in range(0, len(r) - PIECE + 1, PIECE)]
    hit = sum(p in whole for p in pieces)
    out.update(pieces=len(pieces), found=hit)
    return ['- WARNING: THE FILE GIVEN HOLDS ONLY %d OF THE %d BYTES OF CODE THIS RECORDING RAN (%d of %d short pieces of it stand anywhere in '
            'the file). %s Everything below is about the recording\'s program.' % (
                same, total, hit, len(pieces), 'Most of the code is there at other addresses or in another bank: another version, or a state '
                'before the game moved it.' if hit > .5 * len(pieces) else 'Another program under the same title, another version, or a state from '
                'before the game was loaded or unpacked: look at both title screens (`python -m nexclash.recproof FILE REC.rzx`).')]


def survey(z80, rzx=None, out=None, stop=None, frames=None, keys=None, top=6, log=print, full=False, fresh=False,
           plain=True, preview=True, whole=False, contended=False, part=None):
    from skoolkit.snapshot import Snapshot, SnapshotError
    from . import snapinfo, memscan, isrinfo, preview as P, build as B, z80tonex as zt, nextboot, surveypred, surveyclash, codescan, recproof, tailplace, pictables, walkers, borders
    from .simrun import run
    from .identify import identify
    from .engines import find
    name = os.path.splitext(os.path.basename(z80))[0]
    out = out or os.path.join(os.path.dirname(os.path.abspath(z80)), name + '_survey')
    os.makedirs(out, exist_ok=True)
    inputs = {'z80': _md5(z80), 'rzx': [_md5(r) for r in rzx or []], 'coverage_revision': 12,
              'args': [stop, frames, keys, top, bool(full)] + ([] if plain else ['no-plain']) + ([] if preview else ['no-preview']) + (['contended'] if contended else []) +
              (['part %d' % part] if part is not None else [])}
    old_js, old_md = os.path.join(out, 'survey.json'), os.path.join(out, 'survey.md')
    if not fresh and os.path.exists(old_js) and os.path.exists(old_md):
        try:
            js = json.load(open(old_js))
        except ValueError:
            js = {}
        if js.get('inputs') == inputs:                      # same files, same arguments: minutes saved
            log('survey: reusing %s (same snapshot, recordings and arguments; --fresh runs it again)' % old_md)
            return open(old_md).read(), js
    md, js = [], {'game': name, 'inputs': inputs}
    say = md.append
    tape = tape_advice(z80)
    if tape:
        return refusal(name, out, inputs, 'not-a-snapshot', 'not supported: ' + tape, log)
    given, parted, part_lines = z80, {}, []
    if rzx and (full or not recognised(z80)):              # a known game is only named: nothing is replayed
        z80, rzx, parted, part_lines = choose_parts(z80, rzx, out, None if whole else max(stop or 0, FIRST_LOOK), part, js, log)
    try:
        s = Snapshot.get(z80)
    except SnapshotError as e:
        return refusal(name, out, inputs, 'unreadable-snapshot',
                       'not supported: unreadable snapshot (%s); if it came out of a recording (rzx extract) the embedded '
                       'snapshot is cut short: ask for the game\'s own snapshot or a new recording' % e, log)
    if getattr(s, 'machine', '') is None:                       # SkoolKit models 48K / 128K / +2 only; no Machine, no detector can read it
        return refusal(name, out, inputs, 'unsupported-hardware',
                       'not supported: %s snapshot: the toolkit simulates 48K, 128K and +2 only (no Pentagon timing, '
                       'no +2A / +3 1FFD paging), so nothing is replayed or converted. Take the snapshot on a 48K or 128K '
                       'setting in the emulator and record again' % hardware_name(s) + LOAD_HINT, log)
    is128 = len(s.ram(-1)) == 0x20000
    js['machine'] = '128K' if is128 else '48K'
    say('# Survey: %s (%s)' % (name, '128K' if is128 else '48K'))
    say('Read this first (PLAYBOOK stage 0). Raw numbers: survey.json. Commands to dig further: PLAYBOOK 2-3.')
    say('')
    say('## Snapshot (inspect)')
    say('```\n' + snapinfo.report(z80) + '\n```')

    # engine
    eng = find(s, argparse.Namespace(engine=None))
    prof = identify(s.memory[0:65536]) if not is128 else {'engine': None}
    js['engine'] = eng.__name__.split('.')[-1] if eng else prof.get('engine')
    say('## Engine')
    if eng:
        say('KNOWN dedicated engine `%s`: `python nexclash.py auto %s --rzx R --no-record` builds it; no new engine needed.'
            % (js['engine'], os.path.basename(z80)))
    elif prof.get('engine') not in (None, 'unknown'):
        say('Generic engine `%s` (identify): `python nexclash.py auto` builds it.' % prof['engine'])
    else:
        say('Unknown: no detector in nexclash/engines.py and no TID / Dizzy 1 signature -> stage 1 (a new engine).')
    say('')
    md.extend(joystick_section(z80, out, js) + [''])

    if js['engine'] not in (None, 'unknown') and not full:
        js['mode'] = 'recognition-only'
        say('Recognition only: no recording replay, conversion or verification was run.')
        say('Use --full to investigate this known game; use auto to build and check it.')
        text = '\n'.join(md) + '\n'
        open(os.path.join(out, 'survey.md'), 'w').write(text)
        json.dump(js, open(os.path.join(out, 'survey.json'), 'w'), indent=1)
        return text, js
    js['mode'] = 'full'

    # recordings
    rz, rec_frames, idled = [], [], 0
    if rzx:
        from skoolkit.rzxplay import parse_rzx
        from . import rzx as RZ
        say('## Recordings')
        md.extend(part_lines)
        for r in rzx:
            blocks = parse_rzx(r)
            nsnap = sum(1 for b in blocks if isinstance(b.obj, Snapshot))
            nfr = sum(int.from_bytes(b.data[5:9], 'little') for b in blocks if b.data[0] == 0x80)
            rec_frames.append(nfr)
            if first_look(nfr, stop, whole):
                stop = FIRST_LOOK                           # the first look, never a 30-minute replay by default
                inputs['args'][0] = stop
                msg = ('%s: %d frames (%d min of play): running the FIRST LOOK only, the first %d frames (the survey\'s GATE line '
                       'decides for these frames). The whole recording takes about %d min: python -m nexclash.survey %s --rzx %s '
                       '--whole-recording' % (os.path.basename(r), nfr, nfr // 3000, FIRST_LOOK, nfr // 1500 + 1,
                                              os.path.basename(z80), os.path.basename(r)))
                log('survey: ' + msg)
                say('- FIRST LOOK ' + msg)
            auto = RZ.autosave_snapshots(r)
            if auto:               # analyse() (the plain build's tail proof) desyncs on autosave snapshots
                r2 = os.path.join(out, os.path.splitext(os.path.basename(r))[0] + '_stripped.rzx')
                RZ.strip(r, r2)
            say('- %s: %s' % (os.path.basename(r), 'autosave snapshots: %d, stripped -> %s' % (auto, os.path.basename(r2))
                              if auto else 'no autosave snapshots' + (
                                  ' (%d recorder episodes, each from its own snapshot)' % nsnap if nsnap > 1 else '')))
            pieces = [] if r in parted.values() else [(p['segment'], 0, p['frames']) for p in parted[r]] if r in parted else []
            if len(pieces) > 1:                            # a tape loaded in between: the stripped replay loses sync there
                msg = ('%s: WARNING: %d of its snapshots are new starts, not autosaves: parts of %s frames. Only the first, %d frames, is '
                       'analysed: no later part holds clearly more play. Another one: --part SEGMENT, one of %s (0 = the first)' % (
                           os.path.basename(r), len(pieces) - 1, ', '.join(str(n) for _, _, n in pieces), pieces[0][2],
                           ', '.join(str(k) for k, _, _ in pieces)))
                log('survey: ' + msg)
                say('  - ' + msg)
                js.setdefault('recording_parts', []).append([os.path.basename(r)] + [n for _, _, n in pieces])
            idle = _idle_frames(blocks, stop)
            idled += idle
            if idle:
                say('  - %d of the first %s recording frames hold no emulated time (the emulator was paused or lagging): '
                    'the replay skips them, so "frames analysed" reads %d lower than --stop and is not a cut-short replay.'
                    % (idle, stop or 'all', idle))
            rz.append(r2 if auto else r)
        say('')

    # the combined pass
    start = None
    if not rz and keys is None and (frames or 500) >= START_FRAMES:
        from . import startkeys
        try:
            start = startkeys.find(z80)
        except Exception as e:                              # noqa: BLE001 - a help, never a stop
            log('survey: start keys not tried (%s)' % e)
        else:
            keys = start['keys'] or None
            js['start_keys'] = dict(start, used=bool(keys))
    log('survey: analysis pass (memory, screen writers, interrupts, plot routines) ...')
    screens = ['0x4000-0x5AFF'] + (['bank7:0xC000-0xDAFF'] if is128 else [])      # both watched; what was shown is listed
    watch = [(x, set(memscan.parse_range(x, is128))) for x in screens]
    sc, it, pt, mt = memscan.Scanner(None, watch), isrinfo.IsrTracker(), PlotTracker(), surveypred.Tracker()
    ct = surveyclash.Tracker(pt)                              # after pt: it reads pt's call stack
    smc = codescan.SmcTracker()
    from . import bank128, nextports
    ports = nextports.Tap()                                   # the game's OUTs that reach Next hardware
    bt, wt, brt = BeamTracker(), walkers.Tracker(), borders.Tracker()
    probe = None
    if not rz and not contended:
        from .contended import timing_probe
        probe = js['timing_probe'] = timing_probe(z80, min(120, frames or 500), keys)
    pg = bank128.PagingTracker()                              # 128K: 7FFD writes, the screen on show (inert on 48K)
    total = min(sum(rec_frames), stop or sum(rec_frames)) if rz else (frames or 500)
    mo = [P.Moments()] if preview else []                    # screens.png: from this pass, no second replay
    hooks = Multi(sc, it, pt, mt, ct, smc, ports, bt, wt, brt, FrameLine(total, log), *mo, *([pg] if is128 else []))
    if contended and not rz:                                  # (a recording holds its machine's timing already)
        from .contended import contended_run
        n = contended_run(z80, frames or 500, hooks, keys)[0]
    else:
        n = run(z80, rz or None, hooks, frames=frames, keys=keys, stop=stop)
    mt.finish()
    pt.finish()
    ran_flags = bytes(sc.flags)                             # what the RUN read: the searches below read memory through the same tracker
    js['frames'] = n
    lost = total - n - idled
    if rz and lost > max(100, total // 10):                # said, or an intro passes for the game
        msg = 'WARNING: only %d of the %d recording frames asked for were analysed: the replay ended early (see the desync line)' % (n, total)
        log('survey: ' + msg)
        say('- ' + msg)
    if rz:                         # the window the survey saw against the whole recording (claims that "every routine ran" say it)
        js['recording_frames'] = sum(rec_frames)
        js['window_frames'] = min(stop or sum(rec_frames), sum(rec_frames))      # frames analysed: less by idle frames

    # plain conversion + boot
    log('survey: plain conversion ...')
    plain_nex = os.path.join(out, name + '.nex')
    an, note = None, ''
    static = tailplace.reached(s.memory, [a for a in range(0x4000, 0x10000)
                                          if sc.flags[a if a < 0xC000 or not is128 else a + (s.out7ffd & 7) * 0x4000] & memscan.EXEC])
    if rz and plain:    # 128K too: below 0xC000 (where a tail must end) banks 5 and 2 never move, so 'rd'/'wr' are exact there
        an = memscan.access_scan(sc, is128, s.sp)    # the analysis pass's own access scan: analyse()'s result, no second replay
        an['static'] = static
    elif is128:
        note = ' (128K, no recording: tail not proven - prove it with `scan --range`, PLAYBOOK 1)'
    cap, orig = {}, zt.convert

    def conv(*a, **k):
        cap['c'] = orig(*a, **k)
        return cap['c']
    zt.convert = conv
    cut = bool(rz) and plain and sum(rec_frames) - idled > n + 1       # the rest of the recording may use what these frames left alone
    try:
        where = B.plain(z80, plain_nex, an, log=lambda *x: None) if plain else 'skipped (--no-plain)'
        if cut and an is not None and 'c' in cap:
            log('survey: the start-up tail over the whole recording ...')
            more, again, js['tail_scan'] = tail_over_recording(rz, is128, s.memory, an, lambda: cap['c'],
                                                               lambda: B.plain(z80, plain_nex, an, log=lambda *x: None), log)
            where = (again or where) + more
    except ValueError as e:
        where = 'FAILED: %s%s' % (e, tail_hint(e, is128))
    finally:
        zt.convert = orig
    free_words = {}
    if cut:
        log('survey: the free memory it lists over the whole recording ...')
        free_words, js['free_scan'] = spans_over_recording(rz, sc, is128, log)
    for r in memscan.default_ranges(is128):                 # a free span that code of an untaken path runs or stores in is not free
        for a, b in memscan.listed_spans(sc, r, is128):
            if a < 0xC000 and any(x in static for x in range(a, b + 1)):        # banks above 0xC000: not followed
                free_words[a, b] = free_words.get((a, b), '') + ' ' + tailplace.UNPROVEN
    boot = 'not run'
    if not plain:
        boot = 'not run (--no-plain)'
    elif is128:
        boot = "not run: nextboot.check models 48K start-up only (128K engines bring their own boot check, e.g. midres.boot_check)"
    elif 'c' in cap:
        c = cap['c']
        try:
            bad = nextboot.check(plain_nex, z80, None, (c[1], c[1] + len(c[2])))
            boot = 'OK (registers, RAM, ROM view, paging)' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]
        except Exception as e:                              # noqa: BLE001 - report, do not hide
            boot = 'boot simulation error: %s' % e
    js['plain'] = {'file': os.path.basename(plain_nex), 'tail': where, 'boot': boot}
    say('## Plain conversion')
    say('- %s: %s%s; simulated boot: %s. The user tests it on the Next with the stage-1 question.'
        % (os.path.basename(plain_nex), where, note, boot))
    if zt.rom_note(zt.load_snapshot(z80)):
        js['plain']['rom'] = zt.rom_note(zt.load_snapshot(z80))
        say('- The Next\'s own ROM: %s. Decide it now: a ROM added later changes a build that has been proven.' % js['plain']['rom'])
    say('')

    # what the stage runner reads later (tools/trialchecks.py): the (IM, I) of each accepted interrupt (an IM 2 vector must
    # stay the game's), and the code the recording ran (the approved routines it never ran)
    js['interrupt_modes'] = [{'im': m, 'i': i, 'count': c} for (m, i), c in sorted(it.modes.items(), key=str)]
    js['executed'] = exec_ranges(sc.flags, memscan.EXEC)
    js['written_code'] = recproof.written_ranges(sc.flags, js['executed'], memscan.WRITE)    # the game's own writes into its code
    js['replaced_code'] = memscan.replaced_spans(sc)        # ... that never ran again: not code at the end of the run
    js['overlaid_code'] = memscan.overlaid_spans(sc)        # ... in a block that ran again: two programs at one address
    js['clash'] =dict(ct.numbers(), word=surveyclash.word(ct.numbers()))
    js['measured'] = surveypred.counts(mt, it, n, len(rz), rz and all(f <= (stop or frames or f) for f in rec_frames))
    js['predicates'] = surveypred.measure(js['measured'])
    mem_txt = memscan.report(sc, n, rz or None, keys, None, None, is128, None, more=free_words)[0]
    mem_notes = memory_notes(sc, n, stop, bool(rz), js)     # now: the static searches below read all memory through sc
    scr_txt = memscan.report(sc, n, rz or None, keys, shown_screens(screens, pg.shown if is128 else None), None, is128, watch)[0]
    isr_txt = isrinfo.report(it, n, z80, rz or None, keys)[0]

    # plot routines
    ran = lambda a: _code_ran_near(sc.flags, a, is128)
    rank = rank_routines(pt.pix, pt.attr)
    rows, gaps, routines = [], 0, []
    mem = pt.sim.memory if pt.sim is not None else s.memory
    for r in rank[:top]:
        calls = sum(pt.calls[r].values()) if r not in ('top', 'ISR') else 0
        tc = pt.tcost.get(r, [])
        info = {'routine': r, 'pixel_bytes': pt.pix[r], 'attr_bytes': pt.attr[r], 'block_copy_bytes': pt.block[r],
                'block_copy_pixel_bytes': pt.blockpix[r], 'scroll_pixel_bytes': pt.scrollpix[r],
                'calls': calls, 'frames_active': len(pt.frames_active[r]),
                'callers_seen': {str(k): v for k, v in pt.calls[r].most_common()} if isinstance(r, int) else {},
                'called_from_routines': {str(k): v for k, v in pt.parents[r].most_common(3)} if isinstance(r, int) else {},
                'T_median': int(statistics.median(tc)) if tc else None, 'T_max': max(tc) if tc else None}
        bk = {k: sorted(t[k]) for t, ks in ((pt.cbanks, list(pt.calls[r])), (pt.banks, [r] + list(pt.parents[r]))) for k in ks
              if isinstance(k, int) and k >= 0xC000 and t.get(k)} if isinstance(r, int) else {}
        if bk:
            info['banks'] = {str(k): v for k, v in bk.items()}     # 128K: the bank(s) each address at 0xC000+ ran in
        if isinstance(r, int) and r >= 0x4000:
            st = static_sites(mem, r, ran)
            seen = set(pt.calls[r])
            info['call_sites'] = [{'at': a, 'kind': k, 'code_ran_near': g, 'reached': a in seen} for a, k, g in st]
            miss = [x for x in info['call_sites'] if x['kind'] == 'CALL' and not x['reached'] and x['code_ran_near']]
            info['not_reached'] = [x['at'] for x in miss]
            gaps += len(miss)
        routines.append(info)
        cov = ''
        if 'call_sites' in info:
            nc = [x for x in info['call_sites'] if x['kind'] == 'CALL']
            cov = '%d/%d CALL sites reached%s' % (sum(x['reached'] for x in nc), len(nc),
                                                  ('; NOT reached (code ran nearby): ' + ', '.join(_h(a) for a in info['not_reached'][:6]))
                                                  if info['not_reached'] else '')
            nj = sum(1 for x in info['call_sites'] if x['kind'] == 'JP')
            if nj:
                cov += '; %d JP site(s) (not tracked)' % nj
        rows.append('| %s | %d / %d%s | %d | %d | %s | %s | %s |' % (
            (_h(r) + bank_word(pt, r) + (' (LD SP site: SP as a data pointer, no CALL running)' if r in pt.sp_sites else '')) if isinstance(r, int)
            else r + (' (outside any CALL)' if r == 'top' else ' (interrupt handler)'),
            pt.pix[r], pt.attr[r], ' (%d block copy)' % pt.block[r] if pt.block[r] else '', calls,
            len(pt.calls[r]),
            '%s / %s' % (info['T_median'], info['T_max']) if tc else '-',
            ', '.join(_h(k) + bank_word(pt, k) if isinstance(k, int) else k for k in pt.parents[r]) if isinstance(r, int) else '-',
            cov or '-'))
    js['routines'] = routines
    js['coverage_gaps'] = gaps
    from . import kb
    try:
        dis = kb._disassembler(mem)
        for info in routines:
            if isinstance(info['routine'], int) and info['routine'] >= 0x4000:
                info['fingerprint'] = kb.fingerprint(mem, info['routine'], dis)
    except Exception as e:                                  # noqa: BLE001 - the survey stands without them
        log('survey: no fingerprints (%s)' % e)
    for info in routines:
        if isinstance(info['routine'], int) and info['routine'] >= 0x4000:
            info['role'], info['role_basis'] = codescan.classify(mem, info['routine'], info)
            info['beeper'] = codescan.beeper(mem, info['routine'])
        judge_stores(mem, info, pt.stores[info['routine']], pt.calls, is128)
    f_lines, js['findings'] = findings(pt, it, n, routines)
    f_lines = (timing_lines(probe) if probe else []) + bt.lines(js) + brt.lines(js) + f_lines + dispatch_lines(pt, js)
    f_lines += tile_layer_maps(pt, routines, mem, js['findings'])
    f_lines += code_findings(mem, sc, smc, is128, js)
    if is128:
        f_lines += bank_findings(pg, sc, s, getattr(pt.sim, 'memory', None), js)
    fa = figure_activity(pt.pixframe, n)
    fa['rom_pixel_share'] = round(pt.rompix / (sum(pt.pix.values()) or 1), 3)
    js['findings']['figures'] = fa
    if pt.unshown_writers:
        js['findings']['bank7_not_shown'] = {str(r): c for r, c in pt.unshown_writers.most_common(8)}
        f_lines.append('- Bank 7 is not a screen here: %s store(s) into its first 6,912 bytes were never on show (%s): the game\'s own data '
                       '(a sound driver, a buffer), not counted as drawing.' % (
                           sum(pt.unshown_writers.values()), ', '.join(_h(r) if isinstance(r, int) else r for r, _ in pt.unshown_writers.most_common(4))))
    js['picture_tables'], t_lines = picture_tables(mem, mt.raw, ran_flags, is128, s.out7ffd or 0, pictables)
    f_lines += t_lines
    walked = walk_verdict(fa, wt.numbers())
    line = figure_line(fa, fa['rom_pixel_share'], bool(rz), lead_copier(routines))
    f_lines.insert(0, line.replace(' Basis: ', ' Basis: %s; ' % walked, 1) if walked else line)
    known = kb.match(routines, z80=inputs['z80'])
    if rz:
        if z80 != given:
            say('- The file given was not compared with this code: a later part of the recording loaded its own.')
        else:
            md.extend(code_of_file(given, mem, sc, is128, js))
    say('## Recording and coverage')
    say('- %d frames analysed%s.' % (n, ' (free run, keys: %s)' % (keys or 'none') if not rz else ''))
    if start:
        md.extend(startkeys.lines(start, bool(start['keys'])))
    say('- GATE: %s' % ('OK - every CALL site to the top plot routines in code that ran was reached'
                         if not gaps else 'CHECK - %d CALL site(s) to these routines, in code that ran, were never reached '
                         '(table below). A report, not a stop: the stage runner lists them as open calls with their '
                         'evidence level and stage B1 says what the converted game does at each (a FIGURE plotter needs '
                         'the most care). A recording that reaches them (docs/RECORDING_CHECKLIST.md) is stronger evidence.' % gaps))
    from . import loopcheck                 # the screen writers in the static reach of this run that it never executed
    # mem is the memory at the END of the run: the bank at 0xC000 is the one paged then, and replaced code is data now
    top_now = getattr(mem, 'o7ffd', s.out7ffd or 0) & 7 if is128 else 0
    flat = (lambda a: a if a < 0xC000 else 0xC000 + top_now * 0x4000 + a - 0xC000) if is128 else (lambda a: a)
    view = loopcheck.Ram(mem[a] for a in range(0x10000))
    if is128 and getattr(mem, 'banks', None):
        view.banks = [bytes(b) for b in mem.banks]           # (without them every CALL into another bank stayed unread)
    code_read = sum(1 for f in sc.flags if f & memscan.EXEC and f & memscan.READ)
    trust = code_read * 4 < sum(1 for f in sc.flags if f & memscan.EXEC)       # else the game reads its own code (a checksum, a
    used = memscan.WRITE | (memscan.READ if trust else 0)                      # copy): being read says nothing about data then
    js['coverage'] = loopcheck.coverage(view, [js['executed']], is128, top_now,
                                        loopcheck.writer_entries([js]), s.pc, ['recording' if rz else 'free run'],
                                        starts=[a for a in range(0x4000, 0x10000)
                                                if sc.flags[flat(a)] & memscan.EXEC and not sc.stale[flat(a)]],
                                        data=lambda b, a: 0x4000 <= a < 0x5B00 or sc.flags[
                                            a if a < 0xC000 or not is128 else 0xC000 + (b or 0) * 0x4000 + a - 0xC000] & (used | memscan.EXEC) in (
                                                memscan.WRITE, memscan.READ, memscan.READ | memscan.WRITE))
    md.extend('- ' + x.strip() for x in loopcheck.coverage_lines(js['coverage']))
    say('')
    say('## Findings (derived from the counts - heuristics, each with its basis)')
    md.extend(f_lines)
    say(surveyclash.line(js['clash']))
    js['next_outs'] = ports.rows()
    say(nextports.line(js['next_outs']))
    say('- Predicates measured (STANDARD 5; `python tools/knowledge.py precedent --values %s`): %s.' % (
        os.path.basename(out) + '/survey.json',
        '; '.join('%s %s' % (x['predicate'], str(x['value']).lower()) for x in js['predicates'])))
    pf = surveypred.facts(js['measured'])
    say('- Play facts (nexclash.surveypred.facts: pace, tape, xor, back buffer; a fact not shown is not '
        'measured): %s.' % ('; '.join('%s %s' % kv for kv in sorted(pf.items())) or 'none shown'))
    from . import seethrough
    st = seethrough.from_survey(dict(js['measured'], see=masked_draws(js['measured'].get('see'))), routines) if rz else []
    js['see_through'] = {'verdict': seethrough.verdict(st)[0] if rz else None, 'figures': [f.as_dict() for f in st]}
    say(seethrough.line(st) + ' Copy this line into the Patch plan (A1).' if rz else
        '%s not measured (no recording: the counts need play).' % seethrough.NOTE_KEY)
    for sc_, mine, game, theirs, role in known[:6]:
        say('- Known code: %s resembles %s %s in docs/kb/games/%s.json (%.2f)%s - read games/%s.md before designing.'
            % (_h(mine), _h(theirs), ('(%s)' % role) if role else '', game, sc_, '' if sc_ < 1 else ' = same code', game))
    if not known:
        say('- Known code: no routine resembles a game in docs/kb (`python -m nexclash.kb list`).')
    say('- Now: `python -m nexclash.kb add %s --game <game>`: the last check asks for docs/kb/games/<game>.json, and the next game starts from it.'
        % os.path.basename(out))
    say('')
    md.extend(lessons(js))
    say('## Screen writers by routine (innermost CALL running at the write)')
    say('| Routine | pixel / attr bytes | calls | callers seen | T per call median / max | called from | coverage |')
    say('|---|---|---|---|---|---|---|')
    md.extend(rows)
    md.extend(stores_line(routines))
    say('Block copies (LDIR / LDI / PUSH) into the screen = probably a back buffer: `scan --range BUF --writers` '
        'on its source (PLAYBOOK 2). A routine in ROM (< 0x4000) is the ROM printing text.')
    say('')

    # pictures: named near the top, with the kind of play
    import importlib.util
    pictures = preview and importlib.util.find_spec('PIL') is not None
    shown = []
    if pictures:
        try:
            shown = P.screens_sheet(mo[0].kept, os.path.join(out, 'screens.png'))
            P.more_sheet(mo[0].kept, os.path.join(out, 'screens2.png'), shown, n // 60)
            js['screens_later'] = P.later_sheet(mo[0], os.path.join(out, 'screens_later.png'), shown)
            no_screens = 'no screens.png: the run was too short for a moment of play'
        except Exception as e:                              # noqa: BLE001
            no_screens = 'screens.png failed: %s' % e
    else:
        no_screens = 'screens.png and preview.png skipped%s' % (': imaging library not available' if preview else ' (--no-preview)')
        log('survey: ' + no_screens)
    top_lines = [play_line(rzx, n, sum(rec_frames))]
    top_lines.append('- screens.png: the game\'s REAL colours, %d moments of play (right of each: the cells that changed in the last %d '
                     'frames); screens2.png: up to 9 further moments. Judge colours only from these two.' % (len(shown), P.AGO) if shown else '- %s.' % no_screens)
    if js.get('screens_later'):
        top_lines.append('- screens_later.png: most of those moments show the screen while it is being drawn; the same ones %d frames later.' % P.LATER)
    if pictures and n >= 8:
        top_lines.append('- preview.png: which plot routine draws what, tinted per routine: NOT game colours.')
    md[2:2] = top_lines
    js['play'] = {'kinds': sorted({played_by(r) for r in rzx}) if rzx else ['free run'], 'frames': n}

    # preview
    plots = [r for r in rank[:top] if isinstance(r, int) and r >= 0x4000][:6]
    if n >= 8 and not pictures:
        why = 'skipped (--no-preview)' if not preview else 'skipped: imaging library not available'
        say('## Preview %s' % why)
        say('')
    elif n >= 8:
        log('survey: preview pass ...')
        step = max(1, n // 8)
        at = list(range(step, n + 1, step))[:8]
        try:
            ptxt = P.preview(z80, rz or None, os.path.join(out, 'preview.png'), at, None, plots or None, None,
                             frames or (n if not rz else None), keys, n,
                             note=' Judge colours from screens.png / screens2.png.')[0]
        except Exception as e:                              # noqa: BLE001
            ptxt = 'preview failed: %s' % e
        say('## Preview (preview.png: screen at frames %s, what each plot routine draws per caller, tinted per routine: not game colours)' % ','.join(map(str, at)))
        say('```\n' + '\n'.join(ptxt.split('\n')[:14]) + '\n```')
        say('')
    say('## Screen writers (scan --writers)')
    say('```\n' + scr_txt + '\n```')
    say('## Memory (scan: free memory for hook state, stack low-water)')
    md.extend(mem_notes)
    say('```\n' + '\n'.join(mem_txt.split('\n')[:28]) + '\n```')
    say('## Interrupt handler (isr: what hooks must keep intact)')
    say('```\n' + isr_txt + '\n```')
    text = '\n'.join(md) + '\n'
    open(os.path.join(out, 'survey.md'), 'w').write(text)
    json.dump(js, open(os.path.join(out, 'survey.json'), 'w'), indent=1, default=str)
    return text, js


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('z80')
    ap.add_argument('--rzx', action='append', help='recording(s) (repeatable); none = a free run')
    ap.add_argument('--stop', type=int, help='RZX: stop after N frames')
    ap.add_argument('--frames', type=int, help='free run: frames (default 500)')
    ap.add_argument('--keys', help='free run: key schedule, e.g. "5-14:SPACE; 30-:N"')
    ap.add_argument('--whole-recording', action='store_true', help='replay a recording above %d frames in full (about 1 min per 1,500 '
                    'frames); without it and without --stop only the first %d frames run' % (LONG, FIRST_LOOK))
    ap.add_argument('--contended', action='store_true', help='free run with the ULA\'s memory and I/O delays, as on a real 48K / 128K '
                    '(slower; needed when the survey says the program measures the machine)')
    ap.add_argument('--fresh', action='store_true', help='run again even when survey.json has the same inputs')
    ap.add_argument('--full', action='store_true', help='analyse even a recognised game (default: recognition only)')
    ap.add_argument('--no-plain', action='store_true', help='mass runs: skip the plain conversion (its access scan now comes from the analysis pass: little time; '
                    'no .nex, no tail proof, no boot check)')
    ap.add_argument('--no-preview', action='store_true', help='mass runs: skip both pictures (preview.png and its replay, about 9%% of the time, and screens.png)')
    ap.add_argument('--part', type=int, metavar='SEGMENT', help='a recording of several parts: survey the part that begins at this '
                    'snapshot block (0 = the first; default: the first one unless a later one holds clearly more play)')
    ap.add_argument('--top', type=int, default=6, help='plot routines to report (default 6)')
    ap.add_argument('-o', '--out', help='output folder (default <game>_survey next to the snapshot)')
    ap.add_argument('--report', action='store_true', help='then the scouting report: one page to paste into a chat (scout.md in the output folder), '
                    'printed in place of the survey')
    a = ap.parse_args(argv)
    if a.report and not a.out:
        a.out = os.path.splitext(a.z80)[0] + '_survey'
    text, js = survey(a.z80, a.rzx, a.out, a.stop, a.frames, a.keys, a.top, log=lambda m: print(m, file=sys.stderr), full=a.full,
                      fresh=a.fresh, plain=not a.no_plain, preview=not a.no_preview, whole=a.whole_recording, contended=a.contended, part=a.part)
    if a.report:
        from . import scout
        text = scout.write(a.out, a.z80, js)
    print(text)
    return 2 if js.get('mode') in ('unsupported-hardware', 'unreadable-snapshot', 'not-a-snapshot') else 0


if __name__ == '__main__':
    sys.exit(main())
