"""Fast 48K / 128K machine (SkoolKit C simulator) with keyboard + Kempston input and RZX-exact frames. A 128K snapshot
gets SkoolKit's paged memory (skoolkit.pagingtracer.Memory): 7FFD writes page as on a 128K Spectrum (until bit 5
locks it), the frame is 70908 T, and the AY registers are kept for the snapshot blocks a recording writes."""
from . import floatbus, sk as _sk
import tempfile, os
from skoolkit import CCMIOSimulator, CSimulator
from skoolkit.simulator import Simulator
from skoolkit.simutils import from_memory, from_snapshot, get_state, R, T, IFF, PC

FAST = CSimulator is not None
from skoolkit.snapshot import Snapshot, write_snapshot
from skoolkit.pagingtracer import Memory

FRAME_T = 69888
ROWS = {  # port high byte -> keys for bits 0..4
    0xFE: ['SHIFT', 'Z', 'X', 'C', 'V'], 0xFD: ['A', 'S', 'D', 'F', 'G'],
    0xFB: ['Q', 'W', 'E', 'R', 'T'], 0xF7: ['1', '2', '3', '4', '5'],
    0xEF: ['0', '9', '8', '7', '6'], 0xDF: ['P', 'O', 'I', 'U', 'Y'],
    0xBF: ['ENTER', 'L', 'K', 'J', 'H'], 0x7F: ['SPACE', 'SYM', 'M', 'N', 'B']}
KEYPOS = {k: (row, bit) for row, ks in ROWS.items() for bit, k in enumerate(ks)}
KEMPSTON = {'K:RIGHT': 1, 'K:LEFT': 2, 'K:DOWN': 4, 'K:UP': 8, 'K:FIRE': 16}
ALL_INPUTS = list(KEYPOS) + list(KEMPSTON)


class Refused(ValueError):
    """An input the shared path does not support; nexclash.py prints the message without a traceback."""


def is_128k(snap):
    """A 128K / +2 / +3 snapshot (eight RAM banks), a SkoolKit Snapshot."""
    return len(snap.ram(-1)) > 49152


Z80_HARDWARE = {7: '+3', 8: '+3', 9: 'Pentagon 128', 10: 'Scorpion 256', 11: 'Didaktik-Kompakt', 13: '+2A', 14: 'TC2048', 15: 'TC2068',
                128: 'TS2068'}         # the hardware byte (34) of a .z80 file, where SkoolKit names no machine (it reads 48K / 128K / +2)


def machine_name(snap):
    """The machine a snapshot was made on, for a message: SkoolKit's name, else the .z80 header's hardware byte in words, or
    'hardware N' for a number not in the list."""
    if getattr(snap, 'machine', None):
        return snap.machine
    head = getattr(snap, 'header', None) or ()
    if getattr(snap, 'type', '') != 'Z80' or len(head) < 35:
        return 'unnamed machine\'s'
    return Z80_HARDWARE.get(head[34], 'hardware %d' % head[34])


def refuse_128k(snap, what, name=''):
    """The shared recorder, analyse and verify are 48K only: this Machine has no 7FFD paging, so a 128K game's
    banks and paging writes are not modelled and the run is wrong or stops with port readings left. Refuse such
    a snapshot loudly instead (lesson recorder-128k-not-in-toolkit)."""
    if snap is not None and is_128k(snap):
        raise Refused('%s128K snapshot (%s): %s is 48K only (nexclash/machine.py has no 7FFD paging). A 128K game '
                         'needs an engine with its own paging model: its own recorder (Recorder(..., machine=<a Machine '
                         'with 7FFD paging>)) and its own verifier copy (as fwd128.py and tid128.py carry); or record in '
                         'an emulator and leave out --rzx for the plain build (docs/PLAYBOOK.md)' % (
                             name + ': ' if name else '', machine_name(snap), what))


def refuse_128k_rzx(path, what):
    """refuse_128k for an RZX's first snapshot (the state its replay starts from)."""
    from .rzx import read_segments
    segs = read_segments(path)
    refuse_128k(segs[0][0] if segs else None, what, os.path.basename(path))


