"""Controls as data: a game's input types, start sequence and keys, each fact with how it was established.

    python -m nexclash.controls FOLDER [--notes games/GAME.md]   the controls the machine player found in
                                     FOLDER/discover/*.discover.json (and the notes' Controls lines), as text
    python -m nexclash.controls FOLDER --json                     the same as the kb entry's `controls` value

The machine player (nexclash/discover.py record) writes what it pressed and read; `from_discover` turns that into
one small dict, kept in the game's kb entry (docs/kb/games/<game>.json `controls`, written by `kb add` for a new
entry when FOLDER/discover holds a report) and shown by `lines` (a status screen reads the same dict):

    {"schema": 1,
     "input_types": [{"type": "keyboard", "how": "read from the code"}, ...],
     "ports_read": ["0xDFFE", "0x001F"],                       the ports the game's code read while waiting
     "start": {"sequence": ["SPACE", "ENTER"], "how": "seen to respond"},
     "keys": [{"key": "P", "function": "right", "how": "seen to respond", "effect": "ink moved right 8 px while held"}]}

`how` is one of HOW: read from the code (the key's half-row or the joystick port was read: the key may be one of
five), seen to respond (holding it changed the game's RAM), unknown, or a line of the notes, by who wrote it: confirmed by
a person only when the line carries that person's dated words (below); else written by the assistant, with its ground: tested
in the simulator (the key was seen to respond, or the line says so), from the code, or none given. Keys handed over with
`--keys` say so: who gave them is not recorded. Nothing is a person's by default.
`function` is left, right, up, down, a diagonal (up-left ...) when the screen ink moved that way while the key
was held (`shift`: what appeared against what vanished, a figure's step; a scrolling game moves the other way),
the notes' word, else unknown: never a guess from the key's name.
Lines in games/<game>.md (bullet dash allowed; the last line of each wins):
    - Controls: Q up, A down, O left, P right, SPACE fire (tested in the simulator)
    - Controls start: SPACE then 1 (user 2026-12-22: "space, then 1 for the keyboard")
nexclash/joyauto reads the known keys with it at packaging, so it is a dependency of the builds.
"""
import argparse
import glob
import json
import os
import re
import sys

SCHEMA = 1
PERSON, ASSISTANT, GIVEN = 'confirmed by a person', 'written by the assistant', 'given with --keys, by whom not recorded'
TESTED, FROM_CODE = ASSISTANT + ', tested in the simulator', ASSISTANT + ', from the code'
HOW = ('read from the code', 'seen to respond', PERSON, TESTED, FROM_CODE, ASSISTANT, GIVEN, 'unknown')
SAID = re.compile(r'(?i)\b(?:user|owner|player|contributor|tester)\b[^"]{0,20}\b\d{4}-\d\d-\d\d\b[^"]{0,20}"\s*\w[^"]*"')     # who, when, their words
MOVES = ('left', 'right', 'up', 'down', 'up-left', 'up-right', 'down-left', 'down-right')
MIN_PIXELS = 4          # set pixels that appeared and vanished, each, before a move is named
MIN_STEP = 2.0          # pixels the ink's centre moved
MENU_CELLS = 58         # attribute cells changed: another screen (recorder.learn_inputs' menu bound)


def bitmap(display):
    """6144 display bytes (0x4000-0x57FF, the Spectrum's interleaved layout) -> 192 x 256 array of 0/1, row = screen line."""
    import numpy as np
    b = np.frombuffer(bytes(display[:6144]), dtype=np.uint8).reshape(3, 8, 8, 32)    # third, pixel row, char row, column
    b = b.transpose(0, 2, 1, 3).reshape(192, 32)                                      # third, char row, pixel row
    return np.unpackbits(b, axis=1)


def shift(idle, held):
    """Two screens after the same frames from one state, without and with a key held -> (dx, dy) in pixels from the
    ink that vanished to the ink that appeared (screen y grows down), or None when too little of either changed."""
    import numpy as np
    a, b = bitmap(idle), bitmap(held)
    came, went = np.argwhere((b == 1) & (a == 0)), np.argwhere((a == 1) & (b == 0))
    if len(came) < MIN_PIXELS or len(went) < MIN_PIXELS:
        return None
    (y1, x1), (y0, x0) = came.mean(axis=0), went.mean(axis=0)
    return round(float(x1 - x0), 1), round(float(y1 - y0), 1)


