"""Gate: the two cheap first questions about a new game, answered in seconds (PLAYBOOK stage 0, before the survey).

    python -m nexclash.gate GAME.z80 [--rzx R] [--stop N] [--frames N --keys K] [-o OUT.json]

  1. Do figures move? The survey's own `figure_activity` verdict over the pixel-write counts of each frame.
  2. Does code in RAM (PC >= 0x4000) write pixel bytes, i.e. is there a plotter to find at all? A game whose pixels are
     written only by the ROM (PRINT / PLOT / DRAW) has none.
`gate.no_moving_figures` and `gate.no_ram_plotter` are the two rejection signs; `gate.pass` is true when neither shows.
A first filter, not a replacement for the survey: it names writing INSTRUCTIONS (top_writer_pcs), not routine entries, and has no
call stack, memory scan, interrupt or conversion step. 'unclear' passes (a recording that waits at a menu looks the same: the
survey's caution applies unchanged). Same replay driver and display-write rule as the survey's PlotTracker (bank 7 shadow screen
included), but one write hook only: no per-instruction or read hook, so it runs the replay in a fraction of the survey's time and
also runs under PyPy (it imports no engine module). Output: one JSON object on stdout (and in -o), one summary line on stderr.
Unsupported hardware / unreadable snapshot: the survey's one-line result and exit status 2. A replay that desyncs or ends early
gives SkoolKit's warning on stderr (as in the survey) and `cut_short: true`.
"""
import argparse
import collections
import json
import os
import sys

from .survey import LOAD_HINT, figure_activity, hardware_name, tape_advice


class Gate:
    """simrun hooks: pixel-byte writes per frame, and by writing instruction when the code is in RAM."""

    def __init__(self):
        self.write_filter = set(range(0x4000, 0x5800)) | set(range(0xC000, 0xD800))   # bitmap; 128K shadow screen seen at 0xC000
        self.normal_shown = False                  # the normal screen (bank 5) has been the displayed one
        self.frame = 0
        self.pixframe = collections.Counter()      # frame -> pixel bytes written
        self.ram = collections.Counter()           # writing instruction (RAM) -> pixel bytes
        self.rom = 0                               # pixel bytes written by ROM code

    def on_frame(self, n):
        self.frame = n

    def on_write(self, a, v, pc, mem):
        o = getattr(mem, 'o7ffd', 0)
        if not o & 8:
            self.normal_shown = True
        if a >= 0xC000:
            if o & 7 != 7:
                return
        elif not self.normal_shown:                # the game shows bank 7 and has never shown bank 5: its own RAM, as in the survey
            return
        self.pixframe[self.frame] += 1
        if pc >= 0x4000:
            self.ram[pc] += 1
        else:
            self.rom += 1


def refusal(z80):
    """-> (outcome, mode) when the snapshot cannot be analysed (the survey's wording), else None."""
    from skoolkit.snapshot import Snapshot, SnapshotError
    from .recstore import not_supported
    known = not_supported(z80)
    if known:
        return known, 'known-bad-dump'
    other = tape_advice(z80)
    if other:
        return 'not supported: ' + other, 'not-a-snapshot'
    try:
        s = Snapshot.get(z80)
    except SnapshotError as e:
        return ('not supported: unreadable snapshot (%s); if it came out of a recording (rzx extract) the embedded '
                'snapshot is cut short: ask for the game\'s own snapshot or a new recording' % e, 'unreadable-snapshot')
    if getattr(s, 'machine', '') is None:
        return ('not supported: %s snapshot: the toolkit simulates 48K, 128K and +2 only (no Pentagon timing, '
                'no +2A / +3 1FFD paging), so nothing is replayed or converted. Take the snapshot on a 48K or 128K '
                'setting in the emulator and record again' % hardware_name(s) + LOAD_HINT, 'unsupported-hardware')
    return None


def gate(z80, rzx=None, stop=None, frames=None, keys=None):
    """-> the result dict (mode 'gate', or a refusal's mode with `outcome`)."""
    name = os.path.splitext(os.path.basename(z80))[0]
    bad = refusal(z80)
    if bad:
        return {'game': name, 'mode': bad[1], 'outcome': bad[0]}
    from .simrun import run
    g = Gate()
    n = run(z80, [rzx] if rzx else None, g, frames=frames, keys=keys, stop=stop)
    cut = False
    if rzx:
        from skoolkit.rzxplay import parse_rzx
        blocks = parse_rzx(rzx)
        nfr = sum(int.from_bytes(b.data[5:9], 'little') for b in blocks if b.data[0] == 0x80)
        want = min(stop or nfr, nfr)
        idle = sum(1 for b in blocks if hasattr(b.obj, 'frames') for f in b.obj.frames[:stop or None] if f.fetch_counter <= 0)
        cut = n < want - idle                      # idle frames are skipped by the replay, not a cut-short run
    fa = figure_activity(g.pixframe, n)
    ram, top = sum(g.ram.values()), g.ram.most_common(3)
    signs = {'no_moving_figures': fa['verdict'] == 'none seen', 'no_ram_plotter': ram == 0}
    return {'game': name, 'mode': 'gate', 'frames': n, 'cut_short': cut, 'figures': fa,
            'ram_pixel_writes': ram, 'rom_pixel_writes': g.rom, 'ram_routine_writes_pixels': ram > 0,
            'top_writer_pcs': [[pc, c] for pc, c in top],
            'gate': dict(signs, **{'pass': not any(signs.values())}),
            'note': 'gate only, first %d frames: run the survey next; its GATE line over more frames decides' % n}


