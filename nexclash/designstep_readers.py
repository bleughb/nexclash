"""Design check step "readers": every instruction of the ORIGINAL that reads a screen byte, or a byte of the buffer the figures are drawn
into, while it holds dots a figure put there, and uses what it read. A sprite design takes those dots away, so a hit test, a "is the way
free" test, a saved background or a spark would answer otherwise and the game would play differently.

The optional design.json field "readers" answers each one, by address or range: {"0x9000": "what it is for and how it stays right"};
{"kept": "why"} for a design that keeps the figures' dots on the screen and in the buffer: not concerned. A reader with no answer is a FAULT.

A figure's dots are its "draws" (designfigures.drawn) from the draw until under a quarter of its lit dots are left in the screen or the
buffer. A reader is judged by nexclash/designflow.py: its value matters unless it provably only goes back into the screen or the buffer
(drawing, erasing, copying) or is written over unused. NOT covered: what the recording never reaches, figures that are in no "draws",
and dots read where only the game's own copy of them lies (a third buffer): the copy into it is itself reported.
"""
import numpy as np

from . import designfigures as fig, designflow as flow, designsim as sim
from .designfile import SCREEN_ROW, num

WORDS = 3                                                # words an answer has at least
LOOK = 4                                                 # frames between two looks at which figures still stand
KEPT_BLACK = 50                                          # frames a figure with no lit dot is kept after its last draw
ONES = bytes(bin(v).count('1') for v in range(256))
RETS = {0xC9} | {0xC0 + 8 * k for k in range(8)}


class Figures:
    """The figure dots that can be in memory now: {physical byte: {figure: (lit bits, black bits)}}"""

    def __init__(self, window, m):
        self.w, self.cells, self.live, self.seen = window, {}, {}, 0
        self.screens = [5 * 0x4000] + ([7 * 0x4000] if m.is128 else [])
        self.buffer = None if window is None or window.buffer is None else window.buffer

    def places(self, m, f):
        """-> [[(physical byte, lit, black)] of each place the figure can stand: each screen, the buffer]"""
        y0, x0 = f.at[0].start, f.at[1].start
        h, w = f.body.shape
        pad = x0 % 8, -(x0 + w) % 8
        lit, black = (np.packbits(np.pad(q, ((0, 0), pad)), axis=1) for q in (f.lit, f.body & ~f.ink))
        rows, cols = np.nonzero(lit | black)
        got = [(int(r), int(c), int(lit[r, c]), int(black[r, c])) for r, c in zip(rows, cols)]
        col0 = x0 // 8
        out = [[(bank + int(SCREEN_ROW[y0 + r]) + col0 + c, a, b) for r, c, a, b in got] for bank in self.screens]
        if self.buffer is not None:
            P, buf = self.w, []
            for r, c, a, b in got:
                row, col = y0 + r - P.top, col0 + c - P.left // 8
                if not (0 <= row < P.lines and col >= 0):
                    continue
                if P.screen:
                    at = int(SCREEN_ROW[row]) + col
                else:
                    at = (P.lines - 1 - row if P.up else row) * P.bytes + col
                buf.append((m.ph(self.buffer + at % (P.bytes * P.lines) & 0xFFFF), a, b))
            out.append(buf)
        return out

    def add(self, m, key, f, n):
        old = self.live.get(key)
        if old is not None:
            if old[2] == f.body.tobytes() + f.ink.tobytes():
                old[1] = n
                return
            self.drop(key)
        places = self.places(m, f)
        self.live[key] = [places, n, f.body.tobytes() + f.ink.tobytes(), False]
        for q in places:
            for a, lit, black in q:
                self.cells.setdefault(a, {})[key] = lit, black

    def drop(self, key):
        for q in self.live.pop(key)[0]:
            for a, _, _ in q:
                e = self.cells.get(a)
                if e and e.pop(key, None) and not e:
                    del self.cells[a]

    def look(self, m, n):
        """Forget the figures that are gone from the screen and the buffer"""
        block = m.block
        for key, e in list(self.live.items()):
            places, drawn, _, seen = e
            total = sum(ONES[lit] for _, lit, _ in places[0])
            if not total:
                if n - drawn > KEPT_BLACK:
                    self.drop(key)
                continue
            there = any(4 * sum(ONES[block[a] & lit] for a, lit, _ in q) >= sum(ONES[lit] for _, lit, _ in q) > 0 for q in places)
            if there and not seen:
                e[3], self.seen = True, self.seen + 1
            elif not there and n - drawn >= LOOK:
                self.drop(key)

    def holds(self, m, a):
        e = self.cells.get(a)
        if not e:
            return False
        v = m.block[a]
        return any(v & lit or black for lit, black in e.values())


