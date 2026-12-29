"""Where a byte read from the screen goes (design check step "readers", nexclash/designstep_readers.py): the code behind the reading
instruction is followed, every way it can take, with the registers and flags that hold something of the byte marked.

    judge(code, pc) -> (why the value matters or None, {places of computed jumps the way passed})

It matters as soon as it decides a jump, goes into an address, out of a port or into memory off the screen, or the code cannot be
followed: when in doubt it matters. It does not matter only when every way ends with nothing marked (all written over) with, at most,
stores into the screen or the figures' buffer: the drawing, erasing and copying of pictures.
"""

FLAGS = frozenset(('fz', 'fs', 'fc', 'fp', 'fh'))
R8 = ('b', 'c', 'd', 'e', 'h', 'l', None, 'a')
RP = (('b', 'c'), ('d', 'e'), ('h', 'l'), ('sp',))
CC = ('fz', 'fz', 'fc', 'fc', 'fp', 'fp', 'fs', 'fs')
SZP = frozenset(('fz', 'fs', 'fp'))
STATES, DEEP = 40000, 8                                  # ways followed, entries on the stack: over these it cannot be followed


class Matters(Exception):
    pass


class Code:
    """What judge asks of the program. byte(a) -> the byte; ran(a) -> the recording ran it; changes(a) -> the byte changed in the
    recording; off(a) -> the instruction at a wrote memory off the screen and the buffer; jumps {a: {targets seen}}."""

    def __init__(self, byte, ran, changes, off, jumps):
        self.byte, self.ran, self.changes, self.off, self.jumps = byte, ran, changes, off, jumps


class Ins:
    """One instruction. uses: marked data it takes; addr: registers its address comes from; defs: marked when the data is; kill: never
    marked behind it; load / store: memory."""

    def __init__(self, n, uses=(), defs=(), kill=(), addr=(), load=False, store=False, kind='', arg=None, cond=None):
        self.n, self.kind, self.arg, self.cond = n, kind, arg, cond
        self.uses, self.defs, self.kill, self.addr = frozenset(uses), frozenset(defs), frozenset(kill), frozenset(addr)
        self.load, self.store = load, store


def alu(y, src, n, **kw):
    """ADD ADC SUB SBC AND XOR OR CP with A"""
    same = src == ('a',)
    uses = () if same and y in (2, 5, 7) else ('a',) + tuple(src)
    if same and y == 3:
        uses = ()
    if y in (1, 3):
        uses = tuple(uses) + ('fc',)
    defs = set() if y == 7 else {'a'}
    if y in (4, 5, 6):
        return Ins(n, uses, defs | SZP, kill=('fc', 'fh'), **kw)
    return Ins(n, uses, defs | FLAGS, **kw)


def cb(op, reg, n, addr=(), mem=False):
    x, y = op >> 6, op >> 3 & 7
    kw = dict(addr=addr, load=mem)
    r = () if reg is None else (reg,)
    if x == 1:
        return Ins(n, r, SZP, kill=('fh',), **kw)
    if x >= 2:
        return Ins(n, r, r, store=mem, **kw)
    return Ins(n, r + (('fc',) if y in (2, 3) else ()), set(r) | SZP | {'fc'}, kill=('fh',), store=mem, **kw)


def decode(b):
    """b: f(offset) -> byte -> Ins"""
    op = b(0)
    if op in (0xDD, 0xFD):
        return indexed(b, 'ix' if op == 0xDD else 'iy')
    if op == 0xCB:
        o = b(1)
        r = R8[o & 7]
        return cb(o, r, 2, addr=('h', 'l') if r is None else (), mem=r is None)
    if op == 0xED:
        return extended(b)
    return plain(b, op, ('h', 'l'), R8, 1, ())


