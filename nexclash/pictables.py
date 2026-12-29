"""Picture tables: every picture of a game that keeps them in a list, the ones no recording shows included.

A plotter's source bytes name only the pictures a run drew. Two shapes hold them all, and both prove themselves by their sizes:
  chain    pictures end to end, each behind a two-byte header (width, height; flag bits may sit above the width, one of them may
           say "a mask too"): header + size = the next header, many times in a row
  records  a table of w, h, address (or address, w, h): the addresses lie one picture's size apart
find(mem) needs only the 64K the program sees. read / code (functions of an address) come from a run: a list none of whose pictures
was ever read, or one that lies over code that ran, is dropped. Leads, not proof: read the plotter before a design uses them.

  python -m nexclash.pictables GAME.z80 [LO-HI ...]     the tables; with ranges: the pictures each range lies on
  python -m nexclash.pictables --selfcheck
"""
import sys

LOW = 0x5B00                # below: ROM and screen
MIN_CHAIN = 10              # pictures in a row before a chain is looked at
CHANCE = 1e-5               # and it is believed when chance would lay one that long, somewhere in memory, less often than this
MORE = 5                    # once a header form is believed: further, shorter chains of the same form
ALSO = 1e-3                 # ... for which this much chance is allowed
GAP = 3                     # records in a row that fit nothing (an unused number) inside a table
MIN_RECORDS = 8             # records of a table
MAX_W, MAX_H = 12, 96       # bytes or cells / lines or cells
SIZES = (1, 2, 8, 9, 16, 18)            # bytes for each w x h: a byte plane, two, a cell, a cell with its colour, both with a mask
FIT = 0.7                   # share of a table's records whose address + size is another record's address
THIRD = 0x800               # a screen third: a "picture" over this is a guess, no ground for a warning
VALUES = 8                  # different byte values from which a "free" range holds something
PACKED = 36                 # a table of packed pictures: each takes between 1 and this many bytes for w x h
KINDS = [(order, flag, k) for order in ('wh', 'hw') for flag, k in
         [(None, 1), (None, 2), (None, 8), (None, 9)] + [(bit, 1) for bit in (3, 4, 5, 6, 7)]]


def _sizes(mem, kind, lo, hi, code):
    """size[a - lo] = bytes of the picture whose header is at a (0: no header there)."""
    order, flag, k = kind
    size = [0] * (hi - lo)
    dw, dh = (0, 1) if order == 'wh' else (1, 0)
    tall = MAX_H if k < 8 else 12
    wide = [(b if b <= MAX_W else 0) if flag is None else (b & 7) * (2 if b >> flag & 1 else 1) for b in range(256)]
    for a in range(lo, hi - 3):
        w, h = wide[mem[a + dw]], mem[a + dh]
        if w and 0 < h <= tall:
            n = w * h * k
            if a + 2 + n <= hi and not (code and (code[a + 2 + n - lo] - code[a - lo])):
                size[a - lo] = n
    return size


def chains(mem, lo=LOW, hi=0x10000, code=None):
    """[{'kind': 'chain', 'lo', 'hi', 'header', 'pictures': [(header address, first data byte, end)]}], longest first, none overlapping."""
    acc = None
    if code:
        acc = [0]
        for a in range(lo, hi):
            acc.append(acc[-1] + bool(code(a)))
    found = []
    for kind in KINDS:
        size = _sizes(mem, kind, lo, hi, acc)
        n = [0] * (hi - lo + 1)
        for i in range(hi - lo - 1, -1, -1):
            if size[i]:
                n[i] = 1 + n[i + 2 + size[i]]
        starts, taken, mine = sorted((i for i in range(hi - lo) if n[i] >= MORE), key=lambda i: (-n[i], i)), set(), []
        if not starts or n[starts[0]] < MIN_CHAIN:
            continue
        for i in starts:
            if i in taken:
                continue
            pics, j, joined = [], i, False
            while j < hi - lo and size[j]:
                if j in taken:                             # another start running into a chain already kept: noise before it
                    joined = True
                    break
                taken.add(j)
                pics.append((lo + j, lo + j + 2, lo + j + 2 + size[j]))
                j += 2 + size[j]
            if joined or not _plausible(mem, kind, pics):
                continue
            a, e = pics[0][0] - lo, pics[-1][2] - lo
            p = sum(1 for x in range(a, e) if size[x]) / (e - a)       # how often such bytes pass for a header here
            luck = p ** (len(pics) - 1)
            if luck > ALSO:
                continue
            sure = len(pics) >= MIN_CHAIN and luck * (hi - lo) * len(KINDS) < CHANCE
            mine.append({'sure': sure, 'kind': 'chain', 'lo': pics[0][0], 'hi': pics[-1][2], 'header': _words(kind), 'pictures': pics})
        if any(t['sure'] for t in mine):
            found += [{k: v for k, v in t.items() if k != 'sure'} for t in mine]
    forms = {}                                             # a game has one or two header forms: a far smaller third is noise
    found = _apart(found)
    for t in found:
        forms[t['header']] = forms.get(t['header'], 0) + len(t['pictures'])
    return [t for t in found if forms[t['header']] * 4 >= max(forms.values())]


