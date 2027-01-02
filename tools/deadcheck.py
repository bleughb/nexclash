"""Which registers does a build give the game back changed, and does the game read them? (48K and 128K)

    python tools/deadcheck.py SNAPSHOT BUILD.nex [--rzx REC] [--start S] [--keys K] [--frames N] [--samples N] [--game NAME] [--plain PLAIN.nex]
    python tools/deadcheck.py --selfcheck        a planted loss of IX (FAULT) and a changed register nothing reads (PASS)

A verify compares only what its engine names. This one names nothing and needs no engine: the original replays (the recording,
else the snapshot with its start keys); where it runs an instruction the build changed (a patched site: the bytes that differ
between the snapshot's RAM and the booted build's), the state is copied into the build's machine (its own pages and Next
registers stay), the build runs to where it is back in the game's own unchanged code with the stack at or above the entry's, a
copy of the original runs to the same PC and SP, and every register is compared: A, F by flag, BC, DE, HL, IX, IY, the
alternates, I, IFF, IM (R and the flags' bits 3 and 5 apart). For each that differs the original is then followed from that
exit: read before it is written = FAULT (a register saved to memory counts as read; PUSH and POP are followed). I, IFF and IM
differing are faults as they are. A hook that hands the game another value on purpose (a buffer's address) is declared in the
notes, one line a site: `- Register changed on purpose: 0x87A2 HL: <why>` (read with --game). Every few hundred arrivals a site is sampled, spread over the run.

A snapshot that waits for its tape does not hold the game yet (the notes' `- Pace original: plain`): --plain names the build without
sprites, which does, and the patched sites are the bytes that differ between those two.

A build that uses the zxnDMA runs where the simulator has it (the CPU's registers are the same either way).
Not covered: interrupts inside a measured hook (none are taken), hooks in the ROM's addresses alone, a routine that does not come
back without an interrupt (counted as `no exit`), sites the run never reaches, and a site where only an instruction's operand differs (not a jump or call). A PASS is a PASS for what the lines list.
A read is no fault when the build holds the original's value on reaching the reader, or when the value changes nothing there
(a carry rotated in and masked off); IFF given back different just before the game's own DI or EI is none. A later hook that
gives a register back, but waits for the video line first, is not followed that far: declare it in the notes.
Exit 0 PASS, 1 FAULT (with --game NAME of docs/dead_legacy.json: WARN, exit 0), 2 not run."""
import argparse
import collections
import json
import os
import re
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
LEGACY = os.path.join(ROOT, 'docs', 'dead_legacy.json')
FRAMES = 6000               # of the recording: about a minute; --frames for more
FREE_FRAMES = 3000          # without a recording
SAMPLES = 200               # arrivals measured at each site
SECONDS = 240               # the measuring replay stops after this (what was measured is reported)
RUN_LIMIT = 150000          # instructions one hooked routine may run
WATCH_LIMIT = 20000         # instructions a changed register is followed
NEAR = 0x20                 # bytes the stack can stand above a routine's entry when it has returned
GIVE_UP = 8                 # arrivals in a row without an exit: the site is not sampled further
GAP = 16                    # bytes equal by chance inside the build's own code
MAX_ENTRIES = 80
DECLARE = 'Register changed on purpose:'

FLAGS = (('Fc', 1), ('Fn', 2), ('Fp', 4), ('Fh', 0x10), ('Fz', 0x40), ('Fs', 0x80))
REG = {'A': 0, 'B': 2, 'C': 3, 'D': 4, 'E': 5, 'H': 6, 'L': 7, 'IXh': 8, 'IXl': 9, 'IYh': 10, 'IYl': 11,
       "A'": 16, "B'": 18, "C'": 19, "D'": 20, "E'": 21, "H'": 22, "L'": 23}
FIXED = {'I': 14, 'IFF': 26, 'IM': 27}          # no instruction stream decides their use: a difference is a fault
SWAPPED = {'B', 'C', 'D', 'E', 'H', 'L'}
ACC = {'A'} | {f for f, _ in FLAGS}


# ------------------------------------------------------------------ one instruction: what it reads and writes

R8 = ['B', 'C', 'D', 'E', 'H', 'L', None, 'A']
RP = [('B', 'C'), ('D', 'E'), ('H', 'L'), ()]
ALLF = frozenset(f for f, _ in FLAGS)
NOTC = ALLF - {'Fc'}
CC = ['Fz', 'Fz', 'Fc', 'Fc', 'Fp', 'Fp', 'Fs', 'Fs']


def length(b0, b1):
    """Bytes of the instruction starting b0 b1."""
    if b0 in (0xDD, 0xFD):
        if b1 in (0xDD, 0xFD, 0xED):
            return 1
        if b1 == 0xCB:
            return 4
        x, y, z = b1 >> 6, b1 >> 3 & 7, b1 & 7
        d = (x == 1 and (y == 6) != (z == 6)) or (x == 2 and z == 6) or (x == 0 and y == 6 and z in (4, 5, 6))
        return 1 + length(b1, 0) + d
    if b0 == 0xED:
        return 4 if b1 & 0xC7 == 0x43 else 2
    if b0 == 0xCB:
        return 2
    x, y, z = b0 >> 6, b0 >> 3 & 7, b0 & 7
    if x == 0:
        if z == 0:
            return 1 if y < 2 else 2
        if z == 1:
            return 1 if y & 1 else 3
        if z == 2:
            return 3 if y >= 4 else 1
        return 2 if z == 6 else 1
    if x == 3:
        if z in (2, 4) or (z == 3 and y == 0) or (z == 5 and y == 1):
            return 3
        return 2 if z == 6 or (z == 3 and y in (2, 3)) else 1
    return 1


def operand_only(o, b):
    """o, b: the original's and the build's four bytes at a site. True when the build keeps the instruction and changes only its
    operand, and it is no jump or call: an address or a number retargeted, which the code after it is meant to get."""
    k = 1 if o[0] in (0xDD, 0xFD, 0xED, 0xCB) else 0
    if o[:k + 1] != b[:k + 1]:
        return False
    op = o[0]
    control = op in (0x10, 0x18, 0x20, 0x28, 0x30, 0x38, 0xC3, 0xCD) or op & 0xC7 in (0xC2, 0xC4)
    return not control and length(o[0], o[1]) > k + 1


