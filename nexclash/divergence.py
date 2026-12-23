"""`python -m nexclash.divergence ORIGINAL.z80 BUILD.nex --at ADDR [--start S] [--keys K] [--frames N] [--own A-B]` -
divergence check: strict windows, re-sync, and a class for each divergence.

A build may take a different but valid path from the original: hook time changes how many times a wait loop stirs a random
byte, which frame an input is read in, or where an interrupt lands. Fixed keys then meet a different game, and a check that
compares outcomes (pace, lives, rooms) fails for no player-visible reason. This check keeps every comparison strict and covers
the whole run all the same:

1. Both runs (the original snapshot and the booted .nex, pacerun's simulator and clock) stop at each pass of ADDR (code the game
   runs once a game update). At each pass the game state is compared: memory 0x5B00-0xFFFF except the build's own bytes (those
   that differ at boot: patched sites, stub data; plus --own ranges), and the game-visible registers (R, IFF, IM included).
   The screen and attributes (0x4000-0x5AFF) are the build's and not compared; the game's reads of them are (below).
2. The first pass where they differ is a divergence. The build's window (previous pass to this one) runs again from its saved
   state, traced: where each interrupt was taken (address and how many times it had run in the window), every input port value
   the game read, its memory reads and writes, and the registers at each hook return. The original then runs the same window
   from the same synced state with the BUILD's interrupt points and input values (a same-content replay).
   - timing (genuine): the replay ends in the build's state. Only time differed: a wait or idle loop ran a different number of
     times (random stirring), a frame or interrupt counter, an input read in another frame. The hooks wrote nothing the game reads
     differently and kept R. -> re-sync and carry on.
   - hook side effect (FAULT): the replay ends elsewhere; the first difference is named: a game read of a byte the build changed
     (a patch byte, the screen or attributes, a ROM or environment byte), a register, flag or R value at a hook return, or a byte
     a hook wrote.
   - unknown: the proof cannot be made (an interrupt inside a hook call, the build never reaches the pass, the replay's points do
     not line up and no cause is found). Parks with the evidence; never waved through.
3. Re-sync: the original's game state (memory 0x4000-0xFFFF but the build's own bytes, game-visible registers) is copied into
   the build at that pass, and strict comparison carries on to the next pass: a later fault is still caught.
4. Pace over the strict windows: original T / build T summed over the windows (each starts from equal state; not the lead before the first pass), so a life or a
   room lost after a timing divergence never counts as slowness.
5. A pass inside a hook call (the game's own routine called by a hook, the pass in an interrupt) is no place to compare: the hook's
   return address is on the stack. The window goes on to the next pass outside the call, and is left out of the pace with the one
   after it. A call open for over OPEN_FRAMES frames, or to the end, is unknown.

The build's own run-time bytes. Bytes that differ at boot count again once the game holds the original's value there. A few
bytes the build keeps different by design while it runs (a cell the game composes with its figure graphics blanked) need a
declared range, one notes line each, passed on by the runner's B2 step or by --own:

  - Build's own bytes: 0xA-0xB: written by 0xC-0xD[, ...]; read by 0xE-0xF[, ...]: <why they differ and why that is harmless>

A declared byte stays out of the comparison for the whole run, and is watched instead, in both machines, at every instruction:
a read by code not named as a reader or a write by code not named as a writer is a FAULT with its PC; so is code run from it,
or the stack in it. A named reader whose value then changes anything that is compared still fails. All else is compared as
before. At most OWN_CAP bytes a build in all (a cell or a line buffer, not a game's data), above the screen and outside the
system variables. `--own A-B` with no routines keeps its range too, lists who reads and writes it, and is no proof for B2.

A game that keeps variables in the screen's memory (mercenary: its frame counter at 0x4280) needs that memory compared too, else a
timing difference there goes unseen and its result, a pass later, looks like a fault. A build that leaves the ULA screen as the
original's says so with one notes line, `- Screen compared: <why>` (--screen): it only adds to what is compared.

Interrupts inside a hook call. The replay takes each where the original has the same place: at the same instruction when the
hook runs the game's own routine (a CALL, or its own address pushed and a jump), else as many T after the site, at most at the
return. A hook that reads R, and later writes it from that value (hooklib's HLIB_R), gives R back without the fetches of an
interrupt routine that ran in between. Those fetches are counted in the build's run, one interrupt at a time; when the replay without
them ends in the build's state, byte for byte, only time differed. Any other R is still a fault.

R in a game that never reads it. Every register is compared, R too, and a hook keeps R (patch.preserve-r). Only when the run folder's
survey of this very snapshot replayed every recording whole and states exec.game_reads_r false (no LD A,R in the game's memory, none
run) is a difference in R alone advisory: counted and said, no divergence. The rest stays strict. When the game's own code runs LD A,R
in either machine all the same, the whole check runs again with R compared. A survey that was cut short proves nothing.

Not modelled (as pacerun): contention, DMA time, 128K (refused). A re-sync copies the original's screen too: a build that keeps
figures off the ULA shows the original's figure pixels until its next redraw. Exit 0 PASS (no divergence, or timing only), 1 FAULT,
2 PARK (unknown), 3 no pass in the window (not measured).
"""
import argparse
import array
import collections
import copy
import hashlib
import itertools
import json
import os
import re
import sys

from . import pacerun

FRAME_C = pacerun.FRAME_T * 8
GAME = 0x4000                 # game memory starts here (the screen is 0x4000-0x5AFF)
SCREEN_END = 0x5B00
REGS = tuple(range(0, 13)) + tuple(range(14, 25)) + (26, 27)   # A F B C D E H L IXh IXl IYh IYl SP I R alt PC IFF IM
NAMES = {0: 'A', 1: 'F', 2: 'B', 3: 'C', 4: 'D', 5: 'E', 6: 'H', 7: 'L', 8: 'IXh', 9: 'IXl', 10: 'IYh', 11: 'IYl', 12: 'SP',
         14: 'I', 15: 'R', 16: "A'", 17: "F'", 18: "B'", 19: "C'", 20: "D'", 21: "E'", 22: "H'", 23: "L'", 24: 'PC',
         26: 'IFF', 27: 'IM'}
JUMPS = frozenset([0xC3, 0xCD] + list(range(0xC2, 0x100, 8)) + list(range(0xC4, 0x100, 8)))    # JP nn, CALL nn, JP / CALL cc,nn
BLOCK_MOVES = (0xA0, 0xA8, 0xB0, 0xB8)    # LDI LDD LDIR LDDR (after ED)
DEAD_STACK = 128             # bytes below SP not compared: dead stack, where hooks push and pop
OPEN_FRAMES = 300            # frames of the build a hook call may stay open over passes (a view drawn in one call): then unknown
STALL = 100                   # frames over the original's window (and 4 x it) before the build is said not to reach the pass
OWN_KEY = "- Build's own bytes:"    # the notes line that declares a range (declared())
SCREEN_KEY = '- Screen compared:'    # the notes line that has the screen compared too (screen_too())
OWN_CAP = 64                  # bytes one build may declare in all: a cell or a line buffer fits, a game's data does not
ROUTINE_CAP = 0x800           # bytes one named routine may span: a routine, not the whole program
SYSVARS = range(0x5C00, 0x5CB6)          # the 48K ROM's system variables
TIMING, FAULT, UNKNOWN = 'timing', 'hook side effect', 'unknown'


def tap_memory(mem):
    """A copy of a list memory in a list subclass of its own, whose item access the tracer can wrap (and unwrap)."""
    cls = type('TapMem', (list,), {})
    return cls(mem)


class OwnRange:
    """A declared range of the build's own run-time bytes: lo-hi, the routines that write and read it [(first, last)], why. No
    writers and readers (None): a bare --own range, listed and not watched."""

    def __init__(self, lo, hi, writers=None, readers=None, why=''):
        self.lo, self.hi, self.writers, self.readers, self.why = lo, hi, writers, readers, why
        self.seen = {'read': {}, 'write': {}}         # {pc: times} over both machines

    @property
    def bare(self):
        return self.writers is None

    def name(self):
        return '0x%04X-0x%04X' % (self.lo, self.hi)

    def __str__(self):
        spans = lambda v: ', '.join('0x%04X' % a if a == b else '0x%04X-0x%04X' % (a, b) for a, b in v)
        if self.bare:
            return self.name()
        return '%s: written by %s; read by %s: %s' % (self.name(), spans(self.writers), spans(self.readers), self.why)


_ADDR = r'0x[0-9A-Fa-f]{4}(?:-0x[0-9A-Fa-f]{4})?'
_SPANS = r'(%s(?:(?:\s*,\s*|\s+and\s+)%s)*)' % (_ADDR, _ADDR)
OWN_LINE = re.compile(r'(%s)\s*:\s*written by\s+%s\s*[;,]\s*read by\s+%s\s*:\s*(.+)$' % (_ADDR, _SPANS, _SPANS))


def own_range(text, bare=False):
    """One declared range in words -> OwnRange; ValueError says what is missing. bare: A-B alone is allowed (--own)."""
    def span(t):
        a, _, b = t.partition('-')
        return int(a, 16), int(b or a, 16)
    text = text.strip()
    if bare and re.fullmatch(_ADDR, text):
        return OwnRange(*span(text))
    m = OWN_LINE.match(text)
    if not m:
        raise ValueError('`%s 0xA-0xB: written by 0xC-0xD; read by 0xE-0xF: <why>` is the form, not: %s' % (OWN_KEY, text))
    lo, hi = span(m.group(1))
    return OwnRange(lo, hi, *[[span(x) for x in re.findall(_ADDR, m.group(k))] for k in (2, 3)], m.group(4).strip())


def own_problems(ranges):
    """What is wrong with the declared ranges themselves -> [problem]."""
    bad, total = [], set()
    for r in ranges:
        n = r.name()
        if r.hi < r.lo:
            bad.append('%s ends before it starts' % n)
            continue
        if r.lo < SCREEN_END:
            bad.append('%s is ROM or the screen: never the build\'s own' % n)
        if r.lo < SYSVARS.stop and r.hi >= SYSVARS.start:
            bad.append('%s holds system variables: never the build\'s own' % n)
        mine = set(range(r.lo, r.hi + 1))
        if mine & total:
            bad.append('%s is declared twice' % n)
        total |= mine
        for a, b in (r.writers or []) + (r.readers or []):
            if b < a or b - a >= ROUTINE_CAP:
                bad.append('%s: 0x%04X-0x%04X is no routine (at most %d bytes)' % (n, a, b, ROUTINE_CAP))
            elif a <= r.hi and b >= r.lo:
                bad.append('%s: the routine 0x%04X-0x%04X covers the range itself' % (n, a, b))
        if not r.bare and len(re.findall(r'[A-Za-z]{2,}', r.why)) < 3:
            bad.append('%s: say why the bytes differ and why that is harmless' % n)
    if len(total) > OWN_CAP:
        bad.append('%d bytes declared, at most %d a build: a cell or line buffer, not a game\'s data' % (len(total), OWN_CAP))
    return bad


def screen_too(notes):
    """True when the notes have a `- Screen compared:` line: the screen and the attributes are compared like all other memory. It
    only adds to the check."""
    return any(line.startswith(SCREEN_KEY) for line in (notes or '').splitlines())


def declared(notes):
    """The notes' `- Build's own bytes:` lines -> ([OwnRange], [problems])."""
    out, bad = [], []
    for line in (notes or '').splitlines():
        if line.startswith(OWN_KEY):
            try:
                out.append(own_range(line[len(OWN_KEY):]))
            except ValueError as e:
                bad.append(str(e))
    return out, bad + own_problems(out)


class OwnBytes(set):
    """The build's own bytes. keep: the declared ones, which stay whatever the game writes there. screen: the screen and the
    attributes are compared as well (screen_too()). r_free: a difference in R alone is advisory (r_unread())."""
    keep, screen, r_free = frozenset(), False, False

    def discard(self, a):
        if a not in self.keep:
            set.discard(self, a)

    def difference_update(self, xs):
        set.difference_update(self, set(xs) - self.keep)


