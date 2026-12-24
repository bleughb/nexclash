"""Any Spectrum file -> a start state the toolkit runs. `python nexclash.py load FILE [-o GAME.z80] [--member NAME] [--program NAME] [--machine 48|128]`.

What the file is comes from nexclash/formats.py (by content). Then, by type:
- .z80 .sna .szx of a 48K / 128K / +2   ready as it is (from an archive: written out byte for byte)
- the same made on a +2A / +3 / Pentagon   nexclash/foreign.py runs it: proved to be a plain 128K state, or refused with the reason
- .sp, .slt   the snapshot in it; an .slt's levels are NOT in the state (the game asks an emulator for them as it is played)
- .rzx   its start state, and the recording itself when it had to be relabelled (GAME.rzx beside GAME.z80)
- tapes   nexclash/tape2snap.py loads them; its outcome states and warnings apply unchanged. A program that measures the beam once as it
  starts gives its state at the loader's USR call ("start" in OUT.load.json), or a WARNING when that call cannot be proven
- disks, cartridges   a snapshot saved on it, or its own BASIC loader run with the files handed to it (nexclash/disks.py, diskboot.py): no disk
  ROM is needed; protected disks, +3DOS calls and a game's own sector code are refused by name
- .zip .gz   the game inside; more than one candidate is a question (--member), never a pick
Anything else is refused with the reason. Output: OUT.z80 (or the file's own snapshot type) and OUT.load.json: what the file was (type,
SHA-256), the route, the level of proof, what was not checked, warnings. Exit status: 0 a start state to use, 3 written but look at it
first (a warning says why), 1 refused: nothing written, 2 a question (which member)."""
import argparse
import hashlib
import json
import os
import sys

from . import formats as F
from . import foreign

TOOL = 'python nexclash.py load'
OK, REFUSED, ASK, LOOK = 0, 1, 2, 3
SIDE = '.load.json'


class Ask(Exception):
    """More than one game in the file: the names, and the option that picks one."""


def _candidates(kind, data, name):
    """The members of a container that hold a game, best type first: [(rank, name, kind, bytes)]."""
    out = []
    for n, b in F.members(kind, data, name):
        try:
            k = F.identify(b, n)
        except F.FormatError:
            continue
        for rank, kinds in enumerate((F.SNAPSHOTS, F.TAPES, F.DISKS, ('rzx',), F.CONTAINERS)):
            if k in kinds:
                out.append((rank, n, k, b))
    return sorted(out, key=lambda c: (c[0], c[1]))


def open_file(path, member=None):
    """-> (kind, bytes, inner name or None): the file, or the one game inside it. Ask when there is more than one."""
    data = F.read_file(path)
    kind = F.identify(data, path)
    name, inner = path, None
    for _ in range(3):                                  # an archive in an archive (.zip.gz); no deeper
        if kind not in F.CONTAINERS:
            if member and inner is None:
                raise F.FormatError('--member: %s is not an archive' % os.path.basename(path))
            return kind, data, inner
        cand = _candidates(kind, data, name)
        if member:
            cand = [c for c in cand if c[1] == member or os.path.basename(c[1]) == member]
            member = None if cand else member
        if not cand:
            raise F.FormatError('%s holds no Spectrum file%s' % (os.path.basename(path), ' named %s' % member if member else ' this toolkit knows'))
        best = [c for c in cand if c[0] == cand[0][0]]
        if len(best) > 1:
            raise Ask([c[1] for c in best])
        _, name, kind, data = cand[0]
        inner = name
    raise F.FormatError('%s: archives inside archives' % os.path.basename(path))


