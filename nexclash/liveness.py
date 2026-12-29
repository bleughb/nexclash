"""Which registers does a game still read behind an address? Read from the CODE, not only from what a recording runs.

    python -m nexclash.liveness GAME ADDRESS...      GAME: a recording (.rzx), a snapshot, or a game with a recording in $NEXCLASH_RECORDINGS
    python -m nexclash.liveness GAME --compare       every place the recording runs against the answers (a read called DEAD: a fault of this file)
    python -m nexclash.liveness --selfcheck

For a hook's return address each register and flag gets one of three answers:
    DEAD      every path from there writes it before anything reads it
    LIVE      a path of the code reads it first: the address of the read, and the way there (maybe one that play never takes)
    UNKNOWN   a path leaves what can be followed: the address, and why. In doubt it is always this.

How: the value in the register at the address is followed, one place at a time, through every branch. EX, EXX and EX AF,AF' move it; PUSH leaves a
copy on the stack, POP brings that back; any other use is a read (also INC B, or a copy LD C,B; LDI only counts BC down: that is followed). A CALL is
entered, its answer kept for the next caller. A RET at the end of the routine goes on behind every CALL of it: those in followed code and those the
recording showed; bytes elsewhere that look like one are a doubt. Where it stops, UNKNOWN:
    a jump to an address made at run time (JP (HL), a pushed value and RET, an inline text's return address), unless the registers it is made of,
    followed back along every way, come from LD rr,table and all targets the recording showed are in that table: then all of it is followed
    an instruction whose opcode, or a jump whose target, is written by the game (seen in the recording, or by a followed LD (nn))
    bytes no recording runs that are not the start state's (unpacked or loaded later); code at 0xC000 of a bank not known
    a routine nobody calls; a stack pointer taken from somewhere unknown
An interrupt can come anywhere: what its handler reads without having written it is LIVE wherever the value lies in that register.

The memory followed: the bytes the recording ran, as they were when it first ran them, else the start state's. What a recording shows can make a
register LIVE, never DEAD.
Not covered: a computed jump that could go, by a target no recording showed, into a routine that also has callers (its RET would go on somewhere
else); code written through a register, or later than the recordings go; a register a handler keeps in memory and others read there by a pointer;
a word read again from below the stack pointer after it was taken off.
"""
import collections
import os
import sys

import numpy as np

from . import designsim as sim
from .codescan import opcode_offsets
from .valueflow import INDEXED

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tools.deadcheck import decode as _decode, length as _length  # noqa: E402

F6 = ('Fc', 'Fn', 'Fp', 'Fh', 'Fz', 'Fs')
FL = F6 + ('Fx',)                                        # Fx: bits 3 and 5, which only PUSH AF can read
SWAP_X, SWAP_A = ('B', 'C', 'D', 'E', 'H', 'L'), ('A',) + FL
PLACES = ('A',) + FL + SWAP_X + ('IXh', 'IXl', 'IYh', 'IYl') + tuple(r + "'" for r in ('A',) + FL + SWAP_X)
#            the design's names (nexclash/designsteps.py) -> places
NAMES = {'a': ('A',), 'f': FL, 'cf': ('Fc',), 'nf': ('Fn',), 'pf': ('Fp',), 'hf': ('Fh',), 'zf': ('Fz',), 'sf': ('Fs',)}
NAMES.update({r.lower(): (r,) for r in SWAP_X})
NAMES.update({'^' + k: tuple(r + "'" for r in v) for k, v in list(NAMES.items())})
NAMES.update({'ixh': ('IXh',), 'ixl': ('IXl',), 'iyh': ('IYh',), 'iyl': ('IYl',), 'i': ('I',), 'r': ('R',), 'iff': ('IFF',)})
ORDER = 'a f b c d e h l ixh ixl iyh iyl ^a ^f ^b ^c ^d ^e ^h ^l'.split()
PAIR = {0: ('B', 'C'), 1: ('D', 'E'), 2: ('H', 'L')}
TRACED = 3000                                            # frames of a recording whose every instruction is looked at; memory is compared at all
DEEP, SHAPES = 40, 12                                    # words on the followed stack; different stacks at one instruction
MOST, ENOUGH, FULL = 60000, 6000, 700000                 # steps of one question, and once a doubt is known; facts kept in memory


def held(stk, sav):
    """Does the value lie on the stack, or on the one SP was kept for?"""
    return any(type(x) is tuple for x in stk) or bool(sav) and any(type(x) is tuple for x in sav[1])


def _lent(stk):
    """The words of a caller's stack for a routine that took its return address off: which of them it takes next depends on how often its loops run"""
    return tuple(('T', x[1], 1) if type(x) is tuple else x for x in stk)


def cpu(k):
    return k & 0xFFFF


def hx(k):
    """An address with its bank where that matters (keys: page << 16 | address)"""
    return '0x%04X' % cpu(k) if cpu(k) < 0xC000 or k >> 16 == 0 else 'bank%d:0x%04X' % (k >> 16, cpu(k))


def _indexed(o):
    """Does DD / FD change the instruction o? (else the prefix runs by itself, as in SkoolKit)"""
    return o in INDEXED or 0x40 <= o < 0xC0 and o != 0x76 and (o & 7 in (4, 5, 6) or o < 0x80 and o >> 3 & 7 in (4, 5, 6))


class Ins:
    """One instruction: n bytes, rd and wr (places read and written), kind and what the kind needs; also: {place: others it goes on in as well}."""
    __slots__ = ('n', 'rd', 'wr', 'kind', 'arg', 'cond', 'pair', 'store', 'load', 'gives', 'also')

    def __init__(self, b):
        self.kind, self.arg, self.cond, self.pair, self.also = 'plain', None, False, None, {}
        self.store = self.load = self.gives = None       # LD (nn),r / LD r,(nn): (nn, places, the low one first); LD r,n: (places, their bytes)
        if b[0] in (0xDD, 0xFD) and b[1] != 0xCB and not _indexed(b[1]):
            self.n, self.rd, self.wr = 1, frozenset(), frozenset()       # a prefix that does nothing
            return
        self.n = _length(b[0], b[1])
        rd, wr, kind = _decode(b, 0)
        rd, wr = set(rd), set(wr)
        ix = b[0] in (0xDD, 0xFD)
        o = b[1] if ix else b[0]
        nn = b[self.n - 2] | b[self.n - 1] << 8
        self.pair = (('IXh', 'IXl') if b[0] == 0xDD else ('IYh', 'IYl')) if ix else ('H', 'L')
        d = b[self.n - 1] - 256 * (b[self.n - 1] > 127)
        two = {0: ('C', 'B'), 1: ('E', 'D'), 2: self.pair[::-1]}
        if o in (0x32, 0x3A) and not ix:
            self.store, self.load = ((nn, ('A',)), None) if o == 0x32 else (None, (nn, ('A',)))
        elif o in (0x22, 0x2A):
            self.store, self.load = ((nn, two[2]), None) if o == 0x22 else (None, (nn, two[2]))
        elif b[0] == 0xED and b[1] >> 6 == 1 and b[1] & 7 == 3 and b[1] >> 4 & 3 != 3:
            q = nn, two[b[1] >> 4 & 3]
            self.store, self.load = (q, None) if not b[1] & 8 else (None, q)
        elif o in (0x01, 0x11, 0x21):
            self.gives = two[o >> 4], (nn & 255, nn >> 8)
        elif o == 0x3E and not ix:
            self.gives = ('A',), (nn >> 8,)
        elif o == 0xAF and not ix:
            self.gives = ('A',), (0,)
        if o in (0x37, 0x3F) and not ix or b[0] == 0xED and b[1] in (0xA0, 0xA8, 0xB0, 0xB8):
            self.also = {'A': ('Fx',)}                   # SCF, CCF, LDI..: the two undocumented bits come from A
        if 'Fh' in wr and o not in (0x37, 0x3F):
            wr.add('Fx')                                 # every other instruction that sets H sets them
        if o == 0xCB:
            pass
        elif o == 0xED and not ix:
            e = b[1]
            if e >> 5 == 5 and e & 7 < 2 and e < 0xC0:   # LDI, CPI: BC is counted down, and P tells whether it got to 0
                if e < 0xB0:                             # once: a BC that means nothing stays so, and with it P
                    self.also = {**self.also, 'C': ('Fp', 'B'), 'B': ('Fp',)}
                else:
                    rd |= {'B', 'C'}
                    wr |= {'B', 'C'}
            if e >> 6 == 1 and e & 7 == 5:
                self.kind = 'ret'
                rd.add('IFF')
            elif e == 0x57:
                rd |= {'I', 'IFF'}
            elif e == 0x5F:
                rd |= {'R', 'IFF'}
            elif e == 0x47:
                wr.add('I')
            elif e == 0x4F:
                wr.add('R')
            elif e == 0x73:
                self.kind, self.arg = 'savesp', nn
            elif e == 0x7B:
                self.kind, self.arg = 'loadsp', nn
        elif o in (0x10, 0x20, 0x28, 0x30, 0x38):
            self.kind, self.arg, self.cond = 'jr', d, True
        elif o == 0x18:
            self.kind, self.arg = 'jr', d
        elif o == 0xC3 or o & 0xC7 == 0xC2:
            self.kind, self.arg, self.cond = 'jp', nn, o != 0xC3
        elif o == 0xCD or o & 0xC7 == 0xC4:
            self.kind, self.arg, self.cond = 'call', nn, o != 0xCD
        elif o & 0xC7 == 0xC7:
            self.kind, self.arg = 'call', o & 0x38
        elif o == 0xC9 or o & 0xC7 == 0xC0:
            self.kind, self.cond = 'ret', o != 0xC9
        elif o == 0xE9:
            self.kind = 'ind'
        elif o == 0x31:
            self.kind, self.arg = 'setsp', nn
        elif o == 0xF9:
            self.kind = 'sphl'
        elif o == 0xE3:
            self.kind = 'exsp'
            rd, wr = set(), set()
        elif o == 0x39:
            self.kind = 'addsp'
        elif o in (0x33, 0x3B):
            self.kind = 'incsp' if o == 0x33 else 'decsp'
        elif o in (0xF3, 0xFB):
            wr.add('IFF')
        elif isinstance(kind, tuple):
            self.kind = kind[0]
            y = o >> 4 & 3
            self.pair = ('A', 'F') if y == 3 else self.pair if y == 2 else PAIR[y]
            rd, wr = set(), set()
        elif kind:
            self.kind = kind
            rd, wr = set(), set()
        if not (self.kind == 'jp' and not self.cond or o in (0x00, 0xF3, 0xFB)):
            rd.add('IFF')                                # whether an interrupt can come matters to all that runs
        self.rd, self.wr = frozenset(rd), frozenset(wr)


