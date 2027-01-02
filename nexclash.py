#!/usr/bin/env python3
"""nexclash - ZX Spectrum .z80 -> Spectrum Next .nex, with the player drawn as hardware sprites.
Copyright (C) 2026 the nexclash contributors. GPL-3.0-or-later (see LICENSE).

  python nexclash.py patch GAME.z80                     YOUR game: GAME.nxc to share (--nex: the .nex files too)
                                                        (exit 1 failed, 2 not supported yet, 3 only SD saving added, 4 no .nxc made)
  python nexclash.py new GAME.z80                       a first look only (to add a game: tools/runner.py, AGENTS.md)
  python nexclash.py contribute NAME [--report R]       zip what a session added, for upload
  python nexclash.py contribute NAME --knowledge-only   text-only zip of what a stopped game taught
  python nexclash.py contribute NAME --reference [--journal F]   also a second zip, your game files (sent only if you agree); the run journal
  python nexclash.py auto GAME.z80 [--rzx MY.rzx ...]   everything: GAME.nxc (+ .nex with --nex) + report
      a game built from its TR-DOS disk: auto GAME.trd (or .scl), or auto GAME.z80 --disk GAME.trd
      --strategy altrom|printer|slot1   patch memory (default: altrom where proven; old builds: printer/slot1)
      --allow-60hz                      keep the Next's video rate (default: 50 Hz forced, as verified)
      --altrom-fill whole|rom3          alt ROM fill (default whole; existing games: rom3 via their record pin)
      --next-rom enNextZX.rom           the Next's ROMs for the boot model + ROM path check (or $NEXCLASH_NEXT_ROM)
  python nexclash.py identify GAME.z80                  which engine (and the derived profile)
  python nexclash.py record GAME.z80 [-o OUT.rzx]       automatic (or scripted) RZX recording: the search recorder
                                                        (nexclash/search.py: -h; writes OUT.record.json, exit 3 = unproven)
      --classic                         the first recorder (nexclash/recorder.py; GAME_auto.rzx), as `auto` records
  python nexclash.py convert GAME.z80 [--rzx R]         plain .nex only (tail placement checked)
  python nexclash.py verify GAME.z80 --rzx R            differential test of the patched build
  python nexclash.py recolour GAME_sprites.nex PAINTED.png   painted colour sheet -> GAME_sprites_painted.nex
  python nexclash.py load FILE [-o GAME.z80]            another file type (.sp .slt .rzx, a tape, a disk, a .zip; a snapshot made on a
                                                        +2A / +3 / Pentagon): the start state in it, or why not
  python nexclash.py rzx info FILE | rzx merge A B -o C | rzx strip A -o B
Analysis (any game; PLAYBOOK 0b / 3 / 3b):
  python nexclash.py inspect GAME.z80                   snapshot kind: loader?, 48K/128K, ROM, IM, stack
  python nexclash.py scan GAME.z80 [--rzx R] [--range LO-HI] [--after PC]   memory read/written/run
  python nexclash.py isr GAME.z80 [--rzx R]             interrupt handler: what hooks must keep intact
  python nexclash.py cost GAME.z80 --rzx R --at ADDR [--group IX]   a routine's cost per call / frame
  python nexclash.py beam GAME.z80 [--nex BUILD] [--at A] [--write LO-HI] [--port P] [--ints]   where the beam is at each; reboots
  python nexclash.py preview GAME.z80 --rzx R [--at F,F] [--plot ADDR] [--buffer A:S:L] -o x.png   contact sheet
  python nexclash.py dis GAME.z80 0x8000 [-n 24] [--rzx R --stop N]     the instructions there (also LO-HI, bank3:0xC000)
  python nexclash.py cut REC.rzx A-B -o SHORT.rzx       frames A to B as a recording of their own (first try of a long check)
  (no --rzx: free run of the snapshot, --frames N --keys "5-14:SPACE; 30-:N"; --stop N frames)

Recording options (record and auto):
  --start "SPACE"            keys that start the game, e.g. "4 5, wait 20, 0 5"
  --script FILE              fully scripted input (see nexclash/recorder.py for the format)
  --keys Z,X,SPACE           inputs to explore with (skip input learning); K:LEFT etc. = Kempston
  --input auto|keyboard|kempston
  --frames N (kept, default 6000)  --budget N (explored, default 20000)  --seed N
Your own recordings: --rzx FILE (repeatable) are analysed and verified too; --no-record skips
the automatic one.
"""
import argparse, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, 'nexclash'))
if sys.argv[1:2] == ['deps']:                           # dependency check (tools/depcheck.py): before the SkoolKit import, it must run without it
    sys.path.insert(0, os.path.join(HERE, 'tools'))
    import depcheck
    sys.exit(depcheck.main(sys.argv[2:]))
try:
    import skoolkit  # noqa
