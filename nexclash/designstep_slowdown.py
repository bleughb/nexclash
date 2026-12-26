"""Design check step "slowdown": does the ORIGINAL slow down in busy scenes, and where does the time go? Information for the design,
asked before anything is built. It is never a FAULT: many games slow down, and that can be part of the play.

OK: measured. CANNOT SAY: no "loop" in the design, no recording, under FEW passes in play, or a busy pass under SLOW times the usual
one. The last is "no slowdown SEEN": a recording that never gets busy does not show that a game never slows down.
The optional design.json fields: "loop", the address every pass of the main loop reaches once; "routines"
{"0x9000": "drawing|sound|waiting|game: what it is"}, which overrules the guess for a routine and all it calls; "in_play" as elsewhere.

FIGURES. Usual pass: the median. Busy pass: the 90th of 100. A game slows down at SLOW 1.10 of busy/usual; its loop is tied to the
interrupt when LOCKED 0.80 of its passes take whole frames; under FEW 200 passes say nothing. The same thresholds and definitions as
the toolkit's measure of stored speed runs for the no-slowdown option (nexclash/steady.py), which needs a built game; this does not.
Menus, new rooms and other halts of the loop are left out: passes outside "in_play", and passes over FAR (4) medians.

ACCURACY. The replay runs the original without slow memory. A recording's frame is one frame of the real machine with a counted
number of instructions, so the whole frames between two passes are true time. The place of a pass's ends inside their frames is the
simulator's time, stretched in proportion to the whole frame: waits are not where the proportion puts them, so ONE pass can be out by
part of a frame at each end (never more than a frame). Median and 90th of many passes are much better than that, by an amount not
proved here. The share on whole frames is read with 0.02 of a frame and is only telling when "loop" follows the game's wait.
Time by routine is simulator time with each frame's missing waits spread over its instructions (not over HALT): a routine in slow
memory or writing the screen gets somewhat less than its true share. It is measured on up to SAMPLE passes of each kind: the usual
ones (40th to 60th of 100), the busy ones (88th to 92nd) and the longest.

KINDS, a guess unless the design says otherwise (marked "?"):
  sound    a routine that switches the speaker 8 times in one call, or writes the sound chip, with all it calls, drawing
           included: what runs inside a sound's loop sets its pitch (guess)
  drawing  a routine that holds a "draws" address (also one reached by a JP), or a hooked one that writes the screen, with all
           it calls (from the design); else a routine whose own writes go mostly to the screen or the design's buffer (guess)
  waiting  HALT, and a short loop that reads what the interrupt writes and writes nothing (guess)
  game     everything else; a routine that writes nothing counts with the routine that called it
The interrupt and all it runs are apart. Each instruction's time is counted once.
"best case": each busy pass with all its drawing taken away, over the usual pass and never under it, averaged over the busy ones
measured: a ceiling for an option that keeps the usual speed, never a forecast of what a build reaches.
"""
import collections
import statistics

from . import designsim as sim
from .designfile import num, spans

INFORMS = 'loop'                             # stage A1 is never stopped by this step once the design names its loop
SLOW, LOCKED, FEW = 1.10, 0.80, 200          # as nexclash/steady.py: see FIGURES above
FAR, SAMPLE, TOGGLES = 4, 200, 8
KINDS = ('drawing', 'sound', 'game', 'waiting', 'interrupt')
CALLS = {0xCD, 0xC4, 0xCC, 0xD4, 0xDC, 0xE4, 0xEC, 0xF4, 0xFC} | {0xC7 + 8 * k for k in range(8)}
PUSHES = {0xC5: 2, 0xD5: 4, 0xE5: 6}           # PUSH BC, DE, HL: the registers they push
JUMPS = {0xC3, 0xE9} | {0xC2 + 8 * k for k in range(8)}
RETS = {0xC9, 0xE9} | {0xC0 + 8 * k for k in range(8)}
REG8 = (2, 3, 4, 5, 6, 7, None, 0)           # OUT (C),r: b c d e h l (0) a in the simulator's registers
hx = '0x{:04X}'.format


