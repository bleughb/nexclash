"""What a build does that the original does not, told to the player in its .nxc. GPL-3.0-or-later.

The source is the game's notes, one line a feature, option or not (docs/NXC_PATCHES.md section 5):

    - New feature: Kempston joystick: press K on the key screen

nxcout.package() calls tell() on every patch it makes, so a line in the notes is all it takes. No change of the format:

  INF1 notes  "New features: A; B." before the notes the patch has. NXC Games shows it on the game's detail card (key I,
              "What it changes"), make_nfo.py under "Note". It lies after the lines a loader reads in INF1's first 252 bytes.
  HLP1 fix    the main line's help, seen on the patch's own menu when that line's key is pressed: "New: A; B" when it fits
              two rows of 32, else where to read them. Help the patch already has stays.

A patch of a game without such lines is not touched, byte for byte.

    python -m nexclash.newfeat add PATCH.nxc GAME [GAME_2 ...] --game SLUG    a patch made by hand or by a release command
    python -m nexclash.newfeat check PATCH.nxc --game SLUG                    exit 1: a line of the notes is not in the patch
"""
import os
import re
import sys

from nexclash import alpha

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LINE = re.compile(r'^- New feature:[ \t]*(.*?)[ \t]*\r?$', re.M)
MAX = 60                        # characters of one feature
HEAD = 'New features: '
TOLD = re.compile(r'^New features: .*?\.(?: |$)')       # what tell() wrote before; PARTS keeps ". " and ";" out of a feature
PARTS = re.compile(r';|\.\s|\.$| \| ')
CARD = '%d new feature%s: press I on this game in NXC Games'


def features(text):
    """The features of a game's notes, in their order ("none" and the template's <...> are not features)."""
    return [x for x in LINE.findall(text) if x.lower() != 'none' and not x.startswith('<')]


def problems(lines):
    """What keeps these lines out of a patch -> [message]."""
    bad = []
    for x in lines:
        if not x:
            bad.append('an empty "- New feature:" line: say what the player gets, or remove it')
        elif len(x) > MAX:
            bad.append('"- New feature:" text of %d characters, the most is %d: %r' % (len(x), MAX, x))
        elif not (x.isascii() and x.isprintable()):
            bad.append('"- New feature:" text must be plain ASCII: %r' % x)
        elif PARTS.search(x):
            bad.append('"- New feature:" text is one phrase without ";", " | " or a full stop: %r' % x)
    bad += ['"- New feature:" twice: %r' % x for x in sorted({x for x in lines if lines.count(x) > 1})]
    from nexclash import nxc
    if not bad and len(sentence(lines)) > nxc.NOTE_MAX:
        bad.append('the "- New feature:" lines take %d characters, INF1 notes hold %d' % (len(sentence(lines)), nxc.NOTE_MAX))
    return bad


def sentence(lines):
    return HEAD + '; '.join(lines) + '.' if lines else ''


def menu_help(lines):
    """The main line's help, wrapped for the menu's two rows of 32."""
    from nexclash import nxc
    try:
        return nxc.wrap_help('New: ' + '; '.join(lines))
    except nxc.Wrong:
        return nxc.wrap_help(CARD % (len(lines), 's' if len(lines) > 1 else ''))


def missing(f, lines):
    """The features of lines the .nxc f does not tell."""
    from nexclash import nxc
    m = TOLD.match(alpha.split(nxc.text_fields(f, b'INF1').get('notes', ''))[1])
    told = m.group(0).strip()[len(HEAD):-1].split('; ') if m else []
    return [x for x in lines if x not in told]


def tell(f, game, lines):
    """The .nxc f with its new features told, read back; f itself without any. ValueError: a line no patch can hold, no room
    in the notes, a feature not found on read-back, or a changed menu head. The builds it gives stay the same."""
    from nexclash import nxc
    if not lines:
        return f
    bad = problems(lines)
    if bad:
        raise ValueError('; '.join(bad))
    warned, old = alpha.split(nxc.text_fields(f, b'INF1').get('notes', ''))
    old = TOLD.sub('', old, count=1)
    text = ' '.join(x for x in (warned, sentence(lines), old) if x).strip()
    if len(text) > nxc.NOTE_MAX:
        raise ValueError('INF1 notes would be %d characters, the most is %d: shorten the patch\'s notes (%d) or the "- New '
                         'feature:" lines (%d)' % (len(text), nxc.NOTE_MAX, len(old), len(sentence(lines))))
    g = nxc.set_field(f, game, 'notes', text)
    had = nxc.help_texts(f).get('fix', '')
    if nxc.has_main_line(g) and (not had or had.startswith('New: ') or 'press I on this' in had):
        g = nxc.set_help(g, game, {'fix': menu_help(lines)})
    head = lambda x: {k: v for k, v in nxc.inf1_head(x).items() if k in nxc.MENU_KEYS + (nxc.PACK_KEY, 'mark')}
    if head(g) != head(f):
        raise ValueError('the new features moved a line the menu reads')
    if missing(g, lines):
        raise ValueError('a new feature is not in the patch: %s' % '; '.join(missing(g, lines)))
    return g