def selfcheck():
    """128K in the shared paths (selftest --tools; made-up snapshots, no game files). -> failures
    - the recorder takes a 128K snapshot whose code pages banks 1 and 3 through 7FFD and writes into each; its recording
      replays in SkoolKit's rzxplay to the same eight banks, registers and 7FFD (and the same with a 48K snapshot);
    - analyse's access scan takes the 128K recording and places the two writes in banks 1 and 3 (rd128 / wr128);
    - the generic TID verifier still refuses a 128K recording (a 128K engine brings its own verifier);
    - an engine's own machine class is still taken (Recorder(..., machine=...));
    - a snapshot of another machine is refused by that machine's name (Pentagon, Scorpion, hardware N), never as "None"."""
    import shutil
    import skoolkit.rzxplay as rp
    from types import SimpleNamespace
    from .rzx import write_rzx, parse_rzx
    from .recorder import Recorder
    from .analyse import analyse
    from .verify import verify
    bad, t = [], tempfile.mkdtemp(prefix='nexclash_m128_')
    # 0x8000: DI; LD BC,7FFD; LD A,0x11; OUT (C),A; LD HL,C000; LD (HL),0x55; LD A,0x10; OUT (C),A; INC (HL);
    # LD A,0x13; OUT (C),A; LD (HL),0xAA; then INC (HL) forever (bank 3 at C000: it ends on another bank than it began)
    code = bytes.fromhex('F301FD7F3E11ED7921 00C0 3655 3E10 ED79 34 3E13 ED79 36AA 34 18FD'.replace(' ', ''))
    per_frame = {}
    try:
        files = {}
        for mach in ('48K', '128K'):
            if mach == '48K':
                ram = [0] * 49152
                ram[0x4000:0x4000 + len(code)] = list(code)
                state = ()
            else:
                ram = [[0] * 16384 for _ in range(8)]
                ram[2][0:len(code)] = list(code)
                state = ('7ffd=16',)
            z = os.path.join(t, mach + '.z80')
            write_snapshot(z, ram, ('pc=32768', 'sp=65000'), state, mach)
            r = Recorder(z, log=None)
            for _ in range(60):
                r.first.append(r.m.frame())
            # the INC (HL) / JR loop (no contention) fills each frame: fetches a frame scale with the frame length
            per_frame[mach] = sum(f[0] for f in r.first[10:]) / len(r.first[10:])
            out = os.path.join(t, mach + '.rzx')
            write_rzx(out, [(r.first_z80, r.first)])
            files[mach] = z, out, r.m
            blocks = parse_rzx(out)
            ctx = rp.RZXContext(None)
            ctx.total_frames = sum(len(b.obj.frames) for b in blocks if hasattr(b.obj, 'frames'))
            opts = SimpleNamespace(cmio=False, python=False, quiet=True, stop=0, force=False)
            try:
                while blocks:
                    rp.process_block(blocks.pop(0).obj, opts, 0, ctx)
            except Exception as e:              # noqa: BLE001 - a desync is the failure reported
                bad.append('%s recording does not replay: %s' % (mach, e))
                continue
            sim, m = ctx.simulator, r.m
            if ctx.frame_count != 60:
                bad.append('%s replay ran %d frames, not 60' % (mach, ctx.frame_count))
            if [sim.registers[i] for i in range(25)] != [m.sim.registers[i] for i in range(25)]:
                bad.append('%s replay registers differ from the recorder\'s' % mach)
            if mach == '128K':
                if [bytes(b) for b in sim.memory.banks] != [bytes(b) for b in m.sim.memory.banks]:
                    bad.append('128K replay banks differ from the recorder\'s')
                if sim.memory.o7ffd != m.out7ffd or m.out7ffd != 0x13:
                    bad.append('128K paging: replay 7FFD %02X, recorder %02X (want 13)' % (sim.memory.o7ffd, m.out7ffd))
                if m.sim.memory.banks[1][0] != 0x55 or m.sim.memory.banks[0][0] != 1:     # bank 3 counts on: the replay compare covers it
                    bad.append('128K paging writes not in banks 1 / 3 / 0')
                if Snapshot.get(_tmp_z80(t, m.z80_bytes())).out7ffd != 0x13:
                    bad.append('128K snapshot block: 7FFD not the machine\'s')
            elif bytes(sim.memory[0x4000:]) != m.view(0x4000, 0x10000):
                bad.append('48K replay memory differs from the recorder\'s')
        ratio = per_frame['128K'] / per_frame['48K']
        if abs(ratio - 70908 / 69888) > 0.003:
            bad.append('128K frame length: %.0f fetches a frame against 48K\'s %.0f (ratio %.4f, want %.4f)' % (
                per_frame['128K'], per_frame['48K'], ratio, 70908 / 69888))
        z128, r128, _ = files['128K']
        # a state saved before a paging lock, restored: the CPU reads the restored bank, not the locked one
        ram = [[0] * 16384 for _ in range(8)]
        page = bytes.fromhex('01FD7F3E33ED791807')                         # 0x8000: page bank 3 and lock; JR 0x8010
        loop = bytes.fromhex('3A00C032009018F8')                           # 0x8010: (9000) = (C000), loop
        ram[2][0:len(page)] = list(page)
        ram[2][0x10:0x10 + len(loop)] = list(loop)
        ram[0][0], ram[3][0] = 0x11, 0x33
        zl = os.path.join(t, 'lock.z80')
        write_snapshot(zl, ram, ('pc=32784', 'sp=65000'), ('7ffd=16', 'iff=0'), '128K')
        m = Machine(zl)
        st = m.save()
        m.sim.registers[PC] = 0x8000
        m.frame()
        locked = m.view(0x9000, 0x9001)[0]
        m.load(st)
        m.frame()
        if locked != 0x33 or m.view(0x9000, 0x9001)[0] != 0x11 or m.out7ffd != 0x10:
            bad.append('128K restore: CPU read %02X after load (want 11; before it %02X, want 33), 7FFD %02X' % (
                m.view(0x9000, 0x9001)[0], locked, m.out7ffd))
        a = analyse(None, r128, 65000)
        if a.get('machine') != '128K' or not a['wr128'][0x4000 + 1 * 0x4000] or not a['wr128'][0x4000 + 3 * 0x4000]:
            bad.append('analyse: 128K writes not placed in banks 1 and 3')
        try:
            verify({}, None, r128)
            bad.append('the generic verifier took a 128K recording')
        except Exception as e:                  # noqa: BLE001 - only the refusal itself counts
            if '128K snapshot' not in str(e) or '48K only' not in str(e):
                bad.append('verify: %s' % e)

        class Paged:                            # an engine's own paging model: the recorder takes it
            def __init__(self, snap):
                pass

            def z80_bytes(self):
                return b''
        try:
            Recorder(z128, log=None, machine=Paged)
        except ValueError as e:
            bad.append('a paging model refused: %s' % e)
        for n, word in ((9, 'Pentagon 128 snapshot'), (10, 'Scorpion 256 snapshot'), (99, 'hardware 99 snapshot'), (4, None)):
            data = bytearray(open(z128, 'rb').read())
            data[34] = n
            other = os.path.join(t, 'other.z80')
            open(other, 'wb').write(bytes(data))
            try:
                Machine(other)
                said = None
            except Refused as e:
                said = str(e)
            if (word is None) != (said is None) or word and not said.startswith(word):
                bad.append('hardware byte %d: %s' % (n, said))
    finally:
        shutil.rmtree(t, ignore_errors=True)
    return bad


