"""Compare both Darkman loads in one diagnostic boot with Ocean's unmodified pulse loader."""
import argparse
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory

from skoolkit import CSimulator
from skoolkit.loadtracer import LoadTracer
from skoolkit.simutils import from_snapshot
from skoolkit.snapshot import Snapshot
from skoolkit.tape import parse_tzx

from . import darkman, nextboot, nxc, z80n, z80tonex
from .dizzy6 import _rw_simulator


def tape_points(sim, tape, side):
    first, stop, exit_pc = (33, 49, 0x84A3) if side == 1 else (51, 63, 0x5B00)
    blocks = parse_tzx(str(tape), start=first, stop=stop, timings=True).blocks
    for block in blocks:
        block.keys = None
    config = dict(accelerate_dec_a=0, accelerators=[], byte_fmt='02X', fast_load=False,
                  finish_tape=False, first_edge=0, in_min_addr=0x8000, list_accelerators=False,
                  pause=True, polarity=0, prefix='$', stop=0, timeout=3_500_000_000,
                  tracefile=None, trace_line='', word_fmt='04X')
    tracer = LoadTracer(sim, blocks, config, None)
    sim.set_tracer(tracer, False, False)
    regs = sim.registers
    for i in range(len(blocks) + 1):
        pc = (0xBA2B, 0xBA55)[i % 2] if i < len(blocks) else exit_pc
        tracer.stop = pc
        with redirect_stdout(StringIO()):
            tracer.run(0, sim.memory.o7ffd, 0, [0] * 16, 0)
        assert regs[24] == pc, (side, i, hex(regs[24]))
        if i < len(blocks):
            payload = bytes(blocks[i].data)[1:-1]
            end = regs[8] * 256 + regs[9]
            assert regs[1] & 1 and bytes(sim.memory[a] for a in range(end-len(payload), end)) == payload
        yield pc, i < len(blocks)


def boot_sim(nex):
    state = nextboot.boot(str(nex), 0xBF2F, nexload=True, sysrom=nextboot.system_rom3()[0], nr={10: 17})
    sim = _rw_simulator()(state['mem'], {})
    sim.registers[:] = state['R'][:]

    def nextreg(reg, value):
        state['nr'][reg] = value
        if 0x50 <= reg <= 0x57:
            state['mmu'][reg-0x50] = value
    sim.set_tracer(nextboot.NextPorts(state, nextreg))
    z80n.install(sim, nextreg)
    return state, sim


def advance(sim, pc):
    reads = 0
    for _ in range(6_000_000):
        here = sim.registers[24]
        if here == pc:
            return reads
        assert here != 0xBB0C, 'fell through to the EAR port'
        reads += here == 0x2000
        sim.opcodes[sim.memory[here]]()
    raise AssertionError(f'missed {pc:04x}, stopped at {sim.registers[24]:04x}')


def check(tape, package=None, built=None):
    with TemporaryDirectory() as tmp:
        start = Path(tmp) / 'start.z80'
        nex = Path(tmp) / 'darkman.nex'
        darkman.tape_start(darkman.tape_blocks(tape), start)
        patch = darkman.build(start, tape, nex)
        if built:
            assert built.read_bytes() == nex.read_bytes()
            nex = built
        if package:
            assert nxc.apply(package.read_bytes(), game=tape.read_bytes()) == nex.read_bytes()
        state, sim = boot_sim(nex)
        stock = from_snapshot(CSimulator, Snapshot.get(str(start)))
        tail = z80tonex.build_tail(z80tonex.Z80Snapshot(str(start)), patch.tail_addr, patch.slot1, True)[0]
        # The boot stub fills the tail's speed operand from the live machine.
        assert all(sim.memory[patch.tail_addr+i] == value for i, value in enumerate(tail) if i != 17)
        tail = bytes(sim.memory[patch.tail_addr+i] for i in range(len(tail)))
        mmu = state['mmu']
        for side in (1, 2):
            if side == 2:
                # Direct the two machines to the original copy-and-jump at the tape prompt.
                sim.registers[24] = stock.registers[24] = 0x6496
            stock.registers[25] = 0
            for pc, read in tape_points(stock, tape, side):
                assert advance(sim, pc) == int(read)
                assert len(sim.registers) == len(stock.registers) == len(darkman.CMP) + 1
                assert all(sim.registers[i] == stock.registers[i] for i in darkman.CMP)
                top = stock.memory.o7ffd & 7
                assert state['p7ffd'] == stock.memory.o7ffd
                assert mmu == [255, 255, 10, 11, 4, 5, top*2, top*2+1]
                assert state['nr'][10] & 16 == 0
                for bank, expected in enumerate(stock.memory.banks):
                    mmu[6:] = [2*bank, 2*bank+1]
                    got = bytes(sim.memory[a] for a in range(0xC000, 0x10000))
                    if bank == 2:
                        exact = bytearray(expected)
                        for off, data in [(0x3A82, patch.site), (0x3D00, tail)] + [(o, n) for o, _, n in patch.exits]:
                            exact[off:off+len(data)] = data
                        # Popped loader stack below the live SP. All live stack bytes compare.
                        sp = sim.registers[12] - 0x8000
                        if 0x3E98 < sp <= 0x3EC6:
                            exact[0x3E98:sp] = got[0x3E98:sp]
                        expected = exact
                    assert got == bytes(expected), (side, hex(pc), bank, [hex(i) for i in range(16384) if got[i] != expected[i]][:8])
                mmu[6:] = [2*top, 2*top+1]
            print(f'Side {side} passed at ${pc:04X}', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('tape', type=Path)
    parser.add_argument('--package', type=Path)
    args = parser.parse_args()
    check(args.tape, args.package)