def decode(m, pc):
    """-> (registers read, registers written, None | 'exx' | 'exaf' | 'exdehl' | ('push' | 'pop', registers))."""
    def b(i):
        return m[(pc + i) & 0xFFFF]
    op, i, ix = b(0), 0, None
    while op in (0xDD, 0xFD) and i < 4:
        ix = 'IX' if op == 0xDD else 'IY'
        i += 1
        op = b(i)
    H = ('H', 'L') if ix is None else (ix + 'h', ix + 'l')
    rd, wr = set(), set()

    def reg(n):
        return H[0] if n == 4 else H[1] if n == 5 else R8[n]

    def pair(p):
        return set(H) if p == 2 else set(RP[p])

    def af():
        return {'A'} | ALLF
    if op == 0xCB:
        o = b(i + 2) if ix else b(i + 1)
        x, y, z = o >> 6, o >> 3 & 7, o & 7
        if ix:
            rd |= set(H)
            if x != 1 and z != 6:
                wr.add(R8[z])
        elif z == 6:
            rd |= {'H', 'L'}
        else:
            rd.add(R8[z])
            if x != 1:
                wr.add(R8[z])
        if x == 0:
            wr |= ALLF
            if y in (2, 3):
                rd.add('Fc')
        elif x == 1:
            wr |= NOTC
        return rd, wr, None
    if op == 0xED:
        o = b(i + 1)
        x, y, z = o >> 6, o >> 3 & 7, o & 7
        p, q = y >> 1, y & 1
        if x == 1:
            if z == 0:
                rd |= {'B', 'C'}
                wr |= NOTC
                if y != 6:
                    wr.add(R8[y])
            elif z == 1:
                rd |= {'B', 'C'}
                if y != 6:
                    rd.add(R8[y])
            elif z == 2:
                rd |= {'H', 'L', 'Fc'} | set(RP[p] if p < 3 else ())
                wr |= {'H', 'L'} | ALLF
            elif z == 3:
                (wr if q else rd).update(RP[p] if p < 3 else ())
            elif z == 4:
                rd.add('A')
                wr |= af()
            elif z == 7:
                if y in (0, 1):
                    rd.add('A')
                elif y in (2, 3):
                    wr |= {'A'} | NOTC
                elif y in (4, 5):
                    rd |= {'A', 'H', 'L'}
                    wr |= {'A'} | NOTC
        elif x == 2 and z <= 3 and y >= 4:
            rd |= {'B', 'C', 'H', 'L'}
            wr |= {'B', 'H', 'L'}
            if z == 0:
                rd |= {'D', 'E'}
                wr |= {'D', 'E', 'C', 'Fh', 'Fp', 'Fn'}
            elif z == 1:
                rd.add('A')
                wr |= {'C'} | NOTC
            else:
                wr |= ALLF
            if y < 6 and z < 2:                        # LDI CPI LDD CPD: BC only counts itself down
                rd -= {'B', 'C'}
                wr -= {'B', 'C'}
        return rd, wr, None
    x, y, z = op >> 6, op >> 3 & 7, op & 7
    p, q = y >> 1, y & 1
    mem = set(H)                                           # (HL) or (IX+d): the address register is read
    if x == 1:
        if op != 0x76:
            if y == 6:
                rd |= mem | {R8[z]}
            elif z == 6:
                rd |= mem
                wr.add(R8[y])
            else:
                rd.add(reg(z))
                wr.add(reg(y))
    elif x == 2 or x == 3 and z == 6:
        rd.add('A')
        if x == 2:
            rd |= mem if z == 6 else {reg(z)}
        if y in (1, 3):
            rd.add('Fc')
        wr |= ALLF
        if y != 7:
            wr.add('A')
        if op in (0x97, 0xAF):                             # SUB A, XOR A: A's old value is not used
            rd.discard('A')
        if op == 0x9F:                                     # SBC A,A
            rd.discard('A')
    elif x == 0:
        if z == 0:
            if y == 1:
                return rd, wr, 'exaf'
            if y == 2:
                rd.add('B')
                wr.add('B')
            elif y >= 4:
                rd.add(CC[y - 4])
        elif z == 1:
            if q == 0:
                wr |= pair(p)
            else:
                rd |= pair(2) | pair(p)
                wr |= pair(2) | {'Fc', 'Fn', 'Fh'}
        elif z == 2:
            if p < 2:
                rd |= set(RP[p])
                (wr if q else rd).add('A')
            elif p == 2:
                (wr if q else rd).update(H)
            else:
                (wr if q else rd).add('A')
        elif z == 3:
            rd |= pair(p)
            wr |= pair(p)
        elif z in (4, 5):
            if y == 6:
                rd |= mem
            else:
                rd.add(reg(y))
                wr.add(reg(y))
            wr |= NOTC
        elif z == 6:
            if y == 6:
                rd |= mem
            else:
                wr.add(reg(y))
        elif y < 4:
            rd.add('A')
            wr |= {'A', 'Fc', 'Fn', 'Fh'}
            if y >= 2:
                rd.add('Fc')
        elif y == 4:
            rd |= {'A', 'Fc', 'Fh', 'Fn'}
            wr |= {'A'} | ALLF - {'Fn'}
        elif y == 5:
            rd.add('A')
            wr |= {'A', 'Fh', 'Fn'}
        elif y == 6:
            wr |= {'Fc', 'Fh', 'Fn'}
        else:
            rd.add('Fc')
            wr |= {'Fc', 'Fh', 'Fn'}
    else:
        if z in (0, 2, 4):
            rd.add(CC[y])
        elif z == 1:
            if q == 0:
                rr = set(H) if p == 2 else af() if p == 3 else set(RP[p])
                return rd, rr, ('pop', tuple(sorted(rr)))
            if p == 1:
                return rd, wr, 'exx'
            if p >= 2:
                rd |= set(H)
        elif z == 3:
            if y == 2:
                rd.add('A')
            elif y == 3:
                rd.add('A')
                wr.add('A')
            elif y == 4:
                rd |= set(H)
                wr |= set(H)
            elif y == 5:
                return {'D', 'E', 'H', 'L'}, {'D', 'E', 'H', 'L'}, 'exdehl'
        elif z == 5 and q == 0:
            rr = set(H) if p == 2 else af() if p == 3 else set(RP[p])
            return rr, set(), ('push', tuple(sorted(rr)))
    return rd, wr, None


class Follow:
    """The original from a hook's exit: which of the changed registers it reads before it writes them."""

    def __init__(self):
        self.bank = {'x': 0, 'a': 0}
        self.watches = []                       # [site, pending physical names, age, {stack addr: ...}, {physical: name}]
        self.read = collections.defaultdict(lambda: [0, collections.Counter()])      # (site, name) -> times, readers

    def phys(self, r):
        base = r.rstrip("'")
        kind = 'x' if base in SWAPPED else 'a' if base in ACC else None
        return r if kind is None else base + "'" * (self.bank[kind] ^ (r != base))

    def watch(self, site, names, proof=None):
        """proof(name) False: the value is read and changes nothing (Proof)."""
        by = {self.phys(r): r for r in names}
        self.watches.append([site, set(by), 0, {}, by, proof])

    def step(self, pc, mem, sp):
        if not self.watches:
            return
        rd, wr, kind = decode(mem, pc)
        if kind == 'exx':
            self.bank['x'] ^= 1
        elif kind == 'exaf':
            self.bank['a'] ^= 1
        for w in self.watches[:]:
            site, pend, _, saved, names, proof = w

            def used(p):
                if proof and not proof(names.get(p, p), p, pc, sp):
                    return
                e = self.read[site, names.get(p, p)]
                e[0] += 1
                e[1][pc] += 1
            if isinstance(kind, tuple):
                if kind[0] == 'push':
                    saved[(sp - 2) & 0xFFFF] = (kind[1], {r for r in kind[1] if self.phys(r) in pend})
                else:
                    was = saved.pop(sp, None)
                    for r in wr:
                        pend.discard(self.phys(r))
                    if was and was[1]:
                        if was[0] == kind[1]:
                            pend |= {self.phys(r) for r in was[1]}
                        else:                              # into another pair: a use
                            for r in was[1]:
                                used(self.phys(r))
            elif kind == 'exdehl':
                d, h = [self.phys('D'), self.phys('E')], [self.phys('H'), self.phys('L')]
                had_d, had_h = [x in pend for x in d], [x in pend for x in h]
                for names_, flags in ((d, had_h), (h, had_d)):
                    for n, f in zip(names_, flags):
                        (pend.add if f else pend.discard)(n)
            else:
                for r in rd:
                    p = self.phys(r)
                    if p in pend:
                        used(p)
                        pend.discard(p)
                for r in wr:
                    pend.discard(self.phys(r))
            w[2] += 1
            if not pend and not any(v[1] for v in saved.values()) or w[2] > WATCH_LIMIT:
                self.watches.remove(w)