def move_name(d):
    """(dx, dy) -> a MOVES name, or None for no clear move."""
    if not d:
        return None
    dx, dy = d
    big, small = max(abs(dx), abs(dy)), min(abs(dx), abs(dy))
    if big < MIN_STEP:
        return None
    h, v = ('left' if dx < 0 else 'right'), ('up' if dy < 0 else 'down')
    if small >= big / 2:
        return '%s-%s' % (v, h)
    return h if abs(dx) > abs(dy) else v


def effect_text(e):
    """A measured key effect (discover.py key_effects: ram_bytes, attr_cells, shift) -> (function, effect words)."""
    if not e.get('ram_bytes'):
        return 'unknown', 'nothing changed while held'
    if (e.get('attr_cells') or 0) > MENU_CELLS:
        return 'unknown', 'another screen (%d attribute cells changed)' % e['attr_cells']
    m = move_name(e.get('shift'))
    if m:
        dx, dy = e['shift']
        return m, 'ink moved %s (%+.0f, %+.0f px) while held' % (m, dx, dy)
    return 'unknown', 'RAM changed (%d bytes), no clear move on screen' % e['ram_bytes']


def _keys_of(text):
    """'P O (actions: SPACE; menus: H)' -> (['P', 'O', 'SPACE', 'H'], the words in brackets)."""
    text = str(text or '')
    head, _, tail = text.partition('(')
    keys = head.split()
    for part in re.findall(r'(?:actions|menus):\s*([^;)]*)', tail):
        keys += [k for k in part.split() if k != '-']
    return keys, tail


ALIASES = {'CS': 'SHIFT', 'CAPS': 'SHIFT', 'SS': 'SYM', 'SYMBOL': 'SYM', 'KR': 'K:RIGHT', 'KL': 'K:LEFT', 'KU': 'K:UP', 'KD': 'K:DOWN',
           'KF': 'K:FIRE'}


def key_word(word):
    """A word of a notes line -> the key or chord it names ('cs+0' -> 'SHIFT+0', 'q' -> 'Q'), or None for a word that is not
    a key (prose: 'letters', 'typed', 'and')."""
    from .machine import KEYPOS, KEMPSTON
    parts = [ALIASES.get(p, p) for p in word.strip().upper().split('+')]
    return '+'.join(parts) if all(p in KEYPOS or p in KEMPSTON for p in parts) else None


def _range(word):
    """'A-Z' / '1-5' / '6-0' -> the keys from one to the other (letters, or digits in keyboard order 1..9 0), else None."""
    m = re.match(r'^([A-Z0-9])-([A-Z0-9])$', word.upper())
    if not m:
        return None
    a, b = m.groups()
    row = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ' if a.isalpha() and b.isalpha() else '1234567890' if a.isdigit() and b.isdigit() else ''
    if not row or row.index(a) > row.index(b):
        return None
    return list(row[row.index(a):row.index(b) + 1])


def _body(line):
    return re.sub(r'\([^)]*\)?', ' ', line)


def _part(part, listed=True):
    """One comma part of a Controls line -> (keys, function): a key word, chord or range first, then its use; else the key
    ranges inside it ("letters A-Z"), use unknown."""
    w = re.sub(r'\s*\+\s*', '+', part).split(None, 1)
    if not w:
        return [], 'unknown'
    keys = _range(w[0]) or ([key_word(w[0])] if key_word(w[0]) else [])
    fn = (w[1].strip().rstrip('.') if len(w) > 1 else 'unknown') or 'unknown'
    if listed and re.search(r':\s|\.\s+\S', fn):                    # a sentence, not a key's use: "A new start has the keyboard: O left"
        keys = []
    if not keys:
        keys, fn = [k for x in part.split() for k in (_range(x) or [])], 'unknown'
    return keys, fn


def key_list(body):
    """A `Controls:` line's text is a key list: it starts with a key or a short range part. Prose ("not told. The training run
    starts with 1, 1, ENTER") is not read at all: its stray words would become keys."""
    first = re.split(r'[,;]', _body(body).strip())[0]
    keys, fn = _part(first)
    return bool(keys) and (fn != 'unknown' or len(first.split()) <= 2)


def _last(text, start, listed=True):
    """The last `Controls:` (`Controls start:`) line of the notes that is read (listed False: any line) -> (its text, the text of a later one that is
    not a key list or '')."""
    got, prose = '', ''
    for line in (text or '').replace('\r\n', '\n').splitlines():
        m = re.match(r'\s*(?:[-*]\s*)?Controls( start)?:\s*(.*)$', line)
        if not m or bool(m.group(1)) != start:
            continue
        if start or not listed or key_list(m.group(2)):
            got, prose = m.group(2), ''
        else:
            prose = m.group(2)
    return got, prose


