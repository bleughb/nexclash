"""The keys a player needs for what a build adds, told in its .nxc and .nfo. GPL-3.0-or-later.

The source is the game's notes, one line a kind (docs/NOTES_LINES.md), written only for keys seen working:

    - Player keys: SD save: menu, 2, then ENTER (GAME.TAP)
    - Player keys: mouse: left fires, wheel changes the job

KINDS are the kinds. In the patch they are one passage of INF1 `notes`, which make_nfo.py prints under "Note":

    Keys: cheats: G+H together in play; SD save: menu, 2, then ENTER (GAME.TAP).

need() says which kinds a game owes: it saves to the SD card, has a mouse or a light gun, or a feature or an option that names a
key. Free lines (`- Controls:`, `- Keys:`) are not judged. check() asks for the passage and for every key name of the lines,
not for the sentence.

    python -m nexclash.playerkeys add PATCH.nxc GAME [GAME_2 ...] --game SLUG     after nexclash.newfeat add, before make_nfo.py
    python -m nexclash.playerkeys check PATCH.nxc --game SLUG [--nfo PATCH.nfo]   exit 1: a key is missing in a text, or in the notes
"""
import os
import re
import sys

KINDS = ('cheats', 'SD save', 'SD load', 'mouse', 'switch', 'start')
LINE = re.compile(r'^- Player keys:[ \t]*(.*?)[ \t]*\r?$', re.M)
HEAD = 'Keys: '
TOLD = re.compile(r'(?:^|(?<=\. ))Keys: .*?\.(?: |$)')       # parts() keeps ". " and ";" out of a line
MAX = 120                       # characters of one line's text
CHEATS = 'G+H together in play opens the cheats'
NAMED = (r'CAPS SHIFT|SYMBOL SHIFT|SYM SHIFT|EXTENDED MODE|EXTEND MODE|TRUE VIDEO|INV VIDEO|CAPS LOCK|ENTER|SPACE|BREAK|EDIT|DELETE|GRAPH|'
         r'NMI|DRIVE|UP|DOWN|LEFT|RIGHT|FIRE|QAOP|OPQA|WASD')
KEY = re.compile(r'(?<![\w.\'-])(?:%s|[A-Z0-9])(?![\w\'-]|\.\w)' % NAMED)
MOUSE = re.compile(r'\b(?:left|right|middle|wheel)\b', re.I)
SAVES = re.compile(r'\bSD card\b.*\bsave|\bsave.*\bSD card\b|^SD (?:save|card)', re.I)
PRESS = re.compile(r'\b(?:press|presses|hold|tap)\b|\bkeys?\b|\bkey layout\b', re.I)
OTHER = re.compile(r"joystick|\bpad\b|any key|game's (?:own )?keys", re.I)        # the loader's menu or any key does it


def parts(text):
    """The notes' lines -> ({kind: text}, [what is wrong])"""
    out, bad = {}, []
    for x in LINE.findall(text):
        kind, colon, what = x.partition(':')
        kind, what = kind.strip(), what.strip()
        same = next((k for k in KINDS if k.lower() == kind.lower()), None)
        if x.startswith('<'):
            continue
        if not colon or same is None:
            bad.append('"- Player keys: %s": its kind is one of %s' % (x[:40], ', '.join(KINDS)))
        elif same in out:
            bad.append('"- Player keys: %s:" twice' % same)
        else:
            bad += wrong(same, what)
            out[same] = what
    return out, bad


def wrong(kind, what):
    """What keeps one line out of a patch -> [message]"""
    if not what or not (what.isascii() and what.isprintable()) or len(what) > MAX:
        return ['"- Player keys: %s:" takes 1 to %d plain characters' % (kind, MAX)]
    if re.search(r';|\.\s|\.$', what):
        return ['"- Player keys: %s:" is one phrase without ";" or a full stop: %r' % (kind, what)]
    return []


def names(kind, what):
    """The key names of one line: ENTER, CAPS SHIFT, a digit, a capital letter; for a mouse its buttons and the wheel too"""
    got = {m.group(0) for m in KEY.finditer(what) if not (m.group(0) == 'A' and re.match(r'A [a-z]', what[m.start():]) and m.start() == 0)}
    return got | ({m.lower() for m in MOUSE.findall(what)} if kind == 'mouse' else set())