def _state(kind, data, r):
    """A snapshot's bytes -> (extension, bytes) the toolkit runs; r (the result) gets the level, warnings and why."""
    F.check_snapshot(kind, data)
    m = F.made_on(kind, data)
    r['made_on'] = m['machine']
    if kind == 'slt':
        data, levels, _ = F.slt_split(data)
        if levels:
            r['warnings'].append('%d level(s) stand behind the snapshot: the game asks the emulator for them as it is played (levels %s). They '
                                 'are NOT in the start state: only what the snapshot holds can be converted' % (
                                     len(levels), ', '.join(str(k) for k in sorted(levels)[:12])))
        kind = 'z80'
    if not m['modelled']:
        p = foreign.prove(kind, data)
        r.update(level=p['level'], timing=p['timing'])
        if not p['ok']:
            r['why'] = 'made on a %s, and it cannot be shown to run on a 128K: %s' % (m['machine'], '; '.join(p['why']))
            return None
        r['warnings_ok'].append('made on a %s, runs as a 128K state (%s); not the same: %s' % (m['machine'], p['level'], p['timing']))
        if p['weak']:
            r['warnings'].append('it pages memory, and only a recording can show that it never uses what a 128K lacks: give one (init --rzx)')
        data = p['data']
    if kind == 'sp':
        data, kind = F.sp_state(data).z80(), 'z80'
    return kind, data


def _resets(path):
    """The state run for 5 s without keys: does the machine reset (ROM address 0 run)? A damaged or badly altered state does."""
    from .machine import Machine
    m = Machine(path)
    for f in range(250):
        m.frame()
        if 0 in m.cov:
            return 'the machine resets %d frame(s) into it: a damaged or altered copy' % (f + 1)
    return None


def _recording(data, r, base):
    """An .rzx -> its start state (extension, bytes); a foreign one is written relabelled beside it (r['rzx'])."""
    states = F.rzx_snapshots(data)
    if not states:
        r['why'] = 'the recording holds no start state: give the snapshot it was made from'
        return None
    kind, body = states[0][:2]
    r['made_on'] = F.made_on(kind, body)['machine']
    if all(F.made_on(k, d)['modelled'] for k, d, _, _ in states):
        F.check_snapshot(kind, body)
        return kind, body
    p = foreign.prove('rzx', data)
    r.update(level=p['level'], timing=p['timing'])
    if not p['ok']:
        r['why'] = 'recorded on a %s, and it cannot be shown to run on a 128K: %s' % (r['made_on'], '; '.join(p['why']))
        return None
    with open(base + '.rzx', 'wb') as f:
        f.write(p['data'])
    r['rzx'] = base + '.rzx'
    r['warnings_ok'].append('recorded on a %s, plays as a 128K recording (%s); not the same: %s' % (r['made_on'], p['level'], p['timing']))
    return F.rzx_snapshots(p['data'])[0][:2]