def who_wrote(text, start=False):
    """Who the last `Controls:` (`Controls start:`) line of the notes rests on -> one of HOW. A person only with their dated words
    in the line; the notes are the assistant's own text otherwise, whatever it says of itself."""
    last = _last(text, start)[0]
    if SAID.search(last):
        return PERSON
    if re.search(r'(?i)\b(?:simulator|emulator|replay|tested|measured|seen to)\b', last):
        return TESTED
    return FROM_CODE if re.search(r'(?i)\b(?:code|routine|key table|reads?)\b|\b0x[0-9a-f]{4}\b', last) else ASSISTANT


def person_lines(text, listed=False):
    """Notes text -> ({key: function}, [start keys]) from the last `Controls:` / `Controls start:` lines that are read. Key
    names only: each comma part counts when its first word is a key, a chord (CS+0) or a range (A-Z); words in brackets and
    parts that start with prose ("letters", "typed words") give only their key ranges ("letters A-Z"). listed: a line that
    does not start with a key is prose and gives nothing (key_list): what the knowledge base records. Without it any line is
    read, as packaging (nexclash/joyauto) always did, so no released build changes."""
    got = {}
    start = [k for k in (key_word(w) for w in re.split(r'\s+then\s+', _body(_last(text, True)[0]).strip()) if w.strip()) if k]
    for part in re.split(r'[,;]', _body(_last(text, False, listed)[0])):
        keys, fn = _part(part, listed)
        for k in keys:
            got[k] = fn
    return got, start


def from_discover(rep, notes=None):
    """A discover.json report (dict) and the notes text -> the controls dict (module docstring)."""
    rep = rep or {}
    inputs = str(rep.get('inputs') or '')
    given = '(given)' in inputs
    said, said_start = person_lines(notes, True)
    wrote = who_wrote(notes)
    responded, tail = _keys_of(inputs)
    if 'none responded' in inputs or 'read by the code' in tail:
        responded = []
    read = rep.get('inputs_read') or ''
    read_keys = _keys_of(read.split(':', 1)[1])[0] if ':' in read else []
    types = rep.get('input_types')
    if types is None:                       # an older report: the words before the colon, or the devices in brackets
        if ':' in read and not read.startswith('none'):
            types = [t.strip() for t in read.split(':', 1)[0].split('+')]
        elif read.startswith('none') and '(' in read:
            types = [t.strip() for t in read.rsplit('(', 1)[1].rstrip(')').split(',')]
        else:
            types = []
    out = {'schema': SCHEMA,
           'input_types': [{'type': t, 'how': 'read from the code'} for t in types if t] or [{'type': 'unknown', 'how': 'unknown'}],
           'ports_read': list(rep.get('ports_read') or [])}
    prose = _last(notes, False)[1]
    if prose:
        out['not_read'] = prose
    if said_start:
        out['start'] = {'sequence': said_start, 'how': who_wrote(notes, start=True)}
    else:
        seq = [k for k in re.split(r'\s+then\s+', str(rep.get('start') or '')) if k and k != 'none detected' and not k.startswith('wait ')]
        out['start'] = {'sequence': seq, 'how': 'seen to respond' if seq else 'unknown'}
    effects = {e.get('key'): e for e in rep.get('key_effects') or []}
    keys, order = {}, []

    def put(k, **v):
        if k not in keys:
            order.append(k)
            keys[k] = {'key': k, 'function': 'unknown', 'how': 'unknown', 'effect': 'not measured'}
        keys[k].update(v)
    for k in responded:
        put(k, how=GIVEN if given else 'seen to respond')
    for k in read_keys:
        if k not in keys:
            put(k, how='read from the code', effect='its half-row or port was read' if not k.startswith('K:') else 'the joystick port was read')
    for k, e in effects.items():
        fn, words = effect_text(e)
        if k not in keys:
            put(k, how='seen to respond' if e.get('ram_bytes') else 'read from the code' if k in read_keys else 'unknown')
        put(k, function=fn, effect=words)
        if e.get('ram_bytes') and keys[k]['how'] == 'read from the code':
            keys[k]['how'] = 'seen to respond'
    if rep.get('keys_kind') == 'typed words':     # `--keys typed`: letters, SPACE, ENTER type the game's words; no direction
        for k in responded:
            put(k, function='typed', effect='typed words (given)')
    for k, fn in said.items():
        pressed = keys.get(k, {}).get('how') == 'seen to respond' or (effects.get(k) or {}).get('ram_bytes')
        put(k, how=TESTED if pressed and wrote != PERSON else wrote, function=fn)
    out['keys'] = [keys[k] for k in order]
    return out


