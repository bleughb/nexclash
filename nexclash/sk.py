"""SkoolKit, as nexclash uses it: the ONE place that reaches into SkoolKit internals that differ between versions.

A game module never patches SkoolKit itself and never takes these from another game:

    replay_hook(hook)                    `with` block: hook(tracefile, context, fetch_count, pc) BEFORE each
                                         instruction of an rzxplay replay
    rw_simulator()                       Simulator class whose writes below 0x4000 are kept (slot 0/1 RAM pages)
    contended_simulator(rw)              the same two classes with the ULA's waits told apart from the T count
    exec_frame(sim, n, exec_map, hook)   CSimulator.exec_frame with hook(fetch_count, pc) BEFORE each instruction

Why: SkoolKit 10.2 (the one supported version, requirements.txt) calls its trace callback as (fetch_count, pc,
timestamp) AFTER each instruction; 10.1 called (fetch_count, pc) before it. Every nexclash hook reads registers and
memory as they are before the instruction, so that meaning is the contract here. selfcheck() proves it.
"""
import inspect

PC, T = 24, 25                         # skoolkit.simutils register indices
_RW = []


def _check():
    """The trace callback this module adapts: (fetch_count, pc, timestamp) after the instruction (SkoolKit 10.2)."""
    import skoolkit
    from skoolkit import rzxplay
    if 'timestamp' not in inspect.signature(rzxplay.trace_exec).parameters:
        raise RuntimeError('nexclash needs SkoolKit 10.2 (this one is %s): pip install -r requirements.txt'
                           % skoolkit.VERSION)


_check()


def rw_simulator():
    """SkoolKit Simulator whose writes below 0x4000 are NOT dropped (slot-1 RAM page). Built once per
    process: compiling the patched simulator source costs ~30 ms, and some verifiers asked for it per
    patched call (Target Renegade: twice per event). No engine modifies the class."""
    if not _RW:
        _RW.append(_rw_simulator_())
    return _RW[0]


def _rw_simulator_():
    import skoolkit.simulator as sm
    import types
    src = open(sm.__file__).read()
    if '> 0x3FFF' not in src:           # another SkoolKit wording: unpatched, writes below 0x4000 would be dropped
        raise RuntimeError('SkoolKit simulator.py has no "> 0x3FFF" write guard to lift: check requirements.txt')
    src = src.replace('> 0x3FFF', '>= 0')
    mod = types.ModuleType('sim_rw')
    mod.__dict__['__name__'] = 'sim_rw'
    exec(compile(src, 'sim_rw', 'exec'), mod.__dict__)
    return mod.Simulator


_rw_simulator = rw_simulator           # the name engines import


_CONTENDED = {}
CONTENDED, FREE = -1, -2               # what a port access waits for: marks in place of an address