def _disk(kind, data, r, path, program, machine):
    """A disk or cartridge image -> (extension, bytes): the snapshot saved on it, else its own loader run (nexclash/diskboot.py)."""
    from . import diskboot, disks
    if kind == 'hobeta' and not r['inner']:             # its set: the other TR-DOS files beside it
        here, parts = os.path.dirname(os.path.abspath(path)), [data]
        for n in sorted(os.listdir(here)):
            p = os.path.join(here, n)
            if '.$' in n[-4:] and os.path.isfile(p) and not os.path.samefile(p, path) and os.path.getsize(p) < 70000 and len(parts) < 40:
                b = F.read_file(p)
                if F.hobeta_ok(b):
                    parts.append(b)
        disk = disks.hobeta_set(parts)
    else:
        disk = disks.read(kind, data)
    r['warnings_ok'] += disk.odd[:4]
    if disk.states and not program or program and any(n.decode('latin-1') == program for n, _ in disk.states):
        got = [(n.decode('latin-1'), s) for n, s in disk.states if not program or n.decode('latin-1') == program]
        if len(got) > 1:
            raise Ask([n for n, _ in got], '--program')
        r.update(made_on=got[0][1].machine, level='the snapshot "%s" saved on the disk' % got[0][0])
        return 'z80', got[0][1].z80()
    a, names = diskboot.start(disk, program, machine)
    if names:
        raise Ask(names, '--program')
    r.update(made_on=a['machine'], level='its own loader run, %s (%s): %s; then %s (%s)' % (
        disk.system, a['how'], ', '.join(a['asked'][:8]) + (' ...' if len(a['asked']) > 8 else ''), a['state'], a['detail']))
    if a['data'] is None:
        r['why'] = 'the loader on this %s disk could not be followed: %s' % (disk.system, a['stop'] or a['state'] + ', ' + a['detail'])
        return None
    if a['state'] != 'RUNNING':
        from .tape2snap import ADVICE
        r['warnings'].append('%s: %s' % (a['state'], ADVICE.get(a['state'], '')))
    if a['later']:
        r['warnings'].append('it loads from the disk as it is played (level-overlay; asked for %s with keys pressed): the state holds only what was '
                             'loaded by then' % ', '.join(a['later'][:6]))
    if a['stop']:
        r['warnings'].append('played on, it stopped: %s' % a['stop'])
    text = ' '.join(a['asked'] + a['later'])
    left = [f.shown() for f in disk.files if f.kind == diskboot.CODE and f.shown() not in text] if 'sectors' not in text else []
    if left:
        r['warnings_ok'].append('%d CODE file(s) on the disk were never loaded: %s' % (len(left), ', '.join(left[:6])))
    if disk.system == 'TR-DOS' and a['machine'] == '128K':
        r['timing'] = 'many TR-DOS games were written on a Pentagon (%s): the pace here is the 128K\'s' % foreign.TIMING['P']
        r['warnings_ok'].append(r['timing'])
    r['warnings_ok'].append('disk-derived start state: first-round input, not proof of the full game')
    return 'z80', a['data']


def _tape(kind, data, r, base, machine):
    """A tape -> the .z80 nexclash/tape2snap.py writes at base + '.z80' (r['status'] from its outcome)."""
    from . import tape2snap as T
    T.check_skoolkit()
    tmp = base + '.load.' + kind
    with open(tmp, 'wb') as f:
        f.write(data)
    try:
        info = T.convert(tmp, base + '.z80', {'48K': '48', '128K': '128'}.get(machine, machine))
    finally:
        os.remove(tmp)
    r.update(made_on=info['machine'], level='simulated load: %s (%s)' % (info['outcome'], info['detail']))
    if not info['z80']:
        r['why'] = 'the tape did not load: %s: %s' % (info['outcome'], info['detail'])
        return
    r['snapshot'], r['status'] = base + '.z80', OK
    r['warnings_ok'] += info['tape_notes']
    more = info['tape_remaining']['more']
    if info['outcome'] not in T.GOOD:
        r['status'] = LOOK
        r['warnings'].append('%s: %s' % (info['outcome'], T.ADVICE.get(info['outcome'], '')))
    if more:
        r['status'] = LOOK
        r['warnings'].append('tape is left after this point (%s): the state is where the load stopped, later parts are not in it' % more)
    if info.get('start'):                               # a one-time beam measurement: a warning, but the state is as good as it was
        r['start'] = info['start']
        r['warnings_ok' if info['start']['taken_at'] == 'entry' else 'warnings'].append(info['start']['text'])
    r['warnings_ok'].append(T.LABEL)


