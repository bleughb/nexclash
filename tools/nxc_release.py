#!/usr/bin/env python3
"""From a game's record to a finished .nxc patch for the nxc repository: a new patch, or the update of a published one.

  python tools/nxc_release.py SLUG --repo NXC_CHECKOUT --out FOLDER --dumps FILE_OR_FOLDER [...]
        --release "Title (Year)(Publisher)"   its name in the catalogue (default: the record's, docs/games_table.json)
        --pok GAME.pok                        cheats: each POKE is proven against the record's recording, or left out with the reason
        --version 1.1 --changes "..."         needed for an update: the checkout has a patch of this game already (found by its files)
        --settings FILE.json                  what only this game needs (below); the record's own "nxc" field is read first
        --inputs FOLDER                       the record's input files (default: $NEXCLASH_REFERENCE)
        --remake PATCH.nxc                    a proof: the same release again under that patch's key, compared byte for byte
        --no-loader                           without the loader's run (it needs sjasmplus and Python's z80 package); said in the result

It builds the game (`nexclash.py auto`), checks each build against the record, measures what they carry of the game
(nexclash/derived.py: pictures without a reason stop it), makes the patch accept every dump (nexclash/nxcdumps.py), starts every
choice of the menu in the simulator, applies every choice with every dump, runs the released loader on the patch, and writes
FOLDER/RELEASE/: the patch (.nxc), its recipe (.nxcr), its notes (.nfo). FOLDER/work has the builds, log.txt and result.json.
Every patch gets the cheats' menu in play (G+H): the place for it is found on the recording and the build, and the menu is opened and
used in OverSpec ($NEXCLASH_OVERSPEC); no safe place, or no proven cheat: it stops, unless the settings say why. The keys a player
needs stand in the patch's notes and the .nfo.
An update keeps the published patch's name, files, cheats, loading picture, help lines, credits, menu in play and wording; it
stops when a file the published patch accepts is not among the dumps. It writes nothing into the checkout and sends nothing
anywhere: the last lines say what to do there. "Seen in play" is the record's mark, not this tool's business.

Settings (every key may be left out):
  title, publisher, year       where the release name does not say them right
  main                         the output that is the main build (default: sprites)
  toggles                      {"Menu line": {"output": "plain", "what": "..."}}, for an engine whose packager makes none
  tape_banks, main_line        [17, 31] and false: a build whose further banks come from the player's tape, the first of the dumps
  cheats                       {"names": {"46862": "Blows harmless"}, "leave": [41251], "most": 8}, by a POKE's first address
  help                         {"Menu line": "two rows of 32"}      colour_sets   {"Enhanced": "how it looks"}
  fields                       {"tested": "...", "replay": "..."}: lines of INF1 and PRF1, set last ("" takes one out)
  play_menu                    {"hook": "7161", "expect": "3a785c", "bank": 47, ...}: the arguments of the checkout's play_menu.py,
                               in place of the place nexclash/menuhook.py finds
  start_keys                   the keys from the title into play, where the notes have no `- Pace start:` line
  no_play_menu, no_cheats      why this patch has no menu in play, or no cheat: 5 words or more (without cheats both are needed)
  keys                         {"SD save": "menu, 2, then ENTER"}: as the notes' `- Player keys:` lines (nexclash/playerkeys.py)
"""
import argparse
import collections
import contextlib
import copy
import glob
import hashlib
import json
import os
import re
import runpy
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import traceback
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
SIZE = 16384                                # not-address: bytes of a bank
PLACES = {5: 0x4000, 2: 0x8000, 0: 0xC000}  # where a 48K game has its banks
CREDIT = 'Built with NexClash by Dean Woodyatt (Bleugh.biz, bleughb/nexclash, GPL-3.0-or-later)'
TAPES = ('.tap', '.tzx')
KINDS = TAPES + ('.z80', '.sna')
GOOD_CHEAT = re.compile(r'inf|immun|invinc|energy|lives|time|ammo|fuel', re.I)
HELP = [(r'^Original colours$', 'The original colours in cells, without the added colour.'),
        (r'^No figure outlines?$', 'The figures without the thin line round them.'),
        (r'see-through', 'The figures as in the original: the scenery shows through them.'),
        (r'^Solid figures$', 'Solid figures: nothing shows through them.'),
        (r'^Joystick: keys', "A joystick presses the game's own keys. Needs core 3.01.10+."),
        (r'^Joystick: Sinclair', 'A joystick plays as a Sinclair one. Needs core 3.01.10+.'),
        (r'^Joystick', 'Play with a joystick. Needs core 3.01.10+.'),
        (r'steady|busy', 'Busy scenes run without the slowdown of the original.')]


def md5(data):
    return hashlib.md5(data).hexdigest()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def rd(path):
    with open(path, 'rb') as f:
        return f.read()


def wr(path, data):
    with open(path, 'wb') as f:
        f.write(data)


class Fail(Exception):
    """A step that cannot go on: what is wrong, and what to do"""


# ------------------------------------------------------------------------------------------ names, dumps, settings
def parts_of(release):
    """'Curse, The (1987)(Woods, A)' -> ('The Curse', '1987', 'A Woods')"""
    m = re.match(r'(.+?) \((\d{4})[^)]*\)\(([^)]*)\)', release)
    if not m:
        raise Fail('the release name "%s" is not "Title (Year)(Publisher)": give --release' % release)
    title, year, by = m.groups()
    title = re.sub(r"^(.+?), (The|A|An|El|La|Los|Las|Le|L')(?= -|$)", r'\2 \1', title)
    return title.replace(': ', ' - '), year, ' '.join(reversed(by.split(', ', 1))) if ', ' in by else by


def dumps_of(paths):
    """[(name, bytes, path)] of every game file named or lying in the folders named, one a content, the plainest name first"""
    found, seen = [], set()
    for p in paths:
        if not os.path.exists(p):
            raise Fail('no file or folder %s' % p)
        for q in sorted(glob.glob(glob.escape(p) + '/*')) if os.path.isdir(p) else [p]:
            if q.lower().endswith(KINDS) and os.path.isfile(q):
                data = rd(q)
                if md5(data) not in seen:
                    seen.add(md5(data))
                    found.append((os.path.basename(q), data, q))
    return sorted(found, key=lambda x: (not x[0].lower().endswith(TAPES), '[' in x[0], len(x[0]), x[0]))


def ascii_names(dumps, used=()):
    """The names as a patch can hold them: ASCII, each one file"""
    used, out = {u.lower() for u in used}, []
    for name, data, path in dumps:
        name = name.encode('ascii', 'replace').decode().replace('?', '_').replace('...', '').replace('..', '.')
        (stem, ext), n = os.path.splitext(name), 2
        while name.lower() in used:
            name, n = '%s (%d)%s' % (stem, n, ext), n + 1
        used.add(name.lower())
        out.append((name, data, path))
    return out


def settings_of(rec, path):
    out = dict(rec.get('nxc') or {})
    if path:
        with open(path, encoding='utf-8') as f:
            out.update(json.load(f))
    known = {'release', 'title', 'publisher', 'year', 'main', 'toggles', 'tape_banks', 'main_line', 'cheats', 'help', 'colour_sets', 'fields', 'play_menu',
             'start_keys', 'no_play_menu', 'no_cheats', 'keys'}
    if set(out) - known:
        raise Fail('settings: unknown key %s (known: %s)' % (', '.join(sorted(set(out) - known)), ', '.join(sorted(known))))
    return out


def told_paths(text, folders):
    """What a text for players says of this computer: a folder's path"""
    found = re.findall(r'(?<![A-Za-z])[A-Za-z]:[\\/]\w[^\s"]*|/(?:home|Users)/[^\s"]+', text)
    return sorted(set(found) | {f for f in folders if f and len(f) > 3 and f.replace('\\', '/') in text.replace('\\', '/')})


# ------------------------------------------------------------------------------------------ builds
def padded(nxc, main, option):
    """The main build in the option's layout: its own banks, and empty ones where only the option has any. An option of a patch may
    not add a bank below 8 (a start-up table there, say); in a build that lists the bank it is a plain set. -> (.nex, [banks])"""
    a, b = nxc.nex_banks(main), nxc.nex_banks(option)
    bare = lambda h: h[:8] + h[10:18] + h[130:512]              # the header without its banks and their count
    more = sorted(set(b) - set(a))
    if bare(main) != bare(option) or nxc.nex_screen(main) or nxc.nex_screen(option) or set(a) - set(b) or not more:
        raise Fail('the option differs from the main build in more than banks it adds: another start, picture or layout')
    full = option[:512] + b''.join(a.get(k, bytes(SIZE)) for k in b)
    nxc.check_nex(full)
    got = nxc.nex_banks(full)
    if list(got) != list(b) or any(got[k] != a[k] for k in a) or any(any(got[k]) for k in more):
        raise Fail('the padded build is not the main build with empty banks')
    return full, more


def unpadded(full, banks, want):
    """The build before padded(): the one with this MD5, or None"""
    from nexclash import nxc
    have = nxc.nex_banks(full)
    keep = [k for k in have if k not in banks]
    head = bytearray(full[:512])
    head[9] = len(keep)
    for k in banks:
        head[18 + k] = 0
    for ram in (0, 1):
        head[8] = ram
        out = bytes(head) + b''.join(have[k] for k in keep)
        if md5(out) == want:
            return out
    return None


class Random:
    """os for nxc.make with a given nonce and key, in turn: a patch made again under its own key"""

    def __init__(self, nonce, key):
        self.given, self.n = (nonce, key), 0

    def __getattr__(self, name):
        return getattr(os, name)

    def urandom(self, n):
        self.n += 1
        return self.given[(self.n - 1) % 2][:n]


def keys_of(nxc, patch, games):
    """(nonce, key) of a patch one of these files opens"""
    for g in games:
        try:
            return patch[nxc.NONCE_AT:nxc.CHECK_AT], nxc.check_key(patch, g).master
        except ValueError:
            continue
    raise Fail('none of the files opens the patch to compare with')


