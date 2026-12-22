"""The player colour option, an NXC menu option any engine can expose (shared plumbing, no game in it).

The standing design (owner, 2026-12-22: "sprite should stay 1 colour only, for the main player, this should be the dark
white colour") gives the main player's body dark white: Spectrum white, not bright. A game that gives its player a fixed
colour of its own offers that colour as the option: the menu line MENU, off on every menu, gives the build with the
game's own player colour (toggle()). The default build stays dark white unless the person making it picks another colour
(owner, 2026-12-22: "the dark white player should be an option shown when creating a nexclash....the default is chosen if no
other preference is provided"). Engines add the entry to NAME_outputs.json
"toggles" and say it in the A1 notes: `- Player colour: dark white`, `- Player colour: game ink <0-7>, bright <0/1>:
<evidence>` (the game's own fixed colour for its player, offered as the option), `- Player colour: chosen ink <0-7>, bright <0/1>:
<who>, YYYY-MM-DD, "<their words>"` (the default build has the player in it) or `- Player colour: none: <why no player figure>`.
Two players: each its own fixed colour, player 1 in the chosen one (the toolkit's default, not words of the owner).
"""

MENU = 'Player in game colour'   # the menu line (at most 25 characters): off on every menu, so dark white is the default
WHAT = "the player in the game's own fixed colour; the default build has the player dark white"
NOTE_KEY = '- Player colour:'
DARK_WHITE = 7                   # Spectrum ink 7 with BRIGHT off
RGB = (205, 205, 205)            # dark white as the toolkit's standard colours draw it (looksbs.STD[7]; bright white 255)
NEXT8 = 0xB6                     # the Next's 8-bit palette value for it (RRRGGGBB 101 101 10), the default ULA white


def toggle(game_colour, loading=None, colours=None):
    """The NAME_outputs.json "toggles" entry: game_colour = the build with the player in the game's own colour (same length
    and layout as the default build). -> {MENU: {...}}."""
    return {MENU: {'logic': False, 'what': WHAT, 'default': game_colour, 'loading': loading, 'colours': colours or {}}}


def setting(notes):
    """The A1 notes' player colour line -> ('dark white' | (ink, bright): the game's own, an option | ('chosen', ink, bright)
    | 'none': no player figure, evidence or problem); (None, '') with no line."""
    import datetime
    import re
    for line in (notes or '').splitlines():
        if line.startswith(NOTE_KEY):
            v = line[len(NOTE_KEY):].strip()
            if re.match(r'(?i)dark white\b', v):
                return 'dark white', v[10:].strip(' :')
            m = re.match(r'(?i)game\s+ink\s+([0-7])\s*,?\s*bright\s+([01])\s*:\s*(.+)$', v)
            if m and len(m.group(3).split()) >= 3:
                return (int(m.group(1)), int(m.group(2))), m.group(3).strip()
            m = re.match(r'(?i)chosen\s+ink\s+([0-7])\s*,?\s*bright\s+([01])\s*:\s*(\w[^,]*,\s*(\d{4}-\d\d-\d\d)\s*,\s*["\u201c][^"\u201d]*\w[^"\u201d]*["\u201d].*)$', v)
            if m:
                try:
                    datetime.date(*map(int, m.group(4).split('-')))
                    return ('chosen', int(m.group(1)), int(m.group(2))), m.group(3).strip()
                except ValueError:
                    pass
            m = re.match(r'(?i)none\s*:\s*(.+)$', v)
            if m and len(m.group(1).split()) >= 3:
                return 'none', m.group(1).strip()
            return None, ('the player colour line names none of `dark white`, `game ink N, bright B: <evidence>`, `chosen ink N, '
                          'bright B: <who>, YYYY-MM-DD, "<their words>"`, `none: <why the game has no player figure>`: %s' % v)
    return None, ''


INKS = ('black', 'blue', 'red', 'magenta', 'green', 'cyan', 'yellow', 'white')


def name(c):
    """(ink, bright) in words."""
    return INKS[c[0]] if not c[0] else ('bright ' if c[1] else 'dark ') + INKS[c[0]]


def read_colour(words, offered=()):
    """A colour a person named: `ink 6, bright 1`, `bright yellow`, `yellow` (the sheet's yellow, else not bright), or a number of
    the sheet (offered: playersheet.offered()). -> (ink, bright), None when it names none, or not one."""
    import re
    t = (words or '').strip().lower()
    m = re.match(r'(?:colou?r\s*|option\s*|number\s*|no\.?\s*)?#?(\d+)\b(?!\s*,?\s*bright)', t)
    if m:
        return next(((c['ink'], c['bright']) for c in offered if c['n'] == int(m.group(1))), None)
    m = re.search(r'\bink\s+([0-7])\s*,?\s*bright\s+([01])\b', t)
    if m:
        return int(m.group(1)), int(m.group(2))
    got = set()
    for m in re.finditer(r'(?:\b(dark|bright|light)\s+)?\b(%s|grey|gray)\b' % '|'.join(INKS), t):
        if re.search(r"(?:\bnot|n't|\bnever|\bno)\b[^,.;]*$", t[:m.start()]):
            continue
        ink = 7 if m.group(2) in ('grey', 'gray') else INKS.index(m.group(2))
        on = [c['bright'] for c in offered if c['ink'] == ink]
        got.add((ink, int(m.group(1) != 'dark') if m.group(1) else on[0] if len(on) == 1 else 0))
    return got.pop() if len(got) == 1 else None


