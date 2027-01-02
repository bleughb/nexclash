"""The scouting report: a game in one page of text to paste into a chat, for a person whose assistant cannot run the toolkit.

    python -m nexclash.survey GAME.z80 [--rzx PLAY.rzx] --report          after the survey: FOLDER/scout.md, and printed
    python -m nexclash.scout FOLDER GAME.z80                              from a survey made before

Made from the survey's own findings alone (survey.json and the snapshot): the machine, how the game draws and keeps time, the routines
that probably draw figures, what is not known, and what has to be answered before anything is built. At most LIMIT characters; of the game
it shows single instructions only, never a run of its bytes."""
import json
import os
import sys

LIMIT = 6000
ROUTINES = 8


def _hex(a):
    """An address; the survey's word for code no routine holds ("top") as words"""
    return '0x%04X' % int(a) if str(a).isdigit() else 'the top level'


def drawers(js):
    """[(address, what the survey says)] of the routines that probably draw, the likeliest figure plotters first: those that fill a back
    buffer (they never touch the screen themselves), then the screen writers that are no block copier."""
    out, seen = [], set()

    def add(a, text):
        if a not in seen:
            seen.add(a)
            out.append((a, text))
    calls = lambda r: ', '.join(_hex(x) for x in list(r)[:4]) or 'nothing seen'
    find = js.get('findings') or {}
    for w in find.get('back_buffer_writers') or []:
        add(w['routine'], 'writes %d bytes into the off-screen picture %s-%s that %s copies to the screen; called from %s' % (
            w['bytes'], _hex(w['span'][0]), _hex(w['span'][1]), _hex(w['copier']), calls(w.get('called_from') or [])))
    role = lambda r: r.get('role', 'unknown')
    rows = sorted(js.get('routines') or [], key=lambda r: ('copier' in role(r) or role(r) == 'scroller', role(r) == 'unknown'))
    for r in rows:
        add(r['routine'], '%s; %d pixel and %d colour bytes written in %d calls; called from %s' % (
            'scroller: it moves the picture where it stands, no figure' if role(r) == 'scroller' else role(r), r.get('pixel_bytes', 0), r.get('attr_bytes', 0), r.get('calls', 0), calls(r.get('called_from_routines') or [])))
    return out


def pacing(js):
    p = (js.get('measured') or {}).get('pace') or {}
    waits = max(('halt', 'poll'), key=lambda k: p.get(k, 0)) if p else None
    if (js.get('findings') or {}).get('pacing') == 'no interrupts':
        return 'interrupts are off: nothing ties the game to the frame, so any time a change adds slows it down'
    if not p.get(waits):
        return 'no wait for the frame was seen: it probably runs as fast as it can, so any time a change adds slows it down'
    return 'waits for the frame in %d of %d frames seen (%s)' % (p[waits], js.get('frames') or 0, 'HALT' if waits == 'halt' else 'a loop that polls')


def unknowns(js):
    out = []
    kinds = (js.get('play') or {}).get('kinds') or []
    if 'person' not in kinds:
        out.append('Nobody\'s play was seen, only %s: later rooms and levels are missing here.' % ('the machine\'s' if kinds else 'a run without keys'))
    n = js.get('coverage_gaps') or 0
    if n:
        out.append('%d call(s) of the drawing routines never ran: what they draw is not known.' % n)
    cov = js.get('coverage') or {}
    if cov.get('reach_unrun'):
        out.append('%d instructions that can be reached never ran.' % cov['reach_unrun'])
    if any(r.get('role', 'unknown') == 'unknown' for r in js.get('routines') or []):
        out.append('Rows marked "unknown" are the call that was running; the drawing code itself may sit elsewhere.')
    smc = (js.get('code') or {}).get('self_modifying') or []
    if smc:
        out.append('The game changes its own code at %s: do not place a change there.' % ', '.join(_hex(x[0]) for x in smc[:6]))
    if js.get('next_outs'):
        out.append('The game writes to ports that the Next listens to: those writes must be kept off its registers.')
    return out


QUESTIONS = (
    'Which figure does the player control, and who are the main enemies? (Look at the game.)',
    'Which routine above draws each of them? Show the instruction there that writes the picture.',
    'What does that routine get: picture address, x, y, width, height, in which registers or variables?',
    'Where is the end of one full picture, so that all figures of it can be shown together?',
    'Which keys start a game from this snapshot, and which keys play it?',
    'Which fixed colour should each figure have? (An alpha needs its own colour for the main figures, nothing more.)',
)