# ------------------------------------------------------------------ the two machines

BASE48 = {5: 0x4000, 2: 0x8000, 0: 0xC000}
PAGES48 = {2: 10, 3: 11, 4: 4, 5: 5, 6: 0, 7: 1}


def banks_of(mem, is128):
    """A machine's RAM as {bank: bytes-like of 16K} (a view where the memory has banks)."""
    if is128:
        return {b: mem.banks[b] for b in range(8)}
    mem = flat(mem)
    return {b: bytes(mem[a:a + 0x4000]) for b, a in BASE48.items()}


def flat(mem):
    """64K that can be sliced: a recording of a 48K game on a 128K machine gives a paged memory."""
    pages = getattr(mem, 'memory', None)
    return mem if pages is None else [*pages[0], *pages[1], *pages[2], *pages[3]]


class Inputs:
    """Both machines read the same: no key, joystick idle; every other port is the machine's own."""

    def __init__(self, inner):
        self.inner = inner

    def read_port(self, regs, port):
        if not port & 1:
            return 0xBF
        if port & 0xFF == 0x1F:
            return 0
        return self.inner.read_port(regs, port) if self.inner is not None else 0xFF

    def write_port(self, regs, port, value, *x):
        if self.inner is not None:
            self.inner.write_port(regs, port, value, *x)


class Build:
    """The booted build. state(): the game's RAM copied in, the build's own bytes kept."""

    def __init__(self, sim, st, ram, is128, hook_code=None):
        """ram: {bank: the snapshot's 16K}. st None: a flat 48K build (the self-check)."""
        self.sim, self.st, self.is128, self.hook_code = sim, st, is128, hook_code
        have = {b: self.bank(b) for b in ram}
        self.own, self.changed = {}, {}
        for b, data in ram.items():
            skip = 0x1B00 if b == 5 else 0                     # the screen: always the original's
            diff = [i for i in range(skip, 0x4000) if have[b][i] != data[i]]
            self.changed[b] = diff
            filled = set(diff)
            for i, j in zip(diff, diff[1:]):
                if j - i <= GAP:
                    filled.update(range(i, j))
            self.own[b] = filled
        self.boot = self.save()
        if st is not None:
            sim.set_tracer(Inputs(sim.tracer))
        else:
            sim.set_tracer(Inputs(None))

    def bank(self, b):
        if self.st is None:
            return bytes(list.__getitem__(self.sim.memory, slice(BASE48[b], BASE48[b] + 0x4000)))
        p = self.st['pages']
        return b''.join(bytes(p.setdefault(2 * b + i, bytearray(8192))) for i in (0, 1))

    def save(self):
        R = list(self.sim.registers)
        if self.st is None:
            return R, list(list.__getitem__(self.sim.memory, slice(0, 0x10000)))
        st = self.st
        return (R, {k: bytes(v) for k, v in st['pages'].items()}, list(st['mmu']), dict(st['nr']), st['p7ffd'],
                [bytes(x) for x in st['alt']])

    def restore(self):
        if self.st is None:
            list.__setitem__(self.sim.memory, slice(0, 0x10000), self.boot[1])
            return
        _, pages, mmu, nr, p7, alt = self.boot
        for k, v in pages.items():
            self.st['pages'][k][:] = v
        self.st['mmu'][:] = mmu
        self.st['nr'].clear()
        self.st['nr'].update(nr)
        self.st['p7ffd'] = p7
        for x, v in zip(self.st['alt'], alt):
            x[:] = v

    def state(self, ram, regs, p7ffd):
        for b, data in ram.items():
            own = self.own[b]
            if self.st is None:
                a = BASE48[b]
                keep = [(i, self.sim.memory[a + i]) for i in own]
                list.__setitem__(self.sim.memory, slice(a, a + 0x4000), list(data))
                for i, v in keep:
                    list.__setitem__(self.sim.memory, a + i, v)
                continue
            for half in (0, 1):
                page = self.st['pages'].setdefault(2 * b + half, bytearray(8192))
                keep = [(i - 8192 * half, page[i - 8192 * half]) for i in own if i >> 13 == half]
                page[:] = data[8192 * half:8192 * half + 8192]
                for i, v in keep:
                    page[i] = v
        if self.st is not None:
            mmu = self.st['mmu']
            mmu[:2] = self.boot[2][:2]
            mmu[2:8] = [PAGES48[s] for s in range(2, 8)]
            if self.is128:
                self.st['p7ffd'] = p7ffd
                mmu[6], mmu[7] = 2 * (p7ffd & 7), 2 * (p7ffd & 7) + 1
        self.sim.registers[:] = regs

    def in_game(self, pc):
        """True when pc is the game's own, unchanged code (or its ROM, not a hook's)."""
        st = self.st
        if pc < 0x4000:
            return st is None or st['mmu'][pc >> 13] == 0xFF and not (self.hook_code and self.hook_code(pc, st))
        if st is None:
            b = {1: 5, 2: 2, 3: 0}[pc >> 14]
        else:
            s, page = pc >> 13, st['mmu'][pc >> 13]
            if s < 6 and page != PAGES48[s]:
                return False
            if s >= 6 and page != (2 * (st['p7ffd'] & 7) + s - 6 if self.is128 else s - 6):
                return False
            b = page >> 1
        return (pc & 0x3FFF) not in self.own[b]

    def returns_to_hook(self, sp, sp0):
        """True when the stack below the entry's holds a way back into the build's code: a hook round a routine (it pushes
        its second half's address and jumps into the routine). The exit is then where that routine returns to, not `fall`."""
        mem = self.sim.memory
        return any(not self.in_game(mem[a] + 256 * mem[(a + 1) & 0xFFFF])
                   for a in ((sp + i) & 0xFFFF for i in range(0, min((sp0 - sp) & 0xFFFF, 32), 2)))

    def run(self, e, fall):
        """From e to the hook's exit -> (registers, pc, sp) or None."""
        R, mem, ops = self.sim.registers, self.sim.memory, self.sim.opcodes
        sp0 = R[12]
        try:
            for n in range(RUN_LIMIT):
                pc = R[24]
                above = (R[12] - sp0) & 0xFFFF < 0x400
                if n and (above or pc == fall and not self.returns_to_hook(R[12], sp0)) and self.in_game(pc):
                    return list(R), pc, R[12]
                if mem[pc] == 0x76:
                    R[24] = (pc + 1) & 0xFFFF
                    continue
                ops[mem[pc]]()
        except Exception:           # noqa: BLE001 - a build that cannot run here is counted as no exit
            pass
        return None

    def onward(self, sp0):
        """From where run() stopped to the caller: the game's own code with the stack above the entry's -> (registers, pc, sp) or None."""
        R, mem, ops = self.sim.registers, self.sim.memory, self.sim.opcodes
        try:
            for _ in range(RUN_LIMIT):
                if 0 < (R[12] - sp0) & 0xFFFF < NEAR and self.in_game(R[24]):
                    return list(R), R[24], R[12]
                ops[mem[R[24]]]()
        except Exception:           # noqa: BLE001 - as run()
            pass
        return None


