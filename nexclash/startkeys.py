"""How a snapshot that stands at a menu gets into play, for the survey's free run (no recording): what the program asks for and which
presses change the screen.

One held key is not enough: many games drop a tune at the first key, or open a second menu that waits for a release before the next. So
from the snapshot: the key rows the program's own IN reads ask for; then, up to DEPTH menus deep, each likely key pressed, released and,
where that did nothing, pressed again, always against the same frames with no key. The way in is kept when figures move after it.
texts() prints what stands readable near KEY / PRESS / START in every bank: a scroller often names the key no menu shows.
The whole search for a recording is `python -m nexclash.discover record`; this is the few seconds' version.

  python -m nexclash.startkeys GAME.z80
  python -m nexclash.startkeys --selfcheck
"""
import collections
import re
import sys

LADDER = ('SPACE', 'ENTER', '0', '1', 'S', 'Y', 'P', 'K:FIRE')
DEPTH = 3                   # menus on the way
HOLD, REST = 10, 40         # frames a key is held, and quiet after it
AFTER = 200                 # frames looked at for moving figures
CAP = 6000                  # frames in all
CHANGE = 30                 # character cells (of 768) that differ from the run with no key: the press did something
MOVES = 0.3                 # share of the looks in which something small moved: play (or a demo)
WORDS = re.compile(rb'KEY|PRESS|START|FIRE TO|ANY')


def texts(banks, most=8):
    """[(bank, address, text)]: readable stretches that name a key, a press or a start. banks: [(name, base address, bytes)]"""
    out, seen = [], set()
    for name, base, data in banks:
        plain = bytes(b & 0x7F for b in data)              # the last letter often carries bit 7
        for m in re.finditer(rb'[ -Z\\-z]{8,}', plain):
            t = m.group()
            up = t.upper()
            w = WORDS.search(up)
            letters = sum(c in b'ABCDEFGHIJKLMNOPQRSTUVWXYZ ' for c in up)
            if not w or letters < .8 * len(t) or b' ' not in t.strip() or not re.search(rb'[A-Z]{3,} +[A-Z]{2,}', up):
                continue
            a = max(0, w.start() - 40)
            s = ' '.join(t[a:w.end() + 60].decode('ascii', 'replace').split())
            if s not in seen:
                seen.add(s)
                out.append((name, base + m.start() + a, s))
    return out[:most]


def banks_of(m):
    """texts()'s banks of a Machine"""
    if m.is128:
        return [('bank %d' % b, {5: 0x4000, 2: 0x8000}.get(b, 0xC000), bytes(d)) for b, d in enumerate(m.sim.memory.banks)]
    return [('', 0x5B00, bytes(m.sim.memory[0x5B00:0x10000]))]


def _cells(a, b):
    return {i & 0x18FF for i, (x, y) in enumerate(zip(a, b)) if x != y} if a != b else set()


