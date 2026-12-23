"""Where does a game send what it reads from a picture buffer? Followed instruction by instruction in the original's run (the divergence check's
`- Figure buffer:` lines, nexclash/divergence.py): from the buffer's bytes through registers, flags and the stack.

Allowed: into the buffers again, onto the screen, away. Everything else is a decision or a trace the picture leaves in the game, and
a fault with its PC: a conditional jump, call or return by a flag the value set (whatever the value was: a compare that never met is
one all the same), a loop count, a jump or a write to an address made from it, a store anywhere else, a port. A value read through
an address made from it (a table of mirrored or shifted bytes) counts as that value. What it wrote on the screen stays marked there, so
a game that reads its picture back from the screen is followed too.
"""
SCREEN = range(0x4000, 0x5B00)
FLAGS = ('fC', 'fZ', 'fS', 'fP', 'fH')
R8 = ('B', 'C', 'D', 'E', 'H', 'L', 'M', 'A')            # M: the byte in memory
RP = (('B', 'C'), ('D', 'E'), ('H', 'L'), ('SP',))
CC = ('fZ', 'fZ', 'fC', 'fC', 'fP', 'fP', 'fS', 'fS')
AF = ('A', 'F')
SHADOW = ('A', 'B', 'C', 'D', 'E', 'H', 'L') + FLAGS


INDEXED = frozenset((0x09, 0x19, 0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x29, 0x2A, 0x2B, 0x2C, 0x2D, 0x2E, 0x34, 0x35, 0x36, 0x39, 0xE1, 0xE3, 0xE5, 0xE9, 0xF9))


class Op:
    """One instruction: src registers and flags its result is made of (M: the byte read), dst what gets it, clean what becomes a constant or
    another value of the game's, by: the flags or counts a jump goes by, addr: the registers that point to memory, special: a name."""
    __slots__ = ('src', 'dst', 'clean', 'by', 'addr', 'special')

    def __init__(self, src=(), dst=(), clean=(), by=(), addr=(), special=None):
        self.src, self.dst, self.clean, self.by, self.addr, self.special = tuple(src), tuple(dst), tuple(clean), tuple(by), tuple(addr), special


def _alu(k, r, addr):
    """ADD ADC SUB SBC AND XOR OR CP of A with r"""
    if r == 'A' and k in (2, 5, 7):                            # SUB A, XOR A, CP A: the same whatever A holds
        return Op(clean=FLAGS + (() if k == 7 else ('A',)))
    if r == 'A' and k == 3:                                    # SBC A,A: the carry spread
        return Op(('fC',), ('A',) + FLAGS)
    src = ('A', r) if r else ('A',)
    if k in (1, 3):
        src += ('fC',)
    if k in (4, 5, 6):                                         # AND XOR OR: no carry comes out
        return Op(src, ('A', 'fZ', 'fS', 'fP'), ('fC', 'fH'), addr=addr)
    return Op(src, (() if k == 7 else ('A',)) + FLAGS, addr=addr)


def decode(b, b1, b3):
    """The instruction whose bytes are b, b1 .. b3 (the opcode of DD CB d op) -> Op"""
    ix = {0xDD: ('IXh', 'IXl'), 0xFD: ('IYh', 'IYl')}.get(b)
    if ix and b1 == 0xCB:
        return _cb(b3, 'M', ix)
    if ix:
        if not (b1 in INDEXED or 0x40 <= b1 < 0xC0 and b1 != 0x76 and (b1 & 7 in (4, 5, 6) or b1 < 0x80 and b1 >> 3 & 7 in (4, 5, 6))):
            return Op()                                        # a prefix that does nothing: the instruction behind it runs by itself
        return _main(b1, ix)
    if b == 0xCB:
        r = R8[b1 & 7]
        return _cb(b1, r, ('H', 'L') if r == 'M' else ())
    if b == 0xED:
        return _ed(b1)
    return _main(b, None)