def problems(c):
    """The controls dict against the format -> [problems] (empty: a status screen can show it)."""
    bad = []
    if not isinstance(c, dict) or c.get('schema') != SCHEMA:
        return ['controls: not a dict with schema %d' % SCHEMA]
    for t in c.get('input_types', []):
        if t.get('how') not in HOW or not t.get('type'):
            bad.append('controls: input type %r' % t)
    s = c.get('start') or {}
    if s.get('how') not in HOW or not isinstance(s.get('sequence'), list):
        bad.append('controls: start %r' % s)
    for k in c.get('keys', []):
        if set(k) != {'key', 'function', 'how', 'effect'} or k['how'] not in HOW or not k['function']:
            bad.append('controls: key %r' % k)
    return bad


def lines(c):
    """The controls dict -> text lines for a status screen: keys with the same function, how and effect share one line;
    keys only read by the code (their half-row was read: each may be one of five) are one line at the end."""
    if not c:
        return ['Controls: unknown (the machine player has not run)']
    t = ', '.join(x['type'] if x['how'] == 'unknown' else '%s (%s)' % (x['type'], x['how'])
                  for x in c.get('input_types', [])) or 'unknown'
    s = c.get('start') or {}
    seq = ' then '.join(s.get('sequence') or [])
    out = ['Inputs: %s%s' % (t, '; ports read %s' % ' '.join(c['ports_read']) if c.get('ports_read') else ''),
           'Start: %s' % ('%s (%s)' % (seq, s.get('how', 'unknown')) if seq else 'none known')]
    groups, read = {}, []
    for k in c.get('keys', []):
        if k['how'] == 'read from the code' and k['function'] == 'unknown':
            read.append(k['key'])
        else:
            groups.setdefault((k['function'], k['how'], k['effect']), []).append(k['key'])
    for (fn, how, eff), ks in groups.items():
        out.append('  %s: %s; %s; %s' % (' '.join(ks), fn if fn != 'unknown' else 'function unknown', how, eff))
    if read:
        out.append('  read by the code only, effect unknown (a half-row was read: each may be one of five keys): %s' % ' '.join(read))
    if not c.get('keys'):
        out.append('  no key known')
    if c.get('not_read'):
        out.append('  NOT READ, no key list (write `- Controls: KEY use, KEY use`): - Controls: %s' % c['not_read'][:80])
    return out


def discover_report(folder):
    """FOLDER/discover/machine.discover.json, else the first *.discover.json there -> dict, or None."""
    d = os.path.join(folder, 'discover')
    for p in [os.path.join(d, 'machine.discover.json')] + sorted(glob.glob(os.path.join(d, '*.discover.json'))):
        try:
            return json.load(open(p, encoding='utf-8'))
        except (OSError, ValueError):
            pass
    return None