class Seen:
    """What a replay shows of the code (the `c` of designsim.walk): the bytes each instruction had when it first ran, whether they were others
    later, where computed jumps, RETs and handlers went, and which memory is not the start state's."""

    def __init__(self, traced=None):
        self.start = bytearray(sim.SIZE)                 # 1: an instruction ran from here, 2: one that jumps to where its bytes do not say
        self.bytes = {}                                  # physical place of an instruction -> its bytes when it first ran
        self.forms = collections.defaultdict(set)        # .. -> other bytes it ran with
        self.early = set()
        self.leaves, self.paged = set(), collections.defaultdict(set)    # jumps that ended an interrupt; pages an LD (nn) above 0xC000 wrote to
        self.varied = set()                              # physical bytes that had another value at another run
        self.own, self.value = np.zeros(sim.SIZE, bool), np.zeros(sim.SIZE, np.uint8)      # bytes run, their first value
        self.other = np.zeros(sim.SIZE, bool)            # not the start state's at some frame's end
        self.succ = collections.defaultdict(set)
        self.vectors, self.im2, self.pages, self.roms = set(), False, set(), set()
        self.back, self.first, self.traced = [], None, traced

    def settle(self, block):
        pass

    def step(self, m):
        """-> f(pc) for the frame about to run, None when its instructions are not looked at"""
        n = m.frame
        if self.first is None:
            self.first = m.mem.copy()
        if self.traced is not None and n not in self.traced:
            return None
        self.prev = None
        block, start, seen, R = m.block, self.start, self.bytes, m.R
        SP, back = sim.SP, self.back

        def f(pc):
            slots = m.slots
            p = slots[pc >> 14] + (pc & 0x3FFF)
            prev = self.prev
            if prev is not None:
                if back and pc == back[0] and R[SP] == back[1] + 2 & 0xFFFF:
                    self.leaves.add(prev)                # back where the interrupt came
                    back.clear()
                else:
                    self.succ[prev].add(p >> 14 << 16 | pc)
                    if not self.vectors:
                        self.early.add(prev)             # maybe the end of a handler the recording began in
                    else:
                        self.early.discard(prev)
                self.prev = None
            s = start[p]
            if s:
                b = seen[p]
                if block[p:p + len(b)] != b:
                    b2 = bytes(block[m.ph(pc + i & 0xFFFF)] for i in range(4))
                    self.varied.update(m.ph(pc + i & 0xFFFF) for i in range(len(b)) if b2[i] != b[i])
                    self.forms[p].add(b2)
                    s = jumps(b2)
            else:
                b4 = bytes(block[m.ph(pc + i & 0xFFFF)] for i in range(4))
                n = Ins(b4).n
                seen[p] = b4[:n]
                for i in range(n):
                    q = m.ph(pc + i & 0xFFFF)
                    if self.own[q] and self.value[q] != b4[i]:
                        self.varied.add(q)
                    elif not self.own[q]:
                        self.own[q], self.value[q] = True, b4[i]
                s = start[p] = jumps(b4)
                if pc >= 0xC000:
                    self.pages.add(p >> 14)
                elif pc < 0x4000:
                    self.roms.add(p >> 14)
            if s == 2:
                self.prev = p >> 14 << 16 | pc
            elif s == 3:
                self.paged[p >> 14 << 16 | pc].add(slots[3] >> 14)
        return f

    def interrupt(self, m, pc):
        self.prev = None
        k = m.R[sim.PC]
        self.vectors.add(m.ph(k) >> 14 << 16 | int(k))
        self.im2 |= m.R[27] == 2
        self.back[:] = m.peekw(m.R[sim.SP]), int(m.R[sim.SP])

    def frame(self, n, m):
        """After each frame: the memory against the start's and against what ran"""
        if self.first is None:
            self.first = m.mem.copy()
        self.other |= m.mem != self.first
        new = self.own & (m.mem != self.value)
        if new.any():
            self.varied.update(np.nonzero(new)[0].tolist())

    def end(self, m):
        self.is128 = m.is128
        return self

    def join(self, q):
        """What another recording of the same game shows, added to this one"""
        both, new = self.own & q.own, q.own & ~self.own
        self.varied |= q.varied | set(np.nonzero(both & (self.value != q.value))[0].tolist())
        self.value[new] = q.value[new]
        self.own |= q.own
        self.other |= q.other | (self.first != q.first)
        for i in np.nonzero(np.frombuffer(q.start, np.uint8))[0].tolist():
            self.start[i] = max(self.start[i], q.start[i])
            if self.bytes.setdefault(i, q.bytes[i]) != q.bytes[i]:
                self.forms[i].add(q.bytes[i])
        self.early = {k for k in self.early | q.early if all(k in x.early or k not in x.succ for x in (self, q))}
        for mine, his in ((self.succ, q.succ), (self.forms, q.forms), (self.paged, q.paged)):
            for k, v in his.items():
                mine[k] |= v
        self.leaves |= q.leaves
        self.vectors, self.pages, self.roms, self.im2 = self.vectors | q.vectors, self.pages | q.pages, self.roms | q.roms, self.im2 or q.im2
        return self


def jumps(b):
    """2: a jump, CALL or RET (where it went is worth keeping), 3: a store to a named address above 0xC000 (into which bank?), 1: any other"""
    i = Ins(b)
    return 2 if i.kind in ('jp', 'jr', 'call', 'ret', 'ind') else 3 if i.store and i.store[0] >= 0xBFFF else 1