def pass_times(d, loop, frame):
    """-> ([(T of one pass, recording, pass number, frame it starts in, frame it ends in)], passes left out as out of play)"""
    out, outside = [], 0
    in_play = getattr(d.conf, 'in_play', None)
    for r in d.recs:
        hits, lengths, t0 = [], {}, [0]

        def hit(n, m):
            hits.append((n, sim.T(m) - m.t0, not in_play or bool(in_play(m))))

        def each(n, m):
            lengths[n] = m.t0 - t0[0]
            t0[0] = m.t0

        def at(n, t):
            long = lengths.get(n, 0)
            return n * frame + (min(t / long, 1.0) * frame if long > 0 else t)
        _, _, e = sim.walk(r, [loop], hit, each=each)
        if e:
            d.detail('slowdown', r, e)
        for k, ((n, t, p), (n2, t2, p2)) in enumerate(zip(hits, hits[1:])):
            if p and p2:
                out.append((at(n2, t2) - at(n, t), r, k, n, n2))
            else:
                outside += 1
    return out, outside


class Profile:
    """Time by chain of routines, for the passes asked for. Given to sim.walk as its `c`: it sees every instruction of the frames
    that hold such a pass."""

    def __init__(self, want, frames, hooks, draws, buffer, frame):
        self.want, self.frames, self.hooks, self.draws, self.buffer, self.frame = want, frames, hooks, draws, buffer, frame
        self.passes = collections.defaultdict(lambda: collections.defaultdict(float))     # pass -> {(chain, 'wait'?): T}
        self.now = collections.defaultdict(float)                                          # this frame: {(pass, chain, how): T}
        self.screen, self.other = collections.Counter(), collections.Counter()
        self.drawer, self.hooked, self.sound, self.inside = set(), set(), set(), collections.Counter()      # inside: speaker switches of the call now running
        self.irq_writes = {23672, 23673, 23674}
        self.stack, self.chain, self.at, self.t0, self.speaker, self.arrived, self.follows = [], (), None, 0, 0, 0, 0
        self.pushed = None
        self.seen, self.done, self.writes, self.live = {}, 0, 0, False

    def start(self, number):
        """The loop was reached: pass `number` begins."""
        self.at = number if number in self.want else None
        self.stack, self.chain, self.last, self.seen, self.pushed, self.arrived = [], (), None, {}, None, 0

    def settle(self, block):
        pass

    def resolve(self, pc, sp):
        """What the last instruction did to the chain of calls."""
        kind, before = self.last[2], self.last[3]
        if kind == 1 and sp == before - 2 & 0xFFFF:
            while self.stack and (sp - self.stack[-1][1]) & 0xFFFF < 0x8000:      # left without a RET
                self.stack.pop()
            self.stack.append((pc, sp))
            self.inside[pc] = 0
        elif kind == 2:                                  # a RET above an entry's return address leaves it (SP may wrap at 0)
            while self.stack and 0 < (sp - self.stack[-1][1]) & 0xFFFF < 0x8000:
                self.stack.pop()
        else:
            return
        self.chain = tuple(q[0] for q in self.stack)

    def interrupt(self, m, pc):
        if not self.live or self.at is None:
            return
        sp = int(m.R[sim.SP])
        if self.last:
            self.resolve(pc, sp + 2 & 0xFFFF)
            self.last = (self.last[0], self.last[1], 0, sp)
        self.stack.append(('int', sp))
        self.chain = tuple(q[0] for q in self.stack)

    def step(self, m):
        was, self.live = self.live, m.frame + 1 in self.frames
        if not self.live:
            return None
        if not was:
            self.last = None
        R, block, ph = m.R, m.block, m.ph

        def f(pc):
            if self.at is None:
                return
            t, sp = sim.T(m), int(R[sim.SP])
            if self.last:
                self.now[self.last[0]] += t - self.last[1]
                self.resolve(pc, sp)
            b = [block[ph(pc + k & 0xFFFF)] for k in range(4)]
            op, chain = b[0], self.chain
            halt = op == 0x76
            made, pushed = self.arrived == 3 and pc != self.follows, self.pushed
            if made and pushed and self.done - pushed[1] <= 5 and sp == pushed[2] and m.peekw(sp) == pushed[0] and chain[-1:] != ('int',):
                self.stack.append((pc, sp))              # a return address pushed by hand and a JP: a call
                self.inside[pc] = 0
                chain = self.chain = chain + (pc,)
                self.pushed = None
            elif pc in self.draws and chain and chain[-1] != pc and chain[-1] != 'int' and made:
                self.stack.append((pc, self.stack[-1][1]))       # a drawer reached by a JP: its own routine, left by the same RET
                self.inside[pc] = 0
                chain = self.chain = chain + (pc,)
            self.arrived = 3 if op in JUMPS or op in (0xDD, 0xFD) and b[1] == 0xE9 else 0
            if self.arrived:
                self.follows = pc + (3 if op != 0xE9 and op not in (0xDD, 0xFD) else 0) & 0xFFFF      # not taken
            if op in PUSHES:
                r = PUSHES[op]
                self.pushed = (int(R[r]) << 8 | int(R[r + 1]), self.done, sp - 2 & 0xFFFF)
            key = (self.at, chain, halt)
            kind = 1 if op in CALLS else 2 if op in RETS or op == 0xED and b[1] & 0xC7 == 0x45 or op in (0xDD, 0xFD) and b[1] == 0xE9 else 0
            self.last = (key, t, kind, sp)
            self.done += 1
            me = chain[-1] if chain else None
            if pc in self.draws:
                self.drawer.add(me)
            if pc in self.hooks:
                self.hooked.add(me)
            self.ports(b, R, me, block, m)
            if kind == 1:
                return
            _, reads, writes = sim.access(b)
            if writes:
                v = writes(R)
                if v:
                    a, n = v[0], v[1]
                    scr = self.is_screen(m, a)
                    stack = op in (0xC5, 0xD5, 0xE5, 0xF5) or op in (0xDD, 0xFD) and b[1] == 0xE5
                    if scr:
                        self.screen[me] += n
                        self.writes += 1
                    elif not stack and a >= 0x4000:
                        self.other[me] += n
                        self.writes += 1
                        if 'int' in chain:
                            self.irq_writes.add(a)
            if reads and 'int' not in chain:
                v = reads(R)
                if v and v[0] in self.irq_writes:
                    s = self.seen.get(pc)
                    if s and self.done - s[0] <= 16 and s[1] == self.writes:
                        span = t - s[2]
                        self.now[(self.at, chain, False)] -= span
                        self.now[(self.at, chain, True)] += span
                    self.seen[pc] = (self.done, self.writes, t)
        return f

    def is_screen(self, m, a):
        if a < 0x4000:
            return False
        p = m.ph(a)
        return any(lo <= p < hi for lo, hi in ((0x14000, 0x15B00), (0x1C000, 0x1DB00), self.buffer))

    def ports(self, b, R, me, block, m):
        op = b[0]
        if op == 0xD3:
            port, v = b[1] | R[0] << 8, int(R[0])
        elif op == 0xED and b[1] & 0xC7 == 0x41:
            r = REG8[b[1] >> 3 & 7]
            port, v = R[2] << 8 | R[3], int(R[r]) if r is not None else 0
        elif op == 0xED and b[1] in (0xA3, 0xAB, 0xB3, 0xBB):
            port, v = (R[2] - 1 & 255) << 8 | R[3], block[m.ph(R[6] << 8 | R[7])]
        else:
            return
        if not port & 1:
            if (v ^ self.speaker) & 16:
                self.inside[me] += 1
                if self.inside[me] >= TOGGLES:
                    self.sound.add(me)
            self.speaker = v
        elif port & 0x8002 == 0x8000:
            self.sound.add(me)

    def frame_end(self, n, m):
        """A recorded frame ran: its missing waits go to what was not halted."""
        long, self.t0 = m.t0 - self.t0, m.t0
        if not self.now:
            return
        halted = sum(v for k, v in self.now.items() if k[2])
        busy = long - halted
        # the whole frame, not only the parts in a wanted pass: the factor is the frame's
        k = (self.frame - halted) / busy if busy > 0 else 1.0
        k = min(max(k, 1.0), 1.6)
        for (p, chain, waits), v in self.now.items():
            self.passes[p][(chain, waits)] += v if waits else v * k
        self.now.clear()