class Watch:
    """Every access to the declared bytes in one machine, for the whole run. Machine.go sets pc and sp (the stack pointer
    before the instruction). faults: {(what, pc, range): text}, each once."""

    def __init__(self, m, ranges, side):
        self.pc, self.sp, self.side, self.faults, self.m, self.ranges = 0, 0, side, {}, m, ranges
        of = {a: r for r in ranges for a in range(r.lo, r.hi + 1)}
        cls, w = type(m.mem), self
        base_get, base_set = cls.__getitem__, cls.__setitem__

        def get(s, a):
            if a.__class__ is int and a in of:
                w.access('read', a, of[a])
            return base_get(s, a)

        def put(s, a, v):
            if a.__class__ is int and a in of:
                w.access('write', a, of[a])
            base_set(s, a, v)
        cls.__getitem__, cls.__setitem__ = get, put
        m.watch = self

    def fault(self, what, r, text):
        self.faults.setdefault((what, self.pc, r.lo), 'declared bytes %s: %s (in the %s)' % (r.name(), text, self.side))

    def access(self, kind, a, r):
        pc, sp = self.pc, self.sp
        if not self.m.own(a):
            return                                    # another page is mapped there: not the game's byte
        # the address in a jump that starts before them, named as their reader (an interrupt jump the game's set-up fills in, the build's wrapper
        # in it: The Sentinel) is read, not run from; an instruction that starts inside them is
        jump = 1 <= a - pc <= 2 and pc < r.lo and r.readers is not None and self.m.mem[pc] in JUMPS and any(x <= pc <= y for x, y in r.readers)
        if kind == 'read' and 0 <= a - pc < 4 and not jump:
            return self.fault('code', r, 'the code at 0x%04X runs from them' % pc)
        if (sp - 2 <= a < sp) if kind == 'write' else (sp <= a < sp + 2):
            return self.fault('stack', r, 'the stack is there (0x%04X, at 0x%04X)' % (a, pc))
        r.seen[kind][pc] = r.seen[kind].get(pc, 0) + 1
        named = r.readers if kind == 'read' else r.writers
        if named is not None and not (any(x <= pc <= y for x, y in named) and (pc < GAME or self.m.own(pc))):
            self.fault(kind, r, 'the code at 0x%04X %s 0x%04X and the notes line does not name it' % (
                pc, 'reads' if kind == 'read' else 'writes', a))

    def at_pass(self):
        sp = self.m.R[12]
        for r in self.ranges:
            if r.lo < sp + 2 and r.hi >= sp - DEAD_STACK:
                self.pc = self.m.R[24]
                self.fault('stack', r, 'the stack pointer is 0x%04X' % sp)


class Point(tuple):
    """Where the replay takes an interrupt: (pc, hits). lost: when the build took it inside a hook call (None: outside), [the
    instruction fetches of the interrupt routine, whether the hook had read R before it, whether R can have lost them: the
    hook wrote R after it and had read it before; the key of the call's exit].
    alt: the same place in the game code the hook had called, when this point is only the call's return."""
    lost = alt = None

    def __new__(cls, key, lost=None, alt=None):
        p = super().__new__(cls, key)
        p.lost, p.alt = lost, alt
        return p


READS_MAX = 20_000_000       # game data reads one traced window keeps (320 MB): past it the window goes on, its later reads are not kept


class Reads:
    """[(n, pc, addr, value)] in 16 bytes each (a list of tuples took 23 GB on a window of 2,161 frames), READS_MAX at most; .cut: how
    many instructions of the window had run when the first read was left out, None: every read is here."""

    def __init__(self):
        self.n, self.what, self.cut, self.kept = array.array('Q'), array.array('Q'), None, False

    def append(self, r):
        self.kept = len(self.n) < READS_MAX
        if self.kept:
            self.n.append(r[0])
            self.what.append(r[1] << 24 | r[2] << 8 | r[3])
        elif self.cut is None:
            self.cut = r[0]

    def pop(self):
        if self.kept:                                # else the last read was never put in
            self.n.pop()
            self.what.pop()
            self.kept = False

    def __iter__(self):
        for n, w in zip(self.n, self.what):
            yield n, w >> 24, w >> 8 & 0xFFFF, w & 0xFF


class Trace:
    """What a traced window saw. ints: [(pc, hits)] where an interrupt was taken; ports: [(port, value)] game reads; exits:
    {(pc, hits): (n, regs)} at hook returns; reads: Reads, the game's data reads; writer: {addr: (pc, hook entry or
    None)}; hits: executions by address; unknown: reasons the proof cannot be made."""

    def __init__(self, replay=None):
        self.ints, self.ports, self.exits, self.reads, self.writer = [], [], {}, Reads(), {}
        self.hits, self.unknown, self.n, self.replay = {}, [], 0, replay
        self.sites = {}                              # executions of the build's own bytes in game memory, by address
        self.pc, self.hook, self.block, self.last, self.own = 0, None, False, None, None
        self.deferred, self.approx, self.approx_why = [], None, None
        self.mark, self.timed = None, []             # replay: entry seen; markers open
        self.open = False                            # at the pass: a hook call is in progress
        self.returns = set()                         # where interrupts inside a hook call pushed their return address: a hook's

    def count(self, pc):
        """How many times pc has run in the window: the number the original's replay has there too."""
        return self.hits.get(pc, 0) + self.sites.get(pc, 0)


