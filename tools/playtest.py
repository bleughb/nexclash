"""Does a .nex start and play? A run in OverSpec without a window: no JNext, no CSpect, no card image.

    python tools/playtest.py GAME_sprites.nex --start "150:space 220:1" --keys "o p q a space" [--plain GAME.nex] [--out DIR]

--start FRAME:KEY[/FRAMES HELD] ...: the keys that begin a game, counted from the load (held 10 frames unless given).
--keys KEY ...: the keys of play, held in turn (`caps+5`: two together).

The program is run twice, with the play keys and without. It plays when its picture still changes at the end, the keys make a
difference and the build's own figures (sprites or Layer 2) are on screen: a menu that only answers its keys is not play. --plain adds the original beside it. The answer is about starting and playing only: look at the sheet, and measure the
speed with tools/speedtest.py. Exit code 0: plays; 1: not shown; 2: could not run.
"""
import argparse
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from nexclash import overspec                              # noqa: E402

STEP = 37                                                  # frames between pictures: shares no period with the keys (25 each), or two opposite ones show one place
HOLD, GAP = 20, 5                                          # frames a play key is held, and the pause after it


def start_keys(text):
    """'150:space 220:1/20' -> [(150, 'space', 10), (220, '1', 20)]; the keys may not overlap."""
    out, end = [], 0
    for item in text.split():
        at, _, key = item.partition(':')
        key, _, held = key.partition('/')
        at, held = int(at), int(held or 10)
        if not overspec.key_names(key) or held < 1 or at < end:
            raise ValueError('--start: %s: FRAME:KEY[/FRAMES], in order, no two at a time' % item)
        out.append((at, key, held))
        end = at + held
    return out


def plan(start, keys, settle, frames):
    """[(key, frames)] of a whole run, and the frame at which play begins."""
    out, now = [], 0
    for at, key, held in start:
        out += [('', at - now), (key, held)]
        now = at + held
    begin = now + settle
    out.append(('', settle))
    now, k = 0, 0
    while now < frames:
        out += [(keys[k % len(keys)], HOLD), ('', GAP)] if keys else [('', HOLD + GAP)]
        now, k = now + HOLD + GAP, k + 1
    return [(k, n) for k, n in out if n > 0], begin


def play(nex, steps, begin, data):
    """The pictures of play, one every STEP frames, and whether each shows the build's own figures."""
    seen, own, now, due = [], [], 0, begin
    with overspec.Machine(data) as m:
        m.load(nex)
        for key, n in steps:
            while n:
                k = min(n, due - now)
                if k:
                    m.run(k, key)
                now, n = now + k, n - k
                if now == due:
                    seen.append(m.picture())
                    own.append(m.own_figures())
                    due += STEP
    return seen, own


