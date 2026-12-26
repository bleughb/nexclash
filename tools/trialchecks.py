"""Checks the stage runner (tools/runner.py) runs for four faults found in real conversion trials (2026-12):

1. IM 2 vector (B1, B2): with IM 2 the interrupt reads its jump address from I*256+0xFF and I*256+0x100. A hook block
   assembled over those two bytes, holding other bytes than the game had there, sends the interrupt somewhere else on
   the Next. The build report's ROM path check only LISTS such reads; this makes them a fail.
2. Approved defaults (B2): each default the user approved at A1 is listed as met or not met, from evidence; an unmet
   one must be named `- Default N: not covered: why` in the notes, or the stage fails.
3. Negative controls (B1 report, B2 test): a planted fault counts as caught only when the unbroken build is clean over
   the same frames. Otherwise every planted fault is "caught" for free.
4. Recording coverage (A1, B1, B2 report): which inputs were used, the rooms reached and which approved routines
   (the notes' `- Routine` lines) never ran in the survey's recording.

Pure functions on data the runner reads; nothing here builds or edits a game. `selfcheck()` runs in
`python tools/runner.py --selfcheck`: each check has a good case that passes and a bad case that fails.
"""
import os
import re
import sys

# --- 1. the IM 2 vector ---------------------------------------------------------------------------------------------


def vector(i):
    """The two bytes an IM 2 interrupt reads (data bus 0xFF, as on a Spectrum): I*256+0xFF and the byte after it."""
    lo = ((i & 0xFF) << 8) | 0xFF
    return lo, (lo + 1) & 0xFFFF


def im2_registers(modes=None, snaps=()):
    """-> {I value: where it was seen} for every state that runs in IM 2. modes: survey.json `interrupt_modes`
    ([{im, i, count}], the interrupts its replay accepted); snaps: [(label, object with .im and .i)] (snapshot headers)."""
    got = {}
    for m in modes or []:
        if m.get('im') == 2 and m.get('i') is not None:
            got.setdefault(int(m['i']), 'the survey replay (%s interrupts in IM 2)' % m.get('count', '?'))
    for label, s in snaps:
        if getattr(s, 'im', None) == 2 and getattr(s, 'i', None) is not None:
            got.setdefault(int(s.i), '%s (IM 2 in its header)' % label)
    return got


SAVEBIN = re.compile(r'(?im)^[ \t]*SAVEBIN[ \t]+"([^"]+)"[ \t]*,[ \t]*([^,;\n]+?)[ \t]*(?:,|$)')
NUM = re.compile(r'(?i)0x[0-9a-f]+|\$[0-9a-f]+|#[0-9a-f]+|\b[0-9][0-9a-f]*h\b|\b\d+\b|[A-Za-z_][\w.]*|\$')


def block_key(name):
    """A SAVEBIN file name -> the profile's block key, as tools/asm2profile.py names it."""
    base = os.path.splitext(os.path.basename(name))[0]
    return base.split('_', 1)[1] if '_' in base else base


def evaluate(expr, syms):
    """A SAVEBIN start address: numbers (0x / $ / # / h / decimal) and symbols, added or taken away. None when it cannot be
    read (`$`, an unknown symbol, any other operator)."""
    def one(m):
        t = m.group(0)
        if t == '$':
            raise KeyError(t)
        low = t.lower()
        if low.startswith('0x'):
            return str(int(t[2:], 16))
        if t[0] in '$#':
            return str(int(t[1:], 16))
        if re.fullmatch(r'[0-9][0-9a-f]*h', low):
            return str(int(t[:-1], 16))
        if t.isdigit():
            return t
        v = syms.get(t, syms.get(t.upper()))
        if v is None:
            raise KeyError(t)
        return str(int(v, 16) if isinstance(v, str) else int(v))
    try:
        text = NUM.sub(one, expr)
    except (KeyError, ValueError):
        return None
    parts = re.fullmatch(r'\s*(\d+)((?:\s*[+-]\s*\d+)*)\s*', text)       # terms added or taken away, left to right
    if not parts:
        return None
    total = int(parts.group(1))
    for sign, n in re.findall(r'([+-])\s*(\d+)', parts.group(2)):
        total += int(n) if sign == '+' else -int(n)
    return total & 0xFFFF


def placed_blocks(asm_text, blocks, syms):
    """-> [(key, start or None, bytes)]: each SAVEBIN block of the hook source at the address it is assembled for."""
    out = []
    for name, start in SAVEBIN.findall(asm_text):
        key = block_key(name)
        if key in blocks:
            out.append((key, evaluate(start, syms), blocks[key]))
    return out


HELD = re.compile(r'held differently on the Next[^:]*:\s*(.*?)(?:; read by .*)?$', re.M)


def report_vector_reads(text, addrs):
    """Addresses of `addrs` that a build report's ROM path check says the game reads as data while the build holds other
    bytes there (nexclash/nextboot.py: `reads N ROM bytes held differently on the Next (data: the build's own ...): ...`)."""
    got = set()
    for m in HELD.finditer(text or ''):
        got |= {int(x, 16) for x in re.findall(r'0x([0-9A-Fa-f]{4})', m.group(1))}
    return sorted(got & set(addrs))


def im2_problem(regs, placed, original, reports=()):
    """regs: im2_registers(); placed: placed_blocks(); original(addr) -> the byte the game has there, or None (unknown);
    reports: build report texts. -> the fail line, or None. A block byte equal to the original's is no fault."""
    for i, where in sorted(regs.items()):
        vec = vector(i)
        hits = []
        for key, start, data in placed:
            if start is None:
                continue
            for a in vec:
                off = (a - start) & 0xFFFF
                if off < len(data) and data[off] != original(a):
                    hits.append('block %s (0x%04X-0x%04X) holds %02X at 0x%04X%s' % (
                        key, start, (start + len(data) - 1) & 0xFFFF, data[off], a,
                        '' if original(a) is None else ', the game has %02X' % original(a)))
        for text in reports:
            for a in report_vector_reads(text, vec):
                hits.append('the build report says the game reads 0x%04X and the build holds another byte there' % a)
        if hits:
            return ('IM 2 with I=0x%02X (%s): the interrupt reads its jump address from 0x%04X and 0x%04X, and the build\'s '
                    'own bytes cover them: %s. On the Next the interrupt jumps to a wrong address. Move the hook code off '
                    'those two bytes, or keep the game\'s bytes there (lesson.hook-bytes-off-the-im2-vector)'
                    % (i, where, vec[0], vec[1], '; '.join(sorted(set(hits))[:3])))
    return None


