"""Development-only commands of `nexclash.py`: record (the search recorder; --classic the first recorder), inspect, scan,
isr, cost, beam, preview, load (any file type -> a start state). They analyse a snapshot or write a recording or a start state; none makes
or verifies a .nex.

Not a dependency of any game's evidence (records.py DEV_ONLY says so and selftest --tools checks it): a change here
never makes a game due. The build and verify commands are in buildcore.py. Keep them apart: nothing in buildcore.py or
in a game's import closure may import this file or the modules it calls (search, screentext, survey, kb, gate, preview,
snapinfo, memscan, isrinfo, drawcost, beamlog, tape2snap, startstate)."""
import os
import sys

from nexclash import buildcore

COMMANDS = ('record', 'inspect', 'scan', 'isr', 'cost', 'beam', 'preview', 'load', 'dis', 'cut')


def is_search(argv):
    """`record` without --classic: the search recorder, which has its own options (nexclash/search.py)."""
    return argv[:1] == ['record'] and '--classic' not in argv[1:]


def run_search(argv):
    from nexclash import search
    return search.main(argv[1:], prog='nexclash.py record')


def add_parser(sub, cmd):
    """Add the argument parser of one development command to the launcher's subparsers."""
    if cmd == 'record':
        p = sub.add_parser('record'); p.add_argument('z80'); p.add_argument('-o', '--output'); buildcore.rec_args(p)
        p.add_argument('--classic', action='store_true', help='the first recorder (see the module docstring)')
        p.add_argument('--waits', action='store_true', help="count the ULA's waits (a game timed by the floating bus: Arkanoid)")
        return
    p = sub.add_parser(cmd); p.add_argument('z80')
    if cmd == 'inspect':
        return
    if cmd == 'load':
        from nexclash import startstate
        return startstate.add_args(p)
    if cmd == 'dis':
        p.add_argument('at', help='address, or LO-HI (hex with 0x, or decimal); bankN:0xC000 for another 128K bank')
        p.add_argument('-n', type=int, default=24, help='instructions (default 24)')
        p.add_argument('--stop', type=int, help='with --rzx: after this many frames')
        return p.add_argument('--rzx', help='the memory after --stop frames of this recording instead of the snapshot\'s')
    if cmd == 'cut':
        p.add_argument('frames', help='A-B: frames A up to B from their own start state (0-1500 = the first 1,500)')
        return p.add_argument('-o', '--out', required=True, help='the short recording (.rzx)')
    p.add_argument('--rzx', action='append', help='recording(s) to play (default: free run)')
    p.add_argument('--frames', type=int, help='free run: frames (default 500)')
    p.add_argument('--keys', help='free run: key schedule, e.g. "5-14:SPACE; 30-:N" (K:LEFT... = Kempston)')
    p.add_argument('--stop', type=int, help='RZX: stop after N frames')
    if cmd == 'scan':
        p.add_argument('--range', action='append', help='LO-HI or bankN:0xC000-0xFFFF (repeatable)')
        p.add_argument('--after', type=lambda v: int(v, 0), help='count only once PC reaches this address')
        p.add_argument('--writers', action='store_true', help='per --range: the instructions that write / read it, with counts')
    if cmd == 'beam':
        from nexclash import beamlog
        beamlog.add_args(p)
    if cmd == 'cost':
        p.add_argument('--at', type=lambda v: int(v, 0), required=True, help='routine entry address')
        p.add_argument('--group', choices=['A', 'BC', 'DE', 'HL', 'IX', 'IY'], help='break down by register at entry')
    if cmd == 'preview':
        p.add_argument('--at', help='frames to show, e.g. 100,600,1200 (default: 8 evenly spaced)')
        p.add_argument('--every', type=int, help='a shot every N frames (max 24)')
        p.add_argument('--plot', action='append', type=lambda v: int(v, 0), help='plot routine entry: colour what it draws, per caller (repeatable)')
        p.add_argument('--buffer', help='back buffer ADDR:STRIDE:LINES (e.g. 0x5B00:32:128) drawn next to the screen')
        p.add_argument('-o', '--out', default='preview.png', help='contact sheet (PNG)')


def do_record(a, z80, out):
    """`record --classic`: the first recorder, as `auto` records (buildcore.do_record)."""
    from nexclash import machine
    machine.WAITS = a.waits
    return buildcore.do_record(a, z80, out)


def run(a):
    """Run one parsed development command -> the exit status (None = 0)."""
    if a.cmd == 'load':
        from nexclash import startstate
        return startstate.run(a)
    if a.cmd == 'dis':
        from nexclash import quicklook
        return print(quicklook.listing(a.z80, a.at, a.n, a.rzx, a.stop))
    if a.cmd == 'cut':
        from nexclash import quicklook
        lo, hi = (int(x) for x in a.frames.split('-'))
        n = quicklook.cut_frames(a.z80, lo, hi, a.out)
        return print('%s: %d frames (%d-%d of %s), with its own start state' % (a.out, n, lo, lo + n - 1, os.path.basename(a.z80)))
    if a.cmd == 'inspect':
        from nexclash import snapinfo
        print(snapinfo.report(a.z80))
    elif a.cmd == 'scan':
        from nexclash import memscan
        try:
            print(memscan.scan(a.z80, a.rzx, a.frames, a.keys, a.range, a.stop, a.after, a.writers)[0])
        except ValueError as e:                         # a bad --range: say which forms work, no traceback
            print('scan: %s' % e)
            return 2
    elif a.cmd == 'isr':
        from nexclash import isrinfo
        print(isrinfo.isr(a.z80, a.rzx, a.frames, a.keys, a.stop)[0])
    elif a.cmd == 'cost':
        from nexclash import drawcost
        print(drawcost.cost(a.z80, a.at, a.rzx, a.frames, a.keys, a.stop, a.group)[0])
    elif a.cmd == 'beam':
        from nexclash import beamlog
        return beamlog.main(a)
    elif a.cmd == 'preview':
        from nexclash import preview
        buf = tuple(int(x, 0) for x in a.buffer.split(':')) if a.buffer else None
        at = [int(x) for x in a.at.split(',')] if a.at else None
        print(preview.preview(a.z80, a.rzx, a.out, at, a.every, a.plot, buf, a.frames, a.keys, a.stop)[0])
    elif a.cmd == 'record':
        out = a.output or os.path.splitext(a.z80)[0] + '_auto.rzx'
        print(do_record(a, a.z80, out))
