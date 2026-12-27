"""A finished 128K build run from its start in the Next model, watching the game's own paging writes (nextboot.paging_trap).
In a module of its own: nextboot is part of every build, and the run needs pacerun, which no build may depend on."""
import os
import tempfile

from . import pacerun

PAGING_FRAMES = 200          # frames of the build run after its start keys, watching the game's own paging writes


def paging_run(nex, pc, keys=(), frames=PAGING_FRAMES, held_from=0, tail=True):
    """A finished 128K build run from its start in the Next model for `held_from` + `frames` interrupts (keys: a
    pacerun schedule) -> ([(why, value, PC)] the paging writes that act differently on a Next than on a 128K, None or
    why the run stopped early: a build that paged wrongly may then run off)."""
    try:
        sim, st = pacerun.converted_sim(nex, pc, tail)
        st['traps'] = []                                    # the build's own start-up writes the exact ports
    except (ValueError, RuntimeError, KeyError) as e:
        return [], str(e)[:80]
    try:
        pacerun.run(sim, held_from + frames, keys=keys, st=st)
    except Exception as e:                                  # noqa: BLE001 - the traps seen up to here count
        return st['traps'], str(e)[:80]
    return st['traps'], None


def paging_line(traps):
    """paging_run's result in one line: each kind once, with its count and first place."""
    got = {}
    for why, value, pc in traps:
        got.setdefault(why, [0, value, pc])[0] += 1
    return '; '.join('%s (%d writes, first value 0x%02X%s)' % (w, n, v, '' if pc is None else ' at 0x%04X' % pc)
                     for w, (n, v, pc) in sorted(got.items()))


def selfcheck():
    """paging_run on two made-up programs: the trap (OUT (0xFD),A, A = 0x13) is reported, its cure (0x7FFD) not.
    -> failures"""
    def nex_of(body):
        hdr = bytearray(512)
        hdr[0:8] = b'NextV1.2'
        hdr[12:16] = bytes((0xF0, 0xBF, 0x00, 0xC0))             # SP 0xBFF0, PC 0xC000
        hdr[18 + 10] = 1
        hdr[139] = 10
        fd, path = tempfile.mkstemp(suffix='.nex')
        os.write(fd, bytes(hdr) + body + bytes(16384 - len(body)))
        os.close(fd)
        return path
    bad = []
    for code, trap in (('3E13D3FD18FE', True), ('01FD7F3E13ED7918FE', False)):
        nex = nex_of(bytes.fromhex(code))
        try:
            got, stopped = paging_run(nex, 0xC000, frames=2, tail=False)
        finally:
            os.remove(nex)
        if bool(got) != trap:
            bad.append('paging_run of %s: %s (%s)' % (code, got, stopped))
    return bad
