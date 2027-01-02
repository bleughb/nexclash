"""The shared hook library for NEW engines - the Python half (refactor plan 26, option 1; Dean's rule 2026-11-04).

asm/lib/hlib_*.asm hold the hook code a new engine INCLUDEs (`INCLUDE "lib/hlib_speed.asm"` from
asm/<engine>_hooks.asm; list them in the record's `shared_data`: FILES). This module holds the tools the
engine's own verifier calls - verifiers stay per engine (CLAUDE.md), these are parts they use:

  NextModel(sim, speed)   NextRegs, sprite ports and the video line for a hook simulator: NR 7 read as the
                          core composes it, time at the current clock, pattern RAM + sprite attributes, the
                          display checks ('upload into a shown pattern!', burst_ok)
  every_site(sites, run)  the every-site matrix: each hook at all four incoming clocks (exit speed = the
                          incoming one, nothing else depends on it)
  CMP_R, r_span, r_delta, r_check     preserving R (card patch.preserve-r)
  lines16, pace_check     the pace limiter's target and its check (card patch.pace-limiter)
  pcache_key              a content-cache key (card optimise.pattern-cache)
  vread_changes, vread_build, vread_lookup, vread_verify, vread_cost
                          the virtual read: the range table of original bytes from the engine's own patch (alt-ROM
                          bytes too), its Python model, and the check that every patched byte reads back as the
                          original through the hook (card patch.virtual-read)
  iff_audit()             every LD A,I / LD A,R in asm/ that decides on P/V: read twice, or '; IFF once: <reason>' (card patch.iff-safe-read)
  speed_audit()           every NEXTREG 7 in asm/: only 28 MHz in or the caller's speed back (card patch.restore-speed)
  hide_cases(...)         unit cases for hide-type hooks (room set-up, clear screen, window): all sprites shown
                          first, from captured states, at each CPU speed - not left to a recording reaching them
  call(sim, addr, regs)   run one hook / original to its RET

Existing engines keep their own copies (frozen games: their outputs never change); a rework that opts in
takes the library with its own proof and version bump.

`python -m nexclash.hooklib` = selfcheck(): the library's unit tests on the simulator (asm/lib/hlib_selftest.asm
assembled with the pinned sjasmplus) and its negative controls - a forced 3.5 MHz exit, a wrong R on exit, a
limiter that never waits, a missing cache invalidation, one pattern buffer, attributes split by uploads. Each
must be caught. selftest.py --tools runs it.
"""
import collections
import glob
import hashlib
import os
import random
import re
import subprocess
import sys
import tempfile

from nexclash import z80n

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIB = os.path.join(ROOT, 'asm', 'lib')
FILES = ['asm/lib/hlib_speed.asm', 'asm/lib/hlib_r.asm', 'asm/lib/hlib_pace.asm', 'asm/lib/hlib_pcache.asm',
         'asm/lib/hlib_commit.asm', 'asm/lib/hlib_dma.asm', 'asm/lib/hlib_iff.asm', 'asm/lib/hlib_vread.asm',
         'asm/lib/hlib_draw.asm', 'asm/lib/hlib_late.asm']
HARNESS = os.path.join(LIB, 'hlib_selftest.asm')

A, F, B, C, D, E, H, L, SP, I, R, PC, T, IFF = 0, 1, 2, 3, 4, 5, 6, 7, 12, 14, 15, 24, 25, 26
CMP_R = list(range(0, 24)) + [26, 27]           # every register, R included (index 15), not T / MEMPTR
CMP = [i for i in CMP_R if i != R]              # the usual compare (ENGINE_CONTRACT CMP)
CLOCKS = (0, 1, 2, 3)                           # NR 7: 3.5, 7, 14, 28 MHz
STOP = 0xFFF0                                   # call(): the return address pushed for the RET


# ------------------------------------------------------------------------------------------- R

def r_span(r0, r1):
    """M1 cycles between two R readings, mod 128 (R's bit 7 never counts)."""
    return (r1 - r0) % 128


def r_delta(o, e, n):
    """The constant for hlib_r_set: O = the original's M1s site -> return point, E = the hook's M1s through
    HLIB_R_IN (the macro: 3), N = after HLIB_R_OUT's LD R,A up to the return point (the macro: 1)."""
    return (o - e - n) % 128


def r_check(r_orig, r_patch):
    """None when R matches; else what to add to the hook's delta (mod 128). Bit 7 must match too."""
    if r_orig == r_patch:
        return None
    if (r_orig ^ r_patch) & 0x80:
        return 'bit 7'
    return r_span(r_patch, r_orig)


# --------------------------------------------------------------------------------------- pace