def _cb(op, r, addr):
    x, y = op >> 6, op >> 3 & 7
    also = (R8[op & 7],) if addr and addr[0] != 'H' and op & 7 != 6 and x != 1 else ()       # DD CB d op with a register: a copy into it
    if x == 1:
        return Op((r,), ('fZ', 'fS', 'fP'), ('fH',), addr=addr)
    if x:
        return Op((r,), (r,) + also, addr=addr)
    return Op((r,) + (('fC',) if y in (2, 3) else ()), (r, 'fC', 'fZ', 'fS', 'fP') + also, ('fH',), addr=addr)


def _ed(op):
    x, y, z = op >> 6, op >> 3 & 7, op & 7
    pair = RP[y >> 1]
    hl = ('H', 'L')
    if x == 2 and z < 4 and y >= 4:
        rep = y >= 6
        if z == 0:
            return Op(('M',), ('M',), special='ldir' if rep else 'ldi')
        if z == 1:
            return Op(('A', 'M'), ('fZ', 'fS', 'fH'), by=('A', 'M', 'B', 'C') if rep else (), addr=hl)
        return Op(('M',), ('M',), special='io', addr=hl)
    if x != 1:
        return Op()
    if z == 0:
        return Op(dst=(), clean=(() if y == 6 else (R8[y],)) + FLAGS[1:], special='in')
    if z == 1:
        return Op((R8[y],) if y != 6 else (), special='out')
    if z == 2:
        return Op(hl + pair + ('fC',), hl + FLAGS)
    if z == 3:
        return Op(special='store16' if y & 1 == 0 else 'load16', dst=pair)
    if z == 4:
        return Op(('A',), ('A',) + FLAGS)
    if z == 5:
        return Op(special='ret')
    if z == 6:
        return Op()
    if op in (0x47, 0x4F):
        return Op(('A',), special='keep')                      # LD I,A / LD R,A
    if op in (0x57, 0x5F):
        return Op(clean=('A',) + FLAGS[1:])
    if op in (0x67, 0x6F):
        return Op(('A', 'M'), ('A', 'M', 'fZ', 'fS', 'fP'), ('fH',), addr=hl)
    return Op()


def _main(op, ix):
    x, y, z, q = op >> 6, op >> 3 & 7, op & 7, op >> 3 & 1
    hl = ix or ('H', 'L')
    r8 = lambda k, mem: R8[k] if not ix or k not in (4, 5) or mem else ix[k - 4]         # noqa: E731
    pair = lambda k: hl if k == 2 else RP[k]                                               # noqa: E731
    if x == 1:
        if op == 0x76:
            return Op()
        m = 6 in (y, z)
        return Op((r8(z, m),), (r8(y, m),), addr=hl if m else ())
    if x == 2:
        return _alu(y, r8(z, z == 6), hl if z == 6 else ())
    if x == 0:
        if z == 0:
            if y == 1:
                return Op(special='exaf')
            if y == 2:
                return Op(('B',), ('B',), by=('B',))
            return Op(by=(CC[y - 4],)) if y > 3 else Op()
        if z == 1:
            return Op(hl + pair(y >> 1), hl + ('fC', 'fH')) if q else Op(clean=pair(y >> 1))
        if z == 2:
            at = RP[y >> 1] if y < 4 else ()
            if y in (4, 5):
                return Op(special='load16' if q else 'store16', dst=hl)
            return Op(('M',), ('A',), addr=at) if q else Op(('A',), ('M',), addr=at)
        if z == 3:
            return Op(pair(y >> 1), pair(y >> 1))
        r = r8(y, y == 6)
        at = hl if y == 6 else ()
        if z in (4, 5):
            return Op((r,), (r, 'fZ', 'fS', 'fP', 'fH'), addr=at)
        if z == 6:
            return Op((), (r,) if r == 'M' else (), () if r == 'M' else (r,), addr=at)
        return (Op(('A',), ('A', 'fC'), ('fH',)), Op(('A',), ('A', 'fC'), ('fH',)), Op(('A', 'fC'), ('A', 'fC'), ('fH',)), Op(('A', 'fC'), ('A', 'fC'), ('fH',)),
                Op(('A', 'fC', 'fH'), ('A',) + FLAGS), Op(('A',), ('A',)), Op(clean=('fC', 'fH')), Op(('fC',), ('fC', 'fH')))[y]
    if z == 0:
        return Op(by=(CC[y],), special='ret')
    if z == 1:
        if not q:
            return Op(special='pop', dst=(AF if y >> 1 == 3 else pair(y >> 1)))
        return (Op(special='ret'), Op(special='exx'), Op(by=hl), Op(hl, special='sp'))[y >> 1]
    if z in (2, 4):
        return Op(by=(CC[y],))
    if z == 3:
        if y == 2:
            return Op(('A',), special='out')
        if y == 3:
            return Op(clean=('A',), special='in')
        if y == 4:
            return Op(special='exsp', dst=hl)
        return Op(special='exdehl') if y == 5 else Op()        # EX DE,HL is not changed by DD / FD
    if z == 5:
        return Op() if q else Op(special='push', src=(AF if y >> 1 == 3 else pair(y >> 1)))
    if z == 6:
        return _alu(y, None, ())
    return Op()