class Reader:
    def __init__(self, pc, m):
        self.pc, self.view, self.slots = pc, bytes(m.view()), list(m.slots)
        self.why, self.passed, self.reads, self.first = None, set(), 0, None

    def judge(self, cov, jumps):
        def ph(a):
            return self.slots[a >> 14] + (a & 0x3FFF)
        code = flow.Code(self.view.__getitem__, lambda a: cov.ex[ph(a)], lambda a: cov.nch[ph(a)] > 0, lambda a: ph(a) in cov.wrote_off, jumps)
        why, passed = flow.judge(code, self.pc)
        self.why, self.passed = self.why or why, self.passed | passed


def target(m, pc):
    """Where the computed jump, the return or the patched jump at pc goes now"""
    op = m.peek(pc)
    if op in RETS or op == 0xED:
        return m.peekw(m.reg('sp'))
    if op == 0xE9:
        return m.reg('hl')
    if op in (0xDD, 0xFD):
        return m.reg('ix' if op == 0xDD else 'iy')
    return m.peekw(pc + 1)


def scan(d, rec, cov, found):
    """One recording -> figures seen on the screen or in the buffer, why the replay broke off or None; found: {physical pc: Reader}"""
    m0 = sim.openstart(rec)
    F = Figures(d.conf.window, m0)
    draws = d.conf.draw_at
    jumps, asked = {}, {}                                # {place: targets seen}, {place: [readers whose way passed it]}
    at = {}                                              # {CPU address: physical places of readers there}
    for p in cov.readers:
        at.setdefault(sim.cpu(p), set()).add(p)

    def judge(r):
        r.judge(cov, jumps)
        for j in r.passed:
            jumps.setdefault(j, set())
            q = asked.setdefault(j, [])
            if r not in q:
                q.append(r)
                sim.stop_at(j)
        if r.why:
            sim.stop_at(r.pc)
        elif all(jumps[j] for j in r.passed) and r.pc not in draws and r.pc not in asked and r.pc < 0xC000 and len(at.get(r.pc, ())) < 2:
            sim.stop_at(r.pc, False)                     # harmless: not asked about again

    def hit(n, m):
        pc = m.reg('pc')
        if pc in draws:
            for key, f in fig.drawn(d, m):
                F.add(m, key, f, n)
        if pc in asked:
            to = target(m, pc)
            if to not in jumps[pc]:
                jumps[pc].add(to)
                for r in list(asked[pc]):
                    if not r.why:
                        judge(r)
        if pc in at:
            p = m.ph(pc)
            if p not in cov.readers:
                return
            r = found.get(p)
            new = r is None
            if new:
                r = found[p] = Reader(pc, m)
            _, reads, _ = sim.access([m.peek(pc + k) for k in range(4)])
            got = reads(m.R) if reads else None
            if got and any(F.holds(m, m.ph(got[0] + k & 0xFFFF)) for k in range(got[1])):
                r.reads += 1
                r.first = r.first or '%s frame %d' % (rec.replace('\\', '/').rsplit('/', 1)[-1], n)
            if new:                                      # judged once; again only when a computed jump shows a new target
                judge(r)

    def each(n, m):
        if n % LOOK == 0:
            F.look(m, n)
    _, _, e = sim.walk(rec, sorted(set(draws) | set(at)), hit, each=each)
    return F.seen, e


def routines(cov, m):
    """The addresses a CALL the recording ran goes to, in order"""
    v, ran = m.view(), np.zeros(0x10000, bool)
    for slot, base in enumerate(m.slots):
        ran[slot * 0x4000:(slot + 1) * 0x4000] = cov.ex[base:base + 0x4000] > 0
    calls = ran[:-2] & np.isin(v[:-2], [0xCD] + [0xC4 + 8 * k for k in range(8)])
    a = np.nonzero(calls)[0]
    return np.unique(v[a + 1].astype(np.int32) | v[a + 2].astype(np.int32) << 8)