except ImportError:
    for p in (r'C:\skoolkit-10.2', os.path.expanduser('~/skoolkit')):
        if os.path.isdir(p):
            sys.path.insert(0, p)
    try:
        import skoolkit  # noqa
    except ImportError:
        sys.exit('SkoolKit is missing. `python nexclash.py deps` lists what this checkout needs and the exact command for each '
                 '(docs/DEPENDENCIES.md); usually `python -m pip install -r requirements.txt` in a virtual environment.')

# The launcher is a table and a loop: it holds no build or verify code, which is why it is not a dependency of any
# game's evidence (nexclash/records.py ALWAYS names nexclash/buildcore.py). Commands in the order --help lists them;
# DEV is what runs from nexclash/devcli.py (development only), every other command from nexclash/buildcore.py.
ORDER = ('auto', 'patch', 'new', 'contribute', 'identify', 'record', 'convert', 'verify', 'recolour', 'rzx',
         'inspect', 'scan', 'isr', 'cost', 'beam', 'preview', 'load', 'dis', 'cut')
# Flags the launcher itself accepts (tools/doccheck.py reads this table, so docs may name them).
LAUNCHER_FLAGS = {'contribute': ('--knowledge-only', '--reference', '--journal'), 'auto': ('--disk',)}
DEV = ('record', 'inspect', 'scan', 'isr', 'cost', 'beam', 'preview', 'load', 'dis', 'cut')
# Commands that build or verify a game: a snapshot of a record marked "blocked" prints its WARN line every time.
BUILDS = ('auto', 'patch', 'new', 'convert', 'verify')


def main():
    from nexclash import buildcore, devcli
    if devcli.is_search(sys.argv[1:]):                  # the search recorder: its own options
        return devcli.run_search(sys.argv[1:])
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    for cmd in ORDER:
        (devcli if cmd in DEV else buildcore).add_parser(sub, cmd)
    sub.choices['contribute'].epilog = ('flags the launcher reads: --knowledge-only (text-only zip of what a stopped game taught), '
                                        '--reference (also a second zip, your game files: sent only if you agree), --journal FILE (add the run journal)')
    a, rest = ap.parse_known_args()
    if a.cmd == 'contribute' and rest:     # parsed here, not in buildcore.py (a change there makes every game due)
        cp = argparse.ArgumentParser(prog='nexclash.py contribute', add_help=False)
        cp.add_argument('--knowledge-only', action='store_true')
        cp.add_argument('--reference', action='store_true')
        cp.add_argument('--journal')
        cf, rest = cp.parse_known_args(rest)
        a.knowledge_only, a.reference, a.journal = cf.knowledge_only, cf.reference, cf.journal
    if a.cmd == 'auto':                       # a disk as the input (nexclash/diskset.py): here for the same reason
        dp = argparse.ArgumentParser(prog='nexclash.py auto', add_help=False)
        dp.add_argument('--disk', action='append')
        df, rest = dp.parse_known_args(rest)
        a.disk = df.disk or []
    if rest:
        ap.error('unrecognized arguments: ' + ' '.join(rest))
    buildcore.configure(a)
    if a.cmd == 'auto' and (a.disk or a.z80.lower().endswith(('.trd', '.scl'))):
        from nexclash import diskboot
        diskboot.disk_input(a)
    if a.cmd not in ('load', 'cut') and isinstance(getattr(a, 'z80', None), str):     # a tape, a disk, an archive ...: one line, not a traceback
        from nexclash.formats import advice
        other = advice(a.z80)
        if other is None and a.cmd in ('auto', 'patch', 'new'):           # before a folder or a report is made for it
            from nexclash.userflow import not_a_snapshot
            other = not_a_snapshot(a.z80)
        if other:
            sys.exit('nexclash: ' + other)
    if a.cmd in BUILDS and isinstance(getattr(a, 'z80', None), str):     # here, not in buildcore.py (no game depends on it)
        from nexclash import records
        for r in records.blocked_for_input(a.z80):  # a record marked "blocked": its reference files are missing
            print(records.blocked_line(r), flush=True)
    if a.cmd in ('auto', 'convert') and isinstance(getattr(a, 'z80', None), str):     # a warning, never a stop
        from nexclash import laterparts
        said = laterparts.player_line(a.z80, a.cmd, bool(getattr(a, 'tape', None) or getattr(a, 'disk', None)))
        if said:
            print(said, flush=True)
    if a.cmd == 'contribute':                 # its hand-back checks live in nexclash/handback.py (no record depends on it)
        from nexclash import handback
        return handback.run(a, buildcore.run)
    return (devcli if a.cmd in DEV else buildcore).run(a)


if __name__ == '__main__':
    from nexclash.machine import Refused
    try:
        stoplog = None
        if sys.argv[1:2] == ['auto'] and os.environ.get('NEXCLASH_COMMAND_LOG') != 'off':        # a failed command goes into this clone's log (tools/stoplog.py), on a game's branch
            sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tools'))
            import stoplog
        sys.exit(stoplog.logged('nexclash.py auto', stoplog.branch_game(), main) if stoplog else main())
    except Refused as e:
        sys.exit('nexclash: ' + str(e))
