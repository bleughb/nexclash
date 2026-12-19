"""Differential Heartbroken replay. SkoolKit runs the tape game's instructions.
OverSpec runs the assembled NEX between the same original interrupt boundaries.
"""
from . import sk as _sk
import ctypes
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import struct
import subprocess
from types import SimpleNamespace
from unittest.mock import patch
from zipfile import ZipFile

from skoolkit import rzxplay
from . import heartbroken, rzx

class Picture:
    """Colour each bit at the original masked, glyph, background and scenery stores."""

    def __init__(self):
        self.live = bytearray(49152)
        self.saved = bytearray(32768)
        self.glyph = []
        self.figure = False
        self.entries = set(heartbroken.PRINT_CALLS)
        self.exits = {pc+3 for pc in self.entries}
        self.sites = self.entries | self.exits | {0xe76a, 0xba8, 0xbbc, 0xc08, 0xe780,
                                                  0xe78d, 0xe6e6, 0xde5a, 0x9639}

    def step(self, pc, sim):
        m, r = sim.memory, sim.registers
        hl, de = r[6]*256 + r[7], r[4]*256 + r[5]
        if pc in self.entries:
            self.figure = True
        elif pc in self.exits:
            self.figure = False
        elif pc == 0xe76a:
            pos = hl - 0x4000
            src = r[8]*256 + r[9]
            mask, image = m[src + m[0xe75e]], m[src]
            x = (pos & 31)*8 - m[0xe72e]
            y = ((pos >> 5 & 0xc0) | (pos >> 8 & 7) | (pos >> 2 & 0x38)) - (175-m[0xe72f])
            for i in range(8):
                bit = 128 >> i
                if mask & bit:
                    colour = 15 if 0 <= x+i < 16 and 0 <= y < 16 else 7
                    self.live[pos*8+i] = colour if image & bit else 8
                else:
                    self.live[pos*8+i] = self.saved[(hl+de-0x9500)*8+i]
        elif pc == 0xba8:
            self.glyph.clear()
        elif pc == 0xbbc:
            pos = (de-0x4000)*8
            for i in range(8):
                bit = 128 >> i
                if self.figure and m[hl] & bit:
                    self.glyph.append(pos+i)
                elif not r[2] & bit or (m[hl] ^ r[3]) & bit:
                    self.live[pos+i] = 0
        elif pc == 0xc08 and self.figure:
            for pos in self.glyph:
                self.live[pos] = ((r[0] & 7) | (r[0] & 64) >> 3) or 8
            self.glyph.clear()
        elif pc == 0xe780:
            self.saved[:] = self.live[:32768]
        elif pc == 0xe78d:
            self.live[:32768] = self.saved
        elif pc in (0xe6e6, 0xde5a, 0x9639) and 0x4000 <= hl < 0x5800:
            offset = (hl-0x4000)*8
            self.live[offset:offset+8] = bytes(8)


def compile_core(directory, symbols, archive):
    # This source is compiled and loaded into the verifier process. Only use
    # the exact reference implementation against which this probe was written.
    data = archive.read_bytes()
    if sha256(data).hexdigest() != '9fea9f00a60ab91dc3db287ad608f88010dc53cf34d9a4b60ce6c9e6664cc3de':
        raise ValueError('unexpected OverSpec verification source')
    source = directory / 'classic'
    with ZipFile(BytesIO(data)) as bundle:
        bundle.extractall(source)
    code = (source/'nx.c').read_text()
    site = 'uint8_t v = portRead(p); portLate(p);'
    if code.count(site) != 1:
        raise ValueError('unsupported OverSpec input interface')
    (directory/'hb_next_core.c').write_text(code.replace(site, 'uint8_t v = recorded_input(p,portRead(p)); portLate(p);'))
    probes = Path(__file__).resolve().parents[1]/'tools/probes'
    names = ['irq_present', 'dirty_irq', 'locked', 'refresh', 'present_commit', 'present_done']
    defines = ['-DHB_'+key.upper()+'='+str(symbols[key]) for key in names]
    defines.append('-DHB_ORDINARY_DONE='+str(symbols['present_commit.ordinary_done']))
    output = directory/'heartbroken_replay.so'
    subprocess.run(['cc', '-O2', '-fPIC', '-shared', *defines, '-I'+str(directory), '-I'+str(source),
                    str(probes/'heartbroken_replay.c'), '-o', str(output), '-lz', '-lm'], check=True)
    return ctypes.CDLL(str(output))


