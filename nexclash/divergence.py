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

A build that starts elsewhere than the snapshot on purpose (the record's start_pc: a pass redone from its beginning): the original
is started at the build's PC and SP, over its own memory, so both redo that pass. Every other register is compared as always.

The build's own run-time bytes. Bytes that differ at boot count again once the game holds the original's value there. A few
bytes the build keeps different by design while it runs (a cell the game composes with its figure graphics blanked) need a
declared range, one notes line each, passed on by the runner's B2 step or by --own:

  - Build's own bytes: 0xA-0xB: written by 0xC-0xD[, ...]; read by 0xE-0xF[, ...]: <why they differ and why that is harmless>

A declared byte stays out of the comparison for the whole run, and is watched instead, in both machines, at every instruction:
a read by code not named as a reader or a write by code not named as a writer is a FAULT with its PC; so is code run from it,
or the stack in it. (The number in a load or a sum, or the address in a jump, that game code stores into the instruction before it runs is read, not
run: name that instruction as the reader; such a number has to be stored in the same pass.) A named reader whose value then changes anything that is compared still fails. All else is compared as
before. At most OWN_CAP bytes a build in all (a cell or a line buffer, not a game's data), above the screen and outside the
system variables. `--own A-B` with no routines keeps its range too, lists who reads and writes it, and is no proof for B2.

A figure buffer. A build whose figures are sprites may leave them out of the buffer the game composes its picture in: that buffer
then differs all over, by design. One notes line each declares it, of any size:

  - Figure buffer: 0xA-0xB[, N times 0xSTEP apart]: drawn by 0xC-0xD[, ...]; copied by 0xE-0xF[, ...]: <what the build leaves out of it>

The line proves nothing: the check does, on the ORIGINAL, over this run and over the recording (--rzx, BUFFER_FRAMES at most; without one the
report says so). Every read of those bytes comes from the routines named. And what they read there goes only onto the screen or back
into the buffers (nexclash/valueflow.py follows it from instruction to instruction, off the screen again as well: a box the game copies
back from there): a compare, a flag or a count that a jump goes by, an address, a port or a store anywhere else is a FAULT, in a named
routine too, whatever the value was. In the build only those routines and the build's hooks may touch it. A read by any other code is a FAULT with its PC, so
is code run from the buffer, and a stack there but for PUSH and POP of a named routine (a picture moved through the stack). All else
is compared as before, so what a named reader does with other values may reach nothing else. The routines named span at most
FIGURE_CODE bytes in all. (N times: stores that lie at one distance, each with bytes of the game's own between them, a width or an address: those are
counts and places, no picture, and stay out of the line.) A save area for what stood under a figure, or the graphic shifted into place before it is drawn, is a buffer of its
own: declare it too. Such a build runs no plotter, so the registers a plotter leaves behind differ at the pass. Only with a figure
buffer declared, and only for A F B C D E H L IX IY and their shadows, the check asks the original whether they are dead: it runs on from the
pass with the build's values in them, and again with all their bits turned over; when both end at the next pass in the state it
reaches by itself, nothing read them, and they are counted and said, no divergence. One read of them, and they are.

One decision by the picture is let through: that of a routine the build's hook makes the picture whole for. A death that eats the man on the
screen goes on until it finds no more dots of him; the hook at its first instruction draws the figures back into the picture before:

  - Picture made whole: 0xA-0xB, with the control "<its name in the engine's verifier>": <what the hook puts back>

Only a conditional jump in 0xA-0xB is let through, no store, address, count or port. The build must have a hook at 0xA, and the engine's
verifier must count a negative control of that very name (a build that does not put the picture back, caught over the recording): the
proof that the routine then ends as the original's does is the verifier's, not this check's, and the report says so.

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

The pace is taken in a run of its own, with the ULA's waits on the clock of both machines (sk.contended_simulator: the 48K's; in the build the
Next's, at 3.5 MHz only): a hook held to the real time of a routine that copies the screen would read slow beside an original without them
(the_sentinel: 0.84 for 0.99). Only the pace comes from it: the verdict, the comparison and the passes are the run without the waits, where every
key lands where it always did. What the second run finds and the first did not is said (`WITH THE ULA'S WAITS`), not judged.

Not modelled (as pacerun, which has no contention at all): what nexclash/dma.py SimDMA does not model of the zxnDMA, 28 MHz wait states, 128K (refused). A re-sync copies the original's screen too: a build that keeps
figures off the ULA shows the original's figure pixels until its next redraw. Exit 0 PASS (no divergence, or timing only), 1 FAULT,
2 PARK (unknown), 3 no pass in the window (not measured).
"""
import argparse
import array
import collections
import copy
import glob
import hashlib
import itertools
import json
import os
import re
import sys
import tempfile

from . import codescan, dma, pacerun, valueflow

FRAME_C = pacerun.FRAME_T * 8
GAME = 0x4000                 # game memory starts here (the screen is 0x4000-0x5AFF)
SCREEN_END = 0x5B00
REGS = tuple(range(0, 13)) + tuple(range(14, 25)) + (26, 27)   # A F B C D E H L IXh IXl IYh IYl SP I R alt PC IFF IM
NAMES = {0: 'A', 1: 'F', 2: 'B', 3: 'C', 4: 'D', 5: 'E', 6: 'H', 7: 'L', 8: 'IXh', 9: 'IXl', 10: 'IYh', 11: 'IYl', 12: 'SP',
         14: 'I', 15: 'R', 16: "A'", 17: "F'", 18: "B'", 19: "C'", 20: "D'", 21: "E'", 22: "H'", 23: "L'", 24: 'PC',
         26: 'IFF', 27: 'IM'}
JUMPS = frozenset([0xC3, 0xCD] + list(range(0xC2, 0x100, 8)) + list(range(0xC4, 0x100, 8)))    # JP nn, CALL nn, JP / CALL cc,nn
LOADS = frozenset([0x01, 0x11, 0x21] + list(range(0x06, 0x40, 8)) + list(range(0xC6, 0x100, 8)))    # LD BC / DE / HL,nn, LD r,n, ADD .. CP n
BLOCK_MOVES = (0xA0, 0xA8, 0xB0, 0xB8)    # LDI LDD LDIR LDDR (after ED)
DEAD_STACK = 128             # bytes below SP not compared: dead stack, where hooks push and pop
HANDLER_MAX = 2_000_000       # instructions an interrupt routine may run (other_r)
OPEN_FRAMES = 300            # frames of the build a hook call may stay open over passes (a view drawn in one call): then unknown
STALL = 100                   # frames over the original's window (and 4 x it) before the build is said not to reach the pass
LONG = 4_000_000              # instructions (some 800 frames): a longer window (a start-up before the first pass) is replayed once, not six times
WORK = 250_000_000            # instructions traced for the classes of one check (about ten minutes); then it stops and says so
OWN_KEY = "- Build's own bytes:"    # the notes line that declares a range (declared())
WHOLE_KEY = '- Picture made whole:'  # the notes line for a routine that decides by the picture, behind a hook that puts the figures back (whole())
SCREEN_KEY = '- Screen compared:'    # the notes line that has the screen compared too (screen_too())
FIGURE_KEY = '- Figure buffer:'      # the notes line that declares a buffer the build leaves its figures out of (declared())
FIGURE_CODE = 0x1000          # bytes all routines named for the figure buffers may span together: plotters and copiers, not the game
BUFFER_FRAMES = 100_000       # frames of the recording whose reads of the figure buffers are looked at (about 120 a second in CPython)
STACK_OPS = frozenset(range(0xC1, 0x100, 16)) | frozenset(range(0xC5, 0x100, 16))     # POP rr, PUSH rr
OWN_CAP = 64                  # bytes one build may declare in all: a cell or a line buffer fits, a game's data does not
ROUTINE_CAP = 0x800           # bytes one named routine may span: a routine, not the whole program
SYSVARS = range(0x5C00, 0x5CB6)          # the 48K ROM's system variables
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TIMING, FAULT, UNKNOWN = 'timing', 'hook side effect', 'unknown'


def tap_memory(mem):
    """A copy of a list memory in a list subclass of its own, whose item access the tracer can wrap (and unwrap)."""
    cls = type('TapMem', (list,), {})
    return cls(mem)


class OwnRange:
    """A declared range of the build's own run-time bytes: lo-hi, the routines that write and read it [(first, last)], why. No
    writers and readers (None): a bare --own range, listed and not watched. figure: (drawers, copiers) of a figure buffer; both may
    read and write it (a copier may clear as it goes); times, step: so many pieces, so far apart, the first is lo-hi."""

    def __init__(self, lo, hi, writers=None, readers=None, why='', figure=None, times=1, step=0):
        self.times, self.step = times, step
        self.lo, self.hi, self.writers, self.readers, self.why, self.figure = lo, hi, writers, readers, why, figure
        if figure is not None:
            self.writers = self.readers = figure[0] + figure[1]
        self.seen = {'read': {}, 'write': {}}         # {pc: times} over both machines

    @property
    def bare(self):
        return self.writers is None

    def pieces(self):
        return [(self.lo + k * self.step, self.hi + k * self.step) for k in range(self.times)]

    def cells(self):
        return (a for x, y in self.pieces() for a in range(x, y + 1))

    def name(self):
        return '0x%04X-0x%04X' % (self.lo, self.hi) + (', %d times 0x%X apart' % (self.times, self.step) if self.times > 1 else '')

    def __str__(self):
        spans = lambda v: ', '.join('0x%04X' % a if a == b else '0x%04X-0x%04X' % (a, b) for a, b in v)
        if self.bare:
            return self.name()
        if self.figure:
            return '%s: drawn by %s; copied by %s: %s' % (self.name(), spans(self.figure[0]), spans(self.figure[1]), self.why)
        return '%s: written by %s; read by %s: %s' % (self.name(), spans(self.writers), spans(self.readers), self.why)


_ADDR = r'0x[0-9A-Fa-f]{4}(?:-0x[0-9A-Fa-f]{4})?'
_SPANS = r'(%s(?:(?:\s*,\s*|\s+and\s+)%s)*)' % (_ADDR, _ADDR)
OWN_LINE = re.compile(r'(%s)\s*:\s*written by\s+%s\s*[;,]\s*read by\s+%s\s*:\s*(.+)$' % (_ADDR, _SPANS, _SPANS))
FIGURE_LINE = re.compile(r'(%s)(?:\s*,\s*(\d+)\s+times\s+(0x[0-9A-Fa-f]+)\s+apart)?\s*:\s*drawn by\s+%s\s*[;,]\s*copied by\s+%s\s*:\s*(.+)$' % (_ADDR, _SPANS, _SPANS))


def own_range(text, bare=False, figure=False):
    """One declared range in words -> OwnRange; ValueError says what is missing. bare: A-B alone is allowed (--own). figure: the
    words of a figure buffer's line."""
    def span(t):
        a, _, b = t.partition('-')
        return int(a, 16), int(b or a, 16)
    text = text.strip()
    if bare and re.fullmatch(_ADDR, text):
        return OwnRange(*span(text))
    m = (FIGURE_LINE if figure else OWN_LINE).match(text)
    if not m and figure:
        raise ValueError('`%s 0xA-0xB[, N times 0xSTEP apart]: drawn by 0xC-0xD; copied by 0xE-0xF: <what the build leaves out>` is the form, not: %s' % (FIGURE_KEY, text))
    if not m:
        raise ValueError('`%s 0xA-0xB: written by 0xC-0xD; read by 0xE-0xF: <why>` is the form, not: %s' % (OWN_KEY, text))
    lo, hi = span(m.group(1))
    named = [[span(x) for x in re.findall(_ADDR, m.group(k))] for k in ((4, 5) if figure else (2, 3))]
    if figure:
        return OwnRange(lo, hi, why=m.group(6).strip(), figure=tuple(named), times=int(m.group(2) or 1), step=int(m.group(3) or '0', 16))
    return OwnRange(lo, hi, *named, m.group(4).strip())


def own_problems(ranges):
    """What is wrong with the declared ranges themselves -> [problem]."""
    bad, total, code = [], set(), set()
    for r in ranges:
        n = r.name()
        if r.hi < r.lo:
            bad.append('%s ends before it starts' % n)
            continue
        if r.lo < SCREEN_END:
            bad.append('%s is ROM or the screen: never the build\'s own' % n)
        if r.times < 1 or r.times > 1 and r.step <= r.hi - r.lo or r.pieces()[-1][1] > 0xFFFF:
            bad.append('%s: the pieces lie over each other or end beyond the memory' % n)
            continue
        if r.lo < SYSVARS.stop and r.hi >= SYSVARS.start and not r.figure:      # a figure buffer: the ROM that reads one there is a reader like any other
            bad.append('%s holds system variables: never the build\'s own' % n)
        mine = set(r.cells())
        if mine & total:
            bad.append('%s is declared twice' % n)
        total |= mine
        for a, b in (r.writers or []) + ((r.readers or []) if not r.figure else []):
            if r.figure and b >= a:
                code |= set(range(a, b + 1))
            if b < a or b - a >= ROUTINE_CAP:
                bad.append('%s: 0x%04X-0x%04X is no routine (at most %d bytes)' % (n, a, b, ROUTINE_CAP))
            elif any(a <= y and b >= x for x, y in r.pieces()):
                bad.append('%s: the routine 0x%04X-0x%04X covers the range itself' % (n, a, b))
        if not r.bare and len(re.findall(r'[A-Za-z]{2,}', r.why)) < 3:
            bad.append('%s: say why the bytes differ and why that is harmless' % n)
    small = sum(r.hi - r.lo + 1 for r in ranges if not r.figure and r.hi >= r.lo)
    if small > OWN_CAP:
        bad.append('%d bytes declared, at most %d a build: a cell or line buffer, not a game\'s data (a buffer the figures are left out of: `%s`)' % (
            small, OWN_CAP, FIGURE_KEY))
    if len(code) > FIGURE_CODE:
        bad.append('the routines named for the figure buffers span %d bytes, at most %d: name the plotters and copiers alone' % (len(code), FIGURE_CODE))
    return bad


def screen_too(notes):
    """True when the notes have a `- Screen compared:` line: the screen and the attributes are compared like all other memory. It
    only adds to the check."""
    return any(line.startswith(SCREEN_KEY) for line in (notes or '').splitlines())


def declared(notes):
    """The notes' `- Build's own bytes:` and `- Figure buffer:` lines -> ([OwnRange], [problems])."""
    out, bad = [], []
    for line in (notes or '').splitlines():
        for key in (OWN_KEY, FIGURE_KEY):
            if line.startswith(key):
                try:
                    out.append(own_range(line[len(key):], figure=key == FIGURE_KEY))
                except ValueError as e:
                    bad.append(str(e))
    return out, bad + own_problems(out)


WHOLE_LINE = re.compile(r'(0x[0-9A-Fa-f]{4})-(0x[0-9A-Fa-f]{4})\s*,\s*with the control\s+"([^"]{8,})"\s*:\s*(.+)$')
DECIDES = re.compile(r'^figure buffer: .*the code at 0x([0-9A-F]{4}) goes one way or another by it$')
WHOLE_CAP = 0x100             # bytes of such a routine


def whole(notes, engine=()):
    """The notes' `- Picture made whole:` lines -> ([(first, last, control, why)], [problems]). engine: the texts of the game's engine files,
    where the control's name must stand beside the count of the negative controls."""
    out, bad = [], []
    for line in (notes or '').splitlines():
        if not line.startswith(WHOLE_KEY):
            continue
        m = WHOLE_LINE.match(line[len(WHOLE_KEY):].strip())
        if not m:
            bad.append('`%s 0xA-0xB, with the control "<name>": <what the hook puts back>` is the form, not: %s' % (WHOLE_KEY, line))
            continue
        a, b, name, why = int(m.group(1), 16), int(m.group(2), 16), m.group(3), m.group(4)
        if not a <= b < a + WHOLE_CAP:
            bad.append('0x%04X-0x%04X is no short routine (at most %d bytes)' % (a, b, WHOLE_CAP))
        if len(re.findall(r'[A-Za-z]{2,}', why)) < 3:
            bad.append('0x%04X-0x%04X: say what the hook puts back' % (a, b))
        if not any(name in t.replace("\\'", "'") and 'negatives(' in t for t in engine):
            bad.append('0x%04X-0x%04X: no engine file of the game counts a negative control named "%s"' % (a, b, name))
        out.append((a, b, name, why))
    return out, bad


def engine_texts(game, root=ROOT):
    out = []
    for p in sorted(glob.glob(os.path.join(root, 'nexclash', game + '.py')) + glob.glob(os.path.join(root, 'nexclash', game + '_*.py'))):
        with open(p, encoding='utf-8') as f:
            out.append(f.read())
    return out


def hooked(om, cm, places):
    """Those of whole()'s places where the build's code differs from the original's at the first instruction"""
    o, c = om.view(), cm.view()
    return {a for a, _, _, _ in places if a >= GAME and o[a - GAME:a + 3 - GAME] != c[a - GAME:a + 3 - GAME]}


def let_through(res, places, with_hook):
    """A report without the decisions made in whole()'s places; one with no hook in the build is a fault of its own."""
    keep, seen = [], {}
    for d in res['divergences']:
        m = DECIDES.match(str(d['why'])) if d['cls'] == FAULT else None
        at = next((p for p in places if m and p[0] in with_hook and p[0] <= int(m.group(1), 16) <= p[1]), None)
        if at:
            seen.setdefault(at[0], set()).add(int(m.group(1), 16))
        else:
            keep.append(d)
    for a, _, _, _ in places:
        if a not in with_hook:
            keep.append({'pass': 0, 'frame': 0, 'cls': FAULT, 'why': '`%s 0x%04X`: the build has no hook there' % (WHOLE_KEY, a)})
    res['divergences'], res['whole'] = keep, [(a, b, name, why, sorted(seen.get(a, ()))) for a, b, name, why in places]
    res['verdict'] = verdict(res)


class OwnBytes(set):
    """The build's own bytes. keep: the declared ones, which stay whatever the game writes there. screen: the screen and the
    attributes are compared as well (screen_too()). figure: a figure buffer is among them (dead_registers()). r_free: a difference in R alone is advisory (r_unread())."""
    keep, screen, r_free, figure = frozenset(), False, False, False

    def discard(self, a):
        if a not in self.keep:
            set.discard(self, a)

    def difference_update(self, xs):
        set.difference_update(self, set(xs) - self.keep)


def own_ram(cm, root=ROOT):
    """The build's own RAM, from the build itself: a hook binary of a profile (docs/profiles, `hooks`) that lies at that game's
    `scratch.area` (docs/sites) in the build's memory at boot, in nine of ten of its non-zero bytes (tables and colours are filled
    in by the build). -> (first, last, source), the longest, or None. check() leaves it out of the comparison only while it watches
    it: Watch.ram()."""
    view, best = cm.view(), None
    for path in sorted(glob.glob(os.path.join(root, 'docs', 'profiles', '*.json'))):
        stem = os.path.basename(path)[:-5]
        try:
            with open(path, encoding='utf-8') as f:
                js = json.load(f)
            with open(os.path.join(root, 'docs', 'sites', stem + '.json'), encoding='utf-8') as f:
                site = next(x for x in json.load(f)['sites'] if x['name'] == 'scratch.area')
            lo, hooks = int(site.get('value') or site['addr'], 16), dict(js['hooks'])
        except (OSError, ValueError, KeyError, TypeError, AttributeError, StopIteration):
            continue
        for name, text in hooks.items():
            try:
                blob = bytes.fromhex(text)
            except (TypeError, ValueError):
                continue
            live = [i for i, v in enumerate(blob) if v]
            hi = lo + len(blob) - 1
            if len(live) < 16 or lo < SCREEN_END or hi > 0xFFFF or best and hi <= best[1]:      # not-address: too few bytes to tell
                continue
            if 10 * sum(view[lo - GAME + i] == blob[i] for i in live) >= 9 * len(live):
                best = lo, hi, 'the hook binary `%s` of docs/profiles/%s.json at scratch.area' % (name, stem)
    return best


class Watch:
    """Every access to the declared bytes in one machine, for the whole run. Machine.go sets pc and sp (the stack pointer
    before the instruction). faults: {(what, pc, range): text}, each once. region: (first, last) of the build's own RAM
    (own_ram()); used: the build's accesses to it."""

    def __init__(self, m, ranges, side, region=None):
        self.pc, self.sp, self.side, self.faults, self.m, self.ranges = 0, 0, side, {}, m, ranges
        self.region, self.used, self.stored = region, 0, set()          # stored: declared bytes written since the pass began
        of = dict.fromkeys(range(region[0], region[1] + 1)) if region else {}        # None: the region's
        of.update((a, r) for r in ranges for a in r.cells())
        cls, w = type(m.mem), self
        base_get, base_set = cls.__getitem__, cls.__setitem__

        def get(s, a):
            if a.__class__ is int and a in of:
                w.access('read', a, of[a]) if of[a] else w.ram('read', a)
            return base_get(s, a)

        def put(s, a, v):
            if a.__class__ is int and a in of:
                w.access('write', a, of[a]) if of[a] else w.ram('write', a)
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
        # in it: The Sentinel), or the number in a load or a sum that the game stores there before each use (Outcast), is read, not run from;
        # an instruction that starts inside them is
        operand = 1 <= a - pc <= 2 and pc < r.lo and r.readers is not None and self.m.mem[pc] in JUMPS | LOADS and any(x <= pc <= y for x, y in r.readers)
        if kind == 'read' and 0 <= a - pc < 4 and not operand:
            return self.fault('code', r, 'the code at 0x%04X runs from them' % pc)
        if kind == 'read' and operand and self.m.mem[pc] in LOADS and a not in self.stored:
            self.fault('old', r, 'the instruction at 0x%04X uses the number at 0x%04X and nothing stored it in this pass' % (pc, a))
        if (sp - 1 - a if kind == 'write' else a - sp) & 0xFFFF < 2 and not (r.figure and self.moves(pc) and self.may(r, kind, pc)):
            return self.fault('stack', r, 'the stack is there (0x%04X, at 0x%04X)' % (a, pc))
        r.seen[kind][pc] = r.seen[kind].get(pc, 0) + 1
        if kind == 'write':
            self.stored.add(a)
        if not self.may(r, kind, pc):
            self.fault(kind, r, 'the code at 0x%04X %s 0x%04X and the notes line does not name it' % (
                pc, 'reads' if kind == 'read' else 'writes', a))

    def ram(self, kind, a):
        """An access to the build's own RAM. The original: none at all. The build: its hooks; game code only by the stack pointer
        (it got there on a hook's stack: SP is compared at the passes, and the original's own stack there is a fault) or the
        read of an IM 2 vector."""
        m, pc = self.m, self.pc
        if not m.own(a):
            return
        if self.side != 'original':
            R = m.R
            if m.hook(pc) or (self.sp - 1 - a if kind == 'write' else a - self.sp) & 0xFFFF < 2 or (
                    kind == 'read' and R[27] == 2 and (a - (R[14] * 256 + 255)) & 0xFFFF < 2):
                self.used += 1
                return
        done = 'runs' if kind == 'read' and 0 <= a - pc < 4 else kind + 's'
        self.faults.setdefault(('ram ' + self.side, kind, self.region[0]), "the build's own RAM 0x%04X-0x%04X: the %s at 0x%04X %s 0x%04X" % (
            self.region + ('original\'s code' if self.side == 'original' else 'build\'s game code (no hook)', pc, done, a)))

    def may(self, r, kind, pc):
        """The code at pc is named for this access; a figure buffer is the build's hooks' to use as well."""
        named = r.readers if kind == 'read' else r.writers
        return named is None or any(x <= pc <= y for x, y in named) and (pc < GAME or self.m.own(pc)) or bool(r.figure) and self.m.hook(pc)

    def moves(self, pc):
        """The instruction at pc is a PUSH or a POP: data moved through the stack pointer, no CALL, RET or interrupt."""
        mem = self.m.mem
        return mem[pc] in STACK_OPS or mem[pc] in (0xDD, 0xFD) and mem[(pc + 1) % 65536] in (0xE1, 0xE5)

    def at_pass(self):
        sp = self.m.R[12] or 0x10000
        for r in self.ranges:
            if any(x < sp + 2 and y >= sp - DEAD_STACK for x, y in r.pieces()):
                self.pc = self.m.R[24]
                self.fault('stack', r, 'the stack pointer is 0x%04X' % (sp & 0xFFFF))


def follow(m, ranges):
    """Follow what the original reads from the figure buffers (valueflow.Flow), or None: there is none. m.flow: switched off while a window
    runs again (timing_root())."""
    src = {a for r in ranges if r.figure for a in r.cells()}
    if not src:
        return None
    flow, cls = valueflow.Flow(src), type(m.mem)
    base_get, base_set, live = cls.__getitem__, cls.__setitem__, flow.live

    def get(s, a):
        if a.__class__ is int and a in live:
            flow.read(a)
        return base_get(s, a)

    def put(s, a, v):
        if a.__class__ is int:
            flow.write(a)
        base_set(s, a, v)
    cls.__getitem__, cls.__setitem__ = get, put
    m.flow = flow.start(m.sim, lambda a: list.__getitem__(m.mem, a))
    return flow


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
        self.serving = None                          # replay: the handler of an interrupt the build took in a hook: [sp, return, R read there, ...]
        self.calls, self.ran, self.until = {}, None, None        # {a hook call's entry: (its exit, {pc: runs between them})}; the call open now:
                                                     # its runs, and (replay) its exit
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
        self.ports = pacerun.Ports(sim.tracer, self.held(0), lambda: self.cyc // 8 % pacerun.FRAME_T, st, self.mem)
        sim.set_tracer(self.ports)
        self.watch = self.flow = None                # the declared bytes' Watch; what is read from a figure buffer, followed
        self.region = None                           # the build's own RAM (own_ram()), the build's machine only
        self.trace, self.build_code = None, frozenset()   # build_code: the build's own bytes in game memory, run as hook code
        self.seen = None                             # a set: go() adds every address run (executed())
        self.r_read = None                           # where the game's own code ran LD A,R
        self.wait = sim if hasattr(sim, 'waits') else None        # a sk.contended_simulator(): the ULA's waits go on the clock
        if self.wait is not None:
            sim.mmu = st['mmu'] if st is not None else None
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
        return pc in self.build_code or not self.own(pc) or self.region is not None and self.region[0] <= pc <= self.region[1]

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

    def at_return(self, sp):
        """What an interrupt routine left: memory but the dead stack, the registers but R."""
        v = bytearray(self.view())
        for a in dead_stack(sp):
            v[a - GAME] = 0
        return bytes(v), [self.R[i] for i in REGS if i != 15]

    def other_r(self, sv, trace):
        """The rest of the interrupt routine, from its first LD A,R, with the original's own R and with every bit of it turned: [at_return()]
        of each, None when it does not come back. The machine is left as it was."""
        R, mem, ops, rp, out = self.R, self.mem, self.ops, trace.replay, []
        s, ports, unknown, reads, writer = self.save(), rp['ports'], len(trace.unknown), trace.reads, dict(trace.writer)
        for flip in (0, 0xFF):
            rp['ports'], trace.reads = collections.deque(ports), Reads()
            R[15] = s[2][15] ^ flip
            for _ in range(HANDLER_MAX):
                if R[24] == sv[1] and R[12] == sv[0]:
                    out.append(self.at_return(sv[0]))
                    break
                ops[mem[R[24]]]()
            self.restore(s)
        rp['ports'], trace.reads, trace.writer = ports, reads, writer
        del trace.unknown[unknown:]
        return out if len(out) == 2 else None

    # --- running ---
    def executed(self, frames):
        """Every address run in the next `frames` frames; the machine is put back."""
        state, r_read, self.seen = self.save(), self.r_read, set()
        self.go(-1, self.frame + frames)
        out, self.seen, self.r_read = self.seen, None, r_read
        self.restore(state)
        self.ports.hold(self.held(self.frame))
        return out

    def go(self, at, limit, trace=None, passes=1):
        """Run until PC == at (at least one instruction first) with the game's own page at its slot (pacerun.game_page: a
        hook page's code at the same address is no pass) or frame `limit`. -> True at the pass (the
        `passes`th one), False (limit)."""
        R, mem, ops, nr = self.R, self.mem, self.ops, self.nr
        self.trace, rp, n = trace, (trace.replay if trace is not None else None), 0
        w = self.watch
        if w is not None:
            w.stored.clear()
        inside = None                                   # trace: the hook call in progress: [entry, sp there, last opcode, times
                                                        # the entry had run, cyc there, n there when it is a site() (else -1)]
        lent = False                                    # the hook pushed its own address and jumped into game code: a call
        r_read, taken = False, []                       # this hook call has read R; the interrupts taken in it
        owed = None                                     # replay: an interrupt the simulator could not take yet
        frames = []                                     # hook calls an interrupt stopped, the last on top: [sp, return address, R,
                                                        # lost, exact place in the original, the call: inside .. trace.timed]
        ran = False                                     # trace: the last instruction was the hook's
        ula, late = self.wait, 0                        # late: the T a replay has waited for the ULA (its cyc stands still)
        at0 = self.cyc // 8 - R[25]                     # the replay's clock: this + R[25] + late
        prev = R[24]
        try:
            while True:
                pc = R[24]
                if w is not None:
                    w.pc, w.sp = pc, R[12]
                if rp is not None:                      # before the pass test: an interrupt can be due at the pass address itself
                    sv = trace.serving
                    if sv is not None:
                        if pc == sv[1] and R[12] == sv[0]:           # the handler is over
                            if sv[4] is not None:
                                if any(self.at_return(sv[0]) != x for x in sv[4]):
                                    trace.unknown.append('the interrupt routine does not only make noise from R: with another R it leaves another state')
                                    return False
                                R[15] = (R[15] - sv[3]) & 0x7F | R[15] & 0x80 ^ sv[3] & 0x80
                            trace.serving = None
                        elif sv[4] is None and mem[pc] == 0xED and mem[(pc + 1) % 65536] == 0x5F:
                            sv[4] = self.other_r(sv, trace)
                            if sv[4] is None:
                                trace.unknown.append('the interrupt routine with another R did not come back')
                                return False
                            sv[3] = (sv[2] - R[15]) & 0x7F | (sv[2] ^ R[15]) & 0x80
                            R[15] = sv[2]
                    key = (pc, trace.hits.get(pc, 0))
                    head = rp['ints'][0] if rp['ints'] else None
                    if type(head) is list:              # an interrupt the build took inside a hook call: by T from its entry
                        if key == head[1]:
                            trace.mark = (head[1], R[25] + late)
                        if key == head[3] or trace.mark is not None and trace.mark[0] == head[1] and R[25] + late - trace.mark[1] >= head[2]:
                            head = key
                    if head == key or owed is not None:
                        due, owed = owed if owed is not None else rp['ints'].pop(0), None
                        if R[26]:
                            sp_was = R[12]
                            if not self.sim.accept_interrupt(R, mem, prev):
                                owed = due              # right after an EI (or a prefix): it comes one instruction later
                            lost = None if owed is not None else due[4] if type(due) is list else getattr(due, 'lost', None)
                            if rp.get('noise') and lost and lost[4] is not None and trace.serving is None:
                                trace.serving = [sp_was, pc, lost[4], None, None]
                            if lost and lost[2] and rp.get('hold_r') == 'all':        # the hook gave R back without this interrupt's fetches
                                R[15] = R[15] & 0x80 | (R[15] - lost[0]) & 0x7F
                            elif lost and lost[2] and rp.get('hold_r'):
                                rp['held'].append(lost)
                        else:
                            trace.unknown.append('an interrupt point with interrupts off in the original (0x%04X)' % pc)
                        if owed is None:
                            continue
                    if trace.until == key:
                        there = rp['calls'][trace.mine][1]
                        for a in set(there) | set(trace.ran):
                            trace.hits[a] = trace.hits.get(a, 0) + there.get(a, 0) - trace.ran.get(a, 0)
                        trace.ran = trace.until = None
                    if trace.ran is None and key in rp['calls'] and key not in trace.calls:
                        trace.ran, trace.mine, trace.until = {}, key, rp['calls'][key][0]
                        trace.calls[key] = None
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
                        if w is not None:
                            w.pc = prev                     # the reads here are of the hook that ran, not of the game's code
                        called = _calls(inside[2], mem[(prev + 1) % 65536])
                        if R[12] < inside[1] and not called and _comes_back(mem, R[12], self.away):
                            lent = True                 # no CALL, but the return address on the stack is the hook's: no exit yet
                        elif R[12] >= inside[1] or not called:
                            key = (pc, trace.count(pc))
                            if not frames and trace.ran is not None:
                                if inside[0] >= GAME:                # an entry in the ROM is no place of the original's: it runs its own code there
                                    trace.calls[(inside[0], inside[3])] = (key, trace.ran)
                                trace.ran = None
                            if all(f[4] for f in frames):       # else the original's interrupt comes elsewhere: other registers
                                trace.exits[key] = (n + 1, [R[i] for i in REGS], inside[0])
                            trace.ints += [Point(key, *w) for w in trace.deferred]    # interrupts taken inside the call: the original gets them here
                            for mk in trace.timed:
                                mk[3] = key             # ... or at the latest here
                            for x in taken:
                                x[3] = key
                            trace.deferred, trace.timed, inside = [], [], None
                            r_read, taken = False, []
                        if w is not None:
                            w.pc = pc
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
                    if not in_hook and frames and mem[pc] == 0xED and rp is None:
                        op2, it = mem[(pc + 1) % 65536], frames[0][3]           # the handler of an interrupt a hook call was stopped by
                        if op2 == 0x5F and it[4] is None:
                            it[4] = R[15]
                        elif op2 == 0x4F:           # LD R,A: what the hook makes of R after that is nobody's sum of fetches
                            it[5] = True
                    if in_hook and mem[pc] == 0xED:
                        op2 = mem[(pc + 1) % 65536]
                        if op2 == 0x5F:                 # LD A,R
                            r_read = True
                        elif op2 == 0x4F:               # LD R,A: what came since the hook read R is not in it
                            for x in taken:
                                x[2] = x[2] or x[1]
                    if in_hook and inside is None:
                        inside = [pc, R[12], mem[pc] if pc < GAME else None, trace.count(pc), self.cyc, n if site else -1]
                        if not frames and rp is None:
                            trace.ran = {}
                    elif in_hook:
                        inside[2], lent = mem[pc], False        # the hook's last opcode: a CALL / RST out of it calls game code
                    ran = in_hook
                    trace.hook = inside[0] if in_hook and not site else None      # a site()'s own push is the game's
                    if not in_hook:
                        trace.hits[pc] = trace.hits.get(pc, 0) + 1
                    elif pc >= GAME and self.own(pc):       # not a page of the build's at a game slot: no place the original reaches
                        trace.sites[pc] = trace.sites.get(pc, 0) + 1
                    if trace.ran is not None and (not in_hook or pc >= GAME and self.own(pc)):
                        trace.ran[pc] = trace.ran.get(pc, 0) + 1
                prev = pc
                if self.seen is not None:
                    self.seen.add(pc)
                if mem[pc] == 0x76 and R[26]:              # HALT, interrupts on: asleep until the next interrupt
                    if rp is not None:
                        R[24] = (pc + 1) % 65536
                        continue
                    self.cyc = self.next_int
                    R[24] = (pc + 1) % 65536
                else:
                    t0 = R[25]
                    if ula is not None:
                        ula.waits = 0
                        ula.clock = (0 if nr.get(7, 0) & 3 or nr.get(8, 0) & 0x40 else (self.cyc // 8 if rp is None else at0 + t0 + late) % pacerun.FRAME_T)
                    ops[mem[pc]]()
                    if rp is not None:
                        if ula is not None:
                            late += ula.waits
                        continue
                    self.cyc += (R[25] - t0) * pacerun.MULT[nr.get(7, 0) & 3]
                    if ula is not None and ula.waits:
                        self.cyc += ula.waits * 8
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
                                if not frames and trace.ran is not None:
                                    if inside[0] >= GAME:
                                        trace.calls[(inside[0], inside[3])] = (key, trace.ran)
                                    trace.ran = None
                                trace.ints += [Point(key, *x) for x in trace.deferred]
                                for mk in trace.timed:
                                    mk[3] = key
                                trace.deferred, trace.timed, inside, ran = [], [], None, False
                                r_read, taken = False, []
                            if inside is not None:
                                lost = [0, r_read, False, None, None, False]
                                taken.append(lost)
                            alt = None if ran or inside is None else (nxt, trace.count(nxt))      # in game code the hook called
                            exact = lent and not ran or inside is not None and inside[5] == n
                            if lent and not ran:     # in the game's own routine the hook runs: the original has this very place
                                trace.ints.append(Point((nxt, trace.count(nxt)), lost))
                            elif inside is None and not ran and self.away(nxt):
                                # the game's own instruction (no site: a CALL or JP it filled in itself) went into a hook that has
                                # run nothing yet: the original takes it after that instruction, not at an address it never reaches
                                trace.ints.append(['T', (pc, trace.count(pc) - 1), 1, None, None, None])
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


def dead_stack(sp):
    """The addresses below the stack pointer that are not compared. SP 0 (LD SP,0): the stack grows down from 0x10000."""
    top = max(SCREEN_END, sp or 0x10000)
    return range(max(SCREEN_END, top - DEAD_STACK), top)


def state_diff(om, cm, own, prune=None):
    """(first differing game byte or None, [register names that differ]) between two machines at a pass. prune: own bytes that
    now hold the original's value leave the set (the game wrote over the build's start-up bytes); prune is the set of gap bytes
    equal at boot, which stay the build's code until the game writes them."""
    ov, cv = bytearray(om.view()), bytearray(cm.view())
    if prune:
        own.difference_update([a for a in own if ov[a - GAME] == cv[a - GAME]])
        cm.build_code.difference_update([a for a in cm.build_code if a not in prune and ov[a - GAME] == cv[a - GAME]])
    dead = dead_stack(cm.R[12]) if om.R[12] == cm.R[12] else ()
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


def resync(om, cm, own, rm=None):
    """The original's game state into the build: memory 0x4000-0xFFFF but the build's own bytes, game-visible registers. -> [(address, the hook's,
    the original's)] of each address of hook code that the game's own code put there from an operand the build patched (own.pairs: an interrupt
    jump the set-up fills in, a pointer): no own byte (equal at boot), so the re-sync switches that hook off.
    rm: the original replayed with the build's interrupt points, at this pass. Where the screen is not compared, a screen byte in which the build
    differs from that replay is the build's own drawing (a figure it keeps off the screen) and stays: the original's figure dots put there
    would never be taken off again, and the game's next read of them would be called a side effect."""
    ov, cv = bytearray(om.view()), cm.view()
    for a in own:
        ov[a - GAME] = cv[a - GAME]
    if rm is not None and not own.screen:
        rv = rm.view()
        for i in range(SCREEN_END - GAME):
            if cv[i] != rv[i]:
                ov[i] = cv[i]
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


def dead_registers(rm, state, regs, values, at):
    """Does the original, in `state` at a pass, overwrite these registers (names) before it reads them? It runs to the next pass three times:
    as it is, with `values` (the build's) in them, with the values' bits turned over. True when it ends in the same memory (the screen too, the dead
    stack not) and registers (R too: the same instructions) each time; one it has not touched yet may still hold what was put in."""
    at_ = [i for i in REGS if NAMES[i] in regs]
    if not at_ or len(at_) != len(regs) or any(i in (12, 14, 15, 24, 26, 27) for i in at_):
        return False
    base = None
    for put in (None, [values[i] for i in at_], [values[i] ^ 0xFF for i in at_]):
        rm.restore(state)
        for i, v in zip(at_, put or ()):
            rm.R[i] = v
        if not rm.go(at, rm.frame + STALL):
            return False
        view = bytearray(rm.view())
        for a in dead_stack(rm.R[12]):
            view[a - GAME] = 0
        end = (view, regs_of(rm))
        if base is None:
            base = end
            continue
        held = {REGS.index(i): v for i, v in zip(at_, put)}
        if end[0] != base[0] or any(a != b and held.get(k) != b for k, (a, b) in enumerate(zip(base[1], end[1]))):
            return False
    return True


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
    return (i[4] if type(i) is list else getattr(i, 'lost', None)) or (0, 0, False, None, None, False)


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
    out = {'ints_build': len(tc.ints), '_work': tc.n}
    if not same:
        return dict(out, cls=UNKNOWN, why='the traced re-run of the build\'s window did not end where the run did')
    if tc.open:
        return dict(out, cls=None)
    # The proof is a replay that ends in the build's state; where it takes an interrupt that came inside a hook call only helps to
    # find it. Tried in turn: by T from the call's site; R as the hooks leave it (the fetches of an interrupt between a hook's read of
    # R and its write of R are not in it: 'exit', at each call's return only what that hook lost, as some hooks count them; 'all'); an
    # interrupt in game code the hook had CALLed at the same instruction; both
    first_try = None
    # last, each of them with the R the build's interrupt routine read in a hook (noise: the original's own is as much by chance), when
    # that routine sets no R and leaves the same with others
    noisy = [_lost(i) for i in tc.ints if _lost(i)[4] is not None]
    for hold, exact, noise in ((h, x, z) for z in ((False, True) if noisy and not any(i[5] for i in noisy) else (False,)) for h, x in (
            (None, False), ('exit', False), ('all', False), (None, True), ('exit', True), ('all', True))):
        if hold and not any(_lost(i)[2] for i in tc.ints) or exact and not any(_alt(i) for i in tc.ints):
            continue
        if first_try and (tc.n > LONG or out['_work'] > WORK):
            break
        ints = [Point(_alt(i), _lost(i)) if exact and _alt(i) else list(i) if type(i) is list else i for i in tc.ints]
        rm.restore(so)
        rp = {'ints': ints, 'ports': collections.deque(tc.ports), 'exits': {k: v[1][14] for k, v in tc.exits.items()}, 'calls': tc.calls,
              'limit': min(50 * tc.n, 2 * tc.n + 10_000_000) + 1_000_000, 'hold_r': hold, 'held': [], 'noise': noise}
        ok_r, tr = traced(rm, at, limit, rp, passes=passes)
        out['_work'] += tr.n
        first, regs = state_diff(rm, cm, own) if ok_r else (None, None)
        if ok_r and first is None and regs and own.figure:
            kept = rm.save()
            if dead_registers(rm, kept, regs, cm.R, at):
                out['dead'], regs = regs, []
            rm.restore(kept)
        if ok_r and first is None and not regs and not rp['ints']:
            out['_tc'] = tc
            if hold:
                out['held_r'] = True
            if noise:
                out['noise'] = len(noisy)
            if rm.R[15] != cm.R[15]:
                out['r_off'] = True                 # own.r_free: R alone differs from the replay's
            return dict(out, cls=TIMING, why='a same-content replay of the original with the build\'s interrupt points and inputs ends '
                        'in the build\'s state%s: only time differed' % (', R counted without the interrupts taken between a hook\'s read '
                                                                         'and its write of R (the hook gives R back as if none had come)' if hold else '')
                        + (', the interrupt routine given the R it read in the build (it leaves the same with others)' if noise else ''))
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
    if om.flow is not None:
        om.flow.on = False                                    # this window has been followed
    om.restore(so)
    try:
        ok, to = traced(om, at, limit, passes=passes)
    finally:
        if om.flow is not None:
            om.flow.on = True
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


def game_between(om, cm, gaps, frames):
    """The gap bytes (equal at boot, between patched ones) that are the game's own instructions: the original RUNS one there, within
    `frames`, and the whole instruction is the same in both at boot. Never the build's code (Wheelie: a game read between two sites
    was taken for a hook's)."""
    if not gaps:
        return set()
    o, c = (bytes(GAME) + m.view() for m in (om, cm))
    ran = om.executed(frames)
    out = set()
    for a in gaps & ran:
        n = codescan.length(o, a)
        if o[a:a + n] == c[a:a + n]:
            out.add(a)
    return out


def check(om, cm, at, frames, ranges=(), spare=None, progress=None, root_notes=8, screen=False, r_free=None, recorded=None, region=None):
    """Both machines from their start (equal game state but the build's own bytes) to `frames` of the original counted from its
    first pass, which may take LEAD_CAP frames (the start keys, an intro; seen: a 1934-frame start against a window of 1500 gave
    0 passes and PASS). The strict-window pace leaves out the stretch before that pass. r_free: why a difference in R alone is
    advisory (r_unread()). recorded: recording_reads(), judged with the figure buffers. region: own_ram(). -> report dict; 0 passes:
    UNMEASURED."""
    keep = frozenset(a for r in ranges for a in r.cells())
    if region:
        keep |= frozenset(range(region[0], region[1] + 1))
    cm.region = region and region[:2]
    own = own_bytes(om, cm, keep)
    own.keep, own.screen, own.r_free, own.figure = keep, screen, bool(r_free), any(r.figure for r in ranges)
    ov0, cv0 = om.view(), cm.view()
    own.pairs = {(cv0[b - GAME] | cv0[b + 1 - GAME] << 8, ov0[b - GAME] | ov0[b + 1 - GAME] << 8) for a in own if SCREEN_END <= a for b in (a - 1, a)
                 if GAME < b < 0xFFFF and cv0[b - GAME:b + 2 - GAME] != ov0[b - GAME:b + 2 - GAME]
                 and cv0[b - 1 - GAME] == ov0[b - 1 - GAME] in JUMPS | {0x01, 0x11, 0x21}}            # an operand: LD BC / DE / HL / IX / IY,nn, a jump
    watches = [Watch(m, ranges, side, region and region[:2]) for m, side in ((om, 'original'), (cm, 'build'))] if ranges or region else []
    flow = follow(om, ranges)
    cm.build_code = set(own) - keep                 # run as hook code while the build's: game writes and equal values end it
    same0 = {a for a in own if ov0[a - GAME] == cv0[a - GAME]}     # gap bytes equal at boot: only a game write ends them
    theirs = game_between(om, cm, same0 - keep, frames)
    own.difference_update(theirs)
    cm.build_code -= theirs
    same0 -= theirs
    first, regs = state_diff(om, cm, own)
    res = {'passes': 0, 'divergences': [], 'win_o': 0, 'win_c': 0, 'own': len(own), 'start_regs': regs, 'frames': frames,
           'first': None, 'declared': list(ranges), 'screen': screen, 'joined': 0, 'r_free': r_free, 'r_only': 0, 'r_read': None, 'unpaced': 0, 'switched': {}, 'recorded': recorded, 'dead': {}}

    if getattr(cm, 'early', False):
        res['early'] = cm.R[24], cm.R[12]

    def switched(off):
        for a, was, now in off:
            res['switched'].setdefault(a, (was, now, res['passes'], om.frame))
    early = getattr(cm, 'early', False)
    if early:
        # The build starts at another place than the snapshot on purpose (records.py start_pc: a pass redone from its beginning).
        # The original is started there too, over its own memory: PC and SP only; every other register is still compared.
        om.R[12], om.R[24] = cm.R[12], cm.R[24]
        first, regs = state_diff(om, cm, own)
    if first is not None or regs:
        switched(resync(om, cm, own))
        res['divergences'].append({'pass': 0, 'frame': 0, 'cls': UNKNOWN if regs else TIMING,
                                   'why': 'the build starts with registers %s different' % '/'.join(regs) if regs else 'start'})
    rm = spare
    roots = {}
    told = set()

    def dead(regs):
        for n in regs:
            res['dead'][n] = res['dead'].get(n, 0) + 1

    def watched(d):
        for w in watches:
            for key, why in list(w.faults.items()):
                if key not in told:                    # one line for the same fault in both machines
                    told.add(key)
                    res['divergences'].append(dict(d, cls=FAULT, why=why))
        for key, why in list(flow.faults.items()) if flow is not None else ():
            if key not in told:
                told.add(key)
                res['divergences'].append(dict(d, cls=FAULT, why='figure buffer: ' + why))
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
        why_dma = dma.not_modelled(cm.st, cm.ports.dma)
        if why_dma:
            res['dma'] = why_dma                    # a transfer that is not modelled: memory would differ for no reason
            break
        if not lead:
            pend = [om.time() - t_o + (pend[0] if pend else 0), cm.time() - t_c + (pend[1] if pend else 0), k]
        first, regs = state_diff(om, cm, own, prune=same0)
        if first is None and regs and own.figure and since is None and dead_registers(rm, om.save(), regs, cm.R, at):
            dead(regs)
            for i in REGS:                          # they are the original's again; its screen is not copied for them
                cm.R[i] = om.R[i]
            regs = []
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
        tc, res['work'] = got.pop('_tc', None), res.get('work', 0) + got.pop('_work', 0)
        res['r_only'] += bool(got.get('r_off'))
        dead(got.pop('dead', ()))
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
        switched(resync(om, cm, own, rm if got['cls'] == TIMING or 'evidence' in got else None))
        if res['work'] > WORK:
            res['divergences'].append({'pass': res['passes'], 'frame': om.frame, 'frame_build': cm.frame, 'cls': UNKNOWN, 'why':
                                       'STOPPED at pass %d: the replays of its divergences took %d instructions; nothing after it was compared' % (
                                           res['passes'], res['work'])})
            break
    paced()
    if region:
        res['region'] = {'lo': region[0], 'hi': region[1], 'source': region[2], 'build': watches[1].used,
                         'touched': any(k[0].startswith('ram ') for w in watches for k in w.faults)}
    d = {'pass': res['passes'], 'frame': om.frame, 'frame_build': cm.frame}
    lost = pacerun.rom_writes_text(cm.lost)
    if lost:
        res['divergences'].append(dict(d, cls=FAULT, why=lost))
    if r_free and res['r_read'] is not None:
        res['divergences'].append(dict(d, cls=UNKNOWN, why='R was left out as never read, and the game\'s code at 0x%04X read it' % res['r_read']))
    watched(d)
    res['divergences'] += [dict(d, cls=FAULT, why=x) for x in recording_faults(ranges, recorded)]
    if since is not None:
        res['divergences'].append(dict(d, cls=UNKNOWN, why='a hook call was open from pass %d (frame %d) to the end: nothing was compared '
                                       'after it' % tuple(since[1:3])))
    res['recur'] = sorted(((n, k) for k, n in roots.items()), key=lambda x: -x[0])[:5]
    res['ratio'] = res['win_o'] / res['win_c'] if res['win_c'] else None
    res['verdict'] = verdict(res)
    res['frames_o'], res['frames_c'] = om.frame, cm.frame
    return res


def verdict(res):
    cls = [d['cls'] for d in res['divergences']]
    return 'UNMEASURED' if res.get('dma') or not res['passes'] else 'FAULT' if FAULT in cls else 'PARK' if UNKNOWN in cls else 'PASS'


NO_PASS = ('Divergence check: NOT MEASURED: the original never ran the pass address in %d frames, so nothing was compared (not a pass). '
           'Name code the game runs once a game update, and the keys that start play (`- Pace pass:`, `- Pace start:`)')


SEVERE = {'PASS': 0, 'UNMEASURED': 1, 'PARK': 2, 'FAULT': 3}


def lines(res, horizon=None):
    out = []
    ds = res['divergences']
    by = {}
    for d in ds:
        by[d['cls']] = by.get(d['cls'], 0) + 1
    first = res.get('first') or 0
    out.append('Divergence: %d passes in %d frames of the original%s; %d divergence(s)%s; the build\'s own bytes %d'
               % (res['passes'], res['frames_o'] - first, ' from its first pass (frame %d)' % first if first else '', len(ds), ''.join(', %s %d' % kv for kv in sorted(by.items())), res['own']))
    if res.get('early'):
        out.append('  the build starts at PC 0x%04X, SP 0x%04X on purpose (not the snapshot\'s): the original was started there too' % res['early'])
    if res.get('screen'):
        out.append('  the screen and the attributes are compared as well (the notes\' `%s` line)' % SCREEN_KEY)
    if res.get('r_free'):
        out.append('  R (advisory): differed alone at %d passes, not counted: %s; none run here' % (res['r_only'], res['r_free']))
    if res.get('r_again'):
        out.append('  R compared as always: %s, but the game\'s code at 0x%04X read it here' % res['r_again'])
    if res.get('joined'):
        out.append('  %d passes inside a hook call: compared at the next pass outside one; %d passes so left out of the pace' % (
            res['joined'], res['unpaced']))
    own_ram_ = res.get('region')
    if own_ram_:
        out.append("  BUILD'S OWN RAM 0x%04X-0x%04X (%s): not compared, watched in both machines: %s (the build's accesses %d)" % (
            own_ram_['lo'], own_ram_['hi'], own_ram_['source'], 'TOUCHED BY OTHERS, see the fault below' if own_ram_['touched'] else
            'the original never read, wrote or ran a byte of it, nor the build\'s game code', own_ram_['build']))
    for r in res.get('declared') or ():
        used = '; '.join('%s %d times by %s' % (word, sum(r.seen[k].values()), ', '.join('0x%04X' % pc for pc in sorted(r.seen[k])[:12]) +
                         (' and %d more' % (len(r.seen[k]) - 12) if len(r.seen[k]) > 12 else '') or 'no code')
                         for k, word in (('write', 'written'), ('read', 'read')))
        out.append("  %s, not compared: %s%s" % ('FIGURE BUFFER' if r.figure else "BUILD'S OWN BYTES", r, ' (--own with no routines: listed, not watched, no proof for B2)' if r.bare else ''))
        out.append('    seen in both machines, traced windows again: %s' % used)
        if r.figure:
            rec = res.get('recorded')
            by = (rec['reads'].get(r.name()) or {}) if rec else {}
            out.append('    in the recording: %s' % ('NOT LOOKED AT (no recording given): its readers are proven for this run alone' if not rec else
                                                     'the first %d of %d frames%s: read by %s' % (
                                                         min(rec['frames'], rec['of']), rec['of'], ' (the replay lost it at frame %d)' % rec['desync'][0] if rec['desync'] else '',
                                                         ', '.join('0x%04X' % pc for pc in sorted(by)[:12]) + (' and %d more' % (len(by) - 12) if len(by) > 12 else '') or 'no code')))
    for a, b, name, why, pcs in res.get('whole') or ():
        out.append('  PICTURE MADE WHOLE 0x%04X-0x%04X: %s. It decides by the picture at %s; not looked at here: the engine\'s verifier proves it, with its control "%s"' % (
            a, b, why, ', '.join('0x%04X' % pc for pc in pcs) or 'no place seen (is the line needed?)', name))
    if res.get('dead'):
        out.append('  registers a plotter that did not run would have left, passes at which they differ: %s. No divergence: the original, run on from there with the build\'s '
                   'values and with other ones, overwrites them before it reads them' % ', '.join('%s %d' % kv for kv in sorted(res['dead'].items())))
    if any(r.figure for r in res.get('declared') or ()):
        out.append('  COVERED: the build was compared in these %d passes only (frames %d-%d, these keys). The recording says who reads the buffers, not what else the build '
                   'leaves different in rooms this run never reached: a byte outside the declared ranges is a fault in the first run that gets there' % (
                       res['passes'], first, res['frames_o']))
    for a, (was, now, n, f) in sorted((res.get('switched') or {}).items()):
        out.append('  A HOOK SWITCHED OFF BY THIS CHECK: the re-sync at pass %d, frame %d put the original\'s address 0x%04X over the build\'s 0x%04X (hook code) at 0x%04X: '
                   'from there on the build ran without that hook. Name the bytes: `%s 0x%04X-0x%04X: written by <the code that fills them in>; read by '
                   '<the code that uses them, for a jump the jump itself, 0x%04X-0x%04X>: <why>`' % (n, f, now, was, a, OWN_KEY, a, a + 1, a - 1, a - 1))
    loud = sum(d.get('noise', 0) for d in res['divergences'])
    if loud:
        out.append('  %d interrupt(s) in hooks read R for a noise: replayed with the R the build had there, after a proof that the routine leaves the '
                   'same state with another R; how the noise sounds is not compared' % loud)
    if res['ratio'] is not None:
        out.append('  pace over the strict windows (each from equal state): %.3f (original T / build T)' % res['ratio'])
        ula, unpaced = res.get('ula'), res.get('unpaced', 0)
        if ula and ula['used']:
            out[-1] += ", the ULA's waits counted; %.3f without them" % res['ratio_plain']
        elif ula:
            out[-1] += ", WITHOUT the ULA's waits: the run with them measured too little (%d passes)" % ula['passes']
        if unpaced * 2 > res['passes']:
            out.append('  that pace stands for %d of %d passes; in the others a hook call was open' % (max(res['passes'] - unpaced, 0), res['passes']))
        if ula and SEVERE[ula['verdict']] > SEVERE.get(res['verdict'], 0):
            out.append("  WITH THE ULA'S WAITS the same keys land elsewhere, and that run is %s: look at it, it is not in this verdict: %s" % (
                ula['verdict'], '; '.join('pass %d, frame %d: %s' % (d['pass'], d['frame'], d['why']) for d in ula['bad']) or '%d passes' % ula['passes']))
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
        out.append('Divergence check: not measured: the build uses the DMA at frame %d in a way that is not modelled (%s)'
                   % (res['frames_o'], res['dma']))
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


def run(z80, nex, at, start='', keys=None, frames=pacerun.FRAMES, ranges=(), progress=None, screen=False, survey=None, rzx=None, cache=None, places=()):
    """The check on a snapshot and a build: -> report dict (check()). ranges: the declared OwnRanges (declared()); screen:
    screen_too(); survey: the survey.json for r_unread(), by default the run folder's (FOLDER/survey, the build in FOLDER/out). rzx: the recording
    a figure buffer's readers are looked for in; cache: recording_reads()'s; places: whole()'s."""
    if survey is None:
        survey = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(nex))), 'survey', 'survey.json')
    r_free = r_unread(z80, survey)
    seen = [copy.deepcopy(r.seen) for r in ranges]
    rec = recording_reads(rzx, ranges, cache=cache) if rzx else None
    for why in (r_free, None):
        om, cm, rm = machines(z80, nex, start, keys)
        region, with_hook = own_ram(cm), hooked(om, cm, places)
        res = check(om, cm, at, frames, ranges, spare=rm, progress=progress, screen=screen, r_free=why, recorded=rec, region=region)
        if why is None or res['r_read'] is None:
            break
        for r, s in zip(ranges, seen):
            r.seen = copy.deepcopy(s)
    if r_free and why is None:
        res['r_again'] = (r_free, res['r_read'] or 0)
    let_through(res, places, with_hook)
    if res['ratio'] is not None:
        if progress:
            progress("divergence: once more with the ULA's waits, for the pace")
        om, cm, rm = machines(z80, nex, start, keys, ula=True)
        ula = check(om, cm, at, frames, copy.deepcopy(ranges), spare=rm, progress=progress, screen=screen, r_free=why, recorded=rec,
                    region=region)
        let_through(ula, places, with_hook)
        real_pace(res, ula)
    return res


def real_pace(res, ula):
    """The pace of `ula`, the same check with the ULA's waits on both clocks, into the report of the check without them. Nothing else of
    the report changes. A second run with less than half the windows' time to go by measures too little: the first one's pace stays, and is said to."""
    res['ratio_plain'], res['ula'] = res['ratio'], {k: ula[k] for k in ('verdict', 'passes', 'ratio', 'win_o', 'win_c')}
    res['ula']['bad'] = [d for d in ula['divergences'] if d['cls'] != TIMING][:3]
    res['ula']['used'] = ula['ratio'] is not None and ula['win_o'] * 2 >= res['win_o']
    if res['ula']['used']:
        res['ratio'] = ula['ratio']


def recording_reads(rzx, ranges, stop=None, cache=None):
    """Who reads the figure buffers in the recording, and where it goes (valueflow): the original replayed over it, `stop` (BUFFER_FRAMES) frames
    at most. -> dict(frames, of, desync, reads {the buffer's name: {pc: [times, first frame]}}, faults [words]), None without a figure buffer. cache: a file the result is kept in for the same
    recording and the same buffers (the routines named do not matter to it)."""
    from .simrun import play_rzx, rzx_frames
    ranges = [r for r in ranges if r.figure]
    if not ranges:
        return None
    stop = BUFFER_FRAMES if stop is None else stop
    with open(rzx, 'rb') as f:
        key = '%s %d %s' % (hashlib.md5(f.read()).hexdigest(), stop, ' '.join(sorted(r.name() for r in ranges)))
    if cache and os.path.exists(cache):
        try:
            with open(cache, encoding='utf-8') as f:
                js = json.load(f)
            if js.pop('key') == key:
                js['reads'] = {n: {int(pc): v for pc, v in t.items()} for n, t in js['reads'].items()}
                return js
        except (OSError, ValueError, KeyError, AttributeError):
            pass
    reads = {r.name(): {} for r in ranges}
    of = {a: reads[r.name()] for r in ranges for a in r.cells()}
    flow = valueflow.Flow(of)
    out = {'frames': 0, 'of': rzx_frames(rzx)[0], 'desync': None, 'reads': reads}
    at = [1]

    class H:
        read_filter = (0, flow.live)

        def on_sim(self, sim):
            mem = sim.memory
            raw = getattr(mem, 'm', None)                      # simrun's watched 48K list
            flow.start(sim, raw.__getitem__ if raw is not None else lambda a: mem.memory[a >> 14][a & 0x3FFF])

        def on_read(self, a, pc, mem):
            flow.read(a)
            t = of.get(a)
            if t is None:
                return
            if pc in t:
                t[pc][0] += 1
            else:
                t[pc] = [1, at[0]]

        def on_write(self, a, v, pc, mem):
            flow.write(a)

        def on_frame(self, n):
            at[0] = n

        def on_desync(self, frame, why):
            out['desync'] = [frame, str(why)[:120]]
    out['frames'] = play_rzx(rzx, H(), stop if stop < out['of'] else None, keep_snapshots='auto')
    out['faults'] = list(flow.faults.values())
    if cache:
        os.makedirs(os.path.dirname(cache) or '.', exist_ok=True)
        with open(cache, 'w', encoding='utf-8') as f:
            json.dump(dict(out, key=key), f)
    return out


def recording_faults(ranges, rec):
    """What recording_reads() found that a figure buffer's line does not name -> [words]."""
    out = ['figure buffer: in the recording, ' + x for x in (rec or {}).get('faults') or ()]
    for r in ranges:
        for pc, (n, frame) in sorted(((rec or {}).get('reads', {}).get(r.name()) or {}).items(), key=lambda kv: kv[1][1]):
            if not any(x <= pc <= y for x, y in r.readers):
                out.append('declared bytes %s: the code at 0x%04X reads them in the recording (%d times, first at frame %d) and the notes line does not name it' % (
                    r.name(), pc, n, frame))
    return out


def machines(z80, nex, start='', keys=None, ula=False):
    """The original and the build as Machines, keys as pacerun.measure presses them; and a spare original for replays. ula: with the ULA's
    waits on their clocks."""
    from skoolkit.simulator import Simulator
    from .sk import contended_simulator
    o, snap = pacerun.original_sim(z80)
    start = pacerun.start_keys(start)
    from .simrun import parse_keys
    after = max([(b if b is not None else a) + 1 for a, b, _ in parse_keys(start)] or [0])
    sched = pacerun.schedule(start, pacerun.KEYS.split(',') if keys is None else list(keys), after)

    def orig():
        sim = (contended_simulator() if ula else Simulator)(tap_memory(o.memory), {})
        sim.registers[:] = list(o.registers)
        return Machine(sim, None, snap.tstates, sched)
    c, st = pacerun.converted_sim(nex, snap.pc, contended=ula)
    cm = Machine(c, st, snap.tstates, sched, pacerun.default_hook_code())
    from . import nextboot
    cm.early = nextboot.own_start(nex, snap.pc) != snap.pc          # the record's start_pc: the build starts elsewhere on purpose
    return orig(), cm, orig()


# --- selfcheck: synthetic games ---
#   0x8000 loop: CALL 0x8100 (the hooked site), LD A,C : INC A : LD C,A : LD (0x9300),A, XOR A : LD (0x9301),A (the frame
#   flag), wait: CALL rng : LD A,(0x9301) : OR A : JR Z,wait : JP loop.  IM 2 (I = 0x90, table 0x9000-0x9100 of 0x91) ->
#   0x9191: PUSH AF : LD A,1 : LD (0x9301),A : POP AF : EI : RETI.  0x8100 work: LD A,(0x9302) : LD (0x9303),A : RET.
#   rng (0x8200): LD A,(0x9304) : INC A : AND 0x0F : LD (0x9304),A : LD L,A : LD H,page : LD A,(HL) : LD (0x9302),A : RET.
#   The build's hook at 0x3900 does work's job, waits (time only) and puts R right (it adds time: the wait loop stirs fewer).
#   compose: CALL 0x8300 each loop: 8 graphic bytes (0x9330, every other time the empty 0x9338) byte by byte into the cell
#   buffer 0x9320, from there by LDIR to the screen; the build's graphic is blank. 'read': the loop also reads the buffer;
#   'use': and keeps the value (0x9307); 'test': and compares it; 'back': the loop copies a screen byte into the box (0x9328), 'backtest': and compares it; 'ldir': the same with the graphic moved in by LDIR; 'move': the LDIR goes to game data (0x9340), not the screen.
#   peek: work reads the cell buffer (0x9323) and drops the value; the build's hook does not.
#   slow: work then waits slow * 3,300 T and keeps the frame flag as it finds it (0x9308): where an interrupt lands in it matters.
def _game(rng_page=0xA0, rom_read=False, attr_read=False, compose=None, low=False, slow=0, reads_r=False, two=False, again=False, noise=None, peek=False, vector=False, between=False):
    from .build import rom48
    mem = list(rom48()[:0x4000]) + [0] * 0xC000
    loop = [0xCD, 0x00, 0x81, 0x79, 0x3C, 0x4F, 0x32, 0x00, 0x93, 0xAF, 0x32, 0x01, 0x93]
    if two:
        loop[3:3] = [0xCD, 0x40, 0x81]                          # a second routine, a RET alone
        mem[0x8140] = 0xC9
    if again:
        loop[3:3] = [0xCD, 0x00, 0x81]                          # the hooked routine once more, by a CALL no hook sits on
    if rom_read:
        loop += [0x3A, 0x05, 0x00, 0x32, 0x05, 0x93]            # LD A,(0x0005) : LD (0x9305),A
    if attr_read:
        loop += [0x3A, 0x00, 0x58, 0x32, 0x06, 0x93]            # LD A,(0x5800) : LD (0x9306),A
    if between:             # LD B,B : LD A,(0x5800) : LD B,B : LD (0x9306),A: the build patches the two LD B,B, the read stays the game's
        loop += [0x40, 0x3A, 0x00, 0x58, 0x40, 0x32, 0x06, 0x93]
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
        if compose in ('read', 'use', 'ldir', 'test'):         # LD A,(0x9323) [: LD (0x9307),A / : CP 0x47 : JR Z,$+2]
            loop += [0x3A, 0x23, 0x93] + ([0xFE, 0x47, 0x28, 0x00] if compose == 'test' else [0x32, 0x07, 0x93] if compose != 'read' else [])
        if compose in ('back', 'backtest'):                    # a cell of the screen back into the box: LD A,(0x4000) : LD (0x9328),A [: CP 0x47 : JR Z,$+2]
            loop += [0x3A, 0x00, 0x40, 0x32, 0x28, 0x93] + [0xFE, 0x47, 0x28, 0x00] * (compose == 'backtest')
    if vector:                  # the first call through JP (HL): CALL 0x8180 : LD HL,0x8100 : JP (HL)
        loop[0:3] = [0xCD, 0x80, 0x81]
        mem[0x8180:0x8184] = [0x21, 0x00, 0x81, 0xE9]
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
    if noise:   # PUSH AF : PUSH BC : LD A,1 : LD (0x9301),A : LD A,R : AND 0x1F : INC A : LD B,A : DJNZ $ : ['store' LD (0x930A),A; 'bit' the
        code = [0xF5, 0xC5, 0x3E, 0x01, 0x32, 0x01, 0x93, 0xED, 0x5F, 0xE6, 0x1F, 0x3C, 0x47, 0x10, 0xFE]           # same of its bit 4 alone;
        code += {'store': [0x32, 0x0A, 0x93], 'bit': [0x3D, 0xE6, 0x10, 0x32, 0x0A, 0x93], 'set': [0x3E, 0x3F, 0xED, 0x4F]}.get(noise, [])
        code += [0xC1, 0xF1, 0xFB, 0xED, 0x4D]                    # 'set' LD A,0x3F : LD R,A] : POP BC : POP AF : EI : RETI
        mem[0x9191:0x9191 + len(code)] = code
    mem[0xA000:0xA010] = [(i * 37 + 11) & 0xFF for i in range(16)]
    if slow:                    # LD A,(0x9302) : LD (0x9303),A : PUSH BC : LD C,slow : LD B,0 : DJNZ $ : DEC C : JR NZ : POP BC : LD A,(0x9301) : LD (0x9308),A : RET
        mem[0x8106:0x8118] = [0xC5, 0x0E, slow, 0x06, 0x00, 0x10, 0xFE, 0x0D, 0x20, 0xF9, 0xC1, 0x3A, 0x01, 0x93, 0x32, 0x08, 0x93, 0xC9]
    if peek:                    # work also reads a byte of the cell buffer and drops it
        mem[0x8100:0x810A] = [0x3A, 0x23, 0x93, 0x3A, 0x02, 0x93, 0x32, 0x03, 0x93, 0xC9]
    assert mem[wait + 7] == 0x28
    return mem


def _hook(delay, rfix, clobber=False, stray=False, paint=False, long=0, borrow=False, mark=False, pre=0, left=False, into=0):
    """The hook at 0x3900: PUSH AF : LD A,R : LD (0x3A00),A : POP AF, work's two loads, a wait (B kept), [faults], then
    R = saved + rfix (bit 7 kept) with A, F, B kept, RET. long: a wait of that many 3,300 T more (over a frame: interrupts come
    inside the call). borrow: work itself runs, the hook's own address pushed and a jump. mark: it writes the game's byte 0x5820.
    borrow 'call': work is CALLed. pre: a wait of so many 3,300 T before all this."""
    h = [0xF5, 0xED, 0x5F, 0x32, 0x00, 0x3A, 0xF1, 0x3A, 0x02, 0x93, 0x32, 0x03, 0x93,
         0xC5, 0x06, delay, 0x10, 0xFE, 0xC1]
    if borrow:                                                    # PUSH HL : LD HL,back : EX (SP),HL : JP work : back:
        h[7:13] = [0xCD, 0x00, 0x81] * (2 if borrow == 'twice' else 1) if borrow in ('call', 'twice') else [0xE5, 0x21, 0x0F, 0x39, 0xE3, 0xC3, 0x00, 0x81]
    if long:                                                      # PUSH BC : LD C,long : LD B,0 : DJNZ $ : DEC C : JR NZ : POP BC (F is lost)
        h += [0xF5, 0xC5, 0x0E, long, 0x06, 0x00, 0x10, 0xFE, 0x0D, 0x20, 0xF9, 0xC1, 0xF1]
    if mark:
        h += [0xF5, 0x3E, 0x77, 0x32, 0x20, 0x58, 0xF1]           # LD A,0x77 : LD (0x5820),A
    if into:
        h += [0xF5, 0x3E, 0x77, 0x32, into & 0xFF, into >> 8, 0xF1]        # LD A,0x77 : LD (into),A
    if clobber:
        h += [0x0E, 0x55]                                         # LD C,0x55: a register the game uses
    if left:
        h += [0x16, 0x55]                                         # LD D,0x55: the composer loads DE before it reads it
    if stray:
        if stray == 'late':                                       # from the game's 6th loop on: LD A,(0x9300) : CP 6 : JR C,$+7
            h += [0xF5, 0x3A, 0x00, 0x93, 0xFE, 0x06, 0x38, 0x05, 0x3E, 0xAA, 0x32, 0x10, 0x93, 0xF1]
        else:
            h += [0xF5, 0x3E, 0xAA, 0x32, 0x10, 0x93, 0xF1]       # a write over a game byte (0x9310)
    if paint:
        h += [0xF5, 0x3E, 0x47, 0x32, 0x00, 0x58, 0xF1]           # an attribute the build paints (the game reads it)
    if pre:                                                       # over the PUSH AF before LD A,R; borrow 'call' only (no address in it)
        h[0:0] = [0xF5, 0xC5, 0x0E, pre, 0x06, 0x00, 0x10, 0xFE, 0x0D, 0x20, 0xF9, 0xC1, 0xF1]
    h += [0xF5, 0xC5, 0x3A, 0x00, 0x3A, 0x47, 0xC6, rfix & 0xFF, 0xA8, 0xE6, 0x7F, 0xA8, 0xED, 0x4F, 0xC1, 0xF1, 0xC9]
    return h


def _pair(rng_page=0xA0, rom_read=False, attr_read=False, rom_diff=False, title=False, compose=None, low=False, slow=0, reads_r=False, two=False, again=False, noise=None, peek=False, ula=False, vector=False, between=False, **hk):
    """(original Machine, build Machine, spare original) for a synthetic game and hook. isr: the interrupt routine is hooked too
    (JP 0x3980), its hook ends with a RET; 'bad': and loses B. two: a second routine with a hook that waits over a frame and hands R on with the
    interrupts' fetches in it; 'bad': one too many. ula: with the ULA's waits."""
    from skoolkit.simulator import Simulator
    from .sk import contended_simulator, rw_simulator
    if ula:
        Simulator = contended_simulator()
    regs = {'PC': 0x8E00 if title else 0x8000, 'SP': 0xFF00, 'I': 0x90, 'R': 0x23}
    rw = contended_simulator(rw=True) if ula else rw_simulator()
    mk = lambda mem, cls: cls(tap_memory(mem), dict(regs))

    def orig():
        sim = mk(_game(rng_page, rom_read, attr_read, compose, low, slow, reads_r, two, again, noise, peek, vector, between), Simulator)
        sim.registers[26], sim.registers[27] = 1, 2
        return Machine(sim, None, 0, [(0, None, [])])
    def build(rfix, rfix2=0):
        mem = _game(rng_page, rom_read, attr_read, compose, low, slow, reads_r, two, again, noise, peek, vector, between)
        if between:
            i = next(i for i in range(0x8000, 0x8100) if mem[i:i + 5] == [0x40, 0x3A, 0x00, 0x58, 0x40])
            mem[i] = mem[i + 4] = 0x00                        # NOP: the same effect, another byte
        if compose:
            mem[0x9330:0x9338] = [0] * 8                          # the figure's graphic blanked
        if vector:                  # the build fills the LD HL before a JP (HL), not a CALL's operand: the jump is no site
            mem[0x8181:0x8183] = [0x00, 0x39]
        else:
            mem[0x8001:0x8003] = [0x00, 0x39]
        h = _hook(hk.get('delay', 40), rfix, hk.get('clobber'), hk.get('stray'), hk.get('paint'), hk.get('long', 0), hk.get('borrow'), hk.get('mark'), hk.get('pre', 0), hk.get('left'), hk.get('into', 0))
        if vector:
            h[0:0] = [0x21, 0x00, 0x81]                              # LD HL,0x8100: HL as the original's at the return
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
    rfix = (delta(_game(rng_page, rom_read, attr_read, compose, slow=slow, peek=peek, vector=vector, between=between), Simulator) - delta(build(0), rw)) & 0x7F   # measured, as a verifier does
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


def _operand(stale):
    """(original, build, spare) of a game that stores its count into the OR at 0x8107 and draws with it. The build's hook at 0x3900 draws elsewhere and
    leaves store and OR out; stale: only the store, and the game keeps what the OR gives."""
    from skoolkit.simulator import Simulator
    from .sk import _rw_simulator

    def game(entry):
        m = [0] * 65536
        m[0x8000:0x8005] = [0xED, 0x5E, 0xFB, 0x18, 11]                                                          # IM 2 : EI : JR 0x8010
        m[0x8010:0x801E] = [0x76, 0x3A, 0x00, 0x93, 0x3C, 0x32, 0x00, 0x93, 0xCD, entry & 255, entry >> 8, 0xAF, 0x18, 0xF2]        # the pass
        m[0x8100:0x810D] = [0x32, 0x08, 0x81, 0x3E, 0x40, 0x00, 0x00, 0xF6, 0x00, 0x32, *((0x04, 0x93) if stale else (0x00, 0x48)), 0xC9]
        m[0x8200:0x8203] = [0xFB, 0xED, 0x4D]
        m[0x9000:0x9101] = [0x91] * 257
        m[0x9191:0x9194] = [0xC3, 0x00, 0x82]
        m[0x3900:0x3905] = [0x3E, 0x40, 0xC3, 0x07, 0x81] if stale else [0xAF, 0xC9, 0, 0, 0]
        return m
    regs = {'PC': 0x8000, 'SP': 0xFF00, 'I': 0x90, 'R': 0x23}
    orig = lambda: Machine(Simulator(tap_memory(game(0x8100)), dict(regs)), None, 0, [(0, None, [])])       # noqa: E731
    return orig(), Machine(_rw_simulator()(tap_memory(game(0x3900)), dict(regs)), None, 0, [(0, None, [])], hook_code=lambda pc, st: 0x3900 <= pc < 0x3A00), orig()


def _offscreen(hook=()):
    """(original, build, spare) of a game that draws a figure on the screen at the end of a pass and takes it off and reads the place at the
    start of the next one; its interrupt counts, the pass takes the count in B and waits most of a frame. The build draws and takes off elsewhere and waits
    in a hook it is CALLed to, so its interrupts come at other places. hook: more instructions of the hook (a side effect)."""
    from skoolkit.simulator import Simulator
    from .sk import rw_simulator

    def game(build):
        m = [0] * 65536
        at = 0x50 if build else 0x48                                                     # the figure's place, high byte
        m[0x7FFD:0x8000] = [0xED, 0x5E, 0xFB]                                            # IM 2 : EI
        m[0x8000:0x801A] = [0x3E, 0x00, 0x32, 0x00, at, 0x3A, 0x00, 0x48, 0x32, 0x00, 0x93, 0x3A, 0x02, 0x93, 0x47,
                            0xCD, 0x00, 0x39 if build else 0x81, 0x3E, 0x77, 0x32, 0x00, at, 0xC3, 0x00, 0x80]
        m[0x8100:0x8109] = [0x01, 0x00, 0x09, 0x0B, 0x78, 0xB1, 0x20, 0xFB, 0xC9]           # LD BC,0x900 : DEC BC : LD A,B : OR C : JR NZ : RET
        m[0x9000:0x9101] = [0x91] * 257
        m[0x9191:0x9194] = [0xC3, 0x00, 0x82]
        m[0x8200:0x820C] = [0xF5, 0xE5, 0x21, 0x02, 0x93, 0x34, 0xE1, 0xF1, 0xFB, 0xED, 0x4D, 0]
        h = [0xCD, 0x00, 0x81, 0x06, 200, 0x10, 0xFE, *hook, 0xC9]                       # CALL the wait : its own, B back to 0 : RET
        m[0x3900:0x3900 + len(h)] = h
        return m
    regs = {'PC': 0x7FFD, 'SP': 0xFF00, 'I': 0x90, 'R': 0x23}

    def machine(build):
        sim = (rw_simulator() if build else Simulator)(tap_memory(game(build)), dict(regs))
        return Machine(sim, None, 0, [(0, None, [])], hook_code=(lambda pc, st: 0x3900 <= pc < 0x3A00) if build else None)
    return machine(False), machine(True), machine(False)


def _selfcheck_offscreen():
    """A figure the build keeps off the screen stays off when the build is brought back to the original's state; a real side effect of the
    same hook is still found."""
    bad = []
    for name, hook, want in (('clean', (), 'PASS'), ('a game byte written', (0xF5, 0x3E, 0xAA, 0x32, 0x10, 0x93, 0xF1), 'FAULT'),
                             ('the screen byte the game reads written', (0xF5, 0x3E, 0x55, 0x32, 0x00, 0x48, 0xF1), 'FAULT')):
        om, cm, rm = _offscreen(hook)
        res = check(om, cm, 0x8000, 12, spare=rm, r_free='no read of R')
        timing = sum(d['cls'] == TIMING for d in res['divergences'])
        if res['verdict'] != want or name == 'clean' and not timing:
            bad.append('divergence selfcheck, figure off the screen, %s: %s with %d timing divergence(s), want %s' % (
                name, res['verdict'], timing, want))
    return bad


def _copies(at, src, dst, wait=0, count=3000):
    """Code at `at`: LDIR count bytes from src to dst, a wait of `wait` x 26 T, then every register as one like it leaves them (R too) : RET."""
    c = [0x21, src & 255, src >> 8, 0x11, dst & 255, dst >> 8, 0x01, count & 255, count >> 8, 0xED, 0xB0]
    if wait:
        c += [0x01, wait & 255, wait >> 8, 0x0B, 0x78, 0xB1, 0x20, 0xFB]                          # LD BC,wait : DEC BC : LD A,B : OR C : JR NZ
    return c + [0x01, 0, 0, 0x11, 0, 0, 0x21, 0, 0, 0xAF, 0x3E, 0x23, 0xED, 0x4F, 0xC9]           # BC = DE = HL = 0 : XOR A : LD A,0x23 : LD R,A : RET


def contention_cases():
    """[problems]: the ULA's waits in the pace (real_pace()). A game that moves its screen (0x4800 to 0x4000) all the time, interrupts off, and builds whose hook moves other
    memory and waits; the time to wait comes from SkoolKit's own contended simulator, not from ours. Then the Next's conditions, one by one."""
    from skoolkit.cmiosimulator import CMIOSimulator
    from skoolkit.simulator import Simulator
    from .sk import contended_simulator, rw_simulator
    bad = []

    def game(src, dst, hook=None):
        m = [0] * 65536
        m[0x8000:0x8006] = [0xCD, 0x00, 0x81, 0xC3, 0x00, 0x80]
        c = _copies(0x8100, src, dst)
        m[0x8100:0x8100 + len(c)] = c
        if hook:
            m[0x8001:0x8003] = [0x00, 0x39]
            m[0x3900:0x3900 + len(hook)] = hook
        return m
    regs = {'PC': 0x8000, 'SP': 0xFF00, 'I': 0x90, 'R': 0x23}

    def run_one(src, dst, hook, ula):
        o, b = (contended_simulator(), contended_simulator(rw=True)) if ula else (Simulator, rw_simulator())
        mk = lambda cls, mem, **k: Machine(cls(tap_memory(mem), dict(regs)), None, 0, [(0, None, [])], **k)       # noqa: E731
        res = check(mk(o, game(src, dst)), mk(b, game(src, dst, hook), hook_code=lambda pc, st: 0x3900 <= pc < 0x3A00), 0x8000, 40, spare=mk(o, game(src, dst)))
        if res['verdict'] != 'PASS' or res['passes'] < 20:
            bad.append('contention: a planted case is %s in %d passes: %s' % (res['verdict'], res['passes'], [d['why'] for d in res['divergences']][:2]))
        return res

    def ratio(src, dst, hook):
        res, before = (run_one(src, dst, hook, False) for _ in range(2))
        real_pace(res, run_one(src, dst, hook, True))
        if {k: v for k, v in res.items() if k not in ('ratio', 'ratio_plain', 'ula')} != {k: v for k, v in before.items() if k != 'ratio'}:
            bad.append("contention: the run with the ULA's waits changed more of the report than its pace")
        if not res['ula']['used'] or not any("the ULA's waits counted; %.3f without them" % res['ratio_plain'] in x for x in lines(res)):
            bad.append("contention: the report does not give both paces: %s" % [x for x in lines(res) if 'pace' in x])
        return res['ratio'] or 0, res['ratio_plain'] or 0

    def real(cls):                                          # T of 40 loops of the game that moves its screen
        s = cls(game(0x4800, 0x4000), dict(regs))
        for _ in range(40):
            s.opcodes[0xCD]()
            while s.registers[24] != 0x8000:
                s.opcodes[s.memory[s.registers[24]]]()
        return s.registers[25] / 40
    with_ula, without = real(CMIOSimulator), real(Simulator)
    held = round((with_ula - without) / 26)
    fast, slow = (0xA800, 0xA000), (0x4800, 0x4000)         # moves with nothing to wait for, and in the screen
    for name, screen, move, wait, test in (
            ('held to the real time of a screen move', slow, fast, held, lambda new, old: 0.985 <= new <= 1.015 and old < 0.96),
            ('the same held 10 % too long', slow, fast, held + round(with_ula * 0.1 / 26), lambda new, old: new < 0.96),
            ('a slow hook with no screen in it', fast, fast, round(without * 0.1 / 26), lambda new, old: new < 0.96 and abs(new - old) < 1e-9),
            ('a hook that moves the screen itself', fast, slow, 0, lambda new, old: new < old - 0.03)):
        new, old = ratio(*screen, _copies(0x3900, *move, wait))
        if not test(new, old):
            bad.append('contention, %s: pace %.4f, without the ULA\'s waits %.4f' % (name, new, old))
    # a second run that goes elsewhere: said, never the verdict; one that measured too little leaves the pace alone
    res = run_one(*slow, _copies(0x3900, *fast, held), False)
    far = dict(res, verdict='FAULT', win_o=res['win_o'] // 3, passes=3, ratio=0.5, divergences=[{'pass': 3, 'frame': 9, 'cls': FAULT, 'why': 'planted'}])
    was = res['ratio']
    real_pace(res, far)
    text = ' '.join(lines(res))
    if res['verdict'] != 'PASS' or res['ratio'] != was or 'that run is FAULT' not in text or 'planted' not in text or "WITHOUT the ULA's waits" not in text:
        bad.append('contention: a second run that lost its way: verdict %s, pace %s for %s: %s' % (res['verdict'], res['ratio'], was, text))
    # the same machines with interrupts in hooks, a hook over many frames and a planted side effect
    for name, kw, want in (('a hook over many frames', {'two': True}, 'PASS'), ('a clobbered register', {'clobber': True}, 'FAULT')):
        om, cm, rm = _pair(ula=True, **kw)
        got = check(om, cm, 0x8000, 60, spare=rm)['verdict']
        if got != want:
            bad.append("contention, %s: %s with the ULA's waits, want %s" % (name, got, want))
    # the Next: one screen move at each CPU speed, contention switched off, and the same addresses with other pages there: only the first waits
    m = game(0x4800, 0x4000)

    def took(nr, mmu=(255, 255, 10, 11, 4, 5, 0, 1)):
        c = Machine(contended_simulator(rw=True)(tap_memory(m), dict(regs)), {'nr': dict(nr), 'mmu': list(mmu)}, 0, [(0, None, [])], hook_code=lambda pc, st: False)
        c.cyc = 20000 * 8
        c.go(0x8003, 3)
        return (c.cyc - 20000 * 8) / pacerun.MULT[nr.get(7, 0) & 3]
    base = took({7: 3})
    for name, got, waits in (('3.5 MHz', took({}), True), ('7 MHz', took({7: 1}), False), ('14 MHz', took({7: 2}), False), ('NextReg 8 bit 6', took({8: 0x40}), False),
                             ('NextReg 8 as the game has it', took({8: 0x10}), True), ('pages 40 and 41 at the screen', took({}, (255, 255, 40, 41, 4, 5, 0, 1)), False)):
        if (got > base * 1.05) != waits or not waits and got != base:
            bad.append('contention on the Next, %s: %d T, 28 MHz %d T, want %s' % (name, got, base, 'waits' if waits else 'none'))
    return bad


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
    from .sk import contention_check
    bad = contention_check() + contention_cases()
    cases = [('do-nothing build (random byte stirred in the wait loop)', {}, 'PASS'),
             ('no added time', {'delay': 1}, 'PASS'),
             ('clobbered register (C)', {'clobber': True}, 'FAULT'),
             ('stray write (game counter)', {'stray': True}, 'FAULT'),
             ('R miscounted by 1 at the hook return', {'roff': 1}, 'FAULT'),
             ('random routine reads a patched byte (heartland-like)', {'rng_page': 0x80}, 'FAULT'),
             ('attribute the build paints read by the game (jet_set_willy_2-like)', {'paint': True, 'attr_read': True}, 'FAULT'),
             ('a game read between two patched bytes, of an attribute the build paints', {'paint': True, 'between': True}, 'FAULT'),
             ('a game instruction between two patched bytes, nothing painted', {'between': True}, 'PASS'),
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
        elif want == 'FAULT' and kw.get('between') and not any('the game at' in str(d['why']) for d in ds):
            bad.append('divergence selfcheck %s: the game\'s own instruction between two patched bytes was taken for the hook\'s: %s' % (name, ds[0]['why'][:160]))
        elif want == 'PASS' and res['ratio'] is not None and not 0.98 <= res['ratio'] <= 1.02:
            bad.append('divergence selfcheck %s: strict-window pace %.3f' % (name, res['ratio']))
    # the limits: a window over LONG is replayed once and its proof stands; past WORK the check stops and says so, and is no pass
    global LONG, WORK, traced
    limits, tried, real = (LONG, WORK), [0], traced
    try:
        def traced(m, at, limit, replay=None, own=None, passes=1):
            tried[0] += replay is not None
            return real(m, at, limit, replay, own=own, passes=passes)
        for most, work, kw, want, word, tries in ((limits[0], limits[1], {}, 'PASS', '', None), (1, limits[1], {}, 'PASS', '', 1),
                                                  (1, limits[1], {'roff': 1}, 'FAULT', '', 1), (limits[0], 1, {}, 'PARK', 'STOPPED at pass', None)):
            LONG, WORK, tried[0] = most, work, 0
            ms = _pair(**kw)
            res = check(ms[0], ms[1], 0x8000, 12, spare=ms[2])
            n = sum(d['cls'] is not None and not str(d['why']).startswith('STOPPED') for d in res['divergences'])
            if res['verdict'] != want or not any(word in str(d['why']) for d in res['divergences']) or tries and tried[0] > tries * n:
                bad.append('divergence selfcheck, limits %d and %d: %s, want %s with "%s", %d replays of %d windows' % (most, work, res['verdict'], want, word, tried[0], n))
    finally:
        (LONG, WORK), traced = limits, real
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
    # a number the game stores into an instruction before each use; the hook skips the store with the drawing: named with that instruction it
    # passes; not declared, another reader named, or the old number used after all: a fault
    line = '%s 0x8108-0x8108: written by 0x8100-0x8100; read by %%s: stored before every use by code the hook skips' % OWN_KEY
    for name, note, stale, want, words in (('named', line % '0x8107-0x8107', False, 'PASS', ''), ('not declared', '', False, 'FAULT', ''),
                                           ('another reader named', line % '0x8010-0x8013', False, 'FAULT', 'runs from them'),
                                           ('the old number used', line % '0x8107-0x8107', True, 'FAULT', 'nothing stored it')):
        ranges, wrong = declared(note)
        ms = _operand(stale)
        res = check(ms[0], ms[1], 0x8010, 12, ranges, spare=ms[2], r_free='no read of R')
        if wrong or res['verdict'] != want or words not in '\n'.join(lines(res)) or res['passes'] < 8:
            bad.append('divergence selfcheck, a number stored before use, %s: %s, want %s with %r (%s)' % (
                name, res['verdict'], want, words, wrong or [d['why'] for d in res['divergences']][:2]))
    # such a wrapper is entered in the ROM: no hook call the original's counts could be put right by, for it runs its own ROM there (ant_attack)
    m, tr = _wrapped()[1], Trace()
    m.go(0x8010, 5)
    m.go(0x8010, 12, tr, passes=3)
    if not any(x is not None and x[2] == 0x3900 for x in tr.exits.values()) or any(k[0] < GAME for k in tr.calls):
        bad.append('divergence selfcheck: a hook entered in the ROM noted as a call: %s; returns %s' % (sorted(tr.calls), sorted(x[2] for x in tr.exits.values())))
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
    # a hook that runs the game's routine once more than the original (navy_moves: 55 line copies for 54): an interrupt in a later run of
    # that routine is counted from the hook's return, or the replay waits for a run that never comes; a lost register is still one
    for name, kw, want in (('', {}, ('PASS',)), (', a register lost', {'clobber': True}, ('FAULT', 'PARK')), (', R miscounted by 1', {'roff': 1}, ('FAULT', 'PARK'))):
        om, cm, rm = _pair(slow=24, borrow='twice', again=True, **kw)
        res = check(om, cm, 0x8000, 8 if kw else 40, spare=rm)     # a planted fault is met in every pass and costs 8 s each time
        if res['verdict'] not in want or res['passes'] < 4 or not res['divergences']:
            bad.append('divergence selfcheck a hook that runs the game\'s routine twice%s: %s after %d passes, want %s (%s)' % (name, res['verdict'], res['passes'], want, [
                (d['cls'], d['why'][:200]) for d in res['divergences'] if d['cls'] != TIMING][:2]))
    # an interrupt routine that makes noise from R (navy_moves), in a hook that counts its fetches: no fault, and said; one that stores what
    # it read (all of it, one bit), one that sets R, and a hook that miscounts stay faults: there the build's R is not as good as any
    for name, kw, want in (('', {'noise': 'loop'}, ('PASS',)), (' and stores it', {'noise': 'store'}, ('FAULT', 'PARK')), (' and stores a bit of it', {'noise': 'bit'}, ('FAULT', 'PARK')),
                           (' and sets R', {'noise': 'set'}, ('FAULT', 'PARK')), (', the hook one fetch off', {'noise': 'loop', 'two': 'bad'}, ('FAULT', 'PARK')),
                           (', a register lost', {'noise': 'loop', 'clobber': True}, ('FAULT', 'PARK'))):
        om, cm, rm = _pair(**dict({'two': True}, **kw))
        res = check(om, cm, 0x8006, 30, spare=rm)       # right after the hook: the wait loop's own interrupt would set R alike again
        said = 'for a noise' in chr(10).join(lines(res))
        if res['verdict'] not in want or res['passes'] < 4 or want == ('PASS',) and not said:
            bad.append('divergence selfcheck an interrupt routine that reads R for a noise%s: %s after %d passes, want %s (%s)' % (name, res['verdict'], res['passes'], want, [
                (d['cls'], d['why'][:200]) for d in res['divergences'] if d['cls'] != TIMING][:2] or said))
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
                                    ('an interrupt just after the game\'s own JP into a hook', 0x8000, FRAME_C - 8 * 30, {'vector': True}, 'PASS'),
                                    ('the same, R miscounted by 1', 0x8000, FRAME_C - 8 * 30, {'vector': True, 'roff': 1}, 'FAULT'),
                                    ('the same, a register lost', 0x8000, FRAME_C - 8 * 30, {'vector': True, 'clobber': True}, 'FAULT'),
                                    ('an interrupt on the pass address', 0x8200, 5 * 64, {}, 'PASS'),
                                    ('the same, a register lost', 0x8200, 5 * 64, {'clobber': True}, 'FAULT')):
        om, cm, rm = _pair(**kw)
        cm.cyc = cyc
        res = check(om, cm, at, 3 if at == 0x8000 else 1, spare=rm)
        hard = [d['cls'] for d in res['divergences'] if d['cls'] != TIMING]
        if res['verdict'] != want or not res['divergences'] or at == 0x8000 and hard[:1] == [UNKNOWN]:     # proven in that very window
            bad.append('divergence selfcheck %s: %s, want %s (%s)' % (name, res['verdict'], want, [
                (d['cls'], d['why'][:200], (d.get('evidence') or {}).get('unused_interrupt_points')) for d in res['divergences'] if d['cls'] != TIMING][:1]))
    bad += _selfcheck_early()
    # the stack below LD SP,0: 128 bytes under 0x10000 are dead, the next one and any at another SP are not
    for sp_c, a, want in ((0, 0xFFE0, None), (0, 0xFF80, None), (0, 0xFF7F, 0xFF7F), (0xFFFE, 0xFFE0, 0xFFE0)):
        ms = _pair()
        for m in ms[:2]:                              # the synthetic game's memory is a few bytes short at its end
            list.extend(m.mem, [0] * (0x10000 - len(m.mem)))
        ms[0].R[12], ms[1].R[12], own = 0, sp_c, own_bytes(ms[0], ms[1])
        ms[1].mem[a] ^= 0xFF
        if state_diff(ms[0], ms[1], own)[0] != want:
            bad.append('divergence selfcheck: a byte at 0x%04X with SP 0 and 0x%04X: %s, want %s' % (a, sp_c, state_diff(ms[0], ms[1], own)[0], want))
    if not screen_too('- Notes\n%s the ULA stays the game\'s own\n' % SCREEN_KEY) or screen_too('- the screen compared: no line\n'):
        bad.append('divergence selfcheck: the notes\' screen line is read wrong')
    return bad + _selfcheck_r() + _selfcheck_own() + _selfcheck_own_ram() + _selfcheck_figure() + _selfcheck_offscreen() + valueflow.selfcheck()


def _selfcheck_early():
    """A build that starts one pass early: the original's snapshot stands inside the hooked routine, the build at the top of the
    pass with the same memory. It passes; a side effect of its hook is still a fault; unmarked, the start is refused."""
    bad = []
    for name, kw, early, want in (('it passes', {}, True, 'PASS'), ('a register lost', {'clobber': True}, True, 'FAULT'),
                                  ('a stray write', {'stray': True}, True, 'FAULT'), ('R miscounted by 1', {'roff': 1}, True, 'FAULT'),
                                  ('not stated as early', {}, False, 'PARK')):
        om, cm, rm = _pair(**kw)
        for m in (om, cm, rm):                        # the synthetic game's memory is a few bytes short at its end
            list.extend(m.mem, [0] * (0x10000 - len(m.mem)))
        if not om.go(0x8103, om.frame + 50):                    # in the middle of the routine the build's hook replaces
            return ['divergence selfcheck, early start: the original never reached the routine']
        start = list(om.R)
        for i in REGS:
            cm.R[i] = start[i]
        cm.R[24], cm.R[12], cm.early = 0x8000, (start[12] + 2) % 65536, early
        res = check(om, cm, 0x8000, 12, spare=rm)
        hard = [(d['cls'], d['why'][:200]) for d in res['divergences'] if d['cls'] != TIMING][:2]
        if res['verdict'] != want or not res['passes']:
            bad.append('divergence selfcheck, early start, %s: %s, want %s (%s)' % (name, res['verdict'], want, hard))
    return bad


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
                machines = lambda *a, **k: _pair(**kw, **k)       # k: run()'s second pair, with the ULA's waits
                res = run(z80, os.path.join(d, 'out', 'g.nex'), 0x8000, frames=6)
                if 'ratio_plain' not in res:
                    say('run() with %s' % kw, "no second run with the ULA's waits")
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
    for a, sp, kind, want in ((0xFFFE, 0, 'write', 1), (0xFFFF, 0, 'pass', 1), (0xFF80, 0, 'pass', 1), (0xFF70, 0, 'pass', 0), (0xFFF0, 0, 'write', 0)):
        r = own_range('0x%04X-0x%04X' % (a, a), bare=True)      # the same with LD SP,0
        w = Watch(rm, [r], 'test')
        w.pc, w.sp, was, rm.R[12] = 0x8000, sp, rm.R[12], sp
        w.at_pass() if kind == 'pass' else w.access(kind, a, r)
        rm.R[12] = was
        if len(w.faults) != want:
            say('stack %s at 0x%04X, SP 0' % (kind, a), w.faults)
    res = check(om, cm, 0x8000, 12, [own_range('0x9320-0x9327', bare=True)], spare=rm)
    if res['verdict'] != 'PASS' or 'no proof for B2' not in '\n'.join(lines(res)) or 'written' not in '\n'.join(lines(res)):
        say('--own A-B', lines(res))
    return bad


def _selfcheck_own_ram():
    """The build's own RAM, both ways: at rest it passes (and without it the same hook's write is a fault); the original that
    writes or reads it, the hook one byte beyond it and game code of the build fail. own_ram() finds it from a hook binary."""
    bad = []
    say = lambda what, got: bad.append('divergence selfcheck, own RAM: %s: %s' % (what, got))
    free = (0xB000, 0xB00F, 'planted')
    cases = [('a hook keeps its bytes in it', free, 0xB000, 'PASS', 'never read, wrote or ran'),
             ('the same, no region', None, 0xB000, 'FAULT', '0xB000'),
             ('the original writes into it', (0x9303, 0x9303, 'planted'), 0xB000, 'FAULT', "original's code at"),
             ('the original reads it', (0x9302, 0x9302, 'planted'), 0, 'FAULT', 'reads 0x9302'),
             ('the hook writes one byte beyond it', free, 0xB010, 'FAULT', '0xB010')]
    for name, region, into, want, words in cases:
        om, cm, rm = _pair(into=into)
        res = check(om, cm, 0x8000, 12, spare=rm, region=region)
        said = '\n'.join(lines(res)) + str([d.get('evidence') for d in res['divergences'] if d['cls'] != TIMING][:2])
        if res['verdict'] != want or res['passes'] < 8 or words not in said:
            say(name, '%s, want %s with %r: %s' % (res['verdict'], want, words, said))
    for name, pc, a, sp, kind, want in (('game code of the build reads it', 0x8000, 0xB000, 0xFF00, 'read', 1),
                                        ('its hook does', 0x3900, 0xB000, 0xFF00, 'read', 0),
                                        ('code in it does', 0xB005, 0xB000, 0xFF00, 'write', 0),
                                        ('game code on a hook\'s stack there', 0x8000, 0xB008, 0xB00A, 'write', 0)):
        om, cm, rm = _pair()
        cm.region = free[:2]
        w = Watch(cm, [], 'build', free[:2])
        w.pc, w.sp = pc, sp
        w.ram(kind, a)
        if len(w.faults) != want:
            say(name, w.faults)
    blob = bytes(range(1, 33))
    view = bytearray(0x10000 - GAME)
    view[0x9000 - GAME:0x9000 - GAME + len(blob)] = blob
    with tempfile.TemporaryDirectory() as tmp:
        for folder, js in (('profiles', {'game': 'A title (1983)', 'hooks': {'ram': blob.hex(), 'syms': {}}}),
                           ('sites', {'sites': [{'name': 'scratch.area', 'value': '0x9000'}]})):
            os.makedirs(os.path.join(tmp, 'docs', folder))
            with open(os.path.join(tmp, 'docs', folder, 'planted.json'), 'w', encoding='utf-8') as f:
                json.dump(js, f)
        for name, data, want in (('the binary where the site says', view, (0x9000, 0x901F)), ('not there', bytes(len(view)), None)):
            got = own_ram(type('M', (), {'view': lambda self: data})(), tmp)
            if (got and got[:2]) != want:
                say('own_ram(): ' + name, got)
    return bad


def _selfcheck_figure():
    """A figure buffer of any size, both ways: declared it passes when the original's own run proves the line; a reader that is not
    named (in the original alone, or in the recording alone), one named that neither draws nor shows, any other difference, code and a
    call's stack in it fail."""
    import tempfile
    from skoolkit.snapshot import write_snapshot
    from .rzx import write_rzx
    bad = []
    say = lambda what, got: bad.append('divergence selfcheck, figure buffer: %s: %s' % (what, got))
    good = '0x9320-0x93FF: drawn by 0x8300-0x8327; copied by 0x8300-0x8327: the figures\' graphics are blank'      # 224 bytes
    draws, shows = good.replace('drawn by', 'drawn by 0x8000-0x8040,'), good.replace('copied by', 'copied by 0x8000-0x8040,')
    for name, line, kw, want, words in (
            ('declared', good, {'compose': 'cell'}, 'PASS', ''),
            ('not declared', None, {'compose': 'cell'}, 'FAULT', 'the build changed'),
            ('a reader not named, the value dropped', good, {'compose': 'read'}, 'FAULT', 'the code at 0x8012 reads 0x9323'),
            ('a reader of the original alone, a hook stands there in the build', good, {'compose': 'cell', 'peek': True}, 'FAULT', '(in the original)'),
            ('one named that drops the value', draws, {'compose': 'read'}, 'PASS', ''),
            ('game logic named as drawing, the value kept', draws, {'compose': 'use'}, 'FAULT', 'the code at 0x8015 writes it to 0x9307'),
            ('named as copying, a compare that never meets', shows, {'compose': 'test'}, 'FAULT', 'the code at 0x8017 goes one way or another by it'),
            ('a box the game copies back from the screen (zorro)', draws, {'compose': 'back'}, 'PASS', ''),
            ('the same, and not declared so far', draws.replace('0x93FF', '0x9327'), {'compose': 'back'}, 'FAULT', 'the code at 0x8015 writes it to 0x9328'),
            ('the same box, and the game compares what it finds on the screen', draws, {'compose': 'backtest'}, 'FAULT', 'the code at 0x801A goes one way or another by it'),
            ('two pieces', good.replace('0x9320-0x93FF', '0x9320-0x9323, 2 times 0x4 apart'), {'compose': 'cell'}, 'PASS', ''),
            ('two pieces with a byte between them', good.replace('0x9320-0x93FF', '0x9320-0x9323, 2 times 0x5 apart'), {'compose': 'cell'}, 'FAULT', '0x9324'),
            ('a copy into game data', good.replace('0x93FF', '0x932F'), {'compose': 'move'}, 'FAULT', ''),
            ('another byte differs as well', good, {'compose': 'cell', 'stray': True}, 'FAULT', '0x9310'),
            ('a register lost as well', good, {'compose': 'cell', 'clobber': True}, 'FAULT', 'registers C'),
            ('a register the composer overwrites, as a plotter that did not run leaves it', good, {'compose': 'cell', 'left': True, 'at': 0x8003}, 'PASS', ''),
            ('the same with a random byte stirred', good, {'compose': 'cell', 'left': True, 'at': 0x8003, 'delay': 200}, 'PASS', ''),
            ('the same register, and no figure buffer', good.replace('0x9320-0x93FF: drawn', '0x9320-0x9327: written').replace('copied', 'read'),
             {'compose': 'cell', 'left': True, 'at': 0x8003}, 'FAULT', 'registers D'),
            ('one the game reads', good, {'compose': 'cell', 'clobber': True, 'at': 0x8003}, 'FAULT', 'registers C'),
            ('one of each', good, {'compose': 'cell', 'clobber': True, 'left': True, 'at': 0x8003}, 'FAULT', 'C'),
            ('code that runs in it', good.replace('0x9320-0x93FF', '0x8200-0x82FF'), {'compose': 'cell'}, 'FAULT', 'runs from them'),
            ('the game\'s stack in it', good.replace('0x9320-0x93FF', '0xFE00-0xFEFF'), {'compose': 'cell'}, 'FAULT', 'stack')):
        ranges, wrong = declared('%s %s' % (OWN_KEY if line and 'written by' in line else FIGURE_KEY, line) if line else 'no line')
        at = kw.pop('at', 0x8000)
        om, cm, rm = _pair(**kw)
        res = check(om, cm, at, 12, ranges, spare=rm)
        why = [d['why'] + str(d.get('evidence') or '') for d in res['divergences'] if d['cls'] != TIMING]
        said = '\n'.join(lines(res))
        if wrong or res['verdict'] != want or res['passes'] < 8 or words and not any(words in x for x in why):
            say(name, '%s, want %s with %r (%s)' % (res['verdict'], want, words, wrong or why[:2]))
        if line and want == 'PASS' and not ('FIGURE BUFFER, not compared: 0x9320-0x93' in said and 'NOT LOOKED AT' in said):
            say(name + ': not said in the report', said)
        if ('registers a plotter that did not run would have left' in said) != ('left' in kw and want == 'PASS'):
            say(name + ': the registers left', said)
    # the game decides by the picture, and a hook makes the picture whole first: only a jump inside the named routine goes through
    eng = ['runchecks.negatives(checks, out)\nN = "the box not put back"']
    note = '%s 0x%%s, with the control "%%s": the hook draws the figures back' % WHOLE_KEY
    for name, line, hook, want in (
            ('as it should be', note % ('8000-0x8040', 'the box not put back'), {0x8000}, 'PASS'), ('another routine', note % ('8100-0x8140', 'the box not put back'), {0x8100}, 'FAULT'),
            ('no hook in the build', note % ('8000-0x8040', 'the box not put back'), set(), 'FAULT')):
        places, wrong = whole(line, eng)
        for kw, still in (({'compose': 'backtest'}, want), ({'compose': 'use'}, 'FAULT')):     # a store into the game's data never goes through
            om, cm, rm = _pair(**kw)
            res = check(om, cm, 0x8000, 12, declared('%s %s' % (FIGURE_KEY, draws))[0], spare=rm)
            let_through(res, places, hook)
            if wrong or res['verdict'] != still or (want == 'PASS' and still == 'PASS') != ('decides by the picture at 0x801A' in '\n'.join(lines(res))):
                say('a picture made whole, %s, %s' % (name, kw), (res['verdict'], wrong, [d['why'] for d in res['divergences']][:2]))
    om, cm, _rm = _pair(compose='cell')
    places = [(a, a + 9, 'n', 'w') for a in (0x8000, 0x8300)]
    was = [a for a in (0x8000, 0x8300) if om.view()[a - GAME:a + 3 - GAME] != cm.view()[a - GAME:a + 3 - GAME]]
    if hooked(om, cm, places) != set(was):
        say('a hook at the place', (hooked(om, cm, places), was))
    for line, texts in ((note % ('8000-0x8040', 'the box not put back'), []), (note % ('8000-0x8040', 'another name of it'), eng), (note % ('8000-0x8200', 'the box not put back'), eng),
                        (WHOLE_KEY + ' 0x8000-0x8040: the hook draws the figures back', eng), ((note % ('8000-0x8040', 'the box not put back')).split(': the')[0] + ': yes', eng)):
        if not whole(line, texts)[1]:
            say('a picture made whole, a wrong line taken', line)
    # a byte outside the declared ranges that differs only later on (zorro: the colour cells of its stores, in rooms far into the recording): a run that ends
    # before says how far it looked, one that gets there is a fault
    for frames, want in ((3, 'PASS'), (12, 'FAULT')):
        om, cm, rm = _pair(compose='cell', stray='late')
        res = check(om, cm, 0x8000, frames, declared('%s %s' % (FIGURE_KEY, good))[0], spare=rm)
        said = '\n'.join(lines(res))
        if res['verdict'] != want or 'COVERED: the build was compared in these %d passes only' % res['passes'] not in said or want == 'FAULT' and '0x9310' not in str(res['divergences']):
            say('another byte, only later, %d frames' % frames, '%s, want %s: %s' % (res['verdict'], want, said[-600:]))
    # the registers alone: read, overwritten, never touched; the stack pointer and R never are dead
    om, cm, rm = _pair(compose='cell')
    rm.go(0x8003, 5)
    state = rm.save()
    for regs, want in ((['C'], False), (['D'], True), (['D', 'E', "B'"], True), (['D', 'C'], False), (['SP'], False), (['R'], False), (['IXh', 'R'], False), (['B'], True)):
        if dead_registers(rm, state, regs, [7] * 29, 0x8003) != want:
            say('the registers %s dead' % '/'.join(regs), not want)
    # a picture moved with PUSH and POP by a named routine is data; a return address there is the stack, and so is a PUSH of other code. A hook of
    # the build may use the buffer, the same place in the original's ROM may not
    om, cm, rm = _pair(compose='cell')
    for side, pc, op, kind, a, want in (('original', 0x8310, 0xD1, 'read', 0x9324, None), ('original', 0x8310, 0xD5, 'write', 0x9322, None),
                                        ('original', 0x8310, 0xC9, 'read', 0x9324, 'stack'), ('original', 0x8310, 0xCD, 'write', 0x9322, 'stack'),
                                        ('original', 0x8210, 0xD1, 'read', 0x9324, 'stack'), ('original', 0x3910, 0x7E, 'read', 0x9330, 'read'),
                                        ('build', 0x3910, 0x7E, 'read', 0x9330, None), ('build', 0x8210, 0x7E, 'read', 0x9330, 'read')):
        m = om if side == 'original' else cm
        r = own_range(good, figure=True)
        w, was = Watch(m, [r], side), m.mem[pc]
        m.mem[pc] = op
        w.pc, w.sp = pc, 0x9324
        w.access(kind, a, r)
        m.mem[pc] = was
        if [k[0] for k in w.faults] != ([want] if want else []):
            say('%s, opcode %02X at 0x%04X, %s' % (side, op, pc, kind), w.faults)
    # the recording: the copier alone reads the buffer; the same with a routine that does it once, late; and with that routine named, which compares
    with tempfile.TemporaryDirectory() as d:
        for late, want, says in ((0, 'PASS', ''), (1, 'FAULT', '0x8100 reads them in the recording'), (2, 'FAULT', 'in the recording, what the game reads there goes further than the picture: the code at 0x8105')):
            m = [0] * 0x10000                       # DI; loop: LD A,(0x9320) : LD (0x4000),A : DEC HL : LD A,H : OR L : CALL Z,0x8100 : JR loop
            m[0x8000:0x800F] = [0xF3, 0x3A, 0x20, 0x93, 0x32, 0x00, 0x40, 0x2B, 0x7C, 0xB5, 0xCC, 0x00, 0x81, 0x18, 0xF2]
            m[0x8100:0x8107] = [0x3A, 0x55, 0x93, 0xFE, 0x01, 0xC8, 0xC9] if late == 2 else [0x3A, 0x55, 0x93, 0xC9, 0, 0, 0]       # LD A,(0x9355) [: CP 1 : RET Z] : RET
            z80, rzx = os.path.join(d, 'g.z80'), os.path.join(d, 'g%d.rzx' % late)
            write_snapshot(z80, m[0x4000:], ['PC=32768', 'SP=65000', 'HL=%d' % (2500 if late else 65535)], ['iff=0'])
            with open(z80, 'rb') as f:
                write_rzx(rzx, [(f.read(), [(2000, [])] * 12)])
            ranges = [own_range(good.replace('copied by', 'copied by 0x8000-0x800F,' + ' 0x8100-0x8106,' * (late == 2)), figure=True)]
            kept = os.path.join(d, 'reads.json')
            rec = recording_reads(rzx, ranges, cache=kept)
            again, short = recording_reads(rzx, ranges, cache=kept), recording_reads(rzx, ranges, stop=2, cache=kept)
            om, cm, rm = _pair(compose='cell')
            res = check(om, cm, 0x8000, 12, ranges, spare=rm, recorded=rec)
            why = str([x['why'] for x in res['divergences']])
            if res['verdict'] != want or says not in why or not late and 'recording' in why \
                    or 'in the recording: the first %d of 12 frames' % min(rec['frames'], 12) not in '\n'.join(lines(res)):
                say('the recording%s' % (', a late reader' if late else ''), '%s, want %s: %s' % (res['verdict'], want, rec))
            if again != rec or rec['frames'] < 11 or short['frames'] > 3 or recording_faults(ranges, short):
                say('the recording read again, cut short', (rec, again, short))
        if recording_reads(rzx, [own_range('0x9320-0x9327', bare=True)]) is not None:
            say('a replay with no figure buffer', 'made')
    # the lines themselves: any size, system variables too (the ROM that reads one is a reader like any other); never the screen, nor
    # half the game named as its drawing code
    for name, text, words in (
            ('24 KB', good.replace('0x9320-0x93FF', '0xA000-0xFFFF'), None), ('system variables', good.replace('0x9320-0x93FF', '0x5B00-0x60FF'), None),
            ('beside 8 own bytes', good + '\n%s 0x9400-0x9407: written by 0x8300-0x8327; read by 0x8300-0x8327: the cell composer, figure graphics blanked' % OWN_KEY, None),
            ('the screen', good.replace('0x9320-0x93FF', '0x5800-0x5FFF'), 'the screen'), ('declared twice', good + '\n%s %s' % (FIGURE_KEY, good), 'declared twice'),
            ('too much code named', good.replace('drawn by', 'drawn by 0xA000-0xA7FF, 0xA800-0xAFFF,'), 'span 4136 bytes'),
            ('one routine too long', good.replace('drawn by', 'drawn by 0xA000-0xA800,'), 'is no routine'),
            ('the routine covers it', good.replace('drawn by', 'drawn by 0x9300-0x9330,'), 'covers the range itself'),
            ('pieces over each other', good.replace('0x9320-0x93FF', '0x9320-0x932F, 3 times 0x8 apart'), 'lie over each other'),
            ('pieces beyond the memory', good.replace('0x9320-0x93FF', '0xF000-0xF0FF, 20 times 0x100 apart'), 'beyond the memory'),
            ('no copier', good.replace('; copied by 0x8300-0x8327', ''), 'is the form'), ('no reason', good[:good.rindex(':')] + ': ok', 'say why')):
        got, wrong = declared('%s %s' % (FIGURE_KEY, text))
        if (words is None) != (not wrong) or words and not any(words in x for x in wrong) or words is None and not got[0].figure:
            say('the line, ' + name, wrong)
    if [[str(r) for r in declared('%s %s' % (FIGURE_KEY, x))[0]] for x in (good, good.replace('0x93FF', '0x9327, 3 times 0x20 apart'))] != [[good], [
            good.replace('0x93FF', '0x9327, 3 times 0x20 apart')]]:
        say('the line in words', declared('%s %s' % (FIGURE_KEY, good))[0])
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
    ap.add_argument('--figure', action='append', default=[], help='a buffer the build leaves its figures out of (repeatable): "0xA-0xB: drawn by 0xC-0xD; copied by 0xE-0xF: what"')
    ap.add_argument('--notes', help='the game\'s notes: their `%s` lines (the engine\'s files beside them in nexclash/)' % WHOLE_KEY)
    ap.add_argument('--screen', action='store_true', help='compare the screen and the attributes too (the notes\' `%s` line)' % SCREEN_KEY)
    ap.add_argument('--survey', help='the survey.json that may say the game never reads R (default: ../survey of the build\'s folder)')
    ap.add_argument('--verified', type=int, help='frames the verify covers (prints the verify horizon with --rzx)')
    ap.add_argument('--rzx', help='the recording: its frame count, for the verify horizon; who reads a figure buffer in it')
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
        ranges = [own_range(t, bare=True) for t in a.own] + [own_range(t, figure=True) for t in a.figure]
    except ValueError as e:
        ap.error('--own / --figure: %s' % e)
    if own_problems(ranges):
        ap.error('--own / --figure: ' + '; '.join(own_problems(ranges)))
    places = ()
    if a.notes:
        with open(a.notes, encoding='utf-8') as f:
            places, wrong = whole(f.read(), engine_texts(os.path.splitext(os.path.basename(a.notes))[0]))
        if wrong:
            ap.error('; '.join(wrong))
    try:
        res = run(a.z80, a.nex, a.at, a.start, a.keys.split(',') if a.keys else None, a.frames, ranges,
                  progress=lambda s: print(s, flush=True), screen=a.screen, survey=a.survey, rzx=a.rzx, places=places)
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