def need(text, options=()):
    """What a game owes -> [(the kinds of which one must be there, why)]. text: its notes; options: the names on the loader's menu."""
    from nexclash import newfeat
    told, out = [('the feature "%s"' % x, x) for x in newfeat.features(text)] + [('the option "%s"' % x, x) for x in options], []
    for why, x in told:
        if SAVES.search(x):
            out += [(('SD save',), why), (('SD load',), why)]
        elif re.search(r'\bmouse\b|\blight ?gun\b', x, re.I):
            out.append((('mouse',), why))
        elif re.search(r'\bG ?(?:\+|and) ?H\b', x):
            out.append((('cheats',), why))
        elif PRESS.search(x) and not OTHER.search(x):
            out.append((('switch', 'start'), why))
    for m in re.finditer(r'^- Mouse:[ \t]*(own|switch|patch|amx)\b', text, re.M):
        out.append((('mouse',), 'the notes\' "- Mouse: %s" line' % m.group(1)))
    for m in re.finditer(r'^- SD save:[ \t]*(?:works|added)\b', text, re.M):
        out += [(('SD save',), 'the notes\' "- SD save:" line'), (('SD load',), 'the notes\' "- SD save:" line')]
    seen = set()
    return [x for x in out if x[0] not in seen and not seen.add(x[0])]


def owed(text, lines, options=()):
    """The kinds still missing -> [message]"""
    return ['%s needs a line "- Player keys: %s: <keys seen working>" in the notes' % (why, ' | '.join(kinds))
            for kinds, why in need(text, options) if not set(kinds) & set(lines)]


def sentence(lines):
    return HEAD + '; '.join('%s: %s' % (k, lines[k]) for k in KINDS if k in lines) + '.' if lines else ''


def passage(notes):
    m = TOLD.search(notes)
    return m.group(0).strip() if m else ''


def missing(told, lines):
    """What a text (INF1's notes, or a .nfo) does not tell of these lines -> [message]"""
    if not lines:
        return []
    got = passage(re.sub(r'\s+', ' ', told))
    if not got:
        # a .nfo has the passage after its "Note" heading, not at a sentence's start
        m = re.search(r'\bKeys: .*?\.(?= |$)', re.sub(r'\s+', ' ', told))
        got = m.group(0) if m else ''
    if not got:
        return ['no passage "Keys: ..."']
    have = names('mouse', got)
    return ['%s: the key %s is not told' % (k, n) for k, v in lines.items() for n in sorted(names(k, v) - have)]


def tell(nxc, f, game, lines):
    """The .nxc f with the passage in INF1's notes, read back; f itself without any line. nxc: the packager. ValueError: no room."""
    old = nxc.text_fields(f, b'INF1').get('notes', '')
    bare = re.sub(r'\s+', ' ', TOLD.sub('', old, count=1)).strip() if passage(old) else old
    from nexclash import newfeat
    m = re.match(newfeat.TOLD.pattern, bare)
    first, rest = (m.group(0).strip(), bare[m.end():]) if m else ('', bare)
    text = ' '.join(x for x in (first, sentence(lines), rest) if x).strip()
    if text == old:
        return f
    if len(text) > nxc.NOTE_MAX:
        raise ValueError('INF1 notes would be %d characters with the keys, the most is %d: shorten the patch\'s notes' % (len(text), nxc.NOTE_MAX))
    g = nxc.set_field(f, game, 'notes', text)
    lost = missing(nxc.text_fields(g, b'INF1').get('notes', ''), lines)
    if lost:
        raise ValueError('; '.join(lost))
    return g


def release(nxc, f, game, notes, own=None, options=(), menu=False):
    """The patch f with every key its game owes the player -> (f, {kind: text}); ValueError where one is owed and the notes name none.
    own: {kind: text} of the patch's settings; options: the names on the loader's menu; menu: the cheats' menu was seen working (menuhook)."""
    notes += ''.join('\n- Player keys: %s: %s' % x for x in (own or {}).items())
    lines, bad = parts(notes)
    if menu:
        lines['cheats'] = CHEATS
    bad += owed(notes, lines, options)
    if bad:
        raise ValueError('; '.join(bad))
    return tell(nxc, f, game, lines), lines