class Flow:
    """The marks of one run. src: the buffers' addresses, always marked. on: False while the machine runs something else. faults {(what, pc): words}."""

    def __init__(self, src):
        self.src, self.live = frozenset(src), set(src)         # live: every marked address, the buffers' and what was copied out of them
        self.regs, self.faults, self.on = set(), {}, True
        self.rd, self.wr, self.inside, self.ops = [], [], False, {}

    def start(self, sim, peek):
        """Follow this simulator: its opcode table is wrapped in place; peek(address) reads its memory unseen. A new one starts with no marks."""
        self.R, self.peek, F = sim.registers, peek, self
        self.regs.clear()
        self.live.clear()
        self.live |= self.src
        R, ops = sim.registers, sim.opcodes

        def wrap(op):
            def g():
                if not F.on:
                    return op()
                pc = R[24]
                hot = bool(F.regs)
                F.inside = True
                op()
                F.inside = False
                if hot or F.rd:
                    F.done(pc)
                elif F.wr:
                    F.live.difference_update(F.wr)
                    F.live |= F.src.intersection(F.wr)
                    F.wr.clear()
            return g
        for i in range(256):
            ops[i] = wrap(ops[i])
        return self

    def read(self, a):
        """A marked address was read (the caller looks in .live)."""
        if self.inside and self.on:
            self.rd.append(a)

    def write(self, a):
        if not self.on:
            return
        if self.inside and (self.regs or self.rd or a in self.live):
            self.wr.append(a)
        elif not self.inside and a not in self.src:
            self.live.discard(a)                               # an interrupt's return address

    def fault(self, what, pc, words):
        self.faults.setdefault((what, pc), 'what the game reads there goes further than the picture: the code at 0x%04X %s' % (pc, words))

    def put(self, a, marked, pc, stack=False):
        if a in self.src:
            return
        if marked and not stack and a not in SCREEN:
            self.fault('kept', pc, 'writes it to 0x%04X' % a)
            marked = False                                     # said once: not followed into the rest of the game
        (self.live.add if marked else self.live.discard)(a)

    def done(self, pc):
        T, rd, wr, R = self.regs, self.rd, self.wr, self.R
        p = self.peek
        key = p(pc), p((pc + 1) & 0xFFFF), p((pc + 3) & 0xFFFF)
        o = self.ops.get(key)
        if o is None:
            o = self.ops[key] = decode(*key)
        got = [a for a in rd if not 0 <= (a - pc) & 0xFFFF < 4]      # its own bytes are no data
        sp, name = R[12], o.special
        for f in o.by:
            if f in T or f == 'M' and got:
                self.fault('jump', pc, 'goes one way or another by it')
        if name is None:
            aim = any(r in T for r in o.addr)
            data = bool(got) and 'M' in o.src or any(r in T for r in o.src) or aim and 'M' in o.src
            if wr and aim:
                self.fault('place', pc, 'writes to an address made from it')
            for a in wr:
                self.put(a, data, pc)
            if data:
                T.update(r for r in o.dst if r != 'M')
            else:
                T.difference_update(o.dst)
            T.difference_update(o.clean)
        elif name in ('ldi', 'ldir'):
            if 'D' in T or 'E' in T:
                self.fault('place', pc, 'writes to an address made from it')
            count = 'B' in T or 'C' in T
            if name == 'ldir' and count:
                self.fault('jump', pc, 'copies as many bytes as it says')
            for a in wr:
                self.put(a, bool(got) or 'H' in T or 'L' in T, pc)
            (T.add if count else T.discard)('fP')
            T.discard('fH')
        elif name == 'exaf':
            self.swap(('A',) + FLAGS)
        elif name == 'exx':
            self.swap(('B', 'C', 'D', 'E', 'H', 'L'))
        elif name == 'exdehl':
            for a, b in (('D', 'H'), ('E', 'L')):
                x, y = a in T, b in T
                (T.add if y else T.discard)(a)
                (T.add if x else T.discard)(b)
        elif name == 'push':
            self.put((sp + 1) & 0xFFFF, self.has(o.src[0]), pc, True)
            self.put(sp, self.has(o.src[1]), pc, True)
        elif name == 'pop':
            self.give(o.dst[1], (sp - 2) & 0xFFFF in got)
            self.give(o.dst[0], (sp - 1) & 0xFFFF in got)
        elif name == 'exsp':
            lo, hi = sp in got, (sp + 1) & 0xFFFF in got
            self.put((sp + 1) & 0xFFFF, self.has(o.dst[0]), pc, True)
            self.put(sp, self.has(o.dst[1]), pc, True)
            self.give(o.dst[1], lo)
            self.give(o.dst[0], hi)
        elif name == 'ret':
            if got:
                self.fault('jump', pc, 'returns to an address made from it')
        elif name in ('load16', 'store16'):
            n = 2 if key[0] in (0xDD, 0xFD, 0xED) else 1
            at = p((pc + n) & 0xFFFF) | p((pc + n + 1) & 0xFFFF) << 8
            lo, hi = o.dst[-1], o.dst[0]
            if name == 'load16':
                self.give(lo, at in got)
                self.give(hi, (at + 1) & 0xFFFF in got)
                if lo == 'SP' and got:
                    self.fault('place', pc, 'puts it into the stack pointer')
            else:
                self.put(at, lo in T, pc)
                self.put((at + 1) & 0xFFFF, hi in T, pc)
        elif name == 'sp':
            if any(r in T for r in o.src):
                self.fault('place', pc, 'puts it into the stack pointer')
        elif name == 'keep':
            if 'A' in T:
                self.fault('kept', pc, 'keeps it in I or R')
        elif name in ('out', 'io'):
            if got or any(r in T for r in o.src) or any(r in T for r in ('B', 'C') + (('H', 'L') if name == 'io' else ()) if key[0] == 0xED):
                self.fault('port', pc, 'sends it to a port')
        elif name == 'in':
            if 'A' in T and key[0] != 0xED or key[0] == 0xED and ('B' in T or 'C' in T):
                self.fault('port', pc, 'reads the port it says')
            T.difference_update(o.clean)
        rd.clear()
        wr.clear()

    def has(self, r):
        return any(f in self.regs for f in FLAGS) if r == 'F' else r in self.regs

    def give(self, r, marked):
        (self.regs.update if marked else self.regs.difference_update)(FLAGS if r == 'F' else (r,))

    def swap(self, names):
        T = self.regs
        now, other = {r for r in names if r in T}, {r for r in names if r + "'" in T}
        T.difference_update(names)
        T.difference_update({r + "'" for r in names})
        T |= other | {r + "'" for r in now}


