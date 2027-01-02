"""Bulk mode of the stage runner (tools/runner.py): many games, no stop for the owner at A1 or B2.

Two modes, chosen per runner folder (RUN.json `mode`):
- single (the default): A1 waits for the user's `- Approved:` line, B2 for their `- Look:` line. Unchanged.
- bulk (`runner.py -d FOLDER mode bulk --answers FILE`): the owner's STANDING ANSWERS file stands in for the A1 answer, and
  automatic picture checks stand in for the B2 look. Anything the answers do not cover PARKS the game (check exits 4) with
  the open question in FOLDER/QUESTIONS.md; a B2 pass is "look owed": no hand-in or merge until the owner's `- Look:` line.

The standing answers file is the owner's, in their words, dated (docs/BULK.md):
    - Standing answers: YYYY-MM-DD, <their words, read as an A1 answer: "defaults", "change 3 ...">
    - Effects: <words>    - See-through: <words>    - Outlines: no | yes ...    - Colour differs: <words>
    - Colour none: <words>    - Unconvertible: <words>    - Pace threshold: 0.96
    - Controls: <words, e.g. the game's own keys>    - Conversion adds: <words, e.g. SD save, pause menu, speed option>  (A0)
A key that is absent has no standing answer: a game that needs it parks. A pace threshold below PACE_MIN is raised to it
(the owner's minimum); a build that passes below SPEED_FULL is flagged for a speed revisit (runner `status` lists it).

Pure functions on text and pictures; the runner reads the files. capture() runs both builds in the toolkit's simulator.
`selfcheck()` runs in `python tools/runner.py --selfcheck`.
"""
import bisect
import glob
import hashlib
import html
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:                 # run as a tool: the toolkit's own package (nexclash.looksbs, pacerun) is found
    sys.path.append(ROOT)

ANSWERS_KEY = 'Standing answers'
# the A1 "always ask" items: the notes' `- Design asks:` word -> the answers file key that answers it
ASKS = {'effects': 'Effects', 'see-through': 'See-through', 'outlines': 'Outlines', 'colour differs': 'Colour differs',
        'colour none': 'Colour none', 'unconvertible': 'Unconvertible', 'items': 'Items'}
SETTLED = ('see-through', 'outlines', 'items')   # the owner's rules of 2026-12-21/22 answer these (docs/BULK.md): never a park
# A0 questions a standing answer may cover: the controls question (no key the machine tried did anything: the game's own
# keys as the machine found them, no question) and what a conversion adds (a "not suitable" decision, no clash or no
# moving figure, is rewritten as a conversion: any game can be improved, owner 2026-12-20)
A0_KEYS = {'controls': 'Controls', 'conversion adds': 'Conversion adds'}
# words in the Observations or the Patch plan that mean an ask the plan did not declare (read wide: a park is seen)
# (see-through is no hint since 2026-12-21: solid inside the mask is the default, see-through only an explicit option)
HINTS = {'effects': r'\b(?:bullets?|explosions?|particles?|beams?|missiles?|lasers?)\b'}
from nexclash.common import PACE_MIN    # the owner's pace minimum; a lower standing answer is raised to it
PACE_DEFAULT = PACE_MIN
SPEED_FULL = 1.00
PACE_FAST = 1.02            # above this the game runs faster than the original (pacerun.FAST): flagged, not a fail
FAST_KEY = 'Runs fast'            # a build below this passes (at PACE_MIN or more) with a speed revisit flag
REVISIT = 'Speed revisit'
ROOM_MATCH = 0.75            # attribute cells that agree, before against after, for "the same room"
ROOM_CHANGE = 0.5            # below this between two moments of one side: a new room
ROOM_EDGE = 0.1              # the two sides' shares this close: the same change (two rooms with about half their cells alike: 0.499 and 0.501)
RESTART = 150                # frames with no `Pace pass` after play began: the game left play (game over, title), and
#                              the look presses the start keys again (pressed once, the two sides sat in different screens)
COLOUR_TOL = 40              # largest channel difference to the nearest Spectrum colour
RECORD = 'Approved by standing answers of'
OWED = 'Look owed'


def field(text, key):
    """The text after `key:` on the last line that has it (bullet dashes allowed), '' when none (runner._note_line)."""
    got = ''
    for line in (text or '').replace('\r\n', '\n').splitlines():
        m = re.match(r'\s*(?:[-*]\s*)?%s:\s*(.*)$' % re.escape(key), line, re.I)
        if m:
            got = m.group(1).strip()
    return got


# --- the original of the comparisons: a game that loads from tape (`- Pace original: plain: <why>`) ----------------------
PACE_ORIGINAL = 'Pace original'
TAPE_LOADER = 0x0556, 0x05FF                     # not-address: the 48K ROM's LD-BYTES and LD-EDGE
TRDOS_ENTRY = 0x3D00, 0x3DFF                    # not-address: code run here pages a disk interface's TR-DOS in; the 48K ROM holds its letters there
TAPE_LOADER_CODE = bytes((0x14, 0x08, 0x15, 0xF3))     # not-address: its first four bytes, so the 48K ROM is the one paged
EDGE = re.compile(rb'\xDB\xFE.{0,4}\xA9\xE6[\x20\x40]', re.S)      # IN A,(0xFE) .. XOR C / AND the tape's bit: a loader looks for the next edge; no key test does
OWN_LOADER = 0x80                               # not-address: bytes each side of it that are still the loader
_tape_waits = {}


def own_loader(mem, pcs):
    """The addresses (from, to) of a game's own tape loader that all the PCs lie in or beside, else None. mem: 64K as the Z80 sees it."""
    lo, hi = TAPE_LOADER
    pcs = [p for p in pcs if not lo <= p <= hi]
    for m in EDGE.finditer(mem, 0x4000) if pcs else ():
        if all(abs(p - m.start()) <= OWN_LOADER for p in pcs):
            return max(0, m.start() - OWN_LOADER), min(0xFFFF, m.start() + OWN_LOADER)
    return None


def plain_builds(out):
    """FOLDER/out's plain build (a list of one, or empty): the file an engine declares as `plain` (NAME_outputs.json), else
    NAME.nex beside NAME_sprites.nex; with no sprite build at all, the files there. Never one of our own sprite builds
    (NAME_sprites_nooutline.nex and the like): they are no original."""
    names = sorted(os.path.basename(f) for f in glob.glob(os.path.join(glob.escape(out), '*.nex')))
    said = []
    for d in sorted(glob.glob(os.path.join(glob.escape(out), '*_outputs.json'))):
        try:
            said.append(json.load(open(d, encoding='utf-8')).get('plain') or os.path.basename(d)[:-len('_outputs.json')] + '.nex')
        except (OSError, ValueError, AttributeError):
            pass
    if not said:
        said = [n[:-len('_sprites.nex')] + '.nex' for n in names if n.endswith('_sprites.nex')] or names
    return [os.path.join(out, n) for n in said if n in names and '_sprites' not in n]


def tape_wait(snapshot, start='', at=None):
    """The .z80 alone in the simulator, the start keys and then none -> {waits, passes, pc, disk}: waits when it never runs `at`
    after them and sits in the ROM's tape loader, the 48K ROM paged, or in one of its own (own: its addresses), through the last quarter of
    the frames; or (disk: the entry it called) asked TR-DOS for its disk, which no .z80 has. None: it could not be run."""
    from nexclash import pacerun
    from nexclash.simrun import parse_keys
    key = _md5(str(snapshot)), start, at
    if key in _tape_waits:
        return _tape_waits[key]
    got = None
    try:
        text = pacerun.start_keys(start)
        after = max([(b if b is not None else a) + 1 for a, b, _ in parse_keys(text)] or [0])
        sim, snap = pacerun.original_sim(snapshot, allow128=True)
        frames, pcs = pacerun.DRY_FRAMES, []

        def seen(f, counts):
            if f >= after + frames - frames // 4:
                pcs.append(sim.registers[24])
        clocks, asked = {}, []

        def disk(pc, _t):                    # the first TR-DOS entry is the game's own call, also under the start keys; after it the letters run
            if not asked and TRDOS_ENTRY[0] <= pc <= TRDOS_ENTRY[1]:         # as code, and what that does is no play
                asked.append((pc, len(clocks.get(at, ()))))
        r = pacerun.run(sim, frames, [at] if at is not None else [], pacerun.schedule(text, [], after), phase=snap.tstates,
                        warm=after, on_frame=seen, on_pc=disk, times=clocks)
        lo, hi = TAPE_LOADER
        calls, passes = [a for a, _n in asked], asked[0][1] if asked else r['counts'].get(at, 0)
        outside = [p for p in pcs if not lo <= p <= hi]
        rom = bytes(sim.memory[lo + i] for i in range(len(TAPE_LOADER_CODE))) == TAPE_LOADER_CODE     # a paged 128K memory takes no slice
        own = own_loader(bytes(sim.memory[a] for a in range(0x10000)), pcs) if outside else None
        got = {'waits': bool(pcs) and not passes and (not outside and rom or bool(own) or bool(calls)), 'passes': passes, 'disk': calls, 'own': own,
               'pc': (outside or pcs or [sim.registers[24]])[-1]}
    except Exception:       # noqa: BLE001 - no snapshot, or one the simulator cannot run: nothing is claimed about it
        pass
    _tape_waits[key] = got
    return got


def _pass_addr(at):
    from nexclash import pacerun
    if not isinstance(at, str):
        return at
    try:
        return pacerun.addr(at) if at else None
    except ValueError:
        return None


def pace_original_hint(snapshot, start='', at=None):
    """For a failure message: what to write when the .z80 waits for a tape, else ''."""
    at = _pass_addr(at)
    w = tape_wait(snapshot, start, at) if at is not None else None
    if not (w and w['waits']):
        return ''
    if w['disk']:
        return ('. The .z80 asks TR-DOS for its disk (0x%04X) and has none: where the build serves the disk from memory, the original is the plain '
                'build: write `- %s: plain: <why, five words or more, with that address>`' % (w['disk'][0], PACE_ORIGINAL))
    return ('. The .z80 waits in %s tape loader (at 0x%04X): where the build brings the tape\'s blocks from memory, the original '
            'is the plain build: write `- %s: plain: <why, five words or more, with that address>`' % ('its own' if w['own'] else 'the ROM\'s', w['pc'], PACE_ORIGINAL))


def pace_original_line(notes):
    """The text of the notes' `- Pace original:` line, '' without one (the look's settings hold it)."""
    return field(notes, PACE_ORIGINAL)


def pace_original(out, notes, snapshot, start='', at=None):
    """The original that the dry run, the emulator meter, the look and the speed test compare with -> (path, problem). Without
    the line: the snapshot. `- Pace original: plain: <why, with the address>` names FOLDER/out's plain build instead, and only
    when the .z80 is seen to sit in the tape loader: a line never hides a slow or broken build."""
    said = pace_original_line(notes)
    if not said:
        return str(snapshot), None
    m = re.match(r'plain\s*:\s*(.+)$', said)
    lo, hi = TAPE_LOADER
    named = [int(a, 16) for a in re.findall(r'0x([0-9A-Fa-f]{4})\b', m.group(1))] if m else []
    disk = [a for a in named if TRDOS_ENTRY[0] <= a <= TRDOS_ENTRY[1]]
    if not m or len(m.group(1).split()) < 5 or not named:
        return None, ('`- %s:` reads `plain: <why, five words or more, with the address in the ROM tape loader (0x%04X-0x%04X) or in the game\'s own at '
                      'which the .z80 waits, or the TR-DOS entry (0x%04X-0x%04X) it calls for its disk>`, not %r' % ((PACE_ORIGINAL, lo, hi) + TRDOS_ENTRY + (said,)))
    at = _pass_addr(at)
    if at is None:
        return None, '`- %s:` needs a `- Pace pass:` address: without one nobody can see that the .z80 never reaches play' % PACE_ORIGINAL
    plain = plain_builds(out)
    if not plain:
        return None, '`- %s:` names a plain build and there is none in %s (NAME.nex, never a sprite build)' % (PACE_ORIGINAL, out)
    w = tape_wait(snapshot, start, at)
    if w is None:
        return None, '`- %s:` is not honoured: the .z80 could not be run to see where it waits' % PACE_ORIGINAL
    if not w['waits']:
        return None, ('`- %s:` is not honoured: the .z80 %s. Take the line out: the .z80 is the original'
                      % (PACE_ORIGINAL, 'does run 0x%04X after the start keys (%d passes)' % (at, w['passes']) if w['passes'] else
                         'does not end in the ROM\'s tape loader or one of its own (PC 0x%04X)' % w['pc']))
    lo, hi = w['own'] or (lo, hi)
    if not disk and not w['disk'] and not any(lo <= a <= hi for a in named):
        return None, '`- %s:` is not honoured: the .z80 waits in the tape loader at 0x%04X: name that address' % (PACE_ORIGINAL, w['pc'])
    if bool(disk) != bool(w['disk']) or disk and not set(disk) & set(w['disk']):
        return None, '`- %s:` is not honoured: the .z80 %s' % (PACE_ORIGINAL, 'calls TR-DOS at %s: name that address' % ', '.join(
            '0x%04X' % a for a in w['disk']) if w['disk'] else 'never calls TR-DOS at the address named: it waits for a tape')
    return plain[0], None


def plain_changes(snapshot, plain, names=()):
    """What the plain build that stands for the original has changed in the game's memory, for the report: the places its own files or
    routines (a disk from memory, a save) make different, by the sites table's names."""
    from nexclash import nextboot, playstate, z80tonex
    try:
        snap = z80tonex.load_snapshot(str(snapshot))
        return 'its own differences: %s' % (playstate.words(playstate.merge({'banks': snap.banks}, snap.banks, nextboot.load_nex(plain)[0])[1], names) or 'none')
    except Exception as e:          # noqa: BLE001 - said, not hidden
        return 'its own differences could not be read: %s' % str(e)[:100]


LOOK_WINDOW = 'Look frames'
SHORTEST = 200                      # frames: four moments 40 frames apart are still four pictures


def look_window(notes):
    """The notes' `- Look frames: N: <why>` -> (N, None), (None, why it does not count) or (None, None) without the line."""
    said = field(notes, LOOK_WINDOW)
    if not said:
        return None, None
    m = re.match(r'(\d+)\s*:\s*(.+)$', said)
    if not m or int(m[1]) < SHORTEST or len(m[2].split()) < 5 or not re.search(r'0x[0-9A-Fa-f]{4}', m[2]):
        return None, ('`- %s:` reads `N: <why, five words or more, with the address of the random numbers that part the two sides>`, N %d or '
                      'more, not %r' % (LOOK_WINDOW, SHORTEST, said))
    return int(m[1]), None


def fields(text, key):
    return [m.group(1).strip() for m in re.finditer(r'(?mi)^\s*(?:[-*]\s*)?%s:\s*(.*)$' % re.escape(key), (text or '').replace('\r\n', '\n'))]


def section(text, name):
    """The lines under the `## ` heading that starts with name, up to the next `## `."""
    out, inside = [], False
    for line in (text or '').replace('\r\n', '\n').splitlines():
        if line.startswith('## '):
            inside = line[3:].strip().startswith(name)
            continue
        if inside:
            out.append(line)
    return '\n'.join(out)


def sha256_file(path):
    with open(path, 'rb') as f:
        return hashlib.sha256(f.read()).hexdigest()


PLAYER_KEY = 'Player colour'      # a standing answer for the player's colour; none: dark white, never a question


def read_answers(path, answer_ok):
    """-> (answers dict, None) or (None, why). answer_ok(words): the runner's test of a dated user answer (approved_ok)."""
    try:
        text = open(path, encoding='utf-8').read()
    except (OSError, UnicodeError) as e:
        return None, 'cannot read %s: %s' % (path, e)
    words = field(text, ANSWERS_KEY)
    if not answer_ok(words):
        return None, ('%s has no `- %s: YYYY-MM-DD, <the owner\'s words>` line written by the owner (a date, then their words; '
                      'no template text, no "keep going")' % (os.path.basename(path), ANSWERS_KEY))
    pace = field(text, 'Pace threshold') or str(PACE_DEFAULT)
    try:
        pace = float(pace.split()[0].rstrip('%')) / (100 if pace.split()[0].endswith('%') else 1)
    except (ValueError, IndexError):
        return None, 'Pace threshold: "%s" is not a number such as 0.96' % pace
    if not 0 < pace <= 2:
        return None, 'Pace threshold %s: give a ratio such as 0.96' % pace
    raised = pace if pace < PACE_MIN else None
    pace = max(pace, PACE_MIN)
    keys = {k: field(text, k) for k in list(ASKS.values()) + list(A0_KEYS.values()) + [PLAYER_KEY] if field(text, k)}
    return {'path': os.path.abspath(path), 'sha256': sha256_file(path), 'date': words[:10], 'words': words, 'keys': keys,
            'pace': pace, 'pace_raised_from': raised}, None


def outlines_wanted(answers):
    """Outline pixels are allowed unless the standing answers say `Outlines: no` (owner, 2026-12-22: outlines generally yes
    when the sprites are single colour; their shape is outline_problems')."""
    return not re.match(r'(?i)\s*no\b', (answers or {}).get('keys', {}).get('Outlines', ''))


def design_asks(notes):
    """-> (set of ask words, [other: texts], problem). From the Patch plan's `- Design asks: none` or
    `- Design asks: effects, see-through, other: <text>`."""
    plan = section(notes, 'Patch plan')
    got = field(plan, 'Design asks')
    if not got:
        return None, [], ('bulk mode: the Patch plan needs `- Design asks: none` or the A1 "always ask" items this game has, from '
                          '%s, other: <text> (docs/BULK.md)' % ', '.join(ASKS))
    if got.lower().startswith('none'):
        return set(), [], None
    asks, other = set(), []
    head, _, rest = got.partition('other:')
    for w in [x.strip().lower() for x in re.split(r'[,;]', head) if x.strip()]:
        hit = [k for k in ASKS if w.startswith(k)]
        if not hit:
            return None, [], 'Design asks: "%s" is none of %s, other: <text>' % (w, ', '.join(ASKS))
        asks.add(hit[0])
    if rest.strip():
        other.append(rest.strip())
    return asks, other, None


NEGATED = re.compile(r'(?i)\b(?:no|none|without|not|never|nor|free of|lacks?|zero)\b.*?(?=[,.;:()]|\bbut\b|$)'
                     r'|\b\w+[ -](?:free|less)\b')


def hint_text(text):
    """The notes text the hint words are looked for in: without the `Design asks` and `Rejected:` parts (they name asks and
    cards on purpose), dotted card ids (patch.outline-x), code spans, and negated mentions ("no outlines", "without bullets",
    "outline-free"), a `Sprite look:` line and the `Figure outline:` line docs/LOOK.md asks for (the NXC option's setting, not an
    ask): only a word that says the game HAS the thing parks it."""
    out = []
    for line in (text or '').splitlines():
        if re.match(r'\s*[-*]\s*(?:Design asks|Sprite look|Figure outlines?):', line, re.I):   # Sprite look: owner's opaque rule (A176)
            continue
        line = line.split('Rejected:')[0]
        line = re.sub(r'`[^`]*`', ' ', line)
        line = re.sub(r'\b[a-z0-9]+(?:\.[a-z0-9-]+)+\b', ' ', line)
        out.append(NEGATED.sub(' ', line))
    return '\n'.join(out)


def gap_lines(notes):
    """The notes' `not covered` defaults as {"N: <why>"}: how a line written after A1 passed is known again (`questions` known)."""
    from trialchecks import noted_defaults
    return {'%d: %s' % (n, v[1]) for n, v in noted_defaults(notes or '').items() if v[0] == 'not covered'}


def questions(notes, answers, known=()):
    """The open questions that park a bulk game at A1: asks with no standing answer, `other:` items, the notes' `- Question:`
    lines, hint words the plan did not declare, and an approved default the plan already says it cannot meet: not the figure
    defaults (ROUTE_COVERS) of a route with no sprites, no_sprite_route(), where the answers say what a `Conversion adds`, and not a
    line in known (gap_lines): one written after A1 passed, as B2's defaults step asks."""
    asks, other, problem = design_asks(notes)
    if problem:
        return None, problem
    keys = answers.get('keys', {})
    out = ['%s: this game has it and the standing answers say nothing about it (add `- %s: <words>` to them, or answer for '
           'this game)' % (a, ASKS[a]) for a in sorted(asks) if ASKS[a] not in keys and a not in SETTLED]
    out += ['other: %s' % o for o in other]
    out += ['question: %s' % q for q in fields(notes, 'Question') if q]
    scan = hint_text(section(notes, 'Observations') + '\n' + section(notes, 'Patch plan'))
    for a, pat in sorted(HINTS.items()):
        m = re.search(pat, scan, re.I)
        if m and a not in asks and ASKS[a] not in keys:     # a keyed standing answer already answers it
            line = next(x for x in scan.splitlines() if re.search(pat, x, re.I)).strip()
            out.append('%s: the notes say "%s" (in: %s) but `Design asks` does not list %s. If the game has it, add %s to `- Design '
                       'asks:`; if it does not, say so in words the check skips ("no %s", "without %s") or drop the word'
                       % (a, m.group(0), line[:120], a, a, m.group(0).lower(), m.group(0).lower()))
    route = no_sprite_route(notes) and A0_KEYS['conversion adds'] in keys       # no figure to convert: the owner's answer covers it
    from trialchecks import noted_defaults              # one line may name several: `- Default 1, 3, 5: not covered: <why>`
    for n in sorted(k for k, v in noted_defaults(notes or '').items() if v[0] == 'not covered'):
        why = noted_defaults(notes)[n][1]
        if route and n in ROUTE_COVERS or '%d: %s' % (n, why) in known:
            continue
        out.append('default %d: the plan says it is not covered (%s); the standing answers approved it' % (n, why[:160]))
    return out, None


def record_line(answers):
    return '- %s %s (sha256 %s): %s' % (RECORD, answers['date'], answers['sha256'], answers['words'])


def _put(notes, line, prefix, replace=None):
    """notes with `line` in the Patch plan: in place of a line starting with prefix (or matching replace), else at its end."""
    rows = (notes or '').replace('\r\n', '\n').split('\n')
    for i, r in enumerate(rows):
        if r.lstrip().startswith(prefix) or (replace and re.match(replace, r)):
            rows[i] = line
            return '\n'.join(rows)
    at = None
    for i, r in enumerate(rows):
        if r.startswith('## '):
            if at is not None:
                break
            if r[3:].strip().startswith('Patch plan'):
                at = i + 1
                continue
        if at is not None and r.strip():
            at = i + 1
    if at is None:
        return '\n'.join(rows).rstrip('\n') + '\n\n## Patch plan\n' + line + '\n'
    rows.insert(at, line)
    return '\n'.join(rows)


def put_record(notes, answers):
    """The A1 record of a bulk approval: in place of the template's `- Approved: <...>` line (never a user's)."""
    return _put(notes, record_line(answers), '- ' + RECORD, r'\s*[-*]\s*Approved:\s*<')


def put_player_colour(notes, answers, offered=()):
    """The standing answers' `Player colour:` key into the game's notes: -> (notes, a report line or None). It takes the place of
    a judged colour, never of the game's own, a colour already chosen for this game, or `none` (no player figure). A key
    that names no colour is said, and the notes' colour stays: never a park."""
    from nexclash import playercolour
    words = (answers.get('keys') or {}).get(PLAYER_KEY)
    if not words:
        return notes, None
    got, pick = playercolour.setting(notes)[0], playercolour.read_colour(words, offered)
    judged = isinstance(got, playercolour.Judged)
    if got in ('none', 'by level') or isinstance(got, tuple) and not judged:
        return notes, None
    if pick is None:
        return notes, 'the standing answers\' `%s: %s` names no one colour: %s is used' % (PLAYER_KEY, words, 'the judged colour' if judged else 'dark white')
    if pick == (playercolour.wanted(got) if judged else (playercolour.DARK_WHITE, 0)):
        return notes, None
    line = '%s chosen ink %d, bright %d: owner, %s, "%s"' % ((playercolour.NOTE_KEY,) + pick + (answers['date'], re.sub(r'["\u201c\u201d]', "'", words)))
    return _put(notes, line, playercolour.NOTE_KEY), 'the player is %s, by the standing answers' % playercolour.name(pick)


def owed_line(date, summary):
    return '- %s: %s, %s; the owner\'s `- Look: YYYY-MM-DD, pass: <their words>` line clears it' % (OWED, date, summary)


def put_owed(notes, line):
    return _put(notes, line, '- ' + OWED + ':')


def speed_revisit(pace):
    """True when a measured pace ratio, unrounded, is below SPEED_FULL: the build is slower than the original."""
    return pace is not None and pace < SPEED_FULL


def revisit_line(date, pace, source):
    if pace < PACE_MIN:                          # unrounded: never "passes" below the minimum (seen: 0.81 written as passing)
        return ('- %s: %s, pace %.4f (%s) is below the %.2f minimum: it does not pass; the hooks must be made faster' % (
            REVISIT, date, pace, source, PACE_MIN))
    return ('- %s: %s, pace %.4f (%s) is below %.2f of the original: it passes the %.2f minimum, but the hooks are to be made '
            'faster when next open' % (REVISIT, date, pace, source, SPEED_FULL, PACE_MIN))


def runs_fast(pace):
    """True for a build that runs the game faster than the original: it breaks the overall-timing rule, so it is flagged; not
    a fail (owner, 2026-12-20: a few percent is hardly seen in 3D games, more in platformers and shoot-em-ups). Unrounded, as the
    minimum is."""
    return pace is not None and pace > PACE_FAST


def fast_line(date, pace, source):
    return ('- %s: %s, ratio %.4f (%s) is above %.2f: the game runs faster than the original (the overall timing rule); hold it '
            'to the original\'s time with a pace window round the code that got faster' % (FAST_KEY, date, pace, source, PACE_FAST))


def put_flag(notes, key, line):
    """notes with the `- key:` line set (line None: removed)."""
    if line:
        return _put(notes, line, '- ' + key + ':')
    rows = (notes or '').replace('\r\n', '\n').split('\n')
    return '\n'.join(r for r in rows if not r.lstrip().startswith('- ' + key + ':'))


def put_revisit(notes, line):
    """notes with the speed revisit line (line None: without it)."""
    if line:
        return _put(notes, line, '- ' + REVISIT + ':')
    rows = (notes or '').replace('\r\n', '\n').split('\n')
    return '\n'.join(r for r in rows if not r.lstrip().startswith('- ' + REVISIT + ':'))


OWNER_FAIL = re.compile(r'(?i)^\W*(?:fail(?:s|ed)?|no\b(?!\s+(?:(?:visible|real|other|more) )?(?:action|change|issue|problem|fault|difference|complaint)s?\b)|not (?:ok|right|correct|good)|wrong|redo|back to b2)')


LOOK_RULE = '2026-12-22'       # answers from this day carry a verdict; an older one is read by its first words, as it was
LOOK_VERDICT = re.compile(r'(?i)^\W*(pass|fail)\s*:\s*\S')
LOOK_FORM = '`- Look: YYYY-MM-DD, pass: <their words>` (or `fail: <their words>`)'
LOOK_ASK = ('The verdict is theirs: with none given, or praise with a complaint in it ("good, but ..."), ask them "pass or fail?"; never decide '
            'it for them')


def _look_words(look):
    return re.sub(r'^\s*\d{4}-\d\d-\d\d\W*', '', look or '')


def last_look(notes, answer_ok):
    """The last `- Look:` value that is a dated answer (answer_ok) and not agent-judged, with a verdict or without, else ''."""
    return next((v for v in reversed(fields(notes, 'Look')) if answer_ok(v) and not agent_judged(v)), '')


def look_verdict(look):
    """'pass', 'fail' or None (their words carry no verdict: not counted, and no pass; the user is asked). Their own word, not a guess from
    the words: complaints that begin with praise, or name no fault word, were read as a pass."""
    m = LOOK_VERDICT.match(_look_words(look))
    if m:
        return m.group(1).lower()
    if (look or '').strip()[:10] < LOOK_RULE:
        return 'fail' if OWNER_FAIL.match(_look_words(look)) else 'pass'
    return None


def no_verdict(look):
    """What to do about an answer with no verdict."""
    return 'the `- Look:` answer "%s" says neither pass nor fail, so it is not counted. Write it as %s. %s' % (look, LOOK_FORM, LOOK_ASK)


def owner_look(notes, answer_ok):
    """The owner's own look where it counts: last_look(), or '' when that has no verdict (look_verdict())."""
    got = last_look(notes, answer_ok)
    return '' if look_verdict(got) is None else got


def owner_look_failed(look):
    """The owner's look says the build fails: `fail:`; an answer with no verdict by its first words (fail, no, not ok, wrong, redo)."""
    return (look_verdict(look) or ('fail' if OWNER_FAIL.match(_look_words(look)) else 'pass')) == 'fail'


def look_owed(notes, answer_ok):
    """True when the notes mark the look as owed and hold no passing `- Look:` answer of the owner."""
    look = last_look(notes, answer_ok)           # an agent-judged look is no owner look; a failing one, or no verdict, clears nothing
    return bool(field(notes, OWED)) and not (look and look_verdict(look) == 'pass')


# --- the automatic picture checks (B2, bulk) -------------------------------------------------------------------------
def _std():
    from nexclash import looksbs
    return looksbs.STD


def colour_class(rgb, std=None):
    """The nearest Spectrum colour within COLOUR_TOL on every channel, else None."""
    best = None
    for c in std or _std():
        d = max(abs(a - b) for a, b in zip(rgb, c))
        if d <= COLOUR_TOL and (best is None or d < best[0]):
            best = (d, c)
    return best and best[1]


def colours(pic):
    return {bytes(pic[i:i + 3]) for i in range(0, len(pic), 3)}


def shown_colours(scr, std=None):
    """The Spectrum colours a 6912-byte ULA screen shows: every cell's paper, and its ink where the cell has a set pixel."""
    std = std or _std()
    out = set()
    for cell in range(768):
        a = scr[6144 + cell]
        br = 8 if a & 0x40 else 0
        out.add(tuple(std[((a >> 3) & 7) + br]))
        base = ((cell & 0x300) << 3) | (cell & 0xFF)          # row r = cell >> 5: third (r >> 3) << 11, line in third (r & 7) << 5
        if any(scr[base + (i << 8)] for i in range(8)):
            out.add(tuple(std[(a & 7) + br]))
    return out


DARK_WHITE = (205, 205, 205)      # Spectrum white without BRIGHT: the main player's body (owner, 2026-12-22)


def _next_colour(t):
    """'#RRGGBB' as the Next's three levels of 0-7 when it is one of its 512 colours, however a level was turned into a byte (level 6 is
    218.57: DA and DB are written), else the text itself."""
    v = [int(t[i:i + 2], 16) * 7 / 255 for i in (1, 3, 5)]
    return tuple(map(round, v)) if all(abs(x - round(x)) * 255 / 7 < 1 for x in v) else t


def palette_problem(before_pic, after_pic, std=None, run=None, only=None, kept=(), used=None, chosen=None):
    """Every colour of the after picture is a Spectrum colour the original shows: in the before picture of the same moment,
    or (run: the colours shown_colours() saw on the original's screen over the whole run) at any moment of the run. A game whose
    build reaches a screen sooner shows its own HUD colour at another moment (the_sentinel B2); a colour the original never
    shows still fails. Dark white (Spectrum white, not bright) always passes: the player's fixed colour and the default
    outline colour (owner, 2026-12-22); the fault never asks for a colour read from the screen. only: the (x, y) pixels of
    the after picture whose colours count (compared_pixels()); None: all. kept: colours the
    owner kept ('#RRGGBB', colours_kept_setting()), no fault; those met go into the set `used`. chosen: the
    player's colour picked for this game (playercolour.wanted()), as good as dark white. The not-bright shade of a hue the
    original shows bright is the game's own colour too (owner: where we choose, a calm darker colour of the game's palette,
    Chronos' green enemies on bright zones); never the other way round, nor a hue it shows in neither."""
    kept = {_next_colour(t) for t in kept}
    bad = []
    for t in never_shown(before_pic, after_pic, std, run, only, chosen):
        if _next_colour(t) not in kept:
            bad.append(t)
        elif used is not None:
            used.add(t)
    if not bad:
        return None
    return (('after colours the original never shows over the run: %s' if run else
             'after colours not in the original\'s palette of that moment: %s') % ', '.join(bad[:4])
            + ' (choose one fixed colour per figure type from the original\'s palette, the player in its own, dark white only where it has none; never read it '
              'from the screen at run time)')


def never_shown(before_pic, after_pic, std=None, run=None, only=None, chosen=None):
    """The colours of the after picture that palette_problem() means -> ['#RRGGBB']"""
    std = std or _std()
    have = {colour_class(tuple(c), std) for c in colours(before_pic)} | {colour_class(tuple(c), std) for c in run or ()}
    have.add(colour_class(DARK_WHITE, std))
    if chosen:
        have.add(colour_class(chosen, std))
    have |= {colour_class(tuple(std[i]), std) for i in range(1, 8) if colour_class(tuple(std[i + 8]), std) in have}    # the calm shade
    bad = []
    got = colours(after_pic) if only is None else {bytes(after_pic[(y * 256 + x) * 3:(y * 256 + x) * 3 + 3]) for x, y in only}
    for c in sorted(got):
        k = colour_class(tuple(c), std)
        if k is None or k not in have:
            bad.append('#%02X%02X%02X' % tuple(c))
    return bad


MUTED_TOP, PASTEL = 182, 0.6     # a muted colour: no channel above this, a step darker than the Spectrum's own colours; or pastel: at most this much between its channels
LOW_HUES, HUE_SHARE = 2, 0.1     # low in colour: at most so many hues, each in this share of the cells that show something, black left out


def muted(rgb):
    """Calm enough for a low-colour game: not bright, or pastel. Bright white is neither."""
    top, low = max(rgb), min(rgb)
    return 0 < top <= MUTED_TOP or top - low <= PASTEL * top and low < 219


def hues(scr):
    """{hue 1-7: share of the cells that show something in which it is seen} of a 6,912-byte screen: black and BRIGHT left out"""
    n, got = 0, {}
    for cell in range(768):
        bits, a = _cell_seen(scr, cell % 32, cell // 32)
        seen = {c for c, on in ((a & 7, any(bits)), (a >> 3 & 7, any(b != 255 for b in bits))) if on and c}
        n += bool(seen)
        for c in seen:
            got[c] = got.get(c, 0) + 1
    return {c: k / n for c, k in got.items()}


def low_colour(shots):
    """Is the original monochrome or low in colour, by its own screens at the look's moments? -> (bool, the measure in words)"""
    at = [[c for c, k in hues(s['before_scr']).items() if k >= HUE_SHARE] for s in shots if s.get('before_scr')]
    most = max(map(len, at), default=9)
    return most <= LOW_HUES, 'the original shows at most %d colour(s) beside black in %d %% of its cells or more at a moment (low in colour: %d)' % (most, HUE_SHARE * 100, LOW_HUES)


def muted_kinds(shots, std=None):
    """The muted colours of figures in one colour, where the original is low in colour (owner, 2026-12-31: one muted or pastel colour a kind
    helps to tell the sprites apart there). A figure's outline and its black dots are not counted; figures that touch count as one, so a
    colour passes beside another only when each is seen alone at some moment. A colour seen anywhere but on the sprites is none.
    -> ({'#RRGGBB'}, the measure in words)"""
    low, said = low_colour(shots)
    if not low:
        return set(), said
    bodies, off = [], set()
    for s in shots:
        lay = s.get('layer') or {}
        for part in _whole_parts(lay):
            got = split_outline(part)
            n = _tally({p: part[p] for p in (got[0] if got else part)})
            bodies.append({tuple(c) for c, k in n.items() if any(c) and k >= (FIG_MIN if len(part) >= FIG_MIN else 1) * .1})
        pic = judged_pic(s)
        if lay and pic is not None:
            mine = _tally(lay)
            off |= {c for c, k in mine.items() if k < sum(bytes(pic[i:i + 3]) == bytes(c) for i in range(0, len(pic), 3))}
    alone = {c for b in bodies if len(b) == 1 for c in b}
    good = {c for c in alone if muted(c) and tuple(c) not in off and all(b <= alone for b in bodies if c in b)}
    return {'#%02X%02X%02X' % c for c in good}, said




BLINK = 12                   # frames either side of a moment: an original attribute cell that changes within them blinks
FLICKER = 6                  # ... and a figure it shows this close before AND after the moment flickers (item e, flickers())


STAYS = 4                    # times RESTART while the screen is still the one of play: a long death scene, where a start key may quit


def _still(a, b):
    """Are two ULA screens the same scene: ROOM_MATCH or more of the cells that show something in either are alike."""
    cells = [(x, y) for x, y in ((i % 32, i // 32) for i in range(768)) if _cell_seen(a, x, y) != (bytes(8), 0) or _cell_seen(b, x, y) != (bytes(8), 0)]
    return sum(_cell_seen(a, x, y) == _cell_seen(b, x, y) for x, y in cells) >= ROOM_MATCH * len(cells)


def blink_cells(attrs, at):
    """attrs: {frame: the original's 768 attribute bytes}, around a moment at frame `at`. -> the cells whose attribute blinks
    there: FLASH set, or another value at any frame within BLINK of the moment (power pills, a flashing prompt)."""
    now = attrs.get(at)
    if now is None:
        return set()
    out = {c for c in range(768) if now[c] & 0x80}
    for f, a in attrs.items():
        if f != at and abs(f - at) <= BLINK:
            out |= {c for c in range(768) if a[c] != now[c]}
    return out


def _cell(scr, cx, cy):
    """The 8 bitmap bytes and the attribute of a cell."""
    return (bytes(scr[(((cy * 8 + r) & 0xC0) << 5) | (((cy * 8 + r) & 7) << 8) | (((cy * 8 + r) & 0x38) << 2) | cx] for r in range(8)),
            scr[6144 + cy * 32 + cx])


def compared_pixels(shot):
    """Item f: the after pixels whose colours are compared with the original's. Every sprite pixel (the build's own figures),
    and the ULA pixels of the cells where the scenery is aligned (the bitmap equal before and after; an attribute that
    differs there still counts) away from the figure cells, leaving out the cells whose attribute blinks in the original
    (shot 'blink', blink_cells()). A moment out of step shows other scenery, and a blinking colour that is off in the
    original's frame and on in the build's, at cells the original's moment does not align with, is no colour fault
    (ms_pac_man's power pills). None (no screens): the whole picture."""
    b, a = shot.get('before_scr'), shot.get('after_scr')
    if b is None or a is None:
        return None
    lay = shot.get('layer') or {}
    skip = set(shot.get('blink') or ()) | figure_cells(lay)
    out = [p for p in lay if _on(p)]
    for c in range(768):
        cx, cy = c % 32, c // 32
        if c not in skip and _cell(b, cx, cy)[0] == _cell(a, cx, cy)[0]:
            out.extend((cx * 8 + i, cy * 8 + j) for j in range(8) for i in range(8))
    return out


def _figure_pixels(layer):
    """The layer when its pixels are figures, None for a Layer 2 line overlay (mark_overlay()): the picture a route with no
    sprites draws is no sprite."""
    return None if getattr(layer, 'lines', False) else layer


def _parts(layer):
    if getattr(layer, 'lines', False):           # a Layer 2 line overlay: lines, no figure (Layer2Layer)
        return []
    seen, out = set(), []
    for p in layer:
        if p in seen:
            continue
        todo, part = [p], []
        seen.add(p)
        while todo:
            x, y = todo.pop()
            part.append((x, y))
            for q in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if q in layer and q not in seen:
                    seen.add(q)
                    todo.append(q)
        out.append(part)
    return out


def outline_pixels(layer, paper=None):
    """Sprite pixels that form an outline (nexclash/figsplit.split() of each figure). paper: (x, y) -> the paper colour behind; a
    ring in it is the figure's mask surround (the default), not an outline."""
    from nexclash import figsplit
    n = 0
    for part in _front_parts(layer):
        s = figsplit.split(part)
        if s.kind == 'outline':
            line = [p for p in s.line if not (paper and _on(p) and colour_class(tuple(layer[p])) == paper(p))]
            n += len(line) if len(line) * 2 >= len(s.line) else 0
    return n


def figure_cells(layer):
    """Attribute cell indexes (0-767) under the sprite layer's pixels: {(x, y): rgb} -> set."""
    return {(y >> 3) * 32 + (x >> 3) for x, y in layer if 0 <= x < 256 and 0 <= y < 192}


def cells_agree(a, b, skip=()):
    """Share of the attribute cells equal in two ULA screens, the cells in skip left out (0-1; all left out: 1)."""
    keep = [i for i in range(768) if i not in skip]
    return sum(1 for i in keep if a[6144 + i] == b[6144 + i]) / len(keep) if keep else 1.0


def room_problem(moments):
    """moments: [(frame, before ULA, after ULA[, figure cells])]. The same room at each moment (attribute cells agree) and the
    same changes. The figure cells (figure_cells() of the build's sprite layer) are not counted: a sprite build that keeps
    the ULA leaves them at the paper colour where the original shows the figure's ink."""
    skip = lambda m: m[3] if len(m) > 3 else ()
    bad = ['frame %d: %.0f %% of the attribute cells agree' % (m[0], cells_agree(m[1], m[2], skip(m)) * 100) for m in moments
           if cells_agree(m[1], m[2], skip(m)) < ROOM_MATCH]
    share = [tuple(cells_agree(moments[i - 1][k], moments[i][k], set(skip(moments[i - 1])) | set(skip(moments[i]))) for k in (1, 2))
             for i in range(1, len(moments))]
    seq = lambda k: [i + 1 for i, s in enumerate(share) if s[k] < ROOM_CHANGE]
    if any((o < ROOM_CHANGE) != (n < ROOM_CHANGE) and abs(o - n) > ROOM_EDGE for o, n in share):
        bad.append('the room changes at different moments (before %s, after %s)' % (seq(0), seq(1)))
    return ('not the same room sequence: ' + '; '.join(bad[:3])) if bad else None


def _at(s):
    """' (build frame N)' when the sprite build's picture of a moment is from another frame (aligned by game progress);
    ' (original at interrupt phase +T)' when the moment was judged against a control run (capture())."""
    t = ' (build frame %d)' % s['after_frame'] if s.get('after_frame') not in (None, s['frame']) else ''
    return t + (' (original at interrupt phase +%d T)' % s['control_phase'] if s.get('control_phase') else '')


COMPARABLE_VIEW = 0.5        # least share of the cells away from the figures equal for a moment in the same room to be compared


def comparable(s):
    """A moment whose build picture shows the original's screen: the same room (attribute cells, figure cells left out, at
    ROOM_MATCH) and the scenery away from the figures at COMPARABLE_VIEW. capture() sets 'comparable' after its alignment
    (pass count, the nearest scenery, the control phases); a shot without it (made by hand) is comparable."""
    if 'comparable' in s:
        return s['comparable']
    if s.get('after_scr') is None:
        return True
    return (cells_agree(s['before_scr'], s['after_scr'], figure_cells(s['layer'])) >= ROOM_MATCH
            and scenery_share(s['before_scr'], s['after_scr'], s['layer']) >= COMPARABLE_VIEW)


def align_text(k, s):
    """The report line of how moment k (from 1) was aligned: the build frame and its offset, by what, the match, and whether
    it was compared."""
    a = s.get('after_frame')
    how = s.get('align') or ('by frame' if s.get('passes') is None else 'by %s passes of the `Pace pass`' % s.get('passes'))
    t = 'moment %d, frame %d: %s' % (k, s['frame'], 'no build picture' if a is None else 'build frame %d (%+d), %s' % (a, a - s['frame'], how))
    if s.get('after_scr') is not None:
        t += ', attribute cells %.0f %%, scenery %.0f %%' % (
            cells_agree(s['before_scr'], s['after_scr'], figure_cells(s['layer'])) * 100,
            scenery_share(s['before_scr'], s['after_scr'], s['layer']) * 100)
    if s.get('control_phase'):
        t += ', original at interrupt phase +%d T' % s['control_phase']
    if s.get('blink'):
        t += ', %d blinking cells left out of f' % len(s['blink'])
    return t + ('' if s.get('after_scr') is None or comparable(s) else
                '; NOT COMPARABLE (no build frame near it shows the original\'s screen: the game flow drifted to another screen); '
                'only the build\'s own checks (outlines, figures in the background\'s colour, colours never shown over the run) are judged there')


NOT_COMPARABLE = ('the look is not comparable (not a pass, not a fault): at no moment does the sprite build show the original\'s '
                  'screen near the same game progress (the game flow drifted, or the build changed the scenery: compare the '
                  'pictures). Give a `- Pace pass:` the game runs once a game loop, or start keys that keep both sides in step')


def not_comparable(shots):
    """NOT_COMPARABLE when moments were captured and none with a build picture is comparable(), else None."""
    pics = [s for s in shots if s.get('after_scr') is not None]
    return NOT_COMPARABLE if pics and not any(comparable(s) for s in pics) else None


NO_PLAY = ('the look never reached play: give a start schedule (`- Pace start:` keys, or frames and a held key such as '
           '`20-700:1` for a menu that needs a key held; the run\'s `--start-key` counts when there is no `Pace start`)')
STILL = 0.98                 # share of screen bytes equal between moments (and before against after) for "the same still screen"


def still_screen(shots):
    """Two or more moments, every one showing the same screen on both sides (bytes nearly all equal) and no sprite shown: the
    look stayed on a menu or title and judged no play."""
    if len(shots) < 2 or any(s.get('after_scr') is None or s.get('layer') for s in shots):
        return False
    same = lambda a, b: sum(1 for x, y in zip(a, b) if x == y) / max(1, len(a)) >= STILL
    ref = shots[0]['before_scr']
    return all(same(ref, s['before_scr']) and same(s['before_scr'], s['after_scr']) for s in shots)


# The bulk look's checklist (owner, 2026-12-21: the agent judges the look, the owner may overturn it later). Each item is
# measured where it can be; the agent also writes one `- Look moment N:` line per moment from the pictures.
LOOK_ITEMS = (('a', 'it reached play'),
              ('b', 'the same room or area as the original at each moment (figure cells excluded)'),
              ('c', 'every figure shown is a sprite, solid inside its mask: no see-through hole, no XOR-broken figure; an outline '
                    '1 pixel, 4-neighbour, one colour'),
              ('d', 'the front figure hides the back one, in the original\'s order'),
              ('e', 'no sprite left behind after its figure has gone'),
              ('f', 'sprite colours stand out from the background, in the original\'s palette, one fixed colour per figure type'),
              ('g', 'the HUD and scenery unchanged, no item coloured by attribute squares'),
              ('h', 'no gap of a figure filled in: between the legs, under an arm, inside a ring the scenery shows'))
NO_SPRITE_DEFAULTS = (1, 3, 5)      # figures as sprites, sprite depth, figures shown (tools/trialchecks.py DEFAULTS)
ROUTE_COVERS = (1, 3, 4, 5)         # what that route has nothing to do for: 4 is the colour of a converted figure
NO_SPRITE_NA = ('c', 'd', 'e')      # the sprite items: not applicable to a build that converts no figure by design


def no_sprite_route(notes):
    """True when the notes declare a route that converts no figure (a smoother view, faster drawing): every sprite default
    (NO_SPRITE_DEFAULTS) named `- Default N: not covered: <why>`. A sprite build names Default 1 met."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from trialchecks import noted_defaults
    got = noted_defaults(notes or '')
    return all(got.get(n, ('',))[0] == 'not covered' for n in NO_SPRITE_DEFAULTS)


SURROUND_WHY = {'hidden': 'its ink is the paper\'s own colour (no outline to show it)',
                'blend': 'its ink edge meets its own colour with no outline or surround',
                'lost': 'the original shows paper round it where the build shows ink of its colour: the original\'s mask '
                        'clears a surround the build lost'}
HOLE_BIG = 0.5               # an enclosed region larger than this share of its figure is a window it frames (a ring), not a hole
DEPTH_MIN = 4                # overlap pixels that must show the back figure in front before the order counts as reversed
STAND_OUT = 0.1              # least share of a figure's pixels in a colour other than the paper behind it
SCENERY_MATCH = 0.9          # share of the cells away from the figures equal (bitmap and attribute), before against after


def _bit(scr, x, y):
    return scr[((y & 0xC0) << 5) | ((y & 7) << 8) | ((y & 0x38) << 2) | (x >> 3)] >> (7 - (x & 7)) & 1


def _paper(scr, x, y, std=None):
    a = scr[6144 + (y >> 3) * 32 + (x >> 3)]
    return tuple((std or _std())[((a >> 3) & 7) + (8 if a & 0x40 else 0)])


def _on(p):
    return 0 <= p[0] < 256 and 0 <= p[1] < 192


def figures(layer):
    """The sprite figures of a SpriteTap layer: sets of sprite numbers whose 16 x 16 boxes tile (side by side or corner to
    corner, 16 pixels apart, the way one figure is built from several sprites); sprites that overlap or touch at other
    offsets are different figures. A layer with no sprite numbers (layer.who) is one figure. -> [set of sprite numbers]"""
    box = getattr(layer, 'box', None)
    if getattr(layer, 'lines', False):           # a Layer 2 line overlay: no figure
        return []
    if not box:
        return [None]
    if getattr(layer, 'named', False):           # Layer 2 figures told by their palette entries (name_figures()): each its own
        return [{n} for n in sorted(box)]
    from nexclash import figlog
    return figlog.tiles(box)


def mask_holes(layer):
    """Transparent pixels enclosed by one figure's sprite pixels: see-through holes inside its mask (the default is solid:
    paper inside the outline in the paper colour, only outside the mask transparent). Per sprite figure (figures(); its
    pixels behind other sprites included) and per part (4-connected pixels, 9 or more): the pixels of its box not reached
    from outside through pixels not of that part; a region over HOLE_BIG of the part is a window it frames, and a pixel any
    sprite covers is no hole. A gap between two figures that touch is no hole. -> set of (x, y)."""
    out, who = set(), getattr(layer, 'who', None)
    for fig in figures(layer):
        mine = layer if fig is None or who is None else {p: 1 for p, ns in who.items() if fig.intersection(ns)}
        out |= _holes(mine, layer)
    return out


def _holes(mine, layer):
    out = set()
    for part in _parts(mine):
        if len(part) < 9:
            continue
        wall = set(part)
        x0, x1 = min(p[0] for p in part) - 1, max(p[0] for p in part) + 1
        y0, y1 = min(p[1] for p in part) - 1, max(p[1] for p in part) + 1
        seen = {(x, y) for x in range(x0, x1 + 1) for y in (y0, y1)} | {(x, y) for y in range(y0, y1 + 1) for x in (x0, x1)}
        todo = list(seen)
        while todo:
            x, y = todo.pop()
            for q in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if x0 <= q[0] <= x1 and y0 <= q[1] <= y1 and q not in seen and q not in wall:
                    seen.add(q)
                    todo.append(q)
        shut = {(x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)} - seen - wall
        for region in _parts(dict.fromkeys(shut)):
            if len(region) <= HOLE_BIG * len(part):
                out |= {p for p in region if p not in layer}
    return out


SURROUND_MAX = 0.1           # most of a figure's ink edge that may meet its own colour (it merges in, no surround) before it fails


def _shown(scr, x, y, std=None):
    """The ULA colour a screen shows at (x, y): the ink where the bit is set, else the paper."""
    a = scr[6144 + (y >> 3) * 32 + (x >> 3)]
    br = 8 if a & 0x40 else 0
    return tuple((std or _std())[((a & 7) if _bit(scr, x, y) else ((a >> 3) & 7)) + br])


SAME_FIGURE = 0.85           # share of a figure's pixels that are dark or lit alike in the original where it shows the same figure at the same place


def same_figure(scr, col, std=None):
    """True when the original's screen shows this figure here: its black pixels black there and its other pixels lit (or the paper's
    colour), at SAME_FIGURE of them. Colours are not compared: the build's are its own. col: {(x, y): colour class}."""
    black = colour_class((0, 0, 0), std)
    return sum((_shown(scr, x, y, std) == black) == (c == black) for (x, y), c in col.items()) >= SAME_FIGURE * len(col)


def main_paper(scr, std=None):
    """The screen's main background colour: the paper most cells of the play area show."""
    cells = [scr[6144 + i] & 0x78 for i in range(768)]
    n = max(sorted(set(cells)), key=cells.count)
    return tuple((std or _std())[(n >> 3 & 7) + (8 if n & 0x40 else 0)])


def own_rim(part, layer, colour, std=None):
    """The dots of a figure's outline when it is in the main background's colour (the outline's colour by the rules): edge dots in that
    colour next to a body dot in another. They keep the body apart from what lies behind and are no ink of it, so they may meet
    that colour. A body in that colour with no such ring keeps its edge. -> set of (x, y)"""
    inside, near = set(part), lambda p: ((p[0] + 1, p[1]), (p[0] - 1, p[1]), (p[0], p[1] + 1), (p[0], p[1] - 1))
    main = {p for p in inside if colour_class(tuple(layer[p]), std) == colour}
    return {p for p in main if any(q not in inside for q in near(p)) and any(q in inside and q not in main for q in near(p))}


def missing_surround(after_scr, layer, std=None, before_scr=None, pictures=()):
    """Figures (9 or more pixels) that do not stand out where they need a surround (owner, 2026-12-22: an outline is needed
    where a figure merges into objects or other sprites; it is also on by default for single-colour sprites, not measured here). The figure's ink is its pixels in a colour other than the paper under them (a rim in
    the paper's colour counts as its surround, also when it is a fixed colour that equals the paper here). Where the ink meets what the build shows next to it (the paper, the
    scenery's ink, another sprite) in the same colour, the figure does not stand out there; more than SURROUND_MAX of its ink
    edge so, or ink under STAND_OUT of its pixels (a black figure on black paper), fails: it needs an
    outline in one fixed colour, from the original's mask or the figure's shape. Ink against a contrasting colour needs none: an outline
    there is an NXC option, not a fault. Paper of the ink's own colour always counts; with before_scr (the original), ink or
    another sprite of the same colour counts only where the original shows another colour there (its mask kept them apart,
    a surround the build lost), not where the original touches the same colour too (its own look). Pixels off the screen
    or outside the build's clip window (layer.clip) are not counted: a figure at the edge of the play area is cut there, its
    outline with it.
    The original can only tell a lost surround where it shows the same figure at the same place (same_figure()): in a moment out of
    step another figure, or none, stands there, and such an edge is not counted.
    A black strip (strip()) on black paper, where the original shows black at every dot too, is a picture's own dark dots
    beside its body, not a figure: .strips, no fault; a whole figure in the paper's colour stays one, and so does a light line on light paper.
    pictures: the engine's named ones: of a figure that is one dot for dot (_whole_picture()) every dot in the main background's colour is its
    ring, corners and the dots behind it too (own_rim() knows the straight sides alone).
    A strip at the side of the screen or window (at_edge()) is what is left of a figure on its way out: .slivers, not judged.
    So is a black piece of any size, black in the original too, that the lit dots round it show (dark_seen(): a shadow on a floor drawn in ink).
    -> [(x, y) of each figure]; .why: {(x, y): 'lost' | 'blend' | 'hidden'}; .apart: [(x, y)] figures the original shows elsewhere."""
    out = _Found()
    out.apart, out.strips, out.slivers = [], [], []
    clip = getattr(layer, 'clip', None)
    cut = lambda q: clip is not None and not (clip[0] <= q[0] <= clip[2] and clip[1] <= q[1] <= clip[3])
    main = main_paper(after_scr, std)
    for part in _parts(layer):
        on = [p for p in part if _on(p)]
        if len(on) < 9:
            continue
        if strip(on) and at_edge(on, clip):         # what the edge leaves of it is mostly line: its other moments show the figure
            out.slivers.append(min(on))
            continue
        col = {p: colour_class(tuple(layer[p]), std) for p in on}
        ink = {p for p in on if col[p] != _paper(after_scr, p[0], p[1], std)}
        if len(ink) < STAND_OUT * len(on):
            if own_shade(after_scr, layer, on, before_scr, std):
                out.strips.append(min(on))
                continue
            out.append(min(on))
            out.why[min(on)] = 'hidden'
            continue
        ink -= {p for p in on if col[p] == main} if _whole_picture({p: layer[p] for p in part}, pictures) else own_rim(part, layer, main, std)
        pairs = blend = lost = 0
        there = before_scr is None or same_figure(before_scr, col, std)
        if not there:
            out.apart.append(min(on))
        for p in ink:
            for q in ((p[0] + 1, p[1]), (p[0] - 1, p[1]), (p[0], p[1] + 1), (p[0], p[1] - 1)):
                if not _on(q) or q in ink or cut(q):
                    continue
                pairs += 1
                paper = q not in layer and not _bit(after_scr, q[0], q[1])
                shown = colour_class(tuple(layer[q]), std) if q in layer else _shown(after_scr, q[0], q[1], std)
                if shown != col[p]:
                    continue
                if paper:                            # ink on paper of its own colour: never seen without an outline
                    blend += 1
                elif before_scr is None:
                    blend += 1
                elif there and _shown(before_scr, q[0], q[1], std) != col[p]:   # the original keeps them apart there: its mask
                    blend += 1
                    lost += 1
                # else: the original shows the same colour there too (no mask of its own): the original's look, no fault
        if pairs and blend > SURROUND_MAX * pairs:
            out.append(min(on))
            out.why[min(on)] = 'lost' if lost * 2 > blend else 'blend'
    return out


def at_edge(on, clip=None):
    """A strip of a figure lies along the side of the screen, or of the build's window, that cuts it"""
    x0, y0, x1, y1 = clip or (0, 0, 255, 191)
    xs, ys = {p[0] for p in on}, {p[1] for p in on}
    wide, high = max(xs) - min(xs) < STRIP, max(ys) - min(ys) < STRIP
    return wide and (min(xs) <= x0 or max(xs) >= x1) or high and (min(ys) <= y0 or max(ys) >= y1)


STRIP = 3                    # dots: a piece no wider, or no higher, holds no figure's body


def strip(on):
    """The dots of a piece lie in at most STRIP columns or rows"""
    xs, ys = {p[0] for p in on}, {p[1] for p in on}
    return min(max(xs) - min(xs), max(ys) - min(ys)) < STRIP


def own_shade(after_scr, layer, on, before_scr, std=None):
    """A black piece, black in the original (before_scr) at every dot too, that is a strip or seen against lit dots: a picture's dark dots or
    its shadow, not a figure lost in the paper's colour (items c and f)"""
    return (before_scr is not None and all(max(layer[p][:3]) == 0 and colour_class(tuple(layer[p]), std) == _shown(before_scr, p[0], p[1], std) for p in on)
            and (strip(on) or dark_seen(after_scr, layer, on, std)))


def dark_seen(scr, layer, on, std=None):
    """A black piece meets a lit colour along at least half of its edge, as the build shows it: it is seen"""
    mine, black = set(on), colour_class((0, 0, 0), std)
    edge = [q for x, y in on for q in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)) if _on(q) and q not in mine]
    lit = [q for q in edge if (colour_class(tuple(layer[q]), std) if q in layer else _shown(scr, q[0], q[1], std)) != black]
    return 2 * len(lit) >= len(edge) > 0


class _Found(list):
    """A list of figure positions with a reason per position (.why)."""
    def __init__(self, *a):
        list.__init__(self, *a)
        self.why = {}


DEPTH_NEXT = 2               # the original's frames after a moment a reversed depth vote is asked again in
DEPTH_SEEN = 0.2             # share of an overlap and its ring where the original differs from the build's scenery: its figures are there


def depth_votes(before_scr, layer, std=None, after_scr=None):
    """(agree, reversed): pixels where two sprites overlap (layer.under, SpriteTap.layer()) and the front and the next one
    differ in ink (a colour other than the original's paper there); the original's pixel says which figure is in front.
    With after_scr (the build's own ULA screen: its scenery, the figures moved to sprites) a vote needs figures in both
    pictures, never scenery: per overlap (4-connected overlap pixels), the overlap and the ring round it must show the
    original differing from the build's scenery at DEPTH_SEEN or more of their pixels (the original draws a figure there;
    moments out of step put the build's figures over scenery the original shows bare, hudson_hawk's wire); a pixel where the
    build's scenery has ink that the original shows unchanged is scenery and does not vote; and an overlap where the original
    shows paper at half or more of the pixels where the front sprite's ink lies over ink (the back sprite's or the
    scenery's) is XOR-drawn in the original (ink over ink cancels), which says nothing of depth: it does not vote. Nor does an overlap of
    sprites one of which the original does not show at that moment: under half of its ink outside the overlap is ink there too
    (ms_pac_man: the ghost under her was elsewhere in the original's frame)."""
    agree = rev = 0
    under = getattr(layer, 'under', {})
    cand = [p for p, below in under.items() if below and p in layer and _on(p)]
    ink = lambda c, p: colour_class(tuple(c), std) != _paper(before_scr, p[0], p[1], std)
    who, alone = getattr(layer, 'who', None) or {}, {}
    for p, ns in who.items():
        if len(ns) == 1 and _on(p) and p in layer and ink(layer[p], p):
            alone.setdefault(ns[0], []).append(_bit(before_scr, p[0], p[1]))
    absent = {n for n, bits in alone.items() if 2 * sum(bits) < len(bits)}
    for reg in ([cand] if after_scr is None else _parts(dict.fromkeys(cand))):
        if after_scr is not None:
            ring = {(p[0] + i, p[1] + j) for p in reg for i in (-1, 0, 1) for j in (-1, 0, 1)}
            ring = [q for q in ring if _on(q)]
            seen = sum(1 for q in ring if _shown(before_scr, q[0], q[1], std) != _shown(after_scr, q[0], q[1], std))
            if seen < DEPTH_SEEN * len(ring) or any(absent.intersection(who.get(p, ())) for p in reg):
                continue
            both = [p for p in reg if ink(layer[p], p) and (ink(under[p][-1], p) or _bit(after_scr, p[0], p[1]))]
            if both and 2 * sum(1 for p in both if not _bit(before_scr, p[0], p[1])) >= len(both):
                continue
        for p in reg:
            if after_scr is not None and _bit(after_scr, p[0], p[1]) and \
                    _shown(before_scr, p[0], p[1], std) == _shown(after_scr, p[0], p[1], std):
                continue
            top, back = ink(layer[p], p), ink(under[p][-1], p)
            if top != back:
                if top == bool(_bit(before_scr, p[0], p[1])):
                    agree += 1
                else:
                    rev += 1
    return agree, rev


def depth_problem(before_scr, layer, std=None, after_scr=None, next_scrs=()):
    """A frame may end while the original is copying its picture to the screen, the front figure's box new and the rest old: a
    reversed vote is no fault when one of the original's next frames (next_scrs) shows as many pixels the right way round and
    hardly any reversed. A frame that only shows no vote (the figures moved on) excuses nothing."""
    a, r = depth_votes(before_scr, layer, std, after_scr)
    for scr in next_scrs if r >= DEPTH_MIN and r > a else ():
        a2, r2 = depth_votes(scr, layer, std, after_scr)
        if a2 >= max(DEPTH_MIN, r) and r2 < DEPTH_MIN:
            return None
    return ('the figures in front and behind are reversed against the original: %d overlap pixels show the back figure in '
            'front (%d agree); later-drawn figures go in front' % (r, a)) if r >= DEPTH_MIN and r > a else None


def _cell_ink(scr, cx, cy):
    return any(scr[(((cy * 8 + r) & 0xC0) << 5) | (((cy * 8 + r) & 7) << 8) | (((cy * 8 + r) & 0x38) << 2) | cx] for r in range(8))


OWN_INK = 0.5                # share of a sprite figure's ink pixels over the build's own ULA ink: its game drew that figure there


def with_small_pieces(parts):
    """The parts (4-connected) with every piece under 9 pixels joined to the part at a corner of it or one dot away: a rope or a
    line one dot wide falls apart at every step (saboteur_ii's harness), and such a piece alone is no figure. Larger parts are never joined to each other."""
    small = [set(p) for p in parts if len(p) < 9]
    out = [set(p) for p in parts if len(p) >= 9]
    ring = lambda p: {(x + i, y + j) for x, y in p for i in range(-2, 3) for j in range(-2, 3)}      # noqa: E731
    chains = []
    for p in small:                                      # small pieces that touch each other: one chain
        near = [c for c in chains if not ring(p).isdisjoint(c)]
        chains = [c for c in chains if c not in near] + [p.union(*near)]
    for c in chains:
        home = next((q for q in out if not ring(c).isdisjoint(q)), None)
        out.append(c) if home is None else home.update(c)
    return out


def _unseen(scr, p, colour):
    """Is a sprite pixel of this colour the same as what the screen under it shows there (its ink where the bit is set, else its paper)"""
    a = scr[6144 + (p[1] >> 3) * 32 + (p[0] >> 3)]
    under = tuple(_std()[((a if _bit(scr, *p) else a >> 3) & 7) + (8 if a & 0x40 else 0)])
    c = colour_class(tuple(colour))
    return c is not None and c == colour_class(under) and not a & 0x80


def flickers(around, layer, on):
    """An original's own flicker: its screen held ink under this figure (OWN_INK of it) within FLICKER frames BEFORE the moment and
    again within FLICKER frames AFTER it. A figure that went away is there before and never after: no flicker. around: (the
    original's screens of the frames before, of the frames after), or None."""
    return bool(around) and all(any(own_ink(scr, layer, on) >= OWN_INK for scr in side) for side in around)


def left_behind(before_scr, layer, after_scr=None, see_through=False, around=None):
    """Figures (4-connected sprite pixels, with_small_pieces()) over cells where the original shows no ink at all: a sprite left after its figure
    went. A figure over its own game's ink on the build's screen (after_scr: OWN_INK or more of its pixels inked, where the
    original's cells hold none) is no left-over: the build's game drew that figure there, so the two moments are out of step
    (the game flow shifted: random numbers stirred by other timing) and it is judged against the build's own screen. A stale
    sprite has no ink of its game under it and is still caught. The share is taken over the figure's ink pixels only (those
    not in the paper colour of the build's cell under them): a whole-tile opaque sprite is mostly paper, and its paper pixels
    say nothing about the ink under it. Paper pixels over the build's ink count against it (a sprite cannot hide its figure
    behind the build's ink). A figure that shows nothing - every pixel in the very colour the build's screen has at that place
    (the two black hand dots of a sprite cut away by scenery, over black paper) - is no figure anyone can see (.unseen).
    see_through (the notes' setting: outline sprites round bodies the game draws on the ULA): the pieces
    of one figure's sprites (figures()) are judged together, an up / down / left / right outline falls apart at every corner; its game's
    ink lies BESIDE the pieces, so OWN_INK of them must touch ink on the build's screen: an outline left over bare scenery has none.
    -> [(x, y) of each, its top-left pixel]; .resynced: the figures judged against the build's own
    screen."""
    out = _Found()
    out.resynced, out.unseen, out.flicker = [], [], []
    who = getattr(layer, 'who', None) if see_through else None
    whole = [[p for p, ns in who.items() if fig.intersection(ns)] for fig in figures(layer) if fig] if who else []
    for part in whole or with_small_pieces(_parts(layer)):
        on = [p for p in part if _on(p)]
        cells = {(x >> 3, y >> 3) for x, y in on}
        if cells and not any(_cell_ink(before_scr, cx, cy) for cx, cy in cells):
            if after_scr is not None and (beside_ink(after_scr, on) if whole else own_ink(after_scr, layer, on)) >= OWN_INK:
                out.resynced.append(min(part))
            elif after_scr is not None and all(_unseen(after_scr, p, layer[p]) for p in on):
                out.unseen.append(min(part))
            elif flickers(around, layer, on):
                out.flicker.append(min(part))
            else:
                out.append(min(part))
    return out


def left_on_menu(end, see_through=False):
    """The first screen after play ended on both sides (capture(): the `Pace pass` no longer runs, the screen of play is gone): sprites
    the build still shows where both screens are alike and its own holds no ink of theirs: a figure of play left on the menu (a menu that
    shows a figure has it on the original's screen, and the cells differ). end: {'before', 'after': (frame, screen, layer)}
    -> ([(x, y) of each], why it cannot be judged or None)"""
    if not end or not end.get('before') or not end.get('after'):
        return [], 'play did not end %s' % ('in the run' if not end or not (end.get('before') or end.get('after')) else
                                            'in the original\'s run' if not end.get('before') else 'in the build\'s run')
    (_, before, _), (_, after, layer) = end['before'], end['after']
    if cells_agree(before, after, figure_cells(layer)) < ROOM_MATCH:
        return [], 'the two show other screens then'
    if unmatched_figures(before, after, layer):
        return [], 'the original shows a figure then that the build has no sprite on: another moment of the same scene'
    out = []
    for part in _parts(layer):
        on = [p for p in part if _on(p)]
        cells = {(x >> 3, y >> 3) for x, y in on}
        if cells and all(_cell_seen(before, *c) == _cell_seen(after, *c) for c in cells) and (
                beside_ink(after, on) if see_through else own_ink(after, layer, on)) < OWN_INK:
            out.append(min(part))
    return out, None


def shown_later(screens, scr, layer):
    """The frame of the original's run ({frame: screen}) whose scenery away from the figures is most like the build's screen -> (share, frame)"""
    import numpy as np
    view = lambda b: (np.frombuffer(b[:6144], np.uint8).reshape(3, 8, 8, 32).transpose(0, 2, 3, 1).reshape(768, 8), np.frombuffer(b[6144:6912], np.uint8))      # noqa: E731
    skip = {(c % 32 + i) + 32 * (c // 32 + j) for c in figure_cells(layer) for i in (-1, 0, 1) for j in (-1, 0, 1)}
    keep, best = np.array([c not in skip for c in range(768)]), []
    if not keep.any():
        return 1.0, None
    bits, attr = view(bytes(scr))
    for f, b in screens.items():
        got = view(b)
        best.append((float(((got[0] == bits).all(1) & (got[1] == attr))[keep].mean()), f))
    near = sorted(best, reverse=True)[:8]                     # the quick count is by bytes; the real one by what each cell shows
    return max(((scenery_share(screens[f], scr, layer), -f) for _, f in near), default=(0.0, 0))


STATE_GAP = 2                # pixels round a sprite in which the original's ink counts as that sprite's figure
STATE_BLOB = 12              # least pixels of the original's own ink (not on the build's screen) that make a figure without a sprite
RANDOM_PIXELS = 32           # pixels by which the original's own screen differs from a control run's for "another state"
RANDOM_RUNS = 2              # ... in this many control runs: the game's figures go by its timing (one may be a frame caught mid-draw)


def unmatched_figures(before_scr, after_scr, layer):
    """Figures of the original that the build has no sprite on: ink of the original that is not on the build's screen, further
    than STATE_GAP from every sprite pixel, in blobs (cells that touch) of STATE_BLOB pixels or more. -> [(x, y) of each]."""
    near = {(x + i, y + j) for x, y in layer for i in range(-STATE_GAP, STATE_GAP + 1) for j in range(-STATE_GAP, STATE_GAP + 1)}
    cells = {}
    for i in range(6144):
        only = before_scr[i] & ~after_scr[i]
        if only:
            x, y = (i & 31) * 8, (i >> 5 & 0xC0) | (i >> 2 & 0x38) | (i >> 8 & 7)
            for k in range(8):
                if only & 0x80 >> k and (x + k, y) not in near:
                    cells.setdefault((x >> 3, y >> 3), []).append((x + k, y))
    out = []
    while cells:
        todo = [next(iter(cells))]
        got = cells.pop(todo[0])
        while todo:
            cx, cy = todo.pop()
            for c in [(cx + i, cy + j) for i in (-1, 0, 1) for j in (-1, 0, 1)]:
                if c in cells:
                    got = got + cells.pop(c)
                    todo.append(c)
        if len(got) >= STATE_BLOB:
            out.append(min(got))
    return sorted(out)


def same_state(before_scr, after_scr, layer):
    """The two pictures show the game's figures in the same places: no sprite where the original shows no figure, and no figure
    of the original without a sprite."""
    return not left_behind(before_scr, layer, after_scr) and not unmatched_figures(before_scr, after_scr, layer)


R_TURNS = (37, 74)           # the control runs item e adds: the original with its R register this much on (a seed the build's
                             # hooks turn too: they run other instructions)


def timing_random(own, others):
    """The original alone, at one frame: its screen and those of the control runs (the same keys; the interrupt later, or the R
    register turned). True when RANDOM_RUNS of them show other figures: the game takes its figures' places from its timing."""
    differ = lambda o: sum(bin(x ^ y).count('1') for x, y in zip(own[:6144], o[:6144]))
    return sum(differ(o) >= RANDOM_PIXELS for o in others) >= RANDOM_RUNS


def beside_ink(scr, on):
    """Share of an outline's pixels with ink of the screen under them or at one of their 8 neighbours."""
    ink = lambda x, y: _on((x, y)) and _bit(scr, x, y)
    return sum(any(ink(x + i, y + j) for i in (-1, 0, 1) for j in (-1, 0, 1)) for x, y in on) / float(len(on))


def own_ink(after_scr, layer, on):
    """Share of a figure's ink pixels (sprite colour other than the paper of the build's cell under it) that sit over the build's
    own ULA ink, less its paper pixels that sit over that ink; 0.0 when the figure has no ink pixel."""
    ink = [p for p in on if colour_class(tuple(layer[p])) != _paper(after_scr, p[0], p[1])]
    if not ink:
        return 0.0
    mine = set(ink)
    hit = sum(_bit(after_scr, x, y) for x, y in ink)
    hid = sum(_bit(after_scr, x, y) for x, y in on if (x, y) not in mine)
    return (hit - hid) / float(len(ink))


def hidden_figures(after_scr, layer, std=None, before_scr=None):
    """Figures (9 or more pixels) with under STAND_OUT of their pixels in a colour other than the paper behind them; with before_scr (the
    original at the same moment) not a picture's own dark dots or shadow (own_shade())."""
    out = []
    for part in _parts(layer):
        on = [p for p in part if _on(p)]
        if len(on) < 9:
            continue
        differ = sum(1 for p in on if colour_class(tuple(layer[p]), std) != _paper(after_scr, p[0], p[1], std))
        if differ < STAND_OUT * len(on) and not own_shade(after_scr, layer, on, before_scr, std):
            out.append(min(on))
    return out


def _cell_seen(scr, cx, cy):
    """_cell() as far as it shows: a cell with no set pixel, or whose ink is its paper, and no flash shows its paper only, so its pixels and
    its ink are left out (and bright too on black paper). (Trashman: the original's cars leave their ink behind on 80 cells of blank black road.
    Through the Trap Door: about 300 cells of black on black with the menu's text still in them.)"""
    bits, a = _cell(scr, cx, cy)
    if a & 0x80 or any(bits) and a & 7 != a >> 3 & 7:
        return bits, a
    return bytes(8), a & 0x78 if a & 0x38 else 0


def _elsewhere(s):
    """Item g's words on where the original shows the build's scenery (capture(): 'elsewhere')"""
    got = s.get('elsewhere')
    return '' if not got or got[1] is None else '; at best %.0f %%, the original\'s frame %d' % (got[0] * 100, got[1])


def scenery_share(before_scr, after_scr, layer):
    """Share of the cells away from the figures (figure cells and their 8 neighbours left out) equal, bitmap and attribute as
    shown (_cell_seen)."""
    near = set()
    for c in figure_cells(layer):
        cx, cy = c % 32, c // 32
        near |= {(cx + i, cy + j) for i in (-1, 0, 1) for j in (-1, 0, 1)}
    keep = [(cx, cy) for cy in range(24) for cx in range(32) if (cx, cy) not in near]
    if not keep:
        return 1.0
    return sum(1 for cx, cy in keep if _cell_seen(before_scr, cx, cy) == _cell_seen(after_scr, cx, cy)) / len(keep)


SEE_THROUGH = 'See-through'
SEE_MATCH = 0.9              # a see-through game: share of the hole pixels showing what the original shows there


def see_through_setting(notes):
    """The game's own setting (A1 records it, per game): `- See-through: yes: <evidence>` where the original shows its figures
    see-through (ORed or XORed over scenery with no mask: the background shows through the body on the original screen).
    Anything else is the default: solid inside the mask. -> (see-through?, problem: `yes` with no evidence words)."""
    v = field(section(notes, 'Patch plan') or notes, SEE_THROUGH) or field(notes, SEE_THROUGH)
    m = re.match(r'(?i)\s*(?:yes|see-through)\b[\s:,;-]*(.*)$', v or '')
    if not m:
        return False, None
    if len(m.group(1).split()) < 3:
        return True, ('`- %s: yes` names no evidence: say what the original shows (figures ORed or XORed over scenery with no '
                      'mask, the background through the body), or remove it for the default, solid' % SEE_THROUGH)
    return True, None


ULA_LEVEL, NEXT_LEVEL = 205, 182     # a Spectrum colour without BRIGHT in the original's picture, and its palette level (5 of 7) in a sprite's


def _shade(rgb):
    """A colour as the machine shows it: the ULA's level and a sprite's palette entry of the same level are one shade."""
    return bytes(NEXT_LEVEL if c == ULA_LEVEL else c for c in rgb)


def _seen(pic, p):
    i = (p[1] * 256 + p[0]) * 3
    return _shade(pic[i:i + 3])


def original_figure_holes(shot, holes):
    """Of the mask holes, those inside the original's figure (owner, 2026-12-22: item c counts only holes inside the original's
    figure): at the same place in the original's matched frame the original shows something other than what the build shows
    through the hole (its figure's ink or its own masked area, where the build shows background or paper). Where the original
    shows the same as the build there, the hole is background the figure frames (between the legs and the shadow), not a
    see-through body, whatever the build's mask says. Without both pictures every hole counts. -> set of (x, y)."""
    a, b = shot.get('before_pic'), judged_pic(shot)
    if a is None or b is None:
        return set(holes)
    return {p for p in holes if not _on(p) or _seen(a, p) != _seen(b, p)}


def see_through_match(shot, holes):
    """A see-through game: the share of the hole pixels where the sprite build's picture shows what the original's does."""
    pts = [p for p in holes if _on(p)]
    if not pts or judged_pic(shot) is None:
        return 1.0
    o = lambda pic, p: bytes(pic[(p[1] * 256 + p[0]) * 3:(p[1] * 256 + p[0]) * 3 + 3])
    return sum(1 for p in pts if o(shot['before_pic'], p) == o(judged_pic(shot), p)) / len(pts)


# --- the owner's colour and outline rules (2026-12-22; docs/LOOK.md "The rules for colours, outlines and items") ---------------
FIGURE_COLOURS = 'Figure colours'
ATTR_SQUARES = 'Attribute squares'
FIG_MIN = 16                 # pixels a figure part needs before its shape is a key for its colour (bullets and dots are not)
SQUARE_MIN = 2               # attribute cells of one moment before a figure's colour block counts (one cell can be scenery)


def _declared(notes, key, words):
    """`- KEY: WORD: <evidence>` in the Patch plan (or anywhere in the notes): -> (declared?, problem: no evidence words)."""
    v = field(section(notes or '', 'Patch plan') or notes or '', key) or field(notes or '', key)
    m = re.match(r'(?i)\s*(?:%s)\b[\s:,;-]*(.*)$' % words, v or '')
    if not m:
        return False, None
    if len(m.group(1).split()) < 3:
        return True, '`- %s: %s` names no evidence: say what in the game shows it, or remove the line' % (key, v.strip())
    return True, None


def figure_colours_setting(notes):
    """`- Figure colours: game: <figure>, <figure>: <evidence>`: the game itself writes these figures' own colours (a colour byte that
    changes, a flash it draws), so a figure may change colour between moments; `- Figure colours: by type: <evidence>` where
    two figure types share one shape in their own fixed colours. Anything else: one fixed colour per figure type.
    -> (declared?, problem)."""
    return _declared(notes, FIGURE_COLOURS, 'game|by type')


def figure_colours_names(notes):
    """The figures a `- Figure colours: game: <figure>, <figure>: <evidence>` line names; [] when it names none."""
    v = field(section(notes or '', 'Patch plan') or notes or '', FIGURE_COLOURS) or field(notes or '', FIGURE_COLOURS)
    m = re.match(r'(?i)game\s*:\s*([^:]*\w[^:]*):\s*\S', (v or '').strip())
    return [t.strip() for t in re.split(r',|\band\b', m.group(1)) if t.strip()] if m and figure_colours_kind(notes) == 'game' else []


def figure_colours_kind(notes):
    """'game' or 'by type' when the `- Figure colours:` line says so with evidence, else None."""
    on, why = figure_colours_setting(notes)
    v = field(section(notes or '', 'Patch plan') or notes or '', FIGURE_COLOURS) or field(notes or '', FIGURE_COLOURS)
    return None if not on or why else 'game' if v.strip().lower().startswith('game') else 'by type'


COLOURS_KEPT = 'Colours kept'


def colours_kept_setting(notes):
    """`- Colours kept: #RRGGBB, #RRGGBB: owner YYYY-MM-DD, "<their words>"`: colours the owner chose to keep although the original
    never shows them. Only these exact colours, only for that fault of item f; copied from words the owner said, never written
    for them. -> (['#RRGGBB'], 'YYYY-MM-DD, "words"', problem: a line that cannot be read excuses nothing)"""
    import datetime
    v = field(section(notes or '', 'Patch plan') or notes or '', COLOURS_KEPT) or field(notes or '', COLOURS_KEPT)
    if not v:
        return [], '', None
    m = re.match(r'(#[0-9A-Fa-f]{6}(?:\s*,\s*#[0-9A-Fa-f]{6})*)\s*:\s*owner,?\s+(\d{4}-\d\d-\d\d)\s*,\s*["\u201c]([^"\u201c\u201d]*\w[^"\u201c\u201d]*)["\u201d]', v.strip())
    try:
        datetime.date(*map(int, m.group(2).split('-')))
    except (AttributeError, ValueError):
        return [], '', '`- %s: %s` is not read: it needs the colours, the date and the owner\'s own words (#RRGGBB, ...: owner YYYY-MM-DD, "...")' % (COLOURS_KEPT, v.strip())
    return sorted({c.strip().upper() for c in m.group(1).split(',')}), '%s, "%s"' % (m.group(2), m.group(3).strip()), None


def attribute_squares_setting(notes):
    """`- Attribute squares: kept: <reason and evidence>`: an item the build cannot convert keeps its attribute squares.
    -> (kept?, problem)."""
    return _declared(notes, ATTR_SQUARES, 'kept')


SCREEN_COLOUR = re.compile(
    r"(?i)\b(?:per frame|each frame|every frame|at (?:each|every|that|the) (?:plot|frame|draw|moment)|at run[- ]?time|at the hook"
    r"|from the attribute byte|from the (?:screen )?cells? under|cells? under (?:the|its|each|his|her) (?:figure|top-left|middle)"
    r"|cell\b[^.;()]{0,30}\b(?:at|under) (?:the|its|each|his|her) (?:figure's )?(?:middle|top|centre|center)"
    r"|(?:ink|paper) of each cell|the figure's cells show|on-screen (?:ink|colour)|of the screen cells"
    r"|(?:what|as) the original shows (?:on|in|under) (?:the )?(?:screen|figure's cells|cells?|that cell)"
    r"|reads? the (?:ink|paper|colour) the original shows)\b")
RULE_0422 = ('owner rule 2026-12-22 (docs/LOOK.md "The rules for colours, outlines and items"): one fixed colour per figure, never read '
             'from the screen at run time; the main player\'s body in the original\'s own colour, dark white (Spectrum white, not bright) only where it has none; each other figure type '
             'one colour chosen once; a figure follows varying colours only where the game itself writes that figure\'s own colours '
             '(`- Figure colours: game: <figure>: <evidence>`)')


def default4_problem(notes):
    """A1 / B1 notes: a `- Default 4:` line that says the figure's colour is read from the screen at run time (the cell under
    it, per frame, at the hook) breaks the owner's colour rule of 2026-12-22, unless the notes declare that the game writes
    the figures' own colours. -> problem or None."""
    if figure_colours_kind(notes) == 'game':
        return None
    for line in (notes or '').splitlines():
        if re.match(r'\s*[-*]\s*Default 4\b', line):
            m = SCREEN_COLOUR.search(line)
            if m:
                return 'the `- Default 4:` line reads the colour from the screen ("%s"): %s' % (m.group(0), RULE_0422)
    return None


def _front_parts(layer):
    """Each sprite figure's front pixels as 4-connected parts: [{(x, y): rgb}]."""
    who, out = getattr(layer, 'who', None), []
    for fig in figures(layer):
        if fig is None or not who:
            mine = dict(layer)
        else:
            mine = {p: layer[p] for p, ns in who.items() if ns and ns[-1] in fig and p in layer}
        out += [{p: mine[p] for p in part} for part in _parts(mine)]
    return out


def _whole_parts(layer):
    """_front_parts() with the pixels other figures hide: a right outline half behind another figure is still a right one."""
    who, under, out = getattr(layer, 'who', None), getattr(layer, 'under', {}), []
    if not who:
        return _front_parts(layer)
    for fig in figures(layer):
        mine = {}
        for p, ns in who.items():
            k = max((i for i, n in enumerate(ns) if n in fig), default=None)
            if k is not None and p in layer:
                stack = under.get(p, []) + [layer[p]]
                mine[p] = stack[k] if len(stack) == len(ns) else layer[p]
        out += [{p: mine[p] for p in part} for part in _parts(mine)]
    return out


def split_outline(part):
    """(body pixels, outline pixels, outline colours) of a figure part, None when it shows no outline or is too thin or too
    unclear to tell (nexclash/figsplit.py)."""
    from nexclash import figsplit
    s = figsplit.split(part)
    return (s.body, s.line, s.colours) if s.kind == 'outline' else None


INK_LEAST = 9                # pixels of the original's figure needed to know its own lines, or its gaps


def original_ink(shot, points):
    """The ink the original's own figure has at these pixels: set there and not on the build's screen, whose figures are sprites
    (scenery ink is on both). A set, None without both screens."""
    b, a = shot.get('before_scr'), shot.get('after_scr')
    return None if b is None or a is None else {p for p in points if _on(p) and _bit(b, *p) and not _bit(a, *p)}


OWN_LINE = 0.66              # share of a line's pixels the original shows in the same colour, and of its outer side that shows another


def _own_line(shot, part, sp):
    """Is a figure's edge line the game's own drawing (a cartoon's black line, a flag's frame), not an outline the build added? The
    original's picture has it there, in its colour, and it stands out from what is round it. An added one is not there, or only
    looks so on a background of its own colour. The picture, not the ink bits: a line can be paper; but paper where the original
    hides the scenery's ink (the build's screen has it there) may be its mask's surround: 'mask'. -> True, 'mask' or False"""
    from nexclash import figsplit
    pic = shot.get('before_pic') if comparable(shot) else None
    front = shot.get('layer') or part                            # not where another figure hides it
    line = [p for p in (sp.line or [p for p, k in figsplit.depth(part).items() if k == 1]) if _on(p) and front.get(p) == part[p]]
    if pic is None or not line:
        return False
    std = _std()
    b, a = shot['before_scr'], shot['after_scr']
    hid = sum(_bit(a, *p) and not _bit(b, *p) for p in line) > (1 - OWN_LINE) * len(line)
    at = lambda p: colour_class(tuple(pic[(p[1] * 256 + p[0]) * 3:(p[1] * 256 + p[0]) * 3 + 3]), std)
    rim = [(p, q) for p in line for q in figsplit._near([p], figsplit.N4) if q not in part and _on(q)]
    return (sum(at(p) == colour_class(tuple(part[p]), std) for p in line) >= OWN_LINE * len(line)
            and bool(rim) and sum(at(p) != at(q) for p, q in rim) >= OWN_LINE * len(rim)) and ('mask' if hid else True)


def _as_the_original(shot, part, sp):
    """At this moment the original's own picture has every pixel of the figure's line, corner dots and all, in the line's colour, and most of the
    line stands out from the ground there: the build added nothing that can be seen. Every pixel, where _own_line() asks for most; so less of the
    outer side need show another colour (scenery of the line's colour beside it). This moment only: it says nothing of the figure elsewhere."""
    from nexclash import figsplit
    if not shot or not comparable(shot) or not shot.get('before_pic') or not sp.line:
        return False
    pic, std, front = shot['before_pic'], _std(), shot.get('layer') or part
    at = lambda p: colour_class(tuple(pic[(p[1] * 256 + p[0]) * 3:(p[1] * 256 + p[0]) * 3 + 3]), std)        # noqa: E731
    line = [p for p in sp.line if _on(p)]
    if len(line) < INK_LEAST or any(front.get(p) != part[p] or at(p) != colour_class(tuple(part[p]), std) for p in line):
        return False
    rim = [at(q) != at(p) for p in line for q in figsplit._near([p], figsplit.N4) if q not in part and _on(q)]
    return 2 * sum(rim) > len(rim)


def _own_rims(part, sp):
    """Every outline colour is the colour of what it stands round (most of its pixels have it inside, within 3 pixels): two figures
    that touch, each with a rim in its own colour, not one outline in two."""
    def round_own(c):
        line = [p for p in sp.line if part[p] == c]
        return 2 * sum(any(part.get((x + i, y + j)) == c and (x + i, y + j) in sp.body for i in range(-3, 4) for j in range(-3, 4))
                       for x, y in line) > len(line)
    return all(round_own(c) for c in sp.colours)


def own_lines(shots, none=False):
    """The figures (figlog.art()) whose edge line is the game's own at any moment: at another one the background may hide it.
    -> {art: True, or 'mask': seen only where it could be the original's mask surround as well}; .parts: [(pixels, the same)]
    of those figures, for one the clip window cuts (_cut_own()); .drawn: the outline colours the original draws itself (_drawn_edges())
    where it shows the figure at the same place, for the moments at which it stands elsewhere; .corners: (corner dots the original shows too, those
    its masks blank, those it does not show) of the figures standing at the same place. none: the notes say, with evidence, that the build adds
    no outline (`- Figure outline: none: ...`), kept as .none."""
    from nexclash import figlog, figsplit
    out = _Own()
    out.parts, out.none = [], none
    for s in shots:
        for part in _whole_parts(s.get('layer') or {}):
            sp = figsplit.split(part)
            out.drawn |= _drawn_edges(s, part, sp) if len(sp.colours) > 1 else frozenset()
            if sp.diagonal and not sp.thick and s.get('before_pic') and original_ink(s, part):
                same, blanks = _blanked(s, part, sp)
                left = sp.diagonal - same - _edges_in(s['layer'], part, _mask_pics(s), sp.diagonal)
                out.corners = tuple(map(sum, zip(out.corners, (len(same), blanks, len(left)))))
            is_ = sp.kind in ('outline', 'unsure') and _own_line(s, part, sp)
            if is_:
                out[figlog.art(part)] = True if is_ is True else out.get(figlog.art(part), is_)
                out.parts.append((part, is_))
    return out


class _Own(dict):
    """own_lines(): {art: True or 'mask'}; .parts; .drawn."""
    parts, drawn, corners, none = (), frozenset(), (0, 0, 0), False


def _cut_own(part, clip, own):
    """A figure at the clip window's edge has another picture than the whole one: it is the game's own all the same when it is,
    pixel for pixel and colour for colour, what the window leaves of a figure known so (or of its mirror image), CUT_LEAST of that
    figure at least. -> True, 'mask' or None"""
    if not clip or not part:
        return None
    inside = lambda p: clip[0] <= p[0] <= clip[2] and clip[1] <= p[1] <= clip[3]        # noqa: E731
    x0, y0, x1, y1 = min(p[0] for p in part), min(p[1] for p in part), max(p[0] for p in part), max(p[1] for p in part)
    if not (x0 <= clip[0] or y0 <= clip[1] or x1 >= clip[2] or y1 >= clip[3]):
        return None
    anchor, colour = next(iter(part.items()))
    best = None
    for whole, is_ in getattr(own, 'parts', ()):
        if best is True or len(part) >= len(whole) or len(part) < CUT_LEAST * len(whole):
            continue
        for w in (whole, {(-x, y): c for (x, y), c in whole.items()}):
            for (x, y), c in w.items():
                if c != colour:
                    continue
                dx, dy = anchor[0] - x, anchor[1] - y
                if all(part.get((i + dx, j + dy)) == k for (i, j), k in w.items() if inside((i + dx, j + dy))) and \
                        sum(inside((i + dx, j + dy)) for i, j in w) == len(part):
                    best = True if is_ is True else is_
                    break
    return best


CUT_NARROW = 0.15            # of a cut line's dots that go on at least, where the engine's picture has to prove the rest
CUT_GAP = 8                  # lines: scenery in front of a figure that cuts it into strips is no wider


def _closed_by_scenery(shot, layer, part, sp):
    """A figure cut by scenery in front along any line (a boot behind a corner post), the scenery's own line there in the outline's colour, or by
    the screen's edge: its inside dots at the cut are no second outline colour. Every edge dot of another colour must have such a neighbour, or the
    figure's next piece, on each open side; then the figure is read again with all that is not in the outline's colour as its body, so a corner dot
    or a second line of the build's own stays a fault. -> the split to judge"""
    from nexclash import figsplit
    edge = {p: [q for q in figsplit._near([p], figsplit.N4) if q not in part] for p in part}
    edge = {p: out for p, out in edge.items() if out}
    cols = [part[p] for p in edge]
    line = max(sorted(set(cols)), key=cols.count)
    odd = [p for p in edge if part[p] != line]
    pic, std = shot.get('after_pic'), _std()
    if not odd or 2 * len(odd) >= len(edge) or not pic:
        return sp
    ink = lambda q: colour_class(tuple(pic[(q[1] * 256 + q[0]) * 3:(q[1] * 256 + q[0]) * 3 + 3]), std) == colour_class(tuple(line), std)        # noqa: E731

    def closed(p, q):                                              # a line, not bare ground of that colour: another colour, or the screen's edge, comes behind it
        if not _on(q) or q in layer:
            return True
        dx, dy = q[0] - p[0], q[1] - p[1]
        on = [(q[0] + dx * k, q[1] + dy * k) for k in range(1, CUT_GAP)]
        return ink(q) and any(not _on(b) or b not in layer and not ink(b) for b in on)
    if not all(closed(p, q) for p in odd for q in edge[p]):
        return sp
    two = figsplit.split(part, {p for p in part if part[p] != line})
    return two if two.kind == 'outline' and len(two.colours) == 1 else sp


def _cut_rows(part, layer, shown=None):
    """The dots of a strip's top and bottom line where something in front cuts the figure: beyond the line, over the strip's whole width, no dot of
    the layer for CUT_GAP lines at most, then the layer goes on under (over) CUT_SHOWN (or `shown`) of the line's dots. -> set of (x, y)"""
    xs, ys, out = [p[0] for p in part], [p[1] for p in part], set()
    for y, step in ((min(ys), -1), (max(ys), 1)):
        row = {p for p in part if p[1] == y}
        for k in range(1, CUT_GAP + 2):
            if any((x, y + step * k) in layer for x in range(min(xs), max(xs) + 1)):
                if k > 1 and sum((x, y + step * k) in layer for x, _ in row) >= (shown or CUT_SHOWN) * len(row):
                    out |= row
                break
    return out


def _body_pics(shot):
    """The engine's named pictures with the body in the mask's place: _edges_in() then gives the dots of the inside that are not the line's colour"""
    return [(n, 0, 0, line, body, True) for n, _, body, line, _ in shot.get('pictures') or ()]


def _whole_picture(part, pictures):
    """Is a figure one of the engine's named pictures (look_pictures()), either way round, dot for dot: the line's dots in one colour, every other
    dot of the picture in another, and no dot more or less? Then nothing in it is the build's: neither a corner of its ring nor a light dot of its
    inside that lies behind the ring (Black Raven's hand). A dot added round it, a corner filled in, a silhouette in one colour: not that picture."""
    x0, y0, n = min(p[0] for p in part), min(p[1] for p in part), len(part)
    for _, _, _, line, mask in pictures:
        if len(mask) != n or len(line) < INK_LEAST or not line < mask:
            continue
        for turn in (1, -1):
            dx, dy = x0 - min(turn * x for x, _ in mask), y0 - min(y for _, y in mask)
            put = lambda dots, t=turn, i=dx, j=dy: {(t * x + i, y + j) for x, y in dots}       # noqa: E731
            if put(mask) == part.keys():
                ink = put(line)
                if len({part[p] for p in ink}) == 1 and not {part[p] for p in ink} & {part[p] for p in part.keys() - ink}:
                    return True
    return False


def _drawn_edges(shot, part, s):
    """The outline colours of a figure that the original draws itself: at OWN_LINE or more of that colour's line pixels its picture has the figure's own
    ink (not the scenery's: the build's screen has none there) in that colour: a shadow at the feet, not an outline the build added."""
    pic = shot.get('before_pic') if shot and comparable(shot) else None
    if pic is None:
        return frozenset()
    std, b, a = _std(), shot['before_scr'], shot['after_scr']
    at = lambda p: colour_class(tuple(pic[(p[1] * 256 + p[0]) * 3:(p[1] * 256 + p[0]) * 3 + 3]), std)        # noqa: E731
    line = {c: [p for p in s.line if part[p] == c and _on(p)] for c in s.colours}
    return frozenset(c for c, ps in line.items() if len(ps) >= 4 and
                     sum(_bit(b, *p) and not _bit(a, *p) and at(p) == colour_class(tuple(c), std) for p in ps) >= OWN_LINE * len(ps))


def outline_problems(layer, shot=None, own=None):
    """The owner's outline rule (2026-12-22): 1 pixel, only the up / down / left / right neighbours of the figure, one fixed
    colour. -> [(kind, first pixel, count)] kind 'diagonal' (outline pixels that touch the figure only corner to corner), 'thick'
    (a second pixel out), 'colours' (more than one outline colour in one figure); .splits: [(first pixel, figsplit.Split, the
    figure's pixels)] of every figure; .game: {NAME: pixels} that would have been faults and are the game's own ink (_game_ink()). shot: with it the original's own lines are known where its figure stands in the same
    place, so one of them in the outline's colour is no second outline pixel. own: own_lines() of the run (None: of this moment);
    such a figure's kind is 'own', and its line is not judged as an outline ('unsure' where it may be
    the mask's surround: a second pixel out is a fault then)."""
    from nexclash import figlog, figsplit
    own = own_lines([shot] if shot else ()) if own is None else own
    out, found, who = {}, _Found(), getattr(layer, 'who', {})
    found.splits, found.game, corners, ends, maybe = [], {}, [], [], []
    for part in _whole_parts(layer):
        ink = original_ink(shot, [p for p in part if layer.get(p) == part[p]]) if shot and comparable(shot) else None
        if ink is not None:
            d = figsplit.depth(part)
            if len(ink) < INK_LEAST or sum(1 for p in ink if d[p] == 1) > ON_EDGE * len(ink):
                ink = None                                       # no figure of the original here, or not in this place
            else:                                                # inside, scenery ink the original shows says nothing: not outline
                ink |= {p for p in part if d[p] > 1 and _on(p) and _bit(shot['before_scr'], *p)}
        s = figsplit.split(part, ink)
        its = _game_ink(part, (shot.get('game_masks') or {}).get('pics', ()), getattr(layer, 'clip', None)) if shot else None
        if its:                                                    # the game's own line, by its own bytes: only what the build added is judged
            n, two = len(s.diagonal) + len(s.thick), figsplit.split(part, its[1])
            if two.kind == 'outline':
                s = two
            else:                                                  # little of the edge is the build's: judge just what the picture does not hold
                beside = its[1] | figsplit._near(its[1], figsplit.N4)   # a pixel right beside the game's drawing is where an outline belongs
                s.diagonal, s.thick = ({p for p in ps if p not in beside} for ps in (s.diagonal, s.thick))
                s.diagonal, s.thick = (ps if len(ps) > 1 else set() for ps in (s.diagonal, s.thick))
                rest = [part[p] for p in s.line or () if p not in its[1]]
                s.colours = frozenset(c for c in s.colours or () if rest.count(c) >= figsplit.PART * sum(k == 1 for k in figsplit.depth(part).values()))
            found.game[its[0]] = max(found.game.get(its[0], 0), n - len(s.diagonal) - len(s.thick))
        if s.kind == 'outline' and s.diagonal and not s.thick and shot:     # a line two pixels thick stays a fault, whoever drew it
            edge = _edges_in(layer, part, _mask_pics(shot), s.diagonal)     # corners the game's artwork has: its mask's own dots
            s.diagonal = s.diagonal - edge
            same, blanks = _blanked(shot, part, s)
            if getattr(own, 'none', False) and ink is not None and len(s.diagonal - same) <= STRAY * len(same):
                maybe.append(s)
            seen = ink is None and getattr(own, 'corners', (0, 0, 0))[0 if getattr(own, 'none', False) else 1] >= INK_LEAST and own.corners[2] <= STRAY * own.corners[0]
            if (ink is not None or s.diagonal <= same) and not (seen and own.none):
                corners.append((s, same, blanks))
            elif seen:
                s.kind, s.diagonal = 'unsure', set()
                s.why = 'corner dots on its line, the original shows no such figure here; at other moments the game\'s own drawing has them'
        is_ = (own.get(figlog.art(part)) or _cut_own(part, getattr(layer, 'clip', None), own)) if s.kind in ('outline', 'unsure') else None
        if s.kind == 'outline' and (s.diagonal or s.thick) and shot and _whole_picture(part, shot.get('pictures') or ()):
            s, is_ = figsplit.Split('own', part, 'the figure is a picture of the game, dot for dot, its ring too'), None
        if is_ == 'mask' and s.kind == 'outline' and s.depth == 1 and (s.diagonal or s.thick):
            s = figsplit.Split('unsure', part, 'a line with corners that the original has too: drawn by the game, or its mask\'s surround (then up, down, left, right only)')
        elif is_ is True:
            s = figsplit.Split('own', part, 'the line round it is the game\'s own')
        elif s.kind == 'outline' and s.diagonal and not s.thick and _as_the_original(shot, part, s):
            s = figsplit.Split('own', part, 'the original shows the whole line here, corner dots and all')
        # a figure built of sprites half a box apart (batman's door frame) is several figures to figures(): at the seam its line goes on in the
        # next one, and the cut looks like a corner. A corner with nothing beside it still counts
        seam = lambda p, part=part: any(q in layer and q not in part for q in ((p[0] + 1, p[1]), (p[0] - 1, p[1]), (p[0], p[1] + 1), (p[0], p[1] - 1)))
        if len(s.colours) > 1:                                     # what the original draws there itself is no second outline; one colour stays
            s.colours = s.colours - _drawn_edges(shot, part, s) - (getattr(own, 'drawn', frozenset()) if ink is None else frozenset()) or s.colours
        if len(s.colours) > 1 and s.kind == 'outline' and shot:
            s = _closed_by_scenery(shot, layer, part, s)
        if len(s.colours) > 1 and s.kind == 'outline':             # nor is the inside where scenery in front cuts the figure (ring ropes)
            cut = _cut_rows(part, layer)
            edge = {p for p in s.line if any(q not in part for q in figsplit._near([p], figsplit.N4))}
            narrow = edge & _cut_rows(part, layer, CUT_NARROW) - cut            # one leg goes on below the rope: only the engine's picture proves the cut
            line = {part[p] for p in edge - cut - narrow}
            if narrow and shot and len(line) == 1:
                body = {p for p in narrow if part[p] not in line}
                cut = cut | narrow if body and body <= _edges_in(layer, part, _body_pics(shot), body) else cut
            rest = frozenset(part[p] for p in edge - cut)          # (dots further in count as line only because their colour did)
            if cut and len(rest) == 1:
                inside = _edges_in(layer, part, _body_pics(shot), cut) if shot else set()
                s.diagonal = s.diagonal - cut
                if all(p in inside for p in edge & cut if part[p] not in rest):
                    s.colours = rest
                else:
                    s.kind, s.colours = 'unsure', frozenset()
                    s.why = ('a second colour only where scenery in front cuts the figure, and no picture of the engine says whether it is its '
                             'inside: look')
        if len(s.colours) > 1:                                     # nor is the inside where the figure's next piece goes on (the neck between two sprites)
            rim = [p for p in s.line if any(q not in part for q in figsplit._near([p], figsplit.N4))]      # a dot further in is no outline
            goes_on = lambda p, part=part: any((p[0] + i, p[1] + j) in layer and (p[0] + i, p[1] + j) not in part for i in (-1, 0, 1) for j in (-1, 0, 1))
            s.colours = frozenset(c for c in s.colours if not (any(seam(p) for p in rim if part[p] == c) and all(goes_on(p) for p in rim if part[p] == c))) or s.colours
        if len(s.colours) > 1 and s.kind == 'outline' and figsplit.apart(part, s.line):
            s.kind, s.colours = 'unsure', frozenset()
            s.why = 'pieces well apart, each with an outline in one colour: several figures whose sprites touch, or one: look'
        each = [{part[p] for p in s.line if n in who.get(p, ())} for n in {n for p in part for n in who.get(p, ())}]
        if len(s.colours) > 1 and (each and not any(len(c) > 1 for c in each) or _own_rims(part, s)):       # one colour a sprite: two figures side by side?
            s.kind, s.why, s.colours = 'unsure', 'the outline has another colour in each sprite: one figure, or two side by side', frozenset()
        found.splits.append((min(part), s, part))
        ends.append((s, seam))
    # proven at INK_LEAST corner dots of this moment that the original's own masks blank the scenery there: corners it shows itself are its own;
    # one it does not show was added by the build
    if sum(n for _, _, n in corners) >= INK_LEAST:
        for s, same, _ in corners:
            left = s.diagonal - same
            same = same | left if len(left) <= max(1, STRAY * len(same)) else same
            s.diagonal = s.diagonal - same
    for s in maybe:                                                # the notes: the build adds no outline; and the original shows the same dots here
        if s.diagonal:
            s.kind, s.diagonal = 'unsure', set()
            s.why = 'corner dots on its line, the original shows them too, on a ground that does not tell whose they are; the notes say the build adds no outline'
    for s, seam in ends:
        for kind, pts in (('diagonal', [p for p in s.diagonal if not seam(p)]), ('thick', s.thick), ('colours', s.line if len(s.colours) > 1 else ())):
            if pts:
                first, n = out.get(kind, (min(pts), 0))
                out[kind] = (first, max(n, len(s.colours)) if kind == 'colours' else n + len(pts))
    found.extend((k, out[k][0], out[k][1]) for k in ('diagonal', 'thick', 'colours') if k in out)
    return found


ON_EDGE = 0.2                # the original's ink on at most this share of a figure's edge: inside its outline, the same place


OUTLINE_WHY = {'diagonal': 'outline pixel(s) that touch the figure only diagonally (up, down, left, right neighbours only)',
               'thick': 'outline pixel(s) a second pixel out from the figure (an outline is 1 pixel)',
               'colours': 'outline colours in one figure (an outline stays one fixed colour)'}


def colour_changes(shots):
    """The owner's colour rule (2026-12-22) on the moments alone, for a run with no figure log (figure_colour_faults()). A figure's
    art (figlog.art(): its picture without the colours, mirror images the same) whose body colours (the pixels inside its outline, the outline left out) differ
    between two places, at one moment or between moments, is one figure in two colours. -> [fault text]."""
    from nexclash import figlog
    seen, out = {}, []
    for s in shots:
        for part in _front_parts(s.get('layer') or {}):
            if len(part) < FIG_MIN:
                continue
            sp = split_outline(part)
            body = sp[0] if sp else set(part)
            cols = frozenset(tuple(part[p]) for p in body)
            key = figlog.art(part)
            at = (s['frame'], min(part))
            was = seen.setdefault(key, (cols, at))
            if was[0] != cols:
                hx = lambda cs: '/'.join(sorted('#%02X%02X%02X' % c for c in cs)[:3])
                out.append('one figure in two colours: %s at frame %d %s, %s at frame %d %s (one fixed colour per figure type, '
                           'never read from the screen; `- %s: game: <figure>: <evidence>` where the game writes them)'
                           % (hx(was[0]), was[1][0], was[1][1], hx(cols), at[0], at[1], FIGURE_COLOURS))
                seen[key] = (cols, at)
    return out


COLOUR_HELP = ('(one fixed colour per figure type, never read from the screen; `- %s: game: <figure>: <evidence>` where the game writes them, `by '
               'type: <evidence>` where two types share one shape)' % FIGURE_COLOURS)


def figure_colour_faults(shots, kind=None, names=()):
    """Item f, one fixed colour per figure over the whole run (owner, 2026-12-22). kind: figure_colours_kind() of the notes, or True
    ('game'); names: the figures its line names (figure_colours_names()). The run's figure log judges (nexclash/figlog.py); with none
    (no sprite seen, or shots made by hand) the moments do (colour_changes()), and what is not judged is said. `game` covers as many
    changing figures as it names: more is a fault, and which figure a change belongs to is only seen in the pictures.
    -> (faults, notes, what was not judged or None)"""
    game = bool(kind) and kind != 'by type'
    log = next((s['figures'] for s in shots if s.get('figures') is not None), None)
    if log is None or not log.figures():
        faults, notes, n = [] if kind and not game else colour_changes(shots), [], 0
        n, open_ = len(faults), 'figure colours between the moments (no sprite figure was followed)'
        faults = faults[:3]
    else:
        faults, notes = log.verdict(by_type=kind == 'by type')
        n, lost = log.changed, log.untold()
        faults = ['%s %s' % (t, COLOUR_HELP) for t in faults]
        notes = ['%d figure(s) followed over %d frames for one colour each' % (len(log.figures()), log.frames)] + notes
        std = _std()
        same = log.one_cell(lambda ink, c: any(c) and colour_class(tuple(c), std) == std[(ink & 7) + (8 if ink & 0x40 else 0)])
        open_ = '; '.join(x for x in (
            '%d figure(s) followed but not read in most frames (first at frame %d %s): look for a colour that flickers' % (
                len(lost), lost[0].first, lost[0].at) if lost else '',
            '%d figure(s) only crossed cells whose ink is their colour (first at frame %d %s): one read from the cell would look the same' % (
                len(same), same[0].first, same[0].at) if same else '') if x) or None
    if game:
        said = ('the notes say the game sets the colours of %s' % ', '.join(names) if names else
                'the notes say the game sets its figures\' colours and name no figure (`- %s: game: <figure>: <evidence>`)' % FIGURE_COLOURS)
        if n > len(names) and names:
            faults = ['%d figure(s) change colour, %s: %s' % (n, said, faults[0])]
        else:
            open_ = '; '.join(x for x in (said + (': %d figure(s) change colour (%s)' % (n, faults[0].split(' (one fixed')[0]) if n else ', none seen to change')
                                          if n or not names else '', open_) if x) or None
            faults = []
    return faults, notes, open_


def _same_room(a, b, skip):
    return a is not None and b is not None and cells_agree(a, b, skip) >= ROOM_MATCH


def _stayed(a, b, cells, skip):
    """The scenery round a figure's cells is the same in two screens of one side: of the cells next to `cells` and not under a
    figure (skip), ROOM_MATCH show the same (_cell_seen(): ink left behind in a blank cell is no other scenery). A game that scrolls keeps its frame and most of its
    colours, so two moments pass for one room while another piece of scenery stands in each cell."""
    near = {c + 32 * j + i for c in cells for i in (-1, 0, 1) for j in (-1, 0, 1) if 0 <= c % 32 + i < 32 and 0 <= c // 32 + j < 24} - set(skip)
    seen = lambda scr, c: _cell_seen(scr, c % 32, c // 32)
    return bool(near) and sum(seen(a, c) == seen(b, c) for c in near) >= ROOM_MATCH * len(near)


def _cell_groups(cells):
    """A set of attribute cells in its 8-connected groups: about one figure each."""
    left, out = set(cells), []
    while left:
        todo, one = [left.pop()], set()
        while todo:
            c = todo.pop()
            one.add(c)
            near = {c + 32 * j + i for i in (-1, 0, 1) for j in (-1, 0, 1) if 0 <= c % 32 + i < 32} & left
            left -= near
            todo += near
        out.append(one)
    return out


ITEM_WORDS = r'(?i)\b(?:items?|pick-?ups?|objects?|platforms?|collectables?|bonus(?:es)?|fruits?|pills?|lifts?|bullets?|shots?)\b'


def items_on_ula(notes):
    """The words of the notes' `- Default N:` or `- Not covered:` lines that leave items on the ULA (`platforms, items and text stay on
    the ULA`), else ''. In brackets (a panel's own items) they do not count."""
    for line in (notes or '').splitlines():
        if re.match(r'\s*- (?:Default \d|Not covered)\b', line):
            for t in re.split(r'[.;:](?=\s|$)', re.sub(r'\([^()]*\)', '', line)):
                if re.search(r'\bULA\b', t) and re.search(r'(?i)\b(?:stays?|kept|keeps?|remains?|draws?|left)\b', t) and re.search(ITEM_WORDS, t):
                    return ' '.join(t.split())
    return ''


class CellLog:
    """What one side of the look showed at every frame in play: its 768 attributes and the cells its sprites are in or next to
    (boxes with one cell round them: a figure's colour block can be a cell larger than the figure)."""

    def __init__(self):
        self.rows, self.sprites = [], False                       # [(frame, attributes, cells near a sprite)]
        self.wrote = None                                         # the before side's: ColourTap.wrote

    def add(self, frame, attrs, boxes=()):
        near = set()
        for x, y, w, h in boxes:
            near.update(cy * 32 + cx for cy in range(max(0, (y >> 3) - 1), min(23, (y + h - 1 >> 3) + 1) + 1)
                        for cx in range(max(0, (x >> 3) - 1), min(31, (x + w - 1 >> 3) + 1) + 1))
        self.rows.append((frame, bytes(attrs), near))
        self.sprites = self.sprites or bool(near)

    def stay(self, frame):
        """The rows up to `frame` with the room that is there then, without a break."""
        rows = [r for r in self.rows if r[0] <= frame]
        k = len(rows)
        while k and rows:
            _, at, near = rows[k - 1]
            keep = [i for i in range(768) if i not in near and i not in rows[-1][2]]
            if keep and sum(at[i] == rows[-1][1][i] for i in keep) < ROOM_MATCH * len(keep):
                break
            k -= 1
        return rows[k:]


def sprite_boxes(tap):
    """[(x, y, width, height)] of the sprites a moment shows, for CellLog.add(): those a Copper list placed too (SpriteTap.shown() runs it)."""
    return [(x, y) + tuple(16 << s for s in tap.scale(tap.attr[n])) for n, x, y, _, _ in tap.shown()]


class ColourTap:
    """Who gives each cell its colour on the before side: .wrote {cell: [(frame, PC, colour)]}, one entry for the same PC and colour in a row. Writes at
    0x5800-0x5AFF; a 128K game's writes to a screen paged in at 0xC000 are not seen (then room_colour() says nothing). now: the frame, set by the caller."""

    def __init__(self):
        self.wrote, self.now = {}, 0

    def attach(self, sim):
        """-> the simulator to run (a new one for a plain list memory)."""
        sim = _own_memory(sim)
        mem, R, wrote, tap = sim.memory, sim.registers, self.wrote, self
        base = type(mem).__setitem__

        class Tapped(type(mem)):
            def __setitem__(s, a, v):
                if a.__class__ is int and 0x5800 <= a < 0x5B00:
                    h, pc = wrote.setdefault(a - 0x5800, []), R[24]
                    if not h or h[-1][1:] != (pc, v):
                        h.append((tap.now, pc, v))
                base(s, a, v)
        mem.__class__ = Tapped
        return sim


ROOM_CELLS, ROOM_CODE, ROOM_FRAMES = 192, 64, 60      # who draws a room: code (within so many bytes) that gave so many cells a colour in so many frames before it stood there


def room_colour(wrote, cell, since, frame):
    """The room's own colour of a cell on the before side, by who wrote it: (colour, does the cell show it at `frame`), (None, False) where that cannot
    be told. The room's drawer colours a quarter of the screen while the room is drawn (up to frame `since`); what other code puts over it
    later is a figure's, however long the figure stands there."""
    h = [w for w in (wrote or {}).get(cell, ()) if w[0] <= frame]
    if not h:
        return None, False
    drawn = {}                                                    # {PC: the cells it wrote while the room was drawn}
    for c, ws in wrote.items():
        for f, pc, _ in ws:
            if since - ROOM_FRAMES <= f <= since + 3:
                drawn.setdefault(pc, set()).add(c)
    room = lambda pc: len(set().union(*(cs for q, cs in drawn.items() if abs(q - pc) <= ROOM_CODE))) >= ROOM_CELLS      # noqa: E731
    known = {pc: room(pc) for pc in {pc for _, pc, _ in h}}
    if known[h[-1][1]]:
        return h[-1][2], True
    return next((v for _, pc, v in reversed(h) if known[pc]), None), False


def left_cells(s, cells):
    """Of `cells` (no sprite there, build and original differ): (those whose colour the BUILD changed since a sprite came, those of them
    where the original still shows what the build had before: one is enough, those that cannot be told). The original's colour alone
    proves nothing: it may paint the cells its figures cross and leave them so (underground's red trail). From the build's own frames
    (s['cells_log']): its colour just before the first sprite came near, in this stay in the room; none before one was there, and the original
    never changed the cell either: a square of the build's where the original shows the room there, by who wrote it (room_colour()). Where a
    figure of the original's stands there from the start and colours it (phantomas' bird), the build is clean with the room's colour, and
    with any other it is not told."""
    log, base = s.get('cells_log'), s.get('before_log')
    left, sure, open_ = [], [], []
    rows = log.stay(s['after_frame'] if s.get('after_frame') is not None else s['frame']) if log else []
    if not rows:
        return left, sure, list(cells)
    since = s['frame'] - (rows[-1][0] - rows[0][0])
    theirs = [r[1] for r in base.rows if since <= r[0] <= s['frame']] if base else []
    for c in cells:
        now, orig = s['after_scr'][6144 + c], s['before_scr'][6144 + c]
        i = next((i for i, r in enumerate(rows) if c in r[2]), None)
        if i is None:                                              # no sprite came near in this stay
            if rows[0][1][c] != now:
                (open_ if log.sprites else left).append(c)
        elif i == 0:
            own, shows = room_colour(getattr(base, 'wrote', None), c, since, s['frame'])
            if theirs and all(t[c] == orig for t in theirs) and shows:
                left.append(c)
            elif own is None or own != now:
                open_.append(c)
        else:
            was = {rows[i - 1][1][c], rows[max(0, i - 4)][1][c]}   # and a little earlier: a colour that ran ahead of its sprite
            if now not in was:
                left.append(c)
                if was == {orig}:
                    sure.append(c)
            elif len(was) > 1:
                open_.append(c)
    return left, sure, open_


def _bar_cells(s, t, under, skip):
    """Cells under a figure that belong to a bar of one row (energy, time) which is shorter at moment t: the original has the build's colour there at s, and
    so do two cells or more that go on beside them in the row with no figure, at both moments; above and below the row it is another colour. The square
    of a figure that stands beside scenery of its colour is higher than a row, or its colour is not in the free cells at t."""
    a, b, u = s['after_scr'], s['before_scr'], t['after_scr']
    out = set()
    for c in under:
        v = a[6144 + c]
        if v != b[6144 + c] or any(0 <= c + d < 768 and a[6144 + c + d] == v for d in (-32, 32)):
            continue
        for d in (-1, 1):
            q, free = c + d, 0
            while q // 32 == c // 32 and q >= 0 and a[6144 + q] == v == b[6144 + q]:
                free += q not in skip and u[6144 + q] == v
                q += d
            if free >= 2:
                out.add(c)
    return out


def attribute_squares(shots):
    """The owner's item rule (2026-12-22): an item carries its colour inside its own shape and outline, never in attribute
    squares. A cell under a sprite at one moment whose build attribute differs from the cell's own, figure-free attribute (the
    same cell at another moment of the same room with no sprite over it, where the build and the original agree) shows the
    figure's colour block; a cell with no sprite over it where the build differs from the original, a sprite was there at
    another moment of the room, and the build's own colour changed since one came (left_cells), holds a square left behind. The scenery round the figure must be the same at both moments
    (_stayed): in a game that scrolls, the cell held another piece of it. -> [fault text]; .open: [cells whose change could not be told]."""
    out = _Found()
    out.open = []
    cells = [figure_cells(s.get('layer') or {}) for s in shots]
    ok = [s.get('after_scr') is not None and s.get('before_scr') is not None for s in shots]
    for k, s in enumerate(shots):
        if not ok[k]:
            continue
        shown, behind = [], []
        for j, t in enumerate(shots):
            if j == k or not ok[j]:
                continue
            skip = cells[k] | cells[j]
            if not (_same_room(s['before_scr'], t['before_scr'], skip) and _same_room(s['after_scr'], t['after_scr'], skip)):
                continue
            stayed = lambda of: sorted(c for g in _cell_groups(of) if _stayed(s['after_scr'], t['after_scr'], g, skip) for c in g)
            bar = _bar_cells(s, t, cells[k] - cells[j], skip)
            for c in stayed(cells[k] - cells[j]):
                if c in bar:
                    continue
                free = t['before_scr'][6144 + c]
                if (t['after_scr'][6144 + c] == free and s['after_scr'][6144 + c] != free and c not in shown
                        and _cell_seen(s['after_scr'], c % 32, c // 32)[1] != _cell_seen(t['after_scr'], c % 32, c // 32)[1]):
                    shown.append(c)
            for c in stayed(cells[j] - cells[k]):
                if s['after_scr'][6144 + c] != s['before_scr'][6144 + c] and c not in behind:
                    behind.append(c)
        behind, sure, open_ = left_cells(s, behind)
        if len(open_) >= SQUARE_MIN and not behind:
            out.open.append('%d in frame %d%s (first cell %d, %d)' % (len(open_), s['frame'], _at(s), open_[0] % 32, open_[0] // 32))
        for what, cs in (('shows its colour as attribute squares', shown), ('left attribute squares behind', behind)):
            if len(cs) >= SQUARE_MIN or cs is behind and sure:
                out.append('frame %d%s: a figure %s in %d cell(s) (first cell %d, %d): an item carries its colour inside its '
                           'own shape and outline (`- %s: kept: <reason and evidence>` for one that cannot be converted)'
                           % (s['frame'], _at(s), what, len(cs), cs[0] % 32, cs[0] // 32, ATTR_SQUARES))
    return out


def squares_open(shots, one):
    """Figures attribute_squares() could say nothing of, that may stand on a square of their own (a pickup that never moves, or
    another room at each moment): at every moment SQUARE_MIN and half or more of the figure's cells hold the original's attribute, under
    a quarter of the cells round them have it, and no other moment of the room shows the cell with no figure. one(layer, pixels): the figure. -> [where]"""
    out, cells = {}, [figure_cells(s.get('layer') or {}) for s in shots]
    for k, s in enumerate(shots):
        b, a = s.get('before_scr'), s.get('after_scr')
        if b is None or a is None:
            continue
        free = set()
        for j, t in enumerate(shots):
            if j != k and t.get('before_scr') is not None and t.get('after_scr') is not None and _same_room(b, t['before_scr'], cells[k] | cells[j]):
                free |= cells[k] - cells[j]
        for part in _front_parts(s['layer']):
            if len(part) < FIG_MIN:
                continue
            mine = figure_cells(part)
            near = {c + 32 * j + i for c in mine for i in (-1, 0, 1) for j in (-1, 0, 1) if 0 <= c % 32 + i < 32 and 0 <= c // 32 + j < 24} - cells[k]
            round_ = [a[6144 + c] for c in near]                  # a block a row larger than its figure is still a block
            odd = [c for c in sorted(mine - free) if a[6144 + c] == b[6144 + c] and round_.count(a[6144 + c]) * 4 < len(round_)]
            e = out.setdefault(one(s['layer'], part), [True, 'frame %d%s, cell %s' % (s['frame'], _at(s), divmod(odd[0], 32)[::-1] if odd else '')])
            e[0] &= len(odd) >= max(SQUARE_MIN, len(mine) / 2.0) and bool(round_)
    return [e[1] for e in out.values() if e[0]]


FILLED_MIN = 4               # sprite pixels over one figure's holes and gaps, beyond its 1-pixel surround, before item h fails
SAME_PICTURE = 0.9           # share of a sprite's pixels in the ink's colour that are the original's ink there, and the other way
DITHER = 0.1                 # share of a figure's ink with no ink beside it: more is a dithered body, whose paper is no gap
IN_PLACE = 0.9               # share of the original's figure ink that lies on the sprite's ink colours: the same place and pose
SHIFT = 3                    # pixels a figure out of step is looked for each way
MASKED_MIN = 3               # scenery pixels in a gap the original must hide before its mask is known to blank that gap
MASKED_SHOWN = 0.2           # ... and the share of the gap's scenery pixels it may still show there


def _ink_side(layer, part, mine, line=()):
    """A sprite's pixels in its ink colours: those most of whose pixels, the outline (line) left out, are the original's ink (mine);
    with none, a sprite of one colour (a gap filled in its own ink colour); with more, another picture: nothing."""
    n, hit = {}, {}
    for p in part:
        if p not in line:
            n[layer[p]] = n.get(layer[p], 0) + 1
            hit[layer[p]] = hit.get(layer[p], 0) + (p in mine)
    inks = {c for c in n if 2 * hit[c] >= n[c]} or (set(n) if len(n) == 1 else set())
    return {p for p in part if layer[p] in inks and p not in line}


def _in_place(layer, part, mine, line=()):
    """Is the ink the original's figure at the sprite's own place, in its pose? The ink lies on the sprite's ink (_ink_side()) or its
    line, what the sprite leaves open inside itself aside (ink off the sprite may be scenery where all the sprite's ink is covered),
    and no step of up to SHIFT pixels lays it better. A gap filled in any colour changes none of it; a moment out of step does."""
    body = _ink_side(layer, part, mine, line)
    if not body:
        return False
    lies = len(mine & body)
    on = len(mine & (body | set(line)))
    if on < IN_PLACE * len(mine - _holes(dict.fromkeys(part), dict.fromkeys(part))) and (
            on < IN_PLACE * len(mine.intersection(part)) or lies < max(INK_LEAST, IN_PLACE * len(body))):
        return False
    return not any(len({(x + i, y + j) for x, y in mine} & body) > lies + 1 for i in range(-SHIFT, SHIFT + 1) for j in range(-SHIFT, SHIFT + 1))


def _figure_ink(shot, part, others=()):
    """The ink of the original's own figure in a sprite figure's box, the original's screen against scenery with no figure in it:
    1 the build's own screen, where the build draws the figure as a sprite only; 2 with the figure still on that screen:
    another moment of the same room with no sprite in the box; 3 plain paper, where neither screen has ink in or round the box
    outside the figure. Only where the sprite is the same picture in the same place: 1 _in_place(), 2 and 3 also its pixels in the
    ink's colour are the ink's (SAME_PICTURE). -> (ink pixels, that screen or None for plain paper) or None: the figure cannot be
    told, or the original's stands elsewhere or in another pose."""
    before, after = shot['before_scr'], shot['after_scr']
    x0, x1, y0, y1 = min(p[0] for p in part), max(p[0] for p in part), min(p[1] for p in part), max(p[1] for p in part)
    box = [(x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)]
    ink = lambda scr: {p for p in box if _bit(before, *p) and not (scr is not None and _bit(scr, *p))}
    layer = shot['layer']
    cut = split_outline({p: layer[p] for p in part})
    line = cut[1] if cut else ()

    def figure(scr, sure):
        """The figure's ink against this scenery, with its ink over scenery ink by the colour the sprite has there; None when too
        little, or when the sprite is another picture or stands elsewhere (sure: there may be scenery in it)."""
        mine, n = ink(scr), {}
        if len(mine) < INK_LEAST:
            return None
        for p in mine:
            n[layer.get(p)] = n.get(layer.get(p), 0) + 1
        top = max(n, key=n.get)
        if sure and (top is None or n[top] < SAME_PICTURE * len(mine) or n[top] < SAME_PICTURE * sum(
                1 for p in part if layer[p] == top and not (scr is not None and _bit(scr, *p)))):
            return None
        if not _in_place(layer, part, mine, line):
            return None
        return mine | {p for p in part if top is not None and layer[p] == top and _bit(before, *p)}
    mine = figure(after, False)
    if mine:
        return mine, after
    rim = {(x, y) for x in range(x0 - 2, x1 + 3) for y in range(y0 - 2, y1 + 3) if _on((x, y))} - set(part)
    cells = figure_cells(layer)
    for t in others:
        if t is shot or t.get('before_scr') is None or t.get('after_scr') is None or any(p in t['layer'] for p in rim | set(part)):
            continue
        scr, skip = t['before_scr'], cells | figure_cells(t['layer'])
        if _same_room(before, scr, skip) and sum(_bit(before, *p) == _bit(scr, *p) for p in rim) >= ROOM_MATCH * len(rim):
            mine = figure(scr, True)
            if mine:
                return mine, scr
    if not any(_bit(before, *p) or _bit(after, *p) for p in rim - set(box)):
        mine = figure(None, True) or set()
        alone = sum(1 for x, y in mine if not {(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)} & mine)
        if mine and alone <= DITHER * len(mine):
            return mine, None
    return None


def figure_mask_setting(notes):
    """The notes' `- Figure mask: NAME frame N|all X0,Y0-X1,Y1 hole|body: <evidence>` lines, which settle a gap the shape alone cannot
    (nexclash/figmask.overrides()). -> ([(NAME, (x0, y0, x1, y1), 'hole' | 'body')], [lines that cannot be read])"""
    from nexclash import figmask
    got, bad = figmask.overrides(notes or '')
    return [(name, box, kind) for name, rows in sorted(got.items()) for _, box, kind in rows], bad


FRAME_EDGE = 15              # the most empty pixels a figure's frame may have before its ink (the notes' boxes count from the frame)
BOX_HIGHER = 4               # rows a line of exactly the region's size may stand higher: a line of scenery touching the head makes the ink box taller


def _settled(region, ink, lines):
    """The notes' line for this gap: its box is as large as the region (1 pixel each way) and at the region's place in the figure,
    as far as a picture tells: it does not show which figure or frame it is, or how far the ink stands inside the frame (0 to
    FRAME_EDGE pixels), and the figure may be mirrored. -> (NAME, 'hole' | 'body') or None"""
    box = lambda pts: (min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts))
    r, k = box(region), box(ink)
    for name, b, kind in lines:
        exact = b[2] - b[0] == r[2] - r[0] and b[3] - b[1] == r[3] - r[1]
        if abs((b[2] - b[0]) - (r[2] - r[0])) > 1 or abs((b[3] - b[1]) - (r[3] - r[1])) > 1 or \
                not (-BOX_HIGHER if exact else -1) <= b[1] - (r[1] - k[1]) <= FRAME_EDGE:
            continue
        if any(-1 <= b[0] - left <= FRAME_EDGE for left in (r[0] - k[0], k[2] - r[2])):
            return name, kind
    return None


GAPS_SAID = 24              # item h: gaps named in one line; more are counted


def every_gap(fh):
    """Item h: every filled gap of every figure of a moment, not the largest alone -> 'at (x, y): X0,Y0-X1,Y1 (N px), ...; ...'"""
    said, more = [], 0
    for fig in fh:
        boxes = fh.write.get(fig) or []
        take = boxes[:max(GAPS_SAID - sum(len(b) for _, b in said), 0)]
        more += len(boxes) - len(take)
        if take:
            said.append((fig, take))
    return '; '.join('at %s: %s' % (fig, ', '.join('%d,%d-%d,%d (%d px)' % (*box, n) for n, box in take)) for fig, take in said) + (
        '; %d more' % more if more else '')


class Gaps(_Found):
    """filled_holes(): the figures with a gap filled in; .why, .first by figure; .judged / .left: figures judged, and not;
    .see: every pixel a judged figure's gaps hold; .blank: [(figure, first pixel)] the original's own mask blanks a gap there;
    .same / .away: [pixels] the figures judged, and those left; .doubt: [(figure's pixels, box in it)] a closed plain region, filled in or left
    open, which the shape alone does not call body or hole; .notes: {NAME: 'hole' | 'body'} the notes' lines that settled one; .open: [(NAME, first pixel)] one they
    call body, left open; .masked: {NAME} the notes' `- Game mask:` lines whose picture a figure is; .belied: [(NAME, first pixel)] the
    original shows scenery inside that mask: not taken; .paper: figures with such a gap filled in the paper's own colour (.sampled: in two papers' colours, each its cell's)."""
    def __init__(self):
        _Found.__init__(self)
        self.first, self.judged, self.left, self.see, self.blank, self.paper, self.sampled = {}, 0, 0, set(), [], [], []
        self.notes, self.open, self.same, self.away, self.doubt, self.masked, self.belied = {}, [], [], [], [], set(), []
        self.write = {}            # {figure: [(pixels, (x0, y0, x1, y1))]} of its filled gaps, the largest first, as `- Figure mask:` lines write them

    def take(self, g):
        """Add what another Gaps found."""
        self.extend(g)
        for k, v in vars(g).items():
            w = getattr(self, k)
            w.update(v) if isinstance(v, (dict, set)) else w.extend(v) if isinstance(v, list) else setattr(self, k, w + v)


def _figures_in(layer, part):
    """A part's pixels by the sprite figure (figures()) that shows them, as 4-connected parts of 9 pixels or more; [] when one figure
    shows them all."""
    who, on = getattr(layer, 'who', None), set(part)
    mine = [{p: 1 for p in on if who.get(p) and who[p][-1] in fig} for fig in figures(layer) if fig] if who else []
    mine = [m for m in mine if m]
    return [q for m in mine for q in _parts(m) if len(q) >= 9] if len(mine) > 1 else []


def _stands_in(layer, part):
    """The pixels of the sprites that show a part, against those of the build's other figures: told by the sprite numbers (figures()), never by a
    colour. -> covers(p, region): does the part's own figure cover p of this gap? Another figure that stands in the gap, or behind it, fills
    nothing; a sprite figure that lies wholly inside the gap (or a pixel round it) is there to fill it and counts as the part's own."""
    who = getattr(layer, 'who', None)
    if not who or not getattr(layer, 'box', None):
        return lambda p, region: p in layer
    front = {who[p][-1] for p in part if who.get(p)}
    others = [f for f in figures(layer) if f and not f & front]
    rest, its, known = set().union(*others), [set() for _ in others], {}
    for p, ns in who.items():
        for f, has in zip(others, its):
            if f.intersection(ns):
                has.add(p)

    def covers(p, region):
        if p not in layer:
            return False
        ns = set(who.get(p) or ())
        if not ns or ns - rest:                                   # one of its own sprites covers it, in front or behind
            return True
        k = min(region)
        if k not in known:
            wide = {(x + i, y + j) for x, y in region for i in (-1, 0, 1) for j in (-1, 0, 1)}
            known[k] = [f for f, has in zip(others, its) if has and has <= wide]
        return any(ns & f for f in known[k])
    return covers


def _own_memory(sim):
    """The simulator, or for a plain list memory a new one over a copy of a class of its own, whose access can be watched."""
    mem = sim.memory
    if type(mem) is not list:
        return sim
    from nexclash.divergence import tap_memory
    new = type(sim)(tap_memory(mem), {})
    new.registers[:] = list(sim.registers)
    if sim.tracer is not None:
        new.set_tracer(sim.tracer)
    for k in set(vars(sim)) - set(vars(new)):                     # what its maker noted on it
        setattr(new, k, getattr(sim, k))
    return new


class ReadTap:
    """Which of the watched addresses the game's own code reads as data: .got {address: PC of the first}. banks: {bank}, the addresses from 0xC000
    count only with that bank there. Installed on a simulator before it runs (a list memory: a copy of its own class, attach())."""

    def __init__(self, watch):
        self.watch, self.got = watch, {}                          # watch: {address: bank or None}

    def attach(self, sim, st=None):
        """-> the simulator to run (a new one for a plain list memory)."""
        sim = _own_memory(sim)
        mem = sim.memory
        R, watch, got, base = sim.registers, self.watch, self.got, type(mem).__getitem__
        page = (lambda: st['p7ffd'] & 7) if st else lambda: getattr(mem, 'o7ffd', 0) & 7

        class Tapped(type(mem)):
            def __getitem__(s, a):
                if isinstance(a, int) and a in watch and a not in got:
                    pc = R[24]
                    if pc >= 0x4000 and not 0 <= a - pc < 4 and (watch[a] is None or a < 0xC000 or page() == watch[a]):
                        got[a] = pc
                return base(s, a)
        mem.__class__ = Tapped
        return sim


def game_masks(lines, peek, read):
    """The notes' `- Game mask:` lines (figmask.game_mask_lines()) against the game: peek(address, bank) its start state, read {address: PC} what
    its own code read as data over the before side's run. A line is never believed: its bytes must be a mask of its picture (game_pictures())
    and the game must read them. -> {'pics': [(NAME, w, h, ink, mask or None, its ink bytes were read too)] of the pictures the game read, 'bad': [refused, with the reason], 'unmet': [NAME of a good
    mask the game read no byte of in this run while it read another line's: not used, no fault: most pictures of a game are not in one run]}"""
    from nexclash import figmask
    out, unread = {'pics': [], 'bad': [], 'unmet': []}, []
    for d in lines:
        pics, why = figmask.game_pictures(d, lambda a: peek(a, d['bank']))
        by = lambda at: sum(a in read for a in at) >= MASK_READ * len(at)      # noqa: E731
        used = [p for p in pics if by(p[4] or p[5])]
        if why is None and not used:
            unread.append(d['name'])
        if why:
            out['bad'].append('`- Game mask: %s` refused: %s' % (d['name'], why))
        out['pics'] += [(d['name'],) + p[:4] + (by(p[5]),) for p in used]
    if out['pics']:
        out['unmet'] = unread
    else:
        out['bad'] += ['`- Game mask: %s` refused: no code of the game read its bytes in this run' % name for name in unread]
    return out


MASK_READ = 0.9              # share of a mask's bytes the game's code must read before the mask is one it uses


def _game_mask(fig, x0, y0, pics):
    """The game's own mask of the figure on the screen: that of the picture whose ink it is, pixel for pixel (IN_PLACE both ways). fig: ink pixels of
    the screen. -> (NAME, mask pixels from (x0, y0)) or None"""
    box = lambda pts: (min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts))
    f, best = box(fig), None
    for name, _, _, ink, mask in (p[:5] for p in pics if p[4] is not None):
        k = box(ink)
        for dx in {f[0] - k[0], f[2] - k[2]}:
            for dy in {f[1] - k[1], f[3] - k[3]}:
                n = sum((x + dx, y + dy) in fig for x, y in ink)
                if n >= IN_PLACE * max(len(fig), len(ink)) and (best is None or n > best[0]):
                    best = n, name, {(x + dx - x0, y + dy - y0) for x, y in mask}
    return best and best[1:]


def _spots(ink, has, dxs, dys, clip):
    """The shifts (dx, dy) of dxs x dys, in that order, that put every pixel of ink on one of has (with clip: every pixel that falls inside it)."""
    import numpy as np
    x0, y0, x1, y1 = min(x for x, _ in has), min(y for _, y in has), max(x for x, _ in has), max(y for _, y in has)
    grid = np.zeros((y1 - y0 + 3, x1 - x0 + 3), bool)                # a rim of nothing round the figure's dots
    for x, y in has:
        grid[y - y0 + 1, x - x0 + 1] = True
    left = np.array([(i, j) for i in dxs for j in dys]).reshape(-1, 2)
    dots = np.array(sorted(ink))
    for part in np.array_split(dots[np.argsort(np.arange(len(dots)) * 7919 % len(dots), kind='stable')], max(1, len(dots) // 16)):
        x, y = (left[:, None, k] + part[None, :, k] for k in (0, 1))
        ok = grid[np.clip(y - y0 + 1, 0, grid.shape[0] - 1), np.clip(x - x0 + 1, 0, grid.shape[1] - 1)]
        if clip:
            ok |= (x < clip[0]) | (x > clip[2]) | (y < clip[1]) | (y > clip[3])
        left = left[ok.all(axis=1)]
        if not len(left):
            break
    return [(int(i), int(j)) for i, j in left]


def _game_ink(part, pics, clip=None):
    """The pixels of a sprite figure that are the game's own ink: a named picture (game_masks()) that the game read, or its mirror image, every ink pixel of
    which the figure has in one colour, with no other pixel of that colour but on the figure's edge (an outline the build added). Tells the
    game's line from the build's where the original's screen shows no such figure at that moment. clip: the window (x1, y1, x2, y2) the build shows its
    sprites through; of a figure that stands at its edge only what lies inside is compared, CUT_LEAST of the picture's ink at least. -> (NAME, pixels) or None"""
    from nexclash import figsplit
    by, best, d = {}, None, None
    for p, c in part.items():
        by.setdefault(c, set()).add(p)
    xs, ys = [x for x, _ in part], [y for _, y in part]
    at = (min(xs) <= clip[0], min(ys) <= clip[1], max(xs) >= clip[2], max(ys) >= clip[3]) if clip else (False,) * 4
    inside = lambda p: clip[0] <= p[0] <= clip[2] and clip[1] <= p[1] <= clip[3]        # noqa: E731
    for name, _, _, straight, _, read in pics:
        if not read:
            continue
        for ink in (straight, {(-x, y) for x, y in straight}):
            kx, ky, lx, ly = min(x for x, _ in ink), min(y for _, y in ink), max(x for x, _ in ink), max(y for _, y in ink)
            for has in by.values():
                if len(has) < len(ink) and not any(at):
                    continue
                fx, fy, gx, gy = min(x for x, _ in has), min(y for _, y in has), max(x for x, _ in has), max(y for _, y in has)
                # by the left and the top side, an added outline a pixel further out. A side that is cut says nothing, and it may have cut the
                # picture's outermost pixel above or below as well: every place that holds all the figure shows is tried
                dxs = (fx - kx, fx - kx + 1) if not (at[0] or at[1] or at[3]) else (gx - lx - 1, gx - lx) if not (at[2] or at[1] or at[3]) else \
                    range(min(gx - lx - 1, fx - kx), max(gx - lx, fx - kx + 1) + 1)
                dys = (fy - ky, fy - ky + 1) if not any(at) else range(min(gy - ly - 1, fy - ky), max(gy - ly, fy - ky + 1) + 1)
                for dx, dy in _spots(ink, has, dxs, dys, clip if any(at) else None):
                    own = {(x + dx, y + dy) for x, y in ink}
                    if any(at):
                        whole, own = own, {p for p in own if inside(p)}
                        if len(own) < max(INK_LEAST, CUT_LEAST * len(whole)):
                            continue
                    if own <= has and (best is None or len(own) > len(best[1])):
                        d = d or figsplit.depth(part)
                        if all(d[p] == 1 for p in has - own):
                            best = name, own
    return best


def _blanked(shot, part, sp):
    """Corner dots of a figure's line that the original shows too, in the line's colour -> (those, how many of them the original's own mask
    blanks: scenery ink on the build's bare screen, none in the original)."""
    pic = shot.get('before_pic') if comparable(shot) else None
    if pic is None:
        return set(), 0
    std, b, a = _std(), shot['before_scr'], shot['after_scr']
    at = lambda p: colour_class(tuple(pic[(p[1] * 256 + p[0]) * 3:(p[1] * 256 + p[0]) * 3 + 3]), std)        # noqa: E731
    same = {p for p in sp.diagonal if _on(p) and at(p) == colour_class(tuple(part[p]), std)}
    return same, sum(_bit(a, *p) and not _bit(b, *p) for p in same)


STRAY = 1 / 6                # of the corner dots the original has itself: as many may be left over beside scenery that hides the dot they stood at


def _mask_pics(shot):
    """The pictures with the game's own mask: the notes' (game_masks()) and those the engine puts together from the game's bytes (look_pictures())"""
    return list((shot.get('game_masks') or {}).get('pics', ())) + [(n, 0, 0, line, mask, True) for n, _, _, line, mask in shot.get('pictures') or ()]


def _edges_in(layer, part, pics, dots):
    """_game_edges() of a figure for these dots of its line; a picture that figures() reads as two (a foot on sprites of its own) is looked for in all that hangs
    together with it"""
    out = _game_edges(part, pics)
    if pics and dots - out:
        out |= _game_edges({p: layer[p] for q in _parts(layer) if any(p in part for p in q) for p in q}, pics) & part.keys()
    if pics and dots - out:                            # behind scenery (ring ropes, a fence): strips of a figure; or behind another known picture (two blasts)
        front = set()
        _game_edges(dict(layer), pics, seen=front)
        out |= _game_edges(dict(layer), pics, cut=True, front=front) & part.keys()
    return out


def _game_edges(part, pics, cut=False, front=frozenset(), seen=None):
    """The dots round a sprite figure's ink that the game's own artwork has: of every named picture with a mask (game_masks()) that stands in the
    figure, straight or turned round, the mask's dots that are not its ink. A figure in front may hide some of it (SHOWN of its ink at least
    shows, in one colour; the rest lies under dots of the part): two figures that touch are one part here. With `cut` the rest may also lie where
    `part` (then the whole layer) has no dot at all, scenery in front of the figure hides it, or in `front`, another picture's place (CUT_SHOWN).
    `seen` gets the places of all pictures found. -> set of pixels"""
    import numpy as np
    by, out = {}, set()
    least = lambda ink: min(SHOWN * len(ink), max(CUT_SHOWN * len(ink), CUT_DOTS)) if cut else SHOWN * len(ink)        # noqa: E731
    for p, c in part.items():
        by.setdefault(c, set()).add(p)
    x0, y0, x1, y1 = min(p[0] for p in part), min(p[1] for p in part), max(p[0] for p in part), max(p[1] for p in part)
    sides = {c: np.array([p for p in h if (p[0] - 1, p[1]) not in h or (p[0] + 1, p[1]) not in h]) for c, h in by.items()}
    for _, _, _, straight, mask, read in pics:
        for turn in (1, -1) if read and mask and len(straight) >= INK_LEAST else ():
            ink, own = ({(turn * x, y) for x, y in s} for s in (straight, mask))
            ax, ay = x0 - min(x for x, _ in ink), y0 - min(y for _, y in ink)      # the shifts that keep the picture inside the part
            nx, ny = x1 - max(x for x, _ in ink) - ax + 1, y1 - max(y for _, y in ink) - ay + 1
            if nx < 1 or ny < 1:
                continue
            ends = np.array([q for q in ink if (q[0] - 1, q[1]) not in ink or (q[0] + 1, q[1]) not in ink])
            for c, has in by.items():
                if len(has) < least(ink):
                    continue
                by_x, by_y = ((sides[c][:, None, k] - ends[None, :, k]).ravel() - (ax, ay)[k] for k in (0, 1))
                ok = (by_x >= 0) & (by_x < nx) & (by_y >= 0) & (by_y < ny)
                votes = np.bincount(by_y[ok] * nx + by_x[ok], minlength=1)         # the shift that most ends of the picture's rows agree on
                for k in np.argsort(-votes, kind='stable')[:3]:
                    dx, dy = int(k) % nx + ax, int(k) // nx + ay
                    at = {(x + dx, y + dy) for x, y in ink}
                    n = len(at & has)
                    if n >= SHOWN * len(at) and at <= part.keys() or cut and n >= least(ink) and all(
                            p in has or p not in part or p in front for p in at):
                        out |= {(x + dx, y + dy) for x, y in own} - at
                        if seen is not None:
                            seen |= at | {(x + dx, y + dy) for x, y in own}
                        break
    return out & part.keys()


SHOWN = 0.7                  # of a picture's ink that must show for its mask's dots to be known as the game's own
CUT_SHOWN, CUT_DOTS = 0.5, 40    # behind scenery: this part of it is enough when so many dots show, each in its place and in one colour


CUT_LEAST = 1 / 3            # of a picture's ink that must lie inside the clip window for a cut figure to be known by it


def filled_holes(shot, others=(), lines=()):
    """Figures whose sprite fills a gap of the figure (owner, 2026-12-22: "The area between the legs should be see through!
    it's a person."): solid means the figure's body, not its box and not every paper pixel inside its outline. Per sprite
    figure (4-connected sprite pixels, 9 or more) with the original's figure known (_figure_ink(); .left counts the others: not
    judged, never a pass). nexclash/figmask.body_masks() gives that figure's holes and gaps. A hole with a doubt recorded (a closed
    plain region: a shirt or a ring) is a fault only where the original shows the scenery's ink through it and masks its figures
    (one that XORs shows it through a solid body too). A fault is FILLED_MIN or more sprite pixels over them, more than a pixel from the
    figure's ink (a 1-pixel surround or outline is allowed), where the build's picture differs from the original's.
    A gap the original's own mask blanks (it hides the scenery's ink there) may be open or filled in a fixed colour: both are
    right, but a fill that takes the colour of the cell behind is not (.sampled: two such colours in one figure; one alone
    cannot be told from a fixed colour at one moment: item f follows it over the run). others: the other moments. lines:
    figure_mask_setting() of the notes: a gap they call body may be filled (.open when it is not), one they call a hole counts
    whatever its shape says. shot['game_masks'] (game_masks()): a figure that is one of those pictures has the game's own mask as its body,
    unless the original shows scenery inside it. A part that several sprite figures build (a man against a door frame that is sprites too) and that shows a fault
    is judged again figure by figure: the ground between two figures is a gap of neither, and another figure that stands in a gap fills
    nothing (_stands_in()). -> Gaps"""
    out = Gaps()
    layer = shot.get('layer') or {}
    if shot.get('before_scr') is None or shot.get('after_scr') is None:
        return out
    for part in _parts(layer):
        got, each = _part_gaps(shot, part, others, lines), _figures_in(layer, part)
        known = _known_bodies(shot, part, shot.get('pictures') or ()) if got else set()
        if got and (each or known):
            got = Gaps()
            for q in each or [part]:
                got.take(_part_gaps(shot, q, others, lines, known))
        out.take(got)
    return out


def _ends(ink):
    """The first and last pixels of every run of an ink's rows"""
    return {(x, y) for x, y in ink if (x - 1, y) not in ink or (x + 1, y) not in ink}


BODY_OFF = 8                 # dots of an engine's picture that a side of the screen may cut off


def _known_bodies(shot, part, pictures):
    """The body pixels of the engine's own pictures (look_pictures(): name, ink, body; either way round) that stand in a part of several figures or of
    one: only where the ORIGINAL's screen shows the picture: SHOWN of its row ends and IN_PLACE of its ink (a figure in front may hide some), on the
    build's sprite. A side of the screen may cut the picture (feet below the last row): what is on the screen counts, SHOWN is of the whole picture.
    With the game's own mask (5th of a picture) all it covers counts, its rim too: the original draws there itself, so a line there fills no gap.
    Not believed where the original shows scenery inside the body. -> set of pixels"""
    import numpy as np
    before, after, out = shot['before_scr'], shot['after_scr'], set()
    x0, y0, x1, y1 = min(p[0] for p in part), min(p[1] for p in part), max(p[0] for p in part), max(p[1] for p in part)
    drawn = {(x, y) for x in range(max(0, x0), min(255, x1) + 1) for y in range(max(0, y0), min(191, y1) + 1) if _bit(before, x, y)}
    ends = np.array(sorted(_ends(drawn))).reshape(-1, 2)
    x0, y0, x1, y1 = x0 - BODY_OFF * (x0 <= 0), y0 - BODY_OFF * (y0 <= 0), x1 + BODY_OFF * (x1 >= 255), y1 + BODY_OFF * (y1 >= 191)
    for _, ink, body, *mask in pictures if len(ends) else ():
        for turn in (1, -1):
            ink_, body_ = ({(turn * x, y) for x, y in s} for s in (ink, body))
            if len(ink_) < INK_LEAST:                    # an all black or an empty picture tells nothing
                continue
            ax, ay = x0 - min(x for x, _ in ink_), y0 - min(y for _, y in ink_)
            nx, ny = x1 - max(x for x, _ in ink_) - ax + 1, y1 - max(y for _, y in ink_) - ay + 1
            if nx < 1 or ny < 1:
                continue
            mine = np.array(sorted(_ends(ink_)))
            i, j = ((ends[:, None, k] - mine[None, :, k]).ravel() - (ax, ay)[k] for k in (0, 1))
            ok = (i >= 0) & (i < nx) & (j >= 0) & (j < ny)
            votes = np.bincount(j[ok] * nx + i[ok], minlength=1)
            for k in np.flatnonzero(votes >= SHOWN * len(mine)):
                dx, dy = int(k) % nx + ax, int(k) // nx + ay
                at, whole = ({q for q in ((x + dx, y + dy) for x, y in s) if _on(q)} for s in (ink_, body_ | {(turn * x, y) for x, y in (mask[1] if len(mask) > 1 else ())}))
                if len(at & drawn) < IN_PLACE * len(at) or len(at.intersection(part)) < IN_PLACE * len(at):
                    continue
                behind = [q for q in whole - at if _on(q) and _bit(after, *q)]
                if len(behind) >= MASKED_MIN and sum(_bit(before, *q) for q in behind) > MASKED_SHOWN * len(behind):
                    continue
                out |= whole
    return out


def engine_pictures(shots, engine, snapshot):
    """An engine that puts its figures together at build time may name them for the look: look_pictures(snapshot) -> [(name, the original's
    ink, the body, the build's line dots, the game's own mask)], each a set of pixels."""
    got = getattr(engine, 'look_pictures', None)
    if got:
        pics = got(snapshot)
        for s in shots:
            s['pictures'] = pics


def _part_gaps(shot, part, others, lines, known=frozenset()):      # known: _known_bodies(), no pixel of them is a gap filled in
    """filled_holes() of one part. -> Gaps"""
    from nexclash import figmask
    out = Gaps()
    layer, before, after = shot['layer'], shot['before_scr'], shot['after_scr']
    a, b = shot.get('before_pic'), judged_pic(shot)
    for on in [[p for p in part if _on(p)]]:
        if len(on) < 9:
            continue
        got = _figure_ink(shot, on, others)
        if got is None:
            out.left += 1
            out.away.append(on)
            continue
        out.judged += 1
        out.same.append(on)
        covers = _stands_in(layer, on)
        fig, scenery = got
        x0, x1, y0, y1 = min(p[0] for p in on), max(p[0] for p in on), min(p[1] for p in on), max(p[1] for p in on)
        frame = x1 - x0 + 1, y1 - y0 + 1, {(x - x0, y - y0) for x, y in fig}
        its = _game_mask(fig, x0, y0, (shot.get('game_masks') or {}).get('pics', ()))
        if its and scenery is not None:                            # the game would hide the scenery there: does it? Only where the sprite does
            sprite = set(on)                                       # too: a door frame in front of the man cuts both alike (inside_outing)
            under = [p for p in ((x + x0, y + y0) for x, y in its[1] - frame[2]) if p in sprite and _bit(scenery, *p)]
            if len(under) >= MASKED_MIN and sum(_bit(before, *p) for p in under) > MASKED_SHOWN * len(under):
                out.belied.append((its[0], min(on)))
                its = None
        if its:
            out.masked.add(its[0])
        m = figmask.body_masks([frame], masks=[its[1]] if its else None)[0]
        gaps, body = m.see_through(sure=True), set(m.body)
        doubt = [r - gaps for r in m.holes if not r <= gaps]
        if lines:
            box = {(x, y) for x in range(m.w) for y in range(m.h)}
            for region in _parts(dict.fromkeys(box - m.ink)):
                said = _settled(region, m.ink, lines)
                if said:
                    out.notes[said[0]] = said[1]
                    bare = [(x + x0, y + y0) for x, y in region if (x + x0, y + y0) not in layer]
                    if said[1] == 'body' and len(bare) >= FILLED_MIN:
                        out.open.append((said[0], min(bare)))
                    doubt = [r for r in doubt if not r & set(region)]
                    gaps, body = (gaps | set(region), body - set(region)) if said[1] == 'hole' else (gaps - set(region), body | set(region))
            for region in _parts(dict.fromkeys(gaps)):       # a gap that is only a part of its blank area (a chest open at the neck)
                said = _settled(region, m.ink, [q for q in lines if q[2] == 'body'])
                if said:
                    out.notes[said[0]] = said[1]
                    gaps, body = gaps - set(region), body | {p for p in region if (p[0] + x0, p[1] + y0) in layer}
        if its:                                                    # the build may still cut the mask's surround: open there is no hole
            out.see |= {(x + x0, y + y0) for x, y in figmask.body_masks([frame])[0].see_through()}
        near = {(x + dx, y + dy) for x, y in body for dx in (-1, 0, 1) for dy in (-1, 0, 1)}
        out.see |= {(x + x0, y + y0) for x, y in gaps.union(*doubt)}
        bad, papers = [], {}
        hidden = {(x + x0, y + y0) for x, y in gaps.union(*doubt)}
        xor = scenery is not None and sum(_bit(scenery, *p) and not _bit(before, *p) and p not in hidden for p in _ink_side(layer, on, fig)) >= MASKED_MIN
        filled = []                          # (pixels filled, the gap's box) of every gap of this figure with a fill
        for region in _parts(dict.fromkeys(gaps)) + [sorted(r) for r in doubt]:
            here = [(x + x0, y + y0) for x, y in region]
            scen = [(x + x0, y + y0) for x, y in region if (x, y) not in near]
            scen = [p for p in scen if scenery is not None and _bit(scenery, *p)]
            fill = [(x + x0, y + y0) for x, y in region if (x, y) not in near and covers((x + x0, y + y0), here)]
            if len(scen) >= MASKED_MIN and sum(_bit(before, *p) for p in scen) <= MASKED_SHOWN * len(scen):
                out.blank.append((min(on), min(here)))
                for p in fill:
                    c = colour_class(tuple(layer[p]))
                    papers.setdefault(c if c == _paper(after, *p) else None, []).append(p)
            elif any(region[0] in r for r in doubt) and (xor or len(scen) < MASKED_MIN or sum(_bit(before, *p) for p in scen) < (1 - MASKED_SHOWN) * len(scen)):
                if sum((x, y) not in near for x, y in region) >= FILLED_MIN:
                    out.doubt.append((on, (min(p[0] for p in region), min(p[1] for p in region), max(p[0] for p in region), max(p[1] for p in region))))
            elif scenery is after or len(scen) >= MASKED_MIN or (scenery is None and m.gaps.intersection(region)):     # else a guess
                got = [p for p in fill if p not in known and (a is None or b is None or _seen(a, p) != _seen(b, p))]
                bad += got
                if got:
                    filled.append((len(got), (min(p[0] for p in region), min(p[1] for p in region),
                                              max(p[0] for p in region), max(p[1] for p in region))))
        own = {c: ps for c, ps in papers.items() if len(ps) >= FILLED_MIN}
        if own and None not in own:
            (out.sampled if len(own) > 1 else out.paper).append((min(on), min(own)))
        if len(bad) >= FILLED_MIN:
            out.append(min(on))
            out.why[min(on)] = len(bad)
            out.first[min(on)] = min(bad)
            out.write[min(on)] = sorted(filled, key=lambda q: (-q[0], q[1]))
    return out


class Items(dict):
    """{item letter: [faults]}; .unsure: {item letter: what of it could not be judged}, said wherever the item reads "pass";
    .none: the letters of them of which nothing at all was judged (never called a pass);
    .kept: the owner's kept colours that item f let through (colours_kept_setting()), '' for none; .player: what is open about the
    player's colour (presence_faults()), beside item f, not part of it; '' for nothing; .na: the items that do not apply."""
    def __init__(self, *a, **k):
        dict.__init__(self, *a, **k)
        self.unsure, self.none, self.kept, self.player, self.na = {}, set(), '', '', ()

    def not_judged(self, na=()):
        """The items that would read "pass" with a part not judged: {letter: why} (look/bulk_look.json `not_judged`; the B2 rule
        stamp reads it). An item with a fault, or not applicable (na), is not one."""
        return {k: t for k, t in sorted(self.unsure.items()) if not self.get(k) and k not in na and k not in self.na}

    def add(self, k, why):
        """One more thing of item k that could not be judged."""
        self.unsure[k] = '; '.join(x for x in (self.unsure.get(k), why) if x)


def c_part(text):
    """Item c holds two build rules. -> what one of its faults, or one thing it could not judge, is about: 'outline' (its shape,
    colour, presence), 'body' (solid inside the figure mask, the mask's surround included) or 'both' (no sprite to look at)."""
    if re.search(r'showed no sprite|with no sprites', text):
        return 'both'
    return 'outline' if re.search(r'(?i)\boutlines?\b', text) and 'do not stand out' not in text else 'body'


NO_OUTLINE = 'Figure without outline'


def no_outline_setting(notes):
    """`- Figure without outline: <colour> <what it is>: <evidence>` (one line a figure): a single-colour figure of a build that outlines
    others needs none itself. The colour by the look's name (`yellow`, `bright cyan`). Never the player's colour, nor black (a black outline
    looks the same). -> ([[ink, bright, what it is]], [problems]): a line with a problem excuses nothing"""
    from nexclash import playercolour
    ok, bad = [], []
    own = playercolour.setting(notes or '')[0]
    must = playercolour.wanted(own)
    for v in fields(section(notes or '', 'Patch plan'), NO_OUTLINE) or fields(notes, NO_OUTLINE):
        m = re.match(r'(?i)((?:dark\s+|bright\s+)?(?:%s))\s+([^:]*\w[^:]*):\s*(.*)$' % '|'.join(playercolour.INKS), v)
        c = m and playercolour.read_colour(m.group(1))
        why = ('names no colour and figure (`<colour> <what it is>: <evidence>`)' if not c else
               'gives no evidence (3 words or more)' if len(m.group(3).split()) < 3 else
               'black: a black figure is never declared, its outline must show it' if not c[0] else
               'the player\'s colour, never declared' if must and tuple(must) == c or own == 'by level' else '')
        if why:
            bad.append('`- %s: %s`: %s' % (NO_OUTLINE, v, why))
        else:
            ok.append([*c, m.group(2).strip()])
    return ok, bad


def _body_colour(part):
    """The (ink, bright) of a bare figure (_bare()): the colour of its edge; None: no Spectrum colour"""
    from nexclash import figsplit, looksbs
    d = figsplit.depth(part)
    edge = _tally({p: part[p] for p in part if d[p] == 1})
    c = colour_class(tuple(max(edge, key=edge.get)))
    k = next((k for k, v in enumerate(looksbs.STD) if tuple(v) == c), None) if c else None
    return None if k is None else (k & 7, k >> 3 if k & 7 else 0)


def says_no_outline(notes):
    """The notes say, with evidence, that the build draws no outline of its own (`- Figure outline: none: <evidence>`)."""
    from nexclash import figoutline
    kind, why = figoutline.setting(notes or '')
    return kind == 'none' and len(why.split()) >= 3


def presence_faults(shots, rims, notes):
    """The two defaults a new build must show (owner, 2026-12-22): an outline when the sprites are single colour, and the main player
    in the colour chosen for this game (playercolour.wanted(): the original's own, dark white where the notes give none). rims: how each figure's outline
    read (figsplit.Split.kind). -> ([item c faults], {item: what could not be judged}, what is open about
    the player's colour, '' with no player figure). The game's notes can settle both:
    `- Figure outline: none: <evidence>`; `- Player colour: game ink N, bright B: <evidence>` or `none: <why>`. A line that cannot be
    read is A1's and B2's to refuse (tools/trialchecks.py figure_lines_problem()), here it only leaves the item not judged. Which
    figure is the player is not known, so its colour is no part of item f, never a fault, and never confirmed here: only a look at
    the pictures does that."""
    from nexclash import figoutline, looksbs, playercolour
    notes = notes or ''
    c, unsure, player = [], {}, ''
    figs = [p for s in shots for p in _front_parts(s.get('layer') or {}) if len(p) >= FIG_MIN]
    if not figs:
        return c, unsure, 'no figure shown to look at'
    many = _mains
    kind, why = figoutline.setting(notes)
    single = all(len(many(p)) <= 2 for p in figs)                   # one colour and the graphic's own lines
    fine, said = no_outline_setting(notes)
    fine = {(i, b): what for i, b, what in fine}                    # single-colour figures the notes say need no outline
    called = lambda k: playercolour.name(k) if k else 'no Spectrum colour'      # noqa: E731
    bare = [b for b in rims.bare if b[1] not in fine]
    drawn = [_body_colour(p) for s in shots if fine for p in _front_parts(s.get('layer') or {}) if len(p) >= FIG_MIN and _bare(p, s['layer'])]
    none = rims['none'] - sum(k in fine for k in drawn)
    said += ['`- %s: %s %s`: no single-colour figure without an outline has that colour at any moment' % (NO_OUTLINE, called(k), what)
             for k, what in fine.items() if k not in drawn]
    if kind == 'none' and len(why.split()) < 3 or kind is None and why:
        unsure['c'] = why if kind is None else '`- Figure outline: none` gives no evidence'
    elif kind != 'none' and bare and (rims['outline'] or rims['own'] or not single):      # (all of them bare: below)
        c.append('%d figure(s) in a single colour show no outline at any moment, others have one (first %s): an outline is on by default '
                 '(owner, 2026-12-22), or say `- Figure outline: none: <evidence>`, or of one figure `- %s: %s <what it is>: <evidence>`'
                 % (len(bare), '%s, %s' % (bare[0][0], called(bare[0][1])), NO_OUTLINE, called(bare[0][1])))
    elif kind in ('shape', 'mask') and not single and none > 0 and not (rims['outline'] or rims['own'] or rims['unsure']):
        c.append('the notes give the figures an outline (`- Figure outline: %s`) and none of %d shows one' % (kind, none))
    elif kind != 'none' and single and not rims['outline'] and not rims['own']:       # own: the game draws a line round it
        if none > 0 and not rims['unsure']:
            c.append('single-colour sprites and no outline on any of %d figure(s): an outline is on by default (owner, 2026-12-22), or '
                     'say `- Figure outline: none: <evidence>`' % none)
        elif not rims['none'] or none > 0 or rims['unsure']:
            unsure['c'] = 'whether the single-colour sprites have their outline (no figure shows it clearly)'
    if said:
        unsure['c'] = '; '.join([t for t in (unsure.get('c'),) if t] + said)
    own, why = playercolour.setting(notes)
    must = playercolour.wanted(own)
    if why and own is None:
        player = why
    elif own == 'by level':
        player = 'the game sets the player\'s colour by level: look that each level has its own'
    elif must:
        rgb = looksbs.STD[must[0] + 8 * must[1]]
        name = 'dark white' if must == (playercolour.DARK_WHITE, 0) else 'ink %d, bright %d' % must
        n = sum(any(colour_class(tuple(k)) == rgb for k in many(p)) for p in figs)
        name += ', chosen for this game' if own and own[0] == 'chosen' else ', judged for this game' if isinstance(own, playercolour.Judged) else ', the game\'s own' if isinstance(own, tuple) else ', the default'
        player = ('%d of %d figures shown have it (%s), not confirmed as the player: look' % (n, len(figs), name) if n else
                  'no figure shown has it (%s), and which one is the player is not known: look' % name)
    return c, unsure, player


MAIN_SHARE = 0.1             # share of a figure's pixels a colour needs to be one of its main colours


def _mains(part):
    return {k for k, n in _tally(part).items() if n >= MAIN_SHARE * len(part)}


def _bare(part, layer):
    """A figure in one colour (and the graphic's own lines) whose edge is in that colour: no outline. Not a box in the outline's
    colour round it, a line of the graphic one pixel in, or lines that reach the edge: those are not told from here,
    nor is a black figure: a black outline looks the same;
    nor one with other sprites round most of its edge (its line may be a sprite of its own)."""
    from nexclash import figsplit
    d = figsplit.depth(part)
    edge, second = (_tally({p: part[p] for p in part if d[p] == k}) for k in (1, 2))
    top, rim = max(edge, key=edge.get), figsplit._near(part, figsplit.N4) - set(part)
    return 2 * sum(q in layer for q in rim) < len(rim) and len(_mains(part)) <= 2 and edge[top] >= 0.8 * sum(edge.values()) and any(top) and 2 * second.get(top, 0) >= sum(second.values())


def _tally(part):
    n = {}
    for k in part.values():
        n[k] = n.get(k, 0) + 1
    return n


class _Rims(dict):
    """How many figures' outlines read each figsplit.Split.kind; .why: the first unsure one; .bare: where a figure in one colour, no
    outline at any moment, is first seen, and its (ink, bright)."""
    why, bare = '', ()

    def __missing__(self, k):
        return 0


def judge_items(shots, pace, answers, pace_why=None, see_through=False, no_sprites=False, game_colours=False, squares_kept=False, notes_text=None):
    """shots: [{frame, before_scr, before_pic, after_scr, after_pic, layer}]; pace: the worst pace ratio (the simulator's, else
    the emulator meter's) or None; pace_why: why the emulator gave none. -> ({item letter: [faults]}, report lines). The items
    are LOOK_ITEMS. A pace below the minimum is no fault here: the B2 pace fix step made the hooks faster first and wrote the
    speed revisit (owner, 2026-12-21); faster than the original (above PACE_FAST) is flagged (runs_fast; owner, 2026-12-20).
    An unmeasured pace is a fault of item a (nothing to hold the build to). no_sprites (no_sprite_route(): the notes declare a
    route that converts no figure): items c-e are not applicable, and a sprite shown at any moment fails c (a Layer 2 line
    overlay is none). Item f takes the
    colours the original showed over the whole run (shots' 'run_colours'), not one moment's, at the pixels compared_pixels()
    keeps (the sprites, and the aligned scenery less the original's blinking cells). A moment that is not comparable() (the
    flow drifted to another screen) is judged on the build's own checks only (c outlines, f figures in the background's
    colour and colours the original never shows over the run); with no comparable moment the first line says NOT COMPARABLE (not_comparable(): not a pass, not a fault). Item d
    votes only where both pictures show figures (depth_votes() with the build's screen). The owner's rules of 2026-12-22:
    item c fails an outline that is not 1 pixel, 4-neighbour, one colour (outline_problems); item f a figure shown in two colours
    over the run (figure_colour_faults; game_colours: figure_colours_kind() of the notes); item g an item coloured by attribute squares
    (attribute_squares; squares_kept: `- Attribute squares: kept`). notes_text: the game's notes; with them item c also holds
    the build to the outline default, and Items.player says what is open about the player's colour (presence_faults()); their `- Figure mask:` lines settle gaps for items c
    and h (figure_mask_setting()), their `- Colours kept:` line item f (colours_kept_setting())."""
    items, lines, notes = Items((k, []) for k, _ in LOOK_ITEMS), [], []
    if not shots:
        items['a'].append('no moment was captured')
        return items, ['BULK LOOK: no moment was captured']
    from nexclash import pacerun
    rom = pacerun.rom_writes_text(next((s['rom_writes'] for s in shots if s.get('rom_writes')), None))
    if rom:                                                    # not a thing to look at: the build's model of the machine saw it on this run
        items['a'].append(rom)
    lost = [s for s in shots if s.get('after_scr') is None and 'after_frame' in s]
    for s in lost:
        items['a'].append('frame %d: the sprite build never reached the original\'s game progress there (%s passes of the `Pace pass`) '
                          'within %.0f times the frames: it stalls or runs far slower' % (s['frame'], s.get('passes'), SLACK))
    shots = [s for s in shots if not any(s is x for x in lost)]
    still = still_screen(shots)                  # menu or title at every moment, both sides: not a sprite or room fault
    if shots and all(s.get('passes') == 0 for s in shots):      # a pass address given, never run: the game never left the title
        items['a'].append('the before side never ran the `Pace pass` at any moment (0 passes at frames %s): the start keys do not reach '
                          'play (the pictures show the title or a prompt); fix `- Pace start:` (a notes fix, not the build)'
                          % ', '.join(str(s['frame']) for s in shots))
        shots = [] if still else shots
    elif still:
        items['a'].append(NO_PLAY + ' (the same still screen before and after at frames %s)' % ', '.join(str(s['frame']) for s in shots))
        shots = []
    elif no_sprites and any(_figure_pixels(s['layer']) for s in shots):
        k = next(s for s in shots if _figure_pixels(s['layer']))
        items['c'].append('frame %d%s: the notes declare a route with no sprites (Defaults %s not covered), but the build shows %d '
                          'sprite pixels' % (k['frame'], _at(k), ', '.join(map(str, NO_SPRITE_DEFAULTS)), len(k['layer'])))
    elif shots and not no_sprites and not any(s['layer'] for s in shots):
        items['c'].append('the sprite build showed no sprite at any moment')
    never, open_ = unsent_patterns(shots)
    items['c'] += never
    if never or open_:
        items.unsure['e'] = open_ or 'figures whose patterns never came are not in the pictures (item c)'
    if open_:
        items.unsure['c'] = open_
    rims, gaps_judged, gaps_left, holes_seen, holes_left, doubts = _Rims(), 0, 0, set(), {}, {}
    own = own_lines(shots, says_no_outline(notes_text))
    log = next((s['figures'] for s in shots if s.get('figures') is not None), None)
    stood = {}                  # item e: the sprites standing where the original shows none -> at how many moments
    for s in shots:
        for p_ in left_behind(s['before_scr'], s['layer'], s.get('after_scr'), see_through, s.get('around')):
            stood[p_] = stood.get(p_, 0) + 1
    moved_on = []               # ... moments not judged for item e: another state of a timing-random game
    kin = log.kin() if log else {}
    one = lambda lay, pts: (lambda a: kin.get(a, a))(figlog.art({p: lay[p] for p in pts}))      # noqa: E731    a figure, in any pose
    edges, gaps_of, votes = {}, {}, 0          # {figure: [kinds its outline read, the first moment, bare?]}; {figure: [gaps judged?, first]}
    mask_lines, unread = figure_mask_setting(notes_text)
    items['h'] += unread
    from nexclash import figmask
    game_lines, unread = figmask.game_mask_lines(notes_text)               # (also for item c: _game_ink())
    items['h'] += unread + next((s['game_masks']['bad'] for s in shots if s.get('game_masks')), [])
    if game_lines and not see_through and not any(s.get('game_masks') for s in shots):
        items.add('h', 'the notes\' `%s` line(s): this look did not read the game\'s memory for them' % figmask.GAME_KEY)
    masked, belied, inked = set(), {}, {}
    settled, bare, used = {}, [], set()
    kept, words, kwhy = colours_kept_setting(notes_text)
    calm, calm_why, calm_used = None, '', set()
    from nexclash import figlog, figoutline, looksbs, playercolour
    pick = playercolour.wanted(playercolour.setting(notes_text)[0])
    chosen = looksbs.STD[pick[0] + 8 * pick[1]] if pick else None
    if kwhy:
        items['f'].append(kwhy)
    for s in shots:
        at = _at(s)
        same = comparable(s)
        if not same:
            notes.append('frame %d%s: not comparable, the build shows another screen (game flow drifted): only the build\'s own '
                         'checks there' % (s['frame'], at))
        p = palette_problem(s['before_pic'], judged_pic(s), run=s.get('run_colours'), only=compared_pixels(s) if same else None, kept=kept, used=used,
                            chosen=chosen) if same or s.get('run_colours') else None
        if p:                                                  # one muted colour a kind in a low-colour game needs no word of the owner
            calm, calm_why = muted_kinds(shots) if calm is None else (calm, calm_why)
            p = palette_problem(s['before_pic'], judged_pic(s), run=s.get('run_colours'), only=compared_pixels(s) if same else None, kept=[*kept, *calm],
                                used=calm_used, chosen=chosen) if calm else p
        if p:
            items['f'].append('frame %d%s: %s' % (s['frame'], at, p))
        o = outline_pixels(s['layer'], (lambda p, scr=s['after_scr']: _paper(scr, p[0], p[1])) if s.get('after_scr') else None)
        if o and not outlines_wanted(answers):
            items['c'].append('frame %d%s: %d outline pixels and the standing answers ask for none' % (s['frame'], at, o))
        for e, what, attrs in s.get('palette_gaps') or ():
            items['g'].append('frame %d%s: screen palette entry %d was never written, and cells of attribute %s show %s there: write all 32 entries at '
                              'the start (nexclash/setupcheck.py)' % (s['frame'], at, e, attrs[0], what))
        if not s['layer']:
            if same and s.get('after_scr') is not None:
                bare.append((scenery_share(s['before_scr'], s['after_scr'], s['layer']), '%d%s' % (s['frame'], at), s))
            continue
        found = outline_problems(s['layer'], s, own)
        for name, n in found.game.items():
            inked[name] = max(inked.get(name, 0), n)
        for kind, first, n in found:
            items['c'].append('frame %d%s: %d %s (first at %s; owner, 2026-12-22)' % (s['frame'], at, n, OUTLINE_WHY[kind], first))
        for _, sp, part in found.splits:
            rims[sp.kind if len(part) >= FIG_MIN else 'small'] += 1
            if len(part) >= FIG_MIN:
                e = edges.setdefault(one(s['layer'], part) if all(s['layer'].get(p) == part[p] for p in part) else figlog.art(part),
                                     [set(), 'frame %d%s at %s' % (s['frame'], at, min(part)), {}, False])
                e[0].add(sp.kind)
                if sp.kind == 'none' and _bare(part, s['layer']):         # one drawing can come in several colours
                    e[2].setdefault(_body_colour(part), 'frame %d%s at %s' % (s['frame'], at, min(part)))
                e[3] |= sp.kind == 'none' and not any(any(c) for c in _mains(part))
            if sp.kind == 'unsure':
                rims.why = rims.why or 'frame %d%s: %s' % (s['frame'], at, sp.why)
        if not same:
            f = hidden_figures(s['after_scr'], s['layer'])
            if f:
                items['f'].append('frame %d%s: %d figure(s) in the background\'s own colour (first at %s)' % (s['frame'], at, len(f), f[0]))
            continue
        h = mask_holes(s['layer'])
        fh = filled_holes(s, shots, mask_lines) if not see_through else Gaps()
        settled.update(fh.notes)
        masked |= fh.masked
        for name, p in fh.belied:
            belied.setdefault(name, 'frame %d%s at %s' % (s['frame'], at, p))
        if fh.open:                 # not a fault: a picture matches a line by size and place only
            items.unsure['c'] = ('frame %d%s: the notes call a gap of %s body, the build leaves one of that size and place open (at %s)'
                                 % ((s['frame'], at) + fh.open[0]))
        gaps_judged, gaps_left = gaps_judged + fh.judged, gaps_left + fh.left
        hc = original_figure_holes(s, h) - fh.see if not see_through else ()     # a gap the original's mask blanks may stay open
        inside = lambda on, p: min(q[0] for q in on) <= p[0] <= max(q[0] for q in on) and min(q[1] for q in on) <= p[1] <= max(q[1] for q in on)     # noqa: E731
        for on, k in [(x, True) for x in fh.same] + [(x, False) for x in fh.away]:
            e = gaps_of.setdefault(one(s['layer'], on), [False, 'frame %d%s at %s' % (s['frame'], at, min(on))])
            e[0] |= k
        holes_seen |= {one(s['layer'], on) for on in fh.same}
        for on in fh.away:                       # the original's figure is not known to stand there: its place or pose may differ
            out_ = {p for p in hc if inside(on, p) and not any(inside(t, p) for t in fh.same)}
            if out_:
                holes_left.setdefault(one(s['layer'], on), 'frame %d%s: %d open pixel(s) at %s' % (s['frame'], at, len(out_), min(out_)))
                hc = hc - out_
        for on, where in fh.doubt:
            doubts.setdefault(one(s['layer'], on), 'frame %d%s: the figure at %s, %d,%d-%d,%d in it: '
                              '`- Figure mask: NAME frame all %d,%d-%d,%d hole|body: <evidence>` settles it' % ((s['frame'], at, min(on)) + where * 2))
        if hc:
            items['c'].append('frame %d%s: %d see-through pixels inside a figure\'s mask where the original draws its figure (first '
                              'at %s): sprites are solid inside the mask unless the game is set see-through from the original\'s '
                              'evidence' % (s['frame'], at, len(hc), min(hc)))
        m = missing_surround(s['after_scr'], s['layer'], before_scr=s.get('before_scr'), pictures=s.get('pictures') or ()) if not see_through else ()
        if getattr(m, 'apart', None):
            notes.append('frame %d%s: %d figure(s) stand elsewhere in the original (first at %s): whether a surround was lost there is not judged at this moment'
                         % (s['frame'], at, len(m.apart), m.apart[0]))
        if getattr(m, 'strips', None):
            notes.append('frame %d%s: %d dark strip(s) or shadow(s) of a picture in the colour of the paper, as in the original (first at %s)'
                         % (s['frame'], at, len(m.strips), m.strips[0]))
        if m:
            items['c'].append('frame %d%s: %d figure(s) that do not stand out with no surround (first at %s: %s): an outline or the '
                              'mask surround is needed where the figure merges into its paper, objects or other sprites (owner, 2026-12-22)'
                              % (s['frame'], at, len(m), m[0], SURROUND_WHY[m.why.get(m[0], 'blend')]))
        if h and see_through and see_through_match(s, h) < SEE_MATCH:
            items['c'].append('frame %d%s: see-through, but only %.0f %% of the %d pixels through the figures show what the original '
                              'shows there' % (s['frame'], at, see_through_match(s, h) * 100, len(h)))
        if fh.sampled:
            items['h'].append('frame %d%s: %d figure(s) with a gap filled in the colour of the cells behind (first at %s): the original\'s '
                              'mask blanks that gap, so leave it open or fill it in one fixed colour, never the cell\'s'
                              % (s['frame'], at, len(fh.sampled), fh.sampled[0][0]))
        if fh.paper:
            notes.append('frame %d%s: a gap the original\'s mask blanks is filled in the paper\'s own colour (figure at %s): right for a '
                         'fixed colour, wrong if it is read from the cell (one moment cannot tell; item f follows it over the run)'
                         % (s['frame'], at, fh.paper[0][0]))
        if fh:
            items['h'].append('frame %d%s: %d figure(s) with a gap filled in (first at %s: %d sprite pixels over background the '
                              'original shows inside the figure\'s outline, from %s; every gap: %s): solid is the figure\'s body, the gaps between '
                              'legs, under arms and inside rings show the scenery (nexclash/figmask.py; part of the body after all: '
                              '`- Figure mask: NAME frame all %d,%d-%d,%d body: <evidence>` for the first, one such line a gap, or the game\'s own mask, `- Game mask:`, docs/LOOK.md)'
                              % (s['frame'], at, len(fh), fh[0], fh.why[fh[0]], fh.first[fh[0]], every_gap(fh), *fh.write[fh[0]][0][1]))
        votes += sum(depth_votes(s['before_scr'], s['layer'], after_scr=s.get('after_scr')))
        d = depth_problem(s['before_scr'], s['layer'], after_scr=s.get('after_scr'), next_scrs=s.get('before_next') or ())
        if d:
            items['d'].append('frame %d%s: %s' % (s['frame'], at, d))
        e = left_behind(s['before_scr'], s['layer'], s.get('after_scr'), see_through, s.get('around'))
        if e and s.get('random') and s.get('after_scr') is not None and all(stood[p_] < 2 for p_ in e) \
                and unmatched_figures(s['before_scr'], s['after_scr'], s['layer']):
            moved_on.append('%d%s' % (s['frame'], at))
        elif e:
            items['e'].append('frame %d%s: %d sprite figure(s) where the original shows no figure and the build\'s own screen none '
                              'under it (first at %s)' % (s['frame'], at, len(e), e[0]))
        if e.unseen:
            notes.append('frame %d%s: %d sprite pixel group(s) in the very colour of what is under them, so nothing shows: no figure '
                         'left behind (first at %s)' % (s['frame'], at, len(e.unseen), e.unseen[0]))
        if e.flicker:
            notes.append('frame %d%s: %d figure(s) the original flickers: not on its screen at this frame, on it within %d frames before '
                         'and again after (first at %s)' % (s['frame'], at, len(e.flicker), FLICKER, e.flicker[0]))
        if e.resynced:
            notes.append('frame %d%s: %d figure(s) where the original shows none stand over the build\'s own figure ink: the moments '
                         'are out of step (game flow), judged against the build\'s own screen (first at %s)'
                         % (s['frame'], at, len(e.resynced), e.resynced[0]))
        f = hidden_figures(s['after_scr'], s['layer'], before_scr=s.get('before_scr'))
        if f:
            items['f'].append('frame %d%s: %d figure(s) in the background\'s own colour (first at %s)' % (s['frame'], at, len(f), f[0]))
        g = scenery_share(s['before_scr'], s['after_scr'], s['layer'])
        if g < SCENERY_MATCH:
            items['g'].append('frame %d%s: %.0f %% of the cells away from the figures agree%s' % (s['frame'], at, g * 100, _elsewhere(s)))
    if moved_on and not items['e']:
        items.unsure.setdefault('e', 'not comparable at frame %s: the game takes its figures\' places from its timing and the '
                                     'two pictures are in different states (the original shows figures the build has no sprite on, '
                                     'and the other way round): a sprite left behind cannot be told there; compare the pictures'
                                     % ', '.join(moved_on))
    if used:
        items.kept = '%s kept by the owner, %s' % (', '.join(sorted(used)), words)
    if calm_used - used:
        items.kept += '%s%s: one muted colour a kind, %s' % ('; ' if items.kept else '', ', '.join(sorted(calm_used - used)), calm_why)
    off = [b for b in bare if b[0] < SCENERY_MATCH]        # no sprite there: a build out of step shows a picture of the original's own run
    step = [b for b in off if (b[2].get('elsewhere') or (0, 0))[0] >= SCENERY_MATCH]
    if step:
        notes.append('scenery out of step, not changed: the original shows the build\'s picture at another frame (%s)' % ', '.join(
            'moment %s: frame %d' % (b[1], b[2]['elsewhere'][1]) for b in step))
    if len(off) > len(step):
        items.unsure['g'] = ('at moments with no sprite the build shows scenery the original shows at no frame of its run (cells that agree: %s): '
                             'the build changed it, or its game went another way: compare the pictures' % ', '.join(
                                 'frame %s %.0f %%%s' % (b[1], b[0] * 100, _elsewhere(b[2])) for b in off if b not in step))
    ends = [s['play_end'] for s in shots if 'play_end' in s][:1]
    if ends and not no_sprites:
        stray, why = left_on_menu(ends[0], see_through)
        if stray:
            items['e'].append('after play ended (frame %d, build frame %d): %d sprite figure(s) still shown where the original\'s screen has '
                              'none (first at %s): take the sprites off at every way out of play' % (
                                  ends[0]['before'][0], ends[0]['after'][0], len(stray), stray[0]))
        elif why:
            notes.append('sprites left on the screen after play: not judged, %s' % why)
    cmp_ = [s for s in shots if comparable(s)]
    if not no_sprites and shots:
        items['c'] += ['%s (an outline stays one fixed colour; owner, 2026-12-22)' % t for t in (log.outlines() if log else ())]
        told, untold = rims['outline'] + rims['none'] + rims['own'], rims['unsure']
        if not told and (untold or rims['small']):
            items.add('c', 'the outline\'s shape: no figure shows it clearly (%s)' % (rims.why or 'every figure is too thin'))
        else:
            lost = [e for e in edges.values() if not e[0] & {'outline', 'none', 'own'}]
            if lost:
                items.add('c', 'the outline of %d of %d figure(s), never read at any moment (first %s%s)'
                          % (len(lost), len(edges), lost[0][1], ': ' + rims.why.split(': ', 1)[-1] if 'unsure' in lost[0][0] and rims.why else ''))
        black = [e[1] for e in edges.values() if e[3] and not e[0] & {'outline', 'own', 'unsure'}]
        if black and (rims['outline'] or rims['own']) and figoutline.setting(notes_text or '')[0] != 'none':
            items.add('c', 'the outline of %d black figure(s) beside outlined ones (first %s): a black outline would look the same: look'
                      % (len(black), black[0]))
        rims.bare = [(where, c) for e in edges.values() for c, where in e[2].items() if not e[0] & {'outline', 'own', 'unsure'}]
        if not votes:
            items.add('d', 'which figure is in front: no overlap at any moment tells it%s' % (
                ' (two first meet at frame %d of the build, %s: look there)' % log.met if log and log.met else ''))
            items.none.add('d')
        holes_left = [t for k, t in holes_left.items() if k not in holes_seen]
        if holes_left:
            items.add('c', 'holes in %d figure(s) the original never shows in the same place and pose (%s)'
                           % (len(holes_left), holes_left[0]))
        if masked:
            unmet = next((s['game_masks']['unmet'] for s in shots if s.get('game_masks')), [])
            notes.append('the body of %s is the game\'s own mask, read from its memory at the notes\' `%s` line%s' % (
                ', '.join(sorted(masked)), figmask.GAME_KEY, '; not met in this run, so not used: %s' % ', '.join(unmet) if unmet else ''))
        for name, where in sorted(belied.items()):
            items['h'].append('%s: the original shows scenery inside the mask the notes\' `%s %s` line names: not its mask, or not used so' % (where, figmask.GAME_KEY, name))
        if settled:
            notes.append('gaps settled by the notes\' `- Figure mask:` lines (matched by size and place: check the pictures): %s'
                         % ', '.join('%s %s' % kv for kv in sorted(settled.items())))
        if not gaps_judged and not see_through:
            items.unsure['h'] = ('no figure of the original could be told from its scenery at any moment (%s): look for filled gaps in the '
                                 'pictures' % ('%d figure(s), the build keeps them on its own screen too, or the moments are out of step'
                                               % gaps_left if gaps_left else 'no comparable moment with a sprite'))
        elif gaps_left:
            lost = [e[1] for e in gaps_of.values() if not e[0]]
            if lost and not see_through:
                items.add('h', 'the gaps of %d of %d figure(s), never told from the scenery in the sprite\'s place and pose (first %s)'
                          % (len(lost), len(gaps_of), lost[0]))
        if doubts:
            items.add('h', '%d figure(s) with a closed plain region, body or hole? Look (%s)'
                      % (len(doubts), next(iter(doubts.values()))))
        faults, said, not_judged = figure_colour_faults(shots, game_colours, figure_colours_names(notes_text))
        items['f'] += faults
        notes += ['figure colours: ' + t for t in said]
        if not_judged:
            items.unsure['f'] = not_judged
        if notes_text is not None and outlines_wanted(answers):
            more, open_, items.player = presence_faults(shots, rims, notes_text)
            if not see_through:                                    # the outline is no part of a see-through figure
                items['c'] += more
                for k, t in open_.items():
                    items.add(k, t)
        items.na = ('h',) if see_through else ()
    if any(inked.values()):
        notes.append('outline pixels that are the game\'s own ink, read from its memory at the notes\' `%s` line: %s' % (
            figmask.GAME_KEY, ', '.join('%s %d' % kv for kv in sorted(inked.items()) if kv[1])))
    if not squares_kept and not no_sprites:
        squares = attribute_squares(cmp_)
        items['g'] += squares[:3]
        if squares.open:
            items.add('g', 'whether the build or the original changed the colour of cells a figure has left: %s' % '; '.join(squares.open[:2]))
        ula = items_on_ula(notes_text)
        if ula:
            items.add('g', 'items the notes keep on the ULA ("%s"), where they have the game\'s attribute squares: convert them, or '
                           '`- %s: kept: <reason and evidence>`' % (ula[:120], ATTR_SQUARES))
        sq = squares_open(cmp_, one)
        if sq:
            items.add('g', '%d figure(s) on attribute cells unlike those round them, as the original has them, at every moment (first %s): '
                           'the figure\'s own square, or scenery? Look' % (len(sq), sq[0]))
    r = room_problem([(s['frame'], s['before_scr'], s['after_scr'], figure_cells(s['layer'])) for s in cmp_]) if cmp_ else None
    if r:
        items['b'].append(r)
    shown_checks(shots, notes_text, items, notes)
    said, undrawn = tile_notes(shots)
    notes += said
    if undrawn:
        items.add('g', undrawn)
    want = max((answers or {}).get('pace', PACE_DEFAULT), PACE_MIN)     # an older recorded answer below the minimum
    if pace is None and (pace_why or '').startswith(DRIFTED):         # a maintainer has decided it before the look (drift_open)
        lines.append('LOOK NOTE: pace %s' % pace_why)
    elif pace is None:
        items['a'].append('pace not measured: neither the simulator (48K, DMA only as nexclash/dma.py runs it) nor the emulator meter gave a ratio (%s), so it '
                          'cannot be held to %.2f' % (pace_why or 'FOLDER/pace', want))
    bad = [t for k, _ in LOOK_ITEMS for t in items[k]]
    nc = not_comparable(shots)
    lines.append('BULK LOOK: %d moments (frames %s), pace %s (threshold %.2f): %s' % (
        len(shots), ', '.join(str(s['frame']) + _at(s) for s in shots), 'not measured' if pace is None else '%.2f' % pace, want,
        ('PASS' + ('; speed revisit (below %.2f%s)' % (SPEED_FULL, ', under the minimum after the pace fix' if pace < want else '')
                   if speed_revisit(pace) else '')
         + ('; runs fast (above %.2f)' % PACE_FAST if runs_fast(pace) else '')) if not bad and not nc else
        'NOT COMPARABLE: ' + nc if not bad else 'fault: ' + bad[0]))
    lines.append(checklist_text(items, see_through, NO_SPRITE_NA if no_sprites else ()))
    lines += ['LOOK ALIGN: ' + align_text(k + 1, s) for k, s in enumerate(shots)]
    lines += ['LOOK NOTE: ' + t for t in notes]
    return items, lines


NOT_REACHED = ('the before side never ran the `Pace pass`', NO_PLAY, 'the sprite build showed no sprite at any moment')


def not_reached(items):
    """A230: the look's moments reached no figures (start keys that never leave the title or never bring a figure on screen):
    every fault is one of NOT_REACHED, or the unmeasured pace beside one. -> the first such fault, else None. `check` counts
    no attempt on it and asks for start keys (tools/runner.py)."""
    faults = [t for k, _ in LOOK_ITEMS for t in items.get(k, ())]
    hit = [t for t in faults if t.startswith(NOT_REACHED)]
    return hit[0] if hit and all(t in hit or t.startswith('pace not measured') for t in faults) else None


def passed_words(items, na=()):
    """'checklist a-h passed (a, b, ..)' when every item was judged; else which passed, which in part, which were not judged at all"""
    unsure, more = (items.not_judged(na), tuple(items.na)) if isinstance(items, Items) else ({}, ())
    none = [k for k in unsure if k in items.none]
    good = [k for k, _ in LOOK_ITEMS if not items.get(k) and k not in na and k not in more and k not in none]
    if not unsure:
        return 'checklist a-%s passed (%s)' % (LOOK_ITEMS[-1][0], ', '.join(good))
    part = [k for k in good if k in unsure]
    return 'checklist passed: %s%s%s' % (', '.join(k for k in good if k not in unsure) or 'nothing whole', '; in part: %s' % ', '.join(part) if part else '',
                                         '; NOT JUDGED: %s' % ', '.join(none) if none else '')


def checklist_text(items, see_through=False, na=()):
    """na: items not applicable (NO_SPRITE_NA for a no-sprite route); one that holds a fault still shows FAIL."""
    unsure, off = (items.not_judged(na), tuple(na) + tuple(items.na)) if isinstance(items, Items) else ({}, na)
    return 'LOOK CHECKLIST: ' + '; '.join('%s %s' % (k, 'FAIL' if items.get(k) else 'n/a' if k in off else
                                                     'NOT JUDGED: ' + unsure[k] if k in unsure and k in items.none else
                                                     'pass in part, not judged: ' + unsure[k] if k in unsure else 'pass')
                                          for k, _ in LOOK_ITEMS) + (
        ' (the game is set see-through: c checks the holes show what the original shows, h does not apply)' if see_through else '') + (
        ' (a route with no sprites: %s not applicable)' % '-'.join((na[0], na[-1])) if na else '') + (
        ' (f: %s)' % items.kept if getattr(items, 'kept', '') else '') + (
        '; player\'s colour not confirmed: %s' % items.player if getattr(items, 'player', '') else '')


def judge(shots, pace, answers, pace_why=None, see_through=False, no_sprites=False, game_colours=False, squares_kept=False):
    """judge_items as (faults in item order, report lines)."""
    items, lines = judge_items(shots, pace, answers, pace_why, see_through, no_sprites, game_colours, squares_kept)
    return [t for k, _ in LOOK_ITEMS for t in items[k]], lines


# --- the agent-judged look line (bulk; single mode keeps the owner's look) ----------------------------------------------
AGENT = 'agent-judged'
DEFER = 'defer-to-owner'
MOMENT = 'Look moment'


def agent_look_line(date, items, moments, pace_text, na=()):
    """`- Look: agent-judged DATE, ...; defer-to-owner`: below an owner look (as a machine recording is below a human one); the
    owner's own `- Look: YYYY-MM-DD, pass|fail: <words>` line later overturns or confirms it. na: items not applicable (no-sprite route)."""
    unsure, more = (items.not_judged(na), tuple(items.na)) if isinstance(items, Items) else ({}, ())
    return '- Look: %s %s, %s%s%s; %d moments, %s; %s (the owner may overturn it)' % (
        AGENT, date, passed_words(items, na),
        ('; %s not applicable (a route with no sprites)' % ', '.join(na) if na else '') + (
            '; %s not applicable (the game is set see-through)' % ', '.join(more) if more else ''),
        ''.join('; %s not judged: %s' % (k, t) for k, t in unsure.items()), moments, pace_text, DEFER)


def agent_judged(look):
    return (look or '').strip().lower().startswith(AGENT)


def moment_lines(notes, n):
    """The agent's own lines from the pictures, `- Look moment K: <words>` for K = 1..n -> ({K: text}, [missing K])."""
    got = {}
    for k in range(1, n + 1):
        t = field(notes, '%s %d' % (MOMENT, k))
        if len(t.split()) >= 3:
            got[k] = t
    return got, [k for k in range(1, n + 1) if k not in got]


def put_look(notes, line):
    """The agent-judged Look line, replacing an earlier agent-judged one (never an owner's)."""
    keep = [l for l in (notes or '').replace('\r\n', '\n').split('\n') if not re.match(r'\s*[-*]\s*Look:\s*%s\b' % AGENT, l, re.I)]
    text = '\n'.join(keep).rstrip('\n') + '\n'
    return _put(text, line, '- Look: ' + AGENT)


# --- the pace fix (bulk B2): below the minimum the run makes the hooks faster itself, never a question -----------------
PACE_FIX_ROUNDS = 2          # builds measured below the minimum that fail the step (not counted); the next parks the game


def pace_fix(state, build_md5, pace, rounds=PACE_FIX_ROUNDS, earlier=0):
    """-> (state, verdict, round). state: {'builds': [md5 of each build measured below the minimum], 'earlier': N}
    (RUN.json `pace_fix`). earlier: speed builds made since the pace question was first raised, before this count began
    (A193: pace parks the run had; they count as rounds). verdict 'ok' (at the minimum or more, or not measured: the look
    says so), 'fix' (make the hooks faster: round of rounds; the same build measured again stays in its round), or 'park'
    (still short after the rounds: the minimum is flat, the game stops there)."""
    state = dict(state or {}, builds=list((state or {}).get('builds', [])))
    state['earlier'] = max(int(state.get('earlier') or 0), int(earlier or 0))
    if pace is None or pace >= PACE_MIN:         # unrounded: 0.9599 is below 0.96 (owner, 2026-12-22)
        return state, 'ok', 0
    if build_md5 not in state['builds']:
        if state['earlier'] + len(state['builds']) >= rounds:
            return state, 'park', rounds
        state['builds'].append(build_md5)
    return state, 'fix', state['earlier'] + state['builds'].index(build_md5) + 1


def earlier_speed_builds(journal_lines, stage='B2'):
    """A193: speed builds made after the pace question was first raised at `stage` and before the pace-fix count began: the
    pace parks in the run journal (JSON lines) less the first (that one measured the build before any speed work)."""
    n = 0
    for line in journal_lines:
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if e.get('stage') == stage and e.get('result') == 'PARKED' and re.search(r'pace ratio \d+\.\d+ below', e.get('line') or ''):
            n += 1
    return max(0, n - 1)


# --- capture: the plain and the sprite build, the same keys, the same frames, in the toolkit's simulator ---------------
def _rgb9(v9):
    r, g, b = v9 >> 6, (v9 >> 3) & 7, v9 & 7
    return (r * 255 // 7, g * 255 // 7, b * 255 // 7)


class Layer(dict):
    """{(x, y): rgb} of the front sprite pixel; .under: {(x, y): [rgb of the sprites behind it, back to front]} (depth_votes);
    .who: {(x, y): [sprite numbers there, back to front]}; .box: {sprite number: (x, y, width, height)} (mask_holes);
    .clip: the clip window (x1, y1, x2, y2) the build shows its sprites through, None: not known; .tiles: {(x, y): rgb} of the tilemap's dots,
    scenery for the picture and never a figure; .undrawn: the layers that are on and not in the picture, with the reason (add_tiles())."""
    def __init__(self, *a, **k):
        dict.__init__(self, *a, **k)
        self.under, self.who, self.box, self.clip = {}, {}, {}, None
        self.tiles, self.undrawn = {}, ()


class SpriteTap:
    """The sprite layer a build shows, from its writes: patterns (port 0x5B), attributes (port 0x57 after 0x303B, or NEXTREG
    0x34-0x39 / 0x75-0x79), the first sprite palette (NEXTREG 0x43, 0x40, 0x41, 0x44), the transparent index (0x4B) and the
    clip window (NEXTREG 0x19, its index reset by 0x1C bit 1; hookdiff.clip_box: no pixel outside it is drawn).
    NEXTREG writes come from the Next model's log (st['nrlog']), read in order before each port write and at each moment.
    A Copper list (NEXTREG 0x60-0x63) that is started runs whole at once, its WAITs passed over: a list waits less than a frame, and
    a moment is a frame's picture. One that runs every frame (mode 11) runs again at each moment. NEXTREG 0x7F reads what it wrote.
    Anchor sprites only (no relative sprites), mirrored, rotated and scaled (attribute 4 bits 4-3 and 2-1: x 1, 2, 4 or 8); the ULA is drawn in the standard colours."""

    def __init__(self, inner, st):
        self.inner, self.st, self.seen = inner, st, 0
        self.pat, self.attr = bytearray(16384), [[0] * 5 for _ in range(128)]
        self.ptr = self.idx = self.pos = 0
        self.sel34 = self.pal_i = self.pal_sel = 0
        self.pal9, self.half = [((i << 1) | (1 if i & 3 else 0)) for i in range(256)], None
        self.trans, self.pal_n, self._images = 0xE3, 0, {}      # pal_n: counts the palette's changes (image())
        self.clip, self.clipi = [0, 255, 0, 191], 0
        self.sent, self.dma_writes, self.unsent = set(), 0, []  # pattern halves (128 bytes) written; DMA port writes; shown()
        self.cop, self.cop_at, self.cop_mode = bytearray(2048), 0, 0

    def read_port(self, regs, port):
        if port == 0x253B and any(self.cop):                    # a hook asks what the list wrote (NEXTREG 0x7F)
            self.sync()
        return self.inner.read_port(regs, port) if self.inner is not None else 0xFF

    def _attr_byte(self, n, k, val):
        a = self.attr[n & 0x7F]
        a[k] = val
        if k == 3 and not val & 0x40:
            a[4] = 0

    def sync(self):
        log = (self.st or {}).get('nrlog') or []
        for reg, val in log[self.seen:]:
            if reg == 0x61:
                self.cop_at = self.cop_at & 0x700 | val
            elif reg in (0x60, 0x63):                            # a byte at once, or by pairs: the same list in the end
                self.cop[self.cop_at] = val
                self.cop_at = (self.cop_at + 1) & 0x7FF
            elif reg == 0x62:
                self.cop_at, was, self.cop_mode = self.cop_at & 0xFF | (val & 7) << 8, self.cop_mode, val >> 6
                if self.cop_mode and self.cop_mode != was:
                    self._copper()
            else:
                self._write(reg, val)
        self.seen = len(log)

    def _copper(self):
        """The list from its start to its HALT (a WAIT for a line past the frame's end): the MOVEs, in order."""
        for k in range(0, 2048, 2):
            a, v = self.cop[k], self.cop[k + 1]
            if a & 0x80:
                if ((a & 1) << 8 | v) > 320:                    # not-address: lines
                    return
            elif a:
                self._write(a, v)
                if a == 0x7F:
                    self.st['nr'][0x7F] = v

    def _write(self, reg, val):
        if reg == 0x34:
            self.sel34 = val & 0x7F
        elif 0x35 <= reg <= 0x39:
            self._attr_byte(self.sel34, reg - 0x35, val)
        elif 0x75 <= reg <= 0x79:
            self._attr_byte(self.sel34, reg - 0x75, val)
            self.sel34 = (self.sel34 + 1) & 0x7F
        elif reg == 0x43:
            self.pal_sel, self.half = val, None
        elif reg == 0x40:
            self.pal_i, self.half = val, None
        elif reg == 0x4B:
            self.trans = val
        elif reg == 0x19:
            self.clip[self.clipi] = val
            self.clipi = (self.clipi + 1) & 3
        elif reg == 0x1C and val & 2:
            self.clipi = 0
        elif reg in (0x41, 0x44) and (self.pal_sel >> 4) & 7 == 2:      # the first sprite palette
            was = self.pal9[self.pal_i]
            if reg == 0x41:
                self.pal9[self.pal_i] = (val << 1) | (1 if val & 3 else 0)
            elif self.half is None:
                self.half = val
                return
            else:
                self.pal9[self.pal_i], self.half = (self.half << 1) | (val & 1), None
            self.pal_n += self.pal9[self.pal_i] != was
            if not self.pal_sel & 0x80:
                self.pal_i = (self.pal_i + 1) & 0xFF

    def write_port(self, regs, port, value, *x):
        self.sync()
        if port == 0x303B:
            self.ptr, self.idx, self.pos = (value & 0x3F) * 256 + (128 if value & 0x80 else 0), value & 0x7F, 0
        elif port & 0xFF == 0x57:
            self._attr_byte(self.idx, self.pos, value)
            self.pos += 1
            if self.pos == 4 and not self.attr[self.idx][3] & 0x40:
                self.pos = 5
            if self.pos == 5:
                self.idx, self.pos = (self.idx + 1) & 0x7F, 0
        elif port & 0xFF == 0x5B:
            self.pat[self.ptr & 0x3FFF] = value
            self.sent.add((self.ptr & 0x3FFF) >> 7)
            self.ptr += 1
        elif port & 0xFF in (0x6B, 0x0B):
            self.dma_writes += 1        # the transfer itself runs below, in the Next model, and comes back here as port writes
        if self.inner is not None:
            return self.inner.write_port(regs, port, value, *x)

    @property
    def dma(self):
        """The build used the DMA in a way the simulator does not run (nexclash/dma.py): patterns may come that way."""
        from nexclash import dma
        return dma.not_modelled(self.st, self.dma_writes) is not None

    @staticmethod
    def scale(a):
        """(x, y) scale of an anchor sprite as shifts, 0-3: attribute 4, there only while attribute 3 bit 6 is set."""
        return (a[4] >> 3 & 3, a[4] >> 1 & 3) if a[3] & 0x40 else (0, 0)

    def shown(self):
        """The anchor sprites NR 0x15 and their own visible bit show: [(number, x, y on the paper, image key, image)]; image
        {(x, y): rgb} (0-15 each way, up to 127 for a scaled sprite) of the pixels that are not transparent, one for equal keys. A few frames' work: images are kept.
        self.unsent: those inside the clip window whose pattern no write ever filled: [(number, x, y)]."""
        self.unsent = []
        if self.st is None:
            return []
        self.sync()
        if self.cop_mode == 3:
            self._copper()
        if not self.st['nr'].get(0x15, 0) & 1:
            return []
        out = []
        for n, a in enumerate(self.attr):
            if not a[3] & 0x80 or (a[3] & 0x40 and a[4] & 0xC0 == 0x40):
                continue                                    # hidden, or a relative sprite
            four = bool(a[3] & 0x40 and a[4] & 0x80)
            x, y = a[0] | (a[2] & 1) << 8, a[1] | ((a[4] & 1) << 8 if a[3] & 0x40 else 0)
            pat = ((a[3] & 63) << 8) | (128 if four and a[4] & 0x40 else 0)
            sx, sy = self.scale(a)
            if not {pat >> 7, pat >> 7 if four else (pat >> 7) + 1} <= self.sent and (
                    self.clip[0] - (16 << sx) < x - 32 <= self.clip[1] and self.clip[2] - (16 << sy) < y - 32 <= self.clip[3]):
                self.unsent.append((n, x - 32, y - 32))
            key = (bytes(self.pat[pat:pat + (128 if four else 256)]), a[2] & 0xFE, self.trans, self.pal_n, sx, sy)
            if key not in self._images:
                self._images[key] = self._image(key[0], a[2], four, sx, sy)
            out.append((n, x - 32, y - 32, key, self._images[key]))
        return out

    def _image(self, pat, a2, four, sx=0, sy=0):
        off, got = a2 & 0xF0, {}
        for j in range(16):
            for i in range(16):
                # rotate transposes and inverts the X mirror (the hardware: x mirror xor rotate), so alone it is 90 clockwise
                jj, ii = (15 - j if a2 & 4 else j), (15 - i if bool(a2 & 8) != bool(a2 & 2) else i)
                if a2 & 2:
                    jj, ii = ii, jj
                if four:
                    b = pat[jj * 8 + ii // 2]
                    v = b >> 4 if ii % 2 == 0 else b & 15
                    if v == self.trans & 15:
                        continue
                    v = (off | v) & 0xFF
                else:
                    v = pat[jj * 16 + ii]
                    if v == self.trans:
                        continue
                    v = (v + off) & 0xFF
                c = _rgb9(self.pal9[v])
                for p in ((x, y) for x in range(i << sx, i + 1 << sx) for y in range(j << sy, j + 1 << sy)):
                    got[p] = c
        return got

    def layer(self):
        """{(x, y): rgb} over the 256 x 192 paper, later sprites on top; {} while NR 0x15 hides the sprites."""
        shown = self.shown()
        if self.st is None or not self.st['nr'].get(0x15, 0) & 1:
            return {}
        from nexclash.hookdiff import clip_box
        out = Layer()
        cx1, cy1, cx2, cy2 = out.clip = clip_box(self.clip, self.st['nr'].get(0x15, 0))
        for n, x, y, _, image in shown:
            out.box[n] = (x, y) + tuple(16 << s for s in self.scale(self.attr[n]))
            for (i, j), c in image.items():
                px, py = x + i, y + j
                if cx1 <= px <= cx2 and cy1 <= py <= cy2:
                    if (px, py) in out:
                        out.under.setdefault((px, py), []).append(out[(px, py)])
                    out[(px, py)] = c
                    out.who.setdefault((px, py), []).append(n)
        return out


class Layer2Layer(Layer):
    """A Layer 2 overlay as a layer (Layer2Tap.layer()): {(x, y): rgb} of its shown, non-transparent pixels. .lines: a line /
    wireframe overlay with no figure plotter (mark_overlay: the notes name Default 1 not covered): no figure, so no mask,
    surround or outline is judged on it (figures() and _parts() see none). .entry: {(x, y): palette entry}; .named: .who and .box hold
    the figures' kinds by those entries (name_figures())."""
    def __init__(self, *a, **k):
        Layer.__init__(self, *a, **k)
        self.lines, self.named, self.entry = False, False, {}


class Layer2Tap:
    """The Layer 2 a build shows (A223), from the Next model's state at a moment: port 0x123B bit 1 or NR 0x69 bit 7
    (shown), NR 0x12 (the shown
    16K bank; NR 0x13 is the shadow bank, drawn into, not shown), NR 0x70 bits 5-4 (256 x 192 only; another resolution is not
    read: .why says so), the scroll NR 0x16 / 0x17, the palette offset NR 0x70 bits 3-0, the global transparent colour NR 0x14
    against each pixel's palette colour, the first Layer 2 palette (NR 0x43 bits 6-4 = 1, then 0x40, 0x41, 0x44) and the clip
    window NR 0x18 (its index reset by NR 0x1C bit 0). NEXTREG writes are read from st['nrlog'] in order, the pages from
    st['pages'] (8K pages: bank N is pages 2N to 2N + 5)."""

    def __init__(self, st):
        self.st, self.seen, self.why = st, 0, None
        self.pal_i = self.pal_sel = 0
        self.pal9, self.half = [((i << 1) | (1 if i & 3 else 0)) for i in range(256)], None
        self.clip, self.clipi = [0, 255, 0, 191], 0
        self.first, self.over = set(), {}       # palette entries with the priority bit (NR 0x44, second byte bit 7); layer()'s pixels of them

    def sync(self):
        log = (self.st or {}).get('nrlog') or []
        for reg, val in log[self.seen:]:
            if reg == 0x43:
                self.pal_sel, self.half = val, None
            elif reg == 0x40:
                self.pal_i, self.half = val, None
            elif reg == 0x18:
                self.clip[self.clipi] = val
                self.clipi = (self.clipi + 1) & 3
            elif reg == 0x1C and val & 1:
                self.clipi = 0
            elif reg in (0x41, 0x44) and (self.pal_sel >> 4) & 7 == 1:      # the first Layer 2 palette
                if reg == 0x41:
                    self.pal9[self.pal_i] = (val << 1) | (1 if val & 3 else 0)
                    self.first.discard(self.pal_i)
                elif self.half is None:
                    self.half = val
                    continue
                else:
                    self.pal9[self.pal_i], self.half = (self.half << 1) | (val & 1), None
                    (self.first.add if val & 0x80 else self.first.discard)(self.pal_i)
                if not self.pal_sel & 0x80:
                    self.pal_i = (self.pal_i + 1) & 0xFF
        self.seen = len(log)

    def layer(self):
        """-> Layer2Layer over the 256 x 192 paper; empty while Layer 2 is hidden (neither port 0x123B bit 1 nor NR 0x69 bit 7) or not read."""
        out = Layer2Layer()
        if self.st is None:
            return out
        self.sync()
        nr, pages = self.st['nr'], self.st.get('pages') or {}
        self.over = {}
        if not ((self.st.get('ports') or {}).get(0x123B, 0) & 2 or nr.get(0x69, 0) & 0x80):
            return out
        if nr.get(0x70, 0) & 0x30:
            self.why = 'Layer 2 at another resolution than 256 x 192 (NR 0x70 = 0x%02X) is not read' % nr[0x70]
            return out
        bank, sx, sy, off = nr.get(0x12, 8) & 0x7F, nr.get(0x16, 0), nr.get(0x17, 0) % 192, (nr.get(0x70, 0) & 15) << 4
        trans = nr.get(0x14, 0xE3)
        rgb = [None if self.pal9[(v + off) & 0xFF] >> 1 == trans else _rgb9(self.pal9[(v + off) & 0xFF]) for v in range(256)]
        x1, x2, y1, y2 = self.clip[0], self.clip[1], self.clip[2], min(self.clip[3], 191)
        blank = bytes(256)
        for y in range(y1, y2 + 1):
            my = (y + sy) % 192
            pg = pages.get(2 * bank + (my >> 5))
            row = bytes(pg[(my & 31) * 256:(my & 31) * 256 + 256]) if pg is not None else blank
            if rgb[row[0]] is None and row.count(row[0]) == 256:
                continue
            for x in range(x1, x2 + 1):
                v = row[(x + sx) & 255]
                c = rgb[v]
                if c is not None:
                    out[(x, y)] = c
                    out.entry[(x, y)] = (v + off) & 0xFF
                    if (v + off) & 0xFF in self.first:
                        self.over[(x, y)] = c
        return out


class SpriteLayer(Layer):
    """A moment's sprite pixels (a copy of the tap's Layer, with all it knows: .under, .who, .box, .clip), with the sprites on show whose pattern was never sent (SpriteTap.unsent), and whether the build
    uses the DMA in a way the simulator does not run (it may send them)."""
    unsent, dma = (), False


def unsent_patterns(shots):
    """-> (item c faults, what items c and e cannot judge): a sprite on show with a pattern nothing ever sent is a figure the
    player does not see, and one the other items cannot miss (a picture without it still passes them)."""
    c, unsure = [], ''
    for s in shots:
        lay = s.get('layer')
        got = getattr(lay, 'unsent', ())
        if got:
            what = 'frame %d%s: %d sprite(s) on show whose pattern was never sent (first: sprite %d at (%d, %d))' % (
                (s['frame'], _at(s), len(got)) + got[0])
            if lay.dma:
                unsure = unsure or what + '; the build uses the DMA in a way the simulator does not run'
            else:
                c.append(what)
    return c, unsure


def cover(lay, pixels):
    """Take out of a layer the pixels that something before it hides"""
    for p in [p for p in lay if p in pixels]:
        del lay[p]
        for k in ('under', 'who', 'entry'):
            if isinstance(getattr(lay, k, None), dict):
                getattr(lay, k).pop(p, None)
    return lay


def add_tiles(tap, lay, screen):
    """The tilemap (nexclash/tilelayer.py) beside a moment's layer: .tiles, .undrawn. Tiles that lie before the figures (NR 0x15) hide them, as they
    do the Layer 2 of a build without sprites; they are never dots of the layer itself."""
    from nexclash import tilelayer
    if getattr(tap, 'tiles', None) is None:
        tap.tiles = tilelayer.TileTap(tap.st)
    cop = getattr(tap, 'cop', b'') if getattr(tap, 'cop_mode', 0) else b''
    lay.tiles = tap.tiles.dots(screen, {cop[k] for k in range(0, len(cop), 2) if 0 < cop[k] < 0x80})
    lay.undrawn = ('the tilemap: %s' % tap.tiles.why,) if tap.tiles.why else ()
    order, overlay = tap.st['nr'].get(0x15, 0) >> 2 & 7, isinstance(lay, Layer2Layer)
    if lay.tiles and order in (tilelayer.LAYER2_BACK if overlay else tilelayer.SCREEN_FRONT):
        cover(lay, lay.tiles)
    if lay.tiles and not overlay and tap.l2.layer():
        lay.undrawn += ('Layer 2: it is on together with the tilemap and the sprites',)
    return lay


def after_pictures(screen, lay):
    """-> (the build's picture: screen, tilemap, figures; the same without the tilemap, which the items judge, None where that is the same)"""
    from nexclash import looksbs
    own = looksbs.draw_layer(looksbs.ula_picture(screen), lay)
    tiles = getattr(lay, 'tiles', None)
    return (looksbs.draw_layer(looksbs.draw_layer(looksbs.ula_picture(screen), tiles), lay), own) if tiles else (own, None)


def judged_pic(shot):
    """The picture of the build that the items judge: without the tilemap's dots, scenery in colours of the build's own choice"""
    return shot.get('own_pic') or shot.get('after_pic')


def shown_layer(tap, screen=None):
    """The layer a moment judges: the sprite layer without what Layer 2 priority pixels cover; a build that shows no sprite then, its
    Layer 2 overlay (A223), if shown. screen: the screen on show; with it the tilemap comes along (add_tiles())."""
    got = tap.layer()
    lay = SpriteLayer(got)
    for k in ('under', 'who', 'box', 'clip'):        # a plain copy lost them: depth, holes and the clip window were judged blind
        setattr(lay, k, getattr(got, k, getattr(lay, k)))
    lay.unsent, lay.dma = tuple(getattr(tap, 'unsent', ())), getattr(tap, 'dma', False)
    if getattr(tap, 'st', None) is None:
        return lay
    if getattr(tap, 'l2', None) is None:
        tap.l2 = Layer2Tap(tap.st)
    if not lay:
        lay = tap.l2.layer() or lay
    else:
        tap.l2.sync()
        if tap.l2.first:                         # Layer 2 pixels with the priority bit lie over every sprite: what they cover is not shown
            tap.l2.layer()
            cover(lay, tap.l2.over)
    return lay if screen is None else add_tiles(tap, lay, screen)


def tile_notes(shots):
    """What the pictures hold of the build's other layers -> ([notes], what of item g is not judged, '' for nothing)"""
    lays = [(s, s.get('layer')) for s in shots]
    drawn = [(s, lay) for s, lay in lays if getattr(lay, 'tiles', None)]
    notes = ['the tilemap is on show at %d moment(s) (first: frame %d%s, %d dots): drawn in the pictures as scenery, its colours are not judged: '
             'look' % (
        len(drawn), drawn[0][0]['frame'], _at(drawn[0][0]), len(drawn[0][1].tiles))] if drawn else []
    left = {}
    for s, lay in lays:
        for what in getattr(lay, 'undrawn', ()):
            left.setdefault(what, 'frame %d%s' % (s['frame'], _at(s)))
    return notes, '; '.join('a layer is on and NOT DRAWN in the pictures, %s (first: %s): look at it in an emulator' % kv for kv in left.items())


def mark_overlay(shots, notes):
    """A Layer 2 overlay of lines (the notes name `- Default 1: not covered:` the game has no figure plotter): its layers are
    lines, not figures (Layer2Layer.lines). -> True when marked."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from trialchecks import noted_defaults
    if noted_defaults(notes or '').get(1, ('',))[0] != 'not covered':
        return False
    got = False
    for s in shots:
        if isinstance(s.get('layer'), Layer2Layer):
            s['layer'].lines = got = True
    return got


def name_figures(shots, roles):
    """Layer 2 figures of an engine that gives each kind palette entries of its own and says so (RECOLOUR['roles']['entries'], figpaint.py: {kind:
    entries}): two kinds that touch are two figures, the ground between them a gap of neither. A layer with an entry no kind has stays one
    figure, as without the line. -> how many moments' layers were named"""
    of = {e: n for n, (_, es) in enumerate(sorted(((roles or {}).get('entries') or {}).items())) for e in es}
    done = 0
    for s in shots if of else ():
        lay = s.get('layer')
        if not isinstance(lay, Layer2Layer) or lay.lines or not lay or any(lay.entry.get(p) not in of for p in lay):
            continue
        lay.who = {p: [of[lay.entry[p]]] for p in lay}
        for n in {q[0] for q in lay.who.values()}:
            xs, ys = [p[0] for p, q in lay.who.items() if q[0] == n], [p[1] for p, q in lay.who.items() if q[0] == n]
            lay.box[n] = (min(xs), min(ys), max(xs) - min(xs) + 1, max(ys) - min(ys) + 1)
        lay.named, done = True, done + 1
    return done


def booted(nex, pc):
    """pacerun.converted_sim with the sprite tap in the Next model's own port tracer from the first boot instruction on (the
    start-up code uploads the patterns before the game runs). -> (sim, st, tap)"""
    from nexclash import nextboot, pacerun
    base, taps = nextboot.NextPorts, []

    class Tapped(base):
        def __init__(self, st, nextreg):
            base.__init__(self, st, nextreg)
            self.tap = SpriteTap(None, st)
            taps.append(self.tap)

        def write_port(self, regs, port, value, *x):
            self.tap.write_port(regs, port, value)
            return base.write_port(self, regs, port, value, *x)
    nextboot.NextPorts = Tapped
    try:
        sim, st = pacerun.converted_sim(nex, pc)
    finally:
        nextboot.NextPorts = base
    return sim, st, taps[-1]


SLACK = 2.0                  # the sprite build may take this many times the frames to reach the original's game progress
WINDOW = 20                  # ... then, within frames/WINDOW frames, its frame closest to the original's screen is taken
CONTROLS = (997, 4999, 19997, 39989)   # T: the before side again with the interrupt this much later (odd, not frame fractions:
                                       # a quarter-frame shift is re-synced by the game's first HALT and changes nothing)


LOOK_ROUTE = 3000           # passes of the player's route the look follows at most ...
LET_GO = 25                 # frames without a pass after which a key of the route is let go
LOOK_FRAMES = 4500          # ... and the frames its moments are spread over (the plain run: pacerun.FRAMES)
ROUTE_LEAST = 200           # a run that leaves the recording: its moments lie in the part that follows, when that is this many frames long
PICTURE_NEW = 0.006         # share of a picture's dots that differ for another picture: about one 16 x 16 figure that moved
PICTURES = 3                # different pictures with a figure a look needs, or a notes line that says why the game has no more
PICTURES_LINE = 'Look pictures'


def look_route(recording, start, at):
    """The player's route for the look pictures (nexclash/recorded.py) -> (route, None) or (None, why)."""
    from nexclash import pacerun, recorded
    if not at:
        return None, 'no `Pace pass`'
    try:
        got = recorded.read(recording, pacerun.addr(at) if isinstance(at, str) else at)
        own = recorded.inputs(got)['start'] == pacerun.start_keys(start)
        way = recorded.route(got, None if own else pacerun.start_keys(start), LOOK_ROUTE, LOOK_ROUTE)
    except Exception as e:                       # noqa: BLE001 - a recording the replay cannot read gives no route
        return None, 'the recording was not read: %s' % str(e)[:100]
    return (None, way['why']) if way.get('why') else (way, None)


TURN = 24                    # passes a key is held in a look that starts in play


class RouteKeys:
    """The player's keys at the same pass count on each side (frame by frame): rows() is the schedule of the next frame."""

    def __init__(self, way, start_rows):
        self.start, self.base, self.before = start_rows or [(0, 0, [])], None, 0
        self.last = None                         # (passes, the frame they last rose)
        self.holds = {i: ks for u, ks, d in way['holds'] for i in range(u, u + d)}

    def rows(self, f, passes, opens):
        if f < opens:
            self.before = passes                 # passes before the count opens are no updates
        elif self.base is None:
            self.base = self.before
        if self.last is None or self.last[0] != passes:
            self.last = passes, f
        from nexclash import pacerun
        i = 0 if self.base is None else max(passes - self.base - 1, 0)
        keys = self.holds.get(i, []) if f - self.last[1] < LET_GO else []     # no pass while a key is down: let go, as the player did
        keys = pacerun.tapped(keys, f + 1 - opens)                            # a tapped held key (`- Play state:` look): by frames
        return self.start + ([(f + 1, f + 1, keys)] if f >= opens else [])


def before_play(start, rose):
    """`Pace start` may go on into play (the player's first moves, by frame). rose: the frames in which the original's pass count rose, its run under
    these keys. -> [(first, last, keys)] pressed before its first pass of regular play; all of them when that is not found, or the title runs the pass too."""
    from nexclash import recorded
    from nexclash.simrun import parse_keys
    first = recorded.play_start(rose)
    presses = sorted(((a, a if b is None else b, sorted(ks)) for a, b, ks in parse_keys(start)), key=lambda p: p[0])
    return [p for p in presses if first is not None and p[0] < first] or presses


def play_keys(snapshot, plain, start, at):
    """The start keys the player's route begins after, from a short run of the original (or the plain build) under `start` (before_play())."""
    from nexclash import pacerun, recorded
    from nexclash.simrun import parse_keys
    from skoolkit.snapshot import Snapshot
    start, rose, had = pacerun.start_keys(start), [], [0]
    presses = parse_keys(start)
    if not at or len(presses) < 2:
        return start
    snap, last = Snapshot.get(str(snapshot)), max(a if b is None else b for a, b, _ in presses)
    sim, st = booted(plain, snap.pc)[:2] if plain else (pacerun.original_sim(snapshot, allow128=True)[0], None)

    def on_frame(f, counts):
        if counts.get(at, 0) != had[0]:
            had[0] = counts[at]
            rose.append(f)
        return f % 25 == 0 and recorded.play_start(rose) is not None
    pacerun.run(sim, last + 2 * recorded.REGULAR, [at], pacerun.schedule(start, [], 0), st=st, phase=snap.tstates, on_frame=on_frame)
    return '; '.join('%d-%d:%s' % (a, b, '+'.join(ks)) for a, b, ks in before_play(start, rose))


def route_follows(way, scr, passes, allow=0.25):
    """Is this screen the recording's after `passes` passes of play (one either side: a frame is not a pass)?"""
    where = [int(a, 16) - 0x4000 for a in way['screen']]
    return any(sum(scr[a] != v for a, v in zip(where, way['want'][i])) <= allow * len(where)
               for i in range(passes - 2, passes + 2) if 0 <= i < len(way['want']))


def went_on(counts):
    """[passes at each moment] -> [did the game go on since the moment before?]. The player's keys go by passes: a game that draws
    nothing while a key is down never gets the next one (oddi_the_viking), and every moment is the same picture."""
    return [k == 0 or n > counts[k - 1] for k, n in enumerate(counts)]


def paired(shot):
    """Do the two pictures of this moment show the figures in the same places (same_state())? A game that takes its figures'
    places from its timing parts from the recording's own scene though the room, the score and the lives still agree."""
    return shot['after_scr'] is not None and same_state(shot['before_scr'], shot['after_scr'], shot['layer'])


def other_picture(s, t):
    """Do the build's pictures of two moments differ in PICTURE_NEW of their dots, or (small figures) in as many as the figures have?"""
    from nexclash.looksbs import H, W
    most, n = min([PICTURE_NEW * W * H] + [len(x['layer']) for x in (s, t) if x['layer']]), 0
    for o in range(0, W * H * 3, W * 3):
        p, q = bytes(s['after_pic'][o:o + W * 3]), bytes(t['after_pic'][o:o + W * 3])
        if p != q:
            n += sum(p[i:i + 3] != q[i:i + 3] for i in range(0, W * 3, 3))
            if n >= most:
                return True
    return False


def repeats(shots):
    """-> (the indexes of the moments that show a picture an earlier one has, or once more no figure; how many different pictures show a figure).
    A moment the build never reached is neither."""
    again, bare, seen = [], 0, []
    for k, s in enumerate(shots):
        if s.get('after_pic') is None:
            continue
        if not s['layer']:
            bare += 1
            again += [k] if bare > 1 else []
        elif all(other_picture(s, p) for p in seen):
            seen.append(s)
        else:
            again.append(k)
    return again, len(seen)


def few_pictures(shots, notes):
    """The look's words when it stands on fewer than PICTURES different pictures with a figure and no notes line says why, else None."""
    n = repeats(shots)[1]
    if n >= PICTURES or len((field(notes or '', PICTURES_LINE) or '').split()) >= 5:
        return None
    return ('only %d different picture%s with a figure in %d moments: give keys that go on with the game (`- Pace start:`, `- Pace keys:`), or write '
            '`- %s: <why this game has no more to show, 5 words or more>`' % (n, '' if n == 1 else 's', len(shots), PICTURES_LINE))


RECORDED_STEP, RECORDED_MOST = 25, 500_000      # item f: every 25th frame of the recording, 10,000 s of play at most


def recorded_colours(recording, at, wanted, step=RECORDED_STEP, most=RECORDED_MOST, replay=None):
    """Which of `wanted` (colour classes) the original's screen shows in play somewhere in a person's recording: {class: frame first
    seen}. Play begins at the first run of the pass address `at`, so a colour of the title alone is none. Stops when all are found.
    replay: tests pass a fake rzx.trace."""
    from nexclash import bank128, rzx
    std, found, play, n, last = _std(), {}, [False], [0], [None]
    wanted, stop = set(wanted), type('Found', (Exception,), {})

    def on_pass(pc, sim):
        play[0] = True

    def frame_end(sim):
        n[0] += 1
        if not play[0]:
            return
        if n[0] % step == 0:
            scr = bank128.shown_screen(sim)
            if scr != last[0]:
                last[0] = scr
                for c in shown_colours(scr, std):
                    k = colour_class(c, std)
                    if k in wanted:
                        found.setdefault(k, n[0])
                if wanted <= set(found):
                    raise stop()
    try:
        (replay or rzx.trace)(recording, {at}, on_pass, stop=most, on_frame_end=frame_end)
    except stop:
        pass
    return found


def add_recorded(shots, recording, at, replay=None):
    """Item f: the look plays a minute or two, the recording the whole game. A colour of the build's pictures that the original did not
    show in the look's own run is looked for in the recording; found there, it joins 'run_colours' and the shots say where."""
    from nexclash import pacerun
    if not recording or not at or not shots:
        return shots
    std, seen = _std(), {}
    have = {colour_class(tuple(c), std) for s in shots for c in s.get('run_colours') or ()} | {colour_class(DARK_WHITE, std)}
    for s in shots:
        for c in colours(judged_pic(s)) if judged_pic(s) is not None else ():
            k = colour_class(tuple(c), std)
            if k is not None and k not in have:
                seen.setdefault(k, tuple(c))
    if not seen:
        return shots
    try:
        found = recorded_colours(str(recording), pacerun.addr(at) if isinstance(at, str) else at, seen, replay=replay)
    except Exception as e:                       # noqa: BLE001 - a recording the replay cannot read proves nothing: the fault stands
        print('look item f: the recording was not read: %s' % str(e)[:100])
        return shots
    for k, f in sorted(found.items(), key=lambda q: q[1]):
        print('look item f: #%02X%02X%02X is not shown in the look\'s own run; the original shows it at frame %d of the recording' % (*seen[k], f))
    for s in shots:
        s['run_colours'] = sorted(set(map(tuple, s.get('run_colours') or ())) | {seen[k] for k in found})
    return shots


def capture(snapshot, plain, sprites, start='', keys=None, frames=None, moments=4, at=None, controls=None, restart=RESTART, mask_lines=(),
            recording=None, colours_from=None, in_play=False):
    """The look's moments (_capture). in_play: both builds stand in play (`- Play state:`): the held keys come one after another, each for
    TURN passes, so that a slower side gets the same keys at the same place of its game. With a person's recording they are taken along the player's route; a run that does not
    follow it takes today's held keys instead. Every shot says which in 'keys'.
    colours_from: a recording of any kind (a machine's too) whose colours item f may look in; default: recording."""
    why, route_seen = None, None
    if in_play:
        from nexclash import pacerun
        held = pacerun.default_held(None) if keys is None else list(keys)
        holds = [[i * TURN, [held[i % len(held)]], TURN] for i in range(LOOK_FRAMES // TURN)] if held else []
        got = _capture(snapshot, plain, sprites, start, keys, frames, moments, at, controls, 0, mask_lines,
                       dict(holds=holds, screen=[], want=[[]], start=''))
        for s in got:
            s.pop('follows', None)
            s['keys'] = 'the held keys in turn, %d passes each, from the `Play state`' % TURN
        return add_recorded(got, colours_from, at)
    if start:                                                # a build whose start-up swallows the first start key: later on both sides
        start = later_start(snapshot, plain, sprites, start)
    if recording:
        own = play_keys(snapshot, plain, start, at)
        way, why = look_route(recording, own, at)
        if way:
            span = way['frames'][1] - way['frames'][0]
            got = _capture(snapshot, plain, sprites, own, keys, max(frames or 0, min(span, LOOK_FRAMES)), moments, at, controls,
                           0, mask_lines, way)
            if not got:
                why = 'the run leaves the recording %d frames after play begins' % way['held']
            off = [k + 1 for k, s in enumerate(got) if not s.pop('follows')]
            apart = [k + 1 for k, s in enumerate(got) if not paired(s)]
            if got and not off and 2 * len(apart) < len(got):
                for s in got:
                    s['keys'] = 'the player\'s, along the recording' + (', the %d frames that follow it' % way['held'] if 'held' in way else '')
                return add_recorded(got, colours_from or recording, at)
            route_seen = got[0].get('seen') if got else None      # its rooms are paired by their pictures, not by the moment: still read
            why = why if not got else 'the run does not follow the recording at moment %s' % ', '.join(map(str, off)) if off else \
                'along it the two pictures show the figures in different places at moment %s' % ', '.join(map(str, apart))
    got = _capture(snapshot, plain, sprites, start, keys, frames, moments, at, controls, restart, mask_lines)
    if got and route_seen:
        got[0]['seen'] = dict(got[0]['seen'], route=route_seen)
    for s in got:
        s.pop('follows', None)
        s['keys'] = 'the held keys' + (' (not the recording\'s: %s)' % why if why else '')
    return add_recorded(got, colours_from or recording, at)


def later_start(snapshot, plain, sprites, start):
    """The start keys, moved on both sides when the sprite build reads no key until the first is over (pacerun.start_delay())."""
    from nexclash import pacerun
    from skoolkit.snapshot import Snapshot
    snap = Snapshot.get(str(snapshot))
    return pacerun.start_delay(lambda: booted(plain, snap.pc)[:2] if plain else (pacerun.original_sim(snapshot, allow128=True)[0], None),
                               lambda: booted(sprites, snap.pc)[:2], snap.tstates, pacerun.start_keys(start))[1]


def within(frames, take, *args, **named):
    """The look's moments for a game whose random numbers go by its timing (`- Look frames: N`): both sides play the same scene only
    at first, then two different ones, which no picture check can compare. The usual moments (take = capture()) are kept when each
    shows the figures in the same places; else the moments lie within the first N frames of play, with the held keys."""
    got = take(*args, **named)
    apart = [k + 1 for k, s in enumerate(got) if not paired(s)]
    if not apart:
        return got
    named.pop('recording', None)
    got = take(*args, **dict(named, frames=frames))
    for s in got:
        s['keys'] = '%s, within the first %d frames of play (`- %s:`; over the usual span the two sides part at moment %s)' % (
            s.get('keys') or 'the held keys', frames, LOOK_WINDOW, ', '.join(map(str, apart)))
    return got


def _capture(snapshot, plain, sprites, start='', keys=None, frames=None, moments=4, at=None, controls=None, restart=RESTART, mask_lines=(),
             way=None):
    """-> shots (judge()). The plain build (or, without one, the original snapshot, 128K too) and the sprite build run with the same
    start keys and held keys (the pace report's inputs, not the recording) in the toolkit's simulator. The before side is
    taken at four frames; with a pass address (at: the `Pace pass`) the sprite build is taken when it has run that address
    as often as the before side had (the same game progress: a slower build is not on another screen at the same frame),
    within SLACK times the frames; from there, within frames/WINDOW frames, the frame whose attributes are closest to the
    before picture (a pass count is not a frame; the sprite layer and its colours are judged as they are). Without passes
    (no pass address, or none run by then), the frame within frames/WINDOW frames either side of the moment's whose screen is
    closest (a build a few frames out of step, way_of_the_exploding_fist's 6). Each moment says how it was aligned ('align')
    and whether the build's picture shows the original's screen after the control phases ('comparable', comparable()), and
    carries the original's cells that blink around it ('blink', blink_cells(), item f); all carry the build's one figure log over
    the whole run ('figures', nexclash/figlog.py, item f). A moment the build never reaches has no
    after picture ('after_scr' None). With a pass address, a side that ran it and then not for `restart` frames has left
    play (game over, the title): its start keys are pressed again, so both sides keep playing (0: never). mask_lines: the notes'
    `- Game mask:` lines (figmask.game_mask_lines()), read from the snapshot and held against what the before side's code reads ('game_masks', game_masks())."""
    from nexclash import bank128, jnext, looksbs, pacerun, recorded
    from nexclash.simrun import parse_keys
    from skoolkit.snapshot import Snapshot
    if isinstance(at, str):                      # a notes address ('0x8714'): as text it was never counted (0 passes)
        at = pacerun.addr(at)
    snap = Snapshot.get(str(snapshot))
    frames = frames or pacerun.FRAMES
    start = pacerun.start_keys(start)
    after = max([(b if b is not None else a) + 1 for a, b, _ in parse_keys(start)] or [0])
    sched = pacerun.schedule(start, [] if way else pacerun.default_held(None) if keys is None else keys, after)
    opens = None
    if way:
        opens = recorded.gate(way['start']) if way['start'] else after
    again = [(a, b if b is not None else a, sorted(k)) for a, b, k in parse_keys(start)]
    marks = [after + frames * (k + 1) // (moments + 1) for k in range(moments)]     # moments in play: after the start keys
    window = max(1, frames // WINDOW)
    frames += after                              # the run: the start schedule, then the play frames the moments share
    controls = CONTROLS if controls is None else controls
    from nexclash import figlog, setupcheck, shownrun
    from nexclash import figmask
    tap_ = ReadTap({a: d['bank'] for d in mask_lines for k in range(d['n']) for base in (d['picture'], d['mask']) if base is not None
                    for a, _, _ in figmask._plane(d, base + k * d['step'])}) if mask_lines else None
    rom_writes = [{}]                            # the sprite build's hook writes that a ROM swallowed, over the whole run
    figs = figlog.FigureLog(split_outline)       # item f: the colours the build shows each figure in, over the whole run
    run_colours = set()                          # item f: every colour the original's screen shows in play, over the whole run
    play_from = after                            # (`after` is the sprite build's shots below)
    screens = {}                                 # item g: the original's screens in play, each once: {frame: screen}
    gaps = []                                    # item g: at each moment of the build, the screen colours it left as the machine has them (setupcheck.py)
    logs, passed_, held_to = [], {}, [None]      # the original's cell log, its passes at each frame, the last frame it follows the route
    seen_ = {}                                   # what is shown at every frame of the two sides (shown_checks()): {is it the original's side: shownrun.Side}
    ends = {}                                    # item e: the first screen after play ended, {'before' / 'after': (frame, screen, layer)}

    def side(nex, want, shift=0, ref=None, horizon=None, turn=0):
        if nex:
            sim, st, tap = booted(nex, snap.pc)
            if want is not None:
                rom_writes[0] = st.get('rom_writes') or {}
        else:
            sim, st, tap = pacerun.original_sim(snapshot, allow128=True)[0], None, SpriteTap(None, None)   # 128K: its paging
        if turn:
            sim.registers[15] = sim.registers[15] & 0x80 | (sim.registers[15] + turn) & 0x7F
        if tap_ and want is None and not shift and not turn and horizon is None:
            sim = tap_.attach(sim, st)
        dyes = ColourTap() if want is None and horizon is None else None
        if dyes:
            sim = dyes.attach(sim)
        shots, near = [], []                         # near: the best frame so far in the window after the pass count is met
        keys_now, seen = list(sched), [0, 0, play_from, None, None]  # this side's schedule (pacerun.run reads it each frame); passes,
        played, extra = None, []                 # extra: the start keys pressed again
        if way:
            played = RouteKeys(way, sched)
            played.opens = opens
            keys_now = list(played.start)
        #                                              when they last rose, the frame the last start keys end, the screens of the last two frames with a pass

        last = [None]
        att = {}                                     # the before side: its attributes around each moment (blink_cells)
        nxt = {}                                     # ... and its screens of the DEPTH_NEXT frames after each (depth_problem)
        round_ = {}                                  # ... and of the FLICKER frames either side (flickers())
        log = CellLog()                              # item g: whose colour changed where a figure has been
        log.wrote = dyes.wrote if dyes else None
        own, main = want is None and horizon is None, horizon is None and not shift and not turn
        if own and main:
            logs.append(log)

        def ended(f):                                # the build's side runs on to its own end of play when the original's ended
            return want is None or 'before' not in ends or 'after' in ends or f >= shots[-1][0] + 3 * RESTART

        watch = shownrun.Side() if horizon is None and not shift and not turn else None
        if watch:
            seen_[own] = watch

        def take(f, counts):
            if own and main:
                passed_[f] = counts.get(at, 0)
                if way and way['screen'] and played.base is not None and f >= play_from:
                    if held_to[0] is None or route_follows(way, bank128.shown_screen(sim, st), passed_[f] - played.base - 1):
                        held_to[0] = f
                    elif f - held_to[0] > RESTART + 10:                    # parted from the recording (and time to see whether play ended)
                        return True
            if watch and f >= play_from - 50:
                watch.add(f, counts.get(at, 0), sim, st, None if own else tap)
            if played:
                keys_now[:] = played.rows(f, counts.get(at, 0), played.opens) + extra
            if dyes:
                dyes.now = f
            if own and any(abs(f - m) <= BLINK for m in marks):
                att[f] = bytes(bank128.shown_screen(sim, st)[6144:6912])
            if own and any(abs(f - m) <= FLICKER for m in marks):
                round_[f] = bytes(bank128.shown_screen(sim, st))
            if own and any(0 < f - m <= DEPTH_NEXT for m in marks):
                nxt[f] = bytes(bank128.shown_screen(sim, st))
            if horizon is None and f >= play_from and not (want is not None and len(shots) >= len(marks)):
                log.add(f, bank128.shown_screen(sim, st)[6144:6912], sprite_boxes(tap))
            if want is None and not shift and not turn and f >= play_from:  # the before side's own run: its colours at every frame in play
                scr = bank128.shown_screen(sim, st)
                if scr != last[0]:
                    run_colours.update(shown_colours(scr))
                    if own:
                        screens[f] = bytes(scr)
                    last[0] = bytes(scr)
            if want is not None and f >= play_from and tap.st is not None and len(shots) < len(marks):
                figs.add(f, tap.shown(), bytes(bank128.shown_screen(sim, st)[6144:6912]))
            if horizon is not None and f >= horizon:          # a colours-only run of the before side: its end
                return True
            if at is not None:
                n = counts.get(at, 0)
                gone = seen[0] == n and n and f - seen[1] >= RESTART and f > seen[2]
                if gone and not (shift or turn or horizon is not None) and (ends_ := 'before' if own else 'after') not in ends and not (
                        seen[3] and _still(seen[3], bank128.shown_screen(sim, st))):
                    ends[ends_] = f, bytes(bank128.shown_screen(sim, st)), shown_layer(tap)
                if n != seen[0]:
                    seen[0], seen[1] = n, f                  # (the pass that ends play may show the title at once: the one before)
                    seen[3], seen[4] = seen[4], bytes(bank128.shown_screen(sim, st))
                elif again and restart and n and f - seen[1] >= restart and f > seen[2] and (        # played, then no pass: press the start keys again,
                        f - seen[1] >= STAYS * restart or not (seen[3] and _still(seen[3], bank128.shown_screen(sim, st)))):
                    #                                                             much later while the screen of play still stands
                    first = min(a for a, _, _ in again)
                    extra.extend((a - first + f + 1, b - first + f + 1, ks) for a, b, ks in again)
                    keys_now.extend(extra[-len(again):])
                    seen[1], seen[2] = f, max(b for _, b, _ in again) - first + f + 1
            k = len(shots)
            if horizon is not None:
                return False
            if k >= len(marks):
                return f >= marks[-1] + BLINK if own else ended(f)      # the before side runs on for the last moment's blink frames
            n = counts.get(at, 0) if at is not None else 0
            m = n - (played.base or 0 if played else 0)                 # the passes since the count opened on this side
            if want is None:
                due = f >= marks[k]                  # the before side: by frame
            elif not want[k]:
                due = f >= marks[k] - window         # no passes yet at this moment: the frames either side of it
            else:
                due = m >= want[k]                   # the sprite build: by game progress
            if not due:
                return False
            scr = bank128.shown_screen(sim, st)       # the screen on show: bank 7 while 7FFD bit 3 is set (128K)
            if want is not None:                     # a pass is not a frame: within WINDOW frames of the count, the frame
                lay = shown_layer(tap, scr)               # showing the original's screen: attributes, then the bitmap away from
                score = (jnext.attr_score(ref[k][1], scr), scenery_share(ref[k][1], scr, lay),   # the figures (a scroll a
                         0 if want[k] else -abs(f - marks[k]))       # line out of phase); by frame, a tie goes to the nearest
                if not near or score > near[0][0]:  # the sprite layer is judged as it is
                    near[:] = [(score, f, scr, lay, n)]
                best = near[0][0][:2] >= (1.0, 1.0)
                if f < limit and (f - near[0][1] < window and not best if want[k] else
                                  f < marks[k] + window and not (best and f >= marks[k])):
                    return False
                _, f, scr, layer, n = near.pop()
                gaps.append(setupcheck.holes(st['nr'], st['nrlog'], st.get('ports'))[0] if st else [])
                how = ('by %d passes of the `Pace pass`, then the nearest screen within %d frames' % (want[k], window) if want[k]
                       else 'by the nearest screen within %d frames either side (no passes)' % window)
            else:
                layer, how = shown_layer(tap, scr), 'by frame'
            shots.append((f, scr, layer, after_pictures(scr, layer), n, how))
            return len(shots) >= len(marks) and not own and ended(f)
        limit = horizon + 1 if horizon is not None else frames if want is None else int(frames * SLACK)

        pacerun.run(sim, limit, [at] if at is not None else (), keys_now, st=st, phase=snap.tstates + shift, on_frame=take)
        if own and main and played:
            zero[0] = played.base or 0
        if near and len(shots) < len(marks):         # the run ended inside a window: its best frame
            _, f, scr, layer, n = near.pop()
            shots.append((f, scr, layer, after_pictures(scr, layer), n, 'the run ended inside the window'))
        shots = [x + (blink_cells(att, x[0]) if own else (), log,
                      [nxt[f] for f in range(x[0] + 1, x[0] + 1 + DEPTH_NEXT) if f in nxt],
                      tuple([round_[f] for f in side_ if f in round_] for side_ in (range(x[0] - FLICKER, x[0]), range(x[0] + 1, x[0] + 1 + FLICKER)))
                      ) for x in shots]
        if way and not (own or shift or turn):       # are the build's moments the recording's screens? (the original's: held_to)
            followed[own] = [played.base is not None and passed and route_follows(way, x[1], x[4] - played.base - 1)
                             for x, passed in zip(shots, went_on([x[4] for x in shots]))]
        return shots
    zero = [0]                                   # the original's passes before the count opened
    followed = {}                                # {True: the before side's moments, False: the build's}
    before = side(plain, None)
    when = sorted(screens)
    scr_at = lambda f: screens[when[max(bisect.bisect_right(when, f) - 1, 0)]]       # noqa: E731

    def original(f):
        """The original's shot at any frame of its run in play, as side() makes them at the marks"""
        last = max(passed_)
        near_ = lambda a, b: [scr_at(g) for g in range(max(a, play_from), min(b, last) + 1)]         # noqa: E731
        return (f, scr_at(f), blank_, after_pictures(scr_at(f), blank_), passed_[f], 'by frame',
                blink_cells({g: scr_at(g)[6144:6912] for g in range(max(f - BLINK, play_from), min(f + BLINK, last) + 1)}, f), whole,
                near_(f + 1, f + DEPTH_NEXT), (near_(f - FLICKER, f - 1), near_(f + 1, f + FLICKER)))
    blank_, whole = shown_layer(SpriteTap(None, None)), logs[0]
    if way and way['screen'] and (held_to[0] is None or held_to[0] < marks[-1]):       # it leaves the recording: the moments go where it follows
        first = next((f for f in sorted(passed_) if f >= play_from and passed_[f] > zero[0]), None)
        way['held'] = held_to[0] - first if first is not None and held_to[0] else 0
        if way['held'] < ROUTE_LEAST:
            return []
        marks[:] = [first + way['held'] * (k + 1) // (moments + 1) for k in range(moments)]
        before = [original(f) for f in marks]
    after = side(sprites, [max(s[4] - zero[0], 0) for s in before], ref=before)
    room = lambda b, a: cells_agree(b[1], a[1], figure_cells(a[2]))
    view = lambda b, a: scenery_share(b[1], a[1], a[2])
    std = _std()
    shown = {colour_class(c, std) for c in run_colours}
    if any(colour_class(tuple(c), std) not in shown for a in after if a[3] is not None for c in colours(a[3][1] or a[3][0])):
        side(plain, None, horizon=int(frames * SLACK))   # a colour the before side has not shown yet: the original may show it
        #                                                  later in its own game flow (a build that draws sooner): its run to
        #                                                  the sprite build's limit, colours only (item f)
    # Timing-random games (random numbers from R or the frame phase, e.g. the start room): the build's other instruction
    # timing alone puts it in another room. When a moment's rooms differ, the same before side runs again with the
    # interrupt at other phases (no build change: the game's own randomness); each moment is judged against the run
    # closest to the build's screen, and says so ('control_phase'). The same when only the bitmap away from the figures
    # differs (hooks that shift the game flow a few steps: enemy shots elsewhere, a scroll out of phase, one paper colour).
    if mask_lines:
        ram, banks = snap.ram(-1), len(snap.ram(-1)) > 49152
        paged = [5, 2, snap.out7ffd & 7] if banks else None
        look_at = lambda a, bank: ram[a - 0x4000] if not banks else ram[(bank if bank is not None and a >= 0xC000 else paged[(a >> 14) - 1]) * 0x4000 + (a & 0x3FFF)]
        masks = game_masks(mask_lines, look_at, tap_.got)
    alts = [(0, before)]
    strays = lambda b, a: a[1] is not None and bool(left_behind(b[1], a[2], a[1]))   # item e would fail at this moment
    if controls and any(room(b, a) < ROOM_MATCH or view(b, a) < SCENERY_MATCH or strays(b, a) for b, a in zip(before, after) if a[1] is not None):
        alts += [(p, side(plain, None, p)) for p in controls]
    rooms_differ = any(room(b, a) < ROOM_MATCH or view(b, a) < SCENERY_MATCH for b, a in zip(before, after) if a[1] is not None)
    def shot_of(b, a, holes=(), p=0, rand=False, follows=True):
        shot = {'frame': b[0], 'before_scr': b[1], 'before_pic': b[3][0], 'passes': b[4] if at is not None else None,
                'after_frame': a[0] if a else None, 'after_scr': a[1] if a else None, 'after_pic': a[3][0] if a else None,
                'own_pic': a[3][1] if a else None,
                'layer': a[2] if a else {}, 'control_phase': p, 'run_colours': sorted(run_colours),
                'figures': figs, 'align': a[5] if a else None, 'blink': sorted(b[6]), 'cells_log': a[7] if a else None, 'before_log': b[7], 'rom_writes': rom_writes[0],
                'before_next': b[8], 'around': b[9], 'random': rand, 'follows': follows}
        if a and a[1] is not None and view(b, a) < SCENERY_MATCH:
            share, f = shown_later(screens, a[1], a[2])
            shot['elsewhere'] = share, None if f is None else -f
        if a and a[1] is not None:
            shot['palette_gaps'] = [(e, what, setupcheck.uses(e, a[1][6144:6912])) for e, what in holes if setupcheck.uses(e, a[1][6144:6912])]
        if at is not None:
            shot['play_end'] = ends
        if mask_lines:
            shot['game_masks'] = masks
        shot['comparable'] = comparable(shot)
        shot['seen'] = seen_
        return shot

    out, turned, moved = [], None, went_on([b[4] for b in before])
    for k, b in enumerate(before):
        a = after[k] if k < len(after) else None
        p = 0
        if a and len(alts) > 1 and rooms_differ:                  # a run that matches both first, then the rooms, then the scenery
            p, b = max(((q, s[k]) for q, s in alts if k < len(s)),
                       key=lambda qs: (room(qs[1], a) >= ROOM_MATCH and view(qs[1], a) >= SCENERY_MATCH, room(qs[1], a),
                                       view(qs[1], a), -qs[0]))
        rand = False
        if a and controls and strays(b, a):      # item e: a control run whose figures stand where the build's do (never one
            if turned is None:                   # that only hides the stray), else: do the original's figures go by its timing?
                turned = [(0, side(plain, None, turn=n)) for n in R_TURNS]
            others = [(q, s[k]) for q, s in alts[1:] + turned if k < len(s)]
            match = next(((q, s) for q, s in [(0, before[k])] + others if room(s, a) >= ROOM_MATCH
                          and view(s, a) >= SCENERY_MATCH and same_state(s[1], a[1], a[2])), None)
            if match:
                p, b = match
            rand = timing_random(before[k][1], [s[1] for _, s in others])
        out.append(shot_of(b, a, gaps[k] if k < len(gaps) else (), p, rand, not way or moved[k] and k < len(followed.get(False, ())) and followed[False][k]))
    return out


# --- what is shown at every frame of the look's two runs (nexclash/roomshown.py, nexclash/hiddendots.py) ------------------------
ROOM_LINE, FRONT_SCENERY = 'Room change', 'Front scenery'


def shown_results(shots):
    """The look's own two runs read frame by frame, once -> (roomshown.judge(), hiddendots.compare(), its picture rows) or None."""
    seen = shots[0].get('seen') if shots and isinstance(shots[0], dict) else None
    if not seen or len(seen) < 2:
        return None
    if 'got' not in seen:
        from nexclash import hiddendots, roomshown
        orig, made = seen[True].done(), seen[False].done()
        rooms, seen['rooms_of'] = roomshown.judge(orig, made), seen
        route = seen.get('route')
        if route and len(route) >= 2:            # the player's route, which the moments left: it reaches more rooms than held keys
            more = roomshown.judge(route[True].done(), route[False].done())
            if more['faults'] or (more['changes'] and not rooms['faults']):
                rooms, seen['rooms_of'] = more, route
        seen['got'] = (rooms,) + hiddendots.compare(hiddendots.moments_of(made), orig)
    return seen['got']


def shown_pictures(shots, out):
    """OUT/room_change.png (the original's new room | the build at the frame) and front_scenery.png (original | build | its hidden dots red)"""
    from nexclash import hiddendots, roomshown
    got = shown_results(shots)
    for name in ('room_change.png', 'front_scenery.png'):
        if os.path.exists(os.path.join(out, name)):
            os.remove(os.path.join(out, name))
    if got and got[0]['cases']:
        roomshown.picture(shots[0]['seen']['rooms_of'][True], shots[0]['seen']['rooms_of'][False], got[0]['cases'][:6], os.path.join(out, 'room_change.png'))
    if got and got[2]:
        hiddendots.picture(got[2], os.path.join(out, 'front_scenery.png'))


def shown_setting(notes):
    """-> (is a wrong room change kept with a reason, what is wrong with that line, is there a line on scenery in front)"""
    kept, why = _declared(notes, ROOM_LINE, 'kept')
    return kept and not why, why, len((field(notes or '', FRONT_SCENERY) or '').split()) >= 3


def shown_checks(shots, notes, items, lines, strict=None):
    """Item b: a room change shown half done or with a figure of the old room (`- Room change: kept: <reason>` keeps it; strict: is it a fault, or told as
    a warning, as docs/fault_classes.json has it). Item d, not
    judged: figures the original hides behind scenery, until `- Front scenery: <figure, place: why it is right>` says so."""
    got = shown_results(shots)
    if got is None:
        return
    from nexclash import hiddendots, standcheck
    rooms, front, _ = got
    strict, day = (strict, None) if strict is not None else standcheck.state(by='nexclash/roomshown.py')
    kept, why, settled = shown_setting(notes)
    if rooms['faults'] and not kept:
        said = ['room change shown wrong (look/room_change.png): %s' % t for t in rooms['faults'][:3]]
        if strict:
            items['b'] += said + ([why] if why else [])
        else:
            items.add('b', 'a warning%s: %s: look, and repair it or write `- Room change: kept: <reason>`' % (', a fault from %s' % day if day else '', '; '.join(said)))
    for word, texts in (('', rooms['told']), ('kept by the notes: ', rooms['faults'] if kept else []), ('not judged: ', rooms['unsure'])):
        lines += ['room change: %s%s' % (word, t) for t in texts[:3]]
    text = hiddendots.lines(front)
    if text and not settled:
        items.add('d', '%s: look at look/front_scenery.png; cut the figure there, or `- %s: <figure, place: why it is right>`' % (text, FRONT_SCENERY))
    elif text or front['unsure']:
        lines.append('scenery in front: %s' % (text or 'not judged: ' + front['unsure']))


# --- pace in the emulator: whenever it is configured; the only figure for 128K snapshots and a build whose DMA is not modelled --
EMU_JSON = os.path.join('pace', 'emulator.json')


def emu_profile(start='', keys=None, at='', state='', constant=''):
    """The JNext input profile (nexclash/jnext.py) from the pace report's inputs: `Pace start` keys at their frames, `Pace keys`
    as the directions of random play, `Pace pass` as the probe (none: the meter's main-loop detector). Held keys as the
    simulator's runs: read by pacerun.held_keys, its default when none are given; `first` = all of them held until the pass first
    runs, as the dry run holds them. A tapped key (`P/6:90`) goes into `tap`: pressed by frames from play_from, in no other list."""
    from nexclash import pacerun
    from nexclash.simrun import parse_keys
    from nexclash.jnext import jnext_key as jn, tap_check     # the one key table (A224): SYM / CAPS alone are JNext matrix keys
    prof, last = {'start': []}, 0
    for a, b, ks in parse_keys(pacerun.start_keys(start)):
        for k in sorted(ks):
            prof['start'].append([a, jn(k), max(1, (b if b is not None else a) - a + 1)])
        last = max(last, b if b is not None else a)
    if prof['start']:
        prof['play_from'] = last + 50
    held = pacerun.default_held(keys)
    taps = [pacerun.tap(k) for k in held if '/' in k]
    if taps:
        tap_check(held)
        if state:
            raise ValueError('`Pace state` gives both runs the same keys at the same update; a tapped key goes by frames: '
                             'the emulator meter cannot do both')
        prof['tap'] = [[jn(k), d, e] for k, d, e in taps]
    held = [k for k in held if '/' not in k]
    prof['dirs'] = [jn(k) for k in held]
    prof['first'] = [jn(k) for k in pacerun.turns(held)[0]]       # opposite directions held together move nobody
    prof.setdefault('play_from', last + 50)
    if state:                                    # `Pace state`: the count starts at their first change, and stops where the runs part
        prof['state'] = prof['align'] = ['0x%04X' % pacerun.addr(x.strip()) for x in state.split(',') if x.strip()]
        prof['first'] = prof['dirs'][:1]         # one key: left and right together move nobody
    if constant:                                 # `Pace constant`: a read of R or of a clock, for games that part (nexclash/pace.py)
        prof['constant'] = constant
    if at:
        prof['probe'] = '0x%04X' % pacerun.addr(at)          # A432 or 0xA432 in the notes
    return prof


EMU_VERSION = 9             # raise it when the figure's meaning changes: a kept one is measured again (2: the whole run; 4: emu_drift; 5: no menu passes; 6: the player's keys; 7: irq; 8: irq by scene; 9: irq by cause)
THIRD_KEY = 'Pace third'


def emu_ratio(result):
    """nexclash.pace's result -> the WHOLE run's original time / build time over the same game updates (the simulator's ratio: below
    1 the build is slower), or None. Its quiet and busy thirds: emu_thirds()."""
    return emu_phases(result).get('all')         # unrounded: 0.95996 is below the 0.96 minimum


def emu_phases(result):
    return {n.split()[0]: s['orig_s'] / s['build_s'] for n, s in ((result or {}).get('phases') or [])[:3] if s.get('build_s')}


def emu_thirds(result):
    """{'quiet': ratio, 'busy': ratio}. A third below the minimum is no fault by itself: the runs are keyed to the game's updates and
    can drift into two different games, and then a third compares other work (a build 0.974 over the run read 0.87 in one)."""
    return {k: v for k, v in emu_phases(result).items() if k != 'all'}


IRQ_KEY = 'Interrupts not counted'
IRQ_FIX = ('no DI in the hooks, long or short: send an interrupt that comes inside a hook to the game\'s routine instead (hlib_r_isr, asm/lib/hlib_r.asm), or '
           'take the held-off one at the hook\'s exit (asm/lib/hlib_late.asm; '
           'docs/kb/lessons/di-in-a-hook-loses-interrupts.json)')


def irq_answered(notes):
    """The notes' one answer to lost interrupts, evidence that the game does not count them: `- Interrupts not counted: 0xADDR ...: <what the
    handler there does, and what you read to know no clock, music or wait hangs on it>` -> the words, or None."""
    said = field(notes or '', IRQ_KEY) or ''
    return said if re.search(r'0x[0-9A-Fa-f]{2,4}', said) and len(said.split()) >= 8 else None


def emu_irq(rundir, notes=''):
    """The frame interrupts of the emulator meter's runs -> (None: not measured | 'PASS' | 'WARNS' | 'LOSES' | 'ANSWERED' | 'CANNOT SAY',
    words). Of this build's figures only; random keys and the recording's: a loss in either counts, else the one that can say."""
    try:
        d = json.load(open(os.path.join(rundir, EMU_JSON), encoding='utf-8'))
        now = [_md5(f) for f in sorted(glob.glob(os.path.join(rundir, 'out', '*_sprites.nex')))[:1]]
        runs = d.get('irq') or []
        if not runs or now and d.get('irq_build') not in (None, now[0]):
            return None, 'the emulator meter has not counted this build\'s interrupts'
    except (OSError, ValueError, TypeError):
        return None, 'the emulator pace step has not run'
    from nexclash import pace as P
    got = [P.irq_judge(x) for x in runs]
    verdict, words = sorted(got, key=lambda g: ('LOSES', 'WARNS', 'PASS', 'CANNOT SAY').index(g[0]))[0]
    if verdict == 'PASS' and any(g[0] == 'CANNOT SAY' for g in got):
        words += '. Another pair of runs could not be judged: %s' % next(g[1] for g in got if g[0] == 'CANNOT SAY')
    if verdict != 'LOSES':
        return verdict, words
    if irq_answered(notes):
        return 'ANSWERED', '%s; the notes: `- %s:` %s' % (words, IRQ_KEY, irq_answered(notes)[:160])
    return verdict, '%s. The game\'s clock and music run behind. Fix: %s; only a game that does not count its interrupts may say so: `- %s: 0xADDR <what '\
        'the handler does and how you know>`' % (words, IRQ_FIX, IRQ_KEY)


DRIFTED = 'NOT MEASURED on the emulator: the two runs drifted into different games'


def emu_drift(result):
    """What shows that the original's run and the build's are not in the same game -> {'time': words, 'ports': words}, {} when nothing does.
    time: over the run or a third of it the build spends more time an update than its hooks can cost, over their measured time (NR 7 not at 3.5 MHz) and one frame
    lost by them (action_force_2: 54 ms more, hooks 7.6 ms: a death tune in one run); it counts only while the simulator does not say
    slow as well (emu_drifted). ports: one run writes the beeper or the AY steadily, the other never."""
    out, r = {}, result or {}
    ph = [dict(s, where=n.split()[0]) for n, s in (r.get('phases') or [])[:3] if s.get('updates') and 'hook_ms' in s]
    if len(ph) == 3 and ph[0]['updates'] > ph[1]['updates'] + ph[2]['updates']:            # and the updates between the two thirds
        n = ph[0]['updates'] - ph[1]['updates'] - ph[2]['updates']
        ph.append(dict({k: ph[0][k] - ph[1][k] - ph[2][k] for k in ('orig_s', 'build_s')}, updates=n, where='middle', hook_ms=max(
            0, ph[0]['hook_ms'] * ph[0]['updates'] - ph[1]['hook_ms'] * ph[1]['updates'] - ph[2]['hook_ms'] * ph[2]['updates']) / n))
    for s in ph:
        more = (s['build_s'] - s['orig_s']) * 1000 / s['updates']
        if more > s['hook_ms'] + 20:
            out['time'] = 'over the %s the build spends %.1f ms more an update, its hooks take %.1f ms' % (
                'run' if s['where'] == 'all' else s['where'] + ' third', more, s['hook_ms'])
            break
    for k, name in (('BP', 'port 0xFE'), ('AY', 'the AY')):
        a, b = [(r.get(t) or {}).get(k) for t in ('original', 'build')]
        if a is not None and b is not None and min(a, b) < 1 and max(a, b) > 200:
            out['ports'] = 'writes to %s a second: the original %d, the build %d' % (name, a, b)
    return out


def emu_drifted(rundir, *sim):
    """The words when the emulator's two runs were in different games: that is no measurement, neither a pass nor a fail; else None."""
    if emu_read(rundir)[0] is None:
        return None
    d = json.load(open(os.path.join(rundir, EMU_JSON), encoding='utf-8')).get('drift') or {}
    s = sim[0] if sim else _pace(rundir)
    why = [v for k, v in sorted(d.items()) if k == 'ports' or s is None or s >= PACE_MIN]
    return DRIFTED + ' (%s)' % '; '.join(why) if why else None


DRIFT_KEY = 'Pace drift decided'


def drift_open(rundir, build_md5, notes='', *sim):
    """The line that sends a drifted run to the person who decides, or None: no drift, or the notes hold the decision for this very
    build: `- Pace drift decided: YYYY-MM-DD, build 1a2b3c4d: <who>: <their words>`."""
    why = emu_drifted(rundir, *sim)
    m = re.match(r'\d{4}-\d\d-\d\d, build ([0-9a-f]{8}): *\S+.*: *\S+', field(notes, DRIFT_KEY) or '')
    if not why or m and build_md5 and build_md5.startswith(m.group(1)):
        return None
    return ('pace: %s. Neither a pass nor a fail: a maintainer decides, `- %s: YYYY-MM-DD, build %s: <who>: <their words>`, never the run itself%s'
            % (why, DRIFT_KEY, (build_md5 or '?')[:8], '' if field(notes, 'Pace state') else
               '. First name bytes that tell the room or position, `- Pace state: 0xADDR`: the meter then starts both counts together and stops where the runs part'))


def slow_thirds(rundir, notes=''):
    """The emulator figure's thirds below PACE_MIN -> [(name, ratio, 'drift' | 'slow' | None, words)]: what the notes say of each,
    `- Pace third: quiet 0.8707: drift: <update or frame, and what differs between the two runs there>`, or `slow: <where>`: that third
    then counts as the pace (worst_pace). A line with another figure is of another build and says nothing."""
    try:
        d = json.load(open(os.path.join(rundir, EMU_JSON), encoding='utf-8'))
    except (OSError, ValueError):
        return []
    said = {(m.group(1).lower(), m.group(2)): (m.group(3).lower(), m.group(4).strip()) for m in re.finditer(
        r'(?mi)^\s*[-*]\s*%s:\s*(quiet|busy)\s+(\d\.\d{4})\s*:\s*(drift|slow)\s*:\s*(.+)$' % THIRD_KEY, notes or '')}
    return [(k, v) + said.get((k, '%.4f' % v), (None, '')) for k, v in sorted((d.get('thirds') or {}).items())
            if v < PACE_MIN and emu_read(rundir)[0] is not None]


def thirds_open(rundir, notes=''):
    """The line that asks for what is missing, or None: a third below the minimum is never passed unsaid, and never a fail while nobody
    has shown whether the two runs drifted apart."""
    for k, v, word, why in slow_thirds(rundir, notes):
        if word is None or word == 'drift' and (len(why.split()) < 6 or not re.search(r'\d', why)):
            return ('pace: the emulator meter\'s %s third is %.4f, below the %.2f minimum, the whole run is not. Look at that stretch in '
                    'FOLDER/pace/emulator/RESULT.txt and compare the two runs there, then write `- %s: %s %.4f: drift: <the update or frame '
                    'and what differs: the runs are in two different games>`, or `slow: <where>` when the same game is slower: the third '
                    'then counts as the pace' % (k, v, PACE_MIN, THIRD_KEY, k, v))
    return None


def route_profile(prof, recording, start, at, state=''):
    """The speed test's profile for the player's route (nexclash/recorded.py): the same start, then the recording's keys at the
    same pass counts. -> (profile, route), or (None, why the recording gives no route)."""
    from nexclash import pacerun, recorded
    from nexclash.jnext import jnext_key as jn
    if not at:
        return None, 'no `Pace pass`'
    try:
        got = recorded.read(recording, pacerun.addr(at), tuple(pacerun.addr(x.strip()) for x in state.split(',') if x.strip()))
        own = recorded.inputs(got)['start'] == pacerun.start_keys(start)
        way = recorded.route(got, None if own else pacerun.start_keys(start))
    except Exception as e:                       # noqa: BLE001 - a recording the replay cannot read gives no route
        return None, 'the recording was not read: %s' % str(e)[:100]
    if way.get('why'):
        return None, way['why']
    # `first` is pressed before pass 1: only a key the player already held there, never one pressed later in the route
    return dict({k: v for k, v in prof.items() if k != 'tap'}, route=way, first=[jn(k) for k in way['first'][:1]]), way


def emu_choose(random_, played):
    """(ratio, result) of the random keys and of the recording's keys -> (the one that counts: 'random' | 'recorded', thirds, why).
    The lower figure counts, so the player's keys never make a build easier to pass; a run that drifted into two games is no
    figure: then the random run stands as it did before."""
    r, p = random_.get('all'), played.get('all') if played else None
    low = {k: min(v.get(k, 9) for v in (random_, played or {})) for k in ('quiet', 'busy') if k in random_ or k in (played or {})}
    if p is None or emu_drift(played.get('result')):
        return 'random', {k: v for k, v in random_.items() if k in ('quiet', 'busy')}
    if r is not None and emu_drift(random_.get('result')):
        return 'random', {k: v for k, v in random_.items() if k in ('quiet', 'busy')}
    return ('recorded' if r is None or p < r else 'random'), low


def emu_pace(rundir, snapshot, start='', keys=None, at='', meter=None, state='', recording='', constant='', original='', play=()):
    """B2, before the look: measure the sprite build against the original in the emulator meter (`python -m nexclash.pace`,
    headless JNext: $NEXCLASH_JNEXT or jnext on PATH, $NEXCLASH_JNEXT_CARD; docs/CHECKS.md), also when the simulator measured:
    its fixed 8 x model of a 28 MHz hook passes builds the emulator shows about 19 % slow (worst_pace gates on the worse of the
    two). Writes FOLDER/pace/emulator.json {ratio, why}; never fails (a report). A figure is
    kept for the same build, original, start keys, held keys and pass address (seen: new start keys kept the old figure).
    original: the notes' `Pace original` line (pace_original()). play: (snapshot, plain build, sprite build) that stand in play already
    (`- Play state:`), measured in place of the finished files; the figure is still held to FOLDER/out's build.
    meter: the pace meter's main (tests pass a fake)."""
    path = os.path.join(rundir, EMU_JSON)

    irqs = []                                    # the frame interrupts of every pair of runs made

    def put(ratio, why, **extra):
        if irqs:
            extra = dict(extra, irq=irqs, irq_build=_md5(os.path.join(rundir, 'out', sprites[0])))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(dict(extra, ratio=ratio, why=why), f, indent=1)
        print('Pace (emulator): %s' % ('ratio %.4f (original / build time, the whole run)%s' % (ratio, ''.join(
            '; %s third %.4f' % t for t in sorted((extra.get('thirds') or {}).items()))) if ratio is not None
                                       else 'not measured: ' + why))
        return 0
    sprites = sorted(f for f in os.listdir(os.path.join(rundir, 'out')) if f.endswith('_sprites.nex')) \
        if os.path.isdir(os.path.join(rundir, 'out')) else []
    if not sprites:
        return put(None, 'no sprite build (*_sprites.nex) in FOLDER/out')
    try:
        prof = emu_profile(start, keys, at, state, constant)
    except ValueError as e:
        return put(None, 'Pace start / Pace keys / Pace pass / Pace state: %s' % e)
    orig, built = str(snapshot), os.path.join(rundir, 'out', sprites[0])
    if play:
        if not all(os.path.isfile(f) for f in play):
            return put(None, play[0])
        if constant:
            return put(None, '`Pace constant` changes the start\'s memory, which a `Play state` replaces: use `Pace state` alone')
        snapshot, orig, built = play
        recording, original = '', ''
    if original:
        orig, why = pace_original(os.path.join(rundir, 'out'), '- %s: %s' % (PACE_ORIGINAL, original), snapshot, start, at)
        if why:
            return put(None, why)
        print('Pace (emulator): the original is %s (`- %s:`)' % (os.path.basename(orig), PACE_ORIGINAL))
    key = {'version': EMU_VERSION, 'build_md5': _md5(os.path.join(rundir, 'out', sprites[0])), 'original_md5': _md5(orig),
           'inputs': json.loads(json.dumps(prof))}
    if play:
        key['in_play'] = _md5(built)
    if recording:
        from nexclash import recorded
        key['recording'] = [_md5(str(recording)), recorded.VERSION]     # the route is read from it
    try:                                         # measured before with the same key: kept (a run that gave no ratio never is)
        old = json.load(open(path, encoding='utf-8'))
        if old.get('ratio') is not None and all(old.get(k) == v for k, v in key.items()):
            print('Pace (emulator): ratio %.4f, measured before on this build with these keys and pass (FOLDER/pace/emulator.json)' % old['ratio'])
            return 0
    except (OSError, ValueError, AttributeError):
        pass
    if meter is None:
        if emu_missing():
            return put(None, emu_missing())
        from nexclash import pace as meter_mod
        meter = meter_mod.main
    out = os.path.join(rundir, 'pace', 'emulator')

    def run(prof, out):                          # -> (the meter's result or None, why, stop: it never ran)
        os.makedirs(out, exist_ok=True)
        with open(os.path.join(out, 'profile.json'), 'w', encoding='utf-8') as f:
            json.dump(prof, f, indent=1)
        for f in EMU_LEFT:                       # an earlier build's files must not answer for this one
            if os.path.exists(os.path.join(out, f)):
                os.remove(os.path.join(out, f))
        try:
            meter([built, '--original', orig, '--profile', os.path.join(out, 'profile.json'),
                   '-o', out])
        except (SystemExit, OSError) as e:       # the wait for the emulator lock ran out, no emulator or card, it could not start
            return None, '%s: %s' % (EMU_NOT_STARTED, str(e)[:300]), True
        except Exception as e:                   # noqa: BLE001 - a report, never a stop
            return None, 'the emulator meter did not run: %s' % str(e)[:200], True
        res = None
        if os.path.isfile(os.path.join(out, 'pace.json')):   # else no probe was found: RESULT.txt says so
            got = json.load(open(os.path.join(out, 'pace.json'), encoding='utf-8'))
            res = got.get('result')
            irqs.extend([got['irq']] if got.get('irq') else [])
            if res is None and emu_never_ran(out):
                return None, '%s: %s (FOLDER/pace/emulator)' % (EMU_NOT_STARTED, emu_never_ran(out)), True
        why = None
        if emu_ratio(res) is None:
            try:
                why = [l for l in open(os.path.join(out, 'RESULT.txt'), encoding='utf-8') if 'not measured' in l][-1].strip()
            except (OSError, IndexError):
                why = 'no result'
            why = 'the emulator meter: %s (FOLDER/pace/emulator)' % why[:200]
        return res, why, False

    res, why, stop = run(prof, out)
    if stop:
        return put(None, why)
    if emu_ratio(res) is None and not original:
        why = (why or 'no result') + pace_original_hint(snapshot, start, at)
    used, played, way, pres = 'random keys', None, None, None
    if recording:
        pprof, way = route_profile(prof, str(recording), start, at, state)
        if pprof is None:
            used = 'random keys (the recording gives no route: %s)' % way
        else:
            pres, pwhy, _ = run(pprof, os.path.join(out, 'recorded'))
            if emu_ratio(pres) is None:
                used = 'random keys (the recording\'s route gave no figure: %s)' % (pwhy or '').replace('the emulator meter: ', '')
            else:
                played = dict(emu_phases(pres), result=pres)
    best, thirds = emu_choose(dict(emu_phases(res), result=res), played)
    said = {}
    if played:
        said = {'random': emu_ratio(res), 'recorded': emu_ratio(pres), 'followed': pres.get('followed'),
                'busy_random': (res or {}).get('busy'), 'busy_recorded': pres.get('busy')}
        used = ('the recording\'s keys, updates 1-%d (the recording\'s frames %d-%d), random keys %s, the recording\'s %.4f: the '
                'lower counts, the %s' % (pres.get('followed'), way['frames'][0], way['frames'][1],
                                          'not measured' if said['random'] is None else '%.4f' % said['random'],
                                          said['recorded'], 'random keys\'' if best == 'random' else 'recording\'s'))
        if best == 'recorded':
            res = pres
    if (res or {}).get('copies'):
        used += '; from copies of both files, %s' % res['copies']['words']
    print('Pace (emulator) keys: %s' % used)
    ratio = emu_ratio(res)
    if ratio is None:
        return put(None, why or 'no result')
    return put(ratio, None, thirds=thirds, drift=emu_drift(res), build=sprites[0], original=os.path.basename(orig),
               keys_used=used, figures=said, **key)


EMU_UNSET = 'no emulator: set'
EMU_NOT_STARTED = 'the emulator meter did not start'     # as EMU_UNSET: refused, never a counted attempt (tools/runner.py)
EMU_LEFT = ('pace.json', 'RESULT.txt', os.path.join('original', 'run.log'), os.path.join('build', 'run.log'))


def emu_never_ran(out):
    """Why a meter run says nothing about the build, or None. The meter's script logs a CNT line every 50 frames, whatever the
    program does: none from the original = the emulator never ran it; no log at all for the build = it was not started. A build
    that started and hangs or never reaches the pass is a result."""
    from nexclash import jnext as J
    log = lambda tag: os.path.join(out, tag, 'run.log')
    if not os.path.isfile(log('original')) or not J.records(log('original'), ('CNT', 'U')):
        return 'the emulator ended before the original ran'
    return None if os.path.isfile(log('build')) else 'the emulator left no log of the build\'s run'


def emu_missing():
    """None when the emulator meter can run (NEXCLASH_JNEXT or jnext on PATH, and NEXCLASH_JNEXT_CARD naming a file), else
    the line that says which is unset (`check` refuses to count an attempt on it: tools/runner.py)."""
    import shutil
    miss = [n for n, ok in (('NEXCLASH_JNEXT (or jnext on PATH)', os.environ.get('NEXCLASH_JNEXT') or shutil.which('jnext')),
                            ('NEXCLASH_JNEXT_CARD (a NextZXOS card image)', os.path.isfile(os.environ.get('NEXCLASH_JNEXT_CARD') or '')))
            if not ok]
    return ('%s %s (docs/CHECKS.md), then run again' % (EMU_UNSET, ' and '.join(miss))) if miss else None


REACH_UPDATES = 150          # precheck: passes of the `Pace pass` the short emulator run asks for (it stops there)
REACH_FRAMES = 3000          # ... at most this many frames after the start keys
REACH_LEAST = 0.5            # the build's passes against the original's below this: it stalls in the emulator


def jnext_reach(snapshot, nex, start='', keys=None, at='', out='.', updates=REACH_UPDATES, frames=REACH_FRAMES, meter=None):
    """precheck: a short emulator meter run (headless JNext, nexclash.pace) of the original and one build with the notes'
    `Pace start` / `Pace keys`, keyed to the `Pace pass`. Did play start, and how many passes went by on each side?
    -> {'original': {passes, first, before_start}, 'build': {...}, 'ratio', 'problems': [...], 'warnings': [...]}.
    first: the frame of the first pass (from the program's start); before_start: passes before the last start key ends
    (a pass that runs on the title too). meter: the pace meter's main (tests pass a fake). Raises ValueError on bad keys."""
    from nexclash import jnext as J, pace as P
    prof = emu_profile(start, keys, at)
    got = {'problems': [], 'warnings': [], 'ratio': None}
    if not prof.get('probe'):
        got['problems'].append('no `Pace pass`: the reach probe counts passes of it')
        return got
    last = max([f + d for f, _, d in prof['start']] or [0])
    os.makedirs(out, exist_ok=True)
    pj = os.path.join(out, 'profile.json')
    with open(pj, 'w', encoding='utf-8') as f:
        json.dump(prof, f, indent=1)
    (meter or P.main)([str(nex), '--original', str(snapshot), '--profile', pj, '-o', out, '--updates', str(updates),
                       '--max-frames', str(prof.get('play_from', last) + frames)])
    for tag, prog in (('original', snapshot), ('build', nex)):
        try:
            us, cnt = P.load(os.path.join(out, tag))
        except OSError:
            us, cnt = [], []
        early = P.early(cnt)
        off = J.start_frame(str(prog))
        got[tag] = {'passes': len(us), 'first': us[0]['F'] - off if us else None,
                    'before_start': early + sum(1 for r in us if r['F'] - off < last)}
    try:
        got['ratio'] = emu_ratio(json.load(open(os.path.join(out, 'pace.json'), encoding='utf-8')).get('result'))
    except (OSError, ValueError, AttributeError):
        pass
    o, b = got['original'], got['build']
    if not o['passes']:
        got['problems'].append('the original never ran 0x%04X in JNext (%d frames after the start keys): the start keys do not reach '
                               'play there; fix `- Pace start:`' % (J.num(prof['probe']), frames) + pace_original_hint(snapshot, start, at))
    if not b['passes']:
        got['problems'].append('%s never ran 0x%04X in JNext: it does not reach play on the emulator' % (os.path.basename(str(nex)),
                                                                                                       J.num(prof['probe'])))
    elif o['passes'] and b['passes'] < REACH_LEAST * o['passes']:
        got['problems'].append('%s ran 0x%04X %d times against the original\'s %d in JNext: it stalls on the emulator'
                               % (os.path.basename(str(nex)), J.num(prof['probe']), b['passes'], o['passes']))
    if o['before_start'] and last:
        got['warnings'].append('0x%04X already runs before the last start key (%d passes before frame %d): the meter counts title '
                               'passes too; a pass that runs only in play measures play' % (J.num(prof['probe']), o['before_start'], last))
    return got


def _md5(path):
    try:
        return hashlib.md5(open(path, 'rb').read()).hexdigest()
    except OSError:
        return None


def emu_read(rundir):
    """-> (ratio or None, why) from FOLDER/pace/emulator.json; a figure of another build than FOLDER/out's is none."""
    try:
        d = json.load(open(os.path.join(rundir, EMU_JSON), encoding='utf-8'))
        now = [_md5(f) for f in sorted(glob.glob(os.path.join(rundir, 'out', '*_sprites.nex')))[:1]]
        if d.get('ratio') is not None and now and d.get('build_md5') not in (None, now[0]):
            return None, 'the emulator meter measured another build'
        return (None if d.get('ratio') is None else float(d['ratio'])), d.get('why')
    except (OSError, ValueError, TypeError):
        return None, 'the emulator pace step has not run'


def worst_pace(rundir, *sim, notes=''):
    """The pace the minimum is held to: the worse of the simulator's figure (sim; not given: FOLDER/pace/pace.json) and the
    emulator meter's, each over its WHOLE run (unrounded; one alone where the other gave none); a third the notes call slow
    (slow_thirds) counts too. -> (pace or None, its source, why none)."""
    s, (e, why) = sim[0] if sim else _pace(rundir), emu_read(rundir)
    e = min([e] + [v for _, v, word, _ in slow_thirds(rundir, notes) if word == 'slow']) if e is not None else e
    drift = emu_drifted(rundir, s)
    if drift:                                    # no measurement: the simulator's figure stands alone (none for 128K); drift_open() asks
        return s, 'simulator; emulator not measured: drifted', drift
    if s is None or e is not None and e <= s:
        return e, 'emulator', why
    return s, 'simulator' if e is None else 'simulator; emulator %.4f' % e, None


SIM_FAR = 1.20               # the simulator against the emulator on one build: 0.759 and 0.641 (The Way of the Exploding Fist)


def sim_kind(rundir):
    """Did the simulator's report say it reads this build too kindly (no HALT in the pass, hooks at 28 MHz)?"""
    try:
        return bool(json.load(open(os.path.join(rundir, 'pace', 'pace.json'), encoding='utf-8')).get('free28'))
    except (OSError, ValueError, AttributeError):
        return False


def emu_needed(pace, source, kind=False):
    """Why the simulator's figure alone does not carry a build, or None: its fixed model of a 28 MHz hook has been 18 % off, so a figure
    under PACE_MIN x SIM_FAR may stand for a build below the minimum. Needs the emulator meter. kind (sim_kind()): a pass
    without HALT whose hooks give time back at 28 MHz: any passing figure of the simulator's alone needs the meter."""
    if source != 'simulator' or pace is None or pace < PACE_MIN or pace >= PACE_MIN * SIM_FAR and not kind:
        return None
    if kind:
        return ('pace %.4f is the simulator\'s alone, and it can read this build too kindly (no HALT in its pass, hooks that wait at 28 MHz, which give '
                'time back by waiting): the emulator meter has to measure it%s' % (pace, ': ' + emu_missing() if emu_missing() else ''))
    return 'pace %.4f is the simulator\'s alone, too near the %.2f minimum for its model (%d %% off on one build): the emulator meter has to measure it%s' % (
        pace, PACE_MIN, round(100 * (SIM_FAR - 1)), ': ' + emu_missing() if emu_missing() else '')


def write_pictures(shots, out):
    """Before / after PNGs and a flip GIF per moment in out (bulk_mN_*), for the owner's later batch look."""
    from nexclash import looksbs
    os.makedirs(out, exist_ok=True)
    shown_pictures(shots, out)
    return [looksbs.write_pair(out, 'bulk_m%d' % (k + 1), s['before_pic'], s['after_pic']) for k, s in enumerate(shots)
            if s.get('after_pic') is not None]


# --- the batch report and gallery ------------------------------------------------------------------------------------
def runs_under(paths):
    """Runner folders (holding RUN.json) at or under each path, at most four levels down."""
    out = []
    for top in paths:
        top = os.path.abspath(top)
        for d, dirs, files in os.walk(top):
            dirs[:] = sorted(x for x in dirs if x not in ('.git', 'logs', 'out', 'look', 'survey', 'discover', 'reference', '__pycache__'))
            if d[len(top):].count(os.sep) > 4:
                dirs[:] = []
            if 'RUN.json' in files and d not in out:
                out.append(d)
    return out


def _journal(folder):
    rows = []
    try:
        for line in open(os.path.join(folder, 'journal.jsonl'), encoding='utf-8'):
            try:
                rows.append(json.loads(line))
            except ValueError:
                pass
    except OSError:
        pass
    return rows


def pace_pass(folder):
    """The pass address the pace report used (FOLDER/pace/pace.json `pass`), or None."""
    try:
        p = json.load(open(os.path.join(folder, 'pace', 'pace.json'), encoding='utf-8')).get('pass')
        return None if p is None else int(p)
    except (OSError, ValueError, TypeError):
        return None


def _pace(folder):
    try:
        w = json.load(open(os.path.join(folder, 'pace', 'pace.json'), encoding='utf-8')).get('worst')
        return None if w is None else float(w)
    except (OSError, ValueError, TypeError):
        return None


def game_row(folder, root, answer_ok=None):
    """One game's line of the batch report, from its runner folder (and games/<slug>.md, docs/kb/cost in root).
    answer_ok: the runner's test of a dated owner answer (approved_ok), so a template `Look:` line does not hide a look owed."""
    answer_ok = answer_ok or (lambda w: bool(re.match(r'\d{4}-\d\d-\d\d\b\W+\S', w or '')) and '<' not in (w or ''))
    run = json.load(open(os.path.join(folder, 'RUN.json'), encoding='utf-8'))
    slug, rows = run.get('game'), _journal(folder)
    last = next((r for r in reversed(rows) if r.get('command') == 'check'), {})
    if run.get('stage') == 'DONE':
        state, why = 'pass', 'every stage passed'
    elif run.get('parked'):
        state, why = 'parked', run['parked']
    elif last.get('result') in ('FAIL', 'KILLED', 'TOOLKIT FAULT', 'NOT COUNTED'):
        state, why = 'fail', last.get('line') or ''
    elif last.get('result') == 'NEEDS HUMAN':
        state, why = 'needs owner', last.get('line') or ''
    else:
        state, why = 'in progress', last.get('result') or 'not checked yet'
    try:
        notes = open(os.path.join(root, 'games', '%s.md' % slug), encoding='utf-8').read()
    except OSError:
        notes = ''
    cost = {'wall_min': round(sum(r.get('wall_s') or 0 for r in rows) / 60.0, 1),
            'tokens': sum(r.get('tokens') or 0 for r in rows) or None}
    try:
        st = json.load(open(os.path.join(root, 'docs', 'kb', 'cost', '%s.json' % slug), encoding='utf-8')).get('stages') or []
        cost.update(hours=round(sum(x.get('hours') or 0 for x in st), 1) or None, calls=sum(x.get('calls') or 0 for x in st) or None)
    except (OSError, ValueError, AttributeError):
        pass
    try:
        look = json.load(open(os.path.join(folder, 'look', 'bulk_look.json'), encoding='utf-8'))
    except (OSError, ValueError):
        look = {}
    pairs = []
    for b in sorted(f for f in os.listdir(os.path.join(folder, 'look')) if f.endswith('_before.png')) if os.path.isdir(os.path.join(folder, 'look')) else []:
        a = b[:-len('_before.png')] + '_after.png'
        pairs.append((os.path.join(folder, 'look', b), os.path.join(folder, 'look', a) if os.path.exists(os.path.join(folder, 'look', a)) else None))
    qs = os.path.join(folder, 'QUESTIONS.md')
    return {'game': slug, 'folder': folder, 'mode': run.get('mode') or 'single', 'stage': run.get('stage'), 'state': state,
            'reason': (why or '').replace('\n', ' ')[:300], 'pace': worst_pace(folder, notes=notes)[0], 'cost': cost,
            'look_owed': look_owed(notes, answer_ok), 'look': look, 'pairs': pairs,
            'questions': open(qs, encoding='utf-8').read() if os.path.exists(qs) else ''}


def _cost_text(c):
    parts = ['%s min in checks' % c['wall_min']]
    if c.get('hours'):
        parts.append('%s h recorded' % c['hours'])
    if c.get('calls'):
        parts.append('%s tool calls' % c['calls'])
    if c.get('tokens'):
        parts.append('%s tokens (user\'s numbers)' % c['tokens'])
    return ', '.join(parts)


def report_text(rows):
    n = {}
    for r in rows:
        n[r['state']] = n.get(r['state'], 0) + 1
    out = ['# Batch report', '', '%d game(s): %s. Look owed: %d.' % (len(rows), ', '.join('%d %s' % (v, k) for k, v in sorted(n.items())),
                                                                   sum(r['look_owed'] for r in rows)), '',
           '| game | mode | stage | result | reason | pace | look owed | cost |', '|---|---|---|---|---|---|---|---|']
    for r in rows:
        out.append('| %s | %s | %s | %s | %s | %s | %s | %s |' % (
            r['game'], r['mode'], r['stage'], r['state'], r['reason'].replace('|', '/'), '-' if r['pace'] is None else '%.2f' % r['pace'],
            'yes' if r['look_owed'] else 'no', _cost_text(r['cost'])))
    qs = [r for r in rows if r['questions'].strip()]
    if qs:
        out += ['', '## Open questions for the owner']
        for r in qs:
            out += ['', '### %s' % r['game'], r['questions'].strip()]
    return '\n'.join(out) + '\n'


def _src(path, base):
    try:
        return os.path.relpath(path, base).replace(os.sep, '/')
    except ValueError:                              # another drive: an absolute file URL
        return 'file:///' + os.path.abspath(path).replace(os.sep, '/')


def gallery_html(rows, base):
    out = ['<!DOCTYPE html><html><head><meta charset="utf-8"><title>Batch look</title><style>'
           'body{font-family:sans-serif;margin:1em}section{margin:1.5em 0}img{image-rendering:pixelated;width:384px;margin:2px}'
           '.parked{color:#a00}.pass{color:#060}</style></head><body><h1>Batch look</h1>'
           '<p>Before (left: the plain build, or the original) and after (right: the sprite build), the same moments and keys. '
           'Answer per game in its notes: <code>- Look: YYYY-MM-DD, pass: &lt;your words&gt;</code>, or <code>fail: &lt;your words&gt;</code>.</p>']
    for r in rows:
        out.append('<section><h2>%s</h2><p class="%s">%s at %s: %s%s</p>' % (
            html.escape(r['game']), 'pass' if r['state'] == 'pass' else 'parked', html.escape(r['state']), html.escape(str(r['stage'])),
            html.escape(r['reason']), ' (look owed)' if r['look_owed'] else ''))
        for line in r['look'].get('lines') or []:
            out.append('<p>%s</p>' % html.escape(line))
        for b, a in r['pairs']:
            out.append('<div><img src="%s" alt="before">%s</div>' % (html.escape(_src(b, base)), '<img src="%s" alt="after">' % html.escape(_src(a, base)) if a else ' (no after picture)'))
        if not r['pairs']:
            out.append('<p>no pictures</p>')
        out.append('</section>')
    return '\n'.join(out + ['</body></html>']) + '\n'


# --- self check -----------------------------------------------------------------------------------------------------
def drift_problems(at, frames=250):
    """selfcheck: capture() of a made-up game (each pass paints the attributes with its pass count) against a build that
    makes a pass every second frame. -> moments whose before and after screens differ."""
    from nexclash import pacerun
    from skoolkit.simulator import Simulator
    from skoolkit import snapshot as sk

    def game(slow):
        m = [0] * 65536
        m[0x38], m[0x39] = 0xFB, 0xC9
        loop = [0xFB, 0x76] + ([0xFB, 0x76] if slow else []) + [0xCD, 0x00, 0x90]
        m[0x8000:0x8000 + len(loop) + 2] = loop + [0x18, (-(len(loop) + 2)) & 0xFF]
        # 9000: LD A,(9100) / INC A / LD (9100),A / LD HL,5800 / LD DE,5801 / LD BC,02FF / LD (HL),A / LDIR / RET
        m[0x9000:0x9013] = [0x3A, 0x00, 0x91, 0x3C, 0x32, 0x00, 0x91, 0x21, 0x00, 0x58, 0x11, 0x01, 0x58, 0x01, 0xFF, 0x02,
                            0x77, 0xED, 0xB0]
        m[0x9013] = 0xC9
        return Simulator(m, {'PC': 0x8000, 'SP': 0xFF00}, {'im': 1, 'iff': 0})
    st = {'nr': {0x15: 1}, 'nrlog': [], 'mmu': [0xFF, 0xFF, 10, 11, 4, 5, 0, 1], 'sel': 0}
    keep = pacerun.original_sim, globals()['booted'], sk.Snapshot.__dict__['get']
    pacerun.original_sim = lambda z, **_: (game(False), None)
    globals()['booted'] = lambda nex, pc: (game(True), st, SpriteTap(None, st))
    sk.Snapshot.get = staticmethod(lambda p: type('S', (), {'pc': 0x8000, 'tstates': 0})())
    try:
        shots = capture('game.z80', None, 'game_sprites.nex', '', [], frames=frames, at=at)
    finally:
        pacerun.original_sim, globals()['booted'] = keep[0], keep[1]
        sk.Snapshot.get = keep[2]
    return [s['frame'] for s in shots if s['after_scr'] != s['before_scr']]


def offset_pair(offset, at, room=None, frames=250):
    """selfcheck: capture() of a made-up game (each frame's pass paints the attributes with its pass count) against a build that
    starts `offset` frames later (out of step, the same game); room: the build paints this attribute instead (another screen).
    -> shots."""
    from nexclash import pacerun
    from skoolkit.simulator import Simulator
    from skoolkit import snapshot as sk

    def game(late, colour=None):
        m = [0] * 65536
        m[0x38], m[0x39] = 0xFB, 0xC9
        loop = [0xFB, 0x76] * late + [0xFB, 0x76, 0xCD, 0x00, 0x90]
        m[0x8000:0x8000 + len(loop)] = loop
        m[0x8000 + len(loop):0x8000 + len(loop) + 2] = [0x18, (-7) & 0xFF]    # JR back to the last EI / HALT / CALL
        # 9000: LD A,(9100) / INC A / LD (9100),A / LD HL,5800 / LD DE,5801 / LD BC,02FF / LD (HL),A / LDIR / RET
        m[0x9000:0x9014] = [0x3A, 0x00, 0x91, 0x3C, 0x32, 0x00, 0x91, 0x21, 0x00, 0x58, 0x11, 0x01, 0x58, 0x01, 0xFF, 0x02,
                            0x77, 0xED, 0xB0, 0xC9]
        if colour is not None:                                 # NOP for INC A: the counter holds the colour
            m[0x9003], m[0x9100] = 0x00, colour
        return Simulator(m, {'PC': 0x8000, 'SP': 0xFF00}, {'im': 1, 'iff': 0})
    st = {'nr': {0x15: 1}, 'nrlog': [], 'mmu': [0xFF, 0xFF, 10, 11, 4, 5, 0, 1], 'sel': 0}
    keep = pacerun.original_sim, globals()['booted'], sk.Snapshot.__dict__['get']
    pacerun.original_sim = lambda z, **_: (game(0), None)
    globals()['booted'] = lambda nex, pc: (game(offset, room), st, SpriteTap(None, st))
    sk.Snapshot.get = staticmethod(lambda p: type('S', (), {'pc': 0x8000, 'tstates': 0})())
    try:
        return capture('game.z80', None, 'game_sprites.nex', '', [], frames=frames, at=at, controls=())
    finally:
        pacerun.original_sim, globals()['booted'] = keep[0], keep[1]
        sk.Snapshot.get = keep[2]


def timing_rooms(build_colour, controls=None, frames=200, bitmap=False):
    """selfcheck: capture() of a made-up timing-random game: each pass paints every attribute (bitmap: the top third's bitmap
    bytes, the attributes left alone) with a value the game took from its timing (here: from the interrupt phase the run
    starts at: 0x30 at +19997 T, else 0x28); the sprite build paints build_colour. -> (room_problem of the shots, the control
    phase of each moment, the scenery share of each moment)."""
    from nexclash import pacerun
    from skoolkit.simulator import Simulator
    from skoolkit import snapshot as sk

    def game(colour):
        m = [0] * 65536
        m[0x38], m[0x39] = 0xFB, 0xC9
        m[0x8000:0x8007] = [0xFB, 0x76, 0xCD, 0x00, 0x90, 0x18, 0xF9]
        # 9000: LD A,(9100) / LD HL,5800 / LD DE,5801 / LD BC,02FF / LD (HL),A / LDIR / RET (bitmap: 4000, 4001, 07FF)
        m[0x9000:0x9010] = [0x3A, 0x00, 0x91, 0x21, 0x00, 0x58, 0x11, 0x01, 0x58, 0x01, 0xFF, 0x02, 0x77, 0xED, 0xB0, 0xC9]
        if bitmap:
            m[0x9005], m[0x9008], m[0x900B] = 0x40, 0x40, 0x07
            m[0x5800:0x5B00] = [0x07] * 768                    # an ink that shows: black on black is no picture (_cell_seen())
        m[0x9100] = colour
        return Simulator(m, {'PC': 0x8000, 'SP': 0xFF00}, {'im': 1, 'iff': 0})
    st = {'nr': {0x15: 1}, 'nrlog': [], 'mmu': [0xFF, 0xFF, 10, 11, 4, 5, 0, 1], 'sel': 0}
    keep = pacerun.original_sim, pacerun.run, globals()['booted'], sk.Snapshot.__dict__['get']
    real_run = pacerun.run

    def run(sim, *a, **k):                       # the original's colour follows the phase it starts at
        if getattr(sim, 'timed', False):
            sim.memory[0x9100] = 0x30 if k.get('phase') == 19997 else 0x28
        return real_run(sim, *a, **k)

    def original(z, **_):
        sim = game(0x28)
        sim.timed = True
        return sim, None
    pacerun.original_sim, pacerun.run = original, run
    globals()['booted'] = lambda nex, pc: (game(build_colour), st, SpriteTap(None, st))
    sk.Snapshot.get = staticmethod(lambda p: type('S', (), {'pc': 0x8000, 'tstates': 0})())
    try:
        shots = capture('game.z80', None, 'game_sprites.nex', '', [], frames=frames, at=0x9000, controls=controls)
    finally:
        pacerun.original_sim, pacerun.run, globals()['booted'] = keep[0], keep[1], keep[2]
        sk.Snapshot.get = keep[3]
    return (room_problem([(s['frame'], s['before_scr'], s['after_scr']) for s in shots]), [s['control_phase'] for s in shots],
            [scenery_share(s['before_scr'], s['after_scr'], s['layer']) for s in shots])


def flow_behind(build_start, frames=200):
    """selfcheck: capture() of a made-up game whose every pass steps a counter (from 0x10) and paints the top third's bitmap
    bytes with it, the attributes left alone; the sprite build's counter starts at build_start (0x0F: a step behind, as hooks
    that shift the game's flow). No control phases. -> the scenery share of each moment."""
    from nexclash import pacerun
    from skoolkit.simulator import Simulator
    from skoolkit import snapshot as sk

    def game(start):
        m = [0] * 65536
        m[0x38], m[0x39] = 0xFB, 0xC9
        m[0x8000:0x8007] = [0xFB, 0x76, 0xCD, 0x00, 0x90, 0x18, 0xF9]
        # 9000: LD A,(9100) / INC A / LD (9100),A / LD HL,4000 / LD DE,4001 / LD BC,07FF / LD (HL),A / LDIR / RET
        m[0x9000:0x9014] = [0x3A, 0x00, 0x91, 0x3C, 0x32, 0x00, 0x91, 0x21, 0x00, 0x40, 0x11, 0x01, 0x40, 0x01, 0xFF, 0x07,
                            0x77, 0xED, 0xB0, 0xC9]
        m[0x9100] = start
        m[0x5800:0x5B00] = [0x07] * 768                        # an ink that shows
        return Simulator(m, {'PC': 0x8000, 'SP': 0xFF00}, {'im': 1, 'iff': 0})
    st = {'nr': {0x15: 1}, 'nrlog': [], 'mmu': [0xFF, 0xFF, 10, 11, 4, 5, 0, 1], 'sel': 0}
    keep = pacerun.original_sim, globals()['booted'], sk.Snapshot.__dict__['get']
    pacerun.original_sim = lambda z, **_: (game(0x10), None)
    globals()['booted'] = lambda nex, pc: (game(build_start), st, SpriteTap(None, st))
    sk.Snapshot.get = staticmethod(lambda p: type('S', (), {'pc': 0x8000, 'tstates': 0})())
    try:
        shots = capture('game.z80', None, 'game_sprites.nex', '', [], frames=frames, at=0x9000, controls=())
    finally:
        pacerun.original_sim, globals()['booted'] = keep[0], keep[1]
        sk.Snapshot.get = keep[2]
    return [scenery_share(s['before_scr'], s['after_scr'], s['layer']) for s in shots]


def title_again(restart=RESTART, frames=600, colour=0x30, controls=(), fall=0, left=False):
    """selfcheck: capture() of a made-up game that plays 60 passes after SPACE, then shows its title (another colour) and waits
    for SPACE again; the sprite build plays in `colour`. fall: instead, after each 60 passes the screen of play stands for that
    many frames with no pass, and SPACE pressed then ends the game for a demo (the start key is the quit key). -> shots."""
    from nexclash import pacerun
    from skoolkit.simulator import Simulator
    from skoolkit import snapshot as sk

    def game(colour=0x30):
        m = [0] * 65536
        m[0x38], m[0x39] = 0xFB, 0xC9
        # 8000: EI / title: LD A,28 / CALL 9002 / wait: HALT / LD A,7F / IN A,(FE) / RRA / JR C,wait / LD B,60
        # play: HALT / PUSH BC / CALL 9000 / POP BC / DJNZ play / JR title
        m[0x8000:0x801A] = [0xFB, 0x3E, 0x28, 0xCD, 0x02, 0x90, 0x76, 0x3E, 0x7F, 0xDB, 0xFE, 0x1F, 0x38, 0xF8, 0x06, 60,
                            0x76, 0xC5, 0xCD, 0x00, 0x90, 0xC1, 0x10, 0xF8, 0x18, 0xE7]
        # 9000: LD A,30 / 9002: LD HL,5800 / LD DE,5801 / LD BC,02FF / LD (HL),A / LDIR / RET
        m[0x9000:0x9010] = [0x3E, colour, 0x21, 0x00, 0x58, 0x11, 0x01, 0x58, 0x01, 0xFF, 0x02, 0x77, 0xED, 0xB0, 0xC9]
        if fall:            # JP 8100: LD B,fall / f: HALT / LD A,7F / IN A,(FE) / RRA / JP NC,demo / DJNZ f / LD B,60 / JP play
            m[0x8018:0x801B] = [0xC3, 0x00, 0x81]
            m[0x8100:0x8112] = [0x06, fall, 0x76, 0x3E, 0x7F, 0xDB, 0xFE, 0x1F, 0xD2, 0x00, 0x82, 0x10, 0xF5, 0x06, 60,
                                0xC3, 0x10, 0x80]
            m[0x8200:0x8208] = [0x3E, 0x10, 0xCD, 0x02, 0x90, 0x76, 0x18, 0xFD]     # demo: another screen, for good
        return Simulator(m, {'PC': 0x8000, 'SP': 0xFF00}, {'im': 1, 'iff': 0})
    st = {'nr': {0x15: 1}, 'nrlog': [], 'mmu': [0xFF, 0xFF, 10, 11, 4, 5, 0, 1], 'sel': 0}
    keep = pacerun.original_sim, globals()['booted'], sk.Snapshot.__dict__['get']
    pacerun.original_sim = lambda z, **_: (game(), None)

    def tapped():                                    # left: a sprite on show over blank paper, all the time
        tap = SpriteTap(None, st)
        if left:
            tap.pat[:256], tap.sent, tap.attr[0] = b'\xFF' * 256, {0, 1}, [100, 100, 0, 0x80, 0]
        return tap
    globals()['booted'] = lambda nex, pc: (game(colour), st, tapped())
    sk.Snapshot.get = staticmethod(lambda p: type('S', (), {'pc': 0x8000, 'tstates': 0})())
    try:
        return capture('game.z80', None, 'game_sprites.nex', 'SPACE', [], frames=frames, at=0x9000, controls=controls, restart=restart)
    finally:
        pacerun.original_sim, globals()['booted'] = keep[0], keep[1]
        sk.Snapshot.get = keep[2]


def held_menu(start='20-300:1', frames=400, at=0x9000):
    """selfcheck: capture() of a made-up game whose menu needs 1 held for 100 frames in a row (a release starts the count
    again); then each pass paints the attributes with its pass count. -> shots."""
    from nexclash import pacerun
    from skoolkit.simulator import Simulator
    from skoolkit import snapshot as sk

    def game():
        m = [0] * 65536
        m[0x38], m[0x39] = 0xFB, 0xC9
        # 8000: EI / LD A,28 / CALL 9007 / LD C,100 / wait: HALT / LD A,F7 / IN A,(FE) / RRA / JR C,reset / DEC C / JR NZ,wait
        # play: HALT / CALL 9000 / JR play / reset: LD C,100 / JR wait
        m[0x8000:0x801D] = [0xFB, 0x3E, 0x28, 0xCD, 0x07, 0x90, 0x0E, 100, 0x76, 0x3E, 0xF7, 0xDB, 0xFE, 0x1F, 0x38, 0x09, 0x0D,
                            0x20, 0xF5, 0x76, 0xCD, 0x00, 0x90, 0x18, 0xFA, 0x0E, 100, 0x18, 0xEB]
        # 9000: LD A,(9100) / INC A / LD (9100),A / 9007: LD HL,5800 / LD DE,5801 / LD BC,02FF / LD (HL),A / LDIR / RET
        m[0x9000:0x9014] = [0x3A, 0x00, 0x91, 0x3C, 0x32, 0x00, 0x91, 0x21, 0x00, 0x58, 0x11, 0x01, 0x58, 0x01, 0xFF, 0x02,
                            0x77, 0xED, 0xB0, 0xC9]
        return Simulator(m, {'PC': 0x8000, 'SP': 0xFF00}, {'im': 1, 'iff': 0})
    st = {'nr': {0x15: 1}, 'nrlog': [], 'mmu': [0xFF, 0xFF, 10, 11, 4, 5, 0, 1], 'sel': 0}
    keep = pacerun.original_sim, globals()['booted'], sk.Snapshot.__dict__['get']
    pacerun.original_sim = lambda z, **_: (game(), None)
    globals()['booted'] = lambda nex, pc: (game(), st, SpriteTap(None, st))
    sk.Snapshot.get = staticmethod(lambda p: type('S', (), {'pc': 0x8000, 'tstates': 0})())
    try:
        return capture('game.z80', None, 'game_sprites.nex', start, [], frames=frames, at=at, controls=(), restart=0)
    finally:
        pacerun.original_sim, globals()['booted'] = keep[0], keep[1]
        sk.Snapshot.get = keep[2]


def keyed_game(late=0, follows=None, frames=900):
    """selfcheck: capture() of a made-up game that waits for SPACE and then makes a pass a frame: a pass with P down steps a counter, and every pass paints
    the attributes with it. The sprite build begins play `late` frames later. follows: along a person's recording (P down in every other 24 passes) whose
    screens are this game's for that many passes, then another's. -> shots."""
    from nexclash import pacerun
    from skoolkit.simulator import Simulator
    from skoolkit import snapshot as sk

    def game(wait):
        m = [0] * 65536
        m[0x38], m[0x39] = 0xFB, 0xC9
        # 8000: EI / wait: HALT / LD A,7F / IN A,(FE) / RRA / JR C,wait / LD B,wait + 1 / w: HALT / DJNZ w / loop: HALT / CALL 9000 / JR loop
        m[0x8000:0x8014] = [0xFB, 0x76, 0x3E, 0x7F, 0xDB, 0xFE, 0x1F, 0x38, 0xF8, 0x06, wait + 1, 0x76, 0x10, 0xFD, 0x76, 0xCD, 0x00, 0x90, 0x18, 0xFA]
        # 9000: LD A,DF / IN A,(FE) / RRA / LD A,(9100) / JR C,paint / INC A / LD (9100),A / paint: LD HL,5800 / LD DE,5801 / LD BC,02FF / LD (HL),A / LDIR / RET
        m[0x9000:0x901B] = [0x3E, 0xDF, 0xDB, 0xFE, 0x1F, 0x3A, 0x00, 0x91, 0x38, 0x04, 0x3C, 0x32, 0x00, 0x91, 0x21, 0x00, 0x58, 0x11, 0x01, 0x58,
                            0x01, 0xFF, 0x02, 0x77, 0xED, 0xB0, 0xC9]
        return Simulator(m, {'PC': 0x8000, 'SP': 0xFF00}, {'im': 1, 'iff': 0})
    st = {'nr': {0x15: 1}, 'nrlog': [], 'mmu': [0xFF, 0xFF, 10, 11, 4, 5, 0, 1], 'sel': 0}
    steps = [sum(j % 48 < 24 for j in range(i + 1)) & 0xFF for i in range(frames)]
    way = dict(holds=[[i, ['P'], 24] for i in range(0, frames, 48)], screen=['0x5800'], frames=(10, 10 + frames), start='5-9:SPACE',
               want=[[v if follows is None or i < follows else v ^ 0x80] for i, v in enumerate(steps)])
    keep = pacerun.original_sim, globals()['booted'], globals()['look_route'], globals()['add_recorded'], sk.Snapshot.__dict__['get']
    pacerun.original_sim = lambda z, **_: (game(0), None)
    globals().update(booted=lambda nex, pc: (game(late), st, SpriteTap(None, st)), look_route=lambda *a: (way, None), add_recorded=lambda shots, *a: shots)
    sk.Snapshot.get = staticmethod(lambda p: type('S', (), {'pc': 0x8000, 'tstates': 0})())
    try:
        return capture('game.z80', None, 'game_sprites.nex', '5-9:SPACE', ['O', 'P'], frames=frames, at=0x9000, controls=(), restart=0,
                       recording=follows and 'player.rzx')
    finally:
        pacerun.original_sim = keep[0]
        globals().update(booted=keep[1], look_route=keep[2], add_recorded=keep[3])
        sk.Snapshot.get = keep[4]


def _content_cases(want):
    """selfcheck: what a look stands on, and how it says what was not judged"""
    blank = bytes(6144) + bytes([0x07]) * 768
    from nexclash import looksbs

    def shot(f, *at):
        """Striped 16 x 16 figures at the places `at`, which the original shows alike"""
        scr, lay = bytearray(blank), SpriteLayer(Layer())
        for n, (x0, y0) in enumerate(at):
            lay.box[n] = (x0, y0, 16, 16)
            for x, y in ((x0 + i, y0 + j) for i in range(16) for j in range(16)):
                lay[x, y] = (255, 255, 255) if (x + n) % 2 else (0, 0, 0)
                lay.who.setdefault((x, y), []).append(n)
                if any(lay[x, y]):
                    scr[((y & 0xC0) << 5) | ((y & 7) << 8) | ((y & 0x38) << 2) | (x >> 3)] |= 0x80 >> (x & 7)
        return {'frame': f, 'after_frame': f, 'before_scr': bytes(scr), 'after_scr': blank, 'layer': lay, 'comparable': True,
                'after_pic': looksbs.draw_layer(looksbs.ula_picture(blank), lay), 'before_pic': looksbs.ula_picture(bytes(scr))}
    one = [(40, 40)]
    same = [shot(300 * k, *one) for k in (1, 2, 3, 4)]
    map_ = [shot(300, *one)] + [shot(f, ) for f in (1028, 1029, 1030)]
    four = [shot(300 * k, (40 * k, 40)) for k in (1, 2, 3, 4)]
    want([repeats(x) for x in (same, map_, four)] == [([1, 2, 3], 1), ([2, 3], 1), ([], 4)], 'the pictures of a look: %r' % [repeats(x) for x in (same, map_, four)])
    line = '- %s: the whole game is one still board with one hand\n' % PICTURES_LINE
    want(few_pictures(same, '') and 'only 1 different picture ' in few_pictures(map_, '') and not few_pictures(four, '') and not few_pictures(same, line)
         and few_pictures(same, '- %s: none\n' % PICTURES_LINE), 'a look on one picture was not asked about: %r' % few_pictures(same, ''))
    open_ = judge_items(four, 1.0, {})[0]
    words = passed_words(open_), checklist_text(open_), agent_look_line('2027-01-02', open_, 4, 'pace 1.00')
    want('NOT JUDGED: d' in words[0] and 'd NOT JUDGED: which figure' in words[1] and 'a-h passed' not in words[2] and 'd not judged: which figure' in words[2]
         and passed_words(Items((k, []) for k, _ in LOOK_ITEMS)) == 'checklist a-h passed (a, b, c, d, e, f, g, h)', 'an item nobody judged was called a pass: %r' % (words,))
    # the start keys that stand before play, and the part of a recording the run follows
    want([p[:2] for p in before_play('5-9:SPACE; 40-44:ENTER; 200-205:P', list(range(60, 400)))] == [(5, 9), (40, 44)]
         and len(before_play('5-9:SPACE; 40-44:ENTER', [])) == len(before_play('5-9:SPACE; 40-44:ENTER', list(range(1, 400)))) == 2, 'the start keys that stand before play')
    got = [(s[0]['keys'], [x['frame'] for x in s]) for s in (keyed_game(40, 900), keyed_game(40, 400), keyed_game(40, 100))]
    want(got[0][0] == 'the player\'s, along the recording' and got[1][0].startswith('the player\'s, along the recording, the 39') and max(got[1][1]) < 420
         and 'leaves the recording 9' in got[2][0], 'the player\'s route, whole, in part, too short: %r' % got)


def late_colour(late, early=50, frames=200):
    """selfcheck: capture() of a made-up game that turns the whole screen magenta at pass `late` (the original) or `early` (the
    sprite build: it reaches that screen sooner). -> shots."""
    from nexclash import pacerun
    from skoolkit.simulator import Simulator
    from skoolkit import snapshot as sk

    def game(n):
        m = [0] * 65536
        m[0x38], m[0x39] = 0xFB, 0xC9
        m[0x8000:0x8006] = [0xFB, 0x76, 0xCD, 0x00, 0x90, 0x18]            # EI / loop: HALT / CALL 9000 / JR loop
        m[0x8006] = 0xFA
        # 9000: LD HL,(9100) / INC HL / LD (9100),HL / LD DE,n / OR A / SBC HL,DE / LD A,38 / JR C,paint / LD A,18
        # paint: LD HL,5800 / LD DE,5801 / LD BC,02FF / LD (HL),A / LDIR / RET
        m[0x9000:0x9021] = [0x2A, 0x00, 0x91, 0x23, 0x22, 0x00, 0x91, 0x11, n & 255, n >> 8, 0xB7, 0xED, 0x52, 0x3E, 0x38, 0x38,
                            0x02, 0x3E, 0x18, 0x21, 0x00, 0x58, 0x11, 0x01, 0x58, 0x01, 0xFF, 0x02, 0x77, 0xED, 0xB0, 0xC9, 0x00]
        return Simulator(m, {'PC': 0x8000, 'SP': 0xFF00}, {'im': 1, 'iff': 0})
    st = {'nr': {0x15: 1}, 'nrlog': [], 'mmu': [0xFF, 0xFF, 10, 11, 4, 5, 0, 1], 'sel': 0}
    keep = pacerun.original_sim, globals()['booted'], sk.Snapshot.__dict__['get']
    pacerun.original_sim = lambda z, **_: (game(late), None)
    globals()['booted'] = lambda nex, pc: (game(early), st, SpriteTap(None, st))
    sk.Snapshot.get = staticmethod(lambda p: type('S', (), {'pc': 0x8000, 'tstates': 0})())
    try:
        return capture('game.z80', None, 'game_sprites.nex', '', [], frames=frames, at=0x9000, controls=(), restart=0)
    finally:
        pacerun.original_sim, globals()['booted'] = keep[0], keep[1]
        sk.Snapshot.get = keep[2]


def _recorded_check(never, mag, fl):
    """selfcheck: a colour the look's run never shows, in a made-up recording: on the title alone (still a fault), in play (none)."""
    bad = []

    def replay(title, late):
        def trace(path, pcs, on_pc, stop=None, rom=None, on_frame_end=None):
            for f in range(1, 1001):
                m = [0] * 65536
                m[0x5800:0x5B00] = [0x18 if f < 100 and title or f >= late else 0x38] * 768
                sim = type('S', (), {'memory': m})()
                if f >= 100:
                    on_pc(0x9000, sim)
                on_frame_end(sim)
            return 1000, None
        return trace

    def broken(*a, **k):
        raise ValueError('desync')
    for name, how, ok in (('title only', replay(True, 5000), False), ('in play', replay(False, 600), True), ('nowhere', replay(False, 5000), False),
                          ('unreadable', broken, False)):
        got = add_recorded([dict(s) for s in never], 'rec.rzx', '0x9000', how)
        if (mag in got[0]['run_colours']) is not ok or bool(fl(got)) is ok:
            bad.append('item f, a colour of the recording (%s): %r %r' % (name, got[0]['run_colours'], fl(got)[:1]))
    return bad


def _inked(scr, cx0, cy0, cx1, cy1):
    """A synthetic screen with every pixel of the cells (cx0..cx1, cy0..cy1) inked (selfchecks)."""
    b = bytearray(scr)
    for cy in range(cy0, cy1 + 1):
        for r in range(8):
            y = cy * 8 + r
            for cx in range(cx0, cx1 + 1):
                b[((y & 0xC0) << 5) | ((y & 7) << 8) | ((y & 0x38) << 2) | cx] = 0xFF
    return bytes(b)


def _corner_cases(want):
    """selfcheck(): corner dots on a figure's line, the original's own or the build's"""
    from nexclash import looksbs
    # a drawing with a black edge of its own, corner dots too, over scenery: the original blanks it at the same dots; the same
    # corners where the original leaves the scenery were added by the build; elsewhere in the original: known from the first moment, not judged
    body_ = {(x_, y_) for x_ in range(100, 116) for y_ in range(100, 124) if (y_ - 100) // 4 % 2 == 0 or 104 <= x_ < 112}      # bands: 12 corners
    ring_ = {(x_ + i, y_ + j) for x_, y_ in body_ for i in (-1, 0, 1) for j in (-1, 0, 1)} - body_
    lay_ = Layer({**{q_: (205, 205, 205) for q_ in body_}, **{q_: (0, 0, 0) for q_ in ring_}})
    def scene(fig_, gone_, dx_=0):
        s_ = bytearray(bytes(6144) + bytes([0x06]) * 768)
        for x_ in range(256):
            for y_ in range(192):
                q_ = (x_ - dx_, y_)
                if q_ in fig_ or q_ not in gone_ and x_ % 16:
                    s_[((y_ & 0xC0) << 5) | ((y_ & 7) << 8) | ((y_ & 0x38) << 2) | (x_ >> 3)] |= 0x80 >> (x_ & 7)
        return bytes(s_)
    bare_ = scene((), ())
    edge_s = lambda b_: {'frame': 300, 'before_scr': b_, 'after_scr': bare_, 'before_pic': looksbs.ula_picture(b_), 'after_pic': looksbs.ula_picture(bare_),  # noqa: E731
                         'layer': lay_, 'comparable': True}
    own_s, added_s, away_s = edge_s(scene(body_, body_ | ring_)), edge_s(scene(body_, body_)), edge_s(scene(body_, body_ | ring_, 100))
    got = [[k_ for k_, _, _ in outline_problems(lay_, x_, own_lines(o_))] for x_, o_ in ((own_s, [own_s]), (added_s, [added_s]), (away_s, [own_s, away_s]), (away_s, [away_s]))]
    want([('diagonal' in g_) for g_ in got] == [False, True, False, True], 'corner dots of the original\'s own drawing: %r' % got)
    # on a plain ground nobody can see whose the corner dots are: a fault, unless the notes say with evidence that the build adds no outline;
    # that line never excuses dots the original does not show
    plain_ = looksbs.ula_picture(bytes(6144) + bytes([0x06]) * 768)
    flat_ = bytearray(own_s['before_scr'])
    for x_ in range(256):
        for y_ in range(192):
            if (x_, y_) not in body_:
                flat_[((y_ & 0xC0) << 5) | ((y_ & 7) << 8) | ((y_ & 0x38) << 2) | (x_ >> 3)] &= ~(0x80 >> (x_ & 7)) & 255
    flat_s = {**edge_s(bytes(flat_)), 'after_scr': bytes(6144) + bytes([0x06]) * 768, 'after_pic': plain_}
    none_ = '- Figure outline: none: the game draws a line round each figure itself\n'
    got = [['diagonal' in [k_ for k_, _, _ in outline_problems(lay_, x_, own_lines([x_], says_no_outline(n_)))]
            for n_ in ('', '- Figure outline: none\n', none_)] for x_ in (flat_s, added_s)]
    want(got == [[True, True, False], [True, True, True]], 'corner dots on a plain ground, the notes naming no outline: %r' % got)
    gone_s = {**flat_s, 'before_scr': flat_s['after_scr'], 'before_pic': plain_}       # the original shows the figure at another moment only, or never
    got = [['diagonal' in [k_ for k_, _, _ in outline_problems(lay_, gone_s, own_lines(o_, says_no_outline(n_)))] for n_ in ('', none_)]
           for o_ in ([flat_s, gone_s], [added_s, gone_s])]
    want(got == [[True, False], [True, True]], 'corner dots where the original shows no such figure, the notes naming no outline: %r' % got)
    # two drawings that touch, each known by its bytes (game_masks()): the corner dots of both masks are the game's; without the lines a fault
    pics_ = [('man', 18, 26, body_, body_ | ring_, True)]
    twin_ = Layer({**{(x_ + 17, y_): (205, 0, 0) if c_ != (0, 0, 0) else c_ for (x_, y_), c_ in lay_.items()}, **lay_})
    got = [len(_game_edges(twin_, pics_) & ring_), len(_game_edges(twin_, pics_)), len(_game_edges(lay_, [('man', 18, 26, body_, None, True)]))]
    want(got[0] == len(ring_) and got[1] > len(ring_) and got[2] == 0, 'the edge dots of two drawings that touch: %r of %d' % (got, len(ring_)))
    top_ = {p_: c_ for p_, c_ in lay_.items() if p_[1] < sorted(q_[1] for q_ in lay_)[len(lay_) // 2]}           # half the drawing on sprites of its own
    got = [_edges_in(lay_, top_, q_, ring_ & top_.keys()) & ring_ for q_ in (pics_, [])]
    want(got == [ring_ & top_.keys(), set()] and not _game_edges(top_, pics_), 'the edge dots of half a drawing: %r' % [len(g_) for g_ in got])
    # behind scenery: strips of the figure show between bars that hide it; the picture is known by them. Too much hidden, or other dots beside it: not
    bars_ = [Layer({p_: c_ for p_, c_ in lay_.items() if p_[1] % 8 >= n_}) for n_ in (1, 5)]
    ring3_ = [ring_ & b_.keys() for b_ in bars_]
    got = [set().union(*(_edges_in(b_, {p_: b_[p_] for p_ in q_}, pics_, r_) for q_ in _parts(b_))) & r_ for b_, r_ in zip(bars_, ring3_)]
    want(got == [ring3_[0], set()] and ring3_[0] and ring3_[1], 'the edge dots of a figure behind bars: %r of %r' % ([len(g_) for g_ in got], [len(r_) for r_ in ring3_]))
    # a second picture, blue, lies over 4 of 10 dots of the first: the first is known only while the second is a picture of the game too
    disc_ = {(x_, y_) for x_ in range(20) for y_ in range(20)}
    rim_ = {(x_, y_) for x_ in range(-1, 21) for y_ in range(-1, 21)} - disc_
    over_ = {(x_, y_) for x_ in range(12, 26) for y_ in range(4, 24)}
    pile_ = Layer({**dict.fromkeys(rim_, (0, 0, 0)), **dict.fromkeys(disc_, (205, 0, 0)), **dict.fromkeys(over_, (0, 0, 205))})
    two_ = [('back', 0, 0, disc_, disc_ | rim_, True), ('front', 0, 0, over_, over_, True)]
    got = [_edges_in(pile_, dict(pile_), q_, {(-1, -1)}) & rim_ for q_ in (two_, two_[:1])]
    want(got == [rim_, set()], 'the edge dots of a figure behind another: %r of %d' % ([len(g_) for g_ in got], len(rim_)))
    odd_ = next(p_ for p_ in sorted(body_) if p_ in bars_[0])                 # one dot of the drawing in another colour: another figure, not known
    wrong_ = Layer({**bars_[0], odd_: (0, 0, 0)})
    got = _game_edges(wrong_, pics_, cut=True)
    want(not got and _game_edges(bars_[0], pics_, cut=True), 'a figure behind bars with a wrong dot is taken for the picture: %d' % len(got))


def _look_window_cases(want):
    """selfcheck: `- Look frames:` is read, and used only where the usual moments show the figures in different places."""
    line = '- Look frames: 300: the seed at 0x85A1 is stepped by the main loop'
    want(look_window('') == (None, None) and look_window(line) == (300, None), 'Look frames read: %r' % (look_window(line),))
    for said in ('- Look frames: 300: random game', '- Look frames: 100: the seed at 0x85A1 is stepped by the main loop',
                 '- Look frames: the seed at 0x85A1 is stepped by the main loop'):
        want(look_window(said)[0] is None and look_window(said)[1], 'a bad line counted: %s' % said)
    base = bytes(6144) + bytes([0x38]) * 768
    layer = {(x, y): (205, 0, 0) for x in range(40, 56) for y in range(40, 56)}
    there, away = _inked(base, 5, 5, 7, 7), _inked(base, 20, 15, 22, 17)
    asked = []

    def take(apart):
        def go(*a, **k):
            asked.append(k)
            return [{'before_scr': away if apart and 'frames' not in k else there, 'after_scr': there, 'layer': layer, 'keys': 'the held keys'}]
        return go
    same = paired(take(False)()[0]), paired(take(True)()[0])
    want(same == (True, False), 'the made-up moments: %r' % (same,))
    del asked[:]
    got = within(300, take(False), recording='r', colours_from='r')
    want(len(asked) == 1 and got[0]['keys'] == 'the held keys', 'moments in step were taken again')
    del asked[:]
    got = within(300, take(True), recording='r', colours_from='r')
    want(asked[1:] == [{'colours_from': 'r', 'frames': 300}] and 'first 300 frames' in got[0]['keys'], 'moments apart: %r' % (asked,))


def _shown_cases(want):
    """shown_checks(): a fault is item b's until the notes keep it; hidden figures leave item d open until the notes have a line."""
    front = dict(places=[dict(kind='bare', room=0, x=32, y=64, moments=5, share=0.4, frame=90, original=91)], unsure=None)
    rooms = dict(faults=['frame 9: late'], told=[], unsure=[], changes=1, cases=[])

    def go(notes, r=rooms, f=front, strict=True):
        items, lines = Items((k, []) for k, _ in LOOK_ITEMS), []
        shown_checks([{'seen': {True: 0, False: 0, 'got': (r, f, [])}}], notes, items, lines, strict)
        return items, ' '.join(lines)
    i, _ = go('')
    want(i['b'] and 'room_change.png' in i['b'][0] and FRONT_SCENERY in i.unsure.get('d', ''), 'a wrong room change or a hidden figure passes')
    i, _ = go('', strict=False)
    want(not i['b'] and 'frame 9: late' in i.unsure.get('b', ''), 'a warning of the room change is counted, or not said')
    i, t = go('- Room change: kept: the original fades it so\n- Front scenery: the hippo, in the water: shown whole by design\n')
    want(not i['b'] and 'd' not in i.unsure and 'kept by the notes' in t and 'scenery in front' in t, 'the notes\' two lines do not settle it')
    want(go('- Room change: kept: so\n')[0]['b'], 'a reason of one word keeps a wrong room change')
    i, t = go('', dict(rooms, faults=[], unsure=['no change of room']), dict(places=[], unsure='no sprite on show'))
    want(not i['b'] and not i.unsure and t.count('not judged') == 2, 'nothing seen is not said, or is held against the build')
    i, t = Items((k, []) for k, _ in LOOK_ITEMS), []
    shown_checks([{'frame': 1}], '', i, t)
    want(not t and not i.unsure, 'shots without the two runs are judged')


def _play_state_cases(want, folder):
    """selfcheck: a made-up 48K game whose menu never ends, with a state in play (nexclash/playstate.py): the right build passes the dry run, the
    pace and the look from there; a slower one and one whose sprite does not show fail."""
    from nexclash import pacerun, playstate as P
    folder = os.path.join(folder, 'play_state')
    os.makedirs(folder)
    z80, b, state = P.made(folder)
    order = ['plain', 'sprites', 'slow', 'blank']
    done, whole = P.put(z80, [b[k] for k in order], state, os.path.join(folder, 'state'))
    files, snap = {k: d[0] for k, d in zip(order, done)}, os.path.join(folder, 'state', 'state.z80')
    want(all(not P.proof(files[k], whole, z80, b[k]) for k in order), 'a build does not stand in the state')
    dry = lambda who, frm=files, z=snap, start='': pacerun.dry_run(z, frm[who], start, [], P.PASS, (), 400, orig=frm['plain'])[0]
    want('never ran' in str(dry('sprites', b, z80, 'SPACE')), 'the made-up game reaches play by keys')
    want(not dry('sprites'), 'from the state the right build does not play: %r' % dry('sprites'))

    quick, slow = (pacerun.report(snap, files[k], None, P.PASS, 400, '')[1] for k in ('sprites', 'slow'))
    want(quick is not None and quick >= 0.99 and slow is not None and slow < PACE_MIN, 'the pace from the state: right %r, slow %r' % (quick, slow))

    def shown(who):
        shots = capture(snap, files['plain'], files[who], '', ['O', 'P'], 200, 2, P.PASS, in_play=True)
        return [len(s['layer']) for s in shots], judge_items(shots, 1.0, {})[0]
    (dots, items), (none, wrong) = shown('sprites'), shown('blank')
    want(min(dots) > 0 and max(none) == 0, 'the sprite dots shown: right %r, blank %r' % (dots, none))
    want(not any(items.values()), 'the look faults the right build: %r' % {k: v[:1] for k, v in items.items() if v})
    want(any(wrong.values()), 'the look passes a build whose sprite is missing')


def _pace_original_cases(want, folder):
    """selfcheck: `- Pace original:` on two made-up 48K snapshots, one waiting in the ROM's tape loader and one that plays."""
    at = 0x8000                                                  # not-address: the made-up game's pass

    def z80(name, code, pc=at):
        head = bytearray(30)                                     # not-address: a .z80 header, version 1
        head[6:8], head[8:10] = pc.to_bytes(2, 'little'), (0xFF00).to_bytes(2, 'little')      # not-address: PC, SP
        ram = bytearray(0xC000)                                  # not-address: 48K of RAM
        ram[pc - 0x4000:pc - 0x4000 + len(code)] = code
        path = os.path.join(folder, name)
        open(path, 'wb').write(bytes(head) + bytes(ram))
        return path
    # LD IX,0x4000; LD DE,0x0100; LD A,0xFF; SCF; CALL 0x0556; JR $      /      JR $
    tape = z80('tape.z80', bytes((0xDD, 0x21, 0, 0x40, 0x11, 0, 1, 0x3E, 0xFF, 0x37, 0xCD, 0x56, 5, 0x18, 0xFE)), at + 0x100)   # not-address: code off the pass
    plays = z80('plays.z80', bytes((0x18, 0xFE)))                # not-address: an instruction
    out = os.path.join(folder, 'po_out')
    os.makedirs(out, exist_ok=True)
    for n in ('g_sprites.nex', 'g_sprites_nooutline.nex'):
        open(os.path.join(out, n), 'wb').write(b'x')
    line = '- Pace original: plain: the .z80 waits in the tape loader at 0x05E9'
    hex_ = '0x%04X' % at
    want(plain_builds(out) == [], 'a sprite build was taken for the plain one: %r' % plain_builds(out))
    want(pace_original(out, '', tape, '', hex_) == (tape, None), 'without the line the snapshot is the original')
    want('Pace original: plain:' in pace_original_hint(tape, '', hex_) and pace_original_hint(plays, '', hex_) == '',
         'the hint names the line only for a .z80 that waits in the tape loader')
    got = pace_original(out, line, tape, '', hex_)
    want(got[0] is None and 'there is none' in got[1], 'the tape loader and no plain build: %r' % (got,))
    open(os.path.join(out, 'g.nex'), 'wb').write(b'x')
    want(plain_builds(out) == [os.path.join(out, 'g.nex')], 'the plain build beside its sprite builds')
    want(pace_original(out, line, tape, '', hex_) == (os.path.join(out, 'g.nex'), None), 'the line with a waiting .z80 and a plain build')
    got = pace_original(out, line, plays, '', hex_)
    want(got[0] is None and 'does run 0x8000' in got[1], 'the line on a game that reaches play was honoured: %r' % (got,))
    got = pace_original(out, line, plays, '', '0x9000')          # not-address: never run, and no loader either
    want(got[0] is None and 'does not end' in got[1], 'the line on a game that is stuck elsewhere was honoured: %r' % (got,))
    # an own loader: loop: LD A,0x7F / IN A,(0xFE) / RRA / XOR C / AND 0x20 / JR Z,loop; the same without the edge test is a wait for a key
    own = z80('own.z80', bytes((0x3E, 0x7F, 0xDB, 0xFE, 0x1F, 0xA9, 0xE6, 0x20, 0x28, 0xF6, 0x18, 0xF4)), at + 0x100)      # not-address: code off the pass
    key_ = z80('key.z80', bytes((0x3E, 0x7F, 0xDB, 0xFE, 0x1F, 0x38, 0xF9, 0x18, 0xF7)), at + 0x100)                      # not-address: code off the pass
    said = '- Pace original: plain: the .z80 waits in its own tape loader at 0x8102'
    want('its own tape loader' in pace_original_hint(own, '', hex_) and pace_original_hint(key_, '', hex_) == '', 'the hint for an own loader, none for a wait for a key')
    want(pace_original(out, said, own, '', hex_) == (os.path.join(out, 'g.nex'), None), 'an own loader: %r' % (pace_original(out, said, own, '', hex_),))
    for snap, line_, words_ in ((key_, said, 'does not end'), (own, line, 'name that address'), (tape, said, 'name that address')):
        got = pace_original(out, line_, snap, '', hex_)
        want(got[0] is None and words_ in got[1], 'an own loader\'s line on another wait: %r' % (got,))
    for said in ('- Pace original: plain: tape at 0x05E9', '- Pace original: plain: the game loads its worlds from tape', '- Pace original: the sprites'):
        got = pace_original(out, said, tape, '', hex_)
        want(got[0] is None and 'reads' in got[1], 'a short or addressless line: %r' % (got,))
    # LD DE,0 / LD BC,0x0105 / CALL 0x3D13 / JR $: a game that asks TR-DOS for its disk
    disk = z80('disk.z80', bytes((0x11, 0, 0, 0x01, 5, 1, 0xCD, 0x13, 0x3D, 0x18, 0xFE)), at + 0x100)      # not-address: code off the pass
    said = '- Pace original: plain: the .z80 has no disk and asks TR-DOS for one at 0x3D13'
    want('0x3D13' in pace_original_hint(disk, '', hex_), 'the hint for a game that asks for its disk: %r' % pace_original_hint(disk, '', hex_))
    want(pace_original(out, said, disk, '', hex_) == (os.path.join(out, 'g.nex'), None), 'the plain build for a disk game: %r' % (pace_original(out, said, disk, '', hex_),))
    for snap, words_ in ((plays, 'does run'), (tape, 'never calls TR-DOS')):
        got = pace_original(out, said, snap, '', hex_)
        want(got[0] is None and words_ in got[1], 'a disk line on another game was honoured: %r' % (got,))
    got = pace_original(out, line, disk, '', hex_)
    want(got[0] is None and 'name that address' in got[1], 'a tape line on a disk game was honoured: %r' % (got,))
    open(os.path.join(out, 'g_outputs.json'), 'w', encoding='utf-8').write('{"default": "g_sprites.nex", "plain": "own.nex"}')
    open(os.path.join(out, 'own.nex'), 'wb').write(b'x')
    want(plain_builds(out) == [os.path.join(out, 'own.nex')], 'the declared plain build')


def _irq_cases(want, t):
    """emu_irq(): a planted build that loses 30 of 2,900 is a fault, one that loses 9 a warning, the notes' evidence answers it, figures of another build are none."""
    rd = os.path.join(t, 'irqrun')
    os.makedirs(os.path.join(rd, 'out'))
    os.makedirs(os.path.join(rd, 'pace'))
    nex = os.path.join(rd, 'out', 'zed_sprites.nex')
    open(nex, 'wb').write(b'irq')

    def got(lost, notes='', md5=None, more=()):
        run = lambda n: {'original': dict(frames=2900, taken=2900, gap=20.0), 'build': dict(frames=2900, taken=2900 - n, gap=39.9)}
        json.dump({'irq': [run(n) for n in (lost,) + more], 'irq_build': md5 or _md5(nex)}, open(os.path.join(rd, EMU_JSON), 'w'))
        return emu_irq(rd, notes)
    line = '- %s: 0xA000 is EI and RET only: no clock, music or wait hangs on it\n' % IRQ_KEY
    want([got(0)[0], got(30)[0], got(30, line)[0], got(30, '- %s: it does not mind at all, I am quite sure of it\n' % IRQ_KEY)[0],
          got(30, md5='0' * 32)[0], got(0, more=(30,))[0], got(9)[0]] == ['PASS', 'LOSES', 'ANSWERED', 'LOSES', None, 'LOSES', 'WARNS'],
         'interrupts: a planted loss judged wrong')
    want('hlib_r_isr' in got(30)[1] and '30 lost' in got(30)[1], 'interrupts: the fault does not say what to do: %r' % got(30)[1])


def selfcheck():
    """Pure checks on planted text and pictures. -> failures."""
    import tempfile
    bad = []

    def want(cond, what):
        if not cond:
            bad.append('bulkmode: ' + what)
    ok = lambda w: bool(re.match(r'\d{4}-\d\d-\d\d\b\W+\S', w or '')) and '<' not in (w or '')
    t = tempfile.mkdtemp(prefix='bulkmode_selfcheck_')
    p = os.path.join(t, 'answers.md')
    open(p, 'w', encoding='utf-8').write('# Standing answers\n- Standing answers: <date>, <words>\n')
    want(read_answers(p, ok)[0] is None, 'a template answers line was accepted')
    open(p, 'w', encoding='utf-8').write('- Standing answers: 2026-12-19, original, see-through, agreed\n- Effects: stay on the ULA\n'
                                         '- Pace threshold: 0.85\n')
    a, why = read_answers(p, ok)
    want(a and a['date'] == '2026-12-19' and a['pace'] == PACE_MIN and a['pace_raised_from'] == 0.85
         and a['keys'] == {'Effects': 'stay on the ULA'} and len(a['sha256']) == 64, 'answers read wrong (0.85 not raised to the '
         'minimum): %r %r' % (a, why))
    with open(p, 'a', encoding='utf-8') as f:           # the A0 keys, the controls question and what a conversion adds
        f.write("- Controls: the game's own keys\n- Conversion adds: SD save, pause menu, speed option\n")
    a2 = read_answers(p, ok)[0]
    want(a2['keys'].get('Controls') == "the game's own keys" and a2['keys'].get('Conversion adds') == 'SD save, pause menu, speed option'
         and questions('## Patch plan\n- Design asks: none\n', a2) == ([], None), 'A0 standing-answer keys read wrong: %r' % a2['keys'])
    # a route with no sprites (Defaults 1, 3, 5 all not covered) is the answers' `Conversion adds`: no park; one or two of them
    # still park, and so does the route when the answers do not have that key
    nc = lambda *ns: '## Patch plan\n- Design asks: none\n' + ''.join('- Default %d: not covered: a wireframe view, no figure\n' % n for n in ns)
    parks = [len(questions(nc(*ns), ans)[0]) for ns, ans in (((1, 3, 5), a2), ((1,), a2), ((1, 3), a2), ((1, 2, 3, 5), a2), ((1, 3, 5), a))]
    want(parks == [0, 1, 2, 1, 3], 'A1, a route with no sprites: parks %r' % parks)
    one = '## Patch plan\n- Design asks: none\n- Default %s: not covered: a wireframe view, no figure\n'
    parks = [len(questions(one % ns, ans)[0]) for ns, ans in (('1, 3, 5', a2), ('1, 3, 5', a), ('1, 3', a2))]
    want(parks == [0, 3, 2], 'A1, several defaults not covered on one line: parks %r' % parks)
    # Default 4 (one colour per figure) goes with that route too, not alone or without it; a gap known from after A1 does not
    # park, the same default with other words does
    parks = [len(questions(nc(*ns), ans, kn)[0]) for ns, ans, kn in (
        ((1, 3, 4, 5), a2, ()), ((4,), a2, ()), ((1, 3, 4), a2, ()), ((1, 3, 4, 5), a, ()), ((5,), a2, gap_lines(nc(5))),
        ((2, 5), a2, gap_lines(nc(5))), ((5,), a2, {'5: other words'}))]
    want(parks == [0, 1, 3, 4, 0, 1, 1], 'A1, Default 4 of a route with no sprites, or a gap from after A1: parks %r' % parks)
    # the pace minimum and the speed revisit flag (unrounded): 0.94 is a fix, 0.96 passes flagged, 1.00 passes unflagged
    want([speed_revisit(x) for x in (0.94, 0.96, 0.996, 1.0, 1.03, None)] == [True, True, True, False, False, False],   # unrounded
         'speed revisit judged wrong')
    flagged = put_revisit('# Zed\n\n## Patch plan\n- Chosen: none\n', revisit_line('2026-12-20', 0.96, 'simulator'))
    want(field(flagged, REVISIT).startswith('2026-12-20, pace 0.96') and put_revisit(flagged, revisit_line('2026-12-21', 0.97, 'x')).count(REVISIT) == 1
         and REVISIT not in put_revisit(flagged, None), 'the speed revisit line: %r' % flagged)
    slow = revisit_line('2026-12-20', 0.81, 'emulator')
    want('passes' not in slow and 'does not pass' in slow and 'passes the 0.96' in revisit_line('2026-12-20', 0.96, 'x')
         and 'passes' not in revisit_line('2026-12-20', 0.9599, 'x'), 'a pace under the minimum written as passing: %r' % slow)
    notes = '# Zed\n\n## Observations\n- observed: a plotter\n\n## Patch plan (STANDARD 4-5)\n- Chosen: none: x\n- Approved: <YYYY-MM-DD>, <the words>\n'
    q, why = questions(notes, a)
    want(q is None and 'Design asks' in (why or ''), 'no Design asks line passed')
    q, why = questions(notes.replace('- Chosen', '- Design asks: none\n- Chosen'), a)
    want(q == [], 'a game with nothing to ask parked: %r %r' % (q, why))
    q, _ = questions(notes.replace('- Chosen', '- Design asks: effects, colour none, outlines, see-through, items\n- Chosen'), a)
    want(q and len(q) == 1 and q[0].startswith('colour none'), 'a settled rule parked, or an ask with no standing answer did not park: %r' % q)
    bare = dict(a, keys={})                              # no standing answer at all
    q, _ = questions(notes.replace('- observed: a plotter', '- observed: a plotter and the bullets').replace('- Chosen', '- Design asks: none\n- Chosen'), bare)
    want(q and 'bullets' in q[0], 'an undeclared effect in the notes did not park: %r' % q)
    q, _ = questions(notes.replace('- observed: a plotter', '- observed: a plotter and the bullets').replace('- Chosen', '- Design asks: none\n- Chosen'), a)
    want(q == [], 'an effect the keyed standing answer (Effects) covers parked: %r' % q)
    p2 = os.path.join(t, 'answers_items.md')            # `Design asks: items`: the rule answers it, with an `- Items:` line or none
    open(p2, 'w', encoding='utf-8').write('- Standing answers: 2026-12-19, defaults\n- Items: every item a sprite\n')
    ai = read_answers(p2, ok)[0]
    q, _ = questions(notes.replace('- Chosen', '- Design asks: items\n- Chosen'), ai)
    q2, _ = questions(notes.replace('- Chosen', '- Design asks: items\n- Chosen'), bare)
    want(ai['keys'].get('Items') == 'every item a sprite' and q == [] and q2 == [],
         'the Items key read wrong: %r %r %r' % (ai['keys'], q, q2))
    for said in ('the game has no bullets', 'outline-free figures', 'without outlines or particles', 'card patch.outline-sprites',
                 '`outline`', 'a plotter. Rejected: patch.beam-chase (bullets drawn by the ULA)'):
        q, _ = questions(notes.replace('- observed: a plotter', '- observed: a plotter; ' + said).replace('- Chosen', '- Design asks: none\n- Chosen'), a)
        want(q == [], 'a negated or quoted mention parked: %r -> %r' % (said, q))
    q, _ = questions(notes.replace('- observed: a plotter', '- observed: a plotter\n- Sprite look: solid inside the outline, never '
                                   'transparent').replace('- Chosen', '- Design asks: none\n- Chosen'), a)
    want(q == [], 'a Sprite look line parked (A176): %r' % q)
    q, _ = questions(notes.replace('- observed: a plotter', '- observed: a plotter; no score but outlines round each figure').replace(
        '- Chosen', '- Design asks: none\n- Chosen'), a)
    want(q == [], 'an outline mention parked, a rule the owner settled: %r' % q)
    # the `- Figure outline:` line docs/LOOK.md asks for, and the original's own outlines described, under "Outlines: no": no park
    # (H5 fault 2026-12-21: the required line parked every bulk game that wrote it); nor with no standing answer
    no = dict(a, keys=dict(a['keys'], Outlines='no'))
    fig = notes.replace('- observed: a plotter', '- observed: a plotter; the original draws a black outline round each figure').replace(
        '- Chosen', '- Design asks: none\n- Figure outline: mask: the mask gives the paper-colour surround\n- Chosen')
    q, _ = questions(fig, no)
    want(q == [], 'the Figure outline line or the original\'s outlines parked under "Outlines: no": %r' % q)
    q, _ = questions(fig.replace('the original draws a black outline round each figure', 'no outline here'), a)
    want(q == [], 'a `- Figure outline:` line parked with no outline mention elsewhere: %r' % q)
    q, _ = questions(fig, a)
    want(q == [], 'the original\'s outlines parked with no standing answer: %r' % q)
    q, _ = questions(fig.replace('- Design asks: none', '- Design asks: outlines'), a)
    want(q == [], 'a design asking for outlines with no standing answer parked: %r' % q)
    q, _ = questions(notes.replace('- Chosen', '- Design asks: none\n- Question: is the boss a sprite?\n- Chosen'), a)
    want(q == ['question: is the boss a sprite?'], 'a Question line did not park: %r' % q)
    rec = put_record(notes, a)
    want(RECORD in rec and '- Approved: <' not in rec and not re.search(r'(?m)^\s*-\s*Approved:', rec), 'the record line is wrong: ' + rec)
    want(put_record(rec, a).count(RECORD) == 1, 'the record line was written twice')
    o = put_owed(rec, owed_line('2026-12-19', 'bulk picture checks passed'))
    want(look_owed(o, ok) and not look_owed(o + '- Look: 2026-12-20, same scenery, fine\n', ok) and not look_owed(rec, ok)
         and look_owed(o + '- Look: looks fine\n', ok), 'look owed judged wrong')
    want(put_owed(o, owed_line('2026-12-20', 'again')).count(OWED) == 1, 'the owed line was written twice')
    want([owner_look_failed('2026-12-22, ' + w) for w in ('fail: he flickers', 'no, wrong colours', 'no difference', 'no visible differences',
                                                          'nothing differs', 'wrong colour', 'fine')] == [True, True, False, False, False, True, False],
         'a failing look judged wrong')
    # an answer carries its verdict: complaints with praise first, or with none of the fault words, are no pass and are asked about;
    # `pass:` and `fail:` are taken as said, whatever the words; an answer from before the rule is read as it was
    said = ('plays nicely, but the walkers keep changing tint', 'The borders are far too heavy', 'the birds want a border', 'his jacket flickers, cure that',
            'all fine', 'no', 'password screen is right', 'pass', 'fail:')
    want([look_verdict('2026-12-23, ' + w) for w in said] == [None] * len(said)
         and [look_verdict('2026-12-23, ' + v + w) for v in ('pass: ', 'Fail: ', '"fail: ') for w in said[:2]] == ['pass'] * 2 + ['fail'] * 4
         and [look_verdict('2026-12-21, ' + w) for w in ('fine', 'no, wrong colours', 'pass: no change')] == ['pass', 'fail', 'pass'],
         'the verdict of a look: %r' % [look_verdict('2026-12-23, ' + w) for w in said])
    own = lambda *ws: o + ''.join('- Look: %s\n' % w for w in ws)      # noqa: E731
    want([look_owed(own(*ws), ok) for ws in (('2026-12-23, nice, but the hats are thin',), ('2026-12-23, pass: nice',), ('2026-12-23, fail: hats',),
                                             ('2026-12-23, pass: nice', '2026-12-24, hats again'), ('2026-12-24, hats?', '2026-12-24, pass: fine'))]
         == [True, False, True, True, False], 'look owed with and without a verdict')
    want(owner_look(own('2026-12-23, nice, but the hats are thin'), ok) == owner_look(own('2026-12-22, fine by me'), ok) == '' and owner_look(own('2026-12-23, pass: nice'), ok)
         and owner_look_failed('2026-12-23, fail: hats') and not owner_look_failed('2026-12-23, pass: no hats now')
         and 'pass or fail?' in no_verdict('x') and 'pass: &lt;your words' in gallery_html([], t), 'an answer with no verdict counted as the owner\'s look')
    # pictures: a palette match, an outline, the room sequence, the pace
    from nexclash import looksbs
    blank = bytes(6144) + bytes([0x38]) * 768
    pic = looksbs.ula_picture(blank)
    block = {(x, y): (205, 0, 0) for x in range(10, 20) for y in range(10, 20)}
    red = {p_: ((205, 205, 205) if p_[0] in (10, 19) or p_[1] in (10, 19) else c_) for p_, c_ in block.items()
           if not (p_[0] in (10, 19) and p_[1] in (10, 19))}   # with its 1-pixel 4-neighbour surround (no corner pixels)
    rim = dict(block)
    rim.update({(x, y): (0, 0, 0) for x in range(9, 21) for y in range(9, 21) if x in (9, 20) or y in (9, 20)})
    redscr = _inked(bytes(6144) + bytes([0x38]) * 700 + bytes([0x17]) * 68, 1, 1, 2, 2)    # the original's figure ink under red
    before = looksbs.ula_picture(redscr)
    want(palette_problem(before, looksbs.draw_layer(looksbs.ula_picture(blank), red)) is None, 'a red figure on a frame showing red failed')
    # the surround where the figure would not stand out (owner, 2026-12-21: "there is contrast"): a paper-colour surround is
    # no outline; ink against a contrasting colour needs no outline; a figure in the paper's own colour, or touching ink of
    # its colour where the original's mask kept them apart, needs one
    wpaper = lambda p_: (205, 205, 205)
    want(missing_surround(redscr, red) == [] and missing_surround(redscr, block) == [] and outline_pixels(red, wpaper) == 0
         and outline_pixels(red) > 0, 'surround judged wrong: %r %r' % (missing_surround(redscr, red), missing_surround(redscr, block)))
    from nexclash import figoutline
    bad += ['figoutline: ' + x for x in figoutline.selfcheck()]
    from nexclash import figmask
    bad += ['figmask: ' + x for x in figmask.selfcheck()]
    dark = {(x, y): (0, 0, 0) for x in range(20, 32) for y in range(20, 36)}          # a black figure, no outline
    on_black, on_yellow = bytes(6144) + bytes(768), bytes(6144) + bytes([0x30]) * 768  # black paper / yellow paper, black ink
    lined = {**dark, **{p_: (205, 205, 205) for p_ in figoutline.outline(dark)}}      # with a white outline from its shape
    hb = missing_surround(on_black, dark)
    want(hb == [(20, 20)] and hb.why[(20, 20)] == 'hidden' and missing_surround(on_yellow, dark) == []
         and missing_surround(on_black, lined) == [], 'contrast rule: black on black %r, on yellow %r, outlined %r'
         % (hb, missing_surround(on_yellow, dark), missing_surround(on_black, lined)))
    # an outline in the main background's colour, on an object with another paper: the ring may meet that colour, the body may not
    cyan, box = (0, 215, 215), bytearray(bytes(6144) + bytes([0x28]) * 768)
    for i_ in [y_ * 32 + x_ for y_ in range(2, 5) for x_ in range(2, 4)]:
        box[6144 + i_] = 0x38                                                         # a white object the figure stands half before
    side = {(x_ - 1, y_): c_ for (x_, y_), c_ in dark.items()}                         # its ring ends with the object's last column
    ringed = {**{p_: cyan for p_ in figoutline.outline(side)}, **side}
    bare = {p_: (0, 0, 0) if (p_[0] + p_[1]) % 9 == 0 else cyan for p_ in side}        # a body in that colour with spots, no ring
    want(main_paper(bytes(box)) == colour_class(cyan) and missing_surround(bytes(box), ringed) == [] and missing_surround(bytes(box), bare) != [],
         'a ring in the main background colour: %r, a spotted body in it %r' % (missing_surround(bytes(box), ringed), missing_surround(bytes(box), bare)))
    # the original's mask clears a ring round its figure in scenery ink; the build shows the scenery ink against the figure
    scen = _inked(on_yellow, 1, 1, 5, 6)
    cleared = bytearray(scen)
    for x_, y_ in figoutline.outline(dark):
        cleared[((y_ & 0xC0) << 5) | ((y_ & 7) << 8) | ((y_ & 0x38) << 2) | (x_ >> 3)] &= ~(0x80 >> (x_ & 7)) & 0xFF
    cleared = bytes(cleared)
    # an outlined figure at the edge of the play area: the clip window cuts the outline there, the black frame begins next to it
    # (hudson_hawk's ball on the last rows of a window of 128 rows); the same figure with no outline inside the window still fails
    whole_ = Layer({p_: c_ for p_, c_ in lined.items() if p_[1] <= 35 and p_[0] >= 20})
    frame_ = _inked(on_yellow, 0, 0, 31, 23)                                           # black scenery ink all over
    open_ = missing_surround(frame_, whole_)
    whole_.clip = (20, 0, 223, 35)
    bare_ = Layer({p_: c_ for p_, c_ in dark.items() if p_[1] <= 35})
    bare_.clip = whole_.clip
    want(open_ == [(20, 19)] and missing_surround(frame_, whole_) == [] and len(missing_surround(frame_, bare_)) == 1,
         'an outline the clip window cuts: %r, with the window %r, no outline %r' % (open_, missing_surround(frame_, whole_), missing_surround(frame_, bare_)))
    lost = missing_surround(scen, dark, before_scr=cleared)
    ring = {**dark, **{p_: (205, 205, 0) for p_ in figoutline.outline(dark)}}       # the surround in the paper colour (yellow)
    thin = {(x, y): (0, 0, 0) for x in range(20, 22) for y in range(20, 29)}
    dark_ = missing_surround(on_black, thin, before_scr=on_black)
    want(dark_ == [] and dark_.strips == [(20, 20)] and missing_surround(on_black, thin) == [(20, 20)]
         and missing_surround(on_black, thin, before_scr=on_yellow) == [(20, 20)] and missing_surround(on_black, dark, before_scr=on_black) == [(20, 20)],
         'black strips where the original is black: %r %r' % (dark_, dark_.strips))
    # a shadow, 6 x 6 black dots, on a floor drawn in ink (yellow ink, black paper): seen; not on a floor with no ink, nor where the original has the floor
    floor_ = bytes([255] * 6144 + [6] * 768)
    under_ = bytearray(floor_)
    for y in range(20, 26):
        for x in range(20, 26):
            under_[((y & 0xC0) << 5) | ((y & 7) << 8) | ((y & 0x38) << 2) | (x >> 3)] &= ~(128 >> (x & 7)) & 255
    shade_ = {(x, y): (0, 0, 0) for x in range(20, 26) for y in range(20, 26)}
    seen_, lost_ = missing_surround(floor_, shade_, before_scr=bytes(under_)), missing_surround(floor_, shade_, before_scr=floor_)
    none_ = missing_surround(bytes([0] * 6144 + [6] * 768), shade_, before_scr=bytes([0] * 6144 + [6] * 768))
    want(seen_ == [] and seen_.strips == [(20, 20)] and lost_ == [(20, 20)] and none_ == [(20, 20)] and missing_surround(floor_, shade_) == [(20, 20)],
         'a black shadow on a floor of ink: %r %r, original without it %r, no floor %r' % (seen_, seen_.strips, lost_, none_))
    hid_ = [hidden_figures(floor_, shade_, before_scr=b_) for b_ in (bytes(under_), floor_, None)]
    want(hid_ == [[], [(20, 20)], [(20, 20)]], 'item f, the same shadow: the original has it, has the floor, not known: %r' % (hid_,))
    want(lost == [(20, 20)] and lost.why[(20, 20)] == 'lost' and missing_surround(scen, ring, before_scr=cleared) == []
         and missing_surround(scen, dark, before_scr=scen) == [] and missing_surround(scen, dark) == [(20, 20)],
         'a surround the original clears and the build lost: %r; with the ring %r; the original touching too %r'
         % (lost, missing_surround(scen, ring, before_scr=cleared), missing_surround(scen, dark, before_scr=scen)))
    # a moment out of step: the same black figure with light dots inside, over black floor lines; the original shows another figure there
    # (robot monsters: a droid where the build has the hero): no lost surround; the original with that figure and its ring there: lost
    hero_ = {p_: (205, 205, 205) if (p_[0] + p_[1]) % 3 == 0 else (0, 0, 0) for p_ in dark}
    other_ = _inked(on_yellow, 0, 0, 31, 23)
    away_, here_ = bytearray(on_yellow), bytearray(cleared)
    for x_, y_ in dark:
        at_, bit_ = ((y_ & 0xC0) << 5) | ((y_ & 7) << 8) | ((y_ & 0x38) << 2) | (x_ >> 3), 0x80 >> (x_ & 7)
        away_[at_] |= bit_ if (x_ * y_) % 2 else 0
        here_[at_] = here_[at_] | bit_ if hero_[x_, y_] == (0, 0, 0) else here_[at_] & ~bit_ & 0xFF
    away_, here_ = missing_surround(other_, hero_, before_scr=bytes(away_)), missing_surround(other_, hero_, before_scr=bytes(here_))
    want(away_ == [] and away_.apart == [(20, 20)] and here_ == [(20, 20)] and here_.why[(20, 20)] == 'lost' and here_.apart == [],
         'a surround judged against another figure of the original: %r (%r), against the same one: %r (%r)' % (away_, away_.apart, here_, here_.apart))
    # three columns of a figure at the screen's side (rampage's Lizzy walking out): not judged; as thin a piece inside, or four columns, are
    sliver_ = [missing_surround(on_black, {(x, y): (0, 0, 0) for x in xs_ for y in range(20, 36)}) for xs_ in (range(253, 256), range(200, 203), range(252, 256))]
    want([bool(f_) for f_ in sliver_] == [False, True, True] and sliver_[0].slivers == [(253, 20)], 'a sliver at the side: %r' % sliver_)
    bare = {'frame': 300, 'before_scr': on_black, 'before_pic': looksbs.ula_picture(on_black), 'after_scr': on_black,
            'after_pic': looksbs.draw_layer(looksbs.ula_picture(on_black), dark), 'layer': dark}
    seen_ = dict(bare, before_scr=on_yellow, after_scr=on_yellow, before_pic=looksbs.ula_picture(on_yellow),
                 after_pic=looksbs.draw_layer(looksbs.ula_picture(on_yellow), dark))
    want(owner_look_failed('2026-12-21, no, the outline is missing') and owner_look_failed('2026-12-21, wrong colours')
         and not owner_look_failed('2026-12-21, no action, please submit game') and not owner_look_failed('2026-12-21, Look passes'),
         'owner look words: "no action" is a pass, "no, ..." a fail')
    want(any('do not stand out' in x for x in judge_items([bare], 1.0, {})[0]['c'])
         and not any('do not stand out' in x for x in judge_items([bare], 1.0, {}, see_through=True)[0]['c'])
         and not judge_items([seen_], 1.0, {})[0]['c'],
         'the look: black on black %r, black on yellow %r' % (judge_items([bare], 1.0, {})[0]['c'], judge_items([seen_], 1.0, {})[0]['c']))
    want(palette_problem(pic, looksbs.draw_layer(looksbs.ula_picture(blank), red)) is not None, 'a colour the frame never showed passed')
    dark = lambda: looksbs.ula_picture(bytes(6912))          # black paper and ink: the original never shows white
    dk = palette_problem(dark(), looksbs.draw_layer(dark(), {(1, 1): DARK_WHITE}))
    want(palette_problem(dark(), looksbs.draw_layer(dark(), {(1, 1): (205, 0, 0)})), 'item f: a colour never shown passed')
    want(dk is None and 'never read it' in (palette_problem(pic, looksbs.draw_layer(looksbs.ula_picture(blank), red)) or ''),
         'item f: dark white (the player) refused %r, or the fault asks for a sampled colour' % dk)
    want(palette_problem(before, looksbs.draw_layer(looksbs.ula_picture(blank), {(1, 1): (120, 60, 200)})) is not None, 'a non-Spectrum colour passed')
    std_, on_ = _std(), lambda c_: looksbs.draw_layer(looksbs.ula_picture(blank), {(1, 1): tuple(c_)})
    got = [palette_problem(before, on_(std_[c_]), run=[tuple(std_[r_])]) is None for c_, r_ in ((4, 12), (12, 4), (4, 10))]
    want(got == [True, False, False], 'item f: the calm shade of a bright hue passes; a bright shade of a calm one, and a hue never shown, fail: %r' % got)
    want(outline_pixels(block) == 0 and outline_pixels(rim) >= 40, 'outline count wrong: %d %d' % (outline_pixels(block), outline_pixels(rim)))
    other = bytes(6144) + bytes([0x07]) * 768
    want(room_problem([(1, blank, blank), (2, other, other)]) is None, 'the same rooms judged different')
    want(room_problem([(1, blank, blank), (2, other, blank)]) is not None, 'a different room passed')
    half = lambda n: bytearray(blank[:6144]) + bytearray(other[6144:6144 + n]) + bytearray(blank[6144 + n:])      # n cells of the other room
    want(all(room_problem([(1, blank, blank), (2, half(o), half(n))]) is None for o, n in ((388, 380), (380, 388), (384, 385))),
         'two rooms half alike: a cell or two made a room change on one side only')
    want(room_problem([(1, blank, blank), (2, half(460), half(330))]) is not None, 'a room change on one side only passed')
    shot = {'frame': 300, 'before_scr': redscr, 'before_pic': before, 'after_scr': redscr,
            'after_pic': looksbs.draw_layer(looksbs.ula_picture(redscr), red), 'layer': red}
    want(judge([shot], 0.95, a)[0] == [], 'a good moment parked: %r' % (judge([shot], 0.95, a)[0],))
    # one constant (nexclash/common.py), and the pages say the same (a game's module kept 0.95 for a day, unseen)
    own_, stale_ = [], []
    for f in sorted(glob.glob(os.path.join(ROOT, 'nexclash', '*.py')) + glob.glob(os.path.join(ROOT, 'tools', '*.py'))):
        if re.search(r'(?m)^[A-Z_]*PACE[A-Z_]*MIN[A-Z_]*\s*=\s*[\d.]', open(f, encoding='utf-8').read()):
            own_.append(os.path.basename(f))
    for f in ('docs/BULK.md', 'docs/stages/B2.md', 'tools/build_rules.json'):
        if '%.2f' % PACE_MIN not in open(os.path.join(ROOT, *f.split('/')), encoding='utf-8').read():
            stale_.append(f)
    want(own_ == ['common.py'] and not stale_, 'the pace minimum: set in %s (nexclash/common.py alone), another figure in %s' % (own_, stale_))
    # the owner's minimum, 2026-12-22: "Change that pace, 0.96 should be the minimum, flat." Compared unrounded: 0.9599, 0.9595
    # and 0.959 are told to make the hooks faster (no round to 0.96 passes them); 0.96 and above pass
    flat = {p_: pace_fix(None, 'm', p_)[1] for p_ in (0.959, 0.9595, 0.9599, 0.96, 0.9601)}
    want(PACE_MIN == 0.96 and flat == {0.959: 'fix', 0.9595: 'fix', 0.9599: 'fix', 0.96: 'ok', 0.9601: 'ok'}
         and 'does not pass' in revisit_line('2026-12-22', 0.9599, 'x') and 'passes the 0.96' in revisit_line('2026-12-22', 0.96, 'x')
         and speed_revisit(0.9999) and not speed_revisit(1.0), 'pace minimum 0.96, unrounded: %r' % (flat,))
    # a pace under the minimum is no look fault (the pace fix step made the hooks faster first): a line, never a park
    want(judge([shot], 0.80, a)[0] == [] and 'under the minimum after the pace fix' in judge([shot], 0.80, a)[1][0]
         and judge([shot], 0.96, a)[0] == [] and judge([shot], 1.0, a)[0] == [],
         'the 0.96 minimum: 0.80 / 0.96 / 1.00 judged %r' % ([judge([shot], x, a) for x in (0.80, 0.96, 1.0)],))
    from nexclash import figlog
    bad += ['figlog: ' + x for x in figlog.selfcheck()]
    from nexclash import figsplit
    bad += ['figsplit: ' + x for x in figsplit.selfcheck()]
    # item f over the whole run: a walker whose colour goes with its pose looks right at each moment (every pose its own shape);
    # the run's figure log fails it; the same walker in one colour passes plainly; with no log the line says what was not judged
    legs = (['XXXXXXXX'] * 10 + ['XXX..XXX'] * 4, ['XXXXXXXX'] * 10 + ['..XXXX..'] * 4)

    def walk(cols):
        log = figlog.FigureLog(split_outline)
        for f in range(60):
            k = f // 5 % 2
            log.add(f, [(0, 10 + f, 10, (k, cols[k]), {(x, y): cols[k] for y, r_ in enumerate(legs[k]) for x, c in enumerate(r_) if c == 'X'})])
        return log
    # item h, item c: a closed gap the original's own mask blanks (scenery ink all round, none in the gap). Open and one fixed
    # colour are both right; the colour of the cells behind is not; without the mask (scenery shows there) a fill is a fault
    dots = bytearray(6144) + bytearray(0x28 if n % 32 < 11 else 0x30 for n in range(768))       # cyan and yellow paper
    setbit = lambda scr, x, y, on: scr.__setitem__(((y & 0xC0) << 5) | ((y & 7) << 8) | ((y & 0x38) << 2) | (x >> 3), (
        scr[((y & 0xC0) << 5) | ((y & 7) << 8) | ((y & 0x38) << 2) | (x >> 3)] & ~(0x80 >> (x & 7)) & 0xFF) | (on and 0x80 >> (x & 7)))
    for y in range(64, 120):
        for x in range(64, 120):
            if (x + y) % 4 == 0:
                setbit(dots, x, y, 1)
    gap_ = {(x, y) for x in range(83, 93) for y in range(88, 96)}          # over both papers
    body_ = {(x, y) for x in range(76, 100) for y in range(80, 104)} - gap_
    maskd, ored = bytearray(dots), bytearray(dots)
    for x, y in body_ | gap_:
        setbit(maskd, x, y, (x, y) in body_)
        if (x, y) in body_:
            setbit(ored, x, y, 1)

    def gapshot(orig, fill, own=dots):
        lay_ = {p_: (205, 205, 205) for p_ in body_}
        lay_.update({p_: fill(p_) for p_ in gap_} if fill else {})
        return {'frame': 9, 'before_scr': bytes(orig), 'after_scr': bytes(own), 'layer': lay_, 'comparable': True,
                'before_pic': looksbs.ula_picture(bytes(orig)), 'after_pic': looksbs.draw_layer(looksbs.ula_picture(bytes(own)), lay_)}
    fills = {'open': None, 'fixed': lambda p_: (0, 0, 0), 'cell': lambda p_: _paper(dots, *p_)}
    got = {(m_, k): [len(judge_items([gapshot(o_, f_)], 1.0, a)[0][i]) for i in 'ch'] for m_, o_ in (('mask', maskd), ('or', ored)) for k, f_ in fills.items()}
    want(got == {('mask', 'open'): [0, 0], ('mask', 'fixed'): [0, 0], ('mask', 'cell'): [0, 1],
                 ('or', 'open'): [0, 0], ('or', 'fixed'): [0, 1], ('or', 'cell'): [0, 1]}, 'a closed gap, items c and h: %r' % got)
    # skin in the floor's own shade (IK+: the face): the sprite's palette level is the ULA's, so only the scenery's dots it hides are to be seen;
    # in a shade beside it the whole gap is
    skin_ = lambda k: lambda p_: tuple(k if c else 0 for c in _paper(dots, *p_))
    got = [sum(filled_holes(gapshot(ored, f_)).why.values()) for f_ in (fills['cell'], skin_(182), skin_(146))]
    want(got[0] == got[1] < got[2], 'item h, dots that fill a gap in the ground\'s own shade, and in another: %r' % got)
    ell_ = {(0, 0), (0, 1), (0, 2), (1, 2)}
    on_ = {(x + 10, y + 20) for x, y in ell_} | {(30, 5)}
    got = [_spots(ell_, on_, range(-5, 40), range(-5, 40), None), _spots(ell_, on_, range(9, 11), range(19, 22), (0, 0, 10, 40)), _spots(ell_, on_ - {(10, 21)}, range(5, 15), range(15, 25), None)]
    want(got == [[(10, 20)], [(10, 20)], []], 'the places where a picture lies on a figure\'s dots: %r' % got)
    # the engine names its picture (look_pictures()): found where the original shows it, either way round, its gap is body; not believed where the
    # original shows the scenery through it, nor for another picture; a figure beside it in the same part changes nothing
    ring_, whole_, part_ = body_, body_ | gap_, {**{p_: (0, 0, 0) for p_ in body_ | gap_}, **{(x, 90): (0, 0, 0) for x in range(100, 108)}}
    cut_, skew_ = {(x, y) for x in range(76, 82) for y in range(80, 104)}, bytearray(maskd)
    for x, y in cut_:
        setbit(skew_, x, y, 0)
    turn_ = [('turned', {(-x, y) for x, y in ring_ - cut_}, {(-x, y) for x, y in whole_ - cut_})]
    got = [_known_bodies(gapshot(o_, fills['fixed']), part_, q_) for o_, q_ in ((maskd, [('empty', set(), set()), ('box', ring_, whole_)]), (ored, [('box', ring_, whole_)]), (skew_, turn_),
                                                                              (maskd, [('other', {(x, y) for x, y in ring_ if (x + y) % 5}, whole_)]))]
    want(got == [whole_, set(), whole_ - cut_, set()], 'the body of a picture the engine names: %r' % [len(g_) for g_ in got])
    # the same picture with its last rows below the screen (wwf_wrestlemania's feet): known all the same; with half of it off the screen it is not
    got = []
    for low_ in (3, 14):
        down_ = 191 + low_ - max(y for _, y in whole_)
        ring2_, whole2_ = ({(x, y + down_) for x, y in set_ if y + down_ < 192} for set_ in (ring_, whole_))
        feet_ = bytearray(6912)
        for x, y in ring2_:
            setbit(feet_, x, y, 1)
        got.append(_known_bodies(gapshot(feet_, fills['fixed']), dict.fromkeys(whole2_, (0, 0, 0)), [('box', ring_, whole_)]) == whole2_)
    want(got == [True, False], 'a picture whose last rows are below the screen: %r' % got)
    # the game's own mask has a rim: a line there is known with the mask; without it at most half (a picture may lie a dot off); not where the original shows the scenery's ink through it
    rim_ = {(x + i, y + j) for x, y in whole_ for i, j in ((1, 0), (-1, 0), (0, 1), (0, -1))} - whole_
    thru_ = bytearray(maskd)
    for x, y in rim_:
        setbit(maskd, x, y, 0)
        setbit(thru_, x, y, _bit(dots, x, y))
    q_ = ('box', ring_, whole_, ring_, whole_ | rim_)
    got = [_known_bodies(gapshot(o_, fills['fixed']), dict.fromkeys(whole_ | rim_, (0, 0, 0)), [p_]) & rim_ for o_, p_ in ((maskd, q_), (maskd, q_[:3]), (thru_, q_))]
    want(got[0] == rim_ and len(got[1]) <= len(rim_) // 2 and not got[2], 'the rim of the game\'s own mask: %r of %d' % ([len(g_) for g_ in got], len(rim_)))
    two, gap2 = bytearray(dots), {(x, y) for x in range(84, 92) for y in range(82, 86)}       # two gaps filled: item h names both
    for x, y in body_ - gap2:
        setbit(two, x, y, 1)
    s_ = gapshot(two, fills['fixed'])
    s_['layer'].update(dict.fromkeys(gap2, (0, 0, 0)))
    s_['after_pic'] = looksbs.draw_layer(looksbs.ula_picture(bytes(dots)), s_['layer'])
    said = ' '.join(judge_items([s_], 1.0, a)[0]['h'])
    want('every gap: at (76, 80): 7,8-16,15 (' in said and ', 8,2-15,5 (' in said, 'item h names every filled gap: %r' % said)
    # the scenery at a moment with no sprite: other scenery is "not judged" with its share, the same scenery passes
    scen_ = lambda own_: judge_items([dict(gapshot(dots, None, own_), layer={})], 1.0, a, no_sprites=True)[0]     # noqa: E731
    got = [(x.not_judged(NO_SPRITE_NA).get('g', ''), len(x['g'])) for x in (scen_(dots), scen_(bytes([255]) * 6144 + dots[6144:]))]
    want(got[0] == ('', 0) and 'agree: frame 9 ' in got[1][0] and not got[1][1], 'item g at a moment with no sprite: %r' % got)
    # the game's own mask (hop_n_chop): a dark head whose line has a 1-pixel break, legs apart. No mask: head and legs are one gap, filled fails.
    # With it the head passes and a filled leg gap still fails; another picture's mask does nothing; one the original shows scenery in is refused
    hero_ = figmask._art(['..########......'] + ['..#......#......'] * 2 + ['.........#......'] + ['..#......#......'] * 2 + ['..########......'] + ['...######.......'] * 2
                         + ['..##....##......'] + ['..#......#......'] * 6)[2]
    hmask_ = hero_ | {(x, y) for x in range(2, 10) for y in range(7)} | {(x, y) for x in (1, 2, 3, 8, 9, 10) for y in range(9, 16)}
    hair_, legs_gap_ = {(x, y) for x in range(3, 9) for y in range(1, 6)}, {(x, y) for x in range(3, 9) for y in range(10, 16)}
    def hero_look(fill, pics=None, scenery=(), bad_=()):
        own_, orig_ = bytearray(6144) + bytes([0x30]) * 768, None
        for x, y in scenery:
            setbit(own_, 80 + x, 80 + y, 1)
        orig_ = bytearray(own_)
        for x, y in hero_:
            setbit(orig_, 80 + x, 80 + y, 1)
        lay_ = {(80 + x, 80 + y): (0, 0, 0) if (x, y) in hero_ else (205, 0, 0) for x, y in hero_ | set(fill)}
        s_ = {'frame': 9, 'before_scr': bytes(orig_), 'after_scr': bytes(own_), 'layer': lay_, 'comparable': True, 'before_pic': looksbs.ula_picture(bytes(orig_)),
              'after_pic': looksbs.draw_layer(looksbs.ula_picture(bytes(own_)), lay_)}
        if pics is not None:
            s_['game_masks'] = {'pics': pics, 'bad': list(bad_), 'unmet': []}
        it_, li_ = judge_items([s_], 1.0, a, notes_text='- Game mask: hero: picture 0x9000, mask 0x9020, 16x16, rows, set: the drawer\n')
        return len(it_['h']), 'the game\'s own mask, read' in ' '.join(li_), 'did not read' in it_.unsure.get('h', '')
    its_, other_ = [('hero', 16, 16, hero_, hmask_, True)], [('hero', 16, 16, {(y, x) for x, y in hero_}, {(y, x) for x, y in hmask_}, True)]
    got = [hero_look(hair_), hero_look(hair_, its_), hero_look(hair_ | legs_gap_, its_), hero_look(legs_gap_, its_), hero_look(hair_, other_),
           hero_look(hair_, its_, {(4, 2), (6, 2), (4, 4), (6, 4)}), hero_look((), its_), hero_look((), [], bad_=['refused']),
           hero_look((), its_, {(4, 2), (6, 2), (4, 4), (6, 4)})]              # scenery in front: the sprite is open there as well
    want(got == [(1, False, True), (0, True, False), (1, True, False), (1, True, False), (1, False, False), (2, False, False), (0, True, False), (1, False, False), (0, True, False)],
         'item h with the game\'s own mask: %r' % got)
    # item c: a graphic whose own black line has corners (gyroscope), at a moment the original shows no such figure: a fault, until its bytes say
    # it is the game's; corners the build adds round it still fail, and so does another picture's line, or one the game did not read
    ring_ = {(x, y) for x in range(2, 12) for y in range(2, 12) if x in (2, 11) or y in (2, 11)}
    face_ = {(x, y) for x in range(3, 11) for y in range(3, 11)}
    def top_look(added, pics=None):
        lay_ = {(80 + x, 80 + y): (205, 205, 205) if (x, y) in face_ - set(added) else (0, 0, 0) for x, y in ring_ | face_ | set(added)}
        s_ = {'frame': 9, 'before_scr': blank, 'after_scr': blank, 'layer': lay_, 'comparable': True, 'before_pic': looksbs.ula_picture(blank),
              'after_pic': looksbs.draw_layer(looksbs.ula_picture(blank), lay_)}
        if pics is not None:
            s_['game_masks'] = {'pics': pics, 'bad': [], 'unmet': []}
        it_, li_ = judge_items([s_], 1.0, a)
        return sum('diagonally' in t or 'second pixel' in t for t in it_['c']), 'the game\'s own ink' in ' '.join(li_)
    top_ = [('top', 16, 16, ring_, None, True)]
    right_ = figsplit._near(ring_, figsplit.N4) - ring_ - face_
    got = [top_look(()), top_look((), top_), top_look(right_, top_), top_look(right_ | {(1, 1), (12, 1), (1, 12), (12, 12)}, top_),
           top_look((), [('top', 16, 16, {(x, y) for x, y in ring_ if x < 9}, None, True)]), top_look((), [top_[0][:5] + (False,)]),
           top_look({(6, 6), (7, 6), (6, 7), (7, 7)}, top_)]                      # black inside that the picture has not: another picture
    want(got == [(1, False), (0, True), (0, False), (1, False), (1, True), (1, False), (1, False)], 'item c with the game\'s own ink: %r' % got)
    # one part of a figure (batman_the_movie's chest): its drawing ends at the joints with the head and the legs, black to the picture's last row.
    # The original shows another pose there, a few of its pixels inside the part: the game's own ink is asked all the same. A false colour in
    # the added line is still found from a tenth of the edge up (PART: 6 pixels here); 4 are missed, as with any figure
    chest_ = {(x, y) for x in range(1, 11) for y in (0, 17)} | {(x, y) for x in (3, 5, 8) for y in range(3, 16, 3)}
    def chest_look(wrong=0, pics=(('chest', 16, 18, chest_, None, True),), colour=(255, 0, 0)):
        lay_ = {(80 + x, 80 + y): (0, 0, 0) if (x, y) in chest_ else (182, 182, 182) if x in (0, 11) else (255, 255, 0) for x in range(12) for y in range(18)}
        lay_.update({(80, 80 + y): colour for y in range(2, 2 + wrong)})
        orig_ = bytearray(blank)
        for x, y in chest_:
            if y not in (0, 17):
                setbit(orig_, 80 + x, 80 + y, 1)
        s_ = {'frame': 9, 'before_scr': bytes(orig_), 'after_scr': blank, 'layer': lay_, 'comparable': True, 'game_masks': {'pics': list(pics), 'bad': [], 'unmet': []}}
        return [(k_, n_) for k_, _, n_ in outline_problems(lay_, s_)]
    got = [chest_look(0, ()), chest_look(), chest_look(4), chest_look(6), chest_look(4, colour=(0, 0, 0)), chest_look(6, colour=(0, 0, 0))]
    want(got == [[('diagonal', 4), ('colours', 2)], [], [], [('colours', 2)], [], [('colours', 2)]], 'item c, a part of a figure with another pose behind it: %r' % got)
    # the same picture drawn mirror-wise, and cut by the clip window at a side of the play area: what lies inside is compared. A false colour there
    # still fails; so does a picture whose ink inside the window is another, or one of which less than a third shows
    step_ = chest_ | {(1, y) for y in range(12, 17)}
    def step_look(flip=False, clip=(0, 0, 255, 191), wrong=0, pic=step_):
        at_ = lambda x: 80 + (11 - x if flip else x)                                      # noqa: E731
        lay_ = Layer({(at_(x), 80 + y): (0, 0, 0) if (x, y) in step_ else (182, 182, 182) if x in (0, 11) else (255, 255, 0) for x in range(12) for y in range(18)})
        lay_.clip = clip
        for p in [p for p in lay_ if not (clip[0] <= p[0] <= clip[2] and clip[1] <= p[1] <= clip[3])]:
            del lay_[p]
        lay_.update({p: (255, 0, 0) for p in sorted(p for p in lay_ if lay_[p] == (182, 182, 182))[2:2 + wrong]})
        found_ = outline_problems(lay_, {'frame': 9, 'before_scr': blank, 'after_scr': blank, 'layer': lay_, 'comparable': True, 'game_masks': {
            'pics': [('step', 16, 18, set(pic), None, True)], 'bad': [], 'unmet': []}})
        return ' '.join(k_ for k_, _, _ in found_), bool(found_.game)
    for name_, clip_ in (('whole', (0, 0, 255, 191)), ('cut right', (0, 0, 87, 191)), ('cut left', (84, 0, 255, 191)), ('cut below', (0, 0, 255, 91)), ('cut above', (0, 86, 255, 191))):
        for flip_ in (False, True):
            got = [step_look(flip_, clip_), step_look(flip_, clip_, wrong=8), step_look(flip_, clip_, pic=chest_ | {(6, 8)})]
            want(got[0] == ('', True) and 'colours' in got[1][0] and 'colours' in got[2][0] and not got[2][1], 'item c, a picture %s%s: %r' % (name_, ', mirrored' if flip_ else '', got))
    want(not step_look(clip=(0, 0, 87, 87))[1] and not step_look(clip=(0, 0, 82, 191))[1], 'item c: a corner of a picture was taken for it')
    # ... whose bytes must be a mask of that picture, and read by the game's own code: as data, not as code, in its bank
    from skoolkit.simulator import Simulator as Sim_
    from skoolkit.pagingtracer import Memory as Mem_
    rowb = lambda pts: [sum(((x + i, y) in pts) << (7 - i) for i in range(8)) for y in range(16) for x in (0, 8)]          # noqa: E731
    ram_ = [0] * 65536
    ram_[0x9000:0x9040] = rowb(hero_) + rowb(hmask_)
    mline = '- Game mask: %s: picture 0x%04X, mask 0x%04X, 16x16, rows, set: 0x8000 reads it'                       # noqa: E731
    lines_ = [figmask.game_mask_lines(mline % x)[0] for x in (('hero', 0x9000, 0x9020), ('wrong', 0x9000, 0x9100), ('hero', 0x9000, 0x9020))]
    def taken(ls, lo, n, run=True):
        ram_[0x8000:0x800B] = [0x21, lo & 255, lo >> 8, 0x06, n, 0x7E, 0x23, 0x10, 0xFC, 0x18, 0xFE]                 # LD HL,lo / LD B,n / LD A,(HL) / INC HL / DJNZ
        t_ = ReadTap({q: None for d_ in ls for q, _, _ in figmask._plane(d_, d_['mask'])})
        sim_ = t_.attach(Sim_(list(ram_), {'PC': 0x8000}))
        while run and sim_.registers[24] != 0x8009:
            sim_.opcodes[sim_.memory[sim_.registers[24]]]()
        g_ = game_masks(ls, lambda q, b_: ram_[q], t_.got)
        return len(g_['pics']), len(g_['bad']), len(g_['unmet'])
    got = [taken(lines_[0], 0x9020, 32), taken(lines_[0], 0x9020, 9), taken(lines_[0], 0x9000, 32), taken(lines_[1], 0x9100, 32), taken(lines_[0], 0, 1, False)]
    ram_[0x9040:0x9080] = ram_[0x9000:0x9040]
    got.append(taken(lines_[0] + figmask.game_mask_lines(mline % ('hero 2', 0x9040, 0x9060))[0], 0x9020, 32))
    want(got == [(1, 0, 0), (0, 1, 0), (0, 1, 0), (0, 1, 0), (0, 1, 0), (1, 0, 1)], 'a mask line held against the game\'s own reads: %r' % got)
    seen_ = []
    for bank_ in (1, 3):
        mem_ = Mem_(out7ffd=3)
        for i, v in enumerate([0x3A, 0x00, 0xC1]):                                                                       # LD A,(0xC100) with bank 3 there
            mem_[0x8000 + i] = v
        t_ = ReadTap({0xC100: bank_, 0x8001: None})
        sim_ = t_.attach(Sim_(mem_, {'PC': 0x8000}))
        sim_.opcodes[sim_.memory[0x8000]]()
        seen_.append(sorted(t_.got))
    want(seen_ == [[], [0xC100]], 'reads in the wrong bank, or of code: %r' % seen_)
    # colours the owner kept: only those on the line, and only with a date and the words
    odd = dict(gapshot(dots, None), run_colours=[(0, 0, 0)], before_scr=bytes(6144) + bytes(0x08 + 8 * (n % 4) for n in range(768)))    # four colours
    odd['layer'] = {p_: (109, 109, 109) for p_ in odd['layer']}
    odd['after_pic'] = looksbs.draw_layer(looksbs.ula_picture(dots), odd['layer'])

    def keep(line):
        got_ = judge_items([odd], 1.0, a, notes_text=line)
        return [len([t for t in got_[0]['f'] if 'never shows' in t]), len([t for t in got_[0]['f'] if 'is not read' in t]),
                int('kept by the owner, 2026-01-02, "Keep it grey"' in got_[1][1])]
    got = [keep('- Colours kept: ' + t if t else '') for t in (
        '', '#6d6d6d, #FFFFFF: owner 2026-01-02, "Keep it grey"', '#FFFFFF: owner 2026-01-02, "Keep it grey"', '#6D6D6D: owner, "Keep it grey"',
        '#6D6D6D: owner 2026-01-02, he said to keep it', '#6D6D6D: owner 2026-13-02, "Keep it grey"', '#6D6D6D: owner 2026-01-02, ""', 'all: owner 2026-01-02, "Keep it grey"',
        '#6E6E6E: owner 2026-01-02, "Keep it grey"', '#6B6B6B: owner 2026-01-02, "Keep it grey"')]       # the same colour of the Next, rounded up; another grey
    want(got == [[1, 0, 0], [0, 0, 1], [1, 0, 0]] + [[1, 1, 0]] * 5 + [[0, 0, 1], [1, 0, 0]], 'colours kept: %r' % got)
    # one muted colour a figure passes by itself where the original is low in colour; a colourful game, a bright colour, two colours in a figure ask
    few_, many_ = bytes(6144) + bytes([0x28] * 768), bytes(6144) + bytes(0x08 + 8 * (i % 4) for i in range(768))

    def calm_shot(scr_, top_, low_=None):
        lay_ = {(x_, y_): low_ if low_ and y_ > 107 else top_ for x_ in range(100, 116) for y_ in range(100, 116)}
        pic_ = looksbs.ula_picture(scr_)
        return {'frame': 9, 'before_scr': scr_, 'after_scr': scr_, 'layer': lay_, 'comparable': True, 'before_pic': pic_, 'run_colours': sorted(shown_colours(scr_)),
                'after_pic': looksbs.draw_layer(looksbs.ula_picture(scr_), lay_)}

    def calmed(*shots_):
        got_ = judge_items(list(shots_), 1.0, a)
        return [len([t for t in got_[0]['f'] if 'never shows' in t]), int('one muted colour a kind' in got_[1][1])]
    got = [calmed(calm_shot(few_, (109, 109, 109))), calmed(calm_shot(few_, (255, 182, 109))), calmed(calm_shot(many_, (109, 109, 109))),
           calmed(calm_shot(few_, (255, 0, 219))), calmed(calm_shot(few_, (205, 0, 0))), calmed(calm_shot(few_, (109, 109, 109), (182, 145, 109))),
           calmed(calm_shot(few_, (109, 109, 109)), calm_shot(few_, (182, 145, 109)))]
    want(got == [[0, 1], [0, 1], [1, 0], [1, 0], [1, 0], [1, 0], [0, 1]], 'muted single colours: %r' % got)
    # the game's own black line, corners and all, is no outline; the same rim added by the build is one, also where black hides it
    toon = {(x, y): (0, 0, 0) if x in (100, 119) or y in (100, 119) or (x in (101, 118) and y in (101, 118)) else (205, 205, 0)
            for x in range(100, 120) for y in range(100, 120) if (x in (100, 119)) + (y in (100, 119)) < 2}
    ground = lambda ink_, bits: bytes(bits) + bytes([0x30 if ink_ else 0]) * 768       # noqa: E731    paper yellow, or all black
    plain_, art_ = bytearray(6144 + 768), bytearray(6144 + 768)
    for p_, c_ in toon.items():
        setbit(art_, p_[0], p_[1], c_ == (0, 0, 0))

    def toonshot(bits, ink_):
        b_, a_ = ground(ink_, bits[:6144]), ground(ink_, plain_[:6144])
        return {'frame': 9, 'before_scr': b_, 'after_scr': a_, 'layer': dict(toon), 'comparable': True, 'before_pic': looksbs.ula_picture(b_),
                'after_pic': looksbs.draw_layer(looksbs.ula_picture(a_), toon)}
    drawn, added, dark_ = toonshot(art_, True), toonshot(plain_, True), toonshot(plain_, False)
    kinds = lambda sh_, own_: [k for k, _, _ in outline_problems(sh_['layer'], sh_, own_)]       # noqa: E731
    got = [kinds(drawn, None), kinds(added, None), kinds(dark_, None), kinds(dark_, own_lines([drawn, dark_])), kinds(dark_, own_lines([added, dark_]))]
    want(got == [[], ['diagonal'], ['diagonal'], [], ['diagonal']], 'the game\'s own line against an added outline: %r' % got)
    # the same figure cut by the play area's edge, on black: known by the whole one, also mirrored; with a pixel in another
    # colour, or a figure never seen whole, it is judged
    def cutshot(wrong=False, flip=False, clip=(0, 0, 111, 191)):
        lay_ = Layer({((219 - x, y) if flip else (x, y)): c for (x, y), c in toon.items()})
        for p_ in [p_ for p_ in lay_ if p_[0] > clip[2]]:
            del lay_[p_]
        lay_.clip = clip
        if wrong:
            lay_[(105, 101)] = (0, 205, 205)
        return dict(dark_, layer=lay_)
    known_ = own_lines([drawn])
    got = [kinds(cutshot(), known_), kinds(cutshot(flip=True), known_), kinds(cutshot(wrong=True), known_), kinds(cutshot(), own_lines([added]))]
    want(got[:2] == [[], []] and 'diagonal' in got[2] and 'diagonal' in got[3], 'a figure with its own line cut by the edge: %r' % got)
    # two figures that touch, a rim in each one's own colour: not judged; one figure with a rim in two foreign colours: a fault
    def pair(left, right, rim_l, rim_r):
        out_ = {}
        for x in range(100, 130):
            for y in range(100, 120):
                if x in (100, 129) and y in (100, 119):
                    continue
                l_, edge_ = x < 115, x in (100, 129) or y in (100, 119)
                out_[(x, y)] = (rim_l if l_ else rim_r) if edge_ else (left if l_ else right) if (x + y) % 3 else (0, 0, 0)
        return [k for k, _, _ in outline_problems(out_)]
    R_, W_, Y_ = (205, 0, 0), (205, 205, 205), (205, 205, 0)
    got = [pair(R_, W_, R_, W_), pair(Y_, Y_, R_, W_)]
    want(got == [[], ['colours']], 'two touching figures against one outline in two colours: %r' % got)
    # figures well apart in one part (a helicopter and its shots, their sprites' boxes touch): not judged; near ones, or one with two colours, are
    def flight(gap, two=False):
        out_ = {}
        for x0, rim_ in ((100, R_), (112 + gap, W_)):
            for x in range(12):
                for y in range(12):
                    out_[x0 + x, 100 + y] = (W_ if two and rim_ == R_ and x > 5 else rim_) if x in (0, 11) or y in (0, 11) else Y_
        sp_ = figsplit.split(out_)
        return len(sp_.colours) > 1, figsplit.apart(out_, sp_.line)
    got = [flight(8), flight(2), flight(8, True)]
    want(got == [(True, True), (True, False), (True, False)], 'figures apart in one part: %r' % got)
    # a black shadow the original draws at the figure's feet, past its yellow outline (the exploding fist): no second outline; the same
    # black edge where the original draws none, or shows it in the scenery too: the build's own second colour
    man_ = {(x, y): (205, 205, 205) for x in range(100, 116) for y in range(100, 124)}
    man_.update({q_: (205, 205, 0) for q_ in figoutline.outline(man_)})
    shade_ = {(x, y): (0, 0, 0) for x in range(98, 118) for y in (125,)}
    sky_ = bytes(6144) + bytes([0x30]) * 768
    drawn_s = bytearray(sky_)
    for x_, y_ in [q_ for q_ in man_ if (q_[0] + q_[1]) % 3 == 0 and man_[q_] == (205, 205, 205)] + list(shade_):
        drawn_s[((y_ & 0xC0) << 5) | ((y_ & 7) << 8) | ((y_ & 0x38) << 2) | (x_ >> 3)] |= 0x80 >> (x_ & 7)
    drawn_s = bytes(drawn_s)
    shot_s = lambda b_, a_: {'frame': 300, 'before_scr': b_, 'after_scr': a_, 'before_pic': looksbs.ula_picture(b_), 'after_pic': looksbs.ula_picture(a_),  # noqa: E731
                             'layer': Layer({**man_, **shade_}), 'comparable': True}
    got = [[k_ for k_, _, _ in outline_problems(x_['layer'], x_)] for x_ in (shot_s(drawn_s, sky_), shot_s(sky_, sky_), shot_s(drawn_s, drawn_s))]
    want(got[0] == [] and 'colours' in got[1] and 'colours' in got[2], 'a shadow the original draws at the edge of an outlined figure: %r' % got)
    # known from one moment, it holds at another where the original's figure stands elsewhere; not where it stands here without the black
    ink_ = [q_ for q_ in man_ if (q_[0] + q_[1]) % 3 == 0 and man_[q_] == (205, 205, 205)]
    def drew(pts_):
        s_ = bytearray(sky_)
        for x_, y_ in pts_:
            s_[((y_ & 0xC0) << 5) | ((y_ & 7) << 8) | ((y_ & 0x38) << 2) | (x_ >> 3)] |= 0x80 >> (x_ & 7)
        return bytes(s_)
    away_, bare_ = drew([(x_ - 60, y_) for x_, y_ in ink_ + list(shade_)]), drew(ink_)
    run_ = own_lines([shot_s(drawn_s, sky_)])
    got = [[k_ for k_, _, _ in outline_problems(x_['layer'], x_, o_)] for x_, o_ in ((shot_s(away_, sky_), run_), (shot_s(away_, sky_), own_lines([])), (shot_s(bare_, sky_), run_))]
    want('colours' not in got[0] and 'colours' in got[1] and 'colours' in got[2], 'a shadow known from another moment: %r' % got)
    # a figure in two pieces: the skin at the neck, where the next piece goes on, is no outline; the same dots with nothing beside them are
    neck_ = {(x_, y_): (205, 205, 0) if x_ in (100, 115) or y_ in (100, 123) else (0, 0, 0) for x_ in range(100, 116) for y_ in range(100, 124)}
    neck_.update({(x_, 100): (205, 205, 205) for x_ in range(103, 113)})
    head_ = {(x_, 99): (205, 0, 0) for x_ in range(103, 113)}
    whole_, _whole_parts_ = Layer({**neck_, **head_}), globals()['_whole_parts']
    try:
        globals()['_whole_parts'] = lambda l_: [neck_]
        got = [[k_ for k_, _, _ in outline_problems(l_)] for l_ in (whole_, Layer(neck_))]
        neck_[(101, 101)] = (205, 205, 205)                        # and with a dot of the skin further in (a wrestler's head)
        got += [[k_ for k_, _, _ in outline_problems(l_)] for l_ in (Layer({**neck_, **head_}), Layer(neck_))]
        for x0_ in (104, 108):                                     # the next piece beside the last dot corner to corner only; and beside half of them
            got.append([k_ for k_, _, _ in outline_problems(Layer({**neck_, **{p_: c_ for p_, c_ in head_.items() if p_[0] >= x0_}}))])
    finally:
        globals()['_whole_parts'] = _whole_parts_
    want(['colours' in g_ for g_ in got] == [False, True, False, True, False, True], 'the cut between two pieces of a figure: %r' % got)
    _corner_cases(want)
    # the notes settle a gap: body, so its fill is right and leaving it open is "not judged"; a line for another place or size settles nothing
    line_ = lambda box_, kind_: '- Figure mask: hero frame all %d,%d-%d,%d %s: the game fills it\n' % (box_ + (kind_,))
    def say(f_, text):
        got_ = judge_items([gapshot(ored, f_)], 1.0, a, notes_text=text)[0]
        return [int('call a gap of hero body' in got_.unsure.get('c', '')), len(got_['h'])]
    got = [say(fills['fixed'], ''), say(fills['fixed'], line_((7, 8, 16, 15), 'body')), say(fills['fixed'], line_((9, 8, 18, 15), 'body')),
           say(None, line_((7, 8, 16, 15), 'body')), say(fills['fixed'], line_((7, 8, 12, 15), 'body')), say(fills['fixed'], line_((7, 2, 16, 9), 'body')),
           say(fills['fixed'], line_((7, 8, 16, 15), 'hole')), say(None, '- Figure mask: hero body\n')]
    want(got == [[0, 1], [0, 0], [0, 0], [1, 0], [0, 1], [0, 1], [0, 1], [0, 1]], 'gaps settled in the notes, item c not judged and h faults: %r' % got)
    # the fault says the line to write; a line of that size a few rows higher still settles (scenery touching the head), 6 rows or another size not
    text_ = ' '.join(judge_items([gapshot(ored, fills['fixed'])], 1.0, a, notes_text='')[0]['h'])
    w_ = re.search(r'NAME frame all (\d+),(\d+)-(\d+),(\d+) body', text_)
    b_ = tuple(map(int, w_.groups())) if w_ else (0, 0, 0, 0)
    up_ = lambda n, wide=0: len(judge_items([gapshot(ored, fills['fixed'])], 1.0, a,
                                            notes_text=line_((b_[0], b_[1] - n, b_[2] + wide, b_[3] - n), 'body'))[0]['h'])
    got = [bool(w_), up_(0), up_(3), up_(BOX_HIGHER + 2), up_(3, 1)]
    want(got == [True, 0, 0, 1, 1], 'the line the h fault says to write, and the same box higher: %r (%r)' % (got, b_))
    # ... also a gap that is a part of its blank area: open to the outside by a slit (a chest at the neck). A line of another size settles nothing
    from nexclash import figmask as fm_
    slit_ = {(x, y) for x in (87, 88) for y in range(80, 88)}
    neck_ = bytearray(dots)
    for x, y in body_ - slit_:
        setbit(neck_, x, y, 1)
    lay_ = {**dict.fromkeys(body_ - slit_, (205, 205, 205)), **dict.fromkeys(gap_ | slit_, (0, 0, 0))}
    nshot = {'frame': 9, 'before_scr': bytes(neck_), 'after_scr': bytes(dots), 'layer': lay_, 'comparable': True, 'before_pic': looksbs.ula_picture(bytes(neck_)),
             'after_pic': looksbs.draw_layer(looksbs.ula_picture(bytes(dots)), lay_)}
    piece = max(_parts(dict.fromkeys(fm_.body_masks([(24, 24, {(x - 76, y - 80) for x, y in body_ - slit_})])[0].see_through(sure=True))) or [[]], key=len)
    pbox = tuple(f(p[k] for p in piece) for f, k in ((min, 0), (min, 1), (max, 0), (max, 1))) if piece else (0, 0, 0, 0)
    got = [len(judge_items([nshot], 1.0, a, notes_text=t)[0]['h']) for t in ('', line_(pbox, 'body'), line_((pbox[0], pbox[1], pbox[2] - 5, pbox[3]), 'body'))]
    want(got == [1, 0, 1], 'a gap open by a slit, settled by a line for the gap: %r, the gap %r' % (got, pbox))
    # the build keeps the figure on its own screen under the sprite: a filled leg gap over plain paper is still seen; over
    # scenery with no other moment it cannot be, and the item says so
    legs_ = {(x, y) for x in range(80, 96) for y in range(80, 104) if y < 92 or not 84 <= x < 92}
    under = bytearray(blank)
    for x, y in legs_:
        setbit(under, x, y, 1)
    boxed = {(x, y): (0, 0, 0) if (x, y) in legs_ else (205, 205, 0) for x in range(80, 96) for y in range(80, 104)}
    pics = {'before_pic': looksbs.ula_picture(bytes(under)), 'after_pic': looksbs.draw_layer(looksbs.ula_picture(bytes(under)), boxed)}
    twin = dict(pics, frame=9, before_scr=bytes(under), after_scr=bytes(under), layer=boxed, comparable=True)
    clean = {p_: c for p_, c in boxed.items() if p_ in legs_}
    want(len(filled_holes(twin)) == 1 and not filled_holes(dict(twin, layer=clean, after_pic=pics['before_pic'])),
         'a leg gap filled with the figure still on the build\'s screen: %r' % list(filled_holes(twin)))
    # a man against a door frame that is sprites too (batman): the two touch, and the ground between them is a gap of neither; a leg gap of
    # his own that is filled in still fails
    door_, arm_ = {(x, y) for x in range(104, 112) for y in range(76, 108)}, {(x, y) for x in range(96, 104) for y in (84, 85)}
    dscr_ = bytearray(under)
    for x, y in door_ | arm_:
        setbit(dscr_, x, y, 1)
    dgot_ = []
    for legs_filled in (False, True):
        dl_ = Layer({p_: (0, 0, 0) for p_ in legs_ | door_ | arm_})
        dl_.update({(x, y): (0, 205, 0) for x in range(98, 102) for y in range(89, 98)})        # solid paper of his sprite beside him, over black
        if legs_filled:
            dl_.update({(x, y): (255, 0, 0) for x in range(84, 92) for y in range(92, 104)})
        dl_.who = {p_: [9 if p_ in door_ else 3 if p_ in arm_ else 1] for p_ in dl_}
        dl_.box = {1: (80, 80, 16, 16), 2: (80, 96, 16, 16), 3: (96, 83, 16, 16), 9: (104, 76, 16, 16), 10: (104, 92, 16, 16)}
        ds_ = {'frame': 9, 'before_scr': bytes(dscr_), 'after_scr': bytes(blank), 'layer': dl_, 'comparable': True, 'before_pic': looksbs.ula_picture(bytes(dscr_)),
               'after_pic': looksbs.draw_layer(looksbs.ula_picture(bytes(blank)), dl_)}
        dgot_ += [_part_gaps(ds_, _parts(dl_)[0], (), ()), filled_holes(ds_)]
    want(dgot_[0] and not dgot_[1] and list(dgot_[3]) == [(80, 80)], 'a gap between a man and a door frame: joined %r, apart %r, his own gap filled %r'
         % (list(dgot_[0]), list(dgot_[1]), list(dgot_[3])))
    # nosferatu_the_vampyre: a spider in the gap between a man's arm and leg is no fill, whatever its colour and whether it touches him;
    # a gap his own sprite fills, in his colour or another, beside a second figure or not, and one a sprite of its own fills, still fails
    man_ = {(x, y) for x in range(80, 112) for y in range(80, 112) if y < 90 or x < 86 or x >= 106}      # a gap 20 wide, 22 high
    in_ = lambda x0, x1, y0, y1: {(x, y) for x in range(x0, x1) for y in range(y0, y1)}        # noqa: E731
    mscr_ = bytearray(blank)
    for x, y in man_:
        setbit(mscr_, x, y, 1)

    def stood(second=(), colour=(205, 0, 205), fill=(), fcol=(0, 0, 205), at=(94, 102)):
        """The man in sprites 0 to 3, a second figure in sprite 9 at another offset, his own sprites' fill. -> faults + 10 x figures judged"""
        l_, his = Layer({p_: (0, 0, 205) for p_ in man_}), lambda p_: (p_[0] >= 96) + 2 * (p_[1] >= 96)
        l_.who = {p_: [his(p_)] for p_ in man_}
        for p_ in fill:
            l_[p_], l_.who[p_] = fcol, [his(p_)]
        for p_ in second:                                          # behind him
            l_.who[p_] = [9] + l_.who.get(p_, [])
            l_.setdefault(p_, colour)
        l_.box = {0: (80, 80, 16, 16), 1: (96, 80, 16, 16), 2: (80, 96, 16, 16), 3: (96, 96, 16, 16)}
        if second:
            l_.box[9] = at + (16, 16)
        g_ = filled_holes({'frame': 9, 'before_scr': bytes(mscr_), 'after_scr': bytes(blank), 'layer': l_, 'comparable': True,
                           'before_pic': looksbs.ula_picture(bytes(mscr_)), 'after_pic': looksbs.draw_layer(looksbs.ula_picture(bytes(blank)), l_)})
        return len(g_) + 10 * g_.judged
    walks, free_in = in_(94, 110, 102, 116), in_(91, 101, 102, 118)       # touching him, partly behind him; standing free, out below
    got = [stood(), stood(walks), stood(walks, (0, 0, 205)), stood(free_in, at=(91, 102)), stood(free_in, (0, 0, 205), at=(91, 102)),
           stood(fill=in_(86, 96, 90, 100)), stood(fill=in_(86, 106, 90, 112), fcol=(205, 0, 205)), stood(walks, fill=in_(86, 93, 90, 104)),
           stood(walks, fill=in_(86, 93, 90, 104), fcol=(0, 205, 0)), stood(in_(88, 103, 93, 108), at=(88, 93))]
    want([g % 10 for g in got] == [0] * 5 + [1] * 5 and all(g // 10 for g in got), 'another figure in a gap (none, touching, the same colour, free, '
         'free in the same colour), a real fill (own colour, another colour, beside a figure, beside one in another colour, a sprite of its own): %r' % got)
    lost_ = judge_items([gapshot(ored, fills['fixed'], own=ored)], 1.0, a)[0]
    free_ = dict(gapshot(dots, None), layer={})
    want('h' in lost_.not_judged() and not lost_['h'] and filled_holes(gapshot(ored, fills['fixed'], own=ored), [free_]),
         'a figure on both screens over scenery: not said, or not seen by another moment of the room: %r' % lost_.unsure)
    # the standing answers' player colour: into the notes, from there to the look; no key, an unclear one or `none`: as it was
    note_ = '## Patch plan\n- Player colour: %s\n'
    keyed = lambda n_, w_: put_player_colour(note_ % n_, {'date': '2026-01-02', 'keys': {PLAYER_KEY: w_} if w_ else {}})      # noqa: E731
    want(keyed('dark white', 'bright yellow')[0] == note_ % 'chosen ink 6, bright 1: owner, 2026-01-02, "bright yellow"'
         and [keyed('dark white', w_)[0] == note_ % 'dark white' for w_ in ('', 'dark white', 'red or blue')] == [True] * 3
         and keyed('dark white', 'red or blue')[1] and keyed('none: the view is from the cockpit', 'bright yellow')[0] == note_ % 'none: the view is from the cockpit'
         and keyed('game ink 1, bright 1: his cells hold it', 'bright yellow')[0] == note_ % 'game ink 1, bright 1: his cells hold it'
         and [keyed('judged white: every room is black', w_)[0] == note_ % l_ for w_, l_ in (
             ('bright yellow', 'chosen ink 6, bright 1: owner, 2026-01-02, "bright yellow"'), ('dark white', 'chosen ink 7, bright 0: owner, 2026-01-02, "dark white"'),
             ('bright white', 'judged white: every room is black'), ('', 'judged white: every room is black'))] == [True] * 4,
         'the player colour key: %r' % (keyed('dark white', 'bright yellow'),))
    from nexclash import figoutline as fo_
    rims_ = figlog.FigureLog(split_outline)                     # a black outline that turns white over the run: item c
    for f in range(60):
        pts_ = {(x, y): (0, 205, 205) for x in range(2, 14) for y in range(2, 14)}
        col_ = ((0, 0, 0), (205, 205, 205))[f // 20 % 2]
        rims_.add(f, [(0, 10 + f, 10, col_, {**pts_, **{p_: col_ for p_ in fo_.outline(pts_)}})])
    want(any('outline in two colours' in t for t in judge_items([dict(shot, figures=rims_)], 1.0, a)[0]['c']), 'an outline that changes colour passed')
    # a black-lined figure, later with a shot, a yellow line, whose sprite's box touches its own: two figures (rampage); the shot close by: one
    def met(gap):
        log_ = figlog.FigureLog(split_outline)
        for f in range(40):
            box_ = lambda x0, n_, col_: {(x0 + x, y): col_ if x in (0, n_ - 1) or y in (0, n_ - 1) else (0, 205, 205) for x in range(n_) for y in range(n_)}
            one_ = [(0, 40, 40, (1,), box_(0, 14, (0, 0, 0)))]
            log_.add(f, one_ + ([(1, 56, 40, (2,), {(gap - 2 + x, 4): (205, 205, 0) for x in range(6)})] if f >= 20 else []))
        return 'outline in two colours' in ' '.join(log_.outlines())
    want((met(7), met(2)) == (False, True), 'a figure and its shot, apart and close: %r' % ((met(7), met(2)),))
    # the defaults a build must show: an outline on single-colour sprites, a dark-white figure for the player
    blob = {(x, y): (205, 205, 205) for x in range(80, 96) for y in range(80, 100)}
    ring8 = {**blob, **{p_: (0, 0, 0) for p_ in fo_.outline(blob)}}
    paint = lambda lay, c: {p_: c if v_ == (205, 205, 205) else v_ for p_, v_ in lay.items()}

    def shows(lay, text):
        it = judge_items([{'frame': 9, 'before_scr': blank, 'after_scr': blank, 'layer': lay, 'comparable': True, 'before_pic':
                           looksbs.ula_picture(blank), 'after_pic': looksbs.draw_layer(looksbs.ula_picture(blank), lay)}], 1.0, a, notes_text=text)[0]
        return [any('no outline on any' in t for t in it['c']), any(h_ in t for t in it['f'] for h_ in ('#FFFF00', '#00FFFF')), 'no figure shown has it' in it.player and 'player' not in it.unsure.get('f', '')]
    seen_ = presence_faults([{'layer': ring8}], _Rims(outline=1), '')
    want('1 of 1 figures shown have it (dark white, the default), not confirmed' in seen_[2] and not seen_[1], 'a figure in the colour: %r' % (seen_,))
    pick_ = '- Player colour: chosen ink %d, bright 1: owner, 2026-01-02, "yellow please"\n'      # the original here shows no yellow
    got = [shows(ring8, ''), shows(blob, ''), shows(blob, '- Figure outline: none: black figures on coloured paper\n'),
           shows(blob, '- Figure outline: none (owner): black on colour\n'), shows(paint(ring8, (205, 205, 0)), ''), shows(paint(ring8, (205, 205, 0)), '- Player colour: game ink 6, bright 0: the hero record at 0x9000\n'),
           shows(paint(ring8, (205, 205, 0)), '- Player colour: none: the view is from the cockpit\n'),
           shows(paint(ring8, (255, 255, 0)), pick_ % 6), shows(paint(ring8, (0, 255, 255)), pick_ % 6), shows(ring8, pick_ % 6)]
    want(not presence_faults([{'layer': blob}], _Rims(own=1), '')[0] and presence_faults([{'layer': blob}], _Rims(none=1), '')[0],
         'a line the game draws itself stands for the outline; none at all is a fault')
    want(presence_faults([{'layer': blob}], _Rims(none=1), '- Figure outline: nothing: black on colour\n')[1]['c'].startswith('the figure outline'),
         'an outline line that cannot be read was passed over')
    want([''.join('-CFU'[k_ + 1 if v_ else 0] for k_, v_ in enumerate(x)) for x in got] ==
         ['---', 'C--', '---', '---', '--U', '---', '---', '---', '-FU', '--U'],      # `game ink`: the default has the game's own colour; C no outline, F a foreign colour, U the player's not judged
         'the outline and player colour defaults: %r' % got)
    red_, yel_ = (205, 0, 0), (205, 205, 0)
    steady, varied = (judge_items([dict(shot, figures=walk(c))], 1.0, a) for c in ((red_, red_), (red_, yel_)))
    want('d' in steady[0].unsure and 'h' in steady[0].unsure, 'one figure, on neither screen: items d and h could not look')
    told_ = judge_items([dict(shot, figures=walk((red_, yel_)))], 1.0, a, game_colours='game')[0]
    for it_ in (steady[0], told_):
        it_.unsure.pop('d')
        it_.unsure.pop('h')
    want(checklist_text(steady[0]) == 'LOOK CHECKLIST: ' + '; '.join('%s pass' % k for k, _ in LOOK_ITEMS)
         and 'followed over 60 frames' in ' '.join(steady[1]), 'checklist line wrong: %r' % steady[1])
    want('one figure changes colour with its pose' in ' '.join(varied[0]['f']) and not colour_changes(
        [{'frame': f, 'layer': {(x, y): c for y, r_ in enumerate(l_) for x, k in enumerate(r_) if k == 'X'}}
         for f, l_, c in ((1, legs[0], red_), (2, legs[1], yel_))]), 'item f: a colour for each pose: %r' % varied[0]['f'])
    alone = judge_items([shot], 1.0, a)[0]
    want(list(alone.not_judged()) == ['d', 'f', 'h'] and 'h pass in part, not judged: no figure of the original' in checklist_text(alone),
         'item h could not look and did not say so: %r' % checklist_text(alone))
    alone.unsure.pop('d')
    alone.unsure.pop('h')
    both_ = Items(alone, f=['a fault'])
    both_.unsure = dict(alone.unsure)
    want(both_.not_judged() == {} and 'f FAIL' in checklist_text(both_), 'a fault listed as not judged')
    told = told_
    want('f pass in part, not judged: ' in checklist_text(alone) and not told['f'] and 'the game sets' in told.unsure['f']
         and 'f not judged' in agent_look_line('2026-12-22', alone, 1, 'pace 1.00')
         and list(alone.not_judged()) == ['f'] and alone.not_judged(('f',)) == {} and steady[0].not_judged() == {}
         and judge_items([dict(shot, figures=walk((red_, yel_)))], 1.0, a, game_colours='by type')[0]['f'],
         'item f not judged was not said, or `by type` hid one figure\'s change: %r' % checklist_text(alone))
    # a route that converts no figure by design (the notes name the sprite defaults not covered): c-e not applicable; a sprite
    # build that shows no sprite still fails c, and a declared no-sprite build that shows one fails c too
    nos = dict(shot, after_pic=before, layer={})
    decl = '- Default 1: not covered: no figure converted\n- Default 3: not covered: no sprite\n- Default 5: not covered: none shown\n'
    ni = judge_items([nos], 1.0, a, no_sprites=True)
    want(no_sprite_route(decl) and not no_sprite_route(decl.replace('1: not covered', '1: met')) and not no_sprite_route('')
         and not any(ni[0][k] for k in NO_SPRITE_NA) and 'c n/a; d n/a; e n/a' in ni[1][1] and 'PASS' in ni[1][0]
         and any('no sprite at any moment' in x for x in judge_items([nos], 1.0, a)[0]['c'])
         and any('declare a route with no sprites' in x for x in judge_items([shot], 1.0, a, no_sprites=True)[0]['c'])
         and 'not applicable' in agent_look_line('2026-12-22', ni[0], 1, 'pace 1.00', NO_SPRITE_NA),
         'no-sprite route judged wrong: %r / sprite build %r' % (ni, judge_items([nos], 1.0, a)[0]['c']))
    # f over the whole run: a colour the original shows at another moment passes; one it never shows still fails
    hud = looksbs.draw_layer(looksbs.ula_picture(blank), red)
    want(palette_problem(pic, hud) and palette_problem(pic, hud, run=[(205, 0, 0)]) is None
         and 'never shows over the run' in (palette_problem(pic, hud, run=[(0, 0, 205)]) or '')
         and not judge_items([dict(shot, before_pic=pic, after_pic=hud, run_colours=[(205, 0, 0)])], 1.0, a)[0]['f']
         and judge_items([dict(shot, before_pic=pic, after_pic=hud, run_colours=[(0, 0, 205)])], 1.0, a)[0]['f'],
         'item f over the run judged wrong')
    corner = bytearray(blank)
    corner[6912 - 1] = 0x3A                      # the last cell: red ink on white paper, its last pixel row (0x57FF) set
    want(shown_colours(blank) == {(205, 205, 205)} and (205, 0, 0) not in shown_colours(bytes(corner))
         and (205, 0, 0) in shown_colours(bytes(corner[:6143]) + b'\x01' + bytes(corner[6144:])),
         'shown_colours: paper always, ink only where the cell has a pixel')
    # c: a see-through hole inside the mask (paper inside the figure left transparent) fails; solid passes; a big window
    # the figure frames is no hole; see-through chosen explicitly skips it
    holed = {p: c for p, c in red.items() if p not in ((14, 14), (15, 14), (14, 15))}
    ring = {(x, y): (205, 0, 0) for x in range(10, 20) for y in range(10, 20) if x in (10, 19) or y in (10, 19)}
    want(mask_holes(red) == set() and mask_holes(holed) == {(14, 14), (15, 14), (14, 15)} and mask_holes(ring) == set(),
         'mask holes wrong: %r %r' % (sorted(mask_holes(holed)), sorted(mask_holes(ring))[:4]))
    # ... judged per sprite figure: two solid figures that touch round a background gap (a boat behind, a jellyfish in front,
    # boxes not tiled) leave no hole; one figure of two tiled sprites with a real hole across them still fails
    def two(boxes, holes=()):
        lay = Layer()
        for n_, (bx, by, xs) in enumerate(boxes):
            lay.box[n_] = (bx, by)
            for p_ in ((x_, y_) for x_ in xs for y_ in range(by, by + 16)):
                if p_ not in holes:
                    lay[p_] = (205, 0, 0)
                    lay.who.setdefault(p_, []).append(n_)
        return lay
    touch = two([(100, 60, range(108, 124)), (118, 62, range(125, 134))])
    for p_ in ((124, 62), (124, 76)):                    # the front figure closes the gap above and below
        touch[p_] = (0, 205, 0)
        touch.who[p_] = [1]
    tiled = two([(100, 60, range(100, 116)), (116, 60, range(116, 132))], holes={(115, 66), (116, 66), (116, 67)})
    tshot = dict(shot, layer=touch, after_pic=looksbs.draw_layer(looksbs.ula_picture(redscr), touch))
    want(mask_holes(dict(touch)) and mask_holes(touch) == set()
         and not any('see-through pixels inside' in x for x in judge_items([tshot], 1.0, a)[0]['c'])
         and mask_holes(tiled) == {(115, 66), (116, 66), (116, 67)},
         'mask holes per figure wrong: touching %r, one figure of two sprites %r' % (sorted(mask_holes(touch)), sorted(mask_holes(tiled))))
    # the build's own screen has no figure ink (the sprite carries the figure): the hole shows white paper where the original
    # draws its figure's ink, a real hole
    hshot = dict(shot, layer=holed, after_scr=blank, after_pic=looksbs.draw_layer(looksbs.ula_picture(blank), holed))
    hi = judge_items([hshot], 1.0, a)[0]
    # ... counted only inside the original's figure (owner, 2026-12-22): a fighter whose legs and shadow frame the floor that
    # the original shows there too (Way of the Exploding Fist) has no hole; the same pixels where the original draws its
    # figure's ink are still caught
    yel = bytes(6144) + bytes([0x30]) * 768                                   # the floor: yellow paper
    man = {(x, y): (205, 0, 0) for x in range(40, 52) for y in range(100, 116)
           if y < 110 or y >= 114 or x < 43 or x > 48}                         # body, two legs, the shadow under them
    gap = {(x, y) for x in range(43, 49) for y in range(110, 114)}
    inked = bytearray(yel)
    for x_, y_ in gap:
        inked[((y_ & 0xC0) << 5) | ((y_ & 7) << 8) | ((y_ & 0x38) << 2) | (x_ >> 3)] |= 0x80 >> (x_ & 7)
    drawn_ = bytearray(yel)
    for x_, y_ in man:
        setbit(drawn_, x_, y_, 1)
        setbit(inked, x_, y_, 1)
    drawn_ = bytes(drawn_)
    fist = dict(shot, before_scr=drawn_, before_pic=looksbs.ula_picture(drawn_), after_scr=yel, layer=man,
                after_pic=looksbs.draw_layer(looksbs.ula_picture(yel), man))
    ink_ = dict(fist, before_scr=bytes(inked), before_pic=looksbs.ula_picture(bytes(inked)))
    fc = lambda sh: [x for x in judge_items([sh], 1.0, a)[0]['c'] if 'see-through pixels inside' in x]
    want(mask_holes(man) == gap and original_figure_holes(fist, gap) == set() and not fc(fist)
         and original_figure_holes(ink_, gap) == gap and fc(ink_) and ' 24 see-through' in fc(ink_)[0],
         'item c inside the original\'s figure only: floor framed %r, figure ink %r' % (fc(fist), fc(ink_)))
    # see-through, a per-game setting from the original's evidence: the holes must show what the original shows there
    seen = dict(hshot, before_pic=hshot['after_pic'])                    # the original shows the same through the body
    unlike = dict(hshot, before_pic=looksbs.draw_layer(looksbs.ula_picture(redscr), red))
    want(hi['c'] and 'see-through pixels inside' in hi['c'][0] and not judge_items([seen], 1.0, a, see_through=True)[0]['c']
         and 'only 0 %' in ' '.join(judge_items([unlike], 1.0, a, see_through=True)[0]['c'])
         and see_through_setting('- See-through: yes: the original XORs the figures over scenery, no mask\n') == (True, None)
         and see_through_setting('- See-through: no, solid\n') == (False, None) and see_through_setting('') == (False, None)
         and see_through_setting('- See-through: yes\n')[0] and see_through_setting('- See-through: yes\n')[1],
         'item c (solid / see-through settings) judged wrong: %r' % hi)
    # h: a walker, legs apart, over a striped wall. The build's sprite as the body with its 1-pixel surround passes; the gap
    # between the legs filled in (the box, or every pixel inside the outline) fails; a fill that shows nothing (plain paper
    # of the fill's colour) and a figure the build's own screen still holds are not judged
    walker = {(x, y) for x in range(60, 72) for y in range(60, 68)} | {(x, y) for y in range(68, 78) for x in (60, 61, 62, 69, 70, 71)}
    legs = {(x, y) for x in range(63, 69) for y in range(68, 78)}
    wall = bytearray(bytes(6144) + bytes([0x38]) * 768)
    for y_ in range(56, 88, 2):
        for cx in range(6, 10):
            wall[((y_ & 0xC0) << 5) | ((y_ & 7) << 8) | ((y_ & 0x38) << 2) | cx] = 0xFF
    orig = bytearray(wall)
    for y_ in range(56, 88):
        for x_ in range(56, 76):
            if (x_, y_) in walker:
                orig[((y_ & 0xC0) << 5) | ((y_ & 7) << 8) | ((y_ & 0x38) << 2) | (x_ >> 3)] |= 0x80 >> (x_ & 7)
            elif any((x_ + i, y_ + j) in walker for i in (-1, 0, 1) for j in (-1, 0, 1)):      # the original's own mask surround
                orig[((y_ & 0xC0) << 5) | ((y_ & 7) << 8) | ((y_ & 0x38) << 2) | (x_ >> 3)] &= ~(0x80 >> (x_ & 7)) & 0xFF
    wall, orig = bytes(wall), bytes(orig)
    ring1 = {(x + i, y + j) for x, y in walker for i in (-1, 0, 1) for j in (-1, 0, 1)} - walker

    def hshot_(fill, scr=wall):
        lay = {**{p: (205, 205, 205) for p in fill}, **{p: (0, 0, 0) for p in walker}}
        return dict(shot, before_scr=orig, before_pic=looksbs.ula_picture(orig), after_scr=scr, layer=lay,
                    after_pic=looksbs.draw_layer(looksbs.ula_picture(scr), lay))
    hf = lambda sh: judge_items([sh], 1.0, a)[0]['h']
    good_h, filled_h = hshot_(ring1), hshot_(ring1 | legs)
    plainscr = bytes(6144) + bytes([0x38]) * 768
    plain_o = bytearray(plainscr)
    for x_, y_ in walker:
        plain_o[((y_ & 0xC0) << 5) | ((y_ & 7) << 8) | ((y_ & 0x38) << 2) | (x_ >> 3)] |= 0x80 >> (x_ & 7)
    unseen = dict(hshot_(ring1 | legs, plainscr), before_scr=bytes(plain_o), before_pic=looksbs.ula_picture(bytes(plain_o)))
    want(not hf(good_h) and hf(filled_h) and ' 16 sprite pixels' in hf(filled_h)[0] and not hf(unseen)
         and not hf(hshot_(ring1 | legs, orig)) and not judge_items([filled_h], 1.0, a, see_through=True)[0]['h'],
         'item h (a filled gap) judged wrong: good %r, filled %r, unseen %r' % (hf(good_h), hf(filled_h), hf(unseen)))
    # h and c only where the original shows the same picture in the same place: a right build 1 or 2 pixels out of step, or in
    # another pose, is not judged (never a fault); in step its filled gap still fails, and so does a hole in its body
    def drawn_as(sh_, pts_):
        b_ = bytearray(wall)
        for p_ in pts_ | {(x + i, y + j) for x, y in pts_ for i in (-1, 0, 1) for j in (-1, 0, 1)}:
            setbit(b_, p_[0], p_[1], p_ in pts_)
        return dict(sh_, before_scr=bytes(b_), before_pic=looksbs.ula_picture(bytes(b_)))
    shut = {(x, y) for x in range(60, 72) for y in range(60, 78) if y < 68 or 63 <= x < 69}
    off = [judge_items([drawn_as(good_h, w_)], 1.0, a)[0] for w_ in [{(x + d_, y) for x, y in walker} for d_ in (0, 1, 2, 3)] + [shut]]
    want([(len(x['h']), 'h' in x.unsure) for x in off] == [(0, False)] + [(0, True)] * 4 and hf(drawn_as(filled_h, walker))
         and not hf(drawn_as(filled_h, {(x + 2, y) for x, y in walker})), 'item h with the original out of step: %r' % [(x['h'], x.unsure) for x in off])
    loop_ = {(x, y) for x in range(60, 74) for y in range(60, 74) if not (64 <= x < 70 and 64 <= y < 70)}
    nick = {(61, 61), (62, 61), (61, 62)}
    open_ = lambda body_, at_: (lambda lay: judge_items([drawn_as(dict(shot, after_scr=wall, layer=lay, after_pic=looksbs.draw_layer(  # noqa: E731
        looksbs.ula_picture(wall), lay)), at_)], 1.0, a)[0])({p_: (0, 0, 0) for p_ in body_})
    got = [open_(loop_, loop_), open_(loop_, {(x + 3, y) for x, y in loop_}), open_(loop_ - nick, loop_)]
    got = [(sum('see-through' in t for t in g_['c']), 'the same place and pose' in g_.unsure.get('c', '')) for g_ in got]
    want(got == [(0, False), (0, True), (1, False)], 'item c with the original out of step: %r' % got)
    # a closed plain region (a shirt, a ring): body or hole is asked, filled in or left open; a `- Figure mask:` line settles it,
    # and so does the scenery the original shows through it
    shirt = {(x, y) for x in range(60, 76) for y in range(60, 80)} - {(x, y) for x in range(64, 72) for y in range(66, 74)}
    inner_ = {(x, y) for x in range(64, 72) for y in range(66, 74)}

    def panel(fill_, line_='', scenery_=plainscr):
        b_ = bytearray(scenery_)
        for x, y in shirt | {(x + i, y + j) for x, y in shirt for i in (-1, 0, 1) for j in (-1, 0, 1)} - inner_:
            setbit(b_, x, y, (x, y) in shirt)
        lay = {**{p_: (0, 0, 0) for p_ in shirt}, **{p_: (0, 205, 205) for p_ in inner_ if fill_}}
        it = judge_items([dict(shot, before_scr=bytes(b_), before_pic=looksbs.ula_picture(bytes(b_)), after_scr=scenery_, layer=lay, after_pic=looksbs.
                               draw_layer(looksbs.ula_picture(scenery_), lay))], 1.0, a, notes_text=line_)[0]
        return ('F' if it['h'] else '-') + ('?' if 'body or hole' in it.unsure.get('h', '') and '- Figure mask: NAME frame all 4,6-11,13 hole|body:' in it.unsure['h'] else '-')
    says = '- Figure mask: hero frame all 4,6-11,13 %s: its picture\n'
    got = [panel(1), panel(0), panel(1, says % 'body'), panel(1, says % 'hole'), panel(0, says % 'hole'), panel(1, '', wall), panel(0, '', wall)]
    want(got == ['-?', '-?', '--', 'F-', '--', 'F-', '--'], 'a closed plain region: %r' % got)
    # two right figures, each with its outline, one partly behind the other: no fault at any distance; a diagonal outline behind is one
    n4_ = lambda b_, rim_, col_: {**{p_: (0, 0, 0) for p_ in {(x + i, y + j) for x, y in b_ for i, j in rim_} - b_}, **{p_: col_ for p_ in b_}}     # noqa: E731
    cross_ = [(1, 0), (-1, 0), (0, 1), (0, -1)]
    round_ = {(x, y) for x in range(12) for y in range(14) if (x in (0, 11)) + (y in (0, 13)) < 2}

    def couple(dx, dy, rim_):
        lay = Layer()
        for n_, (ox, oy, r_, c_) in enumerate(((80, 60, rim_, (205, 205, 0)), (80 + dx, 60 + dy, cross_, (0, 205, 205)))):
            lay.box[n_] = (ox - 1, oy - 1)
            for p_, k_ in n4_({(ox + x, oy + y) for x, y in round_}, r_, c_).items():
                if p_ in lay:
                    lay.under.setdefault(p_, []).append(lay[p_])
                lay[p_] = k_
                lay.who.setdefault(p_, []).append(n_)
        return [k_ for k_, _, _ in outline_problems(lay)]
    got = [(dx, dy, couple(dx, dy, cross_)) for dx in range(0, 15) for dy in (0, 3, 4, 8) if couple(dx, dy, cross_)]
    want(not got and 'diagonal' in couple(6, 6, cross_ + [(1, 1), (-1, -1), (1, -1), (-1, 1)]), 'two outlined figures that overlap: %r' % got)
    # d: two overlapping figures; the original shows the later one (its paper over 14-17) in front of the back one's ink
    deep = bytearray(_inked(bytes(6144) + bytes([0x38]) * 768, 1, 1, 2, 2))
    front = {(x, y) for x in range(14, 18) for y in range(14, 18)}
    for x_, y_ in front:
        deep[((y_ & 0xC0) << 5) | ((y_ & 7) << 8) | ((y_ & 0x38) << 2) | (x_ >> 3)] &= ~(0x80 >> (x_ & 7)) & 0xFF
    deep = bytes(deep)

    def stack(top_is_front):
        lay = Layer({p_: (0, 0, 0) for p_ in red})            # the back figure: ink (black) over the whole square
        for p_ in front:
            if top_is_front:
                lay.under[p_] = [lay[p_]]
                lay[p_] = (205, 205, 205)                      # the front figure's paper (solid inside its mask) on top
            else:
                lay.under[p_] = [(205, 205, 205)]
        return lay
    good_d, bad_d = stack(True), stack(False)
    dshot = dict(shot, before_scr=deep, before_pic=looksbs.ula_picture(deep), after_scr=bytes(6144) + bytes([0x38]) * 768, layer=good_d)
    want('d' not in judge_items([dict(dshot, after_pic=looksbs.draw_layer(looksbs.ula_picture(dshot['after_scr']), good_d))], 1.0, a)[0].unsure,
         'item d with two figures over each other was not judged')
    want(depth_votes(deep, good_d) == (16, 0) and depth_problem(deep, good_d) is None and depth_votes(deep, bad_d) == (0, 16)
         and 'reversed' in (depth_problem(deep, bad_d) or ''), 'item d (depth) judged wrong: %r %r' % (depth_votes(deep, good_d), depth_votes(deep, bad_d)))
    # the build's own screen is the scenery with the figures moved to sprites (blank here): a real reversal is still caught
    plainbg = bytes(6144) + bytes([0x38]) * 768
    want(depth_votes(deep, good_d, after_scr=plainbg) == (16, 0) and depth_votes(deep, bad_d, after_scr=plainbg) == (0, 16),
         'item d with the build\'s scenery: %r %r' % (depth_votes(deep, good_d, after_scr=plainbg), depth_votes(deep, bad_d, after_scr=plainbg)))
    dshot = dict(shot, before_scr=deep, after_scr=plainbg, before_pic=looksbs.ula_picture(deep), layer=bad_d,
                 after_pic=looksbs.draw_layer(looksbs.ula_picture(plainbg), bad_d))
    want(judge_items([dshot], 1.0, a)[0]['d'], 'a reversed depth passed the look')
    # the moment's frame ended inside the original's screen copy: its next frame shows the order right. A real reversal stays
    # one: the next frames say the same, or show no overlap at all
    mid_ = bytearray(deep)
    for x_, y_ in front:
        setbit(mid_, x_, y_, 1)
    got = [bool(judge_items([dict(dshot, before_next=n_)], 1.0, a)[0]['d']) for n_ in ([bytes(mid_)], [deep, deep], [plainbg], [])]
    want(got == [False, True, True, True], 'item d, a frame that ends inside the original\'s copy: %r' % got)
    # ... but scenery never votes (hudson_hawk, out of step: the build's two birds overlap on a wire where the original shows
    # the bare wire): no vote, where the old count read the wire as the back bird in front
    def rows(scr, ys, x0=0, x1=255):
        b = bytearray(scr)
        for y_ in ys:
            for x_ in range(x0, x1 + 1):
                b[((y_ & 0xC0) << 5) | ((y_ & 7) << 8) | ((y_ & 0x38) << 2) | (x_ >> 3)] |= 0x80 >> (x_ & 7)
        return bytes(b)
    wire = rows(plainbg, (40, 41))
    birds = Layer()
    for p_ in ((x, y) for x in range(145, 152) for y in range(39, 42)):
        birds[p_], birds.under[p_] = (205, 205, 205), [(0, 0, 0)]     # the front bird's paper over the back one's ink
    wshot = dict(shot, before_scr=wire, after_scr=wire, before_pic=looksbs.ula_picture(wire), layer=birds,
                 after_pic=looksbs.draw_layer(looksbs.ula_picture(wire), birds))
    want(depth_problem(wire, birds) and depth_votes(wire, birds, after_scr=wire) == (0, 0) and not judge_items([wshot], 1.0, a)[0]['d'],
         'item d read scenery as the front figure: %r' % (depth_votes(wire, birds, after_scr=wire),))
    # ... and an XOR-drawn original does not vote (international_match_day's ball over the halfway line: ink over ink cancels)
    line = rows(plainbg, (100, 101))
    xball = rows(rows(plainbg, (99,), 100, 103), (100, 101), 0, 255)
    xb = bytearray(xball)
    for y_ in (100, 101):
        xb[((y_ & 0xC0) << 5) | ((y_ & 7) << 8) | ((y_ & 0x38) << 2) | (100 >> 3)] &= 0xF0     # 100-103 XOR to paper
    xball = bytes(xb)
    ball = Layer()
    for p_ in ((x, y) for x in range(100, 104) for y in range(99, 102)):
        ball[p_], ball.under[p_] = (0, 0, 0), [(205, 205, 205)]       # the ball's ink over another sprite's paper
    want(depth_problem(xball, ball) and depth_votes(xball, ball, after_scr=line) == (0, 0),
         'item d voted on an XOR-drawn original: old %r, new %r' % (depth_votes(xball, ball), depth_votes(xball, ball, after_scr=line)))
    # ... nor an overlap whose back sprite the original does not show then (ms_pac_man's ghost, 62 frames out of step); with both
    # figures in the original a wrong order still fails
    ghost_ = {(x, y) for x in range(100, 114) for y in range(100, 114)}
    pac_ = {(x, y) for x in range(110, 124) for y in range(100, 114)}
    both_ = Layer()
    for p_ in ghost_ | pac_:
        both_.who[p_] = [2] * (p_ in ghost_) + [0] * (p_ in pac_)
        both_[p_] = (205, 205, 205) if p_ in pac_ and p_ in ghost_ else (0, 0, 0)     # the front one's paper over the back one's ink
        if p_ in ghost_ and p_ in pac_:
            both_.under[p_] = [(0, 0, 0)]
    def ink_(pts):
        scr_ = bytearray(plainbg)
        for x, y in pts:
            scr_[((y & 0xC0) << 5) | ((y & 7) << 8) | ((y & 0x38) << 2) | (x >> 3)] |= 0x80 >> (x & 7)
        return bytes(scr_)
    want(depth_votes(ink_(pac_), both_, after_scr=plainbg) == (0, 0) and depth_problem(ink_(pac_ | ghost_), both_, after_scr=plainbg),
         'item d with a figure the original does not show: %r, with both %r' % (
             depth_votes(ink_(pac_), both_, after_scr=plainbg), depth_votes(ink_(pac_ | ghost_), both_, after_scr=plainbg)))
    # e: a sprite where the original shows no ink; f: a figure in the paper's own colour; g: the scenery changed
    far = {(x, y): (205, 0, 0) for x in range(100, 110) for y in range(100, 110)}
    white = {p_: (205, 205, 205) for p_ in red}
    # e after a timing divergence (A219): the build's own game drew the figure there (its ink under the sprite), so the moments
    # are out of step and it is judged against the build's own screen; a stale sprite (no ink of the build's game under it)
    # is still caught
    shifted = _inked(blank, 12, 12, 13, 13)                   # the build's own screen: its game's figure under the sprite
    # a rope one dot wide, in steps, from a figure the original shows: its pieces are no figures; far from any figure they are one left-over
    rope_ = {(120 + i, 100 - 2 * i - j): (0, 0, 0) for i in range(12) for j in (0, 1)}
    body_ = {(x, y): (0, 0, 0) for x in range(112, 124) for y in range(101, 113)}
    seen_at = _inked(blank, 14, 12, 15, 14)
    hung, loose = left_behind(seen_at, Layer({**rope_, **body_}), blank), left_behind(seen_at, Layer({(x + 60, y): c for (x, y), c in rope_.items()}), blank)
    want(hung == [] and len(loose) == 1 and len(left_behind(blank, Layer({**rope_, **body_}), blank)) == 1,
         'a rope on a figure: %r, a rope alone: %r' % (hung, loose))
    stale, moved = left_behind(blank, far, blank), left_behind(blank, far, shifted)
    sshot = {'frame': 600, 'before_scr': blank, 'before_pic': pic, 'after_scr': blank,
             'after_pic': looksbs.draw_layer(pic, far), 'layer': far}
    mshot = dict(sshot, after_scr=shifted, after_pic=looksbs.draw_layer(looksbs.ula_picture(shifted), far))
    want(stale == [(100, 100)] and not stale.resynced and moved == [] and moved.resynced == [(100, 100)]
         and judge_items([sshot], 1.0, a)[0]['e'] and not judge_items([mshot], 1.0, a)[0]['e']
         and any('out of step' in x for x in judge_items([mshot], 1.0, a)[1]),
         'item e after a timing shift: stale %r, shifted %r' % (stale, moved))
    # e with a whole-tile opaque sprite (16x16, mostly paper pixels) over the build's own sparse unit tile after a timing
    # divergence: judged on its ink pixels, so it is the build's own figure; the same sprite over a blank cell of the build's
    # screen, or with its paper over the build's ink, is still left behind
    dots = [(96 + i, 96 + i) for i in range(16)] + [(111 - i, 96 + i) for i in range(16)]
    tile = {(x, y): (205, 205, 0) if (x, y) in dots else (0, 0, 0) for x in range(96, 112) for y in range(96, 112)}
    unit_attr = bytearray(blank)
    for cy in (12, 13):
        for cx in (12, 13):
            unit_attr[6144 + cy * 32 + cx] = 0x06            # paper 0, ink 6: the unit tile's own attribute
    own = bytearray(unit_attr)
    for x, y in dots:
        own[((y & 0xC0) << 5) | ((y & 7) << 8) | ((y & 0x38) << 2) | (x >> 3)] |= 0x80 >> (x & 7)
    on_own, on_blank = left_behind(blank, tile, bytes(own)), left_behind(blank, tile, bytes(unit_attr))
    under_ink = left_behind(blank, tile, _inked(bytes(unit_attr), 12, 12, 13, 13))
    want(on_own == [] and on_own.resynced == [(96, 96)] and on_blank == [(96, 96)] and under_ink == [(96, 96)]
         and own_ink(bytes(own), tile, list(tile)) == 1.0,
         'item e, whole-tile opaque sprite: own tile %r/%r, blank cell %r, paper over ink %r'
         % (list(on_own), on_own.resynced, list(on_blank), list(under_ink)))
    # one figure of two sprites half a box apart (batman's door frame): figures() cuts it in two, and at the cut the line looks like a
    # corner; a real corner pixel, with nothing beside it, still fails
    seams_ = []
    for corner_ in (False, True):
        door_ = Layer()
        for x in range(40, 64):
            for y in range(56, 72):
                edge_ = y in (56, 71) or x in (40, 48, 63)
                if corner_ or (x, y) not in ((40, 56), (40, 71), (63, 56), (63, 71)):
                    door_[(x, y)], door_.who[(x, y)] = (0, 0, 0) if edge_ else (182, 182, 182), [1 if x < 48 else 2]
        door_.box = {1: (40, 56, 16, 16), 2: (48, 56, 16, 16)}
        seams_.append([(k_, n_) for k_, _, n_ in outline_problems(door_)])
    want(len(figures(door_)) == 2 and seams_ == [[], [('diagonal', 4)]], 'the seam of a figure cut in two, without and with corners: %r' % seams_)
    # e with outline sprites round a body the game draws on the ULA (`- See-through: yes`, pogo): the outline falls apart at its corners;
    # its pieces are one figure, right while the build's own screen has the body in it; left over bare scenery, or beside a stray
    # line of ink, it is caught, once
    body_ = {(x, y) for x in range(98, 110) for y in range(98, 110)}
    rim_ = Layer({(x + i, y + j): (0, 0, 0) for x, y in body_ for i, j in ((1, 0), (-1, 0), (0, 1), (0, -1)) if (x + i, y + j) not in body_})
    rim_.who, rim_.box = {p_: [3] for p_ in rim_}, {3: (96, 96, 16, 16)}
    drawn_ = bytearray(blank)
    for x, y in body_:
        drawn_[((y & 0xC0) << 5) | ((y & 7) << 8) | ((y & 0x38) << 2) | (x >> 3)] |= 0x80 >> (x & 7)
    got_ = [left_behind(blank, rim_, scr_, see_) for scr_, see_ in ((bytes(drawn_), True), (blank, True), (_inked(blank, 13, 12, 13, 12), True), (bytes(drawn_), False))]
    want([len(g_) for g_ in got_] == [0, 1, 1, 4] and len(got_[0].resynced) == 1 and left_behind(bytes(drawn_), rim_, blank, True) == [],
         'item e, an outline-only sprite: %r' % [list(g_) for g_ in got_])
    # item e in a timing-random game: the original's figure elsewhere is "not comparable", never a pass or a fault; a stray with
    # the states agreeing, one that stands through two moments, or one in a game that is not random still fails
    elsewhere, one_ = _inked(blank, 2, 2, 3, 3), {(x, y): (0, 205, 205) for x in range(100, 108) for y in range(100, 108)}
    rshot = dict(sshot, before_scr=elsewhere, after_scr=blank, layer=one_, random=True)
    got_ = [judge_items(shots_, 1.0, a) for shots_ in ([rshot], [dict(rshot, random=False)], [dict(rshot, before_scr=blank)],
                                                      [rshot, dict(rshot, frame=rshot['frame'] + 300)])]
    want([bool(g_[0]['e']) for g_ in got_] == [False, True, True, True] and 'not comparable' in got_[0][0].unsure.get('e', '')
         and unmatched_figures(elsewhere, blank, one_) == [(16, 16)] and not unmatched_figures(elsewhere, elsewhere, one_),
         'item e in a timing-random game: %r' % [(bool(g_[0]['e']), g_[0].unsure.get('e')) for g_ in got_])
    want(timing_random(blank, [elsewhere, blank, elsewhere]) and not timing_random(blank, [elsewhere, blank, blank])
         and not timing_random(blank, []), 'timing-random game not told')
    hung_ = {(x, y): (205, 205, 205) for x in range(16, 24) for y in range(16, 24)}
    shown_ = _inked(bytes(6144) + bytes([7]) * 768, 2, 2, 2, 2)
    gone_ = bytes(6144) + bytes([7]) * 768
    got_ = [left_behind(gone_, hung_, gone_, False, r) for r in (([shown_], [gone_, shown_]), ([shown_], [gone_]), ([gone_], [shown_]), None)]
    want([len(g_) for g_ in got_] == [0, 1, 1, 1] and len(got_[0].flicker) == 1,
         'item e: a flicker is shown before and after; a figure that went, or one that only comes, is left behind: %r' % got_)
    black_, yellow_ = bytes(6144) + bytes(768), bytes(6144) + bytes([0x30]) * 768     # dots left of a sprite cut away
    dots_ = {(55, 119): (0, 0, 0), (64, 119): (0, 0, 0)}
    got_ = [left_behind(black_, dots_, black_), left_behind(yellow_, dots_, yellow_), left_behind(black_, {(55, 119): (205, 205, 205)}, black_)]
    want([len(g_) for g_ in got_] == [0, 2, 1] and len(got_[0].unseen) == 2,
         'item e: black dots on black show nothing; on yellow, or white on black, they are left behind: %r' % got_)
    want(left_behind(redscr, red) == [] and left_behind(redscr, far) == [(100, 100)] and hidden_figures(redscr, white) == [(10, 11)]
         and hidden_figures(redscr, red) == [] and scenery_share(redscr, redscr, red) == 1.0
         and scenery_share(_inked(redscr, 0, 8, 31, 23), redscr, red) < SCENERY_MATCH,
         'items e / f / g judged wrong: %r %r' % (left_behind(redscr, far), hidden_figures(redscr, white)))
    # a figure whose pattern is never sent (trashman's cars, sent with OUTINB, which the boot model skipped): attributes alone
    # put two sprites on the road. Pattern sent: nothing said; not sent: item c fails; a DMA may have sent it: c and e not judged
    for g_sent, g_dma in ((True, False), (False, False), (False, True)):
        g_tap = SpriteTap(None, {'nr': {0x15: 1}, 'nrlog': []})
        g_tap.write_port(None, 0x303B, 0)
        for v in [0x11] * 128 + ([0x22] * 128 if g_sent else []):       # 4-bit patterns 0 and (or not) 1
            g_tap.write_port(None, 0x5B, v)
        if g_dma:
            g_tap.write_port(None, 0x6B, 0xCF)
        g_tap.write_port(None, 0x303B, 0)
        for v in (100, 60, 0, 0xC0, 0x80, 140, 60, 0, 0xC0, 0xC0, 140, 250, 0, 0xC1, 0x80):    # the third below the window
            g_tap.write_port(None, 0x57, v)
        g_lay = shown_layer(g_tap)
        g_road = bytes(6144) + bytes([7]) * 768
        g_shot = {'frame': 5, 'before_scr': g_road, 'after_scr': g_road, 'layer': g_lay, 'before_pic': looksbs.ula_picture(g_road),
                  'after_pic': looksbs.draw_layer(looksbs.ula_picture(g_road), g_lay)}
        g_c, g_open = unsent_patterns([g_shot])
        g_items = judge_items([g_shot], 1.0, a)[0]
        g_seen = (any('never sent' in t for t in g_items['c']), 'never sent' in g_items.unsure.get('c', ''), 'e' in g_items.unsure)
        want(bool(g_lay) and (len(g_c), bool(g_open)) == (int(not g_sent and not g_dma), g_dma)
             and g_seen == (not g_sent and not g_dma, g_dma, not g_sent), 'items c / e, a pattern %s: %r %r %r' % (
                 'sent' if g_sent else 'never sent (DMA)' if g_dma else 'never sent', g_c, g_open, g_seen))
    # item g compares what shows: 80 blank black cells with another ink are the same scenery (trashman); another paper, bright
    # on coloured paper, a flash, or the ink under a set pixel is not
    g_road = bytes(6144) + bytes([0x07]) * 768
    g_recol = lambda scr, v: scr[:6144] + bytes([v]) * 80 + scr[6224:]     # the first 80 cells
    g_lines, g_paper = _inked(g_road, 0, 0, 31, 2), bytes(6144) + bytes([0x17]) * 768
    g_same, g_other = scenery_share(g_road, g_recol(g_road, 0x43), {}), 1 - 80 / 768
    g_diff = [scenery_share(x, g_recol(x, v), {}) for x, v in ((g_road, 0x17), (g_paper, 0x57), (g_road, 0x87), (g_lines, 0x43))]
    want(g_same == 1.0 and all(abs(d - g_other) < 1e-9 for d in g_diff), 'item g, blank cells: %r %r' % (g_same, g_diff))
    # and pixels whose ink is their paper: other bytes under black on black, or red on red, are the same scenery, as an empty cell of that
    # paper is; the same bytes with an ink that shows, another paper, or a flash are not
    g_text = _inked(g_road, 0, 0, 31, 2)
    g_put = lambda scr, v: scr[:6144] + bytes([v]) * 96 + scr[6240:]          # the three rows with the text
    g_hid = [scenery_share(g_put(x, v), g_put(y, w), {}) for x, v, y, w in ((g_text, 0x40, g_road, 0x40), (g_text, 0x00, g_road, 0x47), (g_text, 0x12, g_road, 0x12), (g_text, 0x12, g_road, 0x17))]
    g_shown = [scenery_share(g_put(x, v), g_put(y, w), {}) for x, v, y, w in ((g_text, 0x40, g_text, 0x47), (g_text, 0x47, g_road, 0x47), (g_text, 0x12, g_road, 0x1B), (g_text, 0x80, g_road, 0x80),
                                                                      (g_text, 0x12, g_road, 0x52))]
    want(set(g_hid) == {1.0} and all(d < 1.0 for d in g_shown), 'item g, ink that is the paper: %r %r' % (g_hid, g_shown))
    # the owner's rules of 2026-12-22: one fixed colour per figure type; outlines 1 pixel, 4-neighbour, one colour; items carry
    # their colour inside their own shape and outline, never in attribute squares
    n4 = lambda sh: {q for x, y in sh for q in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1))} - set(sh)
    yel, blk, wht = (205, 205, 0), (0, 0, 0), (205, 205, 205)
    man = {(x, y) for x in range(40, 52) for y in range(40, 54) if not (x < 44 and y > 48)}     # an L, so its mirror differs
    line4 = n4(man)
    good = {**{p_: yel for p_ in man}, **{p_: blk for p_ in line4}}
    n8 = {(x + dx, y + dy) for x, y in man for dx in (-1, 0, 1) for dy in (-1, 0, 1)} - man
    diag = {**{p_: yel for p_ in man}, **{p_: blk for p_ in n8}}                              # 8 neighbours: corners
    two = {**{p_: blk for p_ in n4(set(man) | line4)}, **good}                                 # a second ring
    duo = {**{p_: yel for p_ in man}, **{p_: (blk if p_[0] < 46 else wht) for p_ in line4}}
    kinds = lambda lay: [k_ for k_, _, _ in outline_problems(lay)]
    lines_o = bytearray(blank)                                 # the original: the figure's own lines, on plain paper
    for x_, y_ in ((x, y) for x in range(45, 50) for y in (42, 45, 47)):
        lines_o[((y_ & 0xC0) << 5) | ((y_ & 7) << 8) | ((y_ & 0x38) << 2) | (x_ >> 3)] |= 0x80 >> (x_ & 7)
    known = {'before_scr': bytes(lines_o), 'after_scr': blank, 'comparable': True}
    spots = {p_: blk if _bit(lines_o, *p_) else yel for p_ in man}     # black lines and two black details in the body
    spots.update({(x, y): blk for x in range(45, 51) for y in range(41, 47)})
    det, det8 = ({**{p_: blk for p_ in ring_}, **spots} for ring_ in (line4, n8))
    want(kinds(det) == [] and kinds(det8) == ['diagonal'], 'an outline with black detail inside: %r, 8-neighbour %r' % (kinds(det), kinds(det8)))
    want(outline_problems(two).splits[0][1].kind == 'unsure' and [k_ for k_, _, _ in outline_problems(two, known)] and
         not outline_problems(good, known), 'a 2-pixel outline: %r, with the original known %r' % (kinds(two), list(outline_problems(two, known))))
    want(kinds(good) == [] and kinds(diag) == ['diagonal'] and 'thick' in [k_ for k_, _, _ in outline_problems(two, known)] and kinds(duo) == ['colours']
         and kinds({p_: yel for p_ in man}) == [],
         'outline shape: 4-neighbour %r, 8-neighbour %r, 2 pixels %r, two colours %r'
         % (kinds(good), kinds(diag), kinds(two), kinds(duo)))
    move = lambda lay, dx, col=None, flip=False: {((2 * 46 - x if flip else x) + dx, y): (col if col and c_ == yel else c_)
                                                  for (x, y), c_ in lay.items()}
    m1 = {'frame': 100, 'layer': good}
    same = [m1, {'frame': 200, 'layer': move(good, 100, flip=True)}]
    cyan = [m1, {'frame': 200, 'layer': move(good, 100, (0, 205, 205))}]
    want(colour_changes(same) == [] and len(colour_changes(cyan)) == 1 and 'two colours' in colour_changes(cyan)[0]
         and colour_changes([{'frame': 1, 'layer': {**good, **move(good, 100, (0, 205, 205))}}]) != [],
         'fixed colour: one colour (mirrored) %r, a colour change %r' % (colour_changes(same), colour_changes(cyan)))
    want(figure_colours_setting('- Figure colours: game: the colour byte at IX+5 changes per level')[0] is True
         and figure_colours_setting('- Figure colours: game')[1] and not figure_colours_setting('- Figure colours: fixed')[0]
         and attribute_squares_setting('- Attribute squares: kept: the boss is a 64 x 64 attribute block')[0] is True
         and attribute_squares_setting('- Attribute squares: kept')[1], 'figure colours / attribute squares settings read wrong')
    # a figure the look could not read is said, one that is right beside it or not; a figure with no outline beside one that has it
    # is a fault; an outline the notes declare and none shows is one
    at_ = lambda lay, dx: {(x + dx, y): c for (x, y), c in lay.items()}                              # noqa: E731
    bare_ = {p_: (205, 0, 0) for p_ in man}
    three_ = {p_: ((205, 0, 0), (0, 205, 205), yel)[(p_[1] - 40) // 5] for p_ in man}

    def seen_c(figs, notes_='- Figure outline: shape: its own\n', n_=1, **k):
        lay = Layer()
        for i, f in enumerate(figs):
            lay.update(at_(f, 60 * i))
            lay.who.update({p_: [i] for p_ in at_(f, 60 * i)})
            lay.box[i] = (39 + 60 * i, 39)
        both_ = dict(shot, before_scr=blank, after_scr=blank, before_pic=looksbs.ula_picture(blank), layer=lay,
                     after_pic=looksbs.draw_layer(looksbs.ula_picture(blank), lay))
        it = judge_items([both_] * n_, 1.0, a, notes_text='## Patch plan\n' + notes_, **k)[0]
        return [int(any(w in t for t in it['c'])) for w in ('in a single colour show no outline', 'none of')] + [
            int('the outline of 1 of 2 figure(s), never read' in it.unsure.get('c', ''))]
    got = [seen_c(x) for x in ([good, good], [good, two], [good, bare_], [good, three_], [three_, three_])]
    want(got == [[0, 0, 0], [0, 0, 1], [1, 0, 0], [0, 0, 0], [0, 1, 0]], 'outlines per figure: %r' % got)
    dark_ = judge_items([dict(shot, before_scr=blank, after_scr=blank, layer=Layer({**at_(good, 0), **{p_: blk for p_ in at_(bare_, 60)}}))], 1.0, a,
                        notes_text='## Patch plan\n- Figure outline: shape: its own\n')[0]
    want(not dark_['c'] and '1 black figure(s) beside outlined ones' in dark_.unsure.get('c', ''), 'a black figure beside an outlined one: %r %r' % (dark_['c'], dark_.unsure))
    # one figure that needs no outline, told by its colour; every other bare one stays a fault, and a line that says nothing is said
    want(no_outline_setting('## Patch plan\n- Chosen: x\n\n## Facts\n- Figure without outline: yellow kite: blue sky all round it\n')[0] == [[6, 0, 'kite']], 'the line outside the Patch plan')
    here_, alone_ = '- Figure without outline: red ', lambda notes_, *figs: judge_items([dict(shot, before_scr=blank, after_scr=blank, layer=Layer(
        {p_: c_ for i_, f_ in enumerate(figs) for p_, c_ in at_(f_, 60 * i_).items()}))], 1.0, a, notes_text='## Patch plan\n- Figure outline: shape: its own\n' + notes_)[0]
    kite_, bat_ = here_ + 'kite: yellow sky all round it\n', {p_: (0, 205, 0) for p_ in man}
    for what_, notes_, figs_, fault_, word_ in (
            ('declared', kite_, (good, bare_), 0, ''), ('declared, alone on show', kite_, (bare_,), 0, ''), ('not declared', '', (good, bare_), 1, 'dark red <what it is>'),
            ('another bare figure', kite_, (bare_, bat_), 1, ''), ('another beside an outlined one', kite_, (good, bare_, bat_), 1, 'dark green'),
            ('no evidence', here_ + 'kite: it is\n', (good, bare_), 1, 'gives no evidence'), ('no colour', '- Figure without outline: kite: yellow sky all round it\n', (good, bare_), 1, 'names no colour'),
            ('a colour no bare figure has', here_.replace('red', 'cyan') + 'kite: yellow sky all round it\n', (good, bare_), 1, 'has that colour'),
            ('bright is another colour', here_.replace('red', 'bright red') + 'kite: yellow sky all round it\n', (good, bare_), 1, 'has that colour'),
            ('the player\'s colour', kite_ + '- Player colour: game ink 2, bright 0: the record at 0x9000\n', (good, bare_), 1, 'player'),
            ('the player\'s colour by level', kite_ + '- Player colour: game by level: the table at 0x9000\n', (good, bare_), 1, 'player'),
            ('black', here_.replace('red', 'black') + 'kite: yellow sky all round it\n', (good, bare_), 1, 'black')):
        it_ = alone_(notes_, *figs_)
        told_ = ' '.join(it_['c'] + [it_.unsure.get('c', '')])
        want(any('no outline' in t or 'shows one' in t for t in it_['c']) == bool(fault_) and word_ in told_ and (word_ or fault_ or NO_OUTLINE not in told_),
             'a figure without outline, %s: %r %r' % (what_, it_['c'], it_.unsure))
    want(seen_c([good, bare_], '- Figure outline: none: black figures on coloured paper\n') == [0, 0, 0] == seen_c([three_, three_], ''),
         'an outline settled as none, or never declared on painted figures')
    # the original's own mask surround, 2 pixels thick, is no line of the game's; the scenery's ink it hides says so
    ring2 = {(x + i, y + j) for x, y in man for i in (-2, -1, 0, 1, 2) for j in (-2, -1, 0, 1, 2)} - man
    full, cleared = bytearray([0xFF] * 6144 + [0x07] * 768), bytearray([0xFF] * 6144 + [0x07] * 768)
    for p_ in ring2:
        setbit(cleared, p_[0], p_[1], 0)
    lay2 = {**{p_: blk for p_ in ring2}, **{p_: wht for p_ in man}}
    mshot = {'frame': 1, 'before_scr': bytes(cleared), 'after_scr': bytes(full), 'layer': lay2, 'comparable': True, 'before_pic':
             looksbs.ula_picture(bytes(cleared)), 'after_pic': looksbs.draw_layer(looksbs.ula_picture(bytes(full)), lay2)}
    seen2 = bytearray(full)                                          # no scenery under the figure itself: the original's shows, so judged
    for p_ in man:
        setbit(seen2, p_[0], p_[1], 0)
    got = [(True in own_lines([m_]).values(), [q[1].kind for q in outline_problems(lay2, m_).splits], [k_ for k_, _, _ in outline_problems(lay2, m_)])
           for m_ in (mshot, dict(mshot, after_scr=bytes(seen2)))]
    want(got[0] == (False, ['unsure'], []) and not got[1][0] and 'thick' in got[1][2], 'a mask surround, 2 pixels, read as the game\'s own line: %r' % got)
    lay3 = {**{p_: blk for p_ in n8}, **{p_: wht for p_ in man}}
    b3 = bytearray(full)
    for p_ in n8:
        setbit(b3, p_[0], p_[1], 0)
    s3 = dict(mshot, before_scr=bytes(b3), layer=lay3, before_pic=looksbs.ula_picture(bytes(b3)), after_pic=looksbs.draw_layer(looksbs.ula_picture(bytes(full)), lay3))
    want([q[1].kind for q in outline_problems(lay3, s3).splits] == ['unsure'], 'a 1-pixel line with corners that may be the mask\'s surround: %r' % outline_problems(lay3, s3))
    # `game` covers as many changing figures as it names; one with no name, and which figure it is, stay open
    from nexclash.figlog import FigureLog
    flash = FigureLog()
    for f in range(80):
        flash.add(f, [(n_, 20 + f, 20 + 60 * n_, (n_, f // 16 % 2), {(i, j): (yel, wht)[f // 16 % 2] for i in range(9 + n_) for j in range(12) if i < 6 or j > 3})
                      for n_ in (0, 1)])
    line_ = '- Figure colours: game: %sits colour byte changes per level'
    got = [(len(x[0]), bool(x[2])) for x in (figure_colour_faults([{'figures': flash}], 'game', figure_colours_names(line_ % t))
                                             for t in ('', 'the boss: ', 'the boss, the thief: ', 'the boss and the thief: '))]
    want(got == [(0, True), (1, False), (0, True), (0, True)] and figure_colour_faults([{'figures': FigureLog()}], 'game')[2],
         '`game` with and without the figures it is for: %r' % got)
    # items the notes keep on the ULA: item g not judged; kept declared, converted, or a panel's own items: as before
    got = [('keep on the ULA' in judge_items([dict(shot)], 1.0, a, notes_text='- Default 2: ' + t, squares_kept='kept:' in t)[0].unsure.get('g', '')) for t in (
        'met: scenery, HUD, platforms, items and text stay on the ULA: the plot hook', 'met: scenery, HUD, score and text stay on the ULA',
        'met: scenery, HUD (score, item slots) stay on the ULA', 'met: every item is a sprite; the scenery stays on the ULA',
        'met: scenery and items stay on the ULA\n- Attribute squares: kept: one shared cell block')]
    want(got == [True, False, False, False, False], 'items kept on the ULA: %r' % got)
    # a walker with a new picture every frame, in the cell's ink: followed by its place; one that only crossed cells of its colour: open
    def walk(inks):
        log = FigureLog()
        for f in range(240):
            x, k_, i_ = f % 200, f % 4, inks[f % 200 // 40 % len(inks)]
            c_ = looksbs.STD[i_]
            img_ = {(i, j): c_ for i in range(4, 12) for j in range(11)}
            img_.update({(i, j): c_ for j in range(11, 16) for i in (4 + k_, 5 + k_, 10 - k_, 11 - k_)})
            log.add(f, [(0, x, 80, (k_, i_), img_)], bytes(inks[cx // 5 % len(inks)] for cx in range(32)) * 24)
        r_ = figure_colour_faults([{'figures': log}])
        return bool(r_[0]), 'only crossed cells' in (r_[2] or '')
    want((walk((7, 5)), walk((7,))) == ((True, False), (False, True)), 'a picture new every frame: %r' % ((walk((7, 5)), walk((7,))),))
    # item g: a pickup that never moves on a square of its own, in every room; the same cells like those round them; item d: seen or not
    def pickup(attr, n_=2):
        scr = bytearray(blank)
        for cy in (5, 6):
            for cx in (5, 6):
                scr[6144 + cy * 32 + cx] = attr
        lay = {(x, y): (205, 0, 0) for x in range(42, 54) for y in range(42, 54)}
        pics_ = dict(before_scr=bytes(scr), after_scr=bytes(scr), layer=lay, before_pic=looksbs.ula_picture(bytes(scr)),
                     after_pic=looksbs.draw_layer(looksbs.ula_picture(bytes(scr)), lay))
        return 'its own square' in str(judge_items([dict(shot, frame=9 + i, **pics_) for i in range(n_)], 1.0, a)[0].unsure.get('g', '')).replace("the figure's own", 'its own')
    want([pickup(0x32), pickup(0x38)] == [True, False], 'a pickup on its own attribute square: not said, or said of a clean one')
    # see-through: item h does not apply, and the player's colour is still open
    see_ = judge_items([shot], 1.0, a, see_through=True, notes_text='- See-through: yes: the original XORs it\n')[0]
    want('h n/a' in checklist_text(see_, True) and 'h' not in see_.not_judged() and see_.player and 'passed: a, b, c, e, g; in part: f; NOT JUDGED: d; h not' in agent_look_line('2026-01-02', see_, 1, 'pace 1.00')
         and 'h not applicable' in agent_look_line('2026-01-02', see_, 1, 'pace 1.00'), 'a see-through game: %r, %r' % (checklist_text(see_, True), agent_look_line('2026-01-02', see_, 1, 'pace 1.00')))
    # a hook's write that the ROM swallows, seen over the sprite build's run
    rw_ = [judge_items([dict(shot, rom_writes=w_)], 1.0, a)[0]['a'] for w_ in ({(0x2802, 0x2810): (0x5A, 0)}, {})]
    want(len(rw_[0]) == 1 and 'writes into ROM' in rw_[0][0] and rw_[1] == [], 'a hook\'s write into ROM: %r' % rw_)
    # attribute squares: the original paints the cells under its figure (yellow paper); the build keeps them or not
    paint = lambda scr, lay: bytes(scr[:6144]) + bytes(0x30 if i in figure_cells(lay) else scr[6144 + i] for i in range(768))
    far = move(good, 100)
    o1, o2 = paint(blank, good), paint(blank, far)
    clean = [dict(m1, before_scr=o1, after_scr=blank), {'frame': 200, 'layer': far, 'before_scr': o2, 'after_scr': blank}]
    kept = [dict(m1, before_scr=o1, after_scr=o1), {'frame': 200, 'layer': far, 'before_scr': o2, 'after_scr': paint(o2, good)}]
    klog_ = CellLog()
    for f_, scr_, lay_ in ((90, blank, None), (100, o1, good), (200, kept[1]['after_scr'], far)):
        klog_.add(f_, scr_[6144:6912], [(min(lay_)[0], min(p_[1] for p_ in lay_), 16, 16)] if lay_ else ())
    kept[1]['cells_log'] = klog_
    sq = attribute_squares(kept)
    want(attribute_squares(clean) == [] and any('as attribute squares' in x for x in sq) and any('behind' in x for x in sq),
         'attribute squares: clean %r, kept %r' % (attribute_squares(clean), sq))
    # an energy bar of one row, shorter at the other moment, with a figure over its end (rampage): no square; a figure's own row of cells is one, also
    # when it is a cell away from scenery of its colour
    def bar_(cells_, short_, row_=8):
        at_ = lambda cs: bytes(6144) + bytes(0x20 if i // 32 == row_ and i % 32 in cs else 0x68 for i in range(768))
        over_ = {(x, y): (0, 0, 0) for x in range(8 * 8 + 1, 8 * 10 - 1) for y in range(8 * row_ + 1, 8 * row_ + 7)}
        away2_ = {(x, y): (0, 0, 0) for x, y in ((x + 100, y + 60) for x, y in over_)}
        one_, two_ = at_(cells_), at_(short_)
        return attribute_squares([dict(m1, layer=over_, before_scr=one_, after_scr=one_), {'frame': 200, 'layer': away2_, 'before_scr': two_, 'after_scr': two_}])
    got = [bool(bar_(*b_)) for b_ in ((range(2, 10), range(2, 8)), ((8, 9), ()), ((2, 3, 4, 8, 9), (2, 3, 4)))]
    want(got == [False, True, True], 'item g, a bar that got shorter under a figure, a square, a square near its colour: %r' % got)
    # an ink colour in an empty black cell under the figure shows nothing (roller_coaster: 0x46 against 0x40); with one dot in the cell it does
    def inked_(dot):
        bits_ = bytes(1 if dot and i < 256 else 0 for i in range(6144))
        room_, ink_ = bits_ + bytes([0x40]) * 768, bits_ + bytes(0x46 if i in figure_cells(good) else 0x40 for i in range(768))
        return attribute_squares([dict(m1, before_scr=ink_, after_scr=ink_), {'frame': 200, 'layer': far, 'before_scr': room_, 'after_scr': room_}])
    want(min(figure_cells(good)) < 256 and inked_(False) == [] and any('as attribute squares' in x for x in inked_(True)),
         'item g, ink in an empty black cell: %r, in one with a dot: %r' % (inked_(False), inked_(True)))
    # whose square it is: the build's own frames tell (underground). The original's trail alone passes; one cell the build leaves fails, beside
    # a trail elsewhere too; with no frames, or a sprite there from the start in a cell both changed, it is not judged
    under_ = sorted(figure_cells(good) - figure_cells(far))
    def squares_(build, orig, first=blank, frames_=True, orig_first=blank, wrote=None):
        """build / orig: {cell: colour} each side shows at frame 200, the figure gone from `good` to `far`; first: the build before it came; wrote:
        the original's writes to its colours."""
        dye = lambda scr, d: bytes(scr[:6144]) + bytes(d.get(i, scr[6144 + i]) for i in range(768))
        a_, b_, box_ = dye(blank, build), dye(blank, orig), lambda l_: (min(l_)[0], min(p_[1] for p_ in l_), 16, 16)
        logs_ = CellLog(), CellLog()
        for f_, scr_, lay_ in ((90, first, None), (100, blank, good), (200, a_, far)):
            if scr_ is not None:
                logs_[0].add(f_, scr_[6144:6912], [box_(lay_)] if lay_ else ())
        for f_, scr_ in ((90, orig_first), (100, orig_first), (200, b_)):
            logs_[1].add(f_, scr_[6144:6912])
        logs_[1].wrote = wrote
        more_ = dict(cells_log=logs_[0], before_log=logs_[1]) if frames_ else {}
        got_ = attribute_squares([dict(m1, before_scr=blank, after_scr=blank, **more_), {'frame': 200, 'layer': far, 'before_scr': b_, 'after_scr': a_, **more_}])
        return len(got_), len(got_.open), re.findall(r'in (\d+) cell', str(got_))
    trail_, one_ = {c_: 0x42 for c_ in under_[1:]}, {under_[0]: 0x42}
    # a figure there from the start (phantomas' bird): the original's cells were coloured by the room's drawer (0x9000), or after it by the figure's
    # (0xA000), before the first frame of the stay. The build keeps the room's colour: clean; it leaves a square where the original shows the room:
    # a fault; neither shows the room's, or nobody saw who wrote: not judged
    room_ = {c_: [(98, 0x9000, blank[6144 + c_])] for c_ in range(768)}
    bird_ = {c_: h_ + [(99, 0xA000, 0x42)] * (c_ in under_) for c_, h_ in room_.items()}
    dyed_ = lambda v_: bytes(blank[:6144]) + bytes(v_ if i in under_ else blank[6144 + i] for i in range(768))                           # noqa: E731
    all_, third_ = {c_: 0x42 for c_ in under_}, {c_: 0x46 for c_ in under_}
    got = [squares_({}, all_, first=None, orig_first=dyed_(0x42), wrote=bird_), squares_(all_, {}, first=None, wrote=room_), squares_(third_, all_, first=None, orig_first=dyed_(0x42), wrote=bird_),
           squares_({}, all_, first=None, orig_first=dyed_(0x42)), squares_({}, all_, first=None, orig_first=dyed_(0x42), wrote={c_: h_[1:] for c_, h_ in bird_.items() if h_[1:]}),
           squares_(all_, {}, first=None, wrote={c_: [(98, 0x9000 + c_ % 8, blank[6144 + c_])] for c_ in range(768)})]
    n_ = str(len(under_))
    want(got == [(0, 0, []), (1, 0, [n_]), (0, 1, []), (0, 1, []), (0, 1, []), (1, 0, [n_])], 'item g, a figure that stands there from the start: %r' % got)
    want([squares_({}, trail_), squares_(one_, trail_), squares_(one_, {}), squares_({}, trail_, frames_=False), squares_({}, trail_, first=None),
          squares_(one_ | trail_, {}, first=None, orig_first=blank, wrote=room_)] == [(0, 0, []), (1, 0, ['1']), (1, 0, ['1']), (0, 1, []), (0, 1, []), (1, 0, [str(len(under_))])],
         'item g, whose square it is: the original\'s trail %r, one of the build beside it %r, one alone %r, no frames %r, there from the start %r, only the build changed %r'
         % (squares_({}, trail_), squares_(one_, trail_), squares_(one_, {}), squares_({}, trail_, frames_=False), squares_({}, trail_, first=None),
            squares_(one_ | trail_, {}, first=None, wrote=room_)))
    bare_ = {'frame': 200, 'layer': far, 'before_scr': bytes(blank[:6144]) + bytes(trail_.get(i, blank[6144 + i]) for i in range(768)), 'after_scr': blank}
    bare_ = judge_items([dict(m, before_pic=looksbs.ula_picture(m['before_scr']), after_pic=looksbs.draw_layer(looksbs.ula_picture(blank), m['layer']), comparable=True)
                         for m in (dict(m1, before_scr=blank, after_scr=blank), bare_)], 1.0, a)[0]
    want(not bare_['g'] and 'the build or the original changed' in bare_.not_judged().get('g', ''), 'item g with no frames to tell by, not said: %r' % bare_.unsure.get('g'))
    # the same screens with the scenery scrolled on between the two moments: a yellow wall stands in the cells the figure left, no square
    wall = lambda scr, xs: bytes(scr[:6144]) + bytes(0x30 if i % 32 in xs and i < 384 else scr[6144 + i] for i in range(768))
    cols = sorted({i % 32 for i in figure_cells(good)})
    pan = [dict(m1, before_scr=wall(blank, cols), after_scr=wall(blank, cols)),
           {'frame': 200, 'layer': far, 'before_scr': wall(blank, [c + 6 for c in cols]), 'after_scr': wall(blank, [c + 6 for c in cols])}]
    # ... and ink left in the blank cells round a figure is no other scenery (wizard_s_lair): its squares still fail
    left_ = [dict(m) for m in kept]
    both_ = figure_cells(good) | figure_cells(far)                    # round both figures: either's squares would do
    near_ = {c_ + d_ for c_ in both_ for d_ in (-33, -32, -31, -1, 1, 31, 32, 33)} - both_
    left_[0]['after_scr'] = bytes(v_ if i < 6144 or i - 6144 not in near_ or _cell_ink(kept[0]['after_scr'], (i - 6144) % 32, (i - 6144) // 32) else v_ & 0xF8 | (v_ + 3) & 7
                                  for i, v_ in enumerate(kept[0]['after_scr']))
    want(left_[0]['after_scr'] != kept[0]['after_scr'] and any('as attribute squares' in x for x in attribute_squares(left_)),
         'ink left in blank cells hid the attribute squares: %r' % attribute_squares(left_))
    want(_same_room(pan[0]['after_scr'], pan[1]['after_scr'], figure_cells(good) | figure_cells(far)) and attribute_squares(pan) == [],
         'attribute squares in a room that scrolled: %r' % attribute_squares(pan))
    pics = lambda ms: [dict(m, before_pic=looksbs.ula_picture(m['before_scr']),
                            after_pic=looksbs.draw_layer(looksbs.ula_picture(m['after_scr']), m['layer'])) for m in ms]
    want(judge_items(pics(kept), 1.0, a)[0]['g'] and not judge_items(pics(kept), 1.0, a, squares_kept=True)[0]['g']
         and not judge_items(pics(clean), 1.0, a)[0]['g'], 'item g: attribute squares judged wrong: %r'
         % judge_items(pics(kept), 1.0, a)[0]['g'])
    cy = [dict(m, layer=move(m['layer'], 0, (0, 205, 205))) if m['frame'] == 200 else m for m in clean]
    want(any('two colours' in x for x in judge_items(pics(cy), 1.0, a)[0]['f'])
         and not any('two colours' in x for x in judge_items(pics(cy), 1.0, a, game_colours=True)[0]['f'])
         and any('diagonally' in x for x in judge_items(pics([dict(clean[0], layer=diag)]), 1.0, a)[0]['c'])
         and not any('outline' in x for x in judge_items(pics(clean), 1.0, a)[0]['c']),
         'items c / f: colour change %r, declared game colours, outline' % judge_items(pics(cy), 1.0, a)[0]['f'])
    # A1 / B1: a Default 4 line that reads the colour from the screen at run time fails, citing the new rule
    d4 = default4_problem('- Default 4: met: per frame the ink of the screen cell under the figure, at the hook')
    want(default4_problem("- Default 4: met: one colour a figure, the ink of the room cell at the figure's middle line")
         and default4_problem("- Default 4: met: Wilf white: the cells under them in the original hold ink 7") is None,
         'Default 4: a cell at the figure\'s middle is read from the screen; a census of the original is not')
    want(d4 and 'owner rule 2026-12-22' in d4 and default4_problem('- Default 4: met: one fixed colour per figure type, the '
                                                                  'player dark white (Spectrum white, not bright)') is None
         and default4_problem('- Default 4: met: per frame from the cell under the figure\n- Figure colours: game: the colour '
                              'byte at IX+5 of each figure changes per level') is None
         and default4_problem('- Default 4: met: per frame from the cell under the figure\n- Figure colours: by type: two guards '
                              'share one shape'),
         'Default 4 colour rule judged wrong: %r' % d4)
    want(outlines_wanted({}) and outlines_wanted({'keys': {'Outlines': 'yes, black'}})
         and not outlines_wanted({'keys': {'Outlines': 'no'}}), 'outlines: allowed with no line, refused only by `Outlines: no`')
    # the pace fix: two rounds of faster hooks (the same build again stays in its round), then carry on to the look
    s0, v, n = pace_fix(None, 'b1', 0.90)
    s1, v1, n1 = pace_fix(s0, 'b1', 0.90)
    s2, v2, n2 = pace_fix(s1, 'b2', 0.92)
    s3, v3, _ = pace_fix(s2, 'b3', 0.93)
    want((v, n, v1, n1, v2, n2, v3) == ('fix', 1, 'fix', 1, 'fix', 2, 'park') and pace_fix(s3, 'b4', 0.96)[1] == 'ok'
         and pace_fix(None, 'b1', None)[1] == 'ok' and pace_fix(None, 'b1', 0.9599)[1] == 'fix', 'pace fix rounds wrong')
    jl = [json.dumps({'stage': 'B2', 'result': 'PARKED', 'line': 'look: x; look: pace ratio 0.90 below the threshold 0.95'}),
          json.dumps({'stage': 'B2', 'result': 'UNPARKED', 'line': 'reason: speed it up'}),
          json.dumps({'stage': 'B2', 'result': 'PARKED', 'line': 'look: pace ratio 0.90 below the threshold 0.95'})]
    e = earlier_speed_builds(jl)
    sa, va, na = pace_fix(None, 'c1', 0.90, earlier=e)
    want(e == 1 and (va, na) == ('fix', 2) and pace_fix(sa, 'c2', 0.90)[1] == 'park' and earlier_speed_builds(jl[:1]) == 0,
         'A193: earlier speed builds since the pace question were not counted as rounds (%r, %r, %r)' % (e, va, na))
    # the agent-judged look: one line per moment from the agent; the Look line is below an owner's and leaves the look owed
    ml = '- Look moment 1: same room, the hero solid\n- Look moment 2: ok\n'
    want(moment_lines(ml, 2) == ({1: 'same room, the hero solid'}, [2]), 'moment lines wrong: %r' % (moment_lines(ml, 2),))
    al = agent_look_line('2026-12-21', {}, 2, 'pace 0.97 (simulator)')
    twice = put_look(put_look('# n\n- Look: 2026-12-20, owner words here\n', al), al)
    want(agent_judged(field(twice, 'Look')) and DEFER in al and twice.count(AGENT) == 1 and 'owner words here' in twice
         and look_owed(put_owed('', owed_line('2026-12-21', 'x')) + al + '\n', ok), 'agent look line wrong: %r' % twice)
    want('speed revisit' in judge([shot], 0.96, a)[1][0] and 'speed revisit' not in judge([shot], 1.0, a)[1][0],
         'the look line does not name the speed revisit: %r' % judge([shot], 0.96, a)[1])
    # faster than the original breaks the timing rule: flagged, not a fail
    fast = judge([shot], 1.10, a)
    want(fast[0] == [] and 'runs fast' in fast[1][0] and 'runs fast' not in judge([shot], 1.02, a)[1][0]
         and [runs_fast(x) for x in (1.02, 1.0201, 1.03, None)] == [False, True, True, False]
         and field(put_flag('# Z\n', FAST_KEY, fast_line('2026-12-20', 1.1, 'simulator')), FAST_KEY).startswith('2026-12-20, ratio 1.10')
         and FAST_KEY not in put_flag(put_flag('# Z\n', FAST_KEY, 'x'), FAST_KEY, None),
         'a faster build: %r' % (fast,))
    want(any('pace not measured' in x for x in judge([shot], None, a)[0]), 'an unmeasured pace passed')
    want(any('outline' in x for x in judge([dict(shot, layer=rim, after_pic=looksbs.draw_layer(looksbs.ula_picture(redscr), rim))], 0.95, a)[0]),
         'outlines passed with no standing answer for them')
    # a moment the sprite build never reached parks; a moment taken at another build frame says so
    lost = dict(shot, after_frame=None, after_scr=None, after_pic=None, layer={}, passes=40)
    r, ln = judge([shot, lost], 0.95, a)
    want(any('never reached' in x for x in r) and not any('palette' in x for x in r), 'a moment the build never reached: %r' % r)
    want('(build frame 330)' in judge([dict(shot, after_frame=330)], 0.95, a)[1][0], 'the build frame of an aligned moment not shown')
    # moments by game progress: a build at half the pace shows the original's screen of N passes later in frames, not
    # another screen (seen on a 0.91-pace build: a different screen at the last frame, a false colour and room fail)
    hm = held_menu()                             # a menu that needs a key held: the moments come after the start schedule
    hm_text = held_menu(at='0x9000')             # the notes' `Pace pass` as text: counted as the address, not 0 passes
    want(all(x.get('run_colours') for x in hm), 'capture gave no run colours for item f')
    # item f over the whole run: the build turns magenta at pass 50, the original at 300 (after the last moment, within the
    # build's 2x limit): the original's run goes on for its colours and f passes; an original that never shows it still fails
    lc, never = late_colour(300), late_colour(5000)
    mag = (205, 0, 205)
    fl = lambda shots: judge_items(shots, 1.0, a)[0]['f']
    want(mag in lc[0]['run_colours'] and not fl(lc) and mag not in never[0]['run_colours'] and fl(never)
         and 'never shows over the run' in fl(never)[0],
         'item f over the run: late %r %r, never %r' % (lc[0]['run_colours'], fl(lc), fl(never)[:1]))
    bad.extend(_recorded_check(never, mag, fl))
    _content_cases(want)
    want([x['passes'] for x in hm_text] == [x['passes'] for x in hm] and all(x['passes'] for x in hm_text),
         'a text pass address was not counted: %r' % [x['passes'] for x in hm_text])
    want(len(hm) == 4 and all(x['frame'] > 300 and x['passes'] for x in hm) and not still_screen(hm),
         'held-key menu: the look moments are not in play: %r' % [(x['frame'], x['passes']) for x in hm])
    menu = [{'frame': f, 'before_scr': redscr, 'before_pic': before, 'after_scr': redscr, 'after_pic': before, 'layer': {},
             'passes': 3} for f in (300, 600, 900, 1200)]
    got = judge(menu, 0.95, a)[0]
    want(len(got) == 1 and got[0].startswith(NO_PLAY) and not (judge([shot, dict(shot, frame=600, after_scr=other)], 0.95, a)[0]
                                                                   or [''])[0].startswith(NO_PLAY), 'the same still screen at every moment: %r' % got)
    early = judge(held_menu('20-90:1'), 0.95, a)[0]
    want(still_screen(held_menu('20-90:1')) and early and 'start keys do not reach play' in early[0]
         and not any('sprite' in x or 'room' in x for x in early), 'a held key let go too early (never in play): %r' % early)
    # moments out of step by a few frames (way_of_the_exploding_fist: 6) align by the nearest screen with no pass address and
    # by the pass count with one, and pass; a build that drifts to another screen is NOT COMPARABLE, never a pass
    for at_ in (None, 0x9000):
        osh = offset_pair(6, at_)
        oj = judge_items(osh, 1.0, a, no_sprites=True)
        want(all(x['after_scr'] == x['before_scr'] and x['after_frame'] - x['frame'] == 6 and x['comparable'] for x in osh)
             and not [t for k_ in oj[0] for t in oj[0][k_]] and 'PASS' in oj[1][0]
             and sum(1 for t in oj[1] if t.startswith('LOOK ALIGN: ')) == 4 and '(+6)' in oj[1][2],
             'an out-of-step pair (6 frames, pass address %r) did not align: %r' % (at_, [(x['frame'], x['after_frame']) for x in osh]))
    dr = offset_pair(6, 0x9000, room=0x18)
    dj = judge_items(dr, 1.0, a, no_sprites=True)
    want(not any(x['comparable'] for x in dr) and not_comparable(dr) and 'NOT COMPARABLE' in dj[1][0] and 'PASS' not in dj[1][0]
         and not dj[0]['b'] and 'NOT COMPARABLE' in dj[1][2], 'a drifted room judged: %r' % dj[1][:3])
    # f: a blinking cell (on in the build's frame, off in the original's) is left out; a wrong colour on aligned scenery or a
    # sprite is still caught
    pill = bytearray(plainbg)
    pill[6144 + 40] = 0x68                                      # bright cyan paper: a power pill, on in the build's frame only
    pshot = dict(shot, before_scr=plainbg, before_pic=looksbs.ula_picture(plainbg), after_scr=bytes(pill),
                 after_pic=looksbs.ula_picture(bytes(pill)), layer={}, run_colours=None)
    want(judge_items([dict(pshot, blink=[40])], 1.0, a)[0]['f'] == [] and judge_items([pshot], 1.0, a)[0]['f']
         and judge_items([dict(dshot, layer={(60, 60): (0, 205, 205)}, after_pic=looksbs.draw_layer(looksbs.ula_picture(plainbg),
                                                                                                     {(60, 60): (0, 205, 205)}),
                               blink=list(range(768)))], 1.0, a)[0]['f'],
         'item f: blink left out %r, aligned wrong colour %r' % (judge_items([dict(pshot, blink=[40])], 1.0, a)[0]['f'],
                                                                 judge_items([pshot], 1.0, a)[0]['f']))
    want(blink_cells({100: bytes(768), 104: bytes([7]) + bytes(767), 130: bytes([1]) * 768}, 100) == {0}
         and blink_cells({100: bytes([0x80]) + bytes(767)}, 100) == {0}, 'blink cells wrong')
    want(not drift_problems(0x9000) and drift_problems(None), 'moments not aligned by the pass count: %r / %r' % (
        drift_problems(0x9000), drift_problems(None)))
    # a timing-random game: the build's start room differs from the before side's at phase 0 only by timing. Plain capture
    # parks on the room; with the control phases the unmodified before side shows the build's room (and says which phase);
    # a build colour no control run shows still parks (seen: a start room picked from the frame phase parked a good build)
    r0, _, _ = timing_rooms(0x30, controls=())
    r1, ph1, _ = timing_rooms(0x30)
    r2, ph2, _ = timing_rooms(0x18)
    want(r0 and not r1 and set(ph1) == {19997} and r2 and set(ph2) == {0}, 'interrupt-phase controls: %r / %r %r / %r %r' % (
        r0, r1, ph1, r2, ph2))
    # the same when only the bitmap differs (every attribute agrees: seen, hooks that shift the game flow failed c and g);
    # a build whose bitmap no control run shows still fails g
    b0, b1, b2 = timing_rooms(0x30, controls=(), bitmap=True), timing_rooms(0x30, bitmap=True), timing_rooms(0x18, bitmap=True)
    want(not b0[0] and max(b0[2]) < SCENERY_MATCH and set(b1[1]) == {19997} and min(b1[2]) == 1.0
         and set(b2[1]) == {0} and max(b2[2]) < SCENERY_MATCH, 'bitmap-only phase drift: %r / %r / %r' % (b0, b1, b2))
    # a build a step behind in game flow is taken at the frame whose bitmap matches (attributes alone took the first one);
    # one that never shows the original's bitmap still fails g
    fb, fw = flow_behind(0x0F), flow_behind(0x11)
    want(min(fb) == 1.0 and max(fw) < SCENERY_MATCH, 'bitmap window a step behind: %r / %r' % (fb, fw))
    # pressed once, the start keys leave a side on the title after its first game over (seen: the original's menu against
    # the build's game-over screen, "not the same room"): after RESTART frames with no pass they are pressed again
    once, again_ = title_again(restart=0), title_again()
    said_ = [[any('after play ended' in t for t in judge_items(x, 1.0, a)[0]['e']) for x in (again_, title_again(left=True), title_again(restart=0, left=True))],
             left_on_menu(once[0]['play_end']), left_on_menu(title_again(restart=0, frames=60)[0]['play_end'])[1]]
    want(said_ == [[False, True, True], ([], None), 'play did not end in the run'], 'sprites left on the menu after play: %r' % said_)
    menu_, hero_ = _inked(blank, 12, 12, 13, 13), {(x, y): (205, 0, 0) for x in range(96, 112) for y in range(96, 112)}
    stay_ = [left_on_menu({'before': (5, b_, {}), 'after': (5, a_, hero_)}) for b_, a_ in ((menu_, blank), (blank, blank), (menu_, menu_), (other, blank), (_inked(blank, 24, 4, 25, 5), blank))]
    want([bool(x[0]) for x in stay_] == [False, True, False, False, False] and stay_[3][1] and stay_[4][1], 'a figure the menu itself shows, a stray, a figure over its own ink, other screens, another moment: %r' % stay_)
    # a build out of step shows a picture the original shows at another frame; one with changed scenery shows none of them
    later_ = shown_later({7: blank, 90: _inked(blank, 0, 0, 20, 20)}, _inked(blank, 0, 0, 20, 20), {})
    want(later_ == (1.0, -90) and shown_later({7: blank}, _inked(blank, 0, 0, 20, 20), {})[0] < SCENERY_MATCH, 'the original\'s frame with the build\'s scenery: %r' % (later_,))
    apart_ = dict(shot, before_scr=blank, after_scr=_inked(blank, 0, 0, 20, 20), before_pic=looksbs.ula_picture(blank), after_pic=looksbs.ula_picture(blank), layer={}, comparable=True)
    step_ = [judge_items([dict(apart_, elsewhere=x)], 1.0, a) for x in ((1.0, 90), (0.6, 90))]
    want([bool(x[0].unsure.get('g')) for x in step_] == [False, True] and any('out of step, not changed' in t for t in step_[0][1]), 'scenery out of step: %r' % [x[0].unsure for x in step_])
    hole_ = [judge_items([dict(apart_, elsewhere=(1.0, 90), palette_gaps=x)], 1.0, a)[0]['g'] for x in ([], [(24, 'sprites', [71])])]
    want(not hole_[0] and 'attribute 71 show sprites' in ' '.join(hole_[1]), 'a hole in the screen\'s palette: %r' % hole_)
    late_ = title_again(colour=0x18, controls=(997,))        # another room: the control phase plays on past the title too
    want(late_[-1]['passes'] > 60, 'start keys again in a control phase: %r' % [s['passes'] for s in late_])
    fell_ = title_again(frames=1200, fall=200)               # a long death scene: SPACE pressed in it would end the game
    want(all(s['before_scr'][6144] == 0x30 for s in fell_) and max(s['passes'] for s in fell_) > 60,
         'a long death scene was ended by the start keys: %r' % [(s['passes'], s['before_scr'][6144]) for s in fell_])
    want(once[-1]['passes'] == 60 and once[-1]['before_scr'][6144] == 0x28 and max(s['passes'] for s in again_) > 60
         and again_[1]['before_scr'][6144] == 0x30, 'start keys again after the title: %r / %r' % (
             [(s['passes'], s['before_scr'][6144]) for s in once], [(s['passes'], s['before_scr'][6144]) for s in again_]))
    # a sprite build that keeps the ULA leaves the figure cells at the paper colour: those cells are not counted
    figs = {(x, y): (205, 0, 0) for x in range(0, 256) for y in range(0, 64)}         # a third of the screen under figures
    inked = bytes(6144) + bytes([0x3A]) * 256 + bytes([0x38]) * 512
    want(room_problem([(1, inked, blank)]) is not None and room_problem([(1, inked, blank, figure_cells(figs))]) is None
         and room_problem([(1, other, blank, figure_cells(figs))]) is not None and len(figure_cells(figs)) == 256,
         'figure cells counted in the room match')
    want('(original at interrupt phase +19997 T)' in _at({'frame': 300, 'control_phase': 19997}) and _at({'frame': 300}) == '',
         'the control phase of a moment not shown')
    # the start keys never reach play: 0 passes at every moment is a notes fault (`Pace start`), not "no sprite"
    title = [dict(shot, layer={}, passes=0, frame=f) for f in (300, 600)]
    r, _ = judge(title, 0.97, a)
    want(any('start keys do not reach play' in x for x in r) and not any('no sprite' in x for x in r),
         'the before side never passed and the look blamed the build: %r' % r)
    want(any('no sprite' in x for x in judge([dict(shot, layer={}, passes=5)], 0.97, a)[0]), 'a build with no sprite passed')
    # the sprite tap: a pattern and an attribute set by ports, a palette entry by NEXTREG, shown only with NR 0x15 bit 0
    st = {'nr': {}, 'nrlog': [(0x43, 0x20), (0x40, 0x05), (0x41, 0xE0)]}
    tap = SpriteTap(None, st)
    tap.write_port(None, 0x303B, 0)
    for k in range(256):
        tap.write_port(None, 0x5B, 5 if k < 16 else 0xE3)
    for v in (40, 40, 0, 0x80):
        tap.write_port(None, 0x57, v)
    want(tap.layer() == {}, 'sprites shown with NR 0x15 bit 0 clear')
    # mirror and rotate, all 8: SpriteTap's picture against looksbs.TURNED, written out by hand
    pat4 = bytearray(128)
    for (col, row), v in zip(looksbs.TURN_DOTS, (1, 2, 3)):
        pat4[row * 8 + col // 2] |= v << (0 if col & 1 else 4)
    turner = SpriteTap(None, {'nr': {}, 'nrlog': []})
    turner.trans = 0                     # the pattern's empty nibbles
    for a2, spots in sorted(looksbs.TURNED.items()):
        image = turner._image(bytes(pat4), a2, True)
        want([image.get(s_) for s_ in spots] == [_rgb9(turner.pal9[v]) for v in (1, 2, 3)] and set(image) == set(spots),
             'sprite tap, attribute 2 = 0x%02X: drawn at %r, want %r' % (a2, sorted(image), sorted(spots)))
    st['nr'][0x15] = 1
    got = tap.layer()
    want(len(got) == 16 and set(got.values()) == {(255, 0, 0)} and (8, 8) in got, 'sprite tap layer wrong: %r' % sorted(got.items())[:3])
    # ... twice as high (attribute 4 bits 2-1), and as before where attribute 3 bit 6 says there is no attribute 4 (hudson_hawk's wipe)
    row_ = {p_ for p_ in got}
    tap.write_port(None, 0x303B, 0)
    for v in (40, 40, 0, 0xC0, 0x02):
        tap.write_port(None, 0x57, v)
    tall_ = tap.layer()
    tap.write_port(None, 0x303B, 0)
    for v in (40, 40, 0, 0xC0, 0x08):
        tap.write_port(None, 0x57, v)
    wide_ = tap.layer()
    want(set(tall_) == row_ | {(x_, y_ + 1) for x_, y_ in row_} and tall_.box[0] == (8, 8, 16, 32) and set(wide_) == {(x_, 8) for x_ in range(8, 40)},
         'a scaled sprite: %d and %d pixels' % (len(tall_), len(wide_)))
    tap.write_port(None, 0x303B, 0)
    for v in (40, 40, 0, 0x80):
        tap.write_port(None, 0x57, v)
    want(set(tap.layer()) == row_ and tap.layer().box[0] == (8, 8, 16, 16), 'an unscaled sprite was drawn scaled')
    # ... through the clip window (NR 0x1C bit 1, then four NR 0x19 writes): a sprite outside it is not drawn; one inside it
    # in a colour the original never shows still fails item f
    st['nrlog'] += [(0x1C, 2), (0x19, 0), (0x19, 191), (0x19, 0), (0x19, 191)]
    for v in (232, 40, 0, 0x80):                                  # sprite 1 at x 200 (the panel), past the window's x 191
        tap.write_port(None, 0x57, v)
    clipped = tap.layer()
    want(shown_layer(tap).clip == clipped.clip == (0, 0, 191, 191) and shown_layer(tap).who == clipped.who and shown_layer(tap).box == clipped.box,
         'the layer a moment judges lost its clip window, sprites or places')
    tap.write_port(None, 0x303B, 1)
    for v in (44, 40, 0, 0x80):                                   # sprite 1 over sprite 0's right part: who is behind has to stay known
        tap.write_port(None, 0x57, v)
    lay_ = shown_layer(tap)
    want(lay_.under and set(lay_.under) == {(x_, 8) for x_ in range(12, 24)} and lay_.who[(12, 8)] == [0, 1]
         and sum(depth_votes(blank, lay_)) == 0 and lay_.unsent == (), 'the layer a moment judges lost its overlaps: %r' % sorted(lay_.under)[:3])
    tap.write_port(None, 0x303B, 1)
    for v in (232, 40, 0, 0x80):
        tap.write_port(None, 0x57, v)
    want(set(clipped) == set(got) and not any(x_ >= 192 for x_, _ in clipped),
         'sprite tap drew a sprite outside the clip window: %r' % sorted(p_ for p_ in clipped if p_[0] >= 192)[:3])
    st['nrlog'] += [(0x1C, 2), (0x19, 0), (0x19, 255), (0x19, 0), (0x19, 191)]
    want(any(x_ >= 192 for x_, _ in tap.layer()), 'the full clip window hid a sprite at x 200')
    st['nrlog'] += [(0x1C, 2), (0x19, 0), (0x19, 191), (0x19, 0), (0x19, 191), (0x40, 0x05), (0x41, 0x1F)]
    inside = tap.layer()                                          # sprite 0 inside the window, now #00FFFF (not shown by the original)
    ishot = {'frame': 300, 'before_scr': blank, 'before_pic': looksbs.ula_picture(blank), 'after_scr': blank,
             'after_pic': looksbs.draw_layer(looksbs.ula_picture(blank), inside), 'layer': inside}
    want(inside and judge_items([ishot], 1.0, a)[0]['f'], 'a wrong colour inside the clip window passed item f: %r' % sorted(set(inside.values())))
    # Layer 2 pixels with the priority bit cover a sprite, those without it do not
    for bit_, left_ in ((0x80, 8), (0, 16)):
        lst = {'nr': {0x15: 1, 0x69: 0x80, 0x12: 8, 0x14: 0xE3}, 'nrlog': [(0x43, 0x20), (0x40, 5), (0x41, 0xE0), (0x43, 0x10), (0x40, 7), (0x44, 0x1C), (0x44, bit_)],
               'pages': {n: bytearray([0xE3]) * 8192 for n in range(16, 22)}, 'ports': {}}
        lst['pages'][16][8 * 256 + 8:8 * 256 + 16] = bytes([7]) * 8
        ltap = SpriteTap(None, lst)
        ltap.write_port(None, 0x303B, 0)
        for k in range(256):
            ltap.write_port(None, 0x5B, 5 if k < 16 else 0xE3)
        for v in (40, 40, 0, 0x80):
            ltap.write_port(None, 0x57, v)
        want(len(shown_layer(ltap)) == left_, 'a sprite under Layer 2 with priority bit %d: %d pixels shown' % (bit_ >> 7, len(shown_layer(ltap))))
    # a Copper list (NEXTREG 0x60-0x63): nothing before it is started, then its sprite moves; NEXTREG 0x7F read back; the HALT ends it
    for data_ in (0x63, 0x60):
        cst = {'nr': {0x15: 1}, 'nrlog': [(0x43, 0x20), (0x40, 0x05), (0x41, 0xE0)]}
        ctap = SpriteTap(None, cst)
        ctap.write_port(None, 0x303B, 0)
        for k in range(256):
            ctap.write_port(None, 0x5B, 5 if k < 16 else 0xE3)
        moves = [0x80, 184, 0x34, 0, 0x35, 40, 0x36, 40, 0x37, 0, 0x78, 0x80, 0x7F, 9, 0xFF, 0xFF, 0x34, 0, 0x38, 0]
        cst['nrlog'] += [(0x62, 0), (0x61, 0)] + [(data_, v) for v in moves]
        idle_ = ctap.layer() or {i: 1 for i in sprite_boxes(ctap)}
        cst['nrlog'] += [(0x62, 0x40)]
        ctap.read_port(None, 0x253B)
        want(sprite_boxes(ctap) == [(8, 8, 16, 16)], 'item g\'s cell log does not see a sprite the Copper placed: %r' % sprite_boxes(ctap))
        want(idle_ == {} and len(ctap.layer()) == 16 and (8, 8) in ctap.layer() and cst['nr'].get(0x7F) == 9,
             'a Copper sprite list by NEXTREG 0x%02X: %d pixels before its start, %d after, NEXTREG 0x7F %r' % (data_, len(idle_), len(ctap.layer()), cst['nr'].get(0x7F)))
    # the Layer 2 tap (A223): a line on a transparent 256 x 192 Layer 2 at bank 8 (pages 16-21), shown by port 0x123B bit 1
    pg = {n: bytearray([0xE3]) * 8192 for n in range(16, 22)}
    pg[16][10 * 256 + 20:10 * 256 + 61] = bytes([0xFF]) * 41            # row 10, x 20-60, index 0xFF (white)
    l2st = {'nr': {0x12: 8, 0x14: 0xE3}, 'nrlog': [], 'pages': pg, 'ports': {0x123B: 2}}
    line = Layer2Tap(l2st).layer()
    want(len(line) == 41 and set(line.values()) == {(255, 255, 255)} and (20, 10) in line and (61, 10) not in line,
         'Layer 2 tap layer wrong: %d pixels %r' % (len(line), sorted(line.items())[:3]))
    l2st['nr'][0x16] = 4                                           # scrolled 4 to the left
    want((16, 10) in Layer2Tap(l2st).layer() and (60, 10) not in Layer2Tap(l2st).layer(), 'Layer 2 tap ignored the X scroll')
    l2st['nr'][0x16] = 0
    l2st['nrlog'] = [(0x1C, 1), (0x18, 0), (0x18, 39), (0x18, 0), (0x18, 191)]          # clip x 0-39
    want(max(x_ for x_, _ in Layer2Tap(l2st).layer()) == 39, 'Layer 2 tap drew outside its clip window')
    l2st['nrlog'] = []
    hid = dict(l2st, ports={0x123B: 0})
    clear = dict(l2st, pages={n: bytearray([0xE3]) * 8192 for n in range(16, 22)})
    wide = dict(l2st, nr={**l2st['nr'], 0x70: 0x10})
    wt = Layer2Tap(wide)
    want(not Layer2Tap(hid).layer() and not Layer2Tap(clear).layer() and not wt.layer()
         and 'resolution' in (wt.why or ''), 'Layer 2 hidden / all transparent / 320 x 256 gave pixels: %r' % wt.why)
    l2st['nrlog'] = [(0x43, 0x10), (0x40, 0xFF), (0x41, 0xE3)]  # index 0xFF set to the transparent colour: nothing shown
    want(not Layer2Tap(l2st).layer(), 'Layer 2 tap showed pixels in the transparent colour')
    l2st['nrlog'] = []
    # the look takes the sprite layer; only a build that shows no sprite then is judged on its Layer 2 overlay
    stap = SpriteTap(None, dict(l2st, nr=dict(l2st['nr'])))
    want(isinstance(shown_layer(stap), Layer2Layer) and len(shown_layer(stap)) == 41
         and shown_layer(SpriteTap(None, None)) == {} and shown_layer(tap) == tap.layer(),
         'shown_layer: Layer 2 fallback %r, sprite build %r' % (len(shown_layer(stap)), len(shown_layer(tap))))
    # the tilemap (Zona 0's coloured trails, seen by the owner and not by the look): in the picture behind the figures, never a dot of the layer the
    # items judge, no colour fault, said in the result; before the figures (NR 0x15) it hides them; on and not read: said, not passed over
    tpage = bytearray(8192)
    for c_ in range(4 * 40 + 4, 4 * 40 + 36):                      # a row of tile 1 along the paper's first line of cells
        tpage[2 * c_:2 * c_ + 2] = bytes([1, 0x10])
    tpage[4096 + 32:4096 + 64] = bytes([0x22]) * 32
    tlog = [(0x43, 0x30), (0x40, 0x12), (0x41, 0xCE), (0x43, 0x20), (0x40, 0), (0x41, 0xE3), (0x41, 0xE0), (0x43, 0)]
    red_, trail_, got = _rgb9(0xE0 << 1), _rgb9(0xCE << 1 | 1), []
    for order_, mode_ in ((1, 0x81), (0x0D, 0x81), (1, 0xC1), (1, 1)):
        tst = {'nr': {0x15: order_, 0x6B: mode_, 0x6E: 0x80, 0x6F: 0x90, 0x4C: 0}, 'nrlog': list(tlog), 'pages': {14: tpage}, 'ports': {}}
        ttap = SpriteTap(None, tst)
        ttap.write_port(None, 0x303B, 0)
        for v_ in [0] * 32 + [1] * 64 + [0] * 160:
            ttap.write_port(None, 0x5B, v_)
        ttap.sync()
        ttap.trans, ttap.attr[0] = 0, [40, 36, 0, 0x80, 0]        # four red lines from (8, 6): on the tiles and below them
        lay_ = shown_layer(ttap, blank)
        full_, own_ = after_pictures(blank, lay_)
        dot_ = lambda x_, y_, pic_=full_: tuple(pic_[(y_ * 256 + x_) * 3:(y_ * 256 + x_) * 3 + 3])       # noqa: E731
        tshot_ = dict(before_scr=blank, after_scr=blank, before_pic=looksbs.draw_layer(looksbs.ula_picture(blank), {(200, 180): red_}),
                      after_pic=full_, own_pic=own_, layer=lay_, frame=300, comparable=True, run_colours=[red_, tuple(looksbs.STD[7]), (0, 0, 0)])
        it_, li_ = judge_items([tshot_], 1.0, a)
        got.append((dot_(0, 0) == trail_, dot_(8, 9) == red_, dot_(8, 6) == red_, any(c_ == trail_ for c_ in lay_.values()), len(lay_),
                    bool(it_['f']), bool(judge_items([dict(tshot_, own_pic=None)], 1.0, a)[0]['f']),
                    'drawn in the pictures as scenery' in ' '.join(li_),
                    'NOT DRAWN in the pictures, the tilemap: 80 columns' in ' '.join(li_)))
    want(got == [(True, True, True, False, 64, False, True, True, False), (True, True, False, False, 32, False, True, True, False),
                 (False, True, True, False, 64, False, False, False, True), (False, True, True, False, 64, False, False, False, False)],
         'the tilemap in the picture: %r' % got)
    # a black hand in the artist's own light ring, corners and a light dot behind it too, on coloured scenery (Black Raven's pointer): the game's
    # picture dot for dot, so no line of the build's, either way round; a dot more or less, a ring filled in, no named picture: judged as ever. Nor
    # does a named one's ring merge into itself at its corners where the original shows it in its cells' colours
    hand_ = ['.WWWWWW.', '.WkkkkWW', '.WkkkkWW', '.WWkkkWW', '.WWkkkkW', '..WWkkkW', '...WkWkW', '...WWWWW']
    dots_ = {(x_, y_): c_ for y_, row_ in enumerate(hand_) for x_, c_ in enumerate(row_) if c_ != '.'}
    tone_h = {p_: (0, 0, 0) if c_ == 'k' else (255, 255, 255) for p_, c_ in dots_.items()}
    line_h = frozenset(p_ for p_, c_ in dots_.items() if c_ == 'k')
    named_ = [('hand', line_h, line_h, line_h, frozenset(dots_))]
    bars_h = bytearray(6144) + bytes([0x58]) * 256 + bytes([0x78]) * 512                  # bright magenta paper round it, bright white below
    orig_h = bytearray(bars_h)
    for x_, y_ in line_h:
        orig_h[((40 + y_ & 7) << 8) | ((40 + y_ & 0x38) << 2) | (80 + x_ >> 3)] |= 0x80 >> (x_ & 7)
    got = []
    for turn_, more_, less_, pics_h in ((1, (), (), named_), (-1, (), (), named_), (1, (), (), []),
                                          (1, [(7, 0), (0, 0)], (), named_), (1, (), [(1, 0)], named_), (1, [(7, 0)], [(3, 7)], named_)):
        mine_ = {p_: c_ for p_, c_ in tone_h.items() if p_ not in less_} | dict.fromkeys(more_, (255, 255, 255))
        lay_h = Layer({(80 + (x_ if turn_ > 0 else 7 - x_), 40 + y_): c_ for (x_, y_), c_ in mine_.items()})
        sh_h = dict(frame=300, before_scr=bytes(orig_h), after_scr=bytes(bars_h), comparable=True, layer=lay_h, pictures=pics_h,
                    before_pic=looksbs.ula_picture(orig_h), after_pic=looksbs.draw_layer(looksbs.ula_picture(bars_h), lay_h))
        got.append(sorted(k_ for k_, _, _ in outline_problems(lay_h, sh_h)))
    want(got == [[], []] + [['diagonal', 'thick']] * 4, 'the game\'s own ringed picture: %r' % got)
    lay_h = Layer({(80 + x_, 40 + y_): c_ for (x_, y_), c_ in tone_h.items()})
    got = [len(missing_surround(bytes(bars_h), lay_h, before_scr=bytes(orig_h), pictures=p_)) for p_ in (named_, [])]
    want(got == [0, 1], 'a named picture\'s ring in the main paper\'s colour merges into itself, or an unknown one does not: %r' % got)
    # a wrestler behind two ropes: where a rope cuts him, the dark shade inside him is no second outline colour when the engine's picture has it
    # there; with no picture it is not judged; a ring that is really in two colours stays a fault, also behind ropes
    tone_w, ring_w, lit_w, dark_w = {}, (0, 0, 0), (145, 182, 218), (72, 72, 145)
    for x_, y_ in ((x_, y_) for x_ in range(16) for y_ in range(40) if x_ not in (0, 15) or y_ not in (0, 39)):
        edge_ = x_ in (0, 15) or y_ in (0, 39)
        shade_w = x_ in range(2, 10) and y_ in (11, 16, 25, 30) or (x_ + 2 * y_) % 11 == 0 and 2 < x_ < 13 and 2 < y_ < 37
        tone_w[(x_, y_)] = ring_w if edge_ else dark_w if shade_w else lit_w
    dots_w = lambda *cs_: frozenset(p_ for p_, c_ in tone_w.items() if c_ in cs_)      # noqa: E731
    pic_w = [('wrestler', dots_w(lit_w), dots_w(lit_w, dark_w), dots_w(lit_w), dots_w(lit_w, dark_w, ring_w))]
    got = []
    for pics_w, right_w in ((pic_w, ring_w), ([], ring_w), (pic_w, (205, 0, 0)), ([], (205, 0, 0))):
        lay_w = Layer({(100 + x_, 60 + y_): right_w if x_ == 15 else c_ for (x_, y_), c_ in tone_w.items()
                       if y_ not in (12, 13, 14, 15, 26, 27, 28, 29)})
        sh_w = dict(frame=300, before_scr=blank, after_scr=blank, comparable=True, layer=lay_w, pictures=pics_w,
                    before_pic=looksbs.ula_picture(blank), after_pic=looksbs.draw_layer(looksbs.ula_picture(blank), lay_w))
        g_ = outline_problems(lay_w, sh_w)
        got.append(([k_ for k_, _, _ in g_], sum('scenery in front cuts' in sp_.why for _, sp_, _ in g_.splits)))
    want(got == [([], 0), ([], 3), (['colours'], 0), (['colours'], 0)], 'a figure behind ropes: %r' % got)
    # below the second rope only one leg goes on (5 of 16 dots): the picture proves the cut; with none, or a ring in two colours, it is a fault
    got = []
    leg_w = [(n_, *({p_ for p_ in set_ if p_[1] < 26 or p_[0] > 10} for set_ in sets_)) for n_, *sets_ in pic_w]
    for pics_w, right_w in ((leg_w, ring_w), ([], ring_w), (leg_w, (205, 0, 0))):
        lay_w = Layer({(100 + x_, 60 + y_): right_w if x_ == 15 else c_ for (x_, y_), c_ in tone_w.items()
                       if y_ not in (12, 13, 14, 15, 26, 27, 28, 29) and (y_ < 26 or x_ > 10)})
        sh_w = dict(sh_w, layer=lay_w, pictures=pics_w, after_pic=looksbs.draw_layer(looksbs.ula_picture(blank), lay_w))
        got.append('colours' in [k_ for k_, _, _ in outline_problems(lay_w, sh_w)])
    want(got == [False, True, True], 'a figure behind ropes, one leg below: %r' % got)
    # a figure cut on a slant by a post: the post's own black line closes it; a post without that line, or a corner dot of the build's own, is a fault
    cut_p, got = {(100 + x_, 60 + y_): ring_w if x_ in (0, 15) or y_ in (0, 23) else (lit_w, dark_w)[(x_ + y_) % 2] for x_ in range(16) for y_ in range(24) if x_ + y_ < 26
                  and (x_ in (0, 15)) + (y_ in (0, 23)) < 2}, []
    for lined_, corner_ in ((True, False), (False, False), (True, True)):
        post_ = bytearray(6144) + bytearray([0x38]) * 768
        for x_ in range(16) if lined_ else ():
            for x2_, y2_ in ((100 + x_, 60 + 26 - x_), (100 + x_, 60 + 27 - x_)):
                post_[(y2_ & 0xC0) << 5 | (y2_ & 7) << 8 | (y2_ & 0x38) << 2 | x2_ >> 3] |= 0x80 >> (x2_ & 7)
        lay_ = Layer(cut_p if not corner_ else {**cut_p, (100, 60): ring_w, (115, 60): ring_w, (100, 83): ring_w})
        scr_ = bytes(post_)
        got.append([k_ for k_, _, _ in outline_problems(lay_, {'frame': 9, 'before_scr': scr_, 'after_scr': scr_, 'before_pic': looksbs.ula_picture(scr_),
                                                               'after_pic': looksbs.ula_picture(scr_), 'layer': lay_, 'comparable': True})])
    want(got == [[], ['diagonal', 'colours'], ['diagonal']], 'a figure cut by a post: %r' % got)
    # a line the original's picture has whole, corner dots and all, is no outline of the build's; not on ground of the line's colour, nor with one
    # corner dot more than the original has, nor where the original has a dot of it in another colour
    got = []
    lawn, least = bytes(6144) + bytes([0x20]) * 768, min(n8 - line4)                                      # green paper
    for ground, orig in ((lawn, diag), (bytes(6912), diag), (lawn, {p_: c_ for p_, c_ in diag.items() if p_ != least}), (lawn, diag | {min(line4): (255, 0, 0)})):
        view_ = lambda: looksbs.ula_picture(ground)      # noqa: E731 - draw_layer() draws into it
        sh_ = dict(before_scr=ground, after_scr=ground, comparable=True, layer=diag, before_pic=looksbs.draw_layer(view_(), orig), after_pic=looksbs.draw_layer(view_(), diag))
        got.append(bool([1 for k_, _, _ in outline_problems(diag, sh_, {}) if k_ == 'diagonal']))
    want(got == [False, True, True, True], 'a line the original has whole: %r' % got)
    # two Layer 2 figures that touch round one dot of the ground: one figure with a hole, as before, until the engine names the entries of
    # each kind; then a gap between two, no fault. A hole in one of them stays a fault, and an entry no kind has names nothing
    pg2 = {n: bytearray([0xE3]) * 8192 for n in range(16, 22)}
    for y_ in range(10, 21):
        pg2[16][y_ * 256 + 20:y_ * 256 + 30] = bytes([0x10]) * 10
        pg2[16][y_ * 256 + 30:y_ * 256 + 40] = bytes([0x20]) * 10
    pg2[16][15 * 256 + 30] = 0xE3
    duo2 = lambda: Layer2Tap(dict(l2st, pages=pg2)).layer()        # noqa: E731
    kinds2, got = {'entries': {'one': (0x10, 0x11), 'two': (0x20,)}}, []
    for hole_, rule in ((None, None), (None, kinds2), (15 * 256 + 25, kinds2), (None, {'entries': {'one': (0x10,)}})):
        kept_, pg2[16][15 * 256 + 25] = pg2[16][15 * 256 + 25], 0xE3 if hole_ else 0x10
        l_ = duo2()
        n_ = name_figures([{'layer': l_}], rule)
        got.append((n_, sorted(mask_holes(l_)), len(figures(l_))))
        pg2[16][15 * 256 + 25] = kept_
    want(got == [(0, [(30, 15)], 1), (1, [], 2), (1, [(25, 15)], 2), (0, [(30, 15)], 1)], 'Layer 2 figures by their palette entries: %r' % got)
    # a line overlay in the paper's own colour (bright white on bright white): as figures it fails c and f; marked lines (Default 1 not
    # covered: no figure plotter) no mask, surround or figure colour is judged, and it is no 'no sprite' build
    bwhite = bytes(6144) + bytes([0x78]) * 768                     # bright white paper
    lshot = lambda lay: {'frame': 300, 'before_scr': bwhite, 'before_pic': looksbs.ula_picture(bwhite), 'after_scr': bwhite,
                         'after_pic': looksbs.draw_layer(looksbs.ula_picture(bwhite), lay), 'layer': lay}
    raw, lines_ = lshot(Layer2Tap(l2st).layer()), lshot(Layer2Tap(l2st).layer())
    d1 = '- Default 1: not covered: the game has no figure plotter, the lines go to Layer 2\n- Default 3: met: order\n'
    want(mark_overlay([lines_], d1) and lines_['layer'].lines and not mark_overlay([raw], d1.replace('1: not covered', '1: met'))
         and not raw['layer'].lines, 'mark_overlay wrong')
    ji = judge_items([lines_], 1.0, a)[0]
    jr = judge_items([raw], 1.0, a)[0]
    want(not ji['c'] and not ji['d'] and not ji['f'] and jr['c'] and jr['f'],
         'Layer 2 line overlay judged wrong: marked %r / as figures %r' % ({k: v for k, v in ji.items() if v}, jr['c'][:1]))
    # a route with no sprites draws its lines on Layer 2: no fault; a real sprite on that route still is one
    rt = judge_items([lines_], 1.0, a, no_sprites=True)
    rs = judge_items([dict(lshot(Layer2Tap(l2st).layer()), layer=Layer(Layer2Tap(l2st).layer()))], 1.0, a, no_sprites=True)[0]
    want(not any(rt[0].values()) and 'c n/a' in rt[1][1] and any('a route with no sprites' in x for x in rs['c']),
         'the no-sprite route: overlay %r, a sprite %r' % ({k: v for k, v in rt[0].items() if v}, rs['c']))
    want(any('no sprite at any moment' in x for x in judge_items([lshot(Layer2Tap(hid).layer())], 1.0, a)[0]['c']),
         'a build with Layer 2 hidden and no sprite passed item c')
    # pace in the emulator meter (128K, DMA): the profile from the pace inputs, the worst ratio, a fake meter, no emulator
    pr = emu_profile('5-9:2; 40-44:K:FIRE', ['K:LEFT', 'K:RIGHT'], '0x8950')
    want(pr['start'] == [[5, '2', 5], [40, 'K:FIRE', 5]] and pr['dirs'] == ['K:LEFT', 'K:RIGHT'] and pr['probe'] == '0x8950'
         and pr['play_from'] == 94, 'emulator profile wrong: %r' % pr)
    pr = emu_profile('5-9:2', ['K:LEFT', 'K:RIGHT'], '0x8950', '8496, 0x8497')
    want(pr['state'] == pr['align'] == ['0x8496', '0x8497'] and pr['first'] == ['K:LEFT'], 'emulator pace, state bytes: %r' % pr)
    near = [bool(emu_needed(*x_)) for x_ in ((0.97, 'simulator'), (1.10, 'simulator'), (1.17, 'simulator'), (0.90, 'simulator'), (0.97, 'simulator; emulator 0.9800'), (None, 'emulator'),
                                             (1.17, 'simulator', True), (0.90, 'simulator', True), (1.0, 'simulator; emulator 0.9900', True))]
    want(near == [True, True, False, False, False, False, True, False, False], 'a simulator figure near the minimum: %r' % near)
    want(emu_profile('5-9:2', ['O', 'P', 'SPACE'])['first'] == ['o', 'space'],
         'opposite directions held together before the first pass: %r' % emu_profile('5-9:2', ['O', 'P', 'SPACE'])['first'])
    pr = emu_profile('5-9:2', ['SPACE', 'p/6:90'], '0x8950')
    want(pr['tap'] == [['p', 6, 90]] and pr['dirs'] == pr['first'] == ['space'], 'emulator pace, a tapped key: %r' % pr)
    rk = RouteKeys({'holds': [[0, ['A', 'P/1:3'], 9]]}, [])
    want([rk.rows(f, 0, 0)[-1][2] for f in (0, 1, 2)] == [['A'], ['A'], ['A', 'P']], 'the look\'s held keys, one tapped')
    pr = emu_profile('5-9:SYM+M; 20-21:CAPS', ['SYM'])          # A224: SYM / CAPS alone are JNext matrix keys, not `sym`
    want(pr['start'] == [[5, 'm', 5], [5, '7,1', 5], [20, '0,0', 2]] and pr['dirs'] == ['7,1'], 'SYM / CAPS profile wrong: %r' % pr)
    # no `Pace keys`: the simulator's default held keys, not none (terramex: the dry run passed on them, the meter had no input);
    # a space after a comma is no part of a key
    from nexclash import pacerun as _pr
    pr = [emu_profile('5-9:0', k_, '0x8950') for k_ in (None, 'K:LEFT, K:UP')]
    want(pr[0].get('dirs') == _pr.KEYS.split(',') and pr[1].get('dirs') == ['K:LEFT', 'K:UP'] == pr[1].get('first') and pr[0].get('play_from') == 59,
         'the emulator meter\'s held keys differ from the simulator\'s: %r' % pr)
    ph = lambda o, b: {'orig_s': o, 'build_s': b}
    r_ = {'phases': [('all', ph(30, 27)), ('quiet (fastest third)', ph(9, 8)), ('busy (slowest third)', ph(10, 11)), ('worst window u1-20', ph(1, 5))]}
    want(emu_ratio(r_) == 30 / 27.0 and emu_thirds(r_) == {'quiet': 9 / 8.0, 'busy': 10 / 11.0} and emu_ratio(None) is None, 'emulator ratio wrong')
    want(emu_ratio({'phases': [('all', ph(95996, 100000))]}) < PACE_MIN, 'an emulator ratio of 0.95996 was rounded up to the 0.96 minimum')
    rd = os.path.join(t, 'run')
    os.makedirs(os.path.join(rd, 'out'))
    os.makedirs(os.path.join(rd, 'pace'))
    open(os.path.join(rd, 'out', 'zed_sprites.nex'), 'wb').write(b'x')
    json.dump({'worst': None}, open(os.path.join(rd, 'pace', 'pace.json'), 'w'))
    calls = []

    def fake(argv):
        calls.append(argv)
        out = argv[argv.index('-o') + 1]
        json.dump({'result': {'phases': [('all', ph(30, 31)), ('quiet', ph(9, 9)), ('busy', ph(10, 10.5))]}}, open(os.path.join(out, 'pace.json'), 'w'))
    import contextlib
    import io
    with contextlib.redirect_stdout(io.StringIO()):
        emu_pace(rd, 'zed.z80', 'ENTER', None, '', meter=fake)
    want(calls and calls[0][0].endswith('zed_sprites.nex') and emu_read(rd) == (30 / 31, None), 'emulator pace: %r %r' % (calls, emu_read(rd)))
    os.remove(os.path.join(rd, EMU_JSON))
    with contextlib.redirect_stdout(io.StringIO()) as said:              # a recording that gives no route: random keys, said
        emu_pace(rd, 'zed.z80', 'ENTER', None, '', meter=fake, recording='none.rzx')
    want('random keys (the recording gives no route' in said.getvalue() and len(calls) == 2, 'a route that falls back: %r' % said.getvalue())
    calls.pop()
    saved = {k: os.environ.pop(k, None) for k in ('NEXCLASH_JNEXT', 'NEXCLASH_JNEXT_CARD')}
    os.remove(os.path.join(rd, EMU_JSON))         # the build measured above would be kept
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            emu_pace(rd, 'zed.z80', 'ENTER')
        r_, why_ = emu_read(rd)
        want(r_ is None and 'no emulator' in (why_ or '') or r_ is None and 'not run' in (why_ or ''), 'no emulator gave a figure: %r' % ((r_, why_),))
    finally:
        os.environ.update({k: v for k, v in saved.items() if v})
    json.dump({'worst': 0.97}, open(os.path.join(rd, 'pace', 'pace.json'), 'w'))
    with contextlib.redirect_stdout(io.StringIO()):
        emu_pace(rd, 'zed.z80', 'ENTER', meter=fake)
    # the meter runs although the simulator measured, and the worse figure is the pace, either way round (a 48K build the
    # simulator gave 1.17 ran slow in the emulator); a figure of an earlier build is none
    want(len(calls) == 2 and worst_pace(rd)[:2] == (30 / 31, 'emulator'),
         'the simulator measured 0.97 and the emulator meter was not run or not used: %d run(s), %r' % (len(calls), worst_pace(rd)))
    want(worst_pace(rd, 0.9)[:2] == (0.9, 'simulator; emulator %.4f' % (30 / 31)) and worst_pace(rd, None)[:2] == (30 / 31, 'emulator'),
         'the worse pace figure: %r %r' % (worst_pace(rd, 0.9), worst_pace(rd, None)))
    # a third below the minimum: asked for, never a fail by itself nor passed unsaid; `slow` counts as the pace, `drift` needs evidence
    # (way_of_the_exploding_fist: 0.974 over the run, 0.8707 in its quiet third)
    say = lambda word: '- Pace third: busy %.4f: %s\n' % (10 / 10.5, word)
    got = [thirds_open(rd, n_) is None for n_ in ('', say('drift: noise'), say('drift: from update 212 the build is in room 4, the original in room 3'),
                                                  say('slow: the boss draw'), say('slow: the boss draw').replace('0.95', '0.94'))]
    want(got == [False, False, True, True, False] and worst_pace(rd, notes=say('slow: the boss draw'))[:2] == (10 / 10.5, 'emulator')
         and worst_pace(rd, notes=say('drift: from update 212 the build is in room 4'))[0] == 30 / 31, 'a slow third: %r, %r' % (got, slow_thirds(rd, say('slow: x'))))
    d_ = json.load(open(os.path.join(rd, EMU_JSON), encoding='utf-8')) if os.path.exists(os.path.join(rd, EMU_JSON)) else {}
    # two runs in different games are no measurement: more time than the hooks can cost, or a beeper only one run plays; not so when
    # the hooks can cost it or the simulator is slow too. A maintainer decides, for that build only; 128K the same
    ms = lambda more, hook, a=0, b=0: {'phases': [('all', {'orig_s': 45.5, 'build_s': 45.5 + .38 * more, 'updates': 380, 'hook_ms': hook})],
                                       'original': {'BP': a, 'AY': 0}, 'build': {'BP': b, 'AY': 0}}
    mid = {'phases': [('all', dict(orig_s=30, build_s=41, updates=600, hook_ms=1)), ('quiet', dict(orig_s=9, build_s=9, updates=200, hook_ms=1)),
                      ('busy', dict(orig_s=11, build_s=11, updates=200, hook_ms=1))]}          # both thirds 1.00, the run 0.73 (ms_pac_man)
    want(sorted(emu_drift(mid)) == ['time'] and 'middle third' in emu_drift(mid)['time'], 'a drift between the thirds: %r' % emu_drift(mid))
    got = [sorted(emu_drift(x)) for x in (ms(54, 7.6), ms(16.7, 8.1), ms(30, 33, 0, 4300), ms(1, 8, 95, 11), None)]
    want(got == [['time'], [], ['ports'], [], []], 'signs of drift: %r' % got)
    fig = lambda a, q=1.0, res=None: {'all': a, 'quiet': q, 'result': res}
    got = [emu_choose(x, y)[0] for x, y in ((fig(1.0), fig(0.97)), (fig(0.95), fig(0.99)), (fig(None), fig(0.97)),
                                            (fig(1.0), fig(0.7, res=ms(54, 7.6))), (fig(1.0, res=ms(54, 7.6)), fig(0.9)), (fig(1.0), None))]
    want(got == ['recorded', 'random', 'recorded', 'random', 'random', 'random'] and emu_choose(fig(1.0, 0.9), fig(0.97))[1] == {'quiet': 0.9},
         'the player\'s keys and the random ones: %r' % got)
    way = {'holds': [[1, ['P'], 2]], 'screen': ['0x4000', '0x4001'], 'want': [[1, 1], [2, 2], [3, 3], [4, 4]]}
    k_ = RouteKeys(way, [])                      # the same key at the same pass, whatever frame that pass is in
    got = [k_.rows(f, n, 10)[-1][2] for f, n in ((5, 7), (10, 8), (11, 9), (30, 10), (31, 11))]
    want(got == [[], [], ['P'], ['P'], []], 'keys by pass count: %r' % got)
    blank, spot = bytes(6912), bytearray(6912)
    spot[0:1], spot[256:257] = b'\xff', b'\xff'      # a figure of the original at the top left, 16 pixels of ink
    there, away = {(x, y): (1, 1, 1) for x in range(8) for y in range(2)}, {(x + 128, y): (1, 1, 1) for x in range(8) for y in range(2)}
    want(went_on([5, 9, 9, 12]) == [True, True, False, True], 'a game standing still was said to go on')
    keys = RouteKeys(dict(holds=[[0, ['Q'], 9]]), [])
    held = [keys.rows(f, 1, 0)[-1][2] for f in range(LET_GO + 1)] + [keys.rows(LET_GO + 1, 3, 0)[-1][2]]
    want(held[1] == ['Q'] and held[-2] == [] and held[-1] == ['Q'], 'a key of the route: %s' % held[-3:])
    want(paired({'before_scr': bytes(spot), 'after_scr': blank, 'layer': there}), 'a figure in the same place was called apart')
    want(not paired({'before_scr': bytes(spot), 'after_scr': blank, 'layer': away}), 'a figure in another place passed as a pair')
    want(not paired({'before_scr': blank, 'after_scr': None, 'layer': {}}), 'a moment without the build passed as a pair')
    want(route_follows(way, bytes([3, 3]), 2) and not route_follows(way, bytes([9, 9]), 2), 'a screen off the route was taken')
    json.dump(dict(d_, ratio=0.69, thirds={'busy': 0.78}, drift={'time': '54 ms'}), open(os.path.join(rd, EMU_JSON), 'w'))
    mine = d_.get('build_md5') or ''
    ok_ = '- Pace drift decided: 2026-12-23, build %s: a maintainer: take the simulator\'s figure\n'
    got = [worst_pace(rd, x)[0] for x in (0.98, 0.9, None)] + [bool(drift_open(rd, mine, n_, x)) for n_, x in (
        ('', 0.98), (ok_ % mine[:8], 0.98), (ok_ % '00000000', 0.98), ('', 0.9), ('', None))]
    want(got == [0.98, 0.69, None, True, False, True, False, True], 'a drifted emulator run: %r' % got)
    json.dump(dict(d_, build_md5='0' * 32), open(os.path.join(rd, EMU_JSON), 'w'))
    want(worst_pace(rd)[:2] == (0.97, 'simulator') and worst_pace(rd, None)[0] is None, 'an earlier build\'s emulator figure was used: %r' % (worst_pace(rd),))
    os.remove(os.path.join(rd, EMU_JSON))
    calls.pop()
    # the step is not `once`: a run without the emulator is measured again when it is set; a measured build is kept
    # (seen: "no emulator" stayed cached after the environment was set, until `check --rerun`)
    json.dump({'worst': None}, open(os.path.join(rd, 'pace', 'pace.json'), 'w'))
    with contextlib.redirect_stdout(io.StringIO()):
        emu_pace(rd, os.path.join(rd, 'out', 'zed_sprites.nex'), 'ENTER', None, '', meter=lambda argv: (_ for _ in ()).throw(SystemExit('no jnext')))
        no_emu = emu_read(rd)
        emu_pace(rd, os.path.join(rd, 'out', 'zed_sprites.nex'), 'ENTER', None, '', meter=fake)
        first = emu_read(rd)
        emu_pace(rd, os.path.join(rd, 'out', 'zed_sprites.nex'), 'ENTER', None, '', meter=fake)
        open(os.path.join(rd, 'out', 'zed_sprites.nex'), 'wb').write(b'another build')
        emu_pace(rd, os.path.join(rd, 'out', 'zed_sprites.nex'), 'ENTER', None, '', meter=fake)
    # did not start (the lock held past the cap, a program that is not there, an emulator that ended at once): said as such; a
    # build that ran and never reached the pass is a result, and counts; a log an earlier build left never answers
    from nexclash import jnext as J
    line = '[1] [client] [info] %s F=50 C=1 U=0 [client 1]\n'
    nex, em = os.path.join(rd, 'out', 'zed_sprites.nex'), os.path.join(rd, 'pace', 'emulator')

    def ran(**logs):
        def meter(argv):
            for tag, text in logs.items():
                os.makedirs(os.path.join(em, tag), exist_ok=True)
                open(os.path.join(em, tag, 'run.log'), 'w').write(text)
            json.dump({'result': None}, open(os.path.join(em, 'pace.json'), 'w'))
            open(os.path.join(em, 'RESULT.txt'), 'w').write('PACE  RESULT: not measured: 0 updates\n')
        return meter

    def locked(argv):
        lk = os.path.join(t, 'EMU.lock')
        held = J.acquire_lock(lk, 'another helper')
        try:
            J.acquire_lock(lk, 'this run', max_wait=0, say=lambda m: None)
        finally:
            J.release_lock(lk, held)
    for what, meter, started in (
            ('the lock wait ran out', locked, False), ('no such emulator', lambda a: J.run_locked('x', [os.path.join(t, 'none.exe')]), False),
            ('no log', ran(), False), ('the original never ran', ran(original='[error] card\n', build='[error] card\n'), False),
            ('no log of the build', ran(original=line % 'CNT'), False),
            ('a dead build', ran(original=line % 'CNT', build='started\n'), True),
            ('no probe found', lambda a: open(os.path.join(em, 'RESULT.txt'), 'w').write('PACE  RESULT: not measured: no candidate\n'), True),
            ('a broken report', lambda a: json.loads('{'), True)):
        open(nex, 'ab').write(b'+')
        with contextlib.redirect_stdout(io.StringIO()):
            emu_pace(rd, nex, 'ENTER', None, '', meter=meter)
        r_, why_ = emu_read(rd)
        want(r_ is None and (why_ or '').startswith(EMU_NOT_STARTED) != started, 'emulator meter, %s: %r' % (what, why_))
    want(no_emu[0] is None and first[0] is not None and len(calls) == 3, 'emulator pace: a run without the emulator was kept, or a '
         'measured build measured again, or another build not measured: %r %r %d calls' % (no_emu, first, len(calls)))
    # the start keys, the held keys and the pass are part of the key, however the pass is spelled
    n_ = []
    for inp in (('SPACE', None, ''), ('SPACE', ['K:LEFT'], ''), ('SPACE', ['K:LEFT'], '0xA432'), ('SPACE', ['K:LEFT'], 'A432'), ('SPACE', ['K:LEFT'], '0xA432')):
        with contextlib.redirect_stdout(io.StringIO()):
            emu_pace(rd, os.path.join(rd, 'out', 'zed_sprites.nex'), *inp, meter=fake)
        n_.append(len(calls))
    want(n_ == [4, 5, 6, 6, 6], 'emulator pace: other keys or another pass kept the old figure, or the same ones were measured again: %r' % n_)
    want(gallery_html([], t).startswith('<!DOCTYPE html>') and report_text([]).startswith('# Batch report'), 'empty report or gallery')
    import shutil
    _pace_original_cases(want, t)
    _play_state_cases(want, t)
    _shown_cases(want)
    _look_window_cases(want)
    _irq_cases(want, t)
    shutil.rmtree(t, ignore_errors=True)
    return bad


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description='bulk mode helpers run as runner steps (docs/BULK.md)')
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('emupace', help='pace in the emulator meter (FOLDER/pace/emulator.json)')
    p.add_argument('rundir')
    p.add_argument('snapshot')
    p.add_argument('--start', default='', help='the notes\' `Pace start` keys')
    p.add_argument('--keys', default='', help='the notes\' `Pace keys` (comma separated)')
    p.add_argument('--pass', dest='at', default='', help='the notes\' `Pace pass` address (the meter\'s probe)')
    p.add_argument('--state', default='', help='the notes\' `Pace state` addresses')
    p.add_argument('--constant', default='', help='the notes\' `Pace constant` line')
    p.add_argument('--said', action='append', default=[], help='where each pace input came from (printed)')
    p.add_argument('--recording', default='', help='a person\'s recording: its keys are played too (nexclash/recorded.py)')
    p.add_argument('--original', default='', help='the notes\' `Pace original` line')
    p.add_argument('--play', nargs=3, default=(), metavar=('SNAPSHOT', 'PLAIN', 'SPRITES'), help='files that stand in play (`Play state`)')
    a = ap.parse_args(argv)
    for line in a.said:
        print('Pace inputs: %s' % line)
    return emu_pace(a.rundir, a.snapshot, a.start, a.keys, a.at, state=a.state, recording=a.recording, constant=a.constant,
                    original=a.original, play=a.play)


if __name__ == '__main__':
    sys.exit(main())