def _plausible(mem, kind, pics):
    """A map or a list of small numbers also "chains": real pictures are not all tiny, share shapes, and hold drawing."""
    dw = 0 if kind[0] == 'wh' else 1
    shapes = {(mem[a + dw], mem[a + 1 - dw]) for a, _, _ in pics}
    data = {mem[x] for a, b, e in pics for x in range(b, e)}
    body = sum(e - b for _, b, e in pics)
    return body >= 12 * len(pics) and 2 <= len(shapes) <= .75 * len(pics) + 1 and len(data) >= 24


def _words(kind):
    order, flag, k = kind
    w = ('width, height' if order == 'wh' else 'height, width')
    if flag is not None:
        return '%s (width = low 3 bits; bit %d: a mask as large follows)' % (w, flag)
    return w + {1: '', 2: ', two planes', 8: ' in cells', 9: ' in cells, with colours'}[k]


def _apart(found):
    out = []
    for t in sorted(found, key=lambda t: (-len(t['pictures']), t['lo'])):
        if all(t['hi'] <= o['lo'] or t['lo'] >= o['hi'] for o in out):
            out.append(t)
    return out


def records(mem, lo=LOW, hi=0x10000, code=None):
    """[{'kind': 'records', 'lo', 'hi', 'header', 'pictures': [(record address, first data byte, end)]}]."""
    out = []
    for name, dw, dp in (('w, h, address', 0, 2), ('address, w, h', 2, 0)):
        ok = bytearray(hi - lo + 4)
        for a in range(lo, hi - 3):
            if 0 < mem[a + dw] <= MAX_W and 0 < mem[a + dw + 1] <= MAX_H and mem[a + dp] | mem[a + dp + 1] << 8 >= LOW and not (code and code(a)):
                ok[a - lo] = 1
        for i in range(hi - lo):
            if not ok[i] or any(ok[i - 4 * g] for g in range(1, GAP + 2) if i >= 4 * g):
                continue
            j = i
            while j < hi - lo and any(ok[j + 4 * g] for g in range(GAP + 1) if j + 4 * g < hi - lo):
                j += 4
            if (j - i) // 4 < MIN_RECORDS:
                continue
            t = _table(mem, range(lo + i, lo + j, 4), dw, dp, name)
            if t:
                out.append(t)
    return _apart(out)


def _table(mem, at, dw, dp, name):
    """The records at `at` as a table, cut to the stretch whose sizes fit; None when they do not."""
    rec = [(a, mem[a + dp] | mem[a + dp + 1] << 8, mem[a + dw] * mem[a + dw + 1]) for a in at
           if 0 < mem[a + dw] <= MAX_W and 0 < mem[a + dw + 1] <= MAX_H and mem[a + dp + 1] << 8 >= LOW & 0xFF00]
    if len(rec) < MIN_RECORDS:
        return None
    starts = sorted({p for _, p, _ in rec} | {0x10000})
    after = dict(zip(starts, starts[1:]))
    best = None
    for k in SIZES + (0,):
        fit = [(after[p] - p == n * k) if k else (after[p] == 0x10000 or n <= after[p] - p <= n * PACKED) for _, p, n in rec]
        i, j = 0, len(rec)                                 # neighbours that only look like records
        while i < j and not fit[i]:
            i += 1
        while j > i and not fit[j - 1]:
            j -= 1
        places = {p for _, p, _ in rec[i:j]}
        if j - i < MIN_RECORDS or len(places) < MIN_RECORDS or sum(fit[i:j]) < (FIT if k else .9) * (j - i):
            continue
        if not k and len({n for _, _, n in rec[i:j]}) < 2:
            continue                                       # one size all through: any rising list of words fits
        if best is None or sum(fit[i:j]) > best[0]:
            # a packed picture ends where the next one starts; the last one's end is not known: its least size stands
            pics = [(a, p, p + n * k if k else after[p] if after[p] < 0x10000 else min(0x10000, p + n)) for a, p, n in rec[i:j]]
            best = (sum(fit[i:j]), pics, k)
    if not best:
        return None
    pics = best[1]
    return {'kind': 'records', 'lo': pics[0][0], 'hi': pics[-1][0] + 4, 'pictures': pics,
            'header': name + (' (%d bytes for each w x h)' % best[2] if best[2] else ' (packed: sizes differ)')}