# saveload_selfcheck's made-up program. 0x8000: LD A,R; LD R,A; DI; IM 2; I = BE; EI; then a loop at 0x800C: HALT;
# INC (C000) (the paged bank); LD A,R; LD R,A; a DJNZ delay of 1-32 turns (counter & 31); JR to the loop. Every frame
# runs an LD R,A, so frame() re-runs every frame exactly: a save / load inside frame().
_SL_MAIN = 'ED5F ED4F F3 ED5E 3EBE ED47 FB 76 2100C0 34 ED5F ED4F 3A0090 E61F 3C 47 10FE 18EC'
# IM 2 handler at 0xBDBD (table 0xBE00-0xBF00 = BD): the flags of BIT 0,(9000) kept at 9002; counter (9000) + 1;
# 7FFD = 10h | counter & 7; AY register (counter & 7) = counter; border = counter & 7; EI; RETI.
_SL_ISR = ('F5 C5 E5 210090 CB46 F5 C1 79 320290 34 7E E607 F610 01FD7F ED79 E60F 06FF ED79 06BF 7E ED79 E607 D3FE'
           ' E1 C1 F1 FB ED4D')


# replay_selfcheck's made-up program: the set-up and loop above, then after LD R,A a delay of (9004) turns of DEC BC
# ... JR NZ (26 T), a jump into a slide of 32 NOPs at 32 - (counter & 31), JR to the HALT. The delay is set per machine
# so the frame's end sweeps across the slide, the JR and the HALT: frames that end halted, frames the interrupt cuts
# in the slide and frames that end on the instruction just before an unexecuted HALT.
_RP_MAIN = ('ED5F ED4F F3 ED5E 3EBE ED47 FB 76 2100C0 34 ED5F ED4F ED4B0490 0B 78 B1 20FB 3A0090 E61F 6F 2600 112B80 19 E9'
            + ' 00' * 32 + ' 18BF')