def judge(keyed, idle, own, plain=None):
    """What the pictures of the two runs show -> (plays, sentence). Pictures only have to compare; own: the build's figures, per picture.
    plain: the original's pictures under the same keys: when it stands still too, the keys are at fault."""
    if len(keyed) < 8:
        return False, 'only %d pictures: ask for more frames' % len(keyed)
    late = keyed[len(keyed) // 2:]
    changes = sum(a != b for a, b in zip(late, late[1:]))
    if changes < 3 and plain and sum(a != b for a, b in zip(plain[len(plain) // 2:], plain[len(plain) // 2 + 1:])) < 3:
        return False, 'the picture stands still in the second half, the original\'s too: the keys, not the build'
    if changes < 3:
        return False, 'the picture stands still in the second half (%d changes in %d pictures): stopped, or waiting for a key' % (changes, len(late))
    differ = sum(a != b for a, b in zip(keyed, idle))
    if differ < 3:
        return False, 'the picture is the same with and without keys: not in play, or other keys are needed'
    if sum(own) * 2 < len(own):
        return False, 'it answers the keys, but the build\'s own figures are in %d of %d pictures: a menu? Give the start keys of the game' % (sum(own), len(own))
    return True, '%d changes in the last %d pictures, %d of %d differ from the run without keys, own figures in %d' % (
        changes, len(late), differ, len(keyed), sum(own))


def sheet(rows, path, cols=8):
    """One row a run, with its name; `cols` pictures spread over the run."""
    from PIL import Image, ImageDraw
    out = Image.new('RGB', (cols * 164, len(rows) * 136), (70, 0, 70))
    for y, (name, ims) in enumerate(rows):
        for x in range(cols):
            k = x * (len(ims) - 1) // (cols - 1)
            out.paste(ims[k].resize((160, 120)), (x * 164, y * 136 + 14))
            ImageDraw.Draw(out).text((x * 164 + 2, y * 136 + 1), '%s +%d' % (name, k * STEP), fill=(255, 255, 0))
    out.save(path)


def selfcheck():
    bad = []

    def want(ok, what):
        if not ok:
            bad.append(what)
    want(start_keys('150:space 220:1/20') == [(150, 'space', 10), (220, '1', 20)], 'start keys')
    for wrong in ('5:', '9:a/0', '9:a 12:b'):
        try:
            start_keys(wrong)
            bad.append('taken: ' + wrong)
        except ValueError:
            pass
    steps, begin = plan(start_keys('150:space'), ['o', 'caps+5'], 40, 100)
    want(begin == 200 and steps[:4] == [('', 150), ('space', 10), ('', 40), ('o', 20)] and steps[5] == ('caps+5', 20) and sum(n for _, n in steps) == 300, 'plan: %s' % steps)
    want(all(k == '' for k, _ in plan([], [], 0, 100)[0]), 'a run without keys presses one')
    want(judge(list(range(20)), [0] * 20, [True] * 20)[0], 'a game that plays')
    want('a menu?' in judge(list(range(20)), [0] * 20, [False] * 15 + [True] * 5)[1], 'a menu that answers the keys')
    want('stands still' in judge(list(range(10)) + [9] * 10, [0] * 20, [True] * 20)[1], 'a game that stops half way')
    want('the keys, not the build' in judge([1] * 20, [0] * 20, [True] * 20, [7] * 20)[1] and 'the keys' not in judge([1] * 20, [0] * 20, [True] * 20, list(range(20)))[1],
         'the original stands still too')
    for keys in (['i', 'p'], ['i', 'p', 'q', 'a']):         # two opposite keys: a man who steps to and fro is at more than one place in the pictures
        man, now, places, due = 0, 0, [], 0
        for k, n in plan([], keys, 0, 1500)[0]:
            for _ in range(n):
                if now == due:
                    places.append(man)
                    due += STEP
                man += (k == 'p') - (k == 'i')
                now += 1
        want(judge(places, [0] * len(places), [True] * len(places))[0], 'two opposite keys: the man seems to stand still: %s' % places)
    want('with and without' in judge(list(range(20)), list(range(20)), [True] * 20)[1], 'a demo that no key changes')
    want(not judge([1, 2], [0, 0], [True] * 2)[0], 'two pictures prove nothing')
    print('playtest selfcheck %s' % ('FAILED: ' + '; '.join(bad) if bad else 'PASSED'))
    return 1 if bad else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('nex', nargs='?')
    ap.add_argument('--plain', help='the original as a .nex, for the same run beside it')
    ap.add_argument('--start', default='', help='FRAME:KEY[/FRAMES] ...')
    ap.add_argument('--keys', default='o p q a space')
    ap.add_argument('--settle', type=int, default=150, help='frames between the last start key and play')
    ap.add_argument('--frames', type=int, default=1500)
    ap.add_argument('--out', default='playtest_out')
    ap.add_argument('--selfcheck', action='store_true')
    a = ap.parse_args(argv)
    if a.selfcheck:
        return selfcheck()
    if not a.nex:
        ap.error('which .nex?')
    try:
        start = start_keys(a.start)
        steps, begin = plan(start, a.keys.split(), a.settle, a.frames)
        idle_steps = plan(start, [], a.settle, a.frames)[0]
        os.makedirs(a.out, exist_ok=True)
        run = lambda name, nex, s: play(nex, s, begin, os.path.join(a.out, 'data_' + name))
        (keyed, own), (idle, _) = run('build', a.nex, steps), run('no_keys', a.nex, idle_steps)
        rows = [('build', keyed), ('no keys', idle)] + ([('plain', run('plain', a.plain, steps)[0])] if a.plain else [])
    except (OSError, ValueError, RuntimeError) as e:
        print('playtest: could not run: %s' % e)
        return 2
    path = os.path.join(a.out, os.path.splitext(os.path.basename(a.nex))[0] + '.png')
    sheet(rows, path)
    ok, why = judge([p.tobytes() for p in keyed], [p.tobytes() for p in idle], own, [p.tobytes() for p in rows[2][1]] if a.plain else None)
    print('playtest: %s: %s\n  look at %s' % ('PLAYS' if ok else 'NOT SHOWN', why, path))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
