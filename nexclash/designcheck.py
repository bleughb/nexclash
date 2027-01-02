"""Check a sprite design by program before anything is built.

    python -m nexclash.designcheck FOLDER/design/design.json --rzx RECORDING [--rzx MORE] [--steps quick|stage|all|rough|names,free,...] [--plant] [--out DIR]

One line a step: OK, FAULT, or CANNOT SAY (the design does not give what the step needs, or the recording never showed it: no OK).
A design that leaves out a required fact is NOT READY, whatever its steps say. The short steps come first; a FAULT in one ends the run after them (--anyway: go on). Details (STEP.txt) and pictures go to --out, else to
`check` beside the design. --plant: each step with a fault put in, which it must catch. Exit: 0 all OK, 1 a FAULT, 3 CANNOT SAY, 4 NOT READY.
How to fill in the design and what each step proves: docs/DESIGN_CHECK.md. The steps: nexclash/designsteps.py, the file: nexclash/designfile.py,
the replay: nexclash/designsim.py. Self-check: a made-up program, no game.
"""
import argparse
import ast
import glob
import hashlib
import importlib
import json
import os
import re
import sys
import tempfile
import time
import traceback
import types

import numpy as np

from . import designfile, designsim as sim, designstep_fields, designstep_holds, designstep_list, designstep_paper, designstep_plants, designstep_ready, designstep_speed, designstep_wipes, designstep_writers, designsteps, findings

QUICK = ('fields', 'names', 'sheet', 'paint', 'free', 'rom', 'constant', 'neighbours')     # minutes; one pass over the recording feeds the last four
SLOW = ('proof', 'faults', 'edges', 'exits', 'rcount', 'changes', 'colour', 'kinds', 'keys')
STAGE = QUICK + ('proof', 'faults', 'edges', 'kinds')      # what stage A1 runs, with every step in a file of its own
FIRST = ('fields', 'names', 'ready', 'compared', 'budget', 'gaps', 'sheet', 'paint', 'free', 'rom', 'constant', 'neighbours', 'release', 'tape', 'hooks', 'start', 'paging')      # minutes in all: a FAULT here ends the run before the hours of the others
MORE = ('find', 'rough')                                # not in a set: only when named
WORDS = {True: 'OK', False: 'FAULT', None: 'CANNOT SAY'}
NOTE = 'Design check'                                    # `- Design check STEP: ...` in the notes answers a CANNOT SAY
ADDRESS_FROM = '2027-01-03'                              # a run begun from this day on answers with an address and what was seen there
PLAYED = 25                                              # frames between the screens kept while "in_play" is true


def own_files():
    """Steps in files of their own: nexclash/designstep_NAME.py -> [NAME]"""
    return sorted(os.path.basename(f)[11:-3] for f in glob.glob(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'designstep_*.py'))
                  if not f.endswith(('_plants.py', '_holds.py', '_paper.py')))   # parts of proof, free


def told(text):
    print(text, flush=True)                              # a step takes minutes: each line as it comes