# --- 2. the approved defaults ---------------------------------------------------------------------------------------
# 4 since 2026-12-22 (owner, after hardware tests): fixed colours, no longer the colour the original shows per cell.
# 1 and 3 since 2026-12-21: solid inside the figure's mask (see-through only where the original shows it, a per-game
# `- See-through: yes: <evidence>`), later-drawn figures in front; the bulk look measures both (bulkmode items c, d)
DEFAULTS = {1: 'every figure a sprite, solid inside its mask, from every caller of each plotter', 2: 'scenery, HUD, score and text stay on the ULA',
            3: 'depth: the original\'s draw order, later-drawn figures in front', 4: 'colour: one fixed colour per figure type, never read from the screen at run time, the player dark white, items '
               'in their own shape (no attribute squares), outline 1 px 4-neighbour one colour (docs/BULK.md, 2026-12-22)',
            5: 'a figure shows exactly as long as the original shows it (menus, pause, message windows)'}
# within one line: a bare `- Default 3: met` must not take the next line as its evidence
DEFAULT_LINE = re.compile(r'(?mi)^[ \t]*[-*][ \t]*Defaults?[ \t]+([1-5](?:[ \t]*(?:,|-|and|&|to)[ \t]*[1-5])*)[ \t]*:[ \t]*'
                          r'(met|not covered)\b[ \t:,-]*(.*)$')
# one line may cover several defaults: `- Default 2, 3, 4: met: ...`, `- Defaults 2-4: met: ...`, `- Default 2 and 5: ...`
# Default 5 counts only a label that says it turns the SPRITES off (sprites_off, hide_sprites, spr_hide, disable_sprites),
# or one whose own code writes NR 0x15 with bit 0 (sprites visible) clear. A bare window / menu / pause / message / hide
# label proves nothing: a pace window or a hooked message printer has such a name and leaves the sprites on (T16 review).
HIDE_NAME = re.compile(r'(?i)(?:^|[._])(?:hide|disable|off)_?(?:all_?)?(?:sprites?|spr)(?:$|[._])|'
                       r'(?:^|[._])(?:sprites?|spr)_?(?:all_?)?(?:off|hide|hidden|disabled?)(?:$|[._])')
NR15_OFF = re.compile(r'(?im)^[ \t]*(?:[A-Za-z_][\w.]*:?[ \t]+)?nextreg[ \t]+(?:0x15|\$15|15h|21)[ \t]*,[ \t]*'
                      r'(?:0x([0-9A-F]{1,2})|\$([0-9A-F]{1,2})|([0-9A-F]{1,2})h|%([01]{1,8})|(\d{1,3}))[ \t]*(?:;|$)')
# the constant must be the whole operand (then only a comment): `0x10+1` writes 0x11, sprites on, so it is no evidence
STANDS_FOR = ('site or hook label that turns the sprites off: a name such as sprites_off or hide_sprites, or a label whose code '
              'writes `nextreg 0x15,<value with bit 0 clear>` (a window, menu, pause or message name alone is not evidence; '
              'the notes\' `met` is not either)')


# a negation anywhere earlier in the same clause: "I don't want you to change 5", "do not ever change 5", "no need to change 5".
# Read wide on purpose: an answer misread as "keep the default" fails the gate and is seen; the other way round passes unseen.
NEGATED = re.compile(r"(?i)\b(?:\w+n['\u2019]t|(?:do|does|did|wo|ca|would|should|must|could)nt|not|no|never|cannot|nothing|none|"
                     r"without|neither|nor|avoid|refuse)\b")
CLAUSE_END = re.compile(r'(?i)[,;.:!?\n]|\bbut\b')


def changed_defaults(approved):
    """The defaults the user's `Approved:` answer changed: `change 3`, `change 2 and 4`, `changed default 5`. A negated
    change word (`don't change 5`, `do not change default 5`, `never change 5`) is no change: the user insists on it."""
    got = set()
    for m in re.finditer(r'(?i)\bchange[sd]?\s+(?:defaults?\s+)?([1-5](?:\s*(?:,|and|&)\s*[1-5])*)', approved or ''):
        if NEGATED.search(CLAUSE_END.split((approved or '')[:m.start()])[-1]):
            continue
        got |= {int(x) for x in re.findall(r'[1-5]', m.group(1))}
    return got


def noted_defaults(notes):
    """{N: ('met' | 'not covered', the text after it)} from `- Default N: met: <evidence>` / `- Default N: not covered: <why>`."""
    out = {}
    for ns, w, t in DEFAULT_LINE.findall((notes or '').replace('\r\n', '\n')):
        for a, b in re.findall(r'([1-5])(?:[ \t]*(?:-|to)[ \t]*([1-5]))?', ns):
            for n in range(int(a), int(b or a) + 1):
                out[n] = (w.lower(), t.strip())
    return out


def default1_evidence(routines, sites, opens, dispositions, call_sites):
    """Default 1 from the build's files: routines [(addr, role)] (the notes' Routine lines); sites [(name, addr)] (the sites
    table); opens [{site, target}] (open calls since A0); dispositions {site: word} (their B1 disposition); call_sites
    {routine: [call site addr]} (the survey). -> (met, evidence)."""
    plots = [a for a, role in routines if role.strip().lower() == 'figure plotter']
    if not plots:
        return False, 'no `- Routine 0xADDR: figure plotter` line names the routine that draws the figures'
    addrs = {a for _, a in sites if a is not None}
    for r in plots:
        if not any(r <= a < r + 0x100 for a in addrs) and not addrs & set(call_sites.get(r, ())):
            return False, 'figure plotter 0x%04X has no site in the sites table (at its entry, inside it or at a caller)' % r
    for o in opens:
        if o.get('target') in plots:
            w = dispositions.get(o['site'])
            if w not in ('entry', 'own-site'):
                return False, 'caller 0x%04X of figure plotter 0x%04X: %s, so its figures are not sprites' % (
                    o['site'], o['target'], 'fallback (the original look is drawn)' if w == 'fallback' else 'no disposition')
    return True, 'figure plotter%s %s hooked; every open call to %s is entry or own-site' % (
        '' if len(plots) == 1 else 's', ', '.join('0x%04X' % r for r in plots), 'it' if len(plots) == 1 else 'them')