INDEX = dict(A=0, B=2, C=3, D=4, E=5, H=6, L=7, IXh=8, IXl=9, IYh=10, IYl=11)
BITS = dict(fC=1, fP=4, fH=16, fZ=64, fS=128)


class _Bench:
    """One simulator that runs single instructions from given states, plain or followed; its memory is put back after each."""

    def __init__(self, mem, followed):
        from skoolkit.simulator import Simulator
        from .divergence import tap_memory
        self.m = m = tap_memory(mem)
        self.s, self.flow, self.wrote, self.undo = Simulator(m), Flow(()), {}, {}
        flow, cls, live = self.flow, type(m), self.flow.live

        def get(q, a):
            if a.__class__ is int and a in live:
                flow.read(a)
            return list.__getitem__(q, a)

        def put(q, a, v):
            if followed:
                flow.write(a)
            self.undo.setdefault(a, list.__getitem__(q, a))
            self.wrote[a] = v
            list.__setitem__(q, a, v)
        if followed:
            flow.start(self.s, lambda a: list.__getitem__(m, a))
        cls.__getitem__, cls.__setitem__ = get, put

    def run(self, regs, code, mark=(), at=None, byte=None):
        m, R, flow = self.m, self.s.registers, self.flow
        self.wrote, self.undo = {}, {}
        for k, v in enumerate(code):
            list.__setitem__(m, 0x8000 + k, v)
        if byte:
            self.undo[at] = list.__getitem__(m, at)
            list.__setitem__(m, at, self.undo[at] ^ byte)
        R[:len(regs)] = regs
        flow.src = frozenset(() if at is None or byte else (at,))
        flow.regs.clear()
        flow.regs.update(mark)
        flow.live.clear()
        flow.live.update(flow.src)
        flow.faults.clear()
        self.s.opcodes[code[0]]()
        for a, v in self.undo.items():
            list.__setitem__(m, a, v)
        return list(R), self.wrote