def differences(nxc, new, old, game):
    """What two patches differ in, a line each: clear text field by field, every other block as it is once opened"""
    from nexclash import nxcdumps
    out = []
    a, b = (nxc.check_key(f, game) for f in (new, old))
    for tag in (b'INF1', b'PRF1', b'HLP1'):
        x, y = nxc.text_fields(new, tag), nxc.text_fields(old, tag)
        for k in sorted(set(x) | set(y)):
            if x.get(k) != y.get(k):
                out.append('%s %s: now %r, there %r' % (tag.decode(), k, x.get(k), y.get(k)))
        if x == y and list(x) != list(y):
            out.append('%s: the same fields in another order' % tag.decode())
    names = lambda f: [(e['files'][0][0], nxc.target_md5s(e)[0]) for e in nxc.targets(f)]
    if names(new) != names(old):
        out.append('files accepted: only now %s, only there %s%s' % (sorted(set(names(new)) - set(names(old))), sorted(set(names(old)) - set(names(new))),
                                                                     '' if set(names(new)) != set(names(old)) else '; another order'))
    sites = [nxcdumps.sites_of(nxc, x[0], x[1]) for x in (a, b)]
    if sites[0] != sites[1]:
        out.append('SIT1: %d bytes now, %d there, %d of them differ' % (len(sites[0]), len(sites[1]), sum(sites[0].get(k) != sites[1].get(k) for k in set(sites[0]) | set(sites[1]))))
    rest = lambda x: collections.Counter((t, bytes(d)) for t, d in x[1] if t not in (b'INF1', b'PRF1', b'HLP1', b'TGT1', b'SIT1'))
    only = rest(a) - rest(b), rest(b) - rest(a)
    if (only[0] or only[1]) and new[nxc.NONCE_AT:nxc.CHECK_AT] == old[nxc.NONCE_AT:nxc.CHECK_AT]:
        out.append('blocks: only now %s, only there %s' % tuple(sorted(collections.Counter(t.decode() for t, _ in o.elements()).items()) for o in only))
    return out


def told_apart(a, b, at=''):
    """The places where two recipes hold other values, one a line"""
    if isinstance(a, dict) and isinstance(b, dict):
        return [x for k in sorted(set(a) | set(b)) for x in (
            told_apart(a[k], b[k], at + '/' + k) if k in a and k in b else ['%s/%s: only %s' % (at, k, 'now' if k in a else 'there')])]
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        return [x for i, (u, v) in enumerate(zip(a, b)) for x in told_apart(u, v, '%s/%d' % (at, i))]
    return [] if a == b else ['%s: now %.80r, there %.80r' % (at, a, b)]


# ------------------------------------------------------------------------------------------ words
def help_line(name, what, own):
    """An option's help on the menu: the settings', a known kind's, or the engine's own words when they are short enough"""
    if name in own:
        return own[name]
    for rx, t in HELP:
        if re.search(rx, name, re.I):
            return t
    t = re.sub(r'\s+', ' ', re.sub(r'\([^)]*\)', '', what or '').split(';')[0]).strip().rstrip('.')
    while len(t) > 60 and re.search(r'[,:]', t):
        t = re.split(r'[,:](?=[^,:]*$)', t)[0].strip()
    return t[0].upper() + t[1:] + '.' if 3 < len(t) <= 60 else None


def tested(rec, mark):
    """INF1 tested: what was really done, from the record; no names of people"""
    builds = {o.get('md5') for o in rec['outputs'].values()}
    board = [b for b in (rec.get('mark') or {}).get('board', []) if b.get('result') == 'pass']
    here = [b for b in board if b['build'] in builds]
    word = 'Check mark: %s. ' % mark.capitalize()
    if here:
        return word + 'Played briefly by a person on a ZX Spectrum Next (%s), %s, this version.' % (here[-1]['board'], here[-1]['date'])
    if board:
        return word + 'An earlier version was played briefly by a person on a ZX Spectrum Next (%s), %s; this version has not been yet.' % (
            board[-1]['board'], board[-1]['date'])
    if mark == 'beta':
        return word + 'Automatic checks only: no person has tried this patch yet, on a Next or in an emulator.'
    if mark == 'silver':
        return word + 'A replay of a whole recorded play matched the original; not yet played by a person on a ZX Spectrum Next.'
    return word + 'Not yet played by a person on a ZX Spectrum Next.'


def replay(rec, mark):
    """PRF1 replay: the record's own verification of these bytes, a full one or the short check"""
    ev = (rec.get('mark') or {}).get('evidence') or {}
    dates = [(rec.get(k) or {}).get('date') for k in ('verified', 'checked')]
    if mark == 'silver' and ev.get('reach'):
        return 'matched the original on %s, %s; this build passed the check on the recording %s' % (
            re.sub(r'^verify: ', '', ev['reach']), ev.get('date', ''), dates[1] or dates[0])
    if any(dates):
        return 'this build passed its check against a recorded play of the original, %s (NexClash record %s)' % (max(d for d in dates if d), rec['name'])
    return 'not verified'


def pok_text(trainers):
    """A .pok with a patch's own cheats"""
    out = ''
    for _, name, pokes in trainers:
        lines = ['%s %d %d %d 0' % ('Z' if i == len(pokes) - 1 else 'M', 8 if b in PLACES else b, PLACES.get(b, 0xC000) + o, v)
                 for i, (b, o, v) in enumerate(pokes)]
        out += 'N%s\n%s\n' % (name, '\n'.join(lines))
    return out + 'Y\n'


# ------------------------------------------------------------------------------------------ the release
STEPS = ('inputs', 'build', 'check_builds', 'carried', 'from_48k', 'cheats', 'words', 'accept_dumps', 'published', 'pak', 'every_choice', 'loader', 'recipe')


def there(a):
    """Every file and folder named on the command line is there, or a Fail that names it"""
    for x in ('repo', 'pok', 'settings', 'inputs', 'remake'):
        p = getattr(a, x, None)
        if p and not (os.path.isdir(p) if x in ('repo', 'inputs') else os.path.isfile(p)):
            near = glob.glob(os.path.join(glob.escape(os.path.dirname(p)), '*' + os.path.splitext(p)[1])) if x == 'remake' else []
            raise Fail('--%s %s is not there%s' % (x, p, '; in that folder: ' + ', '.join(map(os.path.basename, near)) if near else ''))


