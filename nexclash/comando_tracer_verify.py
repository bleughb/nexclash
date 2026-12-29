"""Drive the built Next renderer from the original CPU's recorded draw calls."""
import ctypes as ct
from hashlib import sha256
from io import BytesIO
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from . import common, nxc, rzx

SOURCE_HASH = '5e82b3ff952b731bc838ec64d78c995329d1624faeb989997a242d1b1ffedd76'
PROBES = Path(__file__).resolve().parents[1]/'tools/probes'
METRICS = ('entries', 'returns', 'game pictures', 'panel pictures', 'sprite samples',
           'registers!', 'native screen!', 'mask!', 'ghost!', 'colour!', 'empty slots!',
           'shadow!', 'native screen reads', 'screen read stream!')


def insert(source, marker, replacement):
    if source.count(marker) != 1:
        raise ValueError(f'unrecognised OverSpec source at {marker!r}')
    return source.replace(marker, replacement)


def compile_core(source, name, folder):
    path = folder/(name+'.c')
    path.write_text(source)
    target = path.with_suffix('.so')
    subprocess.run(['cc', '-shared', '-fPIC', '-O2', '-I'+str(folder), str(path), '-o', str(target),
                    '-lm', '-lz'], check=True)
    return ct.CDLL(str(target))


def cores(folder, hide):
    # Compile both machines independently. Debugger peeks do not enter the
    # screen-read stream. Include discarded Z80 bus reads on both cores.
    stock = (folder/'zx.c').read_text()
    stock = insert(stock, 'static inline uint8_t zm_read(uint16_t a) { return slotR[a >> 13][a & 0x1FFF]; }',
                   '''static int original_pc, stop_pc;
static void (*compare_read)(int,int,int);
void ct_reads(void (*f)(int,int,int)){compare_read=f;}
static inline uint8_t zm_read(uint16_t a) {
    uint8_t v=slotR[a>>13][a&8191];
    if(stop_pc && a>=0x4000 && a<0x5b00)compare_read(original_pc,a,v);
    return v;
}
#define ZM_BUS_READ(a) ((void)zm_read(a))''')
    stock = insert(stock, 'return zm_read(a); }   // a byte looked', 'return slotR[a>>13][a&8191]; }   // a byte looked')
    marker='static inline void zm_write(uint16_t a, uint8_t v) {'
    stock = insert(stock, marker, 'static void original_store(uint16_t,uint8_t);\n'+marker+'\n original_store(a,v);')
    replay = insert((folder/'replay.inc').read_text(), '  trdosPaging();', '  original_step();\n  trdosPaging();')
    stock = insert(stock, '#include "replay.inc"', (PROBES/'comando_tracer_oracle.inc').read_text()+'\n'+replay)
    original = compile_core(stock, 'observed_original', folder)
    for fn in ('zx_load', 'zx_replay_start_compat', 'zx_replay_frame'):
        getattr(original,fn).restype=ct.c_char_p

    nx = (folder/'nx.c').read_text()
    marker='static inline uint8_t zm_read(uint16_t a) {'
    nx = insert(nx, marker, '''static int collecting, next_pc, nread, matched, read_error;
static unsigned long long total_reads, bad_reads;
static unsigned read_address[65536];
static uint8_t read_data[65536];
'''+marker)
    marker='uint8_t v = rp[slot][a & 0x1FFF];'
    nx = insert(nx, marker, marker+'''
    if(collecting && next_pc>=0x4000 && a>=0x4000 && a<0x5b00){
        if(nread>=65536)abort();
        read_address[nread]=((unsigned)next_pc<<16)|a;
        read_data[nread++]=v;
    }''')
    marker='static void instructionRuns(int d) {'
    nx = insert(nx,marker,marker+'\n next_pc=z.pc;')
    patch = (PROBES/'comando_tracer_boot.inc').read_text() + (PROBES/'comando_tracer_next.inc').read_text()
    checker = compile_core(nx+'\n#define G_HIDE '+str(hide)+'\n'+patch, 'observed_next', folder)
    original.ct_pair_callback(checker.paired_event)
    original.ct_reads(checker.original_read)
    return original, checker


def extract_core(folder, recording):
    name = 'overspec-comando-core.zip'
    local = recording.with_name(name)
    if not local.exists():
        local = Path(common.reference_dir())/'comando_tracer'/name
    fixture = local.read_bytes()
    if sha256(fixture).hexdigest()!=SOURCE_HASH:
        raise ValueError('unexpected Comando Tracer verifier source fixture')
    with ZipFile(BytesIO(fixture)) as archive:
        archive.extractall(folder)


def check(recording, image, patch, stop=None):
    recording = Path(recording)
    # (Windows cannot delete the compiled core while it is loaded: that is no failed check)
    with TemporaryDirectory(prefix='comando_replay_', ignore_cleanup_errors=True) as tmp:
        folder = Path(tmp)
        extract_core(folder,recording)
        original, checker = cores(folder,patch.symbols['g_hide'])
        if not checker.ct_pair_boot(image,len(image)):
            raise ValueError('Next boot failed before the original game entry')
        banks = nxc.nex_banks(image)
        for addr, old, new in patch.sites:
            bank = (5,2,0)[(addr-0x4000)//16384]
            at = addr%16384
            if banks[bank][at:at+len(new)]!=new:
                raise ValueError(f'NEX differs at ${addr:04x}')
            for i,b in enumerate(new):
                checker.add_edit(addr+i,b)
        segments=rzx.read_segments(str(recording))
        if len(segments)!=1:
            raise ValueError('expected a single recording segment')
        _,run,_=segments[0]
        saved,kind=rzx.extract(str(recording),str(folder/'start.z80'))
        snapshot=Path(saved).read_bytes()
        if original.zx_load(kind.encode(),snapshot,len(snapshot)) or original.zx_replay_start_compat(run.tstates,1):
            raise ValueError('original replay start failed')
        frames=run.frames[:stop] if stop else run.frames
        for index,f in enumerate(frames):
            original.ct_frame(index)
            data=bytes(run.data[f.start:f.end])
            error=original.zx_replay_frame(f.fetch_counter,data,len(data))
            if error:
                raise ValueError(f'recording frame {index}: {error}')
        out=(ct.c_ulonglong*len(METRICS))()
        checker.ct_results(out)
        return dict(zip(METRICS,out),frames=len(frames))