def _nr15_off_labels(source):
    """The labels of hook source whose own code (up to the next label) writes NR 0x15 with bit 0 clear, as a constant."""
    got, label = set(), None
    for line in (source or '').replace('\r\n', '\n').split('\n'):
        m = re.match(r'([A-Za-z_][\w.]*):?(?=\s|$)', line)
        if m:
            label = m.group(1)
        w = NR15_OFF.match(line)
        if w and label:
            h1, h2, h3, b, d = w.groups()
            v = int(h1 or h2 or h3, 16) if (h1 or h2 or h3) else int(b, 2) if b else int(d)
            if v <= 0xFF and not v & 1:
                got.add(label)
    return got


def default5_labels(names, source=''):
    """The sites and hook labels that turn the sprites off (HIDE_NAME, or their own code writes NR 0x15 with bit 0 clear)."""
    return sorted({n for n in names if HIDE_NAME.search(n)} | (_nr15_off_labels(source) & set(names)))


def default5_evidence(names, source=''):
    """Default 5: at least one site or hook label that turns the sprites off. names: sites table names and hook source
    labels; source: the hook source text. A label counts by a sprites-off name (HIDE_NAME) or by its own code writing
    NR 0x15 with the sprites bit clear. The notes' `- Default 5: met:` text is not evidence (any label can be named)."""
    hit = default5_labels(names, source)
    if hit:
        return True, 'sites or labels that turn the sprites off: %s' % ', '.join(hit[:4])
    return False, 'no %s' % STANDS_FOR