class Release:
    def __init__(self, a):
        there(a)
        self.a, self.slug = a, a.slug
        self.repo, self.out = os.path.abspath(a.repo), os.path.abspath(a.out)
        self.work = os.path.join(self.out, 'work')
        os.makedirs(self.work, exist_ok=True)
        self.log = open(os.path.join(self.work, 'log.txt'), 'w', encoding='utf-8')
        self.r = dict(slug=self.slug, steps={})
        if not os.path.isfile(os.path.join(self.repo, 'tools', 'nxc.py')):
            raise Fail('--repo %s is no checkout of the nxc repository (no tools/nxc.py)' % a.repo)
        path = os.path.join(ROOT, 'docs', 'records', self.slug + '.json')
        if not os.path.isfile(path):
            raise Fail('no record docs/records/%s.json' % self.slug)
        with open(path, encoding='utf-8') as f:
            self.rec = json.load(f)
        self.set = settings_of(self.rec, a.settings)
        from nexclash import nxcdumps
        self.nxc = nxcdumps.packager(os.path.join(self.repo, 'tools', 'nxc.py'))
        self.dumps = dumps_of(a.dumps)
        self.mark = (self.rec.get('mark') or {}).get('mark') or 'beta'
        self.model = rd(a.remake) if a.remake else None
        if a.remake:
            nonce, key = keys_of(self.nxc, self.model, [d for _, d, _ in self.dumps])
            self.nxc.os = Random(nonce, key)
            self.key = nonce.hex(), key.hex()

    def say(self, *x):
        print(*x, file=self.log, flush=True)

    def tool(self, argv):
        """The checkout's nxc.py, its words in the log"""
        with contextlib.redirect_stdout(self.log):
            self.nxc.run(argv)

    def through(self, *argv):
        """The patch through one nxc.py command that reads PATCH GAME and writes -o"""
        p, q = (os.path.join(self.work, n) for n in ('step.nxc', 'step2.nxc'))
        wr(p, self.f)
        self.tool([argv[0], p] + [x if x is not None else self.start for x in argv[1:]] + ['-o', q])
        self.f = rd(q)
        for x in (p, q):
            os.remove(x)

    def field(self, key, value):
        try:
            self.f = self.nxc.set_field(self.f, self.game, key, value)
        except self.nxc.Wrong as e:
            raise Fail('%s=%r: %s' % (key, value[:60], e))

    # ---------------------------------------------------------------- what goes in
    def inputs(self):
        import selftest
        src = self.a.inputs or os.environ.get('NEXCLASH_REFERENCE') or ''
        staged = os.path.join(self.work, 'inputs')
        shutil.rmtree(staged, ignore_errors=True)
        folder, why = selftest.stage(self.rec, src, staged)
        if why:
            raise Fail('the record\'s input files: %s (--inputs FOLDER, or $NEXCLASH_REFERENCE)' % why)
        snap = self.rec['inputs']['snapshot']
        self.folder, self.start = folder, os.path.join(folder, snap['name'])
        self.game = rd(self.start)
        self.tapes = selftest._tapes(self.rec, folder)
        have = {md5(d) for _, d, _ in self.dumps}
        self.old = self.old_path = None
        for p in sorted(glob.glob(glob.escape(self.repo) + '/patches/*/*.nxc')):        # published already?
            f = rd(p)
            if f == self.model:                                                         # made again: as if it were not there yet
                continue
            named = {m for e in self.nxc.targets(f) for m in self.nxc.target_md5s(e)}
            if md5(self.game) in named or len(named & have) > len(have) / 2:
                self.old, self.old_path = f, p
                break
        with open(os.path.join(ROOT, 'docs', 'games_table.json'), encoding='utf-8') as f:
            row = json.load(f)['games'].get(self.slug) or {}
        name = self.a.release or self.set.get('release') or (os.path.basename(os.path.dirname(self.old_path)) if self.old else None) or row.get('name') or self.rec['game']
        title, year, by = parts_of(name)
        self.title, self.year, self.by = self.set.get('title') or title, self.set.get('year') or year, self.set.get('publisher') or by
        if re.search(r'[:*?"<>|/]', name + self.title):
            raise Fail('"%s" cannot be a folder\'s name: give --release' % name)
        self.release = name.replace(': ', ' - ')
        self.stem = os.path.basename(self.old_path)[:-4] if self.old else self.title
        if self.old and not (self.a.version and self.a.changes):
            raise Fail('%s is published already (version %s): an update needs --version and --changes "..."' % (
                self.release, self.nxc.text_fields(self.old, b'INF1').get('version')))
        self.r.update(title=self.title, release=self.release, mark=self.mark, update=bool(self.old))
        print('%s: %s, %d dumps to hand' % (self.release, 'an update of the published patch' if self.old else 'a new patch', len(self.dumps)), flush=True)

    def build(self):
        rb, out = self.rec.get('rebuild') or {}, os.path.join(self.work, 'build')
        shutil.rmtree(out, ignore_errors=True)
        args = [x for x in rb.get('args') or [] if x not in ('--no-nxc', '--no-record')]
        cmd = ['auto', self.start] + args + ['--no-record', '--nex', '-o', out, '--title', self.title, '--publisher', '%s, %s' % (self.by, self.year)] + self.tapes
        for x in rb.get('rzx') or []:
            cmd += ['--rzx', os.path.join(self.folder, x)]
        if rb.get('decisions'):
            p = os.path.join(self.work, 'decisions.json')
            with open(p, 'w') as f:
                json.dump(rb['decisions'], f)
            cmd += ['--decisions', p]
        if self.a.patch_by:
            cmd += ['--patch-by', self.a.patch_by]
        env = dict(os.environ, NEXCLASH_CONFIG=os.path.join(self.work, 'config.json'), **(rb.get('env') or {}))
        if self.a.patch_by:
            env['NEXCLASH_PATCH_BY'] = self.a.patch_by
        elif not env.get('NEXCLASH_PATCH_BY'):
            from nexclash import nxcout
            who = nxcout.patch_by(argparse.Namespace())[0]
            if not who:
                raise Fail('whose patch is it? --patch-by "Your Name"')
            env['NEXCLASH_PATCH_BY'] = who
        self.who = env['NEXCLASH_PATCH_BY']
        run = [sys.executable, '-W', 'ignore']
        run += [os.path.abspath(__file__), '--as-key', *self.key, '--'] if self.a.remake else [os.path.join(ROOT, 'nexclash.py')]
        p = os.path.join(self.work, 'auto.log')
        with open(p, 'w') as f:
            code = subprocess.call(run + cmd, cwd=ROOT, env=env, stdout=f, stderr=subprocess.STDOUT)
        with open(p, errors='replace') as f:
            log = f.read()
        made = glob.glob(glob.escape(out) + '/*.nxc')
        self.pad, self.tape = {}, None
        if not code and not made:
            made = [self.package(out)]
        if code or len(made) != 1:
            why = next((x for x in reversed(log.splitlines()) if re.search('NXC|Error|refused|FAILED', x)), log.strip()[-200:])
            raise Fail('the build gave no patch (exit code %d): %s; all of it: %s' % (code, why.strip()[:220], p))
        self.f = rd(made[0])
        if self.tape:
            self.start, self.game = self.tape, rd(self.tape)

    def package(self, out):
        """The patch where `auto` makes none: an option that adds a bank below 8, a main build that is no sprite build, or a build
        whose later parts come from the player's tape"""
        from nexclash import nxcout, runchecks
        name = os.path.splitext(os.path.basename(self.start))[0]
        main = self.set.get('main', 'sprites')
        ours = {o['md5']: k for k, o in self.rec['outputs'].items()}
        files = {ours[md5(rd(p))]: p for p in glob.glob(glob.escape(out) + '/*.nex') if md5(rd(p)) in ours}
        if main not in files:
            raise Fail('no build of the record\'s "%s" output: %s' % (main, ', '.join(sorted(files)) or 'none of its builds'))
        toggles = {t: (files[x['output']], False, x['what'], {}) for t, x in (self.set.get('toggles') or {}).items()}
        if self.set.get('tape_banks'):
            return self.from_tape(out, files[main], toggles)
        colours = {}
        option = files.get('enhanced')
        if option and main == 'sprites':
            full, banks = padded(self.nxc, rd(files[main]), rd(option))
            self.pad = dict(banks=banks, record=md5(rd(files[main])), build=md5(full), output=main)
            wr(files[main], full)
            colours = {'Enhanced': option}
            self.say('padded: banks', banks, 'empty beside', self.pad['record'], '->', self.pad['build'])
        elif not toggles:
            raise Fail('`auto` made no patch of these builds (its reason: %s). settings: "toggles" names the options of a build without them' % (
                os.path.join(self.work, 'auto.log')))
        p = argparse.ArgumentParser()
        nxcout.add_args(p)
        argv = ['--title', self.title, '--patch-by', self.who, '--publisher', '%s, %s' % (self.by, self.year)]
        named = [n for n, d, _ in self.dumps if md5(d) == md5(self.game)]
        ns = p.parse_args(argv + (['--target-file', named[0]] if named and self.pad else []))
        ns.z80, ns.out, ns.pok, ns.quick = self.start, out, None, None
        with open(os.path.join(out, name + '_report.txt')) as f:
            rep = f.read()
        from nexclash import nxc as own
        if self.a.remake:
            own.os = Random(*(bytes.fromhex(x) for x in self.key))
        with contextlib.redirect_stdout(self.log):
            return nxcout.make(ns, self.start, out, name, files[main], rep, self.say, colours=colours, toggles=toggles, checks=runchecks.read(out, name))

    def from_tape(self, out, main, toggles):
        """The player's own tape as the game: the banks of later parts are taken from it, never carried"""
        tapes = [p for n, _, p in self.dumps if n.lower().endswith(TAPES)]
        if not tapes:
            raise Fail('"tape_banks" needs the tape among the dumps')
        made = os.path.join(out, 'tapes.nxc')
        low, high = self.set['tape_banks']
        argv = ['make', main, tapes[0], '--start', self.start, '-o', made, '--title', self.title, '--publisher', '%s, %s' % (self.by, self.year),
                '--patch-by', self.who, '--patch-version', '1.0', '--build', self.slug + '_sprites', '--credit', CREDIT]
        argv += [] if self.set.get('main_line', True) else ['--no-main-line']
        for b in range(low, high + 1):
            argv += ['--tape-bank', str(b)]
        for t, x in toggles.items():
            argv += ['--toggle', '%s=%s' % (t, x[0])]
        self.tool(argv)
        self.tape = tapes[0]
        return made

    def check_builds(self):
        """Each .nex a choice gives is one of the record's"""
        nxc, ours = self.nxc, {o['md5']: k for k, o in self.rec['outputs'].items()}
        for x in self.rec.get('rework') or []:
            ours.update({o['md5']: 'rework ' + k for k, o in (x.get('outputs') or {}).items()})
        if self.pad:
            ours[self.pad['build']] = self.pad['output']
        self.files = {md5(rd(p)): p for p in glob.glob(glob.escape(os.path.join(self.work, 'build')) + '/*.nex')}
        self.toggles = [n for n, _ in nxc.toggles_of(self.f)]
        self.colours = [e['name'].decode('ascii', 'replace') for e in nxc.offered(self.f, nxc.KIND_COLOURS, big=True)]
        got = {'default': md5(nxc.apply(self.f, game=self.game))}
        got.update({t: md5(nxc.apply(self.f, game=self.game, toggles=[t])) for t in self.toggles})
        got.update({c: md5(nxc.apply(self.f, game=self.game, colours=c)) for c in self.colours})
        if got['default'] not in ours:
            raise Fail('the patch gives %s, the record has %s: is the record of today\'s code?' % (got['default'], ', '.join(sorted(ours))))
        self.r.update(md5=got, outputs={k: ours.get(h) for k, h in got.items()}, padded=self.pad or None,
                      not_in_the_record=[k for k, h in got.items() if h not in ours])

    def carried(self):
        """No pictures of the game in any build the patch gives (the rule); a reason in the record lets one through"""
        from nexclash import derived
        worst = dict(pictures=0, masks=0, copies=0)
        todo = [(os.path.basename(p), lambda p=p: derived.of_nex(p, self.start)) for h, p in sorted(self.files.items()) if h in self.r['md5'].values()]
        for name, measure in todo if todo and not self.tape else [('the patch', lambda: derived.of_patch(self.f, self.game))]:
            m = measure()
            self.say('carried', name, derived.text(m))
            worst = {k: max(worst[k], m[k] + (m['beside'] if k == 'pictures' else 0)) for k in worst}
        self.r['carried'] = worst
        why = (self.rec.get('carried') or {}).get('why')
        if why or not (worst['pictures'] or worst['masks'] or worst['copies'] >= derived.COPIES):
            return
        say = ('a build carries %d bytes of pictures, %d of masks and %d of copies made from the game (%s/log.txt says where)' % (
            worst['pictures'], worst['masks'], worst['copies'], self.work))
        if worst['pictures'] >= derived.CHANCE:
            raise Fail(say + ': make them at start-up (nexclash/startpics.py), or state the reason: python -m nexclash.derived BUILD.nex '
                       '--game START --record %s --why "..."' % self.slug)
        print('warning: %s: look there; so little, or masks alone, may be chance' % say, flush=True)

    def from_48k(self):
        """A start saved on a 128K machine of a game whose snapshots are 48K: the patch is made again from the nearest one, and the
        banks that one does not have come with the build"""
        nxc = self.nxc
        if self.tape or not nxc.snapshot_of(self.game, nxc.kind_of_name(self.start)).is128:
            return
        base, near = nxc.snapshot_of(self.game, nxc.kind_of_name(self.start)).banks, []
        for name, data, path in self.dumps:
            if nxc.kind_of_name(name) == nxc.KIND_Z80 and not nxc.snapshot_of(data, nxc.KIND_Z80).is128:
                banks = nxc.snapshot_of(data, nxc.KIND_Z80).banks
                near.append((sum(x != y for b in banks if b in base for x, y in zip(banks[b], base[b])), name, path))
        if not near or min(near)[0] > nxc.RESIDUAL_MAX:
            return
        n, name, path = min(near)
        out = os.path.join(self.work, 'build')
        argv = ['make', self.files[self.r['md5']['default']], path, '-o', os.path.join(out, 'from48.nxc'), '--title', self.title, '--patch-by', self.who,
                '--patch-version', '1.0', '--build', self.slug + '_sprites', '--credit', nxc.CREDIT, '--publisher', '%s, %s' % (self.by, self.year)]
        for i, t in enumerate(self.toggles):
            b = nxc.apply(self.f, game=self.game, toggles=[t])
            q = self.files.get(md5(b)) or os.path.join(out, 'option%d.nex' % i)
            if not os.path.isfile(q):
                wr(q, b)
            argv += ['--toggle', '%s=%s' % (t, q)]
        was = nxc.toggles_of(self.f), nxc.rules_of(self.f) or None
        if self.colours:
            raise Fail('a colour set of a build from a 128K start with 48K dumps: not done here')
        if self.a.remake:
            nxc.os.n = 0
        self.tool(argv)
        self.f = rd(argv[4])
        if (nxc.toggles_of(self.f), nxc.rules_of(self.f) or None) != was:
            raise Fail('made from a 48K dump, the patch lost an option or a rule')
        self.game, self.start = rd(path), path
        self.r['made_from'] = [name, n]
        self.say('made again from', name, n, 'bytes other than the start')

    # ---------------------------------------------------------------- cheats and words
    def cheats(self):
        nxc = self.nxc
        self.r['cheats_left'] = []
        if self.old and nxc.trainers(self.old):
            p = os.path.join(self.work, 'published.pok')
            with open(p, 'w', newline='') as f:
                f.write(pok_text(nxc.trainers(self.old)))
            self.through('import-pok', p, None)
            if nxc.trainers(self.f) != nxc.trainers(self.old):
                raise Fail('the published cheats do not come back: %s' % [x[1] for x in nxc.trainers(self.f)])
        elif self.a.pok and not nxc.trainers(self.f):
            self.pok(self.a.pok)
        self.r['cheats'] = [x[1] for x in nxc.trainers(self.f)]
        self.menu = self.old_menu() if self.a.remake else self.new_menu()
        for k in ('no_cheats', 'no_play_menu'):
            if k in self.set and not (k == 'no_cheats' and self.r['cheats']):
                self.r[k] = self.set[k]

    def new_menu(self):
        from nexclash import menuhook
        try:
            return menuhook.wanted(self.r['cheats'], self.set, '; '.join(self.r['cheats_left'])[:300])
        except menuhook.NoHook as e:
            raise Fail(str(e))

    def old_menu(self):
        """The patch made again has the menu in play or not, whatever a new one needs"""
        import play_menu
        return any(play_menu.MARK in b for b in self.nxc.nex_banks(self.nxc.apply(self.model, game=self.game)).values())

    def pok(self, path):
        """A .pok's cheats: only those whose every POKE changes code that ran, or a value the game kept, in the record's recording"""
        nxc, left, own = self.nxc, self.r['cheats_left'], self.set.get('cheats') or {}
        rzx = self.recordings()
        if not rzx:
            raise Fail('--pok needs a recording of the record to prove the cheats against')
        ask = []
        with open(path, encoding='latin-1') as f:
            text = f.read()
        for name, lines in nxc.parse_pok(text):
            short = re.sub(r'\s+', ' ', re.sub(r'\[[^\]]*\]|\((?i:alt)[^)]*\)?', '', name)).strip()[:nxc.TRAINER_NAME_MAX]
            short = (own.get('names') or {}).get(str(lines[0][1]), short)
            if lines[0][1] in (own.get('leave') or ()):
                left.append('%s: left out by the settings' % name)
            elif any(not 0 <= v < 256 for _, _, v, _ in lines) or not GOOD_CHEAT.search(name):
                left.append('%s: asks a value or is no plain help' % name)
            elif any(short.lower() == x.lower() for x, _ in ask):
                left.append('%s: a second one of that name' % name)
            elif any(a >= 0xC000 and b >= 8 for b, a, _, _ in lines) and nxc.snapshot_of(rd(os.path.join(self.folder, self.rec['inputs']['snapshot']['name'])), nxc.KIND_Z80).is128:
                left.append('%s: bank not known' % name)
            else:
                ask.append((short, lines))
        from nexclash import pokecheck
        rows = pokecheck.check(os.path.join(self.folder, self.rec['inputs']['snapshot']['name']), rzx[0],
                               [(n, a, b if b < 8 else None, v) for n, ls in ask for b, a, v, _ in ls], frames=self.a.poke_frames) if ask else []
        bad, good, texts = {}, [], []
        for n, a, verdict, why in rows:
            self.say('poke', n, hex(a), verdict, '; '.join(why))
            if verdict == 'SUSPICIOUS':
                bad.setdefault(n, '0x%04X %s' % (a, '; '.join(why).split(':')[0]))
        keep, one = self.f, os.path.join(self.work, 'cheats.pok')
        for n, lines in ask:
            if n in bad:
                left.append('%s: %s' % (n, bad[n]))
                continue
            body = 'N%s\n%s\n' % (n, '\n'.join('%s %d %d %d 0' % ('Z' if i == len(lines) - 1 else 'M', b, a, v) for i, (b, a, v, _) in enumerate(lines)))
            with open(one, 'w', newline='') as f:
                f.write(body + 'Y\n')
            try:
                self.through('import-pok', one, None)
                good.append(n)
                texts.append(body)
            except (nxc.Wrong, SystemExit) as e:
                left.append('%s: %s' % (n, str(e)[:90]))
            self.f = keep
        most = own.get('most', nxc.TRAINERS_SHOWN)
        if good:
            with open(one, 'w', newline='') as f:
                f.write(''.join(texts[:most]) + 'Y\n')
            self.through('import-pok', one, None)
            got = [x[1] for x in nxc.trainers(self.f)]
            if [x.lower() for x in got] != [x.lower() for x in good[:most]]:
                raise Fail('the patch has other cheats: %s, not %s' % (got, good[:most]))
            self.field('cheats_source', 'published POKEs for this game, each checked against its code')
            self.field('trainers_played', 'Not played yet. Each POKE was checked by its bytes: it changes an instruction that ran, or a '
                                          'value the game kept, in a recorded play of this game. All off by default.')

    def whats(self):
        """{menu line: the engine's own words for it}"""
        out = {}
        for p in glob.glob(glob.escape(os.path.join(self.work, 'build')) + '/*_outputs.json'):
            with open(p) as f:
                out = {k: v.get('what') for k, v in json.load(f).get('toggles', {}).items()}
        out.update({k: x.get('what') for k, x in (self.set.get('toggles') or {}).items()})
        return out

    def words(self):
        nxc, rec = self.nxc, self.rec
        from nexclash import newfeat
        self.field('tested', tested(rec, self.mark))
        self.field('replay', replay(rec, self.mark))
        dates = [x['date'] for x in (rec.get('verified'), rec.get('checked')) if x]
        if dates:
            self.field('replay_when', max(dates))
        for k in ('coverage', 'coverage_when'):                 # a rebuild's own "not run": it says nothing of the record's check
            if nxc.text_fields(self.f, b'PRF1').get(k):
                self.field(k, '')
        speed = rec.get('speed') or {}
        if speed.get('pace') and speed.get('build') in self.r['md5'].values():
            self.field('pace', 'ORIGINAL')
            self.field('pace_measured', 'play in an emulator: %+.2f%%' % (100 / speed['pace'] - 100))
            self.field('pace_when', speed['date'])
        with open(os.path.join(ROOT, 'games', os.path.basename(rec['doc'])), encoding='utf-8') as f:
            self.features = newfeat.features(f.read())
        if self.tape or self.r.get('made_from'):                # made by nxc.py itself: the new features as nxcout tells them
            self.f = newfeat.tell(self.f, self.game, self.features)
        whats, have = self.whats(), nxc.text_fields(self.f, b'HLP1')
        self.r['without_help'] = []
        for i, t in enumerate(self.toggles, 1):
            line = help_line(t, whats.get(t), self.set.get('help') or {})
            if not line:
                self.r['without_help'].append(t)
            elif not have.get('toggle_%d' % i):
                self.through('help', None, '--line', 'toggle_%d=%s' % (i, line))
        if self.toggles:                                        # the .nfo lists no options: the note says them
            told = nxc.text_fields(self.f, b'HLP1')
            old = nxc.text_fields(self.f, b'INF1').get('notes', '')
            one = lambda i, t: re.sub(r'\s+', ' ', told.get('toggle_%d' % i, '')).strip().rstrip('.')
            self.field('notes', (old + ' ' if old else '') + 'Options on the menu, all off by default: %s.' % '; '.join(
                '%s: %s' % (t, one(i, t)) if told.get('toggle_%d' % i) else t for i, t in enumerate(self.toggles, 1)))
        for e in nxc.offered(self.f, nxc.KIND_COLOURS):
            key, name = 'enhanced_%d' % e['choice'], e['name'].decode('ascii', 'replace')
            inf = nxc.text_fields(self.old, b'INF1') if self.old else {}
            if not nxc.text_fields(self.f, b'INF1').get(key):
                look = (self.set.get('colour_sets') or {}).get(name) or inf.get(key)
                if not look:
                    raise Fail('say how the colour set "%s" looks: settings, "colour_sets": {"%s": "..."}' % (name, name))
                self.field(key, look)
        g = nxc.set_field(self.f, self.game, 'mark', self.mark)
        if nxc.apply(g, game=self.game) != nxc.apply(self.f, game=self.game):
            raise Fail('the mark changes the build')
        self.f = g
        lack = newfeat.missing(self.f, self.features) if self.features else []
        if lack:
            raise Fail('new features the patch does not tell: %s' % lack)

    # ---------------------------------------------------------------- the player's files
    def accept_dumps(self):
        """Every dump of the game: first those the published patch (or the one made again) accepts, under its names, then the others"""
        from nexclash import nxcdumps
        nxc, have = self.nxc, {md5(d): (d, p) for _, d, p in self.dumps}
        have.setdefault(md5(self.game), (self.game, self.start))
        like = self.model if self.a.remake else self.old        # a remake in the order of the patch it is compared with
        first, self.titles = [], {}
        for e in nxc.targets(like) if like else []:
            name, m = e['files'][0][0], nxc.target_md5s(e)[0]
            if len(e['files']) > 1:
                raise Fail('the published patch takes a set of files (%s ...): add-dump of the checkout\'s nxc.py does such a one' % name)
            if m not in have:
                raise Fail('the published patch accepts %s (MD5 %s), which is not among the dumps: an update may not lose a file' % (name, m))
            self.titles[m] = name, e['title'].decode('ascii')
            first.append((name,) + have[m])
        kind = nxc.kind_of_name(self.start)
        own = nxc.targets(self.f)[0]['files'][0][0]
        used = [own] + [n for n, _, _ in first]
        more = [] if self.a.remake else ascii_names([x for x in self.dumps if md5(x[1]) not in {md5(d) for _, d, _ in first} | {md5(self.game)}], used)
        self.players, rep, carried = [(own, self.game, self.start)], dict(accepted=[], refused=[], differ={}), 0
        for group, sna in ((first, True), (more, False)):
            group = [x for x in group if md5(x[1]) != md5(self.game)]
            self.f, one = nxcdumps.accept(nxc, self.f, self.game, own if nxc.kind_of_name(own) == kind else os.path.basename(self.start),
                                          [(n, d) for n, d, _ in group], sna=sna, used=carried)
            carried += one['carried']
            rep['accepted'] += one['accepted']
            rep['refused'] += one['refused']
            rep['differ'].update(one['differ'])
            self.players += [x for x in group if x[0] in one['accepted']]
            if sna and one['refused']:
                raise Fail('files the published patch accepts, and this one cannot: %s' % '; '.join('%s: %s' % x for x in one['refused']))
        for n, why in rep['refused']:
            print('not accepted: %s: %s' % (n, why), flush=True)
        self.r.update(accepted=[x[0] for x in self.players], refused=rep['refused'], differ=rep['differ'], carried_for_dumps=carried)
        if all(md5(d) == md5(self.game) for _, d, _ in self.players) and len(self.dumps) > len([1 for _, d, _ in self.dumps if md5(d) == md5(self.game)]):
            raise Fail('no dump but the start itself is accepted')

    # ---------------------------------------------------------------- an update
    def published(self):
        """What the published patch has and a new build does not: its files' names, loading picture, words, help lines, menu in play"""
        nxc = self.nxc
        self.want, self.plain = dict(self.r['md5']), self.f
        if not self.old:
            return
        old, inf = self.old, nxc.text_fields(self.old, b'INF1')
        was = nxc.apply(old, game=self.game)
        self.names()
        if nxc.nex_screen(was) and not nxc.nex_screen(nxc.apply(self.f, game=self.game)):
            self.picture(was)
        keep = [(k, inf[k]) for k in ('patch_by', 'credit', 'publisher', 'build_screen', 'colours_by', 'notes', 'fixes', 'cheats_source', 'trainers_played')
                if inf.get(k)]
        keep += [(k, v) for k, v in inf.items() if re.match(r'enhanced_\d+$', k)]
        have = nxc.text_fields(self.f, b'INF1')
        say = '%s: %s' % (self.a.version, self.a.changes)
        for k, v in keep + [('version', self.a.version), ('changes', (inf['changes'] + ' | ' if inf.get('changes') else '') + say)]:
            self.field(k, v)
        for k in ('trainers_played', 'mark'):                   # lines the published one never had: they stay out
            if have.get(k) and not inf.get(k):
                self.field(k, '')
        from nexclash import newfeat
        if inf.get('notes') and self.features and newfeat.missing(self.f, self.features):
            self.f = newfeat.tell(self.f, self.game, self.features)
        before, now = [n for n, _ in nxc.toggles_of(old)], self.toggles
        helps = {}
        for k, v in nxc.text_fields(old, b'HLP1').items():
            m = re.match(r'toggle_(\d+)$', k)
            if m and before[int(m.group(1)) - 1] not in now:
                continue
            helps['toggle_%d' % (now.index(before[int(m.group(1)) - 1]) + 1) if m else k] = (v[:32].rstrip() + ' ' + v[32:].strip()).strip()
        if helps:
            self.f = nxc.set_help(self.f, self.game, helps)
        gone = [n for n in before if n not in now] + [x for x in self.sets(old) if x not in self.colours]
        if gone:
            raise Fail('the published patch has options this build has not: %s' % ', '.join(gone))
        self.r['new_options'] = [n for n in now if n not in before]

    def sets(self, f):
        return [e['name'].decode('ascii', 'replace') for e in self.nxc.offered(f, self.nxc.KIND_COLOURS, big=True)]

    def names(self):
        """The published names and titles of the files it accepts"""
        nxc = self.nxc
        opened, now, k = nxc.check_key(self.f, self.game), nxc.targets(self.f), 0
        bl, by = [[t, d] for t, d in opened[1]], {md5(d): d for _, d, _ in self.players}
        for row in bl:
            if row[0] == b'TGT1':
                m = nxc.target_md5s(now[k])[0]
                if m in self.titles:
                    name, title = self.titles[m]
                    row[1] = nxc.target_block(k, now[k]['kind'], by[m], self.f[nxc.NONCE_AT:nxc.CHECK_AT], opened.master, dict(file=name, title=title))
                k += 1
        self.f = nxc.seal(self.f[:nxc.CHECK_AT], bl, opened[0])
        self.players = [(self.titles.get(md5(d), (n,))[0], d, p) for n, d, p in self.players]
        self.r['accepted'] = [n for n, _, _ in self.players]

    def picture(self, was):
        """The published patch's loading picture"""
        nxc = self.nxc
        build, screen = nxc.apply(self.f, game=self.game), nxc.nex_screen(was)
        head = build[:10] + was[10:12] + build[12:512]
        out = head + screen + build[512:]
        nxc.check_nex(out)
        opened = nxc.check_key(self.f, self.game)
        st, bl = opened[0], []
        for t, d in opened[1]:
            if t == b'NEX1':
                d = st.block(b'NEX1')(nxc.zx0(head))
            elif t == b'OUT1':
                d = st.block(b'OUT1')(struct.pack('<II', zlib.crc32(out), len(out)))
            elif t == b'OPT1':
                level, flags = nxc.options_for([x['kind'] for x in nxc.targets(self.f)], True)
                d = bytes((level, flags | (d[1] & (nxc.OPT_TAPE_MAPS | nxc.OPT_RULES)))) + d[2:3]
            if t == b'BNK1' and not any(x == b'SCR1' for x, _ in bl):
                parts = [screen[i:i + nxc.SCREEN_CHUNK] for i in range(0, len(screen), nxc.SCREEN_CHUNK)]
                bl += [[b'SCR1', struct.pack('<BH', k, len(c)) + st.block(b'SCR1', k)(nxc.zx0(c))] for k, c in enumerate(parts)]
            bl.append([t, d])
        self.f = nxc.seal(self.f[:nxc.CHECK_AT], bl, st)
        for name, kw in self.single():
            got = nxc.apply(self.f, game=self.game, **kw)
            cut = got[:10] + build[10:12] + got[12:512] + got[512 + len(screen):]
            if md5(cut) != self.r['md5'][name]:
                raise Fail('with the loading picture, "%s" is another build' % name)
            self.want[name] = md5(got)
        self.r['picture'] = len(screen)

    def single(self):
        """[(name, arguments for nxc.apply)]: the main build, then each option and colour set alone"""
        return [('default', {})] + [(t, dict(toggles=[t])) for t in self.toggles] + [(c, dict(colours=c)) for c in self.colours]

    def last_words(self):
        """The settings' own lines, and the cheats' menu in play; after them only files are added"""
        for k, v in (self.set.get('fields') or {}).items():
            self.field(k, v)
        self.plain = self.f
        self.menu_in_play()
        self.keys()

    def menu_in_play(self):
        """The cheats' menu (G+H), at the settings' place or the one nexclash/menuhook.py finds, opened and used in the emulator"""
        import play_menu
        from nexclash import menuhook
        menu = self.set.get('play_menu')
        was = self.nxc.apply(self.old, game=self.game) if self.old else None
        if self.old and menuhook.published(play_menu, was) and not self.menu:
            raise Fail('the published patch has the cheats\' menu in play: an update keeps it (settings, "no_play_menu" is for a patch without)')
        if not self.menu:
            return
        if self.a.remake:
            if not menu:
                raise Fail('the patch to make again has the menu in play: settings, "play_menu": {"hook": ..., "expect": ..., "bank": ...}')
            self.f, report = play_menu.add(self.f, self.game, **menuhook.tool_args(menu))
            self.r['play_menu'] = dict(report=str(report).strip().splitlines()[0][:200])
        else:
            pc = self.rec.get('start_pc')
            say = lambda *x: (self.say(*x), print(*x, flush=True))
            try:
                self.f, self.r['play_menu'] = menuhook.release(self.nxc, play_menu, self.f, self.game, self.notes(), self.set, self.recordings(), self.work,
                                                               old=was, others=self.single()[1:], say=say, pc=int(pc, 0) if pc else None)
            except menuhook.NoHook as e:
                raise Fail(str(e))
        self.want = {name: md5(self.nxc.apply(self.f, game=self.game, **k)) for name, k in self.single()}

    def recordings(self):
        rzx = [os.path.join(self.folder, x) for x in (self.rec.get('verify') or {}).get('rzx') or []]
        return [x for x in rzx if os.path.isfile(x)] or sorted(glob.glob(glob.escape(self.folder) + '/*.rzx'))

    def notes(self):
        with open(os.path.join(ROOT, 'games', os.path.basename(self.rec['doc'])), encoding='utf-8') as f:
            return f.read()

    def keys(self):
        """The keys a player needs, in INF1's notes (nexclash/playerkeys.py); a game that owes one and names none stops here"""
        from nexclash import playerkeys
        self.lines = {}
        if self.a.remake and not playerkeys.passage(self.nxc.text_fields(self.model, b'INF1').get('notes', '')):
            return                                              # made before the passage was: byte for byte without it
        try:
            self.f, self.lines = playerkeys.release(self.nxc, self.f, self.game, self.notes(), self.set.get('keys'), self.toggles + self.colours, self.menu)
        except ValueError as e:
            raise Fail(str(e))
        self.r['keys'] = self.lines

    def pak(self):
        self.last_words()
        self.through('pak', None)

    # ---------------------------------------------------------------- the proofs
    def every_choice(self):
        """Every selection of the menu starts in the simulator; the main build, each option and colour set alone, and all options with
        all cheats give the same .nex with every dump, and the single ones are the record's builds"""
        nxc = self.nxc
        from nexclash import nextboot, nxcr
        entries, rules = nxc.sets(self.f) + nxc.big_sets(self.f), nxc.rules_of(self.f) or []
        cheats = [str(i) for i in range(1, len(nxc.trainers(self.f)) + 1)]
        p, started, compared, most = os.path.join(self.work, 'choice.nex'), 0, 0, []
        for s in nxcr.selections(entries, rules):
            of = lambda *kinds: [e['name'].decode('ascii', 'replace') for e in s if e['kind'] in kinds]
            kw = dict(toggles=of(*nxc.TOGGLE_KINDS), colours=(of(nxc.KIND_COLOURS) or [None])[0], language=(of(nxc.KIND_LANGUAGE) or [None])[0])
            if len(s) >= len(most):
                most = kw if len(s) else {}
            pc = None
            for chosen in [None] + ([cheats] if cheats else []):
                b = nxc.apply(self.f, game=self.game, chosen=chosen, **kw)
                wr(p, b)
                pc = pc or nextboot.start_pc(p)             # one start address an option, with cheats too
                try:
                    bad = nextboot.boot(p, pc).get('bad')
                except Exception as e:                          # noqa: BLE001 - whatever stops it, this choice does not start
                    bad = e
                if bad:
                    raise Fail('does not start with %s, cheats %s: %s' % (s and [e['name'] for e in s] or 'nothing chosen', chosen, str(bad)[:150]))
                started += 1
        os.remove(p)
        todo = [(n, kw) for n, kw in self.single()] + ([('all', dict(most, chosen=cheats or None))] if most or cheats else [])
        for name, kw in todo:
            b = nxc.apply(self.f, game=self.game, **kw)
            if name in self.want and md5(b) != self.want[name]:
                raise Fail('"%s" changed while the patch was packed: %s, not %s' % (name, md5(b), self.want[name]))
            for dump, data, _ in self.players[1:]:
                if nxc.apply(self.f, game=data, **kw) != b:
                    raise Fail('%s gives another build with "%s"' % (dump, name))
                compared += 1
        self.r.update(started=started, compared=compared)

    def loader(self):
        """The released loader of the checkout run on the patch: every option, cheat and colour set by its key on the menu"""
        if self.a.no_loader:
            self.r['loader'] = 'not run'
            return
        nxc = self.nxc
        sys.path.insert(0, os.path.join(self.repo, 'tests'))
        os.environ.setdefault('TMPDIR', self.work)
        try:
            import nexclash_harness as H
            binary, symbols = H.assemble()
        except (ImportError, OSError) as e:
            raise Fail('the loader cannot run here (%s): it needs sjasmplus on PATH and Python\'s z80 package; or --no-loader' % e)
        if binary != rd(os.path.join(self.repo, 'sdcard', 'dot', 'NEXCLASH')):
            raise Fail('the loader assembled here is not the checkout\'s released one (sdcard/dot/NEXCLASH)')
        name, game, _ = next((x for x in self.players[1:] if not x[0].lower().endswith('.sna')), self.players[0])

        def go(keys, want):
            m = H.Machine(binary, symbols, {'patch.nxc': self.f, name: game}, keys=tuple(keys) + ('enter',))
            m.set_phases(['zx0_decode'])
            m.guard_iopage()
            failed, words = m.run('"patch.nxc"', limit_seconds=90)
            if failed:
                raise Fail('the loader says "%s" (keys %s)' % (words, keys))
            if bytes(m.written['$/tmp/nexclash.nex']) != want:
                raise Fail('the loader makes another file than nxc.py (keys %s)' % (keys,))
            return m
        shown = next(s for s in reversed(go([], nxc.apply_enter(self.f, game)).screens) if s.strip())
        self.r['menu'] = shown.split('\n')
        rows = [(x.strip()[0], re.sub(r'\s*\[[ A-Z]*\]\s*$', '', x.strip()[1:].strip())) for x in self.r['menu'] if x.strip()]
        rows = [(k, t) for k, t in rows if k.isdigit()]
        cheats = [x[1] for x in nxc.trainers(self.f)]
        inf = nxc.text_fields(self.f, b'INF1')
        label = inf.get('colours_on') or inf.get('colours_label') or 'Enhanced colours'
        todo = [(t, t, 1, dict(toggles=[t])) for t in self.toggles] + [(c, c, 1, dict(chosen=[str(i)])) for i, c in enumerate(cheats, 1)]
        todo += [(c, label[:16], i, dict(colours=c)) for i, c in enumerate(self.colours, 1)]
        for what, line, times, kw in todo:
            hit = [k for k, t in rows if t == line] or [k for k, t in rows if t.startswith(line[:18])]
            if len(hit) != 1:
                raise Fail('the menu has %s line for "%s": %s' % (len(hit) or 'no', what, rows))
            go(hit * times, nxc.apply_enter(self.f, game, **kw))
        self.r['loader'] = '%d runs' % (1 + len(todo))

    # ---------------------------------------------------------------- what is written
    def recipe(self):
        import make_nfo
        out = self.folder_out = os.path.join(self.out, self.release)
        shutil.rmtree(out, ignore_errors=True)
        os.makedirs(out)
        path = lambda ext: os.path.join(out, self.stem + ext)
        wr(path('.nxc'), self.f)
        self.games = os.path.join(self.work, 'games')           # the files under the names the patch has for them
        shutil.rmtree(self.games, ignore_errors=True)
        os.makedirs(self.games)
        for name, data, _ in self.players:
            wr(os.path.join(self.games, name), data)
        was = None
        if self.old:
            with open(self.old_path[:-4] + '.nxcr', encoding='utf-8') as f:
                was = json.load(f)
        doc, why = None, None
        if was:
            try:
                doc = self.same_recipe(was, out)
                self.write(path('.nxcr'), doc)
                doc = self.listed(path('.nxcr'))
                self.release_check(path('.nxc'), self.players[:1])
                self.r['recipe'] = 'the published one on the new build'
            except (Fail, KeyError, AssertionError) as e:       # the pictures moved, or there are options more
                doc, why = None, str(e)[:200] or type(e).__name__
        if doc is None:
            doc = self.new_recipe(path('.nxcr'))
            if was:
                self.take_over(doc, was)
                self.r['recipe'] = 'made new, as the published one does not fit (%s)' % why
            self.write(path('.nxcr'), doc)
        text = make_nfo.nfo(self.f, self.stem)
        wr(path('.nfo'), text.encode('ascii'))
        if max(len(x) for x in text.split('\r\n')) > 78:
            raise Fail('a line of the .nfo is over 78 characters')
        from nexclash import playerkeys
        lack = playerkeys.missing(self.nxc.text_fields(self.f, b'INF1').get('notes', ''), self.lines) + ['.nfo: ' + x for x in playerkeys.missing(text, self.lines)]
        if lack:
            raise Fail('keys the player is not told: %s' % '; '.join(lack))
        mine = [x for x in self.players if x[1] is not self.game]
        self.release_check(path('.nxc'), self.players if self.old else mine[:1] + self.players[:1])
        words = text + json.dumps(doc) + ' '.join(v for t in (b'INF1', b'PRF1') for v in self.nxc.text_fields(self.f, t).values())
        told = told_paths(words, [self.out, self.repo, self.folder, ROOT, os.path.expanduser('~')] + [os.path.dirname(p) for _, _, p in self.dumps])
        if told:
            raise Fail('the texts name a folder of this computer: %s' % ', '.join(told))
        self.r.update(patch_md5=md5(self.f), size=len(self.f))
        for x in (self.games, os.path.join(self.work, 'inputs')):
            shutil.rmtree(x, ignore_errors=True)

    @staticmethod
    def write(path, doc):
        with open(path, 'w', encoding='utf-8', newline='\n') as f:
            f.write(json.dumps(doc, indent=2, ensure_ascii=False) + '\n')

    def script(self, name, *args):
        """One of the checkout's tools -> (exit code, its words)"""
        c = subprocess.run([sys.executable, '-W', 'ignore', os.path.join(self.repo, 'tools', name), *args], capture_output=True, text=True,
                           encoding='utf-8', errors='replace', env=dict(os.environ, PYTHONIOENCODING='utf-8'))
        self.say(name, args, c.returncode, c.stdout[-1500:], c.stderr[-1500:])
        return c.returncode, (c.stdout + c.stderr).strip()

    def release_check(self, patch, players):
        for name, _, _ in players:
            code, said = self.script('nxcr_check_release.py', patch, os.path.join(self.games, name))
            if code:
                raise Fail('nxcr_check_release with %s: %s' % (name, said[-300:]))

    def listed(self, path):
        """The recipe with every file the patch accepts: the checkout's nxcr_update.py adds those it does not list"""
        with open(path, encoding='utf-8') as f:
            doc = json.load(f)
        if len(doc['targets']) < len(self.players):
            code, said = self.script('nxcr_update.py', path[:-5] + '.nxc', self.games)
            if code:
                raise Fail('nxcr_update: %s' % said[-300:])
            with open(path, encoding='utf-8') as f:
                doc = json.load(f)
        return doc

    def new_recipe(self, path):
        """The recipe of a new patch. With the menu in play: of the patch without it, which the checkout's nxcr_update.py then brings along"""
        if not self.menu or self.a.remake:
            return self.own_recipe(path)
        full, self.f = self.f, self.plain
        was = os.path.join(self.work, 'without_menu.nxc')
        try:
            self.through('pak', None)
            wr(was, self.f)
            wr(path[:-5] + '.nxc', self.f)
            self.write(path, self.own_recipe(path))
        finally:
            self.f = full
        wr(path[:-5] + '.nxc', self.f)
        code, said = self.script('nxcr_update.py', path[:-5] + '.nxc', self.games, '--was', was)
        if code:
            raise Fail('nxcr_update with the menu in play: %s' % said[-300:])
        with open(path, encoding='utf-8') as f:
            doc = json.load(f)
        if 'menu-in-play' not in doc.get('features', {}):
            raise Fail('the recipe does not name the menu in play: %s' % said[-300:])
        return doc

    def own_recipe(self, path):
        """The engine's own recipe where it made one with assets, else every view with the pictures the toolkit can find"""
        from nexclash import nxcr, nxcrassets, recolour
        had = glob.glob(glob.escape(os.path.join(self.work, 'build')) + '/*.nxcr')
        doc = {}
        if had:
            with open(had[0], encoding='utf-8') as f:
                doc = json.load(f)
        if doc.get('packs') or doc.get('pending_assets'):
            raise Fail('the engine makes a picture pack: its recipe is made by the game\'s own notes (games/%s)' % os.path.basename(self.rec['doc']))
        if doc.get('assets') and not self.r.get('made_from') and not self.pad:
            self.write(path, doc)
            doc = self.listed(path)
        else:
            order = self.players[1:] + self.players[:1]         # a player's file first: it names the patch in the catalogue
            whats = {k: v or k for k, v in self.whats().items()}
            doc, self.r['assets'] = nxcrassets.recipe(self.stem, self.f, [[os.path.join(self.games, n)] for n, _, _ in order],
                                                      recolour.engines().get(self.slug), os.path.join(self.repo, 'tools'), descriptions=whats)
            doc = json.loads(json.dumps(doc, default=lambda v: v.item()))       # an engine's table may hold numpy numbers
        doc['nexclash_export_sha256'] = nxcr.seal({k: v for k, v in doc.items() if k != 'nexclash_export_sha256'})
        return doc

    def take_over(self, doc, was):
        """In a recipe made new: who and what the published one is, and the loading pictures it reads from a player's own tape"""
        from nexclash import nxcr
        new = {x['files'][0]['sha256']: k for k, x in doc['targets'].items()}
        for k, a in was['assets'].items():
            if k in doc['assets'] or a['params'].get('source') != 'first-original':
                continue
            v = was['views'][a['view']]
            to = {i: new[was['targets'][i]['files'][0]['sha256']] for i in v['targets']}
            view = copy.deepcopy(doc['views']['base'])
            view.update(targets=list(to.values()), coverage=v['coverage'])
            doc['views'][a['view']] = view
            a['params']['sha256'] = {to[i]: x for i, x in a['params']['sha256'].items()}
            doc['assets'][k] = a
        doc['catalogue']['unassessed_categories'] = was['catalogue']['unassessed_categories']
        doc.update(recipe_id=was['recipe_id'], revision=was['revision'] + 1, credits=was['credits'])
        doc.pop('nexclash_export_sha256', None)
        doc['nexclash_export_sha256'] = nxcr.seal(doc)
        self.r['assets_lost'] = sorted(set(was['assets']) - set(doc['assets']))

    def same_recipe(self, was, out):
        """The published recipe with the new build's hashes: the same files, views, assets and features; files it does not list yet are
        put in by nxcr_update.py"""
        code, said = self.script('nxcr_catalogue.py', out, self.games)
        path = os.path.join(out, self.stem + '.nxcr')
        if not os.path.isfile(path):
            raise Fail('nxcr_catalogue: %s' % said[-300:])
        with open(path, encoding='utf-8') as f:
            now = json.load(f)
        os.remove(path)
        doc = copy.deepcopy(was)
        files = lambda x: {v['files'][0]['sha256']: k for k, v in x['targets'].items()}
        there, here = files(was), files(now)
        more = {here[h] for h in set(here) - set(there)}
        now['targets'] = {k: v for k, v in now['targets'].items() if k not in more}
        for k, v in list(now['views'].items()):
            v['targets'] = [x for x in v['targets'] if x not in more]
            if not v['targets']:
                del now['views'][k]
        to = {k: here[h] for h, k in there.items()}
        ren = lambda k: re.sub(r'target-\d+$', lambda m: to[m.group(0)], k)
        order = lambda ks: sorted((to[k] for k in ks), key=lambda x: int(x.split('-')[1]))
        targets = {to[k]: v for k, v in doc['targets'].items()}
        doc['targets'] = {k: targets[k] for k in now['targets']}
        doc['views'] = {ren(k): dict(v, targets=order(v['targets'])) for k, v in doc['views'].items()}
        doc['assets'] = {ren(k): dict(a, view=ren(a['view'])) for k, a in doc['assets'].items()}
        for a in doc['assets'].values():
            if isinstance(a['params'].get('sha256'), dict):
                a['params']['sha256'] = {to[k]: v for k, v in a['params']['sha256'].items()}
        for v in doc.get('features', {}).values():
            v['views'] = [ren(k) for k in v['views']]
        same = lambda v: {x: v[x] for x in ('base', 'sets', 'targets', 'mask')}
        for k, v in now['views'].items():
            if k not in doc['views'] or same(doc['views'][k]) != same(v) or v['base'] == 'plain' and v['banks_sha256'] != doc['views'][k]['banks_sha256']:
                raise Fail('the view "%s" is another one' % k)
        key = lambda v: (v['base'], json.dumps(v['sets'], sort_keys=True))
        by = {key(v): v['banks_sha256'] for v in now['views'].values()}
        for v in doc['views'].values():
            if v['base'] != 'plain':
                v['banks_sha256'] = by[key(v)]
        cat, new = doc['catalogue'], now['catalogue']
        if cat['sets'] != new['sets'] or cat['trainers'] != new['trainers']:
            raise Fail('the options or cheats are others')
        for k in ('patch_sha256', 'patch_version', 'sets', 'trainers', 'option_rules', 'patch_proof_sha256'):
            cat[k] = new[k]
        if 'patch_info' in cat:
            cat['patch_info'] = dict(self.nxc.inf1_head(self.f, 1 << 16))
        if 'patch_proof' in cat:
            cat['patch_proof'] = dict(self.nxc.text_fields(self.plain, b'PRF1'))
        doc['revision'] = was['revision'] + 1
        self.builds(doc)
        return doc

    def builds(self, doc):
        """The NexClash builds a published recipe names behind its views, as the record has them"""
        cat, nxc = doc['catalogue'], self.nxc
        for k, b in cat.get('nexclash_builds', {}).items():
            sets = doc['views'][k]['sets']
            kw = dict(toggles=[e['name'] for e in sets if e['kind'].startswith('toggle')], colours=next((e['name'] for e in sets if e['kind'] == 'colours'), None))
            nex = nxc.apply(self.plain, game=self.game, **kw)
            nex = nex[:512] + nex[512 + len(nxc.nex_screen(nex)):]
            if self.pad and not sets:
                nex = unpadded(nex, self.pad['banks'], self.pad['record'])
            if 'nex_sha256' in b and nex:
                b['nex_sha256'] = sha(nex)
        ref = cat.get('authoring_references') or {}
        if 'nexclash_revision' in ref:
            ref['nexclash_revision'] = subprocess.run(['git', '-C', ROOT, 'rev-parse', 'HEAD'], capture_output=True, text=True).stdout.strip()
        part = doc.get('engine', {}).get('components', {}).get('nexclash-renderer')
        if part and 'evidence' in part and self.pad:
            part['evidence'] = ('The bare NEX for the listed catalogue.nexclash_builds views, as it was before tools/play_menu.py added the cheat menu in play, '
                                'matches the complete output in the corresponding NexClash build record; the base view also lists bank %s, empty, so that '
                                'the option has the same layout.' % ', '.join(map(str, self.pad['banks'])))

    def compared(self):
        """--remake: the patch, recipe and notes against the given ones: what each differs in"""
        out = [] if self.f == self.model else ['patch: ' + x for x in differences(self.nxc, self.f, self.model, self.game) or [
            'the same words and blocks in another order or packing']]
        for ext in ('.nxcr', '.nfo'):
            there = os.path.splitext(self.a.remake)[0] + ext
            if os.path.isfile(there):
                a, b = (rd(p).replace(b'\r', b'') for p in (os.path.join(self.folder_out, self.stem + ext), there))
                if a != b:
                    out += ['%s: %s' % (ext[1:], x) for x in (told_apart(json.loads(a), json.loads(b)) if ext == '.nxcr' else ['other words'])]
        return out or 'byte for byte, recipe and notes too'

    # ---------------------------------------------------------------- the run
    def run(self):
        t, step = time.time(), ''
        try:
            for step in STEPS:
                s = time.time()
                self.say('==', step)
                getattr(self, step)()
                self.r['steps'][step] = round(time.time() - s, 1)
            self.r['ok'] = True
            if self.a.remake:
                self.r['remade'] = self.compared()
        except Exception as e:                                  # noqa: BLE001 - said in one line, the whole of it in log.txt
            self.r.update(ok=False, fail='%s: %s' % (step, str(e) or type(e).__name__))
            self.say(traceback.format_exc())
        self.r['seconds'] = round(time.time() - t)
        with open(os.path.join(self.work, 'result.json'), 'w') as f:
            json.dump(self.r, f, indent=1)
        self.tell()
        return 0 if self.r['ok'] else 1

    def tell(self):
        r = self.r
        if not r['ok']:
            return print('FAIL %s: %s\n  all of it: %s' % (self.slug, r['fail'], os.path.join(self.work, 'log.txt')))
        print('OK   %s: patch %s, %d bytes, mark %s, %d s' % (r['release'], r['patch_md5'], r['size'], r['mark'], r['seconds']))
        print('  builds   %s' % ', '.join('%s = %s' % (k, r['outputs'][k] or 'not in the record') for k in r['md5']))
        if r['padded']:
            print('  padded   the main build lists bank %s, empty: an option of a patch may not add it' % ', '.join(map(str, r['padded']['banks'])))
        print('  files    %d accepted, %d refused; %d bytes carried for snapshots that differ (at most %d)' % (
            len(r['accepted']), len(r['refused']), r['carried_for_dumps'], self.nxc.RESIDUAL_MAX))
        print('  cheats   %s%s' % (', '.join(r['cheats']) or 'none', ''.join('\n           left out: ' + x for x in r['cheats_left'])))
        menu = r.get('play_menu')
        if menu:
            print('  menu     G+H in play: %s%s' % (menu['report'], ''.join('\n           ' + x for x in menu.get('evidence', []) + menu.get('left_out', []))))
        for k, what in (('no_play_menu', 'no menu'), ('no_cheats', 'no cheat')):
            if r.get(k):
                print('  %-8s %s' % (what, r[k]))
        print('  keys     %s' % ('; '.join('%s: %s' % x for x in r.get('keys', {}).items()) or 'none needed'))
        print('  proven   %d choices started, %d builds compared with other dumps, loader: %s' % (r['started'], r['compared'], r['loader']))
        if r['without_help']:
            print('  no help  %s: settings, "help": {...}' % ', '.join(r['without_help']))
        if 'remade' in r:
            print('  remade   %s' % (r['remade'] if isinstance(r['remade'], str) else 'not the same bytes:\n           ' + '\n           '.join(r['remade'])))
        at = os.path.join(self.folder_out, self.stem)
        print('  written  %s .nxc .nxcr .nfo' % at)
        if self.old:
            print('In the checkout: put the three files over those of patches/%s, and the patch\'s MD5 in the fourth column of its row in '
                  'patches/manifest.tsv.' % os.path.basename(os.path.dirname(self.old_path)))
        else:
            print('In the checkout: python tools/catalogue_add.py add "%s.nxc" "%s.nxcr" "%s" --name "%s"' % (at, at, self.release, self.stem))
        print('Then there: python tests/run.py -j 4 test_catalogue test_nxcr test_show_pack test_show_rule test_nexclash_published')