def plain(b, op, hl, r8, n, mem):
    """An unprefixed opcode; hl, r8: what HL, H and L stand for; mem: the address registers of (HL) / (IX+d); n: length with no operand"""
    x, y, z = op >> 6, op >> 3 & 7, op & 7
    mem = mem or hl
    rp = RP[:2] + (hl, RP[3])

    def word(k=1):
        return b(k) | b(k + 1) << 8

    def reg(i):
        return () if r8[i] is None else (r8[i],)
    if x == 1:
        if op == 0x76:
            return Ins(n)
        return Ins(n, reg(z), reg(y), addr=mem if 6 in (y, z) else (), load=z == 6, store=y == 6)
    if x == 2:
        return alu(y, reg(z), n, addr=mem if z == 6 else (), load=z == 6)
    if x == 0:
        if z == 0:
            if y == 1:
                return Ins(n, kind='exaf')
            if y == 0:
                return Ins(n)
            d = b(1) - 256 if b(1) > 127 else b(1)
            return Ins(2, kind='jr', arg=d, cond='b' if y == 2 else None if y == 3 else CC[y - 4])
        if z == 1:
            q = rp[y >> 1]
            return Ins(n, hl + q, hl + ('fc', 'fh')) if y & 1 else Ins(n + 2, kill=q)
        if z == 2:
            if y < 4:
                a = rp[y >> 1]
                return Ins(n, (), ('a',), addr=a, load=True) if y & 1 else Ins(n, ('a',), addr=a, store=True)
            v = hl if y < 6 else ('a',)
            return Ins(n + 2, (), v, load=True) if y & 1 else Ins(n + 2, v, store=True)
        if z == 3:
            return Ins(n, rp[y >> 1], rp[y >> 1])
        if z in (4, 5):
            return Ins(n, reg(y), set(reg(y)) | SZP | {'fh'}, addr=mem if y == 6 else (), load=y == 6, store=y == 6)
        if z == 6:
            return Ins(n + 1, kill=reg(y), addr=mem if y == 6 else (), store=y == 6)
        if y < 4:                                        # RLCA RRCA RLA RRA
            return Ins(n, ('a', 'fc') if y > 1 else ('a',), ('a', 'fc'), kill=('fh',))
        if y == 4:
            return Ins(n, ('a', 'fc', 'fh'), {'a'} | FLAGS)
        if y == 5:
            return Ins(n, ('a',), ('a',), kill=('fh',))
        return Ins(n, kill=('fc', 'fh')) if y == 6 else Ins(n, ('fc',), ('fc', 'fh'))
    rp2 = (('b', 'c'), ('d', 'e'), hl, ('a',))
    if z == 0:
        return Ins(n, kind='ret', cond=CC[y])
    if z == 1:
        if not y & 1:
            return Ins(n, kind='pop', arg=(('a',), FLAGS) if y == 6 else (rp2[y >> 1][:1], rp2[y >> 1][1:]))
        if y == 1:
            return Ins(n, kind='ret')
        if y == 3:
            return Ins(n, kind='exx')
        if y == 5:
            return Ins(n, addr=hl, kind='jphl', arg=hl)
        return Ins(n, hl, ('sp',))
    if z == 2:
        return Ins(3, kind='jp', arg=word(), cond=CC[y])
    if z == 3:
        if y == 0:
            return Ins(3, kind='jp', arg=word())
        if y == 2:
            return Ins(2, ('a',), kind='out')
        if y == 3:
            return Ins(2, addr=('a',), kill=('a',))
        if y == 4:
            return Ins(n, hl, kind='exsp')
        if y == 5:
            return Ins(1, kind='exdehl')
        return Ins(n)
    if z == 4:
        return Ins(3, kind='call', arg=word(), cond=CC[y])
    if z == 5:
        if not y & 1:
            return Ins(n, kind='push', arg=(('a',), FLAGS) if y == 6 else (rp2[y >> 1][:1], rp2[y >> 1][1:]))
        return Ins(3, kind='call', arg=word())
    if z == 6:
        return alu(y, (), n + 1)
    return Ins(n, kind='call', arg=op & 0x38)