_RP_DELAY = {'48K': 2670, '128K': 2709}


def _sl_snapshot(d, mach, code, delay=None):
    """A made-up snapshot: code at 0x8000 (+ the handler and its table for the loop programs; delay at 0x9004), SP
    0x7F00, interrupts off (the program sets them up). 128K: bank 2 at 0x8000, 7FFD = 10h."""
    img = bytearray(0xC000)                             # 0x4000-0xFFFF
    img[0x4000:0x4000 + len(code)] = code
    if delay is not None:
        img[0x9004 - 0x4000:0x9006 - 0x4000] = delay.to_bytes(2, 'little')
    if code in (bytes.fromhex(_SL_MAIN), bytes.fromhex(_RP_MAIN)):
        isr = bytes.fromhex(_SL_ISR)
        img[0xBDBD - 0x4000:0xBDBD - 0x4000 + len(isr)] = isr
        img[0xBE00 - 0x4000:0xBF01 - 0x4000] = b'\xBD' * 257
    if mach == '48K':
        ram, state = list(img), ('iff=0',)
    else:
        ram = [[0] * 16384 for _ in range(8)]
        ram[5][:], ram[2][:] = list(img[0:0x4000]), list(img[0x4000:0x8000])
        ram[0][:] = list(img[0x8000:0xC000])
        state = ('7ffd=16', 'iff=0')
    z = os.path.join(d, '%s_%d.z80' % (mach, len(code)))
    write_snapshot(z, ram, ('pc=32768', 'sp=32512'), state, mach)
    return z


def _sl_sig(m):
    """Everything a run from here depends on: all 30 registers (T, IFF, IM, HALT and MEMPTR included), the memory
    (128K: the eight banks and the 7FFD paging), the last 7FFD / FFFD writes, the AY registers, the border."""
    if m.is128:
        mem = (tuple(bytes(b) for b in m.sim.memory.banks), m.sim.memory.o7ffd)
    else:
        mem = bytes(m.sim.memory[0x4000:0x10000])
    return tuple(m.sim.registers[:30]), mem, m.out7ffd, m.outfffd, tuple(m.ay), m.outfe