def aliases(p):
    rom = bytes.fromhex(heartbroken.load_profile(timing=True)['hooks']['rom'])
    origin = 0x386e
    key = origin + rom.index(bytes.fromhex('e52a785c2322785c7cb52003fd3440d5cdbf02d1e1'), p.symbols['irq']-origin)
    pairs = [(0x39,0), (0x3a,1), (0x3d,4), (0x3e,5), (0x41,8), (0x42,9), (0x43,10),
             (0x45,12), (0x49,15), (0x4a,16), (0x4d,19), (0x4f,20)]
    moved = {pc:key+n for pc,n in pairs}
    glyph = origin + rom.index(bytes.fromhex('e1c10dc3d10b'), p.symbols['char_end']-origin)
    moved.update({0xbce:glyph, 0xbcf:glyph+1, 0xbd0:glyph+2,
                  0xbaa:origin+rom.index(bytes.fromhex('3e08a7c3ab0b'))+2})
    return moved


class Replay:
    def __init__(self, core, nex, native_screen, moved):
        self.core = core
        data = nex.read_bytes()
        if not core.hb_boot(data, len(data)):
            raise ValueError('OverSpec could not boot the NEX to the original interrupt')
        self.picture = Picture()
        self.prior = native_screen
        self.ink = bytes(32768)
        self.moved = moved

    def counts(self):
        out = (ctypes.c_uint*3)()
        self.core.hb_counts(out)
        return tuple(out)

    def run(self, path, stop):
        visits = {}
        inputs = bytearray()
        frames = last = 0
        original_read = rzxplay.RZXTracer.read_port
        advance = rzxplay.RZXTracer.next_frame
        def trace(sink, context, counter, pc):
            nonlocal last
            last = pc
            visits[pc] = visits.get(pc, 0) + 1
            if pc in self.picture.sites:
                self.picture.step(pc, context.simulator)
        def read(tracer, regs, port):
            value = original_read(tracer, regs, port)
            inputs.extend(struct.pack('<HB', port, value))
            return value
        def frame(tracer):
            nonlocal frames
            if tracer.frame_index >= 0 and visits:
                sim = tracer.simulator
                after = bytes(sim.memory[0x4000:0x5b00])
                result = self.core.hb_frame(last, self.moved.get(last,last), visits[last], bytes(inputs),
                                            len(inputs), self.prior, self.ink, after, *(sim.registers[i] for i in heartbroken.CMP))
                if result:
                    raise ValueError(f'{path.name} frame {frames}, boundary ${last:04x}, replay error {result}')
                self.prior = after
                self.ink = bytes(self.picture.live[:32768])
                frames += 1
                visits.clear()
                inputs.clear()
            return advance(tracer)
        ctx = rzxplay.RZXContext(None)
        ctx.tracefile = True
        blocks = rzx.parse_rzx(str(path))
        ctx.total_frames = rzx.frame_count(str(path))
        options = SimpleNamespace(cmio=False, python=False, quiet=True, stop=stop or 0, force=False)
        with _sk.replay_hook(trace), patch.object(rzxplay.RZXTracer, 'read_port', read), \
             patch.object(rzxplay.RZXTracer, 'next_frame', frame):
            for block in blocks:
                rzxplay.process_block(block.obj, options, 0, ctx)
                if ctx.stop:
                    break
        if frames != min(stop or ctx.total_frames,ctx.total_frames):
            raise ValueError(f'{path.name} incomplete replay, {frames} frames')
        self.last_ram = bytes(ctx.simulator.memory[0x4000:])
        return frames
