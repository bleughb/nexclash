"""Two small jobs every reader of a game does by hand: list the instructions at an address, and cut a long recording short.

  python nexclash.py dis GAME.z80 0x8000 [-n 24]            also 0x8000-0x8040, bank3:0xC123
  python nexclash.py dis GAME.z80 0x8000 --rzx R --stop N   the memory after N frames of the recording (code unpacked or loaded by then)
  python nexclash.py cut REC.rzx 0-1500 -o SHORT.rzx        frames A up to, not including, B; from their own start state
  python -m nexclash.quicklook --selfcheck
"""
import os
import sys
import tempfile


def _view(m, bank):
    """64K as the program sees it, with `bank` at 0xC000 when one is named."""
    from skoolkit.pagingtracer import Memory
    if isinstance(m, Memory):
        top = m.banks[bank] if bank is not None else [m[a] for a in range(0xC000, 0x10000)]
        return [m[a] for a in range(0xC000)] + list(top)
    if bank is not None:
        raise ValueError('a 48K program has no banks')
    return [m[a] for a in range(0x10000)]


def listing(path, at, n=24, rzx=None, stop=None):
    """The instructions from `at` ('0x8000', 'bank3:0xC123', '0x8000-0x8040'), one a line: address, bytes, text."""
    from skoolkit.snapshot import Snapshot
    from . import bank128, simrun, rzx as rzxmod
    lo, _, hi = at.partition('-')
    a, bank = bank128.parse_addr(lo)
    end = bank128.parse_addr(hi)[0] if hi else None
    if rzx:
        mem = rzxmod._replay(rzx, stop=stop or 1)[0].simulator.memory
    else:
        mem = Snapshot.get(path).memory
    mem, out = _view(mem, bank), []
    while a < 0x10000 and (a <= end if end is not None else len(out) < n):
        text, size = simrun.disasm(mem, a)
        out.append('%04X  %-12s %s' % (a, ' '.join('%02X' % mem[(a + i) & 0xFFFF] for i in range(size)), text))
        a += size
    return '\n'.join(out)


def cut_frames(path, lo, hi, out):
    """Frames lo..hi-1 of a recording as a recording of its own -> frames written. It starts from the machine's state at frame lo."""
    from . import rzx as rzxmod
    if not 0 <= lo < hi:
        raise ValueError('frames A-B with A below B')
    if os.path.exists(out) and os.path.samefile(path, out):
        raise ValueError('the short recording needs a name of its own')
    if lo:
        return rzxmod.cut(path, lo, hi - lo, out)
    rec = rzxmod.read_segments(path)[0][1]
    frames = rec.frames[:hi]
    with tempfile.TemporaryDirectory() as td:
        with open(rzxmod.extract_z80(path, os.path.join(td, 'start.z80')), 'rb') as f:
            start = f.read()
    rzxmod.write_rzx(out, [(start, [(f.fetch_counter, rec.data[f.start:f.end]) for f in frames])])
    return len(frames)


def selfcheck():
    from skoolkit.snapshot import write_snapshot
    from . import rzx as rzxmod
    from .machine import Machine
    with tempfile.TemporaryDirectory() as d:
        z = os.path.join(d, 'g.z80')
        ram = [0] * 0xC000
        code = [0xFB, 0x76, 0x3E, 0x7F, 0xDB, 0xFE, 0x4F, 0x3A, 0x00, 0x90, 0x81, 0x3C, 0x32, 0x00, 0x90, 0x18, 0xEF]      # the keys read add up at 0x9000
        ram[0x4000:0x4000 + len(code)] = code
        write_snapshot(z, ram, ['pc=32768', 'sp=65000', 'i=63'], ['iff=1', 'im=1'])
        t = listing(z, '0x8000-0x8009').split('\n')
        assert [x.split('  ')[0] for x in t] == ['8000', '8001', '8002', '8004', '8006', '8007'] and t[5].endswith('LD A,(36864)'), t
        m, frames = Machine(z), []
        for i in range(90):
            frames.append(m.frame(frozenset(['SPACE'] if i % 7 < 3 else [])))
        with open(z, 'rb') as f:
            rzxmod.write_rzx(os.path.join(d, 'whole.rzx'), [(f.read(), frames)])
        whole, short = os.path.join(d, 'whole.rzx'), os.path.join(d, 'short.rzx')

        def after(p, stop):
            return rzxmod._replay(p, stop=stop)[0].simulator.memory[0x9000]
        for lo, hi in ((0, 40), (30, 75)):
            n = cut_frames(whole, lo, hi, short)
            assert n == hi - lo and rzxmod.frame_count(short) == n, (n, lo, hi)
            assert after(short, n) == after(whole, hi), (lo, hi, after(short, n), after(whole, hi))
        assert after(whole, 75) != after(whole, 45), 'planted: a cut that starts at the wrong frame would not show'
        for bad in ((5, 5), (9, 2)):
            try:
                cut_frames(whole, *bad, short)
            except ValueError:
                continue
            raise AssertionError('frames %r accepted' % (bad,))
    print('quicklook: selfcheck OK (a listing; two cuts that end in the same state as the whole recording)')


if __name__ == '__main__':
    selfcheck() if '--selfcheck' in sys.argv else sys.exit(__doc__)
