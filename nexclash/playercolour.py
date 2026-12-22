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


def wanted(got):
    """got: setting()'s first value. -> the (ink, bright) the default build's player must be in: the colour chosen for this game, else dark white. None: the
    notes settle it another way (the game's own colour on evidence, or no player figure)."""
    if isinstance(got, tuple) and got[0] == 'chosen':
        return got[1:]
    return (DARK_WHITE, 0) if got in (None, 'dark white') else None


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
                              '- Player colour: game ink 5, bright 1: the hero record at 0x9000')] == [(7, 0), (7, 0), (6, 1), None, None],
         'the wanted colour wrong')
    want(NEXT8 >> 5 == 5 and (NEXT8 >> 2) & 7 == 5 and NEXT8 & 3 == 2 and DARK_WHITE == 7, 'dark white values wrong')
    return bad


if __name__ == '__main__':
    b = selfcheck()
    print('playercolour selfcheck: %s' % ('PASS' if not b else 'FAIL ' + '; '.join(b)))
    raise SystemExit(1 if b else 0)