def selfcheck():
    """Made-up notes and texts, and plants that must be refused -> [problems]"""
    from nexclash import newfeat, nxc
    bad = []
    say = lambda ok, what: ok or bad.append(what)
    save = '- New feature: Saved games go to the SD card (GAME.TAP)\n'
    text = save + ('- Player keys: SD save: menu, 2, then ENTER (GAME.TAP)\r\n- Player keys: SD load: menu, 3, then ENTER\n'
                   '- Player keys: mouse: left fires, right throws a grenade, wheel changes the job\n- Player keys: <KIND: text>\n')
    lines, wrongs = parts(text)
    say(not wrongs and list(lines) == ['SD save', 'SD load', 'mouse'], 'parts: %s %s' % (lines, wrongs))
    say(names('SD save', lines['SD save']) == {'2', 'ENTER'} and names('mouse', lines['mouse']) == {'left', 'right', 'wheel'} and
        names('cheats', CHEATS) == {'G', 'H'} and names('switch', 'A page, then CAPS SHIFT+A') == {'CAPS SHIFT', 'A'}, 'names')
    say(not owed(text, lines) and len(owed(save, {})) == 2, 'owed: %s' % owed(save, {}))
    say(len(owed('- Mouse: patch x 8E2D a: y\n', {})) == 1 and not owed('- Mouse: none: keys only\n- Controls: Q up\n- Keys: P pauses\n', {}), 'the mouse line')
    say(len(owed('- New feature: Kempston joystick: press K on the key screen\n', {})) == 0 and
        len(owed('- New feature: A new map: press M in play\n', {})) == 1 and len(owed('', {}, ['QAOP + Space keys'])) == 1 and
        not owed("- New feature: Joystick plays the game's keys (option)\n", {}, ['Solid figures']), 'features and options with a key')
    for plant in ('- Player keys: save: 2\n', '- Player keys: SD save: 2; 3\n', '- Player keys: start:\n', '- Player keys: start: 1\n- Player keys: start: 2\n'):
        say(len(parts(plant)[1]) == 1, 'taken: %r' % plant)
    told = 'Old. ' + sentence(lines) + ' More.'
    say(not missing(told, lines) and not missing('  Note   ' + told.replace(' ', '\n      '), lines), 'missing in a good text: %s' % missing(told, lines))
    say(missing('New features: Saved games go to the SD card. Press 2, then ENTER.', lines) == ['no passage "Keys: ..."'], 'a text without the passage is taken')
    say(missing(told.replace('menu, 3', 'menu'), lines) == ['SD load: the key 3 is not told'], 'a text that lacks a key is taken')
    game, f = newfeat._made_up()
    f = nxc.set_field(f, game, 'notes', 'Old notes. More.')
    g = tell(nxc, newfeat.tell(f, game, newfeat.features(text)), game, dict(lines, cheats=CHEATS))
    notes = nxc.text_fields(g, b'INF1')['notes']
    say(notes == 'New features: Saved games go to the SD card (GAME.TAP). Keys: cheats: %s; SD save: %s; SD load: %s; mouse: %s. Old notes. More.' % (
        CHEATS, lines['SD save'], lines['SD load'], lines['mouse']), 'tell: %r' % notes)
    say(tell(nxc, g, game, dict(lines, cheats=CHEATS)) == g and tell(nxc, f, game, {}) == f, 'told twice is not told once')
    say(nxc.text_fields(tell(nxc, g, game, {'start': '5 starts'}), b'INF1')['notes'].count('Keys: ') == 1, 'two passages')
    say(nxc.text_fields(newfeat.tell(g, game, ['Other']), b'INF1')['notes'].count('Keys: cheats') == 1, 'new features take the keys out')
    say(release(nxc, f, game, text, menu=True)[1] == dict(lines, cheats=CHEATS), 'release')
    try:
        release(nxc, f, game, save)
        bad.append('an SD save key that no text tells is taken')
    except ValueError as e:
        say('Player keys: SD save' in str(e), 'release: %s' % e)
    try:
        tell(nxc, nxc.set_field(f, game, 'notes', 'n' * nxc.NOTE_MAX), game, lines)
        bad.append('no room in the notes was not refused')
    except ValueError:
        pass
    return bad


def main(argv):
    import argparse
    from nexclash import newfeat, nxc
    ap = argparse.ArgumentParser(prog='python -m nexclash.playerkeys', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('cmd', choices=('add', 'check', 'selfcheck'))
    ap.add_argument('patch', nargs='?')
    ap.add_argument('files', nargs='*')
    ap.add_argument('--game')
    ap.add_argument('--nfo')
    a = ap.parse_args(argv)
    if a.cmd == 'selfcheck':
        bad = selfcheck()
    else:
        if not a.patch or not a.game or a.cmd == 'add' and not a.files:
            ap.error('PATCH and --game are needed, for add the game file too')
        try:
            text = newfeat.notes_of(a.game)
            lines, bad = parts(text)
            with open(a.patch, 'rb') as o:
                f = o.read()
            bad += owed(text, lines, [e['name'].decode('ascii', 'replace') for e in nxc.sets(f)])
            if a.cmd == 'add' and not bad:
                f = tell(nxc, f, newfeat.media(a.files), lines)
                with open(a.patch, 'wb') as o:
                    o.write(f)
            bad += missing(nxc.text_fields(f, b'INF1').get('notes', ''), lines)
            if a.nfo:
                with open(a.nfo, encoding='utf-8', errors='replace') as o:
                    bad += ['%s: %s' % (os.path.basename(a.nfo), x) for x in missing(o.read(), lines)]
        except ValueError as e:
            bad = [str(e)]
    for x in bad:
        print('FAIL', x)
    print('playerkeys %s: %s' % (a.cmd, 'FAIL (%d)' % len(bad) if bad else 'PASS'))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