def saveload_selfcheck(frames=40, spoil=None):
    """Machine.save -> load -> run is the run that was not interrupted (selftest --tools; made-up programs, no game
    files), on 48K and 128K. The loop program above, three runs of `frames` frames: ref (_NoRewind: no load at all),
    run (as the recorder runs it: each frame rewound by a load and re-run exactly) and saveload (each frame: save, two
    frames on, load, the frame). After every frame all three have the same _sl_sig, fetch count and port reads. Then
    DI; HALT: a save taken halted restores halted. The .z80 round trip this replaced lost the HALT state, MEMPTR and the
    in-frame T-states (a resumed 128K game diverged in its first frame). spoil(machine) after each load is the
    negative control. -> failures"""
    import shutil

    class _NoRewind(Machine):
        """The reference: every frame run exactly from where the last one ended (what frame() does after its rewind),
        with no save or load at all."""

        def frame(self, held=frozenset()):
            self.held, self.ins = held, []
            fetches, pc = self._exact()
            regs, mem = self.sim.registers, self.sim.memory
            regs[T] = 0
            if regs[IFF]:
                if mem[pc] == 0x76:
                    regs[PC] = (regs[PC] + 1) % 65536
                self.sim.accept_interrupt(regs, mem, 0)
            return fetches, self.ins
    bad, t = [], tempfile.mkdtemp(prefix='nexclash_sl_')
    try:
        for mach in ('48K', '128K'):
            z = _sl_snapshot(t, mach, bytes.fromhex(_SL_MAIN))
            out = {}
            for mode in ('ref', 'run', 'saveload'):
                m, seq = (_NoRewind if mode == 'ref' else Machine)(z), []
                for _ in range(frames):
                    if mode == 'saveload':
                        st = m.save()
                        m.frame(frozenset({'SPACE'}))
                        m.frame()
                        m.load(st)
                        if spoil:
                            spoil(m)
                    f = m.frame()
                    seq.append((f[0], tuple(f[1]), _sl_sig(m)))
                out[mode] = seq, m.exact_frames
            if out['run'][1] != frames:
                bad.append('%s: %d of %d frames re-run exactly (the load inside frame())' % (mach, out['run'][1], frames))
            for mode in ('run', 'saveload'):
                k = next((i for i, (a, b) in enumerate(zip(out['ref'][0], out[mode][0])) if a != b), None)
                if k is not None:
                    bad.append('%s %s: state, fetch count or port reads differ from the uninterrupted run after frame %d'
                               % (mach, mode, k))
            if len({s[2][5] for s in out['ref'][0]}) < 2 or (mach == '128K' and (
                    len({s[2][4] for s in out['ref'][0]}) < 2 or len({s[2][1][1] for s in out['ref'][0]}) < 8)):
                bad.append('%s: the program did not run as made (border, AY registers, eight banks paged)' % mach)
            m = Machine(_sl_snapshot(t, mach, bytes.fromhex('F376')))            # DI; HALT
            m.frame()
            st = m.save()
            m.frame(frozenset({'SPACE'}))
            m.load(st)
            if spoil:
                spoil(m)
            if st[1][28] != 1 or list(m.sim.registers[:30]) != list(st[1][:30]):
                bad.append('%s: halted state not restored (saved HALT %d; registers %s, want %s)' % (
                    mach, st[1][28], list(m.sim.registers[:30]), list(st[1][:30])))
    finally:
        shutil.rmtree(t, ignore_errors=True)
    return bad


def replay_selfcheck(frames=64, spoil=None):
    """The recording Machine writes replays in SkoolKit's rzxplay (nexclash.rzx) frame for frame (selftest --tools;
    made-up program _RP_MAIN, no game files), 48K and 128K: after every frame k the replay stopped at k (interrupt
    accepted) has the machine's 30 registers and memory, and uses up exactly that frame's fetches and port reads. The
    run must include frames that end halted, frames the interrupt cuts mid-code, and a frame that ends on the
    instruction just before an unexecuted HALT (rzxplay tests the LAST instruction run for HALT; a 128K game's
    recording desynced there). spoil(machine) on the new machine is the negative control. -> failures"""
    import shutil
    from skoolkit import SkoolKitError
    from . import rzx
    bad, t = [], tempfile.mkdtemp(prefix='nexclash_rp_')
    try:
        for mach in ('48K', '128K'):
            m = Machine(_sl_snapshot(t, mach, bytes.fromhex(_RP_MAIN), _RP_DELAY[mach]))
            if spoil:
                spoil(m)
            z80 = m.z80_bytes()
            ends, run = {'halted': 0, 'cut': 0, 'before HALT': 0}, m._exact

            def exact():
                f, pc = run()
                regs, mem = m.sim.registers, m.sim.memory
                if regs[IFF]:
                    nxt = mem[regs[PC]] == 0x76
                    ends['before HALT' if nxt and mem[pc] != 0x76 else 'halted' if nxt else 'cut'] += 1
                return f, pc
            m._exact = exact
            rec, sig = [], []
            for _ in range(frames):
                f = m.frame()
                rec.append((f[0], list(f[1])))
                sig.append(_rp_sig(m.sim))
            p = os.path.join(t, '%s.rzx' % mach)
            rzx.write_rzx(p, [(z80, rec)])
            for k in range(1, frames + 1):
                try:
                    ctx, _ = rzx._replay(p, stop=k)
                except SkoolKitError as e:
                    bad.append('%s: the recording desyncs in the replay at frame %d (%s)' % (mach, k, e))
                    break
                if ctx.frame_count != k or _rp_sig(ctx.simulator) != sig[k - 1]:
                    bad.append('%s: after frame %d the replay is not the machine (registers or memory)' % (mach, k))
                    break
            if min(ends.values()) < 1 or m.exact_frames < frames // 2:
                bad.append('%s: the program did not run as made (frame ends %s, %d frames re-run exactly)'
                           % (mach, ends, m.exact_frames))
    finally:
        shutil.rmtree(t, ignore_errors=True)
    return bad