class Machine:
    """One run: a simulator, its Next state (None: a 48K list memory), its clock and keys, as pacerun.run keeps them, but
    resumable at a pass, saved and restored."""

    def __init__(self, sim, st, phase, sched, hook_code=None):
        self.lost = (st or {}).get('rom_writes')      # writes of hooks that a ROM swallowed (pacerun.watch_rom)
        self.sim, self.st, self.R, self.mem, self.ops = sim, st, sim.registers, sim.memory, sim.opcodes
        self.nr = st['nr'] if st is not None else {}
        self.hook_code = hook_code
        self.own = pacerun.game_page(st)                # a pass counts only with the game's own page at ADDR's slot
        self.cyc, self.frame, self.next_int = phase % pacerun.FRAME_T * 8, 0, FRAME_C
        self.sched = sched
        self.ports = pacerun.Ports(sim.tracer, self.held(0), lambda: self.cyc // 8 % pacerun.FRAME_T, st)
        sim.set_tracer(self.ports)
        self.watch = None                            # the declared bytes' Watch
        self.trace, self.build_code = None, frozenset()   # build_code: the build's own bytes in game memory, run as hook code
        self.r_read = None                           # where the game's own code ran LD A,R
        eds, R = sim.after_ED, self.R
        for k in (0x57, 0x5F):                       # LD A,I / LD A,R: P/V = 0 when an interrupt is taken right after
            def wrap(orig, k=k):
                def func():
                    orig()
                    if k == 0x5F and self.r_read is None and not self.hook((R[24] - 2) & 0xFFFF):
                        self.r_read = (R[24] - 2) & 0xFFFF
                    if R[26]:
                        t = self.trace
                        if t is not None and t.replay is not None:
                            soon = bool(t.replay['ints']) and t.replay['ints'][0] == (R[24], t.hits.get(R[24], 0))
                        else:
                            soon = self.cyc + 9 * pacerun.MULT[self.nr.get(7, 0) & 3] >= self.next_int
                        R[1] = R[1] & 0xFB | (0 if soon else 0x04)
                return func
            eds[k] = wrap(eds[k])

    def hook(self, pc):
        """True when the code at pc is the build's: its ROM hooks (hook_code), its own bytes in game memory, or a page of its own
        mapped at a game slot."""
        if pc < GAME:
            return self.hook_code is not None and bool(self.hook_code(pc, self.st))
        return pc in self.build_code or not self.own(pc)

    def away(self, pc):
        """True when pc is hook code outside the game's memory: a ROM hook or the build's own page at a game slot."""
        return (pc < GAME or not self.own(pc)) and self.hook(pc)

    def site(self, pc):
        """True when the instruction at pc is the game's own JP or CALL with only its address patched, to a hook: its opcode is no
        byte of the build's, but the call into the hook starts here."""
        bc, mem = self.build_code, self.mem
        return ((pc + 1) % 65536 in bc or (pc + 2) % 65536 in bc) and mem[pc] in JUMPS and self.hook(
            mem[(pc + 1) % 65536] | mem[(pc + 2) % 65536] << 8)

    def held(self, f):
        return sorted({k for a, b, ks in self.sched if a <= f and (b is None or f <= b) for k in ks})

    # --- game memory ---
    def view(self):
        """Game memory 0x4000-0xFFFF as bytes."""
        if self.st is None:
            return bytes(list.__getitem__(self.mem, slice(GAME, 0x10000)))
        pages, mmu = self.st['pages'], self.st['mmu']
        return b''.join(bytes(pages.get(mmu[s], bytes(8192))) for s in range(2, 8))

    def put(self, data):
        if self.st is None:
            list.__setitem__(self.mem, slice(GAME, 0x10000), list(data))
            return
        pages, mmu = self.st['pages'], self.st['mmu']
        for i, s in enumerate(range(2, 8)):
            pages.setdefault(mmu[s], bytearray(8192))[:] = data[i * 8192:(i + 1) * 8192]

    def save(self):
        if self.st is None:
            mem = list(list.__getitem__(self.mem, slice(0, 0x10000)))
            st = None
        else:
            mem = {k: bytes(v) for k, v in self.st['pages'].items()}
            st = copy.deepcopy({k: v for k, v in self.st.items() if k not in ('R', 'mem', 'pages', 'nrlog')})
        return (mem, st, list(self.R), self.cyc, self.frame, self.next_int)

    def restore(self, s):
        mem, st, regs, self.cyc, self.frame, self.next_int = s
        if self.st is None:
            list.__setitem__(self.mem, slice(0, 0x10000), mem)
        else:
            pages = self.st['pages']
            for k in [k for k in pages if k not in mem]:
                del pages[k]
            for k, v in mem.items():
                if k in pages:
                    pages[k][:] = v
                else:
                    pages[k] = bytearray(v)
            for k, v in copy.deepcopy(st).items():
                self.st[k] = v
            self.nr = self.st['nr']
        self.R[:] = regs
        self.ports.hold(self.held(self.frame))

    def time(self):
        return self.cyc

    # --- running ---
    def go(self, at, limit, trace=None, passes=1):
        """Run until PC == at (at least one instruction first) with the game's own page at its slot (pacerun.game_page: a
        hook page's code at the same address is no pass) or frame `limit`. -> True at the pass (the
        `passes`th one), False (limit)."""
        R, mem, ops, nr = self.R, self.mem, self.ops, self.nr
        self.trace, rp, n = trace, (trace.replay if trace is not None else None), 0
        w = self.watch
        inside = None                                   # trace: the hook call in progress: [entry, sp there, last opcode, times
                                                        # the entry had run, cyc there, n there when it is a site() (else -1)]
        lent = False                                    # the hook pushed its own address and jumped into game code: a call
        r_read, taken = False, []                       # this hook call has read R; the interrupts taken in it
        owed = None                                     # replay: an interrupt the simulator could not take yet
        frames = []                                     # hook calls an interrupt stopped, the last on top: [sp, return address, R,
                                                        # lost, exact place in the original, the call: inside .. trace.timed]
        ran = False                                     # trace: the last instruction was the hook's
        prev = R[24]
        try:
            while True:
                pc = R[24]
                if w is not None:
                    w.pc, w.sp = pc, R[12]
                if rp is not None:                      # before the pass test: an interrupt can be due at the pass address itself
                    key = (pc, trace.hits.get(pc, 0))
                    head = rp['ints'][0] if rp['ints'] else None
                    if type(head) is list:              # an interrupt the build took inside a hook call: by T from its entry
                        if key == head[1]:
                            trace.mark = (head[1], R[25])
                        if key == head[3] or trace.mark is not None and trace.mark[0] == head[1] and R[25] - trace.mark[1] >= head[2]:
                            head = key
                    if head == key or owed is not None:
                        due, owed = owed if owed is not None else rp['ints'].pop(0), None
                        if R[26]:
                            if not self.sim.accept_interrupt(R, mem, prev):
                                owed = due              # right after an EI (or a prefix): it comes one instruction later
                            lost = None if owed is not None else due[4] if type(due) is list else getattr(due, 'lost', None)
                            if lost and lost[2] and rp.get('hold_r') == 'all':        # the hook gave R back without this interrupt's fetches
                                R[15] = R[15] & 0x80 | (R[15] - lost[0]) & 0x7F
                            elif lost and lost[2] and rp.get('hold_r'):
                                rp['held'].append(lost)
                        else:
                            trace.unknown.append('an interrupt point with interrupts off in the original (0x%04X)' % pc)
                        if owed is None:
                            continue
                    if key in rp['exits'] and key not in trace.exits and rp.get('hold_r') == 'exit':
                        held = [x[0] for x in rp['held'] if x[3] == key]           # at the call's return: is R off by just some of them?
                        off = (R[15] - rp['exits'][key]) & 0x7F
                        if off and any(sum(c) & 0x7F == off for k in range(1, len(held) + 1) for c in itertools.combinations(held[:8], k)):
                            R[15] = R[15] & 0x80 | (R[15] - off) & 0x7F
                    if key in rp['exits'] and key not in trace.exits:     # after an interrupt due here (the build's comes first)
                        trace.exits[key] = (n, [R[i] for i in REGS], None)
                    if n > rp['limit']:
                        return False
                if frames and pc == frames[-1][1] and R[12] == frames[-1][0]:      # the interrupt routine (a hook of its own may
                    _, _, r_was, lost, _, was = frames.pop()                       # have ended it) is back in the hook call
                    lost[0] = (R[15] - r_was) & 0x7F
                    inside, lent, r_read, taken = was[:4]
                    trace.deferred, trace.timed, ran = was[4] + trace.deferred, was[5] + trace.timed, False
                if trace is not None:
                    trace.pc = pc
                    in_hook = self.hook(pc)
                    site = not in_hook and self.site(pc)
                    in_hook = in_hook or site
                    if not in_hook and inside is not None and ran:      # game code right after the hook's
                        called = _calls(inside[2], mem[(prev + 1) % 65536])
                        if R[12] < inside[1] and not called and _comes_back(mem, R[12], self.away):
                            lent = True                 # no CALL, but the return address on the stack is the hook's: no exit yet
                        elif R[12] >= inside[1] or not called:
                            key = (pc, trace.count(pc))
                            if all(f[4] for f in frames):       # else the original's interrupt comes elsewhere: other registers
                                trace.exits[key] = (n + 1, [R[i] for i in REGS], inside[0])
                            trace.ints += [Point(key, *w) for w in trace.deferred]    # interrupts taken inside the call: the original gets them here
                            for mk in trace.timed:
                                mk[3] = key             # ... or at the latest here
                            for x in taken:
                                x[3] = key
                            trace.deferred, trace.timed, inside = [], [], None
                            r_read, taken = False, []
                if pc == at and n and self.own(pc):
                    passes -= 1
                    if not passes:
                        if trace is not None:           # a hook call still open: its return address is below the entry's stack
                            trace.open = any(c is not None and c[1] > R[12] for c in [inside] + [f[5][0] for f in frames])
                        return True
                n += 1
                if trace is not None:
                    trace.n = n
                    trace.block = mem[pc] == 0xED and mem[(pc + 1) % 65536] in BLOCK_MOVES
                    if in_hook and mem[pc] == 0xED:
                        op2 = mem[(pc + 1) % 65536]
                        if op2 == 0x5F:                 # LD A,R
                            r_read = True
                        elif op2 == 0x4F:               # LD R,A: what came since the hook read R is not in it
                            for x in taken:
                                x[2] = x[2] or x[1]
                    if in_hook and inside is None:
                        inside = [pc, R[12], mem[pc] if pc < GAME else None, trace.count(pc), self.cyc, n if site else -1]
                    elif in_hook:
                        inside[2], lent = mem[pc], False        # the hook's last opcode: a CALL / RST out of it calls game code
                    ran = in_hook
                    trace.hook = inside[0] if in_hook and not site else None      # a site()'s own push is the game's
                    if not in_hook:
                        trace.hits[pc] = trace.hits.get(pc, 0) + 1
                    elif pc >= GAME and self.own(pc):       # not a page of the build's at a game slot: no place the original reaches
                        trace.sites[pc] = trace.sites.get(pc, 0) + 1
                prev = pc
                if mem[pc] == 0x76 and R[26]:              # HALT, interrupts on: asleep until the next interrupt
                    if rp is not None:
                        R[24] = (pc + 1) % 65536
                        continue
                    self.cyc = self.next_int
                    R[24] = (pc + 1) % 65536
                else:
                    t0 = R[25]
                    ops[mem[pc]]()
                    if rp is not None:
                        continue
                    self.cyc += (R[25] - t0) * pacerun.MULT[nr.get(7, 0) & 3]
                if self.cyc >= self.next_int:
                    self.frame += 1
                    start, self.next_int = self.next_int, self.next_int + FRAME_C
                    self.ports.hold(self.held(self.frame))
                    if R[26]:
                        nxt, r_was, sp_was = R[24], R[15], R[12]
                        if w is not None:
                            w.sp = R[12]                # the return address goes on the stack
                        took = self.sim.accept_interrupt(R, mem, pc)
                        if took and self.cyc < start + pacerun.INT_T * 8:
                            self.cyc += (13 if R[27] != 2 else 19) * 8
                        if took and trace is not None:
                            lost = None
                            if inside is not None and ran and sp_was >= inside[1] and not self.hook(nxt):
                                key = (nxt, trace.count(nxt))      # right after the hook's last jump: the call is over
                                trace.ints += [Point(key, *x) for x in trace.deferred]
                                for mk in trace.timed:
                                    mk[3] = key
                                trace.deferred, trace.timed, inside, ran = [], [], None, False
                                r_read, taken = False, []
                            if inside is not None:
                                lost = [0, r_read, False, None]
                                taken.append(lost)
                            alt = None if ran or inside is None else (nxt, trace.count(nxt))      # in game code the hook called
                            exact = lent and not ran or inside is not None and inside[5] == n
                            if lent and not ran:     # in the game's own routine the hook runs: the original has this very place
                                trace.ints.append(Point((nxt, trace.count(nxt)), lost))
                            elif inside is None:
                                trace.ints.append((nxt, trace.count(nxt)))
                            elif inside[5] == n:        # nothing of the hook has run: the original takes it after the same jump
                                trace.ints.append(['T', (inside[0], inside[3]), 1, None, lost, None])
                            elif inside[0] >= GAME:     # the hook's site: the original takes it as many T after the site
                                mk = ['T', (inside[0], inside[3]), (start - inside[4]) // 8, None, lost, alt]
                                trace.ints.append(mk)
                                trace.timed.append(mk)
                                if trace.approx is None:        # mapped by T, not proven: a fault after it is reported unknown
                                    trace.approx = n
                                    trace.approx_why = ('an interrupt was taken inside a hook call (hook 0x%04X): the original '
                                                        'gets it as many T after the site, at most at the return' % inside[0])
                            else:                       # inside a hook call: no address of the original's matches it
                                trace.deferred.append((lost, alt))
                                if trace.approx is None:
                                    trace.approx = n
                                    trace.approx_why = ('an interrupt was taken inside a hook call (hook 0x%04X): the original '
                                                        'gets it at the call\'s return' % inside[0])
                            if inside is not None:      # the routine's own hooks are calls of their own, inside this one
                                trace.returns |= {(sp_was - 1) & 0xFFFF, (sp_was - 2) & 0xFFFF}
                                frames.append([sp_was, nxt, r_was, lost, exact, (inside, lent, r_read, taken, trace.deferred, trace.timed)])
                                inside, lent, r_read, taken, trace.deferred, trace.timed = None, False, False, [], [], []
                    if self.frame > limit:
                        return False
        finally:
            self.trace = None


def _comes_back(mem, sp, away):
    """True when the word at the stack pointer is an address in the hook's own code (Machine.away): what runs now returns into
    the hook."""
    a = mem[sp & 0xFFFF] | mem[(sp + 1) & 0xFFFF] << 8
    return away(a)


def _returns(mem, pc):
    """True when the instruction at pc is a RET: the return address it read is the hook's own where a hook called the routine."""
    op = mem[pc]
    return op == 0xC9 or op & 0xC7 == 0xC0 or op == 0xED and mem[(pc + 1) % 65536] & 0xC7 == 0x45


def _calls(op, op2):
    """True when opcode op (op2 the next byte) calls: CALL, CALL cc, RST (the hook calls game code and comes back)."""
    return op is not None and (op == 0xCD or op & 0xC7 in (0xC4, 0xC7))


class Tap:
    """Wraps a machine's memory item access and port reads for one traced window; undo() puts them back."""

    def __init__(self, m, trace):
        self.cls, t = type(m.mem), trace
        self.get, self.set = self.cls.__dict__.get('__getitem__'), self.cls.__dict__.get('__setitem__')
        base_get = self.get or list.__getitem__
        base_set = self.set or list.__setitem__

        def get(s, a):
            v = base_get(s, a)
            if t.hook is None and isinstance(a, int) and not 0 <= a - t.pc < 4:
                t.reads.append((t.n, t.pc, a, v))
                t.last = a
            return v

        def put(s, a, v):
            base_set(s, a, v)
            if isinstance(a, int) and (a < GAME or m.own(a)):      # not a page of the build's at a game slot: no game byte
                t.writer[a] = (t.pc, t.hook)
                if t.own is not None and t.hook is None and a >= SCREEN_END:
                    if t.block and t.last in t.own and t.last not in getattr(t.own, 'keep', ()):     # never out of declared bytes
                        t.own.add(a)                    # the game moves the build's bytes (a block move): still the build's
                        t.code.add(a)
                        t.reads.pop()
                    else:
                        t.own.discard(a)                # the game's own write: the game's byte again
                        t.code.discard(a)
        self.cls.__getitem__, self.cls.__setitem__ = get, put
        self.ports, self.read_port = m.ports, m.ports.read_port
        rp = trace.replay

        def read_port(regs, port):
            if t.hook is not None:
                return self.read_port(regs, port)
            if rp is not None:
                if rp['ports'] and rp['ports'][0][0] == port:
                    return rp['ports'].popleft()[1]
                t.unknown.append('the original read port 0x%04X the build did not read there' % port)
                return self.read_port(regs, port)
            v = self.read_port(regs, port)
            t.ports.append((port, v))
            return v
        m.ports.read_port = read_port
        self.sim = m.sim
        m.sim.set_tracer(m.ports)                    # the simulator keeps the bound read_port from set_tracer

    def undo(self):
        for name, f in (('__getitem__', self.get), ('__setitem__', self.set)):
            if f is None:
                delattr(self.cls, name)
            else:
                setattr(self.cls, name, f)
        del self.ports.read_port
        self.sim.set_tracer(self.ports)


def traced(m, at, limit, replay=None, own=None, passes=1):
    """own: the build's own bytes, grown by the game's block moves of them (the build's traced window only)."""
    t = Trace(replay)
    t.own, t.code = own, m.build_code if own is not None else set()
    tap = Tap(m, t)
    try:
        ok = m.go(at, limit, t, passes)
    finally:
        tap.undo()
    return ok, t


def regs_of(m):
    return [m.R[i] for i in REGS]


def state_diff(om, cm, own, prune=None):
    """(first differing game byte or None, [register names that differ]) between two machines at a pass. prune: own bytes that
    now hold the original's value leave the set (the game wrote over the build's start-up bytes); prune is the set of gap bytes
    equal at boot, which stay the build's code until the game writes them."""
    ov, cv = bytearray(om.view()), bytearray(cm.view())
    if prune:
        own.difference_update([a for a in own if ov[a - GAME] == cv[a - GAME]])
        cm.build_code.difference_update([a for a in cm.build_code if a not in prune and ov[a - GAME] == cv[a - GAME]])
    sp = cm.R[12]
    dead = range(max(SCREEN_END, sp - DEAD_STACK), sp) if om.R[12] == sp else ()
    for v in (ov, cv):
        if not getattr(own, 'screen', False):
            v[0:SCREEN_END - GAME] = bytes(SCREEN_END - GAME)
        for a in own:
            v[a - GAME] = 0
        for a in dead:
            v[a - GAME] = 0
    first = None
    if ov != cv:
        first = next(i for i in range(len(ov)) if ov[i] != cv[i]) + GAME
    regs = [NAMES[i] for i, a, b in zip(REGS, regs_of(om), regs_of(cm)) if a != b and not (i == 15 and getattr(own, 'r_free', False))]
    return first, regs


def resync(om, cm, own):
    """The original's game state into the build: memory 0x4000-0xFFFF but the build's own bytes, game-visible registers. -> [(address, the hook's,
    the original's)] of each address of hook code that the game's own code put there from an operand the build patched (own.pairs: an interrupt
    jump the set-up fills in, a pointer): no own byte (equal at boot), so the re-sync switches that hook off."""
    ov, cv = bytearray(om.view()), cm.view()
    for a in own:
        ov[a - GAME] = cv[a - GAME]
    off, pairs, seen = [], getattr(own, 'pairs', ()), set()
    if ov != cv and pairs:
        word = lambda m, a: m[a - GAME] | m[a + 1 - GAME] << 8    # noqa: E731
        for i in (i for i in range(len(ov)) if ov[i] != cv[i]):
            for a in (i + GAME - 1, i + GAME):
                if a < GAME or a >= 0xFFFF or a in seen:
                    continue
                seen.add(a)
                if (word(cv, a), word(ov, a)) in pairs and min(word(cv, a), word(ov, a)) >= 0x100 and cm.hook(word(cv, a)):       # (below: a count, not an address)
                    off.append((a, word(cv, a), word(ov, a)))
    cm.put(ov)
    for i in REGS + (13, 28, 29):
        cm.R[i] = om.R[i]
    return off


def where(a, own, cm):
    if a < 0x4000:
        return 'ROM or environment byte 0x%04X (the original\'s machine reads another value: an environment fault)' % a
    if a in own:
        return 'byte 0x%04X the build changed (a patch site or the build\'s own data)' % a
    if a < SCREEN_END:
        return 'screen or attribute byte 0x%04X the build draws differently' % a
    return None


def _lost(i):
    """The `lost` of a replay's interrupt (Point), or a harmless one."""
    return (i[4] if type(i) is list else getattr(i, 'lost', None)) or (0, 0, False, None)


def _alt(i):
    """The interrupt's exact place in game code the hook had called, None: it has none."""
    return i[5] if type(i) is list else getattr(i, 'alt', None)


def classify(rm, cm, so, sc, at, limit, own, c_final, passes=1):
    """The class of a divergence found at a pass: rm a spare original machine, so / sc the synced window start states of the
    original and the build, `passes` passes before. -> dict(cls, why, evidence...); cls None: a hook call is open at the pass, so
    it is no place to compare the two."""
    cm.restore(sc)
    ok, tc = traced(cm, at, limit, own=own, passes=passes)
    same = ok and cm.view() == c_final[0] and regs_of(cm) == c_final[1]
    c_regs, c_view = regs_of(cm), cm.view()
    out = {'ints_build': len(tc.ints)}
    if not same:
        return dict(out, cls=UNKNOWN, why='the traced re-run of the build\'s window did not end where the run did')
    if tc.open:
        return dict(out, cls=None)
    # The proof is a replay that ends in the build's state; where it takes an interrupt that came inside a hook call only helps to
    # find it. Tried in turn: by T from the call's site; R as the hooks leave it (the fetches of an interrupt between a hook's read of
    # R and its write of R are not in it: 'exit', at each call's return only what that hook lost, as some hooks count them; 'all'); an
    # interrupt in game code the hook had CALLed at the same instruction; both
    first_try = None
    for hold, exact in ((None, False), ('exit', False), ('all', False), (None, True), ('exit', True), ('all', True)):
        if hold and not any(_lost(i)[2] for i in tc.ints) or exact and not any(_alt(i) for i in tc.ints):
            continue
        ints = [Point(_alt(i), _lost(i)) if exact and _alt(i) else list(i) if type(i) is list else i for i in tc.ints]
        rm.restore(so)
        rp = {'ints': ints, 'ports': collections.deque(tc.ports), 'exits': {k: v[1][14] for k, v in tc.exits.items()},
              'limit': 50 * tc.n + 1_000_000, 'hold_r': hold, 'held': []}
        ok_r, tr = traced(rm, at, limit, rp, passes=passes)
        first, regs = state_diff(rm, cm, own) if ok_r else (None, None)
        if ok_r and first is None and not regs and not rp['ints']:
            out['_tc'] = tc
            if hold:
                out['held_r'] = True
            if rm.R[15] != cm.R[15]:
                out['r_off'] = True                 # own.r_free: R alone differs from the replay's
            return dict(out, cls=TIMING, why='a same-content replay of the original with the build\'s interrupt points and inputs ends '
                        'in the build\'s state%s: only time differed' % (', R counted without the interrupts taken between a hook\'s read '
                                                                         'and its write of R (the hook gives R back as if none had come)' if hold else ''))
        first_try = first_try or (ok_r, tr, first, regs, rp)
    ok_r, tr, first, regs, rp = first_try                    # the evidence is the plain replay's
    ev = []                                                   # (conv instruction index, what, class)
    for key, (n, regs_c, hook) in sorted(tc.exits.items(), key=lambda kv: kv[1][0]):
        got = tr.exits.get(key)
        if got is not None and got[1] != regs_c:
            bad = [NAMES[i] for i, a, b in zip(REGS, got[1], regs_c) if a != b and NAMES[i] != 'PC' and not (i == 15 and getattr(own, 'r_free', False))]
            if bad:
                ev.append((n, 'registers %s differ at the return of hook 0x%04X (at 0x%04X): build %s, original %s'
                           % ('/'.join(bad), hook, key[0], ' '.join('%s=%02X' % (NAMES[i], b) for i, b in zip(REGS, regs_c)
                                                                    if NAMES[i] in bad),
                              ' '.join('%s=%02X' % (NAMES[i], a) for i, a in zip(REGS, got[1]) if NAMES[i] in bad)), FAULT))
                break
    both = set(tc.hits) & set(tr.hits)
    cr = (r for r in tc.reads if r[1] in both)
    orr = (r for r in tr.reads if r[1] in both)
    for x, y in zip(cr, orr):
        if (x[1], x[2]) != (y[1], y[2]):
            break
        if x[3] != y[3] and x[2] not in tc.returns and not _returns(cm.mem, x[1]):
            a = x[2]
            w = where(a, own, cm)
            wr = tc.writer.get(a)
            if w is None and wr is not None and wr[1] is not None:
                w = 'byte 0x%04X a hook wrote (hook 0x%04X, at 0x%04X)' % (a, wr[1], wr[0])
            if w is not None:
                ev.append((x[0], 'the game at 0x%04X read %s: build %02X, original %02X' % (x[1], w, x[3], y[3]), FAULT))
            else:
                ev.append((x[0], 'the game at 0x%04X read 0x%04X: build %02X, original %02X (last written by game code at 0x%04X: the '
                           'chain goes back further)' % (x[1], a, x[3], y[3], wr[0] if wr else -1), UNKNOWN))
            break
    if first is not None:
        wr = tc.writer.get(first)
        if wr is not None and wr[1] is not None:
            ev.append((tc.n, 'byte 0x%04X written by hook 0x%04X (at 0x%04X) differs from the original\'s' % (first, wr[1], wr[0]),
                       FAULT))
    keep = getattr(own, 'keep', None)
    if keep and not any(e[2] == FAULT for e in ev):            # no other cause: what a named reader read is not harmless here
        seen, off = {}, []
        for _n, pc, a, v in tr.reads:
            if a in keep:
                seen.setdefault((pc, a), []).append(v)
        for n, pc, a, v in tc.reads:
            if a in keep:
                was = seen.get((pc, a))
                if not was and tr.reads.cut is not None:
                    continue                                # the original's read may be one that was not kept
                if not was or was.pop(0) != v:
                    off.append((n, pc))
        if off:
            ev = [(off[0][0], 'declared bytes were read with other values than the original\'s (by %s) and more than them differs at the '
                   'pass: the value goes further than the notes line says' % ', '.join('0x%04X' % pc for pc in sorted({p for _, p in off})[:12]),
                   FAULT)]
    ev.sort(key=lambda e: e[0])
    evidence = {'byte': None if first is None else '0x%04X' % first, 'registers': regs,
                'writer': None if first is None or first not in tc.writer else '0x%04X' % tc.writer[first][0],
                'replay_reached_pass': ok_r, 'unused_interrupt_points': len(rp['ints']), 'notes': (tc.unknown + tr.unknown)[:3]}
    if tc.approx is not None:
        evidence['approximate'] = tc.approx_why
    if ev and ev[0][2] == FAULT and (tc.approx is None or ev[0][0] < tc.approx):
        return dict(out, cls=FAULT, why=ev[0][1], evidence=evidence)
    if ev and tc.approx is not None:
        return dict(out, cls=UNKNOWN, why='%s (after %s)' % (ev[0][1], tc.approx_why), evidence=evidence)
    if tc.unknown:
        return dict(out, cls=UNKNOWN, why=tc.unknown[0], evidence=evidence)
    cut = [r.cut for r in (tc.reads, tr.reads) if r.cut is not None]
    if cut and not ev:                                        # never a pass: the end states differ, only the cause is not known
        return dict(out, cls=UNKNOWN, why='the replay differs, and the window is too long to trace whole: the game\'s reads after its first %d '
                    'of %d instructions were not kept, a cause there is not seen (NOT MEASURED beyond that)' % (min(cut), tc.n), evidence=evidence)
    return dict(out, cls=UNKNOWN, why=ev[0][1] if ev else 'the replay differs and no first cause was found', evidence=evidence)


def timing_root(om, so, at, limit, first, regs, tc, passes=1):
    """A short description of a timing divergence's root for the notes: the original's own window traced, against the
    build's (tc)."""
    om.restore(so)
    ok, to = traced(om, at, limit, passes=passes)
    w = tc.writer.get(first) if first is not None else None
    what = ('byte 0x%04X' % first) if first is not None else 'registers ' + '/'.join(regs or ())
    s = '%s; interrupts in the window: original %d, build %d' % (what, len(to.ints), len(tc.ints))
    if w is not None:
        s += '; last written at 0x%04X, run %d times in the original\'s window, %d in the build\'s' % (
            w[0], to.hits.get(w[0], 0), tc.hits.get(w[0], 0))
    return s


def own_bytes(om, cm, extra=(), gap=4):
    """The build's own game-memory bytes: those that differ at boot (gaps up to `gap` filled), the screen apart, + extra."""
    ov, cv = om.view(), cm.view()
    diff = [i + GAME for i in range(SCREEN_END - GAME, len(ov)) if ov[i] != cv[i]]
    out = OwnBytes(extra)
    for a, b in zip(diff, diff[1:] + [None]):
        out.add(a)
        if b is not None and b - a <= gap:
            out.update(range(a, b))
    return out


def check(om, cm, at, frames, ranges=(), spare=None, progress=None, root_notes=8, screen=False, r_free=None):
    """Both machines from their start (equal game state but the build's own bytes) to `frames` of the original counted from its
    first pass, which may take LEAD_CAP frames (the start keys, an intro; seen: a 1934-frame start against a window of 1500 gave
    0 passes and PASS). The strict-window pace leaves out the stretch before that pass. r_free: why a difference in R alone is
    advisory (r_unread()). -> report dict; 0 passes: UNMEASURED."""
    keep = frozenset(a for r in ranges for a in range(r.lo, r.hi + 1))
    own = own_bytes(om, cm, keep)
    own.keep, own.screen, own.r_free = keep, screen, bool(r_free)
    ov0, cv0 = om.view(), cm.view()
    own.pairs = {(cv0[b - GAME] | cv0[b + 1 - GAME] << 8, ov0[b - GAME] | ov0[b + 1 - GAME] << 8) for a in own if SCREEN_END <= a for b in (a - 1, a)
                 if GAME < b < 0xFFFF and cv0[b - GAME:b + 2 - GAME] != ov0[b - GAME:b + 2 - GAME]
                 and cv0[b - 1 - GAME] == ov0[b - 1 - GAME] in JUMPS | {0x01, 0x11, 0x21}}            # an operand: LD BC / DE / HL / IX / IY,nn, a jump
    watches = [Watch(m, ranges, side) for m, side in ((om, 'original'), (cm, 'build'))] if ranges else []
    cm.build_code = set(own) - keep                 # run as hook code while the build's: game writes and equal values end it
    same0 = {a for a in own if ov0[a - GAME] == cv0[a - GAME]}     # gap bytes equal at boot: only a game write ends them
    first, regs = state_diff(om, cm, own)
    res = {'passes': 0, 'divergences': [], 'win_o': 0, 'win_c': 0, 'own': len(own), 'start_regs': regs, 'frames': frames,
           'first': None, 'declared': list(ranges), 'screen': screen, 'joined': 0, 'r_free': r_free, 'r_only': 0, 'r_read': None, 'unpaced': 0, 'switched': {}}

    def switched(off):
        for a, was, now in off:
            res['switched'].setdefault(a, (was, now, res['passes'], om.frame))
    if first is not None or regs:
        switched(resync(om, cm, own))
        res['divergences'].append({'pass': 0, 'frame': 0, 'cls': UNKNOWN if regs else TIMING,
                                   'why': 'the build starts with registers %s different' % '/'.join(regs) if regs else 'start'})
    rm = spare
    roots = {}
    told = set()

    def watched(d):
        for w in watches:
            for key, why in list(w.faults.items()):
                if key not in told:                    # one line for the same fault in both machines
                    told.add(key)
                    res['divergences'].append(dict(d, cls=FAULT, why=why))
    end = None                                     # the original's frame the window ends at, known from the first pass
    since = None          # a hook call was open at the last pass: [passes to look again after, its first pass, frame, the build's frame]
    pend, skip = None, False         # the window at hand: [original T, build T, passes]; the one before was joined: this one is no pace

    def paced():
        """The closed window's time goes into the pace: not when a hook call was open at a pass in it (the build may have finished
        the call and gone on while the original was still in it: other work), nor the next one (it takes up the clocks' offset)."""
        nonlocal pend, skip
        if pend is None:
            return
        o, c, n = pend
        if n > 1 or skip:
            res['unpaced'] += n
        else:
            res['win_o'] += o
            res['win_c'] += c
        pend, skip = None, n > 1
    while end is None or om.frame < end or since is not None:
        if since is None:
            paced()
            so, sc = om.save(), cm.save()
            own_s, code_s = set(own), set(cm.build_code)    # the build's bytes at the window start (a traced re-run starts there)
            k = 0
        k += 1
        t_o, t_c, o_frame = om.time(), cm.time(), om.frame
        if not om.go(at, om.frame + pacerun.LEAD_CAP + 1 if end is None else max(end, om.frame + STALL if since else 0) + 1):
            break
        lead, end = end is None, om.frame + frames if end is None else end
        if lead:
            res['first'] = om.frame
        win = om.frame - o_frame
        ok = cm.go(at, cm.frame + max(4 * win, win + STALL))
        res['passes'] += 1
        if progress and res['passes'] % 100 == 0:
            progress('divergence: pass %d, frame %d of %d, %d divergence(s)' % (res['passes'], om.frame, end,
                                                                                len(res['divergences'])))
        d = {'pass': res['passes'], 'frame': om.frame, 'frame_build': cm.frame}
        for w in watches:
            w.at_pass()
        watched(d)
        if not ok:
            res['divergences'].append(dict(d, cls=UNKNOWN, why='the build did not reach the pass within %d frames of the '
                                           'original\'s %d' % (max(4 * win, win + STALL), win)))
            since = pend = None
            switched(resync(om, cm, own))
            continue
        if cm.ports.dma:
            res['dma'] = True                       # DMA transfers are not modelled: memory would differ for no reason
            break
        if not lead:
            pend = [om.time() - t_o + (pend[0] if pend else 0), cm.time() - t_c + (pend[1] if pend else 0), k]
        first, regs = state_diff(om, cm, own, prune=same0)
        res['r_read'] = next((m.r_read for m in (om, cm) if m.r_read is not None), None)
        if r_free and res['r_read'] is not None:
            break                                   # the game reads R after all: nothing here is advisory (run() starts again)
        if first is None and not regs:
            res['r_only'] += bool(r_free) and om.R[15] != cm.R[15]
            since = None
            continue
        if since is not None and k < since[0] and cm.frame - since[3] <= OPEN_FRAMES and cm.R[12] != om.R[12]:
            res['joined'] += 1                      # looked at again after half as many passes more, or when the stacks agree
            continue
        c_final = (cm.view(), regs_of(cm), cm.save())
        o_final = om.save()
        own.clear()
        own.update(own_s)
        cm.build_code.clear()
        cm.build_code.update(code_s)
        got = classify(rm, cm, so, sc, at, cm.frame + max(4 * win, win + STALL), own, c_final, k)
        tc = got.pop('_tc', None)
        res['r_only'] += bool(got.get('r_off'))
        cm.restore(c_final[2])
        state_diff(om, cm, own, prune=same0)
        if got['cls'] is None:                      # inside a hook call: its return address is on the stack; the next pass outside one
            since = [k + max(1, k // 2)] + (since[1:] if since is not None else [res['passes'], om.frame, cm.frame])
            if cm.frame - since[3] <= OPEN_FRAMES:
                res['joined'] += 1
                continue
            got.update(cls=UNKNOWN, why='a hook call stayed open for %d frames (%d passes): nothing was compared in it' % (cm.frame - since[3], k))
        since = None
        d.update(got, byte=None if first is None else '0x%04X' % first, registers=regs)
        key = first if first is not None else tuple(regs)
        roots[key] = roots.get(key, 0) + 1
        if got['cls'] == TIMING and roots[key] == 1 and len([x for x in res['divergences'] if x.get('root')]) < root_notes:
            d['root'] = timing_root(om, so, at, end + 1, first, regs, tc, k)
            om.restore(o_final)
        res['divergences'].append(d)
        switched(resync(om, cm, own))
    paced()
    d = {'pass': res['passes'], 'frame': om.frame, 'frame_build': cm.frame}
    lost = pacerun.rom_writes_text(cm.lost)
    if lost:
        res['divergences'].append(dict(d, cls=FAULT, why=lost))
    if r_free and res['r_read'] is not None:
        res['divergences'].append(dict(d, cls=UNKNOWN, why='R was left out as never read, and the game\'s code at 0x%04X read it' % res['r_read']))
    watched(d)
    if since is not None:
        res['divergences'].append(dict(d, cls=UNKNOWN, why='a hook call was open from pass %d (frame %d) to the end: nothing was compared '
                                       'after it' % tuple(since[1:3])))
    res['recur'] = sorted(((n, k) for k, n in roots.items()), key=lambda x: -x[0])[:5]
    res['ratio'] = res['win_o'] / res['win_c'] if res['win_c'] else None
    cls = [d['cls'] for d in res['divergences']]
    res['verdict'] = ('UNMEASURED' if res.get('dma') or not res['passes'] else 'FAULT' if FAULT in cls else 'PARK' if UNKNOWN in cls else 'PASS')
    res['frames_o'], res['frames_c'] = om.frame, cm.frame
    return res


NO_PASS = ('Divergence check: NOT MEASURED: the original never ran the pass address in %d frames, so nothing was compared (not a pass). '
           'Name code the game runs once a game update, and the keys that start play (`- Pace pass:`, `- Pace start:`)')


def lines(res, horizon=None):
    out = []
    ds = res['divergences']
    by = {}
    for d in ds:
        by[d['cls']] = by.get(d['cls'], 0) + 1
    first = res.get('first') or 0
    out.append('Divergence: %d passes in %d frames of the original%s; %d divergence(s)%s; the build\'s own bytes %d'
               % (res['passes'], res['frames_o'] - first, ' from its first pass (frame %d)' % first if first else '', len(ds), ''.join(', %s %d' % kv for kv in sorted(by.items())), res['own']))
    if res.get('screen'):
        out.append('  the screen and the attributes are compared as well (the notes\' `%s` line)' % SCREEN_KEY)
    if res.get('r_free'):
        out.append('  R (advisory): differed alone at %d passes, not counted: %s; none run here' % (res['r_only'], res['r_free']))
    if res.get('r_again'):
        out.append('  R compared as always: %s, but the game\'s code at 0x%04X read it here' % res['r_again'])
    if res.get('joined'):
        out.append('  %d passes inside a hook call: compared at the next pass outside one; %d passes so left out of the pace' % (
            res['joined'], res['unpaced']))
    for r in res.get('declared') or ():
        used = '; '.join('%s %d times by %s' % (word, sum(r.seen[k].values()), ', '.join('0x%04X' % pc for pc in sorted(r.seen[k])[:12]) +
                         (' and %d more' % (len(r.seen[k]) - 12) if len(r.seen[k]) > 12 else '') or 'no code')
                         for k, word in (('write', 'written'), ('read', 'read')))
        out.append("  BUILD'S OWN BYTES, not compared: %s%s" % (r, ' (--own with no routines: listed, not watched, no proof for B2)' if r.bare else ''))
        out.append('    seen in both machines, traced windows again: %s' % used)
    for a, (was, now, n, f) in sorted((res.get('switched') or {}).items()):
        out.append('  A HOOK SWITCHED OFF BY THIS CHECK: the re-sync at pass %d, frame %d put the original\'s address 0x%04X over the build\'s 0x%04X (hook code) at 0x%04X: '
                   'from there on the build ran without that hook. Name the bytes: `%s 0x%04X-0x%04X: written by <the code that fills them in>; read by '
                   '<the code that uses them, for a jump the jump itself, 0x%04X-0x%04X>: <why>`' % (n, f, now, was, a, OWN_KEY, a, a + 1, a - 1, a - 1))
    if res['ratio'] is not None:
        out.append('  pace over the strict windows (each from equal state): %.3f (original T / build T)' % res['ratio'])
    if ds:
        f = ds[0]
        out.append('  first divergence: pass %d, frame %d: %s (%s)' % (f['pass'], f['frame'], f['cls'], f.get('byte') or
                                                                     '/'.join(f.get('registers') or ()) or '-'))
    for d in [d for d in ds if d['cls'] != TIMING][:5]:
        out.append('  %s at pass %d, frame %d: %s%s' % (d['cls'].upper(), d['pass'], d['frame'], d['why'],
                                                       ('; evidence %s' % d['evidence']) if d.get('evidence') else ''))
    roots = [d for d in ds if d.get('root')]
    for d in roots:
        out.append('  timing root (pass %d, frame %d): %s' % (d['pass'], d['frame'], d['root']))
    if res.get('recur'):
        out.append('  most frequent first differences (count, byte or registers): %s'
                   % ', '.join('%d %s' % (n, ('0x%04X' % k) if isinstance(k, int) else '/'.join(k)) for n, k in res['recur']))
    if horizon:
        out.append('  ' + horizon)
    if res['verdict'] == 'UNMEASURED' and not res.get('dma'):
        out.append(NO_PASS % res['frames_o'])
        return out
    if res['verdict'] == 'UNMEASURED':
        out.append('Divergence check: not measured: the build starts the DMA at frame %d (DMA transfers are not modelled)'
                   % res['frames_o'])
        return out
    without = ', the last part without a hook this check switched off (see above)' if res.get('switched') else ''
    out.append('Divergence check: %s' % {'PASS': 'PASS (strict to the end; divergences timing only%s)' % without if ds else 'PASS (no divergence)',
                                          'FAULT': 'FAULT (a hook side effect: see above)',
                                          'PARK': 'PARK (a divergence the check could not prove: evidence above)'}[res['verdict']])
    return out


def horizon_line(verified, total):
    """The verify horizon: frames verified against the recording's."""
    if not total or verified is None:
        return None
    if verified >= total:
        return 'verify horizon: all %d recording frames' % total
    return ('verify horizon: %d of %d recording frames (%d%%): frames after %d are NOT verified (a fault that first shows later '
            'is not caught)' % (verified, total, 100 * verified // total, verified))


def r_unread(z80, survey):
    """Why a difference in R alone cannot matter to this game, in words, or None: a survey (the survey.json file) of this very
    snapshot over every recording, whole, that states exec.game_reads_r false (surveypred.measure)."""
    try:
        with open(survey, encoding='utf-8') as f:
            js = json.load(f)
        with open(z80, 'rb') as f:
            same = js['inputs']['z80'] == hashlib.md5(f.read()).hexdigest()
        p = next(x for x in js['predicates'] if x['predicate'] == 'exec.game_reads_r')
        if same and js['inputs']['rzx'] and p['value'] is False and js['measured']['whole'] is True:
            return 'the survey found no read of R by the game (%s)' % p['scope']
    except (OSError, ValueError, KeyError, TypeError, StopIteration):
        pass
    return None


def run(z80, nex, at, start='', keys=None, frames=pacerun.FRAMES, ranges=(), progress=None, screen=False, survey=None):
    """The check on a snapshot and a build: -> report dict (check()). ranges: the declared OwnRanges (declared()); screen:
    screen_too(); survey: the survey.json for r_unread(), by default the run folder's (FOLDER/survey, the build in FOLDER/out)."""
    if survey is None:
        survey = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(nex))), 'survey', 'survey.json')
    r_free = r_unread(z80, survey)
    seen = [copy.deepcopy(r.seen) for r in ranges]
    for why in (r_free, None):
        om, cm, rm = machines(z80, nex, start, keys)
        res = check(om, cm, at, frames, ranges, spare=rm, progress=progress, screen=screen, r_free=why)
        if why is None or res['r_read'] is None:
            break
        for r, s in zip(ranges, seen):
            r.seen = copy.deepcopy(s)
    if r_free and why is None:
        res['r_again'] = (r_free, res['r_read'] or 0)
    return res


def machines(z80, nex, start='', keys=None):
    """The original and the build as Machines, keys as pacerun.measure presses them; and a spare original for replays."""
    from skoolkit.simulator import Simulator
    o, snap = pacerun.original_sim(z80)
    start = pacerun.start_keys(start)
    from .simrun import parse_keys
    after = max([(b if b is not None else a) + 1 for a, b, _ in parse_keys(start)] or [0])
    sched = pacerun.schedule(start, pacerun.KEYS.split(',') if keys is None else list(keys), after)

    def orig():
        sim = Simulator(tap_memory(o.memory), {})
        sim.registers[:] = list(o.registers)
        return Machine(sim, None, snap.tstates, sched)
    c, st = pacerun.converted_sim(nex, snap.pc)
    return orig(), Machine(c, st, snap.tstates, sched, pacerun.default_hook_code()), orig()


# --- selfcheck: synthetic games ---
#   0x8000 loop: CALL 0x8100 (the hooked site), LD A,C : INC A : LD C,A : LD (0x9300),A, XOR A : LD (0x9301),A (the frame
#   flag), wait: CALL rng : LD A,(0x9301) : OR A : JR Z,wait : JP loop.  IM 2 (I = 0x90, table 0x9000-0x9100 of 0x91) ->
#   0x9191: PUSH AF : LD A,1 : LD (0x9301),A : POP AF : EI : RETI.  0x8100 work: LD A,(0x9302) : LD (0x9303),A : RET.
#   rng (0x8200): LD A,(0x9304) : INC A : AND 0x0F : LD (0x9304),A : LD L,A : LD H,page : LD A,(HL) : LD (0x9302),A : RET.
#   The build's hook at 0x3900 does work's job, waits (time only) and puts R right (it adds time: the wait loop stirs fewer).
#   compose: CALL 0x8300 each loop: 8 graphic bytes (0x9330, every other time the empty 0x9338) byte by byte into the cell
#   buffer 0x9320, from there by LDIR to the screen; the build's graphic is blank. 'read': the loop also reads the buffer;
#   'use': and keeps the value (0x9307); 'ldir': the same with the graphic moved in by LDIR; 'move': the LDIR goes to game data (0x9340), not the screen.
#   slow: work then waits slow * 3,300 T and keeps the frame flag as it finds it (0x9308): where an interrupt lands in it matters.
def _game(rng_page=0xA0, rom_read=False, attr_read=False, compose=None, low=False, slow=0, reads_r=False, two=False):
    from .build import rom48
    mem = list(rom48()[:0x4000]) + [0] * 0xC000
    loop = [0xCD, 0x00, 0x81, 0x79, 0x3C, 0x4F, 0x32, 0x00, 0x93, 0xAF, 0x32, 0x01, 0x93]
    if two:
        loop[3:3] = [0xCD, 0x40, 0x81]                          # a second routine, a RET alone
        mem[0x8140] = 0xC9
    if rom_read:
        loop += [0x3A, 0x05, 0x00, 0x32, 0x05, 0x93]            # LD A,(0x0005) : LD (0x9305),A
    if attr_read:
        loop += [0x3A, 0x00, 0x58, 0x32, 0x06, 0x93]            # LD A,(0x5800) : LD (0x9306),A
    if reads_r:
        loop += [0xED, 0x5F, 0x32, 0x09, 0x93]                  # LD A,R : LD (0x9309),A
    if compose:
        loop += [0xCD, 0x00, 0x83]
        code = [0x3A, 0x00, 0x93, 0xE6, 0x01, 0x07, 0x07, 0x07, 0xC6, 0x30, 0x6F, 0x26, 0x93, 0x11, 0x20, 0x93, 0x06, 0x08, 0x7E,
                0x12, 0x23, 0x13, 0x10, 0xFA, 0x21, 0x20, 0x93, 0x11, *((0x40, 0x93) if compose == 'move' else (0x00, 0x40)), 0x01, 0x08, 0x00, 0xED, 0xB0, 0x21, 0x00, 0x00, 0x54, 0x5D, 0x0E, 0x00, 0xC9]
        if compose == 'ldir':
            code[16:24] = [0x01, 0x08, 0x00, 0xED, 0xB0, 0x00, 0x00, 0x00]
        mem[0x8300:0x8300 + len(code)] = code
        mem[0x9330:0x9338] = [0x18, 0x3C, 0x7E, 0xFF, 0xFF, 0x7E, 0x3C, 0x18]
        loop = loop[:-3] + [0xC5] + loop[-3:] + [0xC1]            # C is the loop's counter
        if compose in ('read', 'use', 'ldir'):
            loop += [0x3A, 0x23, 0x93] + ([0x32, 0x07, 0x93] if compose != 'read' else [])     # LD A,(0x9323) [: LD (0x9307),A]
    wait = 0x8000 + len(loop)
    loop += [0xCD, 0x00, 0x82, 0x3A, 0x01, 0x93, 0xB7, 0x28, 0xF7, 0xC3, 0x00, 0x80]
    mem[0x8000:0x8000 + len(loop)] = loop
    mem[0x8100:0x8107] = [0x3A, 0x02, 0x93, 0x32, 0x03, 0x93, 0xC9]
    mem[0x8200:0x8211] = [0x3A, 0x04, 0x93, 0x3C, 0xE6, 0x0F, 0x32, 0x04, 0x93, 0x6F, 0x26, rng_page, 0x7E, 0x32, 0x02, 0x93,
                          0xC9]
    mem[0x9000:0x9101] = [0x91] * 0x101
    mem[0x9191:0x919D] = [0xF5, 0x3E, 0x01, 0x32, 0x01, 0x93, 0xF1, 0xFB, 0xED, 0x4D]
    mem[0x8E00:0x8E08] = [0x06, 40, 0x76, 0x10, 0xFD, 0xC3, 0x00, 0x80]       # a title: LD B,40 : HALT : DJNZ the HALT : JP loop
    if low:                                                     # the interrupt counts frames in the attributes (0x5820); the loop keeps it
        mem[0x9191:0x91A2] = [0xF5, 0x3E, 0x01, 0x32, 0x01, 0x93, 0x3A, 0x20, 0x58, 0x3C, 0x32, 0x20, 0x58, 0xF1, 0xFB, 0xED, 0x4D]
    mem[0xA000:0xA010] = [(i * 37 + 11) & 0xFF for i in range(16)]
    if slow:                    # LD A,(0x9302) : LD (0x9303),A : PUSH BC : LD C,slow : LD B,0 : DJNZ $ : DEC C : JR NZ : POP BC : LD A,(0x9301) : LD (0x9308),A : RET
        mem[0x8106:0x8118] = [0xC5, 0x0E, slow, 0x06, 0x00, 0x10, 0xFE, 0x0D, 0x20, 0xF9, 0xC1, 0x3A, 0x01, 0x93, 0x32, 0x08, 0x93, 0xC9]
    assert mem[wait + 7] == 0x28
    return mem


def _hook(delay, rfix, clobber=False, stray=False, paint=False, long=0, borrow=False, mark=False, pre=0):
    """The hook at 0x3900: PUSH AF : LD A,R : LD (0x3A00),A : POP AF, work's two loads, a wait (B kept), [faults], then
    R = saved + rfix (bit 7 kept) with A, F, B kept, RET. long: a wait of that many 3,300 T more (over a frame: interrupts come
    inside the call). borrow: work itself runs, the hook's own address pushed and a jump. mark: it writes the game's byte 0x5820.
    borrow 'call': work is CALLed. pre: a wait of so many 3,300 T before all this."""
    h = [0xF5, 0xED, 0x5F, 0x32, 0x00, 0x3A, 0xF1, 0x3A, 0x02, 0x93, 0x32, 0x03, 0x93,
         0xC5, 0x06, delay, 0x10, 0xFE, 0xC1]
    if borrow:                                                    # PUSH HL : LD HL,back : EX (SP),HL : JP work : back:
        h[7:13] = [0xCD, 0x00, 0x81] if borrow == 'call' else [0xE5, 0x21, 0x0F, 0x39, 0xE3, 0xC3, 0x00, 0x81]
    if long:                                                      # PUSH BC : LD C,long : LD B,0 : DJNZ $ : DEC C : JR NZ : POP BC (F is lost)
        h += [0xF5, 0xC5, 0x0E, long, 0x06, 0x00, 0x10, 0xFE, 0x0D, 0x20, 0xF9, 0xC1, 0xF1]
    if mark:
        h += [0xF5, 0x3E, 0x77, 0x32, 0x20, 0x58, 0xF1]           # LD A,0x77 : LD (0x5820),A
    if clobber:
        h += [0x0E, 0x55]                                         # LD C,0x55: a register the game uses
    if stray:
        h += [0xF5, 0x3E, 0xAA, 0x32, 0x10, 0x93, 0xF1]           # a write over a game byte (0x9310)
    if paint:
        h += [0xF5, 0x3E, 0x47, 0x32, 0x00, 0x58, 0xF1]           # an attribute the build paints (the game reads it)
    if pre:                                                       # over the PUSH AF before LD A,R; borrow 'call' only (no address in it)
        h[0:0] = [0xF5, 0xC5, 0x0E, pre, 0x06, 0x00, 0x10, 0xFE, 0x0D, 0x20, 0xF9, 0xC1, 0xF1]
    h += [0xF5, 0xC5, 0x3A, 0x00, 0x3A, 0x47, 0xC6, rfix & 0xFF, 0xA8, 0xE6, 0x7F, 0xA8, 0xED, 0x4F, 0xC1, 0xF1, 0xC9]
    return h


def _pair(rng_page=0xA0, rom_read=False, attr_read=False, rom_diff=False, title=False, compose=None, low=False, slow=0, reads_r=False, two=False, **hk):
    """(original Machine, build Machine, spare original) for a synthetic game and hook. isr: the interrupt routine is hooked too
    (JP 0x3980), its hook ends with a RET; 'bad': and loses B. two: a second routine with a hook that waits over a frame and hands R on with the
    interrupts' fetches in it; 'bad': one too many."""
    from skoolkit.simulator import Simulator
    from .sk import _rw_simulator
    regs = {'PC': 0x8E00 if title else 0x8000, 'SP': 0xFF00, 'I': 0x90, 'R': 0x23}
    rw = _rw_simulator()
    mk = lambda mem, cls: cls(tap_memory(mem), dict(regs))

    def orig():
        sim = mk(_game(rng_page, rom_read, attr_read, compose, low, slow, reads_r, two), Simulator)
        sim.registers[26], sim.registers[27] = 1, 2
        return Machine(sim, None, 0, [(0, None, [])])
    def build(rfix, rfix2=0):
        mem = _game(rng_page, rom_read, attr_read, compose, low, slow, reads_r, two)
        if compose:
            mem[0x9330:0x9338] = [0] * 8                          # the figure's graphic blanked
        mem[0x8001:0x8003] = [0x00, 0x39]
        h = _hook(hk.get('delay', 40), rfix, hk.get('clobber'), hk.get('stray'), hk.get('paint'), hk.get('long', 0), hk.get('borrow'), hk.get('mark'), hk.get('pre', 0))
        mem[0x3900:0x3900 + len(h)] = h
        if rom_diff:
            mem[0x0005] ^= 0xFF
        if two:              # PUSH AF : LD A,R : PUSH BC : the long wait : R = R + rfix2 (bit 7 kept) : POP BC : POP AF : RET
            mem[0x8004:0x8006] = [0xA0, 0x39]
            mem[0x39A0:0x39BC] = [0xF5, 0xED, 0x5F, 0xC5, 0x0E, 24, 0x06, 0x00, 0x10, 0xFE, 0x0D, 0x20, 0xF9, 0xED, 0x5F, 0x47, 0xC6, rfix2 & 0xFF, 0xA8,
                                  0xE6, 0x7F, 0xA8, 0xED, 0x4F, 0xC1, 0xF1, 0xC9, 0x00]
        if hk.get('isr'):
            mem[0x9191:0x9194] = [0xC3, 0x80, 0x39]
            e = [0xF5, 0x3E, 0x01, 0x32, 0x01, 0x93, 0xF1, 0xFB, 0xC9]
            mem[0x3980:0x398A] = e[:7] + [0x04] + e[7:] if hk['isr'] == 'bad' else e + [0]
        return mem

    def delta(mem, cls):                                      # R across one call of the routine (or the hook)
        s = mk(mem, cls)
        s.registers[24], s.registers[12] = 0x8000, 0xFF00
        return _r_delta(s, 0x8003)
    rfix = (delta(_game(rng_page, rom_read, attr_read, compose, slow=slow), Simulator) - delta(build(0), rw)) & 0x7F   # measured, as a verifier does
    rfix2 = 0
    if two:
        s = [mk(_game(two=True), Simulator), mk(build(0), rw)]
        for x in s:
            x.registers[24], x.registers[12] = 0x8003, 0xFF00
        rfix2 = (_r_delta(s[0], 0x8006) - _r_delta(s[1], 0x8006) + (two == 'bad')) & 0x7F
    sim = mk(build(rfix + hk.get('roff', 0), rfix2), rw)
    sim.registers[26], sim.registers[27] = 1, 2
    c = Machine(sim, None, 0, [(0, None, [])], hook_code=lambda pc, st: 0x3900 <= pc < 0x3A00)
    return orig(), c, orig()


def _wrapped():
    """(original, build, spare) of a game whose set-up fills in its interrupt jump: 0x8000 LD HL,0x8200 / 0x8003 LD (0x9192),HL / LD HL,0 / IM 2 and EI / 0x8010
    the pass: HALT, count in 0x9300, again. 0x9191: JP to the handler (both 0 at boot). The build's operand is its wrapper 0x3900, which
    keeps every register, R too, and goes on at 0x8200."""
    from skoolkit.simulator import Simulator
    from .sk import _rw_simulator

    def game(entry):
        m = [0] * 65536
        m[0x8000:0x800E] = [0x21, entry & 255, entry >> 8, 0x22, 0x92, 0x91, 0x21, 0, 0, 0xED, 0x5E, 0xFB, 0x18, 2]      # JR 0x8010
        m[0x8010:0x801B] = [0x76, 0x3A, 0x00, 0x93, 0x3C, 0x32, 0x00, 0x93, 0xC3, 0x10, 0x80]
        m[0x8200:0x820A] = [0xF5, 0x3E, 0x01, 0x32, 0x01, 0x93, 0xF1, 0xFB, 0xED, 0x4D]
        m[0x9000:0x9101] = [0x91] * 257
        m[0x9191] = 0xC3
        m[0x3900:0x3913] = [0xF5, 0x3E, 0x10, 0x3D, 0x20, 0xFD, 0xED, 0x5F, 0xD6, 38, 0xE6, 0x7F, 0xED, 0x4F, 0xF1, 0xC3, 0x00, 0x82, 0]   # PUSH AF, 16 rounds, R less its own
        return m
    regs = {'PC': 0x8000, 'SP': 0xFF00, 'I': 0x90, 'R': 0x23}
    orig = lambda: Machine(Simulator(tap_memory(game(0x8200)), dict(regs)), None, 0, [(0, None, [])])       # noqa: E731
    return orig(), Machine(_rw_simulator()(tap_memory(game(0x3900)), dict(regs)), None, 0, [(0, None, [])], hook_code=lambda pc, st: 0x3900 <= pc < 0x3A00), orig()


def _r_delta(sim, stop):
    r0 = sim.registers[15]
    for _ in range(40000):
        if sim.registers[24] == stop:
            break
        sim.opcodes[sim.memory[sim.registers[24]]]()
    return (sim.registers[15] - r0) & 0x7F


def selfcheck():
    """Test the tests: a do-nothing build (time only) passes with timing divergences; each fault build fails as a hook side
    effect. -> [problems]"""
    bad = []
    cases = [('do-nothing build (random byte stirred in the wait loop)', {}, 'PASS'),
             ('no added time', {'delay': 1}, 'PASS'),
             ('clobbered register (C)', {'clobber': True}, 'FAULT'),
             ('stray write (game counter)', {'stray': True}, 'FAULT'),
             ('R miscounted by 1 at the hook return', {'roff': 1}, 'FAULT'),
             ('random routine reads a patched byte (heartland-like)', {'rng_page': 0x80}, 'FAULT'),
             ('attribute the build paints read by the game (jet_set_willy_2-like)', {'paint': True, 'attr_read': True}, 'FAULT'),
             ('ROM byte differs (batman-like)', {'rom_read': True, 'rom_diff': True}, 'FAULT')]
    for name, kw, want in cases:
        try:
            om, cm, rm = _pair(**kw)
            res = check(om, cm, 0x8000, 12, spare=rm)
        except Exception as e:      # noqa: BLE001 - a selfcheck reports
            bad.append('divergence selfcheck %s: crashed: %r' % (name, e))
            continue
        ds = res['divergences']
        if res['verdict'] != want:
            bad.append('divergence selfcheck %s: %s, want %s (%s)' % (name, res['verdict'], want,
                                                                    [(d['cls'], d['why']) for d in ds if d['cls'] != TIMING][:2]))
        elif want == 'PASS' and kw.get('delay') is None and not any(d['cls'] == TIMING for d in ds):
            bad.append('divergence selfcheck %s: no timing divergence: the case does not exercise the classifier' % name)
        elif want == 'FAULT' and not any(d['cls'] == FAULT for d in ds):
            bad.append('divergence selfcheck %s: failed but not as a hook side effect' % name)
        elif want == 'PASS' and res['ratio'] is not None and not 0.98 <= res['ratio'] <= 1.02:
            bad.append('divergence selfcheck %s: strict-window pace %.3f' % (name, res['ratio']))
    # a window longer than what may be kept (the_sentinel: 2,161 frames to its first pass): a side effect among the reads kept is found, one
    # past them is unknown with the place, never a pass; a timing divergence needs no reads: its proof is the end state
    global READS_MAX
    full = READS_MAX
    try:
        for most, kw, want, word in ((full, {'rom_read': True, 'rom_diff': True}, 'FAULT', 'ROM'), (4000, {'rom_read': True, 'rom_diff': True}, 'FAULT', 'ROM'),
                                     (0, {'rom_read': True, 'rom_diff': True}, 'PARK', 'NOT MEASURED beyond'), (0, {}, 'PASS', '')):
            READS_MAX = most
            ms = _pair(**kw)
            res = check(ms[0], ms[1], 0x8000, 12, spare=ms[2])
            if res['verdict'] != want or not any(word in str(d['why']) for d in res['divergences']):
                bad.append('divergence selfcheck, %d reads kept: %s, want %s with "%s" (%s)' % (most, res['verdict'], want, word, [d['why'] for d in res['divergences']][:2]))
    finally:
        READS_MAX = full
    # an interrupt jump whose address the game's own set-up fills in, from an operand the build patched to its wrapper (The Sentinel): the
    # re-sync puts the original's address there, and says so; declared with the jump as the reader it stays, and the check goes on; the jump
    # itself inside the range, or not named, is code run from declared bytes
    line = '%s 0x9%%s-0x9193: written by 0x8003-0x8003; read by %%s: the set-up puts the wrapper into the interrupt jump' % OWN_KEY
    for name, note, want, words, off in (('not declared', '', ('PARK', 'FAULT', 'PASS'), 'A HOOK SWITCHED OFF', True),
                                         ('declared, the jump named', line % ('192', '0x9191-0x9191'), ('PASS',), '', False),
                                         ('the jump inside the range', line % ('191', '0x8300-0x8310'), ('FAULT',), 'runs from them', False),
                                         ('the jump not named', line % ('192', '0x8300-0x8310'), ('FAULT',), 'runs from them', False)):
        ranges, wrong = declared(note)
        ms = _wrapped()
        res = check(ms[0], ms[1], 0x8010, 12, ranges, spare=ms[2])
        said = '\n'.join(lines(res))
        if wrong or res['verdict'] not in want or words not in said or bool(res['switched']) != off or res['passes'] < 8 \
                or bool(res['switched']) and res['switched'].get(0x9192, ())[:2] != (0x3900, 0x8200):
            bad.append('divergence selfcheck, interrupt jump %s: %s, want %s with %r; switched off %s (%s)' % (
                name, res['verdict'], want, words, res['switched'], wrong or said[-400:]))
    # a hook's write that the ROM swallows is a fault even when every pass agrees; none of them is none
    for got, want in (({(0x2802, 0x2810): (0x5A, 0)}, 'FAULT'), ({}, 'PASS')):
        ms = _pair()
        ms[1].lost = got
        res = check(ms[0], ms[1], 0x8000, 12, spare=ms[2])
        if res['verdict'] != want or bool(got) != ('writes into ROM' in str([d['why'] for d in res['divergences']])):
            bad.append('divergence selfcheck, a hook\'s write into ROM %r: %s, want %s' % (got, res['verdict'], want))
    # the window starts at the first pass: a start longer than the window is still compared (a fault is found); no pass at all
    # is not measured, never PASS
    for name, kw, at, first, want in (('late first pass', {}, 0x8000, 40, 'PASS'),
                                      ('late first pass, clobbered register', {'clobber': True}, 0x8000, 40, 'FAULT'),
                                      ('no pass', {}, 0xB000, 0, 'UNMEASURED')):
        ms = _pair(title=True, **kw)
        cap, pacerun.LEAD_CAP = pacerun.LEAD_CAP, 60
        try:
            res = check(ms[0], ms[1], at, 12, spare=ms[2])
        finally:
            pacerun.LEAD_CAP = cap
        said = lines(res)[-1]
        if res['verdict'] != want or (res['first'] or 0) < first or (want == 'UNMEASURED') != ('NOT MEASURED' in said) \
                or want == 'PASS' and res['passes'] < 8:
            bad.append('divergence selfcheck %s: %s, first pass at %s, %d passes: %s' % (name, res['verdict'], res['first'],
                                                                                       res['passes'], said))
    # a pass stops only with the game's own page at ADDR's slot (avalon B2: the check stopped inside hook page code at the
    # `Pace pass` address and called its registers a hook side effect); negative: with the game's page there, the same
    # code still stops (the game loop's pass and the hook's three runs: 4 a frame)
    for page, lo, hi in ((pacerun.HOOK_PAGE, 18, 21), (5, 72, 84)):
        sim, st = pacerun.hook_page_sim(True, page)
        m = Machine(sim, st, 0, [(0, None, [])])
        stops, pages = 0, set()
        while m.go(0xA000, 20):
            stops += 1
            pages.add(st['mmu'][5])
        if pages != {5} or not lo <= stops <= hi:
            bad.append('divergence selfcheck: hook page %d at the pass address: %d stops in 20 frames (want %d-%d), slot 5 '
                       'pages at the stops %s (want [5])' % (page, stops, lo, hi, sorted(pages)))
    # a hook page's code at a game slot is the hook's: one call, one return, no game run of 0xA000 in it; with the game's page
    # there the same code is the game's
    for page, runs in ((pacerun.HOOK_PAGE, 1), (5, 4)):
        sim, st = pacerun.hook_page_sim(True, page)
        m, tr = Machine(sim, st, 0, [(0, None, [])], pacerun.default_hook_code()), Trace()
        m.go(0x8000, 20)
        m.go(0x8000, 20, tr)
        if tr.hits.get(0xA000) != runs or {k[0] for k in tr.exits} != {0x8008}:
            bad.append('divergence selfcheck: page %d at slot 5: the game ran 0xA000 %s times (want %d), hook returns at %s' % (
                page, tr.hits.get(0xA000), runs, sorted('0x%04X' % k[0] for k in tr.exits)))
        # an interrupt point is an address and its count: the page's own code there counted 3 more, a place the original's replay never
        # reached (sir_fred, pass 1497); the build's own bytes in game memory are still counted
        if tr.count(0xA000) != runs:
            bad.append('divergence selfcheck: page %d at slot 5: 0xA000 counted %d times (want %d)' % (page, tr.count(0xA000), runs))
    sim, st = pacerun.hook_page_sim(True, 5)
    m, tr = Machine(sim, st, 0, [(0, None, [])], pacerun.default_hook_code()), Trace()
    m.build_code = {0xA000, 0xA001}
    m.go(0x8000, 20)
    m.go(0x8000, 20, tr)
    if tr.sites.get(0xA000) != 4 or tr.count(0xA000) != 4:
        bad.append('divergence selfcheck: the build\'s own bytes at 0xA000 counted %s times (want 4)' % tr.sites.get(0xA000))
    # interrupts inside a hook call: R without their fetches is no fault, any other R is; the same when the hook runs the game's
    # own routine. A variable in the screen's memory: compared with `screen`, and a hook's write to it is found only then
    for name, kw, screen, want, held in (
            ('interrupts inside a long hook', {'long': 24}, False, 'PASS', True),
            ('the same, R miscounted by 1', {'long': 24, 'roff': 1}, False, 'FAULT or PARK', None),
            ('one hook loses them, a second counts them', {'long': 24, 'two': True}, False, 'PASS', True),
            ('the same, the second one too many', {'long': 24, 'two': 'bad'}, False, 'FAULT or PARK', None),
            ('a hook that runs the game\'s own routine by a jump', {'long': 24, 'borrow': True}, False, 'PASS', True),
            ('the same, R miscounted by 1', {'long': 24, 'borrow': True, 'roff': 1}, False, 'FAULT or PARK', None),
            ('the same, a register lost', {'long': 24, 'borrow': True, 'clobber': True}, False, 'FAULT or PARK', None),
            ('a jump into the game\'s routine, short', {'borrow': True}, False, 'PASS', None),
            ('a frame counter in the attributes, compared', {'low': True, 'long': 24}, True, 'PASS', None),
            ('a hook writes it, screen compared', {'low': True, 'mark': True}, True, 'FAULT', None),
            ('a hook writes it, screen not compared', {'low': True, 'mark': True}, False, 'PASS', None)):
        om, cm, rm = _pair(**kw)
        res = check(om, cm, 0x8000, 12, spare=rm, screen=screen)
        got = any(d.get('held_r') for d in res['divergences'])
        if res['verdict'] not in want or res['passes'] < 4 or held and not got or screen != ('compared as well' in '\n'.join(lines(res))):
            bad.append('divergence selfcheck %s: %s after %d passes, want %s (%s)' % (name, res['verdict'], res['passes'], want, [
                (d['cls'], d['why'][:200]) for d in res['divergences'] if d['cls'] != TIMING][:2] or got))
    # an interrupt in the game's routine a hook CALLs, late (pre: the hook waits first): its place there counts, not its time
    for name, kw, want in (('', {}, ('PASS',)), (', a register lost', {'clobber': True}, ('FAULT', 'PARK'))):
        om, cm, rm = _pair(slow=1, borrow='call', pre=1, **kw)
        cm.cyc = FRAME_C - 8 * 5000
        res = check(om, cm, 0x8000, 3, spare=rm)
        if res['verdict'] not in want or not res['divergences']:
            bad.append('divergence selfcheck an interrupt in a routine the hook calls%s: %s, want %s' % (name, res['verdict'], want))
    # the pass is in the interrupt routine and comes while a hook's call runs (a routine longer than a frame): no compare there, but
    # at the next pass outside; a fault inside such a call is still no pass, and a call that never ends is said
    for name, kw, want in (('', {'borrow': 'call', 'slow': 24}, ('PASS',)), (' (a jump with its own return)', {'borrow': True, 'slow': 24}, ('PASS',)),
                           (' (the hook\'s own wait)', {'long': 24}, ('PASS',)),
                           (', a register lost', {'borrow': 'call', 'slow': 24, 'clobber': True}, ('FAULT', 'PARK')),
                           (', a stray write', {'borrow': True, 'slow': 24, 'stray': True}, ('FAULT', 'PARK')),
                           (', open for too long', {'borrow': 'call', 'slow': 90}, ('PARK',))):
        global OPEN_FRAMES
        om, cm, rm = _pair(**kw)
        cap, OPEN_FRAMES = OPEN_FRAMES, 0 if 'too long' in name else OPEN_FRAMES
        try:
            res = check(om, cm, 0x9191, 5, spare=rm)
        finally:
            OPEN_FRAMES = cap
        why = [d['why'] for d in res['divergences'] if d['cls'] != TIMING]
        if res['verdict'] not in want or not res['joined'] or not res['unpaced'] or 'inside a hook call' not in '\n'.join(lines(res)) \
                or 'too long' in name and not any('stayed open' in x for x in why):
            bad.append('divergence selfcheck a pass inside a hook call%s: %s, want %s, %d joined (%s)' % (
                name, res['verdict'], want, res['joined'], [x[:200] for x in why][:2]))
    # the interrupt routine has a hook of its own that ends with a RET, and it comes while the game's routine runs inside another
    # hook's call (cyc: the build's frame ends in that routine): that call is not over; what either hook loses is still found
    for borrow in ('call', True):
        for name, kw, want in (('', {}, 'PASS'), (', B lost in the handler\'s hook', {'isr': 'bad'}, 'FAULT'),
                               (', a register lost', {'clobber': True}, 'FAULT'), (', R miscounted by 1', {'roff': 1}, 'FAULT')):
            om, cm, rm = _pair(**dict({'slow': 1, 'borrow': borrow, 'isr': 1}, **kw))
            cm.cyc = FRAME_C - 8 * 2000
            res = check(om, cm, 0x8000, 5, spare=rm)
            if res['verdict'] != want or not res['divergences']:
                bad.append('divergence selfcheck a hooked interrupt inside a hook call (borrow %s)%s: %s, want %s (%s)' % (
                    borrow, name, res['verdict'], want, [(d['cls'], d['why'][:200]) for d in res['divergences'] if d['cls'] != TIMING][:1]))
    # an interrupt on the way into a hook (the site's own CALL just ran), and one on the pass address itself: both have their
    # place in the original's replay, and a fault next to them is still found
    for name, at, cyc, kw, want in (('an interrupt at a hook\'s entry', 0x8000, FRAME_C - 8, {}, 'PASS'),
                                    ('the same, R miscounted by 1', 0x8000, FRAME_C - 8, {'roff': 1}, 'FAULT'),
                                    ('the same, a register lost', 0x8000, FRAME_C - 8, {'clobber': True}, 'FAULT'),
                                    ('an interrupt on the pass address', 0x8200, 5 * 64, {}, 'PASS'),
                                    ('the same, a register lost', 0x8200, 5 * 64, {'clobber': True}, 'FAULT')):
        om, cm, rm = _pair(**kw)
        cm.cyc = cyc
        res = check(om, cm, at, 3 if at == 0x8000 else 1, spare=rm)
        hard = [d['cls'] for d in res['divergences'] if d['cls'] != TIMING]
        if res['verdict'] != want or not res['divergences'] or at == 0x8000 and hard[:1] == [UNKNOWN]:     # proven in that very window
            bad.append('divergence selfcheck %s: %s, want %s (%s)' % (name, res['verdict'], want, [
                (d['cls'], d['why'][:200], (d.get('evidence') or {}).get('unused_interrupt_points')) for d in res['divergences'] if d['cls'] != TIMING][:1]))
    if not screen_too('- Notes\n%s the ULA stays the game\'s own\n' % SCREEN_KEY) or screen_too('- the screen compared: no line\n'):
        bad.append('divergence selfcheck: the notes\' screen line is read wrong')
    return bad + _selfcheck_r() + _selfcheck_own()


def _selfcheck_r():
    """R in a game that never reads it: advisory only with a survey over the whole recordings, only R, and never once the game reads it."""
    import tempfile
    bad = []
    say = lambda what, got: bad.append('divergence selfcheck, R never read: %s: %s' % (what, got))
    for name, kw, why, want in (('R miscounted', {'roff': 1}, 'survey', 'PASS'), ('the same, no survey', {'roff': 1}, None, 'FAULT'),
                                ('a register lost as well', {'roff': 1, 'clobber': True}, 'survey', 'FAULT'),
                                ('a stray write as well', {'roff': 1, 'stray': True}, 'survey', 'FAULT'),
                                ('the game reads R after all', {'reads_r': True}, 'survey', 'PARK')):
        om, cm, rm = _pair(**kw)
        res = check(om, cm, 0x8000, 6, spare=rm, r_free=why)
        if res['verdict'] != want or want == 'PASS' and not (res['r_only'] and 'R (advisory): differed alone at' in '\n'.join(lines(res))):
            say(name, '%s, want %s; R alone %d' % (res['verdict'], want, res['r_only']))
    global machines
    kept = machines
    with tempfile.TemporaryDirectory() as d:
        z80, out = os.path.join(d, 'g.z80'), os.path.join(d, 'survey')
        os.makedirs(out)
        with open(z80, 'wb') as f:
            f.write(b'snapshot')
        good = {'inputs': {'z80': hashlib.md5(b'snapshot').hexdigest(), 'rzx': ['1']}, 'measured': {'whole': True},
                'predicates': [{'predicate': 'exec.game_reads_r', 'value': False, 'scope': '1 recording(s), every recording whole'}]}
        for name, js, want in (('a whole survey', good, True), ('one cut short', dict(good, measured={'whole': False}), False),
                               ('no recording', dict(good, inputs=dict(good['inputs'], rzx=[])), False),
                               ('another snapshot', dict(good, inputs=dict(good['inputs'], z80='0')), False),
                               ('R unknown', dict(good, predicates=[dict(good['predicates'][0], value='unknown')]), False), ('no survey', {}, False),
                               ('a whole survey', good, True)):
            with open(os.path.join(out, 'survey.json'), 'w', encoding='utf-8') as f:
                json.dump(js, f)
            if bool(r_unread(z80, os.path.join(out, 'survey.json'))) != want:
                say(name, 'want %s' % want)
        try:                                          # run() finds the folder's survey, and starts again when the game reads R
            for kw, want, again in (({'roff': 1}, 'PASS', False), ({'roff': 1, 'reads_r': True}, 'FAULT', True)):
                machines = lambda *a: _pair(**kw)
                res = run(z80, os.path.join(d, 'out', 'g.nex'), 0x8000, frames=6)
                if res['verdict'] != want or ('R compared as always' in '\n'.join(lines(res))) != again:
                    say('run() with %s' % kw, '%s, want %s; %s' % (res['verdict'], want, lines(res)[-3:]))
        finally:
            machines = kept
    return bad


def _selfcheck_own():
    """The declared bytes, both ways: the composer's cell buffer passes with its line and fails without it; a reader or writer the
    line does not name, a named reader that lets the value out, another difference, code and the stack fail; the limits hold."""
    bad = []
    say = lambda what, got: bad.append('divergence selfcheck, declared bytes: %s: %s' % (what, got))
    good = '0x9320-0x9327: written by 0x8300-0x8327; read by 0x8300-0x8327: the cell composer, figure graphics blanked'
    also = good.replace('read by', 'read by 0x8000-0x8040,')
    cases = [('the composer, its buffer declared', good, {'compose': 'cell'}, 'PASS', ''),
             ('the composer, no line', None, {'compose': 'cell'}, 'FAULT', 'the build changed'),
             ('game logic reads the buffer, not named (value not even used)', good, {'compose': 'read'}, 'FAULT', 'does not name it'),
             ('the same reader named, value not used', also, {'compose': 'read'}, 'PASS', ''),
             ('a reader wrongly named lets the value out', also, {'compose': 'use'}, 'FAULT', ''),
             ('the same, seen only by the declared bytes\' own reads', also, {'compose': 'ldir'}, 'FAULT', 'goes further than the notes line'),
             ('a block move of the buffer into game data', good, {'compose': 'move'}, 'FAULT', ''),
             ('the writer not named', good.replace('written by 0x8300-0x8327', 'written by 0x8200-0x8210'), {'compose': 'cell'}, 'FAULT',
              'writes 0x9320 and'),
             ('another byte differs as well', good, {'compose': 'cell', 'stray': True}, 'FAULT', '0x9310'),
             ('a register lost as well', good, {'compose': 'cell', 'clobber': True}, 'FAULT', 'registers C'),
             ('code that runs', good.replace('0x9320-0x9327', '0x8200-0x8203'), {'compose': 'cell'}, 'FAULT', 'runs from them'),
             ('the stack', good.replace('0x9320-0x9327', '0xFEFC-0xFEFF'), {'compose': 'cell'}, 'FAULT', 'stack')]
    for name, line, kw, want, words in cases:
        ranges, wrong = declared('%s %s' % (OWN_KEY, line) if line else 'no line')
        om, cm, rm = _pair(**kw)
        res = check(om, cm, 0x8000, 12, ranges, spare=rm)
        why = [d['why'] + str(d.get('evidence') or '') for d in res['divergences'] if d['cls'] != TIMING]
        if wrong or res['verdict'] != want or res['passes'] < 8 or words and not any(words in x for x in why):
            say(name, '%s, want %s with %r (%s)' % (res['verdict'], want, words, wrong or why[:2]))
        if line and want == 'PASS':
            said = '\n'.join(lines(res))
            if "BUILD'S OWN BYTES, not compared: 0x9320-0x9327: written by" not in said or 'figure graphics blanked' not in said \
                    or not res['declared'][0].seen['read']:
                say(name + ': not said in the report', said)
    ok = '- Notes\n%s %s\n' % (OWN_KEY, good)
    if [str(r) for r in declared(ok)[0]] != [good] or declared(ok)[1] or declared('# no line\n') != ([], []):
        say('a right line refused', declared(ok))
    big = good.replace('0x9320-0x9327', '0x9320-0x935F')         # 64 bytes: the cap; one more is too many, over two lines as well
    for name, text, words in (
            ('65 bytes', big.replace('0x935F', '0x9360'), '65 bytes declared, at most 64'),
            ('two lines over the cap', big + '\n%s %s' % (OWN_KEY, good.replace('0x9320-0x9327', '0x9400-0x9400')), '65 bytes declared'),
            ('declared twice', good + '\n%s %s' % (OWN_KEY, good), 'declared twice'),
            ('the screen', good.replace('0x9320-0x9327', '0x5800-0x5807'), 'the screen'),
            ('system variables', good.replace('0x9320-0x9327', '0x5C08-0x5C0F'), 'system variables'),
            ('the whole program named as the reader', good.replace('read by 0x8300-0x8327', 'read by 0x6000-0xFFFF'), 'is no routine'),
            ('no reason', good[:good.rindex(':')] + ': ok', 'say why'),
            ('no reader', '0x9320-0x9327: written by 0x8300-0x8327: the cell composer', 'is the form')):
        got = declared('%s %s' % (OWN_KEY, text))[1]
        if not any(words in x for x in got):
            say(name + ' accepted', got)
    if declared('%s %s' % (OWN_KEY, big))[1]:
        say('64 bytes refused', declared('%s %s' % (OWN_KEY, big))[1])
    try:                                                  # a bare range: the command line only
        own_range('0x9320-0x9327')
        say('a notes line with no routines', 'accepted')
    except ValueError:
        pass
    om, cm, rm = _pair(compose='cell')
    for kind, a, sp, want in (('write', 0x9322, 0x9324, 1), ('read', 0x9324, 0x9324, 1), ('write', 0x9324, 0x9324, 0), ('read', 0x9322, 0x9324, 0)):
        r = own_range('0x9320-0x9327', bare=True)         # a push or a pop there, by the stack pointer before the instruction
        w = Watch(rm, [r], 'test')
        w.pc, w.sp = 0x8000, sp
        w.access(kind, a, r)
        if len(w.faults) != want:
            say('stack %s at 0x%04X, SP 0x%04X' % (kind, a, sp), w.faults)
    res = check(om, cm, 0x8000, 12, [own_range('0x9320-0x9327', bare=True)], spare=rm)
    if res['verdict'] != 'PASS' or 'no proof for B2' not in '\n'.join(lines(res)) or 'written' not in '\n'.join(lines(res)):
        say('--own A-B', lines(res))
    return bad


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('z80', nargs='?')
    ap.add_argument('nex', nargs='?')
    ap.add_argument('--at', type=pacerun.addr, help='the pass address (as pacerun: code the game runs once a game update)')
    ap.add_argument('--frames', type=int, default=pacerun.FRAMES, help='frames of the original from its first pass (default %d)' % pacerun.FRAMES)
    ap.add_argument('--keys', help='keys held after the start keys, comma separated (default %s)' % pacerun.KEYS)
    ap.add_argument('--start', default='', help="keys that start the game (as pacerun)")
    ap.add_argument('--own', action='append', default=[], help='bytes the build owns at run time (repeatable): 0xA-0xB, or "0xA-0xB: written by 0xC-0xD; read by 0xE-0xF: why"')
    ap.add_argument('--screen', action='store_true', help='compare the screen and the attributes too (the notes\' `%s` line)' % SCREEN_KEY)
    ap.add_argument('--survey', help='the survey.json that may say the game never reads R (default: ../survey of the build\'s folder)')
    ap.add_argument('--verified', type=int, help='frames the verify covers (prints the verify horizon with --rzx)')
    ap.add_argument('--rzx', help='the recording (its frame count, for the verify horizon)')
    ap.add_argument('--json', help='write the whole report (every divergence) to this file')
    ap.add_argument('--selfcheck', action='store_true')
    a = ap.parse_args(argv)
    if a.selfcheck:
        b = selfcheck()
        for x in b:
            print(x)
        print('divergence selfcheck: %s' % ('FAIL' if b else 'PASS'))
        return 1 if b else 0
    if not (a.z80 and a.nex and a.at is not None):
        ap.error('ORIGINAL.z80, BUILD.nex and --at are needed')
    try:
        ranges = [own_range(t, bare=True) for t in a.own]
    except ValueError as e:
        ap.error('--own: %s' % e)
    if own_problems(ranges):
        ap.error('--own: ' + '; '.join(own_problems(ranges)))
    try:
        res = run(a.z80, a.nex, a.at, a.start, a.keys.split(',') if a.keys else None, a.frames, ranges,
                  progress=lambda s: print(s, flush=True), screen=a.screen, survey=a.survey)
    except pacerun.Refused as e:
        print('Divergence: not run: %s' % e)
        return 0
    if res['verdict'] == 'UNMEASURED':
        print('\n'.join(lines(res)))
        return 0 if res.get('dma') else 3
    hz = None
    if a.rzx and a.verified is not None:
        from .simrun import rzx_frames
        hz = horizon_line(a.verified, rzx_frames(a.rzx)[0])
    print('\n'.join(lines(res, hz)))
    if a.json:
        with open(a.json, 'w', encoding='utf-8') as f:
            json.dump(res, f, default=str, indent=0)
    return {'PASS': 0, 'FAULT': 1, 'PARK': 2}[res['verdict']]


if __name__ == '__main__':
    sys.exit(main())