class Original:
    """A spare original: runs a state to a given PC and SP."""

    def __init__(self, is128):
        from skoolkit.simulator import Simulator
        self.is128 = is128
        if is128:
            from skoolkit.pagingtracer import Memory
            from nexclash import pacerun
            self.mem = Memory([bytearray(16384) for _ in range(8)], 0)
            self.sim = Simulator(self.mem, {}, config={'out7ffd': 0})
            self.paging = pacerun.Paging128(self.mem, 0)
        else:
            self.mem = [0] * 65536
            self.sim = Simulator(self.mem, {})
            self.paging = None
        self.sim.set_tracer(Inputs(self.paging))

    def state(self, mem, regs):
        if self.is128:
            for b in range(8):
                self.mem.banks[b][:] = mem.banks[b]
            self.mem.roms = mem.roms
            self.mem.out7ffd(mem.o7ffd)
            self.paging.value = mem.o7ffd
        else:
            self.mem[:] = flat(mem)[0:0x10000]
        self.sim.registers[:] = regs

    left = False                    # run(): the routine had returned (the stack above xsp) before it met the place

    def run(self, xpc, xsp, again=False):
        R, mem, ops, self.left = self.sim.registers, self.sim.memory, self.sim.opcodes, False
        for n in range(RUN_LIMIT):
            pc = R[24]
            if (n or again) and pc == xpc and R[12] == xsp:
                return list(R)
            if 0 < (R[12] - xsp) & 0xFFFF < NEAR:
                self.left = True
            if mem[pc] == 0x76:
                R[24] = (pc + 1) & 0xFFFF
                continue
            ops[mem[pc]]()
        return None


class Proof:
    """Does a value the code reads change anything? Two copies of the original from the exit, one with the build's value: a
    carry rotated in and then masked off leaves them equal again (no effect); another path, another byte written or no such
    meeting within WATCH_LIMIT is an effect."""

    def __init__(self, is128):
        self.pair = None
        self.is128 = is128

    def affects(self, mem, regs, name, build_regs):
        if self.pair is None:
            self.pair = Original(self.is128), Original(self.is128)
        a, b = self.pair
        for x in (a, b):
            x.state(mem, regs)
        if name in REG:
            b.sim.registers[REG[name]] = build_regs[REG[name]]
        else:
            bit, i = dict(FLAGS)[name.rstrip("'")], 17 if name.endswith("'") else 1
            b.sim.registers[i] = b.sim.registers[i] & ~bit | build_regs[i] & bit
        ra, rb = a.sim.registers, b.sim.registers
        for n in range(WATCH_LIMIT):
            for x in (a, b):
                R = x.sim.registers
                pc = R[24]
                if x.sim.memory[pc] == 0x76:
                    R[24] = (pc + 1) & 0xFFFF
                else:
                    x.sim.opcodes[x.sim.memory[pc]]()
            if ra[24] != rb[24]:
                return True
            if (ra[0] == rb[0] and not (ra[1] ^ rb[1]) & 0xD7 and ra[2:13] == rb[2:13] and ra[16] == rb[16]
                    and not (ra[17] ^ rb[17]) & 0xD7 and ra[18:24] == rb[18:24]):
                return self.written(a, b, ra[12])
        return True

    def written(self, a, b, sp):
        """True when the two memories differ above the dead stack below sp."""
        dead = {(sp - i) & 0xFFFF for i in range(1, 129)}
        if not self.is128:
            return a.mem != b.mem and any(x != y and i not in dead for i, (x, y) in enumerate(zip(a.mem, b.mem)))
        for bank in range(8):
            x, y = a.mem.banks[bank], b.mem.banks[bank]
            if x != y:
                slot = 0x4000 if bank == 5 else 0x8000 if bank == 2 else 0xC000
                if any(u != v and slot + i not in dead for i, (u, v) in enumerate(zip(x, y))):
                    return True
        return False


def differences(o, c):
    out = []
    for n, i in REG.items():
        if o[i] != c[i]:
            out.append(n)
    for suffix, i in (('', 1), ("'", 17)):
        out += [f + suffix for f, bit in FLAGS if (o[i] ^ c[i]) & bit]
    return out + [n for n, i in FIXED.items() if o[i] != c[i]]


# ------------------------------------------------------------------ the measurement

def bank_at(mem, a, is128):
    if a < 0x4000:
        return None
    if a < 0x8000:
        return 5
    if a < 0xC000:
        return 2
    return mem.o7ffd & 7 if is128 else 0


def candidates(build, is128):
    """{(bank, address): runs of changed bytes [(a, b)]} and the addresses to count in the first replay."""
    runs = {}
    for b, diff in build.changed.items():
        base = BASE48[b] if b in BASE48 else 0xC000
        cur = None
        for i in diff:
            a = base + i
            if cur and a - cur[1] <= 3:
                cur[1] = a
            else:
                cur = [a, a]
                runs.setdefault(b, []).append(cur)
    watch = set()
    for rows in runs.values():
        for a, b in rows:
            watch.update(range(max(a - 3, 0x4000), min(b + 1, 0x10000)))
    return runs, watch


