"""Compare the native post-HALT hook with the original game at each recorded update."""

import gzip
import multiprocessing
import os
import struct
import subprocess
import tempfile
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from . import double_dragon as dragon, rzx

REGISTERS = struct.Struct('<I30I')
INTERVAL = struct.Struct('<II')


def _segments(recording, folder):
    """Keep the creator block and each mission's original snapshot and inputs."""
    raw = Path(recording).read_bytes()
    header = raw[:10]
    parts = []
    offset = 10
    while offset < len(raw):
        size = rzx._block_length(raw, offset, recording)
        block = raw[offset : offset + size]
        offset += size
        if block[0] == 0x10:
            header += block
        elif block[0] == 0x30:
            start = block
        elif block[0] == 0x80:
            path = folder / ('mission-%d.rzx' % (len(parts) + 1))
            path.write_bytes(header + start + block)
            parts.append(path)
    return parts


def _probe(folder):
    configured = os.environ.get('NEXCLASH_OVERSPEC_CORE')
    roots = (
        [Path(configured)]
        if configured
        else [parent / 'boox-air3c' / 'classic' for parent in dragon.ROOT.parents]
    )
    core = next((p for p in roots if (p / 'nx.c').is_file()), None)
    if core is None:
        raise ValueError('Set NEXCLASH_OVERSPEC_CORE to the OverSpec classic source directory')
    exe = folder / 'double_dragon_probe'
    subprocess.run(
        [
            os.environ.get('CC', 'cc'),
            '-O2',
            '-I',
            str(core),
            str(dragon.ROOT / 'tools/double_dragon/verify.c'),
            '-o',
            str(exe),
            '-lz',
            '-lm',
        ],
        check=True,
    )
    return exe


def _mission(job):
    mission, path, layout, exe, nex, symbols, limit = job
    states = path.with_suffix('.gz')
    keys = path.with_suffix('.keys')
    _, events, _ = rzx.read_segments(str(path))[0]
    rows = min(limit or len(events.frames), len(events.frames))
    mask = bytearray(5120)
    normal, inverse = layout['normal'], layout['inverse']
    compose = layout['compose']
    counts = Counter()
    previous = None
    with gzip.open(states, 'wb', compresslevel=1) as data, keys.open('wb') as ports:

        def observe(pc, sim):
            nonlocal previous
            mem, regs = sim.memory, sim.registers
            if pc == compose:
                mask[:] = bytes(5120)
            elif pc in (normal, inverse):
                dst = regs[4] * 256 + regs[5] - 0xEC00
                src = regs[6] * 256 + regs[7]
                if not 0 <= dst < len(mask):
                    raise ValueError('plot outside the playfield at %04x' % (dst + 0xEC00))
                ink = mem[src + 1] if pc == normal else 0
                mask[dst] |= (~mem[src] & 255) | ink
            else:
                frame = sim.tracer.frame_index
                stack = regs[12]
                gameplay = mem[stack] + 256 * mem[stack + 1] == layout['caller']
                counts['gameplay' if gameplay else 'other copies'] += 1
                data.write(REGISTERS.pack(frame, *list(regs)[:30]))
                data.write(b''.join(mem.memory[1:]))
                data.write(mask if gameplay else bytes(5120))
                if previous is not None:
                    inputs = b''.join(events.data[x.start : x.end] for x in events.frames[previous:frame])
                    ports.write(INTERVAL.pack(frame - previous, len(inputs)))
                    ports.write(inputs)
                previous = frame

        frames, error = rzx.trace(str(path), {compose, normal, inverse, 0xE615}, observe, stop=rows)
        if error or frames != rows:
            raise ValueError('mission %d replayed %d/%d frames: %s' % (mission, frames, rows, error))
        ports.write(INTERVAL.pack(0, 0))
    cmd = [
        str(exe),
        str(nex),
        str(states),
        str(keys),
        hex(symbols['install_level']),
        hex(symbols['options']),
        str(mission),
    ]
    run = subprocess.run(cmd + ['0'], text=True, capture_output=True)
    if run.returncode:
        raise ValueError('mission %d native comparison: %s %s' % (mission, run.stderr, run.stdout))
    updates, intervals, archive_delta, slots, bad = map(int, run.stdout.split())
    if bad or updates != counts['gameplay'] + counts['other copies']:
        raise ValueError('mission %d has incomplete or different presentations' % mission)
    negative = subprocess.run(cmd + ['1'], capture_output=True)
    if negative.returncode:
        raise ValueError('mission %d did not detect missing sprites' % mission)
    counts.update(
        {
            'frames': frames,
            'updates': updates,
            'intervals': intervals,
            'archive interval differences': archive_delta,
            'negatives': 1,
            'missions': 1,
        }
    )
    return counts, slots


