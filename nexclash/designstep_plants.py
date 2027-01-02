"""The step proof's own plants for a design with a "model" file: does the model read what design.json says?

A model that keeps its own copy of the pictures says "0 unexplained dots" whatever the design holds. So, on a short stretch with figures
in it, the design is changed in a copy and the model run on each change, all of them in one replay. A change of the pictures (every
address a row on; every second picture left out) that the proof does not see: CANNOT SAY. Lines, width, planes, draw x, kind and colour
may come from the game's own record: the unseen ones are only named. step proof calls this (no step of its own name in --steps)."""
import copy
import json
import os
import shutil
import tempfile

from . import designfile
from . import designsim as sim

STRETCH = 2000                                           # frames from the first one with a figure
BIG = 20_000_000                                         # a file beside the design larger than this is not copied
PICTURES = ('pictures a row on', 'half the pictures left out')


def _address(a):
    return 'bank%d:0x%04X' % (a.bank, int(a)) if hasattr(a, 'bank') else '0x%04X' % a


def _draw_x(data, design):
    for q in data.get('draws', []):
        q['x'] = '(%s) + 3' % q['x']


def _figures(change):
    def f(data, design):
        for q, fig in zip(data['figures'], design.figures):
            change(q, fig)
    return f


def _row(q, fig):
    q['picture'] = [_address(a + fig.w * max(1, len(fig.planes))) for a in fig.at]


def _half(data, design):
    out, k = [], 0
    for q, fig in zip(data['figures'], design.figures):
        left = [a for i, a in enumerate(fig.at) if not (k + i) % 2]
        k += len(fig.at)
        if left:
            out.append({n: v for n, v in dict(q, picture=[_address(a) for a in left]).items() if n != 'names'})
    data['figures'] = out
    if data.get('player') not in {q.get('kind') for q in out}:
        data['player'] = out[0].get('kind')


def _kind(data, design):
    kinds = list(dict.fromkeys(q['kind'] for q in data['figures']))
    turned = dict(zip(kinds, kinds[1:] + kinds[:1]))
    for q in data['figures']:
        q['kind'] = turned[q['kind']]


def changes(design):
    """[(what, function(data, design))]: those that change something in this design"""
    F = design.figures
    out = [(PICTURES[0], _figures(_row)), (PICTURES[1], _half)] if sum(len(f.at) for f in F) > 1 else [(PICTURES[0], _figures(_row))]
    out.append(('lines', _figures(lambda q, f: q.update(lines=max(1, f.h - 1)))))
    out.append(('width', _figures(lambda q, f: q.update(width=f.w + 1))))
    if any(len(f.planes) > 1 for f in F):
        out.append(('planes', _figures(lambda q, f: q.update(planes=q.get('planes', ['ink'])[::-1]))))
    if design.data.get('draws'):
        out.append(('draw x', _draw_x))
    if len({f.kind for f in F}) > 1:
        out.append(('kind', _kind))
    out.append(('colour', _figures(lambda q, f: q.update(colour='red' if str(q.get('colour', '')).split()[-1:] != ['red'] else 'green'))))
    return out


def _beside(design, folders):
    """A folder beside the design's with its files, so that a model finds what lies around it; kept in `folders` to be removed"""
    folders.append(tempfile.TemporaryDirectory(prefix='plants_', dir=os.path.dirname(design.folder), ignore_cleanup_errors=True))
    for f in os.listdir(design.folder):
        p = os.path.join(design.folder, f)
        if os.path.isfile(p) and f != 'design.json' and os.path.getsize(p) <= BIG:
            shutil.copy(p, folders[-1].name)
    return folders[-1].name


def _made(design, folders, todo):
    """-> {what: a Design from the changed copy, or the exception it made}; "" is the unchanged copy. A folder for each: a model may
    read design.json beside itself, and when it likes"""
    out = {}
    for name, change in [('', None)] + todo:
        data, folder = copy.deepcopy(design.data), _beside(design, folders)
        try:
            if change:
                change(data, design)
            path = os.path.join(folder, 'design.json')
            with open(path, 'w', encoding='utf-8') as f:
                json.dump(data, f)
            out[name] = designfile.read(path, design.RECS)
        except Exception as e:                           # noqa: BLE001 - a model that refuses the change has read it
            out[name] = e
    return out