def notes_of(slug):
    """games/<slug>.md's text; ValueError without the file."""
    p = os.path.join(ROOT, 'games', slug + '.md')
    if not os.path.isfile(p):
        raise ValueError('no games/%s.md' % slug)
    return open(p, encoding='utf-8').read()


def slug_of(z80, a=None):
    """The notes' slug for a start snapshot: its record's, else that of the engine that builds it -> slug or None."""
    import hashlib
    from nexclash import recstore
    recs = recstore.all_records()
    h = hashlib.md5(open(z80, 'rb').read()).hexdigest()
    docs = [r['doc'] for r in recs if r['inputs']['snapshot'].get('md5') == h]
    if not docs:
        try:
            from skoolkit.snapshot import Snapshot
            from nexclash.engines import find
            mod = find(Snapshot.get(str(z80)), a)
        except Exception:                   # noqa: BLE001 - no engine knows it: no notes of ours to read
            mod = None
        if mod is None:
            return None
        short = mod.__name__.split('.')[-1]
        docs = [r['doc'] for r in recs if short in r.get('own_modules', [])] or [short + '.md']
    names = {os.path.splitext(os.path.basename(d))[0] for d in docs}
    names = {n for n in names if os.path.isfile(os.path.join(ROOT, 'games', n + '.md'))}
    return names.pop() if len(names) == 1 else None


def media(paths):
    """The game file's bytes, or a set's, as nxc.py takes them."""
    from nexclash import nxc
    raw = [open(p, 'rb').read() for p in paths]
    return raw[0] if len(raw) == 1 else nxc.FileSet(raw, [nxc.kind_of_name(str(p)) for p in paths])


def told_in(path, a, z80, say, more=()):
    """nxcout.package's step: the patch file just made tells its game's new features, before its recipe is written.
    more: features the shared code added itself (nexclash/joyauto), left out when a line of the notes says joystick."""
    slug = slug_of(z80, a)
    lines = features(notes_of(slug)) if slug else []
    lines += [x for x in more if not any('joystick' in y.lower() for y in lines)]
    if not lines:
        return
    f = open(path, 'rb').read()
    g = tell(f, media(getattr(a, 'nxcr_media', [z80])), lines)
    if g != f:
        with open(path, 'wb') as out:
            out.write(g)
    say('            new features told in the patch (games/%s.md): %s' % (slug, '; '.join(lines)))


def notes_check(root=ROOT):
    """Every games/*.md: lines no patch can hold -> [problem] (tools/rulecheck.py)."""
    out = []
    for n in sorted(os.listdir(os.path.join(root, 'games'))):
        if n.endswith('.md'):
            text = open(os.path.join(root, 'games', n), encoding='utf-8').read()
            if '- New feature:' in text:
                out += ['games/%s: %s' % (n, x) for x in problems(features(text))]
    return out


def _made_up(title='T'):
    """A made-up snapshot and a patch of its plain conversion -> (the game's bytes, the .nxc's)."""
    import tempfile
    from nexclash import build, nxc, nxcout, sdsave
    nxc.ZX0_DIR = nxcout.zx0_dir()
    with tempfile.TemporaryDirectory() as d:
        z, n = os.path.join(d, 'T.z80'), os.path.join(d, 'T_sprites.nex')
        sdsave._test_snapshot(z)
        build.plain(z, n, log=lambda *x: None)
        f = nxc.make(z, n, dict(file='T.z80', title=title), dict(version='1.0'))[0]
        return open(z, 'rb').read(), f


