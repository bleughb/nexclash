"""Uninterrupted target-model execution with the recording's inputs and interrupts."""
import ctypes as ct
from pathlib import Path
from tempfile import TemporaryDirectory

from . import nextboot, rzx
from .build import rom48
from .comando_tracer_verify import PROBES, compile_core, extract_core, insert


def machines(folder, gates_end):
    nx='#define CT_GATES_END %d\n' % gates_end + (folder/'nx.c').read_text()
    marker='static void instructionRuns(int d) {'
    nx=insert(nx,marker,'static void before_step(void);\n'+marker+' before_step();')
    marker='static inline uint8_t zm_read(uint16_t a) {'
    nx=insert(nx,marker,'static void stream_read(uint16_t,uint8_t);\n'+marker)
    marker='uint8_t v = rp[slot][a & 0x1FFF];'
    nx=insert(nx,marker,marker+' stream_read(a,v);')
    marker='static uint8_t zm_in(uint16_t p) {'
    nx=insert(nx,marker,'static uint8_t input_stream(uint16_t,uint8_t);\n'+marker)
    nx=insert(nx,'uint8_t v = portRead(p); portLate(p);','uint8_t v=input_stream(p,portRead(p)); portLate(p);')
    shared=(PROBES/'comando_tracer_boot.inc').read_text()
    candidate=compile_core(nx+'\n#include <zlib.h>\n'+shared+(PROBES/'comando_tracer_stream.inc').read_text(),
                           'continuous_next',folder)

    zx=(folder/'zx.c').read_text()
    marker='static inline uint8_t zm_read(uint16_t a) { return slotR[a >> 13][a & 0x1FFF]; }'
    zx=insert(zx,marker,'''static int exec_pc,frame,stopped;
static unsigned visits_ct[65536]; static void (*reader)(int,int,int);
static inline uint8_t zm_read(uint16_t a){
    uint8_t v=slotR[a>>13][a&8191];if(reader && a<0x5b00)reader(exec_pc,a,v);return v;
}
#define ZM_BUS_READ(a) ((void)zm_read(a))''')
    zx=insert(zx,'return zm_read(a); }   // a byte looked','return slotR[a>>13][a&8191]; }   // a byte looked')
    marker='static inline void zm_write(uint16_t a, uint8_t v) {'
    zx=insert(zx,marker,'static void window_store(uint16_t);\n'+marker+'\n window_store(a);')
    marker='static uint8_t zm_in(uint16_t p) {'
    zx=insert(zx,marker,'static void (*feed)(unsigned,unsigned,unsigned);\n'+marker)
    marker='  if (rec.on) recordInput(value);'
    zx=insert(zx,marker,marker+'\n if(replay.active)feed(exec_pc,p,value);')
    replay=(folder/'replay.inc').read_text()
    replay=insert(replay,'  trdosPaging();','''  exec_pc=z.pc;
  if(!z.halted){
    visits_ct[z.pc]++;
    if(z.pc==0xac49)picture(crc32(0,slotR[2],6912));
    if(z.pc==0xac24)in_draw=1;
    if(z.pc==0xac49)in_draw=foreign=0;
  }
  trdosPaging();''')
    marker='  if (!timexInterruptOff()) z80_int();'
    replay=insert(replay,marker,'''  if(z.iff1 && !timexInterruptOff() && !stopped){
      shown(slotR[2],foreign);
      stopped=follow(z.pc,visits_ct[z.pc],!!z.halted,1,frame);
  }
'''+marker)
    bridge=(PROBES/'comando_tracer_stream_original.inc').read_text()
    prefix=('#include <zlib.h>\nstatic int (*follow)(unsigned,unsigned,int,int,int); static void (*picture)(unsigned);\n'
            'static void (*shown)(const uint8_t*,int); static int in_draw,foreign;\n')
    original=compile_core(insert(zx,'#include "replay.inc"',prefix+replay)+bridge,'continuous_original',folder)
    for fn in ('zx_load','zx_replay_start_compat','zx_replay_frame'):
        getattr(original,fn).restype=ct.c_char_p
    return original,candidate


def run(recording, nex, patch, stop=None):
    """Original RZX scheduling on the retail ROM. Game RAM is seeded once."""
    recording, nex = Path(recording), Path(nex)
    # (Windows cannot delete the compiled core while it is loaded: that is no failed check)
    with TemporaryDirectory(prefix='comando_stream_', ignore_cleanup_errors=True) as tmp:
        folder=Path(tmp)
        extract_core(folder,recording)
        original,candidate=machines(folder,max(addr+len(new) for addr,_,new in patch.sites if addr>=0xe500))
        data=nex.read_bytes()
        if not candidate.ct_pair_boot(data,len(data)):
            raise ValueError('uninterrupted replay could not boot the built NEX')
        _,address,length=nextboot.tail_of(str(nex))
        candidate.ct_tail(address,length)
        for addr,_,new in patch.sites:
            for i,value in enumerate(new):
                candidate.add_edit(addr+i,value)
        saved,ext=rzx.extract(str(recording),str(folder/'start.z80'))
        data=Path(saved).read_bytes()
        segments=rzx.read_segments(str(recording))
        if len(segments)!=1:
            raise ValueError('expected a single Comando Tracer recording segment')
        _,trace,_=segments[0]
        if original.zx_load(ext.encode(),data,len(data)) or original.zx_replay_start_compat(trace.tstates,1):
            raise ValueError('could not start the original recording')
        rom=rom48()
        original.ct_connect(rom,candidate.joint_start,candidate.queue_port,candidate.follow_boundary,
                            candidate.queue_pic,candidate.queue_read,candidate.ct_shown)
        frames=trace.frames[:stop] if stop else trace.frames
        for index,frame in enumerate(frames):
            original.ct_frame(index)
            data=bytes(trace.data[frame.start:frame.end])
            error=original.zx_replay_frame(frame.fetch_counter,data,len(data))
            if error or original.ct_status(index+1==len(frames)):
                raise ValueError(f'uninterrupted replay diverged at frame {index+1}: {error or "see CPU trace"}')
        out=(ct.c_ulonglong*10)()
        candidate.ct_stream_results(out)
        # Shown: IRQs at which the Next's picture (Copper shadow lines, sprites) was compared with the
        # original's screen because the original drew over the playfield outside its gameplay draw.
        return dict(zip(('frames','IRQs','inputs','game pictures','screen reads','ROM reads','errors',
                         'shown checks','shown wrong','shown wrong pixels'),out))