OTHERS = (r"(?i)\b(?:enem(?:y|ies)|baddies|monsters?|ghosts?|guards?|aliens?|boss(?:es)?|items?|pickups?|objects?|bullets?|missiles?|"
          r"outlines?|surrounds?|borders?|backgrounds?|scenery|rooms?|floors?|walls?|sky|paper|text|letters|menu|score|panel|hud|screens?)\b")


def _clauses(answer):
    """An answer cut where its subject can change: `player yellow, enemies red`. The date in front is left out."""
    import re
    return [t.strip() for t in re.split(r'(?i)[,.;\n]|\b(?:and|with|but|while)\b', re.sub(r'^\s*\d{4}-\d\d-\d\d\W*', '', answer or '')) if t.strip()]


def _said(answer):
    """The parts of an answer about the player: [(a colour word was used, the words)]."""
    import re
    return [(bool(m.group(1)), m.group(2)) for m in re.finditer(
        r"(?i)\bplayer(?:'s)?\b(?:\s+(?:body|sprite|figure))?(\s+colou?r)?\s*(?:(?:is|in|to|as|should be|must be)\b|[=:])?\s*([^.;\n]*)", _own(answer))]


def _own(answer):
    """The answer without the clauses on another figure or thing (OTHERS) that name no player: `player yellow, enemies red`."""
    import re
    return '; '.join(re.sub(r'(?i)\bink\s+([0-7])\s*;?\s*bright', r'ink \1 bright', t) for t in _clauses(
        re.sub(r'(?i)(\bink\s+[0-7])\s*,\s*(bright\b)', r'\1 \2', answer or '')) if re.search(r'(?i)\bplayer', t) or not re.search(OTHERS, t))


def asked(answer, offered=()):
    """The player's colour in an answer to the whole design question: only words about the player (`player colour 3`, `player: bright
    yellow`), never another number or colour in it (`player 2` is no colour; `enemies red` is another figure's). -> (ink, bright) or None: none read."""
    for worded, words in _said(answer):
        c = None if words[:1].isdigit() and not worded else read_colour(words, offered)
        if c:
            return c
    return None


def unclear(answer, offered=()):
    """The words that may be about the player's colour but name no one colour (`player red or yellow`, `player colour 9`), do not say
    whose colour they are (`make him yellow`, `yellow`), or could be a default's number as well (`3` alone, `colour 3`), or None."""
    import re
    text = re.sub(r'^\s*\d{4}-\d\d-\d\d\W*', '', answer or '').strip()
    lone = re.match(r'(?i)(?:(?:number|option|no\.?)\s*)?#?\d+\W*$', text)
    if lone:
        return text
    loose = re.search(r"(?i)(?<!player )(?<!player's )\bcolou?r\s+#?\d+\b", text)
    if loose:
        return loose.group(0)
    named = r'(?i)\b(?:%s|grey|gray)\b' % '|'.join(INKS)
    whose = next((t for t in _clauses(text) if re.search(named, t) and not re.search(r'(?i)\bplayer', t) and not re.search(OTHERS, t)), None)
    if whose:
        return whose
    if asked(answer, offered):
        return None
    return next((w.strip() for worded, w in _said(answer) if worded and w.strip() and not re.match(r'(?i)\W*default', w)
                 or re.search(r'(?i)\b(%s|grey|gray|ink)\b' % '|'.join(INKS), w)), None)


def wanted(got):
    """got: setting()'s first value. -> the (ink, bright) the default build's player must be in: the colour chosen for this game,
    else dark white, also where the notes give the game's own colour (the option MENU). None: no player figure."""
    if isinstance(got, tuple) and got[0] == 'chosen':
        return got[1:]
    return None if got == 'none' else (DARK_WHITE, 0)


def option_problem(notes, menu_lines):
    """`- Player colour: game ink ...` needs the NXC option (not where that colour is dark white): -> a problem, or None.
    menu_lines: the build's toggle names."""
    got = setting(notes)[0]
    if isinstance(got, tuple) and got[0] != 'chosen' and got != (DARK_WHITE, 0) and MENU not in (menu_lines or ()):
        return ('`%s game ink %d, bright %d` but the build has no `%s` option: the default player is dark white, the game\'s own colour an NXC '
                'option (nexclash/playercolour.toggle)' % ((NOTE_KEY,) + got + (MENU,)))
    return None


