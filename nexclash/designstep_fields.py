"""Design check step "fields": a field of design.json that nothing reads is named, with the nearest one that is read. A misspelt "hiden" would
else look like a statement, and the step that asks for "hidden" would only say that it is missing.

Read: what the steps and the file's reader know (KNOWN; its self-check holds it against their sources), and what the design's own model file
mentions as a text. Free words have names of their own: "note", "notes", and any name that ends in _why, _note or _notes.
"""
import difflib
import glob
import os
import re

# where: the names read there. '' is the design itself; the others are its objects or lists of objects.
KNOWN = {
    '': '''game recordings figures draws player most_figures hooks sites free rom_free tail tail_restored rom_ok proof keys in_play timer unused_behind
           picture_memory constant repaired loaded not_pictures edges sprites rom_writes loops ready start changes timing drawers model list hidden readers
           other_ways no_hook pace snapshot rom_start pages writes_7ffd gaps writers patterns speed figure_frames fault_frames loop routines save_blocks tape holds''',
    'figures': 'name kind picture width lines planes colour by order mask mask_at mirror mirrored black bank names',
    'draws': 'at x y picture when mirror place dots lines',
    'proof': 'start shown buffer bytes lines rows left top draw model',
    'edges': 'area handled never', 'start': 'keys frames', 'repaired': 'by at', 'loaded': 'range level', 'timing': 'at first_t line_t new_t up',
    'drawers': 'name entry exit key t r must force', 'list': 'at first size count x y when near kept', 'sprites': 'grid layer2',
    'pages': 'slot mapped interrupts alt_rom hooks', 'patterns': 'bits4 bits8 cache part', 'tail_restored': 'range build',
    'speed': 'wait code labels own pieces patch start not_timed loop'}
KNOWN = {k: frozenset(v.split()) for k, v in KNOWN.items()}
FREE = re.compile(r'notes?$|.*_(why|notes?)$')


def unknown(data, folder='.'):
    """-> [(where, name, the nearest name that is read or '')] of a design's fields nothing reads"""
    own, model = '', data.get('model')
    if model and os.path.isfile(os.path.join(folder, str(model))):
        with open(os.path.join(folder, str(model)), encoding='utf-8', errors='replace') as f:
            own = f.read()
    out = []
    for where, names in KNOWN.items():
        q = data if not where else data.get(where)
        for one in q if isinstance(q, list) else [q]:
            for k in one if isinstance(one, dict) else ():
                row = where, k, next(iter(difflib.get_close_matches(k, sorted(names), 1, .78)), '')
                if k not in names and not FREE.match(k) and not re.search(r'''['"]%s['"]''' % re.escape(k), own) and row not in out:
                    out.append(row)
    return out


def words(rows):
    return '; '.join('nothing reads "%s"%s%s' % (k, ' in "%s"' % where if where else '', ', did you mean "%s"?' % near if near else '') for where, k, near in rows)


def run(d, plant):
    data = d.conf.data
    if plant:
        got = [r for r in unknown(dict(data, hiden={}), d.conf.folder) if r == ('', 'hiden', 'hidden')]
        return d.say(bool(got), 'fields', 'planted fault %s: "hiden" -> %s' % ('CAUGHT' if got else 'MISSED', words(got) or 'not reported'))
    rows = unknown(data, d.conf.folder)
    if rows:
        return d.say(False, 'fields', words(rows) + ' (a remark: "notes", or a name ending in _why)')
    return d.say(True, 'fields', 'every field is one the check reads')


def selfcheck():
    """Misspelt fields are named, remarks and the model's own are not; no step reads a field of the design that KNOWN lacks -> [problem]"""
    import tempfile
    bad = []
    base = {'hidden': {}, 'notes': 'x', 'rom_why': 'x', 'figures': [{'name': 'a', 'colour_why': 'x'}]}
    with tempfile.TemporaryDirectory() as t:
        with open(os.path.join(t, 'model.py'), 'w', encoding='utf-8') as f:
            f.write("SHADE = design.data['figures'][0]['shade']\n")
        for more, want in (({}, []), ({'hiden': {}}, [('', 'hiden', 'hidden')]), ({'not_picture': []}, [('', 'not_picture', 'not_pictures')]),
                           ({'edge': {}}, [('', 'edge', 'edges')]), ({'figures': [{'shade': 1, 'widht': 2}]}, [('figures', 'widht', 'width')]),
                           ({'route': 'x', 'edges': {'nevver': {}}}, [('', 'route', ''), ('edges', 'nevver', 'never')])):
            got = unknown(dict(base, model='model.py', **more), t)
            if got != want:
                bad.append('fields: %s: %s' % (more, got))
    here = os.path.dirname(os.path.abspath(__file__))
    for p in sorted(glob.glob(os.path.join(here, 'design*.py'))):
        with open(p, encoding='utf-8') as f:
            lost = set(re.findall(r'''\bdata(?:\.get\(|\[)'(\w+)'(?!\]? *=)''', f.read())) - KNOWN['']
        if lost:
            bad.append('fields: %s reads %s, and KNOWN has it not' % (os.path.basename(p), ', '.join(sorted(lost))))
    return bad