def answers(data):
    """-> [(first, last, bank or None, the words)]"""
    out = []
    for k, why in data.items():
        a = [num(x) for x in str(k).split('-')]
        out.append((int(a[0]), int(a[-1]), getattr(a[0], 'bank', None), str(why)))
    return out


def answer(said, pc, bank):
    return next((w for lo, hi, b, w in said if lo <= pc <= hi and b in (None, bank) and len(w.split()) >= WORDS), None)


def run(d, plant):
    field = d.conf.data.get('readers')
    if field is not None and 'kept' in field:
        if len(field) != 1 or len(str(field['kept']).split()) < WORDS:
            return d.say(False, 'readers', '"readers": {"kept": "why"} stands alone and says why the figures\' dots stay')
        return d.say(True, 'readers', 'not concerned: the design keeps the figures\' dots on the game\'s screen (%s)' % field['kept'])
    said = answers(field or {})
    if not d.recs:
        return d.say(None, 'readers', 'no recording')
    if not d.conf.draw_at:
        return d.say(None, 'readers', 'the design has no "draws", so where the figures\' dots are is not known')
    rows, seen, followed = {}, 0, set()
    for rec in d.recs:
        cov, end, _, e = d.cover(rec)
        if e:
            return d.say(None, 'readers', 'the replay broke off: %s' % e)
        found = {}
        n, e = scan(d, rec, cov, found)
        if e:
            return d.say(None, 'readers', 'the replay broke off: %s' % e)
        seen += n
        starts = routines(cov, end)
        followed |= set(found)
        for p, r in found.items():
            if not (r.why and r.reads):
                continue
            q = rows.get(p)
            if q is None:
                before = starts[starts <= r.pc]
                q = rows[p] = dict(pc=r.pc, bank=p >> 14, reads=0, why=r.why, first=r.first,
                                   routine=int(before[-1]) if len(before) and r.pc - before[-1] < 0x800 else None)
            q['reads'] += r.reads
    if not seen:
        return d.say(None, 'readers', 'no drawn figure was ever seen on the screen or in the buffer: look at "draws" and "figures"')
    order = sorted(rows, key=lambda p: -rows[p]['reads'])

    def line(p):
        q = rows[p]
        return '%s x%d%s: %s' % (d.hx(q['pc']), q['reads'], '' if q['routine'] is None else ' (routine %s)' % d.hx(q['routine']), q['why'])

    def lacking(said):
        return [p for p in order if answer(said, rows[p]['pc'], rows[p]['bank']) is None]
    if plant:
        if not rows:
            return d.say(None, 'readers', 'no instruction uses figure dots it read: nothing to plant with')
        pc = rows[order[0]]['pc']
        ok = order[0] in lacking([(lo, hi, b, w) for lo, hi, b, w in said if not lo <= pc <= hi])
        return d.say(ok, 'readers', 'planted fault %s: the answer for the reader at %s taken off the design -> %s' % (
            'CAUGHT' if ok else 'MISSED', d.hx(pc), 'reported' if ok else 'not reported'))
    bad = lacking(said)
    for p in order:
        d.detail('readers', line(p), '| first at %s |' % rows[p]['first'], 'NO ANSWER' if p in bad else answer(said, rows[p]['pc'], rows[p]['bank']))
    pcs = [rows[p]['pc'] for p in order]
    for lo, hi, _, w in said:
        if not any(lo <= pc <= hi for pc in pcs):
            d.detail('readers', d.hx(lo), 'answered, never seen to use a figure\'s dots:', w)
    rest = '%d other reading instructions only draw, erase or copy, or saw no figure dots' % (len(followed) - len(rows))
    d.detail('readers', rest)
    if bad:
        return d.say(False, 'readers', '%d of %d instructions that use figure dots they read are not in "readers": %s%s (readers.txt)' % (
            len(bad), len(rows), '; '.join(map(line, bad[:8])), ' (+%d)' % (len(bad) - 8) if len(bad) > 8 else ''))
    if not rows:
        return d.say(True, 'readers', 'no instruction uses a byte that holds figure dots, but to draw, erase or copy (%d reading instructions)' % len(followed))
    return d.say(True, 'readers', '%d instructions use figure dots they read, all answered: %s (%s)' % (
        len(rows), ' '.join('%s x%d' % (d.hx(rows[p]['pc']), rows[p]['reads']) for p in order[:12]), rest))
