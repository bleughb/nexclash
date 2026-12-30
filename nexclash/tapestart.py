"""A build's start state at the moment a tape's own loader starts the game.

    python -m nexclash.tapestart TAPE -o START.z80 --at 0x5D40 [--machine 48|128] [--press K] [--after FRAMES] [--clear 5B00-5BFF]

A tape patch carries the bytes of its start state that are not on the tape, 8,192 at most. A state saved later (a recording's
start, a title that has run for a while, a level in play) holds what the game made since: its screens, its variables, its
unpacked levels. That looks like a packed tape and is not one. Taken here, the same tape gives nearly every byte:

    Pang                 17,678 carried from stage 13, 2,253 from the start of its main program
    Amaurote             10,195 carried from the title, 614 from the loader's USR
    Preliminary Monty     9,089 carried from the title, 5,299 from 25 frames after the loader's USR

--at      the address the loader jumps or calls to (read it in the loader; SkoolKit's tapinfo.py -b lists a BASIC one)
--press   a key held until then, for a loader that asks something first (it must be past its last block)
--after   frames to run on from there, for a build whose hooks need what the game's first lines set up
--clear   RAM the loader leaves dirty and the game never reads before it writes: zeroed, for a place the build or the loader on
          the Next needs empty, as 0x5B00 to 0x5B57 for the plain game of a build with banks of its own (say how that was
          checked in the game's notes)
The state is deterministic. The loads are SkoolKit's (tap2sna); tape2snap.py finds a start nobody has looked for yet."""
import argparse
import os
import sys
import tempfile

FPS_CAP = 1500                          # frames to look for the address after a key


def state_at(tape, addr, machine=48, press=None, after=0, clear=()):
    """-> the .z80 bytes of the machine when the PC first is addr, `after` frames later, the ranges of `clear` zeroed."""
    from skoolkit import tap2sna
    from . import machine as mc
    with tempfile.TemporaryDirectory() as tmp:
        z = os.path.join(tmp, 's.z80')
        args = ['-c', 'machine=%d' % machine] + ([] if press else ['--start', str(addr)]) + [tape, z]
        out, sys.stdout = sys.stdout, open(os.devnull, 'w')
        try:
            tap2sna.main(args)
        finally:
            sys.stdout.close()
            sys.stdout = out
        m = mc.Machine(z)
    if press:
        run_to(m, addr, frozenset([press]))
    elif m.sim.registers[mc.PC] != addr:
        raise ValueError('the load ended at %04X, not at %04X' % (m.sim.registers[mc.PC], addr))
    for _ in range(after):
        m.frame()
    data = m.z80_bytes()
    return zeroed(data, clear) if clear else data


def run_to(m, addr, held):
    """Run the machine, with the keys held, until the PC is addr."""
    from skoolkit.simutils import PC, T, IFF
    from . import sk
    regs, mem = m.sim.registers, m.sim.memory

    class There(Exception):
        pass

    def step(_, pc):
        if pc == addr:
            raise There
        last[0] = pc
        if regs[T] >= m.frame_t:
            raise StopIteration
    m.held, last = held, [regs[PC]]
    for _ in range(FPS_CAP):
        try:
            sk.exec_frame(m.sim, 65535, None, step)
        except There:
            m.held = frozenset()
            return
        except StopIteration:
            pass
        regs[T] = 0
        if regs[IFF]:
            if mem[last[0]] == 0x76:
                regs[PC] = (regs[PC] + 1) % 65536
            m.sim.accept_interrupt(regs, mem, 0)
    raise ValueError('%04X was not reached in %d frames' % (addr, FPS_CAP))


def zeroed(z80, ranges):
    """The .z80 with ranges of 0x4000-0xBFFF (banks 5 and 2) zeroed."""
    from skoolkit.snapshot import Snapshot
    with tempfile.TemporaryDirectory() as tmp:
        p = os.path.join(tmp, 's.z80')
        with open(p, 'wb') as f:
            f.write(z80)
        s = Snapshot.get(p)
        for lo, hi in ranges:
            if not 0x4000 <= lo <= hi < 0xC000:
                raise ValueError('only 4000-BFFF can be cleared')
            s.poke(['%d-%d,0' % (lo, hi)])
        s.write(p)
        with open(p, 'rb') as f:
            return f.read()


def main(argv=None):
    num = lambda s: int(s, 0) if s.lower().startswith('0x') else int(s, 16)
    ap = argparse.ArgumentParser(prog='python -m nexclash.tapestart', description=__doc__.split('\n')[0])
    ap.add_argument('tape')
    ap.add_argument('-o', '--out', required=True)
    ap.add_argument('--at', required=True, type=num, help='the address the loader starts the game at (hex)')
    ap.add_argument('--machine', type=int, default=48, choices=(48, 128))
    ap.add_argument('--press', help='a key (K, ENTER, SPACE ...) held until the address is reached')
    ap.add_argument('--after', type=int, default=0, metavar='FRAMES')
    ap.add_argument('--clear', action='append', default=[], metavar='FROM-TO', type=lambda s: tuple(num(x) for x in s.split('-')))
    a = ap.parse_args(argv)
    data = state_at(a.tape, a.at, a.machine, a.press, a.after, a.clear)
    with open(a.out, 'wb') as f:
        f.write(data)
    print('start at %04X%s: %s, %d bytes' % (a.at, ', %d frames on' % a.after if a.after else '', a.out, len(data)))


if __name__ == '__main__':
    sys.exit(main())