def report(js, name, instruction=None):
    """js: survey.json; instruction: address -> the one instruction there. -> text, LIMIT characters at most"""
    joy = js.get('joystick') or {}
    find = js.get('findings') or {}
    head = ['# Scouting report: %s' % name, '',
            'For an alpha version on the ZX Spectrum Next: the game goes on as it is, its main figures become hardware sprites with their own '
            'colours. Everything here was measured by a survey; "probably" means read the code first.', '',
            '- Machine: %s. Joystick: %s.' % (js.get('machine') or '?', 'Kempston is read' if joy.get('kempston') == 'read' else 'no Kempston read seen'),
            '- Seen: %d frames of play (%s).' % (js.get('frames') or 0, ', '.join((js.get('play') or {}).get('kinds') or ['a run without keys'])),
            '- How it draws: %s.' % (find.get('model') or 'not told'),
            '- Pace: %s.' % pacing(js),
            '- Moving figures: %s.' % ((find.get('figures') or {}).get('verdict') or 'not told')]
    if js.get('mode') not in (None, 'full'):
        return '\n'.join(head[:2] + ['The survey stopped: %s' % (js.get('outcome') or js['mode'])])[:LIMIT] + '\n'
    if js.get('engine') not in (None, 'unknown'):
        head.append('- The toolkit already has an engine for this game (`%s`).' % js['engine'])
    rows = []
    for a, text in drawers(js)[:ROUTINES]:
        if str(a).isdigit():
            rows.append('- %s (%d): %s.%s' % (_hex(a), int(a), text, ' It begins `%s`.' % instruction(int(a)) if instruction else ''))
        else:                                       # code no routine holds: the survey has no address for it
            rows.append('- The main program itself, outside any routine: %s.' % text)
    pics = ['- Probably a table of %d pictures at %s-%s.' % (len(t.get('pictures') or []), _hex(t['lo']), _hex(t['hi'])) for t in (js.get('picture_tables') or [])[:4]]
    tail = ['', '## Not known'] + ['- ' + x for x in unknowns(js) or ['Nothing the survey can name.']] + \
        ['', '## To answer before building'] + ['%d. %s' % x for x in enumerate(QUESTIONS, 1)] + \
        ['', 'Send back: the answers with addresses. Do not send or ask for game files: the person has their own copy.']
    while True:
        text = '\n'.join(head + ['', '## Routines that probably draw'] + (rows or ['- None was seen drawing.']) + pics + tail) + '\n'
        if len(text) <= LIMIT or not (pics or rows):
            return text[:LIMIT]
        (pics or rows).pop()                        # the likeliest are first


def write(folder, z80, js=None):
    """scout.md beside survey.json. -> its text"""
    from skoolkit.snapshot import Snapshot
    from . import simrun
    if js is None:
        with open(os.path.join(folder, 'survey.json'), encoding='utf-8') as f:
            js = json.load(f)
    try:
        mem = simrun.addr_view(Snapshot.get(z80))
        one = lambda a: simrun.disasm(mem, a)[0]
    except Exception:                               # noqa: BLE001 - a kind of snapshot this reader cannot open: the report goes without
        one = None
    text = report(js, os.path.splitext(os.path.basename(z80))[0], one)
    with open(os.path.join(folder, 'scout.md'), 'w', encoding='utf-8') as f:
        f.write(text)
    return text


def selfcheck():
    """Made-up findings: a long list is cut to LIMIT with the questions whole, the likeliest routine first; an empty survey still asks. -> failures"""
    row = lambda i, role: {'routine': 0x8000 + i, 'role': role, 'pixel_bytes': 9, 'calls': 3, 'called_from_routines': {'top': 1, **{str(0x9000 + k): 1 for k in range(9)}}}
    js = {'machine': '48K', 'mode': 'full', 'frames': 50, 'play': {'kinds': ['machine']}, 'measured': {'pace': {'halt': 40, 'poll': 1}},
          'findings': {'model': 'm' * 3000, 'back_buffer_writers': [{'routine': 0xA000, 'bytes': 5, 'span': [0x6000, 0x6FFF], 'copier': 0x8000}]},
          'routines': [row(0, 'screen copier')] + [row(i, 'figure plotter' if i == 7 else 'unknown') for i in range(1, 40)] +
          [dict(row(0, 'screen writer'), routine='top'), row(50, 'scroller')],
          'picture_tables': [{'lo': 1, 'hi': 2, 'pictures': [1] * 9}] * 4}
    got, bare = report(js, 'Zed', lambda a: 'LD A,%d ' % (a + 1) + 'x' * 200), report({}, 'Zed')      # a + 1: an address is a number
    bad = []
    if len(got) > LIMIT or QUESTIONS[-1] not in got or 'only the machine\'s' not in got or 'waits for the frame in 40 of 50' not in got:
        bad.append('scout: a long report: %d characters' % len(got))
    if 'The main program itself' not in got:
        bad.append('scout: code outside any routine')
    if [a for a, _ in drawers(js)][:3] != [0xA000, 0x8007, 'top'] or [a for a, _ in drawers(js)][-2:] != [0x8000, 0x8032]:
        bad.append('scout: order %s' % [_hex(a) for a, _ in drawers(js)][:4])
    if QUESTIONS[0] not in bare or 'None was seen drawing' not in bare:
        bad.append('scout: an empty survey')
    return bad


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit('usage: python -m nexclash.scout SURVEY_FOLDER GAME.z80')
    print(write(sys.argv[1], sys.argv[2]))