def figure_lines_problem(notes, toggles=None):
    """The figure lines of the Patch plan (docs/BULK.md): `- See-through effect:`, `- Player colour:`, `- Figure outline:`,
    `- Figure mask:`. At A1 (toggles None) the first three and `- Clean scenery:` must be there and give an answer. Later (toggles: the build's option
    names) a line from before they were asked may be absent; one that is there must be readable, and an effect the original
    has must be an NXC option. A route with no sprites has none of them. -> every problem in one text, or None."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if root not in sys.path:
        sys.path.insert(0, root)
    import bulkmode
    from nexclash import cleanscenery, figmask, figoutline, playercolour, playersheet, seethrough
    notes = notes or ''
    if bulkmode.no_sprite_route(notes):
        return None
    word, _ = seethrough.setting(notes)
    out = []
    asked = '`%s` line needed in the Patch plan: %s'
    route = ' (a game with no figure to convert: `- Default 1, 3, 5: not covered: <why>` instead)'
    there = lambda key: any(l.startswith(key) for l in notes.splitlines())
    if word == 'unsure' or (word is None and (toggles is None or there(seethrough.NOTE_KEY))):
        out.append(asked % (seethrough.NOTE_KEY, 'yes or no, with what the original shows (the survey prints a first answer; `unsure` or '
                        '`not measured`: look at the original over scenery)'))
    if toggles is not None and word == 'yes':
        why = seethrough.option_problem(notes, toggles)
        if why:
            out.append(why)
    why = playercolour.option_problem(notes, toggles) if toggles is not None else playercolour.reason_problem(notes)
    if why:
        out.append(why)
    for mod, form in ((playercolour, '`game ink N, bright B: <evidence>`, `game by level: <evidence>`, `dark white: <evidence>`, `chosen ink N, bright B: <who>, YYYY-MM-DD, "<their '
                       'words>"` or `none: <why no player figure>`'),
                      (figoutline, '%s: <evidence>' % '|'.join(figoutline.KINDS))):
        got, why = mod.setting(notes)
        if got is None and (toggles is None or there(mod.NOTE_KEY)):
            out.append(asked % (mod.NOTE_KEY, '%s%s' % (form, ' (%s)' % why if why else '')))
    if toggles is None and not re.search(r'^- %s: (possible|not)\b: *[^<\s].{8}' % cleanscenery.MENU, notes, re.M):
        out.append(asked % ('- %s:' % cleanscenery.MENU, '`possible` or `not`, then the kind of scenery and what decides it (card patch.clean-scenery)'))
    lost = playersheet.missing(notes) if toggles is None else None
    if out and 'line needed' in out[-1]:
        out[-1] += route                                  # said once
    out += [lost] if lost else []
    out += figmask.overrides(notes)[1]
    return ' | '.join(out) or None


def _screen_colour(notes):
    """Default 4 since 2026-12-22: a `met` line that reads the colour from the screen at run time is not met (bulkmode)."""
    import bulkmode
    return bulkmode.default4_problem(notes)


# Default 5, the rule of 2026-12-24 (figures stay exactly as long as the original shows them): the notes say which of two it is.
DEFAULT5_FORMS = ('`- Default 5: met: hidden with the original: <what the original does there, where>` (needs a hook label that turns '
                  'the sprites off) or `- Default 5: met: kept as the original: frame N <what is seen>` (or `keys K, at <moment>, <what '
                  'is seen>`); `windowcheck` (docs/CHECKS.md), where the toolkit has it, is the proof on the picture')
HIDDEN = re.compile(r'(?i)^hidden with the original\s*:\s*(.*)$')
KEPT = re.compile(r'(?i)^kept as the original\s*:\s*(.*)$')
MOMENT = re.compile(r'(?i)\bframes?\s+\d+(?:\s*(?:,|-|to|and)\s*\d+)*|\bkeys?\b\s*:?\s*\S+.*?\b(?:at|after|when|then)\b\s+\w+')
# games released before the rule was enforced: an old `met` line with a hide label warns, it does not fail. The list only shrinks.
DEFAULT5_FROZEN = ('action_force_2', 'alter_ego', 'avenger', 'batman_the_caped_crusader', 'batman_the_movie', 'bounder',
                   'brian_bloodaxe', 'city_connection', 'deathchase_1983_micromega_16k', 'dustin', 'elevator_action',
                   'fantastic_voyage', 'fist_ii_the_legend_continues', 'freddy_hardest', 'gyroscope', 'hobgoblin',
                   'hudson_hawk', 'impossaball', 'laser_squad', 'marauder', 'mikie', 'navy_moves', 'nebulus', 'pang',
                   'phantomas', 'pippo', 'pogo', 'quadrax', 'ranarama', 'rebelstar', 'rex', 'samurai_warrior', 'sir_fred',
                   'spellbound_48k', 'spindizzy', 'strike_force_cobra', 'terra_cresta', 'through_the_trap_door', 'thrust',
                   'tir_na_nog', 'trashman', 'underground', 'venturama', 'video_pool', 'zorro', 'zynaps')


def default5_judge(word, text, labelled, why, labels=(), old=False):
    """-> (met, what the line shows, fail text or None). labelled / why: default5_evidence; labels: the sprites-off labels
    found; old: a game in DEFAULT5_FROZEN."""
    words = lambda s: len(re.findall(r'[A-Za-z]{2,}', s))
    if word == 'not covered' and len(text) >= 12 and not labelled:
        return False, 'named in the notes as not covered: ' + text, None
    hidden, kept = (HIDDEN.match(text), KEPT.match(text)) if word == 'met' else (None, None)
    if hidden:
        if words(hidden.group(1)) < 3:
            return False, 'the line does not say what the original does there', 'write ' + DEFAULT5_FORMS
        if not labelled:
            return False, why, 'the notes say hidden with the original, but there is ' + why
        return True, 'hidden with the original (%s): %s' % (why, hidden.group(1)), None
    if kept:
        said = kept.group(1)
        if not MOMENT.search(said) or words(MOMENT.sub(' ', said)) < 3:
            return False, 'no frame or moment with what is seen there', 'write ' + DEFAULT5_FORMS
        loose = [n for n in labels if not re.search(r'(?i)(?<![\w.])%s`?\s+is for\s+\S+(?:\s+\S+){2,}' % re.escape(n), said)]
        if loose:
            return False, 'contradicted by the build', ('the notes say kept as the original, but %s turns the sprites off: remove '
                                                        'it, or say in the same line `%s is for <what else, 3 words or more>`'
                                                        % (', '.join(loose), loose[0]))
        return True, 'kept as the original: ' + said, None
    if old and labelled:
        return True, '%s. WARNING: an old line, write %s at the next stage' % (why, DEFAULT5_FORMS), None
    return False, 'the notes say neither form' if labelled else why, 'write ' + DEFAULT5_FORMS


def defaults_check(notes, approved, evidence, slug=None):
    """-> (lines listing each default as met or not met, fail line or None). evidence: {N: (met, text)} where the runner
    can read it (1 and 5), 'labels': the sprites-off labels; 2 to 4 rest on the notes' `- Default N: met: <evidence>`
    line, 5 on the line and the labels (default5_judge)."""
    changed, noted = changed_defaults(approved), noted_defaults(notes)
    lines, bad = ['APPROVED DEFAULTS (A1 step 3; met or not met, from evidence):'], []
    for n, what in sorted(DEFAULTS.items()):
        head = '  %d %s: ' % (n, what)
        if n in changed:
            lines.append(head + 'changed by the user\'s answer (Approved line): check it by hand')
            continue
        word, text = noted.get(n, (None, ''))
        if n == 5:
            met, said, why = default5_judge(word, text, *evidence[5], labels=evidence.get('labels', ()),
                                            old=slug in DEFAULT5_FROZEN)
            lines.append(head + ('MET: ' if met else 'NOT MET: ') + said)
            if why:
                bad.append('Default 5 (%s) is not met: %s. Or name it in games/<slug>.md as `- Default 5: not covered: <why>` (it '
                           'goes into the hand-in; lesson.approved-defaults-are-requirements)' % (what, why))
        elif n in evidence:
            met, why = evidence[n]
            if met:
                lines.append(head + 'MET: ' + why)
            elif word == 'not covered' and len(text) >= 12:
                lines.append(head + 'NOT MET, named in the notes as not covered: ' + text)
            else:
                lines.append(head + 'NOT MET: ' + why)
                bad.append('Default %d (%s) is not met: %s. Fix it, or name it in games/<slug>.md as `- Default %d: not covered: '
                           '<why>` (it goes into the hand-in; lesson.approved-defaults-are-requirements)%s' % (n, what, why, n, '; the notes\' `met` is not evidence'
                                                                    if word == 'met' else ''))
        elif word == 'met' and len(text) >= 12 and n == 4 and _screen_colour(notes):
            lines.append(head + 'NOT MET: ' + _screen_colour(notes))
            bad.append('Default 4 (%s) is not met: %s' % (what, _screen_colour(notes)))
        elif word == 'met' and len(text) >= 12:
            lines.append(head + 'MET (notes): ' + text)
        elif word == 'not covered' and len(text) >= 12:
            lines.append(head + 'NOT MET, named in the notes as not covered: ' + text)
        else:
            lines.append(head + 'not stated')
            bad.append('Default %d (%s): the runner cannot measure it. Write `- Default %d: met: <the evidence: what the build '
                       'does and where it shows>` or `- Default %d: not covered: <why>` in games/<slug>.md' % (n, what, n, n))
    return lines, (' | '.join(bad) if bad else None)


# --- 3. negative controls -------------------------------------------------------------------------------------------
CLEAN = ('pass', 'waived', 'not run', 'not applicable')


def _frames(x, out):
    if isinstance(x, dict):
        if isinstance(x.get('frames'), int):
            out.append((x['frames'], x.get('of') if isinstance(x.get('of'), int) else x['frames'], x.get('how')))
        for v in x.values():
            _frames(v, out)
    return out


def negatives_credit(checks):
    """checks: the run's check entries (nexclash/runchecks.py NAME_checks.json). -> (claimed caught, counted, why not):
    the caught controls count only when every other required check is clean and no replay stopped short of the frames
    the negatives ran over (coverage `frames` in the negatives entry, when the engine gives it)."""
    neg = [c for c in checks if str(c.get('check', '')).startswith('negative')]
    caught = sorted({k for c in neg for k in (c.get('coverage') or {}).get('caught') or []})
    if not caught:
        return [], [], ''
    base = [c for c in checks if c not in neg]
    dirty = ['%s %s%s' % (c['check'], c['status'], ' (%s)' % c['why'][:80] if c.get('why') else '')
             for c in base if c.get('required', True) and c.get('status') not in CLEAN]
    want = max([f for c in neg for f, _, _ in _frames(c.get('coverage'), [])] or [0])
    for c in base:
        for f, of, how in _frames(c.get('coverage'), []):
            if how == 'partial' or (want and f < want):
                dirty.append('%s covers frames 1-%d of %d%s' % (c['check'], f, max(of, want), ' (partial)' if how == 'partial' else ''))
    if dirty:
        return caught, [], 'the unbroken build is not clean over the same frames: ' + '; '.join(dirty[:3])
    if not any(c.get('status') in ('pass', 'waived') for c in base):   # `not run` claims nothing (nexclash/runchecks.py)
        return caught, [], 'no check of the unbroken build passed (none, or only `not run` / `not applicable`): nothing shows it clean'
    return caught, caught, ''


# --- 4. recording coverage ------------------------------------------------------------------------------------------


def ran(addr, executed, is128):
    """Did the survey's recording run the instruction at addr? executed: survey.json `executed` ([[lo, hi]] of the flat
    index: 0-0xBFFF, then 8 banks of 16K for 0xC000-0xFFFF on 128K). None when the survey has no such list."""
    if executed is None:
        return None
    idx = [addr] if addr < 0xC000 or not is128 else [0xC000 + b * 0x4000 + addr - 0xC000 for b in range(8)]
    return any(lo <= i <= hi for i in idx for lo, hi in executed)


def window_words(frames, recording_frames):
    """The survey's window against the recording: 'in the survey's first N of M recording frames (a first look: ...)', or
    'in all N frames of the recording'; '' when survey.json does not say (a survey older than this report)."""
    if not frames or not recording_frames:
        return ''
    if frames >= recording_frames:
        return ' in all %d frames of the recording' % recording_frames
    return (' in the survey\'s first %d of %d recording frames (%d%%; a first look: the rest was never surveyed, so a routine '
            'that ran only later counts as never run)' % (frames, recording_frames, 100 * frames // recording_frames))


def recording_lines(who, inputs, rooms, routines, executed, is128, window=(None, None)):
    """After a recording: the inputs used, the rooms reached, and the approved routines (Routine lines) it never ran, in
    the survey's window (survey.json frames, recording_frames)."""
    out = ['RECORDING (%s): inputs used: %s; rooms reached: %s' % (who, inputs or 'not listed', 'not counted' if rooms is None else rooms)]
    if routines:
        if executed is None:
            out.append('  approved routines run: unknown (survey.json has no `executed` list: a survey older than this report)')
        else:
            seen = window_words(*window)
            never = ['0x%04X (%s)' % (a, role.strip()) for a, role in routines if not ran(a, executed, is128)]
            out.append('  approved routines never run%s: %s' % (seen or ' in it', ', '.join(never) + '. Nothing the checks replay '
                       'proves them: a recording that reaches them (docs/RECORDING_CHECKLIST.md), or say so in the notes'
                       if never else 'none (each `- Routine` line ran%s)' % (' in that window' if seen else '')))
    keys = str(inputs or '').split('(')[0].split()
    if (inputs is not None and len(keys) <= 1) or (rooms is not None and rooms <= 1):
        out.append('  THIN: %s: the player may never have moved; every later check covers little' % (
            'one input' if inputs is not None and len(keys) <= 1 else 'one room or none'))
    return out


