"""What a 48K machine reads of its ROM, for a 48K game recorded on a 128K: nothing of a build may lie on it.

The 128K run of the same game need never come to those reads (a game may ask the ROM which machine it is on), so the recordings of a
128K cannot show them. The game is run free as a 48K with random keys, and every read below 0x4000 by code in RAM is listed.

    python -m nexclash.rom48 SNAPSHOT BUILD.nex [..]    = what of the build's ROM bytes such a run reads
    python -m nexclash.rom48 --selfcheck

Not proof of absence: a part the random keys do not reach reads nothing.
"""
import random
import sys

from skoolkit import read_bin_file

from . import designsim as sim

RUNS, FRAMES = 4, 1500          # the first run without keys, the others with random ones


def paged_as_48k(m):
    """A 128K state that stands as a 48K does: the 48K ROM and bank 0"""
    return m.is128 and m.out7ffd & 0x17 == 0x10


def as48(m):
    """A 128K state paged as a 48K -> the same state on a 48K (a 48K state: a copy of it)"""
    block = bytearray(m.block)
    block[0x20000:0x24000] = read_bin_file(sim.ROM48)
    out = sim.M(block, [int(x) for x in m.R], 0, False)
    out.R[sim.CLOCK] = 0
    return out


def reads(m, runs=RUNS, frames=FRAMES):
    """m: a state (not changed) -> {ROM offset: address of a reading instruction} over the free runs as a 48K"""
    out = {}
    for run in range(runs):
        s, c, rnd = as48(m), sim.Cov(), random.Random(run)
        held = []

        def keys(f):
            if run and f % 25 == 0:
                held[:] = rnd.sample(sorted(sim.KEYBITS), rnd.randrange(3))
            return held
        sim.play(s, frames, (), None, keys=keys, c=c)
        for pc, offsets in c.rom_reads.items():
            for o in offsets:
                out.setdefault(o, pc)
    return out


def rom_changes(nex, snapshot):
    """Offsets where the alternate ROM of a build, at the game's entry, holds bytes of its own: neither the 48K ROM's nor those of the 128K's ROM 1,
    which a build of a 128K state carries on purpose (it shows what that machine shows)"""
    from . import nextboot, z80tonex
    st = nextboot.boot(nex, z80tonex.Z80Snapshot(snapshot).pc)
    if not st['nr'].get(0x8C, 0) & 0x80:
        return []
    return own_bytes(st['alt'][1])


def own_bytes(alt):
    """alt: an alternate ROM image -> the offsets of its bytes that no Sinclair ROM has there"""
    roms = read_bin_file(sim.ROM48), read_bin_file(sim.ROM128[1])
    return [a for a in range(0x4000) if all(alt[a] != rom[a] for rom in roms)]


def hits(read, taken, what="the build's ROM byte"):
    """read: reads(); taken: ROM offsets a build holds -> lines, at most 8"""
    return ['%s 0x%04X is read by 0x%04X in a 48K run' % (what, a, read[a]) for a in sorted(set(taken) & set(read))][:8]


def check(snapshot, *nexes, **how):
    """-> lines of faults; [] also for a snapshot of a 128K that does not stand as a 48K"""
    from skoolkit.snapshot import Snapshot
    m = sim.load(Snapshot.get(snapshot))
    if m.is128 and not paged_as_48k(m):
        return []
    taken = sorted({a for nex in nexes for a in rom_changes(nex, snapshot)})
    return hits(reads(m, **how), taken) if taken else []


def selfcheck():
    """Planted: a 48K game that reads one ROM byte only when the machine is a 48K (its ROM has other bytes than the 128K's)"""
    block = bytearray(sim.SIZE)
    block[0x20000:0x24000] = read_bin_file(sim.ROM48)
    own = block[0x20000 + 0x0001]
    block[0x24000:0x28000] = block[0x20000:0x24000]
    block[0x20001] = own ^ 255                      # the other ROM of this made-up 128K
    # at 0x8000: LD A,(0x0001) / CP own / JR NZ,$ / LD A,(0x3902) / JR $
    code = bytes((0x3A, 0x01, 0x00, 0xFE, own, 0x20, 0xFE, 0x3A, 0x02, 0x39, 0x18, 0xFE))
    block[2 * 0x4000:2 * 0x4000 + len(code)] = code
    plain = sim.M(bytearray(0x10000 + sim.SIZE)[:sim.SIZE], [0] * 29, 0, False)
    regs = [int(x) for x in plain.R]
    regs[24] = 0x8000
    m = sim.M(block, regs, 0x10, True)
    bad = []
    if not paged_as_48k(m):
        bad.append('rom48: a 128K standing as a 48K is not seen')
    got = reads(m, runs=1, frames=3)
    if got.get(0x3902) != 0x8007 or not hits(got, [0x3902, 0x3903]) or hits(got, [0x3903, 0x3904]):
        bad.append('rom48: the read a 48K alone makes: %s' % {hex(k): hex(v) for k, v in got.items()})
    alt = bytearray(read_bin_file(sim.ROM128[1]))
    alt[0x3A98] ^= 255
    if own_bytes(alt) != [0x3A98] or own_bytes(read_bin_file(sim.ROM48)):
        bad.append("rom48: a 128K ROM with one byte of the build's own: %s" % [hex(a) for a in own_bytes(alt)[:8]])
    return bad


def main(argv):
    if argv == ['--selfcheck']:
        bad = selfcheck()
        print('rom48 selfcheck: %s' % ('; '.join(bad) or 'ok'))
        return 1 if bad else 0
    if len(argv) < 2:
        print(__doc__)
        return 2
    bad = check(*argv)
    print('\n'.join(bad) or 'no byte of the build read')
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
