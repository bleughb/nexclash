"""Compare the assembled retail display hook with actual native draw operands.

SkoolKit supplies the original instruction stream, machine state and mask/ink/XOR
writes. OverSpec runs the packed installer and the two isolated display routines.
The Next sprite cache persists between copies so a missing retirement is visible.
"""

from . import sk as _sk
import gzip
import hashlib
import struct
import subprocess
import zlib
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
from zipfile import ZipFile

from skoolkit import rzxplay

from . import pixel_ownership as owners, rzx

COPIES = (0xca0a, 0xceff, 0xc99e)
BEGINS = (0xc9f1, 0xcef8, 0xc99b)
WIDE = (0xf357, 0xf426)
START_XOR = (0xf034, 0xeec5)
STORES = {}
for start, regs, preserve in (
        (0xf3d6,(2,3,4,5),True), (0xf408,(5,4,3,2),False),
        (0xf4c0,(5,4,3,2),True), (0xf4fe,(2,3,4,5),False),
        (0xdc09,(5,4),True), (0xdc24,(4,5),False)):
    for i,reg in enumerate(regs):
        STORES[start + 4*i] = (reg,preserve)
WATCH = {*COPIES,*BEGINS,*WIDE,*START_XOR,*STORES,0xdbad,0xf047,0xeec7,0xeecc}


def pair(registers, index):
    return registers[index]*256 + registers[index+1]


def pixel_address(x, y):
    return 36*y + 4 + x


class Recording:
    def __init__(self, states, pictures, fields):
        self.fields = fields
        self.visits = {}
        self.inputs = bytearray()
        self.last = 0
        self.states = states
        self.pictures = pictures
        self.events = []
        self.active = False
        self.owner = self.paper = None
        self.count = self.peak = self.pixels = self.removals = 0
        self.previous = {}

    def step(self, sink, ctx, counter, pc):
        self.last = pc
        self.visits[pc] = self.visits.get(pc, 0) + 1
        if pc not in WATCH:
            return
        mem, reg = ctx.simulator.memory, ctx.simulator.registers
        if pc in BEGINS:
            self.events.clear()
            self.active = True
        elif not self.active:
            return
        elif pc in COPIES:
            self.copy(ctx.frame_count, pc, mem, reg)
            self.active = False
        elif pc in WIDE or pc == 0xdbad:
            self.owner = pair(reg,8)
            self.paper = 7 if pc in WIDE and mem[0xf398] == 16 else 13
        elif pc in STORES:
            r,keep = STORES[pc]
            mask = reg[r] ^ (255 if keep else 0)
            if mask:
                self.events.append((pair(reg,6)-0xb600,mask,0 if keep else mask,self.owner,self.paper))
        elif pc == 0xf047:
            self.events.append((pair(reg,6)-0xb600,mem[pair(reg,4)],0,0,0))
        elif pc in (0xeec7,0xeecc):
            self.events.append((pair(reg,4)-0xb600,mem[pair(reg,6)],0,0,0))

    def field(self, tracer):
        if tracer.frame_index < 0 or not self.visits:
            return
        sim = tracer.simulator
        banks = sim.memory.memory
        screen = zlib.crc32(bytes(banks[1][:6912]))
        back = zlib.crc32(bytes(banks[3][:0x780]), zlib.crc32(bytes(banks[2][0x3600:])))
        self.fields.write(struct.pack('<HHHII', self.last, self.visits[self.last],
                                      len(self.inputs), screen, back))
        self.fields.write(self.inputs)
        self.fields.write(struct.pack('<30I', *sim.registers[:30]))
        self.visits.clear()
        self.inputs.clear()

    def copy(self, frame, site, mem, reg):
        plane = owners.OwnerPlane(4032)
        parity = {}
        def intersect():
            for addr,bits in parity.items():
                plane.plot(addr,bits,0,0,0,0)
                lit = mem[0xb600+addr] & bits
                plane.plot(addr,lit,lit,0x10000,1,0)
            parity.clear()
        for addr,mask,image,owner,paper in self.events:
            if not (0 <= addr < 4032 and addr % 36 >= 4):
                continue
            if owner:
                if parity:
                    intersect()
                plane.plot(addr,mask,image,owner,1,paper)
            else:
                parity[addr] = parity.get(addr,0) ^ mask
        intersect()
        tiles = owners.sprite_tiles(plane,32,112,pixel_address,0,group_owners=True)
        _,gone = owners.sprite_changes(self.previous,tiles)
        self.previous = tiles
        self.removals += len(gone)
        self.peak = max(self.peak,len(tiles))
        self.count += 1
        self.pictures.write(struct.pack('<IHB',frame,site,len(tiles)))
        for tile,data in tiles.items():
            self.pixels += 256-data.count(0)
            self.pictures.write(bytes((tile.x,tile.y))+data)
        self.states.write(struct.pack('<IHH30I',frame,site,mem.o7ffd,*reg[:30]))
        for bank in mem.memory[1:4]:
            self.states.write(bank)