def watch(path, traced=TRACED, last=None):
    """A recording replayed -> (Seen, M at its start, error or None)"""
    m0 = sim.openstart(path)
    if not path.lower().endswith('.rzx'):
        s = Seen()
        s.first = m0.mem.copy()
        return s.end(m0), m0, None
    total = len(sim.recframes(path))
    total = min(total, last or total)
    s = Seen(None if total <= traced else set(range(traced // 4)) | set(np.linspace(traced // 4, total - 1, traced - traced // 4).astype(int).tolist()))
    _, _, e = sim.walk(path, (), None, s, each=s.frame, last=last)
    return s.end(m0), m0, e


def _swapped(place, which):
    base = place.rstrip("'") if type(place) is str else None
    if base not in which:
        return place
    return base if place.endswith("'") else base + "'"


class Proc:
    """A routine entered at `entry` with the value in `place` (None: only its own shape, for its callers and its stack)."""
    __slots__ = ('entry', 'place', 'facts', 'rets', 'unders', 'events', 'callers', 'kids', 'many')

    def __init__(self, entry, place):
        self.entry, self.place = entry, place
        self.facts, self.rets, self.unders, self.events = set(), set(), set(), {}
        self.callers, self.kids, self.many = set(), set(), {}


class Code:
    """The program in the state m0, with what recordings showed of it (Seen, several joined by asking each)."""

    def __init__(self, m0, seen=None, skip=()):
        self.seen, self.is128, self.skip = seen or Seen().end(m0), m0.is128, skip
        s = self.seen
        self.mem = m0.mem.copy()
        self.mem[s.own] = s.value[s.own]
        self.data = self.mem.tobytes()
        self.later = s.other & ~s.own
        self.slot0, self.slot3 = m0.slots[0] >> 14, m0.slots[3] >> 14
        self.all_went = set().union(*s.succ.values()) if s.succ else set()
        self.pc0 = self.key(m0.reg('pc'), None)
        self.im2 = s.im2 or m0.R[27] == 2
        k = self.key(m0.peekw(m0.reg('i') << 8 | 0xFF) if self.im2 else 0x38, None)
        self.vectors = s.vectors or {k} - {None}         # no interrupt seen: where the start state's would go
        self.ran = any(s.start)
        self._ins, self.stores, self.size = {}, {}, 0
        self.targets, self.taken = set(), {}
        self._shape()

    # --- memory and instructions ------------------------------------------------------------------------------------------------------
    def pages(self, a, frm=None):
        """The pages the code at CPU address a can stand in when it is entered from the key frm: one, or none / several = not known"""
        q = a >> 14
        if q in (1, 2):
            return (5,) if q == 1 else (2,)
        if not self.is128:
            return (8,) if q == 0 else (0,)
        if frm is not None and cpu(frm) >> 14 == q:
            return (frm >> 16,)
        if q == 3 and frm is not None and frm in self.seen.succ:
            got = {k >> 16 for k in self.seen.succ[frm] if cpu(k) == a}
            if got:
                return tuple(sorted(got))
        ran = [p for p in ((8, 9) if q == 0 else range(8)) if self.seen.start[p * 0x4000 + (a & 0x3FFF)] and (p not in (2, 5) or p << 16 | a in self.all_went)]
        if ran:
            return tuple(ran)
        used = self.seen.roms if q == 0 else self.seen.pages
        if len(used) > 1:
            return ()
        return tuple(used) or ((self.slot0,) if q == 0 else (self.slot3,))

    def key(self, a, frm=None):
        p = self.pages(a, frm)
        return p[0] << 16 | a if len(p) == 1 else None

    def at(self, k, i=0):
        """The physical place of byte i behind the key k"""
        a = cpu(k) + i & 0xFFFF
        if a >> 14 == cpu(k) >> 14:
            return (k >> 16) * 0x4000 + (a & 0x3FFF)
        p = self.key(a, k)
        if p is None and a < 0x4000 and self.data[0x20000 + a] == self.data[0x24000 + a]:
            return 0x20000 + a                           # JR at 0xFFFF: its way is the first byte of any ROM
        return None if p is None else (p >> 16) * 0x4000 + (a & 0x3FFF)

    def ins(self, k):
        """-> ([Ins, more of them when the game changes it], why its bytes cannot be read or None, why these are not all it can be or None)"""
        if k is None:
            return [Ins(bytes(4))], 'the bank there is not known', None
        got = self._ins.get(k)
        if got is None:
            q = [self.at(k, i) for i in range(4)]
            b = bytes(self.data[p] if p is not None else 0 for p in q)
            i = Ins(b)
            forms, why, more = [i], None, None
            if None in q[:i.n]:
                why = 'the bank behind it is not known'
            elif any(self.later[p] for p in q[:i.n]):
                why = 'these bytes are not the start state\'s later on, and no recording runs them'
            else:
                ops = [x for x in opcode_offsets(b, 0) if x < i.n]
                here = [x for x in range(i.n) if x in ops or i.kind in ('jp', 'jr', 'call')]        # another number to load changes nothing here
                seen = {f for f in self.seen.forms.get(q[0], ())}
                stores = {v for x in here for v in self.stores.get(q[x], ())}
                if stores or any(q[x] in self.seen.varied for x in here):
                    all_, todo = {b}, [b]
                    while todo and len(all_) < 32:
                        f = todo.pop()
                        for p, values in stores:
                            if values is not None:
                                g = bytes(self._put(f, q, p, values))
                                if g not in all_:
                                    all_.add(g)
                                    todo.append(g)
                    known = any(v is None for _, v in stores) or len(all_) >= 32
                    lone = [x for x in here if q[x] in self.seen.varied and not self.stores.get(q[x])]
                    fresh = [f for f in seen if not any(g[:Ins(g).n] == f[:Ins(g).n] for g in all_)]
                    if known or lone or fresh:
                        more = 'the game changes %s' % ('this instruction' if any(q[x] in self.seen.varied or q[x] in self.stores for x in ops) else 'the target of this jump')
                    forms = list({f[:Ins(f).n]: Ins(f) for f in sorted(all_ | set(fresh))}.values())
            got = self._ins[k] = forms, why, more
        return got

    @staticmethod
    def _put(f, q, p, values):
        """The instruction f (its bytes at the places q) after the values are stored from the place p on"""
        f = bytearray(f)
        for x, v in enumerate(values):
            if p is not None and p + x in q:
                f[q.index(p + x)] = v
        return f

    def one(self, k):
        """The Ins at k when it is always that one, else None"""
        forms, why, more = self.ins(k) if k is not None else ((), 1, 1)
        return forms[0] if len(forms) == 1 and not why and not more else None

    def fixed(self, k, n):
        """No byte of the instruction is known to change"""
        return not any(self.at(k, x) in self.seen.varied or self.at(k, x) in self.stores for x in range(n))

    def held_by(self, k, places):
        """The bytes the places hold when the instruction at k runs, if one straight way leads there from LD r,n; else None"""
        for _ in range(8):
            before = self.before.get(k, ())
            if k in self.targets or len(before) != 1:
                return None
            k = next(iter(before))
            i = self.one(k)
            if i is None or i.kind not in ('plain', 'push'):
                return None
            if i.wr & set(places):
                return tuple(dict(zip(*i.gives))[p] for p in places) if i.gives and set(places) <= set(i.gives[0]) and self.fixed(k, i.n) else None
        return None

    def after(self, k, n):
        a = cpu(k) + n & 0xFFFF
        return k & ~0xFFFF | a if a >> 14 == cpu(k) >> 14 else self.key(a, k)

    def went(self, k):
        return sorted(self.seen.succ.get(k, ()))

    # --- one step -----------------------------------------------------------------------------------------------------------------------
    def flow(self, k, place, stk, sav):
        """_flow, with every way into a bank that is not known said as such, with the address it starts from: never followed."""
        if k is None:
            return [('unk', 'code in a bank that is not known is reached')]
        return [('unk', 'after 0x%04X it goes on in a bank that is not known' % cpu(k)) if o[0] in ('go', 'under') and o[1] is None else o
                for o in self._flow(k, place, stk, sav)]

    def _flow(self, k, place, stk, sav):
        """What can follow. place: where the value is (None: on the stack, or not followed); stk: the routine's own words on the stack, the last
        on top: '?', a key, ('T', half) the value (a third word: _lent), 'F' = the stack pointer is somewhere else. sav: (address, stk) where SP was kept.
        -> [('go', k, place, stk, sav) | ('call', target, back, place, stk, sav) | ('ret', place) | ('under', k, place, push) | ('live' | 'unk', why)]"""
        forms, why, more = self.ins(k)
        if why:
            return [('unk', why)]
        if len(forms) == 1 and not more:
            return self._step(k, forms[0], place, stk, sav)
        if self._hand and stk == () and forms[0].kind == 'jp' and k in self.seen.leaves and (not self.went(k) or k in self.seen.early):
            return [('ret', place)]                      # a handler that leaves by a JP it wrote the interrupted address into
        out = [('unk', '%s (%d form%s known)' % (more, len(forms), '' if len(forms) == 1 else 's'))] if more else []
        for i in forms if not more or not self._value else ():
            out += self._step(k, i, place, stk, sav)
        if more and not self._value:
            for t in self.went(k):
                out.append(('go', t, place, stk, sav)) if forms[0].kind in ('jp', 'jr') else None
        return out

    def _step(self, k, i, place, stk, sav):
        if place in i.rd:
            if self._hand and i.store and place in i.store[1]:       # a handler that keeps a register in memory: followed there
                nxt = self.after(k, i.n)
                return [('go', nxt, place, stk, sav), ('go', nxt, ('M', i.store[0] + i.store[1].index(place)), stk, sav)]
            return [('live', 'read')]
        if type(place) is tuple:
            if i.store and 0 <= place[1] - i.store[0] < len(i.store[1]):
                return []
            if i.load and 0 <= place[1] - i.load[0] < len(i.load[1]):
                nxt = self.after(k, i.n)
                return [('go', nxt, place, stk, sav), ('go', nxt, i.load[1][place[1] - i.load[0]], stk, sav)]
        kind, out = i.kind, []
        if sav and i.store and abs(i.store[0] - sav[0]) < 2:
            if held((), sav):
                return [('unk', 'the word the stack pointer is kept in is written')]
            sav = None
        if self._value and sav and kind in ('ret', 'pop', 'exsp', 'incsp') and not stk and held((), sav):
            return [('unk', 'the stack pointer was kept for a routine that ends here, with the value on that stack')]
        nxt = self.after(k, i.n)
        if place is not None and place in i.wr:
            place = None
            if self._value and not held(stk, sav):
                return []

        def go(to, pl=place, st=stk, sv=sav):
            out.append(('unk', 'the bank there is not known') if to is None else ('go', to, pl, st, sv))

        def anywhere(what, st=stk):
            seen = self.went(k)
            if self._hand and st == () and k in self.seen.leaves and (not seen or k in self.seen.early):       # the recording: always back where the interrupt came
                out.append(('ret', place))
                return
            if k in self.tables:                         # every address of the table it jumps by
                for t in self.tables[k]:
                    go(t, st=st)
                return
            out.append(('unk', '%s (%d target%s seen)' % (what, len(seen), '' if len(seen) == 1 else 's')))
            for t in seen if not self._value else ():    # for the shape only: what the stack holds behind it is a guess
                go(t, st=st)

        def pull():
            """The top word -> (word, the rest); (None, ..) the return address"""
            return (stk[-1], stk if stk[-1] == 'F' else stk[:-1]) if stk else (None, stk)

        def wrong(w, what):
            """The value on the stack is taken for something else: a read, or a stack that is not followed right"""
            return ('unk', what + ', behind a routine that took its return address off the stack') if len(w) > 2 else ('live', what)
        if kind == 'plain':
            go(nxt)
            for x in i.also.get(place, ()):
                go(nxt, x)
        elif kind == 'exx':
            go(nxt, _swapped(place, SWAP_X) if place else place)
        elif kind == 'exaf':
            go(nxt, _swapped(place, SWAP_A) if place else place)
        elif kind == 'exdehl':
            go(nxt, {'D': 'H', 'E': 'L', 'H': 'D', 'L': 'E'}.get(place, place))
        elif kind in ('jp', 'jr'):
            if i.cond:
                go(nxt)
            t = cpu(k) + i.n + i.arg & 0xFFFF if kind == 'jr' else i.arg
            pages = self.pages(t, k)
            if len(pages) != 1:
                out.append(('unk', 'it goes to 0x%04X, bank not known' % t))
            for p in pages:
                go(p << 16 | t)
        elif kind == 'ind':
            anywhere('a jump to a computed address')
        elif kind == 'call':
            if i.cond:
                go(nxt)
            ts = [p << 16 | i.arg for p in self.pages(i.arg, k)]
            if len(ts) != 1:
                out.append(('unk', 'it calls 0x%04X, bank not known' % i.arg))
            for t in ts:
                out.append(('call', t, nxt, place, stk, sav))
        elif kind == 'ret':
            if i.cond:
                go(nxt)
            w, rest = pull()
            if w is None:
                out.append(('ret', place))
            elif w == 'R':
                out.append(('ret', place))
            elif w == 'F':
                anywhere('a RET with the stack pointer set elsewhere')
            elif type(w) is tuple:
                out.append(wrong(w, 'jumped to by RET'))
            elif w == '?':
                anywhere('a RET to a computed address', rest)
            else:
                go(w, st=rest)
        elif kind == 'push':
            hi, lo = i.pair
            half = None
            if place is not None:
                half = 'h' if place == hi else 'l' if place == lo else place if lo == 'F' and place in FL else None
            if (len(stk) >= DEEP or sav and stk[:1] == ('F',)) and not half and not held(stk, None):
                go(nxt, st=('F',))                       # a picture written by PUSH while SP is kept elsewhere: its words are of no use
            elif len(stk) >= DEEP:
                out.append(('unk', 'more than %d words on the stack' % DEEP))
            else:
                w = '?'
                if place is None or not half:            # LD rr,nn / PUSH rr: an address to return to
                    v = self.held_by(k, i.pair) if lo != 'F' else None
                    t = self.key(v[0] << 8 | v[1], k) if v else None
                    w = t if t is not None else '?'
                go(nxt, place, stk + (w,), sav)
                if half:
                    go(nxt, None, stk + (('T', half),), sav)
        elif kind == 'pop':
            w, rest = pull()
            hi, lo = i.pair
            if place is not None and (place in i.pair or lo == 'F' and place in FL):
                place = None
                if self._value and not held(stk, sav):
                    return []
            if w is None:
                out.append(('under', nxt, place, None))
            elif type(w) is tuple:
                h = w[1]
                new = hi if h == 'h' else lo if h == 'l' and lo != 'F' else h if h in FL and lo == 'F' else None
                if new is None:
                    out.append(wrong(w, 'a flag brought back as a number, or a number as flags, by POP'))
                else:
                    go(nxt, new, rest)
            else:
                go(nxt, place, rest)
        elif kind == 'exsp':
            w, rest = pull()
            hi, lo = i.pair
            half = 'h' if place == hi else 'l' if place == lo else None
            push = ('T', half) if half else '?'
            new = None if half else place
            if type(w) is tuple:
                if w[1] not in ('h', 'l'):
                    return [wrong(w, 'flags brought back as a number by EX (SP)')]
                new = hi if w[1] == 'h' else lo
            if w is None:
                out.append(('under', nxt, new, push))
            else:
                go(nxt, new, rest + (push,))
        elif kind == 'savesp' or kind == 'addsp':
            at = i.arg
            if kind == 'addsp':                          # ADD HL,SP / LD (nn),HL
                j = self.one(nxt)
                at = j.store[0] if j is not None and j.store and j.store[1] == i.pair[::-1] else None
            if at is None:
                if held(stk, None):
                    return [('unk', 'the stack\'s address is taken while the value lies there')]
                go(nxt)
            elif stk[:1] == ('F',) and sav:
                if held(stk, None):
                    return [('unk', 'the stack pointer is kept while the value lies there')]
                go(nxt)                                  # a pointer into the data being copied: the game's own SP stays the one kept before
            elif sav and sav[1] != stk and any(type(x) is tuple for x in sav[1]):
                return [('unk', 'the stack pointer is kept twice while the value lies on the stack')]
            else:
                go(nxt, sv=(at, stk))
        elif kind in ('loadsp', 'setsp', 'sphl'):
            at = i.arg if kind == 'loadsp' else cpu(k) + i.n - 2 if kind == 'setsp' else None
            before = self.before.get(k, ())
            if kind == 'sphl' and len(before) == 1 and k not in self.targets:            # LD HL,(nn) / LD SP,HL
                j = self.one(next(iter(before)))
                at = j.load[0] if j is not None and j.load and j.load[1] == i.pair[::-1] else None
            if sav and at == sav[0] and stk[:1] == ('F',) and held(stk, None):
                return [('live', 'written by PUSH to where the stack pointer was set')]
            if sav and at == sav[0]:
                go(nxt, st=sav[1])
            else:
                if held(stk, None) and not (sav and sav[1] == stk):
                    if stk[0] == 'F':
                        return [('live', 'written by PUSH to where the stack pointer was set')]
                    if kind != 'setsp':                  # LD SP,nn with SP kept nowhere: the old stack is given up, the value with it
                        return [('unk', 'the stack pointer is loaded while the value lies on the stack')]
                    if self._value:
                        return []
                go(nxt, st=('F',))
        elif kind == 'incsp':
            j = self.one(nxt)
            if stk[-1:] == ('F',):
                go(nxt)
            elif j is not None and j.kind == 'incsp' and nxt not in self.targets:
                w, rest = pull()
                nxt = self.after(nxt, 1)
                if w is None:
                    out.append(('under', nxt, place, None))
                elif type(w) is not tuple or not self._value:
                    go(nxt, st=rest)
            else:
                out.append(('unk', 'half a word taken off the stack'))
        elif kind == 'decsp':
            if stk[:1] == ('F',):
                if held(stk, None):
                    return [('live', 'written by PUSH to where the stack pointer was set')]
                go(nxt, st=('F',))
            else:
                out.append(('unk', 'the stack pointer moved over what lies below it'))
        return out

    # --- routines, solved once for all who call them ------------------------------------------------------------------------------------
    def proc(self, entry, place):
        p = self.procs.get((entry, place))
        if p is None:
            p = self.procs[entry, place] = Proc(entry, place)
            self._add(p, (entry, place, ('R',) if self._hand and entry in self.vectors else (), None))
        return p

    def _add(self, p, fact):
        if fact not in p.facts:
            n = p.many[fact[0]] = p.many.get(fact[0], 0) + 1
            if n > SHAPES:                               # one for all the other stacks, nothing known of its words: it cannot show what is taken off
                lost = held(fact[2], fact[3])            # them, so a value on a caller's stack or here is lost
                if p.place is None or lost:
                    p.events.setdefault(('unk', fact[0]), 'reached with over %d different stacks' % SHAPES)
                if p.place is None:
                    self._ret(p, None)
                fact = fact[0], fact[1], ('F',), None
                if lost or fact in p.facts:
                    return
            p.facts.add(fact)
            self.size += 1
            self.work.append((p, fact))

    def _behind(self, p, fact, back, got):
        """The called routine came back with the value at `got`: the caller p goes on"""
        _, place, stk, sav = fact
        if back is not None:
            self._add(p, (back, got if place is not None else None, stk, sav))

    def _beneath(self, p, fact, u):
        """The called routine took its return address off the stack and goes on as a part of its caller"""
        k, got, push = u
        _, place, stk, sav = fact
        if k is not None:
            self._add(p, (k, got if place is not None else None, _lent(stk) + ((push,) if push else ()), sav))

    def _run(self):
        while self.work:
            p, fact = self.work.pop()
            k, place, stk, sav = fact
            self._value = p.place is not None
            shape = p.place is None
            if shape and self._shaping and k is not None:  # never by a question: the code it strays into has callers nobody knows
                self.code.setdefault(k, set()).add((p.entry, stk, sav))
            for o in self.flow(k, place, stk, sav):
                if shape and self._shaping and o[0] in ('go', 'under', 'call'):
                    self.edges[o[2 if o[0] == 'call' else 1]].add(k)
                if o[0] == 'go':
                    if shape or o[2] is not None or held(o[3], o[4]):
                        self._add(p, o[1:])
                elif o[0] == 'call':
                    t, back, pl, st, sv = o[1:]
                    there = held(st, sv)
                    for pl in ((pl,) if pl is not None or shape or there else ()) + ((None,) if pl is not None and there else ()):
                        q, f = self.proc(t, pl), (k, pl, st, sv)
                        p.kids.add((t, pl))
                        if (p.entry, p.place, f, back) not in q.callers:
                            q.callers.add((p.entry, p.place, f, back))
                            for g in list(q.rets):
                                self._behind(p, f, back, g)
                            for u in list(q.unders):
                                self._beneath(p, f, u)
                elif o[0] == 'ret':
                    self._ret(p, o[1])
                elif o[0] == 'under':
                    u = o[1:]
                    if u not in p.unders and (shape or u[1] is not None or type(u[2]) is tuple):
                        p.unders.add(u)
                        for e, pl, f, back in list(p.callers):
                            self._beneath(self.procs[e, pl], f, u)
                else:
                    p.events.setdefault((o[0], k), o[1])
                    if shape:                            # its shape is lost there: its callers are taken to go on
                        self._ret(p, None)

    def _ret(self, p, got):
        if got is None and p.place is not None or got in p.rets:
            return
        p.rets.add(got)
        for e, pl, f, back in list(p.callers):
            self._behind(self.procs[e, pl], f, back, got)

    def _shape(self):
        """The followed code: every routine, its callers, the words on the stack at every instruction. Twice: the first pass finds what the code
        writes into itself and which instructions are jumped to."""
        s = self.seen
        went = self.all_went
        ran = {q << 16 | a for q in range(10) for a in (np.nonzero(np.frombuffer(s.start, np.uint8, 0x4000, q * 0x4000))[0] + {2: 0x8000, 5: 0x4000, 8: 0, 9: 0}.get(q, 0xC000)).tolist()
               if q not in (2, 5) or not self.is128 or q << 16 | 0xC000 | a & 0x3FFF not in went}
        ran |= went
        self.before, had, self.tables, barred, self._shaping = {}, None, {}, set(), True
        while True:
            self.procs, self.work, self.code, self._value, self._handler, self.closed = {}, [], {}, False, {}, {}
            self.edges = collections.defaultdict(set)    # which instructions lead to one
            self.roots, self._hand, self.handlers = {}, False, ({}, {})
            for k, why in [(self.pc0, 'start')] + [(v, 'handler') for v in sorted(self.vectors)]:
                self.roots[k] = why
                self.proc(k, None)
            self._run()
            for k in sorted(went) + sorted(ran):         # run, but no followed path gets there: first the places jumped to
                if k not in self.code:
                    self.roots[k] = 'loose'
                    self.proc(k, None)
                    self._run()
            targets, taken, before, stores = set(went), {}, collections.defaultdict(set), []
            for k in self.code:
                forms, why, _ = self.ins(k)
                for i in forms if not why else ():
                    nxt = self.after(k, i.n)
                    if i.kind not in ('jp', 'jr', 'ret', 'ind') or i.cond:
                        before[nxt].add(k)
                    if i.kind in ('jp', 'jr'):
                        t = i.arg if i.kind == 'jp' else cpu(k) + i.n + i.arg & 0xFFFF
                        targets |= {p << 16 | t for p in self.pages(t, k)}
                    elif i.kind == 'call':
                        targets |= {p << 16 | i.arg for p in self.pages(i.arg, k)}
                    elif i.store:
                        stores.append((k, i))
                    elif i.gives and len(i.gives[0]) == 2:
                        taken.setdefault(i.gives[1][0] | i.gives[1][1] << 8, k)
            old, self.stores, same = self.stores, dict(self.stores), before == self.before
            self.targets, self.taken, self.before = self.targets | targets, taken, before
            for k, i in stores:
                values = self.held_by(k, i.store[1])
                for x in range(len(i.store[1])):
                    a = i.store[0] + x & 0xFFFF
                    if a < 0x4000:
                        continue
                    pages = (5,) if a < 0x8000 else (2,) if a < 0xC000 else (0,) if not self.is128 else \
                        (k >> 16,) if cpu(k) >= 0xC000 else self.seen.paged.get(k) or (self.pages(a) if len(self.seen.pages) < 2 else range(8))
                    for p in pages:
                        first = p * 0x4000 + (i.store[0] & 0x3FFF)
                        self.stores[p * 0x4000 + (a & 0x3FFF)] = self.stores.get(p * 0x4000 + (a & 0x3FFF), frozenset()) | {(first, values)}
            self._ins, tables = {}, self._tables()
            barred |= {k for k, v in self.tables.items() if not set(v) <= set(tables.get(k, ()))}      # its targets show another way to the jump: no table
            tables = {k: v for k, v in tables.items() if k not in barred}
            same, self.tables = same and tables == self.tables, tables
            if same and self.stores == old and self.targets == had:
                break
            had = self.targets
        self.raw, self.called, self._shaping = None, {}, False

    # --- jump tables --------------------------------------------------------------------------------------------------------------------
    def _tables(self):
        """{computed jump: every address of its table}, where that is proved: the registers its address is made of, followed back along every way, come
        from LD rr,table (a run of words that are addresses of code, none of it written), and all targets the recording showed are in those runs"""
        inside, out = set(), {}
        for k in self.code:                              # behind the first byte of an instruction that ran: no code begins there
            if self.seen.start[self.at(k)]:
                inside.update(self.at(k, x) for x in range(1, self.ins(k)[0][0].n))
        for k in sorted(self.code):
            i = self.one(k)
            if i is None or i.kind not in ('ind', 'ret') or not self.went(k) or i.kind == 'ret' and not any(f[1][-1:] == ('?',) for f in self.code[k]):
                continue
            near = bytes(self.data[p] for p in (self.at(k - 2), self.at(k - 1))) if cpu(k) & 0x3FFF > 1 else b''
            self._goal = {cpu(t) for t in self.went(k)}
            runs = self._bases(k, inside, self._offsets if near == b'\x4E\x09' and i.kind == 'ind' else self._run_at)
            if runs and self._goal <= runs:
                got = {self.key(t, k) for t in runs}
                if None not in got:
                    out[k] = tuple(sorted(got | set(self.went(k))))
        return out

    def _run_at(self, a, k, inside):
        """The words from a on, as long as each is an address code can stand at; the first may be none (counted from 1). They end where code begins: at
        an instruction that ran, or at the target of one of them; or at a word that is no such address, if none of the four behind it is one (else
        there is a gap in the table, or its entries are wider: [])"""
        out, end, code = [], 0, 0x10000
        for n in range(128):
            p = [self.key(a + 2 * n + x & 0xFFFF, k) for x in (0, 1)]
            p = [self.at(x) if x is not None else None for x in p]
            if None in p or a + 2 * n + 1 >= code or self.seen.start[p[0]] or p[0] in inside:
                if n:
                    break
                continue
            if not end and any(self.seen.other[x] or x in self.stores for x in p):
                return []                                # a table that is written
            t = self.data[p[0]] | self.data[p[1]] << 8
            q = self.key(t, k)
            good = q is not None and (q in self.code or t >= 0x5B00 and self.at(q) not in inside and not self.later[self.at(q)])
            if end:
                if good and t >= 0x5B00:
                    return []
                if n - end == 4:
                    break
            elif good:
                out.append(t)
                if t > a + 2 * n and (n or self.seen.start[self.at(q)]):
                    code = min(code, t)
            elif n:
                end = n
        return out

    def _offsets(self, a, k, inside):
        """The same for ADD HL,BC / LD C,(HL) / ADD HL,BC / JP (HL): each byte is the way from itself to the code. The table lies somewhere in the 256
        bytes from a on: every address code can stand at, of each stretch without code that ran or a variable that holds a target seen"""
        out, group = set(), set()
        for x in range(257):
            q = self.key(a + x & 0xFFFF, k)
            p = self.at(q) if x < 256 and q is not None and cpu(q) >= 0x5B00 else None
            if p is None or self.seen.start[p] or p in inside or self.seen.other[p] or p in self.stores:
                out |= group if group & self._goal else set()
                group = set()
                continue
            t = self.key(cpu(q) + self.data[p] & 0xFFFF, k)
            if t is not None and (t in self.code or self.at(t) not in inside and not self.later[self.at(t)]):
                group.add(cpu(t))
        return out

    def _bases(self, k, inside, run_at):
        """All the words of the tables the jump k goes by, or None. want: the registers that make the address, or None for the word on the stack
        with `deep` others on it; followed back until LD rr,table gives them; inside: the routines entered from behind, (entry, the CALL)"""
        jump = self.one(k)
        todo, done, out = [(k, frozenset(jump.pair) if jump.kind == 'ind' else None, 0, ())], set(), set()
        while todo:
            at = n, want, deep, calls = todo.pop()
            if at in done:
                continue
            done.add(at)
            p = self.procs.get((n, None))
            back, sites = self.edges.get(n, ()), {(c[2][0], ()) for c in p.callers if c[1] is None} if p else ()
            if calls:
                sites = ((calls[-1][1], calls[:-1]),) if n == calls[-1][0] else ()
            if self.roots.get(n) or not back and not sites or len(done) > 600 or sites and want is None and not deep:
                return None
            todo += [(c, want, deep - (want is None), rest) for c, rest in sites]     # into the routine: as it was before the CALL
            for q in back:
                i, w, d = self.one(q), want, deep
                if i is None or w is None and i.kind in ('loadsp', 'setsp', 'sphl', 'incsp', 'decsp', 'addsp'):
                    return None
                pair = frozenset(i.pair)
                if i.kind == 'call':                     # the routine that came back: through it, from each RET
                    t = self.key(i.arg, q)
                    p = self.procs.get((t, None))
                    if p is None or p.events or p.unders or len(calls) > 3:
                        return None
                    if w is not None:
                        todo += [(f[0], w, 0, calls + ((t, q),)) for f in p.facts if not f[2] and self.ins(f[0])[0][0].kind == 'ret']
                        if not i.cond:
                            continue
                elif w is None:
                    if i.kind == 'push' and d or i.kind in ('pop', 'ret'):
                        d += 1 if i.kind != 'push' else -1
                    elif i.kind in ('push', 'exsp') and not d:
                        w = pair
                    if w and 'F' in w:
                        return None
                elif i.kind in ('exx', 'exaf'):
                    w = frozenset(_swapped(x, SWAP_X if i.kind == 'exx' else SWAP_A) for x in w)
                elif i.kind == 'exdehl':
                    w = frozenset({'D': 'H', 'E': 'L', 'H': 'D', 'L': 'E'}.get(x, x) for x in w)
                elif i.kind == 'pop' and w <= pair:
                    w, d = None, 0
                elif i.kind in ('pop', 'exsp', 'addsp') and w & pair or w & i.wr and i.load and len(i.load[1]) == 2:
                    return None                          # a pointer from memory: any table
                elif w & i.wr:
                    run = run_at(i.gives[1][0] | i.gives[1][1] << 8, q, inside) if i.gives and len(i.gives[0]) == 2 and w >= set(i.gives[0]) else []
                    if len(run) > 1:
                        out.update(run)
                        continue
                    w = w - i.wr | i.rd - {'IFF'} - set(FL) if not i.gives else w - i.wr
                    if not w:
                        return None
                todo.append((q, w, d, calls))
        return out

    def frames(self, k):
        """The routines the instruction at k is a part of -> {(entry, stk, sav)}"""
        return self.code.get(k) or {(None, (), None)}

    # --- who calls a routine -----------------------------------------------------------------------------------------------------------
    def callers(self, e):
        """-> ([(routine, back, stk, sav)], [(address, why the list is not whole)])"""
        if e in self.called:
            return self.called[e]
        out, doubt = set(), []
        p = self.procs.get((e, None))
        for c, pl, f, back in (p.callers if p else ()):
            if back is not None and pl is None:          # the callers' shapes, not a question asked before
                out.add((c, back, f[2], f[3]))
        if e is None or not out:
            doubt.append((e, {'start': 'the main program returns', 'handler': 'back to where the interrupt came', 'loose': 'no CALL of this routine is found',
                              None: 'no CALL of this routine is found'}[self.roots.get(e)]))
        elif self.roots.get(e) == 'handler':
            doubt.append((e, 'back to where the interrupt came'))
        if e is not None and cpu(e) in self.taken and cpu(e) >= 0x4000:
            k = self.taken[cpu(e)]
            doubt.append((k, 'the address of the routine 0x%04X is taken there: it may be entered by a computed jump' % cpu(e)))
        for k, what in self.looks_like(cpu(e)) if e is not None else ():
            doubt.append((k, 'bytes that look like a %s 0x%04X, in memory no path reaches' % (what, cpu(e))))
        self.called[e] = sorted(out, key=repr), doubt
        return self.called[e]

    def looks_like(self, a):
        """Memory no path reaches that would be a CALL or JP to a"""
        if self.raw is None:
            v, known = np.frombuffer(self.data, np.uint8), np.zeros(sim.SIZE, bool)
            for k in self.code:
                for x in range(self.ins(k)[0][0].n):
                    p = self.at(k, x)
                    if p is not None:
                        known[p] = True
            known[5 * 0x4000:5 * 0x4000 + 0x1B00] = True
            for lo, hi in self.skip:                     # the design's own pictures
                known[lo:hi] = True
            op = np.zeros(256, bool)
            op[[0xCD, 0xC3] + list(range(0xC2, 0x100, 8)) + list(range(0xC4, 0x100, 8))] = True
            at = np.nonzero(op[v[:-2]] & ~known[:-2] & ~known[1:-1] & ~known[2:])[0]
            self.raw = collections.defaultdict(list)
            for p in at.tolist():
                q = p >> 14
                if not self.is128 and q not in (0, 2, 5, 8) or p & 0x3FFF > 0x3FFD:
                    continue
                a0 = {2: 0x8000, 5: 0x4000, 8: 0, 9: 0}.get(q, 0xC000) + (p & 0x3FFF)
                self.raw[self.data[p + 1] | self.data[p + 2] << 8].append((q << 16 | a0, 'JP' if self.data[p] & 7 in (2, 3) else 'CALL'))
        return self.raw.get(a, [])

    # --- the question ------------------------------------------------------------------------------------------------------------------
    def closure(self, start):
        """The routines entered from there with the value -> (their events {(live or unk, address): why}, the places the value had)"""
        if start not in self.closed:
            todo, done, got = [start], {start}, {}
            while todo:
                q = todo.pop()
                for ev, why in self.procs[q].events.items():
                    got.setdefault(ev, why)
                for c in self.procs[q].kids - done:
                    done.add(c)
                    todo.append(c)
            self.closed[start] = got, {f[1] for q in done if q[1] is not None for f in self.procs[q].facts} - {None}
        return self.closed[start]

    def solve(self, entry, place):
        keep = self._value
        p = self.proc(entry, place)
        self._run()
        self._value = keep
        return p

    def handler(self, place):
        """What an interrupt does with a value in `place` -> [(live or unk, address, why)]"""
        if place not in self._handler:
            out = {}
            keep = self.procs, self.closed
            (self.procs, self.closed), self._hand = self.handlers, True      # their own: a handler may keep registers in memory
            for v in sorted(self.vectors):
                p = self.solve(v, place)
                for ev, why in self.closure((v, place))[0].items():
                    out.setdefault(ev, why)
                left = {r[1] for r in p.rets if type(r) is tuple}
                own = [i for k in self._own(v) for i in self.ins(k)[0] if i.load] if left else []
                if any(not any(0 <= a - i.load[0] < len(i.load[1]) for i in own) for a in left):
                    out.setdefault(('live', v), 'stored in memory by the interrupt handler, which does not load it back')
                for k in self.code if left else ():      # kept in memory, and named by other code
                    if k not in self._own(v):
                        for i in self.ins(k)[0]:
                            if i.load and any(0 <= a - i.load[0] < len(i.load[1]) for a in left):
                                out.setdefault(('live', k), 'read from where the interrupt handler keeps it')
                if p.unders:
                    out.setdefault(('unk', v), 'it takes its return address off the stack')
                if any(r != place for r in p.rets if r is not None and type(r) is not tuple):
                    out.setdefault(('unk', v), 'it gives the registers back in other places')
            (self.procs, self.closed), self._hand = keep, False
            self._handler[place] = [(w, k, why) for (w, k), why in out.items()]
        return self._handler[place]

    def _own(self, v):
        """The instructions of the handler v (its shape's, in the handlers' own list)"""
        self.solve(v, None)
        todo, done, out = [(v, None)], {(v, None)}, set()
        while todo:
            q = self.procs[todo.pop()]
            out |= {f[0] for f in q.facts}
            new = {c for c in q.kids if c[1] is None} - done
            done |= new
            todo += new
        return out

    def ask(self, exit_, place):
        """-> ('DEAD' | 'LIVE' | 'UNKNOWN', [(address, why, way)]): the value `place` holds when the game goes on at the key exit_"""
        if place in ('I', 'SP') and (place == 'SP' or self.im2):
            return 'LIVE', [(exit_, 'every stack instruction reads it' if place == 'SP' else 'the interrupts read it', ())]
        if self.size > FULL:                             # memory: the routines' shapes stay, answers of older questions go
            self.procs, self.closed, self.size = {q: p for q, p in self.procs.items() if q[1] is None}, {}, 0
            for p in self.procs.values():
                p.callers = {c for c in p.callers if c[1] is None}
        frames = self.frames(exit_)
        todo = collections.deque(((e, exit_, place, stk, sav), None) for e, stk, sav in sorted(frames, key=repr))
        came, unk, places, steps, many, ended = {}, {}, set(), 0, {}, set()

        def way(n):
            out = []
            while n is not None:
                out.append(n)
                n = came[n]
            out = out[::-1]
            turns = [a[1] for a, b in zip(out, out[1:]) if cpu(b[1]) - cpu(a[1]) not in (1, 2, 3, 4)]
            return tuple(turns)

        def live(k, why, n, more=()):
            return 'LIVE', [(k, why + (', in code no recording ran' if self.ran and not self.seen.start[self.at(k)] else ''), way(n) + more)]

        def asked(pl, n):
            if type(pl) is not tuple and pl not in places:
                places.add(pl)
                for what, k, why in self.handler(pl):
                    if what == 'live':
                        return live(k, 'the interrupt handler reads it', n)
                    unk.setdefault((k, 'in the interrupt handler: ' + why), n)
            return None
        while todo:
            node, parent = todo.popleft()
            if node in came:
                continue
            came[node] = parent
            steps += 1
            if unk and steps > ENOUGH:                   # not DEAD already; a LIVE one behind it is no longer looked for
                break
            if steps > MOST:
                unk[node[1], 'more than %d steps' % MOST] = node
                break
            e, k, pl, stk, sav = node
            n = many[k] = many.get(k, 0) + 1
            if n > 4 * SHAPES and (stk != ('F',) or sav):
                if held(stk, sav):
                    unk.setdefault((k, 'reached with over %d different stacks' % (4 * SHAPES)), node)
                else:
                    todo.append(((e, k, pl, ('F',), None), parent))
                continue
            hit = asked(pl, node)
            if hit:
                return hit
            self._value = True
            for o in self.flow(k, pl, stk, sav):
                if o[0] == 'go':
                    if o[2] is not None or held(o[3], o[4]):
                        todo.append(((e,) + o[1:], node))
                elif o[0] == 'live':
                    return live(k, o[1], node)
                elif o[0] == 'unk':
                    unk.setdefault((k, o[1]), node)
                elif o[0] == 'call':
                    t, back, p2, st, sv = o[1:]
                    for p2 in ((p2,) if p2 is not None else ()) + ((None,) if held(st, sv) else ()):
                        q = self.solve(t, p2)
                        got, been = self.closure((t, p2))
                        for x in been:
                            hit = asked(x, node)
                            if hit:
                                return hit
                        for (what, k2), why in got.items():
                            if what == 'live':
                                return live(k2, why, node, (k,))
                            unk.setdefault((k2, why), node)
                        for g in q.rets:
                            if back is not None and (g is not None or p2 is None):
                                todo.append(((e, back, g, st, sv), node))
                        for k2, g, push in q.unders:
                            if k2 is not None and (p2 is None or g is not None or type(push) is tuple):
                                todo.append(((e, k2, g if p2 is not None else None, _lent(st) + ((push,) if push else ()), sv), node))
                else:                                    # the end of the routine itself: behind every CALL of it
                    if (e, o, k in self.seen.succ and k) in ended:
                        continue
                    ended.add((e, o, k in self.seen.succ and k))
                    sites, doubt = self.callers(e)
                    for k2, why in doubt:
                        unk.setdefault((k2 if k2 is not None else k, why), node)
                    if o[0] == 'ret':
                        for c, back, st, sv in sites:
                            todo.append(((c, back, o[1], st, sv), node))
                        known = {back for f in self.frames(k) if not f[1] for _, back, _, _ in self.callers(f[0])[0]}
                        for t in self.went(k):           # seen, and by no CALL that is known
                            if t not in known:
                                for c, st, sv in sorted(self.frames(t), key=repr):
                                    todo.append(((c, t, o[1], st, sv), node))
                    else:
                        _, k2, g, push = o
                        for c, _, st, sv in sites:
                            if k2 is not None:
                                todo.append(((c, k2, g, _lent(st) + ((push,) if push else ()), sv), node))
        if unk:
            return 'UNKNOWN', [(k, why, way(n)) for (k, why), n in unk.items()]
        return 'DEAD', []

    def own_return(self, entry):
        """Does the routine leave its return address alone? -> like ask()"""
        q = self.solve(entry, None)
        got = self.closure((entry, None))[0]
        if q.unders:
            return 'LIVE', [(entry, 'it takes its return address off the stack', ())]
        return ('UNKNOWN', [(k, why, ()) for (_, k), why in got.items()]) if got else ('DEAD', [])


WORST = {'DEAD': 0, 'UNKNOWN': 1, 'LIVE': 2}


def of_design(d):
    """The Code of a design run (designcheck.Run), made once -> (Code, recordings that broke off)"""
    got = getattr(d, '_liveness', None)
    if got is None:
        seen, m0, broke = None, None, []
        for r in d.recs:
            s, m, e = watch(r)
            seen, m0 = (s, m) if seen is None else (seen.join(s), m0)
            broke += ['%s: %s' % (os.path.basename(r), e)] if e else []
        skip = []
        for bank, a, w, h, planes in d.conf.PICS:
            p = bank * 0x4000 + (a & 0x3FFF) if bank is not None else m0.ph(a)
            skip.append((p, p + w * h * planes))
        got = d._liveness = Code(m0, seen, skip), broke
    return got


def judge(code, exits, calls):
    """The design's claims {address: [names]} and its displaced CALLs {address: routine} read in the code
    -> ([(address, name, verdict, words)] not DEAD, {address: number of names DEAD}, {CALL: (verdict, words)})"""
    left, dead, own = [], {}, {}
    for a, names in exits.items():
        got = answers([code], a, names)
        left += [(a, n, v, words(v, why)) for n, (v, why) in got.items() if v != 'DEAD']
        dead[a] = sum(v == 'DEAD' for v, _ in got.values())
    for a, t in calls.items():
        k = code.key(t, code.key(a))
        got = code.own_return(k) if k is not None else ('UNKNOWN', [(t, 'its bank is not known', ())])
        own[a] = got[0], words(*got)
    return left, dead, own


def behind(code, a):
    """Where a hook over the three bytes at a goes on: behind the CALL it replaces or the whole instructions it covers; None: they jump"""
    k = a.bank << 16 | int(a) if hasattr(a, 'bank') else code.key(int(a))
    n = 0
    while k is not None and n < 3:
        i = code.one(k)
        if i is None or i.kind in ('jp', 'jr', 'ret', 'ind') or i.kind == 'call' and (n or i.n < 3):
            return None
        n += i.n
        k = code.after(k, i.n)
    return a + n if k is not None else None


def proposal(code, hooks):
    """-> ({address behind a hook: 'a f bc ..' (every register DEAD there)}, [hooks with no such address], {address: words of what is not known})"""
    out, none, open_ = {}, [], {}
    for h in hooks:
        a = behind(code, h)
        if a is None:
            none.append(h)
            continue
        got = answers([code], a)
        out[a] = ' '.join(n for n in ORDER if got[n][0] == 'DEAD')
        unk = [n for n in ORDER if got[n][0] == 'UNKNOWN']
        if unk:
            open_[a] = '%s: %s' % (' '.join(unk), words(*got[unk[0]], most=1))
    return out, none, open_


def answers(codes, exit_, names=ORDER):
    """{the design's register name: (verdict, [(address, why, way)])} at the address over several Code objects (one a recording): the worst"""
    out = {}
    for name in names:
        best = 'DEAD', []
        for c in codes:
            keys = [exit_.bank << 16 | int(exit_)] if hasattr(exit_, 'bank') else [p << 16 | int(exit_) for p in c.pages(int(exit_))]
            if not keys:
                keys, best = [], max(best, ('UNKNOWN', [(int(exit_), 'its bank is not known', ())]), key=lambda x: WORST[x[0]])
            for k in keys:
                for place in NAMES[name]:
                    best = max(best, c.ask(k, place), key=lambda x: WORST[x[0]])
        out[name] = best
    return out


def words(verdict, reasons, most=2):
    if verdict == 'DEAD':
        return 'DEAD'
    text = []
    for k, why, way in reasons[:most]:
        text.append('%s: %s%s' % (hx(k), why, ' (by way of %s)' % ' '.join(map(hx, way[:3] + way[-3:] if len(way) > 6 else way)) if way else ''))
    return '%s, %s%s' % (verdict, '; '.join(text), ' (+%d)' % (len(reasons) - most) if len(reasons) > most else '')


# --- against what a recording runs -----------------------------------------------------------------------------------------------------
class Steps:
    """Every instruction of some frames, in order: (key, Ins, SP, first byte read, how many, first byte written, how many, in a handler)"""

    def __init__(self, frames):
        self.frames, self.rows, self.kinds, self.back = frames, [], {}, None

    def settle(self, block):
        pass

    def interrupt(self, m, pc):
        self.back = m.peekw(m.R[sim.SP]), m.R[sim.SP] + 2 & 0xFFFF

    def step(self, m):
        if m.frame not in self.frames:
            if self.rows and self.rows[-1]:
                self.rows.append(None)                   # a gap
            return None
        rows, kinds, R, SP, block, ph = self.rows, self.kinds, m.R, sim.SP, m.block, m.ph

        def f(pc):
            p = ph(pc)
            b = bytes(block[p:p + 4]) if p & 0x3FFF < 0x3FFD else bytes(block[ph(pc + i & 0xFFFF)] for i in range(4))
            q = kinds.get(b)
            if q is None:
                q = kinds[b] = (Ins(b),) + sim.access(b)[1:]
            i, r, w = q
            r, w = r(R) if r else None, w(R) if w else None
            if self.back and pc == self.back[0] and R[SP] == self.back[1]:
                self.back = None
            rows.append((p >> 14 << 16 | pc, i, R[SP], r, w, self.back is not None))
        return f


def used(rows):
    """The instructions of a run, looked at from the end -> {key: places whose value was read afterwards before it was written}"""
    out, live, mem = collections.defaultdict(set), set(), {}
    for row in reversed(rows):
        if row is None:
            live, mem = set(), {}
            continue
        k, i, sp, r, w, inside = row
        kind = i.kind
        if kind == 'push':
            lo, hi = mem.pop(sp - 2 & 0xFFFF, None), mem.pop(sp - 1 & 0xFFFF, None)
            if hi:
                live.add(i.pair[0])
            if lo:
                live |= {i.pair[1]} if i.pair[1] != 'F' else set(FL) if '*' in lo else lo & set(FL)
        elif kind == 'pop':
            hi, lo = i.pair
            mem.pop(sp, None)
            mem.pop(sp + 1 & 0xFFFF, None)
            if hi in live:
                mem[sp + 1 & 0xFFFF] = {'*'}
            flags = live & set(FL) if lo == 'F' else {'*'} if lo in live else set()
            if flags:
                mem[sp] = flags
            live -= {hi, lo} if lo != 'F' else {hi} | set(FL)
        elif kind == 'exsp':
            hi, lo = i.pair
            was = mem.pop(sp, None), mem.pop(sp + 1 & 0xFFFF, None)
            for x, a in ((lo, sp), (hi, sp + 1 & 0xFFFF)):
                if x in live:
                    mem[a] = {'*'}
            live -= {hi, lo}
            live |= {x for x, y in zip((lo, hi), was) if y}
        elif inside and (i.store or i.load):             # a handler that keeps the registers in memory and brings them back
            nn, regs = i.store or i.load
            for x, q in enumerate(regs):
                a = nn + x & 0xFFFF
                if i.store:
                    live |= {q} if mem.pop(a, None) else set()
                elif q in live:
                    live.discard(q)
                    mem[a] = {'*'}
        elif kind in ('exx', 'exaf'):
            live = {_swapped(x, SWAP_X if kind == 'exx' else SWAP_A) for x in live}
        elif kind == 'exdehl':
            live = {{'D': 'H', 'E': 'L', 'H': 'D', 'L': 'E'}.get(x, x) for x in live}
        else:
            live = live - i.wr | i.rd - {'IFF', 'I', 'R'} | {x for x, to in i.also.items() if live & set(to)}
            if w:
                for x in range(w[1]):
                    mem.pop(w[0] + x & 0xFFFF, None)
            if r:
                for x in range(r[1]):
                    mem[r[0] + x & 0xFFFF] = {'*'}
        out[k] |= live
    return out


def compare(code, path, frames, most=400, only=None):
    """The answers of `code` against every register the recording reads in those frames -> (places asked, answers, DEAD ones,
    [(key, place) called DEAD and read])"""
    c = Steps(frames)
    sim.walk(path, (), None, c, last=max(frames) + 1)
    truth = used(c.rows)
    keys = sorted(truth) if only is None else [k for k in only if k in truth]
    keys = keys[::max(1, len(keys) // most)] if only is None else keys
    dead, n, wrong = 0, 0, []
    for k in keys:
        for place in PLACES:
            v = code.ask(k, place)[0]
            n += 1
            if v == 'DEAD':
                dead += 1
                if place in truth[k]:
                    wrong.append((k, place))
    return len(keys), n, dead, wrong


# --- self-check ------------------------------------------------------------------------------------------------------------------------
def _instructions(tries=2):
    """Ins against the simulator, every instruction in random states with each register and flag altered in turn: what it says is not read must
    change nothing else, what it says is written must not depend on it, and what it does not name must pass through. -> [problems]"""
    import random
    from .valueflow import _Bench
    rnd, bad = random.Random(11), []
    codes = [[a] for a in range(256) if a not in (0xCB, 0xDD, 0xED, 0xFD, 0x76)] + [[0xCB, a] for a in range(256)] + [[0xED, a] for a in range(0x40, 0xC0)]
    codes += [[p, a] for p in (0xDD, 0xFD) for a in range(256) if a not in (0xCB, 0xDD, 0xED, 0xFD, 0x76)] + [[p, 0xCB, 5, a] for p in (0xDD, 0xFD) for a in range(256)]
    mem = [rnd.randrange(256) for _ in range(65536)]
    bench = _Bench(mem, False)
    bits = dict(zip(F6, (1, 2, 4, 16, 64, 128)))
    index = {}
    for n, i in sim.NAMES.items():
        for x in NAMES.get(n, ()):
            index[x] = i, bits.get(x.rstrip("'"), 0xFF)
    index = {x: v for x, v in index.items() if x in PLACES and x.rstrip("'") != 'Fx'}
    moves = {'exx': SWAP_X, 'exaf': SWAP_A, 'exdehl': ('D', 'E', 'H', 'L')}

    def value(R, x):
        return R[index[x][0]] & index[x][1]
    for op in codes * tries:
        regs = [rnd.randrange(256) for _ in range(24)] + [0x8000, 0, 0, 1, 0, 0]
        regs[12], regs[13] = 0x9000 + rnd.randrange(0x800), 0
        for h in (2, 4, 6, 8, 10):
            regs[h] = rnd.choice((0x41, 0x52, 0xA3, 0xC4))
        code = [op[k] if k < len(op) else rnd.choice((0x43, 0xA7)) for k in range(4)]
        i = Ins(code)
        base, wrote = bench.run(regs, code)
        for x in index:
            if x in i.rd or i.kind in ('push', 'pop', 'exsp') and x.rstrip("'") in i.pair + (FL if 'F' in i.pair else ()):
                continue                                 # those are asked in the programs of selfcheck()
            now = list(regs)
            now[index[x][0]] ^= index[x][1]
            got, writes = bench.run(now, code)
            to = x
            if i.kind in ('exx', 'exaf') and x.rstrip("'") in moves[i.kind]:
                to = _swapped(x, moves[i.kind])
            elif i.kind == 'exdehl':
                to = {'D': 'H', 'E': 'L', 'H': 'D', 'L': 'E'}.get(x, x)
            wrong = [y for y in index if y != to and y not in i.also.get(x, ()) and value(got, y) != value(base, y)]
            wrong += [n for n, r in (('SP', 12), ('PC', 24)) if got[r] != base[r]] + (['memory'] if writes != wrote else [])
            if x in i.wr:
                wrong += [x + ' as written'] if value(got, x) != value(base, x) else []
            elif value(got, to) != value(now, x) and not (x in 'BC' and x in i.also):
                wrong.append(x + ' passing through')
            if wrong:
                bad.append('%s, %s altered: %s' % (bytes(op).hex(), x, ', '.join(wrong)))
                break
    return bad


def _made(blocks, handler=None, later=(), went=(), ran=(), i=None):
    """A made-up 48K program {address: [instructions or bytes]} -> its Code; handler: an address the interrupts were seen to go to, i: none was
    seen, and the state has IM 2 with this I"""
    from skoolkit.z80 import Assembler
    block = bytearray(sim.SIZE)
    block[0x20038:0x2003A] = b'\xFB\xC9'                 # the ROM's handler: EI / RET
    m = sim.M(block, [0] * 24 + [0x8000, 0, 1, 1, 0], 0, False)
    m.reg('sp', 0xFF00)
    if i is not None:
        m.reg('i', i)
        m.R[27] = 2
    for a, lines in blocks.items():
        for op in lines:
            b = Assembler().assemble(op, a) if isinstance(op, str) else op
            m.poke(a, *b)
            a += len(b)
    s = Seen()
    s.first = m.mem.copy()
    if handler is not None:
        s.vectors.add(m.ph(handler) >> 14 << 16 | handler)
    for k, v in dict(went).items():
        s.succ[m.ph(k) >> 14 << 16 | k] |= {m.ph(t) >> 14 << 16 | t for t in v}
    for a in later:
        s.other[m.ph(a)] = True
    for a in ran:
        s.start[m.ph(a)] = 1
    return Code(m, s.end(m))


def selfcheck():
    """-> what failed: every instruction against the simulator; made-up programs, each with a fault to find and its good twin; the comparison
    with a recording, right and with every answer turned to DEAD."""
    bad = ['liveness: ' + x for x in _instructions()[:5]]
    call = ['CALL 33024']                                # 0x8000: CALL 0x8100, the hook's place; its return address 0x8003
    leaf = {0x8100: ['RET']}

    def ask(what, blocks, want, at=0x8003, **kw):
        c = _made({**leaf, **blocks}, **kw)
        for name, (verdict, where) in want.items():
            got, why = answers([c], at, [name])[name]
            if got != verdict or where and where not in [cpu(k) for k, _, _ in why]:
                bad.append('liveness: %s, %s: %s, wanted %s%s' % (what, name, words(got, why), verdict, ' at 0x%04X' % where if where else ''))
    D, LV, U = ('DEAD', 0), 'LIVE', 'UNKNOWN'
    c = _made({**leaf, 0x8000: call + ['RET']})
    if c.flow(None, 'a', (), None)[0][0] != 'unk':
        bad.append('liveness: a place in a bank that is not known is not said')
    c._flow = lambda *a: [('go', None, 'a', (), None)]    # as a step that goes where no bank is known
    if c.flow(c.key(0x8000), 'a', (), None) != [('unk', 'after 0x8000 it goes on in a bank that is not known')]:
        bad.append('liveness: a way into a bank that is not known is followed')

    def table(before=(), between=()):                    # the jump by a table of three addresses at 0x8300, whose number is in (9000)
        return {0x8000: call + ['LD C,1', *before, 'LD A,(36864)', 'LD L,A', 'LD H,0', 'ADD HL,HL', 'LD DE,33536', 'ADD HL,DE', *between, 'LD A,(HL)', 'INC HL', 'LD H,(HL)',
                                'LD L,A', 'JP (HL)'],
                0x82F8: [bytes([0x30, 0x84] * 4 + [0, 0x84, 0x10, 0x84, 0x20, 0x84])], 0x8400: ['LD B,0', 'JP 32768'], 0x8410: ['LD B,1', 'JP 32768'],
                0x8420: ['LD A,B', 'JP 32768'], 0x8430: ['LD A,L', 'JP 32768'], 0x8500: ['LD HL,33540', 'RET']}
    ask('a jump table, one of its targets seen', table(), {'b': (LV, 0x8420), 'c': D, 'e': D}, went={0x8014: (0x8400,)})
    ask('a target seen that is not in the table', table(), {'b': (U, 0x8014), 'c': D}, went={0x8014: (0x8400, 0x8500)})
    ask('no target seen', table(), {'b': (U, 0x8014), 'c': D})
    beside = table(['LD IX,33528'])                      # another table just before it, whose address goes into a register the jump is not made of
    ask('a table of data beside the jump table', beside, {'b': (LV, 0x8420), 'c': D}, went={0x8018: (0x8400,)})
    if any(cpu(t) == 0x8430 for q in [_made({**leaf, **beside}, went={0x8018: (0x8400,)})] for v in q.tables.values() for t in v):
        bad.append('liveness: a table of data beside the jump table was taken for a part of it')
    ask('the address in the table moved by PUSH and POP, and a CALL that leaves it alone', table(between=['PUSH HL', 'CALL 33024', 'POP IX', 'PUSH IX', 'POP HL']),
        {'b': (LV, 0x8420), 'c': D}, went={0x801D: (0x8400,)})
    gap = {**table(), 0x8306: [bytes([0, 0, 0, 0, 0x30, 0x84])]}                                   # no fourth and fifth address, but a sixth
    ask('a table that goes on behind a word that is no address', gap, {'l': D, 'b': (U, 0x8014)}, went={0x8014: (0x8400, 0x8410)})
    close = {**table(), 0x8304: [bytes([6, 0x83]), 'LD A,B', 'LD (33840),A', 'JP 32768'], 0x8430: ['LD A,C', 'JP 32768']}     # the third is the code just behind it
    ask('a table that ends where one of its targets begins', close, {'b': (LV, 0x8306), 'c': D}, went={0x8014: (0x8400,)})
    if [len(v) for v in _made({**leaf, **close}, went={0x8014: (0x8400,)}).tables.values()] != [3]:
        bad.append('liveness: the code behind a jump table was taken for a part of it')
    ask('one of the table\'s targets jumps by an address of its own', {**table(), 0x8420: ['LD HL,(36864)', 'JP 32784']}, {'b': (U, 0x8014), 'c': D}, went={0x8014: (0x8400,)})
    ask('a CALL that changes the address in the table', table(between=['CALL 34048']), {'b': (U, 0x8017), 'c': D}, went={0x8017: (0x8400,)})
    rare = call + ['LD A,(36864)', 'CP 7', 'JR NZ,32780']                                       # 0x800B: the instruction behind the rare branch
    ask('a read behind a rare branch', {0x8000: rare + ['LD C,B', 'LD BC,0', 'JP 32768']}, {'b': (LV, 0x800A), 'c': D, 'a': D, 'f': D, 'd': D})
    ask('the same without the read', {0x8000: rare + ['NOP', 'LD BC,0', 'LD DE,0', 'JP 32768']}, {'b': D, 'c': D, 'd': D})
    ask('a flag used after two jumps', {0x8000: call + ['JP 33280'], 0x8200: ['JP 33536'], 0x8300: ['LD B,1', 'JR C,33541', 'XOR A', 'JP 32768']},
        {'cf': (LV, 0x8302), 'zf': D, 'f': (LV, 0x8302), 'a': D, 'b': D})
    deep = {0x8000: ['CALL 33536', 'LD A,E', 'LD DE,0', 'LD HL,0', 'JP 32768'], 0x8300: ['CALL 33280', 'LD D,1', 'RET'], 0x8200: call + ['LD H,2', 'RET']}
    ask('a register read only in the caller\'s caller', deep, {'e': (LV, 0x8003), 'd': D, 'h': D, 'l': D}, at=0x8203)
    ask('EXX', {0x8000: call + ['EXX', 'LD B,1', 'LD C,D', 'EXX', 'LD A,B', 'LD BC,0', 'JP 32768']}, {'b': (LV, 0x8008), '^b': D, '^d': (LV, 0x8006), 'c': D})
    ask('EX DE,HL and EX AF,AF\'', {0x8000: call + ['EX DE,HL', "EX AF,AF'", 'LD A,D', 'LD HL,0', 'LD DE,0', 'JP 32768']}, {'h': (LV, 0x8005), 'd': D, 'l': D, '^a': D, 'e': D})
    ask('a computed jump', {0x8000: call + ['LD HL,(36864)', 'LD B,1', 'JP (HL)']}, {'c': (U, 0x8008), 'b': D, 'h': D, 'd': (U, 0x8008)})
    shared = {0x8000: ['CALL 33280', 'LD BC,0', 'JP 32768'], 0x81FE: ['LD A,1'], 0x8200: call + ['LD D,1', 'RET']}
    ask('a routine whose callers are known', shared, {'b': D, 'd': D}, at=0x8203)
    ask('the same, entered also from code that ran and nobody knows how', shared, {'b': (U, 0x81FE), 'd': D}, at=0x8203, ran=(0x81FE,))
    ask('a value pushed for RET', {0x8000: call + ['PUSH HL', 'RET']}, {'h': (LV, 0x8004), 'b': (U, 0x8004)})
    ask('an address pushed for RET', {0x8000: call + ['LD HL,33536', 'PUSH HL', 'RET'], 0x8300: ['LD A,B', 'LD BC,0', 'LD A,0', 'JP 32768']}, {'b': (LV, 0x8300), 'c': D, 'a': D})
    ask('a jump whose target the game writes', {0x8000: call + ['LD HL,(36864)', 'LD (32780),HL', 'LD B,1', 'JP 32768']}, {'c': (U, 0x800B), 'b': D})
    ask('the same with a number it knows', {0x8000: call + ['LD HL,33536', 'LD (32780),HL', 'LD B,1', 'JP 32768'], 0x8300: ['LD A,C', 'LD BC,0', 'JP 32768']},
        {'c': (LV, 0x8300), 'b': D})
    ask('an instruction the game writes', {0x8000: call + ['LD A,(36864)', 'LD (32777),A', 'NOP', 'LD BC,0', 'LD A,0', 'JP 32768']}, {'c': (U, 0x8009), 'a': D})
    ask('a number to load the game writes', {0x8000: call + ['LD A,(36864)', 'LD (32778),A', 'LD B,1', 'LD C,1', 'LD A,0', 'JP 32768']}, {'c': D, 'a': D, 'b': D})
    loop = {0x8000: call + ['LD HL,0', 'LD BC,0', 'JP 32768']}
    ask('a handler that does not save HL', {**loop, 0x9500: ['PUSH AF', 'INC HL', 'POP AF', 'EI', 'RET']}, {'h': (LV, 0x9501), 'b': D}, handler=0x9500)
    ask('the same, no interrupt seen', {**loop, 0x9500: ['PUSH AF', 'INC HL', 'POP AF', 'EI', 'RET'], 0x90FF: [bytes([0, 0x95])]}, {'h': (LV, 0x9501), 'b': D}, i=0x90)
    ask('a handler that saves HL', {**loop, 0x9500: ['PUSH HL', 'LD HL,1', 'POP HL', 'EI', 'RET']}, {'h': D, 'b': D}, handler=0x9500)
    kept = ['LD (37376),HL', 'LD HL,1', 'LD HL,(37376)', 'EI', 'RET']
    ask('a handler that keeps HL in memory', {**loop, 0x9500: kept}, {'h': D, 'b': D}, handler=0x9500)
    ask('the same, and the game reads it there', {0x8000: call + ['LD HL,0', 'LD BC,(37376)', 'JP 32768'], 0x9500: kept}, {'h': (LV, 0x8006), 'b': D}, handler=0x9500)
    ask('a handler that only stores HL', {**loop, 0x9500: ['LD (37376),HL', 'EI', 'RET']}, {'h': (LV, 0x9500), 'b': D}, handler=0x9500)
    ask('PUSH and POP', {0x8000: call + ['PUSH BC', 'LD BC,0', 'POP BC', 'LD A,B', 'LD BC,0', 'PUSH DE', 'POP HL', 'LD A,L', 'LD DE,0', 'LD HL,0', 'JP 32768']},
        {'b': (LV, 0x8008), 'c': D, 'e': (LV, 0x800E), 'd': D, 'h': D})
    leak = {0x8000: call + ['LD B,1', 'PUSH HL', 'LD A,(36864)', 'OR A', 'JR Z,32768', 'LD C,1', 'JP 32768']}
    ask('a loop that leaves a word on the stack each time', leak, {'b': D, 'a': D, 'c': D, 'h': (U, 0x8006)})
    ask('the same, with a RET', {0x8000: leak[0x8000][:-2] + ['RET']}, {'b': D, 'a': D, 'c': (U, 0x800C)})
    loops = {0x8000: call + ['PUSH DE', 'CALL 33536', 'POP DE', 'LD DE,0', 'LD HL,0', 'JP 32768'], 0x8300: ['LD B,3', 'PUSH HL', 'DJNZ 33538', 'LD B,3', 'POP HL', 'DJNZ 33543', 'RET']}
    ask('a loop of PUSH and one of POP', loops, {'d': (U, 0x830A), 'b': D})
    ask('a caller that pushed', {0x8000: ['CALL 33536', 'JP 32768'], 0x8300: ['PUSH BC', 'CALL 33280', 'POP BC', 'LD A,C', 'RET'], 0x8200: call + ['RET']},
        {'c': D, 'b': D, 'd': D}, at=0x8203)
    ask('an inline text', {0x8000: call + ['LD B,1', 'CALL 33536', b'AB', 'LD A,C', 'LD BC,0', 'JP 32768'], 0x8300: ['POP HL', 'INC HL', 'INC HL', 'JP (HL)']},
        {'c': (U, 0x8303), 'b': D, 'h': D})
    copy = ['LD (36880),SP', 'LD SP,36900', 'POP HL', 'LD SP,(36880)', 'LD DE,0', 'RET']
    ask('a copy through the stack pointer', {0x8000: ['CALL 33280', 'LD A,C', 'LD BC,0', 'JP 32768'], 0x8200: call + copy}, {'c': (LV, 0x8003), 'b': D, 'h': D, 'd': D}, at=0x8203)
    lost = copy[:3] + ['LD HL,(36882)', 'LD (36880),HL'] + copy[3:]
    ask('the same, and the word SP was kept in is written', {0x8000: ['CALL 33280', 'LD A,C', 'LD BC,0', 'JP 32768'], 0x8200: call + lost}, {'c': (U, 0x8218), 'd': D}, at=0x8203)
    fill = ['LD (36880),SP', 'LD SP,22528', 'LD B,20'] + ['PUSH HL'] * 15 + ['DEC SP', 'DEC SP', 'DJNZ 33290', 'LD SP,(36880)', 'RET']
    ask('a picture filled by PUSH, with gaps', {0x8000: ['CALL 33280', 'LD A,C', 'LD BC,0', 'JP 32768'], 0x8200: call + fill}, {'c': (LV, 0x8003), 'b': D, 'h': (LV, 0x821B)},
        at=0x8203)
    ask('PUSH onto the screen', {0x8000: call + ['LD SP,22528', 'PUSH BC', 'LD SP,0', 'LD BC,0', 'JP 32768']}, {'b': (LV, 0x8007)})
    ask('memory filled later', {0x8000: call + ['LD B,1', 'CALL 33536', 'LD C,1', 'JP 32768'], 0x8300: ['RET']}, {'c': (U, 0x8300), 'b': D}, later=(0x8300,))
    ask('bytes that look like a CALL', {0x8000: ['CALL 33280', 'LD BC,0', 'JP 32768'], 0x8200: call + ['LD D,1', 'RET'], 0xA000: ['CALL 33280', 'LD A,B']},
        {'b': (U, 0xA000), 'd': D}, at=0x8203)
    ask('LDI and its count', {0x8000: call + ['LDI', 'LD BC,0', 'LD DE,0', 'LD HL,0', 'JP 32768']}, {'c': D, 'b': D, 'd': (LV, 0x8003)})
    ask('the count of LDI, looked at', {0x8000: call + ['LDI', 'LD BC,0', 'JP PE,32768', 'JP 32768']}, {'c': (LV, 0x8008), 'b': (LV, 0x8008)})
    ask('LDIR', {0x8000: call + ['LDIR', 'LD BC,0', 'JP 32768']}, {'c': (LV, 0x8003), 'b': (LV, 0x8003)})
    c = _made({0x8000: ['JP 32768'], 0x5000: ['PUSH BC', 'LD B,0', 'CALL 41216', 'POP BC', 'JP 32768'], 0xA100: ['LD D,1', 'RET']})
    c.ask(c.key(0x5000), 'B')                            # code no path reaches: a question there must not make its routines look known
    if c.ask(c.key(0xA102), 'C')[0] != 'UNKNOWN':
        bad.append('liveness: a routine nobody calls, after another question went through it: not UNKNOWN')
    import tempfile
    from .designcheck import _play
    ram = bytearray(49152)                               # DI / LD B,3 / LD HL,9000 / LD (HL),B / DJNZ / PUSH AF / XOR A / POP AF / JR 8001
    ram[0x4000:0x400E] = bytes([0xF3, 0x06, 3, 0x21, 0, 0x90, 0x70, 0x10, 0xFD, 0xF5, 0xAF, 0xF1, 0x18, 0xF3])
    with tempfile.TemporaryDirectory() as folder:
        rec = _play(folder, 'loop', ram, 6, ['pc=32768', 'sp=65000'])
        s, m0, e = watch(rec)
        c = Code(m0, s)
        n, _, dead, wrong = compare(c, rec, {2, 3})
        if e or n < 8 or not dead or wrong:
            bad.append('liveness: a recording against the answers: %s places, %s DEAD, wrong %s %s' % (n, dead, wrong, e))
        c.ask = lambda k, place: ('DEAD', [])
        if not compare(c, rec, {2, 3})[3]:
            bad.append('liveness: every answer turned to DEAD, and the comparison with the recording did not see it')
    return bad


def main(argv):
    import glob
    from .designfile import num
    if '--selfcheck' in argv:
        bad = selfcheck()
        print('\n'.join(bad + ['liveness selfcheck: %s' % ('FAIL (%d)' % len(bad) if bad else 'PASS')]))
        return bool(bad)
    args = [a for a in argv if not a.startswith('--')]
    if not args or len(args) < 2 and '--compare' not in argv:
        print(__doc__)
        return 2
    path = args[0]
    if not os.path.isfile(path):
        got = sorted(glob.glob(os.path.join(os.environ.get('NEXCLASH_RECORDINGS', '.'), path, '*.rzx')))
        if not got:
            print('no file and no recording of that name: ' + path)
            return 2
        path = next((g for g in got if os.path.basename(g) == args[0] + '.rzx'), got[0])
    seen, m0, broke = watch(path)
    code = Code(m0, seen)
    if broke:
        print('the recording broke off: ' + broke)
    if '--compare' in argv:
        total = len(sim.recframes(path))
        frames = {a + i for a in np.linspace(min(100, total // 4), max(1, total - 20), 10).astype(int).tolist() for i in range(12)}
        n, answers_, dead, wrong = compare(code, path, frames)
        print('%d places, %d answers, %d DEAD, %d of them read by the recording%s' % (n, answers_, dead, len(wrong), ': ' + ', '.join('%s %s' % (hx(k), p) for k, p in wrong[:20]) if wrong else ''))
        return bool(wrong)
    for a in args[1:]:
        got = answers([code], num(a))
        print('%s  dead: %s' % (a, ' '.join(n for n in ORDER if got[n][0] == 'DEAD') or '-'))
        for n in ORDER:
            if got[n][0] != 'DEAD':
                print('    %-4s %s' % (n, words(*got[n])))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
