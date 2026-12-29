"""Shared runner for the analysis commands (inspect / scan / isr / cost): play an RZX, or free-run
a snapshot with a key schedule, with hooks on every instruction, memory access and interrupt.

Game-independent on purpose: everything about a particular game comes in as arguments
(addresses, ranges, keys). Improve it freely, but keep the hook signatures (docs/BRIEFING.md
C4) and run `python selftest.py --tools` after a change.

Hooks object (any attribute may be missing):
    on_sim(sim)                      once, after the simulator exists (48K list or 128K Memory)
    before(pc)                       before every instruction
    after(pc, dt)                    after every instruction, dt = its T-states
    on_read(addr, pc, mem)           every memory read (pc = current instruction; addr == pc is
    on_write(addr, value, pc, mem)       the opcode fetch); mem: the memory object (128K: .o7ffd)
    on_interrupt(sim, prev_pc)       just before an interrupt is accepted
    on_frame(n)                      at the end of frame n (1-based)
    on_out(pc, port, value, mem)     every OUT (pc = the OUT instruction; before the port takes it)
    on_desync(f, message)            the replay lost sync in frame f, 1-based (SkoolKit's "Port readings exhausted"
                                     / "port reading(s) left"): frames 1..f-1 ran in sync; without it a WARNING
Memory hooks slow the run down ~2x; only installed when on_read / on_write exist.
"""
import os
import sys
import tempfile
import time

PROGRESS_SECONDS = 60          # a replay longer than this prints a progress line to stderr each minute
FRAME_T = {'48K': 69888, '128K': 70908}

# keyboard half-rows: port high byte -> keys for bits 0..4
ROWS = {0xFE: ['CAPS', 'Z', 'X', 'C', 'V'], 0xFD: ['A', 'S', 'D', 'F', 'G'],
        0xFB: ['Q', 'W', 'E', 'R', 'T'], 0xF7: ['1', '2', '3', '4', '5'],
        0xEF: ['0', '9', '8', '7', '6'], 0xDF: ['P', 'O', 'I', 'U', 'Y'],
        0xBF: ['ENTER', 'L', 'K', 'J', 'H'], 0x7F: ['SPACE', 'SYM', 'M', 'N', 'B']}
KEYNAMES = {k for ks in ROWS.values() for k in ks} | {'K:UP', 'K:DOWN', 'K:LEFT', 'K:RIGHT', 'K:FIRE'}
KEMPSTON = {'K:RIGHT': 1, 'K:LEFT': 2, 'K:DOWN': 4, 'K:UP': 8, 'K:FIRE': 16}


def parse_keys(spec):
    """'5-14:SPACE; 30-:N' -> [(first, last or None, {keys})]. Frames are 0-based, inclusive."""
    out = []
    for part in (spec or '').replace(',', ';').split(';'):
        part = part.strip()
        if not part:
            continue
        rng, keys = part.split(':', 1)
        a, _, b = rng.partition('-')
        ks = {k.strip().upper() for k in keys.split('+') if k.strip()}
        bad = ks - KEYNAMES
        if bad:
            raise ValueError('unknown key(s) %s (keys: %s)' % (sorted(bad), ' '.join(sorted(KEYNAMES))))
        out.append((int(a), (int(b) if b else None) if _ else int(a), ks))
    return out


def held_at(schedule, frame):
    ks = set()
    for a, b, k in schedule:
        if frame >= a and (b is None or frame <= b):
            ks |= k
    return ks


