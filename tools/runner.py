#!/usr/bin/env python3
"""Stage runner for ONE game, driven by any assistant or person. No AI is called; no engine or record is edited.

    python tools/runner.py [-d FOLDER] init <slug> [--path contributor|maintainer] [--snapshot F --rzx F] [--grade alpha|beta] [--start A0|A1|B1]
    python tools/runner.py [-d FOLDER] next      the current stage's page (with <slug> filled in), its EXIT test, stop rule
    python tools/runner.py [-d FOLDER] check     RUNS the exit test itself: one line PASS / FAIL / RUNNING / PARKED
    python tools/runner.py [-d FOLDER] watch     for the user, in a second terminal: progress of the running step (free)
    python tools/runner.py [-d FOLDER] unpark --reason TEXT --user-words "THE USER'S REPLY"
    python tools/runner.py [-d FOLDER] stop --reason TEXT --done T --unproven T [--corrections T] --next-step T
                                                 (giveback --pr N --proof TEXT: a counted check back, docs/BULK.md "Attempts")
                                                 an early stop: no attempt, journaled, hand-over section in RESUME.md
    python tools/runner.py [-d FOLDER] session --assistant NAME --model NAME [--tokens N]
                                                 once per session: every journal line carries assistant and model
    python tools/runner.py [-d FOLDER] report [PATHS] [--models | --into FILE]
                                                 stage by model from journals or contribution zips (feeds docs/stage_models.json)
    python tools/runner.py [-d FOLDER] status    one line per RUN.json found under FOLDER
    python tools/runner.py [-d FOLDER] move      go on with this copy of the toolkit when the run was begun with another one (refused otherwise)
    python tools/runner.py [-d FOLDER] mode bulk --answers FILE | mode single
                                                 bulk: the owner's standing answers stand in for A1's and B2's stops (docs/BULK.md)
    python tools/runner.py [-d FOLDER] batch-report [PATHS] [-o OUTDIR]
                                                 one report and one before / after gallery for many runner folders (bulk runs)
    python tools/runner.py ownfiles --slug NAME [--base REF]   exit 1 and the list when the branch changes files that are not the game's
    python tools/runner.py --selfcheck           planted tests, no game data

Stages: A0 suitability and survey, A1 design (the user's answer, cards, branch), B1 hooks, B2 verifier, B3 prove and hand in.
`init` starts at A0; a maintainer who already has the analysis starts at B1 (`init --start B1`).
FOLDER (default: the current folder) holds RUN.json, journal.jsonl and RESUME.md (never put RESUME.md in the checkout). It must
not be a tracked part of this repo: a folder inside it is refused unless git ignores it. Exit codes of check: 0 pass, 1 fail,
2 a human decision is needed, 3 parked, 4 parked with a question for the owner (bulk mode: FOLDER/QUESTIONS.md), 5 waiting
for the owner's look before B3 (bulk mode: not a park, not a fail, no attempt; move on to another game), 124 a long
step is still running or was killed (run check again; no attempt is counted).
Stop rules: two failed attempts at one stage, or two fails with the same failing line, park the game; a stage is never
re-entered after PASS. Only a failed COMMAND counts as an attempt: a missing file or a killed step does not. A step's command
never trusts a log an assistant wrote: check starts it itself (run_logged.py). `check --timeout S` waits S seconds (default 90).
Every init / next / check / unpark / stop / session appends one scrubbed JSON line to journal.jsonl beside RUN.json (see scrub()),
with the session's assistant and model (null before a statement) and tokens (null unless the user gave a number).
"""
import argparse
import calendar
import contextlib
import fnmatch
import functools
import glob
import hashlib
import importlib
import io
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import time
import zipfile
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
PY = 'python'                                   # shown in printed commands; sys.executable is what runs
MAX_ATTEMPTS = 2
CHECK_MIN_START = 30                              # seconds: a shorter `check` starts nothing (it was taken for a quick look)
SLUG = re.compile(r'^[a-z0-9][a-z0-9_]*$')
PAGES = 'docs/stages'

# --- own files of a game (B1 scan): the one table. {s} = slug. Anything else changed on the branch fails B1. ---
OWN_FILES = ('nexclash/{s}.py', 'asm/{s}_hooks.asm', 'docs/profiles/{s}.json', 'docs/profiles/{s}_clean_scenery.json',
             'docs/profiles/{s}_colours.json', 'docs/profiles/{s}_pictures.json', 'docs/sites/{s}.json',
             'docs/sites/{s}.json.planned', 'games/{s}.md', 'docs/records/{s}.json', 'docs/kb/*/{s}.json',
             'tools/probes/*', 'nexclash/{s}_*.py', 'tools/{s}_checks.py')
# the two shared files that may only GROW at the end: path -> (max added lines, a pattern every addition set must hit)
REGISTRY = {'nexclash/engines.py': (3, r"['\"]{s}['\"]"), 'nexclash/detectors.py': (40, r'def is_{s}\(')}
CREDITS_MD = 'CREDITS.md'                        # the one place that names sources and authors: a game's branch may add its lines, nothing else
ADDED_READ = tuple(REGISTRY) + (CREDITS_MD,)     # foreign_files() wants their added lines
TARGETS_CSV = 'docs/targets.csv'                 # the target list: a game's branch may add or change its own one row
# shared lessons (docs/kb/lessons): a game adds new files there, as learncheck asks (docs/LEARNING.md 3), and may add evidence of
# its own to one; the one definition is learncheck.lesson_file / lesson_edit_problem. tools/ownfiles.py holds a pull request to this.
import learncheck  # noqa: E402
import stoplog  # noqa: E402


def own_file(path, slug):
    return any(fnmatch.fnmatchcase(path, p.format(s=slug)) for p in OWN_FILES)


def generated_view(path, texts):
    """None: path is no view the toolkit writes from the records (its own list: nexclash/records.py VIEW_FILES). Else True when the
    branch changed only its generated part (texts not read: taken so; the views step holds it to the records), False when more."""
    sys.path.insert(0, ROOT)
    from nexclash import records
    if path not in records.VIEW_FILES:
        return None
    old, new = (texts or {}).get(path, (None, None))
    return old is None or new is not None and records.view_rest(path, old) == records.view_rest(path, new)


ENGINE_OF = 'Engine of'                          # notes: `- Engine of: last_ninja_2: <evidence that the drawer is the same>`
OWNER_FILES = ('nexclash/%s.py', 'asm/%s_hooks.asm', 'docs/profiles/%s.json', 'docs/sites/%s.json', 'docs/records/%s.json')


def engine_owner(slug, notes, root=None):
    """A game that runs on another game's engine and hooks (the same program with other levels: Last Ninja Remix on Last Ninja 2's) says so in its
    notes -> (the engine's game or '', what is wrong with the line or None)"""
    root, line = root or ROOT, _note_line(notes or '', ENGINE_OF)
    if not line:
        return '', None
    owner, _, why = line.partition(':')
    owner, say = owner.strip(), lambda t: 'the notes\' `- %s: %s`: %s' % (ENGINE_OF, line[:80], t)
    if not SLUG.match(owner) or owner == slug or len(re.findall(r'[A-Za-z]{2,}', why)) < 4:
        return owner, say('write `- %s: <the other game>: <evidence that the drawer is the same, with its addresses>`' % ENGINE_OF)
    gone = [p % owner for p in OWNER_FILES if not os.path.isfile(os.path.join(root, *(p % owner).split('/')))]
    if gone:
        return owner, say('no %s in this checkout: the engine\'s own game comes first' % gone[0])
    mine = os.path.join(root, 'nexclash', slug + '.py')
    text = open(mine, encoding='utf-8', errors='replace').read() if os.path.isfile(mine) else None
    if text is not None and not re.search(r'(?m)^\s*(?:from|import)\b.*\b%s\b' % re.escape(owner), text):
        return owner, say('nexclash/%s.py does not import it' % slug)
    rec = os.path.join(root, 'docs', 'records', slug + '.json')
    if os.path.isfile(rec):
        with open(rec, encoding='utf-8') as f:
            if OWNER_FILES[1] % owner not in json.load(f).get('data', []):
                return owner, say('the record\'s "data" lacks %s, so a change there would not rebuild this game' % (OWNER_FILES[1] % owner))
    return owner, None


def engine_unproven(owner, paths):
    """The engine's files that changed since its own game was verified (a branch that changes a shared engine proves both games) -> [path]"""
    sys.path[:0] = [ROOT] if ROOT not in sys.path else []
    from nexclash import records
    with open(os.path.join(ROOT, 'docs', 'records', owner + '.json'), encoding='utf-8') as f:
        was = (json.load(f).get('verified') or {}).get('deps') or {}
    mine = [p for p in paths if own_file(p, owner) and p in was]
    return records.changed({p: was[p] for p in mine}, records.hashes(mine))


def credit_problem(add, dele, lines):
    """Why a game may not change CREDITS.md so ('' = it may): only whole entries of its own are added, no line of another changed or removed."""
    if dele:
        return '%d line(s) removed or changed; a game only adds its own' % dele
    if not lines or len(lines) != add:
        return 'its added lines were not read'
    if not lines[0].startswith('- ') or any(not x.startswith(('- ', '  ')) or not x.strip() for x in lines) or add > 6:
        return 'a game adds up to six lines "- <link> (<author>) - <game>: <what it helped with>", nothing else'
    return ''


def foreign_files(slug, rows, added, texts=None, views=False, owner=''):
    """rows: [(path, added, deleted)] of the branch diff; added: {path: [added lines]} (for ADDED_READ);
    texts: {path: (old text, new text)} of the shared lesson files in rows (old '' = new file, None = not known).
    -> list of problems; empty when only the game's own files, the appended registry lines and shared lessons (new ones, or its
    own evidence) changed. views: the branch's own run regenerated the views (B1, `ownfiles`), as B2 step 6 tells it to; a
    bundle from outside brings none. owner: the game whose engine this one runs on (engine_owner): its files are no strangers."""
    out = []
    for path, add, dele in rows:
        if own_file(path, slug) or owner and own_file(path, owner):
            continue
        view = generated_view(path, texts) if views else None
        if view:
            continue
        if view is False:
            out.append('%s: changed outside the part the records generate' % path)
            continue
        if learncheck.lesson_file(path):
            old, new = (texts or {}).get(path, (None, None))
            why = 'deleted' if new is None and not add and dele else 'its text was not read' if new is None else \
                learncheck.lesson_edit_problem(path, old, new, slug)
            if why:
                out.append('%s: a shared lesson file a game may only add its lessons to: %s' % (path, why))
            continue
        if path == TARGETS_CSV:              # A0 adds or updates this game's one row of the target list (A182)
            if add > 1 or dele > 1:
                out.append('%s: %d row(s) added, %d removed; a game changes only its own one row' % (path, add, dele))
            continue
        if path == CREDITS_MD:
            why = credit_problem(add, dele, added.get(path, []))
            if why:
                out.append('%s: %s' % (path, why))
            continue
        if path in REGISTRY:
            limit, need = REGISTRY[path]
            if dele:
                out.append('%s: %d line(s) removed or changed; only appended lines are allowed' % (path, dele))
            elif add > limit or not re.search(need.format(s=re.escape(slug)), '\n'.join(added.get(path, []))):
                out.append('%s: more than the one appended entry for %s' % (path, slug))
        else:
            out.append('%s: %s' % (path, learncheck.shared_page(path) or 'not a file of this game'))
    return out


def _git(*args):
    return subprocess.run(['git', '-C', ROOT] + list(args), capture_output=True, text=True, encoding='utf-8', errors='replace')


def bundle_foreign(slug, files, root):
    """A full contribution bundle: files {path: bytes} against the checkout's own copies -> the foreign_files list.
    A file the checkout already holds counts only the lines that differ (the two registry files may only grow)."""
    import difflib
    rows, added, texts = [], {}, {}
    for path, data in sorted(files.items()):
        new = data.decode('utf-8', 'replace').splitlines()
        p = os.path.join(root, *path.split('/'))
        old = open(p, encoding='utf-8', errors='replace').read().splitlines() if os.path.isfile(p) else []
        if new == old:
            continue
        diff = list(difflib.ndiff(old, new))
        add = [l[2:] for l in diff if l.startswith('+ ')]
        rows.append((path, len(add), sum(l.startswith('- ') for l in diff)))
        added[path] = add
        if learncheck.lesson_file(path):
            texts[path] = ('\n'.join(old) + '\n' if old else '', '\n'.join(new) + '\n')
    return foreign_files(slug, rows, added, texts)


def base_refs():
    """Where a branch may have started: origin/main, main, then the release tag of this checkout's VERSION (a clone of a release
    tag, made for a batch without network, has no origin/main; seen in bulk runs)."""
    refs = ['origin/main', 'main']
    try:
        refs.append('v' + open(os.path.join(ROOT, 'VERSION'), encoding='utf-8').read().strip())
    except OSError:
        pass
    return refs


def branch_diff(base=None):
    """-> (base, rows, added) of this branch against its merge base with origin/main (or with BASE); (None, ...) if none."""
    want, base = base, None
    for ref in (want,) if want else base_refs():
        r = _git('merge-base', 'HEAD', ref)
        if r.returncode == 0 and r.stdout.strip():
            base = r.stdout.strip()
            break
    if base is None:
        return None, [], {}
    rows = []
    for line in _git('diff', '--numstat', '--no-renames', base).stdout.splitlines():
        a, d, p = line.split('\t', 2)
        rows.append((p, int(a) if a.isdigit() else 0, int(d) if d.isdigit() else 0))
    for p in _git('ls-files', '--others', '--exclude-standard').stdout.splitlines():
        rows.append((p, 1, 0))
    added = {}
    for p in ADDED_READ:
        added[p] = [l[1:] for l in _git('diff', '-U0', '--no-renames', base, '--', p).stdout.splitlines()
                    if l.startswith('+') and not l.startswith('+++')]
    return base, rows, added


def lesson_texts(rows, base=None, root=None):
    """{path: (old, new)} of the shared lesson files in rows: old from the merge base ('' when new there; None without a
    base: a release zip), new from the working tree (None when deleted). The generated views too (generated_view)."""
    out, root = {}, root or ROOT
    for path, _, _ in rows:
        if not learncheck.lesson_file(path) and generated_view(path, None) is None:
            continue
        p = os.path.join(root, *path.split('/'))
        new = open(p, encoding='utf-8', errors='replace').read() if os.path.isfile(p) else None
        old = None
        if base:
            r = _git('show', '%s:%s' % (base, path))
            old = r.stdout if r.returncode == 0 else ''
        out[path] = (old, new)
    return out


# --- the scrub: nothing that looks like game data or a private path reaches the journal ---
_SCRUBS = ((re.compile(r'[A-Za-z]:[\\/][^\s\'",;)]*'), '<path>'),
           (re.compile(r'\\\\[\w.$-]+\\[^\s\'",;)]*'), '<path>'),
           (re.compile(r'%USERPROFILE%[^\s\'",;)]*|~[\\/][^\s\'",;)]*', re.I), '<path>'),
           (re.compile(r'(?<![\w.:/])/[\w.-]+(?:/[\w.\- ]*[\w.-])+'), '<path>'),
           (re.compile(r'\b(?:[0-9A-Fa-f]{2}[ ,:-]+){11,}[0-9A-Fa-f]{2}\b'), '<hex>'),
           (re.compile(r'(?:\b0x[0-9A-Fa-f]{2}\s*,\s*){11,}0x[0-9A-Fa-f]{2}\b'), '<hex>'),
           (re.compile(r'\b(?![0-9A-Fa-f]{32}\b)[0-9A-Fa-f]{24,}\b'), '<hex>'),       # a 32-digit MD5 is kept (it is how results are quoted)
           (re.compile(r'[A-Za-z0-9+/]{40,}={0,2}'), '<blob>'))


def _roots(extra=()):
    """Folders to name away first (the checkout, its parent, the home folder, the working folder, the run folder): the
    handback scrub, which also handles names with spaces. () when that module cannot be imported."""
    try:
        sys.path.insert(0, ROOT)
        from nexclash import handback
        return handback, handback.private_roots(ROOT, extra)
    except ImportError:
        return None, ()


_USERS = []


def user_names():
    """This computer's user names (login name, home folder name, git user.name; 3+ characters), worked out once."""
    if not _USERS:
        import getpass
        names = {os.environ.get('USERNAME', ''), os.environ.get('USER', ''), os.path.basename(os.path.expanduser('~'))}
        try:
            names.add(getpass.getuser())
        except Exception:                                # no login name (some containers)
            pass
        try:
            names.add(subprocess.run(['git', 'config', 'user.name'], capture_output=True, text=True, timeout=10).stdout.strip())
        except (OSError, subprocess.SubprocessError):
            pass
        _USERS.extend(sorted((n.strip() for n in names if len(n.strip()) >= 3), key=len, reverse=True) or [''])
    return [n for n in _USERS if n]


def scrub_users(text, names=None):
    """-> (text, changes): each user name (whole words, any case) -> <user>. names: default user_names()."""
    n = 0
    for name in (user_names() if names is None else names):
        text, k = re.subn(r'(?<!\w)%s(?!\w)' % re.escape(name), '<user>', text, flags=re.I)
        n += k
    return text, n


# Journal fields that are fixed words or validated names (SESSION_NAME): a user name that equals one of their words (a git
# user.name "Claude", a CI login "runner") must not rewrite them, so user names are scrubbed in the free text only (line, tail).
JOURNAL_FIXED = ('time', 'game', 'stage', 'command', 'result', 'assistant', 'model', 'session')


def scrub(value, extra=(), users=True):
    """Strings (recursively through lists and dicts): known folders and home paths (spaces in names too, nexclash.handback),
    this computer's user names -> <user> (unless users is False; in a dict, not under a JOURNAL_FIXED key), then
    absolute or user-profile paths -> <path>, long hex runs (24+ digits except a 32-digit MD5, 12+ spaced or 0x bytes) -> <hex>,
    base64-like blobs (40+ characters) -> <blob>. extra: more folders to name away. A journal line is such a dict: the runner
    writes it through here and nexclash.reference_pack scrubs it again through here for the zip."""
    if isinstance(value, str):
        hb, roots = _roots(extra)
        if hb:
            value = hb.scrub_text(value, roots)[0]
        if users:
            value = scrub_users(value)[0]
        for rx, to in _SCRUBS:
            value = rx.sub(to, value)
        return value
    if isinstance(value, list):
        return [scrub(v, extra, users) for v in value]
    if isinstance(value, dict):
        return {k: scrub(v, extra, users and k not in JOURNAL_FIXED) for k, v in value.items()}
    return value


# --- stages ---
class Need(Exception):
    """A human decision or input is missing (exit 2)."""


class Park(Exception):
    """Bulk mode: a question the standing answers do not cover (exit 4; the run parks, FOLDER/QUESTIONS.md holds it)."""


class Fault(str):
    """A file or text test's failing line that counts as an attempt: a build fault the run fixes itself (the bulk look's
    checklist), never a question for the owner."""


WAITING = 5                                      # exit status: bulk B3 waits for the owner's look (no park, no fail, no attempt)
NOT_COUNTED = 6                                  # exit status: `check` refused to count an attempt (not the game's fault: a missing
#                                                  emulator, no passing precheck, a look that reached no figures, an exception)
NOT_STARTED = 7                                  # exit status: the stage before passed and `next` has not started this one: `check`
#                                                  ran nothing and counted nothing (it returned 0, which read as a pass)


class NotCounted(str):
    """A step's line that stops `check` with no attempt spent (exit NOT_COUNTED): the cause is not the game's build."""


class Step:
    """show: the line `next` prints. argv: a command (counted as an attempt when it fails); fn: a file or text test (not counted).
    need: lines the log must hold; refuse: lines that make a zero exit a fail; env: extra environment; once: an expensive step
    that is not repeated in a later attempt of the same stage (`check --rerun` forces it); echo: print the last N log lines on PASS;
    codes: exit statuses that may pass (need and refuse still apply; a step after it judges what the other codes mean);
    reuse: fn(ctx) -> a key of everything the command's result depends on, or None: a later check whose key is the same as
    that of the step's last pass takes that pass (its log, its run folder) instead of running it again (`check --rerun` runs it);
    free: a command whose fail is a list of things to do, shown whole and never counted (the alpha check)."""
    def __init__(self, show, argv=None, fn=None, need=(), refuse=(), env=None, once=False, echo=0, codes=(0,), reuse=None, free=False):
        self.show, self.argv, self.fn, self.need = show, argv, fn, tuple(need)
        self.refuse, self.env, self.once, self.echo, self.codes = tuple(refuse), env, once, echo, tuple(codes)
        self.reuse, self.free = reuse, free


# What each stage asks of the AI system that runs it, so a third party can pick one that suits (no model or vendor names here).
TIERS = {'Operator': 'follows printed steps, runs commands, reports results exactly',
         'Analyst': 'reads disassembly, weighs technique cards, writes the design question',
         'Builder': 'writes Z80 hooks and the Python engine, debugs against recordings'}
STAGE_TIER = {'A0': 'Operator', 'A1': 'Analyst', 'B1': 'Builder', 'B2': 'Builder', 'B3': 'Operator'}


def tier_line(name):
    """The one line `next` prints about the capability a stage needs."""
    t = STAGE_TIER.get(name)
    return 'Capability tier: %s - %s.' % (t, TIERS[t]) if t else ''


FRESH = 'a fresh session is cheaper: it does not pay again for this stage\'s history'


def tier_advice(stage, nxt):
    """The one sentence a PASS prints: does the next stage need a higher, lower or equal tier, and what the user does."""
    a, b = STAGE_TIER.get(stage), STAGE_TIER.get(nxt)
    if not a or not b:
        return ''
    rank = list(TIERS)
    if rank.index(b) > rank.index(a):
        return ('Model: %s needs a HIGHER tier (%s, this stage was %s): start %s in a fresh session with a stronger model; %s.'
                % (nxt, b, a, nxt, FRESH))
    if rank.index(b) < rank.index(a):
        return ('Model: %s needs a LOWER tier (%s, this stage was %s): start %s in a fresh session; a smaller, cheaper model will do, '
                'and %s.' % (nxt, b, a, nxt, FRESH))
    return 'Model: %s needs the EQUAL tier (%s): start %s in a fresh session with the same model; %s.' % (nxt, b, nxt, FRESH)


MEASURED = 'docs/stage_models.json'      # measured results per stage and model (the one place model names appear)


def measured_rows(path=None):
    try:
        with open(path or os.path.join(ROOT, MEASURED), encoding='utf-8') as f:
            return json.load(f).get('results', [])
    except (OSError, ValueError):
        return []


def known_lines(stage, rows):
    """What `next` prints from the measurements: worked / stopped early at this stage, labelled as few-game measurements."""
    rows = [r for r in rows if r.get('stage') == stage]
    if not rows:
        return []
    ok = ['%s (%d game%s)' % (r['model'], r['games'], '' if r['games'] == 1 else 's') for r in rows if r.get('result') == 'passed']
    no = ['%s (%d game%s)' % (r['model'], r['games'], '' if r['games'] == 1 else 's') for r in rows if r.get('result') != 'passed']
    out = ['Known to work at %s: %s.' % (stage, ', '.join(ok) if ok else 'none measured yet')]
    if no:
        out.append('Stopped early at %s: %s.' % (stage, ', '.join(no)))
    out.append('(Measurements on few games, not a guarantee or a rule: any model that passes the exit test is fine; %s.)' % MEASURED)
    return out


HANDOVER_START, HANDOVER_END = '<!-- hand-over: written by runner stop -->', '<!-- end of hand-over -->'


def handover_text(stage, reason, done, unproven, corrections, next_step, when):
    """The fixed hand-over section `stop` writes into RESUME.md (replacing an earlier one)."""
    return '\n'.join([HANDOVER_START, '## Hand-over: early stop at %s (%s)' % (stage, when),
                      'Reason: %s' % reason, '', '### Done', done, '', '### Unproven (leads to check against the code, not facts)',
                      unproven, '', '### Corrections (earlier notes found wrong)', corrections, '',
                      '### Exact next step', next_step, '', 'No attempt was spent: `next` then continues %s.' % stage, HANDOVER_END])


def write_handover(path, section):
    old = open(path, encoding='utf-8').read() if os.path.isfile(path) else ''
    i, j = old.find(HANDOVER_START), old.find(HANDOVER_END)
    if i >= 0 and j > i:
        new = old[:i] + section + old[j + len(HANDOVER_END):]
    else:
        new = old.rstrip('\n') + ('\n\n' if old.strip() else '') + section + '\n'
    with open(path, 'w', encoding='utf-8') as f:
        f.write(new)


class Stage:
    def __init__(self, name, steps, page=None, text=None):
        self.name, self.steps, self.page, self.text = name, steps, page, text


def _need_inputs(ctx, rzx=True):
    """rzx=False (A0): a recording is welcome, not required; the machine plays the snapshot when there is none."""
    run = ctx['run']
    if ctx.get('preview'):
        return
    for key, what in (('snapshot', 'snapshot'), ('rzx', 'recording'))[:2 if rzx else 1]:
        if not run.get(key) or not os.path.isfile(run[key]):
            more = ''
            if key == 'rzx' and not run.get(key) and os.path.isfile(_machine_rzx(ctx)):
                # no recording was ever given: the later stages go on with the one A0 made, as A0 did
                run['rzx'] = _machine_rzx(ctx)
                save(ctx['rundir'], run)
                print('NOTE: no recording of yours: using the machine recording %s (played_by machine, graded below a person\'s). '
                      'Say so in the notes; a person\'s recording replaces it with `check --rzx FILE`.' % run['rzx'])
                continue
            raise Need('the runner needs your %s: `python tools/runner.py check --%s FILE`%s' % (what, 'snapshot' if key == 'snapshot' else 'rzx', more))


def _run_reference(ctx):
    """FOLDER/reference when it holds this game's folder (tools/mkrecord.py made it), else None."""
    ref = os.path.join(ctx['rundir'], 'reference')
    return ref if os.path.isdir(os.path.join(ref, ctx['slug'])) else None


def _need_reference(ctx):
    """Maintainer path: $NEXCLASH_REFERENCE, else the run folder's own reference answers it (no owner question)."""
    if ctx.get('preview'):
        return
    if ctx['run']['path'] == 'maintainer' and not os.environ.get('NEXCLASH_REFERENCE') and not _run_reference(ctx):
        raise Need('maintainer path: set NEXCLASH_REFERENCE to the reference folder first (or make %s with tools/mkrecord.py)'
                   % os.path.join(ctx['rundir'], 'reference', ctx['slug']))


def _ref_dir(ctx):
    """The reference folder the verify steps use: $NEXCLASH_REFERENCE, else (contributor) FOLDER/reference: your own copies of
    the snapshot and recording, outside the checkout, made by tools/mkrecord.py."""
    return os.environ.get('NEXCLASH_REFERENCE') or os.path.join(ctx['rundir'], 'reference')


def _need_record(ctx):
    """Contributor B2/B3: verify needs the game's record and your own reference folder; say how to make both."""
    if ctx.get('preview') or ctx['run']['path'] == 'maintainer':
        return
    s, ref = ctx['slug'], _ref_dir(ctx)
    if not _exists(ctx, 'docs/records/%s.json' % s):
        raise Need('no docs/records/%s.json: write SPEC.json (`python tools/mkrecord.py --example <slug>` prints one to fill) and run `python tools/mkrecord.py SPEC.json %s` '
                   '(it copies your snapshot and recording into that folder, outside the checkout)' % (s, ref))
    if not os.path.isdir(os.path.join(ref, s)):
        raise Need('no %s folder with your game files: run `python tools/mkrecord.py SPEC.json %s` (or set NEXCLASH_REFERENCE to the folder holding %s/)'
                   % (os.path.join(ref, s), ref, s))


def _ref_env(ctx):
    if ctx['run']['path'] == 'contributor':
        return {'NEXCLASH_REFERENCE': _ref_dir(ctx)}
    if not os.environ.get('NEXCLASH_REFERENCE') and _run_reference(ctx):      # maintainer: the run folder's own reference
        return {'NEXCLASH_REFERENCE': _run_reference(ctx)}
    return None


# --- the game's notes: games/<slug>.md from tools/templates/game_notes.md; nothing passes with a template line left ---
from notesfill import PLACEHOLDER, TEMPLATE, placeholder_lines      # noqa: E402,F401 - the one shared helper (also stage_close, learncheck)
S0_SECTIONS = ('Snapshot and start', 'Suitability and coverage', 'Observations')
S1_SECTIONS = ('Patch plan',)


def _notes_file(ctx):
    return os.path.join(ROOT, 'games', '%s.md' % ctx['slug'])


def _notes(ctx):
    try:
        return open(_notes_file(ctx), encoding='utf-8').read()
    except OSError:
        return None


def _notes_unfilled(ctx, sections=None, text=None, limit=6):
    """-> a fail line when games/<slug>.md is missing or still holds template placeholders (in `sections`), else None.
    Names the first `limit` lines with their line numbers."""
    text = _notes(ctx) if text is None else text
    if text is None:
        return 'missing games/%s.md (A0 makes it from tools/templates/game_notes.md)' % ctx['slug']
    left = placeholder_lines(text, sections)
    if left:
        rows = text.replace('\r\n', '\n').split('\n')
        where = []
        for x in left[:limit]:
            n = next((i + 1 for i, r in enumerate(rows) if r.strip()[:90] == x), None)
            where.append('line %s: %s' % (n or '?', x))
        return ('games/%s.md still holds template text (%d line%s): %s%s. Replace each `<...>` with what you know, or with '
                '`not yet (stage N)`; the angle brackets go too' % (ctx['slug'], len(left), '' if len(left) == 1 else 's',
                                                                    ' | '.join(where), ' | ...' if len(left) > limit else ''))
    return None


def _a0_fill(ctx):
    """A0: what the runner knows goes into games/<slug>.md in place of the template's own lines, so the agent fills only what
    needs judgement: the title's machine, the Snapshot and start line (the survey's snapshot facts and plain .nex line), the
    `- Open call` lines the check prints and the `- Machine-played calls` line, each template line deleted when there is
    nothing for it. Only untouched template lines change; never anything the agent wrote."""
    p, text = _notes_file(ctx), _notes(ctx)
    if text is None:
        return
    crlf = '\r\n' in text
    text = text.replace('\r\n', '\n')
    try:
        md = open(os.path.join(_survey_dir(ctx), 'survey.md'), encoding='utf-8').read()
    except OSError:
        md = ''
    stem = os.path.splitext(os.path.basename(ctx['run'].get('snapshot') or ''))[0]
    title = re.sub(r'\s*[\(\[].*$', '', ctx['run'].get('name') or stem).strip()
    items = _open_list(ctx)
    low = [s for s in items if s['level'] != 'machine-played']
    calls = ['- Open call %d -> %d (0x%04X -> 0x%04X): %s. %s; %s. Disposition: not yet (stage B1)' % (
        s['site'], s['target'], s['site'], s['target'], s['level'], s['what'], s.get('tried', '')) for s in low]
    machine = [_machine_count_line(ctx, items)] if len(low) < len(items) or _machine_used(ctx) else []
    out = []
    try:
        with open(os.path.join(_survey_dir(ctx), 'laterparts.json'), encoding='utf-8') as f:
            later = json.load(f)['result']
    except (OSError, ValueError, KeyError):
        later = {}
    for line in text.split('\n'):
        if line.startswith('- Later parts: <') and later.get('verdict') in ('none', 'held'):
            out.append('- Later parts: %s: %s' % (later['verdict'], later['why']))
            continue
        if re.match(r'- Open call <site> -> <target>:', line):
            out += calls
            continue
        if re.match(r'- Machine-played calls: <', line):
            out += machine
            continue
        if md and line.strip().startswith('<machine, PC, IM, SP, border; plain-.nex boot line from the survey'):
            f = dict(re.findall(r'(?m)^(Machine|PC|Interrupts|Stack|Border)\s*:\s*(.+)$', md))
            plain = re.search(r'(?ms)^## Plain conversion\n- (.+?)$', md)
            if f:
                line = '%s; PC %s; %s; %s; border %s.%s' % (
                    f.get('Machine', '?'), f.get('PC', '?').split(' - ')[0], f.get('Interrupts', '?'),
                    f.get('Stack', '?').split(';')[0], f.get('Border', '?'), ' Plain: %s' % plain.group(1) if plain else '')
                warns = start_warnings(md)
                if warns:                        # the start state the build must reach: the agent says how
                    out.append(line)
                    line = START_LINE % ' | '.join(warns)
        line = _fill_title(line, md, title)
        if line.startswith('Stage: <stage done, what is open>. Inputs: <'):
            line = 'Stage: A0 (survey and suitability) closes with this check; A1 (the design) is open. Inputs: %s. Start with: ' \
                   '`python tools/runner.py -d FOLDER next` (stage A1).' % _inputs_line(ctx, md)
        out.append(line)
    new = '\n'.join(out)
    if new != text:
        open(p, 'w', encoding='utf-8', newline='').write(new.replace('\n', '\r\n') if crlf else new)


START_LINE = '- Start-state warnings (survey): %s. Handled by: <how A1 and the build deal with each, or why it does not apply>'
PACE_RISK = ('PACING RISK (a report, not a stop): %s. The A1 design names it; B2 measures pace per game pass, so the notes '
             'will need `- Pace pass: 0xADDR` (code the game runs once a pass).')


def start_warnings(md):
    """The survey's snapshot WARNING lines (inspect), each cut at its first sentence; [] for `WARNING : none`."""
    return [re.split(r'\. ', w.strip(), 1)[0].rstrip('.')
            for w in re.findall(r'(?m)^WARNING\s*:\s*(.+)$', md or '') if w.strip() != 'none']


def pace_risk(js):
    """-> the A0 report line when the survey saw interrupts mostly or wholly off (nexclash/survey.py MOSTLY_ON), else None."""
    f = js.get('findings') or {}
    n, got = js.get('frames') or js.get('frames_analysed'), f.get('interrupts_accepted')
    if f.get('pacing') == 'no interrupts':
        what = 'no interrupt was accepted in the frames surveyed: the game runs with interrupts off'
    elif f.get('interrupts_mostly_off'):
        what = 'interrupts mostly off: %s accepted%s' % (got, ' in %s frames' % n if n else '')
    else:
        return None
    return PACE_RISK % what


TITLE = re.compile(r'# (<game>|.*?) \((<48K\|128K>|48K|128K), (.*)$')


def _fill_title(line, md, title):
    """The notes' title line with the survey's machine and the game's title in place of `<48K|128K>` and `<game>`, whether either
    is still the template's or already written (48K or 128K); the description stays as it is. Any other line is returned unchanged."""
    m = TITLE.match(line)
    if not m:
        return line
    mach = re.search(r'(?m)^Machine\s*:\s*(48K|128K)\b', md or '')
    name = title if m.group(1) == '<game>' and title else m.group(1)
    return '# %s (%s, %s' % (name, mach.group(1) if mach and m.group(2).startswith('<') else m.group(2), m.group(3))


def _inputs_line(ctx, md):
    """`Inputs:` of the Next session line: each input's file name, sha256 first 12 and, for a recording, the frames the survey analysed."""
    import hashlib
    out = []
    for key in ('snapshot', 'rzx'):
        p = ctx['run'].get(key)
        if not p or not os.path.isfile(p):
            continue
        h = hashlib.sha256(open(p, 'rb').read()).hexdigest()[:12]
        out.append('%s sha256 %s' % (os.path.basename(p), h))
    if not ctx['run'].get('rzx') and _machine_used(ctx):
        out.append('no recording (the machine played)')
    fr = re.search(r'(?m)^- (\d+) frames analysed', md or '')
    if fr:
        out.append('%s frames surveyed' % fr.group(1))
    return ', '.join(out) or 'not yet (stage 0)'


def _note_line(text, key):
    """The text after `key:` on the last line of the notes that has it (bullet dashes allowed), '' when none."""
    got = ''
    for line in text.replace('\r\n', '\n').splitlines():
        m = re.match(r'\s*(?:[-*]\s*)?%s:\s*(.*)$' % re.escape(key), line)
        if m:
            got = m.group(1).strip()
    return got


def _a0_template(ctx):
    """Step 1 of A0: games/<slug>.md from the template when the game has no notes yet (never overwrites)."""
    p = _notes_file(ctx)
    if not os.path.exists(p):
        import shutil
        shutil.copyfile(os.path.join(ROOT, 'tools', 'templates', 'game_notes.md'), p)
    else:
        said, more = extend_notes(ctx)
        ctx.setdefault('report', []).extend([said] if more else [])
    return None


def _heads(text):
    return [h.split(' (')[0].strip() for h in re.findall(r'(?m)^## (.+)$', text.replace('\r\n', '\n'))]


def extend_notes(ctx, alpha=None):
    """A beta run of a game that has notes already (from an alpha, or from an earlier run folder): every section a beta's notes need and these
    lack is added at once, where the checks would name them one after the other. Notes of an alpha (alpha: None tells it by its sections) get
    the missing lines of the sections they have too. -> (the line for the reader, whether something was added); (None, False): no notes."""
    notes = _notes(ctx)
    if notes is None:
        return None, False
    with open(TEMPLATE, encoding='utf-8') as f:
        template = f.read()
    have = _heads(notes)
    lacks = [h for h in _heads(template) if h not in have]
    if alpha is None:
        alpha = 'Facts' in have and 'Suitability and coverage' in lacks
    said = 'NOTES: games/%s.md is there already, from an earlier run: kept as it is.' % ctx['slug']
    if not lacks and not alpha:
        return said, False
    new = beta_notes(notes, template) if alpha else notes.replace('\r\n', '\n').rstrip('\n') + '\n\n' + '\n'.join(
        p.rstrip('\n') + '\n' for p in re.split(r'(?m)^(?=## )', template.replace('\r\n', '\n'))[1:] if _heads(p)[0] in lacks)
    _write_notes(ctx, new)
    return said + ' What a beta also needs was added at once%s: the A0 check fills in what it knows, then you the rest in one edit.%s' % (
        ' (%s)' % ', '.join(lacks) if lacks else '', ' The user\'s answer to the alpha\'s question is now `Approved for the alpha:`; a beta asks its own.'
        if alpha and '- Approved for the alpha:' in new else ''), True


def _survey_dir(ctx):
    return os.path.join(ctx['rundir'], 'survey')


def _machine_rzx(ctx):
    """A0 with no recording: the machine's own (nexclash/discover.py record)."""
    return os.path.join(ctx['rundir'], 'discover', 'machine.rzx')


def _aim_rzx(ctx):
    """A0: the machine recording aimed at the survey's unreached CALL sites (nexclash/discover.py aim)."""
    return os.path.join(ctx['rundir'], 'discover', 'aim.rzx')


def _discovery(ctx):
    """survey.json's `discovery` entry (discover.py aim), {} when the machine was not asked."""
    try:
        return json.load(open(os.path.join(_survey_dir(ctx), 'survey.json'), encoding='utf-8')).get('discovery') or {}
    except (OSError, ValueError):
        return {}


def _person_rzx(ctx):
    """The run's recording is a person's. From B1 on `rzx` holds the machine's own discover/machine.rzx when no person's
    recording was given (_need_inputs), so a set `rzx` alone never says a person played."""
    r = ctx['run'].get('rzx')
    mine = {os.path.normcase(os.path.abspath(p)) for p in (_machine_rzx(ctx), _aim_rzx(ctx))}
    return bool(r) and os.path.normcase(os.path.abspath(r)) not in mine


def _machine_used(ctx):
    """The survey's recordings include a machine one: the snapshot-only start, or sites the aimed search reached."""
    return not _person_rzx(ctx) or any(v.get('reached') for v in _discovery(ctx).get('targets', {}).values())


# --- open calls: CALL sites to the screen writers that no person was seen running. Reported at A0, never a stop there;
# B1 (where the hook placement is fixed) gives each one a disposition, and stops for the user on `not safe`. ---
# Evidence levels, strongest first. Today the runner gives person-played (not open), machine-played and none; a note may
# say code-only (read, not run). The forced levels belong to a later, on-demand forcing tool.
EVIDENCE = ('person-played', 'machine-played', 'forced-state', 'forced-branch', 'forced-jump', 'code-only', 'none')
NEED_DISPOSITION = EVIDENCE[2:]          # never seen running naturally: B1 must say what the converted game does there
# entry: the hook is at the routine entry and this caller passes the same arguments (disassembly lines); own-site: the site
# has its own patch in docs/sites/<slug>.json; fallback: the original look is drawn there (why); not safe: stop for the user.
DISPOSITIONS = ('entry', 'own-site', 'fallback', 'not safe')
OPEN_FILE = 'open_calls.json'
Z80_WORD = re.compile(r'(?i)\b(?:ld|ex)\s+\(?[a-z0-9$+]+\)?\s*,|\b(?:call|jp|jr|djnz)\s+(?:(?:n?z|n?c|pe|po|p|m)\s*,\s*)?'
                      r'(?:0x[0-9a-f]+|\$[0-9a-f]+|[0-9a-f]{4}h|\d{3,5}|\(?(?:hl|ix|iy)\)?)(?![\w])|\b(?:push|pop)\s+(?:af|bc|de|hl|ix|iy)\b')   # a disassembly line, not prose


def _call_sites(js):
    """survey.json -> [(site, routine, what the routine writes, 'reached' | 'unreached')] for the CALL sites the survey lists."""
    out = []
    for r in js.get('routines') or []:
        pix, att = r.get('pixel_bytes') or 0, r.get('attr_bytes') or 0
        kind = ('attribute-only: draws no pixels' if att and not pix else
                '%s, %d pixel / %d attribute bytes' % ('the survey reads %s from a code signature (read the code)' % r['role']
                                                       if r.get('role') and r['role'] != 'unknown' else 'role unknown (read the code)', pix, att))
        out += [(int(a), r['routine'], kind, 'unreached') for a in r.get('not_reached') or []]
        out += [(int(c['at']), r['routine'], kind, 'reached') for c in r.get('call_sites') or [] if c.get('kind') == 'CALL' and c.get('reached')]
    return sorted(set(out))


def open_calls(js, person):
    """-> [{site, target, what, level, tried}]: every CALL site no person was seen running. person: the survey's recording
    was played by a person (not the machine). Sites the aimed machine search reached are machine-played."""
    disc = (js.get('discovery') or {}).get('targets', {})
    out = []
    for site, target, what, state in _call_sites(js):
        d = disc.get(str(site)) or {}
        if state == 'reached' or d.get('reached'):
            if person and not d.get('reached'):
                continue                                    # person-played: seen running, not open
            level, tried = 'machine-played', 'reached by the machine recording'
        else:
            level, tried = 'none', ('machine search: %s' % d['tried']) if d.get('tried') else 'no machine search reached it'
        out.append({'site': site, 'target': target, 'what': what, 'level': level, 'tried': tried})
    return out


def _addr(x):
    return int(x, 16) if x.lower().startswith('0x') else int(x)


def open_call_notes(notes):
    """games/<slug>.md -> {site: (level or None, disposition or None, evidence text)} from its `- Open call <site> ...` lines:
    `- Open call 0xA08C -> 0xAB3B: none. What it draws. Disposition: entry: the evidence`."""
    got = {}
    for m in re.finditer(r'(?mi)^\s*(?:[-*]\s*)?Open call\s+(0x[0-9a-f]{1,4}|\d{1,5})\b(.*)$', notes.replace('\r\n', '\n')):
        body, _, disp = m.group(2).partition('Disposition:')
        at = [(m2.start(), w) for w in EVIDENCE for m2 in [re.search(r'(?<![\w-])%s(?![\w-])' % re.escape(w), body)] if m2]
        lv = [w for _, w in sorted(at)]                     # the first level word on the line is its level
        d = disp.strip()
        word = next((w for w in DISPOSITIONS if d.lower().startswith(w)), None)
        got[_addr(m.group(1))] = (lv[0] if lv else None, word, d[len(word):].strip(' :-') if word else d)
    return got


def _open_list(ctx):
    """The run's open calls (survey/open_calls.json written at A0), [] when A0 did not run in this folder."""
    try:
        return json.load(open(os.path.join(_survey_dir(ctx), OPEN_FILE), encoding='utf-8')).get('sites') or []
    except (OSError, ValueError):
        return []


def _machine_count_line(ctx, items):
    """The ONE notes line for the machine-played open calls (they need no B1 disposition; open_calls.json lists them)."""
    recs = (['machine.rzx'] if not _person_rzx(ctx) else []) + (['aim.rzx'] if any(
        v.get('reached') for v in _discovery(ctx).get('targets', {}).values()) else [])
    return ('- Machine-played calls: %d (recording: %s, played_by machine; listed in survey/%s; a person\'s recording upgrades them)'
            % (sum(1 for s in items if s['level'] == 'machine-played'), ' + '.join(recs) or 'none', OPEN_FILE))


def _open_named(ctx):
    """A0 notes test: each open call below machine-played named on its own `Open call` line with an evidence level no stronger
    than the runner's (`code-only` for a `none`: the code was read, not run); the machine-played ones counted on ONE line."""
    notes = _notes(ctx) or ''
    named = open_call_notes(notes)
    items = _open_list(ctx)
    n = sum(1 for s in items if s['level'] == 'machine-played')
    for s in items:
        if s['level'] == 'machine-played' and s['site'] not in named:
            continue                                        # counted on the Machine-played calls line
        h = '%d -> %d (%s; runner: %s)' % (s['site'], s['target'], s['what'], s['level'])
        if s['site'] not in named:
            return ('games/%s.md names no `- Open call %d -> %d: %s. ... Disposition: not yet (stage B1)` line: every open call '
                    'is named (the check output lists them all)' % (ctx['slug'], s['site'], s['target'], s['level']))
        lv = named[s['site']][0]
        if lv is None:
            return 'Open call %s: no evidence level (one of %s)' % (h, ', '.join(EVIDENCE))
        if EVIDENCE.index(lv) < EVIDENCE.index(s['level']) and not (lv == 'code-only' and s['level'] == 'none'):
            return 'Open call %s: the notes say %s, stronger than the evidence the runner found' % (h, lv)
    if n or _machine_used(ctx):
        got = re.match(r'\s*(\d+)', _note_line(notes, 'Machine-played calls'))
        if not got or int(got.group(1)) != n:
            return ('the survey used a machine recording (played_by machine): games/%s.md needs the one line the check printed, '
                    '`%s`' % (ctx['slug'], _machine_count_line(ctx, items)))
    return None


def _open_disposed(ctx):
    """B1 / B3: each open call never seen running naturally has a disposition; `not safe` stops for the user."""
    named = open_call_notes(_notes(ctx) or '')
    sites = {s['site']: s for s in _open_list(ctx)}
    for site, (lv, _, _) in named.items():
        sites.setdefault(site, {'site': site, 'target': '?', 'level': lv or 'none'})
    todo = sorted(s for s, v in sites.items() if v['level'] in NEED_DISPOSITION or (named.get(s, (None,))[0] or 'x') in NEED_DISPOSITION)
    unsafe = [s for s in todo if s in named and named[s][1] == 'not safe']
    if unsafe:
        raise Need('Open call %s: `not safe`: the converted game may corrupt the screen or crash when it runs. Ask the user: a recording '
                   'that reaches it (docs/RECORDING_CHECKLIST.md) and a hook for it, or a hook design that covers it, then change the '
                   'disposition in games/%s.md' % (', '.join(str(s) for s in unsafe), ctx['slug']))
    try:
        table = json.load(open(os.path.join(ROOT, 'docs', 'sites', '%s.json' % ctx['slug']), encoding='utf-8')).get('sites') or []
        patched = {_addr(str(x.get('addr'))) for x in table if x.get('addr') is not None}
    except (OSError, ValueError, AttributeError):
        patched = set()
    bad = [why for why in (_disposition_fault(ctx, s, named.get(s), patched) for s in todo) if why]
    return ' | '.join(bad) or None               # every open call at once: one round, not one a call


def _disposition_fault(ctx, s, note, patched):
    """Why this open call's `Disposition:` line does not do, or None."""
    if note is None:
        return 'games/%s.md has no `- Open call %d ...` line (open since A0)' % (ctx['slug'], s)
    lv, word, ev = note
    if word is None:
        return ('Open call %d (%s): `Disposition:` must start with one of %s, then the evidence (docs/stages/B1.md)'
                % (s, lv, ' | '.join(DISPOSITIONS)))
    if len(ev) < 20:
        return 'Open call %d: `%s` needs its evidence (20+ characters)' % (s, word)
    if word == 'entry' and not Z80_WORD.search(ev):
        return ('Open call %d: `entry` needs the disassembly lines that show the caller passes the same arguments, written as '
                'Z80, e.g. `0x835C CALL 0x6072` (words alone do not count)' % s)
    if word == 'own-site' and s not in patched:
        return 'Open call %d: `own-site`, but docs/sites/%s.json has no site at that address' % (s, ctx['slug'])
    return None


def _machine_report(ctx):
    """discover/machine.discover.json (the machine player's report), None when the machine did not play."""
    try:
        return json.load(open(os.path.splitext(_machine_rzx(ctx))[0] + '.discover.json', encoding='utf-8'))
    except (OSError, ValueError):
        return None


def _look_picture(ctx):
    """The picture that shows where the machine player got to: its stuck screen, else the survey's preview sheet."""
    stuck = os.path.splitext(_machine_rzx(ctx))[0] + '.stuck.png'
    return stuck if os.path.exists(stuck) else os.path.join(_survey_dir(ctx), 'preview.png')


GAMEPLAY = re.compile(r'(?i)(yes|no|unknown)\b')


def machine_play_lines(ctx, passed=False):
    """A0 with no recording: what the machine player did, the controls it found (nexclash/controls.py), and the picture to
    look at BEFORE anyone says what it reached. The counts (frames, code, rooms) never show whether the game itself was
    played: a title screen counts as well. passed: the notes are done, so their `Gameplay reached` answer is shown."""
    rep = _machine_report(ctx)
    if rep is None:
        return ['MACHINE PLAY: no discover/machine.discover.json: what the machine reached is unknown; say so, never guess']
    look = _look_picture(ctx)
    inputs = str(rep.get('inputs') or 'none recorded')
    keys = inputs.split('(')[0].split()
    rooms = rep.get('rooms_seen')
    out = ['MACHINE PLAY (played_by machine): rooms seen %s; RAM code %s; search %s.' % (
        rooms if rooms is not None else 'not counted', rep.get('ram_code', '?'),
        'stalled (%s)' % rep.get('stuck', 'stuck.txt') if rep.get('stuck') else 'ran its budget')]
    out += ['WARNING: ' + w for w in rep.get('warnings') or []]
    sweep = rep.get('start_sweep') or []
    if rep.get('start_key') or sweep:
        out.append('Start keys: %s (%s)%s. Another start key: `--start-key KEY` on next / check (a key that picks a mode, such as '
                   'pictures off, hides code)' % (rep.get('start') or '?', rep.get('start_key_how') or 'the machine\'s first pick',
                   '; sweep: ' + ', '.join('%s %d routines' % (x['key'], x['routines']) for x in sweep) if sweep else ''))
    gp = _note_line(_notes(ctx) or '', 'Gameplay reached')
    if passed and GAMEPLAY.match(gp):
        out.append('Gameplay reached (notes, from %s): %s' % (os.path.basename(look), gp))
    else:
        out.append('Gameplay reached? The counts cannot say (a title screen counts too). Look at %s FIRST, then write '
                   '`- Gameplay reached: yes | no | unknown, <what the picture shows>` in games/%s.md.' % (look, ctx['slug']))
    try:
        sys.path.insert(0, ROOT)
        from nexclash import controls
        out += (['Controls the machine found (a `- Controls: Q up, A down, ...` line in the notes overrides; a person\'s only with their dated words in it):'] +
                ['  ' + l for l in controls.lines(controls.from_discover(rep, _notes(ctx)))])
    except Exception as e:      # noqa: BLE001 - a report, not a test
        out.append('Controls: not read (%s)' % str(e)[:100])
    if len(keys) <= 1 or 'none responded' in inputs or (rooms is not None and rooms <= 1):
        out.append('THIN machine recording (%s): the player may never have moved, and every later check covers little. Tell the '
                   'user; a recording of their own play (`check --rzx FILE`) or the keys (`check --keys "Q A O P SPACE"`) help.'
                   % ('one input' if len(keys) <= 1 else 'one room or none'))
    return out


RZX_CODE_STEP = ('a snapshot that is the recording\'s own start state, with a clean dump given (`check --clean FILE`): the code the '
                 'recording runs is compared with the dump; differing bytes nothing in the game writes need a `- Snapshot code:` notes line')


def rzx_start_compare(snapshot, rzx):
    """A172: -> None when the recording has no start snapshot of its own or it is the run's snapshot (same PC and RAM), else
    {'pc_snap', 'pc_rzx', 'differ' (RAM bytes), 'runs' [(addr, length)] (first 8)}. A recording that starts from its own
    snapshot does not replay the run snapshot's own start path (a BASIC line, a USR): a scan over the recording cannot cover it."""
    import tempfile
    sys.path.insert(0, ROOT)
    from nexclash import rzx as rzxmod
    from skoolkit.snapshot import Snapshot
    if not (rzx and os.path.isfile(rzx) and snapshot and os.path.isfile(snapshot)):
        return None
    with tempfile.TemporaryDirectory() as td:
        try:
            path, ext = rzxmod.extract(rzx, os.path.join(td, 'start'), 0)
            os.rename(path, path + '.' + ext)
            e = Snapshot.get(path + '.' + ext)
            emb, pc_rzx = bytes(e.memory[0x4000:0x10000]), e.pc
        except (ValueError, OSError, IndexError):
            return None
    s = Snapshot.get(snapshot)
    mem = bytes(s.memory[0x4000:0x10000])
    diff = [a for a in range(len(mem)) if mem[a] != emb[a]]
    if not diff and s.pc == pc_rzx:
        return None
    runs = []
    for a in diff:
        if runs and a == runs[-1][0] + runs[-1][1]:
            runs[-1][1] += 1
        else:
            runs.append([a, 1])
    return {'pc_snap': s.pc, 'pc_rzx': pc_rzx, 'differ': len(diff), 'runs': [(0x4000 + a, n) for a, n in runs[:8]]}


START_SNAP_STEP = ('the recording\'s own start snapshot against the run\'s snapshot (PC and RAM): when they differ, a scan over the '
                   'recording does not cover the snapshot\'s own start path, so B1\'s boot from the snapshot (the dry run) is the '
                   'only check of it (a report, never a fail)')


def _start_snapshot(ctx):
    if ctx.get('preview'):
        return None
    try:
        d = rzx_start_compare(ctx['run'].get('snapshot'), ctx['run'].get('rzx'))
    except (OSError, ValueError, KeyError) as e:
        d, why = None, str(e)
    else:
        why = None
    if why or not d:
        return None
    line = ('Start snapshot: the recording starts from its own snapshot (PC 0x%04X), not the run\'s (PC 0x%04X): %d RAM bytes '
            'differ%s. The run snapshot\'s start path (BASIC line, USR, loader) is never in the recording: any claim that a '
            'stub or tail area is untouched must also hold on that path (boot the build from the snapshot past the game\'s '
            'start)' % (d['pc_rzx'], d['pc_snap'], d['differ'],
                        ' (' + ', '.join('0x%04X+%d' % r for r in d['runs']) + ')' if d['runs'] else ''))
    print(line)
    ctx.setdefault('report', []).append(line)
    return None


LATER_STEP = ('the start state holds every part the game loads later (python -m nexclash.laterparts): parts missing that a 128K start would hold stop '
              'the stage with the command that makes it; others are the design\'s to serve; "cannot tell" is a report')


def _given_media(ctx):
    """(tapes, disks) among the inputs given: the file to process and what lies beside it or beside the snapshot."""
    run, found = ctx['run'], []
    for p in (run.get('clean'), run.get('snapshot_tape'), run.get('snapshot')):
        d = os.path.dirname(os.path.abspath(p)) if p else ''
        if p and os.path.isfile(p):
            found.append(os.path.abspath(p))
        if d and os.path.isdir(d) and d != os.path.join(os.path.abspath(ctx['rundir']), 'discover'):
            found += [os.path.join(d, f) for f in sorted(os.listdir(d)) if os.path.isfile(os.path.join(d, f))]
    found = list({os.path.normcase(f): f for f in found}.values())
    kind = lambda *ex: [f for f in found if f.lower().endswith(ex)][:6]
    return kind('.tap', '.tzx', '.pzx', '.csw'), kind('.trd', '.scl')


def _later_found(ctx, simulate=True):
    """nexclash.laterparts.find for the run's start state; kept in FOLDER/survey while the files stay the same."""
    sys.path.insert(0, ROOT)
    from nexclash import laterparts
    tapes, disks = _given_media(ctx)
    snap, rzx = ctx['run']['snapshot'], _person_rzx(ctx) and ctx['run'].get('rzx')
    key = [_file_md5(f) for f in [snap, *tapes, *disks] + ([rzx] if rzx and os.path.isfile(rzx) else []) + [laterparts.__file__]]
    kept = os.path.join(_survey_dir(ctx), 'laterparts.json')
    try:
        with open(kept, encoding='utf-8') as f:
            was = json.load(f)
        if was['files'] == key:
            return was['result']
    except (OSError, ValueError, KeyError):
        pass
    r = laterparts.find(snap, tapes, disks, rzx if rzx and os.path.isfile(rzx) else None, simulate=simulate)
    if simulate and os.path.isdir(_survey_dir(ctx)):
        with open(kept, 'w', encoding='utf-8') as f:
            json.dump({'files': key, 'result': r}, f, indent=1)
    return r


def _later_parts(ctx):
    """A0: before any design work. Missing parts with a cure stop here; else the notes' `- Later parts:` line must fit what was found."""
    if ctx.get('preview'):
        return None
    from nexclash import laterparts
    try:
        r = _later_found(ctx)
    except (OSError, ValueError, RuntimeError) as e:
        ctx.setdefault('report', []).append('WARN Later parts: could not be checked: %s' % str(e)[:200])
        return None
    said = _note_line(_notes(ctx) or '', laterparts.NOTE)
    for line in laterparts.lines(r):
        print('Later parts: ' + line)
    if laterparts.stops(r):
        return ('Later parts: this start file cannot reach every part of the game: %s. The 128K version holds them. Make its start file: `%s`, look at '
                'it, then `init` a new folder with it' % (laterparts.line(r), r['cure']))
    if r['verdict'] == laterparts.UNKNOWN:
        ctx.setdefault('report', []).append('WARN Later parts: %s. Look at: %s' % (laterparts.line(r), '; '.join(r['evidence'][:3]) or 'the end of the first level'))
    for x in r['alert']:
        ctx.setdefault('report', []).append('WARN Later parts: ' + x)
    if said.startswith('<'):
        said = ''
    if not said and r['verdict'] in (laterparts.NONE, laterparts.HELD):
        return None                                          # the check writes the line itself (_a0_fill)
    return laterparts.note_problem(said, r)


def _later_build(ctx):
    """B1, B2: the notes' `- Later parts:` line against the finished build."""
    from nexclash import laterparts
    said = _note_line(_notes(ctx) or '', laterparts.NOTE)
    r = _later_found(ctx, simulate=False)
    if not said:
        return None if r['verdict'] in (laterparts.NONE, laterparts.HELD) else 'the notes have no `- %s:` line; %s' % (laterparts.NOTE, laterparts.line(r))
    tapes, disks = _given_media(ctx)
    return laterparts.note_problem(said, r) or laterparts.build_problem(said, r, tapes, disks, sum(_out_nexes(ctx['rundir']), []))


def _a0_rzx_code(ctx, executed=None, written=()):
    run = ctx['run']
    sys.path.insert(0, ROOT)
    clean = None if ctx.get('preview') else _a0_file(ctx)[0]
    if not clean:
        return None
    if executed is None:
        try:
            js = json.load(open(os.path.join(_survey_dir(ctx), 'survey.json'), encoding='utf-8'))
            executed = js.get('executed') or []
            written = (js.get('written_code') or []) + [[x[0] + x[1]] * 2 for x in (js.get('code') or {}).get('self_modifying') or ()]
        except (OSError, ValueError):
            return 'no survey.json to say which bytes are code: the survey step first'
    from nexclash import recproof
    written = list(written) + ((run.get('rzx_proof') or {}).get('written') or [])       # by the game before a cut recording starts
    diff, own = recproof.code_diff(run['snapshot'], run.get('rzx'), clean, executed, written) or ([], [])
    if _is_tape(clean) and run.get('rzx') and os.path.isfile(run['rzx']):
        n = recproof.tape_laid(run['snapshot'], clean)
        print('Snapshot code: %s' % ('%d bytes of the tape lie in the RAM as they are on it, and were compared' % n if n else
                                     'no block of the tape lies in the RAM as it is on it (packed): compared with its loaded state where that is the same game'))
    if own:
        line = ('Snapshot code: %d differing code bytes are run-time writes: the game writes or moves them itself (0x%04X ...), not a patch: the recording '
                'is not dropped for them' % (len(own), own[0][0]))
        print(line)
        ctx.setdefault('report', []).append(line)
    if not diff:
        return None
    bulk = run.get('mode') == 'bulk' and _person_rzx(ctx) and not _note_line(_notes(ctx) or '', 'Snapshot code')
    if len(diff) > recproof.CODE_MAX:
        print('Snapshot code: %d code bytes differ from the clean dump: another edition or packed code, not compared' % len(diff))
        if not bulk:
            return None
    runs = []
    for a, s, c in diff:
        if runs and a == runs[-1][0] + len(runs[-1][1]):
            runs[-1][1].append(s)
            runs[-1][2].append(c)
        else:
            runs.append((a, [s], [c]))
    text = '; '.join('0x%04X: %s here, %s in the clean dump' % (a, bytes(s).hex(' ').upper(), bytes(c).hex(' ').upper())
                     for a, s, c in runs[:8])
    print('Snapshot code: %d code bytes differ from the clean dump: %s' % (len(diff), text))
    block = recproof.one_block(diff, executed)
    if block:
        print('Snapshot code: ' + block)
    if bulk:                     # bulk: the file to process wins; a recording that runs other code is of another release
        drop_recording(ctx, 'the recording %s runs %d code bytes that differ from the file to process and that nothing in the game '
                       'writes (%s)' % (os.path.basename(run['rzx']), len(diff),
                                        block or (text if len(diff) <= recproof.CODE_MAX else 'another edition or packed code')), (executed, written))
        return ctx.pop('dropped_now')
    if _note_line(_notes(ctx) or '', 'Snapshot code'):
        return None
    return ('the snapshot is the recording\'s own start state and %d code bytes the recording runs differ from the clean dump (%s): '
            'the recording\'s author may have patched it (a trainer or POKE). Say what they do and whether the build keeps them in '
            'games/<slug>.md: `- Snapshot code: <what, keep or restore>`' % (len(diff), text))


def _a0_verdict(ctx):
    """The survey's own words decide what the notes must say; the agent's Decision line is read, not trusted blindly."""
    d = _survey_dir(ctx)
    try:
        md = open(os.path.join(d, 'survey.md'), encoding='utf-8').read()
        js = json.load(open(os.path.join(d, 'survey.json'), encoding='utf-8'))
    except (OSError, ValueError):
        return 'the survey wrote no survey.md / survey.json under %s (see its log)' % d
    mode = js.get('mode')
    if mode in ('unsupported-hardware', 'unreadable-snapshot', 'not-a-snapshot'):
        raise Need('the survey refused the snapshot: %s' % js.get('outcome', mode))
    if mode == 'recognition-only':
        raise Need('known engine `%s`: this is not a new game. `python nexclash.py auto <SNAPSHOT> --rzx <RECORDING>` builds it. '
                   'A maintainer who has the analysis already: `init --start B1` in a new folder' % js.get('engine'))
    gate = re.search(r'(?m)^- GATE: (\w+)', md)
    if not gate:
        return 'survey.md has no GATE line'
    notes = _notes(ctx) or ''
    decision = _note_line(notes, 'Decision')
    if decision.lower().startswith('not suitable'):
        extra = ''
        adds = ((_bulk(ctx) or {}).get('keys') or {}).get(bulkmode.A0_KEYS['conversion adds'])
        if adds:      # any game can be improved (owner, 2026-12-20): no clash or no moving figure is no drop in bulk mode
            return ('bulk: the standing answers say what a conversion adds (`%s: %s`), so "%s" is not a stop: '
                    'rewrite the `- Decision:` line in games/%s.md as `- Decision: suitable: <the conversion: %s> (standing answers)`, '
                    'then check again' % (bulkmode.A0_KEYS['conversion adds'], adds, decision[:80], ctx['slug'], adds))
        if (js.get('clash') or {}).get('word') == 'NONE':
            extra = (' No clash measured is not a reason by itself: first show the user what else the conversion could add (%s) '
                     'and write their answer in the notes' % '; '.join('%s, %s' % (e[0], e[1]) for e in EXTRAS))
        raise Need('Decision: not suitable. Stop here and tell the user: %s. Hand back the notes with `contribute <slug> --knowledge-only`.%s'
                   ' If the user has since decided to convert it, this line is stale: rewrite the `- Decision:` line in games/%s.md '
                   '(`Decision: suitable: <what the conversion does, their words>`), then check again'
                   % (decision, extra, ctx['slug']))
    if decision.lower().startswith('needs a recording'):
        raise Need('the notes say the game needs a recording: ask the user for it (docs/RECORDING_CHECKLIST.md), then run the survey again')
    # GATE not OK is REPORTED, never a stop: the open calls go to <FOLDER>/survey/open_calls.json and into the notes; B1 decides
    items = open_calls(js, person=_person_rzx(ctx))
    with open(os.path.join(d, OPEN_FILE), 'w', encoding='utf-8') as f:
        json.dump({'gate': gate.group(1), 'levels': list(EVIDENCE), 'dispositions': list(DISPOSITIONS), 'sites': items}, f, indent=1)
    if ctx.get('preview'):
        return None
    rep, done = ctx.setdefault('report', []), []           # done: what a PASS shows instead (the notes hold the rest by then)
    if not _person_rzx(ctx):
        rep += machine_play_lines(ctx)
        done += machine_play_lines(ctx, passed=True)
    if items or _machine_used(ctx):
        low = [s for s in items if s['level'] != 'machine-played']
        tried = [re.sub(r'start\(s\) \([^)]*\)', 'start(s)', s['tried']).split('; ') for s in low]
        same = [p for p in tried[0] if all(p in t for t in tried[1:])] if len(tried) > 1 else []
        rep.append('OPEN CALLS (GATE %s; a report, not a stop): %d CALL site(s) to screen writers no person was seen running '
                   '(survey/%s): %d below machine-played, one `- Open call` line each below, and %d machine-played, counted on the '
                   'ONE `- Machine-played calls` line. Copy these lines into games/%s.md (Suitability and coverage); B1 gives each '
                   '`- Open call` its disposition (%s).%s'
                   % (gate.group(1), len(items), OPEN_FILE, len(low), len(items) - len(low), ctx['slug'], ' | '.join(DISPOSITIONS),
                      ' For all of them: %s.' % '; '.join(same) if same else ''))
        rep += ['- Open call %d -> %d (0x%04X -> 0x%04X): %s. %s%s. Disposition: not yet (stage B1)' % (
                s['site'], s['target'], s['site'], s['target'], s['level'], s['what'], ''.join('; ' + p for p in t if p not in same))
                for s, t in zip(low, tried)]
        if len(low) < len(items) or _machine_used(ctx):
            rep.append(_machine_count_line(ctx, items))
        if gate.group(1) != 'OK':
            rep.append('Stronger evidence is welcome, never required: a recording that reaches them (docs/RECORDING_CHECKLIST.md), '
                       'then `check --rzx FILE`.')
        done.append('OPEN CALLS (GATE %s): %d never seen running, each on its `- Open call` line in the notes (B1 gives each its '
                    'disposition); %d machine-played (survey/%s).' % (gate.group(1), len(low), len(items) - len(low), OPEN_FILE))
    risk = pace_risk(js)
    if risk:
        rep.append(risk)
        done.append(risk)
    ctx['pass_report'] = done
    return None


A0_TODO = ('the survey is done; what is left is the A0 notes, yours to write. Open games/%s.md: %s. '
           'Write the moving figures you saw in the preview, the GATE line, `Decision: suitable` (or not, and why) and the '
           'survey\'s routines, pacing and leads under Observations; then `check` again (free: no step runs again)')


def _a0_notes(ctx):
    _a0_fill(ctx)
    why = _notes_unfilled(ctx, S0_SECTIONS, limit=12)
    if why:
        later = len(placeholder_lines(_notes(ctx) or '')) - len(placeholder_lines(_notes(ctx) or '', S0_SECTIONS))
        return A0_TODO % (ctx['slug'], why[0].lower() + why[1:] + (
            '; %d more template line%s in the title and later sections are checked at stage close: fill them in the same edit'
            % (later, '' if later == 1 else 's') if later > 0 else ''))
    notes = _notes(ctx)
    if not _note_line(notes, 'Decision').lower().startswith('suitable'):
        return 'the Suitability section needs a line `Decision: suitable` (or `not suitable: why`, `needs a recording: what`)'
    if not _person_rzx(ctx) and _machine_report(ctx) is not None and not GAMEPLAY.match(_note_line(notes, 'Gameplay reached')):
        return ('the machine played (no recording of yours): games/%s.md needs a `- Gameplay reached:` line (MACHINE PLAY below '
                'says how)' % ctx['slug'])
    why = _open_named(ctx)
    if why:
        return why
    rest = _notes_unfilled(ctx)                             # stage_close --dry-run reads the whole file, not only the A0 sections
    if rest:
        return ('%s. The title and the later sections (Next session, Patch plan, Lessons, Friction, Technique use, Lesson use) '
                'are checked too at stage close: write what you know, else `not yet (stage 0)`, in place of each `<...>` '
                '(the angle brackets go too)' % rest)
    return _notes_form(ctx)


_a0_notes.notes = True                  # `check` says NOTES TO FILL for it, not FAIL: the runs are done


def _notes_form(ctx):
    """The notes' format problems as stage close will see them (tools/stage_close.py notes_problems), as a text test:
    nothing is run, so a wrong form costs no attempt and cannot park the game."""
    try:
        import stage_close
        bad = stage_close.notes_problems(ctx['slug'])
    except Exception:                                       # the stage close step itself reports what this could not read
        return None
    return ('notes form (%d): %s' % (len(bad), ' | '.join(b.strip()[:260] for b in bad[:3]))) if bad else None


def _a0_closed(ctx):
    notes = _notes(ctx) or ''
    return bool(re.search(r'(?m)^- \d{4}-\d\d-\d\d stage 0 \(', notes)) and _exists(ctx, 'docs/kb/games/%s.json' % ctx['slug'])


def _a1_plan(ctx, text=None):
    why = _notes_unfilled(ctx, S1_SECTIONS, text)
    if why:
        return why
    text = _notes(ctx) if text is None else text
    chosen = _note_line(text, 'Chosen')
    if not chosen:
        return 'the Patch plan needs a `Chosen:` line (card ids from `python tools/knowledge.py eligible <slug>`, or `none` and why)'
    if not any(blitter_reason(l) for l in text.splitlines()):
        return ('the Patch plan needs `- Blitter evaluation: used / not used because <why>`, decided before the hooks are built '
                '(docs/DDMA.md; `not evaluated`, `not yet` or a verdict with no reason is none)')
    picked = chosen.split('Rejected:')[0]
    if picked.strip().lower().startswith('none'):
        return None                                      # `none: why`: the reason is free text, not card ids
    known = {c['id'] for c in json.load(open(os.path.join(ROOT, 'docs', 'techniques', 'index.json'), encoding='utf-8'))}
    # card ids only: a dotted predicate id in the facts (`exec.game_reads_r true: ...`, the form `knowledge.py eligible`
    # prints) is evidence, not a card; a card id has a card kind's prefix (patch., detect., ...)
    kinds = {k.split('.')[0] for k in known}
    ids = {i for i in re.findall(r'(?<![\w.])[a-z]+\.[a-z0-9_-]+', picked) if i.split('.')[0] in kinds}
    bad = sorted(i for i in ids if i not in known)
    if bad:
        return 'Chosen: names no technique card: ' + ', '.join(bad)
    if not ids and not chosen.lower().startswith('none'):
        return 'Chosen: names no card id; write `none: <why no card fits>` if none does'
    return None


BLITTER = re.compile(r'\s*(?:[-*]\s*)?Blitter evaluation:\s*(.*)$')
BLITTER_VERDICT = re.compile(r'(?i)^\W*(?:not used|used|candidate|cpu|blitter|dma|ddma)\b\W*(?:because|for|as|since)?\b')


def blitter_reason(line):
    """A `Blitter evaluation:` line that is a decision with its reason: three or more words beside the verdict. The forms the
    finished notes have: `not used because ...`, `CPU: N bytes a frame ...`, `candidate: ...`, the measured numbers themselves."""
    m = BLITTER.match(line)
    said = m.group(1) if m else ''
    if not said or '<' in said or re.match(r'\W*' + NOT_DONE.pattern, said, re.I):
        return False
    return len(re.findall(r'\w+', BLITTER_VERDICT.sub('', said, count=1))) >= 3


ROLES = ('figure plotter', 'character printer', 'screen copier', 'attribute writer', 'rectangle filler', 'pixel plotter',
         'back buffer writer', 'erase', 'scroller', 'other')       # listed on docs/stages/A1.md step 2 (the selfcheck holds them equal)
ROUTINE_LINE = re.compile(r'^\s*[-*]\s*Routine\s+(0x[0-9A-Fa-f]{4}|\d{4,5})\s*:\s*([^.]+)\.\s*Evidence:\s*(0x[0-9A-Fa-f]{4}|\d{4,5})\s+(.+?)\s*$', re.M)


def _norm_op(text):
    return re.sub(r'[\s`]+', '', text.split(';')[0].split('  (')[0]).upper().replace('$', '0X').replace('#', '0X')


def _same_op(cited, real):
    """The cited instruction is the one at that address: spelling of numbers aside (hex or decimal, 0x / $ / #)."""
    def nums(t):
        return re.sub(r'0X([0-9A-F]+)|(?<![0-9A-Z])(\d+)', lambda m: str(int(m.group(1), 16) if m.group(1) else int(m.group(2))), t)
    return nums(_norm_op(cited)) == nums(_norm_op(real))


def snapshot_view(ctx):
    sys.path.insert(0, ROOT)
    from nexclash import simrun
    from skoolkit.snapshot import Snapshot
    return simrun, simrun.addr_view(Snapshot.get(ctx['run']['snapshot']))


def routine_problems(text, dis):
    """The design names what each routine it relies on IS, from the code and not from the survey's guess: every
    `- Routine ADDR: role. Evidence: ADDR instruction` line must cite an instruction that is really at that address
    and that touches memory (the write that shows the role). dis(addr) -> the instruction text there."""
    rows = ROUTINE_LINE.findall(text)
    if not rows:
        return ('the Patch plan needs a line per routine the design relies on: `- Routine 0xADDR: <%s>. Evidence: 0xADDR <the '
                'instruction there that writes the screen or attributes>` (read the code: `python tools/runner.py -d FOLDER dis ADDR`; '
                'the survey\'s roles are leads from code signatures; "unknown" there means none matched)' % ' | '.join(ROLES))
    for addr, role, at, cited in rows:
        if role.strip().lower() not in ROLES:
            return ('Routine %s: role "%s" is not one of: %s (rectangle filler: fills a block with one value, such as a clear; '
                    'pixel plotter: sets single pixels, such as a line or a particle; back buffer writer: draws into an off-screen '
                    'buffer that a screen copier shows later; erase: puts back what a figure covered; scroller: moves screen or '
                    'buffer contents)' % (addr, role.strip(), ', '.join(ROLES)))
        real = dis(int(at, 0))
        if not _same_op(cited, real):
            return ('Routine %s: the evidence says `%s` at %s, the snapshot holds `%s` there (the line ends with the instruction: '
                    'no words after it)' % (addr, cited.strip('` '), at, real))
        if not re.search(r'\((HL|DE|BC|I[XY][^)]*|0X[0-9A-F]+|\d+)\)|LDIR|LDDR|LDI|LDD|^RLD|^RRD|^PUSH', _norm_op(real)):
            return 'Routine %s: `%s` at %s touches no memory; cite the instruction that writes the screen or attributes (a CALL is never evidence: `dis` the routine it calls and cite its write)' % (addr, real, at)
    return None


def _a1_routines(ctx):
    if not ctx['run'].get('snapshot'):
        return None
    try:
        simrun, mem = snapshot_view(ctx)
    except Exception as e:                                   # a snapshot kind this reader cannot open: the test cannot run
        return None if isinstance(e, (ImportError, ValueError, OSError)) else str(e)
    return routine_problems(_notes(ctx) or '', lambda a: simrun.disasm(mem, a)[0])


def cmd_dis(a, stages):
    run = load(a.dir)
    if not run or not run.get('snapshot'):
        print('dis: no RUN.json with a snapshot in %s' % a.dir)
        return 2
    simrun, mem = snapshot_view({'run': run})
    try:
        lo, _, hi = a.addr.partition('-')
        addr, end = int(lo, 0), int(hi, 0) if hi else None
    except ValueError:
        print('dis: ADDR is an address (0x9938 or 39224) or a range LO-HI')
        return 2
    lines, left = [], a.count
    while (addr <= end) if end is not None else left > 0:
        op, n = simrun.disasm(mem, addr)
        lines.append('0x%04X  %-12s %s' % (addr, ''.join('%02X' % b for b in mem[addr:addr + n]), hex_operands(op)))
        addr, left = addr + n, left - 1
        if addr > 0xFFFF:
            break
    return _emit(a, lines)


TOOLS_TEXT = """## Tools you already have (free: they count no attempt). Do not write a disassembler, a snapshot reader or a caller search.
- `python tools/runner.py -d FOLDER dis ADDR [COUNT]` or `dis LO-HI [--out FILE]`: the snapshot's instructions.
- `python tools/runner.py -d FOLDER refs ADDR [--out FILE]`: every CALL, JP and 16-bit load or store of ADDR in the snapshot, each
  marked code ref / data read / data write / immediate / stack load / self-modifying operand (its callers, readers, writers).
- `python tools/runner.py -d FOLDER player [FRAME X,Y] [--keys]`: A1's `- Player figure:` line: frames to look at, then the box.
- `python nexclash.py scan SNAPSHOT --rzx RECORDING --range 0xLO-0xHI --writers`: which code writes a memory range in the
  recording (a figure routine that draws to a back buffer is found this way; the survey lists screen writers only).
- `python tools/runner.py -d FOLDER dryrun [--start KEYS] [--keys K,K] [--pass ADDR]`: the pace inputs in the simulator (B2's
  first step): the pass must run often after the start keys, on the original and FOLDER/out's build.
- `python tools/runner.py -d FOLDER back --to STAGE --reason WHY`: a stage passed wrongly (e.g. on a stale build): run it again.
- In your own Python: `from nexclash import simrun; from skoolkit.snapshot import Snapshot; mem = simrun.addr_view(Snapshot.get(PATH))`
  is the 64K memory as a list; `simrun.disasm(mem, addr)` -> (text, length)."""


def stage_lessons(stage, facts, rows, top=6):
    """The shared lessons tagged for this stage (`"stage": ["B1"]`) that the game's facts do not rule out, as one line each.
    The stage pages do not grow: what a stage needs to know beyond its steps is a lesson card, shown only where it applies."""
    ok = [x for x in rows if stage in (x.get('stage') or []) and x.get('status') != 'retired'
          and not any(k in facts and facts[k] != v for k, v in (x.get('facts') or {}).items())]
    # best first: most of its facts shown to hold for this game, then none left unmeasured (a general card beats one whose facts are
    # unknown), then written for fewer stages (more particular), then proven by a trial, owner rules and pitfalls before methods
    def rank(x):
        fx = x.get('facts') or {}
        hit = sum(facts.get(k) == v for k, v in fx.items())
        return (-hit, len(fx) - hit, len(x.get('stage') or []), x.get('level') != 'demonstrated',
                {'owner-rule': 0, 'pitfall': 1, 'failed-approach': 1}.get(x.get('kind'), 2), x.get('id', ''))
    ok.sort(key=rank)
    return ['- %s: %s  (`python tools/knowledge.py lessons --show %s`)' % (x.get('kind'), x.get('claim'), x.get('id')) for x in (ok if top is None else ok[:top])]


def _stage_lessons(stage, slug, top=6):
    rows, facts = [], {}
    for p in sorted(glob.glob(os.path.join(ROOT, 'docs', 'kb', 'lessons', '*.json'))):
        try:
            rows.append(json.load(open(p, encoding='utf-8')))
        except (OSError, ValueError):
            pass
    try:
        sys.path.insert(0, os.path.join(ROOT, 'tools'))
        import knowledge
        facts = knowledge.game_facts(json.load(open(os.path.join(ROOT, 'docs', 'kb', 'games', slug + '.json'), encoding='utf-8'))) or {}
    except Exception:
        facts = {}
    return stage_lessons(stage, facts, rows, top)


def hex_operands(op):
    """Numbers of three digits or more as 0xHEX: addresses read the same as in the notes and the survey."""
    return re.sub(r'(?<![0-9A-Za-z])(\d{3,5})(?![0-9A-Za-z])', lambda m: '0x%04X' % int(m.group(1)) if int(m.group(1)) > 255 else m.group(1), op)


def refs(mem, target, lo=0x4000, smc=()):
    """[(address, kind, text)] of every byte pattern in RAM that is an instruction naming `target` (nexclash.codescan.refs:
    CALL / JP, LD A,(nn) / LD (nn),A, LD HL / BC / DE / SP / IX / IY with (nn), LD SP,nn ...). smc: the survey's self-modifying
    census [[instruction, byte offset, writer, 'opcode' | 'operand'], ...]: a written target byte is listed with its writer. A
    pattern inside data is listed too: check a line with `dis` before relying on it."""
    from nexclash import codescan
    out = codescan.refs(mem, target, lo)
    for ins, off, by, *part in smc:
        if ins + off == target:
            part = part[0] if part else 'operand'
            out.append((ins, 'self-modifying ' + part, '%s byte %d of the instruction at 0x%04X, written in play by 0x%04X' % (
                part, off, ins, by)))
    return sorted(set(out))


def _emit(a, lines):
    if getattr(a, 'to', None) and re.fullmatch(r'(?i)0x[0-9a-f]{1,4}|\d[0-9a-f]{0,4}h?|\$[0-9a-f]{1,4}', a.to.strip()):   # A184
        print('--out %s: that is an address, not a file. --out / --to name the FILE the lines go to; an end address goes in '
              'ADDR as LO-HI (`dis 0x8000-0x8040`). Nothing written.' % a.to)
        return 2
    if getattr(a, 'to', None):
        open(a.to, 'w', encoding='utf-8').write('\n'.join(lines) + '\n')
        print('%d lines -> %s' % (len(lines), a.to))
    else:
        print('\n'.join(lines))
    return 0


def cmd_refs(a, stages):
    run = load(a.dir)
    if not run or not run.get('snapshot'):
        print('refs: no RUN.json with a snapshot in %s' % a.dir)
        return 2
    _, mem = snapshot_view({'run': run})
    try:
        smc = (json.load(open(os.path.join(a.dir, 'survey', 'survey.json'), encoding='utf-8')).get('code') or {}).get('self_modifying') or ()
    except (OSError, ValueError):
        smc = ()
    got = refs(mem, int(a.addr, 0), smc=smc)
    return _emit(a, ['0x%04X  %-22s %s' % x for x in got] or
                 ['no CALL, JP or 16-bit load or store of 0x%04X (it may be reached by a table, a computed jump or (HL))' % int(a.addr, 0)])


# Words that say the answer did not come from the user: chosen by the assistant, a standing instruction, silence (trials 2026-12).
# The bare word "assistant" is not one of them: a user may name their assistant in a real answer (T15). Nor is "keep going"
# inside a real answer ("yes, defaults, keep going"); only an answer that is nothing but "keep going" is refused (T16 review).
NOT_USER = re.compile(r"(?i)\b((?:chosen|decided|picked|answered) by (?:me|the agent|(?:the |an |my )?assistant)|"
                      r"assistant(?:'s)? (?:chose|decided|picked|choice)|standing instruction|did(?: not|n't) object|"
                      r"on (?:the user's|their|his|her) behalf|no (?:answer|reply) (?:came|yet))\b")
ONLY_KEEP_GOING = re.compile(r"(?i)^\d{4}-\d\d-\d\d\b[\W_]*(?:(?:the )?user (?:said|says|wrote)\b[\W_]*)?(keep going)[\W_]*$")


def not_user(ans):
    """The words that show an answer line is not the user's answer, or None."""
    m = NOT_USER.search(ans) or ONLY_KEEP_GOING.match(ans)
    return m and m.group(1)


def approved_ok(ans):
    """An answer, not a note that none came yet: it starts with the date it was given (YYYY-MM-DD), then the user's words."""
    return bool(re.match(r'\d{4}-\d\d-\d\d\b\W+\S', ans)) and not PLACEHOLDER.search(ans) and not not_user(ans)


def _player_source(ctx, keys=False):
    """Where the player sheet's frames come from: the run's recording, A0's own, or (none, or keys) the snapshot played with the start
    keys and moves the pace report and the look use. -> (path or key schedule, None) or (None, why)."""
    from nexclash import playersheet
    if not ctx['run'].get('snapshot'):
        return None, 'the run has no snapshot'
    for p in () if keys else (ctx['run'].get('rzx'), _machine_rzx(ctx)):
        if p and os.path.isfile(p):
            return p, None
    start, moves, _ = _pace_inputs(ctx)
    if not _note_line(_notes(ctx) or '', 'Pace keys'):
        moves = str(_discover(ctx).get('inputs', ''))
    got, why = playersheet.schedule(start, moves)
    return got, why if got is None else None


def cmd_player(a, stages):
    """The player's figure for A1: frames to look at, or (FRAME X,Y) its box as the notes line."""
    from nexclash import playersheet
    run = load(a.dir)
    if not run or not run.get('snapshot'):
        print('player: no RUN.json with a snapshot in %s' % a.dir)
        return 2
    ctx = {'slug': run.get('game'), 'run': run, 'rundir': a.dir}
    source, why = _player_source(ctx, a.keys)
    if source is None:
        print('player: no recording, and %s. Write `%s not told: <why>`: the colour is asked in words' % (why, playersheet.NOTE_KEY))
        return 1
    keys = isinstance(source, list)
    if a.frame is None or not a.point:
        out = os.path.join(a.dir, 'design', playersheet.FRAMES)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        frames = playersheet.frames_sheet(run['snapshot'], source, out)
        print('%s: frames %s (%s)' % (out, ', '.join(map(str, frames)), 'the start keys, then the moves in turn' if keys else source))
        print('Find the figure the keys move, clear of others; then `player FRAME X,Y`, a point on its middle (the view scrolls under him: '
              'a frame where he has a plain part of it behind him)%s' % (', with --keys' if a.keys else
              '' if keys else '. Not in play, or never clear: `player --keys` plays the start keys and moves instead'))
        return 0
    try:
        at = tuple(int(v) for v in a.point.split(','))
        at[1]
    except (ValueError, IndexError):
        print('player: the point is X,Y on the frame\'s pixel scale')
        return 2
    scr, others = playersheet.screens(run['snapshot'], source, a.frame)
    box, why = playersheet.locate(scr, others, at) if scr else (None, 'no such frame')
    print(playersheet.line(a.frame, box, keys) if box else 'player: no box, %s; try another frame' % why)
    return 0 if box else 1


def _player_sheet(ctx):
    """A1: the picture for the player's colour (nexclash/playersheet.py), FOLDER/design/player_colours.png. Never a stop: with no
    sheet the report says why and the colour is asked in words."""
    if ctx.get('preview'):
        return None
    from nexclash import playersheet
    if bulkmode.no_sprite_route(_notes(ctx) or ''):
        ctx['player_sheet'] = ''
        ctx.setdefault('report', []).append('PLAYER COLOUR SHEET: none needed: this route converts no figure, so no colour is asked')
        return None
    try:
        png, why = playersheet.make(_notes(ctx) or '', ctx['run'].get('snapshot'), lambda k: _player_source(ctx, k), os.path.join(ctx['rundir'], 'design'))
    except Exception as e:      # noqa: BLE001 - a sketch for a question: said, never a fail
        png, why = None, '%s: %s' % (type(e).__name__, e)
    ctx['player_sheet'] = png or ''
    ctx.setdefault('report', []).append('PLAYER COLOUR SHEET: %s' % (png or 'none, %s; %s' % (
        why, 'nobody is asked: the standing answers\' `Player colour:`, else the notes\' own' if ctx['run'].get('mode') == 'bulk' else
        'ask the colour in words')))
    return None


def _design_check(ctx):
    """A1: the design as data (FOLDER/design/design.json) through the quick steps of nexclash/designcheck.py. A run started before the
    step existed has no such file: its report says so and nothing stops."""
    if ctx.get('preview'):
        return None
    say = ctx.setdefault('report', []).append
    if not ctx['run'].get('design_file') or bulkmode.no_sprite_route(_notes(ctx) or ''):
        say('DESIGN CHECK: not asked for: %s' % ('this route converts no figure' if ctx['run'].get('design_file') else 'the run began before the step'))
        return None
    from nexclash import designcheck
    why = designcheck.stage(ctx['rundir'], _notes(ctx) or '', [r for r in [ctx['run'].get('rzx')] if r], lambda t: say('DESIGN CHECK: ' + t),
                            ctx['run'].get('snapshot'), str(ctx['run'].get('started') or ''))
    if why:
        raise Need('design check: ' + why)
    return None


FINDINGS_STEP = 'findings: %s (python -m nexclash.loopcheck findings; docs/DESIGN_CHECK.md "Findings")'


def _findings(ctx, gate):
    """B1: no finding of the design (or of the game's own file, a rework) is without an answer, and somebody wrote down that he looked (a run begun
    since the step). B2: the design's findings are in docs/kb/findings/<slug>.json, each with its class and cause."""
    from nexclash import findings
    if ctx.get('preview'):
        return None
    own, mine = os.path.join(ctx['rundir'], 'design', 'findings.json'), os.path.join(ROOT, findings.DIR, ctx['slug'] + '.json')
    asked = bool(ctx['run'].get('findings')) and not bulkmode.no_sprite_route(_notes(ctx) or '')
    if gate == 'build':
        return findings.gate(own, gate, looked=asked) or findings.gate(mine, gate, looked=False)
    if findings.missing(own, mine):
        return 'the design\'s findings are not in the game\'s own file: `python -m nexclash.loopcheck findings take %s %s`' % (ctx['slug'], own)
    return findings.gate(mine, gate, looked=False)


def _player_colour_answered(ctx, ans):
    """The player's colour in the user's answer and in the notes are the same; no word about it keeps the notes' default."""
    from nexclash import playercolour, playersheet
    sheet = playersheet.offered(os.path.join(ctx['rundir'], 'design'))
    pick, odd = playercolour.asked(ans, sheet), playercolour.unclear(ans, sheet)
    if odd:
        raise Need('the answer\'s words on the player\'s colour ("%s") name no one colour, do not say whose it is, or may mean a numbered '
                   'default: ask which is meant (`player yellow`; `player colour 3` is the sheet\'s number 3, `change 3` is default 3)' % odd)
    got = playercolour.setting(_notes(ctx) or '')[0]
    if pick and playercolour.wanted(got) != pick:
        raise Need('the answer picks %s for the player: write `%s chosen ink %d, bright %d: <who>, YYYY-MM-DD, "<their words>"` in the Patch plan'
                   % ((playercolour.name(pick), playercolour.NOTE_KEY) + pick))
    if not pick and isinstance(got, tuple) and got[0] == 'chosen':
        raise Need('the notes have a chosen player colour, but the `Approved:` line picks none: copy their words on it there if they gave any '
                   '(`player colour ...`), else the player has the original\'s own colour, dark white where it has none')


def _a1_approved(ctx):
    """The design question is the user's: nothing passes until their answer is in the notes."""
    ans = _note_line(_notes(ctx) or '', 'Approved')
    where = 'docs/stages/ALPHA.md "A1"' if _is_alpha(ctx['run']) else 'docs/stages/A1.md step 3'
    bad = not_user(ans)
    if bad:
        raise Need('the `Approved:` line says "%s": that is not the user\'s answer to the design question. Send them the question '
                   '(%s) and wait; silence, "keep going" or a standing instruction is no answer. Then write '
                   '`- Approved: YYYY-MM-DD, <their words>`. Never decide it yourself' % (bad, where))
    if not approved_ok(ans):
        raise Need('the ONE design question is the user\'s (%s): send it, then write `- Approved: YYYY-MM-DD, <their words>` '
                   'in the Patch plan of games/%s.md. Never decide it yourself%s' % (where, ctx['slug'], '. Show them %s with it' % ctx['player_sheet']
                                                                                      if ctx.get('player_sheet') else ''))
    if not _is_alpha(ctx['run']):                    # an alpha's one question holds its colours; no sheet was shown
        _player_colour_answered(ctx, ans)
    return None


# --- bulk mode (tools/bulkmode.py, docs/BULK.md): the owner's standing answers stand in for A1's and B2's stops ---
import bulkmode  # noqa: E402


def _bulk(ctx):
    """The run's standing answers in bulk mode (re-read and checked against the sha256 recorded by `mode`), None in single."""
    run = ctx.get('run') or {}
    if run.get('mode') != 'bulk':
        return None
    rec = run.get('answers') or {}
    if ctx.get('preview'):
        return rec
    ans, why = bulkmode.read_answers(rec.get('path') or '', approved_ok)
    if why:
        raise Need('bulk mode: the standing answers: %s. The owner writes or fixes the file; then `%s`' % (
            why, command(ctx['rundir'], 'mode bulk --answers FILE')))
    if ans['sha256'] != rec.get('sha256') and not not_user(ans['words']):   # the owner's own file, changed: recorded again (A177)
        run['answers'] = {k: ans[k] for k in ('path', 'sha256', 'date', 'words', 'pace')}
        save(ctx['rundir'], run)
        ctx.setdefault('report', []).append('BULK: %s changed (sha256 %s, now %s): the owner\'s new words of %s recorded for this run'
                                            % (rec.get('path'), rec.get('sha256', '')[:12], ans['sha256'][:12], ans['date']))
        return ans
    if ans['sha256'] != rec.get('sha256'):
        raise Need('bulk mode: %s changed since `mode bulk` recorded it (sha256 %s, now %s): run `%s` again so the run records the words '
                   'it used' % (rec['path'], rec.get('sha256', '')[:12], ans['sha256'][:12],
                                command(ctx['rundir'], 'mode bulk --answers ' + shown(rec['path']))))
    return ans


def _write_notes(ctx, text):
    """games/<slug>.md rewritten by the runner (bulk records, and A0's recording proof or drop), keeping the file's line endings."""
    try:
        crlf = b'\r\n' in open(_notes_file(ctx), 'rb').read()
    except OSError:
        crlf = False
    with open(_notes_file(ctx), 'w', encoding='utf-8', newline='') as f:
        f.write(text.replace('\r\n', '\n').replace('\n', '\r\n') if crlf else text)


def _add_questions(rundir, slug, stage, questions):
    """Append the open questions to FOLDER/QUESTIONS.md; the same questions as the last entry are not written twice."""
    path, body = os.path.join(rundir, 'QUESTIONS.md'), '\n'.join('- ' + q for q in questions)
    try:
        last = ('\n' + open(path, encoding='utf-8').read()).rstrip().rsplit('\n## ', 1)[-1]
    except OSError:
        last = ''
    if last.startswith('%s %s (' % (slug, stage)) and last.split('\n', 1)[-1].strip() == body.strip():
        return
    with open(path, 'a', encoding='utf-8') as f:
        f.write('## %s %s (%s)\n%s\n\n' % (slug, stage, now(), body))


def _park_question(ctx, questions, rescan=False):
    """Write the open questions to FOLDER/QUESTIONS.md and park (exit 4). rescan: the park came from the notes' words
    (bulkmode.questions), so `check` scans them again first: reworded notes clear it with no unpark (A176)."""
    _add_questions(ctx['rundir'], ctx['slug'], ctx['stage'], questions)
    e = Park('; '.join(questions))
    e.rescan = rescan
    raise e


OLD_PACE_PARK = re.compile(r'pace ratio (\d+\.\d+) below the (?:threshold|minimum)')


def old_pace_park(parked):
    """A191: the pace of a park raised for a slow build (before bulk made it a fix), else None."""
    m = OLD_PACE_PARK.search(parked or '')
    return float(m.group(1)) if m else None


def keep_gaps(run, passed=None):
    """RUN.json `gaps_after_a1`: the notes' `- Default N: not covered` lines written after A1 passed (B2's defaults step asks for
    them), so an A1 that runs again does not park on them. passed: A1 passed in this run; None (a new runner folder): the
    notes hold A1's bulk record. A line written later, at A1 itself, is no such line: it parks."""
    try:
        notes = open(os.path.join(ROOT, 'games', '%s.md' % run['game']), encoding='utf-8').read()
    except OSError:
        return
    if passed if passed is not None else bulkmode.RECORD in notes:
        run['gaps_after_a1'] = sorted(set(run.get('gaps_after_a1') or ()) | bulkmode.gap_lines(notes))


def _a1_questions(ctx, notes):
    return bulkmode.questions(notes, _bulk(ctx), ctx['run'].get('gaps_after_a1') or ())


def _rescan_clears(ctx):
    """A bulk A1 question park from the notes' words: True when the notes, scanned again, raise no question now."""
    try:
        qs, why = _a1_questions(ctx, _notes(ctx) or '')
    except (Need, OSError, ValueError):
        return False
    return not why and not qs


def _a1_bulk_plan(ctx):
    """Bulk A1: the Patch plan test, with the template's `- Approved: <...>` line left for the runner to fill."""
    text = re.sub(r'(?m)^\s*[-*]\s*Approved:\s*<.*$\n?', '', _notes(ctx) or '') if _notes(ctx) is not None else None
    return _a1_plan(ctx, text)


def _a1_standing(ctx):
    """Bulk A1: the user's own `Approved:` line still wins; else the standing answers cover every question the design raises
    (bulkmode.questions) and the runner records `- Approved by standing answers of DATE (sha256 ...)`, or the game parks."""
    if ctx.get('preview'):
        return None
    notes = _notes(ctx) or ''
    if approved_ok(_note_line(notes, 'Approved')):
        return None
    ans = _bulk(ctx)
    qs, why = _a1_questions(ctx, notes)
    if why:
        return why
    if qs:
        _park_question(ctx, qs, rescan=True)
    for g in sorted(bulkmode.gap_lines(notes) & set(ctx['run'].get('gaps_after_a1') or ())):
        ctx.setdefault('report', []).append('BULK: default %s: not covered, written after A1 passed: no question here, it goes into the hand-in' % g[:200])
    from nexclash import playersheet
    notes, said = bulkmode.put_player_colour(notes, ans, playersheet.offered(os.path.join(ctx['rundir'], 'design')))
    if said:
        ctx.setdefault('report', []).append('BULK: ' + said)
    _write_notes(ctx, bulkmode.put_record(notes, ans))
    ctx['run']['approved_by'] = {'answers': ans['date'], 'sha256': ans['sha256'], 'time': now()}
    save(ctx['rundir'], ctx['run'])
    ctx.setdefault('report', []).append('BULK: approved by standing answers of %s (sha256 %s); recorded in games/%s.md'
                                        % (ans['date'], ans['sha256'], ctx['slug']))
    return None


def look_owed(text):
    """The notes mark the look as owed (bulk B2) and hold no dated `- Look:` answer of the owner: no hand-in, no merge."""
    return bulkmode.look_owed(text, approved_ok)


def owner_look_state(notes, run):
    """-> ('none' | 'ok' | 'failed' | 'ask', the owner's Look text). 'ask': the text has no verdict (bulkmode.look_verdict). A failing
    look already sent back to B2 (RUN.json `owner_look_used`) is 'none': the owner looks again at the new build."""
    look = bulkmode.last_look(notes, approved_ok)
    if not look or look in ((run or {}).get('owner_look_used') or []):
        return 'none', look
    return {'pass': 'ok', 'fail': 'failed', None: 'ask'}[bulkmode.look_verdict(look)], look


def _owner_gate(folder, run, stages):
    """Bulk B3 (the optional upgrade past a beta release) starts only after the owner's own look: A0-B2 run on their own with
    the agent-judged look; B3 waits.
    -> None (go on), or (exit status, text). No look, or one with no verdict: WAITING (not a park, not a fail, no attempt; an orchestrator moves on).
    A failing look: back to B2 with the owner's words as the reason (journaled), then B2 runs again. Single mode has only
    that half: B2 asked for the look already, but the user may write a failing one before the hand-in."""
    if run.get('stage') != 'B3' or run.get('parked'):
        return None
    try:
        notes = open(os.path.join(ROOT, 'games', run['game'] + '.md'), encoding='utf-8').read()
    except OSError:
        notes = ''
    state, look = owner_look_state(notes, run)
    if run.get('mode') != 'bulk':
        look = _note_line(notes, 'Look')
        state = {'fail': 'failed', None: 'ask'}.get(bulkmode.look_verdict(look), 'ok') if approved_ok(look) else 'ok'
        if state == 'ask':
            journal(folder, run, 'check', 2, line='the look has no verdict', stage='B3', attempt=0, result='NEEDS HUMAN')
            return 2, 'NEEDS HUMAN B3: ' + bulkmode.no_verdict(look)
    if state == 'ok':
        return None
    if state == 'failed':
        with contextlib.redirect_stdout(io.StringIO()) as so:
            code = cmd_back(argparse.Namespace(dir=folder, to='B2', reason='the owner\'s look failed: %s' % look), stages)
        if code == 0:
            run.clear()
            run.update(load(folder))
            run.setdefault('owner_look_used', []).append(look)
            save(folder, run)
        return 1, 'BACK to B2: the owner\'s look failed ("%s"); B2 runs again with their words as the reason (no attempt counted). %s' % (
            look, so.getvalue().strip())
    pics = sorted(glob.glob(os.path.join(folder, 'look', '*_flip.gif'))) or [os.path.join(folder, 'look')]
    journal(folder, run, 'wait', WAITING, line='waiting for the owner\'s look', stage='B3', attempt=0, result='WAITING')
    return WAITING, ('WAITING B3: waiting for the owner\'s look: %s. B2 passed on the agent-judged look (a beta release needs no '
                     'more); B3, the optional upgrade to the full-recording proof, starts when games/%s.md '
                     'has their %s line (`fail:` sends the run back to B2). Not a park, not a fail, no attempt: move on to another '
                     'game. %s.' % (', '.join(pics), run['game'], bulkmode.LOOK_FORM,
                                    bulkmode.no_verdict(look) if state == 'ask' else bulkmode.LOOK_ASK))


def _look_owed_gate(ctx):
    if ctx.get('preview'):
        return None
    if look_owed(_notes(ctx) or ''):
        raise Need('look owed: B2 passed on the automatic picture checks of a bulk run; nothing is handed in or stamped before the '
                   'owner looks. Show them %s (or a `batch-report` gallery); write their answer as %s '
                   'in games/%s.md. %s' % (os.path.join(ctx['rundir'], 'look'), bulkmode.LOOK_FORM, ctx['slug'], bulkmode.LOOK_ASK))
    return None


LOOK_OWED_STEP = 'no look owed: a bulk game\'s B2 look needs the owner\'s passing `- Look:` line before the hand-in or stamp (exit 2 until then)'


def _a1_branch(ctx):
    if not os.path.isdir(os.path.join(ROOT, '.git')):
        return None                                      # a release zip, not a clone: nothing to branch
    r = _git('rev-parse', '--abbrev-ref', 'HEAD')
    want = 'add-%s' % ctx['slug']
    now = r.stdout.strip()                               # a later version's branch may say more: add-<slug>-1.2 (tools/stoplog.py reads it so too)
    if r.returncode != 0 or not (now == want or now.startswith(want + '-')):
        return 'not on branch %s (now %s): `git switch -c %s`; commits stay local, no push or fork without the user\'s yes' % (
            want, now or 'unknown', want)
    return None


def _exists(ctx, path):
    return os.path.exists(os.path.join(ROOT, path))


def _b1_files(ctx):
    s = ctx['slug']
    owner, why = engine_owner(s, _notes(ctx))
    if why:
        return why
    for p in ('docs/sites/%s.json' % s, 'asm/%s_hooks.asm' % (owner or s), 'docs/profiles/%s.json' % s, 'nexclash/%s.py' % s):
        if not _exists(ctx, p):
            return 'missing file: ' + p + ('' if owner or '/%s_hooks' % s not in p else
                                            ' (on another game\'s engine and hooks: the notes say `- %s: <that game>: <evidence>`)' % ENGINE_OF)
    if _exists(ctx, 'docs/sites/%s.json.planned' % s):
        return 'docs/sites/%s.json.planned still exists: rename it to the final sites table' % s
    try:
        with open(os.path.join(ROOT, 'docs/sites/%s.json' % s), encoding='utf-8') as f:
            table = json.load(f)
            clash = site_name_clash([x.get('name', '') for x in table.get('sites', [])],
                                    os.path.exists(os.path.join(ROOT, 'docs', 'records', s + '.json')))
            if clash:
                return ('site names %s and %s: one is the start of the other, which breaks the assembler defines; rename one: '
                        '`python -m nexclash.sites unclash %s`' % (clash + (s,)))
            banks = _bank_problems(ctx, table)
            if banks:
                return banks
            if table.get('register') is True:
                return None                     # registered by its sites table: no row, no detector (footprint.py)
    except (OSError, ValueError, AttributeError):
        pass
    eng = open(os.path.join(ROOT, 'nexclash/engines.py'), encoding='utf-8').read()
    det = open(os.path.join(ROOT, 'nexclash/detectors.py'), encoding='utf-8').read()
    if not re.search(r"['\"]%s['\"]" % re.escape(s), eng):
        return 'no registry row for %s in nexclash/engines.py (a new game: "register": true in its sites table instead)' % s
    if not re.search(r'def is_%s\(' % re.escape(s), det):
        return 'no is_%s in nexclash/detectors.py' % s
    return None


def _bank_problems(ctx, table):
    """128K (A17): every 0xC000+ code or data site of the sites table names its bank (a fail); profile addresses there that
    name none (signature, sites rows: write bankN:0xADDR) are a report line."""
    sys.path.insert(0, ROOT)
    from nexclash import bank128
    if table.get('machine') != '128K':
        return None
    rows = [('site ' + x.get('name', '?'), x.get('addr'), x.get('bank')) for x in table.get('sites', [])
            if x.get('kind', 'code') in ('code', 'data')]
    rows = [(w, int(str(a), 0), b) for w, a, b in rows if a is not None]
    bad = bank128.addr_problems(rows, '128K')
    if bad:
        return 'docs/sites/%s.json: %s' % (ctx['slug'], bad[0])
    try:
        prof = json.load(open(os.path.join(ROOT, 'docs', 'profiles', '%s.json' % ctx['slug']), encoding='utf-8'))
    except (OSError, ValueError):
        prof = {}
    named = {(int(str(x['addr']), 0), int(x['bank'])) for x in table.get('sites', []) if x.get('bank') is not None and x.get('addr') is not None}
    warn = bank128.addr_problems([(w, a, b) for w, a, b in bank128.profile_entries(prof if isinstance(prof, dict) else {})
                                  if not any(n[0] == a for n in named)], '128K')
    ctx.setdefault('report', []).extend('  banks: docs/profiles/%s.json %s' % (ctx['slug'], w) for w in warn[:6])
    return None


def manifest_diff(root=None):
    """A release zip has no git history: -> (rows, added) as branch_diff gives them, from the MD5s in its MANIFEST.json.
    A file that is new or differs counts as changed, a listed file that is gone as removed; a changed registry file
    cannot be shown to have only grown, so it carries a removed line and fails (a new engine registers by its sites table).
    None when there is no MANIFEST.json."""
    import hashlib
    root = root or ROOT
    try:
        man = json.load(open(os.path.join(root, 'MANIFEST.json'), encoding='utf-8'))['files']
    except (OSError, ValueError, KeyError):
        return None
    rows, seen = [], set()
    for d, dirs, files in os.walk(root):
        dirs[:] = [x for x in dirs if x not in ('__pycache__', '.git', '.venv', 'venv', '.ruff_cache', '.pytest_cache')]
        for f in files:
            p = os.path.relpath(os.path.join(d, f), root).replace(os.sep, '/')
            if p == 'MANIFEST.json' or p.endswith('.pyc'):
                continue
            seen.add(p)
            if p not in man:
                rows.append((p, 1, 0))
            else:
                with open(os.path.join(d, f), 'rb') as fh:
                    if hashlib.md5(fh.read()).hexdigest() != man[p]:
                        rows.append((p, 1, 1))
    rows += [(p, 0, 1) for p in man if p not in seen and p != 'MANIFEST.json']
    return sorted(rows), {}


def engine_accepts(slug, path, find=None):
    """B1, before the counted build: does the game's own engine accept the runner's snapshot (engines.find, as `auto` picks it)?
    -> None, or the line saying it does not. A snapshot this reader cannot open is left to the build step."""
    try:
        from skoolkit.snapshot import Snapshot
        if find is None:
            sys.path.insert(0, ROOT)
            from nexclash.engines import find
        mod = find(Snapshot.get(path))
    except Exception:                                       # noqa: BLE001 - the build step reports what this could not read
        return None
    got = mod.__name__.rsplit('.', 1)[-1] if mod is not None else None
    if got == slug or (got or '').startswith(slug + '_'):
        return None
    return ('your engine does not accept the runner\'s snapshot %s (`auto` would pick %s): the build below would fail and count '
            'an attempt. Make is_%s / the sites table accept this file (a .sna and a .z80 of one game differ in header and paged '
            'banks), or give the snapshot the engine was written for: `check --snapshot FILE`' % (
                os.path.basename(path), 'engine %s' % got if got else 'no engine, the generic path', slug))


def _b1_accepts(ctx):
    return engine_accepts(ctx['slug'], ctx['run']['snapshot'])


PAINT_STEP = ('your engine has the paint names of docs/ENGINE_CONTRACT.md "REQUIRED, painting", which CI asks of every new engine (a file '
              'test, before the long runs; an engine that converts no figure: `NO_SPRITES = True` and `scenery_map` only)')


def _b1_paint(ctx, contract=None):
    """The paint names of the contract (tools/doccheck.py paint_contract: one definition), asked before the build and the replays:
    seen, B1 and B2 passed and the last check before the push failed. No attempt counted."""
    if contract is None:
        import doccheck
        contract = doccheck.paint_contract
        legacy = json.load(open(os.path.join(ROOT, doccheck.PAINT_LEGACY), encoding='utf-8'))['engines']
        fail, warn = contract([ctx['slug']], legacy={ctx['slug']} & set(legacy))
    else:
        fail, warn = contract([ctx['slug']])
    ctx.setdefault('report', []).extend('PAINT: %s: %s' % (t, '; '.join(ls)) for t, ls in warn.items())
    bad = [l for t, ls in fail.items() if 'must be paintable' in t for l in ls]
    if not bad:
        return None
    return ('the engine is not paintable yet, and CI fails a new engine that is not: %s. A sprite engine: `RECOLOUR`, `recolour`, `COLOURS`, '
            '`colour_identity` and `scenery_map` (docs/ENGINE_CONTRACT.md). An engine that converts no figure (no sprites): `NO_SPRITES = True` '
            'and `scenery_map = scenerypaint.ula_map` (`from . import scenerypaint`) are all it needs' % '; '.join(bad))


def _shared_engine(ctx):
    owner, why = engine_owner(ctx['slug'], _notes(ctx))
    return '' if why else owner


def _engine_proof(ctx, rows):
    """A shared engine this branch changed is verified with its own game too -> the fault, or None"""
    owner = _shared_engine(ctx)
    late = engine_unproven(owner, [r[0] for r in rows if os.path.isfile(os.path.join(ROOT, *r[0].split('/')))]) if owner else []
    return ('the shared engine changed since %s was verified (%s): both games need the proof: `%s selftest.py --game %s --verify --stamp`' % (
        owner, ', '.join(late[:4]), PY, owner)) if late else None


def _b1_own(ctx):
    if not os.path.isdir(os.path.join(ROOT, '.git')):       # a release zip, not a clone: compare with its MANIFEST.json
        got = manifest_diff()
        if got is None:
            return 'no git history and no MANIFEST.json: the own-files test needs one of them'
        bad = foreign_files(ctx['slug'], *got, lesson_texts(got[0]), views=True, owner=_shared_engine(ctx))
        return _engine_proof(ctx, got[0]) or ('files outside the game differ from the release (MANIFEST.json): ' + '; '.join(bad[:5])) if bad else None
    base, rows, added = branch_diff()
    if base is None:
        return 'no merge base with %s (git fetch first)' % ' or '.join(base_refs())
    bad = foreign_files(ctx['slug'], rows, added, lesson_texts(rows, base), views=True, owner=_shared_engine(ctx))
    return _engine_proof(ctx, rows) or ('branch touches files outside the game: ' + '; '.join(bad[:5])) if bad else None


NOT_DONE = re.compile(r'not (evaluated|yet|taken|measured)', re.I)


def site_name_clash(names, finished=False):
    """nexclash/sitetable.name_clash: one rule, also run by `python -m nexclash.sites check`."""
    sys.path.insert(0, ROOT)
    from nexclash import sitetable
    return sitetable.name_clash(names, finished)


def own_rule_lines(text, slug):
    """Lines of `selftest.py --rules` output that name this game's own files."""
    return [l.strip() for l in text.splitlines() if slug in l and 'WARNING' not in l]


def _own_rules(ctx):
    """The rules B3 checks, on the game's own files, while the engine is being written (a fix at B3 voids the verify stamp)."""
    r = subprocess.run([sys.executable, 'selftest.py', '--rules'], cwd=ROOT, capture_output=True, text=True)
    mine = own_rule_lines(r.stdout + r.stderr, ctx['slug']) if r.returncode else []
    if mine:
        return '`python selftest.py --rules` names %d line(s) of your files, e.g. %s' % (len(mine), mine[0][:160])
    return None


def _b2_notes(ctx):
    p = os.path.join(ROOT, 'games/%s.md' % ctx['slug'])
    if not os.path.exists(p):
        return 'missing games/%s.md' % ctx['slug']
    lines = [l for l in open(p, encoding='utf-8').read().splitlines() if 'Blitter evaluation:' in l]
    good = [l for l in lines if not NOT_DONE.search(l) and '<' not in l and re.search(r'\d', l.split('Blitter evaluation:', 1)[1])]
    if not good:
        return 'notes have no `Blitter evaluation:` line with measured numbers (no `not evaluated`, `not yet`, `not taken` or `not measured`; no template text)'
    return None


def _b2_record(ctx):
    """The record is what a verify run reads: without a verify recipe `--verify` only rebuilds and still ends SELFTEST PASSED."""
    p = os.path.join(ROOT, 'docs', 'records', '%s.json' % ctx['slug'])
    try:
        rec = json.load(open(p, encoding='utf-8'))
    except (OSError, ValueError):
        return 'no readable docs/records/%s.json (python tools/mkrecord.py SPEC.json REFERENCE_DIR)' % ctx['slug']
    if not rec.get('verify'):
        return 'docs/records/%s.json has no `verify` recipe: --verify would only rebuild and still print SELFTEST PASSED (add it to the SPEC)' % ctx['slug']
    return None


CARD_BUDGET_STEP = 'technique cards keep their 600-word budget (a card edit of this stage is caught here, not at B3)'
VIEWS_STEP = ('the generated views (STATUS.md, GAMES.md, docs/VERIFICATION.md, docs/profiles/verified.json) match the records: a file '
              'test before the counted runs, so stale views are refused here and spend no attempt (the runner never writes them)')


def _views_fresh(ctx, check=None):
    """None when `records views --check` finds nothing out of date, else the refusal line (a file test: not counted). The
    runner refuses rather than regenerating: its file tests write nothing in the checkout, and the views are the
    records' own output (mkrecord.py --views or `records views` makes them). check: a planted views(check=True)."""
    if check is None:
        sys.path.insert(0, ROOT)
        from nexclash import records
        check = lambda: records.views(check=True)           # noqa: E731
    stale = check()
    if not stale:
        return None
    return ('%s out of date with the records (a selftest run would fail on them): run `%s -m nexclash.records views`, then '
            'check again' % (', '.join(x.replace(os.sep, '/') for x in stale), PY))


def _card_budget(ctx, cards=None):
    """B1 / B2: a lesson row added to a card can push it over its size budget unseen until B3's doccheck."""
    import techindex
    over = techindex.over_budget(cards)
    if over:
        return '%s; shorten the card or put the lesson in a kb entry (docs/kb/lessons), never raise the budget' % '; '.join(over[:3])
    return None


def _no_stray(ctx):
    """RESUME.md in the checkout fails the own-files scan and stops `contribute`: it lives in the runner folder."""
    if _exists(ctx, 'RESUME.md'):
        return 'RESUME.md is in the checkout: move it to the runner folder (%s)' % os.path.join(ctx['rundir'], 'RESUME.md')
    return None


def _drop_zip(ctx):
    for z in (_zip_path(ctx), _zip2_path(ctx)):
        if os.path.exists(z):
            os.remove(z)
    return None


def _zip_path(ctx):
    return os.path.join(ctx['rundir'], 'nexclash_contribution_%s.zip' % ctx['slug'])


def _zip2_path(ctx):
    return _zip_path(ctx)[:-4] + '_reference.zip'


def _zip_ok(ctx):
    for z, what in ((_zip_path(ctx), 'toolkit zip'), (_zip2_path(ctx), 'reference zip (game files)')):
        if not os.path.exists(z) or not zipfile.is_zipfile(z):
            return 'contribute wrote no %s for %s' % (what, ctx['slug'])
    return None


def journal_note(zpath):
    """The line that tells the user the public zip holds a copy of the run journal (when it does)."""
    try:
        with zipfile.ZipFile(zpath) as z:
            held = 'journal.jsonl' in z.namelist()
    except (OSError, zipfile.BadZipFile):
        held = False
    return ['  zip 1 also holds journal.jsonl (this run\'s checks, attempts, stops and time, with the assistant and model; local '
            'paths and user names removed): tell the user it is there and let them read it before they send.'] if held else []


def hand_in_lines(ctx):
    """What the agent tells the user at the end: the runner sends nothing."""
    return ['HAND-IN: nothing has been sent. Sending is the USER\'s action: do not upload, attach or push anything yourself.',
            '  zip 1, toolkit files (no game data): %s' % _zip_path(ctx),
            '  zip 2, YOUR GAME FILES (sent only when the user agrees to upload them; ask): %s' % _zip2_path(ctx),
            ] + journal_note(_zip_path(ctx)) + [
            'Show the user the file list and the upload line above, and ask them to send the zips.']


def echo_lines(lines, n):
    """The last n lines of a step the agent must see (contribute's file list, upload line), without the exit line and the
    lesson list under `Lessons added or changed` (field test: 7 of 28 lines, read by no user; the notes hold them)."""
    out, skip = [], False
    for l in lines[-n:]:
        if l.startswith('Exit: ') or (skip and l.startswith('  ')):
            continue
        skip = l.startswith('Lessons added or changed')
        out.append(l)
    return out


# --- what the user is told along the way: where we are, what it may cost, what else the conversion can add, what was seen ---
STAGE_WHAT = {'A0': 'survey and suitability', 'A1': 'the design', 'B1': 'hooks and a booting build', 'B2': 'the full verifier',
              'B3': 'prove and hand in'}
USER_PART = {'A0': 'nothing unless the check asks (the controls, or a recording of their play)',
             'A1': 'their answer to the one design question, in their own words', 'B1': 'nothing',
             'B2': 'a look at the before / after pictures, in their own words',
             'B3': 'nothing until the hand-in; then they send the zips themselves'}
BULK_USER_PART = {'A1': 'nothing (their standing answers; a question those do not cover parks the game)',
                  'B2': 'nothing (you judge the look from the checklist and the pictures; theirs comes later, for B3)',
                  'B3': 'their own look at the pictures, pass or fail (a beta release needs none)'}
NEXT_BY = {'NEXT': ('do the steps below, then `check --timeout 540`', None),
           'PASS': ('a fresh session runs `next`', None),
           'FAIL': ('fix the failing line above, then `check` again', None),
           'NOTES': ('fill in the notes named above, then `check` again (no run is done twice)', None),
           'NEEDS HUMAN': ('ask the user the question above, then `check` again', 'the answer to the question above'),
           'RUNNING': ('`check --timeout 540` again (one long wait)', 'nothing; `watch` shows them the progress free'),
           'KILLED': ('the `check` above, in one call that outlasts the step', 'nothing'),
           'STOPPED': ('a fresh session runs `next` and reads the hand-over as leads', None),
           'STATUS': ('`next` prints the stage page and its exit test', None),
           'PARKED': ('stop and ask the user', 'their own words: unpark (and what will change), or stop')}


def where_line(run, result):
    """ONE line at every stage for the user: where we are, what is next, what is needed from them."""
    st = run.get('stage')
    if st == 'DONE':
        return 'WHERE: every stage has passed. NEXT: nothing in the runner. FROM THE USER: %s.' % (
            'they send the zips themselves (nothing was sent)' if run.get('path') == 'contributor' else 'nothing')
    if run.get('parked'):
        result = 'PARKED'
    what = ALPHA_WHAT if _is_alpha(run) else STAGE_WHAT
    order = list(what)
    nxt, user = NEXT_BY.get(result, NEXT_BY['NEXT'])
    if user is None and run.get('mode') == 'bulk' and st in BULK_USER_PART:
        user = BULK_USER_PART[st]
    if user is None:
        user = 'nothing' if (st == 'B3' and run.get('path') == 'maintainer') else USER_PART.get(st, 'nothing')
    return 'WHERE: stage %s (%s, %s of %d). NEXT: %s. FROM THE USER: %s.' % (
        st, what.get(st, '?'), order.index(st) + 1 if st in order else '?', len(order), nxt, user)


COST_MIN_GAMES = 5                       # fewer recorded games than this: "not enough data", never a number


def cost_lines(rows=None):
    """After A0: a rough estimate of the assistant's work from the recorded runs (docs/kb/cost, written at stage close),
    with its caveats; 'not enough data' when too few games have figures. Time and tool calls, never a price."""
    if rows is None:
        try:
            import knowledge
            rows = knowledge.cost_rows()
        except Exception:                # noqa: BLE001 - an estimate is information, not a test
            rows = []
    games = {}
    for x in rows:
        if x.get('hours'):
            g = games.setdefault(x['game'], [0.0, 0])
            g[0] += x['hours']
            g[1] += x.get('calls') or 0
    if len(games) < COST_MIN_GAMES:
        return ['COST ESTIMATE: not enough data (%d recorded conversion(s) with hours; at least %d needed).' % (len(games), COST_MIN_GAMES)]

    def mid(xs):
        xs = sorted(xs)
        q = lambda f: xs[int(round(f * (len(xs) - 1)))]
        return q(.5), q(.25), q(.75), xs[-1]
    h, c = mid(v[0] for v in games.values()), [v[1] for v in games.values() if v[1]]
    out = 'COST ESTIMATE from %d recorded conversions: about %.0f hours of assistant work (middle half %.0f to %.0f, most %.0f)' % (
        (len(games),) + h)
    if len(c) >= COST_MIN_GAMES:
        out += ', about %d tool calls (middle half %d to %d)' % mid(c)[:3]
    return [out + '.',
            '  A guide, not a quote: the assistants wrote these figures themselves, mostly under an older process; stages with no '
            'figure are left out (totals read low); time, not a price; the game decides most of it.']


EXTRAS = (('SD card saving', 'docs/SDSAVE.md', 'tape saves and loads go to the SD card (`python -m nexclash.sdsave scan <SNAPSHOT>`)'),
          ('the G+H pause menu', 'docs/PAUSE-MENU.md', 'pause, options, live settings'),
          ('loader options (.nxc)', 'docs/NXC_PATCHES.md', 'choices on the loader menu, a loading screen'),
          ('colours', 'docs/COLOURS.md', 'colour sheets the user paints, the Next palette'),
          ('DMA / DDMA', 'docs/DDMA.md', 'faster screen copies, where a measurement shows a gain'))


def extras_lines(clash=None):
    """After A0: what this conversion could add beyond removing colour clash, so `no clash measured` never ends it alone."""
    out = ['BEYOND COLOUR CLASH (ask the user which they want; nothing is promised before a later stage measures it):']
    out += ['  - %s (%s): %s' % e for e in EXTRAS]
    if clash == 'NONE':
        out.append('  The survey measured NO clash. That never ends a conversion by itself: ask about the items above first.')
    return out


def _clash_word(ctx):
    try:
        return (json.load(open(os.path.join(_survey_dir(ctx), 'survey.json'), encoding='utf-8')).get('clash') or {}).get('word')
    except (OSError, ValueError, AttributeError):
        return None


def coverage_lines(ctx):
    """The hand-in's coverage, stated honestly: who played, frames and rooms seen, and what was never seen running."""
    run, notes = ctx['run'], _notes(ctx) or ''
    try:
        frames = json.load(open(os.path.join(_survey_dir(ctx), 'survey.json'), encoding='utf-8')).get('frames')
    except (OSError, ValueError, AttributeError):
        frames = None
    rooms = 'not counted (the survey counts no rooms in a person\'s recording)'
    if _person_rzx(ctx):
        who = 'a person (the recording given to the runner)'
    else:
        who = 'the machine only (no recording: played_by machine; a title screen counts as well)'
        try:
            r = json.load(open(os.path.splitext(_machine_rzx(ctx))[0] + '.discover.json', encoding='utf-8')).get('rooms_seen')
            rooms = '%s (the machine player\'s count)' % r if r is not None else 'not counted'
        except (OSError, ValueError, AttributeError):
            rooms = 'unknown (no machine report)'
    if any(v.get('reached') for v in _discovery(ctx).get('targets', {}).values()):
        who += '; plus the machine\'s aimed search (aim.rzx)'
    named = open_call_notes(notes)
    unseen = [s for s in _open_list(ctx) if s['level'] != 'machine-played']
    gp = _note_line(notes, 'Gameplay reached')
    out = ['COVERAGE (what the checks saw; nothing outside it is proven):',
           '  played by: %s' % who,
           '  frames surveyed: %s; rooms seen: %s; gameplay reached (notes): %s' % (
               frames if frames is not None else 'unknown (no survey.json)', rooms, gp or 'not stated in the notes')]
    if unseen:
        out.append('  never seen running: %d screen-writer CALL site(s): %s' % (len(unseen), ', '.join(
            '0x%04X -> 0x%04X (%s)' % (s['site'], s['target'], (named.get(s['site']) or (None, None))[1] or 'no disposition')
            for s in unseen[:12]) + (', ...' if len(unseen) > 12 else '')))
    else:
        out.append('  never seen running: no screen-writer CALL site the survey found')
    try:                                        # the survey's static reach: screen writers no run executed (loopcheck)
        cov = json.load(open(os.path.join(_survey_dir(ctx), 'survey.json'), encoding='utf-8')).get('coverage')
    except (OSError, ValueError, AttributeError):
        cov = None
    if cov:
        sys.path.insert(0, ROOT)
        from nexclash import loopcheck
        out += ['  ' + x for x in loopcheck.coverage_lines(cov)]
    else:
        out.append('  static reach: UNPROVEN (survey.json has no coverage section: a survey older than this check)')
    out.append('  never seen at all: whatever the recording did not reach (later levels, endings, menus); it is not listed')
    return out


def _coverage(ctx):
    """B3: the coverage goes into the run journal (packed in the hand-in by `contribute --journal`) once per change."""
    if ctx.get('preview'):
        return None
    lines = coverage_lines(ctx)
    if ctx['run'].get('coverage') != lines:
        ctx['run']['coverage'] = lines
        journal(ctx['rundir'], ctx['run'], 'coverage', 0, tail=lines, result='COVERAGE')
    return None


def _nxc_report(ctx):
    """Where `patch` writes the report of the contributor's build (named after the snapshot)."""
    stem = ctx['run'].get('name') or os.path.splitext(os.path.basename(ctx['run'].get('snapshot') or 'GAME.z80'))[0]
    return os.path.join(ctx['rundir'], 'nxc', stem + '_report.txt')


def _nxc_made(ctx):
    """A finished hand-back always holds the .nxc: the report must name one that exists (what contribute packs)."""
    rp = _nxc_report(ctx)
    if not os.path.isfile(rp):
        return 'patch wrote no report (%s)' % os.path.basename(rp)
    sys.path.insert(0, ROOT)
    from pathlib import Path
    from nexclash import userflow
    try:
        if userflow.read_report_artifacts(rp, Path(rp).read_bytes()):
            return None
    except (OSError, ValueError) as e:
        return 'the report names a .nxc that cannot be used: %s' % e
    nxc = [l.strip() for l in open(rp, encoding='utf-8', errors='replace') if l.startswith('NXC')]
    return 'no .nxc was made (%s): contribute needs it; a C compiler or the zx0 tool is missing (`python tools/depcheck.py --for build`)' % (
        nxc[0] if nxc else 'no NXC line in the report')


def _release_hygiene(ctx):
    """B3: the made .nxc against the card's path limit (fails) and the dump's whereabouts (reported: the nxc repo's .nfo)."""
    sys.path.insert(0, ROOT)
    from nexclash import loopcheck
    made = sorted(glob.glob(os.path.join(ctx['rundir'], 'nxc', '*.nxc')))
    if not made:
        return 'no .nxc in <FOLDER>/nxc to check (UNPROVEN, never a pass)'
    fails = []
    for p in made:
        name = os.path.basename(p)
        for x in loopcheck.release_problems(open(p, 'rb').read(), os.path.splitext(name)[0], name):
            (fails.append if 'characters' in x else print)('RELEASE %s: %s' % (name, x))
    return '; '.join(fails) or None


def _snap(ctx):
    return ctx['run'].get('snapshot') or '<SNAPSHOT>', ctx['run'].get('rzx') or '<RECORDING>'


def _keys_arg(ctx):
    k = ctx['run'].get('keys')
    return ['--keys', k] if k and k != 'unknown' else []


def _start_key_arg(ctx):
    """The run's start keys (`--start-key` on init / next / check), pressed first by the machine player."""
    k = ctx['run'].get('start_key')
    return ['--start-key', k] if k else []


START_KEY_HELP = ('the start keys the machine player presses first, e.g. "S", "S then ENTER", "CS+0" (a chord), "1 then wait 600 then ENTER"; "" clears. Kept in '
                  'RUN.json; at A0 a change makes the machine play again. Without one the machine tries each start key that '
                  'starts something and keeps the one that reaches more distinct routines')


def start_key_value(text):
    """--start-key text -> (the value RUN.json keeps: 'S then ENTER', '' to clear, None when not given; problem or None)."""
    if text is None:
        return None, None
    sys.path.insert(0, ROOT)
    from nexclash.discover import given_start
    try:
        keys = given_start(text)
    except ValueError as e:
        return None, '--start-key: %s' % e
    return (' then '.join(keys) if keys else ''), None


def set_start_key(run, value, command):
    """Keep the start key in RUN.json (`start_key`, with its history in `start_keys`). At A0 a changed key makes the machine
    play again (the once steps run again). -> True when it changed."""
    if value is None or value == (run.get('start_key') or ''):
        return False
    if value:
        run['start_key'] = value
    else:
        run.pop('start_key', None)
    run.setdefault('start_keys', []).append({'time': now(), 'key': value or None, 'by': command})
    if run.get('stage') == 'A0':
        run.get('once', {}).pop('A0', None)
        run['pending'] = None
    return True


def controls_question(report, keys):
    """-> the question for the user when the machine reached a screen but no key it tried moved anything, else None."""
    if keys or (report or {}).get('inputs') != 'none responded':
        return None
    return ('the machine started the game but no control key it tried did anything (discover/machine.stuck.png shows where it stopped). '
            'Ask the user: "Which keys or joystick does the game use (left, right, up, down, fire; or is it played by typing words)?" Then '
            '`python tools/runner.py check --keys "Q A O P SPACE"` (Kempston joystick: `--keys kempston`; typed words: `--keys typed`, '
            'letters, SPACE and ENTER, no direction or fire key needed; a chord such as DELETE: `CS+0`; they do not know: look the '
            'instructions up with their yes, else `--keys unknown`). A recording of their own play does as well: `check --rzx FILE`')


def _a0_controls(ctx):
    try:
        rep = json.load(open(os.path.splitext(_machine_rzx(ctx))[0] + '.discover.json', encoding='utf-8'))
    except (OSError, ValueError):
        return None
    q = controls_question(rep, ctx['run'].get('keys'))
    if q:
        said = ((_bulk(ctx) or {}).get('keys') or {}).get(bulkmode.A0_KEYS['controls'])
        if said:                                     # bulk: the owner's standing answer stands in for the question
            ctx.setdefault('report', []).append('BULK: controls by standing answers (`%s: %s`): the game\'s own keys, as the machine '
                                                'found them; no question' % (bulkmode.A0_KEYS['controls'], said))
            return None
        raise Need(q)
    return None


# The file to process (`--clean`) and a person's recording: the recording is used only when it is proved by content to hold
# that file (nexclash/recproof.py). A failed proof drops it and the machine plays the file to process: never a question.
FILE_KEY = 'File to process'              # notes: `- File to process: <file in the given folder>: <content reason>` (a substitute)
PROOF_KEY = 'Recording proof'             # notes, written by the runner: the chunk count of a kept recording
DROP_KEY = 'Recording dropped'            # notes, written by the runner: why a recording was dropped
FILE_EXTS = ('.z80', '.sna', '.szx', '.tap', '.tzx', '.pzx', '.csw', '.sp', '.slt', '.trd', '.scl', '.fdi', '.udi', '.dsk', '.mgt', '.img',
             '.opd', '.mdr', '.zip', '.gz')
CONTENT_REASON = re.compile(r'(?i)\b(?:chunks?|bytes?|blocks?|md5|sha-?\d*|crc\d*|code|ram|loads?)\b')
REC_PROOF_STEP = ('a person\'s recording holds the file to process, by content (`%s -m nexclash.recproof FILE RECORDING`: 256-byte chunks '
                  'of the file in the recording\'s RAM, and the code it runs); not proved: the recording is dropped, the machine plays the file to '
                  'process, and the notes say why (`- %s:`)' % (PY, DROP_KEY))


def _tape_snap(ctx):
    """The snapshot the machine route makes from a file to process of another type (`nexclash.py load`)."""
    return os.path.join(ctx['rundir'], 'discover', 'start.z80')


def _is_tape(path):
    """A file the survey cannot read as it is: a tape, a disk, an archive ... (nexclash/formats.py, by content)."""
    sys.path.insert(0, ROOT)
    from nexclash.formats import advice
    if advice(path):
        return True
    try:
        head = open(path, 'rb').read(8)
    except OSError:
        head = b''
    return head.startswith(b'ZXTape!') or path.lower().endswith(('.tap', '.tzx'))


def file_to_process(named, notes):
    """-> (path, None, substitute line) or (None, why, None). The named file when it is there; else a same-game file the
    notes name (`- File to process: <file>: <content reason>`) from the named file's own folder, the inputs given. Nothing
    else is looked at: no other folder, no search. named None: (None, None, None), there is no file to process."""
    if not named:
        return None, None, None
    if os.path.isfile(named):
        return named, None, None
    folder, base = os.path.dirname(named), os.path.basename(named)
    have = sorted(f for f in (os.listdir(folder) if os.path.isdir(folder) else [])
                  if f != base and f.lower().endswith(FILE_EXTS) and os.path.isfile(os.path.join(folder, f)))
    said = _note_line(notes or '', FILE_KEY)
    if said:
        name, _, reason = said.partition(': ')
        name, reason = name.strip().strip('`'), reason.strip()
        if name in have and len(reason.split()) >= 4 and CONTENT_REASON.search(reason):
            return (os.path.join(folder, name), None, '%s: substitute %s for %s (absent from the inputs given): %s'
                    % (FILE_KEY, name, base, reason))
        why = ('the notes\' `- %s:` line names %s; it must be a file of the inputs given (%s) with a content reason of 4 words '
               'or more (chunks, bytes, blocks, an md5)' % (FILE_KEY, name or 'nothing', ', '.join(have) or 'none there'))
    else:
        why = ('the named file to process %s is not in its folder, the inputs given (nothing else is searched). Same-game files there: '
               '%s. Prove one by content (`%s -m nexclash.recproof FILE RECORDING`, or its bytes against the named file\'s) and name it '
               'in games/<slug>.md: `- %s: <file>: <content reason>`; no owner question' % (base, ', '.join(have) or 'none', PY, FILE_KEY))
    return None, why, None


def _a0_file(ctx):
    """(path, why, substitute line) of the run's file to process."""
    return file_to_process(ctx['run'].get('clean'), _notes(ctx))


def other_file_line(clean, rzx, snapshot, ran=None):
    """What to try before the machine plays, when a recording is of another edition or build: another file of the game that
    the recording proves. The files beside the file to process (the inputs given) are proved here; nothing else is read.
    ran: (executed, written) of a survey already done: a file is then named only when none of that code differs in it."""
    from nexclash import recproof
    folder, found = os.path.dirname(clean), []
    for f in sorted(os.listdir(folder) if os.path.isdir(folder) else []):
        p = os.path.join(folder, f)
        if not f.lower().endswith(FILE_EXTS) or not os.path.isfile(p) or os.path.normcase(p) in (
                os.path.normcase(os.path.abspath(clean)), os.path.normcase(os.path.abspath(snapshot or clean))):
            continue
        try:
            pr, differ = recproof.prove(p, rzx), 0
            if not pr['ok'] or not _is_tape(p) and recproof.snapshot_ram(p) == recproof.recording_ram(rzx):
                continue                          # not proved, or a copy of the recording's own start state (proves nothing)
            if ran:
                if (recproof.code_diff(snapshot, rzx, p, *ran) or ([],))[0]:
                    continue
            else:
                code = recproof.probe(snapshot, rzx, p) or {}
                if code.get('other'):
                    continue
                differ = code.get('differ', 0)
        except Exception:      # noqa: BLE001 - an unreadable file is no candidate
            continue
        found.append((differ, -pr['ratio'], p, pr))
    try:                                          # the recording's own start state stays the snapshot; another one goes with its file
        own = recproof.snapshot_ram(snapshot) == recproof.recording_ram(rzx)
    except Exception:          # noqa: BLE001 - unreadable: not the recording's start state
        own = False
    take = '`check --clean %s --snapshot %s --rzx "%s"`'
    if found:
        _, _, p, pr = min(found, key=lambda x: x[:3])
        return ('THE RECORDING PROVES ANOTHER FILE beside it, %s (%d/%d chunks): take that file, not the machine: %s'
                % (os.path.basename(p), pr['hit'], pr['total'], take % ('"%s"' % p, '"%s"' % (snapshot if own else p), rzx)))
    return ('No other file beside it is proved. Before the machine plays, look in the game\'s own folder (where the file to process came '
            'from) for the file the recording does hold: `%s -m nexclash.recproof FILE "%s"` on each (a packed tape is loaded for '
            'it). One is proved: take it, %s'
            % (PY, rzx, take % ('FILE', '"%s"' % snapshot if own else 'FILE', rzx)))


def drop_recording(ctx, why, ran=None):
    """The person's recording is not of the file to process: it is set aside (kept on disk, named in RUN.json `rzx_dropped`),
    the snapshot becomes the file to process (another file type: the snapshot `nexclash.py load` makes from it), and A0 runs again on the machine
    route. Results the dropped recording made (the survey, discover/aim.*) are renamed *.dropped, never deleted."""
    run = ctx['run']
    path = _a0_file(ctx)[0]
    run.setdefault('rzx_dropped', []).append({'rzx': run.get('rzx'), 'snapshot': run.get('snapshot'), 'why': why, 'time': now()})
    run['rzx'] = None
    if path and _is_tape(path):
        run['snapshot'], run['snapshot_tape'] = _tape_snap(ctx), path
    elif path:
        run['snapshot'] = path
    run.get('once', {}).pop('A0', None)
    run['pending'] = None
    os.makedirs(os.path.join(ctx['rundir'], 'discover'), exist_ok=True)
    for p in glob.glob(os.path.join(ctx['rundir'], 'discover', 'aim*')) + [_survey_dir(ctx)]:
        if os.path.exists(p) and not p.endswith('.dropped'):
            dst = p + '.dropped'
            if os.path.isdir(dst):
                shutil.rmtree(dst, ignore_errors=True)
            elif os.path.exists(dst):
                os.remove(dst)
            os.rename(p, dst)
    save(ctx['rundir'], run)
    line = '%s: %s. The machine plays the file to process instead (no owner question, no attempt)' % (DROP_KEY, why)
    print('RECORDING DROPPED: ' + line)
    ctx.setdefault('report', []).append(line)
    old = run['rzx_dropped'][-1]
    ctx['dropped_now'] = ('the recording was dropped (`- %s:` in the notes). %s. If not, `check` again: the machine plays the file to '
                          'process (no owner question)' % (DROP_KEY, other_file_line(path, old['rzx'], old['snapshot'], ran))
                          if path and old['rzx'] else 'the recording was dropped (`- %s:` in the notes): `check` again runs the machine '
                          'route' % DROP_KEY)
    return line


def _a0_recording(ctx):
    """Before A0 builds its steps: prove a person's recording against the file to process (cached in RUN.json `rzx_proof`
    by both files' sizes and modification times); not proved, or unreadable: drop it. -> a line for the agent when the file to
    process cannot be named yet (a substitute needs a notes line), else None."""
    run = ctx['run']
    if ctx.get('preview'):
        return None
    path, why, sub = _a0_file(ctx)
    if why:
        return why
    if sub:
        print(sub)
        ctx.setdefault('report', []).append(sub)
    rzx = run.get('rzx')
    if not path or not rzx or not os.path.isfile(rzx) or not _person_rzx(ctx):
        return None
    key = [os.path.abspath(path), os.path.getsize(path), int(os.path.getmtime(path)), os.path.abspath(rzx), os.path.getsize(rzx),
           int(os.path.getmtime(rzx))]
    pr = run.get('rzx_proof')
    sys.path.insert(0, ROOT)
    from nexclash import recproof
    if not pr or pr.get('key') != key:
        try:
            pr = recproof.prove(path, rzx)
        except (OSError, ValueError, IndexError, KeyError) as e:
            pr = {'hit': 0, 'total': 0, 'ratio': 0.0, 'ok': False, 'line': 'the recording or the file to process cannot be read (%s)' % e}
        if pr['ok'] and (pr['segment'] or pr['frame'] or pr['parts'] > 1):      # the file is held from there on: that part is the recording to use
            whole, rzx = rzx, recproof.part(rzx, os.path.join(ctx['rundir'], 'recording_part.rzx'), pr['segment'], pr['frame'])
            run.update(rzx=rzx, rzx_whole=whole, snapshot=recproof.start_file(rzx, ctx['rundir']))
            pr['line'] += '; used from there: %s (of %s)' % (os.path.basename(rzx), os.path.basename(whole))
            key[3:] = [os.path.abspath(rzx), os.path.getsize(rzx), int(os.path.getmtime(rzx))]
        pr['key'] = key
        try:
            pr['beside'] = recproof.beside(path, run.get('rzx_whole') or rzx, pr) if pr['ok'] else ''      # once: it proves every file of the folder
        except Exception as e:      # noqa: BLE001 - a hint only
            pr['beside'] = 'the files beside it could not be compared (%s)' % str(e)[:120]
        run['rzx_proof'] = pr
        save(ctx['rundir'], run)
    for line in filter(None, ('%s: %s' % (PROOF_KEY, pr['line']), pr.get('beside'))):
        print(line)
        ctx.setdefault('report', []).append(line)
    if not pr['ok']:
        drop_recording(ctx, 'the recording %s is not proved by content: %s' % (os.path.basename(rzx), pr['line']))
    elif not _note_line(_notes(ctx) or '', 'Snapshot code'):          # single mode too: another build's recording surveys another program
        if pr.get('code_of') != run['snapshot']:                      # another edition can share most chunks: its code is compared before the survey
            print('A0: the recording\'s first %d frames against the code of the file to process (under a minute) ...' % recproof.PROBE_FRAMES)
            sys.stdout.flush()
            try:
                pr['code'] = recproof.probe(run['snapshot'], rzx, path, written=pr.get('written') or ())
            except Exception as e:      # noqa: BLE001 - an early look only: the survey's comparison still decides
                pr['code'] = None
                print('A0: the early comparison could not run (%s)' % str(e)[:200])
            pr['code_of'] = run['snapshot']
            save(ctx['rundir'], run)
        code = pr.get('code') or {}                               # no start state (no snapshot): nothing was compared
        if code.get('other'):
            drop_recording(ctx, 'the recording %s is of another edition: in its first %d frames %d code bytes that nothing in the game '
                           'writes differ from the file to process' % (os.path.basename(rzx), code['frames'], code['differ']))
        elif code.get('differ'):
            print('A0: %d code byte(s) differ so far; the comparison after the survey decides' % code['differ'])
    return None


def _a0_recording_note(ctx):
    """After the template: the notes carry the proof (`- Recording proof:`) or the drop (`- Recording dropped:`) in Snapshot and
    start, written by the runner (facts it measured, not a decision), and the substitute line is checked again."""
    if ctx.get('preview'):
        return None
    notes = _notes(ctx)
    if notes is None:
        return None
    why = _a0_file(ctx)[1]
    if why:
        return why
    run = ctx['run']
    kept = bool(run.get('rzx')) and _person_rzx(ctx)
    want = {DROP_KEY: '%s. The machine plays the file to process instead' % run['rzx_dropped'][-1]['why']
            if run.get('rzx_dropped') and not kept else None,
            PROOF_KEY: run['rzx_proof']['line'] if kept and (run.get('rzx_proof') or {}).get('ok') else None}
    new = notes.replace('\r\n', '\n')
    for key, text in want.items():
        if text:
            new = put_section_line(new, 'Snapshot and start', '- %s: %s' % (key, text), '- %s:' % key)
        else:                                   # a line that is no longer true (a new recording, a drop after the proof) goes
            new = '\n'.join(r for r in new.split('\n') if not r.lstrip().startswith('- %s:' % key))
    if new != notes.replace('\r\n', '\n'):
        _write_notes(ctx, new)
    return None


_a0_recording_note.notes = True


def put_section_line(notes, section, line, prefix):
    """notes with `line` in place of a line starting with prefix, else at the end of the `## section` (made when absent)."""
    rows = (notes or '').replace('\r\n', '\n').split('\n')
    for i, r in enumerate(rows):
        if r.lstrip().startswith(prefix):
            rows[i] = line
            return '\n'.join(rows)
    at = None
    for i, r in enumerate(rows):
        if r.startswith('## '):
            if at is not None:
                break
            if r[3:].strip().startswith(section):
                at = i + 1
                continue
        if at is not None and r.strip():
            at = i + 1
    if at is None:
        return '\n'.join(rows).rstrip('\n') + '\n\n## %s\n%s\n' % (section, line)
    rows.insert(at, line)
    return '\n'.join(rows)


def a0(ctx):
    why_file = _a0_recording(ctx)
    run = ctx['run']
    tape = run.get('snapshot_tape') if run.get('snapshot') == _tape_snap(ctx) else None
    if not (tape and not os.path.isfile(run['snapshot'])):
        _need_inputs(ctx, rzx=False)
    s, (snap, rzx) = ctx['slug'], _snap(ctx)
    steps = [Step('games/<slug>.md exists (made from tools/templates/game_notes.md when there are no notes yet)', fn=_a0_template)]
    proof = Step(REC_PROOF_STEP, fn=_a0_recording_note)
    dropped = ctx.pop('dropped_now', None)
    if why_file or dropped:                       # the file to process needs naming, or another file is worth a look: nothing else runs
        return steps + [proof] + ([Step(REC_PROOF_STEP, fn=lambda _: dropped)] if dropped else [])
    if tape:
        steps.append(Step('%s nexclash.py load <FILE> -o <FOLDER>/discover/start.z80   (the file to process is a tape, disk or other type: the '
                          'machine route makes a snapshot of it)' % PY, argv=['nexclash.py', 'load', tape, '-o', snap], once=True))
    if not ctx['run'].get('rzx'):                 # no recording: the machine plays the snapshot (bounded; played_by machine)
        rzx = _machine_rzx(ctx)
        steps.append(Step('%s -m nexclash.discover record <SNAPSHOT> -o <FOLDER>/discover/machine.rzx --minutes 8 --budget 200000   '
                          '(no recording: the machine plays, reading prompts; up to 8 min)' % PY,
                          argv=['-m', 'nexclash.discover', 'record', snap, '-o', rzx, '--minutes', '8', '--budget', '200000'] + _keys_arg(ctx)
                          + _start_key_arg(ctx), once=True))
        steps.append(Step('the machine found the game\'s controls, or the user gave them (exit 2 with the question when no key responded)',
                          fn=_a0_controls))
    extra = ['--rzx', _aim_rzx(ctx)] if os.path.isfile(_aim_rzx(ctx)) else []
    steps += [Step('%s -m nexclash.survey <SNAPSHOT> --rzx <RECORDING> -o <FOLDER>/survey   (a recording over 20,000 frames: its first 15,000; '
                   'runs once: a later check reads its files, `check --rzx FILE` or `--rerun` surveys again)' % PY,
                   argv=['-m', 'nexclash.survey', snap, '--rzx', rzx] + extra + ['-o', _survey_dir(ctx)], once=True),
              Step('%s -m nexclash.discover aim <SNAPSHOT> --survey <FOLDER>/survey --rzx <RECORDING> -o <FOLDER>/discover/aim.rzx --minutes 10   '
                   '(GATE OK: nothing to do; else the machine searches for the unreached CALL sites and surveys again)' % PY,
                   argv=['-m', 'nexclash.discover', 'aim', snap, '--survey', _survey_dir(ctx), '--rzx', rzx, '-o', _aim_rzx(ctx), '--minutes', '10']
                   + (_start_key_arg(ctx) or ([] if ctx['run'].get('rzx') else ['--start-from', os.path.splitext(_machine_rzx(ctx))[0] + '.discover.json'])),
                   once=True),
              proof,                    # after the once steps: their places in RUN.json `once` stay the same
              Step(RZX_CODE_STEP, fn=_a0_rzx_code),
              Step(START_SNAP_STEP, fn=_start_snapshot),
              Step(LATER_STEP, fn=_later_parts),
              Step('survey.md has a GATE line; a known engine or an unsuitable game stops here for the user; a GATE that is not OK is reported '
                   '(survey/open_calls.json: each open CALL site with its evidence level), not a stop', fn=_a0_verdict),
              Step('notes: Snapshot and start, Suitability and coverage, Observations hold no template text; Suitability has `Decision: suitable`, '
                   'one `- Open call <site> -> <target>: <level>. ...` line per open call below machine-played, the `Machine-played calls: N` line', fn=_a0_notes),
              Step('%s tools/stage_close.py --dry-run <slug>   (PASS)' % PY, argv=['tools/stage_close.py', '--dry-run', s], need=['PASS'])]
    if not _a0_closed(ctx):
        steps.append(Step('%s tools/stage_close.py <slug> --stage 0 --note "intake" --survey <FOLDER>/survey --no-usage   (the kb entry)' % PY,
                          argv=['tools/stage_close.py', s, '--stage', '0', '--note', 'intake: survey, gate, notes', '--survey', _survey_dir(ctx),
                                '--no-usage'], need=['stage close: PASS']))
    return steps


COLOUR_RULE_STEP = ('the notes\' `- Default 4:` line keeps the owner\'s colour rule of 2026-12-22: one fixed colour per figure, '
                    'never read from the screen at run time (docs/LOOK.md "The rules for colours, outlines and items")')


FIGURE_LINES_STEP = ('the Patch plan answers `- See-through effect:`, `- Player colour:`, `- Player figure:`, `- Figure outline:` and `- Clean scenery:`; `- Figure mask:` lines are '
                     'readable (docs/NOTES_LINES.md; none of them with `- Default 1, 3, 5: not covered: <why>`, the route with no sprites)')
FIGURE_LINES_B2 = ('the figure lines of the Patch plan are readable and the build has the option they promise (`- See-through effect: '
                   'yes` -> `Original see-through` in FOLDER/out/NAME_outputs.json "toggles")')


PLAYER_SHEET_STEP = ('the player\'s colour as a picture: FOLDER/design/player_colours.png from the notes\' `- Player figure:` line (this game\'s moment, '
                     'the player in each colour offered); no sheet: the report says why; never a stop')
DESIGN_CHECK_STEP = ('the design as data, FOLDER/design/design.json (docs/DESIGN_CHECK.md), checked over the recording: a missing fact or a FAULT stops '
                     'the stage, each CANNOT SAY has its `- Design check STEP: <an address 0x.... and what you saw there>` line in the notes')


def _figure_lines(ctx):
    return trialchecks.figure_lines_problem(_notes(ctx) or '')


def _figure_lines_built(ctx):
    """B2, on the verify run's build: a notes line or a missing option is a fix, no attempt counted."""
    if ctx.get('preview'):
        return None
    import marks
    return trialchecks.figure_lines_problem(_notes(ctx) or '', marks.b2_facts(ctx['rundir'], '')['toggles'])


def _colour_rule(ctx):
    return bulkmode.default4_problem(_notes(ctx) or '')


def a1(ctx):
    s = ctx['slug']
    bulk = _bulk(ctx) is not None
    return [Step('Patch plan in games/<slug>.md: `Chosen:` names real cards (or `none` and why), `Blitter evaluation:`, no template text'
                 + (', `Design asks:` (bulk)' if bulk else ''), fn=_a1_bulk_plan if bulk else _a1_plan),
            Step('each routine the design relies on has a `Routine ADDR: role. Evidence: ADDR instruction` line that matches the snapshot', fn=_a1_routines),
            Step(RECORDING_STEP, fn=_recording),
            Step(COLOUR_RULE_STEP, fn=_colour_rule),
            Step(FIGURE_LINES_STEP, fn=_figure_lines),
            Step(PLAYER_SHEET_STEP, fn=_player_sheet),
            Step(DESIGN_CHECK_STEP, fn=_design_check),
            Step('bulk: the standing answers cover every question this design raises (`Design asks:`, `Question:` lines), recorded as '
                 '`Approved by standing answers of DATE (sha256 ...)`; else the game parks with the question (exit 4, FOLDER/QUESTIONS.md)',
                 fn=_a1_standing) if bulk else
            Step('the user\'s answer to the ONE design question is in the notes as `Approved:` (exit 2 until it is)', fn=_a1_approved),
            Step('on branch add-<slug> (`git switch -c add-<slug>`); a contributor commits locally and does not push. '
                 'Release zip (no .git folder): nothing to do, the step passes; B3\'s zip is the hand-back', fn=_a1_branch),
            Step('%s tools/knowledge.py eligible <slug>   (cards eligible / excluded / deferred)' % PY,
                 argv=['tools/knowledge.py', 'eligible', s], need=['predicates known'])]


def _file_md5(path):
    with open(path, 'rb') as f:
        return hashlib.md5(f.read()).hexdigest()


def _media_args(ctx):
    """auto's --tape or --disk arguments for a game that builds from its tapes or its disk (the record's inputs.tapes, first set): each
    file in the reference folder or beside the snapshot, told by its MD5; []: the build needs none, or a file is not here (auto names it)"""
    from nexclash import diskset
    try:
        with open(os.path.join(ROOT, 'docs', 'records', '%s.json' % ctx['slug']), encoding='utf-8') as f:
            sets = (json.load(f).get('inputs') or {}).get('tapes') or []
    except (OSError, ValueError, KeyError):
        return []
    found, near = [], os.path.dirname(ctx['run'].get('snapshot') or '')
    for it in sets[0]['files'] if sets else []:
        places = [os.path.join(_ref_dir(ctx), it.get('path') or it['name'])] + [
            os.path.join(near, n) for n in (os.path.basename(it.get('path') or ''), it['name']) if n]
        hit = next((q for q in places if os.path.isfile(q) and _file_md5(q) == it.get('md5')), None)
        if hit is None:
            return []
        found.append(hit)
    return diskset.arguments(found) if found else []


def b1(ctx):
    _need_inputs(ctx)
    auto_argv = ['nexclash.py', 'auto', ctx['run']['snapshot'], *_media_args(ctx), '--rzx', ctx['run']['rzx'], '--quick', str(QUICK_FLOOR), '--nex',
                 '-o', os.path.join(ctx['rundir'], 'out')]
    return [Step('RESUME.md is not in the checkout (it lives in the runner folder)', fn=_no_stray),
            Step(FINDINGS_STEP % 'every one has an answer before the build', fn=lambda c: _findings(c, 'build')),
            Step('files named in the page exist; sites table final and "register": true (or the engines.py row and is_<slug>)', fn=_b1_files),
            Step('branch diff against its merge base: only the game\'s own files and the two appended registry lines '
                 '(release zip, no .git folder: the files are compared with the zip\'s MANIFEST.json; nothing for you to run)', fn=_b1_own),
            Step('every open call (A0, level below machine-played) has `Disposition: entry | own-site | fallback` and its evidence; '
                 '`not safe` stops for the user', fn=_open_disposed),
            Step('`python selftest.py --rules` names no line of your own files (hardware addresses come from nexclash/hwaddr.py)', fn=_own_rules),
            Step(PAINT_STEP, fn=_b1_paint),
            Step(CARD_BUDGET_STEP, fn=_card_budget),
            Step(COLOUR_RULE_STEP, fn=_colour_rule),
            Step('your engine accepts the runner\'s snapshot, as `auto` will pick it (a file test: a refusal here counts no attempt)', fn=_b1_accepts),
            Step(IM2_STEP + ' (the hook source, before the build)', fn=lambda c: _im2_vector(c, reports=False)),
            Step(DMALINT_STEP, fn=_dma_lint),
            Step(RECORDING_STEP, fn=_recording),
            Step(START_SNAP_STEP, fn=_start_snapshot),
            Step(QUICK_STEP, fn=lambda c: _quick_window(c, auto_argv)),
            Step('%s nexclash.py auto <SNAPSHOT> --rzx <RECORDING> --quick <WINDOW> --nex -o <SCRATCH>/out   (WINDOW: the step above; '
                 'both builds and their boot checks; a verify FAILED is the next step\'s)' % PY,
                 argv=auto_argv, need=['Automap   :'], refuse=['MISMATCH', 'boot simulation error'], codes=(0, 1)),
            Step(NEX_SP_STEP, fn=_nex_sp),
            Step(B1_MISMATCH_STEP, fn=_b1_mismatches),
            Step(HOOKSPAN_STEP, fn=_hook_spans),
            Step(NEXT_OUT_STEP, fn=_next_outs),
            Step(HOOKDIFF_STEP, fn=_b1_hookdiff),
            Step(DEADCHECK_STEP, fn=_deadcheck),
            Step(WINDOW_STEP, fn=_b1_window),
            Step(BEAM_STEP, fn=_b1_beam),
            Step(IM2_STEP + ' (the build report\'s ROM path check too)', fn=_im2_vector),
            Step('negative controls in the build\'s check status: caught, and counted only over a clean unbroken build (a report here)',
                 fn=_negatives),
            Step(EARLY_STEP, fn=_early_gate),
            Step(EARLY_PACE_STEP, fn=_early_pace)]


DMALINT_STEP = ('DMA packet lint over the hook build (python tools/dmalint.py --game <slug>): fails only on proven corruption '
                '(HARD: a destination over the packet itself, a data buffer run into code or past 64K); FAULT and ADVISORY '
                'lines are a report (docs/DDMA.md "Packet lint")')


def _dma_lint(ctx):
    """B1: every zxnDMA packet the game's hook sections send, decoded from the assembled bytes and checked."""
    # by path, not by name: a module that puts nexclash/ first on sys.path (dizzy_patch) would turn a bare
    # `import dmalint` into nexclash/dmalint.py, which has no sections()
    import importlib.util
    _spec = importlib.util.spec_from_file_location('tools_dmalint', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'dmalint.py'))
    dl = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(dl)
    names = sorted({x[0] for x in dl.sections() if x[0] == ctx['slug'] or x[0].startswith(ctx['slug'] + '_')})
    try:
        dl.sjasm.find()
        rows, errors, _, _ = dl.run(names, log=None) if names else ([], [], None, 0)
    except dl.sjasm.Missing:
        ctx.setdefault('report', []).append('DMA LINT: skipped, no pinned sjasmplus (UNPROVEN)')
        return None
    c = dl.summary(rows)
    lines = ['%s %s %s send %s (%s): %s' % (f.level, f.check, r['game'], r['at'], r['where'], f.text)
             for r in rows for f in r['findings'] if f.level != 'ADVISORY']
    for x in lines[:12]:
        print('  ' + x)
    ctx.setdefault('report', []).append('DMA LINT (advisory): %d sends, %d linted, %d runtime; HARD %d, FAULT %d, ADVISORY %d%s' % (
        len(rows), c['linted'], c['runtime'], c['HARD'], c['FAULT'], c['ADVISORY'],
        '; not assembled: ' + ', '.join('%s %s' % e[:2] for e in errors) if errors else ''))
    hard = [x for x in lines if x.startswith('HARD')]
    return ('a DMA packet corrupts memory (fix the packet or its length): ' + '; '.join(hard[:3])) if hard else None


HOOKSPAN_STEP = ('no CALL / JP / JR target or sites entry inside a hook\'s displaced bytes but its first (each build in <SCRATCH>/out '
                 'against the snapshot; static reach of the survey\'s run; python -m nexclash.loopcheck hookspan)')


def _hook_spans(ctx):
    """B1: every build's hook spans against the static reach of the runs (the bytes alone: no recording needed)."""
    sys.path.insert(0, ROOT)
    from nexclash import loopcheck
    nexes = sorted(glob.glob(os.path.join(ctx['rundir'], 'out', '*.nex')))
    if not nexes:
        return 'no build in <SCRATCH>/out: the auto step first (UNPROVEN, never a pass)'
    try:
        mem, is128, top, pc = loopcheck._ram_of_snapshot(ctx['run']['snapshot'])
    except (OSError, ValueError) as e:              # a file test: no attempt; .z80 / .szx / .sna are read (z80tonex.load_snapshot)
        return 'the run\'s snapshot could not be read for the hook spans: %s' % e
    try:
        lists = [json.load(open(os.path.join(_survey_dir(ctx), 'survey.json'), encoding='utf-8')).get('executed') or []]
    except (OSError, ValueError):
        lists = []
    loops, fails = loopcheck.replaced_loops(_notes(ctx))
    for nx in nexes:
        try:
            pat, skip = loopcheck._ram_of_nex(nx, top)
        except (OSError, ValueError, KeyError) as e:
            fails.append('%s: not read (%s)' % (os.path.basename(nx), e))
            continue
        res = loopcheck.hookspan(mem, pat, lists, is128, top, loopcheck.site_entries(ctx['slug']), pc, skip, loops)
        print('HOOKSPAN %s: %s' % (os.path.basename(nx), res['status']))
        for x in res['unproven'][:6]:
            print('  UNPROVEN ' + x)
        known, harmless = loopcheck.hookspan_known(ctx['slug'])
        for x in res['fail']:
            if x.split()[0] in harmless:
                print('  PROVEN HARMLESS (docs/loop_open.json) %s: %s' % (x, harmless[x.split()[0]][:160]))
            elif x.split()[0] in known:
                print('  KNOWN OPEN (docs/loop_open.json) ' + x)
            else:
                fails.append('%s: %s' % (os.path.basename(nx), x))
        hit = {x.split()[0] for x in res['fail']}
        for t in sorted(set(harmless) - hit):
            print('  NO LONGER REPORTED %s: take it out of docs/loop_open.json hookspan_harmless (shrink-only)' % t)
    return ('a hook displaces an entry point (move the hook to the shared entry or give that path a trampoline; lesson '
            'hook-overwrites-neighbouring-entry; a hook that runs a whole loop of the game itself: the notes line %s): ' % loopcheck.REPLACED_FORM +
            '; '.join(fails[:4])) if fails else None


NEXT_OUT_FRAMES = 5000           # replayed here only when the survey holds no `next_outs` (made before this test)
NEXT_OUT_STEP = ('no finished build still runs an OUT of the game to port 0xFF, 0x0B, 0x6B, 0x57 or 0x5B (the survey\'s replay of the '
                 'original; the instruction unchanged in the build; a harmless one: a notes line `- Port 0xNN: <why>`)')


def _next_outs(ctx, warnings=False):
    """B1 and precheck (nexclash/nextports.py): -> the fault sentence, or None (warnings: the warning sentence instead). A
    B1 step (not precheck) puts the warning into its report."""
    sys.path.insert(0, ROOT) if ROOT not in sys.path else None
    from nexclash import nextboot, nextports
    sprites, _ = _out_nexes(ctx['rundir'])
    if not sprites:
        return None
    if ctx.get('next_outs') is None:
        try:
            with open(os.path.join(_survey_dir(ctx), 'survey.json'), encoding='utf-8') as f:
                ctx['next_outs'] = json.load(f).get('next_outs')
        except (OSError, ValueError):
            pass
    if ctx.get('next_outs') is None:                      # no survey, or one made before this test
        rzx = ctx['run'].get('rzx')
        if not (rzx and os.path.exists(rzx)):
            return 'not judged (UNPROVEN): no survey list and no recording' if warnings else None
        ctx['next_outs'] = nextports.tap_run(ctx['run']['snapshot'], rzx, NEXT_OUT_FRAMES)[0]
    said = [None, None]                                   # the builds share the game's code: one sentence of a kind is enough
    for p in sprites:
        got = nextports.judge(nextports.unchanged(ctx['next_outs'], nextboot.load_nex(p)[0]), _notes(ctx))
        for k in (0, 1):
            said[k] = said[k] or (got[k] and '%s: %s' % (os.path.basename(p), got[k]))
    if warnings:
        return said[1]
    if said[1] and not ctx.get('precheck'):
        ctx.setdefault('report', []).append('  next ports: ' + said[1][:600])
    return said[0]


B1_MISMATCH_STEP = ('the first differential check (B1 step 6) runs; a FAILED verify is not a B1 fail when RESUME.md (runner folder) '
                    'names each mismatch left with its cause (B2 fixes them); a failed ROM path check still fails')


def _b1_mismatches(ctx):
    """B1's EXIT: step 6 runs and each mismatch left is in RESUME.md with its cause (seen: B1 failed on any verify FAILED, so
    a first build with known mismatches counted attempts and parked). The build report in FOLDER/out says what failed."""
    lines = []
    for p in sorted(glob.glob(os.path.join(ctx['rundir'], 'out', '*_report.txt'))):
        lines += open(p, encoding='utf-8', errors='replace').read().splitlines()
    checks = [l for l in lines if l.startswith('Checks    :')]
    if any('rom_paths fail' in l for l in checks):
        return 'the build report\'s ROM path check failed (%s): a boot path fault, not a verify mismatch' % checks[0][:200]
    failed = [l.strip() for l in lines if 'FAILED' in l and not l.startswith('Checks    :')]
    if not failed:
        return None
    try:
        resume = open(os.path.join(ctx['rundir'], 'RESUME.md'), encoding='utf-8').read()
    except OSError:
        resume = ''
    if not re.search(r'(?i)\bmismatch', resume):
        return ('the verify FAILED (%s): write each mismatch left and its cause in RESUME.md (runner folder, a line with the word '
                '"mismatch"), then check again; B2 fixes them' % failed[0][:160])
    print('B1: verify FAILED, mismatches named in RESUME.md (B2 fixes them): %s' % failed[0][:160])
    return None


HOOKDIFF_STEP = ('the hook differential (`python -m nexclash.hookdiff <SNAPSHOT> <sprite .nex>`, no recording): each hooked routine '
                 'against the original from the same state, its inputs varied (the game\'s own writer routines run), figures '
                 'checked both ways; advisory: a FAULT is a report line and a RESUME.md note to check its picture (gating only '
                 'with HOOKDIFF_GATING)')
HOOKDIFF_SECONDS = 120                   # the variations' share of B1's time
HOOKDIFF_GATING = False                  # a FAULT stops B1 until named in RESUME.md (True) or is only reported (False: advisory;
                                         # many differences are by design or the lockstep's, and few known fixes were told apart)


def _hookdiff_run(argv):
    return subprocess.run(argv, cwd=ROOT, capture_output=True, text=True)


def _b1_hookdiff(ctx):
    """B1: the hook differential on the sprite build in FOLDER/out, from the snapshot alone. Not run (no build, a layer it does not
    model): a report line. FAULT, HOOKDIFF_GATING off: report lines and an advisory RESUME.md note (check the picture; nothing
    for B2 to fix by rule). Gating on: named in RESUME.md (a line with the word "hookdiff") or the step fails."""
    if ctx.get('preview'):
        return None
    sprites, _ = _out_nexes(ctx['rundir'])
    if not sprites:
        ctx.setdefault('report', []).append('  hookdiff: no sprite build in FOLDER/out, not run')
        return None
    start, keys, _ = _pace_inputs(ctx)
    argv = [sys.executable, '-m', 'nexclash.hookdiff', ctx['run']['snapshot'], sprites[0], '--frames', '300', '--budget',
            str(HOOKDIFF_SECONDS), '--start', start or 'auto', '--json', os.path.join(ctx['rundir'], 'out', 'hookdiff.json')]
    if _held(keys):
        argv += ['--keys', ','.join(_held(keys))]
    r = _hookdiff_run(argv)
    lines = [l for l in r.stdout.splitlines() if not l.startswith('progress')]
    ctx.setdefault('report', []).extend('  hookdiff: ' + l for l in lines[:14])
    if r.returncode != 1:            # 0 PASS; 2 not run or NOT REACHED (the lines say why): a report
        return None
    rp = os.path.join(ctx['rundir'], 'RESUME.md')
    try:
        resume = open(rp, encoding='utf-8').read()
    except OSError:
        resume = ''
    first = (lines[0] if lines else 'FAULT')[:200]
    if not HOOKDIFF_GATING:
        if 'hookdiff (advisory' not in resume:
            with open(rp, 'a', encoding='utf-8') as fh:
                fh.write('%s- hookdiff (advisory: check the picture in out/, may be by design): %s\n'
                         % ('' if not resume or resume.endswith('\n') else '\n', first))
        ctx['report'].append('  hookdiff: ADVISORY (not a fail: HOOKDIFF_GATING is off), noted in RESUME.md')
        return None
    if re.search(r'(?i)\bhookdiff\b', resume):
        return None
    return ('hookdiff FAULT (%s): name each fault and its cause in RESUME.md (runner folder, a line with the word "hookdiff"), '
            'then check again; B2 fixes them' % (lines[1] if len(lines) > 1 else lines[:1])[:200])


DEADCHECK_STEP = ('register check (`python tools/deadcheck.py <SNAPSHOT> <sprite .nex> --rzx <RECORDING>`, 48K and 128K): at every patched '
                  'site reached, the registers the build gives back against the original\'s; one that differs AND is read by the game before '
                  'it is written is a fault (a game of docs/dead_legacy.json: a warning)')


def _deadcheck_run(argv):
    return subprocess.run(argv, cwd=ROOT, capture_output=True, text=True)


def _deadcheck(ctx):
    """B1 and precheck: tools/deadcheck.py on the sprite build in FOLDER/out, over the recording (else the start state and the
    pace inputs). Needs no engine and no pass address, and measures 128K too, where the divergence check is skipped. A FAIL only
    for a register that differs and is read; not run: a report line. ctx['deadcheck']: its last lines."""
    if ctx.get('preview'):
        return None
    sprites, plain = _out_nexes(ctx['rundir'])
    nexes = sprites or plain
    if not nexes:
        ctx.setdefault('report', []).append('  deadcheck: no build in FOLDER/out, not run')
        return None
    argv = [sys.executable, os.path.join(ROOT, 'tools', 'deadcheck.py'), ctx['run']['snapshot'], nexes[0], '--game', ctx['slug']]
    if sprites and plain and bulkmode.pace_original_line(_notes(ctx) or ''):      # the snapshot waits for its tape: the game is in the plain build
        argv += ['--plain', plain[0]]
    rzx = ctx['run'].get('rzx')
    if rzx and os.path.exists(rzx):
        argv += ['--rzx', rzx]
    else:
        start, keys, _ = _pace_inputs(ctx)
        argv += (['--start', start] if start else []) + (['--keys', ','.join(_held(keys))] if _held(keys) else [])
    r = _deadcheck_run(argv)
    lines = (r.stdout or '').splitlines()
    said = [l for l in lines if 'FAULT' in l or l.startswith(('deadcheck', 'WARN', '  NOT RUN'))]
    ctx['deadcheck'] = said
    ctx.setdefault('report', []).extend('  ' + l.strip() for l in said[:14])
    if r.returncode != 1:            # 0 PASS or a released game's WARN; 2 not run (the lines say why)
        return None
    faults = [l.strip() for l in lines if l.strip().startswith('FAULT')]
    return Fault('deadcheck: %s (%d in all): a hook gives the game a register changed that it goes on to read' % (
        (faults or ['FAULT'])[0][:200], len(faults)))


WINDOW_SECONDS = 900
WINDOW_STEP = ('window gate (`python -m nexclash.windowcheck --gate`, round the biggest picture changes of the recording): the sprites do at every window and '
               'over every figure what the original does; the notes name the code that draws figures and over them (a released build: a warning). What it cannot '
               'judge stays open, not counted, until nexclash/standcheck.py has judged the build or the notes have a `- Windows seen:` line')
BEAM_STEP = ('beam check (`python -m nexclash.beamcheck`, a report): a figure the television never shows, or shows torn, in a few windows of the recording')


def _figure_check(ctx, module, *more):
    """windowcheck / beamcheck on the sprite build in FOLDER/out -> (exit code, its lines), or None: nothing to run it on."""
    sprites, _ = _out_nexes(ctx['rundir'])
    rzx = ctx['run'].get('rzx')
    if ctx.get('preview') or not sprites or not rzx and module != 'windowcheck':
        return None
    if _is_released(ctx, sprites[0]):
        more += ('--released',)
    argv = [sys.executable, '-m', 'nexclash.' + module, build_snapshot(ctx), sprites[0], '--notes',
            os.path.join(ROOT, 'games', ctx['slug'] + '.md')] + (['--rzx', rzx] if rzx else []) + list(more)
    try:
        r = _figure_run(argv)
    except subprocess.TimeoutExpired:
        return 2, ['%s: not run: longer than %d s' % (module, WINDOW_SECONDS)]
    got = [x for x in r.stdout.splitlines() if x.strip()] or ['%s: not run: %s' % (module, (r.stderr.splitlines() or ['no output'])[-1][:200])]
    return r.returncode if r.stdout.strip() else 2, got


def _figure_run(argv):
    return subprocess.run(argv, cwd=ROOT, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=WINDOW_SECONDS)


def _b1_window(ctx):
    half = None if ctx.get('preview') else _half_read(ctx)[0]
    if half:
        return NotCounted(half + ' (a line of the notes: no attempt counted)')
    got = _figure_check(ctx, 'windowcheck', '--gate', '--stand', _stand_json(ctx))
    if got is None:
        return None
    code, said = got
    ctx.setdefault('report', []).extend('  ' + x[:300] for x in said[-10:])
    if code == 0:
        return None
    if code != 1:                                   # it judged nothing: the other check of the same class, then the builder's own eyes
        why = _stand_open(ctx, run=True)
        return why and NotCounted('%s. %s (a line of the notes: no attempt counted)' % (said[-1].split(': look at')[0][:300], why))
    line = next((x for x in reversed(said) if x.startswith('Window gate: ')), said[-1])[:600]
    return line if 'do not do at a window' in line else NotCounted(line + ' (a line of the notes: no attempt counted)')


def _is_released(ctx, nex):
    return _released_md5s(ctx['slug']).get(os.path.basename(nex)) == bulkmode._md5(nex)


def _stand_json(ctx):
    return os.path.join(ctx['rundir'], 'look', 'stand.json')


def _stand_open(ctx, run=False):
    """What standcheck's kept result of FOLDER/out's sprite build still asks of the notes -> the line to write, or None. No result of this build:
    None, or with `run` the check runs now."""
    sprites, _ = _out_nexes(ctx['rundir'])
    if not sprites or _is_released(ctx, sprites[0]):
        return None
    sys.path[:0] = [ROOT] if ROOT not in sys.path else []
    from nexclash import standcheck
    res = standcheck.same_build(_stand_json(ctx), sprites[0])
    if res is None and run:
        ctx.setdefault('report', []).append('  sprites left on or off: %s: %s' % _stand_row(ctx, sprites))
        res = standcheck.same_build(_stand_json(ctx), sprites[0])
    return standcheck.asks(res, _notes(ctx) or '') if res or run else None


def _b1_beam(ctx):
    got = _figure_check(ctx, 'beamcheck')
    if got:
        ctx.setdefault('report', []).extend('  ' + x[:300] for x in got[1][-6:])
    return None


DRY_STEP = ('dry run of the pace inputs (the notes\' `- Pace start:`, `- Pace keys:`, `- Pace pass:`): after the start keys the '
            'pass address runs often in the simulator (bulk: a fail is a notes fix, no attempt; try keys with `runner.py dryrun`)')


def _quick_verify(ctx, q):
    """B2's quick verify of the first q frames; `precheck --verify` runs the same command."""
    return Step('%s selftest.py --game <slug> --verify --quick %s   (ends SELFTEST PASSED; your own reference folder: NEXCLASH_REFERENCE)' % (PY, q),
                argv=['selftest.py', '--game', ctx['slug'], '--verify', '--quick', q], need=['SELFTEST PASSED'],
                refuse=['no verify recipe'], env=_ref_env(ctx), reuse=_verify_key)


def b2(ctx):
    _need_reference(ctx)
    _need_record(ctx)
    s = ctx['slug']
    return [Step(DRY_STEP + ', on the original snapshot', fn=_b2_dry),
            Step('games/<slug>.md has a `Blitter evaluation:` line with numbers', fn=_b2_notes),
            Step('`python selftest.py --rules` names no line of your own files', fn=_own_rules),
            Step(FINDINGS_STEP % 'each has its class and cause and is repaired', fn=lambda c: _findings(c, 'finish')),
            Step(CARD_BUDGET_STEP, fn=_card_budget),
            Step('docs/records/<slug>.json exists and has a `verify` recipe (a record without one only rebuilds)', fn=_b2_record)] + (
            [Step('the record holds what the alpha left out', fn=_alpha_debts)] if ctx['run'].get('alpha') else []) + [
            Step(JNEXT_STEP, fn=_b2_jnext_env),
            Step(PRECHECK_STEP, fn=_b2_precheck_gate),
            Step(LOOK_LINES_STEP, fn=_b2_look_lines),
            Step(LOOPS_STEP, fn=_loops_open),
            Step(VIEWS_STEP, fn=_views_fresh),
            Step(RECORDING_STEP, fn=_recording),
            Step('each approved default (A1 step 3): the notes say `- Default N: met: <evidence: what the build does, where it shows>` for 2, '
                 '3 and 4 (1: read from the build), `- Default 5: met: kept as the original: frame N <what is seen>` (or a sprites-off label), '
                 'or `- Default N: not covered: <why>`', fn=_b2_defaults),
            Step(IM2_STEP + ' (the hook source, before the verify runs)', fn=lambda c: _im2_vector(c, reports=False))] + [
        _quick_verify(ctx, q) for q in ('2000', '20000')] + [
        Step(IM2_STEP + ' (the verify run\'s build report too)', fn=_im2_vector),
        Step('at least %d negative controls count: caught, with the unbroken build clean over the same frames (the verify run\'s check status)'
             % NEGATIVES_NEEDED, fn=lambda c: _negatives(c, NEGATIVES_NEEDED)),
        Step('FOLDER/out gets the verify run\'s build (this checkout\'s, its MD5s the record\'s): the steps below never use an older '
             'build (B1\'s)', fn=_b2_out),
        Step(FIGURE_LINES_B2, fn=_figure_lines_built),
        Step(DRY_STEP + ', on that build', fn=lambda c: _b2_dry(c, build=True)),
        Step('pace report (a report, never a fail): passes in the same frames, original against converted, CPU speed switches counted; '
             'with a deficit a correction plan (FOLDER/pace/PACE.txt)', fn=_b2_pace),
        Step(DIVERGENCE_STEP, fn=_b2_divergence),
        Step('pace in the emulator meter, whenever it is set up (the only figure for 128K or a DMA build; else the worse of the two '
             'figures counts): `python -m nexclash.pace` on the sprite build, $NEXCLASH_JNEXT and $NEXCLASH_JNEXT_CARD (a report, never a fail; FOLDER/pace/emulator.json, measured '
             'again only for another build: a run without the emulator is not kept)', argv=_emu_pace_argv(ctx))] + ([
        Step('the worse of the simulator\'s and the emulator meter\'s pace sets the speed flags (`- Speed revisit:` below 1.00, `- Runs fast:` '
             'above 1.02; a report, never a fail)', fn=_b2_emu_flags)] if _bulk(ctx) is None else []) + [
        Step(PACE_FIX_STEP, fn=_b2_pace_fix),
        Step(IRQ_STEP, fn=_b2_irq),
        Step(LOOK_BULK_STEP, fn=_b2_look_bulk) if _bulk(ctx) is not None else
        Step('the user has looked at the before / after pictures (FOLDER/look) and answered `Look: YYYY-MM-DD, pass|fail: <their words>` in the notes (exit 2 until then)',
             fn=_b2_look)]


def _discover(ctx):
    """The machine player's findings (FOLDER/discover/*.discover.json): its start keys and the inputs the game read."""
    for p in sorted(glob.glob(os.path.join(ctx['rundir'], 'discover', '*.discover.json'))):
        try:
            return json.load(open(p, encoding='utf-8'))
        except (OSError, ValueError):
            pass
    return {}


def _is128(ctx):
    """The run's snapshot is a 128K one: the simulator gives no pace ratio, the emulator meter is the default."""
    return snapshot_machine(ctx['run'].get('snapshot') or '') == '128k'


JNEXT_STEP = ('bulk, 128K: the emulator meter can run ($NEXCLASH_JNEXT or jnext on PATH, $NEXCLASH_JNEXT_CARD): unset, `check` '
              'stops before the verify and counts no attempt (exit %d)' % NOT_COUNTED)
LOOK_LINES_STEP = ('before the long steps, for the build the precheck looked at: the `- Windows seen:` line where its row `sprites left on or off` asks for one; '
                   'bulk: the `- Look moment K:` lines')
LOOPS_STEP = 'every other waiting loop that draws through a hook has its `- Pace loop: 0xHALT:` line (a file test, before the verify)'
PRECHECK_STEP = ('bulk: a `precheck` (free) passed on this build (the record\'s .nex MD5s) with these `Pace start` / `Pace keys` / '
                 '`Pace pass` lines and look settings; none: `check` stops before the verify and counts no attempt (exit %d)' % NOT_COUNTED)


def _b2_jnext_env(ctx):
    """Bulk B2 of a 128K game: its pace is the emulator meter's, so JNext unset is no game fault (terramex B2)."""
    if ctx.get('preview') or _bulk(ctx) is None or not _is128(ctx):
        return None
    miss = bulkmode.emu_missing()
    return NotCounted('a 128K game\'s pace is measured in JNext: %s' % miss) if miss else None


def _record_nexes(slug):
    """{file: md5} of the .nex outputs docs/records/<slug>.json holds."""
    try:
        rec = json.load(open(os.path.join(ROOT, 'docs', 'records', '%s.json' % slug), encoding='utf-8'))
        return {o.get('file'): o.get('md5') for o in (rec.get('outputs') or {}).values()
                if str(o.get('file') or '').endswith('.nex') and o.get('md5')}
    except (OSError, ValueError, AttributeError):
        return {}


def _joystick_notice(ctx):
    """precheck: a new game with fixed keys offers a joystick option or its notes say why not (nexclash/joyauto)."""
    sys.path.insert(0, ROOT)
    from nexclash import joyauto
    try:
        toggles = []
        for f in glob.glob(os.path.join(ctx['rundir'], 'out', '*_outputs.json')):
            toggles += list(json.load(open(f, encoding='utf-8')).get('toggles', {}))
        return joyauto.notice(ctx['slug'], build_snapshot(ctx), _notes(ctx), toggles)
    except (Exception, SystemExit) as e:        # noqa: BLE001 - a notice that could not be made stops nothing
        return 'SKIP', 'not looked at: %s' % str(e)[:200]


def _look_readers():
    """{name: fn(notes) -> its value} for every reader the look hands the notes to (module.function), the later look items'
    included (outline, player colour, figure mask lines). look_unread() fails the self-check when the look has another."""
    sys.path[:0] = [p for p in (ROOT, os.path.join(ROOT, 'tools')) if p not in sys.path]
    from nexclash import figmask, figoutline, playercolour
    from trialchecks import noted_defaults

    def word(fn):                       # (value, words): the words count only as a problem, or as too few to be a reason
        def value(notes):
            v, t = fn(notes or '')
            return [v, t if v is None else len(t.split()) >= 3]
        return value
    out = {'bulkmode.' + n: getattr(bulkmode, n) for n in dir(bulkmode) if n.endswith('_setting')}
    out.update({'bulkmode.' + n: getattr(bulkmode, n) for n in ('no_sprite_route', 'figure_colours_kind', 'figure_colours_names', 'items_on_ula')})
    out['bulkmode.mark_overlay'] = lambda notes: noted_defaults(notes or '').get(1, ('',))[0] == 'not covered'
    out['figoutline.setting'], out['playercolour.setting'] = word(figoutline.setting), word(playercolour.setting)
    out['figmask.overrides'], out['figmask.game_mask_lines'] = figmask.overrides, figmask.game_mask_lines
    out['bulkmode.pace_original_line'] = bulkmode.pace_original_line
    out['bulkmode.look_window'] = bulkmode.look_window
    out['runner.play_lines'] = play_lines
    return out


def play_lines(notes):
    """`- Play state:` and, with it, the start keys, which only the start-up test takes then"""
    said = _note_line(notes, PLAY_STATE)
    return [said, _note_line(notes, 'Pace start')] if said else None


# what the look reads from the notes that no precheck can hold: the look's own lines, written after it
LOOK_OWN = ('runner.owner_look_state', 'bulkmode.moment_lines', 'bulkmode.few_pictures', 'bulkmode.put_look', 'bulkmode.put_owed', 'runner._write_notes')


def look_settings(notes, answers):
    """What the bulk look takes from the notes and the standing answers besides the pace inputs: {name: its value}. It holds
    what the look reads, not the text: rewording the evidence changes nothing."""
    out = {n.replace('bulkmode.', '').replace('_setting', '').replace('.setting', ''): f(notes) for n, f in _look_readers().items()}
    out['outlines_wanted'] = bulkmode.outlines_wanted(answers)
    out['pace_answer'] = (answers or {}).get('pace')
    return json.loads(json.dumps(out))                  # as RUN.json gives it back


def look_unread(fn=None, var='notes', known=None, names=None, seen=None):
    """The functions that read the notes for the look and are neither in _look_readers() nor in LOOK_OWN: ['module.function'].
    Follows the notes text from _b2_look_bulk's `notes` through every call it is handed to, by the source. (A helper that
    fetches the notes itself from ctx is not followed: the pace inputs, which the precheck keeps on their own.)"""
    import ast
    import importlib
    import inspect
    import textwrap
    fn = fn or _b2_look_bulk
    known = set(_look_readers()) | set(LOOK_OWN) if known is None else known
    seen = set() if seen is None else seen
    me = '%s.%s' % (os.path.splitext(os.path.basename(inspect.getsourcefile(fn)))[0], fn.__name__)
    if (me, var) in seen:
        return []
    seen.add((me, var))
    tree = ast.parse(textwrap.dedent(inspect.getsource(fn)))
    scope = dict(fn.__globals__, **(names or {}))
    for n in ast.walk(tree):                        # imports inside the function
        if isinstance(n, ast.ImportFrom) and n.module:
            for x in n.names:
                try:
                    scope[x.asname or x.name] = getattr(importlib.import_module(n.module), x.name)
                except AttributeError:
                    scope[x.asname or x.name] = importlib.import_module(n.module + '.' + x.name)

    def holds(e):                                   # the text itself, not the result of another call on it
        return isinstance(e, ast.Name) and e.id == var or not isinstance(e, ast.Call) and any(holds(c) for c in ast.iter_child_nodes(e))
    out = []
    for n in ast.walk(tree):
        if isinstance(n, (ast.Subscript, ast.For)) and holds(n.value if isinstance(n, ast.Subscript) else n.iter):
            out.append(me)
        if not isinstance(n, ast.Call):
            continue
        given = [(i, a) for i, a in enumerate(n.args) if holds(a)] + [(k.arg, k.value) for k in n.keywords if holds(k.value)]
        f = n.func
        if isinstance(f, ast.Attribute) and holds(f.value):        # notes.splitlines() ...
            out.append(me)
        if not given:
            continue
        got = scope.get(f.id) if isinstance(f, ast.Name) else \
            getattr(scope.get(f.value.id), f.attr, None) if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) else None
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        if not inspect.isfunction(got) or not os.path.abspath(inspect.getsourcefile(got)).startswith(here + os.sep) or \
                got.__name__ in ('field', 'fields', 'section', '_note_line'):       # re.search(..., notes), or a line taken by its key
            out.append(me)
            continue
        name = '%s.%s' % (os.path.splitext(os.path.basename(inspect.getsourcefile(got)))[0], got.__name__)
        if name in known:
            continue
        ps = list(inspect.signature(got).parameters)
        for k, _ in given:
            out += look_unread(got, ps[min(k, len(ps) - 1)] if isinstance(k, int) else k, known, names, seen)
    return sorted(set(out))


def precheck_problem(pre, want, inputs, look=None, tag=None):
    """pre: RUN.json `precheck`; want: the record's .nex MD5s; inputs: (Pace start, Pace keys, Pace pass) now; look:
    look_settings() now; tag: checks_tag(). -> why `check` would spend its attempt blind (no passing precheck of this build with these inputs),
    else None."""
    if not pre:
        return 'no precheck has run for this game'
    if pre.get('result') != 'PASS':
        return 'the last precheck (%s) did not pass: %s' % (pre.get('time'), pre.get('line') or '')
    if tag and pre.get('checks') != tag:
        return 'the checks themselves changed since the last passing precheck (a toolkit update%s)' % checks_changed(pre)
    if not want:
        return 'the record names no .nex output to compare with the precheck\'s build'
    diff = sorted(f for f, m in want.items() if (pre.get('md5s') or {}).get(f) != m)
    if diff:
        return 'the build changed since the last passing precheck (%s: precheck %s, record %s)' % (
            diff[0], ((pre.get('md5s') or {}).get(diff[0]) or 'none')[:8], want[diff[0]][:8])
    if list(pre.get('inputs') or []) != list(inputs):
        return 'the notes\' `Pace start` / `Pace keys` / `Pace pass` changed since the last passing precheck'
    new = sorted(set(look or {}) - set(pre.get('look') or {}))
    if new:                                             # made by a toolkit whose look read less
        return 'the last precheck kept no record of what the look now reads from the notes (%s)' % ', '.join(new).replace('_', ' ')
    diff = sorted(k for k in set(look or {}) | set(pre.get('look') or {}) if (look or {}).get(k) != (pre.get('look') or {}).get(k)) \
        if look is not None else []
    if diff:
        return 'what the look reads from the notes or the standing answers changed since the last passing precheck: %s' % (
            ', '.join(diff).replace('_', ' '))
    return None


def _b2_precheck_gate(ctx):
    """Bulk B2: the look, the pace and the reach checks ran free on this build first (pogo, bounty_bob B2)."""
    if ctx.get('preview') or _bulk(ctx) is None:
        return None
    why = precheck_problem(ctx['run'].get('precheck'), _record_nexes(ctx['slug']), _pace_inputs(ctx),
                           look_settings(_notes(ctx) or '', _bulk(ctx)), checks_tag(True))
    return NotCounted('%s. Run `%s tools/runner.py -d FOLDER precheck` (free: the same dry runs, JNext reach, pace and look on '
                      'this build), fix what it reports, then check again' % (why, PY)) if why else None


def _b2_look_lines(ctx):
    """Bulk B2, before the verify: the `- Look moment K:` lines for the build the precheck looked at are written (and are
    not the ones of an earlier build), not asked for after the long steps."""
    if ctx.get('preview'):
        return None
    why = _stand_open(ctx)
    if why:
        return NotCounted('sprites left on or off at a window (%s): %s' % (_stand_json(ctx), why))
    notes, pre = _notes(ctx) or '', ctx['run'].get('precheck') or {}
    if pre.get('hooks') and not _hooks_said(notes):
        return NotCounted(pre['hooks'])
    if _bulk(ctx) is None:
        return None
    n = pre.get('moments')
    if not n or owner_look_state(notes, ctx['run'])[0] == 'ok':
        return None
    if pre.get('few') and len((bulkmode.field(notes, bulkmode.PICTURES_LINE) or '').split()) < 5:
        return NotCounted(pre['few'])
    got, missing = bulkmode.moment_lines(notes, n)
    try:
        was = json.load(open(os.path.join(ctx['rundir'], 'look', 'bulk_look.json'), encoding='utf-8'))
    except (OSError, ValueError):
        was = {}
    md5 = next((m for f, m in (pre.get('md5s') or {}).items() if f.endswith('_sprites.nex')), None)
    stale = was.get('moments') and was.get('moments_md5') not in (None, md5) and {str(k): v for k, v in got.items()} == was['moments']
    if not (missing or stale):
        return None
    return NotCounted('look lines first: the pictures of this build are in %s; write `- Look moment K:` for K = 1..%d (%s), '
                      'then check' % (os.path.join(ctx['rundir'], 'look'), n, 'the lines are from the build before this one'
                                      if stale and not missing else 'missing: %s' % ', '.join(map(str, missing))))


IRQ_STEP = ('frame interrupts (the emulator meter\'s runs): the build takes the ones the original takes; a hook with interrupts off loses them and the '
            'game\'s clock and music run behind (a fault; a game that does not count them: `- Interrupts not counted:` with the evidence; a released build: a warning)')


def _b2_irq(ctx):
    """B2, both modes: the emulator meter's interrupt count (bulkmode.emu_irq). No figure (no emulator): a report line; the simulator's
    count in PACE.txt is the early warning."""
    if ctx.get('preview'):
        return None
    verdict, words = bulkmode.emu_irq(ctx['rundir'], _notes(ctx) or '')
    ctx.setdefault('report', []).append('  interrupts: %s: %s' % (verdict or 'not measured', words[:600]))
    if verdict in ('WARNS', 'CANNOT SAY'):
        print('WARNING: interrupts: %s' % words)
    if verdict != 'LOSES':
        return None
    sprites, _ = _out_nexes(ctx['rundir'])
    if sprites and _released_md5s(ctx['slug']).get(os.path.basename(sprites[0])) == bulkmode._md5(sprites[0]):
        print('WARNING (released build): interrupts: %s' % words)
        return None
    return Fault('interrupts lost: %s' % words)


def _b2_emu_flags(ctx):
    """Single mode: the worse of the simulator's ratio and the emulator meter's (the step before) sets the speed flags."""
    if ctx.get('preview'):
        return None
    ratio, source, _ = _worst_pace(ctx)
    emu, why = bulkmode.emu_read(ctx['rundir'])
    ctx['pace_worst'] = ratio
    ctx.setdefault('report', []).append('Pace (emulator): %s' % ('%.4f' % emu if emu is not None else 'not measured: %s' % why))
    if emu is not None:                              # without it the simulator's step has set them
        _speed_flag(ctx, ratio, source)
    return None


def _worst_pace(ctx):
    """bulkmode.worst_pace with this run's simulator figure (the strict windows' where the divergence check gave one)."""
    return bulkmode.worst_pace(ctx['rundir'], *_sim(ctx), notes=_notes(ctx) or '')


def _sim(ctx):
    return [ctx['pace_worst']] if 'pace_worst' in ctx else []


EMU_FLAG = re.compile(r'(?:pace|ratio) (\d+\.\d+) \((?:the )?emulator\)')


def _emulator_flag(ctx, build):
    """The pace of the speed flag the emulator set for this build, else None. RUN.json says which build; a flag with no build named
    (an older RUN.json, or only the notes' line: a new runner folder) is held to the build now in FOLDER/out."""
    run = ctx.get('run')
    if run is None:
        return None
    notes = _notes(ctx) or ''
    for key, field in ((bulkmode.REVISIT, 'speed_revisit'), (bulkmode.FAST_KEY, 'runs_fast')):
        was, line = run.get(field), EMU_FLAG.search(_note_line(notes, key))
        if not was and line:
            was = {'pace': float(line.group(1)), 'source': 'emulator', 'time': now()}
        if not was or 'emulator' not in str(was.get('source')) or was.get('build') not in (None, build):
            continue
        if was.get('build') is None and build:
            run[field] = dict(was, build=build)
            save(ctx['rundir'], run)
        return was['pace']
    return None


def _speed_flag(ctx, pace, source):
    """A build measured below 1.00 of the original's pace (it may pass at the 0.96 minimum): the notes get `- Speed revisit:`
    and RUN.json `speed_revisit` (runner `status` lists it), so the hooks are made faster later; 1.00 or more clears both.
    A flag the emulator set holds against the simulator's figure for the same build (no contention or DMA time in it: seen, 1.00
    beside the emulator's 0.97): an emulator figure or a new build changes it, and both numbers are reported."""
    if pace is None or ctx.get('preview') or ctx.get('precheck'):      # precheck: measures, writes no flag
        return
    sprites, plain = _out_nexes(ctx['rundir'])
    build = bulkmode._md5((sprites + plain)[0]) if sprites or plain else None
    held = None if 'emulator' in source else _emulator_flag(ctx, build)
    if held:
        said = 'PACE DIFFERS: %.4f (%s), %.4f (emulator) on the same build: the emulator\'s flag stays until the emulator measures again or the ' \
               'build changes' % (pace, source, held)
        if round(pace, 2) != round(held, 2) and said not in ctx.setdefault('report', []):
            ctx['report'].append(said)
        return
    for key, field, flag, line in ((bulkmode.REVISIT, 'speed_revisit', bulkmode.speed_revisit(pace), bulkmode.revisit_line),
                                   (bulkmode.FAST_KEY, 'runs_fast', bulkmode.runs_fast(pace), bulkmode.fast_line)):
        notes = _notes(ctx)
        if notes is not None:
            new = bulkmode.put_flag(notes, key, line(now()[:10], pace, source) if flag else None)
            if new.replace('\r\n', '\n') != notes.replace('\r\n', '\n'):
                _write_notes(ctx, new)
        run = ctx.get('run')
        was = (run or {}).get(field) or {}
        if run is not None and (bool(was) != flag or flag and (was.get('pace'), was.get('source'), was.get('build')) != (pace, source, build)):
            run[field] = {'pace': pace, 'source': source, 'time': now(), 'build': build} if flag else None
            save(ctx['rundir'], run)


def _b2_pace(ctx, report=None):
    """The pace report (nexclash/pacerun.py): the original and the build run the same frames with the same keys in the toolkit's
    simulator, NR 7 speed switches counted. Never a fail: printed, and kept in FOLDER/pace/PACE.txt until the build changes.
    Notes lines it reads: `Pace start: SPACE then ENTER` (keys that start a game; default: the machine player's), `Pace keys: W,D`
    (held in the second run; default: the first two inputs the machine player found), `Pace pass: 0xADDR` (default: a hooked site)."""
    if ctx.get('preview'):
        return None
    out = os.path.join(ctx['rundir'], 'pace', 'PACE.txt')
    nexes = sorted(glob.glob(os.path.join(ctx['rundir'], 'out', '*_sprites.nex'))) + sorted(glob.glob(os.path.join(ctx['rundir'], 'out', '*.nex')))
    if not nexes:
        print('Pace: not measured: no build in %s' % os.path.join(ctx['rundir'], 'out'))
        return None
    start, keys, at = _pace_inputs(ctx)
    try:
        sys.path.insert(0, ROOT)
        from nexclash import pacerun
        at = '0x%04X' % pacerun.addr(at) if at else at
    except ValueError as e:
        print('Pace: not measured: `Pace pass`: %s' % e)
        return None
    if _is128(ctx):                                  # the simulator models the 48K frame only: the emulator meter (next step)
        line = 'Pace: 128K: measured by the emulator meter in the next step (the simulator models the 48K machine only)'
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with open(os.path.join(os.path.dirname(out), 'pace.json'), 'w', encoding='utf-8') as f:
            json.dump({'head': line, 'worst': None, 'pass': int(at, 0) if at else None}, f)
        ctx['pace_worst'] = None
        print(line)
        return None
    head = '# pace inputs: build %s; start %s; keys %s; pass %s; %s' % (os.path.basename(nexes[0]), start or '-', keys or '-', at or '-', checks_tag())
    if os.path.exists(out) and os.path.getmtime(out) >= os.path.getmtime(nexes[0]):
        kept = open(out, encoding='utf-8').read().rstrip().split('\n')
        if kept[0] == head and not any(k.startswith('Pace: not measured') for k in kept[1:]):   # a failed run is measured again
            print('\n'.join(kept[1:]))
            ctx['pace_worst'] = bulkmode._pace(ctx['rundir'])
            _speed_flag(ctx, ctx['pace_worst'], 'simulator')
            return None
    try:
        sys.path.insert(0, ROOT)                        # the runner runs as a script: tools/ is on the path, the toolkit is not
        from nexclash import pacerun
        report = report or pacerun.report
        snap, _, nex, why = _in_play(ctx, nexes[0])
        if why:
            raise ValueError(why)
        lines, worst, res = report(snap, nex, os.path.join(ROOT, 'docs', 'sites', '%s.json' % ctx['slug']),
                                   int(at, 0) if at else None, pacerun.FRAMES, keys,
                                   os.path.join(ROOT, 'docs', 'profiles', '%s.json' % ctx['slug']), start)
        used = res.get('pass') if isinstance(res, dict) else None
        kind = bool(res.get('free28')) if isinstance(res, dict) else False
    except Exception as e:      # noqa: BLE001 - a report, never a stop
        lines, worst, used, kind = ['Pace: not measured: %s' % str(e)[:200]], None, None, False
    if any(l.startswith('Pace: not measured') for l in lines):
        lines = [l.replace('; give one with --at ADDR', '') for l in lines]          # the runner reads the notes line instead
        lines.append('  To measure: `- Pace pass: 0xADDR` in games/%s.md names code the game runs once a pass (its main loop or screen '
                     'copy); `- Pace start: SPACE then ENTER` the keys that start a game. Then check again.' % ctx['slug'])
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, 'w', encoding='utf-8') as f:
        f.write('\n'.join([head] + lines) + '\n')
    with open(os.path.join(os.path.dirname(out), 'pace.json'), 'w', encoding='utf-8') as f:
        json.dump({'head': head, 'worst': worst, 'pass': used, 'free28': kind}, f)  # the bulk look: the ratio, and the pass its moments align on
    ctx['pace_worst'] = worst
    print('\n'.join(lines))
    _speed_flag(ctx, worst, 'simulator')
    return None


DIVERGENCE_STEP = ('divergence check (nexclash/divergence.py): original and build stop at every pass and compare game state; a '
                   'divergence is replayed on the original with the build\'s interrupt points and inputs: timing re-syncs and goes on, a '
                   'hook side effect fails, an unproven one is reported (parks only with DIVERGENCE_GATING); pace over the strict '
                   'windows replaces the free-run ratio (FOLDER/pace/DIVERGENCE.txt)')
DIVERGENCE_GATING = False        # unknown divergences park (True) or are only reported (False: advisory until the check is proven
#                                  on clean builds; hook side effects fail either way)
DIVERGENCE_KEY = 'Divergence advisory'


_TAG = {}


def checks_files(look=True):
    """{file: digest} of the code checks_tag() covers: a void precheck names what changed"""
    root, out = os.path.dirname(os.path.dirname(os.path.abspath(__file__))), {}
    for f in CHECK_FILES + LOOK_CHECK_FILES * look:
        with open(os.path.join(root, f), 'rb') as fh:
            out[f] = hashlib.md5(fh.read().replace(b'\r\n', b'\n')).hexdigest()[:8]
    return out


def checks_changed(pre):
    """ ': tools/bulkmode.py' for the message, '' for a precheck that kept no files"""
    was = pre.get('files')
    return ': ' + ', '.join(f for f, m in checks_files().items() if was.get(f) != m) if was else ''


# not in the list on purpose: the converter and the engines' libraries. What they change is in the build's bytes, and those are compared (md5s)
CHECK_FILES = ['nexclash/%s.py' % m for m in ('pacerun', 'divergence', 'valueflow', 'nextboot', 'simrun')]
LOOK_CHECK_FILES = ['tools/bulkmode.py', 'nexclash/looksbs.py', 'nexclash/tilelayer.py', 'nexclash/pngpic.py']


def checks_tag(look=False):
    """'checks 1a2b3c4d': the code behind the kept simulator reports (pace, divergence); look: and the look's, for a passing
    precheck. A verdict made by an earlier version of it is made again (a report was kept while its build stood, whatever the
    check had learnt since)."""
    if look not in _TAG:
        h, root = hashlib.md5(), os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        for f in CHECK_FILES + LOOK_CHECK_FILES * look:
            with open(os.path.join(root, f), 'rb') as fh:
                h.update(fh.read().replace(b'\r\n', b'\n'))
        _TAG[look] = 'checks ' + h.hexdigest()[:8]
    return _TAG[look]


LOOK_STAMP = 'checks.txt'       # FOLDER/look: the checks_tag(True) its pictures were made with
LOOK_FILES = ('bulk_m*.png', 'bulk_m*.gif', '*_flip.gif', '*_before.png', '*_after.png')


def _look_files(out):
    return sorted({p for x in LOOK_FILES for p in glob.glob(os.path.join(glob.escape(out), x))})


def look_outdated(out):
    """True when FOLDER/look holds pictures that an earlier version of the checks made (or that carry none)."""
    try:
        with open(os.path.join(out, LOOK_STAMP), encoding='utf-8') as f:
            was = f.read().strip()
    except OSError:
        was = None
    return bool(_look_files(out)) and was != checks_tag(True)


def drop_old_look(out):
    """Pictures of an earlier version of the checks are taken away, to be made again -> how many."""
    old = _look_files(out) if look_outdated(out) else []
    for p in old:
        os.remove(p)
    return len(old)


def stamp_look(out):
    if os.path.isdir(out):
        with open(os.path.join(out, LOOK_STAMP), 'w', encoding='utf-8') as f:
            f.write(checks_tag(True) + '\n')


def void_lines(folder, run):
    """What a toolkit update has made void in this run folder, for `next` and `status` -> [line]."""
    out, stage, pre = [], run.get('stage'), run.get('precheck')
    if pre and stage in ('B1', 'B2') and pre.get('checks') != checks_tag(True):
        out.append('PRECHECK VOID: the checks changed since it ran (a toolkit update%s): run `precheck` again before `check`' % checks_changed(pre))
    if stage != 'DONE' and look_outdated(os.path.join(folder, 'look')):
        out.append('LOOK PICTURES are from an earlier version of the checks: %s makes them again' % (
            '`precheck` (or `check`)' if stage in ('B1', 'B2') else 'the next `check` of a look step'))
    return out


def _b2_divergence(ctx, check=None):
    """The divergence check on the sprite build with the pace inputs. A timing-only divergence is never a fault: the strict-window
    pace goes into pace.json (`worst`; the free-run ratio stays as `free`; also on a park, the windows being strict). A hook side effect is a counted Fault; an unproven
    divergence parks in bulk (FOLDER/QUESTIONS.md, with its evidence) and fails uncounted in single mode. Also prints the B2
    verify horizon (frames verified against the recording's)."""
    if ctx.get('preview') or _is128(ctx):
        return None
    sprites, plain = _out_nexes(ctx['rundir'])
    nexes = sprites or plain
    if not nexes:
        return None
    start, keys, at = _pace_inputs(ctx)
    out = os.path.join(ctx['rundir'], 'pace', 'DIVERGENCE.txt')
    try:
        sys.path.insert(0, ROOT)
        from nexclash import divergence, pacerun
        at = pacerun.addr(at) if at else bulkmode.pace_pass(ctx['rundir'])
    except ValueError as e:
        print('Divergence: not run: `Pace pass`: %s' % e)
        return None
    if at is None:
        print('Divergence: not run: no pass address (`- Pace pass: 0xADDR` in the notes)')
        return None
    hz, rzx = None, ctx['run'].get('rzx')
    try:
        hz = divergence.horizon_line(B2_VERIFY_FRAMES, simrun_frames(rzx)) if rzx and os.path.exists(rzx) else None
    except Exception:           # noqa: BLE001 - the horizon is a printed line only
        hz = None
    ranges, wrong = divergence.declared(_notes(ctx))      # the notes' `- Build's own bytes:` and `- Figure buffer:` lines: left out of the comparison, watched
    if wrong:
        return 'the notes\' `%s` / `%s` line: %s (docs/NOTES_LINES.md)' % (divergence.OWN_KEY, divergence.FIGURE_KEY, '; '.join(wrong))
    places, wrong = divergence.whole(_notes(ctx), divergence.engine_texts(ctx['run'].get('game') or ''))      # its `- Picture made whole:` lines
    if wrong:
        return 'the notes\' `%s` line: %s (docs/NOTES_LINES.md)' % (divergence.WHOLE_KEY, '; '.join(wrong))
    for r in ranges:
        ctx.setdefault('report', []).append('%s (not compared by the divergence check; say it in the PR): %s' % ('FIGURE BUFFER' if r.figure else 'BUILD\'S OWN BYTES', r))
    figure = {'rzx': rzx, 'cache': os.path.join(os.path.dirname(out), 'figure_buffer_reads.json')} if rzx and os.path.exists(rzx) and any(
        r.figure for r in ranges) else {}                 # who reads a declared figure buffer in the recording: replayed once for the same buffers
    screen = divergence.screen_too(_notes(ctx))           # the notes' `- Screen compared:` line: the screen is compared too
    survey = os.path.join(ctx['rundir'], 'survey', 'survey.json')     # it says whether the game reads R
    head = '# divergence inputs: build %s; start %s; keys %s; pass 0x%04X; %s, survey %s%s%s' % (
        os.path.basename(nexes[0]), start or '-', keys or '-', at, checks_tag(), bulkmode._md5(survey)[:8] if os.path.exists(survey) else '-',
        ''.join('; %s %s' % ('figure buffer' if r.figure else 'own bytes', r) for r in ranges) + ''.join(
            '; picture made whole 0x%04X-0x%04X "%s": %s' % p for p in places), '; screen compared' if screen else '')
    res = None
    if os.path.exists(out) and os.path.getmtime(out) >= os.path.getmtime(nexes[0]):
        kept = open(out, encoding='utf-8').read().rstrip().split('\n')
        if kept[0] == head:
            lines = kept[1:]
            try:
                res = json.load(open(os.path.join(os.path.dirname(out), 'divergence.json'), encoding='utf-8'))
            except (OSError, ValueError):
                res = None
    if res is None:
        try:
            res = (check or divergence.run)(build_snapshot(ctx), nexes[0], at, start, _held(keys),
                                            **({'ranges': ranges} if ranges else {}), **({'screen': True} if screen else {}),
                                            **({'places': places} if places else {}), **figure)
        except pacerun.Refused as e:
            print('Divergence: not run: %s' % e)
            return None
        lines = divergence.lines(res, hz)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with open(out, 'w', encoding='utf-8') as f:
            f.write('\n'.join([head] + lines) + '\n')
        with open(os.path.join(os.path.dirname(out), 'divergence.json'), 'w', encoding='utf-8') as f:
            json.dump(res, f, default=str)
    print('\n'.join(lines))
    ctx['divergence'] = (res.get('verdict'), lines[-1].replace('Divergence check: ', '') if lines else '')
    if res.get('verdict') == 'UNMEASURED':
        ctx.setdefault('report', []).append('DIVERGENCE: ' + lines[-1].replace('Divergence check: ', ''))
    timing = [d for d in res.get('divergences', ()) if d.get('cls') == divergence.TIMING]
    if res.get('verdict') in ('PASS', 'PARK') and timing and res.get('ratio') is not None:     # windows from equal state; never with a fault
        pj = os.path.join(ctx['rundir'], 'pace', 'pace.json')
        try:
            pace = json.load(open(pj, encoding='utf-8'))
        except (OSError, ValueError):
            pace = {}
        if pace.get('worst') != res['ratio']:
            pace['free'] = pace.get('free', pace.get('worst'))
            pace['worst'] = res['ratio']
            pace['source'] = 'strict windows (divergence check)'
            os.makedirs(os.path.dirname(pj), exist_ok=True)
            with open(pj, 'w', encoding='utf-8') as f:
                json.dump(pace, f)
        ctx['pace_worst'] = res['ratio']
        _speed_flag(ctx, res['ratio'], 'simulator, strict windows')
    bad = [d for d in res.get('divergences', ()) if d.get('cls') != divergence.TIMING]
    if res.get('verdict') == 'FAULT':
        d = next(d for d in bad if d.get('cls') == divergence.FAULT)
        return Fault('divergence: hook side effect at pass %s, frame %s: %s (FOLDER/pace/DIVERGENCE.txt)' % (d.get('pass'), d.get('frame'),
                                                                                                         d.get('why')))
    q = None
    if res.get('verdict') == 'PARK':
        d = bad[0]
        q = ('divergence at pass %s, frame %s not proven timing or fault: %s; evidence %s (FOLDER/pace/DIVERGENCE.txt)'
             % (d.get('pass'), d.get('frame'), d.get('why'), d.get('evidence') or '-'))
    notes = _notes(ctx) if not ctx.get('precheck') else None    # precheck writes no notes line
    if notes is not None:                       # advisory: the notes keep one line with the count and the first unknown
        line = ('- %s: %s %d unknown of %d divergence(s); first: %s' % (DIVERGENCE_KEY, now()[:10], len(bad), len(res['divergences']),
                                                                       q[:300])) if q else None
        new = bulkmode.put_flag(notes, DIVERGENCE_KEY, line)
        if new.replace('\r\n', '\n') != notes.replace('\r\n', '\n'):
            _write_notes(ctx, new)
    if q is None:
        return None
    if not DIVERGENCE_GATING:
        print('Divergence: ADVISORY (not a park: DIVERGENCE_GATING is off): %s' % q)
        ctx.setdefault('report', []).append('DIVERGENCE (advisory): %d unknown divergence(s) reported, not gating' % len(bad))
        return None
    if _bulk(ctx) is not None and not ctx.get('precheck'):
        _park_question(ctx, [q])
    return q


B2_VERIFY_FRAMES = 20000         # the longest B2 quick verify (the steps above); B3's full verify covers the whole recording


def simrun_frames(rzx):
    sys.path.insert(0, ROOT)
    from nexclash.simrun import rzx_frames
    return rzx_frames(rzx)[0]


def _b2_look(ctx, make=None):
    """The user looks at a before / after picture of one recording frame (nexclash/looksbs.py) and answers in the notes as
    `Look: YYYY-MM-DD, pass: <their words>` or `fail: ...` (one with no verdict is not counted: bulkmode.look_verdict). The files are made once per build (delete FOLDER/look to make them again); pictures
    older than the build in FOLDER/out are made again. A failing answer is a fix for
    this run, held to the build they looked at (RUN.json `look_failed`): a new build is asked about again."""
    if ctx.get('preview'):
        return None
    run, out = ctx['run'], os.path.join(ctx['rundir'], 'look')
    sprites, plain = _out_nexes(ctx['rundir'])
    nexes = sprites + plain
    build, said = bulkmode._md5(nexes[0]) if nexes else None, _note_line(_notes(ctx) or '', 'Look')
    verdict = bulkmode.look_verdict(said) if approved_ok(said) else 'none'
    if verdict == 'pass':
        return None
    if verdict is None:
        raise Need('look: ' + bulkmode.no_verdict(said))
    old = ''
    if verdict == 'fail':                            # their failing look holds the build it was about, and passes no other
        was = run.get('look_failed') or {}
        if was.get('look') != said:
            was = run['look_failed'] = {'look': said, 'build': run.get('look_asked') or build}
            save(ctx['rundir'], run)
        if build == was['build']:
            return ('the user\'s look says this build fails ("%s"): fix what they name, rebuild (engine, record, then `check`: the '
                    'verify makes the new build) and `check` asks them to look again. Leave their line as it is until then' % said)
        old = (' Their failing answer was about an earlier build: when they have looked at this one, replace the line `- Look: %s` with '
               'their new words' % said)
    drop_old_look(out)                               # made by an earlier version of the checks
    pics = glob.glob(os.path.join(out, '*_flip.gif')) + glob.glob(os.path.join(out, '*_before.png'))
    if pics and nexes and min(os.path.getmtime(p) for p in pics) < os.path.getmtime(nexes[0]):
        for p in glob.glob(os.path.join(out, '*_flip.gif')) + glob.glob(os.path.join(out, '*_before.png')) + \
                glob.glob(os.path.join(out, '*_after.png')):
            os.remove(p)                             # an older build's pictures: the user would look at the wrong build
    pairs = sorted(glob.glob(os.path.join(out, '*_flip.gif')))
    if not pairs and not glob.glob(os.path.join(out, '*_before.png')):
        try:
            if make is None:
                sys.path.insert(0, ROOT)
                from nexclash import looksbs as make_mod
                make = make_mod.make
            res = make(build_snapshot(ctx), [run['rzx']], out, build=nexes[0] if nexes else None, moments=1, say=lambda *a: None)
        except Exception as e:      # noqa: BLE001 - the pictures are help for the user's look, not a test
            res = {'emulator': 'not used: %s' % str(e)[:100], 'pairs': []}
        stamp_look(out)
        pairs = sorted(glob.glob(os.path.join(out, '*_flip.gif')))
        why = res.get('emulator') or ''
    else:
        why = ''
    if run.get('look_asked') != build:
        run['look_asked'] = build                    # the build these pictures show: a failing answer is about it
        save(ctx['rundir'], run)
    ask = 'Ask the user: "same scenery, figures and colours? what differs? pass or fail?"'
    note = 'Write their answer as %s in games/%s.md. %s. Never answer for them.%s' % (bulkmode.LOOK_FORM, ctx['slug'], bulkmode.LOOK_ASK, old)
    if pairs:
        raise Need('look: %s flips between the original (before) and the build (after); the two PNGs beside it are the same pair. %s %s'
                   % (pairs[0], ask, note))
    raise Need('look: only the before picture exists (%s; %s: the after one needs an emulator). Ask the user to run %s in an emulator and '
               'compare it with that picture: "same scenery, figures and colours? what differs? pass or fail?" %s' % (
                   (glob.glob(os.path.join(out, '*_before.png')) or [out])[0], why or 'no emulator',
                   nexes[0] if nexes else 'FOLDER/out/*.nex', note))


def _from_recording(ctx, at):
    """What a person's recording says of the pace inputs (nexclash/recorded.py inputs()), {} when there is none or no pass
    address. Read once, kept in FOLDER/pace/recorded.json while the recording and the pass address stay."""
    path = ctx['run'].get('rzx')
    if not at or not _person_rzx(ctx) or not os.path.isfile(path):
        return {}
    sys.path.insert(0, ROOT)
    from nexclash import pacerun, recorded
    key = [os.path.getsize(path), int(os.path.getmtime(path)), at, recorded.VERSION]
    cache = os.path.join(ctx['rundir'], 'pace', 'recorded.json')
    try:
        kept = json.load(open(cache, encoding='utf-8'))
        if kept.get('key') == key:
            return kept['inputs']
    except (OSError, ValueError, KeyError, AttributeError):
        pass
    try:
        got = recorded.inputs(recorded.read(path, pacerun.addr(at)))
    except Exception as e:          # noqa: BLE001 - a recording the replay cannot read gives nothing
        why = 'the recording was not read: %s' % str(e)[:100]
        got = dict(start=None, start_why=why, keys=None, keys_why=why)
    os.makedirs(os.path.dirname(cache), exist_ok=True)
    with open(cache, 'w', encoding='utf-8') as f:
        json.dump({'key': key, 'inputs': got}, f, indent=1)
    return got


def _pace_from(ctx, read=None):
    """The one source of the pace inputs -> (start keys, held keys or None, pass address text, [lines that say where each came
    from]). The notes' lines win, then `--start-key`, then a person's recording, then the machine player's findings."""
    text, found = _notes(ctx) or '', _discover(ctx)
    at = _note_line(text, 'Pace pass')
    start = _note_line(text, 'Pace start') or ctx['run'].get('start_key')
    keys = _note_line(text, 'Pace keys') or None
    if _note_line(text, PLAY_STATE):                    # both builds stand in play already: `Pace start` is for their start-up alone (_startup)
        more = [] if keys else (read or _from_recording)(ctx, at).get('keys') or []
        return '', keys or ', '.join(more) or None, at, ['no start keys: the builds start in play (`- %s:`)' % PLAY_STATE] + (
            ['play keys from the recording: %s' % ', '.join(more)] if more else [])
    said = []
    got = {} if start and keys else (read or _from_recording)(ctx, at)
    for name, given, value, why in (('start keys', start, got.get('start'), got.get('start_why')),
                                    ('play keys', keys, ', '.join(got.get('keys') or []), got.get('keys_why'))):
        if not given and value:
            said.append('%s from the recording: %s' % (name, value))
        elif not given and why:
            said.append('%s not from the recording: %s' % (name, why))
    start = start or got.get('start') or found.get('start', '')
    keys = keys or ', '.join(got.get('keys') or []) or ','.join(str(found.get('inputs', '')).split()[:2]) or None
    return start, keys, at, said


PLAY_STATE = 'Play state'


def _site_rows(ctx):
    """The sites table's rows as nexclash/playstate.py words() reads them: [{a, n, name}]"""
    try:
        with open(os.path.join(ROOT, 'docs', 'sites', '%s.json' % ctx['slug']), encoding='utf-8') as f:
            rows = json.load(f).get('sites') or []
        num = lambda v: v if isinstance(v, int) else int(str(v), 0)
        return [dict(a=num(r['addr']), n=max(1, len(str(r.get('bytes') or '').replace(' ', '')) // 2), name=r.get('name')) for r in rows if r.get('addr')]
    except (OSError, ValueError, TypeError, AttributeError):
        return []


def _play(ctx, make=None):
    """The notes' `- Play state:` -> None without the line, else (what nexclash/playstate.py files() made: the state as a .z80, {finished build:
    the same build standing in play}, lines; or None, why it is not honoured). Asked of the files each time: they are made once for a build."""
    said = _note_line(_notes(ctx) or '', PLAY_STATE)
    if not said:
        return None
    sys.path[:0] = [ROOT] if ROOT not in sys.path else []
    from nexclash import pacerun, playstate
    line, why = playstate.setting(said)
    if why:
        return None, why
    try:
        at = pacerun.addr(_note_line(_notes(ctx) or '', 'Pace pass') or '')
    except ValueError:
        at = None
    if not at or not ctx['run'].get('rzx'):
        return None, '`- %s:` needs a `- Pace pass:` address and the run\'s recording: the state is a pass of it' % PLAY_STATE
    if at == line['start']:
        return None, '`- %s:`: the start address is the `Pace pass` itself: name code of the first question or menu' % PLAY_STATE
    plain = bulkmode.plain_builds(os.path.join(ctx['rundir'], 'out'))
    try:
        got = (make or playstate.files)(build_snapshot(ctx), ctx['run']['rzx'], plain[:1],
                                        [f for f in sum(_out_nexes(ctx['rundir']), []) if f not in plain[:1]], line['frame'], at,
                                        os.path.join(ctx['rundir'], 'state'), _site_rows(ctx))
    except Exception as e:          # noqa: BLE001 - no state, no judgement: said, never the title in its place
        return None, '`- %s:` is not honoured: %s' % (PLAY_STATE, str(e)[:300])
    if got['problems']:
        return None, '`- %s:` is not honoured: %s' % (PLAY_STATE, '; '.join(got['problems'][:3])[:400])
    return got, None


def _in_play(ctx, nex=None, play=None):
    """(snapshot, original, build, why) for a run that judges play: the run's own files, or with `- Play state:` those that stand in play (the
    original is then the plain build with the same state). original None: the snapshot, or what `- Pace original:` names."""
    play = play or _play(ctx)
    if play is None:
        return build_snapshot(ctx), None, nex, None
    got, why = play
    if why:
        return None, None, None, why
    plain = os.path.basename(bulkmode.plain_builds(os.path.join(ctx['rundir'], 'out'))[0])
    if nex and os.path.basename(nex) not in got['nex']:
        return None, None, None, '`- %s:`: %s is not in FOLDER/out: no state was put into it' % (PLAY_STATE, os.path.basename(nex))
    return got['snapshot'], got['nex'][plain], got['nex'][os.path.basename(nex)] if nex else None, None


def _startup(ctx, nex, dry=None, reach=None):
    """With `- Play state:`: the finished build's own start-up, judged apart: with the `- Pace start:` keys, then none, it comes to the start address
    of that line, as the original does. reach: also in the emulator (bulkmode.jnext_reach). -> why not, or None"""
    from nexclash import playstate
    line, why = playstate.setting(_note_line(_notes(ctx) or '', PLAY_STATE))
    if why:
        return why
    text, snap, at = _notes(ctx) or '', build_snapshot(ctx), '0x%04X' % line['start']
    start, more = _note_line(text, 'Pace start') or ctx['run'].get('start_key') or '', {}
    if _note_line(text, bulkmode.PACE_ORIGINAL):
        orig, why = bulkmode.pace_original(os.path.join(ctx['rundir'], 'out'), text, snap, start, _note_line(text, 'Pace pass'))
        if why:
            return why
        more = {'orig': orig}
    if reach:
        got = reach(more.get('orig') or snap, nex, start, [], at, os.path.join(ctx['rundir'], 'precheck', 'start', os.path.splitext(os.path.basename(nex))[0]))
        return '; '.join(got['problems']) or None
    from nexclash import pacerun
    try:
        probs, _ = (dry or pacerun.dry_run)(snap, nex, start, [], line['start'], (), pacerun.DRY_FRAMES, **more)
    except pacerun.Refused as e:
        return str(e)
    return probs[0] if probs else None


def _pace_inputs(ctx):
    """(start keys, held keys or None, pass address text): the pace report's inputs, which the bulk look reuses (_pace_from)."""
    return _pace_from(ctx)[:3]


def _held(keys):
    """`Pace keys` text -> the list every pace path holds (nexclash/pacerun.py held_keys), None: the default ones."""
    sys.path.insert(0, ROOT)
    from nexclash import pacerun
    return pacerun.held_keys(keys)


def _start_given(ctx):
    """The start schedule pace and the look use was given: the notes' `Pace start` line, the run's `--start-key`, or the keys a
    person's recording pressed before play."""
    text = _notes(ctx) or ''
    return bool(_note_line(text, 'Pace start') or ctx['run'].get('start_key')
                or _from_recording(ctx, _note_line(text, 'Pace pass')).get('start'))


NEX_SP_STEP = 'every .nex in FOLDER/out has its header stack pointer in RAM'


def _nex_sp(ctx):
    sys.path.insert(0, ROOT)
    from nexclash import z80tonex
    bad = []
    for p in sorted(sum(_out_nexes(ctx['rundir']), [])):
        with open(p, 'rb') as f:
            why = z80tonex.sp_problem(f.read(16))
        if why:
            bad.append('%s: %s' % (os.path.basename(p), why))
    return '; '.join(bad) or None


def _out_nexes(rundir):
    """FOLDER/out's builds: (sprite builds, plain builds)."""
    found = glob.glob(os.path.join(rundir, 'out', '*.nex'))
    return sorted(f for f in found if f.endswith('_sprites.nex')), sorted(f for f in found if not f.endswith('_sprites.nex'))


def dry_run(ctx, nex=None, start=None, keys=None, at=None, frames=None, dry=None):
    """The pace inputs tried in the simulator (nexclash/pacerun.py dry_run): the notes' lines unless given. -> (problems,
    lines). A 128K original runs with its paging for the pass counts (the emulator meter step measures its pace)."""
    sys.path.insert(0, ROOT)
    from nexclash import pacerun
    s0, k0, a0, said = _pace_from(ctx)
    start, keys, at = s0 if start is None else start, k0 if keys is None else keys, a0 if at is None else at
    try:
        at = pacerun.addr(at) if at else None
    except ValueError as e:
        return ['`Pace pass`: %s' % e], []
    try:
        sites = json.load(open(os.path.join(ROOT, 'docs', 'sites', '%s.json' % ctx['slug']), encoding='utf-8')).get('sites') or []
    except (OSError, ValueError, AttributeError):
        sites = []
    whole, more, play = nex, {}, _play(ctx)
    snap, orig, nex, why = _in_play(ctx, nex, play)
    if why:
        return [why], []
    if play:
        more, start = {'orig': orig}, ''
        said = said + play[0]['lines'] + ['the original is the plain build with the same state']
        why = _startup(ctx, whole or bulkmode.plain_builds(os.path.join(ctx['rundir'], 'out'))[0], dry) if not dry else None
        said.append('start-up, judged apart by keys: %s' % (why or 'the first question or menu is reached'))
        if why:
            return ['start-up (from the build\'s own start, `- %s:`): %s' % (PLAY_STATE, why)], ['Dry run: %s' % s for s in said]
    elif bulkmode.field(_notes(ctx) or '', bulkmode.PACE_ORIGINAL):     # a tape or disk game: the plain build stands for the original
        orig, why = bulkmode.pace_original(os.path.join(ctx['rundir'], 'out'), _notes(ctx), snap, start or '', at)
        if why:
            return [why], []
        more = {'orig': orig}
        said = said + ['the original is %s (`- %s:`); %s' % (os.path.basename(orig), bulkmode.PACE_ORIGINAL,
                                                             bulkmode.plain_changes(snap, orig, _site_rows(ctx)))]
    try:
        problems, lines = (dry or pacerun.dry_run)(snap, nex, start, _held(keys), at,
                                                   pacerun.site_addrs(sites), frames or pacerun.DRY_FRAMES,
                                                   *([] if dry else [os.path.join(ctx['rundir'], 'dryrun')]), **more)
        if not more and problems and problems[0].startswith('original:'):
            problems = [problems[0] + bulkmode.pace_original_hint(snap, start or '', at)] + problems[1:]
        if problems and not play:
            problems = [problems[0] + _own_keys(ctx, snap, nex, at, start, keys, dry)] + problems[1:]
        return problems, ['Dry run: %s' % s for s in said] + lines
    except pacerun.BadKey as e:
        return ['the keys: %s' % e], []
    except pacerun.Refused as e:
        return [], ['Dry run: not run in the simulator: %s (the emulator meter step measures the pace)' % e]


def _own_keys(ctx, snap, nex, at, start, keys, dry=None):
    """A dry run that missed play, and a person's recording: the keys the recording itself pressed, tried the same way ->
    words for the fault line ('' when there is nothing else to propose)."""
    if at is None or not ctx.get('run'):
        return ''
    got = _from_recording(ctx, '0x%04X' % at)
    if not got.get('start'):
        return '. The recording gives no start keys: %s' % got['start_why'] if got.get('start_why') else ''
    from nexclash import pacerun
    held = ', '.join(got.get('keys') or []) or keys
    tried = []
    for what, own in (('own start keys', got['start']), ('opening presses, moved to frame 30,', got.get('opening'))):
        if not own or pacerun.start_keys(own) == pacerun.start_keys(start or '') and _held(held) == _held(keys):
            continue
        try:
            bad, _ = (dry or pacerun.dry_run)(snap, nex, own, _held(held), at, (), pacerun.DRY_FRAMES)
        except (pacerun.Refused, ValueError):
            continue
        line = '`- Pace start: %s`%s' % (own, ' and `- Pace keys: %s`' % held if held else '')
        if not bad:
            return '. The recording\'s %s reach play: %s' % (what, line)
        tried.append(line)
    return '. The recording\'s own keys were tried and miss it too: %s' % '; '.join(tried) if tried else ''


def _b2_dry(ctx, build=False, dry=None):
    """B2's first step (the original) and the step after the build reaches FOLDER/out (build=True): the pace inputs reach
    play and the pass address runs often. Bulk: a problem is a FAIL with its reason (a notes fix: no attempt, no park); a
    missing `Pace start:` line too. Single: a report."""
    if ctx.get('preview'):
        return None
    bulk = _bulk(ctx) is not None
    if bulk and not _start_given(ctx):
        return ('dry run: the notes need `- Pace start: <keys>` (the keys that start a game from the title and leave any screen '
                'after it, e.g. `SPACE then ENTER`, `K:FIRE then 0` or `5-9:ENTER; 40-47:ENTER`) and `- Pace pass: 0xADDR`; try '
                'them with `python tools/runner.py -d FOLDER dryrun --start KEYS --pass ADDR`')
    nex = None
    if build:
        sprites, plain = _out_nexes(ctx['rundir'])
        nex = (sprites + plain or [None])[0]
        if nex is None:
            return 'dry run: no build in %s' % os.path.join(ctx['rundir'], 'out') if bulk else None
    probs, lines = dry_run(ctx, nex, dry=dry)
    ctx.setdefault('report', []).extend(lines + ['  dry run: ' + p for p in probs])
    if probs and bulk:
        return 'dry run: %s. Try keys with `python tools/runner.py -d FOLDER dryrun --start KEYS --pass ADDR`' % probs[0]
    return None


def _outputs_too(got, out):
    """The build's own list of its outputs and options (NAME_outputs.json, beside its .nex files) goes with them: the rule stamp
    (tools/marks.py) reads the options there. An older build's list does not stay."""
    lists = {os.path.basename(p): p for f in got for p in glob.glob(os.path.join(glob.escape(os.path.dirname(os.path.abspath(f))), '*_outputs.json'))}
    for old in glob.glob(os.path.join(glob.escape(out), '*_outputs.json')):
        if os.path.basename(old) not in lists:
            os.remove(old)
    for name, p in lists.items():
        if os.path.abspath(p) != os.path.abspath(os.path.join(out, name)):
            shutil.copyfile(p, os.path.join(out, name))


def _b2_out(ctx):
    """FOLDER/out gets the newest verify run's .nex files and their list of options: the build of this checkout, which selftest has just compared with
    the record's MD5s. A B1 build left there was what the pace and the look steps measured (a pass on a stale build)."""
    if ctx.get('preview'):
        return None
    got = []
    for d in _verify_folders(ctx)[:1]:
        got = sorted(glob.glob(os.path.join(d, '**', 'verify', '*.nex'), recursive=True))
    if not any(f.endswith('_sprites.nex') for f in got):
        return ('no *_sprites.nex in the verify run\'s folder (%s): the pace and look steps need this checkout\'s sprite build'
                % (_verify_folders(ctx)[:1] or ['none found']))
    try:
        rec = json.load(open(os.path.join(ROOT, 'docs', 'records', '%s.json' % ctx['slug']), encoding='utf-8'))
        want = {o.get('file'): o.get('md5') for o in (rec.get('outputs') or {}).values()}
    except (OSError, ValueError, AttributeError):
        want = {}
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    out = os.path.join(ctx['rundir'], 'out')
    os.makedirs(out, exist_ok=True)
    for old in glob.glob(os.path.join(out, '*.nex')):
        if os.path.basename(old) not in {os.path.basename(f) for f in got}:
            os.remove(old)                           # an older build under another name
    for f in got:
        name = os.path.basename(f)
        if want.get(name) and md5(f) != want[name]:
            return '%s of the verify run (MD5 %s) is not the record\'s (%s): run mkrecord.py again' % (name, md5(f)[:8], want[name][:8])
        dst = os.path.join(out, name)
        if not (os.path.exists(dst) and md5(dst) == md5(f)):
            shutil.copyfile(f, dst)                  # a new file time: the pace report and the pictures are made again
    _outputs_too(got, out)
    ctx.setdefault('report', []).append('FOLDER/out: %s (the verify run\'s build)' % ', '.join(
        '%s %s' % (os.path.basename(f), md5(f)[:8]) for f in got))
    return None


def _emu_play(ctx):
    """[snapshot, plain build, sprite build] that stand in play, for the emulator meter ([] without `- Play state:`). Not honoured: a name that
    is no file, which the meter reports as not measured."""
    if not _note_line(_notes(ctx) or '', PLAY_STATE):
        return []
    snap, orig, nex, why = _in_play(ctx, (_out_nexes(ctx['rundir'])[0] or [None])[0])
    return [str(snap), str(orig), str(nex)] if not why and nex else [why or 'no sprite build', '', '']


def _emu_pace_argv(ctx):
    start, keys, at, said = _pace_from(ctx)
    play = _emu_play(ctx)
    if play:
        return ['tools/bulkmode.py', 'emupace', ctx['rundir'], build_snapshot(ctx), '--keys', keys or '', '--pass', at or '', '--state',
                _note_line(_notes(ctx) or '', 'Pace state') or '', '--constant', _note_line(_notes(ctx) or '', 'Pace constant') or '',
                '--play'] + play + [x for s in said for x in ('--said', s)]
    return ['tools/bulkmode.py', 'emupace', ctx['rundir'], build_snapshot(ctx), '--start', start or '', '--keys', keys or '',
            '--pass', at or '', '--state', _note_line(_notes(ctx) or '', 'Pace state') or '',
            '--constant', _note_line(_notes(ctx) or '', 'Pace constant') or ''] + (
                ['--recording', ctx['run']['rzx']] if _person_rzx(ctx) else []) + (
                    ['--original', _note_line(_notes(ctx) or '', bulkmode.PACE_ORIGINAL)]
                    if _note_line(_notes(ctx) or '', bulkmode.PACE_ORIGINAL) else []) + [x for s in said for x in ('--said', s)]


PACE_FIX_STEP = ('a pace below the %.2f minimum is a fix this run makes, never a question: make the hooks faster from '
                 'FOLDER/pace/PACE.txt (28 MHz hooks, routine-level pace windows padded to the original\'s time, caches; the overall '
                 'frame timing kept) and check again; still short after %d builds: the game is parked (exit 4). A third of the emulator run below it, the '
                 'whole run not: `- Pace third:` in the notes says drift or slow'
                 % (bulkmode.PACE_MIN, bulkmode.PACE_FIX_ROUNDS))
LOOK_BULK_STEP = ('bulk: the look judged by the agent, never the owner: the checklist a-%s (%s) measured on the plain and sprite '
                  'builds at the same moments, then one `- Look moment K:` line per moment from the pictures; a failing item is a '
                  'fault the run fixes (counted), a pass writes `- Look: agent-judged ...` (defer-to-owner) and the look owed for B3'
                  % (bulkmode.LOOK_ITEMS[-1][0], '; '.join('%s %s' % kv for kv in bulkmode.LOOK_ITEMS)))


PACE_PARK = 'still slower than the pace minimum'


def _loops_open(ctx):
    """pacerun.loops_open() on the run's snapshot, its survey and the game's sites (one of the three missing: nothing to say)."""
    from nexclash import loopcheck, pacerun
    try:
        js = json.load(open(os.path.join(_survey_dir(ctx), 'survey.json'), encoding='utf-8'))
        sites = json.load(open(os.path.join(ROOT, 'docs', 'sites', '%s.json' % ctx['slug']), encoding='utf-8'))['sites']
        sim, snap = pacerun.original_sim(build_snapshot(ctx), allow128=True)
    except Exception:           # noqa: BLE001 - a missing or unreadable input is another step's fail
        return None
    at, big = _pace_inputs(ctx)[2], js.get('machine') == '128K'
    return pacerun.loops_open([sim.memory[i] for i in range(0x10000)], set(pacerun.site_addrs(sites)), loopcheck.ran_flags(
        [js.get('executed')], big, snap.out7ffd & 7 if big else 0), pacerun.addr(at) if at else None, _notes(ctx) or '')


def _b2_pace_fix(ctx):
    """B2, both modes: a pace under the minimum FAILs (not counted) with the PACE.txt plan, the verify rebuilds and the pace is
    measured again; after PACE_FIX_ROUNDS builds still short the game is parked (owner, 2026-12-22: "0.96 should be the minimum,
    flat"): no slower build goes on. An unpark gives it its rounds again. A third of the emulator run below the minimum stops
    here, not counted, until the notes explain it (bulkmode.thirds_open). A pace no meter gave is not held here (bulk's look
    faults it; single reports it)."""
    if ctx.get('preview'):
        return None
    sprites, _ = _out_nexes(ctx['rundir'])
    drift = bulkmode.drift_open(ctx['rundir'], bulkmode._md5(sprites[0]) if sprites else None, _notes(ctx) or '', *_sim(ctx))
    if drift:
        raise Need(drift)
    pace, source, _ = _worst_pace(ctx)
    run = ctx['run']
    try:
        jl = open(os.path.join(ctx['rundir'], 'journal.jsonl'), encoding='utf-8').read().splitlines()
    except OSError:
        jl = []
    since = (run.get('pace_fix') or {}).get('since') or ''              # the last unpark of such a park: earlier builds are done with
    jl = [l for l in jl if not since or (re.search(r'"time": "([^"]+)"', l) or [0, ''])[1] > since]
    state, verdict, n = bulkmode.pace_fix(run.get('pace_fix'), bulkmode._md5(sprites[0]) if sprites else None, pace,
                                          earlier=bulkmode.earlier_speed_builds(jl, ctx.get('stage') or 'B2'))
    if state != run.get('pace_fix'):
        run['pace_fix'] = state
        save(ctx['rundir'], run)
    if verdict == 'ok':
        need = bulkmode.emu_needed(pace, source, bulkmode.sim_kind(ctx['rundir']))
        if need and _bulk(ctx) is not None:
            return NotCounted(need)
        if need:
            print('WARNING: %s' % need)
        return bulkmode.thirds_open(ctx['rundir'], _notes(ctx) or '') or _loops_open(ctx)
    _speed_flag(ctx, pace, source)
    if verdict == 'park':
        _park_question(ctx, ['%s: pace %.4f (%s) after %d builds of faster hooks, minimum %.2f. The game stops here; an unpark with '
                             'another way to make it faster gives it %d more builds' % (PACE_PARK, pace, source, n, bulkmode.PACE_MIN, n)])
    return ('pace fix, round %d of %d (a fix this run makes, not a question): pace %.4f (%s) is below the %.2f minimum. Make the '
            'hooks faster from the correction plan in %s: the hooks at 28 MHz, routine-level pace windows padded to the original\'s '
            'time, caches; keep the overall frame timing. Then check again: the verify rebuilds and the pace is measured again'
            % (n, bulkmode.PACE_FIX_ROUNDS, pace, source, bulkmode.PACE_MIN, os.path.join(ctx['rundir'], 'pace', 'PACE.txt')))


def _b2_look_bulk(ctx, capture=None):
    """Bulk B2: the look judged by the agent in place of the stop for the owner (2026-12-21). The checklist (bulkmode.LOOK_ITEMS)
    is measured; a failing item is a Fault (counted: the run fixes it within its attempts). Then the agent's own line per
    moment (`- Look moment K: ...`, from the pictures; "fault: ..." is a fault). A pass writes `- Look: agent-judged ...;
    defer-to-owner` and `- Look owed:` (B3 waits for the owner's look). The owner's own passing Look line still wins."""
    if ctx.get('preview'):
        return None
    notes = _notes(ctx) or ''
    if owner_look_state(notes, ctx['run'])[0] == 'ok':
        return None
    ans = _bulk(ctx)
    out = os.path.join(ctx['rundir'], 'look')
    sprites = _out_nexes(ctx['rundir'])[0]
    if not sprites:                                  # a notes or build fix, not a question for the owner
        return 'look: no sprite build (*_sprites.nex) in %s to look at' % os.path.join(ctx['rundir'], 'out')
    if not _start_given(ctx):                       # both builds must leave the title the same way: the notes name the keys
        return ('look: start keys needed: the notes need a `- Pace start: <keys>` line (the keys that start a game from the title) '
                'before the picture checks can run; try them with `python tools/runner.py -d FOLDER dryrun --start KEYS`')
    start, keys, at = _pace_inputs(ctx)
    try:
        sys.path.insert(0, ROOT)
        from nexclash import figmask, pacerun
        at = pacerun.addr(at) if at else bulkmode.pace_pass(ctx['rundir'])
    except ValueError as e:
        return 'look: `Pace pass`: %s' % e
    masks = figmask.game_mask_lines(notes)[0]
    before = bulkmode.plain_builds(os.path.join(ctx['rundir'], 'out'))      # never one of our sprite builds as "before"
    original = bulkmode.pace_original_line(notes)
    snap, plain_in, sprite_in, why = _in_play(ctx, sprites[0])
    if why:
        return 'look: not judged: %s' % why
    if plain_in:                                        # `- Play state:`: both builds stand in play
        before = [plain_in]
    elif original:
        why = bulkmode.pace_original(os.path.join(ctx['rundir'], 'out'), '- %s: %s' % (bulkmode.PACE_ORIGINAL, original),
                                     build_snapshot(ctx), start or '', at)[1]
        if why:
            return 'look: not judged: %s' % why
    elif not before:
        hint = bulkmode.pace_original_hint(build_snapshot(ctx), start or '', at)
        if hint:
            return 'look: not judged: there is no plain build and no usable original%s' % hint
    played = {'recording': ctx['run']['rzx']} if _person_rzx(ctx) and not plain_in else {}     # moments along the player's route
    if plain_in:
        played['in_play'] = True
    if ctx['run'].get('rzx'):
        played['colours_from'] = ctx['run']['rzx']      # item f: the original's colours, whoever recorded it
    short, why = bulkmode.look_window(notes)            # a random game: both sides play the same scene only at first
    if why:
        return 'look: not judged: %s' % why
    try:
        take = capture or bulkmode.capture
        shots = (functools.partial(bulkmode.within, short, take) if short else take)(
            snap, before[0] if before else None, sprite_in, start, _held(keys), at=at, mask_lines=masks, **played)
        drop_old_look(out)
        bulkmode.write_pictures(shots, out)
        stamp_look(out)
    except Exception as e:      # noqa: BLE001 - a picture that cannot be made is a fault for the run, not a question
        return Fault('look fault (a: the picture checks could not run): %s' % str(e)[:200])
    ctx['look_shots'] = shots
    ctx['pace_worst'], source, pace_why = _worst_pace(ctx)   # the worse of the simulator's and the emulator meter's
    _speed_flag(ctx, ctx['pace_worst'], source)
    see, why = bulkmode.see_through_setting(notes)  # per game, from the original's evidence (A1); the default is solid
    no_spr = bulkmode.no_sprite_route(notes)       # a route that converts no figure (notes: the sprite defaults not covered)
    bulkmode.mark_overlay(shots, notes)              # A223: a Layer 2 line overlay (Default 1 not covered) has no figure to mask
    bulkmode.engine_pictures(shots, _engine_module(ctx['slug']), build_snapshot(ctx))      # figures put together at build time: their bodies (item h)
    bulkmode.name_figures(shots, _figure_roles(ctx['slug']))     # Layer 2 figures by their kinds' palette entries, where the engine names them
    na = bulkmode.NO_SPRITE_NA if no_spr else ()
    _, gwhy = bulkmode.figure_colours_setting(notes)     # the game writes its figures' own colours (owner rule 2026-12-22)
    kept, kwhy = bulkmode.attribute_squares_setting(notes)  # an item that cannot be converted keeps its attribute squares
    items, lines = bulkmode.judge_items(shots, ctx['pace_worst'], ans, pace_why, see, no_spr, bulkmode.figure_colours_kind(notes), kept and not kwhy, notes)
    if ctx.get('pace_apart'):                       # precheck --only look: the speed has its own step
        items['a'] = [t for t in items['a'] if not t.startswith('pace not measured')]
    if why:
        items['c'].insert(0, why)
    if gwhy:
        items['f'].insert(0, gwhy)
    if kwhy:
        items['g'].insert(0, kwhy)
    faults = [(k, t) for k, _ in bulkmode.LOOK_ITEMS for t in items[k]]
    md5 = bulkmode._md5(sprites[0])
    jpath = os.path.join(out, 'bulk_look.json')
    try:
        was = json.load(open(jpath, encoding='utf-8'))
    except (OSError, ValueError):
        was = {}
    got, missing = bulkmode.moment_lines(notes, len(shots))
    used = shots[0].get('keys') if shots and isinstance(shots[0], dict) else None
    few = None if no_spr else bulkmode.few_pictures(shots, notes)
    with open(jpath, 'w', encoding='utf-8') as f:
        json.dump({'lines': lines, 'faults': ['%s: %s' % kt for kt in faults], 'items': items, 'not_judged': items.not_judged(na), 'unsure': items.unsure, 'player_colour': items.player,
                   'frames': [s['frame'] for s in shots], 'keys': used, 'pictures': bulkmode.repeats(shots)[1],
                   'pace': ctx['pace_worst'], 'pace_source': source, 'plain': os.path.basename(before[0]) if before else None,
                   'sprites': os.path.basename(sprites[0]), 'md5': md5, 'moments': was.get('moments'),
                   'moments_md5': was.get('moments_md5')}, f, indent=1)      # the agent's lines of the last build that passed
    if used:
        lines.append('LOOK KEYS: %s' % used)
    ctx.setdefault('report', []).extend(lines)
    lost = bulkmode.not_reached(items)
    if lost and plain_in:
        return NotCounted('look: both sides stand in play (`- %s:`) and no moment tells the build\'s figures from the original\'s: they are not shown by the build, or none '
                          'is in view and nothing moves there: look at %s, then repair the build or name another frame and keys that move something (`- Pace keys:`): %s' % (
                              PLAY_STATE, out, lost[:200]))
    if lost:                                         # A230 (rebelstar B2): no figure reached, no build judged
        return NotCounted('look not reached (the moments show no figure: the start keys never bring one on screen): %s. Give '
                          'start keys that reach play (`- Pace start:`; try them with `%s tools/runner.py -d FOLDER dryrun --start '
                          'KEYS`)' % (lost[:300], PY))
    if ctx['pace_worst'] is None and not ctx.get('pace_apart') and str(pace_why or '').startswith((bulkmode.EMU_UNSET, bulkmode.EMU_NOT_STARTED)):
        return NotCounted('look: the pace is the emulator meter\'s and it could not run: %s' % pace_why)
    stale = was.get('moments') and was.get('moments_md5') not in (None, md5) and \
        {str(k): v for k, v in got.items()} == was.get('moments')
    ctx['look_passed'], ctx['look_few'] = bulkmode.passed_words(items, na), few and 'the look shows %s (pictures in %s)' % (few, out)
    if ctx.get('precheck'):                          # precheck: the measured checklist; the moment lines it only asks for
        if not faults and (missing or stale):
            ctx['look_lines'] = ('look at the %d moments in %s now and write their `- Look moment K:` lines before `check`: %s' % (
                len(shots), out, 'they are from the build before this one' if stale and not missing else 'missing: %s' % ', '.join(map(str, missing))))
        return Fault('look fault, item %s: %s' % (faults[0][0], faults[0][1][:300])) if faults else None
    if faults:
        return Fault('look fault, item %s (a fix for this run, not a question; pictures in %s): %s' % (faults[0][0], out, faults[0][1][:300]))
    nc = bulkmode.not_comparable(shots)              # no moment shows the original's screen: neither a pass nor a counted fault
    if nc:
        return 'look: %s (pictures in %s; the LOOK ALIGN lines say how each moment was aligned)' % (nc, out)
    if few:
        return NotCounted(ctx['look_few'])
    if missing or stale:
        return ('look: the measured checklist passed (%s); now look at the pictures yourself (%s, bulk_mK_flip.gif) and write one line '
                'per moment in games/%s.md: `- Look moment K: <same room? every figure solid, the front one in front, colours clear, '
                'nothing left behind>` for K = 1..%d (%s). A line that starts with "fault:" is a fault to fix. Then check again'
                % (bulkmode.checklist_text(items, see, na), out, ctx['slug'], len(shots),
                   'the lines are from the build before this one' if stale and not missing else 'missing: %s' % ', '.join(map(str, missing))))
    bad = [k for k, t in sorted(got.items()) if t.lower().startswith('fault')]
    if bad:
        return Fault('look fault, the agent\'s line for moment %d (a fix for this run): %s' % (bad[0], got[bad[0]][:300]))
    d = json.load(open(jpath, encoding='utf-8'))
    d.update(moments={str(k): v for k, v in got.items()}, moments_md5=md5)
    json.dump(d, open(jpath, 'w', encoding='utf-8'), indent=1)
    pace = 'pace %s (%s)' % ('not measured' if ctx['pace_worst'] is None else '%.2f' % ctx['pace_worst'], source)
    notes = _notes(ctx) or notes                    # the speed revisit line may have been written above
    notes = bulkmode.put_look(notes, bulkmode.agent_look_line(now()[:10], items, len(shots), pace, na))
    _write_notes(ctx, bulkmode.put_owed(notes, bulkmode.owed_line(now()[:10], 'B2 passed on the agent-judged look (%d moments, %s; '
                                                                   'pictures in the run folder\'s look/); B3 waits for the owner\'s look' % (len(shots), pace))))
    ctx['run']['look_owed'] = now()
    save(ctx['rundir'], ctx['run'])
    return None


# --- checks from real trials (tools/trialchecks.py): the IM 2 vector, the approved defaults, negative controls that count,
# and what the recording covered. Each is a file or text test: a fail here counts no attempt. ---
import trialchecks  # noqa: E402


def _survey_js(ctx):
    try:
        return json.load(open(os.path.join(_survey_dir(ctx), 'survey.json'), encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def _snap_states(ctx):
    """[(label, snapshot)]: the run's snapshot and the snapshots inside its recording (each has .im and .i)."""
    out = []
    try:
        from skoolkit.snapshot import Snapshot
    except ImportError:
        return out
    snap, rzx = ctx['run'].get('snapshot'), ctx['run'].get('rzx')
    if snap and os.path.isfile(snap):
        try:
            out.append(('the snapshot %s' % os.path.basename(snap), Snapshot.get(snap)))
        except Exception:       # noqa: BLE001 - a snapshot this reader cannot open: the survey's replay still says
            pass
    if rzx and os.path.isfile(rzx):
        try:
            import skoolkit.rzxplay as rz
            snaps = [b.obj for b in rz.parse_rzx(rzx) if isinstance(b.obj, Snapshot)]
            out += [('the recording\'s snapshot %d' % (k + 1), s) for k, s in enumerate(snaps)]
        except Exception:       # noqa: BLE001
            pass
    return out


def _hook_blocks(ctx):
    """[(block, start, bytes)] of the game's hook source (docs/profiles/<slug>.json `hooks`): assembled as
    tools/asm2profile.py does; without the assembler, the profile's own blocks and symbols."""
    try:
        prof = json.load(open(os.path.join(ROOT, 'docs', 'profiles', '%s.json' % ctx['slug']), encoding='utf-8'))
    except (OSError, ValueError):
        return []
    out = []
    for key, h in prof.items() if isinstance(prof, dict) else ():
        if not (key == 'hooks' or key.endswith('_hooks')) or not isinstance(h, dict) or not h.get('source'):
            continue
        src = os.path.join(ROOT, h['source'])
        try:
            text = open(src, encoding='utf-8', errors='replace').read()
        except OSError:
            continue
        blocks = {k: bytes.fromhex(v) for k, v in h.items() if k not in ('source', 'assembled_with', 'sites')
                  and isinstance(v, str) and re.fullmatch(r'(?:[0-9A-Fa-f]{2})+', v)}
        syms = {}
        for k, v in (h.get('syms') or {}).items():
            try:
                syms[k] = int(str(v), 16)
            except ValueError:
                pass
        try:
            import asm2profile
            defs = list(h.get('defines', ())) + (asm2profile.sitetable.load(h['sites']).defines() if h.get('sites') else [])
            for d in defs:
                n, _, v = str(d).partition('=')
                syms.setdefault(n, trialchecks.evaluate(v or '1', {}))
            got, full = asm2profile.assemble(src, asm2profile.sjasm.find(), defs)
            blocks.update(got)
            syms.update(full)
        except Exception:       # noqa: BLE001 - no assembler, or the source does not assemble now: the profile's blocks
            pass
        out += trialchecks.placed_blocks(text, blocks, {k: v for k, v in syms.items() if v is not None})
    return out


def _original_byte(ctx):
    """-> f(addr): the byte the game has at addr (the ROM below 0x4000, else the snapshot), None when unknown."""
    try:
        sys.path.insert(0, ROOT)
        from nexclash import simrun
        from skoolkit import ROM48, ROM128, read_bin_file
        from skoolkit.snapshot import Snapshot
        snap = Snapshot.get(ctx['run']['snapshot'])
        mem = simrun.addr_view(snap)
        is128 = len(snap.ram(-1)) == 0x20000
        rom = read_bin_file(ROM128[1] if (getattr(snap, 'out7ffd', 0) or 0) & 0x10 else ROM128[0], 16384) if is128 else read_bin_file(ROM48, 16384)
    except Exception:           # noqa: BLE001 - unknown bytes: a hook byte there counts as a cover
        return lambda a: None
    return lambda a: rom[a] if a < 0x4000 else mem[a]


def _verify_folders(ctx):
    """The run folders of this stage's verify runs, newest first (selftest ends `SELFTEST ... (run folder, reports and logs: DIR)`)."""
    out = []
    logs = glob.glob(os.path.join(ctx['rundir'], 'logs', '%s-a*-s*.log' % ctx.get('stage', 'B2')))
    for p in sorted(logs, key=os.path.getmtime, reverse=True):
        for line in reversed(_log_lines(p)):
            m = re.match(r'SELFTEST \w+ \(run folder, reports and logs: (.+)\)\s*$', line.strip())
            if m:
                if os.path.isdir(m.group(1)) and m.group(1) not in out:
                    out.append(m.group(1))
                break
    return out


NOT_BUILD = ('*.md', 'docs/kb/*')        # files a verify's build and replay never read (notes, lessons): editing them keeps a reuse


# NEXCLASH_* settings a verify's result never depends on (speed, the emulator, who may fetch or push),
# and NEXCLASH_REFERENCE, which _verify_key reads itself; any other one counts
NOT_RESULT = ('NEXCLASH_WORKERS', 'NEXCLASH_SIMPOOL', 'NEXCLASH_ROM_PATHS_CACHE', 'NEXCLASH_JNEXT*', 'NEXCLASH_OVERSPEC_CORE',
              'NEXCLASH_MAINTAINER', 'NEXCLASH_SJASMPLUS_BUILD', 'NEXCLASH_SJASMPLUS_FETCH', 'NEXCLASH_REFERENCE')


def _tree_stamps(top):
    """Every file under top: its name, size and time."""
    out = []
    for d, dirs, files in os.walk(top):
        dirs.sort()
        for f in sorted(files):
            fs = os.stat(os.path.join(d, f))
            out.append('%s %d %d' % (os.path.relpath(os.path.join(d, f), top), fs.st_size, int(fs.st_mtime)))
    return out


def _settings_key(rec=None, env=None):
    """The lines of _verify_key for what lies outside the checkout: the installed version of every requirements.txt package,
    and each NEXCLASH_* setting that can change a result (NOT_RESULT: the others) with the file or folder it names. Of the
    recordings folder only the record's own recordings count: another game's new recording changes nothing here."""
    import importlib.metadata as md
    env = os.environ if env is None else env
    out = []
    try:
        reqs = open(os.path.join(ROOT, 'requirements.txt'), encoding='utf-8').read().splitlines()
    except OSError:
        reqs = []
    for line in reqs:
        m = re.match(r'\s*([A-Za-z0-9_.-]+)', line.split('#')[0])
        if m:
            try:
                out.append('package %s %s' % (m.group(1), md.version(m.group(1))))
            except md.PackageNotFoundError:
                out.append('package %s none' % m.group(1))
    for k in sorted(k for k in env if k.startswith('NEXCLASH_')):
        v = env[k]
        if not v or any(fnmatch.fnmatch(k, pat) for pat in NOT_RESULT):
            continue
        out.append('setting %s=%s' % (k, v))
        if k == 'NEXCLASH_RECORDINGS':
            for r in ((rec or {}).get('inputs') or {}).get('recordings') or []:
                p = os.path.join(v, *str(r.get('path') or '').split('/'))
                out.append('  %s %s' % (r.get('path'), os.path.getsize(p) if r.get('path') and os.path.isfile(p) else 'not there'))
        elif os.path.isfile(v):
            out.append('  sha1 %s' % hashlib.sha1(open(v, 'rb').read()).hexdigest())
        elif os.path.isdir(v):
            out += ['  ' + l for l in _tree_stamps(v)]
    return out


def _verify_key(ctx):
    """A226: the key of a quick verify's inputs: the record (its output MD5s and recipe), every file of the checkout the build
    can read (HEAD's blobs and the working tree's changes, notes and lessons left out: a notes fix is no new build), the
    reference files (names, sizes, times), the Python and what _settings_key() names (package versions, settings). None when git cannot say (then it always runs)."""
    h = hashlib.sha1()
    tree = _git('ls-tree', '-r', 'HEAD')
    st = _git('status', '--porcelain', '-uall', '-z')
    if tree.returncode or st.returncode:
        return None
    keep = lambda path: not any(fnmatch.fnmatch(path, pat) for pat in NOT_BUILD)
    for line in tree.stdout.splitlines():
        if keep(line.split('\t', 1)[-1]):
            h.update(line.encode('utf-8', 'replace') + b'\n')
    for ent in sorted(e for e in st.stdout.split('\0') if len(e) > 3):
        path = ent[3:]
        if keep(path):
            full = os.path.join(ROOT, path)
            h.update(ent.encode('utf-8', 'replace') + b'\0')
            if os.path.isfile(full):
                h.update(hashlib.sha1(open(full, 'rb').read()).digest())
    rec = os.path.join(ROOT, 'docs', 'records', '%s.json' % ctx['slug'])
    h.update(hashlib.sha1(open(rec, 'rb').read()).digest() if os.path.isfile(rec) else b'no record')
    ref = (_ref_env(ctx) or {}).get('NEXCLASH_REFERENCE') or os.environ.get('NEXCLASH_REFERENCE') or ''
    gd = os.path.join(ref, ctx['slug']) if ref else ''
    for l in _tree_stamps(gd) if gd and os.path.isdir(gd) else ():
        h.update((l + '\n').encode('utf-8', 'replace'))
    try:
        r = json.load(open(rec, encoding='utf-8'))
    except (OSError, ValueError):
        r = {}
    h.update('\n'.join(['%s|%s' % (sys.version.split()[0], ref)] + _settings_key(r if isinstance(r, dict) else {})).encode('utf-8', 'replace'))
    return h.hexdigest()


def _reuse_id(ctx, step):
    return '%s %s' % (ctx['stage'], ' '.join(step.argv or ()))


def reused_pass(ctx, step, run, key):
    """-> the log of the step's last pass when it may stand for this check (same key, the log still says it passed, its
    verify run folder and the .nex files the record names are still there with the record's MD5s), else None."""
    old = (run.get('reuse') or {}).get(_reuse_id(ctx, step))
    if not key or not old or old.get('key') != key or not os.path.isfile(old.get('log') or ''):
        return None
    text = '\n'.join(_log_lines(old['log']))
    if any(pat not in text for pat in step.need) or any(pat in text for pat in step.refuse):
        return None
    m = re.findall(r'SELFTEST \w+ \(run folder, reports and logs: (.+)\)\s*$', text, re.M)
    if not m or not os.path.isdir(m[-1].strip()):
        return None
    want = _record_nexes(ctx['slug'])
    got = {os.path.basename(f): f for f in glob.glob(os.path.join(m[-1].strip(), '**', 'verify', '*.nex'), recursive=True)}
    if not want:
        return None
    for name, md5 in want.items():
        if name not in got or hashlib.md5(open(got[name], 'rb').read()).hexdigest() != md5:
            return None
    return old['log']


def _build_files(ctx, pattern):
    """B1: the build in FOLDER/out; B2: the newest verify run's `verify` folder (and FOLDER/out when it has none). precheck
    --verify: the folder of its own run."""
    mine = ctx.get('verify_folder')
    if mine or ctx.get('stage') == 'B2':
        for d in [mine] if mine else _verify_folders(ctx)[:1]:
            got = sorted(glob.glob(os.path.join(d, '**', 'verify', pattern), recursive=True))
            if got:
                return got
    return sorted(glob.glob(os.path.join(ctx['rundir'], 'out', pattern)))


def _im2_vector(ctx, reports=True):
    """B1 / B2: with IM 2 the build's own bytes must not cover the two vector bytes the interrupt reads. reports=False:
    the hook source only (before a build: an old build's report is not this build's)."""
    if ctx.get('preview'):
        return None
    regs = trialchecks.im2_registers(_survey_js(ctx).get('interrupt_modes'), _snap_states(ctx))
    if not regs:
        return None
    texts = []
    for p in _build_files(ctx, '*_report.txt') if reports else []:
        try:
            texts.append(open(p, encoding='utf-8', errors='replace').read())
        except OSError:
            pass
    return trialchecks.im2_problem(regs, _hook_blocks(ctx), _original_byte(ctx), texts)


def _sites_rows(ctx):
    try:
        table = json.load(open(os.path.join(ROOT, 'docs', 'sites', '%s.json' % ctx['slug']), encoding='utf-8')).get('sites') or []
    except (OSError, ValueError, AttributeError):
        return []
    out = []
    for x in table:
        try:
            out.append((x.get('name', ''), _addr(str(x['addr'])) if x.get('addr') is not None and x.get('kind', 'code') == 'code' else None))
        except (ValueError, AttributeError, TypeError):
            pass
    return out


def _routine_rows(notes):
    return [(_addr(a), role) for a, role, _, _ in ROUTINE_LINE.findall(notes or '')]


def _b2_defaults(ctx):
    """B2: each default the user approved at A1 is listed as met or not met, from evidence (tools/trialchecks.py); an unmet
    one is named `- Default N: not covered: why` in the notes, or the stage fails."""
    if ctx.get('preview'):
        return None
    notes = _notes(ctx) or ''
    named = open_call_notes(notes)
    opens = [s for s in _open_list(ctx) if s.get('level') in NEED_DISPOSITION]
    calls = {r['routine']: [c['at'] for c in r.get('call_sites') or []] for r in _survey_js(ctx).get('routines') or []
             if isinstance(r.get('routine'), int)}
    rows = _sites_rows(ctx)
    labels, text = [], ''
    try:
        prof = json.load(open(os.path.join(ROOT, 'docs', 'profiles', '%s.json' % ctx['slug']), encoding='utf-8'))
        rows = rows + trialchecks.later_sites(prof)             # programs the game loads later
        src = (prof.get('hooks') or {}).get('source')
        text = open(os.path.join(ROOT, src), encoding='utf-8', errors='replace').read() if src else ''
        labels = re.findall(r'(?m)^([A-Za-z_][\w.]*):?(?=\s)', text)
    except (OSError, ValueError, AttributeError, TypeError):
        pass
    ev = {1: trialchecks.default1_evidence(_routine_rows(notes), rows, opens, {s: v[1] for s, v in named.items()}, calls),
          5: trialchecks.default5_evidence([n for n, _ in rows] + labels, text)}
    approved = _note_line(notes, 'Approved')
    if not approved_ok(approved) and ctx['run'].get('mode') == 'bulk':
        approved = (_bulk(ctx) or {}).get('words', '')          # the standing answers are the approved answer
    lines, fail = trialchecks.defaults_check(notes, approved, ev)
    ctx.setdefault('report', []).extend(lines)
    return fail.replace('<slug>', ctx['slug']) if fail else None


NEGATIVES_NEEDED = 3            # docs/stages/B2.md step 3: at least three detected negative controls


def _negatives(ctx, need=0):
    """B1 (need 0: a report) / B2 (need 3: a test): the negative controls the run's check status counts as caught, and how
    many of them count: only those whose unbroken build is clean over the same frames (tools/trialchecks.py)."""
    if ctx.get('preview'):
        return None
    files = _build_files(ctx, '*_checks.json')
    checks = []
    for p in files:
        try:
            checks += json.load(open(p, encoding='utf-8')).get('checks') or []
        except (OSError, ValueError, AttributeError):
            pass
    claimed, counted, why = trialchecks.negatives_credit(checks)
    ctx.setdefault('report', []).append('NEGATIVE CONTROLS: %d caught, %d counted%s' % (
        len(claimed), len(counted), (' (%s)' % why) if why else '' if files else ' (no NAME_checks.json from the build)'))
    if need and len(counted) < need:
        return ('%d negative control(s) count, %d needed (B2 step 3)%s. A planted fault counts as caught only when the unbroken '
                'build is clean over the same frames; report them with runchecks.negatives in the engine\'s verify (lesson.negative-needs-clean-base)' % (
                    len(counted), need, ': ' + why if why else '' if checks else ': no check status from the verify run'))
    return None


def _recording(ctx):
    """After a recording (a report, never a fail): the inputs used, the rooms reached and the approved routines (the
    notes' `- Routine` lines) that never ran in the survey's recording."""
    if ctx.get('preview'):
        return None
    js, person = _survey_js(ctx), _person_rzx(ctx)
    rep = None if person else _machine_report(ctx)
    who = 'played_by machine'
    if person:                  # A175: the keys the game read in the first 3000 frames, as a start schedule
        try:
            sys.path.insert(0, ROOT)
            from nexclash import rzx as rzxmod
            sched = rzxmod.start_keys(ctx['run']['rzx'], 3000)[0]
        except Exception as e:      # a desync or a 128K recording the reader can not replay: say so, never fail
            sched = 'not read (%s)' % str(e)[:80]
        who = ('a person\'s recording; start keys it pressed (frames 0-2999, the game\'s reads; `python -m nexclash.rzx keys '
               'REC.rzx`): %s' % (sched or 'none read'))
    ctx.setdefault('report', []).extend(trialchecks.recording_lines(
        who, rep.get('inputs') if rep else None, rep.get('rooms_seen') if rep else None, _routine_rows(_notes(ctx)),
        js.get('executed'), js.get('machine') == '128K', (js.get('window_frames', js.get('frames')), js.get('recording_frames'))))
    return None


QUICK_FLOOR, QUICK_CAP, QUICK_MARGIN = 2000, 60000, 50     # frames: the B1 quick window (A168)
QUICK_STEP = ('the quick window: %d frames, or up to the first call of every code site of docs/sites/<slug>.json (+%d, at most %d; '
              'a report, never a fail)' % (QUICK_FLOOR, QUICK_MARGIN, QUICK_CAP))


def quick_frames(firsts, floor=QUICK_FLOOR, cap=QUICK_CAP, margin=QUICK_MARGIN):
    """{site: first frame or None} -> the --quick frames: the floor, stretched to the last first call (+margin), capped."""
    seen = [f for f in firsts.values() if f is not None]
    return min(cap, max([floor] + [f + margin for f in seen]))


def _quick_window(ctx, argv):
    """A168: a 2000-frame window can reach no figure draw at all (first call at frame 10,228): the window stretches to the
    first call of every unbanked code site (C-simulator census, stops once all ran). Sets the auto step's --quick."""
    if ctx.get('preview'):
        return None
    try:
        with open(os.path.join(ROOT, 'docs', 'sites', '%s.json' % ctx['slug']), encoding='utf-8') as f:
            table = json.load(f).get('sites') or []
        pcs = {}
        for x in table:
            if x.get('kind', 'code') == 'code' and x.get('bank') is None and x.get('addr') is not None:
                pcs.setdefault(int(str(x['addr']), 0), x.get('name', '?'))
        if not pcs:
            return None
        sys.path.insert(0, os.path.join(ROOT, 'tools', 'probes'))
        import rzx_census
        r = rzx_census.census(ctx['run']['rzx'], sorted(pcs), stop=QUICK_CAP, until_all=True)
    except (OSError, ValueError, KeyError, ImportError) as e:
        ctx.setdefault('report', []).append('quick window: %d frames (no census: %s)' % (QUICK_FLOOR, e))
        return None
    firsts = {pcs[pc]: o['first'] for pc, o in r['pcs'].items()}
    n = quick_frames(firsts)
    argv[argv.index('--quick') + 1] = str(n)
    never = sorted(k for k, v in firsts.items() if v is None)
    ctx.setdefault('report', []).append('quick window: %d frames (last first call %s)%s' % (
        n, max([v for v in firsts.values() if v is not None], default='none'),
        '; never called within %d frames: %s' % (r['frames'], ', '.join(never)) if never else ''))
    return None


RECORDING_STEP = 'after the recording: the inputs used, the rooms reached, the approved routines it never ran (a report, never a fail)'
IM2_STEP = 'IM 2: the build\'s own bytes leave the two vector bytes the interrupt reads (I*256+0xFF, +0x100) as the game has them'


COVERAGE_STEP = 'the hand-in states its coverage (who played, frames and rooms seen, what was never seen) in the run journal'


def _finish_proof_step(ctx):
    """B3, new games: the finish proof (nexclash/finproof.py), made while the recording is at hand; later checks need no recording."""
    s = ctx['slug']
    return Step('%s -m nexclash.finproof make <slug>   (start states + keys + expected checks: the finished game is checked without '
                'its recording; prints `finish proof: written`)' % PY, argv=['-m', 'nexclash.finproof', 'make', s],
                need=['finish proof: written (%s)' % s], env=_ref_env(ctx), once=True)


PATCH_CODES = (0, 4)             # `patch`: 4 = a good build and no .nxc; the next step says what is missing, and that is no attempt


def b3(ctx):
    s = ctx['slug']
    if ctx['run']['path'] == 'maintainer':
        _need_reference(ctx)
        return [Step('the open calls keep their B1 dispositions in the notes (the hand-in shows what was never seen running)', fn=_open_disposed),
                Step(COVERAGE_STEP, fn=_coverage),
                Step(LOOK_OWED_STEP, fn=_look_owed_gate),
                _finish_proof_step(ctx),         # the proof is a verify field of the record: made first, so ONE stamp covers it
                Step(EARLY_STEP, fn=_early_gate),
                Step('%s selftest.py --game <slug> --verify --stamp --recording   (the full replay of the recording, not the proof; '
                     'prints `stamped: <slug> (verified)` and SELFTEST PASSED)' % PY,
                     argv=['selftest.py', '--game', s, '--verify', '--stamp', '--recording'],
                     need=['stamped: %s (verified)' % s, 'SELFTEST PASSED'], env=_ref_env(ctx))]
    _need_inputs(ctx)
    _need_record(ctx)
    checks = [('doccheck', ['tools/doccheck.py']), ('learncheck', ['tools/learncheck.py']), ('rules', ['selftest.py', '--rules']),
              ('views', ['-m', 'nexclash.records', 'views', '--check'])]
    return [Step('RESUME.md is not in the checkout', fn=_no_stray),
            Step('games/<slug>.md is complete: no template text anywhere', fn=_notes_unfilled),
            Step('the open calls keep their B1 dispositions in the notes (the hand-in shows what was never seen running)', fn=_open_disposed),
            Step(VIEWS_STEP, fn=_views_fresh),
            Step('%s tools/stage_close.py --dry-run <slug>   (PASS)' % PY, argv=['tools/stage_close.py', '--dry-run', s], need=['PASS']),
            Step(EARLY_STEP, fn=_early_gate),
            Step('%s selftest.py --game <slug> --verify   (ONE full run against your reference folder; SELFTEST PASSED; not repeated by a later attempt)' % PY,
                 argv=['selftest.py', '--game', s, '--verify'], need=['SELFTEST PASSED'], refuse=['no verify recipe'], env=_ref_env(ctx), once=True),
            _finish_proof_step(ctx)] + [
        Step('%s %s' % (PY, ' '.join(a)), argv=a) for _, a in checks] + [
            Step('(removes an older zip, so the zip below is this run\'s)', fn=_drop_zip),
            Step('%s nexclash.py patch <SNAPSHOT> --rzx <RECORDING> -o <FOLDER>/nxc   (the .nxc and its report)' % PY,
                 argv=['nexclash.py', 'patch', build_snapshot(ctx), '--rzx', ctx['run'].get('rzx') or 'R.rzx',
                       '-o', os.path.join(ctx['rundir'], 'nxc')], codes=PATCH_CODES),
            Step('the report names a .nxc that exists (else a C compiler or zx0 is missing)', fn=_nxc_made),
            Step('the .nxc\'s path from the card\'s top (nxc/FOLDER/FILE, its targets too) is at most 190 characters; where the '
                 'target dump is found is reported (nxc.py --zxdb / --source; the .nfo needs it)', fn=_release_hygiene),
            Step(COVERAGE_STEP, fn=_coverage),
            Step(LOOK_OWED_STEP, fn=_look_owed_gate),
            Step('%s nexclash.py contribute <slug> --report <FOLDER>/nxc/<snapshot>_report.txt --reference --journal <FOLDER>/journal.jsonl -o <FOLDER>/nexclash_contribution_<slug>.zip' % PY,
                 argv=['nexclash.py', 'contribute', s, '--report', _nxc_report(ctx), '--reference', '--journal',
                       os.path.join(ctx['rundir'], 'journal.jsonl'), '-o', _zip_path(ctx)], echo=40, env=_ref_env(ctx)),
            Step('both zips exist and are valid archives (zip 1 toolkit files, zip 2 your game files)', fn=_zip_ok)]


STAGES = {'A0': Stage('A0', a0, page='A0.md'), 'A1': Stage('A1', a1, page='A1.md'), 'B1': Stage('B1', b1, page='B1.md'),
          'B2': Stage('B2', b2, page='B2.md'), 'B3': Stage('B3', b3, page='B3.md')}


# --- an alpha run (`init --grade alpha`; nexclash/alpha.py): three short stages; what they leave out is open for the beta run ---
ALPHA_WHAT = {'A0': 'what the game does', 'A1': 'the one design question', 'AL': 'build it and the alpha check'}
ALPHA_NOTES = ('tools', 'templates', 'alpha_notes.md')


def _is_alpha(run):
    return bool(run) and run.get('grade') == 'alpha'


def _alpha_template(ctx):
    p = _notes_file(ctx)
    if not os.path.exists(p):
        import shutil
        shutil.copyfile(os.path.join(ROOT, *ALPHA_NOTES), p)
    return None


def _alpha_verdict(ctx):
    """A0's own stops (hardware, a snapshot that is none, a known engine); its open calls are for the beta."""
    return _a0_verdict(dict(ctx, report=[]))


def _alpha_later(ctx):
    """Only the stop that has a cure: a start file that cannot reach the whole game. What else may load later is not asked."""
    if ctx.get('preview'):
        return None
    why = _later_parts(dict(ctx, report=[]))
    return why if why and why.startswith('Later parts: this start file cannot') else None


ASK_KEYS = ('ASK THE USER, never guess: "Which keys start the game from this picture, and which keys or joystick move the player?" With their answer `%s` lets the '
            'machine play again (what was surveyed so far may be the title alone); the same keys go on `- Pace start:` and `- Pace keys:`')


def _keys_unknown(ctx):
    """-> what the machine did not find, when nobody has said how the game is started and played; else None."""
    if _person_rzx(ctx) or ctx['run'].get('keys') or ctx['run'].get('start_key'):
        return None
    try:
        with open(os.path.splitext(_machine_rzx(ctx))[0] + '.discover.json', encoding='utf-8') as f:
            rep = json.load(f)
    except (OSError, ValueError):
        return None
    lost = [what for what, yes in (('no key that starts the game', rep.get('start') in (None, 'none detected')),
                                   ('no key that moves anything', 'no effect seen' in str(rep.get('inputs')))) if yes]
    return ' and '.join(lost) or None


def _ask_keys(ctx):
    return ASK_KEYS % command(ctx['rundir'], 'check --start-key "1 then ENTER" --keys "Q A O P SPACE"')


def _alpha_facts(ctx):
    notes = _notes(ctx) or ''
    todo = placeholder_lines(notes, ('Facts',))
    lost = _keys_unknown(ctx) if any('Pace ' in x for x in todo) else None
    return ('fill "## Facts" in games/%s.md from FOLDER/survey/scout.md: %s%s' % (
        ctx['slug'], ' | '.join(x.strip()[:70] for x in todo[:6]), '. The machine found %s: %s' % (lost, _ask_keys(ctx)) if lost else '')) if todo else None


_alpha_facts.notes = True


def _alpha_keys(ctx):
    """The Facts' keys tried in the simulator (seconds): start keys, then each play key alone against the same run without it. A key or two that
    change nothing is no wonder; when none does anything, or one of three or more, the game still waits at a title, or these are not its keys."""
    if ctx.get('preview') or _person_rzx(ctx):
        return None
    from nexclash import designsim, pacerun, startshift
    from skoolkit.snapshot import Snapshot
    notes = _notes(ctx) or ''
    try:
        start, _, keys = pacerun.read_keys(_note_line(notes, 'Pace start'), _note_line(notes, 'Pace keys'))
    except ValueError as e:
        return str(e)
    if not _note_line(notes, 'Pace keys'):
        return None                                  # the alpha check asks for the line
    try:
        dead = startshift.dead_keys(designsim.load(Snapshot.get(ctx['run']['snapshot'])), start, keys)
    except Exception as e:                           # noqa: BLE001 - a help, not a judge: the alpha check plays the build
        print('Keys: not tried (%s: %s)' % (type(e).__name__, e))
        return None
    if len(keys) - len(dead) > (len(keys) > 2):
        print('Keys: tried in the simulator after `Pace start`: %s' % '; '.join(
            x for x in ('%s change the screen' % ', '.join(k for k in keys if k not in dead), '%s: nothing seen' % ', '.join(dead) if dead else '') if x))
        return None
    said = 'tried in the simulator after `Pace start: %s`, %s: the game still waits at a title or a prompt, or these are not its keys' % (
        _note_line(notes, 'Pace start') or '(none)', 'no key of `Pace keys` changes the screen' if len(dead) == len(keys) else
        'only %s of `Pace keys` changes the screen' % next(k for k in keys if k not in dead))
    if ctx['run'].get('keys') or ctx['run'].get('start_key'):        # the user's own words: said, no stop
        print('Keys: ' + said)
        return None
    return '%s. %s' % (said, _ask_keys(ctx))


_alpha_keys.notes = True


def alpha_a0(ctx):
    """A0's own steps that make the facts (tape, the machine's play and controls, the recording's proof, the survey); none of its paperwork."""
    keep = {_a0_controls, _a0_recording_note, _a0_rzx_code}
    steps = [s for s in a0(ctx) if s.fn in keep or s.argv and ('aim' not in s.argv and s.argv[0] != 'tools/stage_close.py')
             or getattr(s.fn, '__name__', '') == '<lambda>']                        # the lambda: a recording dropped just now, said once
    steps = [Step('games/<slug>.md exists (made from tools/templates/alpha_notes.md when there are no notes yet)', fn=_alpha_template)] + steps
    if not any(s.argv and 'nexclash.survey' in s.argv for s in steps):
        return steps
    return steps + [
        Step('the start file can reach the whole game', fn=_alpha_later),
        Step('the game suits: not a known engine, no unsupported hardware', fn=_alpha_verdict),
        Step('%s -m nexclash.scout <FOLDER>/survey <SNAPSHOT>   (the facts on one page: survey/scout.md)' % PY,
             argv=['-m', 'nexclash.scout', _survey_dir(ctx), ctx['run'].get('snapshot') or 'GAME.z80'], once=True),
        Step('"## Facts" in games/<slug>.md is filled; no start found or nothing moved: the keys are the user\'s to say', fn=_alpha_facts),
        Step('the keys of "## Facts" are tried in the simulator (seconds)', fn=_alpha_keys)]


def alpha_a1(ctx):
    return [Step('each drawing routine has its line, `Routine ADDR: role. Evidence: ADDR instruction`, and the instruction is there', fn=_a1_routines),
            Step('the user\'s answer to the ONE design question is in the notes as `Approved:` (exit 2 until it is)', fn=_a1_approved),
            Step('on branch add-<slug> (`git switch -c add-<slug>`); a release zip (no .git folder): nothing to do', fn=_a1_branch)]


def alpha_al(ctx):
    _need_inputs(ctx)
    s, nxc = ctx['slug'], os.path.join(ctx['rundir'], 'nxc')
    steps = [Step('%s tools/alphacheck.py -d <FOLDER>   (every item of an alpha, a few minutes; `--fast` alone: under a minute)' % PY,
                  argv=['tools/alphacheck.py', '-d', ctx['rundir']], need=['ALPHA CHECK: PASS'], echo=40, free=True),
             Step('%s nexclash.py patch <SNAPSHOT> -o <FOLDER>/nxc   (the .nxc, named [ALPHA], and its report; as a player makes it)' % PY,
                  argv=['nexclash.py', 'patch', build_snapshot(ctx), '-o', nxc], free=True, codes=PATCH_CODES),
             Step('the report names a .nxc that exists (else a C compiler or zx0 is missing)', fn=_nxc_made)]
    if ctx['run']['path'] == 'maintainer':
        return steps
    return steps + [
        Step('(removes an older zip, so the zip below is this run\'s)', fn=_drop_zip),
        Step('%s nexclash.py contribute <slug> --report <FOLDER>/nxc/<snapshot>_report.txt --reference --journal <FOLDER>/journal.jsonl -o <FOLDER>/nexclash_contribution_<slug>.zip' % PY,
             argv=['nexclash.py', 'contribute', s, '--report', _nxc_report(ctx), '--reference', '--journal',
                   os.path.join(ctx['rundir'], 'journal.jsonl'), '-o', _zip_path(ctx)], echo=40, env=_ref_env(ctx), free=True),
        Step('both zips exist and are valid archives (zip 1 toolkit files, zip 2 your game files)', fn=_zip_ok)]


ALPHA_STAGES = {'A0': Stage('A0', alpha_a0, page='ALPHA.md'), 'A1': Stage('A1', alpha_a1, page='ALPHA.md'), 'AL': Stage('AL', alpha_al, page='ALPHA.md')}


def page_part(text, name):
    """One stage's part of the page all alpha stages share: its first lines, that `## NAME` section and the exit line."""
    parts = re.split(r'(?m)^(?=## )', text.replace('\r\n', '\n'))
    return ''.join(p for i, p in enumerate(parts) if not i or p.startswith('## %s\n' % name) or name == 'AL' and p.startswith('## EXIT line'))


def beta_notes(notes, template):
    """An alpha's notes with what the full template has more: sections it lacks, and in those it has the lines it lacks. The alpha's answer was
    to another question: `Approved:` is kept under another name, for the beta's design needs its own; the template's line, never answered, goes."""
    notes = re.sub(r'(?m)^- Approved: <.*\n?', '', notes.replace('\r\n', '\n'))
    notes = re.sub(r'(?m)^- Approved:', '- Approved for the alpha:', notes)
    key = lambda line: re.match(r'- (?:\[none: )?([A-Z][A-Za-z0-9 -]*?)(?= <|:)', line)
    split = lambda t: re.split(r'(?m)^(?=## )', t.replace('\r\n', '\n'))
    name = lambda p: p.split('\n')[0].split(' (')[0].strip()
    have = split(notes)
    for part in split(template)[1:]:
        old = next((i for i, p in enumerate(have) if name(p) == name(part)), None)
        if old is None:
            have.append(part.rstrip('\n') + '\n\n')
            continue
        keys = {k.group(1) for k in map(key, ''.join(have).split('\n')) if k}
        more = [x for x in part.split('\n') if key(x) and key(x).group(1) not in keys]
        if more:
            have[old] = have[old].rstrip('\n') + '\n' + '\n'.join(more) + '\n\n'
    return ''.join(p if p.endswith('\n\n') else p.rstrip('\n') + '\n\n' for p in have).rstrip('\n') + '\n'


def _steps_quiet(stage, ctx):
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            return stage.steps(ctx)
    except (Need, Park):
        return []


def cmd_grade(a, stages):
    """`grade beta`: an alpha run becomes a beta run from the first thing the alpha left out; its survey, notes, build and record stay."""
    t0, run = time.time(), load(a.dir)
    if not run:
        print(no_run('grade', a.dir))
        return 2
    if a.grade == (run.get('grade') or 'beta'):
        print('grade: this run is for %s already. Nothing was changed' % a.grade)
        return 0
    if a.grade == 'alpha':
        if run['stage'] != 'A0' or run['passed'] or run.get('once') or run.get('pending') or any(run['attempts'].values()) or run.get('mode') == 'bulk' \
                or _notes(context(a.dir, run, STAGES, 'A0')) is not None:
            print('grade: this run has begun as a beta (or has standing answers) and stays one. For an alpha: `init --grade alpha` in a new folder. '
                  'Nothing was changed')
            return 2
        run.update(grade='alpha', attempts={k: 0 for k in ALPHA_STAGES})
        save(a.dir, run)
        print('\n'.join(['grade: %s is an alpha run now: %s' % (run['game'], ', '.join('%s %s' % kv for kv in ALPHA_WHAT.items()))]
                        + emulator_lines(run) + ['Next: ' + command(a.dir, 'next')]))
        journal(a.dir, run, 'grade', 0, line='beta -> alpha', t0=t0, attempt=0, result='GRADE')
        return 0
    if run.get('parked'):
        print('grade: this run is parked: %s. First: %s' % (run['parked'], unpark_text(run, a.dir)))
        return 2
    from nexclash import alpha
    old = context(a.dir, dict(run, stage='A0'), ALPHA_STAGES, 'A0')
    done = [_steps_quiet(ALPHA_STAGES['A0'], old)[i].argv for i in run.get('once', {}).get('A0', []) if i < len(_steps_quiet(ALPHA_STAGES['A0'], old))]
    run['alpha'] = {'passed': run['passed'], 'attempts': run['attempts'], 'to_beta': now()}
    del run['grade']
    run.update(stage='A0', passed={}, attempts={k: 0 for k in STAGES}, fails={}, pending=None, once={}, await_next=None)
    run.pop('await_next')
    ctx = context(a.dir, run, STAGES, 'A0')
    run['once'] = {'A0': [i for i, s in enumerate(_steps_quiet(STAGES['A0'], ctx)) if s.once and s.argv in done]}
    said = extend_notes(ctx, alpha=True)[0]
    save(a.dir, run)
    print('grade: %s is a beta run now, stage A0: every check of a beta, none left out. Kept: %d long step(s) of A0, the notes, the build and its '
          'record; the mark stays alpha until B2 passes.%s\nWhat the alpha left out: %s\nNext: %s' % (
              run['game'], len(run['once']['A0']), '\n' + said if said else '', '; '.join(alpha.OPEN.values()), command(a.dir, 'next')))
    journal(a.dir, run, 'grade', 0, line='alpha -> beta', t0=t0, attempt=0, result='GRADE')
    return 0


def _alpha_debts(ctx):
    """B2 of a run that began as an alpha: its record was let off what a beta's must hold."""
    try:
        with open(os.path.join(ROOT, 'docs', 'records', ctx['slug'] + '.json'), encoding='utf-8') as f:
            rec = json.load(f)
    except (OSError, ValueError):
        return None                                  # the step that asks for the record says so
    return None if rec.get('feasibility') else ('docs/records/%s.json has no `feasibility` yet (the alpha left it open): fill it in the SPEC and run '
                                                '`python tools/mkrecord.py SPEC.json %s` (`--example` shows the form)' % (ctx['slug'], _ref_dir(ctx)))


def _order(stages):
    return list(stages) + ['DONE']


# --- state and journal ---
def now():
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())


def run_file(folder):
    return os.path.join(folder, 'RUN.json')


def load(folder):
    try:
        with open(run_file(folder), encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def save(folder, run):
    tmp = run_file(folder) + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(run, f, indent=2)
        f.write('\n')
    os.replace(tmp, run_file(folder))


def journal(folder, run, command, code, line=None, tail=None, t0=None, stage=None, attempt=None, result=None, tokens=None):
    """One line per command. assistant / model / session come from the session statement (null when none was made);
    tokens only on a `session --tokens N` line, a number the user gave (null otherwise, never an estimate)."""
    ses = run.get('session') or {}
    entry = {'time': now(), 'game': run.get('game'), 'stage': stage or run.get('stage'),
             'attempt': attempt if attempt is not None else run.get('attempts', {}).get(run.get('stage'), 0) + 1,
             'command': command, 'exit': code, 'result': result, 'line': line, 'tail': (tail or [])[-40:],
             'wall_s': round(time.time() - t0, 2) if t0 else None,
             'assistant': ses.get('assistant'), 'model': ses.get('model'), 'session': ses.get('since'), 'tokens': tokens}
    with open(os.path.join(folder, 'journal.jsonl'), 'a', encoding='utf-8') as f:
        f.write(json.dumps(scrub(entry, [os.path.abspath(folder)])) + '\n')


# --- the session statement and the stage report ---
SESSION_NAME = re.compile(r'^[A-Za-z0-9][A-Za-z0-9 ._:+()/-]{0,59}$')
SESSION_HINT = ('python tools/runner.py -d FOLDER session --assistant NAME --model NAME   (once per session: every journal line then '
                'carries them; add --tokens N only with a number the user gives you)')


def new_session(run, assistant, model):
    """-> (session dict, None) or (None, why). Restating the same pair keeps the session's start time."""
    assistant, model = (assistant or '').strip(), (model or '').strip()
    if not assistant or not model:
        return None, 'give both --assistant and --model (the assistant program and the model it runs, as it names them)'
    bad = [x for x in (assistant, model) if not SESSION_NAME.match(x)]
    if bad:
        return None, '%s: letters, digits, spaces and ._:+()/- only, at most 60 characters' % ', '.join(bad)
    old = run.get('session') or {}
    if (old.get('assistant'), old.get('model'), old.get('stage')) == (assistant, model, run.get('stage')):
        return old, None
    return {'assistant': assistant, 'model': model, 'since': now(), 'stage': run.get('stage')}, None


UNSTATED = 'unstated'                     # a journal line from before the session statement existed, or without one
REPORT_CMDS = ('check', 'stop', 'unpark')  # lines that make a stage-by-model row (init / next / session lines only add time)


def journal_rows(path):
    """A journal.jsonl, or the journal.jsonl member of a contribution zip -> [dict]. Bad lines are skipped; old journals load
    (a missing assistant or model reads as unstated)."""
    try:
        if path.lower().endswith('.zip'):
            if ROOT not in sys.path:
                sys.path.insert(0, ROOT)                     # run as a script: tools/ is on the path, the toolkit is not
            from nexclash.userflow import MAX_FILE           # the member cap merge_contribution uses for the same zips
            with zipfile.ZipFile(path) as z:
                if 'journal.jsonl' not in z.namelist():
                    return []
                info = z.getinfo('journal.jsonl')
                if info.file_size > MAX_FILE:
                    print('report: skipped %s: its journal.jsonl is larger than %d KB' % (os.path.basename(path), MAX_FILE // 1024),
                          file=sys.stderr)
                    return []
                with z.open(info) as stream:
                    data = stream.read(MAX_FILE + 1)          # never more than the cap, whatever the header says
                if len(data) != info.file_size:
                    print('report: skipped %s: its journal.jsonl differs from its header' % os.path.basename(path), file=sys.stderr)
                    return []
                text = data.decode('utf-8', 'replace')
        else:
            with open(path, encoding='utf-8', errors='replace') as f:
                text = f.read()
    except (OSError, zipfile.BadZipFile):
        return []
    out = []
    for line in text.splitlines():
        try:
            v = json.loads(line)
        except ValueError:
            continue
        if isinstance(v, dict):
            out.append(v)
    return out


def journal_paths(paths):
    """Files as given; folders searched for journal.jsonl and contribution zips (a reference zip holds no journal)."""
    out = []
    for p in paths:
        if os.path.isdir(p):
            for d, dirs, files in os.walk(p):
                dirs[:] = sorted(x for x in dirs if not x.startswith('.'))
                out += [os.path.join(d, f) for f in sorted(files) if f == 'journal.jsonl'
                        or (f.lower().endswith('.zip') and not f.lower().endswith('_reference.zip'))]
        elif os.path.isfile(p):
            out.append(p)
    return out


def _secs(t):
    try:
        return time.mktime(time.strptime(t, '%Y-%m-%dT%H:%M:%SZ'))
    except (TypeError, ValueError):
        return None


def _num(x):
    return x if isinstance(x, (int, float)) and not isinstance(x, bool) and x >= 0 else 0


def one_per_run(journals):
    """One journal per run. A runner folder also holds its contribution zip, whose journal.jsonl is a copy of the same run
    taken before the last lines (field test: every count doubled). Same game and same first line: the longest is kept."""
    best = {}
    for rows in journals:
        k = (rows[0].get('game'), rows[0].get('time'), rows[0].get('command'))
        if k not in best or len(rows) > len(best[k]):
            best[k] = rows
    return list(best.values())


def stage_report(journals):
    """journals: [rows of one run's journal] -> {(stage, assistant, model): counts}. runs: journals with a row there;
    passes; attempts (check PASS or FAIL); stops (early stops); span_s (first to last line of the run there); run_s (the
    commands' own time); tokens (the last number the user gave per session, summed; None when none was given);
    passed_runs / stopped_runs (runs that passed there; that stopped early there and did not pass)."""
    groups = {}
    for rows in journals:
        per = {}
        for r in rows:
            st = r.get('stage')
            if isinstance(st, str) and st and st != 'DONE':
                per.setdefault((st, r.get('assistant') or UNSTATED, r.get('model') or UNSTATED), []).append(r)
        for key, rs in per.items():
            if not any(r.get('command') in REPORT_CMDS for r in rs):
                continue
            g = groups.setdefault(key, {'runs': 0, 'passes': 0, 'attempts': 0, 'stops': 0, 'span_s': 0, 'run_s': 0.0,
                                        'tokens': None, 'passed_runs': 0, 'stopped_runs': 0})
            checks = [r for r in rs if r.get('command') == 'check']
            passes = sum(r.get('result') == 'PASS' for r in checks)
            stops = sum(r.get('command') == 'stop' or r.get('result') == 'STOPPED' for r in rs)
            g['runs'] += 1
            g['passes'] += passes
            g['attempts'] += sum(r.get('result') in ('PASS', 'FAIL') for r in checks)
            g['stops'] += stops
            g['passed_runs'] += passes > 0
            g['stopped_runs'] += passes == 0 and stops > 0
            ts = sorted(t for t in (_secs(r.get('time')) for r in rs) if t is not None)
            g['span_s'] += int(ts[-1] - ts[0]) if ts else 0
            g['run_s'] += sum(_num(r.get('wall_s')) for r in rs)
            tok = {}
            for r in rs:
                t = r.get('tokens')
                if isinstance(t, int) and not isinstance(t, bool) and t >= 0:
                    tok[r.get('session')] = t
            if tok:
                g['tokens'] = (g['tokens'] or 0) + sum(tok.values())
    return groups


def _stage_key(stage):
    order = list(STAGE_TIER)
    return (order.index(stage) if stage in order else len(order), stage)


def report_lines(groups):
    head = ('stage', 'assistant', 'model', 'runs', 'passes', 'attempts', 'early stops', 'time min', 'command s', 'tokens')
    rows = [head]
    for (st, asst, model), g in sorted(groups.items(), key=lambda kv: (_stage_key(kv[0][0]), kv[0][1], kv[0][2])):
        rows.append((st, asst, model, str(g['runs']), str(g['passes']), str(g['attempts']), str(g['stops']),
                     str(round(g['span_s'] / 60)), str(round(g['run_s'])), '-' if g['tokens'] is None else str(g['tokens'])))
    w = [max(len(r[i]) for r in rows) for i in range(len(head))]
    return ['  '.join(c.ljust(w[i]) for i, c in enumerate(r)).rstrip() for r in rows]


def model_rows(groups):
    """The stage report in the shape of docs/stage_models.json "results": one row per stage, model and result, games = runs.
    Rows with an unstated model or a stage the runner does not know are left out."""
    count = {}
    for (st, asst, model), g in groups.items():
        if model == UNSTATED or st not in STAGE_TIER:
            continue
        for result, n in (('passed', g['passed_runs']), ('stopped early', g['stopped_runs'])):
            if n:
                count[(st, model, result)] = count.get((st, model, result), 0) + n
    return [{'stage': s, 'model': m, 'result': r, 'games': n}
            for (s, m, r), n in sorted(count.items(), key=lambda kv: (_stage_key(kv[0][0]), kv[0][1], kv[0][2]))]


def write_models(path, rows):
    """Merge rows into a stage_models.json-shaped file: a row with the same stage, model and result is replaced (the report
    is taken as the full count for it), others are kept, new ones are added at the end. -> number of rows written."""
    try:
        with open(path, encoding='utf-8') as f:
            doc = json.load(f)
    except (OSError, ValueError):
        doc = {}
    new = {(r['stage'], r['model'], r['result']): r for r in rows}
    merged = [new.pop((r.get('stage'), r.get('model'), r.get('result')), r) for r in doc.get('results', [])] + list(new.values())
    about = doc.get('about', 'Measured results per stage and model (runner report --into).')
    with open(path, 'w', encoding='utf-8', newline='\n') as f:       # LF, as docs/stage_models.json is committed
        f.write('{\n  "about": %s,\n  "results": [\n%s\n  ]\n}\n' % (json.dumps(about), ',\n'.join('    ' + json.dumps(r) for r in merged)))
    return len(merged)


def shown(path):
    """A path as a printed command holds it: pasted into bash, PowerShell or cmd it is that path (nexclash/userflow.py)."""
    sys.path.insert(0, ROOT)
    from nexclash import userflow
    return userflow.shown(path)


def command(folder, rest):
    """The runner's own command for this run folder, as it is printed for the user or an assistant to copy."""
    return '%s tools/runner.py -d %s %s' % (PY, shown(folder), rest)


def no_run(name, folder):
    return '%s: no RUN.json in %s: is the path right? (a new game: `%s tools/runner.py -d FOLDER init --snapshot GAME.z80`)' % (name, folder, PY)


def toolkit_here():
    """This copy of the toolkit as RUN.json names it: a game's notes, engine, hooks and record lie in the copy it was begun in."""
    try:
        with open(os.path.join(ROOT, 'VERSION'), encoding='utf-8') as f:
            version = f.read().strip()
    except OSError:
        version = 'no VERSION file'
    return {'folder': os.path.realpath(ROOT), 'version': version}


def files_left_behind(slug, old):
    """-> (the game's own files that the copy `old` holds and this one lacks, those that differ)."""
    lack, other = [], []
    for pat in OWN_FILES:
        for p in sorted(glob.glob(os.path.join(old, *pat.format(s=slug).split('/')))) if '{s}' in pat else []:
            rel = os.path.relpath(p, old).replace(os.sep, '/')
            here = os.path.join(ROOT, *rel.split('/'))
            if not os.path.isfile(here):
                lack.append(rel)
            elif Path(here).read_bytes().replace(b'\r\n', b'\n') != Path(p).read_bytes().replace(b'\r\n', b'\n'):
                other.append(rel)
    for rel, (_, pat) in REGISTRY.items():           # shared files the game adds its lines to
        try:
            held = [re.search(pat.format(s=slug), Path(top, rel).read_text(encoding='utf-8')) for top in (old, ROOT)]
        except OSError:
            continue
        if held[0] and not held[1]:
            lack.append('%s (the game\'s own lines in it)' % rel)
    return lack, other


def other_copy(run, folder, note=True):
    """None when this copy of the toolkit is the run's own (noted in RUN.json when it was not yet, unless the command changes nothing there);
    else why to stop, and where to go on."""
    was, here = run.get('toolkit'), toolkit_here()
    same = was and os.path.normcase(os.path.realpath(was['folder'])) == os.path.normcase(here['folder'])
    there = was and os.path.isfile(os.path.join(was['folder'], 'tools', 'runner.py'))
    if not was or same or not there and os.path.exists(os.path.join(ROOT, 'games', run['game'] + '.md')):   # renamed or moved as a whole
        if was != here and note:
            run['toolkit'] = here
            save(folder, run)
        return None
    return ('this game was begun with the toolkit in %s (version %s); its notes, engine and record are kept there, and this is another copy '
            '(%s, version %s). Nothing was run or changed.\n%sTo go on in this copy on purpose: `%s`' % (
                was['folder'], was['version'], here['folder'], here['version'],
                'Go on there: `cd %s`, then the same command.\n' % shown(was['folder']) if there else
                'That folder is gone, and games/%s.md is not here: bring the game\'s files here first.\n' % run['game'], command(folder, 'move')))


def cmd_move(a, stages):
    """Go on with this copy of the toolkit, on purpose: only when it holds every file of the game that the old copy has."""
    t0, run = time.time(), load(a.dir)
    if not run:
        print(no_run('move', a.dir))
        return 2
    was, here = run.get('toolkit') or {}, toolkit_here()
    if not other_copy(run, a.dir):
        print('move: this run goes on in this copy of the toolkit already (%s, version %s)' % (here['folder'], here['version']))
        return 0
    lack, other = files_left_behind(run['game'], was['folder'])
    if not os.path.exists(os.path.join(ROOT, 'games', run['game'] + '.md')) and run['passed'] and not lack:
        lack = ['games/%s.md' % run['game']]
    if lack:
        print('move: not yet: %d file(s) of the game are in %s and not in %s:\n  %s\nCopy them to the same places here (a clone: merge the '
              'game\'s branch), then: %s' % (len(lack), was['folder'], here['folder'], '\n  '.join(lack), command(a.dir, 'move')))
        return 2
    run['toolkit'] = here
    save(a.dir, run)
    journal(a.dir, run, 'move', 0, line='toolkit %s -> %s' % (was['version'], here['version']), t0=t0, attempt=0, result='MOVED')
    print('move: the run goes on in %s (version %s).%s\nNext: %s' % (here['folder'], here['version'], (
        ' These files differ from the old copy\'s and stay as they are here: %s.' % ', '.join(other)) if other else '', command(a.dir, 'next')))
    return 0


def emulator_lines(run):
    """What the run will ask of an emulator, said when it begins; [] when what it needs is set up."""
    import alphacheck
    none, miss = alphacheck.emulator()[1] if alphacheck.emulator()[0] is None else None, bulkmode.emu_missing()
    if _is_alpha(run):
        return ['EMULATOR: needed before the last stage of an alpha, which plays your build in one: %s' % none] if none else []
    if miss and run.get('snapshot') and snapshot_machine(run['snapshot']) == '128k':
        return ['EMULATOR: this is a 128K game: its speed (stage B2) is measured in JNext only, OverSpec is not enough: %s' % miss]
    return ['EMULATOR: no stage of a 48K game stops without one, but then you start the finished .nex from its title yourself: %s' % none] if none else []


def folder_problem(folder):
    """A folder inside this repo is refused unless git ignores it (RUN.json must never be committed)."""
    f = os.path.realpath(folder)
    root = os.path.realpath(ROOT)
    if f == root or f.startswith(root + os.sep):
        r = _git('check-ignore', '-q', os.path.join(f, 'RUN.json'))
        if r.returncode != 0:
            return 'folder is inside the repository and not git-ignored: name a folder outside it (-d FOLDER)'
    return None


# --- running steps ---
def _start(argv, log, env=None):
    os.makedirs(os.path.dirname(log), exist_ok=True)
    for ext in ('', '.status.json'):
        if os.path.exists(log + ext):
            os.remove(log + ext)
    cmd = [sys.executable, os.path.join(ROOT, 'tools', 'run_logged.py'), '--log', log, '--', sys.executable] + argv
    kw = {'cwd': ROOT, 'stdin': subprocess.DEVNULL, 'stdout': subprocess.DEVNULL, 'stderr': subprocess.DEVNULL}
    if env:
        kw['env'] = dict(os.environ, **env)
    if os.name == 'nt':
        # not DETACHED_PROCESS: a job without any console opens an empty Terminal window for each program it starts
        kw['creationflags'] = 0x08000000 | 0x00000200      # CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP
    else:
        kw['start_new_session'] = True
    PROCS[log] = subprocess.Popen(cmd, **kw)


PROCS = {}                                      # log -> the run_logged process this invocation started
PROGRESS_EVERY = 50                             # seconds: a waiting check prints a progress line at least this often


def _wait(log, timeout, say=None, every=None):
    """-> the command's exit status, or 124 while it still runs. A process this invocation started is waited on directly
    (polling its status file while it writes it can make the writer's rename fail on Windows); a run started by an
    earlier invocation is waited on through run_logged. While it waits, `say(progress)` is called every `every` seconds,
    so an assistant's tool that waits on the output (on screen or in a file) sees the check alive."""
    import run_logged
    proc, every = PROCS.get(log), every or PROGRESS_EVERY
    end = time.time() + timeout
    while True:
        chunk = max(0.05, min(end - time.time(), every))
        if proc is not None:
            try:
                proc.wait(chunk)
                break
            except subprocess.TimeoutExpired:
                pass
        else:
            with contextlib.redirect_stdout(io.StringIO()):
                code = run_logged.wait(Path(os.path.abspath(log)), chunk, poll=0.2)
            if code != 124:
                return code
        if time.time() >= end - 0.01:
            return 124
        if say:
            say(_progress(log))
    if proc is not None:
        try:
            with open(log + '.status.json', encoding='utf-8') as f:
                info = json.load(f)
        except (OSError, ValueError):
            return 127
        return info.get('exit_code', 127) if info.get('state') == 'completed' else 127
    return 127


def _log_lines(log):
    try:
        with open(log, errors='replace') as f:
            return [l.rstrip('\n')[:300] for l in f if l.strip()]
    except OSError:
        return []


def _status(log):
    try:
        with open(log + '.status.json', encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _alive(pid):
    try:
        if os.name == 'nt':
            import ctypes
            k = ctypes.windll.kernel32
            h = k.OpenProcess(0x1000, False, pid)
            if not h:
                return False
            code = ctypes.c_ulong()
            ok = k.GetExitCodeProcess(h, ctypes.byref(code))
            k.CloseHandle(h)
            return bool(ok) and code.value == 259
        os.kill(pid, 0)
        return True
    except PermissionError:
        return True
    except OSError:
        return False


def _progress(log, since=None):
    """Elapsed time, the log's last line and a rough estimate when the tool printed `N of M` (tools/run_logged.py). since: when the step was started,
    for a log whose status file is not there yet."""
    import run_logged
    since = (_status(log) or {}).get('started') or since
    text = run_logged.progress_text(Path(log), since) if since else 'no status yet'
    return re.sub(r'100% done, about \d+m left \(rough\)', 'all frames played; what follows shows no count and takes minutes too', text)


def kept_line(i):
    """The RUNNING line's word on resuming: a stage longer than one call goes on where it is, never from the start."""
    return ('; the next `check` goes on with this step where it is%s' % (
        ', and steps 1-%d stay done (none runs again)' % i if i > 1 else ', and step 1 stays done' if i == 1 else ''))


def _wait_advice(folder, waited):
    """What to do while a long step runs. Each check an assistant makes re-reads its whole conversation, so one long wait is
    cheaper than several short ones; the user's own view of progress (`watch`) costs the assistant nothing."""
    return ('Wait with ONE call, as long as your tool allows (you waited %d s): `check --timeout 540`; several short checks cost '
            'more than one long one. The user can see progress for free in a second terminal: '
            '`%s`' % (waited, command(folder, 'watch')))


def cmd_watch(a, stages=None):
    """For the user, in their own terminal: one line per change in the newest step log, a dot every few seconds between
    changes. Reads the log files only (never the status file a running step is writing); starts and changes nothing."""
    logs = os.path.join(a.dir, 'logs')
    end = time.time() + a.minutes * 60 if a.minutes else None
    print('watching %s (Ctrl+C to stop; this window costs the assistant nothing)' % logs, flush=True)
    shown, dots = None, 0
    try:
        while end is None or time.time() < end:
            try:
                names = [os.path.join(logs, n) for n in os.listdir(logs) if n.endswith('.log')]
                newest = max(names, key=os.path.getmtime) if names else None
            except OSError:
                newest = None
            lines = _log_lines(newest) if newest else []
            now_ = (os.path.basename(newest), lines[-1][:150] if lines else '(no output yet)') if newest else ('', 'no step has started yet')
            if now_ != shown:
                print('%s%s  %s  %s' % ('\n' if dots else '', time.strftime('%H:%M:%S'), now_[0], now_[1]), flush=True)
                shown, dots = now_, 0
            else:
                print('.', end='', flush=True)
                dots += 1
            if a.once:
                break
            time.sleep(a.every)
    except KeyboardInterrupt:
        pass
    print()
    return 0


KILLED = {129, 130, 131, 137, 143, 3221225786}      # SIGHUP/INT/QUIT/KILL/TERM as run_logged reports them; Windows Ctrl+C


def _fail_line(lines, default):
    """The one line that says why a step failed: a tool that printed its usage text is said so; after a traceback the exception
    line (never a code line or a docstring line that happens to say FAIL); else the last line naming a failure."""
    if any(l.startswith('nexclash self-test, driven by') for l in lines):
        return 'selftest printed its usage text instead of running: a missing reference folder or a wrong option (see the log)'
    tb = [i for i, l in enumerate(lines) if l.startswith('Traceback')]
    if tb:
        exc = [l for l in lines[tb[-1] + 1:] if l.strip() and not l.startswith((' ', '\t'))]
        if exc:
            return exc[-1].strip()[:200]
    for l in reversed(lines):
        if re.search(r'FAIL|Error|MISMATCH|mismatch|Traceback', l):
            return l.strip()[:200]
    return lines[-1].strip()[:200] if lines else default


CRASHES = ('AttributeError', 'TypeError', 'KeyError', 'IndexError', 'NameError', 'UnboundLocalError', 'ZeroDivisionError',
           'RecursionError', 'ModuleNotFoundError', 'ImportError')   # a bug, never a check's own verdict (those print FAIL / raise ValueError)


def toolkit_crash(lines, slug, root=None):
    """-> 'Error: text (file:line)' when the log ends in a Python crash inside the toolkit's own code (not the game's own
    files, OWN_FILES), else None. Such a fail is the toolkit's fault: `check` counts it as no attempt.
    The deepest frame inside the checkout decides; frames in libraries or outside the checkout are skipped."""
    got = _traceback(lines, root)
    if not got or got[0].split(':')[0].split('.')[-1] not in CRASHES:
        return None
    exc, mine, _, _ = got
    if mine is None or own_file(mine[0], slug):
        return None
    return '%s (%s:%s)' % (exc[:160], mine[0], mine[1])


def _traceback(lines, root=None):
    """The log's last traceback -> (exception line, (checkout path, line) of its deepest frame inside the checkout or None,
    index of the Traceback line, every checkout frame in order), else None."""
    root = os.path.normcase(os.path.abspath(root or ROOT))
    tb = [i for i, l in enumerate(lines) if l.startswith('Traceback')]
    if not tb:
        return None
    tail = lines[tb[-1] + 1:]
    exc = [l for l in tail if l.strip() and not l.startswith((' ', '\t'))]
    if not exc:
        return None
    frames = []
    for l in tail:
        m = re.match(r'\s*File "(.+?)", line (\d+)', l)
        if m and not m.group(1).startswith('<'):
            f = os.path.normcase(os.path.abspath(m.group(1)))
            if f.startswith(root + os.sep):
                frames.append((os.path.relpath(f, root).replace(os.sep, '/'), m.group(2)))
    return exc[-1].strip(), (frames[-1] if frames else None), tb[-1], frames


ENGINE_FILES = ('nexclash/{s}.py', 'nexclash/{s}_*.py')


def engine_exception(lines, slug, root=None):
    """-> 'Error: text (file:line)' when the log ends in an exception raised in, or under a call from, the game's engine
    (ENGINE_FILES) and no check printed a `FAIL ` verdict before it: the engine broke, no check judged the build
    (international_match_day B1: a ValueError building its negative controls after a 17-minute verify). `check` counts no
    attempt on it. file:line is the engine's deepest frame. Else None."""
    got = _traceback(lines, root)
    if not got or got[0].split(':')[0].split('.')[-1] in ('SystemExit', 'KeyboardInterrupt'):
        return None
    exc, _, at, frames = got
    mine = [f for f in frames if any(fnmatch.fnmatchcase(f[0], p.format(s=slug)) for p in ENGINE_FILES)]
    if not mine:
        return None
    mine = mine[-1]
    if any(l.startswith('FAIL ') for l in lines[:at]):
        return None
    return '%s (%s:%s)' % (exc[:160], mine[0], mine[1])


OUTPUT_FAIL = re.compile(r'^FAIL \S+ .*\(got ([0-9a-f]{32}|None)\)$')   # selftest's output-MD5 line (selftest._check_outputs)


def stale_record(lines, slug, root=None):
    """-> the first output-MD5 FAIL line when every FAIL line of the log is one AND a build input of the game (its engine,
    hooks, profile or sites table) is newer than its record: the record is stale after a build change, not a failed
    attempt (A164). Else None."""
    fails = [l.strip() for l in lines if l.strip().startswith('FAIL ')]
    if not fails or not all(OUTPUT_FAIL.match(l) for l in fails):
        return None
    root = root or ROOT
    rec = os.path.join(root, 'docs', 'records', '%s.json' % slug)
    if not os.path.isfile(rec):
        return None
    ins = [os.path.join(root, p.format(s=slug)) for p in ('nexclash/{s}.py', 'asm/{s}_hooks.asm', 'docs/profiles/{s}.json',
                                                          'docs/sites/{s}.json')]
    newer = [p for p in ins if os.path.isfile(p) and os.path.getmtime(p) > os.path.getmtime(rec)]
    return '%s (%s newer than the record)' % (fails[0], ', '.join(os.path.relpath(p, root).replace(os.sep, '/') for p in newer)) \
        if newer else None


def blocked_warn(slug, argv, root=None):
    """The WARN line a build step of a game whose record is marked "blocked" prints (nexclash/records.py: its reference
    files are missing), every time it is started; None for any other step or game."""
    if not argv or not any(os.path.basename(str(x)) in ('nexclash.py', 'selftest.py') for x in argv):
        return None
    p = os.path.join(root or ROOT, 'docs', 'records', '%s.json' % slug)
    try:
        rec = json.load(open(p, encoding='utf-8'))
    except (OSError, ValueError):
        return None
    if not rec.get('blocked'):
        return None
    sys.path.insert(0, root or ROOT)
    from nexclash import records
    return records.blocked_line(rec)


def ran_for(log, pend=None, alive=False):
    """Seconds a step ran, as far as its status file, its log and the last check that waited on it know."""
    try:
        began = (_status(log) or {})['started']
        last = time.time() if alive else os.path.getmtime(log)
    except (OSError, KeyError):
        return int((pend or {}).get('ran') or 0)
    return int(max(last - began, (pend or {}).get('ran') or 0, 0))


def spent(seconds):
    return ' after %d min or more' % (seconds // 60) if seconds >= 60 else ''


def long_enough(seconds):
    """A --timeout for a step that was ended after `seconds`: twice that, at least the usual 540."""
    return max(540, -(-2 * seconds // 60) * 60)


def run_step(step, ctx, log, run, idx, timeout):
    """-> ('ok'|'fail'|'running', failing line, log tail). The command is started here, never read from an old log."""
    if step.fn:
        line = step.fn(ctx)
        return ('fail', line, []) if line else ('ok', None, [])
    pend = run.get('pending')
    if not (pend and pend.get('log') == log and pend.get('step') == idx):
        key = step.reuse(ctx) if step.reuse and not ctx.get('rerun') else None
        was = reused_pass(ctx, step, run, key) if key else None
        if was:                                  # A226: the same build and inputs as its last pass: that pass stands
            lines = _log_lines(was)
            os.makedirs(os.path.dirname(log), exist_ok=True)
            with open(log, 'w', encoding='utf-8') as f:
                f.write('REUSED: the last pass of this step (%s), same build and inputs (`check --rerun` runs it again)\n' % was)
                f.write('\n'.join(lines) + '\n')
            ctx.setdefault('report', []).append('REUSED %s: same build and inputs as its pass in %s' % (
                ' '.join(step.argv[:6]), os.path.basename(was)))
            print('step %d: reused its last pass (%s): same build and inputs' % (idx + 1, os.path.basename(was)), flush=True)
            return 'ok', None, lines
        key = step.reuse(ctx) if step.reuse and not key else key    # --rerun: run it, and keep this pass for the next check
        w = blocked_warn(ctx.get('slug'), step.argv)
        if w:
            print(w, flush=True)
        _start(step.argv, log, step.env)
        run['pending'] = {'stage': ctx['stage'], 'step': idx, 'log': log, 'pid': PROCS[log].pid, 'started': time.time()}
        if key:
            run['pending']['reuse_key'] = key    # the inputs it started on (an edit while it runs is not this pass's)
        save(ctx['rundir'], run)                 # at once: a killed `check` must find the step running, not start it again
    else:
        info = _status(log)
        if (info is None or info.get('state') != 'completed') and pend.get('pid') and not _alive(pend['pid']):
            run['pending'] = None                # the step died with the earlier check (no status will ever come)
            ctx['ran'] = ran_for(log, pend)
            return 'killed', 'the step ended without finishing%s: its process is gone. Most likely the program that ran `check` ended what ' \
                             '`check` had started when its own time was up' % spent(ctx['ran']), _log_lines(log)
    code = _wait(log, timeout, say=lambda p: print('[%s] %s step %d still running: %s' % (
        time.strftime('%H:%M:%S'), ctx['stage'], idx + 1, p[:200]), flush=True))
    if code == 124:
        if run.get('pending'):
            run['pending']['ran'] = ran_for(log, run['pending'], alive=True)
        return 'running', None, []
    ctx['ran'] = ran_for(log, run.get('pending'))
    key = (run.get('pending') or {}).get('reuse_key')
    run['pending'] = None
    lines = _log_lines(log)
    if not os.path.exists(log + '.status.json'):
        return 'fail', 'could not run the step (no status file)', lines
    if code in KILLED:
        return 'killed', 'the step was killed%s (exit status %s), not by a failure of its own' % (spent(ctx['ran']), code), lines
    if code not in step.codes:
        return 'fail', _fail_line(lines, 'exit status %s' % code), lines
    text = '\n'.join(lines)
    for pat in step.need:
        if pat not in text:
            return 'fail', 'missing line: ' + pat, lines
    for pat in step.refuse:
        if pat in text:
            return 'fail', 'the log says `%s`: not a pass' % pat, lines
    if key:                                      # A226: a later check with the same key takes this pass
        run.setdefault('reuse', {})[_reuse_id(ctx, step)] = {'key': key, 'log': log, 'time': now()}
    return 'ok', None, lines


def context(folder, run, stages, stage):
    return {'slug': run['game'], 'run': run, 'rundir': os.path.abspath(folder), 'stage': stage}


# --- commands ---
OUT_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ()\[\]._,'&!+-]{0,79}$")


def slug_from_name(text):
    """The game's internal name from a file name or title: 'Spellbound (1985)(Mastertronic).z80' -> spellbound_1985_mastertronic.
    Square-bracket flags ([a], [cr ...]) are dropped; at most 48 characters, cut at a word. '' when nothing is left."""
    stem = os.path.splitext(os.path.basename(text))[0] if re.search(r'\.[A-Za-z0-9]{2,4}$', text) else text
    s = re.sub(r'[^a-z0-9]+', '_', re.sub(r'\[[^\]]*\]', ' ', stem).lower()).strip('_')
    while len(s) > 48 and '_' in s:
        s = s.rsplit('_', 1)[0]
    return s[:48]


def snapshot_machine(path):
    """'48k' or '128k' from a .z80 or .sna header (a label for the name only); '' when it cannot be told."""
    try:
        with open(path, 'rb') as f:
            h = f.read(40)
        size = os.path.getsize(path)
    except OSError:
        return ''
    if path.lower().endswith('.sna'):
        return '48k' if size == 49179 else '128k'
    if len(h) < 35 or not path.lower().endswith('.z80'):
        return ''
    if h[6] or h[7]:
        return '48k'
    return '48k' if h[34] < (3 if h[30] == 23 else 4) else '128k'


def _slug_taken(slug):
    import glob
    if os.path.exists(os.path.join(ROOT, 'docs', 'records', slug + '.json')) or os.path.exists(os.path.join(ROOT, 'nexclash', slug + '.py')):
        return 'is already a game of this toolkit (record or engine exists)'
    taken = sorted(glob.glob(os.path.join(ROOT, 'nexclash', slug + '_*.py')) + glob.glob(os.path.join(ROOT, 'asm', slug + '_*.asm')))
    if taken:
        return 'is the start of another game\'s file names (%s): its files would count as yours and fail the rules check at hand-in' % os.path.basename(taken[0])
    return None


def build_snapshot(ctx):
    """The snapshot the hand-in build reads. Outputs are named after it, so a chosen output name (`init --name`, `name`)
    is a copy of the user's file under that name in <FOLDER>/named; the user's own file is never renamed."""
    snap, name = ctx['run'].get('snapshot'), ctx['run'].get('name')
    if not snap or not name:
        return snap or 'GAME.z80'
    dst = os.path.join(ctx['rundir'], 'named', name + os.path.splitext(snap)[1])
    try:
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(snap, 'rb') as f:
            data = f.read()
        if not os.path.exists(dst) or open(dst, 'rb').read() != data:
            with open(dst, 'wb') as f:
                f.write(data)
    except OSError:
        return snap
    return dst


def cmd_name(a, stages):
    run = load(a.dir)
    if not run:
        print(no_run('name', a.dir))
        return 2
    if not OUT_NAME.match(a.name):
        print('name: letters, digits, spaces and ()[]._,\'&!+- only, at most 80 characters, no folder')
        return 2
    run['name'] = a.name
    save(a.dir, run)
    print('name: the files made for the player will be named "%s" (.nxc, .nex, report); the game\'s internal name stays %s' % (a.name, run['game']))
    return 0


def _converted_game(snapshot):
    """The record name of a game the toolkit already converts from this very snapshot (its MD5 is a record's input), or None."""
    import glob
    import hashlib
    try:
        with open(snapshot, 'rb') as f:
            h = hashlib.md5(f.read()).hexdigest()
    except OSError:
        return None
    for p in sorted(glob.glob(os.path.join(ROOT, 'docs', 'records', '*.json'))):
        try:
            r = json.load(open(p, encoding='utf-8'))
        except (OSError, ValueError):
            continue
        ins = [(r.get('inputs') or {}).get('snapshot') or {}] + [i for x in r.get('rework') or [] for i in x.get('inputs') or []]
        if any(isinstance(i, dict) and i.get('md5') == h for i in ins):
            return r.get('name') or os.path.basename(p)[:-5]
    return None


def _start_from(path, rzx, folder):
    """init's inputs in any file type (nexclash/startstate.py) -> (snapshot, recording, lines to print, None or why init stops). What had
    to be converted is written to <FOLDER>/start; the user's own files are never changed. A recording that cannot be used is
    left out with its reason: the machine plays then."""
    sys.path.insert(0, ROOT)
    from nexclash import formats, startstate as S
    say = []
    dst = os.path.join(folder, 'start', os.path.splitext(os.path.basename(path or rzx))[0] + '.z80')
    if path:
        try:
            kind = formats.identify(formats.read_file(path), path)
            plain = kind in formats.NATIVE and not formats.advice(path) and formats.made_on(kind, formats.read_file(path))['modelled']
        except formats.FormatError:
            plain = formats.advice(path) is None         # damaged: the stage's own message says how
        if not plain:
            r = S.load(path, dst)
            if r['status'] != S.OK:
                return None, None, S.lines(r), 'no start state to use' + (': look at the one written first, then give it as --snapshot, '
                                                                          'or give a snapshot of the running game' if r['snapshot'] else '')
            say += S.lines(r)
            path = r['snapshot']
    if rzx:
        try:
            foreign = not all(formats.made_on(k, d)['modelled'] for k, d, _, _ in formats.rzx_snapshots(formats.read_file(rzx)))
        except formats.FormatError:
            foreign = False                              # the stage's recording proof says what is wrong with it
        if foreign:
            r = S.load(rzx, os.path.join(folder, 'start', 'recording.z80'))
            say += S.lines(r)
            if r['status'] != S.OK:
                say.append('NOTE: the recording is left out; the machine plays instead')
            rzx = r['rzx'] if r['status'] == S.OK else None
    return path, rzx, say, None


def _tape_line(path):
    """-> nexclash.survey's line for a tape given as the snapshot (init and check refuse it: the survey reads no tape), else None."""
    if not path:
        return None
    sys.path.insert(0, ROOT)
    from nexclash.survey import tape_advice
    return tape_advice(path)


def cmd_init(a, stages):
    t0 = time.time()
    folder = a.dir
    derived = not a.slug
    if derived:
        if not a.snapshot:
            print('init: give --snapshot GAME.z80 (the game\'s name is taken from that file name), or a slug')
            return 2
        a.slug = slug_from_name(a.snapshot)
        why = _slug_taken(a.slug) if a.slug else None
        if why and snapshot_machine(a.snapshot) and not _slug_taken(a.slug + '_' + snapshot_machine(a.snapshot)):
            a.slug += '_' + snapshot_machine(a.snapshot)
    if a.name and not OUT_NAME.match(a.name):
        print('init: --name takes letters, digits, spaces and ()[]._,\'&!+- only, at most 80 characters, no folder')
        return 2
    if not SLUG.match(a.slug or ''):
        print('init: slug must be lower-case letters, digits, underscore' + (' (none could be made from the file name: give one)' if derived else ''))
        return 2
    prob = folder_problem(folder)
    if prob:
        print('init: ' + prob)
        return 2
    if load(folder):
        print('init: RUN.json exists here (a stage is never re-entered); use another folder')
        return 2
    start = a.start or next(iter(stages))
    if start not in stages:
        print('init: --start takes one of: ' + ', '.join(stages))
        return 2
    for key, what in (('snapshot', 'snapshot'), ('rzx', 'recording'), ('clean', 'clean dump')):
        if getattr(a, key, None) and not os.path.isfile(getattr(a, key)):
            if key == 'clean' and os.path.isdir(os.path.dirname(os.path.abspath(a.clean))):
                print('init: NOTE: the file to process %s is not in its folder: A0 asks the notes to name a same-game file of that '
                      'folder (`- %s: <file>: <content reason>`)' % (os.path.basename(a.clean), FILE_KEY))
                continue
            print('init: the %s %s is not a file' % (what, getattr(a, key)))
            return 2
    sk, why_sk = start_key_value(getattr(a, 'start_key', None))
    if why_sk:
        print('init: ' + why_sk)
        return 2
    adopt = getattr(a, 'adopt', False)
    if adopt and (a.path != 'maintainer' or start == next(iter(stages))):
        print('init: --adopt is the maintainer path for a game already on the branch: give --path maintainer and --start B1 (or later)')
        return 2
    known = _converted_game(a.snapshot) if a.snapshot and a.path != 'maintainer' else None
    if known:
        print('init: this snapshot is the game the toolkit already converts (%s). No survey is needed: python nexclash.py patch %s '
              'makes your .nxc (add --nex for the .nex files). Nothing was created here.' % (known, shown(a.snapshot)))
        return 2
    why = _slug_taken(a.slug)
    if why and not adopt:
        print('init: the name %s %s. Give a longer one after `init`, such as %s_48k for a 48K edition (or `python nexclash.py auto` '
              'if this IS that game; a maintainer resuming it on its branch: `--path maintainer --start B1 --adopt`)' % (a.slug, why, a.slug))
        return 2
    given, had = (a.snapshot, a.rzx), os.path.isdir(folder)
    os.makedirs(folder, exist_ok=True)
    a.snapshot, a.rzx, said, stop = _start_from(a.snapshot, a.rzx, folder) if a.snapshot or a.rzx else (None, None, [], None)
    for ln in said:
        print('init: ' + ln)
    if stop:
        print('init: %s. No game was started here.' % stop)
        if not had and not os.listdir(folder):
            os.rmdir(folder)
        return 2
    run = {'game': a.slug, 'path': a.path, 'stage': start, 'attempts': {k: 0 for k in stages}, 'fails': {},
           'design_file': True, 'findings': True, 'passed': {}, 'started': now(), 'parked': None, 'pending': None, 'unparked': [],
           'snapshot': os.path.abspath(a.snapshot) if a.snapshot else None, 'rzx': os.path.abspath(a.rzx) if a.rzx else None}
    if (a.snapshot, a.rzx) != given:
        run['given'] = [os.path.abspath(g) for g in given if g]      # what the user handed in; `snapshot` / `rzx` were made from it
    if getattr(a, 'clean', None):
        run['clean'] = os.path.abspath(a.clean)
    if a.name:
        run['name'] = a.name
    set_start_key(run, sk, 'init')
    if getattr(a, 'grade', None) == 'alpha':
        run['grade'] = 'alpha'                       # absent: a beta run, as every run before
    if adopt:
        run['adopted'] = bool(why)                   # the record or engine was already there (resumed on its branch)
    if getattr(a, 'assistant', None) or getattr(a, 'model', None):
        ses, why = new_session(run, a.assistant, a.model)
        if why:
            print('init: ' + why)
            return 2
        run['session'] = ses
    run['toolkit'] = toolkit_here()                  # a later session must come back to this copy
    keep_gaps(run)
    save(folder, run)
    if derived:
        print('init: internal name %s, from the file name' % a.slug)
    if a.snapshot:
        stem = a.name or os.path.splitext(os.path.basename(a.snapshot))[0]
        print('init: the files made for the player will be named "%s"%s' % (stem, '' if a.name else (
            ' (the user\'s file name). Offer the user ONE chance to choose another, such as the title as their games database '
            'shows it, and carry on without waiting: `%s` any time before hand-in' % command(folder, 'name "Title (Year)(Publisher)"'))))
    print('init: %s, path %s, stage %s%s' % (a.slug, a.path, run['stage'], '' if run['stage'] == next(iter(stages)) else
                                           ' (not the first stage: analysis and design are taken as done)'))
    if getattr(a, 'grade', None) is None and a.path == 'contributor' and run['stage'] == 'A0':
        print('GRADE: this run is for a beta: every check, several sessions. The short way is an alpha: three stages; it starts, it plays, the main '
              'figures have their colours, and it is shown as EXPERIMENTAL. Ask the user once; for an alpha, before the first `check`: `%s`' %
              command(folder, 'grade alpha'))
    said = extend_notes({'slug': run['game']})[0] if run['stage'] == 'A0' and not _is_alpha(run) else None
    if said:
        print(said)
    for line in emulator_lines(run):
        print(line)
    print('Next: %s   (RESUME.md goes in that folder, never in the checkout)' % command(folder, 'next'))
    journal(folder, run, 'init', 0, t0=t0, attempt=0, result='INIT')
    return 0


UNPARK_TEXT = ('Ask the user what to do. Only with their reply: %s\n'
               '(the journal records both; a throwaway reason is refused)')
REWORD_TEXT = ('\nThis park came from the notes\' words: where they say what the game does not have, reword them and `check` again, which clears '
               'it with no unpark. A true gap or question stays in the notes for the user')


def unpark_text(run, folder):
    return UNPARK_TEXT % command(folder, 'unpark --reason WHY --user-words "THEIR REPLY"') + (REWORD_TEXT if run.get('question') and run.get('rescan') else '')


def page_text(stage, run, path):
    st = stage
    if st.page:
        parts = [open(os.path.join(ROOT, PAGES, st.page), encoding='utf-8').read()]
        if path == 'maintainer':
            parts.append(open(os.path.join(ROOT, PAGES, 'MAINTAINER.md'), encoding='utf-8').read())
    else:
        parts = [st.text or '']
    if _is_alpha(run):
        parts = [page_part(parts[0], st.name)]
    return '\n'.join(parts).replace('<slug>', run['game'])


def cmd_next(a, stages):
    t0 = time.time()
    run = load(a.dir)
    if not run:
        print(no_run('next', a.dir))
        return 2
    code = 0
    sk, why_sk = start_key_value(getattr(a, 'start_key', None))
    if why_sk:
        print('next: ' + why_sk)
        return 2
    if set_start_key(run, sk, 'next'):
        print('Start key: %s (RUN.json `start_key`: the machine player presses it first; pace and the look use it when the notes '
              'have no `Pace start`)' % (run.get('start_key') or 'none (cleared)'))
    stoplog.write(a.dir, run['game'], ROOT)
    for line in void_lines(a.dir, run):
        print(line)
    if run.pop('await_next', None) is not None and not run['parked']:
        print('Starting stage %s (the stage before it passed).' % run['stage'])
    save(a.dir, run)
    gate = _owner_gate(a.dir, run, stages)
    if gate:
        print(gate[1])
        if gate[0] == WAITING:
            return WAITING
    if run['parked']:
        print('PARKED %s: %s\n%s' % (run['stage'], run['parked'], unpark_text(run, a.dir)))
        code = 4 if run.get('question') else 3
    elif run['stage'] == 'DONE':
        print('DONE: every stage has passed')
    else:
        st, lean = stages[run['stage']], _is_alpha(run)          # lean: an alpha is shown what an alpha needs
        print('Stage %s of game %s (%s path, attempt %d of %d)' % (st.name, run['game'], run['path'],
                                                                 run['attempts'].get(st.name, 0) + 1, MAX_ATTEMPTS) if not lean else
              'Stage %s of game %s: an ALPHA (%s)' % (st.name, run['game'], ALPHA_WHAT[st.name]))
        if tier_line(st.name) and not lean:
            print(tier_line(st.name))
        for line in known_lines(st.name, measured_rows()) if not lean else []:
            print(line)
        ho = run.get('handover')
        if ho and ho.get('stage') == st.name:
            print('Hand-over: an earlier session stopped early here (%s). The notes in RESUME.md (its hand-over section and anything '
                  'before it) are LEADS to check against the code and a run, not facts: confirm each before you build on it.' % ho['time'])
        ses = run.get('session')
        if ses:
            print('Session: %s, model %s (stated %s)' % (ses['assistant'], ses['model'], ses['since']))
        elif not lean:
            print('Session: not stated. State it once: ' + SESSION_HINT)
        if run.get('mode') == 'bulk':
            ans = run.get('answers') or {}
            print('Mode: bulk (standing answers of %s, sha256 %s): A1 and B2 do not wait for the owner; anything the answers do not '
                  'cover parks with its question (exit 4, QUESTIONS.md); a B2 pass is "look owed". docs/BULK.md' % (
                      ans.get('date'), (ans.get('sha256') or '')[:12]))
        for line in emulator_lines(run) if st.name == 'A0' else []:
            print(line)
        said, more = extend_notes({'slug': run['game']}) if st.name == 'A0' and not lean else (None, False)
        if more:
            print(said)
        print(where_line(run, 'NEXT'))
        print('Runner folder: %s   (FOLDER below; RESUME.md lives there, never in the checkout; no commit holds it)\n' % shown(a.dir))
        print(page_text(st, run, run['path']).rstrip())
        if st.name in ('A1', 'B1', 'B2') and not lean:
            print('\n' + TOOLS_TEXT)
        every = _stage_lessons(st.name, run['game'], None) if not lean or getattr(a, 'lessons', False) else []
        got = every if getattr(a, 'lessons', False) else every[:6]
        if got:
            print('\n## Lessons for this stage and this kind of game\n' + '\n'.join(got))
            if len(every) > len(got):
                print('(%d more lesson cards fit this stage: `%s` lists them all)' % (len(every) - len(got), command(a.dir, 'next --lessons')))
        print('\n## EXIT test (`%s` runs it itself; do not paste a log line instead)' % command(a.dir, 'check --timeout 540'))
        try:
            steps = st.steps(dict(context(a.dir, run, stages, st.name), preview=True))
            for i, s in enumerate(steps, 1):
                print('%d. %s' % (i, s.show.split('   (')[0] if lean else s.show))
        except Need as e:
            print('(needs first: %s)' % e)
        if lean and st.name == 'A0':                 # said once; the alpha check says it again beside its PASS
            from nexclash import alpha
            print('\nNot asked of an alpha, open for beta: ' + '; '.join(alpha.OPEN.values()))
        elif not lean:
            print('\n## Runner stop rule\nTwo failed attempts at this stage, or two fails with the same failing line, park the game '
              '(check exits 3). Stop at the EXIT line; never start the next stage in this session.\n'
              'Stopping before the EXIT line (stage too hard for this model, session too long) spends no attempt: '
              + command(a.dir, 'stop --reason WHY --done ... --unproven ... --corrections ... --next-step ...'))
    journal(a.dir, run, 'next', code, t0=t0, result='NEXT' if code == 0 else 'PARKED')
    return code


RUN_LOCK = 'CHECK.lock'


def locked(fn, a, stages):
    """One check or precheck for a run folder at a time: two started the same steps, each deleting the other's log."""
    path = os.path.join(a.dir, RUN_LOCK)
    if not os.path.isfile(os.path.join(a.dir, 'RUN.json')):
        return fn(a, stages)
    for _ in (1, 2):
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            break
        except FileExistsError:
            pid, new = 0, False
            try:
                new = time.time() - os.path.getmtime(path) < 10          # just made: its number may not be written yet
                with open(path) as f:
                    pid = int(f.read().strip() or 0)
            except (OSError, ValueError):
                pass
            if _alive(pid) if pid else new:
                print('%s: another check or precheck is running on this folder (process %s): wait for it. Nothing was counted '
                      '(a left-over %s with no such process is taken over by itself)' % (a.cmd, pid or 'just starting', RUN_LOCK))
                return 2
            with contextlib.suppress(OSError):          # gone already, or held open: the next try or the message below settles it
                os.remove(path)
    else:
        print('%s: %s cannot be taken: try again' % (a.cmd, RUN_LOCK))
        return 2
    try:
        os.write(fd, str(os.getpid()).encode())
        os.close(fd)
        return fn(a, stages)
    finally:
        with contextlib.suppress(OSError):
            os.remove(path)


def cmd_check(a, stages):
    t0 = time.time()
    run = load(a.dir)
    if not run:
        print(no_run('check', a.dir))
        return 2
    if getattr(a, 'keys', None):
        k = a.keys.strip()
        if k.lower() != 'unknown':
            sys.path.insert(0, ROOT)
            from nexclash.discover import given_keys
            try:
                k = ' '.join(given_keys(k))
            except ValueError as e:
                print('check: --keys: %s' % e)
                return 2
        if k != run.get('keys'):
            run['keys'] = k
            if k != 'unknown' and run['stage'] == 'A0':      # the machine plays again with the user's keys
                run.get('once', {}).pop('A0', None)
                run['pending'] = None
            save(a.dir, run)
    sk, why_sk = start_key_value(getattr(a, 'start_key', None))
    if why_sk:
        print('check: ' + why_sk)
        return 2
    if set_start_key(run, sk, 'check'):
        save(a.dir, run)
    for key in ('snapshot', 'rzx', 'clean'):
        if getattr(a, key, None):
            absent_ok = key == 'clean' and os.path.isdir(os.path.dirname(os.path.abspath(a.clean)))   # A0 names a substitute
            if not os.path.isfile(getattr(a, key)) and not absent_ok:
                print('check: --%s %s: no such file' % (key, getattr(a, key)))
                return 2
            if key == 'rzx':                                # another machine's recording, as init takes it
                _, kept, said, _ = _start_from(None, a.rzx, a.dir)
                print('\n'.join(said), end='\n' if said else '')
                if kept is None:
                    continue
                a.rzx = kept
            if key == 'snapshot' and _tape_line(a.snapshot):
                print('check: --snapshot %s. Nothing was changed or counted' % _tape_line(a.snapshot))
                return 2
            if run.get(key) != os.path.abspath(getattr(a, key)) and run['stage'] == 'A0' and key != 'clean':
                run.get('once', {}).pop('A0', None)          # new evidence: the survey (a once step) runs again
                run['pending'] = None
            run[key] = os.path.abspath(getattr(a, key))
            save(a.dir, run)
    stage = run['stage']
    attempt = run['attempts'].get(stage, 0) + 1

    report = [earlier_line(run)] if earlier_line(run) else []   # lines an exit test reports without stopping (A0: the open calls)

    def done(code, text, line=None, tail=None, result=None, where=None):
        print('\n'.join([text] + report + [where_line(run, where or result)]))
        journal(a.dir, run, 'check', code, line=line, tail=tail, t0=t0, stage=stage, attempt=0 if stage == 'DONE' else attempt, result=result)
        if result == 'PASS' and run.pop('session', None):          # the next stage is a fresh session: it states its own
            save(a.dir, run)
        return code
    pace_park = old_pace_park(run['parked']) if run.get('mode') == 'bulk' else None
    if pace_park is not None:                    # A191: a pace park from before the pace-fix rule; bulk clears it itself
        _speed_flag(dict(context(a.dir, run, stages, stage), run=run), pace_park, 'the parked measurement')
        run['parked'] = run['question'] = run['rescan'] = None
        save(a.dir, run)
        print('UNPARKED %s: pace %.2f below the minimum is a fix the run makes, never a question (bulk): `- Speed revisit:` '
              'written, the run goes on' % (stage, pace_park))
    if run['parked'] and run.get('rescan') and _rescan_clears(context(a.dir, run, stages, stage)):
        run['parked'] = run['question'] = run['rescan'] = None                     # reworded notes: the question is gone (A176)
        save(a.dir, run)
        print('UNPARKED %s: the notes, scanned again, raise no question now (no unpark needed)' % stage)
    if run['parked']:
        return done(4 if run.get('question') else 3, 'PARKED %s: %s\n%s' % (stage, run['parked'], unpark_text(run, a.dir)), result='PARKED')
    gate = _owner_gate(a.dir, run, stages)
    if gate:
        print(gate[1])
        return gate[0]
    if stage == 'DONE':
        return done(0, 'DONE: every stage has passed', result='DONE')
    wait = run.get('await_next')
    if wait and wait.get('stage') == stage:          # a check after a pass never starts the next stage by itself
        print('NOT CHECKED: stage %s has not started, so nothing was run or counted (exit %d: not a pass of %s). %s passed already (%s).\n'
              'NEXT: `%s` starts it (its page and steps); then `check` runs its exit test. A brief that says stop after %s: stop here.' % (
                  stage, NOT_STARTED, stage, wait.get('passed'), wait.get('time'), command(a.dir, 'next'), wait.get('passed')))
        return NOT_STARTED
    ctx = context(a.dir, run, stages, stage)
    ctx['report'] = report
    ctx['rerun'] = bool(getattr(a, 'rerun', False))
    where = ' (runner folder %s)' % a.dir
    def parked(e):
        run['parked'], run['question'], run['pending'] = 'question for the owner at %s: %s' % (stage, e), True, None
        run['rescan'] = bool(getattr(e, 'rescan', False))
        save(a.dir, run)
        return done(4, 'PARKED %s (a question for the owner; not a fail): %s\nWritten to %s. %s' % (
            stage, e, os.path.join(a.dir, 'QUESTIONS.md'), unpark_text(run, a.dir)), line=str(e)[:300], result='PARKED')

    def needs(e):
        if run.get('mode') == 'bulk':                # every owner stop of a bulk run is in QUESTIONS.md too (exit code unchanged)
            _add_questions(a.dir, run['game'], stage, ['needs the owner: %s' % e])
        return done(2, 'NEEDS HUMAN %s: %s%s' % (stage, e, where), result='NEEDS HUMAN')
    try:
        steps = stages[stage].steps(ctx)
    except Need as e:
        return needs(e)
    except Park as e:
        return parked(e)
    pend = run.get('pending')
    start = pend['step'] if pend and pend.get('stage') == stage and pend['step'] < len(steps) else 0
    once = set() if a.rerun else set(run.get('once', {}).get(stage, []))
    if not (pend and pend.get('stage') == stage) and a.timeout < CHECK_MIN_START and any(
            s.argv and not (s.once and i in once) for i, s in enumerate(steps) if i >= start):
        print('check --timeout %g: nothing was started and nothing is counted. `check` is never a quick look: it STARTS the stage\'s '
              'commands, which run on for minutes after it returns. To look without starting anything: `next` (the steps) or '
              '`status`; to run the exit test: `check --timeout 540` (at least %d)' % (a.timeout, CHECK_MIN_START))
        return 2
    for i in range(start, len(steps)):
        step = steps[i]
        if step.once and i in once:
            continue
        log = os.path.join(a.dir, 'logs', '%s-a%d-s%d.log' % (stage, attempt, i))
        try:
            res, line, tail = run_step(step, ctx, log, run, i, max(1.0, a.timeout - (time.time() - t0)))   # one deadline for the whole check
        except Need as e:
            return needs(e)
        except Park as e:
            return parked(e)
        if res == 'running':
            save(a.dir, run)
            return done(124, 'RUNNING %s: step %d of %d still running (%s); no attempt is counted%s. %s'
                        % (stage, i + 1, len(steps), _progress(log, (run.get('pending') or {}).get('started')), kept_line(i), _wait_advice(a.dir, a.timeout)), result='RUNNING')
        if res == 'killed':
            save(a.dir, run)
            return done(124, 'KILLED %s: step %d of %d: %s. Not counted as an attempt. The step starts again from its beginning, so give it one call that '
                        'outlasts it, in a program that lets it run that long (the user\'s own terminal does): `%s`'
                        % (stage, i + 1, len(steps), line, command(a.dir, 'check --timeout %d' % long_enough(ctx.get('ran') or 0))),
                        line=line, tail=tail, result='KILLED')
        if res == 'fail':
            where_log = ' (log: %s)' % log if step.argv else ''
            if step.free:                        # an alpha: the whole list at once, and try again as often as it takes
                save(a.dir, run)
                todo = [x.strip() for x in _log_lines(log) if re.match(r'\s*FAIL\b', x)] or [line] + (tail or [])[-8:]
                return done(1, 'TO DO %s (nothing is counted):\n  %s%s' % (stage, '\n  '.join(todo), where_log), line=line, tail=tail, result='FAIL')
            if isinstance(line, NotCounted):
                save(a.dir, run)
                return done(NOT_COUNTED, 'NOT COUNTED %s: step %d of %d: %s  [not counted: not the game\'s fault; no attempt is '
                            'spent]' % (stage, i + 1, len(steps), line), line=line, tail=tail, result='NOT COUNTED')
            if not step.argv and not isinstance(line, Fault):   # a file or text test: nothing was run, nothing counted or parked
                save(a.dir, run)
                if getattr(step.fn, 'notes', False):                   # the survey is done: what is left is the agent's to write
                    return done(1, 'NOTES TO FILL %s (nothing failed: the runs are done and kept; exit 1 until the notes are ready): %s  [not counted]' % (
                        stage, line), line=line, tail=tail, result='FAIL', where='NOTES')
                return done(1, 'FAIL %s: %s  [not counted: a notes or file test, not a run; steps that passed are kept]' % (stage, line), line=line, tail=tail, result='FAIL')
            crash = toolkit_crash(tail, run['game'])
            if crash:                            # the toolkit's own bug: never the game's attempt
                save(a.dir, run)
                return done(NOT_COUNTED, 'TOOLKIT FAULT %s: step %d of %d crashed inside the toolkit: %s%s  [not counted: no attempt is spent '
                            'on a toolkit bug]. Report it with the log; `check` runs the step again, so first change what it was given '
                            '(another snapshot or recording) or wait for a toolkit fix' % (stage, i + 1, len(steps), crash, where_log),
                            line=crash, tail=tail, result='TOOLKIT FAULT')
            eng = engine_exception(tail, run['game'])
            if eng:                              # the engine raised (international_match_day B1): no check gave a verdict
                save(a.dir, run)
                return done(NOT_COUNTED, 'NOT COUNTED %s: step %d of %d: an exception in the game\'s engine, not a check\'s verdict: '
                            '%s%s  [not counted: no attempt is spent; fix the engine (a cheap run of the code that raised, e.g. '
                            'its negative controls, finds it first), then check again]' % (stage, i + 1, len(steps), eng, where_log),
                            line=eng, tail=tail, result='NOT COUNTED')
            stale = stale_record(tail, run['game'])
            if stale:                            # a build change the record has not caught up with: like a budget fail, no attempt
                save(a.dir, run)
                return done(1, 'STALE RECORD %s: step %d of %d: %s%s  [not counted: the build changed after the record was written; '
                            'run `%s tools/mkrecord.py` for the game, then check again]' % (stage, i + 1, len(steps), stale, where_log, PY),
                            line=stale, tail=tail, result='FAIL')
            run['attempts'][stage] = attempt
            run.setdefault('fail_builds', {}).setdefault(stage, []).append(_out_md5s(a.dir))     # giveback: the same build passes
            fails = run['fails'].setdefault(stage, [])
            same = bool(fails) and fails[-1] == line
            fails.append(line)
            why = None
            if same:
                why = 'same failing line twice'
            elif attempt >= MAX_ATTEMPTS:
                why = '%d failed attempts' % attempt
            if why:
                run['parked'] = '%s at %s: %s' % (why, stage, line)
            save(a.dir, run)
            msg = 'FAIL %s: %s%s  [counted: failed attempt %d of %d]' % (stage, line, where_log, attempt, MAX_ATTEMPTS)
            if why:
                msg += '\n[parked: %s] %s' % (why, unpark_text({}, a.dir))
            return done(3 if why else 1, msg, line=line, tail=tail, result='FAIL')
        if step.once:
            run.setdefault('once', {}).setdefault(stage, []).append(i)
            save(a.dir, run)
    nxt = _order(stages)[_order(stages).index(stage) + 1]
    run['passed'][stage] = now()
    run['stage'], run['pending'] = nxt, None
    if nxt != 'DONE':
        run['await_next'] = {'stage': nxt, 'passed': stage, 'time': run['passed'][stage]}
    save(a.dir, run)
    out = 'PASS %s -> next %s' % (stage, nxt)
    out += mark_lines(ctx, stage)                                    # the check mark: B2 beta, B3 silver (tools/marks.py)
    for i, step in enumerate(steps):                                 # what the agent must see (contribute's file list, upload line)
        if step.echo:
            said = _log_lines(os.path.join(a.dir, 'logs', '%s-a%d-s%d.log' % (stage, attempt, i)))
            out += '\n' + '\n'.join(echo_lines(said, step.echo))
    if _is_alpha(run):
        out += '\n' + '\n'.join(alpha_end(ctx) if nxt == 'DONE' else [])
        report[:] = []
    elif stage == 'A0':          # what the machine played and the open calls in short (the notes hold them), cost, what else it could add
        out += '\n' + '\n'.join(ctx.get('pass_report', report) + cost_lines() + extras_lines(_clash_word(ctx)))
        report[:] = []
    if stage == 'B3':
        out += '\n' + '\n'.join(coverage_lines(ctx))
    if nxt == 'DONE' and run['path'] == 'contributor' and stage == 'B3':
        out += '\n' + '\n'.join(hand_in_lines(ctx))
    if tier_advice(stage, nxt) and not _is_alpha(run):
        out += '\n' + tier_advice(stage, nxt)
    return done(0, out, result='PASS')


def alpha_end(ctx):
    """What the last lines of an alpha run say: the files, how it goes out, how it goes on."""
    from nexclash import userflow
    from pathlib import Path
    rp = _nxc_report(ctx)
    try:
        made = ['The .nxc: %s' % x for x in userflow.read_report_artifacts(rp, Path(rp).read_bytes())]
    except (OSError, ValueError):
        made = []
    return made + (hand_in_lines(ctx) if ctx['run']['path'] == 'contributor' else
                   ['For its PR: python tools/marks.py release %s --alpha --pr N --apply' % ctx['slug']]) + [
        'To go on to a beta: ' + command(ctx['rundir'], 'grade beta')]


def _close_stage_line(ctx, stage):
    """A B2 / B3 pass replaces the notes' old `Stage:` line (one once kept "one counted check failed" after the game passed).
    -> the PASS text's line with what it said, so an open item in it can be written back."""
    import stage_close
    notes = _notes(ctx)
    if notes is None:
        return ''
    state = '%s passed %s (%s). Next: a test on a board%s.' % (stage, now()[:10], 'beta' if stage == 'B2' else 'silver', '' if stage != 'B2' else
                                                           '; B3 makes the hand-in' if ctx['run'].get('path') == 'contributor' else '; B3 is optional')
    new = stage_close.put_stage_line(notes, state)
    if new == notes:
        return ''
    old = ' '.join(m.group(0) for m in stage_close.STAGE_PARA.finditer(notes.replace('\r\n', '\n')))
    _write_notes(ctx, new)
    return '\nNOTES: the old `Stage:` line is replaced (add back what is still open; it said: %s)' % ' '.join(old.split())[:400]


def mark_lines(ctx, stage):
    """After a B2 or B3 pass: the game's check mark (B2 beta, B3 silver), and after B2 the beta release, the default since
    2026-12-21 (owner): B3 is the optional upgrade to silver, run later in bulk. A preview writes nothing."""
    if stage not in ('B2', 'B3') or ctx.get('preview'):
        return ''
    import marks
    facts = None
    if stage == 'B2' and ctx.get('rundir'):                          # the stamp holds only what this run showed
        facts = marks.b2_facts(ctx['rundir'], _notes(ctx), ctx.get('run'), ROOT, (marks.load(ctx['slug'], ROOT) or {}).get('engine'))
    out = '\n' + marks.stage_passed(ROOT, ctx['slug'], stage, facts=facts) + _close_stage_line(ctx, stage)
    if stage == 'B2' and (ctx.get('run') or {}).get('path') == 'contributor':
        out += ('\nB2 passed: the game is a beta. Nothing can be sent yet: stage B3 makes what the user hands in, the .nxc and the two zips (the toolkit '
                'files; the game files), so go on to it')
    elif stage == 'B2':
        out += ('\nRELEASE (beta), the default after B2: python tools/marks.py release %s --beta --pr N --apply (stage close, lessons as new files '
                'in docs/kb/lessons, the game PR and its specnext files, label `mark: beta`); B3 is optional, the upgrade to silver '
                '(docs/MARKS.md)' % ctx['slug'])
    return out


def throwaway(text):
    """A reason or reply that says nothing: under 12 characters, under 3 words, or one of the usual fillers."""
    t = (text or '').strip().lower().rstrip('.!')
    return len(t) < 12 or len(t.split()) < 3 or t in ('retry', 'try again', 'test', 'testing', 'just retry', 'unpark', 'continue', 'ok', 'yes')


def throwaway_reply(text):
    """The user's reply: owners answer short ("Yes, both", A181), so any reply of 2 words or more counts; one bare word
    and the usual fillers do not."""
    t = (text or '').strip().lower().rstrip('.!')
    return len(re.findall(r'\w+', t)) < 2 or t in ('retry', 'try again', 'test', 'testing', 'just retry', 'unpark', 'continue', 'ok', 'yes',
                                                   'go on', 'keep going')


def cmd_unpark(a, stages):
    t0 = time.time()
    run = load(a.dir)
    if not run or not run['parked']:
        print(no_run('unpark', a.dir) if not run else 'unpark: nothing is parked here')
        return 1
    if throwaway(a.reason) or throwaway_reply(a.user_words) or a.reason.strip().lower() == a.user_words.strip().lower():
        print('unpark: refused. This is the USER\'s decision: ask them what to change, then give --reason (what will be different: at least 3 words) '
              'and --user-words (their reply, quoted as they wrote it, short is fine: "Yes, both"; not the same text). The journal records both.')
        return 2
    stage = run['stage']
    if PACE_PARK in run['parked']:                   # another way to make it faster: its rounds again
        run['pace_fix'] = {'builds': [], 'since': now()}
    run['unparked'].append({'time': now(), 'stage': stage, 'reason': a.reason, 'user_words': a.user_words})
    run['parked'], run['pending'] = None, None
    run.pop('question', None)
    run.pop('rescan', None)                          # a later park (three fails) is not one that rewording clears
    run['attempts'][stage], run['fails'][stage] = 0, []
    (run.get('fail_builds') or {}).pop(stage, None)
    save(a.dir, run)
    print('unparked %s: attempts reset; reason and the user\'s words recorded' % stage)
    journal(a.dir, run, 'unpark', 0, line='reason: %s; user said: %s' % (a.reason, a.user_words), t0=t0, stage=stage, attempt=0, result='UNPARKED')
    return 0


def _out_md5s(folder):
    return {os.path.basename(f): bulkmode._md5(f) for f in sorted(glob.glob(os.path.join(folder, 'out', '*.nex')))}


def toolkit_fix(pr, slug, git=None):
    """Is PR #pr a merged toolkit fix this checkout holds? -> (commit, None) or (None, why)."""
    if git is None:
        def git(*argv):
            r = subprocess.run(['git', '-C', ROOT] + list(argv), capture_output=True, text=True, encoding='utf-8', errors='replace')
            return r.stdout if r.returncode == 0 else ''
    hit = [l.split(' ', 1)[0] for l in git('log', 'origin/main', '--format=%H %s').splitlines() if l.rstrip().endswith('(#%d)' % pr)]
    if not hit:
        return None, 'no merge of #%d on origin/main (`git fetch origin main` first; a fix that is not merged gives nothing back)' % pr
    if hit[0] not in git('log', 'HEAD', '--format=%H').split():
        return None, 'this checkout does not hold #%d: merge origin/main first' % pr
    games = {os.path.splitext(os.path.basename(p))[0] for p in glob.glob(os.path.join(ROOT, 'docs', 'records', '*.json'))} | {slug}
    code = [p for p in git('show', '--format=', '--name-only', hit[0]).split() if p.startswith(('nexclash/', 'tools/')) and p.endswith('.py')
            and os.path.splitext(os.path.basename(p))[0] not in games]
    return (hit[0], None) if code else (None, '#%d changes no shared toolkit code' % pr)


def cmd_giveback(a, stages, git=None):
    """One counted check of the current stage back, once a game, when a MERGED toolkit fix proves that the checker, not the game, failed
    it (docs/BULK.md "Attempts"; owner, 2026-12-23)."""
    t0, run = time.time(), load(a.dir)
    stage = (run or {}).get('stage')
    fails = ((run or {}).get('fails') or {}).get(stage) or []

    def refuse(why):
        print('giveback: refused: %s. Nothing was changed' % why)
        return 2
    if not run or not fails or not run['attempts'].get(stage):
        return refuse('no counted failure at stage %s' % stage)
    if run.get('given_back'):
        return refuse('this game had its one check back on %s (#%s)' % (run['given_back']['time'][:10], run['given_back']['pr']))
    k = (a.attempt or len(fails)) - 1
    if not 0 <= k < len(fails):
        return refuse('stage %s has %d counted failure(s)' % (stage, len(fails)))
    if throwaway(a.proof):
        return refuse('--proof says what was run on the failed build and what it says now')
    commit, why = toolkit_fix(a.pr, run['game'], git)
    if why:
        return refuse(why)
    built, line, here = (run.get('fail_builds') or {}).get(stage) or [], fails[k], _out_md5s(a.dir)
    old = len(fails) - len(built)                    # failures from before the MD5s were kept: the files are then older than the failure
    if k >= old:
        same = built[k - old] == here
    else:
        rows = [r for r in journal_rows(os.path.join(a.dir, 'journal.jsonl')) if r.get('stage') == stage and r.get('command') == 'check'
                and r.get('result') == 'FAIL' and r.get('attempt') == k + 1]
        t = calendar.timegm(time.strptime(rows[-1]['time'], '%Y-%m-%dT%H:%M:%SZ')) if rows else 0
        same = all(os.path.getmtime(os.path.join(a.dir, 'out', f)) <= t for f in here)
    if not here or not same:
        return refuse('FOLDER/out does not hold the build that failed: the proof is the old failure passing on the SAME build')
    pre = run.get('precheck') or {}
    if stage == 'B2' and line.startswith(('divergence:', 'look', 'pace')) and not (
            pre.get('result') == 'PASS' and pre.get('checks') == checks_tag(True) and all(pre.get('md5s', {}).get(f) == m for f, m in here.items())):
        return refuse('that failure is one `precheck` looks for: run it with this checkout on the failed build; it has to pass')
    del fails[k]
    if k >= old:
        del built[k - old]
    run['attempts'][stage] -= 1
    if run.get('parked') and not run.get('question'):            # parked by the count, never by a question
        run['parked'] = None
    run['given_back'] = {'time': now(), 'stage': stage, 'pr': a.pr, 'commit': commit[:12], 'line': line, 'proof': a.proof, 'builds': here}
    save(a.dir, run)
    said = 'one official check back at %s: #%d fixed the checker; the failure "%s" passes on the same build: %s' % (stage, a.pr, line[:160], a.proof)
    journal(a.dir, run, 'giveback', 0, line=said, t0=t0, stage=stage, attempt=0, result='GIVEN BACK')
    print('GIVEN BACK: %s\nTELL THE OWNER, each time, in these words. Attempts used at %s now: %d of %d; this game gets no other one back'
          % (said, stage, run['attempts'][stage], MAX_ATTEMPTS))
    return 0


def earlier_line(run):
    spent = run.get('earlier_attempts') or {}
    return 'Counted before a `back` (for the report): %s attempt(s).' % ', '.join(
        '%s %d' % x for x in sorted(spent.items())) if spent else ''


def cmd_back(a, stages):
    """Go back to an earlier stage after a wrong pass (its pass was on stale evidence, or the work changed): that stage and
    every later one lose their pass, attempts, fails and once-steps; journaled with the reason. Not while parked (the
    owner unparks), never forward."""
    t0 = time.time()
    run = load(a.dir)
    if not run:
        print(no_run('back', a.dir))
        return 2
    order = _order(stages)
    to = (a.to or '').upper()
    if to not in stages:
        print('back: --to is one of %s' % ', '.join(stages))
        return 2
    if order.index(to) >= order.index(run['stage']):
        print('back: refused. %s is not before the current stage %s (back only goes to an earlier stage)' % (to, run['stage']))
        return 2
    if run['parked']:
        print('back: refused. The run is parked (%s): the owner unparks it first' % run['parked'])
        return 2
    if throwaway(a.reason):
        print('back: refused. --reason must say why the pass was wrong (at least 3 words, 12 characters), e.g. '
              '"B2 passed on the stale B1 build in out/"')
        return 2
    gone = order[order.index(to):-1]
    was = run['stage']
    if 'A1' in gone and run['passed'].get('A1'):
        keep_gaps(run, True)
    spent = run.setdefault('earlier_attempts', {})    # counted before a `back`: the limits start again, the count does not
    for st in gone:
        counted = run['attempts'].get(st, 0) + bool(run['passed'].pop(st, None))     # fails, and the check that passed
        if counted:
            spent[st] = spent.get(st, 0) + counted
        run['attempts'][st] = 0
        run['fails'].pop(st, None)
        (run.get('fail_builds') or {}).pop(st, None)
        run.get('once', {}).pop(st, None)
    if 'B2' in order and order.index(to) <= order.index('B2'):
        run.pop('look_owed', None)                   # B2 runs again: its look is owed again only if it passes again
    if 'A1' in order and order.index(to) <= order.index('A1'):
        run.pop('approved_by', None)
    if (run.get('handover') or {}).get('stage') in gone:
        run.pop('handover', None)
    run['stage'], run['pending'] = to, None
    run.pop('session', None)
    run.pop('await_next', None)
    run.setdefault('back', []).append({'time': now(), 'from': was, 'to': to, 'reason': a.reason.strip()})
    save(a.dir, run)
    journal(a.dir, run, 'back', 0, line='from %s to %s: %s' % (was, to, a.reason.strip()), t0=t0, stage=to, attempt=0, result='BACK')
    print('back: %s -> %s; the pass of %s cleared, attempts reset; reason journaled. A fresh session runs `next`, then `check`.'
          % (was, to, ', '.join(gone)))
    if earlier_line(run):
        print(earlier_line(run))
    return 0


ONLY_THERE = ' (the simulator reaches play with these keys: in the emulator a press falls where the game does not read it: hold it longer or press it later, until both reach play)'


def _emulator_passes(ctx, start=None, keys=None, at=None):
    """Passes of the original in the emulator with these pace inputs (None: the notes'), None: nobody can say (no emulator, no address, a state in play)."""
    mine, snap = _pace_inputs(ctx), build_snapshot(ctx)
    start, keys, at = [v if g is None else g for g, v in zip((start, keys, at), mine)]
    if bulkmode.emu_missing() or not at or _note_line(_notes(ctx) or '', PLAY_STATE):
        return None
    try:
        orig = bulkmode.pace_original(os.path.join(ctx['rundir'], 'out'), _notes(ctx), snap, start or '', at)[0]
        return orig and bulkmode.jnext_reach(orig, orig, start or '', _held(keys), at, os.path.join(ctx['rundir'], 'precheck', 'jnext', 'original'))['original']['passes']
    except (Exception, SystemExit):             # noqa: BLE001 - the simulator's line stands
        return None


def _other_machine(ctx, *given):
    """The start keys missed play in the simulator: do they reach it in the emulator? -> words for the line, '' when nobody can say."""
    got = _emulator_passes(ctx, *given)
    return '' if got is None else '. In the emulator the same keys miss it too: the keys or the pass address are wrong, not the machine' if not got else (
        '. In the emulator the same keys do reach play (%d passes): only the simulator misses it, a press falls where the game does not read it: hold it longer or press it '
        'later, until both reach play' % got)


def cmd_dryrun(a, stages):
    """Try the pace inputs in the simulator (free: no attempt, no stage change): the notes' `Pace start`, `Pace keys` and
    `Pace pass`, or --start / --keys / --pass, on the original and on FOLDER/out's build."""
    t0 = time.time()
    run = load(a.dir)
    if not run:
        print(no_run('dryrun', a.dir))
        return 2
    ctx = context(a.dir, run, stages, run['stage'])
    nex = None
    if not a.no_build:
        sprites, plain = _out_nexes(a.dir)
        nex = (sprites + plain or [None])[0]
    try:
        probs, lines = dry_run(ctx, nex, a.start, a.keys, getattr(a, 'pass'), a.frames)
    except Exception as e:      # noqa: BLE001 - a tool: say why it could not run
        print('dryrun: could not run: %s' % str(e)[:300])
        return 2
    given = a.start, a.keys, getattr(a, 'pass')
    if probs and probs[0].startswith('original:'):       # both machines are tried where an emulator is set up: which one fails?
        probs[0] += _other_machine(ctx, *given)
    elif not probs and (got := _emulator_passes(ctx, *given)) is not None:
        lines.append('  emulator: the original ran the pass address %d times with these keys' % got)
        probs = [] if got else ['original, in the emulator: the pass address never ran' + ONLY_THERE]
    if nex:
        lines.append('  build: %s, made %s (B2\'s check puts this checkout\'s build there)' % (
            os.path.basename(nex), time.strftime('%Y-%m-%d %H:%M', time.localtime(os.path.getmtime(nex)))))
    print('\n'.join(lines + ['DRY RUN FAIL: ' + p for p in probs] + ([] if probs else ['DRY RUN PASS'])))
    if not probs and (a.start or a.keys or getattr(a, 'pass')):
        print('Write what passed into games/%s.md: %s' % (run['game'], '; '.join(
            '`- %s: %s`' % (k, v) for k, v in (('Pace start', a.start), ('Pace keys', a.keys), ('Pace pass', getattr(a, 'pass'))) if v)))
    journal(a.dir, run, 'dryrun', 1 if probs else 0, line=(probs or ['pass'])[0][:300], t0=t0, attempt=0,
            result='DRY FAIL' if probs else 'DRY PASS')
    return 1 if probs else 0


PRECHECK_VERIFY = '20000'        # precheck --verify: the frames of B2's longest quick verify
PRECHECK_SHORT = '2000'          # and of its short one, first: a test whose frames the short run cuts off fails only there


def _precheck_builds(a, ctx, put):
    """precheck's build: --verify runs B2's long quick verify (free) and takes its .nex files; --nex copies the given files;
    else FOLDER/out as it is. -> (sprite builds, plain builds) in FOLDER/out."""
    out = os.path.join(a.dir, 'out')
    got = []
    if a.verify:
        log = os.path.join(a.dir, 'logs', 'precheck-verify.log')
        os.makedirs(os.path.dirname(log), exist_ok=True)
        print('precheck: the %s- and the %s-frame quick verify run first (about 15 minutes; log %s)' % (PRECHECK_SHORT, PRECHECK_VERIFY, log), flush=True)
        env = dict(os.environ, **(_ref_env(ctx) or {}))
        for q in (PRECHECK_SHORT, PRECHECK_VERIFY):             # each as B2's `check` runs it; the long one only after a pass
            step = _quick_verify(ctx, q)
            key = _verify_key(ctx)
            qlog = log if q == PRECHECK_VERIFY else log.replace('.log', '-%s.log' % q)
            with open(qlog, 'w', encoding='utf-8') as f:
                code = subprocess.call([sys.executable] + step.argv, cwd=ROOT, env=env, stdout=f, stderr=subprocess.STDOUT)
            lines = _log_lines(qlog)
            folder = next((m.group(1) for m in (re.match(r'SELFTEST \w+ \(run folder, reports and logs: (.+)\)\s*$', l.strip())
                                                for l in reversed(lines)) if m), None)
            text = '\n'.join(lines)
            passed = code == 0 and all(n in text for n in step.need) and not any(r in text for r in step.refuse)
            if passed and key and key == _verify_key(ctx):      # B2's `check` takes this pass (reused_pass); not after an edit
                run = load(a.dir)
                for r in (run, ctx['run']):
                    r.setdefault('reuse', {})[_reuse_id(dict(ctx, stage='B2'), step)] = {'key': key, 'log': qlog, 'time': now()}
                save(a.dir, run)
            put('verify', 'PASS' if passed else 'FAIL', 'selftest --verify --quick %s: %s' % (
                q, 'SELFTEST PASSED' if passed else _fail_line(lines, 'exit status %s' % code)))
            if not passed:
                break
        got = sorted(glob.glob(os.path.join(folder, '**', 'verify', '*.nex'), recursive=True)) if folder else []
        ctx['verify_folder'] = folder
    elif a.nex:
        got = [os.path.abspath(f) for f in a.nex]
        for f in got:
            if not (os.path.isfile(f) and f.endswith('.nex')):
                put('build', 'FAIL', '--nex %s: no such .nex file' % f)
                return [], []
    if got:
        os.makedirs(out, exist_ok=True)
        for old in glob.glob(os.path.join(out, '*.nex')):
            if os.path.basename(old) not in {os.path.basename(f) for f in got}:
                os.remove(old)                       # an older build under another name
        for f in got:
            if os.path.abspath(f) != os.path.abspath(os.path.join(out, os.path.basename(f))):
                shutil.copyfile(f, os.path.join(out, os.path.basename(f)))
        _outputs_too(got, out)
    return _out_nexes(a.dir)


NEXLOAD_FRAMES = 3000        # frames of the original watched for a use of a byte NEXLOAD loses
NEXLOAD_KEYS = '60-70:ENTER;100-110:SPACE;140-150:0;180-190:1;220-230:S;260-270:ENTER;300-310:SPACE'     # no `Pace start`
COUNTED, NOT_BY_CHECK = 'check would count it', 'check stops on it, not counted'


def _engine_of(slug):
    try:
        return str(json.load(open(os.path.join(ROOT, 'docs', 'records', '%s.json' % slug), encoding='utf-8')).get('engine') or '')
    except (OSError, ValueError, AttributeError):
        return ''


def _engine_module(slug):
    try:
        return importlib.import_module('nexclash.' + _engine_of(slug)) if _engine_of(slug) else None
    except (ImportError, ValueError):
        return None


def _figure_roles(slug):
    """The engine's RECOLOUR['roles'], {} without one."""
    return (getattr(_engine_module(slug), 'RECOLOUR', None) or {}).get('roles') or {}


def _early_static(ctx):
    """precheck's first tests: notes, record and source alone, each the check's (or the upload's) own function.
    -> [(name, fn -> its line or None, verdict, who refuses)]. FAIL: only a change of the build or of what the look
    reads cures it, so no later step of this precheck can stand. STOP: `check` of this stage refuses it too, a fix that
    leaves this precheck good. TO WRITE: lines only the pictures can give. WARN: this stage's `check` does not ask."""
    import doccheck
    sys.path[:0] = [ROOT] if ROOT not in sys.path else []
    from nexclash import divergence, spritecheck, visiblecheck
    slug, b2_ = ctx['slug'], ctx['run']['stage'] == 'B2'
    notes, engine = _notes(ctx) or '', _engine_of(ctx['slug'])

    def own_bytes(_):
        wrong = divergence.declared(notes)[1]
        return 'the notes\' `%s` / `%s` line: %s (docs/NOTES_LINES.md)' % (divergence.OWN_KEY, divergence.FIGURE_KEY, '; '.join(wrong)) if wrong else None

    def colour_rule(_):
        return '; '.join(doccheck.colour_rule_notes({'games/%s.md' % slug: notes})[0]) or None

    def paint(_):
        return '; '.join(doccheck.paint_one(engine)) or None if engine else None

    def moments(_):
        n = [int(k) for k in re.findall(r'(?m)^\s*[-*]\s*%s (\d+)' % bulkmode.MOMENT, notes)]
        short = [k for k in bulkmode.moment_lines(notes, max(n, default=0))[1] if k in n]
        return '`- %s %s:` says fewer than 3 words: the look takes it as missing' % (bulkmode.MOMENT, short[0]) if short else None

    def without(_):
        rec, src = {'name': slug}, ''
        try:
            with open(os.path.join(ROOT, 'nexclash', '%s.py' % engine), encoding='utf-8', errors='replace') as f:
                src = f.read()
            with open(os.path.join(ROOT, 'docs', 'records', '%s.json' % slug), encoding='utf-8') as f:
                rec = json.load(f)
        except (OSError, ValueError):
            pass                                         # no record yet: a new game
        return spritecheck.asks(rec, engine, src) if src else None

    def visible(_):
        rec = {'name': slug}
        try:
            rec = json.load(open(os.path.join(ROOT, 'docs', 'records', '%s.json' % slug), encoding='utf-8'))
            src = open(os.path.join(ROOT, 'nexclash', '%s.py' % engine), encoding='utf-8', errors='replace').read()
        except (OSError, ValueError):
            return None
        if visiblecheck.applies(rec) and not rec.get('verified') and 'visiblecheck' not in src:
            return 'nexclash/%s.py never calls visiblecheck.report(): no verified stamp (docs/ENGINE_CONTRACT.md)' % engine
        return None

    def notes_figure_lines(_):
        return trialchecks.figure_lines_problem(notes, kept=True)

    def features(_):
        from nexclash import newfeat
        return '; '.join(newfeat.problems(newfeat.features(notes))) or None if '- New feature:' in notes else None

    def size(_):
        p = os.path.join(ROOT, 'games', '%s.md' % slug)
        n = doccheck.lf_size(p) - doccheck.lesson_bytes(p) if os.path.exists(p) else 0
        return 'games/%s.md: %d bytes apart from its lesson sections, the most is %d' % (
            slug, n, doccheck.GAME_BUDGET) if n > doccheck.GAME_BUDGET else None

    def contract(_):
        return '; '.join(doccheck.engine_one(engine)) or None if engine else None

    def record_fields(_):
        from nexclash import records
        try:
            rec = json.load(open(os.path.join(ROOT, 'docs', 'records', '%s.json' % slug), encoding='utf-8'))
        except (OSError, ValueError):
            return None
        return '; '.join(records.include_problems(rec) + records.grade_problems(rec) + records.blocked_problems(rec)) or None

    def lessons(_):
        import learncheck
        if os.path.abspath(learncheck.ROOT) != os.path.abspath(ROOT):
            return None
        with contextlib.redirect_stdout(io.StringIO()):     # its warnings on the other games' notes
            return '; '.join([x for x in learncheck.check() if 'games/%s.md' % slug in x][:3]) or None

    def site_names(_):
        return _b1_files(ctx) if _exists(ctx, 'docs/sites/%s.json' % slug) else None    # no table: the build step says so

    def spans(c):
        why = _hook_spans(c)                    # no build yet, or a snapshot it cannot read: B1's own step says so
        return why if (why or '').startswith('a hook displaces') else None

    def start_line(c):
        return None if _bulk(c) is None or _start_given(c) else 'the notes need `- Pace start: <keys>`: the keys that start a game from the title (docs/PACE.md)'

    def pace_lines(c):                          # as the dry run, the emulator and the look read them, before any of them runs
        from nexclash import pacerun
        start, keys, at = (_note_line(notes, k) for k in ('Pace start', 'Pace keys', 'Pace pass'))
        miss, why = bulkmode.emu_missing(), []
        for fn, line in ((lambda: pacerun.read_keys(start or c['run'].get('start_key') or '', keys or None), ''), (lambda: at and pacerun.addr(at), '`Pace pass`: ')):
            try:
                fn()
            except ValueError as e:
                why.append(line + str(e))
        if not at and not miss:
            why.append('the notes need `- Pace pass: 0xADDR` (code the game runs once a pass: its main loop or screen copy): the emulator counts its passes')
        if miss and _bulk(c) is not None and _is128(c):
            why.append('%s: a 128K game is measured there' % miss)
        return '; '.join(why) or None

    def files(c):
        return None if _exists(c, 'docs/sites/%s.json' % slug) else _b1_files(c)
    b1_, at_b2 = not b2_, 'STOP' if b2_ else 'WARN'          # what only B2's check asks is a warning at B1
    settled = lambda gate: lambda c: _findings(c, gate)        # noqa: E731
    return [('Blitter line', _b2_notes, at_b2, NOT_BY_CHECK), ('findings', settled('finish'), at_b2, NOT_BY_CHECK)] + [
        ('pace start line', start_line, 'STOP', NOT_BY_CHECK)] * b2_ + [('pace lines', pace_lines, 'FAIL', 'every run presses them')] + [
        ('findings before the build', settled('build'), 'STOP', NOT_BY_CHECK),
        ('run files in the checkout', _no_stray, 'STOP', NOT_BY_CHECK), ('game files', files, 'STOP', NOT_BY_CHECK),
        ('own files only', _b1_own, 'STOP', NOT_BY_CHECK), ('engine paint names', _b1_paint, 'STOP', NOT_BY_CHECK),
        ('engine takes the snapshot', _b1_accepts, 'STOP', NOT_BY_CHECK), ('DMA lint', _dma_lint, 'STOP', NOT_BY_CHECK),
        ('recording start', _start_snapshot, 'STOP', NOT_BY_CHECK), ('window gate lines', _window_lines, 'STOP', NOT_BY_CHECK)] * b1_ + [
        ('card budget', _card_budget, 'STOP', NOT_BY_CHECK)] + [
        ('record', _b2_record, 'STOP', NOT_BY_CHECK), ('views', _views_fresh, 'STOP', NOT_BY_CHECK)] * b2_ + [
        ('pace of other loops', _loops_open, at_b2, NOT_BY_CHECK),          # at B1 too: timing a loop takes a while (robocop_2 met it at B2)
        ('approved defaults', _b2_defaults, at_b2, NOT_BY_CHECK),
        ('later parts', _later_build, 'WARN', NOT_BY_CHECK),
        ('site names', site_names, 'FAIL', NOT_BY_CHECK),
        ('open calls', _open_disposed, 'STOP' if b1_ else 'WARN', NOT_BY_CHECK),
        ('IM 2 vector', lambda c: _im2_vector(c, reports=False), 'FAIL', NOT_BY_CHECK),
        ('colour rule', colour_rule, 'FAIL', 'the upload check refuses it'),
        ('hook spans', spans, 'FAIL', NOT_BY_CHECK), ('game OUTs to Next ports', _next_outs, 'FAIL', NOT_BY_CHECK),
        ('game OUTs to sound and joystick ports', lambda c: _next_outs(c, True), 'WARN', NOT_BY_CHECK), ('own bytes lines', own_bytes, 'FAIL', NOT_BY_CHECK),
        ('look moment lines', moments, 'TO WRITE', NOT_BY_CHECK),
        ('paintable engine', paint, 'FAIL', 'the upload check refuses it'),
        ('visible colour', visible, 'WARN', 'B3\'s stamp refuses it'), ('figures without a sprite', without, 'WARN', NOT_BY_CHECK),
        ('notes figure lines', notes_figure_lines, 'FAIL', NOT_BY_CHECK),
        ('new feature lines', features, 'WARN', 'the upload check refuses it'),
        ('notes size', size, 'WARN', 'the upload check refuses it'),
        ('engine contract', contract, 'FAIL', 'the upload check refuses it'),
        ('record fields', record_fields, 'WARN', 'the upload check refuses it'),
        ('lessons', lessons, 'WARN', 'the upload check refuses it'),
        ('template text', _notes_unfilled, 'WARN', 'B3 refuses it'),
        ('own rules', _own_rules, 'FAIL', NOT_BY_CHECK)]                    # last: `selftest --rules` takes the longest


def _static_rows(ctx, put):
    """Every test that needs only notes, record, source or built files (`static`, and precheck's first part)."""
    for step, fn, verdict, who in _early_static(ctx):
        try:
            why = fn(ctx)
        except (Need, Park) as e:
            why = str(e)
        except (Exception, SystemExit) as e:        # noqa: BLE001 - say it, go on to the other tests
            why, verdict = 'could not run: %s' % str(e)[:200], 'WARN'
        if why:
            put(step, verdict, '%s (%s)' % (why, who))
        elif step == 'approved defaults':
            put(step, 'PASS', 'each is met or named')


def cmd_static(a, stages):
    """The notes, record and source tests of the stage's `check` and of precheck, alone: seconds to a minute, no
    emulator, no verify, nothing written."""
    run = load(a.dir)
    if not run or run['stage'] not in ('B1', 'B2'):
        print('static: a run folder at stage B1 or B2 is needed. Nothing was run')
        return 2
    ctx = context(a.dir, run, stages, run['stage'])
    ctx['precheck'], ctx['report'] = True, []
    seen = []

    def put(step, verdict, text):
        seen.append(verdict)
        print('STATIC %-4s %s: %s' % (verdict, step, text), flush=True)
    _static_rows(ctx, put)
    bad = [v for v in seen if v in ('FAIL', 'STOP', 'TO WRITE')]
    print('STATIC %s (nothing counted or written)' % ('NOT PASSED: %d line(s) to fix or write' % len(bad) if bad else 'PASS'))
    return 1 if bad else 0


# `notes`: the steps of a stage that read files alone (the rules exist once, in the step's own function)
NOTES_FNS = {'A1': ('_a1_plan', '_a1_bulk_plan', '_a1_routines', '_colour_rule', '_figure_lines'),
             'B1': ('_no_stray', '_b1_files', '_b1_own', '_open_disposed', '_own_rules', '_b1_paint', '_card_budget', '_colour_rule',
                    '_b1_accepts', '_dma_lint', '_next_outs'),
             'B2': ('_b2_notes', '_own_rules', '_card_budget', '_b2_record', '_b2_look_lines', '_loops_open', '_b2_defaults')}


def _window_lines(ctx):
    """The notes lines the window gate (B1, nexclash/windowcheck.py) reads: there, and readable."""
    sys.path.insert(0, ROOT) if ROOT not in sys.path else None
    from nexclash import windowcheck as w
    notes = _notes(ctx) or ''
    try:
        w.declared(notes)
        w.named_over(notes)
    except Exception as e:      # noqa: BLE001 - the line as written cannot be read
        return '%s (`%s 0xA-0xB, ...: what`; `%s 0xA-0xB: why, 5 words or more`)' % (str(e)[:200], w.KEY, w.OVER)
    if not any(l.startswith(w.KEY) for l in notes.splitlines()):
        return 'no `%s 0xA-0xB: <what they are>` line (the window gate asks for it; `none: <why, 5 words or more>` when no code draws figures there)' % w.KEY
    return None


def _site_names(ctx):
    """One site name the start of another, said as soon as there is a table (final or .planned)."""
    if os.path.exists(os.path.join(ROOT, 'docs', 'records', ctx['slug'] + '.json')):
        return None                                     # a finished game keeps its names
    for tail in ('.json', '.json.planned'):
        try:
            with open(os.path.join(ROOT, 'docs', 'sites', ctx['slug'] + tail), encoding='utf-8') as f:
                clash = site_name_clash([x.get('name', '') for x in json.load(f).get('sites', [])])
        except (OSError, ValueError, AttributeError):
            continue
        return clash and 'site names %s and %s: one is the start of the other: `python -m nexclash.sites unclash %s`' % (
            clash + (ctx['slug'],))
    return None


def _half_read(ctx):
    """Notes lines of which only the first entry is read (nexclash/windowcheck.py half_read) -> (a new game's, a finished one's)."""
    sys.path.insert(0, ROOT) if ROOT not in sys.path else None
    from nexclash import windowcheck as w
    said = '; '.join(w.half_read(_notes(ctx) or '')[:3]) or None
    done = os.path.exists(os.path.join(ROOT, 'docs', 'records', ctx['slug'] + '.json'))
    return (None, said) if done else (said, None)


def cmd_spans(a, stages):
    """B1's hook span step alone, on FOLDER/out's build (seconds; nothing written or counted)."""
    run = load(a.dir)
    if not run:
        print('spans: a run folder is needed. Nothing was run')
        return 2
    ctx = context(a.dir, run, stages, run['stage'])
    try:
        why = _hook_spans(ctx)
    except (Need, Park) as e:
        why = str(e)
    except (Exception, SystemExit) as e:        # noqa: BLE001 - say it, never a traceback
        why = 'could not run: %s: %s' % (type(e).__name__, str(e)[:200])
    print('SPANS %s (nothing counted or written)' % ('FAIL: %s' % why if why else 'PASS'))
    return 1 if why else 0


def _buffer_hint(notes):
    """A named buffer beside named plotters: a plotter that writes only the buffer needs `Figure plotters: none` with why."""
    plot = re.search(r'(?m)^- Figure plotters: (?!none)', notes)
    if plot and re.search(r'(?m)^- Routine 0x\w+: (screen copier|back buffer writer)', notes):
        return ('a buffer is named (screen copier / back buffer writer): plotters that write only there need `- Figure plotters: '
                'none: 0x.. draws into the buffer 0x.., which 0x.. copies to the screen`')
    return None


def cmd_notes(a, stages):
    """Every notes problem of a stage at once: the stage's own file and text tests, nothing run that needs a program or the user,
    nothing written or counted."""
    run = load(a.dir)
    stage = a.stage or (run or {}).get('stage')
    if not run or stage not in NOTES_FNS or stage not in stages:
        print('notes: a run folder and a stage out of %s are needed (notes [STAGE]). Nothing was run' % ', '.join(NOTES_FNS))
        return 2
    ctx = context(a.dir, run, stages, stage)
    ctx['precheck'], ctx['report'] = True, []
    try:
        steps = stages[stage].steps(dict(ctx, preview=True))
    except (Need, Park) as e:
        print('notes: the steps of %s cannot be listed: %s' % (stage, e))
        return 2
    wanted, todo, left = NOTES_FNS[stage], [], []
    for s in steps:
        fn = s.fn
        name = getattr(fn, '__name__', '')
        if fn is not None and name in wanted:
            todo.append((name, fn))
        elif fn is not None and s.show == IM2_STEP + ' (the hook source, before the build)':
            todo.append(('IM 2 vector', fn))
        else:
            left.append(s.show)
    if stage == 'B1':
        todo.append(('_window_lines', _window_lines))
    if stage in ('A1', 'B1'):
        todo.append(('_site_names', _site_names))
    new, old = _half_read(ctx)
    if old:
        print('NOTES HINT half read (a finished game: advisory): %s' % old)
    todo.append(('_half_read', lambda c: new))
    bad = 0
    for name, fn in todo:
        try:
            why = fn(ctx)
        except (Need, Park) as e:
            why = str(e)
        except (Exception, SystemExit) as e:        # noqa: BLE001 - say it, go on to the other tests
            why = 'could not run: %s: %s' % (type(e).__name__, str(e)[:200])
        if name == '_a1_routines' and why:           # one test a line, so every wrong line shows
            rows = ROUTINE_LINE.findall(_notes(ctx) or '')
            simrun, mem = snapshot_view(ctx) if rows else (None, None)
            each = [routine_problems('- Routine %s: %s. Evidence: %s %s' % r, lambda x: simrun.disasm(mem, x)[0]) for r in rows]
            why = [w for w in each if w] or [why]
        for w in why if isinstance(why, list) else [why] if why else []:
            bad += 1
            print('NOTES FAIL %s: %s' % (name.lstrip('_'), w))
    hint = _buffer_hint(_notes(ctx) or '') if stage == 'B1' else None
    if hint:
        print('NOTES HINT buffer plotter: %s' % hint)
    for show in left:
        print('NOTES not run (needs a program or the user): %s' % show[:150])
    print('NOTES %s: %s (nothing counted or written)' % (stage, '%d problem(s)' % bad if bad else 'no problem in the tests run'))
    return 1 if bad else 0


def _figure_parts(ctx, nexes):
    """The verify run's `figure parts` test (nexclash/figpaint.py check) on the build's own outputs."""
    engine = _engine_of(ctx['slug'])
    if not engine:
        return None
    import importlib
    from nexclash import figpaint
    mod = importlib.import_module('nexclash.' + engine)
    if not figpaint.roles(mod):
        return None
    rec = json.load(open(os.path.join(ROOT, 'docs', 'records', '%s.json' % ctx['slug']), encoding='utf-8'))
    files = {rec['outputs'][k]['file'] for k in mod.RECOLOUR.get('outputs', (mod.RECOLOUR['output'],)) if k in rec['outputs']}
    bad = []
    for p in nexes:
        if os.path.basename(p) in files:
            wrong, _ = figpaint.check(open(p, 'rb').read(), mod)
            bad += ['%s: %s' % (os.path.basename(p), w) for w in wrong]
    return '; '.join(bad) or None


def _released_md5s(slug):
    """The .nex MD5s of the game's record on the released main line: {} for a new conversion (or no main to read)."""
    for ref in base_refs():
        r = _git('show', '%s:docs/records/%s.json' % (ref, slug))
        if r.returncode == 0:
            try:
                return {o.get('file'): o.get('md5') for o in json.loads(r.stdout).get('outputs', {}).values()}
            except (ValueError, AttributeError):
                return {}
    return {}


def _nexload_used(ctx, nexes):
    """-> ({build file name: bytes NEXLOAD loses}, {address: ('runs' | 'reads', frame)} of the original,
    [build files whose start the boot model does not follow])."""
    sys.path.insert(0, ROOT)
    from nexclash import nextboot, pacerun, z80tonex
    snap = build_snapshot(ctx)
    s = z80tonex.Z80Snapshot(snap)
    lost, unfollowed = {}, []
    for p in nexes:
        try:
            lost[os.path.basename(p)] = nextboot.nexload_lost(p, s)
        except (ValueError, RuntimeError, KeyError):
            unfollowed.append(os.path.basename(p))
    addrs = {x for v in lost.values() for x in v}
    if not addrs:
        return lost, {}, unfollowed
    start, keys, _ = _pace_inputs(ctx)
    sim, sn = pacerun.original_sim(snap, allow128=True)
    sched = pacerun.schedule(start or NEXLOAD_KEYS, _held(keys), 600)
    return lost, pacerun.first_use(sim, addrs, NEXLOAD_FRAMES, sched, sn.tstates), unfollowed


def _nexload_row(ctx, nexes):
    """-> (FAIL | WARN, line) or None: a build loses bytes to NEXLOAD that the original uses before writing them. A
    build byte-identical to the released one is a warning."""
    lost, used, unfollowed = _nexload_used(ctx, nexes)
    hit = sorted(f for f, v in lost.items() if set(v) & set(used))
    if not hit:
        return ('WARN', 'not judged for %s: the boot model does not follow the start' % ', '.join(unfollowed)) if unfollowed else None
    a = min(set(lost[hit[0]]) & set(used), key=lambda x: (used[x][1], x))
    released = _released_md5s(ctx['slug'])
    paths = {os.path.basename(p): p for p in nexes}
    new = [f for f in hit if released.get(f) != hashlib.md5(open(paths[f], 'rb').read()).hexdigest()]
    return ('FAIL' if new else 'WARN', 'NEXLOAD loses %d byte(s) at 0x5B00-0x5BFF of %s and the original %s 0x%04X before writing it '
            '(frame %d): keep_printer_buffer=True on the Patch and on the plain convert%s' % (
                len(lost[hit[0]]), ', '.join(hit), used[a][0], a, used[a][1],
                '' if new else ' (released as it is: cure it in the next version)'))


def _setup_row(ctx, nexes):
    """-> (FAIL | WARN, line) or None: what a build's start-up left wrong in the Next's own memory (nexclash/setupcheck.py): sprite patterns read
    past their page, a see-through hole in the screen's palette. A build byte-identical to the released one is a warning."""
    from nexclash import setupcheck
    released = _released_md5s(ctx['slug'])
    bad, new = [], False
    for p in nexes:
        name, got = os.path.basename(p), setupcheck.of_build(p)[0]
        if got:
            bad.append('%s: %s' % (name, '; '.join(got)))
            new = new or released.get(name) != hashlib.md5(open(p, 'rb').read()).hexdigest()
    return ('FAIL' if new else 'WARN', ' | '.join(bad) + ('' if new else ' (released as it is: cure it in the next version)')) if bad else None


def _paging_row(ctx, nexes):
    """-> (FAIL | WARN, line) or None. A 128K game's builds run a short while from the start (the notes' Pace start /
    Pace keys): a paging write a 128K and a Next take differently (nextboot.paging_trap) is a FAIL, for a build
    byte-identical to the released one a warning."""
    if not _is128(ctx):
        return None
    sys.path.insert(0, ROOT)
    from nexclash import pacerun, pagingrun, simrun, z80tonex
    start, keys, _ = _pace_inputs(ctx)
    text = pacerun.start_keys(start or '')
    after = max([(b if b is not None else a) + 1 for a, b, _ in simrun.parse_keys(text)] or [0])
    sched = pacerun.schedule(text, pacerun.default_held(keys) if keys is None else _held(keys) or [], after)
    pc = z80tonex.Z80Snapshot(build_snapshot(ctx)).pc
    released = _released_md5s(ctx['slug'])
    bad, new, unrun = [], False, []
    for p in nexes:
        traps, stopped = pagingrun.paging_run(p, pc, keys=sched, held_from=after)
        name = os.path.basename(p)
        if traps:
            bad.append('%s: %s' % (name, pagingrun.paging_line(traps)))
            new = new or released.get(name) != hashlib.md5(open(p, 'rb').read()).hexdigest()
        elif stopped:
            unrun.append('%s (%s)' % (name, stopped))
    if bad:
        return 'FAIL' if new else 'WARN', ('%s: send the write to 0x7FFD from a hook%s' % (
            ' | '.join(bad), '' if new else ' (released as it is: cure it in the next version)'))
    return ('WARN', 'not judged: the start test stopped early for ' + ', '.join(unrun)) if unrun else None


def _stand_row(ctx, sprites):
    """-> (PASS | WARN | TO WRITE | FAIL, line): sprites left on, or wrongly off, at every frame of some windows (nexclash/standcheck.py). A new
    build's fault, or one it cannot judge, asks for a notes line; a FAIL when docs/fault_classes.json says so."""
    sys.path.insert(0, ROOT)
    from nexclash import standcheck
    rzx, res, released = ctx['run'].get('rzx'), None, _is_released(ctx, sprites[0])
    out, why = _stand_json(ctx)[:-5], 'no recording'
    if rzx and os.path.exists(rzx):
        if os.path.exists(out + '.json'):
            os.remove(out + '.json')
        try:
            r = _figure_run([sys.executable, '-m', 'nexclash.standcheck', build_snapshot(ctx), sprites[0], '--rzx', rzx, '--out', out, '--json', out + '.json'])
            why = (r.stderr.splitlines() or ['no output'])[-1][:200]
        except subprocess.TimeoutExpired:
            why = 'longer than %d s' % WINDOW_SECONDS
        res = standcheck.same_build(out + '.json', sprites[0])
    if not res:                                     # kept too: `check` asks by it
        res = dict(build=standcheck.md5(sprites[0]), verdict='NOT JUDGED', faults=[], brief=0, judged=0, frames=0, windows=[], why={}, reason=why)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with open(out + '.json', 'w', encoding='utf-8') as f:
            json.dump(res, f, indent=1)
    return standcheck.step(res, ctx['slug'], released, _notes(ctx) or '')


EARLY_STEP = ('early look: the FINISHED .nex files are started from their title in the emulator with the notes\' `- Pace start:` keys, '
              'plain beside sprites, 4 pictures (FOLDER/early/sheet.png): play reached, the picture neither blank nor frozen, sprites on '
              '(no emulator set up: said, not run)')
EARLY_AT = (100, 300, 500, 700)          # frames after the start keys at which the pictures are taken


def early_shots(snapshot, nex, start, keys, at, out, run_all=None):
    """One finished .nex from its title in JNext (nexclash/jnext.py, the pace meter's own input profile), a held direction
    between the pictures -> [(PNG path, sprites on, Layer 2 on)] for the EARLY_AT frames."""
    sys.path.insert(0, ROOT)
    from nexclash import jnext as J
    prof = bulkmode.emu_profile(start, keys, at)
    play, dirs = prof['play_from'], prof.get('dirs') or []
    os.makedirs(out, exist_ok=True)
    for old in glob.glob(os.path.join(out, 's*.png')) + glob.glob(os.path.join(out, 's*.jns')):
        os.remove(old)
    s = J.Script(J.start_frame(str(nex)))
    s.start_keys(prof)
    last = play
    for k, f in enumerate(EARLY_AT):
        if dirs:
            s.hold(last + 10, [dirs[k % len(dirs)]], play + f - last - 30)
        last = play + f
        s.at(last, '  screenshot "s%d.png"\n  save_snapshot "s%d.jns"\n' % (k, k))
    s.exit_at(last)
    (run_all or J.run_all)([(str(nex), s.text(), out, last + 5, None if run_all else J.card(), None)], 600)
    got = []
    for k in range(len(EARLY_AT)):
        png, jns = os.path.join(out, 's%d.png' % k), os.path.join(out, 's%d.jns' % k)
        if not (os.path.isfile(png) and os.path.isfile(jns)):
            raise ValueError('the emulator gave no picture %d of %s (see %s)' % (k + 1, os.path.basename(str(nex)), os.path.join(out, 'run.log')))
        fr = J.Frame(jns)
        got.append((png, bool(fr.on and fr.sprites()), bool(fr.layer2())))
    return got


def early_judge(shots, sprites_expected):
    """shots: {build name: (is the sprite build, [(PNG, sprites on, Layer 2 on)])} -> the problems. Frozen: one build's
    pictures are all the same while the other's are not (a still screen in both is no verdict: look at the sheet)."""
    sys.path.insert(0, ROOT)
    from nexclash import jnext as J
    papers = {n: [J.png_paper(png).tobytes() for png, _, _ in got] for n, (_, got) in shots.items()}
    moves = {n for n, p in papers.items() if len(set(p)) > 1}
    bad = []
    for n, (sprite, got) in shots.items():
        if all(len(set(zip(p[0::3], p[1::3], p[2::3]))) == 1 for p in papers[n]):
            bad.append('%s: the picture is blank (one colour) at all %d moments' % (n, len(got)))
        elif n not in moves and moves:
            bad.append('%s: the picture is frozen (the same at all %d moments, the other build\'s moves)' % (n, len(got)))
        if sprite and sprites_expected and not any(on or l2 for _, on, l2 in got):
            bad.append('%s: no sprite is shown at any of the %d moments' % (n, len(got)))
    return bad


def early_look(ctx, nexes, run_all=None, reach=None):
    """nexes: [(path, is the sprite build)] -> (problems, sheet path). The reach probe of precheck, then the pictures."""
    start, keys, at = _pace_inputs(ctx)
    held, out = _held(keys), os.path.join(ctx['rundir'], 'early')
    bad, shots = [], {}
    for nex, sprite in nexes:
        name = os.path.basename(nex)
        folder = os.path.join(out, os.path.splitext(name)[0])
        try:
            with contextlib.redirect_stdout(io.StringIO()):     # the meter's own tables
                snap, orig, runs, why = _in_play(ctx, nex)
                if why:
                    raise ValueError(why)
                why = _startup(ctx, nex, reach=reach or bulkmode.jnext_reach) if orig else None
                bad += ['%s: start-up: %s' % (name, why)] if why else []
                if not orig and bulkmode.field(_notes(ctx) or '', bulkmode.PACE_ORIGINAL):
                    orig, why = bulkmode.pace_original(os.path.join(ctx['rundir'], 'out'), _notes(ctx), snap, start or '', at)
                    if why:
                        raise ValueError(why)
                r = (reach or bulkmode.jnext_reach)(orig or snap, runs, start or '', held, at or '', os.path.join(folder, 'reach'))
            bad += ['%s: %s' % (name, p) for p in r['problems']]
            shots[name] = (sprite, early_shots(snap, runs, start or '', held, at or '', folder, run_all))
        except (Exception, SystemExit) as e:        # noqa: BLE001
            bad.append('%s: could not be run: %s' % (name, str(e)[:200]))
    notes = _notes(ctx) or ''
    try:
        source = open(os.path.join(ROOT, 'nexclash', '%s.py' % _engine_of(ctx['slug'])), encoding='utf-8', errors='replace').read()
    except OSError:
        source = ''
    bad += early_judge(shots, 'NO_SPRITES = True' not in source and not bulkmode.no_sprite_route(notes))
    sheet = None
    if shots:
        from nexclash import jnext as J
        sheet = J.contact([png for _, got in shots.values() for png, _, _ in got], os.path.join(out, 'sheet.png'), cols=len(EARLY_AT))
    return bad, sheet


def _early_nexes(ctx):
    plain = bulkmode.plain_builds(os.path.join(ctx['rundir'], 'out'))
    return [(p, False) for p in plain[:1]] + [(s, True) for s in _out_nexes(ctx['rundir'])[0][:1]]


def _early_gate(ctx, look=None):
    """B1 (its build) and B3 (before the whole recording is replayed): early_look on FOLDER/out, once for a build and
    inputs that passed. The released build is not looked at again. A fault is a fix, not counted."""
    if ctx.get('preview'):
        return None
    say = ctx.setdefault('report', []).append
    nexes = _early_nexes(ctx)
    if not nexes:
        say('EARLY LOOK not run: no .nex in %s' % os.path.join(ctx['rundir'], 'out'))
        return None
    md5s = {os.path.basename(p): bulkmode._md5(p) for p, _ in nexes}
    released = _released_md5s(ctx['slug'])
    if released and all(released.get(f) == m for f, m in md5s.items()):
        return None
    miss = bulkmode.emu_missing()
    if miss:
        say('EARLY LOOK not run: %s. Start the finished .nex from its title yourself before any long replay' % miss)
        return None
    inputs = list(_pace_inputs(ctx))
    was = ctx['run'].get('early') or {}
    if was.get('result') == 'PASS' and was.get('md5s') == md5s and was.get('inputs') == inputs:
        return None
    if not (_start_given(ctx) and inputs[2]):
        return 'early look: the notes need `- Pace start: <keys>` (from the title into play) and `- Pace pass: 0xADDR`; try them with `dryrun`'
    bad, sheet = (look or early_look)(ctx, nexes)
    ctx['run']['early'] = {'result': 'FAIL' if bad else 'PASS', 'md5s': md5s, 'inputs': inputs, 'sheet': sheet, 'time': now()}
    save(ctx['rundir'], ctx['run'])
    say('EARLY LOOK %s; look at %s yourself (top: %s)' % ('FAIL' if bad else 'PASS', sheet, ', '.join(os.path.basename(p) for p, _ in nexes)))
    return 'early look: %s (pictures: %s)' % ('; '.join(bad[:4]), sheet) if bad else None


EARLY_PACE_STEP = ('early speed (`python tools/speedtest.py --pair`, minutes): the finished plain and sprite .nex play the same updates; below %.2f the '
                   'hooks are made faster now, before any long replay (not counted; no emulator or not measured: said)' % bulkmode.PACE_MIN)


def _early_pace(ctx, run_=None):
    """B1, after the early look: speedtest --pair on FOLDER/out, once for a build and its pace lines."""
    if ctx.get('preview'):
        return None
    say = ctx.setdefault('report', []).append
    nexes = _early_nexes(ctx)
    if len(nexes) != 2 or bulkmode.emu_missing():
        say('EARLY SPEED not run: %s' % (bulkmode.emu_missing() or 'a plain and a sprite build are needed'))
        return None
    key = [bulkmode._md5(nexes[1][0]), list(_pace_inputs(ctx)), _note_line(_notes(ctx) or '', 'Pace constant') or '']
    was = ctx['run'].get('early_pace') or {}
    if was.get('key') == key and was.get('code') == 0:
        return None
    play = _emu_play(ctx)
    if play and not play[1]:
        say('EARLY SPEED not run: ' + play[0])
        return 'early speed: ' + play[0]
    argv = [sys.executable, 'tools/speedtest.py', '--pair'] + (play[1:] or [nexes[0][0], nexes[1][0]]) + [
        '--notes', os.path.join(ROOT, 'games', ctx['slug'] + '.md'), '--out', os.path.join(ctx['rundir'], 'pace', 'early')] + ['--in-play'] * bool(play)
    r = (run_ or (lambda v: subprocess.run(v, cwd=ROOT, capture_output=True, text=True, encoding='utf-8', errors='replace')))(argv)
    line = next((x for x in r.stdout.splitlines() if x.strip()), (r.stderr.splitlines() or ['no output'])[-1])[:400]
    ctx['run']['early_pace'] = {'key': key, 'code': r.returncode, 'line': line, 'time': now()}
    save(ctx['rundir'], ctx['run'])
    say('EARLY SPEED: ' + line)
    return NotCounted('early speed: %s: faster hooks before the long replays (no attempt counted)' % line) if r.returncode == 4 else None


def cmd_early(a, stages):
    """The early look alone (free): on FOLDER/out's build or --nex FILES (a *_sprites.nex is the sprite build)."""
    run = load(a.dir)
    if not run:
        print(no_run('early', a.dir))
        return 2
    ctx = context(a.dir, run, stages, run['stage'])
    nexes = [(os.path.abspath(f), f.endswith('_sprites.nex')) for f in a.nex] if a.nex else _early_nexes(ctx)
    why = bulkmode.emu_missing() or (None if nexes else 'no .nex in %s: give --nex FILES' % os.path.join(a.dir, 'out'))
    if why:
        print('early: not run: %s' % why)
        return 2
    bad, sheet = early_look(ctx, nexes)
    run['early'] = {'result': 'FAIL' if bad else 'PASS', 'md5s': {os.path.basename(p): bulkmode._md5(p) for p, _ in nexes},
                    'inputs': list(_pace_inputs(ctx)), 'sheet': sheet, 'time': now()}
    save(a.dir, run)
    print('\n'.join(['EARLY FAIL: ' + b for b in bad] + ['EARLY %s; pictures: %s' % ('FAIL' if bad else 'PASS', sheet)]))
    return 1 if bad else 0


REBUILT = re.compile(r'^(OK|FAIL)\s+(\S+) rebuild (\S+\.nex)(?: --strategy \S+)?(?: \(got (\w+)\))?\s*$')


def full_build(ctx):
    """The record's own rebuild (`selftest.py --game`: the full build command, with the last steps an engine's own build() does
    not run) -> ({.nex file the record names: the MD5 the full build gives}, why it could not be judged or None)."""
    slug = ctx['slug']
    if not (os.path.isfile(os.path.join(ROOT, 'selftest.py')) and _record_nexes(slug)):
        return {}, 'no record to rebuild from'
    r = subprocess.run([sys.executable, 'selftest.py', '--game', slug], cwd=ROOT, env=dict(os.environ, **(_ref_env(ctx) or {})),
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    want, got = _record_nexes(slug), {}
    for m in filter(None, map(REBUILT.match, (r.stdout + r.stderr).splitlines())):
        ok, game, name, md5 = m.groups()
        if game == slug and name in want:
            got[name] = want[name] if ok == 'OK' else md5
    if not got:
        return {}, 'the rebuild judged no output: %s' % _fail_line((r.stdout + r.stderr).splitlines(), 'exit status %s' % r.returncode)
    return got, None


def md5_differences(slug, got):
    want = _record_nexes(slug)
    return ['%s: record names %s, the full build gives %s' % (f, want[f][:8], (m or 'nothing')[:8])
            for f, m in sorted(got.items()) if m != want.get(f)]


def write_md5s(slug, got):
    """docs/records/<slug>.json gets the full build's MD5s in `outputs` and in `results` that name the same build; marks,
    stamps and every other field stay. -> the files changed"""
    p = os.path.join(ROOT, 'docs', 'records', '%s.json' % slug)
    with open(p, encoding='utf-8', newline='') as f:
        raw = f.read()
    rec, new, changed = json.loads(raw), {}, []
    for o in rec.get('outputs', {}).values():
        m = got.get(o.get('file'))
        if m and m != o.get('md5'):
            new[o.get('md5')] = m
            o['md5'] = m
            changed.append(o['file'])
    for r in rec.get('results') or []:
        if r.get('build') in new and set(r['build']) != {'0'}:
            r['build'] = new[r['build']]
    if changed:
        text = json.dumps(rec, indent=1, ensure_ascii=False) + ('\n' if raw.endswith('\n') else '')
        with open(p, 'w', encoding='utf-8', newline='') as f:
            f.write(text.replace('\n', '\r\n') if '\r\n' in raw else text)
    return changed


def cmd_md5s(a, stages):
    """Rebuild as the full build command does and hold the record to it; --write puts the builds' MD5s into the record."""
    run = load(a.dir)
    if not run:
        print(no_run('md5s', a.dir))
        return 2
    ctx = context(a.dir, run, stages, run['stage'])
    got, why = full_build(ctx)
    if why:
        print('md5s: not judged: %s' % why)
        return 2
    bad = md5_differences(ctx['slug'], got)
    for b in bad:
        print('MD5S ' + b)
    if bad and a.write:
        done = write_md5s(ctx['slug'], got)
        print('MD5S written into docs/records/%s.json: %s. Then: `python -m nexclash.records views`' % (ctx['slug'], ', '.join(done) or 'nothing'))
        return 0 if len(done) == len(bad) else 1
    print('MD5S %s' % ('DIFFER (`runner.py md5s --write` puts them in the record)' if bad else 'PASS: %d output(s) as the record names them' % len(got)))
    return 1 if bad else 0


def stopped_(rows, a):
    """precheck goes no further: a FAIL among its lines (--anyway: go on)."""
    return not getattr(a, 'anyway', False) and any(r[1] == 'FAIL' for r in rows)


def _save_blocks(ctx, nexes):
    """precheck's step: (verdict, text) - nothing of a build in a block the game loads or saves itself (nexclash/saveblocks.py)."""
    sys.path[:0] = [ROOT] if ROOT not in sys.path else []
    from nexclash import saveblocks
    try:
        faults, said = saveblocks.check(ctx['run']['snapshot'], *nexes)
    except Exception as e:                               # a start state that cannot be read: another step says so
        return 'SKIP', 'not run: %s' % e
    if faults and re.search(r'(?m)^\s*[-*]\s*Load and save blocks:\s*(\S+\s+){4,}', _notes(ctx) or ''):
        return 'WARN', 'declared in the notes: %s' % '; '.join(faults[:3])
    if faults:
        return 'FAIL', '%s. Shown not to matter: `- Load and save blocks: <why>` in the notes. Load a save made by the original in the build to see it' % '; '.join(faults[:3])
    return 'PASS', 'nothing of the build in: %s' % '; '.join(said[:4]) if said else 'the code shows no load or save'


def _rom48_reads(ctx, nexes):
    """precheck's step: (verdict, text) - a 48K run reads none of the ROM bytes the build holds (nexclash/rom48.py)."""
    sys.path[:0] = [ROOT] if ROOT not in sys.path else []
    from nexclash import rom48
    try:
        faults = rom48.check(ctx['run']['snapshot'], *nexes)
    except Exception as e:                               # a .nex the simulator cannot start
        return 'SKIP', 'not run: %s' % str(e)[:200]
    if faults:
        return 'FAIL', '%s. See it: the build on a 48K, or the game\'s own machine test' % '; '.join(faults[:3])
    return 'PASS', 'none read (a 128K that does not stand as a 48K is not asked)'


def _disk_of(ctx, engine):
    """The disk in the game's reference folder that this engine builds from, told by its sectors; None: there is none"""
    from nexclash import diskset
    for f in sorted(glob.glob(os.path.join(glob.escape(_ref_dir(ctx)), ctx['slug'], '*'))):
        try:
            if diskset.is_disk(f) and diskset.engine_of(diskset.Disk(f))[0] == engine:
                return f
        except (OSError, ValueError):
            pass
    return None


def _hook_times_tried(ctx):
    """precheck's step: (verdict, text) or None - the engine's hook_times() is called once (nexclash/looppace.py)."""
    sys.path[:0] = [ROOT] if ROOT not in sys.path else []
    from nexclash import looppace, z80tonex
    engine, run = _engine_of(ctx['slug']), ctx['run']
    try:
        module = importlib.import_module('nexclash.' + engine) if engine else None
        if module is None or not run.get('rzx') or not run.get('snapshot'):
            return None
        if not hasattr(module, 'hook_times'):
            return 'SKIP', 'not measured, because nexclash/%s.py has no hook_times(): %s' % (engine, looppace.INSTEAD)
        patch = looppace.patch_of(module, _disk_of(ctx, engine))
        patch.apply(z80tonex.Z80Snapshot(run['snapshot']))
        said = looppace.tried(module, patch, run['rzx'])
    except Exception as e:
        said = 'cannot say: %s: %s' % (type(e).__name__, str(e)[:200])
    if said is None:
        return 'PASS', 'called over the recording\'s start'
    if said.startswith('cannot say'):
        return 'SKIP', 'not measured, because: %s (nexclash/%s.py): %s' % (said, engine, looppace.INSTEAD)
    return 'FAIL', '%s (nexclash/%s.py)' % (said, engine)


def _start_shifts(ctx):
    """precheck's step: (verdict, text) or None - each `Pace start` press a few frames earlier and later (nexclash/startshift.py)."""
    sys.path[:0] = [ROOT] if ROOT not in sys.path else []
    from nexclash import designsim, startshift
    from skoolkit.snapshot import Snapshot
    try:
        start, _, at = _pace_inputs(ctx)
        if not start or not ctx['run'].get('snapshot'):
            return None
        passed = int(at, 0) if at and re.fullmatch(r'0x[0-9A-Fa-f]+', at.strip()) else None
        lines = startshift.check(designsim.load(Snapshot.get(ctx['run']['snapshot'])), start, passed)
    except Exception as e:                               # keys this check cannot press
        return 'SKIP', 'not run: %s' % str(e)[:200]
    if lines:
        return 'WARN', '%s. Look at both screens; move the press or drop it (`- Pace start:`)' % '; '.join(lines[:3])
    return 'PASS', 'the same screen with each press %d frames earlier and later' % startshift.SHIFT


def _reach_rows(ctx, put, nexes):
    """precheck, the emulator: does play start in each build with the notes' keys? -> the original it was held against"""
    start, keys, at = _pace_inputs(ctx)
    miss = bulkmode.emu_missing()
    need_emu = _bulk(ctx) is not None and _is128(ctx)
    if miss:
        put('reach, JNext', 'FAIL' if need_emu else 'SKIP', 'not run: %s%s' % (miss, ' (this 128K game\'s check needs it)'
                                                                              if need_emu else ''))
    orig, plays = build_snapshot(ctx), {}
    play = _play(ctx)
    if play:
        put('play state', 'FAIL' if play[1] else 'PASS', play[1] or 'both builds stand in play with the same registers and RAM (Next model); '
            'reach, pace and look start there, the start-up is judged apart')
        for nex in [] if play[1] else nexes:
            orig, plays[nex] = _in_play(ctx, nex, play)[1:3]
            if not miss:
                try:
                    why = _startup(ctx, nex, reach=bulkmode.jnext_reach)
                except (Exception, SystemExit) as e:        # noqa: BLE001
                    why = 'could not run: %s' % str(e)[:200]
                put('start-up, JNext, %s' % os.path.basename(nex), 'FAIL' if why else 'PASS', why or 'its own start comes to the first question or menu by keys')
    elif nexes and not miss and bulkmode.field(_notes(ctx) or '', bulkmode.PACE_ORIGINAL):
        got, why = bulkmode.pace_original(os.path.join(ctx['rundir'], 'out'), _notes(ctx), orig, start or '', at)
        if why:
            put('pace original', 'FAIL', why)
        orig = got or orig
    for nex in ([] if miss or play and play[1] else nexes):
        name = os.path.basename(nex)
        try:
            r = bulkmode.jnext_reach(orig, plays.get(nex, nex), start or '', _held(keys), at or '',
                                     os.path.join(ctx['rundir'], 'precheck', 'jnext', os.path.splitext(name)[0]))
        except (Exception, SystemExit) as e:        # noqa: BLE001
            r = {'problems': ['could not run: %s' % str(e)[:200]], 'warnings': []}
        o, b = r.get('original') or {}, r.get('build') or {}
        text = '; '.join(r['problems']) + (ONLY_THERE if r['problems'] and not o.get('passes') else '') or ('play reached: %s passes (original %s), first at frame %s%s' % (
            b.get('passes'), o.get('passes'), b.get('first'), ', JNext pace %.4f' % r['ratio'] if r.get('ratio') else ''))
        put('reach, JNext, %s' % name, 'FAIL' if r['problems'] else 'PASS', text + ''.join('; WARNING: ' + w for w in r['warnings']))


def _registers_row(ctx, put):
    """precheck: every register at every patched site (tools/deadcheck.py, 128K too) -> why it could not be judged, or None"""
    try:                                     # every register at every patched site, 128K too
        got = _deadcheck(ctx)
    except Exception as e:      # noqa: BLE001 - a step that could not run is its failing line
        got = 'could not run: %s' % str(e)[:200]
    said = ctx.get('deadcheck') or ['not run']
    passed = any(l == 'deadcheck: PASS' for l in said)
    why = next((l.strip() for l in said if 'NOT RUN' in l and l.strip() != 'deadcheck: NOT RUN'), said[-1])
    put('registers', 'FAIL' if got else 'WARN' if any(l.startswith('WARN') for l in said) else 'PASS' if passed else 'SKIP',
        got if got else (next((l for l in said if l.startswith('WARN')), said[-1] if passed else why))[:300])
    return None if got or passed or any(l.startswith('WARN') for l in said) else why[:200]


HOOKS_LINE = 'Registers tested by'


def _hooks_open(ctx, sprites, why):
    """precheck: neither the divergence check nor the register check judged the build's hooks -> the notes line to write, or None
    (a released build; the line is there). `check` asks by the kept text."""
    if not why or not sprites or _is_released(ctx, sprites[0]) or _hooks_said(_notes(ctx) or ''):
        return None
    return ('no check has looked at what the hooks give back to the game (divergence: not run; registers: %s). Compare the registers at every '
            'hook\'s exit with the original\'s in a test of your own, then write `- %s: <the test, the hooks by address, what it compared>`' % (why, HOOKS_LINE))


def _hooks_said(notes):
    return len((bulkmode.field(notes, HOOKS_LINE) or '').split()) >= 5


def _pace_rows(ctx, put, sprites, late):
    """precheck: the emulator meter's run and what the speed rules say of the two figures. late: the STOPs check meets only after its long verify"""
    start, keys, at = _pace_inputs(ctx)
    bulk, miss, play = _bulk(ctx) is not None, bulkmode.emu_missing(), _play(ctx)
    if miss:
        put('pace, emulator', 'FAIL' if bulk and _is128(ctx) else 'SKIP', 'not run: %s' % miss)
    else:
        bulkmode.emu_pace(ctx['rundir'], build_snapshot(ctx), start or '', _held(keys), at or '', state=_note_line(_notes(ctx) or '', 'Pace state') or '',
                          constant=_note_line(_notes(ctx) or '', 'Pace constant') or '',
                          original='' if play else _note_line(_notes(ctx) or '', bulkmode.PACE_ORIGINAL) or '', play=_emu_play(ctx))
    verdict, said = bulkmode.emu_irq(ctx['rundir'], _notes(ctx) or '')
    put('interrupts', {None: 'SKIP', 'PASS': 'PASS', 'LOSES': 'FAIL'}.get(verdict, 'WARN'), said if verdict == 'LOSES' else said[:600])
    pace, src, _ = bulkmode.worst_pace(ctx['rundir'], ctx.get('pace_worst'), notes=_notes(ctx) or '')
    third = bulkmode.thirds_open(ctx['rundir'], _notes(ctx) or '')
    drift = bulkmode.drift_open(ctx['rundir'], bulkmode._md5(sprites[0]) if sprites else None, _notes(ctx) or '', ctx.get('pace_worst'))
    if drift:
        late.append('pace, drift')
        put('pace, drift', 'STOP', '%s (check stops on it, not counted)' % drift)
    elif third and (pace is None or pace >= bulkmode.PACE_MIN):
        late.append('pace, thirds')
        put('pace, thirds', 'STOP', '%s (check stops on it, not counted)' % third)
    need = bulkmode.emu_needed(pace, src, bulkmode.sim_kind(ctx['rundir'])) if bulk else None
    if need:
        late.append('pace, emulator needed')
        put('pace, emulator needed', 'STOP', '%s (check stops on it, not counted)' % need)
    if pace is not None and pace < bulkmode.PACE_MIN:
        late.append('pace')
    put('pace', 'STOP' if pace is not None and pace < bulkmode.PACE_MIN else 'PASS' if pace is not None else 'SKIP',
        'not measured' if pace is None else '%.4f (%s)%s' % (pace, src, '; below the %.2f minimum: check\'s pace fix step asks '
                                                             'for faster hooks (not counted)' % bulkmode.PACE_MIN
                                                             if pace < bulkmode.PACE_MIN else ''))


def _look_rows(ctx, put):
    """precheck: the bulk look's measured checklist, and the notes lines it asks for"""
    try:
        got = _b2_look_bulk(ctx)
    except (Need, Park) as e:
        got = str(e)
    for l in ctx['report']:
        if l.startswith(('BULK LOOK', 'LOOK ')):
            print('  ' + l)
    put('look', 'PASS' if got is None else 'FAIL', 'the measured %s (check then asks for the `- Look moment K:` lines)' % (
        ctx.get('look_passed') or 'checklist') if got is None else ('%s (check would %s)' % (got, 'count it' if isinstance(got, Fault) else 'not count it')))
    if got is None and ctx.get('look_few'):
        put('look, pictures', 'TO WRITE', '%s (check stops on it, not counted)' % ctx['look_few'])
    if got is None and ctx.get('look_lines'):
        put('look, moment lines', 'TO WRITE', '%s (check stops on it, not counted)' % ctx['look_lines'])


ONLY = ('reach', 'pace', 'registers', 'look')        # precheck --only: one of its long steps


def cmd_precheck(a, stages):
    """Free, never counted: the steps of B2's `check` that judge the build, on FOLDER/out's build with the same inputs: the
    dry runs (the pace inputs reach play in the simulator), a short JNext reach probe of every .nex (did play start with the
    notes' `Pace start` / `Pace keys`, and how many passes went by), the pace (simulator, and the emulator meter where
    `check` runs it), the divergence check on the sprite build (a hook side effect there is a counted fault in `check`; FOLDER/pace
    keeps its result for this build, `check` does not run it again) and the bulk look's measured checklist. One line per step. It writes no attempt, mark, flag or notes
    line; a pass is kept in RUN.json `precheck` (the build's MD5s, the inputs), which bulk B2's `check` asks for.
    First every test that needs only notes, record, source or built files, all at once, then the original's dry run; a FAIL
    among them ends the run there (--anyway: go on). --only STEP: that step alone, on FOLDER/out as it is; RUN.json keeps the last full one."""
    t0, only = time.time(), getattr(a, 'only', None)
    do = lambda step: only in (None, step)
    if only and a.verify:
        print('precheck: --only judges the build that is there. Leave out --verify, or give its files with --nex')
        return 2
    run = load(a.dir)
    if not run:
        print(no_run('precheck', a.dir))
        return 2
    stage = run['stage']
    if stage not in ('B1', 'B2'):
        print('precheck: the stage is %s: it checks a build, at B1 or B2. Nothing was run' % stage)
        return 2
    ctx = context(a.dir, run, stages, stage)
    ctx['precheck'], ctx['report'] = True, []
    rows = []

    def put(step, verdict, text):
        rows.append((step, verdict, text))
        print('PRECHECK %-4s %s: %s' % (verdict, step, text), flush=True)

    def early(step, fn, verdict, who):
        try:
            why = fn(ctx)
        except (Need, Park) as e:
            why = str(e)
        except (Exception, SystemExit) as e:        # noqa: BLE001 - say it, go on to the other tests
            why, verdict = 'could not run: %s' % str(e)[:200], 'WARN'
        if why:
            put(step, verdict, '%s (%s)' % (why, who))
    def stopped():
        return stopped_(rows, a)
    gone = drop_old_look(os.path.join(ctx['rundir'], 'look'))
    if gone:
        print('PRECHECK: %d look picture(s) of an earlier version of the checks removed: the look makes them again' % gone)
    if only:
        a.anyway = True                          # one step: every line of it
    else:
        _static_rows(ctx, put)

    def dry(nex=None):                           # the pace inputs in the simulator: the original, or one build
        try:
            probs, lines = dry_run(ctx, nex)
        except Exception as e:      # noqa: BLE001 - a step that could not run is its failing line
            probs, lines = ['could not run: %s' % str(e)[:200]], []
        for l in lines:
            print('  ' + l.strip())
        put('reach, simulator, %s' % (os.path.basename(nex) if nex else 'original'), 'FAIL' if probs else 'PASS',
            probs[0] + (_other_machine(ctx) if probs[0].startswith('original:') else '') if probs else 'the pass runs often after the start keys')
    text = _notes(ctx) or ''                     # wrong keys make every later step judge the title: first, and alone (a built original: after the build)
    built = bool(_note_line(text, PLAY_STATE) or bulkmode.field(text, bulkmode.PACE_ORIGINAL))
    if do('reach') and not built and not stopped():
        dry()
    if stage == 'B2' and not only and not a.nex and not stopped_(rows, a):       # minutes at most, and before every long step
        got, why = full_build(ctx)
        for b in md5_differences(ctx['slug'], got):
            put('full build', 'FAIL', '%s (`runner.py md5s --write` puts the build\'s into the record; an engine\'s own build() leaves out '
                'the last steps)' % b)
        if why and why != 'no record to rebuild from':
            put('full build', 'WARN', 'not judged: %s' % why)
    if a.verify and stopped():
        sprites, plain = [], []
    else:
        sprites, plain = _precheck_builds(a, ctx, put)
    nexes = plain + sprites
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    md5s = {os.path.basename(f): md5(f) for f in nexes}
    want = _record_nexes(run['game'])
    if a.verify and not nexes and stopped():
        pass                                     # nothing was built: the FAIL lines above are why
    elif not sprites:
        put('build', 'FAIL', 'no *_sprites.nex in %s: give the build with --nex FILES, or --verify' % os.path.join(a.dir, 'out'))
    else:
        diff = [f for f in sorted(set(want) | set(md5s)) if f in want and md5s.get(f) != want[f]]
        put('build', 'PASS' if not diff or stage != 'B2' else 'WARN' if only else 'FAIL', ', '.join('%s %s' % (f, m[:8]) for f, m in sorted(md5s.items())) + (
            '; not the record\'s: %s (record %s, here %s): build it again or run mkrecord.py' % (
                diff[0], want[diff[0]][:8], (md5s.get(diff[0]) or 'none')[:8]) if diff else ''))
        if diff and stage == 'B2' and not (a.verify or a.nex or only):   # FOLDER/out left from an older build: judge nothing else
            print('  the other build steps were not run: their lines would read as this build\'s')
            nexes, sprites = [], []
    if do('reach') and nexes and not stopped():
        for nex in [None] * built + nexes:
            dry(nex)
    kept, sprites = sprites, [] if only else sprites         # the rows from here to the long steps
    if sprites and (said := _hook_times_tried(ctx)):
        put('hook_times', *said)
    if sprites and (said := _start_shifts(ctx)):
        put('start keys shifted', *said)
    if sprites and run.get('snapshot'):
        put('load and save blocks', *_save_blocks(ctx, nexes))
        put('ROM read by a 48K', *_rom48_reads(ctx, sprites))
    if sprites:
        early('figure lines', _figure_lines_built, 'FAIL', NOT_BY_CHECK)
        if ctx.get('verify_folder'):                         # B2's tests of the verify run's own reports
            early('planted faults', lambda c: _negatives(c, NEGATIVES_NEEDED), 'FAIL', NOT_BY_CHECK)
            early('IM 2 vector, build', _im2_vector, 'FAIL', NOT_BY_CHECK)
        early('figure parts', lambda c: _figure_parts(c, nexes), 'FAIL', COUNTED)
        put('joystick', *_joystick_notice(ctx))             # a notice, never a FAIL
        try:
            got = _nexload_row(ctx, nexes)
        except (Exception, SystemExit) as e:        # noqa: BLE001
            got = ('WARN', 'could not be measured: %s' % str(e)[:200])
        if got:
            put('NEXLOAD', *got)
        try:
            got = _setup_row(ctx, nexes)
        except (Exception, SystemExit) as e:        # noqa: BLE001
            got = ('WARN', 'could not be measured: %s' % str(e)[:200])
        if got:
            put('start-up', *got)
        try:
            got = _paging_row(ctx, nexes)
        except (Exception, SystemExit) as e:        # noqa: BLE001
            got = ('WARN', 'could not be measured: %s' % str(e)[:200])
        if got:
            put('128K paging', *got)
        if not stopped():
            try:
                got = _stand_row(ctx, sprites)
            except (Exception, SystemExit) as e:        # noqa: BLE001
                got = ('WARN', 'could not be measured: %s' % str(e)[:200])
            put('sprites left on or off', *got)
            if stage == 'B1':                       # minutes; plotters that draw into a buffer were told only by the counted check
                try:                                # a fault is a FAIL; a line the notes lack is written while the rest runs
                    why = _b1_window(ctx)
                except (Exception, SystemExit) as e:        # noqa: BLE001
                    why = 'could not run: %s' % str(e)[:200]
                if why:
                    put('window gate', 'TO WRITE' if '- Windows seen:' in why else 'FAIL', '%s (B1 stops on it)' % why)
    if stopped():
        print('PRECHECK STOP: nothing after this can make these pass. Fix every FAIL line above, then run precheck again '
              '(--anyway runs the rest now)')
        nexes, sprites = [], []
    else:
        sprites = kept
    start, keys, at = _pace_inputs(ctx)
    bulk = _bulk(ctx) is not None
    late, hooks = [], None                       # the STOPs check meets only after its long verify: its gate refuses them
    look = look_settings(_notes(ctx) or '', _bulk(ctx)) if bulk else None         # as read now: an edit while it runs is new
    if nexes:
        if do('reach'):
            _reach_rows(ctx, put, nexes)
        if do('pace'):
            _b2_pace(ctx)
        if not only:
            try:
                got = _b2_divergence(ctx)
            except Exception as e:      # noqa: BLE001 - a step that could not run is its failing line
                got = 'could not run: %s' % str(e)[:200]
            verdict, said = ctx.get('divergence') or (None, 'not run: %s' % ('a 128K game' if _is128(ctx) else 'the line above says why'))
            put('divergence', 'FAIL' if got else 'PASS' if verdict == 'PASS' else 'SKIP' if verdict is None else 'WARN',
                '%s (check would %s)' % (got, 'count it' if isinstance(got, Fault) else 'not count it') if got else said[:300])
        if do('registers'):
            why = _registers_row(ctx, put)
            hooks = None if only or (ctx.get('divergence') or ('UNMEASURED',))[0] != 'UNMEASURED' else _hooks_open(ctx, sprites, why)
            if hooks:
                put('hooks, registers', 'TO WRITE', '%s (check stops on it, not counted)' % hooks)
        if do('pace'):
            _pace_rows(ctx, put, sprites, late)
        if bulk and do('look'):
            ctx['pace_apart'] = bool(only)
            _look_rows(ctx, put)
        elif do('look'):
            put('look', 'SKIP', 'single mode: the user\'s look')
    failed = [r for r in rows if r[1] == 'FAIL']
    stops = [r for r in rows if r[1] == 'STOP']
    write = [r for r in rows if r[1] == 'TO WRITE']
    held = [r for r in stops if r[0] in late]
    first = (failed + held + stops + write)[:1]
    line = ('%s: %s' % first[0][::2]) if first else 'pass'
    if only:                                         # never counted as a precheck: what `check` asks for is the full one
        journal(a.dir, load(a.dir), 'precheck --only %s' % only, 1 if first else 0, line=line[:300], t0=t0, attempt=0)
        print('PRECHECK --only %s: %s. This step alone: nothing counted, nothing kept; `check` asks for the full precheck' % (
            only, '%s: %s' % (first[0][1], line) if first else 'PASS'))
        return 1 if first else 0
    run = load(a.dir)                                # what a step saved; the counters are never written here
    run['precheck'] = {'result': 'FAIL' if failed else 'STOP' if held else 'PASS', 'checks': checks_tag(True), 'files': checks_files(), 'md5s': md5s,
                       'inputs': [start, keys, at], 'look': look, 'time': now(), 'stage': stage, 'line': line[:300],
                       'moments': len(ctx.get('look_shots') or []) or None, 'few': ctx.get('look_few'), 'hooks': hooks}
    save(a.dir, run)
    journal(a.dir, run, 'precheck', 1 if first else 0, line=line[:300], t0=t0, attempt=0,
            result='PRECHECK FAIL' if failed or stops else 'PRECHECK PASS')
    stoplog.write(a.dir, run['game'], ROOT)          # what held the run up so far, for the Friction line and the repair list
    word = 'FAIL: ' if failed else 'STOP: ' if stops else 'TO WRITE: ' if write else ''
    print('PRECHECK %s (free: no attempt counted, nothing marked)%s' % (
        word + line if word else 'PASS', '' if failed or held else '; bulk B2 `check` takes this build%s' % (
            ' once the %d STOP / TO WRITE line(s) above are done (it stops on each, not counted)' % len(stops + write) if stops + write else ' now')))
    return 1 if first else 0


def cmd_stop(a, stages):
    """An early stop: no attempt spent, a journal line, and the fixed hand-over section in RESUME.md (runner folder)."""
    t0 = time.time()
    run = load(a.dir)
    if not run or run['stage'] == 'DONE':
        print(no_run('stop', a.dir) if not run else 'stop: every stage has passed')
        return 1
    if throwaway(a.reason):
        print('stop: refused. --reason must say why this session stops (at least 3 words, 12 characters), e.g. '
              '"the hook debug needs a stronger model"')
        return 2
    empty = [n for n in ('done', 'unproven', 'next_step') if not (getattr(a, n) or '').strip()]
    if empty:
        print('stop: refused. Give --%s (write "nothing" when that is the truth)' % ' --'.join(n.replace('_', '-') for n in empty))
        return 2
    stage, when = run['stage'], now()
    section = handover_text(stage, a.reason.strip(), a.done.strip(), a.unproven.strip(), (a.corrections or '').strip() or 'none',
                            a.next_step.strip(), when)
    path = os.path.join(a.dir, 'RESUME.md')
    write_handover(path, section)
    run['handover'] = {'time': when, 'stage': stage, 'reason': a.reason.strip()}
    save(a.dir, run)
    journal(a.dir, run, 'stop', 0, line='reason: %s' % a.reason.strip(), t0=t0, stage=stage, attempt=0, result='STOPPED')
    if run.pop('session', None):                     # this session ends here; the next one states its own
        save(a.dir, run)
    print('stopped %s early: no attempt spent; hand-over written to %s' % (stage, path))
    print('Next: a fresh session runs `%s`; it reads the hand-over as leads to check.' % command(a.dir, 'next'))
    for line in known_lines(stage, measured_rows())[:2]:
        print(line)
    print(where_line(run, 'STOPPED'))
    return 0


def cmd_session(a, stages):
    """The session statement: assistant and model once per session (every journal line carries them until the stage passes
    or stops); --tokens N stores a number the user gave, for this session so far."""
    t0 = time.time()
    run = load(a.dir)
    if not run or run['stage'] == 'DONE':
        print('session: no stage is running here')
        return 1
    ses = run.get('session')
    if a.assistant or a.model:
        ses, why = new_session(run, a.assistant, a.model)
        if why:
            print('session: refused. ' + why)
            return 2
    elif not ses:
        print('session: refused. State the session first: ' + SESSION_HINT)
        return 2
    if a.tokens is not None and a.tokens < 0:
        print('session: refused. --tokens is a count the user read from their assistant (0 or more), never an estimate')
        return 2
    run['session'] = ses
    save(a.dir, run)
    journal(a.dir, run, 'session', 0, t0=t0, attempt=0, result='SESSION', tokens=a.tokens)
    print('session: %s, model %s at %s; every journal line carries them until this stage passes or stops%s'
          % (ses['assistant'], ses['model'], run['stage'], '' if a.tokens is None else '; tokens so far: %d (the user\'s number)' % a.tokens))
    return 0


def cmd_report(a, stages):
    """Stage by model from journals: runs, passes, attempts, early stops, time, tokens. --models / --into feed
    docs/stage_models.json."""
    paths = journal_paths(a.paths or [a.dir])
    journals = one_per_run([rows for rows in (journal_rows(p) for p in paths) if rows])
    if not journals:
        print('report: no journal found in %s' % ', '.join(a.paths or [a.dir]))
        return 1
    groups = stage_report(journals)
    if a.into:
        rows = model_rows(groups)
        n = write_models(a.into, rows)
        print('report: %d row(s) from %d run(s) merged into %s (%d row(s) in it)' % (len(rows), len(journals), a.into, n))
        return 0
    if a.models:
        print(json.dumps({'results': model_rows(groups)}, indent=1))
        return 0
    print('Stage report from %d run(s) (a contribution zip\'s copy of a journal counts once). time min: first to last line at '
          'the stage; command s: the commands\' own time; tokens: numbers users gave; no session stated: %s.' % (len(journals), UNSTATED))
    for line in report_lines(groups):
        print(line)
    return 0


def cmd_ownfiles(a, stages=None):
    """The own-files check for CI or a reviewer: exit 0 when the branch holds only this game's files, 1 with the list."""
    if not SLUG.match(a.slug):
        print('ownfiles: slug must be lower-case letters, digits, underscore')
        return 2
    base, rows, added = branch_diff(a.base)
    if base is None:
        print('ownfiles: no merge base with %s' % (a.base or 'origin/main'))
        return 2
    bad = foreign_files(a.slug, rows, added, lesson_texts(rows, base), views=True)
    for line in bad:
        print('needs a maintainer decision: ' + line)
    print('ownfiles %s: %s' % (a.slug, '%d shared file(s)' % len(bad) if bad else 'only its own files'))
    return 1 if bad else 0


def cmd_status(a, stages):
    n = 0
    top = os.path.abspath(a.dir)
    for d, dirs, files in os.walk(top):
        dirs[:] = [x for x in dirs if x not in ('.git', 'node_modules', '__pycache__', 'logs', 'out')]
        if d[len(top):].count(os.sep) > 4:
            dirs[:] = []
        if 'RUN.json' in files:
            run = load(d)
            if not run:
                continue
            rel = os.path.relpath(d, top).replace(os.sep, '/')
            state = ('question' if run.get('question') else 'parked') if run['parked'] else ('done' if run['stage'] == 'DONE' else 'ok')
            if run.get('mode') == 'bulk':
                state += ' bulk' 
            print('%-24s %-11s stage %-4s attempts %-14s %-7s started %s  %s' % (
                run['game'], run['path'], run['stage'], ','.join('%s:%s' % kv for kv in run['attempts'].items()), state,
                run['started'], rel))
            print('  ' + where_line(run, 'STATUS'))
            for line in void_lines(d, run):
                print('  ' + line)
            sr, rf = run.get('speed_revisit'), run.get('runs_fast')
            if sr:
                print('  speed revisit: pace %.2f (%s, %s) below 1.00 of the original: make the hooks faster' % (
                    sr['pace'], sr.get('source') or '?', (sr.get('time') or '')[:10]))
            if rf:
                print('  runs fast: ratio %.4f (%s, %s) above 1.02 of the original: the overall timing rule; hold it to time' % (
                    rf['pace'], rf.get('source') or '?', (rf.get('time') or '')[:10]))
            n += 1
    if not n:
        print('status: no RUN.json found under %s' % top)
    return 0


def cmd_mode(a, stages):
    """single (the default) or bulk with the owner's standing answers file: recorded in RUN.json with its sha256, journaled."""
    t0 = time.time()
    run = load(a.dir)
    if not run:
        print(no_run('mode', a.dir))
        return 2
    if _is_alpha(run) and a.mode == 'bulk':
        print('mode: refused. An alpha asks its user one question and takes no standing answers; a bulk run is for a beta (`grade beta` first)')
        return 2
    if a.mode == 'single':
        if a.answers:
            print('mode: single takes no --answers (the user answers each game)')
            return 2
        run['mode'] = 'single'
        run.pop('answers', None)
        line = 'single: the user answers A1 (`Approved:`) and B2 (`Look:`) for this game'
    else:
        if not a.answers:
            print('mode: bulk needs --answers FILE: the owner\'s standing answers (docs/BULK.md)')
            return 2
        ans, why = bulkmode.read_answers(a.answers, approved_ok)
        if why:
            print('mode: refused. ' + why)
            return 2
        bad = not_user(ans['words'])
        if bad:
            print('mode: refused. The standing answers say "%s": the owner writes them, in their words' % bad)
            return 2
        run['mode'] = 'bulk'
        run['answers'] = {k: ans[k] for k in ('path', 'sha256', 'date', 'words', 'pace')}
        line = 'bulk: standing answers of %s (sha256 %s), pace threshold %.2f%s' % (
            ans['date'], ans['sha256'], ans['pace'], ' (the answers say %.2f: raised to the owner\'s minimum)' % ans['pace_raised_from']
            if ans.get('pace_raised_from') else '')
    save(a.dir, run)
    journal(a.dir, run, 'mode', 0, line=line, t0=t0, attempt=0, result='MODE')
    print('mode ' + line)
    if run['mode'] == 'bulk' and run['passed'].get('A1') and run['passed'].get('B2'):
        print('mode: note: A1 and B2 have passed here, and they are the stages bulk mode changes')
    return 0


def cmd_batch_report(a, stages):
    """One report (markdown) and one before / after gallery (HTML) over many runner folders: the owner looks once a batch."""
    folders = bulkmode.runs_under(a.paths or [a.dir])
    if not folders:
        print('batch-report: no RUN.json under %s' % ', '.join(a.paths or [a.dir]))
        return 1
    out = os.path.abspath(a.out or a.dir)
    prob = folder_problem(out)
    if prob:
        print('batch-report: -o ' + prob)
        return 2
    os.makedirs(out, exist_ok=True)
    rows = []
    for f in folders:
        try:
            rows.append(bulkmode.game_row(f, ROOT, approved_ok))
        except (OSError, ValueError) as e:
            print('batch-report: skipped %s: %s' % (f, e))
    md, page = os.path.join(out, 'batch_report.md'), os.path.join(out, 'batch_gallery.html')
    with open(md, 'w', encoding='utf-8') as f:
        f.write(bulkmode.report_text(rows))
    with open(page, 'w', encoding='utf-8') as f:
        f.write(bulkmode.gallery_html(rows, out))
    n = {}
    for r in rows:
        n[r['state']] = n.get(r['state'], 0) + 1
    print('batch-report: %d game(s) (%s); look owed: %d' % (len(rows), ', '.join('%d %s' % kv[::-1] for kv in sorted(n.items())),
                                                            sum(r['look_owed'] for r in rows)))
    print('  report:  %s\n  gallery: %s' % (md, page))
    return 0


# --- self check: planted tests, no game data ---
def selfcheck():
    import shutil
    import tempfile
    import stagecheck
    bad = []

    def want(cond, what):
        if not cond:
            bad.append(what)
    # later parts: A0's verdicts on made-up results (the finder's own faults: nexclash/laterparts.py selfcheck)
    from nexclash import laterparts as lp
    saved_later = {k: globals()[k] for k in ('_later_found', '_notes', '_given_media')}
    try:
        for name, res, note, stop, warn in (
                ('cure', {'verdict': lp.MISSING, 'cure': 'make it'}, '- Later parts: served: from the tape blocks', 'make it', False),
                ('no cure, no line', {'verdict': lp.MISSING}, '', 'the notes need', False),
                ('no cure, says held', {'verdict': lp.MISSING}, '- Later parts: held: all of it in banks', 'but the check says', False),
                ('no cure, served', {'verdict': lp.MISSING}, '- Later parts: served: from the tape blocks', None, False),
                ('cannot tell', {'verdict': lp.UNKNOWN}, '- Later parts: none: the loader is the first load', None, True),
                ('nothing', {'verdict': lp.NONE}, '- Later parts: <held | served: how>', None, False)):
            full = dict({'why': 'planted', 'evidence': [], 'alert': [], 'cure': None, 'missing': [], 'bytes': 0}, **res)
            globals().update(_later_found=lambda c, simulate=True, f=full: f, _notes=lambda c, n=note: n, _given_media=lambda c: ([], []))
            c = {'slug': 'zed', 'run': {}, 'rundir': ''}
            with contextlib.redirect_stdout(io.StringIO()):
                got = _later_parts(c)
            want((stop in (got or '')) if stop else got is None, 'later parts, %s: %r' % (name, got))
            want(any('WARN Later parts' in x for x in c.get('report', [])) is warn, 'later parts, %s: the report: %s' % (name, c.get('report')))
    finally:
        globals().update(saved_later)
    # scrub: planted private data must go, ordinary text must stay
    private = 'C:' + chr(92) + 'Users' + chr(92) + 'me' + chr(92) + 'game.z80 /home/me/data/a.rzx ~/x/y ' + 'ab12' * 10 + \
              ' 3E 00 C3 12 34 F5 21 00 40 11 01 40 01 FF 17 ' + 'QUJD' * 12
    out = scrub(private)
    want('Users' not in out and 'home' not in out and 'ab12ab12' not in out and 'QUJDQUJD' not in out and '3E 00 C3' not in out
         and '~/' not in out, 'scrub left a planted path, hex run or blob: ' + out)
    spaced = chr(92).join(('D:', 'My Games', 'run one'))                  # a run folder with spaces: replaced as a whole, not cut at the space
    out = scrub('saved ' + spaced + chr(92) + 'RUN.json and ' + spaced.replace(chr(92), '/') + '/journal.jsonl', [spaced])
    want('My Games' not in out and 'run one' not in out and 'Games' not in out, 'scrub cut a known folder with spaces at the space: ' + out)
    md5 = 'd41d8cd98f00b204e9800998ecf8427e'
    want(scrub('md5 ' + md5 + ' and ' + md5.upper()) == 'md5 ' + md5 + ' and ' + md5.upper(), 'scrub removed a 32-digit MD5')
    want('<hex>' in scrub('sha ' + md5 + 'ab12'), 'scrub kept a 34-digit hex run')
    bt = tempfile.mkdtemp(prefix='runner_blocked_')                  # a build step of a blocked record WARNs; others do not
    try:
        os.makedirs(os.path.join(bt, 'docs', 'records'))
        for n, extra in (('held', {'blocked': {'reason': 'reference files not available', 'since': '2026-12-19',
                                               'missing': ['held/held.z80']}}), ('free', {})):
            json.dump(dict({'name': n}, **extra), open(os.path.join(bt, 'docs', 'records', n + '.json'), 'w'))
        w = blocked_warn('held', ['selftest.py', '--game', 'held'], bt)
        want(bool(w) and w.startswith('WARN held blocked') and 'held/held.z80' in w, 'blocked: a build step did not WARN: %s' % w)
        want(blocked_warn('held', ['nexclash.py', 'auto', 'x.z80'], bt) == w, 'blocked: nexclash.py auto did not WARN')
        want(blocked_warn('held', ['-m', 'nexclash.survey', 'x.z80'], bt) is None, 'blocked: a non-build step WARNed')
        want(blocked_warn('free', ['selftest.py', '--game', 'free'], bt) is None, 'blocked: a record without the flag WARNed')
    finally:
        shutil.rmtree(bt, ignore_errors=True)
    keep = 'PASS B1 -> next B2; docs/sites/x.json 0x3e 2000 frames, SELFTEST PASSED, md5 deadbeef'
    want(scrub(keep) == keep, 'scrub changed ordinary text: ' + scrub(keep))
    for name in STAGES:                                      # every stage names a tier; the wording is short and names no vendor or model
        want(name in STAGE_TIER and STAGE_TIER.get(name) in TIERS, 'stage %s has no capability tier' % name)
    want([STAGE_TIER[n] for n in ('A0', 'A1', 'B1', 'B2', 'B3')] == ['Operator', 'Analyst', 'Builder', 'Builder', 'Operator'], 'tier table changed')
    ml = mark_lines({'slug': 'no_such_game_zz'}, 'B2')
    want('MARK: none' in ml and 'RELEASE (beta)' in ml and not mark_lines({'slug': 'x'}, 'B1') and not mark_lines({'slug': 'x', 'preview': 1}, 'B3'),
         'B2 pass: the mark line and the beta release line')
    for t, meaning in TIERS.items():
        want(6 <= len(meaning.split()) <= 10, 'tier %s: meaning is not 6 to 10 words: %s' % (t, meaning))
        want(not re.search(r'claude|opus|sonnet|haiku|gpt|gemini|openai|anthropic|llama|mistral|qwen', t + meaning, re.I), 'tier %s names a model or vendor' % t)
    want(tier_line('B2').startswith('Capability tier: Builder - ') and '\n' not in tier_line('B2'), 'tier line shape')
    # model guidance on a pass: higher / lower / equal tier for the next stage, one sentence that says why a fresh session
    for st_, nx_, word in (('A0', 'A1', 'HIGHER'), ('A1', 'B1', 'HIGHER'), ('B1', 'B2', 'EQUAL'), ('B2', 'B3', 'LOWER')):
        adv = tier_advice(st_, nx_)
        want(word in adv and 'fresh session is cheaper' in adv and '\n' not in adv and adv.count('. ') == 0, 'tier advice %s->%s: %s' % (st_, nx_, adv))
    want(tier_advice('B3', 'DONE') == '' and tier_advice('F1', 'F2') == '', 'tier advice where no tier is known')
    # measured results per stage and model: the data file is well formed, and `next` labels them as few-game measurements
    rows_m = measured_rows()
    want(rows_m and all(r.get('stage') in STAGE_TIER and r.get('model') and r.get('result') in ('passed', 'stopped early')
                        and isinstance(r.get('games'), int) and r['games'] >= 1 for r in rows_m), 'docs/stage_models.json malformed')
    kl = known_lines('B1', [{'stage': 'B1', 'model': 'M big', 'result': 'passed', 'games': 1},
                            {'stage': 'B1', 'model': 'M small', 'result': 'stopped early', 'games': 2}, {'stage': 'A0', 'model': 'X', 'result': 'passed', 'games': 1}])
    want(len(kl) == 3 and kl[0] == 'Known to work at B1: M big (1 game).' and 'M small (2 games)' in kl[1] and 'X' not in ' '.join(kl)
         and 'few games' in kl[2], 'known lines: %s' % kl)
    want(known_lines('A0', []) == [], 'known lines with no measurement')
    # the hand-over section: written once, replaced (not doubled) by a second stop, earlier notes kept
    with tempfile.TemporaryDirectory() as th:
        rp = os.path.join(th, 'RESUME.md')
        open(rp, 'w', encoding='utf-8').write('# notes\nold lead\n')
        write_handover(rp, handover_text('B1', 'r one', 'd', 'u', 'none', 'n', 't1'))
        write_handover(rp, handover_text('B1', 'r two', 'd', 'u', 'none', 'n', 't2'))
        txt_h = open(rp, encoding='utf-8').read()
        want(txt_h.startswith('# notes\nold lead') and txt_h.count(HANDOVER_START) == 1 and 'r two' in txt_h and 'r one' not in txt_h
             and all(h in txt_h for h in ('### Done', '### Unproven', '### Corrections', '### Exact next step')), 'hand-over section: ' + txt_h)
    # the stage report: old journals (no assistant / model / tokens) still load as unstated; a contribution zip's journal is
    # read; early stops count; the --models rows have the data file's shape and merge into it (same key replaced, others kept)
    with tempfile.TemporaryDirectory() as tr:
        old_j = os.path.join(tr, 'a', 'journal.jsonl')
        os.makedirs(os.path.dirname(old_j))
        open(old_j, 'w', encoding='utf-8').write(
            '{"time": "2026-01-01T10:00:00Z", "stage": "B1", "command": "next", "result": "NEXT", "wall_s": 1}\n'
            '{"time": "2026-01-01T10:30:00Z", "stage": "B1", "command": "check", "result": "FAIL", "exit": 1, "wall_s": 60}\nnot json\n')
        new_l = [dict(time='2026-01-02T10:00:00Z', stage='B1', command='check', result='PASS', assistant='Asst A', model='Model big', session='s1', wall_s=30),
                 dict(time='2026-01-02T09:00:00Z', stage='B1', command='session', result='SESSION', assistant='Asst A', model='Model big', session='s1', tokens=900),
                 dict(time='2026-01-02T11:00:00Z', stage='A1', command='stop', result='STOPPED', assistant='Asst A', model='Model small', session='s2')]
        os.makedirs(os.path.join(tr, 'b'))
        with zipfile.ZipFile(os.path.join(tr, 'b', 'nexclash_contribution_zed.zip'), 'w') as z:
            z.writestr('journal.jsonl', '\n'.join(json.dumps(r) for r in new_l) + '\n')
        zj = os.path.join(tr, 'b', 'nexclash_contribution_zed.zip')
        with zipfile.ZipFile(os.path.join(tr, 'nojournal.zip'), 'w') as z:
            z.writestr('KNOWLEDGE.md', 'x')
        want(len(journal_note(zj)) == 1 and 'user names removed' in journal_note(zj)[0] and 'tell the user' in journal_note(zj)[0]
             and journal_note(os.path.join(tr, 'nojournal.zip')) == [] and journal_note(os.path.join(tr, 'none.zip')) == [],
             'hand-in does not say the zip holds the journal')
        os.remove(os.path.join(tr, 'nojournal.zip'))
        found = journal_paths([tr])
        want(len(found) == 2 and len(journal_rows(found[0])) == 2, 'journal paths / old journal rows: %s' % found)
        # field test: a runner folder holds its journal and the contribution zip with a shorter copy of it: one run, not two
        open(os.path.join(tr, 'b', 'journal.jsonl'), 'w', encoding='utf-8').write('\n'.join(json.dumps(r) for r in new_l[:2]) + '\n')
        runs = one_per_run([journal_rows(p) for p in journal_paths([tr])])
        want(len(journal_paths([tr])) == 3 and len(runs) == 2 and sorted(len(r) for r in runs) == [2, 3], 'one journal per run: %s' % runs)
        os.remove(os.path.join(tr, 'b', 'journal.jsonl'))
        g = stage_report([journal_rows(p) for p in found])
        want(g[('B1', UNSTATED, UNSTATED)]['attempts'] == 1 and g[('B1', UNSTATED, UNSTATED)]['span_s'] == 1800
             and g[('B1', 'Asst A', 'Model big')] ['passes'] == 1 and g[('B1', 'Asst A', 'Model big')]['tokens'] == 900
             and g[('A1', 'Asst A', 'Model small')]['stops'] == 1, 'stage report: %s' % g)
        mr = model_rows(g)
        want(mr == [{'stage': 'A1', 'model': 'Model small', 'result': 'stopped early', 'games': 1},
                    {'stage': 'B1', 'model': 'Model big', 'result': 'passed', 'games': 1}], 'model rows: %s' % mr)
        sm = os.path.join(tr, 'stage_models.json')
        open(sm, 'w', encoding='utf-8').write(json.dumps({'about': 'x', 'results': [
            {'stage': 'B1', 'model': 'Model big', 'result': 'passed', 'games': 5}, {'stage': 'A0', 'model': 'Model z', 'result': 'passed', 'games': 2}]}))
        want(write_models(sm, mr) == 3 and measured_rows(sm) == [mr[1], {'stage': 'A0', 'model': 'Model z', 'result': 'passed', 'games': 2}, mr[0]]
             and json.load(open(sm, encoding='utf-8'))['about'] == 'x', 'write_models merge: %s' % measured_rows(sm))
        want(b'\r' not in open(sm, 'rb').read() and known_lines('B1', measured_rows(sm))[0] == 'Known to work at B1: Model big (1 game).',
             'report --into: the file is not LF, or `next` does not read the merged rows: %s' % known_lines('B1', measured_rows(sm)))
        saved_root = globals()['ROOT']                                   # --into with no FILE: the data file `next` reads
        globals()['ROOT'] = os.path.join(tr, 'root')
        try:
            os.makedirs(os.path.join(ROOT, 'docs'))
            with contextlib.redirect_stdout(io.StringIO()):
                code = main(['report', zj, '--into'])
            want(code == 0 and {'stage': 'B1', 'model': 'Model big', 'result': 'passed', 'games': 1} in measured_rows(),
                 'report --into with no FILE did not feed %s: %s' % (MEASURED, measured_rows()))
        finally:
            globals()['ROOT'] = saved_root
        rl = report_lines(g)
        want(rl[0].startswith('stage') and 'early stops' in rl[0] and len(rl) == 4 and rl[1].startswith('A1'), 'report lines: %s' % rl)
        # as a user runs it: a fresh process, so no earlier check has put the toolkit on the path
        p_ = subprocess.run([sys.executable, os.path.abspath(__file__), 'report', zj], capture_output=True, text=True, cwd=tr)
        want(p_.returncode == 0 and 'Model big' in p_.stdout, 'bad: report on a zip in a fresh process: %s' % (p_.stdout + p_.stderr)[-400:])
        # review_1226_2: a contribution zip from someone else whose journal.jsonl inflates past the member cap is not read
        from nexclash.userflow import MAX_FILE as cap
        big = os.path.join(tr, 'big_contribution.zip')
        with zipfile.ZipFile(big, 'w', zipfile.ZIP_DEFLATED) as z:
            z.writestr('journal.jsonl', (json.dumps(new_l[0]) + '\n') * (cap // 100 + 1))
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            got = journal_rows(big)
        want(os.path.getsize(big) < cap and zipfile.ZipFile(big).getinfo('journal.jsonl').file_size > cap and got == []
             and 'larger than' in err.getvalue(), 'bad: an oversized zip journal was read (%d rows): %s' % (len(got), err.getvalue()))
    # review_1226_2: a user name equal to a word of the fixed fields (git user.name Claude, CI login runner) leaves them alone;
    # the free text (line, tail) is still scrubbed, in the journal as written and as it goes in the zip
    saved_users = _USERS[:]
    _USERS[:] = ['runner', 'Claude']
    try:
        with tempfile.TemporaryDirectory() as tu:
            ses = {'assistant': 'Claude Code', 'model': 'Claude Opus', 'since': '2026-12-15T00:00:00Z'}
            journal(tu, {'game': 'zed', 'stage': 'B1', 'session': ses}, 'python tools/runner.py -d F check', 0,
                    line='checked by Claude', tail=['runner was here'], result='PASS')
            from nexclash import reference_pack as rp_
            for e in (json.loads(open(os.path.join(tu, 'journal.jsonl'), encoding='utf-8').read()),
                      json.loads(rp_.scrubbed_journal(os.path.join(tu, 'journal.jsonl')).decode('utf-8'))):
                want((e['assistant'], e['model'], e['command']) == ('Claude Code', 'Claude Opus', 'python tools/runner.py -d F check')
                     and e['line'] == 'checked by <user>' and e['tail'] == ['<user> was here'],
                     'bad: the user-name scrub rewrote a fixed journal field or kept a name in the free text: %s' % e)
            journal(tu, {'game': 'zed', 'stage': 'B1', 'session': ses}, 'check', 0, line='PASS', result='PASS')
            mr = model_rows(stage_report([journal_rows(os.path.join(tu, 'journal.jsonl'))]))
            want(mr == [{'stage': 'B1', 'model': 'Claude Opus', 'result': 'passed', 'games': 1}], 'bad: model rows from a scrubbed journal: %s' % mr)
    finally:
        _USERS[:] = saved_users
    # user names: whole words only, any case, in the journal as written and as it goes in the zip
    want(scrub_users('run by Ann Lee, ann lee; annlee stays', ['Ann Lee']) == ('run by <user>, <user>; annlee stays', 2), 'scrub_users')
    me = user_names()
    if me:
        want(me[0] not in scrub('note by %s here' % me[0]), 'the runner scrub kept this computer\'s user name')
        with tempfile.TemporaryDirectory() as tu:
            pj = os.path.join(tu, 'journal.jsonl')
            open(pj, 'w', encoding='utf-8').write(json.dumps({'line': 'by %s in %s' % (me[0], os.path.expanduser('~'))}) + '\n')
            from nexclash import reference_pack as rp_
            got = rp_.scrubbed_journal(pj).decode('utf-8')
            want(me[0].lower() not in got.lower() and '<user>' in got, 'the zip journal kept a user name or home path: ' + got)
    # own-files scan
    want(not foreign_files('zed', [('nexclash/zed.py', 9, 0), ('games/zed.md', 3, 0), ('docs/kb/games/zed.json', 1, 0),
                                   ('nexclash/engines.py', 1, 0), ('nexclash/detectors.py', 6, 0)],
                           {'nexclash/engines.py': ["    ('zed', is_zed),"], 'nexclash/detectors.py': ['def is_zed(snap):', '    return 1']}),
         'own files flagged')
    want(foreign_files('zed', [('nexclash/zed.py', 1, 0), ('nexclash/buildcore.py', 1, 0)], {}), 'planted foreign file not caught')
    want(foreign_files('zed', [('nexclash/engines.py', 1, 1)], {}), 'edit of an existing registry line not caught')
    want(foreign_files('zed', [('nexclash/engines.py', 1, 0)], {'nexclash/engines.py': ["    ('other', is_other),"]}),
         'registry line for another game not caught')
    want(foreign_files('zed', [('nexclash/zedx.py', 1, 0)], {}), 'near-name file not caught')
    cred_ = ['- https://example.org/zed (somebody) - Zed: routine map,', '  and its room table.']
    for what_, a_, d_, ls_, ok_ in (
            ('its own entry', 2, 0, cred_, True), ('another\'s line changed', 2, 1, cred_, False), ('a heading', 1, 0, ['## Zed'], False),
            ('text that is no entry', 1, 0, ['Zed was read too.'], False), ('lines not read', 2, 0, [], False),
            ('a long list', 7, 0, cred_[:1] * 7, False)):
        want(bool(foreign_files('zed', [(CREDITS_MD, a_, d_)], {CREDITS_MD: ls_})) != ok_, 'CREDITS.md on a game branch: ' + what_)
    # the views the toolkit generates (its own list) are no foreign files on the game's branch; a hand edit beside the generated
    # part, another shared file under docs/, and a view in a bundle from outside are
    from nexclash import records as recs_
    v_ = [(p, 9, 4) for p in recs_.VIEW_FILES]
    gen = lambda t: 'a\n%s\n%s\n%s\nb\n' % (recs_.GEN_BEGIN, t, recs_.GEN_END)      # noqa: E731
    want(len(v_) >= 4 and not foreign_files('zed', v_, {}, views=True) and len(foreign_files('zed', v_, {})) == len(v_)
         and not foreign_files('zed', v_[:1], {}, {v_[0][0]: (gen('x'), gen('y'))}, views=True)
         and 'outside the part' in str(foreign_files('zed', v_[:1], {}, {v_[0][0]: (gen('x'), gen('y') + 'z')}, views=True))
         and foreign_files('zed', [('docs/profiles/other.json', 1, 0)], {}, views=True) and foreign_files('zed', [('docs/STATUS.md', 1, 0)], {}, views=True),
         'the generated views on a game branch')
    # the paint names, before the long runs: the fail names the short route; an engine that has them, a listed old one: no fail
    import doccheck
    st_ = {'no names': ('zed', {'auto'}, set()), 'no sprites': ('zed', {'NO_SPRITES', 'scenery_map'}, set()), 'full': ('zed', set(doccheck.PAINT), set()),
           'no sprites, no map': ('zed', {'NO_SPRITES'}, set()), 'old': ('zed', {'auto'}, {'zed'})}
    got = {}
    for k_, (slug_, names_, old_) in st_.items():
        got[k_] = _b1_paint({'slug': slug_}, lambda e, n_=names_, o_=old_: doccheck.paint_contract(
            e, {'zed': n_}, o_, [], lambda *a: (False, 'no record'), lambda m: ([], [])))
    want([bool(got[k_]) for k_ in st_] == [True, False, False, True, False] and 'NO_SPRITES = True' in got['no names'] and 'scenery_map' in got['no names'],
         'B1 paint names: %r' % got)
    fns_ = [s_.fn for s_ in b1({'slug': 'zed', 'run': {'snapshot': 'x', 'rzx': 'y'}, 'rundir': '.', 'preview': True})]
    want(fns_.index(_b1_paint) < fns_.index(_recording), 'B1 asks for the paint names after the long runs begin')
    want(not foreign_files('zed', [('docs/targets.csv', 1, 1)], {}) and foreign_files('zed', [('docs/targets.csv', 2, 0)], {}),
         'A182: the game\'s own target-list row refused, or more rows than its own passed')
    with contextlib.redirect_stdout(io.StringIO()):
        want(_emit(argparse.Namespace(to='0x8040'), ['x']) == 2, 'A184: `dis --to 0x8040` (an address) was taken as a file name')
    want(not foreign_files('zed', [('nexclash/zed_art.py', 5, 0), ('tools/zed_checks.py', 5, 0)], {}), 'sibling module or own check refused')
    with tempfile.TemporaryDirectory() as t:                 # a full bundle against a checkout: the shared-file edit is listed
        os.makedirs(os.path.join(t, 'nexclash'))
        with open(os.path.join(t, 'nexclash', 'shared.py'), 'w') as f:
            f.write('a\nb\n')
        want(bundle_foreign('zed', {'nexclash/shared.py': b'a\nB\n', 'nexclash/zed_art.py': b'x\n'}, t) ==
             ['nexclash/shared.py: not a file of this game'], 'bundle: shared edit not listed alone')
        want(not bundle_foreign('zed', {'nexclash/shared.py': b'a\nb\n', 'nexclash/zed.py': b'x\n'}, t), 'bundle: unchanged file listed')
        os.makedirs(os.path.join(t, 'docs', 'techniques'))   # a card is a shared page: its lesson is a new file that names it
        card = '# c\n## Evidence\n- games/a.md: x\n'
        with open(os.path.join(t, 'docs', 'techniques', 'patch.c.md'), 'w') as f:
            f.write(card)
        want('"card": "patch.c"' in str(bundle_foreign('zed', {'docs/techniques/patch.c.md': (card + '- games/zed.md: z\n').encode()}, t)),
             'bundle: a row added to a card passes, or the refusal does not say where the lesson goes')
        want(not bundle_foreign('zed', {'docs/kb/lessons/n.json': b'{"id": "lesson.n", "card": "patch.c", "evidence": []}'}, t),
             'bundle: a new lesson file is refused')
    with tempfile.TemporaryDirectory() as t:                 # lesson_texts: old from nowhere (a release zip), new from the tree
        os.makedirs(os.path.join(t, 'docs', 'kb', 'lessons'))
        with open(os.path.join(t, 'docs', 'kb', 'lessons', 'q.json'), 'w') as f:
            f.write('{"id": "lesson.q", "evidence": []}')
        lt = lesson_texts([('docs/kb/lessons/q.json', 1, 1), ('docs/kb/lessons/gone.json', 0, 1), ('nexclash/zed.py', 1, 0)], None, t)
        want(sorted(lt) == ['docs/kb/lessons/gone.json', 'docs/kb/lessons/q.json'] and lt['docs/kb/lessons/q.json'][0] is None
             and lt['docs/kb/lessons/gone.json'][1] is None, 'lesson_texts: %r' % lt)
        want(not foreign_files('zed', [('docs/kb/lessons/q.json', 1, 1)], {}, lt) and
             foreign_files('zed', [('docs/kb/lessons/gone.json', 0, 1)], {}, lt), 'release zip: a changed lesson refused or a deleted one passed')
    # B1 registry step: a registered sites table needs no row and no detector; an unregistered one does
    saved_root = globals()['ROOT']
    with tempfile.TemporaryDirectory() as t:
        for sub in ('docs/sites', 'docs/profiles', 'asm', 'nexclash'):
            os.makedirs(os.path.join(t, sub))
        for rel in ('asm/zed_hooks.asm', 'docs/profiles/zed.json', 'nexclash/zed.py', 'nexclash/engines.py', 'nexclash/detectors.py'):
            with open(os.path.join(t, rel), 'w') as f:
                f.write('x\n')
        globals()['ROOT'] = t
        try:
            for flag, bad_ in ((True, False), (False, True), (None, True)):
                with open(os.path.join(t, 'docs/sites/zed.json'), 'w') as f:
                    json.dump({'game': 'zed'} if flag is None else {'game': 'zed', 'register': flag}, f)
                want(bool(_b1_files({'slug': 'zed'})) == bad_, 'B1 registry step: register=%r judged wrong' % flag)
            # a game on another game's engine: its hooks are the other game's file, which its notes name
            os.makedirs(os.path.join(t, 'docs', 'records'))
            os.makedirs(os.path.join(t, 'games'))
            for rel, text_ in (('asm/old_hooks.asm', 'x'), ('docs/profiles/old.json', '{}'), ('docs/sites/old.json', '{}'), ('nexclash/old.py', 'x = 1\n'),
                               ('docs/sites/zed.json', '{"game": "zed", "register": true}'), ('nexclash/zed.py', 'from . import old as ln\n')):
                with open(os.path.join(t, rel), 'w') as f:
                    f.write(text_)
            os.remove(os.path.join(t, 'asm', 'zed_hooks.asm'))
            sys.path.insert(0, saved_root)
            from nexclash import records as records_
            stamp_ = records_.hashes(['nexclash/old.py', 'asm/old_hooks.asm'], t)
            with open(os.path.join(t, 'docs', 'records', 'old.json'), 'w') as f:
                json.dump({'verified': {'deps': stamp_}}, f)
            line_ = '- Engine of: %s: the plotter at 0x9803 is the same code, three bytes lower\n'
            for text_, word_ in (('', 'missing file: asm/zed_hooks.asm'), (line_ % 'old', None), (line_ % 'none', 'comes first'), (line_ % 'zed', 'write `'),
                                 ('- Engine of: old: same\n', 'write `')):
                with open(os.path.join(t, 'games', 'zed.md'), 'w') as f:
                    f.write(text_)
                got = _b1_files({'slug': 'zed'})
                want((got is None) if word_ is None else word_ in (got or ''), 'B1, an engine of another game (%r): %r' % (text_[:30], got))
            want(foreign_files('zed', [('nexclash/old.py', 1, 0)], {}) and not foreign_files('zed', [('nexclash/old.py', 1, 0)], {}, owner='old')
                 and foreign_files('zed', [('nexclash/older.py', 1, 0)], {}, owner='old'), 'files of the shared engine judged wrong')
            hashes_ = records_.hashes
            records_.hashes = lambda paths, root=t: hashes_(paths, t)
            try:
                want(engine_unproven('old', ['nexclash/old.py', 'games/zed.md']) == [], 'a shared engine as verified asks for a verify')
                with open(os.path.join(t, 'nexclash', 'old.py'), 'w') as f:
                    f.write('x = 2\n')
                want(engine_unproven('old', ['nexclash/old.py', 'games/zed.md']) == ['nexclash/old.py'], 'a changed shared engine passes without its own game\'s verify')
            finally:
                records_.hashes = hashes_
            with open(os.path.join(t, 'nexclash', 'zed.py'), 'w') as f:
                f.write('x\n')
            with open(os.path.join(t, 'games', 'zed.md'), 'w') as f:
                f.write(line_ % 'old')
            want('does not import' in (_b1_files({'slug': 'zed'}) or ''), 'an engine named and not used')
            os.remove(os.path.join(t, 'games', 'zed.md'))
            shutil.copyfile(os.path.join(t, 'asm', 'old_hooks.asm'), os.path.join(t, 'asm', 'zed_hooks.asm'))
            # 128K (A17): a 0xC000+ site without its bank fails B1; a profile address there without one is a report line
            sys.path.insert(0, saved_root)
            import nexclash.bank128  # noqa: F401 - the real module, not the temporary tree's
            site = {'name': 'plotter.entry', 'addr': '0xF000', 'bytes': 'CDCDCDCD'}
            for bank, bad_ in ((None, True), (3, False)):
                with open(os.path.join(t, 'docs/sites/zed.json'), 'w') as f:
                    json.dump({'game': 'zed', 'register': True, 'machine': '128K', 'sites': [dict(site, bank=bank)]}, f)
                with open(os.path.join(t, 'docs/profiles/zed.json'), 'w') as f:
                    json.dump({'signature': {'0xE000': 'CD', '0xF000': 'CD'}}, f)
                c = {'slug': 'zed'}
                got = _b1_files(c)
                want(bool(got) == bad_ and (bad_ or c.get('report') == ['  banks: docs/profiles/zed.json signature 0xE000: 0xE000 is '
                     'in 0xC000-0xFFFF of a 128K game and names no bank (write bankN:0xE000)']),
                     'B1 bank step: bank=%r judged wrong: %r %r' % (bank, got, c.get('report')))
        finally:
            globals()['ROOT'] = saved_root
    # a fake stage driven through the real runner commands (its exit command passes or fails on demand)
    tmp = tempfile.mkdtemp(prefix='runner_selfcheck_')
    ctl = os.path.join(tmp, 'ctl')
    probe = os.path.join(tmp, 'probe.py')
    with open(probe, 'w') as f:
        f.write('import sys\nt = open(sys.argv[1]).read().strip()\n'
                'if t == "pass":\n    print("ok")\n    sys.exit(0)\n'
                'print(t)\nsys.exit(1)\n')

    def fake_steps2(ctx):
        return [Step('python probe.py CTL', argv=[probe, ctl])]
    fake = {'F1': Stage('F1', fake_steps2, text='Fake page for <slug>\n\n## EXIT line\nprobe passes.\n'),
            'F2': Stage('F2', fake_steps2, text='Fake page two\n\n## EXIT line\nprobe passes.\n')}

    def go(*argv):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = main(['-d', tmp] + list(argv), stages=fake)
        return code, buf.getvalue().strip()

    def setctl(text):
        with open(ctl, 'w') as f:
            f.write(text)
    try:
        setctl('pass')
        want(go('init', 'zed')[0] == 0, 'init failed')
        want(go('init', 'zed')[0] == 2, 'second init allowed (re-entry)')
        code, text = go('next')
        want(code == 0 and 'Fake page for zed' in text and 'EXIT test' in text, 'next output: ' + text[:80])
        # the session statement: once, both names, carried on each journal line; tokens only when given; a PASS ends it
        want('Session: not stated' in text, 'next does not ask for the session statement')
        want(go('session', '--assistant', 'Asst A')[0] == 2, 'session with an assistant only accepted')
        want(go('session', '--tokens', '5')[0] == 2, 'tokens before any session statement accepted')
        want(go('session', '--assistant', 'Asst A', '--model', 'Model;big')[0] == 2, 'a model name with ; accepted')
        want(go('session', '--assistant', 'Asst A', '--model', 'Model big')[0] == 0, 'session statement refused')
        want(go('session', '--tokens', '-1')[0] == 2, 'negative tokens accepted')
        want('Session: Asst A, model Model big' in go('next')[1], 'next does not show the stated session')
        code, text = go('check', '--timeout', '30')
        want((code, text.splitlines()[0]) == (0, 'PASS F1 -> next F2') and text.splitlines()[-1].startswith('WHERE: stage F2 ')
             and 'NEXT: a fresh session' in text, 'pass did not advance: %s %s' % (code, text))
        jl = [json.loads(l) for l in open(os.path.join(tmp, 'journal.jsonl'), encoding='utf-8')]
        want(jl[-1]['result'] == 'PASS' and (jl[-1]['assistant'], jl[-1]['model'], jl[-1]['tokens']) == ('Asst A', 'Model big', None)
             and jl[0]['model'] is None and 'tokens' in jl[0], 'journal lines do not carry the session: %s' % jl[-1])
        want('session' not in load(tmp), 'a PASS kept the session (the next stage is a fresh session)')
        setctl('boom one')                                  # a check after the pass never starts F2 by itself
        code, text = go('check', '--timeout', '30')
        want(code == NOT_STARTED and text.startswith('NOT CHECKED: stage F2') and 'NEXT: `python tools/runner.py -d' in text
             and load(tmp)['attempts']['F2'] == 0 and not load(tmp)['fails'], 'a check after a pass ran the next stage: %s %s' % (code, text))
        want(go('next')[0] == 0 and 'await_next' not in load(tmp), 'next did not start the stage after the pass')
        want(go('next', '--start-key', 'FOO')[0] == 2 and 'start_key' not in load(tmp), 'next took an unknown start key')
        want(go('next', '--start-key', 'cs+0')[0] == 0 and load(tmp)['start_key'] == 'SHIFT+0' and load(tmp)['start_keys'][-1]['by'] == 'next',
             'next --start-key not recorded in the run')
        want(go('next', '--start-key', '')[0] == 0 and 'start_key' not in load(tmp), 'next --start-key "" did not clear it')
        code, text = go('check', '--timeout', '30')
        want(code == 1 and text.startswith('FAIL F2: boom one'), 'first fail: %s %s' % (code, text))
        run = load(tmp)
        want(run['attempts']['F2'] == 1 and run['stage'] == 'F2' and not run['parked'], 'attempt not counted')
        setctl('boom two')                                  # different line: second failed attempt parks
        code, text = go('check', '--timeout', '30')
        want(code == 3 and 'parked' in text and load(tmp)['parked'], 'two fails did not park: %s %s' % (code, text))
        want(go('check', '--timeout', '30')[0] == 3 and go('next')[0] == 3, 'parked game ran')
        # giveback: one counted check back when a merged toolkit fix proves the checker failed it; refused with a PR that is not
        # merged, not in this checkout or only a game's, on another build, with no proof, and a second time
        park_ = load(tmp)
        os.makedirs(os.path.join(tmp, 'out'), exist_ok=True)
        open(os.path.join(tmp, 'out', 'zed_sprites.nex'), 'wb').write(b'failed build')
        save(tmp, dict(park_, fail_builds={'F2': [{}, _out_md5s(tmp)]}))
        logs_ = {'origin/main': 'c1 toolkit: the check (#41)\nc2 Game: beta (#42)\nc3 toolkit: later (#43)', 'HEAD': 'c1\nc2'}
        shows_ = {'c1': 'nexclash/divergence.py\n', 'c2': 'nexclash/zed.py\n', 'c3': 'nexclash/rzx.py\n'}
        fakegit = lambda *v: logs_[v[1]] if v[0] == 'log' else shows_[v[-1]]

        def back_(pr, proof='the divergence check on the failed build: PASS', **k):
            with contextlib.redirect_stdout(io.StringIO()) as so_:
                return cmd_giveback(argparse.Namespace(dir=tmp, pr=pr, proof=proof, attempt=k.get('attempt')), None, fakegit), so_.getvalue()
        no_ = [back_(40), back_(42), back_(43), back_(41, 'ok'), back_(41, attempt=3)]
        open(os.path.join(tmp, 'out', 'zed_sprites.nex'), 'wb').write(b'another build')
        no_.append(back_(41))
        want([c_ for c_, _ in no_] == [2] * 6 and load(tmp)['parked'] and load(tmp)['attempts']['F2'] == 2 and 'SAME build' in no_[-1][1],
             'giveback was not refused: %r' % no_)
        open(os.path.join(tmp, 'out', 'zed_sprites.nex'), 'wb').write(b'failed build')
        yes_, r_ = back_(41), load(tmp)
        want(yes_[0] == 0 and 'TELL THE OWNER' in yes_[1] and not r_['parked'] and r_['attempts']['F2'] == 1 and len(r_['fails']['F2']) == 1
             and r_['given_back']['pr'] == 41 and back_(41)[0] == 2, 'giveback: %r %r' % (yes_, r_.get('given_back')))
        shutil.rmtree(os.path.join(tmp, 'out'))
        save(tmp, park_)
        want(go('unpark', '--reason', ' ', '--user-words', 'go on then')[0] == 2, 'unpark without a reason accepted')
        want(go('unpark', '--reason', 'x', '--user-words', 'the user said try again with the corrected probe')[0] == 2, 'throwaway reason unparked')
        want(go('unpark', '--reason', 'probe corrected so it can pass', '--user-words', 'yes')[0] == 2, 'throwaway user words unparked')
        want(go('unpark', '--reason', 'probe corrected so it can pass', '--user-words', 'keep going')[0] == 2, 'filler user words unparked')
        want(go('unpark', '--reason', 'probe corrected so it can pass', '--user-words', 'Yes, both')[0] == 0 and not load(tmp)['parked'],
             'unpark failed')
        want(load(tmp)['unparked'][-1]['user_words'] == 'Yes, both', "the user's words were not recorded")
        # an early stop: needs a reason, spends no attempt, is journaled, writes the hand-over; `next` then calls the notes leads
        att0 = dict(load(tmp)['attempts'])
        want(go('session', '--assistant', 'Asst A', '--model', 'Model small', '--tokens', '1200')[0] == 0, 'session with tokens refused')
        want(go('session', '--tokens', '3400')[0] == 0, 'a later token count refused')
        want(go('stop', '--reason', 'x', '--done', 'd', '--unproven', 'u', '--next-step', 'n')[0] == 2, 'stop without a real reason accepted')
        want(go('stop', '--reason', 'needs a stronger model here', '--done', ' ', '--unproven', 'u', '--next-step', 'n')[0] == 2, 'stop with empty --done accepted')
        code, text = go('stop', '--reason', 'needs a stronger model here', '--done', 'probe written', '--unproven', 'line two',
                        '--corrections', 'note 3 was wrong', '--next-step', 'run check')
        rs = open(os.path.join(tmp, 'RESUME.md'), encoding='utf-8').read()
        want(code == 0 and load(tmp)['attempts'] == att0 and 'note 3 was wrong' in rs and 'run check' in rs and 'early stop at F2' in rs,
             'stop: %s %s' % (code, text))
        last = json.loads(open(os.path.join(tmp, 'journal.jsonl'), encoding='utf-8').read().splitlines()[-1])
        want(last['result'] == 'STOPPED' and last['model'] == 'Model small' and last['tokens'] is None, 'stop not journaled with its session')
        want('session' not in load(tmp), 'a stop kept the session')
        # the stage report over this journal: the PASS under one model, the early stop (and its tokens) under the other
        g = stage_report([journal_rows(os.path.join(tmp, 'journal.jsonl'))])
        want(g.get(('F1', 'Asst A', 'Model big'), {}).get('passes') == 1 and g[('F2', 'Asst A', 'Model small')]['stops'] == 1
             and g[('F2', 'Asst A', 'Model small')]['tokens'] == 3400 and g[('F2', 'Asst A', 'Model small')]['attempts'] == 0
             and g[('F2', UNSTATED, UNSTATED)]['attempts'] == 2, 'stage report over the run: %s' % g)
        code, text = go('report')
        want(code == 0 and 'early stops' in text and 'Model small' in text and '3400' in text, 'report output: ' + text)
        want('LEADS to check against the code' in go('next')[1], 'next after a hand-over does not call the notes leads')
        setctl('same line')
        go('check', '--timeout', '30')
        code, text = go('check', '--timeout', '30')         # same failing line twice (attempt 2 = cap, same-line named)
        want(code == 3 and 'same failing line' in text, 'same line did not park: ' + text)
        go('unpark', '--reason', 'probe is fixed now', '--user-words', 'ok, run it once more')
        setctl('pass')
        code, text = go('check', '--timeout', '30')
        want((code, text.splitlines()[0]) == (0, 'PASS F2 -> next DONE') and text.splitlines()[-1].startswith('WHERE: every stage has passed'), 'second stage: %s %s' % (code, text))
        code, text = go('check')
        want(code == 0 and text.startswith('DONE') and load(tmp)['stage'] == 'DONE', 'DONE re-entered a stage: ' + text)
        want(len(load(tmp)['passed']) == 2 and 'F1' in load(tmp)['passed'], 'passed stages lost')
        # back: a wrong pass is undone by a command with a reason, journaled (a helper hand-edited RUN.json before)
        want(go('back', '--to', 'F1', '--reason', 'redo')[0] == 2, 'back with a throwaway reason accepted')
        want(go('back', '--to', 'F9', '--reason', 'the pass used a stale build')[0] == 2, 'back to an unknown stage accepted')
        code, text = go('back', '--to', 'F2', '--reason', 'F2 passed on the stale build in out/')
        r = load(tmp)
        want(code == 0 and r['stage'] == 'F2' and 'F2' not in r['passed'] and 'F1' in r['passed'] and r['back'][-1]['from'] == 'DONE'
             and json.loads(open(os.path.join(tmp, 'journal.jsonl'), encoding='utf-8').read().splitlines()[-1])['result'] == 'BACK',
             'back to F2: %s %s' % (code, r))
        want(r['earlier_attempts'].get('F2', 0) >= 1 and 'Counted before a `back`' in text and 'F2 ' in text,
             'back forgot the attempts already counted: %s' % text)
        want(go('back', '--to', 'F2', '--reason', 'F2 passed on the stale build in out/')[0] == 2, 'back to the current stage accepted')
        with open(os.path.join(tmp, RUN_LOCK), 'w') as fh:
            fh.write(str(os.getpid()))               # a check that is still running
        before = load(tmp)
        code, text = go('check', '--timeout', '30')
        want(code == 2 and 'another check' in text and load(tmp) == before, 'a second check ran beside the first: %s %s' % (code, text))
        open(os.path.join(tmp, RUN_LOCK), 'w').close()       # made a moment ago, its number not written yet
        code, text = go('check', '--timeout', '30')
        want(code == 2 and 'just starting' in text and load(tmp) == before, 'a check beside one that is starting: %s %s' % (code, text))
        with open(os.path.join(tmp, RUN_LOCK), 'w') as fh:
            fh.write('999999999')                    # left over: taken over
        code, text = go('check', '--timeout', '30')
        want(code == 0 and load(tmp)['stage'] == 'DONE', 'after back, the stage did not pass again: ' + text)
        want(not os.path.exists(os.path.join(tmp, RUN_LOCK)), 'the lock stayed')
        # needs-human: a step builder that raises Need
        # journal: one line per command, scrubbed
        lines = [json.loads(l) for l in open(os.path.join(tmp, 'journal.jsonl'), encoding='utf-8')]
        cmds = [l['command'] for l in lines]
        want(cmds[0] == 'init' and 'next' in cmds and 'unpark' in cmds and cmds.count('check') >= 8, 'journal lines missing: %s' % cmds)
        want('Runner folder' in go('next')[1] or load(tmp)['stage'] == 'DONE', 'next does not say where RESUME.md lives')
        want(all(l['time'] and l['wall_s'] is not None or l['command'] in ('init',) for l in lines), 'journal fields missing')
        want(any(l['result'] == 'FAIL' and l['line'] == 'boom one' and l['tail'] == ['boom one'] for l in lines), 'fail line/tail not journaled')
    except Exception as e:
        bad.append('runner crashed: %r' % e)
    # planted path + hex in a failing log reach the journal scrubbed
    tmp2 = tempfile.mkdtemp(prefix='runner_selfcheck_')
    try:
        ctl = os.path.join(tmp2, 'ctl')
        planted = 'C:' + chr(92) + 'Users' + chr(92) + 'x' + chr(92) + 'g.z80 ' + 'ab' * 20
        with open(ctl, 'w') as f:
            f.write(planted)
        probe = os.path.join(tmp2, 'probe.py')
        with open(probe, 'w') as f:
            f.write('import sys\nprint(open(sys.argv[1]).read().strip())\nsys.exit(1)\n')
        fk = {'F1': Stage('F1', lambda c: [Step('p', argv=[probe, ctl])], text='t')}
        with contextlib.redirect_stdout(io.StringIO()):
            main(['-d', tmp2, 'init', 'zed'], stages=fk)
            main(['-d', tmp2, 'check', '--timeout', '30'], stages=fk)
        j = open(os.path.join(tmp2, 'journal.jsonl'), encoding='utf-8').read()
        want('Users' not in j and 'abababab' not in j and '<path>' in j and '<hex>' in j, 'journal kept a planted path or hex run')
    except Exception as e:
        bad.append('runner crashed: %r' % e)
    # a folder inside the repo that git does not ignore is refused; status lists runs
    want(folder_problem(ROOT) is not None, 'repo folder accepted')
    try:
        with contextlib.redirect_stdout(io.StringIO()) as sbuf:
            main(['-d', tmp, 'status'], stages=fake)
        want('zed' in sbuf.getvalue() and 'stage DONE' in sbuf.getvalue(), 'status line missing')
    except Exception as e:
        bad.append('runner crashed: %r' % e)
    # B3 contributor hand-back: a finished game's contribute step needs the .nxc the report names
    with tempfile.TemporaryDirectory() as t4:
        os.makedirs(os.path.join(t4, 'nxc'))
        cx = {'slug': 'zed', 'rundir': t4, 'run': {'snapshot': os.path.join(t4, 'g.z80'), 'rzx': os.path.join(t4, 'g.rzx')}}
        rpt = os.path.join(t4, 'nxc', 'g_report.txt')
        want('no report' in (_nxc_made(cx) or ''), 'missing patch report accepted')
        with open(rpt, 'w') as f:
            f.write('NXC       : not made (no zx0)\n')
        why = _nxc_made(cx) or ''
        want('C compiler' in why and 'zx0' in why and 'not made' in why, 'a report without .nxc did not fail with the cause: ' + why)
        with open(rpt, 'w') as f:
            f.write('NXC       : g.nxc  4 bytes\n')
        want('cannot be used' in (_nxc_made(cx) or ''), 'a named but missing .nxc accepted')
        with open(os.path.join(t4, 'nxc', 'g.nxc'), 'wb') as f:
            f.write(b'NXC!')
        want(_nxc_made(cx) is None, 'a report with its .nxc refused')
        steps = b3(dict(cx, preview=True, run=dict(cx['run'], path='contributor')))
        argvs = [s_.argv for s_ in steps if s_.argv]
        want(any(a_[1:2] == ['patch'] for a_ in argvs) and any(a_[1:2] == ['contribute'] and '--report' in a_ and a_[a_.index('--report') + 1] == rpt
                                                          for a_ in argvs), 'B3 contributor path lacks patch or contribute --report')
    # next on the real pages, both paths: EXIT line present, no local path
    for path in ('contributor', 'maintainer'):
        t3 = tempfile.mkdtemp(prefix='runner_selfcheck_')
        try:
            snap = os.path.join(t3, 'g.z80')
            open(snap, 'w').close()
            with contextlib.redirect_stdout(io.StringIO()):
                main(['-d', t3, 'init', 'zed', '--path', path, '--snapshot', snap, '--rzx', snap])
            for stage in ('A0', 'A1', 'B1', 'B2', 'B3'):
                run = load(t3)
                run['stage'] = stage
                save(t3, run)
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    code = main(['-d', t3, 'next'])
                text = '\n'.join(l for l in buf.getvalue().splitlines() if not l.startswith('Runner folder:'))
                want(code == 0 and '## EXIT line' in text and 'zed' in text and '<slug>' not in text.split('## EXIT test')[0],
                     'next %s/%s output lacks EXIT line or slug' % (path, stage))
                text = text.replace(shown(t3), 'FOLDER')     # the run's own folder, in the commands to copy, and no other path
                want(not stagecheck.LOCAL_PATH.search(text) and t3 not in text, 'next %s/%s printed a local path' % (path, stage))
                want(('Maintainer differences' in text) == (path == 'maintainer'), 'MAINTAINER page on the wrong path (%s)' % path)
        except Exception as e:
            bad.append('runner crashed: %r' % e)
        shutil.rmtree(t3, ignore_errors=True)
    for t in (tmp, tmp2):
        shutil.rmtree(t, ignore_errors=True)
    bad += selfcheck_first_steps()
    bad += selfcheck_path()
    bad += selfcheck_user()
    bad += trialchecks.selfcheck() + selfcheck_trials()
    bad += bulkmode.selfcheck() + selfcheck_bulk() + selfcheck_precheck() + selfcheck_early() + selfcheck_reuse()
    from nexclash import pacerun
    bad += pacerun.first_use_selfcheck()
    return [b for b in bad if b]


def selfcheck_bulk():
    """The two modes: single unchanged, bulk accepts standing answers, parks on a question (exit 4), look owed refuses the
    hand-in and the merge, the batch report runs on planted runner folders. No game data. -> failures"""
    import shutil
    import tempfile
    bad = []

    def want(cond, what):
        if not cond:
            bad.append('bulk: ' + what)

    def need(fn, c):
        try:
            return fn(c) or None
        except Need as e:
            return 'NEED ' + str(e)
        except Park as e:
            return 'PARK ' + str(e)
    saved_root = globals()['ROOT']
    t = tempfile.mkdtemp(prefix='runner_bulk_')
    rep_dir = tempfile.mkdtemp(prefix='runner_bulk_report_')     # outside the planted checkout
    try:
        os.makedirs(os.path.join(t, 'games'))
        globals()['ROOT'] = t
        rd = os.path.join(t, 'run')
        os.makedirs(rd)
        run = {'game': 'zed', 'path': 'contributor', 'stage': 'A1', 'attempts': {'A1': 0}, 'fails': {}, 'passed': {}, 'started': now(),
               'parked': None, 'pending': None, 'unparked': [], 'snapshot': None, 'rzx': None}
        save(rd, run)
        ctx = {'slug': 'zed', 'run': run, 'rundir': rd, 'stage': 'A1'}
        # single, the default: the user's Approved and Look lines, as before
        want(_a1_approved in [s_.fn for s_ in a1(dict(ctx, preview=True))] and _a1_standing not in [s_.fn for s_ in a1(dict(ctx, preview=True))],
             'single mode A1 lost the user\'s Approved step')
        # mode: a template or undated answers file is refused; the owner's dated words are recorded with the file's sha256
        ans = os.path.join(t, 'answers.md')
        open(ans, 'w', encoding='utf-8').write('- Standing answers: YYYY-MM-DD, <their words>\n')

        def go(*argv):
            with contextlib.redirect_stdout(io.StringIO()) as so:
                code = main(['-d', rd] + list(argv))
            return code, so.getvalue()
        want(go('mode', 'bulk', '--answers', ans)[0] == 2 and load(rd).get('mode') is None, 'mode: template answers accepted')
        want(go('mode', 'bulk')[0] == 2, 'mode bulk with no answers file accepted')
        open(ans, 'w', encoding='utf-8').write('# Standing answers\n- Standing answers: 2026-12-19, original, see-through, agreed\n'
                                               '- See-through: yes, every figure\n- Pace threshold: 0.90\n')
        code, out = go('mode', 'bulk', '--answers', ans)
        run = load(rd)
        want(code == 0 and run.get('mode') == 'bulk' and run['answers']['sha256'] == bulkmode.sha256_file(ans), 'mode bulk not recorded: ' + out)
        ctx['run'] = run
        steps = [s_.fn for s_ in a1(dict(ctx, preview=True))]
        want(_a1_standing in steps and _a1_approved not in steps and _a1_bulk_plan in steps, 'bulk A1 still waits for the user')
        # bulk A1 accepts the standing answers and records them, never as an Approved line of the user
        notes = os.path.join(t, 'games', 'zed.md')
        plan = ('# Zed\n\n## Observations\n- observed: one plotter\n\n## Patch plan (STANDARD 4-5)\n- Chosen: none: no card fits.\n'
                '- Blitter evaluation: not used, 90 bytes a frame\n- Design asks: %s\n- Approved: <YYYY-MM-DD>, <the user\'s own words>\n')
        open(notes, 'w', encoding='utf-8').write(plan % 'see-through')
        want(_a1_bulk_plan(ctx) is None and _a1_plan(ctx) is not None, 'bulk A1 plan test: the template Approved line judged wrong')
        want(need(_a1_standing, ctx) is None, 'bulk A1: covered standing answers did not pass')
        text = open(notes, encoding='utf-8').read()
        want('Approved by standing answers of 2026-12-19 (sha256 %s)' % run['answers']['sha256'] in text
             and not _note_line(text, 'Approved'), 'bulk A1: the record line is wrong: ' + text[-300:])
        # an ask with no standing answer parks with the question in QUESTIONS.md
        open(notes, 'w', encoding='utf-8').write(plan % 'colour differs')
        got = need(_a1_standing, ctx) or ''
        want(got.startswith('PARK colour differs') and 'colour differs' in open(os.path.join(rd, 'QUESTIONS.md'), encoding='utf-8').read(),
             'bulk A1: an out-of-scope question did not park: ' + got)
        open(ans, 'a', encoding='utf-8').write('- Effects: on the ULA\n')
        got = need(_a1_standing, ctx) or ''
        want('changed since' not in got and load(rd)['answers']['sha256'] == bulkmode.sha256_file(ans),
             'bulk A1 (A177): the owner\'s changed answers file was not recorded again by itself: ' + got)
        ctx['run'] = run = load(rd)
        # the sheet's frames: a recording, A0's own, else the start keys and moves; unknown start keys are said
        src = lambda keys=False, **r: _player_source(dict(ctx, run=dict(run, snapshot='x.z80', **r)), keys)      # noqa: E731
        want(src()[0] is None and 'start keys are not known' in src()[1] and src(start_key='N')[0][0][2] == {'N'}, 'no recording: %r' % (src(start_key='N'),))
        os.makedirs(os.path.join(rd, 'discover'), exist_ok=True)
        open(_machine_rzx(ctx), 'w').close()
        want(src(start_key='N')[0] == _machine_rzx(ctx) and src(rzx=ans)[0] == ans and isinstance(src(True, rzx=ans, start_key='N')[0], list),
             'the recording is not the first source, or --keys not taken')
        os.remove(_machine_rzx(ctx))
        # the player's colour in bulk: no key keeps dark white, the key goes into the notes; no sheet never stops it
        from nexclash import playercolour
        coloured = (plan % 'see-through').replace('- Design asks', '- Player colour: dark white\n- Player figure: not told: two figures move alike\n- Design asks')
        for key, ink in (('', (7, 0)), ('- Player colour: bright yellow\n', (6, 1))):
            open(notes, 'w', encoding='utf-8').write(coloured)
            open(ans, 'a', encoding='utf-8').write(key)
            ctx['report'] = []
            want(need(_player_sheet, ctx) is None and 'cannot be told' in str(ctx['report']) and 'in words' not in str(ctx['report']),
                 'bulk A1: an unknown player figure stopped it, was not said, or was to be asked of the user')
            want(need(_player_sheet, dict(ctx, run=dict(run, mode='single'))) is None and 'in words' in ctx['report'][-1], 'single A1: no sheet, and nobody told to ask')
            dc = dict(ctx, report=[], run=dict(run, rzx=None))
            want(need(_design_check, dc) is None and 'began before' in str(dc['report'])
                 and 'design.json' in str(need(_design_check, dict(dc, run=dict(dc['run'], design_file=True)))), 'A1: the design file is asked of a new run only')
            fc = dict(ctx, preview=False, rundir=tempfile.mkdtemp(dir=t), run={})
            os.makedirs(os.path.join(fc['rundir'], 'design'))
            fd = os.path.join(fc['rundir'], 'design', 'findings.json')
            want(_findings(fc, 'build') is None and 'nobody wrote down' in str(_findings(dict(fc, run={'findings': True}), 'build')), 'B1: a look at the design is asked of a new run only')
            with open(fd, 'w', encoding='utf-8') as f:
                json.dump({'findings': [{'id': 'F1', 'date': '2026-12-31', 'by': 'look', 'what': 'a gap is filled', 'state': 'open'}]}, f)
            want('no answer' in str(_findings(fc, 'build')) and 'findings take' in str(_findings(fc, 'finish')), 'B1 / B2: a finding without an answer, or not in the game\'s own file')
            for at_, hard, line in (('B1', ['findings before the build'], 'no answer'), ('B2', ['findings', 'Blitter line'], 'findings take')):  # said in seconds, before the long steps
                rows = {n: (f, v) for n, f, v, _ in _early_static(dict(fc, stage=at_, run=dict(run, stage=at_)))}
                want(line in str(rows[hard[0]][0](fc)) and all(rows[n][1] == 'STOP' for n in hard) and {'Blitter line', 'findings'} <= set(rows),
                     '%s: static does not name the lines a later step stops on: %r' % (at_, {n: v for n, (_, v) in rows.items()}))
            got = need(_a1_standing, ctx)
            ctx['run'] = run = load(rd)
            text = open(notes, encoding='utf-8').read()
            want(got is None and playercolour.wanted(playercolour.setting(text)[0]) == ink and 'Approved by standing' in text,
                 'bulk A1: the player colour with key %r: %s' % (key, got))
        open(notes, 'w', encoding='utf-8').write((plan % 'none') + '- Default 1, 3, 5: not covered: the view is drawn in lines\n')
        for mode in ('single', 'bulk'):
            c12 = dict(ctx, run=dict(run, mode=mode), report=[])
            want(need(_player_sheet, c12) is None and 'none needed' in str(c12['report']) and 'in words' not in str(c12['report']),
                 '%s A1: a route with no sprites was told to ask the player\'s colour: %r' % (mode, c12['report']))
        open(notes, 'w', encoding='utf-8').write(plan % 'colour differs')      # as the next case needs it
        # a park from the notes' words is scanned again by `check`: reworded notes clear it (A176)
        rescan = {'A1': Stage('A1', lambda c: [Step('planted words park', fn=lambda c2: _park_question(c2, ['planted'], rescan=True))],
                              text='Fake page\n')}
        b1_, b2_ = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(b1_):
            main(['-d', rd, 'check'], stages=rescan)
            main(['-d', rd, 'check'], stages=rescan)
        open(notes, 'w', encoding='utf-8').write(plan % 'see-through')
        with contextlib.redirect_stdout(b2_):
            main(['-d', rd, 'check'], stages=rescan)
        want('UNPARKED' not in b1_.getvalue() and 'UNPARKED A1' in b2_.getvalue(),
             'A176: a words park did not hold while the words park, or held after they were reworded: %r' % b2_.getvalue()[:200])
        save(rd, dict(load(rd), parked=None, question=None, rescan=None))
        # the park text says rewording clears it only where that is so
        want(REWORD_TEXT in b1_.getvalue() and REWORD_TEXT not in unpark_text({'parked': 'x', 'question': True}, rd)
             and REWORD_TEXT not in unpark_text({'parked': 'x', 'rescan': True}, rd), 'the park text on rewording: %r' % b1_.getvalue()[-300:])
        save(rd, dict(load(rd), parked='x', question=True, rescan=True))
        go('unpark', '--reason', 'the boss stays on the ULA', '--user-words', 'yes, leave him there')
        want(not load(rd).get('parked') and not load(rd).get('rescan'), 'an unparked question left its rescan: a later fail park would clear itself')
        # a gap B2's defaults step asked for (in the notes when A1's pass is taken back, or when a new runner folder starts on
        # notes A1 approved) does not park A1 again and is reported; one written at A1 itself still does, and so does a changed one
        gap = '- Default 5: not covered: no menu was reached in the recording\n'
        base_ = plan % 'none'
        got = []
        for before, at_a1, how in ((gap, gap, 'back'), ('', gap, 'back'), (gap, gap.replace('no menu', 'no pause'), 'back'),
                                   (gap + '- %s 2026-12-19: x\n' % bulkmode.RECORD, gap, 'init'), (gap, gap, 'init')):
            open(notes, 'w', encoding='utf-8').write(base_ + before)
            r7 = dict(load(rd), parked=None, question=None, rescan=None, stage='B2', passed={'A0': 'x', 'A1': 'x', 'B1': 'x'})
            r7.pop('gaps_after_a1', None)
            if how == 'init':
                keep_gaps(r7)
            save(rd, r7)
            if how == 'back':
                with contextlib.redirect_stdout(io.StringIO()):
                    main(['-d', rd, 'back', '--to', 'A1', '--reason', 'the design changed after the look'])
            open(notes, 'w', encoding='utf-8').write(base_ + at_a1)
            c7 = dict(ctx, run=load(rd), report=[])
            got.append(('PARK default 5' in (need(_a1_standing, c7) or ''), any('written after A1 passed' in x for x in c7['report'])))
        want(got == [(False, True), (True, False), (True, False), (False, True), (True, False)], 'A1 again on a gap from after A1: %r' % got)
        r7 = dict(load(rd), stage='A1', passed={})
        r7.pop('gaps_after_a1', None)
        save(rd, r7)
        # a park the old scan made on the `- Figure outline:` line docs/LOOK.md asks for: the next `check` clears it with no owner
        # words (H5 fault 2026-12-21); a question the notes still raise holds the park
        figpark = 'question for the owner at A1: outlines: the notes say "outline" (in: - Figure outline: mask: ...)'
        fig = (plan % 'none').replace('- Design asks', '- Figure outline: mask: the mask gives the paper-colour surround\n- Design asks')
        for said, clears in (('one plotter', True), ('one plotter\n- Question: is the boss a sprite?', False)):
            open(notes, 'w', encoding='utf-8').write(fig.replace('one plotter', said))
            save(rd, dict(load(rd), parked=figpark, question=True, rescan=True))
            b4_ = io.StringIO()
            with contextlib.redirect_stdout(b4_):
                main(['-d', rd, 'check'], stages=rescan)
            want(('UNPARKED A1' in b4_.getvalue()) == clears and (load(rd)['parked'] == figpark) != clears,   # cleared: the planted step runs
                 'a Figure outline park (%s) was %s: %r' % (said, 'held' if clears else 'cleared', b4_.getvalue()[:200]))
        save(rd, dict(load(rd), parked=None, question=None, rescan=None))
        open(notes, 'w', encoding='utf-8').write(plan % 'colour differs')
        # A191: a bulk pace park from before the pace-fix rule is cleared by `check` itself, with the speed revisit line
        save(rd, dict(load(rd), parked='question for the owner at A1: look: pace ratio 0.90 below the threshold 0.95', question=True))
        b3_ = io.StringIO()
        with contextlib.redirect_stdout(b3_):
            main(['-d', rd, 'check'], stages=rescan)
        want('UNPARKED A1: pace 0.90' in b3_.getvalue() and (load(rd).get('speed_revisit') or {}).get('pace') == 0.9
             and bulkmode.REVISIT in open(notes, encoding='utf-8').read() and old_pace_park('look: pace ratio 0.97 below the minimum 0.95') == 0.97
             and old_pace_park('look: is the boss a sprite?') is None, 'A191: an old bulk pace park was not cleared: %r' % b3_.getvalue()[:300])
        save(rd, dict(load(rd), parked=None, question=None, rescan=None, speed_revisit=None))
        open(notes, 'w', encoding='utf-8').write(plan % 'colour differs')
        # check: a park is exit 4, journaled, held on the next check and `next`; unpark clears it
        fake = {'A1': Stage('A1', lambda c: [Step('planted question', fn=lambda c2: _park_question(c2, ['is the boss a sprite?']))],
                            text='Fake page\n')}
        with contextlib.redirect_stdout(io.StringIO()):
            c1 = main(['-d', rd, 'check'], stages=fake)
            c2 = main(['-d', rd, 'check'], stages=fake)
            c3 = main(['-d', rd, 'next'], stages=fake)
        r = load(rd)
        want((c1, c2, c3) == (4, 4, 4) and r.get('question') and r['attempts'].get('A1') == 0, 'park exits %r, run %r' % ((c1, c2, c3), r.get('parked')))
        go('unpark', '--reason', 'the owner answered the boss question', '--user-words', 'yes the boss is a sprite too')
        want(not load(rd).get('parked') and not load(rd).get('question'), 'unpark left the question park')
        asker = {'A1': Stage('A1', lambda c: [Step('planted need', fn=lambda c2: (_ for _ in ()).throw(Need('which keys start the game?')))],
                             text='Fake page\n')}
        qf = os.path.join(rd, 'QUESTIONS.md')
        with contextlib.redirect_stdout(io.StringIO()):
            n1, n2 = main(['-d', rd, 'check'], stages=asker), main(['-d', rd, 'check'], stages=asker)
        qtext = open(qf, encoding='utf-8').read()
        want((n1, n2) == (2, 2) and qtext.count('which keys start the game?') == 1 and not load(rd).get('parked'),
             'bulk: a NEEDS HUMAN stop was not written once to QUESTIONS.md, or its exit changed: %r' % ((n1, n2),))
        save(rd, dict(load(rd), mode='single'))
        with contextlib.redirect_stdout(io.StringIO()):
            n3 = main(['-d', rd, 'check'], stages={'A1': Stage('A1', lambda c: [Step('planted need', fn=lambda c2: (_ for _ in ()).throw(
                Need('single mode question')))], text='Fake page\n')})
        want(n3 == 2 and 'single mode question' not in open(qf, encoding='utf-8').read(), 'single mode wrote a NEEDS HUMAN stop to QUESTIONS.md')
        save(rd, dict(load(rd), mode='bulk'))
        ctx['run'] = run = load(rd)
        # bulk B2: the agent-judged look passes as look owed (B3 waits for the owner), a failing item is a counted fault
        from nexclash import looksbs
        scr = bulkmode._inked(bytes(6144) + bytes([0x38]) * 700 + bytes([0x17]) * 68, 1, 1, 2, 2)    # the original's ink under red
        ml = '- Look moment 1: same room, the red figure solid\n- Look moment 2: same room, the red figure solid\n'
        red = {(x, y): ((205, 205, 205) if x in (10, 19) or y in (10, 19) else (205, 0, 0)) for x in range(10, 20) for y in range(10, 20)
               if not (x in (10, 19) and y in (10, 19))}       # a 1-pixel 4-neighbour surround: no corner pixels (owner 2026-12-22)
        good = [{'frame': f, 'before_scr': scr, 'before_pic': looksbs.ula_picture(scr), 'after_scr': scr,
                 'after_pic': looksbs.draw_layer(looksbs.ula_picture(scr), red), 'layer': red} for f in (300, 600)]
        os.makedirs(os.path.join(rd, 'out'))
        for n in ('zed.nex', 'zed_sprites.nex'):
            open(os.path.join(rd, 'out', n), 'wb').write(b'x')
        open(notes, 'w', encoding='utf-8').write(plan % 'none')
        b = dict(ctx, stage='B2', pace_worst=0.95)
        got = need(lambda c: _b2_look_bulk(c, lambda *x, **k: good), b) or ''
        want(got.startswith('look: start keys needed') and 'start keys needed' not in open(os.path.join(rd, 'QUESTIONS.md'), encoding='utf-8').read(),
             'bulk B2: no `Pace start:` line was not a FAIL to fix in the notes (a park needs the owner): ' + got)
        # the dry run (B2's first step): no Pace start, or keys that never reach play, is a FAIL with its reason, never a park
        got = need(_b2_dry, b) or ''
        want(got.startswith('dry run: the notes need `- Pace start:'), 'bulk B2 dry run: no Pace start line: ' + got)
        open(notes, 'w', encoding='utf-8').write((plan % 'none') + '- Pace start: ENTER\n- Pace pass: 8123\n')
        seen = []
        fake_dry = lambda z80, nex, start, keys, at, cands, frames: (seen.append((nex, start, at)) or
                                                                     (['original: 0x8123 never ran'] if start == 'ENTER' else [], ['Dry run: ...']))
        save(rd, dict(load(rd), snapshot=os.path.join(t, 'zed.z80')))
        open(os.path.join(t, 'zed.z80'), 'wb').write(b'x')
        bd = dict(b, run=load(rd))
        got = need(lambda c: _b2_dry(c, dry=fake_dry), bd) or ''
        want(got.startswith('dry run: original: 0x8123 never ran') and seen[-1][2] == 0x8123 and not load(rd).get('parked'),
             'bulk B2 dry run: keys that never reach play did not FAIL with the reason: %r %r' % (got, seen))
        want(need(lambda c: _b2_dry(c, dry=fake_dry), dict(bd, run=dict(run, mode='single'))) is None,
             'single mode: the dry run is a report, never a fail')
        keep_rec = globals()['_from_recording']
        globals()['_from_recording'] = lambda ctx, at: {'start': '1196:SPACE', 'opening': '30:SPACE; 125:SPACE', 'keys': ['Q']}
        try:        # only the opening reaches play: it is proposed; nothing reaches it: said so
            opened = _own_keys(bd, 'z', None, 0x8123, 'ENTER', None, lambda z80, nex, start, *a: ([] if start.startswith('30') else ['no'], []))
            none = _own_keys(bd, 'z', None, 0x8123, 'ENTER', None, lambda *a: (['no'], []))
        finally:
            globals()['_from_recording'] = keep_rec
        want('reach play: `- Pace start: 30:SPACE; 125:SPACE` and `- Pace keys: Q`' in opened and 'miss it too' in none,
             'dry run: the recording\'s own keys were not proposed: %r / %r' % (opened, none))
        open(notes, 'w', encoding='utf-8').write((plan % 'none') + '- Pace start: ENTER then SPACE\n- Pace pass: 0x8123\n')
        want(need(lambda c: _b2_dry(c, build=True, dry=fake_dry), bd) is None and seen[-1][0].endswith('zed_sprites.nex'),
             'bulk B2 dry run on the build: %r' % (seen[-1:],))
        # FOLDER/out gets the verify run's build (B1's stale one was what the pace and the look measured)
        vd = os.path.join(t, 'selftest_run')
        os.makedirs(os.path.join(vd, 'zed', 'verify'))
        os.makedirs(os.path.join(rd, 'logs'), exist_ok=True)
        open(os.path.join(rd, 'logs', 'B2-a1-s12.log'), 'w').write('SELFTEST PASSED (run folder, reports and logs: %s)\n' % vd)
        for n, body in (('zed.nex', b'plain2'), ('zed_sprites.nex', b'sprites2')):
            open(os.path.join(vd, 'zed', 'verify', n), 'wb').write(body)
        open(os.path.join(rd, 'out', 'zed_old.nex'), 'wb').write(b'stale')
        json.dump({'toggles': {'No figure outlines': {}}}, open(os.path.join(vd, 'zed', 'verify', 'zed_outputs.json'), 'w'))
        for n in ('zed_outputs.json', 'zed_old_outputs.json'):                                  # an older build's lists of options
            json.dump({'toggles': {'gone': {}}}, open(os.path.join(rd, 'out', n), 'w'))
        os.makedirs(os.path.join(t, 'docs', 'records'), exist_ok=True)
        import hashlib as _h
        rec_out = {'sprites': {'file': 'zed_sprites.nex', 'md5': _h.md5(b'sprites2').hexdigest()}}
        json.dump({'name': 'zed', 'outputs': rec_out}, open(os.path.join(t, 'docs', 'records', 'zed.json'), 'w'))
        got = need(_b2_out, b)
        outs = sorted(os.listdir(os.path.join(rd, 'out')))
        want(got is None and outs == ['zed.nex', 'zed_outputs.json', 'zed_sprites.nex'] and open(os.path.join(rd, 'out', 'zed_sprites.nex'), 'rb').read() == b'sprites2',
             'B2: FOLDER/out did not get the verify run\'s build: %r %r' % (got, outs))
        want(list(json.load(open(os.path.join(rd, 'out', 'zed_outputs.json')))['toggles']) == ['No figure outlines'],
             'B2: FOLDER/out kept an older build\'s options')
        rec_out['sprites']['md5'] = '0' * 32
        json.dump({'name': 'zed', 'outputs': rec_out}, open(os.path.join(t, 'docs', 'records', 'zed.json'), 'w'))
        want('not the record' in (need(_b2_out, b) or ''), 'B2: a verify build that is not the record\'s was put in FOLDER/out')
        for n, body in (('zed.nex', b'x'), ('zed_sprites.nex', b'x')):
            open(os.path.join(rd, 'out', n), 'wb').write(body)
        open(notes, 'w', encoding='utf-8').write((plan % 'none') + '- Pace start: ENTER\n- Look pictures: none\n')
        got = need(lambda c: _b2_look_bulk(c, lambda *x, **k: good), dict(b, pace_worst=1.0)) or ''         # the same picture at both moments
        want(isinstance(got, NotCounted) and 'only 1 different picture' in got and '- Look pictures:' in got, 'bulk B2: a look on one picture passed: %s' % got)
        plan = plan.replace('- Chosen: none', '- Look pictures: one board, and the hand stands still on it\n- Chosen: none')
        open(notes, 'w', encoding='utf-8').write((plan % 'none') + '- Pace start: ENTER\n')
        # 128K / DMA: no simulator ratio. No emulator figure is a counted fault (never a park); the emulator meter's figure counts
        got = need(lambda c: _b2_look_bulk(c, lambda *x, **k: good), dict(b, pace_worst=None)) or ''
        want(isinstance(got, Fault) and 'pace not measured' in got and not look_owed(open(notes, encoding='utf-8').read())
             and not load(rd).get('parked'), 'bulk B2: no pace from the simulator or the emulator was not a counted fault: ' + got)
        emu = os.path.join(rd, 'pace', 'emulator.json')
        os.makedirs(os.path.dirname(emu), exist_ok=True)
        json.dump({'ratio': 0.97, 'why': None}, open(emu, 'w'))
        got = need(lambda c: _b2_look_bulk(c, lambda *x, **k: good), dict(b, pace_worst=None)) or ''
        want(got.startswith('look: the measured checklist passed') and 'missing: 1, 2' in got and not isinstance(got, Fault),
             'bulk B2: no agent lines per moment was not asked for (uncounted): ' + got)
        open(notes, 'a', encoding='utf-8').write(ml.replace('solid\n', 'solid\n', 1).replace('- Look moment 2: same room', '- Look moment 2: fault: the', 1))
        got = need(lambda c: _b2_look_bulk(c, lambda *x, **k: good), dict(b, pace_worst=None)) or ''
        want(isinstance(got, Fault) and 'moment 2' in got, 'bulk B2: the agent\'s "fault:" line did not fail as a fault: ' + got)
        open(notes, 'w', encoding='utf-8').write((plan % 'none') + '- Pace start: ENTER\n' + ml)
        got = need(lambda c: _b2_look_bulk(c, lambda *x, **k: good), dict(b, pace_worst=None))
        text = open(notes, encoding='utf-8').read()
        want(got is None and look_owed(text) and 'pace 0.97 (emulator)' in _note_line(text, bulkmode.OWED)
             and bulkmode.agent_judged(_note_line(text, 'Look')) and bulkmode.DEFER in _note_line(text, 'Look')
             and 'checklist passed: a, b, c, e, g; in part: f, h; NOT JUDGED: d;' in _note_line(text, 'Look'),
             'bulk B2: an emulator-measured pace did not give the agent-judged look: %r %s' % (got, text[-300:]))
        d = json.load(open(os.path.join(rd, 'look', 'bulk_look.json'), encoding='utf-8'))    # the rule stamp's input (tools/marks.py)
        want(list(d['not_judged']) == ['d', 'f', 'h'] and d['unsure'] and all(d['not_judged'].values()) and not d['items']['f'] and 'f not judged: ' in _note_line(text, 'Look'),
             'bulk_look.json does not say what was not judged: %r' % d.get('not_judged'))
        # the same lines for a new build are not a look at it
        open(os.path.join(rd, 'out', 'zed_sprites.nex'), 'wb').write(b'y')
        got = need(lambda c: _b2_look_bulk(c, lambda *x, **k: good), dict(b, pace_worst=None)) or ''
        want('from the build before this one' in got, 'bulk B2: the agent\'s lines of an older build were taken: ' + got)
        open(os.path.join(rd, 'out', 'zed_sprites.nex'), 'wb').write(b'x')
        os.remove(emu)
        want(any('emupace' in (s_.argv or []) for s_ in b2(dict(b, preview=True)))
             and any('emupace' in (s_.argv or []) for s_ in b2(dict(b, preview=True, run=dict(run, mode='single')))),
             'B2 has no emulator pace step in bulk or in single mode')
        # 128K: the emulator meter is the default in single mode too, its ratio sets the speed flags; the simulator's report
        # says so instead of a refusal
        s128 = os.path.join(rd, 'g128.z80')
        open(s128, 'wb').write(bytes(30) + bytes([23, 0, 0, 0, 3]) + bytes(5))
        c128 = dict(b, preview=True, run=dict(run, mode='single', snapshot=s128))
        st128 = b2(c128)
        want(any('emupace' in (s_.argv or []) for s_ in st128) and any(s_.fn is _b2_emu_flags for s_ in st128)
             and not any(s_.fn is _b2_emu_flags for s_ in b2(dict(b, preview=True))), '128K single-mode B2 has no emulator pace step')
        json.dump({'ratio': 0.97, 'why': None}, open(emu, 'w'))
        c128 = dict(b, pace_worst=None, run=dict(load(rd), mode='single', snapshot=s128))
        _b2_emu_flags(c128)
        want(c128.get('pace_worst') == 0.97 and _note_line(open(notes, encoding='utf-8').read(), bulkmode.REVISIT),
             '128K: the emulator pace set no speed revisit flag')
        with contextlib.redirect_stdout(io.StringIO()):
            _b2_pace(c128)
        want(json.load(open(os.path.join(rd, 'pace', 'pace.json'))).get('worst') is None, '128K: the simulator pace report ran')
        # the emulator's flag holds against the simulator's 1.00 for the same build (from RUN.json, or only the notes' line), with both
        # numbers said; an emulator figure or a new build clears it; the simulator's own flag clears as before
        nex_ = os.path.join(rd, 'out', 'zed_sprites.nex')
        was_ = open(nex_, 'rb').read()
        flagged = bulkmode.put_flag(plan % 'none', bulkmode.REVISIT, bulkmode.revisit_line('2026-12-20', 0.97, 'emulator'))
        sim_ = flagged.replace('(emulator)', '(simulator)')
        got = []
        for text_, state_, figure, body in (
                (flagged, {'pace': 0.97, 'source': 'emulator', 'build': hashlib.md5(was_).hexdigest()}, (1.0, 'simulator'), was_),
                (flagged, None, (1.0, 'simulator, strict windows'), was_), (flagged, None, (1.0, 'simulator'), was_ + b'new'),
                (flagged, None, (1.0, 'emulator'), was_), (sim_, None, (1.0, 'simulator'), was_),
                (flagged, {'pace': 0.97, 'source': 'emulator', 'build': 'another'}, (1.0, 'simulator'), was_)):
            open(notes, 'w', encoding='utf-8').write(text_)
            c9 = dict(b, run=dict(load(rd), speed_revisit=state_), report=[])
            if body != was_:                         # first seen with the old build, then rebuilt
                _speed_flag(c9, 1.0, 'simulator')
                open(nex_, 'wb').write(body)
            _speed_flag(c9, *figure)
            open(nex_, 'wb').write(was_)
            got.append((bool(_note_line(open(notes, encoding='utf-8').read(), bulkmode.REVISIT)), bool(c9['run'].get('speed_revisit')),
                        any('1.0000' in x and '0.9700' in x for x in c9['report'])))
        want(got == [(True, True, True), (True, True, True), (False, False, True), (False, False, False), (False, False, False), (False, False, False)],
             'the emulator\'s speed flag against a simulator figure: %r' % got)
        save(rd, dict(load(rd), speed_revisit=None))
        os.remove(emu)
        os.remove(os.path.join(rd, 'pace', 'pace.json'))
        open(notes, 'w', encoding='utf-8').write((plan % 'none') + '- Pace start: ENTER\n' + ml)
        got = need(lambda c: _b2_look_bulk(c, lambda *x, **k: good), b)
        text = open(notes, encoding='utf-8').read()
        want(got is None and bulkmode.OWED in text and look_owed(text) and os.path.exists(os.path.join(rd, 'look', 'bulk_m1_flip.gif')),
             'bulk B2: good pictures did not pass as look owed: %r' % got)
        got = need(lambda c: _b2_look_bulk(c, lambda *x, **k: good), dict(b, pace_worst=0.5)) or ''
        want(got == '' and not load(rd).get('parked'), 'bulk B2: a slow build parked the look (the pace fix step handles it): ' + got)
        # a build whose game flow drifted to another screen at every moment: not comparable, neither a pass nor a counted fault
        drift = [dict(g_, comparable=False) for g_ in good]
        got = need(lambda c: _b2_look_bulk(c, lambda *x, **k: drift), dict(b, pace_worst=0.5))
        want(isinstance(got, str) and not isinstance(got, Fault) and 'not comparable' in got and not load(rd).get('parked'), 'bulk B2: a drifted look was not "not comparable": %r' % (got,))
        # the pace fix step: below the minimum it FAILs (not counted) with the plan, two builds; the third parks the game
        def pf(c):
            try:
                return _b2_pace_fix(c) or ''
            except Park as e:
                return 'PARK %s' % e
        save(rd, dict(load(rd), pace_fix=None))
        f1 = pf(dict(b, pace_worst=0.90, run=load(rd)))
        f1b = pf(dict(b, pace_worst=0.90, run=load(rd)))
        open(os.path.join(rd, 'out', 'zed_sprites.nex'), 'wb').write(b'faster')
        f2 = pf(dict(b, pace_worst=0.92, run=load(rd)))
        open(os.path.join(rd, 'out', 'zed_sprites.nex'), 'wb').write(b'faster still')
        f3 = pf(dict(b, pace_worst=0.93, run=load(rd)))
        t3 = open(notes, encoding='utf-8').read()
        want(f1.startswith('pace fix, round 1 of 2') and '28 MHz' in f1 and 'PACE.txt' in f1 and not isinstance(f1, Fault)
             and f1b.startswith('pace fix, round 1 of 2') and f2.startswith('pace fix, round 2 of 2')
             and f3.startswith('PARK still slower than the pace minimum: pace 0.9300') and 'pace 0.93' in _note_line(t3, bulkmode.REVISIT)
             and 'pace 0.9300' in open(os.path.join(rd, 'QUESTIONS.md'), encoding='utf-8').read()
             and pf(dict(b, pace_worst=1.17, run=load(rd))) == '' and pf(dict(b, pace_worst=0.97, run=dict(load(rd), mode='single'))) == ''
             and isinstance(_b2_pace_fix(dict(b, pace_worst=0.97, run=load(rd))), NotCounted) and PACE_FIX_STEP in [s_.show for s_ in b2(dict(b, preview=True))]
             and PACE_FIX_STEP in [s_.show for s_ in b2(dict(b, preview=True, run=dict(run, mode='single')))],
             'bulk B2 pace fix: %r %r %r %r' % (f1[:80], f1b[:80], f2[:80], f3))
        # the simulator's figure does not hide the emulator meter's: the worse of the two meets the minimum, in the step and the flag
        os.makedirs(os.path.join(rd, 'pace'), exist_ok=True)
        json.dump({'ratio': 0.81, 'why': None, 'build_md5': hashlib.md5(b'both meters').hexdigest()}, open(emu, 'w'))
        open(os.path.join(rd, 'out', 'zed_sprites.nex'), 'wb').write(b'both meters')
        save(rd, dict(load(rd), pace_fix=None))
        both = [pf(dict(b, pace_worst=x, run=load(rd))) for x in (1.17, 0.70)]
        open(os.path.join(rd, 'out', 'zed_sprites.nex'), 'wb').write(b'a later build')
        both.append(pf(dict(b, pace_worst=1.17, run=load(rd))))
        want('pace 0.8100 (emulator)' in both[0] and 'pace 0.7000 (simulator' in both[1] and both[2] == '',
             'pace fix: the worse of the two meters: %r' % [x[:110] for x in both])
        os.remove(emu)
        save(rd, dict(load(rd), pace_fix=None))
        # single mode holds the same minimum: two rounds, then parked; 0.96 passes; an unpark gives the rounds again
        got = []
        save(rd, dict(load(rd), pace_fix=None))
        for p_, body in ((0.9599, b's1'), (0.90, b's2'), (0.90, b's3'), (0.96, b's4')):
            open(os.path.join(rd, 'out', 'zed_sprites.nex'), 'wb').write(body)
            got.append(pf(dict(b, pace_worst=p_, run=dict(load(rd), mode='single')))[:23])
        save(rd, dict(load(rd), parked='question for the owner at B2: ' + PACE_PARK, question=True))
        with contextlib.redirect_stdout(io.StringIO()):
            main(['-d', rd, 'unpark', '--reason', 'the plotter moves to one table a row', '--user-words', 'yes, try that'])
        open(os.path.join(rd, 'out', 'zed_sprites.nex'), 'wb').write(b's5')
        got.append(pf(dict(b, pace_worst=0.90, run=dict(load(rd), mode='single')))[:23])
        want(got == ['pace fix, round 1 of 2 ', 'pace fix, round 2 of 2 ', 'PARK still slower than ', '', 'pace fix, round 1 of 2 '], 'single B2 pace minimum: %r' % got)
        # a third of the emulator run below the minimum, the whole run not: asked for, not counted; `slow` counts as the pace
        nex_ = hashlib.md5(b's5').hexdigest()
        json.dump({'ratio': 0.974, 'thirds': {'quiet': 0.8707, 'busy': 1.04}, 'why': None, 'build_md5': nex_}, open(emu, 'w'))
        save(rd, dict(load(rd), pace_fix=None))
        keep_n, got = open(notes, encoding='utf-8').read(), []
        for l_ in ('', '- Pace third: quiet 0.8707: drift: from update 212 the build is in room 4, the original in room 3\n',
                   '- Pace third: quiet 0.8707: slow: the boss draw\n'):
            open(notes, 'w', encoding='utf-8').write(keep_n.rstrip('\n') + '\n' + l_)
            got.append(pf(dict(b, pace_worst=1.0, run=load(rd))))
        # two runs in different games: no measurement; it needs a person, spends nothing, and the decision holds for that build only
        json.dump({'ratio': 0.69, 'thirds': {}, 'drift': {'time': '54 ms more'}, 'why': None, 'build_md5': nex_}, open(emu, 'w'))
        dr = []
        for l_ in ('', '- Pace drift decided: 2026-12-23, build %s: a maintainer: the simulator stands\n' % nex_[:8],
                   '- Pace drift decided: 2026-12-23, build 00000000: a maintainer: the simulator stands\n'):
            open(notes, 'w', encoding='utf-8').write(keep_n.rstrip('\n') + '\n' + l_)
            c_ = dict(b, pace_worst=1.0, run=load(rd))
            try:
                dr.append(_b2_pace_fix(c_) or 'on')
            except Need as e:
                dr.append('NEED ' + str(e))
        open(notes, 'w', encoding='utf-8').write(keep_n)
        os.remove(emu)
        want([x[:42] for x in dr] == ['NEED pace: NOT MEASURED on the emulator: t', 'on', 'NEED pace: NOT MEASURED on the emulator: t'],
             'a drifted emulator run: %r' % [x[:80] for x in dr])
        want(got[0].startswith("pace: the emulator meter's quiet third is 0.8707") and got[1] == '' and got[2].startswith('pace fix, round 1 of 2')
             and 'pace 0.8707 (emulator)' in got[2], 'a slow third of the emulator run: %r' % [x[:90] for x in got])
        save(rd, dict(load(rd), pace_fix=None))
        save(rd, dict(load(rd), mode='bulk'))
        open(os.path.join(rd, 'out', 'zed_sprites.nex'), 'wb').write(b'x')
        # the owner's minimum 0.96 (the answers say 0.90): 0.94 no longer parks the look; 0.96 passes with a speed revisit flag in
        # the notes, the run state and `status`; 1.00 passes and clears it
        r94 = need(lambda c: _b2_look_bulk(c, lambda *x, **k: good), dict(b, pace_worst=0.94, run=load(rd))) or ''
        r96 = need(lambda c: _b2_look_bulk(c, lambda *x, **k: good), dict(b, pace_worst=0.96, run=load(rd)))
        t96, s96 = open(notes, encoding='utf-8').read(), (load(rd).get('speed_revisit') or {})
        with contextlib.redirect_stdout(io.StringIO()) as so:
            main(['-d', rd, 'status'])
        r100 = need(lambda c: _b2_look_bulk(c, lambda *x, **k: good), dict(b, pace_worst=1.0, run=load(rd)))
        t100 = open(notes, encoding='utf-8').read()
        want(r94 == '' and r96 is None and _note_line(t96, bulkmode.REVISIT).startswith(now()[:10])
             and s96.get('pace') == 0.96 and 'speed revisit: pace 0.96' in so.getvalue() and r100 is None
             and not _note_line(t100, bulkmode.REVISIT) and not load(rd).get('speed_revisit') and look_owed(t100),
             'bulk B2 pace minimum / speed revisit: %r %r %r %r %r' % (r94, r96, s96, r100, so.getvalue()[-200:]))
        save(rd, dict(load(rd), parked=None, question=None))
        # faster than the original: passes, flagged `- Runs fast:` in the notes, RUN.json and `status`; 1.00 clears it
        r110 = need(lambda c: _b2_look_bulk(c, lambda *x, **k: good), dict(b, pace_worst=1.10, run=load(rd)))
        t110, s110 = open(notes, encoding='utf-8').read(), (load(rd).get('runs_fast') or {})
        with contextlib.redirect_stdout(io.StringIO()) as so:
            main(['-d', rd, 'status'])
        need(lambda c: _b2_look_bulk(c, lambda *x, **k: good), dict(b, pace_worst=1.0, run=load(rd)))
        want(r110 is None and _note_line(t110, bulkmode.FAST_KEY).startswith(now()[:10]) and s110.get('pace') == 1.10
             and 'runs fast: ratio 1.10' in so.getvalue() and not _note_line(open(notes, encoding='utf-8').read(), bulkmode.FAST_KEY)
             and not load(rd).get('runs_fast'), 'bulk B2: a faster build is flagged, not parked: %r %r %r' % (r110, s110, so.getvalue()[-200:]))
        save(rd, dict(load(rd), parked=None, question=None))
        bad_pic = [dict(good[0], after_pic=looksbs.draw_layer(looksbs.ula_picture(scr), {(12, 12): (0, 255, 0)}), layer={(12, 12): (0, 255, 0)})]
        got = need(lambda c: _b2_look_bulk(c, lambda *x, **k: bad_pic), b) or ''
        want('original\'s palette' in got and isinstance(got, Fault), 'bulk B2: a foreign colour was not a counted fault: ' + got)
        # a counted fault: `check` spends an attempt on it (a file test's plain FAIL spends none)
        fk = {'B2': Stage('B2', lambda c: [Step('planted look fault', fn=lambda c2: Fault('look fault, item d: reversed'))], text='Fake page\n')}
        save(rd, dict(load(rd), stage='B2', parked=None, question=None, await_next=None, pending=None))
        with contextlib.redirect_stdout(io.StringIO()):
            main(['-d', rd, 'check', '--timeout', '60'], stages=fk)
        want(load(rd)['attempts'].get('B2') == 1 and not load(rd).get('question'), 'a look fault was not counted as an attempt')
        save(rd, dict(load(rd), parked=None, question=None))
        open(notes, 'w', encoding='utf-8').write((plan % 'none') + '- Pace start: ENTER\n' + ml)
        need(lambda c: _b2_look_bulk(c, lambda *x, **k: good), dict(b, run=load(rd)))
        text = open(notes, encoding='utf-8').read()
        want(_b2_look in [s_.fn for s_ in b2(dict(ctx, run=dict(run, mode='single'), preview=True))], 'single mode B2 lost the user\'s look')
        # look owed: no hand-in, no stamp, no merge until the owner's Look line
        want('look owed' in (need(_look_owed_gate, ctx) or ''), 'the hand-in went ahead with the look owed')
        want(LOOK_OWED_STEP in [s_.show for s_ in b3(dict(ctx, preview=True, run=dict(run, path='maintainer')))], 'the stamp is not gated')
        import merge_contribution
        want(merge_contribution.owed_problem('games/zed.md', text.encode(), sys.modules[__name__]) is not None,
             'merge_contribution took a look-owed game')
        open(notes, 'a', encoding='utf-8').write('- Look: 2026-12-20, same rooms, figures in their own colours\n')
        text = open(notes, encoding='utf-8').read()
        want(need(_look_owed_gate, ctx) is None and merge_contribution.owed_problem('games/zed.md', text.encode(), sys.modules[__name__]) is None,
             'the owner\'s Look line did not clear the look owed')
        # B3 waits for the owner's look (exit WAITING: no park, no fail, no attempt); a failing look sends the run back to B2
        b3s = {k: Stage(k, lambda c: [Step('planted', fn=lambda c2: None)], text='Fake page\n') for k in ('B2', 'B3')}
        open(notes, 'w', encoding='utf-8').write((plan % 'none') + ml)
        need(lambda c: _b2_look_bulk(c, lambda *x, **k: good), dict(b, run=load(rd)))
        save(rd, dict(load(rd), stage='B3', attempts={'B2': 0, 'B3': 0}, passed={'B2': now()}, parked=None, await_next=None))
        with contextlib.redirect_stdout(io.StringIO()) as so:
            w1, w2 = main(['-d', rd, 'next'], stages=b3s), main(['-d', rd, 'check', '--timeout', '60'], stages=b3s)
        want((w1, w2) == (WAITING, WAITING) and 'waiting for the owner\'s look: ' in so.getvalue() and 'bulk_m1_flip.gif' in so.getvalue()
             and load(rd)['stage'] == 'B3' and not load(rd)['attempts'].get('B3') and not load(rd).get('parked'),
             'bulk B3 did not wait for the owner\'s look: %r %s' % ((w1, w2), so.getvalue()[-300:]))
        open(notes, 'a', encoding='utf-8').write('- Look: 2026-12-21, fail: the front figure is see-through over the back one\n')
        with contextlib.redirect_stdout(io.StringIO()) as so:
            w3 = main(['-d', rd, 'next'], stages=b3s)
        r3 = load(rd)
        want(r3['stage'] == 'B2' and 'see-through over the back one' in r3['back'][-1]['reason'] and 'BACK to B2' in so.getvalue()
             and owner_look_state(open(notes, encoding='utf-8').read(), r3)[0] == 'none', 'a failing owner look did not go back to B2: %r %r' % (w3, r3.get('back')))
        save(rd, dict(load(rd), stage='B3'))
        with contextlib.redirect_stdout(io.StringIO()):
            w4 = main(['-d', rd, 'next'], stages=b3s)
        open(notes, 'a', encoding='utf-8').write('- Look: 2026-12-22, better, the front one still looks thin\n')
        with contextlib.redirect_stdout(io.StringIO()) as so:
            w4b = main(['-d', rd, 'check', '--timeout', '60'], stages=b3s)
        want(w4b == WAITING and load(rd)['stage'] == 'B3' and 'pass or fail?' in so.getvalue() and 'still looks thin' in so.getvalue(),
             'B3 owner gate: a look with no verdict: %r %s' % (w4b, so.getvalue()[-300:]))
        open(notes, 'a', encoding='utf-8').write('- Look: 2026-12-22, pass: same rooms, figures solid and in front\n')
        with contextlib.redirect_stdout(io.StringIO()):
            w5 = main(['-d', rd, 'next'], stages=b3s)
        save(rd, dict(load(rd), mode='single', stage='B3'))
        open(notes, 'w', encoding='utf-8').write((plan % 'none') + ml)
        with contextlib.redirect_stdout(io.StringIO()):
            w6 = main(['-d', rd, 'next'], stages=b3s)
        save(rd, dict(load(rd), mode='bulk'))
        want((w4, w5, w6) == (WAITING, 0, 0), 'B3 owner gate: the used look / a passing look / single mode: %r' % ((w4, w5, w6),))
        # the batch report: planted runner folders, one report and one gallery
        rd2 = os.path.join(t, 'batch', 'two')
        os.makedirs(rd2)
        save(rd2, dict(run, game='yak', stage='DONE', mode='single', parked=None))
        with contextlib.redirect_stdout(io.StringIO()) as so:
            code = main(['batch-report', rd, os.path.join(t, 'batch'), '-o', rep_dir])
        rep_ = open(os.path.join(rep_dir, 'batch_report.md'), encoding='utf-8').read() if code == 0 else so.getvalue()
        page = open(os.path.join(rep_dir, 'batch_gallery.html'), encoding='utf-8').read() if code == 0 else ''
        want(code == 0 and '| zed | bulk |' in rep_ and '| yak | single | DONE | pass |' in rep_ and 'boss a sprite' in rep_
             and 'look/bulk_m1_before.png' in page.replace('\\', '/'), 'batch report: ' + rep_[:300])
    except Exception as e:      # noqa: BLE001
        import traceback
        bad.append('bulk: crashed: %r %s' % (e, traceback.format_exc()[-300:]))
    finally:
        globals()['ROOT'] = saved_root
        shutil.rmtree(t, ignore_errors=True)
        shutil.rmtree(rep_dir, ignore_errors=True)
    return bad


def selfcheck_reuse():
    """A226: a B2 quick verify whose build and inputs did not change since its last pass is taken from that pass, not run
    again; another key, a .nex that is no longer the record's, a run folder gone or `--rerun` runs it. The key leaves notes out."""
    import tempfile
    bad = []

    def want(ok, why):
        if not ok:
            bad.append('reuse: ' + why)
    tmp = tempfile.mkdtemp(prefix='runner_reuse_')
    saved = {k: globals()[k] for k in ('_record_nexes', 'ROOT')}
    try:
        vd = os.path.join(tmp, 'vrun', 'zed', 'verify')
        os.makedirs(vd)
        nex = os.path.join(vd, 'zed_sprites.nex')
        open(nex, 'wb').write(b'build one')
        rec = {'zed_sprites.nex': hashlib.md5(b'build one').hexdigest()}
        globals()['_record_nexes'] = lambda slug: dict(rec)
        count = os.path.join(tmp, 'count')
        code = ('open(%r, "a").write("x"); print("SELFTEST PASSED (run folder, reports and logs: " + %r + ")")'
                % (count, os.path.join(tmp, 'vrun')))
        key = {'k': 'K1'}
        st_ = Step('verify', argv=['-c', code], need=['SELFTEST PASSED'], reuse=lambda c: key['k'])
        rn = {'stage': 'B2'}
        save(tmp, rn)
        runs = lambda: len(open(count).read()) if os.path.exists(count) else 0
        n = [0]

        def go(**extra):
            n[0] += 1
            log = os.path.join(tmp, 'logs', 'B2-a%d-s5.log' % n[0])
            with contextlib.redirect_stdout(io.StringIO()):
                return run_step(st_, dict({'stage': 'B2', 'rundir': tmp, 'slug': 'zed'}, **extra), log, rn, 5, 60)[0], log
        r1, _ = go()
        r2, l2 = go()
        want(r1 == r2 == 'ok' and runs() == 1 and open(l2).readline().startswith('REUSED'),
             'the same build and inputs ran the verify again (%s %s, %d runs)' % (r1, r2, runs()))
        key['k'] = 'K2'                                   # negatives: each must run it again
        r3, _ = go()
        want(r3 == 'ok' and runs() == 2, 'a changed input key was reused')
        rec['zed_sprites.nex'] = hashlib.md5(b'build two').hexdigest()
        r4, _ = go()
        want(runs() == 3, 'a .nex that is not the record\'s was reused')
        go(rerun=True)
        want(runs() == 4, '--rerun reused the last pass')
        rec['zed_sprites.nex'] = hashlib.md5(b'build one').hexdigest()
        r6, _ = go()
        want(runs() == 4, 'the pass --rerun made was not kept for the next check')
        shutil.rmtree(os.path.join(tmp, 'vrun'))
        r7, _ = go()
        want(runs() == 5, 'a pass whose run folder is gone was reused (%d runs)' % runs())
        # the key: a notes edit keeps it, a code edit, a new file or another record changes it
        g = os.path.join(tmp, 'repo')
        os.makedirs(os.path.join(g, 'games'))
        os.makedirs(os.path.join(g, 'docs', 'records'))
        for f, t in (('a.py', 'x = 1\n'), (os.path.join('games', 'zed.md'), '# Zed\n'),
                     (os.path.join('docs', 'records', 'zed.json'), '{}\n')):
            open(os.path.join(g, f), 'w').write(t)
        for c in (['init', '-q'], ['add', '-A'], ['-c', 'user.name=t', '-c', 'user.email=t@t', 'commit', '-qm', 'x']):
            subprocess.run(['git', '-C', g] + c, capture_output=True)
        globals()['ROOT'] = g
        cx = {'slug': 'zed', 'run': {'path': 'maintainer'}, 'rundir': tmp}
        k0 = _verify_key(cx)
        open(os.path.join(g, 'games', 'zed.md'), 'a').write('- Pace start: ENTER\n')
        k1 = _verify_key(cx)
        open(os.path.join(g, 'a.py'), 'a').write('y = 2\n')
        k2 = _verify_key(cx)
        open(os.path.join(g, 'b.py'), 'w').write('z = 3\n')
        k3 = _verify_key(cx)
        open(os.path.join(g, 'docs', 'records', 'zed.json'), 'w').write('{"outputs": {}}\n')
        k4 = _verify_key(cx)
        want(k0 and k0 == k1 and len({k1, k2, k3, k4}) == 4, 'the input key: notes edit %s, code %s, new file %s, record %s' % (
            k0 == k1, k1 != k2, k2 != k3, k3 != k4))
        # Opus 5.6 review, minor 8: a package's version and a setting that can change a build are in it; speed and emulator ones not
        import importlib.metadata as md
        open(os.path.join(g, 'requirements.txt'), 'w').write('# comment\nskoolkit>=10.2,<10.3\n')
        real, env0 = md.version, {k: v for k, v in os.environ.items() if k.startswith('NEXCLASH_')}
        try:
            for k in env0:
                del os.environ[k]
            k5 = _verify_key(cx)
            md.version = lambda n: '0.0.test'
            k6 = _verify_key(cx)
            md.version = real
            os.environ.update(NEXCLASH_WORKERS='3', NEXCLASH_JNEXT_LOCK='x', NEXCLASH_RECORDINGS='')
            k7 = _verify_key(cx)
            os.environ['NEXCLASH_REWORK'] = 'zed_v2'
            k8 = _verify_key(cx)
            cfg = os.environ['NEXCLASH_CONFIG'] = os.path.join(tmp, 'config.json')
            open(cfg, 'w').write('{}')
            k9 = _verify_key(cx)
            open(cfg, 'w').write('{"a": 1}')
            k10 = _verify_key(cx)
        finally:
            md.version = real
            for k in [k for k in os.environ if k.startswith('NEXCLASH_')]:
                del os.environ[k]
            os.environ.update(env0)
        want(k5 == k7 and k6 != k5 and len({k5, k8, k9, k10}) == 4, 'the input key outside the checkout: package %s, speed / emulator '
             'settings %s, a build setting %s, its file %s' % (k6 != k5, k5 == k7, k8 != k7, k10 != k9))
        rl = os.path.join(tmp, 'recs')
        os.makedirs(os.path.join(rl, 'zed'))
        rr, er = {'inputs': {'recordings': [{'path': 'zed/z.rzx'}]}}, {'NEXCLASH_RECORDINGS': rl}
        r0 = _settings_key(rr, er)
        open(os.path.join(rl, 'other.rzx'), 'w').write('x')
        r1_ = _settings_key(rr, er)
        open(os.path.join(rl, 'zed', 'z.rzx'), 'w').write('x')
        want(r0 == r1_ != _settings_key(rr, er), 'the recordings folder: another game\'s recording counted, or the record\'s own did not')
    finally:
        globals().update(saved)
        shutil.rmtree(tmp, ignore_errors=True)
    return bad


def selfcheck_early():
    """The early look (early_shots / early_judge / _early_gate) and the full build's MD5s (full_build / write_md5s), on planted
    pictures, machine states and a planted selftest.py: no game data, no emulator."""
    import tempfile
    import zipfile
    from PIL import Image
    bad = []

    def want(cond, what):
        if not cond:
            bad.append('early look / md5s: ' + what)
    keep = {k: globals()[k] for k in ('ROOT', '_released_md5s', 'build_snapshot', '_notes')}
    keep_bm = bulkmode.emu_missing
    t = tempfile.mkdtemp(prefix='runner_early_')
    try:
        def jns(path, sprite):
            with zipfile.ZipFile(path, 'w') as z:
                attrs = bytes([64, 64, 0, 0x80 if sprite else 0, 0]) + bytes(635)
                z.writestr('state/sprites.json', json.dumps({'attributes': attrs.hex(), 'sprites_visible': True}))
                z.writestr('state/palette.json', json.dumps({'sprite_rgb333': '00' * 1024, 'ula_rgb333': '00' * 1024,
                                                             'sprite_transparency': 0xE3}))
                z.writestr('state/renderer.json', json.dumps({'sprite_en': True}))
                z.writestr('mem/sprite-patterns.bin', bytes([1]) * 16384)
                z.writestr('mem/bank5-vram.bin', bytes(16384))
        planted = {'sprite': True, 'kind': 'moving', 'scripts': []}

        def run_all(jobs, timeout=0):
            prog, script, d = jobs[0][:3]
            planted['scripts'].append(script)
            for k in range(len(EARLY_AT)):
                im = Image.new('RGB', (640, 512))
                if planted['kind'] != 'blank':
                    im.paste((255, 255, 255), (80 + (8 * k if planted['kind'] == 'moving' else 0), 80, 120 + 8 * k
                                               if planted['kind'] == 'moving' else 120, 120))
                im.save(os.path.join(d, 's%d.png' % k))
                jns(os.path.join(d, 's%d.jns' % k), planted['sprite'])

        def look(kind, sprite):
            planted.update(kind=kind, sprite=sprite)
            return early_shots('z.z80', 'zed_sprites.nex', 'ENTER', ['K:LEFT', 'K:FIRE'], '0x8123', os.path.join(t, 'shots'), run_all)
        moving, without, blank, still = look('moving', True), look('moving', False), look('blank', True), look('still', True)
        want('press "enter"' in planted['scripts'][0] and planted['scripts'][0].count('save_snapshot') == len(EARLY_AT),
             'the script does not press the start key or take its pictures: ' + planted['scripts'][0])
        want(all(s for _, s, _ in moving) and not any(s for _, s, _ in without), 'sprites on / off not read from the machine state')
        judge = lambda a, b, expected=True: early_judge({'zed.nex': (False, a), 'zed_sprites.nex': (True, b)}, expected)
        saved = {}                                   # the pictures share one folder: judge each as soon as it is taken
        for name, kind, sprite, expected, word in (('plays', 'moving', True, True, None), ('no sprites', 'moving', False, True, 'no sprite'),
                                                   ('none made', 'moving', False, False, None), ('blank', 'blank', True, True, 'blank'),
                                                   ('frozen', 'still', True, True, 'frozen'), ('still in both', 'still', True, True, None)):
            planted.update(kind='still' if name == 'still in both' else 'moving', sprite=False)
            saved['plain'] = early_shots('z.z80', 'zed.nex', 'ENTER', None, '0x8123', os.path.join(t, name, 'p'), run_all)
            planted.update(kind=kind, sprite=sprite)
            saved['sprites'] = early_shots('z.z80', 'zed_sprites.nex', 'ENTER', None, '0x8123', os.path.join(t, name, 's'), run_all)
            got = judge(saved['plain'], saved['sprites'], expected)
            want(not got if word is None else len(got) == 1 and word in got[0], '%s: %r' % (name, got))
        # the gate: a fault is said, a pass is kept for that build, the released build and a PC without the emulator are not held
        rd = os.path.join(t, 'run')
        os.makedirs(os.path.join(rd, 'out'))
        for n in ('zed.nex', 'zed_sprites.nex'):
            open(os.path.join(rd, 'out', n), 'wb').write(n.encode())
        notes = {'t': '- Pace start: ENTER\n- Pace pass: 0x8123\n'}
        globals().update(ROOT=t, _released_md5s=lambda s: {}, _notes=lambda c: notes['t'], build_snapshot=lambda c: 'z.z80')
        bulkmode.emu_missing = lambda: None
        looked = []

        def fake(result):
            def f(ctx_, nexes):
                looked.append([s for _, s in nexes])
                return result, 'sheet.png'
            return f
        ctx = {'slug': 'zed', 'rundir': rd, 'run': {'stage': 'B1', 'game': 'zed', 'path': 'maintainer'}}
        got = _early_gate(ctx, fake(['zed_sprites.nex: play not reached']))
        want(got and 'play not reached' in got and ctx['run']['early']['result'] == 'FAIL' and looked == [[False, True]], 'gate, fault: %r' % got)
        want(_early_gate(ctx, fake([])) is None and _early_gate(ctx, fake(['again'])) is None and len(looked) == 2,
             'gate: a pass of this build was not kept: %r' % looked)
        open(os.path.join(rd, 'out', 'zed.nex'), 'wb').write(b'rebuilt')
        want(_early_gate(ctx, fake(['again'])) is not None, 'gate: a changed build was not looked at again')
        notes['t'] = ''
        want('Pace start' in (_early_gate(ctx, fake([])) or ''), 'gate: missing start keys were not asked for')
        md5s = {n: bulkmode._md5(os.path.join(rd, 'out', n)) for n in ('zed.nex', 'zed_sprites.nex')}
        globals()['_released_md5s'] = lambda s: md5s
        want(_early_gate(ctx, fake(['never'])) is None, 'gate: the released build was held')
        globals()['_released_md5s'] = lambda s: {}
        ctx['report'], ran = [], []

        def pair(code):
            return lambda argv: ran.append(argv) or subprocess.CompletedProcess(argv, code, 'zed 0.9%d\n' % code, '')
        got = _early_pace(ctx, pair(4))
        want(isinstance(got, NotCounted) and 'zed 0.94' in got and ran[0][3].endswith('zed.nex') and ran[0][4].endswith('zed_sprites.nex'), 'a slow pair: %r' % got)
        want(_early_pace(ctx, pair(0)) is None and _early_pace(ctx, pair(4)) is None and len(ran) == 2, 'a pair that passed was measured again')
        # the window gate: a fault fails, a missing notes line counts no attempt, a build it did not judge stays open
        ctx['run']['rzx'] = 'r.rzx'
        keep['_figure_run'] = globals()['_figure_run']
        for code, words, kind in ((1, 'Window gate: FAILED: the sprites do not do at a window what the original does', str), (1, 'Window gate: FAILED: the notes name no code', NotCounted),
                                  (0, 'Window gate: passed', None), (2, 'windowcheck: not run: longer than 900 s', NotCounted), (3, 'Window gate: NOT JUDGED (x): look at', NotCounted)):
            globals()['_figure_run'] = lambda argv: subprocess.CompletedProcess(argv, code, words + '\n', '')
            got = _b1_window(ctx)
            want(got is None if kind is None else type(got) is kind, 'window gate, %s: %r' % (words, got))
        # ... until the notes say what was seen, or standcheck judged this build; its fault asks for its own frame, at B2 too; the released build is asked nothing
        nex_, r_, said_ = os.path.join(rd, 'out', 'zed_sprites.nex'), os.path.join(t, 'r.rzx'), {'verdict': None}
        fault_ = dict(kind='left over', frame=200, last=260, px=99, box=[0, 0, 9, 9], end=False, rzx='r.rzx')

        def stand_run(argv):
            if argv[2] == 'nexclash.standcheck' and said_['verdict']:
                os.makedirs(os.path.join(rd, 'look'), exist_ok=True)
                json.dump({'build': said_.get('build') or bulkmode._md5(nex_), 'verdict': said_['verdict'], 'faults': [fault_] * (said_['verdict'] == 'FAULT'), 'brief': 0, 'judged': 90,
                           'frames': 100, 'windows': [], 'why': {}}, open(argv[argv.index('--json') + 1], 'w'))
            return subprocess.CompletedProcess(argv, 3, 'Window gate: NOT JUDGED (x): look at\n', '')
        globals()['_figure_run'] = stand_run
        open(r_, 'w').write('x')
        ctx['run']['rzx'] = r_
        line_ = '- Windows seen: the shop at frame 210, its sprites go and come back\n'
        for verdict_, build_, text_, released_, open_ in (
                (None, None, '', {}, True), ('PASS', None, '', {}, False), ('PASS', 'f' * 32, '', {}, True), ('NOT JUDGED', None, '', {}, True), ('NOT JUDGED', None, line_, {}, False),
                ('FAULT', None, '', {}, True), ('FAULT', None, line_.replace('210', '410'), {}, True), ('FAULT', None, line_, {}, False),
                ('FAULT', None, '', {'zed_sprites.nex': bulkmode._md5(nex_)}, False)):
            if os.path.exists(_stand_json(ctx)):
                os.remove(_stand_json(ctx))
            said_.update(verdict=verdict_, build=build_)
            notes['t'], globals()['_released_md5s'] = text_, lambda s, got_=released_: got_
            got, b2_ = _b1_window(ctx), _b2_look_lines(dict(ctx, run=dict(ctx['run'], stage='B2')))
            want(isinstance(got, NotCounted) and '- Windows seen:' in got if open_ else got is None, 'window gate not judged, standcheck %s, notes %r: %r' % (verdict_, text_, got))
            want(isinstance(b2_, NotCounted) == open_, 'B2, standcheck %s, notes %r: %r' % (verdict_, text_, b2_))
            row_ = _stand_row(ctx, [nex_])
            want((row_[0] == 'TO WRITE') == open_, 'the row, standcheck %s, notes %r: %r' % (verdict_, text_, row_))
        notes['t'], ctx['run']['rzx'] = '', 'r.rzx'
        globals()['_released_md5s'] = lambda s: {}
        want(_b1_beam(ctx) is None, 'the beam report failed a stage')
        bulkmode.emu_missing = lambda: 'planted: no JNext'
        ctx['report'] = []
        want(_early_gate(ctx, fake(['never'])) is None and 'EARLY LOOK not run' in ctx['report'][0], 'gate without an emulator: %r' % ctx['report'])
        # a passed stage leaves no old `Stage:` line behind
        os.makedirs(os.path.join(t, 'games'))
        gp = os.path.join(t, 'games', 'zed.md')
        open(gp, 'w', encoding='utf-8').write('## Next session\nStage: B2; one counted check failed. Inputs: z.z80. Start with: fix.\n')
        globals()['_notes'] = keep['_notes']
        said = _close_stage_line(ctx, 'B2')
        left = open(gp, encoding='utf-8').read()
        want('one counted check failed' in said and 'counted' not in left and 'Stage: B2 passed' in left and 'Inputs: z.z80.' in left,
             'the old Stage line: %r %r' % (said, left))
        # the full build's MD5s against the record's: a differing one is said and written; a record that agrees stays byte for byte
        os.makedirs(os.path.join(t, 'docs', 'records'))
        rec = {'name': 'zed', 'outputs': {'plain': {'file': 'zed.nex', 'md5': 'a' * 32}, 'sprites': {'file': 'zed_sprites.nex', 'md5': 'b' * 32}},
               'results': [{'build': 'b' * 32}], 'mark': {'history': [{'build': 'b' * 32}]}}
        recp = os.path.join(t, 'docs', 'records', 'zed.json')
        raw = json.dumps(rec, indent=1).replace('\n', '\r\n') + '\r\n'
        open(recp, 'w', encoding='utf-8', newline='').write(raw)

        def selftest_says(md5):
            open(os.path.join(t, 'selftest.py'), 'w').write("print('OK   zed rebuild zed.nex')\nprint(%r)\n" % (
                'OK   zed rebuild zed_sprites.nex' if md5 is None else 'FAIL zed rebuild zed_sprites.nex (got %s)' % md5))
        selftest_says(None)
        got, why = full_build(ctx)
        want(not why and not md5_differences('zed', got) and write_md5s('zed', got) == [] and open(recp, 'rb').read() == raw.encode(),
             'a record the full build agrees with: %r %r' % (got, why))
        selftest_says('c' * 32)
        got, why = full_build(ctx)
        say = md5_differences('zed', got)
        want(len(say) == 1 and 'record names bbbbbbbb, the full build gives cccccccc' in say[0], 'a differing build: %r %r' % (say, why))
        want(write_md5s('zed', got) == ['zed_sprites.nex'], 'the right MD5 was not written')
        now_ = json.load(open(recp, encoding='utf-8'))
        want(now_['outputs']['sprites']['md5'] == now_['results'][0]['build'] == 'c' * 32 and now_['outputs']['plain']['md5'] == 'a' * 32
             and now_['mark']['history'][0]['build'] == 'b' * 32 and b'\r\n' in open(recp, 'rb').read(), 'record after --write: %r' % now_)
    finally:
        globals().update(keep)
        bulkmode.emu_missing = keep_bm
        shutil.rmtree(t, ignore_errors=True)
    return bad


def selfcheck_precheck():
    """`precheck` (free, never counted) and the causes `check` counts no attempt on (exit NOT_COUNTED): JNext unset for a step
    that needs it, no passing precheck of this build and inputs, a look whose moments reached no figure (A230), an exception
    in the engine. Negatives: a real game fault after a passing precheck still counts; precheck leaves the counters, marks,
    flags and notes as they were. No game data, no emulator: the simulator, JNext and the look's capture are fakes."""
    import tempfile
    from nexclash import looksbs
    bad = []

    def want(cond, what):
        if not cond:
            bad.append('precheck: ' + what)
    keep = {k: globals()[k] for k in ('ROOT', 'dry_run', '_b2_pace', '_b2_divergence', '_quick_verify', '_verify_key')}
    keep_bm = {k: getattr(bulkmode, k) for k in ('emu_missing', 'jnext_reach', 'emu_pace', 'capture', 'emu_needed')}
    env_keep = {k: os.environ.get(k) for k in ('NEXCLASH_JNEXT', 'NEXCLASH_JNEXT_CARD')}
    t, rd = tempfile.mkdtemp(prefix='runner_precheck_'), tempfile.mkdtemp(prefix='runner_precheck_run_')
    try:
        globals()['ROOT'] = t
        for d in ('games', os.path.join('docs', 'records'), 'tools', 'nexclash'):
            os.makedirs(os.path.join(t, d), exist_ok=True)
        ans = os.path.join(t, 'answers.md')
        open(ans, 'w', encoding='utf-8').write('- Standing answers: 2026-12-19, defaults, agreed\n')
        notes = os.path.join(t, 'games', 'zed.md')
        text0 = '# Zed\n\n## Patch plan\n- Pace start: ENTER\n- Pace pass: 0x8123\n'
        open(notes, 'w', encoding='utf-8').write(text0)
        s48, s128 = os.path.join(t, 'zed.z80'), os.path.join(t, 'g128.z80')
        open(s48, 'wb').write(b'x')
        open(s128, 'wb').write(bytes(30) + bytes([23, 0, 0, 0, 3]) + bytes(5))
        save(rd, {'game': 'zed', 'path': 'contributor', 'stage': 'B2', 'attempts': {'B2': 0}, 'fails': {}, 'passed': {'B1': now()},
                  'started': now(), 'parked': None, 'pending': None, 'unparked': [], 'snapshot': s48, 'rzx': None})

        def go(*argv, stages=None):
            with contextlib.redirect_stdout(io.StringIO()) as so:
                code = main(['-d', rd] + list(argv), stages=stages)
            return code, so.getvalue()
        want(go('mode', 'bulk', '--answers', ans)[0] == 0, 'mode bulk refused the planted answers')
        os.makedirs(os.path.join(rd, 'out'))
        for n, body in (('zed.nex', b'plain'), ('zed_sprites.nex', b'sprites')):
            open(os.path.join(rd, 'out', n), 'wb').write(body)
        rec = {'name': 'zed', 'outputs': {k: {'file': f, 'md5': hashlib.md5(b).hexdigest()} for k, f, b in (
            ('plain', 'zed.nex', b'plain'), ('sprites', 'zed_sprites.nex', b'sprites'))}}
        recp = os.path.join(t, 'docs', 'records', 'zed.json')
        json.dump(rec, open(recp, 'w'))
        # the fakes: every step passes unless a test changes it
        scr = bulkmode._inked(bytes(6144) + bytes([0x38]) * 700 + bytes([0x17]) * 68, 1, 1, 2, 2)
        red = {(x, y): ((205, 205, 205) if x in (10, 19) or y in (10, 19) else (205, 0, 0)) for x in range(10, 20) for y in range(10, 20)
               if not (x in (10, 19) and y in (10, 19))}       # a 1-pixel 4-neighbour surround: no corner pixels (owner 2026-12-22)
        good = [{'frame': f, 'before_scr': scr, 'before_pic': looksbs.ula_picture(scr), 'after_scr': scr, 'passes': 40,
                 'after_pic': looksbs.draw_layer(looksbs.ula_picture(scr), red), 'layer': red} for f in (300, 600)]
        empty = [dict(g, after_pic=looksbs.ula_picture(scr), layer={}, frame=f) for g, f in zip(good, (300, 600))]
        foreign = [dict(good[0], after_pic=looksbs.draw_layer(looksbs.ula_picture(scr), {(12, 12): (0, 255, 0)}),
                        layer={(12, 12): (0, 255, 0)})]
        fk = {'miss': None, 'shots': good, 'reach': []}
        globals()['dry_run'] = lambda ctx, nex=None, *a_, **k_: (list(fk.get('dry', ())), ['Dry run: planted'])
        globals()['_b2_pace'] = lambda ctx, report=None: ctx.update(pace_worst=0.99)
        globals()['_b2_divergence'] = lambda ctx, check=None: ctx.update(divergence=('PASS', 'planted'))
        bulkmode.emu_missing = lambda: fk['miss']
        bulkmode.emu_needed = lambda *a_: fk.get('need')          # no meter figure here: its own case below plants one
        bulkmode.jnext_reach = lambda *a_, **k_: {'problems': list(fk['reach']), 'warnings': [], 'ratio': 0.99,
                                                  'original': {'passes': fk.get('passes', 150), 'first': 60}, 'build': {'passes': 150, 'first': 61}}
        bulkmode.emu_pace = lambda *a_, **k_: 0
        keep['_released_md5s'], keep['_out_nexes'] = _released_md5s, _out_nexes
        said_, bulkmode.emu_irq = bulkmode.emu_irq, lambda *a_: ('LOSES', 'planted: 13 lost that the original takes')
        planted = lambda: _b2_irq({'rundir': rd, 'slug': 'zed', 'run': {}})
        globals()['_out_nexes'] = lambda d: ([], [])
        want(isinstance(planted(), Fault), 'interrupts: a planted loss was no fault')
        globals().update(_out_nexes=lambda d: ([os.path.join(rd, 'out', 'zed_sprites.nex')], []),
                         _released_md5s=lambda s: {'zed_sprites.nex': bulkmode._md5(os.path.join(rd, 'out', 'zed_sprites.nex'))})
        want(planted() is None, 'interrupts: a released build was faulted')
        globals().update(_out_nexes=keep['_out_nexes'], _released_md5s=keep['_released_md5s'])
        bulkmode.emu_irq = said_
        bulkmode.capture = lambda *a_, **k_: fk['shots']
        # precheck passes, and leaves the counters, marks, flags and notes as they were
        before = {k: v for k, v in load(rd).items() if k != 'precheck'}
        code, out = go('precheck')
        after = load(rd)
        want(code == 1 and 'PRECHECK STOP approved defaults: ' in out and all('- Default %d: met: ' % n in out for n in (2, 3, 4))
             and '; bulk B2 `check` takes this build once' in out and after['precheck']['result'] == 'PASS',
             'default rows check refuses: not a named STOP with exit 1, or the gate lost the build: %s %s' % (code, out[-900:]))
        rows_ = ''.join('- Default %d: met: planted evidence that says where it shows\n' % n for n in (2, 3, 4)) + \
               '- Default 5: met: kept as the original: frame 10 the figure on the title\n- Blitter evaluation: CPU: 100 bytes a frame\n' \
               '- Windows seen: none: the game opens no window and clears nothing\n- Look pictures: one board, and the hand stands still on it\n'
        text0 = text0 + rows_
        open(notes, 'w', encoding='utf-8').write(text0)
        want(go('precheck')[0] == 1, 'planted notes: the views and record lines are still open')
        keep_views = globals()['_views_fresh']
        globals()['_views_fresh'] = lambda c: None
        keep['_views_fresh'] = keep_views
        keep['_b2_defaults'], globals()['_b2_defaults'] = globals()['_b2_defaults'], lambda c: None      # Default 1 asks more: its own cases
        rec['verify'] = {'args': []}
        json.dump(rec, open(recp, 'w'))
        code, out = go('precheck')
        want(code == 1 and 'PRECHECK TO WRITE look, moment lines: ' in out and 'PRECHECK TO WRITE: ' in out
             and load(rd)['precheck']['result'] == 'PASS' and load(rd)['precheck']['moments'] == 2,
             'missing moment lines are not TO WRITE with exit 1: %s %s' % (code, out[-900:]))
        ask = _b2_look_lines(context(rd, load(rd), None, 'B2'))
        want(isinstance(ask, NotCounted) and 'K = 1..2' in ask, 'check does not ask for the look lines before the verify: %r' % ask)
        text0 += '- Look moment 1: same room, every figure solid\n- Look moment 2: same room, every figure solid\n'
        open(notes, 'w', encoding='utf-8').write(text0)
        want(_b2_look_lines(context(rd, load(rd), None, 'B2')) is None, 'written look lines are still asked for')
        lookj = os.path.join(rd, 'look', 'bulk_look.json')
        kept_look = open(lookj, encoding='utf-8').read()
        json.dump(dict(json.loads(kept_look), moments={'1': 'same room, every figure solid', '2': 'same room, every figure solid'},
                       moments_md5='0' * 32), open(lookj, 'w', encoding='utf-8'))
        stale_ = _b2_look_lines(context(rd, load(rd), None, 'B2'))
        want(isinstance(stale_, NotCounted) and 'the build before' in stale_, 'lines of an earlier build were not asked for again: %r' % stale_)
        open(lookj, 'w', encoding='utf-8').write(kept_look)
        code, out = go('precheck')
        after = load(rd)
        want(code == 0 and 'PRECHECK PASS' in out and 'reach, JNext, zed_sprites.nex: play reached: 150 passes' in out
             and after['precheck']['result'] == 'PASS' and after['precheck']['md5s'] == {r['file']: r['md5'] for r in rec['outputs'].values()},
             'a passing precheck: %s %s' % (code, out[-600:]))
        want({k: v for k, v in after.items() if k != 'precheck'} == before and open(notes, encoding='utf-8').read() == text0
             and bulkmode._journal(rd)[-1].get('attempt') == 0 and bulkmode._journal(rd)[-1].get('command') == 'precheck',
             'precheck touched the counters, marks, flags or notes: %r' % ({k: (before.get(k), after.get(k)) for k in after
                                                                          if k != 'precheck' and before.get(k) != after.get(k)},))
        # FOLDER/out left from an older build: the build line fails and nothing else is judged (their lines would mislead)
        nex_ = os.path.join(rd, 'out', 'zed_sprites.nex')
        open(nex_, 'wb').write(b'an older build')
        code, out = go('precheck')
        want(code == 1 and 'PRECHECK FAIL build' in out and 'simulator, zed' not in out and 'reach, JNext' not in out, 'precheck judged a stale build in out/: ' + out[-600:])
        open(nex_, 'wb').write(b'sprites')
        want(go('precheck')[0] == 0, 'precheck after the stale case does not pass again')
        # a toolkit update: next and status say the precheck and the look pictures are void, precheck takes the old pictures away
        lookd = os.path.join(rd, 'look')
        old_ = os.path.join(lookd, 'bulk_m9_flip.gif')
        want('VOID' not in go('status')[1] and not look_outdated(lookd), 'a current precheck and look read as void')
        open(old_, 'wb').write(b'old')
        stamp_look(lookd)
        open(os.path.join(lookd, LOOK_STAMP), 'w').write('checks 00000000')
        save(rd, dict(load(rd), precheck=dict(load(rd)['precheck'], checks='checks 00000000')))
        out = go('status')[1]                                # `next` prints the same lines (it needs the stage pages, not made here)
        want('PRECHECK VOID' in out and 'LOOK PICTURES' in out and len(void_lines(rd, load(rd))) == 2,
             'status is silent after a toolkit update: %s' % out[-600:])
        code, out = go('precheck')
        want(code == 0 and 'earlier version of the checks removed' in out and not os.path.exists(old_) and not look_outdated(lookd)
             and 'VOID' not in go('status')[1], 'precheck kept an old look picture: %s %s' % (code, out[-600:]))
        code, out = go('spans')                              # the fake snapshot cannot be read: said, exit 1
        want(code == 1 and 'SPANS FAIL' in out, 'spans on an unreadable snapshot: %s %s' % (code, out[-400:]))
        keep['_hook_spans'], globals()['_hook_spans'] = globals()['_hook_spans'], lambda c: None
        code, out = go('spans')
        want(code == 0 and 'SPANS PASS' in out, 'spans with nothing displaced: %s %s' % (code, out[-400:]))
        code, out = go('static')
        want(code == 0 and 'STATIC PASS' in out, 'static on notes and files with nothing open: %s %s' % (code, out[-900:]))
        open(notes, 'w', encoding='utf-8').write(text0.replace('- Blitter evaluation: CPU: 100 bytes a frame\n', ''))
        code, out = go('static')
        want(code == 1 and 'STATIC STOP Blitter line' in out and load(rd)['precheck']['result'] == 'PASS', 'static did not name a line check refuses: ' + out[-900:])
        open(notes, 'w', encoding='utf-8').write(text0)
        build_keep = globals()['full_build']
        try:
            globals()['full_build'] = lambda c: ({'zed_sprites.nex': 'f' * 32}, None)
            code, out = go('precheck')
            want(code == 1 and 'PRECHECK FAIL full build: zed_sprites.nex: record names' in out and 'simulator, zed' not in out,
                 'a record that names an engine\'s own build passed the start of precheck: ' + out[-900:])
            # the start keys miss play on the original: said before the full build, with the emulator's word on them, and the run ends there
            built_, fk['dry'] = [], ['original: 0x8123 never ran in 600 frames after the start keys']
            globals()['full_build'] = lambda c: built_.append(1) or ({}, None)
            for passes_, word in ((150, 'In the emulator the same keys do reach play (150 passes)'), (0, 'miss it too')):
                fk['passes'] = passes_
                code, out = go('precheck')
                want(code == 1 and 'PRECHECK FAIL reach, simulator, original: original: 0x8123 never ran' in out and word in out and 'PRECHECK STOP' in out and not built_
                     and 'simulator, zed' not in out and 'look' not in out.split('PRECHECK STOP')[1], 'the run went on after the original missed play: ' + out[-900:])
            want(go('precheck', '--anyway')[0] == 1 and built_, '--anyway stopped at the original\'s dry run')
            code, out = go('dryrun')
            want(code == 1 and 'DRY RUN FAIL: original: ' in out and 'miss it too' in out, 'dryrun does not say which machine fails: ' + out[-600:])
            fk['dry'] = []
            code, out = go('dryrun')
            want(code == 1 and 'DRY RUN FAIL: original, in the emulator: ' in out, 'dryrun passed keys that miss play in the emulator: ' + out[-600:])
            fk['passes'] = 150
            want(go('dryrun')[0] == 0, 'dryrun on keys that reach play on both machines')
        finally:
            globals()['full_build'], fk['dry'], fk['passes'] = build_keep, [], 150
        # the pace lines are read before anything runs, at both stages: a key that is none, words behind the keys, no address, a 128K game without an emulator
        for old_, new_, word in (('Pace start: ENTER', 'Pace start: 5-9:ENTER 40-44:0', '`Pace start`'), ('Pace start: ENTER', 'Pace start: ENTER\n- Pace keys: O and P', '`Pace keys`'),
                                 ('- Pace pass: 0x8123\n', '', 'Pace pass: 0xADDR'), ('0x8123', 'the main loop', '`Pace pass`'), ('', '', 'NEXCLASH_JNEXT')):
            open(notes, 'w', encoding='utf-8').write(text0.replace(old_, new_) if old_ else text0)
            at_b2 = load(rd)
            for stage_ in ('B1', 'B2'):
                save(rd, dict(at_b2, stage=stage_, **({} if old_ else {'snapshot': s128})))
                fk['miss'] = None if old_ else bulkmode.EMU_UNSET + ' NEXCLASH_JNEXT'
                code, out = go('static')
                want(code == 1 and 'STATIC FAIL pace lines: ' in out and word in out, '%s: static does not name the pace line %r: %s' % (stage_, new_, out[-900:]))
            code, out = go('precheck')
            want(code == 1 and 'PRECHECK STOP' in out and 'reach, ' not in out, 'precheck ran on with a pace line nobody can read (%r): %s' % (new_, out[-600:]))
            fk['miss'] = None
            save(rd, at_b2)
        open(notes, 'w', encoding='utf-8').write(text0)
        # `notes`: two planted notes faults are both named, nothing written; the game file without them has neither
        run_was = json.dumps(load(rd), sort_keys=True)
        open(notes, 'w', encoding='utf-8').write(text0.replace('- Blitter evaluation: CPU: 100 bytes a frame\n', '') +
                                                 '- Drawn over figures: 0x9000-0x9001: no\n')
        code, out = go('notes', 'B1')
        want(code == 1 and 'NOTES FAIL window_lines' in out and 'NOTES not run' in out, 'notes B1 missed the window line: ' + out[-900:])
        code, out = go('notes', 'B2')
        want(code == 1 and 'NOTES FAIL b2_notes' in out, 'notes B2 missed the Blitter line: ' + out[-900:])
        want(json.dumps(load(rd), sort_keys=True) == run_was, 'notes wrote to RUN.json')
        # the window gate's own line, missing or `none` without a reason: said at B1 before any run
        at_b2 = load(rd)
        save(rd, dict(at_b2, stage='B1'))
        for line_, open_ in (('', True), ('- Figure plotters: none\n', True), ('- Figure plotters: 0x7834: the plotter\n', True), ('- Figure plotters: 0x7834-0x7888: the one plotter\n', False),
                             ('- Figure plotters: none: 0x98F8 copies a buffer to the screen\n', False)):
            open(notes, 'w', encoding='utf-8').write(text0 + line_)
            out = go('static')[1]
            want(('STATIC STOP window gate lines: ' in out) == open_ and ('0xA-0xB' in out) == open_, 'static at B1 with %r: %s' % (line_, out[-900:]))
        save(rd, at_b2)
        # nothing judged the sprites at the windows: the row asks for the notes line, and so does B2's check
        open(notes, 'w', encoding='utf-8').write(re.sub(r'- Windows seen:.*\n', '', text0))
        code, out = go('precheck')
        ask = _b2_look_lines(context(rd, load(rd), None, 'B2'))
        want(code == 1 and 'PRECHECK TO WRITE sprites left on or off: ' in out and load(rd)['precheck']['result'] == 'PASS' and isinstance(ask, NotCounted) and '- Windows seen:' in ask,
             'a build nobody judged at its windows was not asked about: %r %s' % (ask, out[-900:]))
        open(notes, 'w', encoding='utf-8').write(text0)
        # what check meets only after its verify: a STOP the gate holds to
        fk['need'] = 'planted: the meter has to measure it'
        code, out = go('precheck')
        want(code == 1 and 'PRECHECK STOP pace, emulator needed: planted' in out and load(rd)['precheck']['result'] == 'STOP'
             and _b2_precheck_gate(context(rd, load(rd), None, 'B2')) is not None, 'a late STOP did not hold the gate: ' + out[-900:])
        fk['need'] = None
        want(go('precheck')[0] == 0, 'precheck after the late STOP does not pass again')
        # one step alone: its own lines, and what `check` asks for is still the last full precheck
        was_ = open(os.path.join(rd, 'RUN.json'), 'rb').read()
        fk['shots'] = foreign
        code, out = go('precheck', '--only', 'look')
        want(code == 1 and 'PRECHECK FAIL look: look fault, item ' in out and 'PRECHECK --only look: FAIL: look: ' in out and not any(
            w in out for w in ('reach, ', 'divergence', 'registers', 'pace, ', 'sprites left', 'approved defaults', 'takes this build')),
             'precheck --only look on a wrong colour: %s %s' % (code, out[-900:]))
        fk['shots'] = good
        keep['_worst_pace'], globals()['_worst_pace'] = globals()['_worst_pace'], lambda c: (None, 'none', bulkmode.EMU_UNSET + ' planted')
        try:                                                 # the speed has its own step
            want(go('precheck', '--only', 'look')[0] == 0, 'precheck --only look: no pace figure stopped the look')
        finally:
            globals()['_worst_pace'] = keep.pop('_worst_pace')
        for step_, row_ in (('reach', 'PRECHECK PASS reach, JNext, zed_sprites.nex: '), ('pace', 'PRECHECK PASS pace: 0.99'), ('registers', 'PRECHECK SKIP registers: ')):
            code, out = go('precheck', '--only', step_)
            want(code == 0 and row_ in out and 'PRECHECK --only %s: PASS' % step_ in out and 'PRECHECK PASS look' not in out and ('reach, ' in out) == (step_ == 'reach'),
                 'precheck --only %s: %s %s' % (step_, code, out[-900:]))
        want(go('precheck', '--only', 'look', '--verify')[0] == 2, 'precheck --only look --verify was accepted')
        open(nex_, 'wb').write(b'a new build')
        want(go('precheck', '--only', 'look')[0] == 0, 'precheck --only look on a build the record does not name yet')
        want(open(os.path.join(rd, 'RUN.json'), 'rb').read() == was_ and bulkmode._journal(rd)[-1]['command'] == 'precheck --only look', 'precheck --only wrote RUN.json')
        json.dump(dict(rec, outputs={k: dict(r, md5=hashlib.md5(open(os.path.join(rd, 'out', r['file']), 'rb').read()).hexdigest()) for k, r in rec['outputs'].items()}), open(recp, 'w'))
        gate_ = _b2_precheck_gate(context(rd, load(rd), None, 'B2'))
        want(isinstance(gate_, NotCounted), 'check took a build that only one step of the precheck has seen: %r' % gate_)
        open(nex_, 'wb').write(b'sprites')
        json.dump(rec, open(recp, 'w'))
        # neither check of what the hooks give back could run: the reason is in the row, and one notes line says what was tested instead
        dead_keep, div_keep, argv_ = globals()['_deadcheck_run'], globals()['_b2_divergence'], []
        said_ = 'deadcheck: 128K, 9 frame(s) of the recording, 0 patched site(s) reached\n  NOT RUN: no patched site was reached\ndeadcheck: NOT RUN\n'
        try:
            globals()['_deadcheck_run'] = lambda argv: argv_.append(argv) or argparse.Namespace(stdout=said_, returncode=2)
            want(go('precheck')[0] == 0 and '--plain' not in argv_[-1], 'the registers were asked about where the divergence check judged the build')
            globals()['_b2_divergence'] = lambda ctx, check=None: None
            code, out = go('precheck')
            ask = _b2_look_lines(context(rd, load(rd), None, 'B2'))
            want(code == 1 and 'PRECHECK SKIP registers: NOT RUN: no patched site was reached' in out and 'PRECHECK TO WRITE hooks, registers: ' in out
                 and load(rd)['precheck']['result'] == 'PASS' and isinstance(ask, NotCounted) and '- %s:' % HOOKS_LINE in ask, 'hooks nobody looked at passed: %r %s' % (ask, out[-900:]))
            open(notes, 'w', encoding='utf-8').write(text0 + '- %s: zed_checks compares AF to IY at 0x8123 and 0x8200\n' % HOOKS_LINE)
            want(_b2_look_lines(context(rd, load(rd), None, 'B2')) is None and go('precheck')[0] == 0, 'the written line is asked for again')
            open(notes, 'w', encoding='utf-8').write(text0)
            rel_keep = globals()['_released_md5s']
            globals()['_released_md5s'] = lambda s: {'zed_sprites.nex': hashlib.md5(b'sprites').hexdigest()}
            want(go('precheck')[0] == 0, 'a released build was asked what tested its hooks')
            globals()['_released_md5s'] = rel_keep
            # a snapshot that waits for its tape does not hold the game: the plain build is the original
            open(notes, 'w', encoding='utf-8').write(text0 + '- Pace original: plain: planted\n')
            _deadcheck(context(rd, load(rd), None, 'B2'))
            want(argv_[-1][-2:] == ['--plain', os.path.join(rd, 'out', 'zed.nex')] or '--plain' in argv_[-1] and os.path.join(rd, 'out', 'zed.nex') in argv_[-1], 'the register check got a snapshot without the game: %r' % argv_[-1])
        finally:
            globals()['_deadcheck_run'], globals()['_b2_divergence'] = dead_keep, div_keep
            open(notes, 'w', encoding='utf-8').write(text0)
        want(go('precheck')[0] == 0, 'precheck after the hook cases does not pass again')
        # a loop with its own HALT that the notes say nothing of: asked here, not only after the check's long runs (oddi_the_viking)
        loops_keep = globals()['_loops_open']
        try:
            globals()['_loops_open'] = lambda c: 'pace: planted loop'
            code, out = go('precheck')
            want(code == 1 and 'PRECHECK STOP pace of other loops: pace: planted loop' in out, 'precheck did not ask for the other loops: ' + out[-900:])
            at_b2 = load(rd)
            save(rd, dict(at_b2, stage='B1'))
            out = go('precheck')[1]
            save(rd, at_b2)
            want('PRECHECK WARN pace of other loops: pace: planted loop' in out, 'precheck did not ask for the other loops at B1: ' + out[-900:])
        finally:
            globals()['_loops_open'] = loops_keep
        # the notes / record / file tests run first: every one is said, and a FAIL ends the run before anything emulates
        open(notes, 'w', encoding='utf-8').write(text0 + "- Build's own bytes: somewhere\n- Default 4: met: per frame the ink of "
                                                 'the screen cell under the figure\n')
        json.dump(dict(rec, engine='zed_unpaintable'), open(recp, 'w'))
        code, out = go('precheck')
        want(code == 1 and all('PRECHECK FAIL %s: ' % n in out for n in ('own bytes lines', 'colour rule', 'paintable engine'))
             and 'PRECHECK STOP' in out and 'reach, simulator' not in out and load(rd)['precheck']['result'] == 'FAIL',
             'three planted notes / engine faults were not all said, or the run went on: %s %s' % (code, out[-900:]))
        open(notes, 'w', encoding='utf-8').write(text0 + '- See-through effect: unsure\n- New feature: %s\n%s\n' % ('x' * 61, 'y ' * 13000))
        json.dump(dict(rec, engine='zed_unpaintable', name=rec.get('name', 'zed'), blocked={'reason': ''}), open(recp, 'w'))
        code, out = go('precheck')
        want('blocked needs a one-line reason' in out, 'a planted record field fault was not said: %s' % out[-1500:])
        want(code == 1 and all('PRECHECK %s: ' % n in out for n in ('FAIL notes figure lines', 'FAIL engine contract', 'WARN new feature lines',
                                                                    'WARN notes size')) and 'reach, simulator' not in out,
             'planted upload faults (figure line, engine contract, feature line, notes size) not all said at the start: %s' % out[-1500:])
        code, out = go('precheck', '--anyway')
        want(code == 1 and 'PRECHECK STOP' not in out and 'reach, simulator' in out, '--anyway did not go on: %s' % out[-900:])
        json.dump(rec, open(recp, 'w'))
        open(notes, 'w', encoding='utf-8').write(text0)
        # NEXLOAD: a byte the original uses first, lost by a build: a FAIL for a new build, a warning for the released one
        used_keep, rel_keep = globals()['_nexload_used'], globals()['_released_md5s']
        try:
            globals()['_nexload_used'] = lambda c, n: ({'zed_sprites.nex': [0x5B10]}, {0x5B10: ('reads', 3)}, [])
            code, out = go('precheck')
            want(code == 1 and 'PRECHECK FAIL NEXLOAD: ' in out and 'reads 0x5B10' in out and 'keep_printer_buffer' in out
                 and 'PRECHECK STOP' in out, 'a lost byte the original reads was not a FAIL: %s' % out[-900:])
            globals()['_released_md5s'] = lambda s: {'zed_sprites.nex': hashlib.md5(b'sprites').hexdigest()}
            code, out = go('precheck')
            want(code == 0 and 'PRECHECK WARN NEXLOAD: ' in out, 'the released build was turned red: %s' % out[-900:])
        finally:
            globals()['_nexload_used'], globals()['_released_md5s'] = used_keep, rel_keep
        # a hole in the screen's palette the start-up leaves: the same rule
        from nexclash import setupcheck
        of_keep = setupcheck.of_build
        try:
            setupcheck.of_build = lambda p: (['screen palette entry 24 is not written'], [])
            md5_ = hashlib.md5(b'sprites v2').hexdigest()
            nex_ = os.path.join(rd, 'setup_sprites.nex')
            open(nex_, 'wb').write(b'sprites v2')
            for rel_, word_ in (({}, 'FAIL'), ({'setup_sprites.nex': md5_}, 'WARN')):
                globals()['_released_md5s'] = lambda s, rel_=rel_: rel_
                got_ = _setup_row({'slug': 'zed'}, [nex_])
                want(got_ and got_[0] == word_ and 'entry 24' in got_[1], 'the start-up row: %r, want %s' % (got_, word_))
            setupcheck.of_build = lambda p: ([], ['the start is not followed'])
            want(_setup_row({'slug': 'zed'}, [nex_]) is None, 'the start-up row: a build with nothing wrong was named')
        finally:
            setupcheck.of_build, globals()['_released_md5s'] = of_keep, rel_keep
        # 128K paging: a write a Next takes otherwise is a FAIL for a new build, a warning for the released one
        row_keep, rel_keep = globals()['_is128'], globals()['_released_md5s']
        from nexclash import pagingrun, z80tonex
        run_keep, snap_keep = pagingrun.paging_run, z80tonex.Z80Snapshot
        try:
            globals()['_is128'] = lambda c: True
            pagingrun.paging_run = lambda *a_, **k_: ([('paging port 0x1nFD: planted', 0x13, 0x9000)], None)
            z80tonex.Z80Snapshot = lambda p: argparse.Namespace(pc=0x8000)
            code, out = go('precheck')
            want(code == 1 and 'PRECHECK FAIL 128K paging: ' in out and '0x1nFD' in out,
                 'a paging write the Next takes otherwise was not a FAIL: %s' % out[-900:])
            globals()['_released_md5s'] = lambda s: {'zed_sprites.nex': hashlib.md5(b'sprites').hexdigest(),
                                                     'zed.nex': hashlib.md5(b'plain').hexdigest()}
            code, out = go('precheck')
            want('PRECHECK WARN 128K paging: ' in out, 'the released 128K build was turned red: %s' % out[-900:])
        finally:
            globals()['_is128'], globals()['_released_md5s'] = row_keep, rel_keep
            pagingrun.paging_run, z80tonex.Z80Snapshot = run_keep, snap_keep
        # the divergence check runs here too, after the pace: a hook side effect fails the precheck, an unproven one warns; neither
        # writes the notes nor counts (la_corona_encantada: a passing precheck, then a counted attempt)
        from nexclash import divergence
        seen_div, keep_run = [], divergence.run

        def planted_div(verdict, cls):
            def run_(*a_, **k_):
                seen_div.append(a_[2])
                return {'verdict': verdict, 'divergences': [{'cls': cls, 'pass': 7, 'frame': 90, 'why': 'R differs', 'registers': ['R']}] if cls else [],
                        'ratio': 0.99, 'passes': 9, 'frames_o': 100, 'frames_c': 100, 'own': 0, 'recur': []}
            return run_
        fake_step = globals()['_b2_divergence']
        try:
            globals()['_b2_divergence'] = keep['_b2_divergence']
            for verdict, cls, code_w, line_w in (('FAULT', divergence.FAULT, 1, 'PRECHECK FAIL divergence: divergence: hook side effect at pass 7'),
                                                 ('PARK', 'unknown', 0, 'PRECHECK WARN divergence'), ('PASS', None, 0, 'PRECHECK PASS divergence')):
                divergence.run = planted_div(verdict, cls)
                shutil.rmtree(os.path.join(rd, 'pace'), ignore_errors=True)
                code, out = go('precheck')
                want(code == code_w and line_w in out and ('(check would count it)' in out) == (verdict == 'FAULT'),
                     'precheck, divergence %s: %s %s' % (verdict, code, out[-900:]))
            want(seen_div == [0x8123] * 3 and {k: v for k, v in load(rd).items() if k != 'precheck'} == before
                 and open(notes, encoding='utf-8').read() == text0, 'precheck\'s divergence step: %d run(s), or it touched the notes or RUN.json' % len(seen_div))
        finally:
            divergence.run, globals()['_b2_divergence'] = keep_run, fake_step
            shutil.rmtree(os.path.join(rd, 'pace'), ignore_errors=True)
        # a real game fault after a passing precheck still counts
        gate_then = lambda fault: {'B2': Stage('B2', lambda c: [Step(PRECHECK_STEP, fn=_b2_precheck_gate),
                                                                Step('planted', fn=lambda c2: fault)], text='Fake page\n')}
        code, out = go('check', '--timeout', '60', stages=gate_then(Fault('look fault, item d: reversed')))
        want(code == 1 and load(rd)['attempts'].get('B2') == 1 and '[counted: failed attempt 1' in out,
             'a game fault after a passing precheck was not counted: %s %s' % (code, out[:300]))
        save(rd, dict(load(rd), attempts={'B2': 0}, fails={}, parked=None))
        # no passing precheck of this build (the record's MD5s changed), or changed inputs: refused, not counted
        rec['outputs']['sprites']['md5'] = hashlib.md5(b'sprites v2').hexdigest()
        json.dump(rec, open(recp, 'w'))
        code, out = go('check', '--timeout', '60', stages=gate_then(Fault('never reached')))
        want(code == NOT_COUNTED and out.startswith('NOT COUNTED B2') and 'the build changed since' in out
             and load(rd)['attempts'].get('B2') == 0 and not load(rd)['fails'].get('B2'),
             'a check on a build no precheck passed was counted or not refused: %s %s' % (code, out[:300]))
        rec['outputs']['sprites']['md5'] = hashlib.md5(b'sprites').hexdigest()
        json.dump(rec, open(recp, 'w'))
        # the notes lines the look reads (Fable 13): a changed setting asks for a new precheck; other words, the moment lines do not
        gate = lambda: _b2_precheck_gate(context(rd, load(rd), None, 'B2'))
        want(gate() is None, 'the gate refused an unchanged build and notes: %r' % gate())
        for extra, stale in (('- Look moment 1: same room, every figure solid\n- Another line: words\n', None),
                             ('- See-through: yes: the original ORs its figures\n', 'see through'),
                             ('- Attribute squares: kept: the door is a tile row\n', 'attribute squares'),
                             ('- Figure colours: game: a colour byte per figure\n', 'figure colours'),
                             ('- Default 1: not covered: no figure plotter\n', 'mark overlay'),
                             ('- Figure outline: none: the figures never merge\n', 'figoutline'),
                             ('- Figure without outline: yellow kite: blue sky all round it\n', 'no outline'),
                             ('- Player colour: game ink 6, bright 1: the game paints him\n', 'playercolour'),
                             ('- Figure mask: walk frame all 0,0-3,3 hole: between the legs\n', 'figmask.overrides'),
                             ('- Game mask: walk: picture 0x9000, mask 0x9048, 24x24, cells, set: 0xE700 draws it\n', 'figmask.game mask lines')):
            open(notes, 'w', encoding='utf-8').write(text0 + extra)
            got = gate()
            want(got is None if stale is None else isinstance(got, NotCounted) and stale in got,
                 'the gate after a notes edit (%s): %r' % (extra.strip(), got))
        kinds = [look_settings('- Figure colours: %s: a colour byte per figure\n' % k, None) for k in ('game', 'by type')]
        want(kinds[0] != kinds[1], '`Figure colours` changed from game to by type and the settings are the same')
        words = [look_settings('- Figure outline: none: %s\n- Player colour: dark white %s\n' % (w, w), None) for w in
                 ('the figures never merge here', 'nothing they cross has their colour')]
        want(words[0] == words[1], 'reworded outline or player evidence counted as a change')
        # every reader the look hands the notes to is held; a planted one that is not is named
        want(look_unread() == [], 'the look reads the notes through %s: add it to _look_readers(), or the precheck misses a change there'
             % ', '.join(look_unread()))

        def planted_reader(text):
            return re.search('x', text)

        def planted_split(a_, text=None):
            return [ln for ln in text.splitlines()]

        def planted_pass(shots, notes_text=None):
            return planted_split(shots, text=notes_text or '')

        def planted_look(notes):
            bulkmode.no_sprite_route(notes)
            planted_reader(notes or '')
            return planted_pass([], notes)
        got = look_unread(planted_look, names=dict(planted_reader=planted_reader, planted_split=planted_split, planted_pass=planted_pass))
        want(got == ['runner.planted_reader', 'runner.planted_split'], 'readers the settings do not hold were not found: %s' % got)
        see = '- See-through: yes: %s\n'
        open(notes, 'w', encoding='utf-8').write(text0 + see % 'the original ORs its figures')
        r1 = load(rd)
        save(rd, dict(r1, precheck=dict(r1['precheck'], look=look_settings(open(notes, encoding='utf-8').read(), _bulk({'run': r1, 'rundir': rd})))))
        want(gate() is None, 'the gate refused the settings it recorded: %r' % gate())
        open(notes, 'w', encoding='utf-8').write(text0 + see % 'every figure is drawn with OR over the scenery')
        want(gate() is None, 'reworded evidence asked for a new precheck: %r' % gate())
        save(rd, r1)
        open(notes, 'w', encoding='utf-8').write(text0)
        old = {k: v for k, v in r1['precheck'].items() if k != 'look'}
        want('checks themselves changed' in (precheck_problem(dict(r1['precheck'], checks='checks 0'), old['md5s'], old['inputs'], None, checks_tag(True)) or ''),
             'a precheck by an earlier version of the checks was taken')
        now_ = checks_files()
        want(set(now_) == set(r1['precheck'].get('files') or {}) and not {f for f in now_ if 'z80tonex' in f} and '(a toolkit update: tools/bulkmode.py)' in (
            precheck_problem(dict(r1['precheck'], checks='checks 0', files=dict(now_, **{'tools/bulkmode.py': '0'})), old['md5s'], old['inputs'], None,
                             checks_tag(True)) or ''), 'a void precheck does not name the file that changed')
        want('kept no record' in (precheck_problem(old, old['md5s'], old['inputs'], look_settings(text0, None)) or ''),
             'a precheck that kept no look settings was taken')
        # precheck --verify (Fable 12): the counted check takes its pass; a changed key, or a verify that failed, runs it
        vd, count, key = os.path.join(rd, 'vrun', 'zed', 'verify'), os.path.join(rd, 'count'), {'k': 'K1', 'word': 'PASSED'}
        code_ = ('import os; open(%r, "a").write("x"); os.makedirs(%r, exist_ok=True); [open(os.path.join(%r, n), "wb").write(b) for n, b in '
                 '(("zed.nex", b"plain"), ("zed_sprites.nex", b"sprites"))]; print("SELFTEST %%s (run folder, reports and logs: " + %r + ")")'
                 % (count, vd, vd, os.path.join(rd, 'vrun')))
        shutil.copyfile(os.path.join(keep['ROOT'], 'tools', 'run_logged.py'), os.path.join(t, 'tools', 'run_logged.py'))
        globals()['_verify_key'] = lambda ctx: key['k']
        globals()['_quick_verify'] = lambda ctx, q: Step('verify', argv=['-c', code_ % (key.get(q) or key['word']), q], need=['SELFTEST PASSED'],
                                                         refuse=['no verify recipe'], reuse=lambda c: _verify_key(c))
        runs = lambda: len(open(count).read()) if os.path.exists(count) else 0
        # the verify run's own report: a build whose verify caught too few planted faults is said here, not after the check's runs
        os.makedirs(vd)
        few, clean_ = {'check': 'negative controls', 'status': 'pass', 'coverage': {'caught': ['a', 'b']}}, {'check': 'verify', 'status': 'pass'}
        json.dump({'checks': [few, clean_]}, open(os.path.join(vd, 'zed_checks.json'), 'w'))
        key['k'] = 'K0'
        c1, o1 = go('precheck', '--verify')
        want(c1 == 1 and 'PRECHECK FAIL planted faults: 2 negative control(s) count, 3 needed' in o1, 'precheck --verify passed a build with two planted faults caught: ' + o1[-400:])
        few['coverage']['caught'].append('c')
        json.dump({'checks': [few, clean_]}, open(os.path.join(vd, 'zed_checks.json'), 'w'))
        os.remove(count)
        key['k'] = 'K1'
        chk = {'B2': Stage('B2', lambda c: [_quick_verify(c, '20000'), Step('planted', fn=lambda c2: NotCounted('stop here'))], text='Fake page\n')}
        c1, o1 = go('precheck', '--verify')
        c2, o2 = go('check', '--timeout', '60', stages=chk)
        want(c1 == 0 and runs() == 2 and c2 == NOT_COUNTED and 'reused its last pass (precheck-verify.log)' in o2,
             'the counted check ran the verify a passing `precheck --verify` had run (%d runs): %s %s' % (runs(), o1[-200:], o2[-300:]))
        key['k'] = 'K2'
        go('check', '--timeout', '60', stages=chk)
        want(runs() == 3, 'a changed build took the precheck\'s verify (%d runs)' % runs())
        key.update(k='K3', word='FAILED')
        c1, o1 = go('precheck', '--verify')
        key['word'] = 'PASSED'
        go('check', '--timeout', '60', stages=chk)
        want(c1 == 1 and runs() == 5, 'a failed `precheck --verify` was taken as a pass (%d runs): %s' % (runs(), o1[-200:]))
        key.update({'k': 'K4', '2000': 'FAILED'})               # a fault only the short run shows (a planted fault's frames cut off)
        c1, o1 = go('precheck', '--verify')
        want(c1 == 1 and runs() == 6 and '--quick 2000' in o1, 'precheck --verify passed over a fault of the short run (%d runs): %s' % (runs(), o1[-200:]))
        globals().update({k: keep[k] for k in ('_verify_key', '_quick_verify')})
        save(rd, r1)
        pre = r1['precheck']
        want(precheck_problem(None, {'a.nex': '1'}, ('', None, '')).startswith('no precheck')
             and 'did not pass' in precheck_problem(dict(pre, result='FAIL'), pre['md5s'], pre['inputs'])
             and 'changed since' in precheck_problem(pre, pre['md5s'], ('SPACE', None, '0x8123'))
             and precheck_problem(pre, pre['md5s'], pre['inputs']) is None,
             'precheck_problem: no precheck / a failed one / changed inputs / the same build and inputs')
        # JNext unset where a step needs it (bulk, 128K): refused, not counted; precheck fails that step; 48K or set: no refusal
        fk['miss'] = bulkmode.EMU_UNSET + ' NEXCLASH_JNEXT_CARD (a NextZXOS card image) (docs/CHECKS.md), then run again'
        save(rd, dict(load(rd), snapshot=s128))
        code, out = go('check', '--timeout', '60', stages={'B2': Stage('B2', lambda c: [Step(JNEXT_STEP, fn=_b2_jnext_env),
                                                                                         Step('planted', fn=lambda c2: Fault('x'))])})
        want(code == NOT_COUNTED and 'NEXCLASH_JNEXT_CARD' in out and load(rd)['attempts'].get('B2') == 0,
             'JNext unset for a 128K bulk check was counted: %s %s' % (code, out[:300]))
        code, out = go('precheck')
        want(code == 1 and 'PRECHECK FAIL pace lines: ' in out and 'PRECHECK FAIL reach, JNext: not run' in go('precheck', '--anyway')[1]
             and load(rd)['precheck']['result'] == 'FAIL', 'precheck of a 128K game with JNext unset did not fail: %s %s' % (code, out[-400:]))
        ctx = dict(context(rd, load(rd), None, 'B2'))
        want(isinstance(_b2_jnext_env(ctx), NotCounted) and _b2_jnext_env(dict(ctx, run=dict(ctx['run'], snapshot=s48))) is None,
             'the JNext gate: 128K unset not refused, or a 48K game refused')
        fk['miss'] = None
        want(_b2_jnext_env(ctx) is None, 'the JNext gate refused with JNext set')
        save(rd, dict(load(rd), snapshot=s48))
        # a look whose moments reached no figure (A230): refused, not counted, asks for start keys; a real look fault counts
        ctx = dict(context(rd, load(rd), None, 'B2'), pace_worst=0.99)
        fk['shots'] = empty
        got = _b2_look_bulk(dict(ctx))
        want(isinstance(got, NotCounted) and 'look not reached' in got and 'Pace start' in got, 'A230: no figure reached: %r' % got)
        fk['shots'] = foreign
        want(isinstance(_b2_look_bulk(dict(ctx)), Fault), 'a foreign sprite colour is no longer a counted look fault')
        code, out = go('check', '--timeout', '60', stages={'B2': Stage('B2', lambda c: [Step('look', fn=lambda c2: _b2_look_bulk(
            dict(c2, pace_worst=0.99)))])})
        want(code == 1 and load(rd)['attempts'].get('B2') == 1, 'a real look fault was not counted: %s %s' % (code, out[:200]))
        save(rd, dict(load(rd), attempts={'B2': 0}, fails={}, parked=None))
        fk['shots'] = empty
        code, out = go('check', '--timeout', '60', stages={'B2': Stage('B2', lambda c: [Step('look', fn=lambda c2: _b2_look_bulk(
            dict(c2, pace_worst=0.99)))])})
        want(code == NOT_COUNTED and 'look not reached' in out and load(rd)['attempts'].get('B2') == 0,
             'A230: a look that reached no figure was counted: %s %s' % (code, out[:200]))
        code, out = go('precheck')
        want(code == 1 and 'PRECHECK FAIL look: look not reached' in out and '(check would not count it)' in out,
             'precheck did not report the look not reached: ' + out[-400:])
        fk['shots'] = good
        items = {k: [] for k, _ in bulkmode.LOOK_ITEMS}
        items['c'] = ['the sprite build showed no sprite at any moment']
        items2 = dict(items, f=['frame 300: after colours not in the original\'s palette'])
        want(bulkmode.not_reached(items) and bulkmode.not_reached(items2) is None and bulkmode.not_reached(
            {k: [] for k, _ in bulkmode.LOOK_ITEMS}) is None, 'not_reached: only no-figure faults are "not reached"')
        # the look's pace from the emulator meter that could not run (JNext unset): refused, not counted
        emu = os.path.join(rd, 'pace', 'emulator.json')
        os.makedirs(os.path.dirname(emu), exist_ok=True)
        json.dump({'ratio': None, 'why': bulkmode.EMU_UNSET + ' NEXCLASH_JNEXT'}, open(emu, 'w'))
        got = _b2_look_bulk(dict(ctx, pace_worst=None))
        json.dump({'ratio': None, 'why': 'the emulator meter: 0 updates'}, open(emu, 'w'))
        got2 = _b2_look_bulk(dict(ctx, pace_worst=None))
        json.dump({'ratio': None, 'why': bulkmode.EMU_NOT_STARTED + ': emulator lock x: still held by "1 h t y"'}, open(emu, 'w'))
        got3 = _b2_look_bulk(dict(ctx, pace_worst=None))
        want(isinstance(got, NotCounted) and isinstance(got2, Fault) and isinstance(got3, NotCounted), 'look pace: JNext unset or not started '
             'not refused, or a meter result not counted: %r %r %r' % (got, got2, got3))
        os.remove(emu)
        # an exception in the game's engine (international_match_day B1): refused, not counted; a check's FAIL verdict before it,
        # or an exception outside the engine, is not one
        eng = os.path.join(t, 'nexclash', 'zed.py')
        tb = ['Traceback (most recent call last):', '  File "%s", line 7, in negative_patches' % eng,
              '  File "%s", line 3, in pick' % os.path.join(t, 'nexclash', 'z80tonex.py'), 'ValueError: no free byte']
        want(engine_exception(tb, 'zed', t) == 'ValueError: no free byte (nexclash/zed.py:7)'
             and engine_exception(['FAIL zed verify: frame 9'] + tb, 'zed', t) is None
             and engine_exception([tb[0], tb[2], tb[3]], 'zed', t) is None and engine_exception(tb, 'yak', t) is None,
             'engine_exception: %r' % engine_exception(tb, 'zed', t))
        shutil.copyfile(os.path.join(keep['ROOT'], 'tools', 'run_logged.py'), os.path.join(t, 'tools', 'run_logged.py'))
        open(eng, 'w').write('def go():\n    raise ValueError("no free byte for the negative control")\n\n\ngo()\n')
        code, out = go('check', '--timeout', '30', stages={'B2': Stage('B2', lambda c: [Step('auto', argv=[eng])])})
        want(code == NOT_COUNTED and 'an exception in the game\'s engine' in out and 'nexclash/zed.py:2' in out
             and load(rd)['attempts'].get('B2') == 0, 'an engine exception was counted: %s %s' % (code, out[:300]))
        # emu_missing names what is unset
        os.environ['NEXCLASH_JNEXT'] = sys.executable
        os.environ.pop('NEXCLASH_JNEXT_CARD', None)
        m1 = keep_bm['emu_missing']()
        os.environ['NEXCLASH_JNEXT_CARD'] = s48
        m2 = keep_bm['emu_missing']()
        want(m1 and m1.startswith(bulkmode.EMU_UNSET) and 'NEXCLASH_JNEXT_CARD' in m1 and 'NEXCLASH_JNEXT (' not in m1 and m2 is None,
             'emu_missing: %r %r' % (m1, m2))
        # the JNext reach probe: passes counted per side, a pass before the last start key warned, a build that never runs it fails
        def meter(argv):
            o = argv[argv.index('-o') + 1]
            for tag, fs in (('original', range(10, 200, 2)), ('build', ())):
                os.makedirs(os.path.join(o, tag), exist_ok=True)
                off = 0 if tag == 'original' else 500
                open(os.path.join(o, tag, 'run.log'), 'w').write(''.join(
                    '[i] U u=%d F=%d C=%d [client]\n' % (i + 1, f + off, f * 1000) for i, f in enumerate(fs)))
        r = keep_bm['jnext_reach'](s48, os.path.join(rd, 'out', 'zed_sprites.nex'), '20-24:R', None, '0x66CB',
                                   os.path.join(rd, 'reach'), meter=meter)
        want(r['original']['passes'] == 95 and r['original']['before_start'] == 8 and r['build']['passes'] == 0
             and any('never ran 0x66CB' in p_ for p_ in r['problems']) and any('before the last start key' in w for w in r['warnings']),
             'jnext_reach: %r' % ({k: r.get(k) for k in ('original', 'build', 'problems', 'warnings')},))
    except Exception as e:      # noqa: BLE001
        import traceback
        bad.append('precheck: crashed: %r %s' % (e, traceback.format_exc()[-400:]))
    finally:
        globals().update(keep)
        for k, v in keep_bm.items():
            setattr(bulkmode, k, v)
        for k, v in env_keep.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        shutil.rmtree(t, ignore_errors=True)
        shutil.rmtree(rd, ignore_errors=True)
    return bad


def selfcheck_trials():
    """The trial checks as the stages run them (tools/trialchecks.py has the pure cases): planted files in a made-up
    checkout, no game data. Each check: a good case passes and a bad case fails. -> failures"""
    import shutil
    import tempfile
    bad = []

    def want(cond, what):
        if not cond:
            bad.append('trial checks: ' + what)
    saved_root = globals()['ROOT']
    t = tempfile.mkdtemp(prefix='runner_selfcheck_')
    try:
        for sub in ('games', 'docs/sites', 'docs/profiles', 'asm', 'run/survey', 'run/out', 'run/logs', 'verify/zed/verify'):
            os.makedirs(os.path.join(t, sub))
        globals()['ROOT'] = t
        ctx = {'slug': 'zed', 'rundir': os.path.join(t, 'run'), 'stage': 'B1', 'report': [],
               'run': {'path': 'contributor', 'game': 'zed', 'snapshot': os.path.join(t, 'none.z80'), 'rzx': os.path.join(t, 'p.rzx')}}

        def put(rel, text):
            os.makedirs(os.path.dirname(os.path.join(t, rel)), exist_ok=True)
            with open(os.path.join(t, rel), 'w', encoding='utf-8') as f:
                f.write(text if isinstance(text, str) else json.dumps(text))

        def hooks(start, n, label='hide_sprites', code=''):          # a hook block at start, n bytes; the profile carries its bytes
            put('asm/zed_hooks.asm', '        ORG 0x%04X\n%s:\n%s        DS %d, 0xC9\nblk_end:\n        SAVEBIN "zed_page.bin",0x%04X,blk_end-0x%04X\n'
                % (start, label, code, n, start, start))
            put('docs/profiles/zed.json', {'game': 'zed', 'hooks': {'source': 'asm/zed_hooks.asm', 'page': 'C9' * n, 'syms': {}}})
        put('run/survey/survey.json', {'machine': '48K', 'interrupt_modes': [{'im': 2, 'i': 0x39, 'count': 10}],
                                       'executed': [[0x9938, 0x9960]], 'routines': []})
        # (a) IM 2 vector: I=0x39 reads 0x39FF / 0x3A00
        hooks(0x3800, 0x248)
        want('0x39FF' in (_im2_vector(ctx) or ''), 'B1: a hook block over the IM 2 vector passed')
        hooks(0x3A10, 0x38)
        want(_im2_vector(ctx) is None, 'B1: a hook block above the IM 2 vector failed: %s' % _im2_vector(ctx))
        put('run/out/zed_report.txt', 'z.nex: 2000 frames\n            reads 2 ROM bytes held differently on the Next (data: the '
            'build\'s own, e.g. a vector, or a fault): 0x39FF, 0x3A00\n')
        want(_im2_vector(ctx) and _im2_vector(ctx, reports=False) is None, 'B1: the build report\'s vector reads, after the build only')
        put('run/survey/survey.json', {'machine': '48K', 'interrupt_modes': [{'im': 1, 'i': 0x3F, 'count': 10}], 'executed': [[0x9938, 0x9960]]})
        want(_im2_vector(ctx) is None, 'B1: IM 1 failed the IM 2 vector test')
        # (b) approved defaults
        put('docs/sites/zed.json', {'game': 'zed', 'sites': [{'name': 'plotter.entry', 'addr': '0x9938', 'bytes': '00'}]})
        notes = ('# Zed\n## Patch plan\n- Routine 0x9938: figure plotter. Evidence: 0x9938 LD (HL),A\n'
                 '- Routine 0xA000: attribute writer. Evidence: 0xA000 LD (HL),A\n- Approved: 2026-12-01, defaults\n' +
                 ''.join('- Default %d: met: the look pictures show it, frame 100\n' % n for n in (2, 3, 4)))
        put('games/zed.md', notes)
        want(_b2_defaults(ctx) is None and sum('MET' in l for l in ctx['report']) == 5, 'B2: every default met failed: %s' % ctx['report'])
        hooks(0x3A10, 0x38, label='blk')
        want((_b2_defaults(ctx) or '').startswith('Default 5'), 'B2: default 5 with no hide site or label passed')
        put('games/zed.md', notes + '- Default 5: met: blk turns the sprites off at each window, frame 410\n')
        want((_b2_defaults(ctx) or '').startswith('Default 5'), 'B2: default 5 met by the notes naming a label (T16 review)')
        hooks(0x3A10, 0x38, label='blk', code='        nextreg 0x15,0x00\n')
        want(_b2_defaults(ctx) is None, 'B2: default 5 met by a label whose code clears NR 0x15 bit 0 failed: %s' % ctx['report'][-1])
        hooks(0x3A10, 0x38, label='blk')
        put('games/zed.md', notes + '- Default 5: met: sprites_off turns the sprites off at each window\n')
        want((_b2_defaults(ctx) or '').startswith('Default 5'), 'B2: default 5 met by a label the build does not have')
        put('games/zed.md', notes + '- Default 5: not covered: the game has no menu, pause or message window\n')
        want(_b2_defaults(ctx) is None, 'B2: an unmet default named as not covered failed')
        # A0: a snapshot that is the recording's start state, with a clean dump given: differing code bytes need a notes line
        from skoolkit.snapshot import write_snapshot
        sys.path.insert(0, ROOT)
        from nexclash import rzx as rzxmod

        def z80(name, edits):
            ram = bytearray(0xC000)
            ram[0x8000 - 0x4000:0x8010 - 0x4000] = bytes(range(1, 17))
            for a_, v_ in edits.items():
                ram[a_ - 0x4000] = v_
            write_snapshot(os.path.join(t, name), list(ram), ['PC=32768', 'SP=65000'], [])
            return os.path.join(t, name)
        zc, zp = z80('clean.z80', {}), z80('patched.z80', {0x8004: 0, 0x8005: 0, 0x8006: 0, 0x9000: 7})
        rzxmod.write_rzx(os.path.join(t, 'rec.rzx'), [(open(zp, 'rb').read(), [(100, [])])])
        cx = dict(ctx, stage='A0', run={'snapshot': zp, 'rzx': os.path.join(t, 'rec.rzx'), 'clean': zc})
        with contextlib.redirect_stdout(io.StringIO()):
            d1 = _a0_rzx_code(cx, [[0x8000, 0x800F]])
            d2 = _a0_rzx_code(dict(cx, run=dict(cx['run'], snapshot=zc)), [[0x8000, 0x800F]])     # not the recording's start state
            d3 = _a0_rzx_code(dict(cx, run=dict(cx['run'], clean=None)), [[0x8000, 0x800F]])
        want(d1 and '3 code bytes' in d1 and '0x8004: 00 00 00 here, 05 06 07' in d1 and '0x9000' not in d1 and d2 is None and d3 is None,
             'A0 snapshot from a recording, code against the clean dump: %r %r %r' % (d1, d2, d3))
        # A0 recording proof (nexclash/recproof.py): a person's recording is kept only when it holds the file to process
        import random
        from nexclash import recproof
        rnd = random.Random(5)
        game = bytearray(0xC000)
        game[0x1B00:] = bytes(rnd.randrange(256) for _ in range(0xC000 - 0x1B00))
        other = bytearray(game)
        other[0x1B00:0xA000] = bytes(rnd.randrange(256) for _ in range(0xA000 - 0x1B00))     # another release: new code, same tail

        def snap(name, ram):
            write_snapshot(os.path.join(t, name), list(ram), ['PC=32768', 'SP=65000'], [])
            return os.path.join(t, name)

        def rec(name, z):
            rzxmod.write_rzx(os.path.join(t, name), [(open(z, 'rb').read(), [(100, [])])])
            return os.path.join(t, name)
        gf, gs, os_ = snap('game.z80', game), snap('game_rec.z80', game), snap('other_rec.z80', other)
        r_ok, r_bad = rec('game.rzx', gs), rec('other.rzx', os_)
        notes0 = open(os.path.join(t, 'games', 'zed.md'), encoding='utf-8').read()
        a0_notes = '# zed\n\n## Snapshot and start (0b)\n48K, PC 0x8000\n\n## Suitability and coverage (stage 0)\n- Decision: suitable\n'

        def a0ctx(rz, snapshot, clean, mode='bulk'):
            rd = tempfile.mkdtemp(dir=t)
            os.makedirs(os.path.join(rd, 'survey'))
            put('games/zed.md', a0_notes)
            return dict(ctx, stage='A0', rundir=rd, report=[], run={'path': 'contributor', 'game': 'zed', 'mode': mode, 'snapshot': snapshot,
                                                                     'rzx': rz, 'clean': clean, 'once': {'A0': [1, 2]}, 'pending': None})

        def argvs(cx):
            return [' '.join(s_.argv) for s_ in a0(cx) if s_.argv]

        def routed(cx):
            """the run went the machine route on the file to process, and the notes say why (the selftest's own detector)"""
            n_ = _notes(cx) or ''
            return (cx['run']['rzx'] is None and cx['run']['snapshot'] == gf and any('discover record ' + gf in v for v in argvs(cx))
                    and _a0_recording_note(cx) is None and DROP_KEY + ':' in (_notes(cx) or '') and PROOF_KEY + ':' not in n_ + (_notes(cx) or '')
                    and 'A0' not in cx['run'].get('once', {}))
        with contextlib.redirect_stdout(io.StringIO()):
            ck = a0ctx(r_ok, gs, gf)                                   # (1) the recording of the file to process is kept
            sv = any('nexclash.survey ' + gs + ' --rzx ' + r_ok in v for v in argvs(ck))
            k_note = _a0_recording_note(ck) is None and (PROOF_KEY + ': ') in (_notes(ck) or '')
            cd = a0ctx(r_bad, os_, gf)                                 # (2) another release's recording is dropped, the route switches
            a0(cd)
            d_ok = routed(cd) and os.path.isdir(os.path.join(cd['rundir'], 'survey.dropped'))
            cf = a0ctx(r_bad, os_, gf)                                 # (3) negative: a forged "proved" left in RUN.json is not trusted
            cf['run']['rzx_proof'] = {'ok': True, 'line': 'forged', 'key': ['stale']}
            a0(cf)
            f_ok = routed(cf)
            both = os.path.join(t, 'both.rzx')                         # (3a) its second part holds the file: used from there on
            rzxmod.write_rzx(both, [(open(z_, 'rb').read(), [(100, [])]) for z_ in (os_, gs)])
            cm = a0ctx(both, os_, gf)
            m_argv = argvs(cm)
            m_line = cm['run']['rzx_proof']['line']
            argvs(cm)
            m_ok = ((cm['run']['rzx'] or '').endswith('recording_part.rzx') and cm['run']['rzx_whole'] == both and rzxmod.frame_count(cm['run']['rzx']) == 1
                    and recproof.snapshot_ram(cm['run']['snapshot']) == recproof.snapshot_ram(gs) and 'segment 2 of 2' in m_line
                    and cm['run']['rzx_proof']['line'] == m_line
                    and any('nexclash.survey ' + cm['run']['snapshot'] + ' --rzx ' + cm['run']['rzx'] in v for v in m_argv))
            cw = a0ctx(r_bad, os_, gf)                                 # (3b) negative: the selftest's detector catches a wrongly kept one
            cw['run']['rzx_proof'] = {'ok': True, 'line': 'wrongly kept', 'key': None}
            real = _a0_recording
            globals()['_a0_recording'] = lambda c_: None               # a broken proof that keeps every recording
            try:
                w_caught = not routed(cw)
            finally:
                globals()['_a0_recording'] = real
            ed = bytearray(game)                                       # (4) bulk: chunks prove but the code the recording runs differs
            ed[0x4004:0x4007] = b'\x00\x00\x00'
            cc = a0ctx(rec('edited.rzx', snap('edited_rec.z80', ed)), os.path.join(t, 'edited_rec.z80'), gf)
            a0(cc)
            c_kept = cc['run']['rzx'] is not None
            c_msg = _a0_rzx_code(cc, [[0x8000, 0x800F]])
            c_ok = c_kept and c_msg and DROP_KEY in c_msg and routed(cc)
            cs_ = a0ctx(rec('edited2.rzx', os.path.join(t, 'edited_rec.z80')), os.path.join(t, 'edited_rec.z80'), gf, mode='single')
            s_msg = _a0_rzx_code(cs_, [[0x8000, 0x800F]])             # single mode: the `- Snapshot code:` line is asked, nothing dropped
            blank = a0ctx(r_ok, gs, gs)      # no start state named yet: proved, nothing to compare
            blank['run'].update(snapshot=None, rzx_proof=None)
            held_ = recproof.prove, globals()['_notes'], globals()['_a0_file']
            recproof.prove = lambda p, z: {'ok': True, 'segment': 0, 'frame': 0, 'parts': 1, 'line': 'held'}
            globals()['_notes'] = lambda ctx: ''
            globals()['_a0_file'] = lambda ctx: (gs, None, None)
            try:
                _a0_recording(blank)
            except KeyError as e:
                want(False, 'A0: a run with no snapshot crashed on the recording proof: %s' % e)
            finally:
                recproof.prove, globals()['_notes'], globals()['_a0_file'] = held_
            sub = a0ctx(r_ok, gs, os.path.join(t, 'Game (named).tzx'))  # (5) the named file is absent: a substitute in its folder
            s_why = _a0_recording(sub)
            put('games/zed.md', a0_notes + '- File to process: game.z80: the tzx is absent; 165/165 code chunks of this z80 in the recording\n')
            s_path, s_none, s_line = _a0_file(sub)
            put('games/zed.md', a0_notes + '- File to process: elsewhere.z80: 165 chunks match the recording\n')
            s_far = _a0_file(sub)[0]
        # another edition is dropped before the survey, once with the file the recording does hold named; a self-writing game is kept
        with contextlib.redirect_stdout(io.StringIO()):
            frames_, recproof.RUN_FRAMES = recproof.RUN_FRAMES, 120
            pl = os.path.join(t, 'planted')
            os.makedirs(pl)
            files = recproof.planted(pl)
            ce = a0ctx(files['rzx'], files['start'], files['edition'])
            e_steps = a0(ce)
            e_msg = e_steps[-1].fn(ce)
            e_ok = not [s_ for s_ in e_steps if s_.argv] and ce['run']['rzx'] is None
            es = a0ctx(files['rzx'], files['start'], files['edition'], mode='single')
            a0(es)
            e_ok = e_ok and es['run']['rzx'] is None                   # single mode: the same
            e_next = any('discover record ' in v for v in argvs(ce))   # the next check goes on, on the machine
            os.makedirs(os.path.join(pl, 'alone'))
            cn = a0ctx(files['rzx'], files['start'], shutil.copy(files['edition'], os.path.join(pl, 'alone')))
            n_msg = a0(cn)[-1].fn(cn)
            cg = a0ctx(files['rzx'], files['start'], files['fresh'])
            g_argv = argvs(cg)
            g_msg = _a0_rzx_code(cg, files['executed'], files['written'])
            cp_ = a0ctx(files['rzx_cheat'], files['cheat'], files['fresh'])
            a0(cp_)
            p_msg = _a0_rzx_code(cp_, files['executed'], files['written'])
            recproof.RUN_FRAMES = frames_
        want(e_ok and e_next and 'THE RECORDING PROVES ANOTHER FILE' in e_msg and 'fresh.z80' in e_msg and 'copy.z80' not in e_msg,
             'A0: another edition was not dropped before the survey, or the proved file beside it not named: %r' % e_msg)
        want('No other file beside it is proved' in n_msg and "game\'s own folder" in n_msg, 'A0: no proved file beside it: %r' % n_msg)
        want(any('nexclash.survey' in v for v in g_argv) and g_msg is None and cg['run']['rzx'] and any('run-time writes' in l for l in cg['report']),
             'A0: a recording was dropped for bytes the game writes itself: %r' % g_msg)
        want(p_msg and cp_['run']['rzx'] is None and '1 code bytes' in cp_['run']['rzx_dropped'][0]['why'],
             'A0: a POKE in code the game never writes was not caught: %r' % p_msg)
        want(sv and k_note and ck['run']['rzx'] == r_ok and ck['run']['rzx_proof']['ok'] and any(PROOF_KEY in l for l in ck['report']),
             'A0 recording proof: the recording of the file to process was not kept: %r' % ck['run'].get('rzx_proof'))
        want(d_ok and 'NOT proved' in cd['run']['rzx_dropped'][0]['why'], 'A0 recording proof: another release\'s recording was not dropped '
             'or the route did not switch: %r' % cd['run'])
        want(m_ok, 'A0 recording proof: a recording whose second part holds the file was not used from there: %r' % cm['run'])
        want(f_ok, 'A0 recording proof: a forged proof in RUN.json kept another release\'s recording')
        want(w_caught, 'A0 recording proof (negative): a wrongly kept recording was not caught by the check')
        want(c_ok and s_msg and 'Snapshot code' in s_msg and cs_['run']['rzx'], 'A0 recording proof: code differs in bulk: %r; single: %r' % (c_msg, s_msg))
        want(s_why and 'not in its folder' in s_why and 'game.z80' in s_why and s_path == gf and s_none is None and 'substitute game.z80' in s_line
             and s_far is None, 'A0 file to process: the substitute in the given folder: %r %r %r %r' % (s_why, s_path, s_line, s_far))
        put('games/zed.md', notes0)
        # B1 step 6: a verify FAILED passes B1 once RESUME.md names the mismatches; a failed ROM path check never does
        os.makedirs(os.path.join(t, 'run', 'out'), exist_ok=True)
        put('run/out/zed_report.txt', 'Plain     : zed.nex  boot OK\nVerify    : zed.rzx 2000 frames -> FAILED {}\nResult    : FAILED\n'
                                      'Checks    : COMPLETE: negative controls pass, rom_paths pass\n')
        m1 = _b1_mismatches(ctx)
        put('run/RESUME.md', '# zed\n- mismatch: register 16 at the figure hook, cause: the hook keeps DE (fix in B2)\n')
        with contextlib.redirect_stdout(io.StringIO()):
            m2 = _b1_mismatches(ctx)
        put('run/out/zed_report.txt', 'Result    : FAILED\nChecks    : FAILED: negative controls pass, rom_paths fail (tail read)\n')
        m3 = _b1_mismatches(ctx)
        os.remove(os.path.join(t, 'run', 'out', 'zed_report.txt'))
        os.remove(os.path.join(t, 'run', 'RESUME.md'))
        auto = [s_ for s_ in b1(dict(ctx, run={'snapshot': 'zed.z80', 'rzx': 'zed.rzx'}, preview=True)) if s_.argv and 'auto' in s_.argv]
        for d_ in ('ref/zed', 'docs/records'):
            os.makedirs(os.path.join(t, d_), exist_ok=True)
        put('ref/zed/one.tap', 'tape')
        put('docs/records/zed_tape.json', json.dumps({'inputs': {'tapes': [{'set': 'a', 'files': [
            {'name': 'one.tap', 'path': 'zed/one.tap', 'md5': _file_md5(os.path.join(t, 'ref', 'zed', 'one.tap'))}]}]}}))
        tape_run = dict(ctx, slug='zed_tape', run={'snapshot': os.path.join(t, 'ref', 'zed', 'zed.z80'), 'rzx': 'zed.rzx'}, preview=True)
        taped = next(s_ for s_ in b1(tape_run) if s_.argv and 'auto' in s_.argv).argv
        want('--tape' in taped and taped[taped.index('--tape') + 1].endswith('one.tap') and '--tape' not in auto[0].argv,
             'B1 build of a game made from its tape: %r' % (taped,))
        put('ref/zed/one.tap', 'another')
        want(_media_args(tape_run) == [], 'B1 build: a tape with another MD5 is taken')
        want(m1 and 'RESUME.md' in m1 and m2 is None and m3 and 'ROM path' in m3 and auto and auto[0].codes == (0, 1),
             'B1 verify FAILED with mismatches in RESUME.md: %r %r %r %r' % (m1, m2, m3, [a_.codes for a_ in auto]))
        # A168: the quick window stretches to the last first call of a code site (+margin), capped; never below the floor
        want(quick_frames({'a': 10228, 'b': 94}) == 10278 and quick_frames({'a': None}) == QUICK_FLOOR and
             quick_frames({'a': 10 ** 6}) == QUICK_CAP and quick_frames({'a': 100}) == QUICK_FLOOR and
             auto[0].argv[auto[0].argv.index('--quick') + 1] == str(QUICK_FLOOR), 'B1 quick window (A168)')
        # (c) negatives: counted only over a clean unbroken build
        negs = {'check': 'negative controls', 'status': 'pass', 'required': True, 'coverage': {'caught': ['a', 'b', 'c']}}
        rp = lambda st: {'check': 'rom_paths', 'status': st, 'required': True, 'coverage': {}}
        put('run/out/zed_checks.json', {'checks': [rp('pass'), negs]})
        want(_negatives(ctx, 3) is None and _negatives(ctx) is None, 'B1: three negatives over a clean build failed')
        put('run/out/zed_checks.json', {'checks': [rp('fail'), negs]})
        want(_negatives(ctx) is None and 'NEGATIVE CONTROLS: 3 caught, 0 counted' in ctx['report'][-1], 'B1: negatives counted over a failing build')
        ctx['stage'] = 'B2'
        put('run/logs/B2-a1-s7.log', 'SELFTEST PASSED (run folder, reports and logs: %s)\n' % os.path.join(t, 'verify'))
        put('verify/zed/verify/zed_checks.json', {'checks': [rp('incomplete'), negs]})
        want('0 negative control(s) count' in (_negatives(ctx, 3) or ''), 'B2: negatives counted over an incomplete verify')
        put('verify/zed/verify/zed_checks.json', {'checks': [rp('pass'), negs]})
        want(_negatives(ctx, 3) is None, 'B2: three negatives over a clean verify failed')
        # (d) the recording: inputs, rooms, the approved routines it never ran (a person's recording: keys not decoded)
        ctx['report'] = []
        want(_recording(ctx) is None and any('0xA000 (attribute writer)' in l for l in ctx['report'])
             and not any('0x9938' in l for l in ctx['report']), 'recording: the routine that never ran is not named: %s' % ctx['report'])
        put('run/survey/survey.json', {'machine': '48K', 'executed': [[0x9938, 0x9960], [0xA000, 0xA010]]})
        ctx['report'] = []
        _recording(ctx)
        want(any('none (each' in l for l in ctx['report']), 'recording: every routine ran, yet one is named: %s' % ctx['report'])
    except Exception as e:      # noqa: BLE001
        bad.append('trial checks crashed: %r' % e)
    finally:
        globals()['ROOT'] = saved_root
        shutil.rmtree(t, ignore_errors=True)
    return bad


def selfcheck_user():
    """What the user is told: the where line, the cost estimate, what else a conversion adds, the progress line while a
    check waits, the hand-in's coverage. Planted inputs, no game data. -> failures."""
    import shutil
    import tempfile
    bad = []

    def want(cond, what):
        if not cond:
            bad.append(what)
    # (c) one line at every stage: where we are, what is next, what is needed from the user
    for st in STAGE_WHAT:
        for res in list(NEXT_BY) + ['DONE?']:
            w = where_line({'stage': st, 'path': 'contributor', 'parked': None}, res)
            want(w.startswith('WHERE: stage %s (' % st) and 'NEXT: ' in w and 'FROM THE USER: ' in w and '\n' not in w, 'where line: ' + w)
    want('the answer to the question above' in where_line({'stage': 'A1'}, 'NEEDS HUMAN'), 'where line: a question without the user part')
    want('design question' in where_line({'stage': 'A1'}, 'FAIL') and 'NEXT: stop' in where_line({'stage': 'B1', 'parked': 'x'}, 'FAIL'),
         'where line: stage need or park')
    bw = {st: where_line({'stage': st, 'mode': 'bulk', 'path': 'contributor'}, 'NEXT') for st in ('A0', 'A1', 'B1', 'B2', 'B3')}
    want(all('FROM THE USER: nothing' in bw[s] for s in ('A0', 'A1', 'B1', 'B2')) and 'own look' in bw['B3'] and 'answer to the question' in where_line(
        {'stage': 'A1', 'mode': 'bulk'}, 'NEEDS HUMAN') and 'unpark' in where_line({'stage': 'A1', 'mode': 'bulk', 'parked': 'x'}, 'PASS')
         and 'a look at' in where_line({'stage': 'B2', 'mode': 'single'}, 'NEXT'), 'where line in bulk mode: %r' % bw)
    want('zips' in where_line({'stage': 'DONE', 'path': 'contributor'}, 'DONE') and where_line(
        {'stage': 'DONE', 'path': 'maintainer'}, 'DONE').endswith('FROM THE USER: nothing.'), 'where line at DONE')
    # (a) the cost estimate: a number only from enough recorded games, always with caveats; the real data does not crash it
    rows = [{'game': 'g%d' % i, 'hours': h, 'calls': c} for i, (h, c) in enumerate(((1, 10), (2, 20), (3, 30), (4, 40), (10, 100)))]
    want(cost_lines(rows[:4])[0].startswith('COST ESTIMATE: not enough data (4 '), 'cost lines with 4 games: %s' % cost_lines(rows[:4]))
    cl = cost_lines(rows + [{'game': 'g0', 'hours': None, 'calls': 5}])
    want(len(cl) == 2 and 'from 5 recorded' in cl[0] and 'about 3 hours' in cl[0] and '2 to 4' in cl[0] and 'most 10' in cl[0]
         and 'about 30 tool calls' in cl[0] and 'not a price' in cl[1], 'cost lines: %s' % cl)
    want(cost_lines()[0].startswith('COST ESTIMATE'), 'cost lines on the recorded data')
    # (b) beyond clash: every document exists; no clash measured never ends a conversion by itself
    want(all(os.path.isfile(os.path.join(ROOT, e[1])) for e in EXTRAS), 'an EXTRAS document is missing')
    want('never ends' in extras_lines('NONE')[-1] and 'never ends' not in ' '.join(extras_lines('CLEAR')), 'extras lines and clash')
    saved_notes = globals()['_notes']
    tmp = tempfile.mkdtemp(prefix='runner_selfcheck_')
    try:
        os.makedirs(os.path.join(tmp, 'survey'))
        open(os.path.join(tmp, 'survey', 'survey.md'), 'w').write('- GATE: OK\n')
        for word, has in (('NONE', True), ('CLEAR', False)):
            json.dump({'mode': 'full', 'clash': {'word': word}}, open(os.path.join(tmp, 'survey', 'survey.json'), 'w'))
            globals()['_notes'] = lambda ctx: '- Decision: not suitable: no clash\n'
            try:
                _a0_verdict({'slug': 'zed', 'rundir': tmp, 'run': {'rzx': 'x'}})
                why = ''
            except Need as e:
                why = str(e)
            want(why.startswith('Decision: not suitable') and ('not a reason by itself' in why) == has, 'A0 not suitable, clash %s: %s' % (word, why))
            want('this line is stale: rewrite the `- Decision:` line in games/zed.md' in why, 'a stale not-suitable line: ' + why)
            saved_bulk = globals()['_bulk']             # bulk, `Conversion adds` answers the no-clash question: a notes fix
            globals()['_bulk'] = lambda ctx: {'keys': {'Conversion adds': 'SD save, pause menu, speed option'}}
            try:
                got = _a0_verdict({'slug': 'zed', 'rundir': tmp, 'run': {'rzx': 'x'}})
            except Need as e:
                got = 'NEED ' + str(e)
            finally:
                globals()['_bulk'] = saved_bulk
            want('rewrite the `- Decision:` line' in (got or '') and 'SD save, pause menu' in got and not got.startswith('NEED'),
                 'conversion adds, clash %s (any game is improved): %r' % (word, got))
            globals()['_bulk'] = lambda ctx: {'keys': {'Effects': 'left as the original'}}   # negative: no `Conversion adds` line
            try:
                got = _a0_verdict({'slug': 'zed', 'rundir': tmp, 'run': {'rzx': 'x'}})
            except Need as e:
                got = 'NEED ' + str(e)
            finally:
                globals()['_bulk'] = saved_bulk
            want((got or '').startswith('NEED Decision: not suitable'), 'bulk without Conversion adds, clash %s, did not stop: %r' % (word, got))
        # (e) the hand-in's coverage: who played, frames, rooms, what was never seen; journaled once per change
        json.dump({'frames': 1234, 'clash': {'word': 'NONE'}}, open(os.path.join(tmp, 'survey', 'survey.json'), 'w'))
        json.dump({'sites': [{'site': 0xA08C, 'target': 0xAB3B, 'level': 'none'}, {'site': 0xA100, 'target': 0xAB3B, 'level': 'machine-played'}]},
                  open(os.path.join(tmp, 'survey', OPEN_FILE), 'w'))
        os.makedirs(os.path.join(tmp, 'discover'))
        json.dump({'rooms_seen': 3}, open(os.path.join(tmp, 'discover', 'machine.discover.json'), 'w'))
        globals()['_notes'] = lambda ctx: ('- Gameplay reached: yes, the first room\n- Open call 0xA08C -> 0xAB3B: none. Text. '
                                           'Disposition: fallback: the original look is drawn there\n')
        cx = {'slug': 'zed', 'rundir': tmp, 'run': {'game': 'zed', 'stage': 'B3', 'attempts': {}}, 'stage': 'B3'}
        cv = '\n'.join(coverage_lines(cx))
        want('machine only' in cv and 'frames surveyed: 1234' in cv and 'rooms seen: 3 ' in cv and 'yes, the first room' in cv
             and '0xA08C -> 0xAB3B (fallback)' in cv and '0xA100' not in cv and 'never seen at all' in cv, 'coverage, machine: ' + cv)
        cv = '\n'.join(coverage_lines(dict(cx, run=dict(cx['run'], rzx='r.rzx'))))
        want('a person' in cv and 'rooms seen: not counted' in cv, 'coverage, person: ' + cv)
        cv = '\n'.join(coverage_lines(dict(cx, run=dict(cx['run'], rzx=_machine_rzx(cx)))))   # field test: both trials read "a person"
        want('machine only' in cv and 'rooms seen: 3 ' in cv, 'coverage, the machine recording B1 keeps as `rzx`: ' + cv)
        # field test: the runner runs as a script (tools/ on its path, not the toolkit): pace said "No module named 'nexclash'"
        # and look stopped the check with a traceback
        os.makedirs(os.path.join(tmp, 'out'))
        open(os.path.join(tmp, 'out', 'g.nex'), 'wb').write(b'\0' * 64)
        code = ('import os, sys\nsys.path[:] = [%r] + [p for p in sys.path[1:] if p and os.path.normcase(os.path.abspath(p)) != %r]\n'
                'import runner\nc = {"slug": "zed_no_game", "rundir": %r, "run": {"snapshot": %r, "rzx": %r}}\nrunner._b2_pace(c)\n'
                'try:\n    runner._b2_look(c)\nexcept runner.Need as e:\n    print("NEED", e)\n'
                % (os.path.join(ROOT, 'tools'), os.path.normcase(ROOT), tmp, os.path.join(tmp, 'g.z80'), os.path.join(tmp, 'g.rzx')))
        pr = subprocess.run([sys.executable, '-c', code], cwd=tmp, capture_output=True, text=True, timeout=300)
        want('Pace: not measured' in pr.stdout and 'No module named' not in pr.stdout + pr.stderr and 'NEED look: only the before' in pr.stdout,
             'pace / look as a script: %s %s' % (pr.stdout[-300:], pr.stderr[-300:]))
        want(_coverage(dict(cx, preview=True)) is None and not os.path.exists(os.path.join(tmp, 'journal.jsonl')), 'coverage journaled on a preview')
        _coverage(cx)
        _coverage(cx)
        js_ = [json.loads(l) for l in open(os.path.join(tmp, 'journal.jsonl'), encoding='utf-8')]
        want(len(js_) == 1 and js_[0]['command'] == 'coverage' and any('frames surveyed' in l for l in js_[0]['tail']), 'coverage journal: %s' % js_)
        want(any(s_.fn is _coverage for s_ in b3(dict(cx, preview=True, run=dict(cx['run'], path='maintainer'))))
             and any(s_.show == COVERAGE_STEP for s_ in b3_show(cx)), 'B3 has no coverage step')
        # (d) a waiting check prints a progress line at least every PROGRESS_EVERY seconds, flushed, also into a file
        saved_every = globals()['PROGRESS_EVERY']
        globals()['PROGRESS_EVERY'] = 0.5
        try:
            log = os.path.join(tmp, 'logs', 'F1-a1-s0.log')
            out_file = os.path.join(tmp, 'out.txt')
            go = os.path.join(tmp, 'go')                  # the child ends when told to (at most 300 s), not after a fixed time
            st_ = Step('sleep', argv=['-c', 'import os, sys, time\nprint("frame 1 of 1000", flush=True)\nt = time.time()\n'
                                      'while not os.path.exists(sys.argv[1]) and time.time() - t < 300:\n    time.sleep(0.05)', go])
            rn = {'stage': 'F1'}
            with open(out_file, 'w') as fo, contextlib.redirect_stdout(fo):
                save(tmp, rn)
                for _ in range(60):                       # a loaded machine starts the child late: wait for its first line
                    r1 = run_step(st_, {'stage': 'F1', 'rundir': tmp}, log, rn, 0, 1.6)
                    if r1[0] != 'running' or os.path.exists(log) and 'frame 1 of' in open(log, encoding='utf-8', errors='replace').read():
                        break
                r1 = run_step(st_, {'stage': 'F1', 'rundir': tmp}, log, rn, 0, 1.6) if r1[0] == 'running' else r1
                seen = open(out_file).read()
                open(go, 'w').close()
                r2 = run_step(st_, {'stage': 'F1', 'rundir': tmp}, log, rn, 0, 60)
            want(r1[0] == 'running' and r2[0] == 'ok', 'progress: step results %s %s' % (r1[0], r2[0]))
            want(seen.count('F1 step 1 still running: elapsed') >= 2, 'progress lines not in the output file while waiting: %r' % seen)
        finally:
            globals()['PROGRESS_EVERY'] = saved_every
        # T13: status and stop print the where line; next counts the lesson cards left; init recognises a converted game
        want('NEXT: a fresh session' in where_line({'stage': 'B1'}, 'STOPPED') and where_line({'stage': 'B1'}, 'STATUS').startswith('WHERE: stage B1'),
             'where line: stop or status text missing')
        rows13 = [dict(id='l%d' % i, kind='method', claim='c%d' % i, stage=['B1'], level='demonstrated') for i in range(9)]
        want(len(stage_lessons('B1', {}, rows13)) == 6 and len(stage_lessons('B1', {}, rows13, None)) == 9, 'lessons: top and the full list differ wrongly')
        saved13 = globals()['ROOT']
        t13 = tempfile.mkdtemp(prefix='runner_t13_')
        try:
            os.makedirs(os.path.join(t13, 'docs', 'records'))
            snap13 = os.path.join(t13, 'g.z80')
            open(snap13, 'wb').write(b'planted snapshot')
            other13 = os.path.join(t13, 'h.z80')
            open(other13, 'wb').write(b'another snapshot')
            import hashlib
            json.dump({'name': 'zed', 'inputs': {'snapshot': {'md5': hashlib.md5(b'planted snapshot').hexdigest()}}},
                      open(os.path.join(t13, 'docs', 'records', 'zed.json'), 'w'))
            globals()['ROOT'] = t13
            globals()['_notes'] = saved_notes
            want(_converted_game(snap13) == 'zed' and _converted_game(other13) is None and _converted_game(os.path.join(t13, 'none.z80')) is None,
                 'init: a converted snapshot is not recognised by its MD5 (or an unknown one is)')
            run13 = tempfile.mkdtemp(prefix='runner_t13r_')
            ns13 = argparse.Namespace(dir=run13, slug=None, snapshot=snap13, rzx=None, name=None, path='contributor',
                                      start=None, assistant=None, model=None)
            buf13 = io.StringIO()
            with contextlib.redirect_stdout(buf13):
                code13 = cmd_init(ns13, STAGES)
            want(code13 == 2 and 'patch %s' % shown(snap13) in buf13.getvalue() and not os.path.exists(os.path.join(run13, 'RUN.json')),
                 'init: a converted game was not stopped with the patch command: ' + buf13.getvalue())
            ns13.snapshot = other13
            with contextlib.redirect_stdout(io.StringIO()):
                code13 = cmd_init(ns13, STAGES)
            want(code13 == 0 and os.path.exists(os.path.join(run13, 'RUN.json')), 'init: an unknown snapshot was refused')
            got13 = []                                   # a game already on the branch: refused, unless a maintainer adopts it
            for k13, (path13, start13, adopt13) in enumerate((('maintainer', 'B1', False), ('maintainer', 'B1', True),
                                                             ('contributor', 'B1', True), ('maintainer', None, True))):
                ns = argparse.Namespace(dir=os.path.join(run13, 'a%d' % k13), slug='zed', snapshot=None, rzx=None, name=None,
                                        path=path13, start=start13, assistant=None, model=None, adopt=adopt13)
                with contextlib.redirect_stdout(io.StringIO()):
                    got13.append(cmd_init(ns, STAGES))
            want(got13 == [2, 0, 2, 2] and (load(os.path.join(run13, 'a1')) or {}).get('adopted') is True,
                 'init --adopt: a taken game on the maintainer path: %r' % got13)
        finally:
            globals()['ROOT'] = saved13
            shutil.rmtree(t13, ignore_errors=True)
            shutil.rmtree(run13, ignore_errors=True)
    except Exception as e:
        bad.append('user lines selfcheck crashed: %r' % e)
    finally:
        globals()['_notes'] = saved_notes
        shutil.rmtree(tmp, ignore_errors=True)
    return bad


def b3_show(ctx):
    """The contributor B3 steps as `next` lists them (selfcheck; the inputs are planted)."""
    run = dict(ctx['run'], path='contributor', snapshot='g.z80', rzx='g.rzx')
    try:
        return b3(dict(ctx, preview=True, run=run))
    except Need:
        return []


def selfcheck_first_steps():
    """What a newcomer meets first: printed commands that work when copied (a folder with a space), the copy of the toolkit a run belongs to,
    alpha or beta, the emulator it will need, what B2 and B3 tell a contributor, a step that was ended from outside. -> failures."""
    import shlex
    import shutil
    import tempfile
    from unittest import mock
    import marks
    bad = []

    def want(cond, what):
        if not cond:
            bad.append(what)

    def go(folder, *argv, **kw):
        with contextlib.redirect_stdout(io.StringIO()) as o:
            code = main(['-d', folder] + list(argv), **kw)
        return code, o.getvalue()

    def copied(text, start):
        """The command behind `start` in the text, split as a shell does."""
        return next((shlex.split(l[len(start):].split('   ')[0]) for l in text.splitlines() if l.startswith(start)), [])
    bare = {'PATH': '', 'NEXCLASH_JNEXT': '', 'NEXCLASH_JNEXT_CARD': '', 'NEXCLASH_OVERSPEC': ''}
    t = tempfile.mkdtemp(prefix='runner_selfcheck_')
    try:
        rd = os.path.join(t, 'John Smith', 'my games')
        code, text = go(rd, 'init', 'zedfirst')
        argv = copied(text, 'Next: ')
        want(code == 0 and argv[:1] == ['python'], 'init prints no command that goes on: %s' % text)
        got = subprocess.run([sys.executable] + argv[1:], cwd=ROOT, capture_output=True, text=True, encoding='utf-8', errors='replace')
        want(got.returncode == 0 and 'Stage A0 of game zedfirst' in got.stdout, 'the printed `Next:` line, run as it is copied: %s' % (got.stdout + got.stderr)[-400:])
        for form, rest in (('unpark', unpark_text({}, rd)), ('watch', _wait_advice(rd, 9)), ('stop', go(rd, 'next')[1])):
            want(command(rd, form) in rest, 'the %s command is not printed in a form that can be copied' % form)
        code, text = go(os.path.join(t, 'nowhere'), 'next')
        want(code == 2 and os.path.join(t, 'nowhere') in text, 'no RUN.json: the folder that was looked in is not named: ' + text)
        # alpha or beta: said once, and the way to an alpha is open until the first check
        text = go(os.path.join(t, 'g'), 'init', 'zedfirst')[1]
        want('EXPERIMENTAL' in text and command(os.path.join(t, 'g'), 'grade alpha') in text, 'init without --grade does not offer the alpha: ' + text)
        want('grade alpha' not in go(os.path.join(t, 'g2'), 'init', 'zedfirst', '--grade', 'beta')[1], 'init --grade beta asks again')
        run = load(rd)
        save(rd, dict(run, once={'A0': [1]}))
        want(go(rd, 'grade', 'alpha')[0] == 2 and not _is_alpha(load(rd)), 'a beta run that has begun was made an alpha')
        # a game that has notes already (an alpha's, a beta's that lacks sections): what is missing comes at once, no line goes
        with open(TEMPLATE, encoding='utf-8') as f:
            heads = _heads(f.read())
        note = os.path.join(t, 'zedfirst.md')
        ours = ['- Pace start: SPACE', '- Pace keys: O, P', 'two lines of the', 'alpha\'s own words']
        alphas = '# Zed (48K, a maze game)\n\n## Facts\n%s\n\n## Patch plan\n- Approved: %%s\n\n## Not tested\n- sound\n' % '\n'.join(ours)
        betas = '# Zed (48K, a maze game)\n\n## Snapshot and start (0b)\nthe title\n\n## Patch plan (STANDARD 4-5)\n- Chosen: none: a reason\n- Approved: 2026-12-01, defaults\n'
        with mock.patch.dict(globals(), _notes_file=lambda ctx: note):
            for way, (text, kept) in {'init': (alphas % '<YYYY-MM-DD, the answer>', ours), 'grade': (alphas % '2026-12-31, green is fine', ours + ['2026-12-31, green is fine']),
                                      'next': (betas, betas.split('\n')), 'check': (alphas % '2026-12-31, yes', ours)}.items():
                rn = os.path.join(t, 'notes_' + way)
                if way != 'init':
                    if os.path.exists(note):
                        os.remove(note)
                    go(rn, 'init', 'zedfirst', '--grade', 'alpha' if way == 'grade' else 'beta')
                open(note, 'w', encoding='utf-8').write(text)
                if way == 'check':
                    ctx = {'slug': 'zedfirst'}
                    _a0_template(ctx)
                    said = '\n'.join(ctx.get('report', []))
                else:
                    said = go(rn, *{'init': ('init', 'zedfirst'), 'grade': ('grade', 'beta'), 'next': ('next',)}[way])[1]
                with open(note, encoding='utf-8') as f:
                    new = f.read()
                want('is there already' in said and all(x in said for x in ('Lessons', 'Technique use', 'Suitability and coverage')), '%s does not say what the notes lacked: %s' % (way, said[:500]))
                want(not set(heads) - set(_heads(new)) and all(x in new.split('\n') or x in new and x[:2] == '20' for x in kept), '%s: sections or lines are missing: %s' % (way, new))
                want(way == 'next' or not _note_line(new, 'Approved'), '%s: the answer to the alpha\'s question passes as the beta\'s' % way)
                want(extend_notes({'slug': 'zedfirst'})[1] is False, '%s: the notes are added to twice' % way)
        # notes that are left to fill: no word of a failure, and the exit code explained
        def unfilled(ctx):
            return 'missing facts'
        unfilled.notes = True
        rn = os.path.join(t, 'fill')
        fill = {'F1': Stage('F1', lambda c: [Step('x', fn=unfilled)], text='page of F1\n')}
        go(rn, 'init', 'zedfirst', stages=fill)
        code, text = go(rn, 'check', stages=fill)
        want(code == 1 and text.startswith('NOTES TO FILL F1') and 'exit 1' in text and 'fill in the notes' in text and 'failing line' not in text, 'notes to fill: ' + text)
        # nobody knows the keys: they are asked for, and tried before they are believed
        from nexclash.formats import made_z80
        snap, rn = os.path.join(t, 'keys.z80'), os.path.join(t, 'keys')       # waits for SPACE, then draws the row of SPACE: M and SYM change it, O does not
        open(snap, 'wb').write(made_z80(bytes((0xF3, 0x01, 0xFE, 0x7F, 0xED, 0x78, 0x1F, 0x38, 0xF8, 0xED, 0x78, 0xE6, 0x1F, 0x32, 0, 0x40, 0x18, 0xF7))))
        os.makedirs(os.path.join(rn, 'discover'))
        ctx = {'slug': 'zedfirst', 'rundir': rn, 'run': {'snapshot': snap}}
        facts = '# Zed (48K, a game)\n\n## Facts\n- Pace start: %s\n- Pace keys: %s\n'
        with mock.patch.dict(globals(), _notes_file=lambda c: note), contextlib.redirect_stdout(io.StringIO()):
            for start, moved, ask in (('none detected', 'Q A (read by the code; no effect seen yet)', True), ('S', 'Q A', False)):
                json.dump({'start': start, 'inputs': moved}, open(os.path.join(rn, 'discover', 'machine.discover.json'), 'w'))
                open(note, 'w', encoding='utf-8').write(facts % ('<keys from there into play>', '<keys of play>'))
                want(('ASK THE USER' in _alpha_facts(ctx)) == ask, 'keys nobody knows: %s' % _alpha_facts(ctx))
                want('ASK THE USER' not in _alpha_facts(dict(ctx, run=dict(ctx['run'], keys='Q A'))), 'the user gave the keys and is asked again')
            for start, keys, ok in (('SPACE', 'M, SYM, O', True), ('ENTER', 'M, SYM, O', False), ('SPACE', 'O, P, M', False), ('SPACE', 'M', True), ('SPACE then GO', 'M', False)):
                open(note, 'w', encoding='utf-8').write(facts % (start, keys))
                why = _alpha_keys(ctx)
                want((why is None) == ok, 'the keys %s after %s: %s' % (keys, start, why))
                want('GO' in start or _alpha_keys(dict(ctx, run=dict(ctx['run'], keys='M'))) is None, 'the user\'s own keys stop the run')
        # the emulator: said when the run begins
        big = os.path.join(t, 'big.sna')
        open(big, 'wb').write(bytes(131103))
        with mock.patch.dict(os.environ, bare):
            code, text = go(os.path.join(t, 'g'), 'grade', 'alpha')
            want(code == 0 and _is_alpha(load(os.path.join(t, 'g'))) and 'EMULATOR: needed before the last stage' in text and 'github.com/jattree/overspec' in text,
                 'an alpha does not say which emulator it will need: ' + text)
            want('EMULATOR: ' in go(os.path.join(t, 'g3'), 'init', 'zedfirst', '--grade', 'alpha')[1], 'init --grade alpha says nothing of the emulator')
            want(any('128K' in x and 'JNext only' in x for x in emulator_lines({'snapshot': big})), 'a 128K game does not say that its speed needs JNext')
        with mock.patch.object(bulkmode, 'emu_missing', lambda: None):
            want(emulator_lines({'snapshot': big}) == [] == emulator_lines({'grade': 'alpha'}), 'an emulator that is set up is asked for')
        # the copy of the toolkit a run was begun with
        old, new = os.path.join(t, 'toolkit old'), os.path.join(t, 'toolkit new')
        for top in (old, new):
            for f in ('tools/runner.py', 'nexclash/engines.py', 'nexclash/detectors.py') + (('games/zedfirst.md', 'nexclash/zedfirst.py') if top == old else ()):
                os.makedirs(os.path.dirname(os.path.join(top, f)), exist_ok=True)
                open(os.path.join(top, f), 'w').write("ENGINES = ['zedfirst']\n" if top == old else '')
        stages = {'F1': Stage('F1', lambda c: [Step('x', fn=lambda c2: None)], text='page of F1\n')}
        rd = os.path.join(t, 'run')
        with mock.patch.dict(globals(), ROOT=old):
            go(rd, 'init', 'zedother', stages=stages)
            run = dict(load(rd), game='zedfirst')
            save(rd, run)
            want(go(rd, 'next', stages=stages)[0] == 0 and run['toolkit']['folder'] == os.path.realpath(old), 'a run in its own copy of the toolkit')
        with mock.patch.dict(globals(), ROOT=new):
            for cmd in ('next', 'check'):
                code, text = go(rd, cmd, stages=stages)
                want(code == 2 and 'cd ' + shown(os.path.realpath(old)) in text and 'page of' not in text and load(rd)['stage'] == 'F1',
                     '%s in another copy of the toolkit went on: %s' % (cmd, text))
            code, text = go(rd, 'move', stages=stages)
            want(code == 2 and all(f in text for f in ('games/zedfirst.md', 'nexclash/zedfirst.py', 'nexclash/engines.py')),
                 'move without the game\'s files: %s' % text)
            for f in ('games/zedfirst.md', 'nexclash/zedfirst.py', 'nexclash/engines.py'):
                os.makedirs(os.path.dirname(os.path.join(new, f)), exist_ok=True)
                shutil.copyfile(os.path.join(old, f), os.path.join(new, f))
            want(go(rd, 'move', stages=stages)[0] == 0 and go(rd, 'next', stages=stages)[0] == 0, 'move with the game\'s files there')
        with mock.patch.dict(globals(), ROOT=old):
            want(go(rd, 'next', stages=stages)[0] == 2, 'the old copy goes on after the move')
            shutil.rmtree(new)
            want(go(rd, 'next', stages=stages)[0] == 0, 'a copy that was renamed (the named one is gone, the notes are here) is refused')
        # a step ended from outside: how long the next call must be
        log = os.path.join(rd, 'logs', 'F1-a1-s0.log')
        os.makedirs(os.path.dirname(log), exist_ok=True)
        open(log, 'w').write('survey: frame 15000 of 15000\n')
        json.dump({'state': 'running', 'started': time.time() - 1200}, open(log + '.status.json', 'w'))
        want(' 0m left' not in _progress(log) and 'no count' in _progress(log), 'progress after the last frame: ' + _progress(log))
        slow = {'F1': Stage('F1', lambda c: [Step('x', argv=['-c', 'pass'])], text='page of F1\n')}
        save(rd, dict(load(rd), pending={'stage': 'F1', 'step': 0, 'log': log, 'pid': 2 ** 22 + 1, 'ran': 700}))
        with mock.patch.dict(globals(), ROOT=old, _alive=lambda pid: False):
            code, text = go(rd, 'check', stages=slow)
        m = re.search(r'check --timeout (\d+)', text)
        want(code == 124 and text.startswith('KILLED') and m and int(m.group(1)) > 1200 and re.search(r'after (19|20) min', text), 'a step ended after 20 minutes: ' + text)
        # what B2 and the hand-in say to a contributor, who has no pull request and no labels
        with mock.patch.object(marks, 'stage_passed', lambda *a, **k: 'MARK'):
            said = {p: mark_lines({'slug': 'zedfirst', 'run': {'path': p}}, 'B2') for p in ('contributor', 'maintainer')}
        want('B3 makes' in said['contributor'] and '--pr' not in said['contributor'] and 'optional' not in said['contributor'], 'B2 to a contributor: ' + said['contributor'])
        want('--pr' in said['maintainer'] and 'optional' in said['maintainer'] and 'shared files' not in said['maintainer'], 'B2 to a maintainer: ' + said['maintainer'])
        # a game's branch, a later version's branch, another game's whose name begins the same
        if os.path.isdir(os.path.join(ROOT, '.git')):
            on = {}
            for now in ('add-zed_one', 'add-zed_one-1.2', 'add-zed_one2', 'main'):
                with mock.patch.dict(globals(), _git=lambda *a, now=now, **k: subprocess.CompletedProcess(a, 0, now + '\n', '')):
                    on[now] = _a1_branch({'slug': 'zed_one'}) is None
            want(on == {'add-zed_one': True, 'add-zed_one-1.2': True, 'add-zed_one2': False, 'main': False}, 'the branch of a game: %r' % on)
        said = ' '.join(hand_in_lines({'slug': 'zed', 'rundir': t}))
        want('agrees' in said and not re.search(r'(?i)private|public', said), 'the hand-in states who will see the files: ' + said)
    except Exception as ex:
        bad.append('first steps crashed: %r' % ex)
    finally:
        shutil.rmtree(t, ignore_errors=True)
    return bad


def selfcheck_path():
    """The front stages, exit tests that test, the park rules and the progress line: planted inputs, no game data. -> failures."""
    import shutil
    import tempfile
    bad = []

    def want(cond, what):
        if not cond:
            bad.append(what)
    template = open(os.path.join(ROOT, 'tools', 'templates', 'game_notes.md'), encoding='utf-8').read()
    # an untouched template is never a pass; a filled one is; the title and the comment are not placeholders
    want(len(placeholder_lines(template, S0_SECTIONS)) >= 3 and placeholder_lines(template, S1_SECTIONS) and placeholder_lines(template),
         'the untouched template shows no placeholder lines')
    filled = '# Zed (48K, a maze game)\n\n## Snapshot and start (0b)\n48K, PC 8000, IM 1.\n\n## Patch plan (STANDARD 4-5)\n- Chosen: none: no card fits.\n'
    want(not placeholder_lines(filled) and not placeholder_lines('x `<slug>` y <hex> <path>'), 'a filled text or a code span flagged')
    want(placeholder_lines('## Patch plan\n- Blitter evaluation: <used | not used because ...>\n', S1_SECTIONS), 'planted placeholder not found')
    with tempfile.TemporaryDirectory() as nd:              # A215: a stack pointer in ROM resets a real Next
        os.makedirs(os.path.join(nd, 'out'))
        def nex(sp):
            with open(os.path.join(nd, 'out', 'zed.nex'), 'wb') as fh:
                fh.write(b'Next' + bytes(8) + sp.to_bytes(2, 'little') + b'\x00\xc0')
            return _nex_sp({'rundir': nd})
        want(nex(0xDFFE) is None and nex(0) is None and 'zed.nex' in (nex(0x2000) or '') and nex(0x4001),
             'the .nex stack pointer test: %r %r' % (nex(0xDFFE), nex(0x2000)))
    saved_root = globals()['ROOT']
    t = tempfile.mkdtemp(prefix='runner_selfcheck_')
    try:
        for sub in ('games', 'docs/techniques', 'docs/records', 'nexclash', 'tools/templates'):
            os.makedirs(os.path.join(t, sub))
        shutil.copyfile(os.path.join(saved_root, 'docs', 'techniques', 'index.json'), os.path.join(t, 'docs', 'techniques', 'index.json'))
        open(os.path.join(t, 'tools', 'templates', 'game_notes.md'), 'w', encoding='utf-8').write(template)
        globals()['ROOT'] = t
        run = {'snapshot': os.path.join(t, 'g.z80'), 'rzx': os.path.join(t, 'g.rzx'), 'path': 'contributor', 'game': 'zed'}
        ctx = {'slug': 'zed', 'run': run, 'rundir': os.path.join(t, 'run'), 'stage': 'A0'}
        os.makedirs(os.path.join(ctx['rundir'], 'survey'))
        _a0_template(ctx)
        want(os.path.exists(os.path.join(t, 'games', 'zed.md')) and bool(_a0_notes(ctx)), 'A0: an untouched template passed the notes test')
        want('still holds template text' in (_notes_unfilled(ctx) or ''), 'A0: the whole-file test passed an untouched template')

        def survey_files(mode='full', gate='OK', engine=None):
            with open(os.path.join(ctx['rundir'], 'survey', 'survey.json'), 'w') as f:
                json.dump({'mode': mode, 'engine': engine}, f)
            with open(os.path.join(ctx['rundir'], 'survey', 'survey.md'), 'w') as f:
                f.write('# Survey\n- GATE: %s - text\n' % gate)

        def need(fn, c=ctx):
            try:
                return fn(c) or None
            except Need as e:
                return 'NEED ' + str(e)
        survey_files()
        want(need(_a0_verdict) is None, 'A0: a good survey needed a human')
        survey_files('recognition-only', engine='batman')
        want('known engine' in (need(_a0_verdict) or ''), 'A0: a known engine was not stopped')
        survey_files(gate='CHECK')
        want(need(_a0_verdict) is None, 'A0: GATE CHECK with no open call listed stopped the run')
        survey_files(gate='CHECK')
        with open(os.path.join(t, 'games', 'zed.md'), 'a') as f:
            f.write('- Decision: not suitable: a text adventure, nothing moves\n')
        want('not suitable' in (need(_a0_verdict) or ''), 'A0: a not-suitable decision was not stopped')
        # GATE CHECK is a REPORT: open calls (unreached: none; reached by the aimed machine search: machine-played) go to
        # open_calls.json and the check output; a person-played site is not open; the notes test (exit 1) wants each one named
        kept = open(os.path.join(t, 'games', 'zed.md'), encoding='utf-8').read()
        open(os.path.join(t, 'games', 'zed.md'), 'w', encoding='utf-8').write(filled + '- Decision: suitable\n')
        sj = {'mode': 'full', 'routines': [{'routine': 50000, 'pixel_bytes': 0, 'attr_bytes': 90, 'not_reached': [41000, 41100],
                                            'call_sites': [{'at': 41200, 'kind': 'CALL', 'reached': True}]}],
              'discovery': {'targets': {'41000': {'reached': False, 'tried': '9000 frames explored from 2 start(s)'},
                                        '41100': {'reached': True, 'segment': 1, 'frame': 5}}}}
        json.dump(sj, open(os.path.join(ctx['rundir'], 'survey', 'survey.json'), 'w'))
        rc = dict(ctx, report=[])
        want(need(_a0_verdict, rc) is None, 'A0: GATE CHECK with open calls stopped the run (it is a report)')
        oc = {s['site']: s['level'] for s in _open_list(ctx)}
        rep = '\n'.join(rc['report'])
        want(oc == {41000: 'none', 41100: 'machine-played'} and 'OPEN CALLS' in rep and '9000 frames explored' in rep and
             '- Open call 41000 -> 50000 (0xA028 -> 0xC350): none. attribute-only' in rep and '2 start(s);' not in rep and
             'Open call 41100' not in rep and '- Machine-played calls: 1 (recording: aim.rzx' in rep,
             'A0: open calls or their report wrong (machine-played: one count line, not a line each): %r %r' % (oc, rep[:300]))
        want('1 below machine-played' in rep and '1 machine-played' in rep, 'A0: the open-call count does not split into the lines shown: ' + rep[:300])
        # no recording: the machine-play lines come first and point at the picture before anyone says what was reached
        os.makedirs(os.path.join(ctx['rundir'], 'discover'), exist_ok=True)
        json.dump({'inputs': '0', 'rooms_seen': 1, 'ram_code': 900, 'stuck': 'machine.stuck.txt'},
                  open(os.path.join(ctx['rundir'], 'discover', 'machine.discover.json'), 'w'))
        open(os.path.join(ctx['rundir'], 'discover', 'machine.stuck.png'), 'wb').close()
        rm = dict(ctx, run=dict(run, rzx=None), report=[])
        need(_a0_verdict, rm)
        mp = '\n'.join(rm['report'])
        want(rm['report'] and rm['report'][0].startswith('MACHINE PLAY') and 'machine.stuck.png FIRST' in mp and 'Gameplay reached' in mp
             and 'THIN' in mp and mp.index('MACHINE PLAY') < mp.index('OPEN CALLS'), 'A0: the machine-play report is missing or late: ' + mp[:300])
        json.dump({'inputs': 'Q A O P SPACE', 'rooms_seen': 6, 'ram_code': 900},
                  open(os.path.join(ctx['rundir'], 'discover', 'machine.discover.json'), 'w'))
        want(not any('THIN' in l for l in machine_play_lines(ctx)), 'A0: a machine recording of 5 keys and 6 rooms called thin')
        # field test on two finished trials: the controls show with the machine's play; the notes must answer `Gameplay reached`
        # (no trial wrote it); a PASS shows that answer and one open-calls line, not the lines already copied into the notes
        mp = '\n'.join(machine_play_lines(ctx))
        want('Controls the machine found' in mp and 'Q A O P SPACE' in mp and 'Start: none known' in mp, 'A0: no controls with the machine play: ' + mp)
        rm = dict(ctx, run=dict(run, rzx=None), report=[])
        want('`- Gameplay reached:` line' in (_a0_notes(rm) or ''), 'A0: machine play passed without `Gameplay reached`: %r' % _a0_notes(rm))
        want('Gameplay reached' not in (_a0_notes(ctx) or ''), 'A0: a person\'s recording was asked for `Gameplay reached`')
        need(_a0_verdict, rm)
        pr = '\n'.join(rm['pass_report'])
        want(pr.startswith('MACHINE PLAY') and 'FIRST' in pr and 'OPEN CALLS (GATE CHECK): 1 never seen running' in pr and '- Open call 41000' not in pr
             and len(pr) < len('\n'.join(rm['report'])), 'A0: the PASS summary: ' + pr)
        with open(os.path.join(t, 'games', 'zed.md'), 'a') as f:
            f.write('- Gameplay reached: no, the title screen only\n')
        need(_a0_verdict, rm)
        want('Gameplay reached (notes, from machine.stuck.png): no, the title screen only' in '\n'.join(rm['pass_report'])
             and 'Gameplay reached' not in (_a0_notes(rm) or ''), 'A0: the notes\' gameplay answer: %r' % rm['pass_report'])
        want(not _person_rzx(dict(ctx, run=dict(run, rzx=_machine_rzx(ctx)))) and _person_rzx(ctx),
             'the machine\'s own recording (B1 on keeps it as `rzx`) was taken for a person\'s')
        shutil.rmtree(os.path.join(ctx['rundir'], 'discover'))
        need(_a0_verdict, dict(ctx, report=[]))             # open_calls.json as the person-played run wrote it
        msg = _a0_notes(ctx) or ''
        want('Open call 41000' in msg and 'NEED' not in msg, 'A0: an unnamed open call passed the notes test: %r' % msg[:120])
        with open(os.path.join(t, 'games', 'zed.md'), 'a') as f:
            f.write('- Open call 41000 -> 50000: person-played. Attribute-only effect. Disposition: not yet (stage B1)\n')
        want('stronger than the evidence' in (_a0_notes(ctx) or ''), 'A0: an open call claiming person-played passed')
        with open(os.path.join(t, 'games', 'zed.md'), 'a') as f:
            f.write('- Open call 41000 -> 50000: none. Attribute-only effect, high-score table. Disposition: not yet (stage B1)\n')
        want('Machine-played calls: 1' in (_a0_notes(ctx) or ''), 'A0: machine-played sites passed without the count line')
        with open(os.path.join(t, 'games', 'zed.md'), 'a') as f:
            f.write('- Machine-played calls: 3 (aim.rzx)\n')
        want('Machine-played calls: 1' in (_a0_notes(ctx) or ''), 'A0: a wrong machine-played count passed')
        with open(os.path.join(t, 'games', 'zed.md'), 'a') as f:
            f.write('- Machine-played calls: 1 (recording: aim.rzx, played_by machine)\n')
        with open(os.path.join(t, 'games', 'zed.md'), 'a') as f:
            f.write('- Open call 41000 -> 50000: code-only, none seen. Read: prints the table. Disposition: not yet (stage B1)\n')
        want(_a0_notes(ctx) is None, 'A0: every open call named with its level, still not a pass: %r' % (_a0_notes(ctx) or '')[:120])
        # the runner fills what it knows in place of the template's own lines (open calls, machine count, snapshot facts)
        saved = [(q, open(q, encoding='utf-8').read()) for q in (os.path.join(t, 'games', 'zed.md'), os.path.join(ctx['rundir'], 'survey', 'survey.md'))]
        open(os.path.join(t, 'games', 'zed.md'), 'w', encoding='utf-8').write(template)
        with open(os.path.join(ctx['rundir'], 'survey', 'survey.md'), 'w') as f:
            f.write('# Survey\nMachine   : 48K\nPC        : 32955 (0x80BB) - RAM\nInterrupts: IM 1, DI, I = 0x3F\n'
                    'Stack     : SP 65360 (0xFF50); top words\nBorder    : 0\n## Plain conversion\n- zed.nex: tail at 0x5B00; boot: OK\n')
        msg = _a0_notes(ctx) or ''
        got = open(os.path.join(t, 'games', 'zed.md'), encoding='utf-8').read()
        want('- Open call 41000 -> 50000 (0xA028 -> 0xC350): none.' in got and '<site>' not in got and '- Machine-played calls: 1' in got
             and '48K; PC 32955 (0x80BB); IM 1' in got and 'Plain: zed.nex: tail at 0x5B00' in got and '# g (48K,' in got
             and 'Stage: A0 (survey and suitability) closes' in got and 'Start-state warnings' not in got,
             'A0: the runner did not fill the template lines it knows: ' + got[:900])
        want(re.search(r'line \d+: ', msg) and 'not yet (stage N)' in msg, 'A0: the template message names no line: ' + msg)
        # the message after the survey says what to write, not that something failed; it counts the later lines too
        want(msg.startswith('the survey is done') and 'more template line' in msg and 'Decision: suitable' in msg,
             'A0: the notes message does not say plainly what to fill: ' + msg[:300])
        # the title fill works on the template's line and on one already written for 48K or 128K, never on the agent's words
        for line, md_, name, wanted in (('# <game> (<48K|128K>, <what>)', 'Machine   : 128K', 'Zed', '# Zed (128K, <what>)'),
                                        ('# <game> (128K, <what>)', 'Machine   : 128K', 'Zed', '# Zed (128K, <what>)'),
                                        ('# <game> (48K, a maze)', '', 'Zed', '# Zed (48K, a maze)'),
                                        ('# Zed Two (48K, a maze)', 'Machine   : 128K', 'Q', '# Zed Two (48K, a maze)'),
                                        ('# <game> (<48K|128K>, x)', '', '', '# <game> (<48K|128K>, x)'),
                                        ('## Next session', 'Machine   : 48K', 'Q', '## Next session')):
            want(_fill_title(line, md_, name) == wanted, 'A0 title fill: %r -> %r' % (line, _fill_title(line, md_, name)))
        # the survey's snapshot warnings become one notes line the agent must answer (a placeholder in the A0 section)
        open(os.path.join(t, 'games', 'zed.md'), 'w', encoding='utf-8').write(template)
        with open(os.path.join(ctx['rundir'], 'survey', 'survey.md'), 'w') as f:
            f.write('# Survey\nMachine   : 128K\nPC        : 7997 (0x1F3D) - ROM PAUSE (key wait)\nInterrupts: IM 1, EI, I = 0x3F\n'
                    'Stack     : SP 25195 (0x626B); top words 1B76\nBorder    : 1\nWARNING   : loader snapshot: BASIC runs (PC in ROM). The '
                    'game starts at a USR target\nWARNING   : snapshot may be taken mid bank swap: BANKM says 2. Name addresses by bank\n')
        msg = _a0_notes(ctx) or ''
        got = open(os.path.join(t, 'games', 'zed.md'), encoding='utf-8').read()
        want('- Start-state warnings (survey): loader snapshot: BASIC runs (PC in ROM) | snapshot may be taken mid bank swap: BANKM '
             'says 2. Handled by: <' in got and 'Start-state warnings' in msg and '# g (128K,' in got,
             'A0: the start-state warnings are not a line to answer: %s | %s' % (got[400:900], msg[:200]))
        want(start_warnings('WARNING   : none\n') == [] and pace_risk({'findings': {'pacing': 'interrupts on'}}) is None
             and 'no interrupt was accepted' in (pace_risk({'findings': {'pacing': 'no interrupts'}}) or '')
             and '110 accepted in 15591 frames' in (pace_risk({'frames': 15591, 'findings': {'pacing': 'interrupts on',
                                                                                            'interrupts_accepted': 110,
                                                                                            'interrupts_mostly_off': True}}) or ''),
             'A0: the pacing risk line')
        want('- Approved:' not in template, 'the notes template still has an Approved line for A0 to fill (A1 writes it)')
        for q, body in saved:
            open(q, 'w', encoding='utf-8').write(body)
        # B1: every open call below machine-played needs a disposition; `not safe` stops for the user; entry needs disassembly
        want('Disposition:` must start' in (need(_open_disposed) or ''), 'B1: an open call without a disposition passed')
        for disp, ok in (('not safe: the hook NOPs the plotter stores for every caller', 'NEED'),
                         ('entry: same arguments as the others', 'disassembly'), ('own-site: patched there too, see the table', 'no site'),
                         ('fallback: ok', 'evidence'), ('entry: 40996 LD HL,(0x9000) / 40999 CALL 50000: HL as at the reached sites', None),
                         ('fallback: the hook passes a non-figure HL to the original plotter untouched', None)):
            with open(os.path.join(t, 'games', 'zed.md'), 'a') as f:
                f.write('- Open call 41000 -> 50000: none. Attribute-only. Disposition: %s\n' % disp)
            got = need(_open_disposed)
            want(got is None if ok is None else ok in (got or ''), 'B1: disposition %r judged wrong: %r' % (disp, got))
        with open(os.path.join(t, 'games', 'zed.md'), 'a') as f:
            f.write(''.join('- Open call %d -> 50000: none. Disposition: entry: the same arguments, said in words\n' % n
                            for n in (41000, 41001)))
        got = need(_open_disposed) or ''
        want('41000' in got and '41001' in got and Z80_WORD.search(got),
             'B1: not every failing open call named at once, or no Z80 example: %r' % got)
        with open(os.path.join(t, 'games', 'zed.md'), 'a') as f:
            f.write(''.join('- Open call %d -> 50000: none. Disposition: fallback: the original plotter draws it there\n' % n
                            for n in (41000, 41001)))
        with open(os.path.join(t, 'games', 'zed.md'), 'a') as f:
            f.write('## Patch plan (STANDARD 4-5)\n- Chosen: <card id> (<predicate facts>).\n')
        want('not yet (stage 0)' in (_a0_notes(ctx) or ''), 'A0: a later-section template prompt passed the notes test '
             '(stage_close --dry-run would fail on it)')
        nor = dict(ctx, run=dict(run, rzx=None), preview=True)
        argv0 = [s_.argv for s_ in a0(nor) if s_.argv]
        want(argv0[0][:3] == ['-m', 'nexclash.discover', 'record'] and argv0[1][:2] == ['-m', 'nexclash.survey'] and
             _machine_rzx(nor) in argv0[1] and argv0[2][:3] == ['-m', 'nexclash.discover', 'aim'] and _machine_used(nor),
             'A0 with no recording does not record, survey that, then aim')
        want(argv0[2][-2:] == ['--start-from', os.path.splitext(_machine_rzx(nor))[0] + '.discover.json'] and '--start-key' not in argv0[0],
             'A0: aim does not take the machine recording\'s start key: %r' % argv0[2][-2:])
        sk = dict(nor, run=dict(nor['run'], start_key='S then ENTER'))
        argv1 = [s_.argv for s_ in a0(sk) if s_.argv]
        want(argv1[0][-2:] == ['--start-key', 'S then ENTER'] and argv1[2][-2:] == ['--start-key', 'S then ENTER']
             and _pace_inputs(sk)[0] == 'S then ENTER' and _start_given(sk) and not _start_given(nor),
             'the run\'s start key is not used by the machine, aim, pace and the look: %r' % argv1)
        want(start_key_value('cs+0 then n') == ('SHIFT+0 then N', None) and start_key_value(None) == (None, None)
             and start_key_value('') == ('', None) and start_key_value('FOO')[1], 'start key values: %r' % (start_key_value('cs+0 then n'),))
        rec = lambda c, at: {'start': '30:1', 'start_why': None, 'keys': ['P', 'Q'], 'keys_why': None}      # noqa: E731
        mine, theirs = _pace_from(sk, rec), _pace_from(nor, rec)
        want(mine[0] == 'S then ENTER' and not any('start keys' in s_ for s_ in mine[3]) and theirs[0] == '30:1'
             and 'start keys from the recording: 30:1' in theirs[3], 'the recording\'s keys: %r, %r' % (mine, theirs))
        rr = {'stage': 'A0', 'once': {'A0': [0, 1]}, 'pending': {'step': 1}}
        want(set_start_key(rr, 'N', 'check') and rr['start_key'] == 'N' and 'A0' not in rr['once'] and rr['pending'] is None
             and not set_start_key(rr, 'N', 'check') and set_start_key(rr, '', 'next') and 'start_key' not in rr and len(rr['start_keys']) == 2,
             'start key kept / cleared wrong: %r' % rr)
        open(os.path.join(t, 'games', 'zed.md'), 'w', encoding='utf-8').write(kept)
        # A1: the user's answer is needed; a made-up card id is refused
        want(bool(_a1_plan(ctx)) and 'NEED' in (need(_a1_approved) or ''), 'A1: an untouched plan or a missing Approved line passed')
        with open(os.path.join(t, 'games', 'zed.md'), 'w') as f:
            f.write('# Zed\n\n## Patch plan (STANDARD 4-5)\n- Chosen: patch.no-such-card (x).\n- Blitter evaluation: not used, CPU 90 bytes a frame\n'
                    '- Approved: 2026-12-14, defaults, but change 3 to one colour per type\n')
        want(need(_a1_approved) is None, 'A1: a written answer still needs the user')
        want('no technique card' in (_a1_plan(ctx) or ''), 'A1: an unknown card id was accepted')
        # the player's colour: the answer and the notes' line are the same; an unclear one is asked again; the look reads the notes
        chosen_ = '- Player colour: chosen ink 6, bright 1: the maker, 2026-12-14, "player bright yellow"\n'
        for said_, line_, ok_ in (('defaults', '- Player colour: dark white\n', True), ('defaults, player bright yellow', chosen_, True),
                                  ('defaults, player bright yellow', '- Player colour: dark white\n', False), ('defaults', chosen_, False),
                                  ('defaults, player red or yellow', '- Player colour: dark white\n', False), ('3', '- Player colour: dark white\n', False),
                                  ('defaults, change 3 to one colour per type', '- Player colour: dark white\n', True)):
            with open(os.path.join(t, 'games', 'zed.md'), 'w') as f:
                f.write('# Zed\n\n## Patch plan (STANDARD 4-5)\n%s- Approved: 2026-12-14, %s\n' % (line_, said_))
            want((need(_a1_approved) is None) == ok_, 'A1: the answer "%s" with `%s`: %s' % (said_, line_.strip(), need(_a1_approved)))
        real = json.load(open(os.path.join(ROOT, 'docs', 'techniques', 'index.json'), encoding='utf-8'))[0]['id']
        for chosen in ('%s (exec.game_reads_r true: 0x8000 LD A,R). Rejected: patch.other-card (no)' % real,):
            pl = '# Zed\n\n## Patch plan (STANDARD 4-5)\n- Chosen: %s.\n- Blitter evaluation: not used because it moves 90 bytes a frame\n' % chosen
            want(_a1_plan(ctx, pl) is None, 'A1: the Chosen form knowledge.py eligible prints was refused: %s' % _a1_plan(ctx, pl))
        # A1: the blitter decision and its reason, in every form the finished notes have; none, an open one or a bare verdict is refused
        for said_, ok_ in ((None, False), ('not yet (stage 0)', False), ('not evaluated in this conversion (no costing)', False), ('not used', False),
                           ('not used because', False), ('<used | not used because ...>', False), ('not used because the upload is 128 bytes', True),
                           ('used: the plane clear goes through the blitter', True), ('CPU: 96 bytes a frame in blocks of 32', True),
                           ('CPU (before the cache): 255 pattern bytes a frame', True), ('not used in the first build because the copier stays', True),
                           ('not used for the copier (the LDIR is the pace)', True), ('candidate: the plane 0 clear, 3072 bytes', True),
                           ('make_sprites 0.33 calls a frame, not measured on a board', True)):
            pl = '# Zed\n\n## Patch plan (STANDARD 4-5)\n- Chosen: none: no card fits.\n' + ('- Blitter evaluation: %s\n' % said_ if said_ else '')
            want((_a1_plan(ctx, pl) is None) == ok_, 'A1: the blitter line %r judged wrong: %s' % (said_, _a1_plan(ctx, pl)))
        # B2 notes and record
        notes = os.path.join(t, 'games', 'zed.md')
        for line, ok in (('- Blitter evaluation: <used | not used because ...>', False), ('- Blitter evaluation: not evaluated', False),
                         ('- Blitter evaluation: CPU: 96 bytes a frame in blocks of 32, below the crossover', True)):
            open(notes, 'w').write('# Zed\n' + line + '\n')
            want((_b2_notes(ctx) is None) == ok, 'B2 notes: %r judged wrong' % line)
        rec = os.path.join(t, 'docs', 'records', 'zed.json')
        for body, ok in (({'name': 'zed'}, False), ({'name': 'zed', 'verify': {}}, False), ({'name': 'zed', 'verify': {'files': []}}, True)):
            json.dump(body, open(rec, 'w'))
            want((_b2_record(ctx) is None) == ok, 'B2 record %r judged wrong' % body)
        os.remove(rec)
        # B2 look: the pictures are made once, the user's dated answer is the only way through, an emulator is not needed to ask
        lk = dict(ctx, rundir=os.path.join(t, 'F'), run=dict(ctx['run'], rzx='r.rzx'))
        open(notes, 'w').write('# Zed\n')
        made = []

        def fake(z80, rzx, out, build=None, **kw):
            made.append(build)
            os.makedirs(out, exist_ok=True)
            open(os.path.join(out, 'zed_flip.gif'), 'wb').write(b'GIF89a')
            return {'emulator': 'used', 'pairs': [{}]}
        msg = need(lambda c: _b2_look(c, fake), lk) or ''
        want('NEED' in msg and 'zed_flip.gif' in msg and 'Look:' in msg and 'Never answer' in msg, 'B2 look: no answer did not ask the user (%s)' % msg[:80])
        need(lambda c: _b2_look(c, fake), lk)
        want(len(made) == 1, 'B2 look: the pictures were made again on a second check')
        shutil.rmtree(os.path.join(t, 'F', 'look'))

        def broken(*a, **k):
            raise RuntimeError('no emulator found')
        msg = need(lambda c: _b2_look(c, broken), lk) or ''
        want('NEED' in msg and 'only the before' in msg and 'no emulator found' in msg, 'B2 look: a missing emulator did not say so (%s)' % msg[:80])
        for ans, ok in (('- Look: YYYY-MM-DD, <their words>', False), ('- Look: looks fine', False), ('- Look: 2026-12-16, same scenery, fighters darker', True),
                        ('- Look: 2026-12-22, plays well, but his coat changes shade', False), ('- Look: 2026-12-22, the borders are heavy', False),
                        ('- Look: 2026-12-22, pass: plays well, but his coat changes shade', True)):
            open(notes, 'w').write('# Zed\n' + ans + '\n')
            want((need(lambda c: _b2_look(c, broken), lk) is None) == ok, 'B2 look: %r judged wrong' % ans)
        # a failing answer is a fix, never a pass; a new build is asked about again with the old line still there, and passes on
        # the new words; a failing answer at B3 goes back to B2
        nex_ = os.path.join(t, 'F', 'out', 'zed_sprites.nex')
        os.makedirs(os.path.dirname(nex_), exist_ok=True)

        def look_(*ls):
            open(notes, 'w').write('# Zed\n' + ''.join('- Look: 2026-12-%s\n' % l_ for l_ in ls))
            return need(lambda c: _b2_look(c, broken), lk) or ''
        open(nex_, 'wb').write(b'one')
        r_ = [look_(), look_('16, fail: he flickers'), look_('16, fail: he flickers')]
        open(nex_, 'wb').write(b'two')
        r_ += [look_('16, fail: he flickers'), look_('16, fail: he flickers'), look_('17, no, still flickers'), look_('17, no differences')]
        want(['NEED' in x for x in r_] == [True, False, False, True, True, False, False] and all('he flickers' in x for x in r_[1:5])
             and 'replace the line' in r_[3] and 'still flickers' in r_[5] and r_[6] == '', 'B2 look: a failing answer: %r' % [x[:90] for x in r_])
        shutil.rmtree(os.path.join(t, 'F', 'out'))
        for said_, code_ in (('16, fail: he flickers', 1), ('16, same scenery', None), ('23, good, but he flickers', 2), ('23, pass: good', None)):
            open(notes, 'w').write('# Zed\n- Look: 2026-12-%s\n' % said_)
            save(lk['rundir'], dict(lk['run'], stage='B3', attempts={}, fails={}, passed={'B2': 'x'}, parked=None, once={}, pending=None))
            g_ = _owner_gate(lk['rundir'], load(lk['rundir']), STAGES)
            want((g_ and g_[0]) == code_ and load(lk['rundir'])['stage'] == ('B2' if code_ == 1 else 'B3')
                 and (code_ != 2 or 'pass or fail?' in g_[1]), 'single B3, look %r: %r' % (said_, g_))
        # B2 pace: a report, never a fail; the notes' and the machine player's start keys reach it; kept until the build changes
        pc_calls = []

        def fake_pace(z80, nex, sites, at, frames, keys, profile, start):
            pc_calls.append((nex, at, keys, start))
            if start:
                return ['Pace: DEFICIT 20 % (ratio 0.80). Not a failure: a correction plan follows.', 'Correction plan (run no keys):'], 0.8, {}
            return ['Pace: not measured: no pass address (in 1500 frames; give one with --at ADDR)'], None, {}
        with contextlib.redirect_stdout(io.StringIO()) as so:
            want(_b2_pace(lk, fake_pace) is None and not pc_calls and 'no build' in so.getvalue(), 'B2 pace: no build did not say so')
        os.makedirs(os.path.join(t, 'F', 'out'), exist_ok=True)
        open(os.path.join(t, 'F', 'out', 'zed.nex'), 'wb').write(b'NEX')
        open(notes, 'w').write('# Zed\n')
        with contextlib.redirect_stdout(io.StringIO()) as so:
            want(_b2_pace(lk, fake_pace) is None and 'Pace start' in so.getvalue() and 'Pace pass: 0xADDR' in so.getvalue()
                 and '--at' not in so.getvalue(), 'B2 pace: no pass did not say how to give the pass and start keys (not a CLI flag)')
        os.remove(os.path.join(t, 'F', 'pace', 'PACE.txt'))
        os.makedirs(os.path.join(t, 'F', 'discover'), exist_ok=True)
        json.dump({'start': 'SPACE then ENTER', 'inputs': 'W D A'}, open(os.path.join(t, 'F', 'discover', 'machine.discover.json'), 'w'))
        with contextlib.redirect_stdout(io.StringIO()) as so:
            want(_b2_pace(lk, fake_pace) is None and 'Correction plan' in so.getvalue(), 'B2 pace: a deficit failed or printed no plan')
        want(pc_calls[-1][2:] == ('W,D', 'SPACE then ENTER'), 'B2 pace: the machine player\'s keys were not used (%r)' % (pc_calls[-1],))
        open(notes, 'w').write('# Zed\n- Pace start: ENTER\n- Pace pass: 0x8123\n')
        with contextlib.redirect_stdout(io.StringIO()) as so:
            _b2_pace(lk, fake_pace)
        want(len(pc_calls) == 3 and pc_calls[-1][1] == 0x8123 and pc_calls[-1][3] == 'ENTER' and 'Correction plan' in so.getvalue(),
             'B2 pace: the notes\' Pace lines were not used (%r)' % (pc_calls[-1],))
        with contextlib.redirect_stdout(io.StringIO()) as so:
            _b2_pace(lk, fake_pace)
        want(len(pc_calls) == 3 and 'Correction plan' in so.getvalue() and '# pace inputs' not in so.getvalue(),
             'B2 pace: an unchanged build was measured again')
        # B2 divergence: timing only -> the strict-window pace replaces the free-run ratio; a hook side effect -> a counted Fault
        def fake_div(verdict, cls, ratio):
            def f(z80, nex, at, start, keys):
                return {'passes': 9, 'frames_o': 1500, 'frames_c': 1500, 'own': 3, 'ratio': ratio, 'recur': [], 'verdict': verdict,
                        'divergences': [{'pass': 4, 'frame': 916, 'cls': cls, 'why': 'test', 'byte': '0x9000', 'registers': []}]}
            return f
        dv = os.path.join(t, 'F', 'pace', 'DIVERGENCE.txt')
        json.dump({'head': 'x', 'worst': 0.9, 'pass': 0x8123}, open(os.path.join(t, 'F', 'pace', 'pace.json'), 'w'))
        with contextlib.redirect_stdout(io.StringIO()):
            got = _b2_divergence(lk, fake_div('PASS', 'timing', 0.99))
        pj = json.load(open(os.path.join(t, 'F', 'pace', 'pace.json')))
        want(got is None and pj['worst'] == 0.99 and pj['free'] == 0.9 and lk['pace_worst'] == 0.99,
             'B2 divergence: a timing-only divergence did not put the strict-window pace in pace.json (%r, %r)' % (got, pj))
        os.remove(dv)
        with contextlib.redirect_stdout(io.StringIO()):
            got = _b2_divergence(lk, fake_div('FAULT', 'hook side effect', 0.99))
        want(isinstance(got, Fault) and 'hook side effect' in got and 'frame 916' in got, 'B2 divergence: a hook side effect was not a '
             'counted fault (%r)' % (got,))
        os.remove(dv)
        with contextlib.redirect_stdout(io.StringIO()):
            got = _b2_divergence(lk, fake_div('PARK', 'unknown', None))
        want(got is None and not DIVERGENCE_GATING, 'B2 divergence: an unproven divergence was not advisory (%r)' % (got,))
        os.remove(dv)
        globals()['DIVERGENCE_GATING'] = True
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                got = _b2_divergence(lk, fake_div('PARK', 'unknown', None))
        finally:
            globals()['DIVERGENCE_GATING'] = False
        want(got and not isinstance(got, Fault) and 'not proven' in got, 'B2 divergence: with gating on, an unproven divergence did not '
             'stop uncounted (single mode) (%r)' % (got,))
        os.remove(dv)
        # the notes' own bytes: passed on, in the report and in DIVERGENCE.txt's head (another line: measured again); a wrong line
        # stops uncounted before anything runs
        own_ = '- Build\'s own bytes: 0x9320-0x9327: written by 0x8300-0x8327; read by 0x8300-0x8327: the cell composer, graphics blanked\n'
        was_, seen_ = open(notes, encoding='utf-8').read(), []

        def own_div(z80, nex, at, start, keys, ranges=(), screen=False, rzx=None, cache=None):
            seen_.append([str(r) for r in ranges] + ['screen'] * screen + ([rzx, os.path.basename(cache)] if rzx else []))
            return dict(fake_div('PASS', 'timing', 0.99)(z80, nex, at, start, keys))
        lk['report'], got = [], []
        for t_ in (was_ + own_, was_ + own_, was_ + own_.replace('9327', '9326'), was_ + own_.replace('9327', '93FF')):
            open(notes, 'w', encoding='utf-8').write(t_)
            with contextlib.redirect_stdout(io.StringIO()):
                got.append(_b2_divergence(lk, own_div))
        want(got[:3] == [None] * 3 and len(seen_) == 2 and seen_[0][0].startswith('0x9320-0x9327: written') and '0x9326' in seen_[1][0]
             and got[3] and not isinstance(got[3], Fault) and 'at most 64' in got[3] and len(lk['report']) == 3
             and all('BUILD\'S OWN BYTES' in x and 'graphics blanked' in x for x in lk['report'])
             and 'own bytes 0x9320-0x9326' in open(dv, encoding='utf-8').read(), 'B2 divergence: the build\'s own bytes: %r %r %r' % (got, seen_, lk['report']))
        # a figure buffer of any size: passed on with the recording its readers are looked for in; none given, none passed
        buf_, had_ = '- Figure buffer: 0x9320-0x9FFF: drawn by 0x8300-0x8327; copied by 0x8300-0x8327: the figures are sprites\n', lk['run'].get('rzx')
        open(notes, 'w', encoding='utf-8').write(was_ + buf_)
        got, lk['report'] = [], []
        for rz_ in (None, notes):
            lk['run']['rzx'] = rz_
            with contextlib.redirect_stdout(io.StringIO()):
                got.append(_b2_divergence(lk, own_div))
            head_ = open(dv, encoding='utf-8').read().split('\n')[0]
            os.remove(dv)
        lk['run']['rzx'] = had_
        want(got == [None, None] and seen_[-2] == [buf_[17:].strip()] and seen_[-1] == [buf_[17:].strip(), notes, 'figure_buffer_reads.json'] and 'figure buffer 0x9320-0x9FFF' in head_
             and all(x.startswith('FIGURE BUFFER (not compared') for x in lk['report']), 'B2 divergence: a figure buffer: %r %r %r' % (got, seen_[-2:], lk['report']))
        open(notes, 'w', encoding='utf-8').write(was_ + '- Screen compared: the ULA screen stays the game\'s own\n')     # passed on, and in the head
        with contextlib.redirect_stdout(io.StringIO()):
            got = _b2_divergence(lk, own_div)
        want(got is None and seen_[-1] == ['screen'] and 'screen compared' in open(dv, encoding='utf-8').read().split('\n')[0],
             'B2 divergence: the notes\' screen line: %r %r' % (got, seen_[-1:]))
        open(notes, 'w', encoding='utf-8').write(was_)
        os.remove(dv)
        # no pass in the window: said in the report, never a pass; a kept report by an earlier version of the
        # check (its head names it) is made again, a new one is kept
        lk['report'], n_ = [], []

        def no_pass(*a):
            n_.append(1)
            return {'passes': 0, 'frames_o': 9002, 'frames_c': 0, 'own': 3, 'ratio': None, 'recur': [], 'verdict': 'UNMEASURED', 'divergences': []}
        with contextlib.redirect_stdout(io.StringIO()) as so:
            got = [_b2_divergence(lk, no_pass), _b2_divergence(lk, no_pass)]
            kept = open(dv, encoding='utf-8').read()
            open(dv, 'w', encoding='utf-8').write(kept.replace(checks_tag(), 'checks 0').replace('NOT MEASURED', 'PASS'))
            _b2_divergence(lk, no_pass)
        want(got == [None, None] and len(n_) == 2 and all('NOT MEASURED' in x for x in lk['report']) and len(lk['report']) == 3
             and 'PASS' not in so.getvalue(), 'B2 divergence: no pass in the window: %r %r %r' % (got, n_, lk['report']))
        os.remove(dv)
        # B1 hookdiff: advisory while HOOKDIFF_GATING is off (a note in RESUME.md, no fail); gating on: fails until named
        hd = os.path.join(t, 'HD')
        os.makedirs(os.path.join(hd, 'out'))
        saved = {k: globals()[k] for k in ('_hookdiff_run', '_out_nexes', '_pace_inputs')}
        globals().update(_hookdiff_run=lambda argv: subprocess.CompletedProcess(argv, 1, 'Hook diff : FAULT - 300 frame(s)\nFault : x\n', ''),
                         _out_nexes=lambda rd: ([os.path.join(rd, 'out', 'g_sprites.nex')], []), _pace_inputs=lambda c: ('', '', None))
        hx = {'rundir': hd, 'run': {'snapshot': 'g.z80'}}
        try:
            got = _b1_hookdiff(dict(hx))
            note = open(os.path.join(hd, 'RESUME.md'), encoding='utf-8').read() if os.path.exists(os.path.join(hd, 'RESUME.md')) else ''
            want(got is None and not HOOKDIFF_GATING and 'advisory: check the picture' in note,
                 'B1 hookdiff: a FAULT was not advisory with gating off (%r, %r)' % (got, note))
            _b1_hookdiff(dict(hx))
            want(note and open(os.path.join(hd, 'RESUME.md'), encoding='utf-8').read().count('hookdiff (advisory') == 1,
                 'B1 hookdiff: the advisory note was written twice')
            if os.path.exists(os.path.join(hd, 'RESUME.md')):
                os.remove(os.path.join(hd, 'RESUME.md'))
            globals()['HOOKDIFF_GATING'] = True
            got = _b1_hookdiff(dict(hx))
            want(got and 'RESUME.md' in got, 'B1 hookdiff: with gating on, an unnamed FAULT did not fail (%r)' % (got,))
            open(os.path.join(hd, 'RESUME.md'), 'w', encoding='utf-8').write('- hookdiff: missing figure, cause found\n')
            want(_b1_hookdiff(dict(hx)) is None, 'B1 hookdiff: with gating on, a FAULT named in RESUME.md still failed')
        finally:
            globals()['HOOKDIFF_GATING'] = False
            globals().update(saved)
        want('mkrecord' in (need(_need_record, dict(ctx, rundir=ctx['rundir'])) or ''), 'B2: no record did not name mkrecord.py')
        import mkrecord                                     # its example SPEC is complete: record() builds from it, the docstring's fields are in it
        ex = json.loads(mkrecord.example('zed'))
        rx = mkrecord.record(ex, {'name': 'zed.z80'}, [])
        src13 = open(mkrecord.__file__, encoding='utf-8').read()          # T13: the generated views are rewritten only on --views
        want(src13.count("'nexclash.records', 'views'") == 1 and src13.count("if '--views' in argv:") == 1 and '--views' in mkrecord.__doc__,
             'mkrecord: a views regeneration is not behind --views')
        want(rx['name'] == 'zed' and rx['verify']['rzx'] == ['zed.rzx'] and all(k in ex for k in re.findall(r'(?m)^  (\w+)[:,]', mkrecord.__doc__) if k not in ('pok', 'tapes'))
             and '--example' in (need(_need_record, dict(ctx, rundir=ctx['rundir'])) or ''), 'mkrecord --example: the example SPEC is incomplete')
        ro = os.path.join(t, 'ro_snap.z80')                     # a read-only source: staged twice, the copy stays writable
        open(ro, 'wb').write(b'made-up bytes')
        os.chmod(ro, stat.S_IREAD)
        sp = {'name': 'zed', 'snapshot': [ro, 'n'], 'recordings': [[ro, 'zed.rzx', 'r']]}
        try:
            mkrecord.stage(sp, os.path.join(t, 'ref'))
            mkrecord.stage(sp, os.path.join(t, 'ref'))
            staged = os.stat(os.path.join(t, 'ref', 'zed', 'zed.z80')).st_mode & stat.S_IWRITE
        except OSError as e:
            staged = e
        finally:
            os.chmod(ro, stat.S_IREAD | stat.S_IWRITE)
        want(staged is not None and not isinstance(staged, OSError) and staged, 'mkrecord: a read-only snapshot staged twice: %r' % staged)
        open(os.path.join(t, 'RESUME.md'), 'w').close()
        want('RESUME.md' in (_no_stray(ctx) or ''), 'RESUME.md in the checkout passed')
    finally:
        globals()['ROOT'] = saved_root
        shutil.rmtree(t, ignore_errors=True)
    # the real stage lists: B3 contributor runs the page's closing checks and makes both zips; A0 starts with the survey
    c3 = {'slug': 'zed', 'rundir': 'F', 'preview': True, 'stage': 'B3', 'run': {'path': 'contributor', 'snapshot': 'g.z80', 'rzx': 'g.rzx'}}
    argv3 = [s_.argv for s_ in b3(c3) if s_.argv]
    want(any('--verify' in a_ and '--quick' not in a_ for a_ in argv3) and any('tools/doccheck.py' in a_ for a_ in argv3) and
         any('--rules' in a_ for a_ in argv3) and any('--check' in a_ for a_ in argv3) and
         any(a_[1:2] == ['contribute'] and '--reference' in a_ and '--journal' in a_ for a_ in argv3), 'B3 contributor lacks a closing check or a zip')
    want(any(s_.echo for s_ in b3(c3)) and 'zip 2' in ' '.join(hand_in_lines(dict(c3, rundir='F'))) and 'USER' in hand_in_lines(c3)[0],
         'B3 hand-in does not show contribute output or say the user sends')
    el = echo_lines(['x', 'Files:', '  a.py', 'Lessons added or changed: 2', '  g.md [one]', '  g.md [two]', 'Upload it: L', '  zip 2', 'Exit: 0'], 40)
    want(el == ['x', 'Files:', '  a.py', 'Lessons added or changed: 2', 'Upload it: L', '  zip 2'], 'B3 echo lines: %s' % el)
    want([s_.argv[:2] for s_ in a0(dict(c3, stage='A0')) if s_.argv][:1] == [['-m', 'nexclash.survey']], 'A0 does not start with the survey')
    want(any(s_.fn is _open_disposed for s_ in b1(dict(c3, stage='B1'))) and any(s_.fn is _open_disposed for s_ in b3(c3)) and
         any(s_.fn is _open_disposed for s_ in b3(dict(c3, run=dict(c3['run'], path='maintainer')))),
         'B1 / B3 do not test the open calls\' dispositions')
    rt = tempfile.mkdtemp(prefix='runner_ref_')                       # maintainer: the run folder's reference answers it
    saved_ref = os.environ.pop('NEXCLASH_REFERENCE', None)
    try:
        mc = {'slug': 'zed', 'rundir': rt, 'run': {'path': 'maintainer'}}
        try:
            _need_reference(mc)
            asked = False
        except Need:
            asked = True
        os.makedirs(os.path.join(rt, 'reference', 'zed'))
        _need_reference(mc)
        want(asked and _ref_env(mc) == {'NEXCLASH_REFERENCE': os.path.join(rt, 'reference')},
             'maintainer: the run folder\'s reference does not answer NEXCLASH_REFERENCE: %r %r' % (asked, _ref_env(mc)))
    except Need as e:
        want(False, 'maintainer: asked for NEXCLASH_REFERENCE with the run folder\'s reference there: %s' % e)
    finally:
        if saved_ref is not None:
            os.environ['NEXCLASH_REFERENCE'] = saved_ref
        shutil.rmtree(rt, ignore_errors=True)
    big = '```json\n{}\n```\n' + 'word ' * 601
    want(any(s_.fn is _card_budget for s_ in b1(dict(c3, stage='B1'))) and _card_budget(c3, {'patch.big.md': big})
         and '601 words' in _card_budget(c3, {'patch.big.md': big}) and _card_budget(c3, {'patch.ok.md': big[:-10]}) is None
         and _card_budget(c3) is None, 'B1 / B2: a card over its 600 words is not caught: %r' % _card_budget(c3, {'patch.big.md': big}))
    m3 = [s_.argv for s_ in b3(dict(c3, run=dict(c3['run'], path='maintainer'))) if s_.argv]     # the proof changes a verify
    fp3 = [i for i, a_ in enumerate(m3) if a_[:2] == ['-m', 'nexclash.finproof']]                # field: made before the stamp
    st3 = [i for i, a_ in enumerate(m3) if '--stamp' in a_]
    want(fp3 and st3 and fp3[0] < st3[0] and '--recording' in m3[st3[0]], 'B3 maintainer: the finish proof after the stamp, or the stamp '
         'replays the proof: %r' % m3)
    want([s_.argv[:3] for s_ in a0(dict(c3, stage='A0')) if s_.argv][1] == ['-m', 'nexclash.discover', 'aim'],
         'A0 with a recording does not aim the machine at unreached sites after the survey')
    # fail lines: the exception line after a traceback, never a docstring line; usage text is said so
    tb = ['Traceback (most recent call last):', '  File "x.py", line 3, in f', '    assert a == b  # FAIL somewhere', 'KeyError: zed']
    want(_fail_line(['FAIL in a docstring'] + tb, '') == 'KeyError: zed', 'traceback: not the exception line')
    want('usage text' in _fail_line(['nexclash self-test, driven by the evidence records', 'FAIL: x docstring'], ''), 'usage text not recognised')
    # parks: a missing file is not an attempt; a killed step is not an attempt and is not started twice; a slow step starts once
    tmp = tempfile.mkdtemp(prefix='runner_selfcheck_')
    try:
        mark = os.path.join(tmp, 'starts')
        slow = os.path.join(tmp, 'slow.py')
        end = os.path.join(tmp, 'end')                       # the slow step runs until this file is there: on a busy PC too it is not over at the second look
        open(slow, 'w').write('import os, sys, time\nopen(sys.argv[1], "a").write("x")\nt = time.time()\n'
                              'while not os.path.exists(sys.argv[2]) and time.time() - t < 900:\n    time.sleep(0.05)\nsys.exit(int(sys.argv[3]))\n')
        mode = {'fn': 1, 'code': '0'}
        stages = {'F1': Stage('F1', lambda c: [Step('file', fn=lambda cx: 'missing file x' if mode['fn'] else None),
                                               Step('slow', argv=[slow, mark, end, mode['code']])], text='t\n## EXIT line\nx\n')}

        def go(*argv):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = main(['-d', tmp] + list(argv), stages=stages)
            return code, buf.getvalue().strip()
        go('init', 'zed')
        for _ in range(3):
            code, text = go('check')
        want(code == 1 and load(tmp)['attempts']['F1'] == 0 and not load(tmp)['parked'] and 'not counted' in text, 'probing check calls counted or parked: %s' % text)
        mode['fn'] = 0
        code, text = go('check', '--timeout', '5')          # a short check is not a quick look: it starts nothing
        want(code == 2 and 'nothing was started' in text and not os.path.exists(mark) and not load(tmp)['pending'],
             'check --timeout 5 started a step: %s' % text)
        globals()['CHECK_MIN_START'] = 0                   # the rest polls a step this test started with a short wait
        code, text = go('check', '--timeout', '1')
        want(code == 124 and load(tmp)['pending'] and load(tmp)['pending'].get('pid'), 'a slow step did not leave `pending` saved: %s' % text)
        for _ in range(600):                               # a busy PC takes more than a second to start the step's own Python
            if _status(load(tmp)['pending']['log']):
                break
            time.sleep(0.1)
        code, text = go('check', '--timeout', '1')
        want(code == 124 and 'elapsed' in text, 'the running line has no elapsed time: ' + text)
        want('elapsed 1m' in _progress(os.path.join(tmp, 'no such.log'), time.time() - 61) and _progress(os.path.join(tmp, 'no such.log')) == 'no status yet',
             'a step whose status file is not there yet has no elapsed time')
        want('goes on with this step where it is, and step 1 stays done' in text and kept_line(0).endswith('where it is')
             and 'steps 1-3 stay done' in kept_line(3), 'the running line does not say the stage resumes: ' + text)
        import hashlib
        with __import__('tempfile').TemporaryDirectory() as zroot:      # a release zip: the own-files test reads MANIFEST.json
            os.makedirs(os.path.join(zroot, 'nexclash'))
            for name, body in (('nexclash/a.py', b'a'), ('nexclash/gone.py', b'g')):
                open(os.path.join(zroot, name), 'wb').write(body)
            json.dump({'files': {'nexclash/a.py': hashlib.md5(b'a').hexdigest(), 'nexclash/gone.py': hashlib.md5(b'g').hexdigest()}},
                      open(os.path.join(zroot, 'MANIFEST.json'), 'w'))
            open(os.path.join(zroot, 'nexclash', 'zed.py'), 'wb').write(b'new')
            want(foreign_files('zed', *manifest_diff(zroot)) == [], 'release zip: a new own file fails the own-files test')
            open(os.path.join(zroot, 'nexclash', 'a.py'), 'wb').write(b'changed')
            os.remove(os.path.join(zroot, 'nexclash', 'gone.py'))
            zbad = ' '.join(foreign_files('zed', *manifest_diff(zroot)))
            want('nexclash/a.py' in zbad and 'nexclash/gone.py' in zbad, 'release zip: a changed or removed shared file passes: ' + zbad)
        want(slug_from_name('Spellbound (1985)(Mastertronic)[a].z80') == 'spellbound_1985_mastertronic', 'name from a database-style file name')
        want(slug_from_name('my game.sna') == 'my_game' and slug_from_name('[x].z80') == '', 'name from a plain or empty file name')
        want(len(slug_from_name('A' + ' very long title' * 9 + '.z80')) <= 48, 'a long file name not cut')
        want(OUT_NAME.match('Spellbound (1985)(Mastertronic)') and not OUT_NAME.match('a/b') and not OUT_NAME.match('..\\x'), 'output name rule')
        with __import__('tempfile').TemporaryDirectory() as nt:
            snap = os.path.join(nt, 'My Game (1985)(Acme).z80')
            open(snap, 'wb').write(bytes(6) + b'\x01\x80' + bytes(32))
            want(snapshot_machine(snap) == '48k', 'a version 1 .z80 not read as 48K')
            cx = {'run': {'snapshot': snap, 'name': 'Other Name (1985)'}, 'rundir': os.path.join(nt, 'run')}
            made = build_snapshot(cx)
            want(os.path.basename(made) == 'Other Name (1985).z80' and open(made, 'rb').read() == open(snap, 'rb').read() and os.path.exists(snap),
                 'a chosen output name is not a same-bytes copy beside the untouched file')
            want(build_snapshot({'run': {'snapshot': snap}, 'rundir': nt}) == snap, 'no chosen name: the user file is not used as is')
            want(os.path.basename(_nxc_report(cx)) == 'Other Name (1985)_report.txt', 'report path ignores the chosen name')
        fake = {0x8E7B: 'LD (HL),A', 0x9938: 'XOR (HL)', 0x9000: 'INC H'}.get
        okl = '- Routine 0x9938: figure plotter. Evidence: 0x9938 `xor (hl)`\n- Routine 36475: character printer. Evidence: 0x8E7B LD (HL),A\n'
        want(routine_problems(okl, fake) is None, 'true routine evidence refused: %s' % routine_problems(okl, fake))
        want('needs a line per routine' in routine_problems('- Chosen: x\n', fake), 'a plan without routine lines passed')
        want('snapshot holds' in routine_problems('- Routine 0x9938: figure plotter. Evidence: 0x9938 LD (HL),A\n', fake), 'evidence that is not in the snapshot passed')
        want('not one of' in routine_problems('- Routine 0x9938: sprite thing. Evidence: 0x9938 XOR (HL)\n', fake), 'an unknown role passed')
        want('touches no memory' in routine_problems('- Routine 0x9000: other. Evidence: 0x9000 INC H\n', fake), 'evidence that touches no memory passed')
        fake2 = {0x7D14: 'RLD', 0x7D20: 'PUSH DE'}.get           # RLD writes (HL); a PUSH run fills or copies the screen
        want(routine_problems('- Routine 0x7D14: screen copier. Evidence: 0x7D14 RLD\n- Routine 0x7D20: rectangle filler. Evidence: 0x7D20 PUSH DE\n',
                              fake2) is None, 'RLD / PUSH evidence refused as touching no memory')
        want('reads figure plotter from a code signature (read the code)' in _call_sites({'routines': [{'routine': 9, 'pixel_bytes': 5, 'role': 'figure plotter', 'not_reached': [7]}]})[0][2]
             and 'role unknown' in _call_sites({'routines': [{'routine': 9, 'pixel_bytes': 5, 'role': 'unknown', 'not_reached': [7]}]})[0][2],
             'an open call states the survey\'s role as a fact, or names "unknown" as a role')
        want(_same_op('LD (23695),A', 'LD (0x5C8F),A') and not _same_op('LD (23695),A', 'LD (0x5C8E),A'), 'number spelling in evidence')
        want(controls_question({'inputs': 'none responded'}, None) and not controls_question({'inputs': 'none responded'}, 'Q A')
             and not controls_question({'inputs': 'Q A O P'}, None) and not controls_question({'inputs': 'none responded'}, 'unknown'),
             'the controls question: asked only when no key responded and the user gave none')
        want('--keys typed' in controls_question({'inputs': 'none responded'}, None) and 'CS+0' in controls_question({'inputs': 'none responded'}, None),
             'the controls question does not offer typed words or chords')
        cd = tempfile.mkdtemp(prefix='runner_selfcheck_')          # bulk `Controls` answers the controls question
        try:
            os.makedirs(os.path.join(cd, 'discover'))
            json.dump({'inputs': 'none responded'}, open(os.path.join(cd, 'discover', 'machine.discover.json'), 'w'))
            cc = {'slug': 'zed', 'rundir': cd, 'run': {}, 'report': []}
            try:
                _a0_controls(cc)
                asked = False
            except Need:
                asked = True
            saved_bulk = globals()['_bulk']
            globals()['_bulk'] = lambda ctx: {'keys': {'Controls': "the game's own keys"}}
            try:
                got = _a0_controls(cc)
            finally:
                globals()['_bulk'] = saved_bulk
            want(asked and got is None and any('controls by standing answers' in x for x in cc['report']),
                 'bulk Controls standing answer: asked %s, %r %r' % (asked, got, cc['report']))
        finally:
            shutil.rmtree(cd, ignore_errors=True)
        m = [0] * 0x10000
        m[0x8000:0x8003], m[0x8010:0x8013], m[0x8020:0x8023] = [0xCD, 0x38, 0x99], [0xCA, 0x38, 0x99], [0x21, 0x38, 0x99]
        m[0x8030:0x8033], m[0x8040:0x8044], m[0x8050:0x8054] = [0x32, 0x38, 0x99], [0xED, 0x5B, 0x38, 0x99], [0xFD, 0x22, 0x38, 0x99]
        want([x[1:] for x in refs(m, 0x9938)] == [('code ref', 'CALL 0x9938'), ('code ref', 'JP Z, 0x9938'), ('immediate', 'LD HL,0x9938'),
                                                 ('data write', 'LD (0x9938),A'), ('data read', 'LD DE,(0x9938)'), ('data write', 'LD (0x9938),IY')],
             'refs: %s' % refs(m, 0x9938))
        want(refs(m, 0x8031, smc=[[0x8030, 1, 0x7000]])[-1][1] == 'self-modifying operand', 'refs: a written operand byte')
        want(hex_operands('LD (24343),A') == 'LD (0x5F17),A' and hex_operands('LD A,255') == 'LD A,255' and hex_operands('JR 39224') == 'JR 0x9938',
             'dis prints addresses in hex')
        want('refs ADDR' in TOOLS_TEXT and 'dis LO-HI' in TOOLS_TEXT, 'the tools block names dis and refs')
        with __import__('tempfile').TemporaryDirectory() as et:          # B1: an engine that refuses the snapshot stops before the build
            sp = os.path.join(et, 'g.z80')
            open(sp, 'wb').write(bytes(6) + b'\x00\x80' + bytes(22) + bytes(49152))   # a version 1 .z80, uncompressed
            mods = {k: __import__('types').ModuleType('nexclash.' + k) for k in ('zed', 'other')}
            want(engine_accepts('zed', sp, lambda s: mods['zed']) is None and 'engine other' in (engine_accepts('zed', sp, lambda s: mods['other']) or '')
                 and 'generic path' in (engine_accepts('zed', sp, lambda s: None) or ''), 'B1: the engine-accepts test is wrong')
            want(any(s_.fn is _b1_accepts for s_ in b1({'slug': 'zed', 'rundir': 'F', 'preview': True, 'run': {'snapshot': sp, 'rzx': 'g.rzx'}})),
                 'B1 does not test that the engine accepts the snapshot before the counted build')
        want(base_refs()[:2] == ['origin/main', 'main'] and base_refs()[2:] == ['v' + open(os.path.join(ROOT, 'VERSION')).read().strip()],
             'a clone of a release tag has no own-files base: %r' % base_refs())
        sys.path.insert(0, ROOT)
        from nexclash import sitetable
        want([sitetable.machine_of(type('S', (), d)()) for d in ({'is128': False}, {'is128': True}, {'machine': '48K'}, {})]
             == ['48K', '128K', '48K', None], 'site table check: the converter\'s snapshot (is128) gave no machine')
        want(site_name_clash(['local.figure.player', 'local.figure.player.gfx', 'main.loop']) and not site_name_clash(['a.b', 'a.bc', 'main.loop']),
             'site name prefix clash')
        want(own_rule_lines('WARNING zed shallow\nnexclash/zed.py:12: literal 0x4000\nnexclash/other.py:3: x\n', 'zed') == ['nexclash/zed.py:12: literal 0x4000'],
             'own rule lines')
        want(NOT_DONE.search('not used: measured cost not yet taken (B2), 90 bytes') and not NOT_DONE.search('not used, CPU 90 bytes a frame'),
             'a blitter line that says not yet')
        rows_ = [{'id': 'a', 'kind': 'pitfall', 'claim': 'A', 'stage': ['B1']}, {'id': 'b', 'kind': 'fact', 'claim': 'B', 'stage': ['B1'], 'facts': {'machine': '128K'}},
                 {'id': 'c', 'kind': 'fact', 'claim': 'C', 'stage': ['B2']}, {'id': 'd', 'kind': 'fact', 'claim': 'D'}]
        want([l.split(':')[0] for l in stage_lessons('B1', {'machine': '48K'}, rows_)] == ['- pitfall'] and len(stage_lessons('B1', {}, rows_)) == 2
             and not stage_lessons('A0', {}, rows_), 'stage lessons: tagged, fitting the facts, this stage only')
        rk_ = [{'id': 'm', 'kind': 'method', 'claim': 'M', 'stage': ['B1'], 'level': 'demonstrated'}, {'id': 'p', 'kind': 'pitfall', 'claim': 'P', 'stage': ['B1']},
               {'id': 'g', 'kind': 'pitfall', 'claim': 'G', 'stage': ['B1', 'B2']}, {'id': 'u', 'kind': 'pitfall', 'claim': 'U', 'stage': ['B1'], 'facts': {'draw': 'direct'}},
               {'id': 'h', 'kind': 'fact', 'claim': 'H', 'stage': ['B1'], 'facts': {'xor': 'yes'}}]
        want([x.split(': ')[1][0] for x in stage_lessons('B1', {'xor': 'yes'}, rk_)] == list('HMPGU') and len(stage_lessons('B1', {}, rk_, top=2)) == 2,
             'stage lessons ranking: facts held, none unmeasured, more particular, proven by a trial, then kind')
        want(approved_ok('2026-12-15, defaults') and not approved_ok('not yet (stage 1)') and not approved_ok('<date>, <words>')
             and not approved_ok('2026-12-15'), 'the Approved: line must be a dated answer')
        for words in ('chosen by the assistant, defaults', 'standing instruction: defaults', 'the user did not object', 'keep going',
                      'answered on the user\'s behalf'):
            want(not approved_ok('2026-12-15, ' + words), 'an Approved line that is not the user\'s answer passed: ' + words)
        want(approved_ok('2026-12-15, "defaults, but outline the bullets"'), 'a real answer refused')
        for words in ('defaults; my assistant can pick the colours', 'yes, as the assistant suggested, defaults'):   # T15
            want(approved_ok('2026-12-15, ' + words), 'a real answer that names the assistant refused: ' + words)
        for words in ('yes, defaults, keep going', 'defaults are fine; keep going', 'looks right, keep going'):   # T16 review
            want(approved_ok('2026-12-15, ' + words), 'a real answer with "keep going" in it refused: ' + words)
        for words in ('keep going.', 'the user said "keep going"', 'Keep going!'):
            want(not approved_ok('2026-12-15, ' + words), 'an answer that is only "keep going" passed: ' + words)
        want(not approved_ok("2026-12-15, the assistant's choice: defaults"), 'an assistant\'s choice passed as the user\'s answer')
        for role in ('rectangle filler', 'pixel plotter', 'back buffer writer', 'erase', 'scroller'):
            want(routine_problems('- Routine 0x9938: %s. Evidence: 0x9938 XOR (HL)\n' % role, fake) is None, 'role refused: ' + role)
        a1page = ' '.join(open(os.path.join(ROOT, PAGES, 'A1.md'), encoding='utf-8').read().split())
        want('role: %s' % ', '.join(ROLES) in a1page, 'docs/stages/A1.md does not list the Routine roles as ROLES has them')
        want('rectangle filler:' in routine_problems('- Routine 0x9938: blob. Evidence: 0x9938 XOR (HL)\n', fake), 'roles not explained')
        a1s = ' '.join(s_.show for s_ in a1({'slug': 'zed'})) + ' '.join(s_.show for s_ in b1({'slug': 'zed', 'rundir': 'F', 'preview': True, 'run': {
            'snapshot': 'g.z80', 'rzx': 'g.rzx'}}))
        want(a1s.count('Release zip') + a1s.count('release zip') >= 2, 'a git-only step does not say what a release zip user does')
        sv = [s_ for s_ in a0({'slug': 'zed', 'rundir': 'F', 'stage': 'A0', 'preview': True, 'run': {'snapshot': 'g.z80', 'rzx': 'g.rzx'}})
              if s_.argv and s_.argv[:2] == ['-m', 'nexclash.survey']]
        want(sv and sv[0].once, 'the A0 survey runs again on every check (it must run once)')
        want('check --timeout 540' in text and ' watch' in text, 'the running line does not say how to wait cheaply: ' + text)
        code, text = go('watch', '--once')
        want(code == 0 and '.log' in text, 'watch --once did not show the running step log: ' + text)
        open(end, 'w').close()
        code, text = go('check', '--timeout', '300')
        want(code == 0 and open(mark).read() == 'x', 'a slow step was started twice (%s starts)' % len(open(mark).read()))
        # killed step: exit 143 -> 124 KILLED, no attempt, then it starts again
        run = load(tmp)
        run.update(stage='F1', parked=None, pending=None)
        save(tmp, run)
        mode.update(code='143')
        code, text = go('check', '--timeout', '300')
        want(code == 124 and text.startswith('KILLED') and load(tmp)['attempts']['F1'] == 0, 'a killed step counted as an attempt: %s' % text)
    except Exception as e:
        bad.append('runner crashed: %r' % e)
    finally:
        globals()['CHECK_MIN_START'] = 30
        shutil.rmtree(tmp, ignore_errors=True)
    # a crash inside the toolkit's own code is no attempt, twice in a row too; the game's own module crashing is one
    saved_root, tmp = globals()['ROOT'], tempfile.mkdtemp(prefix='runner_selfcheck_')
    try:
        for name in ('nexclash/shared', 'tools/probes/zed_probe'):               # shared code, and a file of the game's own
            os.makedirs(os.path.dirname(os.path.join(tmp, name)), exist_ok=True)
            open(os.path.join(tmp, name + '.py'), 'w').write('def go(x):\n    return x.ram\n\ngo(None)\n')
        shutil.copyfile(os.path.join(saved_root, 'tools', 'run_logged.py'), os.path.join(tmp, 'tools', 'run_logged.py'))
        which = {'mod': 'nexclash/shared'}
        stages = {'F1': Stage('F1', lambda c: [Step('crash', argv=[os.path.join(tmp, which['mod'] + '.py')])], text='t\n## EXIT line\nx\n')}
        globals()['ROOT'] = tmp
        rd = tempfile.mkdtemp(prefix='runner_selfcheck_')        # the run folder outside the checkout, as init wants

        def go(*argv):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = main(['-d', rd] + list(argv), stages=stages)
            return code, buf.getvalue().strip()
        go('init', 'zed')
        for _ in range(2):
            code, text = go('check', '--timeout', '30')
        run = load(rd)
        want(code == NOT_COUNTED and text.startswith('TOOLKIT FAULT F1') and 'nexclash/shared.py:2' in text and run['attempts']['F1'] == 0
             and not run['parked'] and "'NoneType' object has no attribute 'ram'" in text,
             'a toolkit crash counted as an attempt or parked: %s %s' % (code, text[:300]))
        which['mod'] = 'tools/probes/zed_probe'
        code, text = go('check', '--timeout', '30')
        want(code == 1 and '[counted: failed attempt 1' in text, 'a crash in the game\'s own module was not counted: ' + text[:200])
        tb = ['Traceback (most recent call last):', '  File "%s", line 9, in f' % os.path.join(tmp, 'nexclash', 'shared.py')]
        want(toolkit_crash(tb + ['ValueError: original bytes differ'], 'zed', tmp) is None
             and toolkit_crash(tb + ['KeyError: 5'], 'zed', tmp) == 'KeyError: 5 (nexclash/shared.py:9)'
             and toolkit_crash(['  File "/elsewhere/x.py", line 1, in f', 'KeyError: 5'], 'zed', tmp) is None
             and toolkit_crash(['Traceback (most recent call last):', '  File "/elsewhere/x.py", line 1', 'KeyError: 5'], 'zed', tmp) is None,
             'toolkit_crash: a refusal, a crash outside the checkout or a log with no traceback read as a toolkit fault')
        os.makedirs(os.path.join(tmp, 'docs', 'records'), exist_ok=True)
        os.makedirs(os.path.join(tmp, 'asm'), exist_ok=True)
        rp, hp = os.path.join(tmp, 'docs', 'records', 'zed.json'), os.path.join(tmp, 'asm', 'zed_hooks.asm')
        open(rp, 'w').write('{}'); open(hp, 'w').write('x')
        os.utime(rp, (1000, 1000)); os.utime(hp, (2000, 2000))
        md5l = ['OK   zed rebuild a.nex', 'FAIL zed rebuild zed_sprites.nex (got %s)' % ('ab' * 16)]
        st1 = stale_record(md5l, 'zed', tmp)
        st2 = stale_record(md5l + ['FAIL zed boot: planted'], 'zed', tmp)
        os.utime(hp, (500, 500))
        want(st1 and 'asm/zed_hooks.asm' in st1 and st2 is None and stale_record(md5l, 'zed', tmp) is None,
             'stale_record (A164): an output-MD5 fail after a build change counted, or another fail / an unchanged build not counted: %r %r' % (st1, st2))
        # stale generated views: refused by the file test before any counted run, no attempt spent (ant_attack, mikie B2);
        # with fresh views a real record mismatch (an output MD5 the record does not hold, no build change) still counts
        views = {'stale': ['STATUS.md', os.path.join('docs', 'VERIFICATION.md')]}
        mark = os.path.join(tmp, 'started')
        md5_fail = os.path.join(tmp, 'tools', 'md5_fail.py')
        open(md5_fail, 'w').write('open(%r, "a").write("x")\nprint(%r)\nraise SystemExit(1)\n' % (mark, md5l[1]))
        stages['F1'] = Stage('F1', lambda c: [Step(VIEWS_STEP, fn=lambda c2: _views_fresh(c2, check=lambda: views['stale'])),
                                              Step('rebuild', argv=[md5_fail])], text='t\n## EXIT line\nx\n')
        rd2 = tempfile.mkdtemp(prefix='runner_selfcheck_')
        rd_was, rd = rd, rd2
        try:
            go('init', 'zek')                    # zed has a record here now: a taken slug
            open(os.path.join(tmp, 'docs', 'records', 'zek.json'), 'w').write('{}')     # the record, newer than any build input
            code, text = go('check', '--timeout', '30')
            run = load(rd)
            want(code == 1 and '[not counted' in text and 'docs/VERIFICATION.md' in text and 'nexclash.records views' in text
                 and run['attempts'].get('F1', 0) == 0 and not os.path.exists(mark),
                 'stale views: the check counted an attempt or started a run: %s %s' % (code, text[:300]))
            views['stale'] = []
            code, text = go('check', '--timeout', '30')
            want(code == 1 and '[counted: failed attempt 1' in text and os.path.exists(mark),
                 'fresh views and a wrong output MD5 (no build change) was not a counted fail: %s %s' % (code, text[:300]))
        finally:
            rd = rd_was
            shutil.rmtree(rd2, ignore_errors=True)
    except Exception as e:
        bad.append('runner crashed: %r' % e)
    finally:
        globals()['ROOT'] = saved_root
        shutil.rmtree(tmp, ignore_errors=True)
        shutil.rmtree(rd, ignore_errors=True)
    # a tape where a snapshot belongs is refused at init (nothing made) and at check --snapshot, with what to give instead
    t2 = tempfile.mkdtemp(prefix='runner_selfcheck_')
    try:
        tape, tzx = os.path.join(t2, 'Some Game.tap'), os.path.join(t2, 'other.z80')
        open(tape, 'wb').write(bytes([19, 0, 0]) + bytes(19))
        open(tzx, 'wb').write(b'ZXTape!\x1a\x01\x14')
        with contextlib.redirect_stdout(io.StringIO()) as o:
            c1 = main(['-d', os.path.join(t2, 'a'), 'init', '--snapshot', tape])
            c2 = main(['-d', os.path.join(t2, 'b'), 'init', 'zed', '--snapshot', tzx])
            main(['-d', os.path.join(t2, 'c'), 'init', 'zed'])
            c3 = main(['-d', os.path.join(t2, 'c'), 'check', '--snapshot', tape])
        out = o.getvalue()
        want(c1 == c2 == c3 == 2 and not load(os.path.join(t2, 'a')) and not load(os.path.join(t2, 'b'))
             and not (load(os.path.join(t2, 'c')) or {}).get('snapshot') and out.count('is a tape, not a snapshot') == 1
             and out.count('No game was started here') == 2 and 'nexclash.py load' in out, 'an unloadable tape given as the snapshot was accepted: ' + out[:300])
        from nexclash import formats as fm
        from nexclash.tape2snap import CODE, _tape as made_tape
        for n_, d_, ok_ in (('Good Tape.tap', made_tape(CODE), True), ('Foreign.z80', fm.made_z80(CODE, 7, 0x10, 4), True), ('Disk.scl', b'SINCLAIR' + bytes(9), False)):
            p_, f_ = os.path.join(t2, n_), os.path.join(t2, 'x_' + n_[:4])
            open(p_, 'wb').write(d_)
            with contextlib.redirect_stdout(io.StringIO()) as o:
                c1 = main(['-d', f_, 'init', 'zed', '--snapshot', p_])
            r_ = load(f_) or {}
            want((c1 == 0) is ok_ and bool(r_) is ok_ and (not ok_ or (os.path.isfile(r_['snapshot']) and r_['snapshot'].startswith(os.path.join(f_, 'start'))
                 and r_['given'] == [p_])) and open(p_, 'rb').read() == d_, 'init from %s: %s' % (n_, o.getvalue()[:300]))
    finally:
        shutil.rmtree(t2, ignore_errors=True)
    t2 = tempfile.mkdtemp(prefix='runner_selfcheck_')
    try:
        with contextlib.redirect_stdout(io.StringIO()) as o:
            c1 = main(['-d', t2, 'init', 'zed'])
            c2 = main(['-d', os.path.join(t2, 'b'), 'init', 'zed', '--start', 'B1'])
            c3_ = main(['-d', os.path.join(t2, 'c'), 'init', 'zed', '--start', 'Z9'])
            c4 = main(['-d', os.path.join(t2, 'd'), 'init', 'zed', '--snapshot', os.path.join(t2, 'nope.z80')])
        want((load(t2) or {}).get('stage') == 'A0' and (load(os.path.join(t2, 'b')) or {}).get('stage') == 'B1' and c1 == c2 == 0 and c3_ == 2 and c4 == 2,
             'init: default start is not A0, --start B1 does not work, or a bad start / missing snapshot was accepted')
    finally:
        shutil.rmtree(t2, ignore_errors=True)
    import run_logged
    # a step's final status must land even while a reader (the progress line, a --wait poll) holds the status file open:
    # on Windows the rename was refused, the step read as running for good, and a check failed now and then
    import threading
    with tempfile.TemporaryDirectory() as ts:
        st_path = Path(ts) / 'x.log.status.json'
        run_logged.write_status(st_path, {'state': 'running'})
        held = open(st_path, encoding='utf-8')
        err = []
        th = threading.Thread(target=lambda: err.append(run_logged.write_status(st_path, {'state': 'completed', 'exit_code': 0})))
        th.start()
        time.sleep(0.3)
        held.close()
        th.join(15)
        want(not th.is_alive() and err == [None] and json.loads(st_path.read_text())['state'] == 'completed',
             'run_logged: the final status was lost while a reader held the status file')
    p = os.path.join(tempfile.gettempdir(), 'runner_progress_%d.log' % os.getpid())
    open(p, 'w').write('start\nsurvey: frame 3000 of 15000\nplain\n')
    txt = run_logged.progress_text(p, time.time() - 300)
    os.remove(p)
    want('elapsed 5m' in txt and 'last: plain' in txt and '20% done' in txt and '20m left' in txt, 'progress text: ' + txt)
    return bad


# --selfcheck: its parts in order, each on its own (`--part`): selftest runs them side by side (tools/sidecheck.py).
SELFCHECK_PARTS = ('core', 'looksbs', 'pacerun', 'divergence', 'controls', 'discover', 'survey', 'wholescan', 'recproof')


def selfcheck_part(name):
    """One part of the self-check. -> failures. 'core' is selfcheck(), the runner's own; the others are the modules its steps
    use: the before / after picture and GIF writer (B2 look), the pace simulator (B2 pace), test the tests (B2 divergence),
    controls as data and the machine player's key effects, the A0 survey, whole-recording scans, the A0 recording proof."""
    if name == 'core':
        return selfcheck()
    m = importlib.import_module('nexclash.' + name)
    if name == 'looksbs':
        return ['looksbs selfcheck'] if m.selfcheck() else []
    return m.selfcheck()


# commands that read or write the game's own files, which lie in the copy of the toolkit the run was begun with
TOOLKIT_CMDS = ('next', 'check', 'precheck', 'early', 'static', 'notes', 'spans', 'md5s', 'back', 'grade', 'dryrun')


def main(argv=None, stages=None):
    os.environ[stoplog.QUIET] = 'off'          # the journal of the run folder holds what its commands did
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--selfcheck', action='store_true')
    ap.add_argument('--part', choices=SELFCHECK_PARTS, help='--selfcheck: one part of it')
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument('-d', '--dir', default=None, help='folder of RUN.json and journal.jsonl (default: current folder)')
    sub = ap.add_subparsers(dest='cmd')
    p = sub.add_parser('dis', parents=[common], help='the instructions at an address of the run\'s snapshot (free; no attempt)')
    p.add_argument('addr', help='an address, or a range LO-HI')
    p.add_argument('count', nargs='?', type=int, default=24)
    p.add_argument('--out', '--to', dest='to', metavar='FILE', help='write the lines to this FILE (not an end address: give LO-HI)')
    p = sub.add_parser('player', parents=[common], help='A1: frames to find the player in; with FRAME X,Y the notes line for it (free)')
    p.add_argument('frame', nargs='?', type=int)
    p.add_argument('point', nargs='?', metavar='X,Y')
    p.add_argument('--keys', action='store_true', help='play the start keys and moves, not the recording')
    p = sub.add_parser('refs', parents=[common], help='every CALL, JP and 16-bit load of an address in the run\'s snapshot (free)')
    p.add_argument('addr')
    p.add_argument('--out', '--to', dest='to', metavar='FILE', help='write the lines to this FILE')
    p = sub.add_parser('name', parents=[common])
    p.add_argument('name', help='the name of the files made for the player, such as the title as a games database shows it')
    p = sub.add_parser('init', parents=[common])
    p.add_argument('slug', nargs='?', help='internal name; default: made from the snapshot\'s file name')
    p.add_argument('--name', help='name of the files made for the player (default: the snapshot\'s file name)')
    p.add_argument('--path', choices=('contributor', 'maintainer'), default='contributor')
    p.add_argument('--grade', choices=('alpha', 'beta'), help='alpha: three short stages; it starts, it plays, the main figures have '
                   'their colours, and it is shown as EXPERIMENTAL. beta (the default): every check')
    p.add_argument('--start', help='first stage (default A0, the true beginning); a maintainer who already has games/<slug>.md, the sites '
                   'and a branch starts at B1')
    p.add_argument('--adopt', action='store_true', help='maintainer path, --start B1 or later: resume a game whose record or engine '
                   'already exists on this branch (init refuses a taken name otherwise)')
    p.add_argument('--snapshot')
    p.add_argument('--rzx')
    p.add_argument('--clean', help='the file to process, a clean dump of the game (not from a recording): A0 proves a recording holds '
                   'it and compares the code with a snapshot taken from the recording')
    p.add_argument('--assistant', help='the session statement, as `session` takes it (optional here)')
    p.add_argument('--model')
    p.add_argument('--start-key', help=START_KEY_HELP)
    p = sub.add_parser('session', parents=[common], help='state this session\'s assistant and model once; every journal line carries them')
    p.add_argument('--assistant', help='the assistant program, as it names itself')
    p.add_argument('--model', help='the model it runs, as the assistant names it')
    p.add_argument('--tokens', type=int, help='tokens this session used so far: only a number the user gives, never an estimate')
    p = sub.add_parser('report', parents=[common], help='stage by model from journals: runs, passes, attempts, early stops, time')
    p.add_argument('paths', nargs='*', help='journal.jsonl files, contribution zips, or folders searched for them (default: -d FOLDER)')
    p.add_argument('--models', action='store_true', help='print the rows in the shape of docs/stage_models.json')
    p.add_argument('--into', nargs='?', const=os.path.join(ROOT, MEASURED), metavar='FILE',
                   help='merge those rows into this stage_models.json-shaped file (same stage, model and result: replaced); '
                        'with no FILE, docs/stage_models.json, which `next` reads')
    p = sub.add_parser('next', parents=[common])
    p.add_argument('--lessons', action='store_true', help='list every lesson card that fits the stage, not the first six')
    p.add_argument('--start-key', help=START_KEY_HELP)
    p = sub.add_parser('check', parents=[common])
    p.add_argument('--snapshot')
    p.add_argument('--rzx')
    p.add_argument('--clean', help='A0: the file to process, a clean dump of the game: a recording must hold it (proved by content)')
    p.add_argument('--keys', help='A0, when asked: the game\'s controls in the user\'s words, e.g. "Q A O P SPACE", "kempston" or "unknown"')
    p.add_argument('--timeout', type=float, default=90, help='seconds to wait for the steps, all together (default 90; at least %d when a step would start; a step keeps running, check again)' % CHECK_MIN_START)
    p.add_argument('--rerun', action='store_true', help='also repeat the expensive steps an earlier attempt of this stage passed')
    p.add_argument('--start-key', help=START_KEY_HELP)
    p = sub.add_parser('unpark', parents=[common])
    p.add_argument('--reason', required=True, help='what will be different this time (the user decides; not a throwaway line)')
    p.add_argument('--user-words', required=True, help="the user's own reply, quoted")
    p = sub.add_parser('giveback', parents=[common], help='one counted check back, once a game, when a merged toolkit fix proves the checker failed it')
    p.add_argument('--pr', type=int, required=True, help='the merged fix')
    p.add_argument('--proof', required=True, help='what was run on the failed build, and that it passes now')
    p.add_argument('--attempt', type=int, help='which counted failure of the stage (default: the last)')
    p = sub.add_parser('back', parents=[common], help='go back to an earlier stage after a wrong pass (journaled with the reason; not while parked)')
    p.add_argument('--to', required=True, help='the stage to run again, e.g. B2')
    p.add_argument('--reason', required=True, help='why the pass was wrong (not a throwaway line)')
    p = sub.add_parser('dryrun', parents=[common], help='try the pace inputs in the simulator: the pass runs often after the start keys '
                       '(free; no attempt; the notes\' lines unless given)')
    p.add_argument('--start', help='start keys, e.g. "SPACE then ENTER", "K:FIRE then 0" or "5-9:ENTER; 40-47:ENTER"')
    p.add_argument('--keys', help='held keys, comma separated (default: the notes\' `Pace keys`, else K:LEFT,K:FIRE)')
    p.add_argument('--pass', help='the pass address, 0xA432 or A432')
    p.add_argument('--frames', type=int, help='frames after the start keys (default 600)')
    p.add_argument('--no-build', action='store_true', help='the original only (not FOLDER/out\'s build)')
    p = sub.add_parser('precheck', parents=[common], help='free, never counted: the dry runs, a JNext reach probe of every .nex, the '
                       'pace and the bulk look on FOLDER/out\'s build, step by step; bulk B2 check asks for a pass on its build')
    p.add_argument('--nex', nargs='+', help='the build to check (copied into FOLDER/out first)')
    p.add_argument('--verify', action='store_true', help='first run B2\'s %s- and %s-frame quick verifies (free) and check their build' % (PRECHECK_SHORT, PRECHECK_VERIFY))
    p.add_argument('--anyway', action='store_true', help='run the emulator steps even after a FAIL of the notes and file tests')
    p.add_argument('--only', choices=ONLY, help='that step alone on FOLDER/out\'s build, while you work on its line; it never counts as the precheck `check` asks for')
    p = sub.add_parser('stop', parents=[common], help='stop this stage early: no attempt spent, journaled, hand-over section in RESUME.md')
    p.add_argument('--reason', required=True, help='why this session stops (not a throwaway line)')
    p.add_argument('--done', required=True, help='what is done and proven by a run')
    p.add_argument('--unproven', required=True, help='what is believed but not yet proven')
    p.add_argument('--corrections', default='', help='earlier notes found wrong (default: none)')
    p.add_argument('--next-step', required=True, help='the exact next step (a command or a file and line)')
    sub.add_parser('status', parents=[common])
    sub.add_parser('static', parents=[common], help='B1 / B2: every notes, record and source test of check and precheck, alone (no '
                   'emulator, no verify; nothing written)')
    p = sub.add_parser('notes', parents=[common], help='A1 / B1 / B2: every notes problem of the stage at once (free; nothing written '
                       'or counted)')
    p.add_argument('stage', nargs='?', help='A1, B1 or B2 (default: the run\'s stage)')
    sub.add_parser('spans', parents=[common], help='B1\'s hook span step alone, on FOLDER/out\'s build (free)')
    p = sub.add_parser('md5s', parents=[common], help='rebuild by the full build command and compare the record\'s .nex MD5s (seconds to '
                       'minutes); --write puts the right ones in')
    p.add_argument('--write', action='store_true')
    p = sub.add_parser('early', parents=[common], help='the finished .nex files started from their title in the emulator: play reached, '
                       'not blank or frozen, sprites on (free)')
    p.add_argument('--nex', nargs='+', help='the files (default: FOLDER/out\'s plain and sprite build)')
    p = sub.add_parser('mode', parents=[common], help='single (default: the user answers each game) or bulk (the owner\'s standing answers; docs/BULK.md)')
    p.add_argument('mode', choices=('single', 'bulk'))
    p.add_argument('--answers', help='bulk: the owner\'s standing answers file (`- Standing answers: YYYY-MM-DD, <their words>`)')
    p = sub.add_parser('grade', parents=[common], help='grade beta: turn an alpha run into a beta run, from the first thing the alpha left out; '
                       'grade alpha: only before the first check')
    p.add_argument('grade', choices=('alpha', 'beta'))
    sub.add_parser('move', parents=[common], help='go on with this copy of the toolkit, on purpose, when the run was begun with another one (its files '
                   'must be here)')
    p = sub.add_parser('batch-report', parents=[common], help='one report and one before / after gallery for many runner folders')
    p.add_argument('paths', nargs='*', help='runner folders, or folders searched for them (default: -d FOLDER)')
    p.add_argument('-o', '--out', help='folder for batch_report.md and batch_gallery.html (default: -d FOLDER)')
    p = sub.add_parser('watch', parents=[common], help='for the user, in a second terminal: progress of the running step, a dot every few seconds')
    p.add_argument('--every', type=float, default=5, help='seconds between looks (default 5)')
    p.add_argument('--minutes', type=float, default=0, help='stop after this long (default: until Ctrl+C)')
    p.add_argument('--once', action='store_true', help='one look, then exit')
    p = sub.add_parser('ownfiles')
    p.add_argument('--slug', required=True)
    p.add_argument('--base', help='git ref to diff against (default: the merge base with origin/main)')
    top = argparse.ArgumentParser(add_help=False)
    top.add_argument('-d', '--dir', default=None)
    pre, rest = top.parse_known_args(argv)
    a = ap.parse_args(rest)
    a.dir = pre.dir
    if a.selfcheck:
        r = [x for n in ([a.part] if a.part else SELFCHECK_PARTS) for x in selfcheck_part(n)]
        for x in r:
            print('FAIL ' + x)
        print('runner selfcheck%s: %s' % (' part ' + a.part if a.part else '', 'FAIL' if r else 'PASS'))
        return 1 if r else 0
    if not a.cmd:
        ap.print_help()
        return 2
    if a.cmd == 'ownfiles':
        return cmd_ownfiles(a)
    a.dir = os.path.abspath(a.dir or os.getcwd())
    if stages is None:                               # chosen once, here: a run's grade decides its stages
        stages = ALPHA_STAGES if getattr(a, 'grade', None) == 'alpha' and a.cmd == 'init' or _is_alpha(load(a.dir)) else STAGES
    if a.cmd in TOOLKIT_CMDS:
        run = load(a.dir)
        why = other_copy(run, a.dir, note=a.cmd in ('next', 'check', 'early', 'back', 'grade')) if run else None
        if why:
            print('%s: %s' % (a.cmd, why))
            return 2
    if a.cmd in ('check', 'precheck', 'early'):
        return locked({'check': cmd_check, 'precheck': cmd_precheck, 'early': cmd_early}[a.cmd], a, stages)
    return {'init': cmd_init, 'next': cmd_next, 'check': cmd_check, 'unpark': cmd_unpark, 'giveback': cmd_giveback, 'status': cmd_status, 'watch': cmd_watch, 'name': cmd_name, 'dis': cmd_dis, 'player': cmd_player, 'refs': cmd_refs, 'stop': cmd_stop,
            'session': cmd_session, 'report': cmd_report, 'mode': cmd_mode, 'grade': cmd_grade, 'batch-report': cmd_batch_report, 'back': cmd_back,
            'dryrun': cmd_dryrun, 'precheck': cmd_precheck, 'move': cmd_move,
            'static': cmd_static, 'notes': cmd_notes, 'md5s': cmd_md5s,
            'spans': cmd_spans}[a.cmd](a, stages)


if __name__ == '__main__':
    sys.exit(main())