def summary(r):
    if r['mode'] != 'gate':
        return 'gate: %s' % r['outcome']
    f, s = r['figures'], r['gate']
    top = ', '.join('0x%04X x%d' % (pc, c) for pc, c in r['top_writer_pcs']) or 'none'
    return ('gate: %s - figures %s (live %.0f%%, longest still %d s of %d s), RAM pixel writes %d, ROM %d, top writers %s, '
            '%d frames%s%s' % ('PASS' if s['pass'] else 'REJECT ' + ' + '.join(k for k in ('no_moving_figures', 'no_ram_plotter') if s[k]),
                               f['verdict'], 100 * f['live'], f['still'], f['seconds'], r['ram_pixel_writes'],
                               r['rom_pixel_writes'], top, r['frames'], ' (replay cut short)' if r['cut_short'] else '',
                               ' [%s]' % r['note'] if s['pass'] else ''))


def _put(path, data):
    with open(path, 'wb') as f:
        f.write(data)


def selfcheck():
    """Made-up 48K snapshot and recording (no game data): a loop writing pixel bytes passes; a loop that writes nothing is
    rejected on both signs; a Pentagon header is the survey's one-line refusal. -> failures."""
    import tempfile
    from . import rzx as RZ
    bad = []

    def z80(code, hw=None):
        h = bytearray(30)
        h[7] = 0x80                                     # v1 header: PC 0x8000, uncompressed 48K
        b = bytearray(49152)
        b[0x4000:0x4000 + len(code)] = code
        if hw is None:
            return bytes(h) + bytes(b)
        h = bytearray(32 + 54)
        h[30:32] = (54).to_bytes(2, 'little')
        h[32:34] = (0x8000).to_bytes(2, 'little')
        h[34] = hw
        return bytes(h) + b''.join(b'\xff\xff' + bytes([3 + k]) + bytes(16384) for k in range(8))
    plot = bytes([0x21, 0, 0x40, 0x06, 0x40, 0x34, 0x23, 0x10, 0xFC, 0x18, 0xF5])   # LD HL,4000: 64 x (INC (HL), INC HL): JR
    idle = bytes([0x18, 0xFE])                                                       # JR $
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        want = {'plot': (plot, True, False), 'idle': (idle, False, True)}
        for k, (code, ok_pass, none_seen) in want.items():
            zp, rp = os.path.join(d, k + '.z80'), os.path.join(d, k + '.rzx')
            _put(zp, z80(code))
            RZ.write_rzx(rp, [(z80(code), [(3000, [])] * 1100)])
            r = gate(zp, rp, stop=1000)
            g = r.get('gate', {})
            if (r.get('mode') != 'gate' or g.get('pass') is not ok_pass or g.get('no_moving_figures') is not none_seen or
                    g.get('no_ram_plotter') is not (not ok_pass) or r['ram_routine_writes_pixels'] is not ok_pass or
                    r['rom_pixel_writes'] or r['cut_short'] or (ok_pass and not r['top_writer_pcs']) or
                    (ok_pass and r['figures']['verdict'] != 'likely') or ('PASS' in summary(r)) is not ok_pass):
                bad.append('%s: %s' % (k, r))
        zp = os.path.join(d, 'pent.z80')
        _put(zp, z80(plot, hw=9))
        r = gate(zp)
        if r.get('mode') != 'unsupported-hardware' or not r['outcome'].startswith('not supported: Pentagon 128'):
            bad.append('pentagon: %s' % r)
        zp = os.path.join(d, 'disk.scl')
        _put(zp, b'SINCLAIR' + bytes(20))
        r = gate(zp)
        if r.get('mode') != 'not-a-snapshot' or 'nexclash.py load' not in r['outcome']:
            bad.append('a disk given as the snapshot: %s' % r)
    return bad


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('z80')
    ap.add_argument('--rzx', help='recording; none = a free run')
    ap.add_argument('--stop', type=int, default=5000, help='RZX: stop after N frames (default 5000, as the survey runs)')
    ap.add_argument('--frames', type=int, help='free run: frames (default 500)')
    ap.add_argument('--keys', help='free run: key schedule, e.g. "5-14:SPACE; 30-:N"')
    ap.add_argument('-o', '--out', help='also write the JSON here')
    a = ap.parse_args(argv)
    r = gate(a.z80, a.rzx, a.stop, a.frames, a.keys)
    text = json.dumps(r, indent=1)
    if a.out:
        open(a.out, 'w').write(text + '\n')
    print(text)
    print(summary(r), file=sys.stderr)
    return 2 if r['mode'] != 'gate' else 0


if __name__ == '__main__':
    sys.exit(main())