def indexed(b, name):
    op = b(1)
    hi, lo = name + 'h', name + 'l'
    ix = (hi, lo)
    if op == 0xCB:
        o = b(3)
        i = cb(o, None, 4, addr=ix, mem=True)
        r = R8[o & 7]
        if r and o >> 6 != 1:                            # the result goes to a register too
            i.defs = i.defs | {r}
        return i
    x, y, z = op >> 6, op >> 3 & 7, op & 7
    onmem = op in (0x34, 0x35, 0x36) or op != 0x76 and (x == 1 and 6 in (y, z) or x == 2 and z == 6)
    if onmem:
        i = plain(lambda k: b(k + 2), op, ('h', 'l'), R8, 3, ix)
        return i
    r8 = R8[:4] + (hi, lo) + R8[6:]
    touched = x == 1 and {y, z} & {4, 5} or x == 2 and z in (4, 5) or x == 0 and z in (4, 5, 6) and y in (4, 5) \
        or op in (0x09, 0x19, 0x21, 0x22, 0x23, 0x29, 0x2A, 0x2B, 0x39, 0xE1, 0xE3, 0xE5, 0xE9, 0xF9)
    if not touched:
        return Ins(1)                                    # a prefix that changes nothing
    i = plain(lambda k: b(k + 1), op, ix, r8, 2, ())
    if op == 0x21 or op in (0x22, 0x2A) or x == 0 and z == 6:
        i.n = {0x21: 4, 0x22: 4, 0x2A: 4}.get(op, 3)
    return i


def extended(b):
    op = b(1)
    x, y, z = op >> 6, op >> 3 & 7, op & 7
    hl = ('h', 'l')
    if x == 1:
        r = () if R8[y] is None else (R8[y],)
        if z == 0:
            return Ins(2, kill=set(r) | SZP | {'fh'}, addr=('b', 'c'))
        if z == 1:
            return Ins(2, r, addr=('b', 'c'), kind='out')
        if z == 2:
            return Ins(2, hl + RP[y >> 1] + ('fc',), set(hl) | FLAGS)
        if z == 3:
            q = RP[y >> 1]
            return Ins(4, (), q, load=True) if y & 1 else Ins(4, q, store=True)
        if z == 4:
            return Ins(2, ('a',), {'a'} | FLAGS)
        if z == 5:
            return Ins(2, kind='ret')
        if z == 6:
            return Ins(2)
        if y < 2:                                        # LD I,A / LD R,A
            return Ins(2, ('a',), kind='out')
        if y < 4:
            return Ins(2, kill={'a'} | SZP | {'fh'})
        if y < 6:                                        # RRD RLD
            return Ins(2, ('a',), {'a'} | SZP, kill=('fh',), addr=hl, load=True, store=True)
        return Ins(2)
    if x == 2 and y >= 4 and z < 4:
        if z == 0:
            return Ins(2, kill=('fp', 'fh'), addr=('h', 'l', 'd', 'e', 'b', 'c'), load=True, store=True, kind='block' if y > 5 else '')
        if z == 1:
            return Ins(2, ('a',), ('fz', 'fs', 'fh'), kill=('fp',), addr=('h', 'l', 'b', 'c'), load=True)
        if z == 2:
            return Ins(2, kill=('fz',), addr=('h', 'l', 'b', 'c'), store=True)
        return Ins(2, addr=('h', 'l', 'b', 'c'), load=True, kind='out')
    return Ins(2)


def swap(T, a, b):
    """The marks after an exchange of the registers a with the registers b"""
    to = dict(zip(a, b))
    to.update(zip(b, a))
    return frozenset(to.get(x, x) for x in T)


def judge(code, pc):
    """-> (None, or the words for why the byte read at pc matters; {computed jumps passed, to be asked of the replay})"""
    passed = set()
    try:
        _follow(code, pc, passed)
    except Matters as e:
        return str(e), passed
    return None, passed


