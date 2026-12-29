"""Run the ending on uninterrupted game RAM. Its graphics include the history of the native stack."""
import ctypes as ct
from pathlib import Path
import subprocess
import tempfile
import numpy as np
from skoolkit import CSimulator
from skoolkit.simutils import from_snapshot
from . import rzx
from .build import rom48
from .nxc import nex_banks
from .trantor import OwnershipPatch


def replace(source, marker, replacement):
    if source.count(marker) != 1:
        raise ValueError(f'unsupported OverSpec source at {marker!r}')
    return source.replace(marker,replacement)


def library(text, stem, folder, includes):
    path = folder/(stem+'.c')
    path.write_text(text)
    out = path.with_suffix('.so')
    subprocess.run(['cc','-O2','-shared','-fPIC','-I'+str(includes),str(path),'-o',str(out),'-lm','-lz'],check=True)
    return ct.CDLL(str(out))


def classic_trace(source, recording, folder):
    zx = (source/'zx.c').read_text()
    replay = (source/'replay.inc').read_text()
    zx = replace(zx,'static uint8_t zm_in(uint16_t p) {','''
static FILE *inputs,*irqs,*rng,*pixels;
static unsigned current,visits_tr[65536];
static uint8_t zm_in(uint16_t p) {''')
    marker = '  if (rec.on) recordInput(value);'
    zx = replace(zx,marker,marker+'''
  if (replay.active) { unsigned e[]={current,p,value}; fwrite(e,sizeof(e),1,inputs); }''')
    replay = replace(replay,'  trdosPaging();','''
  current=z.pc;
  if (!z.halted) {
    ++visits_tr[z.pc];
    if (zm_peek(z.pc)==0xed && zm_peek((uint16_t)(z.pc+1))==0x5f) {
        unsigned e[]={z.pc,(z.r&127)|(z.r7&128)}; fwrite(e,sizeof(e),1,rng);
    }
    if (z.pc==0xe485 && zm_peek(0xe482)==0xcd) {
        unsigned de=(z.d<<8)+z.e;
        for (unsigned i=0;i<21;i++) fputc(zm_peek((uint16_t)(de-21+i)),pixels);
    }
  }
  trdosPaging();''')
    marker = '  if (!timexInterruptOff()) z80_int();'
    replay = replace(replay,marker,'''  if(z.iff1) {
      unsigned e[]={z.pc,visits_tr[z.pc],!!z.halted}; fwrite(e,sizeof(e),1,irqs);
  }
'''+marker)
    zx = replace(zx,'#include "replay.inc"',replay) + '''
void tr_start(const unsigned char *rom,const char *p,const char *i,const char *r,const char *b) {
  slotR[0]=(unsigned char*)rom; slotR[1]=(unsigned char*)rom+8192;
  inputs=fopen(p,"wb");irqs=fopen(i,"wb");rng=fopen(r,"wb");pixels=fopen(b,"wb");
}
void tr_end(void) { fclose(inputs);fclose(irqs);fclose(rng);fclose(pixels); }
'''
    lib = library(zx,'classic',folder,source)
    for fn in ('zx_load','zx_replay_start_compat','zx_replay_frame'):
        getattr(lib,fn).restype = ct.c_char_p
    snapfile, ext = rzx.extract(str(recording),str(folder/'start.z80'))
    data = Path(snapfile).read_bytes()
    sim_snapshot,run,_ = rzx.read_segments(str(recording))[0]
    if lib.zx_load(ext.encode(),data,len(data)) or lib.zx_replay_start_compat(run.tstates,1):
        raise ValueError('cannot start the original Trantor replay')
    rom = rom48()
    paths = [folder/x for x in ('ports','interrupts','refreshes','pixels')]
    lib.tr_start(rom,*(bytes(p) for p in paths))
    for i,frame in enumerate(run.frames):
        data = bytes(run.data[frame.start:frame.end])
        error = lib.zx_replay_frame(frame.fetch_counter,data,len(data))
        if error:
            raise ValueError(f'original replay frame {i}: {error}')
    lib.tr_end()
    return (from_snapshot(CSimulator,sim_snapshot), *(np.fromfile(p,dtype='uint32') for p in paths[:3]),
            paths[3].read_bytes(),len(run.frames))