def entries(runs, ran, ram, build_banks, retargets=None):
    """The patched sites the original runs: (bank, address) -> the first address after the changed run."""
    out = {}
    for b, rows in runs.items():
        base = BASE48[b] if b in BASE48 else 0xC000

        def byte(banks, a, off=0):
            return banks[b][(a - base + off) & 0x3FFF]
        for a, z in rows:
            here = [p for p in range(a - 3, z + 1) if (b, p) in ran]
            first = next((p for p in here if p + length(byte(ram, p), byte(ram, p, 1)) > a), None)
            if first is None:
                continue
            got = [first] + [p for p in here if p > first and p >= a and byte(build_banks, p) in (0xC3, 0xCD)
                             and byte(ram, p) != byte(build_banks, p)]
            for p in got:
                four = [[byte(x, p, i) for i in range(4)] for x in (ram, build_banks)]
                n = length(four[0][0], four[0][1])
                if operand_only(*four) and not any(byte(ram, p, i) != byte(build_banks, p, i) for i in range(n, max(n, z + 1 - p))):
                    if retargets is not None:
                        retargets.append((b, p))
                    continue
                q = p
                while q <= z and q < 0x10000:
                    q += length(byte(ram, q), byte(ram, q, 1))
                out[b, p] = q & 0xFFFF
    return out


class _Kept:
    """A 128K memory's copy, as Original.state reads it."""

    def __init__(self, mem):
        self.banks = [bytes(b) for b in mem.banks]
        self.roms, self.o7ffd = mem.roms, mem.o7ffd