def load(path, out=None, member=None, machine='auto', program=None):
    """-> the result dict: status (OK / REFUSED / ASK / LOOK), snapshot and rzx (paths written, or the file itself when it is ready as it
    is), kind, inner, made_on, level, timing, why (refused), warnings (look first), warnings_ok (for the record), sha256."""
    r = {'status': REFUSED, 'file': os.path.basename(path), 'kind': None, 'inner': None, 'made_on': None, 'level': None, 'timing': '',
         'snapshot': None, 'rzx': None, 'why': '', 'warnings': [], 'warnings_ok': []}
    base = os.path.splitext(out or os.path.splitext(os.path.basename(path))[0] + '.z80')[0]
    try:
        r['sha256'] = hashlib.sha256(F.read_file(path)).hexdigest()
        kind, data, r['inner'] = open_file(path, member)
        r['kind'] = kind
        if kind == 'wav':
            r['why'] = '%s is not read here: load it in an emulator and save a .z80 once the game runs' % F.WHAT[kind]
            return r
        if kind in F.NATIVE and not r['inner'] and F.advice(path) is None and F.made_on(kind, data)['modelled']:
            F.check_snapshot(kind, data)
            r.update(status=OK, snapshot=path, made_on=F.made_on(kind, data)['machine'], level='ready as it is')
            return r
        for ext in ('.z80', '.sna', '.szx', '.rzx', SIDE):
            if os.path.exists(base + ext) and os.path.samefile(base + ext, path):
                r['why'] = 'the output %s would overwrite the file itself: give another name with -o' % os.path.basename(base + ext)
                return r
        os.makedirs(os.path.dirname(os.path.abspath(base)), exist_ok=True)
        for ext in ('.z80', '.rzx', SIDE):              # an earlier run's files under this name never stand for this one
            if os.path.exists(base + ext) and os.path.exists(base + SIDE):
                os.remove(base + ext) if ext != SIDE else None
        if kind in F.TAPES:
            _tape(kind, data, r, base, machine)
        else:
            got = (_recording(data, r, base) if kind == 'rzx' else _disk(kind, data, r, path, program, machine) if kind in F.DISKS
                   else _state(kind, data, r))
            if got:
                r['snapshot'] = base + '.' + got[0]
                with open(r['snapshot'], 'wb') as f:
                    f.write(got[1])
                why = _resets(r['snapshot'])
                if why:
                    r['warnings'].append(why)
                r['status'] = LOOK if r['warnings'] else OK
                r['level'] = r['level'] or 'the state in the file'
        if r['snapshot']:
            side = {k: v for k, v in r.items() if k not in ('status', 'why')}
            side.update(tool=TOOL, snapshot=os.path.basename(r['snapshot']), rzx=r['rzx'] and os.path.basename(r['rzx']), usable=r['status'] == OK)
            with open(base + SIDE, 'w', encoding='utf-8') as f:
                json.dump(side, f, indent=1)
                f.write('\n')
    except Ask as e:
        opt = (e.args + ('--member',))[1]
        r.update(status=ASK, names=e.args[0], why='%d games in it: name one with %s: %s' % (len(e.args[0]), opt, ' | '.join(e.args[0][:20])))
    except (F.FormatError, OSError) as e:
        r['why'] = str(e)
    return r


def lines(r):
    """What the user reads."""
    what = F.WHAT.get(r['kind'], 'unknown') + (', %s in it' % r['inner'] if r['inner'] else '')
    if r['status'] in (REFUSED, ASK):
        return ['load: %s: %s' % (r['file'], r['why'])]
    out = ['load: %s (%s, made on %s): %s' % (r['file'], what, r['made_on'], r['level']), 'start state: %s' % r['snapshot']]
    if r['rzx']:
        out.append('recording  : %s (use this one, not the original)' % r['rzx'])
    return out + ['NOTE: ' + w for w in r['warnings_ok']] + ['WARNING: ' + w for w in r['warnings']]


def add_args(p):
    p.add_argument('-o', '--output', help='the start state to write (default: the file\'s name with .z80, in this folder)')
    p.add_argument('--member', help='the game to take from an archive that holds several')
    p.add_argument('--program', help='the program (or saved snapshot) to start from a disk that holds several')
    p.add_argument('--machine', default='auto', choices=('auto', '48', '128'), help='tapes and disks: the machine to load on (default: by content)')


def run(a):
    r = load(a.z80, a.output, a.member, a.machine, a.program)
    print('\n'.join(lines(r)))
    return r['status']


def main(argv=None):
    p = argparse.ArgumentParser(prog='python -m nexclash.startstate', description=__doc__.split('\n')[0])
    p.add_argument('z80', metavar='FILE')
    add_args(p)
    return run(p.parse_args(argv))