def compare_with_negatives(patch, recording, limit=None):
    """The standard verifier takes a fresh original-plot oracle from the supplied recording."""
    with tempfile.TemporaryDirectory(prefix='dragon-verify-') as temp:
        folder = Path(temp)
        parts = _segments(recording, folder)
        if len(parts) != 7:
            raise ValueError('expected the seven mission snapshots in the Double Dragon recording')
        exe = _probe(folder)
        jobs = [
            (i, part, patch.layouts[i - 1], exe, patch.output, patch.sym, limit)
            for i, part in enumerate(parts, 1)
        ]
        total, peak = Counter(), 0
        method = 'fork' if 'fork' in multiprocessing.get_all_start_methods() else 'spawn'
        with ProcessPoolExecutor(
            max_workers=min(7, os.cpu_count() or 1), mp_context=multiprocessing.get_context(method)
        ) as pool:
            for counts, slots in pool.map(_mission, jobs):
                total.update(counts)
                peak = max(peak, slots)
        total['peak slots'] = peak
        return total


# ---------------------------------------------------------------------------------------------
# The fix off's delivery (1.1): the tape start and the tape banks on the Next model, against the real tape
# ---------------------------------------------------------------------------------------------

STUB_LOAD = '373effdd2160ea1196'          # SCF / LD A,FF / LD IX,EA60 / LD DE,0096: mission n's request for stub n + 1
REWIND = 'dd2150c3111000af37'             # LD IX,C350 / LD DE,0010 / XOR A / SCF: the rewind's header request
REWOUND = 0xEA9C                          # the opening loader after its three loads (then the title screen)
TAPE_CODE = ((0x0556, 0x05E2), (0xF02A, 0xF03D))   # the ROM's LD-BYTES and the opening loader's reader


class TapeWait(Exception):
    """The fix off reached tape-reading code (or never got where it should)."""


def tape_banks(patch):
    """{bank: 16K} as TAP1 fills banks 16-30 from the player's tape: a fresh plan(), since apply() (the fix on) puts
    its own mission images in patch.extra_banks."""
    fresh = dragon.DragonPatch(patch.tape)
    fresh.plan()
    return {b: bytes(v) for b, v in fresh.extra_banks.items()}


def fed_machine(start, extra):
    """A .z80 (bytes) on the Next model: Sinclair's ROM at 0000-3FFF, extra = the tape banks. -> (sim, mem)."""
    from . import z80tonex as zt
    from .build import rom48
    from .next128mem import NextMem, _machine, _regs_of
    fd, path = tempfile.mkstemp(suffix='.z80')
    with os.fdopen(fd, 'wb') as f:
        f.write(bytes(start))
    try:
        s = zt.Z80Snapshot(path)
    finally:
        os.remove(path)
    mem = NextMem([bytes(s.banks[b]) for b in range(8)], s.port7ffd, rom48(), extra)
    sim, _ = _machine(mem, _regs_of(s))
    return sim, mem


def _fed_to(sim, mem, stop, limit=40_000_000):
    """Run to PC stop; TapeWait at any tape-reading code (TAPE_CODE) or past limit instructions."""
    R, ops = sim.registers, sim.opcodes
    n = 0
    while R[24] != stop:
        pc = R[24]
        for lo, hi in TAPE_CODE:
            if lo <= pc <= hi and (pc >= 0x4000 or mem.mmu[0] == 0xFF):
                raise TapeWait('tape wait at $%04X' % pc)
        ops[mem[pc]]()
        n += 1
        if n > limit:
            raise TapeWait('no $%04X in %d instructions (PC $%04X)' % (stop, limit, R[24]))