def lines16(t, t_line=224):
    """T-states at 3.5 MHz -> 1/16 video lines (hlib_pace_wait's target): 224 T a line (48K), 228 (128K / +3)."""
    return (t * 16 + t_line // 2) // t_line


def pace_check(t_orig, t_hook, t_line=224, tol=2.0):
    """t_* in 3.5 MHz T of real time (NextModel.now()). -> None, or a failure key ending in '!'."""
    d = (t_hook - t_orig) / t_line
    if d < -tol:
        return 'hook faster than the original (limiter not waiting)!'
    if d > tol:
        return 'hook slower than the original!'
    return None


# ------------------------------------------------------------------------------------- cache

def pcache_key(page, row):
    """An immutable image's content-cache key: (source page 1-255, 256-byte row). Never 0 (0 = mutable)."""
    if not 0 < page < 256 or not 0 <= row < 256:
        raise ValueError('pcache_key: page 1-255, row 0-255')
    return page | row << 8


# ---------------------------------------------------------------------------- virtual read

VREAD_ENTRY = 6                 # hlib_vread table entry: -start, length, source - start (2 bytes each)


def vread_cost(n):
    """hlib_vread with an n-entry table -> (T, M1): the same for every address (no CALL, no wait states)."""
    return (279, 29) if n == 0 else (273 + 242 * n, 30 + 29 * n)


def vread_changes(sites=(), rom=None, image=None, base=0, extra=None):
    """{address: original byte} for every byte a build changes, from the engine's own patch:
    sites = Patch.sites [(addr, original bytes, new bytes)] (only bytes that differ count); rom + image = the
    original ROM bytes and the build's alt-ROM image over the same addresses from base (hooks in the alt ROM:
    every byte that differs, 0x0000-0x3FFF); extra = {addr: original} for the build's other bytes in the
    game's memory (stub, tail, hook code or data the reader can reach)."""
    out = {}
    for addr, old, new in sites:
        if len(old) != len(new):
            raise ValueError('vread_changes: site %04X original and new differ in length' % addr)
        for i, (o, n) in enumerate(zip(old, new)):
            if o != n:
                out[(addr + i) & 0xFFFF] = o
    if (rom is None) != (image is None):
        raise ValueError('vread_changes: rom and image go together')
    if rom is not None:
        if len(rom) != len(image) or base + len(rom) > 0x10000:
            raise ValueError('vread_changes: rom and image must be the same length, inside 64K')
        out.update({base + i: o for i, (o, n) in enumerate(zip(rom, image)) if o != n})
    for a, o in (extra or {}).items():
        out[a & 0xFFFF] = o & 255
    return out


def vread_ranges(changes, merge=0, known=None):
    """{addr: original} -> [(start, original bytes)], runs of consecutive addresses. Two runs at most `merge`
    bytes apart become one only if every byte between is in `known` ({addr: byte} the game never writes, such
    as the original ROM): a merged RAM gap would hand back a stale byte after the game writes it."""
    runs = []
    for a in sorted(changes):
        if runs:
            s, b = runs[-1]
            end = s + len(b)
            gap = range(end, a)
            if a == end or (known is not None and len(gap) <= merge and all(g in known for g in gap)):
                b.extend(known[g] for g in gap)
                b.append(changes[a])
                continue
        runs.append((a, bytearray([changes[a]])))
    return [(s, bytes(b)) for s, b in runs]


def _vread_check(ranges):
    last = None
    for s, n, src in sorted(ranges):
        if not 0 < n < 0x10000 or s + n > 0x10000:
            raise ValueError('vread: range %04X+%d: length 1-0xFFFF, inside 64K' % (s, n))
        if src == s:
            raise ValueError('vread: range %04X is its own source' % s)
        if last is not None and s < last:
            raise ValueError('vread: ranges overlap at %04X' % s)
        last = s + n
    if len(ranges) > 255:
        raise ValueError('vread: %d ranges > 255' % len(ranges))


def vread_build(changes, at, live=(), store=None, merge=0, known=None):
    """The table hlib_vread reads (HLIB_VREAD_TAB = at) and the original bytes it points into (at `store`, default
    right after the table). changes = vread_changes(...); live = [(start, length, source)] ranges whose source is
    memory the engine keeps current itself (a hidden attribute copy the painter writes instead of the screen).
    Both must lie where the reader cannot read them (a page mapped in only during the hook): the original bytes
    cannot cover themselves. -> (table, originals, ranges [(start, length, source)]); raises on overlaps."""
    runs = vread_ranges(changes, merge, known)
    n = len(runs) + len(live)
    p = at + 1 + VREAD_ENTRY * n if store is None else store
    blob, ranges = bytearray(), []
    for s, b in runs:
        ranges.append((s, len(b), p + len(blob)))
        blob += b
    ranges = sorted(ranges + [tuple(x) for x in live])
    _vread_check(ranges)
    table = bytearray([len(ranges)])
    for s, ln, src in ranges:
        for v in (-s & 0xFFFF, ln, (src - s) & 0xFFFF):
            table += bytes((v & 255, v >> 8))
    return bytes(table), bytes(blob), ranges


def vread_lookup(table, addr, peek):
    """The Python model of hlib_vread: table = vread_build's, peek(addr) = the byte at addr (the original bytes
    and live ranges in place) -> the byte the hook reads."""
    data = table
    d = 0
    for k in range(data[0]):
        e = data[1 + VREAD_ENTRY * k:1 + VREAD_ENTRY * (k + 1)]
        if ((addr + (e[0] | e[1] << 8)) & 0xFFFF) < (e[2] | e[3] << 8):
            d |= e[4] | e[5] << 8
    return peek((addr + d) & 0xFFFF)


def vread_verify(read, changes, peek, expect=None, ranges=(), probes=()):
    """Every patched byte reads back as the original through the hook. read(addr) -> the byte the engine's hook
    returns (run on its simulator with the built memory); changes = vread_changes(...) of that build; peek(addr)
    = the built memory's live byte; expect = {addr: byte} for live ranges (the hidden copy's values); ranges =
    the table's ranges: the byte either side of each must read live; probes = more addresses that must read
    live. -> Counter; failures end in '!'."""
    c, expect = collections.Counter(), dict(expect or {})
    for a in sorted(changes):
        c['patched bytes'] += 1
        if read(a) != changes[a]:
            c["patched byte reads the build's byte!"] += 1
    for a in sorted(expect):
        c['live-range bytes'] += 1
        if read(a) != expect[a]:
            c['live-range byte is not the kept copy!'] += 1
    inside = set(changes) | set(expect)
    edge = {a & 0xFFFF for s, n, _ in ranges for a in (s - 1, s + n) if 0 <= a < 0x10000}
    for a in sorted((edge | set(probes)) - inside):
        c['live bytes'] += 1
        if read(a) != peek(a):
            c['byte outside the ranges is not the live byte!'] += 1
    return c


# ------------------------------------------------------------------------------------- model

class NextModel(object):
    """The Next as a hook sees it, for a SkoolKit Simulator: z80n installed with this NextReg model, the
    port tracer set. Time runs at the current NR 7 clock (fast = 28 MHz's real factor: 8 on core 3.03, the target;
    about 6.5 with core 3.02's read wait states, LEARNINGS 2.1f); the video line follows it (t_line T a line at 3.5 MHz, lines a
    frame). Not modelled: contention, interrupts, the bus-idle latch of a speed change. rom: (lo, hi), hi left out, the hooks' area while
    it is ROM (a patch with altrom: 0x2000, 0x4000): a simulator that keeps writes there passes a hook whose variable the machine never
    changes; call() counts one that did ('...lost on the machine!'). An engine's own model derives from this class and has fields of its own: a new
    field set here takes a name none of them stores (selfcheck: shared_names())."""

    def __init__(self, sim, speed=0, t_line=224, lines=312, fast=8.0, line=0, rom=None):
        self._romarea, self._romarea_was = rom, bytes(sim.memory[a] for a in range(*rom)) if rom else b''
        self.sim, self.R = sim, sim.registers
        self.t_line, self.lines, self.fast = t_line, lines, fast
        self.nr = {7: speed & 3}
        self.sel = 0
        self.real = float(line * t_line)
        self.t_last = self.R[T]
        self.frozen = None                      # a line number: an emulator with no line counter
        self.pattern = bytearray(16384)
        self.pidx = 0
        self.attrs = [[0] * 5 for _ in range(128)]
        self.aidx = self.abyte = 0
        self.events = []                        # ('p', slot) a run of pattern bytes, ('a', sprite), ('s', speed)
        self.c = collections.Counter()
        self._shown = None
        from .dma import DMA
        self.dma = DMA(lambda a: sim.memory[a], lambda a, v: sim.memory.__setitem__(a, v),
                       lambda p, v: self.write_port(self.R, p, v))
        z80n.install(sim, self.nextreg)
        sim.set_tracer(self)

    # time
    def _mult(self):
        s = self.nr[7] & 3
        return self.fast if s == 3 else (1.0, 2.0, 4.0)[s]

    def now(self):
        """Real time so far, in 3.5 MHz T."""
        return self.real + (self.R[T] - self.t_last) / self._mult()

    def line(self):
        if self.frozen is not None:
            return self.frozen
        return int(self.now() // self.t_line) % self.lines

    def set_speed(self, s):
        self.real, self.t_last = self.now(), self.R[T]
        self.nr[7] = s & 3

    # NextRegs and ports
    def nextreg(self, reg, v):
        if reg == 7:
            self.set_speed(v)
            self.events.append(('s', v & 3))
        elif reg == 0x34:
            self.aidx = v & 127
        elif 0x35 <= reg <= 0x39:
            self._attr(self.aidx, reg - 0x35, v)
        self.nr[reg] = v

    def read_port(self, regs, port):
        if port == 0x253B:
            if self.sel == 7:
                s = self.nr[7] & 3
                return s << 4 | s               # actual speed in bits 5:4, programmed in 1:0 (zxnext.vhd 5902)
            if self.sel == 0x1E:
                return self.line() >> 8 & 1
            if self.sel == 0x1F:
                return self.line() & 255
            return self.nr.get(self.sel, 0)
        if port == 0x243B:
            return self.sel                     # the selection reads back (a wrapper that saves it must get it)
        return 0xFF

    def write_port(self, regs, port, value, *x):
        if port == 0x243B:
            self.sel = value
        elif port == 0x253B:
            self.nextreg(self.sel, value)
        elif port == 0x303B:
            self.pidx = (value & 63) << 8 | (128 if value & 128 else 0)
            self.aidx, self.abyte = value & 127, 0
        elif port & 255 == 0x6B:
            self.dma.feed(value)
        elif port & 255 == 0x5B:
            slot = self.pidx >> 8
            if self.pidx >> 7 in self.shown_halves():
                self.c['upload into a shown pattern!'] += 1
            if not self.events or self.events[-1] != ('p', slot):
                self.events.append(('p', slot))
            self.pattern[self.pidx] = value
            self.pidx = (self.pidx + 1) & 0x3FFF
            self.c['pattern bytes'] += 1
        elif port & 255 == 0x57:
            n = self.aidx
            self._attr(n, self.abyte, value)
            self.abyte += 1
            if self.abyte == 4 and not self.attrs[n][3] & 0x40:
                self.attrs[n][4] = 0
                self.abyte = 5
            if self.abyte == 5:
                self.aidx, self.abyte = (n + 1) & 127, 0

    def _attr(self, n, k, v):
        self.attrs[n][k] = v
        self._shown = None
        self.events.append(('a', n))

    # display
    def shown(self):
        """256-byte pattern slots a visible sprite uses (attribute 3 bit 7; pattern N5-N0)."""
        if self._shown is None:
            self._shown = {a[3] & 63 for a in self.attrs if a[3] & 0x80}
        return self._shown

    def shown_halves(self):
        """128-byte pattern halves a visible sprite uses (slot * 2 + half). A 4-bit anchor (attribute 4 bit 7) shows only half N6
        (bit 6) of its slot; an 8-bit or relative sprite counts the whole slot. (Seen: an upload into the free half of a shown 4-bit
        slot counted as an upload into a shown pattern.)"""
        out = set()
        for a in self.attrs:
            if a[3] & 0x80:
                s = (a[3] & 63) * 2
                if a[3] & 0x40 and a[4] & 0x80:
                    out.add(s + (a[4] >> 6 & 1))
                else:
                    out.update((s, s + 1))
        return out

    def visible(self):
        return [(n, a[0], a[1], a[3] & 63) for n, a in enumerate(self.attrs) if a[3] & 0x80]

    def slot(self, s):
        return bytes(self.pattern[s * 256:s * 256 + 256])

    def burst_ok(self, start=0):
        """True when every attribute write since events[start] is in one run, no pattern upload between."""
        ev = [e[0] for e in self.events[start:] if e[0] != 's']
        if 'a' not in ev:
            return True
        i, j = ev.index('a'), len(ev) - ev[::-1].index('a')
        return all(e == 'a' for e in ev[i:j])


# --------------------------------------------------------------------------------------- run

def call(sim, addr, regs=None, limit=5000000):
    """Run from addr to its RET (STOP pushed as the return address). -> instructions run; raises after limit."""
    Rg, m, ops = sim.registers, sim.memory, sim.opcodes
    for k, v in (regs or {}).items():
        Rg[k] = v
    sp = (Rg[SP] - 2) & 0xFFFF
    m[sp], m[sp + 1] = STOP & 255, STOP >> 8
    Rg[SP], Rg[PC] = sp, addr
    n = 0
    while Rg[PC] != STOP:
        ops[m[Rg[PC]]]()
        n += 1
        if n > limit:
            raise RuntimeError('call %04X: no RET after %d instructions (PC %04X)' % (addr, limit, Rg[PC]))
    nm = sim.tracer
    if getattr(nm, '_romarea', None):
        for a, was in zip(range(*nm._romarea), nm._romarea_was):
            if m[a] != was:
                nm.c['write into ROM at 0x%04X, lost on the machine!' % a] += 1
                m[a] = was                                       # as on the machine
    return n


R_HARNESS = os.path.join(LIB, 'hlib_r_selftest.asm')
R_BROKEN = (                    # (what, a byte sequence of hlib_r_isr, its replacement): each must fail
    ('the count one off', b'\xd6\x09', b'\xd6\x08'), ('an LD R,A not sent back', b'\xfe\x4f', b'\xfe\x4e'),
    ('an LD A,R\'s store not sent back', b'\xfe\x5f', b'\xfe\x5e'), ('hlib_r_set not sent back', 'hlib_r_set.l', 0),
    ('hlib_r_add not sent back', 'hlib_r_add.l', 0), ('the count not put into HLIB_V_R', b'\x21\x00\x90\xcd', b'\x21\x00\x90\x21'))


LATE_HARNESS = os.path.join(LIB, 'hlib_late_selftest.asm')


def _t_late(code, syms, im=2, hz=50):
    """The hook of LATE_HARNESS (interrupts off for B turns of a loop) started at lines all round the frame, at 3.5 and 28 MHz, with a
    32 T /INT pulse at line 248 (224 of 264 at 60 Hz): a pulse that began while they were off is taken once, at the exit; none is taken twice; every
    register and the stack reach the caller as without it."""
    c, at, lines = collections.Counter(), 224 if hz == 60 else 248, 264 if hz == 60 else 312
    isr = [0xF5, 0x3A, 0x00, 0x91, 0x3C, 0x32, 0x00, 0x91, 0xF1, 0xFB, 0xC9]                  # count at 0x9100, EI, RET
    for speed in (0, 3):
        for turns in (1, 6, 14) if not speed else (2, 40, 110 if hz == 60 else 120):       # shorter than a frame
            for line in list(range(at - 48, lines, 3)) + [0, 40, 120, at - 1]:
                m = [0] * 65536
                m[0x8000:0x8000 + len(code)] = code
                m[0x7000:0x7000 + len(isr)] = isr
                m[0x38:0x3B] = [0xC3, 0x00, 0x70]
                m[0x60FF], m[0x6100] = 0x00, 0x70
                from skoolkit.simulator import Simulator
                sim = Simulator(m, {'SP': 0xFF00})
                nm = NextModel(sim, speed, line=line, lines=lines)
                nm.nr[5] = 4 if hz == 60 else 0
                rg, mem, ops = sim.registers, sim.memory, sim.opcodes
                before = [0x5A, 0x41, turns, 2, 3, 4, 5, 6]
                rg[:8] = before
                rg[I], rg[IFF] = 0x60, 1
                rg[SP] = 0xFEFE
                mem[0xFEFE], mem[0xFEFF] = STOP & 255, STOP >> 8
                rg[PC] = syms['hook']
                frame, pulse = nm.t_line * nm.lines, nm.t_line * at
                off, on, done = None, None, set()
                while rg[PC] != STOP:
                    if rg[PC] == syms['hlib_late_due']:
                        on = nm.now()
                    ops[mem[rg[PC]]]()
                    now = nm.now()
                    if off is None and not rg[IFF]:
                        off = now
                    n, rel = int(now // frame), now % frame - pulse
                    if 0 <= rel < 32 and rg[IFF] and n not in done:
                        done.add(n)
                        sp = rg[SP] = rg[SP] - 2
                        mem[sp], mem[sp + 1] = rg[PC] & 255, rg[PC] >> 8
                        rg[PC], rg[IFF] = 0x7000, 0
                held = any(off < k * frame + pulse <= on for k in range(3))
                c['cases'] += 1
                c['held'] += held
                if held and mem[0x9100] != 1:
                    c['a held interrupt not taken once (IM %d)!' % im] += 1
                if not held and mem[0x9100] > 1 or mem[0x9100] > 1 and speed == 3:
                    c['taken twice (IM %d)!' % im] += 1
                if list(rg[:8]) != before or rg[SP] != 0xFF00 or not rg[IFF]:
                    c['registers, stack or IFF changed (IM %d)!' % im] += 1
    return c


def _t_r_isr(code, syms, wrapped=True, quick=False):
    """The hook of R_HARNESS with an interrupt at every instruction, routines of several lengths, R with bit 7 on and off: R and every
    register as with the same routine's count added to the run without it."""
    from .sk import rw_simulator
    c, hook, over = collections.Counter(), syms['hook'], 0x1000

    def run(at, r0, body, af):
        m = [0] * 65536
        m[0x8000:0x8000 + len(code)] = code
        m[0x7000:0x7000 + body + 5] = [0xF5] + [0] * body + [0xF1, 0xFB, 0xC9, 0]        # PUSH AF, NOPs, POP AF, EI, RET
        m[0xFF00], m[0xFF01] = over & 255, over >> 8
        sim = rw_simulator()(m, {'SP': 0xFF00, 'PC': hook, 'R': r0, 'A': af >> 8, 'F': af & 255, 'B': 1, 'C': 2, 'D': 3, 'E': 4, 'H': 5, 'L': 6})
        rg, mem, n = sim.registers, sim.memory, 0
        rg[IFF] = 1
        while rg[PC] != over:
            if n == at:                                 # the interrupt is accepted before this instruction
                sp = rg[SP] = rg[SP] - 2
                mem[sp], mem[sp + 1] = rg[PC] & 255, rg[PC] >> 8
                rg[PC], rg[IFF], rg[R] = syms['hlib_r_isr'] if wrapped else 0x7000, 0, rg[R] & 0x80 | rg[R] + 1 & 0x7F
                while rg[SP] != sp + 2:
                    sim.opcodes[mem[rg[PC]]]()
            sim.opcodes[mem[rg[PC]]]()
            n += 1
        return rg[R], [rg[i] for i in CMP if i != PC], n
    for r0 in (0x20, 0xF3) if quick else (0, 0x20, 0x7F, 0x80, 0xF3):
        for body in (3, 125) if quick else (0, 3, 40, 125, 300):
            r1, regs, n = run(-1, r0, body, 0x55D7)
            for k in range(n):
                r2, got, _n = run(k, r0, body, 0x55D7)
                c['cases'] += 1
                if (r2 - r1 - body - 5) & 0x7F or (r2 ^ r1) & 0x80:
                    c['R without the interrupt\'s fetches!'] += 1
                if got != regs:
                    c['a register changed!'] += 1
    return c


def _t_r_broken(code, syms):
    """-> the broken forms of hlib_r_isr that _t_r_isr passes (none may)."""
    missed = []
    for what, old, new in R_BROKEN:
        b = bytearray(code)
        if isinstance(old, str):
            old, new = b'\x01' + syms[old].to_bytes(2, 'little'), b'\x01\0\0'
        at = bytes(b).index(old, syms['hlib_r_isr'] - 0x8000)
        b[at:at + len(new)] = new
        if not any(k.endswith('!') for k in _t_r_isr(bytes(b), syms, quick=True)):
            missed.append(what)
    return missed


# --------------------------------------------------------------------------------- long pace

LONG_HARNESS = os.path.join(LIB, 'hlib_long_selftest.asm')
LONG_BROKEN = (                 # (what, the label that returns at once, TICK build): each must fail
    ('the long wait never waits', 'hlib_long_wait', False), ('no frame counted by the interrupt', 'hlib_long_irq', False),
    ('the handler\'s time counted', 'hlib_long_irq_end', False), ('a tick that counts nothing', 'hlib_long_tick', True))


def long_target(t, t_line=224, lines=312):
    """T-states at 3.5 MHz -> hlib_long_wait's target (DE = frames, HL = lines)."""
    n = int(t + t_line // 2) // t_line
    return n // lines, n % lines


def _run_frames(sim, nm, entry, isr=None, line=248, limit=30000000):
    """call() with an interrupt at `line` of every frame it is enabled in (isr None: interrupts off) -> (real time,
    interrupts taken, instructions)."""
    rg, mem, ops = sim.registers, sim.memory, sim.opcodes
    sp = (rg[SP] - 2) & 0xFFFF
    mem[sp], mem[sp + 1] = STOP & 255, STOP >> 8
    rg[SP], rg[PC], rg[IFF] = sp, entry, int(isr is not None)
    t0, last, taken, n = nm.now(), -1, 0, 0
    frame_t = nm.t_line * nm.lines
    while rg[PC] != STOP:
        ops[mem[rg[PC]]]()
        n += 1
        if n > limit:
            return None, taken, n
        if isr is None:
            continue
        if rg[IFF]:
            now = nm.now()
            frame = int(now // frame_t)
            if frame != last and nm.line() == line:
                last, taken = frame, taken + 1
                s = rg[SP] = (rg[SP] - 2) & 0xFFFF
                mem[s], mem[s + 1] = rg[PC] & 255, rg[PC] >> 8
                rg[PC], rg[IFF] = isr, 0
    return nm.now() - t0, taken, n


def _long_routine(code, syms):
    """The original's routine at 3.5 MHz, no interrupt -> T."""
    sim, nm = _machine(code, 0)
    return _run_frames(sim, nm, syms['o_long'], limit=3000000)[0]


def _t_long(tick, routine=None, patch=None, speeds=(0, 1)):
    """A routine of over 3 seconds, displaced at 28 MHz and held: the hook takes the original's time at the incoming speed
    (plus its interrupt handler's own), with interrupts on (the wrapper counts) or off (TICK: ticks count)."""
    code, syms = assemble(LONG_HARNESS, ('HLIB_LONG_TICK',) if tick else ())
    if patch:
        code = bytearray(code)
        code[syms[patch] - 0x8000] = 0xC9
        code = bytes(code)
    c = collections.Counter()
    t = routine or _long_routine(code, syms)
    c['routine, ms'] = int(t / 3500)
    if t < 3 * 3500000:
        c['routine under 3 seconds!'] += 1
    frames, lines = long_target(t)
    for k in speeds:
        data = {0x9020: bytes((frames & 255, frames >> 8, lines & 255, lines >> 8, k, k))}
        sim, nm = _machine(code, k, data=data)
        got, taken, _ = _run_frames(sim, nm, syms['h_long'], None if tick else syms['isr'])
        c['windows'] += 1
        if got is None:
            c['the wait does not end!'] += 1
            continue
        want = (t + taken * 3330) / (1 << k)         # the routine and the handler's own 3,330 T a frame, as the original
        bad = pace_check(want, got, tol=max(8.0, 0.005 * want / 224))     # the handler in whole lines: up to 1 a frame
        if bad:
            c['%s MHz: %s' % (3.5 * (1 << k), bad)] += 1
        c['worst, lines x100'] = max(c['worst, lines x100'], int(100 * abs(got - want) / 224))
    return c


def _t_long_stuck():
    """No line counter, or (without HLIB_LONG_TICK) interrupts off: the wait gives up."""
    bad = []
    for what, tick, frozen in (('a standing line counter, ticks', True, 100), ('a standing line counter', False, 100),
                               ('interrupts off without ticks', False, None)):
        code, syms = assemble(LONG_HARNESS, ('HLIB_LONG_TICK',) if tick else ())
        sim, nm = _machine(code, 0)
        nm.frozen = frozen
        rg = sim.registers
        rg[D], rg[E], rg[H], rg[L], rg[A] = 0, 200, 0, 0, 0
        if _run_frames(sim, nm, syms['hlib_long_wait'], limit=20000000)[0] is None:
            bad.append('the long wait hangs with %s!' % what)
    return bad


def long_selfcheck():
    """-> [(title, failures)]"""
    out, t = [], None
    for tick in (False, True):
        c = _t_long(tick)
        out.append(('hooklib long pace: a %d ms routine, interrupts %s, %d windows within %d.%02d lines'
                    % (c['routine, ms'], 'off (ticks)' if tick else 'on (the wrapper counts)', c['windows'],
                       c['worst, lines x100'] // 100, c['worst, lines x100'] % 100), [k for k in c if k.endswith('!')]))
    missed = [what for what, label, tick in LONG_BROKEN
              if not any(k.endswith('!') for k in _t_long(tick, patch=label, speeds=(0,)))]
    out.append(('hooklib long pace: %d broken forms caught, and no hang without a counter' % len(LONG_BROKEN),
                ['not caught: ' + m for m in missed] + _t_long_stuck()))
    return out


def _t_rom():
    """A hook at 0x2800 that keeps a variable beside itself, in ROM and in RAM, and one that keeps it at 0x9000."""
    from .sk import rw_simulator
    bad = []
    for at, rom, want in ((0x2810, (0x2000, 0x4000), 1), (0x2810, None, 0), (0x9000, (0x2000, 0x4000), 0)):
        m = [0] * 65536
        m[0x2800:0x2806] = [0x3E, 0x5A, 0x32, at & 255, at >> 8, 0xC9]
        sim = rw_simulator()(m, {'SP': 0xFF00})
        nm = NextModel(sim, rom=rom)
        call(sim, 0x2800)
        got = sum(n for k, n in nm.c.items() if k.startswith('write into ROM'))
        if got != want or sim.memory[at] != (0 if want else 0x5A):
            bad.append('a hook writes 0x%04X, ROM %s: %d noted, want %d; the byte is 0x%02X' % (at, rom, got, want, sim.memory[at]))

    class Own(NextModel):                                      # an engine's model with a ROM image of its own under the plain name
        def __init__(self, sim):
            NextModel.__init__(self, sim)
            self.rom = [bytes(8192), bytes(8192)]
    sim = rw_simulator()([0x3E, 0x5A, 0xC9] + [0] * 65533, {'SP': 0xFF00})
    nm = Own(sim)
    try:
        call(sim, 0)
        if nm.c or nm.rom != [bytes(8192)] * 2:
            bad.append('a model with a field `rom` of its own: %s' % dict(nm.c))
    except Exception as e:                                     # noqa: BLE001 - a selfcheck reports
        bad.append('a model with a field `rom` of its own: %r' % e)
    return bad


# What an engine's model may store under a name NextModel sets: it means the same there (the event's own state, clock and simulator put in).
# Any other name NextModel.__init__ sets belongs to it alone.
SAME_MEANING = frozenset(('R', '_shown', 'abyte', 'aidx', 'attrs', 'frozen', 'nr', 'pattern', 'pidx', 'real', 'sim', 't_last'))


def shared_names(sources=None, own=None):
    """The names NextModel.__init__ sets that a class derived from it, in any module, stores, defines or deletes as its own -> [problems]. A shared field
    `rom` of 2026-12-24 stopped the verify of three finished engines that kept their ROM image under that name; no test runs those.
    sources: {module name: source}, by default nexclash/*.py; own: NextModel's names, by default read from its source."""
    import ast
    if sources is None:
        sources = {}
        for p in glob.glob(os.path.join(os.path.dirname(os.path.abspath(__file__)), '*.py')):
            with open(p, encoding='utf-8') as f:
                sources[os.path.basename(p)[:-3]] = f.read()

    def stored(node):
        out = {}
        for n in ast.walk(node):
            if isinstance(n, ast.Attribute) and isinstance(n.ctx, (ast.Store, ast.Del)) and isinstance(n.value, ast.Name) and n.value.id == 'self':
                out.setdefault(n.attr, n.lineno)
        return out
    if own is None:
        model = next(c for c in ast.parse(sources['hooklib']).body if isinstance(c, ast.ClassDef) and c.name == 'NextModel')
        own = set(stored(next(f for f in model.body if isinstance(f, ast.FunctionDef) and f.name == '__init__')))
    classes, kin = [], {('hooklib', 'NextModel')}               # [(module, class, its bases as (module, name))]
    heads = {mod: re.findall(r'^\s*class (\w+)\(([^)]*)\)', text, re.M) for mod, text in sources.items()}
    near = {mod for mod, text in sources.items() if 'NextModel' in text}        # the rest is parsed only when a class of it derives from a name one of these defines
    before = None
    while near != before:
        before, names_ = set(near), {c for mod in near for c, _ in heads[mod]}
        near |= {mod for mod, hs in heads.items() if any(b.split('.')[-1].strip() in names_ for _, bs in hs for b in bs.split(','))}
    for mod, text in sorted((m, sources[m]) for m in near):
        tree, names = ast.parse(text), {}                       # names: what an import calls a module or a class
        for n in ast.walk(tree):
            if isinstance(n, ast.ImportFrom):
                for a in n.names:
                    names[a.asname or a.name] = ((n.module or '').split('.')[-1], a.name)
            elif isinstance(n, ast.Import):
                for a in n.names:
                    names[a.asname or a.name.split('.')[-1]] = ('', a.name.split('.')[-1])
        for c in ast.walk(tree):
            if isinstance(c, ast.ClassDef):
                bases = []
                for b in c.bases:
                    if isinstance(b, ast.Attribute) and isinstance(b.value, ast.Name):
                        bases.append((names.get(b.value.id, ('', b.value.id))[1], b.attr))
                    elif isinstance(b, ast.Name):
                        bases.append((names[b.id][0], names[b.id][1]) if b.id in names and names[b.id][0] else (mod, b.id))
                classes.append((mod, c, bases))
    grown = True
    while grown:                                                # a model derived from another engine's model
        new = {(mod, c.name) for mod, c, bases in classes if kin & set(bases)} - kin
        kin |= new
        grown = bool(new)
    bad = []
    for mod, c, bases in classes:
        if not kin & set(bases):
            continue
        has = stored(c)
        for x in c.body:
            for name in [x.name] if isinstance(x, (ast.FunctionDef, ast.ClassDef)) else [t.id for t in getattr(x, 'targets', [getattr(x, 'target', None)]) if isinstance(t, ast.Name)]:
                has.setdefault(name, x.lineno)
        bad += ['%s.py line %d: %s keeps its own `%s`, a name hooklib.NextModel.__init__ sets: rename the newer of the two (or, with the same meaning, '
                'add it to hooklib.SAME_MEANING)' % (mod, has[n], c.name, n) for n in sorted((set(has) & own) - SAME_MEANING)]
    return bad


def _t_names():
    """No engine clashes today; planted: a clash in __init__, in a method, by a class variable and by a method's name, in a model of a model, each
    found; the same names in a class that is no NextModel, and a state put in under its own meaning, are none."""
    bad = shared_names()
    base = 'from . import hooklib\n\n\nclass Model(hooklib.NextModel):\n    '
    init = 'def __init__(self, sim):\n        hooklib.NextModel.__init__(self, sim)\n        self.%s = 1\n'
    for name, src, want in (('__init__', {'g': base + init % 'fast'}, 1), ('a method', {'g': base + 'def nextreg(self, r, v):\n        self.x, self.sel = r, v\n'}, 1),
                            ('a class variable', {'g': base + 'events = 3\n'}, 1), ('a method so named', {'g': base + 'def dma(self):\n        pass\n'}, 1),
                            ('an imported class', {'g': 'from .hooklib import NextModel as N\n\n\nclass M(N):\n    lines = 3\n'}, 1),
                            ('a model of a model', {'g': base + 'pass\n', 'h': 'from . import g as base\n\n\nclass More(base.Model):\n    events = ()\n',
                                                    'i': 'from .h import More\n\n\nclass Most(More):\n    lines = 1\n'}, 2),
                            ('a name of its own', {'g': base + init % 'rom'}, 0), ('the same meaning', {'g': base + init % 'attrs'}, 0),
                            ('no NextModel', {'g': 'class Model(object):\n    fast = 1\n'}, 0)):
        got = shared_names(src, {'fast', 'sel', 'frozen', 'dma', 'lines', 'events', 'attrs'})
        if len(got) != want:
            bad.append('planted, %s: %d found, want %d %s' % (name, len(got), want, got))
    if len(shared_names({'g': base + init % 'rom'}, {'rom', 'rom_was'})) != 1:       # as it was in #812
        bad.append('planted, a shared field `rom`: not found')
    return bad


def hide_cases(states, sites, run, speeds=4, per_site=4):
    """Unit cases for every hook whose job is to hide sprites (a room drawn, a screen cleared, a window opened):
    a recording reaches these rarely with a sprite on show, so their negative controls pass or fail by luck.
    sites: {pc: name}; run(pc, state, speed) -> (failures, still_shown) runs the engine's own event at pc from the
    captured state with every sprite made visible first, entered at that CPU speed (NextReg 7 = speed), and
    returns the event's failures and the sprites left visible. -> Counter: '<name> hook ok' / '<name> hook FAIL!'
    per case, and up to 3 '  example' lines."""
    import collections
    c = collections.Counter()
    for pc, name in sorted(sites.items()):
        for n, st in enumerate(list(states)[:per_site]):
            for speed in range(speeds):
                fl, shown = run(pc, st, speed)
                bad = list(fl) + ['sprite %d left shown' % s for s in sorted(shown)]
                k = '%s hook' % name
                c[k + (' FAIL!' if bad else ' ok')] += 1
                if bad and c['  example'] < 3:
                    c['  example'] += 1
                    c['  %s, state %d, speed %d: %s' % (k, n, speed, bad[:2])] += 1
    return c


def every_site(sites, run, clocks=CLOCKS, windows=()):
    """The every-site matrix template. run(site, clock) -> (exit NR 7, state) for one hook entered at that
    clock from the same machine state (state: anything comparable - the CMP registers, a memory hash, the
    sprite layer; leave out what the hook's own timing changes). -> (Counter, rows); failures end in '!'.
    A new engine's unit_tests call it with every hook site and the states its verify collected.
    windows: the sites that open a padded pace window (the game's routine goes on at 28 MHz, a later hook hands the clock
    back). For these run(site, clock) -> (NR 7 the game goes on with, NR 7 after the window's end, state), both from ONE
    machine run from the site to past the closing hook: the first must be 28 MHz, the second the incoming clock."""
    c, rows = collections.Counter(), []
    for s in sites:
        base = None
        for k in clocks:
            if s in windows:
                inner, speed, state = run(s, k)
            else:
                (speed, state), inner = run(s, k), 3
            c['cases'] += 1
            bad = []
            if inner != 3:
                bad.append('the pace window does not run at 28 MHz!')
            if speed != k:
                bad.append('exit speed is not the incoming clock!')
            if base is None:
                base = state
            elif state != base:
                bad.append('state depends on the incoming clock!')
            for b in bad:
                c[b] += 1
            rows.append({'site': s, 'clock': k, 'exit': speed, 'ok': not bad})
    return c, rows


# ------------------------------------------------------------------------------ the harness

_BUILT = {}
NEGATIVES = {           # control -> (defines, (label, byte offset, new bytes)...): the broken builds
    'forced 3.5 MHz exit': (('NEG_FORCED35',), ()),
    'wrong R on exit': (('NEG_ROFF',), ()),
    'limiter never waits': ((), (('hlib_pace_wait', 0, b'\xC9'),)),
    'missing cache invalidation': ((), (('hlib_pc_upload.inv', 0, b'\x00'), ('hlib_pc_upload.inv2', 0, b'\x00'))),
    'one pattern buffer': ((), (('hlib_commit.flip', 1, b'\x00'),)),
    'attributes split by uploads': (('NEG_SPLIT',), ()),
    'IFF read once': (('NEG_IFF1',), ()),
    'interrupt time counted': ((), (('hlib_pace_resume', 0, b'\xC9'),)),
    'K window never waits': ((), (('hlib_pace_waitk', 0, b'\xC9'),)),
    'debt never repaid': ((), (('hlib_debt_repay', 0, b'\x21\x00\x00\xC9'),)),
    'nested time scaled by K': ((), (('hlib_nest_close.mv', 0, b'\xC9'),)),
    'window time before a nested hook lost': ((), (('hlib_nest_open', 0, b'\xAF\x00\x00'),)),
    'virtual read returns the live byte': ((), (('hlib_vread.sel', 0, b'\x00'),)),
    'drawing table one pixel out': ((), (('hlib_draw_table.o', 0, b'\xAF\x00'),)),
}
SYM = re.compile(r'^([A-Za-z_][\w.]*):\s+EQU\s+0x([0-9A-Fa-f]+)')


def assemble(src=HARNESS, defines=()):
    """The pinned sjasmplus (tools/sjasmplus) on src with -D defines -> (bytes of its one SAVEBIN, symbols)."""
    key = (src, tuple(defines))
    if key in _BUILT:
        return _BUILT[key]
    sys.path.insert(0, os.path.join(ROOT, 'tools', 'sjasmplus'))
    import sjasm
    with tempfile.TemporaryDirectory() as tmp:
        r = sjasm.run(['--zxnext', '--msg=war', '--sym=h.sym'] + ['-D%s' % d for d in defines]
                      + [src], cwd=tmp, capture_output=True, text=True)
        msg = r.stdout + r.stderr
        if r.returncode or 'error' in msg.lower() or 'warning' in msg.lower():
            raise RuntimeError('sjasmplus %s:\n%s' % (src, msg.strip()))
        bins = [f for f in os.listdir(tmp) if f.endswith('.bin')]
        with open(os.path.join(tmp, bins[0]), 'rb') as f:
            code = f.read()
        syms = {}
        with open(os.path.join(tmp, 'h.sym')) as f:
            for line in f:
                m = SYM.match(line)
                if m:
                    syms[m.group(1)] = int(m.group(2), 16)
    _BUILT[key] = (code, syms)
    return code, syms


def _build(neg=None):
    defines, patches = NEGATIVES[neg] if neg else ((), ())
    code, syms = assemble(HARNESS, defines)
    code = bytearray(code)
    for label, off, new in patches:
        a = syms[label] + off - 0x8000
        code[a:a + len(new)] = new
    return bytes(code), syms


def _t_halves():
    """Sprite 0 visible in slot 3: 4-bit (half 1), 8-bit, relative. Upload 1 byte at half 0 and half 1 of slot 3."""
    bad = []
    for a4, hit in ((0xC0, (False, True)), (0x00, (True, True)), (0x40, (True, True)), (0x80, (True, False))):
        got = []
        for half in (0, 1):
            sim, nm = _machine(b'\xC9')
            nm.write_port(nm.R, 0x303B, 0)                  # sprite 0: X, Y, flags, visible + attribute 4 + slot 3, attribute 4
            for v in (0, 0, 0, 0x80 | 0x40 | 3, a4):
                nm.write_port(nm.R, 0x57, v)
            nm.write_port(nm.R, 0x303B, 3 | (0x80 if half else 0))
            nm.write_port(nm.R, 0x5B, 0xAA)
            got.append(bool(nm.c['upload into a shown pattern!']))
        if tuple(got) != hit:
            bad.append('attribute 4 0x%02X: shown-pattern upload at halves 0 / 1 %r, want %r!' % (a4, got, hit))
    return bad


def _machine(code, speed=0, fast=8.0, data=None):
    from skoolkit.simulator import Simulator
    m = [0] * 65536
    m[0x8000:0x8000 + len(code)] = code
    for a, v in (data or {}).items():
        m[a:a + len(v)] = v
    sim = Simulator(m, {'SP': 0xFF00})
    return sim, NextModel(sim, speed, fast=fast)


def _memhash(m):
    """Memory outside the hook RAM (0xC000-0xC3FF) and the dead stack (0xFE00-0xFFFF)."""
    return hashlib.md5(bytes(m[0x4000:0xC000]) + bytes(m[0xC400:0xFE00])).hexdigest()


# --------------------------------------------------------------------------------- the tests

def _t_r(code, syms, cases=160):
    """h_r against o_r from the same state, at a random clock: registers with R, memory."""
    c, rnd = collections.Counter(), random.Random(26)
    for _ in range(cases):
        b, hl, r0, f0, k = rnd.randrange(256), 0xA000 + rnd.randrange(0x400), rnd.randrange(256), rnd.randrange(256), \
            rnd.choice(CLOCKS)
        data = {0xA000: bytes(rnd.randrange(256) for _ in range(0x600))}
        out = []
        for entry in ('o_r', 'h_r'):
            sim, nm = _machine(code, k, data=data)
            call(sim, syms[entry], {B: b, H: hl >> 8, L: hl & 255, R: r0, F: f0, A: 0x55})
            out.append(([sim.registers[i] for i in CMP_R], _memhash(sim.memory), nm.nr[7]))
        (ro, mo, _), (rp, mp, sp) = out
        c['cases'] += 1
        fix = r_check(ro[CMP_R.index(R)], rp[CMP_R.index(R)])
        if fix is not None:
            c['R differs!'] += 1
            c['R off by %s' % fix] += 1
        if [x for i, x in zip(CMP_R, ro) if i != R] != [x for i, x in zip(CMP_R, rp) if i != R]:
            c['registers differ!'] += 1
        if mo != mp:
            c['memory differs!'] += 1
        if sp != k:
            c['exit speed is not the incoming clock!'] += 1
    return c


def _timed(code, syms, entry, k, fast=8.0, regs=None, sim=None):
    """Real time (3.5 MHz T) of one call entered at clock k, on sim or a new machine."""
    sim = sim or _machine(code, k, fast)[0]
    nm = sim.tracer
    nm.set_speed(k)
    t0 = nm.now()
    call(sim, syms[entry], dict(regs or {}))
    return nm.now() - t0, sim


def _t_pace(code, syms, fast_set=(8.0, 6.4)):
    """One window at each clock and real 28 MHz factor; plot + blit cycles with a small debt and with one
    debt over the window (carried, repaid). Original = o_*, hook = h_*, real time from NextModel."""
    c = collections.Counter()
    for fast in fast_set:
        for k in CLOCKS:
            to, _ = _timed(code, syms, 'o_blit', k, fast)
            th, _ = _timed(code, syms, 'h_blit', k, fast)
            c['windows'] += 1
            bad = pace_check(to, th)
            if bad:
                c[bad] += 1
            c['worst window, lines x100'] = max(c['worst window, lines x100'], int(abs(th - to) / 2.24))
        for burns in ([2] * 6, [200] + [2] * 5, [0, 40, 0, 120, 0, 0]):
            so = sh = None
            tot_o = tot_h = 0.0
            for bn in burns:
                for entry, acc in (('o_plot', 'o'), ('o_blit', 'o'), ('h_plot', 'h'), ('h_blit', 'h')):
                    s = so if acc == 'o' else sh
                    if s is None:
                        s, _ = _machine(code, 0, fast)
                        if acc == 'o':
                            so = s
                        else:
                            sh = s
                    s.memory[syms['V_BURN']] = bn
                    dt, _ = _timed(code, syms, entry, 0, fast, {H: 0xA0, L: 0, D: 0xA1, E: 0}, s)
                    if acc == 'o':
                        tot_o += dt
                    else:
                        tot_h += dt
            c['debt runs'] += 1
            bad = pace_check(tot_o, tot_h, tol=max(3.0, 0.005 * tot_o / 224))   # 0.5 %: the meter warns at 2
            if bad:
                c['debt: ' + bad] += 1
            c['worst debt run, % x100'] = max(c['worst debt run, % x100'], int(abs(tot_h - tot_o) * 10000 / tot_o))
    return c


PACE_MODES = (('48K', 224, 312, 0), ('128K', 228, 311, 311), ('60 Hz', 224, 264, 264))


def _t_wrap(code, syms, target=700):
    """A wait of `target` lines across two frame wraps from every start phase (16 per line), at all four clocks, in
    48K / 128K / 60 Hz timing (the frame length the engine stores at +6, 0 = HLIB_PACE_NL), plain and with an
    interrupt taking 30 lines every 40 polls: the wait is short by less than 2 lines (whole lines are counted from a
    start inside one, the target is floored to lines), long by at most 5 at 3.5 MHz (a poll, about 650 T: a consistent
    line / held reading), 3 above it (+ an interrupt's 30 lines when interrupted), and the frame length is never learned from a poll (3.5 MHz polls can miss a frame's last
    line: the old rule learned 310 / 311 of 312 and waited up to 705.4 lines for 700)."""
    c = collections.Counter()
    p6 = syms['HLIB_V_PACE'] + 6
    for mode, t_line, lines, nl in PACE_MODES:
        for speed in range(4):
            for phase in range(0, t_line, t_line // 16):
                for isr in (0, 30):
                    from skoolkit.simulator import Simulator
                    m = [0] * 65536
                    m[0x8000:0x8000 + len(code)] = code
                    m[p6], m[p6 + 1] = nl & 255, nl >> 8
                    sim = Simulator(m, {'SP': 0xFF00})
                    nm = NextModel(sim, speed, t_line=t_line, lines=lines)
                    nm.real = 300 * t_line + phase
                    if isr:
                        line, polls = nm.line, [0]

                        def interrupted(line=line, polls=polls):
                            polls[0] += 1
                            if polls[0] % 40 == 0:
                                nm.real += isr * t_line
                            return line()
                        nm.line = interrupted
                    call(sim, syms['hlib_pace_open'])
                    t0 = nm.now()
                    call(sim, syms['hlib_pace_wait'], {H: (target * 16) >> 8, L: (target * 16) & 255, A: speed})
                    got = (nm.now() - t0) / t_line
                    want = target / (1 << speed)
                    c['waits'] += 1
                    if sim.memory[p6] | sim.memory[p6 + 1] << 8 != nl:
                        c['frame length changed by a poll (%s)!' % mode] += 1
                    if got < want - 2:
                        c['wait short (%s, %d MHz)!' % (mode, 3.5 * (1 << speed))] += 1
                    if got > want + (5 if speed == 0 else 3) + isr:
                        c['wait long (%s, %d MHz)!' % (mode, 3.5 * (1 << speed))] += 1
                    c['worst, lines x100'] = max(c['worst, lines x100'], int(100 * abs(got - want - (isr / 2))))
                    c['worst over at %d, lines x100' % speed] = max(c['worst over at %d, lines x100' % speed],
                                                                  int(100 * (got - want - isr)))
    return c


def _t_nolines(code, syms):
    """A frozen line counter (an emulator without NR 0x1E / 0x1F): the wait gives up, the hook returns."""
    c = collections.Counter()
    sim, nm = _machine(code, 0)
    nm.frozen = 100
    try:
        call(sim, syms['h_blit'], {}, limit=6000000)
        c['returned'] += 1
    except RuntimeError:
        c['hangs without a line counter!'] += 1
    return c


def _t_cache(code, syms, setup=None):
    """Scripted cases + a random sequence against a reference: pattern RAM always holds the image last asked
    for; repeats of an immutable image are not uploaded; mutable images always are."""
    c, rnd = collections.Counter(), random.Random(4)
    imgs = {0x9000 + 256 * i: bytes(rnd.randrange(256) for _ in range(256)) for i in range(8)}
    sim, nm = _machine(code, 0, data=imgs)
    if setup:
        setup(sim, nm, syms)
    keys = {0x9000 + 256 * i: pcache_key(30 + i, i) for i in range(6)}   # images 6, 7: mutable buffers
    want = {}

    def up(slot, src, key=None):
        key = keys.get(src, 0) if key is None else key
        if key == 0:                            # a mutable buffer is rebuilt before each upload
            buf = bytes(rnd.randrange(256) for _ in range(256))
            sim.memory[src:src + 256] = buf
        else:
            buf = imgs[src]
        n0 = nm.c['pattern bytes']
        call(sim, syms['t_up'], {A: slot, D: key >> 8, E: key & 255, H: src >> 8, L: src & 255})
        want[slot] = buf
        if nm.slot(slot) != buf:
            c['stale pattern!'] += 1
        return (nm.c['pattern bytes'] - n0) // 256

    X, Y, M = 0x9000, 0x9100, 0x9600
    s = [up(3, X), up(3, X)]                    # miss, hit
    s.append(up(3, M))                          # mutable over it: uploaded, key invalidated
    s.append(up(3, X))                          # X again: must upload
    nm.attrs[0][3] = 0x83                       # shown, then hidden: hide keeps pattern RAM and keys
    nm.attrs[0][3] = 0x03
    s.append(up(3, X))                          # hit
    call(sim, syms['t_inval'], {A: 3})
    s.append(up(3, X))                          # invalidated: upload
    s.append(up(4, Y))
    call(sim, syms['t_reset'], {})
    s.append(up(4, Y))                          # reset: upload
    s.append(up(4, Y, keys[X] ^ 0x0100))        # a different key, same low byte: upload
    if s != [1, 0, 1, 1, 0, 1, 1, 1, 1]:
        c['uploads not as the cache rules say!'] += 1
        c['uploads %s' % s] += 1
    hits = miss = 0
    for _ in range(600):                        # random: 8 slots, 6 immutable images, 2 mutable buffers
        n = up(rnd.randrange(8), rnd.choice(list(imgs)))
        hits, miss = hits + (n == 0), miss + n
        for sl, b in want.items():
            if nm.slot(sl) != b:
                c['stale pattern!'] += 1
                break
    c['random hits'], c['random uploads'] = hits, miss
    return c


def _t_commit(code, syms, setup=None):
    """Frames of figures (counts up and down, images repeated): each frame's images go to the back half
    through the cache, then one attribute burst. Per frame: nothing written into a shown pattern, one
    burst, the visible sprites = the frame's figures with their images, the rest hidden."""
    c, rnd = collections.Counter(), random.Random(12)
    imgs = {0x9000 + 256 * i: bytes(rnd.randrange(256) for _ in range(256)) for i in range(24)}
    sim, nm = _machine(code, 0, data=imgs)
    if setup:
        setup(sim, nm, syms)
    srcs = sorted(imgs)
    frames = [[srcs[i] for i in range(5)], [srcs[i] for i in range(5, 9)], [srcs[i] for i in range(5)]]
    for _ in range(30):
        frames.append(rnd.sample(srcs, rnd.choice((0, 1, 3, 6, 12))))
    for fig in frames:
        d = [len(fig)]
        for i, s in enumerate(fig):
            k = pcache_key(40 + srcs.index(s), 0)
            d += [k & 255, k >> 8, s & 255, s >> 8, 32 + 16 * i, 40 + 4 * i]
        sim.memory[0xB000:0xB000 + len(d)] = d
        start = len(nm.events)
        call(sim, syms['t_frame'], {})
        c['frames'] += 1
        if not nm.burst_ok(start):
            c['attribute writes split by uploads!'] += 1
        vis = sorted(nm.visible())
        if len(vis) != len(fig):
            c['wrong number of sprites shown!'] += 1
        for (n, x, y, sl), s in zip(vis, fig):
            if nm.slot(sl) != imgs[s] or x != 32 + 16 * n:
                c['sprite shows the wrong image!'] += 1
    c['upload into a shown pattern!'] = nm.c['upload into a shown pattern!']
    if not c['upload into a shown pattern!']:
        del c['upload into a shown pattern!']
    return c


def _t_windows():
    """every_site's window rule on made-up runs: a right window passes; a clock kept, a slow window, an opener not declared
    and a plain hook that leaves 28 MHz are caught. -> failures."""
    def run(inner, end, window):
        return lambda site, k: (inner(k), end(k), 0) if window else (end(k), 0)
    fast, back = (lambda k: 3), (lambda k: k)
    bad = []
    for name, windows, fn, want in (
            ('a window', ('w',), run(fast, back, True), []),
            ('a window that keeps 28 MHz at its end', ('w',), run(fast, fast, True), ['exit speed is not the incoming clock!']),
            ('a window at the caller\'s clock', ('w',), run(back, back, True), ['the pace window does not run at 28 MHz!']),
            ('a window not declared', (), run(fast, fast, False), ['exit speed is not the incoming clock!']),
            ('a plain hook', (), run(fast, back, False), [])):
        got = sorted(x for x in every_site(['w'], fn, windows=windows)[0] if x.endswith('!'))
        if got != want:
            bad.append('every_site, %s: %s, want %s' % (name, got, want))
    return bad


def _t_matrix(code, syms):
    """every_site over the harness hooks: the same results at every incoming clock, its clock back at exit."""
    data = {0x9000: bytes(range(256)) * 2, 0xA000: bytes((i * 7) & 255 for i in range(0x800)),
            0xB000: bytes([2, 0x21, 0x43, 0x00, 0x90, 32, 40, 0, 0, 0x00, 0x91, 48, 44])}
    regs = {'t_speed': {B: 3, C: 4}, 't_speed2': {D: 0x5A, E: 0x0F}, 't_speed3': {B: 3, C: 4, D: 0x21, E: 0x13}, 'h_r': {B: 9, H: 0xA0, L: 0x10, R: 0x91},
            'h_blit': {}, 'h_plot': {H: 0xA0, L: 1, D: 0xA1, E: 0}, 't_up': {A: 5, D: 0x12, E: 0x34, H: 0x90, L: 0},
            't_frame': {}}
    no_r = {'h_r'}                              # the hooks that keep R; elsewhere R counts the waits' polls
    lost = {'t_speed2': (A,)}                   # HLIB_SPEED_OUT_A leaves the latch in A: documented as lost

    def run(site, k):
        sim, nm = _machine(code, k, data=data)
        call(sim, syms[site], {**regs[site], F: 0x41})
        cmp_ = CMP_R if site in no_r else [i for i in CMP if i not in lost.get(site, ())]
        return nm.nr[7], ([sim.registers[i] for i in cmp_], _memhash(sim.memory), bytes(nm.pattern),
                          [tuple(a) for a in nm.attrs])
    return every_site(sorted(regs), run)


IFF1 = 26                                       # SkoolKit's IFF register index (IFF1 = IFF2 here)
_IFF_RE = re.compile(r'^\s*(?:[A-Za-z_.][\w.]*:?)?\s*ld\s+a\s*,\s*([ir])\s*(?:;.*)?$', re.I)
_PV_RE = re.compile(r'\b(?:jp|ret|call)\s+p[oe]\b', re.I)
_I_VALUE_RE = re.compile(r';.*\bI as a value\b')                 # the source's own mark on a LD A,I that saves I
_STORE_A_RE = re.compile(r'ld\s+\([^)]+\)\s*,\s*a$', re.I)        # ... and the store that must follow it at once
_IFF_ONCE_RE = re.compile(r';.*\bIFF once:\s*\S')              # an audited single LD A,I: the reason must follow
_FLAGS_RE = re.compile(r'(add|adc|sub|sbc|and|or|xor|cp|inc|dec|rl|rr|sl|sr|bit|neg|daa)\b')   # not POP AF: may give back the read's flags
_CODE_RE = re.compile(r'^(?:[A-Za-z_.][\w.]*:?)?\s+([a-z].*?)\s*(?:;.*)?$', re.I)   # a label only in column 0


def _step_iff(sim, addr, regs, inject):
    """Run addr to its RET one instruction at a time. inject: an interrupt is accepted at the end of the first
    LD A,I / LD A,R (P/V forced to 0, as the NMOS Z80 and JNext do; the handler returns with EI, so IFF stays
    on). -> (IFF at exit, longest run of T with IFF = 0 that began inside the hook)."""
    Rg, m, ops = sim.registers, sim.memory, sim.opcodes
    for k, v in regs.items():
        Rg[k] = v
    sp = (Rg[SP] - 2) & 0xFFFF
    m[sp], m[sp + 1] = STOP & 255, STOP >> 8
    Rg[SP], Rg[PC] = sp, addr
    Rg[T] = 1000                    # past SkoolKit's own /INT window (its LD A,I reads P/V = 0 in a frame's first
    hit, off, worst, n = False, None, 0, 0     # 32 T): the injection below is the only interrupt
    while Rg[PC] != STOP:
        pc = Rg[PC]
        ldai = m[pc] == 0xED and m[(pc + 1) & 0xFFFF] in (0x57, 0x5F)
        ops[m[pc]]()
        if ldai and inject and not hit and Rg[IFF1]:
            Rg[F] &= ~0x04 & 0xFF
            hit = True
        if not Rg[IFF1]:
            off = Rg[T] if off is None else off
        elif off is not None:
            worst, off = max(worst, Rg[T] - off), None
        n += 1
        if n > 100000:
            raise RuntimeError('call %04X: no RET' % addr)
    if off is not None and regs.get(IFF1):
        worst = max(worst, Rg[T] - off)
    return Rg[IFF1], worst


def _t_iff(code, syms):
    """t_iff entered with interrupts on / off, with and without an interrupt accepted during its first read: the
    caller's IFF must come back. t_line_di at 28 MHz: interrupts off for under 256 T (32 T at 3.5 MHz, /INT)."""
    c = collections.Counter()
    for iff in (0, 1):
        for inject in (False, True):
            sim, nm = _machine(code, 3)
            got, _ = _step_iff(sim, syms['t_iff'], {IFF1: iff, B: 3, C: 4, F: 0x41}, inject)
            c['cases'] += 1
            if got != iff:
                c['interrupts left %s!' % ('off' if iff else 'on')] += 1
    for line in (0, 100, 311):
        sim, nm = _machine(code, 3)
        nm.real = float(line * nm.t_line)
        got, win = _step_iff(sim, syms['t_line_di'], {IFF1: 1}, False)
        c['cases'] += 1
        c['window T'] = max(c['window T'], win)
        if not got:
            c['interrupts left off!'] += 1
        if win >= 256:
            c['DI window over 256 T at 28 MHz!'] += 1
    return c


def line_isr_cases(code, syms, line=0x1A5, speed=1):
    """A zero-time interrupt after each OUT to 0x243B in a line read, leaving NR 7 selected (what Silkworm's and Into
    the Eagle's Nest's handlers do; Codex review C7). -> {entry: [result after OUT 1, 2, ...]} with the true line
    `line`. hlib_line reads NR 7 as the low byte when the interrupt follows its NR $1F select: callers whose ISR
    moves the selection use hlib_line_di, preserve the selection in the ISR, or count interrupts (hlib_now's retry
    sees only held lines, and a handler shorter than a line holds none)."""
    from skoolkit.simutils import PC, SP
    out = {}
    for entry in ('hlib_line', 'hlib_line_di'):
        if entry not in syms:
            continue
        res = []
        for k in range(1, 4):
            sim, model = _machine(code, speed=speed)
            model.frozen = line
            R, m, ops = sim.registers, sim.memory, sim.opcodes
            sp = (R[SP] - 2) & 0xFFFF
            m[sp], m[sp + 1] = STOP & 255, STOP >> 8
            R[SP], R[PC], R[IFF1] = sp, syms[entry], 1
            outs = 0
            for _ in range(100000):
                if R[PC] == STOP:
                    break
                pc = R[PC]
                is_out = m[pc] == 0xED and m[(pc + 1) & 0xFFFF] == 0x79 and R[2] == 0x24
                ops[m[pc]]()
                if is_out:
                    outs += 1
                    if outs == k and R[IFF1]:
                        model.sel = 7
            res.append(R[6] * 256 + R[7])
        out[entry] = res
    return out


def drift_extremes(samples, window):
    """samples: (time, drift) in time order; -> (most the drift rises, most it falls) between two samples at most
    `window` apart. A rolling minimum / maximum: comparing each sample with the window's oldest alone missed a
    0, +2, -2, 0 swing of 4 (Codex review T4)."""
    lo, hi = collections.deque(), collections.deque()
    rise = fall = j = 0
    for i, (t_i, d_i) in enumerate(samples):
        while t_i - samples[j][0] > window:
            j += 1
        while lo and samples[lo[-1]][1] >= d_i:
            lo.pop()
        lo.append(i)
        while hi and samples[hi[-1]][1] <= d_i:
            hi.pop()
        hi.append(i)
        while lo[0] < j:
            lo.popleft()
        while hi[0] < j:
            hi.popleft()
        rise = max(rise, d_i - samples[lo[0]][1])
        fall = max(fall, samples[hi[0]][1] - d_i)
    return rise, fall


def drift_selfcheck():
    """-> failures"""
    bad = []
    if drift_extremes([(0, 0), (1, 2), (2, -2), (3, 0)], 10) != (2, 4):
        bad.append('drift 0, +2, -2, 0: rise 2, fall 4')
    if drift_extremes([(0, 0), (5, 9), (20, 0)], 10) != (9, 0):      # 5 -> 20 is 15 apart: not one window
        bad.append('drift: a pair further apart than the window does not count')
    if drift_extremes([(0, 0), (100, 3)], 10) != (0, 0):
        bad.append('drift: two samples a window apart are never compared')
    return bad


# Hook files whose NEXTREG 7 writes a fixed speed (the player's F8 choice lost on the way out), published before
# the stack forms existed; the back-catalogue speed fix takes each off this list. A new engine is never added here.
SPEED_LEGACY = {             # file: its fixed writes now; a new one in a listed file fails too (Codex review C6)
    'atic_atac_hooks.asm': 8, 'atic_atac_v14_hooks.asm': 2, 'cauldron_hooks.asm': 11,
    'inferno_hooks.asm': 13, 'matchday_hooks.asm': 2,
    'matchday_v21_hooks.asm': 1, 'new_zealand_story_hooks.asm': 2, 'rainbow_z80n_hooks.asm': 2,
    'arkanoid_hooks.asm': 1, 'bomb_jack_hooks.asm': 3, 'manic_miner_hooks.asm': 9,   # published 2026-11-21, landed 2026-11-22
    }
# Shipped in jattree/nxc (fixed: gauntlet, altered_beast, jsw, robin_of_the_wood). Left, not the plain kind:
# matchday_v21 and new_zealand_story run the game's own interrupt handler at 3.5 MHz on purpose (its sound) and give the
# interrupted speed back after it; new_zealand_story's title restart also sets 3.5 MHz (F8 lost at each game over; its
# proof is the run folder's JNext clock guards). rainbow_z80n and atic_atac_v14 pace with their own clocks (28 MHz
# game frame; a 7 MHz catch-up): how F8 meets that pacing is a decision, not a mechanical fix.
# Not shipped (frozen earlier versions or no patch; their outputs stay): atic_atac,
# cauldron (v1.1 ships, own hooks), inferno, matchday (v21 ships).
_SPEED_RE = re.compile(r'^\s*(?:[A-Za-z_.][\w.]*:?)?\s*nextreg\s+(?:0x0?7|\$0?7|7|07h)\s*,\s*([^\s;]+)', re.I)


_SPEED_INSIDE_RE = re.compile(r';.*\bspeed: inside the hook:\s*\S')


def _t_speed_audit_rules():
    """speed_audit's own rules on made-up sources. -> failures"""
    cases = (('        nextreg 0x07,0\n', 1), ('        nextreg 0x07,a\n        nextreg 7,3\n', 0),
             ('        nextreg 0x07,0          ; speed: start-up\n', 0),
             ('        nextreg 0x07,0          ; speed: inside the hook: the render is timed at 3.5 MHz\n', 0),
             ('        nextreg 0x07,0          ; speed: inside the hook:\n', 1),        # a marker with no reason
             ('        nextreg 0x07,2          ; inside the hook\n', 1))
    bad = []
    with tempfile.TemporaryDirectory() as d:
        os.mkdir(os.path.join(d, 'asm'))
        for i, (src, want) in enumerate(cases):
            open(os.path.join(d, 'asm', 'case_hooks.asm'), 'w').write(src)
            got = sum(len(v) for v in speed_audit(d).values())
            if got != want:
                bad.append('speed audit rule case %d: %d fixed writes found, %d expected!' % (i, got, want))
    return bad


def speed_audit_check(sa=None, legacy=None):
    """-> (title, failures): a fixed NEXTREG 7 write in a file not on SPEED_LEGACY, or more than its pinned count in a
    listed one (the exemption was by file name: another fixed write in a listed file passed); a listed file with
    fewer than its count asks for the pin to come down."""
    sa = speed_audit() if sa is None else sa
    legacy = SPEED_LEGACY if legacy is None else legacy
    bad = ['fixed speed written in a hook: %s line %d!' % (f, sa[f][0][0]) for f in sorted(sa) if f not in legacy]
    bad += ['%s writes a fixed speed %d times, %d pinned: line %d is new!' % (f, len(sa[f]), legacy[f], sa[f][-1][0])
            for f in sorted(sa) if f in legacy and len(sa[f]) > legacy[f]]
    bad += ['%s writes a fixed speed %d times, %d pinned: lower its SPEED_LEGACY count (or take it off)!'
            % (f, len(sa.get(f, ())), n) for f, n in sorted(legacy.items()) if len(sa.get(f, ())) < n]
    return ('hooklib speed audit: NEXTREG 7 only 28 MHz in or the caller\'s speed back; %d file(s) write a fixed speed (%d on '
            'SPEED_LEGACY, %d not: on docs/audit_open.json, or new)' % (len(sa), len(set(legacy) & set(sa)), len(set(sa) - set(legacy))), bad)


def speed_audit(root=ROOT):
    """Every NEXTREG 7 in asm/*.asm (not the library or its harness): a hook may write 3 (28 MHz on the way in) or A
    (the caller's speed, read through 0x243B / 0x253B, on the way out); any other value is a fixed speed that loses
    the one the player chose. Not counted: a line marked "; speed: start-up" (before the game runs) or
    "; speed: inside the hook: <reason>" (held for part of a hook whose exit gives the caller's speed back).
    -> {file: [(line, text)]} for each file with a fixed-speed write."""
    out = {}
    for path in sorted(glob.glob(os.path.join(root, 'asm', '*.asm'))):
        for n, line in enumerate(open(path, encoding='utf-8', errors='replace'), 1):
            m = _SPEED_RE.match(line)
            if m and '; speed: start-up' in line:   # runs once before the game (set-up, boot resume): no player choice yet
                continue
            if m and _SPEED_INSIDE_RE.search(line):   # a speed held for part of the hook (a timed measurement), the
                continue                              # hook's own exit still gives the caller's back: the reason must follow
            if m and m.group(1).lower() not in ('a', '3', '0x03', '$03', '03h'):
                out.setdefault(os.path.basename(path), []).append((n, line.strip()[:60]))
    return out


def iff_audit(root=ROOT):
    """Every LD A,I / LD A,R in asm/*.asm and asm/lib/*.asm: 'twice' (the second read only after a JP PE past
    it: safe), 'pair' (two reads back to back, the second trusted: an interrupt at the end of the second
    still reads as off),
    'value' (LD A,R with no P/V condition before the next flag-setting code: R as a value, never part of a
    pair; or a LD A,I marked "; I as a value" and stored to memory by the next instruction: I saved, not IFF),
    'exempt' (a single LD A,I marked "; IFF once: <reason>": the source shows interrupts are always off there,
    so a misread can only leave them off where they were off), 'once' (a single LD A,I - hooks read I for
    IFF - or LD A,R tested on P/V: an interrupt during the read leaves interrupts off).
    The harness's NEG_IFF1 control is the one expected 'once'. -> [(file, line, register, verdict)]."""
    out = []
    files = sorted(glob.glob(os.path.join(root, 'asm', '*.asm')) + glob.glob(os.path.join(root, 'asm', 'lib', '*.asm')))
    for path in files:
        lines = open(path, encoding='utf-8', errors='replace').read().split('\n')
        code = []
        for i, ln in enumerate(lines):
            mc = _CODE_RE.match(ln)
            if mc and not ln.lstrip().startswith(';'):
                code.append((i + 1, mc.group(1).strip().lower(), ln))
        def r_value(k):
            """LD A,R at code[k] whose flags are overwritten before any P/V condition: R read as a value."""
            if _IFF_RE.match(code[k][2]).group(1).upper() != 'R':
                return False
            for _, ins2, _ in code[k + 1:k + 13]:
                if _PV_RE.search(ins2):
                    return False
                if _FLAGS_RE.match(ins2) and not re.match(r'(inc|dec)\s+(bc|de|hl|sp|ix|iy)$', ins2):
                    return True
            return True
        for k, (num, ins, ln) in enumerate(code):
            mi = _IFF_RE.match(ln)
            if not mi:
                continue
            reg = mi.group(1).upper()
            # two reads near each other are a pair only when both can decide on P/V: an LD A,R whose flags
            # are overwritten first (R as a random value) is no partner, nor paired itself
            pair = [] if r_value(k) else [
                j for j in range(max(0, k - 4), min(len(code), k + 5)) if j != k and _IFF_RE.match(code[j][2])
                and not r_value(j) and not any(re.match(r'(else|endif|ifdef|ifndef)\b', x[1])
                                               for x in code[min(j, k) + 1:max(j, k)])]
            if pair:
                lo, hi = sorted((k, pair[0]))
                # safe only when the second read runs ONLY after the first read said off (JP PE past it): two
                # reads back to back, the second trusted, can still meet an interrupt at the end of the second
                verdict = 'twice' if any(_PV_RE.search(x[1]) for x in code[lo + 1:hi]) else 'pair'
            elif reg == 'I' and _I_VALUE_RE.search(ln) and k + 1 < len(code) and _STORE_A_RE.match(code[k + 1][1]):
                verdict = 'value'           # I itself, saved to memory at once and marked so in the source (Bruce Lee)
            elif reg == 'I' and _IFF_ONCE_RE.search(ln):
                verdict = 'exempt'          # one read, audited: the source's reason says interrupts are off there
            elif reg == 'I':
                verdict = 'once'            # LD A,I is read for IFF (pushed, tested later): one read is the fault
            else:                           # LD A,R: R as a value unless a P/V condition follows at once
                verdict = 'value' if r_value(k) else 'once'
            out.append((os.path.relpath(path, root).replace(os.sep, '/'), num, reg, verdict))
    return out


_IFF_AUDIT_CASES = (            # made-up sources and the verdicts iff_audit must give them, in order
    ('        ld a,r\n        and 15\n        jr nz,.s\n        push bc\n        ld a,r\n        and 7\n',
     ['value', 'value']),       # R as a random value twice, close together: not a pair (inferno drv_bar)
    ('        ld a,r\n        jp pe,.y\n        ld a,r\n.y:     push af\n        di\n        pop af\n        ret po\n',
     ['twice', 'twice']),
    ('        ld a,r\n        ld a,r\n        push af\n        di\n        pop af\n        ret po\n',
     ['pair', 'pair']),         # IFF read twice, but the second read trusted
    ('        ld a,i          ; IFF once: interrupts always off here\n        push af\n', ['exempt']),
    ('        ld a,i          ; IFF once:\n        push af\n', ['once']),         # a marker with no reason
    ('        ld a,i\n        push af\n        ld a,r\n        and 7\n', ['once', 'value']))   # R value: no partner


def _t_iff_audit_rules():
    """iff_audit on _IFF_AUDIT_CASES (each fenced by NOPs) -> the cases it gets wrong."""
    nops = '        nop\n' * 6
    with tempfile.TemporaryDirectory() as d:
        os.mkdir(os.path.join(d, 'asm'))
        with open(os.path.join(d, 'asm', 't.asm'), 'w') as f:
            f.write(nops.join(src for src, _ in _IFF_AUDIT_CASES) + nops)
        got = [v for *_, v in iff_audit(d)]
    bad, at = [], 0
    for src, want in _IFF_AUDIT_CASES:
        if got[at:at + len(want)] != want:
            bad.append('IFF audit rule wrong: %s -> %s, not %s!' % (src.split('\n')[0].strip(), got[at:at + len(want)], want))
        at += len(want)
    return bad


# ------------------------------------------------------------------------------- new engines

_NEW_SPEED_RE = re.compile(r'^(?:[A-Za-z_.][\w.]*:)?\s*nextreg\s+(\w+|\$\w+)\s*,\s*([^\s;]+)', re.I)
_SPRITES_RE = re.compile(r'0x303B|\$303B|HW_PORT_SPRITE|\b(?:ld\s+bc\s*,\s*0x005B|out\s+\(0x5[7B]\)|nextreg\s+(?:0x3[4-9]|\$3[4-9])\b)|'
                         r'\bhlib_(?:pc_upload|commit_frame|dma_sprite)\b', re.I)
_TRANSP_RE = re.compile(r'\bnextreg\s+(?:0x4B|\$4B|75|4Bh)\s*,|\b(?:nr|nextreg)\w*\s*[(,]\s*0x4B\s*,|\(\s*0x4B\s*,|\\xED\\x91\\x4B|'
                        r'0xED\s*,\s*0x91\s*,\s*0x4B|\bED ?91 ?4B', re.I)
_HIDE_RE = re.compile(r'\bnextreg\s+(?:0x34|\$34)\s*,[^\n:]*|\bnextreg\s+(?:0x38|\$38)\s*,\s*0\b', re.I)     # hide only
_SHARED_SETUP_RE = re.compile(r'\bB\.SETUP\b')        # the shared setup block (build.py), which writes the index itself
NO_INDEX = 'shows sprites and never writes NextReg 0x4B'
_R_OFF_RE = re.compile(r';.*\bR: (?:interrupts off|own interrupt routine):[ \t]*[^\s;]')


def _code(text):
    """The lines without their comments."""
    return '\n'.join(x.split(';', 1)[0] for x in text.split('\n'))


def new_engine_problems(sources, root=ROOT):
    """The rules a NEW engine's sources meet, beyond the two audits (older ones keep theirs: docs/audit_open.json).
    sources: {repository path: text} of its own assembly (.asm / .inc, libraries left out) and its module (.py).
    -> ['path line: fault']"""
    asm = {p: t for p, t in sources.items() if p.endswith(('.asm', '.inc'))}
    out = []
    for p in sorted(asm):                           # LD A,I / a fixed speed, in .inc files and by register name too
        with tempfile.TemporaryDirectory() as d:
            os.mkdir(os.path.join(d, 'asm'))
            with open(os.path.join(d, 'asm', 't.asm'), 'w', encoding='utf-8') as f:
                f.write(asm[p])
            out += ['%s line %d: one LD A,%s read for the interrupt state (hlib_iff.asm HLIB_IFF_DI / _EI)' % (p, n, r)
                    for _, n, r, v in iff_audit(d) if v in ('once', 'pair')]
        names = {'7', '0x7', '0x07', '$7', '$07', '07h', 'hw_nr_turbo'}
        names |= {m.lower() for m in re.findall(r'^(\w+):?\s+EQU\s+(?:0x0?7|\$0?7|7)\b', _code(asm[p]), re.M | re.I)}
        for n, line in enumerate(asm[p].split('\n'), 1):
            m = _NEW_SPEED_RE.match(line)
            if (m and m.group(1).lower() in names and m.group(2).lower() not in ('a', '3', '0x03', '$03', '03h')
                    and '; speed: start-up' not in line and not _SPEED_INSIDE_RE.search(line)):
                out.append('%s line %d: a fixed CPU speed written (the caller\'s back: hlib_speed.asm)' % (p, n))
    whole = '\n'.join(asm.values())
    code = _code(whole)
    if (re.search(r'^\s*(?:[\w.]+:)?\s*HLIB_R_IN\b', code, re.M) and not re.search(r'\bDEFINE\s+HLIB_R_ISR\b', code)
            and not _R_OFF_RE.search(whole)):
        out.append('%s: HLIB_R_IN without DEFINE HLIB_R_ISR (an interrupt inside a hook loses its counts) and without the '
                   'reason "; R: interrupts off: ..." or "; R: own interrupt routine: ..." (hlib_r.asm)' % ', '.join(sorted(asm)))
    py = '\n'.join(t for p, t in sources.items() if p.endswith('.py'))
    if (_SPRITES_RE.search(_HIDE_RE.sub('', code)) and not _TRANSP_RE.search(code) and not _TRANSP_RE.search(py)
            and not (_SHARED_SETUP_RE.search(py) and _shared_setup_writes_index())):
        out.append('%s: %s, the see-through index (a program before may have left another)'
                   % (', '.join(sorted(asm)), NO_INDEX))
    return out


def _shared_setup_writes_index():
    from . import build
    return b'\xED\x91\x4B' in build.SETUP


_NEW_CASES = (          # (what, {path: text}, faults): each rule with its cure
    ('LD A,I', {'asm/x_hooks.asm': ' ld a,i\n push af\n'}, 1),
    ('LD A,I in an include', {'asm/x.inc': ' ld a,i\n push af\n'}, 1),
    ('the safe read', {'asm/x_hooks.asm': ' HLIB_IFF_DI\n HLIB_IFF_EI\n'}, 0),
    ('a fixed speed', {'asm/x_hooks.asm': ' nextreg 0x07,0\n'}, 1),
    ('by the register\'s name', {'asm/x_hooks.asm': ' nextreg HW_NR_TURBO,1\n'}, 1),
    ('by an own name, in an include', {'asm/x.inc': 'TURBO EQU 0x07\n nextreg TURBO,0\n'}, 1),
    ('the caller\'s speed back', {'asm/x_hooks.asm': ' nextreg HW_NR_TURBO,3\n nextreg 0x07,a\n'}, 0),
    ('R kept, interrupts not said', {'asm/x_hooks.asm': ' HLIB_R_IN\n'}, 1),
    ('R kept through interrupts', {'asm/x_hooks.asm': ' DEFINE HLIB_R_ISR 0x38\n HLIB_R_IN\n'}, 0),
    ('R with interrupts off, said', {'asm/x_hooks.asm': '; R: interrupts off: the game runs DI\n HLIB_R_IN\n'}, 0),
    ('R counted by the build\'s own interrupt routine, said', {'asm/x_hooks.asm': '; R: own interrupt routine: irq adds them\n HLIB_R_IN\n'}, 0),
    ('an own interrupt routine without a word on it', {'asm/x_hooks.asm': '; R: own interrupt routine:\n HLIB_R_IN\n'}, 1),
    ('sprites, the index left', {'asm/x_hooks.asm': ' ld bc,0x303B\n'}, 1),
    ('the index written', {'asm/x_hooks.asm': ' ld bc,0x303B\n nextreg 0x4B,0\n'}, 0),
    ('the index written at the start', {'asm/x_hooks.asm': ' ld bc,0x303B\n', 'nexclash/x.py': 'nr(0x4B, 0xE3)\n'}, 0),
    ('sprites only hidden', {'asm/x_hooks.asm': '.h: nextreg 0x34,a\n nextreg 0x38,0\n'}, 0),
    ('a sprite shown', {'asm/x_hooks.asm': ' nextreg 0x34,a\n nextreg 0x38,0x80\n'}, 1),
    ('the shared setup writes it', {'asm/x_hooks.asm': ' nextreg 0x38,a\n', 'nexclash/x.py': 's = B.SETUP\n'}, 0),
    ('no sprites', {'asm/x_hooks.asm': ' ret\n'}, 0))


def new_engine_selfcheck():
    """-> failures"""
    return ['new-engine rule "%s": %s, %d expected!' % (what, got, want) for what, src, want in _NEW_CASES
            for got in [new_engine_problems(src)] if len(got) != want]


def _t_iff_fixed(code, syms):
    """The opt-in fixed-R read: both branches take six M1s, including a false
    PO caused by an interrupt at the first read. The original variant stays unchanged."""
    c = _t_iff(code, syms)
    for iff in (0, 1):
        for inject in (False, True):
            for refresh in (0, 0x7F, 0x80, 0xFF):
                sim, _ = _machine(code, 3)
                rr, mem = sim.registers, sim.memory
                rr[PC], rr[IFF1], rr[R], rr[T] = syms['t_iff'], iff, refresh, 1000
                hit = False
                for _ in range(20):
                    pc = rr[PC]
                    first = tuple(mem[pc:pc + 2]) == (0xED, 0x57)
                    sim.opcodes[mem[pc]]()
                    if first and inject and not hit and iff:
                        rr[F] &= 0xFB
                        hit = True
                    if mem[pc] == 0xF3:
                        break
                else:
                    c['fixed IFF did not reach DI!'] += 1
                c['fixed cases'] += 1
                if inject and iff and not hit:
                    c['fixed IFF injection not reached!'] += 1
                if r_span(refresh, rr[R]) != 6:
                    c['IFF capture M1 count differs!'] += 1
                if bool(rr[F] & 4) != bool(iff):
                    c['fixed IFF read wrong!'] += 1
    return c


def _pv(sim, syms, off):
    a = syms['HLIB_V_PACE'] + off
    return sim.memory[a] | sim.memory[a + 1] << 8


def _t_k(code, syms):
    """Game-routine windows: o_blit run by h_kblit at 28 MHz, K = 16 x the 28 MHz factor, at each clock and 16
    start phases of the first line: each window within K / 16 + 2 lines of the original (whole lines are counted,
    then scaled), the mean of the 16 within 2 % - the pace target - or 3 lines for a short window (the hook's own
    entry and exit). The window's own readings are scaled too (+1.9 % at K = 128 here): an engine measures K in
    JNext on the built hook, which takes them in."""
    c = collections.Counter()
    for fast in (8.0, 6.4):
        k16 = int(round(16 * fast))
        for clk in CLOCKS:
            to, _ = _timed(code, syms, 'o_blit', clk, fast)
            got = []
            for ph in range(16):
                sim, nm = _machine(code, clk, fast)
                sim.memory[syms['V_K']] = k16
                nm.real = 300 * 224 + ph * 14
                t0 = nm.now()
                call(sim, syms['h_kblit'], {})
                got.append(nm.now() - t0)
                c['windows'] += 1
                if abs(got[-1] - to) > (k16 / 16.0 + 2) * 224:
                    c['K window off by more than K / 16 + 2 lines!'] += 1
            mean = sum(got) / len(got)
            c['worst mean, % x100'] = max(c['worst mean, % x100'], int(abs(mean - to) * 10000 / to))
            if abs(mean - to) > max(0.02 * to, 3 * 224):
                c['K window mean off by more than 2%!'] += 1
    return c


def _t_hold(code, syms):
    """Interrupt time left out: a window and a debt window with a 30-line handler between hlib_pace_hold and
    hlib_pace_resume, also one landing between a reading's line and its held total (the reading starts again)."""
    c = collections.Counter()
    for speed in (2, 3):                                # the wrappers' own calls at 3.5 MHz are a line each
        for mid in (False, True):
            sim, nm = _machine(code, speed)
            nm.real = 100 * 224
            t0 = nm.now()
            call(sim, syms['hlib_pace_open'])
            if mid:                                     # the handler lands inside a poll of the wait
                line, n = nm.line, [0]
                held = syms['HLIB_V_PACE'] + 14

                def isr(line=line, n=n):
                    n[0] += 1
                    if n[0] == 5:
                        h0 = nm.line()
                        nm.real += 30 * 224
                        h = (sim.memory[held] | sim.memory[held + 1] << 8) + (nm.line() - h0) % 312
                        sim.memory[held], sim.memory[held + 1] = h & 255, h >> 8 & 255
                    return line()
                nm.line = isr
            else:
                call(sim, syms['hlib_pace_hold'])
                nm.real += 30 * 224
                call(sim, syms['hlib_pace_resume'])
            call(sim, syms['hlib_pace_wait'], {H: (100 * 16) >> 8, L: (100 * 16) & 255, A: 0})
            got = (nm.now() - t0) / 224
            c['cases'] += 1
            if got < 130 - 2:
                c['interrupt time counted in the window!'] += 1
            if got > 130 + 3:
                c['window too long!'] += 1
        sim, nm = _machine(code, speed)
        nm.real = 50 * 224
        call(sim, syms['hlib_debt_open'])
        nm.real += 10 * 224
        call(sim, syms['hlib_pace_hold'])
        nm.real += 30 * 224
        call(sim, syms['hlib_pace_resume'])
        nm.real += 10 * 224
        call(sim, syms['hlib_debt_close'], {A: 0})
        d = _pv(sim, syms, 4)
        c['cases'] += 1
        if d > 21 * 16:
            c['interrupt time counted in the debt!'] += 1
        if d < 19 * 16:
            c['debt short!'] += 1
    return c


def _t_nest(code, syms):
    """Nested hooks (hlib_nest_open / _close): o_blit's routine run by h_knest at 28 MHz in a K window calls h_nest,
    which burns 0 / 20 / 40 x 256 DJNZ (0 / about 37 / 75 lines at factor 8). Its time stays out of the window and
    goes to the debt, which the window's wait repays: the window's real time less the debt it leaves (a nested hook
    longer than the window's room carries) does not change with the nested hook's length - the mean of 16 start
    phases within 2 lines or 1 % of the same window with an empty nested hook (2 factors, 4 clocks) - and that window
    is within K / 16 + 2 lines of the original plus its own work in the window (scaled by K, as h_kblit's: _t_k).
    With no window open: a plain debt window."""
    c = collections.Counter()
    for fast in (8.0, 6.4):
        k16 = int(round(16 * fast))
        for clk in CLOCKS:
            to, _ = _timed(code, syms, 'o_blit', clk, fast)
            means = {}
            for nb in (0, 20, 40):
                got = []
                for ph in range(16):
                    sim, nm = _machine(code, clk, fast)
                    sim.memory[syms['V_K']] = k16
                    sim.memory[syms['V_NB']] = nb
                    nm.real = 300 * 224 + ph * 14
                    t0 = nm.now()
                    call(sim, syms['h_knest'], {})
                    got.append(nm.now() - t0 - _pv(sim, syms, 4) * 14.0)
                    c['windows'] += 1
                means[nb] = sum(got) / len(got)
                if nb:
                    d = means[nb] - means[0]
                    c['worst shift, lines x100'] = max(c['worst shift, lines x100'], int(abs(d) * 100 / 224))
                    tol = max(2 * 224, 0.01 * to)
                    if d > tol:
                        c['nested hook time scaled by K!'] += 1
                    if d < -tol:
                        c['window time before a nested hook lost!'] += 1
            tol0 = max(0.06 * to, (k16 / 16.0 + 2) * 224)
            if means[0] - to > tol0:
                c['nested window slower than the original!'] += 1
            if to - means[0] > tol0:
                c['window time before a nested hook lost!'] += 1
    for nb in (20, 40):                                 # no window open: a plain debt window
        sim, nm = _machine(code, 3)
        sim.memory[syms['V_NB']] = nb
        nm.real = 100 * 224
        t0 = nm.now()
        call(sim, syms['h_nest'], {})
        lines = (nm.now() - t0) / 224
        c['cases'] += 1
        if abs(_pv(sim, syms, 4) / 16.0 - lines) > 2 or sim.memory[syms['HLIB_V_PACE'] + 10]:
            c['nested hook outside a window not a debt window!'] += 1
    return c


DRAW_T = {'nibble': 45.0, 'byte': 34.0}        # the most T a pattern byte may cost, call and speed latch included


def _t_draw(code, syms, form='nibble'):
    """hlib_draw16: random 16 x 16 1-bit images in random colour pairs against a pixel-by-pixel reference, into either
    half of a slot, the other half untouched, the caller's clock back; T a pattern byte inside DRAW_T. hlib_slot_free: the first
    free entry, or none, for random tables."""
    c, rnd = collections.Counter(), random.Random(9)
    table = 0xCC00 if form == 'byte' else 0xCC20
    for i in range(60):
        speed = i & 3
        sim, nm = _machine(code, speed)
        ink, clear = rnd.randrange(16), rnd.randrange(16)
        call(sim, syms['hlib_draw_table'], {H: table >> 8, L: table & 255, D: ink, E: clear})
        img = bytes(rnd.randrange(256) for _ in range(32))
        sim.memory[0x9000:0x9020] = img
        slot, half = rnd.randrange(64), rnd.randrange(2)
        nm.pattern[:] = bytes([0x5A]) * len(nm.pattern)
        t0 = sim.registers[T]
        call(sim, syms['t_draw'], {A: slot | half << 7, H: 0x90, L: 0})
        cost = (sim.registers[T] - t0) / 128.0
        px = [ink if b >> (7 - k) & 1 else clear for b in img for k in range(8)]
        want = bytes([0x5A]) * len(nm.pattern)
        at = slot * 256 + half * 128
        want = want[:at] + bytes(px[k] << 4 | px[k + 1] for k in range(0, 256, 2)) + want[at + 128:]
        c['cases'] += 1
        c['T a byte x10'] = max(c['T a byte x10'], int(cost * 10))
        if bytes(nm.pattern) != want:
            c['pattern is not the image!'] += 1
        if nm.nr[7] & 3 != speed:
            c['exit speed is not the incoming clock!'] += 1
        if cost > DRAW_T[form]:
            c['drawing over its speed limit!'] += 1
    for _ in range(100):
        sim, nm = _machine(code, 3)
        n = rnd.randrange(1, 129)
        own = bytes(rnd.choice((0xFF, 1, 2, 3, 4, 5, 6, 7) if rnd.random() < .1 else (1, 2, 3)) for _ in range(n))
        sim.memory[0x9000:0x9000 + n] = own
        call(sim, syms['hlib_slot_free'], {H: 0x90, L: 0, E: 0xFF, B: n >> 8, C: n & 255})
        got = (sim.registers[H] << 8 | sim.registers[L]) - 0x9000 if sim.registers[F] & 0x40 else -1
        c['searches'] += 1
        if got != own.find(0xFF):
            c['wrong free slot!'] += 1
    return c


class SpeedPorts(object):
    """The CPU speed latch's two ports (HLIB_SPEED_*) for an engine's own test model, so that every engine answers them
    the same way: a model that counts OUT 0x243B or IN 0x253B as a stray port access fails a sound build. nr: the model's
    NextReg dict (register 7 is kept there). In the model's port handlers, first:

        if self.speed_ports.write(port, v): return          v = self.speed_ports.read(port)
                                                            if v is not None: return v

    Only register 7 is answered: any other selection returns None / False and stays the model's own business."""

    def __init__(self, nr):
        self.nr, self.sel = nr, 0

    def write(self, port, v):
        if port == 0x243B:
            self.sel = v
            return v == 7
        if port == 0x253B and self.sel == 7:
            self.nr[7] = v & 3
            return True
        return False

    def read(self, port):
        if port == 0x243B and self.sel == 7:
            return 7
        if port == 0x253B and self.sel == 7:
            s = self.nr.get(7, 0) & 3
            return s << 4 | s
        return None

    def copy(self, nr):
        c = SpeedPorts(nr)
        c.sel = self.sel
        return c


def _t_speed_ports(code, syms):
    """SpeedPorts answers the three latch forms exactly as NextModel does, and leaves other registers alone."""
    bad = []
    for entry in ('t_speed', 't_speed2', 't_speed3'):
        for speed in range(4):
            got = []
            for own in (False, True):
                sim, nm = _machine(code, speed)
                stray = []
                if own:
                    sp = SpeedPorts(nm.nr)

                    def read(regs, port, sp=sp, stray=stray):
                        v = sp.read(port)
                        if v is None:
                            stray.append(port)
                            return 0xFF
                        return v

                    def write(regs, port, v, *x, sp=sp, stray=stray):
                        if not sp.write(port, v):
                            stray.append(port)
                    nm.read_port, nm.write_port = read, write
                    sim.set_tracer(nm)
                call(sim, syms[entry], {B: 5, C: 9, D: 3, E: 12})
                got.append((nm.nr[7], sim.memory[syms['V_SPD']] if entry == 't_speed' else 0, stray))
            if got[0] != got[1] or got[1][2] or got[1][0] != speed:
                bad.append('%s at speed %d: NextModel %r, SpeedPorts %r!' % (entry, speed, got[0], got[1]))
    sp = SpeedPorts({7: 1})
    if sp.write(0x243B, 0x1E) or sp.write(0x253B, 3) or sp.read(0x253B) is not None or sp.nr[7] != 1:
        bad.append('SpeedPorts answers for another register!')
    return bad


def _t_repay(code, syms, cap=0xBFFF):
    """hlib_debt_repay: the part of the game's delay to skip = min(debt, delay), the debt less it; hlib_debt_add
    capped at HLIB_PACE_CAP."""
    c, rnd = collections.Counter(), random.Random(3)
    for _ in range(200):
        d, ln = rnd.randrange(0, 0x3000), rnd.randrange(0, 0x3000)
        sim, nm = _machine(code, 3)
        a = syms['HLIB_V_PACE'] + 4
        sim.memory[a], sim.memory[a + 1] = d & 255, d >> 8
        call(sim, syms['hlib_debt_repay'], {H: ln >> 8, L: ln & 255})
        skip = sim.registers[H] << 8 | sim.registers[L]
        c['cases'] += 1
        if skip != min(d, ln) or _pv(sim, syms, 4) != d - min(d, ln):
            c['debt not repaid from the delay!'] += 1
    for add in (0x100, 0x8000, 0xF000):
        sim, nm = _machine(code, 3)
        a = syms['HLIB_V_PACE'] + 4
        sim.memory[a], sim.memory[a + 1] = 0x10, 0x40
        call(sim, syms['hlib_debt_add'], {H: add >> 8, L: add & 255})
        c['cases'] += 1
        if _pv(sim, syms, 4) != min(0x4010 + add, cap):
            c['debt cap not kept!'] += 1
    return c


VREAD_AT = 0xC400               # the harness's HLIB_VREAD_TAB
VREAD_STACK = range(0xFEF0, 0xFF00)     # the test's stack (SP 0xFF00): the hook's own pushes, left out


def _vread_case(code, syms, variant=None):
    """A made-up build over random memory: alt-ROM bytes (0x0000, a JP at 0x0038, hook code 0x3900-0x39BF), three
    RAM sites (one at 0xFFFE: the top of memory), a tail in the printer buffer, hook RAM, the harness code, a
    removed painter (the attribute file differs; its hidden copy at 0xA000, in RAM the game never writes, holds
    the original's cells). The table and original bytes at VREAD_AT stand for a page mapped in only during the
    hook: left out of the comparison. -> (orig, built, changes, expect, table, ranges, hidden)."""
    rnd = random.Random(55)
    orig = bytearray(rnd.randrange(256) for _ in range(0x10000))
    orig[0x8000:0x8000 + len(code)] = code              # the harness code stands in for game code: no change
    image = bytearray(orig[:0x4000])
    for a in [0x0000, 0x0038, 0x0039, 0x003A] + list(range(0x3900, 0x39C0)):
        image[a] ^= 1 + rnd.randrange(255)
    sites = [(0x9100, bytes(orig[0x9100:0x9103]), b'\xCD\x00\x39'), (0x9A00, bytes(orig[0x9A00:0x9A01]), b'\xC9'),
             (0xFFFE, bytes(orig[0xFFFE:0x10000]), bytes(x ^ 0x5A for x in orig[0xFFFE:0x10000]))]
    built = bytearray(orig)
    built[:0x4000] = image
    for a, _, new in sites:
        built[a:a + len(new)] = new
    extra = {}
    for a in list(range(0x5B00, 0x5B40)) + list(range(syms['HLIB_V_VREAD'], syms['HLIB_V_VREAD'] + 4)):
        extra[a] = orig[a]                              # the tail and the hook RAM
        built[a] = rnd.randrange(256)
    expect = {}
    for i in range(768):                                # painter removed: screen cell changed, hidden copy = original
        extra[0xA000 + i] = orig[0xA000 + i]
        built[0xA000 + i] = orig[0x5800 + i]
        built[0x5800 + i] = orig[0x5800 + i] ^ 0x47
        expect[0x5800 + i] = orig[0x5800 + i]
    full = vread_changes(sites, bytes(orig[:0x4000]), bytes(image), 0, extra)
    use = vread_changes(sites, extra=extra) if variant == 'no rom' else full
    known = {a: orig[a] for a in range(0x4000)}
    table, blob, ranges = vread_build(use, VREAD_AT, [(0x5800, 768, 0xA000)], merge=16, known=known)
    table = bytearray(table)
    if variant == 'grown':                              # every range one byte longer
        for k in range(table[0]):
            o = 3 + VREAD_ENTRY * k
            n = (table[o] | table[o + 1] << 8) + 1
            table[o], table[o + 1] = n & 255, n >> 8
    built[VREAD_AT:VREAD_AT + len(table) + len(blob)] = table + blob
    hidden = range(VREAD_AT, VREAD_AT + len(table) + len(blob))
    return orig, built, full, expect, bytes(table), ranges, hidden


def _t_vread(code, syms, variant=None):
    """hlib_vread on the simulator: the original's byte at every changed address, the table's edges and 400 random
    ones; every register but A and F as on entry, F kept; one T and M1 count (vread_cost) for every address; the
    Python model over all 64K; vread_verify. variant: a broken table ('no rom', 'grown') for the controls."""
    c = collections.Counter()
    orig, built, changes, expect, data, ranges, hidden = _vread_case(code, syms, variant)
    skip = set(VREAD_STACK) | set(hidden)
    sim, _ = _machine(b'', data={0: bytes(built)})
    rg, rnd = sim.registers, random.Random(56)
    want_t, want_m1 = vread_cost(data[0])
    times = set()

    def read(a):
        regs = {i: rnd.randrange(256) for i in (F, B, C, D, E, 8, 9, 10, 11, I)}     # 8-11: IX, IY
        regs.update({H: a >> 8, L: a & 255, A: rnd.randrange(256), R: rnd.randrange(256), SP: 0xFF00})
        for i, v in regs.items():
            rg[i] = v
        before = [rg[i] for i in CMP if i != A]
        t0 = rg[T]
        call(sim, syms['hlib_vread'])
        times.add((rg[T] - t0, r_span(regs[R], rg[R])))
        if [rg[i] for i in CMP if i != A] != before:
            c['registers other than A changed!'] += 1
        return rg[A]
    probes = [a for a in (rnd.randrange(0x10000) for _ in range(400)) if a not in skip]
    vc = vread_verify(read, {a: v for a, v in changes.items() if a not in skip}, lambda a: built[a],
                      expect, ranges, probes)
    c.update(vc)
    c['timings'] = len(times)
    if times != {(want_t, want_m1 % 128)}:
        c['time or M1 count depends on the address (or is not vread_cost)!'] += 1
    model = sum(vread_lookup(data, a, lambda x: built[x]) != orig[a] for a in range(0x10000) if a not in skip)
    if model:
        c['model reads not the original!'] += model
    c['ranges'] = len(ranges)
    return c


def _t_vread_rules():
    """vread_build refuses overlaps, sources equal to the start and RAM gaps merged; an empty table reads live."""
    bad = []
    for kw in ({'changes': {0x5800: 1}, 'live': [(0x5800, 768, 0xA000)]}, {'changes': {}, 'live': [(0x9000, 4, 0x9000)]}):
        try:
            vread_build(kw['changes'], 0xC400, kw['live'])
            bad.append('vread_build took %r!' % kw)
        except ValueError:
            pass
    if vread_ranges({0x9000: 1, 0x9004: 2}, merge=8) != [(0x9000, b'\x01'), (0x9004, b'\x02')]:
        bad.append('vread_ranges merged a RAM gap!')
    if vread_ranges({0x10: 1, 0x13: 2}, 8, {0x11: 7, 0x12: 8}) != [(0x10, b'\x01\x07\x08\x02')]:
        bad.append('vread_ranges did not merge a known gap!')
    data, blob, _ = vread_build({}, 0xC400)
    if data != b'\x00' or blob or vread_lookup(data, 0x1234, lambda a: a & 255) != 0x34:
        bad.append('an empty table does not read the live byte!')
    return bad


def selfcheck():
    """-> [(name, failures)]: the unit tests, then each negative control must be caught."""
    out = []
    code, syms = _build()
    rc = _t_r(code, syms)
    out.append(('hooklib R kept: %d random hooks against the original, R and every register' % rc['cases'],
                [k for k in rc if k.endswith('!')]))
    ic_, sy_ = assemble(R_HARNESS)
    ri = _t_r_isr(ic_, sy_)
    out.append(('hooklib R kept with interrupts on (hlib_r_isr): %d cases, an interrupt at every instruction of a hook' % ri['cases'],
                [k for k in ri if k.endswith('!')]))
    out.append(('hooklib R with interrupts on: %d broken forms caught, and the pair without hlib_r_isr' % len(R_BROKEN),
                _t_r_broken(ic_, sy_) + ([] if any(k.endswith('!') for k in _t_r_isr(*assemble(R_HARNESS, ('NO_ISR',)), wrapped=False, quick=True))
                                         else ['the pair alone passes'])))
    out += long_selfcheck()
    out.append(('hooklib new-engine rules: %d planted cases' % len(_NEW_CASES), new_engine_selfcheck()))
    mc, rows = _t_matrix(code, syms)
    out.append(('hooklib every-site matrix: %d hooks x 4 incoming clocks, exit = incoming, results equal' % (
        mc['cases'] // 4), [k for k in mc if k.endswith('!')]))
    for slow, name in ((None, 'at 28 MHz'), ('PACE_SLOWWAIT', 'at the caller\'s clock')):
        cc, sy = _build_def(slow)
        pc = _t_pace(cc, sy)
        out.append(('hooklib pace limiter, wait %s: %d windows (4 clocks, 28 MHz factor 8 / 6.4) within 2 lines '
                    '(worst %.2f); %d runs of 6 plot + blit cycles with debt and carry within 0.5%% (worst %.2f%%)' % (
                        name, pc['windows'], pc['worst window, lines x100'] / 100.0, pc['debt runs'],
                        pc['worst debt run, % x100'] / 100.0),
                    [k for k in pc if k.endswith('!')]))
    kc = _t_k(code, syms)
    out.append(('hooklib pace limiter, game-routine windows (x K): %d windows (2 factors, 4 clocks, 16 phases) '
                'within K / 16 + 2 lines, means within 2%% (worst %.2f%%)' % (kc['windows'], kc['worst mean, % x100'] / 100.0),
                [k for k in kc if k.endswith('!')]))
    out.append(('hooklib NextModel(rom=): a hook that keeps a variable in its own ROM is counted, one in RAM is not', _t_rom()))
    out.append(('hooklib NextModel: no engine\'s model keeps something else under a name it sets', _t_names()))
    nc2 = _t_nest(code, syms)
    out.append(('hooklib pace limiter, nested hooks left out of a K window, into the debt: %d windows (2 factors, 4 '
                'clocks, nested 0 / 37 / 75 lines, 16 phases), time less debt unchanged by the nested length (worst %.2f '
                'lines); %d with no window: debt windows' % (nc2['windows'], nc2['worst shift, lines x100'] / 100.0,
                                                               nc2['cases']), [k for k in nc2 if k.endswith('!')]))
    hc = _t_hold(code, syms)
    out.append(('hooklib pace limiter, interrupt time left out: %d windows / debt windows with a 30-line handler, '
                'also inside a reading' % hc['cases'], [k for k in hc if k.endswith('!')]))
    for cap, (cd, sy) in ((0xBFFF, (code, syms)), (0x1000, assemble(HARNESS, ('HLIB_PACE_CAP=0x1000',)))):
        rp = _t_repay(cd, sy, cap)
        out.append(('hooklib pace limiter, debt repaid from the game\'s delay + cap 0x%04X: %d cases' % (cap, rp['cases']),
                    [k for k in rp if k.endswith('!')]))
    nc = _t_nolines(code, syms)
    out.append(('hooklib pace limiter: no line counter -> gives up, no hang', [k for k in nc if k.endswith('!')]))
    out.append(('hooklib NextModel: a 4-bit sprite shows half its slot; an upload into the other half is no shown-pattern upload',
                _t_halves()))
    wc = _t_wrap(code, syms)
    out.append(('hooklib pace limiter across frame wraps: %d waits of 700 lines (16 start phases, 4 clocks, 48K / 128K / '
                '60 Hz timing, plain and interrupted), frame length kept' % wc['waits'], [k for k in wc if k.endswith('!')]))
    for form, (cd, sy) in (('256 x OUTI', (code, syms)), ('OTIR', assemble(HARNESS, ('HLIB_PC_OTIR',)))):
        cc = _t_cache(cd, sy)
        out.append(('hooklib content cache (%s): rules (miss, hit, mutable invalidates, hide keeps, inval, reset) + '
                    '600 random uploads, %d hits / %d uploads' % (form, cc['random hits'], cc['random uploads']),
                    [k for k in cc if k.endswith('!')]))
    for form, (cd, sy) in (('nibble', (code, syms)), ('byte', assemble(HARNESS, ('HLIB_DRAW_BYTES',)))):
        dc = _t_draw(cd, sy, form)
        out.append(('hooklib drawing through the %s table: %d images = the pixel-by-pixel reference, %.1f T a pattern byte (limit '
                    '%.0f); %d free-slot searches' % (form, dc['cases'], dc['T a byte x10'] / 10.0, DRAW_T[form], dc['searches']),
                    [k for k in dc if k.endswith('!')]))
    lt = _t_late(*assemble(LATE_HARNESS))
    lt1 = _t_late(*assemble(LATE_HARNESS, ('IM1',)), im=1)
    out.append(('hooklib interrupt held off (hlib_late_take): %d cases, %d with the pulse inside the window, IM 1 and IM 2: taken once at the '
                'exit, registers and stack kept' % (lt['cases'] + lt1['cases'], lt['held'] + lt1['held']),
                [k for x in (lt, lt1) for k in x if k.endswith('!')] + ([] if lt['held'] > 20 else ['too few held cases!'])))
    rate = assemble(LATE_HARNESS, ('RATE',))                # HLIB_V_LINES: the picture rate asked at every look
    lr = [_t_late(*rate, hz=hz) for hz in (50, 60)]
    out.append(('hooklib interrupt held off with HLIB_V_LINES: %d cases at 50 Hz, %d at 60 Hz (line 224 of 264): taken once, registers and '
                'stack kept' % tuple(x['cases'] for x in lr),
                [k for x in lr for k in x if k.endswith('!')] + ([] if min(x['held'] for x in lr) > 20 else ['too few held cases!'])))
    fixed = _t_late(*assemble(LATE_HARNESS), hz=60)
    out.append(('hooklib interrupt held off negative: at 60 Hz the library without HLIB_V_LINES is caught',
                [] if fixed['a held interrupt not taken once (IM 2)!'] else ['an interrupt lost at 60 Hz not seen!']))
    lost = _t_late(*assemble(LATE_HARNESS, ('NO_TAKE',)))
    out.append(('hooklib interrupt held off negative: a hook that does not take it is caught',
                [] if lost['a held interrupt not taken once (IM 2)!'] else ['a lost interrupt not seen!']))
    out.append(('hooklib SpeedPorts: the speed latch in an engine\'s own model answered as NextModel does (3 forms x 4 clocks)',
                _t_speed_ports(code, syms)))
    ic = _t_iff(code, syms)
    out.append(('hooklib interrupt state: %d cases (IFF on / off, an interrupt during the first LD A,I) caller\'s IFF '
                'back; line read with interrupts off %d T at 28 MHz (< 256)' % (ic['cases'], ic['window T']),
                [k for k in ic if k.endswith('!')]))
    fixed_code, fixed_syms = assemble(HARNESS, ('HLIB_IFF_FIXED_R',))
    fixed = _t_iff_fixed(fixed_code, fixed_syms)
    out.append(('hooklib fixed-R IFF: %d captures, six M1s for both paths including the interrupted read'
                % fixed['fixed cases'], [k for k in fixed if k.endswith('!')]))
    unpadded = _t_iff_fixed(code, syms)
    out.append(('hooklib fixed-R IFF negative: omitted padding detected',
                [] if unpadded['IFF capture M1 count differs!'] else ['unpadded IFF read not caught!']))
    au = iff_audit()
    once = ['%s:%d' % (f, n) for f, n, _, v in au if v in ('once', 'pair') and not f.endswith('hlib_selftest.asm')]
    out.append(('hooklib IFF audit: %d LD A,I / LD A,R in asm/ (%d read twice, %d values, %d exempt with a reason), '
                'none trusted after one read; %d made-up cases'
                % (len(au), sum(v == 'twice' for *_, v in au), sum(v == 'value' for *_, v in au),
                   sum(v == 'exempt' for *_, v in au), len(_IFF_AUDIT_CASES)),
                ['IFF read once: %s!' % x for x in once] + _t_iff_audit_rules()))
    title, sbad = speed_audit_check()
    out.append((title, sbad + _t_speed_audit_rules()))
    li = line_isr_cases(code, syms)
    out.append(('hooklib line read under a selection-moving ISR (C7): hlib_line_di exact %s; hlib_line %s'
                % (li.get('hlib_line_di'), li.get('hlib_line')),
                ([] if all(v == 0x1A5 for v in li.get('hlib_line_di', [0])) else ['hlib_line_di read a moved selection!'])
                + ([] if li.get('hlib_line', [0x1A5])[1] != 0x1A5 else ['hlib_line no longer shows the gap: revise C7 note!'])))
    good = hide_cases([0, 1], {0x100: 'room'}, lambda pc, st, sp: ([], set()))
    broken = hide_cases([0, 1], {0x100: 'room'}, lambda pc, st, sp: ([], {5}))
    out.append(('hooklib hide_cases: %d cases (2 states x 4 speeds), a hook leaving sprite 5 shown caught (%d)'
                % (good['room hook ok'], broken['room hook FAIL!']),
                [] if good['room hook ok'] == 8 and not good['room hook FAIL!'] and broken['room hook FAIL!'] == 8
                else ['hide_cases does not tell a hiding hook from a leaking one!']))
    out.append(('hooklib every-site matrix, a pace window: the opener goes on at 28 MHz, the window\'s end hands the clock back',
                _t_windows()))
    vc = _t_vread(code, syms)
    vt, vm = vread_cost(vc['ranges'])
    out.append(('hooklib virtual read: %d patched bytes (alt ROM, sites, tail, hook RAM, hidden copy) read the original, '
                '%d hidden-copy cells, %d live bytes (range edges, random); one time and M1 count for every address '
                '(%d T, %d M1, %d ranges); the model over 64K' % (vc['patched bytes'], vc['live-range bytes'],
                                                                   vc['live bytes'], vt, vm, vc['ranges']),
                [k for k in vc if k.endswith('!')] + _t_vread_rules()))
    for variant, key in (('no rom', "patched byte reads the build's byte!"),
                         ('grown', 'byte outside the ranges is not the live byte!')):
        got = _t_vread(code, syms, variant)
        out.append(('hooklib negative control: virtual-read table %s -> "%s" (%d)' % (
            'without the alt-ROM bytes' if variant == 'no rom' else 'with every range one byte long', key, got[key]),
                    [] if got[key] else ['virtual-read table %s not caught' % variant]))
    tc = _t_commit(code, syms)
    out.append(('hooklib atomic commit: %d frames, back half only, one burst, the right images shown' % tc['frames'],
                [k for k in tc if k.endswith('!')]))
    want = {'forced 3.5 MHz exit': (lambda cd, sy: _t_matrix(cd, sy)[0], 'exit speed is not the incoming clock!'),
            'wrong R on exit': (_t_r, 'R differs!'),
            'limiter never waits': (lambda cd, sy: _t_pace(cd, sy, fast_set=(8.0,)),
                                    'hook faster than the original (limiter not waiting)!'),
            'missing cache invalidation': (_t_cache, 'stale pattern!'),
            'one pattern buffer': (_t_commit, 'upload into a shown pattern!'),
            'attributes split by uploads': (_t_commit, 'attribute writes split by uploads!'),
            'IFF read once': (_t_iff, 'interrupts left off!'),
            'interrupt time counted': (_t_hold, 'interrupt time counted in the window!'),
            'K window never waits': (_t_k, 'K window mean off by more than 2%!'),
            'debt never repaid': (_t_repay, 'debt not repaid from the delay!'),
            'nested time scaled by K': (_t_nest, 'nested hook time scaled by K!'),
            'window time before a nested hook lost': (_t_nest, 'window time before a nested hook lost!'),
            'drawing table one pixel out': (_t_draw, 'pattern is not the image!'),
            'virtual read returns the live byte': (_t_vread, "patched byte reads the build's byte!")}
    for neg, (test, key) in want.items():
        cd, sy = _build(neg)
        got = test(cd, sy)
        out.append(('hooklib negative control: %s -> "%s" (%d)' % (neg, key, got[key]),
                    [] if got[key] else ['%s not caught' % neg]))
    return out


def _build_def(define):
    if not define:
        return _build()
    return assemble(HARNESS, (define,))


if __name__ == '__main__':
    bad = 0
    for name, fails in selfcheck():
        print('%-4s %s%s' % ('OK' if not fails else 'FAIL', name, '' if not fails else ' (%s)' % fails))
        bad += len(fails)
    sys.exit(1 if bad else 0)