class Run:
    """One check of one design: what the steps see as `d`."""

    np, hx, T = np, staticmethod(designsteps.hx), staticmethod(sim.T)
    Cov, walk, replay, play = sim.Cov, staticmethod(sim.walk), staticmethod(sim.replay), staticmethod(sim.play)
    openstart, recframes, stop_at = staticmethod(sim.openstart), staticmethod(sim.recframes), staticmethod(sim.stop_at)
    phys, palette = staticmethod(designfile.spans), designfile.PALETTE

    def __init__(self, design, out, tell=told, snapshot=None):
        named = design.data.get('snapshot')              # the file a player starts from, when it is not the recording's own state
        self.start_file = snapshot or (os.path.join(design.folder, named) if named else None)
        self.conf, self.game, self.OUT, self.tell = design, design.GAME, os.path.join(out, ''), tell
        self.recs, self.results, self._cover, self._kinds, self.played, self.writers = list(design.RECS), [], {}, None, {}, {}
        self._values = None
        os.makedirs(out, exist_ok=True)

    def say(self, ok, step, text):
        self.results.append((step, ok, text))
        self.detail(step, WORDS[ok], text)
        self.tell('%-10s %s: %s' % (WORDS[ok], step, text))

    def detail(self, step, *a):
        with open(self.OUT + step + '.txt', 'a', encoding='utf-8') as f:
            print(*a, file=f)

    def cover(self, rec):
        """The marks of one whole recording (made once): (Cov, end state, frames, error)"""
        if rec not in self._cover:
            c, data = sim.Cov(), self.conf.data
            c.watch = frozenset(self.conf.HOOKS) | set(self.conf.draw_at) | ({designfile.num(data['loop'])} if 'loop' in data else set())
            c.hot = designfile.holding(self.conf, sim.openstart(rec))
            shots, keep = self.keeper()
            w = self.writers[rec] = designstep_writers.Watch(self.conf)

            def each(n, m):
                keep(n, m)
                w.tell(n, m, c)
            m, _, n, e = sim.replay(rec, c, each=each)
            self.played[rec] = shots
            self._cover[rec] = c, m, n, e
        return self._cover[rec]

    def keeper(self):
        """-> (list, each of a replay): every PLAYED-th frame with "in_play" true puts (frame, screen) in the list"""
        in_play, shots = getattr(self.conf, 'in_play', None), []

        def each(n, m):
            if in_play and not n % PLAYED and in_play(m):
                shots.append((n, m.scr()[:6144].copy()))
        return shots, each

    def shots(self, rec):
        """The screens of one recording with "in_play" true: kept by the marked replay, else by a plain one"""
        if rec not in self.played:
            shots, each = self.keeper()
            sim.walk(rec, (), None, each=each)
            self.played[rec] = shots
        return self.played[rec]

    def gathered(self):
        """The colours of the kinds (made once): (per kind, the scenery's, {kind: beside it})"""
        if self._kinds is None:
            per, ground = self.conf.kind_colours()
            self._kinds = per, ground, getattr(self.conf, 'beside', {})
        return self._kinds

    def quiet(self, c):
        return c

    def fresh(self):
        """Nothing to forget: a design is data."""

    def img(self, scr):
        from PIL import Image
        scr = np.asarray(scr)
        bits = np.unpackbits(scr[designfile.SCREEN_ROW[:, None] + np.arange(32)[None, :]], axis=1)
        at = scr[6144:6912].reshape(24, 32).repeat(8, 0).repeat(8, 1)
        return Image.fromarray(self.palette[np.where(bits == 1, at & 7, at >> 3 & 7) | at >> 3 & 8])

    def sheet(self, images, cols, name, labels=(), scale=1, least=0):
        """The pictures side by side with their labels -> a .png in the run folder"""
        from PIL import Image, ImageDraw
        if not images:
            return
        w, h = max([least] + [i.width for i in images]), max(i.height for i in images)
        S = Image.new('RGB', (min(cols, len(images)) * (w + 4), (len(images) + cols - 1) // cols * (h + 14)), (60, 60, 60))
        pen = ImageDraw.Draw(S)
        for k, im in enumerate(images):
            x, y = k % cols * (w + 4), k // cols * (h + 14)
            S.paste(im, (x, y + 12))
            if k < len(labels):
                pen.text((x + 2, y), str(labels[k]), fill=(255, 255, 255))
        if scale != 1:
            S = S.resize((int(S.width * scale), int(S.height * scale)), Image.NEAREST)
        S.save(name if os.path.isabs(name) else self.OUT + name)

    def step(self, name, plant=False):
        f = getattr(designsteps, 'step_' + name, None) or importlib.import_module('nexclash.designstep_' + name).run
        open(self.OUT + name + '.txt', 'w').close()
        t = time.time()
        f(self, plant)
        return time.time() - t


def names_of(text):
    own = own_files()
    if text == 'quick':
        return list(QUICK)
    if text in ('stage', 'all'):
        return list(dict.fromkeys((STAGE if text == 'stage' else QUICK + SLOW) + tuple(own)))
    out = [s.strip() for s in text.split(',') if s.strip()]
    if {'quick', 'stage', 'all'} & set(out):               # a set and more steps: each once, in this order
        return list(dict.fromkeys(n for s in out for n in names_of(s)))
    bad = [s for s in out if s not in QUICK + SLOW + MORE and s not in own]
    if bad:
        raise designfile.Bad('no step %s (steps: %s)' % (', '.join(bad), ' '.join(QUICK + SLOW + MORE + tuple(own))))
    return out


def stopped_at(e, design):
    """Where an exception came from: the design's own model when it went through it, else the toolkit's line"""
    at = traceback.extract_tb(e.__traceback__)
    own = design.data.get('model') and [q for q in at if os.path.basename(q.filename) == os.path.basename(design.data['model'])]
    q = (own or at)[-1]
    return '%s%s line %d (%s)' % ('the design\'s model ' if own else '', os.path.basename(q.filename), q.lineno, q.name)


def check(path, recordings=(), steps='quick', plant=False, out=None, tell=told, snapshot=None, anyway=False, begun=None):
    """-> (verdict 'OK' / 'FAULT' / 'CANNOT SAY' / 'NOT READY', [(step, True / False / None, text)], [missing facts])"""
    design = designfile.read(path, recordings)
    names = names_of(steps)
    if not design.RECS:
        raise designfile.Bad('no recording: give one with --rzx or name it in "recordings"')
    lost = [r for r in design.RECS if not os.path.isfile(r)]
    if lost:
        raise designfile.Bad('no such recording: ' + ', '.join(lost))
    names.sort(key=lambda s: FIRST.index(s) if s in FIRST else len(FIRST))      # all faults of the short steps come together, before any long one
    if 'proof' in names and 'paint' in names:            # paint reads what proof measured
        names.remove('paint')
        names.insert(names.index('proof') + 1, 'paint')
    d = Run(design, out or os.path.join(design.folder, 'check'), tell, snapshot)
    if d.start_file and not os.path.isfile(d.start_file):
        raise designfile.Bad('no such snapshot: ' + d.start_file)
    if design.missing:
        tell('NOT READY  the design lacks: ' + '; '.join(design.missing))
    short = [s for s in names if s in FIRST and not (s == 'paint' and 'proof' in names)]
    for k, s in enumerate(names):
        if k == len(short) and k and not plant and not anyway:
            wrong = sorted({q for q, ok, _ in d.results if ok is False and findings.step_state(q, begun) == 'strict'})
            if wrong:
                tell('NOT RUN    %s: repair %s first (--anyway runs them all the same)' % (', '.join(names[k:]), ', '.join(wrong)))
                break
        try:
            d.step(s, plant)
        except Exception as e:                           # noqa: BLE001 - said, never an OK, and the other steps still run
            d.detail(s, traceback.format_exc())
            d.say(None, s, 'the step itself stopped with %s: %s, at %s (%s.txt)' % (type(e).__name__, e, stopped_at(e, design), s))
    got = {ok for _, ok, _ in d.results}
    verdict = 'NOT READY' if design.missing else 'FAULT' if False in got else 'CANNOT SAY' if None in got else 'OK'
    if False in got and (design.missing or any(t.startswith('NOT READY') for _, ok, t in d.results if ok is False)):
        verdict = 'NOT READY'
    return verdict, d.results, design.missing


CODES = {'OK': 0, 'FAULT': 1, 'CANNOT SAY': 3, 'NOT READY': 4}


def informs(step, path):
    """A step that only informs (its file names the design field it needs, INFORMS) stops nothing once the design gives that field."""
    if step not in own_files():
        return False
    field = getattr(importlib.import_module('nexclash.designstep_' + step), 'INFORMS', None)
    with open(path, encoding='utf-8') as f:
        return field is not None and field in json.load(f)


def answered(notes, step):
    """The notes' own words on a step that cannot say, or ''"""
    m = re.search(r'^- %s %s:[ \t]*(\S.*)$' % (NOTE, re.escape(step)), notes, re.M)
    return m.group(1).strip() if m and not re.match(r'<.*>$', m.group(1).strip()) else ''


def unproved(notes, step, begun=None):
    """Why the notes do not answer a step that cannot say, or None: an answer names an address and what was seen there (ADDRESS_FROM)"""
    said = answered(notes, step)
    if not said:
        return 'no line'
    if (begun or '9')[:10] < ADDRESS_FROM:
        return None
    seen = re.findall(r'[A-Za-z]{2,}', re.sub(r'\b0x[0-9A-Fa-f]+', '', said))
    return None if re.search(r'\b0x[0-9A-Fa-f]{4}\b', said) and len(seen) >= 3 else 'only "%s"' % said[:60]


def _names(path):
    """The names a file imports from the toolkit, at its head or inside a function: modules, and what it takes out of one"""
    out = set()
    with open(path, encoding='utf-8') as f:
        for q in ast.walk(ast.parse(f.read())):
            if isinstance(q, ast.ImportFrom) and (q.level or (q.module or '').startswith('nexclash')):
                out |= {(q.module or '').split('.')[-1]} | {x.name for x in q.names}
            elif isinstance(q, ast.Import):
                out |= {x.name.split('.')[1] for x in q.names if x.name.startswith('nexclash.')}
    return out


def loaded(model=''):
    """{file: digest} of the toolkit's modules the steps and the design's model file import, directly or through another, that are in memory: a
    kept result is good only as long as none of them changed. Steps that were not imported, and modules only the caller uses, do not count."""
    here, out = os.path.dirname(os.path.abspath(__file__)), {}
    todo = ['designcheck'] + ['designstep_' + n for n in own_files()] + sorted(_names(model) if os.path.isfile(model) else ())
    while todo:
        name = todo.pop()
        path = os.path.join(here, name + '.py')
        if name + '.py' in out or 'nexclash.' + name not in sys.modules and name != 'designcheck' or not os.path.isfile(path):
            continue
        with open(path, 'rb') as f:
            out[name + '.py'] = hashlib.sha256(f.read()).hexdigest()
        todo += _names(path)
    return out


def unchanged(files):
    """Are the modules of a kept result as they were?"""
    here = os.path.dirname(os.path.abspath(__file__))
    for name, was in files.items():
        try:
            with open(os.path.join(here, name), 'rb') as f:
                if hashlib.sha256(f.read()).hexdigest() != was:
                    return False
        except OSError:
            return False
    return bool(files)


def _tail_builds(path):
    """The builds that prove a "tail_restored": another build, another answer"""
    try:
        with open(path, encoding='utf-8') as f:
            return designsteps.tail_builds(json.load(f), os.path.dirname(path))[1]
    except (OSError, ValueError, AttributeError):
        return []


def stage(folder, notes, recordings, tell, snapshot=None, begun=None):
    """Stage A1: FOLDER/design/design.json through the steps of STAGE and those in files of their own -> None, or why the stage stops.
    The result is kept: the same design, recordings, steps and toolkit modules (every one the run loaded) are not run twice. begun: the day the run
    began: a step that came later, or one that is a warning in docs/fault_classes.json, says its fault and stops nothing."""
    path = os.path.join(folder, 'design', 'design.json')
    if not os.path.isfile(path):
        return 'no design/design.json in the runner folder: the design as data, docs/DESIGN_CHECK.md says how to fill it in'
    if not recordings:                                   # nothing to replay: the lists of the design still have to be there
        try:
            design = designfile.read(path)
            missing = design.missing
        except designfile.Bad as e:
            return 'the design cannot be read: %s' % e
        if missing:
            return 'the design is not ready, it lacks: ' + '; '.join(missing)
        why = designstep_ready.problem(design.data)
        if why:
            return 'the design check: ' + why
        for row in designstep_fields.unknown(design.data, design.folder):
            tell('WARNING (stops nothing) fields: ' + designstep_fields.words([row]))
        why = unproved(notes, 'recording', begun)
        return why and 'no recording, so nothing was checked (%s): write `- %s recording: <how you proved it, with the addresses 0x....>` in the notes' % (why, NOTE)
    key = hashlib.sha256(repr([(s, findings.step_state(s, begun)) for s in names_of('stage')]).encode())      # a strict fault ends the run early
    for f in [path] + sorted(f for k in ('py', 'asm', 'bin') for f in glob.glob(os.path.join(folder, 'design', '*.' + k))) + list(recordings) + ([snapshot] if snapshot else []) + _tail_builds(path):
        with open(f, 'rb') as g:
            key.update(hashlib.sha256(g.read()).digest())
    kept = os.path.join(folder, 'design', 'check.json')
    try:
        with open(kept, encoding='utf-8') as f:
            was = json.load(f)
    except (OSError, ValueError):
        was = {}
    if was.get('key') != key.hexdigest() or not unchanged(was.get('modules') or {}):
        try:
            verdict, rows, missing = check(path, recordings, 'stage', tell=lambda s: None, snapshot=snapshot, begun=begun)
        except designfile.Bad as e:
            return 'the design cannot be read: %s' % e
        with open(path, encoding='utf-8') as f:
            model = os.path.join(folder, 'design', str(json.load(f).get('model') or '-'))
        was = {'key': key.hexdigest(), 'modules': loaded(model), 'verdict': verdict, 'rows': rows, 'missing': missing}
        with open(kept, 'w', encoding='utf-8') as f:
            json.dump(was, f, indent=1)
    soft = {s for s, ok, _ in was['rows'] if ok is not True and findings.step_state(s, begun) == 'warning'}
    for s, ok, text in was['rows']:
        tell('%s %s: %s' % ('WARNING (%s, stops nothing)' % WORDS[ok] if s in soft else WORDS[ok], s, text[:300]))
    with open(path, encoding='utf-8') as f:
        start = json.load(f).get('start')
    if start and not re.search(r'^- Pace start:', notes, re.M):       # the build's look, speed test and emulator runs begin with the same keys
        tell('for the notes: `- Pace start: %s`' % (start if isinstance(start, str) else start['keys']))
    if was['missing']:
        return 'the design is not ready, it lacks: ' + '; '.join(was['missing'])
    bad = [s for s, ok, _ in was['rows'] if ok is False and s not in soft]
    if bad:
        return 'FAULT in %s (design/check/STEP.txt): change the design, not the check' % ', '.join(bad)
    silent = {s: why for s, ok, _ in was['rows'] if ok is None and s not in soft and not informs(s, path) for why in [unproved(notes, s, begun)] if why}
    if silent:
        return 'the check cannot say %s: look yourself and write `- %s %s: <an address 0x.... and what you saw there>` in the notes, a line for each (now: %s)' % (
            ', '.join(silent), NOTE, next(iter(silent)), '; '.join('%s %s' % q for q in silent.items()))
    return None


# --- self-check: a made-up program ------------------------------------------------------------------------------------------------------
PROGRAM = {0x8000: ['EI', 'LD A,(23672)', 'HALT', 'LD HL,36864', 'LD DE,40960', 'LD BC,512', 'LDIR', 'NOP', 'LD A,(33024)', 'INC A', 'LD (33024),A', 'AND 15',
                    'LD B,A', 'LD C,0', 'LD HL,37888', 'CALL 33280', 'LD B,12', 'LD C,0', 'LD HL,37952', 'CALL 33280', 'NOP', 'LD HL,40960', 'LD DE,16384',
                    'LD BC,512', 'LDIR', 'LD A,(33024)', 'CP 20', 'JR NZ,32844', 'LD HL,18432', 'LD DE,18433', 'LD (HL),A',
                    'LD BC,2047', 'LDIR', 'LD A,(5)', 'IN A,(254)', 'JR 32769'],
           # B: byte across, C: line, HL: picture, 32 bytes of dots, then 32 of mask (1 = the scenery stays)
           0x8200: ['PUSH HL', 'POP IX', 'LD L,C', 'LD H,0', 'ADD HL,HL', 'ADD HL,HL', 'ADD HL,HL', 'ADD HL,HL', 'ADD HL,HL', 'LD E,B', 'LD D,160', 'ADD HL,DE',
                    'LD B,16', 'LD A,(HL)', 'AND (IX+32)', 'OR (IX+0)', 'LD (HL),A', 'INC HL', 'INC IX', 'LD A,(HL)', 'AND (IX+32)', 'OR (IX+0)', 'LD (HL),A', 'INC IX',
                    'LD DE,31', 'ADD HL,DE', 'DJNZ 33297', 'RET']}


def _play(folder, name, ram, frames, registers, held=None, state=()):
    """A program played for some frames, held(frame) = the keys down in it -> the path of its recording"""
    from skoolkit.snapshot import write_snapshot
    from . import rzx
    from .machine import Machine
    z80 = os.path.join(folder, name + '.z80')
    write_snapshot(z80, list(ram) if len(ram) == 49152 else [list(ram[k:k + 0x4000]) for k in range(0, 0x20000, 0x4000)], registers, ['im=1', 'iff=1', 'border=0', *state])
    m, rows = Machine(z80), []
    for n in range(frames):
        rows.append(m.frame(frozenset(held(n) if held else ())))
    out = os.path.join(folder, name + '.rzx')
    with open(z80, 'rb') as f:
        rzx.write_rzx(out, [(f.read(), rows)])
    return out


def made_up(folder, frames=40, name='made_up', colours=None):
    """The program, played for some frames into a recording -> (its path, {instruction number of a block: address})"""
    from skoolkit.z80 import Assembler
    ram, at = bytearray(49152), {}

    def put(a, b):
        ram[a - 0x4000:a - 0x4000 + len(b)] = bytes(b)
    for start, lines in PROGRAM.items():
        a = start
        for i, op in enumerate(lines):
            at[start, i] = a
            b = Assembler().assemble(op, a)
            put(a, b)
            a += len(b)
    put(0x9000, [0x81 if i % 3 else 0x18 for i in range(512)])
    for k, shape in enumerate(([0x0F, 0xF0], [0x3F, 0xFC], [0x7E, 0x3C])):     # the third stands behind the two the program draws
        put(0x9400 + 64 * k, shape * 16)
        put(0x9420 + 64 * k, [~v & 255 & ~(v << 1) for v in shape] * 16)
    put(0x5800, (colours or [0x38] * 12 + [0x47] * 2 + [0x38] * 18) * 2 + [0x38] * 704)
    return _play(folder, name, ram, frames, ['pc=32768', 'sp=65000']), at


def design_of(at):
    """The right design of the made-up program"""
    draw = 0x8200
    return {'game': 'made-up', 'player': 'runner', 'most_figures': 2, 'ready': True,
            'figures': [{'name': 'runner', 'kind': 'runner', 'picture': '0x9400', 'width': 2, 'lines': 16, 'planes': ['ink', 'mask'], 'colour': 'black'},
                        {'name': 'guard', 'kind': 'guard', 'picture': '0x9440', 'width': 2, 'lines': 16, 'planes': ['ink', 'mask'], 'colour': 'bright white'}],
            'not_pictures': ['0x9480', '0x93C0'], 'draws': [{'at': draw, 'x': 'b * 8', 'y': 'c', 'picture': 'hl', 'place': 'peekw(sp) - 3'}],
            'hooks': [at[0x8000, 15], at[0x8000, 19]], 'unused_behind': {hex(draw): 'a f', hex(at[0x8000, 20]): 'a f b c d e hl ix'}, 'sites': ['drawer.entry', 'copier'],
            'free': ['0xB000-0xB0FF'], 'rom_free': ['0x3000-0x30FF'], 'tail': '0xB000-0xB07F', 'rom_ok': [at[0x8000, 33], '0x0038'], 'constant': ['0x9000-0x91FF'],
            'changes': {hex(at[0x8000, 32]): 'the lower part is filled'}, 'edges': {'handled': {}}, 'in_play': 'peek(0x8100) > 0', 'timer': 20, 'keys': ['O', 'P'],
            'proof': {'start': at[0x8000, 7], 'shown': at[0x8000, 20], 'buffer': '0xA000', 'bytes': 32, 'lines': 16},
            'speed': {'loop': 0x8001, 'wait': {'at': at[0x8000, 2], 'to': at[0x8000, 3]}, 'code': [{'hex': 'C9', 'at': '0xB000'}],
                      'pieces': [{'at': [at[0x8000, 15], at[0x8000, 19]], 'entry': '0xB000'}]},
            'timing': {'at': at[0x8000, 20], 'first_t': 60, 'line_t': 42, 'new_t': 5000},
            'drawers': [{'name': 'drawer', 'entry': draw, 'key': ['c'], 'r': FETCHES, 'must': [[0]]}]}


def _told(data):
    """A stand-in for a Run of a design in data form, that keeps what is said"""
    d = types.SimpleNamespace(conf=types.SimpleNamespace(data=data), got=[], detail=lambda *a: None)
    d.say = lambda ok, step, text: d.got.append((ok, step, text))
    return d


def selfcheck():
    """-> failures. Every step on the made-up program: right as it is, its planted fault caught, and a wrong design found out."""
    bad = designsteps.written_first_check()
    quiet = {}

    def ask(steps, change=None, plant=False):
        q = json.loads(json.dumps(quiet['design']))
        if change:
            change(q)
        path = os.path.join(quiet['folder'], 'design.json')
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(q, f)
        verdict, rows, missing = check(path, [quiet['rec']], steps, plant, tell=lambda s: None)
        return verdict, rows, missing

    def want(what, got, word):
        if got[0] != word:
            bad.append('designcheck: %s: %s, wanted %s: %s' % (what, got[0], word, ' | '.join('%s %s' % (s, t[:160]) for s, ok, t in got[1]) + ' '.join(got[2])))
    full = designsteps.HELD, designsteps.STATES, designsteps.RANDOM
    designsteps.HELD, designsteps.STATES, designsteps.RANDOM = 12, 1, (1, 40)
    with tempfile.TemporaryDirectory() as folder:
        rec, at = made_up(folder)
        quiet.update(folder=folder, rec=rec, design=design_of(at))
        for s in ('names', 'sheet', 'paint', 'free', 'rom', 'constant', 'neighbours', 'proof', 'faults', 'exits', 'rcount', 'changes', 'keys', 'find', 'hooks'):
            want('%s, right design' % s, ask(s), 'OK')
        bad += designstep_plants.selfcheck(folder, quiet['design'], rec, check)
        bad += designstep_holds.selfcheck(folder, quiet['design'], _play, check)
        bad += designstep_paper.selfcheck(designstep_paper.run, _told)
        bad += designstep_list.selfcheck()
        ram = bytearray(49152)
        ram[0x4000:0x4002] = b'\x18\xfe'                                 # a player's file that stands in a dead loop
        _play(folder, 'dead', ram, 1, ['pc=32768', 'sp=65000'])
        want('start, from the design\'s own snapshot', ask('start', lambda q: q.update(snapshot='dead.z80', start='')), 'FAULT')
        for s in ('names', 'sheet', 'free', 'rom', 'constant', 'neighbours', 'edges', 'exits', 'rcount', 'changes', 'kinds', 'colour', 'hooks'):
            got = ask(s, plant=True)
            if got[0] != 'OK' or 'CAUGHT' not in got[1][-1][2]:
                bad.append('designcheck: %s: planted fault not caught: %s' % (s, got[1]))
        if names_of('stage,changes,proof') != names_of('stage') + ['changes'] or names_of('names,quick') != list(dict.fromkeys(['names'] + list(QUICK))):
            bad.append('designcheck: a set of steps and more steps: %s' % names_of('stage,changes,proof'))
        for s, what, change, word in (
                ('names', 'one site name begins another', lambda q: q['sites'].append('copier.b'), 'FAULT'),
                ('sheet', 'a picture address with nothing there', lambda q: q['figures'].append(dict(q['figures'][1], name='none', picture='0xB200')), 'CANNOT SAY'),
                ('sheet', 'a picture address 2 bytes off', lambda q: q['figures'][1].update(picture='0x9442'), 'FAULT'),
                ('neighbours', 'a drawn picture taken off the list', lambda q: (q['figures'].pop(), q['not_pictures'].append('0x9440')), 'FAULT'),
                ('exits', 'the hooks keep every register, said so', lambda q: q.update(unused_behind={}), 'OK'),
                ('rcount', 'no drawers and the program never reads R', lambda q: q.pop('drawers'), 'OK'),
                ('paint', '70 figures, no replay to measure', lambda q: q.update(most_figures=70), 'CANNOT SAY'),
                ('free', 'the buffer called free', lambda q: q['free'].append('0xA000-0xA00F'), 'FAULT'),
                ('free', 'a tail above 0xC000', lambda q: q.update(tail='0xC100-0xC17F'), 'FAULT'),
                ('rom', 'a ROM read not declared', lambda q: q.update(rom_ok=['0x0038']), 'FAULT'),
                ('proof,paint', 'all figures in a grid that holds them', lambda q: q.update(sprites={'grid': [16, 8]}), 'OK'),
                ('proof,paint', 'a grid too small for what the replay shows', lambda q: q.update(sprites={'grid': [2, 1]}), 'FAULT'),
                ('proof', 'a mirrored draw that is none', lambda q: q['draws'][0].update(mirror='c == 0'), 'FAULT'),
                ('constant', 'the buffer called a table', lambda q: q['constant'].append('0xA000-0xA1FF'), 'FAULT'),
                ('neighbours', 'a third picture beside the two', lambda q: q.update(not_pictures=[]), 'FAULT'),
                ('proof', 'the scenery taken before it is restored', lambda q: q['proof'].update(start=at[0x8000, 4]), 'FAULT'),
                ('proof', 'x wrong by a dot', lambda q: q['draws'][0].update(x='b * 8 + 1'), 'FAULT'),
                ('exits', 'a register that is read called unused', lambda q: q.update(unused_behind={hex(0x8203): 'c'}), 'FAULT'),
                ('exits', 'hooks and no register claimed', lambda q: q.pop('unused_behind'), 'CANNOT SAY'),
                ('exits', 'a place never passed', lambda q: q.update(unused_behind={'0xB000': 'a'}), 'CANNOT SAY'),
                ('rcount', 'a formula one fetch out', lambda q: q['drawers'][0].update(r=str(FETCHES + 1)), 'FAULT'),
                ('rcount', 'a piece up to an address, its RET not counted', lambda q: q['drawers'][0].update(exit=hex(at[0x8200, 27]), r=str(FETCHES - 1)), 'OK'),
                ('rcount', 'a piece up to an address, a fetch too many', lambda q: q['drawers'][0].update(exit=hex(at[0x8200, 27])), 'FAULT'),
                ('edges', 'nothing at the sides in the recording', None, 'CANNOT SAY'),
                ('edges', 'a side the design does not name', lambda q: q['edges'].update(area=[0, 100]), 'FAULT'),
                ('changes', 'a large change nobody looked at', lambda q: q.pop('changes'), 'CANNOT SAY'),
                ('kinds', 'the guard in a colour not its own', lambda q: q['figures'][1].update(colour='red'), 'FAULT'),
                ('kinds', 'the guard in its own', None, 'OK'), ('colour', 'the player\'s colour', None, 'OK')):
            want('%s, %s' % (s, what), ask(s, change), word)
        for k in designfile.REQUIRED:
            got = ask('names', lambda q, k=k: q.pop(k))
            if got[0] != 'NOT READY' or not any(x.startswith(k + ' ') for x in got[2]):
                bad.append('designcheck: a design without "%s" is %s, %s' % (k, got[0], got[2]))
        for what, change in (('an unknown register', lambda q: q['draws'][0].update(x='q * 8')), ('a call', lambda q: q['draws'][0].update(x='open(1)')),
                             ('a figure without planes', lambda q: q['figures'][0].pop('planes')), ('an unknown colour', lambda q: q['figures'][0].update(colour='pink'))):
            try:
                ask('names', change)
                bad.append('designcheck: %s in the design was accepted' % what)
            except designfile.Bad:
                pass
        bad += _stage_check(folder, quiet['design'], rec)
        bad += _reads_r_check(folder, quiet['design'])
        bad += _core_check(rec)
        bad += _slowdown_check(folder, quiet['design'])
        bad += _figures_check(folder, quiet['design'])
        bad += _readers_check(folder, quiet['design'])
        bad += _strips_check(folder, quiet['design'])
        bad += _drawn_list_check(folder, quiet['design'])
        bad += _lengths_check(folder, quiet['design'])
        bad += _tail_back_check(folder)
        bad += _holes_check(folder, quiet['design'], rec, at)
        bad += _turned_check(folder, quiet['design'])
        bad += _repairs_check(folder, quiet['design'])
        bad += _waits_check(folder, quiet['design'])
        bad += _frame_end_check(folder)
        bad += _hooks_check(folder, quiet['design'], rec)
        bad += _menu_check(folder, quiet['design'])
        bad += _order_check(folder, quiet['design'], rec)
        bad += _loop_steps_check(folder, quiet['design'], rec)
        bad += _gaps_check()
        bad += _release_check(folder, quiet['design'], rec)
        bad += designstep_speed.selfcheck(ask)
    designsteps.HELD, designsteps.STATES, designsteps.RANDOM = full
    return bad


FETCHES = 14 + 16 * 20 + 1                               # opcode fetches of one call of the made-up drawer, counted by hand: start, lines, RET


def _reads_r_check(folder, design):
    """rcount without "drawers" on a program that runs LD A,R: CANNOT SAY, with the address."""
    from skoolkit.z80 import Assembler
    ram, a = bytearray(49152), 0x8000
    for op in ['EI', 'HALT', 'LD A,R', 'JR 32769']:
        b = Assembler().assemble(op, a)
        ram[a - 0x4000:a - 0x4000 + len(b)] = bytes(b)
        a += len(b)
    path = os.path.join(folder, 'readsr.json')
    with open(path, 'w', encoding='utf-8') as f:
        json.dump({k: v for k, v in design.items() if k != 'drawers'}, f)
    rows = check(path, [_play(folder, 'readsr', ram, 6, ['pc=32768', 'sp=65000'])], 'rcount', out=os.path.join(folder, 'readsr'), tell=lambda s: None)[1]
    ok, text = rows[-1][1:]
    return [] if ok is None and 'LD A,R at 0x8002' in text else ['designcheck: rcount, no drawers and R read: %s %s' % (ok, text)]


def _stage_check(folder, design, rec):
    """Stage A1 on the made-up design: passes, stops on a FAULT and on a missing file, and wants an answer to CANNOT SAY."""
    bad, base = [], os.path.join(folder, 'run')
    edges = '- Design check edges: no figure of 0x8200 goes there\n'
    edges += '- Design check list: no list in the program at 0x8000\n- Design check hidden: 0x8200 draws to a buffer never shown\n'
    edges += '- Design check start: the snapshot stands in play at 0x8001\n- Design check leaving: the loop at 0x8001 never ends\n'
    loop = edges + '- Design check slowdown: a made-up loop at 0x8001\n'
    os.makedirs(os.path.join(base, 'design'))
    said = stage(base, '', [rec], lambda s: None) or ''
    if 'design.json' not in said:
        bad.append('designcheck.stage: no design file: %r' % said)
    for what, change, notes, word in (('right', {}, loop, ''), ('fault', {'rom_ok': []}, loop, 'FAULT in rom'),
                                      ('no loop named', {}, edges, 'cannot say slowdown'), ('a short recording', {'loop': 0x8001}, edges, ''),
                                      ('silent', {'figures': design['figures'] + [dict(design['figures'][1], name='none', picture='0xB200')]}, loop, 'cannot say sheet'),
                                      ('answered', {'figures': design['figures'] + [dict(design['figures'][1], name='none', picture='0xB200')]},
                                       loop + '- Design check sheet: 0xB200 is filled in play\n', ''),
                                      ('said without an address', {}, loop.replace(' at 0x8001 never ends', ' never ends'), 'cannot say leaving'),
                                      ('said with two words', {}, loop.replace('the loop at 0x8001 never ends', 'ok 0x8001'), 'leaving only "ok 0x8001"'),
                                      ('missing', {'tail': ''}, '', 'not ready')):
        with open(os.path.join(base, 'design', 'design.json'), 'w', encoding='utf-8') as f:
            json.dump(dict(design, **change), f)
        said = stage(base, notes, [rec], lambda s: None) or ''
        if not (word in said if word else not said):
            bad.append('designcheck.stage, %s: %r' % (what, said))
    with open(os.path.join(base, 'design', 'design.json'), 'w', encoding='utf-8') as f:
        json.dump(design, f)
    # a run begun before a step came, or before an answer needed an address, is not stopped by it
    for begun, notes, word in (('2026-12-30', loop.replace('leaving', 'x'), ''), ('2026-12-31', loop.replace('leaving', 'x'), 'cannot say leaving'),
                               ('2026-12-31', re.sub(r' at 0x\w+', '', loop), ''), (ADDRESS_FROM, re.sub(r' at 0x\w+', '', loop), 'cannot say')):
        said = stage(base, notes, [rec], lambda s: None, begun=begun) or ''
        if not (word in said if word else not said):
            bad.append('designcheck.stage, a run begun %s: %r, wanted %r' % (begun, said, word))
    # the kept result: used while every module the run loaded is as it was
    kept = os.path.join(base, 'design', 'check.json')
    stage(base, loop, [rec], lambda s: None)
    with open(kept, encoding='utf-8') as f:
        was = json.load(f)
    lacks = {'designcheck.py', 'designstep_gaps.py', 'rom48.py', 'saveblocks.py', 'hooklib.py', 'simrun.py'} - set(was['modules'])
    if lacks:
        bad.append('designcheck.stage: the kept result does not know it used ' + ', '.join(sorted(lacks)))
    from . import gate                                   # only a model's own import brings this one in
    model = os.path.join(base, 'model.py')
    with open(model, 'w', encoding='utf-8') as f:
        f.write('from nexclash import %s\n' % gate.__name__.split('.')[-1])
    if 'gate.py' in was['modules'] or 'gate.py' not in loaded(model):
        bad.append('designcheck.stage: the modules a model file imports')
    for what, files, word in (('the same modules', was['modules'], 'FAULT in planted'), ('another rom48.py', dict(was['modules'], **{'rom48.py': '0'}), ''),
                              ('a module that is gone', dict(was['modules'], **{'gone.py': '0'}), ''), ('a result that names none', {}, '')):
        with open(kept, 'w', encoding='utf-8') as f:
            json.dump(dict(was, modules=files, rows=[['planted', False, 'an old result']]), f)
        said = stage(base, loop, [rec], lambda s: None) or ''
        if not (word in said if word else not said):
            bad.append('designcheck.stage, a kept result of %s: %r' % (what, said))
    told = []
    with open(os.path.join(base, 'design', 'design.json'), 'w', encoding='utf-8') as f:
        json.dump(dict(design, hiden={}), f)
    if 'no recording' not in (stage(base, '', [], told.append) or '') or stage(base, '- Design check recording: the drawer 0x8200 traced by hand\n', [], told.append):
        bad.append('designcheck.stage: a design without a recording')
    if not any('"hiden"' in t and '"hidden"' in t for t in told):
        bad.append('designcheck.stage: an unknown field is not told without a recording: %s' % told)
    if answered('- Design check edges: none seen, 0x9000\n', 'edges') != 'none seen, 0x9000' or answered('- Design check edges: <what>\n', 'edges'):
        bad.append('designcheck.answered: a line is misread')
    return bad


def _loop(folder, name, frames, wait='', busy=20, quiet=3, when=7):
    """A made-up main loop at 0x8001 for the step slowdown: one pass in 8 (`when` = 7) draws 2,500 screen bytes, else 1,000 (39 T a
    byte), runs `busy` rounds of game code, else `quiet` (4,127 T a round), and always beeps 200 times (31 T each). wait: '' none,
    'halt' or 'poll' (the ROM's frame counter) first in each pass. -> the recording"""
    from skoolkit.z80 import Assembler
    ram = bytearray(49152)

    def asm(a, lines):
        for op in lines:
            b = Assembler().assemble(op, a)
            ram[a - 0x4000:a - 0x4000 + len(b)] = bytes(b)
            a += len(b)
        return a
    head = {'': [], 'halt': ['HALT'], 'poll': ['LD HL,23672', 'LD A,(HL)', 'CP (HL)', 'JR Z,32773']}[wait]
    a = asm(0x8000, ['EI'] + head + ['LD HL,36608', 'INC (HL)', 'LD A,(HL)', 'AND %d' % when, 'LD BC,1000', 'LD E,%d' % quiet])
    a = asm(a, ['JR NZ,%d' % (a + 7), 'LD BC,2500', 'LD E,%d' % busy, 'CALL 33024', 'CALL 33056', 'CALL 33088', 'JP 32769'])
    asm(0x8100, ['LD HL,16384', 'LD (HL),C', 'INC HL', 'DEC BC', 'LD A,B', 'OR C', 'JR NZ,33027', 'RET'])
    asm(0x8120, ['LD D,0', 'DEC D', 'JR NZ,33058', 'LD (36864),A', 'DEC E', 'JR NZ,33056', 'RET'])
    asm(0x8140, ['LD B,200', 'XOR 16', 'OUT (254),A', 'DJNZ 33090', 'RET'])
    return _play(folder, name, ram, frames, ['pc=32768', 'sp=65000', 'iy=23610'])


def _slowdown_check(folder, design):
    """The step slowdown on made-up loops of known drawing, game and sound times: right figures, its plant, and when it cannot say."""
    bad = []
    path = os.path.join(folder, 'slow.json')

    def ask(rec, loop=0x8001, plant=False):
        q = dict(design, draws=[{'at': 0x8100, 'x': 0, 'y': 0, 'picture': 0}], hooks=[0x8100], loop=loop)
        if loop is None:
            del q['loop']
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(q, f)
        d = Run(designfile.read(path, [rec]), os.path.join(folder, 'slow'), lambda s: None)
        d.step('slowdown', plant)
        return d.results[-1][1], d.results[-1][2], getattr(d, 'slowdown', None)

    def want(what, ok, text):
        if not ok:
            bad.append('designcheck: slowdown, %s: %s' % (what, text[:400]))
    rec = _loop(folder, 'loop', 340)
    ok, text, f = ask(rec)
    want('a busy loop is measured', ok is True and f, text)
    if f:
        kinds = {k: f['B'][k] - f['U'][k] for k in ('drawing', 'game', 'sound')}
        # by hand: drawing 1,500 bytes more = 58,500 T, game 17 rounds more = 70,200 T, the beeps the same
        want('drawing %(drawing).0f, game %(game).0f, sound %(sound).0f T more' % kinds,
             abs(kinds['drawing'] - 58500) < 1500 and abs(kinds['game'] - 70200) < 1500 and abs(kinds['sound']) < 200, text)
        want('the beeper is %.0f T' % f['U']['sound'], abs(f['U']['sound'] - 6200) < 200, text)
        want('busy/usual %.2f, best case %.2f' % (f['ratio'], f['best']), 3.0 < f['ratio'] < 3.4 and 1.45 < f['best'] < 1.65, text)
    want('its plant', ask(rec, plant=True)[0] is True, 'not caught')
    ok, text, _ = ask(rec, None)
    want('no "loop"', ok is None and '"loop"' in text, text)
    ok, text, _ = ask(_loop(folder, 'short', 100))
    want('too few passes', ok is None and 'only' in text, text)
    ok, text, _ = ask(_loop(folder, 'even', 340, busy=3, when=0))
    want('every pass alike', ok is None and 'no slowdown SEEN' in text, text)
    for wait in ('halt', 'poll'):
        ok, text, f = ask(_loop(folder, wait, 620 if wait == 'poll' else 340, wait), 0x8002 if wait == 'halt' else 0x8008)
        want('a loop tied to the interrupt by %s' % wait, ok is True and f and f['locked'] > 0.95 and f['U']['waiting'] > 5000, text)
    return bad


def _standing(folder, frames=90, dark=False):
    """A made-up program for the steps list and hidden: a figure that stands (drawn once, wiped in pass 40) and one that steps a byte
    to the right every fourth pass. Its list at 0x9100 holds both at first and then only what changes, the one at 0x9110 always both. -> (recording, the wipe)"""
    from skoolkit.z80 import Assembler
    ram = bytearray(49152)

    def asm(a, lines):
        at = []
        for op in lines:
            b = Assembler().assemble(op, a)
            ram[a - 0x4000:a - 0x4000 + len(b)] = bytes(b)
            at.append(a)
            a += len(b)
        return at
    asm(0x8100, ['LD DE,36864', 'LD B,8', 'LD A,(DE)', 'LD (HL),A', 'INC DE', 'INC H', 'DJNZ 33029', 'RET'])
    asm(0x8120, ['LD B,8', 'LD (HL),0', 'INC H', 'DJNZ 33058', 'RET'])
    wipe = asm(0x8140, ['LD B,8', 'LD (HL),0', 'INC H', 'DJNZ 33090', 'RET'])[1]
    start = asm(0x8000, ['EI', 'LD HL,18452', 'CALL 33024'])
    loop = start[-1] + 3
    at = asm(loop, ['HALT', 'LD HL,37376', 'INC (HL)', 'LD A,(HL)', 'CP 40', 'JR NZ,%d' % (loop + 16), 'LD HL,18452', 'CALL 33088'])
    a = at[-1] + 3
    assert a == loop + 16
    step = asm(a, ['LD A,(37376)', 'AND 3', 'JR NZ,%d' % (a + 26), 'LD A,(37377)', 'LD L,A', 'LD H,72', 'PUSH HL', 'CALL 33056', 'POP HL', 'INC L',
                   'LD A,L', 'LD (37377),A', 'CALL 33024'])
    a = step[-1] + 3
    assert a == step[0] + 26
    asm(a, ['LD A,(37377)', 'AND 31', 'ADD A,A', 'ADD A,A', 'ADD A,A', 'LD (37121),A', 'LD (37137),A', 'NOP', 'LD A,1', 'LD (37120),A', 'JP %d' % loop])
    for k, v in enumerate((0xFF, 0x81, 0xBD, 0xA5, 0xA1, 0xBD, 0x81, 0xFF)):
        ram[0x9000 - 0x4000 + k] = v
    ram[0x1800:0x1B00] = bytes([0x38]) * 768
    if dark:                                             # a panel of ink = paper that the moving figure goes over
        ram[0x1800 + 12 * 32 + 10:0x1800 + 12 * 32 + 14] = bytes(4)
    ram[0x9201 - 0x4000] = 0x80                          # the moving figure starts at line 96, column 0
    for a, v in ((0x9100, (2, 0, 96, 160, 64)), (0x9110, (2, 0, 96, 160, 64))):
        ram[a - 0x4000:a - 0x4000 + len(v)] = bytes(v)
    return _play(folder, 'standing' + '_dark' * dark, ram, frames, ['pc=32768', 'sp=65000', 'iy=23610']), wipe


def _readers(folder):
    """A made-up program for the step readers: a figure of one byte goes to the screen at its top left (0x8100), then the program reads
    screen bytes -> its recording. What matters: a hit test, a byte saved off the screen, a byte a routine hands back. What does not: a
    copy into the screen, a copy by way of a pushed address, a test of a byte with no figure dot, a byte written over before the next jump."""
    from skoolkit.z80 import Assembler
    ram = bytearray(49152)

    def asm(a, lines):
        for op in lines:
            b = Assembler().assemble(op, a)
            ram[a - 0x4000:a - 0x4000 + len(b)] = bytes(b)
            a += len(b)
    asm(0x8000, ['EI', 'HALT', 'CALL 33024',
                 'NOP', 'NOP', 'LD A,(16384)', 'AND A', 'JR Z,32779', 'NOP',        # the hit test reads at 0x8007
                 'LD A,(16640)', 'LD (37120),A',                                    # the byte saved
                 'LD A,(16896)', 'LD (16385),A',                                    # the copy
                 'LD A,(20480)', 'AND A', 'JR Z,32800',                             # no figure dot there
                 'LD A,(17152)', 'AND A', 'XOR A', 'JR Z,32807',                    # written over
                 'CALL 33088', 'OR A', 'JR Z,32813', 'CALL 33104', 'JP 32769'])
    asm(0x8100, ['LD HL,16384', 'LD DE,36864', 'LD B,8', 'LD A,(DE)', 'LD (HL),A', 'INC H', 'INC DE', 'DJNZ 33032', 'RET'])
    asm(0x8140, ['LD A,(17408)', 'RET'])
    asm(0x8150, ['LD A,(17664)', 'LD BC,33115', 'PUSH BC', 'RET'])                 # a copy by way of a pushed address
    asm(0x815B, ['LD (16386),A', 'XOR A', 'RET'])
    ram[0x9000 - 0x4000:0x9008 - 0x4000] = bytes([0xFF] * 8)
    return _play(folder, 'readers', ram, 30, ['pc=32768', 'sp=65000', 'iy=23610'])


def _readers_check(folder, design):
    """The step readers on the made-up program of _readers: unanswered, answered, kept, planted."""
    bad, path, rec = [], os.path.join(folder, 'readers.json'), _readers(folder)
    q = dict(design, player='one', figures=[{'name': 'one', 'kind': 'one', 'picture': 0x9000, 'width': 1, 'lines': 8, 'planes': ['ink'], 'colour': 'black'}],
             draws=[{'at': 0x8100, 'x': 0, 'y': 0, 'picture': 0x9000}])
    q['proof'] = {'start': 0x8001, 'shown': 0x8005}
    wanted = {'0x8007': 'decides the jump', '0x800E': 'stored off the screen', '0x8140': 'decides the jump'}
    every = {a: 'made up: answered here' for a in wanted}

    def ask(field, plant=False):
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(dict(q, **({} if field is None else {'readers': field})), f)
        d = Run(designfile.read(path, [rec]), os.path.join(folder, 'readers'), lambda s: None)
        d.step('readers', plant)
        return d.results[-1][1], d.results[-1][2]
    ok, text = ask(None)
    named = set(re.findall(r'(0x[0-9A-F]{4}) x', text))
    if ok is not False or named != set(wanted) or not all(re.search(r'%s x\d+[^:]*: it (is )?%s' % (a, w.replace('is ', '')), text) for a, w in wanted.items()):
        bad.append('designcheck: readers, no answer: %s %s' % (ok, text))
    for what, field, plant, right, word in (('all answered', every, False, True, 'all answered'),
                                            ('one not answered', {a: w for a, w in every.items() if a != '0x800E'}, False, False, '0x800E'),
                                            ('a range and too few words', {'0x8000-0x81FF': 'yes'}, False, False, '3 of 3'),
                                            ('the dots stay', {'kept': 'no hook changes a screen write'}, False, True, 'not concerned'),
                                            ('planted', every, True, True, 'CAUGHT')):
        ok, text = ask(field, plant)
        if ok is not right or word not in text:
            bad.append('designcheck: readers, %s: %s %s' % (what, ok, text))
    return bad


def _figures_check(folder, design):
    """The steps list and hidden on the made-up program of _standing: right, wrong, planted, and a design without the field."""
    bad = []
    path = os.path.join(folder, 'figures.json')
    rec, wipe = _standing(folder)
    q = dict(design, player='one', figures=[{'name': 'one', 'kind': 'one', 'picture': 0x9000, 'width': 1, 'lines': 8, 'planes': ['ink'], 'colour': 'black'}],
             draws=[{'at': 0x8100, 'x': '(l & 31) * 8', 'y': '64 + (l >> 5) * 8', 'picture': 0x9000}])
    q.pop('in_play')
    q['proof'] = dict(design['proof'], shown=_nop(rec))       # without "list" the draws are read there
    # the list is read at the NOP near the loop's end
    changes = {'at': _nop(rec), 'first': 0x9101, 'size': 2, 'count': 'peek(0x9100)', 'x': 'peek(ix)', 'y': 'peek(ix + 1)'}
    full = dict(changes, first=0x9111, count='peek(0x9110)')
    kept = dict(changes, kept={'width': 8, 'lines': 8})

    def ask(step, value, plant=False, rec=rec):
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(dict(q, **({} if value is None else {'hidden' if step == 'wipes' else step: value})), f)
        d = Run(designfile.read(path, [rec]), os.path.join(folder, 'figures'), lambda s: None)
        d.step(step, plant)
        return d.results[-1][1], d.results[-1][2]
    for step, what, value, plant, ok, word in (
            ('list', 'a list of changes only', changes, False, False, 'no entry'),
            ('list', 'a list of every figure', full, False, True, 'each with an entry'),
            ('list', 'changes, the figures kept', kept, False, True, 'kept from the list'),
            ('list', 'its plant', full, True, True, 'CAUGHT'),
            ('list', 'no "list", a figure that stands is drawn once', None, False, None, 'not drawn in that pass'),
            ('hidden', 'the wipe declared', {hex(wipe): 'wiped'}, False, True, 'declared'),
            ('hidden', 'the wipe not declared', {}, False, False, '0x%04X' % wipe),
            ('hidden', 'its plant', {hex(wipe): 'wiped'}, True, True, 'CAUGHT'),
            ('hidden', 'no "hidden"', None, False, None, 'no "hidden"'),
            ('wipes', 'the wipe answered', {hex(wipe): 'the sprite goes off'}, False, True, 'each answered'),
            ('wipes', 'the wipe not answered', {}, False, False, '0x%04X (seen: off at once x1' % wipe),
            ('wipes', 'an answer that is no answer', {hex(wipe): 'looked at'}, False, False, 'neither off, cut nor stays'),
            ('wipes', 'the figure goes, the text says it stays', {hex(wipe): 'the sprite stays'}, False, False, 'the text says stays'),
            ('wipes', 'its plant', {hex(wipe): 'off'}, True, True, 'CAUGHT'),
            ('wipes', 'no "hidden"', None, False, None, 'no "hidden"')):
        got = ask(step, value, plant)
        if got[0] is not ok or word not in got[1]:
            bad.append('designcheck: %s, %s: %s' % (step, what, got))
    rec = _standing(folder, dark=True)[0]
    for what, value, ok, word in (('not answered', {hex(wipe): 'off'}, False, 'drawn unseen into cells of ink = paper x1: one frames'),
                                  ('cut there', {hex(wipe): 'off', 'ink': 'cut by the clip window'}, True, 'each answered')):
        got = ask('wipes', value, rec=rec)
        if got[0] is not ok or word not in got[1]:
            bad.append('designcheck: wipes, a figure goes over a panel of ink = paper, %s: %s' % (what, got))
    return bad + designstep_wipes.selfcheck()


def _strips_check(folder, design):
    """Step list when a figure's strip changes its width in pass 10 and the old dots stay on the screen: under the new, wider strip they
    are no figure without an entry; beside a new, narrower one they are."""
    from skoolkit.z80 import Assembler
    bad, path = [], os.path.join(folder, 'strips.json')
    for name, first, then, ok in (('wider', (33024, 40), (33072, 32), True), ('narrower', (33072, 32), (33024, 40), False)):
        ram = bytearray(49152)
        for a, lines in ((0x8100, ['LD HL,18437', 'LD DE,36864', 'LD B,8', 'LD A,(DE)', 'LD (HL),A', 'INC DE', 'INC H', 'DJNZ 33032', 'RET']),
                         (0x8130, ['LD HL,18436', 'LD DE,36896', 'LD B,8', 'LD A,(DE)', 'LD (HL),A', 'INC HL', 'INC DE', 'LD A,(DE)', 'LD (HL),A', 'DEC HL', 'INC DE',
                                   'INC H', 'DJNZ 33080', 'RET']),
                         (0x8000, ['EI', 'CALL %d' % first[0], 'HALT', 'LD HL,37376', 'INC (HL)', 'LD A,(HL)', 'CP 9', 'JR NZ,32787', 'LD A,%d' % then[1],
                                   'LD (37120),A', 'LD A,(HL)', 'CP 10', 'JR NZ,32795', 'CALL %d' % then[0], 'NOP', 'JR 32772'])):
            for op in lines:
                b = Assembler().assemble(op, a)
                ram[a - 0x4000:a - 0x4000 + len(b)] = bytes(b)
                a += len(b)
        strip = (0xFF, 0x81, 0xBD, 0xA5, 0xA1, 0xBD, 0x81, 0xFF)
        ram[0x5000:0x5008], ram[0x5020:0x5030] = bytes(strip), bytes(v for s in strip for v in (s, s))
        ram[0x1800:0x1B00], ram[0x5100] = bytes([0x38]) * 768, first[1]
        at = next(a for a in range(0x8010, 0x8020) if ram[a - 0x4000] == 0 and ram[a - 0x3FFF] == 0x18)
        q = dict(design, player='thin', figures=[{'name': n, 'kind': n, 'picture': p, 'width': w, 'lines': 8, 'planes': ['ink'], 'colour': 'black'}
                                                 for n, p, w in (('thin', 0x9000, 1), ('wide', 0x9020, 2))],
                 draws=[{'at': 0x8100, 'x': 40, 'y': 64, 'picture': 0x9000}, {'at': 0x8130, 'x': 32, 'y': 64, 'picture': 0x9020}],
                 list={'at': at, 'first': 0x9100, 'size': 1, 'count': 1, 'x': 'peek(ix)', 'y': 64, 'near': 4})
        q.pop('in_play')
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(q, f)
        d = Run(designfile.read(path, [_play(folder, name, ram, 30, ['pc=32768', 'sp=65000'])]), os.path.join(folder, 'strips'), lambda s: None)
        d.step('list', False)
        if d.results[-1][1] is not ok or ('left out' in d.results[-1][2]) is not ok:
            bad.append('designcheck: list, a strip made %s: %s' % (name, d.results[-1][1:]))
    return bad


def _lengths_check(folder, design):
    """Step neighbours on strips of 16 lines that one entry lists with 8: with the draw's own `lines` no spot inside a strip is asked about and the
    unlisted strip behind them still is; the sheet puts the two strips of a figure together."""
    from skoolkit.z80 import Assembler
    ram, a = bytearray(49152), 0x8000
    for op in ['EI', 'HALT', 'LD HL,36864', 'LD BC,2120', 'CALL 33024', 'LD HL,36899', 'LD BC,2376', 'CALL 33024', 'JR 32769']:
        b = Assembler().assemble(op, a)
        ram[a - 0x4000:a - 0x4000 + len(b)] = bytes(b)
        a += len(b)
    ram[0x4100] = 0xC9
    for k in range(16):
        for strip in (0x5000, 0x5023, 0x5043):           # mask and dots, line by line; the third one is in no entry
            ram[strip + 2 * k:strip + 2 * k + 2] = bytes((0x81 ^ (k & 7), 0x18 + (strip + k) % 7))
    rec = _play(folder, 'lengths', ram, 10, ['pc=32768', 'sp=65000'])
    q = dict(design, player='man', figures=[{'name': 'man', 'kind': 'man', 'picture': ['0x9000', '0x9023'], 'width': 1, 'lines': 8, 'planes': ['mask', 'ink'],
                                             'by': 'byte', 'colour': 'white'}], not_pictures=[], loop='0x8001')
    draw, path, bad = {'at': 0x8100, 'x': 'b * 8', 'y': 'c', 'picture': 'hl'}, os.path.join(folder, 'lengths.json'), []
    for draws, want in (([dict(draw, lines=16)], {0x9043}), ([draw], {0x9010, 0x9013, 0x9033})):
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(dict(q, draws=draws), f)
        d = Run(designfile.read(path, [rec]), os.path.join(folder, 'lengths'), lambda s: None)
        d.step('neighbours', False)
        got = {a for _, a in designsteps.beside(d, designsteps.listed(d), sim.openstart(rec).mem[:0x20000], designsteps.long_ones(d))}
        if got != want or d.results[-1][1] is not False or not os.path.isfile(d.OUT + 'neighbours.png'):
            bad.append('designcheck: neighbours, strips longer than their entry (%s): %s, %s' % (draws[0].get('lines'), sorted(map(hex, got)), d.results[-1]))
        whole = designsteps.together(d, {0x9023})
        if 'lines' in draws[0] and (list(whole) != [0x9023] or whole[0x9023][0].shape != (16, 16, 3) or whole[0x9023][1] != (8, 0, 8, 16)):
            bad.append('designcheck: neighbours, the figure of two strips: %s' % [(hex(k), v[0].shape, v[1]) for k, v in whole.items()])
    return bad


def _tail_back_check(folder):
    """Step free, "tail_restored": a build that puts the tail's bytes back passes; one with a broken byte, one whose tail stands elsewhere, a program
    whose interrupt reads them first, and no build at all do not."""
    import copy
    from . import tailplace, z80tonex as zt
    bad, fill = [], lambda a: 0 if a < 0x5B00 else (a * 7 + (a >> 8) + 3) & 255
    os.makedirs(os.path.join(folder, 'out'), exist_ok=True)
    z80, nex, wrong = (os.path.join(folder, 'out', n) for n in ('back.z80', 'back.nex', 'wrong.nex'))
    tailplace._z80(z80, 0xFFF0, 0x8000, 1, fill)
    good, broken = tailplace.PlainAltrom(), copy.deepcopy(tailplace.PlainAltrom())
    zt.convert(z80, nex, quiet=True, patch=good)

    def apply_broken(snap, b=broken):
        tailplace.PlainAltrom.apply(b, snap)
        page = bytearray(b.page)
        page[b.info['restore'][0] + 3 - 0x2000] ^= 0xFF                 # not-address: the page's own place in the 48K ROM
        b.page = bytes(page)
        b.extra_banks = {b.PAGE // 2: b.page + bytes(8192)}
    broken.apply = apply_broken
    zt.convert(z80, wrong, quiet=True, patch=broken)
    start = sim.openstart(z80)
    reads = start.copy()                                     # IM 2 with a routine that reads the tail's place
    reads.reg('i', 0x90)
    reads.poke(0x90FF, 0x00, 0x92)
    reads.poke(0x9200, 0x3A, 0x10, 0x5B, 0xFB, 0xC9)
    reads.R[27] = 2
    place = '0x5B00-0x5B35'
    for what, s, g, builds, ok, word in (('put back', start, place, [nex], True, 'every byte is back'), ('a byte broken', start, place, [nex, wrong], False, '0x5B03'),
                                         ('another place', start, '0x6000-0x60FF', [nex], False, 'stands at 0x5B00'), ('no build', start, place, [], None, 'no build'),
                                         ('read by the interrupt', reads, place, [nex], False, 'an interrupt before')):
        got = designsteps.put_back(s, g, builds)
        if got[0] is not ok or word not in got[1]:
            bad.append('designcheck: free, the tail\'s bytes %s: %s' % (what, got))
    at = os.path.join(folder, 'design')
    if designsteps.tail_builds({'tail_restored': place}, at) != (place, sorted(glob.glob(os.path.join(at, '..', 'out', '*.nex')))) or designsteps.tail_builds({}, at)[0]:
        bad.append('designcheck: free, which builds prove the tail')
    return bad


def _drawn_list_check(folder, design):
    """Step list without "list": a figure drawn again in every pass stands for itself: OK, and the planted fault is caught."""
    from skoolkit.z80 import Assembler
    ram = bytearray(49152)
    for a, lines in ((0x8100, ['LD HL,18437', 'LD DE,36864', 'LD B,8', 'LD A,(DE)', 'LD (HL),A', 'INC DE', 'INC H', 'DJNZ 33032', 'RET']),
                     (0x8000, ['EI', 'HALT', 'CALL 33024', 'NOP', 'JR 32769'])):
        for op in lines:
            b = Assembler().assemble(op, a)
            ram[a - 0x4000:a - 0x4000 + len(b)] = bytes(b)
            a += len(b)
    ram[0x5000:0x5008] = bytes((0xFF, 0x81, 0xBD, 0xA5, 0xA1, 0xBD, 0x81, 0xFF))
    ram[0x1800:0x1B00] = bytes([0x38]) * 768
    q = dict(design, player='one', figures=[{'name': 'one', 'kind': 'one', 'picture': 0x9000, 'width': 1, 'lines': 8, 'planes': ['ink'], 'colour': 'black'}],
             draws=[{'at': 0x8100, 'x': 40, 'y': 64, 'picture': 0x9000}], proof={'start': 0x8001, 'shown': 0x8005})
    q.pop('in_play')
    path, bad = os.path.join(folder, 'drawnlist.json'), []
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(q, f)
    rec = _play(folder, 'drawnlist', ram, 30, ['pc=32768', 'sp=65000'])
    for plant, word in ((False, 'drawn in the pass'), (True, 'CAUGHT')):
        ok, text = check(path, [rec], 'list', plant, out=os.path.join(folder, 'drawnlist'), tell=lambda s: None)[1][-1][1:]
        if ok is not True or word not in text:
            bad.append('designcheck: list, the draws as the list%s: %s %s' % (', planted' if plant else '', ok, text))
    # a model that breaks in a step: the answer names its line, not only the step
    with open(os.path.join(folder, 'broken.py'), 'w', encoding='utf-8') as f:
        f.write('def check(fault, sink=None):\n    return None[0]\n')
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(dict(q, model='broken.py', proof={'model': True}), f)
    said = check(path, [rec], 'faults', out=os.path.join(folder, 'broken'), tell=lambda s: None)[1][-1]
    if said[1] is not None or 'the design\'s model broken.py line 2 (check)' not in said[2]:
        bad.append('designcheck: a model that breaks: %s' % (said,))
    # a model's own proof that never reads the draws: a listed address 2 bytes off is still found
    with open(os.path.join(folder, 'blind.py'), 'w', encoding='utf-8') as f:
        f.write('import collections\n\n\ndef stops():\n    return sorted(design.draw_at)\n\n\ndef check(fault, sink=None):\n    return Blind()\n\n\nclass Blind:\n'
                '    S, notes = collections.Counter(p=1), []\n\n    def hit(self, n, m):\n        self.S["p"] = 1\n')
    for at, ok in ((0x9000, True), (0x9002, False)):
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(dict(q, model='blind.py', proof={'model': True}, figures=[dict(q['figures'][0], picture=at)]), f)
        rows = check(path, [rec], 'proof', out=os.path.join(folder, 'blind'), tell=lambda s: None)[1]
        if (False not in [r[1] for r in rows]) is not ok:
            bad.append('designcheck: proof by a model that reads no draws, figure listed at %04X: %s' % (at, rows))
    return bad


def _holes_check(folder, design, rec, at):
    """Sprites measured or declared; the frame of the recording's machine; a model that hides a field; stops of a walk; a side declared away."""
    bad, path = [], os.path.join(folder, 'holes.json')

    def ask(steps, rec=rec, **change):
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(dict(design, **change), f)
        rows = check(path, [rec], steps, out=os.path.join(folder, 'holes'), tell=lambda s: None)[1]
        return {s: (ok, text) for s, ok, text in rows}

    def want(what, got, ok, word):
        if got[0] is not ok or word not in got[1]:
            bad.append('designcheck: %s: %s' % (what, got))
    wide = [dict(f, width=16, lines=128) for f in design['figures']]
    want('paint, measured', ask('paint,proof', most_figures=70)['paint'], True, 'measured in the replay: 4 at most')
    want('paint, measured with a proof that fails', ask('paint,proof', most_figures=70, draws=[dict(design['draws'][0], x='b * 8 + 1')])['paint'],
         None, 'not trusted')
    want('paint, over 128 measured', ask('paint,proof', figures=wide)['paint'], False, 'measured in the replay')
    want('paint, a grid', ask('paint', most_figures=70, sprites={'grid': [12, 10]})['paint'], True, '120 sprites')
    want('paint, a grid too large', ask('paint', sprites={'grid': [12, 11]})['paint'], False, '132 sprites')
    m = sim.openstart(rec)
    m.poke(0x4000, *np.random.RandomState(1).randint(0, 256, 6144).tolist())
    same = [designfile.Window({'start': 1, 'shown': 2, **q}).bits(m) for q in ({}, {'buffer': 0x4000, 'rows': 'screen'})]
    one = designfile.Design(design, [rec], folder).figures[0]
    if (same[0] != same[1]).any() or any((np.asarray(a) != np.asarray(b)[:, ::-1]).any() for a, b in zip(one.decode(m.view(), 0x4000), one.turned().decode(m.view(), 0x4000))):
        bad.append('designfile: a buffer laid out like the screen, or a picture turned left to right')
    room = made_up(folder, 40, 'room', [0x3D] * 7 + [0x3C] * 11 + [0x3D] * 14)[0]     # the guard stands in a room of green ink, most scenery is cyan
    alone = made_up(folder, 40, 'alone', [0x3D] * 12 + [0x3C] * 2 + [0x3D] * 18)[0]
    want('kinds, a guard in its room\'s ink', ask('kinds', room)['kinds'], True, 'beside them: guard')
    want('kinds, a guard in an ink of its own', ask('kinds', alone)['kinds'], False, 'guard is green')
    white = dict(design['figures'][1], colour='white')        # on white paper
    with open(os.path.join(folder, 'owns.py'), 'w', encoding='utf-8') as f:
        f.write('from collections import Counter\n\n\ndef kind_colours():\n    return {"runner": Counter({0: 100}), "guard": Counter({7: 100})}, Counter({4: 100})\n')
    for what, guard, more, ok, word in (('in the colour of its paper', white, {}, None, 'WARNING, a colour lost on what it stands on'),
                                        ('with a reason', dict(white, colour_why='it blinks'), {}, True, 'it blinks'),
                                        ('in its own colour', white, {'model': 'owns.py'}, True, 'its own colour in the original')):
        want('colour, a guard ' + what, ask('colour', room, figures=[design['figures'][0], guard], **more)['colour'], ok, word)
    dark = [dict(design['figures'][0], name='dark', picture='0xB200')]
    for black, ok in ((False, None), (True, True)):
        want('sheet, a black picture', ask('sheet', figures=design['figures'] + [dict(dark[0], black=black)])['sheet'], ok, 'pictures')
    want('paint, Layer 2', ask('paint', most_figures=70, sprites={'layer2': 'drawn there'})['paint'], True, 'drawn there')
    never = {k: 'the field ends inside it' for k in ('x248', 'over', 'left', 'hidden')}
    want('edges, sides declared away', ask('edges', edges={'never': never})['edges'], True, 'the field ends inside it')
    want('edges, declared away but seen', ask('edges', edges={'area': [0, 100], 'never': never})['edges'], False, 'declared not to occur but seen')
    seen, real, judged = [], sim.openstart, designfile.judge
    try:
        designfile.judge = lambda ev, *a: seen.append(a) or judged(ev, *a)
        for is128, pentagon in ((False, False), (True, False), (True, True)):
            def opened(p, is128=is128, pentagon=pentagon):
                m = real(p)
                m.is128, m.pentagon = is128, pentagon
                return m
            sim.openstart = opened
            designfile.Design(design, [rec], folder).beam(designfile.Fault())
    finally:
        sim.openstart, designfile.judge = real, judged
    if seen != [(224, 69888, 64), (228, 70908, 63), (224, 71680, 80)]:
        bad.append('designfile.beam: line, frame and top of a 48K, a 128K and a Pentagon: %s' % seen)
    from skoolkit.snapshot import Snapshot
    from . import formats
    made = os.path.join(folder, 'made.z80')
    for hw, line in ((4, '128K'), (9, 'Pentagon')):
        with open(made, 'wb') as f:
            f.write(formats.made_z80(b'\0', hw=hw))
        m = sim.load(Snapshot.get(made))
        if m.times != sim.TIMES[line] or m.copy().times != m.times:
            bad.append('designsim.load: hardware %d of a .z80 has the frame %s' % (hw, m.times))
    with open(os.path.join(folder, 'hides.py'), 'w', encoding='utf-8') as f:
        f.write('def window(d):\n    return d\n')
    try:
        ask('names', model='hides.py')
        bad.append('designcheck: a model function "window" was accepted')
    except designfile.Bad as e:
        if 'rename the function' not in str(e):
            bad.append('designcheck: a model function "window": %s' % e)
    count, loop = [], at[0x8000, 3]                           # behind the HALT: a stop on it is passed at every repeat, 17,000 a frame

    def hit(n, m):
        count.append(n)
        sim.play(m.copy(), 1, [loop], lambda f, q: False)
    sim.walk(rec, [loop], hit)
    if len(count) < 5:
        bad.append('designsim: a play inside a walk ends the walk\'s stops: %d passes' % len(count))
    # a value left in B goes through EXX and is never read: no fault; the same value on the stack; read after all; code of two banks
    ram = bytearray(49152)
    ram[0x4000:0x400B] = bytes([0xF3, 0x01, 0, 0, 0xD9, 0x00, 0xD9, 0x06, 1, 0x18, 0xF6])   # DI: LD BC,0 / EXX / NOP / EXX / LD B,1 / JR
    exx = _play(folder, 'exx', ram, 4, ['pc=32768', 'sp=65000'])
    want('exits, a claim before EXX', ask('exits', exx, hooks=[], unused_behind={'0x8004': 'b', '0x8005': 'a'})['exits'], True, 'never read')
    for name, last, ok, word in (('pushed', 0x00, True, 'only lay on a stack'), ('pushed_read', 0x77, False, 'a at 0x8006 is read')):
        ram = bytearray(49152)                           # DI: LD HL,9000 / LD A,1 / NOP / PUSH AF / NOP / POP AF / NOP or LD (HL),A / XOR A / JR
        ram[0x4000:0x400F] = bytes([0xF3, 0x21, 0, 0x90, 0x3E, 1, 0x00, 0xF5, 0x00, 0xF1, last, 0xAF, 0x18, 0xF6, 0])
        run = _play(folder, name, ram, 4, ['pc=32768', 'sp=65000'])
        want('exits, a claimed value %s' % name, ask('exits', run, hooks=[], unused_behind={'0x8006': 'a', '0x8008': 'l' if ok else 'a'})['exits'], ok, word)
    from . import designstep_start, rzx
    ram[0x4000:0x4009] = bytes([0xFB, 0x3E, 0xDF, 0xDB, 0xFE, 0x76, 0x18, 0xF9, 0])          # EI: LD A,DF / IN A,(FE) / HALT / JR
    for hw in ('48K', 'Pentagon'):                       # the recording's own keys, where SkoolKit names no machine too
        keyed = _play(folder, 'keyed', ram, 12, ['pc=32768', 'sp=65000'], lambda n: {'P'} if 4 <= n < 8 else ()) if hw == '48K' else _pentagon(folder)
        try:
            had = designstep_start.own_keys(keyed, 12)
        except Exception as e:                           # noqa: BLE001 - the fault this looks for
            had = str(e)
        if ':P' not in had or hw == '48K' and had != rzx.start_keys(keyed, 12)[0]:
            bad.append('designcheck: start, the keys of a %s recording: %s' % (hw, had))
    got = check(path, [run], 'exits', True, os.path.join(folder, 'holes'), lambda s: None)[1][-1]          # pushed_read: a is read, a real fault
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(dict(design, hooks=[], unused_behind={'0x800D': 'f'}), f)
    ram[0x4000:0x4010] = bytes([0xF3, 0x21, 0, 0x90, 0x3E, 1, 0x77, 0x01, 0, 0, 0x11, 0, 0, 0x00, 0x18, 0xF1])   # nothing is read behind the place
    more = check(path, [_play(folder, 'unread', ram, 4, ['pc=32768', 'sp=65000'])], 'exits', True, os.path.join(folder, 'holes'), lambda s: None)[1][-1]
    if not got[1] or not more[1] or '0x8006' not in more[2]:
        bad.append('designcheck: exits, its planted fault: %s, %s' % (got, more))
    return bad + _banks_check(folder, design)


def _pentagon(folder):
    """A program that reads the row of P, recorded on a Pentagon (hardware 9 of its .z80) -> the recording"""
    from . import formats, rzx
    code = bytes([0x3E, 0xDF, 0xDB, 0xFE, 0x18, 0xFA])   # LD A,DF / IN A,(FE) / JR
    out = os.path.join(folder, 'pentagon.rzx')
    rzx.write_rzx(out, [(formats.made_z80(code, hw=9), [(30, bytes([0xFE if 4 <= n < 8 else 0xFF] * 10)) for n in range(12)])])
    return out


def _banks_check(folder, design):
    """One address, code of two banks: 0xC000 in bank 0 (its B is not read) and in bank 1 (its B goes to memory)."""
    bad, path, ram = [], os.path.join(folder, 'banks.json'), bytearray(0x20000)
    code = [0xF3]                                        # DI / loop: LD BC,7FFD / LD A,bank+16 / OUT (C),A / LD B,3 / CALL C000, for 0 and 1 / JR loop
    for bank in (0, 1):
        code += [0x01, 0xFD, 0x7F, 0x3E, 16 + bank, 0xED, 0x79, 0x06, 3, 0xCD, 0x00, 0xC0]
    ram[0x8000:0x8000 + len(code) + 2] = bytes(code + [0x18, 256 - 26])
    ram[0:4], ram[0x4000:0x4005] = bytes([0, 0, 0, 0xC9]), bytes([0, 0x78, 0x32, 0, 0x90])
    ram[0x4005] = 0xC9
    rec = _play(folder, 'banks', ram, 4, ['pc=32768', 'sp=49000'], state=['7ffd=16'])
    for place, claim, ok, word in (('0xC000', 'b', None, 'bank 0 and bank 1'), ('bank0:0xC000', 'b', True, 'nothing changed'), ('bank1:0xC000', 'b', False, 'b at 0xC000 is read')):
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(dict(design, hooks=[place], unused_behind={place: claim}), f)
        got = check(path, [rec], 'exits', out=os.path.join(folder, 'banks'), tell=lambda s: None)[1][-1]
        if got[1] is not ok or word not in got[2]:
            bad.append('designcheck: exits, code of two banks, %s: %s' % (place, got[1:]))
    try:
        designfile.num('bank1:0x9000')
        bad.append('designfile: a bank below 0xC000 was accepted')
    except designfile.Bad:
        pass
    return bad


def _turned_check(folder, design):
    """Step constant on a program that turns its picture left to right in place every frame: `mirrored` allows that and nothing else."""
    from skoolkit.z80 import Assembler
    bad = []

    def ask(name, extra, mirrored):
        ram, a, at = bytearray(49152), 0x8000, []
        ram[0x5000:0x5008] = bytes([0x80, 0xC0, 0xE0, 0xF0, 0x88, 0x84, 0x82, 0xFE])
        for op in ['EI', 'HALT', 'LD HL,36864', 'LD B,8', 'LD C,(HL)', 'LD D,8', 'RLC C', 'RRA', 'DEC D', 'JR NZ,32778', 'LD (HL),A', 'INC HL', 'DJNZ 32775'] \
                + extra + ['NOP', 'JR 32769']:
            b = Assembler().assemble(op, a)
            ram[a - 0x4000:a - 0x4000 + len(b)] = bytes(b)
            at.append(a)
            a += len(b)
        q = dict(design, player='one', draws=[{'at': at[-2], 'x': 80, 'y': 80, 'picture': 0x9000}], hooks=[], constant=[], figures=[
            dict({'name': 'one', 'kind': 'one', 'picture': 0x9000, 'width': 1, 'lines': 8, 'planes': ['ink'], 'colour': 'black'}, **({'mirrored': True} if mirrored else {}))])
        path = os.path.join(folder, 'turned.json')
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(q, f)
        d = Run(designfile.read(path, [_play(folder, name, ram, 12, ['pc=32768', 'sp=65000'])]), os.path.join(folder, 'turned'), lambda s: None)
        d.step('constant', False)
        return d.results[-1][1], d.results[-1][2]
    for name, extra, mirrored, ok, word in (('turned', [], True, True, 'turned'), ('turned_not_said', [], False, False, 'written from'),
                                            ('turned_wrong', ['LD HL,36871', 'INC (HL)'], True, False, 'neither as loaded nor its mirror')):
        got = ask(name, extra, mirrored)
        if got[0] is not ok or word not in got[1]:
            bad.append('designcheck: constant, %s: %s' % (name, got))
    return bad


def _repairs_check(folder, design):
    """Step constant: a table damaged and put back every pass (`repaired`), and one loaded for each level (`loaded`): both kept to and both broken."""
    from skoolkit.z80 import Assembler
    bad, path = [], os.path.join(folder, 'repairs.json')
    spoil, level = ['LD HL,40960', 'LD A,(HL)', 'LD (HL),0', 'LD (HL),A'], ['LD HL,37120', 'INC (HL)', 'LD A,(HL)', 'AND 252', 'LD (37121),A', 'LD (40961),A']
    for name, lines, field, ok, word in (
            ('repaired', spoil, 'repaired', True, 'put back'), ('repaired_not', spoil + ['LD HL,37120', 'INC (HL)', 'LD A,(HL)', 'LD (40960),A'], 'repaired', False, 'written from'),
            ('repaired_wrong', spoil[:3] + ['INC A', spoil[3]], 'repaired', False, 'not as at the start'), ('repaired_unsaid', spoil, None, False, 'written from'),
            ('loaded', level, 'loaded', True, 'each with a new level'), ('loaded_twice', level[:3] + ['LD (40961),A', 'AND 252', 'LD (37121),A'], 'loaded', False, 'once per level'),
            ('loaded_one_level', ['NOP'], 'loaded', None, 'proven for this level only'), ('loaded_unsaid', level, None, False, 'written from')):
        ram, a, at = bytearray(49152), 0x8000, []
        ram[0x6000:0x6010] = bytes([0x5A, 0] * 8)
        for op in ['EI', 'HALT'] + lines + ['NOP', 'JR 32769']:
            b = Assembler().assemble(op, a)
            ram[a - 0x4000:a - 0x4000 + len(b)] = bytes(b)
            at.append(a)
            a += len(b)
        q = dict(design, hooks=[], constant=['0xA000-0xA00F'], draws=[{'at': at[-2], 'x': 80, 'y': 80, 'picture': 0x9400}])
        if field:
            q[field] = {'by': at[2 + len(spoil) - 1 + (name == 'repaired_wrong')], 'at': at[-2]} if field == 'repaired' else [{'range': '0xA001-0xA001', 'level': 'peek(0x9101)'}]
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(q, f)
        d = Run(designfile.read(path, [_play(folder, name, ram, 12, ['pc=32768', 'sp=65000'])]), os.path.join(folder, 'repairs'), lambda s: None)
        d.step('constant', False)
        if d.results[-1][1] is not ok or word not in d.results[-1][2]:
            bad.append('designcheck: constant, %s: %s' % (name, d.results[-1][1:]))
    return bad


def _waits_check(folder, design):
    """The steps loops and start, and a write to the ROM: a program that waits for SPACE, then plays; every 16th pass a fade of 5 frames runs
    with the HALT of a routine of its own and draws too; LDIR once writes past 0xFFFF."""
    from skoolkit.z80 import Assembler
    bad, ram, at = [], bytearray(49152), {}

    def asm(a, lines):
        for i, op in enumerate(lines):
            b = Assembler().assemble(op, a)
            ram[a - 0x4000:a - 0x4000 + len(b)] = bytes(b)
            at[len(at)] = a
            a += len(b)
        return a
    asm(0x8100, ['LD (18432),A', 'RET'])                 # the drawing
    asm(0x8110, ['HALT', 'RET'])
    a = asm(0x8000, ['EI', 'HALT', 'LD A,127', 'IN A,(254)', 'RRA', 'JR C,32769', 'LD HL,36864', 'LD DE,65534', 'LD BC,4', 'LDIR'])
    ldir, loop = a - 2, a
    a = asm(a, ['HALT', 'CALL 33024', 'HALT', 'LD HL,36608', 'INC (HL)', 'LD A,(HL)', 'AND 15', 'JR NZ,%d' % loop, 'LD B,5'])
    fade = a
    asm(a, ['CALL 33040', 'CALL 33024', 'DJNZ %d' % a, 'JR %d' % loop])
    path = os.path.join(folder, 'waits.json')

    def ask(step, rec, plant=False, **q):
        q = dict(design, draws=[{'at': 0x8100, 'x': 0, 'y': 0, 'picture': '0x9400'}], hooks=[0x8100], in_play='peek(0x8F00) > 0', **dict({'rom_ok': []}, **q))
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(q, f)
        d = Run(designfile.read(path, [rec]), os.path.join(folder, 'waits'), lambda s: None)
        d.step(step, plant)
        return d.results[-1][1:]
    rec = _play(folder, 'waits', ram, 200, ['pc=32768', 'sp=65000'], lambda n: ['SPACE'] if 20 <= n < 30 else [])
    good = {hex(fade): 'one copy a frame, 20,000 T to spare'}
    for what, step, plant, q, ok, word in (
            ('the fade is named by its CALL', 'loops', False, dict(loop=loop), None, '0x%04X: ' % fade),
            ('declared', 'loops', False, dict(loop=loop, loops=good), True, '1 more, all declared'),
            ('another declared', 'loops', False, dict(loop=loop, loops={'0x9000': 'one two three'}), False, '1 loops'),
            ('no reason given', 'loops', False, dict(loop=loop, loops={hex(fade): 'ok'}), False, '1 loops'),
            ('not answered', 'ready', False, dict(ready=None), False, 'not answered'),
            ('ready-made', 'ready', False, dict(ready=True), True, 'ready before play'),
            ('drawn in play, no reason', 'ready', False, dict(ready={'run_time': 'it is easier'}), False, 'under 6 words'),
            ('drawn in play, its reason', 'ready', False, dict(ready={'run_time': 'the game turns the body by a table of angles, 4,096 pictures'}), True, 'table of angles'),
            ('made at the level load', 'ready', False, dict(ready={'before_play': 'all pictures of a level, at its load'}), True, 'before play'),
            ('one kind in play', 'ready', False, dict(ready={'run_time': {'runner': 'its body is put together from cells on screen'}}), True, 'runner: its body'),
            ('a kind that is none', 'ready', False, dict(ready={'run_time': {'ghost': 'its body is put together from cells on screen'}}), False, 'the kind of no figure'),
            ('its plant', 'ready', True, dict(ready=True), True, 'CAUGHT'),
            ('its plant', 'loops', True, dict(loop=loop, loops=good), True, 'CAUGHT'),
            ('a write to the ROM', 'rom', False, {}, False, 'WRITES to 0x0000..0x0001'),
            ('a write to the ROM declared', 'rom', False, dict(rom_writes={hex(ldir): 'the hook keeps ROM there'}, rom_ok=[0x38]), True, 'all declared'),
            ('no start keys', 'start', False, dict(loop=loop), None, 'lead into play'),
            ('the start key', 'start', False, dict(loop=loop, start=dict(keys='20-25:SPACE', frames=240)), True, ''),
            ('a start key that does nothing', 'start', False, dict(loop=loop, start=dict(keys='20-25:ENTER', frames=240)), False, 'stood still'),
            ('its plant', 'start', True, dict(loop=loop, start=dict(keys='20-25:SPACE', frames=240)), True, 'CAUGHT')):
        got = ask(step, rec, plant, **q)
        if got[0] is not ok or word not in got[1]:
            bad.append('designcheck: %s, %s: %s' % (step, what, got))
    return bad


def _frame_end_check(folder):
    """A frame of a recording that ends just before a HALT, and one that ends inside it: the replay goes the way of SkoolKit's own."""
    from skoolkit.z80 import Assembler
    from skoolkit.snapshot import write_snapshot
    from . import rzx
    bad, ram, a = [], bytearray(49152), 0x8000
    for op in ['EI', 'INC A', 'LD (36864),A', 'HALT', 'INC B', 'LD HL,36865', 'LD (HL),B', 'JR 32769']:
        b = Assembler().assemble(op, a)
        ram[a - 0x4000:a - 0x4000 + len(b)] = bytes(b)
        a += len(b)
    ram[0x51FF:0x5201], ram[0x5300:0x5302] = b'\x00\x93', b'\xFB\xC9'      # IM 2, I = 0x91: the interrupt is EI / RET at 0x9300
    z80, out = os.path.join(folder, 'end.z80'), os.path.join(folder, 'end.rzx')
    write_snapshot(z80, list(ram), ['pc=32768', 'sp=65000', 'i=145'], ['im=2', 'iff=1', 'border=0'])
    with open(z80, 'rb') as f:
        rzx.write_rzx(out, [(f.read(), [(3, b''), (40, b'')] + [(n, b'') for n in (8, 9, 8, 40)] * 4)])
    want = []
    rzx.scan(out, lambda n, mem: want.append((mem[36864], mem[36865], mem[64998], mem[64999])))
    got = []
    e = sim.replay(out, each=lambda n, m: got.append(tuple(m.peek(a) for a in (36864, 36865, 64998, 64999))))[3]
    same = [q[:2] for q in got] == [q[:2] for q in want] and [q[2:] for q in got[:-1]] == [q[2:] for q in want[1:]]      # SkoolKit is asked before the interrupt
    if e or not same or len({q[2] for q in got}) < 2:
        bad.append('designsim: frames that end at a HALT: %s, SkoolKit %s (%s)' % (got[:4], want[:4], e))
    n = len(sim.recframes(out))                          # the same file name with another recording in it
    with open(z80, 'rb') as f:
        rzx.write_rzx(out, [(f.read(), [(40, b'')] * 5)])
    if (n, len(sim.recframes(out))) != (18, 5):
        bad.append('designsim: a file name used again gives the recording before: %d frames, then %d' % (n, len(sim.recframes(out))))
    return bad


def _nop(rec):
    """The address of the NOP of _standing's loop"""
    m = sim.openstart(rec)
    return next(a for a in range(0x8010, 0x8100) if m.peek(a) == 0 and m.peek(a + 1) == 0x3E)


def _core_check(rec):
    """The marks against SkoolKit's Python simulator: every instruction form from random states reads and writes what `access` says."""
    from skoolkit.simulator import Simulator
    rnd, bad = np.random.RandomState(5), []
    log = []

    class Seen(list):
        def __getitem__(self, a):
            if type(a) is int:
                log.append(('r', a))
            return list.__getitem__(self, a)

        def __setitem__(self, a, v):
            if type(a) is int:
                log.append(('w', a))
            list.__setitem__(self, a, v)
    mem = Seen([0] * 65536)
    s = Simulator(mem, {}, config={'int_active': 0})
    forms = [(i,) for i in range(256) if i not in (0xCB, 0xDD, 0xED, 0xFD)] + [(p, i) for p in (0xCB, 0xED, 0xDD, 0xFD) for i in range(256)]
    forms += [(p, 0xCB, 5, i) for p in (0xDD, 0xFD) for i in range(256)]
    for code in forms:
        if code[0] in (0xDB, 0xD3, 0x76) or code[0] == 0xED and (code[1] & 0xC7 in (0x40, 0x41) or code[1] in (0xA2, 0xA3, 0xAA, 0xAB, 0xB2, 0xB3, 0xBA, 0xBB)):
            continue                                     # ports
        for _ in range(4):
            b = (list(code) + rnd.randint(0x40, 0x70, 4).tolist())[:4]
            list.__setitem__(mem, slice(0x9000, 0x9004), b)
            R = s.registers
            R[:16] = rnd.randint(0x40, 0x70, 16).tolist()
            R[1], R[12], R[13], R[24], R[26] = int(rnd.randint(256)), 0x7000 + int(rnd.randint(4096)), 0, 0x9000, 0
            n, r, w = sim.access(b)
            want = set()
            for k, f in (('r', r), ('w', w)):
                v = f(R) if f else None
                want |= {(k, (v[0] + i) & 0xFFFF) for i in range(v[1])} if v else set()
            log.clear()
            s.opcodes[b[0]]()
            got = {q for q in log if not 0x9000 <= q[1] < 0x9004}
            if got != want:
                bad.append('designsim.access: %s: %s, SkoolKit %s' % (' '.join('%02X' % x for x in code), sorted(want), sorted(got)))
                break
    a, b = sim.Cov(), sim.replay(rec)
    if sim.replay(rec, a)[0].mem.tobytes() != b[0].mem.tobytes() or b[3]:
        bad.append('designsim: the marked replay ends in another state than the plain one')
    return bad


def _made(folder, name, parts, frames, held=None, registers=('pc=32768', 'sp=65000'), poke=()):
    """A program {address: [instructions]} -> its recording"""
    from skoolkit.z80 import Assembler
    ram = bytearray(49152)
    for a, lines in parts.items():
        for op in lines:
            b = Assembler().assemble(op, a)
            ram[a - 0x4000:a - 0x4000 + len(b)] = bytes(b)
            a += len(b)
    for a, b in poke:
        ram[a - 0x4000:a - 0x4000 + len(b)] = bytes(b)
    return _play(folder, name, ram, frames, list(registers), held)


def _ask(folder, design, rec, step, plant=False):
    path = os.path.join(folder, 'asked.json')
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(design, f)
    return check(path, [rec], step, plant, os.path.join(folder, 'asked'), lambda s: None)[1][-1][1:]


def _wanted(bad, what, got, ok, *words):
    if got[0] is not ok or any(w not in got[1] for w in words):
        bad.append('designcheck: %s: %s, wanted %s %s' % (what, got, ok, words))


def _hooks_check(folder, design, rec):
    """The step hooks: a second way into a hooked routine, a named place no hook reaches, a drawing left out with no times."""
    bad = []
    base = {k: v for k, v in design.items() if k not in ('changes', 'timing', 'drawers')}
    # 0x8100: LD A,1 / 0x8102: LD (9000),A / RET; called at the top (past nothing), past its first instruction, and by JP (HL)
    routine = {0x8100: ['LD A,1', 'LD (36864),A', 'RET'], 0x8120: ['LD (36865),A', 'RET'], 0x8140: ['JP (HL)']}
    two = _made(folder, 'ways', {**routine, 0x8000: ['EI', 'HALT', 'CALL 33024', 'CALL 33026', 'CALL 33056', 'JR 32769']}, 6)
    q = dict(base, hooks=['0x8100'])
    _wanted(bad, 'hooks, a call past the hook', _ask(folder, q, two, 'hooks'), False, '0x8005 enters at 0x8102, past the hook 0x8100')
    _wanted(bad, 'hooks, that call answered', _ask(folder, dict(q, other_ways={'0x8005': 'patched too'}), two, 'hooks'), True)
    _wanted(bad, 'hooks, that call hooked', _ask(folder, dict(q, hooks=['0x8100', '0x8005']), two, 'hooks'), True)
    jumped = _made(folder, 'jumped', {**routine, 0x8000: ['EI', 'HALT', 'CALL 33024', 'LD HL,33026', 'CALL 33088', 'JR 32769']}, 6)
    _wanted(bad, 'hooks, a computed jump past the hook', _ask(folder, q, jumped, 'hooks'), None, 'RET at 0x8105', 'no hook before it')
    named = dict(q, hidden={'0x8120': 'sprites off here'}, other_ways={'0x8005': 'patched too'})
    _wanted(bad, 'hooks, a named place no hook reaches', _ask(folder, named, two, 'hooks'), False, 'hidden 0x8120')
    _wanted(bad, 'hooks, that place said to need none', _ask(folder, dict(named, no_hook={'0x8120': 'scenery only'}), two, 'hooks'), True)
    _wanted(bad, 'hooks, a hook in the routine', _ask(folder, dict(named, hidden={'0x8102': 'sprites off'}), two, 'hooks'), True)
    _wanted(bad, 'hooks, its text names a hook', _ask(folder, dict(named, hidden={'0x8120': 'off at 0x8100'}), two, 'hooks'), True)
    told_ = dict(named, hidden={}, changes={'0x8120': 'the other routine'})
    _wanted(bad, 'hooks, a change only described', _ask(folder, told_, two, 'hooks'), True)
    _wanted(bad, 'hooks, a change said to be work', _ask(folder, dict(told_, changes={'0x8120': {'work': 'sprites off'}}), two, 'hooks'), False, 'changes 0x8120')
    _wanted(bad, 'hooks, "readers" with the answer that the dots stay', _ask(folder, dict(told_, readers={'kept': 'no hook changes a screen write'}), two, 'hooks'), True)
    left = dict(base, hooks=design['hooks'] + [0x8200])
    _wanted(bad, 'hooks, a draw left out with no times', _ask(folder, left, rec, 'hooks'), None, '"pace": {"0x8200": {"2x16": ')
    _wanted(bad, 'hooks, the times given', _ask(folder, dict(left, pace={'0x8200': {'2x16': 1}}), rec, 'hooks'), True)
    return bad


def _menu_check(folder, design):
    """The step start: "in_play" true in the menu, before a game and after one; a snapshot that stands in the ROM."""
    bad = []

    def program(clear):
        menu = ['EI', 'LD HL,16384', 'LD DE,16385', 'LD BC,511', 'LD (HL),85', 'LDIR', 'HALT', 'LD A,223', 'IN A,(254)', 'BIT 0,A', 'JR NZ,32782']
        game = ['LD A,1', 'LD (36864),A', 'LD HL,16384', 'LD DE,16385', 'LD BC,511', 'LD (HL),15', 'LDIR', 'LD B,40', 'HALT', 'CALL 33024', 'DJNZ 32811']
        return {0x8000: menu + game + (['XOR A', 'LD (36864),A'] if clear else ['XOR A', 'NOP', 'NOP', 'NOP']) + ['JP 32768'], 0x8100: ['RET']}
    keys = lambda n: {'P'} if 10 <= n < 14 else ()
    stays, cleared = (_made(folder, name, program(c), 200, keys) for name, c in (('stays', False), ('cleared', True)))
    q = dict(design, draws=[{'at': '0x8100', 'x': 0, 'y': 0, 'picture': '0x9400'}], start={'keys': '10-13:P', 'frames': 20}, in_play='peek(36864) == 1')
    q.pop('loop', None)
    _wanted(bad, 'start, "in_play" false in the menus', _ask(folder, q, cleared, 'start'), True)
    _wanted(bad, 'start, "in_play" true in the first menu', _ask(folder, dict(q, in_play='1'), cleared, 'start'), False, 'no game played', 'no key')
    _wanted(bad, 'start, "in_play" true in the menu after a game', _ask(folder, q, stays, 'start'), False, 'menu screen is back')
    back = [(60000, [0, 0x80])]                          # the return address on the stack
    rom = _made(folder, 'rom', program(True), 200, keys, ('pc=7997', 'bc=5', 'sp=60000', 'iy=23610'), back)                   # 0x1F3D: PAUSE
    brief = _made(folder, 'brief', program(True), 200, keys, ('pc=82', 'sp=60000', 'iy=23610'), back)                         # 0x0052: RET
    _wanted(bad, 'start, a ROM call that returns at once', _ask(folder, q, brief, 'start'), True)
    _wanted(bad, 'start, a snapshot in the ROM', _ask(folder, q, rom, 'start'), False, 'PC 0x1F3D', 'ROM addresses', '0x8000', 'rom_start')
    _wanted(bad, 'start, the ROM answered', _ask(folder, dict(q, rom_start='the build starts at 0x8000'), rom, 'start'), True, 'PC 0x1F3D')
    return bad


def _order_check(folder, design, rec):
    """The planted swap: found further on when the first frames show none; "no order" for figures drawn with OR, and only for them."""
    bad = []
    _wanted(bad, 'faults, the order matters only further on', _ask(folder, dict(design, fault_frames=8), rec, 'faults'), True, 'where the order matters')
    lines = PROGRAM[0x8200]
    PROGRAM[0x8200] = [y for x in lines for y in (['NOP', 'NOP', 'NOP'] if x == 'AND (IX+32)' else [x])]     # 3 bytes: the same places
    try:
        ored = made_up(folder, 40, 'ored')[0]
    finally:
        PROGRAM[0x8200] = lines
    q = dict(design, proof=dict(design['proof'], draw='or'))
    _wanted(bad, 'faults, figures drawn with OR', _ask(folder, q, ored, 'faults'), True, 'no order to prove', 'draw: or')
    wrong = [dict(design['draws'][0], x='b * 8 + (1 if b == 13 else 0)')]
    _wanted(bad, 'faults, OR and a list wrong further on', _ask(folder, dict(q, fault_frames=8, draws=wrong), ored, 'faults'), False, 'NOT NOTICED: d')
    return bad


def _gaps_check():
    """The step gaps: its places, one question for a shape that comes again, the answers it takes and those it does not"""
    from . import designstep_gaps as gaps
    bad = []
    ring = np.zeros((9, 9), np.uint8)
    ring[1, 1:8] = ring[7, 1:8] = ring[1:8, 1] = ring[1:8, 7] = 1
    slot = ring.copy()
    slot[7, 4] = 0                                       # open by one dot: a pocket
    wide = ring.copy()
    wide[7, 2:7] = 0                                     # open by five: outside, not a place
    kinds = [[k for k, _ in gaps.places(p, p)] for p in (ring, slot, wide)] + [[k for k, _ in gaps.places(wide * 0 + (np.indices((9, 9)).sum(0) == 0), np.ones((9, 9)))]]
    if kinds != [['enclosed'], ['pocket'], [], ['spill']]:
        bad.append('designcheck: gaps: the places of four made-up pictures: %s' % kinds)

    def asks(what, pictures, given, want):
        """pictures: [(address, figure, dots)]; want: (small places open, [addresses of each open question])"""
        rows = [(a, kind, gaps.places(p, p)) for a, kind, p in pictures]
        tiny, left = gaps.unanswered(rows, given, [p.shape[1] for *_, p in pictures])
        got = len(tiny), [' '.join(rows[i][0] for i, _ in g) for g in left]
        if got != want:
            bad.append('designcheck: gaps, %s: open %s, wanted %s' % (what, got, want))
    two = [('9400', 'man', ring), ('9440', 'man', slot)]
    for given, left in (({}, ['9400', '9440']), ({'9400': {'2,2': 'air'}, '9440': {'5,5': 'body: the belt'}}, []), ({'9400': {'2,2': '? enclosed, 25 dots'}, '9440': 'all 1: body: belt'}, ['9400', '9440']),
                        ({'9400': {'0,0': 'air'}, '9440': 'all 2: body: belt'}, ['9400', '9440']), ({'man': 'all 2: air: a hoop'}, ['9400', '9440']), ({'small': 'all 2: air: hoops, gaps_1.png'}, ['9400', '9440'])):
        asks('25 dots take an answer of their own: %s' % given, two, given, (0, left))

    def legs(x):
        p = np.zeros((10, 16), np.uint8)
        p[:, 3:13] = 1
        p[5:, x:x + 2] = 0
        return p
    walk = [('A000', 'man', legs(5)), ('A100', 'man', legs(6)), ('A200', 'man', legs(5)[:, ::-1]), ('A300', 'man', legs(6))]
    asks('the same legs in four pictures, a dot off and turned', walk, {}, (0, ['A000 A100 A200 A300']))
    asks('another figure', walk + [('B000', 'dog', legs(5))], {}, (0, ['A000 A100 A200 A300', 'B000']))
    asks('a picture two kinds of figure use', walk[:1] + [('A000', 'dog', legs(5))], {}, (0, ['A000 A000']))
    asks('one answer for the four', walk, {'A200': {'9,5': 'air'}}, (0, []))
    asks('two answers that differ', walk, {'A000': {'5,5': 'air'}, 'A200': {'9,5': 'body: the cloak closes'}}, (0, ['A100', 'A300']))
    far = np.zeros((10, 24), np.uint8)
    far[:, 1:23] = 1
    step = far.copy()
    far[5:, 3:5], step[5:, 8:10] = 0, 0
    asks('the same shape at another place', [('A000', 'man', far), ('A100', 'man', step)], {}, (0, ['A000', 'A100']))
    asks('a shape seen more than three pictures ago', [('A000', 'man', far)] + [('A%d00' % k, 'man', ring) for k in range(1, 5)] + [('A500', 'man', far)],
         {'A100': {'2,2': 'body'}}, (0, ['A000', 'A500']))
    eyes = ring * 0 + 1
    eyes[3, 3] = eyes[3, 5] = eyes[5, 4] = eyes[5, 5] = 0      # one dot, one dot, two dots: small and closed in
    notch = ring * 0 + 1
    notch[7:9, 4] = 0                                    # two dots open to the outside: a gap, however small
    face = [('9480', 'man', eyes), ('94C0', 'man', notch)]
    for given, want in (({}, (3, ['94C0'])), ({'9480': 'all 3: body: eyes, mouth', '94C0': 'all 1: body: hem'}, (0, ['94C0'])), ({'9480': {'dots': 'all 3: body: eyes, mouth'}, '94C0': {'4,7': 'air: between the feet'}}, (0, [])),
                        ({'small': 'all 3: body: eyes, mouth, looked at gaps_1.png'}, (0, ['94C0'])), ({'small': 'all 3: body: eyes, mouth'}, (3, ['94C0'])), ({'small': 'all 4: body: eyes, gaps_1.png'}, (3, ['94C0']))):
        asks('small places: %s' % given, face, given, want)
    if gaps.names([('9400 man', ring), ('man 1', ring), ('man 2', slot), ('9400 red', ring)]) != ['9400', 'man 1', 'man 2', '9400']:
        bad.append('designcheck: gaps: two drawings under one name')
    return bad


def _release_check(folder, design, rec):
    """The steps fields, release and tape"""
    bad = designstep_fields.selfcheck()
    from . import designstep_tape
    bad += designstep_tape.selfcheck()
    _wanted(bad, 'fields, the made-up design', _ask(folder, design, rec, 'fields'), True)
    _wanted(bad, 'fields, a name misspelt', _ask(folder, dict(design, hiden={}), rec, 'fields'), False, '"hiden"', '"hidden"')
    _wanted(bad, 'release, no start file', _ask(folder, design, rec, 'release'), None)
    _wanted(bad, 'release, the same file', _ask(folder, dict(design, snapshot=rec), rec, 'release'), True)
    _wanted(bad, 'release, planted', _ask(folder, dict(design, snapshot=rec), rec, 'release', True), True, 'CAUGHT')
    # a program with a load nobody took: LD A,(0x9000) / OR A / JR Z / .. CALL 0x0556
    loads = {0x8000: ['EI', 'HALT', 'LD A,(36864)', 'OR A', 'JR Z,32769', 'LD IX,40960', 'LD DE,4096', 'SCF', 'CALL 1366', 'JR 32769']}
    level = _made(folder, 'level', loads, 6)
    base = {k: v for k, v in design.items() if k not in ('changes', 'timing', 'drawers')}
    _wanted(bad, 'tape, a load the code leads to', _ask(folder, base, level, 'tape'), False, 'a load of 4096 bytes to 0xA000', 'the game can load here')
    _wanted(bad, 'tape, the load answered', _ask(folder, dict(base, tape={'0x8010': 'level two: its block from the .nex'}), level, 'tape'), True)
    _wanted(bad, 'tape, planted', _ask(folder, base, level, 'tape', True), True, 'CAUGHT')
    _wanted(bad, 'tape, no load', _ask(folder, design, rec, 'tape'), True, 'no tape loader')
    # the start file of another release: the code at the hook is another
    _wanted(bad, 'release, another program', _ask(folder, dict(base, snapshot=level), rec, 'release'), False, 'other code in the start file')
    return bad


def _loop_steps_check(folder, design, rec):
    """The steps that came out of the findings (2026-12-31): paging, gaps, writers, leaving, budget, compared"""
    from skoolkit.z80 import Assembler
    from . import designstep_budget as budget, designstep_compared as compared, designstep_leaving as leaving, designstep_writers as writers
    bad = []

    def ask(change, step, r=rec, plant=False):
        q = json.loads(json.dumps(design))
        change(q)
        return _ask(folder, q, r, step, plant)
    # paging: a 128K program whose interrupt writes the port; the hook at 0x8001 runs with interrupts on, the one at 0x8007 with them off
    ram = bytearray(0x20000)
    for a, text in ((0x8000, ['EI', 'LD A,1', 'HALT', 'DI', 'NOP', 'EI', 'JR 32769']), (0x9191, ['PUSH AF', 'PUSH BC', 'LD BC,32765', 'LD A,17', 'OUT (C),A', 'POP BC', 'POP AF', 'EI', 'RET'])):
        for op in text:
            b = Assembler().assemble(op, a)
            ram[0x8000 + (a & 0x3FFF):0x8000 + (a & 0x3FFF) + len(b)] = bytes(b)      # bank 2
            a += len(b)
    ram[0x8000 + 0x1000:0x8000 + 0x1101] = b'\x91' * 257
    rec128 = _play(folder, 'paged', ram, 12, ['pc=32768', 'sp=49152', 'i=144'], state=('im=2', '7ffd=16'))
    page = {'slot': 1, 'mapped': 'hook'}
    # a fault of a short step ends the run before the long ones, all short ones told
    path = os.path.join(folder, 'early.json')
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(dict(design, tail='0xC100-0xC17F', sites=['copier', 'copier.b']), f)
    for anyway, plan in ((False, ['names', 'free']), (True, ['names', 'free', 'edges'])):
        got = [q for q, *_ in check(path, [rec], 'edges,free,names', tell=lambda s: None, out=os.path.join(folder, 'early'), anyway=anyway)[1]]
        if got != plan:
            bad.append('designcheck: a fault in a short step, anyway %s: ran %s, wanted %s' % (anyway, got, plan))
    for what, more, word in (('hooks and no word where they live', {}, 'FAULT'), ('a page mapped always', {'pages': [{'slot': 1}]}, 'FAULT'), ('slot 2 is kept', {'pages': [{'slot': 2}]}, 'OK'),
                             ('mapped in a hook with interrupts on', {'pages': [page]}, 'FAULT'), ('interrupts kept off', {'pages': [dict(page, interrupts='off')]}, 'OK'),
                             ('only the hook where they are off', {'pages': [dict(page, hooks=['0x8005'])]}, 'OK'), ('the write is answered', {
                                 'pages': [page], 'writes_7ffd': {'0x9198': 'the veneer puts the page back'}}, 'OK'),
                             ('the alternate ROM the writes select', {'pages': [{'slot': 1, 'alt_rom': 1}]}, 'OK'), ('the one they do not', {'pages': [{'slot': 1, 'alt_rom': 0}]}, 'FAULT'),
                             ('free memory in slot 1', {'free': ['0x3000-0x30FF']}, 'FAULT')):
        got = ask(lambda q: q.update({'hooks': ['0x8001', '0x8005'], 'rom_free': [], 'free': ['0xB000-0xB0FF'], **more}), 'paging', rec128)
        _wanted(bad, 'paging, ' + what, got, {'OK': True, 'FAULT': False}[word])
    got = ask(lambda q: q.update(pages=[{'mapped': 'hook'}]), 'paging', rec128)
    _wanted(bad, 'paging, an entry with no slot', got, False, 'has no "slot"')
    got = ask(lambda q: None, 'paging')
    _wanted(bad, 'paging, a 48K program', got, True)
    got = ask(lambda q: None, 'gaps', plant=True)
    _wanted(bad, 'gaps, no place to plant with', got, None)
    # leaving: the ways out of a run of frames
    for played, ways in (([1] * 20, []), ([1] * 5 + [0] * 12, [6]), ([1, 0, 0, 1] * 5, []), ([0] * 20, [])):
        w = leaving.Ways()
        for n, p in enumerate(played):
            w.tell(n + 1, p)
        if w.ways != ways:
            bad.append('designcheck: leaving: %s gives %s, wanted %s' % (played, w.ways, ways))
    got = ask(lambda q: None, 'leaving')
    _wanted(bad, 'leaving, a recording in play to its end', got, None, 'ever leaves')
    # writers: the made-up program's figures move; its copy to the screen and its drawer are what writes
    got = ask(lambda q: q.pop('changes', None), 'writers')
    _wanted(bad, 'writers, nothing named', got, None, 'not in the design')
    got = ask(lambda q: q.update(writers={'0x8000-0x82FF': 'the copy and the drawer'}), 'writers')
    _wanted(bad, 'writers, all named', got, True)
    got = ask(lambda q: q.update(writers={'0x9F00': 'something else'}, changes={}), 'writers')
    _wanted(bad, 'writers, a routine left out', got, False)
    mem, ran = np.zeros(0x28000, np.uint8), np.zeros(0x28000, bool)
    for p, code in ((0x8000, (0xCD, 0x00, 0x81)), (0x8100, (0xC3, 0x00, 0x82)), (0x8010, (0xCD, 0x00, 0x81)), (0x8020, (0xCD, 0x00, 0x90))):
        mem[p:p + 3] = code
    ran[0x8000:0x8003] = ran[0x8100:0x8103] = ran[0x8200:0x8240] = True
    want = writers.entries(mem, ran, [0x8210])
    if want != {0x8100, 0x8200} or writers.never_run(mem, ran, want) != [(0x8010, 0x8100)]:
        bad.append('designcheck: writers: a call no recording ran: %s, %s' % (want, writers.never_run(mem, ran, want)))
    # budget and compared
    for rows, plain, ok in (([{'bits4': 223}], 223, False), ([{'bits8': 65}], 10, False), ([{'bits4': 64, 'bits8': 32}], 90, True), ([{'bits4': 65, 'bits8': 32}], 90, False), ([], 60, True), ([], 200, None),
                            ([{'bits4': 100}], 140, False), ([{'cache': {'bits': 4, 'two_passes': 57, 'upload_t': 9000}}], 223, True), ([{'cache': {'bits': 4}}], 223, None)):
        if budget.judge(rows, plain, plain)[0] is not ok:
            bad.append('designcheck: budget: %s for %d pictures: %s' % (rows, plain, budget.judge(rows, plain, plain)))
    for own, said, ok in ((False, None, True), (True, None, None), (True, ('place', 'mirror'), False), (True, ('place', 'picture', 'dots'), True), (True, ('luck',), None)):
        if compared.judge(own, said)[0] is not ok:
            bad.append('designcheck: compared: %s, %s: %s' % (own, said, compared.judge(own, said)))
    return bad


def main(argv=None):
    p = argparse.ArgumentParser(prog='python -m nexclash.designcheck', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('design', nargs='?')
    p.add_argument('--rzx', action='append', default=[])
    p.add_argument('--steps', default='quick')
    p.add_argument('--plant', action='store_true')
    p.add_argument('--anyway', action='store_true', help='the long steps too, when a short one has a FAULT')
    p.add_argument('--out')
    p.add_argument('--snapshot', help='the file a player starts from (default: the design\'s "snapshot", else the recording\'s own state)')
    p.add_argument('--selfcheck', action='store_true')
    a = p.parse_args(argv)
    if a.selfcheck:
        bad = selfcheck()
        print('\n'.join(bad) or 'designcheck selfcheck: OK')
        return 1 if bad else 0
    if not a.design:
        p.error('give the design file')
    try:
        verdict, rows, _ = check(a.design, a.rzx, a.steps, a.plant, a.out, snapshot=a.snapshot, anyway=a.anyway)
    except designfile.Bad as e:
        print('NOT READY  %s' % e)
        return CODES['NOT READY']
    print('design check: %s (%d steps)' % (verdict, len(rows)))
    return CODES[verdict]


if __name__ == '__main__':
    sys.exit(main())