def ending(sprites, recording, source, probes):
    # (Windows cannot delete the compiled core while it is loaded: that is no failed check)
    with tempfile.TemporaryDirectory(prefix='trantor_ending_', ignore_cleanup_errors=True) as work:
        folder = Path(work)
        state,ports,irqs,rng,pixels,frames = classic_trace(source,recording,folder)
        nx = (source/'nx.c').read_text()
        marker = 'static int lineServiced(long long end28)'
        nx = replace(nx,marker,(probes/'trantor_stream.inc').read_text()+'\n'+marker)
        nx = replace(nx,'  nxInterrupt();','  recorded_interrupt();')
        nx = replace(nx,'  if (dev.tracing) devStep();','  recorded_step();\n  if (dev.tracing) devStep();')
        nx = replace(nx,'uint8_t v = portRead(p); portLate(p);','uint8_t v = recorded_port(p,portRead(p)); portLate(p);')
        nx = replace(nx,'static uint8_t zm_in(uint16_t p) {','static unsigned char recorded_port(unsigned,unsigned char);\nstatic uint8_t zm_in(uint16_t p) {')
        (folder/'instrumented.c').write_text(nx)
        bridge = (probes/'trantor_verify.c').read_text().replace('"nx.c"','"instrumented.c"')
        lib = library(bridge,'next',folder,source)
        image = Path(sprites).read_bytes()
        lib.nx_load.restype = ct.c_char_p
        if lib.nx_load(image,len(image)) or not lib.tr_run(0x700d,900000):
            raise ValueError('NEX boot failed in the continuous ending check')
        lib.tr_stock(rom48())
        lib.tr_set_game(bytes(state.memory),(ct.c_uint*32)(*state.registers))
        patch = OwnershipPatch(True,1)
        edits = []
        banks = nex_banks(image)
        for pc,old,new in patch.sites:
            actual = banks[0 if pc>=0xc000 else 5][pc%16384:pc%16384+len(old)]
            if actual != new: raise ValueError(f'NEX site {pc:04x} differs')
            edits.extend((pc+i,a,b) for i,(a,b) in enumerate(zip(old,actual)))
        edits = np.array(edits,dtype='uint32')
        alias = np.zeros(65536,dtype='uint32')
        # Original opcodes displaced into the gates still count as visits.
        for label,seq,sites in [('dot_gate','ae77c9',[0xde1b,0xde1c]),
                                ('shield_gate','b67723c9',[0,0xeb12,0xeb13]),
                                ('wipe_gate','7ea277c9',[0,0xd5f6,0xd5f7]),
                                ('player_save','2a80fb110174',[0xd300])]:
            addr=patch.symbols[label]
            addr+=patch.page[addr-0x2000:addr-0x2000+48].index(bytes.fromhex(seq))
            alias[addr:addr+len(sites)]=sites
        ptr = lambda ar: ar.ctypes.data_as(ct.POINTER(ct.c_uint))
        if not len(irqs) or not pixels or len(pixels)%21:
            raise ValueError('archive did not exercise the ending')
        lib.tr_follow(ptr(irqs),len(irqs)//3,ptr(ports),len(ports)//3,ptr(rng),len(rng)//2,
                      ptr(edits),len(edits),ptr(alias),pixels,len(pixels)//21)
        counts = (ct.c_uint*6)()
        for _ in range(frames*2):
            lib.nx_frame()
            result = lib.tr_result(counts)
            if result: break
        if result != 1:
            raise ValueError(f'continuous replay lost sync ({result}, IRQs {counts[0]}, inputs {counts[1]}, strips {counts[2]})')
        return dict(interrupts=counts[0],inputs=counts[1],strips=counts[2],wrong_bytes=counts[3],
                    first_wrong_strip=counts[4],offset=counts[5])