def compile_probe(directory, archive, name, definitions=()):
    if hashlib.sha256(archive.read_bytes()).hexdigest() != '9fea9f00a60ab91dc3db287ad608f88010dc53cf34d9a4b60ce6c9e6664cc3de':
        raise ValueError('unexpected OverSpec verification core')
    sources = directory/'classic'
    if not sources.exists():
        with ZipFile(archive) as bundle:
            bundle.extractall(sources)
    if name == 'bravestarr_stream':
        code = (sources/'nx.c').read_text()
        for before, after in (
                ('static void zm_out(uint16_t p, uint8_t v) {',
                 'static void zm_out(uint16_t p, uint8_t v) { observed_out(p,v);'),
                ('uint8_t v = portRead(p); portLate(p);',
                 'uint8_t v = recorded_input(p,portRead(p)); portLate(p);'),
                ('int slot = a >> 13; uint8_t v = rp[slot][a & 0x1FFF];',
                 'int slot = a >> 13; uint8_t v = observed_read(a,rp[slot][a & 0x1FFF]);')):
            if code.count(before) != 1:
                raise ValueError('unexpected Next core bus interface')
            code = code.replace(before, after)
        (sources/'bs_next_core.c').write_text(code)
    probe = Path(__file__).resolve().parents[1]/'tools/probes'/(name+'.c')
    exe = directory/name
    subprocess.run(['cc','-O2','-I'+str(sources),*definitions,str(probe),'-o',str(exe),'-lz','-lm'],check=True)
    return exe


def run(target, recording, stop=None):
    from . import bravestarr
    symbols = bravestarr.load_profile()['hooks']['syms']
    gate_length = int(symbols['full_gate_end'],16)-int(symbols['full_gate_source'],16)
    with TemporaryDirectory() as temporary:
        directory = Path(temporary)
        nex = directory/'retail.nex'
        nex.write_bytes(bravestarr.build(target))
        probe = compile_probe(directory,target.with_name('overspec-classic.zip'),'bravestarr_pictures',
                              [f'-DGATE_SIZE={gate_length}'])
        expected,states = directory/'pictures.gz',directory/'states.gz'
        fields = directory/'fields.gz'
        archive_start = directory/'archive-start.bin'
        from skoolkit import CSimulator
        from skoolkit.simutils import from_snapshot
        sim = from_snapshot(CSimulator, rzx.read_segments(str(recording))[0][0])
        archive_start.write_bytes(struct.pack('<30I', *sim.registers[:30]) +
                                  b''.join(bytes(bank) for bank in sim.memory.banks))
        with (gzip.open(expected,'wb',compresslevel=1) as pictures, gzip.open(states,'wb',compresslevel=1) as inputs,
              gzip.open(fields,'wb',compresslevel=1) as boundaries):
            model = Recording(inputs,pictures,boundaries)
            ctx = rzxplay.RZXContext(None)
            ctx.tracefile = True
            ctx.total_frames = rzx.frame_count(str(recording))
            opts = SimpleNamespace(cmio=False,python=False,quiet=True,stop=stop or 0,force=False)
            original_read = rzxplay.RZXTracer.read_port
            advance = rzxplay.RZXTracer.next_frame
            def read(tracer, regs, port):
                value = original_read(tracer, regs, port)
                model.inputs.extend(struct.pack('<HB', port, value))
                return value
            def frame(tracer):
                model.field(tracer)
                return advance(tracer)
            with (_sk.replay_hook(model.step), patch.object(rzxplay.RZXTracer,'read_port',read),
                  patch.object(rzxplay.RZXTracer,'next_frame',frame)):
                for block in rzx.parse_rzx(str(recording)):
                    rzxplay.process_block(block.obj,opts,0,ctx)
                    if ctx.stop:
                        break
        if ctx.frame_count != min(stop or ctx.total_frames,ctx.total_frames) or not model.count or not model.pixels:
            raise ValueError('incomplete BraveStarr recording or no display samples')
        result = subprocess.run([probe,nex,states,expected,str(model.count)],text=True,check=True,stdout=subprocess.PIPE)
        runner = compile_probe(directory,target.with_name('overspec-classic.zip'),'bravestarr_stream',
                               [f'-DGATE_SIZE={gate_length}'])
        plain = directory/'plain.nex'
        plain.write_bytes(bravestarr.build(target, False))
        for fixed, image in enumerate((plain, nex)):
            stream = subprocess.run([runner, image, archive_start, fields, str(ctx.frame_count), str(fixed),
                                     directory/'reads.gz'], text=True, check=True, stdout=subprocess.PIPE)
        return (f'{stream.stdout.strip()} All ordered read addresses and values matched. '
                f'{ctx.frame_count} frames, {model.pixels} owned pixels, {model.peak} peak slots, '
                f'{model.removals} retirements. {result.stdout.strip()}')