def _watch(memory, hooks, regs_ref, ack=None):
    """Wrap memory so reads/writes call the hooks. 128K Memory: swap in a subclass (rzxplay
    checks isinstance(memory, Memory)); 48K list: a list-like wrapper. ack[0] = an address whose FIRST read is not the
    game's (SkoolKit's accept_interrupt reads memory[prev_pc], and its callers pass prev_pc 0); later reads count."""
    ack = ack if ack is not None else [None]
    rd = getattr(hooks, 'on_read', None)
    wr = getattr(hooks, 'on_write', None)
    if not rd and not wr:
        return memory
    # hooks.read_filter = (limit, addresses): on_read is wanted only for addresses below limit or in the set. Most
    # reads are RAM a ROM check never looks at, and the call costs more than the read (rom_paths: 23 M per 1,500 frames).
    limit, wanted = getattr(hooks, 'read_filter', None) or (0x10000, ())
    # hooks.write_filter = addresses: on_write is wanted only for these (rom_paths: the watched tail bytes).
    wf = getattr(hooks, 'write_filter', None)
    wall = wf is None
    from skoolkit.pagingtracer import Memory, SliceableMemory
    if isinstance(memory, Memory):
        base = type(memory)
        MG, MS = base.__getitem__, base.__setitem__
        # SkoolKit's own Memory: its int lookup inline (the same expression), not a second Python call per access
        flat = MG in (Memory.__getitem__, SliceableMemory.__getitem__) and MS is Memory.__setitem__
        sliced = issubclass(base, SliceableMemory)     # SkoolKit's sliceable kind keeps its own slice path

        class W(base):
            def __getitem__(s, a):
                if type(a) is int:
                    if rd and (a < limit or a in wanted) and regs_ref:
                        if a == ack[0]:
                            ack[0] = None       # SkoolKit's EI test, once; an IM 2 vector read there still counts
                        else:
                            rd(a, regs_ref[0][24], s)
                    if flat:
                        return s.memory[a // 0x4000][a % 0x4000]
                elif type(a) is slice and not sliced:
                    # SkoolKit 10.2's 128K Memory takes int indexes only; analysis after a run slices (survey
                    # tile_layer_maps): a list of the paged-in 64K bytes, no read hooks (not a read by the game)
                    return [s.memory[i // 0x4000][i % 0x4000] for i in range(*a.indices(0x10000))]
                return MG(s, a)

            def __setitem__(s, a, v):
                if type(a) is int:
                    if wr and (wall or a in wf) and regs_ref:
                        wr(a, v, regs_ref[0][24], s)
                    if flat:
                        s.memory[a // 0x4000][a % 0x4000] = v
                        return
                elif type(a) is slice and not sliced:
                    for i, b in zip(range(*a.indices(0x10000)), v):
                        s.memory[i // 0x4000][i % 0x4000] = b
                    return
                MS(s, a, v)
        memory.__class__ = W
        return memory

    class L:
        def __init__(s, m):
            s.m = m

        def __len__(s):
            return len(s.m)

        def __getitem__(s, a):
            if rd and type(a) is int and (a < limit or a in wanted) and regs_ref:
                if a == ack[0]:
                    ack[0] = None               # SkoolKit's EI test, once; an IM 2 vector read there still counts
                else:
                    rd(a, regs_ref[0][24], s)
            return s.m[a]

        def __setitem__(s, a, v):
            if wr and type(a) is int and (wall or a in wf) and regs_ref:
                wr(a, v, regs_ref[0][24], s)
            s.m[a] = v
    return L(memory)


def _sim_class(hooks):
    from skoolkit.simulator import Simulator
    regs_ref = []
    ack = [None]

    class S(Simulator):
        def __init__(self, memory, registers=None, state=None, config=None):
            memory = _watch(memory, hooks, regs_ref, ack)
            super().__init__(memory, registers, state, config)
            regs_ref[:] = [self.registers]          # a new simulator per RZX segment: hooks see its PC
            R, ops = self.registers, self.opcodes
            before, after = getattr(hooks, 'before', None), getattr(hooks, 'after', None)
            if before or after:
                def wrap(op):
                    def g():
                        pc, t = R[24], R[25]
                        if before:
                            before(pc)
                        op()
                        if after:
                            after(pc, R[25] - t)
                    return g
                for i in range(256):
                    ops[i] = wrap(ops[i])
            if hasattr(hooks, 'on_sim'):
                hooks.on_sim(self)

        def set_tracer(self, *args, **kwargs):
            super().set_tracer(*args, **kwargs)
            told, send, mem = getattr(hooks, 'on_out', None), self.out_tracer, self.memory
            if told and send:
                def out(registers, port, value, *x):
                    told(registers[24], port, value, mem)
                    return send(registers, port, value, *x)
                self.out_tracer = out

        def accept_interrupt(self, registers, memory, prev_pc):
            if hasattr(hooks, 'on_interrupt'):
                hooks.on_interrupt(self, prev_pc)
            ack[0] = prev_pc                # its EI test reads memory[prev_pc]: not a read by the game (rzxplay passes 0)
            try:
                return super().accept_interrupt(registers, memory, prev_pc)
            finally:
                ack[0] = None
    return S


def play_rzx(path, hooks, stop=None, keep_snapshots=False):
    """Replay an RZX (autosave snapshots stripped to a temp copy first) with the hooks.
    keep_snapshots: replay each segment from its own snapshot instead (a recording made of several, each a
    new start state: Knight Tyme's kt_rooms, a room per segment entered by poke); on_sim runs per segment.
    'auto' keeps them unless they are emulator autosaves: the analysis commands' choice (run()), since the
    recorder writes one snapshot per episode. Engines keep the default.
    Returns the number of frames played."""
    import skoolkit.rzxplay as rz
    from skoolkit.snapshot import Snapshot
    from . import rzx as RZ
    tmp, name = None, os.path.basename(path)
    if keep_snapshots == 'auto':                # analysis commands: keep the recorder's episode snapshots
        keep_snapshots = not RZ.autosave_snapshots(path)
    if not keep_snapshots and sum(1 for b in rz.parse_rzx(path) if isinstance(b.obj, Snapshot)) > 1:
        fd, tmp = tempfile.mkstemp(suffix='.rzx')
        os.close(fd)
        RZ.strip(path, tmp)
        path = tmp
    n = [0]
    old = rz.Simulator, rz.CSimulator, rz.RZXTracer.next_frame
    nf = rz.RZXTracer.next_frame
    fast = getattr(hooks, 'frame_only', False) and old[1] is not None

    def frame_sim(*args, **kwargs):
        sim = old[1](*args, **kwargs)
        if hasattr(hooks, 'on_sim'):
            hooks.on_sim(sim)
        return sim

    total = [None, time.time(), time.time()]       # frames in the recording, start, last progress line

    def next_frame(self):
        n[0] += 1
        if hasattr(hooks, 'on_frame'):
            hooks.on_frame(n[0])
        if not n[0] % 500 and time.time() - total[2] >= PROGRESS_SECONDS:     # a long replay is never silent (A167)
            total[2] = time.time()
            if total[0] is None:
                total[0] = min(stop or 1 << 40, rzx_frames(path)[0]) or 1
            done, el = n[0] / total[0], total[2] - total[1]
            print('progress  : %s frame %d of %d (%.0f%%), about %.0f min left' % (
                name, n[0], total[0], 100 * done, el * (1 - done) / max(done, 1e-6) / 60), file=sys.stderr, flush=True)
        return nf(self)
    rz.Simulator, rz.CSimulator, rz.RZXTracer.next_frame = _sim_class(hooks), frame_sim if fast else None, next_frame
    try:
        rz.main(([] if fast else ['--python']) + ['--quiet', '--no-screen', '--fps', '0'] +
                (['--stop', str(stop)] if stop else []) + [path])
    except SystemExit:
        pass
    except Exception as e:                      # SkoolKitError: the replay lost sync with the recording
        if 'port reading' not in str(e).lower():    # "Port readings exhausted" too (Knight Tyme, Jetpac)
            raise
        import re
        m = re.search(r'for frame (\d+)', str(e))
        f = int(m.group(1)) + 1 if m else n[0]      # SkoolKit counts frames from 0: its frame F is frame F + 1 here
        if hasattr(hooks, 'on_desync'):
            hooks.on_desync(f, str(e))
            return n[0]
        print('WARNING   : %s desyncs at frame %d (%s): the results below cover frames 1-%d only. '
              'Use --stop %d, or record it again in Fuse (docs/RECORDING_CHECKLIST.md); the built-in '
              'recorder is 48K-only.' % (name, f, e, f - 1, f - 1), file=sys.stderr)
    finally:
        rz.Simulator, rz.CSimulator, rz.RZXTracer.next_frame = old
        if tmp:
            os.remove(tmp)
    return n[0]


def rzx_frames(path):
    """-> (frames the RZX's input recordings hold, snapshots in it): what a replay that keeps sync plays without
    --stop; more than one snapshot = autosaves (play_rzx strips them) or segments (keep_snapshots)."""
    import skoolkit.rzxplay as rz
    from skoolkit.snapshot import Snapshot
    bl = rz.parse_rzx(path)
    return (sum(len(b.obj.frames) for b in bl if isinstance(b.obj, rz.InputRecording)),
            sum(1 for b in bl if isinstance(b.obj, Snapshot)))


def free_run(z80, frames, hooks, keys=None, stop_pc=None):
    """Run a snapshot for `frames` frames (interrupts each frame, keys from parse_keys schedule,
    Kempston idle unless K: keys), no recording. Stops early at PC == stop_pc. Returns
    (frames run, simulator)."""
    from skoolkit.snapshot import Snapshot
    from skoolkit.simutils import from_snapshot, PC, T, IFF
    s = Snapshot.get(z80)
    model = '128K' if len(s.ram(-1)) == 0x20000 else '48K'
    ft = FRAME_T[model]
    sim = from_snapshot(_sim_class(hooks), s, config={'int_active': 0})
    mem, R, ops = sim.memory, sim.registers, sim.opcodes
    sched = parse_keys(keys) if isinstance(keys, str) else (keys or [])
    st = {'held': set()}
    from skoolkit.pagingtracer import Memory
    from . import floatbus

    class Tr:
        border, outfe, outfffd, ay = s.border, s.border, 0, [0] * 16
        out7ffd = getattr(mem, 'o7ffd', 0)

        def read_port(self, regs, port):
            if port & 0xFF == 0x1F:
                return sum(v for k, v in KEMPSTON.items() if k in st['held'])
            v = 0xFF
            if port & 1 == 0:
                for row, ks in ROWS.items():
                    if (port >> 8) & (row ^ 0xFF) == 0:
                        for i, k in enumerate(ks):
                            if k in st['held']:
                                v &= ~(1 << i)
                return v
            bus = floatbus.read(regs, port, mem, regs[T], model)
            return v if bus is None else bus

        def write_port(self, regs, port, value, offset=0):
            if port & 1 == 0:
                self.border, self.outfe = value & 7, value
            if port & 0x8002 == 0 and self.out7ffd & 32 == 0 and isinstance(mem, Memory):
                mem.out7ffd(value)
                self.out7ffd = value
    sim.set_tracer(Tr())
    for f in range(frames):
        st['held'] = held_at(sched, f)
        while R[T] < ft:
            if stop_pc is not None and R[PC] == stop_pc:
                return f, sim
            ops[mem[R[PC]]]()
        R[T] -= ft
        if hasattr(hooks, 'on_frame'):
            hooks.on_frame(f + 1)
        if R[IFF]:
            if mem[R[PC]] == 0x76:
                R[PC] = (R[PC] + 1) & 0xFFFF
            sim.accept_interrupt(R, mem, 0)
    return frames, sim


def run(z80, rzx=None, hooks=None, frames=None, keys=None, stop=None):
    """One entry point: each RZX in `rzx` (list) is played (stop = frames per RZX); without an
    RZX the snapshot free-runs `frames` frames (default 500) with `keys`. Returns frames run."""
    if rzx:
        return sum(play_rzx(r, hooks, stop or frames, keep_snapshots='auto') for r in rzx)
    return free_run(z80, frames or 500, hooks, keys)[0]


def selfcheck():
    """A made-up 128K memory (each bank filled with its number, bank 3 paged in at 0xC000) under the read/write
    hooks: slices read the paged-in bytes with no hook call (survey's tile_layer_maps crashed here), int reads still
    call the hook, slice writes land in the paged banks. -> failures"""
    from skoolkit.pagingtracer import Memory
    seen, bad = [], []

    class H:
        def on_read(self, a, pc, m):
            seen.append(a)

        def on_write(self, a, v, pc, m):
            pass
    mem = _watch(Memory(banks=[[b] * 0x4000 for b in range(8)], out7ffd=3), H(), [[0] * 32])
    try:
        got = mem[0x7FFE:0x8002], mem[0xFFFE:], mem[0x4000:0x4006:2]
    except Exception as e:
        return ['128K slice read raised %r' % e]
    if got != ([5, 5, 2, 2], [3, 3], [5, 5, 5]) or seen:
        bad.append('128K slice read: %r, hooks %r' % (got, seen[:4]))
    if mem[0xC000] != 3 or seen != [0xC000]:
        bad.append('128K int read: %r, hooks %r' % (mem[0xC000], seen[:4]))
    mem[0xBFFF:0xC001] = [9, 8]
    if (mem.banks[2][0x3FFF], mem.banks[3][0]) != (9, 8):
        bad.append('128K slice write: %r' % ((mem.banks[2][0x3FFF], mem.banks[3][0]),))
    return bad


def addr_view(snap):
    """64K list of the snapshot's address space (ROM zeros; 128K: banks 5, 2, out7ffd & 7)."""
    ram = snap.ram(-1)
    if len(ram) == 0x20000:
        b = [ram[k:k + 0x4000] for k in range(0, 0x20000, 0x4000)]
        return [0] * 0x4000 + list(b[5]) + list(b[2]) + list(b[snap.out7ffd & 7])
    return [0] * 0x4000 + list(ram)


def disasm(mem, addr):
    """(text, length) of the instruction at addr in a 64K list."""
    from types import SimpleNamespace
    from skoolkit.disassembler import Disassembler
    cfg = SimpleNamespace(defb_size=8, defm_size=65, defw_size=1, handle_rst=False, wrap=False,
                          opcodes='', asm_hex=False, asm_lower=False,
                          imaker=lambda a, o, b: SimpleNamespace(address=a, operation=o, bytes=b))
    i = Disassembler(mem, cfg).disassemble(addr, addr + 1, 'n')[0]
    return i.operation, len(i.bytes)