def classify(P, declared):
    """-> f(chain, waits) = (kind, the routine that stands for it, is it a guess)"""
    design = P.drawer | {a for a in P.hooked if P.screen[a]}
    design.discard(None)
    sound = P.sound - {None}

    def of(chain, waits):
        if 'int' in chain:
            return 'interrupt', 'int', False
        if waits:
            return 'waiting', chain[-1] if chain else None, True
        for a in reversed(chain):
            if a in declared:
                return declared[a], a, False
        for kind, group, guess in (('sound', sound, True), ('drawing', design, False)):
            for a in chain:
                if a in group:
                    return kind, a, guess
        i = len(chain) - 1
        while i > 0 and not P.screen[chain[i]] and not P.other[chain[i]]:
            i -= 1
        a = chain[i] if chain else None
        return ('drawing' if P.screen[a] >= 32 and P.screen[a] > P.other[a] else 'game'), a, True
    return of


def share(P, of, ids):
    """Means over the passes `ids` -> ({kind: T}, {(kind, routine, guess): T}, {call of the loop: T})"""
    kinds, routines, top = collections.Counter(), collections.Counter(), collections.Counter()
    for p in ids:
        for (chain, waits), v in P.passes.get(p, {}).items():
            q = of(chain, waits)
            kinds[q[0]] += v / len(ids)
            routines[q] += v / len(ids)
            top[chain[0] if chain else None] += v / len(ids)
    return kinds, routines, top


