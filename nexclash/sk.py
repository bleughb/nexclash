"""SkoolKit, as nexclash uses it: the ONE place that reaches into SkoolKit internals that differ between versions.

A game module never patches SkoolKit itself and never takes these from another game:

    replay_hook(hook)                    `with` block: hook(tracefile, context, fetch_count, pc) BEFORE each
                                         instruction of an rzxplay replay
    rw_simulator()                       Simulator class whose writes below 0x4000 are kept (slot 0/1 RAM pages)
    exec_frame(sim, n, exec_map, hook)   CSimulator.exec_frame with hook(fetch_count, pc) BEFORE each instruction
    AFTER                                True when this SkoolKit calls trace hooks after the instruction (10.2+)

Why: SkoolKit 10.2 changed the trace callback from (fetch_count, pc) before the instruction to
(fetch_count, pc, timestamp) after it. Every nexclash hook reads registers and memory as they are before the
instruction, so the 10.1 meaning is the contract here, on every supported version. selfcheck() proves it.
"""
import inspect

PC, T = 24, 25                         # skoolkit.simutils register indices
_RW = []


def _after():
    from skoolkit import rzxplay
    return 'timestamp' in inspect.signature(rzxplay.trace_exec).parameters


AFTER = _after()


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


def exec_frame(sim, n, exec_map=None, hook=None):
    """sim.exec_frame(n, exec_map, hook) with hook(fetch_count, pc) called before each instruction: fetch_count is
    what is left INCLUDING that instruction, pc its address, and the registers and memory are as before it runs.
    A hook may raise to stop: the instruction at pc has then not run."""
    if hook is None or not AFTER:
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
    assigning rzxplay.trace_exec, which means something else from SkoolKit 10.2 on. The simulator must be
    created inside the block (the snapshot block is processed there)."""

    def __init__(self, hook):
        self.hook = hook

    def __enter__(self):
        from skoolkit import rzxplay as rp
        hook = self.hook
        self.old = (rp.trace_exec, rp.CSimulator, rp.Simulator)
        if not AFTER:
            rp.trace_exec = hook
            return self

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
        if not AFTER and base is CS:
            continue                    # 10.1's own exec_frame already calls before; the wrapper is for 10.2 on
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
    print('sk selfcheck on SkoolKit %s (hooks called %s): %s' % (skoolkit.VERSION, 'after' if AFTER else 'before', 'OK' if not b else b))
    raise SystemExit(1 if b else 0)