# ------------------------------------------------------------------------------------------ the self-check
def selfcheck():
    """Made-up builds and patches: no game, no checkout"""
    from nexclash import nxcdumps
    nxc, bad = nxcdumps.packager(), []
    say = lambda ok, what: ok or bad.append(what)
    say(parts_of('Curse of X, The (1987)(Woods, A)[a]') == ('The Curse of X', '1987', 'A Woods'), 'parts_of: a title and a person')
    try:
        parts_of('Some game')
        bad.append('a release name without a year is taken')
    except Fail as e:
        say('--release' in str(e), 'no word of what to give')
    banks, game, nex, patch = nxcdumps.made_up(nxc)
    # an option that adds a bank below 8
    table = {**nxc.nex_banks(nex), 4: bytes(range(256)) * 64}
    more = bytearray(nxc.plain_nex(nxc.start_header(game), dict(banks)))
    head = bytearray(nex[:512])
    head[9], head[18 + 4] = len(table), 1
    order = [b for b in (5, 2, 0, 1, 3, 4, 6, 7) if b in table] + sorted(b for b in table if b > 7)
    option = bytes(head) + b''.join(table[b] for b in order)
    full, added = padded(nxc, nex, option)
    say(added == [4] and not any(nxc.nex_banks(full)[4]) and nxc.nex_banks(full)[2] == nxc.nex_banks(nex)[2], 'padded: %s' % added)
    say(unpadded(full, added, md5(nex)) == nex, 'the padded build does not give the main build back')
    say(unpadded(full, added, '0' * 32) is None, 'unpadded takes another build')
    try:
        other = bytearray(option)
        other[14] ^= 1                                          # not-address: the header's start address
        padded(nxc, nex, bytes(other))
        bad.append('padded takes an option that starts elsewhere')
    except (Fail, ValueError):
        pass
    say(more[:4] == nex[:4], 'the made-up game')
    # the same release again under its own nonce and key
    nonce, key = keys_of(nxc, patch, [b'another game', game])
    with tempfile.TemporaryDirectory() as d:
        paths = [os.path.join(d, x) for x in ('game.z80', 'build.nex')]
        wr(paths[0], game)
        wr(paths[1], nex)
        words = dict(file='Made up (1985)(Nobody).z80', title='Made up'), dict(title='Made up', credit=nxc.CREDIT, version='1.0')
        real = nxc.os
        try:
            nxc.os = Random(nonce, key)
            again, *_ = nxc.make(*paths, *words)
            nxc.os = Random(nonce, key)
            third, *_ = nxc.make(*paths, words[0], dict(words[1], version='1.1'))
            nxc.os = Random(nonce, key)
            turned, *_ = nxc.make(*paths, words[0], dict(reversed(list(words[1].items()))))
        finally:
            nxc.os = real
    say(again == patch, 'remade under its own key, the patch has other bytes')
    told = differences(nxc, third, patch, game)
    say(len(told) == 1 and 'version' in told[0], 'differences: %s' % told)
    told = differences(nxc, turned, patch, game)
    say(turned != patch and told == ['INF1: the same fields in another order'], 'the order of the fields: %s' % told)
    say(differences(nxc, patch, patch, game) == [], 'differences of a patch and itself')
    say(told_apart({'a': [1, {'b': 2}], 'c': 1}, {'a': [1, {'b': 3}]}) == ['/a/1/b: now 2, there 3', '/c: only now'], 'told_apart')
    # words
    say(help_line('No figure outlines', 'x', {}) and help_line('Odd', 'The thing: a (b) c; more', {}) == 'The thing: a c.' and not help_line('Odd', '', {}), 'help_line')
    say(told_paths('from C:\\Games\\a.z80 and /home/me/x', []) and not told_paths('1985: a/b, and Tools: x', []), 'told_paths')
    with tempfile.TemporaryDirectory() as d:
        for n, data in (('B [a].z80', b'1'), ('B.tap', b'2'), ('B copy.tap', b'2'), ('B.txt', b'3')):
            wr(os.path.join(d, n), data)
        say([n for n, _, _ in dumps_of([d])] == ['B copy.tap', 'B [a].z80'], 'dumps_of: %s' % [n for n, _, _ in dumps_of([d])])
        try:
            there(argparse.Namespace(remake=os.path.join(d, 'none.tap')))
            bad.append('a patch that is not there is taken')
        except Fail as e:
            say('B copy.tap' in str(e), 'a wrong path: the files of that folder are not named')
        p = os.path.join(d, 's.json')
        with open(p, 'w') as f:
            f.write('{"helps": {}}')
        try:
            settings_of({}, p)
            bad.append('a wrong key in the settings is taken')
        except Fail as e:
            say('helps' in str(e), 'which key is wrong is not said')
    from nexclash import menuhook, playerkeys
    bad += ['menuhook: ' + x for x in menuhook.selfcheck()] + ['playerkeys: ' + x for x in playerkeys.selfcheck()]
    say([n for n, _, _ in ascii_names([('A\u00e9.z80', b'', ''), ('a_.z80', b'', '')])] == ['A_.z80', 'a_ (2).z80'], 'ascii_names')
    for x in bad:
        print('FAIL', x)
    print('nxc_release selfcheck: %s' % ('FAIL (%d)' % len(bad) if bad else 'PASS'))
    return 1 if bad else 0


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ['--as-key']:                                # own call for --remake: nexclash.py with that patch's nonce and key
        from nexclash import nxc
        nxc.os = Random(*(bytes.fromhex(x) for x in argv[1:3]))
        sys.argv = [os.path.join(ROOT, 'nexclash.py')] + argv[4:]
        sys.path[0] = ROOT
        return runpy.run_path(sys.argv[0], run_name='__main__') and 0
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('slug', nargs='?')
    ap.add_argument('--repo', metavar='DIR')
    ap.add_argument('--out', metavar='DIR')
    ap.add_argument('--dumps', nargs='+', default=[], metavar='PATH')
    for x in ('release', 'pok', 'version', 'changes', 'settings', 'inputs', 'remake', 'patch-by'):
        ap.add_argument('--' + x)
    ap.add_argument('--poke-frames', type=int, default=15000, help='frames of the recording a cheat is looked for in')
    ap.add_argument('--no-loader', action='store_true')
    ap.add_argument('--selfcheck', action='store_true')
    a = ap.parse_args(argv)
    if a.selfcheck:
        return selfcheck()
    if not (a.slug and a.repo and a.out and a.dumps):
        ap.error('SLUG, --repo, --out and --dumps are needed')
    try:
        return Release(a).run()
    except Fail as e:
        print('FAIL %s: %s' % (a.slug, e))
        return 1


if __name__ == '__main__':
    sys.exit(main())