def selfcheck():
    """Planted reports and screens, no game data -> failures."""
    import numpy as np
    bad = []

    def screen(x, y):
        bm = np.zeros((192, 256), dtype=np.uint8)
        bm[y:y + 8, x:x + 8] = 1
        b = np.packbits(bm, axis=1).reshape(3, 8, 8, 32).transpose(0, 2, 1, 3)
        return bytes(b.reshape(-1))
    if bitmap(screen(16, 72))[72:80, 16:24].sum() != 64 or bitmap(screen(16, 72)).sum() != 64:
        bad.append('controls: bitmap layout')
    got = [move_name(shift(screen(100, 100), screen(*p))) for p in ((92, 100), (108, 100), (100, 92), (100, 108), (92, 92), (100, 100))]
    if got != ['left', 'right', 'up', 'down', 'up-left', None]:
        bad.append('controls: moves %r' % got)
    rep = {'start': 'SPACE then ENTER', 'inputs': 'P O (actions: SPACE; menus: H)',
           'inputs_read': 'keyboard + kempston: P O I U Y SPACE K:RIGHT (after 50 idle frames)', 'ports_read': ['0xDFFE', '0x001F'],
           'key_effects': [{'key': 'P', 'ram_bytes': 40, 'attr_cells': 0, 'shift': [8.0, 0.0]},
                           {'key': 'SPACE', 'ram_bytes': 6, 'attr_cells': 2, 'shift': None},
                           {'key': 'H', 'ram_bytes': 900, 'attr_cells': 600, 'shift': [1.0, 3.0]}]}
    c = from_discover(rep, '- Controls: O left, Q jump (user 2026-12-22: "o is left and q jumps")\n')
    k = {x['key']: x for x in c['keys']}
    want = {'P': ('right', 'seen to respond'), 'O': ('left', 'confirmed by a person'), 'SPACE': ('unknown', 'seen to respond'),
            'H': ('unknown', 'seen to respond'), 'I': ('unknown', 'read from the code'), 'U': ('unknown', 'read from the code'),
            'Y': ('unknown', 'read from the code'), 'K:RIGHT': ('unknown', 'read from the code'),
            'Q': ('jump', 'confirmed by a person')}
    if {n: (x['function'], x['how']) for n, x in k.items()} != want or 'another screen' not in k['H']['effect']:
        bad.append('controls: keys %r' % c['keys'])
    if c['start'] != {'sequence': ['SPACE', 'ENTER'], 'how': 'seen to respond'} or [t['type'] for t in c['input_types']] != ['keyboard', 'kempston']:
        bad.append('controls: start / types %r %r' % (c['start'], c['input_types']))
    if problems(c) or not problems({'schema': 1, 'keys': [{'key': 'P'}]}) or '  P: right; seen to respond; ink moved right' not in '\n'.join(lines(c)):
        bad.append('controls: format %r %r' % (problems(c), lines(c)))
    for prose in ('not told. The training run starts with 1, 1, ENTER (tested). Then holding Q, A in turn set the train moving',
                  'menu 1 keyboard, 2 Kempston, 0 start', 'the game\'s own keys, Q jumps', 'A new start has the keyboard: O left, P right'):
        said = from_discover(rep, '- Controls: %s\n' % prose)
        if person_lines('- Controls: %s\n' % prose, True)[0] or said.get('not_read') != prose or 'NOT READ' not in lines(said)[-1]:
            bad.append('controls: a prose line gave keys: %r' % prose)
        if person_lines('- Controls: O left, Q jump\n- Controls: %s\n' % prose, True)[0] != {'O': 'left', 'Q': 'jump'}:
            bad.append('controls: a later prose line hid the key list: %r' % prose)
    if person_lines('- Controls: letters A-C, SPACE jumps; the menu\'s own keys stay.\n')[0] != {'A': 'unknown', 'B': 'unknown', 'C': 'unknown', 'SPACE': 'jumps'}:
        bad.append('controls: ranges and a trailing remark %r' % (person_lines('- Controls: letters A-C, SPACE jumps; the menu\'s own keys stay.\n'),))
    many = from_discover({'inputs': 'P O I', 'inputs_read': 'keyboard: P O I U Y 1 2 3 4 5 Q W E R T'})
    ls = lines(many)            # field test: one line per key made 16 lines; now same facts share a line
    if (len(ls) != 4 or ls[2] != '  P O I: function unknown; seen to respond; not measured' or ': U Y 1 2 3 4 5 Q W E R T' not in ls[3]
            or lines(from_discover({'inputs': 'Q'}))[:2] != ['Inputs: unknown', 'Start: none known']):
        bad.append('controls: grouped lines %r' % ls)
    c2 = from_discover({'start': 'none detected', 'inputs': 'none responded', 'inputs_read': 'none in 600 frames'},
                       '- Controls start: SPACE then 1\n')
    if c2['keys'] or c2['start'] != {'sequence': ['SPACE', '1'], 'how': ASSISTANT} or c2['input_types'][0]['how'] != 'unknown':
        bad.append('controls: nothing found %r' % c2)
    # the same line without a person's dated words is the assistant's, with its ground; no wording of its own makes it a person's
    for tail, start, q, o in (('', '', ASSISTANT, TESTED), (' (tested in the simulator)', '', TESTED, TESTED), (' (key table 0x9000)', '', FROM_CODE, TESTED),
                              (' (confirmed by the user)', '', ASSISTANT, TESTED), (' (user 2026-12-22)', '', ASSISTANT, TESTED),
                              (' (owner, 2026-12-22: "")', '', ASSISTANT, TESTED), (' (owner, 2026-12-22, "yes, those keys")', '', PERSON, PERSON)):
        notes = '- Controls start: 1 then S%s\n- Controls: O left, Q jump%s\n' % (tail, tail)
        c = from_discover(rep, notes)
        k = {x['key']: x['how'] for x in c['keys']}
        if (k['Q'], k['O'], c['start']['how']) != (q, o, q) or problems(c) or k['P'] != 'seen to respond':
            bad.append('controls: who wrote %r: %r %r' % (tail, k, c['start']))
    if PERSON in str(from_discover({'inputs': 'Q A (given)', 'start': 'SPACE'}, '- Controls: Q up\n- Controls start: SPACE\n')):
        bad.append('controls: a person credited by default')
    c3 = from_discover({'inputs': 'Q A (given)'})
    if [(x['key'], x['how'], x['function']) for x in c3['keys']] != [('Q', GIVEN, 'unknown'), ('A', GIVEN, 'unknown')]:
        bad.append('controls: given keys %r' % c3['keys'])
    c5 = from_discover({'inputs': 'A B ENTER (given)', 'keys_kind': 'typed words',
                        'key_effects': [{'key': 'A', 'ram_bytes': 13, 'attr_cells': 0, 'shift': [2.9, -0.5]}]})
    if [(x['key'], x['function']) for x in c5['keys']] != [('A', 'typed'), ('B', 'typed'), ('ENTER', 'typed')] or len(lines(c5)) != 3:
        bad.append('controls: typed words %r' % c5['keys'])
    said, st = person_lines('- Controls: letters A-C, SPACE, ENTER (typed words; delete is CAPS SHIFT + 0, not a key list), cs + 0 delete\n'
                            '- Controls start: S then ENTER (any key)\n')
    if said != {'A': 'unknown', 'B': 'unknown', 'C': 'unknown', 'SPACE': 'unknown', 'ENTER': 'unknown', 'SHIFT+0': 'delete'} or st != ['S', 'ENTER']:
        bad.append('controls: a prose Controls line read as keys %r %r' % (said, st))
    said, _ = person_lines('- Controls: A-Z, Sinclair keys 6-0 (0 jump), or Kempston when detected; P pauses, Q quits to the title.\n')
    if len(said) != 31 or said['0'] != 'unknown' or said['P'] != 'pauses' or said['Q'] != 'quits to the title' or 'SINCLAIR' in said or 'OR' in said:
        bad.append('controls: ranges and prose %r' % said)
    c4 = from_discover({'inputs': 'Q W (read by the code; no effect seen yet)', 'inputs_read': 'keyboard: Q W E R T'})
    if {x['how'] for x in c4['keys']} != {'read from the code'}:
        bad.append('controls: read-only keys %r' % c4['keys'])
    import shutil
    import tempfile
    import importlib                              # not a plain import: kb is development-only and this module is used by a build
    controls_for = importlib.import_module('nexclash.kb').controls_for   # kb add: a new entry gets them, an old one stays
    t = tempfile.mkdtemp(prefix='nexclash_controls_')
    try:
        os.makedirs(os.path.join(t, 'discover'))
        json.dump(rep, open(os.path.join(t, 'discover', 'machine.discover.json'), 'w', encoding='utf-8'))
        sv, name = os.path.join(t, 'survey'), 'no_such_game_selfcheck'
        new, kept, old = controls_for(sv, name, None), controls_for(sv, name, {'controls': {}}), controls_for(sv, name, {'outcome': 'x'})
        if not new or new != kept or old is not None or controls_for(os.path.join(t, 'x', 'survey'), name, None) is not None:
            bad.append('controls: kb add %r %r %r' % (new, kept, old))
    finally:
        shutil.rmtree(t, ignore_errors=True)
    return bad


def main(argv=None):
    ap = argparse.ArgumentParser(prog='python -m nexclash.controls', description=__doc__.split('\n')[0])
    ap.add_argument('folder', help='the runner folder (holds discover/)')
    ap.add_argument('--notes', help='games/GAME.md: its `Controls:` lines')
    ap.add_argument('--json', action='store_true')
    a = ap.parse_args(argv)
    rep = discover_report(a.folder)
    if rep is None:
        print('controls: no discover/*.discover.json in %s: unknown' % a.folder)
        return 1
    notes = open(a.notes, encoding='utf-8').read() if a.notes else None
    c = from_discover(rep, notes)
    print(json.dumps(c, indent=1) if a.json else '\n'.join(lines(c)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
