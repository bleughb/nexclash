"""A free run with the ULA's memory and I/O delays, and a probe that tells whether a program needs one.

The toolkit's free run (nexclash/simrun.py) has no memory contention: on it a loop that reads the screen, or a paged bank the ULA
shares, runs as fast as any other. A program that counts such a loop between two interrupts to learn which machine it is on then
takes the branch for a clone, and a survey analyses code a real Spectrum never runs (a 128K title screen with colours timed to the
beam showed its plain stand-in instead). A recording needs none of this: it holds the timing of the machine it was made on.

    contended_run(z80, frames, hooks, keys)   simrun.free_run on SkoolKit's simulator with the delays
    timing_probe(z80, frames, keys)           both runs: does the program take another branch?

Used by the survey (`--contended`, and the probe before every free run). A module of its own: simrun is a build dependency of
nearly every game, this is no game's.
"""
import collections
import contextlib
import os
import tempfile

from . import simrun


@contextlib.contextmanager
def _delays():
    """simrun._sim_class takes skoolkit.simulator.Simulator when it is called: for the time of one run that is the simulator with
    the delays (a subclass of the plain one, so the hooks wrap it the same way)."""
    import skoolkit.simulator as S
    from skoolkit.cmiosimulator import CMIOSimulator
    old, S.Simulator = S.Simulator, CMIOSimulator
    try:
        yield
    finally:
        S.Simulator = old


def contended_run(z80, frames, hooks, keys=None, stop_pc=None):
    """simrun.free_run with the ULA's delays -> (frames run, simulator)."""
    with _delays():
        return simrun.free_run(z80, frames, hooks, keys, stop_pc)


def timing_probe(z80, frames=120, keys=None):
    """Does the program do something else on a machine with memory contention? Two free runs, without and with the ULA's
    delays, and for each the share of its instructions (last third of the frames) at addresses the other run never executed.
    A game that is merely slower runs the same code: both shares stay small, or one does (it got less far). Both large = the
    program took another branch: it measures the machine (a loop counted against the interrupt) or follows the beam.
    -> {'frames', 'share_plain', 'share_contended', 'branches', 'only_plain': [first addresses], 'only_contended': [...]}."""
    got = []
    for c in (False, True):
        class H:
            def __init__(self):
                self.seen, self.late, self.mem, self.f = set(), collections.Counter(), None, 0

            def on_sim(self, sim):
                self.mem = sim.memory

            def on_frame(self, n):
                self.f = n

            def before(self, pc):
                k = (None if pc < 0xC000 else getattr(self.mem, 'o7ffd', 0) & 7, pc)
                self.seen.add(k)
                if self.f * 3 >= frames * 2:
                    self.late[k] += 1
        h = H()
        (contended_run if c else simrun.free_run)(z80, frames, h, keys)
        got.append(h)
    out = {'frames': frames}
    for name, me, other in (('plain', got[0], got[1]), ('contended', got[1], got[0])):
        own = {k: v for k, v in me.late.items() if k not in other.seen}
        out['share_' + name] = round(sum(own.values()) / max(1, sum(me.late.values())), 3)
        out['only_' + name] = [('bank%d:' % b if b is not None else '') + '0x%04X' % a
                               for (b, a), _ in sorted(own.items(), key=lambda kv: -kv[1])[:4]]
    out['branches'] = min(out['share_plain'], out['share_contended']) >= PROBE_SHARE
    return out


PROBE_SHARE = 0.10      # of the late instructions, in BOTH runs, before timing_probe calls it another branch


def selfcheck():
    """timing_probe on a made-up 48K snapshot: a loop that reads the screen is counted between two interrupts, then the program
    goes one way or the other by the count (another branch); the same with a limit no machine reaches (no branch)."""
    bad = []
    for limit, want in ((5, True), (0x40, False)):
        code = bytes([0xED, 0x56, 0xFB, 0x76, 0x21, 180, 0, 0x3A, 0x78, 0x5C, 0x47,               # IM 1, EI, HALT, LD HL,180, B = FRAMES (1,311 rounds; 1,246 with delays)
                      0x23, 0x3A, 0, 0x40, 0x3A, 0, 0x40, 0x3A, 0x78, 0x5C, 0xB8, 0x28, 0xF3,     # INC HL, two reads of 0x4000, until FRAMES changes
                      0xF3, 0x7C, 0xFE, limit, 0x38, 32] + [0] * 32 + [0x3C] * 32 + [0x18, 0xDE]) # DI, LD A,H, CP limit, JR C
        code = code[:30] + bytes([0x04] * 30 + [0x18, 0xE0]) + code[62:]
        ram = bytearray(49152)
        ram[0x4000:0x4000 + len(code)] = code
        ram[0x7FF0:0x7FF2] = bytes([0x00, 0x80])
        head = bytes([0x3F] + [0] * 14 + [0x3A, 0x5C] + [0] * 2 + [0] + [0] * 3 + [0xF0, 0xBF, 1, 0])
        fd, path = tempfile.mkstemp(suffix='.sna')
        os.write(fd, head + bytes(ram))
        os.close(fd)
        try:
            r = timing_probe(path, 30)
        finally:
            os.remove(path)
        if r['branches'] != want:
            bad.append('timing probe, limit %d: %r' % (limit, r))
    return bad
