"""Test the simulator's zxnDMA (nexclash/dma.py SimDMA) on made-up builds with planted faults: `python -m nexclash.dma_simcheck`.

A .nex of a few bytes is booted as a build is; its hook sends one DMA program each time round the game's loop. Seen through
the same taps as a CPU's OUT: the sprite tap, the pace run and the divergence check."""
import os
import struct
import tempfile

from . import dma

LOOP, HOOK, DATA, DEST, PATTERNS = 0x8000, 0x8200, 0x9000, 0xA000, 0x005B


def program(src=DATA, length=128, dest=PATTERNS, wr0=0x7D, wr1=0x14, wr2=0x28, wr4=0xAD, timing=(), extra=()):
    """The bytes an engine sends: reset, WR0 (A address, length), WR1, WR2, WR4 (B address), WR5, load, enable."""
    t = list(timing)
    return bytes([0x83, 0xC3, wr0, src & 255, src >> 8, length & 255, length >> 8,
                  wr1 | (0x40 if t else 0)] + t + [wr2 | (0x40 if t else 0)] + t +
                 [wr4, dest & 255, dest >> 8, *extra, 0x82, 0xCF, 0x87])


def _original():
    """The game: CALL a routine, count at DATA+0x200, wait, again; 128 bytes of a picture at DATA."""
    ram = bytearray(16384)
    ram[0:16] = bytes((0xCD, 0x00, 0x81, 0x21, 0x00, 0x92, 0x34, 0x06, 0x00, 0x10, 0xFE, 0xC3, 0x00, 0x80, 0, 0))
    ram[0x100] = 0xC9
    ram[DATA - LOOP:DATA - LOOP + 128] = bytes([0x11]) * 128
    return ram


def build(prog, port=0x6B):
    """-> the .nex's path: the game with its CALL turned into a hook that sends `prog` to the DMA's port with an OTIR."""
    ram = _original()
    ram[1:3] = struct.pack('<H', HOOK)
    at = HOOK + 32
    hook = bytes((0xF5, 0xC5, 0xE5, 0x21, at & 255, at >> 8, 0x01, port, len(prog), 0xED, 0xB3, 0xE1, 0xC1, 0xF1, 0xC9))
    ram[HOOK - LOOP:HOOK - LOOP + len(hook)] = hook
    ram[at - LOOP:at - LOOP + len(prog)] = prog
    hdr = bytearray(512)
    hdr[0:8] = b'NextV1.2'
    hdr[12:16] = struct.pack('<HH', 0xBF00, LOOP)
    hdr[18] = hdr[18 + 2] = 1                                    # banks 2 and 0, in the file in that order
    fd, path = tempfile.mkstemp(suffix='.nex')
    os.write(fd, bytes(hdr) + bytes(ram) + bytes(16384))
    os.close(fd)
    return path


def _booted(prog, port=0x6B):
    from . import pacerun
    path = build(prog, port)
    try:
        return pacerun.converted_sim(path, LOOP, tail=False)
    finally:
        os.remove(path)


def _once(prog, port=0x6B, speed=0):
    """One round of the game's loop -> (sim, st, the port writes a tap on the outside saw)."""
    sim, st = _booted(prog, port)
    seen, inner = [], sim.tracer

    class Tap:
        def read_port(self, regs, p):
            return inner.read_port(regs, p)

        def write_port(self, regs, p, v, *x):
            if p & 0xFF not in dma.PORTS:
                seen.append((p, v))
            return inner.write_port(regs, p, v, *x)
    sim.set_tracer(Tap())
    st['nr'][7] = speed
    mem, R = sim.memory, sim.registers
    for _ in range(2000):
        sim.opcodes[mem[R[24]]]()
        if R[24] == LOOP + 3:
            break
    return sim, st, seen


def _paced(prog):
    from . import pacerun
    sim, st = _booted(prog)
    return pacerun.run(sim, 3, (LOOP,), st=st)


def _diverges(prog):
    """-> the divergence check of the build against the game over a few passes."""
    from skoolkit.simulator import Simulator
    from . import divergence
    m = [0] * 0x8000 + list(_original()) + [0] * 16384
    regs = {'PC': LOOP, 'SP': 0xBF00, 'I': 0x3F, 'R': 0}

    def original():
        return divergence.Machine(Simulator(divergence.tap_memory(m), dict(regs)), None, 0, [(0, None, [])])
    sim, st = _booted(prog)
    sim.registers[12] = regs['SP']
    built = divergence.Machine(sim, st, 0, [(0, None, [])])
    return divergence.check(original(), built, LOOP, 6, spare=original(), r_free='no read of R')