def selfcheck():
    bad = []
    want = lambda ok, why: ok or bad.append(why)
    want(len(MENU) <= 25, 'menu line too long')
    t = toggle('x_playercolour.nex')
    want(t[MENU]['default'] == 'x_playercolour.nex' and t[MENU]['logic'] is False, 'toggle entry wrong')
    want(setting('- Player colour: dark white')[0] == 'dark white', 'dark white not read')
    want(setting('- Player colour: game ink 5, bright 1: the hero record holds 0x45 at every plot') ==
         ((5, 1), 'the hero record holds 0x45 at every plot'), 'game colour not read')
    want(setting('- Player colour: game ink 5, bright 1: yes')[0] is None and setting('- Player colour: cyan')[0] is None
         and setting('nothing') == (None, ''), 'a line with no evidence or no kind was read')
    want(setting('- Player colour: none: the player is a cursor, no figure')[0] == 'none' and setting('- Player colour: none')[0] is None,
         'a game with no player figure not read')
    pick = '- Player colour: chosen ink %s, bright 1: %s'
    want(setting(pick % (6, 'owner, 2026-01-02, "yellow please"')) == (('chosen', 6, 1), 'owner, 2026-01-02, "yellow please"'),
         'a chosen colour not read')
    want(all(setting(pick % x)[0] is None for x in ((8, 'owner, 2026-01-02, "yes"'), (6, 'owner, "yes"'), (6, 'owner, 2026-13-02, "yes"'),
                                                    (6, 'owner, 2026-01-02, yes'), (6, ''))), 'a choice with no colour, date or words was read')
    want([wanted(setting(x)[0]) for x in ('', '- Player colour: dark white', pick % (6, 'owner, 2026-01-02, "yes"'), '- Player colour: none: a cursor is no figure',
                              '- Player colour: game ink 5, bright 1: the hero record at 0x9000')] == [(7, 0), (7, 0), (6, 1), None, (7, 0)],
         'the wanted colour wrong')
    own = '- Player colour: game ink %d, bright 0: the hero record at 0x9000'
    want([bool(option_problem(n, m)) for n, m in ((own % 5, ()), (own % 5, (MENU,)), (own % 7, ()), ('- Player colour: dark white', ()), (pick % (6, 'owner, 2026-01-02, "yes"'), ()))]
         == [True] + [False] * 4, 'the option for the game\'s own colour')
    sheet = [{'n': 1, 'ink': 7, 'bright': 0}, {'n': 2, 'ink': 6, 'bright': 1}, {'n': 3, 'ink': 2, 'bright': 1}]
    want([asked(t, sheet) for t in ('defaults', 'defaults, player colour 3', 'defaults, change 3 to red', 'player: bright yellow', 'make the player yellow',
                                    'the player in dark red please', 'player colour 9', 'player not red', 'player red or yellow', 'player ink 5, bright 0')] ==
         [None, (2, 1), None, (6, 1), (6, 1), (2, 0), None, None, None, (5, 0)], 'the player\'s colour in an answer read wrong')
    want([bool(unclear(t, sheet)) for t in ('defaults', 'player colour 3', 'player colour default', 'player 2 is a sprite too', 'player red or yellow',
                                            'player colour 9', 'player not red',
                                            '3', '2026-12-22, 3.', 'colour 3', '2026-12-22, defaults, change 3', "the player's colour 2", '2026-12-22, player colour 3')]
         == [False] * 4 + [True] * 6 + [False] * 3 and asked('player 2 is a sprite too', sheet) is None,
         'an unclear colour for the player not said, or a clear answer called unclear')
    # a colour that does not say whose it is asks; another figure's colour, or the outline's, is no word on the player
    asks = ('defaults, make him yellow', 'the hero bright yellow', 'yellow', '2026-12-22, defaults, yellow for the main character', 'player red and yellow')
    fine = ('player yellow, enemies red', 'player bright yellow with black outline', 'defaults, enemies red', 'red enemies and a black border', 'player ink 5, bright 0')
    want(all(unclear(t, sheet) for t in asks) and not any(unclear(t, sheet) for t in fine)
         and [asked(t, sheet) for t in fine] == [(6, 1), (6, 1), None, None, (5, 0)],
         'whose colour: %r' % [(unclear(t, sheet), asked(t, sheet)) for t in asks + fine])
    want(name((7, 0)) == 'dark white' and read_colour(name((6, 1))) == (6, 1) and read_colour('yellow') == (6, 0), 'a colour\'s name read wrong')
    want(NEXT8 >> 5 == 5 and (NEXT8 >> 2) & 7 == 5 and NEXT8 & 3 == 2 and DARK_WHITE == 7, 'dark white values wrong')
    return bad


if __name__ == '__main__':
    b = selfcheck()
    print('playercolour selfcheck: %s' % ('PASS' if not b else 'FAIL ' + '; '.join(b)))
    raise SystemExit(1 if b else 0)