def find(mem, read=None, code=None, spans=((LOW, 0x10000),)):
    """All tables of a 64K view. read(a): the run read this byte as data; code(a): it ran it. Each gets 'read': how many pictures were."""
    out = []
    for lo, hi in spans:
        for t in records(mem, lo, hi, code) + chains(mem, lo, hi, code):
            pics = t['pictures']
            if read:
                t['read'] = sum(1 for _, b, e in pics if any(read(x) for x in range(b, min(e, 0x10000))))
                if not t['read']:
                    continue
            if code and sum(1 for _, b, e in pics if any(code(x) for x in range(b, min(e, 0x10000)))) > len(pics) // 10:
                continue
            out.append(t)
    return out


def on_pictures(tables, lo, hi):
    """[(table, picture)]: the listed pictures that the bytes lo..hi (hi included) lie on, headers and records too."""
    out = []
    for t in tables:
        if t['kind'] == 'records' and t['lo'] <= hi and lo < t['hi']:
            out.append((t, (t['lo'], t['lo'], t['hi'])))
        out += [(t, p) for p in t['pictures'] if (p[0] if t['kind'] == 'chain' else p[1]) <= hi and lo < p[2]]
    return out


def warn(mem, ranges, tables=None):
    """One line for each claimed range [(lo, hi)] that lies on a listed picture of known size, or that holds bytes of many values:
    "never touched in the recording" is no proof there. A range of one and the same byte is silent."""
    tables = find(mem) if tables is None else tables
    out = []
    for lo, hi in ranges:
        data = [mem[a] for a in range(lo, hi + 1)]
        if len(set(data)) < 2:
            continue                                       # one byte all through: empty room, no drawing
        hit = [(t, p) for t, p in on_pictures(tables, lo, hi) if p[2] - p[1] <= THIRD]
        if hit:
            t, p = hit[0]
            out.append('0x%04X-0x%04X lies on %d picture(s) of the %s at 0x%04X-0x%04X (first: 0x%04X-0x%04X): not free, whatever the '
                       'recording left untouched' % (lo, hi, len(hit), 'picture chain' if t['kind'] == 'chain' else 'picture table',
                                                     t['lo'], t['hi'] - 1, p[1], p[2] - 1))
        elif len(set(data)) >= VALUES:                     # no listed picture, or one of unknown size: what it holds is still said
            out.append('0x%04X-0x%04X is claimed free and holds %d non-zero bytes of %d (%d different values) at the start of play: name '
                       'what they are, or take another range%s' % (lo, hi, sum(map(bool, data)), len(data), len(set(data)),
                                                                   ' (BASIC\'s own area: often what is left of a loader)' if hi < 0x5E00 else ''))
    return out


def lines(tables, bank=None):
    out = []
    for t in tables:
        d = [p[1] for p in t['pictures']]
        e = max(p[2] for p in t['pictures'])
        out.append('- Picture %s: 0x%04X-0x%04X%s, %d pictures at 0x%04X-0x%04X, header %s%s. A lead from the sizes alone: read the '
                   'plotter; if it uses this form, ALL of them are figures or tiles, drawn in this run or not (survey.json picture_tables): list '
                   'them, and place nothing on them.'
                   % ('table' if t['kind'] == 'records' else 'chain (end to end)', t['lo'], t['hi'] - 1,
                      ' (bank %d)' % t['bank'] if t.get('bank') is not None else '', len(d), min(d), e - 1, t['header'],
                      '; the run read %d' % t['read'] if 'read' in t else ''))
    return out