def selfcheck():
    """-> [failures]."""
    bad = []

    def want(ok, what):
        if not ok:
            bad.append('simulator DMA: ' + what)
    pattern = [(PATTERNS, 0x11)] * 128
    sim, st, seen = _once(program())
    d = st['zxndma']
    want(seen == pattern and d.problem is None, 'a pattern by DMA: %d port writes, %r' % (len(seen), d.problem))
    want((d.jobs, d.bytes, d.t) == (1, 128, 128 * 6), 'reset timing, 3.5 MHz: %r, want 768 T' % ((d.jobs, d.bytes, d.t),))
    for name, speed, timing, per in (('28 MHz, reset timing', 3, (), 6), ('28 MHz, 2 + 2 cycles', 3, (2,), 5), ('3.5 MHz, 2 + 2 cycles', 0, (2,), 4)):
        d = _once(program(timing=timing), speed=speed)[1]['zxndma']
        want(d.t == 128 * per and d.problem is None, '%s: %d T for 128 bytes, want %d (%r)' % (name, d.t, 128 * per, d.problem))
    clock = [_once(program(length=n))[0].registers[25] for n in (1, 128)]
    want(clock[1] - clock[0] == 127 * 6, 'the CPU is not held for the transfer: %r' % clock)
    seen = _once(program(), port=0x0B)[2]
    want(len(seen) == 129, 'port 0x0B moves length + 1: %d' % len(seen))
    sim = _once(program(dest=DEST, wr2=0x10))[0]
    want(sim.memory[DEST] == sim.memory[DEST + 127] == 0x11 and sim.memory[DEST + 128] == 0, 'memory to memory')
    sim = _once(program(src=DEST + 127, dest=DATA, wr0=0x79, wr1=0x04, wr2=0x10))[0]      # B -> A, A going down
    want(sim.memory[DEST + 127] == 0x11 and sim.memory[DEST] == 0x11, 'B to A with a decrementing address')
    # planted faults
    seen = _once(program(length=64))[2]
    want(seen != pattern and len(seen) == 64, 'a wrong length passes: %d bytes' % len(seen))
    sim, st, seen = _once(program(wr0=0x79))                                                 # port -> memory
    want(not seen and sim.memory[DATA] == 0xFF, 'a wrong direction passes: %d writes, 0x%02X' % (len(seen), sim.memory[DATA]))
    for name, prog, word in (('auto-restart', program().replace(b'\x82\xCF', b'\xA2\xCF'), 'auto-restart'),
                             ('byte mode', program(wr4=0x8D), 'byte-at-a-time'), ('an extended command', program(extra=(0xD7, 0)), 'extended'),
                             ('a prescaler', program(timing=(0x22, 10)).replace(b'\x54\x22\x0a', b'\x54\x02'), 'prescaler'),
                             ('no LOAD', program().replace(b'\xCF\x87', b'\x87'), 'without LOAD')):
        sim, st, seen = _once(prog)
        why = st['zxndma'].problem or ''
        want(word in why and (word == 'prescaler' or not seen), '%s is not refused: %r, %d writes' % (name, why, len(seen)))
    res = _paced(program())
    want(res['dma'] == 0 and res['dma_run'] and res['counts'][LOOP], 'the pace run does not count a modelled transfer: %r' % res['dma_why'])
    res = _paced(program(wr4=0x8D))
    want(res['dma'] > 0 and 'byte-at-a-time' in (res['dma_why'] or ''), 'the pace run counts a transfer that is not modelled')
    for name, prog, verdict in (('patterns only', program(), 'PASS'), ('a game byte hit', program(dest=DATA + 0x100, wr2=0x10, length=4), 'FAULT'),
                                ('a mode not modelled', program(wr4=0x8D), 'UNMEASURED')):
        res = _diverges(prog)
        want(res['verdict'] == verdict, 'divergence, %s: %s, want %s (%r)' % (
            name, res['verdict'], verdict, [x.get('why') for x in res['divergences']][:2] or res.get('dma')))
    return bad


if __name__ == '__main__':
    found = selfcheck()
    print('\n'.join(found) or 'simulator DMA selfcheck: passed')
    raise SystemExit(bool(found))