def _irq(sim, mem):
    """One IM 2 interrupt (the selected trainer's first-IRQ bootstrap), run to its return."""
    R = sim.registers
    pc, sp = R[24], (R[12] - 2) & 0xFFFF
    mem[sp], mem[sp + 1] = pc & 255, pc >> 8
    R[12], R[26] = sp, 0
    vector = R[14] * 256 + 255
    R[24] = mem[vector] + 256 * mem[vector + 1]
    _fed_to(sim, mem, pc, 2_000_000)


def _ram(mem):
    return bytes(mem[a] for a in range(0x4000, 0x10000))


def _goto(sim, mem, pattern, what):
    ram = _ram(mem)
    pos = ram.find(bytes.fromhex(pattern), 0x9056 - 0x4000)
    if pos < 0:
        raise TapeWait('no %s in the mission in memory' % what)
    sim.registers[24] = 0x4000 + pos


def fed_start(start, patch):
    """The fix off's start (bytes) on the Next model with the tape banks, run from its PC (tape_init in bank 1) to the
    opening loader at $EA9C. -> (sim, mem)"""
    sim, mem = fed_machine(start, tape_banks(patch))
    _fed_to(sim, mem, REWOUND, 1000)
    return sim, mem


def start_registers(raw):
    """A .z80 (bytes)'s registers in the Simulator's order, T-states aside. -> list"""
    from . import z80tonex as zt
    from .next128mem import _regs_of
    fd, path = tempfile.mkstemp(suffix='.z80')
    with os.fdopen(fd, 'wb') as f:
        f.write(bytes(raw))
    try:
        s = zt.Z80Snapshot(path)
    finally:
        os.remove(path)
    regs = _regs_of(s)
    return regs[:25] + regs[26:28]


def fed_handovers(start, patch, selected=(), rewind=True):
    """The fix off (start bytes + the tape banks) on the Next model, as the player does it with no tape: tape_init to
    the opening loader (event start), the first IRQ (a selected trainer's bootstrap), then each mission's request for
    the next stage stub, run until the stub's jump into the overlay at 9056; then (rewind) mission 7's rewind, run
    until the opening loader has its three blocks ($EA9C). TapeWait if any tape-reading code runs.
    -> ([(event, 48K at 4000, SP)], the registers at $EA9C), eight events (seven with rewind False)."""
    sim, mem = fed_start(start, patch)
    regs = list(sim.registers[:25]) + list(sim.registers[26:28])
    out = [('start', _ram(mem), sim.registers[12])]
    if selected:
        _irq(sim, mem)
    mem[0x5B13] = 1                                # the start is in the opening loader, before the title screen
    for i in range(6):
        _goto(sim, mem, STUB_LOAD, 'stub request')
        _fed_to(sim, mem, 0x9056)
        out.append(('mission %d' % (i + 2), _ram(mem), sim.registers[12]))
    if rewind:
        _goto(sim, mem, REWIND, 'rewind')
        _fed_to(sim, mem, REWOUND)
        out.append(('rewind', _ram(mem), sim.registers[12]))
    return out, regs