def selfcheck():
    """Both directions for each check: a good case passes, a bad case fails. -> failures"""
    bad = []

    def want(cond, what):
        if not cond:
            bad.append('trialchecks: ' + what)

    class S:
        def __init__(self, im, i):
            self.im, self.i = im, i
    # the figure lines: required and answered at A1, readable and kept at B2, absent in notes from before them
    see, col, out = '- See-through effect: %s\n', '- Player colour: dark white: he takes the ink of each cell\n', '- Figure outline: shape: no mask at 0x9000\n- Player figure: frame 9, 80,98-91,117: the figure the walk key moves\n- Clean scenery: not: figures on plain paper\n'
    good, fl = see % 'yes: the hero over ladders' + col + out, figure_lines_problem
    want(fl(good) is None and fl(good + '- Figure mask: none\n') is None and fl(good, {'Original see-through'}) is None
         and fl('', set()) is None, 'good figure lines refused: %s' % [fl(good), fl(good, {'Original see-through'}), fl('', set())])
    want('Original see-through' in (fl(good, {'No figure outlines'}) or ''), 'B2: an effect with no option passed')
    want(all(fl(x) for x in ('', see % 'no: solid' + col, see % 'no: solid' + out, see % 'unsure: XOR plotter' + col + out,
                             see % 'not measured (no recording)' + col + out, good + '- Figure mask: hero 3 hole\n',
                             see % 'no: solid' + out + '- Player colour: cyan\n')), 'A1: a missing or unanswered figure line passed')
    every = fl('') or ''                             # all the missing lines at once, in A1's one fail; one missing: that one alone
    want([k in every for k in ('- See-through effect:', '- Player colour:', '- Figure outline:', '- Player figure:', '- Clean scenery:')] == [True] * 5
         and every.count(' | ') == 4 and ' | ' not in (fl(good.replace('- Figure outline', '- Outline')) or ' | '),
         'A1: not every missing figure line named in one check: %r' % every)
    want('FOLDER player' in (fl(good.replace('- Player figure', '- Nobody')) or '') and fl(good.replace('- Player figure', '- Nobody'), {'Original see-through'}) is None,
         'A1: no player figure line passed, or a build from before it was asked')
    want('Clean scenery' in (fl(good.replace('not: figures', '<not>: figures')) or '') and fl(good.replace('- Clean', '- Old'), {'Original see-through'}) is None,
         'A1: no clean scenery answer passed, or a build from before it was asked')
    pick = '- Player colour: chosen ink 6, bright 1: owner, 2026-01-02, %s\n'
    want(fl(see % 'no: solid' + pick % '"yellow please"' + out) is None and fl(see % 'no: solid' + pick % 'yellow' + out),
         'A1: a chosen colour refused, or taken with no words')
    game = see % 'no: solid' + '- Player colour: game ink 5, bright 1: the hero record at 0x9000\n' + out
    want(fl(game) is None and fl(game, {'No figure outlines'}) is None and 'Player in game colour' in (fl(game, {'Player in game colour'}) or ''),
         'B2: the game\'s own player colour refused, or passed as an option only')
    want('no colour of its own' in (fl(good.replace(': he takes the ink of each cell', '')) or ''), 'A1: a dark white player with no reason passed')
    want(fl(see % 'unsure: XOR plotter', set()) and fl('- Player colour: cyan\n', set()) and fl(see % 'no: solid', set()) is None,
         'B2: an unanswered line passed, or an absent one failed')
    want(fl('\n'.join('- Default %d: not covered: the view is lines' % i for i in (1, 3, 5))) is None, 'a route with no sprites was asked')
    # 1. IM 2 vector: I=0x39 reads 0x39FF / 0x3A00
    want(vector(0x39) == (0x39FF, 0x3A00) and vector(0xFF) == (0xFFFF, 0x0000), 'vector bytes')
    regs = im2_registers([{'im': 1, 'i': 0x3F, 'count': 9}], [('snapshot', S(2, 0x39))])
    want(list(regs) == [0x39], 'IM 2 from a snapshot header: %r' % regs)
    want(im2_registers([{'im': 2, 'i': 0xFE, 'count': 50}]).keys() == {0xFE}, 'IM 2 from the survey replay')
    want(not im2_registers([{'im': 1, 'i': 0x39, 'count': 50}], [('snapshot', S(1, 0x39))]), 'IM 1 is no IM 2')
    asm = ('        ORG 0x3800\n        SAVEBIN "g_page.bin",page,page_end-page\n        SAVEBIN "g_setup.bin", 0xD000 , $-0xD000\n'
           '        SAVEBIN "g_low.bin",#3A10,4 ; the hook above the vector\n')
    syms = {'page': 0x3800, 'page_end': 0x3A48}
    blocks = {'page': bytes(range(256)) * 2 + bytes(0x48), 'setup': b'\x01' * 16, 'low': b'\xC9' * 4}
    pl = placed_blocks(asm, blocks, syms)
    want([(k, s) for k, s, _ in pl] == [('page', 0x3800), ('setup', 0xD000), ('low', 0x3A10)], 'SAVEBIN starts: %r' % [(k, s) for k, s, _ in pl])
    want(evaluate('S7+O_PAT', {'S7': 0x3000, 'O_PAT': 0x10}) == 0x3010 and evaluate('$', {}) is None and evaluate('nope', {}) is None
         and evaluate('3A10h', {}) == 0x3A10 and evaluate('__import__("os")', {}) is None, 'evaluate')
    rom = lambda a: 0x55                                               # the game's byte at every address
    want(im2_problem(regs, pl, rom) and '0x39FF' in im2_problem(regs, pl, rom), 'bad: a hook block over the IM 2 vector passed')
    good = [x for x in pl if x[0] != 'page']
    want(im2_problem(regs, good, rom) is None, 'good: hooks above the vector failed: %s' % im2_problem(regs, good, rom))
    same = [('page', 0x3800, bytes([0x55]) * 0x248)]                   # the game's own bytes kept at the vector: no fault
    want(im2_problem(regs, same, rom) is None, 'good: a block that keeps the game\'s vector bytes failed')
    want(im2_problem({}, pl, rom) is None, 'good: IM 1 with a block there failed')
    rep = ('x.nex: rec 2000 frames, 90 ROM bytes used; every byte the game runs is as recorded\n            reads 2 ROM bytes held '
           'differently on the Next (data: the build\'s own, e.g. a vector, or a fault): 0x39FF, 0x3A00\n')
    want(report_vector_reads(rep, vector(0x39)) == [0x39FF, 0x3A00], 'report vector reads')
    want(im2_problem(regs, good, rom, [rep]) is not None, 'bad: the build report\'s vector reads passed')
    want(im2_problem(regs, good, rom, [rep.replace('0x39FF, 0x3A00', '0x1234')]) is None, 'good: other ROM reads failed')
    # 2. approved defaults
    want(changed_defaults('2026-12-01, defaults but change 3 and 5: no outlines') == {3, 5} and not changed_defaults('2026-12-01, defaults'),
         'changed defaults')
    # review_1226_2: a negated change word is the user insisting on the default, not changing it
    for said in ("2026-12-15, defaults; don't change 5", 'do not change default 5', 'never change 5', 'won\u2019t change 5',
                 "2026-12-16, defaults; I don't want you to change 5", '2026-12-16, defaults, do not ever change 5',
                 '2026-12-16, defaults; no need to change 5'):
        want(not changed_defaults(said), 'bad: a negated change read as a change: ' + said)
    want(changed_defaults('do not change 3, change 5') == {5}, 'a negated and a plain change in one answer')
    want(changed_defaults('no outlines, but change 2 and 4') == {2, 4}, 'a negation in another clause hid a real change')
    ev1 = default1_evidence([(0x9938, 'figure plotter'), (0x8000, 'screen copier')], [('plotter.entry', 0x9938)],
                            [{'site': 0xA08C, 'target': 0x9938}], {0xA08C: 'entry'}, {})
    want(ev1[0], 'good: default 1 with the plotter hooked and its caller at entry: %s' % ev1[1])
    ev1b = default1_evidence([(0x9938, 'figure plotter')], [('plotter.entry', 0x9938)], [{'site': 0xA08C, 'target': 0x9938}],
                             {0xA08C: 'fallback'}, {})
    want(not ev1b[0] and 'fallback' in ev1b[1], 'bad: default 1 with a fallback caller is met')
    want(not default1_evidence([(0x9938, 'figure plotter')], [('screen.clear', 0x8000)], [], {}, {})[0], 'bad: unhooked plotter is met')
    want(not default1_evidence([], [], [], {}, {})[0], 'bad: no figure plotter line is met')
    want(default5_evidence(['plotter.entry', 'local.sprites_off'])[0] and not default5_evidence(['plotter.entry', 'h_plot'])[0], 'default 5')
    # T15: a room drawer is no hide hook
    want(not default5_evidence(['plotter.entry', 'draw_room_tiles'])[0], 'bad: a room-drawing label met default 5')
    # T16 review: window / menu / message / pause / hide names alone are no evidence; a sprites-off name or NR 0x15 code is
    for n in ('pace_window_start', 'h_print_message', 'local.window_open', 'menu_hook', 'pause_loop', 'hide_cursor', 'spread_off'):
        want(not default5_evidence(['plotter.entry', n])[0], 'bad: label %s met default 5 without turning the sprites off' % n)
    for n in ('hide_sprites', 'spr_off', 'SpritesOff'.lower(), 'local.disable_sprites', 'sprites_hidden'):
        want(default5_evidence(['plotter.entry', n])[0], 'good: sprites-off label refused: ' + n)
    src5 = 'window_open:\n    push af\n    nextreg 0x15,0x00\n    ret\nwindow_close:\n    nextreg 0x15, %00000001\n    ret\n'
    want(default5_evidence(['plotter.entry', 'window_open', 'window_close'], src5) ==
         (True, 'sites or labels that turn the sprites off: window_open'), 'good: a label whose code clears NR 0x15 bit 0')
    want(not default5_evidence(['plotter.entry', 'window_close'], 'window_close:\n    nextreg 0x15,1\n    ret\n')[0]
         and not default5_evidence(['plotter.entry', 'w'], 'w:\n    nextreg 0x15,a\n')[0], 'bad: NR 0x15 sprites on / unknown met default 5')
    # review_1226_2: only a whole constant operand counts; `0x10+1` writes 0x11 (sprites on)
    for op in ('0x10+1', '0x10 | 1', '$10+1', '2*8+1', '0x10 +SPR_ON'):
        want(not default5_evidence(['window_open'], 'window_open:\n    nextreg 0x15,%s\n    ret\n' % op)[0],
             'bad: NR 0x15 operand %s met default 5' % op)
    want(default5_evidence(['window_open'], 'window_open:\n    nextreg 0x15,0x10 ; sprites off\n    ret\n')[0], 'good: constant then a comment')
    # T16 review: the notes naming a label is not evidence (the parameter is the hook source, not the notes)
    for said in ('h_plot draws the figures', 'plotter.entry hides them'):
        want(not default5_evidence(['plotter.entry', 'h_plot'], said)[0], 'bad: default 5 met by the notes naming a label: ' + said)
    want(noted_defaults('- Default 3: met\n- Default 4: met: the build does this, see the look pictures\n') ==
         {3: ('met', ''), 4: ('met', 'the build does this, see the look pictures')}, 'bad: a bare `met` took the next line as evidence')
    ev = ('met', 'the build does this, see the look pictures')
    for line in ('- Default 2, 3, 4: met: the build does this, see the look pictures', '- Defaults 2-4: met: the build does this, see the look pictures',
                 '- Default 2, 3 and 4: met: the build does this, see the look pictures'):
        want(noted_defaults(line + '\n') == {2: ev, 3: ev, 4: ev}, 'bad: one line for several defaults not read: %r %r' % (line, noted_defaults(line)))
    full = ''.join('- Default %d: met: the build does this, see the look pictures\n' % n for n in (2, 3, 4))
    full += '- Default 5: met: hidden with the original: it wipes the figures for the pause window\n'
    lines, fail = defaults_check(full, '2026-12-01, defaults', {1: ev1, 5: (True, 'sites that turn the sprites off: local.sprites_off')})
    want(fail is None and len(lines) == 6 and all(' MET' in l for l in lines[1:]), 'good: all defaults met: %s %s' % (fail, lines))
    _, fail = defaults_check(full, '2026-12-01, defaults', {1: ev1, 5: (False, 'no hide site')})
    want(fail and fail.startswith('Default 5'), 'bad: default 5 unmet and not named passed: %s' % fail)
    # Default 4 since 2026-12-22: a `met` that reads the colour from the screen at run time is not met; a fixed colour is
    sampled = full.replace('- Default 4: met: the build does this, see the look pictures', '- Default 4: met: per frame the ink '
                           'of the screen cell under the figure')
    _, fail = defaults_check(sampled, '2026-12-01, defaults', {1: ev1, 5: (True, 'local.sprites_off')})
    want(fail and fail.startswith('Default 4') and '2026-12-22' in fail, 'bad: Default 4 read from the screen passed: %s' % fail)
    _, fail = defaults_check(sampled + '- Figure colours: game: the colour byte at IX+5 changes per level\n', 'x',
                             {1: ev1, 5: (True, 'local.sprites_off')})
    want(fail is None, 'good: a declared game-set colour refused: %s' % fail)
    for said in ("2026-12-15, defaults; don't change 5", 'do not change default 5', "defaults; I don't want you to change 5",
                 'defaults, do not ever change 5', 'defaults; no need to change 5'):
        _, fail = defaults_check(full, said, {1: ev1, 5: (False, 'no hide label')})
        want(fail and fail.startswith('Default 5'), 'bad: %r skipped default 5: %s' % (said, fail))
    lines, fail = defaults_check(full.split('- Default 5')[0] + '- Default 5: not covered: no hide hooks yet, owed to a later version\n', '2026-12-01, defaults',
                                 {1: ev1, 5: (False, 'no hide site')})
    want(fail is None and 'not covered' in lines[5], 'good: unmet default 5 named as not covered failed: %s' % fail)
    _, fail = defaults_check(full.split('- Default 5')[0] + '- Default 5: met: we hide them somewhere\n', 'x', {1: ev1, 5: (False, 'no hide site')})
    want(fail and 'neither form' not in fail and 'hidden with the original' in fail, 'bad: a line in neither form passed')
    _, fail = defaults_check(full.replace('- Default 3: met: the build does this, see the look pictures\n', ''), 'x', {1: ev1, 5: (True, 'y')})
    want(fail and fail.startswith('Default 3'), 'bad: default 3 not stated passed')
    _, fail = defaults_check('', 'x', {1: ev1, 5: (False, 'no hide site')})
    want(fail and [n for n in range(1, 6) if 'Default %d (' % n in fail] == [2, 3, 4, 5] and '- Default 4: met: <the evidence' in fail,
         'bad: not every missing default is named with its form: %s' % fail)
    _, fail = defaults_check(full.replace('- Default 3: met: the build does this, see the look pictures\n', ''), 'x, change 3', {1: ev1, 5: (True, 'y')})
    want(fail is None, 'good: a changed default needs no line: %s' % fail)
    # default 5: the two forms, each with its proof
    hid = '- Default 5: met: hidden with the original: it wipes the figures for the pause window\n'
    kept = '- Default 5: met: kept as the original: frame 4120 the figures stay round the pause box\n'
    on, off = (True, 'sites or labels that turn the sprites off: hide_sprites'), (False, 'no hide site')

    def five(line, ev, labels=(), slug=None):
        return defaults_check(full.split('- Default 5')[0] + line, 'x', {1: ev1, 5: ev, 'labels': labels}, slug)[1]
    want(five(hid, on, ['hide_sprites']) is None, 'good: hidden with the original and a hide label: %s' % five(hid, on, ['hide_sprites']))
    want(five(kept, off) is None, 'good: kept as the original with a frame: %s' % five(kept, off))
    want(five(kept.replace('frame 4120', 'keys H, after the pause box opens,'), off) is None, 'good: keys and a moment')
    want('hidden with the original, but there is no' in (five(hid, off) or ''), 'bad: hidden with no sprites-off label passed')
    want(five(kept.replace('frame 4120', 'in the pause'), off), 'bad: kept with no frame passed')
    want(five('- Default 5: met: kept as the original: frame 4120\n', off), 'bad: a frame with nothing seen passed')
    want('turns the sprites off' in (five(kept, on, ['hide_sprites']) or ''), 'bad: kept beside a sprites-off label passed')
    want(five(kept.rstrip() + '; hide_sprites is for the change of level\n', on, ['hide_sprites']) is None,
         'good: kept, the label explained')
    want(five('', on, ['hide_sprites']), 'bad: a new game with a label and no line passed')
    old_line = '- Default 5: met: blk turns the sprites off at each window\n'
    want(five(old_line, on, ['blk'], DEFAULT5_FROZEN[0]) is None and five(old_line, on, ['blk'], 'zed'),
         'an old line: warned in a released game, failed in a new one')
    want(five(old_line, off, (), DEFAULT5_FROZEN[0]), 'bad: a released game with no label passed on an old line')

    # 3. negative controls: counted only with a clean base over the same frames
    negs = {'check': 'negative controls', 'status': 'pass', 'required': True, 'coverage': {'caught': ['a', 'b', 'c'], 'missed': []}}
    rp = lambda f, of, how, st='pass': {'check': 'rom_paths', 'status': st, 'required': True,
                                        'coverage': {'x.nex': {'r.rzx': {'frames': f, 'of': of, 'how': how}}}}
    c, n, why = negatives_credit([rp(2000, 2000, 'as recorded'), negs])
    want(n == ['a', 'b', 'c'] and not why, 'good: a clean base counts its negatives: %r' % why)
    want(negatives_credit([rp(2000, 15000, 'as recorded'), negs])[1] == ['a', 'b', 'c'], 'good: a quick run (2000 of 15000 frames)')
    want(negatives_credit([rp(2000, 2000, 'as recorded')]) == ([], [], ''), 'no negatives: nothing claimed')
    want(negatives_credit([negs])[1] == [] and negatives_credit([dict(rp(2000, 2000, 'as recorded'), status='not run'), negs])[1] == [],
         'bad: negatives counted with no passing check of the unbroken build (T15)')
    c, n, why = negatives_credit([rp(2000, 2000, 'as recorded', 'fail'), negs])
    want(c == ['a', 'b', 'c'] and n == [] and 'not clean' in why, 'bad: negatives counted over a failing base')
    c, n, why = negatives_credit([rp(700, 2000, 'partial', 'incomplete'), negs])
    want(n == [] and '1-700' in why, 'bad: negatives counted over a base that stopped at frame 700: %r' % why)
    negs2 = dict(negs, coverage=dict(negs['coverage'], frames=2000))
    c, n, why = negatives_credit([rp(1500, 1500, 'last frame'), negs2])
    want(n == [] and '1-1500' in why, 'bad: negatives over 2000 frames, base clean over 1500 only: %r' % why)
    want(negatives_credit([rp(2000, 2000, 'last frame'), negs2])[1] == ['a', 'b', 'c'], 'good: base over the same 2000 frames')
    # 4. recording coverage
    ex = [[0x8000, 0x8010], [0x9938, 0x9960]]
    want(ran(0x9938, ex, False) and not ran(0xA000, ex, False) and ran(0xC100, [[0xC000 + 3 * 0x4000 + 0x100] * 2], True)
         and ran(1, None, False) is None, 'ran')
    rl = recording_lines('played_by machine', 'Q A O P SPACE', 5, [(0x9938, 'figure plotter'), (0xA000, 'attribute writer')], ex, False)
    want('Q A O P SPACE' in rl[0] and 'rooms reached: 5' in rl[0] and '0xA000 (attribute writer)' in rl[1] and '0x9938' not in rl[1],
         'bad: a routine that never ran is not named: %s' % rl)
    rl = recording_lines('a person', None, None, [(0x9938, 'figure plotter')], ex, False)
    want(len(rl) == 2 and 'none (each' in rl[1], 'good: every routine ran: %s' % rl)
    rl = recording_lines('a person', None, None, [(0x9938, 'figure plotter')], ex, False, (15000, 855120))
    want('first 15000 of 855120 recording frames' in rl[1] and 'ran in that window' in rl[1],
         'bad: "every Routine line ran" claimed without the survey window against the recording: %s' % rl)
    rl = recording_lines('a person', None, None, [(0x9938, 'figure plotter')], ex, False, (4000, 4000))
    want('in all 4000 frames' in rl[1] and 'first' not in rl[1], 'good: a whole-recording survey says so: %s' % rl)
    rl = recording_lines('played_by machine', '0', 1, [], ex, False)
    want(any('THIN' in l for l in rl), 'bad: one input, one room is not called thin')
    return bad
