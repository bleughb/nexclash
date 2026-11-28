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