def _follow(code, start, passed):
    todo, seen = [(start, frozenset(), (), True)], set()
    exx = ('b', 'c', 'd', 'e', 'h', 'l')
    while todo:
        state = todo.pop()
        if state in seen:
            continue
        seen.add(state)
        if len(seen) > STATES:
            raise Matters('the value goes too far to be followed to its end')
        pc, T, stack, first = state

        def byte(k):
            return code.byte(pc + k & 0xFFFF)
        i = decode(byte)
        at = '0x%04X' % pc
        for k in range(2 if byte(0) in (0xCB, 0xED, 0xDD, 0xFD) else 1):
            if code.changes(pc + k & 0xFFFF):
                raise Matters('the code at %s changes itself' % at)
        if i.addr & T:
            raise Matters('it goes into an address at %s' % at)
        data = bool(i.uses & T) or first and i.load
        if first and i.kind in ('ret', 'exsp'):
            raise Matters('an address is read from the screen at %s' % at)
        T2 = T - i.kill - i.defs | (i.defs if data else frozenset())
        if data and i.store and code.off(pc):
            raise Matters('it is stored off the screen at %s' % at)
        after = pc + i.n & 0xFFFF
        ways = []                                        # (pc, marks, stack)
        if i.kind == 'out':
            if data:
                raise Matters('it goes out of a port or a system register at %s' % at)
            ways = [(after, T2, stack)]
        elif i.kind == 'block':
            ways = [(after, T2, stack), (pc, T2, stack)]
        elif i.kind == 'exaf':
            ways = [(after, swap(T, ('a',) + tuple(FLAGS), ('^a',) + tuple('^' + f for f in FLAGS)), stack)]
        elif i.kind == 'exx':
            ways = [(after, swap(T, exx, tuple('^' + r for r in exx)), stack)]
        elif i.kind == 'exdehl':
            ways = [(after, swap(T, ('d', 'e'), ('h', 'l')), stack)]
        elif i.kind == 'exsp':
            if data or stack and stack[-1][0] == 'd' and (stack[-1][1] or stack[-1][2]):
                raise Matters('it is exchanged with the stack at %s' % at)
            ways = [(after, T2 - i.uses, stack[:-1])]
        elif i.kind == 'push':
            hi, lo = (bool(set(q) & T) for q in i.arg)
            if code.off(pc):                             # an ordinary stack; else the PUSH copies to the screen
                if len(stack) >= DEEP:
                    raise Matters('it goes deep into the stack at %s' % at)
                stack = stack + (('d', hi, lo),)
            ways = [(after, T2, stack)]
        elif i.kind == 'pop':
            hi = lo = first
            if not first and stack:
                top, stack = stack[-1], stack[:-1]
                if top[0] == 'd':
                    hi, lo = top[1:]
            rh, rl = (frozenset(q) for q in i.arg)
            ways = [(after, T - rh - rl | (rh if hi else frozenset()) | (rl if lo else frozenset()), stack)]
        elif i.kind in ('jr', 'jp', 'call', 'ret', 'jphl'):
            if i.cond:
                if i.cond in T:
                    raise Matters('it decides the jump at %s' % at)
                ways.append((after, T2, stack))
            if i.kind == 'jr':
                if code.changes(pc + 1 & 0xFFFF):
                    raise Matters('the code at %s changes itself' % at)
                ways.append((pc + 2 + i.arg & 0xFFFF, T2, stack))
            elif i.kind == 'jphl' or i.kind in ('jp', 'call') and i.n == 3 and (code.changes(pc + 1 & 0xFFFF) or code.changes(pc + 2 & 0xFFFF)):
                passed.add(pc)
                for to in code.jumps.get(pc, ()):
                    ways.append((to, T2, stack + (('r', after),) if i.kind == 'call' else stack))
            elif i.kind == 'jp':
                ways.append((i.arg, T2, stack))
            elif i.kind == 'call':
                if len(stack) >= DEEP:
                    raise Matters('it goes through more calls than are followed at %s' % at)
                ways.append((i.arg, T2, stack + (('r', after),)))
            elif stack and stack[-1][0] == 'r':
                ways.append((stack[-1][1], T2, stack[:-1]))
            elif stack and (stack[-1][1] or stack[-1][2]):
                raise Matters('it is pushed and returned to at %s' % at)
            elif stack:                                  # a pushed address: a computed jump
                passed.add(pc)
                for to in code.jumps.get(pc, ()):
                    ways.append((to, T2, stack[:-1]))
            else:
                passed.add(pc)
                for to in code.jumps.get(pc, ()):
                    ways.append((to, T2, stack))
        else:
            ways = [(after, T2, stack)]
        for to, marks, st in ways:
            if (marks or any(e[0] == 'd' and (e[1] or e[2]) for e in st)) and code.ran(to):
                todo.append((to, marks, st, False))