class Measure:
    def __init__(self, build, is128, sites, counts, samples, ram):
        self.ram = ram
        self.build, self.is128, self.sites = build, is128, sites
        self.spare, self.other = Original(is128), Original(is128)
        self.step_of = {k: max(1, counts[k] // samples) for k in sites}
        self.seen = collections.Counter()
        self.stat = {k: collections.Counter() for k in sites}
        self.diff = collections.defaultdict(collections.Counter)          # site -> register -> arrivals that differ
        self.exits = collections.defaultdict(set)
        self.follow = Follow()
        self.proof = Proof(is128)
        self.pending = []                                                 # [site, exit pc, exit sp, names, age]
        self.pcs = frozenset(a for _, a in sites)

    def on_pc(self, pc, sim):
        R, mem = sim.registers, sim.memory
        if self.pending:
            for p in self.pending[:]:
                if pc == p[1] and R[12] == p[2]:
                    self.follow.watch(p[0], p[3], p[5])
                    self.pending.remove(p)
                else:
                    p[4] += 1
                    if p[4] > RUN_LIMIT:
                        self.pending.remove(p)
                        self.stat[p[0]]['exit not met'] += 1
        if self.follow.watches:
            self.follow.step(pc, mem, R[12])
        else:
            op = mem[pc]
            if op == 0xD9:
                self.follow.bank['x'] ^= 1
            elif op == 0x08:
                self.follow.bank['a'] ^= 1
        if pc not in self.pcs:
            return
        key = bank_at(mem, pc, self.is128), pc
        if key not in self.sites:
            return
        n, self.seen[key] = self.seen[key], self.seen[key] + 1
        st = self.stat[key]
        if n % self.step_of[key] or st['row'] >= GIVE_UP:
            return
        regs = list(R)
        ram = banks_of(mem, self.is128)
        if self.rewritten(key, ram):
            st['rewritten'] += 1
            return
        p7ffd = mem.o7ffd if self.is128 else 0
        kept = _Kept(mem) if self.is128 else list(flat(mem))
        arrival = {b: bytes(x) for b, x in ram.items()}, regs, p7ffd, kept, self.sites[key]
        self.build.state(ram, regs, p7ffd)
        got = self.build.run(pc, self.sites[key])
        if got is None:
            st['no exit'] += 1
            st['row'] += 1
            self.build.restore()
            return
        c, xpc, xsp = got
        self.spare.state(mem, regs)
        try:
            o = self.spare.run(xpc, xsp)
        except Exception:           # noqa: BLE001
            o = None
        if self.spare.left:         # the hook left by another routine's way out: the original gets there in some later call. Both at the caller
            got = self.build.onward(regs[12])
            if got is not None:
                self.spare.state(mem, regs)
                try:
                    o2 = self.spare.run(*got[1:])
                except Exception:           # noqa: BLE001
                    o2 = None
                if o2 is not None:
                    o, (c, xpc, xsp) = o2, got
        if o is None:
            st['no match'] += 1
            st['row'] += 1
            st['match %04X' % xpc] += 1
            self.build.restore()
            return
        st['row'] = 0
        st['measured'] += 1
        self.exits[key].add(xpc)
        d = differences(o, c)
        if 'IFF' in d and self.spare.sim.memory[xpc] in (0xF3, 0xFB):     # DI / EI is the next thing the game does
            d.remove('IFF')
        for r in d:
            self.diff[key][r] += 1
        follow = [r for r in d if r not in FIXED and self.follow.read.get((key, r), (0,))[0] < 3]
        if follow:
            self.pending.append([key, xpc, xsp, follow, 0, self.prover(o, c, arrival, xpc, xsp)])

    def build_has_it(self, kept_in, xpc, xsp, p, at, sp):
        """The build and the original run on from the arrival to the reading instruction: True when the build holds the
        original's value there (a later hook gave it back)."""
        ram, regs, p7ffd, mem, fall = kept_in
        if p not in REG:
            return False
        self.build.state(ram, regs, p7ffd)
        got = self.build.run(regs[24], fall)
        if got is None or got[1] != xpc:
            return False
        R, m, ops = self.build.sim.registers, self.build.sim.memory, self.build.sim.opcodes
        try:
            for n in range(RUN_LIMIT):
                pc = R[24]
                if pc == at and R[12] == sp:
                    break
                if m[pc] == 0x76:
                    R[24] = (pc + 1) & 0xFFFF
                    continue
                ops[m[pc]]()
            else:
                return False
            mine = R[REG[p]]
            o = self.other
            o.state(mem, regs)
            if o.run(xpc, xsp) is None or o.run(at, sp, again=True) is None:
                return False
            return o.sim.registers[REG[p]] == mine
        except Exception:           # noqa: BLE001 - not shown equal: the finding stands
            return False

    def rewritten(self, key, ram):
        """The game has written other code where the patch is (an overlay, a self-change): the build's own run would hold the
        game's bytes there, not the patch, so this arrival says nothing."""
        b, pc = key
        ref, base = self.ram.get(b), BASE48.get(b, 0xC000)
        if ref is None:
            return False
        end = self.sites[key] if self.sites[key] > pc else pc + 4
        return any(ram[b][a - base & 0x3FFF] != ref[a - base & 0x3FFF]
                   for a in range(pc, end) if (a - base) & 0x3FFF in self.build.changed[b])

    def prover(self, o, c, arrival, xpc, xsp):
        """The proof for this arrival's exit: the original's state there, kept while the registers are followed."""
        mem = self.spare.mem
        if self.is128:
            kept = _Kept(mem)
        else:
            kept = list(mem)                     # self.mem is a flat 48K list
        return lambda name, p, at, sp: (not self.build_has_it(arrival, xpc, xsp, p, at, sp)
                                        and self.proof.affects(kept, o, name, c))

    def result(self):
        faults = []
        for key in sorted(self.sites):
            for r, n in sorted(self.diff[key].items()):
                got = self.follow.read.get((key, r))
                if r in FIXED:
                    faults.append((key, r, n, ''))
                elif got:
                    faults.append((key, r, n, ' '.join('%04X' % a for a, _ in got[1].most_common(4))))
        return faults


def lines(res):
    def name(k):
        return '%04X' % k[1] if not res['is128'] or k[1] < 0xC000 else '%d:%04X' % k
    out = ['deadcheck: %s, %d frame(s) of the %s, %d patched site(s) reached, %d arrival(s) measured%s' % (
        '128K' if res['is128'] else '48K', res['frames'], res['source'], len(res['sites']),
        sum(s['measured'] for s in res['stat'].values()), ' (STOPPED by the time limit)' if res.get('cut') else '')]
    if res.get('met'):
        out.append('  %s' % res['met'])
    if res.get('dma'):
        out.append('  DMA not modelled: %s' % res['dma'])
    if res.get('desync'):
        out.append('  the replay lost the recording: %s' % res['desync'])
    for k in sorted(res['sites']):
        s, d = res['stat'][k], res['diff'].get(k, {})
        out.append('  site %s: %d arrival(s), %d measured%s%s%s; exits %s; changed %s' % (
            name(k), res['seen'][k], s['measured'],
            ', %d no exit' % s['no exit'] if s['no exit'] else '', (', %d no match' % s['no match'] if s['no match'] else '') + (', %d where the game has other code (not measured)' % s['rewritten'] if s['rewritten'] else ''),
            ', %d exit not met' % s['exit not met'] if s['exit not met'] else '',
            ' '.join('%04X' % a for a in sorted(res['exits'].get(k, ()))[:4]) or '-', ' '.join(sorted(d)) or 'nothing'))
    if res.get('retargets'):
        out.append('  operand patches (an address or number retargeted, no jump: meant to reach the code after it, not measured): %s'
                   % ' '.join(name(k) for k in res['retargets'][:20]))
    for k, r, n, at in res.get('declared', ()):
        out.append('  declared in the notes: site %s: %s differs, read at %s' % (name(k), r, at or '-'))
    for k, r, n, at in res['faults']:
        out.append('  FAULT site %s: %s differs at %d arrival(s)%s' % (name(k), r, n, ', the game reads it at %s' % at if at else ''))
    if not res['sites']:
        out.append('  NOT RUN: no patched site was reached')
    elif res['verdict'] == 'NOT RUN' and any(s['rewritten'] for s in res['stat'].values()):
        out.append("  NOT RUN: at the sites reached the game has other code than the snapshot (it loads or moves itself later)")
    out.append('deadcheck: %s' % res['verdict'])
    return out


def _verdict(m, res):
    res.update(sites=m.sites, stat=m.stat, diff=m.diff, exits=m.exits, seen=m.seen, faults=m.result())
    res['verdict'] = ('FAULT' if res['faults'] else 'PASS' if any(s['measured'] for s in m.stat.values()) else 'NOT RUN')
    return res


class _Cut(BaseException):
    pass


def free_replay(z80, start, keys, frames, pcs, on_pc):
    """The snapshot run without a recording: an interrupt each frame, the start keys pressed, then `keys` held in turn."""
    from skoolkit.simulator import Simulator
    from skoolkit.simutils import from_snapshot
    from nexclash import pacerun
    from nexclash.simrun import parse_keys
    snap = pacerun.snapshot_of(z80)
    is128 = len(snap.ram(-1)) == 0x20000
    sim = from_snapshot(Simulator, snap)
    start = pacerun.start_keys(start or '')
    after = max([(b if b is not None else a) + 1 for a, b, _ in parse_keys(start)] or [0])
    sched = pacerun.schedule(start, pacerun.KEYS.split(',') if keys is None else list(keys), after)
    inner = pacerun.Paging128(sim.memory, snap.out7ffd, snap) if is128 else None
    cyc, frame, ft = [snap.tstates], 0, 70908 if is128 else 69888

    def held(f):
        return sorted({k for a, b, ks in sched if a <= f and (b is None or f <= b) for k in ks})
    ports = pacerun.Ports(inner, held(0), lambda: sim.registers[25] % ft, None, sim.memory)
    sim.set_tracer(ports)
    R, mem, ops = sim.registers, sim.memory, sim.opcodes
    nxt, prev = (R[25] // ft + 1) * ft, R[24]
    while frame < frames:
        pc = R[24]
        if R[25] >= nxt:
            nxt += ft
            frame += 1
            ports.hold(held(frame))
            if R[26]:
                sim.accept_interrupt(R, mem, prev)
                pc = R[24]
        if pcs is None or pc in pcs:
            on_pc(pc, sim)
        prev = pc
        ops[mem[pc]]()
    return frames, None


def plain_ram(plain, snap, is128):
    """The game's RAM as the build without sprites holds it at its own start -> {bank: 16K}."""
    from nexclash import nextboot, pacerun
    st = pacerun.converted_sim(plain, nextboot.tail_of(plain)[0] or snap.pc)[1]
    page = lambda p: bytes(st['pages'].get(p) or bytes(8192))
    return {b: page(2 * b) + page(2 * b + 1) for b in (range(8) if is128 else (5, 2, 0))}


def boot_build(z80, nex, snap, ram, is128):
    """-> (simulator, state, the RAM the booted build is compared with, note). A build that hands over at another PC than the
    snapshot's is booted to its own, and compared with its start snapshot beside it, else (48K) with the original run to it."""
    from nexclash import pacerun
    try:
        return pacerun.converted_sim(nex, snap.pc) + (ram, None)
    except RuntimeError:
        from nexclash import hookdiff, nextboot
        hand = nextboot.tail_of(nex)[0]
        if hand == snap.pc:
            raise
        found = hookdiff.start_snapshots(z80, nex, hand)
        if found:
            all_ram = pacerun.snapshot_of(found[0]).ram(-1)
        elif not is128:
            original = hookdiff.start_sides(z80, nex)[0]
            all_ram = [original.peek(a) for a in range(0x4000, 0x10000)]
        else:
            raise
        ram = ({b: bytes(all_ram[b * 0x4000:(b + 1) * 0x4000]) for b in range(8)} if is128 else
               {b: bytes(all_ram[a - 0x4000:a]) for b, a in ((5, 0x4000), (2, 0x8000), (0, 0xC000))})
        return pacerun.converted_sim(nex, hand) + (ram, 'the build hands over at 0x%04X, the snapshot is at 0x%04X' % (hand, snap.pc))


def run(z80, nex, rzx=None, start='', keys=None, frames=None, samples=SAMPLES, seconds=SECONDS, plain=None):
    """-> report dict (lines()). Raises pacerun.Refused / RuntimeError when the build cannot be booted."""
    from nexclash import pacerun, rzx as RZ
    snap = pacerun.snapshot_of(z80)
    is128 = len(snap.ram(-1)) == 0x20000
    all_ram = snap.ram(-1)
    if is128:
        ram = {b: bytes(all_ram[b * 0x4000:(b + 1) * 0x4000]) for b in range(8)}
    else:
        ram = {b: bytes(all_ram[a - 0x4000:a]) for b, a in ((5, 0x4000), (2, 0x8000), (0, 0xC000))}
    if plain:
        from nexclash import nextboot
        ram, hand = plain_ram(plain, snap, is128), nextboot.tail_of(nex)[0] or snap.pc
        sim, st, met = pacerun.converted_sim(nex, hand) + ('the sites are where it differs from %s (the snapshot waits for its tape)' % os.path.basename(plain),)
    else:
        sim, st, ram, met = boot_build(z80, nex, snap, ram, is128)
    build = Build(sim, st, ram, is128, pacerun.default_hook_code())
    runs, watch = candidates(build, is128)
    frames = frames or (FRAMES if rzx else FREE_FRAMES)

    def replay(pcs, on_pc):
        if rzx:
            return RZ.trace(rzx, pcs, on_pc, stop=frames)
        return free_replay(z80, start, keys, frames, pcs, on_pc)
    ran = collections.Counter()

    def count(pc, sim_):
        ran[bank_at(sim_.memory, pc, is128), pc] += 1
    n, err = replay(frozenset(watch), count)
    unread = ''
    if rzx and not n:                   # a recording the simulator cannot replay at all: the start state instead, said
        unread, rzx, frames = str(err), None, FREE_FRAMES
        ran.clear()
        n, err = replay(frozenset(watch), count)
    retargets = []
    sites = entries(runs, ran, ram, {b: build.bank(b) for b in ram}, retargets)
    if len(sites) > MAX_ENTRIES:
        sites = dict(sorted(sites.items(), key=lambda kv: -ran[kv[0]])[:MAX_ENTRIES])
    res = {'retargets': retargets, 'is128': is128, 'frames': n, 'desync': err, 'source': 'recording' if rzx else 'snapshot (%s)' % ('the recording cannot be replayed: %s' % unread if unread else 'no recording')}
    m = Measure(build, is128, sites, ran, samples, ram)
    if sites:
        t0, ticks = time.time(), [0]

        def on_pc(pc, sim_):
            m.on_pc(pc, sim_)
            ticks[0] += 1
            if not ticks[0] & 0xFFFF and time.time() - t0 > seconds:
                raise _Cut
        try:
            replay(range(65536) if rzx else None, on_pc)
        except _Cut:
            res['cut'] = True
    res['met'] = met
    res['dma'] = getattr((st or {}).get('zxndma'), 'problem', None)      # a simulator with the zxnDMA (nexclash/dma.py) says so
    return _verdict(m, res)


def declared(notes):
    """The notes' lines `- Register changed on purpose: 0xADDR HL[,DE]: why` (a hook that hands the game another buffer):
    {(address, register name as compared)}."""
    out = set()
    for at, regs in re.findall(r"(?m)^[-*]\s*%s\s*0x([0-9A-Fa-f]{4})\s+([A-Za-z', ]+):\s*\S" % DECLARE, notes):
        for r in re.split(r'[,\s]+', regs.strip()):
            tick = "'" if r.endswith("'") else ''
            r = r.rstrip("'")
            names = {'AF': ['A', 'F'], 'BC': ['B', 'C'], 'DE': ['D', 'E'], 'HL': ['H', 'L'], 'IX': ['IXh', 'IXl'],
                     'IY': ['IYh', 'IYl']}.get(r, [r])
            for n in names:
                out.update((int(at, 16), x + tick) for x in ([f for f, _ in FLAGS] if n == 'F' else [n]))
    return out


def legacy(name):
    try:
        with open(LEGACY, encoding='utf-8') as f:
            return name in json.load(f)['games']
    except OSError:
        return False


# ------------------------------------------------------------------ self-check

def made_up(clobber_ix, carry='', wrapper=False, later=False, twin=False):
    """A game whose loop reads IX after its routine at 0x8100, and a build whose hook at 0xF000 does the routine's work, leaves BC
    changed (the loop loads BC before it reads it) and, `clobber_ix`, loses IX."""
    mem = [0] * 65536

    def put(a, *code):
        mem[a:a + len(code)] = code
    put(0x8000, 0xDD, 0x21, 0x00, 0x90,            # LD IX,0x9000
        0xCD, 0x00, 0x81,                          # loop: CALL 0x8100
        0xDD, 0x7E, 0x00,                          # LD A,(IX+0)
        0x32, 0x00, 0x91,                          # LD (0x9100),A
        0x01, 0x00, 0x00,                          # LD BC,0
        0xC3, 0x04, 0x80)                          # JP loop
    put(0x8100, 0x3A, 0x00, 0x92, 0x3C, 0x32, 0x00, 0x92, 0xC9)      # LD A,(0x9200) : INC A : LD (0x9200),A : RET
    if carry:                                      # the hook gives carry back set: the loop rotates it in
        rot = [0x1F, 0x1F, 0x1F, 0xE6, 0x1F] if carry == 'masked' else [0x1F]       # RRA x3 : AND 31 / RRA
        put(0x8007, *([0x3E, 0x08] + rot + [0x32, 0x00, 0x91, 0x01, 0x00, 0x00, 0xB7, 0xC3, 0x04, 0x80]))
    build = list(mem)
    if later:                                      # a second patched site before the read: its hook gives IX back
        put(0x8007, 0x00, 0x00, 0x00, 0xDD, 0x7E, 0x00, 0x32, 0x00, 0x91, 0x01, 0x00, 0x00, 0xC3, 0x04, 0x80)
        build = list(mem)
        build[0x8007:0x800A] = [0xC3, 0x00, 0xF2]
        build[0xF200:0xF207] = [0xDD, 0x21, 0x00, 0x90, 0xC3, 0x0A, 0x80]        # LD IX,0x9000 : JP 0x800A
    if twin:        # the hook leaves by the RET of a second routine, which the loop calls later; the code behind either call reads the C loaded for it
        put(0x800D, 0x01, 0x11, 0x11, 0xCD, 0x10, 0x82,                # LD BC,0x1111 : CALL 0x8210
            0x01, 0x22, 0x22, 0xCD, 0x00, 0x82, 0xCD, 0x10, 0x82, 0xC3, 0x04, 0x80)      # LD BC,0x2222 : CALL 0x8200 : CALL 0x8210 : JP loop
        put(0x8200, 0x78, 0x32, 0x01, 0x91, 0xC9)                      # LD A,B : LD (0x9101),A : RET
        put(0x8210, 0x79, 0x32, 0x02, 0x91, 0xC9)                      # LD A,C : LD (0x9102),A : RET
        build = list(mem)
    build[0x8100:0x8103] = [0xC3, 0x00, 0xF0]                          # JP 0xF000
    hook = [0x3A, 0x00, 0x92, 0x3C, 0x32, 0x00, 0x92, 0x01, 0x34, 0x12]    # the work, LD BC,0x1234
    if clobber_ix:
        hook += [0xDD, 0x21, 0x00, 0x00]                               # LD IX,0
    if carry:
        hook += [0x37]                                                  # SCF
    if wrapper:     # LD IX back to 0x9000 (kept) or 0 (lost) in the second half; PUSH HL : LD HL,0xF100 : EX (SP),HL : JP back into the routine, which returns to the hook's second half
        hook = [0xE5, 0x21, 0x00, 0xF1, 0xE3, 0x3A, 0x00, 0x92, 0xC3, 0x03, 0x81]
        build[0xF100:0xF108] = [0xDD, 0x21, 0x00, 0x00 if clobber_ix else 0x90] + [0x01, 0x34, 0x12, 0xC9]
        build[0xF000:0xF000 + len(hook)] = hook
    else:
        build[0xF000:0xF000 + len(hook) + 3] = hook + ([0xC3, 0x04, 0x82] if twin else [0xC9, 0, 0])
    return mem, build


def made_up_run(clobber_ix, passes=40, paged=False, **kw):
    from skoolkit.simulator import Simulator
    mem, patched = made_up(clobber_ix, **kw)
    bsim = Simulator(patched, {'PC': 0x8000, 'SP': 0xFF00 - 0x2000})
    ram = {b: bytes(mem[a:a + 0x4000]) for b, a in BASE48.items()}
    build = Build(bsim, None, ram, False)
    runs, watch = candidates(build, False)

    def replay(pcs, on_pc):
        if paged:
            from skoolkit.pagingtracer import Memory
            m = Memory([bytearray(16384) for _ in range(8)], 0)
            for a in range(0x4000, 0x10000):
                m[a] = mem[a]
        sim = Simulator(m if paged else list(mem), {'PC': 0x8000, 'SP': 0xE000})
        R = sim.registers
        for _ in range(passes * 16):
            pc = R[24]
            if pcs is None or pc in pcs:
                on_pc(pc, sim)
            sim.opcodes[sim.memory[pc]]()
    ran = collections.Counter()
    replay(watch, lambda pc, sim: ran.update([(bank_at(sim.memory, pc, False), pc)]))
    sites = entries(runs, ran, ram, {b: build.bank(b) for b in ram})
    m = Measure(build, False, sites, ran, 10, ram)
    replay(None, m.on_pc)
    return _verdict(m, {'is128': False, 'frames': 0, 'source': 'made-up game'})


def selfcheck():
    """-> what failed."""
    bad = []
    r = made_up_run(True)
    got = {reg for _, reg, _, _ in r['faults']}
    if r['verdict'] != 'FAULT' or got != {'IXh'}:
        bad.append('planted loss of IX: %s %s' % (r['verdict'], sorted(got)))
    r = made_up_run(False)
    changed = {reg for d in r['diff'].values() for reg in d}
    if r['verdict'] != 'PASS' or not {'B', 'C'} <= changed:
        bad.append('a changed register nothing reads: %s, changed %s' % (r['verdict'], sorted(changed)))
    r = made_up_run(False, wrapper=True)
    if r['verdict'] != 'PASS' or not any(s['measured'] for s in r['stat'].values()):
        bad.append('a hook round a routine: %s %s' % (r['verdict'], r['faults']))
    r = made_up_run(True, wrapper=True)
    if 'IXh' not in {reg for _, reg, _, _ in r['faults']}:
        bad.append('a hook round a routine that loses IX in its second half: %s' % r['verdict'])
    r = made_up_run(False, twin=True)
    if r['verdict'] != 'PASS' or not any(s['measured'] for s in r['stat'].values()):
        bad.append('a hook that leaves by another routine\'s RET: %s %s' % (r['verdict'], r['faults']))
    r = made_up_run(True, twin=True)
    if 'IXh' not in {reg for _, reg, _, _ in r['faults']}:
        bad.append('a hook that leaves by another routine\'s RET and loses IX: %s' % r['verdict'])
    r = made_up_run(False, carry='masked')
    if r['verdict'] != 'PASS':
        bad.append('a carry rotated in and masked off: %s %s' % (r['verdict'], r['faults']))
    r = made_up_run(False, carry='kept')
    if 'Fc' not in {reg for _, reg, _, _ in r['faults']}:
        bad.append('a carry rotated into a value that is kept: %s' % r['verdict'])
    r = made_up_run(False, paged=True)
    if r['verdict'] != 'PASS':
        bad.append('a 48K game replayed on a paged machine: %s %s' % (r['verdict'], r['faults']))
    r = made_up_run(True, later=True)
    if r['verdict'] != 'PASS':
        bad.append('a register a later hook gives back: %s %s' % (r['verdict'], r['faults']))
    if declared('- Register changed on purpose: 0x87A2 HL: the copy takes the composed picture\n') != {(0x87A2, 'H'), (0x87A2, 'L')}:
        bad.append('the notes line that declares a changed register')
    if legacy('no_such_game') or length(0xDD, 0x36) != 4 or length(0xDD, 0x7E) != 3 or length(0xED, 0x4B) != 4:
        bad.append('legacy list or instruction lengths')
    return bad


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('snapshot', nargs='?')
    ap.add_argument('nex', nargs='?')
    ap.add_argument('--rzx')
    ap.add_argument('--start', default='')
    ap.add_argument('--keys')
    ap.add_argument('--frames', type=int)
    ap.add_argument('--samples', type=int, default=SAMPLES)
    ap.add_argument('--seconds', type=int, default=SECONDS)
    ap.add_argument('--game')
    ap.add_argument('--plain', help='the build without sprites, where the snapshot waits for its tape')
    ap.add_argument('--selfcheck', action='store_true')
    a = ap.parse_args(argv)
    if a.selfcheck:
        bad = selfcheck()
        print('%-4s deadcheck: a planted loss of IX is a fault, a changed register nothing reads is not%s' % (
            'OK' if not bad else 'FAIL', '' if not bad else ' (%s)' % bad))
        return 1 if bad else 0
    if not a.nex:
        ap.error('SNAPSHOT and BUILD.nex')
    try:
        res = run(a.snapshot, a.nex, a.rzx, a.start, a.keys.split(',') if a.keys else None, a.frames, a.samples, a.seconds, a.plain)
    except Exception as e:          # noqa: BLE001
        print('deadcheck: NOT RUN: %s: %s' % (type(e).__name__, e))
        return 2
    if a.game and res['faults']:
        try:
            with open(os.path.join(ROOT, 'games', '%s.md' % a.game), encoding='utf-8', errors='replace') as f:
                ok = declared(f.read())
        except OSError:
            ok = set()
        res['declared'] = [x for x in res['faults'] if (x[0][1], x[1]) in ok]
        res['faults'] = [x for x in res['faults'] if (x[0][1], x[1]) not in ok]
        res['verdict'] = 'FAULT' if res['faults'] else 'PASS'
    print('\n'.join(lines(res)))
    if res['verdict'] == 'FAULT' and a.game and legacy(a.game):
        print('WARN deadcheck: %s was released before this check: reported, not failed' % a.game)
        return 0
    return {'PASS': 0, 'FAULT': 1}.get(res['verdict'], 2)


if __name__ == '__main__':
    sys.exit(main())