class Tries:
    def __init__(self, z80):
        from .machine import Machine
        me = self
        me.asked, me.frames = collections.Counter(), 0

        class M(Machine):
            def read_port(self, registers, port):
                if port & 1 == 0 and registers[24] >= 0x4000:       # the game's own read, not the ROM's
                    me.asked[port >> 8] += 1
                return Machine.read_port(self, registers, port)
        self.m = M(z80)

    def run(self, n, held=frozenset()):
        for _ in range(n):
            self.m.frame(held)
        self.frames += n

    def scr(self):
        return self.m.display_view(0x4000, 0x5800)

    def moving(self, n=AFTER):
        """The share of looks, 4 frames apart, in which something small moved; the state is put back."""
        st, last, hits = self.m.save(), self.scr(), 0
        for _ in range(n // 4):
            self.run(4)
            now = self.scr()
            hits += 3 <= sum(x != y for x, y in zip(now, last)) <= 1200 if now != last else 0
            last = now
        self.m.load(st)
        return hits / (n // 4)


def keys_asked(asked):
    """[(row's keys, reads)] of the port high bytes the program read; one row at a time or several at once"""
    from .machine import ROWS
    n = collections.Counter()
    for hi, c in asked.items():
        for row, ks in ROWS.items():
            if hi & (row ^ 0xFF) == 0:
                n[tuple(ks)] += c
    return n.most_common()


def find(z80):
    """{'steps': [[key, presses, cells changed]], 'keys': the free run's schedule ('' = none found), 'moves': before, after,
    'asked': [[key, ...]], 'texts': [...]}"""
    from .machine import parse_inputs
    t = Tries(z80)
    t.run(25)
    first = t.moving()
    out = {'steps': [], 'keys': '', 'moves': [round(first, 2), round(first, 2)], 'texts': texts(banks_of(t.m))}
    asked = keys_asked(t.asked)
    out['asked'] = [list(ks) for ks, _ in asked]
    if first >= MOVES:
        return out                                         # something moves already: play, or a demo the caller sees anyway
    at, sched = 25, []
    for _ in range(DEPTH):
        rows = {k for ks, _ in keys_asked(t.asked)[:8] for k in ks}
        order = [k for k in LADDER if not rows or k in rows or k == 'K:FIRE']
        if rows and len(rows) <= 10:                       # it asks for a row or two only: every key of them
            order += sorted(rows - set(order))
        st = t.m.save()
        t.run(2 * (HOLD + REST))
        still, best = t.scr(), None
        t.m.load(st)
        for presses in (1, 2):                             # the second press also reaches a menu that waits for a release
            for k in order:
                if t.frames > CAP:
                    break
                for i in range(2):
                    t.run(HOLD, parse_inputs(k) if i < presses else frozenset())
                    t.run(REST)
                n = len(_cells(t.scr(), still))
                end = t.m.save()
                if n >= CHANGE:
                    mv = t.moving() if t.frames < CAP else 0
                    if best is None or mv > best[0]:
                        best = (mv, k, presses, n, end)
                t.m.load(st)
                if best and best[0] >= MOVES:
                    break
            if best:
                break
        if not best:
            break
        mv, k, presses, n, end = best
        for i in range(presses):
            sched.append('%d-%d:%s' % (at + i * (HOLD + REST), at + i * (HOLD + REST) + HOLD - 1, k))
        at += 2 * (HOLD + REST)
        out['steps'].append([k, presses, n])
        t.m.load(end)
        t.asked.clear()
        t.run(4)
        t.m.load(end)
        out['moves'][1] = round(mv, 2)
        if mv >= MOVES:
            out['keys'] = '; '.join(sched)
            break
    return out


def lines(f, used=False):
    if f['steps']:
        how = ' then '.join('%s%s (%d cells changed)' % (k, ' twice' if n > 1 else '', c) for k, n, c in f['steps'])
        how += '; figures move after it' + (': this free run uses it (--keys "%s")' % f['keys'] if used else '') if f['keys'] else \
            '; nothing moves after it yet (a further menu, or a wait for something else)'
    elif f['moves'][0] >= MOVES:
        how = 'none needed: something moves with no key (play, or a demo)'
    else:
        how = 'none found: no key pressed, released and pressed again changed the screen'
    out = ['- Start keys tried: %s.' % how]
    if f['asked']:
        out.append('  - Key rows the program itself reads: %s.' % ('all eight' if len(f['asked']) == 8 else ', '.join(' '.join(r) for r in f['asked'])))
    if f['texts'] and not f['keys']:
        out.append('  - Readable in memory: %s.' % '; '.join('"%s" (%s0x%04X)' % (s, b + ' ' if b else '', a) for b, a, s in f['texts']))
    return out


def _game(path, plant=''):
    """A made-up game: a tune's stop (any key of SPACE's row, then a release), a menu that wants 0, then a moving block."""
    from skoolkit.snapshot import write_snapshot
    b, lab, fix = bytearray(), {}, []

    def at(name):
        lab[name] = 0x8000 + len(b)

    def jp(op, name):
        b.append(op)
        fix.append((len(b), name))
        b.extend((0, 0))

    def key(row, bit, name):                               # wait for the key
        at(name)
        b.extend((0x76, 0x3E, row, 0xDB, 0xFE, 0xE6, bit))
        jp(0xC2, name)

    def quiet(name):                                       # wait for no key at all
        at(name)
        b.extend((0xAF, 0xDB, 0xFE, 0x2F, 0xE6, 0x1F))
        jp(0xC2, name)

    def fill(v):
        b.extend((0x21, 0x00, 0x40, 0x11, 0x01, 0x40, 0x01, 0xFF, 0x17, 0x36, v, 0xED, 0xB0))
    b.append(0xFB)                                         # EI
    key(0x7F, 1, 'tune')
    if plant != 'deaf':
        quiet('q1')
        key(0x7F, 1, 'title')                              # the same key once more, after a release
    fill(0x55)
    quiet('q2')
    key(0xEF, 1, 'menu')
    fill(0)
    b.extend((0x21, 0x00, 0x48))                           # LD HL,0x4800: a block that walks along
    at('loop')
    b.extend((0x76, 0x36, 0x00, 0x23, 0x7C, 0xE6, 0x07, 0xF6, 0x48, 0x67, 0x36, 0xFF, 0x23, 0x36, 0xFF, 0x23, 0x36, 0xFF, 0x2B, 0x2B))
    jp(0xC3, 'loop')
    for i, name in fix:
        b[i:i + 2] = lab[name].to_bytes(2, 'little')
    m = [0] * 0x10000
    m[0x8000:0x8000 + len(b)] = b
    text = b'MADE BY NOBODY   HOLD THE PAD OR PRESS SPACE TO STAR\xd4'
    m[0x9000:0x9000 + len(text)] = text
    write_snapshot(path, m[0x4000:], ['pc=32768', 'sp=65000', 'i=63'], ['iff=1', 'im=1'])


def selfcheck():
    import os
    import tempfile
    from . import simrun, survey
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, 'made.z80')
        _game(p)
        f = find(p)
        assert [(k, n) for k, n, _ in f['steps']] == [('SPACE', 2), ('0', 1)] and f['keys'], f
        assert f['texts'] and 'PRESS SPACE TO START' in f['texts'][0][2], f['texts']
        assert ['SPACE', 'SYM', 'M', 'N', 'B'] in f['asked'] or any('SPACE' in r for r in f['asked']), f['asked']

        def pixels(keys):
            pt = survey.PlotTracker()
            simrun.run(p, None, pt, frames=500, keys=keys)
            return len(pt.pixframe)
        assert pixels(f['keys']) > 100 > pixels('25-34:SPACE'), 'the schedule does not start the game in the free run'
        global DEPTH
        keep, DEPTH = DEPTH, 1                             # planted: a search that stops at the first menu
        try:
            assert not find(p)['keys'], 'the second menu was not needed'
        finally:
            DEPTH = keep
    print('startkeys: selfcheck OK (a press, a release, the press again, a second menu; the text; the rows; one menu deep is not enough)')


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if '--selfcheck' in argv:
        return selfcheck()
    if not argv:
        sys.exit(__doc__)
    f = find(argv[0])
    print('\n'.join(lines(f)))
    if f['keys']:
        print('  - --keys "%s"' % f['keys'])
    elif f['moves'][0] < MOVES:
        print('  - no way into play found; `python -m nexclash.discover record` searches longer')


if __name__ == '__main__':
    sys.exit(main())