def contended_simulator(rw=False):
    """The Simulator class (rw: rw_simulator()'s) whose instructions note how long the ULA makes them wait. Registers, memory and the
    T counter stay to the bit as the plain class has them (contention_check()); the T waited are added to .waits. The caller sets .clock
    before an instruction: the T since the last interrupt, 0 where nothing waits (another CPU speed, contention switched off).
    .mmu: None on a 48K (0x4000-0x7FFF waits), else the Next's eight pages. The Next's rule, from the FPGA core's source (zxnext.vhd:
    i_contention_en, mem_contend, port_contend): at 3.5 MHz only, NextReg 8 bit 6 = 0, with 48K timing the pages 10 and 11 at any slot,
    and the ports of the ULA; the pattern of the waits is the 48K's. Not modelled: waits at an interrupt's own pushes, 128K / +3 timing."""
    if rw in _CONTENDED:
        return _CONTENDED[rw]
    import skoolkit.cmiosimulator as cm
    import types
    with open(cm.__file__, encoding='utf-8') as f:
        src = f.read()
    flags = '(bit[registers[1] % 2][b][memory[hl]] & 0xD7) | ((registers[29] // 256) & 0x28)'       # BIT n,(HL): bits 3 and 5 of a register no other class has
    for was, now, least in (('tm = registers[25] % frame_duration', 'tm = self.clock', 60), (flags, 'bit[registers[1] % 2][b][memory[hl]]', 1),
                            ('class CMIOSimulator(Simulator)', 'class CMIOSimulator(_Base)', 1)) + ((('> 0x3FFF', '>= 0', 20),) if rw else ()):
        if src.count(was) < least:
            raise RuntimeError('SkoolKit cmiosimulator.py has no "%s": check requirements.txt' % was)
        src = src.replace(was, now)
    if rw:
        base = rw_simulator()
    else:
        from skoolkit.simulator import Simulator as base
    mod = types.ModuleType('sim_contended')
    mod.__dict__.update(__name__='sim_contended', _Base=base)
    exec(compile(src, 'sim_contended', 'exec'), mod.__dict__)
    delays, first = mod.DELAYS_48K, 14335 - 23

    class Contended(mod.CMIOSimulator):
        def __init__(self, memory, registers=None, state=None, config=None):
            self.clock, self.waits, self.mmu = 0, 0, None
            super().__init__(memory, registers, state, config)

        def contend_48k(self, t, timings):
            mmu, waited = self.mmu, 0
            for a, n in timings:
                if a == CONTENDED or a >= 0 and (0x4000 <= a < 0x8000 if mmu is None else mmu[a >> 13] >> 1 == 5):
                    d = delays[t]
                    waited += d
                    t += d
                t += n
            self.waits += waited
            return 0

        def io_contention_48k(self, port):
            high = 0x4000 <= port < 0x8000 if self.mmu is None else self.mmu[port >> 13] >> 1 == 5
            if port % 2:
                return ((CONTENDED, 1),) * 4 if high else ((FREE, 4),)
            return ((CONTENDED if high else FREE, 1), (CONTENDED, 3))
    Contended.FIRST = first
    _CONTENDED[rw] = Contended
    return Contended