def figures(t, frame):
    s = sorted(t)
    usual = statistics.median(s)
    busy = s[min(len(s) - 1, len(s) * 9 // 10)]
    locked = sum(abs(x / frame - round(x / frame)) < 0.02 and x > frame / 2 for x in s) / len(s)
    return usual, busy, busy / usual, locked


def sampled(ids, k=SAMPLE):
    return ids if len(ids) <= k else [ids[i * len(ids) // k] for i in range(k)]


def name(a):
    return 'the loop\'s own code' if a is None else 'the interrupt' if a == 'int' else hx(a)


def run(d, plant):
    data = d.conf.data
    if 'loop' not in data:
        return d.say(None, 'slowdown', 'the design has no "loop" (the address every pass of the main loop reaches once)')
    if not d.recs:
        return d.say(None, 'slowdown', 'no recording')
    loop = num(data['loop'])
    declared, words = {}, {}
    for a, v in data.get('routines', {}).items():
        kind, _, text = str(v).partition(':')
        if kind.strip() not in KINDS[:4]:
            raise ValueError('routines %s: "%s" begins with none of drawing, sound, waiting, game' % (a, v))
        declared[num(a)], words[num(a)] = kind.strip(), text.strip()
    first = sim.openstart(d.recs[0])
    frame, line = (70908, 228) if first.is128 else (69888, 224)
    rows, outside = pass_times(d, loop, frame)
    if rows:
        limit = FAR * statistics.median(r[0] for r in rows)
    kept = [r for r in rows if r[0] <= limit] if rows else []
    left = '%d passes left out (%d out of play, %d over %d medians)' % (outside + len(rows) - len(kept), outside, len(rows) - len(kept), FAR)
    if len(kept) < FEW:
        return d.say(None, 'slowdown', 'only %d passes of %s in play, %d needed; %s' % (len(kept), hx(loop), FEW, left))
    usual, busy, ratio, locked = figures([r[0] for r in kept], frame)
    if plant:                                            # one pass in 8 made half a usual pass longer than the busy one
        worse = [busy + usual / 2 if i % 8 == 0 else r[0] for i, r in enumerate(kept)]
        r2 = figures(worse, frame)[1] / usual            # against the usual pass as it was: the long passes move the median
        seen = r2 >= max(SLOW, ratio + 0.45)
        return d.say(seen, 'slowdown', 'planted fault %s: every 8th pass made long -> busy pass %.2f of the usual, from %.2f' % (
            'CAUGHT' if seen else 'MISSED', r2, ratio))
    order = sorted(range(len(kept)), key=lambda i: kept[i][0])
    n = len(order)
    bands = {'usual': sampled(order[n * 2 // 5:n * 3 // 5 + 1]), 'busy': sampled(order[n * 22 // 25:n * 23 // 25 + 1]),
             'longest': order[-SAMPLE:]}
    ids = {k: [kept[i][1:3] for i in v] for k, v in bands.items()}
    wanted = set().union(*ids.values())
    draws = set(d.conf.draw_at)
    hooks = set(d.conf.HOOKS)
    buffer = (0, 0)
    proof = data.get('proof') or {}
    if proof.get('buffer') not in (None, 'screen'):
        w = d.conf.window
        lo = spans('%s-%s' % (hx(num(proof['buffer'])), hx(num(proof['buffer']))))[2]
        buffer = (lo, lo + int(proof.get('bytes', 32)) * int(proof.get('lines', w.lines if w else 192)))
    P = None
    for r in d.recs:
        frames = set()
        for row in kept:
            if row[1:3] in wanted and row[1] == r:
                frames.update(range(row[3], row[4] + 1))
        if not frames:
            continue
        q = Profile({k for rec, k in wanted if rec == r}, frames, hooks, draws, buffer, frame)
        if P:                                            # what is known of the routines stays over recordings
            for k in ('screen', 'other', 'sound', 'drawer', 'hooked', 'irq_writes'):
                setattr(q, k, getattr(P[-1][1], k))
        count = [0]

        def hit(n, m, q=q, count=count):
            q.start(count[0])
            count[0] += 1
        sim.walk(r, [loop], hit, c=q, each=q.frame_end, last=max(frames))
        P = (P or []) + [(r, q)]
    one = P[-1][1]
    one.passes = {(r, k): v for r, q in P for k, v in q.passes.items()}
    of = classify(one, declared)
    got = {k: share(one, of, v) for k, v in ids.items()}
    U, B = got['usual'][0], got['busy'][0]
    ut, bt = sum(U.values()) or 1, sum(B.values()) or 1
    extra = {k: B[k] - U[k] for k in KINDS}
    up = sum(v for v in extra.values() if v > 0) or 1
    free = []                                            # each busy pass with its own drawing taken away, never under the usual one
    for i, key in zip(bands['busy'], ids['busy']):
        p = one.passes.get(key, {})
        total = sum(p.values())
        if total:
            drawing = sum(v for (chain, waits), v in p.items() if of(chain, waits)[0] == 'drawing')
            free.append(max(1.0, kept[i][0] * (1 - drawing / total) / usual))
    best = statistics.mean(free) if free else ratio
    reach = sum(x <= 1.005 for x in free)

    def lines(t):
        return t / line
    most = collections.Counter()                         # the most one measured pass spent in a game, sound or drawing routine
    for p in one.passes.values():
        mine = collections.Counter()
        for (chain, waits), v in p.items():
            mine[of(chain, waits)] += v
        for k, v in mine.items():
            most[k] = max(most[k], v)

    def label(q):
        kind, a, guess = q
        return '%s %s%s%s' % (name(a), kind, '?' if guess else '', ' (%s)' % words[a] if words.get(a) else '')
    out = d.detail
    out('slowdown', 'passes %d; %s; line = %d T, frame = %d T' % (n, left, line, frame))
    out('slowdown', 'mean kept pass %.0f lines' % lines(statistics.mean(r[0] for r in kept)))
    out('slowdown', 'usual %.0f T (%.0f lines), busy %.0f T (%.0f lines), longest kept %.0f lines; on whole frames %.0f %%'
        % (usual, lines(usual), busy, lines(busy), lines(max(r[0] for r in kept)), 100 * locked))
    out('slowdown', 'measured by routine: ' + ', '.join('%d %s passes' % (len(v), k) for k, v in ids.items()))
    out('slowdown', '\nlines of a pass by kind   usual    busy   extra  longest   ("?" below: a guess)')
    for k in KINDS:
        out('slowdown', '%-22s %7.0f %7.0f %7.0f %8.0f' % (k, lines(U[k]), lines(B[k]), lines(extra[k]), lines(got['longest'][0][k])))
    out('slowdown', '%-22s %7.0f %7.0f %7.0f %8.0f' % ('all', lines(ut), lines(bt), lines(bt - ut), lines(sum(got['longest'][0].values()))))
    for title, i in (('routines (own time and that of what only they stand for)', 1), ('calls made by the loop, with all they call', 2)):
        a, b, c = (got[k][i] for k in ('usual', 'busy', 'longest'))
        keys = sorted(set(a) | set(b) | set(c), key=lambda q: -max(b[q], c[q]))
        out('slowdown', '\n%s\n  usual    busy  longest  most in one pass' % title)
        for q in keys[:20]:
            out('slowdown', '%7.0f %7.0f %8.0f %9s  %s' % (lines(a[q]), lines(b[q]), lines(c[q]),
                                                           '%.0f' % lines(most[q]) if i == 1 else '', label(q) if i == 1 else name(q)))
    game = {q: got['busy'][1][q] for q in set(got['busy'][1]) | set(got['longest'][1]) if q[0] == 'game'}
    top = sorted(game, key=lambda q: -most[q])[:3]
    heads = 'largest game routines in one pass: ' + ', '.join('%s %.0f lines' % (name(q[1]), lines(most[q])) for q in top) if top else 'no game code seen'
    head = '%d passes of %s, usual %.0f lines of %d T, busy %.0f, %.0f %% on whole frames%s' % (
        n, hx(loop), lines(usual), line, lines(busy), 100 * locked, ' (tied to the interrupt)' if locked >= LOCKED else '')
    if ratio < SLOW:
        return d.say(None, 'slowdown', 'no slowdown SEEN: a busy pass takes %.2f of the usual, under %.2f; the recording may never get busy. %s; %s'
                     % (ratio, SLOW, head, left))
    parts = []
    for k in sorted(('drawing', 'game', 'sound', 'waiting', 'interrupt'), key=lambda k: -extra[k]):
        if extra[k] / up >= 0.005:
            more = max(game, key=lambda q: game[q] - got['usual'][1][q]) if k == 'game' and game else None
            parts.append('%s %.0f %%%s' % ('game code' if k == 'game' else k, 100 * extra[k] / up,
                                           ' (%s %.0f lines)' % (name(more[1]), lines(game[more])) if more else ''))
    text = ('busy passes take %.2f of the usual; of the extra time %s; best case with the option %.2f (%d of %d busy passes '
            'could keep the usual speed). %s; %s. %s') % (ratio, ', '.join(parts), best, reach, len(free), heads, head, left)
    out('slowdown', '\n' + text)
    d.slowdown = dict(passes=n, ratio=ratio, locked=locked, usual=usual, busy=busy, best=best, U=U, B=B, routines=got)
    return d.say(True, 'slowdown', text)