def trial(design, rec, made):
    """One replay for all: -> (frames run, {what: (unexplained dots, passes, figures) or None when it refused})"""
    checks, hits, own = {}, {}, {}
    for name, q in made.items():
        if isinstance(q, Exception):
            continue
        try:
            checks[name] = q.check(designfile.Fault())
            own[name] = set(q.stops())
            hits[name] = sim.in_bank(own[name], checks[name].hit)
        except Exception:                                # noqa: BLE001
            checks.pop(name, None)
            if not name:
                raise
    every = set().union(*own.values())
    first, dead = [None], set()

    def call(name, f, *a):
        if name not in dead:
            try:
                f(*a)
            except Exception:                            # noqa: BLE001
                if not name:
                    raise
                dead.add(name)

    def hit(n, m):
        pc = m.reg('pc')
        for name in checks:
            if pc in own[name] or pc not in every:       # not in any list: a stop a model asked for on the way
                call(name, hits[name], n, m)

    def each(n, m):
        for name, k in checks.items():
            if getattr(k, 'frame', None):
                call(name, k.frame, n, m)
        if first[0] is None and checks[''].S.get('fig', checks[''].S.get('p', 0)):
            first[0] = n
        return first[0] is not None and n - first[0] >= STRETCH
    _, n, e = sim.walk(rec, sorted(every), hit, each=each)
    got = {name: None for name in made}
    for name, k in checks.items():
        if name not in dead:
            got[name] = tuple(k.S.get(x, 0) for x in ('un', 'p', 'fig'))
    return (0 if first[0] is None else n - first[0]), got


def run(d, plant):
    """Said as "plants"; nothing is said for a design with no "model" (the toolkit's proof reads design.json by construction). A model
    need not bring a "check" to be blind: it may put its own figures in place of the design's."""
    design = d.conf
    if not design.data.get('model'):
        return None
    folders, todo = [], changes(design)
    try:
        made = _made(design, folders, todo)
        if isinstance(made[''], Exception):
            raise made['']
        for rec in design.RECS:
            frames, got = trial(design, rec, made)
            if frames:
                break
    except Exception as e:                               # noqa: BLE001
        return d.say(None, 'plants', 'whether the model reads design.json could not be tried: the unchanged copy of the design stops with %s: %s' % (
            type(e).__name__, str(e)[:160]))
    finally:
        for f in folders:
            f.cleanup()
    clean = got['']
    if not frames or not clean or not clean[1]:
        return d.say(None, 'plants', 'whether the model reads design.json could not be tried: no recording shows a figure to it')
    unseen = [name for name, _ in todo if got[name] == clean]
    d.detail('plants', '%d frames from the first figure; unchanged %s' % (frames, clean), {k: v for k, v in got.items() if k})
    blind = [n for n in unseen if n in PICTURES]
    other = [n for n in unseen if n not in PICTURES]
    seen = [name for name, _ in todo if name not in unseen]
    words = 'changes of design.json over %d frames the proof sees: %s%s' % (
        frames, ', '.join(seen) or 'none', '; not seen, so the model takes them from elsewhere or does not compare them: ' + ', '.join(other) if other else '')
    if blind:
        return d.say(None, 'plants', 'the model does not read %s from design.json: the proof gives the same with %s, so its count of unexplained dots '
                     'says nothing about them; %s' % (' / '.join(blind), ' and with '.join(blind), words))
    return d.say(True, 'plants', words)


# --- the part of designcheck's self-check ------------------------------------------------------------------------------------------------
READS = 'from nexclash import designfile as F\n\n\ndef check(fault, sink=None):\n    return F.Check(design, fault, sink)\n'
BLIND = ('from nexclash import designfile as F\n\nOWN = %r\n\n\ndef check(fault, sink=None):\n    design.figures = [F.Figure(q, i) for i, q in enumerate(OWN)]\n'
         '    design.by_picture = {a: f for f in design.figures for a in f.at}\n    return F.Check(design, fault, sink)\n')


ITSELF = ('import json\nimport os\n\nfrom nexclash import designfile as F\n\n\ndef check(fault, sink=None):\n'
          '    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "design.json"), encoding="utf-8") as f:\n'
          '        q = json.load(f)\n    q.pop("model")\n    return F.Check(F.Design(q, (), design.folder), fault, sink)\n')
OWNS = ('from nexclash import designfile as F\n\ndesign.by_picture = {a: f for f in (F.Figure(q, i) for i, q in enumerate(%r)) for a in f.at}\n')


def selfcheck(folder, data, rec, check):
    """-> failures. A model that reads the design is OK; one with its own copy of the figures is not, though its proof is clean."""
    bad, path = [], os.path.join(folder, 'design.json')
    for name, text, want in (('reads', READS, True), ('blind', BLIND % (data['figures'],), None),
                             ('owns', OWNS % (data['figures'],), None),
                             ('itself', ITSELF, True)):
        with open(os.path.join(folder, name + '.py'), 'w', encoding='utf-8') as f:
            f.write(text)
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(dict(data, model=name + '.py'), f)
        rows = {s: (ok, said) for s, ok, said in check(path, [rec], 'proof', out=os.path.join(folder, name), tell=lambda s: None)[1]}
        if rows.get('proof', (None,))[0] is not True or rows.get('plants', (False, ''))[0] is not want:
            bad.append('designcheck: plants, a model that %s the design: %s' % (name, rows))
    return bad