def _mark_all(op, rnd, plain, followed, mem):
    """One instruction (its bytes) in a random state, every register, flag and memory byte altered in turn: whatever then comes out different
    on the simulator must be marked, or a fault. -> [words]"""
    regs = [rnd.randrange(256) for _ in range(24)] + [0x8000, 0, 0, 1, 0, 0]
    regs[12], regs[13] = 0x9000 + rnd.randrange(0x800), 0
    for h in (2, 4, 6, 8, 10):                                 # the pointers stand in the screen's memory or in RAM, not in the code
        regs[h] = rnd.choice((0x41, 0x52, 0xA3, 0xC4))
    code = [op[k] if k < len(op) else rnd.choice((0x43, 0xA7)) for k in range(4)]
    pair = lambda h: regs[h] << 8 | regs[h + 1]                                           # noqa: E731
    d = code[2] - 256 * (code[2] > 127)
    near = {pair(2), pair(4), pair(6), pair(8) + d, pair(10) + d, regs[12], regs[12] + 1}
    near |= {x + k for x in (code[1] | code[2] << 8, code[2] | code[3] << 8) for k in (0, 1)}
    base, wrote = plain.run(regs, code)
    alt = lambda i: 16 if i == 0 else 16 + i                                              # noqa: E731
    sources = [(n, i, 0xFF) for n, i in INDEX.items()] + [(n + "'", alt(i), 0xFF) for n, i in INDEX.items() if i < 8]
    sources += [(n, 1, b) for n, b in BITS.items()] + [(None, a, v) for a in sorted(near) for v in (0xFF, 0x01, 0x80)]
    for mark, k, v in sources:
        flow = followed.flow
        followed.run(regs, code, (mark,) if mark else (), None if mark else k)
        if flow.faults:
            continue                                           # refused: nothing it does can go unseen
        now = list(regs)
        if mark:
            now[k] ^= v
        got, writes = plain.run(now, code, (), None if mark else k, None if mark else v)
        out = [n for n, i in INDEX.items() if got[i] != base[i]] + [n + "'" for n, i in INDEX.items() if i < 8 and got[alt(i)] != base[alt(i)]]
        out += [n for n, b in BITS.items() if (got[1] ^ base[1]) & b] + [n + "'" for n, b in BITS.items() if (got[17] ^ base[17]) & b]
        miss = [n for n in out if n not in flow.regs] + [n for n, i in (('SP', 12), ('PC', 24)) if got[i] != base[i]]
        miss += ['the byte at 0x%04X' % a for a in set(writes) | set(wrote) if writes.get(a, mem[a]) != wrote.get(a, mem[a]) and a not in flow.live
                 and (mark or a != k)]
        if miss:
            return ['%s, altered %s: %s not marked' % (bytes(op).hex(), mark or '0x%04X' % k, ', '.join(miss))]
    return []