def contention_check(rounds=40):
    """[problems]: every opcode from random states, plain class beside contended_simulator()'s (registers, T and memory must agree), and the waits
    of known instructions against the 48K's published pattern (6,5,4,3,2,1,0,0 T from T 14335)."""
    import random
    from skoolkit.simulator import Simulator
    bad, rnd = [], random.Random(1)
    plain = {False: Simulator, True: rw_simulator()}
    for rw in (False, True):
        sims = [cls([0] * 65536, {}) for cls in (plain[rw], contended_simulator(rw))]
        for code in [(i,) for i in range(256)] + [(p, i) for p in (0xCB, 0xED, 0xDD, 0xFD) for i in range(256)] + [(p, 0xCB, 5, i) for p in (0xDD, 0xFD) for i in range(256)]:
            if code[0] == 0x76:
                continue                                    # HALT: every caller of ours has its own
            for _ in range(rounds if len(code) == 1 else rounds // 8):
                regs = [rnd.randrange(256) for _ in range(30)]
                regs[12], regs[13], regs[24], regs[25], regs[26], regs[27], regs[28], regs[29] = rnd.randrange(65536), 0, 0x9000, 20000, rnd.randrange(2), 1, 0, 0
                data = [rnd.randrange(256) for _ in range(4)]
                got = []
                for s in sims:
                    s.registers[:] = regs
                    for i, v in enumerate(code + tuple(data)):
                        s.memory[0x9000 + i] = v
                    s.clock = 20000
                    s.opcodes[code[0]]()
                    got.append((s.registers[:28], s.memory[:]) if _ == 0 else s.registers[:28])
                if got[0] != got[1]:
                    bad.append('contended_simulator(rw=%s): opcode %s differs from the plain class in more than its waits' % (rw, ' '.join('%02X' % x for x in code)))
                    break
        for s in sims:
            s.memory[:] = [0] * 65536
    s = contended_simulator()([0] * 65536, {})

    def waits(pc, code, clock, hl=0x4000, mmu=None, a=0):
        s.memory[pc:pc + len(code)] = code
        s.registers[24], s.registers[6], s.registers[7], s.registers[0], s.mmu, s.waits, s.clock = pc, hl >> 8, hl & 255, a, mmu, 0, clock
        s.opcodes[code[0]]()
        return s.waits
    next_mmu = [255, 255, 10, 11, 4, 5, 0, 1]
    for what, got, want in (
            ('NOP at 0x5000 from T 14335', [waits(0x5000, [0], 14335 + i) for i in range(8)], [6, 5, 4, 3, 2, 1, 0, 0]),
            ('NOP at 0x9000', waits(0x9000, [0], 14335), 0),
            ('LD (HL),A to the screen from 0x9000', waits(0x9000, [0x77], 14335), 2),
            ('the same with nothing to wait for (clock 0)', waits(0x9000, [0x77], 0), 0),
            ('the same in the border below the screen', waits(0x9000, [0x77], 60000), 0),
            ('OUT (254),A: its ULA access 8 T later', waits(0x9000, [0xD3, 0xFE], 14335), 6),
            ('the Next: LD (HL),A at 0xC000, bank 0 there', waits(0x9000, [0x77], 14335, 0xC000, next_mmu), 0),
            ('the Next: LD (HL),A at 0xC000, page 10 there', waits(0x9000, [0x77], 14335, 0xC000, next_mmu[:6] + [10, 11]), 2),
            ('the Next: LD (HL),A at 0x4000, another page there', waits(0x9000, [0x77], 14335, 0x4000, [255, 255, 40, 41, 4, 5, 0, 1]), 0)):
        if got != want:
            bad.append('contended_simulator: %s waits %s, want %s' % (what, got, want))
    return bad


def exec_frame(sim, n, exec_map=None, hook=None):
    """sim.exec_frame(n, exec_map, hook) with hook(fetch_count, pc) called before each instruction: fetch_count is
    what is left INCLUDING that instruction, pc its address, and the registers and memory are as before it runs.
    A hook may raise to stop: the instruction at pc has then not run."""
    if hook is None:
        return sim.exec_frame(n, exec_map, hook)
    regs = sim.registers
    if n > 0:
        hook(n, regs[PC])

    def after(fc, pc, t0):              # after instruction i = before instruction i+1, while fetches are left
        if fc > 0:
            hook(fc, regs[PC])
    return sim.exec_frame(n, exec_map, after)


_MARK = object()                       # passed as the timestamp by the wrapped simulators below
_WRAPPED = {}


def _before_class(base):
    """base (a SkoolKit simulator class with or without exec_frame) -> a subclass whose exec_frame calls
    trace(fetch_count, pc, _MARK) BEFORE each instruction, whatever this SkoolKit does itself."""
    if base not in _WRAPPED:
        if hasattr(base, 'exec_frame'):
            class Before(base):
                def exec_frame(self, fc, exec_map=None, trace=None):
                    if trace is None:
                        return base.exec_frame(self, fc, exec_map)
                    regs = self.registers
                    if fc > 0:
                        trace(fc, regs[PC], _MARK)

                    def after(f, pc, t0):
                        if f > 0:
                            trace(f, regs[PC], _MARK)
                    return base.exec_frame(self, fc, exec_map, after)
        else:
            class Before(base):
                def exec_frame(self, fc, exec_map=None, trace=None):      # rzxplay's own loop, hook first
                    regs, mem, ops = self.registers, self.memory, self.opcodes
                    pc = regs[PC]
                    while fc > 0:
                        pc = regs[PC]
                        if trace:
                            trace(fc, pc, _MARK)
                        op = mem[pc]
                        if exec_map is not None:
                            exec_map.add(pc)
                        if op in (0xDD, 0xFD):
                            r0 = regs[15]
                            ops[op]()
                            fc -= 2 - ((regs[15] ^ r0) % 2)
                        else:
                            ops[op]()
                            fc -= 2 if op in (0xCB, 0xED) else 1
                    return pc
        _WRAPPED[base] = Before
    return _WRAPPED[base]


class replay_hook:
    """`with sk.replay_hook(hook):` around rzxplay.process_block(...): hook(tracefile, context, fetch_count, pc)
    is called BEFORE each instruction of the replay (context.tracefile must be set, as SkoolKit wants). Replaces
    assigning rzxplay.trace_exec, which SkoolKit 10.2 calls after each instruction. The simulator must be
    created inside the block (the snapshot block is processed there)."""

    def __init__(self, hook):
        self.hook = hook

    def __enter__(self):
        from skoolkit import rzxplay as rp
        hook = self.hook
        self.old = (rp.trace_exec, rp.CSimulator, rp.Simulator)

        def adapter(tracefile, context, fc, pc, timestamp):
            if timestamp is not _MARK:
                raise RuntimeError('sk.replay_hook: the simulator of this replay was not created inside the block, '
                                   'so SkoolKit %s would call the hook after each instruction' % _version())
            hook(tracefile, context, fc, pc)
        rp.trace_exec = adapter
        if rp.CSimulator:
            rp.CSimulator = _before_class(rp.CSimulator)
        rp.Simulator = _before_class(rp.Simulator)
        return self

    def __exit__(self, *exc):
        from skoolkit import rzxplay as rp
        rp.trace_exec, rp.CSimulator, rp.Simulator = self.old
        return False


def _version():
    import skoolkit
    return skoolkit.VERSION


def selfcheck():
    """-> failures. The hook contract on this SkoolKit: order, fetch counts, PCs, the state seen, stopping by raise;
    and the read/write simulator keeping a write below 0x4000."""
    import skoolkit
    bad = []
    prog = [0x3E, 0x01,                # 8000 LD A,1
            0xDD, 0x21, 0x34, 0x12,    # 8002 LD IX,1234   (two fetches)
            0x3C,                      # 8006 INC A
            0xED, 0x44,                # 8007 NEG          (two fetches)
            0x00, 0x00, 0x00]          # 8009 NOP ...
    want = [(7, 0x8000, 0), (6, 0x8002, 1), (4, 0x8006, 1), (3, 0x8007, 2), (1, 0x8009, 0xFE)]
    CS = getattr(skoolkit, 'CSimulator', None)
    if CS:
        def make():
            mem = [0] * 65536
            mem[0x8000:0x8000 + len(prog)] = prog
            sim = CS(mem, {'PC': 0x8000, 'A': 0}, config={'int_active': 0})
            return sim
        sim, seen = make(), []
        exec_frame(sim, 7, None, lambda fc, pc: seen.append((fc, pc, sim.registers[0])))
        if seen != want:
            bad.append('sk.exec_frame hook calls %s, wanted %s' % (seen, want))

        class Stop(Exception):
            pass

        def stop(fc, pc):
            if pc == 0x8006:
                raise Stop()
        sim = make()
        try:
            exec_frame(sim, 7, None, stop)
            bad.append('sk.exec_frame: a raising hook did not stop the frame')
        except Stop:
            if (sim.registers[PC], sim.registers[0]) != (0x8006, 1):
                bad.append('sk.exec_frame: stopped at %04X A=%d, wanted 8006 A=1 (INC A not run)'
                           % (sim.registers[PC], sim.registers[0]))
        sim = make()
        exec_frame(sim, 7)
        if sim.registers[PC] != 0x800A:
            bad.append('sk.exec_frame without a hook ended at %04X, wanted 800A' % sim.registers[PC])
    from skoolkit.simulator import Simulator as PS
    for base in [c for c in (CS, PS) if c]:
        mem = [0] * 65536
        mem[0x8000:0x8000 + len(prog)] = prog
        sim, seen = _before_class(base)(mem, {'PC': 0x8000, 'A': 0}, config={'int_active': 0}), []
        sim.exec_frame(7, None, lambda fc, pc, ts: seen.append((fc, pc, sim.registers[0])))
        if seen != want:
            bad.append('sk wrapped %s hook calls %s, wanted %s' % (base.__name__, seen, want))
    mem = [0] * 65536
    mem[0x8000:0x8004] = [0x3E, 0x5A, 0x32, 0x00]          # LD A,5A / LD (1000),A
    mem[0x8004] = 0x10
    sim = rw_simulator()(mem, {'PC': 0x8000}, config={'int_active': 0})
    sim.run(0x8000, 0x8005)
    if mem[0x1000] != 0x5A:
        bad.append('sk.rw_simulator dropped a write below 0x4000')
    return bad


if __name__ == '__main__':
    import skoolkit
    b = selfcheck()
    print('sk selfcheck on SkoolKit %s: %s' % (skoolkit.VERSION, 'OK' if not b else b))
    raise SystemExit(1 if b else 0)