def _rp_sig(sim):
    mem = sim.memory
    if hasattr(mem, 'banks'):
        return tuple(sim.registers[:30]), tuple(bytes(b) for b in mem.banks), mem.o7ffd
    return tuple(sim.registers[:30]), bytes(mem[0x4000:0x10000])


def _tmp_z80(d, data):
    p = os.path.join(d, 'block.z80')
    open(p, 'wb').write(data)
    return p


def parse_inputs(text):
    """'Q+SPACE' / 'K:RIGHT+K:FIRE' / '-' -> set of input names."""
    if not text or text == '-':
        return frozenset()
    out = set()
    for t in text.upper().split('+'):
        t = t.strip()
        if t in ('KR', 'KL', 'KU', 'KD', 'KF'):
            t = {'KR': 'K:RIGHT', 'KL': 'K:LEFT', 'KU': 'K:UP', 'KD': 'K:DOWN', 'KF': 'K:FIRE'}[t]
        if t not in KEYPOS and t not in KEMPSTON:
            raise ValueError('unknown key %r (keys: %s)' % (t, ' '.join(ALL_INPUTS)))
        out.add(t)
    return frozenset(out)


WAITS = False              # Machine's default for waits: `record --waits` sets it for its whole process


class Machine:
    """waits: the ULA's memory and port waits on the clock (SkoolKit's compiled contended simulator). Off, a frame holds more game work than a
    Spectrum's. A game that keeps in step with the beam by a wait on the floating bus and a write to the screen (Arkanoid's main loop) runs
    several passes a frame without them, one with them. A replay is right either way: it goes by instruction counts."""
    def __init__(self, snap, waits=None):
        self.waits = bool(WAITS if waits is None else waits) and CSimulator is not None
        self.core = CCMIOSimulator if self.waits else CSimulator
        if isinstance(snap, str):
            snap = Snapshot.get(snap)
        # int_active=0: same as SkoolKit's rzxplay, so recordings replay identically
        self.sim = from_snapshot(self.core or Simulator, snap, config={'int_active': 0})
        self.border = [(0, snap.border)]
        self.outfe = snap.border
        self.held = frozenset()
        self.ins = []
        self.cov = set()
        self.is128 = isinstance(self.sim.memory, Memory)
        if self.is128 and getattr(snap, 'machine', '128K') not in ('128K', '+2'):
            raise Refused('%s snapshot: the shared machine models the 128K / +2 only (7FFD paging, 70,908 T a frame), and this is '
                          'another machine; use a dump of the game made for a 48K or 128K' % machine_name(snap))
        self.frame_t = getattr(self.sim, 'frame_duration', FRAME_T)     # 69888 (48K) or 70908 (128K)
        self.out7ffd = getattr(snap, 'out7ffd', 0) if self.is128 else 0
        self.outfffd = getattr(snap, 'outfffd', 0) or 0
        self.ay = list(getattr(snap, 'ay', None) or [0] * 16)
        self.sim.set_tracer(self)
        # LD R,A breaks fetch counting by R deltas: frames that run one are re-run exactly. 128K: every bank's
        # LD R,A as it would sit at 0xC000, plus banks 5 and 2 at their fixed addresses
        if self.is128:
            mem = self.sim.memory
            self.ldr = set()
            for b, base in ((5, 0x4000), (2, 0x8000)) + tuple((b, 0xC000) for b in range(8)):
                d = bytes(mem.banks[b])
                self.ldr |= {base + o for o in range(16383) if d[o] == 0xED and d[o + 1] == 0x4F}
            if mem.banks[5][16383] == 0xED and mem.banks[2][0] == 0x4F:      # ED at 0x7FFF, 4F at 0x8000
                self.ldr.add(0x7FFF)
            if mem.banks[2][16383] == 0xED and any(mem.banks[b][0] == 0x4F for b in range(8)):   # 0xBFFF / 0xC000
                self.ldr.add(0xBFFF)
        else:
            m = bytes(self.sim.memory)
            self.ldr = {a for a in range(0x4000, 65535) if m[a] == 0xED and m[a + 1] == 0x4F}
        self.exact_frames = 0

    # --- tracer interface ---
    def read_port(self, registers, port):
        v = 0xFF
        if port & 1 == 0:
            hi = port >> 8
            for row, ks in ROWS.items():
                if hi & (row ^ 0xFF) == 0:          # this row selected (its address bit is 0)
                    for k in self.held:
                        if k in KEYPOS and KEYPOS[k][0] == row:
                            v &= ~(1 << KEYPOS[k][1])
            v &= 0xFF
        elif port & 0xFF == 0x1F:
            v = 0
            for k in self.held:
                v |= KEMPSTON.get(k, 0)
        elif self.is128 and port & 0xC002 == 0xC000:     # AY register read-back (0xFFFD)
            v = self.ay[self.outfffd] if self.outfffd < 16 else 0xFF
        else:
            bus = floatbus.read(registers, port, self.sim.memory, registers[T], '128K' if self.is128 else '48K')
            v = 0xFF if bus is None else bus
        self.ins.append(v)
        return v

    def write_port(self, registers, port, value, offset=0):
        if port & 1 == 0:
            self.outfe = value
            self.border = [(0, value)]
        if self.is128:
            if port & 0x8002 == 0 and self.out7ffd & 32 == 0:      # 7FFD paging, as SkoolKit's rzxplay
                self.sim.memory.out7ffd(value)
                self.out7ffd = value
            if port & 0xC002 == 0xC000:
                self.outfffd = value
            elif port & 0xC002 == 0x8000 and self.outfffd < 16:
                self.ay[self.outfffd] = value

    # --- frames ---
    def frame(self, held=frozenset()):
        """Run one 50Hz frame with 'held' inputs; return (fetch_count, in_values)."""
        self.held = held
        self.ins = []
        regs = self.sim.registers
        if not FAST:
            fetches, pc = self._python_frame()
            regs[T] = 0
            if regs[IFF]:
                mem = self.sim.memory
                if mem[pc] == 0x76:
                    regs[PC] = (regs[PC] + 1) % 65536
                self.sim.accept_interrupt(regs, mem, 0)
            return fetches, self.ins
        start = self.save() if self.ldr else None
        fset = set()
        fetches = 0
        pc = regs[PC]
        while regs[T] < self.frame_t:
            r0 = regs[R] & 0x7F
            pc = self.sim.exec_frame(100, fset, None)
            fetches += (regs[R] - r0) & 0x7F
        if start is not None and not fset.isdisjoint(self.ldr):
            self.load(start)
            regs = self.sim.registers                   # 128K: load() starts a new C core with its own registers
            self.ins = []
            fetches, pc = self._exact()
            self.exact_frames += 1
        self.cov |= fset
        regs[T] = 0
        if regs[IFF]:
            mem = self.sim.memory
            if mem[pc] == 0x76:
                regs[PC] = (regs[PC] + 1) % 65536
            self.sim.accept_interrupt(regs, mem, 0)
        return fetches, self.ins

    def _python_frame(self):
        # pure-Python fallback: count fetches exactly as rzxplay does
        regs, mem, ops, cov = self.sim.registers, self.sim.memory, self.sim.opcodes, self.cov
        fetches = 0
        pc = regs[PC]
        while regs[T] < self.frame_t:
            pc = regs[PC]
            op = mem[pc]
            cov.add(pc)
            if op in (0xDD, 0xFD):
                r0 = regs[R]
                ops[op]()
                fetches += 2 - ((regs[R] ^ r0) % 2)
            else:
                ops[op]()
                fetches += 2 if op in (0xCB, 0xED) else 1
        return fetches, pc

    def _exact(self):
        regs = self.sim.registers
        left = [0, regs[PC]]            # pc: the LAST instruction run, as rzxplay's exec_frame returns it (its HALT test)

        class _Stop(Exception):
            pass

        def tr(fc, pc):
            if regs[T] >= self.frame_t:
                left[0] = fc
                raise _Stop()
            left[1] = pc
        try:
            _sk.exec_frame(self.sim, 65535, None, tr)
        except _Stop:
            pass
        return 65535 - left[0], left[1]

    def view(self, lo, hi):
        """bytes lo..hi-1 as the CPU sees them now (the paged bank at 0xC000 on a 128K machine)."""
        m = self.sim.memory
        if self.is128:
            return bytes(m[a] for a in range(lo, hi))
        return bytes(m[lo:hi])

    def display_view(self, lo, hi):
        """Screen / attribute bytes lo..hi-1 (0x4000-0x5AFF) as the display shows them: bank 7 when 7FFD bit 3 is set."""
        if self.is128 and self.out7ffd & 8:
            b = self.sim.memory.banks[7]
            return bytes(b[a - 0x4000] for a in range(lo, hi))
        return self.view(lo, hi)

    def ram_state(self):
        """Game RAM outside the screens, for telling inputs apart: 48K 0x5B00-0xFFFF; 128K every bank, both screens left out."""
        if not self.is128:
            return self.view(0x5B00, 0x10000)
        banks = self.sim.memory.banks
        return b''.join(bytes(banks[b][0x1B00:] if b in (5, 7) else banks[b]) for b in range(8))

    def save(self):
        if self.is128:
            m = self.sim.memory
            mem = (tuple(bytes(b) for b in m.banks), m.o7ffd, self.out7ffd, self.outfffd, list(self.ay))
        else:
            mem = bytes(self.sim.memory)
        return (mem, list(self.sim.registers), self.outfe)

    def load(self, st):
        """Restore a save(): the run from here is the run from where it was saved, bit for bit (saveload_selfcheck)."""
        mem, regs, fe = st
        if self.is128:
            banks, o7ffd, self.out7ffd, self.outfffd, ay = mem
            self.ay = list(ay)
            if self.core is not None and isinstance(self.sim, self.core):
                # SkoolKit's C core keeps its own bank pointers and paging lock: a new core on the saved banks and 7FFD.
                # Built directly, not through a .z80 (that format has no HALT state or MEMPTR and re-derives the
                # T-states); every register is then set from the save below.
                memory = Memory([list(d) for d in banks], o7ffd, self.sim.memory.machine)
                self.sim = from_memory(self.core, memory, config={'int_active': 0})
                self.sim.set_tracer(self)
            else:
                m = self.sim.memory
                for b, d in enumerate(banks):
                    m.banks[b][:] = d
                m.out7ffd(o7ffd)
        else:
            self.sim.memory[:] = mem
        r = self.sim.registers
        if isinstance(r, list):                         # the Python simulator's registers
            r[:] = regs
        else:
            r[:] = type(r)(r.typecode, regs)
        self.outfe = fe
        self.border = [(0, fe)]

    def z80_bytes(self):
        """Current state as .z80 bytes (for an RZX snapshot block)."""
        ram, regs, state, machine = get_state(self.sim)
        fd, path = tempfile.mkstemp(suffix='.z80')
        os.close(fd)
        try:
            write_snapshot(path, ram, regs, state, machine)
            return open(path, 'rb').read()
        finally:
            os.remove(path)