def selfcheck(tries=2):
    """Every instruction of the Z80 against the simulator (_mark_all()): what a value changes is marked. And small programs, both ways: a masked
    plot, a shifted one, a table of mirrored bytes and a copy through the stack are followed to the screen with no fault; a compare that
    never met, a loop count, an address, a store, a port, and the picture read back from the screen are faults at their place. -> [problems]"""
    import random
    from skoolkit.simulator import Simulator
    from .divergence import tap_memory
    rnd, bad = random.Random(7), []
    codes = [[a] for a in range(256) if a not in (0xCB, 0xDD, 0xED, 0xFD, 0x76)] + [[0xCB, a] for a in range(256)] + [[0xED, a] for a in range(0x40, 0xC0)]
    codes += [[p, a] for p in (0xDD, 0xFD) for a in range(256) if a not in (0xCB, 0xDD, 0xED, 0xFD, 0x76)] + [[p, 0xCB, 5, a] for p in (0xDD, 0xFD) for a in range(256)]
    mem = [rnd.randrange(256) for _ in range(65536)]
    plain, followed = _Bench(mem, False), _Bench(mem, True)
    for op in codes * tries:
        bad += _mark_all(op, rnd, plain, followed, mem)

    def program(code, src=range(0xB000, 0xB040)):
        m = tap_memory([0] * 65536)
        list.__setitem__(m, slice(0x8000, 0x8000 + len(code) // 2), list(bytes.fromhex(code)))
        list.__setitem__(m, slice(0xB000, 0xB040), [0x5A] * 64)
        s = Simulator(m, {'PC': 0x8000, 'SP': 0x9000})
        flow, cls = Flow(src), type(m)

        def get(q, a):
            if a.__class__ is int and a in flow.live:
                flow.read(a)
            return list.__getitem__(q, a)

        def put(q, a, v):
            if a.__class__ is int:
                flow.write(a)
            list.__setitem__(q, a, v)
        cls.__getitem__, cls.__setitem__ = get, put
        flow.start(s, lambda a: list.__getitem__(m, a))
        for _ in range(4000):
            if s.registers[24] == 0x8000 + len(code) // 2:
                break
            s.opcodes[list.__getitem__(m, s.registers[24])]()
        return flow
    for name, code, want in (
            ('a copy of 64 bytes by LDIR', '2100b0110040014000edb0', []),
            ('a masked plot into the buffer, counted', '2100b0110090060a1aa6b67723131a13' + '10f6', []),
            ('a byte shifted by its carry, two cells', '3a00b01f3200402e00cb1d7d320140', []),
            ('a table of mirrored bytes', '3a00b06f26a07e320040', []),
            ('through the stack with PUSH and POP', '3100b0e1310050e5', []),
            ('a register saved on the stack and dropped', '3a00b0f5afc13e01b7280000', []),
            ('back from the screen into the buffer', '3a00b0320040' + '3a00403201b0', []),
            ('the marks end where the game writes its own', '3a00b03200403e00320040' + '3a0040fe01280000', []),
            ('the same while a register still holds it', '3a00b0320040473e003200403a0040fe01280000', []),
            ('a flag that AND always clears', '3a00b0e60f380000', []),
            ('a compare that never met', '3a00b0fe01280000', ['jump 0x8005']),
            ('a bit tested', '3a00b0cb7f200000', ['jump 0x8005']),
            ('the same, read back from the screen', '3a00b0320040' + 'af' + '3a0040b7200000', ['jump 0x800B']),
            ('a loop count', '3a00b0e603c60147' + '10fe', ['jump 0x8008']),
            ('an address', '3a00b06f2690' + '3601', ['place 0x8006']),
            ('a store into a game variable', '3a00b0320093', ['kept 0x8003']),
            ('a port', '3a00b0d3fe', ['port 0x8003'])):
        flow = program(code)
        got = ['%s 0x%04X' % k for k in flow.faults]
        if got != want:
            bad.append('%s: %s, want %s' % (name, got or 'no fault', want or 'none'))
    return ['valueflow selfcheck: ' + x for x in bad]


if __name__ == '__main__':
    import sys
    b = selfcheck()
    print('\n'.join(b[:40] + ['valueflow selfcheck: %s' % ('FAIL (%d)' % len(b) if b else 'PASS')]))
    sys.exit(bool(b))