def tape_handovers(start, patch):
    """The same events on the original start with the real tape (SkoolKit's 128K and its tape tracer, from the tape's
    own blocks): the expectation for fed_handovers. -> [(event, 48K at 9056, SP)]"""
    import contextlib
    import io

    from skoolkit import CSimulator
    from skoolkit.loadtracer import LoadTracer
    from skoolkit.simutils import from_snapshot
    from skoolkit.snapshot import Snapshot
    from skoolkit.tape import parse_tap

    sim = from_snapshot(CSimulator, Snapshot.get(bytes(start), 'z80'))
    regs = sim.registers
    tape = parse_tap(patch.raw).blocks
    for block in tape:
        block.keys = None
    config = dict(first_edge=0, polarity=0, pause=True, in_min_addr=0x8000, accelerators=set(), accelerate_dec_a=0,
                  list_accelerators=0, stop=0x9056, fast_load=True, finish_tape=False, timeout=1_200_000_000,
                  tracefile=None, trace_line=None, prefix='$', byte_fmt='02X', word_fmt='04X')

    def ram():
        return bytes(sim.memory[a] for a in range(0x4000, 0x10000))

    def go(pattern, blocks, mission, stop=0x9056):
        pos = ram().find(bytes.fromhex(pattern), 0x9056 - 0x4000)
        regs[24], regs[25] = 0x4000 + pos, 0
        loader = LoadTracer(sim, blocks, dict(config, stop=stop), None)
        sim.set_tracer(loader, False, False)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            loader.run(0, sim.memory.o7ffd, 0, [0] * 16, 0)
        if regs[24] != stop or (mission and sim.memory[0x5B13] != mission):
            raise ValueError('the real tape did not enter mission %d (PC $%04X)' % (mission, regs[24]))

    out = [('start', ram(), regs[12])]
    sim.memory[0x5B13] = 1                         # as the opening loader sets it after the title screen
    for i in range(6):
        first = 7 + 2 * i
        go(STUB_LOAD, tape[first : first + (3 if i == 5 else 2)], i + 2)
        out.append(('mission %d' % (i + 2), ram(), regs[12]))
    go(REWIND, tape[0:7], 0, REWOUND)
    out.append(('rewind', ram(), regs[12]))
    return out


def delivery_compare(fed, tape, gate):
    """fed and tape: [(event, 48K at 4000, SP)]. The delivery may change only its gate and portal (gate: their
    addresses) and the operands of the tape calls it armed: where the real tape's memory has CALL 0556 or CALL F02A
    the fix off's has CALL 5B54. The 32 bytes below SP are dead stack. -> [(event, differing addresses)]"""
    out = []
    for (name, got, sp), (_, want, sp2) in zip(fed, tape):
        armed = set()
        for i in range(1, len(want) - 1):
            if want[i - 1] == 0xCD and want[i : i + 2] in (bytes.fromhex('5605'), bytes.fromhex('2af0')) and got[i - 1 : i + 2] == bytes.fromhex('cd545b'):
                armed |= {0x4000 + i, 0x4001 + i}
        bad = [0x4000 + i for i in range(len(got)) if got[i] != want[i] and 0x4000 + i not in armed | gate
               and not (min(sp, sp2) - 32 <= 0x4000 + i < max(sp, sp2))]
        out.append((name, bad))
    return out


def fed_trainers(start, patch, selected):
    """The fix off with menu choices (start = original_with_pokes) on the Next model from the tape banks: the first IRQ
    (the selected trainers' bootstrap), the six stub requests and mission 7's rewind; each mission arrives with its
    choices and the original paging. -> 7"""
    sim, mem = fed_start(start, patch)
    if selected:
        _irq(sim, mem)
    mem[0x5B13] = 1
    for i in range(6):
        _goto(sim, mem, STUB_LOAD, 'stub request')
        _fed_to(sim, mem, 0x9056)
        if mem.o7ffd != 0x10 or mem[0x5B13] != i + 2 or mem.mmu[6:] != [0, 1]:
            raise ValueError('fix off failed to enter mission %d' % (i + 2))
        for number, (key, original) in enumerate(zip(dragon.CONFIG[-3:], (0x3D, 0x35, 0x3D)), 1):
            if mem[patch.layouts[i + 1][key]] != (0 if number in selected else original):
                raise ValueError('fix off mission %d lost menu choice %s' % (i + 2, key))
    _goto(sim, mem, REWIND, 'rewind')               # mission 7's rewind, past the title screen into mission 1
    _fed_to(sim, mem, REWOUND)
    sim.registers[24] = 0xEAD7                      # the opening loader's JP 9056 (the title waits for a key)
    mem[0x5B13] = 1
    _fed_to(sim, mem, 0x9056)
    for number, (key, original) in enumerate(zip(dragon.CONFIG[-3:], (0x3D, 0x35, 0x3D)), 1):
        if mem[patch.layouts[0][key]] != (0 if number in selected else original):
            raise ValueError('fix off rewind lost menu choice %s' % key)
    return 7