def selfcheck():
    """No game data: a made-up patch, lines that must fail, planted faults -> [problems]."""
    import tempfile
    from nexclash import nxc
    bad = []
    text = 'x\n- New feature: Smooth scrolling (option)\r\n- New feature: none\n- New feature: <text>\n- New feature: Saves to the card\n'
    two = features(text)
    if two != ['Smooth scrolling (option)', 'Saves to the card']:
        bad.append('features: %r' % (two,))
    for lines, word in (([''], 'empty'), (['x' * (MAX + 1)], 'the most is %d' % MAX), (['caf\u00e9'], 'ASCII'),
                        (['a; b'], 'one phrase'), (['Two. Things'], 'one phrase'), (['a', 'a'], 'twice'),
                        ([('%02d' % i) * 30 for i in range(20)], 'INF1 notes hold')):
        if not any(word in x for x in problems(lines)):
            bad.append('problems: %r passed (%s)' % (lines[0][:20], word))
    if problems(two + ['x' * MAX]):
        bad.append('problems: good lines refused')
    if menu_help(two) != 'New: Smooth scrolling (option);'.ljust(32) + 'Saves to the card':
        bad.append('menu help: %r' % menu_help(two))
    if menu_help(['x' * MAX, 'y' * MAX]) != nxc.wrap_help(CARD % (2, 's')):
        bad.append('menu help of long lines: %r' % menu_help(['x' * MAX, 'y' * MAX]))
    try:
        game, f = _made_up()
    except Exception as e:                  # noqa: BLE001
        return bad + ['the made-up patch: %s' % e]
    if tell(f, game, []) != f:
        bad.append('a patch without features changed')
    f = nxc.set_field(f, game, 'notes', 'Old notes. More.')
    g = tell(f, game, two)
    if nxc.text_fields(g, b'INF1')['notes'] != 'New features: %s. Old notes. More.' % '; '.join(two) or \
            nxc.help_texts(g).get('fix') != menu_help(two):
        bad.append('tell: %r, %r' % (nxc.text_fields(g, b'INF1'), nxc.help_texts(g)))
    if nxc.apply(g, game=game) != nxc.apply(f, game=game):
        bad.append('tell changed what the patch gives')
    if tell(g, game, two) != g:
        bad.append('telling twice is not telling once')
    three = tell(g, game, two[1:] + ['Third'])
    if nxc.text_fields(three, b'INF1')['notes'] != 'New features: Saves to the card; Third. Old notes. More.':
        bad.append('new lines do not replace the old: %r' % nxc.text_fields(three, b'INF1')['notes'])
    if missing(g, two) or missing(f, two) != two or missing(g, two + ['Third']) != ['Third'] or missing(g, ['Saves']) != ['Saves']:
        bad.append('a feature the patch lacks is not found')
    own = nxc.set_help(f, game, {'fix': 'Own help'})
    if nxc.help_texts(tell(own, game, two))['fix'] != 'Own help':
        bad.append('the patch\'s own help was replaced')
    try:
        tell(nxc.set_field(f, game, 'notes', 'n' * nxc.NOTE_MAX), game, two)
        bad.append('no room in the notes was not refused')
    except ValueError as e:
        if 'shorten' not in str(e):
            bad.append('no room in the notes: %s' % e)
    with tempfile.TemporaryDirectory() as d:
        os.mkdir(os.path.join(d, 'games'))
        with open(os.path.join(d, 'games', 'g.md'), 'w') as o:
            o.write('- New feature: %s\n' % ('x' * 61))
        if len(notes_check(d)) != 1:
            bad.append('notes_check passed a line of 61')
    return bad


def main(argv):
    import argparse
    ap = argparse.ArgumentParser(prog='python -m nexclash.newfeat', description=__doc__.split('\n')[0])
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('add')
    p.add_argument('patch'); p.add_argument('files', nargs='+'); p.add_argument('--game', required=True)
    p = sub.add_parser('check')
    p.add_argument('patch'); p.add_argument('--game', required=True)
    a = ap.parse_args(argv)
    try:
        lines = features(notes_of(a.game))
        f = open(a.patch, 'rb').read()
        if a.cmd == 'add':
            g = tell(f, media(a.files), lines)
            if g != f:
                with open(a.patch, 'wb') as out:
                    out.write(g)
            f = g
        bad = problems(lines) + ['not told in the patch: %s' % x for x in missing(f, lines)]
    except (OSError, ValueError) as e:
        bad, lines = [str(e)], []
    print('\n'.join('FAIL ' + x for x in bad) or 'OK: %d new feature(s) told: %s' % (len(lines), '; '.join(lines) or 'none in the notes'))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
