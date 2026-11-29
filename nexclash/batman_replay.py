"""Verify a painted NEX against the original port reads, positions and reference pictures."""
from pathlib import Path
import shutil
import struct
import subprocess
from unittest.mock import patch

from skoolkit import rzxplay
from . import rzx


def verify(nex, recording, work, stop=None):
    probe = shutil.which('batman-replay')
    if not probe:
        raise ValueError('Build tools/probes/batman_replay.c and put batman-replay on PATH (games/batman.md)')
    movie = Path(recording)
    events = work / 'batman.events'
    pictures = reads = 0
    read_port = rzxplay.RZXTracer.read_port
    with movie.with_suffix('.pictures').open('rb') as reference, events.open('wb') as stream:
        def sample(tracer, registers, port):
            nonlocal reads
            value = read_port(tracer, registers, port)
            stream.write(struct.pack('<HHB', registers[24], port, value))
            reads += 1
            return value

        def update(pc, sim):
            nonlocal pictures
            digest = reference.read(32)
            if len(digest) != 32:
                raise ValueError(f'{movie.name}: missing reference picture {pictures + 1}')
            stream.write(struct.pack('<H', pc) + bytes(sim.memory[0x658b:0x658d]) +
                         bytes(sim.memory[0x8f1d:0x8f20]) + digest)
            pictures += 1

        with patch.object(rzxplay.RZXTracer, 'read_port', sample):
            frames, error = rzx.trace(str(movie), {0x65be}, update, stop=stop)
        if error or not reads or (not stop and (not pictures or reference.read(1))):
            raise ValueError(f'{movie.name}: incomplete original playback or picture reference: {frames}, {error}')

    subprocess.run([probe, nex, events, str(1000 + 2 * frames)], check=True)
    return frames, reads, pictures