def selfcheck():
    """Made-up files through load(): each type ends as a state SkoolKit reads with the code in it, an archive of two games is a
    question, a disk, junk and a foreign state that pages by 0x1FFD are refused with nothing written. -> failures"""
    import io
    import tempfile
    import zipfile
    from skoolkit.snapshot import Snapshot
    from .diskboot import made_loader, made_scl
    from .tape2snap import CODE, _tape as made_tape
    bad = []
    z48, plus3 = F.made_z80(CODE), F.made_z80(CODE, 7, 0x10, 4)

    def zipped(*members):
        b = io.BytesIO()
        with zipfile.ZipFile(b, 'w') as z:
            for n, d in members:
                z.writestr(n, d)
        return b.getvalue()
    slt = F.made_z80(CODE, 4) + b'\0\0\0SLT' + b'\1\0\2\0\3\0\0\0' + b'\0\0' + b'abc'
    fdi = b'FDI' + bytes(60)
    cases = [('plain.z80', z48, OK, '48K'), ('zip.zip', zipped(('g.z80', z48), ('read.me', b'hi')), OK, '48K'),
             ('two.zip', zipped(('a.z80', z48), ('b.z80', z48)), ASK, None), ('snap+tape.zip', zipped(('a.tap', made_tape(CODE)), ('b.z80', z48)), OK, '48K'),
             ('plus3.z80', plus3, OK, '128K'), ('paged.z80', F.made_z80(bytes.fromhex('F301FD1F3E04ED7918FE'), 7, 0x10, 4), REFUSED, None),
             ('levels.slt', slt, LOOK, '128K'), ('named.sna', z48, OK, '48K'), ('tape.tap', made_tape(CODE), OK, '48K'),
             ('reset.zip', zipped(('g.z80', F.made_z80(b'\xc7'))), LOOK, None),
             ('disk.fdi', fdi, REFUSED, None), ('disk.scl', made_scl([made_loader(), ('game', b'C', 0x8000, CODE)]), OK, '48K'),
             ('junk.bin', b'junk', REFUSED, None), ('cut.zip', zipped(('g.z80', z48))[:-9], REFUSED, None)]
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        for n, d, want, mach in cases:
            p, o = os.path.join(t, n), os.path.join(t, 'out', n.replace('.', '_') + '.z80')
            with open(p, 'wb') as f:
                f.write(d)
            r = load(p, o)
            wrote = os.path.exists(o)
            if r['status'] != want or (want in (OK, LOOK)) is not bool(r['snapshot']) or (want in (REFUSED, ASK) and (wrote or not r['why'])):
                bad.append('%s: %s %s' % (n, r['status'], r['why'] or r['warnings']))
                continue
            if mach:
                s = Snapshot.get(r['snapshot'])
                if s.machine != mach or s.ram(0)[0x4000:0x4000 + len(CODE)] != list(CODE):
                    bad.append('%s: %s, the code is not at 0x8000' % (n, s.machine))
            if open(p, 'rb').read() != d:
                bad.append('%s: the file itself was changed' % n)
        r = load(os.path.join(t, 'two.zip'), os.path.join(t, 'b.z80'), member='b.z80')
        if r['status'] != OK or r['inner'] != 'b.z80':
            bad.append('--member: %s' % r)
        adv = {n: F.advice(os.path.join(t, n)) for n in ('plain.z80', 'zip.zip', 'tape.tap', 'named.sna', 'junk.bin')}
        if adv['plain.z80'] or not all(adv[k] for k in ('zip.zip', 'tape.tap', 'named.sna', 'junk.bin')):
            bad.append('advice: %s' % adv)
        same = load(os.path.join(t, 'levels.slt'), os.path.join(t, 'levels.slt'))
        if open(os.path.join(t, 'levels.slt'), 'rb').read() != slt:
            bad.append('output named like the input: %s' % same)
    return bad


if __name__ == '__main__':
    sys.exit(main())