def selfcheck():
    import random
    rnd = random.Random(5)
    mem = [0] * 0x10000
    for a in range(0x6000, 0x7000):
        mem[a] = rnd.randrange(256)                        # noise that is no table
    a, want = 0x8000, []
    for i in range(40):                                    # a chain: width with a mask bit, height, data
        w, h, m = rnd.choice(((2, 16, 1), (3, 21, 1), (1, 8, 0), (4, 24, 1)))
        n = w * h * (1 + m)
        mem[a:a + 2 + n] = [w | m << 3, h] + [rnd.randrange(256) for _ in range(n)]
        want.append(a)
        a += 2 + n
    p, q = 0xB000, 0xC000
    for i in range(12):                                    # records of packed pictures
        w, h = rnd.choice(((5, 5), (4, 3), (4, 6)))
        mem[p:p + 4] = [w, h, q & 255, q >> 8]
        p, q = p + 4, q + w * h + 8 * rnd.randrange(3, w * h)
    t = find(mem)
    assert [x['kind'] for x in t] == ['records', 'chain'], [(x['kind'], hex(x['lo']), len(x['pictures'])) for x in t]
    assert t[0]['lo'] == 0xB000 and len(t[0]['pictures']) == 12, t[0]
    got = {x[0] for x in t[1]['pictures']}
    assert set(want) <= got and len(got) <= 43, (len(got), len(set(want) - got))
    assert warn(mem, [(want[5] + 4, want[5] + 9)]) and not warn(mem, [(0x7F00, 0x7F20)])
    assert not find(mem, read=lambda x: False), 'a table no picture of which was read'
    last = t[0]['pictures'][-1]
    assert last[2] - last[1] <= 25, ('the end of the last packed picture is a guess', last)
    far = dict(t[0], pictures=t[0]['pictures'][:-1] + [(last[0], last[1], last[1] + 9919)])
    noise = [x & 0xFF for x in range(0x10000)]
    got = warn(noise, [(last[1] + 0x200, last[1] + 0x2BF)], [far])      # an impossible size names no picture, the bytes are named
    assert len(got) == 1 and 'lies on' not in got[0] and '192 different values' in got[0], got
    assert not warn([0x41] * 0x10000, [(last[1] + 0x200, last[1] + 0x5FF)], [far]), 'one byte all through'
    assert not warn([x & 3 for x in range(0x10000)], [(0x9000, 0x9100)], []), 'a filler of four values'
    assert 'lies on 1 picture' in warn(mem, [(want[5] + 4, want[5] + 9)], t)[0], 'a true picture'
    even = mem[:]
    even[want[5] + 4:want[5] + 10] = [0] * 6
    assert not warn(even, [(want[5] + 4, want[5] + 9)], t), 'a range of zeros'
    bad = list(mem)
    for x in want[::4]:
        bad[x + 1] = 0                                     # planted: broken headers
    assert not [x for x in find(bad) if x['kind'] == 'chain'], 'a broken chain was believed'
    for i in range(12):                                    # planted: addresses that do not follow from the sizes
        bad[0xB002 + 4 * i], bad[0xB003 + 4 * i] = rnd.randrange(256), rnd.randrange(0x60, 0x100)
    assert not find(bad), 'random addresses were believed'
    print('pictables: selfcheck OK (a chain of 40 and a table of 12 found; broken headers, random addresses and noise are not)')


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if '--selfcheck' in argv:
        return selfcheck()
    if not argv or argv[0].startswith('-'):
        sys.exit(__doc__)
    from skoolkit.snapshot import Snapshot
    s = Snapshot.get(argv[0]).memory
    mem = [s[a] for a in range(0x10000)]
    t = find(mem)
    print('\n'.join(lines(t)) or 'no picture table found')
    for r in argv[1:]:
        lo, hi = (int(x, 16) for x in r.split('-'))
        print('\n'.join(warn(mem, [(lo, hi)], t)) or '%s: on no listed picture' % r)


if __name__ == '__main__':
    sys.exit(main())
