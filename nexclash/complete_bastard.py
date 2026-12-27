"""How to be a Complete Bastard: engine in progress (step 1 of the build: what a skipped figure plot leaves behind).

The hooks at 0xBF6A (plain) and 0xBFCC (mirrored) will draw a figure (types 0-16, three columns) on Layer 2 instead of
the game's plotter. The plotter is then not run, so the hook owes its T, R and registers. `skipped` is that formula, counted
from the instructions after the four displaced bytes (LD A,(HL) / INC HL / CP 1) to the plotter's return, with no memory
contention (the original has some: code here is never slower than the original). `python -m nexclash.complete_bastard START.z80`
runs the unit cases against the simulator."""
import random
import sys

PLAIN, MIRRORED = 0xBF6A, 0xBFCC      # not-address: the two hook places (to move to the sites table)
TYPE = 0xC1A8                         # not-address: the kind of the thing being drawn
ROW = 26                              # bytes of a buffer row


def skipped(mirrored, typ, rows, pic, bc):
    """-> dict t, r, a, f, bc, de, hl, ix_low. typ 0: one plot of `rows` rows (the caller's IXL); typ 1-16: a head of 8 rows
    and a body of 24, IXL set by the game. `pic`: the address just after the picture's header byte, for types 1-16 the BODY's
    (the head's own picture does not show in the result: the body is plotted last). `bc`: the buffer place on entry."""
    pre_t, pre_r = (73, 10) if mirrored else (61, 8)      # DI ... the first row, and LD SP / EI / RET
    plot = lambda n: (pre_t + 174 * n, pre_r + 29 * n)
    if typ == 0:
        t, r = plot(rows)
        t, r, total, last = t + 46, r + 5, rows, rows
    else:
        (th, rh), (tb, rb) = plot(8), plot(24)
        t = 41 + 238 + th + (33 if mirrored else 21) + tb
        r = 5 + 26 + rh + (5 if mirrored else 3) + rb
        total, last = 32, 24
    end = (bc + ROW * total + 2 * mirrored) & 0xFFFF
    # the last row: LD A,n / ADD A,C / LD C,A / ADC A,B / SUB C / LD B,A, then DEC IXl to zero (keeps only the carry)
    step = 28 if mirrored else 24
    c0 = (end - step) & 0xFF
    b0 = (end - step) >> 8 & 0xFF
    c1, cy = (c0 + step) & 0xFF, (c0 + step) >> 8
    f = 0x42 | (1 if ((c1 + b0 + cy) & 0xFF) < c1 else 0)
    return {'t': t, 'r': r, 'a': end >> 8, 'f': f, 'bc': end, 'ix_low': 0,
            'de_at': (pic + 6 * last - 2) & 0xFFFF, 'h': 0xFD, 'l_from': 'e' if mirrored else 'd'}


# ---- unit cases ---------------------------------------------------------------------------------------------------------
def _run(mem, mirrored, typ, rows, pic, bc, variant):
    from skoolkit.simulator import Simulator
    from skoolkit.simutils import A, B, C, D, E, F, H, L, IXl, PC, R, SP, T
    m = bytearray(mem)
    m[TYPE] = typ
    m[0xC1A6:0xC1A8] = variant.to_bytes(2, 'little')      # not-address: the guest's head picture offset
    m[pic - 1] = 0                                        # a header byte other than 1: three columns
    start, sp, out = MIRRORED if mirrored else PLAIN, 0x6137, 0x5B00      # not-address: the game's stack, a way out
    m[sp:sp + 2] = out.to_bytes(2, 'little')
    sim = Simulator(m, {'SP': sp, 'PC': start, 'BC': bc, 'HL': pic - 1, 'IXl': rows}, state={'iff': 1})
    reg = sim.registers
    for _ in range(3):
        sim.opcodes[sim.memory[reg[PC]]]()
    t0, r0 = reg[T], reg[R]
    for _ in range(100000):
        if reg[PC] == out:
            break
        sim.opcodes[sim.memory[reg[PC]]]()
    got = {'t': reg[T] - t0, 'r': (reg[R] - r0) & 0x7F, 'a': reg[A], 'f': reg[F], 'bc': reg[C] | reg[B] << 8,
           'ix_low': reg[IXl], 'de': reg[E] | reg[D] << 8, 'h': reg[H], 'l': reg[L], 'sp': reg[SP]}
    return got, sim.memory


def unit_cases(mem, trials=40):
    """-> (cases, list of differences). `mem`: the game's 64K."""
    rnd, n, bad = random.Random(1), 0, []
    bodies = [0x6C51 + 0xC1 * i for i in range(8)], [0x6C81 + 0xC1 * i for i in range(8)], [0x7259 + 0x91 * i for i in range(8)]      # not-address: the figure pictures
    for mirrored in (False, True):
        for typ in range(17):
            for k in range(trials):
                rows = (1, 2, 7, 24, 32, 56)[k % 6] if typ == 0 else 32
                pic = rnd.choice(bodies[0 if typ == 0 else 1 if typ <= 8 else 2])
                bc = 0xC350 + rnd.randrange(3, 20) + ROW * rnd.randrange(0, 56)      # not-address: the buffer
                want = skipped(mirrored, typ, rows, pic, bc)
                got, m = _run(mem, mirrored, typ, rows, pic, bc, 0x31 * rnd.randrange(8))
                de = m[want['de_at']] | m[want['de_at'] + 1] << 8
                exp = {x: want[x] for x in ('a', 'f', 'bc', 'ix_low', 'h', 't')}
                exp.update(r=want['r'] & 0x7F, de=de, l=de & 0xFF if mirrored else de >> 8, sp=0x6139)      # not-address
                n += 1
                if got != exp:
                    bad.append((mirrored, typ, rows, hex(bc), {x: (got[x], exp[x]) for x in exp if got[x] != exp[x]}))
    return n, bad


if __name__ == '__main__':
    from .z80tonex import load_snapshot
    s = load_snapshot(sys.argv[1])
    mem = bytearray(65536)                                # not-address: 64K, banks 5, 2 and 0 (port 0x7FFD = 0x10)
    for base, bank in ((0x4000, 5), (0x8000, 2), (0xC000, 0)):      # not-address: the 16K slots
        mem[base:base + 0x4000] = s.banks[bank]                      # not-address: 16K
    n, bad = unit_cases(mem)
    print('unit cases', n, 'differences', len(bad), bad[:5])
    sys.exit(1 if bad else 0)
